"""Bitstream/trace hash correlation.

Verifies that a .hmtrace sidecar corresponds to the opened .hevc bitstream
by comparing SHA-256 hashes (spec §36).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from backend.trace_reader import TraceReader


def compute_sha256(path: str | Path, chunk_size: int = 65536) -> str:
    """Compute the SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def check_correlation(
    bitstream_path: str | Path,
    trace_path: str | Path,
) -> bool:
    """Return True if the trace's bitstream_hash matches the bitstream's SHA-256."""
    bs_hash = compute_sha256(bitstream_path)

    with TraceReader(trace_path) as reader:
        trace_hash = reader.header.bitstream_hash

    return bs_hash == trace_hash
