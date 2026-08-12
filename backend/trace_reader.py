"""HM trace format reader and writer.

Binary format: MessagePack + zstd compression.

Layout:
    [trace_header_msgpack][picture_0_msgpack]...[picture_N_msgpack][index_msgpack]

The index at the end stores file offsets for each picture, enabling lazy loading.
Numeric arrays are stored as {dtype, shape, bytes} dicts, not JSON lists.
"""

from __future__ import annotations

import io
import struct
from pathlib import Path
from typing import Any

import msgpack
import numpy as np
import zstandard

from model.trace import TraceHeader, TraceIndex

TRACE_MAGIC = b"HMTRACE"
TRACE_VERSION = 1


def _encode_array(arr: np.ndarray) -> dict[str, Any]:
    return {
        "dtype": str(arr.dtype),
        "shape": list(arr.shape),
        "bytes": arr.tobytes(),
    }


def _decode_array(d: dict[str, Any]) -> np.ndarray:
    if d is None:
        return None
    raw = d.get("bytes")
    if raw is None:
        return None
    return np.frombuffer(
        raw, dtype=np.dtype(d["dtype"])
    ).reshape(d["shape"])


def _msgpack_pack(obj: Any) -> bytes:
    return msgpack.packb(obj, use_bin_type=True)


def _msgpack_unpack(data: bytes) -> Any:
    return msgpack.unpackb(data, raw=False)


def _zstd_compress(data: bytes) -> bytes:
    return zstandard.ZstdCompressor().compress(data)


_ZSTD_MAGIC = b"\x28\xB5\x2F\xFD"


def _zstd_decompress(data: bytes) -> bytes:
    if data[:4] == _ZSTD_MAGIC:
        return zstandard.ZstdDecompressor().decompress(data)
    return data


class TraceWriter:
    """Write an HM trace file with lazy-loadable picture records."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._records: list[bytes] = []
        self._header: TraceHeader | None = None

    def write_header(self, header: TraceHeader) -> None:
        self._header = header

    def write_picture(self, picture_data: dict[str, Any]) -> None:
        """Queue a picture record. Arrays are encoded as dtype/shape/bytes."""
        encoded = self._encode_picture(picture_data)
        compressed = _zstd_compress(_msgpack_pack(encoded))
        size = struct.pack(">I", len(compressed))
        self._records.append(size + compressed)

    def _encode_picture(self, data: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in data.items():
            if isinstance(value, np.ndarray):
                result[key] = _encode_array(value)
            elif isinstance(value, list) and value and isinstance(value[0], np.ndarray):
                result[key] = [_encode_array(v) for v in value]
            elif isinstance(value, dict):
                result[key] = self._encode_picture(value)
            elif isinstance(value, list) and value and isinstance(value[0], dict):
                result[key] = [self._encode_picture(v) for v in value]
            else:
                result[key] = value
        return result

    def close(self) -> None:
        if self._header is None:
            raise ValueError("Trace header not set")

        with open(self.path, "wb") as f:
            # Magic
            f.write(TRACE_MAGIC)

            # Header
            header_dict = {
                "magic": TRACE_MAGIC.decode("ascii"),
                "version": TRACE_VERSION,
                "hm_version": self._header.hm_version,
                "mode": self._header.mode,
                "bitstream_hash": self._header.bitstream_hash,
                "width": self._header.width,
                "height": self._header.height,
                "bit_depth": self._header.bit_depth,
                "chroma_format": self._header.chroma_format,
                "creation_date": self._header.creation_date,
            }
            header_bytes = _zstd_compress(_msgpack_pack(header_dict))
            f.write(struct.pack(">I", len(header_bytes)))
            f.write(header_bytes)

            # Picture records with their file offsets
            picture_offsets: list[int] = []
            for record in self._records:
                picture_offsets.append(f.tell())
                f.write(record)

            # Index (data first, then length as trailer for easy seeking)
            index_dict = {"picture_offsets": picture_offsets}
            index_bytes = _zstd_compress(_msgpack_pack(index_dict))
            f.write(index_bytes)
            f.write(struct.pack(">I", len(index_bytes)))

        self._records.clear()


class TraceReader:
    """Lazy-loading trace reader.

    Only reads the header and index on open; picture records are loaded on demand.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._file: io.BufferedReader | None = None
        self._header: TraceHeader | None = None
        self._index: TraceIndex | None = None

    def open(self) -> None:
        self._file = open(self.path, "rb")

        magic = self._file.read(len(TRACE_MAGIC))
        if magic != TRACE_MAGIC:
            raise ValueError(f"Invalid trace magic: {magic!r}")

        header_len = struct.unpack(">I", self._file.read(4))[0]
        header_data = _zstd_decompress(self._file.read(header_len))
        header_dict = _msgpack_unpack(header_data)

        self._header = TraceHeader(
            magic=header_dict["magic"],
            version=header_dict["version"],
            hm_version=header_dict["hm_version"],
            mode=header_dict["mode"],
            bitstream_hash=header_dict["bitstream_hash"],
            width=header_dict["width"],
            height=header_dict["height"],
            bit_depth=header_dict["bit_depth"],
            chroma_format=header_dict["chroma_format"],
            creation_date=header_dict["creation_date"],
        )

        if self._header.version != TRACE_VERSION:
            raise ValueError(
                f"Unsupported trace version: {self._header.version} "
                f"(expected {TRACE_VERSION})"
            )

        # Read the index at the end of the file
        self._file.seek(0, io.SEEK_END)
        file_size = self._file.tell()
        self._file.seek(file_size - 4)
        index_len = struct.unpack(">I", self._file.read(4))[0]
        self._file.seek(file_size - 4 - index_len)
        index_data = _zstd_decompress(self._file.read(index_len))
        index_dict = _msgpack_unpack(index_data)

        self._index = TraceIndex(
            picture_offsets=index_dict["picture_offsets"],
        )

    @property
    def header(self) -> TraceHeader:
        if self._header is None:
            raise RuntimeError("Trace not opened")
        return self._header

    @property
    def picture_count(self) -> int:
        if self._index is None:
            raise RuntimeError("Trace not opened")
        return self._index.picture_count

    def load_picture(self, index: int) -> dict[str, Any]:
        if self._index is None or self._file is None:
            raise RuntimeError("Trace not opened")
        if index < 0 or index >= self.picture_count:
            raise IndexError(f"Picture index {index} out of range")

        offset = self._index.picture_offsets[index]
        self._file.seek(offset)
        record_size = struct.unpack(">I", self._file.read(4))[0]
        record_data = _zstd_decompress(self._file.read(record_size))
        encoded = _msgpack_unpack(record_data)
        return self._decode_picture(encoded)

    def _decode_picture(self, data: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in data.items():
            if isinstance(value, dict) and "dtype" in value and "shape" in value:
                result[key] = _decode_array(value)
            elif isinstance(value, list) and value and isinstance(value[0], dict):
                if "dtype" in value[0]:
                    result[key] = [_decode_array(v) for v in value]
                else:
                    result[key] = [self._decode_picture(v) for v in value]
            elif value is None:
                result[key] = None
            else:
                result[key] = value
        return result

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None

    def __enter__(self) -> "TraceReader":
        self.open()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
