"""Parse HEVC slice segment headers from VCL NAL unit RBSP payloads.

Implements the syntax element parsing defined in ITU-T H.265 §7.3.6.1.
Only the fields needed by the visualizer are parsed.
"""

from __future__ import annotations

from backend.bitstream_reader import BitstreamReader
from model.parameter_sets import PPS, SPS
from model.slice import ShortTermRefPicSet, SliceHeader


def parse_slice_header(
    rbsp: bytes,
    sps: SPS,
    pps: PPS,
    nal_type: int,
) -> SliceHeader:
    """Parse a slice segment header (H.265 §7.3.6.1).

    Args:
        rbsp: RBSP payload of the VCL NAL unit (after NAL header).
        sps: The active SPS.
        pps: The active PPS.
        nal_type: NAL unit type (determines IRAP vs non-IRAP parsing).
    """
    reader = BitstreamReader(rbsp)

    first_slice_segment_in_pic_flag = reader.read_bool()

    no_output_of_prior_pics_flag = False
    is_irap = 16 <= nal_type <= 23
    if is_irap:
        no_output_of_prior_pics_flag = reader.read_bool()

    slice_pic_parameter_set_id = reader.read_ue()

    slice_segment_address = 0
    if not first_slice_segment_in_pic_flag:
        if pps.dependent_slice_segments_enabled_flag:
            reader.read_bit()  # dependent_slice_segment_flag
        min_cb_log2 = sps.log2_min_luma_coding_block_size_minus3 + 3
        max_cb_log2 = min_cb_log2 + sps.log2_diff_max_min_luma_coding_block_size
        ctu_size = 1 << max_cb_log2
        pic_w = sps.pic_width_in_luma_samples
        pic_h = sps.pic_height_in_luma_samples
        num_ctus = ((pic_w + ctu_size - 1) // ctu_size) * (
            (pic_h + ctu_size - 1) // ctu_size
        )
        import math
        addr_bits = max(1, math.ceil(math.log2(num_ctus))) if num_ctus > 1 else 1
        slice_segment_address = reader.read_u(addr_bits)

    if not first_slice_segment_in_pic_flag and pps.dependent_slice_segments_enabled_flag:
        return SliceHeader(
            first_slice_segment_in_pic_flag=first_slice_segment_in_pic_flag,
            no_output_of_prior_pics_flag=no_output_of_prior_pics_flag,
            slice_pic_parameter_set_id=slice_pic_parameter_set_id,
            slice_segment_address=slice_segment_address,
        )

    for _ in range(pps.num_extra_slice_header_bits):
        reader.read_bit()  # slice_reserved_flag[i]

    slice_type = reader.read_ue()

    if pps.output_flag_present_flag:
        reader.read_bit()  # pic_output_flag

    if sps.chroma_format_idc == 3 and False:  # separate_colour_plane_flag
        reader.read_u(2)  # colour_plane_id

    poc_lsb_bits = sps.log2_max_pic_order_cnt_lsb_minus4 + 4
    slice_pic_order_cnt_lsb = reader.read_u(poc_lsb_bits)

    short_term_ref_pic_set_sps_flag = False
    short_term_ref_pic_set_idx: int | None = None
    short_term_ref_pic_set: ShortTermRefPicSet | None = None

    if not is_irap:
        short_term_ref_pic_set_sps_flag = reader.read_bit()

        if not short_term_ref_pic_set_sps_flag:
            short_term_ref_pic_set = _parse_short_term_ref_pic_set(
                reader, sps.num_short_term_ref_pic_sets,
                sps.num_short_term_ref_pic_sets, sps.short_term_ref_pic_sets
            )
        elif sps.num_short_term_ref_pic_sets > 1:
            idx_bits = max(1, _bit_length(sps.num_short_term_ref_pic_sets))
            short_term_ref_pic_set_idx = reader.read_u(idx_bits)
            if short_term_ref_pic_set_idx < len(sps.short_term_ref_pic_sets):
                short_term_ref_pic_set = sps.short_term_ref_pic_sets[short_term_ref_pic_set_idx]

    # num_ref_idx_active_override
    num_ref_idx_l0_active_minus1 = pps.num_ref_idx_l0_default_active_minus1
    num_ref_idx_l1_active_minus1 = pps.num_ref_idx_l1_default_active_minus1
    num_ref_idx_active_override_flag = False

    if slice_type == 0:  # B slice
        num_ref_idx_active_override_flag = reader.read_bit()
        if num_ref_idx_active_override_flag:
            num_ref_idx_l0_active_minus1 = reader.read_ue()
            num_ref_idx_l1_active_minus1 = reader.read_ue()
    elif slice_type == 1:  # P slice
        num_ref_idx_active_override_flag = reader.read_bit()
        if num_ref_idx_active_override_flag:
            num_ref_idx_l0_active_minus1 = reader.read_ue()

    return SliceHeader(
        first_slice_segment_in_pic_flag=first_slice_segment_in_pic_flag,
        no_output_of_prior_pics_flag=no_output_of_prior_pics_flag,
        slice_pic_parameter_set_id=slice_pic_parameter_set_id,
        slice_type=slice_type,
        slice_pic_order_cnt_lsb=slice_pic_order_cnt_lsb,
        short_term_ref_pic_set_sps_flag=short_term_ref_pic_set_sps_flag,
        short_term_ref_pic_set_idx=short_term_ref_pic_set_idx,
        short_term_ref_pic_set=short_term_ref_pic_set,
        num_ref_idx_active_override_flag=num_ref_idx_active_override_flag,
        num_ref_idx_l0_active_minus1=num_ref_idx_l0_active_minus1,
        num_ref_idx_l1_active_minus1=num_ref_idx_l1_active_minus1,
        slice_segment_address=slice_segment_address,
    )


def _parse_short_term_ref_pic_set(
    reader: BitstreamReader,
    st_rps_idx: int,
    num_short_term_ref_pic_sets: int,
    prev_sets: list[ShortTermRefPicSet],
) -> ShortTermRefPicSet:
    """Parse short_term_ref_pic_set() — same as in param_set_parser."""
    from backend.param_set_parser import _parse_short_term_ref_pic_set as _parse
    return _parse(reader, st_rps_idx, num_short_term_ref_pic_sets, prev_sets)


def _bit_length(n: int) -> int:
    """Number of bits needed to represent n-1 (for ceiling(log2(n)))."""
    if n <= 1:
        return 1
    bits = 0
    v = n - 1
    while v > 0:
        bits += 1
        v >>= 1
    return bits
