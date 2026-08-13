// TraceCollector.cpp - Collects decoded CU/PU/TU data from HM decoder
//
// Called from instrumented points in TDecSlice and TDecTop.
// Converts TComDataCU internals into the normalized trace format.

#include "TraceWriter.h"
#include "TracePrediction.h"
#include "TComDataCU.h"
#include "TComSlice.h"
#include "TComPic.h"
#include "TComPicSym.h"
#include "TypeDef.h"

#include <string>
#include <vector>
#include <ctime>

namespace trace {

// Prediction sample stash. Prediction is transient during reconstruction,
// so we copy samples here at the capture points in TDecCu and read them
// back when the collector builds TUData for the same CTU.
namespace {
struct PredictionBlock {
    Int x, y, width, height;
    ComponentID comp;
    std::vector<int16_t> samples;
};

std::vector<PredictionBlock> g_predictionBlocks;
bool g_predictionCaptureActive = false;
}

static const PredictionBlock* findPredictionBlock(Int x, Int y, Int width, Int height, ComponentID comp) {
    for (size_t i = 0; i < g_predictionBlocks.size(); i++) {
        const PredictionBlock& b = g_predictionBlocks[i];
        if (b.x == x && b.y == y && b.width == width && b.height == height && b.comp == comp) {
            return &b;
        }
    }
    return NULL;
}

void beginCTU(Int x, Int y, Int width, Int height) {
    g_predictionBlocks.clear();
    g_predictionCaptureActive = true;
}

void endCTU() {
    g_predictionCaptureActive = false;
    g_predictionBlocks.clear();
}

void capturePrediction(Int x, Int y, Int width, Int height,
                       ComponentID compID, const Pel* src, Int stride) {
    if (!g_predictionCaptureActive) return;
    if (width <= 0 || height <= 0 || !src) return;
    PredictionBlock blk;
    blk.x = x;
    blk.y = y;
    blk.width = width;
    blk.height = height;
    blk.comp = compID;
    blk.samples.reserve((size_t)width * (size_t)height);
    for (Int row = 0; row < height; row++) {
        const Pel* srcRow = src + (size_t)row * stride;
        for (Int col = 0; col < width; col++) {
            blk.samples.push_back(static_cast<int16_t>(srcRow[col]));
        }
    }
    g_predictionBlocks.push_back(blk);
}

bool getPrediction(Int x, Int y, Int width, Int height,
                   ComponentID compID, std::vector<int16_t>& out) {
    const PredictionBlock* b = findPredictionBlock(x, y, width, height, compID);
    if (b) {
        out = b->samples;
        return true;
    }

    // No exact match. Intra CUs with transform splits (RQT) produce one
    // captured block per sub-TU; the collector models a single TU per leaf
    // CU, so assemble the region from captured blocks that tile it exactly.
    out.assign((size_t)width * (size_t)height, 0);
    std::vector<bool> covered((size_t)width * (size_t)height, false);
    bool anyBlock = false;
    for (size_t i = 0; i < g_predictionBlocks.size(); i++) {
        const PredictionBlock& blk = g_predictionBlocks[i];
        if (blk.comp != compID) continue;
        if (blk.x < x || blk.y < y) continue;
        if (blk.x + blk.width > x + width) continue;
        if (blk.y + blk.height > y + height) continue;
        anyBlock = true;
        for (Int r = 0; r < blk.height; r++) {
            for (Int c = 0; c < blk.width; c++) {
                Int dr = blk.y - y + r;
                Int dc = blk.x - x + c;
                if (covered[(size_t)dr * width + dc]) {
                    return false; // overlapping sub-blocks
                }
                covered[(size_t)dr * width + dc] = true;
                out[(size_t)dr * width + dc] = blk.samples[(size_t)r * blk.width + c];
            }
        }
    }
    if (!anyBlock) return false;
    for (size_t k = 0; k < covered.size(); k++) {
        if (!covered[k]) return false; // region not fully covered
    }
    return true;
}

static std::string predModeToString(PredMode mode) {
    switch (mode) {
        case MODE_INTRA: return "INTRA";
        case MODE_INTER: return "INTER";
        default: return "UNKNOWN";
    }
}

static std::string sliceTypeToString(SliceType type) {
    switch (type) {
        case I_SLICE: return "I";
        case P_SLICE: return "P";
        case B_SLICE: return "B";
        default: return "UNKNOWN";
    }
}

static std::string nalTypeToString(NalUnitType type) {
    switch (type) {
        case NAL_UNIT_CODED_SLICE_TRAIL_N: return "TRAIL_N";
        case NAL_UNIT_CODED_SLICE_TRAIL_R: return "TRAIL_R";
        case NAL_UNIT_CODED_SLICE_TSA_N:   return "TSA_N";
        case NAL_UNIT_CODED_SLICE_TSA_R:   return "TSA_R";
        case NAL_UNIT_CODED_SLICE_STSA_N:  return "STSA_N";
        case NAL_UNIT_CODED_SLICE_STSA_R:  return "STSA_R";
        case NAL_UNIT_CODED_SLICE_RADL_N:  return "RADL_N";
        case NAL_UNIT_CODED_SLICE_RADL_R:  return "RADL_R";
        case NAL_UNIT_CODED_SLICE_RASL_N:  return "RASL_N";
        case NAL_UNIT_CODED_SLICE_RASL_R:  return "RASL_R";
        case NAL_UNIT_CODED_SLICE_BLA_W_LP:   return "BLA_W_LP";
        case NAL_UNIT_CODED_SLICE_BLA_W_RADL: return "BLA_W_RADL";
        case NAL_UNIT_CODED_SLICE_BLA_N_LP:   return "BLA_N_LP";
        case NAL_UNIT_CODED_SLICE_IDR_W_RADL: return "IDR_W_RADL";
        case NAL_UNIT_CODED_SLICE_IDR_N_LP:   return "IDR_N_LP";
        case NAL_UNIT_CODED_SLICE_CRA:         return "CRA";
        default: return "OTHER";
    }
}

// Recursively collect CU data from a decoded TComDataCU
static CUData collectCU(TComDataCU* pCtu, UInt uiAbsPartIdx, UInt uiDepth) {
    CUData cu;
    cu.x = pCtu->getCUPelX() + g_auiRasterToPelX[g_auiZscanToRaster[uiAbsPartIdx]];
    cu.y = pCtu->getCUPelY() + g_auiRasterToPelY[g_auiZscanToRaster[uiAbsPartIdx]];
    cu.width = pCtu->getWidth(uiAbsPartIdx);
    cu.height = pCtu->getHeight(uiAbsPartIdx);
    cu.depth = uiDepth;
    cu.qp = pCtu->getQP(uiAbsPartIdx);
    cu.skip_flag = pCtu->getSkipFlag(uiAbsPartIdx);
    cu.merge_flag = pCtu->getMergeFlag(uiAbsPartIdx);
    cu.pred_mode = predModeToString(pCtu->getPredictionMode(uiAbsPartIdx));

    // Check if this CU is split (has children)
    UInt uiCurNumParts = pCtu->getTotalNumPart() >> (uiDepth << 1);
    UInt uiQNumParts = uiCurNumParts >> 2;

    // A CU is split if the split flag was set at this depth.
    // After decoding, we can check by seeing if depth at child indices is greater.
    if (uiDepth < pCtu->getSlice()->getSPS()->getLog2DiffMaxMinCodingBlockSize()) {
        // Check if the CU was split by looking at the next depth
        bool isSplit = false;
        if (uiAbsPartIdx + uiQNumParts * 4 <= pCtu->getTotalNumPart()) {
            for (UInt i = 0; i < 4; i++) {
                UInt childIdx = uiAbsPartIdx + i * uiQNumParts;
                if (childIdx < pCtu->getTotalNumPart() &&
                    pCtu->getDepth(childIdx) > uiDepth) {
                    isSplit = true;
                    break;
                }
            }
        }

        if (isSplit) {
            for (UInt i = 0; i < 4; i++) {
                UInt childIdx = uiAbsPartIdx + i * uiQNumParts;
                if (childIdx < pCtu->getTotalNumPart()) {
                    cu.children.push_back(collectCU(pCtu, childIdx, uiDepth + 1));
                }
            }
            return cu;
        }
    }

    // Leaf CU — collect PU and TU info
    PartSize partSize = pCtu->getPartitionSize(uiAbsPartIdx);

    // Determine number of PUs based on partition size
    if (cu.skip_flag) {
        // Skip mode: one merge PU
        PUData pu;
        pu.x = cu.x;
        pu.y = cu.y;
        pu.width = cu.width;
        pu.height = cu.height;
        pu.pred_mode = "SKIP";
        pu.inter_dir = pCtu->getInterDir(uiAbsPartIdx);
        pu.ref_idx_l0 = -1;
        pu.ref_idx_l1 = -1;
        pu.has_mv_l0 = false;
        pu.has_mv_l1 = false;
        pu.intra_luma_mode = -1;
        pu.intra_chroma_mode = -1;

        // Get MV from merge
        if (pu.inter_dir & 1) {
            TComMv mvL0 = pCtu->getCUMvField(REF_PIC_LIST_0)->getMv(uiAbsPartIdx);
            Int refIdxL0 = pCtu->getCUMvField(REF_PIC_LIST_0)->getRefIdx(uiAbsPartIdx);
            pu.has_mv_l0 = true;
            pu.mv_l0.x_qpel = mvL0.getHor();
            pu.mv_l0.y_qpel = mvL0.getVer();
            pu.ref_idx_l0 = refIdxL0;
        }
        if (pu.inter_dir & 2) {
            TComMv mvL1 = pCtu->getCUMvField(REF_PIC_LIST_1)->getMv(uiAbsPartIdx);
            Int refIdxL1 = pCtu->getCUMvField(REF_PIC_LIST_1)->getRefIdx(uiAbsPartIdx);
            pu.has_mv_l1 = true;
            pu.mv_l1.x_qpel = mvL1.getHor();
            pu.mv_l1.y_qpel = mvL1.getVer();
            pu.ref_idx_l1 = refIdxL1;
        }
        cu.pus.push_back(pu);
    } else if (pCtu->isIntra(uiAbsPartIdx)) {
        // Intra PU
        PUData pu;
        pu.x = cu.x;
        pu.y = cu.y;
        pu.width = cu.width;
        pu.height = cu.height;
        pu.pred_mode = "INTRA";
        pu.inter_dir = 0;
        pu.ref_idx_l0 = -1;
        pu.ref_idx_l1 = -1;
        pu.has_mv_l0 = false;
        pu.has_mv_l1 = false;
        pu.intra_luma_mode = pCtu->getIntraDir(CHANNEL_TYPE_LUMA, uiAbsPartIdx);
        pu.intra_chroma_mode = pCtu->getIntraDir(CHANNEL_TYPE_CHROMA, uiAbsPartIdx);
        cu.pus.push_back(pu);
    } else {
        // Inter PU(s) — handle different partition sizes
        UInt uiNumPU = 1;
        UInt uiPUWidth = cu.width;
        UInt uiPUHeight = cu.height;

        switch (partSize) {
            case SIZE_2Nx2N:
                uiNumPU = 1;
                break;
            case SIZE_2NxN:
                uiNumPU = 2;
                uiPUHeight = cu.height / 2;
                break;
            case SIZE_Nx2N:
                uiNumPU = 2;
                uiPUWidth = cu.width / 2;
                break;
            case SIZE_NxN:
                uiNumPU = 4;
                uiPUWidth = cu.width / 2;
                uiPUHeight = cu.height / 2;
                break;
            case SIZE_2NxnU:
                uiNumPU = 2;
                uiPUHeight = cu.height / 4;
                break;
            case SIZE_2NxnD:
                uiNumPU = 2;
                uiPUHeight = cu.height * 3 / 4;
                break;
            case SIZE_nLx2N:
                uiNumPU = 2;
                uiPUWidth = cu.width / 4;
                break;
            case SIZE_nRx2N:
                uiNumPU = 2;
                uiPUWidth = cu.width * 3 / 4;
                break;
            default:
                uiNumPU = 1;
                break;
        }

        for (UInt puIdx = 0; puIdx < uiNumPU; puIdx++) {
            PUData pu;
            pu.x = cu.x;
            pu.y = cu.y;
            pu.width = uiPUWidth;
            pu.height = uiPUHeight;

            // Adjust position for non-2Nx2N partitions
            if (partSize == SIZE_2NxN && puIdx == 1) pu.y += cu.height / 2;
            if (partSize == SIZE_Nx2N && puIdx == 1) pu.x += cu.width / 2;
            if (partSize == SIZE_NxN) {
                pu.x = cu.x + (puIdx % 2) * (cu.width / 2);
                pu.y = cu.y + (puIdx / 2) * (cu.height / 2);
            }
            if (partSize == SIZE_2NxnU) {
                if (puIdx == 1) { pu.y += cu.height / 4; pu.height = cu.height * 3 / 4; }
            }
            if (partSize == SIZE_2NxnD) {
                if (puIdx == 1) { pu.y += cu.height * 3 / 4; pu.height = cu.height / 4; }
            }
            if (partSize == SIZE_nLx2N) {
                if (puIdx == 1) { pu.x += cu.width / 4; pu.width = cu.width * 3 / 4; }
            }
            if (partSize == SIZE_nRx2N) {
                if (puIdx == 1) { pu.x += cu.width * 3 / 4; pu.width = cu.width / 4; }
            }

            pu.pred_mode = "INTER";
            UInt puPartIdx = uiAbsPartIdx;
            Int interDir = pCtu->getInterDir(puPartIdx);
            pu.inter_dir = interDir;
            pu.ref_idx_l0 = -1;
            pu.ref_idx_l1 = -1;
            pu.has_mv_l0 = false;
            pu.has_mv_l1 = false;
            pu.intra_luma_mode = -1;
            pu.intra_chroma_mode = -1;

            if (interDir & 1) {
                TComMv mvL0 = pCtu->getCUMvField(REF_PIC_LIST_0)->getMv(puPartIdx);
                Int refIdxL0 = pCtu->getCUMvField(REF_PIC_LIST_0)->getRefIdx(puPartIdx);
                pu.has_mv_l0 = true;
                pu.mv_l0.x_qpel = mvL0.getHor();
                pu.mv_l0.y_qpel = mvL0.getVer();
                pu.ref_idx_l0 = refIdxL0;
            }
            if (interDir & 2) {
                TComMv mvL1 = pCtu->getCUMvField(REF_PIC_LIST_1)->getMv(puPartIdx);
                Int refIdxL1 = pCtu->getCUMvField(REF_PIC_LIST_1)->getRefIdx(puPartIdx);
                pu.has_mv_l1 = true;
                pu.mv_l1.x_qpel = mvL1.getHor();
                pu.mv_l1.y_qpel = mvL1.getVer();
                pu.ref_idx_l1 = refIdxL1;
            }
            cu.pus.push_back(pu);
        }
    }

    // Collect TU info (simplified — one TU per leaf CU)
    TUData tu;
    tu.x = cu.x;
    tu.y = cu.y;
    tu.width = cu.width;
    tu.height = cu.height;
    tu.cbf_y = pCtu->getCbf(uiAbsPartIdx, COMPONENT_Y);
    tu.cbf_cb = pCtu->getCbf(uiAbsPartIdx, COMPONENT_Cb);
    tu.cbf_cr = pCtu->getCbf(uiAbsPartIdx, COMPONENT_Cr);

    // Extract quantized coefficients for this TU
    // The coefficient buffer in HM is a flat array covering the entire CTU.
    // For luma: coefficients are stored in raster-scan order of min-CU blocks,
    // each min-CU block having (minCUSize^2) coefficients.
    // The offset for a block at (x, y) within the CTU is:
    //   (y / minCUSize) * (ctuWidth / minCUSize) * (minCUSize^2)
    //   + (x / minCUSize) * (minCUSize^2)
    {
        const TComSPS* sps = pCtu->getSlice()->getSPS();
        const Int minCUSize = (1 << sps->getLog2MinCodingBlockSize());
        const Int ctuWidth = sps->getMaxCUWidth();
        const Int coeffBufSize = ctuWidth * ctuWidth;

        // Block position relative to CTU origin
        const Int blkX = cu.x - pCtu->getCUPelX();
        const Int blkY = cu.y - pCtu->getCUPelY();

        // Number of min-CU blocks per row in the CTU
        const Int minCUPerRow = ctuWidth / minCUSize;
        const Int minCUBlockSize = minCUSize * minCUSize;

        // Block position relative to CTU origin
        const Int blkInMinCU_X = blkX / minCUSize;
        const Int blkInMinCU_Y = blkY / minCUSize;

        // Luma coefficients
        if (tu.cbf_y) {
            TCoeff* coeffY = pCtu->getCoeff(COMPONENT_Y);
            Int numCoeffs = cu.width * cu.height;
            // Offset: start at the top-left min-CU block of this CU
            Int coeffOffset = (blkInMinCU_Y * minCUPerRow + blkInMinCU_X) * minCUBlockSize;
            if (coeffOffset >= 0 && coeffOffset + numCoeffs <= coeffBufSize) {
                tu.coeff_y.assign(coeffY + coeffOffset, coeffY + coeffOffset + numCoeffs);
            }
        }

        // Chroma coefficients (4:2:0 — half size in each dimension)
        const Int chromaWidth = cu.width >> 1;
        const Int chromaHeight = cu.height >> 1;
        const Int chromaBufSize = (ctuWidth >> 1) * (ctuWidth >> 1);
        const Int minChromaSize = (minCUSize >> 1) < 1 ? 1 : (minCUSize >> 1);
        const Int minChromaBlock = minChromaSize * minChromaSize;
        const Int minChromaPerRow = (ctuWidth >> 1) / minChromaSize;
        const Int chromaBlkX = (blkX >> 1) / minChromaSize;
        const Int chromaBlkY = (blkY >> 1) / minChromaSize;

        if (tu.cbf_cb && chromaWidth > 0) {
            TCoeff* coeffCb = pCtu->getCoeff(COMPONENT_Cb);
            Int numCoeffs = chromaWidth * chromaHeight;
            Int coeffOffset = (chromaBlkY * minChromaPerRow + chromaBlkX) * minChromaBlock;
            if (coeffOffset >= 0 && coeffOffset + numCoeffs <= chromaBufSize) {
                tu.coeff_cb.assign(coeffCb + coeffOffset, coeffCb + coeffOffset + numCoeffs);
            }
        }
        if (tu.cbf_cr && chromaWidth > 0) {
            TCoeff* coeffCr = pCtu->getCoeff(COMPONENT_Cr);
            Int numCoeffs = chromaWidth * chromaHeight;
            Int coeffOffset = (chromaBlkY * minChromaPerRow + chromaBlkX) * minChromaBlock;
            if (coeffOffset >= 0 && coeffOffset + numCoeffs <= chromaBufSize) {
                tu.coeff_cr.assign(coeffCr + coeffOffset, coeffCr + coeffOffset + numCoeffs);
            }
        }
    }

    // Collect reconstruction samples from the decoded picture
    {
        TComPic* pic = pCtu->getPic();
        if (pic) {
            TComPicYuv* recYuv = pic->getPicYuvRec();
            if (recYuv) {
                Int stride = recYuv->getStride(COMPONENT_Y);
                Int strideC = recYuv->getStride(COMPONENT_Cb);

                // Luma reconstruction
                if (tu.width > 0 && tu.height > 0) {
                    const Pel* recLuma = recYuv->getAddr(COMPONENT_Y);
                    if (recLuma) {
                        for (Int row = 0; row < tu.height; row++) {
                            for (Int col = 0; col < tu.width; col++) {
                                tu.recon_y.push_back(
                                    static_cast<int16_t>(recLuma[(tu.y + row) * stride + (tu.x + col)])
                                );
                            }
                        }
                    }
                }

                // Chroma reconstruction (4:2:0)
                Int chromaW = tu.width >> 1;
                Int chromaH = tu.height >> 1;
                if (chromaW > 0 && chromaH > 0) {
                    const Pel* recCb = recYuv->getAddr(COMPONENT_Cb);
                    const Pel* recCr = recYuv->getAddr(COMPONENT_Cr);
                    Int chromaX = tu.x >> 1;
                    Int chromaY = tu.y >> 1;
                    if (recCb) {
                        for (Int row = 0; row < chromaH; row++) {
                            for (Int col = 0; col < chromaW; col++) {
                                tu.recon_cb.push_back(
                                    static_cast<int16_t>(recCb[(chromaY + row) * strideC + (chromaX + col)])
                                );
                            }
                        }
                    }
                    if (recCr) {
                        for (Int row = 0; row < chromaH; row++) {
                            for (Int col = 0; col < chromaW; col++) {
                                tu.recon_cr.push_back(
                                    static_cast<int16_t>(recCr[(chromaY + row) * strideC + (chromaX + col)])
                                );
                            }
                        }
                    }
                }
            }
        }
    }

    // Collect prediction samples captured during reconstruction
    {
        std::vector<int16_t> pred;
        if (getPrediction(tu.x, tu.y, tu.width, tu.height, COMPONENT_Y, pred)) {
            tu.prediction_y = pred;
        }
        if (getPrediction(tu.x >> 1, tu.y >> 1, tu.width >> 1, tu.height >> 1, COMPONENT_Cb, pred)) {
            tu.prediction_cb = pred;
        }
        if (getPrediction(tu.x >> 1, tu.y >> 1, tu.width >> 1, tu.height >> 1, COMPONENT_Cr, pred)) {
            tu.prediction_cr = pred;
        }
    }

    cu.tus.push_back(tu);

    return cu;
}

// Collect a CTU's data after decode + decompress
CTUData collectCTU(TComDataCU* pCtu) {
    CTUData ctu;
    ctu.address = pCtu->getCtuRsAddr();
    ctu.x = pCtu->getCUPelX();
    ctu.y = pCtu->getCUPelY();
    ctu.width = pCtu->getSlice()->getSPS()->getMaxCUWidth();
    ctu.height = pCtu->getSlice()->getSPS()->getMaxCUHeight();

    // Start recursive collection from the root
    CUData rootCU = collectCU(pCtu, 0, 0);
    ctu.cus.push_back(rootCU);

    return ctu;
}

// Collect a picture's data
PictureData collectPicture(TComPic* pcPic) {
    PictureData pic;
    TComSlice* pcSlice = pcPic->getSlice(pcPic->getCurrSliceIdx());

    pic.poc = pcPic->getPOC();
    pic.temporal_id = pcSlice->getTLayer();
    pic.slice_type = sliceTypeToString(pcSlice->getSliceType());
    pic.nal_type = nalTypeToString(pcSlice->getNalUnitType());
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
