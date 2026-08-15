# HEVC Visualizer — User Guide

## 1. Getting Started

### Prerequisites

- Python 3.11+ (tested with 3.12)
- HM-18.0 built and patched (for decoding/encoding with trace output)
- Windows (tested on MinGW GCC 16.1.0 + CMake 4.4.2)

### First-Time Setup

1. **Create a Python virtual environment:**

   ```
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -e ".[dev]"
   ```

2. **Clone and build HM-18.0:**

   ```
   python hm\setup_hm.py clone
   ```

   Apply patches (from within `third_party\HM`):

   ```
   git apply ..\..\hm\patches\cmake_trace_integration.patch
   git apply ..\..\hm\patches\gcc16_compat.patch
   git apply ..\..\hm\patches\decoder_trace.patch
   git apply ..\..\hm\patches\encoder_trace.patch
   ```

   Build:

   ```
   python hm\setup_hm.py build
   ```

   Or manually:

   ```
   cmake -S third_party\HM -B build\hm -G "MinGW Makefiles" ^
     -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++ ^
     -DCMAKE_MAKE_PROGRAM=<path-to-mingw32-make.exe>
   cmake --build build\hm --config Release
   ```

   HM executables will be at:
   `third_party\HM\bin\mgwmake\gcc-mingw-16.1\x86_64\release\`

### Launching the Application

```
.\.venv\Scripts\python.exe app.py
```

---

## 2. Opening Files

### Open an HEVC Bitstream

**File > Open HEVC Bitstream...** (or `Ctrl+O`)

Select a `.h265`, `.265`, or `.hevc` file. The application will:

1. Parse the NAL units and populate the left-side bitstream tree.
2. Run the HM decoder to produce decoded YUV frames and a decoder trace.
3. Display the first decoded frame in the central view.

If the HM decoder is not found, a dialog will inform you. The NAL tree
is still populated — you can browse syntax structure without a decoder.

### Open an HM Trace

**File > Open HM Trace...**

Select a `.hmtrace` file. If a bitstream is already open, the trace is
loaded and correlated with it. If the SHA-256 hash of the bitstream does
not match the hash stored in the trace, a warning dialog appears.

### Open Bitstream + Trace

**File > Open Bitstream + Trace...**

Opens both files in sequence. This is the recommended way to open files
when you have both an `.hevc` and a corresponding `.hmtrace`.

### Bitstream-Only Mode

If you open only a `.hevc` file without a trace, the application still
works. All decoder-derived information is available. Encoder-only fields
(such as original samples, mode candidates, RD costs) will show
"Not available" or "Requires HM encoder trace".

### Load Dummy Picture

**File > Load Dummy Picture** (or `F5`)

Generates a synthetic 128x128 B-slice picture for testing the UI without
any HEVC file. Useful for verifying that overlays, selection, and
inspector panels work.

### Close

**File > Close** (or `Ctrl+W`)

Closes the current bitstream and trace, clears all panels.

---

## 3. NAL Tree (Left Panel)

The left panel shows the HEVC syntax hierarchy. NAL units are grouped
by type (VPS, SPS, PPS, Slice, etc.). After loading, only the top-level
groups are expanded by default — click to expand any group or NAL unit.

### VPS / SPS / PPS Syntax Fields

Expanding a VPS, SPS, or PPS NAL unit shows its parsed syntax fields:

```
VPS_NUT #0
  vps_id: 0
  vps_max_layers: 1
  temporal_id_nesting: True
  profile_idc: 1
  ...
SPS_NUT #0
  sps_id: 0
  pic_width: 64
  pic_height: 64
  bit_depth_luma: 8
  ctu_size: 64
  ...
PPS_NUT #0
  pps_id: 0
  init_qp: 26
  sign_data_hiding: True
  ...
