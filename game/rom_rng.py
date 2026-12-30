"""Runtime RNG used by the CSV-only game package."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any


def next_08071500(word: int, limit: int) -> tuple[int, int]:
    """``0x08071500(limit)``: the word ``0x020111BC`` after the draw and a number below ``limit``; for 0 it answers 0 without a draw (``0x0807150E``)."""
    limit = int(limit) & 0xFFFF
    if limit == 0:
        return word, 0
    word = word * 0x41C64E6D + 0x3039 & 0xFFFFFFFF
    return word, (word >> 16 & 0x7FFF) % limit


class RomRng:
    def __init__(self, seed: int = 0x13579BDF) -> None:
        self._state: Any = None
        self.seed = int(seed) & 0xFFFFFFFF

    @property
    def seed(self) -> int:
        return self._seed if self._state is None else int(self._state.gba_rng_seed_word_020111bc)

    @seed.setter
    def seed(self, value: int) -> None:
        if self._state is None:
            self._seed = value
        else:
            self._state.gba_rng_seed_word_020111bc = value

    @contextlib.contextmanager
    def follow(self, state: Any) -> Iterator[None]:
        """Draw from the state's ``0x020111BC`` while the block runs: strategy and battle share that one word."""
        before, self._state = self._state, state
        try:
            yield
        finally:
            self._state = before

    def rand(self, n: int) -> int:
        """The next number below ``n``."""
        self.seed, drawn = next_08071500(self.seed, n)
        return drawn

    def chance(self, percent: int) -> bool:
        """``0x08071468``: true in ``percent`` of a hundred draws; it draws for 0 as well."""
        return self.rand(100) < int(percent) & 0xFFFF

    def get_seed32(self) -> int:
        return self.seed & 0xFFFFFFFF

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


rng = RomRng()
