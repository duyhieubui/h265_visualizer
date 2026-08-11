# AGENTS.md

## Status

Greenfield repo. No source code, manifests, config, or git history yet. The only
authoritative source is **`docs/hevc_visualizer__spec.md`** — read it before doing
anything. `README.md` is empty. This project is not yet a git repo; `git init` on
first change (see Git workflow below).

## What this project is

Desktop app in Python (PyQt6) for inspecting/visualizing H.265/HEVC bitstreams,
integrated with the **HM HEVC reference software**. Source repo:
`https://vcgit.hhi.fraunhofer.de/jvet/HM.git`. Target tag: **HM-18.0** (overrides
spec §31's HM 16.x guidance by user request). Pin the exact tag in `hm/README.md`
when vendoring.
Two modes: generic bitstream analysis + HM encoder-trace analysis (sidecar `.hmtrace`).

Tech stack (per spec): Python 3.11+, PyQt6 (PyQt5 compat optional — prefer PyQt6
if compat gets complex), numpy, msgpack, zstandard. Native/C++ HM bridge via CMake.

## Architecture rules (do not violate)

- **GUI talks only to the generic data model** (`model/`), never to HM internals.
  HM exports a normalized trace; Python consumes it. Future backends
  (VTM/FFmpeg/libde265) must be possible without a GUI rewrite.
- **Never parse HM console output.** Add a dedicated tracing layer inside HM via
  patches under `hm/patches/` + `hm/trace/TraceWriter.{h,cpp}`.
- **Never hard-code HM implementation details into Python.** Normalize everything
  into the generic trace format first.
- **Never invent HEVC syntax values.** If data is unavailable (not in bitstream and
  no HM trace), mark it explicitly. Each field carries `DataSource` metadata:
  `BITSTREAM` / `DECODER_TRACE` / `ENCODER_TRACE`.
- Trace format: MessagePack + zstd. Numeric arrays stored as `dtype`/`shape`/bytes,
  **not** JSON lists. Trace reader must lazy-load (don't load whole trace into RAM).
- UI performance: use `QPainter`/custom `QGraphicsView` overlays — **never one
  QWidget per CTU/CU/PU/TU**. Decode/load off the GUI thread (`QThread`/
  `QThreadPool`); all GUI updates on the GUI thread.

## Project-directory containment (hard constraint)

**Every** file the agent or scripts create — build artifacts, downloaded deps/HM
source, generated traces, decoded YUV, temp files, caches, logs, test output, the
venv — **must stay inside the project root.** No writes to `/tmp`, `/usr`, `$HOME`,
etc. No `sudo`/system-wide installs. Centralize runtime paths in `paths.py`
(`BUILD_DIR`, `THIRD_PARTY_DIR`, `TMP_DIR`, `OUTPUT_DIR`, `TRACE_DIR`, `LOG_DIR`,
`TEST_OUTPUT_DIR`) and use project-relative paths. Set subprocess `cwd` inside the
project. User-selected *input* files may be read from anywhere but must not be
modified.

## Build / environment

- Python venv (project-local): `python -m venv .venv`
- HM (out-of-source, in-tree):
  ```
  cmake -S third_party/HM -B build/hm
  cmake --build build/hm
  ```
- HM source under `third_party/`; HM build output under `build/hm/`.

## Git workflow (hard constraint)

- `git init` in project root if not present. Run `git status` before and after
  changes.
- Commit **frequently**: one small, focused, tested commit per logical step
  (parser, model class, overlay, trace schema, etc.). Commit before risky
  changes (refactors, HM patches, trace-format changes) to create a rollback point.
- Before each commit, inspect `git status`, `git diff`, `git diff --staged` to
  avoid committing generated binaries/YUV/traces/temp files.
- **Never** use destructive commands (`git reset --hard`, `git checkout -- .`,
  `git clean -fd`) on user-owned uncommitted changes. Never amend/squash/rebase
  existing user commits. **Never auto-push** or create remotes unless asked.
- Keep working tree clean at task completion. Report commit hash + subject +
  tests run when a task is done.

## .gitignore (keep on disk, do not commit)

```
.venv/
build/
tmp/
output/
traces/
logs/
test_output/
.cache/
__pycache__/
*.pyc
.pytest_cache/
*.yuv
*.hmtrace
```

Ignore HM third-party source unless intentionally vendored; prefer committing HM
patches + version info + setup scripts.

## Testing

Planned runner: **pytest**. Unit tests required for: Annex B start-code parsing,
NAL extraction, trace ser/deser, CTU/CU/PU/TU lookup, motion-vector conversion,
YUV rendering, bitstream/trace correlation. Integration tests use a small fixture
(64x64, 5-10 frames, YUV 4:2:0 8-bit). Tests under `tests/`.

## Implementation order

Follow spec §42. High-level: scaffold package → `pyproject.toml` + deps → PyQt6
main window → generic model classes → Annex B NAL parser → NAL tree → dummy
hierarchy to validate selection → frame viewer + overlays → block hit testing →
trace format reader/writer → HM trace schema → HM decoder patch → integrate →
prediction/transform/reconstruction → encoder instrumentation → RDO viz.

**Do not start with encoder instrumentation.** Establish GUI, generic model,
trace schema, and decoder flow first.
