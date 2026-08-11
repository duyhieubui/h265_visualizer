"""Tests for the Annex B NAL unit parser."""

from __future__ import annotations

import pytest

from backend.bitstream_parser import (
    extract_nal_units,
    find_start_codes,
    parse_nal_header,
    remove_emulation_prevention,
)
from model.nal import is_irap, is_vcl, nal_type_name


class TestStartCodeFinder:
    def test_no_start_codes(self):
        assert find_start_codes(b"\x00\x01\x02\x03") == []

    def test_single_3byte(self):
        data = b"\x00\x00\x01\xAA"
        assert find_start_codes(data) == [0]

    def test_single_4byte(self):
        data = b"\x00\x00\x00\x01\xAA"
        assert find_start_codes(data) == [0]

    def test_multiple(self):
        data = (
            b"\x00\x00\x00\x01"  # offset 0 (4-byte)
            b"\x40\x01"
            b"\x00\x00\x01"      # offset 6 (3-byte)
            b"\x42\x01"
        )
        assert find_start_codes(data) == [0, 6]

    def test_start_code_at_end(self):
        data = b"\xAA\xBB\x00\x00\x01"
        assert find_start_codes(data) == [2]


class TestEmulationPrevention:
    def test_no_removal_needed(self):
        assert remove_emulation_prevention(b"\x01\x02\x03") == b"\x01\x02\x03"

    def test_single_removal(self):
        data = b"\x00\x00\x03\xAA"
        assert remove_emulation_prevention(data) == b"\x00\x00\xAA"

    def test_multiple_removals(self):
        data = b"\x00\x00\x03\xAA\x00\x00\x03\xBB"
        assert remove_emulation_prevention(data) == b"\x00\x00\xAA\x00\x00\xBB"

    def test_preserve_lone_03(self):
        data = b"\x00\x01\x03\xAA"
        assert remove_emulation_prevention(data) == b"\x00\x01\x03\xAA"

    def test_empty(self):
        assert remove_emulation_prevention(b"") == b""


class TestNalHeader:
    def test_vps(self):
        # VPS: nal_unit_type=32, layer_id=0, temporal_id_plus1=1
        payload = bytes([0x40, 0x01])
        nal_type, layer_id, tid_plus1 = parse_nal_header(payload)
        assert nal_type == 32
        assert layer_id == 0
        assert tid_plus1 == 1
        assert nal_type_name(nal_type) == "VPS_NUT"

    def test_sps(self):
        # SPS: nal_unit_type=33
        payload = bytes([0x42, 0x01])
        nal_type, layer_id, tid_plus1 = parse_nal_header(payload)
        assert nal_type == 33
        assert nal_type_name(nal_type) == "SPS_NUT"

    def test_pps(self):
        # PPS: nal_unit_type=34
        payload = bytes([0x44, 0x01])
        nal_type, _, _ = parse_nal_header(payload)
        assert nal_type == 34
        assert nal_type_name(nal_type) == "PPS_NUT"

    def test_idr_w_radl(self):
        # IDR_W_RADL: nal_unit_type=19
        payload = bytes([0x26, 0x01])
        nal_type, _, _ = parse_nal_header(payload)
        assert nal_type == 19
        assert nal_type_name(nal_type) == "IDR_W_RADL"
        assert is_vcl(nal_type)
        assert is_irap(nal_type)

    def test_trail_r(self):
        # TRAIL_R: nal_unit_type=1
        payload = bytes([0x02, 0x01])
        nal_type, _, _ = parse_nal_header(payload)
        assert nal_type == 1
        assert nal_type_name(nal_type) == "TRAIL_R"
        assert is_vcl(nal_type)
        assert not is_irap(nal_type)


class TestExtractNalUnits:
    def test_empty_data(self):
        assert extract_nal_units(b"") == []

    def test_no_start_code(self):
        assert extract_nal_units(b"\x00\x01\x02\x03") == []

    def test_single_nal(self):
        # VPS NAL unit
        data = b"\x00\x00\x00\x01\x40\x01\xFF\xFF"
        nals = extract_nal_units(data)
        assert len(nals) == 1
        assert nals[0].nal_type == 32
        assert nals[0].nal_type_name == "VPS_NUT"
        assert nals[0].temporal_id == 0
        assert nals[0].nuh_layer_id == 0

    def test_multiple_nals(self):
        data = (
            b"\x00\x00\x00\x01\x40\x01"   # VPS
            b"\x00\x00\x00\x01\x42\x01"   # SPS
            b"\x00\x00\x00\x01\x44\x01"   # PPS
            b"\x00\x00\x00\x01\x26\x01"   # IDR_W_RADL
        )
        nals = extract_nal_units(data)
        assert len(nals) == 4
        assert nals[0].nal_type == 32  # VPS
        assert nals[1].nal_type == 33  # SPS
        assert nals[2].nal_type == 34  # PPS
        assert nals[3].nal_type == 19  # IDR_W_RADL

    def test_mixed_start_code_sizes(self):
        data = (
            b"\x00\x00\x00\x01\x40\x01"   # 4-byte start code
            b"\x00\x00\x01\x42\x01"       # 3-byte start code
        )
        nals = extract_nal_units(data)
        assert len(nals) == 2
        assert nals[0].nal_type == 32
        assert nals[1].nal_type == 33

    def test_emulation_prevention_in_payload(self):
        # NAL with emulation prevention bytes in payload
        payload_with_ep = b"\x40\x01\x00\x00\x03\xAA"
        data = b"\x00\x00\x00\x01" + payload_with_ep
        nals = extract_nal_units(data)
        assert len(nals) == 1
        assert nals[0].payload == b"\x00\x00\xAA"

    def test_offset_and_size(self):
        data = (
            b"\x00\x00\x00\x01\x40\x01\xAA\xBB"   # start at 0, payload at 4
            b"\x00\x00\x00\x01\x42\x01\xCC\xDD"   # start at 8, payload at 12
        )
        nals = extract_nal_units(data)
        assert nals[0].offset == 4
        assert nals[0].end_offset == 8
        assert nals[1].offset == 12

    def test_temporal_id(self):
        # nal_unit_type=1, nuh_layer_id=0, nuh_temporal_id_plus1=2 -> tid=1
        payload = bytes([0x02, 0x02])
        data = b"\x00\x00\x00\x01" + payload
        nals = extract_nal_units(data)
        assert len(nals) == 1
        assert nals[0].temporal_id == 1
