# HM HEVC Reference Software

## Version

- **Tag:** HM-18.0
- **Source:** `https://vcgit.hhi.fraunhofer.de/jvet/HM.git`

## Build Prerequisites

- **CMake** >= 3.5
- **C++11 compiler** (MSVC, GCC, or Clang)
- **msgpack-c** (for trace serialization) — not yet linked
- **libzstd** (for trace compression) — not yet linked

On Windows: install Visual Studio with C++ workload and CMake
(either via VS installer or standalone from cmake.org).

## Setup

```bash
# Clone HM-18.0 (or use the setup script)
python hm/setup_hm.py clone

# Or manually:
git clone --branch HM-18.0 --depth 1 https://vcgit.hhi.fraunhofer.de/jvet/HM.git third_party/HM
```

## Apply Patches

```bash
cd third_party/HM

# CMake integration (adds TraceWriter.cpp to TLibCommon build)
git apply ../../hm/patches/cmake_trace_integration.patch

# Decoder instrumentation
git apply ../../hm/patches/decoder_trace.patch

# Encoder instrumentation (apply LAST, after decoder flow works)
git apply ../../hm/patches/encoder_trace.patch
```

## Build (out-of-source, in-tree)

```bash
# Using setup script:
python hm/setup_hm.py build

# Or manually:
cmake -S third_party/HM -B build/hm -DCMAKE_BUILD_TYPE=Release
cmake --build build/hm
```

HM executables (TAppDecoder, TAppEncoder) are placed under `build/hm/`.

## Patches

Custom tracing patches live in `hm/patches/`:
- `cmake_trace_integration.patch` — adds TraceWriter to HM CMake build
- `decoder_trace.patch` — decoder instrumentation (verified HM-18.0 function names)
- `encoder_trace.patch` — encoder instrumentation (RDO/mode-search)

## Trace Writer

The trace writer interface is in `hm/trace/TraceWriter.{h,cpp}`.
It emits msgpack+zstd trace files (`.hmtrace`) that the Python
`TraceReader` consumes. The writer implements a minimal binary encoder
and will be linked against msgpack-c and libzstd in production builds.

## Instrumentation Points (HM-18.0)

Verified against HM-18.0 source:

| Function | File | Purpose |
|----------|------|---------|
| `TDecTop::decode()` | TDecTop.cpp:843 | NAL unit dispatch |
| `TDecSlice::decompressSlice()` | TDecSlice.cpp:71 | CTU decode loop |
| `TDecCu::decodeCtu()` | TDecCu.cpp:142 | Entropy-decode CTU |
| `TDecCu::decompressCtu()` | TDecCu.cpp:162 | Reconstruct CTU |
| `TDecCu::xDecodeCU()` | TDecCu.cpp:189 | Recursive CU decode |
| `TDecEntropy::decodeSkipFlag()` | TDecEntropy.cpp:58 | Skip flag |
| `TDecEntropy::decodePredMode()` | TDecEntropy.cpp:102 | Pred mode (I/P/B) |
| `TDecEntropy::decodeIntraDirModeLuma()` | TDecEntropy.cpp:153 | Intra luma mode |
| `TDecEntropy::decodeMvdPU()` | TDecEntropy.cpp:352 | Motion vector diff |
| `TDecEntropy::decodeCoeff()` | TDecEntropy.cpp:638 | Coefficients |
| `TComPrediction::motionCompensation()` | TComPrediction.cpp:495 | MC |
| `TComTrQuant::invTransformNxN()` | TComTrQuant.cpp:1537 | Inverse transform |
