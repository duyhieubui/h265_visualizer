from __future__ import annotations

from dataclasses import dataclass

from model.data_source import DataSource


@dataclass
class NalUnit:
    offset: int
    size: int
    nal_type: int
    nal_type_name: str
    temporal_id: int
    nuh_layer_id: int
    nuh_temporal_id_plus1: int

    payload: bytes | None = None

    source: DataSource = DataSource.BITSTREAM

    @property
    def end_offset(self) -> int:
        return self.offset + self.size


HEVC_NAL_TYPES: dict[int, str] = {
    0: "TRAIL_N",
    1: "TRAIL_R",
    2: "TSA_N",
    3: "TSA_R",
    4: "STSA_N",
    5: "STSA_R",
    6: "RADL_N",
    7: "RADL_R",
    8: "RASL_N",
    9: "RASL_R",
    10: "RSV_VCL_N10",
    11: "RSV_VCL_R11",
    12: "RSV_VCL_N12",
    13: "RSV_VCL_R13",
    14: "RSV_VCL_N14",
    15: "RSV_VCL_R15",
    16: "BLA_W_LP",
    17: "BLA_W_RADL",
    18: "BLA_N_LP",
    19: "IDR_W_RADL",
    20: "IDR_N_LP",
    21: "CRA_NUT",
    22: "RSV_IRAP_VCL22",
    23: "RSV_IRAP_VCL23",
    24: "RSV_VCL24",
    25: "RSV_VCL25",
    26: "RSV_VCL26",
    27: "RSV_VCL27",
    28: "RSV_VCL28",
    29: "RSV_VCL29",
    30: "RSV_VCL30",
    31: "RSV_VCL31",
    32: "VPS_NUT",
    33: "SPS_NUT",
    34: "PPS_NUT",
    35: "AUD_NUT",
    36: "EOS_NUT",
    37: "EOB_NUT",
    38: "FD_NUT",
    39: "PREFIX_SEI_NUT",
    40: "SUFFIX_SEI_NUT",
    41: "RSV_NVCL41",
    42: "RSV_NVCL42",
    43: "RSV_NVCL43",
    44: "RSV_NVCL44",
    45: "RSV_NVCL45",
    46: "RSV_NVCL46",
    47: "RSV_NVCL47",
    48: "RSV_NVCL48",
    49: "RSV_NVCL49",
    50: "RSV_NVCL50",
    51: "RSV_NVCL51",
    52: "RSV_NVCL52",
    53: "RSV_NVCL53",
    54: "RSV_NVCL54",
    55: "RSV_NVCL55",
    56: "RSV_NVCL56",
    57: "RSV_NVCL57",
    58: "RSV_NVCL58",
    59: "RSV_NVCL59",
    60: "RSV_NVCL60",
    61: "RSV_NVCL61",
    62: "RSV_NVCL62",
    63: "RSV_NVCL63",
}

VCL_NAL_TYPES = frozenset(range(0, 32))
IRAP_NAL_TYPES = frozenset(range(16, 24))


def nal_type_name(nal_type: int) -> str:
    return HEVC_NAL_TYPES.get(nal_type, f"UNKNOWN({nal_type})")


def is_vcl(nal_type: int) -> bool:
    return nal_type in VCL_NAL_TYPES


def is_irap(nal_type: int) -> bool:
    return nal_type in IRAP_NAL_TYPES
