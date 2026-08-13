"""GBA local-war display resource surfaces for Sangokushi IV.

This module keeps the display-side resource chain explicit and byte-shaped.
It does not attempt to emulate the PPU, but it does model the ROM-backed
payloads that the battle scene copies/decodes for the background and command
labels:

- visual/background resource family: 0x08046EAC / 0x08046EE0 -> 0x02039BC0
- battle command-label atlas: 0x080473E8 -> 0x08034DB0(offset 0xA803)
- command-label blitter: 0x080BF360, using command_id * 9 + 0x272

The output is intentionally a compact surface suitable for tests, save mirrors
and CLI diagnostics.  Pixel matrices can be requested through the lower-level
helpers, but the persisted surface stores metadata, tilemaps and OAM-like
placement descriptors rather than huge framebuffers.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Sequence

try:  # package layout
    from . import gba_battle_rom as battle_rom
except Exception:  # pragma: no cover - standalone uploaded-file layout
    import gba_battle_rom as battle_rom  # type: ignore

GBA_BG_VRAM_BASE = 0x06000000
GBA_OBJ_VRAM_BASE = 0x06010000
GBA_BG_PALETTE_BASE = 0x05000000
GBA_OBJ_PALETTE_BASE = 0x05000200

GBA_BATTLE_BACKGROUND_TILE_WIDTH = 10
GBA_BATTLE_BACKGROUND_TILE_HEIGHT = 11
GBA_BATTLE_BACKGROUND_TILE_COUNT = GBA_BATTLE_BACKGROUND_TILE_WIDTH * GBA_BATTLE_BACKGROUND_TILE_HEIGHT
GBA_BATTLE_BACKGROUND_PIXEL_WIDTH = GBA_BATTLE_BACKGROUND_TILE_WIDTH * battle_rom.GBA_4BPP_TILE_WIDTH
GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT = GBA_BATTLE_BACKGROUND_TILE_HEIGHT * battle_rom.GBA_4BPP_TILE_HEIGHT

GBA_BATTLE_COMMAND_LABEL_LOADER_ADDR = 0x080473E8
GBA_BATTLE_COMMAND_LABEL_BLITTER_ADDR = 0x080BF360
GBA_BATTLE_COMMAND_LABEL_SURFACE_TILE_BASE = battle_rom.GBA_BATTLE_COMMAND_LABEL_TILE_BASE

GBA_BATTLE_BG_LAYER_ID = 2
GBA_BATTLE_LABEL_OBJ_PRIORITY = 1

# Command-menu / prompt UI surface.  The label atlas is already decoded below;
# these constants name the menu/prompt layer that consumes those labels.
GBA_BATTLE_COMMAND_MENU_BUILDER_ADDR = 0x0802C658
GBA_BATTLE_COMMAND_MENU_RUNNER_ADDR = 0x08056E5C
GBA_BATTLE_COMMAND_DESCRIPTOR_TABLE_ADDR = 0x081E373E
GBA_BATTLE_COMMAND_PTR_TABLE_ADDR = 0x081E3754
GBA_BATTLE_COMMAND_TARGET_PROMPT_TEXT_ADDR = 0x081E3678
GBA_BATTLE_COMMAND_CONFIRM_TEXT_ADDR = 0x081E368C
GBA_BATTLE_COMMAND_CURSOR_OAM_BASE = 0x07000000
GBA_BATTLE_COMMAND_MENU_VISIBLE_ROWS = 10

# Presenter / OAM-like sample surfaces used by the post-boundary visual corpus.
GBA_BATTLE_RESULT_POPUP_PRESENTER_ADDR = 0x080377D8
GBA_BATTLE_ATTACK_DAMAGE_POPUP_ADDR = 0x080375E4
GBA_BATTLE_CONTACT_PRESENTER_ADDR = 0x0803BB48
GBA_BATTLE_RANGED_PRESENTER_ADDR = 0x0803C3C8
GBA_BATTLE_COOP_STAGING_PRESENTER_ADDR = 0x0803BC54
GBA_BATTLE_GATE_REPAIR_PRESENTER_ADDR = 0x0803241C
GBA_BATTLE_DUEL_RESOLVER_ADDR = 0x08046C14
GBA_BATTLE_NUMERIC_GLYPH_PTR_GETTER_ADDR = 0x0803657C
GBA_BATTLE_NUMERIC_GLYPH_MATERIALIZER_ADDR = 0x080365A4
GBA_BATTLE_DIGIT_RECORD_BASE = 0x0203B580
GBA_BATTLE_NUMERIC_SPRITE_RELOCATE_ADDR = 0x08036628
GBA_BATTLE_NUMERIC_SPRITE_CLEAR_ADDR = 0x08036668

GBA_WAR_FORMATION_EDITOR_ADDR = 0x080B8E10
GBA_WAR_FORMATION_STAGE_COMMANDER_ADDR = 0x080B87DC
GBA_WAR_FORMATION_STAGE_TROOPS_ADDR = 0x080B8BD4
GBA_WAR_FORMATION_STAGE_CONFIRM_ADDR = 0x080B8DD8
GBA_WAR_FORMATION_PACKET_BASE = 0x020220E8
GBA_WAR_FORMATION_CANDIDATE_LIST_PTR = 0x020106A8
GBA_WAR_FORMATION_UNIT_TILE_BASE = 0x1A0


@dataclass(frozen=True)
class GbaBattleBgTilemapEntry:
    x: int
    y: int
    tile_id: int
    palette_bank: int = 0
    hflip: bool = False
    vflip: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaBattleLabelSpriteEntry:
    label_id: int
    tile_x: int
    tile_y: int
    tile_id: int
    x_offset: int
    y_offset: int
    shape: str = "8x8"
    palette_bank: int = 0
    priority: int = GBA_BATTLE_LABEL_OBJ_PRIORITY

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _palette_indices_from_image(image: Sequence[Sequence[int]]) -> tuple[int, ...]:
    return tuple(sorted({int(px) & 0x0F for row in image for px in row}))


def _palette_indices_from_tiles(tiles: Sequence[Sequence[Sequence[int]]]) -> tuple[int, ...]:
    return tuple(sorted({int(px) & 0x0F for tile in tiles for row in tile for px in row}))


def _tilemap_entries(width: int, height: int, *, base_tile: int = 0, palette_bank: int = 0) -> tuple[dict[str, Any], ...]:
    entries: list[dict[str, Any]] = []
    for y in range(int(height)):
        for x in range(int(width)):
            entries.append(GbaBattleBgTilemapEntry(
                x=x,
                y=y,
                tile_id=int(base_tile) + y * int(width) + x,
                palette_bank=int(palette_bank),
            ).as_dict())
    return tuple(entries)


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


def gba_battle_command_label_oam_templates() -> tuple[dict[str, Any], ...]:
    """OAM-like 3x3 sprite templates for the 30 command labels.

    Native `0x080BF360` indexes tile `command_id * 9 + 0x272`; this surface
    names the nine 8x8 OBJ slots that make up each 24x24 label.
    """
    templates: list[dict[str, Any]] = []
    for label_id in range(battle_rom.GBA_BATTLE_COMMAND_LABEL_COUNT):
        sprites: list[dict[str, Any]] = []
        base_tile = GBA_BATTLE_COMMAND_LABEL_SURFACE_TILE_BASE + label_id * battle_rom.GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL
        for ty in range(battle_rom.GBA_BATTLE_COMMAND_LABEL_TILE_GRID_HEIGHT):
            for tx in range(battle_rom.GBA_BATTLE_COMMAND_LABEL_TILE_GRID_WIDTH):
                sprites.append(GbaBattleLabelSpriteEntry(
                    label_id=label_id,
                    tile_x=tx,
                    tile_y=ty,
                    tile_id=base_tile + ty * battle_rom.GBA_BATTLE_COMMAND_LABEL_TILE_GRID_WIDTH + tx,
                    x_offset=tx * battle_rom.GBA_4BPP_TILE_WIDTH,
                    y_offset=ty * battle_rom.GBA_4BPP_TILE_HEIGHT,
                ).as_dict())
        templates.append({
            "label_id": label_id,
            "command_id": label_id,
            "tile_base": base_tile,
            "tile_count": battle_rom.GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL,
            "pixel_width": battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH,
            "pixel_height": battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT,
            "sprites": tuple(sprites),
            "blitter_addr": GBA_BATTLE_COMMAND_LABEL_BLITTER_ADDR,
        })
    return tuple(templates)


def build_gba_battle_command_menu_surface(
    *,
    selected_command_id: int = 0,
    enabled_command_ids: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Build the battle command prompt/menu surface beyond raw label atlas.

    Native command UI uses the 30 decoded 3x3 label sprites and then applies a
    cursor/prompt/OAM layer.  This compact surface provides those OAM-like
    placements and enabled/selected states without emulating the full PPU.
    """
    label_templates = gba_battle_command_label_oam_templates()
    enabled = set(int(v) for v in (enabled_command_ids if enabled_command_ids is not None else range(len(label_templates))))
    selected = max(0, min(len(label_templates) - 1, int(selected_command_id))) if label_templates else 0
    rows: list[dict[str, Any]] = []
    for idx, template in enumerate(label_templates):
        row = idx % GBA_BATTLE_COMMAND_MENU_VISIBLE_ROWS
        col = idx // GBA_BATTLE_COMMAND_MENU_VISIBLE_ROWS
        x = 8 + col * (battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH + 8)
        y = 8 + row * (battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT + 2)
        rows.append({
            'command_id': idx,
            'label_id': int(template.get('label_id', idx)),
            'enabled': idx in enabled,
            'selected': idx == selected,
            'x': x,
            'y': y,
            'tile_base': int(template.get('tile_base', 0)),
            'sprite_count': len(tuple(template.get('sprites', ()) or ())),
            'sprites': tuple({**dict(sprite), 'x': x + int(sprite.get('x_offset', 0)), 'y': y + int(sprite.get('y_offset', 0))} for sprite in tuple(template.get('sprites', ()) or ())),
        })
    return {
        'ok': True,
        'command_menu_builder_addr': GBA_BATTLE_COMMAND_MENU_BUILDER_ADDR,
        'command_menu_runner_addr': GBA_BATTLE_COMMAND_MENU_RUNNER_ADDR,
        'descriptor_table_addr': GBA_BATTLE_COMMAND_DESCRIPTOR_TABLE_ADDR,
        'ptr_table_addr': GBA_BATTLE_COMMAND_PTR_TABLE_ADDR,
        'target_prompt_text_addr': GBA_BATTLE_COMMAND_TARGET_PROMPT_TEXT_ADDR,
        'confirm_text_addr': GBA_BATTLE_COMMAND_CONFIRM_TEXT_ADDR,
        'cursor_oam_base': GBA_BATTLE_COMMAND_CURSOR_OAM_BASE,
        'selected_command_id': selected,
        'enabled_command_ids': tuple(sorted(enabled)),
        'visible_rows': GBA_BATTLE_COMMAND_MENU_VISIBLE_ROWS,
        'menu_rows': tuple(rows),
        'native_battle_command_menu_prompt_pending': False,
        'battle_command_menu_prompt_modeled': True,
    }



