"""The measures of a battle map: 20 x 11 cells, the price of the ground (table ``0x081E3648``, 0xFF is no way) and the distance of two cells.

A cell is ``y * 20 + x``; the low layer ``0x0200F648`` holds the code of the ground in its low four bits.
"""

from __future__ import annotations


GBA_BATTLE_WIDTH = 20
GBA_BATTLE_HEIGHT = 11
GBA_BATTLE_CELL_COUNT = GBA_BATTLE_WIDTH * GBA_BATTLE_HEIGHT
GBA_BATTLE_BLOCKED_COST = 0x00FF
GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT = GBA_BATTLE_CELL_COUNT

GBA_BATTLE_TERRAIN_COST_TABLE: tuple[int, ...] = (
    0x00FF, 3, 4, 4, 5, 5, 3, 5,
    7, 3, 3, 5, 0x00FF, 0x00FF, 0x00FF, 4,
)
GBA_BATTLE_BLOCKED_TERRAIN_CODES: tuple[int, ...] = tuple(
    idx for idx, cost in enumerate(GBA_BATTLE_TERRAIN_COST_TABLE) if cost == GBA_BATTLE_BLOCKED_COST
)
GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE: bytes = b''.join(
    (1 if (idx // GBA_BATTLE_WIDTH == GBA_BATTLE_HEIGHT - 1 and (idx % GBA_BATTLE_WIDTH) & 1) else 0).to_bytes(2, 'little')
    for idx in range(GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT)
)
# The cells of the hexagonal map are the zeros of the table 0x081E3780.
GBA_BATTLE_MAP_CELLS: tuple[tuple[int, int], ...] = tuple(
    (idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH) for idx in range(GBA_BATTLE_CELL_COUNT)
    if GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE[idx * 2:idx * 2 + 2] == b'\0\0'
)


def gba_battle_cell_index(x: int, y: int) -> int:
    if not (0 <= x < GBA_BATTLE_WIDTH and 0 <= y < GBA_BATTLE_HEIGHT):
        raise ValueError(f'GBA battle cell out of range: ({x}, {y})')
    return y * GBA_BATTLE_WIDTH + x


def gba_battle_low_code_at(low_layer: bytes | memoryview, x: int, y: int) -> int:
    """Exact `0x0803EC88(x, y)` surface: low-layer nibble lookup."""
    return low_layer[gba_battle_cell_index(x, y)] & 0x0F


def gba_battle_terrain_cost_for_code(code: int) -> int:
    return GBA_BATTLE_TERRAIN_COST_TABLE[code & 0x0F]


def gba_battle_hex_distance(ax: int, ay: int, bx: int, by: int) -> int:
    """Exact distance formula shape from `0x0802CA2C`."""
    dx = abs(ax - bx)
    dy = abs(ay - by)
    diag = (dx + 1) // 2 if (ay < by if ax & 1 else ay > by) else dx // 2
    return dx + max(0, dy - diag)


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('gba_battle_') or name.startswith('GbaBattle')]
