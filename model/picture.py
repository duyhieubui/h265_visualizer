from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from model.ctu import CTU
from model.cu import CU
from model.pu import PU
from model.tu import TU
from model.data_source import DataSource


@dataclass
class Picture:
    poc: int
    temporal_id: int
    slice_type: str

    width: int
    height: int
    bit_depth: int

    reconstructed_y: np.ndarray | None = None
    reconstructed_cb: np.ndarray | None = None
    reconstructed_cr: np.ndarray | None = None

    ctus: list[CTU] = field(default_factory=list)

    nal_type: str = ""
    slice_index: int = 0

    source: DataSource = DataSource.BITSTREAM

    def find_block(
        self, x: int, y: int, level: str = "AUTO"
    ) -> CTU | CU | PU | TU | None:
        """Find the block at the given pixel coordinates.

        level: "CTU", "CU", "PU", "TU", or "AUTO" (smallest containing block).
        """
        for ctu in self.ctus:
            if not self._point_in_rect(x, y, ctu.x, ctu.y, ctu.width, ctu.height):
                continue

            if level == "CTU":
                return ctu

            cu = self._find_cu(x, y, ctu)
            if cu is None:
                return ctu
            if level == "CU":
                return cu

            if level in ("PU", "AUTO"):
                pu = self._find_pu(x, y, cu)
                if pu is not None:
                    if level == "PU":
                        return pu
                    tu = self._find_tu(x, y, cu)
                    if tu is not None:
                        return tu
                    return pu

            if level == "TU":
                tu = self._find_tu(x, y, cu)
                if tu is not None:
                    return tu

            return cu

        return None

    @staticmethod
    def _point_in_rect(
        px: int, py: int, rx: int, ry: int, rw: int, rh: int
    ) -> bool:
        return rx <= px < rx + rw and ry <= py < ry + rh

    def _find_cu(self, x: int, y: int, ctu: CTU) -> CU | None:
        return self._find_cu_recursive(x, y, ctu.cus)

    def _find_cu_recursive(
        self, x: int, y: int, cus: list[CU]
    ) -> CU | None:
        for cu in cus:
            if not self._point_in_rect(x, y, cu.x, cu.y, cu.width, cu.height):
                continue

            if cu.children:
                child = self._find_cu_recursive(x, y, cu.children)
                if child is not None:
                    return child

            return cu

        return None

    @staticmethod
    def _find_pu(x: int, y: int, cu: CU) -> PU | None:
        for pu in cu.pus:
            if Picture._point_in_rect(x, y, pu.x, pu.y, pu.width, pu.height):
                return pu
        return None

    @staticmethod
    def _find_tu(x: int, y: int, cu: CU) -> TU | None:
        for tu in cu.tus:
            if Picture._point_in_rect(x, y, tu.x, tu.y, tu.width, tu.height):
                return tu
        return None
