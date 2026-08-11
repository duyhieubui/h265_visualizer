from __future__ import annotations

from dataclasses import dataclass


@dataclass
class MotionVector:
    x_qpel: int
    y_qpel: int

    @property
    def x_pixels(self) -> float:
        return self.x_qpel / 4.0

    @property
    def y_pixels(self) -> float:
        return self.y_qpel / 4.0

    def __repr__(self) -> str:
        return f"MV({self.x_qpel}, {self.y_qpel}) qpel = ({self.x_pixels:.2f}, {self.y_pixels:.2f}) px"
