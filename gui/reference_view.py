"""Reference picture viewer: displays reference pictures and predicted blocks for inter PUs.

When an inter PU is selected, this panel:
  1. Loads the reference picture (L0/L1) from the decoded frame buffer
  2. Displays it as an RGB image
  3. Highlights the source block (pu.x + mv, pu.y + mv, pu.w, pu.h)
"""

from __future__ import annotations

from typing import Callable

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from model.picture import Picture
from model.pu import PU
from rendering.yuv_renderer import yuv420_to_rgb


class ReferencePanel(QWidget):
    """Panel for viewing reference pictures and motion-compensated blocks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pu: PU | None = None
        self._frame_loader: Callable[[int], Picture | None] | None = None
        self._current_poc: int = 0
        self._ref_pocs_l0: list[int] = []
        self._ref_pocs_l1: list[int] = []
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
        self._ref_poc_l0_label = QLabel("N/A")
        self._ref_poc_l1_label = QLabel("N/A")

        info_form.addRow("Ref L0:", self._ref_l0_label)
        info_form.addRow("Ref POC L0:", self._ref_poc_l0_label)
        info_form.addRow("MV L0:", self._mv_l0_label)
        info_form.addRow("Ref L1:", self._ref_l1_label)
        info_form.addRow("Ref POC L1:", self._ref_poc_l1_label)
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

    def set_frame_loader(
        self, loader: Callable[[int], Picture | None]
    ) -> None:
        """Set the callback for loading reference frames by POC."""
        self._frame_loader = loader

    def set_current_poc(self, poc: int) -> None:
        self._current_poc = poc

    def set_ref_poc_lists(
        self, l0: list[int] | None = None, l1: list[int] | None = None
    ) -> None:
        """Set the reference POC lists from the slice header."""
        self._ref_pocs_l0 = l0 or []
        self._ref_pocs_l1 = l1 or []

    def show_pu(self, pu: PU) -> None:
        self._pu = pu
        self._update_info()

    def show_empty(self) -> None:
        self._pu = None
        self._ref_l0_label.setText("N/A")
        self._ref_l1_label.setText("N/A")
        self._ref_poc_l0_label.setText("N/A")
        self._ref_poc_l1_label.setText("N/A")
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

        self._load_and_display_reference(pu, is_l0=True)
        self._load_and_display_reference(pu, is_l0=False)

    def _load_and_display_reference(self, pu: PU, is_l0: bool) -> None:
        label = self._l0_image if is_l0 else self._l1_image
        poc_label = self._ref_poc_l0_label if is_l0 else self._ref_poc_l1_label

        ref_idx = pu.ref_idx_l0 if is_l0 else pu.ref_idx_l1
        mv = pu.mv_l0 if is_l0 else pu.mv_l1

        if ref_idx is None or mv is None:
            label.setText(
                "No L0 reference" if is_l0 else "No L1 reference"
            )
            label.setPixmap(QPixmap())
            poc_label.setText("N/A")
            return

        ref_poc = self._estimate_ref_poc(ref_idx, is_l0)
        poc_label.setText(str(ref_poc))

        if self._frame_loader is None:
            label.setText("No frame loader")
            label.setPixmap(QPixmap())
            return

        ref_pic = self._frame_loader(ref_poc)
        if ref_pic is None or ref_pic.reconstructed_y is None:
            label.setText(
                f"Cannot load POC {ref_poc}"
            )
            label.setPixmap(QPixmap())
            return

        rgb = yuv420_to_rgb(
            ref_pic.reconstructed_y,
            ref_pic.reconstructed_cb,
            ref_pic.reconstructed_cr,
            bit_depth=ref_pic.bit_depth,
        )

        src_x = pu.x + round(mv.x_pixels)
        src_y = pu.y + round(mv.y_pixels)
        self._display_with_highlight(label, rgb, src_x, src_y, pu.width, pu.height)

    def _estimate_ref_poc(self, ref_idx: int, is_l0: bool) -> int:
        """Get the POC of the reference picture.

        Uses the slice header's reference POC lists if available.
        Falls back to heuristic (current_poc - ref_idx - 1) otherwise.
        """
        ref_list = self._ref_pocs_l0 if is_l0 else self._ref_pocs_l1
        if ref_list and ref_idx < len(ref_list):
            return ref_list[ref_idx]
        if is_l0:
            return max(0, self._current_poc - (ref_idx + 1))
        else:
            return self._current_poc + (ref_idx + 1)

    @staticmethod
    def _display_with_highlight(
        label: QLabel,
        rgb: np.ndarray,
        bx: int,
        by: int,
        bw: int,
        bh: int,
    ) -> None:
        h, w = rgb.shape[:2]
        qimage = QImage(
            rgb.data, w, h, w * 3, QImage.Format.Format_RGB888
        ).copy()

        painter = QPainter(qimage)
        pen = QPen(QColor(255, 0, 0, 255), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        x0 = max(0, bx)
        y0 = max(0, by)
        x1 = min(w, bx + bw)
        y1 = min(h, by + bh)
        if x1 > x0 and y1 > y0:
            painter.drawRect(x0, y0, x1 - x0, y1 - y0)
        painter.end()

        pixmap = QPixmap.fromImage(qimage)
        label.setPixmap(
            pixmap.scaled(
                200, 200, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
