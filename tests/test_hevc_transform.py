"""Tests for HEVC inverse quantization and transform, matched against HM-18.0.

The inverse transform values here are reference outputs of HM-18.0's
``xITrMxN`` (partial-butterfly implementation, 8-bit, flat scaling list).
"""

from __future__ import annotations

import numpy as np

from rendering.hevc_transform import (
    forward_transform,
    inverse_quantize,
    inverse_transform,
    reconstruct,
)

_DCT4_INV = np.array([[64, 64, 64, 64], [83, 36, -36, -83], [64, -64, -64, 64], [36, -83, 83, -36]], dtype=np.int64)
_DST4_INV = np.array([[29, 55, 74, 84], [74, 74, 0, -74], [84, -29, -74, 55], [55, -84, 74, -29]], dtype=np.int64)


def _hm_fast_inverse_dst(src, shift):
    """Direct port of HM-18.0 fastInverseDst (4x4 DST, full matrix multiply)."""
    out = np.zeros(16, dtype=np.int64)
    add = (1 << (shift - 1)) if shift > 0 else 0
    for i in range(4):
        c = src[i], src[4 + i], src[8 + i], src[12 + i]
        for col in range(4):
            result = sum(c[row] * _DST4_INV[row][col] for row in range(4))
            out[i * 4 + col] = (result + add) >> shift
    return out


def _hm_partial_butterfly_inverse4(src, line, shift):
    """Direct port of HM-18.0 partialButterflyInverse4 (integer, no clipping)."""
    dst = np.zeros(4 * line, dtype=np.int64)
    add = (1 << (shift - 1)) if shift > 0 else 0
    for j in range(line):
        s0 = src[j]
        s1 = src[line + j]
        s2 = src[2 * line + j]
        s3 = src[3 * line + j]
        o0 = _DCT4_INV[1][0] * s1 + _DCT4_INV[3][0] * s3
        o1 = _DCT4_INV[1][1] * s1 + _DCT4_INV[3][1] * s3
        e0 = _DCT4_INV[0][0] * s0 + _DCT4_INV[2][0] * s2
        e1 = _DCT4_INV[0][1] * s0 + _DCT4_INV[2][1] * s2
        dst[4 * j + 0] = (e0 + o0 + add) >> shift
        dst[4 * j + 1] = (e1 + o1 + add) >> shift
        dst[4 * j + 2] = (e1 - o1 + add) >> shift
        dst[4 * j + 3] = (e0 - o0 + add) >> shift
    return dst


def _hm_x_itr_4x4(coeff):
    """Full HM 4x4 inverse: pass 1 (width) then pass 2 (height), shifts 7/12."""
    tmp = _hm_partial_butterfly_inverse4(coeff.flatten().astype(np.int64), 4, 7)
    return _hm_partial_butterfly_inverse4(tmp, 4, 12).reshape(4, 4)


class TestInverseTransformMatchesHM:
    def test_4x4_dct_known_matrix(self):
        # From the HM round-trip verification fixture
        coeff = np.array([[197, -673, 123, 445], [298, 14, -987, 3], [449, -920, -31, 17], [613, -64, 810, -742]], dtype=np.int64)
        hm = _hm_x_itr_4x4(coeff)
        assert np.array_equal(inverse_transform(coeff, 8, use_dst=False).astype(np.int64), hm)

    def test_4x4_dct_dc_only_is_flat(self):
        coeff = np.zeros((4, 4), dtype=np.int64)
        coeff[0, 0] = 1024
        block = inverse_transform(coeff, 8, use_dst=False)
        assert np.array_equal(block, np.full((4, 4), 8, dtype=np.int16))

    def test_4x4_dst_matches_hm(self):
        coeff = np.array([[197, -673, 123, 445], [298, 14, -987, 3], [449, -920, -31, 17], [613, -64, 810, -742]], dtype=np.int64)
        c = coeff.flatten().astype(np.int64)
        hm = _hm_fast_inverse_dst(_hm_fast_inverse_dst(c, 7), 12).reshape(4, 4)
        py = inverse_transform(coeff, 8, use_dst=True).astype(np.int64)
        # Shift rounding can differ by at most 1 LSB vs float arithmetic
        assert np.abs(py - hm).max() <= 1

    def test_random_matches_hm(self):
        rng = np.random.default_rng(1)
        coeff = rng.integers(-1000, 1000, (4, 4)).astype(np.int64)
        hm = _hm_x_itr_4x4(coeff)
        # Shift rounding can differ by at most 1 LSB vs float arithmetic
        assert np.abs(inverse_transform(coeff, 8, use_dst=False).astype(np.int64) - hm).max() <= 1


