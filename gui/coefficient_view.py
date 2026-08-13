"""Coefficient viewer panel: displays transform coefficients as matrix and image."""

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

from model.tu import TU


class CoefficientPanel(QWidget):
    """Panel for viewing quantized and inverse-quantized coefficients."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tu: TU | None = None
        self._qp: int = 0
        self._pred_mode: str = "UNKNOWN"
        self._bit_depth: int = 8
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        controls = QFormLayout()
        self._component_selector = QComboBox()
        self._component_selector.addItems(["Y", "Cb", "Cr"])
        self._component_selector.currentIndexChanged.connect(self._on_changed)
        controls.addRow("Component:", self._component_selector)

        self._mode_selector = QComboBox()
        self._mode_selector.addItems(
            ["Quantized", "Inverse quantized", "Inverse transform residual", "Prediction", "Reconstruction"]
        )
        self._mode_selector.currentIndexChanged.connect(self._on_changed)
        controls.addRow("Mode:", self._mode_selector)

        ctrl_group = QGroupBox("Coefficient View")
        ctrl_group.setLayout(controls)
        layout.addWidget(ctrl_group)

        self._tabs = QTabWidget()

        self._image_label = QLabel("No data")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumSize(256, 256)
        self._image_label.setStyleSheet("background-color: #1e1e1e;")
        self._tabs.addTab(self._image_label, "Magnitude")

        self._table = QTableWidget()
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self._tabs.addTab(self._table, "Matrix values")

        layout.addWidget(self._tabs)

        self._stats_label = QLabel("")
        layout.addWidget(self._stats_label)

    def show_tu(
        self, tu: TU, qp: int = 0, pred_mode: str = "UNKNOWN", bit_depth: int = 8
    ) -> None:
        self._tu = tu
        self._qp = qp
        self._pred_mode = pred_mode
        self._bit_depth = bit_depth
        self._on_changed()

    def show_empty(self) -> None:
        self._tu = None
        self._image_label.setText("No data")
        self._image_label.setPixmap(QPixmap())
        self._table.clear()
        self._table.setRowCount(0)
        self._table.setColumnCount(0)
        self._stats_label.setText("")

    def _on_changed(self) -> None:
        if self._tu is None:
            return

        arr = self._get_array()
        if arr is None:
            self._image_label.setText("Not available")
            self._image_label.setPixmap(QPixmap())
            self._table.clear()
            self._stats_label.setText("")
            return

        self._display_image(arr)
        self._display_table(arr)
        self._update_stats(arr)

    def _get_array(self) -> np.ndarray | None:
        tu = self._tu
        if tu is None:
            return None

        comp = self._component_selector.currentIndex()
        mode = self._mode_selector.currentIndex()

        is_chroma = comp > 0
        if comp == 0:
            coeff = tu.coeff_y
            inv_quant = tu.inverse_quant_y
            residual = tu.residual_y
            prediction = tu.prediction_y
        elif comp == 1:
            coeff = tu.coeff_cb
            inv_quant = tu.inverse_quant_cb
            residual = tu.residual_cb
            prediction = tu.prediction_cb
        else:
            coeff = tu.coeff_cr
            inv_quant = tu.inverse_quant_cr
            residual = tu.residual_cr
            prediction = tu.prediction_cr

        if mode == 0:
            return coeff
        elif mode == 1:
            if inv_quant is not None:
                return inv_quant
            if coeff is None:
                return None
            from rendering.hevc_transform import inverse_quantize
            return inverse_quantize(coeff, self._qp, self._bit_depth, is_chroma)
        elif mode == 2:
            if residual is not None:
                return residual
            if coeff is None:
                return None
            from rendering.hevc_transform import inverse_quantize, inverse_transform
            iq = inverse_quantize(coeff, self._qp, self._bit_depth, is_chroma)
            use_dst = (
                not is_chroma
                and tu.width == 4
                and tu.height == 4
                and self._pred_mode == "INTRA"
            )
            return inverse_transform(iq, self._bit_depth, use_dst)
        elif mode == 3:
            return prediction
        else:
            if prediction is not None:
                from rendering.hevc_transform import reconstruct
                if residual is None and coeff is not None:
                    from rendering.hevc_transform import inverse_quantize, inverse_transform
                    iq = inverse_quantize(coeff, self._qp, self._bit_depth, is_chroma)
                    use_dst = (
                        not is_chroma
                        and tu.width == 4
                        and tu.height == 4
                        and self._pred_mode == "INTRA"
                    )
                    residual = inverse_transform(iq, self._bit_depth, use_dst)
                if residual is not None:
                    return reconstruct(prediction, residual, self._bit_depth)
            return None

    def _display_image(self, arr: np.ndarray) -> None:
        arr_float = arr.astype(np.float64)
        a_min = arr_float.min()
        a_max = arr_float.max()
        if a_max - a_min < 1e-9:
            # Constant block: show as mid-gray rather than invisible black.
            normalized = np.full_like(arr_float, 128, dtype=np.uint8)
        else:
            normalized = ((arr_float - a_min) / (a_max - a_min) * 255).astype(np.uint8)

        h, w = normalized.shape
        qimage = QImage(normalized.data, w, h, w, QImage.Format.Format_Grayscale8)
        pixmap = QPixmap.fromImage(qimage)
        self._image_label.setPixmap(
            pixmap.scaled(
                256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _display_table(self, arr: np.ndarray) -> None:
        h, w = arr.shape
        self._table.setRowCount(h)
        self._table.setColumnCount(w)

        for r in range(h):
            for c in range(w):
                item = QTableWidgetItem(str(arr[r, c]))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self._table.setItem(r, c, item)

    def _update_stats(self, arr: np.ndarray) -> None:
        non_zero = int((arr != 0).sum())
        total = arr.size
        self._stats_label.setText(
            f"Shape: {arr.shape} | Min: {arr.min()} | Max: {arr.max()} | "
            f"Non-zero: {non_zero}/{total} ({100*non_zero//max(1,total)}%)"
        )
