"""Parse HEVC VPS, SPS, and PPS from NAL unit RBSP payloads.

Implements the syntax element parsing defined in ITU-T H.265 §7.3.2:
  - profile_tier_level (§7.3.3)
  - VPS (§7.3.2.1)
  - SPS (§7.3.2.2)
  - PPS (§7.3.2.3)

Only the fields needed by the visualizer are parsed; unknown extensions
are skipped.
"""

from __future__ import annotations

from backend.bitstream_reader import BitstreamReader
from model.parameter_sets import PPS, SPS, VPS, ProfileTierLevel
from model.slice import ShortTermRefPicSet


def _parse_profile_tier_level(
    reader: BitstreamReader, max_sub_layers_minus1: int
) -> ProfileTierLevel:
    """Parse profile_tier_level (H.265 §7.3.3)."""
    profile_space = reader.read_u(2)
    tier = reader.read_u(1)
    profile_idc = reader.read_u(5)

    # general_profile_compatibility_flag[0..31]
    compatibility_flags = [reader.read_bit() for _ in range(32)]

    # general_progressive_source_flag, general_interlaced_source_flag,
    # general_non_packed_constraint_flag, general_frame_only_constraint_flag
    reader.skip_bits(4)

    # Remaining constraint/reserved/inbld bits depend on profile (H.265 §7.3.3):
    #   RExt (profile_idc 4/5 or compat flag 4/5): 8 flags + 34 reserved + 1 inbld = 43
    #   Main10 (profile_idc 2): 7 + 1 + 35 reserved + 1 inbld = 44
    #   Main/other: 43 reserved + 1 inbld = 44
    is_rext = (
        profile_idc in (4, 5)
        or compatibility_flags[4]
        or compatibility_flags[5]
    )
    remaining_bits = 43 if is_rext else 44
    reader.skip_bits(remaining_bits)

    # general_level_idc
    level_idc = reader.read_u(8)

    # sub_layer_profile / level info
    sub_layer_flags = []
    for i in range(max_sub_layers_minus1):
        sub_layer_profile_present = reader.read_bit()
        sub_layer_level_present = reader.read_bit()
        sub_layer_flags.append((sub_layer_profile_present, sub_layer_level_present))

    if max_sub_layers_minus1 > 0:
        for i in range(max_sub_layers_minus1, 8):
            reader.skip_bits(2)  # reserved_zero_2bits

    for i in range(max_sub_layers_minus1):
        sl_profile_present, sl_level_present = sub_layer_flags[i]
        if sl_profile_present:
            _skip_sub_layer_profile(reader)
        if sl_level_present:
            reader.read_u(8)  # sub_layer_level_idc

    return ProfileTierLevel(
        profile_space=profile_space,
        tier=tier,
        profile_idc=profile_idc,
        level_idc=level_idc,
    )


def _skip_sub_layer_profile(reader: BitstreamReader) -> None:
    """Skip sub_layer_profile() fields (H.265 §7.3.3)."""
    reader.skip_bits(2)   # sub_layer_profile_space
    reader.read_bit()     # sub_layer_tier_flag
    reader.read_u(5)      # sub_layer_profile_idc
    reader.skip_bits(32)  # sub_layer_profile_compatibility_flag
    reader.skip_bits(4)   # progressive/interlaced/non_packed/frame_only
    is_rext = False  # sub-layer RExt flags are rarely used; skip conservatively
    remaining_bits = 43 if is_rext else 44
    reader.skip_bits(remaining_bits)


