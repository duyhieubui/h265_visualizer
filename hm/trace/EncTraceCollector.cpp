// EncTraceCollector.cpp - Collects encoder mode decision data from HM
//
// Called from instrumented points in TEncCu.
// Converts TComDataCU internals into ModeCandidate records.

#include "TraceWriter.h"
#include "TComDataCU.h"
#include "TComSlice.h"
#include "TComPic.h"
#include "TComPicSym.h"
#include "TComPicYuv.h"
#include "TypeDef.h"

#include <string>
#include <vector>
#include <ctime>

namespace trace {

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

    // Collect mode candidate (best mode)
    cu.mode_candidates.push_back(collectBestMode(pCtu, uiAbsPartIdx, uiDepth));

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
