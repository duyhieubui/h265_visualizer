from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QAbstractItemModel, QModelIndex, Qt
from PyQt6.QtGui import QStandardItem, QStandardItemModel

from model.bitstream import Bitstream
from model.nal import NalUnit, is_vcl


class NalTreeModel(QStandardItemModel):
    """Tree model for displaying NAL units grouped by type."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setHorizontalHeaderLabels(["NAL Unit", "Type", "Offset", "Size"])
        self._bitstream: Bitstream | None = None

    def set_bitstream(self, bitstream: Bitstream) -> None:
        self._bitstream = bitstream
        self.clear()
        self.setHorizontalHeaderLabels(["NAL Unit", "Type", "Offset", "Size"])
        self._populate()

    def _populate(self) -> None:
        if not self._bitstream:
            return

        root = self.invisibleRootItem()

        groups: dict[str, list[NalUnit]] = {}
        for nal in self._bitstream.nal_units:
            group = self._group_name(nal)
            groups.setdefault(group, []).append(nal)

        for group_name, nals in groups.items():
            group_item = QStandardItem(f"{group_name} ({len(nals)})")
            group_item.setEditable(False)
            type_item = QStandardItem("")
            type_item.setEditable(False)
            off_item = QStandardItem("")
            off_item.setEditable(False)
            size_item = QStandardItem("")
            size_item.setEditable(False)
            self.appendRow([group_item, type_item, off_item, size_item])

            for idx, nal in enumerate(nals):
                name_item = QStandardItem(f"{nal.nal_type_name} #{idx}")
                name_item.setEditable(False)
                name_item.setData(nal, Qt.ItemDataRole.UserRole)

                type_col = QStandardItem(str(nal.nal_type))
                type_col.setEditable(False)
                off_col = QStandardItem(f"0x{nal.offset:08X}")
                off_col.setEditable(False)
                size_col = QStandardItem(str(nal.size))
                size_col.setEditable(False)

                group_item.appendRow([name_item, type_col, off_col, size_col])

    @staticmethod
    def _group_name(nal: NalUnit) -> str:
        if nal.nal_type == 32:
            return "VPS"
        if nal.nal_type == 33:
            return "SPS"
        if nal.nal_type == 34:
            return "PPS"
        if nal.nal_type == 35:
            return "AUD"
        if nal.nal_type in (39, 40):
            return "SEI"
        if is_vcl(nal.nal_type):
            return f"Slice ({nal.nal_type_name})"
        return nal.nal_type_name
