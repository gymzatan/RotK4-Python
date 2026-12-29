"""The comb sort of the officer lists."""

from __future__ import annotations

from typing import Sequence


def gba_comb_order_0800bad0(scores: Sequence[int], ascending: bool = False) -> list[int]:
    """Index order left by ``0x0800BAD0`` or, ascending, by ``0x0800BC80``.

    Both cores are comb sorts: the gap shrinks by 10/13, 0 becomes 1, and 9 or
    10 becomes 11.  Passes repeat until the gap is 1 and nothing moved.  Equal
    scores never swap with each other, but they may still end up reordered.
    """
    values = [score & 0xFFFF for score in scores]
    order = list(range(len(values)))
    gap = len(values)
    swapped = True
    while swapped or gap > 1:
        gap = gap * 10 // 13
        if gap == 0:
            gap = 1
        elif gap in (9, 10):
            gap = 11
        swapped = False
        for left in range(len(values) - gap):
            right = left + gap
            if ascending:
                move = values[left] > values[right]
            else:
                move = values[left] < values[right]
            if move:
                values[left], values[right] = values[right], values[left]
                order[left], order[right] = order[right], order[left]
                swapped = True
    return order
