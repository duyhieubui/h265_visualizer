from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QItemSelectionModel, Qt, QTimer
from PyQt6.QtGui import QAction, QActionGroup
from PyQt6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from backend.bitstream_parser import parse_bitstream
from backend.dummy_hierarchy import generate_dummy_picture
from backend.hm_decoder import HMDecoderBackend
from gui.coefficient_view import CoefficientPanel
from gui.frame_loader import FrameLoader
from gui.frame_view import FrameView, OverlayMode
from gui.nal_tree import NalTreeModel
from gui.prediction_view import PredictionPanel
from gui.reconstruction_view import ReconstructionPanel
from gui.reference_view import ReferencePanel
from gui.raw_view import RawViewPanel
from gui.search_view import SearchPanel
from gui.statistics_view import StatisticsPanel
from gui.syntax_view import SyntaxPanel
from gui.timeline import FrameNavigator
from gui.transform_view import TransformPanel
from model.bitstream import Bitstream
from model.ctu import CTU
from model.cu import CU
from model.picture import Picture
from model.pu import PU
from model.tu import TU
from rendering.yuv_renderer import yuv420_to_rgb


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("HEVC Visualizer")
        self.resize(1280, 800)

        self._bitstream_path: Path | None = None
        self._trace_path: Path | None = None
        self._bitstream: Bitstream | None = None
        self._picture: Picture | None = None
        self._backend: HMDecoderBackend | None = None
        self._overlay_mode = OverlayMode.NONE
        self._show_mv = False
        self._frame_loader = FrameLoader(self)
        self._frame_loader.pictureLoaded.connect(self._on_picture_loaded)
        self._frame_loader.loadError.connect(self._on_load_error)

        self._build_central()
        self._build_docks()
        self._build_menu()
        self._build_toolbar()
        self._build_statusbar()
        self._build_shortcuts()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_right_dock"):
            self._right_dock.setMaximumWidth(self.width() // 4)

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #
    def _build_menu(self) -> None:
        menubar = self.menuBar()

        file_menu = menubar.addMenu("&File")

        open_bs = QAction("Open HEVC Bitstream...", self)
        open_bs.triggered.connect(self._on_open_bitstream)
        file_menu.addAction(open_bs)

        open_trace = QAction("Open HM Trace...", self)
        open_trace.triggered.connect(self._on_open_trace)
        file_menu.addAction(open_trace)

        open_both = QAction("Open Bitstream + Trace...", self)
        open_both.triggered.connect(self._on_open_both)
        file_menu.addAction(open_both)

        file_menu.addSeparator()

        load_dummy = QAction("Load Dummy Picture", self)
        load_dummy.triggered.connect(self._on_load_dummy)
        file_menu.addAction(load_dummy)

        file_menu.addSeparator()

        close = QAction("Close", self)
        close.triggered.connect(self._on_close_files)
        file_menu.addAction(close)

        exit_act = QAction("Exit", self)
        exit_act.triggered.connect(self.close)
        file_menu.addAction(exit_act)

        view_menu = menubar.addMenu("&View")
        for mode in OverlayMode:
            act = QAction(mode.name, self)
            act.setCheckable(True)
            act.triggered.connect(lambda checked, m=mode: self._set_overlay(m))
            view_menu.addAction(act)

        view_menu.addSeparator()
        inspector_menu = view_menu.addMenu("Inspector Tabs")
        self._tab_actions: dict[str, QAction] = {}
        for name, _panel in self._inspector_tabs:
            act = QAction(name, self)
            act.setCheckable(True)
            act.setChecked(name in self._default_tab_names)
            act.triggered.connect(lambda checked, n=name: self._toggle_tab(n, checked))
            inspector_menu.addAction(act)
            self._tab_actions[name] = act

    def _build_central(self) -> None:
        self.frame_view = FrameView()
        self.frame_view.blockSelected.connect(self._on_block_selected)

        zoom_bar = QToolBar("Zoom")
        zoom_bar.setMovable(False)
        zoom_bar.setIconSize(zoom_bar.iconSize())

        zoom_in_act = QAction("Zoom +", self)
        zoom_in_act.triggered.connect(self.frame_view.zoom_in)
        zoom_bar.addAction(zoom_in_act)

        zoom_out_act = QAction("Zoom -", self)
        zoom_out_act.triggered.connect(self.frame_view.zoom_out)
        zoom_bar.addAction(zoom_out_act)

        zoom_fit_act = QAction("Zoom Fit", self)
        zoom_fit_act.triggered.connect(self.frame_view.zoom_fit)
        zoom_bar.addAction(zoom_fit_act)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(zoom_bar)
        layout.addWidget(self.frame_view)
        self.setCentralWidget(container)

    def _build_docks(self) -> None:
        self.nal_tree_model = NalTreeModel(self)
        self.nal_tree = QTreeView()
        self.nal_tree.setModel(self.nal_tree_model)
        self.nal_tree.setSelectionBehavior(
            QTreeView.SelectionBehavior.SelectRows
        )
        self.nal_tree.setRootIsDecorated(True)
        self.nal_tree.setUniformRowHeights(True)
        self.nal_tree.setIndentation(16)
        self.nal_tree.header().setStretchLastSection(False)
        for col in range(4):
            self.nal_tree.header().setSectionResizeMode(
                col, QHeaderView.ResizeMode.Interactive
            )
        self.nal_tree.selectionModel().selectionChanged.connect(
            self._on_nal_selection_changed
        )

        left_dock = QDockWidget("Bitstream", self)
        left_dock.setWidget(self.nal_tree)
        left_dock.setMinimumWidth(250)
        left_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, left_dock)

        self.syntax_panel = SyntaxPanel()
        self.prediction_panel = PredictionPanel()
        self.transform_panel = TransformPanel()
        self.coefficient_panel = CoefficientPanel()
        self.reconstruction_panel = ReconstructionPanel()
        self.reference_panel = ReferencePanel()
        self.search_panel = SearchPanel()
        self.statistics_panel = StatisticsPanel()
        self.raw_panel = RawViewPanel()

        self._inspector_tabs: list[tuple[str, QWidget]] = [
            ("Syntax", self.syntax_panel),
            ("Prediction", self.prediction_panel),
            ("Transform", self.transform_panel),
            ("Coefficients", self.coefficient_panel),
            ("Reconstruction", self.reconstruction_panel),
            ("References", self.reference_panel),
            ("Search", self.search_panel),
            ("Statistics", self.statistics_panel),
            ("Raw", self.raw_panel),
        ]
        self._default_tab_names = {
            "Syntax", "Prediction", "Transform", "Coefficients"
        }

        self.inspector = QTabWidget()
        for name, panel in self._inspector_tabs:
            if name in self._default_tab_names:
                self.inspector.addTab(panel, name)

        self._right_dock = QDockWidget("Inspector", self)
        self._right_dock.setWidget(self.inspector)
        self._right_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._right_dock)
        self._right_dock.setMaximumWidth(self.width() // 4)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Overlay")
        toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

        group = QActionGroup(self)
        group.setExclusive(True)

        for mode in [
            OverlayMode.NONE,
            OverlayMode.CTU,
            OverlayMode.CU,
            OverlayMode.PU,
            OverlayMode.TU,
        ]:
            act = QAction(mode.name, self)
            act.setCheckable(True)
            act.setChecked(mode == OverlayMode.NONE)
            act.triggered.connect(lambda checked, m=mode: self._set_overlay(m))
            group.addAction(act)
            toolbar.addAction(act)

        toolbar.addSeparator()

        heatmap_group = QActionGroup(self)
        heatmap_group.setExclusive(False)

        for mode in [
            OverlayMode.QP_HEATMAP,
            OverlayMode.DEPTH_HEATMAP,
            OverlayMode.PRED_MODE_MAP,
            OverlayMode.BIT_COST_MAP,
            OverlayMode.MV_MAP,
            OverlayMode.RDOQ_MAP,
            OverlayMode.MOTION_SEARCH,
        ]:
            act = QAction(mode.name, self)
            act.setCheckable(True)
            act.triggered.connect(lambda checked, m=mode: self._set_overlay(m))
            heatmap_group.addAction(act)
            toolbar.addAction(act)

        toolbar.addSeparator()

        mv_act = QAction("MV", self)
        mv_act.setCheckable(True)
        mv_act.triggered.connect(self._toggle_mv)
        toolbar.addAction(mv_act)

        self.navigator = FrameNavigator()
        self.navigator.frameChanged.connect(self._on_frame_changed)
        self.navigator.goToPoc.connect(self._on_go_to_poc)
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.navigator)

    def _build_statusbar(self) -> None:
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("No file loaded")

    def _build_shortcuts(self) -> None:
        from PyQt6.QtGui import QKeySequence, QShortcut

        QShortcut(QKeySequence("Right"), self, activated=self.navigator._go_next)
        QShortcut(QKeySequence("Left"), self, activated=self.navigator._go_prev)
        QShortcut(QKeySequence("Home"), self, activated=self.navigator._go_first)
        QShortcut(QKeySequence("End"), self, activated=self.navigator._go_last)
        QShortcut(
            QKeySequence("Ctrl+O"), self, activated=self._on_open_bitstream
        )
        QShortcut(
            QKeySequence("Ctrl+W"), self, activated=self._on_close_files
        )
        QShortcut(
            QKeySequence("F5"), self, activated=self._on_load_dummy
        )
        QShortcut(
            QKeySequence("M"), self,
            activated=lambda: self._toggle_mv(not self._show_mv)
        )
        QShortcut(
            QKeySequence("+"), self, activated=self.frame_view.zoom_in
        )
        QShortcut(
            QKeySequence("="), self, activated=self.frame_view.zoom_in
        )
        QShortcut(
            QKeySequence("-"), self, activated=self.frame_view.zoom_out
        )
        QShortcut(
            QKeySequence("0"), self, activated=self.frame_view.zoom_fit
        )

    # ------------------------------------------------------------------ #
    # Overlay / view controls
    # ------------------------------------------------------------------ #
    def _expand_tree(self) -> None:
        """Auto-size columns to fit content, then collapse all items.

        Deferred to the next event-loop iteration so the QTreeView has
        processed the model reset. Only top-level group rows are expanded
        by default; everything else is collapsed.
        """
        def _apply() -> None:
            hdr = self.nal_tree.header()
            for col in range(4):
                hdr.setSectionResizeMode(
                    col, QHeaderView.ResizeMode.ResizeToContents
                )
            self.nal_tree.expandAll()
            from PyQt6.QtWidgets import QApplication
            QApplication.processEvents()
            widths = [hdr.sectionSize(col) for col in range(4)]
            for col in range(4):
                hdr.setSectionResizeMode(
                    col, QHeaderView.ResizeMode.Interactive
                )
                hdr.resizeSection(col, widths[col])
            self.nal_tree.collapseAll()
            root = self.nal_tree_model.invisibleRootItem()
            for i in range(root.rowCount()):
                idx = self.nal_tree_model.index(i, 0)
                self.nal_tree.expand(idx)

        QTimer.singleShot(0, _apply)

    def _set_overlay(self, mode: OverlayMode) -> None:
        self._overlay_mode = mode
        self.frame_view.set_overlay_mode(mode)

    def _toggle_tab(self, name: str, visible: bool) -> None:
        panel = dict(self._inspector_tabs).get(name)
        if panel is None:
            return
        if visible:
            canonical_idx = next(
                i for i, (n, _) in enumerate(self._inspector_tabs) if n == name
            )
            insert_pos = 0
            for i in range(canonical_idx):
                prev_name = self._inspector_tabs[i][0]
                if self.inspector.indexOf(self._inspector_tabs[i][1]) != -1:
                    insert_pos += 1
            self.inspector.insertTab(insert_pos, panel, name)
        else:
            idx = self.inspector.indexOf(panel)
            if idx != -1:
                self.inspector.removeTab(idx)

    def _toggle_mv(self, checked: bool) -> None:
        self._show_mv = checked
        self.frame_view.set_show_motion_vectors(checked)

    # ------------------------------------------------------------------ #
    # Block selection
    # ------------------------------------------------------------------ #
    def _on_block_selected(self, x: int, y: int) -> None:
        if self._picture is None:
            return
        level = self.frame_view._select_level
        self.frame_view._select_level = "AUTO"
        block = self._picture.find_block(x, y, level=level)
        if block is None:
            return

        bx = getattr(block, "x", 0)
        by = getattr(block, "y", 0)
        bw = getattr(block, "width", 0)
        bh = getattr(block, "height", 0)
        self.frame_view.highlight_block(bx, by, bw, bh)

        btype = type(block).__name__
        self.status.showMessage(
            f"Selected {btype} at ({bx}, {by}) size {bw}x{bh}"
        )

        self._show_block_in_inspector(block)
        self._select_tree_item_for_block(bx, by)

    def _show_block_in_inspector(self, block) -> None:
        """Update all inspector panels for the selected block.

        Always updates prediction and transform panels — when a PU is
        selected, the first TU from the same CU is shown; when a TU is
        selected, the first PU from the same CU is shown.
        """
        bx = getattr(block, "x", 0)
        by = getattr(block, "y", 0)
        bw = getattr(block, "width", 0)
        bh = getattr(block, "height", 0)

        if isinstance(block, CTU):
            self.syntax_panel.show_ctu(block)
            self.prediction_panel.show_empty()
            self.transform_panel.show_empty()
            self.coefficient_panel.show_empty()
            self.reference_panel.show_empty()
            self.search_panel.show_empty()
            self.reconstruction_panel.show_block(bx, by, bw, bh)
        elif isinstance(block, CU):
            self.syntax_panel.show_cu(block)
            self._show_prediction_for_cu(block)
            self._show_transform_for_cu(block)
            self._show_search_for_cu(block)
            self.reconstruction_panel.show_block(bx, by, bw, bh)
        elif isinstance(block, PU):
            self.syntax_panel.show_pu(block)
            self.reference_panel.show_pu(block)
            cu = self._find_parent_cu(block)
            if cu is not None:
                tu = self._find_tu_for_block(cu, block)
                self.prediction_panel.show_pu(block, cu, tu=tu, picture=self._picture)
                self._show_transform_for_cu(cu)
            else:
                self.prediction_panel.show_pu(block, picture=self._picture)
                self.transform_panel.show_empty()
                self.coefficient_panel.show_empty()
            self.search_panel.show_empty()
            self.reconstruction_panel.show_block(bx, by, bw, bh)
        elif isinstance(block, TU):
            self.syntax_panel.show_tu(block)
            cu = self._find_parent_cu(block)
            if cu is not None:
                bit_depth = self._picture.bit_depth if self._picture else 8
                self.transform_panel.show_tu(
                    block, qp=cu.qp, pred_mode=cu.pred_mode, bit_depth=bit_depth
                )
                self.coefficient_panel.show_tu(
                    block, qp=cu.qp, pred_mode=cu.pred_mode, bit_depth=bit_depth
                )
                self._show_prediction_for_cu(cu, tu=block)
                self._show_search_for_cu(cu)
            else:
                self.transform_panel.show_tu(block)
                self.coefficient_panel.show_tu(block)
                self.prediction_panel.show_empty()
                self.reference_panel.show_empty()
                self.search_panel.show_empty()
            self.reconstruction_panel.show_block(bx, by, bw, bh)

    def _show_search_for_cu(self, cu: CU) -> None:
        """Show all encoder search tables for a CU."""
        if (cu.mode_candidates or cu.intra_candidates or cu.mvp_candidates
                or cu.motion_candidates or cu.rdoq_data):
            self.search_panel.show_candidates(cu.mode_candidates)
            self.search_panel.show_intra_candidates(cu.intra_candidates)
            self.search_panel.show_mvp_candidates(cu.mvp_candidates)
            self.search_panel.show_motion_candidates(cu.motion_candidates)
            self.search_panel.show_rdoq(cu.rdoq_data)
        else:
            self.search_panel.show_empty()

    def _show_prediction_for_cu(self, cu: CU, tu: TU | None = None) -> None:
        if cu.pus:
            self.prediction_panel.show_pu(
                cu.pus[0], cu, tu=tu, picture=self._picture
            )
            self.reference_panel.show_pu(cu.pus[0])
        else:
            self.prediction_panel.show_empty()
            self.reference_panel.show_empty()

    def _find_tu_for_block(self, cu: CU, block) -> TU | None:
        """Find the TU whose region contains the block's center point."""
        if not cu.tus:
            return None
        cx = block.x + block.width // 2
        cy = block.y + block.height // 2
        for tu in cu.tus:
            if tu.x <= cx < tu.x + tu.width and tu.y <= cy < tu.y + tu.height:
                return tu
        return cu.tus[0]

    def _show_transform_for_cu(self, cu: CU) -> None:
        if cu.tus:
            bit_depth = self._picture.bit_depth if self._picture else 8
            self.transform_panel.show_tu(
                cu.tus[0], qp=cu.qp, pred_mode=cu.pred_mode, bit_depth=bit_depth
            )
            self.coefficient_panel.show_tu(
                cu.tus[0], qp=cu.qp, pred_mode=cu.pred_mode, bit_depth=bit_depth
            )
        else:
            self.transform_panel.show_empty()
            self.coefficient_panel.show_empty()

    def _find_parent_cu(self, block) -> CU | None:
        """Find the CU that contains the given PU or TU."""
        if self._picture is None:
            return None
        bx, by = block.x, block.y
        for ctu in self._picture.ctus:
            if not (ctu.x <= bx < ctu.x + ctu.width and ctu.y <= by < ctu.y + ctu.height):
                continue
            return self._find_cu_containing(ctu.cus, bx, by)
        return None

    def _find_cu_containing(self, cus: list[CU], x: int, y: int) -> CU | None:
        for cu in cus:
            child = self._find_cu_containing(cu.children, x, y)
            if child is not None:
                return child
            if cu.x <= x < cu.x + cu.width and cu.y <= y < cu.y + cu.height:
                return cu
        return None

    def _select_tree_item_for_block(self, x: int, y: int) -> None:
        """Find and select the NAL tree item corresponding to a block position."""
        model = self.nal_tree_model
        root = model.invisibleRootItem()
        for i in range(root.rowCount()):
            group_item = root.child(i)
            for j in range(group_item.rowCount()):
                nal_item = group_item.child(j)
                for k in range(nal_item.rowCount()):
                    slice_item = nal_item.child(k)
                    if slice_item is None:
                        continue
                    found = self._find_tree_block(slice_item, x, y, 0)
                    if found is not None:
                        self.nal_tree.selectionModel().select(
                            found,
                            QItemSelectionModel.SelectionFlag.ClearAndSelect
                            | QItemSelectionModel.SelectionFlag.Rows,
                        )
                        self.nal_tree.scrollTo(found)
                        return

    def _find_tree_block(
        self, parent_item, x: int, y: int, depth: int
    ):
        """Recursively search tree items for a block at (x, y)."""
        for i in range(parent_item.rowCount()):
            item = parent_item.child(i)
            user_data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(user_data, tuple) and len(user_data) >= 5:
                bx, by, bw, bh = user_data[1], user_data[2], user_data[3], user_data[4]
                if bx <= x < bx + bw and by <= y < by + bh:
                    if item.rowCount() > 0:
                        child_found = self._find_tree_block(item, x, y, depth + 1)
                        if child_found is not None:
                            return child_found
                    return item.index()
        return None

    def _on_nal_selection_changed(self) -> None:
        indexes = self.nal_tree.selectedIndexes()
        if not indexes:
            return
        index = indexes[0]
        user_data = index.data(Qt.ItemDataRole.UserRole)

        # Check if it's a coding tree item (tuple) or a NAL unit
        if isinstance(user_data, tuple):
            self._on_tree_block_selected(user_data)
            return

        nal = user_data
        if nal is not None:
            self.status.showMessage(
                f"{nal.nal_type_name} | offset=0x{nal.offset:08X} "
                f"size={nal.size} tid={nal.temporal_id}"
            )
            self.raw_panel.show_nal(nal)
            from model.nal import is_vcl
            if is_vcl(nal.nal_type) and self._bitstream is not None:
                vcls = self._bitstream.vcl_units()
                try:
                    frame_idx = vcls.index(nal)
                    if (
                        self._backend is not None
                        and frame_idx < self._backend.picture_count()
                        and frame_idx != self.navigator.current_frame
                    ):
                        self.navigator.set_current_frame(frame_idx)
                        self._on_frame_changed(frame_idx)
                except ValueError:
                    pass

    def _on_tree_block_selected(self, user_data: tuple) -> None:
        """Handle selection of a CTU/CU/PU/TU item in the NAL tree."""
        if self._picture is None:
            return
        block_type = user_data[0]
        if block_type == "slice":
            return
        x, y, w, h = user_data[1], user_data[2], user_data[3], user_data[4]
        self.frame_view.highlight_block(x, y, w, h)
        self.frame_view.ensure_block_visible(x, y, w, h)

        level = block_type.upper()
        block = self._picture.find_block(x + w // 2, y + h // 2, level=level)
        if block is not None:
            bx = getattr(block, "x", x)
            by = getattr(block, "y", y)
            bw = getattr(block, "width", w)
            bh = getattr(block, "height", h)
            btype = type(block).__name__
            self.status.showMessage(
                f"Selected {btype} at ({bx}, {by}) size {bw}x{bh}"
            )
            self._show_block_in_inspector(block)

    def _on_frame_changed(self, index: int) -> None:
        if self._backend is None:
            self.status.showMessage(f"Frame {index}")
            return
        self.status.showMessage(f"Loading frame {index}...")
        self._frame_loader.load(self._backend, index)

    def _on_picture_loaded(self, index: int, pic: Picture) -> None:
        self._load_picture(pic)
        self.status.showMessage(
            f"Frame {index} (POC={pic.poc}, {pic.slice_type})"
        )

    def _on_load_error(self, index: int, msg: str) -> None:
        self.status.showMessage(f"Error loading frame {index}: {msg}")

    def _on_go_to_poc(self, poc: int) -> None:
        if self._backend is None:
            self.status.showMessage("No bitstream loaded")
            return
        if not hasattr(self._backend, '_poc_cache'):
            self._backend._poc_cache = {}
        if poc in self._backend._poc_cache:
            idx = self._backend._poc_cache[poc]
            self.navigator.set_current_frame(idx)
            self._on_frame_changed(idx)
        else:
            for i in range(self._backend.picture_count()):
                pic = self._backend.load_picture(i)
                self._backend._poc_cache[pic.poc] = i
                if pic.poc == poc:
                    self.navigator.set_current_frame(i)
                    self._on_frame_changed(i)
                    return
            self.status.showMessage(f"POC {poc} not found")

    # ------------------------------------------------------------------ #
    # Picture loading
    # ------------------------------------------------------------------ #
    def _on_load_dummy(self) -> None:
        pic = generate_dummy_picture(128, 128, ctu_size=64, poc=0, slice_type="B")
        self._load_picture(pic)
        self.navigator.set_frame_count(1)
        self.navigator.set_current_frame(0)
        self.status.showMessage("Loaded dummy picture (128x128, B slice)")

    def _load_picture(self, picture: Picture) -> None:
        self._picture = picture
        rgb = yuv420_to_rgb(
            picture.reconstructed_y,
            picture.reconstructed_cb,
            picture.reconstructed_cr,
            bit_depth=picture.bit_depth,
        )
        self.frame_view.set_picture(picture, rgb)
        self.frame_view.set_overlay_mode(self._overlay_mode)
        self.frame_view.set_show_motion_vectors(self._show_mv)
        self.reconstruction_panel.set_picture(picture)
        self.statistics_panel.show_picture(picture)
        self.nal_tree_model.set_picture(picture, self.navigator.current_frame)
        self._expand_tree()
        self.reference_panel.set_current_poc(picture.poc)
        if self._backend is not None:
            self.reference_panel.set_frame_loader(
                self._backend.find_picture_by_poc
            )
            l0, l1 = self._backend.get_ref_poc_lists(
                self.navigator.current_frame
            )
            self.reference_panel.set_ref_poc_lists(l0, l1)

    # ------------------------------------------------------------------ #
    # File operations
    # ------------------------------------------------------------------ #
    def _on_open_bitstream(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open HEVC Bitstream",
            "",
            "HEVC Bitstream (*.h265 *.265 *.hevc);;All Files (*)",
        )
        if path:
            self._load_bitstream(Path(path))

    def _on_open_trace(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open HM Trace",
            "",
            "HM Trace (*.hmtrace);;All Files (*)",
        )
        if path:
            trace_path = Path(path)
            if self._bitstream_path is not None:
                self._load_bitstream(self._bitstream_path, trace_path)
            else:
                self._trace_path = trace_path
                self._update_status()

    def _on_open_both(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open HEVC Bitstream",
            "",
            "HEVC Bitstream (*.h265 *.265 *.hevc);;All Files (*)",
        )
        if not path:
            return

        tpath, _ = QFileDialog.getOpenFileName(
            self,
            "Open HM Trace",
            "",
            "HM Trace (*.hmtrace);;All Files (*)",
        )
        if tpath:
            self._load_bitstream(Path(path), Path(tpath))
        else:
            self._load_bitstream(Path(path))

    def _load_bitstream(
        self, path: Path, trace_path: Path | None = None
    ) -> None:
        self._bitstream_path = path
        if trace_path is not None:
            self._trace_path = trace_path

        # Parse NAL units for the tree (always works, no decoder needed)
        self._bitstream = parse_bitstream(path)
        self.nal_tree_model.set_bitstream(self._bitstream)
        self._expand_tree()

        # Close any previous backend
        if self._backend is not None:
            self._backend.close()
            self._backend = None

        # Try to decode with HM
        try:
            self._backend = HMDecoderBackend()
            self._backend.open(path, trace_path=trace_path)
            if trace_path is not None:
                from backend.correlation import check_correlation
                if not check_correlation(path, trace_path):
                    QMessageBox.warning(
                        self,
                        "Trace Correlation Warning",
                        f"The trace file's bitstream hash does not match "
                        f"the opened bitstream.\n\nThe trace data may not "
                        f"correspond to this bitstream.",
                    )
            count = self._backend.picture_count()
            self.navigator.set_frame_count(count)
            if count > 0:
                self.navigator.set_current_frame(0)
                self._on_frame_changed(0)
        except FileNotFoundError:
            # HM decoder not built — NAL tree still works
            self._backend = None
            self.navigator.set_frame_count(0)
            QMessageBox.information(
                self,
                "HM Decoder Not Available",
                f"The HM decoder executable was not found.\n\n"
                f"NAL tree is shown, but decoded pictures are not available.\n"
                f"Build HM: cmake -S third_party/HM -B build/hm && "
                f"cmake --build build/hm",
            )
            return
        except Exception as e:
            # Decode failed — NAL tree still works
            self._backend = None
            self.navigator.set_frame_count(0)
            QMessageBox.warning(
                self,
                "Decode Failed",
                f"Failed to decode bitstream: {e}\n\n"
                f"NAL tree is shown.",
            )
            return

        self._update_status()

    def _on_close_files(self) -> None:
        if self._backend is not None:
            self._backend.close()
            self._backend = None
        self._bitstream_path = None
        self._trace_path = None
        self._bitstream = None
        self._picture = None
        self.nal_tree_model.clear()
        self.nal_tree_model.setHorizontalHeaderLabels(
            ["NAL Unit", "Type", "Offset", "Size"]
        )
        self.navigator.set_frame_count(0)
        self.syntax_panel.show_empty()
        self.prediction_panel.show_empty()
        self.transform_panel.show_empty()
        self.coefficient_panel.show_empty()
        self.reference_panel.show_empty()
        self.search_panel.show_empty()
        self.reconstruction_panel.show_empty()
        self.statistics_panel.show_empty()
        self.raw_panel.show_empty()
        self.nal_tree_model.set_picture(None, 0)
        self._update_status()

    def _update_status(self) -> None:
        parts: list[str] = []
        if self._bitstream_path:
            nal_count = (
                self._bitstream.nal_count if self._bitstream else 0
            )
            parts.append(
                f"BS: {self._bitstream_path.name} ({nal_count} NALs)"
            )
        if self._trace_path:
            parts.append(f"Trace: {self._trace_path.name}")
        self.status.showMessage(" | ".join(parts) if parts else "No file loaded")
