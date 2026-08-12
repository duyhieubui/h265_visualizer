"""Raw hex view: displays a hex dump of the currently selected NAL unit."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)


class RawViewPanel(QWidget):
    """Panel for viewing raw hex data of the selected NAL unit."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        self._info_label = QLabel("No NAL selected")
        self._info_label.setStyleSheet("color: #aaa; font-style: italic;")
        layout.addWidget(self._info_label)

        self._hex_view = QPlainTextEdit()
        self._hex_view.setReadOnly(True)
        self._hex_view.setStyleSheet(
            "font-family: 'Consolas', 'Courier New', monospace; "
            "font-size: 12px;"
        )
        layout.addWidget(self._hex_view)

    def show_nal(self, nal) -> None:
        """Display hex dump of a NAL unit."""
        payload = nal.payload or b""
        header = f"NAL: {nal.nal_type_name} | offset=0x{nal.offset:08X} | size={nal.size} | tid={nal.temporal_id}"
        self._info_label.setText(header)

        lines = []
        for offset in range(0, len(payload), 16):
            chunk = payload[offset : offset + 16]
            hex_part = " ".join(f"{b:02X}" for b in chunk)
            hex_part = hex_part.ljust(47)
            ascii_part = "".join(
                chr(b) if 32 <= b < 127 else "." for b in chunk
            )
            lines.append(f"{offset:08X}  {hex_part}  {ascii_part}")

        self._hex_view.setPlainText("\n".join(lines))

    def show_empty(self) -> None:
        self._info_label.setText("No NAL selected")
        self._hex_view.setPlainText("")
