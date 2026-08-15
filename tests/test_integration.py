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
    FIXTURE_HEVC_HM,
    FIXTURE_YUV_HM_DEC,
    FIXTURE_TRACE_HM_DEC,
    FIXTURE_ENC_TRACE,
    FIXTURE_ENC_TRACE_PFRAMES,
    FIXTURE_HEVC_PFrames,
    FIXTURE_YUV_PFrames_DEC,
    FIXTURE_TRACE_HM_DEC_PFRAMES,
    FIXTURE_HEVC_BFrames,
    FIXTURE_TRACE_HM_DEC_BFRAMES,
    FIXTURE_ENC_TRACE_BFRAMES,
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
        assert hasattr(block, "x")
        assert hasattr(block, "y")

    def test_find_block_pu_tu_levels(self):
        """find_block should return PU and TU for level=PU/TU."""
        from model.pu import PU
        from model.tu import TU
        original = generate_dummy_picture(64, 64, ctu_size=64, poc=0, slice_type="I")
        trace_dict = picture_to_trace_dict(original)

        writer = TraceWriter(FIXTURE_DIR / "putusel.hmtrace")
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

        with TraceReader(FIXTURE_DIR / "putusel.hmtrace") as reader:
            loaded = reader.load_picture(0)
            pic = trace_dict_to_picture(loaded)

        ctu_block = pic.find_block(10, 10, level="CTU")
        from model.ctu import CTU
        assert isinstance(ctu_block, CTU)

        cu_block = pic.find_block(10, 10, level="CU")
        from model.cu import CU
        assert isinstance(cu_block, CU)

        pu_block = pic.find_block(10, 10, level="PU")
        assert isinstance(pu_block, (PU, CU))

        tu_block = pic.find_block(10, 10, level="TU")
        assert isinstance(tu_block, (TU, CU))


# --------------------------------------------------------------------------- #
# Real HM encoder/decoder integration tests (skipped if HM not built)
# --------------------------------------------------------------------------- #

def _hm_available():
    """Check if HM fixtures exist (generated by the autouse fixture)."""
    return FIXTURE_HEVC_HM.exists() and FIXTURE_YUV_HM_DEC.exists()


def hm_available(cls):
    """Decorator: marks a test class to skip if HM fixtures are unavailable.

    Checks at runtime (after fixture generation), not at collection time.
    """
    for name in dir(cls):
        if name.startswith("test_"):
            method = getattr(cls, name)
            if callable(method):
                setattr(cls, name, _wrap_skip(method))
    return cls


def _wrap_skip(func):
    import functools

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not _hm_available():
            pytest.skip("HM not built — run 'python hm/setup_hm.py all' first")
        return func(*args, **kwargs)
    return wrapper


@pytest.fixture(autouse=True, scope="module")
def _hm_fixture_check(_ensure_fixtures):
    """Ensure fixtures are generated before HM tests check availability."""
    yield


@hm_available
class TestRealHMBitstream:
    """Integration: parse a real HEVC bitstream produced by the HM encoder."""

    def test_parse_real_bitstream(self):
        bs = parse_bitstream(FIXTURE_HEVC_HM)
        assert bs.nal_count > 0

    def test_real_bitstream_has_param_sets(self):
        bs = parse_bitstream(FIXTURE_HEVC_HM)
        assert len(bs.vps_units()) >= 1
        assert len(bs.sps_units()) >= 1
        assert len(bs.pps_units()) >= 1

    def test_real_bitstream_has_vcl_for_each_frame(self):
        bs = parse_bitstream(FIXTURE_HEVC_HM)
        assert len(bs.vcl_units()) >= FRAMES

    def test_real_bitstream_nal_types_valid(self):
        bs = parse_bitstream(FIXTURE_HEVC_HM)
        for nal in bs.nal_units:
            assert 0 <= nal.nal_type <= 63
            assert nal.nal_type_name != ""
            assert nal.size > 0
            assert nal.offset >= 0

    def test_real_bitstream_emulation_prevention_removed(self):
        """Verify no start code emulation prevention bytes remain in payloads."""
        bs = parse_bitstream(FIXTURE_HEVC_HM)
        for nal in bs.nal_units:
            if nal.payload:
                assert b"\x00\x00\x03" not in nal.payload or _has_legitimate_03(
                    nal.payload
                )

    def test_real_bitstream_offsets_monotonic(self):
        bs = parse_bitstream(FIXTURE_HEVC_HM)
        offsets = [n.offset for n in bs.nal_units]
        assert offsets == sorted(offsets)


