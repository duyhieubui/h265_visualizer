from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QAbstractItemModel, QModelIndex, Qt
from PyQt6.QtGui import QStandardItem, QStandardItemModel

from model.bitstream import Bitstream
from model.ctu import CTU
from model.cu import CU
from model.nal import NalUnit, is_vcl
from model.picture import Picture


class NalTreeModel(QStandardItemModel):
    """Tree model for displaying NAL units grouped by type.

    When a Picture is set, VCL NAL entries show the coding hierarchy:
    Slice → CTU → CU → PU/TU (spec §6).
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setHorizontalHeaderLabels(["NAL Unit", "Type", "Offset", "Size"])
        self._bitstream: Bitstream | None = None
        self._picture: Picture | None = None
        self._current_frame: int = 0

    def set_bitstream(self, bitstream: Bitstream) -> None:
        self._bitstream = bitstream
        self._rebuild()

    def set_picture(self, picture: Picture | None, frame_index: int = 0) -> None:
        self._picture = picture
        self._current_frame = frame_index
        self._rebuild()

    def _rebuild(self) -> None:
        self.clear()
        self.setHorizontalHeaderLabels(["NAL Unit", "Type", "Offset", "Size"])
        if not self._bitstream:
            return
        self._populate()

    def _populate(self) -> None:
        root = self.invisibleRootItem()

        groups: dict[str, list[NalUnit]] = {}
        for nal in self._bitstream.nal_units:
            group = self._group_name(nal)
            groups.setdefault(group, []).append(nal)

        vcl_index = 0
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

                if is_vcl(nal.nal_type) and self._picture is not None:
                    if vcl_index == self._current_frame:
                        self._add_coding_tree(name_item, vcl_index)
                    vcl_index += 1

    def _add_coding_tree(self, parent_item: QStandardItem, frame_index: int) -> None:
        """Add CTU/CU/PU/TU hierarchy under a VCL NAL item."""
        if self._picture is None:
            return

        slice_item = QStandardItem("Slice 0")
        slice_item.setEditable(False)
        slice_item.setData(("slice", 0), Qt.ItemDataRole.UserRole)
        parent_item.appendRow([slice_item, _blank(), _blank(), _blank()])

        for ctu in self._picture.ctus:
            ctu_item = QStandardItem(
                f"CTU ({ctu.x},{ctu.y}) {ctu.width}x{ctu.height}"
            )
            ctu_item.setEditable(False)
            ctu_item.setData(("ctu", ctu.x, ctu.y, ctu.width, ctu.height), Qt.ItemDataRole.UserRole)
            slice_item.appendRow([ctu_item, _blank(), _blank(), _blank()])

            for cu in ctu.cus:
                self._add_cu(ctu_item, cu)

    def _add_cu(self, parent_item: QStandardItem, cu: CU) -> None:
        label = f"CU ({cu.x},{cu.y}) {cu.width}x{cu.height} d{cu.depth} {cu.pred_mode}"
        cu_item = QStandardItem(label)
        cu_item.setEditable(False)
        cu_item.setData(("cu", cu.x, cu.y, cu.width, cu.height), Qt.ItemDataRole.UserRole)
        parent_item.appendRow([cu_item, _blank(), _blank(), _blank()])

        for pu in cu.pus:
            pu_label = f"PU ({pu.x},{pu.y}) {pu.width}x{pu.height} {pu.pred_mode}"
            pu_item = QStandardItem(pu_label)
            pu_item.setEditable(False)
            pu_item.setData(("pu", pu.x, pu.y, pu.width, pu.height), Qt.ItemDataRole.UserRole)
            cu_item.appendRow([pu_item, _blank(), _blank(), _blank()])

        for tu in cu.tus:
            tu_label = f"TU ({tu.x},{tu.y}) {tu.width}x{tu.height} cbf={tu.cbf_y}"
            tu_item = QStandardItem(tu_label)
            tu_item.setEditable(False)
            tu_item.setData(("tu", tu.x, tu.y, tu.width, tu.height), Qt.ItemDataRole.UserRole)
            cu_item.appendRow([tu_item, _blank(), _blank(), _blank()])

        for child in cu.children:
            self._add_cu(cu_item, child)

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


def _blank() -> QStandardItem:
    item = QStandardItem("")
    item.setEditable(False)
    return item
