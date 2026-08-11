from __future__ import annotations

from dataclasses import dataclass, field

from model.cu import CU


@dataclass
class CTU:
    address: int

    x: int
    y: int
    width: int
    height: int

    cus: list[CU] = field(default_factory=list)
