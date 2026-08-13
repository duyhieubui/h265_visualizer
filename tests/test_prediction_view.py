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


def _make_rqt_intra_cu() -> tuple[PU, CU, list[TU], Picture]:
    """8x8 intra PU at (8, 8) split into four 4x4 TUs with distinct preds."""
    recon = _index_plane(16, 16)
    preds = {
        (8, 8): 100, (12, 8): 110, (8, 12): 120, (12, 12): 130,
    }
    tus = [
        TU(
            x=tx, y=ty, width=4, height=4, cbf_y=1,
            prediction_y=np.full((4, 4), val, dtype=np.int16),
            source=DataSource.DECODER_TRACE,
        )
        for (tx, ty), val in preds.items()
    ]
    pu = PU(
        x=8, y=8, width=8, height=8, pred_mode="INTRA",
        intra_luma_mode=26, intra_chroma_mode=68,
        source=DataSource.DECODER_TRACE,
    )
    cu = CU(
        x=8, y=8, width=8, height=8, depth=0, qp=32,
        pred_mode="INTRA", pus=[pu], tus=tus,
    )
    ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[cu])
    pic = Picture(
        poc=0, temporal_id=0, slice_type="I",
        width=16, height=16, bit_depth=8,
        reconstructed_y=recon, ctus=[ctu],
        source=DataSource.DECODER_TRACE,
    )
    return pu, cu, tus, pic


class TestPredictionPanelPUCentric:
    def test_tu_click_shows_pu_size_prediction(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        panel.show_pu(pu, cu, tu=tus[0], picture=pic)

        # The panel shows the full 8x8 PU block, not the clicked 4x4 TU.
        assert panel._pred_matrix.rowCount() == 8
        assert panel._pred_matrix.columnCount() == 8
        assert panel._pred_matrix.item(0, 0).text() == "100"
        assert panel._pred_matrix.item(0, 4).text() == "110"
        assert panel._pred_matrix.item(4, 0).text() == "120"
        assert panel._pred_matrix.item(4, 4).text() == "130"

    def test_tu_click_uses_pu_reference_region(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        panel.show_pu(pu, cu, tu=tus[1], picture=pic)

        # Reference grid is for the 8x8 PU: 9x9, corner = recon[7, 7] = 119.
        assert panel._ref_matrix.rowCount() == 9
        assert panel._ref_matrix.columnCount() == 9
        assert panel._ref_matrix.item(0, 0).text() == "119"
        # Top row of the PU: grid[0, c] = recon[7, 7 + c].
        assert panel._ref_matrix.item(0, 1).text() == "120"
        assert panel._ref_matrix.item(0, 8).text() == "127"

    def test_nxn_split_resolves_clicked_pu(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        recon = _index_plane(16, 16)
        # 8x8 CU with four 4x4 NxN intra PUs, each with its own luma mode.
        modes = {0: 26, 1: 10, 2: 2, 3: 34}
        offsets = [(0, 0), (4, 0), (0, 4), (4, 4)]
        pus = [
            PU(
                x=ox, y=oy, width=4, height=4, pred_mode="INTRA",
                intra_luma_mode=modes[i], intra_chroma_mode=68,
                source=DataSource.DECODER_TRACE,
            )
            for i, (ox, oy) in enumerate(offsets)
        ]
        tus = [
            TU(
                x=ox, y=oy, width=4, height=4, cbf_y=1,
                prediction_y=np.full((4, 4), 200 + i, dtype=np.int16),
                source=DataSource.DECODER_TRACE,
            )
            for i, (ox, oy) in enumerate(offsets)
        ]
        cu = CU(
            x=0, y=0, width=8, height=8, depth=0, qp=32,
            pred_mode="INTRA", pus=pus, tus=tus,
        )
        ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="I",
            width=16, height=16, bit_depth=8,
            reconstructed_y=recon, ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        # Click the top-right TU (PU #1, mode 10, prediction 201).
        panel.show_pu(pus[0], cu, tu=tus[1], picture=pic)

        assert panel._intra_mode_label.text() == "10"
        assert panel._pred_matrix.rowCount() == 4
        assert panel._pred_matrix.item(0, 0).text() == "201"

    def test_partial_tu_coverage_shows_no_prediction(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        # Drop prediction samples from three of the four TUs.
        for tu in tus[1:]:
            tu.prediction_y = None
        panel.show_pu(pu, cu, tu=tus[0], picture=pic)

        assert "No prediction data" in panel._image_label.text()
        assert panel._pred_matrix.rowCount() == 0
