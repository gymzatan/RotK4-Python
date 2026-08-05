"""GBA battle ROM/resource and terrain-grid helpers for Sangokushi IV.

v63 keeps the exact terrain-grid loader/unpacker live, the current-city-work
binding, the ROM-backed companion visual/background resource stage, and now
decodes the battle command-label atlas all the way from the native compressed
stream into 30 row-major 3x3 4bpp label images.  It exposes ROM-backed resource
constants, the exact LZ-family stream decoder, the ``0x08047140 -> 0x08046F24``
terrain resource chain, 20x11 layer helpers, movement-cost/blocked-cell
semantics, and the ``0x08046EAC / 0x08046EE0`` visual resource selector used by
the current GBA 戦争 launch shell.

Grounded anchors:
- 0x08047140: terrain-grid loader
- 0x08046F24: 3-layer terrain unpacker
- 0x08046EAC / 0x08046EE0: companion visual/background resource family
- 0x08034DB0: custom battle-resource decompressor wrapper (exact decoder live)
- 0x0827E138: battle resource offset table
- 0x084BA43D: battle resource blob base
- 0x081E3648: 16-entry terrain cost table
- 0x081E3780: fixed deployment template (220 little-endian halfwords / 440 bytes)
- 0x081E3E9C: non-naval mirror/template halfwords
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

try:  # package layout
    from . import gba_assets as _assets
except Exception:  # standalone source layout
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore

GBA_ROM_BASE = 0x08000000
GBA_BATTLE_RESOURCE_BLOB_ADDR = 0x084BA43D
GBA_BATTLE_RESOURCE_TABLE_ADDR = 0x0827E138
GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR = 0x084A2442
GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR = 0x0827E1D8
GBA_BATTLE_DECOMPRESS_WRAPPER_ADDR = 0x08034DB0
GBA_BATTLE_TERRAIN_RESOURCE_DECOMPRESS_ADDR = 0x080059F8
GBA_BATTLE_TERRAIN_RESOURCE_DECOMPRESS_CORE_ADDR = 0x080054C8
GBA_BATTLE_CURRENT_CITY_WORK_BASE = 0x0200F3EC
GBA_BATTLE_CURRENT_CITY_WORK_SIZE = 0x64
GBA_BATTLE_CURRENT_CITY_WORK_FLAGS_OFFSET = 0x00
GBA_BATTLE_CURRENT_CITY_WORK_MAP_CLASS_OFFSET = 0x0C
GBA_BATTLE_CURRENT_CITY_WORK_WEATHER_OFFSET = 0x0D
GBA_BATTLE_CURRENT_CITY_WORK_MODE_FLAG_OFFSET = 0x10
GBA_BATTLE_CURRENT_CITY_WORK_ENV_FLAGS_OFFSET = 0x12
GBA_BATTLE_VISUAL_RESOURCE_LOADER_COMPACT_ADDR = 0x08046EAC
GBA_BATTLE_VISUAL_RESOURCE_LOADER_DIRECT_ADDR = 0x08046EE0
GBA_BATTLE_VISUAL_DECODE_CHAIN_A_ADDR = 0x08046E64
GBA_BATTLE_VISUAL_DECODE_CHAIN_B_ADDR = 0x08046E18
GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE = 0xB0
GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE = 0xDD
GBA_BATTLE_VISUAL_COPY_DST_ADDR = 0x02039BC0
GBA_BATTLE_VISUAL_COPY_SIZE = 0x0DC0
GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET = 0xA803
GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE = 0x21C0
GBA_BATTLE_COMMAND_LABEL_ATLAS_TILE_COUNT = 0x10E
GBA_BATTLE_COMMAND_LABEL_COUNT = 30
GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL = 9
GBA_BATTLE_COMMAND_LABEL_TILE_GRID_WIDTH = 3
GBA_BATTLE_COMMAND_LABEL_TILE_GRID_HEIGHT = 3
GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH = 24
GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT = 24
GBA_BATTLE_COMMAND_LABEL_TILE_BASE = 0x272
GBA_4BPP_TILE_BYTES = 0x20
GBA_4BPP_TILE_WIDTH = 8
GBA_4BPP_TILE_HEIGHT = 8

GBA_BATTLE_TERRAIN_LOADER_ADDR = 0x08047140
GBA_BATTLE_TERRAIN_UNPACKER_ADDR = 0x08046F24
GBA_BATTLE_TERRAIN_RAW_ADDR = 0x0200F960
GBA_BATTLE_TERRAIN_LOW_ADDR = 0x0200F648
GBA_BATTLE_TERRAIN_HIGH_ADDR = 0x0200F884
GBA_BATTLE_TERRAIN_COST_TABLE_ADDR = 0x081E3648
GBA_BATTLE_DEPLOYMENT_TEMPLATE_ADDR = 0x081E3780
GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE_ADDR = 0x081E3E9C

GBA_BATTLE_GRID_WIDTH = 20
GBA_BATTLE_GRID_HEIGHT = 11
GBA_BATTLE_GRID_CELL_COUNT = GBA_BATTLE_GRID_WIDTH * GBA_BATTLE_GRID_HEIGHT
GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT = 96
GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT = 51
GBA_BATTLE_TERRAIN_DIRECT_RAW_INDEX_BASE = 0x00
GBA_BATTLE_TERRAIN_DIRECT_PACKED_INDEX_BASE = 0x58
GBA_BATTLE_TERRAIN_COMPACT_RAW_INDEX_BASE = 0x2D
GBA_BATTLE_TERRAIN_COMPACT_PACKED_INDEX_BASE = 0x85
GBA_BATTLE_TERRAIN_LOW_PRESERVE_FLAG = 0x20
GBA_BATTLE_TERRAIN_DIRECT_PATCH_CLASS = 0x1A
GBA_BATTLE_TERRAIN_COMPACT_RAW_PATCH_CLASS = 0x1A

GBA_BATTLE_TERRAIN_COST_TABLE: tuple[int, ...] = (
    0x00FF, 3, 4, 4, 5, 5, 3, 5, 7, 3, 3, 5, 0x00FF, 0x00FF, 0x00FF, 4,
)
GBA_BATTLE_BLOCKED_TERRAIN_CODES: tuple[int, ...] = tuple(
    idx for idx, cost in enumerate(GBA_BATTLE_TERRAIN_COST_TABLE) if cost == 0x00FF
)

GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED: dict[int, int] = {
    4: 0x4BD1,
    5: 0x4E1C,
    0x1C: 0x9703,
    0x1D: 0x9B7F,
    0x1E: 0x9FE5,
    0x1F: 0xA372,
}
GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE: tuple[int, ...] = (
    0x00D7, 0x0040, 0x00D8, 0x0057, 0x002D, 0x0020,
)
GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT = GBA_BATTLE_GRID_CELL_COUNT
GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT = GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT * 2
GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE = b''.join(
    (1 if (idx // GBA_BATTLE_GRID_WIDTH == GBA_BATTLE_GRID_HEIGHT - 1 and (idx % GBA_BATTLE_GRID_WIDTH) & 1) else 0).to_bytes(2, 'little')
    for idx in range(GBA_BATTLE_GRID_CELL_COUNT)
)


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

    def terrain_code(self, x: int, y: int) -> int:
        return gba_battle_terrain_code(self.low_layer, x, y)

    def move_cost(self, x: int, y: int) -> int:
        return gba_battle_terrain_cost(self.terrain_code(x, y))

    def blocked(self, x: int, y: int) -> bool:
        return gba_battle_terrain_blocked(self.terrain_code(x, y))

    def summary(self) -> dict[str, object]:
        return gba_battle_layer_summary(self.low_layer, self.raw_layer, self.high_layer)


@dataclass(frozen=True)
class GbaBattleResourceSurface:
    terrain_loader_addr: int = GBA_BATTLE_TERRAIN_LOADER_ADDR
    terrain_unpacker_addr: int = GBA_BATTLE_TERRAIN_UNPACKER_ADDR
    decompressor_addr: int = GBA_BATTLE_DECOMPRESS_WRAPPER_ADDR
    resource_table_addr: int = GBA_BATTLE_RESOURCE_TABLE_ADDR
    resource_blob_addr: int = GBA_BATTLE_RESOURCE_BLOB_ADDR
    terrain_cost_table_addr: int = GBA_BATTLE_TERRAIN_COST_TABLE_ADDR
    deployment_template_addr: int = GBA_BATTLE_DEPLOYMENT_TEMPLATE_ADDR
    width: int = GBA_BATTLE_GRID_WIDTH
    height: int = GBA_BATTLE_GRID_HEIGHT
    cells: int = GBA_BATTLE_GRID_CELL_COUNT
    map_class: int = 0
    mode_flag: int = 0
    family: str = "compact"
    family_variant_count: int = 51
    unique_runtime_outputs: int = 97
    selected_template_index: int = -1
    selected_template_offset: int = 0
    prelude_template_index: int = -1
    prelude_template_offset: int = 0
    selected_template_decompressed_size: int = 0
    prelude_template_decompressed_size: int = 0
    terrain_resource_table_addr: int = GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR
    terrain_resource_blob_addr: int = GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR
    terrain_raw_resource_index: int = -1
    terrain_packed_resource_index: int = -1
    terrain_raw_resource_offset: int = 0
    terrain_packed_resource_offset: int = 0
    terrain_raw_payload_size: int = 0
    terrain_packed_payload_size: int = 0
    terrain_summary: Mapping[str, object] = field(default_factory=dict)
    current_city_work_base: int = GBA_BATTLE_CURRENT_CITY_WORK_BASE
    current_city_work_map_class_offset: int = GBA_BATTLE_CURRENT_CITY_WORK_MAP_CLASS_OFFSET
    current_city_work_mode_flag_offset: int = GBA_BATTLE_CURRENT_CITY_WORK_MODE_FLAG_OFFSET
    current_city_work_flags_offset: int = GBA_BATTLE_CURRENT_CITY_WORK_FLAGS_OFFSET
    visual_resource_loader_compact_addr: int = GBA_BATTLE_VISUAL_RESOURCE_LOADER_COMPACT_ADDR
    visual_resource_loader_direct_addr: int = GBA_BATTLE_VISUAL_RESOURCE_LOADER_DIRECT_ADDR
    visual_decode_chain_a_addr: int = GBA_BATTLE_VISUAL_DECODE_CHAIN_A_ADDR
    visual_decode_chain_b_addr: int = GBA_BATTLE_VISUAL_DECODE_CHAIN_B_ADDR
    visual_copy_dst_addr: int = GBA_BATTLE_VISUAL_COPY_DST_ADDR
    visual_copy_size: int = GBA_BATTLE_VISUAL_COPY_SIZE
    visual_resource_index: int = -1
    visual_resource_offset: int = 0
    visual_payload_size: int = 0
    visual_payload_is_full_0xdc0: bool = False
    background_visual_resource_modeled: bool = False
    command_label_atlas_offset: int = GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET
    command_label_atlas_size: int = GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE
    command_label_atlas_tile_count: int = GBA_BATTLE_COMMAND_LABEL_ATLAS_TILE_COUNT
    command_label_count: int = GBA_BATTLE_COMMAND_LABEL_COUNT
    command_label_tiles_per_label: int = GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL
    command_label_pixel_width: int = GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH
    command_label_pixel_height: int = GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT
    command_label_tile_base: int = GBA_BATTLE_COMMAND_LABEL_TILE_BASE
    command_label_4bpp_decoder_modeled: bool = False
    movement_cost_table: tuple[int, ...] = field(default_factory=lambda: GBA_BATTLE_TERRAIN_COST_TABLE)
    blocked_codes: tuple[int, ...] = field(default_factory=lambda: GBA_BATTLE_BLOCKED_TERRAIN_CODES)
    resource_offsets: Mapping[int, int] = field(default_factory=lambda: dict(GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED))
    constants_verified_from_rom: bool = False
    terrain_layers_modeled: bool = False
    native_decompressor_pending: bool = False
    native_current_city_work_map_class_pending: bool = True

    def as_dict(self) -> dict[str, object]:
        return {
            "terrain_loader_addr": self.terrain_loader_addr,
            "terrain_unpacker_addr": self.terrain_unpacker_addr,
            "decompressor_addr": self.decompressor_addr,
            "resource_table_addr": self.resource_table_addr,
            "resource_blob_addr": self.resource_blob_addr,
            "terrain_cost_table_addr": self.terrain_cost_table_addr,
            "deployment_template_addr": self.deployment_template_addr,
            "width": self.width,
            "height": self.height,
            "cells": self.cells,
            "map_class": self.map_class,
            "mode_flag": self.mode_flag,
            "family": self.family,
            "family_variant_count": self.family_variant_count,
            "unique_runtime_outputs": self.unique_runtime_outputs,
            "selected_template_index": self.selected_template_index,
            "selected_template_offset": self.selected_template_offset,
            "prelude_template_index": self.prelude_template_index,
            "prelude_template_offset": self.prelude_template_offset,
            "selected_template_decompressed_size": self.selected_template_decompressed_size,
            "prelude_template_decompressed_size": self.prelude_template_decompressed_size,
            "terrain_resource_table_addr": self.terrain_resource_table_addr,
            "terrain_resource_blob_addr": self.terrain_resource_blob_addr,
            "terrain_raw_resource_index": self.terrain_raw_resource_index,
            "terrain_packed_resource_index": self.terrain_packed_resource_index,
            "terrain_raw_resource_offset": self.terrain_raw_resource_offset,
            "terrain_packed_resource_offset": self.terrain_packed_resource_offset,
            "terrain_raw_payload_size": self.terrain_raw_payload_size,
            "terrain_packed_payload_size": self.terrain_packed_payload_size,
            "terrain_summary": dict(self.terrain_summary),
            "current_city_work_base": self.current_city_work_base,
            "current_city_work_map_class_offset": self.current_city_work_map_class_offset,
            "current_city_work_mode_flag_offset": self.current_city_work_mode_flag_offset,
            "current_city_work_flags_offset": self.current_city_work_flags_offset,
            "visual_resource_loader_compact_addr": self.visual_resource_loader_compact_addr,
            "visual_resource_loader_direct_addr": self.visual_resource_loader_direct_addr,
            "visual_decode_chain_a_addr": self.visual_decode_chain_a_addr,
            "visual_decode_chain_b_addr": self.visual_decode_chain_b_addr,
            "visual_copy_dst_addr": self.visual_copy_dst_addr,
            "visual_copy_size": self.visual_copy_size,
            "visual_resource_index": self.visual_resource_index,
            "visual_resource_offset": self.visual_resource_offset,
            "visual_payload_size": self.visual_payload_size,
            "visual_payload_is_full_0xdc0": bool(self.visual_payload_is_full_0xdc0),
            "background_visual_resource_modeled": bool(self.background_visual_resource_modeled),
            "command_label_atlas_offset": self.command_label_atlas_offset,
            "command_label_atlas_size": self.command_label_atlas_size,
            "command_label_atlas_tile_count": self.command_label_atlas_tile_count,
            "command_label_count": self.command_label_count,
            "command_label_tiles_per_label": self.command_label_tiles_per_label,
            "command_label_pixel_width": self.command_label_pixel_width,
            "command_label_pixel_height": self.command_label_pixel_height,
            "command_label_tile_base": self.command_label_tile_base,
            "command_label_4bpp_decoder_modeled": bool(self.command_label_4bpp_decoder_modeled),
            "movement_cost_table": tuple(self.movement_cost_table),
            "blocked_codes": tuple(self.blocked_codes),
            "resource_offsets": dict(self.resource_offsets),
            "constants_verified_from_rom": bool(self.constants_verified_from_rom),
            "terrain_layers_modeled": bool(self.terrain_layers_modeled),
            "native_decompressor_pending": bool(self.native_decompressor_pending),
            "native_current_city_work_map_class_pending": bool(self.native_current_city_work_map_class_pending),
        }


def _candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / "Sangokushi (Japan).gba",
        here.parent.parent / "Sangokushi (Japan).gba",
        Path("/mnt/data/Sangokushi (Japan).gba"),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    paths = [Path(path)] if path is not None else _candidate_gba_rom_paths()
    for candidate in paths:
        if candidate.is_file():
            return candidate.read_bytes()
    raise FileNotFoundError("Sangokushi (Japan).gba not found")


def _asset_bytes(relative_path: str) -> bytes | None:
    if _assets is None:
        return None
    return _assets.read_asset_bytes(relative_path)


def _asset_battle_resource(index: int) -> bytes | None:
    if _assets is None:
        return None
    return _assets.read_battle_resource(int(index))


def _asset_battle_terrain_resource(index: int) -> bytes | None:
    if _assets is None:
        return None
    return _assets.read_battle_terrain_resource(int(index))


def _rom_file_offset(addr: int) -> int:
    addr_i = int(addr)
    return addr_i - GBA_ROM_BASE if addr_i >= GBA_ROM_BASE else addr_i


def _read_u16_at_addr(rom: bytes | bytearray | memoryview, addr: int) -> int:
    off = _rom_file_offset(addr)
    return int(rom[off]) | (int(rom[off + 1]) << 8)


def _read_u32_at_off(rom: bytes | bytearray | memoryview, off: int) -> int:
    return (
        int(rom[off])
        | (int(rom[off + 1]) << 8)
        | (int(rom[off + 2]) << 16)
        | (int(rom[off + 3]) << 24)
    )


def _read_u32_from_asset_table(payload: bytes | bytearray | memoryview, index: int, *, name: str) -> int:
    off = int(index) * 4
    raw = bytes(payload)
    if off < 0 or off + 4 > len(raw):
        raise ValueError(f"{name} asset missing index {int(index)}")
    return int(raw[off]) | (int(raw[off + 1]) << 8) | (int(raw[off + 2]) << 16) | (int(raw[off + 3]) << 24)


def read_gba_battle_terrain_cost_table(rom: bytes | bytearray | memoryview | None = None) -> tuple[int, ...]:
    if rom is None:
        asset = _assets.read_battle_terrain_cost_table() if _assets is not None else None
        if asset is not None:
            if len(asset) < 32:
                raise ValueError(f"battle terrain cost asset must be at least 32 bytes, got {len(asset)}")
            return tuple(int(asset[i * 2]) | (int(asset[i * 2 + 1]) << 8) for i in range(16))
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    return tuple(_read_u16_at_addr(raw, GBA_BATTLE_TERRAIN_COST_TABLE_ADDR + i * 2) for i in range(16))


def read_gba_battle_fixed_deployment_template(rom: bytes | bytearray | memoryview | None = None) -> bytes:
    if rom is None:
        asset = _assets.read_battle_fixed_deployment_template() if _assets is not None else None
        if asset is not None:
            if len(asset) < GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT:
                raise ValueError(f"battle deployment template asset must be at least {GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT} bytes")
            return bytes(asset[:GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT])
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    off = _rom_file_offset(GBA_BATTLE_DEPLOYMENT_TEMPLATE_ADDR)
    return bytes(raw[off:off + GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT])


def read_gba_battle_non_naval_mirror_template(rom: bytes | bytearray | memoryview | None = None) -> tuple[int, ...]:
    if rom is None:
        asset = _assets.read_battle_non_naval_mirror_template() if _assets is not None else None
        if asset is not None:
            if len(asset) < 12:
                raise ValueError(f"battle non-naval mirror asset must be at least 12 bytes, got {len(asset)}")
            return tuple(int(asset[i * 2]) | (int(asset[i * 2 + 1]) << 8) for i in range(6))
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    return tuple(_read_u16_at_addr(raw, GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE_ADDR + i * 2) for i in range(6))


def gba_battle_resource_offset(index: int, rom: bytes | bytearray | memoryview | None = None) -> int:
    if rom is None:
        asset = _assets.read_battle_resource_offsets() if _assets is not None else None
        if asset is not None:
            return _read_u32_from_asset_table(asset, int(index), name="battle resource offset table")
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    off = _rom_file_offset(GBA_BATTLE_RESOURCE_TABLE_ADDR) + int(index) * 4
    return _read_u32_at_off(raw, off)


def gba_battle_resource_file_offset(index: int, rom: bytes | bytearray | memoryview | None = None) -> int:
    return _rom_file_offset(GBA_BATTLE_RESOURCE_BLOB_ADDR) + gba_battle_resource_offset(index, rom)


def read_gba_battle_resource_window(index: int, size: int = 64, rom: bytes | bytearray | memoryview | None = None) -> bytes:
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    off = gba_battle_resource_file_offset(index, raw)
    return bytes(raw[off:off + max(0, int(size))])


def _bit_mask(width: int) -> int:
    width = int(width)
    return (1 << width) - 1 if width > 0 else 0


def _resource_offset_from_index_or_offset(index_or_offset: int, rom: bytes | bytearray | memoryview, *, is_offset: bool | None = None) -> int:
    """Resolve the native ``0x08034DB0`` resource offset argument.

    The real wrapper receives a byte offset into the resource blob.  For Python
    convenience we also accept a resource-table index when ``is_offset`` is
    ``False`` or when ``is_offset`` is left as ``None`` and the value is one of
    the confirmed battle template indices.
    """
    value = int(index_or_offset)
    if is_offset is False:
        return gba_battle_resource_offset(value, rom)
    if is_offset is True:
        return value
    if value in GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED:
        return gba_battle_resource_offset(value, rom)
    return value


def _decompress_gba_lz_by_offset(
    resource_offset: int,
    rom: bytes | bytearray | memoryview | None = None,
    *,
    blob_addr: int,
    label: str = "GBA resource",
    return_consumed: bool = False,
) -> bytes | tuple[bytes, int]:
    """Exact byte decoder for the KOEI GBA LZ-family stream.

    This is the shared stream core behind the battle-template wrapper
    ``0x08034DB0`` and the terrain-grid loader wrapper ``0x080059F8``.  Both
    use a command-byte stream with eight MSB-first literal/copy flags, followed
    by a variable-length count code and a variable backward distance code for
    copy operations.  The length-code sentinel ``0xFF`` terminates the stream.
    """
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    start = _rom_file_offset(int(blob_addr)) + int(resource_offset)
    if start < 0 or start >= len(raw):
        raise ValueError(f"{label} offset out of ROM range: 0x{int(resource_offset):X}")

    pos = start
    out = bytearray()
    bitbuf = 0
    hold = 0
    available = 0

    def _read_word() -> int:
        nonlocal pos
        if pos + 1 >= len(raw):
            raise ValueError(f"{label} stream ended while reading bit word")
        value = int(raw[pos]) | (int(raw[pos + 1]) << 8)
        pos += 2
        return value

    def _read_byte() -> int:
        nonlocal pos
        if pos >= len(raw):
            raise ValueError(f"{label} stream ended while reading byte")
        value = int(raw[pos]) & 0xFF
        pos += 1
        return value

    def _consume_bits(width: int) -> None:
        # Port of helper 0x0805388C / 0x0800538C.  It maintains a 16-bit
        # look-ahead word in ``bitbuf`` while consuming MSB-first bit fields
        # from ``hold``.
        nonlocal bitbuf, hold, available
        width = int(width)
        if width < 0 or width > 16:
            raise ValueError(f"invalid bit width: {width}")
        bitbuf = (bitbuf << width) & 0xFFFF
        if available < width:
            need = width - available
            bitbuf |= ((hold & _bit_mask(available)) << need) & 0xFFFF
            hold = _read_word()
            available = 16 - need
            bitbuf |= (hold >> available) & _bit_mask(need)
        else:
            available -= width
            bitbuf |= (hold >> available) & _bit_mask(width)

    def _decode_length() -> int | None:
        # Returns native count field; copy length is count + 1.  ``None`` is the
        # 0xFF terminator branch.
        nonlocal bitbuf
        b = int(bitbuf) & 0xFFFF
        if b & 0x8000:
            return 1
        if b & 0x4000:
            value = (b & 0x6000) >> 13
            _consume_bits(2)
            return value
        if b & 0x2000:
            value = (b & 0x3800) >> 11
            _consume_bits(4)
            return value
        if b & 0x1000:
            value = (b & 0x1E00) >> 9
            _consume_bits(6)
            return value
        if b & 0x0800:
            value = (b & 0x0F80) >> 7
            _consume_bits(8)
            return value
        if b & 0x0400:
            value = (b & 0x07E0) >> 5
            _consume_bits(10)
            return value
        if b & 0x0200:
            value = (b & 0x03F8) >> 3
            _consume_bits(12)
            return value
        value = ((b & 0x01FC) >> 2) + 0x80
        if value == 0xFF:
            return None
        _consume_bits(13)
        return value

    def _decode_distance() -> int:
        # Returns the native backward distance minus one.
        nonlocal bitbuf
        bitbuf &= 0x7FFF
        b = int(bitbuf) & 0xFFFF
        if b <= 0x07FF:
            value = (b & 0x0600) >> 9
            _consume_bits(7)
            return value
        if b <= 0x0BFF:
            value = ((b & 0x0300) >> 8) + 4
            _consume_bits(8)
            return value
        if b <= 0x17FF:
            value = (((b - 0x0C00) & 0x0F80) >> 7) + 8
            _consume_bits(9)
            return value
        if b <= 0x2FFF:
            value = (((b - 0x1800) & 0x1FC0) >> 6) + 0x20
            _consume_bits(10)
            return value
        if b <= 0x3FFF:
            value = (((b & 0x1FFF) | 0x1000) >> 5)
            _consume_bits(11)
            return value
        if b <= 0x4FFF:
            value = (((b & 0x1FFF) | 0x1000) >> 4)
            _consume_bits(12)
            return value
        if b <= 0x5FFF:
            value = (((b & 0x1FFF) | 0x1000) >> 3)
            _consume_bits(13)
            return value
        if b <= 0x6FFF:
            value = (((b & 0x1FFF) | 0x1000) >> 2)
            _consume_bits(14)
            return value
        value = (((b & 0x1FFF) | 0x1000) >> 1)
        _consume_bits(15)
        return value

    _consume_bits(16)
    while True:
        flags = _read_byte()
        for _ in range(8):
            if flags & 0x80:
                out.append(_read_byte())
            else:
                count = _decode_length()
                if count is None:
                    payload = bytes(out)
                    if return_consumed:
                        return payload, pos - start
                    return payload
                back_minus_one = _decode_distance()
                src_index = len(out) - (back_minus_one + 1)
                if src_index < 0:
                    raise ValueError(
                        f"invalid {label} back-reference: distance={back_minus_one + 1}, "
                        f"out_len={len(out)}, stream_offset=0x{pos - start:X}"
                    )
                for i in range(int(count) + 1):
                    # Native copy is forward and permits overlap.
                    out.append(out[src_index + i])
            flags = (flags << 1) & 0xFF


def decompress_battle_resource_by_offset(resource_offset: int, rom: bytes | bytearray | memoryview | None = None) -> bytes:
    """Exact byte decoder for ``0x08034DB0(dst, resource_offset)``."""
    payload = _decompress_gba_lz_by_offset(
        int(resource_offset),
        rom,
        blob_addr=GBA_BATTLE_RESOURCE_BLOB_ADDR,
        label="battle resource",
    )
    return bytes(payload)


def battle_resource_compressed_stream_size_by_offset(resource_offset: int, rom: bytes | bytearray | memoryview | None = None) -> int:
    _payload, consumed = _decompress_gba_lz_by_offset(
        int(resource_offset),
        rom,
        blob_addr=GBA_BATTLE_RESOURCE_BLOB_ADDR,
        label="battle resource",
        return_consumed=True,
    )
    return int(consumed)

def decompress_battle_resource_exact(
    index_or_offset: int,
    rom: bytes | bytearray | memoryview | None = None,
    *,
    is_offset: bool | None = None,
) -> bytes:
    """Decompress a battle resource by table index or raw blob offset.

    ``is_offset=True`` forces the argument to be the native blob offset passed
    to ``0x08034DB0``.  ``is_offset=False`` forces table-index resolution.
    With the default ``None``, confirmed template indices such as ``0x1C`` are
    treated as indices and larger values such as ``0xA803`` as raw offsets.
    """
    if rom is None:
        value = int(index_or_offset)
        if is_offset is True and value == GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET:
            asset = _assets.read_battle_command_label_atlas() if _assets is not None else None
            if asset is not None:
                return bytes(asset)
        if is_offset is False or (is_offset is None and value in GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED):
            asset = _asset_battle_resource(value)
            if asset is not None:
                return bytes(asset)
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    resource_offset = _resource_offset_from_index_or_offset(index_or_offset, raw, is_offset=is_offset)
    return decompress_battle_resource_by_offset(resource_offset, raw)


def read_gba_battle_command_label_atlas(rom: bytes | bytearray | memoryview | None = None) -> bytes:
    """Return the exact 30-label, 3x3-tile battle command atlas payload.

    Native loader ``0x080473E8`` calls ``0x08034DB0`` with resource offset
    ``0xA803`` and copies the decompressed ``0x21C0`` bytes into the runtime
    tile area whose first label tile base is ``0x272``.
    """
    if rom is None:
        asset = _assets.read_battle_command_label_atlas() if _assets is not None else None
        if asset is not None:
            payload = bytes(asset)
            if len(payload) != GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE:
                raise ValueError(
                    f"battle command label atlas asset size mismatch: "
                    f"expected 0x{GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE:X}, got 0x{len(payload):X}"
                )
            return payload
    payload = decompress_battle_resource_exact(GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET, rom, is_offset=True)
    if len(payload) != GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE:
        raise ValueError(
            f"battle command label atlas size mismatch: "
            f"expected 0x{GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE:X}, got 0x{len(payload):X}"
        )
    return payload




def decode_gba_4bpp_tile(tile_payload: bytes | bytearray | memoryview) -> tuple[tuple[int, ...], ...]:
    """Decode one native GBA 4bpp 8x8 tile into palette-index rows.

    GBA 4bpp tile rows are four bytes wide.  Each byte stores two pixels with
    the low nibble first, then the high nibble.  The returned shape is
    ``8 rows × 8 columns`` and contains palette indices ``0..15`` only.
    """
    raw = bytes(tile_payload)
    if len(raw) != GBA_4BPP_TILE_BYTES:
        raise ValueError(f"GBA 4bpp tile must be 0x20 bytes, got 0x{len(raw):X}")
    rows: list[tuple[int, ...]] = []
    for y in range(GBA_4BPP_TILE_HEIGHT):
        row: list[int] = []
        for b in raw[y * 4:y * 4 + 4]:
            row.append(int(b) & 0x0F)
            row.append((int(b) >> 4) & 0x0F)
        rows.append(tuple(row))
    return tuple(rows)


def decode_gba_4bpp_tiles(
    payload: bytes | bytearray | memoryview,
    *,
    tile_count: int | None = None,
) -> tuple[tuple[tuple[int, ...], ...], ...]:
    """Decode a contiguous native 4bpp tile payload."""
    raw = bytes(payload)
    if tile_count is None:
        if len(raw) % GBA_4BPP_TILE_BYTES:
            raise ValueError(f"4bpp payload length must be a multiple of 0x20, got 0x{len(raw):X}")
        count = len(raw) // GBA_4BPP_TILE_BYTES
    else:
        count = int(tile_count)
        need = count * GBA_4BPP_TILE_BYTES
        if len(raw) < need:
            raise ValueError(f"4bpp payload too short for {count} tiles: need 0x{need:X}, got 0x{len(raw):X}")
        raw = raw[:need]
    return tuple(
        decode_gba_4bpp_tile(raw[i * GBA_4BPP_TILE_BYTES:(i + 1) * GBA_4BPP_TILE_BYTES])
        for i in range(count)
    )


def stitch_gba_4bpp_tile_grid(
    tiles: tuple[tuple[tuple[int, ...], ...], ...] | list,
    *,
    tile_width: int,
    tile_height: int,
) -> tuple[tuple[int, ...], ...]:
    """Stitch row-major 8x8 4bpp tiles into one palette-index image."""
    tw = int(tile_width)
    th = int(tile_height)
    if tw <= 0 or th <= 0:
        raise ValueError("tile_width and tile_height must be positive")
    if len(tiles) < tw * th:
        raise ValueError(f"not enough tiles for {tw}x{th} grid: have {len(tiles)}")
    rows: list[tuple[int, ...]] = []
    for tile_y in range(th):
        tile_row = list(tiles[tile_y * tw:(tile_y + 1) * tw])
        for py in range(GBA_4BPP_TILE_HEIGHT):
            stitched: list[int] = []
            for tile in tile_row:
                stitched.extend(int(v) & 0x0F for v in tile[py])
            rows.append(tuple(stitched))
    return tuple(rows)


def read_gba_battle_command_label_tiles(
    rom: bytes | bytearray | memoryview | None = None,
) -> tuple[tuple[tuple[int, ...], ...], ...]:
    """Decode the full battle command-label atlas into 270 native 4bpp tiles."""
    payload = read_gba_battle_command_label_atlas(rom)
    tiles = decode_gba_4bpp_tiles(payload, tile_count=GBA_BATTLE_COMMAND_LABEL_ATLAS_TILE_COUNT)
    if len(tiles) != GBA_BATTLE_COMMAND_LABEL_ATLAS_TILE_COUNT:
        raise ValueError("battle command label tile count mismatch")
    return tiles


def read_gba_battle_command_label_images(
    rom: bytes | bytearray | memoryview | None = None,
) -> tuple[tuple[tuple[int, ...], ...], ...]:
    """Return the 30 battle command labels as 24x24 palette-index images.

    Native atlas layout is fixed and compact: 30 labels, each label occupying
    exactly 9 consecutive 8x8 4bpp tiles in a row-major 3x3 tile grid.  This
    helper keeps the palette indices intact; it does not guess RGB colors.
    """
    tiles = read_gba_battle_command_label_tiles(rom)
    labels: list[tuple[tuple[int, ...], ...]] = []
    for label_idx in range(GBA_BATTLE_COMMAND_LABEL_COUNT):
        start = label_idx * GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL
        label_tiles = tiles[start:start + GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL]
        labels.append(stitch_gba_4bpp_tile_grid(
            label_tiles,
            tile_width=GBA_BATTLE_COMMAND_LABEL_TILE_GRID_WIDTH,
            tile_height=GBA_BATTLE_COMMAND_LABEL_TILE_GRID_HEIGHT,
        ))
    return tuple(labels)


def gba_battle_command_label_atlas_summary(
    rom: bytes | bytearray | memoryview | None = None,
) -> dict[str, object]:
    """Summarize the modeled command-label atlas decode surface."""
    labels = read_gba_battle_command_label_images(rom)
    nonzero_pixels = tuple(
        sum(1 for row in label for px in row if int(px) != 0)
        for label in labels
    )
    palettes = tuple(
        tuple(sorted({int(px) & 0x0F for row in label for px in row}))
        for label in labels
    )
    return {
        "atlas_offset": GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET,
        "atlas_size": GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE,
        "tile_count": GBA_BATTLE_COMMAND_LABEL_ATLAS_TILE_COUNT,
        "label_count": GBA_BATTLE_COMMAND_LABEL_COUNT,
        "tiles_per_label": GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL,
        "label_width": GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH,
        "label_height": GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT,
        "tile_base": GBA_BATTLE_COMMAND_LABEL_TILE_BASE,
        "nonzero_pixels_by_label": nonzero_pixels,
        "palettes_by_label": palettes,
        "command_label_4bpp_decoder_modeled": True,
    }

def decompress_gba_battle_template_payloads(
    *,
    is_naval: bool = False,
    selector: int = 0,
    rom: bytes | bytearray | memoryview | None = None,
) -> dict[str, bytes]:
    """Return exact decompressed prelude/selected battle-template payloads.

    This follows the confirmed ``0x080474BC`` selector surface: naval battles
    use template ``4/5`` without a prelude; non-naval battles load prelude
    ``0x1E`` and selected template ``0x1C/0x1D``.
    """
    raw = None if rom is None else bytes(rom)
    prelude_idx, selected_idx = gba_battle_template_indices(is_naval=is_naval, selector=selector)
    out: dict[str, bytes] = {}
    if prelude_idx >= 0:
        out["prelude"] = decompress_battle_resource_exact(prelude_idx, raw, is_offset=False)
    else:
        out["prelude"] = b""
    out["selected"] = decompress_battle_resource_exact(selected_idx, raw, is_offset=False)
    return out


def gba_battle_terrain_resource_offset(index: int, rom: bytes | bytearray | memoryview | None = None) -> int:
    """Return the native terrain-grid resource offset from ``0x0827E1D8``."""
    if rom is None:
        asset = _assets.read_battle_terrain_resource_offsets() if _assets is not None else None
        if asset is not None:
            return _read_u32_from_asset_table(asset, int(index), name="battle terrain resource offset table")
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    off = _rom_file_offset(GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR) + int(index) * 4
    return _read_u32_at_off(raw, off)


def gba_battle_terrain_resource_file_offset(index: int, rom: bytes | bytearray | memoryview | None = None) -> int:
    return _rom_file_offset(GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + gba_battle_terrain_resource_offset(index, rom)


def decompress_gba_battle_terrain_resource(index: int, rom: bytes | bytearray | memoryview | None = None) -> bytes:
    """Exact terrain-grid resource decoder used by ``0x080059F8``.

    Terrain-grid resources use the same KOEI LZ-family bitstream as battle
    templates, but a different table/blob pair: ``0x0827E1D8`` and
    ``0x084A2442``.  The terrain entries consumed by ``0x08047140`` decompress
    to one 20x11 byte layer each.
    """
    if rom is None:
        asset = _asset_battle_terrain_resource(int(index))
        if asset is not None:
            return bytes(asset)
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    resource_offset = gba_battle_terrain_resource_offset(index, raw)
    payload = _decompress_gba_lz_by_offset(
        resource_offset,
        raw,
        blob_addr=GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR,
        label=f"battle terrain resource[{int(index)}]",
    )
    return bytes(payload)


def battle_terrain_resource_compressed_stream_size(index: int, rom: bytes | bytearray | memoryview | None = None) -> int:
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    resource_offset = gba_battle_terrain_resource_offset(index, raw)
    _payload, consumed = _decompress_gba_lz_by_offset(
        resource_offset,
        raw,
        blob_addr=GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR,
        label=f"battle terrain resource[{int(index)}]",
        return_consumed=True,
    )
    return int(consumed)


def gba_battle_terrain_resource_indices(*, map_class: int = 0, mode_flag: int = 0) -> tuple[int, int]:
    """Return the raw-layer and packed-low/high resource indices for 0x08047140."""
    cls = int(map_class)
    if int(mode_flag) != 0:
        if not 0 <= cls < GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT:
            raise ValueError(f"direct battle terrain map_class must be 0..{GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT - 1}, got {cls}")
        return (GBA_BATTLE_TERRAIN_DIRECT_RAW_INDEX_BASE + cls, GBA_BATTLE_TERRAIN_DIRECT_PACKED_INDEX_BASE + cls)
    if not 0 <= cls < GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT:
        raise ValueError(f"compact battle terrain map_class must be 0..{GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT - 1}, got {cls}")
    return (GBA_BATTLE_TERRAIN_COMPACT_RAW_INDEX_BASE + cls, GBA_BATTLE_TERRAIN_COMPACT_PACKED_INDEX_BASE + cls)


def gba_battle_current_city_work_terrain_params(current_city_work: bytes | bytearray | memoryview) -> dict[str, int]:
    """Decode the terrain parameters consumed by native ``0x08047140``.

    The confirmed current-city-work fields are byte ``+0x0C`` for map class and
    byte ``+0x10`` for the direct-vs-compact mode flag.  Byte ``+0x00`` is also
    returned because bit ``0x20`` controls whether the low layer is preserved by
    ``0x08046F24``.
    """
    raw = bytes(current_city_work)
    if len(raw) <= max(GBA_BATTLE_CURRENT_CITY_WORK_MAP_CLASS_OFFSET, GBA_BATTLE_CURRENT_CITY_WORK_MODE_FLAG_OFFSET):
        raise ValueError(
            f"current_city_work must contain offsets +0x{GBA_BATTLE_CURRENT_CITY_WORK_MAP_CLASS_OFFSET:02X} "
            f"and +0x{GBA_BATTLE_CURRENT_CITY_WORK_MODE_FLAG_OFFSET:02X}; got {len(raw)} bytes"
        )
    flags = int(raw[GBA_BATTLE_CURRENT_CITY_WORK_FLAGS_OFFSET]) & 0xFF if raw else 0
    return {
        "current_city_work_base": GBA_BATTLE_CURRENT_CITY_WORK_BASE,
        "map_class_offset": GBA_BATTLE_CURRENT_CITY_WORK_MAP_CLASS_OFFSET,
        "mode_flag_offset": GBA_BATTLE_CURRENT_CITY_WORK_MODE_FLAG_OFFSET,
        "flags_offset": GBA_BATTLE_CURRENT_CITY_WORK_FLAGS_OFFSET,
        "map_class": int(raw[GBA_BATTLE_CURRENT_CITY_WORK_MAP_CLASS_OFFSET]) & 0xFF,
        "mode_flag": int(raw[GBA_BATTLE_CURRENT_CITY_WORK_MODE_FLAG_OFFSET]) & 0xFF,
        "current_city_work_flags": flags,
        "low_preserve_flag_set": 1 if (flags & GBA_BATTLE_TERRAIN_LOW_PRESERVE_FLAG) else 0,
    }


def gba_battle_visual_resource_index(*, map_class: int = 0, mode_flag: int = 0) -> int:
    """Return the companion visual/background resource index.

    This is the resource-selector side of ``0x08046EAC / 0x08046EE0``.  The
    subsequent native visual decode chain is intentionally kept separate; this
    helper only resolves the exact table entry used for the compressed payload.
    """
    cls = int(map_class)
    if int(mode_flag) != 0:
        if not 0 <= cls < GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT:
            raise ValueError(f"direct battle visual map_class must be 0..{GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT - 1}, got {cls}")
        return GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE + cls
    if not 0 <= cls < GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT:
        raise ValueError(f"compact battle visual map_class must be 0..{GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT - 1}, got {cls}")
    return GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE + cls


def decompress_gba_battle_visual_resource(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    rom: bytes | bytearray | memoryview | None = None,
) -> bytes:
    """Decompress the exact visual/background resource selected for a map.

    The resource table/blob pair is the same one used by terrain-grid resources
    (``0x0827E1D8`` / ``0x084A2442``).  Most background entries decompress to
    ``0xDC0`` bytes, the size copied by the native visual family.
    """
    return decompress_gba_battle_terrain_resource(gba_battle_visual_resource_index(map_class=map_class, mode_flag=mode_flag), rom)


def gba_battle_visual_resource_summary(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    rom: bytes | bytearray | memoryview | None = None,
) -> dict[str, object]:
    idx = gba_battle_visual_resource_index(map_class=map_class, mode_flag=mode_flag)
    raw = None if rom is None else bytes(rom)
    off = gba_battle_terrain_resource_offset(idx, raw)
    payload = decompress_gba_battle_terrain_resource(idx, raw)
    return {
        "visual_resource_index": int(idx),
        "visual_resource_offset": int(off),
        "visual_payload_size": len(payload),
        "visual_payload_is_full_0xdc0": len(payload) == GBA_BATTLE_VISUAL_COPY_SIZE,
        "visual_copy_dst_addr": GBA_BATTLE_VISUAL_COPY_DST_ADDR,
        "visual_copy_size": GBA_BATTLE_VISUAL_COPY_SIZE,
        "visual_resource_loader_compact_addr": GBA_BATTLE_VISUAL_RESOURCE_LOADER_COMPACT_ADDR,
        "visual_resource_loader_direct_addr": GBA_BATTLE_VISUAL_RESOURCE_LOADER_DIRECT_ADDR,
        "visual_decode_chain_a_addr": GBA_BATTLE_VISUAL_DECODE_CHAIN_A_ADDR,
        "visual_decode_chain_b_addr": GBA_BATTLE_VISUAL_DECODE_CHAIN_B_ADDR,
        "background_visual_resource_modeled": True,
    }


def _layer_payload_220(payload: bytes | bytearray | memoryview, *, name: str) -> bytes:
    raw = bytes(payload)
    if len(raw) < GBA_BATTLE_GRID_CELL_COUNT:
        raise ValueError(f"{name} must be at least {GBA_BATTLE_GRID_CELL_COUNT} bytes, got {len(raw)}")
    return raw[:GBA_BATTLE_GRID_CELL_COUNT]


def _base_low_layer_for_unpack(base_low_layer: bytes | bytearray | memoryview | None = None) -> bytearray:
    if base_low_layer is None:
        return bytearray(GBA_BATTLE_GRID_CELL_COUNT)
    raw = bytes(base_low_layer)
    if len(raw) < GBA_BATTLE_GRID_CELL_COUNT:
        raise ValueError(f"base low layer must be at least {GBA_BATTLE_GRID_CELL_COUNT} bytes, got {len(raw)}")
    return bytearray(raw[:GBA_BATTLE_GRID_CELL_COUNT])


def unpack_gba_battle_terrain_layers(
    raw_payload: bytes | bytearray | memoryview,
    packed_payload: bytes | bytearray | memoryview,
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    current_city_work_flags: int = 0,
    base_low_layer: bytes | bytearray | memoryview | None = None,
    source: str = "0x08046F24",
) -> GbaBattleTerrainLayers:
    """Port of ``0x08046F24`` over two decompressed 20x11 payloads.

    The first payload is copied to ``0x0200F960`` (raw marker layer).  The second
    payload stores ``terrain_lo`` in the low nibble and ``terrain_hi`` in the high
    nibble.  Native bit ``current_city_work[0] & 0x20`` skips low-layer writes;
    this function preserves a supplied ``base_low_layer`` for that exact branch.
    """
    raw_src = _layer_payload_220(raw_payload, name="raw terrain payload")
    packed_src = _layer_payload_220(packed_payload, name="packed terrain payload")
    raw_layer = bytearray(raw_src)
    low_layer = _base_low_layer_for_unpack(base_low_layer)
    high_layer = bytearray(GBA_BATTLE_GRID_CELL_COUNT)
    preserve_low = bool(int(current_city_work_flags) & GBA_BATTLE_TERRAIN_LOW_PRESERVE_FLAG)

    for i, value in enumerate(packed_src):
        b = int(value) & 0xFF
        if not preserve_low:
            low_layer[i] = b & 0x0F
        high_layer[i] = (b >> 4) & 0x0F

    cls = int(map_class) & 0xFF
    mode = int(mode_flag) & 0xFF
    # Native 0x080470A8 / 0x080470C0 / 0x080470D8 / 0x080470F0 patch.
    if mode == 1 and cls == GBA_BATTLE_TERRAIN_DIRECT_PATCH_CLASS:
        for idx in (0xC2, 0xC3):
            low_layer[idx] = 3
            high_layer[idx] = 4
    # Native 0x08047118 patch.
    if mode == 0 and cls == GBA_BATTLE_TERRAIN_COMPACT_RAW_PATCH_CLASS:
        raw_layer[0x64] = 0xFF

    return GbaBattleTerrainLayers(
        raw_layer=bytes(raw_layer),
        low_layer=bytes(low_layer),
        high_layer=bytes(high_layer),
        map_class=cls,
        mode_flag=mode,
        source=str(source),
    )


def load_gba_battle_terrain_layers(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    current_city_work_flags: int = 0,
    base_low_layer: bytes | bytearray | memoryview | None = None,
    rom: bytes | bytearray | memoryview | None = None,
) -> GbaBattleTerrainLayers:
    """Execute the modeled ``0x08047140 -> 0x08046F24`` terrain chain."""
    raw = None if rom is None else bytes(rom)
    raw_idx, packed_idx = gba_battle_terrain_resource_indices(map_class=map_class, mode_flag=mode_flag)
    raw_payload = decompress_gba_battle_terrain_resource(raw_idx, raw)
    packed_payload = decompress_gba_battle_terrain_resource(packed_idx, raw)
    return unpack_gba_battle_terrain_layers(
        raw_payload,
        packed_payload,
        map_class=map_class,
        mode_flag=mode_flag,
        current_city_work_flags=current_city_work_flags,
        base_low_layer=base_low_layer,
        source=f"0x08047140 raw_idx={raw_idx} packed_idx={packed_idx}",
    )


def load_gba_battle_terrain_layers_from_current_city_work(
    current_city_work: bytes | bytearray | memoryview,
    *,
    base_low_layer: bytes | bytearray | memoryview | None = None,
    rom: bytes | bytearray | memoryview | None = None,
) -> GbaBattleTerrainLayers:
    """Execute ``0x08047140`` using exact current-city-work bytes."""
    params = gba_battle_current_city_work_terrain_params(current_city_work)
    return load_gba_battle_terrain_layers(
        map_class=int(params["map_class"]),
        mode_flag=int(params["mode_flag"]),
        current_city_work_flags=int(params["current_city_work_flags"]),
        base_low_layer=base_low_layer,
        rom=rom,
    )


def load_gba_battle_launch_terrain_layers(src_city, target_city, *, reinforcement: bool = False, rom=None) -> GbaBattleTerrainLayers:
    """Best current launch binding for the battle terrain layers.

    The native source is ``current_city_work[0x0C]`` / ``[0x10]``.  The CLI shell
    mirrors the already-used launch surface: target ``city_class`` selects the
    map class and reinforcement selects the direct-vs-compact mode flag.
    """
    del src_city  # native launch currently derives the terrain from target-side work context.
    map_class = int(getattr(target_city, "city_class", 0)) & 0xFF
    mode_flag = 1 if bool(reinforcement) else 0
    return load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=rom)


def validate_gba_battle_rom_constants(rom: bytes | bytearray | memoryview | None = None) -> dict[str, object]:
    raw = load_gba_rom_bytes() if rom is None else bytes(rom)
    cost = read_gba_battle_terrain_cost_table(raw)
    deploy = read_gba_battle_fixed_deployment_template(raw)
    mirror = read_gba_battle_non_naval_mirror_template(raw)
    offsets = {idx: gba_battle_resource_offset(idx, raw) for idx in GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED}
    problems: list[str] = []
    if cost != GBA_BATTLE_TERRAIN_COST_TABLE:
        problems.append("terrain cost table mismatch")
    if deploy != GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE:
        problems.append("deployment template mismatch")
    if mirror != GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE:
        problems.append("non-naval mirror template mismatch")
    for idx, expected in GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED.items():
        if int(offsets.get(idx, -1)) != int(expected):
            problems.append(f"resource offset {idx} mismatch")
    return {"ok": not problems, "problems": tuple(problems), "terrain_cost_table": cost, "resource_offsets": offsets}


def gba_battle_grid_index(x: int, y: int) -> int:
    x_i = int(x)
    y_i = int(y)
    if not (0 <= x_i < GBA_BATTLE_GRID_WIDTH and 0 <= y_i < GBA_BATTLE_GRID_HEIGHT):
        raise IndexError(f"battle grid coordinate out of range: {x_i},{y_i}")
    return y_i * GBA_BATTLE_GRID_WIDTH + x_i


def gba_battle_terrain_code(low_layer: bytes | bytearray | memoryview, x: int, y: int) -> int:
    if len(low_layer) != GBA_BATTLE_GRID_CELL_COUNT:
        raise ValueError(f"low_layer must be {GBA_BATTLE_GRID_CELL_COUNT} bytes")
    return int(low_layer[gba_battle_grid_index(x, y)]) & 0x0F


def gba_battle_terrain_cost(code: int) -> int:
    return int(GBA_BATTLE_TERRAIN_COST_TABLE[int(code) & 0x0F])


def gba_battle_terrain_blocked(code: int) -> bool:
    return gba_battle_terrain_cost(code) == 0x00FF


def gba_battle_layer_to_rows(layer: bytes | bytearray | memoryview) -> tuple[tuple[int, ...], ...]:
    if len(layer) != GBA_BATTLE_GRID_CELL_COUNT:
        raise ValueError(f"layer must be {GBA_BATTLE_GRID_CELL_COUNT} bytes")
    return tuple(tuple(int(layer[y * GBA_BATTLE_GRID_WIDTH + x]) & 0xFF for x in range(GBA_BATTLE_GRID_WIDTH)) for y in range(GBA_BATTLE_GRID_HEIGHT))


def gba_battle_layer_summary(low_layer: bytes | bytearray | memoryview, raw_layer=None, high_layer=None) -> dict[str, object]:
    if len(low_layer) != GBA_BATTLE_GRID_CELL_COUNT:
        raise ValueError(f"low_layer must be {GBA_BATTLE_GRID_CELL_COUNT} bytes")
    palette: dict[int, int] = {}
    blocked = 0
    for b in bytes(low_layer):
        code = int(b) & 0x0F
        palette[code] = palette.get(code, 0) + 1
        if gba_battle_terrain_blocked(code):
            blocked += 1
    out: dict[str, object] = {
        "cells": GBA_BATTLE_GRID_CELL_COUNT,
        "terrain_palette": dict(sorted(palette.items())),
        "blocked_cells": blocked,
        "blocked_codes": GBA_BATTLE_BLOCKED_TERRAIN_CODES,
    }
    if raw_layer is not None:
        raw = bytes(raw_layer)[:GBA_BATTLE_GRID_CELL_COUNT]
        raw_palette: dict[int, int] = {}
        for b in raw:
            raw_palette[int(b) & 0xFF] = raw_palette.get(int(b) & 0xFF, 0) + 1
        out["raw_palette"] = dict(sorted(raw_palette.items()))
        out["marker_0a_count"] = raw.count(0x0A)
        out["marker_0b_count"] = raw.count(0x0B)
    if high_layer is not None:
        hi = bytes(high_layer)[:GBA_BATTLE_GRID_CELL_COUNT]
        high_palette: dict[int, int] = {}
        for b in hi:
            high_palette[int(b) & 0xFF] = high_palette.get(int(b) & 0xFF, 0) + 1
        out["high_palette"] = dict(sorted(high_palette.items()))
    return out


def gba_battle_family_name(mode_flag: int) -> str:
    return "direct" if int(mode_flag) != 0 else "compact"


def gba_battle_family_variant_count(mode_flag: int) -> int:
    return 96 if int(mode_flag) != 0 else 51


def gba_battle_template_indices(*, is_naval: bool = False, selector: int = 0) -> tuple[int, int]:
    if is_naval:
        return (-1, 5 if int(selector) else 4)
    return (0x1E, 0x1D if int(selector) else 0x1C)


def build_gba_battle_resource_surface(*, map_class: int = 0, mode_flag: int = 0, is_naval: bool = False, selector: int = 0, rom=None) -> GbaBattleResourceSurface:
    raw = None if rom is None else bytes(rom)
    try:
        if raw is None:
            constants_ok = (
                read_gba_battle_terrain_cost_table() == GBA_BATTLE_TERRAIN_COST_TABLE
                and read_gba_battle_fixed_deployment_template() == GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE
                and read_gba_battle_non_naval_mirror_template() == GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE
            )
        else:
            constants_ok = bool(validate_gba_battle_rom_constants(raw).get("ok", False))
    except Exception:
        constants_ok = False
    prelude_idx, selected_idx = gba_battle_template_indices(is_naval=is_naval, selector=selector)
    def _off(idx: int) -> int:
        if idx < 0:
            return 0
        if raw is not None:
            try:
                return int(gba_battle_resource_offset(idx, raw))
            except Exception:
                pass
        return int(GBA_BATTLE_RESOURCE_OFFSETS_CONFIRMED.get(idx, 0))
    def _decompressed_size(idx: int) -> int:
        if idx < 0:
            return 0
        try:
            return len(decompress_battle_resource_exact(idx, raw, is_offset=False))
        except Exception:
            return 0

    terrain_raw_idx = terrain_packed_idx = -1
    terrain_raw_off = terrain_packed_off = 0
    terrain_raw_size = terrain_packed_size = 0
    terrain_summary: dict[str, object] = {}
    terrain_layers_modeled = False
    try:
        terrain_raw_idx, terrain_packed_idx = gba_battle_terrain_resource_indices(map_class=map_class, mode_flag=mode_flag)
        terrain_raw_off = gba_battle_terrain_resource_offset(terrain_raw_idx, raw)
        terrain_packed_off = gba_battle_terrain_resource_offset(terrain_packed_idx, raw)
        terrain_layers = load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=raw)
        terrain_raw_size = len(terrain_layers.raw_layer)
        terrain_packed_size = GBA_BATTLE_GRID_CELL_COUNT
        terrain_summary = terrain_layers.summary()
        terrain_layers_modeled = True
    except Exception as exc:
        terrain_summary = {"error": str(exc)}

    visual_index = -1
    visual_offset = 0
    visual_size = 0
    visual_full = False
    visual_modeled = False
    command_label_decoder_modeled = False
    try:
        visual_summary = gba_battle_visual_resource_summary(map_class=map_class, mode_flag=mode_flag, rom=raw)
        visual_index = int(visual_summary.get("visual_resource_index", -1))
        visual_offset = int(visual_summary.get("visual_resource_offset", 0))
        visual_size = int(visual_summary.get("visual_payload_size", 0))
        visual_full = bool(visual_summary.get("visual_payload_is_full_0xdc0", False))
        visual_modeled = True
    except Exception:
        visual_modeled = False
    try:
        command_label_decoder_modeled = bool(gba_battle_command_label_atlas_summary(raw).get("command_label_4bpp_decoder_modeled", False))
    except Exception:
        command_label_decoder_modeled = False

    return GbaBattleResourceSurface(
        map_class=int(map_class) & 0xFF,
        mode_flag=int(mode_flag) & 0xFF,
        family=gba_battle_family_name(mode_flag),
        family_variant_count=gba_battle_family_variant_count(mode_flag),
        selected_template_index=int(selected_idx),
        selected_template_offset=_off(selected_idx),
        prelude_template_index=int(prelude_idx),
        prelude_template_offset=_off(prelude_idx),
        selected_template_decompressed_size=_decompressed_size(selected_idx),
        prelude_template_decompressed_size=_decompressed_size(prelude_idx),
        terrain_raw_resource_index=int(terrain_raw_idx),
        terrain_packed_resource_index=int(terrain_packed_idx),
        terrain_raw_resource_offset=int(terrain_raw_off),
        terrain_packed_resource_offset=int(terrain_packed_off),
        terrain_raw_payload_size=int(terrain_raw_size),
        terrain_packed_payload_size=int(terrain_packed_size),
        terrain_summary=terrain_summary,
        visual_resource_index=visual_index,
        visual_resource_offset=visual_offset,
        visual_payload_size=visual_size,
        visual_payload_is_full_0xdc0=visual_full,
        background_visual_resource_modeled=visual_modeled,
        command_label_4bpp_decoder_modeled=command_label_decoder_modeled,
        constants_verified_from_rom=constants_ok,
        terrain_layers_modeled=terrain_layers_modeled,
        native_decompressor_pending=False,
    )

def build_gba_battle_current_city_work_resource_surface(
    current_city_work: bytes | bytearray | memoryview,
    *,
    is_naval: bool = False,
    selector: int = 0,
) -> dict[str, object]:
    """Build a resource surface from exact current-city-work bytes."""
    params = gba_battle_current_city_work_terrain_params(current_city_work)
    surface = build_gba_battle_resource_surface(
        map_class=int(params["map_class"]),
        mode_flag=int(params["mode_flag"]),
        is_naval=is_naval,
        selector=selector,
    ).as_dict()
    surface.update(params)
    surface["map_class_source"] = "current_city_work[0x0C]"
    surface["mode_flag_source"] = "current_city_work[0x10]"
    surface["native_current_city_work_map_class_pending"] = False
    return surface


def build_gba_battle_launch_resource_surface(src_city, target_city, *, reinforcement: bool = False) -> dict[str, object]:
    map_class = int(getattr(target_city, "city_class", 0)) & 0xFF
    mode_flag = 1 if bool(reinforcement) else 0
    surface = build_gba_battle_resource_surface(map_class=map_class, mode_flag=mode_flag, is_naval=False, selector=0).as_dict()
    surface["map_class_source"] = "target_city.city_class shell; native current_city_work[0x0C] pending"
    surface["mode_flag_source"] = "reinforcement shell; native current_city_work[0x10] pending"
    surface["source_city_id"] = int(getattr(src_city, "id", -1))
    surface["target_city_id"] = int(getattr(target_city, "id", -1))
    return surface


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_') or name.startswith('build_gba_battle') or name.startswith('read_gba_battle') or name.startswith('validate_gba_battle') or name.startswith('decompress_battle') or name.startswith('decompress_gba_battle') or name.startswith('unpack_gba_battle') or name.startswith('load_gba_battle') or name == 'load_gba_rom_bytes']
