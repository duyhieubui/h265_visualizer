"""Background worker for loading decoded pictures off the GUI thread.

Uses QThread + signals to load frames asynchronously so the UI stays
responsive during frame navigation (spec §28).
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from model.picture import Picture


class FrameLoadWorker(QObject):
    """Worker that loads a single picture in a background thread."""

    pictureLoaded = pyqtSignal(int, Picture)
    loadError = pyqtSignal(int, str)

    def __init__(self, backend, index: int) -> None:
        super().__init__()
        self._backend = backend
        self._index = index

    def run(self) -> None:
        try:
            pic = self._backend.load_picture(self._index)
            self.pictureLoaded.emit(self._index, pic)
        except Exception as e:
            self.loadError.emit(self._index, str(e))


class FrameLoader(QObject):
    """Manages a background thread for async frame loading.

    Only one load at a time; if a new request comes in while loading,
    the previous request is abandoned (the thread finishes but its
    result is ignored).
    """

    pictureLoaded = pyqtSignal(int, Picture)
    loadError = pyqtSignal(int, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: FrameLoadWorker | None = None
        self._current_index: int = -1

    @property
    def is_loading(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def load(self, backend, index: int) -> None:
        if self.is_loading:
            self._current_index = -1
            self._thread.quit()
            self._thread.wait(3000)

        self._current_index = index
        self._thread = QThread()
        self._worker = FrameLoadWorker(backend, index)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.pictureLoaded.connect(self._on_loaded)
        self._worker.loadError.connect(self._on_error)
        self._thread.start()

    def _on_loaded(self, index: int, pic: Picture) -> None:
        if index == self._current_index:
            self.pictureLoaded.emit(index, pic)
        self._cleanup()

    def _on_error(self, index: int, msg: str) -> None:
        if index == self._current_index:
            self.loadError.emit(index, msg)
        self._cleanup()

    def _cleanup(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(3000)
            self._thread = None
        self._worker = None
