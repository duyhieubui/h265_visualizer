"""Generate test fixtures: YUV file, synthetic HEVC bitstream, and .hmtrace file.

Creates a small 64x64, 5-frame, YUV 4:2:0 8-bit test sequence plus a
synthetic HEVC bitstream and a matching .hmtrace file for integration testing.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from backend.bitstream_parser import extract_nal_units
from backend.dummy_hierarchy import generate_dummy_picture
from backend.hm_trace import picture_to_trace_dict
from backend.trace_reader import TRACE_MAGIC, TRACE_VERSION, TraceWriter
from model.trace import TraceHeader
import paths


FIXTURE_DIR = paths.TEST_OUTPUT_DIR / "fixtures"
FIXURE_YUV = FIXTURE_DIR / "test_64x64_5frames.yuv"
FIXTURE_HEVC = FIXTURE_DIR / "test_64x64_5frames.hevc"
FIXTURE_TRACE = FIXTURE_DIR / "test_64x64_5frames.hmtrace"
FIXTURE_HEVC_HM = FIXTURE_DIR / "test_64x64_5frames_hevc.hevc"
FIXTURE_YUV_HM_DEC = FIXTURE_DIR / "test_64x64_5frames_dec.yuv"
FIXTURE_TRACE_HM_DEC = FIXTURE_DIR / "test_64x64_5frames_dec.hmtrace"
FIXTURE_ENC_CFG = FIXTURE_DIR / "encoder_test.cfg"
FIXTURE_ENC_TRACE = FIXTURE_DIR / "test_64x64_5frames_enc.hmtrace"
FIXTURE_ENC_TRACE_PFRAMES = FIXTURE_DIR / "test_64x64_5frames_pframes_enc.hmtrace"
FIXTURE_HEVC_PFrames = FIXTURE_DIR / "test_64x64_5frames_pframes.hevc"
FIXTURE_YUV_PFrames_DEC = FIXTURE_DIR / "test_64x64_5frames_pframes_dec.yuv"
FIXTURE_TRACE_HM_DEC_PFRAMES = FIXTURE_DIR / "test_64x64_5frames_pframes_dec.hmtrace"
FIXTURE_ENC_CFG_PFRAMES = FIXTURE_DIR / "encoder_pframes.cfg"
FIXTURE_YUV_BFRAMES = FIXTURE_DIR / "test_64x64_8frames_bframes.yuv"
FIXTURE_HEVC_BFrames = FIXTURE_DIR / "test_64x64_8frames_bframes.hevc"
FIXTURE_TRACE_HM_DEC_BFRAMES = FIXTURE_DIR / "test_64x64_8frames_bframes_dec.hmtrace"
FIXTURE_ENC_TRACE_BFRAMES = FIXTURE_DIR / "test_64x64_8frames_bframes_enc.hmtrace"
FIXTURE_ENC_CFG_BFRAMES = FIXTURE_DIR / "encoder_bframes.cfg"

WIDTH = 64
HEIGHT = 64
FRAMES = 5
CTU_SIZE = 64


def generate_yuv() -> Path:
    """Generate a 64x64, 5-frame, YUV 4:2:0 8-bit test file."""
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    data = bytearray()
    for f in range(FRAMES):
        y = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        cb = np.full((HEIGHT // 2, WIDTH // 2), 128, dtype=np.uint8)
        cr = np.full((HEIGHT // 2, WIDTH // 2), 128, dtype=np.uint8)

        for row in range(HEIGHT):
            for col in range(WIDTH):
                y[row, col] = (16 + f * 40 + (row + col) % 64) % 256

        data.extend(y.tobytes())
        data.extend(cb.tobytes())
        data.extend(cr.tobytes())

    FIXURE_YUV.write_bytes(bytes(data))
    return FIXURE_YUV


def generate_hevc() -> Path:
    """Generate a minimal synthetic HEVC bitstream with VPS/SPS/PPS/IDR.

    Creates a valid Annex B byte stream with:
    - VPS (NAL type 32)
    - SPS (NAL type 33)
    - PPS (NAL type 34)
    - IDR_W_RADL (NAL type 19) — one per frame
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    def nal_unit(nal_type: int, payload: bytes = b"") -> bytes:
        header = bytes([(nal_type << 1) & 0x7E, 0x01])
        return b"\x00\x00\x00\x01" + header + payload

    bitstream = bytearray()
    bitstream.extend(nal_unit(32, b"\x0C\x01\xFF\xFF\x01\x60\x00\x00\x03\x00\x00\x03\x00\x00\x03\x00\x00\x03\x00\x5D\xAC\x09"))
    bitstream.extend(nal_unit(33, b"\x42\x01\x01\x01\x60\x00\x00\x03\x00\x00\x03\x00\x00\x03\x00\x00\x03\x00\x5D\xA0\x02\x80\x80\x2D\x16\x59\x59\xA4\x93\x2B\xC0\x40\x40\x00\x00\x03\x00\x40\x00\x00\x07\x82"))
    bitstream.extend(nal_unit(34, b"\x44\x01\xC1\x90\x95\x81\x00\x00\x03\x00\x01\x00\x00\x03\x00\x40"))

    for f in range(FRAMES):
        payload = bytes([f * 10, 0xFF, 0xAA])
        bitstream.extend(nal_unit(19, payload))

    FIXTURE_HEVC.write_bytes(bytes(bitstream))
    return FIXTURE_HEVC


