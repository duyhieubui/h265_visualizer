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

} // namespace trace

#endif // ENC_TRACE_COLLECTOR_H
