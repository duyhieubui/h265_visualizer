"""Tests for motion vector rendering and collection."""

from __future__ import annotations

import numpy as np

from backend.dummy_hierarchy import generate_dummy_picture
from model.motion_vector import MotionVector
from model.pu import PU
from model.cu import CU
from model.ctu import CTU
from model.picture import Picture
from rendering.motion_vectors import collect_motion_vectors, render_mv_overlay


class TestCollectMotionVectors:
    def test_dummy_picture_has_mvs(self):
        pic = generate_dummy_picture(128, 128, ctu_size=64, poc=0, slice_type="B")
        mvs = collect_motion_vectors(pic)
        assert len(mvs) > 0

    def test_intra_picture_has_no_mvs(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, poc=0, slice_type="I")
        mvs = collect_motion_vectors(pic)
        assert len(mvs) == 0

    def test_mv_data_structure(self):
        pic = generate_dummy_picture(128, 128, ctu_size=64, poc=0, slice_type="B")
        mvs = collect_motion_vectors(pic)
        for mv_info in mvs:
            assert "x" in mv_info
            assert "y" in mv_info
            assert "width" in mv_info
            assert "height" in mv_info
            assert "mv_l0" in mv_info
            assert "mv_l1" in mv_info

    def test_mv_values(self):
        pic = generate_dummy_picture(128, 128, ctu_size=64, poc=0, slice_type="B")
        mvs = collect_motion_vectors(pic)
        has_l0 = any(mv_info["mv_l0"] is not None for mv_info in mvs)
        assert has_l0


class TestRenderMvOverlay:
    def test_overlay_preserves_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, poc=0, slice_type="B")
        rgb = np.zeros((64, 64, 3), dtype=np.uint8)
        overlay = render_mv_overlay(pic, rgb)
        assert overlay.shape == rgb.shape

    def test_overlay_modifies_pixels(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, poc=0, slice_type="B")
        rgb = np.zeros((64, 64, 3), dtype=np.uint8)
        overlay = render_mv_overlay(pic, rgb)
        assert np.any(overlay != rgb)

    def test_overlay_intra_no_change(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, poc=0, slice_type="I")
        rgb = np.zeros((64, 64, 3), dtype=np.uint8)
        overlay = render_mv_overlay(pic, rgb)
        assert np.array_equal(overlay, rgb)
