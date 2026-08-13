"""CoefficientPanel prediction/reconstruction modes must show real data."""

from __future__ import annotations

import numpy as np

from gui.coefficient_view import CoefficientPanel
from model.tu import TU

COEFF = np.array(
    [[42, 1, 0, -2], [-2, -4, -4, -4], [-3, 3, 1, 4], [0, 1, 4, 2]],
    dtype=np.int32,
)


def _make_tu() -> TU:
    tu = TU(x=0, y=0, width=4, height=4, cbf_y=1)
    tu.coeff_y = COEFF
    return tu


def test_prediction_mode_shows_data(qtbot):
    tu = _make_tu()
    prediction = np.full((4, 4), 80, dtype=np.int16)
    tu.prediction_y = prediction
    panel = CoefficientPanel()
    qtbot.addWidget(panel)
    panel.show_tu(tu, qp=32, pred_mode="INTRA", bit_depth=8)
    panel._mode_selector.setCurrentIndex(3)
    arr = panel._get_array()
    assert arr is not None
    assert np.array_equal(arr, prediction)


def test_reconstruction_mode_is_pred_plus_residual(qtbot):
    tu = _make_tu()
    tu.prediction_y = np.full((4, 4), 240, dtype=np.int16)
    tu.residual_y = np.full((4, 4), 30, dtype=np.int16)
    panel = CoefficientPanel()
    qtbot.addWidget(panel)
    panel.show_tu(tu, qp=32, pred_mode="INTRA", bit_depth=8)
    panel._mode_selector.setCurrentIndex(4)
    arr = panel._get_array()
    assert arr is not None
    assert np.all(arr == 255)


def test_reconstruction_unavailable_without_prediction(qtbot):
    panel = CoefficientPanel()
    qtbot.addWidget(panel)
    panel.show_tu(_make_tu(), qp=32, pred_mode="INTRA", bit_depth=8)
    panel._mode_selector.setCurrentIndex(4)
    assert panel._get_array() is None
