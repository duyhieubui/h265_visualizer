from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from model.pu import PU
from model.tu import TU
from model.data_source import DataSource

if TYPE_CHECKING:
    from backend.hm_trace import IntraCandidate, ModeCandidate, MotionCandidate, MvpCandidate, RdoqData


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

    mode_candidates: list["ModeCandidate"] = field(default_factory=list)
    intra_candidates: list["IntraCandidate"] = field(default_factory=list)
    mvp_candidates: list["MvpCandidate"] = field(default_factory=list)
    motion_candidates: list["MotionCandidate"] = field(default_factory=list)
    rdoq_data: list["RdoqData"] = field(default_factory=list)

    original_y: np.ndarray | None = None
    original_cb: np.ndarray | None = None
    original_cr: np.ndarray | None = None

    source: DataSource = DataSource.BITSTREAM