```

### Coding Tree (VCL NALs)

The current frame's VCL NAL (IDR, TRAIL_R, etc.) shows the coding
hierarchy when expanded. CU chains are flattened — split-only CUs
(those with no PU/TU) are skipped, so leaf CUs appear directly under
the CTU:

```
IDR_W_RADL #0
  Slice 0           [I]   [POC=0]
    CTU (0,0) 64x64 [0]   [0,0]    [64x64]
      CU (0,0) 32x32 INTRA  [QP32] [0,0]    [32x32]
        PU (0,0) 32x32 INTRA        [L0]   [0,0]    [32x32]
        TU (0,0) 32x32 cbf=1   [Y1C0Cr0]   [0,0]    [32x32]
      CU (32,0) 16x16 INTRA [QP32] [32,0]  [16x16]
        PU (32,0) 16x16 INTRA       [L0]   [32,0]  [16x16]
        TU (32,0) 16x16 cbf=1  [Y1C0Cr0]   [32,0]  [16x16]
```

### Tree Columns

| Column | Content |
|--------|---------|
| NAL Unit | Item name (NAL type, syntax field, or block label) |
| Type | Block type info (address, QP, inter_dir, CBF, slice type, or field value) |
| Offset | Position (x,y) or POC |
| Size | Dimensions (WxH) |

Columns auto-resize to fit all content on load, then stay fixed during
the session. You can manually drag column dividers to resize.

### Selecting Items

- **Click a NAL unit** (VPS, SPS, PPS, IDR, TRAIL_R, etc.) to view its
  raw hex dump in the **Raw** inspector tab.
- **Click a CTU, CU, PU, or TU** to highlight it in the central frame
  view and update all inspector tabs (Syntax, Prediction, Transform,
  Coefficients, etc.).
- Selecting a coding block in the tree also scrolls and highlights it
  in the picture.
- Clicking a block in the picture also selects the corresponding tree
  item (bidirectional sync).
- When a **CU** is selected, both prediction (from its first PU) and
  transform (from its first TU) panels are updated.
- When a **PU** is selected, the transform panel shows the first TU
  from the same parent CU.
- When a **TU** is selected, the prediction panel shows the first PU
  from the same parent CU.

### VCL NAL Units and Frame Navigation

Clicking a VCL NAL unit (IDR, TRAIL_R, etc.) in the tree will navigate
to the corresponding decoded frame and update the coding tree.

---

## 4. Central Frame Viewer

The central area displays the decoded HEVC picture.

### Zoom Controls

Zoom buttons are in a sub-toolbar directly above the frame view:

| Action | How |
|--------|-----|
| Zoom in | **Zoom +** button, `+` or `=` key, or mouse wheel up |
| Zoom out | **Zoom -** button, `-` key, or mouse wheel down |
| Fit frame to viewport | **Zoom Fit** button or `0` key |
| Zoom to a specific block | Double-click the block |

The decoded picture is aligned to the top-left of the viewport.

### Pan

Click and drag to pan the view when zoomed in.

### Block Selection

| Action | Selects |
|--------|---------|
| Click | Smallest block at cursor (AUTO) |
| Shift + Click | CU at cursor |
| Ctrl + Click | CTU at cursor |
| Double-click | Zoom to the selected block |

The selected block is outlined in red. All inspector tabs update to
show the selected block's coding information.

---

## 5. Overlay Toolbar

The top toolbar contains overlay mode buttons (zoom controls are in a
separate sub-toolbar above the frame view):

### Structure Overlays (exclusive)

| Button | Shows |
|--------|-------|
| NONE | No overlay lines |
| CTU | CTU boundaries (green) |
| CU | CU boundaries (blue) |
| PU | PU boundaries (orange) |
| TU | TU boundaries (magenta) |

### Heatmap Overlays (toggle)

| Button | Shows |
|--------|-------|
| QP_HEATMAP | QP values as color heatmap |
| DEPTH_HEATMAP | CU depth as color heatmap |
| PRED_MODE_MAP | Intra/inter prediction mode map |
| BIT_COST_MAP | Bit cost per block |
| MV_MAP | Motion vector magnitude map |
| RDOQ_MAP | RDOQ decisions (encoder trace): red = RDOQ applied with surviving coeffs, yellow = RDOQ applied and all coeffs zeroed, green = quantized without RDOQ, black = no RDOQ record |
| MOTION_SEARCH | Motion-search trajectory (encoder trace): per inter CU, the integer TZ search's best-so-far MV points connected as a polyline from the CU center, final fractional MV as a red dot |

### Motion Vectors

| Button | Effect |
|--------|--------|
| MV | Toggle motion vector arrows over the picture (yellow) |

---

## 6. Frame Navigation

The second toolbar row provides frame navigation:

| Control | Action |
|---------|--------|
| << First | Jump to first frame (`Home`) |
| < Prev | Previous frame (`Left`) |
| Frame: N/M | Spinbox to jump to any frame by index |
| Next > | Next frame (`Right`) |
| >> Last | Jump to last frame (`End`) |
| Go to POC: [___] | Jump to a frame by POC value |

The status bar shows the current frame index, POC, and slice type.

---

## 7. Inspector Tabs (Right Panel)

The right panel has 9 tabs. All tabs update simultaneously when a block
is selected — selecting a CU shows both prediction (from its first PU)
and transform (from its first TU); selecting a PU or TU also shows the
complementary panel from the same parent CU.

### Syntax

Displays coding parameters for the selected block:

- **CTU**: address, position, size
- **CU**: position, size, depth, QP, prediction mode, partition, skip/merge
- **PU**: inter direction, reference indices, MV (qpel + pixel), intra mode
- **TU**: position, size, CBF flags
- Data source label (BITSTREAM / DECODER_TRACE / ENCODER_TRACE)

### Prediction

For inter PUs:
- Reference L0/L1 index and POC
- MV in quarter-sample and pixel units

For intra CUs:
- Intra luma mode, mode name, chroma mode

### Transform

Displays the 8-stage transform pipeline for the selected TU:

1. Original samples (encoder trace)
2. Prediction
3. Residual (original - prediction)
4. Transform coefficients (encoder trace)
5. Quantized coefficients
6. Inverse-quantized coefficients
7. Inverse-transform residual
8. Reconstruction

Each stage can be viewed as an image or as a numerical matrix.

### Coefficients

- Luma / Cb / Cr coefficient matrices
- Quantized and inverse-quantized coefficients
- Matrix value view and magnitude image view

### Reconstruction

Crops the decoded YUV at the selected block position. Y, Cb, or Cr can
be selected individually.

### References

For inter PUs:
- Loads the reference picture(s) by POC
- Highlights the source block in the reference picture (using MV offset)
- Uses actual RPS POC lists from the slice header for accurate
  reference picture identification
- Supports both L0 and L1 reference lists

### Search

Available only when an HM encoder trace is loaded. Two tables:

**RDO candidates** — all recorded mode-decision candidates for the selected CU:

| Candidate | Partition | Bits | Distortion | SATD | SAD | RD Cost | Status |
|-----------|-----------|------|------------|------|-----|---------|--------|

The best/selected candidate is highlighted in green with "BEST".

**Intra search** — the full 35-mode intra prediction search history for the
selected CU (spec §17). Each row is one of the 35 luma intra modes with its
first-pass SATD (and SAD when available), estimated mode bits, and RD cost:

| Mode | SATD | SAD | Bits | RD Cost | Status |
|------|------|-----|------|---------|--------|

The mode the search actually selected is highlighted in green with
"SELECTED". Click a row to preview that mode's predicted block (rendered as a
grayscale image below the table).

**MVP candidates (AMVP)** — the motion-vector-predictor candidates evaluated
for an inter PU (spec §16 "MVP candidate"):

| Ref list | Ref idx | MVP idx | MV | Template cost | Status |
|----------|---------|---------|----|---------------|--------|

Each row is one AMVP candidate with its template-matching cost; the chosen
candidate is highlighted in green with "SELECTED".

**Motion search** — the integer + fractional motion-estimation trajectory for an
inter PU (spec §21):

| Ref list | Ref idx | MV | Search cost | Stage | Status |
|----------|---------|----|-------------|-------|--------|

Each row is a best-so-far search point: the integer TZ search's improving MVs
(Stage "Integer") followed by the final half/quarter-pel refinement (Stage
"Final"), which is highlighted in green with "SELECTED". The cost column shows
the search metric (SAD + MV bits).

**RDOQ decisions** — quantization decisions per TU+component (spec §21):

| Component | Size | RDOQ applied | Non-zero coeffs | Abs level sum | Region |
|-----------|------|--------------|-----------------|---------------|--------|

Each row is one quantized block: whether rate-distortion-optimized
quantization was used, how many coefficients survived, and the sum of their
absolute levels. Present only for blocks that actually produced coefficients.

When no encoder trace is available, shows:
"No encoder trace data — requires HM encoder trace"

### Statistics

Distribution tables for the current picture:
- QP distribution (count per QP value)
- Prediction mode distribution (intra/inter/skip/merge counts)
- CU depth distribution (count per depth level)

### Raw

Hex dump of the selected NAL unit's RBSP payload:

```
00000000  40 01 0C 01 FF FF 01 60  00 00 03 00 00 03 00 00  |@......`........|
00000010  03 00 00 03 00 00 03 00  00 03 00 00 03 00 00 03  |................|
```

