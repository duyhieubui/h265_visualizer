from __future__ import annotations

from dataclasses import dataclass, field

from model.nal import NalUnit


@dataclass
class Bitstream:
    path: str
    nal_units: list[NalUnit] = field(default_factory=list)

    @property
    def nal_count(self) -> int:
        return len(self.nal_units)

    def vps_units(self) -> list[NalUnit]:
        return [n for n in self.nal_units if n.nal_type == 32]

    def sps_units(self) -> list[NalUnit]:
        return [n for n in self.nal_units if n.nal_type == 33]

    def pps_units(self) -> list[NalUnit]:
        return [n for n in self.nal_units if n.nal_type == 34]

    def vcl_units(self) -> list[NalUnit]:
        from model.nal import is_vcl

        return [n for n in self.nal_units if is_vcl(n.nal_type)]

    def sei_units(self) -> list[NalUnit]:
        return [
            n for n in self.nal_units if n.nal_type in (39, 40)
        ]
