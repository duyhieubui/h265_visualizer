"""Tests for HM trace schema conversion and backend abstraction."""

from __future__ import annotations

import numpy as np
import pytest

from backend.dummy_hierarchy import generate_dummy_picture
from backend.hm_trace import (
    SCHEMA_VERSION,
    IntraCandidate,
    ModeCandidate,
    MotionCandidate,
    MvpCandidate,
    RdoqData,
    assemble_reconstruction_planes,
    ctu_to_trace_dict,
    cu_to_trace_dict,
    picture_to_trace_dict,
    pu_to_trace_dict,
    trace_dict_to_ctu,
    trace_dict_to_cu,
    trace_dict_to_picture,
    trace_dict_to_pu,
    trace_dict_to_tu,
    tu_to_trace_dict,
)
from model.ctu import CTU
from model.cu import CU
from model.data_source import DataSource
from model.motion_vector import MotionVector
from model.picture import Picture
from model.pu import PU
from model.tu import TU


class TestSchemaVersion:
    def test_version_is_positive_int(self):
        assert isinstance(SCHEMA_VERSION, int)
        assert SCHEMA_VERSION > 0


class TestCuRoundtrip:
    def test_simple_cu(self):
        cu = CU(
            x=0, y=0, width=32, height=32,
            depth=1, qp=27, pred_mode="INTRA",
            pus=[PU(x=0, y=0, width=32, height=32, pred_mode="INTRA", intra_luma_mode=26)],
            tus=[TU(x=0, y=0, width=32, height=32, cbf_y=1)],
        )
        d = cu_to_trace_dict(cu)
        assert d["x"] == 0
        assert d["width"] == 32
        assert d["pred_mode"] == "INTRA"
        assert len(d["pus"]) == 1
        assert len(d["tus"]) == 1

        cu2 = trace_dict_to_cu(d)
        assert cu2.x == cu.x
        assert cu2.width == cu.width
        assert cu2.pred_mode == cu.pred_mode
        assert len(cu2.pus) == 1
        assert len(cu2.tus) == 1

    def test_cu_with_children(self):
        parent = CU(x=0, y=0, width=64, height=64, depth=0, qp=26, pred_mode="INTER")
        child = CU(x=0, y=0, width=32, height=32, depth=1, qp=27, pred_mode="INTRA")
        parent.children.append(child)

        d = cu_to_trace_dict(parent)
        assert len(d["children"]) == 1

        parent2 = trace_dict_to_cu(d)
        assert len(parent2.children) == 1
        assert parent2.children[0].x == 0
        assert parent2.children[0].depth == 1


class TestPuRoundtrip:
    def test_inter_pu_with_mv(self):
        pu = PU(
            x=32, y=0, width=32, height=32,
            pred_mode="INTER",
            inter_dir=1,
            ref_idx_l0=0,
            mv_l0=MotionVector(x_qpel=-8, y_qpel=4),
        )
        d = pu_to_trace_dict(pu)
        assert d["mv_l0"] == {"x_qpel": -8, "y_qpel": 4}

        pu2 = trace_dict_to_pu(d)
        assert pu2.mv_l0 is not None
        assert pu2.mv_l0.x_qpel == -8
        assert pu2.mv_l0.y_qpel == 4
        assert pu2.inter_dir == 1

    def test_intra_pu(self):
        pu = PU(
            x=0, y=0, width=16, height=16,
            pred_mode="INTRA",
            intra_luma_mode=26,
            intra_chroma_mode=68,
        )
        d = pu_to_trace_dict(pu)
        assert d["mv_l0"] is None
        assert d["intra_luma_mode"] == 26

        pu2 = trace_dict_to_pu(d)
        assert pu2.mv_l0 is None
        assert pu2.intra_luma_mode == 26

    def test_inter_pu_prediction_arrays(self):
        final = np.arange(16, dtype=np.int16).reshape(4, 4)
        pu = PU(
            x=0, y=0, width=4, height=4,
            pred_mode="INTER",
            inter_dir=1,
            prediction_l0=final.copy(),
            prediction_final=final,
        )
        d = pu_to_trace_dict(pu)
        assert d["prediction_l0"] is not None
        assert d["prediction_final"] is not None
        assert d["prediction_l1"] is None

        pu2 = trace_dict_to_pu(d)
        assert pu2.prediction_l0 is not None
        assert np.array_equal(pu2.prediction_l0, final)
        assert np.array_equal(pu2.prediction_final, final)
        assert pu2.prediction_l0.shape == (4, 4)
        assert pu2.prediction_l0.dtype.name == "int16"
        assert pu2.prediction_l1 is None

    def test_pu_prediction_missing_defaults_none(self):
        d = pu_to_trace_dict(
            PU(x=0, y=0, width=4, height=4, pred_mode="INTRA")
        )
        assert d["prediction_final"] is None
        pu2 = trace_dict_to_pu(d)
        assert pu2.prediction_final is None


