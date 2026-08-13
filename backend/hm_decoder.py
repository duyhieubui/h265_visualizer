"""HM decoder backend.

Wraps the HM decoder executable as a subprocess and reads decoded YUV + trace.
Never exposes HM internals to the GUI — only returns generic Picture objects.

The HM decoder is invoked as an external process. Its working directory and
all output paths are confined to the project tree (see paths.py).
"""

from __future__ import annotations

import hashlib
import subprocess
import shutil
from pathlib import Path

from backend.base import CodecBackend
from backend.bitstream_parser import extract_nal_units
from backend.hm_paths import get_decoder_path, get_hm_environment
from backend.param_set_parser import parse_sps, parse_pps
from backend.slice_header_parser import parse_slice_header
from backend.trace_reader import TraceReader
from backend.hm_trace import trace_dict_to_picture
from model.ctu import CTU
from model.data_source import DataSource
from model.nal import is_vcl
from model.picture import Picture
from rendering.yuv_renderer import read_yuv_frame
import paths


class HMDecoderBackend(CodecBackend):
    """CodecBackend implementation using the HM reference decoder."""

    def __init__(self, hm_executable: str | Path | None = None) -> None:
        self._hm_exe = (
            Path(hm_executable)
            if hm_executable
            else get_decoder_path()
        )
        self._bitstream_path: Path | None = None
        self._yuv_path: Path | None = None
        self._trace_path: Path | None = None
        self._trace_reader: TraceReader | None = None
        self._width = 0
        self._height = 0
        self._bit_depth = 8
        self._ctu_size = 64
        self._yuv_data: bytes | None = None
        self._picture_count = 0

    def open(
        self, path: str | Path, trace_path: str | Path | None = None
    ) -> None:
        self._bitstream_path = Path(path)
        self._yuv_path = paths.OUTPUT_DIR / f"{self._bitstream_path.stem}_dec.yuv"
        if trace_path is not None:
            self._trace_path = Path(trace_path)
        else:
            self._trace_path = paths.TRACE_DIR / f"{self._bitstream_path.stem}.hmtrace"

        # Try to decode; if it fails but a trace exists, load trace-only
        decode_ok = True
        try:
            self._run_decoder(generate_trace=(trace_path is None))
        except (FileNotFoundError, subprocess.CalledProcessError):
            decode_ok = False

        if self._trace_path.exists():
            # If the trace file is empty/corrupt (decoder crashed mid-write),
            # fall back to SPS inference
            try:
                self._trace_reader = TraceReader(self._trace_path)
                self._trace_reader.open()
                self._picture_count = self._trace_reader.picture_count
                hdr = self._trace_reader.header
                self._width = hdr.width
                self._height = hdr.height
                self._bit_depth = hdr.bit_depth
                # C++ trace header may have width=0 if SPS wasn't available
                # at header-writing time; infer from bitstream as fallback
                if self._width == 0 or self._height == 0:
                    self._infer_dimensions()
            except (ValueError, EOFError):
                # Trace file is corrupt — fall back to SPS inference
                self._trace_reader = None
                if decode_ok:
                    self._infer_dimensions()
                else:
                    raise
        elif decode_ok:
            self._trace_reader = None
            self._infer_dimensions()
        else:
            # Decode failed and no trace — nothing we can do
            self._trace_reader = None
            raise

        if decode_ok and self._yuv_path.exists():
            self._yuv_data = self._yuv_path.read_bytes()
        else:
            self._yuv_data = None

        if self._trace_reader is None and self._yuv_data is not None:
            self._compute_frame_count_from_yuv()

    def _run_decoder(self, generate_trace: bool = True) -> None:
        if not self._hm_exe.exists():
            raise FileNotFoundError(
                f"HM decoder not found at {self._hm_exe}. "
                f"Build HM first: cmake -S third_party/HM -B build/hm && "
                f"cmake --build build/hm"
            )

        import os
        env = get_hm_environment()

        paths.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        cmd = [
            str(self._hm_exe),
            "-b", str(self._bitstream_path),
            "-o", str(self._yuv_path),
        ]

        if generate_trace:
            paths.TRACE_DIR.mkdir(parents=True, exist_ok=True)
            cmd.append("--TraceOutput=" + str(self._trace_path))

        subprocess.run(
            cmd,
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

    def _infer_dimensions(self) -> None:
        """Infer width/height/bit_depth/ctu_size from the bitstream's SPS.

        Parses the first SPS NAL unit (type 33) found in the Annex B
        bitstream to extract pic_width, pic_height, bit_depth, and ctu_size.
        """
        self._width = 0
        self._height = 0
        self._bit_depth = 8
        self._ctu_size = 64

        if self._bitstream_path is None or not self._bitstream_path.exists():
            return

        data = self._bitstream_path.read_bytes()
        nals = extract_nal_units(data)
        for nal in nals:
            if nal.nal_type == 33:  # SPS_NUT
                sps = parse_sps(nal.payload)
                self._width = sps.pic_width_in_luma_samples
                self._height = sps.pic_height_in_luma_samples
                self._bit_depth = sps.bit_depth_luma
                self._ctu_size = sps.ctu_size
                break

    def _compute_frame_count_from_yuv(self) -> None:
        if self._width == 0 or self._height == 0:
            self._picture_count = 0
            return

        bytes_per_sample = 1 if self._bit_depth <= 8 else 2
        y_size = self._width * self._height * bytes_per_sample
        cb_size = (self._width // 2) * (self._height // 2) * bytes_per_sample
        frame_size = y_size + 2 * cb_size
        self._picture_count = len(self._yuv_data) // frame_size if frame_size > 0 else 0

    def picture_count(self) -> int:
        return self._picture_count

    def load_picture(self, index: int) -> Picture:
        if self._trace_reader is not None:
            return self._load_picture_from_trace(index)
        return self._load_picture_from_yuv(index)

    def _load_picture_from_trace(self, index: int) -> Picture:
        raw = self._trace_reader.load_picture(index)
        source = (
            DataSource.ENCODER_TRACE
            if self._trace_reader.header.mode == "encoder"
            else DataSource.DECODER_TRACE
        )
        pic = trace_dict_to_picture(raw, source)
        if (
            pic.reconstructed_y is None
            or pic.reconstructed_cb is None
            or pic.reconstructed_cr is None
        ) and self._yuv_data is not None:
            self._attach_yuv(pic, index)
        return pic

    def _load_picture_from_yuv(self, index: int) -> Picture:
        result = read_yuv_frame(
            self._yuv_data,
            self._width,
            self._height,
            self._bit_depth,
            index,
        )
        if result is None:
            raise IndexError(f"Picture {index} out of range")
        y, cb, cr = result
        ctu_size = self._ctu_size if self._ctu_size > 0 else 64
        ctus = _make_ctu_grid(self._width, self._height, ctu_size)
        return Picture(
            poc=index,
            temporal_id=0,
            slice_type="UNKNOWN",
            width=self._width,
            height=self._height,
            bit_depth=self._bit_depth,
            reconstructed_y=y,
            reconstructed_cb=cb,
            reconstructed_cr=cr,
            ctus=ctus,
            source=DataSource.BITSTREAM,
        )

    def _attach_yuv(self, pic: Picture, index: int) -> None:
        if self._yuv_data is None:
            return
        result = read_yuv_frame(
            self._yuv_data,
            pic.width,
            pic.height,
            pic.bit_depth,
            index,
        )
        if result is not None:
            y, cb, cr = result
            if pic.reconstructed_y is None:
                pic.reconstructed_y = y
            if pic.reconstructed_cb is None:
                pic.reconstructed_cb = cb
            if pic.reconstructed_cr is None:
                pic.reconstructed_cr = cr

    def close(self) -> None:
        if self._trace_reader is not None:
            self._trace_reader.close()
            self._trace_reader = None
        self._yuv_data = None

    def find_picture_by_poc(self, poc: int) -> Picture | None:
        """Load a picture by POC value.

        Uses a POC-to-index cache to avoid re-loading all frames.
        """
        if not hasattr(self, '_poc_cache'):
            self._poc_cache: dict[int, int] = {}
        if poc in self._poc_cache:
            return self.load_picture(self._poc_cache[poc])

        for i in range(self._picture_count):
            pic = self.load_picture(i)
            self._poc_cache[pic.poc] = i
            if pic.poc == poc:
                return pic
        return None

    def get_ref_poc_lists(self, index: int) -> tuple[list[int], list[int]]:
        """Get reference POC lists (L0, L1) for the picture at the given index.

        Parses the slice header from the VCL NAL corresponding to this frame.
        Returns ([], []) if parsing fails.
        """
        if self._bitstream_path is None or not self._bitstream_path.exists():
            return [], []

        if not hasattr(self, '_cached_nals'):
            data = self._bitstream_path.read_bytes()
            self._cached_nals = extract_nal_units(data)
        nals = self._cached_nals

        if not hasattr(self, '_cached_sps'):
            self._cached_sps = None
            self._cached_pps = None
            self._cached_vcls = []
            for nal in nals:
                if nal.nal_type == 33 and self._cached_sps is None:
                    try:
                        self._cached_sps = parse_sps(nal.payload)
                    except Exception:
                        pass
                elif nal.nal_type == 34 and self._cached_pps is None:
                    try:
                        self._cached_pps = parse_pps(nal.payload)
                    except Exception:
                        pass
                elif is_vcl(nal.nal_type):
                    self._cached_vcls.append(nal)

        sps = self._cached_sps
        pps = self._cached_pps
        vcl_nals = self._cached_vcls

        if sps is None or pps is None or index >= len(vcl_nals):
            return [], []

        nal = vcl_nals[index]
        try:
            sh = parse_slice_header(nal.payload, sps, pps, nal.nal_type)
            l0 = sh.get_ref_pocs_l0(sh.poc)
            l1 = sh.get_ref_pocs_l1(sh.poc)
            return l0, l1
        except Exception:
            return [], []

    @staticmethod
    def bitstream_hash(path: str | Path) -> str:
        """Compute SHA-256 of a bitstream for trace correlation."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()


def _make_ctu_grid(width: int, height: int, ctu_size: int) -> list[CTU]:
    """Create a grid of empty CTUs covering the picture.

    Used in bitstream-only mode (no trace) so the CTU overlay can render.
    Each CTU has position and size but no CU/PU/TU children.
    """
    ctus: list[CTU] = []
    addr = 0
    for y in range(0, height, ctu_size):
        for x in range(0, width, ctu_size):
            w = min(ctu_size, width - x)
            h = min(ctu_size, height - y)
            ctus.append(CTU(address=addr, x=x, y=y, width=w, height=h))
            addr += 1
    return ctus
