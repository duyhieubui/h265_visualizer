# Sample HEVC Bitstreams

Place sample `.hevc` and `.hmtrace` files in this directory for testing.

## Test Fixtures

The test suite generates its own fixtures automatically in `test_output/fixtures/`:

- `test_64x64_5frames.yuv` — 64x64, 5 frames, YUV 4:2:0 8-bit
- `test_64x64_5frames_hevc.hevc` — HM-encoded I-frame bitstream
- `test_64x64_5frames_pframes.hevc` — HM-encoded P-frame bitstream (GOPSize=4)
- `test_64x64_5frames_enc.hmtrace` — HM encoder trace with original samples and mode candidates

## Using Your Own Files

1. Encode with HM encoder (produces `.hevc` + `.hmtrace`):
   ```
   TAppEncoder.exe --InputFile input.yuv --BitstreamFile output.hevc --TraceOutput output.hmtrace [options]
   ```

2. Or decode with HM decoder (produces decoded YUV + `.hmtrace`):
   ```
   TAppDecoder.exe --BitstreamFile input.hevc --ReconFile output.yuv --TraceFile output.hmtrace
   ```

3. Open in the visualizer:
   ```
   python app.py
   ```
   Then File > Open HEVC Bitstream, and File > Open HM Trace.
