from __future__ import annotations

from dataclasses import dataclass, field

from model.pu import PU
from model.tu import TU
from model.data_source import DataSource


@dataclass
class CU:
    x: int
    y: int
    width: int
    height: int

    depth: int = 0
    qp: int = 0

    skip_flag: bool = False
    merge_flag: bool = False
    pred_mode: str = "UNKNOWN"

    pus: list[PU] = field(default_factory=list)
    tus: list[TU] = field(default_factory=list)

    children: list["CU"] = field(default_factory=list)

    source: DataSource = DataSource.BITSTREAM
