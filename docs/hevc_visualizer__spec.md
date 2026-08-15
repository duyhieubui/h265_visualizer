# HEVC/H.265 Bitstream Visualizer — AI Agent Implementation Specification

## 1. Project Goal

Build a desktop application in Python for inspecting and visualizing H.265/HEVC bitstreams.

The application should use **PyQt6** as the preferred GUI framework, while keeping the code reasonably compatible with PyQt5 where practical.

The application should integrate with the **HM HEVC reference software** and support two complementary analysis modes:

1. **Generic HEVC bitstream analysis**
   - Open and parse a standard `.h265`, `.265`, or `.hevc` elementary bitstream.
   - Decode pictures and display syntax/coding information that can be reconstructed from the bitstream.

2. **HM encoder trace analysis**
   - Use an instrumented HM encoder to export encoder-internal information that is not present in the final HEVC bitstream.
   - Examples include original source samples, candidate mode costs, rejected candidates, pre-quantization transform coefficients, motion-search information, and other RDO data.

The project should be designed as a reusable HEVC analysis framework, not as a GUI that depends directly on HM internal C++ classes.

---

## 2. Important HEVC Limitation

A standard HEVC bitstream does **not** contain every item required by this application.

### Information normally recoverable from a standard HEVC bitstream

- NAL unit structure
- VPS
- SPS
- PPS
- Slice headers
- Picture Order Count
- Slice type
- CTU structure
- CU structure
- PU structure
- TU structure
- CU depth
- Prediction mode
- Intra prediction mode
- Merge/skip information
- Motion vectors
- Reference picture indices
- QP information
- Coded/quantized transform coefficients
- Inverse-quantized coefficients
- Reconstructed residual
- Prediction samples
- Reconstructed samples
- Reference pictures
- Deblocking output
- SAO output

### Information that requires HM encoder instrumentation

The following information is normally **not available in the final HEVC bitstream**:

- Original/source block samples
- Rejected prediction candidates
- Full intra-mode candidate list
- Inter-mode candidates
- Motion estimation search candidates
- Integer/fractional motion-search history
- SATD costs
- SAD costs
- Distortion values
- Rate estimates
- RD costs
- Best-mode-search history
- Transform coefficients before quantization
- Detailed quantization/RDOQ decisions
- Encoder-side residual before transform
- Encoder-side intermediate reconstruction values

Therefore the application must support an HM-generated sidecar trace.

Example:

```text
input.yuv
   |
   v
HM Encoder
   |
   +------------> output.hevc
   |
   +------------> output.hmtrace
```

The visualizer can open both files and combine the information.

---

# 3. Technology (Implemented)

## Python

```text
Python 3.11+ (tested with 3.12)
```

## GUI

```text
PyQt6 >= 6.6
```

PyQt5 compatibility was evaluated but not implemented — PyQt6 is used
exclusively. `QAction` is in `QtGui` (not `QtWidgets`) in PyQt6.

## Numerical processing

```text
numpy >= 1.26
```

Used for block samples, YUV data, transform coefficients, residuals, and
all matrix operations. YUV-to-RGB conversion is fully vectorized.

## Trace serialization

```text
msgpack >= 1.0       (Python side)
zstandard >= 0.22    (Python side, optional compression)
```

The C++ `TraceWriter` uses a built-in `MsgpackBuffer` class that emits raw
msgpack — no external msgpack-c or libzstd dependency is required on the
C++ side. The Python `TraceReader` auto-detects zstd vs raw msgpack via
magic bytes (`0x28 0xB5 0x2F 0xFD`) and decompresses transparently.

## Testing

```text
pytest >= 8.0
pytest-qt >= 4.4
```

Tests use `QT_QPA_PLATFORM=offscreen` for headless GUI testing.

---

# 4. Repository Structure (Implemented)

```text
hevc_visualizer/
├── README.md
├── AGENTS.md
├── pyproject.toml
├── requirements.txt
├── app.py                          # entry point
├── paths.py                        # centralized project paths
│
├── gui/
│   ├── __init__.py
│   ├── main_window.py              # QMainWindow, menus, toolbar, docks
│   ├── nal_tree.py                 # QStandardItemModel for NAL + coding tree
│   ├── frame_view.py              # QGraphicsView + FrameScene (overlays, zoom)
│   ├── frame_loader.py            # QThread for async frame loading
│   ├── timeline.py                # FrameNavigator toolbar
│   ├── syntax_view.py             # Syntax inspector tab
│   ├── prediction_view.py         # Prediction inspector tab
│   ├── transform_view.py          # Transform pipeline inspector tab
│   ├── coefficient_view.py        # Coefficient viewer tab
│   ├── reconstruction_view.py     # Reconstruction tab (Y/Cb/Cr crop)
│   ├── reference_view.py          # Reference picture viewer tab
│   ├── search_view.py             # Encoder RDO / mode search tab
│   ├── statistics_view.py         # QP / mode / depth distribution tab
│   └── raw_view.py                # Raw hex dump of NAL payload tab
│
├── model/
│   ├── __init__.py
│   ├── data_source.py             # DataSource enum (BITSTREAM/DECODER_TRACE/ENCODER_TRACE)
│   ├── bitstream.py               # Bitstream container
│   ├── nal.py                     # NalUnit, NAL type constants
│   ├── motion_vector.py           # MotionVector (qpel <-> pixel)
│   ├── parameter_sets.py          # VPS / SPS / PPS dataclasses
│   ├── slice.py                   # ShortTermRefPicSet, SliceHeader
│   ├── picture.py                 # Picture with CTU tree + find_block()
│   ├── ctu.py                     # CTU
│   ├── cu.py                      # CU with mode_candidates, original samples
│   ├── pu.py                      # PU
│   ├── tu.py                      # TU with recon/inverse_quant/residual/coeff
│   └── trace.py                   # Python trace schema <-> model conversion
│
├── backend/
│   ├── __init__.py
│   ├── bitstream_parser.py        # Annex B parser, NAL extraction
│   ├── param_set_parser.py        # VPS/SPS/PPS syntax parser
│   ├── slice_header_parser.py     # Slice segment header parser (H.265 §7.3.6.1)
│   ├── hm_decoder.py             # HMDecoderBackend
│   ├── hm_encoder.py             # HMEncoderBackend
│   ├── hm_paths.py               # get_hm_environment() for MinGW DLL PATH
│   ├── hm_trace.py               # Python trace schema, ModeCandidate
│   ├── trace_reader.py           # TraceReader (zstd/raw msgpack auto-detect)
│   ├── trace_writer.py           # TraceWriter (Python, for tests)
│   ├── correlation.py            # SHA-256 hash correlation check
│   └── dummy_hierarchy.py        # Generate dummy picture for testing
│
├── rendering/
│   ├── __init__.py
│   ├── yuv_renderer.py           # YUV 4:2:0 -> RGB (8/10-bit, vectorized)
│   ├── overlays.py               # Heatmap renderers (QP/depth/pred-mode/MV/bit-cost)
│   └── motion_vectors.py         # MV arrow rendering helpers
│
├── hm/
│   ├── README.md                 # HM version, build, patch instructions
│   ├── setup_hm.py               # Clone + build automation
│   ├── patches/
│   │   ├── cmake_trace_integration.patch
│   │   ├── decoder_trace.patch
│   │   ├── encoder_trace.patch
│   │   └── gcc16_compat.patch
│   └── trace/
│       ├── TraceWriter.h         # Trace structs + TraceWriter class
│       ├── TraceWriter.cpp       # MsgpackBuffer encoder + encode_* functions
│       ├── TraceCollector.cpp    # Decoder-side CU/PU/TU collection
│       └── EncTraceCollector.cpp # Encoder-side mode decision + original samples
│
├── tests/
│   ├── conftest.py               # QT_QPA_PLATFORM=offscreen
│   ├── fixtures.py               # Generate YUV, HEVC, trace fixtures
│   ├── test_nal_parser.py
│   ├── test_trace_reader.py
│   ├── test_hm_trace.py
│   ├── test_block_selection.py
│   ├── test_motion_vectors.py
│   ├── test_yuv_rendering.py
│   ├── test_correlation.py
│   ├── test_param_set_parser.py
│   ├── test_prediction_view.py
│   ├── test_integration.py
│   └── test_gui_integration.py
│
├── docs/
│   ├── hevc_visualizer__spec.md  # This document
│   └── USER_GUIDE.md             # End-user guide
│
└── samples/
    └── README.md
```

