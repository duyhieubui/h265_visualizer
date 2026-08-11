"""Syntax inspector panel: displays coding info for the selected block."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFormLayout,
    QLabel,
    QScrollArea,
    QWidget,
)

from model.ctu import CTU
from model.cu import CU
from model.data_source import DataSource
from model.pu import PU
from model.tu import TU


class SyntaxPanel(QWidget):
    """Displays syntax/coding information for the selected CTU/CU/PU/TU."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._form = QFormLayout()
        self._form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        wrapper = QWidget()
        wrapper.setLayout(self._form)

        scroll = QScrollArea()
        scroll.setWidget(wrapper)
        scroll.setWidgetResizable(True)

        outer = QFormLayout(self)
        outer.addWidget(scroll)

        self._clear()

    def _clear(self) -> None:
        while self._form.rowCount() > 0:
            self._form.removeRow(0)

    def _add_row(self, label: str, value: str) -> None:
        self._form.addRow(QLabel(label), QLabel(value))

    def _add_separator(self, title: str) -> None:
        lbl = QLabel(f"── {title} ──")
        lbl.setStyleSheet("font-weight: bold;")
        self._form.addRow(lbl)

    def show_ctu(self, ctu: CTU) -> None:
        self._clear()
        self._add_separator("CTU")
        self._add_row("CTU address", str(ctu.address))
        self._add_row("Position", f"({ctu.x}, {ctu.y})")
        self._add_row("CTU size", f"{ctu.width} x {ctu.height}")
        self._add_row("CU count", str(len(ctu.cus)))

    def show_cu(self, cu: CU) -> None:
        self._clear()
        self._add_separator("CU")
        self._add_row("Position", f"({cu.x}, {cu.y})")
        self._add_row("CU size", f"{cu.width} x {cu.height}")
        self._add_row("Depth", str(cu.depth))
        self._add_row("QP", str(cu.qp))
        self._add_row("Prediction mode", cu.pred_mode)
        self._add_row("Skip", str(cu.skip_flag))
        self._add_row("Merge", str(cu.merge_flag))
        self._add_row("PU count", str(len(cu.pus)))
        self._add_row("TU count", str(len(cu.tus)))
        self._add_row("Children", str(len(cu.children)))
        self._add_row("Data source", cu.source.name)

    def show_pu(self, pu: PU) -> None:
        self._clear()
        self._add_separator("PU")
        self._add_row("Position", f"({pu.x}, {pu.y})")
        self._add_row("PU size", f"{pu.width} x {pu.height}")
        self._add_row("Prediction mode", pu.pred_mode)

        if pu.inter_dir is not None:
            dir_map = {0: "L0", 1: "L0", 2: "L1", 3: "L0+L1"}
            self._add_row("Inter direction", dir_map.get(pu.inter_dir, str(pu.inter_dir)))

        if pu.ref_idx_l0 is not None:
            self._add_row("Ref index L0", str(pu.ref_idx_l0))
        if pu.ref_idx_l1 is not None:
            self._add_row("Ref index L1", str(pu.ref_idx_l1))

        if pu.mv_l0 is not None:
            self._add_row(
                "MV L0",
                f"({pu.mv_l0.x_qpel}, {pu.mv_l0.y_qpel}) qpel "
                f"= ({pu.mv_l0.x_pixels:.2f}, {pu.mv_l0.y_pixels:.2f}) px",
            )
        if pu.mv_l1 is not None:
            self._add_row(
                "MV L1",
                f"({pu.mv_l1.x_qpel}, {pu.mv_l1.y_qpel}) qpel "
                f"= ({pu.mv_l1.x_pixels:.2f}, {pu.mv_l1.y_pixels:.2f}) px",
            )

        if pu.intra_luma_mode is not None:
            self._add_row("Intra luma mode", str(pu.intra_luma_mode))
        if pu.intra_chroma_mode is not None:
            self._add_row("Intra chroma mode", str(pu.intra_chroma_mode))

        self._add_row("Data source", pu.source.name)

    def show_tu(self, tu: TU) -> None:
        self._clear()
        self._add_separator("TU")
        self._add_row("Position", f"({tu.x}, {tu.y})")
        self._add_row("TU size", f"{tu.width} x {tu.height}")
        self._add_row("CBF Y", str(tu.cbf_y))
        self._add_row("CBF Cb", str(tu.cbf_cb))
        self._add_row("CBF Cr", str(tu.cbf_cr))

        if tu.coeff_y is not None:
            non_zero = int((tu.coeff_y != 0).sum())
            self._add_row("Coeff Y non-zero", str(non_zero))
        if tu.residual_y is not None:
            self._add_row("Residual Y", f"{tu.residual_y.shape}")

        self._add_row("Data source", tu.source.name)

    def show_empty(self) -> None:
        self._clear()
        self._add_row("", "No block selected")
