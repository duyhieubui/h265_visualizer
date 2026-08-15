"""HM trace schema: defines the normalized trace format that HM emits and Python consumes.

This module defines the schema constants and conversion functions that map
HM-internal data into the generic trace format. The GUI never touches HM
internals directly — it only sees the normalized trace records defined here.

Schema versioning:
  - Each trace record carries a schema_version field for forward compatibility.
  - The TraceWriter on the HM side must emit records matching this schema.
  - The Python side validates schema_version on read.

Record hierarchy (msgpack dict keys):
  Header:
    magic, version, hm_version, mode, bitstream_hash,
    width, height, bit_depth, chroma_format, creation_date

  Picture:
    poc, temporal_id, slice_type, nal_type, slice_index,
    ctus: [CTU]

  CTU:
    address, x, y, width, height,
    cus: [CU]

  CU:
    x, y, width, height, depth, qp,
    skip_flag, merge_flag, pred_mode,
    pus: [PU], tus: [TU],
    children: [CU]

  PU:
    x, y, width, height, pred_mode,
    inter_dir, ref_idx_l0, ref_idx_l1,
    mv_l0: {x_qpel, y_qpel},
    mv_l1: {x_qpel, y_qpel},
    intra_luma_mode, intra_chroma_mode,
    prediction_l0: ndarray, prediction_l1: ndarray, prediction_final: ndarray

  TU:
    x, y, width, height,
    cbf_y, cbf_cb, cbf_cr,
    coeff_y: ndarray, coeff_cb: ndarray, coeff_cr: ndarray,
    inverse_quant_y: ndarray,
    residual_y: ndarray

  ModeCandidate (encoder trace only):
    candidate_type, partition_mode, intra_mode,
    ref_idx, mv: {x_qpel, y_qpel}, mvp_idx,
    bits, distortion, sad, satd, lambda,
    rd_cost, candidate_rank, selected_flag

  IntraCandidate (encoder trace, spec §17):
    intra_mode, sad, satd, bits, lambda, rd_cost,
    candidate_rank, selected_flag,
    prediction: ndarray (luma predicted block for the mode)

  MvpCandidate (encoder trace, spec §16 "MVP candidate" / §21 AMVP):
    ref_list, ref_idx, mvp_idx,
    mv: {x_qpel, y_qpel}, template_cost,
    candidate_rank, selected_flag

  MotionCandidate (encoder trace, spec §21 motion search):
    ref_list, ref_idx, mv: {x_qpel, y_qpel}, cost,
    stage (0=integer, 1=fractional/final),
    candidate_rank, selected_flag

  RdoqData (encoder trace, spec §21 RDOQ):
    x, y, width, height, component, rdoq_applied, nnz, abs_sum
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from model.ctu import CTU
from model.cu import CU
from model.data_source import DataSource
from model.motion_vector import MotionVector
from model.picture import Picture
from model.pu import PU
from model.tu import TU

SCHEMA_VERSION = 1


def cu_to_trace_dict(cu: CU) -> dict[str, Any]:
    """Convert a CU model object to a trace-format dict."""
    d: dict[str, Any] = {
        "x": cu.x,
        "y": cu.y,
        "width": cu.width,
        "height": cu.height,
        "depth": cu.depth,
        "qp": cu.qp,
        "skip_flag": cu.skip_flag,
        "merge_flag": cu.merge_flag,
        "pred_mode": cu.pred_mode,
        "pus": [pu_to_trace_dict(pu) for pu in cu.pus],
        "tus": [tu_to_trace_dict(tu) for tu in cu.tus],
        "children": [cu_to_trace_dict(child) for child in cu.children],
        "mode_candidates": [
            mc.to_trace_dict() for mc in cu.mode_candidates
        ],
        "intra_candidates": [
            ic.to_trace_dict() for ic in cu.intra_candidates
        ],
        "mvp_candidates": [
            mc.to_trace_dict() for mc in cu.mvp_candidates
        ],
        "motion_candidates": [
            mc.to_trace_dict() for mc in cu.motion_candidates
        ],
        "rdoq_data": [
            rd.to_trace_dict() for rd in cu.rdoq_data
        ],
        "original_y": cu.original_y,
        "original_cb": cu.original_cb,
        "original_cr": cu.original_cr,
    }
    return d


def pu_to_trace_dict(pu: PU) -> dict[str, Any]:
    d: dict[str, Any] = {
        "x": pu.x,
        "y": pu.y,
        "width": pu.width,
        "height": pu.height,
        "pred_mode": pu.pred_mode,
        "inter_dir": pu.inter_dir,
        "ref_idx_l0": pu.ref_idx_l0,
        "ref_idx_l1": pu.ref_idx_l1,
        "mv_l0": (
            {"x_qpel": pu.mv_l0.x_qpel, "y_qpel": pu.mv_l0.y_qpel}
            if pu.mv_l0
            else None
        ),
        "mv_l1": (
            {"x_qpel": pu.mv_l1.x_qpel, "y_qpel": pu.mv_l1.y_qpel}
            if pu.mv_l1
            else None
        ),
        "intra_luma_mode": pu.intra_luma_mode,
        "intra_chroma_mode": pu.intra_chroma_mode,
        "prediction_l0": pu.prediction_l0,
        "prediction_l1": pu.prediction_l1,
        "prediction_final": pu.prediction_final,
    }
    return d


def tu_to_trace_dict(tu: TU) -> dict[str, Any]:
    d: dict[str, Any] = {
        "x": tu.x,
        "y": tu.y,
        "width": tu.width,
        "height": tu.height,
        "cbf_y": tu.cbf_y,
        "cbf_cb": tu.cbf_cb,
        "cbf_cr": tu.cbf_cr,
        "coeff_y": tu.coeff_y,
        "coeff_cb": tu.coeff_cb,
        "coeff_cr": tu.coeff_cr,
        "inverse_quant_y": tu.inverse_quant_y,
        "inverse_quant_cb": tu.inverse_quant_cb,
        "inverse_quant_cr": tu.inverse_quant_cr,
        "residual_y": tu.residual_y,
        "residual_cb": tu.residual_cb,
        "residual_cr": tu.residual_cr,
        "prediction_y": tu.prediction_y,
        "prediction_cb": tu.prediction_cb,
        "prediction_cr": tu.prediction_cr,
        "recon_y": tu.recon_y,
        "recon_cb": tu.recon_cb,
        "recon_cr": tu.recon_cr,
        "original_y": tu.original_y,
        "original_cb": tu.original_cb,
        "original_cr": tu.original_cr,
    }
    return d


def ctu_to_trace_dict(ctu: CTU) -> dict[str, Any]:
    return {
        "address": ctu.address,
        "x": ctu.x,
        "y": ctu.y,
        "width": ctu.width,
        "height": ctu.height,
        "cus": [cu_to_trace_dict(cu) for cu in ctu.cus],
    }


def picture_to_trace_dict(picture: Picture) -> dict[str, Any]:
    return {
        "poc": picture.poc,
        "temporal_id": picture.temporal_id,
        "slice_type": picture.slice_type,
        "nal_type": picture.nal_type,
        "slice_index": picture.slice_index,
        "width": picture.width,
        "height": picture.height,
        "bit_depth": picture.bit_depth,
        "ctus": [ctu_to_trace_dict(ctu) for ctu in picture.ctus],
        "reconstructed_y": picture.reconstructed_y,
        "reconstructed_cb": picture.reconstructed_cb,
        "reconstructed_cr": picture.reconstructed_cr,
    }


def trace_dict_to_cu(d: dict[str, Any], source: DataSource = DataSource.DECODER_TRACE) -> CU:
    from backend.hm_trace import (
        IntraCandidate,
        ModeCandidate,
        MotionCandidate,
        MvpCandidate,
        RdoqData,
    )
    return CU(
        x=d["x"],
        y=d["y"],
        width=d["width"],
        height=d["height"],
        depth=d.get("depth", 0),
        qp=d.get("qp", 0),
        skip_flag=d.get("skip_flag", False),
        merge_flag=d.get("merge_flag", False),
        pred_mode=d.get("pred_mode", "UNKNOWN"),
        pus=[trace_dict_to_pu(p, source) for p in d.get("pus", [])],
        tus=[trace_dict_to_tu(t, source) for t in d.get("tus", [])],
        children=[trace_dict_to_cu(c, source) for c in d.get("children", [])],
        mode_candidates=[
            ModeCandidate.from_trace_dict(mc)
            for mc in d.get("mode_candidates", [])
        ],
        intra_candidates=[
            IntraCandidate.from_trace_dict(ic)
            for ic in d.get("intra_candidates", [])
        ],
        mvp_candidates=[
            MvpCandidate.from_trace_dict(mc)
            for mc in d.get("mvp_candidates", [])
        ],
        motion_candidates=[
            MotionCandidate.from_trace_dict(mc)
            for mc in d.get("motion_candidates", [])
        ],
        rdoq_data=[
            RdoqData.from_trace_dict(rd)
            for rd in d.get("rdoq_data", [])
        ],
        original_y=d.get("original_y"),
        original_cb=d.get("original_cb"),
        original_cr=d.get("original_cr"),
        source=source,
    )


def trace_dict_to_pu(d: dict[str, Any], source: DataSource = DataSource.DECODER_TRACE) -> PU:
    mv_l0 = None
    mv_l1 = None
    if d.get("mv_l0"):
        mv_l0 = MotionVector(
            x_qpel=d["mv_l0"]["x_qpel"], y_qpel=d["mv_l0"]["y_qpel"]
        )
    if d.get("mv_l1"):
        mv_l1 = MotionVector(
            x_qpel=d["mv_l1"]["x_qpel"], y_qpel=d["mv_l1"]["y_qpel"]
        )
    return PU(
        x=d["x"],
        y=d["y"],
        width=d["width"],
        height=d["height"],
        pred_mode=d.get("pred_mode", "UNKNOWN"),
        inter_dir=d.get("inter_dir"),
        ref_idx_l0=d.get("ref_idx_l0"),
        ref_idx_l1=d.get("ref_idx_l1"),
        mv_l0=mv_l0,
        mv_l1=mv_l1,
        intra_luma_mode=d.get("intra_luma_mode"),
        intra_chroma_mode=d.get("intra_chroma_mode"),
        prediction_l0=d.get("prediction_l0"),
        prediction_l1=d.get("prediction_l1"),
        prediction_final=d.get("prediction_final"),
        source=source,
    )


def trace_dict_to_tu(d: dict[str, Any], source: DataSource = DataSource.DECODER_TRACE) -> TU:
    return TU(
        x=d["x"],
        y=d["y"],
        width=d["width"],
        height=d["height"],
        cbf_y=d.get("cbf_y", 0),
        cbf_cb=d.get("cbf_cb", 0),
        cbf_cr=d.get("cbf_cr", 0),
        coeff_y=d.get("coeff_y"),
        coeff_cb=d.get("coeff_cb"),
        coeff_cr=d.get("coeff_cr"),
        inverse_quant_y=d.get("inverse_quant_y"),
        inverse_quant_cb=d.get("inverse_quant_cb"),
        inverse_quant_cr=d.get("inverse_quant_cr"),
        residual_y=d.get("residual_y"),
        residual_cb=d.get("residual_cb"),
        residual_cr=d.get("residual_cr"),
        prediction_y=d.get("prediction_y"),
        prediction_cb=d.get("prediction_cb"),
        prediction_cr=d.get("prediction_cr"),
        recon_y=d.get("recon_y"),
        recon_cb=d.get("recon_cb"),
        recon_cr=d.get("recon_cr"),
        original_y=d.get("original_y"),
        original_cb=d.get("original_cb"),
        original_cr=d.get("original_cr"),
        source=source,
    )


def trace_dict_to_ctu(d: dict[str, Any], source: DataSource = DataSource.DECODER_TRACE) -> CTU:
    return CTU(
        address=d["address"],
        x=d["x"],
        y=d["y"],
        width=d["width"],
        height=d["height"],
        cus=[trace_dict_to_cu(cu, source) for cu in d.get("cus", [])],
    )


def _iter_leaf_cus(cus: list[CU]) -> list[CU]:
    """Flatten a CU tree depth-first into leaf CUs (the ones with TUs)."""
    leaves: list[CU] = []
    for cu in cus:
        if cu.children:
            leaves.extend(_iter_leaf_cus(cu.children))
        else:
            leaves.append(cu)
    return leaves


def assemble_reconstruction_planes(pic: Picture) -> Picture:
    """Fill Picture.reconstructed_y from per-TU recon samples when missing.

    The decoder trace stores reconstruction samples per TU (captured before
    the loop filter, so exactly the samples intra prediction reads). TUs tile
    the picture, so the luma plane can be reassembled from them. The plane is
    committed only when the picture is fully covered; otherwise it is left
    unset so consumers fall back to the YUV file or mark data unavailable.

    Chroma planes are not assembled: for 4x4 luma TUs the chroma TU steps up
    to its parent, so a TU's recon_cb belongs to a larger region than its
    luma coordinates imply (see TraceCollector::collectTU).
    """
    if pic.reconstructed_y is not None or not pic.ctus:
        return pic
    if pic.height <= 0 or pic.width <= 0:
        return pic

    plane = np.full((pic.height, pic.width), np.nan, dtype=np.float64)
    covered = np.zeros((pic.height, pic.width), dtype=bool)
    for ctu in pic.ctus:
        for cu in _iter_leaf_cus(ctu.cus):
            for tu in cu.tus:
                recon = tu.recon_y
                if recon is None:
                    continue
                recon = np.asarray(recon)
                if recon.ndim != 2:
                    continue
                r_h, r_w = recon.shape
                if r_h <= 0 or r_w <= 0:
                    continue
                x0 = max(0, tu.x)
                y0 = max(0, tu.y)
                x1 = min(pic.width, tu.x + r_w)
                y1 = min(pic.height, tu.y + r_h)
                if x1 <= x0 or y1 <= y0:
                    continue
                plane[y0:y1, x0:x1] = recon[
                    y0 - tu.y : y1 - tu.y, x0 - tu.x : x1 - tu.x
                ]
                covered[y0:y1, x0:x1] = True

    if covered.all():
        dtype = np.uint8 if pic.bit_depth <= 8 else np.int16
        pic.reconstructed_y = plane.astype(dtype)
    return pic


def trace_dict_to_picture(
    d: dict[str, Any],
    source: DataSource = DataSource.DECODER_TRACE,
) -> Picture:
    pic = Picture(
        poc=d["poc"],
        temporal_id=d.get("temporal_id", 0),
        slice_type=d.get("slice_type", "UNKNOWN"),
        width=d.get("width", 0),
        height=d.get("height", 0),
        bit_depth=d.get("bit_depth", 8),
        reconstructed_y=d.get("reconstructed_y"),
        reconstructed_cb=d.get("reconstructed_cb"),
        reconstructed_cr=d.get("reconstructed_cr"),
        ctus=[trace_dict_to_ctu(ctu, source) for ctu in d.get("ctus", [])],
        nal_type=d.get("nal_type", ""),
        slice_index=d.get("slice_index", 0),
        source=source,
    )
    return assemble_reconstruction_planes(pic)


@dataclass
class ModeCandidate:
    """Encoder trace: a single mode-decision candidate for a CU/PU."""

    candidate_type: str = ""
    partition_mode: str = ""
    intra_mode: int | None = None
    ref_idx: int | None = None
    mv: MotionVector | None = None
    mvp_idx: int | None = None
    bits: int = 0
    distortion: int = 0
    sad: int = 0
    satd: int = 0
    rd_lambda: float = 0.0
    rd_cost: float = 0.0
    candidate_rank: int = 0
    selected_flag: bool = False

    source: DataSource = DataSource.ENCODER_TRACE

    def to_trace_dict(self) -> dict[str, Any]:
        return {
            "candidate_type": self.candidate_type,
            "partition_mode": self.partition_mode,
            "intra_mode": self.intra_mode,
            "ref_idx": self.ref_idx,
            "mv": (
                {"x_qpel": self.mv.x_qpel, "y_qpel": self.mv.y_qpel}
                if self.mv
                else None
            ),
            "mvp_idx": self.mvp_idx,
            "bits": self.bits,
            "distortion": self.distortion,
            "sad": self.sad,
            "satd": self.satd,
            "lambda": self.rd_lambda,
            "rd_cost": self.rd_cost,
            "candidate_rank": self.candidate_rank,
            "selected_flag": self.selected_flag,
        }

    @classmethod
    def from_trace_dict(cls, d: dict[str, Any]) -> "ModeCandidate":
        mv = None
        if d.get("mv"):
            mv = MotionVector(
                x_qpel=d["mv"]["x_qpel"], y_qpel=d["mv"]["y_qpel"]
            )
        return cls(
            candidate_type=d.get("candidate_type", ""),
            partition_mode=d.get("partition_mode", ""),
            intra_mode=d.get("intra_mode"),
            ref_idx=d.get("ref_idx"),
            mv=mv,
            mvp_idx=d.get("mvp_idx"),
            bits=d.get("bits", 0),
            distortion=d.get("distortion", 0),
            sad=d.get("sad", 0),
            satd=d.get("satd", 0),
            rd_lambda=d.get("lambda", 0.0),
            rd_cost=d.get("rd_cost", 0.0),
            candidate_rank=d.get("candidate_rank", 0),
            selected_flag=d.get("selected_flag", False),
        )


@dataclass
class IntraCandidate:
    """Encoder trace (spec §17): one row of the intra search history.

    Records one intra luma mode evaluated in the first-pass SATD estimation.
    `prediction` holds the predicted luma block HM produced for this mode, so
    the GUI can render a candidate's prediction when it is selected.
    """

    intra_mode: int = -1
    sad: int = 0
    satd: int = 0
    bits: int = 0
    rd_lambda: float = 0.0
    rd_cost: float = 0.0
    candidate_rank: int = 0
    selected_flag: bool = False
    prediction: np.ndarray | None = None

    source: DataSource = DataSource.ENCODER_TRACE

    def to_trace_dict(self) -> dict[str, Any]:
        return {
            "intra_mode": self.intra_mode,
            "sad": self.sad,
            "satd": self.satd,
            "bits": self.bits,
            "lambda": self.rd_lambda,
            "rd_cost": self.rd_cost,
            "candidate_rank": self.candidate_rank,
            "selected_flag": self.selected_flag,
            "prediction": self.prediction,
        }

    @classmethod
    def from_trace_dict(cls, d: dict[str, Any]) -> "IntraCandidate":
        return cls(
            intra_mode=d.get("intra_mode", -1),
            sad=d.get("sad", 0),
            satd=d.get("satd", 0),
            bits=d.get("bits", 0),
            rd_lambda=d.get("lambda", 0.0),
            rd_cost=d.get("rd_cost", 0.0),
            candidate_rank=d.get("candidate_rank", 0),
            selected_flag=d.get("selected_flag", False),
            prediction=d.get("prediction"),
        )


@dataclass
class MvpCandidate:
    """Encoder trace (spec §16 "MVP candidate", §21 AMVP): one AMVP candidate.

    Records one motion-vector-predictor candidate evaluated in
    `xEstimateMvPredAMVP`, with the template-matching cost HM used to pick the
    best. `mv` is the candidate predictor MV (quarter-pel).
    """

    ref_list: int = -1
    ref_idx: int = -1
    mvp_idx: int = -1
    mv: MotionVector | None = None
    template_cost: int = 0
    candidate_rank: int = 0
    selected_flag: bool = False

    source: DataSource = DataSource.ENCODER_TRACE

    def to_trace_dict(self) -> dict[str, Any]:
        return {
            "ref_list": self.ref_list,
            "ref_idx": self.ref_idx,
            "mvp_idx": self.mvp_idx,
            "mv": (
                {"x_qpel": self.mv.x_qpel, "y_qpel": self.mv.y_qpel}
                if self.mv
                else None
            ),
            "template_cost": self.template_cost,
            "candidate_rank": self.candidate_rank,
            "selected_flag": self.selected_flag,
        }

    @classmethod
    def from_trace_dict(cls, d: dict[str, Any]) -> "MvpCandidate":
        mv = None
        if d.get("mv"):
            mv = MotionVector(
                x_qpel=d["mv"]["x_qpel"], y_qpel=d["mv"]["y_qpel"]
            )
        return cls(
            ref_list=d.get("ref_list", -1),
            ref_idx=d.get("ref_idx", -1),
            mvp_idx=d.get("mvp_idx", -1),
            mv=mv,
            template_cost=d.get("template_cost", 0),
            candidate_rank=d.get("candidate_rank", 0),
            selected_flag=d.get("selected_flag", False),
        )


@dataclass
class MotionCandidate:
    """Encoder trace (spec §21): one point of the motion search trajectory.

    Records the motion estimator's best-so-far MV and cost as the integer TZ
    search converges, plus the final fractional (half/quarter-pel) refinement.
    `stage` is 0 for integer-search points and 1 for the final fractional MV.
    """

    ref_list: int = -1
    ref_idx: int = -1
    mv: MotionVector | None = None
    cost: int = 0
    stage: int = 0
    candidate_rank: int = 0
    selected_flag: bool = False

    source: DataSource = DataSource.ENCODER_TRACE

    def to_trace_dict(self) -> dict[str, Any]:
        return {
            "ref_list": self.ref_list,
            "ref_idx": self.ref_idx,
            "mv": (
                {"x_qpel": self.mv.x_qpel, "y_qpel": self.mv.y_qpel}
                if self.mv
                else None
            ),
            "cost": self.cost,
            "stage": self.stage,
            "candidate_rank": self.candidate_rank,
            "selected_flag": self.selected_flag,
        }

    @classmethod
    def from_trace_dict(cls, d: dict[str, Any]) -> "MotionCandidate":
        mv = None
        if d.get("mv"):
            mv = MotionVector(
                x_qpel=d["mv"]["x_qpel"], y_qpel=d["mv"]["y_qpel"]
            )
        return cls(
            ref_list=d.get("ref_list", -1),
            ref_idx=d.get("ref_idx", -1),
            mv=mv,
            cost=d.get("cost", 0),
            stage=d.get("stage", 0),
            candidate_rank=d.get("candidate_rank", 0),
            selected_flag=d.get("selected_flag", False),
        )


@dataclass
class RdoqData:
    """Encoder trace (spec §21 RDOQ): quantization decision for one TU+component.

    `rdoq_applied` tells whether rate-distortion-optimized quantization was
    used; `nnz` is the resulting non-zero coefficient count and `abs_sum` the
    sum of absolute levels. The region is in luma frame coords.
    """

    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    component: int = -1
    rdoq_applied: bool = False
    nnz: int = 0
    abs_sum: int = 0

    source: DataSource = DataSource.ENCODER_TRACE

    def to_trace_dict(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "component": self.component,
            "rdoq_applied": self.rdoq_applied,
            "nnz": self.nnz,
            "abs_sum": self.abs_sum,
        }

    @classmethod
    def from_trace_dict(cls, d: dict[str, Any]) -> "RdoqData":
        return cls(
            x=d.get("x", 0),
            y=d.get("y", 0),
            width=d.get("width", 0),
            height=d.get("height", 0),
            component=d.get("component", -1),
            rdoq_applied=d.get("rdoq_applied", False),
            nnz=d.get("nnz", 0),
            abs_sum=d.get("abs_sum", 0),
        )
