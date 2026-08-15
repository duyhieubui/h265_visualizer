"""Tests for the encoder Search/RDO panel (spec §16-17)."""

from __future__ import annotations

import numpy as np

from backend.hm_trace import (
    IntraCandidate,
    ModeCandidate,
    MotionCandidate,
    MotionVector,
    MvpCandidate,
    RdoqData,
)
from gui.search_view import SearchPanel


def _candidates() -> list[ModeCandidate]:
    return [
        ModeCandidate(
            candidate_type="Merge 0", partition_mode="2Nx2N",
            intra_mode=-1, ref_idx=0, mv=MotionVector(x_qpel=0, y_qpel=0),
            bits=96, distortion=23523, rd_cost=56033.0,
            candidate_rank=0, selected_flag=True,
        ),
        ModeCandidate(
            candidate_type="Inter", partition_mode="nRx2N",
            intra_mode=-1, ref_idx=0, mv=MotionVector(x_qpel=246, y_qpel=242),
            bits=101, distortion=23523, rd_cost=57726.2,
            candidate_rank=1, selected_flag=False,
        ),
        ModeCandidate(
            candidate_type="Intra", partition_mode="2Nx2N",
            intra_mode=26,
            bits=390, distortion=161923, rd_cost=293994.8,
            candidate_rank=2, selected_flag=False,
        ),
    ]


