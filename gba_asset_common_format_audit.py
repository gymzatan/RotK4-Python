"""Fast audit for extracted GBA asset common-format files.

Run after:
    python -S gba_extract_assets.py --common-formats

This script validates the existing asset directory only.  It does not extract
from ROM and does not run gameplay regressions.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import zlib
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Sequence

import gba_assets as _assets
import gba_extract_assets as _extract
import gba_local_files as _local_files


DEFAULT_ASSET_DIR = _assets.resolve_asset_dir()
MANIFESTED_ASSET_TOP_LEVELS = frozenset(("data", "text", "font", "audio", "graphics"))
MANIFESTED_ASSET_ROOT_FILES = frozenset(("README.txt",))
UNMANIFESTED_OUTPUT_TOP_LEVELS = frozenset(("audits",))


def _emit_progress(progress: Callable[[str], None] | None, message: str) -> None:
    if progress is not None:
        progress(message)


REFERENCED_DATA_CANDIDATE_RANGE_COUNT = len(_extract.GBA_REFERENCED_DATA_CANDIDATE_RANGES)
REFERENCED_DATA_CANDIDATE_BYTE_COUNT = sum(
    stop - start
    for start, stop, _role in _extract.GBA_REFERENCED_DATA_CANDIDATE_RANGES
)
REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT = sum(
    int(spec["unique_target_count"])
    for spec in _extract.GBA_REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_SPECS
)
REFERENCED_DATA_POINTER_TABLE_COUNT = len(_extract.GBA_REFERENCED_DATA_POINTER_TABLE_TARGET_SPECS)
REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT = sum(
    int(spec["pointer_count"])
    for spec in _extract.GBA_REFERENCED_DATA_POINTER_TABLE_TARGET_SPECS
)
REFERENCED_TEXT_COUNT = 1396 + len(_extract.GBA_REFERENCED_TEXT_EXPLICIT_ADDRS)
BATTLE_RESOURCE_COUNT = _extract._battle_resource_count()
BATTLE_TERRAIN_RESOURCE_COUNT = 272


RAW_ASSET_SUFFIXES = (
    ".bin",
    ".4bpp.bin",
    ".bgr555.bin",
    ".pcm8s.bin",
    ".gba_wave.bin",
    ".portrait.bin",
    ".u16le.bin",
    ".bgmap.bin",
)


ALLOWED_GRAYSCALE_IMAGE_KINDS = frozenset((
    "battle_resource_tilemap_palette_bank_bmp",
    "battle_resource_tilemap_palette_bank_png",
    "battle_resource_tilemap_tile_index_bmp",
    "battle_resource_tilemap_tile_index_png",
    "battle_resource_tilesheet_bmp",
    "battle_resource_tilesheet_contact_sheet_bmp",
    "battle_resource_tilesheet_contact_sheet_png",
    "battle_resource_tilesheet_png",
    "battle_resource_tilesheet_x4_bmp",
    "battle_resource_tilesheet_x4_png",
    "battle_terrain_high_layer_bmp",
    "battle_terrain_high_layer_contact_sheet_bmp",
    "battle_terrain_high_layer_contact_sheet_png",
    "battle_terrain_high_layer_png",
    "battle_terrain_high_layer_x4_bmp",
    "battle_terrain_high_layer_x4_png",
    "battle_terrain_low_layer_bmp",
    "battle_terrain_low_layer_contact_sheet_bmp",
    "battle_terrain_low_layer_contact_sheet_png",
    "battle_terrain_low_layer_png",
    "battle_terrain_low_layer_x4_bmp",
    "battle_terrain_low_layer_x4_png",
    "battle_terrain_raw_layer_bmp",
    "battle_terrain_raw_layer_contact_sheet_bmp",
    "battle_terrain_raw_layer_contact_sheet_png",
    "battle_terrain_raw_layer_png",
    "battle_terrain_raw_layer_x4_bmp",
    "battle_terrain_raw_layer_x4_png",
    "battle_terrain_resource_grid_bmp",
    "battle_terrain_resource_grid_contact_sheet_bmp",
    "battle_terrain_resource_grid_contact_sheet_png",
    "battle_terrain_resource_grid_png",
    "battle_terrain_resource_grid_x4_bmp",
    "battle_terrain_resource_grid_x4_png",
    "battle_visual_layer_bmp",
    "battle_visual_layer_contact_sheet_bmp",
    "battle_visual_layer_contact_sheet_png",
    "battle_visual_layer_png",
    "battle_visual_layer_x4_bmp",
    "battle_visual_layer_x4_png",
    "main_text_glyph_bmp",
    "main_text_glyph_contact_sheet_bmp",
    "main_text_glyph_contact_sheet_png",
    "main_text_glyph_png",
    "main_text_glyph_x4_bmp",
    "main_text_glyph_x4_png",
    "native_direct_memcpy_tile_load_bmp",
    "native_direct_memcpy_tile_load_png",
    "native_direct_memcpy_tile_load_x4_bmp",
    "native_direct_memcpy_tile_load_x4_png",
    "native_direct_memcpy_u8_matrix_bmp",
    "native_direct_memcpy_u8_matrix_png",
    "native_direct_memcpy_u8_matrix_x4_bmp",
    "native_direct_memcpy_u8_matrix_x4_png",
    "native_direct_tile_load_bmp",
    "native_direct_tile_load_png",
    "native_direct_tile_load_x4_bmp",
    "native_direct_tile_load_x4_png",
    "native_pointer_table_explicit_tilemap_palette_bank_bmp",
    "native_pointer_table_explicit_tilemap_palette_bank_png",
    "native_pointer_table_explicit_tilemap_tile_index_bmp",
    "native_pointer_table_explicit_tilemap_tile_index_png",
    "native_pointer_table_partial_tilemap_palette_bank_bmp",
    "native_pointer_table_partial_tilemap_palette_bank_png",
    "native_pointer_table_partial_tilemap_tile_index_bmp",
    "native_pointer_table_partial_tilemap_tile_index_png",
    "native_pointer_table_small_tilemap_palette_bank_bmp",
    "native_pointer_table_small_tilemap_palette_bank_png",
    "native_pointer_table_small_tilemap_tile_index_bmp",
    "native_pointer_table_small_tilemap_tile_index_png",
    "native_pointer_table_tilemap_palette_bank_bmp",
    "native_pointer_table_tilemap_palette_bank_png",
    "native_pointer_table_tilemap_tile_index_bmp",
    "native_pointer_table_tilemap_tile_index_png",
    "native_pointer_table_tilesheet_bmp",
    "native_pointer_table_tilesheet_png",
    "native_pointer_table_tilesheet_x4_bmp",
    "native_pointer_table_tilesheet_x4_png",
    "native_tilemap_copy_palette_bank_bmp",
    "native_tilemap_copy_palette_bank_png",
    "native_tilemap_copy_tile_source_bmp",
    "native_tilemap_copy_tile_source_png",
    "native_tilemap_copy_tile_source_x4_bmp",
    "native_tilemap_copy_tile_source_x4_png",
    "native_tilemap_copy_tile_index_bmp",
    "native_tilemap_copy_tile_index_png",
    "referenced_4bpp_resource_bmp",
    "referenced_4bpp_resource_contact_sheet_bmp",
    "referenced_4bpp_resource_contact_sheet_png",
    "referenced_4bpp_resource_contact_sheet_x2_bmp",
    "referenced_4bpp_resource_contact_sheet_x2_png",
    "referenced_4bpp_resource_png",
    "referenced_4bpp_resource_x4_bmp",
    "referenced_4bpp_resource_x4_png",
    "referenced_battle_4bpp_resource_bmp",
    "referenced_battle_4bpp_resource_png",
    "referenced_battle_4bpp_resource_x4_bmp",
    "referenced_battle_4bpp_resource_x4_png",
))

ALLOWED_RGB888_RENDERED_FORMATS = frozenset((
    "RGB888 rendered from each face portrait's own GBA BGR555 palette",
    "RGB888 rendered from each city-info BGR555 palette variant",
    "RGB888 rendered from each embedded resource's own GBA BGR555 palette",
    "RGB888 rendered from referenced battle GBA BGR555 palette windows",
))

EXPECTED_PGM_PALETTE_VARIANT_STEMS = {
    **{
        f"graphics/city_info/tile_sheets/resource_{resource_id:02d}_page_{page_id:02d}": {
            "png_kind": "city_info_tilesheet_palette_png",
            "bmp_kind": "city_info_tilesheet_palette_bmp",
            "png_count": 4,
            "bmp_count": 4,
        }
        for resource_id in range(6)
        for page_id in range(2)
    },
    **{
        f"graphics/city_info/tile_sheets/resource_{resource_id:02d}": {
            "png_kind": "city_info_tilesheet_palette_png",
            "bmp_kind": "city_info_tilesheet_palette_bmp",
            "png_count": 4,
            "bmp_count": 4,
        }
        for resource_id in range(6, 13)
    },
    "graphics/native_display/native_tile_table_0826524c/display_maps/resource_00_map_01": {
        "png_kind": "native_pointer_table_partial_tilemap_palette_png",
        "bmp_kind": "native_pointer_table_partial_tilemap_palette_bmp",
        "png_count": 3,
        "bmp_count": 3,
    },
    "graphics/native_display/native_tile_table_0826524c/display_maps/resource_02_map_03": {
        "png_kind": "native_pointer_table_partial_tilemap_palette_png",
        "bmp_kind": "native_pointer_table_partial_tilemap_palette_bmp",
        "png_count": 3,
        "bmp_count": 3,
    },
}

REQUIRED_README_PHRASES = {
    "README.txt": (
        "Common desktop-friendly files",
        "graphics/**/*.png",
        "audio/midi/*.mid",
        "audio/samples/*.wav",
        "manifest.json",
        "gba_asset_full_audit.py",
        "gba_asset_common_format_audit.py",
    ),
    "data/README.txt": (
        "Readable tables",
        "data/*.tsv",
        "data/scenarios/*.tsv",
        "Native/raw source data",
    ),
    "text/README.txt": (
        "Readable text",
        "text/**/*.txt",
        "text/**/*.tsv",
        "Raw CP932 bytes",
    ),
    "font/README.txt": (
        "Readable glyph images",
        "*_x4.png",
        "contact_sheet*.png",
        "resources.tsv",
    ),
    "graphics/README.txt": (
        "Readable image formats",
        "GBA BGR555 palette",
        "*_x4.png",
        "contact_sheet*.png",
        "graphics/native_display/resources.json",
    ),
}


RAW_KIND_COVERAGE = {
    "audio_gba_m4a_tone_bank_native": {"audio_tone_bank_index_tsv": 1, "audio_tone_bank_voice_index_tsv": 1},
    "audio_gba_m4a_wave_sample": {"audio_wav": 72, "audio_sample_index_tsv": 1},
    "audio_pcm8_signed_sample": {"audio_wav": 72, "audio_sample_index_tsv": 1},
    "audio_song_header": {"audio_gba_m4a_song_header_native": 63, "audio_midi": 63, "audio_song_index_tsv": 1},
    "audio_song_table": {"audio_song_index_tsv": 1, "audio_midi": 63},
    "audio_song_track": {"audio_gba_m4a_track_native": 234, "audio_midi": 63, "audio_song_index_tsv": 1},
    "audio_tone_bank": {"audio_tone_bank_index_tsv": 1, "audio_tone_bank_voice_index_tsv": 1},
    "battle_background_decompressed": {
        "battle_background_png": 131,
        "battle_background_x4_png": 131,
        "battle_visual_layer_png": 16,
        "battle_visual_layer_x4_png": 16,
        "battle_background_contact_sheet_index": 1,
    },
    "battle_command_label_atlas_4bpp": {
        "battle_command_label_png": 30,
        "battle_command_label_x4_png": 30,
        "battle_command_label_contact_sheet_png": 1,
        "battle_resource_command_label_atlas_contact_sheet_png": 1,
        "battle_resource_command_label_atlas_contact_sheet_x4_png": 1,
    },
    "battle_command_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "battle_fixed_deployment_template": {"battle_fixed_deployment_template_tsv": 1},
    "global_runtime_02013500_template": {"global_runtime_02013500_template_tsv": 1},
    "battle_non_naval_mirror_template": {"battle_non_naval_mirror_template_tsv": 1},
    "battle_numeric_glyph_4bpp": {"battle_numeric_glyph_png": 22, "battle_numeric_glyph_x4_png": 20, "battle_numeric_glyph_contact_sheet_png": 4},
    "battle_numeric_glyph_palette_bgr555": {"battle_numeric_glyph_palette_json": 1, "battle_numeric_glyph_palette_swatch_png": 1},
    "battle_palette_bgr555": {"battle_palette_json": 5, "battle_palette_swatch_png": 5},
    "battle_prompt_pointer_window": {"text_window_raw_byte_tsv": 2, "text_window_decoded_index": 1},
    "battle_resource_decompressed": {
        "battle_resource_tilesheet_png": 39,
        "battle_resource_tilesheet_x4_png": 35,
        "battle_resource_tilesheet_palette_png": 1,
        "battle_resource_tilemap_tile_index_png": 1,
        "battle_resource_tilemap_palette_bank_png": 1,
        "battle_resource_tilemap_render_png": 1,
        "battle_resource_tilemap_render_x4_png": 1,
        "battle_resource_contact_sheet_index": 1,
        "battle_template_payload_summary_tsv": 1,
        "battle_template_payload_bytes_tsv": 1,
        "battle_resource_command_label_atlas_contact_sheet_png": 1,
        "battle_resource_command_label_atlas_contact_sheet_x4_png": 1,
    },
    "battle_resource_compressed_stream": {"battle_resource_decompressed": BATTLE_RESOURCE_COUNT},
    "battle_resource_offset_table": {"battle_resource_offset_table_tsv": 1},
    "battle_result_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "battle_secondary_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "battle_stratagem_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "battle_terrain_cost_table": {"battle_terrain_cost_table_tsv": 1},
    "battle_terrain_high_layer": {"battle_terrain_high_layer_png": 147, "battle_terrain_high_layer_x4_png": 147, "battle_terrain_high_layer_contact_sheet_png": 2},
    "battle_terrain_low_layer": {"battle_terrain_low_layer_png": 147, "battle_terrain_low_layer_x4_png": 147, "battle_terrain_low_layer_contact_sheet_png": 2},
    "battle_terrain_raw_layer": {"battle_terrain_raw_layer_png": 147, "battle_terrain_raw_layer_x4_png": 147, "battle_terrain_raw_layer_contact_sheet_png": 2},
    "battle_terrain_resource_decompressed": {
        "battle_terrain_resource_grid_png": 184,
        "battle_terrain_resource_grid_x4_png": 184,
        "battle_terrain_resource_background_png": 88,
        "battle_terrain_resource_background_x4_png": 88,
        "battle_terrain_resource_contact_sheet_index": 1,
    },
    "battle_terrain_resource_compressed_stream": {"battle_terrain_resource_decompressed": BATTLE_TERRAIN_RESOURCE_COUNT},
    "battle_terrain_resource_offset_table": {"battle_terrain_resource_offset_table_tsv": 1},
    "city_info_graphics_4bpp_resource": {"city_info_tilesheet_palette_png": 76, "city_info_tilesheet_palette_x4_png": 76, "city_info_contact_sheet_png": 2},
    "city_info_palette_bgr555": {"city_info_palette_json": 4, "city_info_palette_swatch_png": 4},
    "city_info_pointer_table": {"city_info_graphics_index": 1, "city_info_tilesheet_palette_png": 76, "city_info_tilesheet_palette_x4_png": 76},
    "face_code_table": {"face_portrait_index": 1, "face_portrait_png": 592, "face_portrait_x4_png": 591},
    "face_portrait_palette_bgr555": {"face_portrait_palette_json": 592, "face_portrait_palette_swatch_png": 592},
    "face_portrait_resource": {"face_portrait_png": 592, "face_portrait_x4_png": 591, "face_portrait_contact_sheet_png": 2},
    "face_portrait_tiles_4bpp": {"face_portrait_png": 592, "face_portrait_x4_png": 591, "face_portrait_contact_sheet_png": 2},
    "face_resource_pointer_table": {"face_portrait_index": 1, "face_portrait_png": 592, "face_portrait_x4_png": 591},
    "font_glyph_code": {"text_window_code_u16_tsv": 8, "font_window_code_u16_tsv": 4},
    "formatter_string_window": {"text_window_raw_byte_tsv": 2, "text_window_decoded_index": 1},
    "formatter_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "formatting_code": {"text_window_code_u16_tsv": 8, "text_window_decoded_index": 1},
    "main_text_glyph_4bpp": {"main_text_glyph_png": 1997, "main_text_glyph_x4_png": 1996, "main_text_glyph_contact_sheet_png": 2, "main_text_glyph_index_tsv": 1},
    "main_text_glyph_code_table": {"main_text_glyph_index_tsv": 1, "main_text_glyph_index": 1},
    "main_text_glyph_table_4bpp": {"main_text_glyph_png": 1997, "main_text_glyph_contact_sheet_png": 2},
    "message_id_table": {"text_window_u16_tsv": 1, "text_window_decoded_index": 1},
    "message_wrapper_code": {"text_window_code_u16_tsv": 8, "text_window_decoded_index": 1},
    "native_direct_memcpy_load": {
        "native_direct_memcpy_tile_load_png": 18,
        "native_direct_memcpy_tile_load_x4_png": 18,
        "native_direct_memcpy_tile_load_palette_png": 38,
        "native_direct_memcpy_tile_load_palette_x4_png": 38,
        "native_direct_memcpy_ascii_txt": 1,
        "native_direct_memcpy_u8_matrix_tsv": 1,
        "native_direct_memcpy_u8_matrix_x4_png": 1,
        "native_direct_memcpy_u16le_table_tsv": 2,
        "native_direct_load_index": 1,
    },
    "native_direct_palette_load_bgr555": {"native_direct_palette_load_json": 63, "native_direct_palette_load_swatch_png": 63},
    "native_direct_tile_load_4bpp": {
        "native_direct_tile_load_png": 34,
        "native_direct_tile_load_x4_png": 32,
        "native_direct_tile_load_palette_png": 50,
        "native_direct_tile_load_palette_x4_png": 49,
        "native_direct_load_index": 1,
    },
    "native_embedded_4bpp_palette_bgr555": {"native_embedded_4bpp_palette_json": 25, "native_embedded_4bpp_palette_swatch_png": 25},
    "native_embedded_4bpp_pointer_table": {"native_embedded_4bpp_index": 1, "native_embedded_4bpp_resource_png": 25, "native_embedded_4bpp_resource_x4_png": 24},
    "native_embedded_4bpp_resource": {"native_embedded_4bpp_resource_png": 25, "native_embedded_4bpp_resource_x4_png": 24, "native_embedded_4bpp_contact_sheet_png": 1},
    "native_pointer_table": {"native_pointer_table_index": 9, "native_display_resource_index": 1},
    "native_pointer_table_combined_palette_bgr555": {"native_pointer_table_combined_palette_json": 31, "native_pointer_table_combined_palette_swatch_png": 31},
    "native_pointer_table_palette_window_bgr555": {"native_pointer_table_palette_window_json": 47, "native_pointer_table_palette_window_swatch_png": 47},
    "native_pointer_table_resource": {
        "native_pointer_table_tilesheet_png": 81,
        "native_pointer_table_tilesheet_x4_png": 52,
        "native_pointer_table_tilesheet_palette_png": 122,
        "native_pointer_table_tilesheet_palette_x4_png": 73,
        "native_pointer_table_screen_png": 143,
        "native_pointer_table_explicit_screen_png": 23,
        "native_pointer_table_explicit_screen_x4_png": 16,
        "native_pointer_table_tilemap_tile_index_png": 44,
        "native_pointer_table_small_tilemap_tile_index_png": 24,
        "native_pointer_table_partial_tilemap_tile_index_png": 2,
        "native_pointer_table_partial_tilemap_palette_x4_png": 6,
    },
    "native_tilemap_copy_bgmap": {"native_tilemap_copy_json": 15, "native_tilemap_copy_tile_index_png": 15, "native_tilemap_copy_palette_bank_png": 15},
    "native_tilemap_copy_tile_source_4bpp": {"native_tilemap_copy_tile_source_png": 4, "native_tilemap_copy_tile_source_x4_png": 4},
    "profile_rom_bank": {"profile_name_index_tsv": 1, "profile_name_index": 1},
    "referenced_4bpp_pointer_table": {"referenced_4bpp_resource_index": 1, "referenced_4bpp_resource_png": 152, "referenced_4bpp_resource_palette_png": 3},
    "referenced_4bpp_resource": {
        "referenced_4bpp_resource_png": 152,
        "referenced_4bpp_resource_x4_png": 151,
        "referenced_4bpp_resource_palette_png": 3,
        "referenced_4bpp_resource_palette_x4_png": 1,
        "referenced_4bpp_resource_contact_sheet_png": 1,
        "referenced_4bpp_resource_contact_sheet_x2_png": 1,
    },
    "referenced_battle_4bpp_palette_bgr555": {"referenced_battle_4bpp_palette_json": 1, "referenced_battle_4bpp_palette_swatch_png": 1},
    "referenced_battle_4bpp_pointer_table": {"referenced_battle_4bpp_resource_index": 1, "referenced_battle_4bpp_resource_png": 10},
    "referenced_battle_4bpp_resource": {
        "referenced_battle_4bpp_resource_png": 10,
        "referenced_battle_4bpp_resource_x4_png": 9,
        "referenced_battle_4bpp_resource_palette_png": 20,
        "referenced_battle_4bpp_resource_palette_x4_png": 18,
    },
    "referenced_bgr555_palette_container_palette_bgr555": {
        "referenced_bgr555_palette_container_palette_json": 17,
        "referenced_bgr555_palette_container_palette_swatch_png": 17,
    },
    "referenced_bgr555_palette_container_pointer_table": {"referenced_bgr555_palette_container_index": 1},
    "referenced_bgr555_palette_bgr555": {"referenced_bgr555_palette_json": 41, "referenced_bgr555_palette_swatch_png": 41},
    "referenced_bgr555_pointer_table": {"referenced_bgr555_pointer_table_index": 1, "referenced_bgr555_pointer_table_palette_swatch_png": 5},
    "referenced_bgr555_pointer_table_palette_bgr555": {"referenced_bgr555_pointer_table_palette_json": 5, "referenced_bgr555_pointer_table_palette_swatch_png": 5},
    "referenced_bgr555_variable_pointer_table": {
        "referenced_bgr555_variable_pointer_table_index": 2,
        "referenced_bgr555_variable_pointer_table_palette_swatch_png": 77,
    },
    "referenced_bgr555_variable_pointer_table_palette_bgr555": {
        "referenced_bgr555_variable_pointer_table_palette_json": 77,
        "referenced_bgr555_variable_pointer_table_palette_swatch_png": 77,
    },
    "referenced_data_candidate_raw": {
        "referenced_data_candidate_u8_tsv": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
        "referenced_data_candidate_u16le_tsv": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
        "referenced_data_candidate_u32le_tsv": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
        "referenced_data_candidate_index": 1,
    },
    "referenced_data_pointer_table": {
        "referenced_data_pointer_table_json": REFERENCED_DATA_POINTER_TABLE_COUNT,
        "referenced_data_pointer_table_index_json": 1,
    },
    "referenced_data_pointer_table_target_raw": {
        "referenced_data_pointer_table_target_u8_tsv": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
        "referenced_data_pointer_table_target_u16le_tsv": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
        "referenced_data_pointer_table_target_u32le_tsv": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
        "referenced_data_pointer_table_target_index": 1,
    },
    "referenced_rom_pointer_table": {"referenced_rom_pointer_table_json": 17, "referenced_rom_pointer_table_index_json": 1},
    "referenced_rom_pointer_table_target_raw": {
        "referenced_rom_pointer_table_target_u8_tsv": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
        "referenced_rom_pointer_table_target_u16le_tsv": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
        "referenced_rom_pointer_table_target_u32le_tsv": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
        "referenced_rom_pointer_table_target_index": 1,
    },
    "referenced_text_pointer_table": {"referenced_text_pointer_table_json": 92, "referenced_text_pointer_table_index_json": 1},
    "referenced_text_raw": {"referenced_text_txt": REFERENCED_TEXT_COUNT, "referenced_text_index_tsv": 1},
    "registration_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "scenario_city_init_table": {"scenario_city_init_tsv": 6, "scenario_initial_state_summary": 6},
    "scenario_force_init_table": {"scenario_force_init_tsv": 6, "scenario_initial_state_summary": 6},
    "scenario_header_table": {"scenario_header_tsv": 1},
    "scenario_officer_runtime_a_table": {"scenario_officer_runtime_a_tsv": 6, "scenario_initial_state_summary": 6},
    "search_area_city_table": {"search_area_city_table_tsv": 1},
    "shared_confirm_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
    "static_city_table": {"static_city_table_tsv": 1},
    "strategy_message_text": {"text_window_txt": 19, "text_window_decoded_index": 1},
}


EXPECTED_KIND_COUNTS = {
    "asset_pack_readme": 1,
    "audio_common_readme": 1,
    "audio_midi": 63,
    "audio_gba_m4a_native_readme": 1,
    "audio_gba_m4a_song_header_native": 63,
    "audio_gba_m4a_track_native": 234,
    "audio_gba_m4a_tone_bank_native": 2,
    "audio_gba_m4a_wave_sample": 72,
    "audio_pcm8_signed_sample": 72,
    "audio_sample_summary": 72,
    "audio_wav": 72,
    "audio_song_index_tsv": 1,
    "audio_sample_index_tsv": 1,
    "audio_tone_bank_index_tsv": 1,
    "audio_tone_bank_voice_index_tsv": 1,
    "data_readme": 1,
    "font_readme": 1,
    "graphics_readme": 1,
    "text_readme": 1,
    "profile_name_index_tsv": 1,
    "static_city_table_tsv": 1,
    "scenario_header_tsv": 1,
    "battle_terrain_cost_table_tsv": 1,
    "battle_fixed_deployment_template_tsv": 1,
    "global_runtime_02013500_template_tsv": 1,
    "battle_non_naval_mirror_template_tsv": 1,
    "battle_resource_offset_table_tsv": 1,
    "battle_template_payload_summary_tsv": 1,
    "battle_template_payload_bytes_tsv": 1,
    "battle_resource_compressed_stream": BATTLE_RESOURCE_COUNT,
    "battle_resource_tilemap_tile_index_pgm": 1,
    "battle_resource_tilemap_tile_index_bmp": 1,
    "battle_resource_tilemap_tile_index_png": 1,
    "battle_resource_tilemap_palette_bank_pgm": 1,
    "battle_resource_tilemap_palette_bank_bmp": 1,
    "battle_resource_tilemap_palette_bank_png": 1,
    "battle_resource_tilemap_render_pgm": 1,
    "battle_resource_tilemap_render_bmp": 1,
    "battle_resource_tilemap_render_png": 1,
    "battle_resource_tilemap_render_x4_pgm": 1,
    "battle_resource_tilemap_render_x4_bmp": 1,
    "battle_resource_tilemap_render_x4_png": 1,
    "battle_resource_tilesheet_x4_pgm": 35,
    "battle_resource_tilesheet_x4_bmp": 35,
    "battle_resource_tilesheet_x4_png": 35,
    "battle_resource_tilesheet_palette_bmp": 1,
    "battle_resource_tilesheet_palette_png": 1,
    "battle_resource_command_label_atlas_contact_sheet_pgm": 1,
    "battle_resource_command_label_atlas_contact_sheet_bmp": 1,
    "battle_resource_command_label_atlas_contact_sheet_png": 1,
    "battle_resource_command_label_atlas_contact_sheet_x4_pgm": 1,
    "battle_resource_command_label_atlas_contact_sheet_x4_bmp": 1,
    "battle_resource_command_label_atlas_contact_sheet_x4_png": 1,
    "battle_resource_tilesheet_contact_sheet_pgm": 1,
    "battle_resource_tilesheet_contact_sheet_bmp": 1,
    "battle_resource_tilesheet_contact_sheet_png": 1,
    "battle_resource_contact_sheet_index": 1,
    "battle_terrain_resource_offset_table_tsv": 1,
    "battle_terrain_resource_compressed_stream": BATTLE_TERRAIN_RESOURCE_COUNT,
    "battle_terrain_resource_grid_pgm": 184,
    "battle_terrain_resource_grid_bmp": 184,
    "battle_terrain_resource_grid_png": 184,
    "battle_terrain_resource_grid_x4_pgm": 184,
    "battle_terrain_resource_grid_x4_bmp": 184,
    "battle_terrain_resource_grid_x4_png": 184,
    "battle_terrain_resource_background_pgm": 88,
    "battle_terrain_resource_background_bmp": 88,
    "battle_terrain_resource_background_png": 88,
    "battle_terrain_resource_background_x4_pgm": 88,
    "battle_terrain_resource_background_x4_bmp": 88,
    "battle_terrain_resource_background_x4_png": 88,
    "battle_terrain_resource_grid_contact_sheet_pgm": 1,
    "battle_terrain_resource_grid_contact_sheet_bmp": 1,
    "battle_terrain_resource_grid_contact_sheet_png": 1,
    "battle_terrain_resource_background_contact_sheet_pgm": 1,
    "battle_terrain_resource_background_contact_sheet_bmp": 1,
    "battle_terrain_resource_background_contact_sheet_png": 1,
    "battle_terrain_resource_contact_sheet_index": 1,
    "battle_terrain_resource_index": 1,
    "search_area_city_table_tsv": 1,
    "scenario_city_init_tsv": 6,
    "scenario_force_init_tsv": 6,
    "scenario_officer_runtime_a_tsv": 6,
    "battle_background_png": 131,
    "battle_background_x4_pgm": 131,
    "battle_background_x4_bmp": 131,
    "battle_background_x4_png": 131,
    "battle_background_contact_sheet_pgm": 1,
    "battle_background_contact_sheet_bmp": 1,
    "battle_background_contact_sheet_png": 1,
    "battle_background_contact_sheet_index": 1,
    "battle_command_label_png": 30,
    "battle_command_label_x4_pgm": 30,
    "battle_command_label_x4_bmp": 30,
    "battle_command_label_x4_png": 30,
    "battle_command_label_contact_sheet_png": 1,
    "battle_numeric_glyph_png": 22,
    "battle_numeric_glyph_x4_pgm": 20,
    "battle_numeric_glyph_x4_bmp": 20,
    "battle_numeric_glyph_x4_png": 20,
    "battle_numeric_glyph_contact_sheet_pgm": 4,
    "battle_numeric_glyph_contact_sheet_bmp": 4,
    "battle_numeric_glyph_contact_sheet_png": 4,
    "battle_terrain_raw_layer_png": 147,
    "battle_terrain_low_layer_png": 147,
    "battle_terrain_high_layer_png": 147,
    "battle_terrain_raw_layer_x4_pgm": 147,
    "battle_terrain_raw_layer_x4_bmp": 147,
    "battle_terrain_raw_layer_x4_png": 147,
    "battle_terrain_low_layer_x4_pgm": 147,
    "battle_terrain_low_layer_x4_bmp": 147,
    "battle_terrain_low_layer_x4_png": 147,
    "battle_terrain_high_layer_x4_pgm": 147,
    "battle_terrain_high_layer_x4_bmp": 147,
    "battle_terrain_high_layer_x4_png": 147,
    "battle_visual_layer_pgm": 16,
    "battle_visual_layer_bmp": 16,
    "battle_visual_layer_png": 16,
    "battle_visual_layer_x4_pgm": 16,
    "battle_visual_layer_x4_bmp": 16,
    "battle_visual_layer_x4_png": 16,
    "battle_visual_layer_contact_sheet_pgm": 1,
    "battle_visual_layer_contact_sheet_bmp": 1,
    "battle_visual_layer_contact_sheet_png": 1,
    "battle_terrain_raw_layer_contact_sheet_pgm": 2,
    "battle_terrain_raw_layer_contact_sheet_bmp": 2,
    "battle_terrain_raw_layer_contact_sheet_png": 2,
    "battle_terrain_low_layer_contact_sheet_pgm": 2,
    "battle_terrain_low_layer_contact_sheet_bmp": 2,
    "battle_terrain_low_layer_contact_sheet_png": 2,
    "battle_terrain_high_layer_contact_sheet_pgm": 2,
    "battle_terrain_high_layer_contact_sheet_bmp": 2,
    "battle_terrain_high_layer_contact_sheet_png": 2,
    "battle_terrain_layer_contact_sheet_index": 1,
    "main_text_glyph_table_4bpp": 1,
    "main_text_glyph_code_table": 1,
    "main_text_glyph_4bpp": 1997,
    "main_text_glyph_pgm": 1997,
    "main_text_glyph_bmp": 1997,
    "main_text_glyph_png": 1997,
    "main_text_glyph_x4_pgm": 1996,
    "main_text_glyph_x4_bmp": 1996,
    "main_text_glyph_x4_png": 1996,
    "main_text_glyph_contact_sheet_pgm": 2,
    "main_text_glyph_contact_sheet_bmp": 2,
    "main_text_glyph_contact_sheet_png": 2,
    "main_text_glyph_index": 1,
    "main_text_glyph_index_tsv": 1,
    "city_info_tilesheet_palette_png": 76,
    "city_info_tilesheet_palette_x4_bmp": 76,
    "city_info_tilesheet_palette_x4_png": 76,
    "city_info_pointer_table": 1,
    "city_info_contact_sheet_bmp": 2,
    "city_info_contact_sheet_png": 2,
    "face_portrait_png": 592,
    "face_portrait_x4_pgm": 591,
    "face_portrait_x4_bmp": 591,
    "face_portrait_x4_png": 591,
    "face_portrait_contact_sheet_bmp": 2,
    "face_portrait_contact_sheet_png": 2,
    "native_direct_memcpy_tile_load_png": 18,
    "native_direct_memcpy_tile_load_x4_pgm": 18,
    "native_direct_memcpy_tile_load_x4_bmp": 18,
    "native_direct_memcpy_tile_load_x4_png": 18,
    "native_direct_memcpy_tile_load_palette_png": 38,
    "native_direct_memcpy_tile_load_palette_x4_bmp": 38,
    "native_direct_memcpy_tile_load_palette_x4_png": 38,
    "native_direct_memcpy_ascii_txt": 1,
    "native_direct_memcpy_u8_matrix_tsv": 1,
    "native_direct_memcpy_u8_matrix_pgm": 1,
    "native_direct_memcpy_u8_matrix_bmp": 1,
    "native_direct_memcpy_u8_matrix_png": 1,
    "native_direct_memcpy_u8_matrix_x4_pgm": 1,
    "native_direct_memcpy_u8_matrix_x4_bmp": 1,
    "native_direct_memcpy_u8_matrix_x4_png": 1,
    "native_direct_memcpy_u16le_table_tsv": 2,
    "native_direct_tile_load_png": 34,
    "native_direct_tile_load_x4_pgm": 32,
    "native_direct_tile_load_x4_bmp": 32,
    "native_direct_tile_load_x4_png": 32,
    "native_direct_tile_load_palette_png": 50,
    "native_direct_tile_load_palette_x4_bmp": 49,
    "native_direct_tile_load_palette_x4_png": 49,
    "native_pointer_table_partial_tilemap_pgm": 2,
    "native_pointer_table_partial_tilemap_palette_bmp": 6,
    "native_pointer_table_partial_tilemap_palette_png": 6,
    "native_pointer_table_partial_tilemap_palette_x4_bmp": 6,
    "native_pointer_table_partial_tilemap_palette_x4_png": 6,
    "native_pointer_table_partial_tilemap_tile_index_pgm": 2,
    "native_pointer_table_partial_tilemap_tile_index_bmp": 2,
    "native_pointer_table_partial_tilemap_tile_index_png": 2,
    "native_pointer_table_partial_tilemap_palette_bank_pgm": 2,
    "native_pointer_table_partial_tilemap_palette_bank_bmp": 2,
    "native_pointer_table_partial_tilemap_palette_bank_png": 2,
    "native_pointer_table_screen_png": 195,
    "native_pointer_table_explicit_screen_pgm": 24,
    "native_pointer_table_explicit_screen_bmp": 24,
    "native_pointer_table_explicit_screen_png": 24,
    "native_pointer_table_explicit_screen_x4_bmp": 16,
    "native_pointer_table_explicit_screen_x4_png": 16,
    "native_pointer_table_explicit_tilemap_tile_index_pgm": 18,
    "native_pointer_table_explicit_tilemap_tile_index_bmp": 18,
    "native_pointer_table_explicit_tilemap_tile_index_png": 18,
    "native_pointer_table_explicit_tilemap_palette_bank_pgm": 18,
    "native_pointer_table_explicit_tilemap_palette_bank_bmp": 18,
    "native_pointer_table_explicit_tilemap_palette_bank_png": 18,
    "native_pointer_table_small_tilemap_tile_index_pgm": 24,
    "native_pointer_table_small_tilemap_tile_index_bmp": 24,
    "native_pointer_table_small_tilemap_tile_index_png": 24,
    "native_pointer_table_small_tilemap_palette_bank_pgm": 24,
    "native_pointer_table_small_tilemap_palette_bank_bmp": 24,
    "native_pointer_table_small_tilemap_palette_bank_png": 24,
    "native_pointer_table_tilemap_tile_index_pgm": 71,
    "native_pointer_table_tilemap_tile_index_bmp": 71,
    "native_pointer_table_tilemap_tile_index_png": 71,
    "native_pointer_table_tilemap_palette_bank_pgm": 71,
    "native_pointer_table_tilemap_palette_bank_bmp": 71,
    "native_pointer_table_tilemap_palette_bank_png": 71,
    "native_pointer_table_tilesheet_png": 108,
    "native_pointer_table_tilesheet_x4_pgm": 52,
    "native_pointer_table_tilesheet_x4_bmp": 52,
    "native_pointer_table_tilesheet_x4_png": 52,
    "native_pointer_table_tilesheet_palette_png": 122,
    "native_pointer_table_tilesheet_palette_x4_bmp": 73,
    "native_pointer_table_tilesheet_palette_x4_png": 73,
    "native_tilemap_copy_bgmap": 15,
    "native_tilemap_copy_json": 15,
    "native_tilemap_copy_index": 1,
    "native_tilemap_copy_tile_index_pgm": 15,
    "native_tilemap_copy_tile_index_bmp": 15,
    "native_tilemap_copy_tile_index_png": 15,
    "native_tilemap_copy_palette_bank_pgm": 15,
    "native_tilemap_copy_palette_bank_bmp": 15,
    "native_tilemap_copy_palette_bank_png": 15,
    "native_tilemap_copy_tile_source_4bpp": 4,
    "native_tilemap_copy_tile_source_pgm": 4,
    "native_tilemap_copy_tile_source_bmp": 4,
    "native_tilemap_copy_tile_source_png": 4,
    "native_tilemap_copy_tile_source_x4_pgm": 4,
    "native_tilemap_copy_tile_source_x4_bmp": 4,
    "native_tilemap_copy_tile_source_x4_png": 4,
    "native_tilemap_copy_render_pgm": 4,
    "native_tilemap_copy_render_bmp": 4,
    "native_tilemap_copy_render_png": 4,
    "native_embedded_4bpp_resource_x4_pgm": 24,
    "native_embedded_4bpp_resource_x4_bmp": 24,
    "native_embedded_4bpp_resource_x4_png": 24,
    "native_embedded_4bpp_contact_sheet_bmp": 1,
    "native_embedded_4bpp_contact_sheet_png": 1,
    "referenced_rom_pointer_table": 17,
    "referenced_rom_pointer_table_json": 17,
    "referenced_rom_pointer_table_index_json": 1,
    "referenced_rom_pointer_table_target_raw": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
    "referenced_rom_pointer_table_target_u8_tsv": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
    "referenced_rom_pointer_table_target_u16le_tsv": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
    "referenced_rom_pointer_table_target_u32le_tsv": REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT,
    "referenced_rom_pointer_table_target_index": 1,
    "referenced_4bpp_pointer_table": 1,
    "referenced_4bpp_resource": 152,
    "referenced_4bpp_resource_pgm": 152,
    "referenced_4bpp_resource_bmp": 152,
    "referenced_4bpp_resource_png": 152,
    "referenced_4bpp_resource_x4_pgm": 151,
    "referenced_4bpp_resource_x4_bmp": 151,
    "referenced_4bpp_resource_x4_png": 151,
    "referenced_4bpp_resource_palette_bmp": 3,
    "referenced_4bpp_resource_palette_png": 3,
    "referenced_4bpp_resource_palette_x4_bmp": 1,
    "referenced_4bpp_resource_palette_x4_png": 1,
    "referenced_4bpp_resource_contact_sheet_pgm": 1,
    "referenced_4bpp_resource_contact_sheet_bmp": 1,
    "referenced_4bpp_resource_contact_sheet_png": 1,
    "referenced_4bpp_resource_contact_sheet_x2_pgm": 1,
    "referenced_4bpp_resource_contact_sheet_x2_bmp": 1,
    "referenced_4bpp_resource_contact_sheet_x2_png": 1,
    "referenced_4bpp_resource_index": 1,
    "referenced_battle_4bpp_pointer_table": 1,
    "referenced_battle_4bpp_palette_bgr555": 1,
    "referenced_battle_4bpp_palette_json": 1,
    "referenced_battle_4bpp_palette_swatch_pgm": 1,
    "referenced_battle_4bpp_palette_swatch_bmp": 1,
    "referenced_battle_4bpp_palette_swatch_png": 1,
    "referenced_battle_4bpp_resource": 10,
    "referenced_battle_4bpp_resource_pgm": 10,
    "referenced_battle_4bpp_resource_bmp": 10,
    "referenced_battle_4bpp_resource_png": 10,
    "referenced_battle_4bpp_resource_x4_pgm": 9,
    "referenced_battle_4bpp_resource_x4_bmp": 9,
    "referenced_battle_4bpp_resource_x4_png": 9,
    "referenced_battle_4bpp_resource_palette_bmp": 20,
    "referenced_battle_4bpp_resource_palette_png": 20,
    "referenced_battle_4bpp_resource_palette_x4_bmp": 18,
    "referenced_battle_4bpp_resource_palette_x4_png": 18,
    "referenced_battle_4bpp_contact_sheet_bmp": 1,
    "referenced_battle_4bpp_contact_sheet_png": 1,
    "referenced_battle_4bpp_resource_index": 1,
    "referenced_bgr555_palette_bgr555": 41,
    "referenced_bgr555_palette_json": 41,
    "referenced_bgr555_palette_swatch_pgm": 41,
    "referenced_bgr555_palette_swatch_bmp": 41,
    "referenced_bgr555_palette_swatch_png": 41,
    "referenced_bgr555_palette_index": 1,
    "referenced_bgr555_palette_container_pointer_table": 1,
    "referenced_bgr555_palette_container_palette_bgr555": 17,
    "referenced_bgr555_palette_container_palette_json": 17,
    "referenced_bgr555_palette_container_palette_swatch_pgm": 17,
    "referenced_bgr555_palette_container_palette_swatch_bmp": 17,
    "referenced_bgr555_palette_container_palette_swatch_png": 17,
    "referenced_bgr555_palette_container_index": 1,
    "referenced_bgr555_palette_container_master_index": 1,
    "referenced_bgr555_pointer_table": 1,
    "referenced_bgr555_pointer_table_palette_bgr555": 5,
    "referenced_bgr555_pointer_table_palette_json": 5,
    "referenced_bgr555_pointer_table_palette_swatch_pgm": 5,
    "referenced_bgr555_pointer_table_palette_swatch_bmp": 5,
    "referenced_bgr555_pointer_table_palette_swatch_png": 5,
    "referenced_bgr555_pointer_table_index": 1,
    "referenced_bgr555_pointer_table_master_index": 1,
    "referenced_bgr555_variable_pointer_table": 2,
    "referenced_bgr555_variable_pointer_table_palette_bgr555": 77,
    "referenced_bgr555_variable_pointer_table_palette_json": 77,
    "referenced_bgr555_variable_pointer_table_palette_swatch_pgm": 77,
    "referenced_bgr555_variable_pointer_table_palette_swatch_bmp": 77,
    "referenced_bgr555_variable_pointer_table_palette_swatch_png": 77,
    "referenced_bgr555_variable_pointer_table_index": 2,
    "referenced_bgr555_variable_pointer_table_master_index": 1,
    "referenced_data_candidate_raw": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
    "referenced_data_candidate_u8_tsv": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
    "referenced_data_candidate_u16le_tsv": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
    "referenced_data_candidate_u32le_tsv": REFERENCED_DATA_CANDIDATE_RANGE_COUNT,
    "referenced_data_candidate_index": 1,
    "referenced_data_pointer_table": REFERENCED_DATA_POINTER_TABLE_COUNT,
    "referenced_data_pointer_table_json": REFERENCED_DATA_POINTER_TABLE_COUNT,
    "referenced_data_pointer_table_index_json": 1,
    "referenced_data_pointer_table_target_raw": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
    "referenced_data_pointer_table_target_u8_tsv": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
    "referenced_data_pointer_table_target_u16le_tsv": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
    "referenced_data_pointer_table_target_u32le_tsv": REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT,
    "referenced_data_pointer_table_target_index": 1,
    "referenced_text_raw": REFERENCED_TEXT_COUNT,
    "referenced_text_txt": REFERENCED_TEXT_COUNT,
    "referenced_text_index_json": 1,
    "referenced_text_index_tsv": 1,
    "referenced_text_pointer_table": 92,
    "referenced_text_pointer_table_json": 92,
    "referenced_text_pointer_table_index_json": 1,
    "text_window_txt": 19,
    "text_window_u16_tsv": 1,
    "text_window_code_u16_tsv": 8,
    "text_window_raw_byte_tsv": 2,
    "font_window_code_u16_tsv": 4,
}


EXPECTED_IMAGE_SIZES = {
    "graphics/battle_command_labels/atlas_contact.png": (120, 144),
    "graphics/battle_command_labels/label_00_x4.png": (96, 96),
    "graphics/battle_resources/tile_sheets_contact.png": (1024, 1360),
    "graphics/battle_resources/command_label_atlas/resource_21_labels_contact.png": (120, 144),
    "graphics/battle_resources/command_label_atlas/resource_21_labels_contact_x4.png": (480, 576),
    "graphics/battle_resources/tile_sheets/resource_07_x4.png": (512, 32),
    "graphics/battle_resources/tile_sheets/resource_20_x4.png": (512, 64),
    "graphics/battle_resources/tile_sheets/resource_21_battle_setup_obj_palette_0x1a0.png": (128, 136),
    "graphics/battle_resources/tilemaps/resource_25_from_resource_21_obj_palette_0x1a0.png": (80, 48),
    "graphics/battle_resources/tilemaps/resource_25_from_resource_21_obj_palette_0x1a0_x4.png": (320, 192),
    "graphics/battle_backgrounds/compact/bg_m2B_mode0_visual_layer.png": (160, 88),
    "graphics/battle_backgrounds/direct/bg_m58_mode1_visual_layer.png": (160, 88),
    "graphics/battle_backgrounds/contact_sheet_full_backgrounds.png": (960, 968),
    "graphics/battle_backgrounds/contact_sheet_visual_layers.png": (640, 352),
    "graphics/battle_resources/tilemaps/resource_25_tile_indices.png": (80, 48),
    "graphics/battle_resources/tilemaps/resource_25_palette_banks.png": (80, 48),
    "graphics/battle_terrain_layers/compact/m00_mode0_raw.png": (160, 88),
    "graphics/battle_terrain_layers/direct/m00_mode1_raw.png": (160, 88),
    "graphics/battle_terrain_layers/compact/contact_sheet_raw.png": (1280, 616),
    "graphics/battle_terrain_layers/compact/contact_sheet_low.png": (1280, 616),
    "graphics/battle_terrain_layers/compact/contact_sheet_high.png": (1280, 616),
    "graphics/battle_terrain_layers/direct/contact_sheet_raw.png": (1280, 1056),
    "graphics/battle_terrain_layers/direct/contact_sheet_low.png": (1280, 1056),
    "graphics/battle_terrain_layers/direct/contact_sheet_high.png": (1280, 1056),
    "graphics/battle_terrain_resources/resource_000_grid.png": (160, 88),
    "graphics/battle_terrain_resources/resource_0B0_background.png": (80, 88),
    "graphics/battle_terrain_resources/contact_sheet_grids.png": (1280, 2024),
    "graphics/battle_terrain_resources/contact_sheet_backgrounds.png": (880, 704),
    "graphics/city_info/tile_sheets/resource_00_page_00_palette_00.png": (256, 32),
    "graphics/city_info/tile_sheets/resource_00_page_00_palette_00_x4.png": (1024, 128),
    "graphics/city_info/tile_sheets/resource_06_palette_00_x4.png": (512, 64),
    "graphics/city_info/tile_sheets/resource_09_palette_00_x4.png": (512, 32),
    "graphics/city_info/contact_sheet.png": (4864, 128),
    "graphics/city_info/contact_sheet_x2.png": (9728, 256),
    "graphics/face_portraits/images/face_243.png": (40, 48),
    "graphics/face_portraits/images/face_243_x4.png": (160, 192),
    "graphics/face_portraits/contact_sheet.png": (1280, 912),
    "graphics/face_portraits/contact_sheet_x2.png": (2560, 1824),
    "graphics/native_direct_loads/memcpy/src_081E2E40_count_042.png": (96, 112),
    "graphics/native_direct_loads/memcpy/src_0827F7E8_count_032_x4.png": (512, 32),
    "graphics/native_direct_loads/memcpy/src_0827F7E8_count_032_battle_numeric_glyph_palette_window_00.png": (128, 8),
    "graphics/native_direct_loads/memcpy/src_0827F7E8_count_032_battle_numeric_glyph_palette_window_00_x4.png": (512, 32),
    "graphics/native_direct_loads/memcpy/src_0826D2C0_count_128_city_info_palette_00.png": (128, 8),
    "graphics/native_direct_loads/memcpy/src_0826D2C0_count_128_city_info_palette_00_x4.png": (512, 32),
    "graphics/native_direct_loads/palette/src_0827DCE8_count_032.swatch.png": (256, 32),
    "graphics/native_direct_loads/tile/src_0823AD70_count_072_tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00.png": (128, 40),
    "graphics/native_direct_loads/tile/src_0823AD70_count_072_tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00_x4.png": (512, 160),
    "graphics/native_direct_loads/tile/src_0823F348_count_016.png": (128, 8),
    "graphics/native_direct_loads/tile/src_0823F348_count_016_x4.png": (512, 32),
    "graphics/native_direct_loads/tile/src_0823F348_count_016_adjacent_palette_0823f328.png": (128, 8),
    "graphics/native_direct_loads/tile/src_0823F348_count_016_adjacent_palette_0823f328_x4.png": (512, 32),
    "graphics/native_direct_loads/tile/src_0826512C_count_009_native_tile_table_0826524c_palette_08265260.png": (128, 8),
    "graphics/native_direct_loads/tile/src_0826512C_count_009_native_tile_table_0826524c_palette_08265260_x4.png": (512, 32),
    "graphics/native_direct_loads/tile/src_0827C0E4_count_224_adjacent_palette_0827c0c4.png": (128, 112),
    "graphics/native_direct_loads/tile/src_0827DD94_count_027_adjacent_palette_0827dd54_window_00.png": (128, 16),
    "graphics/native_direct_loads/tile/src_0827DD94_count_027_adjacent_palette_0827dd54_window_00_x4.png": (512, 64),
    "graphics/native_direct_loads/tile/src_0827DD94_count_027_adjacent_palette_0827dd54_window_01.png": (128, 16),
    "graphics/native_direct_loads/tile/src_0827DD94_count_027_adjacent_palette_0827dd54_window_01_x4.png": (512, 64),
    "graphics/native_direct_loads/tile/src_0827E5F8_count_025_x4.png": (160, 160),
    "graphics/native_direct_loads/tile/src_0827EC38_count_064.png": (128, 32),
    "graphics/native_direct_loads/tile/src_0827EC38_count_064_x4.png": (512, 128),
    "graphics/native_display/embedded_4bpp_08281608/resources/resource_00.png": (40, 40),
    "graphics/native_display/embedded_4bpp_08281608/resources/resource_00_x4.png": (160, 160),
    "graphics/native_display/embedded_4bpp_08281608/contact_sheet.png": (200, 200),
    "graphics/native_display/native_bg_table_082829bc/tile_sheets/resource_00.png": (128, 256),
    "graphics/native_display/native_bg_table_082829bc/screens/pair_00_palette_08281fbc_slot_00.png": (240, 160),
    "graphics/native_display/native_bg_table_0823bb00/screens_explicit/pair_06_map_07_4bpp_30x20_palette_0823bb20.png": (240, 160),
    "graphics/native_display/native_bg_table_0823bb00/tile_sheets/resource_06_palette_0823bb20.png": (128, 40),
    "graphics/native_display/native_bg_table_0823bb00/tilemaps/resource_01_tile_indices.png": (240, 160),
    "graphics/native_display/native_bg_table_082829bc/tilemaps/resource_01_palette_banks.png": (240, 160),
    "graphics/native_display/native_bg_table_08285430/tilemaps/resource_01_tile_indices.png": (240, 160),
    "graphics/native_display/native_bg_table_08285430/tilemaps/resource_07_tile_indices.png": (240, 280),
    "graphics/native_display/native_bg_table_08285430/tilemaps/resource_35_tile_indices.png": (120, 48),
    "graphics/native_display/native_bg_table_08285430/tilemaps/resource_65_tile_indices.png": (72, 40),
    "graphics/native_display/native_bg_table_08285430/screens_explicit/pair_06_map_07_8bpp_30x35_palette_0828555c.png": (240, 280),
    "graphics/native_display/native_bg_table_08285430/screens_explicit/pair_34_map_35_4bpp_15x6_palette_0828555c.png": (120, 48),
    "graphics/native_display/native_bg_table_08285430/screens_explicit/pair_34_map_35_4bpp_15x6_palette_0828555c_x4.png": (480, 192),
    "graphics/native_display/native_bg_table_08285430/screens_explicit/pair_66_map_67_4bpp_9x5_palette_0828555c.png": (72, 40),
    "graphics/native_display/native_bg_table_08285430/screens_explicit/pair_66_map_67_4bpp_9x5_palette_0828555c_x4.png": (288, 160),
    "graphics/native_display/native_bg_table_08285430/tile_sheets/resource_04.png": (128, 32),
    "graphics/native_display/native_bg_table_08285430/tile_sheets/resource_04_x4.png": (512, 128),
    "graphics/native_display/native_tile_table_0826524c/tilemaps/resource_01_tile_indices.png": (160, 48),
    "graphics/native_display/native_tile_table_0826524c/tilemaps/resource_03_palette_banks.png": (240, 48),
    "graphics/native_display/native_tile_table_0826524c/display_maps/resource_00_map_01_palette_08265260.png": (160, 48),
    "graphics/native_display/native_tile_table_0826524c/display_maps/resource_00_map_01_palette_08265260_x4.png": (640, 192),
    "graphics/native_display/native_tile_table_0826524c/display_maps/resource_02_map_03_palette_08265260.png": (240, 48),
    "graphics/native_display/native_tile_table_0826524c/display_maps/resource_02_map_03_palette_08265260_x4.png": (960, 192),
    "graphics/native_display/native_tile_table_08263714/tile_sheets/resource_08.png": (256, 32),
    "graphics/native_display/native_tile_table_08263714/tile_sheets/resource_08_x4.png": (1024, 128),
    "graphics/native_display/native_tile_table_08263714/tile_sheets/resource_08_palette_082637b4_x4.png": (1024, 128),
    "graphics/native_display/native_tile_table_08263714/tile_sheets/resource_09.png": (256, 32),
    "graphics/native_display/native_tile_table_08263714/tile_sheets/resource_10_x4.png": (512, 64),
    "graphics/native_display/native_tile_table_08263714/tilemaps/resource_11_tile_indices.png": (80, 56),
    "graphics/native_display/native_tile_table_08263714/tilemaps/resource_13_palette_banks.png": (160, 56),
    "graphics/native_direct_loads/tile/src_08261714_count_128.png": (256, 32),
    "graphics/native_direct_loads/tile/src_08262714_count_128.png": (256, 32),
    "graphics/native_tilemap_copies/maps/map_001_src_0822B940_30x20_tile_indices.png": (240, 160),
    "graphics/native_tilemap_copies/maps/map_008_src_08272434_128x96_tile_indices.png": (1024, 768),
    "graphics/native_tilemap_copies/rendered/src_0822B940_chr_0822A680.png": (240, 160),
    "graphics/native_tilemap_copies/rendered/src_0823B650_chr_0823AD70.png": (240, 160),
    "graphics/native_tilemap_copies/rendered/src_08247188_chr_08246E68.png": (240, 160),
    "graphics/native_tilemap_copies/rendered/src_08248608_chr_08247F68.png": (152, 144),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_000_src_0823F348.png": (128, 8),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_000_src_0823F348_x4.png": (512, 32),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_000_src_0823F348_adjacent_palette_0823f328.png": (128, 8),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_000_src_0823F348_adjacent_palette_0823f328_x4.png": (512, 32),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_014_src_08242A48.png": (128, 32),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_014_src_08242A48_x4.png": (512, 128),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_036_src_083BAF5C.png": (128, 8),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_036_src_083BAF5C_x4.png": (512, 32),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_151_src_083C1D5C.png": (128, 128),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_151_src_083C1D5C_battle_palette_window_00.png": (128, 128),
    "graphics/referenced_4bpp_pointer_table_08246c08/resources/resource_151_src_083C1D5C_battle_palette_window_01.png": (128, 128),
    "graphics/referenced_4bpp_pointer_table_08246c08/contact_sheet.png": (2048, 1280),
    "graphics/referenced_4bpp_pointer_table_08246c08/contact_sheet_x2.png": (4096, 2560),
    "graphics/referenced_battle_4bpp_table_0827dd28/resources/resource_00_src_083C1D5C_palette_window_00.png": (128, 128),
    "graphics/referenced_battle_4bpp_table_0827dd28/resources/resource_01_src_083C3D5C_palette_window_00.png": (128, 72),
    "graphics/referenced_battle_4bpp_table_0827dd28/resources/resource_05_src_083C775C_x4.png": (512, 96),
    "graphics/referenced_battle_4bpp_table_0827dd28/resources/resource_05_src_083C775C_palette_window_00_x4.png": (512, 96),
    "graphics/referenced_battle_4bpp_table_0827dd28/resources/resource_09_src_083CA55C_palette_window_00.png": (128, 88),
    "graphics/referenced_battle_4bpp_table_0827dd28/contact_sheet.png": (1280, 256),
    "graphics/referenced_bgr555_palette_containers/referenced_palette_container_0827a034/palette_00_src_0827A03C_colors_064.swatch.png": (256, 64),
    "graphics/referenced_bgr555_palettes/palette_000_src_0827FDC8.swatch.png": (256, 96),
    "graphics/referenced_bgr555_palettes/palette_001_src_0827FEE8.swatch.png": (256, 64),
    "graphics/referenced_bgr555_palettes/palette_006_src_082801A8.swatch.png": (256, 256),
    "graphics/referenced_bgr555_palettes/palette_012_src_08280948.swatch.png": (256, 112),
    "graphics/referenced_bgr555_palettes/palette_013_src_08280B48.swatch.png": (256, 192),
    "graphics/referenced_bgr555_pointer_tables/referenced_palette_table_081f7b10/palette_00_src_0828166C.swatch.png": (256, 128),
    "graphics/referenced_bgr555_pointer_tables/referenced_palette_table_081f7b10/palette_04_src_08281A6C.swatch.png": (256, 128),
    "graphics/referenced_bgr555_variable_pointer_tables/referenced_palette_table_081e24a4/palette_00_src_082857FC_colors_240.swatch.png": (256, 240),
    "graphics/referenced_bgr555_variable_pointer_tables/referenced_palette_table_081e24a4/palette_06_src_0828555C_colors_016.swatch.png": (256, 16),
    "graphics/referenced_bgr555_variable_pointer_tables/referenced_palette_table_081f77d8/palette_00_src_08282A10_colors_256.swatch.png": (256, 256),
    "graphics/referenced_bgr555_variable_pointer_tables/referenced_palette_table_081f77d8/palette_03_src_08282C50_colors_240.swatch.png": (256, 240),
    "graphics/referenced_bgr555_variable_pointer_tables/referenced_palette_table_081f77d8/palette_32_src_08285390_colors_016.swatch.png": (256, 16),
    "font/main_text_glyphs/glyphs/glyph_0000_code_8140.png": (8, 8),
    "font/main_text_glyphs/glyphs/glyph_1000_code_9041.png": (8, 8),
    "font/main_text_glyphs/glyphs/glyph_1000_code_9041_x4.png": (32, 32),
    "font/main_text_glyphs/contact_sheet.png": (256, 504),
    "font/main_text_glyphs/contact_sheet_x4.png": (1024, 2016),
    "font/battle_numeric_glyphs/contact_palette_window_00.png": (88, 8),
    "font/battle_numeric_glyphs/contact_palette_window_00_x4.png": (352, 32),
    "font/battle_numeric_glyphs/glyph_00_src_0827F7E8_palette_window_00.png": (8, 8),
    "font/battle_numeric_glyphs/glyph_00_src_0827F7E8_palette_window_00_x4.png": (32, 32),
}

EXPECTED_VISUAL_VARIETY = {
    "font/main_text_glyphs/contact_sheet.png": 2,
    "font/main_text_glyphs/contact_sheet_x4.png": 2,
    "graphics/battle_command_labels/atlas_contact.png": 2,
    "graphics/battle_backgrounds/contact_sheet_full_backgrounds.png": 8,
    "graphics/battle_terrain_resources/contact_sheet_grids.png": 4,
    "graphics/city_info/tile_sheets/resource_00_page_00_palette_00.png": 2,
    "graphics/city_info/contact_sheet.png": 8,
    "graphics/face_portraits/contact_sheet.png": 8,
    "graphics/native_display/embedded_4bpp_08281608/contact_sheet.png": 4,
    "graphics/referenced_4bpp_pointer_table_08246c08/contact_sheet.png": 2,
}

ALLOWED_SINGLE_COLOR_IMAGE_PATTERNS = (
    "**/*_palette_banks.png",
    "font/battle_numeric_glyphs/glyph_04_src_0827F868_palette_window_*.png",
    "font/main_text_glyphs/glyphs/glyph_0000_code_8140.png",
    "graphics/face_portraits/images/face_591.png",
    "graphics/face_portraits/palettes/face_591.swatch.png",
    "graphics/native_direct_loads/palette/src_081F7910_count_128.swatch.png",
    "graphics/native_display/embedded_4bpp_08281608/palettes/resource_24.swatch.png",
    "graphics/native_display/embedded_4bpp_08281608/resources/resource_24.png",
    "graphics/native_display/native_bg_table_0823bb00/screens/pair_06_palette_0823bb60.png",
    "graphics/native_display/native_bg_table_0823bb00/screens/pair_06_palette_0823bb80.png",
    "graphics/native_direct_loads/palette/*_count_001.swatch.png",
    "graphics/native_direct_loads/tile/src_081F7158_count_001.png",
    "graphics/native_tilemap_copies/maps/map_000_src_081F9106_7x4_tile_indices.png",
)


def _load_manifest(asset_dir: Path) -> dict[str, Any]:
    return _local_files.pack_manifest(asset_dir)


def _png_size(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    if len(raw) < 24 or not raw.startswith(b"\x89PNG\r\n\x1A\n"):
        raise ValueError("missing PNG signature")
    return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")


def _bmp_size(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    if len(raw) < 26 or not raw.startswith(b"BM"):
        raise ValueError("missing BMP signature")
    return int.from_bytes(raw[18:22], "little", signed=True), abs(int.from_bytes(raw[22:26], "little", signed=True))


def _png_palette(path: Path) -> tuple[int, tuple[tuple[int, int, int], ...]]:
    raw = path.read_bytes()
    if len(raw) < 24 or not raw.startswith(b"\x89PNG\r\n\x1A\n"):
        raise ValueError("missing PNG signature")
    offset = 8
    color_type = -1
    palette: tuple[tuple[int, int, int], ...] = ()
    while offset + 8 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], "big")
        kind = raw[offset + 4:offset + 8]
        payload_start = offset + 8
        payload_stop = payload_start + size
        if payload_stop + 4 > len(raw):
            raise ValueError("truncated PNG chunk")
        payload = raw[payload_start:payload_stop]
        if kind == b"IHDR":
            if len(payload) != 13:
                raise ValueError("invalid IHDR size")
            color_type = int(payload[9])
        elif kind == b"PLTE":
            if len(payload) % 3:
                raise ValueError("invalid PLTE size")
            palette = tuple(
                (int(payload[i]), int(payload[i + 1]), int(payload[i + 2]))
                for i in range(0, len(payload), 3)
            )
        elif kind == b"IEND":
            break
        offset = payload_stop + 4
    return color_type, palette


def _paeth_predictor(left: int, up: int, upper_left: int) -> int:
    p = int(left) + int(up) - int(upper_left)
    pa = abs(p - int(left))
    pb = abs(p - int(up))
    pc = abs(p - int(upper_left))
    if pa <= pb and pa <= pc:
        return int(left)
    if pb <= pc:
        return int(up)
    return int(upper_left)


def _png_unique_pixel_count(path: Path, *, cap: int = 4096) -> int:
    raw = path.read_bytes()
    if len(raw) < 24 or not raw.startswith(b"\x89PNG\r\n\x1A\n"):
        raise ValueError("missing PNG signature")
    offset = 8
    width = height = bit_depth = color_type = -1
    palette: tuple[bytes, ...] = ()
    idat = bytearray()
    while offset + 8 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], "big")
        kind = raw[offset + 4:offset + 8]
        payload_start = offset + 8
        payload_stop = payload_start + size
        if payload_stop + 4 > len(raw):
            raise ValueError("truncated PNG chunk")
        payload = raw[payload_start:payload_stop]
        if kind == b"IHDR":
            if len(payload) != 13:
                raise ValueError("invalid IHDR size")
            width = int.from_bytes(payload[0:4], "big")
            height = int.from_bytes(payload[4:8], "big")
            bit_depth = int(payload[8])
            color_type = int(payload[9])
        elif kind == b"PLTE":
            if len(payload) % 3:
                raise ValueError("invalid PLTE size")
            palette = tuple(bytes(payload[i:i + 3]) for i in range(0, len(payload), 3))
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
        offset = payload_stop + 4
    if width <= 0 or height <= 0:
        raise ValueError("missing PNG IHDR")
    if bit_depth != 8 or color_type not in (0, 2, 3):
        raise ValueError(f"unsupported PNG format for visual audit: bit_depth={bit_depth} color_type={color_type}")
    bpp = 3 if color_type == 2 else 1
    row_len = width * bpp
    scanlines = zlib.decompress(bytes(idat))
    expected_len = height * (row_len + 1)
    if len(scanlines) != expected_len:
        raise ValueError(f"PNG scanline size mismatch: {len(scanlines)} != {expected_len}")
    previous = bytearray(row_len)
    unique: set[bytes] = set()
    pos = 0
    for _y in range(height):
        filter_type = int(scanlines[pos])
        pos += 1
        row = bytearray(scanlines[pos:pos + row_len])
        pos += row_len
        if filter_type == 1:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (int(row[i]) + int(left)) & 0xFF
        elif filter_type == 2:
            for i in range(row_len):
                row[i] = (int(row[i]) + int(previous[i])) & 0xFF
        elif filter_type == 3:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (int(row[i]) + ((int(left) + int(previous[i])) // 2)) & 0xFF
        elif filter_type == 4:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                up = previous[i]
                upper_left = previous[i - bpp] if i >= bpp else 0
                row[i] = (int(row[i]) + _paeth_predictor(left, up, upper_left)) & 0xFF
        elif filter_type != 0:
            raise ValueError(f"unsupported PNG filter type {filter_type}")
        for i in range(0, row_len, bpp):
            pixel = bytes(row[i:i + bpp])
            if color_type == 3:
                palette_index = int(pixel[0])
                if palette_index >= len(palette):
                    raise ValueError(f"PNG palette index out of range: {palette_index}")
                unique.add(palette[palette_index])
            else:
                unique.add(pixel)
            if len(unique) >= int(cap):
                return len(unique)
        previous = row
    return len(unique)


def _png_index_image(path: Path) -> tuple[tuple[int, ...], ...]:
    raw = path.read_bytes()
    if len(raw) < 24 or not raw.startswith(b"\x89PNG\r\n\x1A\n"):
        raise ValueError("missing PNG signature")
    offset = 8
    width = height = bit_depth = color_type = -1
    idat = bytearray()
    while offset + 8 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], "big")
        kind = raw[offset + 4:offset + 8]
        payload_start = offset + 8
        payload_stop = payload_start + size
        if payload_stop + 4 > len(raw):
            raise ValueError("truncated PNG chunk")
        payload = raw[payload_start:payload_stop]
        if kind == b"IHDR":
            if len(payload) != 13:
                raise ValueError("invalid IHDR size")
            width = int.from_bytes(payload[0:4], "big")
            height = int.from_bytes(payload[4:8], "big")
            bit_depth = int(payload[8])
            color_type = int(payload[9])
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
        offset = payload_stop + 4
    if width <= 0 or height <= 0:
        raise ValueError("missing PNG IHDR")
    if bit_depth != 8 or color_type not in (0, 3):
        raise ValueError(f"unsupported indexed PNG format: bit_depth={bit_depth} color_type={color_type}")
    row_len = width
    scanlines = zlib.decompress(bytes(idat))
    expected_len = height * (row_len + 1)
    if len(scanlines) != expected_len:
        raise ValueError(f"PNG scanline size mismatch: {len(scanlines)} != {expected_len}")
    previous = bytearray(row_len)
    rows: list[tuple[int, ...]] = []
    pos = 0
    for _y in range(height):
        filter_type = int(scanlines[pos])
        pos += 1
        row = bytearray(scanlines[pos:pos + row_len])
        pos += row_len
        if filter_type == 1:
            for i in range(row_len):
                left = row[i - 1] if i else 0
                row[i] = (int(row[i]) + int(left)) & 0xFF
        elif filter_type == 2:
            for i in range(row_len):
                row[i] = (int(row[i]) + int(previous[i])) & 0xFF
        elif filter_type == 3:
            for i in range(row_len):
                left = row[i - 1] if i else 0
                row[i] = (int(row[i]) + ((int(left) + int(previous[i])) // 2)) & 0xFF
        elif filter_type == 4:
            for i in range(row_len):
                left = row[i - 1] if i else 0
                up = previous[i]
                upper_left = previous[i - 1] if i else 0
                row[i] = (int(row[i]) + _paeth_predictor(left, up, upper_left)) & 0xFF
        elif filter_type != 0:
            raise ValueError(f"unsupported PNG filter type {filter_type}")
        rows.append(tuple(int(value) for value in row))
        previous = row
    return tuple(rows)


def _png_rgb_image(path: Path, *, apply_transparency: bool = True) -> tuple[tuple[tuple[int, int, int], ...], ...]:
    raw = path.read_bytes()
    if len(raw) < 24 or not raw.startswith(b"\x89PNG\r\n\x1A\n"):
        raise ValueError("missing PNG signature")
    offset = 8
    width = height = bit_depth = color_type = -1
    palette: tuple[tuple[int, int, int], ...] = ()
    transparent_palette_indices: set[int] = set()
    idat = bytearray()
    while offset + 8 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], "big")
        kind = raw[offset + 4:offset + 8]
        payload_start = offset + 8
        payload_stop = payload_start + size
        if payload_stop + 4 > len(raw):
            raise ValueError("truncated PNG chunk")
        payload = raw[payload_start:payload_stop]
        if kind == b"IHDR":
            if len(payload) != 13:
                raise ValueError("invalid IHDR size")
            width = int.from_bytes(payload[0:4], "big")
            height = int.from_bytes(payload[4:8], "big")
            bit_depth = int(payload[8])
            color_type = int(payload[9])
        elif kind == b"PLTE":
            if len(payload) % 3:
                raise ValueError("invalid PLTE size")
            palette = tuple(
                (int(payload[i]), int(payload[i + 1]), int(payload[i + 2]))
                for i in range(0, len(payload), 3)
            )
        elif kind == b"tRNS" and color_type == 3:
            transparent_palette_indices = {
                index for index, alpha in enumerate(payload)
                if int(alpha) == 0
            }
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
        offset = payload_stop + 4
    if width <= 0 or height <= 0:
        raise ValueError("missing PNG IHDR")
    if bit_depth != 8 or color_type not in (0, 2, 3):
        raise ValueError(f"unsupported PNG format for RGB decode: bit_depth={bit_depth} color_type={color_type}")
    if color_type == 3 and not palette:
        raise ValueError("indexed PNG missing PLTE")
    bpp = 3 if color_type == 2 else 1
    row_len = width * bpp
    scanlines = zlib.decompress(bytes(idat))
    expected_len = height * (row_len + 1)
    if len(scanlines) != expected_len:
        raise ValueError(f"PNG scanline size mismatch: {len(scanlines)} != {expected_len}")
    previous = bytearray(row_len)
    rows: list[tuple[tuple[int, int, int], ...]] = []
    pos = 0
    for _y in range(height):
        filter_type = int(scanlines[pos])
        pos += 1
        row = bytearray(scanlines[pos:pos + row_len])
        pos += row_len
        if filter_type == 1:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (int(row[i]) + int(left)) & 0xFF
        elif filter_type == 2:
            for i in range(row_len):
                row[i] = (int(row[i]) + int(previous[i])) & 0xFF
        elif filter_type == 3:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (int(row[i]) + ((int(left) + int(previous[i])) // 2)) & 0xFF
        elif filter_type == 4:
            for i in range(row_len):
                left = row[i - bpp] if i >= bpp else 0
                up = previous[i]
                upper_left = previous[i - bpp] if i >= bpp else 0
                row[i] = (int(row[i]) + _paeth_predictor(left, up, upper_left)) & 0xFF
        elif filter_type != 0:
            raise ValueError(f"unsupported PNG filter type {filter_type}")
        out_row: list[tuple[int, int, int]] = []
        if color_type == 0:
            out_row = [(int(value), int(value), int(value)) for value in row]
        elif color_type == 2:
            for i in range(0, row_len, 3):
                out_row.append((int(row[i]), int(row[i + 1]), int(row[i + 2])))
        else:
            for value in row:
                index = int(value)
                if apply_transparency and index in transparent_palette_indices:
                    out_row.append((0, 0, 0))
                elif index < len(palette):
                    out_row.append(tuple(int(c) for c in palette[index]))
                else:
                    raise ValueError(f"PNG palette index out of range: {index}")
        rows.append(tuple(out_row))
        previous = row
    return tuple(rows)


def _check_rgb_fixed_cell(
    problems: list[str],
    sheet: Sequence[Sequence[Sequence[int]]],
    image: Sequence[Sequence[Sequence[int]]],
    *,
    x: int,
    y: int,
    cell_width: int,
    cell_height: int,
    label: str,
) -> None:
    sheet_height = len(sheet)
    sheet_width = len(sheet[0]) if sheet else 0
    image_height = len(image)
    image_width = len(image[0]) if image else 0
    if x < 0 or y < 0 or x + cell_width > sheet_width or y + cell_height > sheet_height:
        problems.append(f"RGB contact cell outside sheet bounds {label}")
        return
    for cell_y in range(int(cell_height)):
        for cell_x in range(int(cell_width)):
            expected = (
                tuple(int(c) for c in image[cell_y][cell_x][:3])
                if cell_y < image_height and cell_x < image_width
                else (0, 0, 0)
            )
            actual = tuple(int(c) for c in sheet[y + cell_y][x + cell_x][:3])
            if actual != expected:
                problems.append(
                    f"RGB contact cell mismatch {label} at ({cell_x},{cell_y}): "
                    f"{actual} != {expected}"
                )
                return


def _check_index_fixed_cell(
    problems: list[str],
    sheet: Sequence[Sequence[int]],
    image: Sequence[Sequence[int]],
    *,
    x: int,
    y: int,
    cell_width: int,
    cell_height: int,
    label: str,
) -> None:
    sheet_height = len(sheet)
    sheet_width = len(sheet[0]) if sheet else 0
    image_height = len(image)
    image_width = len(image[0]) if image else 0
    if x < 0 or y < 0 or x + cell_width > sheet_width or y + cell_height > sheet_height:
        problems.append(f"indexed contact cell outside sheet bounds {label}")
        return
    for cell_y in range(int(cell_height)):
        for cell_x in range(int(cell_width)):
            expected = int(image[cell_y][cell_x]) if cell_y < image_height and cell_x < image_width else 0
            actual = int(sheet[y + cell_y][x + cell_x])
            if actual != expected:
                problems.append(
                    f"indexed contact cell mismatch {label} at ({cell_x},{cell_y}): "
                    f"{actual} != {expected}"
                )
                return


def _check_index_contact_sheet_sources(
    problems: list[str],
    *,
    asset_dir: Path,
    contact_png_rel: str,
    source_png_rels: Sequence[str],
    columns: int,
    cell_width: int,
    cell_height: int,
    label: str,
) -> None:
    if int(columns) <= 0:
        problems.append(f"{label} contact sheet invalid column count: {columns}")
        return
    contact_png_path = asset_dir / str(contact_png_rel)
    if not contact_png_path.is_file():
        problems.append(f"missing {label} contact-sheet PNG: {contact_png_rel}")
        return
    try:
        contact_image = _png_index_image(contact_png_path)
    except Exception as exc:
        problems.append(f"{label} contact-sheet PNG decode failed: {exc}")
        return
    rows = (len(source_png_rels) + int(columns) - 1) // int(columns)
    expected_size = (int(columns) * int(cell_width), rows * int(cell_height))
    actual_size = (len(contact_image[0]) if contact_image else 0, len(contact_image))
    if actual_size != expected_size:
        problems.append(f"{label} contact-sheet size mismatch: {actual_size} != {expected_size}")
        return
    for cell_index, source_png_rel in enumerate(source_png_rels):
        source_png_path = asset_dir / str(source_png_rel)
        if not source_png_path.is_file():
            problems.append(f"{label} contact source PNG missing: {source_png_rel}")
            continue
        try:
            source_image = _png_index_image(source_png_path)
        except Exception as exc:
            problems.append(f"{label} contact source PNG decode failed {source_png_rel}: {exc}")
            continue
        cell_x = (cell_index % int(columns)) * int(cell_width)
        cell_y = (cell_index // int(columns)) * int(cell_height)
        _check_index_fixed_cell(
            problems,
            contact_image,
            source_image,
            x=cell_x,
            y=cell_y,
            cell_width=int(cell_width),
            cell_height=int(cell_height),
            label=f"{label} cell {cell_index}",
        )
    blank = tuple(tuple(0 for _x in range(int(cell_width))) for _y in range(int(cell_height)))
    for blank_index in range(len(source_png_rels), int(columns) * rows):
        cell_x = (blank_index % int(columns)) * int(cell_width)
        cell_y = (blank_index // int(columns)) * int(cell_height)
        _check_index_fixed_cell(
            problems,
            contact_image,
            blank,
            x=cell_x,
            y=cell_y,
            cell_width=int(cell_width),
            cell_height=int(cell_height),
            label=f"{label} blank cell {blank_index}",
        )


def _check_index_scaled_image(
    problems: list[str],
    scaled: Sequence[Sequence[int]],
    source: Sequence[Sequence[int]],
    *,
    scale: int,
    label: str,
) -> None:
    source_height = len(source)
    source_width = len(source[0]) if source else 0
    scaled_height = len(scaled)
    scaled_width = len(scaled[0]) if scaled else 0
    expected_size = (source_width * int(scale), source_height * int(scale))
    actual_size = (scaled_width, scaled_height)
    if actual_size != expected_size:
        problems.append(f"indexed scaled image size mismatch {label}: {actual_size} != {expected_size}")
        return
    for y, row in enumerate(scaled):
        source_row = source[y // int(scale)]
        for x, pixel in enumerate(row):
            expected = int(source_row[x // int(scale)])
            actual = int(pixel)
            if actual != expected:
                problems.append(f"indexed scaled image mismatch {label} at ({x},{y}): {actual} != {expected}")
                return


def _check_rgb_scaled_image(
    problems: list[str],
    scaled: Sequence[Sequence[Sequence[int]]],
    source: Sequence[Sequence[Sequence[int]]],
    *,
    scale: int,
    label: str,
) -> None:
    source_height = len(source)
    source_width = len(source[0]) if source else 0
    scaled_height = len(scaled)
    scaled_width = len(scaled[0]) if scaled else 0
    expected_size = (source_width * int(scale), source_height * int(scale))
    actual_size = (scaled_width, scaled_height)
    if actual_size != expected_size:
        problems.append(f"RGB scaled image size mismatch {label}: {actual_size} != {expected_size}")
        return
    for y, row in enumerate(scaled):
        source_row = source[y // int(scale)]
        for x, pixel in enumerate(row):
            expected = tuple(int(c) for c in source_row[x // int(scale)][:3])
            actual = tuple(int(c) for c in pixel[:3])
            if actual != expected:
                problems.append(f"RGB scaled image mismatch {label} at ({x},{y}): {actual} != {expected}")
                return


def _check_rgb_image_equal(
    problems: list[str],
    actual: Sequence[Sequence[Sequence[int]]],
    expected: Sequence[Sequence[Sequence[int]]],
    *,
    label: str,
) -> None:
    actual_height = len(actual)
    actual_width = len(actual[0]) if actual else 0
    expected_height = len(expected)
    expected_width = len(expected[0]) if expected else 0
    if (actual_width, actual_height) != (expected_width, expected_height):
        problems.append(
            f"RGB image size mismatch {label}: "
            f"{actual_width}x{actual_height} != {expected_width}x{expected_height}"
        )
        return
    for y, row in enumerate(actual):
        expected_row = expected[y]
        for x, pixel in enumerate(row):
            actual_rgb = tuple(int(c) for c in pixel[:3])
            expected_rgb = tuple(int(c) for c in expected_row[x][:3])
            if actual_rgb != expected_rgb:
                problems.append(f"RGB image mismatch {label} at ({x},{y}): {actual_rgb} != {expected_rgb}")
                return


def _check_index_image_equal(
    problems: list[str],
    actual: Sequence[Sequence[int]],
    expected: Sequence[Sequence[int]],
    *,
    label: str,
) -> None:
    actual_height = len(actual)
    actual_width = len(actual[0]) if actual else 0
    expected_height = len(expected)
    expected_width = len(expected[0]) if expected else 0
    if (actual_width, actual_height) != (expected_width, expected_height):
        problems.append(
            f"indexed image size mismatch {label}: "
            f"{actual_width}x{actual_height} != {expected_width}x{expected_height}"
        )
        return
    for y, row in enumerate(actual):
        expected_row = expected[y]
        for x, pixel in enumerate(row):
            actual_index = int(pixel)
            expected_index = int(expected_row[x])
            if actual_index != expected_index:
                problems.append(f"indexed image mismatch {label} at ({x},{y}): {actual_index} != {expected_index}")
                return


def _allowed_single_color_image(rel_path: str) -> bool:
    path = str(rel_path)
    if path.endswith(".bmp"):
        path = f"{path[:-4]}.png"
    return any(fnmatch.fnmatch(path, pattern) for pattern in ALLOWED_SINGLE_COLOR_IMAGE_PATTERNS)


def _bmp_unique_pixel_count(path: Path, *, cap: int = 4096) -> int:
    raw = path.read_bytes()
    if len(raw) < 54 or not raw.startswith(b"BM"):
        raise ValueError("missing BMP header")
    pixel_offset = int.from_bytes(raw[10:14], "little")
    dib_size = int.from_bytes(raw[14:18], "little")
    if dib_size < 40:
        raise ValueError(f"unsupported BMP DIB header size {dib_size}")
    width = int.from_bytes(raw[18:22], "little", signed=True)
    height_signed = int.from_bytes(raw[22:26], "little", signed=True)
    planes = int.from_bytes(raw[26:28], "little")
    bit_count = int.from_bytes(raw[28:30], "little")
    compression = int.from_bytes(raw[30:34], "little")
    if planes != 1:
        raise ValueError(f"unsupported BMP planes {planes}")
    if compression != 0:
        raise ValueError(f"unsupported BMP compression {compression}")
    height = abs(height_signed)
    top_down = height_signed < 0
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid BMP dimensions {width}x{height_signed}")
    palette_offset = 14 + dib_size
    if pixel_offset < palette_offset:
        raise ValueError("invalid BMP pixel offset")
    palette = tuple(
        bytes((int(raw[palette_offset + i * 4 + 2]), int(raw[palette_offset + i * 4 + 1]), int(raw[palette_offset + i * 4])))
        for i in range((pixel_offset - palette_offset) // 4)
    )

    unique: set[bytes] = set()
    if bit_count == 8:
        row_stride = (width + 3) & ~3
        row_bytes = width
    elif bit_count == 24:
        row_stride = (width * 3 + 3) & ~3
        row_bytes = width * 3
    else:
        raise ValueError(f"unsupported BMP bit depth for visual audit: {bit_count}")

    expected_end = pixel_offset + row_stride * height
    if expected_end > len(raw):
        raise ValueError(f"truncated BMP pixel data: 0x{expected_end:X} > 0x{len(raw):X}")
    for y in range(height):
        src_y = y if top_down else height - 1 - y
        start = pixel_offset + src_y * row_stride
        row = raw[start:start + row_bytes]
        if len(row) != row_bytes:
            raise ValueError("truncated BMP row")
        if bit_count == 8:
            for value in row:
                palette_index = int(value)
                if palette_index < len(palette):
                    unique.add(palette[palette_index])
                else:
                    unique.add(bytes((palette_index,)))
                if len(unique) >= int(cap):
                    return len(unique)
        else:
            for i in range(0, len(row), 3):
                unique.add(row[i:i + 3])
                if len(unique) >= int(cap):
                    return len(unique)
    return len(unique)


def _bmp_rgb_image(path: Path) -> tuple[tuple[tuple[int, int, int], ...], ...]:
    raw = path.read_bytes()
    if len(raw) < 54 or not raw.startswith(b"BM"):
        raise ValueError("missing BMP header")
    pixel_offset = int.from_bytes(raw[10:14], "little")
    dib_size = int.from_bytes(raw[14:18], "little")
    if dib_size < 40:
        raise ValueError(f"unsupported BMP DIB header size {dib_size}")
    width = int.from_bytes(raw[18:22], "little", signed=True)
    height_signed = int.from_bytes(raw[22:26], "little", signed=True)
    planes = int.from_bytes(raw[26:28], "little")
    bit_count = int.from_bytes(raw[28:30], "little")
    compression = int.from_bytes(raw[30:34], "little")
    if planes != 1:
        raise ValueError(f"unsupported BMP planes {planes}")
    if compression != 0:
        raise ValueError(f"unsupported BMP compression {compression}")
    height = abs(height_signed)
    top_down = height_signed < 0
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid BMP dimensions {width}x{height_signed}")
    palette_offset = 14 + dib_size
    if pixel_offset < palette_offset:
        raise ValueError("invalid BMP pixel offset")
    palette = tuple(
        (
            int(raw[palette_offset + i * 4 + 2]),
            int(raw[palette_offset + i * 4 + 1]),
            int(raw[palette_offset + i * 4]),
        )
        for i in range((pixel_offset - palette_offset) // 4)
    )

    if bit_count == 8:
        row_stride = (width + 3) & ~3
        row_bytes = width
    elif bit_count == 24:
        row_stride = (width * 3 + 3) & ~3
        row_bytes = width * 3
    else:
        raise ValueError(f"unsupported BMP bit depth for RGB decode: {bit_count}")
    expected_end = pixel_offset + row_stride * height
    if expected_end > len(raw):
        raise ValueError(f"truncated BMP pixel data: 0x{expected_end:X} > 0x{len(raw):X}")

    rows: list[tuple[tuple[int, int, int], ...]] = []
    for y in range(height):
        src_y = y if top_down else height - 1 - y
        start = pixel_offset + src_y * row_stride
        row = raw[start:start + row_bytes]
        if len(row) != row_bytes:
            raise ValueError("truncated BMP row")
        out_row: list[tuple[int, int, int]] = []
        if bit_count == 8:
            for value in row:
                palette_index = int(value)
                if palette_index >= len(palette):
                    raise ValueError(f"BMP palette index out of range: {palette_index}")
                out_row.append(palette[palette_index])
        else:
            for i in range(0, len(row), 3):
                out_row.append((int(row[i + 2]), int(row[i + 1]), int(row[i])))
        rows.append(tuple(out_row))
    return tuple(rows)


def _bmp_index_image(path: Path) -> tuple[tuple[int, ...], ...]:
    raw = path.read_bytes()
    if len(raw) < 54 or not raw.startswith(b"BM"):
        raise ValueError("missing BMP header")
    pixel_offset = int.from_bytes(raw[10:14], "little")
    dib_size = int.from_bytes(raw[14:18], "little")
    if dib_size < 40:
        raise ValueError(f"unsupported BMP DIB header size {dib_size}")
    width = int.from_bytes(raw[18:22], "little", signed=True)
    height_signed = int.from_bytes(raw[22:26], "little", signed=True)
    planes = int.from_bytes(raw[26:28], "little")
    bit_count = int.from_bytes(raw[28:30], "little")
    compression = int.from_bytes(raw[30:34], "little")
    if planes != 1:
        raise ValueError(f"unsupported BMP planes {planes}")
    if compression != 0:
        raise ValueError(f"unsupported BMP compression {compression}")
    if bit_count != 8:
        raise ValueError(f"unsupported BMP bit depth for indexed decode: {bit_count}")
    height = abs(height_signed)
    top_down = height_signed < 0
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid BMP dimensions {width}x{height_signed}")
    row_stride = (width + 3) & ~3
    expected_end = pixel_offset + row_stride * height
    if expected_end > len(raw):
        raise ValueError(f"truncated BMP pixel data: 0x{expected_end:X} > 0x{len(raw):X}")
    rows: list[tuple[int, ...]] = []
    for y in range(height):
        src_y = y if top_down else height - 1 - y
        start = pixel_offset + src_y * row_stride
        row = raw[start:start + width]
        if len(row) != width:
            raise ValueError("truncated BMP row")
        rows.append(tuple(int(value) for value in row))
    return tuple(rows)


def _bmp_palette(path: Path) -> tuple[int, tuple[tuple[int, int, int], ...]]:
    raw = path.read_bytes()
    if len(raw) < 54 or not raw.startswith(b"BM"):
        raise ValueError("missing BMP header")
    pixel_offset = int.from_bytes(raw[10:14], "little")
    dib_size = int.from_bytes(raw[14:18], "little")
    if dib_size < 40:
        raise ValueError(f"unsupported BMP DIB header size {dib_size}")
    bit_count = int.from_bytes(raw[28:30], "little")
    palette_offset = 14 + dib_size
    if pixel_offset < palette_offset:
        raise ValueError("invalid BMP pixel offset")
    entry_count = (pixel_offset - palette_offset) // 4
    palette = tuple(
        (int(raw[palette_offset + i * 4 + 2]), int(raw[palette_offset + i * 4 + 1]), int(raw[palette_offset + i * 4]))
        for i in range(entry_count)
    )
    return bit_count, palette


def _pgm_size(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    offset = 0

    def read_token() -> bytes:
        nonlocal offset
        while offset < len(raw):
            value = raw[offset]
            if value == 35:
                while offset < len(raw) and raw[offset] not in b"\r\n":
                    offset += 1
                continue
            if value > 32:
                break
            offset += 1
        start = offset
        while offset < len(raw) and raw[offset] > 32:
            offset += 1
        if start == offset:
            raise ValueError("missing PGM token")
        return raw[start:offset]

    magic = read_token()
    if magic not in (b"P2", b"P5"):
        raise ValueError("PGM must be P2 or P5")
    width = int(read_token())
    height = int(read_token())
    max_value = int(read_token())
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid PGM dimensions {width}x{height}")
    if not 0 < max_value <= 65535:
        raise ValueError(f"unsupported PGM max value {max_value}")
    expected_size = width * height
    if magic == b"P5":
        if offset >= len(raw) or raw[offset] > 32:
            raise ValueError("missing PGM raster separator")
        if raw[offset] == 13 and offset + 1 < len(raw) and raw[offset + 1] == 10:
            offset += 2
        else:
            offset += 1
        bytes_per_pixel = 2 if max_value > 255 else 1
        actual_size = (len(raw) - offset) // bytes_per_pixel
        if (len(raw) - offset) % bytes_per_pixel:
            raise ValueError("PGM 16-bit pixel data has odd byte count")
        if actual_size != expected_size:
            raise ValueError(f"PGM pixel data size mismatch: {actual_size} != {expected_size}")
    else:
        actual_size = len(raw[offset:].split())
        if actual_size != expected_size:
            raise ValueError(f"PGM pixel data size mismatch: {actual_size} != {expected_size}")
    return width, height


def _pgm_image(path: Path) -> tuple[tuple[int, ...], ...]:
    raw = path.read_bytes()
    offset = 0

    def read_token() -> bytes:
        nonlocal offset
        while offset < len(raw):
            value = raw[offset]
            if value == 35:
                while offset < len(raw) and raw[offset] not in b"\r\n":
                    offset += 1
                continue
            if value > 32:
                break
            offset += 1
        start = offset
        while offset < len(raw) and raw[offset] > 32:
            offset += 1
        if start == offset:
            raise ValueError("missing PGM token")
        return raw[start:offset]

    magic = read_token()
    if magic not in (b"P2", b"P5"):
        raise ValueError("PGM must be P2 or P5")
    width = int(read_token())
    height = int(read_token())
    max_value = int(read_token())
    if not 0 < max_value <= 65535:
        raise ValueError(f"unsupported PGM max value {max_value}")
    if magic == b"P2":
        pixels = [int(read_token()) for _ in range(width * height)]
        return tuple(
            tuple(pixels[y * width:(y + 1) * width])
            for y in range(height)
        )
    if offset >= len(raw) or raw[offset] > 32:
        raise ValueError("missing PGM raster separator")
    if raw[offset] == 13 and offset + 1 < len(raw) and raw[offset + 1] == 10:
        offset += 2
    else:
        offset += 1
    pixel_data = raw[offset:]
    expected_size = width * height
    bytes_per_pixel = 2 if max_value > 255 else 1
    if len(pixel_data) != expected_size * bytes_per_pixel:
        raise ValueError(f"PGM pixel data size mismatch: {len(pixel_data)} != {expected_size * bytes_per_pixel}")
    if bytes_per_pixel == 2:
        return tuple(
            tuple(
                int.from_bytes(pixel_data[(y * width + x) * 2:(y * width + x + 1) * 2], "big")
                for x in range(width)
            )
            for y in range(height)
        )
    return tuple(
        tuple(int(v) for v in pixel_data[y * width:(y + 1) * width])
        for y in range(height)
    )


def _decode_gba_4bpp_tiles(raw: bytes) -> tuple[tuple[tuple[int, ...], ...], ...]:
    if len(raw) % 0x20:
        raise ValueError(f"4bpp payload must be a multiple of 0x20, got 0x{len(raw):X}")
    tiles: list[tuple[tuple[int, ...], ...]] = []
    for tile_start in range(0, len(raw), 0x20):
        tile_rows: list[tuple[int, ...]] = []
        for y in range(8):
            row: list[int] = []
            row_start = tile_start + y * 4
            for value in raw[row_start:row_start + 4]:
                row.append(value & 0x0F)
                row.append((value >> 4) & 0x0F)
            tile_rows.append(tuple(row))
        tiles.append(tuple(tile_rows))
    return tuple(tiles)


def _tile_sheet_image_from_4bpp(raw: bytes, *, columns: int) -> tuple[tuple[int, ...], ...]:
    tiles = _decode_gba_4bpp_tiles(raw)
    cols = int(columns)
    if cols <= 0:
        raise ValueError(f"invalid 4bpp tile-sheet column count {cols}")
    rows = (len(tiles) + cols - 1) // cols
    blank = tuple(tuple(0 for _ in range(8)) for _ in range(8))
    padded = list(tiles)
    while len(padded) < rows * cols:
        padded.append(blank)
    image_rows: list[tuple[int, ...]] = []
    for tile_y in range(rows):
        for pixel_y in range(8):
            out_row: list[int] = []
            for tile_x in range(cols):
                tile = padded[tile_y * cols + tile_x]
                out_row.extend(int(v) for v in tile[pixel_y])
            image_rows.append(tuple(out_row))
    return tuple(image_rows)


def _city_info_page_images_from_4bpp(raw: bytes) -> tuple[tuple[tuple[int, ...], ...], ...]:
    if len(raw) != 0x2000:
        raise ValueError(f"city-info page layout expects 0x2000 bytes, got 0x{len(raw):X}")
    tiles = _decode_gba_4bpp_tiles(raw)
    if len(tiles) != 256:
        raise ValueError(f"city-info page layout expects 256 tiles, got {len(tiles)}")
    pages: list[tuple[tuple[int, ...], ...]] = []
    tiles_per_block = 2 * 4
    tiles_per_page = 16 * tiles_per_block
    for page_id in range(2):
        rows: list[tuple[int, ...]] = []
        page_base = page_id * tiles_per_page
        for local_tile_y in range(4):
            for pixel_y in range(8):
                out_row: list[int] = []
                for logical_x in range(16):
                    block_base = page_base + logical_x * tiles_per_block
                    for local_tile_x in range(2):
                        tile_index = block_base + local_tile_y * 2 + local_tile_x
                        out_row.extend(int(v) for v in tiles[tile_index][pixel_y])
                rows.append(tuple(out_row))
        pages.append(tuple(rows))
    return tuple(pages)


def _metatile_2x4_strip_image_from_4bpp(raw: bytes) -> tuple[tuple[int, ...], ...]:
    tiles = _decode_gba_4bpp_tiles(raw)
    metatile_columns = 16
    metatile_rows = 1
    metatile_width_tiles = 2
    metatile_height_tiles = 4
    tiles_per_metatile = metatile_width_tiles * metatile_height_tiles
    expected_tile_count = metatile_columns * metatile_rows * tiles_per_metatile
    if len(tiles) != expected_tile_count:
        raise ValueError(f"2x4 metatile strip tile count mismatch: {len(tiles)} != {expected_tile_count}")
    rows: list[tuple[int, ...]] = []
    for metatile_y in range(metatile_rows):
        for local_tile_y in range(metatile_height_tiles):
            for pixel_y in range(8):
                out_row: list[int] = []
                for metatile_x in range(metatile_columns):
                    metatile_index = metatile_y * metatile_columns + metatile_x
                    base = metatile_index * tiles_per_metatile
                    for local_tile_x in range(metatile_width_tiles):
                        tile_index = base + local_tile_y * metatile_width_tiles + local_tile_x
                        out_row.extend(int(v) for v in tiles[tile_index][pixel_y])
                rows.append(tuple(out_row))
    return tuple(rows)


def _check_native_metatile_strip(
    problems: list[str],
    asset_dir: Path,
    item: dict[str, Any],
    label: str,
    *,
    raw_key: str,
    pgm_key: str,
) -> None:
    actual = (
        int(item.get("tile_columns", -1)),
        int(item.get("tile_rows", -1)),
        str(item.get("layout_role", "")),
        int(item.get("metatile_columns", -1)),
        int(item.get("metatile_rows", -1)),
        int(item.get("metatile_width_tiles", -1)),
        int(item.get("metatile_height_tiles", -1)),
        str(item.get("display_layout_role", "")),
    )
    expected = (
        32,
        4,
        "native_16x1_2x4_metatile_strip",
        16,
        1,
        2,
        4,
        "game_internal_16x1_metatile_strip",
    )
    if actual != expected:
        problems.append(f"native 2x4 metatile-strip metadata mismatch {label}: {actual} != {expected}")
        return
    raw_path = asset_dir / str(item.get(raw_key, ""))
    pgm_path = asset_dir / str(item.get(pgm_key, ""))
    if not raw_path.is_file() or not pgm_path.is_file():
        problems.append(f"native 2x4 metatile-strip files missing {label}")
        return
    try:
        raw_bytes = raw_path.read_bytes()
        expected_image = _metatile_2x4_strip_image_from_4bpp(raw_bytes)
        actual_image = _pgm_image(pgm_path)
    except Exception as exc:
        problems.append(f"native 2x4 metatile-strip decode failed {label}: {exc}")
        return
    if actual_image != expected_image:
        problems.append(f"native 2x4 metatile-strip PGM tile order mismatch {label}")
    linear_32x4_image = _tile_sheet_image_from_4bpp(raw_bytes, columns=32)
    if actual_image == linear_32x4_image:
        problems.append(f"native 2x4 metatile-strip still uses linear 32x4 tile order {label}")


def _read_midi_vlq(payload: bytes, pos: int) -> tuple[int, int]:
    value = 0
    for _ in range(4):
        if pos >= len(payload):
            raise ValueError("truncated MIDI variable-length quantity")
        byte = int(payload[pos])
        pos += 1
        value = (value << 7) | (byte & 0x7F)
        if byte < 0x80:
            return value, pos
    raise ValueError("overlong MIDI variable-length quantity")


def _midi_track_info(payload: bytes) -> dict[str, int]:
    pos = 0
    tick = 0
    event_count = 0
    note_on_count = 0
    note_off_count = 0
    end_of_track_count = 0
    running_status = -1
    while pos < len(payload):
        delta, pos = _read_midi_vlq(payload, pos)
        tick += int(delta)
        if pos >= len(payload):
            raise ValueError("truncated MIDI event")
        status = int(payload[pos])
        if status >= 0x80:
            pos += 1
            if status < 0xF0:
                running_status = status
        else:
            if running_status < 0:
                raise ValueError("MIDI running status used before status byte")
            status = running_status

        if status == 0xFF:
            running_status = -1
            if pos >= len(payload):
                raise ValueError("truncated MIDI meta event type")
            meta_type = int(payload[pos])
            pos += 1
            size, pos = _read_midi_vlq(payload, pos)
            if pos + size > len(payload):
                raise ValueError("truncated MIDI meta event payload")
            pos += size
            if meta_type == 0x2F:
                end_of_track_count += 1
                if pos != len(payload):
                    raise ValueError("MIDI end-of-track is not the final track event")
        elif status in (0xF0, 0xF7):
            running_status = -1
            size, pos = _read_midi_vlq(payload, pos)
            if pos + size > len(payload):
                raise ValueError("truncated MIDI SysEx payload")
            pos += size
        elif 0x80 <= status <= 0xEF:
            event_type = status & 0xF0
            data_size = 1 if event_type in (0xC0, 0xD0) else 2
            if pos + data_size > len(payload):
                raise ValueError("truncated MIDI channel event payload")
            data = payload[pos:pos + data_size]
            pos += data_size
            if event_type == 0x90 and int(data[1]) > 0:
                note_on_count += 1
            elif event_type == 0x80 or (event_type == 0x90 and int(data[1]) == 0):
                note_off_count += 1
        else:
            raise ValueError(f"unsupported MIDI status 0x{status:02X}")
        event_count += 1
    if end_of_track_count != 1:
        raise ValueError(f"MIDI track end-of-track count mismatch: {end_of_track_count}")
    return {
        "duration_ticks": tick,
        "event_count": event_count,
        "note_on_count": note_on_count,
        "note_off_count": note_off_count,
        "end_of_track_count": end_of_track_count,
    }


def _standard_midi_info(path: Path) -> dict[str, int]:
    raw = path.read_bytes()
    if len(raw) < 14 or not raw.startswith(b"MThd"):
        raise ValueError("missing MThd header")
    header_size = int.from_bytes(raw[4:8], "big")
    if header_size != 6:
        raise ValueError(f"unexpected MThd size {header_size}")
    midi_format = int.from_bytes(raw[8:10], "big")
    declared_tracks = int.from_bytes(raw[10:12], "big")
    division = int.from_bytes(raw[12:14], "big")
    offset = 8 + header_size
    actual_tracks = 0
    chunk_count = 0
    note_on_count = 0
    note_off_count = 0
    end_of_track_count = 0
    max_duration_ticks = 0
    while offset < len(raw):
        if offset + 8 > len(raw):
            raise ValueError("truncated chunk header")
        kind = raw[offset:offset + 4]
        size = int.from_bytes(raw[offset + 4:offset + 8], "big")
        offset += 8
        if offset + size > len(raw):
            raise ValueError(f"truncated {kind.decode('ascii', 'replace')} chunk")
        if kind == b"MTrk":
            actual_tracks += 1
            track_info = _midi_track_info(raw[offset:offset + size])
            note_on_count += int(track_info["note_on_count"])
            note_off_count += int(track_info["note_off_count"])
            end_of_track_count += int(track_info["end_of_track_count"])
            max_duration_ticks = max(max_duration_ticks, int(track_info["duration_ticks"]))
        chunk_count += 1
        offset += size
    if actual_tracks != declared_tracks:
        raise ValueError(f"declared {declared_tracks} tracks but found {actual_tracks}")
    return {
        "format": midi_format,
        "track_count": declared_tracks,
        "division": division,
        "chunk_count": chunk_count,
        "note_on_count": note_on_count,
        "note_off_count": note_off_count,
        "end_of_track_count": end_of_track_count,
        "duration_ticks": max_duration_ticks,
    }


def _wav_info(path: Path) -> dict[str, int]:
    raw = path.read_bytes()
    if len(raw) < 44 or not raw.startswith(b"RIFF") or raw[8:12] != b"WAVE":
        raise ValueError("missing RIFF/WAVE header")
    offset = 12
    fmt_seen = False
    data_size = -1
    data_unique_values = -1
    sample_rate = -1
    channel_count = -1
    bits_per_sample = -1
    while offset + 8 <= len(raw):
        kind = raw[offset:offset + 4]
        size = int.from_bytes(raw[offset + 4:offset + 8], "little")
        chunk_start = offset + 8
        chunk_end = chunk_start + size
        if chunk_end > len(raw):
            raise ValueError(f"truncated {kind.decode('ascii', 'replace')} chunk")
        if kind == b"fmt ":
            if size < 16:
                raise ValueError("short fmt chunk")
            audio_format = int.from_bytes(raw[chunk_start:chunk_start + 2], "little")
            channel_count = int.from_bytes(raw[chunk_start + 2:chunk_start + 4], "little")
            sample_rate = int.from_bytes(raw[chunk_start + 4:chunk_start + 8], "little")
            bits_per_sample = int.from_bytes(raw[chunk_start + 14:chunk_start + 16], "little")
            if audio_format != 1:
                raise ValueError(f"unsupported WAV format {audio_format}")
            fmt_seen = True
        elif kind == b"data":
            data_size = size
            data_unique_values = len(set(raw[chunk_start:chunk_end]))
        offset = chunk_end + (size & 1)
    if not fmt_seen or data_size < 0:
        raise ValueError("missing fmt or data chunk")
    return {
        "sample_rate": sample_rate,
        "channel_count": channel_count,
        "bits_per_sample": bits_per_sample,
        "data_size": data_size,
        "data_unique_values": data_unique_values,
    }


def _tsv_data_lines(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line.strip()]


def _read_tsv_dicts(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        return [dict(row) for row in reader]


def _is_json_path_reference_key(key: str) -> bool:
    text = str(key)
    return text == "path" or text == "paths" or text.endswith("_path") or text.endswith("_paths")


def _iter_json_path_references(payload: Any, *, key_stack: tuple[str, ...] = ()) -> Iterable[tuple[str, str]]:
    if isinstance(payload, dict):
        for key, value in payload.items():
            current_stack = key_stack + (str(key),)
            if _is_json_path_reference_key(str(key)):
                if isinstance(value, str):
                    yield "/".join(current_stack), value
                elif isinstance(value, list):
                    for index, item in enumerate(value):
                        if isinstance(item, str):
                            yield "/".join(current_stack + (str(index),)), item
                        else:
                            yield from _iter_json_path_references(item, key_stack=current_stack + (str(index),))
                elif isinstance(value, dict):
                    yield from _iter_json_path_references(value, key_stack=current_stack)
            else:
                yield from _iter_json_path_references(value, key_stack=current_stack)
    elif isinstance(payload, list):
        for index, item in enumerate(payload):
            yield from _iter_json_path_references(item, key_stack=key_stack + (str(index),))


def _iter_tsv_path_cell_values(value: Any) -> Iterable[str]:
    text = "" if value is None else str(value)
    if not text:
        return
    if text.startswith(("[", "{")):
        try:
            payload = json.loads(text)
        except Exception:
            yield text
            return

        def _walk(item: Any) -> Iterable[str]:
            if isinstance(item, str):
                yield item
            elif isinstance(item, list):
                for child in item:
                    yield from _walk(child)
            elif isinstance(item, dict):
                for child in item.values():
                    yield from _walk(child)

        yield from _walk(payload)
        return
    yield text


def _audit_manifest_entries(asset_dir: Path, manifest: dict[str, Any], entries: list[Any]) -> list[str]:
    problems: list[str] = []
    expected_manifest_hash = sha256(
        _extract._stable_json_bytes({k: v for k, v in manifest.items() if k != "manifest_sha256"})
    ).hexdigest()
    if str(manifest.get("manifest_sha256", "")) != expected_manifest_hash:
        problems.append(
            f"manifest self-hash mismatch: {manifest.get('manifest_sha256')} != {expected_manifest_hash}"
        )

    path_counts: Counter[str] = Counter()
    indexed_paths: set[str] = set()
    expected_root_entries = (
        set(MANIFESTED_ASSET_TOP_LEVELS)
        | set(UNMANIFESTED_OUTPUT_TOP_LEVELS)
        | set(MANIFESTED_ASSET_ROOT_FILES)
        | {"manifest.json"}
    )
    unexpected_root_entries = sorted(
        path.name
        for path in asset_dir.iterdir()
        if path.name not in expected_root_entries
    )
    if unexpected_root_entries:
        problems.append(f"unexpected top-level files or directories in asset pack: {unexpected_root_entries}")
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(f"manifest entry is not an object at index {index}")
            continue
        rel_path = str(entry.get("path", ""))
        path_counts[rel_path] += 1
        rel = Path(rel_path)
        if not rel_path:
            problems.append(f"manifest entry has empty path at index {index}")
            continue
        if "\\" in rel_path or rel.is_absolute() or any(part == ".." for part in rel.parts):
            problems.append(f"manifest entry has unsafe path at index {index}: {rel_path}")
            continue
        if len(rel.parts) == 1 and rel.as_posix() in MANIFESTED_ASSET_ROOT_FILES:
            pass
        elif rel.parts[0] not in MANIFESTED_ASSET_TOP_LEVELS:
            problems.append(f"manifest entry has unexpected top-level directory at index {index}: {rel_path}")
            continue
        indexed_paths.add(rel.as_posix())
        path = asset_dir / rel
        if not path.is_file():
            problems.append(f"manifest entry file missing: {rel_path}")
            continue
        payload = path.read_bytes()
        expected_size = int(entry.get("size", -1))
        if expected_size != len(payload):
            problems.append(f"manifest entry size mismatch {rel_path}: {len(payload)} != {expected_size}")
        expected_hash = str(entry.get("sha256_hex", ""))
        actual_hash = sha256(payload).hexdigest()
        if expected_hash != actual_hash:
            problems.append(f"manifest entry sha256 mismatch {rel_path}: {actual_hash} != {expected_hash}")
        if not str(entry.get("kind", "")):
            problems.append(f"manifest entry missing kind: {rel_path}")
        if not isinstance(entry.get("metadata", {}), dict):
            problems.append(f"manifest entry metadata is not an object: {rel_path}")

    duplicates = sorted(path for path, count in path_counts.items() if count > 1)
    if duplicates:
        problems.append(f"duplicate manifest asset paths: {duplicates[:20]}")

    actual_paths = {
        path.relative_to(asset_dir).as_posix()
        for top_level in MANIFESTED_ASSET_TOP_LEVELS
        for path in (asset_dir / top_level).rglob("*")
        if path.is_file()
    }
    actual_paths.update(
        rel_path
        for rel_path in MANIFESTED_ASSET_ROOT_FILES
        if (asset_dir / rel_path).is_file()
    )
    missing_from_manifest = sorted(actual_paths - indexed_paths)
    if missing_from_manifest:
        problems.append(f"asset files missing from manifest: {missing_from_manifest[:20]}")
    missing_from_disk = sorted(indexed_paths - actual_paths)
    if missing_from_disk:
        problems.append(f"manifest paths missing from disk scan: {missing_from_disk[:20]}")
    return problems


def audit_asset_common_formats(
    asset_dir: Path = DEFAULT_ASSET_DIR,
    *,
    progress: Callable[[str], None] | None = None,
) -> list[str]:
    problems: list[str] = []
    _emit_progress(progress, "common stage: manifest")
    manifest = _load_manifest(asset_dir)
    _local_files.require_whole_pack(asset_dir, manifest)
    entries = list(manifest.get("entries", []) or [])
    kind_counts = Counter(str(entry.get("kind", "")) for entry in entries if isinstance(entry, dict))
    raw_kind_counts = Counter(
        str(entry.get("kind", ""))
        for entry in entries
        if isinstance(entry, dict)
        and Path(str(entry.get("path", ""))).name.endswith(RAW_ASSET_SUFFIXES)
    )
    entries_by_path = {
        str(entry.get("path", "")): entry
        for entry in entries
        if isinstance(entry, dict)
    }

    if not bool(manifest.get("common_format_exports", False)):
        problems.append("manifest was not generated with --common-formats")
    if int(manifest.get("entry_count", 0)) != len(entries):
        problems.append(f"manifest entry_count mismatch: {manifest.get('entry_count')} != {len(entries)}")
    problems.extend(_audit_manifest_entries(asset_dir, manifest, entries))
    _emit_progress(progress, "common stage: JSON path references")
    json_path_reference_count = 0
    for rel_path, entry in sorted(entries_by_path.items()):
        if not rel_path.endswith(".json") or not rel_path.startswith(("audio/", "data/", "font/", "graphics/", "text/")):
            continue
        json_path = asset_dir / rel_path
        if not json_path.is_file():
            continue
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"JSON index path-reference audit decode failed {rel_path}: {exc}")
            continue
        for key_path, referenced_path in _iter_json_path_references(payload):
            if not referenced_path:
                continue
            json_path_reference_count += 1
            if "\\" in referenced_path or referenced_path.startswith(("http:", "https:", "0x")):
                problems.append(
                    f"JSON index contains non-asset path reference {rel_path}:{key_path}: {referenced_path}"
                )
                continue
            if referenced_path not in entries_by_path:
                problems.append(
                    f"JSON index references file not listed in manifest {rel_path}:{key_path}: {referenced_path}"
                )
                continue
            if not (asset_dir / referenced_path).is_file():
                problems.append(
                    f"JSON index references missing file {rel_path}:{key_path}: {referenced_path}"
                )
    if json_path_reference_count != 38797:
        problems.append(f"JSON index path-reference count mismatch: {json_path_reference_count} != 38797")
    _emit_progress(progress, "common stage: TSV path references")
    tsv_path_reference_count = 0
    for rel_path, entry in sorted(entries_by_path.items()):
        if not rel_path.endswith(".tsv") or not rel_path.startswith(("audio/", "data/", "font/", "graphics/", "text/")):
            continue
        tsv_path = asset_dir / rel_path
        if not tsv_path.is_file():
            continue
        try:
            with tsv_path.open("r", encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh, delimiter="\t")
                for row_index, row in enumerate(reader, start=2):
                    for column_name, value in row.items():
                        if column_name is None or not _is_json_path_reference_key(column_name):
                            continue
                        for referenced_path in _iter_tsv_path_cell_values(value):
                            if not referenced_path:
                                continue
                            tsv_path_reference_count += 1
                            if "\\" in referenced_path or referenced_path.startswith(("http:", "https:", "0x")):
                                problems.append(
                                    "TSV index contains non-asset path reference "
                                    f"{rel_path}:{row_index}:{column_name}: {referenced_path}"
                                )
                                continue
                            if referenced_path not in entries_by_path:
                                problems.append(
                                    "TSV index references file not listed in manifest "
                                    f"{rel_path}:{row_index}:{column_name}: {referenced_path}"
                                )
                                continue
                            if not (asset_dir / referenced_path).is_file():
                                problems.append(
                                    "TSV index references missing file "
                                    f"{rel_path}:{row_index}:{column_name}: {referenced_path}"
                                )
        except Exception as exc:
            problems.append(f"TSV index path-reference audit failed {rel_path}: {exc}")
    if tsv_path_reference_count != 14634:
        problems.append(f"TSV index path-reference count mismatch: {tsv_path_reference_count} != 14634")
    _emit_progress(progress, "common stage: scaled PNG exact checks")
    scaled_png_entries = sorted(
        rel_path
        for rel_path in entries_by_path
        if rel_path.endswith(".png") and (rel_path.endswith("_x2.png") or rel_path.endswith("_x4.png"))
    )
    for rel_path in scaled_png_entries:
        scale = 2 if rel_path.endswith("_x2.png") else 4
        suffix = f"_x{scale}.png"
        source_rel_path = f"{rel_path[:-len(suffix)]}.png"
        if source_rel_path not in entries_by_path:
            problems.append(f"scaled PNG missing source PNG in manifest: {rel_path} -> {source_rel_path}")
            continue
        source_path = asset_dir / source_rel_path
        scaled_path = asset_dir / rel_path
        if not source_path.is_file() or not scaled_path.is_file():
            problems.append(f"scaled PNG source or target missing: {source_rel_path} / {rel_path}")
            continue
        try:
            source_index_image = _png_index_image(source_path)
            scaled_index_image = _png_index_image(scaled_path)
        except Exception as exc:
            try:
                source_image = _png_rgb_image(source_path)
                scaled_image = _png_rgb_image(scaled_path)
            except Exception as rgb_exc:
                problems.append(f"scaled PNG decode failed {rel_path}: indexed={exc}; rgb={rgb_exc}")
                continue
            _check_rgb_scaled_image(
                problems,
                scaled_image,
                source_image,
                scale=scale,
                label=rel_path,
            )
        else:
            _check_index_scaled_image(
                problems,
                scaled_index_image,
                source_index_image,
                scale=scale,
                label=rel_path,
            )
    _emit_progress(progress, "common stage: BMP/PNG exact checks")
    bmp_entries = sorted(rel_path for rel_path in entries_by_path if rel_path.endswith(".bmp"))
    for rel_path in bmp_entries:
        png_rel_path = f"{rel_path[:-4]}.png"
        if png_rel_path not in entries_by_path:
            problems.append(f"BMP missing same-stem PNG in manifest: {rel_path}")
            continue
        bmp_path = asset_dir / rel_path
        png_path = asset_dir / png_rel_path
        if not bmp_path.is_file() or not png_path.is_file():
            problems.append(f"BMP/PNG same-stem files missing: {rel_path} / {png_rel_path}")
            continue
        try:
            bmp_index_image = _bmp_index_image(bmp_path)
            png_index_image = _png_index_image(png_path)
            bmp_bit_count, bmp_palette = _bmp_palette(bmp_path)
            png_color_type, png_palette = _png_palette(png_path)
        except Exception as exc:
            try:
                bmp_image = _bmp_rgb_image(bmp_path)
                png_image = _png_rgb_image(png_path, apply_transparency=False)
            except Exception as rgb_exc:
                problems.append(f"BMP/PNG same-stem decode failed {rel_path}: indexed={exc}; rgb={rgb_exc}")
                continue
            _check_rgb_image_equal(
                problems,
                bmp_image,
                png_image,
                label=f"{rel_path} vs {png_rel_path}",
            )
        else:
            if bmp_bit_count != 8:
                problems.append(f"BMP indexed fast path returned non-8bpp palette {rel_path}: {bmp_bit_count}")
            if png_color_type == 3:
                if tuple(bmp_palette[:len(png_palette)]) != tuple(png_palette):
                    problems.append(f"BMP/PNG indexed palette mismatch {rel_path} vs {png_rel_path}")
            elif png_color_type == 0:
                expected_gray = tuple((value, value, value) for value in range(min(256, len(bmp_palette))))
                if tuple(bmp_palette[:len(expected_gray)]) != expected_gray:
                    problems.append(f"BMP grayscale palette mismatch {rel_path}")
            _check_index_image_equal(
                problems,
                bmp_index_image,
                png_index_image,
                label=f"{rel_path} vs {png_rel_path}",
            )
    _emit_progress(progress, "common stage: README and kind coverage")
    for rel_path, required_phrases in REQUIRED_README_PHRASES.items():
        path = asset_dir / rel_path
        if not path.is_file():
            problems.append(f"missing README: {rel_path}")
            continue
        if rel_path not in entries_by_path:
            problems.append(f"README not listed in manifest: {rel_path}")
            continue
        readme_text = path.read_text(encoding="utf-8", errors="replace")
        missing_phrases = [phrase for phrase in required_phrases if phrase not in readme_text]
        if missing_phrases:
            problems.append(f"README missing required guidance {rel_path}: {missing_phrases}")
    expected_readme_paths = set(REQUIRED_README_PHRASES) | {
        "audio/README.txt",
        "audio/m4a_native/README.txt",
    }
    actual_readme_paths = {
        path.relative_to(asset_dir).as_posix()
        for path in asset_dir.rglob("README.txt")
    }
    if actual_readme_paths != expected_readme_paths:
        problems.append(
            "README path set mismatch: "
            f"actual={sorted(actual_readme_paths)} expected={sorted(expected_readme_paths)}"
        )

    for kind, expected_count in EXPECTED_KIND_COUNTS.items():
        actual_count = int(kind_counts.get(kind, 0))
        if actual_count != int(expected_count):
            problems.append(f"{kind} count mismatch: {actual_count} != {expected_count}")

    uncovered_raw_kinds = sorted(set(raw_kind_counts) - set(RAW_KIND_COVERAGE))
    if uncovered_raw_kinds:
        problems.append(f"raw asset kinds without common-format coverage contract: {uncovered_raw_kinds}")
    stale_raw_contracts = sorted(set(RAW_KIND_COVERAGE) - set(raw_kind_counts))
    if stale_raw_contracts:
        problems.append(f"raw coverage contracts without matching raw assets: {stale_raw_contracts}")
    for raw_kind, evidence in sorted(RAW_KIND_COVERAGE.items()):
        if int(raw_kind_counts.get(raw_kind, 0)) <= 0:
            continue
        missing_evidence = []
        for evidence_kind, expected_count in sorted(evidence.items()):
            actual_count = int(kind_counts.get(evidence_kind, 0))
            if actual_count < int(expected_count):
                missing_evidence.append(f"{evidence_kind} {actual_count} < {expected_count}")
        if missing_evidence:
            problems.append(f"raw asset kind {raw_kind} lacks required common-format evidence: {missing_evidence}")

    _emit_progress(progress, "common stage: TSV row counts and data indexes")
    expected_tsv_rows = {
        "data/profile_names.tsv": 462,
        "data/static_city_table.tsv": 43,
        "data/scenario_headers.tsv": 6,
        "data/battle_terrain_cost_table.tsv": 16,
        "data/battle_fixed_deployment_template.tsv": 220,
        "data/global_02013500_template.tsv": 354,
        "data/battle_non_naval_mirror_template.tsv": 6,
        "data/battle_resource_offsets.tsv": 40,
        "data/battle_template_payload_summary.tsv": len(_extract.GBA_BATTLE_TEMPLATE_RESOURCE_SPECS),
        "data/battle_template_payload_bytes.tsv": sum(int(spec["decompressed_size"]) for spec in _extract.GBA_BATTLE_TEMPLATE_RESOURCE_SPECS),
        "data/battle_terrain_resource_offsets.tsv": 272,
        "data/search_area_city_table.tsv": 8,
        "audio/song_table.tsv": 63,
        "audio/samples.tsv": 72,
        "audio/tone_banks.tsv": 2,
        "audio/tone_bank_voices.tsv": 107,
        "text/windows/format_print_integer_code.tsv": 64,
        "text/windows/format_print_string_code.tsv": 64,
        "text/windows/format_to_buffer_wrapper_code.tsv": 48,
        "text/windows/shared_confirm_wrapper_code.tsv": 80,
        "text/windows/numeric_digit_pointer_getter_code.tsv": 18,
        "text/windows/numeric_glyph_materializer_code.tsv": 118,
        "text/windows/numeric_sprite_relocate_code.tsv": 18,
        "text/windows/numeric_sprite_clear_code.tsv": 16,
        "text/windows/format_pair_pointer_window.tsv": 32,
        "text/windows/duel_prompt_pointer_window.tsv": 48,
        "font/windows/numeric_digit_pointer_getter_code.tsv": 18,
        "font/windows/numeric_glyph_materializer_code.tsv": 118,
        "font/windows/numeric_sprite_relocate_code.tsv": 18,
        "font/windows/numeric_sprite_clear_code.tsv": 16,
    }
    for scenario_id in range(6):
        expected_tsv_rows[f"data/scenarios/scenario_{scenario_id}_cities.tsv"] = 43
        expected_tsv_rows[f"data/scenarios/scenario_{scenario_id}_forces.tsv"] = 25
        expected_tsv_rows[f"data/scenarios/scenario_{scenario_id}_officers.tsv"] = 400
    for rel_path, expected_rows in expected_tsv_rows.items():
        path = asset_dir / rel_path
        if not path.is_file():
            problems.append(f"missing expected TSV: {rel_path}")
            continue
        actual_rows = len(_tsv_data_lines(path)) - 1
        if actual_rows != expected_rows:
            problems.append(f"TSV row count mismatch {rel_path}: {actual_rows} != {expected_rows}")
    profile_tsv = asset_dir / "data" / "profile_names.tsv"
    if profile_tsv.is_file() and "profile_hidden_traits_word" not in profile_tsv.read_text(encoding="utf-8").splitlines()[0]:
        problems.append("profile_names.tsv missing decoded profile columns")
    static_city_tsv = asset_dir / "data" / "static_city_table.tsv"
    if static_city_tsv.is_file() and "0\t襄平" not in static_city_tsv.read_text(encoding="utf-8"):
        problems.append("static_city_table.tsv content mismatch")
    scenario_city_tsv = asset_dir / "data" / "scenarios" / "scenario_0_cities.tsv"
    if scenario_city_tsv.is_file() and "city_name" not in scenario_city_tsv.read_text(encoding="utf-8").splitlines()[0]:
        problems.append("scenario city TSV missing readable city names")

    referenced_data_index_path = asset_dir / "data" / "referenced_data_candidates.json"
    if not referenced_data_index_path.is_file():
        problems.append("missing referenced data candidate index")
    else:
        try:
            referenced_data_index = json.loads(referenced_data_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced data candidate index: {exc}")
            referenced_data_index = []
        ranges = [item for item in referenced_data_index if isinstance(item, dict)] if isinstance(referenced_data_index, list) else []
        if len(ranges) != REFERENCED_DATA_CANDIDATE_RANGE_COUNT:
            problems.append(
                "referenced data candidate range count mismatch: "
                f"{len(ranges)} != {REFERENCED_DATA_CANDIDATE_RANGE_COUNT}"
            )
        total_bytes = sum(int(item.get("byte_count", 0)) for item in ranges)
        if total_bytes != REFERENCED_DATA_CANDIDATE_BYTE_COUNT:
            problems.append(
                "referenced data candidate byte total mismatch: "
                f"{total_bytes} != {REFERENCED_DATA_CANDIDATE_BYTE_COUNT}"
            )
        for item in ranges:
            range_id = int(item.get("range_id", -1))
            byte_count = int(item.get("byte_count", -1))
            for key in ("raw_path", "u8_tsv_path", "u16le_tsv_path", "u32le_tsv_path"):
                rel = str(item.get(key, ""))
                if not rel or not (asset_dir / rel).is_file():
                    problems.append(f"referenced data candidate file missing range {range_id}: {key}")
            u8_path = asset_dir / str(item.get("u8_tsv_path", ""))
            u16_path = asset_dir / str(item.get("u16le_tsv_path", ""))
            u32_path = asset_dir / str(item.get("u32le_tsv_path", ""))
            if u8_path.is_file() and len(_tsv_data_lines(u8_path)) - 1 != byte_count:
                problems.append(f"referenced data candidate u8 row count mismatch range {range_id}")
            if u16_path.is_file() and len(_tsv_data_lines(u16_path)) - 1 != byte_count // 2:
                problems.append(f"referenced data candidate u16 row count mismatch range {range_id}")
            if u32_path.is_file() and len(_tsv_data_lines(u32_path)) - 1 != byte_count // 4:
                problems.append(f"referenced data candidate u32 row count mismatch range {range_id}")

    data_pointer_table_index_path = asset_dir / "data" / "referenced_data_pointer_tables.json"
    if not data_pointer_table_index_path.is_file():
        problems.append("missing referenced data pointer table index")
    else:
        try:
            data_pointer_table_index = json.loads(data_pointer_table_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced data pointer table index: {exc}")
            data_pointer_table_index = []
        tables = [item for item in data_pointer_table_index if isinstance(item, dict)] if isinstance(data_pointer_table_index, list) else []
        if len(tables) != REFERENCED_DATA_POINTER_TABLE_COUNT:
            problems.append(
                "referenced data pointer table count mismatch: "
                f"{len(tables)} != {REFERENCED_DATA_POINTER_TABLE_COUNT}"
            )
        if sum(int(item.get("pointer_count", 0)) for item in tables) != REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT:
            problems.append("referenced data pointer table pointer total mismatch")
        for item in tables:
            table_id = int(item.get("table_id", -1))
            for key in ("raw_path", "json_path"):
                rel = str(item.get(key, ""))
                if not rel or not (asset_dir / rel).is_file():
                    problems.append(f"referenced data pointer table file missing table {table_id}: {key}")

    data_pointer_target_index_path = asset_dir / "data" / "referenced_data_pointer_table_targets.json"
    if not data_pointer_target_index_path.is_file():
        problems.append("missing referenced data pointer table target index")
    else:
        try:
            data_pointer_target_index = json.loads(data_pointer_target_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced data pointer table target index: {exc}")
            data_pointer_target_index = []
        blocks = [item for item in data_pointer_target_index if isinstance(item, dict)] if isinstance(data_pointer_target_index, list) else []
        if len(blocks) != REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT:
            problems.append(
                "referenced data pointer table target block count mismatch: "
                f"{len(blocks)} != {REFERENCED_DATA_POINTER_TABLE_POINTER_COUNT}"
            )
        for item in blocks:
            block_id = int(item.get("block_id", -1))
            byte_count = int(item.get("byte_count", -1))
            for key in ("raw_path", "u8_tsv_path", "u16le_tsv_path", "u32le_tsv_path"):
                rel = str(item.get(key, ""))
                if not rel or not (asset_dir / rel).is_file():
                    problems.append(f"referenced data pointer table target file missing block {block_id}: {key}")
            u8_path = asset_dir / str(item.get("u8_tsv_path", ""))
            u16_path = asset_dir / str(item.get("u16le_tsv_path", ""))
            u32_path = asset_dir / str(item.get("u32le_tsv_path", ""))
            if u8_path.is_file() and len(_tsv_data_lines(u8_path)) - 1 != byte_count:
                problems.append(f"referenced data pointer table target u8 row count mismatch block {block_id}")
            if u16_path.is_file() and len(_tsv_data_lines(u16_path)) - 1 != byte_count // 2:
                problems.append(f"referenced data pointer table target u16 row count mismatch block {block_id}")
            if u32_path.is_file() and len(_tsv_data_lines(u32_path)) - 1 != byte_count // 4:
                problems.append(f"referenced data pointer table target u32 row count mismatch block {block_id}")

    pointer_target_index_path = asset_dir / "data" / "referenced_pointer_table_targets.json"
    if not pointer_target_index_path.is_file():
        problems.append("missing referenced ROM pointer table target index")
    else:
        try:
            pointer_target_index = json.loads(pointer_target_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced ROM pointer table target index: {exc}")
            pointer_target_index = []
        blocks = [item for item in pointer_target_index if isinstance(item, dict)] if isinstance(pointer_target_index, list) else []
        if len(blocks) != REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT:
            problems.append(
                "referenced ROM pointer table target block count mismatch: "
                f"{len(blocks)} != {REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_COUNT}"
            )
        for item in blocks:
            block_id = int(item.get("block_id", -1))
            byte_count = int(item.get("byte_count", -1))
            for key in ("raw_path", "u8_tsv_path", "u16le_tsv_path", "u32le_tsv_path"):
                rel = str(item.get(key, ""))
                if not rel or not (asset_dir / rel).is_file():
                    problems.append(f"referenced ROM pointer table target file missing block {block_id}: {key}")
            u8_path = asset_dir / str(item.get("u8_tsv_path", ""))
            u16_path = asset_dir / str(item.get("u16le_tsv_path", ""))
            u32_path = asset_dir / str(item.get("u32le_tsv_path", ""))
            if u8_path.is_file() and len(_tsv_data_lines(u8_path)) - 1 != byte_count:
                problems.append(f"referenced ROM pointer table target u8 row count mismatch block {block_id}")
            if u16_path.is_file() and len(_tsv_data_lines(u16_path)) - 1 != byte_count // 2:
                problems.append(f"referenced ROM pointer table target u16 row count mismatch block {block_id}")
            if u32_path.is_file() and len(_tsv_data_lines(u32_path)) - 1 != byte_count // 4:
                problems.append(f"referenced ROM pointer table target u32 row count mismatch block {block_id}")

    _emit_progress(progress, "common stage: PGM coverage and metadata")
    pgm_stems = {
        path.relative_to(asset_dir).as_posix()[:-4]
        for path in asset_dir.rglob("*.pgm")
    }
    stale_pgm_variant_contracts = sorted(set(EXPECTED_PGM_PALETTE_VARIANT_STEMS) - pgm_stems)
    if stale_pgm_variant_contracts:
        problems.append(f"PGM palette-variant contracts without matching PGM: {stale_pgm_variant_contracts}")
    pgm_without_exact_png: list[str] = []
    pgm_without_exact_bmp: list[str] = []
    for path in asset_dir.rglob("*.pgm"):
        rel_path = path.relative_to(asset_dir).as_posix()
        stem = rel_path[:-4]
        contract = EXPECTED_PGM_PALETTE_VARIANT_STEMS.get(stem)
        exact_png_path = f"{stem}.png"
        exact_bmp_path = f"{stem}.bmp"
        if exact_png_path not in entries_by_path or not (asset_dir / exact_png_path).is_file():
            if not contract:
                pgm_without_exact_png.append(rel_path)
            else:
                variant_paths = [
                    rel
                    for rel, entry in entries_by_path.items()
                    if rel.startswith(f"{stem}_")
                    and rel.endswith(".png")
                    and str(entry.get("kind", "")) == str(contract["png_kind"])
                    and (asset_dir / rel).is_file()
                ]
                if len(variant_paths) != int(contract["png_count"]):
                    problems.append(
                        f"PGM palette PNG variant count mismatch {rel_path}: "
                        f"{len(variant_paths)} != {contract['png_count']}"
                    )
        if exact_bmp_path not in entries_by_path or not (asset_dir / exact_bmp_path).is_file():
            if not contract:
                pgm_without_exact_bmp.append(rel_path)
            else:
                variant_paths = [
                    rel
                    for rel, entry in entries_by_path.items()
                    if rel.startswith(f"{stem}_")
                    and rel.endswith(".bmp")
                    and str(entry.get("kind", "")) == str(contract["bmp_kind"])
                    and (asset_dir / rel).is_file()
                ]
                if len(variant_paths) != int(contract["bmp_count"]):
                    problems.append(
                        f"PGM palette BMP variant count mismatch {rel_path}: "
                        f"{len(variant_paths)} != {contract['bmp_count']}"
                    )
    if pgm_without_exact_png:
        problems.append(f"PGM files without exact PNG or palette-variant contract: {pgm_without_exact_png[:5]}")
    if pgm_without_exact_bmp:
        problems.append(f"PGM files without exact BMP or palette-variant contract: {pgm_without_exact_bmp[:5]}")
    for path in asset_dir.rglob("*.pgm"):
        rel_path = path.relative_to(asset_dir).as_posix()
        try:
            width, height = _pgm_size(path)
        except Exception as exc:
            problems.append(f"invalid PGM {rel_path}: {exc}")
            continue
        metadata = dict((entries_by_path.get(rel_path) or {}).get("metadata", {}) or {})
        if "width" not in metadata or "height" not in metadata:
            problems.append(f"PGM missing width/height metadata: {rel_path}")
        else:
            try:
                expected_size = (int(metadata["width"]), int(metadata["height"]))
            except Exception as exc:
                problems.append(f"PGM invalid width/height metadata {rel_path}: {exc}")
            else:
                if expected_size != (width, height):
                    problems.append(f"PGM metadata size mismatch {rel_path}: {(width, height)} != {expected_size}")
        if "palette_color_format" not in metadata:
            problems.append(f"PGM missing palette/color metadata: {rel_path}")

    _emit_progress(progress, "common stage: PNG metadata and palette checks")
    for path in asset_dir.rglob("*.png"):
        try:
            width, height = _png_size(path)
        except Exception as exc:
            problems.append(f"invalid PNG {path.relative_to(asset_dir)}: {exc}")
            continue
        if width <= 0 or height <= 0:
            problems.append(f"invalid PNG dimensions {path.relative_to(asset_dir)}: {width}x{height}")
        rel_path = path.relative_to(asset_dir).as_posix()
        metadata = dict((entries_by_path.get(rel_path) or {}).get("metadata", {}) or {})
        if "width" not in metadata or "height" not in metadata:
            problems.append(f"PNG missing width/height metadata: {rel_path}")
        else:
            try:
                expected_size = (int(metadata["width"]), int(metadata["height"]))
            except Exception as exc:
                problems.append(f"PNG invalid width/height metadata {rel_path}: {exc}")
            else:
                if expected_size != (width, height):
                    problems.append(f"PNG metadata size mismatch {rel_path}: {(width, height)} != {expected_size}")
        if "palette_color_format" not in metadata:
            problems.append(f"PNG missing palette/color metadata: {rel_path}")
        entry_kind = str((entries_by_path.get(rel_path) or {}).get("kind", ""))
        color_format = str(metadata.get("palette_color_format", ""))
        if color_format == "indexed grayscale visualization":
            if entry_kind not in ALLOWED_GRAYSCALE_IMAGE_KINDS:
                problems.append(f"PNG uses unapproved grayscale visualization kind: {rel_path} ({entry_kind})")
            if not str(metadata.get("palette_role", "")).strip():
                problems.append(f"PNG grayscale visualization lacks palette role: {rel_path}")
        elif color_format in ALLOWED_RGB888_RENDERED_FORMATS:
            pass
        elif color_format and color_format != "GBA BGR555":
            problems.append(f"PNG uses unknown palette/color format: {rel_path} ({color_format})")
        if color_format == "GBA BGR555":
            color_count = int(metadata.get("palette_color_count", 0))
            expected_hash = str(metadata.get("palette_rgb888_sha256", ""))
            if color_count <= 0 or not expected_hash:
                problems.append(f"PNG has invalid BGR555 palette metadata: {rel_path}")
            else:
                try:
                    color_type, palette = _png_palette(path)
                except Exception as exc:
                    problems.append(f"PNG palette audit failed {rel_path}: {exc}")
                else:
                    if color_type != 3:
                        problems.append(f"PNG with BGR555 metadata is not indexed-color: {rel_path}")
                    elif sha256(bytes(component for rgb in palette[:color_count] for component in rgb)).hexdigest() != expected_hash:
                        problems.append(f"PNG PLTE does not match extracted BGR555 palette: {rel_path}")

    _emit_progress(progress, "common stage: BMP metadata and palette checks")
    for path in asset_dir.rglob("*.bmp"):
        try:
            width, height = _bmp_size(path)
        except Exception as exc:
            problems.append(f"invalid BMP {path.relative_to(asset_dir)}: {exc}")
            continue
        if width <= 0 or height <= 0:
            problems.append(f"invalid BMP dimensions {path.relative_to(asset_dir)}: {width}x{height}")
        rel_path = path.relative_to(asset_dir).as_posix()
        metadata = dict((entries_by_path.get(rel_path) or {}).get("metadata", {}) or {})
        if "width" not in metadata or "height" not in metadata:
            problems.append(f"BMP missing width/height metadata: {rel_path}")
        else:
            try:
                expected_size = (int(metadata["width"]), int(metadata["height"]))
            except Exception as exc:
                problems.append(f"BMP invalid width/height metadata {rel_path}: {exc}")
            else:
                if expected_size != (width, height):
                    problems.append(f"BMP metadata size mismatch {rel_path}: {(width, height)} != {expected_size}")
        if "palette_color_format" not in metadata:
            problems.append(f"BMP missing palette/color metadata: {rel_path}")
        entry_kind = str((entries_by_path.get(rel_path) or {}).get("kind", ""))
        color_format = str(metadata.get("palette_color_format", ""))
        if color_format == "indexed grayscale visualization":
            if entry_kind not in ALLOWED_GRAYSCALE_IMAGE_KINDS:
                problems.append(f"BMP uses unapproved grayscale visualization kind: {rel_path} ({entry_kind})")
            if not str(metadata.get("palette_role", "")).strip():
                problems.append(f"BMP grayscale visualization lacks palette role: {rel_path}")
        elif color_format in ALLOWED_RGB888_RENDERED_FORMATS:
            pass
        elif color_format and color_format != "GBA BGR555":
            problems.append(f"BMP uses unknown palette/color format: {rel_path} ({color_format})")
        if color_format == "GBA BGR555":
            color_count = int(metadata.get("palette_color_count", 0))
            expected_hash = str(metadata.get("palette_rgb888_sha256", ""))
            if color_count <= 0 or not expected_hash:
                problems.append(f"BMP has invalid BGR555 palette metadata: {rel_path}")
            else:
                try:
                    bit_count, palette = _bmp_palette(path)
                except Exception as exc:
                    problems.append(f"BMP palette audit failed {rel_path}: {exc}")
                else:
                    if bit_count != 8:
                        problems.append(f"BMP with BGR555 metadata is not 8bpp indexed-color: {rel_path}")
                    elif sha256(bytes(component for rgb in palette[:color_count] for component in rgb)).hexdigest() != expected_hash:
                        problems.append(f"BMP palette table does not match extracted BGR555 palette: {rel_path}")

    _emit_progress(progress, "common stage: representative image checks")
    for rel_path, expected_size in EXPECTED_IMAGE_SIZES.items():
        path = asset_dir / rel_path
        if not path.is_file():
            problems.append(f"missing expected image: {rel_path}")
            continue
        try:
            actual_size = _png_size(path)
        except Exception as exc:
            problems.append(f"invalid expected image {rel_path}: {exc}")
            continue
        if actual_size != expected_size:
            problems.append(f"expected image size mismatch {rel_path}: {actual_size} != {expected_size}")

    for rel_path, min_unique in EXPECTED_VISUAL_VARIETY.items():
        path = asset_dir / rel_path
        if not path.is_file():
            problems.append(f"missing visual variety image: {rel_path}")
            continue
        try:
            unique_count = _png_unique_pixel_count(path, cap=max(4096, int(min_unique)))
        except Exception as exc:
            problems.append(f"visual variety decode failed {rel_path}: {exc}")
            continue
        if unique_count < int(min_unique):
            problems.append(f"visual variety too low {rel_path}: {unique_count} < {min_unique}")

    _emit_progress(progress, "common stage: readable scale and single-color sweeps")
    small_png_without_x4: list[str] = []
    for path in asset_dir.rglob("*.png"):
        rel_path = path.relative_to(asset_dir).as_posix()
        name = path.name
        if (
            "_x4" in name
            or "_x2" in name
            or any(token in name for token in ("contact", "swatch", "tile_indices", "palette_banks"))
        ):
            continue
        try:
            width, height = _png_size(path)
        except Exception as exc:
            problems.append(f"small PNG readable-scale audit failed {rel_path}: {exc}")
            continue
        if width > 96 and height > 96:
            continue
        try:
            unique_count = _png_unique_pixel_count(path, cap=2)
        except Exception as exc:
            problems.append(f"small PNG variety audit failed {rel_path}: {exc}")
            continue
        if unique_count <= 1 and _allowed_single_color_image(rel_path):
            continue
        x4_rel = path.with_name(f"{path.stem}_x4.png").relative_to(asset_dir).as_posix()
        if x4_rel not in entries_by_path or not (asset_dir / x4_rel).is_file():
            small_png_without_x4.append(rel_path)
    if small_png_without_x4:
        problems.append(f"small readable PNG files without x4 companion: {small_png_without_x4[:20]}")

    unexpected_single_color: list[str] = []
    for path in asset_dir.rglob("*.png"):
        rel_path = path.relative_to(asset_dir).as_posix()
        try:
            unique_count = _png_unique_pixel_count(path, cap=2)
        except Exception as exc:
            problems.append(f"single-color PNG audit failed {rel_path}: {exc}")
            continue
        if unique_count <= 1 and not _allowed_single_color_image(rel_path):
            unexpected_single_color.append(rel_path)
    if unexpected_single_color:
        problems.append(f"unexpected single-color PNG files: {unexpected_single_color[:20]}")

    unexpected_single_color_bmp: list[str] = []
    for path in asset_dir.rglob("*.bmp"):
        rel_path = path.relative_to(asset_dir).as_posix()
        try:
            unique_count = _bmp_unique_pixel_count(path, cap=2)
        except Exception as exc:
            problems.append(f"single-color BMP audit failed {rel_path}: {exc}")
            continue
        if unique_count <= 1 and not _allowed_single_color_image(rel_path):
            unexpected_single_color_bmp.append(rel_path)
    if unexpected_single_color_bmp:
        problems.append(f"unexpected single-color BMP files: {unexpected_single_color_bmp[:20]}")

    face_index_path = asset_dir / "graphics" / "face_portraits" / "resources.json"
    if not face_index_path.is_file():
        problems.append("missing face portrait index")
    else:
        try:
            face_index = json.loads(face_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid face portrait index: {exc}")
            face_index = {}
        face_resources = list(face_index.get("resources", []) or []) if isinstance(face_index, dict) else []
        if len(face_resources) != 592:
            problems.append(f"face portrait resource count mismatch: {len(face_resources)} != 592")
        face_by_id = {int(item.get("face_index", -1)): item for item in face_resources if isinstance(item, dict)}
        contact = dict(face_index.get("contact_sheet", {}) or {}) if isinstance(face_index, dict) else {}
        contact_actual = (
            int(contact.get("face_columns", -1)),
            int(contact.get("face_rows", -1)),
            int(contact.get("face_width", -1)),
            int(contact.get("face_height", -1)),
            str(contact.get("contact_sheet_order", "")),
        )
        contact_expected = (32, 19, 40, 48, "face_index row-major, 32 columns")
        if contact_actual != contact_expected:
            problems.append(f"face portrait contact-sheet metadata mismatch: {contact_actual} != {contact_expected}")
        contact_png_rel = str(contact.get("contact_sheet_png_path", ""))
        contact_x2_png_rel = str(contact.get("contact_sheet_x2_png_path", ""))
        contact_png_path = asset_dir / contact_png_rel
        if not contact_png_path.is_file():
            problems.append(f"missing face portrait contact-sheet PNG: {contact_png_rel}")
        else:
            try:
                contact_image = _png_rgb_image(contact_png_path)
            except Exception as exc:
                problems.append(f"face portrait contact-sheet RGB decode failed: {exc}")
                contact_image = ()
            if contact_image:
                blank = tuple(tuple((0, 0, 0) for _x in range(40)) for _y in range(48))
                for face_index_value in range(32 * 19):
                    cell_x = (face_index_value % 32) * 40
                    cell_y = (face_index_value // 32) * 48
                    if face_index_value < 592:
                        item = dict(face_by_id.get(face_index_value, {}) or {})
                        face_png_rel = str(item.get("image_png_path", ""))
                        face_png_path = asset_dir / face_png_rel
                        if not face_png_path.is_file():
                            problems.append(f"face portrait PNG missing for contact sheet: {face_png_rel}")
                            continue
                        try:
                            face_image = _png_rgb_image(face_png_path)
                        except Exception as exc:
                            problems.append(f"face portrait PNG decode failed {face_png_rel}: {exc}")
                            continue
                        _check_rgb_fixed_cell(
                            problems,
                            contact_image,
                            face_image,
                            x=cell_x,
                            y=cell_y,
                            cell_width=40,
                            cell_height=48,
                            label=f"face {face_index_value:03d}",
                        )
                        if face_index_value == 591:
                            if str(item.get("image_x4_png_path", "")):
                                problems.append("single-color face 591 unexpectedly has x4 PNG path")
                        elif not str(item.get("image_x4_png_path", "")).endswith("_x4.png"):
                            problems.append(f"face portrait readable x4 PNG path missing for {face_index_value:03d}")
                    else:
                        _check_rgb_fixed_cell(
                            problems,
                            contact_image,
                            blank,
                            x=cell_x,
                            y=cell_y,
                            cell_width=40,
                            cell_height=48,
                            label=f"face blank cell {face_index_value:03d}",
                        )
                contact_x2_png_path = asset_dir / contact_x2_png_rel
                if not contact_x2_png_path.is_file():
                    problems.append(f"missing face portrait contact-sheet x2 PNG: {contact_x2_png_rel}")
                else:
                    try:
                        contact_x2_image = _png_rgb_image(contact_x2_png_path)
                    except Exception as exc:
                        problems.append(f"face portrait contact-sheet x2 RGB decode failed: {exc}")
                    else:
                        _check_rgb_scaled_image(
                            problems,
                            contact_x2_image,
                            contact_image,
                            scale=2,
                            label="face portrait contact_sheet_x2.png",
                        )

    city_info_index_path = asset_dir / "graphics" / "city_info" / "resources.json"
    if not city_info_index_path.is_file():
        problems.append("missing city-info graphics index")
    else:
        try:
            city_info_index = json.loads(city_info_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid city-info graphics index: {exc}")
            city_info_index = {}
        city_resources = list(city_info_index.get("resources", []) or []) if isinstance(city_info_index, dict) else []
        if len(city_resources) != 13:
            problems.append(f"city-info resource count mismatch: {len(city_resources)} != 13")
        by_id = {int(item.get("resource_id", -1)): item for item in city_resources if isinstance(item, dict)}
        for resource_id in range(6):
            item = dict(by_id.get(resource_id, {}) or {})
            actual = (
                int(item.get("tile_columns", -1)),
                int(item.get("tile_rows", -1)),
                int(item.get("width", -1)),
                int(item.get("height", -1)),
                str(item.get("layout_role", "")),
                str(item.get("display_layout_role", "")),
                int(item.get("logical_columns", -1)),
                int(item.get("logical_rows", -1)),
                int(item.get("metatile_columns", -1)),
                int(item.get("metatile_rows", -1)),
                int(item.get("metatile_width_tiles", -1)),
                int(item.get("metatile_height_tiles", -1)),
                int(item.get("display_page_count", -1)),
            )
            expected = (
                32,
                4,
                256,
                32,
                "city_info_page_16x1_2x4_metatile_pages",
                "game_internal_16x1_city_info_page_strip",
                16,
                1,
                16,
                1,
                2,
                4,
                2,
            )
            if actual != expected:
                problems.append(f"city-info page layout metadata mismatch resource {resource_id:02d}: {actual} != {expected}")
            raw_path = asset_dir / str(item.get("path", ""))
            display_pages = [dict(page) for page in list(item.get("display_pages", []) or []) if isinstance(page, dict)]
            if not raw_path.is_file() or len(display_pages) != 2:
                problems.append(f"city-info page files missing resource {resource_id:02d}")
                continue
            try:
                raw_bytes = raw_path.read_bytes()
                expected_images = _city_info_page_images_from_4bpp(raw_bytes)
            except Exception as exc:
                problems.append(f"city-info page image decode failed resource {resource_id:02d}: {exc}")
                continue
            variants = list(item.get("palette_variant_paths", []) or [])
            if len(variants) != 8:
                problems.append(f"city-info page palette variant count mismatch resource {resource_id:02d}: {len(variants)} != 8")
                continue
            for page in display_pages:
                page_id = int(page.get("page_id", -1))
                if not 0 <= page_id < len(expected_images):
                    problems.append(f"city-info page id mismatch resource {resource_id:02d}: {page_id}")
                    continue
                page_actual = (
                    int(page.get("tile_columns", -1)),
                    int(page.get("tile_rows", -1)),
                    int(page.get("width", -1)),
                    int(page.get("height", -1)),
                )
                page_expected = (32, 4, 256, 32)
                if page_actual != page_expected:
                    problems.append(f"city-info display page metadata mismatch resource {resource_id:02d} page {page_id}: {page_actual} != {page_expected}")
                pgm_path = asset_dir / str(page.get("tile_sheet_pgm_path", ""))
                if not pgm_path.is_file():
                    problems.append(f"city-info page PGM missing resource {resource_id:02d} page {page_id}")
                    continue
                try:
                    actual_image = _pgm_image(pgm_path)
                except Exception as exc:
                    problems.append(f"city-info page PGM decode failed resource {resource_id:02d} page {page_id}: {exc}")
                    continue
                expected_image = expected_images[page_id]
                if actual_image != expected_image:
                    problems.append(f"city-info page image tile order mismatch resource {resource_id:02d} page {page_id}")
                page_start = page_id * 0x1000
                page_end = page_start + 0x1000
                linear_32x4_image = _tile_sheet_image_from_4bpp(raw_bytes[page_start:page_end], columns=32)
                if actual_image == linear_32x4_image:
                    problems.append(f"city-info page still uses linear 32x4 tile order resource {resource_id:02d} page {page_id}")
                page_variants = [
                    dict(variant)
                    for variant in variants
                    if int(dict(variant).get("page_id", -1)) == page_id
                ]
                if len(page_variants) != 4:
                    problems.append(f"city-info page palette variant count mismatch resource {resource_id:02d} page {page_id}: {len(page_variants)} != 4")
                    continue
                for variant in page_variants:
                    png_rel = str(variant.get("png_path", ""))
                    png_path = asset_dir / png_rel
                    if not png_path.is_file():
                        problems.append(f"city-info page PNG missing resource {resource_id:02d} page {page_id}: {png_rel}")
                        continue
                    if not str(variant.get("x4_png_path", "")).endswith("_x4.png"):
                        problems.append(f"city-info page x4 PNG path missing resource {resource_id:02d} page {page_id}: {png_rel}")
                        continue
                    try:
                        png_image = _png_index_image(png_path)
                    except Exception as exc:
                        problems.append(f"city-info page PNG decode failed resource {resource_id:02d} page {page_id}: {exc}")
                        continue
                    if png_image != expected_image:
                        problems.append(f"city-info page PNG tile order mismatch resource {resource_id:02d} page {page_id}: {png_rel}")
        for resource_id in range(6, 13):
            item = dict(by_id.get(resource_id, {}) or {})
            variants = list(item.get("palette_variant_paths", []) or [])
            if len(variants) != 4:
                problems.append(f"city-info small-strip palette variant count mismatch resource {resource_id:02d}: {len(variants)} != 4")
                continue
            for variant in variants:
                if not str(dict(variant).get("x4_png_path", "")).endswith("_x4.png"):
                    problems.append(f"city-info small-strip x4 path missing resource {resource_id:02d}")
                    break
        contact = dict(city_info_index.get("contact_sheet", {}) or {}) if isinstance(city_info_index, dict) else {}
        contact_actual = (
            int(contact.get("display_page_columns", -1)),
            int(contact.get("palette_rows", -1)),
            int(contact.get("cell_width", -1)),
            int(contact.get("cell_height", -1)),
        )
        contact_expected = (19, 4, 256, 32)
        if contact_actual != contact_expected:
            problems.append(f"city-info contact-sheet metadata mismatch: {contact_actual} != {contact_expected}")
        if str(contact.get("contact_sheet_order", "")) != "palette rows, game-display-page columns":
            problems.append(f"city-info contact-sheet order metadata mismatch: {contact.get('contact_sheet_order', '')}")
        contact_slots = [dict(slot) for slot in list(contact.get("display_page_slots", []) or []) if isinstance(slot, dict)]
        if len(contact_slots) != 19:
            problems.append(f"city-info contact-sheet slot count mismatch: {len(contact_slots)} != 19")
        contact_png_rel = str(contact.get("contact_sheet_png_path", ""))
        contact_x2_png_rel = str(contact.get("contact_sheet_x2_png_path", ""))
        contact_png_path = asset_dir / contact_png_rel
        if not contact_png_path.is_file():
            problems.append(f"missing city-info contact-sheet PNG: {contact_png_rel}")
        else:
            try:
                contact_image = _png_rgb_image(contact_png_path)
            except Exception as exc:
                problems.append(f"city-info contact-sheet RGB decode failed: {exc}")
                contact_image = ()
            if contact_image:
                for palette_id in range(4):
                    for slot in contact_slots:
                        slot_id = int(slot.get("slot_id", -1))
                        resource_id = int(slot.get("resource_id", -1))
                        page_id = int(slot.get("page_id", -1))
                        item = dict(by_id.get(resource_id, {}) or {})
                        variants = {
                            (
                                int(dict(variant).get("palette_id", -1)),
                                int(dict(variant).get("page_id", 0)),
                            ): dict(variant)
                            for variant in list(item.get("palette_variant_paths", []) or [])
                            if isinstance(variant, dict)
                        }
                        variant = variants.get((palette_id, page_id))
                        if not variant:
                            problems.append(f"city-info contact-sheet source variant missing resource {resource_id:02d} page {page_id} palette {palette_id:02d}")
                            continue
                        variant_png_rel = str(variant.get("png_path", ""))
                        variant_png_path = asset_dir / variant_png_rel
                        if not variant_png_path.is_file():
                            problems.append(f"city-info contact-sheet source PNG missing: {variant_png_rel}")
                            continue
                        try:
                            variant_image = _png_rgb_image(variant_png_path)
                        except Exception as exc:
                            problems.append(f"city-info contact-sheet source PNG decode failed {variant_png_rel}: {exc}")
                            continue
                        _check_rgb_fixed_cell(
                            problems,
                            contact_image,
                            variant_image,
                            x=slot_id * 256,
                            y=palette_id * 32,
                            cell_width=256,
                            cell_height=32,
                            label=f"resource {resource_id:02d} page {page_id} palette {palette_id:02d}",
                        )
                contact_x2_png_path = asset_dir / contact_x2_png_rel
                if not contact_x2_png_path.is_file():
                    problems.append(f"missing city-info contact-sheet x2 PNG: {contact_x2_png_rel}")
                else:
                    try:
                        contact_x2_image = _png_rgb_image(contact_x2_png_path)
                    except Exception as exc:
                        problems.append(f"city-info contact-sheet x2 RGB decode failed: {exc}")
                    else:
                        _check_rgb_scaled_image(
                            problems,
                            contact_x2_image,
                            contact_image,
                            scale=2,
                            label="city-info contact_sheet_x2.png",
                        )

    battle_backgrounds: list[dict[str, Any]] = []
    battle_background_index_path = asset_dir / "graphics" / "battle_backgrounds.json"
    if not battle_background_index_path.is_file():
        problems.append("missing battle background index")
    else:
        try:
            battle_background_index = json.loads(battle_background_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle background index: {exc}")
            battle_background_index = []
        battle_backgrounds = [item for item in battle_background_index if isinstance(item, dict)] if isinstance(battle_background_index, list) else []
        full_background_count = sum(1 for item in battle_backgrounds if bool(item.get("has_full_background_image", False)))
        visual_layer_count = sum(1 for item in battle_backgrounds if bool(item.get("visual_layer_paths", {}) or {}))
        if len(battle_backgrounds) != 147:
            problems.append(f"battle background index count mismatch: {len(battle_backgrounds)} != 147")
        if full_background_count != 131:
            problems.append(f"battle full-background count mismatch: {full_background_count} != 131")
        if visual_layer_count != 16:
            problems.append(f"battle visual-layer count mismatch: {visual_layer_count} != 16")

    battle_background_contact_path = asset_dir / "graphics" / "battle_background_contact_sheets.json"
    if not battle_background_contact_path.is_file():
        problems.append("missing battle background contact-sheet index")
    else:
        try:
            contact_index = json.loads(battle_background_contact_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle background contact-sheet index: {exc}")
            contact_index = {}
        full = dict(contact_index.get("full_backgrounds", {}) or {}) if isinstance(contact_index, dict) else {}
        visual = dict(contact_index.get("visual_layers", {}) or {}) if isinstance(contact_index, dict) else {}
        if int(full.get("background_count", -1)) != 131 or not str(full.get("png_path", "")).endswith(".png"):
            problems.append("battle full-background contact-sheet metadata mismatch")
        if int(visual.get("visual_layer_count", -1)) != 16 or not str(visual.get("png_path", "")).endswith(".png"):
            problems.append("battle visual-layer contact-sheet metadata mismatch")
        if battle_backgrounds:
            full_background_paths = [
                str(item.get("background_png_path", ""))
                for item in battle_backgrounds
                if bool(item.get("has_full_background_image", False))
            ]
            _check_index_contact_sheet_sources(
                problems,
                asset_dir=asset_dir,
                contact_png_rel=str(full.get("png_path", "")),
                source_png_rels=full_background_paths,
                columns=int(full.get("contact_columns", -1)),
                cell_width=80,
                cell_height=88,
                label="battle full-background",
            )
            visual_layer_paths = [
                str(dict(item.get("visual_layer_paths", {}) or {}).get("visual_layer_png_path", ""))
                for item in battle_backgrounds
                if bool(item.get("visual_layer_paths", {}) or {})
            ]
            _check_index_contact_sheet_sources(
                problems,
                asset_dir=asset_dir,
                contact_png_rel=str(visual.get("png_path", "")),
                source_png_rels=visual_layer_paths,
                columns=int(visual.get("contact_columns", -1)),
                cell_width=160,
                cell_height=88,
                label="battle visual-layer",
            )

    battle_terrain_layer_contact_path = asset_dir / "graphics" / "battle_terrain_layers" / "contact_sheets.json"
    if not battle_terrain_layer_contact_path.is_file():
        problems.append("missing battle terrain-layer contact-sheet index")
    else:
        try:
            layer_contact_index = json.loads(battle_terrain_layer_contact_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle terrain-layer contact-sheet index: {exc}")
            layer_contact_index = {}
        if len(layer_contact_index) != 6:
            problems.append(f"battle terrain-layer contact-sheet count mismatch: {len(layer_contact_index)} != 6")
        expected_layer_counts = {
            "compact_raw": 51,
            "compact_low": 51,
            "compact_high": 51,
            "direct_raw": 96,
            "direct_low": 96,
            "direct_high": 96,
        }
        for key, expected_count in expected_layer_counts.items():
            item = dict(layer_contact_index.get(key, {}) or {}) if isinstance(layer_contact_index, dict) else {}
            if int(item.get("map_count", -1)) != expected_count or not str(item.get("png_path", "")).endswith(".png"):
                problems.append(f"battle terrain-layer contact-sheet metadata mismatch {key}")
            if battle_backgrounds:
                family, layer_name = key.split("_", 1)
                source_png_rels = []
                for background in battle_backgrounds:
                    if str(background.get("family", "")) != family:
                        continue
                    terrain_paths = dict(background.get("terrain_layer_paths", {}) or {})
                    png_rel = str(terrain_paths.get(f"{layer_name}_png_path", ""))
                    if png_rel:
                        source_png_rels.append(png_rel)
                if len(source_png_rels) != expected_count:
                    problems.append(f"battle terrain-layer contact source count mismatch {key}: {len(source_png_rels)} != {expected_count}")
                _check_index_contact_sheet_sources(
                    problems,
                    asset_dir=asset_dir,
                    contact_png_rel=str(item.get("png_path", "")),
                    source_png_rels=source_png_rels,
                    columns=int(item.get("contact_columns", -1)),
                    cell_width=160,
                    cell_height=88,
                    label=f"battle terrain-layer {key}",
                )

    battle_terrain_resources: list[dict[str, Any]] = []
    battle_terrain_grid_resources: list[dict[str, Any]] = []
    battle_terrain_background_resources: list[dict[str, Any]] = []
    battle_terrain_resource_index_path = asset_dir / "graphics" / "battle_terrain_resources.json"
    if not battle_terrain_resource_index_path.is_file():
        problems.append("missing battle terrain resource visual index")
    else:
        try:
            battle_terrain_resource_index = json.loads(battle_terrain_resource_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle terrain resource visual index: {exc}")
            battle_terrain_resource_index = []
        battle_terrain_resources = [item for item in battle_terrain_resource_index if isinstance(item, dict)] if isinstance(battle_terrain_resource_index, list) else []
        battle_terrain_grid_resources = [item for item in battle_terrain_resources if item.get("layout_role") == "battle_terrain_resource_20x11_byte_grid"]
        battle_terrain_background_resources = [item for item in battle_terrain_resources if item.get("layout_role") == "battle_terrain_resource_10x11_4bpp_background"]
        if len(battle_terrain_resources) != 272:
            problems.append(f"battle terrain resource visual index count mismatch: {len(battle_terrain_resources)} != 272")
        if len(battle_terrain_grid_resources) != 184:
            problems.append(f"battle terrain grid resource count mismatch: {len(battle_terrain_grid_resources)} != 184")
        if len(battle_terrain_background_resources) != 88:
            problems.append(f"battle terrain background resource count mismatch: {len(battle_terrain_background_resources)} != 88")
        for resource_id, expected in {
            0x000: ("battle_terrain_resource_20x11_byte_grid", 160, 88, "grid_png_path"),
            0x0B0: ("battle_terrain_resource_10x11_4bpp_background", 80, 88, "background_png_path"),
        }.items():
            item = next((entry for entry in battle_terrain_resources if int(entry.get("resource_index", -1)) == resource_id), {})
            actual = (
                str(item.get("layout_role", "")),
                int(item.get("width", -1)) if "width" in item else (160 if str(item.get("grid_png_path", "")) else 80),
                int(item.get("height", -1)) if "height" in item else (88 if item else -1),
                bool(str(item.get(expected[3], "")).endswith(".png")),
            )
            if actual[0] != expected[0] or actual[1] != expected[1] or actual[2] != expected[2] or not actual[3]:
                problems.append(f"battle terrain resource visual metadata mismatch {resource_id:03X}: {actual} != {expected}")

    battle_terrain_resource_contact_path = asset_dir / "graphics" / "battle_terrain_resource_contact_sheets.json"
    if not battle_terrain_resource_contact_path.is_file():
        problems.append("missing battle terrain-resource contact-sheet index")
    else:
        try:
            terrain_resource_contacts = json.loads(battle_terrain_resource_contact_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle terrain-resource contact-sheet index: {exc}")
            terrain_resource_contacts = {}
        grid = dict(terrain_resource_contacts.get("grid_resources", {}) or {}) if isinstance(terrain_resource_contacts, dict) else {}
        background = dict(terrain_resource_contacts.get("background_resources", {}) or {}) if isinstance(terrain_resource_contacts, dict) else {}
        if int(grid.get("resource_count", -1)) != 184 or not str(grid.get("png_path", "")).endswith(".png"):
            problems.append("battle terrain grid-resource contact-sheet metadata mismatch")
        if int(background.get("resource_count", -1)) != 88 or not str(background.get("png_path", "")).endswith(".png"):
            problems.append("battle terrain background-resource contact-sheet metadata mismatch")
        if battle_terrain_grid_resources:
            grid_paths = [
                str(item.get("grid_png_path", ""))
                for item in sorted(battle_terrain_grid_resources, key=lambda entry: int(entry.get("resource_index", -1)))
            ]
            _check_index_contact_sheet_sources(
                problems,
                asset_dir=asset_dir,
                contact_png_rel=str(grid.get("png_path", "")),
                source_png_rels=grid_paths,
                columns=int(grid.get("contact_columns", -1)),
                cell_width=160,
                cell_height=88,
                label="battle terrain grid-resource",
            )
        if battle_terrain_background_resources:
            background_paths = [
                str(item.get("background_png_path", ""))
                for item in sorted(battle_terrain_background_resources, key=lambda entry: int(entry.get("resource_index", -1)))
            ]
            _check_index_contact_sheet_sources(
                problems,
                asset_dir=asset_dir,
                contact_png_rel=str(background.get("png_path", "")),
                source_png_rels=background_paths,
                columns=int(background.get("contact_columns", -1)),
                cell_width=80,
                cell_height=88,
                label="battle terrain background-resource",
            )

    native_tilemap_index_path = asset_dir / "graphics" / "native_display" / "native_tile_table_0826524c" / "resources.json"
    native_embedded_index_path = asset_dir / "graphics" / "native_display" / "embedded_4bpp_08281608" / "resources.json"
    if not native_embedded_index_path.is_file():
        problems.append("missing native embedded 4bpp index")
    else:
        try:
            native_embedded_index = json.loads(native_embedded_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native embedded 4bpp index: {exc}")
            native_embedded_index = {}
        contact = dict(native_embedded_index.get("contact_sheet", {}) or {}) if isinstance(native_embedded_index, dict) else {}
        resources = list(native_embedded_index.get("resources", []) or []) if isinstance(native_embedded_index, dict) else []
        if int(native_embedded_index.get("resource_count", -1)) != 25:
            problems.append("native embedded 4bpp resource count mismatch")
        contact_actual = (
            int(contact.get("contact_columns", -1)),
            int(contact.get("contact_rows", -1)),
            int(contact.get("cell_width", -1)),
            int(contact.get("cell_height", -1)),
            str(contact.get("contact_sheet_order", "")),
        )
        contact_expected = (5, 5, 40, 40, "resource_id row-major, 5 columns")
        if contact_actual != contact_expected or not str(contact.get("contact_sheet_png_path", "")).endswith(".png"):
            problems.append(f"native embedded 4bpp contact-sheet metadata mismatch: {contact_actual} != {contact_expected}")
        if len(resources) != 25:
            problems.append(f"native embedded 4bpp index resource list mismatch: {len(resources)} != 25")
        by_id = {int(item.get("resource_id", -1)): item for item in resources if isinstance(item, dict)}
        contact_png_rel = str(contact.get("contact_sheet_png_path", ""))
        contact_png_path = asset_dir / contact_png_rel
        if not contact_png_path.is_file():
            problems.append(f"missing native embedded 4bpp contact-sheet PNG: {contact_png_rel}")
        else:
            try:
                contact_image = _png_rgb_image(contact_png_path)
            except Exception as exc:
                problems.append(f"native embedded 4bpp contact-sheet RGB decode failed: {exc}")
                contact_image = ()
            if contact_image:
                for resource_id in range(25):
                    item = dict(by_id.get(resource_id, {}) or {})
                    png_rel = str(item.get("image_png_path", ""))
                    png_path = asset_dir / png_rel
                    if not png_path.is_file():
                        problems.append(f"native embedded 4bpp PNG missing for contact sheet: {png_rel}")
                        continue
                    try:
                        resource_image = _png_rgb_image(png_path)
                    except Exception as exc:
                        problems.append(f"native embedded 4bpp PNG decode failed {png_rel}: {exc}")
                        continue
                    _check_rgb_fixed_cell(
                        problems,
                        contact_image,
                        resource_image,
                        x=(resource_id % 5) * 40,
                        y=(resource_id // 5) * 40,
                        cell_width=40,
                        cell_height=40,
                        label=f"native embedded 4bpp resource {resource_id:02d}",
                    )
        for resource_id in (0, 23):
            item = by_id.get(resource_id) or {}
            if not str(item.get("image_x4_png_path", "")).endswith("_x4.png"):
                problems.append(f"native embedded 4bpp readable x4 path missing for resource {resource_id}")
        if str((by_id.get(24) or {}).get("image_x4_png_path", "")):
            problems.append("native embedded 4bpp single-color resource 24 unexpectedly has x4 path")

    if not native_tilemap_index_path.is_file():
        problems.append("missing native 0x0826524C display-map index")
    else:
        try:
            native_tilemap_index = json.loads(native_tilemap_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native 0x0826524C display-map index: {exc}")
            native_tilemap_index = {}
        partial_maps = list(native_tilemap_index.get("partial_tilemap_images", []) or []) if isinstance(native_tilemap_index, dict) else []
        if len(partial_maps) != 2:
            problems.append(f"native 0x0826524C partial tilemap count mismatch: {len(partial_maps)} != 2")
        by_name = {str(item.get("name", "")): item for item in partial_maps if isinstance(item, dict)}
        expected_partial_maps = {
            "resource_02_map_03": (30, 6, 240, 48),
            "resource_00_map_01": (20, 6, 160, 48),
        }
        for name, (expected_w_tiles, expected_h_tiles, expected_width, expected_height) in expected_partial_maps.items():
            item = by_name.get(name) or {}
            actual = (
                int(item.get("map_width_tiles", -1)),
                int(item.get("map_height_tiles", -1)),
                int(item.get("width", -1)),
                int(item.get("height", -1)),
            )
            expected = (expected_w_tiles, expected_h_tiles, expected_width, expected_height)
            if actual != expected:
                problems.append(f"native 0x0826524C display-map dimensions mismatch {name}: {actual} != {expected}")
            variants = list(item.get("palette_variant_paths", []) or []) if isinstance(item, dict) else []
            if len(variants) != 3:
                problems.append(f"native 0x0826524C display-map palette variant count mismatch {name}: {len(variants)} != 3")
            elif any(not str(dict(variant).get("x4_png_path", "")).endswith("_x4.png") for variant in variants):
                problems.append(f"native 0x0826524C display-map x4 path missing {name}")
        resources = list(native_tilemap_index.get("resources", []) or []) if isinstance(native_tilemap_index, dict) else []
        by_id = {int(item.get("resource_id", -1)): item for item in resources if isinstance(item, dict)}
        expected_raw_maps = {
            1: (20, 6, 120, "native_pointer_table_partial_bg_screen_map"),
            3: (30, 6, 180, "native_pointer_table_partial_bg_screen_map"),
        }
        for resource_id, expected in expected_raw_maps.items():
            item = by_id.get(resource_id) or {}
            actual = (
                int(item.get("tilemap_width_tiles", -1)),
                int(item.get("tilemap_height_tiles", -1)),
                int(item.get("tilemap_entry_count", -1)),
                str(item.get("tilemap_layout_role", "")),
            )
            if actual != expected:
                problems.append(f"native 0x0826524C raw partial map metadata mismatch resource {resource_id}: {actual} != {expected}")
            if not str(item.get("tile_index_png_path", "")).endswith(".png") or not str(item.get("palette_bank_png_path", "")).endswith(".png"):
                problems.append(f"native 0x0826524C raw partial map common paths missing resource {resource_id}")

    native_63714_index_path = asset_dir / "graphics" / "native_display" / "native_tile_table_08263714" / "resources.json"
    if not native_63714_index_path.is_file():
        problems.append("missing native 0x08263714 tile index")
    else:
        try:
            native_63714_index = json.loads(native_63714_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native 0x08263714 tile index: {exc}")
            native_63714_index = {}
        resources = list(native_63714_index.get("resources", []) or []) if isinstance(native_63714_index, dict) else []
        by_id = {int(item.get("resource_id", -1)): item for item in resources if isinstance(item, dict)}
        for resource_id in (8, 9):
            item = by_id.get(resource_id) or {}
            _check_native_metatile_strip(
                problems,
                asset_dir,
                item,
                f"native_tile_table_08263714 resource {resource_id}",
                raw_key="raw_path",
                pgm_key="tile_sheet_pgm_path",
            )
        expected_small_maps = {
            11: (10, 7, 70),
            12: (10, 7, 70),
            13: (20, 7, 140),
            14: (20, 7, 140),
            16: (10, 7, 70),
            17: (10, 7, 70),
            18: (20, 7, 140),
            19: (20, 7, 140),
            21: (10, 7, 70),
            22: (10, 7, 70),
            23: (20, 7, 140),
            24: (20, 7, 140),
            26: (10, 7, 70),
            27: (10, 7, 70),
            28: (20, 7, 140),
            29: (20, 7, 140),
            31: (10, 7, 70),
            32: (10, 7, 70),
            33: (20, 7, 140),
            34: (20, 7, 140),
            36: (10, 7, 70),
            37: (10, 7, 70),
            38: (20, 7, 140),
            39: (20, 7, 140),
        }
        for resource_id, (expected_w_tiles, expected_h_tiles, expected_entries) in expected_small_maps.items():
            item = by_id.get(resource_id) or {}
            actual = (
                int(item.get("tilemap_width_tiles", -1)),
                int(item.get("tilemap_height_tiles", -1)),
                int(item.get("tilemap_entry_count", -1)),
                str(item.get("tilemap_layout_role", "")),
            )
            expected = (expected_w_tiles, expected_h_tiles, expected_entries, "native_tile_table_08263714_small_bg_screen_map")
            if actual != expected:
                problems.append(f"native 0x08263714 small tilemap metadata mismatch resource {resource_id}: {actual} != {expected}")
            if not str(item.get("tile_index_png_path", "")).endswith(".png") or not str(item.get("palette_bank_png_path", "")).endswith(".png"):
                problems.append(f"native 0x08263714 small tilemap common paths missing resource {resource_id}")

    expected_native_bg_tilemaps = {
        "native_bg_table_0823bb00": 4,
        "native_bg_table_08281b6c": 5,
        "native_bg_table_08281f98": 4,
        "native_bg_table_082829bc": 10,
        "native_bg_table_08285430": 19,
        "native_bg_table_08286618": 2,
    }
    expected_native_tile_sheets = {
        "native_bg_table_0823bb00": 4,
        "native_bg_table_08281b6c": 5,
        "native_bg_table_08281f98": 4,
        "native_bg_table_082829bc": 10,
        "native_bg_table_08285430": 37,
        "native_bg_table_08286618": 2,
        "native_tile_table_08263714": 16,
        "native_tile_table_0826524c": 3,
    }
    for table_name, expected_count in expected_native_bg_tilemaps.items():
        index_path = asset_dir / "graphics" / "native_display" / table_name / "resources.json"
        if not index_path.is_file():
            problems.append(f"missing native pointer-table index for tilemaps: {table_name}")
            continue
        try:
            table_index = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native pointer-table tilemap index {table_name}: {exc}")
            table_index = {}
        resources = list(table_index.get("resources", []) or []) if isinstance(table_index, dict) else []
        tilemaps = [
            item for item in resources
            if isinstance(item, dict) and int(item.get("size_to_next_pointer", -1)) == 1200
        ]
        if len(tilemaps) != expected_count:
            problems.append(f"native pointer-table 30x20 tilemap count mismatch {table_name}: {len(tilemaps)} != {expected_count}")
        for item in tilemaps:
            resource_id = int(item.get("resource_id", -1))
            actual = (
                int(item.get("tilemap_width_tiles", -1)),
                int(item.get("tilemap_height_tiles", -1)),
                int(item.get("tilemap_entry_count", -1)),
                str(item.get("tilemap_layout_role", "")),
            )
            expected = (30, 20, 600, "native_pointer_table_30x20_bg_screen_map")
            if actual != expected:
                problems.append(f"native pointer-table tilemap metadata mismatch {table_name} resource {resource_id}: {actual} != {expected}")
            if not str(item.get("tile_index_png_path", "")).endswith(".png") or not str(item.get("palette_bank_png_path", "")).endswith(".png"):
                problems.append(f"native pointer-table tilemap common paths missing {table_name} resource {resource_id}")

    for table_name, expected_count in expected_native_tile_sheets.items():
        index_path = asset_dir / "graphics" / "native_display" / table_name / "resources.json"
        if not index_path.is_file():
            problems.append(f"missing native pointer-table index for tile sheets: {table_name}")
            continue
        try:
            table_index = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native pointer-table tile-sheet index {table_name}: {exc}")
            table_index = {}
        resources = list(table_index.get("resources", []) or []) if isinstance(table_index, dict) else []
        tile_sheets = [
            item for item in resources
            if isinstance(item, dict) and str(item.get("tile_sheet_pgm_path", "")).endswith(".pgm")
        ]
        if len(tile_sheets) != expected_count:
            problems.append(f"native pointer-table tile-sheet count mismatch {table_name}: {len(tile_sheets)} != {expected_count}")
        for item in tile_sheets:
            resource_id = int(item.get("resource_id", -1))
            if not str(item.get("tile_sheet_bmp_path", "")).endswith(".bmp") or not str(item.get("tile_sheet_png_path", "")).endswith(".png"):
                problems.append(f"native pointer-table tile-sheet common paths missing {table_name} resource {resource_id}")
            tile_png_rel = str(item.get("tile_sheet_png_path", ""))
            if tile_png_rel:
                tile_png_path = asset_dir / tile_png_rel
                try:
                    width, height = _png_size(tile_png_path)
                    unique_count = _png_unique_pixel_count(tile_png_path, cap=2)
                except Exception as exc:
                    problems.append(f"native pointer-table tile-sheet x4 audit failed {table_name} resource {resource_id}: {exc}")
                else:
                    if (width <= 96 or height <= 96) and unique_count > 1:
                        if not str(item.get("tile_sheet_x4_png_path", "")).endswith("_x4.png"):
                            problems.append(f"native pointer-table tile-sheet x4 path missing {table_name} resource {resource_id}")
            for variant in list(item.get("tile_sheet_palette_variant_paths", []) or []):
                variant_dict = dict(variant)
                variant_png_rel = str(variant_dict.get("png_path", ""))
                if not variant_png_rel:
                    continue
                variant_png_path = asset_dir / variant_png_rel
                try:
                    width, height = _png_size(variant_png_path)
                    unique_count = _png_unique_pixel_count(variant_png_path, cap=2)
                except Exception as exc:
                    problems.append(f"native pointer-table tile-sheet palette x4 audit failed {table_name} resource {resource_id}: {exc}")
                else:
                    if (width <= 96 or height <= 96) and unique_count > 1:
                        if not str(variant_dict.get("x4_png_path", "")).endswith("_x4.png"):
                            problems.append(f"native pointer-table tile-sheet palette x4 path missing {table_name} resource {resource_id}")

    native_0823bb00_index_path = asset_dir / "graphics" / "native_display" / "native_bg_table_0823bb00" / "resources.json"
    if not native_0823bb00_index_path.is_file():
        problems.append("missing native 0x0823BB00 explicit tilemap index")
    else:
        try:
            native_0823bb00_index = json.loads(native_0823bb00_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native 0x0823BB00 explicit tilemap index: {exc}")
            native_0823bb00_index = {}
        screen_images = list(native_0823bb00_index.get("screen_images", []) or []) if isinstance(native_0823bb00_index, dict) else []
        if any(int(item.get("pair_id", -1)) == 6 for item in screen_images if isinstance(item, dict)):
            problems.append("native 0x0823BB00 pair 06 should use explicit palette_0823bb20, not table-wide palette windows")
        explicit_images = list(native_0823bb00_index.get("explicit_tilemap_images", []) or []) if isinstance(native_0823bb00_index, dict) else []
        if len(explicit_images) != 1:
            problems.append(f"native 0x0823BB00 explicit tilemap image count mismatch: {len(explicit_images)} != 1")
        by_name = {str(item.get("name", "")): item for item in explicit_images if isinstance(item, dict)}
        item = by_name.get("pair_06_map_07_4bpp_30x20") or {}
        actual = (
            int(item.get("bits_per_pixel", -1)),
            int(item.get("map_width_tiles", -1)),
            int(item.get("map_height_tiles", -1)),
            int(item.get("width", -1)),
            int(item.get("height", -1)),
            str(item.get("layout_role", "")),
        )
        expected = (4, 30, 20, 240, 160, "native_bg_table_0823bb00_explicit_tilemap_screen")
        if actual != expected:
            problems.append(f"native 0x0823BB00 explicit screen metadata mismatch: {actual} != {expected}")
        variants = list(item.get("palette_variant_paths", []) or []) if isinstance(item, dict) else []
        if len(variants) != 1 or not str((variants[0] if variants else {}).get("png_path", "")).endswith("palette_0823bb20.png"):
            problems.append("native 0x0823BB00 explicit screen palette_0823bb20 path missing")

    native_85430_index_path = asset_dir / "graphics" / "native_display" / "native_bg_table_08285430" / "resources.json"
    if not native_85430_index_path.is_file():
        problems.append("missing native 0x08285430 explicit tilemap index")
    else:
        try:
            native_85430_index = json.loads(native_85430_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native 0x08285430 explicit tilemap index: {exc}")
            native_85430_index = {}
        explicit_images = list(native_85430_index.get("explicit_tilemap_images", []) or []) if isinstance(native_85430_index, dict) else []
        if len(explicit_images) != 23:
            problems.append(f"native 0x08285430 explicit tilemap image count mismatch: {len(explicit_images)} != 23")
        by_name = {str(item.get("name", "")): item for item in explicit_images if isinstance(item, dict)}
        expected_explicit_images = {
            "pair_06_map_07_8bpp_30x35": (8, 30, 35, 240, 280),
            "pair_34_map_35_4bpp_15x6": (4, 15, 6, 120, 48),
            "pair_66_map_67_4bpp_9x5": (4, 9, 5, 72, 40),
        }
        for name, expected in expected_explicit_images.items():
            item = by_name.get(name) or {}
            actual = (
                int(item.get("bits_per_pixel", -1)),
                int(item.get("map_width_tiles", -1)),
                int(item.get("map_height_tiles", -1)),
                int(item.get("width", -1)),
                int(item.get("height", -1)),
            )
            if actual != expected:
                problems.append(f"native 0x08285430 explicit screen metadata mismatch {name}: {actual} != {expected}")
            variants = list(item.get("palette_variant_paths", []) or []) if isinstance(item, dict) else []
            if not variants or not str(variants[0].get("png_path", "")).endswith(".png"):
                problems.append(f"native 0x08285430 explicit screen common paths missing {name}")
            if (expected[3] <= 64 or expected[4] <= 64) and (
                not variants or not str(variants[0].get("x4_png_path", "")).endswith("_x4.png")
            ):
                problems.append(f"native 0x08285430 explicit screen x4 path missing {name}")
        resources = list(native_85430_index.get("resources", []) or []) if isinstance(native_85430_index, dict) else []
        by_id = {int(item.get("resource_id", -1)): item for item in resources if isinstance(item, dict)}
        expected_explicit_maps = {
            7: (30, 35, 1050),
            35: (15, 6, 90),
            65: (9, 5, 45),
        }
        for resource_id, (expected_w_tiles, expected_h_tiles, expected_entries) in expected_explicit_maps.items():
            item = by_id.get(resource_id) or {}
            actual = (
                int(item.get("tilemap_width_tiles", -1)),
                int(item.get("tilemap_height_tiles", -1)),
                int(item.get("tilemap_entry_count", -1)),
                str(item.get("tilemap_layout_role", "")),
            )
            expected = (expected_w_tiles, expected_h_tiles, expected_entries, "native_bg_table_08285430_explicit_bg_screen_map")
            if actual != expected:
                problems.append(f"native 0x08285430 explicit map metadata mismatch resource {resource_id}: {actual} != {expected}")
            if not str(item.get("tile_index_png_path", "")).endswith(".png") or not str(item.get("palette_bank_png_path", "")).endswith(".png"):
                problems.append(f"native 0x08285430 explicit map common paths missing resource {resource_id}")
        expected_explicit_tiles = {
            4: (4, 52, "native_bg_table_08285430_explicit_4bpp_linear_tile_order"),
            64: (4, 45, "native_bg_table_08285430_explicit_4bpp_linear_tile_order"),
        }
        for resource_id, expected in expected_explicit_tiles.items():
            item = by_id.get(resource_id) or {}
            actual = (
                int(item.get("tile_bits_per_pixel", -1)),
                int(item.get("tile_count", -1)),
                str(item.get("layout_role", "")),
            )
            if actual != expected:
                problems.append(f"native 0x08285430 explicit tile metadata mismatch resource {resource_id}: {actual} != {expected}")
        unexplained = [
            int(item.get("resource_id", -1))
            for item in resources
            if isinstance(item, dict)
            and item.get("raw_path")
            and not item.get("tile_sheet_pgm_path")
            and not item.get("tilemap_layout_role")
        ]
        if unexplained:
            problems.append(f"native 0x08285430 resources still lack visual layout: {unexplained}")

    native_direct_index_path = asset_dir / "graphics" / "native_direct_loads" / "resources.json"
    if not native_direct_index_path.is_file():
        problems.append("missing native direct-load index")
    else:
        try:
            native_direct_index = json.loads(native_direct_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native direct-load index: {exc}")
            native_direct_index = {}
        resources = list(native_direct_index.get("resources", []) or []) if isinstance(native_direct_index, dict) else []
        by_addr = {str(item.get("source_addr", "")): item for item in resources if isinstance(item, dict)}
        for addr in ("0x08261714", "0x08262714", "0x0825D714", "0x0825F714"):
            item = by_addr.get(addr) or {}
            _check_native_metatile_strip(
                problems,
                asset_dir,
                item,
                f"native direct load {addr}",
                raw_key="raw_path",
                pgm_key="pgm_path",
            )
        expected_data = {
            "0x081E1718": ("ascii_text", "sram_footer_signature"),
            "0x081E2E40": ("u8_matrix", "battle_direction_priority_atlas"),
            "0x0823BC20": ("u16le_table", "native_direct_memcpy_080914d0_u16_table"),
            "0x08247B78": ("u16le_table", "native_direct_memcpy_080b7764_u16_table"),
        }
        for addr, expected in expected_data.items():
            item = by_addr.get(addr) or {}
            actual = (str(item.get("data_format", "")), str(item.get("data_role", "")))
            if actual != expected:
                problems.append(f"native direct memcpy data metadata mismatch {addr}: {actual} != {expected}")
        direction = by_addr.get("0x081E2E40") or {}
        if (
            int(direction.get("matrix_width", -1)) != 6
            or int(direction.get("matrix_height", -1)) != 7
            or int(direction.get("matrix_scale", -1)) != 16
        ):
            problems.append("native direct memcpy direction atlas matrix metadata mismatch")
        signature_path = asset_dir / "graphics" / "native_direct_loads" / "memcpy" / "src_081E1718_count_008.txt"
        if not signature_path.is_file() or signature_path.read_text(encoding="utf-8").strip() != "SAN_AGB":
            problems.append("native direct memcpy SRAM footer signature text mismatch")
        direction_tsv_path = asset_dir / "graphics" / "native_direct_loads" / "memcpy" / "src_081E2E40_count_042.tsv"
        if not direction_tsv_path.is_file() or "row\tcol_00\tcol_01\tcol_02\tcol_03\tcol_04\tcol_05" not in direction_tsv_path.read_text(encoding="utf-8"):
            problems.append("native direct memcpy direction atlas TSV missing expected header")
        for addr in ("0x0823F348", "0x0827E5F8", "0x0827F7E8"):
            item = by_addr.get(addr) or {}
            x4_paths = dict(item.get("readable_x4_paths", {}) or {}) if isinstance(item, dict) else {}
            if int(x4_paths.get("scale", -1)) != 4 or not str(x4_paths.get("png_path", "")).endswith("_x4.png"):
                problems.append(f"native direct-load readable x4 path missing for {addr}")
        for addr, variant_name in {
            "0x0826512C": "native_tile_table_0826524c_palette_08265260",
            "0x0823AD70": "tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00",
            "0x0826D2C0": "city_info_palette_00",
        }.items():
            item = by_addr.get(addr) or {}
            variants = list(item.get("palette_variant_paths", []) or []) if isinstance(item, dict) else []
            variant = next((entry for entry in variants if str(entry.get("name", "")) == variant_name), {})
            if not str(variant.get("x4_png_path", "")).endswith("_x4.png"):
                problems.append(f"native direct-load palette x4 path missing for {addr} {variant_name}")
        for addr, expected_variants in {
            "0x0823F348": (
                ("adjacent_palette_0823f328", "0x0823F328", "native_direct_adjacent_palette_0823f328_tile_0823f348", 0, True),
            ),
            "0x0827C0E4": (
                ("adjacent_palette_0827c0c4", "0x0827C0C4", "native_direct_adjacent_palette_0827c0c4_tile_0827c0e4", 1, False),
            ),
            "0x0827DD94": (
                ("adjacent_palette_0827dd54_window_00", "0x0827DD54", "native_direct_adjacent_palette_0827dd54_tile_0827dd94", 2, True),
                ("adjacent_palette_0827dd54_window_01", "0x0827DD74", "native_direct_adjacent_palette_0827dd54_tile_0827dd94", 2, True),
            ),
        }.items():
            item = by_addr.get(addr) or {}
            variants = {
                str(dict(entry).get("name", "")): dict(entry)
                for entry in list(item.get("palette_variant_paths", []) or [])
                if isinstance(entry, dict)
            }
            for variant_name, expected_palette_addr, expected_palette_role, expected_resource_id, expect_x4 in expected_variants:
                variant = variants.get(variant_name) or {}
                actual = (
                    str(variant.get("palette_addr", "")),
                    str(variant.get("palette_role", "")),
                    str(variant.get("exact_palette_source", "")),
                    int(variant.get("matched_resource_id", -1)),
                    str(variant.get("png_path", "")).endswith(f"{variant_name}.png"),
                    str(variant.get("x4_png_path", "")).endswith("_x4.png"),
                )
                expected = (
                    expected_palette_addr,
                    expected_palette_role,
                    "native_direct_adjacent_palette",
                    expected_resource_id,
                    True,
                    bool(expect_x4),
                )
                if actual != expected:
                    problems.append(f"native direct-load adjacent palette metadata mismatch {addr} {variant_name}: {actual} != {expected}")
        numeric_glyph = by_addr.get("0x0827F7E8") or {}
        numeric_variants = {
            str(dict(item).get("name", "")): dict(item)
            for item in list(numeric_glyph.get("palette_variant_paths", []) or [])
            if isinstance(item, dict)
        }
        for name, expected_palette in {
            "battle_numeric_glyph_palette_window_00": ("0x0827DD54", "battle_numeric_glyph_direct_load_palette_window_00"),
            "battle_numeric_glyph_palette_window_01": ("0x0827DD74", "battle_numeric_glyph_direct_load_palette_window_01"),
        }.items():
            expected_palette_addr, expected_palette_role = expected_palette
            variant = numeric_variants.get(name) or {}
            actual = (
                str(variant.get("palette_addr", "")),
                str(variant.get("palette_role", "")),
                str(variant.get("exact_palette_source", "")),
                int(variant.get("matched_resource_id", -1)),
                str(variant.get("png_path", "")),
                str(variant.get("x4_png_path", "")),
            )
            expected = (
                expected_palette_addr,
                expected_palette_role,
                "battle_numeric_glyph_table",
                0,
                f"graphics/native_direct_loads/memcpy/src_0827F7E8_count_032_{name}.png",
                f"graphics/native_direct_loads/memcpy/src_0827F7E8_count_032_{name}_x4.png",
            )
            if actual != expected:
                problems.append(f"native direct-load numeric glyph palette metadata mismatch {name}: {actual} != {expected}")

    native_tilemap_copy_index_path = asset_dir / "graphics" / "native_tilemap_copies" / "resources.json"
    if not native_tilemap_copy_index_path.is_file():
        problems.append("missing native tilemap-copy index")
    else:
        try:
            native_tilemap_copy_index = json.loads(native_tilemap_copy_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid native tilemap-copy index: {exc}")
            native_tilemap_copy_index = {}
        resources = list(native_tilemap_copy_index.get("resources", []) or []) if isinstance(native_tilemap_copy_index, dict) else []
        if len(resources) != 15:
            problems.append(f"native tilemap-copy resource count mismatch: {len(resources)} != 15")
        rendered_count = sum(len(item.get("rendered_paths", []) or []) for item in resources if isinstance(item, dict))
        if rendered_count != 4:
            problems.append(f"native tilemap-copy rendered count mismatch: {rendered_count} != 4")
        by_addr = {str(item.get("source_addr", "")): item for item in resources if isinstance(item, dict)}
        expected_copy_maps = {
            "0x081F9106": (7, 4, 1, 0),
            "0x0822B940": (30, 20, 1, 1),
            "0x0823B650": (30, 20, 1, 1),
            "0x08247188": (30, 20, 1, 1),
            "0x08248608": (19, 18, 3, 1),
            "0x08272434": (128, 96, 1, 0),
        }
        for addr, (expected_w_tiles, expected_h_tiles, expected_calls, expected_renders) in expected_copy_maps.items():
            item = by_addr.get(addr) or {}
            actual = (
                int(item.get("width_tiles", -1)),
                int(item.get("height_tiles", -1)),
                len(item.get("calls", []) or []),
                len(item.get("rendered_paths", []) or []),
            )
            expected = (expected_w_tiles, expected_h_tiles, expected_calls, expected_renders)
            if actual != expected:
                problems.append(f"native tilemap-copy metadata mismatch {addr}: {actual} != {expected}")

    referenced_pointer_index_path = asset_dir / "data" / "referenced_pointer_tables.json"
    if not referenced_pointer_index_path.is_file():
        problems.append("missing referenced ROM pointer-table index")
    else:
        try:
            referenced_pointer_index = json.loads(referenced_pointer_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced ROM pointer-table index: {exc}")
            referenced_pointer_index = []
        if len(referenced_pointer_index) != 17:
            problems.append(f"referenced ROM pointer-table count mismatch: {len(referenced_pointer_index)} != 17")
        pointer_count = sum(int(item.get("pointer_count", 0)) for item in referenced_pointer_index if isinstance(item, dict))
        if pointer_count != 417:
            problems.append(f"referenced ROM pointer count mismatch: {pointer_count} != 417")
        by_addr = {str(item.get("source_addr", "")): item for item in referenced_pointer_index if isinstance(item, dict)}
        expected_pointer_tables = {
            "0x081E24A4": 27,
            "0x081F77D8": 50,
            "0x084C6440": 256,
        }
        for addr, expected_count in expected_pointer_tables.items():
            actual_count = int((by_addr.get(addr) or {}).get("pointer_count", -1))
            if actual_count != expected_count:
                problems.append(f"referenced ROM pointer-table size mismatch {addr}: {actual_count} != {expected_count}")

    referenced_4bpp_index_path = asset_dir / "graphics" / "referenced_4bpp_pointer_table_08246c08" / "resources.json"
    if not referenced_4bpp_index_path.is_file():
        problems.append("missing referenced 4bpp pointer-table index")
    else:
        try:
            referenced_4bpp_index = json.loads(referenced_4bpp_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced 4bpp pointer-table index: {exc}")
            referenced_4bpp_index = {}
        resources = list(referenced_4bpp_index.get("resources", []) or []) if isinstance(referenced_4bpp_index, dict) else []
        if len(resources) != 152:
            problems.append(f"referenced 4bpp resource count mismatch: {len(resources)} != 152")
        contact = dict(referenced_4bpp_index.get("contact_sheet", {}) or {}) if isinstance(referenced_4bpp_index, dict) else {}
        contact_actual = (
            int(contact.get("contact_columns", -1)),
            int(contact.get("contact_rows", -1)),
            int(contact.get("cell_width", -1)),
            int(contact.get("cell_height", -1)),
            str(contact.get("contact_sheet_order", "")),
        )
        contact_expected = (16, 10, 128, 128, "resource_id row-major, 16 columns")
        if contact_actual != contact_expected or not str(contact.get("contact_sheet_png_path", "")).endswith(".png"):
            problems.append(f"referenced 4bpp contact-sheet metadata mismatch: {contact_actual} != {contact_expected}")
        if (
            int(contact.get("scale", -1)) != 2
            or not str(contact.get("contact_sheet_x2_png_path", "")).endswith(".png")
        ):
            problems.append("referenced 4bpp scaled contact-sheet metadata mismatch")
        contact_png_rel = str(contact.get("contact_sheet_png_path", ""))
        contact_x2_png_rel = str(contact.get("contact_sheet_x2_png_path", ""))
        contact_png_path = asset_dir / contact_png_rel
        if not contact_png_path.is_file():
            problems.append(f"missing referenced 4bpp contact-sheet PNG: {contact_png_rel}")
        else:
            try:
                contact_image = _png_rgb_image(contact_png_path)
            except Exception as exc:
                problems.append(f"referenced 4bpp contact-sheet RGB decode failed: {exc}")
                contact_image = ()
            if contact_image:
                by_id = {int(item.get("resource_id", -1)): item for item in resources if isinstance(item, dict)}
                blank = tuple(tuple((0, 0, 0) for _x in range(128)) for _y in range(128))
                for resource_id in range(16 * 10):
                    cell_x = (resource_id % 16) * 128
                    cell_y = (resource_id // 16) * 128
                    if resource_id < 152:
                        item = dict(by_id.get(resource_id, {}) or {})
                        png_rel = str(item.get("png_path", ""))
                        png_path = asset_dir / png_rel
                        if not png_path.is_file():
                            problems.append(f"referenced 4bpp PNG missing for contact sheet: {png_rel}")
                            continue
                        try:
                            resource_image = _png_rgb_image(png_path)
                        except Exception as exc:
                            problems.append(f"referenced 4bpp PNG decode failed {png_rel}: {exc}")
                            continue
                        _check_rgb_fixed_cell(
                            problems,
                            contact_image,
                            resource_image,
                            x=cell_x,
                            y=cell_y,
                            cell_width=128,
                            cell_height=128,
                            label=f"referenced 4bpp resource {resource_id:03d}",
                        )
                    else:
                        _check_rgb_fixed_cell(
                            problems,
                            contact_image,
                            blank,
                            x=cell_x,
                            y=cell_y,
                            cell_width=128,
                            cell_height=128,
                            label=f"referenced 4bpp blank cell {resource_id:03d}",
                        )
                contact_x2_png_path = asset_dir / contact_x2_png_rel
                if not contact_x2_png_path.is_file():
                    problems.append(f"missing referenced 4bpp contact-sheet x2 PNG: {contact_x2_png_rel}")
                else:
                    try:
                        contact_x2_image = _png_rgb_image(contact_x2_png_path)
                    except Exception as exc:
                        problems.append(f"referenced 4bpp contact-sheet x2 RGB decode failed: {exc}")
                    else:
                        _check_rgb_scaled_image(
                            problems,
                            contact_x2_image,
                            contact_image,
                            scale=2,
                            label="referenced 4bpp contact_sheet_x2.png",
                        )
        by_addr = {str(item.get("resource_addr", "")): item for item in resources if isinstance(item, dict)}
        for addr, expected_columns in {
            "0x0823F348": 16,
            "0x08242A48": 16,
            "0x083BAF5C": 16,
            "0x083C1D5C": 16,
        }.items():
            actual_columns = int((by_addr.get(addr) or {}).get("tile_columns", -1))
            if actual_columns != expected_columns:
                problems.append(f"referenced 4bpp tile-column mismatch {addr}: {actual_columns} != {expected_columns}")
        for addr in ("0x0823F348", "0x08242A48", "0x083BAF5C"):
            x4_paths = dict((by_addr.get(addr) or {}).get("readable_x4_paths", {}) or {})
            if int(x4_paths.get("scale", -1)) != 4 or not str(x4_paths.get("png_path", "")).endswith("_x4.png"):
                problems.append(f"referenced 4bpp readable x4 path missing for {addr}")
        adjacent_item = dict(by_addr.get("0x0823F348", {}) or {})
        adjacent_variants = {
            str(dict(variant).get("name", "")): dict(variant)
            for variant in list(adjacent_item.get("exact_palette_variant_paths", []) or [])
            if isinstance(variant, dict)
        }
        adjacent_variant = adjacent_variants.get("adjacent_palette_0823f328") or {}
        adjacent_actual = (
            str(adjacent_variant.get("exact_palette_source", "")),
            int(adjacent_variant.get("matched_resource_id", -1)),
            str(adjacent_variant.get("palette_addr", "")),
            str(adjacent_variant.get("palette_role", "")),
            str(adjacent_variant.get("png_path", "")).endswith("adjacent_palette_0823f328.png"),
            str(adjacent_variant.get("x4_png_path", "")).endswith("adjacent_palette_0823f328_x4.png"),
        )
        adjacent_expected = (
            "native_direct_adjacent_palette",
            0,
            "0x0823F328",
            "native_direct_adjacent_palette_0823f328_tile_0823f348",
            True,
            True,
        )
        if adjacent_actual != adjacent_expected:
            problems.append(f"referenced 4bpp adjacent palette metadata mismatch: {adjacent_actual} != {adjacent_expected}")
        overlap_item = dict(by_addr.get("0x083C1D5C", {}) or {})
        overlap_variants = {
            str(dict(variant).get("name", "")): dict(variant)
            for variant in list(overlap_item.get("exact_palette_variant_paths", []) or [])
            if isinstance(variant, dict)
        }
        for variant_name, expected_palette_addr in {
            "battle_palette_window_00": "0x0827DD54",
            "battle_palette_window_01": "0x0827DD74",
        }.items():
            variant = overlap_variants.get(variant_name)
            if not variant:
                problems.append(f"referenced 4bpp exact battle palette variant missing: {variant_name}")
                continue
            actual = (
                str(variant.get("exact_palette_source", "")),
                str(variant.get("palette_source_table_addr", "")),
                int(variant.get("palette_source_resource_id", -1)),
                str(variant.get("palette_addr", "")),
                str(variant.get("png_path", "")).endswith(f"{variant_name}.png"),
            )
            expected = (
                "referenced_battle_4bpp_table_0827dd28",
                "0x0827DD28",
                0,
                expected_palette_addr,
                True,
            )
            if actual != expected:
                problems.append(f"referenced 4bpp exact battle palette metadata mismatch {variant_name}: {actual} != {expected}")
            png_rel = str(variant.get("png_path", ""))
            if not (asset_dir / png_rel).is_file():
                problems.append(f"referenced 4bpp exact battle palette PNG missing: {png_rel}")

    referenced_battle_index_path = asset_dir / "graphics" / "referenced_battle_4bpp_table_0827dd28" / "resources.json"
    if not referenced_battle_index_path.is_file():
        problems.append("missing referenced battle 4bpp pointer-table index")
    else:
        try:
            referenced_battle_index = json.loads(referenced_battle_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced battle 4bpp pointer-table index: {exc}")
            referenced_battle_index = {}
        resources = list(referenced_battle_index.get("resources", []) or []) if isinstance(referenced_battle_index, dict) else []
        rendered = [item for item in resources if isinstance(item, dict) and item.get("layout_role") == "referenced_battle_4bpp_linear_tile_order"]
        covered = [item for item in resources if isinstance(item, dict) and item.get("layout_role") == "covered_by_native_pointer_table"]
        if len(resources) != 11:
            problems.append(f"referenced battle 4bpp resource count mismatch: {len(resources)} != 11")
        if len(rendered) != 10:
            problems.append(f"referenced battle 4bpp rendered count mismatch: {len(rendered)} != 10")
        if len(covered) != 1 or str((covered[0] if covered else {}).get("resource_addr", "")) != "0x083CBADC":
            problems.append("referenced battle 4bpp native-covered resource mismatch")
        contact = dict(referenced_battle_index.get("contact_sheet", {}) or {}) if isinstance(referenced_battle_index, dict) else {}
        contact_actual = (
            int(contact.get("palette_window_count", -1)),
            int(contact.get("contact_columns", -1)),
            int(contact.get("contact_rows", -1)),
            int(contact.get("cell_width", -1)),
            int(contact.get("cell_height", -1)),
            str(contact.get("contact_sheet_order", "")),
        )
        contact_expected = (2, 10, 2, 128, 128, "palette window rows, resource_id columns")
        if contact_actual != contact_expected or not str(contact.get("contact_sheet_png_path", "")).endswith(".png"):
            problems.append(f"referenced battle 4bpp contact-sheet metadata mismatch: {contact_actual} != {contact_expected}")
        contact_png_rel = str(contact.get("contact_sheet_png_path", ""))
        contact_png_path = asset_dir / contact_png_rel
        if not contact_png_path.is_file():
            problems.append(f"missing referenced battle 4bpp contact-sheet PNG: {contact_png_rel}")
        else:
            try:
                contact_image = _png_rgb_image(contact_png_path)
            except Exception as exc:
                problems.append(f"referenced battle 4bpp contact-sheet RGB decode failed: {exc}")
                contact_image = ()
            if contact_image:
                rendered_by_id = {int(item.get("resource_id", -1)): item for item in rendered if isinstance(item, dict)}
                rendered_ids = sorted(rendered_by_id)
                for column, resource_id in enumerate(rendered_ids):
                    item = dict(rendered_by_id.get(resource_id, {}) or {})
                    variants = {
                        str(dict(variant).get("name", "")): dict(variant)
                        for variant in list(item.get("palette_variant_paths", []) or [])
                        if isinstance(variant, dict)
                    }
                    for row, variant_name in enumerate(("palette_window_00", "palette_window_01")):
                        variant = variants.get(variant_name)
                        if not variant:
                            problems.append(f"referenced battle 4bpp contact source variant missing resource {resource_id:02d} {variant_name}")
                            continue
                        png_rel = str(variant.get("png_path", ""))
                        png_path = asset_dir / png_rel
                        if not png_path.is_file():
                            problems.append(f"referenced battle 4bpp contact source PNG missing: {png_rel}")
                            continue
                        try:
                            variant_image = _png_rgb_image(png_path)
                        except Exception as exc:
                            problems.append(f"referenced battle 4bpp contact source PNG decode failed {png_rel}: {exc}")
                            continue
                        _check_rgb_fixed_cell(
                            problems,
                            contact_image,
                            variant_image,
                            x=column * 128,
                            y=row * 128,
                            cell_width=128,
                            cell_height=128,
                            label=f"referenced battle resource {resource_id:02d} {variant_name}",
                        )
        by_addr = {str(item.get("resource_addr", "")): item for item in resources if isinstance(item, dict)}
        expected_battle_resources = {
            "0x083C1D5C": (8192, 256, 16, 16),
            "0x083C3D5C": (4608, 144, 16, 9),
            "0x083C6F5C": (2048, 64, 16, 4),
            "0x083C775C": (1536, 48, 16, 3),
            "0x083C7D5C": (2048, 64, 16, 4),
            "0x083CA55C": (5504, 172, 16, 11),
        }
        for addr, expected in expected_battle_resources.items():
            item = by_addr.get(addr) or {}
            actual = (
                int(item.get("byte_count", -1)),
                int(item.get("tile_count", -1)),
                int(item.get("tile_columns", -1)),
                int(item.get("tile_rows", -1)),
            )
            if actual != expected:
                problems.append(f"referenced battle 4bpp metadata mismatch {addr}: {actual} != {expected}")
            if expected[3] <= 12 and not str(item.get("x4_png_path", "")).endswith("_x4.png"):
                problems.append(f"referenced battle 4bpp x4 path missing {addr}")
            variants = list(item.get("palette_variant_paths", []) or []) if isinstance(item, dict) else []
            if expected[3] <= 12 and any(not str(dict(variant).get("x4_png_path", "")).endswith("_x4.png") for variant in variants):
                problems.append(f"referenced battle 4bpp palette x4 path missing {addr}")

    battle_resources: list[dict[str, Any]] = []
    battle_resource_index_path = asset_dir / "graphics" / "battle_resources.json"
    if not battle_resource_index_path.is_file():
        problems.append("missing battle resource index")
    else:
        try:
            battle_resource_index = json.loads(battle_resource_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle resource index: {exc}")
            battle_resource_index = []
        resources = list(battle_resource_index or []) if isinstance(battle_resource_index, list) else []
        battle_resources = [item for item in resources if isinstance(item, dict)]
        if len(resources) != 40:
            problems.append(f"battle resource count mismatch: {len(resources)} != 40")
        by_index = {
            int(item.get("resource_index", -1)): item
            for item in resources
            if isinstance(item, dict)
        }
        tilemap = by_index.get(0x25) or {}
        actual = (
            int(tilemap.get("tilemap_width_tiles", -1)),
            int(tilemap.get("tilemap_height_tiles", -1)),
            int(tilemap.get("tilemap_entry_count", -1)),
            str(tilemap.get("layout_role", "")),
        )
        expected = (10, 6, 60, "battle_resource_bg_tilemap_10x6")
        if actual != expected:
            problems.append(f"battle resource 0x25 tilemap metadata mismatch: {actual} != {expected}")
        summary = dict(tilemap.get("tilemap_summary", {}) or {}) if isinstance(tilemap, dict) else {}
        if int(summary.get("tile_index_min", -1)) != 0xD0 or int(summary.get("tile_index_max", -1)) != 0xEB:
            problems.append("battle resource 0x25 tilemap index range mismatch")
        renders = {
            str(dict(item).get("name", "")): dict(item)
            for item in list(tilemap.get("render_paths", []) or [])
            if isinstance(item, dict)
        }
        render = renders.get("resource_25_from_resource_21_obj_palette_0x1a0") or {}
        render_actual = (
            int(render.get("tile_resource_index", -1)),
            int(render.get("bits_per_pixel", -1)),
            int(render.get("tile_base", -1)),
            str(render.get("png_path", "")),
            str(render.get("x4_png_path", "")),
        )
        render_expected = (
            0x21,
            4,
            0xD0,
            "graphics/battle_resources/tilemaps/resource_25_from_resource_21_obj_palette_0x1a0.png",
            "graphics/battle_resources/tilemaps/resource_25_from_resource_21_obj_palette_0x1a0_x4.png",
        )
        if render_actual != render_expected:
            problems.append(f"battle resource 0x25 rendered tilemap metadata mismatch: {render_actual} != {render_expected}")
        windows = list(render.get("palette_windows", []) or []) if isinstance(render, dict) else []
        window = dict(windows[0]) if windows and isinstance(windows[0], dict) else {}
        window_actual = (
            int(window.get("dst_palette_index", -1)),
            str(window.get("palette_addr", "")),
            int(window.get("color_count", -1)),
        )
        if window_actual != (0xA0, "0x08280748", 16):
            problems.append(f"battle resource 0x25 rendered tilemap palette window mismatch: {window_actual}")
        for key in ("png_path", "x4_png_path"):
            path = asset_dir / str(render.get(key, ""))
            if not path.is_file():
                problems.append(f"battle resource 0x25 rendered tilemap path missing {key}: {path}")
        label_atlas = by_index.get(0x21) or {}
        expected_label_atlas_paths = {
            "command_label_atlas_raw_path": "graphics/battle_command_label_atlas.4bpp.bin",
            "command_label_index_path": "graphics/battle_command_labels.json",
            "contact_pgm_path": "graphics/battle_resources/command_label_atlas/resource_21_labels_contact.pgm",
            "contact_bmp_path": "graphics/battle_resources/command_label_atlas/resource_21_labels_contact.bmp",
            "contact_png_path": "graphics/battle_resources/command_label_atlas/resource_21_labels_contact.png",
            "contact_x4_pgm_path": "graphics/battle_resources/command_label_atlas/resource_21_labels_contact_x4.pgm",
            "contact_x4_bmp_path": "graphics/battle_resources/command_label_atlas/resource_21_labels_contact_x4.bmp",
            "contact_x4_png_path": "graphics/battle_resources/command_label_atlas/resource_21_labels_contact_x4.png",
        }
        if str(label_atlas.get("command_label_atlas_role", "")) != "battle_command_label_atlas":
            problems.append("battle resource 0x21 command-label atlas role missing")
        if str(label_atlas.get("command_label_palette_addr", "")) != "0x08280748":
            problems.append("battle resource 0x21 command-label palette address mismatch")
        for key, expected_path in expected_label_atlas_paths.items():
            actual_path = str(label_atlas.get(key, ""))
            if actual_path != expected_path:
                problems.append(f"battle resource 0x21 command-label atlas path mismatch {key}: {actual_path} != {expected_path}")
        atlas_variants = {
            str(dict(item).get("name", "")): dict(item)
            for item in list(label_atlas.get("tile_sheet_palette_variant_paths", []) or [])
            if isinstance(item, dict)
        }
        atlas_variant = atlas_variants.get("battle_setup_obj_palette_0x1a0") or {}
        atlas_variant_actual = (
            str(atlas_variant.get("palette_addr", "")),
            str(atlas_variant.get("palette_role", "")),
            str(atlas_variant.get("exact_palette_source", "")),
            str(atlas_variant.get("png_path", "")),
        )
        atlas_variant_expected = (
            "0x08280748",
            "battle_command_label_atlas_obj_palette_0x1A0",
            "battle_setup_obj_palette_0x1A0",
            "graphics/battle_resources/tile_sheets/resource_21_battle_setup_obj_palette_0x1a0.png",
        )
        if atlas_variant_actual != atlas_variant_expected:
            problems.append(f"battle resource 0x21 palette tile-sheet metadata mismatch: {atlas_variant_actual} != {atlas_variant_expected}")
        atlas_variant_png = asset_dir / str(atlas_variant.get("png_path", ""))
        if not atlas_variant_png.is_file():
            problems.append(f"battle resource 0x21 palette tile-sheet PNG missing: {atlas_variant_png}")
        for spec in _extract.GBA_BATTLE_TEMPLATE_RESOURCE_SPECS:
            resource_index = int(spec["resource_index"])
            item = by_index.get(resource_index) or {}
            actual = (
                str(item.get("battle_template_role", "")),
                str(item.get("battle_template_selector_addr", "")),
                str(item.get("battle_template_summary_tsv_path", "")),
                str(item.get("battle_template_bytes_tsv_path", "")),
                int(item.get("size", -1)),
            )
            expected = (
                str(spec["role"]),
                "0x080474BC",
                "data/battle_template_payload_summary.tsv",
                "data/battle_template_payload_bytes.tsv",
                int(spec["decompressed_size"]),
            )
            if actual != expected:
                problems.append(f"battle template resource metadata mismatch 0x{resource_index:02X}: {actual} != {expected}")
            if str(item.get("layout_role", "")) != "battle_template_payload_4bpp_index_visualization":
                problems.append(f"battle template resource layout role mismatch 0x{resource_index:02X}")
        for item in resources:
            if not isinstance(item, dict) or not str(item.get("tile_sheet_png_path", "")).endswith(".png"):
                continue
            resource_index = int(item.get("resource_index", -1))
            width = int(item.get("tile_columns", 0)) * 8
            height = int(item.get("tile_rows", 0)) * 8
            png_path = asset_dir / str(item.get("tile_sheet_png_path", ""))
            try:
                unique_count = _png_unique_pixel_count(png_path, cap=2)
            except Exception as exc:
                problems.append(f"battle resource tile-sheet x4 audit failed {resource_index:02X}: {exc}")
                continue
            if (width <= 96 or height <= 96) and unique_count > 1:
                if not str(item.get("tile_sheet_x4_png_path", "")).endswith("_x4.png"):
                    problems.append(f"battle resource tile-sheet x4 path missing {resource_index:02X}")

    battle_resource_contact_path = asset_dir / "graphics" / "battle_resource_contact_sheets.json"
    if not battle_resource_contact_path.is_file():
        problems.append("missing battle resource contact-sheet index")
    else:
        try:
            battle_resource_contacts = json.loads(battle_resource_contact_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle resource contact-sheet index: {exc}")
            battle_resource_contacts = {}
        tile_sheet_contact = dict(battle_resource_contacts.get("tile_sheet_contact", {}) or {}) if isinstance(battle_resource_contacts, dict) else {}
        if (
            int(tile_sheet_contact.get("resource_count", -1)) != 39
            or int(tile_sheet_contact.get("contact_columns", -1)) != 8
            or not str(tile_sheet_contact.get("contact_sheet_png_path", "")).endswith(".png")
        ):
            problems.append("battle resource tile-sheet contact metadata mismatch")
        contact_png_rel = str(tile_sheet_contact.get("contact_sheet_png_path", ""))
        contact_png_path = asset_dir / contact_png_rel
        if not contact_png_path.is_file():
            problems.append(f"missing battle resource tile-sheet contact PNG: {contact_png_rel}")
        elif battle_resources:
            try:
                contact_image = _png_index_image(contact_png_path)
            except Exception as exc:
                problems.append(f"battle resource tile-sheet contact PNG decode failed: {exc}")
                contact_image = ()
            rendered_resources = sorted(
                (
                    item
                    for item in battle_resources
                    if str(item.get("tile_sheet_png_path", "")).endswith(".png")
                ),
                key=lambda item: int(item.get("resource_index", -1)),
            )
            contact_columns = int(tile_sheet_contact.get("contact_columns", -1))
            contact_rows = (len(rendered_resources) + max(1, contact_columns) - 1) // max(1, contact_columns)
            contact_width = len(contact_image[0]) if contact_image else 0
            contact_height = len(contact_image)
            if contact_columns <= 0 or contact_rows <= 0 or contact_width % contact_columns or contact_height % contact_rows:
                problems.append(
                    "battle resource tile-sheet contact cell geometry mismatch: "
                    f"size={contact_width}x{contact_height} columns={contact_columns} rows={contact_rows}"
                )
            elif contact_image:
                cell_width = contact_width // contact_columns
                cell_height = contact_height // contact_rows
                if (cell_width, cell_height) != (128, 272):
                    problems.append(f"battle resource tile-sheet contact cell size mismatch: {(cell_width, cell_height)} != (128, 272)")
                for cell_index, item in enumerate(rendered_resources):
                    png_rel = str(item.get("tile_sheet_png_path", ""))
                    png_path = asset_dir / png_rel
                    if not png_path.is_file():
                        problems.append(f"battle resource tile-sheet source PNG missing for contact sheet: {png_rel}")
                        continue
                    try:
                        source_image = _png_index_image(png_path)
                    except Exception as exc:
                        problems.append(f"battle resource tile-sheet source PNG decode failed {png_rel}: {exc}")
                        continue
                    cell_x = (cell_index % contact_columns) * cell_width
                    cell_y = (cell_index // contact_columns) * cell_height
                    _check_index_fixed_cell(
                        problems,
                        contact_image,
                        source_image,
                        x=cell_x,
                        y=cell_y,
                        cell_width=cell_width,
                        cell_height=cell_height,
                        label=f"battle resource tile-sheet contact resource {int(item.get('resource_index', -1)):02X}",
                    )
                for blank_index in range(len(rendered_resources), contact_columns * contact_rows):
                    blank = tuple(tuple(0 for _x in range(cell_width)) for _y in range(cell_height))
                    cell_x = (blank_index % contact_columns) * cell_width
                    cell_y = (blank_index // contact_columns) * cell_height
                    _check_index_fixed_cell(
                        problems,
                        contact_image,
                        blank,
                        x=cell_x,
                        y=cell_y,
                        cell_width=cell_width,
                        cell_height=cell_height,
                        label=f"battle resource tile-sheet contact blank {blank_index}",
                    )

    referenced_palette_index_path = asset_dir / "graphics" / "referenced_bgr555_palettes" / "resources.json"
    if not referenced_palette_index_path.is_file():
        problems.append("missing referenced BGR555 palette index")
    else:
        try:
            referenced_palette_index = json.loads(referenced_palette_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced BGR555 palette index: {exc}")
            referenced_palette_index = {}
        resources = list(referenced_palette_index.get("resources", []) or []) if isinstance(referenced_palette_index, dict) else []
        if len(resources) != 41:
            problems.append(f"referenced BGR555 palette count mismatch: {len(resources)} != 41")
        by_addr = {str(item.get("palette_addr", "")): item for item in resources if isinstance(item, dict)}
        expected_palette_counts = {
            "0x0827FDC8": 96,
            "0x0827FEE8": 64,
            "0x0827FF68": 16,
            "0x0827FF88": 32,
            "0x0827FFC8": 16,
            "0x082801A8": 256,
            "0x08280948": 102,
            "0x08280B48": 192,
            "0x082857DC": 16,
        }
        for addr, expected_count in expected_palette_counts.items():
            actual_count = int((by_addr.get(addr) or {}).get("color_count", -1))
            if actual_count != expected_count:
                problems.append(f"referenced BGR555 palette color-count mismatch {addr}: {actual_count} != {expected_count}")

    referenced_palette_table_index_path = asset_dir / "graphics" / "referenced_bgr555_pointer_tables" / "referenced_palette_table_081f7b10" / "resources.json"
    if not referenced_palette_table_index_path.is_file():
        problems.append("missing referenced 0x081F7B10 BGR555 pointer-table index")
    else:
        try:
            referenced_palette_table_index = json.loads(referenced_palette_table_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced 0x081F7B10 BGR555 pointer-table index: {exc}")
            referenced_palette_table_index = {}
        resources = list(referenced_palette_table_index.get("resources", []) or []) if isinstance(referenced_palette_table_index, dict) else []
        if len(resources) != 5:
            problems.append(f"referenced 0x081F7B10 BGR555 palette count mismatch: {len(resources)} != 5")
        by_addr = {str(item.get("palette_addr", "")): item for item in resources if isinstance(item, dict)}
        for addr in ("0x0828166C", "0x0828176C", "0x0828186C", "0x0828196C", "0x08281A6C"):
            actual_count = int((by_addr.get(addr) or {}).get("color_count", -1))
            if actual_count != 128:
                problems.append(f"referenced 0x081F7B10 BGR555 color-count mismatch {addr}: {actual_count} != 128")

    variable_palette_tables = {
        "referenced_palette_table_081e24a4": {
            "pointer_count": 27,
            "unique_target_count": 27,
            "histogram": {"16": 21, "240": 6},
            "addr_counts": {"0x082857FC": 240, "0x0828555C": 16},
        },
        "referenced_palette_table_081f77d8": {
            "pointer_count": 50,
            "unique_target_count": 41,
            "histogram": {"16": 20, "240": 28, "256": 2},
            "addr_counts": {"0x08282A10": 256, "0x08282C50": 240, "0x08285390": 16},
        },
    }
    for table_name, expected in variable_palette_tables.items():
        index_path = asset_dir / "graphics" / "referenced_bgr555_variable_pointer_tables" / table_name / "resources.json"
        if not index_path.is_file():
            problems.append(f"missing referenced variable BGR555 pointer-table index: {table_name}")
            continue
        try:
            table_index = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced variable BGR555 pointer-table index {table_name}: {exc}")
            table_index = {}
        resources = list(table_index.get("resources", []) or []) if isinstance(table_index, dict) else []
        if len(resources) != int(expected["pointer_count"]):
            problems.append(f"referenced variable BGR555 pointer count mismatch {table_name}: {len(resources)} != {expected['pointer_count']}")
        actual_unique = int(table_index.get("unique_target_count", -1)) if isinstance(table_index, dict) else -1
        if actual_unique != int(expected["unique_target_count"]):
            problems.append(f"referenced variable BGR555 unique count mismatch {table_name}: {actual_unique} != {expected['unique_target_count']}")
        actual_histogram = dict(table_index.get("color_count_histogram", {}) or {}) if isinstance(table_index, dict) else {}
        if actual_histogram != dict(expected["histogram"]):
            problems.append(f"referenced variable BGR555 histogram mismatch {table_name}: {actual_histogram} != {expected['histogram']}")
        by_addr = {str(item.get("palette_addr", "")): item for item in resources if isinstance(item, dict)}
        for addr, expected_count in dict(expected["addr_counts"]).items():
            actual_count = int((by_addr.get(addr) or {}).get("color_count", -1))
            if actual_count != int(expected_count):
                problems.append(f"referenced variable BGR555 color-count mismatch {table_name} {addr}: {actual_count} != {expected_count}")

    battle_command_label_index_path = asset_dir / "graphics" / "battle_command_labels.json"
    if not battle_command_label_index_path.is_file():
        problems.append("missing battle command label index")
    else:
        try:
            battle_command_label_index = json.loads(battle_command_label_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle command label index: {exc}")
            battle_command_label_index = {}
        labels = list(battle_command_label_index.get("labels", []) or []) if isinstance(battle_command_label_index, dict) else []
        if int(battle_command_label_index.get("label_count", -1)) != 30 or len(labels) != 30:
            problems.append(f"battle command label count mismatch: index={battle_command_label_index.get('label_count')} labels={len(labels)}")
        label_paths = [
            str(item.get("png_path", ""))
            for item in sorted(labels, key=lambda entry: int(entry.get("label_index", -1)))
            if isinstance(item, dict)
        ]
        _check_index_contact_sheet_sources(
            problems,
            asset_dir=asset_dir,
            contact_png_rel="graphics/battle_command_labels/atlas_contact.png",
            source_png_rels=label_paths,
            columns=5,
            cell_width=24,
            cell_height=24,
            label="battle command label atlas",
        )
        for item in labels:
            if not isinstance(item, dict):
                continue
            label_index = int(item.get("label_index", -1))
            if not str(item.get("x4_png_path", "")).endswith("_x4.png"):
                problems.append(f"battle command label x4 path missing for {label_index:02d}")
                continue
            try:
                source_image = _png_index_image(asset_dir / str(item.get("png_path", "")))
                x4_image = _png_index_image(asset_dir / str(item.get("x4_png_path", "")))
            except Exception as exc:
                problems.append(f"battle command label x4 decode failed {label_index:02d}: {exc}")
                continue
            _check_index_scaled_image(
                problems,
                x4_image,
                source_image,
                scale=4,
                label=f"battle command label {label_index:02d} x4",
            )

    battle_numeric_index_path = asset_dir / "font" / "battle_numeric_glyphs" / "resources.json"
    if not battle_numeric_index_path.is_file():
        problems.append("missing battle numeric glyph index")
    else:
        try:
            battle_numeric_index = json.loads(battle_numeric_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid battle numeric glyph index: {exc}")
            battle_numeric_index = {}
        glyphs = list(battle_numeric_index.get("glyphs", []) or []) if isinstance(battle_numeric_index, dict) else []
        if int(battle_numeric_index.get("record_count", -1)) != 11 or len(glyphs) != 11:
            problems.append(f"battle numeric glyph count mismatch: index={battle_numeric_index.get('record_count')} glyphs={len(glyphs)}")
        by_variant: dict[str, list[str]] = {"palette_window_00": [], "palette_window_01": []}
        by_variant_x4: dict[str, list[str]] = {"palette_window_00": [], "palette_window_01": []}
        for item in sorted((glyph for glyph in glyphs if isinstance(glyph, dict)), key=lambda entry: int(entry.get("glyph_id", -1))):
            glyph_id = int(item.get("glyph_id", -1))
            variants = [variant for variant in list(item.get("palette_variants", []) or []) if isinstance(variant, dict)]
            if len(variants) != 2:
                problems.append(f"battle numeric glyph palette variant count mismatch {glyph_id:02d}: {len(variants)} != 2")
            for variant in variants:
                name = str(variant.get("name", ""))
                if name not in by_variant:
                    problems.append(f"battle numeric glyph unexpected palette variant {glyph_id:02d}: {name}")
                    continue
                by_variant[name].append(str(variant.get("png_path", "")))
                by_variant_x4[name].append(str(variant.get("x4_png_path", "")))
        for name, paths in sorted(by_variant.items()):
            _check_index_contact_sheet_sources(
                problems,
                asset_dir=asset_dir,
                contact_png_rel=f"font/battle_numeric_glyphs/contact_{name}.png",
                source_png_rels=paths,
                columns=11,
                cell_width=8,
                cell_height=8,
                label=f"battle numeric glyph {name}",
            )
            contact_png_path = asset_dir / f"font/battle_numeric_glyphs/contact_{name}.png"
            contact_x4_png_path = asset_dir / f"font/battle_numeric_glyphs/contact_{name}_x4.png"
            if not contact_x4_png_path.is_file():
                problems.append(f"missing battle numeric glyph x4 contact sheet: {contact_x4_png_path.relative_to(asset_dir)}")
            elif contact_png_path.is_file():
                try:
                    contact_image = _png_index_image(contact_png_path)
                    contact_x4_image = _png_index_image(contact_x4_png_path)
                except Exception as exc:
                    problems.append(f"battle numeric glyph contact x4 decode failed {name}: {exc}")
                else:
                    _check_index_scaled_image(
                        problems,
                        contact_x4_image,
                        contact_image,
                        scale=4,
                        label=f"battle numeric glyph {name} contact x4",
                    )
            for glyph_id, x4_path in enumerate(by_variant_x4[name]):
                if glyph_id == 4:
                    if str(x4_path):
                        problems.append(f"single-color battle numeric glyph {glyph_id:02d} unexpectedly has x4 path for {name}")
                    continue
                if not str(x4_path).endswith("_x4.png"):
                    problems.append(f"battle numeric glyph x4 path missing {glyph_id:02d} {name}")
                    continue
                try:
                    source_image = _png_index_image(asset_dir / paths[glyph_id])
                    x4_image = _png_index_image(asset_dir / x4_path)
                except Exception as exc:
                    problems.append(f"battle numeric glyph x4 decode failed {glyph_id:02d} {name}: {exc}")
                    continue
                _check_index_scaled_image(
                    problems,
                    x4_image,
                    source_image,
                    scale=4,
                    label=f"battle numeric glyph {glyph_id:02d} {name} x4",
                )

    main_glyph_index_path = asset_dir / "font" / "main_text_glyphs" / "resources.json"
    main_glyph_tsv_path = asset_dir / "font" / "main_text_glyphs" / "resources.tsv"
    main_glyph_table_path = asset_dir / "font" / "main_text_glyphs" / "glyph_table_081E5EAC.4bpp.bin"
    main_glyph_code_table_path = asset_dir / "font" / "main_text_glyphs" / "code_table_081F584C.u16le.bin"
    if not main_glyph_index_path.is_file() or not main_glyph_tsv_path.is_file():
        problems.append("missing main text glyph indexes")
    else:
        try:
            main_glyph_index = json.loads(main_glyph_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid main text glyph index: {exc}")
            main_glyph_index = {}
        glyphs = list(main_glyph_index.get("glyphs", []) or []) if isinstance(main_glyph_index, dict) else []
        if int(main_glyph_index.get("glyph_count", -1)) != 1997 or len(glyphs) != 1997:
            problems.append(f"main text glyph count mismatch: index={main_glyph_index.get('glyph_count')} glyphs={len(glyphs)}")
        if (
            str(main_glyph_index.get("glyph_table_addr", "")) != "0x081E5EAC"
            or str(main_glyph_index.get("code_table_addr", "")) != "0x081F584C"
            or str(main_glyph_index.get("first_code", "")) != "0x8140"
            or str(main_glyph_index.get("last_code", "")) != "0xEBFC"
            or not bool(main_glyph_index.get("code_table_sorted", False))
        ):
            problems.append("main text glyph table metadata mismatch")
        by_id = {int(item.get("glyph_id", -1)): item for item in glyphs if isinstance(item, dict)}
        expected_glyphs = {
            0: ("0x8140", "cp932"),
            1000: ("0x9041", "cp932"),
            1996: ("0xEBFC", "cp932_gaiji"),
        }
        for glyph_id, (expected_code, expected_status) in expected_glyphs.items():
            item = by_id.get(glyph_id) or {}
            actual = (str(item.get("glyph_code", "")), str(item.get("decode_status", "")))
            expected = (expected_code, expected_status)
            if actual != expected:
                problems.append(f"main text glyph metadata mismatch {glyph_id}: {actual} != {expected}")
        blank_x4_paths = dict((by_id.get(0) or {}).get("readable_x4_paths", {}) or {})
        if blank_x4_paths:
            problems.append("main text blank glyph unexpectedly has readable x4 paths")
        for glyph_id in (1000, 1996):
            x4_paths = dict((by_id.get(glyph_id) or {}).get("readable_x4_paths", {}) or {})
            if int(x4_paths.get("scale", -1)) != 4 or not str(x4_paths.get("png_path", "")).endswith("_x4.png"):
                problems.append(f"main text glyph readable x4 path missing for {glyph_id}")
        status_counts = Counter(str(item.get("decode_status", "")) for item in glyphs if isinstance(item, dict))
        if int(status_counts.get("cp932", 0)) != 1945 or int(status_counts.get("cp932_gaiji", 0)) != 52:
            problems.append(f"main text glyph decode-status count mismatch: {dict(status_counts)}")
        if glyphs:
            glyph_paths = [
                str(item.get("png_path", ""))
                for item in sorted((glyph for glyph in glyphs if isinstance(glyph, dict)), key=lambda entry: int(entry.get("glyph_id", -1)))
            ]
            contact_sheet_rel = str(main_glyph_index.get("contact_sheet_path", ""))
            contact_sheet_x4_rel = str(main_glyph_index.get("contact_sheet_x4_path", ""))
            _check_index_contact_sheet_sources(
                problems,
                asset_dir=asset_dir,
                contact_png_rel=contact_sheet_rel,
                source_png_rels=glyph_paths,
                columns=32,
                cell_width=8,
                cell_height=8,
                label="main text glyph contact",
            )
            contact_sheet_path = asset_dir / contact_sheet_rel
            contact_sheet_x4_path = asset_dir / contact_sheet_x4_rel
            if not contact_sheet_x4_path.is_file():
                problems.append(f"missing main text glyph contact-sheet x4 PNG: {contact_sheet_x4_rel}")
            elif contact_sheet_path.is_file():
                try:
                    contact_sheet = _png_index_image(contact_sheet_path)
                    contact_sheet_x4 = _png_index_image(contact_sheet_x4_path)
                except Exception as exc:
                    problems.append(f"main text glyph contact-sheet x4 decode failed: {exc}")
                else:
                    _check_index_scaled_image(
                        problems,
                        contact_sheet_x4,
                        contact_sheet,
                        scale=4,
                        label="main text glyph contact_sheet_x4.png",
                    )
    if not main_glyph_table_path.is_file() or main_glyph_table_path.stat().st_size != 0xF9A0:
        problems.append("main text glyph table raw export has wrong size")
    if not main_glyph_code_table_path.is_file() or main_glyph_code_table_path.stat().st_size != 1997 * 2:
        problems.append("main text glyph code table raw export has wrong size")

    midi_dir = asset_dir / "audio" / "midi"
    midi_paths = sorted(midi_dir.glob("song_*.mid")) if midi_dir.is_dir() else []
    if len(midi_paths) != 63:
        problems.append(f"MIDI file count mismatch: {len(midi_paths)} != 63")
    midi_infos: dict[int, dict[str, int]] = {}
    midi_summaries: dict[int, dict[str, Any]] = {}
    for song_id in range(63):
        midi_path = midi_dir / f"song_{song_id:02d}.mid"
        summary_path = midi_dir / f"song_{song_id:02d}.json"
        if not midi_path.is_file():
            problems.append(f"missing MIDI file: {midi_path.relative_to(asset_dir)}")
            continue
        if not summary_path.is_file():
            problems.append(f"missing MIDI summary: {summary_path.relative_to(asset_dir)}")
            continue
        try:
            midi_info = _standard_midi_info(midi_path)
        except Exception as exc:
            problems.append(f"invalid MIDI {midi_path.relative_to(asset_dir)}: {exc}")
            continue
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid MIDI summary {summary_path.relative_to(asset_dir)}: {exc}")
            continue
        midi_infos[song_id] = midi_info
        midi_summaries[song_id] = summary
        if int(midi_info["format"]) != 1 or int(midi_info["division"]) != 96:
            problems.append(f"MIDI format/division mismatch song_{song_id:02d}: {midi_info}")
        expected_tracks = int(summary.get("track_count", -1)) + 1
        if int(midi_info["track_count"]) != expected_tracks:
            problems.append(
                f"MIDI track-count mismatch song_{song_id:02d}: "
                f"{midi_info['track_count']} != {expected_tracks}"
            )
        if int(midi_info["end_of_track_count"]) != int(midi_info["track_count"]):
            problems.append(f"MIDI end-of-track mismatch song_{song_id:02d}: {midi_info}")
        if int(midi_info["note_on_count"]) != int(summary.get("note_count", -1)):
            problems.append(
                f"MIDI parsed note count mismatch song_{song_id:02d}: "
                f"{midi_info['note_on_count']} != {summary.get('note_count')}"
            )
        if int(midi_info["duration_ticks"]) != int(summary.get("duration_ticks", -1)):
            problems.append(
                f"MIDI parsed duration mismatch song_{song_id:02d}: "
                f"{midi_info['duration_ticks']} != {summary.get('duration_ticks')}"
            )
        if int(summary.get("track_count", 0)) <= 0 or int(summary.get("note_count", 0)) <= 0:
            problems.append(f"MIDI summary has no playable note content song_{song_id:02d}: {summary}")

    native_m4a = sorted((asset_dir / "audio" / "m4a_native").glob("*.m4a"))
    if len(native_m4a) != 297:
        problems.append(f"native GBA M4A file count mismatch: {len(native_m4a)} != 297")
    audio_readme = asset_dir / "audio" / "README.txt"
    if not audio_readme.is_file():
        problems.append("missing audio README")
    else:
        readme_text = audio_readme.read_text(encoding="utf-8", errors="replace")
        required_audio_readme_phrases = (
            "Playable desktop-friendly audio",
            "audio/midi/song_XX.mid",
            "audio/samples/sample_XX_XXXXXXXX.wav",
            "not MPEG-4/AAC",
            "not expected to play",
            "audio/song_table.tsv",
            "audio/samples.tsv",
        )
        missing_phrases = [phrase for phrase in required_audio_readme_phrases if phrase not in readme_text]
        if missing_phrases:
            problems.append(f"audio README missing required guidance: {missing_phrases}")
    native_m4a_readme = asset_dir / "audio" / "m4a_native" / "README.txt"
    if not native_m4a_readme.is_file():
        problems.append("missing native GBA M4A README")
    else:
        readme_text = native_m4a_readme.read_text(encoding="utf-8", errors="replace")
        if "not MPEG-4/AAC" not in readme_text or "not expected to play" not in readme_text:
            problems.append("native GBA M4A README does not clearly mark files as non-desktop-player audio")

    wav_paths = sorted((asset_dir / "audio" / "samples").glob("sample_*.wav"))
    if len(wav_paths) != 72:
        problems.append(f"WAV sample count mismatch: {len(wav_paths)} != 72")
    wav_infos: dict[str, dict[str, int]] = {}
    for path in wav_paths:
        try:
            info = _wav_info(path)
        except Exception as exc:
            problems.append(f"invalid WAV {path.relative_to(asset_dir)}: {exc}")
            continue
        if int(info["channel_count"]) != 1 or int(info["bits_per_sample"]) != 8:
            problems.append(f"WAV format mismatch {path.relative_to(asset_dir)}: {info}")
        if int(info["sample_rate"]) <= 0 or int(info["data_size"]) <= 0:
            problems.append(f"WAV sample metadata invalid {path.relative_to(asset_dir)}: {info}")
        if int(info["data_unique_values"]) < 4:
            problems.append(f"WAV sample has too little waveform variation {path.relative_to(asset_dir)}: {info}")
        wav_infos[path.relative_to(asset_dir).as_posix()] = info

    def _check_manifest_kind(rel_path: str, expected_kind: str, label: str) -> None:
        entry = entries_by_path.get(rel_path)
        if not isinstance(entry, dict):
            problems.append(f"missing {label} in manifest: {rel_path}")
            return
        actual_kind = str(entry.get("kind", ""))
        if actual_kind != expected_kind:
            problems.append(f"{label} kind mismatch {rel_path}: {actual_kind} != {expected_kind}")
        if not (asset_dir / rel_path).is_file():
            problems.append(f"missing {label} file: {rel_path}")

    song_table_path = asset_dir / "audio" / "song_table.tsv"
    if song_table_path.is_file():
        try:
            song_rows = _read_tsv_dicts(song_table_path)
        except Exception as exc:
            problems.append(f"invalid audio song table TSV: {exc}")
            song_rows = []
        if len(song_rows) == 63:
            all_track_paths: list[str] = []
            for row in song_rows:
                try:
                    song_id = int(row.get("song_id", "-1"))
                    track_count = int(row.get("track_count", "-1"))
                    midi_note_count = int(row.get("midi_note_count", "-1"))
                    midi_duration_ticks = int(row.get("midi_duration_ticks", "-1"))
                    track_paths = json.loads(str(row.get("track_paths", "[]")))
                except Exception as exc:
                    problems.append(f"invalid audio song TSV row: {row} ({exc})")
                    continue
                if not isinstance(track_paths, list):
                    problems.append(f"audio song track_paths is not a list song_{song_id:02d}: {track_paths!r}")
                    continue
                expected_midi = f"audio/midi/song_{song_id:02d}.mid"
                expected_summary = f"audio/midi/song_{song_id:02d}.json"
                expected_header = f"audio/songs/song_{song_id:02d}_header.bin"
                expected_native_header = f"audio/m4a_native/song_{song_id:02d}_header.m4a"
                if str(row.get("midi_path", "")) != expected_midi:
                    problems.append(f"audio song MIDI path mismatch song_{song_id:02d}: {row.get('midi_path')}")
                if str(row.get("midi_summary_path", "")) != expected_summary:
                    problems.append(f"audio song MIDI summary path mismatch song_{song_id:02d}: {row.get('midi_summary_path')}")
                _check_manifest_kind(expected_midi, "audio_midi", "audio MIDI")
                _check_manifest_kind(expected_summary, "audio_midi_summary", "audio MIDI summary")
                _check_manifest_kind(expected_header, "audio_song_header", "audio song header")
                _check_manifest_kind(expected_native_header, "audio_gba_m4a_song_header_native", "native GBA M4A song header")
                summary = midi_summaries.get(song_id)
                if summary:
                    if int(summary.get("track_count", -1)) != track_count:
                        problems.append(f"audio song TSV track count mismatch song_{song_id:02d}")
                    if int(summary.get("note_count", -1)) != midi_note_count:
                        problems.append(f"audio song TSV MIDI note count mismatch song_{song_id:02d}")
                    if int(summary.get("duration_ticks", -1)) != midi_duration_ticks:
                        problems.append(f"audio song TSV MIDI duration mismatch song_{song_id:02d}")
                    if int(summary.get("song_id", -1)) != song_id:
                        problems.append(f"audio MIDI summary song_id mismatch song_{song_id:02d}")
                if len(track_paths) != track_count:
                    problems.append(f"audio song TSV track path count mismatch song_{song_id:02d}: {len(track_paths)} != {track_count}")
                for track_id, track_path_value in enumerate(track_paths):
                    track_path = str(track_path_value)
                    expected_track = f"audio/songs/song_{song_id:02d}_track_{track_id:02d}.bin"
                    expected_native_track = f"audio/m4a_native/song_{song_id:02d}_track_{track_id:02d}.m4a"
                    if track_path != expected_track:
                        problems.append(f"audio song track path mismatch song_{song_id:02d} track_{track_id:02d}: {track_path}")
                    _check_manifest_kind(expected_track, "audio_song_track", "audio song track")
                    _check_manifest_kind(expected_native_track, "audio_gba_m4a_track_native", "native GBA M4A song track")
                    all_track_paths.append(expected_track)
            manifest_track_paths = sorted(
                rel_path for rel_path, entry in entries_by_path.items()
                if str(entry.get("kind", "")) == "audio_song_track"
            )
            if sorted(all_track_paths) != manifest_track_paths:
                problems.append("audio song TSV track paths do not cover manifest audio_song_track entries")

    sample_table_path = asset_dir / "audio" / "samples.tsv"
    sample_rows: list[dict[str, str]] = []
    sample_by_id: dict[int, dict[str, str]] = {}
    if sample_table_path.is_file():
        try:
            sample_rows = _read_tsv_dicts(sample_table_path)
        except Exception as exc:
            problems.append(f"invalid audio sample TSV: {exc}")
            sample_rows = []
        if len(sample_rows) == 72:
            for row in sample_rows:
                try:
                    sample_id = int(row.get("sample_id", "-1"))
                    sample_rate = int(row.get("sample_rate", "-1"))
                    sample_size = int(row.get("sample_size", "-1"))
                    references = json.loads(str(row.get("tone_references", "[]")))
                except Exception as exc:
                    problems.append(f"invalid audio sample TSV row: {row} ({exc})")
                    continue
                sample_by_id[sample_id] = row
                raw_path = str(row.get("raw_path", ""))
                pcm_path = str(row.get("pcm_path", ""))
                wav_path = str(row.get("wav_path", ""))
                summary_path = raw_path[:-len(".gba_wave.bin")] + ".json" if raw_path.endswith(".gba_wave.bin") else ""
                _check_manifest_kind(raw_path, "audio_gba_m4a_wave_sample", "audio GBA wave sample")
                _check_manifest_kind(pcm_path, "audio_pcm8_signed_sample", "audio PCM sample")
                _check_manifest_kind(wav_path, "audio_wav", "audio WAV sample")
                _check_manifest_kind(summary_path, "audio_sample_summary", "audio sample summary")
                if not isinstance(references, list):
                    problems.append(f"audio sample tone_references is not a list sample_{sample_id:02d}: {references!r}")
                    references = []
                if int(row.get("reference_count", "-1")) != len(references):
                    problems.append(f"audio sample reference_count mismatch sample_{sample_id:02d}")
                wav_info = wav_infos.get(wav_path)
                if wav_info:
                    if int(wav_info.get("sample_rate", -1)) != sample_rate:
                        problems.append(f"audio sample WAV rate mismatch sample_{sample_id:02d}")
                    if int(wav_info.get("data_size", -1)) != sample_size:
                        problems.append(f"audio sample WAV data size mismatch sample_{sample_id:02d}")
                if summary_path and (asset_dir / summary_path).is_file():
                    try:
                        summary = json.loads((asset_dir / summary_path).read_text(encoding="utf-8"))
                    except Exception as exc:
                        problems.append(f"invalid audio sample summary {summary_path}: {exc}")
                    else:
                        for key in ("sample_id", "sample_rate", "sample_size", "sample_addr", "raw_path", "pcm_path", "wav_path"):
                            expected_value = int(row[key]) if key in {"sample_id", "sample_rate", "sample_size"} else str(row[key])
                            actual_value = int(summary.get(key, -1)) if key in {"sample_id", "sample_rate", "sample_size"} else str(summary.get(key, ""))
                            if actual_value != expected_value:
                                problems.append(f"audio sample summary mismatch {summary_path} field {key}: {actual_value!r} != {expected_value!r}")

    tone_bank_path = asset_dir / "audio" / "tone_banks.tsv"
    if tone_bank_path.is_file():
        try:
            tone_bank_rows = _read_tsv_dicts(tone_bank_path)
        except Exception as exc:
            problems.append(f"invalid tone bank TSV: {exc}")
            tone_bank_rows = []
        if len(tone_bank_rows) == 2:
            for row in tone_bank_rows:
                try:
                    tone_bank_id = int(row.get("tone_bank_id", "-1"))
                except ValueError:
                    problems.append(f"invalid tone bank id row: {row}")
                    continue
                raw_path = str(row.get("raw_path", ""))
                native_path = str(row.get("native_path", ""))
                expected_native_path = f"audio/m4a_native/tone_bank_{tone_bank_id:02d}.bin"
                if native_path != expected_native_path:
                    problems.append(f"tone bank native path mismatch tone_bank_{tone_bank_id:02d}: {native_path}")
                _check_manifest_kind(raw_path, "audio_tone_bank", "audio tone bank")
                _check_manifest_kind(native_path, "audio_gba_m4a_tone_bank_native", "native GBA M4A tone bank")

    tone_voice_path = asset_dir / "audio" / "tone_bank_voices.tsv"
    if tone_voice_path.is_file():
        try:
            voice_rows = _read_tsv_dicts(tone_voice_path)
        except Exception as exc:
            problems.append(f"invalid tone bank voice TSV: {exc}")
            voice_rows = []
        expected_references: Counter[tuple[int, int]] = Counter()
        for row in sample_rows:
            try:
                references = json.loads(str(row.get("tone_references", "[]")))
            except Exception:
                references = []
            if isinstance(references, list):
                for reference in references:
                    if isinstance(reference, dict):
                        expected_references[(int(reference.get("tone_bank_id", -1)), int(reference.get("voice_id", -1)))] += 1
        actual_references: Counter[tuple[int, int]] = Counter()
        for row in voice_rows:
            try:
                tone_bank_id = int(row.get("tone_bank_id", "-1"))
                voice_id = int(row.get("voice_id", "-1"))
                sample_id = int(row.get("sample_id", "-1"))
            except ValueError:
                problems.append(f"invalid tone bank voice row: {row}")
                continue
            wav_path = str(row.get("wav_path", ""))
            if sample_id >= 0:
                sample_row = sample_by_id.get(sample_id)
                if sample_row is None:
                    problems.append(f"tone bank voice references missing sample {sample_id}: {row}")
                    continue
                actual_references[(tone_bank_id, voice_id)] += 1
                if wav_path != str(sample_row.get("wav_path", "")):
                    problems.append(f"tone bank voice WAV path mismatch tone_bank={tone_bank_id} voice={voice_id}")
                if wav_path not in wav_infos:
                    problems.append(f"tone bank voice WAV path missing or invalid tone_bank={tone_bank_id} voice={voice_id}: {wav_path}")
        if expected_references != actual_references:
            problems.append(
                "tone bank voice/sample reference mismatch: "
                f"expected={dict(expected_references)} actual={dict(actual_references)}"
            )

    referenced_text_path = asset_dir / "text" / "referenced_strings.json"
    referenced_text_tsv = asset_dir / "text" / "referenced_strings.tsv"
    if not referenced_text_path.is_file() or not referenced_text_tsv.is_file():
        problems.append("missing referenced CP932 text string indexes")
    else:
        try:
            referenced_strings = json.loads(referenced_text_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced text index: {exc}")
            referenced_strings = []
        if len(referenced_strings) != REFERENCED_TEXT_COUNT:
            problems.append(
                "referenced text string count mismatch: "
                f"{len(referenced_strings)} != {REFERENCED_TEXT_COUNT}"
            )
        by_addr = {str(item.get("addr", "")): item for item in referenced_strings if isinstance(item, dict)}
        expected_texts = {
            "0x080D6180": "金",
            "0x080D6184": "弩",
            "0x080DCE6C": "%2d",
            "0x080DF474": "%d",
            "0x080E01E8": "○",
            "0x080E01EC": "×",
            "0x080E17F4": "晴",
            "0x080E7CA4": "０",
            "0x080FAF1C": "---",
            "0x080FF40C": "未",
            "0x080D6138": "兵糧",
            "0x080D6148": "強弩",
            "0x080D61A8": "君主",
            "0x080D62D0": "虚報",
            "0x080D73CC": "物資輸送",
            "0x080DBA00": "祁山",
            "0x081E1A78": "させますか？",
            "0x081F6C38": "%s様を慕って、%sに\n%d00人の義勇兵が集まりました",
        }
        for addr, expected_text in expected_texts.items():
            actual = str((by_addr.get(addr) or {}).get("text", ""))
            if actual != expected_text:
                problems.append(f"referenced text mismatch {addr}: {actual!r}")

    referenced_table_index_path = asset_dir / "text" / "referenced_string_tables.json"
    if not referenced_table_index_path.is_file():
        problems.append("missing referenced text pointer-table index")
    else:
        try:
            referenced_table_index = json.loads(referenced_table_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid referenced text pointer-table index: {exc}")
            referenced_table_index = []
        if len(referenced_table_index) != 92:
            problems.append(f"referenced text pointer-table count mismatch: {len(referenced_table_index)} != 92")
        pointer_count = sum(int(item.get("pointer_count", 0)) for item in referenced_table_index if isinstance(item, dict))
        if pointer_count != 674:
            problems.append(f"referenced text pointer count mismatch: {pointer_count} != 674")

    text_window_index_path = asset_dir / "text" / "text_windows.json"
    if not text_window_index_path.is_file():
        problems.append("missing text window decoded index")
    else:
        try:
            text_windows = json.loads(text_window_index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append(f"invalid text window decoded index: {exc}")
            text_windows = []
        text_items = [item for item in text_windows if isinstance(item, dict) and "text" in item]
        u16_items = [item for item in text_windows if isinstance(item, dict) and str(item.get("decode", "")) == "u16"]
        code_items = [item for item in text_windows if isinstance(item, dict) and str(item.get("decode", "")) == "code_head"]
        raw_items = [item for item in text_windows if isinstance(item, dict) and str(item.get("decode", "")) == "raw"]
        if len(text_items) != 19:
            problems.append(f"text window decoded text count mismatch: {len(text_items)} != 19")
        if len(u16_items) != 1:
            problems.append(f"text window u16 table count mismatch: {len(u16_items)} != 1")
        if len(code_items) != 8:
            problems.append(f"text window code TSV count mismatch: {len(code_items)} != 8")
        if len(raw_items) != 2:
            problems.append(f"text window raw TSV count mismatch: {len(raw_items)} != 2")
        for item in text_items:
            rel_path = str(item.get("text_path", ""))
            if not rel_path or not (asset_dir / rel_path).is_file():
                problems.append(f"missing text window TXT: {item.get('name', '')}")
        for item in u16_items + code_items + raw_items:
            rel_path = str(item.get("table_path", ""))
            if not rel_path or not (asset_dir / rel_path).is_file():
                problems.append(f"missing text window TSV: {item.get('name', '')}")
        confirm_text = asset_dir / "text" / "windows" / "confirm_yes_no_prompt.txt"
        if not confirm_text.is_file() or confirm_text.read_text(encoding="utf-8") != "よろしいですか？":
            problems.append("text window TXT content mismatch: confirm_yes_no_prompt")
        advice_tsv = asset_dir / "text" / "windows" / "advice_message_id_table.tsv"
        if not advice_tsv.is_file() or "0\t10009\t0x2719" not in advice_tsv.read_text(encoding="utf-8"):
            problems.append("text window TSV content mismatch: advice_message_id_table")

    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit extracted GBA assets common-format files.")
    parser.add_argument("--asset-dir", default=str(DEFAULT_ASSET_DIR), help="Directory containing manifest.json")
    args = parser.parse_args()

    asset_dir = Path(args.asset_dir)
    part = "the common formats of the asset pack"
    try:
        manifest = _load_manifest(asset_dir)
        problems = audit_asset_common_formats(asset_dir, progress=lambda message: print(message, flush=True))
    except _local_files.LocalFileMissing as missing:
        count, faults = (0, []) if missing.file == _local_files.PACK_NAME else _local_files.present_file_faults(asset_dir, manifest)
        return _local_files.finish(
            "gba_asset_common_format_audit", f"{count} files by size and SHA-256" if count else "", (_local_files.left_out(part, missing),), faults)
    png_count = len(list(asset_dir.rglob("*.png")))
    bmp_count = len(list(asset_dir.rglob("*.bmp")))
    midi_count = len(list((asset_dir / "audio" / "midi").glob("song_*.mid")))
    wav_count = len(list((asset_dir / "audio" / "samples").glob("sample_*.wav")))
    text_count = len(list((asset_dir / "text").rglob("*.txt")))
    tsv_count = len(list((asset_dir / "text").rglob("*.tsv")))
    data_tsv_count = len(list((asset_dir / "data").rglob("*.tsv")))

    if problems:
        print(f"asset_dir={asset_dir}")
        print(f"entries={manifest.get('entry_count')} png={png_count} bmp={bmp_count} midi={midi_count} wav={wav_count} text_txt={text_count} text_tsv={tsv_count} data_tsv={data_tsv_count}")
        return _local_files.finish("gba_asset_common_format_audit", part, (), problems)

    print(f"asset_dir={asset_dir}")
    print(f"entries={manifest.get('entry_count')} png={png_count} bmp={bmp_count} midi={midi_count} wav={wav_count} text_txt={text_count} text_tsv={tsv_count} data_tsv={data_tsv_count}")
    print(f"manifest_sha256={manifest.get('manifest_sha256')}")
    return _local_files.finish("gba_asset_common_format_audit", f"{part}: {manifest['entry_count']} files", (), ())


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_asset_common_format_audit", main))
