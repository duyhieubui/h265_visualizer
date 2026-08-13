"""TransformPanel must not synthesize data from an unavailable data source.

The pre-quantization "Transform coefficients" stage only exists when an
encoder/decoder residual is actually present in the data. It must not be
reconstructed from quantized coefficients (that would present a fabricated
value as if it came from the bitstream).
"""

from __future__ import annotations

import numpy as np

from gui.transform_view import TransformPanel
from model.tu import TU

COEFF = np.array(
    [[42, 1, 0, -2], [-2, -4, -4, -4], [-3, 3, 1, 4], [0, 1, 4, 2]],
    dtype=np.int32,
)


def _make_tu(residual=None) -> TU:
    tu = TU(x=0, y=0, width=4, height=4, cbf_y=1)
    tu.coeff_y = COEFF
    tu.residual_y = residual
    return tu


def test_stage2_not_available_without_residual(qtbot):
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(_make_tu(residual=None), qp=32, pred_mode="INTRA", bit_depth=8)
    assert panel._get_stage_array(2, 0) is None


def test_stage2_available_with_residual(qtbot):
    residual = np.ones((4, 4), dtype=np.int16)
    panel = TransformPanel()
    qtbot.addWidget(panel)
    panel.show_tu(_make_tu(residual=residual), qp=32, pred_mode="INTRA", bit_depth=8)
    arr = panel._get_stage_array(2, 0)
    assert arr is not None
    assert arr.shape == (4, 4)
