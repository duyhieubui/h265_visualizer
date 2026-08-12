"""HM encoder backend.

Wraps the HM encoder executable as a subprocess and produces both a bitstream
and an encoder trace sidecar. The encoder trace contains RDO/mode-search data
that is not present in the final bitstream.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from backend.base import CodecBackend
from backend.hm_paths import get_encoder_path, get_hm_environment
from backend.trace_reader import TraceReader
import paths


class HMEncoderBackend:
    """Runs the HM encoder with trace instrumentation enabled.

    Unlike HMDecoderBackend, this is not a CodecBackend — it produces
    bitstreams rather than decoding them. The GUI uses it indirectly
    via the trace reader.
    """

    def __init__(self, hm_executable: str | Path | None = None) -> None:
        self._hm_exe = (
            Path(hm_executable)
            if hm_executable
            else get_encoder_path()
        )
        self._bitstream_path: Path | None = None
        self._trace_path: Path | None = None
        self._trace_reader: TraceReader | None = None

    def encode(
        self,
        input_yuv: str | Path,
        config_file: str | Path,
        output_bitstream: str | Path | None = None,
        output_trace: str | Path | None = None,
    ) -> Path:
        """Run the HM encoder with trace instrumentation.

        Returns the path to the generated bitstream.
        """
        input_yuv = Path(input_yuv)
        config_file = Path(config_file)

        if output_bitstream is None:
            output_bitstream = paths.OUTPUT_DIR / f"{input_yuv.stem}.hevc"
        else:
            output_bitstream = Path(output_bitstream)

        if output_trace is None:
            output_trace = paths.TRACE_DIR / f"{input_yuv.stem}.hmtrace"
        else:
            output_trace = Path(output_trace)

        self._bitstream_path = output_bitstream
        self._trace_path = output_trace

        if not self._hm_exe.exists():
            raise FileNotFoundError(
                f"HM encoder not found at {self._hm_exe}. "
                f"Build HM first: cmake -S third_party/HM -B build/hm && "
                f"cmake --build build/hm"
            )

        import os
        env = get_hm_environment()

        cmd = [
            str(self._hm_exe),
            "-c", str(config_file),
            "-i", str(input_yuv),
            "-b", str(output_bitstream),
            "--TraceFile", str(output_trace),
            "--TraceEnabled", "1",
        ]

        subprocess.run(
            cmd,
            cwd=str(paths.PROJECT_ROOT),
            check=True,
            capture_output=True,
            env=env,
        )

        return output_bitstream

    def open_trace(self, path: str | Path | None = None) -> TraceReader:
        if path is not None:
            self._trace_path = Path(path)
        if self._trace_path is None:
            raise RuntimeError("No trace path set")
        self._trace_reader = TraceReader(self._trace_path)
        self._trace_reader.open()
        return self._trace_reader

    def close(self) -> None:
        if self._trace_reader is not None:
            self._trace_reader.close()
            self._trace_reader = None
