"""Tests for trace serialization and deserialization."""

from __future__ import annotations

import numpy as np
import pytest

from backend.trace_reader import TRACE_MAGIC, TRACE_VERSION, TraceReader, TraceWriter
from model.trace import TraceHeader


def _make_header() -> TraceHeader:
    return TraceHeader(
        magic=TRACE_MAGIC.decode("ascii"),
        version=TRACE_VERSION,
        hm_version="HM-18.0",
        mode="decoder",
        bitstream_hash="abc123",
        width=64,
        height=64,
        bit_depth=8,
        chroma_format=1,
        creation_date="2025-01-01T00:00:00",
    )


class TestTraceSerDeser:
    def test_roundtrip_single_picture(self, tmp_path):
        trace_path = tmp_path / "test.hmtrace"

        writer = TraceWriter(trace_path)
        writer.write_header(_make_header())

        y_data = np.arange(64, dtype=np.uint8).reshape(8, 8)
        writer.write_picture({
            "poc": 0,
            "slice_type": "I",
            "reconstructed_y": y_data,
        })
        writer.close()

        reader = TraceReader(trace_path)
        reader.open()

        assert reader.picture_count == 1
        assert reader.header.hm_version == "HM-18.0"
        assert reader.header.width == 64

        pic = reader.load_picture(0)
        assert pic["poc"] == 0
        assert pic["slice_type"] == "I"
        assert np.array_equal(pic["reconstructed_y"], y_data)

        reader.close()

    def test_roundtrip_multiple_pictures(self, tmp_path):
        trace_path = tmp_path / "multi.hmtrace"

        writer = TraceWriter(trace_path)
        writer.write_header(_make_header())

        for poc in range(5):
            writer.write_picture({
                "poc": poc,
                "data": np.full((4, 4), poc, dtype=np.uint8),
            })
        writer.close()

        reader = TraceReader(trace_path)
        reader.open()

        assert reader.picture_count == 5

        for i in range(5):
            pic = reader.load_picture(i)
            assert pic["poc"] == i
            assert pic["data"][0, 0] == i

        reader.close()

    def test_lazy_loading(self, tmp_path):
        trace_path = tmp_path / "lazy.hmtrace"

        writer = TraceWriter(trace_path)
        writer.write_header(_make_header())
        writer.write_picture({"poc": 0, "y": np.zeros((4, 4), dtype=np.uint8)})
        writer.write_picture({"poc": 1, "y": np.ones((4, 4), dtype=np.uint8)})
        writer.close()

        reader = TraceReader(trace_path)
        reader.open()

        # Only load the second picture, first should never be read
        pic = reader.load_picture(1)
        assert pic["poc"] == 1
        assert pic["y"][0, 0] == 1

        reader.close()

    def test_invalid_magic(self, tmp_path):
        trace_path = tmp_path / "bad.hmtrace"
        trace_path.write_bytes(b"NOTHMTRACE" + b"\x00" * 100)

        reader = TraceReader(trace_path)
        with pytest.raises(ValueError, match="Invalid trace magic"):
            reader.open()

    def test_index_out_of_range(self, tmp_path):
        trace_path = tmp_path / "idx.hmtrace"

        writer = TraceWriter(trace_path)
        writer.write_header(_make_header())
        writer.write_picture({"poc": 0})
        writer.close()

        reader = TraceReader(trace_path)
        reader.open()

        with pytest.raises(IndexError):
            reader.load_picture(5)

        reader.close()

    def test_10bit_array(self, tmp_path):
        trace_path = tmp_path / "10bit.hmtrace"

        writer = TraceWriter(trace_path)
        writer.write_header(_make_header())

        y10 = np.arange(1024, dtype=np.uint16).reshape(32, 32)
        writer.write_picture({
            "poc": 0,
            "reconstructed_y": y10,
        })
        writer.close()

        reader = TraceReader(trace_path)
        reader.open()

        pic = reader.load_picture(0)
        assert pic["reconstructed_y"].dtype == np.uint16
        assert np.array_equal(pic["reconstructed_y"], y10)

        reader.close()

    def test_context_manager(self, tmp_path):
        trace_path = tmp_path / "ctx.hmtrace"

        writer = TraceWriter(trace_path)
        writer.write_header(_make_header())
        writer.write_picture({"poc": 42})
        writer.close()

        with TraceReader(trace_path) as reader:
            assert reader.picture_count == 1
            pic = reader.load_picture(0)
            assert pic["poc"] == 42
