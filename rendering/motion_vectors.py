"""Motion vector rendering utilities.

Draws motion-vector arrows over a picture for all inter PUs.
Used by the frame viewer overlay system.
"""

from __future__ import annotations

import numpy as np

from model.ctu import CTU
from model.cu import CU
from model.picture import Picture
from model.pu import PU


def collect_motion_vectors(picture: Picture) -> list[dict]:
    """Collect all motion vectors from a picture's coding tree.

    Returns a list of dicts: {x, y, width, height, mv_l0, mv_l1, ref_l0, ref_l1}
    """
    results: list[dict] = []
    for ctu in picture.ctus:
        for cu in ctu.cus:
            _collect_cu_mvs(cu, results)
    return results


def _collect_cu_mvs(cu: CU, results: list[dict]) -> None:
    for pu in cu.pus:
        if pu.pred_mode in ("INTER", "SKIP", "MERGE"):
            results.append({
                "x": pu.x,
                "y": pu.y,
                "width": pu.width,
                "height": pu.height,
                "mv_l0": pu.mv_l0,
                "mv_l1": pu.mv_l1,
                "ref_l0": pu.ref_idx_l0,
                "ref_l1": pu.ref_idx_l1,
            })
    for child in cu.children:
        _collect_cu_mvs(child, results)


def render_mv_overlay(
    picture: Picture,
    rgb: np.ndarray,
    scale: float = 1.0,
) -> np.ndarray:
    """Draw motion vector arrows on an RGB image.

    Returns a new RGB array with arrows drawn.
    """
    overlay = rgb.copy()
    mvs = collect_motion_vectors(picture)

    for mv_info in mvs:
        cx = int((mv_info["x"] + mv_info["width"] / 2) * scale)
        cy = int((mv_info["y"] + mv_info["height"] / 2) * scale)

        if mv_info["mv_l0"] is not None:
            ex = int(cx + mv_info["mv_l0"].x_pixels * scale)
            ey = int(cy + mv_info["mv_l0"].y_pixels * scale)
            _draw_arrow(overlay, cx, cy, ex, ey, color=[255, 255, 0])

        if mv_info["mv_l1"] is not None:
            ex = int(cx + mv_info["mv_l1"].x_pixels * scale)
            ey = int(cy + mv_info["mv_l1"].y_pixels * scale)
            _draw_arrow(overlay, cx, cy, ex, ey, color=[0, 255, 255])

    return overlay


def _draw_arrow(
    img: np.ndarray,
    x1: int, y1: int, x2: int, y2: int,
    color: list[int],
) -> None:
    """Draw a line with arrowhead on an RGB numpy array (in-place)."""
    h, w = img.shape[:2]

    steps = max(abs(x2 - x1), abs(y2 - y1), 1)
    for i in range(steps + 1):
        t = i / steps
        px = int(x1 + t * (x2 - x1))
        py = int(y1 + t * (y2 - y1))
        if 0 <= px < w and 0 <= py < h:
            img[py, px] = color

    angle = np.arctan2(y2 - y1, x2 - x1)
    arrow_len = max(3, int(steps * 0.15))
    for a in [angle + np.pi - 0.4, angle + np.pi + 0.4]:
        px = int(x2 + arrow_len * np.cos(a))
        py = int(y2 + arrow_len * np.sin(a))
        s = max(abs(px - x2), abs(py - y2), 1)
        for i in range(s + 1):
            t = i / s
            ix = int(x2 + t * (px - x2))
            iy = int(y2 + t * (py - y2))
            if 0 <= ix < w and 0 <= iy < h:
                img[iy, ix] = color