---

# 5. Application Layout (Implemented)

The primary application window:

```text
+-----------------------------------------------------------------------+
| File | View                                                           |
+-----------------------------------------------------------------------+
| [NONE][CTU][CU][PU][TU] | [QP_HEATMAP][DEPTH_HEATMAP][PRED_MODE_MAP]  |
| [BIT_COST_MAP][MV_MAP]  | [MV]                                        |
+----------------------+--------------------------------+---------------+
| Bitstream / NAL Tree | [Zoom +][Zoom -][Zoom Fit]     | Inspector     |
|                      |+-------------------------------+               |
| VPS                  |       Decoded Picture          | Syntax        |
| SPS                  |      (align: top-left)         | Prediction    |
| PPS                  |      +----+----+----+----+     | Transform     |
| IDR                  |      |CTU |CTU |CTU |CTU |     | Coefficients  |
|   Slice              |      +----+----+----+----+     | Reconstruction|
|     CTU 0            |      |    |    |    |    |     | References    |
|       CU             |      +----+----+----+----+     | Search        |
|         PU           |                                | Statistics    |
|         TU           |      CU/PU/TU overlays         | Raw           |
|     CTU 1            |                                |               |
| ...                  |                                |               |
+----------------------+--------------------------------+---------------+
| [<< First] [< Prev] [Frame: 0/5] [Next >] [Last >>] [Go to POC: ___] |
+-----------------------------------------------------------------------+
| Picture / POC / Slice / CTU / CU / PU / TU status                    |
+-----------------------------------------------------------------------+
```

Implemented with a `QMainWindow`. The central widget is a `FrameView`
(custom `QGraphicsView`). Left and right panels are `QDockWidget`s.
Two toolbars sit at the top: overlay/navigator controls and frame
navigation.

Implemented widgets:

- `QTreeView` with `QStandardItemModel` for NAL and coding hierarchy
- `FrameView(QGraphicsView)` / `FrameScene(QGraphicsScene)` for decoded frame display and zooming
- `QDockWidget` for left (bitstream tree) and right (inspector) panels
- `QTabWidget` with 9 tabs for detailed coding information
- `QStatusBar` for current picture and block information
- `QToolBar` for overlay mode selection, MV toggle, zoom controls, and frame navigation

---

# 6. Left-Side Bitstream Tree (Implemented)

The left panel displays the HEVC syntax hierarchy using a `QTreeView`
with a `QStandardItemModel`.

NAL units are grouped by type (VPS, SPS, PPS, Slice, SEI, etc.).
Each group is a top-level expandable item showing the count.

### VPS / SPS / PPS NALs

When expanded, each VPS/SPS/PPS NAL unit shows its parsed syntax fields
as child rows:

```text
VPS (5)
  VPS_NUT #0
    vps_id: 0
    vps_max_layers: 1
    vps_max_sub_layers: 1
    temporal_id_nesting: True
    profile_idc: 1
    level_idc: 0
    ...

SPS (5)
  SPS_NUT #0
    sps_id: 0
    pic_width: 64
    pic_height: 64
    bit_depth_luma: 8
    ctu_size: 64
    num_short_term_ref_pic_sets: 2
    ...

PPS (5)
  PPS_NUT #0
    pps_id: 0
    sps_id: 0
    init_qp: 26
    sign_data_hiding: True
    cabac_init_present: True
    ...
```

### VCL NALs (Coding Tree)

When a decoded picture is available, the current frame's VCL NAL shows
the coding hierarchy. CU chains are flattened: split-only CUs (those
with no PU/TU) are skipped, and their leaf children are promoted
directly under the CTU, reducing nesting depth:

```text
Slice (IDR_W_RADL) (1)
  IDR_W_RADL #0
    Slice 0           [I]   [POC=0]
      CTU (0,0) 64x64 [0]   [0,0]    [64x64]
        CU (0,0) 32x32 INTRA  [QP32] [0,0]    [32x32]
          PU (0,0) 32x32 INTRA        [L0]   [0,0]    [32x32]
          TU (0,0) 32x32 cbf=1        [Y1C0Cr0] [0,0] [32x32]
        CU (32,0) 16x16 INTRA [QP32]  [32,0] [16x16]
          PU (32,0) 16x16 INTRA       [L0]   [32,0]  [16x16]
          TU (32,0) 16x16 cbf=1       [Y1C0Cr0] [32,0] [16x16]
        ...
```

### Tree Columns

| Column | NAL Unit | Type | Offset | Size |
|--------|----------|------|--------|------|
| VPS/SPS/PPS fields | `name: value` | value | | |
| Slice | Slice 0 | slice_type | POC=N | |
| CTU | `CTU (x,y) WxH` | address | x,y | WxH |
| CU | `CU (x,y) WxH MODE` | QP{qp} | x,y | WxH |
| PU | `PU (x,y) WxH MODE` | L{inter_dir} | x,y | WxH |
| TU | `TU (x,y) WxH cbf=N` | Y{cbf_y}C{cbf_cb}Cr{cbf_cr} | x,y | WxH |

### Tree Behavior

- Columns auto-resize to fit all content on load (via `ResizeToContents`
  + `processEvents`), then lock to `Interactive` mode so widths stay
  fixed during the session.
- After loading, only top-level group rows are expanded by default.
  All NAL units and coding tree items are collapsed.
- Indentation is 16px for compact nesting.
- Selecting a CTU, CU, PU, or TU in the tree highlights it in the
  picture, scrolls to it, and updates all inspector panels.
- Clicking a block in the picture selects the corresponding tree item
  (bidirectional sync).
- Clicking a VCL NAL unit navigates to the corresponding decoded frame.
- Tree selection uses the exact block type level (CU/PU/TU) — not AUTO
  — so the correct block is always selected.

---

# 7. Central Picture Viewer (Implemented)

The central window displays the decoded/reconstructed picture.

Implemented features:

- YUV-to-RGB display (4:2:0, 8-bit and 10-bit, BT.601 limited/full range)
- picture navigation (First/Prev/Next/Last + Go to POC)
- zoom in / zoom out / zoom fit (toolbar buttons + keyboard `+`/`-`/`0`)
- mouse wheel zoom (anchor under mouse)
- pan (drag)
- CTU / CU / PU / TU overlays
- motion-vector overlay
- selected-block highlight (red rectangle)
- QP heatmap
- coding-depth heatmap
- prediction-mode visualization
- bit-cost map
- motion-vector map
- RDOQ decisions map (encoder trace): red = RDOQ applied with surviving
  coefficients, yellow = RDOQ applied and all coefficients zeroed, green =
  quantized without RDOQ, black = no RDOQ record
- motion-search trajectories (encoder trace): per inter CU, the integer TZ
  search's best-so-far MV points are drawn as a connected polyline from the CU
  center, with the final fractional MV marked by a red dot

Overlays are drawn via `QPainter` in `FrameScene.drawForeground()` —
no individual `QWidget` per coding block.

Example concept:

```python
class FrameView(QGraphicsView):
    blockSelected = pyqtSignal(object)

    def drawForeground(self, painter, rect):
        if self.picture is None:
            return

        if self.overlay_mode == "CTU":
            self.draw_ctus(painter)
        elif self.overlay_mode == "CU":
            self.draw_cus(painter)
        elif self.overlay_mode == "PU":
            self.draw_pus(painter)
        elif self.overlay_mode == "TU":
            self.draw_tus(painter)

        if self.show_motion_vectors:
            self.draw_motion_vectors(painter)

        self.draw_selected_block(painter)
```

Implemented interactions:

