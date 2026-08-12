"""Frame navigation widget: First/Prev/Next/Last/Go-to controls."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QLabel,
    QLineEdit,
    QSpinBox,
    QToolBar,
    QToolButton,
    QWidget,
)


class FrameNavigator(QToolBar):
    """Toolbar for navigating between decoded pictures."""

    frameChanged = pyqtSignal(int)
    goToPoc = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Navigation", parent)
        self._current = 0
        self._count = 0

        self._btn_first = QToolButton()
        self._btn_first.setText("First")
        self._btn_first.clicked.connect(self._go_first)

        self._btn_prev = QToolButton()
        self._btn_prev.setText("Prev")
        self._btn_prev.clicked.connect(self._go_prev)

        self._frame_spin = QSpinBox()
        self._frame_spin.setMinimum(0)
        self._frame_spin.setMaximum(0)
        self._frame_spin.valueChanged.connect(self._on_spin_changed)

        self._btn_next = QToolButton()
        self._btn_next.setText("Next")
        self._btn_next.clicked.connect(self._go_next)

        self._btn_last = QToolButton()
        self._btn_last.setText("Last")
        self._btn_last.clicked.connect(self._go_last)

        self._poc_label = QLabel("POC:")
        self._poc_input = QLineEdit()
        self._poc_input.setPlaceholderText("0")
        self._poc_input.setMaximumWidth(60)
        self._poc_input.returnPressed.connect(self._on_poc_entered)

        self.addWidget(self._btn_first)
        self.addWidget(self._btn_prev)
        self.addWidget(self._frame_spin)
        self.addWidget(self._btn_next)
        self.addWidget(self._btn_last)

        self.addSeparator()
        self.addWidget(self._poc_label)
        self.addWidget(self._poc_input)

        self._update_enabled()

    @property
    def current_frame(self) -> int:
        return self._current

    def set_frame_count(self, count: int) -> None:
        self._count = count
        self._frame_spin.setMaximum(max(0, count - 1))
        if self._current >= count:
            self._current = max(0, count - 1)
            self._frame_spin.setValue(self._current)
        self._update_enabled()

    def set_current_frame(self, index: int) -> None:
        if 0 <= index < self._count:
            self._current = index
            self._frame_spin.blockSignals(True)
            self._frame_spin.setValue(index)
            self._frame_spin.blockSignals(False)
            self._update_enabled()

    def _go_first(self) -> None:
        self.set_current_frame(0)
        self.frameChanged.emit(self._current)

    def _go_prev(self) -> None:
        if self._current > 0:
            self.set_current_frame(self._current - 1)
            self.frameChanged.emit(self._current)

    def _go_next(self) -> None:
        if self._current < self._count - 1:
            self.set_current_frame(self._current + 1)
            self.frameChanged.emit(self._current)

    def _go_last(self) -> None:
        if self._count > 0:
            self.set_current_frame(self._count - 1)
            self.frameChanged.emit(self._current)

    def _on_spin_changed(self, value: int) -> None:
        self._current = value
        self._update_enabled()
        self.frameChanged.emit(value)

    def _on_poc_entered(self) -> None:
        text = self._poc_input.text().strip()
        if text:
            try:
                poc = int(text)
                self.goToPoc.emit(poc)
            except ValueError:
                pass

    def _update_enabled(self) -> None:
        self._btn_first.setEnabled(self._current > 0)
        self._btn_prev.setEnabled(self._current > 0)
        self._btn_next.setEnabled(self._current < self._count - 1)
        self._btn_last.setEnabled(self._current < self._count - 1)
