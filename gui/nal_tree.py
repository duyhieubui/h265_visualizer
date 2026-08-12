from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QStandardItem, QStandardItemModel

from model.bitstream import Bitstream
from model.cu import CU
from model.nal import NalUnit, is_vcl
from model.picture import Picture


class NalTreeModel(QStandardItemModel):
    """Tree model for displaying NAL units grouped by type.

    When a Picture is set, VCL NAL entries show the coding hierarchy:
    Slice -> CTU -> CU -> PU/TU (spec section 6).

    VPS/SPS/PPS NAL entries show parsed syntax fields as children.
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

                if nal.nal_type == 32:
                    self._add_vps_syntax(name_item, nal)
                elif nal.nal_type == 33:
                    self._add_sps_syntax(name_item, nal)
                elif nal.nal_type == 34:
                    self._add_pps_syntax(name_item, nal)

                if is_vcl(nal.nal_type) and self._picture is not None:
                    if vcl_index == self._current_frame:
                        self._add_coding_tree(name_item, vcl_index)
                    vcl_index += 1

    def _add_vps_syntax(self, parent_item: QStandardItem, nal: NalUnit) -> None:
        try:
            from backend.param_set_parser import parse_vps
            vps = parse_vps(nal.payload)
        except Exception:
            return
        self._add_field(parent_item, "vps_id", str(vps.vps_id))
        self._add_field(parent_item, "vps_max_layers", str(vps.vps_max_layers))
        self._add_field(parent_item, "vps_max_sub_layers", str(vps.vps_max_sub_layers))
        self._add_field(parent_item, "temporal_id_nesting", str(vps.vps_temporal_id_nesting_flag))
        ptl = vps.profile_tier_level
        self._add_field(parent_item, "profile_idc", str(ptl.profile_idc))
        self._add_field(parent_item, "level_idc", str(ptl.level_idc))
        self._add_field(parent_item, "vps_max_layer_id", str(vps.vps_max_layer_id))
        self._add_field(parent_item, "vps_num_layer_sets", str(vps.vps_num_layer_sets))

    def _add_sps_syntax(self, parent_item: QStandardItem, nal: NalUnit) -> None:
        try:
            from backend.param_set_parser import parse_sps
            sps = parse_sps(nal.payload)
        except Exception:
            return
        self._add_field(parent_item, "sps_id", str(sps.sps_id))
        self._add_field(parent_item, "vps_id", str(sps.vps_id))
        self._add_field(parent_item, "chroma_format_idc", str(sps.chroma_format_idc))
        self._add_field(parent_item, "pic_width", str(sps.pic_width_in_luma_samples))
        self._add_field(parent_item, "pic_height", str(sps.pic_height_in_luma_samples))
        self._add_field(parent_item, "conformance_window", str(sps.conformance_window_flag))
        self._add_field(parent_item, "bit_depth_luma", str(sps.bit_depth_luma))
        self._add_field(parent_item, "bit_depth_chroma", str(sps.bit_depth_chroma))
        self._add_field(parent_item, "log2_max_poc_lsb_minus4", str(sps.log2_max_pic_order_cnt_lsb_minus4))
        self._add_field(parent_item, "min_cb_log2_size_minus3", str(sps.log2_min_luma_coding_block_size_minus3))
        self._add_field(parent_item, "log2_diff_max_min_cb", str(sps.log2_diff_max_min_luma_coding_block_size))
        self._add_field(parent_item, "ctu_size", str(sps.ctu_size))
        self._add_field(parent_item, "num_short_term_ref_pic_sets", str(sps.num_short_term_ref_pic_sets))

    def _add_pps_syntax(self, parent_item: QStandardItem, nal: NalUnit) -> None:
        try:
            from backend.param_set_parser import parse_pps
            pps = parse_pps(nal.payload)
        except Exception:
            return
        self._add_field(parent_item, "pps_id", str(pps.pps_id))
        self._add_field(parent_item, "sps_id", str(pps.sps_id))
        self._add_field(parent_item, "dependent_slice_segments", str(pps.dependent_slice_segments_enabled_flag))
        self._add_field(parent_item, "output_flag_present", str(pps.output_flag_present_flag))
        self._add_field(parent_item, "sign_data_hiding", str(pps.sign_data_hiding_enabled_flag))
        self._add_field(parent_item, "cabac_init_present", str(pps.cabac_init_present_flag))
        self._add_field(parent_item, "num_ref_idx_l0_default", str(pps.num_ref_idx_l0_default_active_minus1 + 1))
        self._add_field(parent_item, "num_ref_idx_l1_default", str(pps.num_ref_idx_l1_default_active_minus1 + 1))
        self._add_field(parent_item, "init_qp", str(pps.init_qp_minus26 + 26))
        self._add_field(parent_item, "constrained_intra_pred", str(pps.constrained_intra_pred_flag))
        self._add_field(parent_item, "transform_skip_enabled", str(pps.transform_skip_enabled_flag))
        self._add_field(parent_item, "cu_qp_delta_enabled", str(pps.cu_qp_delta_enabled_flag))

    def _add_field(self, parent_item: QStandardItem, name: str, value: str) -> None:
        field_item = QStandardItem(f"{name}: {value}")
        field_item.setEditable(False)
        parent_item.appendRow([field_item, _item(value), _blank(), _blank()])

    def _add_coding_tree(self, parent_item: QStandardItem, frame_index: int) -> None:
        """Add CTU/CU/PU/TU hierarchy under a VCL NAL item."""
        if self._picture is None:
            return

        slice_item = QStandardItem("Slice 0")
        slice_item.setEditable(False)
        slice_item.setData(("slice", 0), Qt.ItemDataRole.UserRole)
        parent_item.appendRow([
            slice_item,
            _item(self._picture.slice_type),
            _item(f"POC={self._picture.poc}"),
            _blank(),
        ])

        for ctu in self._picture.ctus:
            ctu_item = QStandardItem(
                f"CTU ({ctu.x},{ctu.y}) {ctu.width}x{ctu.height}"
            )
            ctu_item.setEditable(False)
            ctu_item.setData(("ctu", ctu.x, ctu.y, ctu.width, ctu.height), Qt.ItemDataRole.UserRole)
            slice_item.appendRow([
                ctu_item,
                _item(str(ctu.address)),
                _item(f"{ctu.x},{ctu.y}"),
                _item(f"{ctu.width}x{ctu.height}"),
            ])

            for cu in ctu.cus:
                self._add_cu(ctu_item, cu)

    def _add_cu(self, parent_item: QStandardItem, cu: CU) -> None:
        """Add a CU to the tree.

        If the CU has no PU/TU (i.e. it was split into smaller CUs),
        its children are promoted to the parent level to avoid
        CU->CU->CU nesting chains.
        """
        if not cu.pus and not cu.tus and cu.children:
            for child in cu.children:
                self._add_cu(parent_item, child)
            return

        label = f"CU ({cu.x},{cu.y}) {cu.width}x{cu.height} {cu.pred_mode}"
        cu_item = QStandardItem(label)
        cu_item.setEditable(False)
        cu_item.setData(("cu", cu.x, cu.y, cu.width, cu.height), Qt.ItemDataRole.UserRole)
        parent_item.appendRow([
            cu_item,
            _item(f"QP{cu.qp}"),
            _item(f"{cu.x},{cu.y}"),
            _item(f"{cu.width}x{cu.height}"),
        ])

        for pu in cu.pus:
            pu_label = f"PU ({pu.x},{pu.y}) {pu.width}x{pu.height} {pu.pred_mode}"
            pu_item = QStandardItem(pu_label)
            pu_item.setEditable(False)
            pu_item.setData(("pu", pu.x, pu.y, pu.width, pu.height), Qt.ItemDataRole.UserRole)
            inter = ""
            if pu.inter_dir is not None:
                inter = f"L{pu.inter_dir}"
            cu_item.appendRow([
                pu_item,
                _item(inter),
                _item(f"{pu.x},{pu.y}"),
                _item(f"{pu.width}x{pu.height}"),
            ])

        for tu in cu.tus:
            tu_label = f"TU ({tu.x},{tu.y}) {tu.width}x{tu.height} cbf={tu.cbf_y}"
            tu_item = QStandardItem(tu_label)
            tu_item.setEditable(False)
            tu_item.setData(("tu", tu.x, tu.y, tu.width, tu.height), Qt.ItemDataRole.UserRole)
            cbf = f"Y{tu.cbf_y}C{tu.cbf_cb}Cr{tu.cbf_cr}"
            cu_item.appendRow([
                tu_item,
                _item(cbf),
                _item(f"{tu.x},{tu.y}"),
                _item(f"{tu.width}x{tu.height}"),
            ])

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


def _item(text: str) -> QStandardItem:
    item = QStandardItem(text)
    item.setEditable(False)
    return item
