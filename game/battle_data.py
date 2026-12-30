"""The terrain of the battlefields and the fixed tables of a battle.

The layers and tile maps come from ``game_data`` as ``0x08047140`` and ``0x08046EAC`` / ``0x08046EE0`` leave them.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import rom_tables

GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE = 0xB0
GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE = 0xDD

GBA_BATTLE_GRID_WIDTH = 20
GBA_BATTLE_GRID_HEIGHT = 11
GBA_BATTLE_GRID_CELL_COUNT = GBA_BATTLE_GRID_WIDTH * GBA_BATTLE_GRID_HEIGHT
GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT = 45  # the classes of the roads at 0x081E39E0, for 0x0809326A
GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT = 43  # the cities, for 0x0804A974 and 0x0809326A
GBA_BATTLE_TERRAIN_DIRECT_RAW_INDEX_BASE = 0x00
GBA_BATTLE_TERRAIN_DIRECT_PACKED_INDEX_BASE = 0x58
GBA_BATTLE_TERRAIN_COMPACT_RAW_INDEX_BASE = 0x2D
GBA_BATTLE_TERRAIN_COMPACT_PACKED_INDEX_BASE = 0x85


@dataclass(frozen=True)
class GbaBattleTerrainLayers:
    raw_layer: bytes
    low_layer: bytes
    high_layer: bytes
    map_class: int = 0
    mode_flag: int = 0
    source: str = "workspace"

    def __post_init__(self) -> None:
        for name, payload in (
            ("raw_layer", self.raw_layer),
            ("low_layer", self.low_layer),
            ("high_layer", self.high_layer),
        ):
            if len(payload) != GBA_BATTLE_GRID_CELL_COUNT:
                raise ValueError(f"{name} must be {GBA_BATTLE_GRID_CELL_COUNT} bytes, got {len(payload)}")


def gba_battle_terrain_resource_indices(*, map_class: int = 0, mode_flag: int = 0) -> tuple[int, int]:
    """Return the raw-layer and packed-low/high resource indices for 0x08047140."""
    cls = map_class
    if mode_flag:
        if not 0 <= cls < GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT:
            raise rom_tables.RomDataMissing(rom_tables.MAP_RESOURCES_0827E1D8 + 4 * (GBA_BATTLE_TERRAIN_DIRECT_RAW_INDEX_BASE + cls), 4)
        return (GBA_BATTLE_TERRAIN_DIRECT_RAW_INDEX_BASE + cls, GBA_BATTLE_TERRAIN_DIRECT_PACKED_INDEX_BASE + cls)
    if not 0 <= cls < GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT:
        raise rom_tables.RomDataMissing(rom_tables.MAP_RESOURCES_0827E1D8 + 4 * (GBA_BATTLE_TERRAIN_COMPACT_RAW_INDEX_BASE + cls), 4)
    return (GBA_BATTLE_TERRAIN_COMPACT_RAW_INDEX_BASE + cls, GBA_BATTLE_TERRAIN_COMPACT_PACKED_INDEX_BASE + cls)


def gba_battle_visual_resource_index(*, map_class: int = 0, mode_flag: int = 0) -> int:
    """Return the companion visual/background resource index.

    This is the resource-selector side of ``0x08046EAC / 0x08046EE0``.  The
    subsequent native visual decode chain is intentionally kept separate; this
    helper only resolves the exact table entry used for the compressed payload.
    """
    cls = map_class
    if mode_flag:
        if not 0 <= cls < GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT:
            raise rom_tables.RomDataMissing(rom_tables.MAP_RESOURCES_0827E1D8 + 4 * (GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE + cls), 4)
        return GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE + cls
    if not 0 <= cls < GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT:
        raise rom_tables.RomDataMissing(rom_tables.MAP_RESOURCES_0827E1D8 + 4 * (GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE + cls), 4)
    return GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE + cls


def decompress_gba_battle_visual_resource(*, map_class: int = 0, mode_flag: int = 0) -> bytes:
    """The ``0xDC0`` bytes of tile numbers that ``0x08046EAC`` / ``0x08046EE0`` copy to ``0x02039BC0`` for a map."""
    index = gba_battle_visual_resource_index(map_class=map_class, mode_flag=mode_flag)
    return rom_tables.field_tiles(index - GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE)


def load_gba_battle_terrain_layers(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
) -> GbaBattleTerrainLayers:
    """The three layers that ``0x08047140 -> 0x08046F24`` write for a map."""
    raw_idx, packed_idx = gba_battle_terrain_resource_indices(map_class=map_class, mode_flag=mode_flag)
    row = rom_tables.battle_terrain(map_class, mode_flag)
    return GbaBattleTerrainLayers(
        raw_layer=bytes.fromhex(row["raw_hex"]),
        low_layer=bytes.fromhex(row["low_hex"]),
        high_layer=bytes.fromhex(row["high_hex"]),
        map_class=map_class,
        mode_flag=mode_flag,
        source=f"0x08047140 raw_idx={raw_idx} packed_idx={packed_idx}",
    )


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_') or name.startswith('read_gba_battle') or name.startswith('decompress_gba_battle') or name.startswith('load_gba_battle')]