class TestTuRoundtrip:
    def test_tu_with_coefficients(self):
        coeff = np.array([[1, 2], [3, 4]], dtype=np.int32)
        tu = TU(
            x=0, y=0, width=4, height=4,
            cbf_y=1, coeff_y=coeff,
        )
        d = tu_to_trace_dict(tu)
        assert d["cbf_y"] == 1

        tu2 = trace_dict_to_tu(d)
        assert tu2.cbf_y == 1
        assert np.array_equal(tu2.coeff_y, coeff)

    def test_tu_prediction_roundtrip(self):
        prediction = np.full((4, 4), 64, dtype=np.int16)
        tu = TU(
            x=0, y=0, width=4, height=4,
            cbf_y=1,
            prediction_y=prediction,
        )
        d = tu_to_trace_dict(tu)
        assert "prediction_y" in d

        tu2 = trace_dict_to_tu(d)
        assert tu2.prediction_y is not None
        assert np.array_equal(tu2.prediction_y, prediction)

    def test_tu_prediction_none_when_absent(self):
        tu = TU(x=0, y=0, width=4, height=4)
        tu2 = trace_dict_to_tu(tu_to_trace_dict(tu))
        assert tu2.prediction_y is None
        assert tu2.prediction_cb is None


class TestPictureRoundtrip:
    def test_dummy_picture_roundtrip(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64, poc=5, slice_type="P")
        d = picture_to_trace_dict(pic)

        assert d["poc"] == 5
        assert d["slice_type"] == "P"
        assert len(d["ctus"]) == 1

        pic2 = trace_dict_to_picture(d)
        assert pic2.poc == 5
        assert pic2.slice_type == "P"
        assert len(pic2.ctus) == 1
        assert pic2.source == DataSource.DECODER_TRACE

    def test_picture_with_yuv(self):
        pic = generate_dummy_picture(64, 64, ctu_size=64)
        d = picture_to_trace_dict(pic)
        assert d["reconstructed_y"] is not None

        pic2 = trace_dict_to_picture(d)
        assert pic2.reconstructed_y is not None
        assert np.array_equal(pic2.reconstructed_y, pic.reconstructed_y)


