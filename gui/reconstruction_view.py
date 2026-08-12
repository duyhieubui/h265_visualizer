"""Reconstruction view: shows reconstructed samples for a selected block.

Crops the decoded YUV from the Picture to display per-block reconstruction.
"""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from model.picture import Picture


class ReconstructionPanel(QWidget):
    """Panel for viewing reconstructed samples of a selected block."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._picture: Picture | None = None
        self._block_x = 0
        self._block_y = 0
        self._block_w = 0
        self._block_h = 0
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        info_form = QFormLayout()
        info_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._pos_label = QLabel("N/A")
        self._size_label = QLabel("N/A")
        self._source_label = QLabel("N/A")

        info_form.addRow("Position:", self._pos_label)
        info_form.addRow("Block size:", self._size_label)
        info_form.addRow("Data source:", self._source_label)

        info_group = QGroupBox("Block Info")
        info_group.setLayout(info_form)
        layout.addWidget(info_group)

        self._component_selector = QComboBox()
        self._component_selector.addItems(["Y", "Cb", "Cr"])
        self._component_selector.currentIndexChanged.connect(self._refresh)
        layout.addWidget(self._component_selector)

        self._image_label = QLabel("No reconstruction data")
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumSize(256, 256)
        self._image_label.setStyleSheet("background-color: #1e1e1e;")

        scroll = QScrollArea()
        scroll.setWidget(self._image_label)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)

        self._stats_label = QLabel("")
        layout.addWidget(self._stats_label)

    def set_picture(self, picture: Picture | None) -> None:
        self._picture = picture
        self._refresh()

    def show_block(self, x: int, y: int, w: int, h: int) -> None:
        self._block_x = x
        self._block_y = y
        self._block_w = w
        self._block_h = h
        self._refresh()

    def show_empty(self) -> None:
        self._picture = None
        self._block_w = 0
        self._pos_label.setText("N/A")
        self._size_label.setText("N/A")
        self._source_label.setText("N/A")
        self._image_label.setText("No reconstruction data")
        self._image_label.setPixmap(QPixmap())
        self._stats_label.setText("")

    def _refresh(self) -> None:
        if self._picture is None or self._block_w == 0:
            return

        comp_idx = self._component_selector.currentIndex()
        if comp_idx == 0:
            arr = self._picture.reconstructed_y
            sx, sy = 1, 1
        elif comp_idx == 1:
            arr = self._picture.reconstructed_cb
            sx, sy = 2, 2
        else:
            arr = self._picture.reconstructed_cr
            sx, sy = 2, 2

        if arr is None:
            self._image_label.setText("No decoded YUV data")
            self._image_label.setPixmap(QPixmap())
            self._stats_label.setText("")
            return

        bx = self._block_x // sx
        by = self._block_y // sy
        bw = self._block_w // sx
        bh = self._block_h // sy

        block = arr[by : by + bh, bx : bx + bw]

        self._pos_label.setText(f"({self._block_x}, {self._block_y})")
        self._size_label.setText(f"{self._block_w} x {self._block_h}")
        self._source_label.setText(self._picture.source.name)

        self._display_array(block)
        self._update_stats(block)

    def _display_array(self, arr: np.ndarray) -> None:
        if arr.ndim != 2 or arr.size == 0:
            self._image_label.setText("Empty block")
            return

        arr_float = arr.astype(np.float64)
        a_min = arr_float.min()
        a_max = arr_float.max()
        if a_max - a_min < 1e-9:
            normalized = np.zeros_like(arr_float, dtype=np.uint8)
        else:
            normalized = (
                (arr_float - a_min) / (a_max - a_min) * 255
            ).astype(np.uint8)

        h, w = normalized.shape
        qimage = QImage(
            normalized.data, w, h, w, QImage.Format.Format_Grayscale8
        )
        pixmap = QPixmap.fromImage(qimage)
        self._image_label.setPixmap(
            pixmap.scaled(
                256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _update_stats(self, arr: np.ndarray) -> None:
        if arr.size == 0:
            self._stats_label.setText("")
            return
        self._stats_label.setText(
            f"Shape: {arr.shape} | Min: {arr.min()} | Max: {arr.max()} | "
            f"Mean: {arr.mean():.1f}"
        )
