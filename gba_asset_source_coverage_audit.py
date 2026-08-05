"""Audit ROM source entrypoints covered by the extracted GBA asset package.

Run after:
    python -S gba_extract_assets.py --common-formats

This audit reads the ROM and the existing asset directory, then checks that the
ROM tables and static loader references currently understood by the extractor
are represented in the generated asset indexes.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable, Sequence

import gba_battle_rom as _battle_rom
import gba_extract_assets as _extract
import gba_rom_integrity as _rom_integrity
import gba_assets as _assets


ROOT = Path(__file__).resolve().parent
DEFAULT_ASSET_DIR = ROOT / "gba_extracted_assets"


class _Audit:
    def __init__(self) -> None:
        self.problems: list[str] = []
        self.check_count = 0

    def equal(self, label: str, actual: Any, expected: Any) -> None:
        self.check_count += 1
        if actual != expected:
            self.problems.append(f"{label} mismatch: {actual!r} != {expected!r}")

    def true(self, label: str, condition: bool) -> None:
        self.check_count += 1
        if not condition:
            self.problems.append(label)


def _load_json(asset_dir: Path, relative_path: str) -> Any:
    path = asset_dir / relative_path
    if not path.is_file():
        raise FileNotFoundError(f"missing asset index: {relative_path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _hex_addr(value: Any) -> int:
    if isinstance(value, int):
        return int(value)
    text = str(value)
    if not text:
        raise ValueError("empty address")
    return int(text, 16) if text.lower().startswith("0x") else int(text)


def _hex_addr_text(value: int) -> str:
    return f"0x{int(value):08X}"


def _read_u32_table(rom: bytes, table_addr: int, pointer_count: int) -> tuple[int, ...]:
    raw = _extract._rom_slice(rom, int(table_addr), int(pointer_count) * 4)
    return tuple(_extract._read_u32(raw, i * 4) for i in range(int(pointer_count)))


def _audit_rom_source_asset(
    audit: _Audit,
    asset_dir: Path,
    entries_by_path: dict[str, Any],
    rom: bytes,
    relative_path: str,
    *,
    kind: str,
    source_offset: int,
    byte_count: int,
) -> None:
    entry = dict(entries_by_path.get(str(relative_path), {}) or {})
    metadata = dict(entry.get("metadata", {}) or {})
    source_addr = int(_rom_integrity.GBA_ROM_BASE) + int(source_offset)
    expected = (
        str(kind),
        f"0x{source_addr:08X}",
        f"0x{int(source_offset):06X}",
        int(byte_count),
    )
    actual = (
        str(entry.get("kind", "")),
        str(metadata.get("source_addr", "")),
        str(metadata.get("source_offset", "")),
        int(metadata.get("byte_count", -1)),
    )
    audit.equal(f"ROM source metadata {relative_path}", actual, expected)
    raw_path = asset_dir / str(relative_path)
    if raw_path.is_file():
        audit.equal(
            f"ROM source bytes {relative_path}",
            raw_path.read_bytes(),
            bytes(rom[int(source_offset):int(source_offset) + int(byte_count)]),
        )
    else:
        audit.true(f"missing ROM source asset {relative_path}", False)


def _audit_compressed_derived_asset(
    audit: _Audit,
    asset_dir: Path,
    entries_by_path: dict[str, Any],
    relative_path: str,
    *,
    kind: str,
    compressed_addr: int,
    compressed_size: int,
    compressed_path: str,
    decompressed_byte_count: int,
    extra_expected: Sequence[tuple[str, Any]] = (),
) -> None:
    entry = dict(entries_by_path.get(str(relative_path), {}) or {})
    metadata = dict(entry.get("metadata", {}) or {})
    expected = {
        "kind": str(kind),
        "compressed_source_addr": f"0x{int(compressed_addr):08X}",
        "compressed_source_offset": f"0x{int(compressed_addr) - int(_rom_integrity.GBA_ROM_BASE):06X}",
        "compressed_byte_count": int(compressed_size),
        "derived_from_compressed_path": str(compressed_path),
        "compression": "koei_gba_lz",
        "decompressed_byte_count": int(decompressed_byte_count),
    }
    for key, value in extra_expected:
        expected[str(key)] = value
    actual = {"kind": str(entry.get("kind", ""))}
    for key in expected:
        if key == "kind":
            continue
        actual[key] = metadata.get(key)
    audit.equal(f"compressed-derived metadata {relative_path}", actual, expected)
    audit.equal(
        f"compressed-derived file size {relative_path}",
        int(entry.get("size", -1)),
        int(decompressed_byte_count),
    )
    audit.true(
        f"compressed-derived source path missing {relative_path}: {compressed_path}",
        str(compressed_path) in entries_by_path and (asset_dir / str(compressed_path)).is_file(),
    )


def _merged_addr_ranges(starts_and_sizes: Iterable[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    ranges = sorted(
        (int(start), int(start) + int(size))
        for start, size in starts_and_sizes
        if int(size) > 0
    )
    merged: list[list[int]] = []
    for start, stop in ranges:
        if not merged or start > merged[-1][1]:
            merged.append([start, stop])
        else:
            merged[-1][1] = max(merged[-1][1], stop)
    return tuple((start, stop) for start, stop in merged)


def _first_referenced_data_range_start_at_or_after(addr: int) -> int:
    starts = sorted(
        int(start)
        for start, _stop, _role in _extract.GBA_REFERENCED_DATA_CANDIDATE_RANGES
        if int(start) >= int(addr)
    )
    if not starts:
        raise ValueError(f"no referenced data range starts at or after 0x{int(addr):08X}")
    return int(starts[0])


def _entry_addr_list(items: Iterable[dict[str, Any]], key: str) -> tuple[int, ...]:
    return tuple(_hex_addr(item.get(key, "")) for item in items)


def _entry_hex_set(items: Iterable[dict[str, Any]], key: str) -> frozenset[int]:
    return frozenset(_hex_addr(item.get(key, "")) for item in items)


def _source_string_key(item: dict[str, Any]) -> tuple[int, int, str]:
    return (
        _hex_addr(item.get("addr", "")),
        int(item.get("byte_len", -1)),
        str(item.get("encoding", "")),
    )


def _text_table_key(item: dict[str, Any]) -> tuple[int, int, int]:
    return (
        _hex_addr(item.get("source_addr", "")),
        int(item.get("pointer_count", -1)),
        int(item.get("unique_string_count", -1)),
    )


def _rom_pointer_table_key(item: dict[str, Any]) -> tuple[int, int, int]:
    return (
        _hex_addr(item.get("source_addr", "")),
        int(item.get("pointer_count", -1)),
        int(item.get("unique_target_count", -1)),
    )


def _rom_pointer_table_target_key(item: dict[str, Any]) -> tuple[int, int, int, int, int]:
    return (
        _hex_addr(item.get("table_source_addr", "")),
        _hex_addr(item.get("target_addr", item.get("source_addr", ""))),
        _hex_addr(item.get("end_addr", "")),
        int(item.get("byte_count", -1)),
        int(item.get("pointer_count", -1)),
    )


def _data_pointer_table_key(item: dict[str, Any]) -> tuple[int, int, int, int]:
    return (
        _hex_addr(item.get("source_addr", "")),
        _hex_addr(item.get("target_end_addr", "")),
        int(item.get("pointer_count", -1)),
        int(item.get("unique_target_count", -1)),
    )


def _direct_load_key(item: dict[str, Any]) -> tuple[str, int, int, int, int, int]:
    kind = str(item.get("kind", ""))
    if "unit_count" in item:
        unit_count = int(item["unit_count"])
    elif kind == "tile":
        unit_count = int(item.get("tile_count", -1))
    elif kind == "palette":
        unit_count = int(item.get("color_count", -1))
    else:
        unit_count = int(item.get("byte_count", -1))
    return (
        kind,
        _hex_addr(item.get("source_addr", "")),
        _hex_addr(item.get("call_addr", "")),
        _hex_addr(item.get("target_addr", "")),
        int(item.get("dst", -1)),
        unit_count,
    )


def _tilemap_copy_key(item: dict[str, Any]) -> tuple[int, int, int, int, tuple[tuple[int, int, int, int, int], ...]]:
    calls = tuple(sorted(
        (
            _hex_addr(call.get("call_addr", "")),
            int(call.get("bg_id", -1)),
            int(call.get("screen_x_tiles", -1)),
            int(call.get("screen_y_tiles", -1)),
            int(call.get("arg3", -1)),
        )
        for call in list(item.get("calls", []) or [])
        if isinstance(call, dict)
    ))
    return (
        _hex_addr(item.get("source_addr", "")),
        int(item.get("width_tiles", -1)),
        int(item.get("height_tiles", -1)),
        int(item.get("byte_count", -1)),
        calls,
    )


def _expected_referenced_4bpp_keys(rom: bytes) -> tuple[tuple[int, int, int, str], ...]:
    pointers = _read_u32_table(
        rom,
        _extract.GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR,
        _extract.GBA_REFERENCED_4BPP_POINTER_COUNT,
    )
    global_targets = _extract._referenced_4bpp_global_targets(rom)
    keys: list[tuple[int, int, int, str]] = []
    for resource_id, source_addr in enumerate(pointers):
        next_table_addr = pointers[resource_id + 1] if resource_id + 1 < len(pointers) else 0
        if 0 < int(next_table_addr) - int(source_addr) <= 0x4000:
            byte_count = int(next_table_addr) - int(source_addr)
            boundary_source = "next_pointer_in_table"
        else:
            next_resource_addr = _extract._next_referenced_4bpp_global_target(global_targets, int(source_addr))
            byte_count = int(next_resource_addr) - int(source_addr)
            boundary_source = "next_global_aligned_pointer"
        keys.append((int(resource_id), int(source_addr), int(byte_count), boundary_source))
    return tuple(keys)


def _actual_referenced_4bpp_keys(items: Sequence[dict[str, Any]]) -> tuple[tuple[int, int, int, str], ...]:
    return tuple(
        (
            int(item.get("resource_id", -1)),
            _hex_addr(item.get("resource_addr", "")),
            int(item.get("byte_count", -1)),
            str(item.get("boundary_source", "")),
        )
        for item in items
    )


def _expected_referenced_bgr555_scan(rom: bytes) -> tuple[tuple[int, int, int, int], ...]:
    target_sources: dict[int, list[int]] = {}
    for source_off in range(0, len(rom) - 3, 4):
        target_addr = _extract._read_u32(rom, source_off)
        if (
            _extract.GBA_REFERENCED_BGR555_PALETTE_ADDR_MIN
            <= target_addr
            < _extract.GBA_REFERENCED_BGR555_PALETTE_ADDR_MAX
            and target_addr % 4 == 0
        ):
            target_sources.setdefault(target_addr, []).append(int(_rom_integrity.GBA_ROM_BASE) + source_off)

    known_ranges = _extract._known_bgr555_palette_ranges(rom)
    direct_specs = {
        int(spec["palette_addr"]): dict(spec)
        for spec in _extract.GBA_REFERENCED_BGR555_DIRECT_PALETTE_SPECS
    }
    all_targets = sorted(set(target_sources) | set(direct_specs))
    keys: list[tuple[int, int, int, int]] = []
    for target_index, palette_addr in enumerate(all_targets):
        if _extract._addr_in_ranges(palette_addr, known_ranges):
            continue
        direct_spec = direct_specs.get(palette_addr)
        if direct_spec is None:
            next_addr = (
                all_targets[target_index + 1]
                if target_index + 1 < len(all_targets)
                else _extract.GBA_REFERENCED_BGR555_PALETTE_ADDR_MAX
            )
            for known_start, _known_stop in known_ranges:
                if int(known_start) > palette_addr:
                    next_addr = min(next_addr, int(known_start))
                    break
            byte_count = int(next_addr) - int(palette_addr)
            if byte_count < 0x20 or byte_count % 2:
                continue
            if _extract._read_u16(rom, _extract._rom_file_offset(palette_addr)) != _extract.GBA_REFERENCED_BGR555_PALETTE_TRANSPARENT_COLOR:
                continue
            color_count = byte_count // 2
        else:
            color_count = int(direct_spec["color_count"])
            byte_count = color_count * 2
        if not 1 <= color_count <= 256:
            continue
        keys.append((int(palette_addr), int(byte_count), int(color_count), len(target_sources.get(palette_addr, ()))))
    return tuple(keys)


def _actual_bgr555_scan(items: Sequence[dict[str, Any]]) -> tuple[tuple[int, int, int, int], ...]:
    return tuple(
        (
            _hex_addr(item.get("palette_addr", "")),
            int(item.get("byte_count", -1)),
            int(item.get("color_count", -1)),
            int(item.get("source_count", -1)),
        )
        for item in items
    )


def _expected_palette_container_chunks(spec: dict[str, Any]) -> tuple[tuple[int, int, int], ...]:
    palette_addr = int(spec["palette_addr"])
    chunk_color_count = int(spec["chunk_color_count"])
    chunk_count = int(spec["palette_color_count"]) // chunk_color_count
    return tuple(
        (
            palette_addr + chunk_id * chunk_color_count * 2,
            chunk_color_count * 2,
            chunk_color_count,
        )
        for chunk_id in range(chunk_count)
    )


def _actual_palette_container_chunks(items: Sequence[dict[str, Any]]) -> tuple[tuple[int, int, int], ...]:
    return tuple(
        (
            _hex_addr(item.get("palette_addr", "")),
            int(item.get("byte_count", -1)),
            int(item.get("color_count", -1)),
        )
        for item in items
    )


def _expected_audio_song_keys(rom: bytes) -> tuple[tuple[Any, ...], ...]:
    table_size = _extract.GBA_AUDIO_SONG_COUNT * _extract.GBA_AUDIO_SONG_TABLE_STRIDE
    table_raw = _extract._rom_slice(rom, _extract.GBA_AUDIO_SONG_TABLE_OFFSET, table_size)
    keys: list[tuple[Any, ...]] = []
    for song_id in range(_extract.GBA_AUDIO_SONG_COUNT):
        entry_off = song_id * _extract.GBA_AUDIO_SONG_TABLE_STRIDE
        header_ptr = _extract._read_u32(table_raw, entry_off)
        song_param = _extract._read_u32(table_raw, entry_off + 4)
        header_off = _extract._rom_file_offset(header_ptr)
        track_count = int(rom[header_off])
        block_count = int(rom[header_off + 1])
        priority = int(rom[header_off + 2])
        reverb = int(rom[header_off + 3])
        tone_ptr = _extract._read_u32(rom, header_off + 4)
        header_raw = _extract._rom_slice(rom, header_off, 8 + track_count * 4)
        tracks = tuple(_extract._read_u32(header_raw, 8 + track_id * 4) for track_id in range(track_count))
        keys.append((
            int(song_id),
            int(header_ptr),
            int(song_param),
            int(track_count),
            int(block_count),
            int(priority),
            int(reverb),
            int(tone_ptr),
            tracks,
        ))
    return tuple(keys)


def _actual_audio_song_keys(items: Sequence[dict[str, Any]]) -> tuple[tuple[Any, ...], ...]:
    keys: list[tuple[Any, ...]] = []
    for item in items:
        tracks = tuple(_hex_addr(track.get("track_addr", "")) for track in list(item.get("tracks", []) or []))
        keys.append((
            int(item.get("song_id", -1)),
            _hex_addr(item.get("header_addr", "")),
            _hex_addr(item.get("song_table_param", "")),
            int(item.get("track_count", -1)),
            int(item.get("block_count", -1)),
            int(item.get("priority", -1)),
            int(item.get("reverb", -1)),
            _hex_addr(item.get("tone_bank_addr", "")),
            tracks,
        ))
    return tuple(keys)


def _expected_audio_tone_and_sample_keys(rom: bytes) -> tuple[tuple[tuple[int, int, int], ...], tuple[tuple[int, int], ...]]:
    song_keys = _expected_audio_song_keys(rom)
    tone_ptrs = sorted(set(int(item[7]) for item in song_keys))
    tone_offsets = [(tone_ptr, _extract._rom_file_offset(tone_ptr)) for tone_ptr in tone_ptrs]
    tone_keys: list[tuple[int, int, int]] = []
    sample_refs: dict[int, int] = {}
    for tone_bank_id, (tone_ptr, tone_off) in enumerate(tone_offsets):
        next_off = tone_offsets[tone_bank_id + 1][1] if tone_bank_id + 1 < len(tone_offsets) else _extract.GBA_AUDIO_SONG_TABLE_OFFSET
        voice_count = (int(next_off) - int(tone_off)) // _extract.GBA_AUDIO_TONE_ENTRY_SIZE
        tone_keys.append((int(tone_bank_id), int(tone_ptr), int(voice_count)))
        tone_raw = _extract._rom_slice(rom, tone_off, next_off - tone_off)
        for voice_id in range(voice_count):
            rec = tone_raw[voice_id * _extract.GBA_AUDIO_TONE_ENTRY_SIZE:(voice_id + 1) * _extract.GBA_AUDIO_TONE_ENTRY_SIZE]
            decoded = _extract._decode_gba_m4a_tone_entry(rec, tone_bank_id=tone_bank_id, voice_id=voice_id)
            wave_addr = _extract._read_u32(rec, 4)
            if (
                int(decoded["voice_type"]) == 0
                and int(_rom_integrity.GBA_ROM_BASE) <= wave_addr < int(_rom_integrity.GBA_ROM_BASE) + len(rom)
            ):
                sample_refs[wave_addr] = sample_refs.get(wave_addr, 0) + 1
    sample_keys = tuple(sorted((int(addr), int(count)) for addr, count in sample_refs.items()))
    return tuple(tone_keys), sample_keys


def _actual_audio_tone_keys(items: Sequence[dict[str, Any]]) -> tuple[tuple[int, int, int], ...]:
    return tuple(
        (
            int(item.get("tone_bank_id", -1)),
            _hex_addr(item.get("tone_bank_addr", "")),
            int(item.get("voice_count", -1)),
        )
        for item in items
    )


def _actual_audio_sample_keys(items: Sequence[dict[str, Any]]) -> tuple[tuple[int, int], ...]:
    return tuple(sorted(
        (
            _hex_addr(item.get("sample_addr", "")),
            int(item.get("reference_count", -1)),
        )
        for item in items
    ))


def _expected_battle_map_keys() -> tuple[tuple[str, int, int, int, int, int], ...]:
    keys: list[tuple[str, int, int, int, int, int]] = []
    for mode_flag, class_count in (
        (0, _battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT),
        (1, _battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT),
    ):
        family = _battle_rom.gba_battle_family_name(mode_flag)
        for map_class in range(int(class_count)):
            raw_idx, packed_idx = _battle_rom.gba_battle_terrain_resource_indices(
                map_class=map_class,
                mode_flag=mode_flag,
            )
            visual_idx = _battle_rom.gba_battle_visual_resource_index(
                map_class=map_class,
                mode_flag=mode_flag,
            )
            keys.append((str(family), int(map_class), int(mode_flag), int(raw_idx), int(packed_idx), int(visual_idx)))
    return tuple(keys)


def _actual_battle_map_keys(items: Sequence[dict[str, Any]]) -> tuple[tuple[str, int, int, int, int, int], ...]:
    return tuple(
        (
            str(item.get("family", "")),
            int(item.get("map_class", -1)),
            int(item.get("mode_flag", -1)),
            int(item.get("raw_resource_index", -1)),
            int(item.get("packed_resource_index", -1)),
            int(item.get("visual_resource_index", -1)),
        )
        for item in items
    )


def audit_asset_source_coverage(asset_dir: Path = DEFAULT_ASSET_DIR, *, rom_path: str | Path | None = None) -> tuple[list[str], dict[str, int | str]]:
    audit = _Audit()
    asset_dir = Path(asset_dir)
    manifest = _load_json(asset_dir, "manifest.json")
    entries_by_path = {
        str(entry.get("path", "")): entry
        for entry in list(manifest.get("entries", []) or [])
        if isinstance(entry, dict)
    }
    rom = _rom_integrity.load_gba_rom_bytes(rom_path)
    if rom is None:
        raise FileNotFoundError("GBA ROM image not available")
    rom = bytes(rom)
    identity = _rom_integrity.identify_gba_rom(rom)

    manifest_identity = dict(manifest.get("rom_identity", {}) or {})
    audit.equal("ROM title", manifest_identity.get("title", ""), identity.title)
    audit.equal("ROM game code", manifest_identity.get("game_code", ""), identity.game_code)
    audit.equal("ROM size", int(manifest_identity.get("size", -1)), len(rom))
    audit.equal("manifest common formats", bool(manifest.get("common_format_exports", False)), True)

    direct_rom_sources: list[tuple[str, str, int, int]] = [
        (
            _assets.PROFILE_ROM_BANK_PATH,
            "profile_rom_bank",
            int(_extract._profile.GBA_PROFILE_ROM_BANK_BASE) - int(_rom_integrity.GBA_ROM_BASE),
            int(_extract._profile.GBA_PROFILE_ROM_COUNT) * int(_extract._profile.GBA_PROFILE_STRIDE),
        ),
        (
            _assets.STATIC_CITY_TABLE_PATH,
            "static_city_table",
            int(_extract._runtime_codec.GBA_STATIC_CITY_TABLE_BASE) - int(_rom_integrity.GBA_ROM_BASE),
            int(_extract._runtime_codec.GBA_STATIC_CITY_COUNT) * int(_extract._runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE),
        ),
        (
            _assets.SCENARIO_HEADER_TABLE_PATH,
            "scenario_header_table",
            int(_assets.GBA_SCENARIO_HEADER_TABLE_OFFSET),
            int(_assets.GBA_SCENARIO_HEADER_COUNT) * int(_assets.GBA_SCENARIO_HEADER_SIZE),
        ),
        (
            _assets.BATTLE_TERRAIN_COST_TABLE_PATH,
            "battle_terrain_cost_table",
            int(_extract._battle_rom.GBA_BATTLE_TERRAIN_COST_TABLE_ADDR) - int(_rom_integrity.GBA_ROM_BASE),
            16 * 2,
        ),
        (
            _assets.BATTLE_FIXED_DEPLOYMENT_TEMPLATE_PATH,
            "battle_fixed_deployment_template",
            int(_extract._battle_rom.GBA_BATTLE_DEPLOYMENT_TEMPLATE_ADDR) - int(_rom_integrity.GBA_ROM_BASE),
            int(_extract._battle_rom.GBA_BATTLE_GRID_CELL_COUNT),
        ),
        (
            _assets.BATTLE_NON_NAVAL_MIRROR_TEMPLATE_PATH,
            "battle_non_naval_mirror_template",
            int(_extract._battle_rom.GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE_ADDR) - int(_rom_integrity.GBA_ROM_BASE),
            6 * 2,
        ),
        (
            _assets.SEARCH_AREA_CITY_TABLE_PATH,
            "search_area_city_table",
            int(_extract._assignment_reports.GBA_SEARCH_AREA_CITY_TABLE_ADDR) - int(_rom_integrity.GBA_ROM_BASE),
            int(_extract._assignment_reports.GBA_SEARCH_AREA_COUNT) * int(_extract._assignment_reports.GBA_SEARCH_AREA_ROW_STRIDE),
        ),
    ]
    for scenario_id in range(int(_extract._runtime.GBA_SCENARIO_COUNT)):
        direct_rom_sources.extend((
            (
                _assets.SCENARIO_CITY_INIT_TEMPLATE.format(scenario_id=scenario_id),
                "scenario_city_init_table",
                int(_extract._runtime.GBA_SCENARIO_CITY_INIT_TABLE_OFFSET)
                + scenario_id * int(_extract._runtime.GBA_CITY_RUNTIME_COUNT) * int(_extract._runtime.GBA_CITY_RUNTIME_STRIDE),
                int(_extract._runtime.GBA_CITY_RUNTIME_COUNT) * int(_extract._runtime.GBA_CITY_RUNTIME_STRIDE),
            ),
            (
                _assets.SCENARIO_FORCE_INIT_TEMPLATE.format(scenario_id=scenario_id),
                "scenario_force_init_table",
                int(_extract._force_runtime.gba_scenario_force_init_table_offset(scenario_id, rom=rom)),
                int(_extract._force_runtime.GBA_FORCE_RUNTIME_COUNT) * int(_extract._force_runtime.GBA_FORCE_RUNTIME_STRIDE),
            ),
            (
                _assets.SCENARIO_OFFICER_RUNTIME_A_TEMPLATE.format(scenario_id=scenario_id),
                "scenario_officer_runtime_a_table",
                int(_extract._officer_runtime.GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET)
                + scenario_id * int(_extract._officer_runtime.GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE),
                int(_extract._officer_runtime.GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE),
            ),
        ))
    for relative_path, kind, source_offset, byte_count in direct_rom_sources:
        _audit_rom_source_asset(
            audit,
            asset_dir,
            entries_by_path,
            rom,
            relative_path,
            kind=kind,
            source_offset=source_offset,
            byte_count=byte_count,
        )

    expected_strings = tuple(sorted(_source_string_key(item) for item in _extract._collect_referenced_cp932_strings(rom)))
    actual_strings = tuple(sorted(_source_string_key(item) for item in _load_json(asset_dir, "text/referenced_strings.json")))
    audit.equal("referenced CP932/ASCII strings", actual_strings, expected_strings)

    expected_string_tables = tuple(sorted(_text_table_key(item) for item in _extract._collect_referenced_text_pointer_tables(rom, _extract._collect_referenced_cp932_strings(rom))))
    actual_string_tables = tuple(sorted(_text_table_key(item) for item in _load_json(asset_dir, "text/referenced_string_tables.json")))
    audit.equal("referenced string pointer tables", actual_string_tables, expected_string_tables)

    expected_rom_tables = tuple(sorted(_rom_pointer_table_key(item) for item in _extract._collect_referenced_rom_pointer_tables(rom)))
    actual_rom_tables = tuple(sorted(_rom_pointer_table_key(item) for item in _load_json(asset_dir, "data/referenced_pointer_tables.json")))
    audit.equal("referenced ROM pointer tables", actual_rom_tables, expected_rom_tables)

    referenced_rom_tables = _extract._collect_referenced_rom_pointer_tables(rom)
    expected_rom_table_targets = tuple(
        sorted(
            _rom_pointer_table_target_key(item)
            for item in _extract._collect_referenced_rom_pointer_table_target_blocks(rom, referenced_rom_tables)
        )
    )
    actual_rom_table_targets = tuple(
        sorted(
            _rom_pointer_table_target_key(item)
            for item in _load_json(asset_dir, "data/referenced_pointer_table_targets.json")
        )
    )
    audit.equal("referenced ROM pointer table targets", actual_rom_table_targets, expected_rom_table_targets)

    expected_data_pointer_tables = tuple(
        sorted(_data_pointer_table_key(item) for item in _extract._collect_referenced_data_pointer_tables(rom))
    )
    actual_data_pointer_tables = tuple(
        sorted(_data_pointer_table_key(item) for item in _load_json(asset_dir, "data/referenced_data_pointer_tables.json"))
    )
    audit.equal("referenced data pointer tables", actual_data_pointer_tables, expected_data_pointer_tables)

    referenced_data_pointer_tables = _extract._collect_referenced_data_pointer_tables(rom)
    expected_data_pointer_targets = tuple(
        sorted(
            _rom_pointer_table_target_key(item)
            for item in _extract._collect_referenced_data_pointer_table_target_blocks(rom, referenced_data_pointer_tables)
        )
    )
    actual_data_pointer_targets = tuple(
        sorted(
            _rom_pointer_table_target_key(item)
            for item in _load_json(asset_dir, "data/referenced_data_pointer_table_targets.json")
        )
    )
    audit.equal("referenced data pointer table targets", actual_data_pointer_targets, expected_data_pointer_targets)

    glyph_index = _load_json(asset_dir, "font/main_text_glyphs/resources.json")
    audit.equal("main text glyph count", int(glyph_index.get("glyph_count", -1)), _extract.GBA_MAIN_TEXT_GLYPH_COUNT)
    audit.equal("main text glyph table addr", _hex_addr(glyph_index.get("glyph_table_addr", "")), _extract.GBA_MAIN_TEXT_GLYPH_TABLE_ADDR)
    audit.equal("main text glyph code table addr", _hex_addr(glyph_index.get("code_table_addr", "")), _extract.GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR)
    glyphs = list(glyph_index.get("glyphs", []) or [])
    audit.equal(
        "main text glyph source addresses",
        tuple(_hex_addr(item.get("source_addr", "")) for item in glyphs),
        tuple(_extract.GBA_MAIN_TEXT_GLYPH_TABLE_ADDR + i * _extract.GBA_MAIN_TEXT_GLYPH_RECORD_SIZE for i in range(_extract.GBA_MAIN_TEXT_GLYPH_COUNT)),
    )

    numeric_index = _load_json(asset_dir, "font/battle_numeric_glyphs/resources.json")
    numeric_glyphs = list(numeric_index.get("glyphs", []) or [])
    audit.equal("battle numeric glyph record count", int(numeric_index.get("record_count", -1)), _extract.GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT)
    audit.equal("battle numeric glyph table addr", _hex_addr(numeric_index.get("record_table_addr", "")), _extract.GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR)
    audit.equal(
        "battle numeric glyph source addresses",
        tuple(_hex_addr(item.get("source_addr", "")) for item in numeric_glyphs),
        tuple(_extract.GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR + i * _extract.GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE for i in range(_extract.GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT)),
    )

    expected_song_keys = _expected_audio_song_keys(rom)
    actual_song_keys = _actual_audio_song_keys(_load_json(asset_dir, "audio/song_table.json"))
    audit.equal("audio song headers and tracks", actual_song_keys, expected_song_keys)
    expected_tone_keys, expected_sample_keys = _expected_audio_tone_and_sample_keys(rom)
    audit.equal("audio tone banks", _actual_audio_tone_keys(_load_json(asset_dir, "audio/tone_banks.json")), expected_tone_keys)
    audit.equal("audio DirectSound sample refs", _actual_audio_sample_keys(_load_json(asset_dir, "audio/samples.json")), expected_sample_keys)

    expected_direct = tuple(sorted(_direct_load_key(item) for item in _extract._scan_native_direct_loads(rom)))
    native_direct_index = _load_json(asset_dir, "graphics/native_direct_loads/resources.json")
    actual_direct = tuple(sorted(_direct_load_key(item) for item in list(native_direct_index.get("resources", []) or [])))
    audit.equal("native direct loads", actual_direct, expected_direct)

    expected_tilemap_copies = tuple(sorted(_tilemap_copy_key(item) for item in _extract._scan_native_tilemap_copies(rom)))
    native_tilemap_copy_index = _load_json(asset_dir, "graphics/native_tilemap_copies/resources.json")
    actual_tilemap_copies = tuple(sorted(_tilemap_copy_key(item) for item in list(native_tilemap_copy_index.get("resources", []) or [])))
    audit.equal("native tilemap-copy sources", actual_tilemap_copies, expected_tilemap_copies)
    actual_tilemap_copy_tile_sources = tuple(sorted(set(
        (
            _hex_addr(rendered.get("tile_source_addr", "")),
            int(rendered.get("tile_count", -1)),
            int(rendered.get("bits_per_pixel", -1)),
            str(rendered.get("tile_source_raw_path", "")),
        )
        for item in list(native_tilemap_copy_index.get("resources", []) or [])
        if isinstance(item, dict)
        for rendered in list(item.get("rendered_paths", []) or [])
        if isinstance(rendered, dict) and rendered.get("tile_source_raw_path")
    )))
    expected_tilemap_copy_tile_sources = tuple(sorted(set(
        (
            int(spec["tile_addr"]),
            int(spec["tile_count"]),
            int(spec["bits_per_pixel"]),
            f"graphics/native_tilemap_copies/tile_sources/src_{int(spec['tile_addr']):08X}_count_{int(spec['tile_count']):03d}_{int(spec['bits_per_pixel'])}bpp"
            + (".8bpp.bin" if int(spec["bits_per_pixel"]) == 8 else ".4bpp.bin"),
        )
        for spec in _extract.GBA_NATIVE_TILEMAP_COPY_RENDER_SPECS
    )))
    audit.equal("native tilemap-copy tile sources", actual_tilemap_copy_tile_sources, expected_tilemap_copy_tile_sources)
    for tile_addr, tile_count, bits_per_pixel, raw_path in expected_tilemap_copy_tile_sources:
        tile_unit = _extract.GBA_8BPP_TILE_BYTES if bits_per_pixel == 8 else _battle_rom.GBA_4BPP_TILE_BYTES
        audit.equal(
            f"native tilemap-copy tile source bytes {tile_addr:08X}",
            (asset_dir / raw_path).read_bytes(),
            _extract._rom_slice(rom, tile_addr, tile_count * int(tile_unit)),
        )

    native_master = _load_json(asset_dir, "graphics/native_display/resources.json")
    expected_native_master = tuple(
        (
            str(spec["name"]),
            int(spec["table_addr"]),
            int(spec["pointer_count"]),
            int(spec["bits_per_pixel"]),
        )
        for spec in _extract.GBA_NATIVE_POINTER_TABLE_SPECS
    )
    actual_native_master = tuple(
        (
            str(item.get("table_name", "")),
            _hex_addr(item.get("table_addr", "")),
            int(item.get("pointer_count", -1)),
            int(item.get("bits_per_pixel", -1)),
        )
        for item in native_master
    )
    audit.equal("native pointer-table master index", actual_native_master, expected_native_master)
    for spec in _extract.GBA_NATIVE_POINTER_TABLE_SPECS:
        name = str(spec["name"])
        pointer_count = int(spec["pointer_count"])
        pointers = _read_u32_table(rom, int(spec["table_addr"]), pointer_count)
        table_index = _load_json(asset_dir, f"graphics/native_display/{name}/resources.json")
        resources = list(table_index.get("resources", []) or [])
        audit.equal(f"{name} pointer count", int(table_index.get("pointer_count", -1)), pointer_count)
        audit.equal(f"{name} resource addresses", _entry_addr_list(resources, "resource_addr"), pointers)
        expected_sizes = _extract._native_pointer_entry_sizes(pointers, table_addr=int(spec["table_addr"]))
        actual_sizes = {
            _hex_addr(item.get("resource_addr", "")): int(item.get("size_to_next_pointer", 0))
            for item in resources
            if "size_to_next_pointer" in item
        }
        audit.equal(f"{name} resource boundaries", actual_sizes, expected_sizes)

    embedded_pointers = _read_u32_table(
        rom,
        _extract.GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR,
        _extract.GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT,
    )
    embedded_index = _load_json(asset_dir, "graphics/native_display/embedded_4bpp_08281608/resources.json")
    audit.equal("native embedded 4bpp resource addresses", _entry_addr_list(list(embedded_index.get("resources", []) or []), "resource_addr"), embedded_pointers)

    face_codes = tuple(_extract._read_u16(_extract._rom_slice(rom, _extract.GBA_FACE_CODE_TABLE_ADDR, _extract.GBA_FACE_RESOURCE_COUNT * 2), i * 2) for i in range(_extract.GBA_FACE_RESOURCE_COUNT))
    face_pointers = _read_u32_table(rom, _extract.GBA_FACE_RESOURCE_POINTER_TABLE_ADDR, _extract.GBA_FACE_RESOURCE_COUNT)
    face_index = _load_json(asset_dir, "graphics/face_portraits/resources.json")
    face_resources = list(face_index.get("resources", []) or [])
    audit.equal("face resource count", int(face_index.get("resource_count", -1)), _extract.GBA_FACE_RESOURCE_COUNT)
    audit.equal("face resource addresses", _entry_addr_list(face_resources, "resource_addr"), face_pointers)
    audit.equal("face code table", tuple(int(item.get("face_code", -1)) for item in face_resources), face_codes)

    city_pointers = _read_u32_table(rom, _extract.GBA_CITY_INFO_ASSET_TABLE_ADDR, _extract.GBA_CITY_INFO_ASSET_POINTER_COUNT)
    city_table_path = "graphics/city_info/pointer_table.bin"
    city_table_entry = dict(entries_by_path.get(city_table_path, {}) or {})
    city_table_metadata = dict(city_table_entry.get("metadata", {}) or {})
    audit.equal(
        "city-info pointer table metadata",
        (
            str(city_table_entry.get("kind", "")),
            _hex_addr(city_table_metadata.get("table_addr", "")),
            int(city_table_metadata.get("pointer_count", -1)),
            int(city_table_metadata.get("stride", -1)),
        ),
        (
            "city_info_pointer_table",
            _extract.GBA_CITY_INFO_ASSET_TABLE_ADDR,
            _extract.GBA_CITY_INFO_ASSET_POINTER_COUNT,
            4,
        ),
    )
    audit.equal(
        "city-info pointer table bytes",
        (asset_dir / city_table_path).read_bytes(),
        _extract._rom_slice(rom, _extract.GBA_CITY_INFO_ASSET_TABLE_ADDR, _extract.GBA_CITY_INFO_ASSET_POINTER_COUNT * 4),
    )
    city_index = _load_json(asset_dir, "graphics/city_info/resources.json")
    city_resources = list(city_index.get("resources", []) or [])
    audit.equal("city-info resource addresses", _entry_addr_list(city_resources, "resource_addr"), city_pointers)
    city_page_layouts = tuple(
        (
            int(item.get("resource_id", -1)),
            int(item.get("tile_columns", -1)),
            int(item.get("tile_rows", -1)),
            int(item.get("width", -1)),
            int(item.get("height", -1)),
            str(item.get("layout_role", "")),
            str(item.get("display_layout_role", "")),
            int(item.get("display_page_count", -1)),
        )
        for item in city_resources
        if int(item.get("resource_id", -1)) in _extract.GBA_CITY_INFO_PAGE_RESOURCE_IDS
    )
    audit.equal(
        "city-info page display layouts",
        city_page_layouts,
        tuple(
            (
                resource_id,
                _extract.GBA_CITY_INFO_PAGE_TILE_COLUMNS,
                _extract.GBA_CITY_INFO_PAGE_TILE_ROWS,
                _extract.GBA_CITY_INFO_PAGE_TILE_COLUMNS * 8,
                _extract.GBA_CITY_INFO_PAGE_TILE_ROWS * 8,
                "city_info_page_16x1_2x4_metatile_pages",
                "game_internal_16x1_city_info_page_strip",
                _extract.GBA_CITY_INFO_PAGE_DISPLAY_COUNT,
            )
            for resource_id in sorted(_extract.GBA_CITY_INFO_PAGE_RESOURCE_IDS)
        ),
    )
    audit.equal(
        "city-info palette addresses",
        tuple(_hex_addr(item.get("palette_addr", "")) for item in list(city_index.get("palettes", []) or [])),
        tuple(_extract.GBA_CITY_INFO_PALETTE_TABLE_ADDR + i * 0x20 for i in range(_extract.GBA_CITY_INFO_PALETTE_COUNT)),
    )

    referenced_data_index = _load_json(asset_dir, "data/referenced_data_candidates.json")
    referenced_data_ranges = list(referenced_data_index or []) if isinstance(referenced_data_index, list) else []
    audit.equal(
        "referenced data candidate ranges",
        tuple(
            (
                _hex_addr(item.get("source_addr", "")),
                _hex_addr(item.get("end_addr", "")),
                int(item.get("byte_count", -1)),
                str(item.get("data_role", "")),
            )
            for item in referenced_data_ranges
            if isinstance(item, dict)
        ),
        tuple(
            (
                int(start),
                int(stop),
                int(stop) - int(start),
                str(role),
            )
            for start, stop, role in _extract.GBA_REFERENCED_DATA_CANDIDATE_RANGES
        ),
    )

    ref_4bpp_index = _load_json(asset_dir, "graphics/referenced_4bpp_pointer_table_08246c08/resources.json")
    audit.equal("referenced 4bpp pointer count", int(ref_4bpp_index.get("pointer_count", -1)), _extract.GBA_REFERENCED_4BPP_POINTER_COUNT)
    audit.equal("referenced 4bpp resources", _actual_referenced_4bpp_keys(list(ref_4bpp_index.get("resources", []) or [])), _expected_referenced_4bpp_keys(rom))

    ref_battle_pointers = _read_u32_table(
        rom,
        _extract.GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR,
        _extract.GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT,
    )
    ref_battle_index = _load_json(asset_dir, "graphics/referenced_battle_4bpp_table_0827dd28/resources.json")
    audit.equal("referenced battle 4bpp pointer count", int(ref_battle_index.get("pointer_count", -1)), _extract.GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT)
    audit.equal("referenced battle 4bpp resource addresses", _entry_addr_list(list(ref_battle_index.get("resources", []) or []), "resource_addr"), ref_battle_pointers)

    bgr555_scan_index = _load_json(asset_dir, "graphics/referenced_bgr555_palettes/resources.json")
    audit.equal("referenced BGR555 scanned palettes", _actual_bgr555_scan(list(bgr555_scan_index.get("resources", []) or [])), _expected_referenced_bgr555_scan(rom))

    for spec in _extract.GBA_REFERENCED_BGR555_PALETTE_CONTAINER_SPECS:
        name = str(spec["name"])
        container_addr = int(spec["container_addr"])
        pointer_count = int(spec["pointer_count"])
        index = _load_json(asset_dir, f"graphics/referenced_bgr555_palette_containers/{name}/resources.json")
        resources = list(index.get("resources", []) or [])
        pointer_table_path = str(index.get("pointer_table_path", ""))
        audit.equal(
            f"{name} pointer table bytes",
            (asset_dir / pointer_table_path).read_bytes(),
            _extract._rom_slice(rom, container_addr, pointer_count * 4),
        )
        audit.equal(
            f"{name} pointers",
            tuple(_hex_addr(item) for item in list(index.get("pointers", []) or [])),
            _read_u32_table(rom, container_addr, pointer_count),
        )
        audit.equal(
            f"{name} BGR555 chunks",
            _actual_palette_container_chunks(resources),
            _expected_palette_container_chunks(dict(spec)),
        )
        for item in resources:
            palette_addr = _hex_addr(item.get("palette_addr", ""))
            byte_count = int(item.get("byte_count", -1))
            bgr555_path = str(item.get("bgr555_path", ""))
            audit.equal(
                f"{name} BGR555 bytes {palette_addr:08X}",
                (asset_dir / bgr555_path).read_bytes(),
                _extract._rom_slice(rom, palette_addr, byte_count),
            )

    for spec in _extract.GBA_REFERENCED_BGR555_POINTER_TABLE_SPECS:
        name = str(spec["name"])
        pointers = _read_u32_table(rom, int(spec["table_addr"]), int(spec["pointer_count"]))
        index = _load_json(asset_dir, f"graphics/referenced_bgr555_pointer_tables/{name}/resources.json")
        resources = list(index.get("resources", []) or [])
        audit.equal(f"{name} BGR555 pointer table addresses", tuple(_hex_addr(item.get("palette_addr", "")) for item in resources), pointers)
        audit.equal(f"{name} BGR555 color counts", tuple(int(item.get("color_count", -1)) for item in resources), tuple(int(spec["color_count"]) for _ in pointers))

    for spec in _extract.GBA_REFERENCED_BGR555_VARIABLE_POINTER_TABLE_SPECS:
        name = str(spec["name"])
        pointers = _read_u32_table(rom, int(spec["table_addr"]), int(spec["pointer_count"]))
        target_sizes = _extract._referenced_variable_palette_target_sizes(pointers, target_end_addr=int(spec["target_end_addr"]))
        index = _load_json(asset_dir, f"graphics/referenced_bgr555_variable_pointer_tables/{name}/resources.json")
        resources = list(index.get("resources", []) or [])
        audit.equal(f"{name} variable BGR555 addresses", tuple(_hex_addr(item.get("palette_addr", "")) for item in resources), pointers)
        audit.equal(f"{name} variable BGR555 byte counts", tuple(int(item.get("byte_count", -1)) for item in resources), tuple(int(target_sizes[int(pointer)]) for pointer in pointers))

    battle_resources = _load_json(asset_dir, "graphics/battle_resources.json")
    expected_battle_resource_offsets = tuple(_battle_rom.gba_battle_resource_offset(i, rom) for i in range(_extract._battle_resource_count()))
    actual_battle_resource_offsets = tuple(int(str(item.get("resource_offset", "0")), 16) for item in battle_resources)
    audit.equal("battle resource offsets", actual_battle_resource_offsets, expected_battle_resource_offsets)
    audit.equal(
        "battle compressed resource addresses",
        tuple(_hex_addr(item.get("compressed_addr", "")) for item in battle_resources),
        tuple(int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) + int(offset) for offset in expected_battle_resource_offsets),
    )
    audit.equal(
        "battle compressed resource sizes",
        tuple(int(item.get("compressed_size", -1)) for item in battle_resources),
        tuple(_battle_rom.battle_resource_compressed_stream_size_by_offset(offset, rom) for offset in expected_battle_resource_offsets),
    )
    battle_offset_entry = dict(entries_by_path.get(_assets.BATTLE_RESOURCE_OFFSETS_PATH, {}) or {})
    battle_offset_metadata = dict(battle_offset_entry.get("metadata", {}) or {})
    audit.equal(
        "battle resource offset table metadata",
        (
            str(battle_offset_entry.get("kind", "")),
            _hex_addr(battle_offset_metadata.get("table_addr", "")),
            int(battle_offset_metadata.get("record_count", -1)),
            int(battle_offset_metadata.get("stride", -1)),
        ),
        (
            "battle_resource_offset_table",
            int(_battle_rom.GBA_BATTLE_RESOURCE_TABLE_ADDR),
            _extract._battle_resource_count(),
            4,
        ),
    )
    audit.equal(
        "battle resource decompressed sizes",
        tuple(int(item.get("size", -1)) for item in battle_resources),
        tuple(len(_battle_rom.decompress_battle_resource_exact(i, rom, is_offset=False)) for i in range(_extract._battle_resource_count())),
    )
    for idx, item in enumerate(battle_resources):
        offset = int(expected_battle_resource_offsets[idx])
        compressed_addr = int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) + offset
        compressed_size = _battle_rom.battle_resource_compressed_stream_size_by_offset(offset, rom)
        compressed_path = str(item.get("compressed_path", ""))
        _audit_compressed_derived_asset(
            audit,
            asset_dir,
            entries_by_path,
            _assets.BATTLE_RESOURCE_TEMPLATE.format(resource_index=idx),
            kind="battle_resource_decompressed",
            compressed_addr=compressed_addr,
            compressed_size=compressed_size,
            compressed_path=compressed_path,
            decompressed_byte_count=len(_battle_rom.decompress_battle_resource_exact(idx, rom, is_offset=False)),
            extra_expected=(("resource_index", idx), ("resource_offset", f"0x{offset:X}")),
        )
    atlas_offset = int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET)
    atlas_indices = [idx for idx, offset in enumerate(expected_battle_resource_offsets) if int(offset) == atlas_offset]
    audit.equal("battle command label atlas resource index count", len(atlas_indices), 1)
    if len(atlas_indices) == 1:
        atlas_index = int(atlas_indices[0])
        atlas_compressed_addr = int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) + atlas_offset
        _audit_compressed_derived_asset(
            audit,
            asset_dir,
            entries_by_path,
            _assets.BATTLE_COMMAND_LABEL_ATLAS_PATH,
            kind="battle_command_label_atlas_4bpp",
            compressed_addr=atlas_compressed_addr,
            compressed_size=_battle_rom.battle_resource_compressed_stream_size_by_offset(atlas_offset, rom),
            compressed_path=f"graphics/battle_resources/compressed/resource_{atlas_index:02X}_src_{atlas_compressed_addr:08X}.lz.bin",
            decompressed_byte_count=len(_battle_rom.read_gba_battle_command_label_atlas(rom)),
            extra_expected=(
                ("resource_index", atlas_index),
                ("resource_offset", f"0x{atlas_offset:X}"),
            ),
        )
    expected_battle_blob_end = _first_referenced_data_range_start_at_or_after(
        int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR)
    )
    actual_battle_compressed_ranges = _merged_addr_ranges(
        (
            _hex_addr(item.get("compressed_addr", "")),
            int(item.get("compressed_size", -1)),
        )
        for item in battle_resources
    )
    audit.equal(
        "battle compressed blob covered ranges",
        actual_battle_compressed_ranges,
        ((int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR), int(expected_battle_blob_end)),),
    )

    expected_battle_maps = _expected_battle_map_keys()
    actual_battle_maps = _actual_battle_map_keys(_load_json(asset_dir, "data/battle_maps.json"))
    audit.equal("battle map terrain/visual source indices", actual_battle_maps, expected_battle_maps)
    background_items = list(_load_json(asset_dir, "graphics/battle_backgrounds.json") or [])
    actual_background_maps = _actual_battle_map_keys(background_items)
    audit.equal("battle background source indices", actual_background_maps, expected_battle_maps)
    for item in background_items:
        family = str(item.get("family", ""))
        map_class = int(item.get("map_class", -1))
        mode_flag = int(item.get("mode_flag", -1))
        raw_idx = int(item.get("raw_resource_index", -1))
        packed_idx = int(item.get("packed_resource_index", -1))
        visual_idx = int(item.get("visual_resource_index", -1))
        visual_offset = _battle_rom.gba_battle_terrain_resource_offset(visual_idx, rom)
        visual_compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(visual_offset)
        _audit_compressed_derived_asset(
            audit,
            asset_dir,
            entries_by_path,
            str(item.get("background_bin_path", "")),
            kind="battle_background_decompressed",
            compressed_addr=visual_compressed_addr,
            compressed_size=_battle_rom.battle_terrain_resource_compressed_stream_size(visual_idx, rom),
            compressed_path=f"graphics/battle_terrain_resources/compressed/resource_{visual_idx:03X}_src_{visual_compressed_addr:08X}.lz.bin",
            decompressed_byte_count=int(item.get("visual_payload_size", -1)),
            extra_expected=(
                ("map_family", family),
                ("map_class", map_class),
                ("mode_flag", mode_flag),
                ("visual_resource_index", visual_idx),
                ("visual_resource_offset", f"0x{int(visual_offset):X}"),
            ),
        )
        raw_offset = _battle_rom.gba_battle_terrain_resource_offset(raw_idx, rom)
        packed_offset = _battle_rom.gba_battle_terrain_resource_offset(packed_idx, rom)
        raw_compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(raw_offset)
        packed_compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(packed_offset)
        for layer_name in ("raw", "low", "high"):
            layer_path = str(dict(item.get("terrain_layer_paths", {}) or {}).get(f"{layer_name}_bin_path", ""))
            entry = dict(entries_by_path.get(layer_path, {}) or {})
            metadata = dict(entry.get("metadata", {}) or {})
            expected_layer = {
                "kind": f"battle_terrain_{layer_name}_layer",
                "map_family": family,
                "map_class": map_class,
                "mode_flag": mode_flag,
                "raw_resource_index": raw_idx,
                "packed_resource_index": packed_idx,
                "raw_resource_offset": f"0x{int(raw_offset):X}",
                "packed_resource_offset": f"0x{int(packed_offset):X}",
                "derived_from_raw_resource_path": _assets.BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=raw_idx),
                "derived_from_packed_resource_path": _assets.BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=packed_idx),
                "raw_compressed_source_addr": f"0x{raw_compressed_addr:08X}",
                "raw_compressed_source_offset": f"0x{int(raw_compressed_addr) - int(_rom_integrity.GBA_ROM_BASE):06X}",
                "raw_compressed_byte_count": _battle_rom.battle_terrain_resource_compressed_stream_size(raw_idx, rom),
                "packed_compressed_source_addr": f"0x{packed_compressed_addr:08X}",
                "packed_compressed_source_offset": f"0x{int(packed_compressed_addr) - int(_rom_integrity.GBA_ROM_BASE):06X}",
                "packed_compressed_byte_count": _battle_rom.battle_terrain_resource_compressed_stream_size(packed_idx, rom),
                "derived_from_chain": "0x08047140 terrain loader -> 0x08046F24 unpack",
            }
            actual_layer = {"kind": str(entry.get("kind", ""))}
            for key in expected_layer:
                if key == "kind":
                    continue
                actual_layer[key] = metadata.get(key)
            audit.equal(f"battle terrain layer provenance {layer_path}", actual_layer, expected_layer)
            audit.equal(f"battle terrain layer byte count {layer_path}", int(entry.get("size", -1)), int(_battle_rom.GBA_BATTLE_GRID_CELL_COUNT))

    terrain_resources = _load_json(asset_dir, "graphics/battle_terrain_resources.json")
    terrain_offset_count = max(
        int(_battle_rom.GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE + _battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT),
        int(_battle_rom.GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE + _battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT),
    )
    terrain_offset_entry = dict(entries_by_path.get(_assets.BATTLE_TERRAIN_RESOURCE_OFFSETS_PATH, {}) or {})
    terrain_offset_metadata = dict(terrain_offset_entry.get("metadata", {}) or {})
    audit.equal(
        "battle terrain resource offset table metadata",
        (
            str(terrain_offset_entry.get("kind", "")),
            _hex_addr(terrain_offset_metadata.get("table_addr", "")),
            int(terrain_offset_metadata.get("record_count", -1)),
            int(terrain_offset_metadata.get("stride", -1)),
        ),
        (
            "battle_terrain_resource_offset_table",
            int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR),
            terrain_offset_count,
            4,
        ),
    )
    expected_terrain_indices = tuple(range(
        max(
            _battle_rom.gba_battle_visual_resource_index(
                map_class=_battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT - 1,
                mode_flag=1,
            ),
            _battle_rom.gba_battle_visual_resource_index(
                map_class=_battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT - 1,
                mode_flag=0,
            ),
        ) + 1
    ))
    audit.equal("battle terrain resource indices", tuple(int(item.get("resource_index", -1)) for item in terrain_resources), expected_terrain_indices)
    expected_terrain_offsets = tuple(_battle_rom.gba_battle_terrain_resource_offset(i, rom) for i in expected_terrain_indices)
    audit.equal(
        "battle terrain compressed resource addresses",
        tuple(_hex_addr(item.get("compressed_addr", "")) for item in terrain_resources),
        tuple(int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(offset) for offset in expected_terrain_offsets),
    )
    audit.equal(
        "battle terrain compressed resource sizes",
        tuple(int(item.get("compressed_size", -1)) for item in terrain_resources),
        tuple(_battle_rom.battle_terrain_resource_compressed_stream_size(i, rom) for i in expected_terrain_indices),
    )
    audit.equal(
        "battle terrain resource decompressed sizes",
        tuple(int(item.get("payload_size", -1)) for item in terrain_resources),
        tuple(len(_battle_rom.decompress_gba_battle_terrain_resource(i, rom)) for i in expected_terrain_indices),
    )
    for idx, item in zip(expected_terrain_indices, terrain_resources):
        offset = _battle_rom.gba_battle_terrain_resource_offset(int(idx), rom)
        compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(offset)
        _audit_compressed_derived_asset(
            audit,
            asset_dir,
            entries_by_path,
            _assets.BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=int(idx)),
            kind="battle_terrain_resource_decompressed",
            compressed_addr=compressed_addr,
            compressed_size=_battle_rom.battle_terrain_resource_compressed_stream_size(int(idx), rom),
            compressed_path=str(item.get("compressed_path", "")),
            decompressed_byte_count=len(_battle_rom.decompress_gba_battle_terrain_resource(int(idx), rom)),
            extra_expected=(
                ("resource_index", int(idx)),
                ("resource_offset", f"0x{int(offset):X}"),
            ),
        )
    actual_terrain_compressed_ranges = _merged_addr_ranges(
        (
            _hex_addr(item.get("compressed_addr", "")),
            int(item.get("compressed_size", -1)),
        )
        for item in terrain_resources
    )
    audit.equal(
        "battle terrain compressed blob covered ranges",
        actual_terrain_compressed_ranges,
        ((int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR), int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR)),),
    )

    stats = {
        "checks": audit.check_count,
        "referenced_strings": len(expected_strings),
        "referenced_string_tables": len(expected_string_tables),
        "referenced_rom_pointer_tables": len(expected_rom_tables),
        "referenced_rom_pointer_table_targets": len(expected_rom_table_targets),
        "referenced_data_pointer_table_targets": len(expected_data_pointer_targets),
        "native_direct_loads": len(expected_direct),
        "native_tilemap_copies": len(expected_tilemap_copies),
        "native_pointer_tables": len(expected_native_master),
        "audio_songs": len(expected_song_keys),
        "audio_tone_banks": len(expected_tone_keys),
        "audio_samples": len(expected_sample_keys),
        "battle_maps": len(expected_battle_maps),
        "battle_compressed_blob_bytes": int(expected_battle_blob_end) - int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR),
        "battle_terrain_compressed_blob_bytes": int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) - int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR),
        "manifest_sha256": str(manifest.get("manifest_sha256", "")),
    }
    return audit.problems, stats


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit extracted GBA assets against ROM source entrypoints.")
    parser.add_argument("--asset-dir", default=str(DEFAULT_ASSET_DIR), help="Extracted asset directory to audit.")
    parser.add_argument("--rom", dest="rom_path", default=None, help="Path to Sangokushi (Japan).gba. Uses the local search path when omitted.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    asset_dir = Path(args.asset_dir)
    try:
        problems, stats = audit_asset_source_coverage(asset_dir, rom_path=args.rom_path)
    except Exception as exc:
        print("GBA asset source coverage audit FAILED")
        print(f"asset_dir={asset_dir.resolve()}")
        print(f"- {exc}")
        return 1
    if problems:
        print("GBA asset source coverage audit FAILED")
        print(f"asset_dir={asset_dir.resolve()}")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print("GBA asset source coverage audit OK")
    print(f"asset_dir={asset_dir.resolve()}")
    print(
        "checks={checks} referenced_strings={referenced_strings} "
        "referenced_rom_pointer_table_targets={referenced_rom_pointer_table_targets} "
        "referenced_data_pointer_table_targets={referenced_data_pointer_table_targets} "
        "native_direct_loads={native_direct_loads} audio_songs={audio_songs} "
        "audio_samples={audio_samples} battle_maps={battle_maps}".format(**stats)
    )
    print(f"manifest_sha256={stats['manifest_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