```text
Click              select smallest active block
Shift + click      select parent CU
Ctrl + click       select CTU
Mouse wheel        zoom (anchor under mouse)
Drag                pan
Double click       zoom to selected block
```

Toolbar buttons (top toolbar):

```text
[ NONE ] [ CTU ] [ CU ] [ PU ] [ TU ] | [ QP_HEATMAP ] [ DEPTH_HEATMAP ]
[ PRED_MODE_MAP ] [ BIT_COST_MAP ] [ MV_MAP ] | [ MV ]
```

Zoom controls (sub-toolbar above frame view):

```text
[ Zoom + ] [ Zoom - ] [ Zoom Fit ]
```

The decoded picture is aligned to the top-left of the viewport.

Keyboard shortcuts:

```text
+  / =    zoom in
-        zoom out
0        zoom fit (frame to viewport)
M        toggle motion vectors
Left     previous frame
Right    next frame
Home     first frame
End      last frame
Ctrl+O   open bitstream
Ctrl+W   close
F5       load dummy picture
```

---

# 8. HEVC Data Model

Keep the data model independent of Qt.

Suggested Python structures:

```python
from dataclasses import dataclass
import numpy as np


@dataclass
class MotionVector:
    x_qpel: int
    y_qpel: int

    @property
    def x_pixels(self) -> float:
        return self.x_qpel / 4.0

    @property
    def y_pixels(self) -> float:
        return self.y_qpel / 4.0


@dataclass
class PU:
    x: int
    y: int
    width: int
    height: int

    pred_mode: str

    inter_dir: int | None = None

    ref_idx_l0: int | None = None
    ref_idx_l1: int | None = None

    mv_l0: MotionVector | None = None
    mv_l1: MotionVector | None = None

    intra_luma_mode: int | None = None
    intra_chroma_mode: int | None = None


@dataclass
class TU:
    x: int
    y: int
    width: int
    height: int

    cbf_y: int = 0
    cbf_cb: int = 0
    cbf_cr: int = 0

    coeff_y: np.ndarray | None = None
    coeff_cb: np.ndarray | None = None
    coeff_cr: np.ndarray | None = None

    inverse_quant_y: np.ndarray | None = None
    residual_y: np.ndarray | None = None


@dataclass
class CU:
    x: int
    y: int
    width: int
    height: int

    depth: int
    qp: int

    skip_flag: bool
    merge_flag: bool
    pred_mode: str

    pus: list[PU]
    tus: list[TU]

    children: list["CU"]


@dataclass
class CTU:
    address: int

    x: int
    y: int
    width: int
    height: int

    cus: list[CU]


@dataclass
class Picture:
    poc: int
    temporal_id: int
    slice_type: str

    width: int
    height: int
    bit_depth: int

    reconstructed_y: np.ndarray
    reconstructed_cb: np.ndarray
    reconstructed_cr: np.ndarray

    ctus: list[CTU]
```

The model should be extensible.

---

# 9. CTU / CU / PU / TU Selection

The software must support selection at all coding levels:

```text
Picture
  |
  +-- CTU
       |
       +-- CU
            |
            +-- PU
            |
            +-- TU
```

TU selection is essential because transform and coefficient information belongs to transform units.

Selection must synchronize between:

- NAL/coding tree
- picture overlay
- inspector
- coefficient views
- prediction views
- reference-picture views

---

# 10. Inspector

Use tabs.

Suggested tabs:

```text
Syntax
Prediction
Transform
Coefficients
Reconstruction
References
Search
Raw
```

## Syntax Tab

Example:

```text
CTU address          135
Position             (448, 256)
CTU size             64 x 64

POC                  24
Slice type           B
Slice index          2

CU position          (448, 256)
CU size              32 x 32
Depth                1
QP                   27

Prediction mode      INTER
Partition            2NxN
Skip                 false
Merge                false
```

For PU:

```text
Inter direction      L0 + L1

Reference L0         index 1 / POC 20
MV L0                (-21, 4) qpel
MV L0 pixels         (-5.25, 1.00)

Reference L1         index 0 / POC 28
MV L1                (8, -3) qpel
MV L1 pixels         (2.00, -0.75)
```

---

# 11. Prediction Visualization

The Prediction tab should show relevant intermediate sample blocks.

For inter prediction:

```text
Reference L0
Prediction L0

Reference L1
Prediction L1

Final bi-prediction
```

Allow choosing:

```text
L0
L1
L0 + L1
Final prediction
```

For intra prediction show:

- intra luma mode
- intra chroma mode
- mode name
- neighboring reference samples
- generated prediction block

Example:

```text
Mode              26
Mode name         Vertical
Luma mode         26
Chroma mode       DM
```

Provide a visual representation of the neighboring reference pixels.

---

# 12. Transform / Reconstruction Pipeline

For the selected TU or CU, visualize:

```text
Original samples
      |
      v
Prediction
      |
      +------------------+
                         |
Original - Prediction    |
      |                  |
      v                  |
Residual                 |
      |                  |
      v                  |
Transform                |
      |                  |
      v                  |
Transform coefficients   |
      |                  |
      v                  |
Quantization             |
      |                  |
      v                  |
Quantized coefficients   |
      |                  |
      v                  |
Inverse quantization     |
      |                  |
      v                  |
IQ coefficients          |
      |                  |
      v                  |
Inverse transform        |
      |                  |
      v                  |
Reconstructed residual   |
      |                  |
      +------------------+
      |
      v
Reconstructed samples
      |
      v
Deblocking
      |
      v
SAO
      |
      v
Reference picture
```

Allow the user to inspect each stage separately.

Recommended image/matrix panels:

```text
+-------------------+  +-------------------+
| Original          |  | Prediction        |
+-------------------+  +-------------------+

+-------------------+  +-------------------+
| Residual          |  | Reconstruction    |
+-------------------+  +-------------------+

+-------------------+  +-------------------+
| Transform coeff.  |  | Quantized coeff.  |
+-------------------+  +-------------------+

+-------------------+  +-------------------+
| Inverse quant.    |  | Inverse transform |
+-------------------+  +-------------------+
```

Each matrix should support:

- image view
- numerical value view
- zoom
- copy/export data

---

# 13. Coefficient Viewer

The coefficient viewer should display:

- luma coefficients
- Cb coefficients
- Cr coefficients
- quantized coefficients
- inverse-quantized coefficients
- reconstructed residual

Provide at least two visualization modes:

```text
Matrix values
Magnitude image
```

Later possible modes:

```text
log magnitude
non-zero coefficient map
scan-order view
```

---

# 14. Motion-Vector Visualization

Display motion vectors over the current picture.

For a selected PU:

```text
List 0:
Reference index
Reference POC
MV in quarter-sample units
MV in pixel units
MVP information

List 1:
Reference index
Reference POC
MV in quarter-sample units
MV in pixel units
MVP information
```

HEVC luma motion vectors use quarter-sample precision, so the UI should display both forms.

Example:

```text
MV coded:  (-21, 4)
MV pixels: (-5.25, 1.00)
```

---

# 15. Reference Picture Viewer

For an INTER block, display:

```text
Current picture
Reference picture
Reference block
Prediction block
```

For B pictures support:

```text
Reference L0
Reference L1
Prediction L0
Prediction L1
Bi-prediction result
```

The selected reference block should be highlighted in the reference picture.

Provide synchronized zoom between current/reference views if practical.

---

# 16. Encoder Search / RDO View (Implemented)

This view is available only when an HM encoder trace exists.

For every CU or PU, HM should record candidate mode decisions.

Example table:

```text
Candidate             Bits    Distortion    SATD      RD Cost
----------------------------------------------------------------
Inter 2Nx2N           1042      31480       ...       34753
Inter 2NxN            1115      30891       ...       34395
Inter Nx2N            1189      30414       ...       34151  BEST
Merge 0                630      35215       ...       37195
Merge 1                711      33991       ...       36225
Intra Planar          1522      41282       ...       46065
Intra DC              1488      40721       ...       45397
Intra Angular 26      1394      36517       ...       40895
```

Highlight the selected/best candidate.

