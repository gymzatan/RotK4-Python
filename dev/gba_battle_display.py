"""The background picture of a battle, ``0x08046EAC`` / ``0x08046EE0``, as tiles and pixels."""

from __future__ import annotations

import gba_battle_rom as battle_rom
import gba_local_files as _local_files

GBA_BATTLE_BACKGROUND_TILE_WIDTH = 10
GBA_BATTLE_BACKGROUND_TILE_HEIGHT = 11
GBA_BATTLE_BACKGROUND_TILE_COUNT = GBA_BATTLE_BACKGROUND_TILE_WIDTH * GBA_BATTLE_BACKGROUND_TILE_HEIGHT
GBA_BATTLE_BACKGROUND_PIXEL_WIDTH = GBA_BATTLE_BACKGROUND_TILE_WIDTH * battle_rom.GBA_4BPP_TILE_WIDTH
GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT = GBA_BATTLE_BACKGROUND_TILE_HEIGHT * battle_rom.GBA_4BPP_TILE_HEIGHT
GBA_BATTLE_NUMERIC_GLYPH_PTR_GETTER_ADDR = 0x0803657C
GBA_BATTLE_NUMERIC_GLYPH_MATERIALIZER_ADDR = 0x080365A4
GBA_BATTLE_DIGIT_RECORD_BASE = 0x0203B580


def gba_battle_background_visual_tiles(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    rom: bytes | bytearray | memoryview | None = None,
) -> tuple[tuple[tuple[int, ...], ...], ...]:
    """Decode the 0xDC0 background payload as 110 GBA 4bpp tiles."""
    payload = battle_rom.decompress_gba_battle_visual_resource(map_class=int(map_class), mode_flag=int(mode_flag), rom=rom)
    if len(payload) < battle_rom.GBA_4BPP_TILE_BYTES * GBA_BATTLE_BACKGROUND_TILE_COUNT:
        raise ValueError(
            f"battle visual payload too small: expected at least 0x{battle_rom.GBA_4BPP_TILE_BYTES * GBA_BATTLE_BACKGROUND_TILE_COUNT:X}, got 0x{len(payload):X}"
        )
    return battle_rom.decode_gba_4bpp_tiles(payload, tile_count=GBA_BATTLE_BACKGROUND_TILE_COUNT)


def gba_battle_background_visual_image(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    rom: bytes | bytearray | memoryview | None = None,
) -> tuple[tuple[int, ...], ...]:
    """Return the 10x11-tile background as an 80x88 palette-index image."""
    tiles = gba_battle_background_visual_tiles(map_class=int(map_class), mode_flag=int(mode_flag), rom=rom)
    return battle_rom.stitch_gba_4bpp_tile_grid(
        tiles,
        tile_width=GBA_BATTLE_BACKGROUND_TILE_WIDTH,
        tile_height=GBA_BATTLE_BACKGROUND_TILE_HEIGHT,
    )


__all__ = [
    "GBA_BATTLE_BACKGROUND_TILE_WIDTH",
    "GBA_BATTLE_BACKGROUND_TILE_HEIGHT",
    "gba_battle_background_visual_tiles",
    "gba_battle_background_visual_image",
]


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_battle_display"))