Shows offset, hex bytes, and ASCII representation.

---

## 8. Generating HM Encoder Traces

To produce both a `.hevc` bitstream and a `.hmtrace` encoder trace:

```
TAppEncoder.exe --InputFile input.yuv --BitstreamFile output.hevc ^
  --TraceOutput output.hmtrace [encoder options]
```

You can then open both files in the visualizer via
**File > Open Bitstream + Trace...**

The encoder trace contains:
- Original source samples per CU
- Mode-decision candidates with RD cost, bits, distortion, SAD, SATD
- Full CU tree recursively

---

## 9. Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `Ctrl+O` | Open HEVC bitstream |
| `Ctrl+W` | Close files |
| `F5` | Load dummy picture |
| `M` | Toggle motion vectors |
| `+` or `=` | Zoom in |
| `-` | Zoom out |
| `0` | Zoom fit |
| `Left` | Previous frame |
| `Right` | Next frame |
| `Home` | First frame |
| `End` | Last frame |

---

## 10. Error Handling

The application handles errors gracefully with dialog messages:

| Error | Behavior |
|-------|---------|
| HM decoder not found | Dialog informs user; NAL tree still works |
| Decode failure | Dialog shows error; NAL tree still works |
| Trace/bitstream hash mismatch | Warning dialog; trace still loads |
| Invalid HEVC file | Error in status bar |

