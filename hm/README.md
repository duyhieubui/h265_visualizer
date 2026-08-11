# HM HEVC Reference Software

## Version

- **Tag:** HM-18.0
- **Source:** `https://vcgit.hhi.fraunhofer.de/jvet/HM.git`

## Setup

```bash
git clone --branch HM-18.0 --depth 1 https://vcgit.hhi.fraunhofer.de/jvet/HM.git third_party/HM
```

## Build (out-of-source, in-tree)

```bash
cmake -S third_party/HM -B build/hm
cmake --build build/hm
```

HM executables and libraries are placed under `build/hm/`.

## Patches

Custom tracing patches live in `hm/patches/`:
- `decoder_trace.patch` — decoder instrumentation
- `encoder_trace.patch` — encoder instrumentation

The trace writer interface is in `hm/trace/TraceWriter.{h,cpp}`.
