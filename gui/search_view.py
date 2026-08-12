"""Encoder search / RDO view: displays mode-decision candidates for a selected CU/PU.

Only available when an HM encoder trace exists (spec §16-17).
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from backend.hm_trace import ModeCandidate


class SearchPanel(QWidget):
    """Panel for viewing encoder mode-decision candidates and RD costs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        self._status_label = QLabel("No encoder trace data")
        self._status_label.setStyleSheet("color: #aaa; font-style: italic;")
        layout.addWidget(self._status_label)

        self._table = QTableWidget()
        self._table.setColumnCount(8)
        self._table.setHorizontalHeaderLabels([
            "Candidate",
            "Partition",
            "Bits",
            "Distortion",
            "SATD",
            "SAD",
            "RD Cost",
            "Status",
        ])
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._table)

    def show_candidates(self, candidates: list[ModeCandidate]) -> None:
        self._table.setRowCount(len(candidates))

        for row, mc in enumerate(candidates):
            self._set_cell(row, 0, mc.candidate_type)
            self._set_cell(row, 1, mc.partition_mode)
            self._set_cell(row, 2, str(mc.bits))
            self._set_cell(row, 3, str(mc.distortion))
            self._set_cell(row, 4, str(mc.satd) if mc.satd else "-")
            self._set_cell(row, 5, str(mc.sad) if mc.sad else "-")
            self._set_cell(row, 6, f"{mc.rd_cost:.1f}")

            status = "BEST" if mc.selected_flag else ""
            item = QTableWidgetItem(status)
            if mc.selected_flag:
                item.setForeground(Qt.GlobalColor.green)
                from PyQt6.QtGui import QFont
                item.setFont(QFont("", weight=QFont.Weight.Bold))
            self._table.setItem(row, 7, item)

        if candidates:
            best = min(candidates, key=lambda c: c.rd_cost)
            self._status_label.setText(
                f"{len(candidates)} candidates | "
                f"Best: {best.candidate_type} {best.partition_mode} "
                f"RD={best.rd_cost:.1f}"
            )
        else:
            self._status_label.setText("No candidates")

    def show_empty(self) -> None:
        self._status_label.setText(
            "No encoder trace data — requires HM encoder trace"
        )
        self._table.setRowCount(0)

    @staticmethod
    def _set_cell(row: int, col: int, text: str) -> None:
        from PyQt6.QtWidgets import QTableWidget, QTableWidgetItem
        pass

    def _set_cell(self, row: int, col: int, text: str) -> None:
        item = QTableWidgetItem(text)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self._table.setItem(row, col, item)