The GUI never crashes because of HM subprocess failures.

---

## 11. Project Structure

All project files, build artifacts, and generated data stay inside the
project root directory:

```
hevc_visualizer/
├── .venv/              # Python virtual environment
├── build/hm/           # CMake build output
├── third_party/HM/    # HM source tree
├── tmp/                # Temporary working files
├── output/             # Decoded YUV, encoded bitstreams
├── traces/             # Generated .hmtrace files
├── logs/               # Application logs
├── test_output/        # Test artifacts and fixtures
├── gui/                # PyQt6 GUI code
├── model/              # HEVC data model (Qt-independent)
├── backend/            # HM decoder/encoder, trace reader, parsers
├── rendering/          # YUV rendering, overlays, heatmaps
├── hm/                 # HM patches and C++ trace writer
├── tests/              # pytest test suite (175 tests)
├── docs/               # Spec and this user guide
└── samples/            # Place sample files here
```

---

## 12. Running Tests

```
.\.venv\Scripts\python.exe -m pytest tests/ -v
```

Tests use `QT_QPA_PLATFORM=offscreen` for headless GUI testing. Test
fixtures (YUV, HEVC, traces) are auto-generated by `tests/fixtures.py`,
covering all-intra (I), P-frame, and B-frame (low-delay hierarchical B,
bi-prediction) content.