def parse_vps(rbsp: bytes) -> VPS:
    """Parse a VPS RBSP payload (H.265 §7.3.2.1)."""
    reader = BitstreamReader(rbsp)

    vps_id = reader.read_u(4)
    vps_reserved_three_2bits = reader.read_u(2)
    vps_max_layers_minus1 = reader.read_u(6)
    vps_max_sub_layers_minus1 = reader.read_u(3)
    vps_temporal_id_nesting_flag = reader.read_bool()
    vps_reserved_0xffff_16bits = reader.read_u(16)

    ptl = _parse_profile_tier_level(reader, vps_max_sub_layers_minus1)

    vps_sub_layer_ordering_info_present_flag = reader.read_bit()
    start = 0 if vps_sub_layer_ordering_info_present_flag else vps_max_sub_layers_minus1
    for i in range(start, vps_max_sub_layers_minus1 + 1):
        reader.read_ue()  # vps_max_dec_pic_buffering_minus1
        reader.read_ue()  # vps_max_num_reorder_pics
        reader.read_ue()  # vps_max_latency_increase_plus1

    vps_max_layer_id = reader.read_u(6)
    vps_num_layer_sets_minus1 = reader.read_ue()

    return VPS(
        vps_id=vps_id,
        vps_max_layers=vps_max_layers_minus1 + 1,
        vps_max_sub_layers=vps_max_sub_layers_minus1 + 1,
        vps_temporal_id_nesting_flag=vps_temporal_id_nesting_flag,
        profile_tier_level=ptl,
        vps_max_layer_id=vps_max_layer_id,
        vps_num_layer_sets=vps_num_layer_sets_minus1 + 1 if vps_num_layer_sets_minus1 > 0 else 0,
    )


def parse_sps(rbsp: bytes) -> SPS:
    """Parse an SPS RBSP payload (H.265 §7.3.2.2).

    Extracts the fields needed by the visualizer:
    - sps_video_parameter_set_id
    - sps_max_sub_layers_minus1
    - chroma_format_idc
    - pic_width_in_luma_samples / pic_height_in_luma_samples
    - conformance window
    - bit_depth_luma / bit_depth_chroma
    - log2 coding block sizes (for CTU size)
    """
    reader = BitstreamReader(rbsp)

    sps_video_parameter_set_id = reader.read_u(4)
    sps_max_sub_layers_minus1 = reader.read_u(3)
    sps_temporal_id_nesting_flag = reader.read_bool()

    _parse_profile_tier_level(reader, sps_max_sub_layers_minus1)

    sps_seq_parameter_set_id = reader.read_ue()
    chroma_format_idc = reader.read_ue()

    if chroma_format_idc == 3:
        separate_colour_plane_flag = reader.read_bit()
    else:
        separate_colour_plane_flag = 0

    pic_width_in_luma_samples = reader.read_ue()
    pic_height_in_luma_samples = reader.read_ue()

    conformance_window_flag = reader.read_bool()
    conf_win_left_offset = 0
    conf_win_right_offset = 0
    conf_win_top_offset = 0
    conf_win_bottom_offset = 0
    if conformance_window_flag:
        conf_win_left_offset = reader.read_ue()
        conf_win_right_offset = reader.read_ue()
        conf_win_top_offset = reader.read_ue()
        conf_win_bottom_offset = reader.read_ue()

    bit_depth_luma_minus8 = reader.read_ue()
    bit_depth_chroma_minus8 = reader.read_ue()

    log2_max_pic_order_cnt_lsb_minus4 = reader.read_ue()

    sps_sub_layer_ordering_info_present_flag = reader.read_bit()
    start = 0 if sps_sub_layer_ordering_info_present_flag else sps_max_sub_layers_minus1
    for i in range(start, sps_max_sub_layers_minus1 + 1):
        reader.read_ue()  # sps_max_dec_pic_buffering_minus1
        reader.read_ue()  # sps_max_num_reorder_pics
        reader.read_ue()  # sps_max_latency_increase_plus1

    log2_min_luma_coding_block_size_minus3 = reader.read_ue()
    log2_diff_max_min_luma_coding_block_size = reader.read_ue()
    log2_min_luma_transform_block_size_minus2 = reader.read_ue()
    log2_diff_max_min_luma_transform_block_size = reader.read_ue()
    max_transform_hierarchy_depth_inter = reader.read_ue()
    max_transform_hierarchy_depth_intra = reader.read_ue()

    scaling_list_enabled_flag = reader.read_bit()
    if scaling_list_enabled_flag:
        sps_scaling_list_data_present_flag = reader.read_bit()
        if sps_scaling_list_data_present_flag:
            _skip_scaling_list_data(reader)

    amp_enabled_flag = reader.read_bit()
    sample_adaptive_offset_enabled_flag = reader.read_bit()

    pcm_enabled_flag = reader.read_bit()
    if pcm_enabled_flag:
        pcm_sample_bit_depth_luma_minus1 = reader.read_u(4)
        pcm_sample_bit_depth_chroma_minus1 = reader.read_u(4)
        log2_min_pcm_luma_coding_block_size_minus3 = reader.read_ue()
        log2_diff_max_min_pcm_luma_coding_block_size = reader.read_ue()
        pcm_loop_filter_disabled_flag = reader.read_bit()

    num_short_term_ref_pic_sets = reader.read_ue()
    st_rps_list: list[ShortTermRefPicSet] = []
    for i in range(num_short_term_ref_pic_sets):
        st_rps = _parse_short_term_ref_pic_set(reader, i, num_short_term_ref_pic_sets, st_rps_list)
        st_rps_list.append(st_rps)

    return SPS(
        sps_id=sps_seq_parameter_set_id,
        vps_id=sps_video_parameter_set_id,
        chroma_format_idc=chroma_format_idc,
        pic_width_in_luma_samples=pic_width_in_luma_samples,
        pic_height_in_luma_samples=pic_height_in_luma_samples,
        conformance_window_flag=conformance_window_flag,
        bit_depth_luma_minus8=bit_depth_luma_minus8,
        bit_depth_chroma_minus8=bit_depth_chroma_minus8,
        log2_max_pic_order_cnt_lsb_minus4=log2_max_pic_order_cnt_lsb_minus4,
        log2_min_luma_coding_block_size_minus3=log2_min_luma_coding_block_size_minus3,
        log2_diff_max_min_luma_coding_block_size=log2_diff_max_min_luma_coding_block_size,
        num_short_term_ref_pic_sets=num_short_term_ref_pic_sets,
        short_term_ref_pic_sets=st_rps_list,
    )


