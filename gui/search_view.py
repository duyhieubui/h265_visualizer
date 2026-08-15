"""Encoder search / RDO view: displays mode-decision candidates for a selected CU/PU.

Only available when an HM encoder trace exists (spec §16-17). Two tables:

  - RDO candidates (spec §16): every mode decision evaluated during
    xCompressCU, sorted by RD cost with the best highlighted.
  - Intra search history (spec §17): the full 35-mode first-pass SATD table for
    a CU's luma intra prediction, with a predicted-block preview for the
    selected row.
"""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QGroupBox,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from backend.hm_trace import IntraCandidate, ModeCandidate, MotionCandidate, MvpCandidate, RdoqData
from gui.prediction_view import intra_mode_name


def _normalize_to_gray(arr: np.ndarray) -> np.ndarray:
    """Normalize a 2D array to 0..255 grayscale (constant blocks → mid-gray)."""
    arr_float = arr.astype(np.float64)
    a_min = arr_float.min()
    a_max = arr_float.max()
    if a_max - a_min < 1e-9:
        return np.full_like(arr_float, 128, dtype=np.uint8)
    return ((arr_float - a_min) / (a_max - a_min) * 255).astype(np.uint8)


def _array_to_pixmap(arr: np.ndarray, size: int = 192) -> QPixmap | None:
    """Render a 2D prediction array as a scaled grayscale pixmap."""
    if arr is None or getattr(arr, "ndim", 0) != 2:
        return None
    normalized = _normalize_to_gray(arr)
    h, w = normalized.shape
    qimage = QImage(
        normalized.data, w, h, w, QImage.Format.Format_Grayscale8
    ).copy()
    pixmap = QPixmap.fromImage(qimage)
    return pixmap.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


