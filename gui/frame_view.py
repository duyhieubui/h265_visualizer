from __future__ import annotations

from enum import Enum, auto

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPen,
    QPolygonF,
)
from PyQt6.QtWidgets import QGraphicsScene, QGraphicsView

from model.ctu import CTU
from model.cu import CU
from model.picture import Picture
from model.pu import PU
from model.tu import TU


class OverlayMode(Enum):
    NONE = auto()
    CTU = auto()
    CU = auto()
    PU = auto()
    TU = auto()
    QP_HEATMAP = auto()
    DEPTH_HEATMAP = auto()
    PRED_MODE_MAP = auto()
    BIT_COST_MAP = auto()
    MV_MAP = auto()
    RDOQ_MAP = auto()
    MOTION_SEARCH = auto()


_OVERLAY_COLORS = {
    OverlayMode.CTU: QColor(0, 255, 0, 200),
    OverlayMode.CU: QColor(0, 180, 255, 200),
    OverlayMode.PU: QColor(255, 180, 0, 200),
    OverlayMode.TU: QColor(255, 80, 255, 200),
}

_HEATMAP_MODES = {
    OverlayMode.QP_HEATMAP,
    OverlayMode.DEPTH_HEATMAP,
    OverlayMode.PRED_MODE_MAP,
    OverlayMode.BIT_COST_MAP,
    OverlayMode.MV_MAP,
    OverlayMode.RDOQ_MAP,
}

_SELECTION_PEN = QPen(QColor(255, 0, 0, 255), 2)
_MV_PEN = QPen(QColor(255, 255, 0, 220), 1)

_MV_ARROWS = ["→", "↘", "↓", "↙", "←", "↖", "↑", "↗"]
_MV_ARROW_FONT = QFont("Segoe UI Symbol", 7)
_MV_ZERO_SYMBOL = "·"
_MV_ZERO_FONT = QFont("Segoe UI Symbol", 8)
_MV_SMALL_THRESHOLD = 8.0
_MV_GLYPH_OFFSETS: dict[str, tuple[float, float]] = {}


def _glyph_center_offset(font: QFont, ch: str) -> tuple[float, float]:
    """Return (dx, dy) so drawText(QPointF(cx+dx, cy+dy), ch) centers the glyph at (cx, cy)."""
    if ch not in _MV_GLYPH_OFFSETS:
        fm = QFontMetrics(font)
        br = fm.tightBoundingRect(ch)
        _MV_GLYPH_OFFSETS[ch] = (
            -br.left() - br.width() / 2,
            -br.top() - br.height() / 2,
        )
    return _MV_GLYPH_OFFSETS[ch]


