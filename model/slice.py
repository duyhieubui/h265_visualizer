from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SliceHeader:
    first_slice_segment_in_pic_flag: bool = False
    no_output_of_prior_pics_flag: bool = False
    slice_pic_parameter_set_id: int = 0
    slice_type: int = 0

    @property
    def slice_type_name(self) -> str:
        return {0: "B", 1: "P", 2: "I"}.get(self.slice_type, "UNKNOWN")

    slice_pic_order_cnt_lsb: int = 0
    short_term_ref_pic_set_sps_flag: bool = False
    short_term_ref_pic_set_idx: int | None = None
    num_ref_idx_active_override_flag: bool = False
    num_ref_idx_l0_active_minus1: int = 0
    num_ref_idx_l1_active_minus1: int = 0
    slice_qp_delta: int = 0
    slice_segment_address: int = 0


SLICE_TYPE_NAMES = {0: "B", 1: "P", 2: "I"}
