"""Runtime RNG used by the CSV-only game package."""

from __future__ import annotations


class RomRng:
    def __init__(self, seed: int = 0x13579BDF) -> None:
        self.seed = int(seed) & 0xFFFFFFFF

    def rand(self, n: int) -> int:
        n_i = int(n) & 0xFFFF
        if n_i == 0:
            return 0
        self.seed = (1103515245 * self.seed + 12345) & 0xFFFFFFFF
        raw_08071498 = (self.seed >> 16) & 0x7FFF
        return int(raw_08071498) % n_i

    def randint(self, a: int, b: int) -> int:
        a_i, b_i = int(a), int(b)
        if b_i < a_i:
            a_i, b_i = b_i, a_i
        return a_i + self.rand(b_i - a_i + 1)

    def prob(self, pct: int) -> bool:
        return self.rand(100) < max(0, min(100, int(pct)))

    def get_seed32(self) -> int:
        return self.seed & 0xFFFFFFFF

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


rng = RomRng()