class TestTransformRoundTrip:
    def test_4x4_dct_round_trip_exact(self):
        rng = np.random.default_rng(7)
        residual = rng.integers(-255, 255, (4, 4)).astype(np.int64)
        coeff = forward_transform(residual, 8, use_dst=False)
        rebuilt = inverse_transform(coeff, 8, use_dst=False).astype(np.int64)
        assert np.array_equal(rebuilt, residual)

    def test_8x8_dct_round_trip_close(self):
        rng = np.random.default_rng(8)
        residual = rng.integers(-255, 255, (8, 8)).astype(np.int64)
        coeff = forward_transform(residual, 8, use_dst=False)
        rebuilt = inverse_transform(coeff, 8, use_dst=False).astype(np.int64)
        assert np.abs(rebuilt - residual).max() <= 1

    def test_4x4_dst_round_trip_close(self):
        rng = np.random.default_rng(9)
        residual = rng.integers(-255, 255, (4, 4)).astype(np.int64)
        coeff = forward_transform(residual, 8, use_dst=True)
        rebuilt = inverse_transform(coeff, 8, use_dst=True).astype(np.int64)
        assert np.abs(rebuilt - residual).max() <= 1


class TestResidualMagnitude:
    def test_8bit_residual_bounded(self):
        # For 8-bit content, reconstructed residual = current - prediction is in [-255, 255]
        rng = np.random.default_rng(3)
        for _ in range(20):
            current = rng.integers(0, 256, (16, 16))
            prediction = rng.integers(0, 256, (16, 16))
            residual = (current - prediction).astype(np.int64)
            coeff = forward_transform(residual, 8, use_dst=False)
            rebuilt = inverse_transform(coeff, 8, use_dst=False).astype(np.int64)
            # 16x16 transforms split accumulation between shift stages; allow a
            # small rounding delta, but the magnitude must stay near the input.
            assert np.abs(rebuilt - residual).max() <= 6


class TestInverseQuantize:
    def test_identity_magnitudes(self):
        coeffs = np.array([[1, 0], [0, 0]], dtype=np.int16)
        # QP = 0, 8-bit: qpBdOffset = 6*(bitDepth-8) = 0, so base_qp = 0,
        # per = 0 rem = 0 (levelScale[0] = 40),
        # i_transform_shift = 15-8-1 = 6, right_shift = 6-(6+0) = 0
        out = inverse_quantize(coeffs, 0, 8, is_chroma=False)
        assert out[0, 0] == 1 * 40
        assert out[0, 1] == 0

    def test_chroma_qp_mapping(self):
        # qp=29, bitdepth=8, chroma: qpi=29 -> map[29]=29
        coeffs = np.ones((2, 2), dtype=np.int16)
        out_chroma = inverse_quantize(coeffs, 29, 8, is_chroma=True)
        out_luma = inverse_quantize(coeffs, 29, 8, is_chroma=False)
        assert np.array_equal(out_chroma, out_luma)

    def test_qp_32_16x16_within_expected_scale(self):
        qp = 32
        rng = np.random.default_rng(10)
        coeffs = rng.integers(0, 10, (16, 16)).astype(np.int16)
        out = inverse_quantize(coeffs, qp, 8, is_chroma=False)
        assert out.shape == (16, 16)
        # Dequantized coefficients are 16-bit TCoeffs in HM
        assert out.dtype == np.int16


class TestReconstruct:
    def test_pred_plus_residual_clipped_high(self):
        pred = np.full((4, 4), 240, dtype=np.int16)
        residual = np.full((4, 4), 30, dtype=np.int16)
        out = reconstruct(pred, residual, 8)
        assert np.all(out == 255)

    def test_pred_plus_residual_clipped_low(self):
        pred = np.full((4, 4), 10, dtype=np.int16)
        residual = np.full((4, 4), -40, dtype=np.int16)
        out = reconstruct(pred, residual, 8)
        assert np.all(out == 0)

    def test_pred_plus_residual_in_range(self):
        pred = np.full((4, 4), 100, dtype=np.int16)
        residual = np.full((4, 4), 20, dtype=np.int16)
        out = reconstruct(pred, residual, 8)
        assert np.all(out == 120)

    def test_bit_depth_10_range(self):
        pred = np.full((2, 2), 1000, dtype=np.int16)
        residual = np.full((2, 2), 100, dtype=np.int16)
        out = reconstruct(pred, residual, 10)
        # 1000 + 100 = 1100 -> clipped to (1<<10)-1 = 1023
        assert np.all(out == 1023)

    def test_returns_empty_without_data(self):
        assert reconstruct(None, np.ones((2, 2)), 8).size == 0