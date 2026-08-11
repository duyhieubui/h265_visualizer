"""YUV-to-RGB rendering utilities using NumPy.

Supports YUV 4:2:0 8-bit and 10-bit.  All conversions are vectorized.
"""

from __future__ import annotations

import numpy as np


_BT601_LIMITED_MATRIX = np.array(
    [
        [1.16438, 0.00000, 1.59603],
        [1.16438, -0.39176, -0.81297],
        [1.16438, 2.01723, 0.00000],
    ],
    dtype=np.float32,
)

_BT601_LIMITED_OFFSET = np.array([-16.0, -128.0, -128.0], dtype=np.float32)


def yuv420_to_rgb(
    y: np.ndarray,
    cb: np.ndarray,
    cr: np.ndarray,
    bit_depth: int = 8,
    full_range: bool = False,
) -> np.ndarray:
    """Convert YUV 4:2:0 planes to an RGB uint8 array.

    Parameters
    ----------
    y : (H, W) luma plane
    cb : (H//2, W//2) chroma-blue plane
    cr : (H//2, W//2) chroma-red plane
    bit_depth : 8 or 10
    full_range : True for full-range (0..255), False for limited/studio range

    Returns
    -------
    (H, W, 3) uint8 RGB array
    """
    if bit_depth == 8:
        shift = 0
    elif bit_depth == 10:
        shift = 2
    else:
        shift = max(0, bit_depth - 8)

    y_shifted = (y >> shift).astype(np.float32)
    cb_shifted = (cb >> shift).astype(np.float32)
    cr_shifted = (cr >> shift).astype(np.float32)

    h, w = y_shifted.shape
    cb_up = _upsample_420(cb_shifted, h, w)
    cr_up = _upsample_420(cr_shifted, h, w)

    yuv = np.stack([y_shifted, cb_up, cr_up], axis=-1)

    if full_range:
        yuv = yuv - 128.0
        matrix = np.array(
            [
                [1.00000, 0.00000, 1.40200],
                [1.00000, -0.34414, -0.71414],
                [1.00000, 1.77200, 0.00000],
            ],
            dtype=np.float32,
        )
    else:
        yuv = yuv + _BT601_LIMITED_OFFSET
        matrix = _BT601_LIMITED_MATRIX

    rgb = yuv @ matrix.T
    rgb = np.clip(rgb, 0.0, 255.0)
    return rgb.astype(np.uint8)


def _upsample_420(
    chroma: np.ndarray, target_h: int, target_w: int
) -> np.ndarray:
    """Bilinearly upsample a 4:2:0 chroma plane to luma dimensions."""
    h, w = chroma.shape
    if h == target_h and w == target_w:
        return chroma.copy()

    row_idx = np.linspace(0, h - 1, target_h, dtype=np.float32)
    col_idx = np.linspace(0, w - 1, target_w, dtype=np.float32)

    row0 = np.floor(row_idx).astype(np.int32)
    row1 = np.minimum(row0 + 1, h - 1)
    row_frac = row_idx - row0

    col0 = np.floor(col_idx).astype(np.int32)
    col1 = np.minimum(col0 + 1, w - 1)
    col_frac = col_idx - col0

    top = chroma[row0][:, col0] * (1 - col_frac) + chroma[row0][:, col1] * col_frac
    bot = chroma[row1][:, col0] * (1 - col_frac) + chroma[row1][:, col1] * col_frac

    return top * (1 - row_frac[:, None]) + bot * row_frac[:, None]


def read_yuv_frame(
    data: bytes,
    width: int,
    height: int,
    bit_depth: int = 8,
    frame_index: int = 0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Read a single YUV 4:2:0 frame from raw byte data.

    Returns (Y, Cb, Cr) planes or None if the frame doesn't exist.
    """
    bytes_per_sample = 1 if bit_depth <= 8 else 2
    dtype = np.uint8 if bit_depth <= 8 else np.uint16

    y_size = width * height * bytes_per_sample
    cb_size = (width // 2) * (height // 2) * bytes_per_sample
    cr_size = cb_size
    frame_size = y_size + cb_size + cr_size

    start = frame_index * frame_size
    end = start + frame_size

    if end > len(data):
        return None

    y = np.frombuffer(data[start : start + y_size], dtype=dtype).reshape(height, width)
    cb = np.frombuffer(
        data[start + y_size : start + y_size + cb_size], dtype=dtype
    ).reshape(height // 2, width // 2)
    cr = np.frombuffer(
        data[start + y_size + cb_size : end], dtype=dtype
    ).reshape(height // 2, width // 2)

    return y.copy(), cb.copy(), cr.copy()
