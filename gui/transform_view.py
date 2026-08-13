"""Transform / reconstruction pipeline view.

Displays each stage of the transform pipeline for a selected TU:
  Original → Prediction → Residual → Transform coefficients →
  Quantized coefficients → Inverse quantization → Inverse transform →
  Reconstructed residual → Reconstruction
"""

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

_PIPELINE_STAGES = [
    "Original",
    "Prediction",
    "Residual",
    "Transform coefficients",
    "Quantized coefficients",
    "Inverse quantized",
    "Inverse transform residual",
    "Reconstruction (pred + residual)",
]


class TransformPanel(QWidget):
    """Panel for inspecting the transform/reconstruction pipeline of a TU."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tu: TU | None = None
        self._qp: int = 0
        self._pred_mode: str = "UNKNOWN"
        self._bit_depth: int = 8
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        info_form = QFormLayout()
        info_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._pos_label = QLabel("N/A")
        self._size_label = QLabel("N/A")
        self._cbf_y_label = QLabel("N/A")
        self._cbf_cb_label = QLabel("N/A")
        self._cbf_cr_label = QLabel("N/A")
        self._source_label = QLabel("N/A")

        info_form.addRow("Position:", self._pos_label)
        info_form.addRow("TU size:", self._size_label)
        info_form.addRow("CBF Y:", self._cbf_y_label)
        info_form.addRow("CBF Cb:", self._cbf_cb_label)
        info_form.addRow("CBF Cr:", self._cbf_cr_label)
        info_form.addRow("Data source:", self._source_label)

        info_group = QGroupBox("TU Info")
        info_group.setLayout(info_form)
        layout.addWidget(info_group)

        self._stage_selector = QComboBox()
        self._stage_selector.addItems(_PIPELINE_STAGES)
        self._stage_selector.currentIndexChanged.connect(self._on_stage_changed)
        layout.addWidget(self._stage_selector)

        self._component_selector = QComboBox()
        self._component_selector.addItems(["Y", "Cb", "Cr"])
        self._component_selector.currentIndexChanged.connect(self._on_stage_changed)
        layout.addWidget(self._component_selector)

        self._image_label = QLabel("No transform data")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumSize(256, 256)
        self._image_label.setStyleSheet("background-color: #1e1e1e;")

        scroll = QScrollArea()
        scroll.setWidget(self._image_label)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)

        self._matrix_tabs = QTabWidget()
        self._matrix_table = QTableWidget()
        self._matrix_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self._matrix_tabs.addTab(self._matrix_table, "Matrix values")
        layout.addWidget(self._matrix_tabs)

        self._stats_label = QLabel("")
        layout.addWidget(self._stats_label)

    def show_tu(
        self, tu: TU, qp: int = 0, pred_mode: str = "UNKNOWN", bit_depth: int = 8
    ) -> None:
        self._tu = tu
        self._qp = qp
        self._pred_mode = pred_mode
        self._bit_depth = bit_depth
        self._update_info()
        self._on_stage_changed()

    def show_empty(self) -> None:
        self._tu = None
        self._pos_label.setText("N/A")
        self._size_label.setText("N/A")
        self._cbf_y_label.setText("N/A")
        self._cbf_cb_label.setText("N/A")
        self._cbf_cr_label.setText("N/A")
        self._source_label.setText("N/A")
        self._image_label.setText("No transform data")
        self._image_label.setPixmap(QPixmap())
        self._matrix_table.clear()
        self._matrix_table.setRowCount(0)
        self._matrix_table.setColumnCount(0)
        self._stats_label.setText("")

    def _update_info(self) -> None:
        if self._tu is None:
            return
        tu = self._tu
        self._pos_label.setText(f"({tu.x}, {tu.y})")
        self._size_label.setText(f"{tu.width} x {tu.height}")
        self._cbf_y_label.setText(str(tu.cbf_y))
        self._cbf_cb_label.setText(str(tu.cbf_cb))
        self._cbf_cr_label.setText(str(tu.cbf_cr))
        self._source_label.setText(tu.source.name)

    def _on_stage_changed(self) -> None:
        if self._tu is None:
            return

        stage_idx = self._stage_selector.currentIndex()
        comp_idx = self._component_selector.currentIndex()
        arr = self._get_stage_array(stage_idx, comp_idx)

        if arr is None:
            self._image_label.setText("Not available")
            self._image_label.setPixmap(QPixmap())
            self._matrix_table.clear()
            self._matrix_table.setRowCount(0)
            self._matrix_table.setColumnCount(0)
            self._stats_label.setText("")
            return

        self._display_array(arr)
        self._display_matrix(arr)
        self._update_stats(arr)

    def _get_stage_array(self, stage: int, comp: int) -> np.ndarray | None:
        tu = self._tu
        if tu is None:
            return None

        is_chroma = comp > 0
        if comp == 0:
            coeff = tu.coeff_y
            inverse_quant = tu.inverse_quant_y
            residual = tu.residual_y
            prediction = tu.prediction_y
            original = tu.original_y
            recon = tu.recon_y
        elif comp == 1:
            coeff = tu.coeff_cb
            inverse_quant = tu.inverse_quant_cb
            residual = tu.residual_cb
            prediction = tu.prediction_cb
            original = tu.original_cb
            recon = tu.recon_cb
        else:
            coeff = tu.coeff_cr
            inverse_quant = tu.inverse_quant_cr
            residual = tu.residual_cr
            prediction = tu.prediction_cr
            original = tu.original_cr
            recon = tu.recon_cr

        from rendering.hevc_transform import (
            inverse_quantize,
            inverse_transform,
            forward_transform,
            reconstruct,
        )

        use_dst = (
            not is_chroma
            and tu.width == 4
            and tu.height == 4
            and self._pred_mode == "INTRA"
        )

        if stage == 0:
            return original
        elif stage == 1:
            return prediction
        elif stage == 2:
            if residual is not None:
                return residual
            if original is not None and prediction is not None:
                return (original.astype(np.int64) - prediction.astype(np.int64)).astype(np.int16)
            return None
        elif stage == 3:
            # Pre-quantization transform coefficients exist only when a
            # residual is actually available (encoder trace or derivable from
            # original - prediction). They cannot be reconstructed from the
            # quantized levels in the bitstream, so do not synthesize them.
            if residual is None:
                if original is not None and prediction is not None:
                    residual = (original.astype(np.int64) - prediction.astype(np.int64)).astype(np.int16)
                else:
                    return None
            return forward_transform(residual, self._bit_depth, use_dst)
        elif stage == 4:
            return coeff
        elif stage == 5:
            if inverse_quant is not None:
                return inverse_quant
            if coeff is None:
                return None
            return inverse_quantize(coeff, self._qp, self._bit_depth, is_chroma)
        elif stage == 6:
            if residual is not None:
                return residual
            if coeff is None:
                return None
            if inverse_quant is None:
                inverse_quant = inverse_quantize(coeff, self._qp, self._bit_depth, is_chroma)
            return inverse_transform(inverse_quant, self._bit_depth, use_dst)
        elif stage == 7:
            if prediction is not None:
                if residual is None and coeff is not None:
                    if inverse_quant is None:
                        inverse_quant = inverse_quantize(coeff, self._qp, self._bit_depth, is_chroma)
                    residual = inverse_transform(inverse_quant, self._bit_depth, use_dst)
                if residual is not None:
                    return reconstruct(prediction, residual, self._bit_depth)
            if recon is not None:
                return recon
            return None
        return None

    def _display_array(self, arr: np.ndarray) -> None:
        if arr.ndim != 2:
            self._image_label.setText("Unsupported array format")
            return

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

    def _display_matrix(self, arr: np.ndarray) -> None:
        h, w = arr.shape
        self._matrix_table.setRowCount(h)
        self._matrix_table.setColumnCount(w)
        for r in range(h):
            for c in range(w):
                item = QTableWidgetItem(str(arr[r, c]))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self._matrix_table.setItem(r, c, item)

    def _update_stats(self, arr: np.ndarray) -> None:
        non_zero = int((arr != 0).sum())
        total = arr.size
        self._stats_label.setText(
            f"Shape: {arr.shape} | Min: {arr.min()} | Max: {arr.max()} | "
            f"Non-zero: {non_zero}/{total}"
        )
