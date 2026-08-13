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

        assert len(panel._pred_tables) == 1
        table = panel._pred_tables[0]
        assert table.rowCount() == 4
        assert table.columnCount() == 4
        assert table.item(0, 0).text() == "200"
        assert table.item(3, 3).text() == "200"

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

        assert len(panel._ref_tables) == 1
        table = panel._ref_tables[0]
        # Grid is (height + 1) x (width + 1) = 5x5.
        assert table.rowCount() == 5
        assert table.columnCount() == 5
        # Corner recon[3, 3].
        assert table.item(0, 0).text() == "51"
        # Top row recon[3, 4..7].
        assert [table.item(0, c).text() for c in range(1, 5)] == [
            "52", "53", "54", "55",
        ]
        # Left column recon[4..7, 3].
        assert [table.item(r, 0).text() for r in range(1, 5)] == [
            "67", "83", "99", "115",
        ]
        # Block interior cells are not reference samples.
        assert table.item(1, 1).text() == ""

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
        table = panel._ref_tables[0]
        assert table.item(0, 0).text() == "–"
        assert table.item(1, 0).text() == "–"
        assert table.item(0, 1).text() == "–"

    def test_no_picture_shows_no_reference(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu)

        assert "No reference data" in panel._ref_image.text()
        assert panel._ref_tables == []

    def test_show_empty_resets(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tu, pic = _make_intra_block()
        panel.show_pu(pu, cu, tu=tu, picture=pic)
        panel.show_empty()

        assert panel._pred_tables == []
        assert panel._ref_tables == []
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


    def test_inter_with_split_tus_keeps_single_prediction(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        # Inter prediction is per-PU: a PU with several TUs (RQT) still shows
        # one prediction array and does not attempt per-TU matrices.
        pu = PU(
            x=0, y=0, width=8, height=8, pred_mode="INTER",
            inter_dir=1, ref_idx_l0=0,
            prediction_final=np.full((8, 8), 50, dtype=np.int16),
            source=DataSource.DECODER_TRACE,
        )
        tus = [
            TU(x=0, y=0, width=4, height=4, cbf_y=1),
            TU(x=4, y=0, width=4, height=4, cbf_y=1),
            TU(x=0, y=4, width=4, height=4, cbf_y=1),
            TU(x=4, y=4, width=4, height=4, cbf_y=1),
        ]
        cu = CU(
            x=0, y=0, width=8, height=8, depth=0, qp=32,
            pred_mode="INTER", pus=[pu], tus=tus,
        )
        ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="P",
            width=16, height=16, bit_depth=8,
            reconstructed_y=_index_plane(16, 16), ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        panel.show_pu(pu, cu, tu=tus[0], picture=pic)
        panel._view_selector.setCurrentIndex(3)  # "Final prediction"

        assert len(panel._pred_tables) == 1
        assert panel._pred_tables[0].rowCount() == 8
        assert "intra prediction only" in panel._ref_image.text()

    def test_inter_l0_view_falls_back_to_final(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        # Only prediction_final is recorded (e.g. bi-prediction, or L0/L1
        # not separately captured). The L0 view (default) must still display
        # the captured final inter prediction instead of "No prediction data".
        final = np.arange(64, dtype=np.int16).reshape(8, 8)
        pu = PU(
            x=0, y=0, width=8, height=8, pred_mode="INTER",
            inter_dir=3, ref_idx_l0=0, ref_idx_l1=0,
            prediction_final=final,
            source=DataSource.DECODER_TRACE,
        )
        cu = CU(
            x=0, y=0, width=8, height=8, depth=0, qp=32,
            pred_mode="INTER", pus=[pu],
            tus=[TU(x=0, y=0, width=8, height=8, cbf_y=1)],
        )
        ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="B",
            width=16, height=16, bit_depth=8,
            reconstructed_y=_index_plane(16, 16), ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        panel.show_pu(pu, cu, picture=pic)

        assert panel._view_selector.currentIndex() == 0  # L0 selected by default
        assert len(panel._pred_tables) == 1
        cell = panel._pred_tables[0].item(1, 1).text()
        assert cell == "9"  # final[1,1]
        assert "No prediction data" not in panel._image_label.text()
        assert panel._image_label.pixmap() is not None

    def test_inter_l0_view_shows_l0_array(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        # Uni-pred L0 records the final prediction as the L0 block; the L0
        # view (default) shows it.
        l0 = np.full((8, 8), 42, dtype=np.int16)
        pu = PU(
            x=0, y=0, width=8, height=8, pred_mode="INTER",
            inter_dir=1, ref_idx_l0=0,
            prediction_l0=l0, prediction_final=l0,
            source=DataSource.DECODER_TRACE,
        )
        cu = CU(
            x=0, y=0, width=8, height=8, depth=0, qp=32,
            pred_mode="INTER", pus=[pu],
            tus=[TU(x=0, y=0, width=8, height=8, cbf_y=1)],
        )
        ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="P",
            width=16, height=16, bit_depth=8,
            reconstructed_y=_index_plane(16, 16), ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        panel.show_pu(pu, cu, picture=pic)

        assert len(panel._pred_tables) == 1
        assert panel._pred_tables[0].item(0, 0).text() == "42"
        assert panel._stats_label.text().startswith("Shape: (8, 8)")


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
    def test_tu_click_shows_per_tu_prediction(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        panel.show_pu(pu, cu, tu=tus[0], picture=pic)

        # The split 8x8 PU is shown per TU: one 4x4 matrix per transform block,
        # in spatial order (top-left, top-right, bottom-left, bottom-right).
        assert len(panel._pred_tables) == 4
        for table, val in zip(panel._pred_tables, [100, 110, 120, 130]):
            assert table.rowCount() == 4
            assert table.columnCount() == 4
            assert table.item(0, 0).text() == str(val)
            assert table.item(3, 3).text() == str(val)
        # The overview image shows the assembled PU block; the stats report
        # the TU count.
        assert "TUs: 4" in panel._stats_label.text()

    def test_tu_click_shows_per_tu_reference(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        panel.show_pu(pu, cu, tu=tus[1], picture=pic)

        # Each TU has its own 5x5 reference grid; corner = recon[ty-1, tx-1].
        assert len(panel._ref_tables) == 4
        assert all(t.rowCount() == 5 and t.columnCount() == 5 for t in panel._ref_tables)
        # TU (12, 8): corner recon[7, 11] = 123.
        assert panel._ref_tables[1].item(0, 0).text() == "123"
        # TU (8, 12): corner recon[11, 7] = 183.
        assert panel._ref_tables[2].item(0, 0).text() == "183"
        assert "split across 4 transform blocks" in panel._ref_note_label.text()

    def test_split_reference_tiles_render(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        panel.show_pu(pu, cu, tu=tus[0], picture=pic)

        pixmap = panel._ref_image.pixmap()
        assert pixmap is not None
        assert not pixmap.isNull()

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
        assert len(panel._pred_tables) == 1
        assert panel._pred_tables[0].item(0, 0).text() == "201"

    def test_partial_tu_coverage_shows_no_prediction(self, qtbot):
        panel = PredictionPanel()
        qtbot.addWidget(panel)
        pu, cu, tus, pic = _make_rqt_intra_cu()
        # Drop prediction samples from three of the four TUs.
        for tu in tus[1:]:
            tu.prediction_y = None
        panel.show_pu(pu, cu, tu=tus[0], picture=pic)

        assert "No prediction data" in panel._image_label.text()
        assert panel._pred_tables == []
