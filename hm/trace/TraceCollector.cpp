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

// Per-TU decoded data stash (quantized coefficients + inverse-transformed
// residual), captured at the TU leaf sites in TDecCu/TComTrQuant. Same
// lifetime and keying as the prediction stash.
namespace {
struct TUBlock {
    Int x, y, width, height;
    ComponentID comp;
    std::vector<int32_t> coeff;
    std::vector<int16_t> residual;
};

std::vector<TUBlock> g_tuBlocks;
}

static const TUBlock* findTUBlock(Int x, Int y, Int width, Int height, ComponentID comp) {
    for (size_t i = 0; i < g_tuBlocks.size(); i++) {
        const TUBlock& b = g_tuBlocks[i];
        if (b.x == x && b.y == y && b.width == width && b.height == height && b.comp == comp) {
            return &b;
        }
    }
    return NULL;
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
    g_tuBlocks.clear();
    g_predictionCaptureActive = true;
}

void endCTU() {
    g_predictionCaptureActive = false;
    g_predictionBlocks.clear();
    g_tuBlocks.clear();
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

bool getPredictionRegion(Int x, Int y, Int width, Int height,
                         ComponentID compID, std::vector<int16_t>& out) {
    if (width <= 0 || height <= 0) return false;
    const PredictionBlock* container = NULL;
    for (size_t i = 0; i < g_predictionBlocks.size(); i++) {
        const PredictionBlock& b = g_predictionBlocks[i];
        if (b.comp != compID) continue;
        if (b.x <= x && b.y <= y &&
            b.x + b.width >= x + width &&
            b.y + b.height >= y + height) {
            container = &b;
            break;
        }
    }
    if (!container) return false;
    out.assign((size_t)width * (size_t)height, 0);
    for (Int r = 0; r < height; r++) {
        for (Int c = 0; c < width; c++) {
            const Int sr = (Int)(y - container->y) + r;
            const Int sc = (Int)(x - container->x) + c;
            out[(size_t)r * width + c] =
                container->samples[(size_t)sr * container->width + sc];
        }
    }
    return true;
}

void captureTU(Int x, Int y, Int width, Int height,
               ComponentID compID, const TCoeff* coeff,
               const Pel* residual, Int residualStride) {
    if (!g_predictionCaptureActive) return;
    if (width <= 0 || height <= 0) return;
    TUBlock blk;
    blk.x = x;
    blk.y = y;
    blk.width = width;
    blk.height = height;
    blk.comp = compID;
    if (coeff) {
        blk.coeff.reserve((size_t)width * (size_t)height);
        for (Int i = 0; i < width * height; i++) {
            blk.coeff.push_back(static_cast<int32_t>(coeff[i]));
        }
    }
    if (residual) {
        blk.residual.reserve((size_t)width * (size_t)height);
        for (Int row = 0; row < height; row++) {
            const Pel* resiRow = residual + (size_t)row * residualStride;
            for (Int col = 0; col < width; col++) {
                blk.residual.push_back(static_cast<int16_t>(resiRow[col]));
            }
        }
    }
    g_tuBlocks.push_back(blk);
}

bool getTUData(Int x, Int y, Int width, Int height,
               ComponentID compID, std::vector<int32_t>& coeffOut,
               std::vector<int16_t>& residualOut) {
    const TUBlock* b = findTUBlock(x, y, width, height, compID);
    if (b) {
        coeffOut = b->coeff;
        residualOut = b->residual;
        return true;
    }
    return false;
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

// Recursively collect the transform quadtree of a leaf CU, one TU per actual
// transform block. Mirrors HM's transform tree (TComTURecurse): a node at
// relative depth d is a leaf iff getTransformIdx(nodePartIdx) == d, otherwise
// it quad-splits into four children. Asymmetric RQT — different split depths
// in different branches — is handled naturally.
static void collectTU(TComDataCU* pCtu,
                      const TComPicYuv* recYuv,
                      const Pel* recLuma, const Pel* recCb, const Pel* recCr,
                      Int stride, Int strideC,
                      UInt partIdx,       // node top-left partition (z-scan, 4x4 units)
                      Int nodeX, Int nodeY,   // node top-left luma frame coords
                      UInt size,          // node luma size
                      UInt depthRel,      // relative transform depth
                      UInt siblingIdx,    // 0..3 index within the parent node
                      UInt parentPartIdx, Int parentX, Int parentY, UInt parentSize,
                      std::vector<TUData>& out) {
    const Bool isLeaf = (size <= 4) || (pCtu->getTransformIdx(partIdx) == depthRel);
    if (isLeaf) {
        TUData tu;
        tu.x = nodeX;
        tu.y = nodeY;
        tu.width = size;
        tu.height = size;
        tu.cbf_y = pCtu->getCbf(partIdx, COMPONENT_Y, depthRel);

        // Chroma geometry. The chroma TU is half the luma size; a 4x4 luma TU
        // (4:2:0/4:2:2) steps the chroma TU up to its parent, coded once.
        const ChromaFormat chFmt = pCtu->getPic()->getChromaFormat();
        const UInt csx = ::getComponentScaleX(COMPONENT_Cb, chFmt);
        const UInt csy = ::getComponentScaleY(COMPONENT_Cb, chFmt);
        Bool hasChroma = true;
        Int chromaW = (Int)(size >> csx);
        Int chromaH = (Int)(size >> csy);
        Int chromaX = nodeX >> csx;
        Int chromaY = nodeY >> csy;
        UInt chromaPartIdx = partIdx;
        UInt chromaCbfDepth = depthRel;
        if (chromaW < 4 || chromaH < 4) {
            hasChroma = (siblingIdx == 0);
            chromaW = (Int)(parentSize >> csx);
            chromaH = (Int)(parentSize >> csy);
            chromaX = parentX >> csx;
            chromaY = parentY >> csy;
            chromaPartIdx = parentPartIdx;
            chromaCbfDepth = (depthRel > 0) ? (depthRel - 1) : 0;
        }
        if (hasChroma && chromaW > 0 && chromaH > 0) {
            tu.cbf_cb = pCtu->getCbf(chromaPartIdx, COMPONENT_Cb, chromaCbfDepth);
            tu.cbf_cr = pCtu->getCbf(chromaPartIdx, COMPONENT_Cr, chromaCbfDepth);
        }

        // Coefficients and inverse-transformed residual, captured at the TU
        // leaf sites (exact HM pointers) — no buffer-layout reconstruction.
        std::vector<int32_t> coeffTmp;
        std::vector<int16_t> resiTmp;
        if (getTUData(nodeX, nodeY, (Int)size, (Int)size, COMPONENT_Y, coeffTmp, resiTmp)) {
            tu.coeff_y = coeffTmp;
            tu.residual_y = resiTmp;
        }
        if (hasChroma && chromaW > 0 && chromaH > 0) {
            if (getTUData(chromaX, chromaY, chromaW, chromaH, COMPONENT_Cb, coeffTmp, resiTmp)) {
                tu.coeff_cb = coeffTmp;
                tu.residual_cb = resiTmp;
            }
            if (getTUData(chromaX, chromaY, chromaW, chromaH, COMPONENT_Cr, coeffTmp, resiTmp)) {
                tu.coeff_cr = coeffTmp;
                tu.residual_cr = resiTmp;
            }
        }

        // Reconstruction samples from the decoded picture
        if (recLuma) {
            for (Int row = 0; row < (Int)size; row++) {
                for (Int col = 0; col < (Int)size; col++) {
                    tu.recon_y.push_back(
                        static_cast<int16_t>(recLuma[(nodeY + row) * stride + (nodeX + col)])
                    );
                }
            }
        }
        if (hasChroma && chromaW > 0 && chromaH > 0) {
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

        // Prediction samples captured during reconstruction. Exact/assembled
        // lookup first (intra leaf TUs); fall back to cropping the enclosing
        // block for inter TUs (motion compensation captures once per CU).
        std::vector<int16_t> pred;
        if (!getPrediction(nodeX, nodeY, (Int)size, (Int)size, COMPONENT_Y, pred)) {
            pred.clear();
            getPredictionRegion(nodeX, nodeY, (Int)size, (Int)size, COMPONENT_Y, pred);
        }
        if (!pred.empty()) {
            tu.prediction_y = pred;
        }
        if (hasChroma && chromaW > 0 && chromaH > 0) {
            if (!getPrediction(chromaX, chromaY, chromaW, chromaH, COMPONENT_Cb, pred)) {
                pred.clear();
                getPredictionRegion(chromaX, chromaY, chromaW, chromaH, COMPONENT_Cb, pred);
            }
            if (!pred.empty()) {
                tu.prediction_cb = pred;
            }
            pred.clear();
            if (getPrediction(chromaX, chromaY, chromaW, chromaH, COMPONENT_Cr, pred)) {
                tu.prediction_cr = pred;
            } else {
                pred.clear();
                getPredictionRegion(chromaX, chromaY, chromaW, chromaH, COMPONENT_Cr, pred);
                if (!pred.empty()) {
                    tu.prediction_cr = pred;
                }
            }
        }

        out.push_back(tu);
        return;
    }

    // Quad-split into four children (TL, TR, BL, BR).
    const UInt numParts = (size / 4) * (size / 4);
    const UInt childPartStride = numParts / 4;
    const UInt childSize = size / 2;
    const Int half = (Int)childSize;
    for (UInt i = 0; i < 4; i++) {
        const Int dx = (i % 2) ? half : 0;
        const Int dy = (i / 2) ? half : 0;
        collectTU(pCtu, recYuv, recLuma, recCb, recCr, stride, strideC,
                  partIdx + i * childPartStride,
                  nodeX + dx, nodeY + dy, childSize, depthRel + 1, i,
                  partIdx, nodeX, nodeY, size, out);
    }
}

// Crop the inter prediction samples for a PU from the CU-level capture made
// in TDecCu::xReconInter after motion compensation. The final prediction is
// what the residual is added to; for uni-prediction the same block is also
// recorded against the active list.
static void collectPUInterPrediction(PUData& pu) {
    std::vector<int16_t> pred;
    if (!getPredictionRegion(pu.x, pu.y, pu.width, pu.height, COMPONENT_Y, pred)) {
        return;
    }
    pu.prediction_final = pred;
    if (pu.inter_dir == 1) {
        pu.prediction_l0 = pred;
    } else if (pu.inter_dir == 2) {
        pu.prediction_l1 = pred;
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
        collectPUInterPrediction(pu);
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
            collectPUInterPrediction(pu);
            cu.pus.push_back(pu);
        }
    }

    // Collect TU info — one TU per actual transform block, recursing the
    // transform quadtree (handles asymmetric RQT). Coeff/residual/recon/pred
    // are looked up from the capture stashes or the decoded picture.
    const UInt cuSize = cu.width;

    TComPic* pic = pCtu->getPic();
    TComPicYuv* recYuv = pic ? pic->getPicYuvRec() : NULL;
    const Pel* recLuma = recYuv ? recYuv->getAddr(COMPONENT_Y) : NULL;
    const Pel* recCb = recYuv ? recYuv->getAddr(COMPONENT_Cb) : NULL;
    const Pel* recCr = recYuv ? recYuv->getAddr(COMPONENT_Cr) : NULL;
    const Int stride = recYuv ? recYuv->getStride(COMPONENT_Y) : 0;
    const Int strideC = recYuv ? recYuv->getStride(COMPONENT_Cb) : 0;

    collectTU(pCtu, recYuv, recLuma, recCb, recCr, stride, strideC,
              uiAbsPartIdx, cu.x, cu.y, cuSize, 0, 0,
              uiAbsPartIdx, cu.x, cu.y, cuSize, cu.tus);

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

// ---- RDOQ decision stash (encoder trace, spec §21) ----
//
// recordRdoqData is called from TComTrQuant::xQuant (TLibCommon), which both the
// decoder and encoder link. The stash lives here so the symbol resolves in both
// executables. The encoder collector clears it per CTU and reads it back via
// rdoqDataForRegion.
namespace {

struct RdoqEntry {
    Int x, y, width, height;
    Int component;
    RdoqData data;
};

std::vector<RdoqEntry> g_rdoqEntries;

} // namespace

void recordRdoqData(Int x, Int y, Int width, Int height, Int component,
                    Bool rdoqApplied, Int nnz, Int absSum) {
    if (width <= 0 || height <= 0) return;
    for (size_t i = 0; i < g_rdoqEntries.size(); i++) {
        RdoqEntry& e = g_rdoqEntries[i];
        if (e.x == x && e.y == y && e.width == width && e.height == height &&
            e.component == component) {
            e.data.rdoq_applied = rdoqApplied;
            e.data.nnz = nnz;
            e.data.abs_sum = absSum;
            return;
        }
    }
    RdoqEntry e;
    e.x = x; e.y = y; e.width = width; e.height = height;
    e.component = component;
    e.data.x = x; e.data.y = y; e.data.width = width; e.data.height = height;
    e.data.component = component;
    e.data.rdoq_applied = rdoqApplied;
    e.data.nnz = nnz;
    e.data.abs_sum = absSum;
    g_rdoqEntries.push_back(e);
}

std::vector<RdoqData> rdoqDataForRegion(Int x, Int y, Int width, Int height) {
    std::vector<RdoqData> out;
    for (size_t i = 0; i < g_rdoqEntries.size(); i++) {
        const RdoqEntry& e = g_rdoqEntries[i];
        if (e.x == x && e.y == y && e.width == width && e.height == height) {
            out.push_back(e.data);
        }
    }
    return out;
}

void clearRdoqData() {
    g_rdoqEntries.clear();
}

} // namespace trace
