// TracePrediction.h - Capture hook for prediction samples during HM decode
//
// Prediction samples are transient in HM: they are written into the
// reconstruction YUV buffers (m_ppcYuvReco) and immediately overwritten by
// the residual-addition step. To expose them in the normalized trace we
// copy them out at reconstruction time into a per-CTU stash keyed by
// absolute pixel position. The trace collector (TraceCollector.cpp) then
// reads the stash when building TUData.
//
// Coordinate convention: all (x, y, width, height) arguments are in the
// sample space of the given component (luma coords for COMPONENT_Y,
// component-scaled coords for chroma). The caller is responsible for
// applying the chroma scale.
//
// This header is included from the instrumented decoder (TDecCu.cpp) and
// from the trace collector. It only depends on HM types.

#ifndef TRACE_PREDICTION_H
#define TRACE_PREDICTION_H

#include "TraceWriter.h"
#include "TypeDef.h"

#include <vector>

namespace trace {

// Begin a new CTU's prediction capture. Clears the stash.
void beginCTU(Int x, Int y, Int width, Int height);

// End prediction capture for the current CTU.
void endCTU();

// Copy prediction samples into the stash.
//   x, y            — absolute position of the block, in the component's sample space
//   width, height   — size of the block, in the component's sample space
//   compID          — COMPONENT_Y / COMPONENT_Cb / COMPONENT_Cr
//   src, stride     — source sample array (already component-scaled stride)
void capturePrediction(Int x, Int y, Int width, Int height,
                       ComponentID compID, const Pel* src, Int stride);

// Look up captured prediction samples for a TU region (component coords).
// Returns false if no matching block was captured.
bool getPrediction(Int x, Int y, Int width, Int height,
                   ComponentID compID, std::vector<int16_t>& out);

// Crop prediction samples for a sub-region out of a captured block that
// contains it (used for inter PUs: motion compensation captures once per CU,
// and each PU is a sub-region of that capture). Exact matches also succeed.
// Returns false if no containing block was captured.
bool getPredictionRegion(Int x, Int y, Int width, Int height,
                         ComponentID compID, std::vector<int16_t>& out);

// Copy per-TU decoded data into the stash. Both the quantized coefficients
// and the inverse-transformed residual are transient during reconstruction,
// so they are captured at the exact TU leaf sites (TDecCu::xIntraRecBlk and
// TComTrQuant::invRecurTransformNxN) where HM holds the precise pointers.
//   x, y            — absolute position of the block, in the component's sample space
//   width, height   — size of the block, in the component's sample space
//   compID          — COMPONENT_Y / COMPONENT_Cb / COMPONENT_Cr
//   coeff           — pointer to the TU's quantized coefficients (raster order),
//                     or NULL if the TU has no residual (cbf == 0)
//   residual, stride — inverse-transformed residual sample array
void captureTU(Int x, Int y, Int width, Int height,
               ComponentID compID, const TCoeff* coeff,
               const Pel* residual, Int residualStride);

// Look up captured per-TU data for a region (component coords).
// Returns false if no matching block was captured. coeffOut is empty when
// the TU has no residual (cbf == 0).
bool getTUData(Int x, Int y, Int width, Int height,
               ComponentID compID, std::vector<int32_t>& coeffOut,
               std::vector<int16_t>& residualOut);

// ---- RDOQ decision capture (encoder, spec §21) ----
//
// TComTrQuant::xQuant quantizes each TU+component, applying RDOQ when enabled.
// recordRdoqData stores one record per quantized block (keyed by luma frame
// coords + component) so the encoder trace can show whether RDOQ was used and
// how many coefficients survived.

// Record an RDOQ decision. Replaces any previous entry for the same region+
// component (last quantization of a region wins).
void recordRdoqData(Int x, Int y, Int width, Int height, Int component,
                    Bool rdoqApplied, Int nnz, Int absSum);

// Look up the RDOQ records captured for a luma region (frame coords).
std::vector<RdoqData> rdoqDataForRegion(Int x, Int y, Int width, Int height);

// Clear the RDOQ record stash (called per CTU by the encoder collector).
void clearRdoqData();

} // namespace trace

#endif // TRACE_PREDICTION_H