def generate_trace(hevc_path: Path | None = None) -> Path:
    """Generate a synthetic .hmtrace file matching the test bitstream."""
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    if hevc_path is None:
        hevc_path = FIXTURE_HEVC

    bs_hash = hashlib.sha256(hevc_path.read_bytes()).hexdigest()

    header = TraceHeader(
        magic=TRACE_MAGIC.decode("ascii"),
        version=TRACE_VERSION,
        hm_version="HM-18.0",
        mode="decoder",
        bitstream_hash=bs_hash,
        width=WIDTH,
        height=HEIGHT,
        bit_depth=8,
        chroma_format=1,
        creation_date="2025-01-01T00:00:00",
    )

    writer = TraceWriter(FIXTURE_TRACE)
    writer.write_header(header)

    for f in range(FRAMES):
        pic = generate_dummy_picture(
            WIDTH, HEIGHT, ctu_size=CTU_SIZE,
            poc=f,
            slice_type="I" if f == 0 else "P",
        )
        writer.write_picture(picture_to_trace_dict(pic))

    writer.close()
    return FIXTURE_TRACE


def generate_all() -> dict[str, Path]:
    """Generate all test fixtures and return their paths."""
    yuv = generate_yuv()
    hevc = generate_hevc()
    trace = generate_trace(hevc)
    hm = generate_hm_bitstream()
    paths_dict = {"yuv": yuv, "hevc": hevc, "trace": trace}
    if hm is not None:
        paths_dict["hevc_hm"] = hm
        if FIXTURE_ENC_TRACE.exists():
            paths_dict["enc_trace"] = FIXTURE_ENC_TRACE
        if FIXTURE_TRACE_HM_DEC.exists():
            paths_dict["dec_trace"] = FIXTURE_TRACE_HM_DEC
    pf = generate_pframe_bitstream()
    if pf is not None:
        paths_dict["hevc_pframes"] = pf
        if FIXTURE_TRACE_HM_DEC_PFRAMES.exists():
            paths_dict["dec_trace_pframes"] = FIXTURE_TRACE_HM_DEC_PFRAMES
        if FIXTURE_ENC_TRACE_PFRAMES.exists():
            paths_dict["enc_trace_pframes"] = FIXTURE_ENC_TRACE_PFRAMES
    bf = generate_bframe_bitstream()
    if bf is not None:
        paths_dict["hevc_bframes"] = bf
        if FIXTURE_TRACE_HM_DEC_BFRAMES.exists():
            paths_dict["dec_trace_bframes"] = FIXTURE_TRACE_HM_DEC_BFRAMES
        if FIXTURE_ENC_TRACE_BFRAMES.exists():
            paths_dict["enc_trace_bframes"] = FIXTURE_ENC_TRACE_BFRAMES
    return paths_dict