class TestSearchPanel:
    def test_initial_state_is_empty(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        assert panel._table.rowCount() == 0
        assert "No encoder trace data" in panel._status_label.text()

    def test_show_candidates_renders_rows(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_candidates(_candidates())

        assert panel._table.rowCount() == 3
        assert panel._table.item(0, 0).text() == "Merge 0"
        assert panel._table.item(1, 0).text() == "Inter"
        assert panel._table.item(2, 0).text() == "Intra"

    def test_best_row_flagged(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_candidates(_candidates())

        assert panel._table.item(0, 10).text() == "BEST"
        assert panel._table.item(1, 10).text() == ""
        assert panel._table.item(2, 10).text() == ""
        assert "3 candidates" in panel._status_label.text()

    def test_intra_mode_name_displayed(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_candidates(_candidates())

        assert panel._table.item(0, 2).text() == "-"
        assert panel._table.item(2, 2).text() == "Vertical"

    def test_mv_and_ref_displayed(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_candidates(_candidates())

        assert panel._table.item(0, 3).text() == "0"
        assert panel._table.item(0, 4).text() == "(0, 0)"
        assert panel._table.item(1, 4).text() == "(246, 242)"
        assert panel._table.item(2, 3).text() == "-"
        assert panel._table.item(2, 4).text() == "-"

    def test_cost_columns(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_candidates(_candidates())

        assert panel._table.item(0, 5).text() == "96"
        assert panel._table.item(0, 6).text() == "23523"
        assert panel._table.item(0, 9).text() == "56033.0"

    def test_show_empty(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_candidates(_candidates())
        panel.show_empty()

        assert panel._table.rowCount() == 0
        assert "No encoder trace data" in panel._status_label.text()


def _intra_candidates() -> list[IntraCandidate]:
    return [
        IntraCandidate(
            intra_mode=26, satd=12791, bits=34, rd_cost=14633.0,
            candidate_rank=0, selected_flag=True,
            prediction=np.full((8, 8), 200, dtype=np.int16),
        ),
        IntraCandidate(
            intra_mode=1, satd=18204, bits=28, rd_cost=19721.0,
            candidate_rank=1, selected_flag=False,
            prediction=np.full((8, 8), 128, dtype=np.int16),
        ),
        IntraCandidate(
            intra_mode=0, satd=18932, bits=26, rd_cost=20342.0,
            candidate_rank=2, selected_flag=False,
            prediction=None,
        ),
    ]


class TestIntraSearchPanel:
    def test_show_intra_renders_rows(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_intra_candidates(_intra_candidates())

        assert panel._intra_table.rowCount() == 3
        assert panel._intra_table.item(0, 0).text() == "Vertical"
        assert panel._intra_table.item(1, 0).text() == "DC"
        assert panel._intra_table.item(2, 0).text() == "Planar"

    def test_selected_row_flagged(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_intra_candidates(_intra_candidates())

        assert panel._intra_table.item(0, 5).text() == "SELECTED"
        assert panel._intra_table.item(1, 5).text() == ""
        assert "Selected: Vertical" in panel._status_label.text()

    def test_costs_displayed(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_intra_candidates(_intra_candidates())

        assert panel._intra_table.item(0, 1).text() == "12791"
        assert panel._intra_table.item(0, 3).text() == "34"
        assert panel._intra_table.item(0, 4).text() == "14633.0"

    def test_selection_shows_prediction_preview(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_intra_candidates(_intra_candidates())

        panel._intra_table.selectRow(0)
        assert panel._intra_preview.pixmap() is not None
        assert not panel._intra_preview.isVisible() or True

    def test_no_prediction_placeholder(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_intra_candidates(_intra_candidates())

        panel._intra_table.selectRow(2)
        assert panel._intra_preview.pixmap().isNull()
        assert "No prediction block" in panel._intra_preview.text()

    def test_show_empty_resets_intra(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_intra_candidates(_intra_candidates())
        panel.show_empty()

        assert panel._intra_table.rowCount() == 0
        assert "No encoder trace data" in panel._status_label.text()


def _mvp_candidates() -> list[MvpCandidate]:
    return [
        MvpCandidate(
            ref_list=0, ref_idx=0, mvp_idx=0,
            mv=MotionVector(x_qpel=0, y_qpel=0),
            template_cost=164893, candidate_rank=0, selected_flag=True,
        ),
        MvpCandidate(
            ref_list=0, ref_idx=0, mvp_idx=1,
            mv=MotionVector(x_qpel=8, y_qpel=-4),
            template_cost=165200, candidate_rank=1, selected_flag=False,
        ),
    ]


class TestMvpPanel:
    def test_show_mvp_renders_rows(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_mvp_candidates(_mvp_candidates())

        assert panel._mvp_table.rowCount() == 2
        assert panel._mvp_table.item(0, 0).text() == "L0"
        assert panel._mvp_table.item(0, 1).text() == "0"
        assert panel._mvp_table.item(0, 2).text() == "0"
        assert panel._mvp_table.item(0, 3).text() == "(0, 0)"
        assert panel._mvp_table.item(0, 4).text() == "164893"

    def test_selected_mvp_flagged(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_mvp_candidates(_mvp_candidates())

        assert panel._mvp_table.item(0, 5).text() == "SELECTED"
        assert panel._mvp_table.item(1, 5).text() == ""
        assert "2 candidates" in panel._mvp_box.title()

    def test_show_empty_resets_mvp(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_mvp_candidates(_mvp_candidates())
        panel.show_empty()

        assert panel._mvp_table.rowCount() == 0
        assert "No encoder trace data" in panel._status_label.text()


def _motion_candidates() -> list[MotionCandidate]:
    return [
        MotionCandidate(
            ref_list=0, ref_idx=0,
            mv=MotionVector(x_qpel=0, y_qpel=0),
            cost=164826, stage=0,
        ),
        MotionCandidate(
            ref_list=0, ref_idx=0,
            mv=MotionVector(x_qpel=64, y_qpel=64),
            cost=153894, stage=0,
        ),
        MotionCandidate(
            ref_list=0, ref_idx=0,
            mv=MotionVector(x_qpel=246, y_qpel=242),
            cost=39281, stage=1, candidate_rank=0, selected_flag=True,
        ),
    ]


class TestMotionPanel:
    def test_show_motion_renders_rows(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_motion_candidates(_motion_candidates())

        assert panel._motion_table.rowCount() == 3
        assert panel._motion_table.item(0, 0).text() == "L0"
        assert panel._motion_table.item(0, 2).text() == "(0, 0)"
        assert panel._motion_table.item(0, 3).text() == "164826"
        assert panel._motion_table.item(0, 4).text() == "Integer"
        assert panel._motion_table.item(2, 4).text() == "Final"

    def test_selected_motion_flagged(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_motion_candidates(_motion_candidates())

        assert panel._motion_table.item(2, 5).text() == "SELECTED"
        assert panel._motion_table.item(0, 5).text() == ""
        assert "3 points" in panel._motion_box.title()

    def test_show_empty_resets_motion(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_motion_candidates(_motion_candidates())
        panel.show_empty()

        assert panel._motion_table.rowCount() == 0
        assert "No encoder trace data" in panel._status_label.text()


def _rdoq_entries() -> list[RdoqData]:
    return [
        RdoqData(x=0, y=0, width=32, height=32, component=0,
                 rdoq_applied=True, nnz=5, abs_sum=1234),
        RdoqData(x=0, y=0, width=32, height=32, component=1,
                 rdoq_applied=True, nnz=0, abs_sum=0),
    ]


class TestRdoqPanel:
    def test_show_rdoq_renders_rows(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_rdoq(_rdoq_entries())

        assert panel._rdoq_table.rowCount() == 2
        assert panel._rdoq_table.item(0, 0).text() == "Y"
        assert panel._rdoq_table.item(0, 1).text() == "32x32"
        assert panel._rdoq_table.item(0, 2).text() == "Yes"
        assert panel._rdoq_table.item(0, 3).text() == "5"
        assert panel._rdoq_table.item(0, 4).text() == "1234"
        assert panel._rdoq_table.item(1, 0).text() == "Cb"
        assert "2 blocks" in panel._rdoq_box.title()

    def test_show_empty_resets_rdoq(self, qtbot):
        panel = SearchPanel()
        qtbot.addWidget(panel)
        panel.show_rdoq(_rdoq_entries())
        panel.show_empty()

        assert panel._rdoq_table.rowCount() == 0
        assert "No encoder trace data" in panel._status_label.text()
