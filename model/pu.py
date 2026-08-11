from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from model.data_source import DataSource
from model.motion_vector import MotionVector


@dataclass
class PU:
    x: int
    y: int
    width: int
    height: int

    pred_mode: str = "UNKNOWN"

    inter_dir: int | None = None

    ref_idx_l0: int | None = None
    ref_idx_l1: int | None = None

    mv_l0: MotionVector | None = None
    mv_l1: MotionVector | None = None

    intra_luma_mode: int | None = None
    intra_chroma_mode: int | None = None

    prediction_l0: np.ndarray | None = None
    prediction_l1: np.ndarray | None = None
    prediction_final: np.ndarray | None = None

    source: DataSource = DataSource.BITSTREAM
