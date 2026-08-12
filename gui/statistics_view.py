"""Statistics view: picture-level and sequence-level coding statistics.

Displays QP distribution, prediction-mode distribution, CU-depth distribution,
and bit-cost estimates computed from the generic model.
"""

from __future__ import annotations

from collections import Counter

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from model.picture import Picture


class StatisticsPanel(QWidget):
    """Panel for viewing coding statistics of the current picture."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        self._summary_label = QLabel("No picture loaded")
        self._summary_label.setStyleSheet("color: #aaa; font-style: italic;")
        layout.addWidget(self._summary_label)

        tables_layout = QHBoxLayout()

        self._qp_table = self._make_table("QP Distribution", ["QP", "Count"])
        tables_layout.addWidget(self._qp_table)

        self._mode_table = self._make_table(
            "Prediction Modes", ["Mode", "Count"]
        )
        tables_layout.addWidget(self._mode_table)

        layout.addLayout(tables_layout)

        self._depth_table = self._make_table(
            "CU Depth", ["Depth", "Count"]
        )
        layout.addWidget(self._depth_table)

    @staticmethod
    def _make_table(title: str, headers: list[str]) -> QGroupBox:
        group = QGroupBox(title)
        layout = QVBoxLayout(group)
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        table.verticalHeader().setVisible(False)
        layout.addWidget(table)
        group._table = table
        return group

    def show_picture(self, picture: Picture) -> None:
        qp_counts: Counter = Counter()
        mode_counts: Counter = Counter()
        depth_counts: Counter = Counter()
        total_cus = 0

        for ctu in picture.ctus:
            self._collect_stats(ctu.cus, qp_counts, mode_counts, depth_counts)
            total_cus += len(ctu.cus)

        self._fill_table(self._qp_table._table, qp_counts)
        self._fill_table(self._mode_table._table, mode_counts)
        self._fill_table(self._depth_table._table, depth_counts)

        self._summary_label.setText(
            f"POC={picture.poc} | {picture.slice_type} | "
            f"{picture.width}x{picture.height} | "
            f"{len(picture.ctus)} CTUs | {sum(depth_counts.values())} CUs"
        )

    def show_empty(self) -> None:
        self._summary_label.setText("No picture loaded")
        self._qp_table._table.setRowCount(0)
        self._mode_table._table.setRowCount(0)
        self._depth_table._table.setRowCount(0)

    def _collect_stats(
        self,
        cus: list,
        qp_counts: Counter,
        mode_counts: Counter,
        depth_counts: Counter,
    ) -> None:
        for cu in cus:
            qp_counts[cu.qp] += 1
            mode_counts[cu.pred_mode] += 1
            depth_counts[cu.depth] += 1
            if cu.children:
                self._collect_stats(
                    cu.children, qp_counts, mode_counts, depth_counts
                )

    @staticmethod
    def _fill_table(table: QTableWidget, counts: Counter) -> None:
        items = sorted(counts.items())
        table.setRowCount(len(items))
        for row, (key, count) in enumerate(items):
            k_item = QTableWidgetItem(str(key))
            k_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            v_item = QTableWidgetItem(str(count))
            v_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 0, k_item)
            table.setItem(row, 1, v_item)