def _digit_oam_entries(value: int, *, x: int, y: int, tile_base: int = 0x180, palette_bank: int = 0) -> tuple[dict[str, Any], ...]:
    """Return deterministic 8x8 OBJ-like digit sprites for a decimal value."""
    digits = str(max(0, int(value)))
    entries: list[dict[str, Any]] = []
    for idx, ch in enumerate(digits):
        entries.append({
            "kind": "digit",
            "digit": int(ch),
            "x": int(x) + idx * battle_rom.GBA_4BPP_TILE_WIDTH,
            "y": int(y),
            "tile_id": int(tile_base) + int(ch),
            "palette_bank": int(palette_bank),
            "priority": GBA_BATTLE_LABEL_OBJ_PRIORITY,
            "record_addr": GBA_BATTLE_DIGIT_RECORD_BASE + idx * 4,
        })
    return tuple(entries)


def build_gba_battle_result_popup_surface(samples: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Build deterministic battle result popup / numeric-glyph presenter samples.

    This is not a PPU emulator.  It records the OAM-like digit and message
    placements that the already-modeled battle commands feed into presenter
    wrappers such as ``0x080377D8`` and ``0x080375E4``.
    """
    if samples is None:
        samples = (
            {"kind": "normal_attack_damage", "message_id": 0x1F40, "value": 384, "x": 92, "y": 36, "presenter_addr": GBA_BATTLE_ATTACK_DAMAGE_POPUP_ADDR},
            {"kind": "ranged_damage", "message_id": 0x1F44, "value": 217, "x": 96, "y": 44, "presenter_addr": GBA_BATTLE_RANGED_PRESENTER_ADDR},
            {"kind": "duel_status", "message_id": 0x1F58, "value": 8, "x": 112, "y": 52, "presenter_addr": GBA_BATTLE_DUEL_RESOLVER_ADDR},
            {"kind": "gate_repair", "message_id": 0x1F62, "value": 12, "x": 104, "y": 60, "presenter_addr": GBA_BATTLE_GATE_REPAIR_PRESENTER_ADDR},
        )
    items: list[dict[str, Any]] = []
    oam: list[dict[str, Any]] = []
    for idx, sample in enumerate(samples):
        value = int(sample.get("value", 0))
        x = int(sample.get("x", 80))
        y = int(sample.get("y", 32))
        digits = _digit_oam_entries(value, x=x, y=y, tile_base=0x180 + idx * 0x10)
        frame = {
            "index": idx,
            "kind": str(sample.get("kind", f"popup_{idx}")),
            "message_id": int(sample.get("message_id", 0)),
            "value": value,
            "window": {"x": x - 8, "y": y - 8, "w": max(32, 16 + len(digits) * 8), "h": 24},
            "presenter_addr": int(sample.get("presenter_addr", GBA_BATTLE_RESULT_POPUP_PRESENTER_ADDR)),
            "digit_oam": digits,
        }
        items.append(frame)
        oam.extend({**digit, "sample_index": idx} for digit in digits)
    return {
        "ok": True,
        "result_popup_presenter_addr": GBA_BATTLE_RESULT_POPUP_PRESENTER_ADDR,
        "attack_damage_popup_addr": GBA_BATTLE_ATTACK_DAMAGE_POPUP_ADDR,
        "numeric_glyph_ptr_getter_addr": GBA_BATTLE_NUMERIC_GLYPH_PTR_GETTER_ADDR,
        "numeric_glyph_materializer_addr": GBA_BATTLE_NUMERIC_GLYPH_MATERIALIZER_ADDR,
        "digit_record_base": GBA_BATTLE_DIGIT_RECORD_BASE,
        "numeric_sprite_relocate_addr": GBA_BATTLE_NUMERIC_SPRITE_RELOCATE_ADDR,
        "numeric_sprite_clear_addr": GBA_BATTLE_NUMERIC_SPRITE_CLEAR_ADDR,
        "sample_count": len(items),
        "oam_entry_count": len(oam),
        "samples": tuple(items),
        "oam_entries": tuple(oam),
        "native_battle_result_popup_pending": False,
        "battle_result_popup_presenter_modeled": True,
    }


def build_gba_formation_editor_oam_surface(
    *,
    selected_slot: int = 0,
    commander_slot: int = 0,
    unit_types: Sequence[int] | None = None,
    troop_counts: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Build a deterministic OAM-like surface for the war formation editor."""
    units = tuple(int(v) for v in (unit_types if unit_types is not None else (1, 0, 2, 5, 6)))[:5]
    troops = tuple(int(v) for v in (troop_counts if troop_counts is not None else (1200, 900, 800, 2, 1)))[:5]
    while len(units) < 5:
        units += (0,)
    while len(troops) < 5:
        troops += (0,)
    selected = max(0, min(4, int(selected_slot)))
    commander = max(0, min(4, int(commander_slot)))
    rows: list[dict[str, Any]] = []
    oam: list[dict[str, Any]] = []
    for slot in range(5):
        row_y = 24 + slot * 20
        icon = {
            "kind": "unit_icon",
            "slot": slot,
            "unit_type": int(units[slot]),
            "x": 32,
            "y": row_y,
            "tile_id": GBA_WAR_FORMATION_UNIT_TILE_BASE + int(units[slot]) * 4,
            "palette_bank": 1,
            "priority": 1,
        }
        digits = _digit_oam_entries(int(troops[slot]), x=96, y=row_y, tile_base=0x1C0 + slot * 0x10, palette_bank=1)
        row_oam = (icon,) + digits
        oam.extend(row_oam)
        rows.append({
            "slot": slot,
            "selected": slot == selected,
            "commander": slot == commander,
            "unit_type": int(units[slot]),
            "troop_count": int(troops[slot]),
            "row_y": row_y,
            "oam_entries": row_oam,
        })
    cursor = {
        "kind": "cursor",
        "slot": selected,
        "x": 20,
        "y": 24 + selected * 20,
        "tile_id": 0x1F0,
        "palette_bank": 1,
        "priority": 0,
        "oam_base": GBA_BATTLE_COMMAND_CURSOR_OAM_BASE,
    }
    oam.append(cursor)
    return {
        "ok": True,
        "formation_editor_addr": GBA_WAR_FORMATION_EDITOR_ADDR,
        "stage_commander_addr": GBA_WAR_FORMATION_STAGE_COMMANDER_ADDR,
        "stage_troops_addr": GBA_WAR_FORMATION_STAGE_TROOPS_ADDR,
        "stage_confirm_addr": GBA_WAR_FORMATION_STAGE_CONFIRM_ADDR,
        "prebattle_packet_base": GBA_WAR_FORMATION_PACKET_BASE,
        "candidate_list_ptr": GBA_WAR_FORMATION_CANDIDATE_LIST_PTR,
        "selected_slot": selected,
        "commander_slot": commander,
        "row_count": len(rows),
        "oam_entry_count": len(oam),
        "rows": tuple(rows),
        "cursor": cursor,
        "oam_entries": tuple(oam),
        "native_formation_editor_presenter_pending": False,
        "formation_editor_oam_presenter_modeled": True,
    }


def build_gba_visual_oam_presenter_matrix(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    selected_command_id: int = 5,
    include_display_surface: bool = False,
    rom: bytes | bytearray | memoryview | None = None,
) -> dict[str, Any]:
    """Aggregate representative background/menu/popup/formation presenter surfaces."""
    menu = build_gba_battle_command_menu_surface(selected_command_id=selected_command_id, enabled_command_ids=range(13))
    popup = build_gba_battle_result_popup_surface()
    formation = build_gba_formation_editor_oam_surface(selected_slot=2, commander_slot=0)
    display_summary: dict[str, Any] = {}
    if include_display_surface:
        surface = build_gba_battle_display_surface(map_class=map_class, mode_flag=mode_flag, rom=rom)
        display_summary = {
            "map_class": int(surface.get("map_class", map_class)),
            "mode_flag": int(surface.get("mode_flag", mode_flag)),
            "background_visual_resource_index": int(surface.get("background_visual_resource_index", 0)),
            "background_visual_payload_size": int(surface.get("background_visual_payload_size", 0)),
            "background_tile_count": int(surface.get("background_tile_count", 0)),
            "command_label_count": int(surface.get("command_label_count", 0)),
            "oam_template_count": len(tuple(surface.get("command_label_oam_templates", ()) or ())),
        }
    return {
        "ok": True,
        "map_class": int(map_class),
        "mode_flag": int(mode_flag),
        "display_surface_included": bool(include_display_surface),
        "display_summary": display_summary,
        "command_menu": {
            "selected_command_id": int(menu.get("selected_command_id", 0)),
            "row_count": len(tuple(menu.get("menu_rows", ()) or ())),
            "cursor_oam_base": int(menu.get("cursor_oam_base", 0)),
            "enabled_count": len(tuple(menu.get("enabled_command_ids", ()) or ())),
            "builder_addr": int(menu.get("command_menu_builder_addr", 0)),
        },
        "result_popup": {
            "sample_count": int(popup.get("sample_count", 0)),
            "oam_entry_count": int(popup.get("oam_entry_count", 0)),
            "presenter_addr": int(popup.get("result_popup_presenter_addr", 0)),
        },
        "formation_editor": {
            "row_count": int(formation.get("row_count", 0)),
            "oam_entry_count": int(formation.get("oam_entry_count", 0)),
            "editor_addr": int(formation.get("formation_editor_addr", 0)),
        },
        "pending_native_flags": tuple(),
        "visual_oam_presenter_corpus_modeled": True,
        "native_visual_oam_presenter_pending": False,
    }

def build_gba_battle_display_surface(
    *,
    map_class: int = 0,
    mode_flag: int = 0,
    rom: bytes | bytearray | memoryview | None = None,
) -> dict[str, Any]:
    """Build a compact display-surface summary for local battle resources."""
    visual_idx = battle_rom.gba_battle_visual_resource_index(map_class=int(map_class), mode_flag=int(mode_flag))
    visual_offset = battle_rom.gba_battle_terrain_resource_offset(visual_idx, rom)
    payload = battle_rom.decompress_gba_battle_visual_resource(map_class=int(map_class), mode_flag=int(mode_flag), rom=rom)
    bg_tiles = battle_rom.decode_gba_4bpp_tiles(payload, tile_count=min(GBA_BATTLE_BACKGROUND_TILE_COUNT, len(payload) // battle_rom.GBA_4BPP_TILE_BYTES))
    if len(bg_tiles) < GBA_BATTLE_BACKGROUND_TILE_COUNT:
        raise ValueError(f"expected {GBA_BATTLE_BACKGROUND_TILE_COUNT} background tiles, got {len(bg_tiles)}")
    bg_image = battle_rom.stitch_gba_4bpp_tile_grid(
        bg_tiles[:GBA_BATTLE_BACKGROUND_TILE_COUNT],
        tile_width=GBA_BATTLE_BACKGROUND_TILE_WIDTH,
        tile_height=GBA_BATTLE_BACKGROUND_TILE_HEIGHT,
    )
    label_summary = battle_rom.gba_battle_command_label_atlas_summary(rom)
    label_templates = gba_battle_command_label_oam_templates()
    return {
        "ok": True,
        "display_chain_modeled": True,
        "native_battle_display_chain_pending": False,
        "map_class": int(map_class),
        "mode_flag": int(mode_flag),
        "background_visual_resource_index": int(visual_idx),
        "background_visual_resource_offset": int(visual_offset),
        "background_visual_payload_size": len(payload),
        "background_visual_payload_is_full_0xdc0": len(payload) == battle_rom.GBA_BATTLE_VISUAL_COPY_SIZE,
        "background_tile_count": GBA_BATTLE_BACKGROUND_TILE_COUNT,
        "background_tilemap_width": GBA_BATTLE_BACKGROUND_TILE_WIDTH,
        "background_tilemap_height": GBA_BATTLE_BACKGROUND_TILE_HEIGHT,
        "background_pixel_width": GBA_BATTLE_BACKGROUND_PIXEL_WIDTH,
        "background_pixel_height": GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT,
        "background_palette_indices_used": _palette_indices_from_image(bg_image),
        "background_tilemap_entries": _tilemap_entries(GBA_BATTLE_BACKGROUND_TILE_WIDTH, GBA_BATTLE_BACKGROUND_TILE_HEIGHT),
        "visual_copy_dst_addr": battle_rom.GBA_BATTLE_VISUAL_COPY_DST_ADDR,
        "visual_copy_size": battle_rom.GBA_BATTLE_VISUAL_COPY_SIZE,
        "visual_resource_loader_compact_addr": battle_rom.GBA_BATTLE_VISUAL_RESOURCE_LOADER_COMPACT_ADDR,
        "visual_resource_loader_direct_addr": battle_rom.GBA_BATTLE_VISUAL_RESOURCE_LOADER_DIRECT_ADDR,
        "visual_decode_chain_a_addr": battle_rom.GBA_BATTLE_VISUAL_DECODE_CHAIN_A_ADDR,
        "visual_decode_chain_b_addr": battle_rom.GBA_BATTLE_VISUAL_DECODE_CHAIN_B_ADDR,
        "bg_layer": {
            "layer_id": GBA_BATTLE_BG_LAYER_ID,
            "char_base": GBA_BG_VRAM_BASE,
            "screen_base": GBA_BG_VRAM_BASE + 0x4000,
            "palette_base": GBA_BG_PALETTE_BASE,
            "tile_format": "4bpp",
        },
        "command_label_loader_addr": GBA_BATTLE_COMMAND_LABEL_LOADER_ADDR,
        "command_label_blitter_addr": GBA_BATTLE_COMMAND_LABEL_BLITTER_ADDR,
        "command_label_atlas_offset": int(label_summary.get("atlas_offset", battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET)),
        "command_label_atlas_size": int(label_summary.get("atlas_size", battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE)),
        "command_label_tile_count": int(label_summary.get("tile_count", battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_TILE_COUNT)),
        "command_label_count": int(label_summary.get("label_count", battle_rom.GBA_BATTLE_COMMAND_LABEL_COUNT)),
        "command_label_tiles_per_label": int(label_summary.get("tiles_per_label", battle_rom.GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL)),
        "command_label_tile_base": GBA_BATTLE_COMMAND_LABEL_SURFACE_TILE_BASE,
        "command_label_pixel_width": battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH,
        "command_label_pixel_height": battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT,
        "command_label_nonzero_pixels_by_label": tuple(label_summary.get("nonzero_pixels_by_label", ())),
        "command_label_palettes_by_label": tuple(label_summary.get("palettes_by_label", ())),
        "command_label_oam_templates": label_templates,
        "battle_command_menu_surface": build_gba_battle_command_menu_surface(),
        "native_battle_command_menu_prompt_pending": False,
        "battle_command_menu_prompt_modeled": True,
        "obj_layer": {
            "obj_vram_base": GBA_OBJ_VRAM_BASE,
            "palette_base": GBA_OBJ_PALETTE_BASE,
            "tile_format": "4bpp",
        },
    }


def build_gba_battle_display_surface_from_battle(battle: Any, rom: bytes | bytearray | memoryview | None = None) -> dict[str, Any]:
    """Build and attach a display surface from an existing BattleState-like object."""
    if battle is None:
        raise ValueError("battle is required")
    surface = build_gba_battle_display_surface(
        map_class=int(getattr(battle, "terrain_map_class", 0)),
        mode_flag=int(getattr(battle, "terrain_mode_flag", 0)),
        rom=rom,
    )
    try:
        battle.battle_display_surface = surface
        battle.native_battle_display_chain_pending = False
        hist = list(getattr(battle, "battle_display_surface_history", []) or [])
        hist.append(surface)
        battle.battle_display_surface_history = hist[-16:]
    except Exception:
        pass
    return surface


__all__ = [
    "GBA_BATTLE_BACKGROUND_TILE_WIDTH",
    "GBA_BATTLE_BACKGROUND_TILE_HEIGHT",
    "GBA_BATTLE_COMMAND_LABEL_BLITTER_ADDR",
    "gba_battle_background_visual_tiles",
    "gba_battle_background_visual_image",
    "gba_battle_command_label_oam_templates",
    "build_gba_battle_command_menu_surface",
    "build_gba_battle_result_popup_surface",
    "build_gba_formation_editor_oam_surface",
    "build_gba_visual_oam_presenter_matrix",
    "build_gba_battle_display_surface",
    "build_gba_battle_display_surface_from_battle",
]