Store fields where available:

- candidate type
- partition mode
- intra mode
- reference index
- motion vector
- MVP candidate
- bits
- distortion
- SAD
- SATD
- lambda
- RD cost
- candidate rank
- selected flag

## Implementation

- **RDO candidates table:** `TEncCu` mode-decision hooks
  (`xCheckRDCostIntra`/`xCheckRDCostInter`/`xCheckRDCostMerge2Nx2N`/
  `xCheckIntraPCM`) record one `ModeCandidate` per evaluated mode, attached to
  each leaf CU as `mode_candidates`, sorted by RD cost with the best flagged.
- **MVP / AMVP candidates table:** `TEncSearch::xEstimateMvPredAMVP` is
  instrumented to capture the AMVP candidate list per inter PU
  (`encBeginMvpSearch`/`recordMvpCandidate`/`encEndMvpSearch`). Each
  `MvpCandidate` carries the candidate MV, its template-matching cost, its
  AMVP index, and which index the encoder selected. Attached to inter CUs as
  `mvp_candidates` (2Nx2N PUs match by exact region).
- **GUI:** the Search inspector tab shows the RDO candidate table, the intra
  search history (§17), and the MVP candidates table.

---

# 17. Intra Search Visualization (Implemented)

When HM encoder tracing is enabled, record all or relevant intra prediction candidates.

Example:

```text
Mode       SATD       Bits       RD Cost
-----------------------------------------
Planar     18932       26         20342
DC         18204       28         19721
2          22031       31         23711
...
26         12791       34         14633   BEST
...
34         16314       30         17940
```

The user should be able to select a candidate and display its prediction block.

## Implementation

- **Capture (HM):** `TEncSearch::estIntraPredLumaQT` first-pass SATD loop is
  instrumented. For every one of the 35 luma modes, a record is stashed with
  the intra mode, SATD (Hadamard, or SAD when the transform is bypassed),
  estimated mode bits, first-pass RD cost, and the predicted luma block that
  `predIntraAng` just wrote (`recordIntraMode`). The list is keyed by the
  absolute PU region; `encEndIntraSearch` marks the mode the search actually
  selected (the second-pass winner) and assigns ranks by RD cost.
- **Trace format:** each CU carries `intra_candidates` — a list of
  `IntraCandidate` records (`intra_mode`, `sad`, `satd`, `bits`, `lambda`,
  `rd_cost`, `candidate_rank`, `selected_flag`, `prediction` block).
- **GUI:** the Search inspector tab gains an "Intra search" table below the
  RDO candidate table. Rows show Mode / SATD / SAD / Bits / RD Cost with the
  SELECTED mode highlighted; clicking a row renders that mode's predicted
  block in a preview pane.
- Only present in encoder traces; decoder traces leave `intra_candidates`
  empty.

---

# 18. HM Integration Strategy

Do **not** parse HM's ordinary console output.

Instead add a dedicated tracing layer inside HM.

Conceptual architecture:

```text
                 +-----------------+
.hevc ---------->| HM Decoder      |
                 |                 |
                 | decoder classes |
                 | prediction      |
                 | transform       |
                 +--------+--------+
                          |
                          v
                    HEVC Trace API
                          |
                          v
                 +------------------+
                 | Python Data Model|
                 +--------+---------+
                          |
                          v
                        PyQt6
```

The trace API should be isolated from the GUI.

Avoid exposing raw HM objects to Python.

---

# 19. HM Trace Writer

Implement an HM-side trace writer such as:

```text
TraceWriter.h
TraceWriter.cpp
```

Possible methods:

```cpp
beginSequence(...)
endSequence(...)

beginPicture(...)
endPicture(...)

beginSlice(...)
endSlice(...)

beginCTU(...)
endCTU(...)

beginCU(...)
endCU(...)

beginPU(...)
endPU(...)

beginTU(...)
endTU(...)

writePrediction(...)
writeResidual(...)
writeTransformCoeff(...)
writeQuantizedCoeff(...)
writeInverseQuantizedCoeff(...)
writeInverseTransformResidual(...)
writeReconstruction(...)

writeMotionVector(...)
writeReferenceInfo(...)

writeModeCandidate(...)
writeSelectedMode(...)
```

The trace writer should ideally be guarded by a compile-time or runtime switch so normal HM behavior can remain unaffected when tracing is disabled.

---

# 20. HM Decoder Instrumentation

Patch HM decoder paths to export information including:

- NAL/Slice relationship
- POC
- slice type
- CTU address
- CU geometry
- CU depth
- PU partitions
- TU partitions
- QP
- skip flag
- merge flag
- prediction mode
- intra mode
- inter direction
- reference indices
- motion vectors
- quantized coefficients
- inverse-quantized coefficients
- prediction samples
- inverse-transformed residual
- reconstructed samples
- post-deblocking samples if accessible
- post-SAO samples if accessible

The exact HM function names depend on the selected HM release.

Therefore:

**Do not hard-code HM implementation details into Python.**

All HM-specific information should be normalized into the generic trace format.

---

# 21. HM Encoder Instrumentation

Patch encoder-side functions that perform:

- CU compression
- mode decisions
- intra prediction search
- inter prediction search
- merge search
- motion estimation
- AMVP
- integer motion search
- fractional motion search
- transform decisions
- transform split decisions
- quantization
- RDOQ
- rate estimation
- distortion calculation
- RD-cost calculation

Export:

- source/original block
- prediction block
- encoder residual
- unquantized transform coefficients
- quantized coefficients
- inverse-quantized coefficients
- inverse-transform residual
- reconstruction
- candidate list
- selected candidate
- candidate costs
- motion-search candidates
- transform candidates

## Implemented

- **Mode decisions / candidate list:** `TEncCu` RDO hooks record every evaluated
  mode as `ModeCandidate` (§16).
- **Intra prediction search:** `estIntraPredLumaQT` first-pass SATD loop records
  all 35 luma modes with predicted blocks (§17).
- **AMVP:** `xEstimateMvPredAMVP` records the MVP candidate list with template
  costs (§16 "MVP candidate").
- **Integer + fractional motion search:** `xMotionEstimation` +
  `xTZSearchHelp` record the best-so-far search trajectory (`motion_candidates`):
  each time the integer TZ search improves its best cost, the MV + cost is
  recorded (stage 0); the final fractional MV is appended as stage 1 and marked
  selected. The Search tab's "Motion search" table shows the convergence from
  the median predictor to the chosen MV.
- **RDOQ:** `TComTrQuant::xQuant` records per TU+component whether
  rate-distortion-optimized quantization was applied, the resulting non-zero
  coefficient count, and the absolute-level sum (`rdoq_data`). The Search tab's
  "RDOQ decisions" table lists these per block.

---

# 22. Trace File Design

Use a sidecar file:

```text
video.hevc
video.hmtrace
```

Initial format:

```text
MessagePack + zstd
```

Do not store large arrays as JSON lists.

For each numeric array store:

```text
dtype
shape
byte payload
```

Example logical hierarchy:

```text
Header

Sequence
  Parameter Sets

Picture
  Slice
    CTU
      CU
        PU
        TU
        Mode Search

Picture
...
```

The trace should contain enough identifiers to correlate every entry with:

```text
POC
slice
CTU address
CU coordinates
PU coordinates
TU coordinates
```

---

# 23. Trace Reader

Implement a Python trace reader that supports lazy loading.

Do not load the entire trace into memory for a large video.

Desired behavior:

```python
trace.open(path)
trace.picture_count

picture = trace.load_picture(index)
ctu = picture.ctus[123]
```

For very large arrays, allow on-demand reading.

Consider building an index at the end or beginning of the trace file.

---

# 24. Normal Bitstream-Only Mode

The tool must still be useful when no `.hmtrace` file exists.

When opening only:

```text
video.hevc
```

the program should display all available decoder-derived information.

Encoder-only fields should appear as:

```text
Not available in bitstream
Requires HM encoder trace
```

Do not synthesize or guess missing values.

---

# 25. Frame Navigation (Implemented)

Implemented controls (toolbar + keyboard):

