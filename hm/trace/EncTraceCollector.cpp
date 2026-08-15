// EncTraceCollector.cpp - Collects encoder mode decision data from HM
//
// Called from instrumented points in TEncCu.
// Converts TComDataCU internals into ModeCandidate records.

#include "TraceWriter.h"
#include "EncTraceCollector.h"
#include "TracePrediction.h"
#include "TComDataCU.h"
#include "TComSlice.h"
#include "TComPic.h"
#include "TComPicSym.h"
#include "TComPicYuv.h"
#include "TypeDef.h"

#include <string>
#include <vector>
#include <algorithm>
#include <cmath>
#include <ctime>

namespace trace {

// ---- Intra search capture (spec §17) ----
//
// estIntraPredLumaQT evaluates every intra mode with a cheap SATD-based cost
// in its first pass. The stash below stores one candidate per mode, keyed by
// the absolute region the search covered, so collectEncCU can attach the full
// 35-mode table (plus each mode's predicted block) to the matching CU.
namespace {

struct IntraRegion {
    Int x, y, width, height;
    std::vector<IntraCandidate> candidates;
    Int curIntraMode;
    Int curSad;
    Int curSatd;
    Int curBits;
    Double curLambda;
    Double curCost;
};

std::vector<IntraRegion> g_intraRegions;
bool g_intraCaptureActive = false;
size_t g_intraCurRegion = 0; // index into g_intraRegions, valid while active

} // namespace

void encBeginIntraSearch(Int x, Int y, Int width, Int height) {
    if (width <= 0 || height <= 0) {
        g_intraCaptureActive = false;
        return;
    }
    // Replace any previous search for the exact same region.
    for (size_t i = 0; i < g_intraRegions.size(); i++) {
        const IntraRegion& r = g_intraRegions[i];
        if (r.x == x && r.y == y && r.width == width && r.height == height) {
            g_intraRegions[i].candidates.clear();
            g_intraCurRegion = i;
            g_intraCaptureActive = true;
            return;
        }
    }
    IntraRegion r;
    r.x = x; r.y = y; r.width = width; r.height = height;
    g_intraRegions.push_back(r);
    g_intraCurRegion = g_intraRegions.size() - 1;
    g_intraCaptureActive = true;
}

void recordIntraMode(Int intraMode, Int sad, Int satd, Int bits,
                     Double lambda, Double cost,
                     const Pel* pred, Int stride, Int predWidth, Int predHeight) {
    if (!g_intraCaptureActive || g_intraCurRegion >= g_intraRegions.size()) return;
    IntraRegion& reg = g_intraRegions[g_intraCurRegion];
    IntraCandidate c;
    c.intra_mode = intraMode;
    c.sad = sad;
    c.satd = satd;
    c.bits = bits;
    c.rd_lambda = lambda;
    c.rd_cost = cost;
    if (pred && predWidth > 0 && predHeight > 0) {
        c.prediction.reserve((size_t)predWidth * (size_t)predHeight);
        for (Int row = 0; row < predHeight; row++) {
            const Pel* srcRow = pred + (size_t)row * stride;
            for (Int col = 0; col < predWidth; col++) {
                c.prediction.push_back(static_cast<int16_t>(srcRow[col]));
            }
        }
    }
    reg.candidates.push_back(c);
}

void encEndIntraSearch(Int selectedMode) {
    if (!g_intraCaptureActive || g_intraCurRegion >= g_intraRegions.size()) return;
    IntraRegion& reg = g_intraRegions[g_intraCurRegion];
    g_intraCaptureActive = false;

    if (reg.candidates.empty()) return;

    // Mark the actually-selected mode (second-pass winner), fall back to the
    // cheapest first-pass candidate if the winner was never recorded (e.g.
    // MPM-only paths). Ranks follow first-pass RD cost.
    bool anySelected = false;
    for (size_t i = 0; i < reg.candidates.size(); i++) {
        if (reg.candidates[i].intra_mode == selectedMode) {
            reg.candidates[i].selected_flag = true;
            anySelected = true;
            break;
        }
    }
    if (!anySelected) {
        size_t best = 0;
        for (size_t i = 1; i < reg.candidates.size(); i++) {
            if (reg.candidates[i].rd_cost < reg.candidates[best].rd_cost) best = i;
        }
        reg.candidates[best].selected_flag = true;
    }

    std::vector<IntraCandidate> sorted = reg.candidates;
    std::stable_sort(sorted.begin(), sorted.end(), [](const IntraCandidate& a, const IntraCandidate& b) {
        return a.rd_cost < b.rd_cost;
    });
    for (size_t i = 0; i < sorted.size(); i++) {
        for (size_t j = 0; j < reg.candidates.size(); j++) {
            if (reg.candidates[j].intra_mode == sorted[i].intra_mode) {
                reg.candidates[j].candidate_rank = (int)i;
                break;
            }
        }
    }
}

std::vector<IntraCandidate> intraCandidatesForRegion(Int x, Int y, Int width, Int height) {
    for (size_t i = 0; i < g_intraRegions.size(); i++) {
        const IntraRegion& r = g_intraRegions[i];
        if (r.x == x && r.y == y && r.width == width && r.height == height) {
            return r.candidates;
        }
    }
    return std::vector<IntraCandidate>();
}

// ---- MVP (AMVP) candidate capture ----
//
// xEstimateMvPredAMVP fills 1..2 AMVP candidates and picks the best by
// template-matching cost. The stash below stores the candidates per region
// (one list per region+refList), so collectEncCU can attach them to the
// matching inter CU.
namespace {

struct MvpRegion {
    Int x, y, width, height;
    Int refList;
    Int refIdx;
    std::vector<MvpCandidate> candidates;
};

std::vector<MvpRegion> g_mvpRegions;
size_t g_mvpCurRegion = 0;
bool g_mvpCaptureActive = false;

} // namespace

void encBeginMvpSearch(Int x, Int y, Int width, Int height, Int refList, Int refIdx) {
    if (width <= 0 || height <= 0) {
        g_mvpCaptureActive = false;
        return;
    }
    // Replace any previous capture for the exact same region + ref list.
    for (size_t i = 0; i < g_mvpRegions.size(); i++) {
        const MvpRegion& r = g_mvpRegions[i];
        if (r.x == x && r.y == y && r.width == width && r.height == height &&
            r.refList == refList) {
            g_mvpRegions[i].candidates.clear();
            g_mvpCurRegion = i;
            g_mvpCaptureActive = true;
            return;
        }
    }
    MvpRegion r;
    r.x = x; r.y = y; r.width = width; r.height = height;
    r.refList = refList; r.refIdx = refIdx;
    g_mvpRegions.push_back(r);
    g_mvpCurRegion = g_mvpRegions.size() - 1;
    g_mvpCaptureActive = true;
}

void recordMvpCandidate(Int mvpIdx, Int mvX, Int mvY, Int templateCost) {
    if (!g_mvpCaptureActive || g_mvpCurRegion >= g_mvpRegions.size()) return;
    MvpRegion& reg = g_mvpRegions[g_mvpCurRegion];
    MvpCandidate c;
    c.ref_list = reg.refList;
    c.ref_idx = reg.refIdx;
    c.mvp_idx = mvpIdx;
    c.mv.x_qpel = mvX;
    c.mv.y_qpel = mvY;
    c.template_cost = templateCost;
    reg.candidates.push_back(c);
}

void updateMvpCandidateCost(Int mvpIdx, Int templateCost) {
    if (!g_mvpCaptureActive || g_mvpCurRegion >= g_mvpRegions.size()) return;
    MvpRegion& reg = g_mvpRegions[g_mvpCurRegion];
    for (size_t i = 0; i < reg.candidates.size(); i++) {
        if (reg.candidates[i].mvp_idx == mvpIdx) {
            reg.candidates[i].template_cost = templateCost;
            return;
        }
    }
}

void encEndMvpSearch(Int selectedIdx) {
    if (!g_mvpCaptureActive || g_mvpCurRegion >= g_mvpRegions.size()) return;
    MvpRegion& reg = g_mvpRegions[g_mvpCurRegion];
    g_mvpCaptureActive = false;

    if (reg.candidates.empty()) return;

    // Mark the selected candidate; ranks follow template cost.
    bool anySelected = false;
    for (size_t i = 0; i < reg.candidates.size(); i++) {
        if (reg.candidates[i].mvp_idx == selectedIdx) {
            reg.candidates[i].selected_flag = true;
            anySelected = true;
            break;
        }
    }
    if (!anySelected && !reg.candidates.empty()) {
        reg.candidates[0].selected_flag = true;
    }

    std::vector<MvpCandidate> sorted = reg.candidates;
    std::stable_sort(sorted.begin(), sorted.end(), [](const MvpCandidate& a, const MvpCandidate& b) {
        return a.template_cost < b.template_cost;
    });
    for (size_t i = 0; i < sorted.size(); i++) {
        for (size_t j = 0; j < reg.candidates.size(); j++) {
            if (reg.candidates[j].mvp_idx == sorted[i].mvp_idx) {
                reg.candidates[j].candidate_rank = (int)i;
                break;
            }
        }
    }
}

std::vector<MvpCandidate> mvpCandidatesForRegion(Int x, Int y, Int width, Int height) {
    std::vector<MvpCandidate> out;
    for (size_t i = 0; i < g_mvpRegions.size(); i++) {
        const MvpRegion& r = g_mvpRegions[i];
        if (r.x == x && r.y == y && r.width == width && r.height == height) {
            out.insert(out.end(), r.candidates.begin(), r.candidates.end());
        }
    }
    return out;
}

// ---- Motion search history capture ----
//
// xMotionEstimation searches per PU+ref list: integer TZ search then fractional
// refinement. The stash holds the best-so-far trajectory (each improvement of
// the integer search) plus the final fractional MV.
namespace {

struct MotionRegion {
    Int x, y, width, height;
    Int refList;
    Int refIdx;
    std::vector<MotionCandidate> candidates;
    bool hasIntegerPoints;
};

std::vector<MotionRegion> g_motionRegions;
size_t g_motionCurRegion = 0;
bool g_motionCaptureActive = false;

} // namespace

void encBeginMotionSearch(Int x, Int y, Int width, Int height, Int refList, Int refIdx) {
    if (width <= 0 || height <= 0) {
        g_motionCaptureActive = false;
        return;
    }
    for (size_t i = 0; i < g_motionRegions.size(); i++) {
        const MotionRegion& r = g_motionRegions[i];
        if (r.x == x && r.y == y && r.width == width && r.height == height &&
            r.refList == refList) {
            g_motionRegions[i].candidates.clear();
            g_motionRegions[i].hasIntegerPoints = false;
            g_motionCurRegion = i;
            g_motionCaptureActive = true;
            return;
        }
    }
    MotionRegion r;
    r.x = x; r.y = y; r.width = width; r.height = height;
    r.refList = refList; r.refIdx = refIdx;
    r.hasIntegerPoints = false;
    g_motionRegions.push_back(r);
    g_motionCurRegion = g_motionRegions.size() - 1;
    g_motionCaptureActive = true;
}

void recordMotionBest(Int mvX, Int mvY, Int cost) {
    if (!g_motionCaptureActive || g_motionCurRegion >= g_motionRegions.size()) return;
    MotionRegion& reg = g_motionRegions[g_motionCurRegion];
    MotionCandidate c;
    c.ref_list = reg.refList;
    c.ref_idx = reg.refIdx;
    c.mv.x_qpel = mvX;
    c.mv.y_qpel = mvY;
    c.cost = cost;
    c.stage = 0; // integer search
    reg.candidates.push_back(c);
    reg.hasIntegerPoints = true;
}

void encEndMotionSearch(Int mvX, Int mvY, Int cost) {
    if (!g_motionCaptureActive || g_motionCurRegion >= g_motionRegions.size()) return;
    MotionRegion& reg = g_motionRegions[g_motionCurRegion];
    g_motionCaptureActive = false;

    // Append the final fractional MV as the selected point (stage 1).
    MotionCandidate c;
    c.ref_list = reg.refList;
    c.ref_idx = reg.refIdx;
    c.mv.x_qpel = mvX;
    c.mv.y_qpel = mvY;
    c.cost = cost;
    c.stage = 1;
    reg.candidates.push_back(c);

    // Rank integer points by cost; mark the final point as selected.
    for (size_t i = 0; i + 1 < reg.candidates.size(); i++) {
        reg.candidates[i].selected_flag = false;
    }
    if (!reg.candidates.empty()) {
        reg.candidates.back().selected_flag = true;
    }
    std::vector<MotionCandidate> sorted = reg.candidates;
    std::stable_sort(sorted.begin(), sorted.end(), [](const MotionCandidate& a, const MotionCandidate& b) {
        return a.cost < b.cost;
    });
    for (size_t i = 0; i < sorted.size(); i++) {
        for (size_t j = 0; j < reg.candidates.size(); j++) {
            if (reg.candidates[j].mv.x_qpel == sorted[i].mv.x_qpel &&
                reg.candidates[j].mv.y_qpel == sorted[i].mv.y_qpel &&
                reg.candidates[j].stage == sorted[i].stage) {
                reg.candidates[j].candidate_rank = (int)i;
                break;
            }
        }
    }
}

std::vector<MotionCandidate> motionCandidatesForRegion(Int x, Int y, Int width, Int height) {
    std::vector<MotionCandidate> out;
    for (size_t i = 0; i < g_motionRegions.size(); i++) {
        const MotionRegion& r = g_motionRegions[i];
        if (r.x == x && r.y == y && r.width == width && r.height == height) {
            out.insert(out.end(), r.candidates.begin(), r.candidates.end());
        }
    }
    return out;
}

// ---- RDOQ decision capture ----
// Implemented in TraceCollector.cpp (shared with the decoder build); the
// encoder clears the stash per CTU and reads it back for each CU here.

static std::string partSizeToString(PartSize ps) {
    switch (ps) {
        case SIZE_2Nx2N:  return "2Nx2N";
        case SIZE_2NxN:   return "2NxN";
        case SIZE_Nx2N:   return "Nx2N";
        case SIZE_NxN:    return "NxN";
        case SIZE_2NxnU:  return "2NxnU";
        case SIZE_2NxnD:  return "2NxnD";
        case SIZE_nLx2N:  return "nLx2N";
        case SIZE_nRx2N:  return "nRx2N";
        default: return "UNKNOWN";
    }
}

static std::string encSliceTypeToString(SliceType type) {
    switch (type) {
        case I_SLICE: return "I";
        case P_SLICE: return "P";
        case B_SLICE: return "B";
        default: return "UNKNOWN";
    }
}

static std::string encNalTypeToString(NalUnitType type) {
    switch (type) {
        case NAL_UNIT_CODED_SLICE_TRAIL_N: return "TRAIL_N";
        case NAL_UNIT_CODED_SLICE_TRAIL_R: return "TRAIL_R";
        case NAL_UNIT_CODED_SLICE_IDR_W_RADL: return "IDR_W_RADL";
        case NAL_UNIT_CODED_SLICE_IDR_N_LP: return "IDR_N_LP";
        case NAL_UNIT_CODED_SLICE_CRA: return "CRA";
        default: return "OTHER";
    }
}

static std::string encPredModeToString(PredMode mode) {
    switch (mode) {
        case MODE_INTRA: return "INTRA";
        case MODE_INTER: return "INTER";
        default: return "UNKNOWN";
    }
}

// Collect original samples from the encoder's input picture
static void collectOriginalSamples(TComPic* pcPic, CUData& cu) {
    TComPicYuv* orgYuv = pcPic->getPicYuvOrg();
    if (!orgYuv) return;

    Int stride = orgYuv->getStride(COMPONENT_Y);
    Int strideC = orgYuv->getStride(COMPONENT_Cb);

    // Luma
    const Pel* orgLuma = orgYuv->getAddr(COMPONENT_Y);
    if (orgLuma) {
        for (Int row = 0; row < cu.height; row++) {
            for (Int col = 0; col < cu.width; col++) {
                cu.original_y.push_back(
                    static_cast<int16_t>(orgLuma[(cu.y + row) * stride + (cu.x + col)])
                );
            }
        }
    }

    // Chroma (4:2:0)
    Int chromaW = cu.width >> 1;
    Int chromaH = cu.height >> 1;
    if (chromaW > 0 && chromaH > 0) {
        Int chromaX = cu.x >> 1;
        Int chromaY = cu.y >> 1;
        const Pel* orgCb = orgYuv->getAddr(COMPONENT_Cb);
        const Pel* orgCr = orgYuv->getAddr(COMPONENT_Cr);
        if (orgCb) {
            for (Int row = 0; row < chromaH; row++) {
                for (Int col = 0; col < chromaW; col++) {
                    cu.original_cb.push_back(
                        static_cast<int16_t>(orgCb[(chromaY + row) * strideC + (chromaX + col)])
                    );
                }
            }
        }
        if (orgCr) {
            for (Int row = 0; row < chromaH; row++) {
                for (Int col = 0; col < chromaW; col++) {
                    cu.original_cr.push_back(
                        static_cast<int16_t>(orgCr[(chromaY + row) * strideC + (chromaX + col)])
                    );
                }
            }
        }
    }
}

// Collect the best mode for a CU after xCompressCU finishes
// This creates a ModeCandidate representing the selected mode
ModeCandidate collectBestMode(TComDataCU* pCtu, UInt uiAbsPartIdx, UInt uiDepth) {
    ModeCandidate mc;
    mc.candidate_type = "";
    mc.partition_mode = partSizeToString(pCtu->getPartitionSize(uiAbsPartIdx));
    mc.intra_mode = -1;
    mc.ref_idx = -1;
    mc.mv = NULL;
    mc.mvp_idx = -1;
    mc.bits = (int)pCtu->getTotalBits();
    mc.distortion = (int)pCtu->getTotalDistortion();
    mc.sad = 0;
    mc.satd = 0;
    mc.rd_lambda = 0.0;
    mc.rd_cost = pCtu->getTotalCost();
    mc.candidate_rank = 0;
    mc.selected_flag = true;

    PredMode predMode = pCtu->getPredictionMode(uiAbsPartIdx);
    if (pCtu->getSkipFlag(uiAbsPartIdx)) {
        mc.candidate_type = "Skip";
    } else if (predMode == MODE_INTRA) {
        mc.candidate_type = "Intra";
        mc.intra_mode = pCtu->getIntraDir(CHANNEL_TYPE_LUMA, uiAbsPartIdx);
    } else {
        mc.candidate_type = "Inter";
        UChar interDir = pCtu->getInterDir(uiAbsPartIdx);
        if (interDir & 1) {
            mc.ref_idx = pCtu->getCUMvField(REF_PIC_LIST_0)->getRefIdx(uiAbsPartIdx);
            TComMv mv = pCtu->getCUMvField(REF_PIC_LIST_0)->getMv(uiAbsPartIdx);
            mc.mv = new MVData();
            mc.mv->x_qpel = mv.getHor();
            mc.mv->y_qpel = mv.getVer();
        }
    }

    return mc;
}

// ---- RDO candidate capture ----
//
// Every mode candidate evaluated during xCompressCU is stashed here, keyed by
// the region (pel position + width) the CU under test covers. When the CTU
// finishes, collectEncCTU groups the stash by region and attaches each leaf
// CU's candidate list (sorted by RD cost, selected_flag on the cheapest).

struct EncCandidateStash {
    Int x, y, width;
    std::string candidate_type;
    std::string partition_mode;
    Int intra_mode;
    Int ref_idx;
    MVData mv;
    Bool has_mv;
    Int bits;
    Int distortion;
    Double rd_lambda;
    Double rd_cost;
};

static std::vector<EncCandidateStash> g_encCandidates;
static Bool g_encCaptureActive = false;

void encBeginCTU() {
    g_encCaptureActive = true;
    g_encCandidates.clear();
    g_intraRegions.clear();
    g_intraCaptureActive = false;
    g_mvpRegions.clear();
    g_mvpCaptureActive = false;
    g_motionRegions.clear();
    g_motionCaptureActive = false;
    trace::clearRdoqData();
}

void encEndCTU() {
    g_encCaptureActive = false;
    g_encCandidates.clear();
    g_intraRegions.clear();
    g_intraCaptureActive = false;
    g_mvpRegions.clear();
    g_mvpCaptureActive = false;
    g_motionRegions.clear();
    g_motionCaptureActive = false;
    trace::clearRdoqData();
}

void recordEncCandidate(TComDataCU* pcCU, const std::string& candidateType, Double lambda) {
    if (!g_encCaptureActive || pcCU == NULL) return;
    EncCandidateStash c;
    c.x = pcCU->getCUPelX();
    c.y = pcCU->getCUPelY();
    c.width = pcCU->getWidth(0);
    c.candidate_type = candidateType;
    c.partition_mode = partSizeToString(pcCU->getPartitionSize(0));
    c.intra_mode = -1;
    c.ref_idx = -1;
    c.has_mv = false;
    c.mv.x_qpel = 0;
    c.mv.y_qpel = 0;
    c.bits = (int)pcCU->getTotalBits();
    c.distortion = (int)pcCU->getTotalDistortion();
    c.rd_lambda = lambda;
    c.rd_cost = pcCU->getTotalCost();

    if (pcCU->getPredictionMode(0) == MODE_INTRA) {
        c.intra_mode = pcCU->getIntraDir(CHANNEL_TYPE_LUMA, 0);
    } else {
        Int interDir = pcCU->getInterDir(0);
        if (interDir > 0) {
            RefPicList list = (interDir & 1) ? REF_PIC_LIST_0 : REF_PIC_LIST_1;
            c.ref_idx = pcCU->getCUMvField(list)->getRefIdx(0);
            TComMv mv = pcCU->getCUMvField(list)->getMv(0);
            c.has_mv = true;
            c.mv.x_qpel = mv.getHor();
            c.mv.y_qpel = mv.getVer();
        }
    }
    g_encCandidates.push_back(c);
}

// Label a merge/skip candidate by its merge candidate index.
void recordMergeCandidate(TComDataCU* pcCU, UInt uiMergeCand, Double lambda) {
    std::string label = "Merge " + std::to_string((int)uiMergeCand);
    recordEncCandidate(pcCU, label, lambda);
}

// All candidates evaluated for one region, cheapest RD cost first.
static std::vector<ModeCandidate> encCandidatesForRegion(Int x, Int y, Int width) {
    std::vector<ModeCandidate> out;
    for (size_t i = 0; i < g_encCandidates.size(); i++) {
        const EncCandidateStash& c = g_encCandidates[i];
        if (c.x != x || c.y != y || c.width != width) continue;
        ModeCandidate mc;
        mc.candidate_type = c.candidate_type;
        mc.partition_mode = c.partition_mode;
        mc.intra_mode = c.intra_mode;
        mc.ref_idx = c.ref_idx;
        mc.mv = NULL;
        if (c.has_mv) {
            mc.mv = new MVData();
            mc.mv->x_qpel = c.mv.x_qpel;
            mc.mv->y_qpel = c.mv.y_qpel;
        }
        mc.mvp_idx = -1;
        mc.bits = c.bits;
        mc.distortion = c.distortion;
        mc.sad = 0;
        mc.satd = 0;
        mc.rd_lambda = c.rd_lambda;
        mc.rd_cost = c.rd_cost;
        mc.candidate_rank = 0;
        mc.selected_flag = false;
        out.push_back(mc);
    }
    if (out.size() > 1) {
        std::sort(out.begin(), out.end(), [](const ModeCandidate& a, const ModeCandidate& b) {
            return a.rd_cost < b.rd_cost;
        });
    }
    for (size_t i = 0; i < out.size(); i++) {
        out[i].candidate_rank = (int)i;
    }
    if (!out.empty()) out[0].selected_flag = true;
    return out;
}

// Collect a CU and its children for the encoder trace
CUData collectEncCU(TComDataCU* pCtu, UInt uiAbsPartIdx, UInt uiDepth, TComPic* pcPic) {
    CUData cu;
    cu.x = pCtu->getCUPelX() + g_auiRasterToPelX[g_auiZscanToRaster[uiAbsPartIdx]];
    cu.y = pCtu->getCUPelY() + g_auiRasterToPelY[g_auiZscanToRaster[uiAbsPartIdx]];
    cu.width = pCtu->getSlice()->getSPS()->getMaxCUWidth() >> uiDepth;
    cu.height = cu.width;
    cu.depth = (int)uiDepth;
    cu.qp = pCtu->getQP(uiAbsPartIdx);
    cu.skip_flag = pCtu->getSkipFlag(uiAbsPartIdx);
    cu.merge_flag = pCtu->getMergeFlag(uiAbsPartIdx);
    cu.pred_mode = encPredModeToString(pCtu->getPredictionMode(uiAbsPartIdx));

    // Collect original samples
    collectOriginalSamples(pcPic, cu);

    // Collect mode candidates evaluated for this region during RDO search
    cu.mode_candidates = encCandidatesForRegion(cu.x, cu.y, cu.width);
    if (cu.mode_candidates.empty()) {
        cu.mode_candidates.push_back(collectBestMode(pCtu, uiAbsPartIdx, uiDepth));
    }

    // Intra search history for this region (spec §17): the full 35-mode
    // first-pass table with per-mode SATD/bits/cost and predicted blocks.
    cu.intra_candidates = intraCandidatesForRegion(cu.x, cu.y, cu.width, cu.height);

    // MVP (AMVP) candidate history for this region (spec §16/§21). The capture
    // is keyed by PU region; 2Nx2N PUs cover the whole CU so the exact-region
    // lookup matches.
    cu.mvp_candidates = mvpCandidatesForRegion(cu.x, cu.y, cu.width, cu.height);

    // Motion search history for this region (spec §21). Same region keying.
    cu.motion_candidates = motionCandidatesForRegion(cu.x, cu.y, cu.width, cu.height);

    // RDOQ decisions for this region (spec §21). Same region keying.
    cu.rdoq_data = rdoqDataForRegion(cu.x, cu.y, cu.width, cu.height);

    // Check for children (split)
    Bool bSplit = pCtu->getDepth(uiAbsPartIdx) > uiDepth;
    if (bSplit) {
        UInt uiQNumParts = (pCtu->getTotalNumPart() >> (uiDepth << 1)) >> 2;
        for (UInt i = 0; i < 4; i++) {
            cu.children.push_back(
                collectEncCU(pCtu, uiAbsPartIdx + i * uiQNumParts, uiDepth + 1, pcPic)
            );
        }
    }

    return cu;
}

// Collect a CTU for the encoder trace
CTUData collectEncCTU(TComDataCU* pCtu, TComPic* pcPic) {
    CTUData ctu;
    ctu.address = pCtu->getCtuRsAddr();
    ctu.x = pCtu->getCUPelX();
    ctu.y = pCtu->getCUPelY();
    ctu.width = pCtu->getSlice()->getSPS()->getMaxCUWidth();
    ctu.height = pCtu->getSlice()->getSPS()->getMaxCUHeight();

    CUData rootCU = collectEncCU(pCtu, 0, 0, pcPic);
    ctu.cus.push_back(rootCU);

    return ctu;
}

// Collect picture-level data for encoder trace
PictureData collectEncPicture(TComPic* pcPic) {
    PictureData pic;
    TComSlice* pcSlice = pcPic->getSlice(pcPic->getCurrSliceIdx());
    pic.poc = pcPic->getPOC();
    pic.temporal_id = pcSlice->getTLayer();
    pic.slice_type = encSliceTypeToString(pcSlice->getSliceType());
    pic.nal_type = encNalTypeToString(pcSlice->getNalUnitType());
    pic.slice_index = pcPic->getCurrSliceIdx();
    pic.width = pcSlice->getSPS()->getPicWidthInLumaSamples();
    pic.height = pcSlice->getSPS()->getPicHeightInLumaSamples();
    pic.bit_depth = pcSlice->getSPS()->getBitDepth(CHANNEL_TYPE_LUMA);
    {
        time_t now = time(NULL);
        char buf[64];
        strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%S", localtime(&now));
        pic.creation_date = buf;
    }
    return pic;
}

} // namespace trace
