from __future__ import annotations

from enum import Enum, auto


class DataSource(Enum):
    BITSTREAM = auto()
    DECODER_TRACE = auto()
    ENCODER_TRACE = auto()