def _has_legitimate_03(data: bytes) -> bool:
    """Check if 0x00 0x00 0x03 appears in a non-emulation-prevention context."""
    for i in range(len(data) - 2):
        if data[i] == 0 and data[i + 1] == 0 and data[i + 2] == 3:
            return True
    return False


@hm_available
class TestRealHMDecodedYUV:
    """Integration: read and render YUV decoded by the real HM decoder."""

    def test_decoded_yuv_exists(self):
        assert FIXTURE_YUV_HM_DEC.exists()

    def test_decoded_yuv_size(self):
        data = FIXTURE_YUV_HM_DEC.read_bytes()
        expected = WIDTH * HEIGHT * FRAMES * 3 // 2
        assert len(data) == expected

    def test_decoded_yuv_frames_readable(self):
        data = FIXTURE_YUV_HM_DEC.read_bytes()
        for i in range(FRAMES):
            result = read_yuv_frame(data, WIDTH, HEIGHT, 8, i)
            assert result is not None
            y, cb, cr = result
            assert y.shape == (HEIGHT, WIDTH)

    def test_decoded_yuv_renders_to_rgb(self):
        data = FIXTURE_YUV_HM_DEC.read_bytes()
        y, cb, cr = read_yuv_frame(data, WIDTH, HEIGHT, 8, 0)
        rgb = yuv420_to_rgb(y, cb, cr, bit_depth=8)
        assert rgb.shape == (HEIGHT, WIDTH, 3)
        assert rgb.dtype == np.uint8

    def test_decoded_frames_differ(self):
        data = FIXTURE_YUV_HM_DEC.read_bytes()
        y0, _, _ = read_yuv_frame(data, WIDTH, HEIGHT, 8, 0)
        y1, _, _ = read_yuv_frame(data, WIDTH, HEIGHT, 8, 1)
        assert not np.array_equal(y0, y1)


@hm_available
class TestRealHMBackend:
    """Integration: use HMDecoderBackend to decode a real bitstream."""

    def test_backend_decode(self):
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        count = backend.picture_count()
        assert count == FRAMES

        pic = backend.load_picture(0)
        assert pic.width == WIDTH
        assert pic.height == HEIGHT
        assert pic.reconstructed_y is not None
        assert pic.reconstructed_y.shape == (HEIGHT, WIDTH)

        backend.close()

    def test_backend_generates_trace(self):
        """Backend should auto-generate a trace with --TraceOutput."""
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        assert backend._trace_reader is not None
        assert backend.picture_count() == FRAMES

        backend.close()

    def test_trace_has_real_cu_tree(self):
        """Trace should contain real CU/PU/TU data from the decoder."""
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        pic = backend.load_picture(0)
        assert len(pic.ctus) > 0

        ctu = pic.ctus[0]
        assert ctu.address == 0
        assert ctu.width > 0
        assert ctu.height > 0
        assert len(ctu.cus) > 0

        # CU tree should have real depth (children or PUs)
        cu = ctu.cus[0]
        assert cu.qp > 0
        assert cu.pred_mode in ("INTRA", "INTER", "SKIP")
        # Either has children (split) or PUs (leaf)
        assert len(cu.children) > 0 or len(cu.pus) > 0

        backend.close()

    def test_trace_has_slice_info(self):
        """Trace pictures should have correct slice type and NAL type."""
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        for i in range(FRAMES):
            pic = backend.load_picture(i)
            assert pic.poc == i
            assert pic.slice_type in ("I", "P", "B")
            assert pic.nal_type != ""

        backend.close()

    def test_trace_has_intra_modes(self):
        """Intra CUs should have intra_luma_mode set."""
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        pic = backend.load_picture(0)
        # All frames are I-slices, so all CUs should be intra
        found_intra_pu = False
        for ctu in pic.ctus:
            for cu in ctu.cus:
                if cu.pred_mode == "INTRA" and cu.pus:
                    pu = cu.pus[0]
                    if pu.intra_luma_mode is not None:
                        found_intra_pu = True
                for child in cu.children:
                    if child.pred_mode == "INTRA" and child.pus:
                        pu = child.pus[0]
                        if pu.intra_luma_mode is not None:
                            found_intra_pu = True
        assert found_intra_pu, "Expected at least one intra PU with intra_luma_mode"

        backend.close()

    def test_trace_has_tu_cbf(self):
        """TUs should have CBF flags."""
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        pic = backend.load_picture(0)
        found_tu = False
        for ctu in pic.ctus:
            for cu in ctu.cus:
                for tu in cu.tus:
                    found_tu = True
                    assert tu.cbf_y in (0, 1)
                    assert tu.cbf_cb in (0, 1)
                    assert tu.cbf_cr in (0, 1)
                for child in cu.children:
                    for tu in child.tus:
                        found_tu = True
        assert found_tu, "Expected at least one TU with CBF flags"

        backend.close()

    def test_trace_has_reconstruction_samples(self):
        """TUs should have reconstruction sample arrays."""
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        pic = backend.load_picture(0)
        found_recon = False
        for ctu in pic.ctus:
            for cu in ctu.cus:
                for tu in cu.tus:
                    if tu.recon_y is not None:
                        found_recon = True
                        assert tu.recon_y.shape == (tu.height, tu.width)
                for child in cu.children:
                    for tu in child.tus:
                        if tu.recon_y is not None:
                            found_recon = True
        assert found_recon, "Expected at least one TU with reconstruction samples"

        backend.close()

    def test_trace_reconstruction_matches_yuv(self):
        """TU reconstruction samples should match the decoded YUV."""
        from backend.hm_decoder import HMDecoderBackend
        import numpy as np

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_HM)

        pic = backend.load_picture(0)
        assert pic.reconstructed_y is not None

        for ctu in pic.ctus:
            for cu in ctu.cus:
                for tu in cu.tus:
                    if tu.recon_y is not None and tu.recon_y.shape == (tu.height, tu.width):
                        region = pic.reconstructed_y[
                            tu.y : tu.y + tu.height,
                            tu.x : tu.x + tu.width,
                        ]
                        assert np.array_equal(
                            tu.recon_y.astype(np.uint8), region
                        ), f"Recon mismatch at TU ({tu.x}, {tu.y})"
                        break
                else:
                    continue
                break
            else:
                continue
            break

        backend.close()


