"""HEVC bitstream reader for parsing exp-Golomb coded syntax elements.

Implements the reading primitives defined in ITU-T H.265 §9.2:
  - Bit reading from RBSP byte arrays
  - Unsigned exp-Golomb (ue(v))
  - Signed exp-Golomb (se(v))
  - Fixed-length unsigned (u(n))
  - Fixed-length signed (i(n))
  - Trailing bits
"""

from __future__ import annotations


class BitstreamReader:
    """Reads bits and exp-Golomb codes from an RBSP byte array."""

    def __init__(self, data: bytes, start_bit: int = 0) -> None:
        self._data = data
        self._bit_pos = start_bit
        self._total_bits = len(data) * 8

    @property
    def bit_position(self) -> int:
        return self._bit_pos

    @property
    def bits_remaining(self) -> int:
        return self._total_bits - self._bit_pos

    def read_bits(self, n: int) -> int:
        """Read n bits as an unsigned integer (MSB first)."""
        if n <= 0:
            return 0
        if self._bit_pos + n > self._total_bits:
            raise EOFError(
                f"Not enough bits: need {n}, have {self.bits_remaining}"
            )

        result = 0
        for _ in range(n):
            byte_idx = self._bit_pos // 8
            bit_idx = 7 - (self._bit_pos % 8)
            result = (result << 1) | ((self._data[byte_idx] >> bit_idx) & 1)
            self._bit_pos += 1

        return result

    def read_bit(self) -> int:
        return self.read_bits(1)

    def read_ue(self) -> int:
        """Read an unsigned exp-Golomb coded integer (ue(v) in H.265 §9.2)."""
        leading_zeros = 0
        while self._bit_pos < self._total_bits:
            if self.read_bit() == 1:
                break
            leading_zeros += 1
        else:
            raise EOFError("Unexpected end of bitstream in ue(v)")

        if leading_zeros == 0:
            return 0

        suffix = self.read_bits(leading_zeros)
        return (1 << leading_zeros) - 1 + suffix

    def read_se(self) -> int:
        """Read a signed exp-Golomb coded integer (se(v) in H.265 §9.2)."""
        k = self.read_ue()
        if k % 2 == 0:
            return -(k // 2)
        else:
            return (k + 1) // 2

    def read_u(self, n: int) -> int:
        """Read an n-bit unsigned integer. Alias for read_bits."""
        return self.read_bits(n)

    def read_i(self, n: int) -> int:
        """Read an n-bit signed integer (two's complement)."""
        val = self.read_bits(n)
        if val & (1 << (n - 1)):
            val -= (1 << n)
        return val

    def read_bool(self) -> bool:
        return self.read_bit() == 1

    def byte_aligned(self) -> bool:
        return self._bit_pos % 8 == 0

    def skip_bits(self, n: int) -> None:
        self._bit_pos = min(self._bit_pos + n, self._total_bits)

    def skip_to_byte_boundary(self) -> None:
        if not self.byte_aligned():
            self._bit_pos = ((self._bit_pos // 8) + 1) * 8
