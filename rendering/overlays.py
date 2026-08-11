"""Overlay rendering helpers: heatmaps, coding-depth maps, prediction-mode maps."""

from __future__ import annotations

import numpy as np

from model.ctu import CTU
from model.cu import CU
from model.picture import Picture


def render_qp_heatmap(picture: Picture) -> np.ndarray:
    """Generate a QP heatmap (H, W, 3) uint8 array."""
    h, w = picture.height, picture.width
    canvas = np.zeros((h, w, 3), dtype=np.uint8)

    for ctu in picture.ctus:
        for cu in ctu.cus:
            _fill_cu_qp(canvas, cu)

    return canvas


def _fill_cu_qp(canvas: np.ndarray, cu: CU) -> None:
    qp_min, qp_max = 0, 51
    norm = (cu.qp - qp_min) / max(1, qp_max - qp_min)

    r = int(255 * norm)
    b = int(255 * (1 - norm))
    canvas[cu.y : cu.y + cu.height, cu.x : cu.x + cu.width] = [r, 0, b]

    for child in cu.children:
        _fill_cu_qp(canvas, child)


def render_depth_heatmap(picture: Picture) -> np.ndarray:
    """Generate a CU-depth heatmap (H, W, 3) uint8 array."""
    h, w = picture.height, picture.width
    canvas = np.zeros((h, w, 3), dtype=np.uint8)

    max_depth = 4
    for ctu in picture.ctus:
        for cu in ctu.cus:
            _fill_cu_depth(canvas, cu, max_depth)

    return canvas


def _fill_cu_depth(canvas: np.ndarray, cu: CU, max_depth: int) -> None:
    norm = cu.depth / max(1, max_depth)
    g = int(255 * norm)
    canvas[cu.y : cu.y + cu.height, cu.x : cu.x + cu.width] = [0, g, 255 - g]

    for child in cu.children:
        _fill_cu_depth(canvas, child, max_depth)


def render_pred_mode_map(picture: Picture) -> np.ndarray:
    """Generate a prediction-mode map (H, W, 3) uint8 array."""
    h, w = picture.height, picture.width
    canvas = np.zeros((h, w, 3), dtype=np.uint8)

    mode_colors = {
        "INTRA": [255, 0, 0],
        "INTER": [0, 255, 0],
        "SKIP": [0, 0, 255],
        "MERGE": [0, 255, 255],
    }

    for ctu in picture.ctus:
        for cu in ctu.cus:
            _fill_cu_pred_mode(canvas, cu, mode_colors)

    return canvas


def _fill_cu_pred_mode(
    canvas: np.ndarray, cu: CU, colors: dict[str, list[int]]
) -> None:
    color = colors.get(cu.pred_mode, [128, 128, 128])
    canvas[cu.y : cu.y + cu.height, cu.x : cu.x + cu.width] = color

    for child in cu.children:
        _fill_cu_pred_mode(canvas, child, colors)
