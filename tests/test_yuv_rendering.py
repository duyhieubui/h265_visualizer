"""Tests for YUV rendering and motion-vector utilities."""

from __future__ import annotations

import numpy as np

from model.motion_vector import MotionVector
from rendering.yuv_renderer import (
    read_yuv_frame,
    yuv420_to_rgb,
)


class TestMotionVector:
    def test_qpel_to_pixels(self):
        mv = MotionVector(x_qpel=-21, y_qpel=4)
        assert mv.x_pixels == -5.25
        assert mv.y_pixels == 1.0

    def test_zero_mv(self):
        mv = MotionVector(x_qpel=0, y_qpel=0)
        assert mv.x_pixels == 0.0
        assert mv.y_pixels == 0.0

    def test_repr(self):
        mv = MotionVector(x_qpel=8, y_qpel=-3)
        r = repr(mv)
        assert "8" in r
        assert "-3" in r


class TestYuvRendering:
    def test_rgb_output_shape(self):
        y = np.zeros((64, 64), dtype=np.uint8)
        cb = np.zeros((32, 32), dtype=np.uint8)
        cr = np.zeros((32, 32), dtype=np.uint8)
        rgb = yuv420_to_rgb(y, cb, cr, bit_depth=8)
        assert rgb.shape == (64, 64, 3)
        assert rgb.dtype == np.uint8

    def test_black_frame(self):
        y = np.full((64, 64), 16, dtype=np.uint8)
        cb = np.full((32, 32), 128, dtype=np.uint8)
        cr = np.full((32, 32), 128, dtype=np.uint8)
        rgb = yuv420_to_rgb(y, cb, cr, bit_depth=8)
        assert np.all(rgb <= 5)

    def test_white_frame(self):
        y = np.full((64, 64), 235, dtype=np.uint8)
        cb = np.full((32, 32), 128, dtype=np.uint8)
        cr = np.full((32, 32), 128, dtype=np.uint8)
        rgb = yuv420_to_rgb(y, cb, cr, bit_depth=8)
        assert np.all(rgb >= 240)

    def test_10bit(self):
        y = np.full((64, 64), 1024, dtype=np.uint16)
        cb = np.full((32, 32), 512, dtype=np.uint16)
        cr = np.full((32, 32), 512, dtype=np.uint16)
        rgb = yuv420_to_rgb(y, cb, cr, bit_depth=10)
        assert rgb.shape == (64, 64, 3)

    def test_read_yuv_frame(self):
        w, h = 8, 8
        y = np.full((h, w), 100, dtype=np.uint8)
        cb = np.full((h // 2, w // 2), 128, dtype=np.uint8)
        cr = np.full((h // 2, w // 2), 128, dtype=np.uint8)
        data = y.tobytes() + cb.tobytes() + cr.tobytes()

        result = read_yuv_frame(data, w, h, bit_depth=8, frame_index=0)
        assert result is not None
        y2, cb2, cr2 = result
        assert np.array_equal(y2, y)
        assert np.array_equal(cb2, cb)
        assert np.array_equal(cr2, cr)

    def test_read_yuv_frame_out_of_range(self):
        result = read_yuv_frame(b"\x00" * 10, 8, 8, bit_depth=8, frame_index=0)
        assert result is None