class FrameScene(QGraphicsScene):
    """Custom scene that renders the decoded picture and overlays."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._picture: Picture | None = None
        self._rgb: np.ndarray | None = None
        self._overlay_mode = OverlayMode.NONE
        self._show_motion_vectors = False
        self._selected_rect: QRectF | None = None

    def set_picture(self, picture: Picture, rgb: np.ndarray) -> None:
        self._picture = picture
        self._rgb = rgb
        self.invalidate()

    def set_overlay_mode(self, mode: OverlayMode) -> None:
        self._overlay_mode = mode
        self.invalidate()

    def set_show_motion_vectors(self, show: bool) -> None:
        self._show_motion_vectors = show
        self.invalidate()

    def set_selected_rect(self, rect: QRectF | None) -> None:
        self._selected_rect = rect
        self.invalidate()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        if self._rgb is None:
            painter.fillRect(rect, QColor(30, 30, 30))
            return

        if self._overlay_mode in _HEATMAP_MODES and self._picture is not None:
            self._draw_heatmap_background(painter)
            return

        h, w = self._rgb.shape[:2]
        qimage = QImage(
            self._rgb.data, w, h, w * 3, QImage.Format.Format_RGB888
        )
        painter.drawImage(QRectF(0, 0, w, h), qimage)

    def _draw_heatmap_background(self, painter: QPainter) -> None:
        from rendering.overlays import (
            render_qp_heatmap,
            render_depth_heatmap,
            render_pred_mode_map,
            render_bit_cost_map,
            render_mv_map,
            render_rdoq_map,
        )

        if self._overlay_mode == OverlayMode.QP_HEATMAP:
            heatmap = render_qp_heatmap(self._picture)
        elif self._overlay_mode == OverlayMode.DEPTH_HEATMAP:
            heatmap = render_depth_heatmap(self._picture)
        elif self._overlay_mode == OverlayMode.BIT_COST_MAP:
            heatmap = render_bit_cost_map(self._picture)
        elif self._overlay_mode == OverlayMode.MV_MAP:
            heatmap = render_mv_map(self._picture)
        elif self._overlay_mode == OverlayMode.RDOQ_MAP:
            heatmap = render_rdoq_map(self._picture)
        else:
            heatmap = render_pred_mode_map(self._picture)

        h, w = heatmap.shape[:2]
        qimage = QImage(
            heatmap.data, w, h, w * 3, QImage.Format.Format_RGB888
        )
        painter.drawImage(QRectF(0, 0, w, h), qimage)

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        if self._picture is None:
            return

        if self._overlay_mode == OverlayMode.MOTION_SEARCH:
            self._draw_motion_search_trajectories(painter)
        elif self._overlay_mode not in _HEATMAP_MODES and self._overlay_mode != OverlayMode.NONE:
            self._draw_overlays(painter)

        if self._show_motion_vectors:
            self._draw_motion_vectors(painter)

        if self._selected_rect is not None:
            painter.setPen(_SELECTION_PEN)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._selected_rect)

    def _draw_overlays(self, painter: QPainter) -> None:
        color = _OVERLAY_COLORS.get(self._overlay_mode, QColor(255, 255, 255))
        pen = QPen(color, 1)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        for ctu in self._picture.ctus:
            if self._overlay_mode == OverlayMode.CTU:
                painter.drawRect(ctu.x, ctu.y, ctu.width, ctu.height)
            else:
                for cu in ctu.cus:
                    self._draw_cu(painter, cu)

    def _draw_cu(self, painter: QPainter, cu: CU) -> None:
        if self._overlay_mode == OverlayMode.CU:
            painter.drawRect(cu.x, cu.y, cu.width, cu.height)
        elif self._overlay_mode == OverlayMode.PU:
            for pu in cu.pus:
                painter.drawRect(pu.x, pu.y, pu.width, pu.height)
        elif self._overlay_mode == OverlayMode.TU:
            for tu in cu.tus:
                painter.drawRect(tu.x, tu.y, tu.width, tu.height)

        for child in cu.children:
            self._draw_cu(painter, child)

    def _draw_motion_vectors(self, painter: QPainter) -> None:
        if self._picture is None:
            return
        painter.setPen(_MV_PEN)
        for ctu in self._picture.ctus:
            for cu in ctu.cus:
                self._draw_cu_mvs(painter, cu)

    def _draw_cu_mvs(self, painter: QPainter, cu: CU) -> None:
        for pu in cu.pus:
            if pu.mv_l0 is not None:
                self._draw_mv(
                    painter,
                    pu.x + pu.width / 2,
                    pu.y + pu.height / 2,
                    pu.mv_l0.x_pixels,
                    pu.mv_l0.y_pixels,
                )
            if pu.mv_l1 is not None:
                self._draw_mv(
                    painter,
                    pu.x + pu.width / 2,
                    pu.y + pu.height / 2,
                    pu.mv_l1.x_pixels,
                    pu.mv_l1.y_pixels,
                )
        for child in cu.children:
            self._draw_cu_mvs(painter, child)

    @staticmethod
    def _draw_mv(
        painter: QPainter,
        cx: float, cy: float, dx: float, dy: float
    ) -> None:
        magnitude = np.sqrt(dx * dx + dy * dy)

        if magnitude < _MV_SMALL_THRESHOLD:
            if magnitude < 0.5:
                painter.setFont(_MV_ZERO_FONT)
                ox, oy = _glyph_center_offset(_MV_ZERO_FONT, _MV_ZERO_SYMBOL)
                painter.drawText(QPointF(cx + ox, cy + oy), _MV_ZERO_SYMBOL)
            else:
                angle_deg = np.degrees(np.arctan2(dy, dx))
                idx = int((angle_deg + 360 + 22.5) // 45) % 8
                arrow = _MV_ARROWS[idx]
                painter.setFont(_MV_ARROW_FONT)
                ox, oy = _glyph_center_offset(_MV_ARROW_FONT, arrow)
                painter.drawText(QPointF(cx + ox, cy + oy), arrow)
        else:
            ex = cx + dx
            ey = cy + dy
            painter.drawLine(int(cx), int(cy), int(ex), int(ey))

            angle = np.arctan2(dy, dx)
            arrow_len = 4.0
            a1 = angle + np.pi - 0.4
            a2 = angle + np.pi + 0.4
            poly = QPolygonF()
            poly.append(QPointF(ex + arrow_len * np.cos(a1), ey + arrow_len * np.sin(a1)))
            poly.append(QPointF(ex, ey))
            poly.append(QPointF(ex + arrow_len * np.cos(a2), ey + arrow_len * np.sin(a2)))
            painter.drawPolyline(poly)

    def _draw_motion_search_trajectories(self, painter: QPainter) -> None:
        """Draw each inter CU's motion-search trajectory (encoder trace).

        Integer-search best-so-far points are connected by a polyline from the
        CU center; the final fractional MV is marked with a filled dot.
        """
        from rendering.overlays import collect_motion_trajectories

        trajectories = collect_motion_trajectories(self._picture)

        path_pen = QPen(QColor(0, 255, 255, 220), 1)
        point_pen = QPen(QColor(255, 255, 0, 255), 2)
        final_brush = QBrush(QColor(255, 0, 0, 255))

        for traj in trajectories:
            cx = traj["x"] + traj["width"] / 2
            cy = traj["y"] + traj["height"] / 2

            # Draw the integer search path (stage 0 points, in capture order).
            pts = [p for p in traj["points"] if p["stage"] == 0]
            if len(pts) >= 2:
                painter.setPen(path_pen)
                path = QPolygonF()
                for p in pts:
                    path.append(QPointF(cx + p["x_px"], cy + p["y_px"]))
                painter.drawPolyline(path)

            # Draw all integer points.
            painter.setPen(point_pen)
            for p in pts:
                painter.drawPoint(
                    int(cx + p["x_px"]), int(cy + p["y_px"])
                )

            # Final fractional MV: filled red dot.
            for p in traj["points"]:
                if p["selected"]:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(final_brush)
                    painter.drawEllipse(
                        QPointF(cx + p["x_px"], cy + p["y_px"]), 2.0, 2.0
                    )
                    break


class FrameView(QGraphicsView):
    """Custom QGraphicsView for decoded frame display with overlays.

    Supports zoom (wheel), pan (drag), and block selection (click).
    """

    blockSelected = pyqtSignal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = FrameScene(self)
        self.setScene(self._scene)

        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse
        )
        self.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )

        self._zoom = 1.0
        self._select_level = "AUTO"

    def set_picture(self, picture: Picture, rgb: np.ndarray) -> None:
        self._scene.set_picture(picture, rgb)
        self._zoom_to_fit(picture.width, picture.height)

    def _zoom_to_fit(self, w: int, h: int) -> None:
        """Fit the given scene rect into the viewport, aligned top-left."""
        if w <= 0 or h <= 0:
            return
        vw = max(1, self.viewport().width())
        vh = max(1, self.viewport().height())
        sx = vw / w
        sy = vh / h
        self._zoom = min(sx, sy)
        self.resetTransform()
        self.scale(self._zoom, self._zoom)

    def set_overlay_mode(self, mode: OverlayMode) -> None:
        self._scene.set_overlay_mode(mode)

    def set_show_motion_vectors(self, show: bool) -> None:
        self._scene.set_show_motion_vectors(show)

    def set_select_level(self, level: str) -> None:
        self._select_level = level

    def highlight_block(self, x: int, y: int, w: int, h: int) -> None:
        self._scene.set_selected_rect(QRectF(x, y, w, h))

    def zoom_to_block(self, x: int, y: int, w: int, h: int) -> None:
        """Zoom in on a specific block, keeping it visible."""
        vw = max(1, self.viewport().width())
        vh = max(1, self.viewport().height())
        margin = 20
        sx = (vw - 2 * margin) / w
        sy = (vh - 2 * margin) / h
        self._zoom = min(sx, sy, 50.0)
        self.resetTransform()
        self.scale(self._zoom, self._zoom)
        self.ensureVisible(QRectF(x, y, w, h), margin, margin)

    def ensure_block_visible(self, x: int, y: int, w: int, h: int) -> None:
        """Scroll the view to make a block visible (no zoom change)."""
        self.ensureVisible(QRectF(x, y, w, h), 50, 50)

    def zoom_in(self) -> None:
        self._zoom = min(self._zoom * 1.25, 50.0)
        self.resetTransform()
        self.scale(self._zoom, self._zoom)

    def zoom_out(self) -> None:
        self._zoom = max(self._zoom / 1.25, 0.1)
        self.resetTransform()
        self.scale(self._zoom, self._zoom)

    def zoom_fit(self) -> None:
        if self._scene._picture is not None:
            self._zoom_to_fit(
                self._scene._picture.width, self._scene._picture.height
            )

    def wheelEvent(self, event) -> None:
        factor = 1.15
        if event.angleDelta().y() > 0:
            self._zoom *= factor
        else:
            self._zoom /= factor
        self._zoom = max(0.1, min(self._zoom, 50.0))
        self.resetTransform()
        self.scale(self._zoom, self._zoom)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = self.mapToScene(event.position().toPoint())
            modifiers = event.modifiers()
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                self.blockSelected.emit(int(pos.x()), int(pos.y()))
                self._select_level = "CU"
            elif modifiers & Qt.KeyboardModifier.ControlModifier:
                self.blockSelected.emit(int(pos.x()), int(pos.y()))
                self._select_level = "CTU"
            else:
                self.blockSelected.emit(int(pos.x()), int(pos.y()))
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = self.mapToScene(event.position().toPoint())
            x, y = int(pos.x()), int(pos.y())
            if self._scene._picture is not None:
                block = self._scene._picture.find_block(x, y, level="AUTO")
                if block is not None:
                    bx = getattr(block, "x", x)
                    by = getattr(block, "y", y)
                    bw = getattr(block, "width", 64)
                    bh = getattr(block, "height", 64)
                    self.zoom_to_block(bx, by, bw, bh)
        super().mouseDoubleClickEvent(event)