def generate_pframe_bitstream() -> Path | None:
    """Encode the test YUV with P-frames (IntraPeriod=5) for inter PU testing.

    Returns the path to the real HEVC bitstream, or None if HM is not built.
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    if not FIXURE_YUV.exists():
        generate_yuv()

    try:
        from backend.hm_paths import get_encoder_path, get_decoder_path, get_hm_environment
        enc_exe = get_encoder_path()
        dec_exe = get_decoder_path()
    except FileNotFoundError:
        return None

    import subprocess
    import os

    env = get_hm_environment()
    cfg = _write_pframe_cfg()

    try:
        subprocess.run(
            [
                str(enc_exe), "-c", str(cfg),
                "-i", str(FIXURE_YUV),
                "-b", str(FIXTURE_HEVC_PFrames),
                "-o", str(FIXTURE_DIR / "test_64x64_5frames_pframes_recon.yuv"),
                "--SourceWidth=64", "--SourceHeight=64",
                "--FramesToBeEncoded=5", "--FrameRate=25",
                f"--TraceOutput={FIXTURE_ENC_TRACE_PFRAMES}",
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

        subprocess.run(
            [
                str(dec_exe),
                "-b", str(FIXTURE_HEVC_PFrames),
                "-o", str(FIXTURE_YUV_PFrames_DEC),
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

        subprocess.run(
            [
                str(dec_exe),
                "-b", str(FIXTURE_HEVC_PFrames),
                "-o", str(FIXTURE_DIR / "test_64x64_5frames_pframes_trace.yuv"),
                f"--TraceOutput={FIXTURE_TRACE_HM_DEC_PFRAMES}",
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )
    except Exception:
        return None

    return FIXTURE_HEVC_PFrames


def _write_pframe_cfg() -> Path:
    """Write an encoder config with P-frames (IntraPeriod=-1, GOPSize=4)."""
    cfg_path = FIXTURE_ENC_CFG_PFRAMES
    cfg_path.write_text(
        "#======== Profile ================\n"
        "Profile                       : main\n"
        "#======== Unit definition ================\n"
        "MaxCUWidth                    : 64\n"
        "MaxCUHeight                   : 64\n"
        "MaxPartitionDepth             : 4\n"
        "QuadtreeTULog2MaxSize         : 5\n"
        "QuadtreeTULog2MinSize         : 2\n"
        "QuadtreeTUMaxDepthInter       : 3\n"
        "QuadtreeTUMaxDepthIntra       : 3\n"
        "#======== Coding Structure =============\n"
        "IntraPeriod                   : -1\n"
        "DecodingRefreshType           : 1\n"
        "GOPSize                       : 4\n"
        "ReWriteParamSetsFlag          : 1\n"
        "LambdaFromQpEnable            : 0\n"
        "#        Type POC QPoffset QPOffsetModelOff QPOffsetModelScale CbQPoffset CrQPoffset QPfactor tcOffsetDiv2 betaOffsetDiv2 temporal_id #ref_pics_active #ref_pics reference pictures predict\n"
        "Frame1:  P    1   0   0.0   0.0   0   0   1.0   0   0   0   1   1   -1   0\n"
        "Frame2:  P    2   0   0.0   0.0   0   0   1.0   0   0   0   1   1   -1   0\n"
        "Frame3:  P    3   0   0.0   0.0   0   0   1.0   0   0   0   1   1   -1   0\n"
        "Frame4:  P    4   0   0.0   0.0   0   0   1.0   0   0   0   1   1   -1   0\n"
        "#=========== Motion Search =============\n"
        "FastSearch                    : 1\n"
        "SearchRange                   : 64\n"
        "BipredSearchRange             : 4\n"
        "HadamardME                    : 1\n"
        "FEN                           : 1\n"
        "FDM                           : 1\n"
        "#======== Quantization =============\n"
        "QP                            : 32\n"
        "RDOQ                          : 1\n"
        "RDOQTS                        : 1\n"
        "TransformSkip                 : 1\n"
        "TransformSkipFast             : 1\n"
        "#=========== Misc. ============\n"
        "InternalBitDepth              : 8\n"
        "#=========== Coding Tools =================\n"
        "SAO                           : 1\n"
        "AMP                           : 1\n"
        "SAOLcuBoundary                : 0\n"
        "#============ Slices ================\n"
        "SliceMode                     : 0\n"
        "SliceArgument                 : 1500\n"
        "LFCrossSliceBoundaryFlag      : 1\n"
        "#============ PCM ================\n"
        "PCMEnabledFlag                : 0\n"
        "#============ Tiles ================\n"
        "TileUniformSpacing            : 0\n"
        "NumTileColumnsMinus1          : 0\n"
        "NumTileRowsMinus1             : 0\n"
        "LFCrossTileBoundaryFlag       : 1\n"
        "#============ WaveFront ================\n"
        "WaveFrontSynchro              : 0\n"
        "#=========== Quantization Matrix =================\n"
        "ScalingList                   : 0\n"
        "#============ Lossless ================\n"
        "TransquantBypassEnable        : 0\n"
        "CUTransquantBypassFlagForce   : 0\n"
        "### DO NOT ADD ANYTHING BELOW THIS LINE ###\n"
        "### DO NOT DELETE THE EMPTY LINE BELOW ###\n"
    )
    return cfg_path


def generate_bframe_yuv() -> Path:
    """Generate a 64x64, 9-frame YUV with translational motion for B-frame testing.

    A bright moving square slides left-to-right so B-frames see real bi-
    directional motion between the I and P reference frames.
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    data = bytearray()
    square = 16
    for f in range(9):
        y = np.full((HEIGHT, WIDTH), 16, dtype=np.uint8)
        cb = np.full((HEIGHT // 2, WIDTH // 2), 128, dtype=np.uint8)
        cr = np.full((HEIGHT // 2, WIDTH // 2), 128, dtype=np.uint8)

        sx = (f * 8) % (WIDTH - square)
        y[0:square, sx : sx + square] = 200
        y[square : 2 * square, sx : sx + square] = 160

        data.extend(y.tobytes())
        data.extend(cb.tobytes())
        data.extend(cr.tobytes())

    FIXTURE_YUV_BFRAMES.write_bytes(bytes(data))
    return FIXTURE_YUV_BFRAMES


def _write_bframe_cfg() -> Path:
    """Write an encoder config with a low-delay B-frame GOP (GOPSize=8)."""
    cfg_path = FIXTURE_ENC_CFG_BFRAMES
    cfg_path.write_text(
        "#======== Profile ================\n"
        "Profile                       : main\n"
        "#======== Unit definition ================\n"
        "MaxCUWidth                    : 64\n"
        "MaxCUHeight                   : 64\n"
        "MaxPartitionDepth             : 4\n"
        "QuadtreeTULog2MaxSize         : 5\n"
        "QuadtreeTULog2MinSize         : 2\n"
        "QuadtreeTUMaxDepthInter       : 3\n"
        "QuadtreeTUMaxDepthIntra       : 3\n"
        "#======== Coding Structure =============\n"
        "IntraPeriod                   : -1\n"
        "DecodingRefreshType           : 1\n"
        "GOPSize                       : 8\n"
        "ReWriteParamSetsFlag          : 1\n"
        "LambdaFromQpEnable            : 0\n"
        "#        Type POC QPoffset QPOffsetModelOff QPOffsetModelScale CbQPoffset CrQPoffset QPfactor tcOffsetDiv2 betaOffsetDiv2 temporal_id #ref_pics_active #ref_pics reference pictures predict\n"
        "Frame1:  B    1   5       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -9 -17 -25       0\n"
        "Frame2:  B    2   4       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -2 -10 -18       1      -1       5         1 1 1 0 1\n"
        "Frame3:  B    3   5       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -3 -11 -19       1      -1       5         0 1 1 1 1\n"
        "Frame4:  B    4   4       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -4 -12 -20       1      -1       5         0 1 1 1 1\n"
        "Frame5:  B    5   5       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -5 -13 -21       1      -1       5         0 1 1 1 1\n"
        "Frame6:  B    6   4       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -6 -14 -22       1      -1       5         0 1 1 1 1\n"
        "Frame7:  B    7   5       -6.5                      0.2590         0          0          1.0      0            0               0           4                4         -1 -7 -15 -23       1      -1       5         0 1 1 1 1\n"
        "Frame8:  B    8   1        0.0                      0.0            0          0          1.0      0            0               0           4                4         -1 -8 -16 -24       1      -1       5         0 1 1 1 1\n"
        "#=========== Motion Search =============\n"
        "FastSearch                    : 1\n"
        "SearchRange                   : 64\n"
        "BipredSearchRange             : 4\n"
        "HadamardME                    : 1\n"
        "FEN                           : 1\n"
        "FDM                           : 1\n"
        "#======== Quantization =============\n"
        "QP                            : 32\n"
        "RDOQ                          : 1\n"
        "RDOQTS                        : 1\n"
        "TransformSkip                 : 1\n"
        "TransformSkipFast             : 1\n"
        "#=========== Misc. ============\n"
        "InternalBitDepth              : 8\n"
        "#=========== Coding Tools =================\n"
        "SAO                           : 1\n"
        "AMP                           : 1\n"
        "SAOLcuBoundary                : 0\n"
        "#============ Slices ================\n"
        "SliceMode                     : 0\n"
        "SliceArgument                 : 1500\n"
        "LFCrossSliceBoundaryFlag      : 1\n"
        "#============ PCM ================\n"
        "PCMEnabledFlag                : 0\n"
        "#============ Tiles ================\n"
        "TileUniformSpacing            : 0\n"
        "NumTileColumnsMinus1          : 0\n"
        "NumTileRowsMinus1             : 0\n"
        "LFCrossTileBoundaryFlag       : 1\n"
        "#============ WaveFront ================\n"
        "WaveFrontSynchro              : 0\n"
        "#=========== Quantization Matrix =================\n"
        "ScalingList                   : 0\n"
        "#============ Lossless ================\n"
        "TransquantBypassEnable        : 0\n"
        "CUTransquantBypassFlagForce   : 0\n"
        "### DO NOT ADD ANYTHING BELOW THIS LINE ###\n"
        "### DO NOT DELETE THE EMPTY LINE BELOW ###\n"
    )
    return cfg_path


def generate_bframe_bitstream() -> Path | None:
    """Encode the B-frame YUV with a low-delay hierarchical B GOP.

    Returns the path to the real HEVC bitstream, or None if HM is not built.
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    if not FIXTURE_YUV_BFRAMES.exists():
        generate_bframe_yuv()

    try:
        from backend.hm_paths import get_encoder_path, get_decoder_path, get_hm_environment
        enc_exe = get_encoder_path()
        dec_exe = get_decoder_path()
    except FileNotFoundError:
        return None

    import subprocess

    env = get_hm_environment()
    cfg = _write_bframe_cfg()

    try:
        subprocess.run(
            [
                str(enc_exe), "-c", str(cfg),
                "-i", str(FIXTURE_YUV_BFRAMES),
                "-b", str(FIXTURE_HEVC_BFrames),
                "-o", str(FIXTURE_DIR / "test_64x64_9frames_bframes_recon.yuv"),
                "--SourceWidth=64", "--SourceHeight=64",
                "--FramesToBeEncoded=9", "--FrameRate=25",
                f"--TraceOutput={FIXTURE_ENC_TRACE_BFRAMES}",
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

        subprocess.run(
            [
                str(dec_exe),
                "-b", str(FIXTURE_HEVC_BFrames),
                "-o", str(FIXTURE_DIR / "test_64x64_9frames_bframes_trace.yuv"),
                f"--TraceOutput={FIXTURE_TRACE_HM_DEC_BFRAMES}",
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )
    except Exception:
        return None

    return FIXTURE_HEVC_BFrames


def generate_hm_bitstream() -> Path | None:
    """Encode the test YUV with the real HM encoder.

    Returns the path to the real HEVC bitstream, or None if HM is not built.
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    if not FIXURE_YUV.exists():
        generate_yuv()

    try:
        from backend.hm_paths import get_encoder_path, get_decoder_path, get_hm_environment
        enc_exe = get_encoder_path()
        dec_exe = get_decoder_path()
    except FileNotFoundError:
        return None

    import subprocess
    import sys
    import os

    env = get_hm_environment()

    cfg = _write_encoder_cfg()

    try:
        subprocess.run(
            [
                str(enc_exe), "-c", str(cfg),
                "-i", str(FIXURE_YUV),
                "-b", str(FIXTURE_HEVC_HM),
                "-o", str(FIXTURE_DIR / "test_64x64_5frames_recon.yuv"),
                "--SourceWidth=64", "--SourceHeight=64",
                "--FramesToBeEncoded=5", "--FrameRate=25",
                f"--TraceOutput={FIXTURE_ENC_TRACE}",
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

        subprocess.run(
            [
                str(dec_exe),
                "-b", str(FIXTURE_HEVC_HM),
                "-o", str(FIXTURE_YUV_HM_DEC),
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

        subprocess.run(
            [
                str(dec_exe),
                "-b", str(FIXTURE_HEVC_HM),
                "-o", str(FIXTURE_DIR / "test_64x64_5frames_dec_trace.yuv"),
                f"--TraceOutput={FIXTURE_TRACE_HM_DEC}",
            ],
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )
    except Exception:
        return None

    return FIXTURE_HEVC_HM


def _write_encoder_cfg() -> Path:
    """Write the encoder config file for the test sequence."""
    cfg_path = FIXTURE_ENC_CFG
    cfg_path.write_text(
        "#======== Profile ================\n"
        "Profile                       : main\n"
        "#======== Unit definition ================\n"
        "MaxCUWidth                    : 64\n"
        "MaxCUHeight                   : 64\n"
        "MaxPartitionDepth             : 4\n"
        "QuadtreeTULog2MaxSize         : 5\n"
        "QuadtreeTULog2MinSize         : 2\n"
        "QuadtreeTUMaxDepthInter       : 3\n"
        "QuadtreeTUMaxDepthIntra       : 3\n"
        "#======== Coding Structure =============\n"
        "IntraPeriod                   : 1\n"
        "DecodingRefreshType           : 1\n"
        "GOPSize                       : 1\n"
        "ReWriteParamSetsFlag          : 1\n"
        "#=========== Motion Search =============\n"
        "FastSearch                    : 1\n"
        "SearchRange                   : 64\n"
        "HadamardME                    : 1\n"
        "FEN                           : 1\n"
        "FDM                           : 1\n"
        "#======== Quantization =============\n"
        "QP                            : 32\n"
        "RDOQ                          : 1\n"
        "RDOQTS                        : 1\n"
        "#=========== Misc. ============\n"
        "InternalBitDepth              : 8\n"
        "#=========== Coding Tools =================\n"
        "SAO                           : 1\n"
        "AMP                           : 1\n"
        "TransformSkip                 : 1\n"
        "TransformSkipFast             : 1\n"
        "SAOLcuBoundary                : 0\n"
        "#============ Slices ================\n"
        "SliceMode                     : 0\n"
        "SliceArgument                 : 1500\n"
        "LFCrossSliceBoundaryFlag      : 1\n"
        "#============ PCM ================\n"
        "PCMEnabledFlag                : 0\n"
        "#============ Tiles ================\n"
        "TileUniformSpacing            : 0\n"
        "NumTileColumnsMinus1          : 0\n"
        "NumTileRowsMinus1             : 0\n"
        "LFCrossTileBoundaryFlag       : 1\n"
        "#============ WaveFront ================\n"
        "WaveFrontSynchro              : 0\n"
        "#=========== Quantization Matrix =================\n"
        "ScalingList                   : 0\n"
        "#============ Lossless ================\n"
        "TransquantBypassEnable        : 0\n"
        "CUTransquantBypassFlagForce   : 0\n"
        "### DO NOT ADD ANYTHING BELOW THIS LINE ###\n"
        "### DO NOT DELETE THE EMPTY LINE BELOW ###\n"
    )
    return cfg_path


if __name__ == "__main__":
    paths_dict = generate_all()
    for name, path in paths_dict.items():
        print(f"{name}: {path} ({path.stat().st_size} bytes)")
