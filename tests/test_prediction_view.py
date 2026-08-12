"""Tests for prediction view intra mode naming and overlay rendering."""

from __future__ import annotations

import numpy as np

from backend.dummy_hierarchy import generate_dummy_picture
from gui.prediction_view import PredictionPanel, intra_mode_name
from model.cu import CU
from model.data_source import DataSource
from model.pu import PU
from model.tu import TU
from rendering.overlays import render_depth_heatmap, render_pred_mode_map, render_qp_heatmap


class TestIntraModeName:
    def test_planar(self):
        assert intra_mode_name(0) == "Planar"

    def test_dc(self):
        assert intra_mode_name(1) == "DC"

    def test_vertical(self):
        assert intra_mode_name(26) == "Vertical"

    def test_horizontal(self):
        assert intra_mode_name(34) == "Horizontal"

    def test_dm_mode(self):
        assert intra_mode_name(68) == "DM (derived from luma)"

    def test_none(self):
        assert intra_mode_name(None) == "N/A"

    def test_angular(self):
        assert "Angular" in intra_mode_name(10)


class TestHeatmaps:
    def test_qp_heatmap_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, slice_type="I")
        heatmap = render_qp_heatmap(pic)
        assert heatmap.shape == (64, 64, 3)
        assert heatmap.dtype == np.uint8

    def test_depth_heatmap_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, slice_type="I")
        heatmap = render_depth_heatmap(pic)
        assert heatmap.shape == (64, 64, 3)

    def test_pred_mode_map_shape(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, slice_type="I")
        heatmap = render_pred_mode_map(pic)
        assert heatmap.shape == (64, 64, 3)

    def test_pred_mode_map_inter(self):
        pic = generate_dummy_picture(128, 128, ctu_size=64, slice_type="B")
        heatmap = render_pred_mode_map(pic)
        assert heatmap.shape == (128, 128, 3)
