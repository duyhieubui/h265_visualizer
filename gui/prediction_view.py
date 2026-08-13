"""Prediction view panel: displays intra/inter prediction data for a selected PU."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHeaderView,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from model.cu import CU
from model.pu import PU
from model.tu import TU

_INTRA_MODE_NAMES: dict[int, str] = {
    0: "Planar",
    1: "DC",
    2: "Angular 2",
    3: "Angular 3",
    4: "Angular 4",
    5: "Angular 5",
    6: "Angular 6",
    7: "Angular 7",
    8: "Angular 8",
    9: "Angular 9",
    10: "Angular 10",
    11: "Angular 11",
    12: "Angular 12",
    13: "Angular 13",
    14: "Angular 14",
    15: "Angular 15",
    16: "Angular 16",
    17: "Angular 17",
    18: "Angular 18",
    19: "Angular 19",
    20: "Angular 20",
    21: "Angular 21",
    22: "Angular 22",
    23: "Angular 23",
    24: "Angular 24",
    25: "Angular 25",
    26: "Vertical",
    27: "Angular 27",
    28: "Angular 28",
    29: "Angular 29",
    30: "Angular 30",
    31: "Angular 31",
    32: "Angular 32",
    33: "Angular 33",
    34: "Horizontal",
    35: "Angular 35",
}

DM_MODE = 68


def intra_mode_name(mode: int | None) -> str:
    if mode is None:
        return "N/A"
    if mode == DM_MODE:
        return "DM (derived from luma)"
    return _INTRA_MODE_NAMES.get(mode, f"Angular {mode}")


_INTRA_CATEGORY: dict[int, str] = {}
for _m in range(36):
    if _m == 0:
        _INTRA_CATEGORY[_m] = "Planar"
    elif _m == 1:
        _INTRA_CATEGORY[_m] = "DC"
    elif _m == 26:
        _INTRA_CATEGORY[_m] = "Vertical"
    elif _m == 10:
        _INTRA_CATEGORY[_m] = "Horizontal"
    elif 2 <= _m <= 25:
        _INTRA_CATEGORY[_m] = "Angular (horizontal-ish)"
    else:
        _INTRA_CATEGORY[_m] = "Angular (vertical-ish)"


def intra_category(mode: int | None) -> str:
    if mode is None:
        return "N/A"
    if mode == DM_MODE:
        return "Derived (chroma)"
    return _INTRA_CATEGORY.get(mode, "Unknown")


class PredictionPanel(QWidget):
    """Panel for inspecting prediction data (intra or inter)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pu: PU | None = None
        self._cu: CU | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        self._intra_form = QFormLayout()
        self._intra_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._intra_mode_label = QLabel("N/A")
        self._intra_name_label = QLabel("N/A")
        self._intra_cat_label = QLabel("N/A")
        self._intra_chroma_label = QLabel("N/A")
        self._intra_form.addRow("Luma mode:", self._intra_mode_label)
        self._intra_form.addRow("Mode name:", self._intra_name_label)
        self._intra_form.addRow("Category:", self._intra_cat_label)
        self._intra_form.addRow("Chroma mode:", self._intra_chroma_label)

        self._intra_group = QGroupBox("Intra Prediction")
        self._intra_group.setLayout(self._intra_form)
        layout.addWidget(self._intra_group)

        self._inter_form = QFormLayout()
        self._inter_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._inter_dir_label = QLabel("N/A")
        self._ref_l0_label = QLabel("N/A")
        self._ref_l1_label = QLabel("N/A")
        self._mv_l0_label = QLabel("N/A")
        self._mv_l1_label = QLabel("N/A")
        self._inter_form.addRow("Inter direction:", self._inter_dir_label)
        self._inter_form.addRow("Ref L0:", self._ref_l0_label)
        self._inter_form.addRow("Ref L1:", self._ref_l1_label)
        self._inter_form.addRow("MV L0:", self._mv_l0_label)
        self._inter_form.addRow("MV L1:", self._mv_l1_label)

        self._inter_group = QGroupBox("Inter Prediction")
        self._inter_group.setLayout(self._inter_form)
        layout.addWidget(self._inter_group)

        self._source_label = QLabel("Data source: N/A")
        layout.addWidget(self._source_label)

        self._view_selector = QComboBox()
        self._view_selector.addItems(["L0", "L1", "L0 + L1", "Final prediction"])
        self._view_selector.currentIndexChanged.connect(self._on_view_changed)
        layout.addWidget(self._view_selector)

        self._image_label = QLabel("No prediction data")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumSize(256, 256)
        self._image_label.setStyleSheet("background-color: #1e1e1e;")
        layout.addWidget(self._image_label)

        self._coeff_tabs = QTabWidget()
        self._coeff_table = QTableWidget()
        self._coeff_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self._coeff_tabs.addTab(self._coeff_table, "Matrix values")
        layout.addWidget(self._coeff_tabs)

        self._stats_label = QLabel("")
        layout.addWidget(self._stats_label)

    def show_pu(self, pu: PU, cu: CU | None = None) -> None:
        self._pu = pu
        self._cu = cu
        self._update_info()
        self._update_image()
        self._update_matrix()

    def show_empty(self) -> None:
        self._pu = None
        self._cu = None
        self._intra_mode_label.setText("N/A")
        self._intra_name_label.setText("N/A")
        self._intra_cat_label.setText("N/A")
        self._intra_chroma_label.setText("N/A")
        self._inter_dir_label.setText("N/A")
        self._ref_l0_label.setText("N/A")
        self._ref_l1_label.setText("N/A")
        self._mv_l0_label.setText("N/A")
        self._mv_l1_label.setText("N/A")
        self._source_label.setText("Data source: N/A")
        self._image_label.setText("No prediction data")
        self._image_label.setPixmap(QPixmap())
        self._coeff_table.clear()
        self._coeff_table.setRowCount(0)
        self._coeff_table.setColumnCount(0)
        self._stats_label.setText("")

    def _update_info(self) -> None:
        if self._pu is None:
            return
        pu = self._pu
        is_intra = pu.pred_mode.upper() == "INTRA"

        self._intra_group.setVisible(is_intra)
        self._inter_group.setVisible(not is_intra)

        if is_intra:
            self._intra_mode_label.setText(
                str(pu.intra_luma_mode) if pu.intra_luma_mode is not None else "N/A"
            )
            self._intra_name_label.setText(intra_mode_name(pu.intra_luma_mode))
            self._intra_cat_label.setText(intra_category(pu.intra_luma_mode))
            self._intra_chroma_label.setText(
                str(pu.intra_chroma_mode) if pu.intra_chroma_mode is not None else "N/A"
            )
        else:
            dir_map = {1: "L0", 2: "L1", 3: "L0 + L1"}
            self._inter_dir_label.setText(
                dir_map.get(pu.inter_dir, "N/A") if pu.inter_dir is not None else "N/A"
            )
            self._ref_l0_label.setText(
                str(pu.ref_idx_l0) if pu.ref_idx_l0 is not None else "N/A"
            )
            self._ref_l1_label.setText(
                str(pu.ref_idx_l1) if pu.ref_idx_l1 is not None else "N/A"
            )
            if pu.mv_l0 is not None:
                self._mv_l0_label.setText(
                    f"({pu.mv_l0.x_qpel}, {pu.mv_l0.y_qpel}) qpel "
                    f"= ({pu.mv_l0.x_pixels:.2f}, {pu.mv_l0.y_pixels:.2f}) px"
                )
            else:
                self._mv_l0_label.setText("N/A")
            if pu.mv_l1 is not None:
                self._mv_l1_label.setText(
                    f"({pu.mv_l1.x_qpel}, {pu.mv_l1.y_qpel}) qpel "
                    f"= ({pu.mv_l1.x_pixels:.2f}, {pu.mv_l1.y_pixels:.2f}) px"
                )
            else:
                self._mv_l1_label.setText("N/A")

        self._source_label.setText(f"Data source: {pu.source.name}")

    def _update_image(self) -> None:
        if self._pu is None:
            return

        idx = self._view_selector.currentIndex()
        pred = None

        if idx == 0 and self._pu.prediction_l0 is not None:
            pred = self._pu.prediction_l0
        elif idx == 1 and self._pu.prediction_l1 is not None:
            pred = self._pu.prediction_l1
        elif idx == 2:
            if self._pu.prediction_l0 is not None and self._pu.prediction_l1 is not None:
                pred = (
                    self._pu.prediction_l0.astype(np.float32)
                    + self._pu.prediction_l1.astype(np.float32)
                ) / 2.0
                pred = pred.astype(np.uint8)
        elif idx == 3 and self._pu.prediction_final is not None:
            pred = self._pu.prediction_final

        if pred is None:
            self._image_label.setText("No prediction data")
            self._image_label.setPixmap(QPixmap())
            return

        self._display_array(pred)

    def _update_matrix(self) -> None:
        if self._cu is None or not self._cu.tus:
            self._coeff_table.clear()
            self._coeff_table.setRowCount(0)
            self._coeff_table.setColumnCount(0)
            self._stats_label.setText("")
            return

        tu = self._cu.tus[0]
        arr = tu.coeff_y
        if arr is None:
            self._coeff_table.clear()
            self._coeff_table.setRowCount(0)
            self._coeff_table.setColumnCount(0)
            self._stats_label.setText("No coefficient data")
            return

        h, w = arr.shape
        self._coeff_table.setRowCount(h)
        self._coeff_table.setColumnCount(w)
        for r in range(h):
            for c in range(w):
                item = QTableWidgetItem(str(arr[r, c]))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self._coeff_table.setItem(r, c, item)

        non_zero = int((arr != 0).sum())
        total = arr.size
        self._stats_label.setText(
            f"Shape: {arr.shape} | Min: {arr.min()} | Max: {arr.max()} | "
            f"Non-zero: {non_zero}/{total} ({100*non_zero//max(1,total)}%)"
        )

    def _display_array(self, arr: np.ndarray) -> None:
        if arr.ndim == 2:
            h, w = arr.shape
            qimage = QImage(arr.data, w, h, w, QImage.Format.Format_Grayscale8)
        elif arr.ndim == 3 and arr.shape[2] == 3:
            h, w = arr.shape[:2]
            qimage = QImage(arr.data, w, h, w * 3, QImage.Format.Format_RGB888)
        else:
            self._image_label.setText("Unsupported array format")
            return

        pixmap = QPixmap.fromImage(qimage)
        self._image_label.setPixmap(
            pixmap.scaled(
                256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _on_view_changed(self) -> None:
        self._update_image()
