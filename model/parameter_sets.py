from __future__ import annotations

from dataclasses import dataclass, field

from model.slice import ShortTermRefPicSet


@dataclass
class ProfileTierLevel:
    profile_space: int = 0
    tier: int = 0
    profile_idc: int = 0
    level_idc: int = 0


@dataclass
class VPS:
    vps_id: int = 0
    vps_max_layers: int = 0
    vps_max_sub_layers: int = 0
    vps_temporal_id_nesting_flag: bool = False
    profile_tier_level: ProfileTierLevel = field(default_factory=ProfileTierLevel)
    vps_max_layer_id: int = 0
    vps_num_layer_sets: int = 0


@dataclass
class SPS:
    sps_id: int = 0
    vps_id: int = 0
    chroma_format_idc: int = 1
    pic_width_in_luma_samples: int = 0
    pic_height_in_luma_samples: int = 0
    conformance_window_flag: bool = False
    bit_depth_luma_minus8: int = 0
    bit_depth_chroma_minus8: int = 0
    log2_max_pic_order_cnt_lsb_minus4: int = 0
    log2_min_luma_coding_block_size_minus3: int = 0
    log2_diff_max_min_luma_coding_block_size: int = 0
    num_short_term_ref_pic_sets: int = 0
    short_term_ref_pic_sets: list[ShortTermRefPicSet] = field(default_factory=list)

    @property
    def bit_depth_luma(self) -> int:
        return self.bit_depth_luma_minus8 + 8

    @property
    def bit_depth_chroma(self) -> int:
        return self.bit_depth_chroma_minus8 + 8

    @property
    def ctu_size(self) -> int:
        min_cb_log2 = self.log2_min_luma_coding_block_size_minus3 + 3
        max_cb_log2 = min_cb_log2 + self.log2_diff_max_min_luma_coding_block_size
        return 1 << max_cb_log2


@dataclass
class PPS:
    pps_id: int = 0
    sps_id: int = 0
    dependent_slice_segments_enabled_flag: bool = False
    output_flag_present_flag: bool = False
    num_extra_slice_header_bits: int = 0
    sign_data_hiding_enabled_flag: bool = False
    cabac_init_present_flag: bool = False
    num_ref_idx_l0_default_active_minus1: int = 0
    num_ref_idx_l1_default_active_minus1: int = 0
    init_qp_minus26: int = 0
    constrained_intra_pred_flag: bool = False
    transform_skip_enabled_flag: bool = False
    cu_qp_delta_enabled_flag: bool = False
