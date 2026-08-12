// EncTraceCollector.cpp - Collects encoder mode decision data from HM
//
// Called from instrumented points in TEncCu.
// Converts TComDataCU internals into ModeCandidate records.

#include "TraceWriter.h"
#include "TComDataCU.h"
#include "TComSlice.h"
#include "TComPic.h"
#include "TComPicSym.h"
#include "TypeDef.h"

#include <string>
#include <vector>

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
    mc.lamdba = 0.0;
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
    return pic;
}

} // namespace trace
