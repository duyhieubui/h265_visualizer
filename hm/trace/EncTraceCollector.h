// EncTraceCollector.h - Encoder trace collection API used from instrumented
// encoder code. Implemented in EncTraceCollector.cpp (included from TEncCu.cpp)
// plus the intra-search capture implemented here so TEncSearch.cpp can call it.
//
// All functions are idempotent when tracing is disabled: the GUI only reads
// normalized trace data produced by TraceWriter; HM internals never leak to
// Python.

#ifndef ENC_TRACE_COLLECTOR_H
#define ENC_TRACE_COLLECTOR_H

#include "TraceWriter.h"
#include "TypeDef.h"

namespace trace {

// ---- Intra search capture (spec §17) ----
//
// estIntraPredLumaQT first evaluates every intra mode with a cheap SATD-based
// cost. recordIntraMode is called once per mode in that first-pass loop with
// the predicted block already written by predIntraAng, so the trace stores the
// full 35-mode candidate table plus each mode's prediction. encEndIntraSearch
// marks which mode the search actually selected (the second-pass winner).

// Begin capturing the intra candidate list for one PU region. Any previous
// list for the exact same region is replaced (a region is only searched once
// in the final tree).
void encBeginIntraSearch(Int x, Int y, Int width, Int height);

// Record one first-pass intra candidate for the region opened by the most
// recent encBeginIntraSearch.
//   intraMode  - luma intra direction (0..34)
//   sad, satd  - first-pass distortion (SATD via Hadamard when not bypassed)
//   bits       - estimated mode bits
//   lambda     - first-pass sqrt lambda
//   cost       - first-pass cost (satd + bits * lambda)
//   pred       - predicted luma block written by predIntraAng (row-major)
//   stride     - row stride of pred
void recordIntraMode(Int intraMode, Int sad, Int satd, Int bits,
                     Double lambda, Double cost,
                     const Pel* pred, Int stride, Int predWidth, Int predHeight);

// Finalize the current region's intra list after the search completes,
// marking the mode that was actually selected.
void encEndIntraSearch(Int selectedMode);

// Look up the intra candidate list recorded for a region (frame coords).
std::vector<IntraCandidate> intraCandidatesForRegion(Int x, Int y, Int width, Int height);

// ---- MVP (AMVP) candidate capture (spec §16 "MVP candidate", §21 "AMVP") ----
//
// TEncSearch::xEstimateMvPredAMVP fills the AMVP candidate list and picks the
// best by template-matching cost. encBeginMvpSearch starts a region's capture,
// recordMvpCandidate stores one candidate (MV + template cost), and
// encEndMvpSearch marks the chosen index and ranks by cost.

// Begin capturing the AMVP candidate list for one PU region and reference list.
void encBeginMvpSearch(Int x, Int y, Int width, Int height, Int refList, Int refIdx);

// Record one AMVP candidate for the region opened by the most recent
// encBeginMvpSearch.
//   mvpIdx        - candidate index within the AMVP list
//   mvX, mvY      - candidate motion vector (quarter-pel)
//   templateCost  - template-matching cost (distortion)
void recordMvpCandidate(Int mvpIdx, Int mvX, Int mvY, Int templateCost);

// Update the template-matching cost of a previously recorded candidate (the
// AMVP search computes costs incrementally after the list is filled).
void updateMvpCandidateCost(Int mvpIdx, Int templateCost);

// Finalize the current region's MVP list, marking the chosen candidate.
void encEndMvpSearch(Int selectedIdx);

// Look up the MVP candidate list recorded for a region (frame coords).
std::vector<MvpCandidate> mvpCandidatesForRegion(Int x, Int y, Int width, Int height);

// ---- Motion search history (spec §21 "integer/fractional motion search") ----
//
// TEncSearch::xMotionEstimation runs an integer search (TZ diamond) followed by
// a fractional (half/quarter-pel) refinement. Every time the best-so-far cost
// improves during the integer search a MotionCandidate is recorded; the final
// fractional MV is appended as stage 1. The trajectory shows how the encoder
// converged from the median predictor to the chosen MV.

// Begin capturing the motion search trajectory for one PU region + ref list.
void encBeginMotionSearch(Int x, Int y, Int width, Int height, Int refList, Int refIdx);

// Record a best-so-far improvement of the integer search (quarter-pel MV).
void recordMotionBest(Int mvX, Int mvY, Int cost);

// Finalize with the final fractional MV (quarter-pel). Appends the chosen
// point and marks it selected.
void encEndMotionSearch(Int mvX, Int mvY, Int cost);

// Look up the motion search trajectory recorded for a region (frame coords).
std::vector<MotionCandidate> motionCandidatesForRegion(Int x, Int y, Int width, Int height);

// RDOQ decision capture (spec §21 "RDOQ") lives in TracePrediction.h +
// TraceCollector.cpp so it links in both decoder and encoder builds. The
// encoder collector calls trace::clearRdoqData() per CTU and attaches
// trace::rdoqDataForRegion(...) to each CU as cu.rdoq_data.

} // namespace trace

#endif // ENC_TRACE_COLLECTOR_H
