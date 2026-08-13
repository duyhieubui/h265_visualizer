"""Tests for prediction view intra mode naming and overlay rendering."""

from __future__ import annotations

import numpy as np

from backend.dummy_hierarchy import generate_dummy_picture
from gui.prediction_view import PredictionPanel, intra_mode_name
from model.ctu import CTU
from model.cu import CU
from model.data_source import DataSource
from model.picture import Picture
from model.pu import PU
from model.tu import TU
from rendering.overlays import render_depth_heatmap, render_pred_mode_map, render_qp_heatmap


def _index_plane(h: int, w: int) -> np.ndarray:
    """Plane where sample value == row * width + col."""
    return (np.arange(h)[:, None] * w + np.arange(w)[None, :]).astype(np.uint8)


def _make_intra_block() -> tuple[PU, CU, TU, Picture]:
    """16x16 picture, intra 4x4 block at (4, 4) with known references."""
    recon = _index_plane(16, 16)
    tu = TU(
        x=4, y=4, width=4, height=4, cbf_y=1,
        prediction_y=np.full((4, 4), 200, dtype=np.int16),
        source=DataSource.DECODER_TRACE,
    )
    pu = PU(
        x=4, y=4, width=4, height=4, pred_mode="INTRA",
        intra_luma_mode=26, intra_chroma_mode=68,
        source=DataSource.DECODER_TRACE,
    )
    cu = CU(
        x=4, y=4, width=4, height=4, depth=0, qp=32,
        pred_mode="INTRA", pus=[pu], tus=[tu],
    )
    ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[cu])
    pic = Picture(
        poc=0, temporal_id=0, slice_type="I",
        width=16, height=16, bit_depth=8,
        reconstructed_y=recon, ctus=[ctu],
        source=DataSource.DECODER_TRACE,
    )
    return pu, cu, tu, pic



class TestIntraModeName:
    def test_planar(self):
        assert intra_mode_name(0) == "Planar"

    def test_dc(self):
        assert intra_mode_name(1) == "DC"

    def test_vertical(self):
        assert intra_mode_name(26) == "Vertical"

    def test_horizontal(self):
        assert intra_mode_name(34) == "Horizontal"

    def test_dm_mode(self):
        assert intra_mode_name(68) == "DM (derived from luma)"

    def test_none(self):
        assert intra_mode_name(None) == "N/A"

    def test_angular(self):
        assert "Angular" in intra_mode_name(10)


class TestHeatmaps:
    def test_qp_heatmap_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, slice_type="I")
        heatmap = render_qp_heatmap(pic)
        assert heatmap.shape == (64, 64, 3)
        assert heatmap.dtype == np.uint8

    def test_depth_heatmap_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, slice_type="I")
        heatmap = render_depth_heatmap(pic)
        assert heatmap.shape == (64, 64, 3)

    def test_pred_mode_map_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, slice_type="I")
        heatmap = render_pred_mode_map(pic)
        assert heatmap.shape == (64, 64, 3)

    def test_pred_mode_map_inter(self):
        pic = generate_dummy_picture(128, 128, ctu_size=64, slice_type="B")
        heatmap = render_pred_mode_map(pic)
        assert heatmap.shape == (128, 128, 3)


class TestPredictionPanelIntra:
    def test_prediction_values_matrix(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu, picture=pic)

        assert panel._pred_matrix.rowCount() == 4
        assert panel._pred_matrix.columnCount() == 4
        assert panel._pred_matrix.item(0, 0).text() == "200"
        assert panel._pred_matrix.item(3, 3).text() == "200"

    def test_prediction_visualization_renders(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu, picture=pic)

        pixmap = panel._image_label.pixmap()
        assert pixmap is not None
        assert not pixmap.isNull()

    def test_reference_matrix_values(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu, picture=pic)

        # Grid is (height + 1) x (width + 1) = 5x5.
        assert panel._ref_matrix.rowCount() == 5
        assert panel._ref_matrix.columnCount() == 5
        # Corner recon[3, 3].
        assert panel._ref_matrix.item(0, 0).text() == "51"
        # Top row recon[3, 4..7].
        assert [panel._ref_matrix.item(0, c).text() for c in range(1, 5)] == [
            "52", "53", "54", "55",
        ]
        # Left column recon[4..7, 3].
        assert [panel._ref_matrix.item(r, 0).text() for r in range(1, 5)] == [
            "67", "83", "99", "115",
        ]
        # Block interior cells are not reference samples.
        assert panel._ref_matrix.item(1, 1).text() == ""

    def test_reference_visualization_renders(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu, picture=pic)

        pixmap = panel._ref_image.pixmap()
        assert pixmap is not None
        assert not pixmap.isNull()

    def test_unavailable_reference_marked(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        tu.x = 0
        tu.y = 0
        pu.x = 0
        pu.y = 0
        cu.x = 0
        cu.y = 0
        panel.show_pu(pu, cu, tu=tu, picture=pic)

        # Corner at (-1, -1), the top row, and the left column are all
        # out of bounds for a block at (0, 0).
        assert panel._ref_matrix.item(0, 0).text() == "–"
        assert panel._ref_matrix.item(1, 0).text() == "–"
        assert panel._ref_matrix.item(0, 1).text() == "–"

    def test_no_picture_shows_no_reference(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu)

        assert "No reference data" in panel._ref_image.text()
        assert panel._ref_matrix.rowCount() == 0

    def test_show_empty_resets(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu, picture=pic)
        panel.show_empty()

        assert panel._pred_matrix.rowCount() == 0
        assert panel._ref_matrix.rowCount() == 0
        assert "No prediction data" in panel._image_label.text()
        assert "No reference data" in panel._ref_image.text()

    def test_inter_shows_no_reference(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu = PU(
            x=0, y=0, width=4, height=4, pred_mode="INTER",
            inter_dir=1, ref_idx_l0=0, source=DataSource.BITSTREAM,
        )
        panel.show_pu(pu)

        assert "intra prediction only" in panel._ref_image.text()
