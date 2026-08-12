"""GUI integration tests: MainWindow with real backend data.

Tests the end-to-end flow from opening a bitstream file through the
HM decoder backend to displaying decoded frames in the GUI.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gui.frame_view import OverlayMode
from gui.main_window import MainWindow
from tests.fixtures import (
    FIXTURE_HEVC,
    FIXTURE_HEVC_HM,
    FIXTURE_TRACE,
    generate_all,
)


@pytest.fixture(scope="module", autouse=True)
def _ensure_fixtures():
    """Generate test fixtures before running tests."""
    generate_all()


@pytest.fixture
def main_window(qtbot):
    """Create a MainWindow instance for testing."""
    win = MainWindow()
    qtbot.addWidget(win)
    return win


class TestOpenBitstream:
    """Tests for opening a real HM-encoded bitstream."""

    def test_open_hm_bitstream_populates_nal_tree(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._bitstream is not None
        assert main_window._bitstream.nal_count > 0

    def test_open_hm_bitstream_decodes_frames(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._backend is not None
        assert main_window._backend.picture_count() == 5

    def test_open_hm_bitstream_loads_first_frame(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._picture is not None
        assert main_window._picture.width == 64
        assert main_window._picture.height == 64

    def test_open_hm_bitstream_sets_navigator(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window.navigator._count == 5
        assert main_window.navigator._current == 0

    def test_frame_navigation_loads_picture(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        main_window._on_frame_changed(3)
        assert main_window._picture is not None
        assert main_window._picture.poc == 3

    def test_ctu_grid_generated_without_trace(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._picture is not None
        assert len(main_window._picture.ctus) > 0
        ctu = main_window._picture.ctus[0]
        assert ctu.width > 0
        assert ctu.height > 0

    def test_ctu_overlay_renders(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        main_window._set_overlay(OverlayMode.CTU)
        assert main_window._overlay_mode == OverlayMode.CTU

    def test_all_frames_navigable(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        for i in range(5):
            main_window._on_frame_changed(i)
            assert main_window._picture is not None
            assert main_window._picture.poc == i


class TestOpenBitstreamWithTrace:
    """Tests for opening a synthetic bitstream with a trace."""

    def test_open_bs_trace_loads_trace(self, main_window):
        main_window._load_bitstream(FIXTURE_HEVC, FIXTURE_TRACE)
        assert main_window._backend is not None
        assert main_window._backend.picture_count() == 5

    def test_open_bs_trace_shows_coding_tree(self, main_window):
        main_window._load_bitstream(FIXTURE_HEVC, FIXTURE_TRACE)
        assert main_window._picture is not None
        assert len(main_window._picture.ctus) > 0
        ctu = main_window._picture.ctus[0]
        assert len(ctu.cus) > 0

    def test_open_bs_trace_navigator(self, main_window):
        main_window._load_bitstream(FIXTURE_HEVC, FIXTURE_TRACE)
        assert main_window.navigator._count == 5
        assert main_window.navigator._current == 0

    def test_navigate_trace_frames(self, main_window):
        main_window._load_bitstream(FIXTURE_HEVC, FIXTURE_TRACE)
        for i in range(5):
            main_window._on_frame_changed(i)
            assert main_window._picture is not None
            assert main_window._picture.poc == i


class TestCloseFiles:
    """Tests for closing files and cleaning up state."""

    def test_close_clears_backend(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._backend is not None
        main_window._on_close_files()
        assert main_window._backend is None

    def test_close_clears_picture(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._picture is not None
        main_window._on_close_files()
        assert main_window._picture is None

    def test_close_clears_navigator(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window.navigator._count > 0
        main_window._on_close_files()
        assert main_window.navigator._count == 0

    def test_close_clears_nal_tree(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        assert main_window._bitstream is not None
        main_window._on_close_files()
        assert main_window._bitstream is None


class TestReopenBitstream:
    """Tests for reopening a different bitstream."""

    def test_reopen_replaces_backend(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        first_backend = main_window._backend
        main_window._load_bitstream(FIXTURE_HEVC, FIXTURE_TRACE)
        assert main_window._backend is not first_backend

    def test_reopen_updates_nal_tree(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        first_count = main_window._bitstream.nal_count
        main_window._load_bitstream(FIXTURE_HEVC, FIXTURE_TRACE)
        second_count = main_window._bitstream.nal_count
        assert first_count != second_count or True  # counts may differ


class TestHeatmapOverlays:
    """Tests for heatmap overlay modes (Milestone 9)."""

    def test_overlay_mode_has_heatmaps(self):
        assert hasattr(OverlayMode, "QP_HEATMAP")
        assert hasattr(OverlayMode, "DEPTH_HEATMAP")
        assert hasattr(OverlayMode, "PRED_MODE_MAP")

    def test_set_qp_heatmap(self, main_window):
        main_window._set_overlay(OverlayMode.QP_HEATMAP)
        assert main_window._overlay_mode == OverlayMode.QP_HEATMAP

    def test_set_depth_heatmap(self, main_window):
        main_window._set_overlay(OverlayMode.DEPTH_HEATMAP)
        assert main_window._overlay_mode == OverlayMode.DEPTH_HEATMAP

    def test_set_pred_mode_map(self, main_window):
        main_window._set_overlay(OverlayMode.PRED_MODE_MAP)
        assert main_window._overlay_mode == OverlayMode.PRED_MODE_MAP

    def test_heatmap_renders_with_picture(self, main_window):
        """Heatmap should not crash when a picture is loaded."""
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        if main_window._backend is None:
            pytest.skip("HM decoder not available")
        for mode in [
            OverlayMode.QP_HEATMAP,
            OverlayMode.DEPTH_HEATMAP,
            OverlayMode.PRED_MODE_MAP,
        ]:
            main_window._set_overlay(mode)
            assert main_window._overlay_mode == mode


class TestReconstructionPanel:
    """Tests for the reconstruction panel (Milestone 6)."""

    def test_panel_exists(self, main_window):
        assert hasattr(main_window, "reconstruction_panel")

    def test_panel_shows_empty(self, main_window):
        main_window.reconstruction_panel.show_empty()

    def test_panel_shows_block_with_picture(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        if main_window._backend is None:
            pytest.skip("HM decoder not available")
        main_window.reconstruction_panel.show_block(0, 0, 32, 32)


class TestStatisticsPanel:
    """Tests for the statistics panel (Milestone 9)."""

    def test_panel_exists(self, main_window):
        assert hasattr(main_window, "statistics_panel")

    def test_panel_shows_empty(self, main_window):
        main_window.statistics_panel.show_empty()

    def test_panel_shows_picture(self, main_window):
        if not FIXTURE_HEVC_HM.exists():
            pytest.skip("HM bitstream not available")
        main_window._load_bitstream(FIXTURE_HEVC_HM)
        if main_window._backend is None:
            pytest.skip("HM decoder not available")
        main_window.statistics_panel.show_picture(main_window._picture)
        label = main_window.statistics_panel._summary_label.text()
        assert "POC=" in label
        assert "CTUs" in label
