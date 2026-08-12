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
