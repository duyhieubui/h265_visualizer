"""Integration tests: full pipeline from bitstream parsing to trace loading.

These tests use generated fixtures (no HM build required) to verify the
end-to-end data flow: HEVC bitstream → NAL parser → trace reader → model.
"""

from __future__ import annotations

import numpy as np
import pytest

from backend.bitstream_parser import extract_nal_units, parse_bitstream
from backend.correlation import check_correlation, compute_sha256
from backend.dummy_hierarchy import generate_dummy_picture
from backend.hm_trace import picture_to_trace_dict, trace_dict_to_picture
from backend.trace_reader import TraceReader, TraceWriter
from model.data_source import DataSource
from model.nal import is_vcl
from rendering.yuv_renderer import read_yuv_frame, yuv420_to_rgb
from tests.fixtures import (
    FIXTURE_DIR,
    FIXURE_YUV,
    FIXTURE_HEVC,
    FIXTURE_TRACE,
    HEIGHT,
    WIDTH,
    FRAMES,
    generate_all,
)


@pytest.fixture(scope="module", autouse=True)
def _ensure_fixtures():
    """Generate test fixtures before running integration tests."""
    generate_all()
    yield


class TestBitstreamParsing:
    """Integration: parse the synthetic HEVC bitstream."""

    def test_parse_bitstream_file(self):
        bs = parse_bitstream(FIXTURE_HEVC)
        assert bs.nal_count > 0

    def test_has_vps_sps_pps(self):
        bs = parse_bitstream(FIXTURE_HEVC)
        assert len(bs.vps_units()) >= 1
        assert len(bs.sps_units()) >= 1
        assert len(bs.pps_units()) >= 1

    def test_has_vcl_nals(self):
        bs = parse_bitstream(FIXTURE_HEVC)
        assert len(bs.vcl_units()) >= FRAMES

    def test_nal_types(self):
        bs = parse_bitstream(FIXTURE_HEVC)
        nal_types = [n.nal_type for n in bs.nal_units]
        assert 32 in nal_types  # VPS
        assert 33 in nal_types  # SPS
        assert 34 in nal_types  # PPS
        assert 19 in nal_types  # IDR_W_RADL

    def test_nal_offsets_are_monotonic(self):
        bs = parse_bitstream(FIXTURE_HEVC)
        offsets = [n.offset for n in bs.nal_units]
        assert offsets == sorted(offsets)

    def test_nal_payloads_not_empty(self):
        bs = parse_bitstream(FIXTURE_HEVC)
        for nal in bs.nal_units:
            assert nal.size > 0


class TestTraceLoading:
    """Integration: load the synthetic .hmtrace file."""

    def test_open_trace(self):
        reader = TraceReader(FIXTURE_TRACE)
        reader.open()
        assert reader.picture_count == FRAMES
        reader.close()

    def test_header_fields(self):
        reader = TraceReader(FIXTURE_TRACE)
        reader.open()
        hdr = reader.header
        assert hdr.hm_version == "HM-18.0"
        assert hdr.width == WIDTH
        assert hdr.height == HEIGHT
        assert hdr.bit_depth == 8
        reader.close()

    def test_load_each_picture(self):
        reader = TraceReader(FIXTURE_TRACE)
        reader.open()
        for i in range(FRAMES):
            pic_data = reader.load_picture(i)
            assert pic_data["poc"] == i
        reader.close()

    def test_lazy_load_last_picture(self):
        reader = TraceReader(FIXTURE_TRACE)
        reader.open()
        pic_data = reader.load_picture(FRAMES - 1)
        assert pic_data["poc"] == FRAMES - 1
        reader.close()

    def test_trace_has_ctus(self):
        reader = TraceReader(FIXTURE_TRACE)
        reader.open()
        pic_data = reader.load_picture(0)
        assert "ctus" in pic_data
        assert len(pic_data["ctus"]) > 0
        reader.close()


