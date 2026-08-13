"""Generate dummy picture/CTU/CU/PU/TU hierarchies for testing selection logic.

Creates a realistic coding-tree structure without requiring a real bitstream.
"""

from __future__ import annotations

import numpy as np

from model.ctu import CTU
from model.cu import CU
from model.data_source import DataSource
from model.motion_vector import MotionVector
from model.picture import Picture
from model.pu import PU
from model.tu import TU


def generate_dummy_picture(
    width: int = 128,
    height: int = 128,
    ctu_size: int = 64,
    poc: int = 0,
    slice_type: str = "I",
) -> Picture:
    """Create a dummy picture with a realistic coding-tree partition.

    Each CTU is split into a quad-tree of CUs, each CU has one PU and one TU.
    Some CUs are inter-predicted with motion vectors (for B/P slices).
    """
    ctus: list[CTU] = []
    ctu_addr = 0

    for cy in range(0, height, ctu_size):
        for cx in range(0, width, ctu_size):
            cu = _build_cu_tree(cx, cy, ctu_size, depth=0, is_intra=(slice_type == "I"))
            ctus.append(
                CTU(
                    address=ctu_addr,
                    x=cx, y=cy, width=ctu_size, height=ctu_size,
                    cus=[cu],
                )
            )
            ctu_addr += 1

    y_plane = _make_gradient(width, height)
    cb_plane = _make_gradient(width // 2, height // 2)
    cr_plane = _make_gradient(width // 2, height // 2)

    return Picture(
        poc=poc,
        temporal_id=0,
        slice_type=slice_type,
        width=width,
        height=height,
        bit_depth=8,
        reconstructed_y=y_plane,
        reconstructed_cb=cb_plane,
        reconstructed_cr=cr_plane,
        ctus=ctus,
        nal_type="IDR_W_RADL" if poc == 0 else "TRAIL_R",
        slice_index=0,
        source=DataSource.BITSTREAM,
    )


def _build_cu_tree(
    x: int, y: int, size: int, depth: int, is_intra: bool
) -> CU:
    """Recursively build a CU quad-tree with varying depths."""
    half = size // 2

    if depth >= 2 or size <= 8:
        return _make_leaf_cu(x, y, size, depth, is_intra)

    children = [
        _build_cu_tree(x, y, half, depth + 1, is_intra),
        _build_cu_tree(x + half, y, half, depth + 1, is_intra),
        _build_cu_tree(x, y + half, half, depth + 1, is_intra),
        _build_cu_tree(x + half, y + half, half, depth + 1, is_intra),
    ]

    cu = CU(
        x=x, y=y, width=size, height=size,
        depth=depth, qp=26 + depth,
        pred_mode="INTRA" if is_intra else "INTER",
        children=children,
    )
    return cu


def _make_leaf_cu(
    x: int, y: int, size: int, depth: int, is_intra: bool
) -> CU:
    if is_intra:
        pu = PU(
            x=x, y=y, width=size, height=size,
            pred_mode="INTRA",
            intra_luma_mode=26,
            intra_chroma_mode=68,
        )
    else:
        pu = PU(
            x=x, y=y, width=size, height=size,
            pred_mode="INTER",
            inter_dir=1,
            ref_idx_l0=0,
            mv_l0=MotionVector(x_qpel=-8, y_qpel=4),
        )

    tu = TU(
        x=x, y=y, width=size, height=size,
        cbf_y=1, cbf_cb=0, cbf_cr=0,
        coeff_y=np.zeros((size, size), dtype=np.int32),
        prediction_y=_make_prediction(x, y, size),
    )

    return CU(
        x=x, y=y, width=size, height=size,
        depth=depth, qp=26 + depth,
        skip_flag=False, merge_flag=False,
        pred_mode="INTRA" if is_intra else "INTER",
        pus=[pu],
        tus=[tu],
    )


def _make_prediction(x: int, y: int, size: int) -> np.ndarray:
    """Create a spatially-varying prediction block for dummy TUs."""
    row = np.linspace(16, 235, size, dtype=np.int16)[None, :]
    col = np.linspace(0, 1, size, dtype=np.float32)[:, None]
    base = row.astype(np.float32)
    block = base * (0.5 + 0.5 * col)
    return (block + ((x + y) % 20)).astype(np.int16)


def _make_gradient(width: int, height: int) -> np.ndarray:
    """Create a simple gradient pattern for dummy YUV planes."""
    row = np.linspace(16, 235, width, dtype=np.uint8)
    col = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    base = row[None, :].astype(np.float32)
    return (base * (0.5 + 0.5 * col)).astype(np.uint8)
