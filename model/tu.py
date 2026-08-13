from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from model.data_source import DataSource


@dataclass
class TU:
    x: int
    y: int
    width: int
    height: int

    cbf_y: int = 0
    cbf_cb: int = 0
    cbf_cr: int = 0

    coeff_y: np.ndarray | None = None
    coeff_cb: np.ndarray | None = None
    coeff_cr: np.ndarray | None = None

    inverse_quant_y: np.ndarray | None = None
    inverse_quant_cb: np.ndarray | None = None
    inverse_quant_cr: np.ndarray | None = None

    residual_y: np.ndarray | None = None
    residual_cb: np.ndarray | None = None
    residual_cr: np.ndarray | None = None

    prediction_y: np.ndarray | None = None
    prediction_cb: np.ndarray | None = None
    prediction_cr: np.ndarray | None = None

    original_y: np.ndarray | None = None
    original_cb: np.ndarray | None = None
    original_cr: np.ndarray | None = None

    recon_y: np.ndarray | None = None
    recon_cb: np.ndarray | None = None
    recon_cr: np.ndarray | None = None

    source: DataSource = DataSource.BITSTREAM
