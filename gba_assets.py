"""Extracted GBA asset-pack helpers.

The tools read the original ROM or an extracted asset directory created by
``gba_extract_assets.py``.  When the extracted
directory is present it is treated as authoritative; missing files in that
directory are reported as errors instead of silently mixing in ROM reads.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import os

import gba_local_files as _local_files


GBA_ASSET_FORMAT_ID = "gba_sangokushi_assets"
GBA_ASSET_DIR_ENV = "GBA_SANGOKUSHI_ASSET_DIR"
GBA_ASSET_DIR_NAME = "gba_extracted_assets"

PROFILE_ROM_BANK_PATH = "data/profile_rom_bank.bin"
STATIC_CITY_TABLE_PATH = "data/static_city_table.bin"
SCENARIO_HEADER_TABLE_PATH = "data/scenario_header_table.bin"
SCENARIO_CITY_INIT_TEMPLATE = "data/scenario_city_init_{scenario_id}.bin"
SCENARIO_FORCE_INIT_TEMPLATE = "data/scenario_force_init_{scenario_id}.bin"
SCENARIO_OFFICER_RUNTIME_A_TEMPLATE = "data/scenario_officer_runtime_a_{scenario_id}.bin"
GLOBAL_RUNTIME_02013500_TEMPLATE_PATH = "data/global_02013500_template.bin"
BATTLE_TERRAIN_COST_TABLE_PATH = "data/battle_terrain_cost_table.bin"
BATTLE_FIXED_DEPLOYMENT_TEMPLATE_PATH = "data/battle_fixed_deployment_template.bin"
BATTLE_NON_NAVAL_MIRROR_TEMPLATE_PATH = "data/battle_non_naval_mirror_template.bin"
BATTLE_RESOURCE_OFFSETS_PATH = "data/battle_resource_offsets.bin"
BATTLE_TERRAIN_RESOURCE_OFFSETS_PATH = "data/battle_terrain_resource_offsets.bin"
BATTLE_RESOURCE_TEMPLATE = "graphics/battle_resources/resource_{resource_index:02X}.bin"
BATTLE_COMMAND_LABEL_ATLAS_PATH = "graphics/battle_command_label_atlas.4bpp.bin"
BATTLE_TERRAIN_RESOURCE_TEMPLATE = "data/battle_terrain_resources/resource_{resource_index:03X}.bin"
FACE_CODE_TABLE_PATH = "graphics/face_portraits/face_code_table.bin"
FACE_RESOURCE_POINTER_TABLE_PATH = "graphics/face_portraits/face_resource_pointers.bin"
FACE_RESOURCE_TEMPLATE = "graphics/face_portraits/resources/face_{face_index:03d}.portrait.bin"
SEARCH_AREA_CITY_TABLE_PATH = "data/search_area_city_table.bin"
TEXT_WINDOW_TEMPLATE = "text/windows/{name}.bin"
FONT_WINDOW_TEMPLATE = "font/windows/{name}.bin"
MAIN_TEXT_GLYPH_TABLE_PATH = "font/main_text_glyphs/glyph_table_081E5EAC.4bpp.bin"
MAIN_TEXT_GLYPH_CODE_TABLE_PATH = "font/main_text_glyphs/code_table_081F584C.u16le.bin"
MAIN_TEXT_GLYPH_INDEX_PATH = "font/main_text_glyphs/resources.json"
AUDIO_SONG_TABLE_PATH = "audio/song_table.bin"
AUDIO_SONG_HEADER_TEMPLATE = "audio/songs/song_{song_id:02d}_header.bin"
AUDIO_SONG_TRACK_TEMPLATE = "audio/songs/song_{song_id:02d}_track_{track_id:02d}.bin"
AUDIO_TONE_BANK_TEMPLATE = "audio/tone_banks/tone_bank_{tone_bank_id}.bin"

GBA_SCENARIO_HEADER_COUNT = 6
GBA_SCENARIO_HEADER_SIZE = 0xA4
GBA_SCENARIO_HEADER_TABLE_OFFSET = 0x21C34C
GBA_GLOBAL_RUNTIME_TEMPLATE_02013500_ADDR = 0x08219238
GBA_GLOBAL_RUNTIME_02013500_SIZE = 0x588

_MANIFEST_CACHE: dict[Path, tuple[int, int, dict[str, Any]]] = {}


def default_asset_dir() -> Path:
    return Path(__file__).resolve().parent / GBA_ASSET_DIR_NAME


def resolve_asset_dir(root: str | Path | None = None) -> Path:
    if root is not None:
        return Path(root)
    env = os.environ.get(GBA_ASSET_DIR_ENV, "")
    if env:
        return Path(env)
    return default_asset_dir()


def manifest_path(root: str | Path | None = None) -> Path:
    return resolve_asset_dir(root) / "manifest.json"


def extracted_assets_available(root: str | Path | None = None) -> bool:
    return manifest_path(root).is_file()


def _safe_relative_path(relative_path: str | Path) -> Path:
    rel = Path(str(relative_path).replace("\\", "/"))
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        raise ValueError(f"asset path must be relative to the asset directory: {relative_path}")
    return rel


def load_asset_manifest(root: str | Path | None = None) -> dict[str, Any] | None:
    path = manifest_path(root)
    if not path.is_file():
        return None
    stat = path.stat()
    cache_key = path.resolve()
    cached = _MANIFEST_CACHE.get(cache_key)
    if cached is not None and cached[0] == int(stat.st_mtime_ns) and cached[1] == int(stat.st_size):
        return cached[2]
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("asset manifest root must be a JSON object")
    asset_format = str(data.get("asset_format", ""))
    if asset_format != GBA_ASSET_FORMAT_ID:
        raise ValueError(f"unsupported GBA asset manifest format: {asset_format!r}")
    _MANIFEST_CACHE[cache_key] = (int(stat.st_mtime_ns), int(stat.st_size), data)
    return data


def read_asset_bytes(relative_path: str | Path, root: str | Path | None = None) -> bytes | None:
    manifest = load_asset_manifest(root)
    if manifest is None:
        return None
    rel = _safe_relative_path(relative_path)
    path = resolve_asset_dir(root) / rel
    if not path.is_file():
        raise _local_files.asset_missing(rel.as_posix())
    return path.read_bytes()


def read_profile_rom_bank(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(PROFILE_ROM_BANK_PATH, root)


def read_static_city_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(STATIC_CITY_TABLE_PATH, root)


def read_scenario_city_init_table(scenario_id: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(SCENARIO_CITY_INIT_TEMPLATE.format(scenario_id=int(scenario_id)), root)


def read_scenario_force_init_table(scenario_id: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(SCENARIO_FORCE_INIT_TEMPLATE.format(scenario_id=int(scenario_id)), root)


def read_scenario_officer_runtime_a_table(scenario_id: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(SCENARIO_OFFICER_RUNTIME_A_TEMPLATE.format(scenario_id=int(scenario_id)), root)


def read_battle_terrain_cost_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_TERRAIN_COST_TABLE_PATH, root)


def read_battle_fixed_deployment_template(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_FIXED_DEPLOYMENT_TEMPLATE_PATH, root)


def read_battle_non_naval_mirror_template(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_NON_NAVAL_MIRROR_TEMPLATE_PATH, root)


def read_battle_resource_offsets(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_RESOURCE_OFFSETS_PATH, root)


def read_battle_terrain_resource_offsets(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_TERRAIN_RESOURCE_OFFSETS_PATH, root)


def read_battle_resource(resource_index: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_RESOURCE_TEMPLATE.format(resource_index=int(resource_index)), root)


def read_battle_command_label_atlas(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_COMMAND_LABEL_ATLAS_PATH, root)


def read_battle_terrain_resource(resource_index: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=int(resource_index)), root)


def read_face_code_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(FACE_CODE_TABLE_PATH, root)


def read_face_resource_pointers(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(FACE_RESOURCE_POINTER_TABLE_PATH, root)


def read_face_portrait_resource(face_index: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(FACE_RESOURCE_TEMPLATE.format(face_index=int(face_index)), root)


def read_search_area_city_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(SEARCH_AREA_CITY_TABLE_PATH, root)


def read_text_window(name: str, root: str | Path | None = None) -> bytes | None:
    safe_name = str(name)
    if "/" in safe_name or "\\" in safe_name or safe_name in ("", ".", ".."):
        raise ValueError(f"invalid text window name: {name!r}")
    return read_asset_bytes(TEXT_WINDOW_TEMPLATE.format(name=safe_name), root)


def read_font_window(name: str, root: str | Path | None = None) -> bytes | None:
    safe_name = str(name)
    if "/" in safe_name or "\\" in safe_name or safe_name in ("", ".", ".."):
        raise ValueError(f"invalid font window name: {name!r}")
    return read_asset_bytes(FONT_WINDOW_TEMPLATE.format(name=safe_name), root)


def read_main_text_glyph_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(MAIN_TEXT_GLYPH_TABLE_PATH, root)


def read_main_text_glyph_code_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(MAIN_TEXT_GLYPH_CODE_TABLE_PATH, root)


def read_main_text_glyph_index(root: str | Path | None = None) -> dict[str, Any] | None:
    raw = read_asset_bytes(MAIN_TEXT_GLYPH_INDEX_PATH, root)
    if raw is None:
        return None
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("main text glyph index must be a JSON object")
    return data


def read_audio_song_table(root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(AUDIO_SONG_TABLE_PATH, root)


def read_audio_song_header(song_id: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(AUDIO_SONG_HEADER_TEMPLATE.format(song_id=int(song_id)), root)


def read_audio_song_track(song_id: int, track_id: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(AUDIO_SONG_TRACK_TEMPLATE.format(song_id=int(song_id), track_id=int(track_id)), root)


def read_audio_tone_bank(tone_bank_id: int, root: str | Path | None = None) -> bytes | None:
    return read_asset_bytes(AUDIO_TONE_BANK_TEMPLATE.format(tone_bank_id=int(tone_bank_id)), root)


__all__ = [
    "GBA_ASSET_FORMAT_ID", "GBA_ASSET_DIR_ENV", "GBA_ASSET_DIR_NAME",
    "PROFILE_ROM_BANK_PATH", "STATIC_CITY_TABLE_PATH", "SCENARIO_HEADER_TABLE_PATH",
    "SCENARIO_CITY_INIT_TEMPLATE", "SCENARIO_FORCE_INIT_TEMPLATE",
    "SCENARIO_OFFICER_RUNTIME_A_TEMPLATE", "GLOBAL_RUNTIME_02013500_TEMPLATE_PATH",
    "BATTLE_TERRAIN_COST_TABLE_PATH", "BATTLE_FIXED_DEPLOYMENT_TEMPLATE_PATH",
    "BATTLE_NON_NAVAL_MIRROR_TEMPLATE_PATH", "BATTLE_RESOURCE_OFFSETS_PATH",
    "BATTLE_TERRAIN_RESOURCE_OFFSETS_PATH", "BATTLE_RESOURCE_TEMPLATE",
    "BATTLE_COMMAND_LABEL_ATLAS_PATH", "BATTLE_TERRAIN_RESOURCE_TEMPLATE",
    "FACE_CODE_TABLE_PATH", "FACE_RESOURCE_POINTER_TABLE_PATH", "FACE_RESOURCE_TEMPLATE",
    "SEARCH_AREA_CITY_TABLE_PATH", "TEXT_WINDOW_TEMPLATE", "FONT_WINDOW_TEMPLATE",
    "MAIN_TEXT_GLYPH_TABLE_PATH", "MAIN_TEXT_GLYPH_CODE_TABLE_PATH",
    "MAIN_TEXT_GLYPH_INDEX_PATH",
    "AUDIO_SONG_TABLE_PATH", "AUDIO_SONG_HEADER_TEMPLATE", "AUDIO_SONG_TRACK_TEMPLATE",
    "AUDIO_TONE_BANK_TEMPLATE",
    "GBA_SCENARIO_HEADER_TABLE_OFFSET",
    "GBA_GLOBAL_RUNTIME_TEMPLATE_02013500_ADDR", "GBA_GLOBAL_RUNTIME_02013500_SIZE",
    "default_asset_dir", "resolve_asset_dir", "manifest_path",
    "extracted_assets_available", "load_asset_manifest", "read_asset_bytes",
    "read_profile_rom_bank", "read_static_city_table",
    "read_scenario_city_init_table",
    "read_scenario_force_init_table", "read_scenario_officer_runtime_a_table",
    "read_battle_terrain_cost_table",
    "read_battle_fixed_deployment_template", "read_battle_non_naval_mirror_template",
    "read_battle_resource_offsets", "read_battle_terrain_resource_offsets",
    "read_battle_resource", "read_battle_command_label_atlas", "read_battle_terrain_resource",
    "read_face_code_table", "read_face_resource_pointers", "read_face_portrait_resource",
    "read_search_area_city_table", "read_text_window", "read_font_window",
    "read_main_text_glyph_table", "read_main_text_glyph_code_table",
    "read_main_text_glyph_index",
    "read_audio_song_table", "read_audio_song_header", "read_audio_song_track",
    "read_audio_tone_bank",
]


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_assets"))