def _skip_scaling_list_data(reader: BitstreamReader) -> None:
    """Skip scaling_list_data() syntax (H.265 §7.3.4)."""
    for size_id in range(4):
        for matrix_id in range(6):
            if size_id == 3:
                matrix_id = 2 * matrix_id
                if matrix_id >= 6:
                    break
            scaling_list_dc_coef = reader.read_se()
            num_coeffs = min(16, (1 << (4 + size_id)))
            for i in range(num_coeffs):
                reader.read_se()


def _parse_short_term_ref_pic_set(
    reader: BitstreamReader,
    st_rps_idx: int,
    num_short_term_ref_pic_sets: int,
    prev_sets: list[ShortTermRefPicSet],
) -> ShortTermRefPicSet:
    """Parse short_term_ref_pic_set() syntax (H.265 §7.4.8)."""
    inter_ref_pic_set_prediction_flag = False
    if st_rps_idx != 0:
        inter_ref_pic_set_prediction_flag = reader.read_bit()

    if inter_ref_pic_set_prediction_flag:
        delta_idx = 0
        if st_rps_idx == num_short_term_ref_pic_sets:
            delta_idx = reader.read_ue() + 1
        else:
            delta_idx = 1

        ref_idx = st_rps_idx - delta_idx
        ref_set = prev_sets[ref_idx]
        delta_rps_sign = reader.read_bit()
        abs_delta_rps_minus1 = reader.read_ue()
        delta_rps = (1 - 2 * delta_rps_sign) * (abs_delta_rps_minus1 + 1)

        num_prev = ref_set.num_negative_pics + ref_set.num_positive_pics
        result = ShortTermRefPicSet()
        all_delta_pocs: list[int] = []

        for j in range(num_prev + 1):
            used_by_curr_pic_flag = reader.read_bit()
            use_delta_flag = True
            if st_rps_idx != num_short_term_ref_pic_sets:
                use_delta_flag = reader.read_bit()

            if used_by_curr_pic_flag and use_delta_flag:
                dprp = reader.read_ue() + 1
                poc = (j - 1) + dprp * delta_rps
                all_delta_pocs.append(poc)

        for d in all_delta_pocs:
            if d < 0:
                result.delta_poc_s0.append(d)
                result.used_by_curr_pic_s0.append(True)
            else:
                result.delta_poc_s1.append(d)
                result.used_by_curr_pic_s1.append(True)

        result.num_negative_pics = len(result.delta_poc_s0)
        result.num_positive_pics = len(result.delta_poc_s1)
        return result

    num_negative_pics = reader.read_ue()
    num_positive_pics = reader.read_ue()

    delta_poc_s0 = []
    used_by_curr_pic_s0 = []
    for _ in range(num_negative_pics):
        d = reader.read_ue() + 1
        used = reader.read_bit()
        delta_poc_s0.append(-d)
        used_by_curr_pic_s0.append(used)

    delta_poc_s1 = []
    used_by_curr_pic_s1 = []
    for _ in range(num_positive_pics):
        d = reader.read_ue() + 1
        used = reader.read_bit()
        delta_poc_s1.append(d)
        used_by_curr_pic_s1.append(used)

    return ShortTermRefPicSet(
        num_negative_pics=num_negative_pics,
        num_positive_pics=num_positive_pics,
        delta_poc_s0=delta_poc_s0,
        used_by_curr_pic_s0=used_by_curr_pic_s0,
        delta_poc_s1=delta_poc_s1,
        used_by_curr_pic_s1=used_by_curr_pic_s1,
    )


