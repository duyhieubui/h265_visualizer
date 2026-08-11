"""HEVC Annex B byte-stream NAL unit parser.

Implements ITU-T H.265 §7.4.1 / Annex B:
  - start code emulation prevention byte removal (0x03 between two 0x00)
  - 3-byte (0x000001) and 4-byte (0x00000001) start code detection
  - NAL unit header parsing (forbidden_zero_bit, nal_unit_type,
    nuh_layer_id, nuh_temporal_id_plus1)
"""

from __future__ import annotations

from pathlib import Path

from model.bitstream import Bitstream
from model.nal import NalUnit, nal_type_name


_START_CODE_3 = b"\x00\x00\x01"
_START_CODE_4 = b"\x00\x00\x00\x01"


def find_start_codes(data: bytes) -> list[int]:
    """Return offsets of every start-code prefix (3- or 4-byte) in *data*.

    Each offset points at the first 0x00 of the start code.
    """
    offsets: list[int] = []
    i = 0
    n = len(data)
    while i < n - 2:
        if data[i] == 0 and data[i + 1] == 0:
            if i < n - 3 and data[i + 2] == 0 and data[i + 3] == 1:
                offsets.append(i)
                i += 4
                continue
            if data[i + 2] == 1:
                offsets.append(i)
                i += 3
                continue
        i += 1
    return offsets


def remove_emulation_prevention(rbsp_bytes: bytes) -> bytes:
    """Remove emulation-prevention bytes (0x03) from an RBSP payload.

    The HEVC spec inserts 0x03 after two consecutive 0x00 bytes to prevent
    accidental start-code emulation.  This reverses that process.
    """
    result = bytearray()
    i = 0
    n = len(rbsp_bytes)
    while i < n:
        if (
            i + 2 < n
            and rbsp_bytes[i] == 0x00
            and rbsp_bytes[i + 1] == 0x00
            and rbsp_bytes[i + 2] == 0x03
        ):
            result.append(0x00)
            result.append(0x00)
            i += 3
        else:
            result.append(rbsp_bytes[i])
            i += 1
    return bytes(result)


def parse_nal_header(payload: bytes) -> tuple[int, int, int]:
    """Parse the 2-byte HEVC NAL unit header.

    Returns (nal_unit_type, nuh_layer_id, nuh_temporal_id_plus1).
    """
    if len(payload) < 2:
        return (0, 0, 0)

    b0 = payload[0]
    b1 = payload[1]

    forbidden_zero_bit = (b0 >> 7) & 0x01
    nal_unit_type = (b0 >> 1) & 0x3F
    nuh_layer_id = ((b0 & 0x01) << 5) | ((b1 >> 3) & 0x1F)
    nuh_temporal_id_plus1 = b1 & 0x07

    return (nal_unit_type, nuh_layer_id, nuh_temporal_id_plus1)


def extract_nal_units(data: bytes) -> list[NalUnit]:
    """Extract all NAL units from an Annex B byte stream.

    Returns a list of NalUnit objects with offset, size, type, and payload.
    Payload has emulation-prevention bytes removed (RBSP).
    """
    start_offsets = find_start_codes(data)

    if not start_offsets:
        return []

    nal_units: list[NalUnit] = []

    for idx, start in enumerate(start_offsets):
        if start + 4 <= len(data) and data[start:start + 4] == _START_CODE_4:
            payload_start = start + 4
        else:
            payload_start = start + 3

        if idx + 1 < len(start_offsets):
            payload_end = start_offsets[idx + 1]
        else:
            payload_end = len(data)

        raw_payload = data[payload_start:payload_end]

        nal_type, layer_id, temporal_id_plus1 = parse_nal_header(raw_payload)

        rbsp_payload = raw_payload[2:] if len(raw_payload) >= 2 else raw_payload
        rbsp_payload = remove_emulation_prevention(rbsp_payload)

        nal_units.append(
            NalUnit(
                offset=payload_start,
                size=payload_end - payload_start,
                nal_type=nal_type,
                nal_type_name=nal_type_name(nal_type),
                temporal_id=temporal_id_plus1 - 1 if temporal_id_plus1 > 0 else 0,
                nuh_layer_id=layer_id,
                nuh_temporal_id_plus1=temporal_id_plus1,
                payload=rbsp_payload,
            )
        )

    return nal_units


def parse_bitstream(path: str | Path) -> Bitstream:
    """Parse an HEVC Annex B bitstream file and return a Bitstream model."""
    path = Path(path)
    data = path.read_bytes()
    nal_units = extract_nal_units(data)
    return Bitstream(path=str(path), nal_units=nal_units)
