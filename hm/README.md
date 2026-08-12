# HM HEVC Reference Software

## Version

- **Tag:** HM-18.0
- **Source:** `https://vcgit.hhi.fraunhofer.de/jvet/HM.git`

## Build Prerequisites

- **CMake** >= 3.5 (tested with CMake 4.4.2)
- **GCC** >= 13 (tested with MinGW GCC 16.1.0 on Windows)
- No external msgpack-c or libzstd required — the trace writer uses a
  built-in `MsgpackBuffer` class that emits raw msgpack. zstd compression
  is applied on the Python side by `TraceReader`.

## Setup

```bash
# Clone HM-18.0 (or use the setup script)
python hm/setup_hm.py clone

# Or manually:
git clone --branch HM-18.0 --depth 1 https://vcgit.hhi.fraunhofer.de/jvet/HM.git third_party/HM
```

## Apply Patches

Patches are applied directly to the HM source tree. They live in
`hm/patches/`:

```bash
cd third_party/HM

# 1. CMake integration (adds TraceWriter/TraceCollector to TLibCommon build)
git apply ../../hm/patches/cmake_trace_integration.patch

# 2. GCC 16 compatibility (suppresses warnings-as-errors for array-bounds etc.)
git apply ../../hm/patches/gcc16_compat.patch

# 3. Decoder instrumentation
git apply ../../hm/patches/decoder_trace.patch

# 4. Encoder instrumentation (apply LAST, after decoder flow works)
git apply ../../hm/patches/encoder_trace.patch
```

## Build (out-of-source, in-tree)

```bash
# Using setup script:
python hm/setup_hm.py build

# Or manually (Windows / MinGW):
cmake -S third_party/HM -B build/hm -G "MinGW Makefiles" ^
  -DCMAKE_C_COMPILER=gcc ^
  -DCMAKE_CXX_COMPILER=g++ ^
  -DCMAKE_MAKE_PROGRAM=<path-to-mingw32-make.exe>

cmake --build build/hm --config Release
```

HM executables are placed under:
```
third_party/HM/bin/mgwmake/gcc-mingw-16.1/x86_64/release/
```

Key executables:
- `TAppDecoder.exe` — HEVC decoder with trace output
- `TAppEncoder.exe` — HEVC encoder with trace output

> **Note:** MinGW runtime DLLs are not in the exe directory. The Python
> backend (`backend/hm_paths.py:get_hm_environment()`) adds the MinGW bin
> directory to PATH when invoking HM subprocesses.

## Patches

| Patch | Purpose |
|-------|---------|
| `cmake_trace_integration.patch` | Adds TraceWriter/TraceCollector/EncTraceCollector to HM CMake build |
| `gcc16_compat.patch` | Suppresses GCC 16 warnings-as-errors (array-bounds, stringop-overflow, unused-but-set-variable) |
| `decoder_trace.patch` | Decoder instrumentation: CU/PU/TU tree, coefficients, reconstruction samples |
| `encoder_trace.patch` | Encoder instrumentation: original samples, mode candidates with RD cost/bits/distortion |

## Trace Writer

C++ trace files in `hm/trace/`:

| File | Purpose |
|------|---------|
| `TraceWriter.h` | Trace structs (Header, MVData, PUData, TUData, ModeCandidate, CUData, CTUData, PictureData) + TraceWriter class |
| `TraceWriter.cpp` | `MsgpackBuffer` encoder with `write_bin_raw`, `encode_array_i16`, all `encode_*` functions |
| `TraceCollector.cpp` | Decoder-side CU/PU/TU collection + reconstruction samples from `getPicYuvRec()` |
| `EncTraceCollector.cpp` | Encoder-side mode decision + original samples from `getPicYuvOrg()`, `collectEncCU`/`collectEncCTU` |

The trace writer emits raw msgpack (no zstd). The Python `TraceReader`
(`backend/trace_reader.py`) auto-detects zstd vs raw msgpack via magic
bytes `0x28 0xB5 0x2F 0xFD` and decompresses transparently.

## Instrumentation Points (HM-18.0)

Verified against HM-18.0 source:

| Function | File | Purpose |
|----------|------|---------|
| `TDecTop::decode()` | TDecTop.cpp | NAL unit dispatch |
| `TDecSlice::decompressSlice()` | TDecSlice.cpp | CTU decode loop |
| `TDecCu::decompressCtu()` | TDecCu.cpp | Reconstruct CTU |
| `TDecCu::xDecodeCU()` | TDecCu.cpp | Recursive CU decode |
| `TEncCu::xCompressCU()` | TEncCu.cpp | Recursive CU compression + mode decision |
| `TEncSlice::compressSlice()` | TEncSlice.cpp | CTU encode loop |
| `TComPic::getPicYuvRec()` | TComPic.h | Decoder reconstruction samples |
| `TComPic::getPicYuvOrg()` | TComPic.h | Encoder original input samples |
| `TComPicYuv::getStride(ComponentID)` | TComPicYuv.h | Sample stride per component |
| `TComPicYuv::getAddr(ComponentID)` | TComPicYuv.h | Sample base address per component |
