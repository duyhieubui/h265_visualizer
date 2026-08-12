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


def render_bit_cost_map(picture: Picture) -> np.ndarray:
    """Generate a bit-cost heatmap (H, W, 3) uint8 array.

    Uses mode_candidate bits where available (encoder trace).
    Falls back to CBF-based estimate (1 bit per non-zero coeff) otherwise.
    """
    h, w = picture.height, picture.width
    canvas = np.zeros((h, w, 3), dtype=np.uint8)

    max_cost = 1
    for ctu in picture.ctus:
        for cu in ctu.cus:
            cost = _estimate_cu_bits(cu)
            if cost > max_cost:
                max_cost = cost

    for ctu in picture.ctus:
        for cu in ctu.cus:
            _fill_cu_bit_cost(canvas, cu, max_cost)

    return canvas


def _estimate_cu_bits(cu: CU) -> int:
    """Estimate bit cost for a CU."""
    if cu.mode_candidates:
        best = min(cu.mode_candidates, key=lambda c: c.rd_cost)
        return max(1, best.bits)
    cost = 0
    for tu in cu.tus:
        if tu.coeff_y is not None:
            cost += int((tu.coeff_y != 0).sum())
        if tu.coeff_cb is not None:
            cost += int((tu.coeff_cb != 0).sum())
        if tu.coeff_cr is not None:
            cost += int((tu.coeff_cr != 0).sum())
    return max(1, cost)


def _fill_cu_bit_cost(canvas: np.ndarray, cu: CU, max_cost: int) -> None:
    cost = _estimate_cu_bits(cu)
    norm = cost / max_cost
    r = int(255 * norm)
    g = int(255 * (1 - norm) * 0.5)
    canvas[cu.y : cu.y + cu.height, cu.x : cu.x + cu.width] = [r, g, 0]

    for child in cu.children:
        _fill_cu_bit_cost(canvas, child, max_cost)