```text
First           (toolbar button / Home key)
Previous        (toolbar button / Left arrow)
Next            (toolbar button / Right arrow)
Last            (toolbar button / End key)

Go to picture   (spinbox in toolbar)
Go to POC       (text input + button in toolbar)
```

Display in status bar:

```text
Frame index
POC
Slice type
```

---

# 26. File Menu (Implemented)

Implemented menu items:

```text
File
  Open HEVC Bitstream...     Ctrl+O
  Open HM Trace...
  Open Bitstream + Trace...
  ---
  Load Dummy Picture         F5
  ---
  Close                      Ctrl+W
  Exit
```

---

# 27. Rendering

Implement YUV display with NumPy.

Support common formats:

```text
YUV 4:2:0
8-bit
10-bit
```

Architecture should allow higher bit depths.

Convert decoded YUV planes to RGB for Qt display.

Avoid unnecessary per-pixel Python loops.

Use NumPy vectorization.

---

# 28. Performance Requirements

The UI must remain responsive while opening or navigating large videos.

Required:

- decoding/loading outside the main GUI thread
- lazy trace loading
- cached rendered frames
- efficient geometry lookup for blocks
- QPainter-based overlays
- avoid one QWidget per CTU/CU/PU/TU

Use:

```text
QThread
QRunnable/QThreadPool
```

or an equivalent safe PyQt mechanism.

All GUI updates must occur on the Qt GUI thread.

---

# 29. Block Hit Testing (Implemented)

Implemented as `Picture.find_block(x, y, level)` in `model/picture.py`.

Supported levels:

```text
CTU
CU
PU
TU
AUTO
```

`AUTO` returns the smallest appropriate selectable block at the clicked
location (TU > PU > CU > CTU).

### CU Lookup

`_find_cu_recursive` searches children *before* checking the parent CU's
own rect. This is necessary because the top-level CU in the trace data
may not cover the full CTU area (e.g. a 32x32 CU at (0,0) inside a 64x64
CTU). By searching children first, blocks outside the parent's rect are
still found in the descendant CUs.

### Inspector Panel Updates

When a block is selected (via tree click or image click), all inspector
panels are updated via `_show_block_in_inspector`:

- Selecting a **CU** shows its first PU (prediction) and first TU
  (transform/coefficients).
- Selecting a **PU** also shows the first TU from the same parent CU
  (transform/coefficients).
- Selecting a **TU** also shows the first PU from the same parent CU
  (prediction/references).

This ensures prediction and transform panels are always populated,
regardless of which block type was selected.

---

# 30. Qt Compatibility Layer

Prefer PyQt6.

Optionally provide a compatibility module such as:

```text
gui/qt.py
```

Example:

```python
try:
    from PyQt6 import QtCore, QtGui, QtWidgets
    QT6 = True
except ImportError:
    from PyQt5 import QtCore, QtGui, QtWidgets
    QT6 = False
```

If compatibility creates excessive complexity, prioritize PyQt6.

---

# 31. HM Version (Implemented)

The project uses **HM-18.0** (not HM 16.x as originally suggested in
earlier drafts). This overrides any earlier HM 16.x guidance by user
request.

- **Tag:** HM-18.0
- **Source:** `https://vcgit.hhi.fraunhofer.de/jvet/HM.git`
- **Documented in:** `hm/README.md`

The application does not depend on Python access to HM internal objects.
HM is invoked as an external subprocess. A custom tracing layer
(`TraceWriter` + `TraceCollector` + `EncTraceCollector`) exports
normalized msgpack trace files that the Python `TraceReader` consumes.

The backend is abstracted via `HMDecoderBackend` / `HMEncoderBackend`.
Future backends can be added without a GUI rewrite:

```text
VTM / H.266
FFmpeg
libde265
custom HEVC decoder
```

---

# 32. Backend Abstraction

Define a generic interface.

Example:

```python
class CodecBackend:
    def open(self, path):
        ...

    def picture_count(self) -> int:
        ...

    def load_picture(self, index: int) -> Picture:
        ...

    def close(self):
        ...
```

HM-specific implementation:

```python
class HMBackend(CodecBackend):
    ...
```

Trace implementation:

```python
class HMTraceBackend:
    ...
```

The GUI should depend on the generic model, not on HM.

---

# 33. Decoder vs Encoder Data Availability

Every field should ideally have source metadata.

Example:

```python
class DataSource(Enum):
    BITSTREAM = 1
    DECODER_TRACE = 2
    ENCODER_TRACE = 3
```

This allows the inspector to indicate where values come from.

Example UI:

```text
Prediction samples     Decoder trace
RD cost                Encoder trace
Motion vector          Bitstream
Original samples       Encoder trace
```

---

# 34. Error Handling

Handle:

- invalid HEVC file
- truncated bitstream
- unsupported bit depth
- missing HM executable
- decoder failure
- corrupt trace
- trace/bitstream mismatch
- unsupported trace version

Never crash the GUI because HM fails.

Display meaningful errors.

---

# 35. Trace Versioning

Trace header should contain:

```text
magic
trace format version
HM version
encoder/decoder mode
video checksum or identifier
width
height
bit depth
chroma format
creation date
```

Use explicit version handling.

Example:

```text
HMTRACE
version = 1
```

---

# 36. Bitstream/Trace Correlation

To prevent loading the wrong trace for a bitstream, store a hash.

Example:

```text
SHA-256 of .hevc file
```

When both are opened:

```text
if bitstream_hash != trace.bitstream_hash:
    warn user
```

---

# 37. Testing (Implemented)

308 unit and integration tests, all passing.

Test files under `tests/`:

| File | Tests |
|------|-------|
| `test_nal_parser.py` | Annex B start-code parsing, NAL-unit extraction, NAL header parsing |
| `test_trace_reader.py` | Trace serialization, deserialization, zstd/raw auto-detection |
| `test_hm_trace.py` | Python trace schema round-trip, ModeCandidate, IntraCandidate, MvpCandidate, MotionCandidate, RdoqData |
| `test_block_selection.py` | CTU / CU / PU / TU lookup, find_block() with AUTO/CTU/CU/PU/TU levels |
| `test_motion_vectors.py` | Motion-vector qpel <-> pixel conversion |
| `test_yuv_rendering.py` | YUV 4:2:0 -> RGB, 8-bit and 10-bit, full/limited range |
| `test_correlation.py` | Bitstream/trace SHA-256 hash correlation |
| `test_param_set_parser.py` | VPS / SPS / PPS / RPS / slice header parsing |
| `test_prediction_view.py` | Prediction panel display logic |
| `test_encoder_overlays.py` | RDOQ decisions map + motion-search trajectory rendering |
| `test_integration.py` | Real-HM decoder/encoder tests, P-frame + B-frame, reference picture, reconstruction |
| `test_gui_integration.py` | GUI tests with async frame loading, offscreen Qt |

Test fixtures (auto-generated by `tests/fixtures.py`):

```text
64x64, 5 frames, YUV 4:2:0 8-bit
Synthetic HEVC bitstream
Synthetic .hmtrace
HM-encoded I-frame bitstream (636 bytes)
HM-encoded P-frame bitstream (226 bytes, GOPSize=4)
HM-encoded B-frame bitstream (low-delay hierarchical B, GOPSize=8, 9 frames)
HM encoder trace (200KB with original samples)
```

---

# 38. Development Milestones

## Milestone 1 — GUI Skeleton

Implement:

- PyQt6 main window
- File menu
- NAL tree placeholder
- frame view
- inspector tabs
- status bar
- basic navigation controls

Acceptance criteria:

- application starts
- window is resizable
- panels behave correctly
- placeholder picture can be displayed

---

## Milestone 2 — HEVC NAL Parser

Implement:

- Annex B parser
- NAL header parsing
- list of NAL units
- NAL-type identification
- parameter-set categorization
- slice NAL categorization

Acceptance criteria:

- opening `.h265/.hevc` populates the tree with NAL units
- NAL offset and size are displayed
- NAL type is displayed

---

