"""Tests for encoder-overlay rendering (RDOQ heatmap, motion-search trajectories)."""

from __future__ import annotations

import numpy as np
import pytest

from backend.hm_trace import MotionCandidate, RdoqData
from model.cu import CU
from model.motion_vector import MotionVector
from model.picture import Picture
from rendering.overlays import (
    collect_motion_trajectories,
    render_rdoq_map,
)


def _cu_with_rdoq(x: int = 0, y: int = 0, width: int = 32, height: int = 32) -> CU:
    cu = CU(x=x, y=y, width=width, height=height, depth=0, pred_mode="INTRA")
    cu.rdoq_data.append(
        RdoqData(x=x, y=y, width=width, height=height, component=0,
                 rdoq_applied=True, nnz=5, abs_sum=1234)
    )
    cu.rdoq_data.append(
        RdoqData(x=x, y=y, width=width, height=height, component=1,
                 rdoq_applied=True, nnz=0, abs_sum=0)
    )
    return cu


def _picture_with_cus(cus: list[CU]) -> Picture:
    pic = Picture(poc=0, temporal_id=0, slice_type="I",
                  width=64, height=64, bit_depth=8)
    from model.ctu import CTU
    pic.ctus = [CTU(address=0, x=0, y=0, width=64, height=64, cus=cus)]
    return pic


class TestRenderRdoqMap:
    def test_rdoq_applied_with_coeffs_is_red(self):
        pic = _picture_with_cus([_cu_with_rdoq()])
        hm = render_rdoq_map(pic)
        assert hm.shape == (64, 64, 3)
        assert tuple(hm[0, 0]) == (255, 0, 0)

    def test_rdoq_zeroed_block_is_yellow(self):
        cu = CU(x=0, y=0, width=32, height=32, depth=0, pred_mode="INTRA")
        cu.rdoq_data.append(
            RdoqData(x=0, y=0, width=32, height=32, component=0,
                     rdoq_applied=True, nnz=0, abs_sum=0)
        )
        pic = _picture_with_cus([cu])
        hm = render_rdoq_map(pic)
        assert tuple(hm[0, 0]) == (255, 255, 0)

    def test_no_rdoq_is_black(self):
        cu = CU(x=0, y=0, width=32, height=32, depth=0, pred_mode="INTER")
        pic = _picture_with_cus([cu])
        hm = render_rdoq_map(pic)
        assert tuple(hm[0, 0]) == (0, 0, 0)

    def test_children_paint_when_leaf_has_no_rdoq(self):
        parent = CU(x=0, y=0, width=32, height=32, depth=0, pred_mode="INTER")
        child = _cu_with_rdoq(x=0, y=0, width=16, height=16)
        parent.children.append(child)
        pic = _picture_with_cus([parent])
        hm = render_rdoq_map(pic)
        assert tuple(hm[0, 0]) == (255, 0, 0)


def _cu_with_motion() -> CU:
    cu = CU(x=16, y=0, width=32, height=32, depth=0, pred_mode="INTER")
    cu.motion_candidates = [
        MotionCandidate(ref_list=0, ref_idx=0,
                        mv=MotionVector(x_qpel=0, y_qpel=0), cost=100, stage=0),
        MotionCandidate(ref_list=0, ref_idx=0,
                        mv=MotionVector(x_qpel=8, y_qpel=8), cost=60, stage=0),
        MotionCandidate(ref_list=0, ref_idx=0,
                        mv=MotionVector(x_qpel=10, y_qpel=9), cost=40,
                        stage=1, selected_flag=True),
    ]
    return cu


class TestCollectMotionTrajectories:
    def test_collects_l0_trajectory(self):
        pic = _picture_with_cus([_cu_with_motion()])
        trajs = collect_motion_trajectories(pic)
        assert len(trajs) == 1
        t = trajs[0]
        assert t["x"] == 16
        assert t["width"] == 32
        assert len(t["points"]) == 3
        # MVs are in pixel units
        assert t["points"][0]["x_px"] == 0.0
        assert t["points"][1]["x_px"] == 2.0
        # final point is selected
        assert t["points"][2]["selected"] is True
        assert t["points"][2]["stage"] == 1

    def test_empty_when_no_motion(self):
        pic = _picture_with_cus([CU(x=0, y=0, width=32, height=32,
                                    pred_mode="INTRA")])
        assert collect_motion_trajectories(pic) == []

    def test_ignores_l1_only(self):
        cu = _cu_with_motion()
        cu.motion_candidates = [
            MotionCandidate(ref_list=1, ref_idx=0,
                            mv=MotionVector(x_qpel=4, y_qpel=4), cost=10, stage=1,
                            selected_flag=True),
        ]
        pic = _picture_with_cus([cu])
        assert collect_motion_trajectories(pic) == []
