"""Tests for bitstream/trace hash correlation."""

from __future__ import annotations

import pytest

from backend.correlation import check_correlation, compute_sha256
from backend.trace_reader import TRACE_MAGIC, TRACE_VERSION, TraceWriter
from model.trace import TraceHeader


class TestSha256:
    def test_known_content(self, tmp_path):
        p = tmp_path / "test.bin"
        p.write_bytes(b"hello world")
        h = compute_sha256(p)
        assert len(h) == 64
        assert h == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

    def test_empty_file(self, tmp_path):
        p = tmp_path / "empty.bin"
        p.write_bytes(b"")
        h = compute_sha256(p)
        assert h == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    def test_different_content(self, tmp_path):
        p1 = tmp_path / "a.bin"
        p2 = tmp_path / "b.bin"
        p1.write_bytes(b"content A")
        p2.write_bytes(b"content B")
        assert compute_sha256(p1) != compute_sha256(p2)


class TestCorrelation:
    def _make_trace(self, path, bs_hash):
        header = TraceHeader(
            magic=TRACE_MAGIC.decode("ascii"),
            version=TRACE_VERSION,
            hm_version="HM-18.0",
            mode="decoder",
            bitstream_hash=bs_hash,
            width=64,
            height=64,
            bit_depth=8,
            chroma_format=1,
            creation_date="2025-01-01",
        )
        writer = TraceWriter(path)
        writer.write_header(header)
        writer.write_picture({"poc": 0})
        writer.close()

    def test_matching_hash(self, tmp_path):
        bs_path = tmp_path / "video.hevc"
        bs_path.write_bytes(b"\x00\x00\x00\x01\x40\x01")
        bs_hash = compute_sha256(bs_path)

        trace_path = tmp_path / "video.hmtrace"
        self._make_trace(trace_path, bs_hash)

        assert check_correlation(bs_path, trace_path) is True

    def test_mismatched_hash(self, tmp_path):
        bs_path = tmp_path / "video.hevc"
        bs_path.write_bytes(b"\x00\x00\x00\x01\x40\x01")

        trace_path = tmp_path / "video.hmtrace"
        self._make_trace(trace_path, "wrong_hash_value")

        assert check_correlation(bs_path, trace_path) is False
