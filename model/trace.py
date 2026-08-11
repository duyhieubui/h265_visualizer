from __future__ import annotations

from dataclasses import dataclass

from model.data_source import DataSource


@dataclass
class TraceHeader:
    magic: str
    version: int
    hm_version: str
    mode: str
    bitstream_hash: str
    width: int
    height: int
    bit_depth: int
    chroma_format: int
    creation_date: str

    source: DataSource = DataSource.DECODER_TRACE


@dataclass
class TraceIndex:
    """Index of picture offsets within a trace file for lazy loading."""

    picture_offsets: list[int]

    @property
    def picture_count(self) -> int:
        return len(self.picture_offsets)
