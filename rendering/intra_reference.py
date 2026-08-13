"""Derive intra prediction reference samples from reconstructed pixels.

HEVC intra prediction predicts each block from the reconstructed samples of
the top row and left column of neighboring blocks, plus the top-left corner.
Those samples come from the (pre-deblocking) reconstructed picture, which the
decoder trace captures exactly before the loop filter runs.

This module extracts them around an arbitrary block and exposes them as a
(height + 1) x (width + 1) grid:

    row 0    : top reference row, corner first (width + 1 samples)
    column 0 : left reference column, corner first (height + 1 samples)
    interior : the block itself, not part of the reference (NaN)

Positions outside the picture have no reference sample and are reported as
unavailable (NaN / available == False). This mirrors the project rule of
marking unavailable data explicitly instead of inventing values.
"""

from __future__ import annotations

import numpy as np


def intra_reference_grid(
    recon_y: np.ndarray,
    x: int,
    y: int,
    width: int,
    height: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Build the intra reference grid around block (x, y) sized width x height.

    Parameters
    ----------
    recon_y : (H, W) reconstructed luma plane (pre-deblocking).
    x, y    : top-left position of the block, in luma samples.
    width, height : block size, in luma samples.

    Returns
    -------
    grid : (height + 1, width + 1) float64 array. Reference positions hold
           the sample value; the block interior and out-of-bounds positions
           are NaN.
    available : (height + 1, width + 1) bool array. True only for reference
                positions that lie inside the picture.
    """
    pic_h, pic_w = recon_y.shape[:2]
    grid = np.full((height + 1, width + 1), np.nan, dtype=np.float64)
    available = np.zeros((height + 1, width + 1), dtype=bool)

    # Top reference row: recon[y - 1, x - 1 .. x + width - 1].
    top_y = y - 1
    if 0 <= top_y < pic_h:
        top_cols = np.arange(x - 1, x + width)
        in_bounds = (top_cols >= 0) & (top_cols < pic_w)
        grid[0, :] = np.where(
            in_bounds,
            recon_y[top_y, np.clip(top_cols, 0, pic_w - 1)],
            np.nan,
        )
        available[0, :] = in_bounds

    # Left reference column: recon[y .. y + height - 1, x - 1].
    left_x = x - 1
    if 0 <= left_x < pic_w:
        left_rows = np.arange(y, y + height)
        in_bounds = (left_rows >= 0) & (left_rows < pic_h)
        grid[1:, 0] = np.where(
            in_bounds,
            recon_y[np.clip(left_rows, 0, pic_h - 1), left_x],
            np.nan,
        )
        available[1:, 0] = in_bounds

    return grid, available