## Milestone 3 — HM Decoder Integration

Implement:

- execute HM decoder as external process
- decode selected HEVC file
- capture decoded YUV
- generate decoder trace
- load picture list

Acceptance criteria:

- decoded frame is displayed
- user can navigate pictures
- POC and slice type are visible

---

## Milestone 4 — Coding Tree Visualization

Export and display:

- CTU
- CU
- PU
- TU

Acceptance criteria:

- overlays line up exactly with decoded picture
- clicking a block selects it
- tree and picture selections remain synchronized

---

## Milestone 5 — Prediction and Motion Information

Display:

- intra modes
- inter modes
- motion vectors
- reference indices
- prediction blocks

Acceptance criteria:

- selected PU shows all coded motion information
- motion arrows align with block geometry
- intra mode is shown correctly

---

## Milestone 6 — Transform Pipeline

Display:

- quantized coefficients
- inverse quantization
- inverse transform residual
- prediction
- reconstruction

Acceptance criteria:

- selected TU can display numerical matrices
- reconstructed samples match HM output

---

## Milestone 7 — Reference Picture Viewer

Implement:

- L0 reference display
- L1 reference display
- reference block highlight
- prediction block display

Acceptance criteria:

- selected inter PU identifies the correct reference picture
- selected source/reference region is visible

---

## Milestone 8 — HM Encoder Trace

Add encoder instrumentation for:

- original samples
- residual
- unquantized coefficients
- mode candidate list
- best candidate
- rate/distortion/RD cost

Acceptance criteria:

- `.hmtrace` opens together with `.hevc`
- selected CU shows candidate modes and best-mode cost
- original/prediction/residual/reconstruction views are available

---

## Milestone 9 — Advanced Analysis

Implement:

- QP heatmap
- CU-depth map
- prediction-mode map
- motion-vector map
- bit-cost map where possible
- statistics

---

# 39. Minimum Viable Product

The first useful release should support:

```text
Open HEVC bitstream
NAL tree
decoded pictures
picture navigation
CTU overlay
CU overlay
PU overlay
TU overlay
block selection
QP
prediction mode
motion vectors
reference indices
quantized coefficients
prediction block
residual
reconstruction
```

Encoder-search visualization can be added after this MVP.

---

# 40. User Experience Requirements

The user should be able to:

1. Open a `.hevc` file.
2. See all NAL units.
3. Select a decoded picture.
4. Enable CTU/CU/PU/TU overlays.
5. Click a block.
6. Immediately see its coding information.
7. Inspect prediction and references.
8. Inspect transform coefficients.
9. Inspect residual/reconstruction.
10. When an HM trace exists, inspect encoder-only details and RD costs.

---

# 41. Coding Requirements

The AI agent should:

- use type hints
- use dataclasses where appropriate
- separate GUI/model/backend logic
- avoid global mutable state
- write unit tests
- document non-obvious HEVC concepts
- keep HM patches isolated
- keep the GUI responsive
- avoid premature optimization but avoid obviously inefficient designs
- not hard-code assumptions that every stream is 1920x1080 or 8-bit
- not assume only one slice per picture
- not assume only I/P frames
- support B slices
- support multiple reference lists

---

# 42. Recommended First Tasks for the AI Coding Agent

Implement in this order:

1. Create the repository/package structure.
2. Create `pyproject.toml`.
3. Add PyQt6, NumPy, msgpack, and zstandard dependencies.
4. Implement the PyQt6 main window.
5. Implement the generic model classes.
6. Implement Annex B NAL extraction.
7. Populate the left-side NAL tree.
8. Implement a dummy picture/CTU/CU hierarchy to validate selection logic.
9. Implement the frame viewer and overlays.
10. Implement block hit testing.
11. Implement trace format reader/writer in Python.
12. Define the HM trace schema.
13. Build a minimal HM decoder trace patch.
14. Integrate decoded frame and coding-tree information.
15. Add prediction/transform/reconstruction data.
16. Add HM encoder instrumentation.
17. Add RDO/mode-search visualization.

Do not begin with full encoder instrumentation. Establish the GUI, generic model, trace schema, and decoder flow first.

---

# 43. Expected Architecture

Final architecture:

```text
                         HEVC Visualizer
                               |
              +----------------+----------------+
              |                                 |
        Generic Data Model                Bitstream Parser
              |                                 |
     +--------+---------+                       |
     |                  |                       |
HM Decoder Trace   HM Encoder Trace            NAL
     |                  |                     Syntax
     |
Future backends
     |
  VTM / FFmpeg / other
```

The PyQt GUI should communicate only with the generic model.

---

# 44. Key Design Principle

The most important architectural rule is:

> Keep HM-specific implementation details outside the Python GUI.

HM should export normalized trace information.

Python should consume the trace and build generic:

```text
Picture
CTU
CU
PU
TU
Prediction
Transform
Reference
Search
```

objects.

This will allow the tool to evolve without requiring a GUI rewrite whenever the HM implementation changes.

---

# 45. Final Acceptance Scenario

A user opens:

```text
example.hevc
example.hmtrace
```

The application shows the NAL hierarchy.

The user selects:

```text
POC 24
  Slice 0
    CTU 135
      CU 3
        PU 0
        TU 1
```

The central view highlights the selected coding region.

The inspector displays:

```text
CTU address
CU depth
CU size
QP
prediction type
partition type
skip / merge state
intra mode or motion vectors
reference picture
reference index
```

For a selected PU, the application displays:

```text
reference samples
prediction L0
prediction L1
final prediction
```

For a selected TU, the application displays:

```text
original block                [encoder trace]
prediction
residual
transform coefficients        [encoder trace where required]
quantized coefficients
inverse-quantized coefficients
inverse-transform residual
reconstruction
```

For a selected encoder CU, the Search tab displays:

```text
all recorded candidate modes
bits
distortion
SATD/SAD when recorded
RD cost
selected/best mode
```

The application must make it clear when requested data is unavailable because the current file has no HM encoder trace.

---

# 46. Notes for the AI Agent

Do not invent HEVC syntax values.

If an information item cannot be recovered from a standard HEVC bitstream, explicitly mark it as unavailable unless it exists in the HM trace.

Use the HM reference implementation as the authoritative reference for decoder/encoder intermediate data.

Before modifying HM, identify the exact HM release and map the required tracing points to that release.

Keep patches small, documented, and reversible.

Prefer correctness and inspectability over encoding/decoding speed because this is an analysis and research tool.
# 47. Project-Directory and Permission Constraint

All files, build artifacts, downloaded dependencies/source trees, generated traces, temporary files, decoded YUV files, caches, logs, test outputs, and other artifacts created by the AI coding agent or by project scripts **must remain inside the project directory**.

The purpose of this requirement is to avoid unnecessary filesystem permission prompts or approval requests when the agent builds, tests, runs, or modifies the project.

Assume the project root is:

```text
hevc_visualizer/
```

The agent must use project-local directories such as:

```text
hevc_visualizer/
├── build/              # CMake/native/HM build artifacts
├── bin/                # project-local executables if needed
├── third_party/        # HM and other source dependencies
├── .venv/              # optional project-local Python virtual environment
├── .cache/             # project-local caches
├── tmp/                # temporary working files
├── output/             # generated decoder/encoder outputs
├── traces/             # generated .hmtrace files
├── logs/               # application/build/test logs
├── test_output/        # generated test artifacts
└── ...
```

## Mandatory Rules

The AI coding agent must:

- create and modify project files only under the project root;
- perform builds from the project directory;
- use an in-tree/project-local build directory such as `./build`;
- place HM source code, if downloaded or copied by the agent, under `./third_party/` or another directory inside the project;
- build HM into a directory inside the project;
- place generated HM executables and libraries inside the project tree;
- use project-local temporary directories;
- write decoded YUV output inside the project;
- write `.hmtrace` files inside the project;
- write logs and test artifacts inside the project;
- use relative paths wherever practical;
- configure subprocess working directories (`cwd`) to point inside the project;
- configure CMake and other build tools so their build/output directories remain inside the project;
- avoid writing generated files into the parent directory of the project.

