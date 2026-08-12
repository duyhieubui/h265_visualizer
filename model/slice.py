from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ShortTermRefPicSet:
    """A short-term reference picture set (H.265 §7.4.8)."""
    num_negative_pics: int = 0
    num_positive_pics: int = 0
    delta_poc_s0: list[int] = field(default_factory=list)
    used_by_curr_pic_s0: list[bool] = field(default_factory=list)
    delta_poc_s1: list[int] = field(default_factory=list)
    used_by_curr_pic_s1: list[bool] = field(default_factory=list)

    def get_ref_pocs(self, current_poc: int) -> list[int]:
        """Return the POCs of all reference pictures in this set."""
        pocs: list[int] = []
        cumulative = 0
        for d in self.delta_poc_s0:
            cumulative += d
            pocs.append(current_poc + cumulative)
        cumulative = 0
        for d in self.delta_poc_s1:
            cumulative += d
            pocs.append(current_poc + cumulative)
        return pocs

    def get_used_ref_pocs(self, current_poc: int) -> list[int]:
        """Return POCs of reference pictures used by the current picture."""
        pocs: list[int] = []
        cumulative = 0
        for d, used in zip(self.delta_poc_s0, self.used_by_curr_pic_s0):
            cumulative += d
            if used:
                pocs.append(current_poc + cumulative)
        cumulative = 0
        for d, used in zip(self.delta_poc_s1, self.used_by_curr_pic_s1):
            cumulative += d
            if used:
                pocs.append(current_poc + cumulative)
        return pocs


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
    short_term_ref_pic_set: ShortTermRefPicSet | None = None
    num_ref_idx_active_override_flag: bool = False
    num_ref_idx_l0_active_minus1: int = 0
    num_ref_idx_l1_active_minus1: int = 0
    slice_qp_delta: int = 0
    slice_segment_address: int = 0

    @property
    def poc(self) -> int:
        """POC = slice_pic_order_cnt_lsb (lower bits; full POC needs prevPicOrderCntMsb)."""
        return self.slice_pic_order_cnt_lsb

    def get_ref_pocs_l0(self, current_poc: int) -> list[int]:
        """Return POCs of L0 reference pictures (negative delta POCs, used by curr pic)."""
        if self.short_term_ref_pic_set is None:
            return []
        rps = self.short_term_ref_pic_set
        result: list[int] = []
        cumulative = 0
        for d, used in zip(rps.delta_poc_s0, rps.used_by_curr_pic_s0):
            cumulative += d
            if used:
                result.append(current_poc + cumulative)
        return result[: self.num_ref_idx_l0_active_minus1 + 1]

    def get_ref_pocs_l1(self, current_poc: int) -> list[int]:
        """Return POCs of L1 reference pictures (positive delta POCs, used by curr pic)."""
        if self.short_term_ref_pic_set is None:
            return []
        rps = self.short_term_ref_pic_set
        result: list[int] = []
        cumulative = 0
        for d, used in zip(rps.delta_poc_s1, rps.used_by_curr_pic_s1):
            cumulative += d
            if used:
                result.append(current_poc + cumulative)
        return result[: self.num_ref_idx_l1_active_minus1 + 1]


SLICE_TYPE_NAMES = {0: "B", 1: "P", 2: "I"}
