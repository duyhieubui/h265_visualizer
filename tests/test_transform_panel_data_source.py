"""TransformPanel must not synthesize data from an unavailable data source.

The pre-quantization "Transform coefficients" stage only exists when an
encoder/decoder residual is actually present in the data. It must not be
reconstructed from quantized coefficients (that would present a fabricated
value as if it came from the bitstream).
"""

from __future__ import annotations

import numpy as np

from gui.transform_view import TransformPanel, _PIPELINE_STAGES
from model.tu import TU

COEFF = np.array(
    [[42, 1, 0, -2], [-2, -4, -4, -4], [-3, 3, 1, 4], [0, 1, 4, 2]],
    dtype=np.int32,
)


def _stage_index(name: str) -> int:
    return _PIPELINE_STAGES.index(name)


def _make_tu(residual=None) -> TU:
    tu = TU(x=0, y=0, width=4, height=4, cbf_y=1)
    tu.coeff_y = COEFF
    tu.residual_y = residual
    return tu


def test_stage2_not_available_without_residual(qtbot):
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(_make_tu(residual=None), qp=32, pred_mode="INTRA", bit_depth=8)
    idx = _stage_index("Transform coefficients")
    assert panel._get_stage_array(idx, 0) is None


def test_stage2_available_with_residual(qtbot):
    residual = np.ones((4, 4), dtype=np.int16)
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(_make_tu(residual=residual), qp=32, pred_mode="INTRA", bit_depth=8)
    arr = panel._get_stage_array(_stage_index("Transform coefficients"), 0)
    assert arr is not None
    assert arr.shape == (4, 4)


def test_prediction_stage_shows_when_available(qtbot):
    tu = _make_tu(residual=None)
    prediction = np.full((4, 4), 64, dtype=np.int16)
    tu.prediction_y = prediction
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(tu, qp=32, pred_mode="INTRA", bit_depth=8)
    arr = panel._get_stage_array(_stage_index("Prediction"), 0)
    assert arr is not None
    assert np.array_equal(arr, prediction)


def test_reconstruction_is_pred_plus_residual(qtbot):
    tu = _make_tu(residual=None)
    prediction = np.full((4, 4), 240, dtype=np.int16)
    residual = np.full((4, 4), 30, dtype=np.int16)
    tu.prediction_y = prediction
    tu.residual_y = residual
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(tu, qp=32, pred_mode="INTRA", bit_depth=8)
    arr = panel._get_stage_array(_stage_index("Reconstruction (pred + residual)"), 0)
    assert arr is not None
    # 240 + 30 = 270 -> clipped to 255 (8-bit)
    assert np.all(arr == 255)


def test_reconstruction_clips_pred_plus_residual_low(qtbot):
    tu = _make_tu(residual=None)
    prediction = np.full((4, 4), 10, dtype=np.int16)
    residual = np.full((4, 4), -40, dtype=np.int16)
    tu.prediction_y = prediction
    tu.residual_y = residual
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(tu, qp=32, pred_mode="INTRA", bit_depth=8)
    arr = panel._get_stage_array(_stage_index("Reconstruction (pred + residual)"), 0)
    assert arr is not None
    # 10 - 40 = -30 -> clipped to 0
    assert np.all(arr == 0)


def test_constant_block_renders_visible(qtbot):
    """A constant prediction block must not render as invisible black."""
    tu = _make_tu(residual=None)
    tu.prediction_y = np.full((4, 4), 16, dtype=np.int16)
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(tu, qp=32, pred_mode="INTRA", bit_depth=8)
    panel._stage_selector.setCurrentIndex(_stage_index("Prediction"))
    pixmap = panel._image_label.pixmap()
    assert pixmap is not None
    assert not pixmap.isNull()
    img = pixmap.toImage()
    # At least one non-black pixel must be present (mid-gray fallback).
    any_visible = any(
        img.pixelColor(x, y).red() > 32
        for y in range(img.height())
        for x in range(img.width())
    )
    assert any_visible