The agent must **not** intentionally create, modify, build, install, or write files in locations outside the project directory, including locations such as:

```text
/tmp
/var/tmp
/usr
/usr/local
/opt
$HOME
$HOME/.local
$HOME/.cache
Desktop
Documents
Downloads
```

unless the user explicitly authorizes such an operation.

Do not use system-wide installation commands such as:

```text
sudo make install
sudo cmake --install ...
sudo pip install ...
```

The project should not require administrator/root privileges for normal development, building, testing, or execution.

## Python Environment

If the agent creates a Python virtual environment, prefer a project-local environment:

```text
./.venv/
```

For example:

```bash
python -m venv .venv
```

Do not create a virtual environment elsewhere unless explicitly requested.

Project Python dependencies should be declared in `pyproject.toml` and/or `requirements.txt`.

## Native/HM Build

Use an out-of-source build directory that is still inside the project tree.

For example:

```bash
cd hevc_visualizer

cmake -S third_party/HM -B build/hm
cmake --build build/hm
```

or, where HM's build system requires another layout, configure it so all generated build artifacts remain under:

```text
./build/hm/
```

Do not build HM in a system directory.

## Temporary Files

Application code should provide a project-local temporary directory rather than relying on arbitrary system temporary locations when practical.

For example:

```text
./tmp/
```

Runtime paths should be centralized in a project path configuration module rather than scattered throughout the code.

A recommended module is:

```text
hevc_visualizer/paths.py
```

Conceptually:

```python
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

BUILD_DIR = PROJECT_ROOT / "build"
THIRD_PARTY_DIR = PROJECT_ROOT / "third_party"
TMP_DIR = PROJECT_ROOT / "tmp"
OUTPUT_DIR = PROJECT_ROOT / "output"
TRACE_DIR = PROJECT_ROOT / "traces"
LOG_DIR = PROJECT_ROOT / "logs"
TEST_OUTPUT_DIR = PROJECT_ROOT / "test_output"
```

Code should use these project-relative paths for generated artifacts.

## External User Input Files

The restriction applies to files **created or modified by the project/agent**.

The application may read an HEVC/YUV/trace file selected by the user from another location. However, it should not modify that source file.

When intermediate or generated data is required, write it to the project workspace, for example:

```text
./output/
./tmp/
./traces/
```

## Agent Execution Rule

When the AI coding agent invokes shell commands, Python, CMake, HM, tests, or helper scripts, it should set the working directory to the project root or an appropriate child directory.

For example:

```bash
cd <project-root>
```

before performing project operations.

Commands should prefer:

```text
./build/...
./third_party/...
./tmp/...
./output/...
```

instead of absolute paths outside the workspace.

## Permission Goal

The implementation workflow should be designed so that an AI coding environment can create, edit, compile, test, and run the project using only permissions already granted for the project workspace.

If an operation would require writing outside the project directory or requesting additional filesystem permission, the agent should first look for a project-local alternative.

Only request additional permission when the operation genuinely cannot be completed within the project workspace.

This constraint applies throughout all development milestones and should be treated as a project-wide requirement, not merely a recommendation.

# 48. Git Version-Control and Commit Constraint

The entire project must be maintained under **Git version control**, and the AI coding agent must commit its changes frequently so that every meaningful development step is recoverable and auditable.

## Mandatory Git Rules

The AI coding agent must:

- initialize a Git repository in the project root if one does not already exist;
- perform all Git operations from the project directory;
- check `git status` before and after making changes;
- commit every meaningful logical change before proceeding to the next development task;
- keep commits small, focused, and easy to review;
- include newly created source files, configuration files, tests, documentation, HM patches, and other relevant project files in the appropriate commit;
- commit fixes separately when practical rather than accumulating many unrelated modifications;
- leave the working tree clean at the completion of a task whenever practical;
- never silently discard or overwrite existing uncommitted user changes;
- inspect existing changes before modifying files and preserve changes that were not created by the agent.

A meaningful change includes, for example:

```text
project/package initialization
GUI skeleton
new data-model classes
NAL parser implementation
CTU/CU/PU/TU selection
HM trace schema
HM decoder instrumentation
HM encoder instrumentation
bug fixes
tests
documentation updates
build-system changes
refactoring
```

The agent should not wait until the entire project is complete before committing.

## Commit Granularity

Prefer one commit per coherent implementation step.

For example:

```text
git commit -m "Initialize PyQt6 HEVC visualizer project"

git commit -m "Add HEVC Annex B NAL parser"

git commit -m "Add CTU CU PU and TU data models"

git commit -m "Implement decoded frame viewer and block overlays"

git commit -m "Add interactive coding block selection"

git commit -m "Define HM trace format and reader"

git commit -m "Add HM decoder trace instrumentation"

git commit -m "Visualize transform and reconstruction pipeline"

git commit -m "Add HM encoder mode decision tracing"

git commit -m "Add encoder RD cost visualization"
```

Commit messages should describe what changed, not merely use generic messages such as:

```text
update
changes
fix
work
WIP
```

## Commit Before Risky Changes

Before a large refactor, HM patch, build-system modification, trace-format change, or other potentially disruptive operation, the agent should first commit the current known-good state.

This provides a rollback point.

Example workflow:

```bash
git status
git add <relevant-files>
git commit -m "Complete coding tree visualization"

# Then begin the next major change.
```

## Tests Before Commit

Where practical, run the relevant tests or build checks before committing.

Recommended workflow:

```text
make/change implementation
        |
        v
run relevant tests
        |
        v
inspect git diff
        |
        v
git add relevant files
        |
        v
git commit
        |
        v
continue to next task
```

If tests fail but a commit is intentionally required for an intermediate state, the commit message or development notes should clearly indicate that the state is incomplete. In general, prefer commits that build and pass the relevant tests.

## Git Diff Review

Before each commit, the agent should inspect:

```bash
git status
git diff
git diff --staged
```

This is intended to prevent accidental inclusion of:

- generated binary files;
- large decoded YUV files;
- trace files;
- temporary files;
- caches;
- build artifacts;
- unrelated user modifications;
- credentials or secrets.

## `.gitignore`

Create and maintain an appropriate `.gitignore`.

Generated project-local artifacts should remain inside the project directory as required by the filesystem constraint, but they generally should **not** be committed.

Typical ignored directories/files include:

```text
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
```

Large generated files such as:

```text
*.yuv
*.hmtrace
```

should normally be ignored unless a small fixture is deliberately required for automated tests.

HM source handling should be documented explicitly. If HM is fetched as an external dependency, avoid accidentally committing a large third-party source tree unless the project intentionally vendors it. Prefer committing the project's HM patches, integration scripts, version information, and reproducible setup instructions.

## Existing User Changes

The agent must treat existing uncommitted changes as user-owned unless it knows they were created by the current agent task.

It must not use destructive commands such as:

```text
git reset --hard
git checkout -- .
git clean -fd
```

to remove user work.

It must not amend, squash, rebase, or rewrite existing user commits unless explicitly requested.

## No Automatic Remote Push

The requirement is to **commit changes to the local Git repository**.

The agent must not automatically:

```text
git push
force push
create a remote repository
modify remote branches
```

unless explicitly requested by the user.

Local commits are sufficient for the normal development workflow.

## Milestone Commits

In addition to small implementation commits, each major milestone should end with a clean, identifiable Git state.

The development history should make it easy to locate completion of:

```text
Milestone 1  GUI Skeleton
Milestone 2  HEVC NAL Parser
Milestone 3  HM Decoder Integration
Milestone 4  Coding Tree Visualization
Milestone 5  Prediction and Motion Information
Milestone 6  Transform Pipeline
Milestone 7  Reference Picture Viewer
Milestone 8  HM Encoder Trace
Milestone 9  Advanced Analysis
```

Tags are optional unless requested, but commits corresponding to milestone completion should have clear messages.

## Agent Completion Report

After completing a development task, the AI coding agent should report the commit created for that task, preferably including:

```text
commit hash
commit subject
tests/build checks performed
```

