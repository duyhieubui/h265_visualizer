"""Tests for intra reference sample derivation from reconstructed pixels."""

from __future__ import annotations

import numpy as np

from rendering.intra_reference import intra_reference_grid


def _index_plane(h: int, w: int) -> np.ndarray:
    """Plane where sample value == row * width + col (makes lookups checkable)."""
    return (np.arange(h)[:, None] * w + np.arange(w)[None, :]).astype(np.uint8)


class TestIntraReferenceGrid:
    def test_grid_shape(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=2, y=2, width=4, height=2)
        assert grid.shape == (3, 5)
        assert available.shape == (3, 5)

    def test_center_block_layout(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=3, y=2, width=4, height=3)
        # Corner: recon[1, 2]
        assert grid[0, 0] == 1 * 8 + 2
        # Top row: recon[1, 3..6]
        assert list(grid[0, 1:]) == [11, 12, 13, 14]
        # Left column: recon[2..4, 2]
        assert list(grid[1:, 0]) == [18, 26, 34]
        # Block interior is not a reference.
        assert np.isnan(grid[1:, 1:]).all()
        assert not available[1:, 1:].any()

    def test_availability_mask(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=3, y=2, width=4, height=3)
        assert available[0, :].all()
        assert available[1:, 0].all()

    def test_top_left_block_unavailable_corner(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=0, y=0, width=4, height=4)
        assert grid.shape == (5, 5)
        # Top row (y - 1 = -1) and left column (x - 1 = -1) are out of bounds.
        assert not available[0, :].any()
        assert np.isnan(grid[0, :]).all()
        assert not available[1:, 0].any()
        assert np.isnan(grid[1:, 0]).all()

    def test_bottom_right_block_unavailable(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=4, y=4, width=4, height=4)
        # Top row fully available (row 3), left column fully available (col 3).
        assert available[0, :].all()
        assert available[1:, 0].all()

    def test_edge_block_partial_top_row(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=6, y=1, width=4, height=2)
        # Top row spans recon[0, 5..9]; cols 8 and 9 are out of bounds.
        assert list(available[0, :]) == [True, True, True, False, False]
        assert list(grid[0, :3]) == [0 * 8 + 5, 6, 7]
        assert list(grid[1:, 0]) == [1 * 8 + 5, 2 * 8 + 5]

    def test_asymmetric_block(self):
        recon = _index_plane(8, 8)
        grid, available = intra_reference_grid(recon, x=2, y=2, width=4, height=2)
        assert grid.shape == (3, 5)
        assert list(grid[0, :]) == [9, 10, 11, 12, 13]
        assert list(grid[1:, 0]) == [17, 25]
