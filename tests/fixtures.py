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
    return {"yuv": yuv, "hevc": hevc, "trace": trace}


if __name__ == "__main__":
    paths_dict = generate_all()
    for name, path in paths_dict.items():
        print(f"{name}: {path} ({path.stat().st_size} bytes)")