Example:

```text
Commit:
a1b2c3d Add interactive CTU CU PU and TU selection

Validation:
- pytest tests/test_block_selection.py
- 12 tests passed
```

## Core Rule

The project should always evolve through traceable Git commits.

> Do not accumulate a large set of uncommitted implementation changes. After each meaningful, tested logical change, create a local Git commit before moving to the next development step.

This Git requirement applies to all development milestones and to both Python and HM/C++ changes.

---

# 49. Implementation Status

All 9 milestones are complete. 81+ git commits. 308 tests, all passing.

## Milestone Summary

| Milestone | Status | Key Files |
|-----------|--------|-----------|
| 1. GUI Skeleton | Done | `gui/main_window.py`, `gui/frame_view.py`, `gui/timeline.py` |
| 2. HEVC NAL Parser | Done | `backend/bitstream_parser.py`, `model/nal.py` |
| 3. HM Decoder Integration | Done | `backend/hm_decoder.py`, `hm/trace/TraceCollector.cpp` |
| 4. Coding Tree Visualization | Done | `gui/frame_view.py`, `gui/nal_tree.py` |
| 5. Prediction and Motion | Done | `gui/prediction_view.py`, `model/pu.py`, `model/motion_vector.py` |
| 6. Transform Pipeline | Done | `gui/transform_view.py`, `gui/coefficient_view.py`, `model/tu.py` |
| 7. Reference Picture Viewer | Done | `gui/reference_view.py`, `backend/slice_header_parser.py` |
| 8. HM Encoder Trace | Done | `backend/hm_encoder.py`, `hm/trace/EncTraceCollector.cpp` |
| 9. Advanced Analysis | Done | `rendering/overlays.py`, `gui/statistics_view.py`, `gui/search_view.py` |

## Feature Checklist

### GUI
- [x] PyQt6 main window with resizable panels
- [x] File menu (Open Bitstream, Open Trace, Open Both, Close, Exit)
- [x] View menu (all overlay modes)
- [x] Overlay toolbar (NONE/CTU/CU/PU/TU + 7 heatmap/map modes + MV toggle)
- [x] Zoom controls in sub-toolbar above frame view (Zoom +/Zoom -/Zoom Fit + `+`/`-`/`0` keys)
- [x] Picture aligned to top-left of viewport
- [x] Frame navigator toolbar (First/Prev/Next/Last + frame spinbox + Go to POC)
- [x] Status bar (file info, frame info, block selection)
- [x] Keyboard shortcuts (arrows, Home/End, Ctrl+O/W, F5, M, +/-/0)
- [x] NAL tree with coding hierarchy (Slice -> CTU -> CU -> PU/TU)
- [x] VPS/SPS/PPS NALs show parsed syntax fields as children
- [x] CU chains flattened (split-only CUs skipped, leaf CUs promoted to CTU level)
- [x] Tree columns auto-resize on load, then lock to Interactive; default collapsed
- [x] Type/Offset/Size columns populated for CTU/CU/PU/TU (address, QP, inter_dir, CBF, position, dimensions)
- [x] Bidirectional tree <-> picture selection sync
- [x] Tree click uses exact block type level (not AUTO) for correct selection
- [x] 9 inspector tabs

### Data Model
- [x] Bitstream, NalUnit, VPS, SPS, PPS
- [x] ShortTermRefPicSet, SliceHeader with RPS
- [x] Picture with CTU/CU/PU/TU hierarchy and find_block()
- [x] MotionVector (qpel <-> pixel conversion)
- [x] ModeCandidate (RD cost, bits, distortion, SAD, SATD, rd_lambda)
- [x] DataSource enum (BITSTREAM / DECODER_TRACE / ENCODER_TRACE)

### Backend
- [x] Annex B NAL parser
- [x] VPS/SPS/PPS syntax parser with short_term_ref_pic_sets
- [x] Slice segment header parser (H.265 section 7.3.6.1)
- [x] HMDecoderBackend with auto-trace generation
- [x] HMEncoderBackend with `--TraceOutput` flag
- [x] find_picture_by_poc (cached POC-to-index mapping)
- [x] get_ref_poc_lists (cached NAL parse + SPS/PPS + slice header)
- [x] SHA-256 bitstream/trace correlation check
- [x] Error dialogs (QMessageBox) for missing decoder, decode failures, trace mismatch

### Trace Format
- [x] C++ MsgpackBuffer (raw msgpack, no external deps)
- [x] C++ TraceWriter (Header, PictureData, CTUData, CUData, PUData, TUData, MVData, ModeCandidate)
- [x] C++ TraceCollector (decoder: CU/PU/TU tree, coefficients, recon samples from getPicYuvRec)
- [x] C++ EncTraceCollector (encoder: original samples from getPicYuvOrg, mode candidates)
- [x] C++ IntraCandidate (encoder: per-mode intra SATD/bits/cost + predicted block, spec §17)
- [x] C++ MvpCandidate (encoder: AMVP candidates with template cost + selected index, spec §16/§21)
- [x] C++ MotionCandidate (encoder: integer/fractional motion-search trajectory with costs, spec §21)
- [x] C++ RdoqData (encoder: RDOQ applied flag, non-zero coefficient count, absolute-level sum, spec §21)
- [x] Coefficient extraction using block position (x,y) relative to CTU origin for correct buffer offset
- [x] Python TraceReader (lazy loading, zstd/raw msgpack auto-detection)
- [x] Python trace schema with full model <-> trace round-trip

### Rendering
- [x] YUV 4:2:0 -> RGB (8-bit, 10-bit, BT.601 limited/full range, vectorized)
- [x] QPainter overlays (CTU/CU/PU/TU, no per-block QWidgets)
- [x] Motion vector arrows
- [x] QP heatmap
- [x] CU depth heatmap
- [x] Prediction mode map
- [x] Bit cost map
- [x] Motion vector map
- [x] RDOQ decisions map (encoder trace: RDOQ applied + surviving/zeroed coeffs)
- [x] Motion-search trajectory overlay (integer search path + final fractional MV)
- [x] Block selection highlight

### Inspector Tabs
- [x] Syntax (CTU/CU/PU/TU info, QP, pred mode, partition, skip/merge)
- [x] Prediction (intra mode, inter MV, ref indices, data source label)
- [x] Transform (8-stage pipeline: original -> reconstruction)
- [x] Coefficients (luma/Cb/Cr, quantized + inverse-quant, matrix + image view)
- [x] All inspector panels always update on block selection (CU shows both prediction + transform; PU shows transform from parent CU; TU shows prediction from parent CU)
- [x] Reconstruction (per-block Y/Cb/Cr crop from decoded YUV)
- [x] References (L0/L1 reference picture display, block highlight via MV offset)
- [x] Search (encoder mode candidates table with RD cost/bits/distortion/SATD/SAD, BEST highlight)
- [x] Search intra search history (full 35-mode SATD/bits/cost table, SELECTED highlight, per-mode prediction block preview on click, spec §17)
- [x] Search MVP candidates (AMVP candidate table with MV, template cost, SELECTED highlight, spec §16)
- [x] Search motion search history (best-so-far integer search trajectory + final fractional MV, SELECTED highlight, spec §21)
- [x] Search RDOQ decisions (per-TU RDOQ applied flag, non-zero coefficient count, absolute-level sum, spec §21)
- [x] Statistics (QP/mode/depth distribution tables)
- [x] Raw (hex dump of NAL unit RBSP payload)

### Performance
- [x] Async frame loading via QThread (FrameLoader)
- [x] Lazy trace loading (load per-picture, not whole file)
- [x] Cached POC-to-index and NAL parse
- [x] QPainter-based overlays (no per-block QWidgets)

### HM Patches
- [x] cmake_trace_integration.patch (adds TraceWriter to CMake build)
- [x] gcc16_compat.patch (GCC 16 warnings-as-errors suppression)
- [x] decoder_trace.patch (decoder CU/PU/TU + reconstruction instrumentation)
- [x] encoder_trace.patch (encoder original samples + mode candidates)
