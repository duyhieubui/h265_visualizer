"""Generic codec backend interface.

The GUI depends on this interface, never on HM-specific classes.
Future backends (VTM, FFmpeg, libde265) implement this same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from model.picture import Picture


class CodecBackend(ABC):
    """Abstract interface for decoding HEVC bitstreams."""

    @abstractmethod
    def open(self, path: str | Path) -> None:
        """Open a bitstream for decoding."""

    @abstractmethod
    def picture_count(self) -> int:
        """Return the total number of pictures in the bitstream."""

    @abstractmethod
    def load_picture(self, index: int) -> Picture:
        """Load and return the picture at the given index."""

    @abstractmethod
    def close(self) -> None:
        """Release resources."""

    def __enter__(self) -> "CodecBackend":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class TraceBackend(ABC):
    """Abstract interface for reading encoder/decoder trace sidecar files."""

    @abstractmethod
    def open(self, path: str | Path) -> None:
        """Open a trace file."""

    @abstractmethod
    def picture_count(self) -> int:
        """Return the number of pictures in the trace."""

    @abstractmethod
    def load_picture(self, index: int) -> dict:
        """Load trace data for a single picture."""

    @abstractmethod
    def close(self) -> None:
        """Release resources."""

    def __enter__(self) -> "TraceBackend":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
