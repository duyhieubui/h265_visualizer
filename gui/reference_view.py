"""Reference picture viewer: displays reference pictures and predicted blocks for inter PUs."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from model.pu import PU


class ReferencePanel(QWidget):
    """Panel for viewing reference pictures and motion-compensated blocks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pu: PU | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        info_form = QFormLayout()
        info_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._ref_l0_label = QLabel("N/A")
        self._ref_l1_label = QLabel("N/A")
        self._mv_l0_label = QLabel("N/A")
        self._mv_l1_label = QLabel("N/A")
        self._block_pos_label = QLabel("N/A")

        info_form.addRow("Ref L0:", self._ref_l0_label)
        info_form.addRow("MV L0:", self._mv_l0_label)
        info_form.addRow("Ref L1:", self._ref_l1_label)
        info_form.addRow("MV L1:", self._mv_l1_label)
        info_form.addRow("Block position:", self._block_pos_label)

        info_group = QGroupBox("Reference Info")
        info_group.setLayout(info_form)
        layout.addWidget(info_group)

        self._l0_image = QLabel("No L0 reference")
        self._l0_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._l0_image.setMinimumSize(200, 200)
        self._l0_image.setStyleSheet("background-color: #1e1e1e;")

        self._l1_image = QLabel("No L1 reference")
        self._l1_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._l1_image.setMinimumSize(200, 200)
        self._l1_image.setStyleSheet("background-color: #1e1e1e;")

        ref_layout = QVBoxLayout()
        ref_layout.addWidget(QLabel("Reference L0:"))
        ref_layout.addWidget(self._l0_image)
        ref_layout.addWidget(QLabel("Reference L1:"))
        ref_layout.addWidget(self._l1_image)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        wrapper = QWidget()
        wrapper.setLayout(ref_layout)
        scroll.setWidget(wrapper)
        layout.addWidget(scroll)

    def show_pu(self, pu: PU) -> None:
        self._pu = pu
        self._update_info()

    def show_empty(self) -> None:
        self._pu = None
        self._ref_l0_label.setText("N/A")
        self._ref_l1_label.setText("N/A")
        self._mv_l0_label.setText("N/A")
        self._mv_l1_label.setText("N/A")
        self._block_pos_label.setText("N/A")
        self._l0_image.setText("No L0 reference")
        self._l0_image.setPixmap(QPixmap())
        self._l1_image.setText("No L1 reference")
        self._l1_image.setPixmap(QPixmap())

    def _update_info(self) -> None:
        if self._pu is None:
            return
        pu = self._pu

        self._ref_l0_label.setText(
            f"index {pu.ref_idx_l0}" if pu.ref_idx_l0 is not None else "N/A"
        )
        self._ref_l1_label.setText(
            f"index {pu.ref_idx_l1}" if pu.ref_idx_l1 is not None else "N/A"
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

        self._block_pos_label.setText(
            f"({pu.x}, {pu.y}) size {pu.width}x{pu.height}"
        )

        if pu.prediction_l0 is not None:
            self._display_array(self._l0_image, pu.prediction_l0)
        else:
            self._l0_image.setText("No L0 prediction data")

        if pu.prediction_l1 is not None:
            self._display_array(self._l1_image, pu.prediction_l1)
        else:
            self._l1_image.setText("No L1 prediction data")

    def _display_array(self, label: QLabel, arr: np.ndarray) -> None:
        if arr.ndim == 2:
            h, w = arr.shape
            qimage = QImage(arr.data, w, h, w, QImage.Format.Format_Grayscale8)
        elif arr.ndim == 3 and arr.shape[2] == 3:
            h, w = arr.shape[:2]
            qimage = QImage(arr.data, w, h, w * 3, QImage.Format.Format_RGB888)
        else:
            label.setText("Unsupported format")
            return

        pixmap = QPixmap.fromImage(qimage)
        label.setPixmap(
            pixmap.scaled(
                200, 200, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