class TestAssembleReconstructionPlanes:
    def test_full_coverage_assembly(self):
        # 8x8 picture, four 4x4 TUs tiling it with known recon values.
        tus = []
        for ty in range(0, 8, 4):
            for tx in range(0, 8, 4):
                recon = np.full((4, 4), ty * 8 + tx, dtype=np.int16)
                tus.append(TU(x=tx, y=ty, width=4, height=4, cbf_y=1, recon_y=recon))
        cu = CU(
            x=0, y=0, width=8, height=8, depth=0, qp=26,
            pred_mode="INTRA", tus=tus,
        )
        ctu = CTU(address=0, x=0, y=0, width=8, height=8, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="I",
            width=8, height=8, bit_depth=8, ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        assemble_reconstruction_planes(pic)
        assert pic.reconstructed_y is not None
        assert pic.reconstructed_y.dtype == np.uint8
        for ty in range(0, 8, 4):
            for tx in range(0, 8, 4):
                assert pic.reconstructed_y[ty, tx] == ty * 8 + tx
                assert pic.reconstructed_y[ty + 1, tx + 1] == ty * 8 + tx

    def test_partial_coverage_left_unset(self):
        # Only one TU covers the 8x8 picture -> not fully covered -> stays None.
        tu = TU(
            x=0, y=0, width=4, height=4, cbf_y=1,
            recon_y=np.zeros((4, 4), dtype=np.int16),
        )
        cu = CU(
            x=0, y=0, width=8, height=8, depth=0, qp=26,
            pred_mode="INTRA", tus=[tu],
        )
        ctu = CTU(address=0, x=0, y=0, width=8, height=8, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="I",
            width=8, height=8, bit_depth=8, ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        assemble_reconstruction_planes(pic)
        assert pic.reconstructed_y is None

    def test_existing_plane_untouched(self):
        pic = generate_dummy_picture(16, 16, ctu_size=16)
        pic.reconstructed_y = np.full((16, 16), 9, dtype=np.uint8)
        assemble_reconstruction_planes(pic)
        assert pic.reconstructed_y is not None
        assert (pic.reconstructed_y == 9).all()

    def test_nested_cu_tree_full_coverage(self):
        # Recon lives on TUs of nested leaf CUs; both halves tile the picture.
        left = CU(
            x=0, y=0, width=8, height=16, depth=1, qp=27, pred_mode="INTRA",
            tus=[TU(x=0, y=0, width=8, height=16, cbf_y=1,
                    recon_y=np.full((16, 8), 1, dtype=np.int16))],
        )
        right = CU(
            x=8, y=0, width=8, height=16, depth=1, qp=27, pred_mode="INTRA",
            tus=[TU(x=8, y=0, width=8, height=16, cbf_y=1,
                    recon_y=np.full((16, 8), 2, dtype=np.int16))],
        )
        parent = CU(
            x=0, y=0, width=16, height=16, depth=0, qp=26,
            pred_mode="INTRA", children=[left, right],
        )
        ctu = CTU(address=0, x=0, y=0, width=16, height=16, cus=[parent])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="I",
            width=16, height=16, bit_depth=8, ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        assemble_reconstruction_planes(pic)
        assert pic.reconstructed_y is not None
        assert (pic.reconstructed_y[:, :8] == 1).all()
        assert (pic.reconstructed_y[:, 8:] == 2).all()

    def test_edge_clipping(self):
        # TU extends past the picture edge (padding) must be clipped.
        tu = TU(
            x=6, y=6, width=8, height=8, cbf_y=1,
            recon_y=np.full((8, 8), 7, dtype=np.int16),
        )
        cu = CU(
            x=6, y=6, width=8, height=8, depth=0, qp=26,
            pred_mode="INTRA", tus=[tu],
        )
        ctu = CTU(address=0, x=0, y=0, width=8, height=8, cus=[cu])
        pic = Picture(
            poc=0, temporal_id=0, slice_type="I",
            width=8, height=8, bit_depth=8, ctus=[ctu],
            source=DataSource.DECODER_TRACE,
        )
        assemble_reconstruction_planes(pic)
        # Covered region is 8x8 at (6,6) clipped to 2x2 at (6,6) -> not full.
        assert pic.reconstructed_y is None


class TestModeCandidate:
    def test_roundtrip(self):
        mc = ModeCandidate(
            candidate_type="Inter",
            partition_mode="2Nx2N",
            bits=1042,
            distortion=31480,
            rd_cost=34753.5,
            selected_flag=False,
        )
        d = mc.to_trace_dict()
        assert d["candidate_type"] == "Inter"
        assert d["bits"] == 1042

        mc2 = ModeCandidate.from_trace_dict(d)
        assert mc2.candidate_type == "Inter"
        assert mc2.bits == 1042
        assert mc2.rd_cost == 34753.5

    def test_with_mv(self):
        mc = ModeCandidate(
            candidate_type="Inter",
            mv=MotionVector(x_qpel=12, y_qpel=-4),
            ref_idx=1,
        )
        d = mc.to_trace_dict()
        assert d["mv"] == {"x_qpel": 12, "y_qpel": -4}

        mc2 = ModeCandidate.from_trace_dict(d)
        assert mc2.mv is not None
        assert mc2.mv.x_qpel == 12
        assert mc2.ref_idx == 1


class TestIntraCandidate:
    def test_roundtrip(self):
        ic = IntraCandidate(
            intra_mode=26,
            sad=0,
            satd=12791,
            bits=34,
            rd_lambda=2.0,
            rd_cost=14633.0,
            candidate_rank=0,
            selected_flag=True,
            prediction=np.arange(64, dtype=np.int16).reshape(8, 8),
        )
        d = ic.to_trace_dict()
        assert d["intra_mode"] == 26
        assert d["satd"] == 12791
        assert d["selected_flag"] is True

        ic2 = IntraCandidate.from_trace_dict(d)
        assert ic2.intra_mode == 26
        assert ic2.satd == 12791
        assert ic2.bits == 34
        assert ic2.selected_flag is True
        assert ic2.candidate_rank == 0
        assert ic2.prediction is not None
        assert ic2.prediction.shape == (8, 8)

    def test_cu_with_intra_candidates_roundtrip(self):
        cu = CU(x=0, y=0, width=8, height=8, depth=2, pred_mode="INTRA")
        cu.intra_candidates.append(
            IntraCandidate(
                intra_mode=0, satd=18932, bits=26, rd_cost=20342.0,
                prediction=np.full((8, 8), 100, dtype=np.int16),
            )
        )
        d = cu_to_trace_dict(cu)
        assert len(d["intra_candidates"]) == 1

        cu2 = trace_dict_to_cu(d)
        assert len(cu2.intra_candidates) == 1
        assert cu2.intra_candidates[0].intra_mode == 0
        assert cu2.intra_candidates[0].prediction.shape == (8, 8)

    def test_source_is_encoder(self):
        ic = IntraCandidate(intra_mode=1)
        assert ic.source == DataSource.ENCODER_TRACE


class TestMvpCandidate:
    def test_roundtrip(self):
        mc = MvpCandidate(
            ref_list=0,
            ref_idx=0,
            mvp_idx=1,
            mv=MotionVector(x_qpel=8, y_qpel=-12),
            template_cost=31480,
            candidate_rank=1,
            selected_flag=False,
        )
        d = mc.to_trace_dict()
        assert d["ref_list"] == 0
        assert d["mvp_idx"] == 1
        assert d["mv"] == {"x_qpel": 8, "y_qpel": -12}
        assert d["template_cost"] == 31480

        mc2 = MvpCandidate.from_trace_dict(d)
        assert mc2.ref_list == 0
        assert mc2.mvp_idx == 1
        assert mc2.mv is not None
        assert mc2.mv.x_qpel == 8
        assert mc2.mv.y_qpel == -12
        assert mc2.template_cost == 31480
        assert mc2.selected_flag is False

    def test_cu_with_mvp_candidates_roundtrip(self):
        cu = CU(x=0, y=0, width=32, height=32, depth=0, pred_mode="INTER")
        cu.mvp_candidates.append(
            MvpCandidate(ref_list=0, ref_idx=0, mvp_idx=0,
                         mv=MotionVector(x_qpel=4, y_qpel=4),
                         template_cost=1234, selected_flag=True)
        )
        d = cu_to_trace_dict(cu)
        assert len(d["mvp_candidates"]) == 1

        cu2 = trace_dict_to_cu(d)
        assert len(cu2.mvp_candidates) == 1
        assert cu2.mvp_candidates[0].mvp_idx == 0
        assert cu2.mvp_candidates[0].mv.x_qpel == 4
        assert cu2.mvp_candidates[0].selected_flag is True

    def test_source_is_encoder(self):
        mc = MvpCandidate(ref_list=1)
        assert mc.source == DataSource.ENCODER_TRACE


class TestMotionCandidate:
    def test_roundtrip(self):
        mc = MotionCandidate(
            ref_list=0,
            ref_idx=0,
            mv=MotionVector(x_qpel=246, y_qpel=242),
            cost=39281,
            stage=1,
            candidate_rank=0,
            selected_flag=True,
        )
        d = mc.to_trace_dict()
        assert d["ref_list"] == 0
        assert d["mv"] == {"x_qpel": 246, "y_qpel": 242}
        assert d["cost"] == 39281
        assert d["stage"] == 1

        mc2 = MotionCandidate.from_trace_dict(d)
        assert mc2.ref_list == 0
        assert mc2.mv is not None
        assert mc2.mv.x_qpel == 246
        assert mc2.mv.y_qpel == 242
        assert mc2.cost == 39281
        assert mc2.stage == 1
        assert mc2.selected_flag is True

    def test_integer_stage_roundtrip(self):
        mc = MotionCandidate(
            ref_list=0, ref_idx=0,
            mv=MotionVector(x_qpel=64, y_qpel=64),
            cost=153894, stage=0,
        )
        d = mc.to_trace_dict()
        mc2 = MotionCandidate.from_trace_dict(d)
        assert mc2.stage == 0
        assert mc2.cost == 153894

    def test_cu_with_motion_candidates_roundtrip(self):
        cu = CU(x=0, y=0, width=64, height=64, depth=0, pred_mode="INTER")
        cu.motion_candidates.append(
            MotionCandidate(ref_list=0, ref_idx=0,
                            mv=MotionVector(x_qpel=8, y_qpel=8),
                            cost=100, stage=0)
        )
        cu.motion_candidates.append(
            MotionCandidate(ref_list=0, ref_idx=0,
                            mv=MotionVector(x_qpel=10, y_qpel=9),
                            cost=50, stage=1, selected_flag=True)
        )
        d = cu_to_trace_dict(cu)
        assert len(d["motion_candidates"]) == 2

        cu2 = trace_dict_to_cu(d)
        assert len(cu2.motion_candidates) == 2
        assert cu2.motion_candidates[1].stage == 1
        assert cu2.motion_candidates[1].selected_flag is True

    def test_source_is_encoder(self):
        mc = MotionCandidate(ref_list=1)
        assert mc.source == DataSource.ENCODER_TRACE


class TestRdoqData:
    def test_roundtrip(self):
        rd = RdoqData(
            x=0, y=0, width=32, height=32, component=0,
            rdoq_applied=True, nnz=5, abs_sum=1234,
        )
        d = rd.to_trace_dict()
        assert d["x"] == 0
        assert d["component"] == 0
        assert d["rdoq_applied"] is True
        assert d["nnz"] == 5
        assert d["abs_sum"] == 1234

        rd2 = RdoqData.from_trace_dict(d)
        assert rd2.x == 0
        assert rd2.component == 0
        assert rd2.rdoq_applied is True
        assert rd2.nnz == 5
        assert rd2.abs_sum == 1234

    def test_cu_with_rdoq_roundtrip(self):
        cu = CU(x=32, y=0, width=32, height=32, depth=1, pred_mode="INTRA")
        cu.rdoq_data.append(
            RdoqData(x=32, y=0, width=32, height=32, component=0,
                     rdoq_applied=True, nnz=82, abs_sum=40123)
        )
        d = cu_to_trace_dict(cu)
        assert len(d["rdoq_data"]) == 1

        cu2 = trace_dict_to_cu(d)
        assert len(cu2.rdoq_data) == 1
        assert cu2.rdoq_data[0].nnz == 82
        assert cu2.rdoq_data[0].rdoq_applied is True

    def test_source_is_encoder(self):
        rd = RdoqData(component=1)
        assert rd.source == DataSource.ENCODER_TRACE


class TestBackendAbstraction:
    def test_codec_backend_is_abstract(self):
        from backend.base import CodecBackend

        with pytest.raises(TypeError):
            CodecBackend()

    def test_trace_backend_is_abstract(self):
        from backend.base import TraceBackend

        with pytest.raises(TypeError):
            TraceBackend()