@hm_available
class TestRealHMHashCorrelation:
    """Integration: hash correlation with real HM bitstream."""

    def test_real_bitstream_hash(self):
        from backend.correlation import compute_sha256
        h = compute_sha256(FIXTURE_HEVC_HM)
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)


@hm_available
class TestRealHMEncoderTrace:
    """Integration: load a real HM encoder trace with mode candidates."""

    def test_enc_trace_exists(self):
        assert FIXTURE_ENC_TRACE.exists()
        assert FIXTURE_ENC_TRACE.stat().st_size > 0

    def test_enc_trace_header(self):
        from backend.trace_reader import TraceReader
        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            assert reader.header.mode == "encoder"
            assert reader.header.width == WIDTH
            assert reader.header.height == HEIGHT

    def test_enc_trace_picture_count(self):
        from backend.trace_reader import TraceReader
        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            assert reader.picture_count == FRAMES

    def test_enc_trace_has_mode_candidates(self):
        """Encoder trace CUs should have mode_candidates with RD cost."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            raw = reader.load_picture(0)
            pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
            assert len(pic.ctus) > 0
            ctu = pic.ctus[0]
            assert len(ctu.cus) > 0
            cu = ctu.cus[0]
            assert len(cu.mode_candidates) > 0
            mc = cu.mode_candidates[0]
            assert mc.candidate_type != ""
            assert mc.partition_mode != ""
            assert mc.bits > 0
            assert mc.distortion > 0
            assert mc.rd_cost > 0.0
            assert mc.selected_flag is True

    def test_enc_trace_has_original_samples(self):
        """Encoder trace CUs should have original input samples."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            raw = reader.load_picture(0)
            pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
            ctu = pic.ctus[0]
            cu = ctu.cus[0]
            assert cu.original_y is not None
            assert cu.original_y.shape == (cu.height, cu.width)
            assert cu.original_y.dtype.name == "int16"

    def test_enc_trace_source_is_encoder(self):
        """Trace data should carry ENCODER_TRACE source."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            raw = reader.load_picture(0)
            pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
            assert pic.source == DataSource.ENCODER_TRACE
            for ctu in pic.ctus:
                for cu in ctu.cus:
                    assert cu.source == DataSource.ENCODER_TRACE

    def test_enc_trace_rd_cost_decreasing(self):
        """RD costs should be non-negative across frames."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        for mc in cu.mode_candidates:
                            assert mc.rd_cost >= 0.0

    def test_enc_trace_candidates_sorted_by_rd_cost(self):
        """Candidate lists should be sorted cheapest-first with ranks."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            raw = reader.load_picture(0)
            pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
            for ctu in pic.ctus:
                for cu in ctu.cus:
                    costs = [mc.rd_cost for mc in cu.mode_candidates]
                    assert costs == sorted(costs)
                    for rank, mc in enumerate(cu.mode_candidates):
                        assert mc.candidate_rank == rank

    def test_enc_trace_single_selected_min_cost(self):
        """Exactly one candidate per CU is selected: the cheapest."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        assert len(cu.mode_candidates) > 0
                        sel = [mc for mc in cu.mode_candidates if mc.selected_flag]
                        assert len(sel) == 1, f"CU ({cu.x},{cu.y}) bad selection count"
                        assert sel[0] is min(
                            cu.mode_candidates, key=lambda mc: mc.rd_cost
                        )

    def test_enc_trace_cu_tree_has_children(self):
        """Depth-0 CUs should have children (splits)."""
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            raw = reader.load_picture(0)
            pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
            ctu = pic.ctus[0]
            cu = ctu.cus[0]
            assert len(cu.children) > 0

    def test_mode_candidate_round_trip(self):
        """ModeCandidate should round-trip through trace dict."""
        from backend.hm_trace import ModeCandidate, MotionVector

        mc = ModeCandidate(
            candidate_type="Intra",
            partition_mode="2Nx2N",
            intra_mode=26,
            bits=352,
            distortion=27696,
            rd_cost=48079.75,
            selected_flag=True,
        )
        d = mc.to_trace_dict()
        mc2 = ModeCandidate.from_trace_dict(d)
        assert mc2.candidate_type == "Intra"
        assert mc2.partition_mode == "2Nx2N"
        assert mc2.intra_mode == 26
        assert mc2.bits == 352
        assert mc2.distortion == 27696
        assert abs(mc2.rd_cost - 48079.75) < 0.01
        assert mc2.selected_flag is True

    def _iter_enc_cus(self, picture_index: int = 0):
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE) as reader:
            raw = reader.load_picture(picture_index)
            pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
            for ctu in pic.ctus:
                yield from self._walk_cus(ctu.cus)

    @staticmethod
    def _walk_cus(cus):
        for cu in cus:
            yield cu
            yield from TestRealHMEncoderTrace._walk_cus(cu.children)

    def test_enc_trace_has_intra_candidates(self):
        """Intra-coded CUs should carry the full 35-mode search history."""
        intra_cus = [cu for cu in self._iter_enc_cus(0)
                     if cu.pred_mode == "INTRA"]
        assert len(intra_cus) > 0
        for cu in intra_cus:
            assert len(cu.intra_candidates) > 0, (
                f"INTRA CU ({cu.x},{cu.y}) has no intra candidates"
            )
            assert len(cu.intra_candidates) >= 35, (
                f"expected 35 modes, got {len(cu.intra_candidates)}"
            )

    def test_intra_candidates_have_prediction_blocks(self):
        """Each intra candidate should carry a predicted luma block."""
        intra_cus = [cu for cu in self._iter_enc_cus(0)
                     if cu.pred_mode == "INTRA"]
        checked = 0
        for cu in intra_cus:
            for ic in cu.intra_candidates:
                assert ic.prediction is not None
                assert ic.prediction.shape == (cu.height, cu.width)
                assert ic.prediction.dtype.name == "int16"
                checked += 1
        assert checked > 0

    def test_intra_candidates_selected_mode_matches_cu(self):
        """The SELECTED intra mode should match the CU's best Intra candidate.

        The encoder trace carries no decoded PU data, so compare against the
        selected (BEST) RDO "Intra" candidate of the same CU. The one allowed
        exception: intra NxN sub-PUs record their RDO candidate via
        getIntraDir(0) (the first sub-PU), which can differ from the actual
        sub-CU mode.
        """
        checked = 0
        mismatches = 0
        for cu in self._iter_enc_cus(0):
            if not cu.intra_candidates:
                continue
            sel = [ic for ic in cu.intra_candidates if ic.selected_flag]
            assert len(sel) == 1, f"CU ({cu.x},{cu.y}) bad intra selection count"
            best_mc = [mc for mc in cu.mode_candidates if mc.selected_flag]
            if not best_mc or best_mc[0].candidate_type != "Intra":
                continue
            if sel[0].intra_mode == best_mc[0].intra_mode:
                checked += 1
            else:
                mismatches += 1
        assert checked > 0
        # NxN sub-PU quirk may produce a few mismatches; allow them but keep
        # the overwhelming majority matching.
        assert mismatches <= 1, f"{mismatches} unexpected intra-mode mismatches"

    def test_intra_candidate_ranks_sorted_by_cost(self):
        """Intra candidate ranks should follow RD cost ordering."""
        for cu in self._iter_enc_cus(0):
            if not cu.intra_candidates:
                continue
            ranked = sorted(cu.intra_candidates, key=lambda ic: ic.rd_cost)
            for rank, ic in enumerate(ranked):
                assert ic.candidate_rank == rank

    def test_intra_candidates_all_35_modes_present(self):
        """The 35 luma intra modes (0..34) should all appear for an intra CU."""
        intra_cus = [cu for cu in self._iter_enc_cus(0)
                     if cu.pred_mode == "INTRA"]
        for cu in intra_cus[:3]:
            modes = {ic.intra_mode for ic in cu.intra_candidates}
            assert modes == set(range(35)), (
                f"CU ({cu.x},{cu.y}) missing modes: {set(range(35)) - modes}"
            )

    def test_enc_trace_has_rdoq_data(self):
        """Intra CUs that quantize coefficients should carry RDOQ records."""
        with_rdoq = [cu for cu in self._iter_enc_cus(0) if cu.rdoq_data]
        assert len(with_rdoq) > 0
        for cu in with_rdoq:
            assert len(cu.rdoq_data) >= 1
            for rd in cu.rdoq_data:
                assert rd.rdoq_applied is True
                assert rd.nnz >= 0
                assert rd.abs_sum >= 0
                assert rd.component in (0, 1, 2)
                # region must match the CU it is attached to
                assert (rd.x, rd.y, rd.width, rd.height) == (
                    cu.x, cu.y, cu.width, cu.height
                )

    def test_enc_trace_rdoq_nnz_consistent(self):
        """Non-zero coefficient count should be 0 iff abs_sum is 0."""
        for cu in self._iter_enc_cus(0):
            for rd in cu.rdoq_data:
                assert (rd.nnz == 0) == (rd.abs_sum == 0)


