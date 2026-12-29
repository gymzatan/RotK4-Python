"""The cells around a cell of a battle map: ``0x0803F660`` the neighbour, ``0x0803F828`` the direction, ``0x0802E0D4`` the shuffled directions.

The caller hands in the codes of the map, ``0x0200F648``.
"""

from __future__ import annotations

from typing import Any

from . import rom_tables
from .battle_terrain import GBA_BATTLE_HEIGHT, GBA_BATTLE_WIDTH, gba_battle_low_code_at

GBA_BATTLE_ROUTE_X_DELTA_TABLE: tuple[int, ...] = (
    0, 0, 1, 1, 0, -1, -1,
    0, 1, 2, 2, 2, 1, 0, -1, -2, -2, -2, -1,
    0, 1, 2, 3, 3, 3, 3, 2, 1, 0, -1, -2, -3, -3, -3, -3, -2, -1,
)
GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE: tuple[int, ...] = (
    0, -1, -1, 0, 1, 0, -1,
    -2, -2, -1, 0, 1, 1, 2, 1, 1, 0, -1, -2,
    -3, -3, -2, -2, -1, 0, 1, 2, 2, 3, 2, 2, 1, 0, -1, -2, -2, -3,
)
GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE: tuple[int, ...] = (
    0, -1, 0, 1, 1, 1, 0,
    -2, -1, -1, 0, 1, 2, 2, 2, 1, 0, -1, -1,
    -3, -2, -2, -1, 0, 1, 2, 2, 3, 3, 3, 2, 2, 1, 0, -1, -2, -2,
)
GBA_BATTLE_ROUTE_ORDINARY_REJECT_TERRAIN: tuple[int, ...] = (0x00, 0x0C, 0x0D)


def gba_battle_route_valid_cell(x: int, y: int) -> bool:
    """A cell of the map; the odd columns have none in the last row."""
    return 0 <= x < GBA_BATTLE_WIDTH and 0 <= y < GBA_BATTLE_HEIGHT - (x & 1)


def gba_battle_project_neighbor(low_layer: bytes | memoryview, x: int, y: int, direction: int, *, mode: int = 0) -> tuple[int, int] | None:
    """``0x0803F660``: the cell beside this one, None beside the map; with ``mode`` 0 also None for the ground 0, 0x0C and 0x0D.

    The ROM never checks the direction: for one that is none it reads what stands behind the tables
    ``0x081E3EA8`` / ``0x081E3F3C`` / ``0x081E3EF2``.
    """
    if direction < len(GBA_BATTLE_ROUTE_X_DELTA_TABLE):
        rows = GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE if x & 1 else GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE
        cell = x + GBA_BATTLE_ROUTE_X_DELTA_TABLE[direction], y + rows[direction]
    else:
        dx, dy = (rom_tables.u16(table + direction * 2) for table in (0x081E3EA8, 0x081E3F3C if x & 1 else 0x081E3EF2))
        cell = x + dx & 0xFFFF, y + dy & 0xFFFF
    if not gba_battle_route_valid_cell(*cell) or mode == 0 and gba_battle_low_code_at(low_layer, *cell) in GBA_BATTLE_ROUTE_ORDINARY_REJECT_TERRAIN:
        return None
    return cell


def gba_battle_route_direction_order(rng: Any) -> tuple[int, ...]:
    """``0x0802E0D4``: the directions 1..6 after ten random swaps."""
    order = [1, 2, 3, 4, 5, 6]
    for _ in range(10):
        a = rng.rand(6)
        b = rng.rand(6)
        order[a], order[b] = order[b], order[a]
    return tuple(order)


def gba_battle_route_relation_direction(low_layer: bytes | memoryview, from_x: int, from_y: int, to_x: int, to_y: int) -> int:
    """``0x0803F828``: in which direction, 1 to 6, the second cell lies beside the first; 0 for the same cell, else ``0xFF``.

    The ROM does not look at what ``0x0803F7B8`` answers.  A refused step leaves the
    cell, so the same cell always fits, on any ground and beside the map too.
    """
    if (from_x, from_y) == (to_x, to_y):
        return 0
    for direction in range(1, 7):
        if gba_battle_project_neighbor(low_layer, from_x, from_y, direction) == (to_x, to_y):
            return direction
    return 0xFF


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('gba_battle_')]
