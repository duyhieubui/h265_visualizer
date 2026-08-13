"""Prediction view panel: displays intra/inter prediction data for a selected PU.

For intra prediction shows the luma/chroma modes, the predicted pixel
visualization and value grid, plus the neighboring reference pixels used for
prediction (visual representation and value grid). For inter prediction shows
the L0/L1/Final prediction arrays of the selected PU.
"""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHeaderView,
    QLabel,
    QScrollArea,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from model.cu import CU
from model.picture import Picture
from model.pu import PU
from model.tu import TU
from rendering.intra_reference import intra_reference_grid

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
        self._tu: TU | None = None
        self._picture: Picture | None = None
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

        self._stats_label = QLabel("")

        self._pred_stack = QWidget()
        self._pred_stack_layout = QVBoxLayout(self._pred_stack)
        self._pred_stack_layout.setContentsMargins(0, 0, 0, 0)
        self._pred_tables: list[QTableWidget] = []

        self._ref_image = QLabel("No reference data")
        self._ref_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._ref_image.setMinimumSize(256, 256)
        self._ref_image.setStyleSheet("background-color: #1e1e1e;")
        self._ref_note_label = QLabel("")
        self._ref_stats_label = QLabel("")
        self._ref_stack = QWidget()
        self._ref_stack_layout = QVBoxLayout(self._ref_stack)
        self._ref_stack_layout.setContentsMargins(0, 0, 0, 0)
        self._ref_tables: list[QTableWidget] = []

        self._tabs = QTabWidget()

        pred_tab = QWidget()
        pred_layout = QVBoxLayout(pred_tab)
        pred_layout.setContentsMargins(0, 0, 0, 0)
        pred_layout.addWidget(self._image_label)
        pred_layout.addWidget(self._stats_label)
        self._tabs.addTab(pred_tab, "Prediction")

        pred_scroll = QScrollArea()
        pred_scroll.setWidgetResizable(True)
        pred_scroll.setWidget(self._pred_stack)
        self._tabs.addTab(pred_scroll, "Prediction values")

        ref_tab = QWidget()
        ref_layout = QVBoxLayout(ref_tab)
        ref_layout.setContentsMargins(0, 0, 0, 0)
        ref_scroll = QScrollArea()
        ref_scroll.setWidgetResizable(True)
        ref_scroll.setWidget(self._ref_image)
        ref_layout.addWidget(ref_scroll)
        ref_layout.addWidget(self._ref_note_label)
        ref_layout.addWidget(self._ref_stats_label)
        ref_matrix_scroll = QScrollArea()
        ref_matrix_scroll.setWidgetResizable(True)
        ref_matrix_scroll.setWidget(self._ref_stack)
        ref_layout.addWidget(ref_matrix_scroll)
        self._tabs.addTab(ref_tab, "Reference pixels")

        layout.addWidget(self._tabs)

    @staticmethod
    def _make_matrix() -> QTableWidget:
        table = QTableWidget()
        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        table.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        return table

    @staticmethod
    def _reset_stack(stack_layout: QVBoxLayout) -> None:
        """Remove all widgets previously added to a matrix stack."""
        while stack_layout.count():
            item = stack_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _set_pred_tables(self, entries: list[tuple[str | None, np.ndarray]]) -> None:
        """Populate the prediction-values stack: one labeled matrix per entry.

        A split PU yields one matrix per TU; a single-TU PU one matrix.
        """
        self._reset_stack(self._pred_stack_layout)
        tables: list[QTableWidget] = []
        for label, arr in entries:
            if label:
                self._pred_stack_layout.addWidget(QLabel(label))
            table = self._make_matrix()
            self._fill_matrix(table, arr)
            self._pred_stack_layout.addWidget(table)
            tables.append(table)
        self._pred_stack_layout.addStretch(1)
        self._pred_tables = tables

    def _set_ref_tables(
        self, entries: list[tuple[str | None, np.ndarray, np.ndarray]]
    ) -> None:
        """Populate the reference-values stack: one labeled matrix per entry."""
        self._reset_stack(self._ref_stack_layout)
        tables: list[QTableWidget] = []
        for label, grid, available in entries:
            if label:
                self._ref_stack_layout.addWidget(QLabel(label))
            table = self._make_matrix()
            self._fill_reference_matrix(table, grid, available)
            self._ref_stack_layout.addWidget(table)
            tables.append(table)
        self._ref_stack_layout.addStretch(1)
        self._ref_tables = tables

    def _pu_tus(self, pu: PU | None = None) -> list[TU]:
        """TUs of the parent CU that lie inside the PU region (tiling it)."""
        pu = pu if pu is not None else self._pu
        if pu is None or self._cu is None:
            return []
        return [
            tu
            for tu in self._cu.tus
            if (
                pu.x <= tu.x
                and tu.x + tu.width <= pu.x + pu.width
                and pu.y <= tu.y
                and tu.y + tu.height <= pu.y + pu.height
            )
        ]

    def show_pu(
        self,
        pu: PU,
        cu: CU | None = None,
        tu: TU | None = None,
        picture: Picture | None = None,
    ) -> None:
        self._cu = cu
        self._tu = tu
        self._picture = picture
        self._pu = self._resolve_pu(pu)
        self._update_info()
        self._update_image()
        self._update_reference()

    def _resolve_pu(self, pu: PU) -> PU:
        """Return the PU unit shown by the panel.

        The prediction unit is always a PU. When a TU is selected, the panel
        shows the PU that contains it (a CU may hold several PUs, and a PU may
        span several TUs), so the displayed prediction is the PU block, not the
        TU's sub-region.
        """
        if self._tu is None or self._cu is None:
            return pu
        for cand in self._cu.pus:
            if (
                cand.x <= self._tu.x
                and self._tu.x + self._tu.width <= cand.x + cand.width
                and cand.y <= self._tu.y
                and self._tu.y + self._tu.height <= cand.y + cand.height
            ):
                return cand
        return pu

    def _assemble_pu_prediction(
        self, pu: PU, cu: CU | None
    ) -> np.ndarray | None:
        """Composite the PU-sized prediction from its constituent TUs.

        The decoder trace captures the prediction signal per transform block
        (intra prediction runs per TU in HM). TUs tile the PU, so the PU's
        prediction block is the union of the captured prediction arrays of the
        TUs inside its region. Returns None when the region is not fully
        covered or no TU carries prediction samples.
        """
        if cu is None:
            return None
        pred = np.full((pu.height, pu.width), np.nan, dtype=np.float64)
        for tu in cu.tus:
            if tu.prediction_y is None:
                continue
            if (
                not (pu.x <= tu.x and tu.x + tu.width <= pu.x + pu.width)
                or not (pu.y <= tu.y and tu.y + tu.height <= pu.y + pu.height)
            ):
                continue
            arr = np.asarray(tu.prediction_y)
            if arr.ndim != 2 or arr.shape != (tu.height, tu.width):
                continue
            dx = tu.x - pu.x
            dy = tu.y - pu.y
            pred[dy : dy + tu.height, dx : dx + tu.width] = arr
        if np.isnan(pred).any():
            return None
        return pred.astype(np.int16)

    def show_empty(self) -> None:
        self._pu = None
        self._cu = None
        self._tu = None
        self._picture = None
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
        self._image_label.setPixmap(QPixmap())
        self._image_label.setText("No prediction data")
        self._stats_label.setText("")
        self._set_pred_tables([])
        self._ref_image.setPixmap(QPixmap())
        self._ref_image.setText("No reference data")
        self._set_ref_tables([])
        self._ref_note_label.setText("")
        self._ref_stats_label.setText("")

    def _update_info(self) -> None:
        if self._pu is None:
            return
        pu = self._pu
        is_intra = pu.pred_mode.upper() == "INTRA"

        self._intra_group.setVisible(is_intra)
        self._inter_group.setVisible(not is_intra)
        self._view_selector.setEnabled(not is_intra)
        if is_intra:
            self._view_selector.setCurrentIndex(3)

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

    def _get_prediction_array(self) -> np.ndarray | None:
        """Return the prediction array for the current selection.

        The prediction unit is the PU: intra assembles the PU-sized block from
        the prediction of its constituent TUs (decoder trace), falling back to
        the PU-level array when no TU data is available. Inter uses the array
        selected by the L0/L1/final view selector.
        """
        if self._pu is None:
            return None
        pu = self._pu

        if pu.pred_mode.upper() == "INTRA":
            assembled = self._assemble_pu_prediction(pu, self._cu)
            if assembled is not None:
                return assembled
            if pu.prediction_final is not None:
                return pu.prediction_final
            return None

        idx = self._view_selector.currentIndex()
        pred = None
        if idx == 0:
            pred = pu.prediction_l0
        elif idx == 1:
            pred = pu.prediction_l1
        elif idx == 2:
            if pu.prediction_l0 is not None and pu.prediction_l1 is not None:
                pred = (
                    pu.prediction_l0.astype(np.float32)
                    + pu.prediction_l1.astype(np.float32)
                ) / 2.0
                pred = pred.astype(np.uint8)
        elif idx == 3:
            pred = pu.prediction_final
        # The decoder trace records the final inter prediction (the block the
        # residual is added to). Separate L0/L1 captures only exist for
        # uni-prediction; fall back to the final block for the other views.
        if pred is None and pu.prediction_final is not None:
            pred = pu.prediction_final
        return pred

    def _update_image(self) -> None:
        if self._pu is None:
            return

        pu = self._pu
        pred = self._get_prediction_array()

        if pred is None:
            self._image_label.setPixmap(QPixmap())
            self._image_label.setText("No prediction data")
            self._set_pred_tables([])
            self._stats_label.setText("")
            return

        tus = self._pu_tus(pu)
        # Per-TU display only applies to intra: inter prediction is genuinely
        # per-PU (motion compensation), and its TUs carry no prediction array.
        # Every TU must carry prediction samples for the per-TU view to be
        # meaningful; otherwise fall back to the single PU array.
        per_tu = (
            pu.pred_mode.upper() == "INTRA"
            and len(tus) > 1
            and all(tu.prediction_y is not None for tu in tus)
        )
        if per_tu:
            x_lines = sorted({tu.x - pu.x for tu in tus if tu.x - pu.x > 0})
            y_lines = sorted({tu.y - pu.y for tu in tus if tu.y - pu.y > 0})
            entries = [
                (
                    f"TU ({tu.x}, {tu.y}) {tu.width}x{tu.height}",
                    np.asarray(tu.prediction_y),
                )
                for tu in sorted(tus, key=lambda t: (t.y, t.x))
            ]
        else:
            x_lines = ()
            y_lines = ()
            entries = [(None, pred)]
        self._display_array(pred, x_lines=x_lines, y_lines=y_lines)
        self._set_pred_tables(entries)

        non_zero = int((pred != 0).sum())
        extra = f" | TUs: {len(tus)}" if per_tu else ""
        self._stats_label.setText(
            f"Shape: {pred.shape} | Min: {pred.min()} | Max: {pred.max()} | "
            f"Non-zero: {non_zero}/{pred.size}{extra}"
        )

    def _display_array(
        self,
        arr: np.ndarray,
        x_lines: tuple[int, ...] = (),
        y_lines: tuple[int, ...] = (),
    ) -> None:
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
        qimage = QImage(
            normalized.data, w, h, w, QImage.Format.Format_Grayscale8
        ).copy()
        pixmap = QPixmap.fromImage(qimage)
        if x_lines or y_lines:
            painter = QPainter(pixmap)
            pen = QPen(QColor(255, 90, 90), 1)
            painter.setPen(pen)
            for gx in x_lines:
                if 0 < gx < w:
                    painter.drawLine(gx, 0, gx, h - 1)
            for gy in y_lines:
                if 0 < gy < h:
                    painter.drawLine(0, gy, w - 1, gy)
            painter.end()
        self._image_label.setPixmap(
            pixmap.scaled(
                256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _update_reference(self) -> None:
        if self._pu is None:
            return
        pu = self._pu

        if pu.pred_mode.upper() != "INTRA":
            self._ref_image.setPixmap(QPixmap())
            self._ref_image.setText("Reference pixels apply to intra prediction only")
            self._set_ref_tables([])
            self._ref_note_label.setText("")
            self._ref_stats_label.setText("")
            return

        if self._picture is None or self._picture.reconstructed_y is None:
            self._ref_image.setPixmap(QPixmap())
            self._ref_image.setText("No reference data (reconstructed frame not loaded)")
            self._set_ref_tables([])
            self._ref_note_label.setText("")
            self._ref_stats_label.setText("")
            return

        recon = self._picture.reconstructed_y
        tus = self._pu_tus(pu)
        if len(tus) > 1:
            self._show_per_tu_reference(pu, tus, recon)
        else:
            self._show_single_reference(pu, recon)

    def _show_single_reference(self, block, recon: np.ndarray) -> None:
        x, y = block.x, block.y
        width, height = block.width, block.height

        grid, available = intra_reference_grid(recon, x, y, width, height)

        pred = self._get_prediction_array()
        combined = grid.copy()
        if pred is not None and pred.shape[0] <= height and pred.shape[1] <= width:
            combined[1 : 1 + pred.shape[0], 1 : 1 + pred.shape[1]] = pred.astype(
                np.float64
            )

        self._display_reference_image(combined)
        self._set_ref_tables([(None, grid, available)])
        self._ref_note_label.setText(
            "Reference samples from reconstructed frame "
            "(pre-deblocking, decoder trace). PU interior shows the "
            "predicted block; dark cells are unavailable at the picture edge."
        )
        n_ref = int(available.sum())
        self._ref_stats_label.setText(
            f"Reference size: {height + 1}x{width + 1} | "
            f"Available: {n_ref}/{available.size - height * width}"
        )

    def _show_per_tu_reference(
        self, pu: PU, tus: list[TU], recon: np.ndarray
    ) -> None:
        """Reference display for a PU whose prediction is split across TUs.

        Each TU is shown on its own with the reference samples it actually
        predicted from: its top row and left column of reconstructed neighbors
        (which for inner TUs include already-reconstructed samples of other TUs
        in the same PU).
        """
        tiles: list[tuple[str, np.ndarray]] = []
        entries: list[tuple[str, np.ndarray, np.ndarray]] = []
        any_pred = False
        for tu in sorted(tus, key=lambda t: (t.y, t.x)):
            grid, available = intra_reference_grid(
                recon, tu.x, tu.y, tu.width, tu.height
            )
            combined = grid.copy()
            if tu.prediction_y is not None:
                pred = np.asarray(tu.prediction_y)
                if pred.shape == (tu.height, tu.width):
                    combined[1 : 1 + tu.height, 1 : 1 + tu.width] = pred.astype(
                        np.float64
                    )
                    any_pred = True
            label = f"TU ({tu.x}, {tu.y}) {tu.width}x{tu.height}"
            tiles.append((label, combined))
            entries.append((label, grid, available))

        self._display_reference_tiles(tiles)
        self._set_ref_tables(entries)
        pred_note = (
            "Block interiors show each TU's predicted samples. "
            if any_pred
            else "No per-TU prediction samples were captured; block interiors "
            "are left blank. "
        )
        self._ref_note_label.setText(
            f"Prediction is split across {len(tus)} transform blocks. Each TU is "
            "shown with its own reference samples - the top row and left column "
            "of reconstructed neighbors it actually predicted from (pre-deblocking, "
            f"decoder trace). {pred_note}"
            "Dark cells are unavailable at the picture edge."
        )
        self._ref_stats_label.setText(
            f"{len(tus)} transform blocks | per-TU reference grids (h+1)x(w+1)"
        )

    def _display_reference_tiles(self, tiles: list[tuple[str, np.ndarray]]) -> None:
        """Render per-TU reference grids as a labeled tile composite."""
        n = len(tiles)
        cols = 1
        while cols * cols < n:
            cols += 1
        rows = (n + cols - 1) // cols
        label_h = 14
        pad = 2
        max_w = max(int(t.shape[1]) for _, t in tiles)
        max_h = max(int(t.shape[0]) for _, t in tiles)
        cell_w = max_w + 2 * pad
        cell_h = label_h + max_h + pad

        composite = QImage(
            cols * cell_w, rows * cell_h, QImage.Format.Format_RGB32
        )
        composite.fill(Qt.GlobalColor.black)
        painter = QPainter(composite)
        painter.setPen(QColor(210, 210, 210))
        font = painter.font()
        font.setPointSize(7)
        painter.setFont(font)
        for i, (label, grid) in enumerate(tiles):
            r, c = divmod(i, cols)
            normalized = self._normalize_reference_grid(grid)
            h, w = normalized.shape
            qimg = QImage(
                normalized.data, w, h, w, QImage.Format.Format_Grayscale8
            ).copy()
            painter.drawImage(c * cell_w + pad, r * cell_h + label_h, qimg)
            painter.drawText(c * cell_w, r * cell_h, label)
        painter.end()

        pixmap = QPixmap.fromImage(composite)
        self._ref_image.setPixmap(
            pixmap.scaled(
                320, 320, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    @staticmethod
    def _normalize_reference_grid(combined: np.ndarray) -> np.ndarray:
        valid = combined[np.isfinite(combined)]
        if valid.size == 0:
            return np.full_like(combined, 70, dtype=np.uint8)
        a_min = valid.min()
        a_max = valid.max()
        if a_max - a_min < 1e-9:
            norm = np.full_like(combined, 128.0)
        else:
            norm = (combined - a_min) / (a_max - a_min) * 255.0
        # Unavailable cells get a distinct dark color.
        return np.where(np.isnan(combined), 70.0, norm).astype(np.uint8)

    def _display_reference_image(self, combined: np.ndarray) -> None:
        normalized = self._normalize_reference_grid(combined)

        h, w = normalized.shape
        qimage = QImage(
            normalized.data, w, h, w, QImage.Format.Format_Grayscale8
        ).copy()
        pixmap = QPixmap.fromImage(qimage)
        self._ref_image.setPixmap(
            pixmap.scaled(
                256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    @staticmethod
    def _fill_reference_matrix(
        table: QTableWidget, grid: np.ndarray, available: np.ndarray
    ) -> None:
        h, w = grid.shape
        table.setRowCount(h)
        table.setColumnCount(w)
        for r in range(h):
            for c in range(w):
                if r > 0 and c > 0:
                    # Block interior is not part of the reference.
                    item = QTableWidgetItem("")
                elif available[r, c]:
                    item = QTableWidgetItem(str(int(round(grid[r, c]))))
                else:
                    item = QTableWidgetItem("–")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(r, c, item)

    @staticmethod
    def _fill_matrix(table: QTableWidget, arr: np.ndarray) -> None:
        h, w = arr.shape
        table.setRowCount(h)
        table.setColumnCount(w)
        for r in range(h):
            for c in range(w):
                item = QTableWidgetItem(str(arr[r, c]))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(r, c, item)

    def _on_view_changed(self) -> None:
        self._update_image()
        self._update_reference()