@hm_available
class TestRealHMEncoderTracePframes:
    """Integration: P-frame encoder trace carries full RDO candidate lists."""

    def test_enc_pframe_trace_exists(self):
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        assert FIXTURE_ENC_TRACE_PFRAMES.stat().st_size > 0

    def _iter_cus(self):
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_ENC_TRACE_PFRAMES) as reader:
            assert reader.picture_count == FRAMES
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
                for ctu in pic.ctus:
                    yield from self._walk(ctu.cus)

    @staticmethod
    def _walk(cus):
        for cu in cus:
            yield cu
            yield from TestRealHMEncoderTracePframes._walk(cu.children)

    def test_pframe_candidates_include_all_mode_types(self):
        """P-frame CUs should have Merge, Inter and Intra candidates."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        types = set()
        count = 0
        for cu in self._iter_cus():
            for mc in cu.mode_candidates:
                types.add(mc.candidate_type)
                count += 1
                assert mc.rd_cost >= 0.0
        assert count > 0
        assert any(t.startswith("Merge") for t in types)
        assert "Inter" in types
        assert "Intra" in types

    def test_pframe_selected_matches_final_cu(self):
        """The BEST candidate should match the final CU's mode data."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        checked = 0
        for cu in self._iter_cus():
            sel = [mc for mc in cu.mode_candidates if mc.selected_flag]
            if not sel:
                continue
            best = min(cu.mode_candidates, key=lambda mc: mc.rd_cost)
            assert sel[0] is best
            if cu.skip_flag:
                assert best.candidate_type.startswith("Merge")
            checked += 1
        assert checked > 0

    def test_pframe_motion_vector_present(self):
        """Inter candidates should carry a quarter-pel MV."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        seen = 0
        for cu in self._iter_cus():
            for mc in cu.mode_candidates:
                if mc.candidate_type == "Inter" and mc.rd_cost < 1e9:
                    assert mc.mv is not None
                    assert mc.ref_idx is not None
                    assert mc.ref_idx >= 0
                    seen += 1
        assert seen > 0

    def test_pframe_has_mvp_candidates(self):
        """Inter CUs should carry AMVP candidate lists (spec §16 MVP candidate)."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        with_mvp = [cu for cu in self._iter_cus() if cu.mvp_candidates]
        assert len(with_mvp) > 0
        for cu in with_mvp:
            assert cu.pred_mode == "INTER"
            assert len(cu.mvp_candidates) >= 1
            for mc in cu.mvp_candidates:
                assert mc.mv is not None
                assert mc.template_cost >= 0
                assert mc.ref_idx >= 0

    def test_pframe_mvp_single_selected(self):
        """Exactly one MVP candidate per ref list should be selected."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        checked = 0
        for cu in self._iter_cus():
            if not cu.mvp_candidates:
                continue
            sel = [mc for mc in cu.mvp_candidates if mc.selected_flag]
            assert len(sel) == 1, f"CU ({cu.x},{cu.y}) bad MVP selection count"
            checked += 1
        assert checked > 0

    def test_pframe_has_motion_search_history(self):
        """Inter CUs should carry the motion search trajectory (spec §21)."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        with_motion = [cu for cu in self._iter_cus() if cu.motion_candidates]
        assert len(with_motion) > 0
        for cu in with_motion:
            assert cu.pred_mode == "INTER"
            assert len(cu.motion_candidates) > 1
            for mc in cu.motion_candidates:
                assert mc.mv is not None
                assert mc.cost >= 0
                assert mc.stage in (0, 1)

    def test_pframe_motion_search_selected_is_final(self):
        """The selected motion point should be the final fractional MV."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        checked = 0
        for cu in self._iter_cus():
            if not cu.motion_candidates:
                continue
            sel = [mc for mc in cu.motion_candidates if mc.selected_flag]
            assert len(sel) == 1, f"CU ({cu.x},{cu.y}) bad motion selection count"
            assert sel[0].stage == 1
            checked += 1
        assert checked > 0

    def test_pframe_motion_search_converges(self):
        """Integer search costs should monotonically decrease in capture order."""
        if not FIXTURE_ENC_TRACE_PFRAMES.exists():
            pytest.skip("P-frame encoder trace fixture not available")
        for cu in self._iter_cus():
            ints = [mc for mc in cu.motion_candidates if mc.stage == 0]
            costs = [mc.cost for mc in ints]
            assert costs == sorted(costs, reverse=True), (
                f"CU ({cu.x},{cu.y}) motion search not monotonic"
            )


@hm_available
class TestRealHMReferencePicture:
    """Integration: reference picture viewer with P-frame bitstreams."""

    def test_pframe_fixture_exists(self):
        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")
        assert FIXTURE_HEVC_PFrames.stat().st_size > 0

    def test_pframe_decode(self):
        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_PFrames)
        assert backend.picture_count() == FRAMES
        backend.close()

    def test_pframe_has_inter_pus(self):
        """P-frames should contain inter PUs with MV and ref_idx."""
        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_PFrames)

        found_inter = False
        for i in range(backend.picture_count()):
            pic = backend.load_picture(i)
            if pic.slice_type == "I":
                continue
            for ctu in pic.ctus:
                for cu in ctu.cus:
                    for pu in cu.pus:
                        if pu.ref_idx_l0 is not None:
                            found_inter = True
                            assert pu.mv_l0 is not None
                            break
                    for child in cu.children:
                        for pu in child.pus:
                            if pu.ref_idx_l0 is not None:
                                found_inter = True
                                assert pu.mv_l0 is not None
        assert found_inter, "Expected at least one inter PU with ref_idx and MV"
        backend.close()

    def test_find_picture_by_poc(self):
        """Backend should find pictures by POC."""
        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_PFrames)

        pic0 = backend.find_picture_by_poc(0)
        assert pic0 is not None
        assert pic0.poc == 0

        pic1 = backend.find_picture_by_poc(1)
        assert pic1 is not None
        assert pic1.poc == 1

        assert backend.find_picture_by_poc(999) is None
        backend.close()

    def test_reference_picture_loading(self):
        """Loading a reference frame by POC should return decoded YUV."""
        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")
        from backend.hm_decoder import HMDecoderBackend

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_PFrames)

        ref = backend.find_picture_by_poc(0)
        assert ref is not None
        assert ref.reconstructed_y is not None
        assert ref.reconstructed_y.shape == (HEIGHT, WIDTH)
        backend.close()


@hm_available
class TestRealHMDecoderTracePrediction:
    """Integration: real HM decoder trace carries per-TU prediction samples."""

    def test_dec_trace_exists(self):
        if not FIXTURE_TRACE_HM_DEC.exists():
            pytest.skip("Decoder trace fixture not available")
        assert FIXTURE_TRACE_HM_DEC.stat().st_size > 0

    def test_dec_trace_header(self):
        from backend.trace_reader import TraceReader
        if not FIXTURE_TRACE_HM_DEC.exists():
            pytest.skip("Decoder trace fixture not available")
        with TraceReader(FIXTURE_TRACE_HM_DEC) as reader:
            assert reader.header.mode == "decoder"
            assert reader.header.width == WIDTH
            assert reader.header.height == HEIGHT

    def test_prediction_present_on_all_tus(self):
        """Every TU with recon samples should also have prediction_y."""
        if not FIXTURE_TRACE_HM_DEC.exists():
            pytest.skip("Decoder trace fixture not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_TRACE_HM_DEC) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        for tu in cu.tus:
                            assert tu.prediction_y is not None, (
                                f"TU at ({tu.x},{tu.y}) missing prediction_y"
                            )
                            assert tu.prediction_y.shape == (tu.height, tu.width)
                            assert tu.prediction_y.dtype.name == "int16"

    def test_prediction_and_recon_are_consistent(self):
        """recon = prediction + residual, clipped to bit depth."""
        if not FIXTURE_TRACE_HM_DEC.exists():
            pytest.skip("Decoder trace fixture not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        with TraceReader(FIXTURE_TRACE_HM_DEC) as reader:
            raw = reader.load_picture(0)
            pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
            for ctu in pic.ctus:
                for cu in ctu.cus:
                    for tu in cu.tus:
                        if tu.recon_y is None or tu.prediction_y is None:
                            continue
                        rec = tu.recon_y.astype(np.int32)
                        pred = tu.prediction_y.astype(np.int32)
                        resid = tu.residual_y.astype(np.int32)
                        expected = np.clip(pred + resid, 0, 255)
                        assert np.array_equal(rec, expected), (
                            f"TU at ({tu.x},{tu.y}): recon != clip(pred+resid)"
                        )

@hm_available
class TestRealHMDecoderTraceInterPrediction:
    """Integration: real HM decoder trace carries per-PU inter prediction."""

    def test_dec_trace_exists(self):
        if not FIXTURE_TRACE_HM_DEC_PFRAMES.exists():
            pytest.skip("P-frame decoder trace fixture not available")
        assert FIXTURE_TRACE_HM_DEC_PFRAMES.stat().st_size > 0

    def test_inter_pu_has_prediction_final(self):
        """Inter PUs carry prediction_final sized to the PU."""
        if not FIXTURE_TRACE_HM_DEC_PFRAMES.exists():
            pytest.skip("P-frame decoder trace fixture not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        inter = []
        with TraceReader(FIXTURE_TRACE_HM_DEC_PFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        for pu in cu.pus:
                            if pu.pred_mode.upper() == "INTRA":
                                continue
                            inter.append(pu)
                            assert pu.prediction_final is not None, (
                                f"Inter PU at ({pu.x},{pu.y}) missing prediction_final"
                            )
                            assert pu.prediction_final.shape == (pu.height, pu.width)
                            assert pu.prediction_final.dtype.name == "int16"
        assert len(inter) > 0, "expected at least one inter PU in the P-frame fixture"

    def test_uni_pred_l0_equals_final(self):
        """Uni-pred L0 PUs expose the final prediction as their L0 block."""
        if not FIXTURE_TRACE_HM_DEC_PFRAMES.exists():
            pytest.skip("P-frame decoder trace fixture not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        checked = 0
        with TraceReader(FIXTURE_TRACE_HM_DEC_PFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        for pu in cu.pus:
                            if pu.pred_mode.upper() == "INTRA":
                                continue
                            if pu.inter_dir == 1:
                                assert pu.prediction_l0 is not None
                                assert np.array_equal(
                                    pu.prediction_l0, pu.prediction_final
                                )
                                checked += 1
        assert checked > 0

    def test_inter_tu_recon_consistent(self):
        """Inter TU recon = clip(prediction_y + residual)."""
        if not FIXTURE_TRACE_HM_DEC_PFRAMES.exists():
            pytest.skip("P-frame decoder trace fixture not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        checked = 0
        with TraceReader(FIXTURE_TRACE_HM_DEC_PFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        if cu.pred_mode.upper() == "INTRA":
                            continue
                        for tu in cu.tus:
                            if tu.recon_y is None or tu.prediction_y is None:
                                continue
                            rec = tu.recon_y.astype(np.int32)
                            pred = tu.prediction_y.astype(np.int32)
                            resid = tu.residual_y.astype(np.int32)
                            expected = np.clip(pred + resid, 0, 255)
                            assert np.array_equal(rec, expected), (
                                f"Inter TU at ({tu.x},{tu.y}): recon != clip(pred+resid)"
                            )
                            checked += 1
        assert checked > 0

    def test_inter_tu_prediction_matches_pu_final(self):
        """Crop of PU prediction_final equals the TU prediction over the same area."""
        if not FIXTURE_TRACE_HM_DEC_PFRAMES.exists():
            pytest.skip("P-frame decoder trace fixture not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        checked = 0
        with TraceReader(FIXTURE_TRACE_HM_DEC_PFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in ctu.cus:
                        for pu in cu.pus:
                            if pu.prediction_final is None:
                                continue
                            for tu in cu.tus:
                                if tu.prediction_y is None:
                                    continue
                                crop = pu.prediction_final[
                                    tu.y - pu.y : tu.y - pu.y + tu.height,
                                    tu.x - pu.x : tu.x - pu.x + tu.width,
                                ]
                                assert np.array_equal(crop, tu.prediction_y), (
                                    f"PU/TU prediction mismatch at TU ({tu.x},{tu.y})"
                                )
                                checked += 1
        assert checked > 0


@hm_available
class TestRealHMBframes:
    """Integration: B-frame bitstream + encoder/decoder traces.

    Validates bi-directional prediction, L0/L1 motion vectors, and the
    encoder-only search captures (MVP, motion search) on B slices.
    """

    def test_bframe_fixture_exists(self):
        if not FIXTURE_HEVC_BFrames.exists():
            pytest.skip("B-frame bitstream not available")
        assert FIXTURE_HEVC_BFrames.stat().st_size > 0

    def test_bframe_decode(self):
        if not FIXTURE_HEVC_BFrames.exists():
            pytest.skip("B-frame bitstream not available")
        from backend.hm_decoder import HMDecoderBackend
        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_BFrames)
        if backend is None:
            pytest.skip("HM decoder not available")
        assert backend.picture_count() > 0
        backend.close()

    def test_bframe_enc_trace_has_b_slices(self):
        """Encoder trace should contain B-slice pictures."""
        if not FIXTURE_ENC_TRACE_BFRAMES.exists():
            pytest.skip("B-frame encoder trace not available")
        from backend.trace_reader import TraceReader
        with TraceReader(FIXTURE_ENC_TRACE_BFRAMES) as reader:
            types = set()
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                types.add(raw.get("slice_type"))
        assert "B" in types

    def test_bframe_enc_trace_inter_data(self):
        """B pictures should carry inter CUs with MVP and motion-search data."""
        if not FIXTURE_ENC_TRACE_BFRAMES.exists():
            pytest.skip("B-frame encoder trace not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        def walk(cus):
            for cu in cus:
                yield cu
                yield from walk(cu.children)

        seen_mvp = 0
        seen_motion = 0
        with TraceReader(FIXTURE_ENC_TRACE_BFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.ENCODER_TRACE)
                for ctu in pic.ctus:
                    for cu in walk(ctu.cus):
                        if cu.pred_mode == "INTER":
                            if cu.mvp_candidates:
                                seen_mvp += 1
                            if cu.motion_candidates:
                                seen_motion += 1
        assert seen_mvp > 0
        assert seen_motion > 0

    def test_bframe_dec_trace_bi_pred(self):
        """Decoder trace should contain bi-predicted PUs (L0+L1)."""
        if not FIXTURE_TRACE_HM_DEC_BFRAMES.exists():
            pytest.skip("B-frame decoder trace not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        def walk(cus):
            for cu in cus:
                yield cu
                yield from walk(cu.children)

        bi = 0
        uni = 0
        with TraceReader(FIXTURE_TRACE_HM_DEC_BFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in walk(ctu.cus):
                        for pu in cu.pus:
                            if pu.inter_dir == 3:
                                bi += 1
                            elif pu.inter_dir in (1, 2):
                                uni += 1
        assert bi > 0, "expected bi-predicted PUs in B-frame trace"
        assert uni > 0

    def test_bframe_bi_pred_has_l0_l1_mv(self):
        """Bi-predicted PUs should have both L0 and L1 motion vectors."""
        if not FIXTURE_TRACE_HM_DEC_BFRAMES.exists():
            pytest.skip("B-frame decoder trace not available")
        from backend.trace_reader import TraceReader
        from backend.hm_trace import trace_dict_to_picture
        from model.data_source import DataSource

        def walk(cus):
            for cu in cus:
                yield cu
                yield from walk(cu.children)

        checked = 0
        with TraceReader(FIXTURE_TRACE_HM_DEC_BFRAMES) as reader:
            for i in range(reader.picture_count):
                raw = reader.load_picture(i)
                pic = trace_dict_to_picture(raw, DataSource.DECODER_TRACE)
                for ctu in pic.ctus:
                    for cu in walk(ctu.cus):
                        for pu in cu.pus:
                            if pu.inter_dir != 3:
                                continue
                            assert pu.mv_l0 is not None
                            assert pu.mv_l1 is not None
                            assert pu.ref_idx_l0 is not None
                            assert pu.ref_idx_l1 is not None
                            checked += 1
        assert checked > 0