def parse_pps(rbsp: bytes) -> PPS:
    """Parse a PPS RBSP payload (H.265 §7.3.2.3).

    Extracts the fields needed by the visualizer.
    """
    reader = BitstreamReader(rbsp)

    pps_pic_parameter_set_id = reader.read_ue()
    pps_seq_parameter_set_id = reader.read_ue()
    dependent_slice_segments_enabled_flag = reader.read_bool()
    output_flag_present_flag = reader.read_bool()
    num_extra_slice_header_bits = reader.read_u(3)
    sign_data_hiding_enabled_flag = reader.read_bool()
    cabac_init_present_flag = reader.read_bool()

    num_ref_idx_l0_default_active_minus1 = reader.read_ue()
    num_ref_idx_l1_default_active_minus1 = reader.read_ue()

    init_qp_minus26 = reader.read_se()
    constrained_intra_pred_flag = reader.read_bool()
    transform_skip_enabled_flag = reader.read_bool()
    cu_qp_delta_enabled_flag = reader.read_bool()

    if cu_qp_delta_enabled_flag:
        diff_cu_qp_delta_depth = reader.read_ue()

    pps_cb_qp_offset = reader.read_se()
    pps_cr_qp_offset = reader.read_se()
    pps_slice_chroma_qp_offsets_present_flag = reader.read_bit()

    return PPS(
        pps_id=pps_pic_parameter_set_id,
        sps_id=pps_seq_parameter_set_id,
        dependent_slice_segments_enabled_flag=dependent_slice_segments_enabled_flag,
        output_flag_present_flag=output_flag_present_flag,
        num_extra_slice_header_bits=num_extra_slice_header_bits,
        sign_data_hiding_enabled_flag=sign_data_hiding_enabled_flag,
        cabac_init_present_flag=cabac_init_present_flag,
        num_ref_idx_l0_default_active_minus1=num_ref_idx_l0_default_active_minus1,
        num_ref_idx_l1_default_active_minus1=num_ref_idx_l1_default_active_minus1,
        init_qp_minus26=init_qp_minus26,
        constrained_intra_pred_flag=constrained_intra_pred_flag,
        transform_skip_enabled_flag=transform_skip_enabled_flag,
        cu_qp_delta_enabled_flag=cu_qp_delta_enabled_flag,
    )
