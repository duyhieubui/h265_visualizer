"""Tests for VPS, SPS, and PPS RBSP parsing."""

from __future__ import annotations

import pytest

from backend.bitstream_parser import extract_nal_units
from backend.param_set_parser import parse_vps, parse_sps, parse_pps
from tests.fixtures import FIXTURE_HEVC, FIXTURE_HEVC_HM, generate_all


@pytest.fixture(scope="module")
def fixtures():
    """Ensure all test fixtures exist."""
    return generate_all()


def _get_nal_payloads(hevc_path) -> dict[int, bytes]:
    """Return {nal_type: rbsp_payload} for the first occurrence of each type."""
    data = hevc_path.read_bytes()
    nals = extract_nal_units(data)
    result: dict[int, bytes] = {}
    for nal in nals:
        if nal.nal_type not in result:
            result[nal.nal_type] = nal.payload
    return result


class TestVpsParsing:
    """Tests for parse_vps()."""

    def test_synthetic_vps(self, fixtures):
        payloads = _get_nal_payloads(fixtures["hevc"])
        vps = parse_vps(payloads[32])
        assert vps.vps_id == 0
        assert vps.vps_max_layers == 1
        assert vps.vps_max_sub_layers == 1
        assert vps.vps_temporal_id_nesting_flag is True

    def test_hm_vps(self, fixtures):
        if "hevc_hm" not in fixtures:
            pytest.skip("HM bitstream not available")
        payloads = _get_nal_payloads(fixtures["hevc_hm"])
        vps = parse_vps(payloads[32])
        assert vps.vps_id == 0
        assert vps.vps_max_layers == 1
        assert vps.vps_max_sub_layers == 1
        assert vps.vps_temporal_id_nesting_flag is True
        ptl = vps.profile_tier_level
        assert ptl.profile_space == 0
        assert ptl.tier == 0
        assert ptl.profile_idc == 1  # Main


class TestSpsParsing:
    """Tests for parse_sps()."""

    def test_hm_sps(self, fixtures):
        if "hevc_hm" not in fixtures:
            pytest.skip("HM bitstream not available")
        payloads = _get_nal_payloads(fixtures["hevc_hm"])
        sps = parse_sps(payloads[33])
        assert sps.sps_id == 0
        assert sps.vps_id == 0
        assert sps.chroma_format_idc == 1  # 4:2:0
        assert sps.pic_width_in_luma_samples == 64
        assert sps.pic_height_in_luma_samples == 64
        assert sps.bit_depth_luma == 8
        assert sps.bit_depth_chroma == 8
        assert sps.ctu_size == 64
        assert sps.log2_min_luma_coding_block_size_minus3 == 0  # log2_min_cb = 3
        assert sps.log2_diff_max_min_luma_coding_block_size == 3  # 2^6 = 64

    def test_sps_ctu_size_property(self):
        """The ctu_size property should compute correctly from log2 values."""
        from model.parameter_sets import SPS
        sps = SPS(
            log2_min_luma_coding_block_size_minus3=0,
            log2_diff_max_min_luma_coding_block_size=3,
        )
        assert sps.ctu_size == 64
        sps2 = SPS(
            log2_min_luma_coding_block_size_minus3=1,
            log2_diff_max_min_luma_coding_block_size=2,
        )
        assert sps2.ctu_size == 64  # 2^(4+2) = 64
        sps3 = SPS(
            log2_min_luma_coding_block_size_minus3=0,
            log2_diff_max_min_luma_coding_block_size=4,
        )
        assert sps3.ctu_size == 128  # 2^(3+4) = 128


class TestPpsParsing:
    """Tests for parse_pps()."""

    def test_hm_pps(self, fixtures):
        if "hevc_hm" not in fixtures:
            pytest.skip("HM bitstream not available")
        payloads = _get_nal_payloads(fixtures["hevc_hm"])
        pps = parse_pps(payloads[34])
        assert pps.pps_id == 0
        assert pps.sps_id == 0
        assert pps.dependent_slice_segments_enabled_flag is False


class TestShortTermRefPicSet:
    """Tests for short_term_ref_pic_set parsing in SPS."""

    def test_sps_has_ref_pic_sets(self, fixtures):
        """SPS should parse short_term_ref_pic_sets without crashing."""
        if "hevc_hm" not in fixtures:
            pytest.skip("HM bitstream not available")
        payloads = _get_nal_payloads(fixtures["hevc_hm"])
        sps = parse_sps(payloads[33])
        assert sps.num_short_term_ref_pic_sets >= 0
        assert len(sps.short_term_ref_pic_sets) == sps.num_short_term_ref_pic_sets


class TestSliceHeaderParsing:
    """Tests for slice header parsing."""

    def test_parse_slice_header_pframes(self, fixtures):
        """Parse slice headers from P-frame bitstream."""
        from backend.slice_header_parser import parse_slice_header
        from model.nal import is_vcl
        from tests.fixtures import FIXTURE_HEVC_PFrames

        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")

        data = FIXTURE_HEVC_PFrames.read_bytes()
        nals = extract_nal_units(data)

        sps = None
        pps = None
        vcl_nals = []
        for nal in nals:
            if nal.nal_type == 33 and sps is None:
                sps = parse_sps(nal.payload)
            elif nal.nal_type == 34 and pps is None:
                pps = parse_pps(nal.payload)
            elif is_vcl(nal.nal_type):
                vcl_nals.append(nal)

        assert sps is not None
        assert pps is not None
        assert len(vcl_nals) > 0

        sh = parse_slice_header(vcl_nals[0].payload, sps, pps, vcl_nals[0].nal_type)
        assert sh.first_slice_segment_in_pic_flag is True
        assert sh.slice_type in (0, 1, 2)

    def test_ref_poc_lists(self, fixtures):
        """get_ref_poc_lists should return reference POCs."""
        from backend.hm_decoder import HMDecoderBackend
        from tests.fixtures import FIXTURE_HEVC_PFrames

        if not FIXTURE_HEVC_PFrames.exists():
            pytest.skip("P-frame bitstream not available")

        backend = HMDecoderBackend()
        backend.open(FIXTURE_HEVC_PFrames)

        # Frame 0 is I-slice, should have no refs
        l0, l1 = backend.get_ref_poc_lists(0)
        assert l0 == []
        assert l1 == []

        # Frame 1 is P-slice, should have at least one L0 ref
        if backend.picture_count() > 1:
            l0, l1 = backend.get_ref_poc_lists(1)
            assert len(l0) > 0
            assert l0[0] == 0  # First ref should be POC 0

        backend.close()