class TestBitstreamTraceCorrelation:
    """Integration: verify hash correlation between bitstream and trace."""

    def test_correlation_passes(self):
        assert check_correlation(FIXTURE_HEVC, FIXTURE_TRACE) is True

    def test_bitstream_hash_stored_in_trace(self):
        bs_hash = compute_sha256(FIXTURE_HEVC)
        with TraceReader(FIXTURE_TRACE) as reader:
            assert reader.header.bitstream_hash == bs_hash


class TestYuvRendering:
    """Integration: read and render the test YUV file."""

    def test_read_all_frames(self):
        data = FIXURE_YUV.read_bytes()
        for i in range(FRAMES):
            result = read_yuv_frame(data, WIDTH, HEIGHT, 8, i)
            assert result is not None
            y, cb, cr = result
            assert y.shape == (HEIGHT, WIDTH)
            assert cb.shape == (HEIGHT // 2, WIDTH // 2)
            assert cr.shape == (HEIGHT // 2, WIDTH // 2)

    def test_render_to_rgb(self):
        data = FIXURE_YUV.read_bytes()
        y, cb, cr = read_yuv_frame(data, WIDTH, HEIGHT, 8, 0)
        rgb = yuv420_to_rgb(y, cb, cr, bit_depth=8)
        assert rgb.shape == (HEIGHT, WIDTH, 3)
        assert rgb.dtype == np.uint8

    def test_frame_content_differs(self):
        data = FIXURE_YUV.read_bytes()
        y0, _, _ = read_yuv_frame(data, WIDTH, HEIGHT, 8, 0)
        y1, _, _ = read_yuv_frame(data, WIDTH, HEIGHT, 8, 1)
        assert not np.array_equal(y0, y1)


class TestTraceModelRoundtrip:
    """Integration: trace → model → trace → model roundtrip."""

    def test_picture_roundtrip_through_trace(self):
        original = generate_dummy_picture(64, 64, ctu_size=64, poc=3, slice_type="P")
        trace_dict = picture_to_trace_dict(original)

        writer = TraceWriter(FIXTURE_DIR / "roundtrip.hmtrace")
        from model.trace import TraceHeader
        from backend.trace_reader import TRACE_MAGIC, TRACE_VERSION
        writer.write_header(TraceHeader(
            magic=TRACE_MAGIC.decode("ascii"),
            version=TRACE_VERSION,
            hm_version="HM-18.0",
            mode="decoder",
            bitstream_hash="test",
            width=64, height=64, bit_depth=8, chroma_format=1,
            creation_date="2025-01-01",
        ))
        writer.write_picture(trace_dict)
        writer.close()

        with TraceReader(FIXTURE_DIR / "roundtrip.hmtrace") as reader:
            loaded = reader.load_picture(0)
            pic = trace_dict_to_picture(loaded)

        assert pic.poc == original.poc
        assert pic.slice_type == original.slice_type
        assert pic.width == original.width
        assert pic.height == original.height
        assert len(pic.ctus) == len(original.ctus)
        assert pic.source == DataSource.DECODER_TRACE

    def test_block_selection_after_trace_load(self):
        original = generate_dummy_picture(64, 64, ctu_size=64, poc=0, slice_type="I")
        trace_dict = picture_to_trace_dict(original)

        writer = TraceWriter(FIXTURE_DIR / "blocksel.hmtrace")
        from model.trace import TraceHeader
        from backend.trace_reader import TRACE_MAGIC, TRACE_VERSION
        writer.write_header(TraceHeader(
            magic=TRACE_MAGIC.decode("ascii"),
            version=TRACE_VERSION,
            hm_version="HM-18.0",
            mode="decoder",
            bitstream_hash="test",
            width=64, height=64, bit_depth=8, chroma_format=1,
            creation_date="2025-01-01",
        ))
        writer.write_picture(trace_dict)
        writer.close()

        with TraceReader(FIXTURE_DIR / "blocksel.hmtrace") as reader:
            loaded = reader.load_picture(0)
            pic = trace_dict_to_picture(loaded)

        block = pic.find_block(10, 10, level="AUTO")
        assert block is not None
        assert hasattr(block, "depth")
        assert block.depth >= 0