class SearchPanel(QWidget):
    """Panel for viewing encoder mode-decision candidates and RD costs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._intra_candidates: list[IntraCandidate] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        self._status_label = QLabel("No encoder trace data")
        self._status_label.setStyleSheet("color: #aaa; font-style: italic;")
        layout.addWidget(self._status_label)

        # ---- RDO candidates (spec §16) ----
        self._rdo_box = QGroupBox("RDO candidates")
        rdo_layout = QVBoxLayout(self._rdo_box)
        self._table = QTableWidget()
        self._table.setColumnCount(11)
        self._table.setHorizontalHeaderLabels([
            "Candidate",
            "Partition",
            "Intra mode",
            "Ref",
            "MV",
            "Bits",
            "Distortion",
            "SATD",
            "SAD",
            "RD Cost",
            "Status",
        ])
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        rdo_layout.addWidget(self._table)
        layout.addWidget(self._rdo_box)

        # ---- Intra search history (spec §17) ----
        self._intra_box = QGroupBox("Intra search")
        intra_layout = QVBoxLayout(self._intra_box)
        self._intra_table = QTableWidget()
        self._intra_table.setColumnCount(6)
        self._intra_table.setHorizontalHeaderLabels([
            "Mode",
            "SATD",
            "SAD",
            "Bits",
            "RD Cost",
            "Status",
        ])
        self._intra_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._intra_table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        intra_header = self._intra_table.horizontalHeader()
        intra_header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._intra_table.itemSelectionChanged.connect(
            self._on_intra_selection_changed
        )
        intra_layout.addWidget(self._intra_table)

        self._intra_preview = QLabel("Select an intra mode to preview its prediction")
        self._intra_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._intra_preview.setStyleSheet("color: #aaa; font-style: italic;")
        self._intra_preview.setMinimumHeight(200)
        intra_layout.addWidget(self._intra_preview)
        layout.addWidget(self._intra_box)

        # ---- MVP / AMVP candidates (spec §16 "MVP candidate") ----
        self._mvp_box = QGroupBox("MVP candidates (AMVP)")
        mvp_layout = QVBoxLayout(self._mvp_box)
        self._mvp_table = QTableWidget()
        self._mvp_table.setColumnCount(6)
        self._mvp_table.setHorizontalHeaderLabels([
            "Ref list",
            "Ref idx",
            "MVP idx",
            "MV",
            "Template cost",
            "Status",
        ])
        mvp_header = self._mvp_table.horizontalHeader()
        mvp_header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        mvp_layout.addWidget(self._mvp_table)
        layout.addWidget(self._mvp_box)

        # ---- Motion search history (spec §21) ----
        self._motion_box = QGroupBox("Motion search")
        motion_layout = QVBoxLayout(self._motion_box)
        self._motion_table = QTableWidget()
        self._motion_table.setColumnCount(6)
        self._motion_table.setHorizontalHeaderLabels([
            "Ref list",
            "Ref idx",
            "MV",
            "Search cost",
            "Stage",
            "Status",
        ])
        motion_header = self._motion_table.horizontalHeader()
        motion_header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        motion_layout.addWidget(self._motion_table)
        layout.addWidget(self._motion_box)

        # ---- RDOQ decisions (spec §21) ----
        self._rdoq_box = QGroupBox("RDOQ decisions")
        rdoq_layout = QVBoxLayout(self._rdoq_box)
        self._rdoq_table = QTableWidget()
        self._rdoq_table.setColumnCount(6)
        self._rdoq_table.setHorizontalHeaderLabels([
            "Component",
            "Size",
            "RDOQ applied",
            "Non-zero coeffs",
            "Abs level sum",
            "Region",
        ])
        rdoq_header = self._rdoq_table.horizontalHeader()
        rdoq_header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        rdoq_layout.addWidget(self._rdoq_table)
        layout.addWidget(self._rdoq_box)

    # ------------------------------------------------------------------
    # RDO candidates table (spec §16)
    # ------------------------------------------------------------------
    def show_candidates(self, candidates: list[ModeCandidate]) -> None:
        self._table.setRowCount(len(candidates))

        for row, mc in enumerate(candidates):
            self._set_cell(self._table, row, 0, mc.candidate_type)
            self._set_cell(self._table, row, 1, mc.partition_mode)
            if mc.intra_mode is not None and mc.intra_mode >= 0:
                self._set_cell(self._table, row, 2, intra_mode_name(mc.intra_mode))
            else:
                self._set_cell(self._table, row, 2, "-")
            self._set_cell(self._table, row, 3, str(mc.ref_idx) if mc.ref_idx is not None else "-")
            if mc.mv is not None:
                self._set_cell(
                    self._table, row, 4, f"({mc.mv.x_qpel}, {mc.mv.y_qpel})"
                )
            else:
                self._set_cell(self._table, row, 4, "-")
            self._set_cell(self._table, row, 5, str(mc.bits))
            self._set_cell(self._table, row, 6, str(mc.distortion))
            self._set_cell(self._table, row, 7, str(mc.satd) if mc.satd else "-")
            self._set_cell(self._table, row, 8, str(mc.sad) if mc.sad else "-")
            self._set_cell(self._table, row, 9, f"{mc.rd_cost:.1f}")

            status = "BEST" if mc.selected_flag else ""
            item = QTableWidgetItem(status)
            if mc.selected_flag:
                item.setForeground(Qt.GlobalColor.green)
                item.setFont(QFont("", weight=QFont.Weight.Bold))
            self._table.setItem(row, 10, item)

        if candidates:
            best = min(candidates, key=lambda c: c.rd_cost)
            self._status_label.setText(
                f"{len(candidates)} candidates | "
                f"Best: {best.candidate_type} {best.partition_mode} "
                f"RD={best.rd_cost:.1f}"
            )
        else:
            self._status_label.setText("No candidates")

    # ------------------------------------------------------------------
    # Intra search history table (spec §17)
    # ------------------------------------------------------------------
    def show_intra_candidates(
        self, candidates: list[IntraCandidate] | None
    ) -> None:
        self._intra_candidates = list(candidates or [])
        self._intra_table.setRowCount(len(self._intra_candidates))
        self._intra_preview.setText("Select an intra mode to preview its prediction")
        self._intra_preview.setStyleSheet("color: #aaa; font-style: italic;")

        for row, ic in enumerate(self._intra_candidates):
            self._set_cell(self._intra_table, row, 0, intra_mode_name(ic.intra_mode))
            self._set_cell(self._intra_table, row, 1, str(ic.satd) if ic.satd else "-")
            self._set_cell(self._intra_table, row, 2, str(ic.sad) if ic.sad else "-")
            self._set_cell(self._intra_table, row, 3, str(ic.bits))
            self._set_cell(self._intra_table, row, 4, f"{ic.rd_cost:.1f}")

            status = "SELECTED" if ic.selected_flag else ""
            item = QTableWidgetItem(status)
            if ic.selected_flag:
                item.setForeground(Qt.GlobalColor.green)
                item.setFont(QFont("", weight=QFont.Weight.Bold))
            self._intra_table.setItem(row, 5, item)

        if self._intra_candidates:
            sel = [ic for ic in self._intra_candidates if ic.selected_flag]
            best = min(
                self._intra_candidates, key=lambda c: c.rd_cost
            )
            label = (
                f"{len(self._intra_candidates)} intra modes | "
                f"Selected: {intra_mode_name(sel[0].intra_mode) if sel else '?'}"
            )
            self._intra_box.setTitle(f"Intra search ({len(self._intra_candidates)} modes)")
            self._status_label.setText(label)
        else:
            self._intra_box.setTitle("Intra search")
            self._status_label.setText("No intra search data")

    def _on_intra_selection_changed(self) -> None:
        rows = self._intra_table.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        if row < 0 or row >= len(self._intra_candidates):
            return
        ic = self._intra_candidates[row]
        pixmap = _array_to_pixmap(ic.prediction)
        if pixmap is None:
            self._intra_preview.setPixmap(QPixmap())
            self._intra_preview.setText("No prediction block for this mode")
            self._intra_preview.setStyleSheet("color: #aaa; font-style: italic;")
            return
        self._intra_preview.setPixmap(pixmap)
        self._intra_preview.setStyleSheet("")

    # ------------------------------------------------------------------
    # MVP / AMVP candidates table (spec §16 "MVP candidate")
    # ------------------------------------------------------------------
    def show_mvp_candidates(
        self, candidates: list[MvpCandidate] | None
    ) -> None:
        candidates = list(candidates or [])
        self._mvp_table.setRowCount(len(candidates))

        for row, mc in enumerate(candidates):
            ref_name = {0: "L0", 1: "L1"}.get(mc.ref_list, str(mc.ref_list))
            self._set_cell(self._mvp_table, row, 0, ref_name)
            self._set_cell(self._mvp_table, row, 1, str(mc.ref_idx))
            self._set_cell(self._mvp_table, row, 2, str(mc.mvp_idx))
            if mc.mv is not None:
                self._set_cell(
                    self._mvp_table, row, 3,
                    f"({mc.mv.x_qpel}, {mc.mv.y_qpel})",
                )
            else:
                self._set_cell(self._mvp_table, row, 3, "-")
            self._set_cell(self._mvp_table, row, 4, str(mc.template_cost))

            status = "SELECTED" if mc.selected_flag else ""
            item = QTableWidgetItem(status)
            if mc.selected_flag:
                item.setForeground(Qt.GlobalColor.green)
                item.setFont(QFont("", weight=QFont.Weight.Bold))
            self._mvp_table.setItem(row, 5, item)

        if candidates:
            self._mvp_box.setTitle(
                f"MVP candidates (AMVP) ({len(candidates)} candidates)"
            )
        else:
            self._mvp_box.setTitle("MVP candidates (AMVP)")

    # ------------------------------------------------------------------
    # Motion search history table (spec §21)
    # ------------------------------------------------------------------
    def show_motion_candidates(
        self, candidates: list[MotionCandidate] | None
    ) -> None:
        candidates = list(candidates or [])
        self._motion_table.setRowCount(len(candidates))

        for row, mc in enumerate(candidates):
            ref_name = {0: "L0", 1: "L1"}.get(mc.ref_list, str(mc.ref_list))
            self._set_cell(self._motion_table, row, 0, ref_name)
            self._set_cell(self._motion_table, row, 1, str(mc.ref_idx))
            if mc.mv is not None:
                self._set_cell(
                    self._motion_table, row, 2,
                    f"({mc.mv.x_qpel}, {mc.mv.y_qpel})",
                )
            else:
                self._set_cell(self._motion_table, row, 2, "-")
            self._set_cell(self._motion_table, row, 3, str(mc.cost))
            stage = "Integer" if mc.stage == 0 else "Final"
            self._set_cell(self._motion_table, row, 4, stage)

            status = "SELECTED" if mc.selected_flag else ""
            item = QTableWidgetItem(status)
            if mc.selected_flag:
                item.setForeground(Qt.GlobalColor.green)
                item.setFont(QFont("", weight=QFont.Weight.Bold))
            self._motion_table.setItem(row, 5, item)

        if candidates:
            self._motion_box.setTitle(
                f"Motion search ({len(candidates)} points)"
            )
        else:
            self._motion_box.setTitle("Motion search")

    # ------------------------------------------------------------------
    # RDOQ decisions table (spec §21)
    # ------------------------------------------------------------------
    def show_rdoq(self, entries: list[RdoqData] | None) -> None:
        entries = list(entries or [])
        self._rdoq_table.setRowCount(len(entries))

        comp_names = {0: "Y", 1: "Cb", 2: "Cr"}
        for row, rd in enumerate(entries):
            self._set_cell(
                self._rdoq_table, row, 0,
                comp_names.get(rd.component, str(rd.component)),
            )
            self._set_cell(
                self._rdoq_table, row, 1,
                f"{rd.width}x{rd.height}",
            )
            self._set_cell(
                self._rdoq_table, row, 2,
                "Yes" if rd.rdoq_applied else "No",
            )
            self._set_cell(self._rdoq_table, row, 3, str(rd.nnz))
            self._set_cell(self._rdoq_table, row, 4, str(rd.abs_sum))
            self._set_cell(
                self._rdoq_table, row, 5,
                f"({rd.x}, {rd.y})",
            )

        if entries:
            self._rdoq_box.setTitle(
                f"RDOQ decisions ({len(entries)} blocks)"
            )
        else:
            self._rdoq_box.setTitle("RDOQ decisions")

    # ------------------------------------------------------------------
    def show_empty(self) -> None:
        self._status_label.setText(
            "No encoder trace data — requires HM encoder trace"
        )
        self._table.setRowCount(0)
        self._intra_candidates = []
        self._intra_table.setRowCount(0)
        self._intra_preview.setText("Select an intra mode to preview its prediction")
        self._intra_preview.setStyleSheet("color: #aaa; font-style: italic;")
        self._intra_box.setTitle("Intra search")
        self._mvp_table.setRowCount(0)
        self._mvp_box.setTitle("MVP candidates (AMVP)")
        self._motion_table.setRowCount(0)
        self._motion_box.setTitle("Motion search")
        self._rdoq_table.setRowCount(0)
        self._rdoq_box.setTitle("RDOQ decisions")

    def _set_cell(self, table: QTableWidget, row: int, col: int, text: str) -> None:
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        table.setItem(row, col, item)
