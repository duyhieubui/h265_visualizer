"""Tests for the Picture block hit-testing model."""

from __future__ import annotations

import numpy as np

from model.ctu import CTU
from model.cu import CU
from model.picture import Picture


def _make_dummy_picture(width: int = 128, height: int = 128, ctu_size: int = 64) -> Picture:
    """Create a dummy picture with a 2x2 CTU grid, each CTU having a simple CU tree."""
    ctus: list[CTU] = []
    ctu_addr = 0
    for cy in range(0, height, ctu_size):
        for cx in range(0, width, ctu_size):
            cu = CU(
                x=cx, y=cy, width=ctu_size, height=ctu_size,
                depth=0, qp=26, pred_mode="INTER",
            )
            half = ctu_size // 2
            cu.children = [
                CU(
                    x=cx, y=cy, width=half, height=half,
                    depth=1, qp=27, pred_mode="INTRA",
                ),
                CU(
                    x=cx + half, y=cy, width=half, height=half,
                    depth=1, qp=28, pred_mode="INTER",
                ),
                CU(
                    x=cx, y=cy + half, width=half, height=half,
                    depth=1, qp=29, pred_mode="INTER",
                ),
                CU(
                    x=cx + half, y=cy + half, width=half, height=half,
                    depth=1, qp=30, pred_mode="INTRA",
                ),
            ]
            ctus.append(
                CTU(
                    address=ctu_addr,
                    x=cx, y=cy, width=ctu_size, height=ctu_size,
                    cus=[cu],
                )
            )
            ctu_addr += 1

    return Picture(
        poc=0, temporal_id=0, slice_type="I",
        width=width, height=height, bit_depth=8,
        ctus=ctus,
    )


class TestBlockSelection:
    def test_find_ctu(self):
        pic = _make_dummy_picture()
        block = pic.find_block(0, 0, level="CTU")
        assert block is not None
        assert isinstance(block, CTU)
        assert block.address == 0

    def test_find_ctu_in_second_quadrant(self):
        pic = _make_dummy_picture()
        block = pic.find_block(96, 96, level="CTU")
        assert block is not None
        assert isinstance(block, CTU)
        assert block.address == 3

    def test_find_cu_auto_returns_deepest(self):
        pic = _make_dummy_picture()
        block = pic.find_block(10, 10, level="AUTO")
        assert block is not None
        assert isinstance(block, CU)
        assert block.depth == 1
        assert block.x == 0
        assert block.y == 0

    def test_find_cu_in_child(self):
        pic = _make_dummy_picture()
        block = pic.find_block(40, 40, level="CU")
        assert block is not None
        assert isinstance(block, CU)
        assert block.depth == 1
        assert block.x == 32
        assert block.y == 32

    def test_point_outside_picture(self):
        pic = _make_dummy_picture()
        assert pic.find_block(200, 200, level="CTU") is None

    def test_point_on_boundary(self):
        pic = _make_dummy_picture()
        block = pic.find_block(64, 64, level="CTU")
        assert block is not None
        assert block.address == 3

    def test_find_cu_at_origin(self):
        pic = _make_dummy_picture()
        block = pic.find_block(0, 0, level="CU")
        assert block is not None
        assert isinstance(block, CU)
        assert block.x == 0
        assert block.y == 0
        assert block.depth == 1
