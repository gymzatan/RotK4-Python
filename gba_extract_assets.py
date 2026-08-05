"""Extract known GBA Sangokushi IV assets into a standalone directory."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import argparse
import binascii
import json
import shutil
import struct
import unicodedata
import zlib

try:  # package layout
    from . import gba_assets as _assets
    from . import gba_assignment_reports as _assignment_reports
    from . import gba_battle_display as _battle_display
    from . import gba_battle_rom as _battle_rom
    from . import gba_force_runtime as _force_runtime
    from . import gba_officer_runtime as _officer_runtime
    from . import gba_profile_runtime as _profile
    from . import gba_rom_integrity as _rom_integrity
    from . import gba_runtime as _runtime
    from . import gba_runtime_codec as _runtime_codec
    from . import gba_static_data_regression as _static_reg
    from . import gba_text_message_regression as _text_reg
except Exception:  # standalone source layout
    import gba_assets as _assets  # type: ignore
    import gba_assignment_reports as _assignment_reports  # type: ignore
    import gba_battle_display as _battle_display  # type: ignore
    import gba_battle_rom as _battle_rom  # type: ignore
    import gba_force_runtime as _force_runtime  # type: ignore
    import gba_officer_runtime as _officer_runtime  # type: ignore
    import gba_profile_runtime as _profile  # type: ignore
    import gba_rom_integrity as _rom_integrity  # type: ignore
    import gba_runtime as _runtime  # type: ignore
    import gba_runtime_codec as _runtime_codec  # type: ignore
    import gba_static_data_regression as _static_reg  # type: ignore
    import gba_text_message_regression as _text_reg  # type: ignore


GBA_EXTRACTOR_NAME = "gba_extract_assets.py"
GBA_AUDIO_SONG_TABLE_OFFSET = 0x107D54
GBA_AUDIO_SONG_COUNT = 63
GBA_AUDIO_SONG_TABLE_STRIDE = 8
GBA_AUDIO_TONE_ENTRY_SIZE = 12
GBA_AUDIO_WAVE_HEADER_SIZE = 16
GBA_AUDIO_WAVE_FREQUENCY_SCALE = 1024
GBA_REFERENCED_TEXT_ADDR_MIN = 0x080D0000
GBA_REFERENCED_TEXT_ADDR_MAX = 0x08210000
GBA_REFERENCED_SHORT_TEXT_ADDR_MAX = 0x08110000
GBA_REFERENCED_TEXT_MAX_BYTES = 512
GBA_REFERENCED_TEXT_EXPLICIT_ADDRS = frozenset(
    tuple(range(0x081E1614, 0x081E1658, 4))
    + (
        0x081E16EC,
        0x081E16F0,
    )
)
GBA_REFERENCED_ROM_POINTER_TABLE_SOURCE_MIN = 0x080D0000
GBA_REFERENCED_ROM_POINTER_TABLE_MIN_COUNT = 4
GBA_REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_SPECS: tuple[dict[str, Any], ...] = (
    {
        "table_source_addr": 0x081E1914,
        "target_end_addr": 0x08219238,
        "unique_target_count": 6,
        "data_role": "referenced_rom_pointer_table_target_block_081e1914",
    },
    {
        "table_source_addr": 0x081E5E2C,
        "target_end_addr": 0x0821C34C,
        "unique_target_count": 6,
        "data_role": "referenced_rom_pointer_table_target_block_081e5e2c",
    },
    {
        "table_source_addr": 0x081F6D10,
        "target_end_addr": 0x0822A0B8,
        "unique_target_count": 8,
        "data_role": "referenced_rom_pointer_table_target_block_081f6d10",
    },
    {
        "table_source_addr": 0x081F7F48,
        "target_end_addr": 0x0821C724,
        "unique_target_count": 6,
        "data_role": "referenced_rom_pointer_table_target_block_081f7f48",
    },
)
GBA_REFERENCED_DATA_POINTER_TABLE_TARGET_SPECS: tuple[dict[str, Any], ...] = (
    {
        "table_addr": 0x080F9CC0,
        "pointer_count": 6,
        "target_end_addr": 0x0822293C,
        "data_role": "referenced_data_pointer_table_target_block_080f9cc0",
    },
    {
        "table_addr": 0x081E3970,
        "pointer_count": 28,
        "target_end_addr": 0x080DBAE0,
        "data_role": "referenced_data_pointer_table_target_block_081e3970",
    },
    {
        "table_addr": 0x081F6B8C,
        "pointer_count": 8,
        "target_end_addr": 0x080E691D,
        "data_role": "referenced_data_pointer_table_target_block_081f6b8c",
    },
    {
        "table_addr": 0x0820606C,
        "pointer_count": 19,
        "target_end_addr": 0x08206060,
        "data_role": "referenced_data_pointer_table_target_block_0820606c",
    },
    {
        "table_addr": 0x082095A4,
        "pointer_count": 7,
        "target_end_addr": 0x082095A4,
        "data_role": "referenced_data_pointer_table_target_block_082095a4",
    },
    {
        "table_addr": 0x0822A0B8,
        "pointer_count": 2,
        "target_end_addr": 0x0822A0B8,
        "data_role": "referenced_data_pointer_table_target_block_0822a0b8",
    },
    {
        "table_addr": 0x0824CC58,
        "pointer_count": 83,
        "target_end_addr": 0x0824CC58,
        "data_role": "referenced_data_pointer_table_target_block_0824cc58",
    },
)
GBA_MIDI_TICKS_PER_QUARTER = 96
GBA_MIDI_GOTO_EXPANSIONS = 2
GBA_MIDI_MAX_TRACK_TICKS = GBA_MIDI_TICKS_PER_QUARTER * 60 * 8
GBA_MIDI_MAX_EVENTS_PER_TRACK = 50000
GBA_M4A_WAIT_TICKS = (
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 20, 21, 22, 23, 24, 28, 30, 32, 36, 40,
    42, 44, 48, 52, 54, 56, 60, 64, 66, 68, 72, 76, 78, 80,
    84, 88, 90, 92, 96,
)
GBA_M4A_NOTE_TICKS = (
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16,
    17, 18, 19, 20, 21, 22, 23, 24, 28, 30, 32, 36, 40, 42,
    44, 48, 52, 54, 56, 60, 64, 66, 68, 72, 76, 78, 80, 84,
    88, 90, 92, 96,
)
GBA_CITY_INFO_ASSET_TABLE_ADDR = 0x08272380
GBA_CITY_INFO_ASSET_POINTER_COUNT = 13
GBA_CITY_INFO_PALETTE_TABLE_ADDR = 0x082723B4
GBA_CITY_INFO_PALETTE_COUNT = 4
GBA_CITY_INFO_PAGE_RESOURCE_IDS = frozenset(range(6))
GBA_CITY_INFO_PAGE_BYTE_COUNT = 0x2000
GBA_CITY_INFO_PAGE_TILE_COUNT = GBA_CITY_INFO_PAGE_BYTE_COUNT // 0x20
GBA_CITY_INFO_PAGE_DISPLAY_COUNT = 2
GBA_CITY_INFO_PAGE_DISPLAY_TILE_COUNT = GBA_CITY_INFO_PAGE_TILE_COUNT // GBA_CITY_INFO_PAGE_DISPLAY_COUNT
GBA_CITY_INFO_PAGE_TILE_COLUMNS = 32
GBA_CITY_INFO_PAGE_TILE_ROWS = 4
GBA_CITY_INFO_PAGE_LOGICAL_COLUMNS = 16
GBA_CITY_INFO_PAGE_LOGICAL_ROWS = 1
GBA_CITY_INFO_PAGE_LOGICAL_WIDTH_TILES = 2
GBA_CITY_INFO_PAGE_LOGICAL_HEIGHT_TILES = 4
GBA_BATTLE_SETUP_BG_PALETTE_ADDR = 0x082723D4
GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS = (0x082806C8, 0x082806E8, 0x08280748)
GBA_BATTLE_VISUAL_DECODE_PALETTE_ADDR = 0x08280728
GBA_FACE_CODE_TABLE_ADDR = 0x08219DDC
GBA_FACE_RESOURCE_POINTER_TABLE_ADDR = 0x08280CC8
GBA_FACE_RESOURCE_COUNT = 0x250
GBA_FACE_RESOURCE_BLOCK_SIZE = 0x3E0
GBA_FACE_PALETTE_SIZE = 0x20
GBA_FACE_TILE_COUNT = 30
GBA_FACE_TILE_COLUMNS = 5
GBA_FACE_TILE_ROWS = 6
GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR = 0x0827DD54
GBA_BATTLE_NUMERIC_GLYPH_PALETTE_COLOR_COUNT = 32
GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR = 0x0827F7E8
GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT = 11
GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE = 0x20
GBA_MAIN_TEXT_GLYPH_TABLE_ADDR = 0x081E5EAC
GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR = 0x081F584C
GBA_MAIN_TEXT_GLYPH_COUNT = 0x07CD
GBA_MAIN_TEXT_GLYPH_RECORD_SIZE = 0x20
GBA_MAIN_TEXT_GLYPH_CONTACT_COLUMNS = 32
GBA_MAIN_TEXT_GLYPH_ZOOM = 4
GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR = 0x0827DD28
GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT = 11
GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR = GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR
GBA_REFERENCED_BATTLE_4BPP_PALETTE_COLOR_COUNT = GBA_BATTLE_NUMERIC_GLYPH_PALETTE_COLOR_COUNT
GBA_REFERENCED_BGR555_POINTER_TABLE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "referenced_palette_table_081f7b10",
        "table_addr": 0x081F7B10,
        "pointer_count": 5,
        "color_count": 128,
        "role": "referenced_081f7b10_bgr555_palette_table",
    },
)
GBA_REFERENCED_BGR555_VARIABLE_POINTER_TABLE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "referenced_palette_table_081e24a4",
        "table_addr": 0x081E24A4,
        "pointer_count": 27,
        "target_end_addr": 0x0828633C,
        "role": "referenced_081e24a4_bgr555_palette_blocks",
    },
    {
        "name": "referenced_palette_table_081f77d8",
        "table_addr": 0x081F77D8,
        "pointer_count": 50,
        "target_end_addr": 0x08285430,
        "role": "referenced_081f77d8_bgr555_palette_blocks",
    },
)
GBA_REFERENCED_BGR555_DIRECT_PALETTE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "palette_addr": 0x08280B48,
        "color_count": 192,
        "role": "code_or_table_referenced_nontransparent_bgr555_palette_block",
    },
)
GBA_REFERENCED_BGR555_PALETTE_CONTAINER_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "referenced_palette_container_0827a034",
        "container_addr": 0x0827A034,
        "pointer_count": 2,
        "palette_addr": 0x0827A03C,
        "palette_color_count": 1088,
        "chunk_color_count": 64,
        "role": "code_referenced_tilemap_palette_block_0827a034",
        "source_addrs": (0x0806D2EC, 0x080E827C),
    },
)
GBA_8BPP_TILE_BYTES = 0x40
GBA_NATIVE_SCREEN_TILE_COLUMNS = 30
GBA_NATIVE_SCREEN_TILE_ROWS = 20
GBA_NATIVE_SCREEN_MAP_BYTES = GBA_NATIVE_SCREEN_TILE_COLUMNS * GBA_NATIVE_SCREEN_TILE_ROWS * 2
GBA_NATIVE_SCREEN_PIXEL_WIDTH = GBA_NATIVE_SCREEN_TILE_COLUMNS * 8
GBA_NATIVE_SCREEN_PIXEL_HEIGHT = GBA_NATIVE_SCREEN_TILE_ROWS * 8
GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR = 0x08281608
GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT = 25
GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_SIZE = 0x340
GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT = 25
GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS = 5
GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS = 5
GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR = 0x08246C08
GBA_REFERENCED_4BPP_POINTER_COUNT = 152
GBA_REFERENCED_4BPP_TARGET_RANGES = (
    (0x0823F000, 0x08250000),
    (0x083B0000, 0x083D0000),
)
GBA_REFERENCED_BGR555_PALETTE_ADDR_MIN = 0x0827DCE8
GBA_REFERENCED_BGR555_PALETTE_ADDR_MAX = 0x08286400
GBA_REFERENCED_BGR555_PALETTE_TRANSPARENT_COLOR = 0x7C1F
GBA_REFERENCED_DATA_CANDIDATE_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x080D1E78, 0x080D2170, "code_or_table_referenced_data_range_080d1e78"),
    (0x080D2F54, 0x080D3508, "code_or_table_referenced_data_range_080d2f54"),
    (0x080D73B4, 0x080D73CC, "code_or_table_referenced_data_range_080d73b4"),
    (0x080DC00C, 0x080DC02C, "code_or_table_referenced_data_range_080dc00c"),
    (0x080E1114, 0x080E1214, "code_or_table_referenced_data_range_080e1114"),
    (0x080E190C, 0x080E1920, "code_or_table_referenced_data_range_080e190c"),
    (0x080E3454, 0x080E346C, "code_or_table_referenced_data_range_080e3454"),
    (0x080E3ADC, 0x080E3AE0, "code_or_table_referenced_data_range_080e3adc"),
    (0x080E4ECC, 0x080E5430, "code_or_table_referenced_data_range_080e4ecc"),
    (0x080EBA50, 0x080EBA68, "code_or_table_referenced_data_range_080eba50"),
    (0x080ED460, 0x080ED4B4, "code_or_table_referenced_data_range_080ed460"),
    (0x080ED6E0, 0x080ED760, "code_or_table_referenced_data_range_080ed6e0"),
    (0x080ED7F0, 0x080EDED4, "code_or_table_referenced_data_range_080ed7f0"),
    (0x080EECE8, 0x080EECEC, "code_or_table_referenced_data_range_080eece8"),
    (0x080EED1C, 0x080EED28, "code_or_table_referenced_data_range_080eed1c"),
    (0x080EEEBC, 0x080EEED4, "code_or_table_referenced_data_range_080eeebc"),
    (0x080F0000, 0x080F018C, "code_or_table_referenced_data_range_080f0000"),
    (0x080F0808, 0x080F0AE4, "code_or_table_referenced_data_range_080f0808"),
    (0x080F8A54, 0x080F8A70, "code_or_table_referenced_data_range_080f8a54"),
    (0x080F9CC0, 0x080FA318, "code_or_table_referenced_data_range_080f9cc0"),
    (0x080FAEA0, 0x080FAEEC, "code_or_table_referenced_data_range_080faea0"),
    (0x080FAF0C, 0x080FAF14, "code_or_table_referenced_data_range_080faf0c"),
    (0x080FFD04, 0x080FFD54, "code_or_table_referenced_data_range_080ffd04"),
    (0x08100000, 0x08107850, "code_or_table_referenced_data_range_08100000"),
    (0x081E1720, 0x081E1768, "code_or_table_referenced_data_range_081e1720"),
    (0x080E59F0, 0x080E5A04, "strict_unclassified_high_confidence_range_080e59f0"),
    (0x080E69AC, 0x080E6F58, "strict_unclassified_high_confidence_range_080e69ac"),
    (0x080E9F3C, 0x080E9F48, "strict_unclassified_high_confidence_range_080e9f3c"),
    (0x080EA144, 0x080EA148, "strict_unclassified_high_confidence_range_080ea144"),
    (0x080EAE20, 0x080EB51C, "strict_unclassified_high_confidence_range_080eae20"),
    (0x080F0408, 0x080F0520, "strict_unclassified_high_confidence_range_080f0408"),
    (0x080F0D5C, 0x080F0D80, "strict_unclassified_high_confidence_range_080f0d5c"),
    (0x080F149C, 0x080F14A0, "strict_unclassified_high_confidence_range_080f149c"),
    (0x080F3D7C, 0x080F3D80, "strict_unclassified_high_confidence_range_080f3d7c"),
    (0x080FCC2C, 0x080FCC58, "strict_unclassified_high_confidence_range_080fcc2c"),
    (0x080FF350, 0x080FF358, "strict_unclassified_high_confidence_range_080ff350"),
    (0x080FF4A4, 0x080FF4BC, "strict_unclassified_high_confidence_range_080ff4a4"),
    (0x081E13B0, 0x081E1588, "strict_unclassified_high_confidence_range_081e13b0"),
    (0x081E1784, 0x081E1914, "strict_unclassified_high_confidence_range_081e1784"),
    (0x081E192C, 0x081E1A64, "strict_unclassified_high_confidence_range_081e192c"),
    (0x081E1B10, 0x081E1B14, "strict_unclassified_high_confidence_range_081e1b10"),
    (0x081E1CF4, 0x081E1D14, "strict_unclassified_high_confidence_range_081e1cf4"),
    (0x081E1D44, 0x081E1D84, "strict_unclassified_high_confidence_range_081e1d44"),
    (0x081E1DB4, 0x081E23BC, "strict_unclassified_high_confidence_range_081e1db4"),
    (0x081E23EC, 0x081E24A4, "strict_unclassified_high_confidence_range_081e23ec"),
    (0x081E251C, 0x081E2E40, "strict_unclassified_high_confidence_range_081e251c"),
    (0x081E2E6C, 0x081E3558, "strict_unclassified_high_confidence_range_081e2e6c"),
    (0x081E356C, 0x081E3578, "strict_unclassified_high_confidence_range_081e356c"),
    (0x081E35DC, 0x081E35E4, "strict_unclassified_high_confidence_range_081e35dc"),
    (0x081E35F8, 0x081E3668, "strict_unclassified_high_confidence_range_081e35f8"),
    (0x081E3674, 0x081E3678, "strict_unclassified_high_confidence_range_081e3674"),
    (0x081E371C, 0x081E3724, "strict_unclassified_high_confidence_range_081e371c"),
    (0x081E3754, 0x081E396C, "strict_unclassified_high_confidence_range_081e3754"),
    (0x081E39E0, 0x081E3BA4, "strict_unclassified_high_confidence_range_081e39e0"),
    (0x081E3BB4, 0x081E3C0C, "strict_unclassified_high_confidence_range_081e3bb4"),
    (0x081E3C5C, 0x081E3C60, "strict_unclassified_high_confidence_range_081e3c5c"),
    (0x081E3C90, 0x081E3D58, "strict_unclassified_high_confidence_range_081e3c90"),
    (0x081E3E18, 0x081E4538, "strict_unclassified_high_confidence_range_081e3e18"),
    (0x081E4550, 0x081E45D4, "strict_unclassified_high_confidence_range_081e4550"),
    (0x081E45EC, 0x081E46B4, "strict_unclassified_high_confidence_range_081e45ec"),
    (0x081E46D8, 0x081E46DC, "strict_unclassified_high_confidence_range_081e46d8"),
    (0x081E46F4, 0x081E46F8, "strict_unclassified_high_confidence_range_081e46f4"),
    (0x081E4728, 0x081E4730, "strict_unclassified_high_confidence_range_081e4728"),
    (0x081E4784, 0x081E4798, "strict_unclassified_high_confidence_range_081e4784"),
    (0x081E47D4, 0x081E4848, "strict_unclassified_high_confidence_range_081e47d4"),
    (0x081E48F8, 0x081E4934, "strict_unclassified_high_confidence_range_081e48f8"),
    (0x081E4950, 0x081E4958, "strict_unclassified_high_confidence_range_081e4950"),
    (0x081E49B8, 0x081E49C8, "strict_unclassified_high_confidence_range_081e49b8"),
    (0x081E49E0, 0x081E49E4, "strict_unclassified_high_confidence_range_081e49e0"),
    (0x081E4A14, 0x081E4A54, "strict_unclassified_high_confidence_range_081e4a14"),
    (0x081E4A98, 0x081E4AAC, "strict_unclassified_high_confidence_range_081e4a98"),
    (0x081E4B18, 0x081E4B1C, "strict_unclassified_high_confidence_range_081e4b18"),
    (0x081E4B38, 0x081E4B68, "strict_unclassified_high_confidence_range_081e4b38"),
    (0x081E4BA8, 0x081E4D28, "strict_unclassified_high_confidence_range_081e4ba8"),
    (0x081E4E28, 0x081E5E2C, "strict_unclassified_high_confidence_range_081e4e28"),
    (0x081E5E44, 0x081E5E5C, "strict_unclassified_high_confidence_range_081e5e44"),
    (0x081E5E80, 0x081E5E88, "strict_unclassified_high_confidence_range_081e5e80"),
    (0x081F6878, 0x081F6890, "strict_unclassified_high_confidence_range_081f6878"),
    (0x081F6944, 0x081F694C, "strict_unclassified_high_confidence_range_081f6944"),
    (0x081F6B0C, 0x081F6B14, "strict_unclassified_high_confidence_range_081f6b0c"),
    (0x081F6B44, 0x081F6B8C, "strict_unclassified_high_confidence_range_081f6b44"),
    (0x081F6C98, 0x081F6CA0, "strict_unclassified_high_confidence_range_081f6c98"),
    (0x081F6D40, 0x081F6DE0, "strict_unclassified_high_confidence_range_081f6d40"),
    (0x081F6E00, 0x081F6E10, "strict_unclassified_high_confidence_range_081f6e00"),
    (0x081F6E38, 0x081F7158, "strict_unclassified_high_confidence_range_081f6e38"),
    (0x081F7178, 0x081F71E0, "strict_unclassified_high_confidence_range_081f7178"),
    (0x081F71F8, 0x081F7510, "strict_unclassified_high_confidence_range_081f71f8"),
    (0x081F7538, 0x081F755C, "strict_unclassified_high_confidence_range_081f7538"),
    (0x081F7588, 0x081F7590, "strict_unclassified_high_confidence_range_081f7588"),
    (0x081F75A0, 0x081F75A8, "strict_unclassified_high_confidence_range_081f75a0"),
    (0x081F75BC, 0x081F7620, "strict_unclassified_high_confidence_range_081f75bc"),
    (0x081F7640, 0x081F764C, "strict_unclassified_high_confidence_range_081f7640"),
    (0x081F7684, 0x081F769C, "strict_unclassified_high_confidence_range_081f7684"),
    (0x081F76F4, 0x081F776C, "strict_unclassified_high_confidence_range_081f76f4"),
    (0x081F778C, 0x081F77D8, "strict_unclassified_high_confidence_range_081f778c"),
    (0x081F78A0, 0x081F78B8, "strict_unclassified_high_confidence_range_081f78a0"),
    (0x081F78C4, 0x081F78CE, "strict_unclassified_high_confidence_range_081f78c4"),
    (0x081F7B24, 0x081F7BEC, "strict_unclassified_high_confidence_range_081f7b24"),
    (0x081F7C24, 0x081F7C38, "strict_unclassified_high_confidence_range_081f7c24"),
    (0x081F7C54, 0x081F7F24, "strict_unclassified_high_confidence_range_081f7c54"),
    (0x081F7F3C, 0x081F7F48, "strict_unclassified_high_confidence_range_081f7f3c"),
    (0x081F7F60, 0x081F7FA8, "strict_unclassified_high_confidence_range_081f7f60"),
    (0x081F7FC0, 0x081F7FD8, "strict_unclassified_high_confidence_range_081f7fc0"),
    (0x081F8014, 0x081F80A0, "strict_unclassified_high_confidence_range_081f8014"),
    (0x081F80B8, 0x081F8200, "strict_unclassified_high_confidence_range_081f80b8"),
    (0x081F821C, 0x081F82B4, "strict_unclassified_high_confidence_range_081f821c"),
    (0x081F82FC, 0x081F8398, "strict_unclassified_high_confidence_range_081f82fc"),
    (0x081F83E4, 0x081F8420, "strict_unclassified_high_confidence_range_081f83e4"),
    (0x081F8430, 0x081F849C, "strict_unclassified_high_confidence_range_081f8430"),
    (0x081F84B4, 0x081F84D0, "strict_unclassified_high_confidence_range_081f84b4"),
    (0x081F8514, 0x081F8538, "strict_unclassified_high_confidence_range_081f8514"),
    (0x081F8568, 0x081F85D4, "strict_unclassified_high_confidence_range_081f8568"),
    (0x081F8640, 0x081F8708, "strict_unclassified_high_confidence_range_081f8640"),
    (0x081F8728, 0x081F9034, "strict_unclassified_high_confidence_range_081f8728"),
    (0x081F9044, 0x081F9106, "strict_unclassified_high_confidence_range_081f9044"),
    (0x081F9140, 0x081F9198, "strict_unclassified_high_confidence_range_081f9140"),
    (0x081F91C0, 0x081F9224, "strict_unclassified_high_confidence_range_081f91c0"),
    (0x081F9234, 0x081F93E8, "strict_unclassified_high_confidence_range_081f9234"),
    (0x081F93F8, 0x081F9638, "strict_unclassified_high_confidence_range_081f93f8"),
    (0x081F9650, 0x081F96B0, "strict_unclassified_high_confidence_range_081f9650"),
    (0x0820606C, 0x08206070, "strict_unclassified_high_confidence_range_0820606c"),
    (0x082095A4, 0x082095C0, "strict_unclassified_high_confidence_range_082095a4"),
    (0x08219238, 0x08219DDC, "strict_unclassified_high_confidence_range_08219238"),
    (0x0821C724, 0x0821C728, "strict_unclassified_high_confidence_range_0821c724"),
    (0x0822A0B8, 0x0822B940, "strict_unclassified_high_confidence_range_0822a0b8"),
    (0x0823F320, 0x0823F328, "strict_unclassified_high_confidence_range_0823f320"),
    (0x0824CC58, 0x0824CDC4, "strict_unclassified_high_confidence_range_0824cc58"),
    (0x0827A034, 0x0827A8BC, "strict_unclassified_high_confidence_range_0827a034"),
    (0x0827C0BC, 0x0827C0C4, "strict_unclassified_high_confidence_range_0827c0bc"),
    (0x0827DCE4, 0x0827DCE8, "strict_unclassified_high_confidence_range_0827dce4"),
    (0x0827E0F4, 0x0827E0F8, "strict_unclassified_high_confidence_range_0827e0f4"),
    (0x08280B48, 0x08280CC8, "strict_unclassified_high_confidence_range_08280b48"),
    (0x0828633C, 0x08286418, "strict_unclassified_high_confidence_range_0828633c"),
    (0x084C6120, 0x084C6A1C, "code_referenced_high_pointer_table_region_084c6120"),
)
GBA_NATIVE_DIRECT_LOAD_TARGETS = {
    0x08000ECC: "memcpy",
    0x08001368: "palette",
    0x080013C8: "tile",
}
GBA_NATIVE_TILEMAP_COPY_TARGET = 0x080014C4
GBA_NATIVE_TILEMAP_COPY_RENDER_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "src_0822B940_chr_0822A680",
        "map_addr": 0x0822B940,
        "width_tiles": 30,
        "height_tiles": 20,
        "tile_addr": 0x0822A680,
        "tile_count": 150,
        "bits_per_pixel": 4,
        "tile_base": 0x2BF,
        "palette_windows": ((0x50, 0x0822BE00, 16),),
        "source_call_addr": 0x08084C6C,
        "tile_load_call_addr": 0x08084C52,
        "palette_load_call_addr": 0x08084C38,
    },
    {
        "name": "src_0823B650_chr_0823AD70",
        "map_addr": 0x0823B650,
        "width_tiles": 30,
        "height_tiles": 20,
        "tile_addr": 0x0823AD70,
        "tile_count": 71,
        "bits_per_pixel": 4,
        "tile_base": 0x80,
        "palette_windows": ((0x40, 0x0823BB20, 32),),
        "source_call_addr": 0x08077A8C,
        "tile_load_call_addr": 0x08077A72,
        "palette_load_call_addr": 0x08077A64,
    },
    {
        "name": "src_08247188_chr_08246E68",
        "map_addr": 0x08247188,
        "width_tiles": 30,
        "height_tiles": 20,
        "tile_addr": 0x08246E68,
        "tile_count": 0x7A,
        "bits_per_pixel": 4,
        "tile_base": 0x242,
        "palette_windows": ((0x70, 0x082488CC, 16),),
        "source_call_addr": 0x080B6726,
        "tile_load_call_addr": 0x080B670C,
        "palette_load_call_addr": 0x0806E228,
    },
    {
        "name": "src_08248608_chr_08247F68",
        "map_addr": 0x08248608,
        "width_tiles": 19,
        "height_tiles": 18,
        "tile_addr": 0x08247F68,
        "tile_count": 0x7A,
        "bits_per_pixel": 4,
        "tile_base": 0x2BF,
        "palette_windows": ((0x40, 0x082488EC, 32),),
        "source_call_addr": 0x080B7B0A,
        "tile_load_call_addr": 0x080B7AF0,
        "palette_load_call_addr": 0x0806E21E,
    },
)
GBA_NATIVE_BG_082829BC_PALETTE_SETS: tuple[dict[str, Any], ...] = tuple(
    {
        "name": f"palette_08281fbc_slot_{palette_id:02d}",
        "windows": (
            (0x60, 0x08281FBC + palette_id * 0x100, 32),
            (0xA0, 0x08281FFC + palette_id * 0x100, 96),
        ),
    }
    for palette_id in range(10)
)

GBA_NATIVE_POINTER_TABLE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "native_tile_table_08263714",
        "table_addr": 0x08263714,
        "pointer_count": 40,
        "bits_per_pixel": 4,
        "render_tile_sheet_palette_variants": True,
        "palette_sets": (
            {"name": "palette_082637b4", "windows": ((0x00, 0x082637B4, 32),)},
            {"name": "palette_082637f4", "windows": ((0x00, 0x082637F4, 32),)},
            {"name": "palette_08263814", "windows": ((0x00, 0x08263814, 16),)},
            {"name": "palette_08263834", "windows": ((0x00, 0x08263834, 32),)},
            {"name": "palette_08263854", "windows": ((0x00, 0x08263854, 16),)},
            {"name": "palette_08263874", "windows": ((0x00, 0x08263874, 32),)},
            {"name": "palette_08263894", "windows": ((0x00, 0x08263894, 16),)},
        ),
    },
    {
        "name": "native_tile_table_0826524c",
        "table_addr": 0x0826524C,
        "pointer_count": 5,
        "bits_per_pixel": 4,
        "render_tile_sheet_palette_variants": True,
        "palette_sets": (
            {"name": "palette_08265260", "windows": ((0x00, 0x08265260, 16),)},
            {"name": "palette_08265280", "windows": ((0x00, 0x08265280, 16),)},
            {"name": "palette_082652a0", "windows": ((0x00, 0x082652A0, 16),)},
        ),
    },
    {
        "name": "native_bg_table_0823bb00",
        "table_addr": 0x0823BB00,
        "pointer_count": 8,
        "bits_per_pixel": 4,
        "palette_sets": (
            {"name": "palette_0823bb60", "windows": ((0x60, 0x0823BB60, 16),)},
            {"name": "palette_0823bb80", "windows": ((0x60, 0x0823BB80, 16),)},
        ),
    },
    {
        "name": "native_bg_table_08281b6c",
        "table_addr": 0x08281B6C,
        "pointer_count": 11,
        "bits_per_pixel": 8,
        "palette_sets": (
            {"name": "palette_08281b98_08281bd8", "windows": ((0x60, 0x08281B98, 32), (0xA0, 0x08281BD8, 96))},
        ),
    },
    {
        "name": "native_bg_table_08281f98",
        "table_addr": 0x08281F98,
        "pointer_count": 9,
        "bits_per_pixel": 8,
        "palette_sets": (
            {"name": "palette_08281c98_08281cd8", "windows": ((0x60, 0x08281C98, 32), (0xA0, 0x08281CD8, 96))},
            {"name": "palette_08281d98_08281dd8", "windows": ((0x60, 0x08281D98, 32), (0xA0, 0x08281DD8, 96))},
            {"name": "palette_08281e98_08281ed8", "windows": ((0x60, 0x08281E98, 32), (0xA0, 0x08281ED8, 96))},
        ),
    },
    {
        "name": "native_bg_table_082829bc",
        "table_addr": 0x082829BC,
        "pointer_count": 21,
        "bits_per_pixel": 8,
        "palette_sets": GBA_NATIVE_BG_082829BC_PALETTE_SETS,
    },
    {
        "name": "native_bg_table_08285430",
        "table_addr": 0x08285430,
        "pointer_count": 75,
        "bits_per_pixel": 8,
        "palette_sets": (
            {"name": "palette_0828555c", "windows": ((0x00, 0x0828555C, 256),)},
        ),
    },
    {
        "name": "native_bg_table_0828633c",
        "table_addr": 0x0828633C,
        "pointer_count": 55,
        "bits_per_pixel": 4,
        "palette_sets": (
            {"name": "palette_08286418", "windows": ((0x00, 0x08286418, 128),)},
            {"name": "palette_08286518", "windows": ((0x00, 0x08286518, 128),)},
        ),
    },
    {
        "name": "native_bg_table_08286618",
        "table_addr": 0x08286618,
        "pointer_count": 5,
        "bits_per_pixel": 8,
        "palette_sets": (
            {"name": "palette_08286418_08286458", "windows": ((0x60, 0x08286418, 32), (0xA0, 0x08286458, 96))},
            {"name": "palette_08286518_08286558", "windows": ((0x60, 0x08286518, 32), (0xA0, 0x08286558, 96))},
        ),
    },
)
GBA_NATIVE_2X4_METATILE_STRIP_TABLE_RESOURCES = frozenset({
    ("native_tile_table_08263714", 8),
    ("native_tile_table_08263714", 9),
})
GBA_NATIVE_2X4_METATILE_STRIP_DIRECT_LOADS = frozenset({
    (0x0825D714, 128),
    (0x0825F714, 128),
    (0x08261714, 128),
    (0x08262714, 128),
})
GBA_NATIVE_DIRECT_ADJACENT_TILE_PALETTE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "tile_addr": 0x0823F348,
        "tile_count": 16,
        "tile_load_call_addr": 0x0806B848,
        "tile_dst": 232,
        "palette_addr": 0x0823F328,
        "palette_color_count": 16,
        "palette_load_call_addr": 0x0806DBAC,
        "palette_dst": 152,
        "windows": ((0, 16, "adjacent_palette_0823f328"),),
    },
    {
        "tile_addr": 0x0827C0E4,
        "tile_count": 224,
        "tile_load_call_addr": 0x0806D894,
        "tile_dst": 192,
        "palette_addr": 0x0827C0C4,
        "palette_color_count": 16,
        "palette_load_call_addr": 0x0806B7E0,
        "palette_dst": 136,
        "windows": ((0, 16, "adjacent_palette_0827c0c4"),),
    },
    {
        "tile_addr": 0x0827DD94,
        "tile_count": 27,
        "tile_load_call_addr": 0x0806B74A,
        "tile_dst": 192,
        "palette_addr": 0x0827DD54,
        "palette_color_count": 32,
        "palette_load_call_addr": 0x08021682,
        "palette_dst": 136,
        "windows": (
            (0, 16, "adjacent_palette_0827dd54_window_00"),
            (16, 16, "adjacent_palette_0827dd54_window_01"),
        ),
    },
)
GBA_NATIVE_0823BB00_EXPLICIT_TILEMAP_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "pair_06_map_07_4bpp_30x20",
        "tile_resource_id": 6,
        "map_resource_id": 7,
        "bits_per_pixel": 4,
        "width_tiles": 30,
        "height_tiles": 20,
        "palette_sets": (
            {"name": "palette_0823bb20", "windows": ((0x40, 0x0823BB20, 32),)},
        ),
        "bg_map_layout_role": "native_bg_table_0823bb00_explicit_bg_screen_map",
        "screen_layout_role": "native_bg_table_0823bb00_explicit_tilemap_screen",
        "tile_load_call_addr": 0x08077A72,
        "palette_load_call_addr": 0x08077A64,
        "tilemap_call_addr": 0x08077A8C,
    },
)
GBA_NATIVE_08263714_SMALL_BG_MAP_LAYOUTS: dict[int, tuple[int, int]] = {
    11: (10, 7),
    12: (10, 7),
    13: (20, 7),
    14: (20, 7),
    16: (10, 7),
    17: (10, 7),
    18: (20, 7),
    19: (20, 7),
    21: (10, 7),
    22: (10, 7),
    23: (20, 7),
    24: (20, 7),
    26: (10, 7),
    27: (10, 7),
    28: (20, 7),
    29: (20, 7),
    31: (10, 7),
    32: (10, 7),
    33: (20, 7),
    34: (20, 7),
    36: (10, 7),
    37: (10, 7),
    38: (20, 7),
    39: (20, 7),
}
GBA_NATIVE_08285430_EXPLICIT_TILEMAP_SPECS: tuple[dict[str, Any], ...] = (
    {"name": "pair_02_map_03_4bpp_30x20", "tile_resource_id": 2, "map_resource_id": 3, "bits_per_pixel": 4, "width_tiles": 30, "height_tiles": 20},
    {"name": "pair_04_map_05_4bpp_30x20", "tile_resource_id": 4, "map_resource_id": 5, "bits_per_pixel": 4, "width_tiles": 30, "height_tiles": 20},
    {"name": "pair_06_map_07_8bpp_30x35", "tile_resource_id": 6, "map_resource_id": 7, "bits_per_pixel": 8, "width_tiles": 30, "height_tiles": 35},
    {"name": "pair_08_map_09_8bpp_30x35", "tile_resource_id": 8, "map_resource_id": 9, "bits_per_pixel": 8, "width_tiles": 30, "height_tiles": 35},
    {"name": "pair_28_map_29_4bpp_30x20", "tile_resource_id": 28, "map_resource_id": 29, "bits_per_pixel": 4, "width_tiles": 30, "height_tiles": 20},
    {"name": "pair_30_map_31_4bpp_30x20", "tile_resource_id": 30, "map_resource_id": 31, "bits_per_pixel": 4, "width_tiles": 30, "height_tiles": 20},
    {"name": "pair_32_map_33_4bpp_30x20", "tile_resource_id": 32, "map_resource_id": 33, "bits_per_pixel": 4, "width_tiles": 30, "height_tiles": 20},
    {"name": "pair_34_map_35_4bpp_15x6", "tile_resource_id": 34, "map_resource_id": 35, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_36_map_37_4bpp_15x6", "tile_resource_id": 36, "map_resource_id": 37, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_38_map_39_4bpp_15x6", "tile_resource_id": 38, "map_resource_id": 39, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_40_map_41_4bpp_15x6", "tile_resource_id": 40, "map_resource_id": 41, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_42_map_43_4bpp_15x6", "tile_resource_id": 42, "map_resource_id": 43, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_44_map_45_4bpp_15x6", "tile_resource_id": 44, "map_resource_id": 45, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_46_map_47_4bpp_15x6", "tile_resource_id": 46, "map_resource_id": 47, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_48_map_49_4bpp_15x6", "tile_resource_id": 48, "map_resource_id": 49, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_50_map_51_4bpp_15x6", "tile_resource_id": 50, "map_resource_id": 51, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_52_map_53_4bpp_15x6", "tile_resource_id": 52, "map_resource_id": 53, "bits_per_pixel": 4, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_54_map_55_8bpp_15x6", "tile_resource_id": 54, "map_resource_id": 55, "bits_per_pixel": 8, "width_tiles": 15, "height_tiles": 6},
    {"name": "pair_64_map_65_4bpp_9x5", "tile_resource_id": 64, "map_resource_id": 65, "bits_per_pixel": 4, "width_tiles": 9, "height_tiles": 5},
    {"name": "pair_66_map_67_4bpp_9x5", "tile_resource_id": 66, "map_resource_id": 67, "bits_per_pixel": 4, "width_tiles": 9, "height_tiles": 5},
    {"name": "pair_68_map_69_4bpp_9x5", "tile_resource_id": 68, "map_resource_id": 69, "bits_per_pixel": 4, "width_tiles": 9, "height_tiles": 5},
    {"name": "pair_70_map_71_4bpp_9x5", "tile_resource_id": 70, "map_resource_id": 71, "bits_per_pixel": 4, "width_tiles": 9, "height_tiles": 5},
    {"name": "pair_72_map_73_4bpp_9x5", "tile_resource_id": 72, "map_resource_id": 73, "bits_per_pixel": 4, "width_tiles": 9, "height_tiles": 5},
)
GBA_BATTLE_RESOURCE_TILEMAP_LAYOUTS: dict[int, dict[str, Any]] = {
    0x25: {
        "width_tiles": 10,
        "height_tiles": 6,
        "layout_role": "battle_resource_bg_tilemap_10x6",
        "render_specs": (
            {
                "name": "resource_25_from_resource_21_obj_palette_0x1a0",
                "tile_resource_index": 0x21,
                "bits_per_pixel": 4,
                "tile_base": 0xD0,
                "palette_windows": ((0xA0, GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2], 16),),
                "palette_role": "battle_resource_25_resource_21_obj_palette_0x1a0",
                "evidence": "resource_25 tilemap uses tile indices 0x0D0..0x0EB and palette bank 10; resource_21 is the command-label atlas loaded with OBJ palette window 0x1A0",
            },
        ),
    },
}
GBA_BATTLE_TEMPLATE_RESOURCE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "resource_index": 0x04,
        "role": "naval_selected_template_selector_0",
        "decompressed_size": 0x0780,
        "selector_surface": "0x080474BC naval selector=0",
    },
    {
        "resource_index": 0x05,
        "role": "naval_selected_template_selector_1",
        "decompressed_size": 0x0780,
        "selector_surface": "0x080474BC naval selector=1",
    },
    {
        "resource_index": 0x1C,
        "role": "non_naval_selected_template_selector_0",
        "decompressed_size": 0x0C00,
        "selector_surface": "0x080474BC non-naval selector=0",
    },
    {
        "resource_index": 0x1D,
        "role": "non_naval_selected_template_selector_1",
        "decompressed_size": 0x0C00,
        "selector_surface": "0x080474BC non-naval selector=1",
    },
    {
        "resource_index": 0x1E,
        "role": "non_naval_prelude_template",
        "decompressed_size": 0x0800,
        "selector_surface": "0x080474BC non-naval prelude",
    },
    {
        "resource_index": 0x1F,
        "role": "confirmed_battle_template_resource_1f",
        "decompressed_size": 0x0580,
        "selector_surface": "confirmed 0x0827E138 resource offset; selector use not yet isolated",
    },
)
GBA_BATTLE_TEMPLATE_RESOURCE_ROLE_BY_INDEX = {
    int(spec["resource_index"]): str(spec["role"])
    for spec in GBA_BATTLE_TEMPLATE_RESOURCE_SPECS
}
GBA_NATIVE_DIRECT_MEMCPY_DATA_LAYOUTS: dict[int, dict[str, Any]] = {
    0x081E1718: {
        "format": "ascii_text",
        "role": "sram_footer_signature",
        "encoding": "ascii",
    },
    0x081E2E40: {
        "format": "u8_matrix",
        "role": "battle_direction_priority_atlas",
        "width": 6,
        "height": 7,
        "scale": 16,
    },
    0x0823BC20: {
        "format": "u16le_table",
        "role": "native_direct_memcpy_080914d0_u16_table",
    },
    0x08247B78: {
        "format": "u16le_table",
        "role": "native_direct_memcpy_080b7764_u16_table",
    },
}


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, memoryview):
        return {"__bytes__": value.tobytes().hex()}
    if hasattr(value, "as_dict") and callable(getattr(value, "as_dict")):
        return _json_safe(value.as_dict())
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _stable_json_bytes(payload: Any, *, pretty: bool = False) -> bytes:
    if pretty:
        return json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    return json.dumps(_json_safe(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _tsv_cell(value: Any) -> str:
    if isinstance(value, bytes):
        text = value.hex()
    elif isinstance(value, bytearray):
        text = bytes(value).hex()
    elif isinstance(value, memoryview):
        text = value.tobytes().hex()
    elif isinstance(value, (tuple, list, dict)):
        text = json.dumps(_json_safe(value), ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    return (
        text.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\x1b", "\\x1B")
    )


def _write_tsv_dicts(
    root: Path,
    entries: list[dict[str, Any]],
    relative_path: str,
    rows: Sequence[Mapping[str, Any]],
    columns: Sequence[str],
    *,
    kind: str,
    **metadata: Any,
) -> None:
    cols = tuple(str(column) for column in columns)
    lines = ["\t".join(_tsv_cell(column) for column in cols)]
    for row in rows:
        lines.append("\t".join(_tsv_cell(row.get(column, "")) for column in cols))
    _write_bytes(
        root,
        entries,
        relative_path,
        ("\n".join(lines) + "\n").encode("utf-8"),
        kind=kind,
        record_count=len(tuple(rows)),
        column_count=len(cols),
        encoding="utf-8",
        **metadata,
    )


def _rom_file_offset(addr: int) -> int:
    value = int(addr)
    return value - int(_rom_integrity.GBA_ROM_BASE) if value >= int(_rom_integrity.GBA_ROM_BASE) else value


def _rom_slice(rom: bytes, addr: int, size: int) -> bytes:
    start = _rom_file_offset(int(addr))
    end = start + int(size)
    if start < 0 or end > len(rom):
        raise ValueError(f"ROM slice out of range: 0x{int(addr):X} size=0x{int(size):X}")
    return bytes(rom[start:end])


def _rom_addr_from_offset(offset: int) -> int:
    return int(_rom_integrity.GBA_ROM_BASE) + int(offset)


def _rom_source_metadata(addr_or_offset: int, byte_count: int) -> dict[str, Any]:
    source_offset = _rom_file_offset(int(addr_or_offset))
    source_addr = int(addr_or_offset) if int(addr_or_offset) >= int(_rom_integrity.GBA_ROM_BASE) else _rom_addr_from_offset(source_offset)
    return {
        "source_addr": f"0x{source_addr:08X}",
        "source_offset": f"0x{source_offset:06X}",
        "byte_count": int(byte_count),
    }


def _compressed_source_metadata(
    compressed_addr: int,
    compressed_size: int,
    *,
    compressed_path: str,
    compression: str,
) -> dict[str, Any]:
    compressed_offset = _rom_file_offset(int(compressed_addr))
    return {
        "compressed_source_addr": f"0x{int(compressed_addr):08X}",
        "compressed_source_offset": f"0x{compressed_offset:06X}",
        "compressed_byte_count": int(compressed_size),
        "derived_from_compressed_path": str(compressed_path),
        "compression": str(compression),
    }


def _write_bytes(root: Path, entries: list[dict[str, Any]], relative_path: str, payload: bytes | bytearray | memoryview, *, kind: str, **metadata: Any) -> None:
    rel = Path(relative_path)
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        raise ValueError(f"asset path must be relative: {relative_path}")
    raw = bytes(payload)
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    entries.append({
        "path": rel.as_posix(),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    })


def _write_json(root: Path, entries: list[dict[str, Any]], relative_path: str, payload: Any, *, kind: str, **metadata: Any) -> None:
    _write_bytes(root, entries, relative_path, _stable_json_bytes(payload, pretty=True), kind=kind, **metadata)


def _pgm_bytes(image: Sequence[Sequence[int]], *, max_value: int = 15) -> bytes:
    rows = [tuple(int(px) & int(max_value) for px in row) for row in image]
    height = len(rows)
    width = len(rows[0]) if rows else 0
    body = "\n".join(" ".join(str(px) for px in row) for row in rows)
    return f"P2\n{width} {height}\n{int(max_value)}\n{body}\n".encode("ascii")


def _bgr555_to_rgb(value: int) -> tuple[int, int, int]:
    raw = int(value) & 0x7FFF
    red = (raw & 0x1F) * 255 // 31
    green = ((raw >> 5) & 0x1F) * 255 // 31
    blue = ((raw >> 10) & 0x1F) * 255 // 31
    return red, green, blue


def _read_bgr555_palette(rom: bytes, addr: int, *, color_count: int = 16) -> tuple[int, ...]:
    raw = _rom_slice(rom, int(addr), int(color_count) * 2)
    return tuple(int.from_bytes(raw[i * 2:i * 2 + 2], "little") for i in range(int(color_count)))


def _palette_rgb(palette_bgr555: Sequence[int] | None) -> tuple[tuple[int, int, int], ...] | None:
    if palette_bgr555 is None:
        return None
    return tuple(_bgr555_to_rgb(int(value)) for value in palette_bgr555)


def _palette_json(palette_bgr555: Sequence[int], *, palette_addr: int, role: str) -> dict[str, Any]:
    return {
        "role": str(role),
        "palette_addr": f"0x{int(palette_addr):08X}",
        "color_format": "GBA BGR555",
        "color_count": len(tuple(palette_bgr555)),
        "bgr555_hex": [f"0x{int(value) & 0xFFFF:04X}" for value in palette_bgr555],
        "rgb888": [
            {"r": int(rgb[0]), "g": int(rgb[1]), "b": int(rgb[2])}
            for rgb in (_bgr555_to_rgb(int(value)) for value in palette_bgr555)
        ],
    }


def _palette_swatch_image(palette_bgr555: Sequence[int], *, columns: int = 16, cell_size: int = 16) -> tuple[tuple[int, ...], ...]:
    colors = tuple(int(value) & 0xFFFF for value in palette_bgr555)
    count = max(1, len(colors))
    cols = min(max(1, int(columns)), count)
    rows = (count + cols - 1) // cols
    cell = max(1, int(cell_size))
    image_rows: list[tuple[int, ...]] = []
    for y in range(rows * cell):
        color_row = y // cell
        out: list[int] = []
        for x in range(cols * cell):
            color_col = x // cell
            color_index = color_row * cols + color_col
            out.append(color_index if color_index < count else 0)
        image_rows.append(tuple(out))
    return tuple(image_rows)


def _write_bgr555_palette(
    root: Path,
    entries: list[dict[str, Any]],
    stem: str,
    palette_bgr555: Sequence[int],
    *,
    palette_addr: int,
    role: str,
    kind: str,
    export_common_formats: bool = False,
) -> None:
    colors = tuple(int(value) & 0xFFFF for value in palette_bgr555)
    raw = bytearray()
    for value in colors:
        raw.extend(int(value).to_bytes(2, "little"))
    _write_bytes(
        root,
        entries,
        f"{stem}.bgr555.bin",
        raw,
        kind=f"{kind}_bgr555",
        palette_addr=f"0x{int(palette_addr):08X}",
        color_count=len(colors),
        role=str(role),
    )
    _write_json(
        root,
        entries,
        f"{stem}.json",
        _palette_json(colors, palette_addr=palette_addr, role=role),
        kind=f"{kind}_json",
        palette_addr=f"0x{int(palette_addr):08X}",
        color_count=len(colors),
        role=str(role),
    )
    if export_common_formats:
        count = max(1, len(colors))
        swatch_columns = min(16, count)
        swatch_rows = (count + swatch_columns - 1) // swatch_columns
        swatch = _palette_swatch_image(colors)
        _write_palette_image(
            root,
            entries,
            f"{stem}.swatch",
            swatch,
            kind_base=f"{kind}_swatch",
            export_common_formats=True,
            max_value=max(15, len(colors) - 1),
            palette_bgr555=colors,
            palette_addr=palette_addr,
            palette_role=role,
            transparent_index=None,
            color_count=len(colors),
            color_format="GBA BGR555",
            swatch_columns=swatch_columns,
            swatch_cell_size=16,
            width=swatch_columns * 16,
            height=swatch_rows * 16,
        )


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    if len(kind) != 4:
        raise ValueError("PNG chunk type must be four bytes")
    crc = binascii.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)


def _png_bytes(
    image: Sequence[Sequence[int]],
    *,
    max_value: int = 15,
    palette_rgb: Sequence[Sequence[int]] | None = None,
    transparent_index: int | None = None,
) -> bytes:
    pal = tuple(tuple(max(0, min(255, int(c))) for c in rgb[:3]) for rgb in palette_rgb) if palette_rgb is not None else None
    clamp_max = len(pal) - 1 if pal is not None else int(max_value)
    rows = [tuple(max(0, min(int(clamp_max), int(px))) for px in row) for row in image]
    height = len(rows)
    width = len(rows[0]) if rows else 0
    if width <= 0 or height <= 0:
        raise ValueError("PNG export requires a non-empty image")
    if any(len(row) != width for row in rows):
        raise ValueError("PNG export requires rectangular image rows")
    scanlines = bytearray()
    if pal is None:
        scale_den = max(1, int(max_value))
        for row in rows:
            scanlines.append(0)
            scanlines.extend((int(px) * 255) // scale_den for px in row)
        ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
        chunks = [_png_chunk(b"IHDR", ihdr), _png_chunk(b"IDAT", zlib.compress(bytes(scanlines))), _png_chunk(b"IEND", b"")]
    else:
        if not 1 <= len(pal) <= 256:
            raise ValueError("PNG palette must contain 1..256 colors")
        for row in rows:
            scanlines.append(0)
            scanlines.extend(int(px) for px in row)
        ihdr = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
        plte = bytearray()
        for red, green, blue in pal:
            plte.extend((int(red), int(green), int(blue)))
        chunks = [_png_chunk(b"IHDR", ihdr), _png_chunk(b"PLTE", bytes(plte))]
        if transparent_index is not None:
            ti = int(transparent_index)
            if not 0 <= ti < len(pal):
                raise ValueError("transparent_index is outside the PNG palette")
            alpha = bytearray([255] * (ti + 1))
            alpha[ti] = 0
            chunks.append(_png_chunk(b"tRNS", bytes(alpha)))
        chunks.extend((_png_chunk(b"IDAT", zlib.compress(bytes(scanlines))), _png_chunk(b"IEND", b"")))
    return b"\x89PNG\r\n\x1A\n" + b"".join(chunks)


def _bmp_bytes(
    image: Sequence[Sequence[int]],
    *,
    max_value: int = 15,
    palette_rgb: Sequence[Sequence[int]] | None = None,
) -> bytes:
    pal = tuple(tuple(max(0, min(255, int(c))) for c in rgb[:3]) for rgb in palette_rgb) if palette_rgb is not None else None
    clamp_max = len(pal) - 1 if pal is not None else int(max_value)
    rows = [tuple(max(0, min(int(clamp_max), int(px))) for px in row) for row in image]
    height = len(rows)
    width = len(rows[0]) if rows else 0
    if width <= 0 or height <= 0:
        raise ValueError("BMP export requires a non-empty image")
    if any(len(row) != width for row in rows):
        raise ValueError("BMP export requires rectangular image rows")

    row_stride = (width + 3) & ~3
    image_size = row_stride * height
    palette_size = 256 * 4
    pixel_offset = 14 + 40 + palette_size
    file_size = pixel_offset + image_size

    out = bytearray()
    out.extend(b"BM")
    out.extend(file_size.to_bytes(4, "little"))
    out.extend((0).to_bytes(2, "little"))
    out.extend((0).to_bytes(2, "little"))
    out.extend(pixel_offset.to_bytes(4, "little"))
    out.extend((40).to_bytes(4, "little"))
    out.extend(width.to_bytes(4, "little", signed=True))
    out.extend(height.to_bytes(4, "little", signed=True))
    out.extend((1).to_bytes(2, "little"))
    out.extend((8).to_bytes(2, "little"))
    out.extend((0).to_bytes(4, "little"))
    out.extend(image_size.to_bytes(4, "little"))
    out.extend((2835).to_bytes(4, "little", signed=True))
    out.extend((2835).to_bytes(4, "little", signed=True))
    out.extend((256).to_bytes(4, "little"))
    out.extend((0).to_bytes(4, "little"))
    if pal is None:
        for value in range(256):
            out.extend(bytes((value, value, value, 0)))
    else:
        for index in range(256):
            if index < len(pal):
                red, green, blue = pal[index]
            else:
                red = green = blue = 0
            out.extend(bytes((int(blue), int(green), int(red), 0)))
    scale_den = max(1, int(max_value))
    padding = b"\x00" * (row_stride - width)
    for row in reversed(rows):
        for px in row:
            out.append(int(px) if pal is not None else (int(px) * 255) // scale_den)
        out.extend(padding)
    return bytes(out)


def _rgb_png_bytes(image: Sequence[Sequence[Sequence[int]]]) -> bytes:
    rows = [
        tuple(tuple(max(0, min(255, int(c))) for c in pixel[:3]) for pixel in row)
        for row in image
    ]
    height = len(rows)
    width = len(rows[0]) if rows else 0
    if width <= 0 or height <= 0:
        raise ValueError("RGB PNG export requires a non-empty image")
    if any(len(row) != width for row in rows):
        raise ValueError("RGB PNG export requires rectangular image rows")
    scanlines = bytearray()
    for row in rows:
        scanlines.append(0)
        for red, green, blue in row:
            scanlines.extend((int(red), int(green), int(blue)))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1A\n" + b"".join((
        _png_chunk(b"IHDR", ihdr),
        _png_chunk(b"IDAT", zlib.compress(bytes(scanlines))),
        _png_chunk(b"IEND", b""),
    ))


def _rgb_bmp_bytes(image: Sequence[Sequence[Sequence[int]]]) -> bytes:
    rows = [
        tuple(tuple(max(0, min(255, int(c))) for c in pixel[:3]) for pixel in row)
        for row in image
    ]
    height = len(rows)
    width = len(rows[0]) if rows else 0
    if width <= 0 or height <= 0:
        raise ValueError("RGB BMP export requires a non-empty image")
    if any(len(row) != width for row in rows):
        raise ValueError("RGB BMP export requires rectangular image rows")

    row_stride = (width * 3 + 3) & ~3
    image_size = row_stride * height
    pixel_offset = 14 + 40
    file_size = pixel_offset + image_size
    out = bytearray()
    out.extend(b"BM")
    out.extend(file_size.to_bytes(4, "little"))
    out.extend((0).to_bytes(2, "little"))
    out.extend((0).to_bytes(2, "little"))
    out.extend(pixel_offset.to_bytes(4, "little"))
    out.extend((40).to_bytes(4, "little"))
    out.extend(width.to_bytes(4, "little", signed=True))
    out.extend(height.to_bytes(4, "little", signed=True))
    out.extend((1).to_bytes(2, "little"))
    out.extend((24).to_bytes(2, "little"))
    out.extend((0).to_bytes(4, "little"))
    out.extend(image_size.to_bytes(4, "little"))
    out.extend((2835).to_bytes(4, "little", signed=True))
    out.extend((2835).to_bytes(4, "little", signed=True))
    out.extend((0).to_bytes(4, "little"))
    out.extend((0).to_bytes(4, "little"))
    padding = b"\x00" * (row_stride - width * 3)
    for row in reversed(rows):
        for red, green, blue in row:
            out.extend((int(blue), int(green), int(red)))
        out.extend(padding)
    return bytes(out)


def _indexed_image_to_rgb(
    image: Sequence[Sequence[int]],
    palette_bgr555: Sequence[int],
    *,
    transparent_index: int | None = None,
    background_rgb: Sequence[int] = (0, 0, 0),
) -> tuple[tuple[tuple[int, int, int], ...], ...]:
    palette = _palette_rgb(palette_bgr555) or ()
    bg = tuple(max(0, min(255, int(c))) for c in tuple(background_rgb)[:3])
    if len(bg) != 3:
        raise ValueError("background_rgb must have at least three components")
    rows: list[tuple[tuple[int, int, int], ...]] = []
    for row in image:
        out: list[tuple[int, int, int]] = []
        for value in row:
            idx = int(value)
            if transparent_index is not None and idx == int(transparent_index):
                out.append((int(bg[0]), int(bg[1]), int(bg[2])))
            elif 0 <= idx < len(palette):
                red, green, blue = palette[idx]
                out.append((int(red), int(green), int(blue)))
            else:
                out.append((0, 0, 0))
        rows.append(tuple(out))
    return tuple(rows)


def _rgb_image_contact_sheet(
    images: Sequence[Sequence[Sequence[Sequence[int]]]],
    *,
    columns: int,
) -> tuple[tuple[tuple[int, int, int], ...], ...]:
    image_list = [
        tuple(tuple(tuple(int(c) for c in pixel[:3]) for pixel in row) for row in image)
        for image in images
    ]
    if not image_list:
        raise ValueError("RGB contact sheet requires at least one image")
    width = len(image_list[0][0]) if image_list[0] else 0
    height = len(image_list[0])
    if width <= 0 or height <= 0:
        raise ValueError("RGB contact sheet images must be non-empty")
    if any(len(image) != height or any(len(row) != width for row in image) for image in image_list):
        raise ValueError("RGB contact sheet images must all share dimensions")
    cols = max(1, int(columns))
    rows = (len(image_list) + cols - 1) // cols
    blank = tuple(tuple((0, 0, 0) for _ in range(width)) for _ in range(height))
    padded = list(image_list)
    while len(padded) < rows * cols:
        padded.append(blank)
    out: list[tuple[tuple[int, int, int], ...]] = []
    for sheet_y in range(rows):
        row_images = padded[sheet_y * cols:(sheet_y + 1) * cols]
        for pixel_y in range(height):
            out_row: list[tuple[int, int, int]] = []
            for image in row_images:
                out_row.extend(image[pixel_y])
            out.append(tuple(out_row))
    return tuple(out)


def _rgb_fixed_cell_contact_sheet(
    images: Sequence[Sequence[Sequence[Sequence[int]]]],
    *,
    columns: int,
    cell_width: int,
    cell_height: int,
    background_rgb: Sequence[int] = (0, 0, 0),
) -> tuple[tuple[tuple[int, int, int], ...], ...]:
    image_list = [
        tuple(tuple(tuple(max(0, min(255, int(c))) for c in pixel[:3]) for pixel in row) for row in image)
        for image in images
    ]
    if not image_list:
        raise ValueError("RGB fixed-cell contact sheet requires at least one image")
    cols = max(1, int(columns))
    cell_w = max(1, int(cell_width))
    cell_h = max(1, int(cell_height))
    bg = tuple(max(0, min(255, int(c))) for c in tuple(background_rgb)[:3])
    if len(bg) != 3:
        raise ValueError("background_rgb must have at least three components")
    rows = (len(image_list) + cols - 1) // cols
    canvas: list[list[tuple[int, int, int]]] = [
        [tuple(int(c) for c in bg) for _ in range(cols * cell_w)]
        for _ in range(rows * cell_h)
    ]
    for image_index, image in enumerate(image_list):
        cell_x = image_index % cols
        cell_y = image_index // cols
        image_h = len(image)
        image_w = len(image[0]) if image else 0
        if image_w <= 0 or image_h <= 0:
            raise ValueError("RGB fixed-cell contact sheet images must be non-empty")
        if any(len(row) != image_w for row in image):
            raise ValueError("RGB fixed-cell contact sheet images must be rectangular")
        if image_w > cell_w or image_h > cell_h:
            raise ValueError(f"image {image_index} exceeds fixed cell {cell_w}x{cell_h}: {image_w}x{image_h}")
        x0 = cell_x * cell_w
        y0 = cell_y * cell_h
        for y, source_row in enumerate(image):
            out_row = canvas[y0 + y]
            for x, pixel in enumerate(source_row):
                out_row[x0 + x] = tuple(int(c) for c in pixel[:3])
    return tuple(tuple(row) for row in canvas)


def _scale_rgb_image(
    image: Sequence[Sequence[Sequence[int]]],
    *,
    scale: int,
) -> tuple[tuple[tuple[int, int, int], ...], ...]:
    source = [
        tuple(tuple(max(0, min(255, int(c))) for c in pixel[:3]) for pixel in row)
        for row in image
    ]
    if not source:
        raise ValueError("cannot scale an empty RGB image")
    width = len(source[0])
    if width <= 0 or any(len(row) != width for row in source):
        raise ValueError("scaled RGB image source must be rectangular")
    factor = max(1, int(scale))
    rows: list[tuple[tuple[int, int, int], ...]] = []
    for row in source:
        scaled_row: list[tuple[int, int, int]] = []
        for pixel in row:
            scaled_row.extend([tuple(int(c) for c in pixel[:3])] * factor)
        for _ in range(factor):
            rows.append(tuple(scaled_row))
    return tuple(rows)


def _write_palette_image(
    root: Path,
    entries: list[dict[str, Any]],
    stem: str,
    image: Sequence[Sequence[int]],
    *,
    kind_base: str,
    export_common_formats: bool,
    max_value: int = 15,
    palette_bgr555: Sequence[int] | None = None,
    palette_addr: int | None = None,
    palette_role: str = "",
    transparent_index: int | None = None,
    write_pgm: bool = True,
    **metadata: Any,
) -> None:
    pal_rgb = _palette_rgb(palette_bgr555)
    palette_metadata = dict(metadata)
    if palette_bgr555 is not None:
        palette_values = tuple(int(value) & 0xFFFF for value in palette_bgr555)
        palette_bgr555_bytes = b"".join(int(value).to_bytes(2, "little") for value in palette_values)
        palette_rgb888_bytes = bytes(
            component
            for value in palette_values
            for component in _bgr555_to_rgb(value)
        )
        palette_metadata.update({
            "palette_color_format": "GBA BGR555",
            "palette_color_count": len(palette_values),
            "palette_addr": f"0x{int(palette_addr):08X}" if palette_addr is not None else "",
            "palette_role": str(palette_role),
            "transparent_index": int(transparent_index) if transparent_index is not None else -1,
            "palette_bgr555_sha256": sha256(palette_bgr555_bytes).hexdigest(),
            "palette_rgb888_sha256": sha256(palette_rgb888_bytes).hexdigest(),
        })
    else:
        palette_metadata.update({
            "palette_color_format": "indexed grayscale visualization",
            "palette_role": str(palette_role) if palette_role else "no fixed BGR555 palette at this extraction point; pixel indices are rendered as grayscale",
            "transparent_index": int(transparent_index) if transparent_index is not None else -1,
        })
    if write_pgm:
        _write_bytes(root, entries, f"{stem}.pgm", _pgm_bytes(image, max_value=max_value), kind=f"{kind_base}_pgm", **palette_metadata)
    if export_common_formats:
        _write_bytes(root, entries, f"{stem}.bmp", _bmp_bytes(image, max_value=max_value, palette_rgb=pal_rgb), kind=f"{kind_base}_bmp", **palette_metadata)
        _write_bytes(root, entries, f"{stem}.png", _png_bytes(image, max_value=max_value, palette_rgb=pal_rgb, transparent_index=transparent_index), kind=f"{kind_base}_png", **palette_metadata)


def _tile_sheet_image_from_4bpp(payload: bytes | bytearray | memoryview, *, columns: int = 16) -> tuple[tuple[int, ...], ...]:
    raw = bytes(payload)
    if len(raw) % int(_battle_rom.GBA_4BPP_TILE_BYTES):
        raise ValueError(f"4bpp tile-sheet payload must be a multiple of 0x20, got 0x{len(raw):X}")
    tile_count = len(raw) // int(_battle_rom.GBA_4BPP_TILE_BYTES)
    if tile_count <= 0:
        raise ValueError("4bpp tile-sheet payload is empty")
    cols = max(1, int(columns))
    rows = (tile_count + cols - 1) // cols
    tiles = list(_battle_rom.decode_gba_4bpp_tiles(raw))
    blank_tile = tuple(tuple(0 for _ in range(int(_battle_rom.GBA_4BPP_TILE_WIDTH))) for _ in range(int(_battle_rom.GBA_4BPP_TILE_HEIGHT)))
    while len(tiles) < rows * cols:
        tiles.append(blank_tile)
    return _battle_rom.stitch_gba_4bpp_tile_grid(tuple(tiles), tile_width=cols, tile_height=rows)


def _tile_sheet_image_from_4bpp_2x4_metatile_strip(payload: bytes | bytearray | memoryview) -> tuple[tuple[int, ...], ...]:
    raw = bytes(payload)
    if len(raw) % int(_battle_rom.GBA_4BPP_TILE_BYTES):
        raise ValueError(f"4bpp metatile strip payload must be a multiple of 0x20, got 0x{len(raw):X}")
    tiles = list(_battle_rom.decode_gba_4bpp_tiles(raw))
    tile_count = len(tiles)
    metatile_width_tiles = 2
    metatile_height_tiles = 4
    metatile_columns = 16
    metatile_rows = 1
    expected_tile_count = metatile_columns * metatile_rows * metatile_width_tiles * metatile_height_tiles
    if tile_count != expected_tile_count:
        raise ValueError(
            "native 2x4 metatile strip must contain "
            f"{expected_tile_count} tiles, got {tile_count}"
        )

    rows: list[tuple[int, ...]] = []
    tiles_per_metatile = metatile_width_tiles * metatile_height_tiles
    for metatile_y in range(metatile_rows):
        for local_tile_y in range(metatile_height_tiles):
            for pixel_y in range(int(_battle_rom.GBA_4BPP_TILE_HEIGHT)):
                out_row: list[int] = []
                for metatile_x in range(metatile_columns):
                    metatile_index = metatile_y * metatile_columns + metatile_x
                    metatile_base = metatile_index * tiles_per_metatile
                    for local_tile_x in range(metatile_width_tiles):
                        tile_index = metatile_base + local_tile_y * metatile_width_tiles + local_tile_x
                        out_row.extend(int(v) for v in tiles[tile_index][pixel_y])
                rows.append(tuple(out_row))
    return tuple(rows)


def _decode_gba_8bpp_tiles(payload: bytes | bytearray | memoryview, *, tile_count: int | None = None) -> tuple[tuple[tuple[int, ...], ...], ...]:
    raw = bytes(payload)
    if len(raw) % GBA_8BPP_TILE_BYTES:
        raise ValueError(f"8bpp tile payload must be a multiple of 0x40, got 0x{len(raw):X}")
    available = len(raw) // GBA_8BPP_TILE_BYTES
    count = available if tile_count is None else int(tile_count)
    if count < 0 or count > available:
        raise ValueError(f"8bpp tile_count out of range: {count} > {available}")
    tiles: list[tuple[tuple[int, ...], ...]] = []
    for tile_index in range(count):
        start = tile_index * GBA_8BPP_TILE_BYTES
        tile = []
        for y in range(8):
            row_start = start + y * 8
            tile.append(tuple(int(v) & 0xFF for v in raw[row_start:row_start + 8]))
        tiles.append(tuple(tile))
    return tuple(tiles)


def _stitch_indexed_tile_grid(
    tiles: Sequence[Sequence[Sequence[int]]],
    *,
    tile_width: int,
    tile_height: int,
) -> tuple[tuple[int, ...], ...]:
    width = int(tile_width)
    height = int(tile_height)
    rows: list[tuple[int, ...]] = []
    for tile_y in range(height):
        for pixel_y in range(8):
            out_row: list[int] = []
            for tile_x in range(width):
                tile = tiles[tile_y * width + tile_x]
                out_row.extend(int(v) for v in tile[pixel_y])
            rows.append(tuple(out_row))
    return tuple(rows)


def _image_contact_sheet(images: Sequence[Sequence[Sequence[int]]], *, columns: int) -> tuple[tuple[int, ...], ...]:
    image_list = [
        tuple(tuple(int(px) for px in row) for row in image)
        for image in images
    ]
    if not image_list:
        raise ValueError("contact sheet requires at least one image")
    width = len(image_list[0][0]) if image_list[0] else 0
    height = len(image_list[0])
    if width <= 0 or height <= 0:
        raise ValueError("contact sheet images must be non-empty")
    if any(len(image) != height or any(len(row) != width for row in image) for image in image_list):
        raise ValueError("contact sheet images must all share dimensions")
    cols = max(1, int(columns))
    rows = (len(image_list) + cols - 1) // cols
    blank = tuple(tuple(0 for _ in range(width)) for _ in range(height))
    padded = list(image_list)
    while len(padded) < rows * cols:
        padded.append(blank)
    out: list[tuple[int, ...]] = []
    for sheet_y in range(rows):
        row_images = padded[sheet_y * cols:(sheet_y + 1) * cols]
        for pixel_y in range(height):
            out_row: list[int] = []
            for image in row_images:
                out_row.extend(image[pixel_y])
            out.append(tuple(out_row))
    return tuple(out)


def _fixed_cell_image_contact_sheet(
    images: Sequence[Sequence[Sequence[int]]],
    *,
    columns: int,
    cell_width: int,
    cell_height: int,
    background_value: int = 0,
) -> tuple[tuple[int, ...], ...]:
    image_list = [
        tuple(tuple(int(px) for px in row) for row in image)
        for image in images
    ]
    if not image_list:
        raise ValueError("fixed-cell contact sheet requires at least one image")
    cols = max(1, int(columns))
    cell_w = max(1, int(cell_width))
    cell_h = max(1, int(cell_height))
    bg = int(background_value)
    rows = (len(image_list) + cols - 1) // cols
    canvas: list[list[int]] = [
        [bg for _ in range(cols * cell_w)]
        for _ in range(rows * cell_h)
    ]
    for image_index, image in enumerate(image_list):
        image_h = len(image)
        image_w = len(image[0]) if image else 0
        if image_w <= 0 or image_h <= 0:
            raise ValueError("fixed-cell contact sheet images must be non-empty")
        if any(len(row) != image_w for row in image):
            raise ValueError("fixed-cell contact sheet images must be rectangular")
        if image_w > cell_w or image_h > cell_h:
            raise ValueError(f"image {image_index} exceeds fixed cell {cell_w}x{cell_h}: {image_w}x{image_h}")
        cell_x = image_index % cols
        cell_y = image_index // cols
        x0 = cell_x * cell_w
        y0 = cell_y * cell_h
        for y, source_row in enumerate(image):
            target_row = canvas[y0 + y]
            for x, value in enumerate(source_row):
                target_row[x0 + x] = int(value)
    return tuple(tuple(row) for row in canvas)


def _tile_sheet_image_from_8bpp(payload: bytes | bytearray | memoryview, *, columns: int = 16) -> tuple[tuple[int, ...], ...]:
    raw = bytes(payload)
    if len(raw) % GBA_8BPP_TILE_BYTES:
        raise ValueError(f"8bpp tile-sheet payload must be a multiple of 0x40, got 0x{len(raw):X}")
    tile_count = len(raw) // GBA_8BPP_TILE_BYTES
    if tile_count <= 0:
        raise ValueError("8bpp tile-sheet payload is empty")
    cols = max(1, int(columns))
    rows = (tile_count + cols - 1) // cols
    tiles = list(_decode_gba_8bpp_tiles(raw))
    blank_tile = tuple(tuple(0 for _ in range(8)) for _ in range(8))
    while len(tiles) < rows * cols:
        tiles.append(blank_tile)
    return _stitch_indexed_tile_grid(tuple(tiles), tile_width=cols, tile_height=rows)


def _combined_bgr555_palette(rom: bytes, windows: Sequence[Sequence[int]]) -> tuple[int, ...]:
    palette = [0] * 256
    for window in windows:
        if len(window) != 3:
            raise ValueError(f"palette window must be (dst_index, addr, count), got {window!r}")
        dst_index, palette_addr, color_count = (int(window[0]), int(window[1]), int(window[2]))
        colors = _read_bgr555_palette(rom, palette_addr, color_count=color_count)
        if dst_index < 0 or dst_index + color_count > len(palette):
            raise ValueError(f"palette window out of 256-color range: dst={dst_index} count={color_count}")
        palette[dst_index:dst_index + color_count] = colors
    return tuple(palette)


def _known_bgr555_palette_ranges(rom: bytes | None = None) -> tuple[tuple[int, int], ...]:
    ranges: list[tuple[int, int]] = [
        (GBA_BATTLE_SETUP_BG_PALETTE_ADDR, GBA_BATTLE_SETUP_BG_PALETTE_ADDR + 0x20),
        (GBA_BATTLE_VISUAL_DECODE_PALETTE_ADDR, GBA_BATTLE_VISUAL_DECODE_PALETTE_ADDR + 0x20),
        (
            GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR,
            GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR + GBA_REFERENCED_BATTLE_4BPP_PALETTE_COLOR_COUNT * 2,
        ),
    ]
    ranges.extend((addr, addr + 0x20) for addr in GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS)
    ranges.extend(
        (
            GBA_CITY_INFO_PALETTE_TABLE_ADDR + palette_id * 0x20,
            GBA_CITY_INFO_PALETTE_TABLE_ADDR + (palette_id + 1) * 0x20,
        )
        for palette_id in range(GBA_CITY_INFO_PALETTE_COUNT)
    )
    if rom is not None:
        for load in _scan_native_direct_loads(rom):
            if str(load.get("kind", "")) != "palette":
                continue
            palette_addr = int(load["source_addr"])
            color_count = int(load["unit_count"])
            ranges.append((palette_addr, palette_addr + color_count * 2))
    for spec in GBA_NATIVE_POINTER_TABLE_SPECS:
        for palette_set in tuple(spec.get("palette_sets", ())):
            for window in tuple(palette_set.get("windows", ())):
                _dst_index, palette_addr, color_count = (int(v) for v in window)
                ranges.append((palette_addr, palette_addr + color_count * 2))
    return tuple(sorted(ranges))


def _addr_in_ranges(addr: int, ranges: Sequence[Sequence[int]]) -> bool:
    value = int(addr)
    return any(int(start) <= value < int(stop) for start, stop in ranges)


def _range_overlaps_ranges(start: int, stop: int, ranges: Sequence[Sequence[int]]) -> bool:
    lo = int(start)
    hi = int(stop)
    return any(lo < int(range_stop) and hi > int(range_start) for range_start, range_stop in ranges)


def _render_tilemap_image(
    tile_payload: bytes | bytearray | memoryview,
    tilemap_payload: bytes | bytearray | memoryview,
    *,
    bits_per_pixel: int,
    width_tiles: int = GBA_NATIVE_SCREEN_TILE_COLUMNS,
    height_tiles: int = GBA_NATIVE_SCREEN_TILE_ROWS,
    tile_base: int | None = None,
) -> tuple[tuple[int, ...], ...]:
    map_raw = bytes(tilemap_payload)
    need = int(width_tiles) * int(height_tiles) * 2
    if len(map_raw) < need:
        raise ValueError(f"tilemap payload needs at least 0x{need:X} bytes, got 0x{len(map_raw):X}")
    entries = [
        int.from_bytes(map_raw[i:i + 2], "little")
        for i in range(0, need, 2)
    ]
    if int(bits_per_pixel) == 4:
        tiles = tuple(_battle_rom.decode_gba_4bpp_tiles(tile_payload))
        color_base = "screen_entry"
    elif int(bits_per_pixel) == 8:
        tiles = _decode_gba_8bpp_tiles(tile_payload)
        color_base = "absolute"
    else:
        raise ValueError(f"unsupported tilemap bits_per_pixel: {bits_per_pixel}")
    if not tiles:
        raise ValueError("tilemap render requires at least one tile")

    tile_indices = [entry & 0x03FF for entry in entries]
    max_index = max(tile_indices) if tile_indices else 0
    min_index = min(tile_indices) if tile_indices else 0
    base_tile = (0 if max_index < len(tiles) else min_index) if tile_base is None else int(tile_base)
    blank_tile = tuple(tuple(0 for _ in range(8)) for _ in range(8))

    rows: list[tuple[int, ...]] = []
    for map_y in range(int(height_tiles)):
        pixel_rows: list[list[int]] = [[] for _ in range(8)]
        for map_x in range(int(width_tiles)):
            entry = entries[map_y * int(width_tiles) + map_x]
            raw_tile_index = entry & 0x03FF
            tile_index = raw_tile_index - base_tile
            tile = tiles[tile_index] if 0 <= tile_index < len(tiles) else blank_tile
            if entry & 0x0400:
                tile = tuple(tuple(reversed(row)) for row in tile)
            if entry & 0x0800:
                tile = tuple(reversed(tile))
            palette_bank = (entry >> 12) & 0x0F
            for pixel_y, tile_row in enumerate(tile):
                if color_base == "screen_entry":
                    pixel_rows[pixel_y].extend((palette_bank << 4) | (int(value) & 0x0F) for value in tile_row)
                else:
                    pixel_rows[pixel_y].extend(int(value) & 0xFF for value in tile_row)
        rows.extend(tuple(row) for row in pixel_rows)
    return tuple(rows)


def _tilemap_copy_entries(tilemap_payload: bytes | bytearray | memoryview, *, width_tiles: int, height_tiles: int) -> tuple[int, ...]:
    raw = bytes(tilemap_payload)
    need = int(width_tiles) * int(height_tiles) * 2
    if len(raw) < need:
        raise ValueError(f"tilemap payload needs at least 0x{need:X} bytes, got 0x{len(raw):X}")
    return tuple(int.from_bytes(raw[i:i + 2], "little") for i in range(0, need, 2))


def _tilemap_copy_index_image(entries: Sequence[int], *, width_tiles: int, height_tiles: int) -> tuple[tuple[int, ...], ...]:
    width = int(width_tiles)
    height = int(height_tiles)
    if len(entries) < width * height:
        raise ValueError(f"not enough tilemap entries for {width}x{height}")
    rows: list[tuple[int, ...]] = []
    for y in range(height):
        tile_row = tuple((int(value) & 0x03FF) for value in entries[y * width:(y + 1) * width])
        for _pixel_y in range(8):
            out: list[int] = []
            for value in tile_row:
                out.extend([int(value)] * 8)
            rows.append(tuple(out))
    return tuple(rows)


def _tilemap_copy_palette_bank_image(entries: Sequence[int], *, width_tiles: int, height_tiles: int) -> tuple[tuple[int, ...], ...]:
    width = int(width_tiles)
    height = int(height_tiles)
    if len(entries) < width * height:
        raise ValueError(f"not enough tilemap entries for {width}x{height}")
    rows: list[tuple[int, ...]] = []
    for y in range(height):
        tile_row = tuple(((int(value) >> 12) & 0x0F) for value in entries[y * width:(y + 1) * width])
        for _pixel_y in range(8):
            out: list[int] = []
            for value in tile_row:
                out.extend([int(value)] * 8)
            rows.append(tuple(out))
    return tuple(rows)


def _tilemap_copy_summary(entries: Sequence[int]) -> dict[str, Any]:
    values = tuple(int(value) & 0xFFFF for value in entries)
    tile_indices = tuple(value & 0x03FF for value in values)
    palette_banks = tuple((value >> 12) & 0x0F for value in values)
    return {
        "entry_count": len(values),
        "tile_index_min": min(tile_indices) if tile_indices else 0,
        "tile_index_max": max(tile_indices) if tile_indices else 0,
        "tile_index_unique_count": len(set(tile_indices)),
        "palette_banks": sorted(set(palette_banks)),
        "hflip_count": sum(1 for value in values if value & 0x0400),
        "vflip_count": sum(1 for value in values if value & 0x0800),
    }


def _scan_native_tilemap_copies(rom: bytes) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    grouped: dict[tuple[int, int, int], dict[str, Any]] = {}
    for off in range(0, len(rom) - 4, 2):
        addr = base + off
        hi = _thumb_u16(rom, addr)
        lo = _thumb_u16(rom, addr + 2)
        if (hi & 0xF800) != 0xF000 or (lo & 0xF800) != 0xF800:
            continue
        if _thumb_bl_target(rom, addr) != GBA_NATIVE_TILEMAP_COPY_TARGET:
            continue
        regs, stack_words = _eval_thumb_arg_window(rom, start_addr=max(base, addr - 0xA0), end_addr=addr)
        source_addr = stack_words.get(8)
        width_tiles = stack_words.get(0)
        height_tiles = stack_words.get(4)
        if source_addr is None or width_tiles is None or height_tiles is None:
            continue
        source = int(source_addr)
        width = int(width_tiles)
        height = int(height_tiles)
        byte_count = width * height * 2
        if not (base <= source <= base + len(rom) - byte_count) or width <= 0 or height <= 0:
            continue
        key = (source, width, height)
        item = grouped.setdefault(
            key,
            {
                "source_addr": source,
                "width_tiles": width,
                "height_tiles": height,
                "byte_count": byte_count,
                "calls": [],
            },
        )
        item["calls"].append({
            "call_addr": addr,
            "bg_id": int(regs[0]) if regs[0] is not None else -1,
            "screen_x_tiles": int(regs[1]) if regs[1] is not None else -1,
            "screen_y_tiles": int(regs[2]) if regs[2] is not None else -1,
            "arg3": int(regs[3]) if regs[3] is not None else -1,
        })
    return sorted(grouped.values(), key=lambda item: (int(item["source_addr"]), int(item["width_tiles"]), int(item["height_tiles"])))


def _native_tile_sheet_columns(
    tile_count: int,
    *,
    bits_per_pixel: int,
    table_name: str = "",
    resource_id: int | None = None,
    source_addr: int | None = None,
) -> int:
    count = int(tile_count)
    if int(bits_per_pixel) == 4:
        table_key = (str(table_name), int(resource_id)) if resource_id is not None else ("", -1)
        source_key = (int(source_addr), count) if source_addr is not None else (-1, -1)
        if (
            table_key in GBA_NATIVE_2X4_METATILE_STRIP_TABLE_RESOURCES
            or source_key in GBA_NATIVE_2X4_METATILE_STRIP_DIRECT_LOADS
        ):
            return 32
    if count == 600:
        return 30
    if count == 400:
        return 20
    if count == 300 and int(bits_per_pixel) == 8:
        return 30
    if count == 256:
        return 16
    if count == 128:
        return 16
    if count == 25:
        return 5
    return 16


def _native_tile_sheet_layout_role(
    default_role: str,
    *,
    tile_count: int,
    bits_per_pixel: int,
    table_name: str = "",
    resource_id: int | None = None,
    source_addr: int | None = None,
) -> str:
    if int(bits_per_pixel) != 4:
        return str(default_role)
    table_key = (str(table_name), int(resource_id)) if resource_id is not None else ("", -1)
    source_key = (int(source_addr), int(tile_count)) if source_addr is not None else (-1, -1)
    if (
        table_key in GBA_NATIVE_2X4_METATILE_STRIP_TABLE_RESOURCES
        or source_key in GBA_NATIVE_2X4_METATILE_STRIP_DIRECT_LOADS
    ):
        return "native_16x1_2x4_metatile_strip"
    return str(default_role)


def _native_tile_sheet_image(
    payload: bytes | bytearray | memoryview,
    *,
    bits_per_pixel: int,
    columns: int,
    layout_role: str,
) -> tuple[tuple[int, ...], ...]:
    if int(bits_per_pixel) == 4 and str(layout_role) == "native_16x1_2x4_metatile_strip":
        return _tile_sheet_image_from_4bpp_2x4_metatile_strip(payload)
    if int(bits_per_pixel) == 8:
        return _tile_sheet_image_from_8bpp(payload, columns=columns)
    return _tile_sheet_image_from_4bpp(payload, columns=columns)


def _native_tile_sheet_layout_metadata(layout_role: str) -> dict[str, Any]:
    if str(layout_role) != "native_16x1_2x4_metatile_strip":
        return {}
    return {
        "metatile_columns": 16,
        "metatile_rows": 1,
        "metatile_width_tiles": 2,
        "metatile_height_tiles": 4,
        "tile_stream_order": "2x4 metatile-major row-major",
        "display_layout_role": "game_internal_16x1_metatile_strip",
    }


def _native_pointer_table_size_for_addr(rom: bytes, source_addr: int) -> tuple[int, str, int]:
    target = int(source_addr)
    for spec in GBA_NATIVE_POINTER_TABLE_SPECS:
        table_addr = int(spec["table_addr"])
        pointer_count = int(spec["pointer_count"])
        table_raw = _rom_slice(rom, table_addr, pointer_count * 4)
        pointers = [_read_u32(table_raw, i * 4) for i in range(pointer_count)]
        sizes = _native_pointer_entry_sizes(pointers, table_addr=table_addr)
        if target in sizes:
            return int(sizes[target]), str(spec["name"]), table_addr
    return 0, "", 0


def _native_partial_tilemap_specs(table_name: str) -> tuple[dict[str, Any], ...]:
    if str(table_name) == "native_tile_table_0826524c":
        return (
            {
                "name": "resource_02_map_03",
                "tile_resource_id": 2,
                "map_resource_id": 3,
                "tile_base": 0x4E,
                "palette_bank": 7,
                "screen_x_tiles": 0,
                "screen_y_tiles": 0,
                "width_tiles": 30,
                "height_tiles": 6,
                "source_call_addr": 0x08041B6A,
                "tilemap_call_addr": 0x08041B88,
            },
            {
                "name": "resource_00_map_01",
                "tile_resource_id": 0,
                "map_resource_id": 1,
                "tile_base": 0x4E,
                "palette_bank": 7,
                "screen_x_tiles": 0,
                "screen_y_tiles": 5,
                "width_tiles": 20,
                "height_tiles": 6,
                "source_call_addr": 0x08042100,
                "tilemap_call_addr": 0x0804211E,
            },
        )
    return ()


def _native_explicit_tilemap_specs(table_name: str) -> tuple[dict[str, Any], ...]:
    if str(table_name) == "native_bg_table_0823bb00":
        return GBA_NATIVE_0823BB00_EXPLICIT_TILEMAP_SPECS
    if str(table_name) == "native_bg_table_08285430":
        return GBA_NATIVE_08285430_EXPLICIT_TILEMAP_SPECS
    return ()


def _palette_windows_rebased_to_4bpp_bank(windows: Sequence[Sequence[int]], palette_bank: int) -> tuple[tuple[int, int, int], ...]:
    bank_base = (int(palette_bank) & 0x0F) << 4
    rebased: list[tuple[int, int, int]] = []
    for window in windows:
        if len(window) != 3:
            raise ValueError(f"palette window must be (dst_index, addr, count), got {window!r}")
        dst_index, palette_addr, color_count = (int(window[0]), int(window[1]), int(window[2]))
        rebased.append((bank_base + (dst_index & 0x0F), palette_addr, color_count))
    return tuple(rebased)


def _native_direct_exact_palette_variants(rom: bytes, source_addr: int) -> tuple[dict[str, Any], ...]:
    source = int(source_addr)
    variants: list[dict[str, Any]] = []

    for spec_id, spec in enumerate(GBA_NATIVE_DIRECT_ADJACENT_TILE_PALETTE_SPECS):
        if source != int(spec["tile_addr"]):
            continue
        palette_base = int(spec["palette_addr"])
        palette_color_count = int(spec["palette_color_count"])
        for window_start, window_count, variant_name in tuple(spec["windows"]):
            start = int(window_start)
            count = int(window_count)
            if start < 0 or count < 16 or start + count > palette_color_count:
                raise ValueError(f"invalid native direct adjacent palette window {spec!r}")
            palette_addr = palette_base + start * 2
            variants.append({
                "name": str(variant_name),
                "palette": _read_bgr555_palette(rom, palette_addr, color_count=count),
                "palette_addr": palette_addr,
                "palette_role": f"native_direct_adjacent_palette_{palette_base:08x}_tile_{source:08x}",
                "exact_palette_source": "native_direct_adjacent_palette",
                "matched_resource_id": spec_id,
            })

    numeric_glyph_table_stop = (
        GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR
        + GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT * GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE
    )
    if (
        GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR <= source < numeric_glyph_table_stop
        and (source - GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR) % GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE == 0
    ):
        glyph_id = (source - GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR) // GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE
        numeric_palette = _read_bgr555_palette(
            rom,
            GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR,
            color_count=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_COLOR_COUNT,
        )
        for window_id, window_start in enumerate((0, 16)):
            variants.append({
                "name": f"battle_numeric_glyph_palette_window_{window_id:02d}",
                "palette": numeric_palette[window_start:window_start + 16],
                "palette_addr": GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR + window_start * 2,
                "palette_role": f"battle_numeric_glyph_direct_load_palette_window_{window_id:02d}",
                "exact_palette_source": "battle_numeric_glyph_table",
                "matched_resource_id": glyph_id,
            })

    city_table = _rom_slice(rom, GBA_CITY_INFO_ASSET_TABLE_ADDR, GBA_CITY_INFO_ASSET_POINTER_COUNT * 4)
    city_pointers = [_read_u32(city_table, i * 4) for i in range(GBA_CITY_INFO_ASSET_POINTER_COUNT)]
    if source in city_pointers:
        city_resource_id = city_pointers.index(source)
        for palette_id in range(GBA_CITY_INFO_PALETTE_COUNT):
            palette_addr = GBA_CITY_INFO_PALETTE_TABLE_ADDR + palette_id * 0x20
            variants.append({
                "name": f"city_info_palette_{palette_id:02d}",
                "palette": _read_bgr555_palette(rom, palette_addr),
                "palette_addr": palette_addr,
                "palette_role": f"city_info_native_palette_{palette_id}",
                "exact_palette_source": "city_info_pointer_table",
                "matched_resource_id": city_resource_id,
            })

    for spec in GBA_NATIVE_POINTER_TABLE_SPECS:
        if not bool(spec.get("render_tile_sheet_palette_variants", False)):
            continue
        table_addr = int(spec["table_addr"])
        pointer_count = int(spec["pointer_count"])
        table_raw = _rom_slice(rom, table_addr, pointer_count * 4)
        pointers = [_read_u32(table_raw, i * 4) for i in range(pointer_count)]
        if source not in pointers:
            continue
        resource_id = pointers.index(source)
        table_name = str(spec["name"])
        for palette_set in tuple(spec.get("palette_sets", ())):
            palette_name = str(palette_set["name"])
            windows = tuple(tuple(int(v) for v in window) for window in tuple(palette_set["windows"]))
            if not windows:
                continue
            dst_index, palette_addr, color_count = windows[0]
            if int(dst_index) != 0:
                continue
            variants.append({
                "name": f"{table_name}_{palette_name}",
                "palette": _read_bgr555_palette(rom, int(palette_addr), color_count=max(16, int(color_count))),
                "palette_addr": int(palette_addr),
                "palette_role": f"{table_name}_{palette_name}_tile_sheet_palette",
                "exact_palette_source": table_name,
                "matched_resource_id": resource_id,
            })

    for render_id, spec in enumerate(GBA_NATIVE_TILEMAP_COPY_RENDER_SPECS):
        if source != int(spec["tile_addr"]):
            continue
        for palette_id, window in enumerate(tuple(spec.get("palette_windows", ()))):
            if len(window) != 3:
                raise ValueError(f"tilemap-copy palette window must be (dst_index, addr, count), got {window!r}")
            _dst_index, palette_addr, color_count = (int(v) for v in window)
            if color_count < 16:
                continue
            render_name = str(spec["name"])
            variants.append({
                "name": f"tilemap_copy_render_{render_name}_palette_{palette_id:02d}",
                "palette": _read_bgr555_palette(rom, int(palette_addr), color_count=int(color_count)),
                "palette_addr": int(palette_addr),
                "palette_role": f"native_tilemap_copy_render_{render_name}_tile_sheet_palette_{palette_id:02d}",
                "exact_palette_source": f"native_tilemap_copy_render:{render_name}",
                "matched_resource_id": render_id,
            })

    return tuple(variants)


def _flat_grid(values: bytes | bytearray | memoryview | Sequence[int], *, width: int, height: int) -> tuple[tuple[int, ...], ...]:
    raw = [int(v) & 0xFF for v in values]
    need = int(width) * int(height)
    if len(raw) < need:
        raise ValueError(f"flat grid needs {need} cells, got {len(raw)}")
    return tuple(tuple(raw[y * int(width):(y + 1) * int(width)]) for y in range(int(height)))


def _scaled_grid_image(
    values: bytes | bytearray | memoryview | Sequence[int],
    *,
    width: int,
    height: int,
    cell_size: int = 8,
) -> tuple[tuple[int, ...], ...]:
    grid = _flat_grid(values, width=width, height=height)
    scale = max(1, int(cell_size))
    rows: list[tuple[int, ...]] = []
    for row in grid:
        scaled_row: list[int] = []
        for value in row:
            scaled_row.extend([int(value)] * scale)
        for _ in range(scale):
            rows.append(tuple(scaled_row))
    return tuple(rows)


def _scale_index_image(image: Sequence[Sequence[int]], *, scale: int) -> tuple[tuple[int, ...], ...]:
    source = tuple(tuple(int(px) for px in row) for row in image)
    if not source:
        raise ValueError("cannot scale an empty image")
    width = len(source[0])
    if width <= 0 or any(len(row) != width for row in source):
        raise ValueError("scaled image source must be rectangular")
    factor = max(1, int(scale))
    rows: list[tuple[int, ...]] = []
    for row in source:
        scaled_row: list[int] = []
        for value in row:
            scaled_row.extend([int(value)] * factor)
        for _ in range(factor):
            rows.append(tuple(scaled_row))
    return tuple(rows)


def _image_needs_readable_scale(width: int, height: int) -> bool:
    return int(width) <= 96 or int(height) <= 96


def _write_readable_x4_image(
    root: Path,
    entries: list[dict[str, Any]],
    stem: str,
    image: Sequence[Sequence[int]],
    *,
    kind_base: str,
    export_common_formats: bool,
    max_value: int = 15,
    palette_bgr555: Sequence[int] | None = None,
    palette_addr: int | None = None,
    palette_role: str = "",
    transparent_index: int | None = None,
    write_pgm: bool = True,
    **metadata: Any,
) -> dict[str, Any]:
    source = tuple(tuple(int(px) for px in row) for row in image)
    width = len(source[0]) if source else 0
    height = len(source)
    if not _image_needs_readable_scale(width, height):
        return {}
    if len({int(px) for row in source for px in row}) <= 1:
        return {}
    if palette_bgr555 is not None:
        rendered = _indexed_image_to_rgb(source, palette_bgr555, transparent_index=transparent_index)
        if len({rgb for row in rendered for rgb in row}) <= 1:
            return {}
    scale = 4
    scaled_image = _scale_index_image(source, scale=scale)
    scaled_stem = f"{stem}_x{scale}"
    _write_palette_image(
        root,
        entries,
        scaled_stem,
        scaled_image,
        kind_base=f"{kind_base}_x{scale}",
        export_common_formats=export_common_formats,
        max_value=max_value,
        palette_bgr555=palette_bgr555,
        palette_addr=palette_addr,
        palette_role=palette_role,
        transparent_index=transparent_index,
        write_pgm=write_pgm,
        width=width * scale,
        height=height * scale,
        scale=scale,
        layout_role=f"{metadata.get('layout_role', kind_base)}_readable_x{scale}",
        **{key: value for key, value in metadata.items() if key not in ("width", "height", "scale", "layout_role")},
    )
    paths: dict[str, Any] = {
        "scale": scale,
        "bmp_path": f"{scaled_stem}.bmp" if export_common_formats else "",
        "png_path": f"{scaled_stem}.png" if export_common_formats else "",
    }
    if write_pgm:
        paths["pgm_path"] = f"{scaled_stem}.pgm"
    return paths


def _write_native_direct_readable_x4_image(
    root: Path,
    entries: list[dict[str, Any]],
    stem: str,
    image: Sequence[Sequence[int]],
    *,
    kind_base: str,
    export_common_formats: bool,
    max_value: int = 15,
    palette_bgr555: Sequence[int] | None = None,
    palette_addr: int | None = None,
    palette_role: str = "",
    transparent_index: int | None = None,
    write_pgm: bool = True,
    **metadata: Any,
) -> dict[str, Any]:
    return _write_readable_x4_image(
        root,
        entries,
        stem,
        image,
        kind_base=kind_base,
        export_common_formats=export_common_formats,
        max_value=max_value,
        palette_bgr555=palette_bgr555,
        palette_addr=palette_addr,
        palette_role=palette_role,
        transparent_index=transparent_index,
        write_pgm=write_pgm,
        **metadata,
    )


def _battle_resource_count() -> int:
    return (
        int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR)
        - int(_battle_rom.GBA_BATTLE_RESOURCE_TABLE_ADDR)
    ) // 4


def _city_info_uses_page_16x1_layout(resource_id: int, tile_count: int) -> bool:
    return int(resource_id) in GBA_CITY_INFO_PAGE_RESOURCE_IDS and int(tile_count) == GBA_CITY_INFO_PAGE_TILE_COUNT


def _city_info_page_16x1_images_from_4bpp(payload: bytes | bytearray | memoryview) -> tuple[tuple[tuple[int, ...], ...], ...]:
    raw = bytes(payload)
    if len(raw) != GBA_CITY_INFO_PAGE_BYTE_COUNT:
        raise ValueError(f"city-info page layout expects 0x{GBA_CITY_INFO_PAGE_BYTE_COUNT:X} bytes, got 0x{len(raw):X}")
    tiles = list(_battle_rom.decode_gba_4bpp_tiles(raw))
    if len(tiles) != GBA_CITY_INFO_PAGE_TILE_COUNT:
        raise ValueError(f"city-info page layout expects {GBA_CITY_INFO_PAGE_TILE_COUNT} tiles, got {len(tiles)}")

    tiles_per_logical_block = GBA_CITY_INFO_PAGE_LOGICAL_WIDTH_TILES * GBA_CITY_INFO_PAGE_LOGICAL_HEIGHT_TILES
    tiles_per_display_page = GBA_CITY_INFO_PAGE_LOGICAL_COLUMNS * GBA_CITY_INFO_PAGE_LOGICAL_ROWS * tiles_per_logical_block
    expected_tile_count = GBA_CITY_INFO_PAGE_DISPLAY_COUNT * tiles_per_display_page
    if len(tiles) != expected_tile_count or tiles_per_display_page != GBA_CITY_INFO_PAGE_DISPLAY_TILE_COUNT:
        raise ValueError(f"city-info page layout expects {expected_tile_count} block-major tiles, got {len(tiles)}")

    pages: list[tuple[tuple[int, ...], ...]] = []
    for page_id in range(GBA_CITY_INFO_PAGE_DISPLAY_COUNT):
        rows: list[tuple[int, ...]] = []
        page_base = page_id * tiles_per_display_page
        for local_tile_y in range(GBA_CITY_INFO_PAGE_LOGICAL_HEIGHT_TILES):
            for pixel_y in range(int(_battle_rom.GBA_4BPP_TILE_HEIGHT)):
                out_row: list[int] = []
                for logical_x in range(GBA_CITY_INFO_PAGE_LOGICAL_COLUMNS):
                    block_base = page_base + logical_x * tiles_per_logical_block
                    for local_tile_x in range(GBA_CITY_INFO_PAGE_LOGICAL_WIDTH_TILES):
                        tile_index = block_base + local_tile_y * GBA_CITY_INFO_PAGE_LOGICAL_WIDTH_TILES + local_tile_x
                        out_row.extend(int(v) for v in tiles[tile_index][pixel_y])
                rows.append(tuple(out_row))
        pages.append(tuple(rows))
    return tuple(pages)


def _city_info_tile_columns(resource_id: int, tile_count: int) -> int:
    if _city_info_uses_page_16x1_layout(resource_id, tile_count):
        return GBA_CITY_INFO_PAGE_TILE_COLUMNS
    return 16


def _city_info_layout_metadata(resource_id: int, tile_count: int) -> dict[str, Any]:
    if not _city_info_uses_page_16x1_layout(resource_id, tile_count):
        return {
            "layout_role": "city_info_linear_tile_layout",
            "tile_stream_order": "linear 4bpp tile-major row-major",
            "display_layout_role": "city_info_small_strip_native_tile_rows",
        }
    return {
        "layout_role": "city_info_page_16x1_2x4_metatile_pages",
        "tile_stream_order": "two game pages; each page is 2x4 metatile-major row-major, 16 blocks in one row",
        "display_layout_role": "game_internal_16x1_city_info_page_strip",
        "display_page_count": GBA_CITY_INFO_PAGE_DISPLAY_COUNT,
        "logical_columns": GBA_CITY_INFO_PAGE_LOGICAL_COLUMNS,
        "logical_rows": GBA_CITY_INFO_PAGE_LOGICAL_ROWS,
        "logical_width_tiles": GBA_CITY_INFO_PAGE_LOGICAL_WIDTH_TILES,
        "logical_height_tiles": GBA_CITY_INFO_PAGE_LOGICAL_HEIGHT_TILES,
        "metatile_columns": GBA_CITY_INFO_PAGE_LOGICAL_COLUMNS,
        "metatile_rows": GBA_CITY_INFO_PAGE_LOGICAL_ROWS,
        "metatile_width_tiles": GBA_CITY_INFO_PAGE_LOGICAL_WIDTH_TILES,
        "metatile_height_tiles": GBA_CITY_INFO_PAGE_LOGICAL_HEIGHT_TILES,
    }


def _decode_slot_u8(value: int) -> int:
    raw = int(value) & 0xFF
    return -1 if raw == 0xFF else raw


def _decode_slot_u16(value: int) -> int:
    raw = int(value) & 0xFFFF
    return -1 if raw == 0xFFFF else raw


def _profile_name(profile_names: Sequence[Mapping[str, Any]], profile_index: int) -> str:
    idx = int(profile_index)
    if 0 <= idx < len(profile_names):
        return str(profile_names[idx].get("name", ""))
    return ""


def _profile_reading(profile_names: Sequence[Mapping[str, Any]], profile_index: int) -> str:
    idx = int(profile_index)
    if 0 <= idx < len(profile_names):
        return str(profile_names[idx].get("reading", ""))
    return ""


def _city_name(static_cities: Sequence[Mapping[str, Any]], city_id: int) -> str:
    cid = int(city_id)
    if 0 <= cid < len(static_cities):
        return str(static_cities[cid].get("name", ""))
    return ""


def _decode_scenario_initial_state(
    *,
    scenario_id: int,
    city_table: bytes,
    force_table: bytes,
    officer_runtime_a_table: bytes,
    static_cities: Sequence[Mapping[str, Any]],
    profile_names: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    cities: list[dict[str, Any]] = []
    for city_id in range(int(_runtime.GBA_CITY_RUNTIME_COUNT)):
        start = city_id * int(_runtime.GBA_CITY_RUNTIME_STRIDE)
        record = city_table[start:start + int(_runtime.GBA_CITY_RUNTIME_STRIDE)]
        decoded = dict(_runtime.decode_gba_scenario_city_init_record(record))
        force_id = _decode_slot_u8(int(decoded.get("force_id", 0xFF)))
        next_city_id = _decode_slot_u8(int(decoded.get("next_owned_city_id", 0xFF)))
        head_owned_officer_id = _decode_slot_u16(int(decoded.get("head_owned_officer_id", 0xFFFF)))
        decoded.update({
            "city_id": city_id,
            "city_name": _city_name(static_cities, city_id),
            "force_id_decoded": force_id,
            "next_owned_city_id_decoded": next_city_id,
            "next_owned_city_name": _city_name(static_cities, next_city_id),
            "head_owned_officer_id_decoded": head_owned_officer_id,
        })
        cities.append(decoded)

    officers = _officer_runtime.decode_gba_officer_runtime_a_table(officer_runtime_a_table)
    officers_by_id: dict[int, dict[str, Any]] = {}
    for decoded in officers:
        officer_id = int(decoded.get("officer_id", -1))
        profile_index = _decode_slot_u16(int(decoded.get("gba_profile_index", 0xFFFF)))
        next_officer_id = _decode_slot_u16(int(decoded.get("next_officer_id", 0xFFFF)))
        decoded["profile_index_decoded"] = profile_index
        decoded["profile_name"] = _profile_name(profile_names, profile_index)
        decoded["profile_reading"] = _profile_reading(profile_names, profile_index)
        decoded["next_officer_id_decoded"] = next_officer_id
        officers_by_id[officer_id] = decoded

    force_city_ids: dict[int, list[int]] = {}
    force_officer_ids: dict[int, list[int]] = {}
    officer_city_id: dict[int, int] = {}
    for city in cities:
        force_id = int(city.get("force_id_decoded", -1))
        city_id = int(city.get("city_id", -1))
        if force_id >= 0:
            force_city_ids.setdefault(force_id, []).append(city_id)
        stationed: list[int] = []
        seen: set[int] = set()
        officer_id = int(city.get("head_owned_officer_id_decoded", -1))
        while int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= officer_id <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
            if officer_id in seen:
                raise ValueError(f"loop in scenario {scenario_id} city {city_id} officer chain at officer {officer_id}")
            officer = officers_by_id.get(officer_id)
            if officer is None or int(officer.get("profile_index_decoded", -1)) < 0:
                break
            seen.add(officer_id)
            stationed.append(officer_id)
            officer_city_id[officer_id] = city_id
            if force_id >= 0:
                force_officer_ids.setdefault(force_id, []).append(officer_id)
            officer_id = int(officer.get("next_officer_id_decoded", -1))
        city["stationed_officer_ids"] = stationed
        city["stationed_officer_names"] = [_profile_name(profile_names, int(officers_by_id[oid].get("profile_index_decoded", -1))) for oid in stationed]

    for officer in officers:
        officer_id = int(officer.get("officer_id", -1))
        city_id = int(officer_city_id.get(officer_id, -1))
        officer["city_id"] = city_id
        officer["city_name"] = _city_name(static_cities, city_id)
        force_id = -1
        if 0 <= city_id < len(cities):
            force_id = int(cities[city_id].get("force_id_decoded", -1))
        officer["force_id"] = force_id

    forces: list[dict[str, Any]] = []
    for force_slot in range(int(_force_runtime.GBA_FORCE_RUNTIME_COUNT)):
        start = force_slot * int(_force_runtime.GBA_FORCE_RUNTIME_STRIDE)
        record = force_table[start:start + int(_force_runtime.GBA_FORCE_RUNTIME_STRIDE)]
        decoded = dict(_force_runtime.decode_gba_scenario_force_init_record(record))
        head_officer_id = _decode_slot_u16(int(decoded.get("head_officer_id", 0xFFFF)))
        head_city_id = _decode_slot_u8(int(decoded.get("head_city_id", 0xFF)))
        head_profile_index = -1
        if head_officer_id in officers_by_id:
            head_profile_index = int(officers_by_id[head_officer_id].get("profile_index_decoded", -1))
        owned_city_ids = sorted(force_city_ids.get(force_slot, []))
        owned_officer_ids = sorted(set(force_officer_ids.get(force_slot, [])))
        decoded.update({
            "force_slot": force_slot,
            "head_officer_id_decoded": head_officer_id,
            "head_officer_name": _profile_name(profile_names, head_profile_index),
            "head_city_id_decoded": head_city_id,
            "head_city_name": _city_name(static_cities, head_city_id),
            "owned_city_ids": owned_city_ids,
            "owned_city_names": [_city_name(static_cities, cid) for cid in owned_city_ids],
            "owned_officer_ids": owned_officer_ids,
            "owned_officer_names": [
                _profile_name(profile_names, int(officers_by_id[oid].get("profile_index_decoded", -1)))
                for oid in owned_officer_ids
                if oid in officers_by_id
            ],
            "active": bool(owned_city_ids or owned_officer_ids or head_officer_id >= 0 or head_city_id >= 0),
        })
        forces.append(decoded)

    active_forces = [force for force in forces if bool(force.get("owned_city_ids"))]
    active_officers = [officer for officer in officers if int(officer.get("city_id", -1)) >= 0]
    summary = {
        "scenario_id": int(scenario_id),
        "city_count": len(cities),
        "force_slot_count": len(forces),
        "active_force_count": len(active_forces),
        "active_officer_count": len(active_officers),
        "active_forces": [
            {
                "force_slot": int(force.get("force_slot", -1)),
                "ruler_id": int(force.get("head_officer_id_decoded", -1)),
                "ruler_name": str(force.get("head_officer_name", "")),
                "capital_city_id": int(force.get("head_city_id_decoded", -1)),
                "capital_city_name": str(force.get("head_city_name", "")),
                "city_count": len(list(force.get("owned_city_ids", []) or [])),
                "officer_count": len(list(force.get("owned_officer_ids", []) or [])),
                "owned_city_names": list(force.get("owned_city_names", []) or []),
            }
            for force in active_forces
        ],
    }
    return {"cities": cities, "forces": forces, "officers": officers, "summary": summary}


def _u16_table_bytes(values: Sequence[int]) -> bytes:
    out = bytearray()
    for value in values:
        out.extend(int(value).to_bytes(2, "little", signed=False))
    return bytes(out)


def _u32_table_bytes(values: Sequence[int]) -> bytes:
    out = bytearray()
    for value in values:
        out.extend(int(value).to_bytes(4, "little", signed=False))
    return bytes(out)


def _read_u16(raw: bytes | bytearray | memoryview, offset: int) -> int:
    data = bytes(raw)
    off = int(offset)
    if off < 0 or off + 2 > len(data):
        raise ValueError(f"u16 read out of range: 0x{off:X}")
    return int.from_bytes(data[off:off + 2], "little", signed=False)


def _read_u32(raw: bytes | bytearray | memoryview, offset: int) -> int:
    data = bytes(raw)
    off = int(offset)
    if off < 0 or off + 4 > len(data):
        raise ValueError(f"u32 read out of range: 0x{off:X}")
    return int.from_bytes(data[off:off + 4], "little", signed=False)


def _extract_gba_audio_track(rom: bytes, track_offset: int) -> bytes:
    start = int(track_offset)
    if start < 0 or start >= len(rom):
        raise ValueError(f"audio track offset out of range: 0x{start:X}")
    end = rom.find(b"\xB1", start)
    if end < start:
        raise ValueError(f"audio track terminator not found: 0x{start:X}")
    return bytes(rom[start:end + 1])


def _clamp_midi_7bit(value: int) -> int:
    return max(0, min(127, int(value)))


def _midi_varlen(value: int) -> bytes:
    raw = max(0, int(value))
    parts = [raw & 0x7F]
    raw >>= 7
    while raw:
        parts.append((raw & 0x7F) | 0x80)
        raw >>= 7
    return bytes(reversed(parts))


def _midi_meta_event(kind: int, payload: bytes | bytearray | memoryview) -> bytes:
    raw = bytes(payload)
    return bytes((0xFF, int(kind) & 0xFF)) + _midi_varlen(len(raw)) + raw


def _midi_track_chunk(events: Sequence[tuple[int, int, bytes]], *, end_time: int, name: str) -> bytes:
    ordered = [(0, 0, _midi_meta_event(0x03, str(name).encode("ascii", "replace")))]
    ordered.extend((max(0, int(t)), int(priority), bytes(payload)) for t, priority, payload in events)
    ordered.append((max(0, int(end_time)), 255, _midi_meta_event(0x2F, b"")))
    ordered.sort(key=lambda item: (item[0], item[1]))
    body = bytearray()
    last_time = 0
    for absolute_time, _priority, payload in ordered:
        body.extend(_midi_varlen(max(0, int(absolute_time) - last_time)))
        body.extend(payload)
        last_time = int(absolute_time)
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def _midi_tempo_event(tempo: int) -> bytes:
    bpm = max(1, int(tempo))
    mpqn = max(1, int(round(60000000 / bpm)))
    return _midi_meta_event(0x51, mpqn.to_bytes(3, "big"))


def _wav_pcm8_unsigned_bytes(pcm_signed: bytes | bytearray | memoryview, *, sample_rate: int) -> bytes:
    raw = bytes(pcm_signed)
    rate = int(sample_rate)
    if rate <= 0:
        raise ValueError(f"WAV sample_rate must be positive, got {rate}")
    data = bytes((int(value) + 0x80) & 0xFF for value in raw)
    fmt_chunk = bytearray()
    fmt_chunk.extend(b"fmt ")
    fmt_chunk.extend((16).to_bytes(4, "little"))
    fmt_chunk.extend((1).to_bytes(2, "little"))
    fmt_chunk.extend((1).to_bytes(2, "little"))
    fmt_chunk.extend(rate.to_bytes(4, "little"))
    fmt_chunk.extend(rate.to_bytes(4, "little"))
    fmt_chunk.extend((1).to_bytes(2, "little"))
    fmt_chunk.extend((8).to_bytes(2, "little"))
    data_chunk = b"data" + len(data).to_bytes(4, "little") + data
    riff_size = 4 + len(fmt_chunk) + len(data_chunk)
    return b"RIFF" + riff_size.to_bytes(4, "little") + b"WAVE" + bytes(fmt_chunk) + data_chunk


def _decode_gba_m4a_tone_entry(raw: bytes | bytearray | memoryview, *, tone_bank_id: int, voice_id: int) -> dict[str, Any]:
    data = bytes(raw)
    if len(data) != GBA_AUDIO_TONE_ENTRY_SIZE:
        raise ValueError(f"GBA M4A tone entry must be 0x{GBA_AUDIO_TONE_ENTRY_SIZE:X} bytes, got 0x{len(data):X}")
    return {
        "tone_bank_id": int(tone_bank_id),
        "voice_id": int(voice_id),
        "voice_type": int(data[0]),
        "root_key": int(data[1]),
        "length": int(data[2]),
        "pan_sweep": int(data[3]),
        "wave_addr": f"0x{_read_u32(data, 4):08X}",
        "attack": int(data[8]),
        "decay": int(data[9]),
        "sustain": int(data[10]),
        "release": int(data[11]),
    }


def _read_gba_m4a_wave_sample(rom: bytes, addr: int) -> dict[str, Any]:
    header = _rom_slice(rom, int(addr), GBA_AUDIO_WAVE_HEADER_SIZE)
    wave_type = _read_u16(header, 0)
    status = _read_u16(header, 2)
    raw_frequency = _read_u32(header, 4)
    loop_start = _read_u32(header, 8)
    sample_size = _read_u32(header, 12)
    if raw_frequency <= 0 or raw_frequency % GBA_AUDIO_WAVE_FREQUENCY_SCALE:
        raise ValueError(f"GBA M4A wave sample has invalid frequency field: 0x{raw_frequency:08X}")
    sample_rate = raw_frequency // GBA_AUDIO_WAVE_FREQUENCY_SCALE
    total_size = GBA_AUDIO_WAVE_HEADER_SIZE + int(sample_size)
    payload = _rom_slice(rom, int(addr), total_size)
    return {
        "wave_addr": int(addr),
        "wave_type": int(wave_type),
        "status": int(status),
        "loop_enabled": bool(int(status) & 0x4000),
        "raw_frequency": int(raw_frequency),
        "sample_rate": int(sample_rate),
        "loop_start": int(loop_start),
        "sample_size": int(sample_size),
        "payload": payload,
        "pcm": payload[GBA_AUDIO_WAVE_HEADER_SIZE:],
    }


class _GbaM4aMidiTrackParser:
    def __init__(self, rom: bytes, *, channel: int) -> None:
        self.rom = bytes(rom)
        self.channel = int(channel) & 0x0F
        self.events: list[tuple[int, int, bytes]] = []
        self.tempo_events: list[tuple[int, int]] = []
        self.note_count = 0
        self.pattern_calls = 0
        self.goto_expansions = 0
        self.suppressed_gotos = 0
        self.max_time = 0
        self._last_note_command: int | None = None
        self._last_velocity = 80
        self._key_shift = 0
        self._active_ties: dict[int, int] = {}
        self._goto_counts: dict[int, int] = {}
        self._pattern_counts: dict[tuple[int, int], int] = {}

    def parse(self, track_addr: int) -> None:
        self._parse_region(int(track_addr), 0, False, 0, ())
        for key in sorted(self._active_ties):
            self._emit_note_off(self.max_time, key)
        self._active_ties.clear()

    def _byte_at(self, addr: int) -> int:
        off = _rom_file_offset(int(addr))
        if off < 0 or off >= len(self.rom):
            raise ValueError(f"GBA M4A track read out of range: 0x{int(addr):08X}")
        return int(self.rom[off]) & 0xFF

    def _u32_at(self, addr: int) -> int:
        off = _rom_file_offset(int(addr))
        if off < 0 or off + 4 > len(self.rom):
            raise ValueError(f"GBA M4A pointer read out of range: 0x{int(addr):08X}")
        return int.from_bytes(self.rom[off:off + 4], "little")

    def _emit(self, time: int, priority: int, payload: bytes | bytearray | memoryview) -> None:
        self.events.append((max(0, int(time)), int(priority), bytes(payload)))
        self.max_time = max(self.max_time, max(0, int(time)))

    def _emit_note_on(self, time: int, key: int, velocity: int) -> None:
        self._emit(time, 2, bytes((0x90 | self.channel, _clamp_midi_7bit(key), _clamp_midi_7bit(velocity))))
        self.note_count += 1

    def _emit_note_off(self, time: int, key: int) -> None:
        self._emit(time, 0, bytes((0x80 | self.channel, _clamp_midi_7bit(key), 0)))

    def _emit_note(self, time: int, command: int, key: int, velocity: int) -> None:
        midi_key = _clamp_midi_7bit(int(key) + int(self._key_shift))
        self._last_note_command = int(command)
        self._last_velocity = _clamp_midi_7bit(velocity)
        self._emit_note_on(time, midi_key, self._last_velocity)
        if int(command) == 0xCF:
            self._active_ties[midi_key] = int(time)
            return
        duration = int(GBA_M4A_NOTE_TICKS[int(command) - 0xD0])
        self._emit_note_off(int(time) + duration, midi_key)

    def _read_note_args(self, pc: int) -> tuple[int, int, int]:
        key = 60
        if self._byte_at(pc) < 0x80:
            key = self._byte_at(pc)
            pc += 1
        velocity = self._last_velocity
        if self._byte_at(pc) < 0x80:
            velocity = self._byte_at(pc)
            pc += 1
        return pc, key, velocity

    def _parse_region(
        self,
        start_addr: int,
        current_time: int,
        stop_at_pend: bool,
        depth: int,
        stack: tuple[int, ...],
    ) -> tuple[int, int]:
        if depth > 32 or int(start_addr) in stack:
            return current_time, start_addr
        pc = int(start_addr)
        stack = tuple(stack) + (int(start_addr),)
        while current_time < GBA_MIDI_MAX_TRACK_TICKS and len(self.events) < GBA_MIDI_MAX_EVENTS_PER_TRACK:
            command = self._byte_at(pc)
            pc += 1
            if command < 0x80:
                if self._last_note_command is None:
                    raise ValueError(f"GBA M4A running note byte without note command at 0x{pc - 1:08X}")
                key = command
                velocity = self._last_velocity
                if self._byte_at(pc) < 0x80:
                    velocity = self._byte_at(pc)
                    pc += 1
                self._emit_note(current_time, self._last_note_command, key, velocity)
                continue
            if 0x80 <= command <= 0xB0:
                current_time += int(GBA_M4A_WAIT_TICKS[command - 0x80])
                self.max_time = max(self.max_time, current_time)
                continue
            if command == 0xB1:
                return current_time, pc
            if command == 0xB4:
                return current_time, pc
            if command == 0xB2:
                target = self._u32_at(pc)
                pc += 4
                count = self._goto_counts.get(target, 0)
                self._goto_counts[target] = count + 1
                if count >= GBA_MIDI_GOTO_EXPANSIONS or target in stack:
                    self.suppressed_gotos += 1
                    return current_time, pc
                self.goto_expansions += 1
                pc = target
                continue
            if command == 0xB3:
                target = self._u32_at(pc)
                pc += 4
                key = (target, depth)
                count = self._pattern_counts.get(key, 0)
                self._pattern_counts[key] = count + 1
                if count < 8:
                    self.pattern_calls += 1
                    current_time, _ = self._parse_region(target, current_time, True, depth + 1, stack)
                continue
            if command == 0xB5:
                repeat_count = self._byte_at(pc)
                target = self._u32_at(pc + 1)
                pc += 5
                for _index in range(min(repeat_count, 64)):
                    self.pattern_calls += 1
                    current_time, _ = self._parse_region(target, current_time, True, depth + 1, stack)
                continue
            if command == 0xB9:
                pc += 4
                continue
            if command == 0xBA:
                pc += 1
                continue
            if command == 0xBB:
                tempo = self._byte_at(pc)
                pc += 1
                self.tempo_events.append((current_time, max(1, int(tempo))))
                continue
            if command == 0xBC:
                value = self._byte_at(pc)
                pc += 1
                self._key_shift = value if value < 0x80 else value - 0x100
                continue
            if command == 0xBD:
                program = self._byte_at(pc) & 0x7F
                pc += 1
                self._emit(current_time, 1, bytes((0xC0 | self.channel, program)))
                continue
            if command == 0xBE:
                volume = self._byte_at(pc)
                pc += 1
                self._emit(current_time, 1, bytes((0xB0 | self.channel, 7, _clamp_midi_7bit(volume))))
                continue
            if command == 0xBF:
                pan = self._byte_at(pc)
                pc += 1
                self._emit(current_time, 1, bytes((0xB0 | self.channel, 10, _clamp_midi_7bit(pan))))
                continue
            if command == 0xC0:
                bend = self._byte_at(pc)
                pc += 1
                midi_bend = max(0, min(0x3FFF, 0x2000 + (int(bend) - 0x40) * 0x80))
                self._emit(current_time, 1, bytes((0xE0 | self.channel, midi_bend & 0x7F, (midi_bend >> 7) & 0x7F)))
                continue
            if command in (0xC1, 0xC2, 0xC3, 0xC4, 0xC5, 0xC8):
                pc += 1
                continue
            if command == 0xCE:
                key: int | None = None
                if self._byte_at(pc) < 0x80:
                    key = _clamp_midi_7bit(self._byte_at(pc) + self._key_shift)
                    pc += 1
                if key is None:
                    for active_key in sorted(self._active_ties):
                        self._emit_note_off(current_time, active_key)
                    self._active_ties.clear()
                elif key in self._active_ties:
                    self._emit_note_off(current_time, key)
                    del self._active_ties[key]
                continue
            if command == 0xCF or 0xD0 <= command <= 0xFF:
                pc, key, velocity = self._read_note_args(pc)
                self._emit_note(current_time, command, key, velocity)
                continue
            raise ValueError(f"unsupported GBA M4A command 0x{command:02X} at 0x{pc - 1:08X}")
        return current_time, pc


def _gba_m4a_song_to_midi(rom: bytes, *, song_id: int, track_addrs: Sequence[int]) -> tuple[bytes, dict[str, Any]]:
    tempo_events: list[tuple[int, int]] = [(0, 120)]
    track_chunks: list[bytes] = []
    track_reports: list[dict[str, Any]] = []
    song_end = 0
    for track_id, track_addr in enumerate(track_addrs):
        midi_channel = int(track_id) % 16
        if midi_channel == 9:
            midi_channel = 15
        parser = _GbaM4aMidiTrackParser(rom, channel=midi_channel)
        parser.parse(int(track_addr))
        tempo_events.extend(parser.tempo_events)
        song_end = max(song_end, parser.max_time)
        track_chunks.append(_midi_track_chunk(parser.events, end_time=parser.max_time, name=f"song {int(song_id):02d} track {int(track_id):02d}"))
        track_reports.append({
            "track_id": int(track_id),
            "track_addr": f"0x{int(track_addr):08X}",
            "midi_channel": midi_channel,
            "midi_event_count": len(parser.events),
            "note_count": parser.note_count,
            "duration_ticks": parser.max_time,
            "pattern_calls": parser.pattern_calls,
            "goto_expansions": parser.goto_expansions,
            "suppressed_gotos": parser.suppressed_gotos,
        })
    conductor_events = [
        (int(time), 1, _midi_tempo_event(int(tempo)))
        for time, tempo in sorted(set((int(t), int(v)) for t, v in tempo_events), key=lambda item: (item[0], item[1]))
    ]
    conductor = _midi_track_chunk(conductor_events, end_time=song_end, name=f"song {int(song_id):02d} tempo")
    header = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + (len(track_chunks) + 1).to_bytes(2, "big") + int(GBA_MIDI_TICKS_PER_QUARTER).to_bytes(2, "big")
    payload = header + conductor + b"".join(track_chunks)
    report = {
        "song_id": int(song_id),
        "midi_format": 1,
        "ticks_per_quarter": int(GBA_MIDI_TICKS_PER_QUARTER),
        "track_count": len(track_chunks),
        "duration_ticks": song_end,
        "note_count": sum(int(item["note_count"]) for item in track_reports),
        "loop_expansion_limit": int(GBA_MIDI_GOTO_EXPANSIONS),
        "track_reports": track_reports,
    }
    return payload, report


def _rom_source_addrs_for_pointer(rom: bytes, target_addr: int) -> tuple[int, ...]:
    target = int(target_addr)
    base = int(_rom_integrity.GBA_ROM_BASE)
    sources: list[int] = []
    for source_off in range(0, len(rom) - 3, 4):
        if _read_u32(rom, source_off) == target:
            sources.append(base + source_off)
    return tuple(sources)


def _write_raw_data_view_assets(
    root: Path,
    entries: list[dict[str, Any]],
    rom: bytes,
    *,
    stem: str,
    payload: bytes,
    start_addr: int,
    raw_kind: str,
    u8_kind: str,
    u16_kind: str,
    u32_kind: str,
    metadata: Mapping[str, Any],
) -> dict[str, str]:
    start = int(start_addr)
    meta = dict(metadata)
    raw_path = f"{stem}.bin"
    _write_bytes(
        root,
        entries,
        raw_path,
        payload,
        kind=raw_kind,
        **meta,
    )
    u8_rows = [
        {
            "offset_hex": f"0x{offset:04X}",
            "addr": f"0x{start + offset:08X}",
            "value_dec": int(value),
            "value_hex": f"0x{int(value):02X}",
        }
        for offset, value in enumerate(payload)
    ]
    u8_path = f"{stem}_u8.tsv"
    _write_tsv_dicts(
        root,
        entries,
        u8_path,
        u8_rows,
        ("offset_hex", "addr", "value_dec", "value_hex"),
        kind=u8_kind,
        **meta,
    )
    u16_rows = [
        {
            "offset_hex": f"0x{offset:04X}",
            "addr": f"0x{start + offset:08X}",
            "value_dec": _read_u16(payload, offset),
            "value_hex": f"0x{_read_u16(payload, offset):04X}",
        }
        for offset in range(0, len(payload) - 1, 2)
    ]
    u16_path = f"{stem}_u16le.tsv"
    _write_tsv_dicts(
        root,
        entries,
        u16_path,
        u16_rows,
        ("offset_hex", "addr", "value_dec", "value_hex"),
        kind=u16_kind,
        **meta,
    )
    u32_rows = [
        {
            "offset_hex": f"0x{offset:04X}",
            "addr": f"0x{start + offset:08X}",
            "value_dec": _read_u32(payload, offset),
            "value_hex": f"0x{_read_u32(payload, offset):08X}",
            "rom_pointer": bool(int(_rom_integrity.GBA_ROM_BASE) <= _read_u32(payload, offset) < int(_rom_integrity.GBA_ROM_BASE) + len(rom)),
        }
        for offset in range(0, len(payload) - 3, 4)
    ]
    u32_path = f"{stem}_u32le.tsv"
    _write_tsv_dicts(
        root,
        entries,
        u32_path,
        u32_rows,
        ("offset_hex", "addr", "value_dec", "value_hex", "rom_pointer"),
        kind=u32_kind,
        **meta,
    )
    return {
        "raw_path": raw_path,
        "u8_tsv_path": u8_path,
        "u16le_tsv_path": u16_path,
        "u32le_tsv_path": u32_path,
    }


def _write_referenced_data_candidate_assets(root: Path, entries: list[dict[str, Any]], rom: bytes) -> None:
    index: list[dict[str, Any]] = []
    for range_id, (start_addr, stop_addr, role) in enumerate(GBA_REFERENCED_DATA_CANDIDATE_RANGES):
        start = int(start_addr)
        stop = int(stop_addr)
        if stop <= start:
            raise ValueError(f"referenced data candidate range {range_id} has invalid bounds")
        payload = _rom_slice(rom, start, stop - start)
        stem = f"data/referenced_data_candidates/range_{range_id:03d}_src_{start:08X}"
        source_addrs = _rom_source_addrs_for_pointer(rom, start)
        metadata = {
            "range_id": range_id,
            "source_addr": f"0x{start:08X}",
            "end_addr": f"0x{stop:08X}",
            "byte_count": len(payload),
            "source_count": len(source_addrs),
            "source_addrs": [f"0x{value:08X}" for value in source_addrs[:32]],
            "source_addrs_truncated": len(source_addrs) > 32,
            "data_role": str(role),
        }
        paths = _write_raw_data_view_assets(
            root,
            entries,
            rom,
            stem=stem,
            payload=payload,
            start_addr=start,
            raw_kind="referenced_data_candidate_raw",
            u8_kind="referenced_data_candidate_u8_tsv",
            u16_kind="referenced_data_candidate_u16le_tsv",
            u32_kind="referenced_data_candidate_u32le_tsv",
            metadata=metadata,
        )
        index.append({
            "range_id": range_id,
            "source_addr": f"0x{start:08X}",
            "end_addr": f"0x{stop:08X}",
            "byte_count": len(payload),
            "source_count": len(source_addrs),
            "source_addrs": [f"0x{value:08X}" for value in source_addrs[:32]],
            "source_addrs_truncated": len(source_addrs) > 32,
            "data_role": str(role),
            **paths,
        })
    _write_json(
        root,
        entries,
        "data/referenced_data_candidates.json",
        index,
        kind="referenced_data_candidate_index",
        range_count=len(index),
        byte_count=sum(int(item["byte_count"]) for item in index),
    )


def _collect_referenced_rom_pointer_table_target_blocks(
    rom: bytes,
    referenced_pointer_tables: Sequence[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    rom_end = base + len(rom)
    tables = list(referenced_pointer_tables) if referenced_pointer_tables is not None else _collect_referenced_rom_pointer_tables(rom)
    table_by_source = {
        int(str(table["source_addr"]), 16): table
        for table in tables
    }
    blocks: list[dict[str, Any]] = []
    for spec in GBA_REFERENCED_ROM_POINTER_TABLE_TARGET_BLOCK_SPECS:
        table_source_addr = int(spec["table_source_addr"])
        target_end_addr = int(spec["target_end_addr"])
        if not (base <= target_end_addr <= rom_end):
            raise ValueError(f"referenced pointer table target end outside ROM: 0x{target_end_addr:08X}")
        table = table_by_source.get(table_source_addr)
        if table is None:
            raise ValueError(f"referenced ROM pointer table missing for target block extraction: 0x{table_source_addr:08X}")
        entries = list(table.get("entries", []) or [])
        targets = sorted({int(str(item["target_addr"]), 16) for item in entries if isinstance(item, dict)})
        expected_count = int(spec["unique_target_count"])
        if len(targets) != expected_count:
            raise ValueError(
                f"referenced ROM pointer table 0x{table_source_addr:08X} target count "
                f"{len(targets)} != {expected_count}"
            )
        if not targets or targets[-1] >= target_end_addr:
            raise ValueError(f"invalid target end for referenced ROM pointer table 0x{table_source_addr:08X}")
        for target_index, target_addr in enumerate(targets):
            stop_addr = targets[target_index + 1] if target_index + 1 < len(targets) else target_end_addr
            if not (base <= target_addr < stop_addr <= rom_end):
                raise ValueError(
                    f"invalid target block range 0x{target_addr:08X}..0x{stop_addr:08X} "
                    f"for referenced ROM pointer table 0x{table_source_addr:08X}"
                )
            pointer_indices = [
                int(item["pointer_index"])
                for item in entries
                if isinstance(item, dict) and int(str(item["target_addr"]), 16) == target_addr
            ]
            pointer_source_addrs = [table_source_addr + int(pointer_index) * 4 for pointer_index in pointer_indices]
            blocks.append({
                "block_id": len(blocks),
                "table_id": int(table["table_id"]),
                "table_source_addr": f"0x{table_source_addr:08X}",
                "target_index": target_index,
                "target_addr": f"0x{target_addr:08X}",
                "end_addr": f"0x{stop_addr:08X}",
                "byte_count": stop_addr - target_addr,
                "pointer_indices": pointer_indices,
                "pointer_source_addrs": [f"0x{addr:08X}" for addr in pointer_source_addrs],
                "pointer_count": len(pointer_indices),
                "data_role": str(spec["data_role"]),
                "size_basis": "next_target_or_explicit_target_end_addr",
            })
    return blocks


def _write_referenced_rom_pointer_table_target_assets(
    root: Path,
    entries: list[dict[str, Any]],
    rom: bytes,
    referenced_pointer_tables: Sequence[dict[str, Any]],
) -> None:
    index: list[dict[str, Any]] = []
    for block in _collect_referenced_rom_pointer_table_target_blocks(rom, referenced_pointer_tables):
        block_id = int(block["block_id"])
        table_id = int(block["table_id"])
        table_source_addr = int(str(block["table_source_addr"]), 16)
        target_addr = int(str(block["target_addr"]), 16)
        end_addr = int(str(block["end_addr"]), 16)
        payload = _rom_slice(rom, target_addr, end_addr - target_addr)
        stem = (
            "data/referenced_pointer_table_targets/"
            f"table_{table_id:03d}_src_{table_source_addr:08X}/"
            f"target_{int(block['target_index']):03d}_{target_addr:08X}"
        )
        metadata = {
            "block_id": block_id,
            "table_id": table_id,
            "table_source_addr": f"0x{table_source_addr:08X}",
            "target_index": int(block["target_index"]),
            "source_addr": f"0x{target_addr:08X}",
            "target_addr": f"0x{target_addr:08X}",
            "end_addr": f"0x{end_addr:08X}",
            "byte_count": len(payload),
            "pointer_indices": list(block["pointer_indices"]),
            "pointer_source_addrs": list(block["pointer_source_addrs"]),
            "pointer_count": int(block["pointer_count"]),
            "data_role": str(block["data_role"]),
            "size_basis": str(block["size_basis"]),
        }
        paths = _write_raw_data_view_assets(
            root,
            entries,
            rom,
            stem=stem,
            payload=payload,
            start_addr=target_addr,
            raw_kind="referenced_rom_pointer_table_target_raw",
            u8_kind="referenced_rom_pointer_table_target_u8_tsv",
            u16_kind="referenced_rom_pointer_table_target_u16le_tsv",
            u32_kind="referenced_rom_pointer_table_target_u32le_tsv",
            metadata=metadata,
        )
        index.append({
            **metadata,
            **paths,
        })
    _write_json(
        root,
        entries,
        "data/referenced_pointer_table_targets.json",
        index,
        kind="referenced_rom_pointer_table_target_index",
        block_count=len(index),
        byte_count=sum(int(item["byte_count"]) for item in index),
    )


def _collect_referenced_data_pointer_tables(rom: bytes) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    rom_end = base + len(rom)
    tables: list[dict[str, Any]] = []
    for table_id, spec in enumerate(GBA_REFERENCED_DATA_POINTER_TABLE_TARGET_SPECS):
        table_addr = int(spec["table_addr"])
        pointer_count = int(spec["pointer_count"])
        target_end_addr = int(spec["target_end_addr"])
        if pointer_count <= 0:
            raise ValueError(f"referenced data pointer table {table_id} has invalid pointer count")
        if not (base <= table_addr < rom_end):
            raise ValueError(f"referenced data pointer table outside ROM: 0x{table_addr:08X}")
        if not (base <= target_end_addr <= rom_end):
            raise ValueError(f"referenced data pointer table target end outside ROM: 0x{target_end_addr:08X}")
        raw = _rom_slice(rom, table_addr, pointer_count * 4)
        pointers = tuple(_read_u32(raw, i * 4) for i in range(pointer_count))
        if tuple(sorted(pointers)) != pointers or len(set(pointers)) != len(pointers):
            raise ValueError(f"referenced data pointer table 0x{table_addr:08X} is not a strict ascending table")
        if not all(base <= int(pointer) < target_end_addr for pointer in pointers):
            raise ValueError(f"referenced data pointer table 0x{table_addr:08X} contains a target outside its explicit range")
        entries = [
            {
                "pointer_index": pointer_index,
                "target_addr": f"0x{target_addr:08X}",
                "target_offset": f"0x{target_addr - base:06X}",
            }
            for pointer_index, target_addr in enumerate(pointers)
        ]
        tables.append({
            "table_id": table_id,
            "source_addr": f"0x{table_addr:08X}",
            "source_offset": f"0x{table_addr - base:06X}",
            "target_end_addr": f"0x{target_end_addr:08X}",
            "byte_len": pointer_count * 4,
            "pointer_count": pointer_count,
            "unique_target_count": len(set(pointers)),
            "data_role": str(spec["data_role"]),
            "entries": entries,
        })
    return tables


def _collect_referenced_data_pointer_table_target_blocks(
    rom: bytes,
    referenced_data_pointer_tables: Sequence[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    rom_end = base + len(rom)
    tables = list(referenced_data_pointer_tables) if referenced_data_pointer_tables is not None else _collect_referenced_data_pointer_tables(rom)
    blocks: list[dict[str, Any]] = []
    for table in tables:
        table_id = int(table["table_id"])
        table_addr = int(str(table["source_addr"]), 16)
        target_end_addr = int(str(table["target_end_addr"]), 16)
        entries = list(table.get("entries", []) or [])
        targets = [int(str(item["target_addr"]), 16) for item in entries if isinstance(item, dict)]
        if not targets or tuple(sorted(targets)) != tuple(targets):
            raise ValueError(f"referenced data pointer table 0x{table_addr:08X} target entries are invalid")
        for target_index, target_addr in enumerate(targets):
            stop_addr = targets[target_index + 1] if target_index + 1 < len(targets) else target_end_addr
            if not (base <= target_addr < stop_addr <= rom_end):
                raise ValueError(
                    f"invalid target block range 0x{target_addr:08X}..0x{stop_addr:08X} "
                    f"for referenced data pointer table 0x{table_addr:08X}"
                )
            blocks.append({
                "block_id": len(blocks),
                "table_id": table_id,
                "table_source_addr": f"0x{table_addr:08X}",
                "target_index": target_index,
                "target_addr": f"0x{target_addr:08X}",
                "end_addr": f"0x{stop_addr:08X}",
                "byte_count": stop_addr - target_addr,
                "pointer_indices": [target_index],
                "pointer_source_addrs": [f"0x{table_addr + target_index * 4:08X}"],
                "pointer_count": 1,
                "data_role": str(table["data_role"]),
                "size_basis": "next_target_or_explicit_target_end_addr",
            })
    return blocks


def _write_referenced_data_pointer_table_assets(root: Path, entries: list[dict[str, Any]], rom: bytes) -> None:
    tables = _collect_referenced_data_pointer_tables(rom)
    pointer_table_index: list[dict[str, Any]] = []
    for table in tables:
        table_id = int(table["table_id"])
        source_addr = int(str(table["source_addr"]), 16)
        byte_len = int(table["byte_len"])
        stem = f"data/referenced_data_pointer_tables/table_{table_id:03d}_src_{source_addr:08X}"
        _write_bytes(
            root,
            entries,
            f"{stem}.bin",
            _rom_slice(rom, source_addr, byte_len),
            kind="referenced_data_pointer_table",
            table_id=table_id,
            source_addr=f"0x{source_addr:08X}",
            target_end_addr=str(table["target_end_addr"]),
            pointer_count=int(table["pointer_count"]),
            unique_target_count=int(table["unique_target_count"]),
            stride=4,
            data_role=str(table["data_role"]),
        )
        _write_json(
            root,
            entries,
            f"{stem}.json",
            table,
            kind="referenced_data_pointer_table_json",
            table_id=table_id,
            source_addr=f"0x{source_addr:08X}",
            pointer_count=int(table["pointer_count"]),
            unique_target_count=int(table["unique_target_count"]),
        )
        pointer_table_index.append({
            "table_id": table_id,
            "source_addr": f"0x{source_addr:08X}",
            "target_end_addr": str(table["target_end_addr"]),
            "pointer_count": int(table["pointer_count"]),
            "unique_target_count": int(table["unique_target_count"]),
            "data_role": str(table["data_role"]),
            "raw_path": f"{stem}.bin",
            "json_path": f"{stem}.json",
        })
    _write_json(
        root,
        entries,
        "data/referenced_data_pointer_tables.json",
        pointer_table_index,
        kind="referenced_data_pointer_table_index_json",
        table_count=len(pointer_table_index),
        pointer_count=sum(int(item["pointer_count"]) for item in pointer_table_index),
    )

    target_index: list[dict[str, Any]] = []
    for block in _collect_referenced_data_pointer_table_target_blocks(rom, tables):
        block_id = int(block["block_id"])
        table_id = int(block["table_id"])
        table_source_addr = int(str(block["table_source_addr"]), 16)
        target_addr = int(str(block["target_addr"]), 16)
        end_addr = int(str(block["end_addr"]), 16)
        payload = _rom_slice(rom, target_addr, end_addr - target_addr)
        stem = (
            "data/referenced_data_pointer_table_targets/"
            f"table_{table_id:03d}_src_{table_source_addr:08X}/"
            f"target_{int(block['target_index']):03d}_{target_addr:08X}"
        )
        metadata = {
            "block_id": block_id,
            "table_id": table_id,
            "table_source_addr": f"0x{table_source_addr:08X}",
            "target_index": int(block["target_index"]),
            "source_addr": f"0x{target_addr:08X}",
            "target_addr": f"0x{target_addr:08X}",
            "end_addr": f"0x{end_addr:08X}",
            "byte_count": len(payload),
            "pointer_indices": list(block["pointer_indices"]),
            "pointer_source_addrs": list(block["pointer_source_addrs"]),
            "pointer_count": int(block["pointer_count"]),
            "data_role": str(block["data_role"]),
            "size_basis": str(block["size_basis"]),
        }
        paths = _write_raw_data_view_assets(
            root,
            entries,
            rom,
            stem=stem,
            payload=payload,
            start_addr=target_addr,
            raw_kind="referenced_data_pointer_table_target_raw",
            u8_kind="referenced_data_pointer_table_target_u8_tsv",
            u16_kind="referenced_data_pointer_table_target_u16le_tsv",
            u32_kind="referenced_data_pointer_table_target_u32le_tsv",
            metadata=metadata,
        )
        target_index.append({
            **metadata,
            **paths,
        })
    _write_json(
        root,
        entries,
        "data/referenced_data_pointer_table_targets.json",
        target_index,
        kind="referenced_data_pointer_table_target_index",
        block_count=len(target_index),
        byte_count=sum(int(item["byte_count"]) for item in target_index),
    )


def _extract_data_assets(root: Path, entries: list[dict[str, Any]], rom: bytes) -> None:
    profile_raw = _profile.extract_gba_rom_profile_table(rom=rom)
    static_city_raw = _runtime_codec.extract_static_city_table(rom=rom)
    scenario_header_raw = _rom_slice(
        rom,
        _assets.GBA_SCENARIO_HEADER_TABLE_OFFSET,
        _assets.GBA_SCENARIO_HEADER_COUNT * _assets.GBA_SCENARIO_HEADER_SIZE,
    )
    global_runtime_template_raw = _rom_slice(
        rom,
        _assets.GBA_GLOBAL_RUNTIME_TEMPLATE_02013500_ADDR,
        _assets.GBA_GLOBAL_RUNTIME_02013500_SIZE,
    )

    _write_bytes(
        root,
        entries,
        _assets.PROFILE_ROM_BANK_PATH,
        profile_raw,
        kind="profile_rom_bank",
        record_count=int(_profile.GBA_PROFILE_ROM_COUNT),
        stride=int(_profile.GBA_PROFILE_STRIDE),
        **_rom_source_metadata(int(_profile.GBA_PROFILE_ROM_BANK_BASE), len(profile_raw)),
    )
    _write_bytes(
        root,
        entries,
        _assets.STATIC_CITY_TABLE_PATH,
        static_city_raw,
        kind="static_city_table",
        record_count=int(_runtime_codec.GBA_STATIC_CITY_COUNT),
        stride=int(_runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE),
        **_rom_source_metadata(int(_runtime_codec.GBA_STATIC_CITY_TABLE_BASE), len(static_city_raw)),
    )
    _write_bytes(
        root,
        entries,
        _assets.SCENARIO_HEADER_TABLE_PATH,
        scenario_header_raw,
        kind="scenario_header_table",
        record_count=int(_assets.GBA_SCENARIO_HEADER_COUNT),
        stride=int(_assets.GBA_SCENARIO_HEADER_SIZE),
        **_rom_source_metadata(int(_assets.GBA_SCENARIO_HEADER_TABLE_OFFSET), len(scenario_header_raw)),
    )
    _write_bytes(
        root,
        entries,
        _assets.GLOBAL_RUNTIME_02013500_TEMPLATE_PATH,
        global_runtime_template_raw,
        kind="global_runtime_02013500_template",
        addr=f"0x{int(_assets.GBA_GLOBAL_RUNTIME_TEMPLATE_02013500_ADDR):08X}",
        **_rom_source_metadata(int(_assets.GBA_GLOBAL_RUNTIME_TEMPLATE_02013500_ADDR), len(global_runtime_template_raw)),
    )
    battle_terrain_cost_raw = _u16_table_bytes(_battle_rom.read_gba_battle_terrain_cost_table(rom))
    _write_bytes(
        root,
        entries,
        _assets.BATTLE_TERRAIN_COST_TABLE_PATH,
        battle_terrain_cost_raw,
        kind="battle_terrain_cost_table",
        record_count=16,
        stride=2,
        **_rom_source_metadata(int(_battle_rom.GBA_BATTLE_TERRAIN_COST_TABLE_ADDR), len(battle_terrain_cost_raw)),
    )
    battle_fixed_deployment_raw = _battle_rom.read_gba_battle_fixed_deployment_template(rom)
    _write_bytes(
        root,
        entries,
        _assets.BATTLE_FIXED_DEPLOYMENT_TEMPLATE_PATH,
        battle_fixed_deployment_raw,
        kind="battle_fixed_deployment_template",
        cell_count=int(_battle_rom.GBA_BATTLE_GRID_CELL_COUNT),
        **_rom_source_metadata(int(_battle_rom.GBA_BATTLE_DEPLOYMENT_TEMPLATE_ADDR), len(battle_fixed_deployment_raw)),
    )
    battle_non_naval_mirror_raw = _u16_table_bytes(_battle_rom.read_gba_battle_non_naval_mirror_template(rom))
    _write_bytes(
        root,
        entries,
        _assets.BATTLE_NON_NAVAL_MIRROR_TEMPLATE_PATH,
        battle_non_naval_mirror_raw,
        kind="battle_non_naval_mirror_template",
        record_count=6,
        stride=2,
        **_rom_source_metadata(int(_battle_rom.GBA_BATTLE_NON_NAVAL_MIRROR_TEMPLATE_ADDR), len(battle_non_naval_mirror_raw)),
    )
    battle_offset_count = _battle_resource_count()
    terrain_offset_count = max(
        int(_battle_rom.GBA_BATTLE_VISUAL_RESOURCE_DIRECT_INDEX_BASE + _battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT),
        int(_battle_rom.GBA_BATTLE_VISUAL_RESOURCE_COMPACT_INDEX_BASE + _battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT),
    )
    _write_bytes(
        root,
        entries,
        _assets.BATTLE_RESOURCE_OFFSETS_PATH,
        _u32_table_bytes(_battle_rom.gba_battle_resource_offset(i, rom) for i in range(battle_offset_count)),
        kind="battle_resource_offset_table",
        table_addr=f"0x{int(_battle_rom.GBA_BATTLE_RESOURCE_TABLE_ADDR):08X}",
        record_count=battle_offset_count,
        stride=4,
    )
    _write_bytes(
        root,
        entries,
        _assets.BATTLE_TERRAIN_RESOURCE_OFFSETS_PATH,
        _u32_table_bytes(_battle_rom.gba_battle_terrain_resource_offset(i, rom) for i in range(terrain_offset_count)),
        kind="battle_terrain_resource_offset_table",
        table_addr=f"0x{int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR):08X}",
        record_count=terrain_offset_count,
        stride=4,
    )
    search_start = _rom_file_offset(int(_assignment_reports.GBA_SEARCH_AREA_CITY_TABLE_ADDR))
    search_size = int(_assignment_reports.GBA_SEARCH_AREA_COUNT) * int(_assignment_reports.GBA_SEARCH_AREA_ROW_STRIDE)
    _write_bytes(
        root,
        entries,
        _assets.SEARCH_AREA_CITY_TABLE_PATH,
        rom[search_start:search_start + search_size],
        kind="search_area_city_table",
        record_count=int(_assignment_reports.GBA_SEARCH_AREA_COUNT),
        stride=int(_assignment_reports.GBA_SEARCH_AREA_ROW_STRIDE),
        **_rom_source_metadata(int(_assignment_reports.GBA_SEARCH_AREA_CITY_TABLE_ADDR), search_size),
    )

    profile_names = []
    for idx in range(int(_profile.GBA_PROFILE_ROM_COUNT)):
        rec = profile_raw[idx * int(_profile.GBA_PROFILE_STRIDE):(idx + 1) * int(_profile.GBA_PROFILE_STRIDE)]
        decoded = _profile.decode_gba_profile_record(rec, profile_index=idx)
        profile_names.append({
            "profile_index": idx,
            "name": decoded.get("profile_name", ""),
            "reading": decoded.get("profile_reading", ""),
            "profile_family_id": decoded.get("profile_family_id", 0),
            "profile_personality_byte": decoded.get("profile_personality_byte", 0),
            "profile_hidden_traits_word": decoded.get("profile_hidden_traits_word", 0),
            "leadership": decoded.get("leadership", 0),
            "martial": decoded.get("martial", 0),
            "intelligence": decoded.get("intelligence", 0),
            "politics": decoded.get("politics", 0),
            "charm": decoded.get("charm", 0),
        })
    _write_json(root, entries, "data/profile_names.json", profile_names, kind="profile_name_index", record_count=len(profile_names))
    _write_tsv_dicts(
        root,
        entries,
        "data/profile_names.tsv",
        profile_names,
        (
            "profile_index", "name", "reading", "profile_family_id", "profile_personality_byte",
            "profile_hidden_traits_word", "leadership", "martial", "intelligence", "politics", "charm",
        ),
        kind="profile_name_index_tsv",
    )

    city_decoded = _static_reg.decode_gba_static_city_table(static_city_raw)
    _write_json(root, entries, "data/static_city_table.json", city_decoded, kind="static_city_table_decoded", record_count=len(city_decoded))
    _write_tsv_dicts(
        root,
        entries,
        "data/static_city_table.tsv",
        city_decoded,
        ("city_id", "name", "neighbors", "neighbor_count", "x", "y", "trade_flags", "name_raw_hex", "tail_1d_1f_hex"),
        kind="static_city_table_tsv",
    )
    header_decoded = _static_reg.decode_gba_scenario_header_table(scenario_header_raw)
    _write_json(root, entries, "data/scenario_headers.json", header_decoded, kind="scenario_header_decoded", record_count=len(header_decoded))
    _write_tsv_dicts(
        root,
        entries,
        "data/scenario_headers.tsv",
        header_decoded,
        ("scenario_id", "year", "first_16_halfwords", "raw_head_hex", "header_sha256"),
        kind="scenario_header_tsv",
    )

    terrain_cost_rows = [
        {"terrain_code": idx, "cost_dec": int(value), "cost_hex": f"0x{int(value) & 0xFFFF:04X}"}
        for idx, value in enumerate(_battle_rom.read_gba_battle_terrain_cost_table(rom))
    ]
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_terrain_cost_table.tsv",
        terrain_cost_rows,
        ("terrain_code", "cost_dec", "cost_hex"),
        kind="battle_terrain_cost_table_tsv",
    )
    deployment = _battle_rom.read_gba_battle_fixed_deployment_template(rom)
    deployment_rows = [
        {"y": idx // int(_battle_rom.GBA_BATTLE_GRID_WIDTH), "x": idx % int(_battle_rom.GBA_BATTLE_GRID_WIDTH), "cell_index": idx, "value": int(value)}
        for idx, value in enumerate(deployment)
    ]
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_fixed_deployment_template.tsv",
        deployment_rows,
        ("cell_index", "x", "y", "value"),
        kind="battle_fixed_deployment_template_tsv",
    )
    non_naval_rows = [
        {"index": idx, "value_dec": int(value), "value_hex": f"0x{int(value) & 0xFFFF:04X}"}
        for idx, value in enumerate(_battle_rom.read_gba_battle_non_naval_mirror_template(rom))
    ]
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_non_naval_mirror_template.tsv",
        non_naval_rows,
        ("index", "value_dec", "value_hex"),
        kind="battle_non_naval_mirror_template_tsv",
    )
    battle_offset_rows = [
        {"resource_index": idx, "offset_dec": _battle_rom.gba_battle_resource_offset(idx, rom), "offset_hex": f"0x{_battle_rom.gba_battle_resource_offset(idx, rom):06X}"}
        for idx in range(battle_offset_count)
    ]
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_resource_offsets.tsv",
        battle_offset_rows,
        ("resource_index", "offset_dec", "offset_hex"),
        kind="battle_resource_offset_table_tsv",
    )
    template_summary_rows: list[dict[str, Any]] = []
    template_byte_rows: list[dict[str, Any]] = []
    for spec in GBA_BATTLE_TEMPLATE_RESOURCE_SPECS:
        resource_index = int(spec["resource_index"])
        payload = _battle_rom.decompress_battle_resource_exact(resource_index, rom, is_offset=False)
        expected_size = int(spec["decompressed_size"])
        if len(payload) != expected_size:
            raise ValueError(
                f"battle template resource 0x{resource_index:02X} size mismatch: "
                f"0x{len(payload):X} != 0x{expected_size:X}"
            )
        resource_offset = _battle_rom.gba_battle_resource_offset(resource_index, rom)
        compressed_size = _battle_rom.battle_resource_compressed_stream_size_by_offset(resource_offset, rom)
        compressed_addr = int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) + int(resource_offset)
        template_summary_rows.append({
            "resource_index": resource_index,
            "resource_index_hex": f"0x{resource_index:02X}",
            "role": str(spec["role"]),
            "selector_surface": str(spec["selector_surface"]),
            "resource_offset_hex": f"0x{int(resource_offset):06X}",
            "compressed_addr": f"0x{compressed_addr:08X}",
            "compressed_size": int(compressed_size),
            "decompressed_size": len(payload),
            "sha256_hex": sha256(payload).hexdigest(),
            "head16_hex": payload[:16].hex().upper(),
            "tail16_hex": payload[-16:].hex().upper(),
        })
        for byte_offset, value in enumerate(payload):
            template_byte_rows.append({
                "resource_index": resource_index,
                "resource_index_hex": f"0x{resource_index:02X}",
                "role": str(spec["role"]),
                "resource_offset_hex": f"0x{int(resource_offset):06X}",
                "byte_offset_hex": f"0x{byte_offset:04X}",
                "byte_offset_dec": byte_offset,
                "value_dec": int(value),
                "value_hex": f"0x{int(value):02X}",
                "low_nibble": int(value) & 0x0F,
                "high_nibble": (int(value) >> 4) & 0x0F,
            })
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_template_payload_summary.tsv",
        template_summary_rows,
        (
            "resource_index", "resource_index_hex", "role", "selector_surface",
            "resource_offset_hex", "compressed_addr", "compressed_size",
            "decompressed_size", "sha256_hex", "head16_hex", "tail16_hex",
        ),
        kind="battle_template_payload_summary_tsv",
        resource_count=len(template_summary_rows),
        selector_addr="0x080474BC",
    )
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_template_payload_bytes.tsv",
        template_byte_rows,
        (
            "resource_index", "resource_index_hex", "role", "resource_offset_hex",
            "byte_offset_hex", "byte_offset_dec", "value_dec", "value_hex",
            "low_nibble", "high_nibble",
        ),
        kind="battle_template_payload_bytes_tsv",
        resource_count=len(template_summary_rows),
        byte_count=len(template_byte_rows),
        selector_addr="0x080474BC",
    )
    terrain_offset_rows = [
        {"resource_index": idx, "offset_dec": _battle_rom.gba_battle_terrain_resource_offset(idx, rom), "offset_hex": f"0x{_battle_rom.gba_battle_terrain_resource_offset(idx, rom):06X}"}
        for idx in range(terrain_offset_count)
    ]
    _write_tsv_dicts(
        root,
        entries,
        "data/battle_terrain_resource_offsets.tsv",
        terrain_offset_rows,
        ("resource_index", "offset_dec", "offset_hex"),
        kind="battle_terrain_resource_offset_table_tsv",
    )
    city_name_by_id = {int(item.get("city_id", -1)): str(item.get("name", "")) for item in city_decoded}
    search_area_rows = []
    for area_id, row in enumerate(_assignment_reports.read_gba_search_area_city_choices(rom)):
        item: dict[str, Any] = {"area_id": area_id}
        for slot_id, city_id in enumerate(row):
            item[f"slot_{slot_id}_city_id"] = int(city_id)
            item[f"slot_{slot_id}_city_name"] = city_name_by_id.get(int(city_id), "")
        search_area_rows.append(item)
    search_area_columns = ["area_id"]
    for slot_id in range(7):
        search_area_columns.extend((f"slot_{slot_id}_city_id", f"slot_{slot_id}_city_name"))
    _write_tsv_dicts(
        root,
        entries,
        "data/search_area_city_table.tsv",
        search_area_rows,
        search_area_columns,
        kind="search_area_city_table_tsv",
    )

    for sid in range(int(_runtime.GBA_SCENARIO_COUNT)):
        city_table = _runtime.extract_gba_scenario_city_init_table(sid, rom=rom)
        force_table = _force_runtime.extract_gba_scenario_force_init_table(sid, rom=rom)
        officer_runtime_a_table = _officer_runtime.extract_gba_scenario_officer_runtime_a_table(sid, rom=rom)
        city_table_offset = int(_runtime.GBA_SCENARIO_CITY_INIT_TABLE_OFFSET) + sid * int(_runtime.GBA_CITY_RUNTIME_COUNT) * int(_runtime.GBA_CITY_RUNTIME_STRIDE)
        force_table_offset = int(_force_runtime.gba_scenario_force_init_table_offset(sid, rom=rom))
        officer_runtime_a_offset = int(_officer_runtime.GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET) + sid * int(_officer_runtime.GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE)
        _write_bytes(
            root,
            entries,
            _assets.SCENARIO_CITY_INIT_TEMPLATE.format(scenario_id=sid),
            city_table,
            kind="scenario_city_init_table",
            scenario_id=sid,
            record_count=int(_runtime.GBA_CITY_RUNTIME_COUNT),
            stride=int(_runtime.GBA_CITY_RUNTIME_STRIDE),
            **_rom_source_metadata(city_table_offset, len(city_table)),
        )
        _write_bytes(
            root,
            entries,
            _assets.SCENARIO_FORCE_INIT_TEMPLATE.format(scenario_id=sid),
            force_table,
            kind="scenario_force_init_table",
            scenario_id=sid,
            record_count=int(_force_runtime.GBA_FORCE_RUNTIME_COUNT),
            stride=int(_force_runtime.GBA_FORCE_RUNTIME_STRIDE),
            **_rom_source_metadata(force_table_offset, len(force_table)),
        )
        _write_bytes(
            root,
            entries,
            _assets.SCENARIO_OFFICER_RUNTIME_A_TEMPLATE.format(scenario_id=sid),
            officer_runtime_a_table,
            kind="scenario_officer_runtime_a_table",
            scenario_id=sid,
            record_count=int(_officer_runtime.GBA_OFFICER_RUNTIME_COUNT),
            stride=int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE),
            **_rom_source_metadata(officer_runtime_a_offset, len(officer_runtime_a_table)),
        )
        scenario_decoded = _decode_scenario_initial_state(
            scenario_id=sid,
            city_table=city_table,
            force_table=force_table,
            officer_runtime_a_table=officer_runtime_a_table,
            static_cities=city_decoded,
            profile_names=profile_names,
        )
        _write_json(root, entries, f"data/scenarios/scenario_{sid}_cities.json", scenario_decoded["cities"], kind="scenario_city_init_decoded", scenario_id=sid, record_count=len(scenario_decoded["cities"]))
        _write_json(root, entries, f"data/scenarios/scenario_{sid}_forces.json", scenario_decoded["forces"], kind="scenario_force_init_decoded", scenario_id=sid, record_count=len(scenario_decoded["forces"]))
        _write_json(root, entries, f"data/scenarios/scenario_{sid}_officers.json", scenario_decoded["officers"], kind="scenario_officer_runtime_a_decoded", scenario_id=sid, record_count=len(scenario_decoded["officers"]))
        _write_json(root, entries, f"data/scenarios/scenario_{sid}_summary.json", scenario_decoded["summary"], kind="scenario_initial_state_summary", scenario_id=sid)
        _write_tsv_dicts(
            root,
            entries,
            f"data/scenarios/scenario_{sid}_cities.tsv",
            scenario_decoded["cities"],
            (
                "city_id", "city_name", "force_id_decoded", "population", "gold", "food", "draft_pool",
                "development", "flood_control", "commerce", "tech", "loyalty_people", "crossbows",
                "strong_crossbows", "horses", "catapults", "battering_rams", "stationed_officer_ids",
                "stationed_officer_names", "next_owned_city_id_decoded", "next_owned_city_name",
                "head_owned_officer_id_decoded",
            ),
            kind="scenario_city_init_tsv",
            scenario_id=sid,
        )
        _write_tsv_dicts(
            root,
            entries,
            f"data/scenarios/scenario_{sid}_forces.tsv",
            scenario_decoded["forces"],
            (
                "force_slot", "active", "head_officer_id_decoded", "head_officer_name",
                "head_city_id_decoded", "head_city_name", "owned_city_ids", "owned_city_names",
                "owned_officer_ids", "owned_officer_names", "target_force_slot", "target_city_id",
                "wandering_pending_city_id", "wandering_pending_city_gold", "wandering_pending_city_food",
            ),
            kind="scenario_force_init_tsv",
            scenario_id=sid,
        )
        _write_tsv_dicts(
            root,
            entries,
            f"data/scenarios/scenario_{sid}_officers.tsv",
            scenario_decoded["officers"],
            (
                "officer_id", "profile_index_decoded", "profile_name", "profile_reading", "force_id",
                "city_id", "city_name", "loyalty", "item_flags", "gba_runtime_a_capability_flags",
                "next_officer_id_decoded",
            ),
            kind="scenario_officer_runtime_a_tsv",
            scenario_id=sid,
        )

    referenced_pointer_tables = _collect_referenced_rom_pointer_tables(rom)
    pointer_table_index: list[dict[str, Any]] = []
    for table in referenced_pointer_tables:
        table_id = int(table["table_id"])
        source_addr = int(str(table["source_addr"]), 16)
        byte_len = int(table["byte_len"])
        stem = f"data/referenced_pointer_tables/table_{table_id:03d}_src_{source_addr:08X}"
        _write_bytes(
            root,
            entries,
            f"{stem}.bin",
            _rom_slice(rom, source_addr, byte_len),
            kind="referenced_rom_pointer_table",
            table_id=table_id,
            source_addr=f"0x{source_addr:08X}",
            pointer_count=int(table["pointer_count"]),
            unique_target_count=int(table["unique_target_count"]),
            stride=4,
        )
        _write_json(
            root,
            entries,
            f"{stem}.json",
            table,
            kind="referenced_rom_pointer_table_json",
            table_id=table_id,
            source_addr=f"0x{source_addr:08X}",
            pointer_count=int(table["pointer_count"]),
            unique_target_count=int(table["unique_target_count"]),
        )
        pointer_table_index.append({
            "table_id": table_id,
            "source_addr": f"0x{source_addr:08X}",
            "pointer_count": int(table["pointer_count"]),
            "unique_target_count": int(table["unique_target_count"]),
            "raw_path": f"{stem}.bin",
            "json_path": f"{stem}.json",
        })
    _write_json(
        root,
        entries,
        "data/referenced_pointer_tables.json",
        pointer_table_index,
        kind="referenced_rom_pointer_table_index_json",
        table_count=len(pointer_table_index),
        pointer_count=sum(int(item["pointer_count"]) for item in pointer_table_index),
    )
    _write_referenced_rom_pointer_table_target_assets(root, entries, rom, referenced_pointer_tables)
    _write_referenced_data_pointer_table_assets(root, entries, rom)
    _write_referenced_data_candidate_assets(root, entries, rom)


def _referenced_text_is_readable(text: str, *, target_addr: int) -> bool:
    stripped = text.strip()
    if len(stripped) < 1:
        return False
    meaningful = 0
    has_non_ascii = False
    has_format_token = False
    for ch in text:
        if ch in "\n\r\t\x1b":
            continue
        if unicodedata.category(ch)[0] == "C":
            return False
        if ord(ch) > 0x7F:
            has_non_ascii = True
        if ch == "%":
            has_format_token = True
        if ord(ch) > 0x7F or ch.isalnum() or ch in "%？。、！・ー()[]/+-_=<>:;":
            meaningful += 1
    if len(stripped) >= 2:
        return meaningful >= 3 or (meaningful >= 2 and (has_non_ascii or has_format_token))
    return int(target_addr) < GBA_REFERENCED_SHORT_TEXT_ADDR_MAX and has_non_ascii and meaningful >= 1


def _tsv_text(value: Any) -> str:
    text = str(value)
    return (
        text.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\x1b", "\\x1B")
    )


def _collect_referenced_cp932_strings(rom: bytes) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    pointer_sources: dict[int, list[int]] = {}
    for source_off in range(0, len(rom) - 3, 4):
        target = _read_u32(rom, source_off)
        if GBA_REFERENCED_TEXT_ADDR_MIN <= target < GBA_REFERENCED_TEXT_ADDR_MAX:
            pointer_sources.setdefault(target, []).append(source_off)

    items: list[dict[str, Any]] = []
    for target_addr in sorted(pointer_sources):
        explicit_text = int(target_addr) in GBA_REFERENCED_TEXT_EXPLICIT_ADDRS
        start = target_addr - base
        if start < 0 or start >= len(rom):
            continue
        stop = rom.find(b"\x00", start, min(len(rom), start + GBA_REFERENCED_TEXT_MAX_BYTES))
        if stop < 0:
            continue
        raw_without_nul = bytes(rom[start:stop])
        if len(raw_without_nul) < 2 and not explicit_text:
            continue
        if len(raw_without_nul) < 4 and target_addr >= GBA_REFERENCED_SHORT_TEXT_ADDR_MAX and not explicit_text:
            continue
        try:
            text = raw_without_nul.decode("cp932")
        except UnicodeDecodeError:
            continue
        if not explicit_text and not _referenced_text_is_readable(text, target_addr=target_addr):
            continue
        source_offsets = tuple(int(v) for v in pointer_sources[target_addr])
        if explicit_text:
            text_role = "explicit_referenced_ascii_literal" if all(ord(ch) < 0x80 for ch in text) else "explicit_referenced_cp932_literal"
        else:
            text_role = "referenced_ascii_string" if all(ord(ch) < 0x80 for ch in text) else "referenced_cp932_string"
        items.append({
            "string_id": len(items),
            "addr": f"0x{target_addr:08X}",
            "offset": f"0x{start:06X}",
            "byte_len": len(raw_without_nul) + 1,
            "encoded_len": len(raw_without_nul),
            "encoding": "cp932",
            "text_role": text_role,
            "text": text,
            "source_count": len(source_offsets),
            "source_offsets": [f"0x{off:06X}" for off in source_offsets[:32]],
            "source_offsets_truncated": len(source_offsets) > 32,
        })
    return items


def _collect_referenced_text_pointer_tables(rom: bytes, referenced_strings: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    by_addr: dict[int, Mapping[str, Any]] = {}
    for item in referenced_strings:
        addr_text = str(item.get("addr", ""))
        if not addr_text.startswith("0x"):
            continue
        by_addr[int(addr_text, 16)] = item

    tables: list[dict[str, Any]] = []
    source_off = 0
    while source_off <= len(rom) - 4:
        target = _read_u32(rom, source_off)
        if target not in by_addr:
            source_off += 4
            continue
        table_start = source_off
        pointers: list[int] = []
        while source_off <= len(rom) - 4:
            target = _read_u32(rom, source_off)
            if target not in by_addr:
                break
            pointers.append(target)
            source_off += 4
        if len(pointers) < 4:
            continue
        entries: list[dict[str, Any]] = []
        for pointer_index, pointer_addr in enumerate(pointers):
            string_item = by_addr[pointer_addr]
            entries.append({
                "pointer_index": pointer_index,
                "string_id": int(string_item.get("string_id", -1)),
                "string_addr": f"0x{pointer_addr:08X}",
                "text": str(string_item.get("text", "")),
            })
        tables.append({
            "table_id": len(tables),
            "source_addr": f"0x{base + table_start:08X}",
            "source_offset": f"0x{table_start:06X}",
            "byte_len": len(pointers) * 4,
            "pointer_count": len(pointers),
            "unique_string_count": len(set(pointers)),
            "entries": entries,
        })
    return tables


def _known_rom_pointer_table_ranges(rom: bytes) -> tuple[tuple[int, int], ...]:
    ranges: list[tuple[int, int]] = [
        (
            GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR,
            GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR + GBA_REFERENCED_4BPP_POINTER_COUNT * 4,
        ),
        (
            GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR,
            GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR + GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT * 4,
        ),
        (
            GBA_CITY_INFO_ASSET_TABLE_ADDR,
            GBA_CITY_INFO_ASSET_TABLE_ADDR + GBA_CITY_INFO_ASSET_POINTER_COUNT * 4,
        ),
        (
            GBA_FACE_RESOURCE_POINTER_TABLE_ADDR,
            GBA_FACE_RESOURCE_POINTER_TABLE_ADDR + GBA_FACE_RESOURCE_COUNT * 4,
        ),
        (
            int(_battle_rom.GBA_BATTLE_RESOURCE_TABLE_ADDR),
            int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR),
        ),
    ]
    for spec in GBA_NATIVE_POINTER_TABLE_SPECS:
        table_addr = int(spec["table_addr"])
        ranges.append((table_addr, table_addr + int(spec["pointer_count"]) * 4))

    referenced_strings = _collect_referenced_cp932_strings(rom)
    for table in _collect_referenced_text_pointer_tables(rom, referenced_strings):
        source_addr = int(str(table["source_addr"]), 16)
        ranges.append((source_addr, source_addr + int(table["byte_len"])))
    return tuple(sorted(ranges))


def _collect_referenced_rom_pointer_tables(rom: bytes) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    all_pointer_targets: set[int] = set()
    for source_off in range(0, len(rom) - 3, 4):
        value = _read_u32(rom, source_off)
        if base <= value < base + len(rom) and value % 4 == 0:
            all_pointer_targets.add(value)

    known_ranges = _known_rom_pointer_table_ranges(rom)
    tables: list[dict[str, Any]] = []
    source_off = _rom_file_offset(GBA_REFERENCED_ROM_POINTER_TABLE_SOURCE_MIN)
    while source_off <= len(rom) - 4:
        value = _read_u32(rom, source_off)
        if not (base <= value < base + len(rom) and value % 4 == 0):
            source_off += 4
            continue
        table_start = source_off
        pointers: list[int] = []
        while source_off <= len(rom) - 4:
            value = _read_u32(rom, source_off)
            if not (base <= value < base + len(rom) and value % 4 == 0):
                break
            pointers.append(value)
            source_off += 4
        source_addr = base + table_start
        byte_len = len(pointers) * 4
        if (
            len(pointers) < GBA_REFERENCED_ROM_POINTER_TABLE_MIN_COUNT
            or source_addr not in all_pointer_targets
            or _range_overlaps_ranges(source_addr, source_addr + byte_len, known_ranges)
        ):
            continue
        entries = [
            {
                "pointer_index": pointer_index,
                "target_addr": f"0x{target_addr:08X}",
                "target_offset": f"0x{target_addr - base:06X}",
            }
            for pointer_index, target_addr in enumerate(pointers)
        ]
        tables.append({
            "table_id": len(tables),
            "source_addr": f"0x{source_addr:08X}",
            "source_offset": f"0x{table_start:06X}",
            "byte_len": byte_len,
            "pointer_count": len(pointers),
            "unique_target_count": len(set(pointers)),
            "entries": entries,
        })
    return tables


def _referenced_4bpp_global_targets(rom: bytes) -> tuple[int, ...]:
    targets: set[int] = set()
    for source_off in range(0, len(rom) - 3, 4):
        value = _read_u32(rom, source_off)
        if value % 4:
            continue
        for lo, hi in GBA_REFERENCED_4BPP_TARGET_RANGES:
            if int(lo) <= value < int(hi):
                targets.add(int(value))
                break
    return tuple(sorted(targets))


def _next_referenced_4bpp_global_target(global_targets: Sequence[int], addr: int) -> int:
    value = int(addr)
    for target in global_targets:
        if int(target) > value:
            return int(target)
    raise ValueError(f"no following referenced 4bpp target after 0x{value:08X}")


def _write_text_window_common_assets(
    root: Path,
    entries: list[dict[str, Any]],
    rel: str,
    window: Any,
    decoded: dict[str, Any],
    raw: bytes,
    *,
    kind_prefix: str = "text_window",
) -> None:
    stem = rel[:-4] if str(rel).endswith(".bin") else str(rel)
    if "text" in decoded:
        text_path = f"{stem}.txt"
        _write_bytes(
            root,
            entries,
            text_path,
            str(decoded["text"]).encode("utf-8"),
            kind="text_window_txt",
            name=str(window.name),
            addr=f"0x{int(window.addr):08X}",
            encoding="utf-8",
            source_encoding="cp932",
            text_kind=str(window.kind),
        )
        decoded["text_path"] = text_path
    elif "values" in decoded:
        table_path = f"{stem}.tsv"
        lines = ["index\tvalue_dec\tvalue_hex"]
        for index, value in enumerate(tuple(decoded["values"])):
            raw = int(value) & 0xFFFF
            lines.append(f"{index}\t{raw}\t0x{raw:04X}")
        _write_bytes(
            root,
            entries,
            table_path,
            ("\n".join(lines) + "\n").encode("utf-8"),
            kind="text_window_u16_tsv",
            name=str(window.name),
            addr=f"0x{int(window.addr):08X}",
            encoding="utf-8",
            value_count=len(tuple(decoded["values"])),
            text_kind=str(window.kind),
        )
        decoded["table_path"] = table_path
    elif str(getattr(window, "decode", "")) == "code_head":
        table_path = f"{stem}.tsv"
        lines = ["index\taddr\toffset\thalfword_dec\thalfword_hex"]
        raw_bytes = bytes(raw)
        for index, offset in enumerate(range(0, len(raw_bytes), 2)):
            chunk = raw_bytes[offset:offset + 2]
            value = int.from_bytes(chunk.ljust(2, b"\x00"), "little")
            lines.append(f"{index}\t0x{int(window.addr) + offset:08X}\t0x{offset:04X}\t{value}\t0x{value:04X}")
        _write_bytes(
            root,
            entries,
            table_path,
            ("\n".join(lines) + "\n").encode("utf-8"),
            kind=f"{kind_prefix}_code_u16_tsv",
            name=str(window.name),
            addr=f"0x{int(window.addr):08X}",
            encoding="utf-8",
            halfword_count=(len(raw_bytes) + 1) // 2,
            text_kind=str(window.kind),
        )
        decoded["table_path"] = table_path
    elif str(getattr(window, "decode", "")) == "raw":
        table_path = f"{stem}.tsv"
        lines = ["offset\taddr\tbyte_dec\tbyte_hex"]
        for offset, value in enumerate(bytes(raw)):
            lines.append(f"0x{offset:04X}\t0x{int(window.addr) + offset:08X}\t{int(value)}\t0x{int(value):02X}")
        _write_bytes(
            root,
            entries,
            table_path,
            ("\n".join(lines) + "\n").encode("utf-8"),
            kind=f"{kind_prefix}_raw_byte_tsv",
            name=str(window.name),
            addr=f"0x{int(window.addr):08X}",
            encoding="utf-8",
            byte_count=len(bytes(raw)),
            text_kind=str(window.kind),
        )
        decoded["table_path"] = table_path


def _extract_text_assets(root: Path, entries: list[dict[str, Any]], rom: bytes) -> None:
    decoded_windows: list[dict[str, Any]] = []
    for window in tuple(_text_reg.TEXT_STRING_WINDOWS) + tuple(_text_reg.TABLE_WINDOWS) + tuple(_text_reg.CODE_WINDOWS):
        raw = _rom_slice(rom, int(window.addr), int(window.size))
        rel = _assets.TEXT_WINDOW_TEMPLATE.format(name=str(window.name))
        decoded = _text_reg.decode_gba_text_message_window(window, raw)
        _write_text_window_common_assets(root, entries, rel, window, decoded, raw)
        decoded_windows.append(decoded)
        _write_bytes(root, entries, rel, raw, kind=str(window.kind), name=str(window.name), addr=f"0x{int(window.addr):08X}", decode=str(window.decode))
    _write_json(root, entries, "text/text_windows.json", decoded_windows, kind="text_window_decoded_index", window_count=len(decoded_windows))

    referenced_strings = _collect_referenced_cp932_strings(rom)
    tsv_lines = ["string_id\taddr\toffset\tbyte_len\tsource_count\ttext_role\ttext"]
    for item in referenced_strings:
        string_id = int(item["string_id"])
        addr = int(str(item["addr"]), 16)
        raw = _rom_slice(rom, addr, int(item["byte_len"]))
        stem = f"text/referenced_strings/string_{string_id:04d}_{addr:08X}"
        _write_bytes(
            root,
            entries,
            f"{stem}.bin",
            raw,
            kind="referenced_text_raw",
            string_id=string_id,
            addr=f"0x{addr:08X}",
            encoding="cp932",
            text_role=str(item["text_role"]),
            source_count=int(item["source_count"]),
        )
        _write_bytes(
            root,
            entries,
            f"{stem}.txt",
            str(item["text"]).encode("utf-8"),
            kind="referenced_text_txt",
            string_id=string_id,
            addr=f"0x{addr:08X}",
            encoding="utf-8",
            source_encoding="cp932",
            text_role=str(item["text_role"]),
            source_count=int(item["source_count"]),
        )
        item["raw_path"] = f"{stem}.bin"
        item["text_path"] = f"{stem}.txt"
        tsv_lines.append(
            "\t".join(
                _tsv_text(item[key])
                for key in ("string_id", "addr", "offset", "byte_len", "source_count", "text_role", "text")
            )
        )
    _write_json(
        root,
        entries,
        "text/referenced_strings.json",
        referenced_strings,
        kind="referenced_text_index_json",
        string_count=len(referenced_strings),
        encoding="cp932",
    )
    _write_bytes(
        root,
        entries,
        "text/referenced_strings.tsv",
        ("\n".join(tsv_lines) + "\n").encode("utf-8"),
        kind="referenced_text_index_tsv",
        string_count=len(referenced_strings),
        encoding="utf-8",
        source_encoding="cp932",
    )

    referenced_tables = _collect_referenced_text_pointer_tables(rom, referenced_strings)
    table_index: list[dict[str, Any]] = []
    for table in referenced_tables:
        table_id = int(table["table_id"])
        source_addr = int(str(table["source_addr"]), 16)
        byte_len = int(table["byte_len"])
        stem = f"text/referenced_string_tables/table_{table_id:03d}_src_{source_addr:08X}"
        _write_bytes(
            root,
            entries,
            f"{stem}.bin",
            _rom_slice(rom, source_addr, byte_len),
            kind="referenced_text_pointer_table",
            table_id=table_id,
            source_addr=f"0x{source_addr:08X}",
            pointer_count=int(table["pointer_count"]),
            unique_string_count=int(table["unique_string_count"]),
            encoding="cp932",
        )
        _write_json(
            root,
            entries,
            f"{stem}.json",
            table,
            kind="referenced_text_pointer_table_json",
            table_id=table_id,
            source_addr=f"0x{source_addr:08X}",
            pointer_count=int(table["pointer_count"]),
            unique_string_count=int(table["unique_string_count"]),
        )
        table_index.append({
            "table_id": table_id,
            "source_addr": f"0x{source_addr:08X}",
            "pointer_count": int(table["pointer_count"]),
            "unique_string_count": int(table["unique_string_count"]),
            "raw_path": f"{stem}.bin",
            "json_path": f"{stem}.json",
        })
    _write_json(
        root,
        entries,
        "text/referenced_string_tables.json",
        table_index,
        kind="referenced_text_pointer_table_index_json",
        table_count=len(table_index),
        pointer_count=sum(int(item["pointer_count"]) for item in table_index),
    )


def _main_text_glyph_code_bytes(code: int) -> bytes:
    raw = int(code) & 0xFFFF
    if raw <= 0xFF:
        return bytes((raw,))
    return bytes(((raw >> 8) & 0xFF, raw & 0xFF))


def _decode_main_text_glyph_code(code: int) -> tuple[str, str]:
    raw = _main_text_glyph_code_bytes(code)
    try:
        status = "cp932_gaiji" if raw in _profile.GBA_CP932_GAIJI else "cp932"
        return _profile.decode_gba_cp932_text(raw), status
    except UnicodeDecodeError:
        return "", "game_specific_undecoded"


def _extract_main_text_glyph_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    glyph_table_size = GBA_MAIN_TEXT_GLYPH_COUNT * GBA_MAIN_TEXT_GLYPH_RECORD_SIZE
    glyph_table_raw = _rom_slice(rom, GBA_MAIN_TEXT_GLYPH_TABLE_ADDR, glyph_table_size)
    code_table_raw = _rom_slice(rom, GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR, GBA_MAIN_TEXT_GLYPH_COUNT * 2)
    if GBA_MAIN_TEXT_GLYPH_TABLE_ADDR + glyph_table_size != GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR:
        raise ValueError("main text glyph table does not end at the traced code table")

    codes = tuple(int.from_bytes(code_table_raw[i * 2:i * 2 + 2], "little") for i in range(GBA_MAIN_TEXT_GLYPH_COUNT))
    if any(codes[i] > codes[i + 1] for i in range(len(codes) - 1)):
        raise ValueError("main text glyph code table is not sorted")

    _write_bytes(
        root,
        entries,
        _assets.MAIN_TEXT_GLYPH_TABLE_PATH,
        glyph_table_raw,
        kind="main_text_glyph_table_4bpp",
        source_addr=f"0x{GBA_MAIN_TEXT_GLYPH_TABLE_ADDR:08X}",
        glyph_count=GBA_MAIN_TEXT_GLYPH_COUNT,
        glyph_record_size=GBA_MAIN_TEXT_GLYPH_RECORD_SIZE,
        bits_per_pixel=4,
    )
    _write_bytes(
        root,
        entries,
        _assets.MAIN_TEXT_GLYPH_CODE_TABLE_PATH,
        code_table_raw,
        kind="main_text_glyph_code_table",
        source_addr=f"0x{GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR:08X}",
        glyph_count=GBA_MAIN_TEXT_GLYPH_COUNT,
        record_size=2,
        encoding="cp932 plus game-specific gaiji",
        sorted=True,
    )

    glyph_records: list[dict[str, Any]] = []
    glyph_images: list[tuple[tuple[int, ...], ...]] = []
    tsv_lines = ["glyph_id\tcode_hex\tbytes_hex\tdecoded_text\tdecode_status\traw_path\tpgm_path\tbmp_path\tpng_path\tx4_pgm_path\tx4_bmp_path\tx4_png_path"]
    for glyph_id, code in enumerate(codes):
        start = glyph_id * GBA_MAIN_TEXT_GLYPH_RECORD_SIZE
        payload = glyph_table_raw[start:start + GBA_MAIN_TEXT_GLYPH_RECORD_SIZE]
        code_bytes = _main_text_glyph_code_bytes(code)
        decoded_text, decode_status = _decode_main_text_glyph_code(code)
        glyph_stem = f"font/main_text_glyphs/glyphs/glyph_{glyph_id:04d}_code_{code:04X}"
        raw_path = f"{glyph_stem}.4bpp.bin"
        _write_bytes(
            root,
            entries,
            raw_path,
            payload,
            kind="main_text_glyph_4bpp",
            glyph_id=glyph_id,
            glyph_code=f"0x{code:04X}",
            glyph_code_bytes=code_bytes.hex().upper(),
            decoded_text=decoded_text,
            decode_status=decode_status,
            source_addr=f"0x{GBA_MAIN_TEXT_GLYPH_TABLE_ADDR + start:08X}",
            bits_per_pixel=4,
            width=8,
            height=8,
        )
        image = _tile_sheet_image_from_4bpp(payload, columns=1)
        glyph_images.append(image)
        _write_palette_image(
            root,
            entries,
            glyph_stem,
            image,
            kind_base="main_text_glyph",
            export_common_formats=export_common_formats,
            glyph_id=glyph_id,
            glyph_code=f"0x{code:04X}",
            glyph_code_bytes=code_bytes.hex().upper(),
            decoded_text=decoded_text,
            decode_status=decode_status,
            width=8,
            height=8,
            bits_per_pixel=4,
            palette_role="4bpp glyph pixel indices; runtime text palette is selected by caller",
        )
        readable_x4_paths = _write_readable_x4_image(
            root,
            entries,
            glyph_stem,
            image,
            kind_base="main_text_glyph",
            export_common_formats=export_common_formats,
            max_value=15,
            glyph_id=glyph_id,
            glyph_code=f"0x{code:04X}",
            glyph_code_bytes=code_bytes.hex().upper(),
            decoded_text=decoded_text,
            decode_status=decode_status,
            width=8,
            height=8,
            bits_per_pixel=4,
            layout_role="main_text_glyph_8x8",
            palette_role="4bpp glyph pixel indices scaled for human inspection; runtime text palette is selected by caller",
        )
        item = {
            "glyph_id": glyph_id,
            "glyph_code": f"0x{code:04X}",
            "glyph_code_bytes": code_bytes.hex().upper(),
            "decoded_text": decoded_text,
            "decode_status": decode_status,
            "source_addr": f"0x{GBA_MAIN_TEXT_GLYPH_TABLE_ADDR + start:08X}",
            "raw_path": raw_path,
            "pgm_path": f"{glyph_stem}.pgm",
            "bmp_path": f"{glyph_stem}.bmp" if export_common_formats else "",
            "png_path": f"{glyph_stem}.png" if export_common_formats else "",
            "readable_x4_paths": readable_x4_paths,
        }
        glyph_records.append(item)
        tsv_lines.append(
            "\t".join(
                _tsv_text(value)
                for value in (
                    glyph_id,
                    f"0x{code:04X}",
                    code_bytes.hex().upper(),
                    decoded_text,
                    decode_status,
                    item["raw_path"],
                    item["pgm_path"],
                    item["bmp_path"],
                    item["png_path"],
                    readable_x4_paths.get("pgm_path", ""),
                    readable_x4_paths.get("bmp_path", ""),
                    readable_x4_paths.get("png_path", ""),
                )
            )
        )

    sheet_columns = GBA_MAIN_TEXT_GLYPH_CONTACT_COLUMNS
    sheet_rows = (GBA_MAIN_TEXT_GLYPH_COUNT + sheet_columns - 1) // sheet_columns
    contact_sheet = _image_contact_sheet(glyph_images, columns=sheet_columns)
    _write_palette_image(
        root,
        entries,
        "font/main_text_glyphs/contact_sheet",
        contact_sheet,
        kind_base="main_text_glyph_contact_sheet",
        export_common_formats=export_common_formats,
        glyph_count=GBA_MAIN_TEXT_GLYPH_COUNT,
        glyph_columns=sheet_columns,
        glyph_rows=sheet_rows,
        glyph_width=8,
        glyph_height=8,
        width=sheet_columns * 8,
        height=sheet_rows * 8,
        scale=1,
        palette_role="4bpp glyph pixel indices; runtime text palette is selected by caller",
    )
    zoom_sheet = _scale_index_image(contact_sheet, scale=GBA_MAIN_TEXT_GLYPH_ZOOM)
    _write_palette_image(
        root,
        entries,
        "font/main_text_glyphs/contact_sheet_x4",
        zoom_sheet,
        kind_base="main_text_glyph_contact_sheet",
        export_common_formats=export_common_formats,
        glyph_count=GBA_MAIN_TEXT_GLYPH_COUNT,
        glyph_columns=sheet_columns,
        glyph_rows=sheet_rows,
        glyph_width=8,
        glyph_height=8,
        width=sheet_columns * 8 * GBA_MAIN_TEXT_GLYPH_ZOOM,
        height=sheet_rows * 8 * GBA_MAIN_TEXT_GLYPH_ZOOM,
        scale=GBA_MAIN_TEXT_GLYPH_ZOOM,
        palette_role="4bpp glyph pixel indices scaled for human inspection",
    )

    index = {
        "glyph_table_addr": f"0x{GBA_MAIN_TEXT_GLYPH_TABLE_ADDR:08X}",
        "glyph_table_path": _assets.MAIN_TEXT_GLYPH_TABLE_PATH,
        "code_table_addr": f"0x{GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR:08X}",
        "code_table_path": _assets.MAIN_TEXT_GLYPH_CODE_TABLE_PATH,
        "glyph_count": GBA_MAIN_TEXT_GLYPH_COUNT,
        "glyph_record_size": GBA_MAIN_TEXT_GLYPH_RECORD_SIZE,
        "bits_per_pixel": 4,
        "glyph_width": 8,
        "glyph_height": 8,
        "code_table_sorted": True,
        "first_code": f"0x{codes[0]:04X}",
        "last_code": f"0x{codes[-1]:04X}",
        "contact_sheet_path": "font/main_text_glyphs/contact_sheet.png" if export_common_formats else "font/main_text_glyphs/contact_sheet.pgm",
        "contact_sheet_x4_path": "font/main_text_glyphs/contact_sheet_x4.png" if export_common_formats else "font/main_text_glyphs/contact_sheet_x4.pgm",
        "glyphs": glyph_records,
    }
    _write_json(
        root,
        entries,
        _assets.MAIN_TEXT_GLYPH_INDEX_PATH,
        index,
        kind="main_text_glyph_index",
        glyph_count=GBA_MAIN_TEXT_GLYPH_COUNT,
        glyph_table_addr=f"0x{GBA_MAIN_TEXT_GLYPH_TABLE_ADDR:08X}",
        code_table_addr=f"0x{GBA_MAIN_TEXT_GLYPH_CODE_TABLE_ADDR:08X}",
    )
    _write_bytes(
        root,
        entries,
        "font/main_text_glyphs/resources.tsv",
        ("\n".join(tsv_lines) + "\n").encode("utf-8"),
        kind="main_text_glyph_index_tsv",
        glyph_count=GBA_MAIN_TEXT_GLYPH_COUNT,
        encoding="utf-8",
        source_encoding="cp932 plus game-specific gaiji",
    )


def _extract_font_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    decoded_windows: list[dict[str, Any]] = []
    for window in tuple(item for item in _text_reg.CODE_WINDOWS if str(item.kind) == "font_glyph_code"):
        raw = _rom_slice(rom, int(window.addr), int(window.size))
        rel = _assets.FONT_WINDOW_TEMPLATE.format(name=str(window.name))
        decoded = _text_reg.decode_gba_text_message_window(window, raw)
        _write_text_window_common_assets(root, entries, rel, window, decoded, raw, kind_prefix="font_window")
        decoded_windows.append(decoded)
        _write_bytes(root, entries, rel, raw, kind=str(window.kind), name=str(window.name), addr=f"0x{int(window.addr):08X}", decode=str(window.decode))
    _write_json(root, entries, "font/font_windows.json", decoded_windows, kind="font_window_decoded_index", window_count=len(decoded_windows))
    _extract_main_text_glyph_assets(root, entries, rom, export_common_formats=export_common_formats)


_GBA_M4A_NATIVE_README = b"""GBA Sangokushi IV native M4A/Sappy sequence exports.

These .m4a files are raw GBA M4A engine song headers or track event streams.
They are not MPEG-4/AAC audio files and are not expected to play in a normal
desktop media player. Keep the original audio/*.bin files for runtime loading.

Playable Standard MIDI exports are written to audio/midi/*.mid when
--common-formats is enabled.
"""

_GBA_AUDIO_README = b"""GBA Sangokushi IV audio exports.

Playable desktop-friendly audio:
- audio/midi/song_XX.mid: Standard MIDI conversions of the GBA M4A/Sappy songs.
- audio/samples/sample_XX_XXXXXXXX.wav: 8-bit mono WAV conversions of DirectSound wave samples.

Native/raw engine data:
- audio/songs/*.bin: raw GBA M4A/Sappy song headers and track event streams.
- audio/m4a_native/*.m4a: the same native song headers and track streams with a native-extension copy; these are not MPEG-4/AAC files and are not expected to play in a normal desktop media player.
- audio/tone_banks/*.bin: raw GBA M4A/Sappy tone bank data.
- audio/samples/*.gba_wave.bin and *.pcm8s.bin: raw GBA wave headers and signed PCM payloads.

Readable indexes:
- audio/song_table.tsv
- audio/samples.tsv
- audio/tone_banks.tsv
- audio/tone_bank_voices.tsv
"""

_GBA_ASSET_PACK_README = b"""GBA Sangokushi IV extracted asset pack.

Common desktop-friendly files:
- graphics/**/*.png and graphics/**/*.bmp: rendered image assets and visual indexes.
- font/**/*.png and font/**/*.bmp: rendered glyph sheets and readable glyph previews.
- audio/midi/*.mid: playable Standard MIDI song conversions.
- audio/samples/*.wav: playable DirectSound sample conversions.
- text/**/*.txt and *.tsv: decoded text windows and indexes.
- data/**/*.tsv and *.json: decoded tables and searchable indexes.

Native/raw files are preserved for runtime parity:
- *.bin, *.4bpp.bin, *.bgr555.bin, *.bgmap.bin, *.gba_wave.bin, *.pcm8s.bin, and *.portrait.bin.

manifest.json records every generated file with size and SHA-256.  Run
gba_asset_full_audit.py for the complete asset gate; it includes common-format
validation, ROM source coverage validation, and the unclassified ROM pointer
scan.  gba_asset_common_format_audit.py can still be used when only the
desktop-friendly file formats need to be checked.
"""

_GBA_DATA_README = b"""GBA Sangokushi IV data exports.

Readable tables:
- data/*.tsv: profile names, static cities, scenario headers, battle tables, and search-area tables.
- data/battle_template_payload_*.tsv: exact battle-template resource byte views for the 0x080474BC selector surface.
- data/scenarios/*.tsv: per-scenario city, force, and officer runtime tables with readable names.
- data/*.json and data/scenarios/*.json: structured indexes and summaries.

Native/raw source data is preserved beside the readable tables when needed.
"""

_GBA_TEXT_README = b"""GBA Sangokushi IV text exports.

Readable text:
- text/**/*.txt: decoded CP932/ASCII text windows and referenced strings.
- text/**/*.tsv: pointer windows, code halfword views, and decoded index tables.
- text/**/*.json: structured decoded indexes.

Raw CP932 bytes are preserved as .bin files for runtime parity.
"""

_GBA_FONT_README = b"""GBA Sangokushi IV font exports.

Readable glyph images:
- font/main_text_glyphs/glyphs/*_x4.png and *_x4.bmp: 4x readable glyph previews.
- font/main_text_glyphs/contact_sheet*.png: full glyph contact sheets.
- font/main_text_glyphs/resources.tsv: glyph id, CP932 code, decoded character, and image paths.

Raw 4bpp glyph data and code windows are preserved for runtime parity.
"""

_GBA_GRAPHICS_README = b"""GBA Sangokushi IV graphics exports.

Readable image formats:
- PNG and BMP files are the desktop-friendly image outputs.
- Files with GBA BGR555 palette metadata use the extracted game palette.
- *_x4.png and *_x4.bmp files are nearest-neighbor readable previews for small sprites, glyphs, and strips.
- contact_sheet*.png files collect many small resources into browseable sheets.

Useful entry points:
- graphics/city_info/resources.json and graphics/city_info/contact_sheet*.png
- graphics/face_portraits/resources.json and graphics/face_portraits/contact_sheet*.png
- graphics/battle_resources/resources.json and graphics/battle_resources/tile_sheets_contact.png
- graphics/battle_backgrounds.json and graphics/battle_backgrounds/contact_sheet_*.png
- graphics/native_display/resources.json

Raw graphics payloads are preserved as .bin/.4bpp.bin/.bgr555.bin files for runtime parity.
"""


def _extract_audio_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    table_size = GBA_AUDIO_SONG_COUNT * GBA_AUDIO_SONG_TABLE_STRIDE
    table_raw = _rom_slice(rom, GBA_AUDIO_SONG_TABLE_OFFSET, table_size)
    _write_bytes(
        root,
        entries,
        _assets.AUDIO_SONG_TABLE_PATH,
        table_raw,
        kind="audio_song_table",
        offset=f"0x{GBA_AUDIO_SONG_TABLE_OFFSET:06X}",
        record_count=GBA_AUDIO_SONG_COUNT,
        stride=GBA_AUDIO_SONG_TABLE_STRIDE,
    )

    song_index: list[dict[str, Any]] = []
    tone_bank_offsets: dict[int, int] = {}
    if export_common_formats:
        _write_bytes(
            root,
            entries,
            "audio/README.txt",
            _GBA_AUDIO_README,
            kind="audio_common_readme",
        )
        _write_bytes(
            root,
            entries,
            "audio/m4a_native/README.txt",
            _GBA_M4A_NATIVE_README,
            kind="audio_gba_m4a_native_readme",
        )
    for song_id in range(GBA_AUDIO_SONG_COUNT):
        entry_off = song_id * GBA_AUDIO_SONG_TABLE_STRIDE
        header_ptr = _read_u32(table_raw, entry_off)
        song_param = _read_u32(table_raw, entry_off + 4)
        header_off = _rom_file_offset(header_ptr)
        if header_off < 0 or header_off + 8 > len(rom):
            raise ValueError(f"audio song {song_id} header pointer out of range: 0x{header_ptr:08X}")
        track_count = int(rom[header_off])
        block_count = int(rom[header_off + 1])
        priority = int(rom[header_off + 2])
        reverb = int(rom[header_off + 3])
        tone_ptr = _read_u32(rom, header_off + 4)
        tone_off = _rom_file_offset(tone_ptr)
        if track_count <= 0 or track_count > 16:
            raise ValueError(f"audio song {song_id} track count out of range: {track_count}")
        header_size = 8 + track_count * 4
        header_raw = _rom_slice(rom, header_off, header_size)
        tone_bank_offsets.setdefault(tone_ptr, tone_off)
        _write_bytes(
            root,
            entries,
            _assets.AUDIO_SONG_HEADER_TEMPLATE.format(song_id=song_id),
            header_raw,
            kind="audio_song_header",
            song_id=song_id,
            header_addr=f"0x{header_ptr:08X}",
            header_offset=f"0x{header_off:06X}",
            track_count=track_count,
            block_count=block_count,
            priority=priority,
            reverb=reverb,
            tone_bank_addr=f"0x{tone_ptr:08X}",
            song_table_param=f"0x{song_param:08X}",
        )
        if export_common_formats:
            _write_bytes(
                root,
                entries,
                f"audio/m4a_native/song_{song_id:02d}_header.m4a",
                header_raw,
                kind="audio_gba_m4a_song_header_native",
                song_id=song_id,
                header_addr=f"0x{header_ptr:08X}",
                track_count=track_count,
                note="raw GBA M4A/Sappy song header, not MPEG-4/AAC",
            )
        tracks: list[dict[str, Any]] = []
        track_addrs: list[int] = []
        for track_id in range(track_count):
            track_ptr = _read_u32(header_raw, 8 + track_id * 4)
            track_addrs.append(track_ptr)
            track_off = _rom_file_offset(track_ptr)
            track_raw = _extract_gba_audio_track(rom, track_off)
            _write_bytes(
                root,
                entries,
                _assets.AUDIO_SONG_TRACK_TEMPLATE.format(song_id=song_id, track_id=track_id),
                track_raw,
                kind="audio_song_track",
                song_id=song_id,
                track_id=track_id,
                track_addr=f"0x{track_ptr:08X}",
                track_offset=f"0x{track_off:06X}",
            )
            if export_common_formats:
                _write_bytes(
                    root,
                    entries,
                    f"audio/m4a_native/song_{song_id:02d}_track_{track_id:02d}.m4a",
                    track_raw,
                    kind="audio_gba_m4a_track_native",
                    song_id=song_id,
                    track_id=track_id,
                    track_addr=f"0x{track_ptr:08X}",
                    note="raw GBA M4A/Sappy track event stream, not MPEG-4/AAC",
                )
            tracks.append({
                "track_id": track_id,
                "track_addr": f"0x{track_ptr:08X}",
                "track_offset": f"0x{track_off:06X}",
                "size": len(track_raw),
                "sha256_hex": sha256(track_raw).hexdigest(),
            })
        midi_summary: dict[str, Any] | None = None
        if export_common_formats:
            midi_raw, midi_summary = _gba_m4a_song_to_midi(rom, song_id=song_id, track_addrs=track_addrs)
            _write_bytes(
                root,
                entries,
                f"audio/midi/song_{song_id:02d}.mid",
                midi_raw,
                kind="audio_midi",
                song_id=song_id,
                source_format="GBA M4A/Sappy sequence",
                midi_format=int(midi_summary["midi_format"]),
                ticks_per_quarter=int(midi_summary["ticks_per_quarter"]),
                track_count=int(midi_summary["track_count"]),
                note_count=int(midi_summary["note_count"]),
                duration_ticks=int(midi_summary["duration_ticks"]),
                loop_expansion_limit=int(midi_summary["loop_expansion_limit"]),
            )
            _write_json(
                root,
                entries,
                f"audio/midi/song_{song_id:02d}.json",
                midi_summary,
                kind="audio_midi_summary",
                song_id=song_id,
                track_count=int(midi_summary["track_count"]),
                note_count=int(midi_summary["note_count"]),
            )
        song_index.append({
            "song_id": song_id,
            "header_addr": f"0x{header_ptr:08X}",
            "header_offset": f"0x{header_off:06X}",
            "song_table_param": f"0x{song_param:08X}",
            "track_count": track_count,
            "block_count": block_count,
            "priority": priority,
            "reverb": reverb,
            "tone_bank_addr": f"0x{tone_ptr:08X}",
            "tone_bank_offset": f"0x{tone_off:06X}",
            "tracks": tracks,
            "midi_path": f"audio/midi/song_{song_id:02d}.mid" if export_common_formats else "",
            "midi_summary_path": f"audio/midi/song_{song_id:02d}.json" if export_common_formats else "",
            "midi_note_count": int(midi_summary["note_count"]) if midi_summary is not None else 0,
            "midi_duration_ticks": int(midi_summary["duration_ticks"]) if midi_summary is not None else 0,
        })

    tone_items = sorted((int(ptr), int(off)) for ptr, off in tone_bank_offsets.items())
    tone_bank_index: list[dict[str, Any]] = []
    sample_refs_by_addr: dict[int, list[dict[str, int]]] = {}
    decoded_tone_entries_by_bank: dict[int, list[dict[str, Any]]] = {}
    for idx, (tone_ptr, tone_off) in enumerate(tone_items):
        next_off = tone_items[idx + 1][1] if idx + 1 < len(tone_items) else GBA_AUDIO_SONG_TABLE_OFFSET
        if next_off <= tone_off:
            raise ValueError(f"audio tone bank {idx} has invalid range")
        tone_raw = _rom_slice(rom, tone_off, next_off - tone_off)
        if len(tone_raw) % GBA_AUDIO_TONE_ENTRY_SIZE:
            raise ValueError(f"audio tone bank {idx} size is not a multiple of 0x{GBA_AUDIO_TONE_ENTRY_SIZE:X}")
        decoded_entries: list[dict[str, Any]] = []
        for voice_id in range(len(tone_raw) // GBA_AUDIO_TONE_ENTRY_SIZE):
            rec_start = voice_id * GBA_AUDIO_TONE_ENTRY_SIZE
            rec = tone_raw[rec_start:rec_start + GBA_AUDIO_TONE_ENTRY_SIZE]
            decoded = _decode_gba_m4a_tone_entry(rec, tone_bank_id=idx, voice_id=voice_id)
            wave_addr = _read_u32(rec, 4)
            if int(decoded["voice_type"]) == 0 and int(_rom_integrity.GBA_ROM_BASE) <= wave_addr < int(_rom_integrity.GBA_ROM_BASE) + len(rom):
                wave = _read_gba_m4a_wave_sample(rom, wave_addr)
                sample_refs_by_addr.setdefault(wave_addr, []).append({"tone_bank_id": idx, "voice_id": voice_id})
                decoded.update({
                    "sample_addr": f"0x{wave_addr:08X}",
                    "sample_rate": int(wave["sample_rate"]),
                    "sample_size": int(wave["sample_size"]),
                    "loop_enabled": bool(wave["loop_enabled"]),
                    "loop_start": int(wave["loop_start"]),
                })
            decoded_entries.append(decoded)
        decoded_tone_entries_by_bank[idx] = decoded_entries
        _write_bytes(
            root,
            entries,
            _assets.AUDIO_TONE_BANK_TEMPLATE.format(tone_bank_id=idx),
            tone_raw,
            kind="audio_tone_bank",
            tone_bank_id=idx,
            tone_bank_addr=f"0x{tone_ptr:08X}",
            tone_bank_offset=f"0x{tone_off:06X}",
        )
        if export_common_formats:
            _write_bytes(
                root,
                entries,
                f"audio/m4a_native/tone_bank_{idx:02d}.bin",
                tone_raw,
                kind="audio_gba_m4a_tone_bank_native",
                tone_bank_id=idx,
                tone_bank_addr=f"0x{tone_ptr:08X}",
            )
        tone_bank_index.append({
            "tone_bank_id": idx,
            "tone_bank_addr": f"0x{tone_ptr:08X}",
            "tone_bank_offset": f"0x{tone_off:06X}",
            "voice_count": len(decoded_entries),
            "raw_path": _assets.AUDIO_TONE_BANK_TEMPLATE.format(tone_bank_id=idx),
            "native_path": f"audio/m4a_native/tone_bank_{idx:02d}.bin" if export_common_formats else "",
            "voices": decoded_entries,
        })

    sample_index: list[dict[str, Any]] = []
    for sample_id, sample_addr in enumerate(sorted(sample_refs_by_addr)):
        wave = _read_gba_m4a_wave_sample(rom, sample_addr)
        refs = list(sample_refs_by_addr[sample_addr])
        sample_stem = f"audio/samples/sample_{sample_id:02d}_{sample_addr:08X}"
        raw_path = f"{sample_stem}.gba_wave.bin"
        pcm_path = f"{sample_stem}.pcm8s.bin"
        metadata = {
            "sample_id": sample_id,
            "sample_addr": f"0x{sample_addr:08X}",
            "wave_type": int(wave["wave_type"]),
            "status": f"0x{int(wave['status']):04X}",
            "loop_enabled": bool(wave["loop_enabled"]),
            "raw_frequency": f"0x{int(wave['raw_frequency']):08X}",
            "sample_rate": int(wave["sample_rate"]),
            "loop_start": int(wave["loop_start"]),
            "sample_size": int(wave["sample_size"]),
            "reference_count": len(refs),
        }
        _write_bytes(root, entries, raw_path, wave["payload"], kind="audio_gba_m4a_wave_sample", **metadata)
        _write_bytes(root, entries, pcm_path, wave["pcm"], kind="audio_pcm8_signed_sample", **metadata)
        wav_path = ""
        if export_common_formats:
            wav_path = f"{sample_stem}.wav"
            _write_bytes(
                root,
                entries,
                wav_path,
                _wav_pcm8_unsigned_bytes(wave["pcm"], sample_rate=int(wave["sample_rate"])),
                kind="audio_wav",
                **metadata,
            )
        sample_info = dict(metadata)
        sample_info.update({
            "raw_path": raw_path,
            "pcm_path": pcm_path,
            "wav_path": wav_path,
            "tone_references": refs,
        })
        _write_json(root, entries, f"{sample_stem}.json", sample_info, kind="audio_sample_summary", sample_id=sample_id, sample_addr=f"0x{sample_addr:08X}")
        sample_index.append(sample_info)

    for sample_info in sample_index:
        for ref in list(sample_info["tone_references"]):
            bank_id = int(ref["tone_bank_id"])
            voice_id = int(ref["voice_id"])
            decoded_tone_entries_by_bank[bank_id][voice_id]["sample_id"] = int(sample_info["sample_id"])
            decoded_tone_entries_by_bank[bank_id][voice_id]["wav_path"] = str(sample_info.get("wav_path", ""))

    _write_json(
        root,
        entries,
        "audio/tone_banks.json",
        tone_bank_index,
        kind="audio_tone_bank_index",
        tone_bank_count=len(tone_bank_index),
        sample_count=len(sample_index),
    )
    _write_tsv_dicts(
        root,
        entries,
        "audio/tone_banks.tsv",
        tone_bank_index,
        (
            "tone_bank_id",
            "tone_bank_addr",
            "tone_bank_offset",
            "voice_count",
            "raw_path",
            "native_path",
        ),
        kind="audio_tone_bank_index_tsv",
    )
    voice_rows: list[dict[str, Any]] = []
    for bank in tone_bank_index:
        for voice in list(bank.get("voices", []) or []):
            voice_rows.append({
                "tone_bank_id": int(voice.get("tone_bank_id", -1)),
                "voice_id": int(voice.get("voice_id", -1)),
                "voice_type": int(voice.get("voice_type", -1)),
                "root_key": int(voice.get("root_key", -1)),
                "length": int(voice.get("length", -1)),
                "pan_sweep": int(voice.get("pan_sweep", -1)),
                "wave_addr": str(voice.get("wave_addr", "")),
                "sample_id": int(voice.get("sample_id", -1)) if "sample_id" in voice else -1,
                "sample_addr": str(voice.get("sample_addr", "")),
                "sample_rate": int(voice.get("sample_rate", 0)),
                "sample_size": int(voice.get("sample_size", 0)),
                "loop_enabled": bool(voice.get("loop_enabled", False)),
                "loop_start": int(voice.get("loop_start", 0)),
                "attack": int(voice.get("attack", -1)),
                "decay": int(voice.get("decay", -1)),
                "sustain": int(voice.get("sustain", -1)),
                "release": int(voice.get("release", -1)),
                "wav_path": str(voice.get("wav_path", "")),
            })
    _write_tsv_dicts(
        root,
        entries,
        "audio/tone_bank_voices.tsv",
        voice_rows,
        (
            "tone_bank_id",
            "voice_id",
            "voice_type",
            "root_key",
            "length",
            "pan_sweep",
            "wave_addr",
            "sample_id",
            "sample_addr",
            "sample_rate",
            "sample_size",
            "loop_enabled",
            "loop_start",
            "attack",
            "decay",
            "sustain",
            "release",
            "wav_path",
        ),
        kind="audio_tone_bank_voice_index_tsv",
    )
    _write_json(
        root,
        entries,
        "audio/samples.json",
        sample_index,
        kind="audio_sample_index",
        sample_count=len(sample_index),
    )
    sample_rows = [
        {
            "sample_id": int(item.get("sample_id", -1)),
            "sample_addr": str(item.get("sample_addr", "")),
            "sample_rate": int(item.get("sample_rate", 0)),
            "sample_size": int(item.get("sample_size", 0)),
            "loop_enabled": bool(item.get("loop_enabled", False)),
            "loop_start": int(item.get("loop_start", 0)),
            "reference_count": int(item.get("reference_count", 0)),
            "raw_path": str(item.get("raw_path", "")),
            "pcm_path": str(item.get("pcm_path", "")),
            "wav_path": str(item.get("wav_path", "")),
            "tone_references": list(item.get("tone_references", []) or []),
        }
        for item in sample_index
    ]
    _write_tsv_dicts(
        root,
        entries,
        "audio/samples.tsv",
        sample_rows,
        (
            "sample_id",
            "sample_addr",
            "sample_rate",
            "sample_size",
            "loop_enabled",
            "loop_start",
            "reference_count",
            "raw_path",
            "pcm_path",
            "wav_path",
            "tone_references",
        ),
        kind="audio_sample_index_tsv",
    )
    _write_json(
        root,
        entries,
        "audio/song_table.json",
        song_index,
        kind="audio_song_index",
        song_count=len(song_index),
        tone_bank_count=len(tone_items),
        sample_count=len(sample_index),
    )
    song_rows = [
        {
            "song_id": int(item.get("song_id", -1)),
            "header_addr": str(item.get("header_addr", "")),
            "header_offset": str(item.get("header_offset", "")),
            "song_table_param": str(item.get("song_table_param", "")),
            "track_count": int(item.get("track_count", 0)),
            "block_count": int(item.get("block_count", 0)),
            "priority": int(item.get("priority", 0)),
            "reverb": int(item.get("reverb", 0)),
            "tone_bank_addr": str(item.get("tone_bank_addr", "")),
            "tone_bank_offset": str(item.get("tone_bank_offset", "")),
            "midi_path": str(item.get("midi_path", "")),
            "midi_summary_path": str(item.get("midi_summary_path", "")),
            "midi_note_count": int(item.get("midi_note_count", 0)),
            "midi_duration_ticks": int(item.get("midi_duration_ticks", 0)),
            "track_paths": [
                _assets.AUDIO_SONG_TRACK_TEMPLATE.format(song_id=int(item.get("song_id", -1)), track_id=int(track.get("track_id", -1)))
                for track in list(item.get("tracks", []) or [])
            ],
        }
        for item in song_index
    ]
    _write_tsv_dicts(
        root,
        entries,
        "audio/song_table.tsv",
        song_rows,
        (
            "song_id",
            "header_addr",
            "header_offset",
            "song_table_param",
            "track_count",
            "block_count",
            "priority",
            "reverb",
            "tone_bank_addr",
            "tone_bank_offset",
            "midi_path",
            "midi_summary_path",
            "midi_note_count",
            "midi_duration_ticks",
            "track_paths",
        ),
        kind="audio_song_index_tsv",
    )


def _extract_face_portrait_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    code_table = _rom_slice(rom, GBA_FACE_CODE_TABLE_ADDR, GBA_FACE_RESOURCE_COUNT * 2)
    pointer_table = _rom_slice(rom, GBA_FACE_RESOURCE_POINTER_TABLE_ADDR, GBA_FACE_RESOURCE_COUNT * 4)
    _write_bytes(
        root,
        entries,
        _assets.FACE_CODE_TABLE_PATH,
        code_table,
        kind="face_code_table",
        table_addr=f"0x{GBA_FACE_CODE_TABLE_ADDR:08X}",
        record_count=GBA_FACE_RESOURCE_COUNT,
        stride=2,
    )
    _write_bytes(
        root,
        entries,
        _assets.FACE_RESOURCE_POINTER_TABLE_PATH,
        pointer_table,
        kind="face_resource_pointer_table",
        table_addr=f"0x{GBA_FACE_RESOURCE_POINTER_TABLE_ADDR:08X}",
        record_count=GBA_FACE_RESOURCE_COUNT,
        stride=4,
    )

    index: list[dict[str, Any]] = []
    contact_images: list[tuple[tuple[tuple[int, int, int], ...], ...]] = []
    code_counts: dict[int, int] = {}
    for face_index in range(GBA_FACE_RESOURCE_COUNT):
        face_code = _read_u16(code_table, face_index * 2)
        code_counts[face_code] = code_counts.get(face_code, 0) + 1
        resource_addr = _read_u32(pointer_table, face_index * 4)
        payload = _rom_slice(rom, resource_addr, GBA_FACE_RESOURCE_BLOCK_SIZE)
        palette = tuple(_read_u16(payload, i * 2) for i in range(GBA_FACE_PALETTE_SIZE // 2))
        tile_payload = payload[GBA_FACE_PALETTE_SIZE:]
        if len(tile_payload) != GBA_FACE_TILE_COUNT * int(_battle_rom.GBA_4BPP_TILE_BYTES):
            raise ValueError(f"face portrait {face_index} tile payload has invalid size")

        raw_path = _assets.FACE_RESOURCE_TEMPLATE.format(face_index=face_index)
        _write_bytes(
            root,
            entries,
            raw_path,
            payload,
            kind="face_portrait_resource",
            face_index=face_index,
            face_code=face_code,
            face_code_hex=f"0x{face_code:04X}",
            resource_addr=f"0x{resource_addr:08X}",
            block_size=GBA_FACE_RESOURCE_BLOCK_SIZE,
        )
        tiles_path = f"graphics/face_portraits/tiles/face_{face_index:03d}.4bpp.bin"
        _write_bytes(
            root,
            entries,
            tiles_path,
            tile_payload,
            kind="face_portrait_tiles_4bpp",
            face_index=face_index,
            face_code=face_code,
            face_code_hex=f"0x{face_code:04X}",
            resource_addr=f"0x{resource_addr + GBA_FACE_PALETTE_SIZE:08X}",
            tile_count=GBA_FACE_TILE_COUNT,
        )

        palette_role = f"face_portrait_{face_index:03d}_native_palette"
        palette_stem = f"graphics/face_portraits/palettes/face_{face_index:03d}"
        _write_bgr555_palette(
            root,
            entries,
            palette_stem,
            palette,
            palette_addr=resource_addr,
            role=palette_role,
            kind="face_portrait_palette",
            export_common_formats=export_common_formats,
        )

        tiles = _battle_rom.decode_gba_4bpp_tiles(tile_payload, tile_count=GBA_FACE_TILE_COUNT)
        image = _battle_rom.stitch_gba_4bpp_tile_grid(
            tiles,
            tile_width=GBA_FACE_TILE_COLUMNS,
            tile_height=GBA_FACE_TILE_ROWS,
        )
        contact_images.append(_indexed_image_to_rgb(image, palette, transparent_index=0))
        image_stem = f"graphics/face_portraits/images/face_{face_index:03d}"
        _write_palette_image(
            root,
            entries,
            image_stem,
            image,
            kind_base="face_portrait",
            export_common_formats=export_common_formats,
            palette_bgr555=palette,
            palette_addr=resource_addr,
            palette_role=palette_role,
            transparent_index=0,
            face_index=face_index,
            face_code=face_code,
            face_code_hex=f"0x{face_code:04X}",
            resource_addr=f"0x{resource_addr:08X}",
            tile_count=GBA_FACE_TILE_COUNT,
            tile_columns=GBA_FACE_TILE_COLUMNS,
            tile_rows=GBA_FACE_TILE_ROWS,
            width=GBA_FACE_TILE_COLUMNS * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            height=GBA_FACE_TILE_ROWS * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
        )
        readable_x4_paths: dict[str, Any] = {}
        if len({_bgr555_to_rgb(value) for value in palette}) > 1:
            readable_x4_paths = _write_readable_x4_image(
                root,
                entries,
                image_stem,
                image,
                kind_base="face_portrait",
                export_common_formats=export_common_formats,
                palette_bgr555=palette,
                palette_addr=resource_addr,
                palette_role=f"{palette_role}_scaled_for_inspection",
                transparent_index=0,
                face_index=face_index,
                face_code=face_code,
                face_code_hex=f"0x{face_code:04X}",
                resource_addr=f"0x{resource_addr:08X}",
                tile_count=GBA_FACE_TILE_COUNT,
                tile_columns=GBA_FACE_TILE_COLUMNS,
                tile_rows=GBA_FACE_TILE_ROWS,
                width=GBA_FACE_TILE_COLUMNS * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                height=GBA_FACE_TILE_ROWS * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                layout_role="face_portrait_native_5x6_tiles",
            )
        index.append({
            "face_index": face_index,
            "face_code": face_code,
            "face_code_hex": f"0x{face_code:04X}",
            "resource_addr": f"0x{resource_addr:08X}",
            "path": raw_path,
            "tiles_path": tiles_path,
            "palette_path": f"{palette_stem}.bgr555.bin",
            "palette_json_path": f"{palette_stem}.json",
            "image_pgm_path": f"{image_stem}.pgm",
            "image_bmp_path": f"{image_stem}.bmp" if export_common_formats else "",
            "image_png_path": f"{image_stem}.png" if export_common_formats else "",
            "image_x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
            "image_x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
            "image_x4_png_path": str(readable_x4_paths.get("png_path", "")),
            "sha256_hex": sha256(payload).hexdigest(),
        })

    duplicate_codes = [
        {"face_code": code, "face_code_hex": f"0x{code:04X}", "count": count}
        for code, count in sorted(code_counts.items())
        if count > 1
    ]
    contact_columns = 32
    contact_rows = (GBA_FACE_RESOURCE_COUNT + contact_columns - 1) // contact_columns
    contact_sheet_paths: dict[str, str] = {}
    if export_common_formats:
        contact_sheet = _rgb_image_contact_sheet(contact_images, columns=contact_columns)
        contact_stem = "graphics/face_portraits/contact_sheet"
        contact_metadata = {
            "face_count": GBA_FACE_RESOURCE_COUNT,
            "face_columns": contact_columns,
            "face_rows": contact_rows,
            "face_width": GBA_FACE_TILE_COLUMNS * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            "face_height": GBA_FACE_TILE_ROWS * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            "width": len(contact_sheet[0]),
            "height": len(contact_sheet),
            "palette_color_format": "RGB888 rendered from each face portrait's own GBA BGR555 palette",
            "palette_role": "per-face native BGR555 palettes pre-rendered into truecolor contact sheet",
            "layout_role": "face_portrait_contact_sheet_native_palette_per_face",
            "contact_sheet_order": "face_index row-major, 32 columns",
        }
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.bmp",
            _rgb_bmp_bytes(contact_sheet),
            kind="face_portrait_contact_sheet_bmp",
            **contact_metadata,
        )
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.png",
            _rgb_png_bytes(contact_sheet),
            kind="face_portrait_contact_sheet_png",
            **contact_metadata,
        )
        contact_sheet_paths.update({
            "contact_sheet_bmp_path": f"{contact_stem}.bmp",
            "contact_sheet_png_path": f"{contact_stem}.png",
        })
        contact_scale = 2
        zoom_sheet = _scale_rgb_image(contact_sheet, scale=contact_scale)
        zoom_stem = "graphics/face_portraits/contact_sheet_x2"
        zoom_metadata = dict(contact_metadata)
        zoom_metadata.update({
            "width": len(zoom_sheet[0]),
            "height": len(zoom_sheet),
            "scale": contact_scale,
        })
        _write_bytes(
            root,
            entries,
            f"{zoom_stem}.bmp",
            _rgb_bmp_bytes(zoom_sheet),
            kind="face_portrait_contact_sheet_bmp",
            **zoom_metadata,
        )
        _write_bytes(
            root,
            entries,
            f"{zoom_stem}.png",
            _rgb_png_bytes(zoom_sheet),
            kind="face_portrait_contact_sheet_png",
            **zoom_metadata,
        )
        contact_sheet_paths.update({
            "contact_sheet_x2_bmp_path": f"{zoom_stem}.bmp",
            "contact_sheet_x2_png_path": f"{zoom_stem}.png",
        })
    _write_json(
        root,
        entries,
        "graphics/face_portraits/resources.json",
        {
            "code_table_addr": f"0x{GBA_FACE_CODE_TABLE_ADDR:08X}",
            "resource_pointer_table_addr": f"0x{GBA_FACE_RESOURCE_POINTER_TABLE_ADDR:08X}",
            "resource_count": GBA_FACE_RESOURCE_COUNT,
            "block_size": GBA_FACE_RESOURCE_BLOCK_SIZE,
            "block_layout": {
                "palette_offset": 0,
                "palette_size": GBA_FACE_PALETTE_SIZE,
                "palette_color_format": "GBA BGR555",
                "tile_data_offset": GBA_FACE_PALETTE_SIZE,
                "tile_count": GBA_FACE_TILE_COUNT,
                "tile_format": "GBA 4bpp tiled",
                "tile_columns": GBA_FACE_TILE_COLUMNS,
                "tile_rows": GBA_FACE_TILE_ROWS,
                "pixel_width": GBA_FACE_TILE_COLUMNS * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                "pixel_height": GBA_FACE_TILE_ROWS * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            },
            "loader": {
                "face_code_binary_search_function": "0x0806F8EC",
                "face_resource_load_function": "0x0806F9A4",
                "display_cache_function": "0x0806FA08",
                "copied_block_size": f"0x{GBA_FACE_RESOURCE_BLOCK_SIZE:X}",
                "runtime_buffer": "0x020101BA",
            },
            "contact_sheet": {
                "face_columns": contact_columns,
                "face_rows": contact_rows,
                "face_width": GBA_FACE_TILE_COLUMNS * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                "face_height": GBA_FACE_TILE_ROWS * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                "contact_sheet_order": "face_index row-major, 32 columns",
                **contact_sheet_paths,
            },
            "duplicate_face_codes": duplicate_codes,
            "resources": index,
        },
        kind="face_portrait_index",
        resource_count=len(index),
        duplicate_code_count=len(duplicate_codes),
    )


def _extract_city_info_graphics_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    pointer_table = _rom_slice(rom, GBA_CITY_INFO_ASSET_TABLE_ADDR, GBA_CITY_INFO_ASSET_POINTER_COUNT * 4)
    pointers = [_read_u32(pointer_table, i * 4) for i in range(GBA_CITY_INFO_ASSET_POINTER_COUNT)]
    _write_bytes(
        root,
        entries,
        "graphics/city_info/pointer_table.bin",
        pointer_table,
        kind="city_info_pointer_table",
        table_addr=f"0x{GBA_CITY_INFO_ASSET_TABLE_ADDR:08X}",
        pointer_count=GBA_CITY_INFO_ASSET_POINTER_COUNT,
        resource_count=GBA_CITY_INFO_ASSET_POINTER_COUNT,
        stride=4,
    )
    city_palettes: list[dict[str, Any]] = []
    for palette_id in range(GBA_CITY_INFO_PALETTE_COUNT):
        palette_addr = GBA_CITY_INFO_PALETTE_TABLE_ADDR + palette_id * 0x20
        palette = _read_bgr555_palette(rom, palette_addr)
        role = f"city_info_native_palette_{palette_id}"
        stem = f"graphics/city_info/palettes/palette_{palette_id:02d}"
        _write_bgr555_palette(
            root,
            entries,
            stem,
            palette,
            palette_addr=palette_addr,
            role=role,
            kind="city_info_palette",
            export_common_formats=export_common_formats,
        )
        city_palettes.append({
            "palette_id": palette_id,
            "palette_addr": f"0x{palette_addr:08X}",
            "role": role,
            "bgr555": palette,
            "path": f"{stem}.bgr555.bin",
            "json_path": f"{stem}.json",
        })

    resource_index: list[dict[str, Any]] = []
    contact_images_by_slot: dict[tuple[int, int], tuple[tuple[tuple[int, int, int], ...], ...]] = {}
    contact_slots: list[dict[str, Any]] = []
    table_file_off = _rom_file_offset(GBA_CITY_INFO_ASSET_TABLE_ADDR)
    for resource_id, ptr in enumerate(pointers):
        start = _rom_file_offset(ptr)
        end = _rom_file_offset(pointers[resource_id + 1]) if resource_id + 1 < len(pointers) else table_file_off
        if not (0 <= start < end <= len(rom)):
            raise ValueError(f"city info graphics resource {resource_id} has invalid range 0x{start:X}..0x{end:X}")
        payload = bytes(rom[start:end])
        raw_path = f"graphics/city_info/resources/resource_{resource_id:02d}.4bpp.bin"
        _write_bytes(
            root,
            entries,
            raw_path,
            payload,
            kind="city_info_graphics_4bpp_resource",
            resource_id=resource_id,
            resource_addr=f"0x{int(ptr):08X}",
            tile_count=len(payload) // int(_battle_rom.GBA_4BPP_TILE_BYTES),
        )
        item: dict[str, Any] = {
            "resource_id": resource_id,
            "resource_addr": f"0x{int(ptr):08X}",
            "path": raw_path,
            "size": len(payload),
            "sha256_hex": sha256(payload).hexdigest(),
            "is_4bpp_tile_multiple": bool(len(payload) and len(payload) % int(_battle_rom.GBA_4BPP_TILE_BYTES) == 0),
        }
        if bool(item["is_4bpp_tile_multiple"]):
            tile_count = len(payload) // int(_battle_rom.GBA_4BPP_TILE_BYTES)
            columns = _city_info_tile_columns(resource_id, tile_count)
            layout_metadata = _city_info_layout_metadata(resource_id, tile_count)
            if _city_info_uses_page_16x1_layout(resource_id, tile_count):
                page_images = tuple(
                    (page_id, image)
                    for page_id, image in enumerate(_city_info_page_16x1_images_from_4bpp(payload))
                )
                rows = GBA_CITY_INFO_PAGE_TILE_ROWS
                display_tile_count = GBA_CITY_INFO_PAGE_DISPLAY_TILE_COUNT
            else:
                rows = (tile_count + columns - 1) // columns
                page_images = ((0, _tile_sheet_image_from_4bpp(payload, columns=columns)),)
                display_tile_count = tile_count
            palette_variant_paths: list[dict[str, Any]] = []
            display_pages: list[dict[str, Any]] = []
            for page_id, sheet in page_images:
                page_suffix = f"_page_{page_id:02d}" if len(page_images) > 1 else ""
                sheet_stem = f"graphics/city_info/tile_sheets/resource_{resource_id:02d}{page_suffix}"
                page_metadata = dict(layout_metadata)
                page_metadata.update({
                    "page_id": int(page_id),
                    "resource_tile_count": tile_count,
                    "display_tile_count": display_tile_count,
                })
                _write_palette_image(
                    root,
                    entries,
                    sheet_stem,
                    sheet,
                    kind_base="city_info_tilesheet",
                    export_common_formats=False,
                    resource_id=resource_id,
                    resource_addr=f"0x{int(ptr):08X}",
                    tile_count=display_tile_count,
                    tile_columns=columns,
                    tile_rows=rows,
                    **page_metadata,
                    width=columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    height=rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                )
                contact_slot_id = -1
                if export_common_formats:
                    contact_slot_id = len(contact_slots)
                    contact_slots.append({
                        "slot_id": contact_slot_id,
                        "resource_id": resource_id,
                        "page_id": int(page_id),
                        "tile_columns": columns,
                        "tile_rows": rows,
                        "width": columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                        "height": rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                        "path": f"{sheet_stem}.pgm",
                    })
                page_palette_variant_paths: list[dict[str, Any]] = []
                if export_common_formats:
                    for palette_entry in city_palettes:
                        palette_id = int(palette_entry["palette_id"])
                        palette_addr = int(str(palette_entry["palette_addr"]), 16)
                        palette = tuple(int(v) for v in tuple(palette_entry["bgr555"]))
                        contact_images_by_slot[(palette_id, contact_slot_id)] = _indexed_image_to_rgb(sheet, palette, transparent_index=0)
                        variant_stem = f"{sheet_stem}_palette_{palette_id:02d}"
                        _write_palette_image(
                            root,
                            entries,
                            variant_stem,
                            sheet,
                            kind_base="city_info_tilesheet_palette",
                            export_common_formats=True,
                            palette_bgr555=palette,
                            palette_addr=palette_addr,
                            palette_role=str(palette_entry["role"]),
                            transparent_index=0,
                            write_pgm=False,
                            resource_id=resource_id,
                            resource_addr=f"0x{int(ptr):08X}",
                            palette_id=palette_id,
                            tile_count=display_tile_count,
                            tile_columns=columns,
                            tile_rows=rows,
                            **page_metadata,
                            width=columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                            height=rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                        )
                        variant_x4_paths = _write_readable_x4_image(
                            root,
                            entries,
                            variant_stem,
                            sheet,
                            kind_base="city_info_tilesheet_palette",
                            export_common_formats=True,
                            palette_bgr555=palette,
                            palette_addr=palette_addr,
                            palette_role=f"{palette_entry['role']}_scaled_for_inspection",
                            transparent_index=0,
                            write_pgm=False,
                            resource_id=resource_id,
                            resource_addr=f"0x{int(ptr):08X}",
                            palette_id=palette_id,
                            tile_count=display_tile_count,
                            tile_columns=columns,
                            tile_rows=rows,
                            **page_metadata,
                        )
                        variant_entry = {
                            "page_id": int(page_id),
                            "palette_id": palette_id,
                            "bmp_path": f"{variant_stem}.bmp",
                            "png_path": f"{variant_stem}.png",
                            "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                            "x4_png_path": str(variant_x4_paths.get("png_path", "")),
                        }
                        page_palette_variant_paths.append(variant_entry)
                        palette_variant_paths.append(variant_entry)
                display_pages.append({
                    "page_id": int(page_id),
                    "tile_columns": columns,
                    "tile_rows": rows,
                    "width": columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    "height": rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                    "tile_sheet_pgm_path": f"{sheet_stem}.pgm",
                    "palette_variant_paths": page_palette_variant_paths,
                })
            item.update({
                "tile_count": tile_count,
                "tile_columns": columns,
                "tile_rows": rows,
                "width": columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                "height": rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                **layout_metadata,
                "display_pages": display_pages,
                "display_page_count": len(display_pages),
                "tile_sheet_pgm_path": str(display_pages[0]["tile_sheet_pgm_path"]) if len(display_pages) == 1 else "",
                "palette_variant_paths": palette_variant_paths,
            })
        resource_index.append(item)
    contact_sheet_paths: dict[str, str] = {}
    contact_cell_width = 0
    contact_cell_height = 0
    if export_common_formats:
        contact_images = [
            contact_images_by_slot[(palette_id, int(slot["slot_id"]))]
            for palette_id in range(GBA_CITY_INFO_PALETTE_COUNT)
            for slot in contact_slots
        ]
        cell_width = max(len(image[0]) for image in contact_images)
        cell_height = max(len(image) for image in contact_images)
        contact_cell_width = cell_width
        contact_cell_height = cell_height
        contact_columns = len(contact_slots)
        contact_rows = GBA_CITY_INFO_PALETTE_COUNT
        contact_sheet = _rgb_fixed_cell_contact_sheet(
            contact_images,
            columns=contact_columns,
            cell_width=cell_width,
            cell_height=cell_height,
        )
        contact_stem = "graphics/city_info/contact_sheet"
        contact_metadata = {
            "resource_count": GBA_CITY_INFO_ASSET_POINTER_COUNT,
            "palette_count": GBA_CITY_INFO_PALETTE_COUNT,
            "contact_columns": contact_columns,
            "contact_rows": contact_rows,
            "cell_width": cell_width,
            "cell_height": cell_height,
            "width": len(contact_sheet[0]),
            "height": len(contact_sheet),
            "palette_color_format": "RGB888 rendered from each city-info BGR555 palette variant",
            "palette_role": "city-info palette variants pre-rendered into truecolor contact sheet",
            "layout_role": "city_info_game_page_palette_contact_sheet",
            "contact_sheet_order": "palette rows, game-display-page columns",
        }
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.bmp",
            _rgb_bmp_bytes(contact_sheet),
            kind="city_info_contact_sheet_bmp",
            **contact_metadata,
        )
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.png",
            _rgb_png_bytes(contact_sheet),
            kind="city_info_contact_sheet_png",
            **contact_metadata,
        )
        contact_sheet_paths.update({
            "contact_sheet_bmp_path": f"{contact_stem}.bmp",
            "contact_sheet_png_path": f"{contact_stem}.png",
        })
        contact_scale = 2
        zoom_sheet = _scale_rgb_image(contact_sheet, scale=contact_scale)
        zoom_stem = "graphics/city_info/contact_sheet_x2"
        zoom_metadata = dict(contact_metadata)
        zoom_metadata.update({
            "width": len(zoom_sheet[0]),
            "height": len(zoom_sheet),
            "scale": contact_scale,
        })
        _write_bytes(
            root,
            entries,
            f"{zoom_stem}.bmp",
            _rgb_bmp_bytes(zoom_sheet),
            kind="city_info_contact_sheet_bmp",
            **zoom_metadata,
        )
        _write_bytes(
            root,
            entries,
            f"{zoom_stem}.png",
            _rgb_png_bytes(zoom_sheet),
            kind="city_info_contact_sheet_png",
            **zoom_metadata,
        )
        contact_sheet_paths.update({
            "contact_sheet_x2_bmp_path": f"{zoom_stem}.bmp",
            "contact_sheet_x2_png_path": f"{zoom_stem}.png",
        })
    _write_json(
        root,
        entries,
        "graphics/city_info/resources.json",
        {
            "asset_table_addr": f"0x{GBA_CITY_INFO_ASSET_TABLE_ADDR:08X}",
            "palette_table_addr": f"0x{GBA_CITY_INFO_PALETTE_TABLE_ADDR:08X}",
            "resources": resource_index,
            "palettes": [
                {k: v for k, v in palette_entry.items() if k != "bgr555"}
                for palette_entry in city_palettes
            ],
            "contact_sheet": {
                "display_page_columns": len(contact_slots),
                "display_page_slots": contact_slots,
                "palette_rows": GBA_CITY_INFO_PALETTE_COUNT,
                "cell_width": contact_cell_width,
                "cell_height": contact_cell_height,
                "contact_sheet_order": "palette rows, game-display-page columns",
                **contact_sheet_paths,
            },
        },
        kind="city_info_graphics_index",
        resource_count=len(resource_index),
        palette_count=len(city_palettes),
    )


def _extract_native_embedded_4bpp_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    table_raw = _rom_slice(rom, GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR, GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT * 4)
    pointers = [_read_u32(table_raw, i * 4) for i in range(GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT)]
    table_stem = "graphics/native_display/embedded_4bpp_08281608"
    _write_bytes(
        root,
        entries,
        f"{table_stem}/pointer_table.bin",
        table_raw,
        kind="native_embedded_4bpp_pointer_table",
        table_addr=f"0x{GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR:08X}",
        pointer_count=GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT,
        resource_count=GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_COUNT,
        stride=4,
    )

    index: list[dict[str, Any]] = []
    contact_images: list[tuple[tuple[tuple[int, int, int], ...], ...]] = []
    for resource_id, resource_addr in enumerate(pointers):
        payload = _rom_slice(rom, resource_addr, GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_SIZE)
        palette = tuple(_read_u16(payload, i * 2) for i in range(16))
        tile_payload = payload[0x20:]
        if len(tile_payload) != GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT * int(_battle_rom.GBA_4BPP_TILE_BYTES):
            raise ValueError(f"native embedded 4bpp resource {resource_id} has invalid tile payload size")
        raw_stem = f"{table_stem}/resources/resource_{resource_id:02d}"
        _write_bytes(
            root,
            entries,
            f"{raw_stem}.bin",
            payload,
            kind="native_embedded_4bpp_resource",
            table_addr=f"0x{GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{resource_addr:08X}",
            block_size=GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_SIZE,
            palette_offset=0,
            tile_data_offset=0x20,
            tile_count=GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT,
        )
        _write_bgr555_palette(
            root,
            entries,
            f"{table_stem}/palettes/resource_{resource_id:02d}",
            palette,
            palette_addr=resource_addr,
            role=f"native_embedded_4bpp_08281608_resource_{resource_id:02d}_palette",
            kind="native_embedded_4bpp_palette",
            export_common_formats=export_common_formats,
        )
        tiles = _battle_rom.decode_gba_4bpp_tiles(tile_payload, tile_count=GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT)
        image = _battle_rom.stitch_gba_4bpp_tile_grid(
            tiles,
            tile_width=GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS,
            tile_height=GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS,
        )
        if export_common_formats:
            contact_images.append(_indexed_image_to_rgb(image, palette, transparent_index=0))
        _write_palette_image(
            root,
            entries,
            f"{raw_stem}",
            image,
            kind_base="native_embedded_4bpp_resource",
            export_common_formats=export_common_formats,
            palette_bgr555=palette,
            palette_addr=resource_addr,
            palette_role=f"native_embedded_4bpp_08281608_resource_{resource_id:02d}_palette",
            transparent_index=0,
            table_addr=f"0x{GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{resource_addr:08X}",
            tile_count=GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT,
            tile_columns=GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS,
            tile_rows=GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS,
            layout_role="native_embedded_palette_5x5_tiles",
            width=GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS * 8,
            height=GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS * 8,
        )
        readable_x4_paths: dict[str, Any] = {}
        if len({_bgr555_to_rgb(value) for value in palette}) > 1:
            readable_x4_paths = _write_readable_x4_image(
                root,
                entries,
                raw_stem,
                image,
                kind_base="native_embedded_4bpp_resource",
                export_common_formats=export_common_formats,
                palette_bgr555=palette,
                palette_addr=resource_addr,
                palette_role=f"native_embedded_4bpp_08281608_resource_{resource_id:02d}_palette_scaled_for_inspection",
                transparent_index=0,
                table_addr=f"0x{GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR:08X}",
                resource_id=resource_id,
                resource_addr=f"0x{resource_addr:08X}",
                tile_count=GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT,
                tile_columns=GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS,
                tile_rows=GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS,
                layout_role="native_embedded_palette_5x5_tiles",
            )
        index.append({
            "resource_id": resource_id,
            "resource_addr": f"0x{resource_addr:08X}",
            "raw_path": f"{raw_stem}.bin",
            "image_pgm_path": f"{raw_stem}.pgm",
            "image_bmp_path": f"{raw_stem}.bmp" if export_common_formats else "",
            "image_png_path": f"{raw_stem}.png" if export_common_formats else "",
            "image_x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
            "image_x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
            "image_x4_png_path": str(readable_x4_paths.get("png_path", "")),
            "palette_path": f"{table_stem}/palettes/resource_{resource_id:02d}.bgr555.bin",
            "tile_count": GBA_NATIVE_EMBEDDED_4BPP_TILE_COUNT,
            "tile_columns": GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS,
            "tile_rows": GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS,
        })
    contact_sheet_paths: dict[str, str] = {}
    if export_common_formats:
        contact_columns = 5
        contact_rows = (len(contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _rgb_image_contact_sheet(contact_images, columns=contact_columns)
        contact_stem = f"{table_stem}/contact_sheet"
        contact_metadata = {
            "resource_count": len(contact_images),
            "contact_columns": contact_columns,
            "contact_rows": contact_rows,
            "cell_width": GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS * 8,
            "cell_height": GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS * 8,
            "width": len(contact_sheet[0]),
            "height": len(contact_sheet),
            "palette_color_format": "RGB888 rendered from each embedded resource's own GBA BGR555 palette",
            "palette_role": "per-resource embedded native BGR555 palettes pre-rendered into truecolor contact sheet",
            "layout_role": "native_embedded_4bpp_palette_contact_sheet",
            "contact_sheet_order": "resource_id row-major, 5 columns",
        }
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.bmp",
            _rgb_bmp_bytes(contact_sheet),
            kind="native_embedded_4bpp_contact_sheet_bmp",
            **contact_metadata,
        )
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.png",
            _rgb_png_bytes(contact_sheet),
            kind="native_embedded_4bpp_contact_sheet_png",
            **contact_metadata,
        )
        contact_sheet_paths.update({
            "contact_sheet_bmp_path": f"{contact_stem}.bmp",
            "contact_sheet_png_path": f"{contact_stem}.png",
        })
    _write_json(
        root,
        entries,
        f"{table_stem}/resources.json",
        {
            "table_addr": f"0x{GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_TABLE_ADDR:08X}",
            "resource_count": len(index),
            "resource_size": GBA_NATIVE_EMBEDDED_4BPP_RESOURCE_SIZE,
            "layout_role": "native_embedded_palette_5x5_tiles",
            "contact_sheet": {
                "contact_columns": 5,
                "contact_rows": (len(index) + 4) // 5,
                "cell_width": GBA_NATIVE_EMBEDDED_4BPP_TILE_COLUMNS * 8,
                "cell_height": GBA_NATIVE_EMBEDDED_4BPP_TILE_ROWS * 8,
                "contact_sheet_order": "resource_id row-major, 5 columns",
                **contact_sheet_paths,
            },
            "resources": index,
        },
        kind="native_embedded_4bpp_index",
        resource_count=len(index),
    )


def _native_pointer_entry_sizes(pointers: Sequence[int], *, table_addr: int) -> dict[int, int]:
    sorted_pointers = sorted(set(int(ptr) for ptr in pointers))
    sizes: dict[int, int] = {}
    for ptr in sorted_pointers:
        next_ptr = next((candidate for candidate in sorted_pointers if candidate > ptr), None)
        if next_ptr is not None:
            sizes[ptr] = next_ptr - ptr
        elif ptr < int(table_addr):
            sizes[ptr] = int(table_addr) - ptr
        else:
            sizes[ptr] = 0
    return sizes


def _thumb_u16(rom: bytes, addr: int) -> int:
    off = _rom_file_offset(addr)
    if off < 0 or off + 2 > len(rom):
        raise ValueError(f"Thumb halfword out of ROM range: 0x{addr:08X}")
    return int.from_bytes(rom[off:off + 2], "little")


def _thumb_u32(rom: bytes, addr: int) -> int:
    off = _rom_file_offset(addr)
    if off < 0 or off + 4 > len(rom):
        raise ValueError(f"Thumb word out of ROM range: 0x{addr:08X}")
    return int.from_bytes(rom[off:off + 4], "little")


def _thumb_sign_extend(value: int, bits: int) -> int:
    sign = 1 << (int(bits) - 1)
    return (int(value) ^ sign) - sign


def _thumb_bl_target(rom: bytes, addr: int) -> int:
    hi = _thumb_u16(rom, addr)
    lo = _thumb_u16(rom, addr + 2)
    offset = ((hi & 0x07FF) << 12) | ((lo & 0x07FF) << 1)
    return ((int(addr) + 4) + _thumb_sign_extend(offset, 23)) & 0xFFFFFFFF


def _eval_thumb_arg_window(rom: bytes, *, start_addr: int, end_addr: int) -> tuple[list[int | None], dict[int, int | None]]:
    regs: list[int | None] = [None] * 16
    stack_words: dict[int, int | None] = {}
    addr = int(start_addr)
    while addr < int(end_addr):
        hw = _thumb_u16(rom, addr)
        next_addr = addr + 2
        if (hw & 0xF800) == 0x4800:
            rt = (hw >> 8) & 7
            pool = ((addr + 4) & ~3) + (hw & 0xFF) * 4
            regs[rt] = _thumb_u32(rom, pool) if 0 <= _rom_file_offset(pool) <= len(rom) - 4 else None
        elif (hw & 0xF800) == 0x2000:
            regs[(hw >> 8) & 7] = hw & 0xFF
        elif (hw & 0xF800) == 0x3000:
            rd = (hw >> 8) & 7
            regs[rd] = None if regs[rd] is None else (int(regs[rd]) + (hw & 0xFF)) & 0xFFFFFFFF
        elif (hw & 0xF800) == 0x3800:
            rd = (hw >> 8) & 7
            regs[rd] = None if regs[rd] is None else (int(regs[rd]) - (hw & 0xFF)) & 0xFFFFFFFF
        elif (hw & 0xFFC0) == 0x0000:
            rd = hw & 7
            rm = (hw >> 3) & 7
            regs[rd] = None if regs[rm] is None else (int(regs[rm]) << ((hw >> 6) & 31)) & 0xFFFFFFFF
        elif (hw & 0xFFC0) == 0x0800:
            rd = hw & 7
            rm = (hw >> 3) & 7
            shift = ((hw >> 6) & 31) or 32
            regs[rd] = None if regs[rm] is None else (int(regs[rm]) >> shift) & 0xFFFFFFFF
        elif (hw & 0xFE00) == 0x1800:
            is_imm = bool(hw & 0x0400)
            is_sub = bool(hw & 0x0200)
            rn = (hw >> 3) & 7
            rd = hw & 7
            operand = ((hw >> 6) & 7) if is_imm else regs[(hw >> 6) & 7]
            base = regs[rn]
            regs[rd] = None if base is None or operand is None else ((int(base) - int(operand)) if is_sub else (int(base) + int(operand))) & 0xFFFFFFFF
        elif (hw & 0xFC00) == 0x1C00:
            is_sub = bool(hw & 0x0200)
            rn = (hw >> 3) & 7
            rd = hw & 7
            imm = (hw >> 6) & 7
            base = regs[rn]
            regs[rd] = None if base is None else ((int(base) - imm) if is_sub else (int(base) + imm)) & 0xFFFFFFFF
        elif (hw & 0xFC00) == 0x4000:
            op = (hw >> 6) & 15
            rs = (hw >> 3) & 7
            rd = hw & 7
            if op == 2:
                regs[rd] = None if regs[rd] is None or regs[rs] is None else (int(regs[rd]) << (int(regs[rs]) & 0xFF)) & 0xFFFFFFFF
            elif op == 3:
                regs[rd] = None if regs[rd] is None or regs[rs] is None else (int(regs[rd]) >> (int(regs[rs]) & 0xFF)) & 0xFFFFFFFF
            elif op == 12:
                regs[rd] = None if regs[rd] is None or regs[rs] is None else (int(regs[rd]) | int(regs[rs])) & 0xFFFFFFFF
        elif (hw & 0xFFC0) == 0x4600:
            op = (hw >> 8) & 3
            h1 = (hw >> 7) & 1
            h2 = (hw >> 6) & 1
            rs = ((hw >> 3) & 7) | (h2 << 3)
            rd = (hw & 7) | (h1 << 3)
            if rd < 8 and rs < 8:
                if op == 2:
                    regs[rd] = regs[rs]
                elif op == 0:
                    regs[rd] = None if regs[rd] is None or regs[rs] is None else (int(regs[rd]) + int(regs[rs])) & 0xFFFFFFFF
        elif (hw & 0xF800) == 0x6800:
            rb = (hw >> 3) & 7
            rd = hw & 7
            source = None if regs[rb] is None else int(regs[rb]) + (((hw >> 6) & 31) * 4)
            regs[rd] = _thumb_u32(rom, source) if source is not None and 0 <= _rom_file_offset(source) <= len(rom) - 4 else None
        elif (hw & 0xF800) == 0x8800:
            rb = (hw >> 3) & 7
            rd = hw & 7
            source = None if regs[rb] is None else int(regs[rb]) + (((hw >> 6) & 31) * 2)
            regs[rd] = _thumb_u16(rom, source) if source is not None and 0 <= _rom_file_offset(source) <= len(rom) - 2 else None
        elif (hw & 0xF800) == 0x7800:
            rb = (hw >> 3) & 7
            rd = hw & 7
            source = None if regs[rb] is None else int(regs[rb]) + ((hw >> 6) & 31)
            regs[rd] = int(rom[_rom_file_offset(source)]) if source is not None and 0 <= _rom_file_offset(source) < len(rom) else None
        elif (hw & 0xF800) == 0x9000:
            stack_words[(hw & 0xFF) * 4] = regs[(hw >> 8) & 7]
        elif (hw & 0xF800) == 0x9800:
            regs[(hw >> 8) & 7] = stack_words.get((hw & 0xFF) * 4)
        elif (hw & 0xF800) == 0xF000 and addr + 2 < int(end_addr) and (_thumb_u16(rom, addr + 2) & 0xF800) == 0xF800:
            regs[0] = regs[1] = regs[2] = regs[3] = None
            next_addr = addr + 4
        addr = next_addr
    return regs, stack_words


def _scan_native_direct_loads(rom: bytes) -> list[dict[str, Any]]:
    base = int(_rom_integrity.GBA_ROM_BASE)
    loads: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int]] = set()
    for off in range(0, len(rom) - 4, 2):
        addr = base + off
        hi = _thumb_u16(rom, addr)
        lo = _thumb_u16(rom, addr + 2)
        if (hi & 0xF800) != 0xF000 or (lo & 0xF800) != 0xF800:
            continue
        target = _thumb_bl_target(rom, addr)
        target_kind = GBA_NATIVE_DIRECT_LOAD_TARGETS.get(target)
        if target_kind is None:
            continue
        regs, _stack_words = _eval_thumb_arg_window(rom, start_addr=max(base, addr - 0x80), end_addr=addr)
        if target_kind == "palette":
            source_addr = regs[2]
            unit_count = regs[1]
            dst = regs[0]
        elif target_kind == "tile":
            source_addr = regs[3]
            unit_count = regs[2]
            dst = regs[1]
        else:
            source_addr = regs[0]
            unit_count = regs[2]
            dst = regs[1]
        if source_addr is None or unit_count is None:
            continue
        source = int(source_addr)
        count = int(unit_count)
        if not (base <= source < base + len(rom)) or count <= 0:
            continue
        key = (target_kind, source, count)
        if key in seen:
            continue
        seen.add(key)
        loads.append({
            "kind": target_kind,
            "source_addr": source,
            "unit_count": count,
            "dst": int(dst) if dst is not None else -1,
            "call_addr": addr,
            "target_addr": target,
        })
    return loads


def _palette_window_metadata(windows: Sequence[Sequence[int]]) -> list[dict[str, Any]]:
    return [
        {
            "dst_palette_index": int(window[0]),
            "palette_addr": f"0x{int(window[1]):08X}",
            "color_count": int(window[2]),
            "color_format": "GBA BGR555",
        }
        for window in windows
    ]


def _native_materialized_palette_sets(rom: bytes, palette_set_specs: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    palette_sets: list[dict[str, Any]] = []
    for palette_set in tuple(palette_set_specs):
        palette_name = str(palette_set["name"])
        windows = tuple(tuple(int(v) for v in window) for window in tuple(palette_set["windows"]))
        if not windows:
            raise ValueError(f"native palette set has no windows: {palette_set!r}")
        combined = _combined_bgr555_palette(rom, windows)
        palette_sets.append({
            "name": palette_name,
            "windows": _palette_window_metadata(windows),
            "raw_windows": windows,
            "first_palette_addr": int(windows[0][1]),
            "bgr555": combined,
        })
    return palette_sets


def _extract_native_pointer_table_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    master_index: list[dict[str, Any]] = []
    for spec in GBA_NATIVE_POINTER_TABLE_SPECS:
        name = str(spec["name"])
        table_addr = int(spec["table_addr"])
        pointer_count = int(spec["pointer_count"])
        bits_per_pixel = int(spec["bits_per_pixel"])
        table_raw = _rom_slice(rom, table_addr, pointer_count * 4)
        pointers = [_read_u32(table_raw, i * 4) for i in range(pointer_count)]
        sizes = _native_pointer_entry_sizes(pointers, table_addr=table_addr)
        table_stem = f"graphics/native_display/{name}"
        _write_bytes(
            root,
            entries,
            f"{table_stem}/pointer_table.bin",
            table_raw,
            kind="native_pointer_table",
            table_name=name,
            table_addr=f"0x{table_addr:08X}",
            pointer_count=pointer_count,
            bits_per_pixel=bits_per_pixel,
        )

        palette_sets: list[dict[str, Any]] = []
        for palette_set in tuple(spec.get("palette_sets", ())):
            palette_name = str(palette_set["name"])
            windows = tuple(tuple(int(v) for v in window) for window in tuple(palette_set["windows"]))
            combined = _combined_bgr555_palette(rom, windows)
            _write_bgr555_palette(
                root,
                entries,
                f"{table_stem}/palettes/{palette_name}_combined_256",
                combined,
                palette_addr=int(windows[0][1]),
                role=f"{name}_{palette_name}_combined_native_palette_windows",
                kind="native_pointer_table_combined_palette",
                export_common_formats=export_common_formats,
            )
            for window_index, window in enumerate(windows):
                dst_index, palette_addr, color_count = window
                colors = _read_bgr555_palette(rom, palette_addr, color_count=color_count)
                _write_bgr555_palette(
                    root,
                    entries,
                    f"{table_stem}/palettes/{palette_name}_window_{window_index:02d}",
                    colors,
                    palette_addr=palette_addr,
                    role=f"{name}_{palette_name}_dst_{dst_index:03d}",
                    kind="native_pointer_table_palette_window",
                    export_common_formats=export_common_formats,
                )
            palette_sets.append({
                "name": palette_name,
                "combined_palette_path": f"{table_stem}/palettes/{palette_name}_combined_256.bgr555.bin",
                "windows": _palette_window_metadata(windows),
                "raw_windows": windows,
                "first_palette_addr": int(windows[0][1]),
                "bgr555": combined,
            })

        resources: list[dict[str, Any]] = []
        partial_map_layouts_by_resource = {
            int(layout["map_resource_id"]): layout
            for layout in _native_partial_tilemap_specs(name)
        }
        explicit_tilemap_specs = _native_explicit_tilemap_specs(name)
        explicit_tilemap_layouts_by_resource = {
            int(layout["map_resource_id"]): layout
            for layout in explicit_tilemap_specs
        }
        explicit_tile_bits_by_resource = {
            int(layout["tile_resource_id"]): int(layout["bits_per_pixel"])
            for layout in explicit_tilemap_specs
        }
        explicit_pair_ids = {
            int(layout["tile_resource_id"])
            for layout in explicit_tilemap_specs
            if int(layout["map_resource_id"]) == int(layout["tile_resource_id"]) + 1
        }
        for resource_id, ptr in enumerate(pointers):
            size = int(sizes.get(int(ptr), 0))
            item: dict[str, Any] = {
                "resource_id": resource_id,
                "resource_addr": f"0x{int(ptr):08X}",
                "size_to_next_pointer": size,
            }
            if size > 0:
                payload = _rom_slice(rom, int(ptr), size)
                raw_path = f"{table_stem}/resources/resource_{resource_id:02d}.bin"
                _write_bytes(
                    root,
                    entries,
                    raw_path,
                    payload,
                    kind="native_pointer_table_resource",
                    table_name=name,
                    table_addr=f"0x{table_addr:08X}",
                    resource_id=resource_id,
                    resource_addr=f"0x{int(ptr):08X}",
                    size_to_next_pointer=size,
                    bits_per_pixel=bits_per_pixel,
                )
                item["raw_path"] = raw_path
                if size == GBA_NATIVE_SCREEN_MAP_BYTES:
                    tilemap_entries = _tilemap_copy_entries(
                        payload,
                        width_tiles=GBA_NATIVE_SCREEN_TILE_COLUMNS,
                        height_tiles=GBA_NATIVE_SCREEN_TILE_ROWS,
                    )
                    tilemap_summary = _tilemap_copy_summary(tilemap_entries)
                    tilemap_stem = f"{table_stem}/tilemaps/resource_{resource_id:02d}"
                    tile_index_image = _tilemap_copy_index_image(
                        tilemap_entries,
                        width_tiles=GBA_NATIVE_SCREEN_TILE_COLUMNS,
                        height_tiles=GBA_NATIVE_SCREEN_TILE_ROWS,
                    )
                    tile_index_stem = f"{tilemap_stem}_tile_indices"
                    _write_palette_image(
                        root,
                        entries,
                        tile_index_stem,
                        tile_index_image,
                        kind_base="native_pointer_table_tilemap_tile_index",
                        export_common_formats=export_common_formats,
                        max_value=1023,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        width_tiles=GBA_NATIVE_SCREEN_TILE_COLUMNS,
                        height_tiles=GBA_NATIVE_SCREEN_TILE_ROWS,
                        entry_count=GBA_NATIVE_SCREEN_TILE_COLUMNS * GBA_NATIVE_SCREEN_TILE_ROWS,
                        layout_role="native_pointer_table_30x20_bg_screen_map_tile_index_visualization",
                        width=GBA_NATIVE_SCREEN_PIXEL_WIDTH,
                        height=GBA_NATIVE_SCREEN_PIXEL_HEIGHT,
                    )
                    palette_bank_image = _tilemap_copy_palette_bank_image(
                        tilemap_entries,
                        width_tiles=GBA_NATIVE_SCREEN_TILE_COLUMNS,
                        height_tiles=GBA_NATIVE_SCREEN_TILE_ROWS,
                    )
                    palette_bank_stem = f"{tilemap_stem}_palette_banks"
                    _write_palette_image(
                        root,
                        entries,
                        palette_bank_stem,
                        palette_bank_image,
                        kind_base="native_pointer_table_tilemap_palette_bank",
                        export_common_formats=export_common_formats,
                        max_value=15,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        width_tiles=GBA_NATIVE_SCREEN_TILE_COLUMNS,
                        height_tiles=GBA_NATIVE_SCREEN_TILE_ROWS,
                        entry_count=GBA_NATIVE_SCREEN_TILE_COLUMNS * GBA_NATIVE_SCREEN_TILE_ROWS,
                        layout_role="native_pointer_table_30x20_bg_screen_map_palette_bank_visualization",
                        width=GBA_NATIVE_SCREEN_PIXEL_WIDTH,
                        height=GBA_NATIVE_SCREEN_PIXEL_HEIGHT,
                    )
                    item.update({
                        "tilemap_width_tiles": GBA_NATIVE_SCREEN_TILE_COLUMNS,
                        "tilemap_height_tiles": GBA_NATIVE_SCREEN_TILE_ROWS,
                        "tilemap_entry_count": GBA_NATIVE_SCREEN_TILE_COLUMNS * GBA_NATIVE_SCREEN_TILE_ROWS,
                        "tilemap_summary": tilemap_summary,
                        "tilemap_layout_role": "native_pointer_table_30x20_bg_screen_map",
                        "tile_index_pgm_path": f"{tile_index_stem}.pgm",
                        "tile_index_bmp_path": f"{tile_index_stem}.bmp" if export_common_formats else "",
                        "tile_index_png_path": f"{tile_index_stem}.png" if export_common_formats else "",
                        "palette_bank_pgm_path": f"{palette_bank_stem}.pgm",
                        "palette_bank_bmp_path": f"{palette_bank_stem}.bmp" if export_common_formats else "",
                        "palette_bank_png_path": f"{palette_bank_stem}.png" if export_common_formats else "",
                    })
                if name == "native_tile_table_08263714" and resource_id in GBA_NATIVE_08263714_SMALL_BG_MAP_LAYOUTS:
                    width_tiles, height_tiles = GBA_NATIVE_08263714_SMALL_BG_MAP_LAYOUTS[resource_id]
                    entry_count = int(width_tiles) * int(height_tiles)
                    expected_map_size = entry_count * 2
                    if size != expected_map_size:
                        raise ValueError(
                            f"{name} small BG map resource {resource_id} size mismatch: "
                            f"0x{size:X} != 0x{expected_map_size:X}"
                        )
                    tilemap_entries = _tilemap_copy_entries(
                        payload,
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                    )
                    tilemap_summary = _tilemap_copy_summary(tilemap_entries)
                    tilemap_stem = f"{table_stem}/tilemaps/resource_{resource_id:02d}"
                    tile_index_image = _tilemap_copy_index_image(
                        tilemap_entries,
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                    )
                    tile_index_stem = f"{tilemap_stem}_tile_indices"
                    _write_palette_image(
                        root,
                        entries,
                        tile_index_stem,
                        tile_index_image,
                        kind_base="native_pointer_table_small_tilemap_tile_index",
                        export_common_formats=export_common_formats,
                        max_value=1023,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                        entry_count=entry_count,
                        layout_role="native_tile_table_08263714_small_bg_screen_map_tile_index_visualization",
                        width=width_tiles * 8,
                        height=height_tiles * 8,
                    )
                    palette_bank_image = _tilemap_copy_palette_bank_image(
                        tilemap_entries,
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                    )
                    palette_bank_stem = f"{tilemap_stem}_palette_banks"
                    _write_palette_image(
                        root,
                        entries,
                        palette_bank_stem,
                        palette_bank_image,
                        kind_base="native_pointer_table_small_tilemap_palette_bank",
                        export_common_formats=export_common_formats,
                        max_value=15,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                        entry_count=entry_count,
                        layout_role="native_tile_table_08263714_small_bg_screen_map_palette_bank_visualization",
                        width=width_tiles * 8,
                        height=height_tiles * 8,
                    )
                    item.update({
                        "tilemap_width_tiles": width_tiles,
                        "tilemap_height_tiles": height_tiles,
                        "tilemap_entry_count": entry_count,
                        "tilemap_summary": tilemap_summary,
                        "tilemap_layout_role": "native_tile_table_08263714_small_bg_screen_map",
                        "tile_index_pgm_path": f"{tile_index_stem}.pgm",
                        "tile_index_bmp_path": f"{tile_index_stem}.bmp" if export_common_formats else "",
                        "tile_index_png_path": f"{tile_index_stem}.png" if export_common_formats else "",
                        "palette_bank_pgm_path": f"{palette_bank_stem}.pgm",
                        "palette_bank_bmp_path": f"{palette_bank_stem}.bmp" if export_common_formats else "",
                        "palette_bank_png_path": f"{palette_bank_stem}.png" if export_common_formats else "",
                    })
                if resource_id in partial_map_layouts_by_resource:
                    layout = partial_map_layouts_by_resource[resource_id]
                    width_tiles = int(layout["width_tiles"])
                    height_tiles = int(layout["height_tiles"])
                    entry_count = width_tiles * height_tiles
                    expected_map_size = entry_count * 2
                    if size != expected_map_size:
                        raise ValueError(
                            f"{name} partial BG map resource {resource_id} size mismatch: "
                            f"0x{size:X} != 0x{expected_map_size:X}"
                        )
                    tilemap_entries = _tilemap_copy_entries(
                        payload,
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                    )
                    tilemap_summary = _tilemap_copy_summary(tilemap_entries)
                    tilemap_stem = f"{table_stem}/tilemaps/resource_{resource_id:02d}"
                    tile_index_image = _tilemap_copy_index_image(
                        tilemap_entries,
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                    )
                    tile_index_stem = f"{tilemap_stem}_tile_indices"
                    _write_palette_image(
                        root,
                        entries,
                        tile_index_stem,
                        tile_index_image,
                        kind_base="native_pointer_table_partial_tilemap_tile_index",
                        export_common_formats=export_common_formats,
                        max_value=1023,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                        entry_count=entry_count,
                        screen_x_tiles=int(layout["screen_x_tiles"]),
                        screen_y_tiles=int(layout["screen_y_tiles"]),
                        layout_role="native_pointer_table_partial_bg_screen_map_tile_index_visualization",
                        source_call_addr=f"0x{int(layout['source_call_addr']):08X}",
                        tilemap_call_addr=f"0x{int(layout['tilemap_call_addr']):08X}",
                        width=width_tiles * 8,
                        height=height_tiles * 8,
                    )
                    palette_bank_image = _tilemap_copy_palette_bank_image(
                        tilemap_entries,
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                    )
                    palette_bank_stem = f"{tilemap_stem}_palette_banks"
                    _write_palette_image(
                        root,
                        entries,
                        palette_bank_stem,
                        palette_bank_image,
                        kind_base="native_pointer_table_partial_tilemap_palette_bank",
                        export_common_formats=export_common_formats,
                        max_value=15,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        width_tiles=width_tiles,
                        height_tiles=height_tiles,
                        entry_count=entry_count,
                        screen_x_tiles=int(layout["screen_x_tiles"]),
                        screen_y_tiles=int(layout["screen_y_tiles"]),
                        layout_role="native_pointer_table_partial_bg_screen_map_palette_bank_visualization",
                        source_call_addr=f"0x{int(layout['source_call_addr']):08X}",
                        tilemap_call_addr=f"0x{int(layout['tilemap_call_addr']):08X}",
                        width=width_tiles * 8,
                        height=height_tiles * 8,
                    )
                    item.update({
                        "tilemap_width_tiles": width_tiles,
                        "tilemap_height_tiles": height_tiles,
                        "tilemap_entry_count": entry_count,
                        "tilemap_summary": tilemap_summary,
                        "tilemap_layout_role": "native_pointer_table_partial_bg_screen_map",
                        "screen_x_tiles": int(layout["screen_x_tiles"]),
                        "screen_y_tiles": int(layout["screen_y_tiles"]),
                        "source_call_addr": f"0x{int(layout['source_call_addr']):08X}",
                        "tilemap_call_addr": f"0x{int(layout['tilemap_call_addr']):08X}",
                        "tile_index_pgm_path": f"{tile_index_stem}.pgm",
                        "tile_index_bmp_path": f"{tile_index_stem}.bmp" if export_common_formats else "",
                        "tile_index_png_path": f"{tile_index_stem}.png" if export_common_formats else "",
                        "palette_bank_pgm_path": f"{palette_bank_stem}.pgm",
                        "palette_bank_bmp_path": f"{palette_bank_stem}.bmp" if export_common_formats else "",
                        "palette_bank_png_path": f"{palette_bank_stem}.png" if export_common_formats else "",
                    })
                if resource_id in explicit_tilemap_layouts_by_resource:
                    layout = explicit_tilemap_layouts_by_resource[resource_id]
                    bg_map_layout_role = str(layout.get("bg_map_layout_role", "native_bg_table_08285430_explicit_bg_screen_map"))
                    width_tiles = int(layout["width_tiles"])
                    height_tiles = int(layout["height_tiles"])
                    entry_count = width_tiles * height_tiles
                    expected_map_size = entry_count * 2
                    if size != expected_map_size:
                        raise ValueError(
                            f"{name} explicit BG map resource {resource_id} size mismatch: "
                            f"0x{size:X} != 0x{expected_map_size:X}"
                        )
                    if "tile_index_pgm_path" not in item:
                        tilemap_entries = _tilemap_copy_entries(
                            payload,
                            width_tiles=width_tiles,
                            height_tiles=height_tiles,
                        )
                        tilemap_summary = _tilemap_copy_summary(tilemap_entries)
                        tilemap_stem = f"{table_stem}/tilemaps/resource_{resource_id:02d}"
                        tile_index_image = _tilemap_copy_index_image(
                            tilemap_entries,
                            width_tiles=width_tiles,
                            height_tiles=height_tiles,
                        )
                        tile_index_stem = f"{tilemap_stem}_tile_indices"
                        _write_palette_image(
                            root,
                            entries,
                            tile_index_stem,
                            tile_index_image,
                            kind_base="native_pointer_table_explicit_tilemap_tile_index",
                            export_common_formats=export_common_formats,
                            max_value=1023,
                            table_name=name,
                            table_addr=f"0x{table_addr:08X}",
                            resource_id=resource_id,
                            resource_addr=f"0x{int(ptr):08X}",
                            tile_resource_id=int(layout["tile_resource_id"]),
                            bits_per_pixel=int(layout["bits_per_pixel"]),
                            width_tiles=width_tiles,
                            height_tiles=height_tiles,
                            entry_count=entry_count,
                            layout_role=f"{bg_map_layout_role}_tile_index_visualization",
                            width=width_tiles * 8,
                            height=height_tiles * 8,
                        )
                        palette_bank_image = _tilemap_copy_palette_bank_image(
                            tilemap_entries,
                            width_tiles=width_tiles,
                            height_tiles=height_tiles,
                        )
                        palette_bank_stem = f"{tilemap_stem}_palette_banks"
                        _write_palette_image(
                            root,
                            entries,
                            palette_bank_stem,
                            palette_bank_image,
                            kind_base="native_pointer_table_explicit_tilemap_palette_bank",
                            export_common_formats=export_common_formats,
                            max_value=15,
                            table_name=name,
                            table_addr=f"0x{table_addr:08X}",
                            resource_id=resource_id,
                            resource_addr=f"0x{int(ptr):08X}",
                            tile_resource_id=int(layout["tile_resource_id"]),
                            bits_per_pixel=int(layout["bits_per_pixel"]),
                            width_tiles=width_tiles,
                            height_tiles=height_tiles,
                            entry_count=entry_count,
                            layout_role=f"{bg_map_layout_role}_palette_bank_visualization",
                            width=width_tiles * 8,
                            height=height_tiles * 8,
                        )
                        item.update({
                            "tilemap_width_tiles": width_tiles,
                            "tilemap_height_tiles": height_tiles,
                            "tilemap_entry_count": entry_count,
                            "tilemap_summary": tilemap_summary,
                            "tilemap_layout_role": bg_map_layout_role,
                            "tile_index_pgm_path": f"{tile_index_stem}.pgm",
                            "tile_index_bmp_path": f"{tile_index_stem}.bmp" if export_common_formats else "",
                            "tile_index_png_path": f"{tile_index_stem}.png" if export_common_formats else "",
                            "palette_bank_pgm_path": f"{palette_bank_stem}.pgm",
                            "palette_bank_bmp_path": f"{palette_bank_stem}.bmp" if export_common_formats else "",
                            "palette_bank_png_path": f"{palette_bank_stem}.png" if export_common_formats else "",
                        })
                    item.update({
                        "explicit_tile_resource_id": int(layout["tile_resource_id"]),
                        "explicit_tilemap_bits_per_pixel": int(layout["bits_per_pixel"]),
                        "explicit_tilemap_name": str(layout["name"]),
                        "explicit_tilemap_layout_role": bg_map_layout_role,
                    })
                resource_bits_per_pixel = int(explicit_tile_bits_by_resource.get(resource_id, bits_per_pixel))
                tile_size = GBA_8BPP_TILE_BYTES if resource_bits_per_pixel == 8 else int(_battle_rom.GBA_4BPP_TILE_BYTES)
                if len(payload) % tile_size == 0:
                    tile_count = len(payload) // tile_size
                    columns = _native_tile_sheet_columns(
                        tile_count,
                        bits_per_pixel=resource_bits_per_pixel,
                        table_name=name,
                        resource_id=resource_id,
                        source_addr=int(ptr),
                    )
                    rows = (tile_count + columns - 1) // columns
                    layout_role = _native_tile_sheet_layout_role(
                        "native_pointer_table_linear_tile_order",
                        tile_count=tile_count,
                        bits_per_pixel=resource_bits_per_pixel,
                        table_name=name,
                        resource_id=resource_id,
                        source_addr=int(ptr),
                    )
                    if resource_bits_per_pixel != bits_per_pixel:
                        layout_role = f"{name}_explicit_{resource_bits_per_pixel}bpp_linear_tile_order"
                    image = _native_tile_sheet_image(
                        payload,
                        bits_per_pixel=resource_bits_per_pixel,
                        columns=columns,
                        layout_role=layout_role,
                    )
                    layout_metadata = _native_tile_sheet_layout_metadata(layout_role)
                    sheet_width = columns * 8
                    sheet_height = rows * 8
                    _write_palette_image(
                        root,
                        entries,
                        f"{table_stem}/tile_sheets/resource_{resource_id:02d}",
                        image,
                        kind_base="native_pointer_table_tilesheet",
                        export_common_formats=export_common_formats,
                        max_value=255 if resource_bits_per_pixel == 8 else 15,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        tile_count=tile_count,
                        tile_columns=columns,
                        tile_rows=rows,
                        bits_per_pixel=resource_bits_per_pixel,
                        table_bits_per_pixel=bits_per_pixel,
                        layout_role=layout_role,
                        width=sheet_width,
                        height=sheet_height,
                        **layout_metadata,
                    )
                    tile_sheet_x4_paths = _write_readable_x4_image(
                        root,
                        entries,
                        f"{table_stem}/tile_sheets/resource_{resource_id:02d}",
                        image,
                        kind_base="native_pointer_table_tilesheet",
                        export_common_formats=export_common_formats,
                        max_value=255 if resource_bits_per_pixel == 8 else 15,
                        table_name=name,
                        table_addr=f"0x{table_addr:08X}",
                        resource_id=resource_id,
                        resource_addr=f"0x{int(ptr):08X}",
                        tile_count=tile_count,
                        tile_columns=columns,
                        tile_rows=rows,
                        bits_per_pixel=resource_bits_per_pixel,
                        table_bits_per_pixel=bits_per_pixel,
                        layout_role=layout_role,
                        width=sheet_width,
                        height=sheet_height,
                        **layout_metadata,
                    )
                    tile_sheet_palette_variant_paths: list[dict[str, Any]] = []
                    if (
                        export_common_formats
                        and resource_bits_per_pixel == 4
                        and bool(spec.get("render_tile_sheet_palette_variants", False))
                    ):
                        for palette_set in palette_sets:
                            palette_name = str(palette_set["name"])
                            raw_windows = tuple(tuple(int(v) for v in window) for window in tuple(palette_set["raw_windows"]))
                            first_window = raw_windows[0]
                            palette_addr = int(first_window[1])
                            color_count = max(16, int(first_window[2]))
                            palette = _read_bgr555_palette(rom, palette_addr, color_count=color_count)
                            variant_stem = f"{table_stem}/tile_sheets/resource_{resource_id:02d}_{palette_name}"
                            _write_palette_image(
                                root,
                                entries,
                                variant_stem,
                                image,
                                kind_base="native_pointer_table_tilesheet_palette",
                                export_common_formats=True,
                                palette_bgr555=palette,
                                palette_addr=palette_addr,
                                palette_role=f"{name}_{palette_name}_tile_sheet_palette",
                                transparent_index=0,
                                write_pgm=False,
                                table_name=name,
                                table_addr=f"0x{table_addr:08X}",
                                resource_id=resource_id,
                                resource_addr=f"0x{int(ptr):08X}",
                                tile_count=tile_count,
                                tile_columns=columns,
                                tile_rows=rows,
                                bits_per_pixel=resource_bits_per_pixel,
                                table_bits_per_pixel=bits_per_pixel,
                                layout_role=layout_role,
                                width=sheet_width,
                                height=sheet_height,
                                **layout_metadata,
                            )
                            variant_x4_paths = _write_readable_x4_image(
                                root,
                                entries,
                                variant_stem,
                                image,
                                kind_base="native_pointer_table_tilesheet_palette",
                                export_common_formats=True,
                                palette_bgr555=palette,
                                palette_addr=palette_addr,
                                palette_role=f"{name}_{palette_name}_tile_sheet_palette_scaled_for_inspection",
                                transparent_index=0,
                                write_pgm=False,
                                table_name=name,
                                table_addr=f"0x{table_addr:08X}",
                                resource_id=resource_id,
                                resource_addr=f"0x{int(ptr):08X}",
                                tile_count=tile_count,
                                tile_columns=columns,
                                tile_rows=rows,
                                bits_per_pixel=resource_bits_per_pixel,
                                table_bits_per_pixel=bits_per_pixel,
                                layout_role=layout_role,
                                width=sheet_width,
                                height=sheet_height,
                                **layout_metadata,
                            )
                            tile_sheet_palette_variant_paths.append({
                                "palette_set": palette_name,
                                "bmp_path": f"{variant_stem}.bmp",
                                "png_path": f"{variant_stem}.png",
                                "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                                "x4_png_path": str(variant_x4_paths.get("png_path", "")),
                                "palette_addr": f"0x{palette_addr:08X}",
                            })
                    if export_common_formats and resource_bits_per_pixel == 4:
                        for layout in explicit_tilemap_specs:
                            if int(layout["tile_resource_id"]) != resource_id or "palette_sets" not in layout:
                                continue
                            layout_name = str(layout["name"])
                            for palette_set in tuple(layout["palette_sets"]):
                                palette_name = str(palette_set["name"])
                                raw_windows = tuple(tuple(int(v) for v in window) for window in tuple(palette_set["windows"]))
                                if not raw_windows:
                                    raise ValueError(f"{name} explicit tilemap palette set has no windows: {layout!r}")
                                first_window = raw_windows[0]
                                palette_addr = int(first_window[1])
                                color_count = max(16, int(first_window[2]))
                                palette = _read_bgr555_palette(rom, palette_addr, color_count=color_count)
                                variant_stem = f"{table_stem}/tile_sheets/resource_{resource_id:02d}_{palette_name}"
                                _write_palette_image(
                                    root,
                                    entries,
                                    variant_stem,
                                    image,
                                    kind_base="native_pointer_table_tilesheet_palette",
                                    export_common_formats=True,
                                    palette_bgr555=palette,
                                    palette_addr=palette_addr,
                                    palette_role=f"{name}_{palette_name}_{layout_name}_tile_sheet_palette",
                                    transparent_index=0,
                                    write_pgm=False,
                                    table_name=name,
                                    table_addr=f"0x{table_addr:08X}",
                                    resource_id=resource_id,
                                    resource_addr=f"0x{int(ptr):08X}",
                                    tile_count=tile_count,
                                    tile_columns=columns,
                                    tile_rows=rows,
                                    bits_per_pixel=resource_bits_per_pixel,
                                    table_bits_per_pixel=bits_per_pixel,
                                    layout_role=layout_role,
                                    exact_palette_source=f"native_explicit_tilemap:{layout_name}",
                                    width=sheet_width,
                                    height=sheet_height,
                                    **layout_metadata,
                                )
                                variant_x4_paths = _write_readable_x4_image(
                                    root,
                                    entries,
                                    variant_stem,
                                    image,
                                    kind_base="native_pointer_table_tilesheet_palette",
                                    export_common_formats=True,
                                    palette_bgr555=palette,
                                    palette_addr=palette_addr,
                                    palette_role=f"{name}_{palette_name}_{layout_name}_tile_sheet_palette_scaled_for_inspection",
                                    transparent_index=0,
                                    write_pgm=False,
                                    table_name=name,
                                    table_addr=f"0x{table_addr:08X}",
                                    resource_id=resource_id,
                                    resource_addr=f"0x{int(ptr):08X}",
                                    tile_count=tile_count,
                                    tile_columns=columns,
                                    tile_rows=rows,
                                    bits_per_pixel=resource_bits_per_pixel,
                                    table_bits_per_pixel=bits_per_pixel,
                                    layout_role=layout_role,
                                    exact_palette_source=f"native_explicit_tilemap:{layout_name}",
                                    width=sheet_width,
                                    height=sheet_height,
                                    **layout_metadata,
                                )
                                tile_sheet_palette_variant_paths.append({
                                    "palette_set": palette_name,
                                    "bmp_path": f"{variant_stem}.bmp",
                                    "png_path": f"{variant_stem}.png",
                                    "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                                    "x4_png_path": str(variant_x4_paths.get("png_path", "")),
                                    "palette_addr": f"0x{palette_addr:08X}",
                                    "exact_palette_source": f"native_explicit_tilemap:{layout_name}",
                                })
                    item.update({
                        "tile_count": tile_count,
                        "tile_columns": columns,
                        "tile_rows": rows,
                        "tile_sheet_pgm_path": f"{table_stem}/tile_sheets/resource_{resource_id:02d}.pgm",
                        "tile_sheet_bmp_path": f"{table_stem}/tile_sheets/resource_{resource_id:02d}.bmp" if export_common_formats else "",
                        "tile_sheet_png_path": f"{table_stem}/tile_sheets/resource_{resource_id:02d}.png" if export_common_formats else "",
                        "tile_sheet_x4_pgm_path": str(tile_sheet_x4_paths.get("pgm_path", "")),
                        "tile_sheet_x4_bmp_path": str(tile_sheet_x4_paths.get("bmp_path", "")),
                        "tile_sheet_x4_png_path": str(tile_sheet_x4_paths.get("png_path", "")),
                        "tile_sheet_palette_variant_paths": tile_sheet_palette_variant_paths,
                        "layout_role": layout_role,
                        "tile_bits_per_pixel": resource_bits_per_pixel,
                        **layout_metadata,
                    })
            resources.append(item)

        screen_images: list[dict[str, Any]] = []
        for pair_id in range(pointer_count - 1):
            if pair_id in explicit_pair_ids:
                continue
            tile_addr = int(pointers[pair_id])
            map_addr = int(pointers[pair_id + 1])
            tile_size = int(sizes.get(tile_addr, 0))
            map_size = int(sizes.get(map_addr, 0))
            if map_size != GBA_NATIVE_SCREEN_MAP_BYTES or tile_size <= 0:
                continue
            tile_payload = _rom_slice(rom, tile_addr, tile_size)
            tile_unit = GBA_8BPP_TILE_BYTES if bits_per_pixel == 8 else int(_battle_rom.GBA_4BPP_TILE_BYTES)
            if len(tile_payload) % tile_unit:
                continue
            map_payload = _rom_slice(rom, map_addr, GBA_NATIVE_SCREEN_MAP_BYTES)
            image = _render_tilemap_image(tile_payload, map_payload, bits_per_pixel=bits_per_pixel)
            tile_count = len(tile_payload) // tile_unit
            for palette_set in palette_sets:
                palette_name = str(palette_set["name"])
                palette = tuple(int(v) for v in tuple(palette_set["bgr555"]))
                stem = f"{table_stem}/screens/pair_{pair_id:02d}_{palette_name}"
                _write_palette_image(
                    root,
                    entries,
                    stem,
                    image,
                    kind_base="native_pointer_table_screen",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(palette_set["first_palette_addr"]),
                    palette_role=f"{name}_{palette_name}_combined_native_palette_windows",
                    transparent_index=None,
                    table_name=name,
                    table_addr=f"0x{table_addr:08X}",
                    tile_resource_id=pair_id,
                    map_resource_id=pair_id + 1,
                    tile_resource_addr=f"0x{tile_addr:08X}",
                    map_resource_addr=f"0x{map_addr:08X}",
                    bits_per_pixel=bits_per_pixel,
                    tile_count=tile_count,
                    map_width_tiles=GBA_NATIVE_SCREEN_TILE_COLUMNS,
                    map_height_tiles=GBA_NATIVE_SCREEN_TILE_ROWS,
                    layout_role="native_30x20_tilemap_screen",
                    width=GBA_NATIVE_SCREEN_PIXEL_WIDTH,
                    height=GBA_NATIVE_SCREEN_PIXEL_HEIGHT,
                )
                screen_images.append({
                    "pair_id": pair_id,
                    "palette_set": palette_name,
                    "pgm_path": f"{stem}.pgm",
                    "bmp_path": f"{stem}.bmp" if export_common_formats else "",
                    "png_path": f"{stem}.png" if export_common_formats else "",
                    "tile_resource_id": pair_id,
                    "map_resource_id": pair_id + 1,
                    "tile_resource_addr": f"0x{tile_addr:08X}",
                    "map_resource_addr": f"0x{map_addr:08X}",
                    "bits_per_pixel": bits_per_pixel,
                    "width": GBA_NATIVE_SCREEN_PIXEL_WIDTH,
                    "height": GBA_NATIVE_SCREEN_PIXEL_HEIGHT,
                })

        explicit_tilemap_images: list[dict[str, Any]] = []
        for layout in explicit_tilemap_specs:
            layout_name = str(layout["name"])
            tile_resource_id = int(layout["tile_resource_id"])
            map_resource_id = int(layout["map_resource_id"])
            if not (0 <= tile_resource_id < len(pointers) and 0 <= map_resource_id < len(pointers)):
                raise ValueError(f"{name} explicit tilemap layout references resource outside table: {layout!r}")
            tile_addr = int(pointers[tile_resource_id])
            map_addr = int(pointers[map_resource_id])
            tile_size = int(sizes.get(tile_addr, 0))
            map_size = int(sizes.get(map_addr, 0))
            width_tiles = int(layout["width_tiles"])
            height_tiles = int(layout["height_tiles"])
            map_byte_count = width_tiles * height_tiles * 2
            resource_bits_per_pixel = int(layout["bits_per_pixel"])
            tile_unit = GBA_8BPP_TILE_BYTES if resource_bits_per_pixel == 8 else int(_battle_rom.GBA_4BPP_TILE_BYTES)
            if tile_size <= 0:
                raise ValueError(f"{name} explicit tilemap tile resource {tile_resource_id} has no payload")
            if map_size != map_byte_count:
                raise ValueError(
                    f"{name} explicit tilemap map resource {map_resource_id} size mismatch: "
                    f"0x{map_size:X} != 0x{map_byte_count:X}"
                )
            tile_payload = _rom_slice(rom, tile_addr, tile_size)
            if len(tile_payload) % tile_unit:
                raise ValueError(
                    f"{name} explicit tilemap tile resource {tile_resource_id} "
                    f"is not aligned to {resource_bits_per_pixel}bpp tiles"
                )
            map_payload = _rom_slice(rom, map_addr, map_byte_count)
            image = _render_tilemap_image(
                tile_payload,
                map_payload,
                bits_per_pixel=resource_bits_per_pixel,
                width_tiles=width_tiles,
                height_tiles=height_tiles,
            )
            tile_count = len(tile_payload) // tile_unit
            variant_paths: list[dict[str, Any]] = []
            layout_palette_sets = (
                _native_materialized_palette_sets(rom, tuple(layout["palette_sets"]))
                if "palette_sets" in layout
                else palette_sets
            )
            screen_layout_role = str(layout.get("screen_layout_role", "native_bg_table_08285430_explicit_tilemap_screen"))
            for palette_set in layout_palette_sets:
                palette_name = str(palette_set["name"])
                palette = tuple(int(v) for v in tuple(palette_set["bgr555"]))
                stem = f"{table_stem}/screens_explicit/{layout_name}_{palette_name}"
                screen_width = width_tiles * 8
                screen_height = height_tiles * 8
                _write_palette_image(
                    root,
                    entries,
                    stem,
                    image,
                    kind_base="native_pointer_table_explicit_screen",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(palette_set["first_palette_addr"]),
                    palette_role=f"{name}_{palette_name}_explicit_native_palette_windows",
                    transparent_index=None,
                    table_name=name,
                    table_addr=f"0x{table_addr:08X}",
                    tile_resource_id=tile_resource_id,
                    map_resource_id=map_resource_id,
                    tile_resource_addr=f"0x{tile_addr:08X}",
                    map_resource_addr=f"0x{map_addr:08X}",
                    bits_per_pixel=resource_bits_per_pixel,
                    table_bits_per_pixel=bits_per_pixel,
                    tile_count=tile_count,
                    map_width_tiles=width_tiles,
                    map_height_tiles=height_tiles,
                    layout_role=screen_layout_role,
                    width=screen_width,
                    height=screen_height,
                )
                screen_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    stem,
                    image,
                    kind_base="native_pointer_table_explicit_screen",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(palette_set["first_palette_addr"]),
                    palette_role=f"{name}_{palette_name}_explicit_native_palette_windows_scaled_for_inspection",
                    transparent_index=None,
                    write_pgm=False,
                    table_name=name,
                    table_addr=f"0x{table_addr:08X}",
                    tile_resource_id=tile_resource_id,
                    map_resource_id=map_resource_id,
                    tile_resource_addr=f"0x{tile_addr:08X}",
                    map_resource_addr=f"0x{map_addr:08X}",
                    bits_per_pixel=resource_bits_per_pixel,
                    table_bits_per_pixel=bits_per_pixel,
                    tile_count=tile_count,
                    map_width_tiles=width_tiles,
                    map_height_tiles=height_tiles,
                    layout_role=screen_layout_role,
                    width=screen_width,
                    height=screen_height,
                )
                variant_paths.append({
                    "palette_set": palette_name,
                    "pgm_path": f"{stem}.pgm",
                    "bmp_path": f"{stem}.bmp" if export_common_formats else "",
                    "png_path": f"{stem}.png" if export_common_formats else "",
                    "x4_bmp_path": str(screen_x4_paths.get("bmp_path", "")),
                    "x4_png_path": str(screen_x4_paths.get("png_path", "")),
                    "palette_windows": list(palette_set.get("windows", [])),
                })
            explicit_tilemap_images.append({
                "name": layout_name,
                "tile_resource_id": tile_resource_id,
                "map_resource_id": map_resource_id,
                "tile_resource_addr": f"0x{tile_addr:08X}",
                "map_resource_addr": f"0x{map_addr:08X}",
                "bits_per_pixel": resource_bits_per_pixel,
                "table_bits_per_pixel": bits_per_pixel,
                "tile_count": tile_count,
                "map_width_tiles": width_tiles,
                "map_height_tiles": height_tiles,
                "width": width_tiles * 8,
                "height": height_tiles * 8,
                "layout_role": screen_layout_role,
                "palette_variant_paths": variant_paths,
            })

        partial_tilemap_images: list[dict[str, Any]] = []
        for layout in _native_partial_tilemap_specs(name):
            tile_resource_id = int(layout["tile_resource_id"])
            map_resource_id = int(layout["map_resource_id"])
            if not (0 <= tile_resource_id < len(pointers) and 0 <= map_resource_id < len(pointers)):
                raise ValueError(f"{name} partial tilemap layout references resource outside table: {layout!r}")
            tile_addr = int(pointers[tile_resource_id])
            map_addr = int(pointers[map_resource_id])
            tile_size = int(sizes.get(tile_addr, 0))
            map_size = int(sizes.get(map_addr, 0))
            width_tiles = int(layout["width_tiles"])
            height_tiles = int(layout["height_tiles"])
            expected_map_size = width_tiles * height_tiles * 2
            if tile_size <= 0:
                raise ValueError(f"{name} partial tilemap tile resource {tile_resource_id} has no payload")
            if map_size < expected_map_size:
                raise ValueError(
                    f"{name} partial tilemap map resource {map_resource_id} too short: "
                    f"need 0x{expected_map_size:X}, got 0x{map_size:X}"
                )
            tile_payload = _rom_slice(rom, tile_addr, tile_size)
            map_payload = _rom_slice(rom, map_addr, expected_map_size)
            tile_unit = GBA_8BPP_TILE_BYTES if bits_per_pixel == 8 else int(_battle_rom.GBA_4BPP_TILE_BYTES)
            if len(tile_payload) % tile_unit:
                raise ValueError(f"{name} partial tilemap tile resource {tile_resource_id} has non-tile payload")
            image = _render_tilemap_image(
                tile_payload,
                map_payload,
                bits_per_pixel=bits_per_pixel,
                width_tiles=width_tiles,
                height_tiles=height_tiles,
                tile_base=int(layout["tile_base"]),
            )
            layout_name = str(layout["name"])
            stem = f"{table_stem}/display_maps/{layout_name}"
            tile_count = len(tile_payload) // tile_unit
            _write_palette_image(
                root,
                entries,
                stem,
                image,
                kind_base="native_pointer_table_partial_tilemap",
                export_common_formats=False,
                max_value=255,
                table_name=name,
                table_addr=f"0x{table_addr:08X}",
                tile_resource_id=tile_resource_id,
                map_resource_id=map_resource_id,
                tile_resource_addr=f"0x{tile_addr:08X}",
                map_resource_addr=f"0x{map_addr:08X}",
                bits_per_pixel=bits_per_pixel,
                tile_base=int(layout["tile_base"]),
                tile_count=tile_count,
                map_width_tiles=width_tiles,
                map_height_tiles=height_tiles,
                screen_x_tiles=int(layout["screen_x_tiles"]),
                screen_y_tiles=int(layout["screen_y_tiles"]),
                layout_role="native_partial_tilemap_from_080014c4",
                source_call_addr=f"0x{int(layout['source_call_addr']):08X}",
                tilemap_call_addr=f"0x{int(layout['tilemap_call_addr']):08X}",
                width=width_tiles * 8,
                height=height_tiles * 8,
            )
            variant_paths: list[dict[str, Any]] = []
            for palette_set in palette_sets:
                palette_name = str(palette_set["name"])
                raw_windows = tuple(tuple(int(v) for v in window) for window in tuple(palette_set["raw_windows"]))
                palette_bank = int(layout["palette_bank"])
                rebased_windows = _palette_windows_rebased_to_4bpp_bank(raw_windows, palette_bank)
                palette = _combined_bgr555_palette(rom, rebased_windows)
                variant_stem = f"{stem}_{palette_name}"
                display_width = width_tiles * 8
                display_height = height_tiles * 8
                _write_palette_image(
                    root,
                    entries,
                    variant_stem,
                    image,
                    kind_base="native_pointer_table_partial_tilemap_palette",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(raw_windows[0][1]),
                    palette_role=f"{name}_{palette_name}_palette_bank_{palette_bank}_partial_tilemap",
                    transparent_index=palette_bank << 4,
                    write_pgm=False,
                    table_name=name,
                    table_addr=f"0x{table_addr:08X}",
                    tile_resource_id=tile_resource_id,
                    map_resource_id=map_resource_id,
                    tile_resource_addr=f"0x{tile_addr:08X}",
                    map_resource_addr=f"0x{map_addr:08X}",
                    bits_per_pixel=bits_per_pixel,
                    tile_base=int(layout["tile_base"]),
                    tile_count=tile_count,
                    map_width_tiles=width_tiles,
                    map_height_tiles=height_tiles,
                    screen_x_tiles=int(layout["screen_x_tiles"]),
                    screen_y_tiles=int(layout["screen_y_tiles"]),
                    palette_bank=palette_bank,
                    layout_role="native_partial_tilemap_from_080014c4",
                    source_call_addr=f"0x{int(layout['source_call_addr']):08X}",
                    tilemap_call_addr=f"0x{int(layout['tilemap_call_addr']):08X}",
                    width=display_width,
                    height=display_height,
                )
                variant_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    variant_stem,
                    image,
                    kind_base="native_pointer_table_partial_tilemap_palette",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(raw_windows[0][1]),
                    palette_role=f"{name}_{palette_name}_palette_bank_{palette_bank}_partial_tilemap_scaled_for_inspection",
                    transparent_index=palette_bank << 4,
                    write_pgm=False,
                    table_name=name,
                    table_addr=f"0x{table_addr:08X}",
                    tile_resource_id=tile_resource_id,
                    map_resource_id=map_resource_id,
                    tile_resource_addr=f"0x{tile_addr:08X}",
                    map_resource_addr=f"0x{map_addr:08X}",
                    bits_per_pixel=bits_per_pixel,
                    tile_base=int(layout["tile_base"]),
                    tile_count=tile_count,
                    map_width_tiles=width_tiles,
                    map_height_tiles=height_tiles,
                    screen_x_tiles=int(layout["screen_x_tiles"]),
                    screen_y_tiles=int(layout["screen_y_tiles"]),
                    palette_bank=palette_bank,
                    layout_role="native_partial_tilemap_from_080014c4",
                    source_call_addr=f"0x{int(layout['source_call_addr']):08X}",
                    tilemap_call_addr=f"0x{int(layout['tilemap_call_addr']):08X}",
                    width=display_width,
                    height=display_height,
                )
                variant_paths.append({
                    "palette_set": palette_name,
                    "bmp_path": f"{variant_stem}.bmp" if export_common_formats else "",
                    "png_path": f"{variant_stem}.png" if export_common_formats else "",
                    "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                    "x4_png_path": str(variant_x4_paths.get("png_path", "")),
                })
            partial_tilemap_images.append({
                "name": layout_name,
                "pgm_path": f"{stem}.pgm",
                "tile_resource_id": tile_resource_id,
                "map_resource_id": map_resource_id,
                "tile_resource_addr": f"0x{tile_addr:08X}",
                "map_resource_addr": f"0x{map_addr:08X}",
                "bits_per_pixel": bits_per_pixel,
                "tile_base": int(layout["tile_base"]),
                "tile_count": tile_count,
                "map_width_tiles": width_tiles,
                "map_height_tiles": height_tiles,
                "screen_x_tiles": int(layout["screen_x_tiles"]),
                "screen_y_tiles": int(layout["screen_y_tiles"]),
                "width": width_tiles * 8,
                "height": height_tiles * 8,
                "layout_role": "native_partial_tilemap_from_080014c4",
                "source_call_addr": f"0x{int(layout['source_call_addr']):08X}",
                "tilemap_call_addr": f"0x{int(layout['tilemap_call_addr']):08X}",
                "palette_variant_paths": variant_paths,
            })

        _write_json(
            root,
            entries,
            f"{table_stem}/resources.json",
            {
                "table_name": name,
                "table_addr": f"0x{table_addr:08X}",
                "pointer_count": pointer_count,
                "bits_per_pixel": bits_per_pixel,
                "resources": resources,
                "palette_sets": [
                    {k: v for k, v in palette_set.items() if k != "bgr555"}
                    for palette_set in palette_sets
                ],
                "screen_images": screen_images,
                "explicit_tilemap_images": explicit_tilemap_images,
                "partial_tilemap_images": partial_tilemap_images,
            },
            kind="native_pointer_table_index",
            table_name=name,
            pointer_count=pointer_count,
            rendered_screen_count=len(screen_images),
            rendered_explicit_tilemap_count=len(explicit_tilemap_images),
            rendered_partial_tilemap_count=len(partial_tilemap_images),
        )
        master_index.append({
            "table_name": name,
            "table_addr": f"0x{table_addr:08X}",
            "pointer_count": pointer_count,
            "bits_per_pixel": bits_per_pixel,
            "resource_index_path": f"{table_stem}/resources.json",
            "rendered_screen_count": len(screen_images),
            "rendered_explicit_tilemap_count": len(explicit_tilemap_images),
            "rendered_partial_tilemap_count": len(partial_tilemap_images),
        })
    _write_json(
        root,
        entries,
        "graphics/native_display/resources.json",
        master_index,
        kind="native_display_resource_index",
        table_count=len(master_index),
        rendered_screen_count=sum(int(item["rendered_screen_count"]) for item in master_index),
        rendered_explicit_tilemap_count=sum(int(item["rendered_explicit_tilemap_count"]) for item in master_index),
        rendered_partial_tilemap_count=sum(int(item["rendered_partial_tilemap_count"]) for item in master_index),
    )


def _extract_native_tilemap_copy_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    copy_specs = _scan_native_tilemap_copies(rom)
    render_specs_by_map: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    for spec in GBA_NATIVE_TILEMAP_COPY_RENDER_SPECS:
        key = (int(spec["map_addr"]), int(spec["width_tiles"]), int(spec["height_tiles"]))
        render_specs_by_map.setdefault(key, []).append(spec)

    table_stem = "graphics/native_tilemap_copies"
    resource_index: list[dict[str, Any]] = []
    tile_source_paths_by_key: dict[tuple[int, int, int], dict[str, Any]] = {}
    for copy_id, copy in enumerate(copy_specs):
        source_addr = int(copy["source_addr"])
        width_tiles = int(copy["width_tiles"])
        height_tiles = int(copy["height_tiles"])
        byte_count = int(copy["byte_count"])
        payload = _rom_slice(rom, source_addr, byte_count)
        stem = f"{table_stem}/maps/map_{copy_id:03d}_src_{source_addr:08X}_{width_tiles}x{height_tiles}"
        raw_path = f"{stem}.bgmap.bin"
        _write_bytes(
            root,
            entries,
            raw_path,
            payload,
            kind="native_tilemap_copy_bgmap",
            source_addr=f"0x{source_addr:08X}",
            width_tiles=width_tiles,
            height_tiles=height_tiles,
            byte_count=byte_count,
            call_count=len(tuple(copy["calls"])),
            layout_role="native_080014c4_bg_tilemap_copy",
        )

        tilemap_entries = _tilemap_copy_entries(payload, width_tiles=width_tiles, height_tiles=height_tiles)
        summary = _tilemap_copy_summary(tilemap_entries)
        tile_index_stem = f"{stem}_tile_indices"
        tile_index_image = _tilemap_copy_index_image(tilemap_entries, width_tiles=width_tiles, height_tiles=height_tiles)
        _write_palette_image(
            root,
            entries,
            tile_index_stem,
            tile_index_image,
            kind_base="native_tilemap_copy_tile_index",
            export_common_formats=export_common_formats,
            max_value=1023,
            source_addr=f"0x{source_addr:08X}",
            width_tiles=width_tiles,
            height_tiles=height_tiles,
            layout_role="native_080014c4_bg_tilemap_tile_index_visualization",
            width=width_tiles * 8,
            height=height_tiles * 8,
        )

        palette_bank_stem = f"{stem}_palette_banks"
        palette_bank_image = _tilemap_copy_palette_bank_image(tilemap_entries, width_tiles=width_tiles, height_tiles=height_tiles)
        _write_palette_image(
            root,
            entries,
            palette_bank_stem,
            palette_bank_image,
            kind_base="native_tilemap_copy_palette_bank",
            export_common_formats=export_common_formats,
            max_value=15,
            source_addr=f"0x{source_addr:08X}",
            width_tiles=width_tiles,
            height_tiles=height_tiles,
            layout_role="native_080014c4_bg_tilemap_palette_bank_visualization",
            width=width_tiles * 8,
            height=height_tiles * 8,
        )

        rendered_paths: list[dict[str, Any]] = []
        for render_spec in render_specs_by_map.get((source_addr, width_tiles, height_tiles), []):
            bits_per_pixel = int(render_spec["bits_per_pixel"])
            tile_unit = GBA_8BPP_TILE_BYTES if bits_per_pixel == 8 else int(_battle_rom.GBA_4BPP_TILE_BYTES)
            tile_count = int(render_spec["tile_count"])
            tile_addr = int(render_spec["tile_addr"])
            tile_payload = _rom_slice(rom, tile_addr, tile_count * tile_unit)
            tile_source_key = (tile_addr, tile_count, bits_per_pixel)
            tile_source_paths = tile_source_paths_by_key.get(tile_source_key)
            if tile_source_paths is None:
                tile_source_stem = f"{table_stem}/tile_sources/src_{tile_addr:08X}_count_{tile_count:03d}_{bits_per_pixel}bpp"
                raw_suffix = ".8bpp.bin" if bits_per_pixel == 8 else ".4bpp.bin"
                raw_kind = "native_tilemap_copy_tile_source_8bpp" if bits_per_pixel == 8 else "native_tilemap_copy_tile_source_4bpp"
                raw_path_for_tile_source = f"{tile_source_stem}{raw_suffix}"
                _write_bytes(
                    root,
                    entries,
                    raw_path_for_tile_source,
                    tile_payload,
                    kind=raw_kind,
                    source_addr=f"0x{tile_addr:08X}",
                    byte_count=len(tile_payload),
                    tile_count=tile_count,
                    bits_per_pixel=bits_per_pixel,
                    layout_role="native_080014c4_tilemap_copy_tile_source",
                )
                columns = _native_tile_sheet_columns(
                    tile_count,
                    bits_per_pixel=bits_per_pixel,
                    source_addr=tile_addr,
                )
                layout_role = _native_tile_sheet_layout_role(
                    "native_080014c4_tilemap_copy_tile_source_linear_layout",
                    tile_count=tile_count,
                    bits_per_pixel=bits_per_pixel,
                    source_addr=tile_addr,
                )
                tile_source_image = _native_tile_sheet_image(
                    tile_payload,
                    bits_per_pixel=bits_per_pixel,
                    columns=columns,
                    layout_role=layout_role,
                )
                _write_palette_image(
                    root,
                    entries,
                    tile_source_stem,
                    tile_source_image,
                    kind_base="native_tilemap_copy_tile_source",
                    export_common_formats=export_common_formats,
                    max_value=255 if bits_per_pixel == 8 else 15,
                    source_addr=f"0x{tile_addr:08X}",
                    tile_count=tile_count,
                    bits_per_pixel=bits_per_pixel,
                    tile_columns=columns,
                    tile_rows=(tile_count + columns - 1) // columns,
                    width=len(tile_source_image[0]) if tile_source_image else 0,
                    height=len(tile_source_image),
                    layout_role=layout_role,
                    **_native_tile_sheet_layout_metadata(layout_role),
                )
                readable_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    tile_source_stem,
                    tile_source_image,
                    kind_base="native_tilemap_copy_tile_source",
                    export_common_formats=export_common_formats,
                    max_value=255 if bits_per_pixel == 8 else 15,
                    source_addr=f"0x{tile_addr:08X}",
                    tile_count=tile_count,
                    bits_per_pixel=bits_per_pixel,
                    tile_columns=columns,
                    tile_rows=(tile_count + columns - 1) // columns,
                    width=len(tile_source_image[0]) if tile_source_image else 0,
                    height=len(tile_source_image),
                    layout_role=layout_role,
                    **_native_tile_sheet_layout_metadata(layout_role),
                )
                tile_source_paths = {
                    "raw_path": raw_path_for_tile_source,
                    "pgm_path": f"{tile_source_stem}.pgm",
                    "bmp_path": f"{tile_source_stem}.bmp" if export_common_formats else "",
                    "png_path": f"{tile_source_stem}.png" if export_common_formats else "",
                    "x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
                    "x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
                    "x4_png_path": str(readable_x4_paths.get("png_path", "")),
                    "tile_columns": columns,
                    "tile_rows": (tile_count + columns - 1) // columns,
                    "layout_role": layout_role,
                }
                tile_source_paths_by_key[tile_source_key] = tile_source_paths
            rendered = _render_tilemap_image(
                tile_payload,
                payload,
                bits_per_pixel=bits_per_pixel,
                width_tiles=width_tiles,
                height_tiles=height_tiles,
                tile_base=int(render_spec["tile_base"]),
            )
            windows = tuple(tuple(int(v) for v in window) for window in tuple(render_spec["palette_windows"]))
            palette = _combined_bgr555_palette(rom, windows)
            render_name = str(render_spec["name"])
            render_stem = f"{table_stem}/rendered/{render_name}"
            _write_palette_image(
                root,
                entries,
                render_stem,
                rendered,
                kind_base="native_tilemap_copy_render",
                export_common_formats=export_common_formats,
                max_value=255,
                palette_bgr555=palette,
                palette_addr=int(windows[0][1]),
                palette_role=f"native_080014c4_tilemap_copy_{render_name}",
                transparent_index=None,
                source_addr=f"0x{source_addr:08X}",
                tile_source_addr=f"0x{tile_addr:08X}",
                width_tiles=width_tiles,
                height_tiles=height_tiles,
                tile_count=tile_count,
                bits_per_pixel=bits_per_pixel,
                tile_base=int(render_spec["tile_base"]),
                layout_role="native_080014c4_bg_tilemap_render",
                source_call_addr=f"0x{int(render_spec['source_call_addr']):08X}",
                tile_load_call_addr=f"0x{int(render_spec['tile_load_call_addr']):08X}",
                palette_load_call_addr=f"0x{int(render_spec['palette_load_call_addr']):08X}",
                width=width_tiles * 8,
                height=height_tiles * 8,
            )
            rendered_paths.append({
                "name": render_name,
                "pgm_path": f"{render_stem}.pgm",
                "bmp_path": f"{render_stem}.bmp" if export_common_formats else "",
                "png_path": f"{render_stem}.png" if export_common_formats else "",
                "tile_source_addr": f"0x{tile_addr:08X}",
                "tile_count": tile_count,
                "bits_per_pixel": bits_per_pixel,
                "tile_base": int(render_spec["tile_base"]),
                "palette_windows": _palette_window_metadata(windows),
                "tile_source_raw_path": str(tile_source_paths["raw_path"]),
                "tile_source_pgm_path": str(tile_source_paths["pgm_path"]),
                "tile_source_bmp_path": str(tile_source_paths["bmp_path"]),
                "tile_source_png_path": str(tile_source_paths["png_path"]),
                "tile_source_x4_pgm_path": str(tile_source_paths["x4_pgm_path"]),
                "tile_source_x4_bmp_path": str(tile_source_paths["x4_bmp_path"]),
                "tile_source_x4_png_path": str(tile_source_paths["x4_png_path"]),
            })

        call_records = [
            {
                "call_addr": f"0x{int(call['call_addr']):08X}",
                "bg_id": int(call["bg_id"]),
                "screen_x_tiles": int(call["screen_x_tiles"]),
                "screen_y_tiles": int(call["screen_y_tiles"]),
                "arg3": int(call["arg3"]),
            }
            for call in tuple(copy["calls"])
        ]
        metadata = {
            "resource_id": copy_id,
            "source_addr": f"0x{source_addr:08X}",
            "width_tiles": width_tiles,
            "height_tiles": height_tiles,
            "pixel_width": width_tiles * 8,
            "pixel_height": height_tiles * 8,
            "byte_count": byte_count,
            "raw_path": raw_path,
            "tile_index_pgm_path": f"{tile_index_stem}.pgm",
            "tile_index_bmp_path": f"{tile_index_stem}.bmp" if export_common_formats else "",
            "tile_index_png_path": f"{tile_index_stem}.png" if export_common_formats else "",
            "palette_bank_pgm_path": f"{palette_bank_stem}.pgm",
            "palette_bank_bmp_path": f"{palette_bank_stem}.bmp" if export_common_formats else "",
            "palette_bank_png_path": f"{palette_bank_stem}.png" if export_common_formats else "",
            "summary": summary,
            "calls": call_records,
            "rendered_paths": rendered_paths,
            "layout_role": "native_080014c4_bg_tilemap_copy",
        }
        _write_json(
            root,
            entries,
            f"{stem}.json",
            metadata,
            kind="native_tilemap_copy_json",
            source_addr=f"0x{source_addr:08X}",
            width_tiles=width_tiles,
            height_tiles=height_tiles,
            call_count=len(call_records),
            rendered_count=len(rendered_paths),
        )
        resource_index.append(metadata)

    _write_json(
        root,
        entries,
        f"{table_stem}/resources.json",
        {
            "copy_function_addr": f"0x{GBA_NATIVE_TILEMAP_COPY_TARGET:08X}",
            "resource_count": len(resource_index),
            "rendered_count": sum(len(item["rendered_paths"]) for item in resource_index),
            "resources": resource_index,
        },
        kind="native_tilemap_copy_index",
        resource_count=len(resource_index),
        rendered_count=sum(len(item["rendered_paths"]) for item in resource_index),
    )


def _write_native_direct_memcpy_data_common(
    root: Path,
    entries: list[dict[str, Any]],
    stem: str,
    payload: bytes,
    *,
    source_addr: int,
    call_addr: int,
    target_addr: int,
    dst: int,
    export_common_formats: bool,
) -> dict[str, Any]:
    layout = GBA_NATIVE_DIRECT_MEMCPY_DATA_LAYOUTS.get(int(source_addr))
    if layout is None:
        return {}
    fmt = str(layout["format"])
    role = str(layout["role"])
    common_paths: dict[str, Any] = {
        "data_format": fmt,
        "data_role": role,
    }
    common_metadata = {
        "source_addr": f"0x{int(source_addr):08X}",
        "call_addr": f"0x{int(call_addr):08X}",
        "target_addr": f"0x{int(target_addr):08X}",
        "dst": int(dst),
        "byte_count": len(payload),
        "data_role": role,
    }
    if fmt == "ascii_text":
        encoding = str(layout.get("encoding", "ascii"))
        text = payload.rstrip(b"\x00").decode(encoding)
        text_path = f"{stem}.txt"
        _write_bytes(
            root,
            entries,
            text_path,
            (text + "\n").encode("utf-8"),
            kind="native_direct_memcpy_ascii_txt",
            data_format=fmt,
            encoding="utf-8",
            decoded_from=encoding,
            **common_metadata,
        )
        common_paths["txt_path"] = text_path
    elif fmt == "u8_matrix":
        width = int(layout["width"])
        height = int(layout["height"])
        if len(payload) != width * height:
            raise ValueError(
                f"native direct memcpy matrix 0x{int(source_addr):08X} size mismatch: "
                f"0x{len(payload):X} != 0x{width * height:X}"
            )
        matrix = tuple(tuple(int(payload[y * width + x]) for x in range(width)) for y in range(height))
        columns = ["row"] + [f"col_{x:02d}" for x in range(width)]
        rows = [
            {"row": y, **{f"col_{x:02d}": matrix[y][x] for x in range(width)}}
            for y in range(height)
        ]
        tsv_path = f"{stem}.tsv"
        _write_tsv_dicts(
            root,
            entries,
            tsv_path,
            rows,
            columns,
            kind="native_direct_memcpy_u8_matrix_tsv",
            data_format=fmt,
            width=width,
            height=height,
            **common_metadata,
        )
        scale = int(layout.get("scale", 1))
        image = _scale_index_image(matrix, scale=scale)
        _write_palette_image(
            root,
            entries,
            stem,
            image,
            kind_base="native_direct_memcpy_u8_matrix",
            export_common_formats=export_common_formats,
            max_value=max(1, max(payload)),
            write_pgm=True,
            data_format=fmt,
            width=width * scale,
            height=height * scale,
            matrix_width=width,
            matrix_height=height,
            matrix_scale=scale,
            **common_metadata,
        )
        readable_x4_paths = _write_readable_x4_image(
            root,
            entries,
            stem,
            image,
            kind_base="native_direct_memcpy_u8_matrix",
            export_common_formats=export_common_formats,
            max_value=max(1, max(payload)),
            data_format=fmt,
            width=width * scale,
            height=height * scale,
            matrix_width=width,
            matrix_height=height,
            matrix_scale=scale,
            **common_metadata,
        )
        common_paths.update({
            "tsv_path": tsv_path,
            "pgm_path": f"{stem}.pgm",
            "bmp_path": f"{stem}.bmp" if export_common_formats else "",
            "png_path": f"{stem}.png" if export_common_formats else "",
            "x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
            "x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
            "x4_png_path": str(readable_x4_paths.get("png_path", "")),
            "matrix_width": width,
            "matrix_height": height,
            "matrix_scale": scale,
        })
    elif fmt == "u16le_table":
        if len(payload) % 2:
            raise ValueError(f"native direct memcpy u16 table 0x{int(source_addr):08X} has odd byte count")
        values = tuple(int.from_bytes(payload[i:i + 2], "little") for i in range(0, len(payload), 2))
        rows = [
            {
                "index": idx,
                "byte_offset": idx * 2,
                "u16_hex": f"0x{value:04X}",
                "u16_dec": value,
                "low_10_bits_hex": f"0x{value & 0x03FF:03X}",
                "bit_10": 1 if value & 0x0400 else 0,
                "bit_11": 1 if value & 0x0800 else 0,
                "high_nibble": (value >> 12) & 0x0F,
            }
            for idx, value in enumerate(values)
        ]
        tsv_path = f"{stem}.u16le.tsv"
        _write_tsv_dicts(
            root,
            entries,
            tsv_path,
            rows,
            ("index", "byte_offset", "u16_hex", "u16_dec", "low_10_bits_hex", "bit_10", "bit_11", "high_nibble"),
            kind="native_direct_memcpy_u16le_table_tsv",
            data_format=fmt,
            word_count=len(values),
            **common_metadata,
        )
        common_paths.update({
            "tsv_path": tsv_path,
            "word_count": len(values),
        })
    else:
        raise ValueError(f"unsupported native direct memcpy data format: {fmt}")
    return common_paths


def _extract_native_direct_load_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    loads = _scan_native_direct_loads(rom)
    index: list[dict[str, Any]] = []
    for item in loads:
        kind = str(item["kind"])
        source_addr = int(item["source_addr"])
        unit_count = int(item["unit_count"])
        call_addr = int(item["call_addr"])
        target_addr = int(item["target_addr"])
        dst = int(item["dst"])
        stem = f"graphics/native_direct_loads/{kind}/src_{source_addr:08X}_count_{unit_count:03d}"
        if kind == "palette":
            palette = _read_bgr555_palette(rom, source_addr, color_count=unit_count)
            _write_bgr555_palette(
                root,
                entries,
                stem,
                palette,
                palette_addr=source_addr,
                role=f"native_direct_palette_call_{call_addr:08X}_target_{target_addr:08X}",
                kind="native_direct_palette_load",
                export_common_formats=export_common_formats,
            )
            index.append({
                "kind": kind,
                "source_addr": f"0x{source_addr:08X}",
                "call_addr": f"0x{call_addr:08X}",
                "target_addr": f"0x{target_addr:08X}",
                "dst": dst,
                "color_count": unit_count,
                "palette_path": f"{stem}.bgr555.bin",
                "palette_json_path": f"{stem}.json",
            })
        elif kind == "tile":
            payload = _rom_slice(rom, source_addr, unit_count * int(_battle_rom.GBA_4BPP_TILE_BYTES))
            raw_path = f"{stem}.4bpp.bin"
            _write_bytes(
                root,
                entries,
                raw_path,
                payload,
                kind="native_direct_tile_load_4bpp",
                source_addr=f"0x{source_addr:08X}",
                call_addr=f"0x{call_addr:08X}",
                target_addr=f"0x{target_addr:08X}",
                dst=dst,
                tile_count=unit_count,
            )
            columns = _native_tile_sheet_columns(unit_count, bits_per_pixel=4, source_addr=source_addr)
            rows = (unit_count + columns - 1) // columns
            layout_role = _native_tile_sheet_layout_role(
                "native_direct_4bpp_tile_order",
                tile_count=unit_count,
                bits_per_pixel=4,
                source_addr=source_addr,
            )
            image = _native_tile_sheet_image(
                payload,
                bits_per_pixel=4,
                columns=columns,
                layout_role=layout_role,
            )
            layout_metadata = _native_tile_sheet_layout_metadata(layout_role)
            _write_palette_image(
                root,
                entries,
                stem,
                image,
                kind_base="native_direct_tile_load",
                export_common_formats=export_common_formats,
                max_value=15,
                source_addr=f"0x{source_addr:08X}",
                call_addr=f"0x{call_addr:08X}",
                target_addr=f"0x{target_addr:08X}",
                dst=dst,
                tile_count=unit_count,
                tile_columns=columns,
                tile_rows=rows,
                layout_role=layout_role,
                width=columns * 8,
                height=rows * 8,
                **layout_metadata,
            )
            readable_x4_paths: dict[str, Any] = {}
            if export_common_formats:
                readable_x4_paths = _write_native_direct_readable_x4_image(
                    root,
                    entries,
                    stem,
                    image,
                    kind_base="native_direct_tile_load",
                    export_common_formats=True,
                    max_value=15,
                    source_addr=f"0x{source_addr:08X}",
                    call_addr=f"0x{call_addr:08X}",
                    target_addr=f"0x{target_addr:08X}",
                    dst=dst,
                    tile_count=unit_count,
                    tile_columns=columns,
                    tile_rows=rows,
                    layout_role=layout_role,
                    width=columns * 8,
                    height=rows * 8,
                    **layout_metadata,
                )
            palette_variant_paths: list[dict[str, Any]] = []
            if export_common_formats:
                for variant in _native_direct_exact_palette_variants(rom, source_addr):
                    variant_name = str(variant["name"])
                    variant_stem = f"{stem}_{variant_name}"
                    palette_addr = int(variant["palette_addr"])
                    _write_palette_image(
                        root,
                        entries,
                        variant_stem,
                        image,
                        kind_base="native_direct_tile_load_palette",
                        export_common_formats=True,
                        palette_bgr555=tuple(int(v) for v in tuple(variant["palette"])),
                        palette_addr=palette_addr,
                        palette_role=str(variant["palette_role"]),
                        transparent_index=0,
                        write_pgm=False,
                        source_addr=f"0x{source_addr:08X}",
                        call_addr=f"0x{call_addr:08X}",
                        target_addr=f"0x{target_addr:08X}",
                        dst=dst,
                        tile_count=unit_count,
                        tile_columns=columns,
                        tile_rows=rows,
                        layout_role=layout_role,
                        exact_palette_source=str(variant["exact_palette_source"]),
                        matched_resource_id=int(variant["matched_resource_id"]),
                        width=columns * 8,
                        height=rows * 8,
                        **layout_metadata,
                    )
                    variant_x4_paths = _write_native_direct_readable_x4_image(
                        root,
                        entries,
                        variant_stem,
                        image,
                        kind_base="native_direct_tile_load_palette",
                        export_common_formats=True,
                        palette_bgr555=tuple(int(v) for v in tuple(variant["palette"])),
                        palette_addr=palette_addr,
                        palette_role=str(variant["palette_role"]),
                        transparent_index=0,
                        write_pgm=False,
                        source_addr=f"0x{source_addr:08X}",
                        call_addr=f"0x{call_addr:08X}",
                        target_addr=f"0x{target_addr:08X}",
                        dst=dst,
                        tile_count=unit_count,
                        tile_columns=columns,
                        tile_rows=rows,
                        layout_role=layout_role,
                        exact_palette_source=str(variant["exact_palette_source"]),
                        matched_resource_id=int(variant["matched_resource_id"]),
                        width=columns * 8,
                        height=rows * 8,
                        **layout_metadata,
                    )
                    palette_variant_paths.append({
                        "name": variant_name,
                        "bmp_path": f"{variant_stem}.bmp",
                        "png_path": f"{variant_stem}.png",
                        "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                        "x4_png_path": str(variant_x4_paths.get("png_path", "")),
                        "palette_addr": f"0x{palette_addr:08X}",
                        "palette_role": str(variant["palette_role"]),
                        "exact_palette_source": str(variant["exact_palette_source"]),
                        "matched_resource_id": int(variant["matched_resource_id"]),
                    })
            index.append({
                "kind": kind,
                "source_addr": f"0x{source_addr:08X}",
                "call_addr": f"0x{call_addr:08X}",
                "target_addr": f"0x{target_addr:08X}",
                "dst": dst,
                "tile_count": unit_count,
                "tile_columns": columns,
                "tile_rows": rows,
                "layout_role": layout_role,
                **layout_metadata,
                "raw_path": raw_path,
                "pgm_path": f"{stem}.pgm",
                "bmp_path": f"{stem}.bmp" if export_common_formats else "",
                "png_path": f"{stem}.png" if export_common_formats else "",
                "readable_x4_paths": readable_x4_paths,
                "palette_variant_paths": palette_variant_paths,
            })
        else:
            payload = _rom_slice(rom, source_addr, unit_count)
            raw_path = f"{stem}.bin"
            _write_bytes(
                root,
                entries,
                raw_path,
                payload,
                kind="native_direct_memcpy_load",
                source_addr=f"0x{source_addr:08X}",
                call_addr=f"0x{call_addr:08X}",
                target_addr=f"0x{target_addr:08X}",
                dst=dst,
                byte_count=unit_count,
            )
            image_paths: dict[str, str] = {}
            if unit_count % int(_battle_rom.GBA_4BPP_TILE_BYTES) == 0:
                tile_count = unit_count // int(_battle_rom.GBA_4BPP_TILE_BYTES)
                columns = _native_tile_sheet_columns(tile_count, bits_per_pixel=4, source_addr=source_addr)
                rows = (tile_count + columns - 1) // columns
                layout_role = _native_tile_sheet_layout_role(
                    "native_direct_memcpy_4bpp_tile_order",
                    tile_count=tile_count,
                    bits_per_pixel=4,
                    source_addr=source_addr,
                )
                image = _native_tile_sheet_image(
                    payload,
                    bits_per_pixel=4,
                    columns=columns,
                    layout_role=layout_role,
                )
                layout_metadata = _native_tile_sheet_layout_metadata(layout_role)
                _write_palette_image(
                    root,
                    entries,
                    stem,
                    image,
                    kind_base="native_direct_memcpy_tile_load",
                    export_common_formats=export_common_formats,
                    max_value=15,
                    source_addr=f"0x{source_addr:08X}",
                    call_addr=f"0x{call_addr:08X}",
                    target_addr=f"0x{target_addr:08X}",
                    dst=dst,
                    byte_count=unit_count,
                    tile_count=tile_count,
                    tile_columns=columns,
                    tile_rows=rows,
                    layout_role=layout_role,
                    width=columns * 8,
                    height=rows * 8,
                    **layout_metadata,
                )
                readable_x4_paths = {}
                if export_common_formats:
                    readable_x4_paths = _write_native_direct_readable_x4_image(
                        root,
                        entries,
                        stem,
                        image,
                        kind_base="native_direct_memcpy_tile_load",
                        export_common_formats=True,
                        max_value=15,
                        source_addr=f"0x{source_addr:08X}",
                        call_addr=f"0x{call_addr:08X}",
                        target_addr=f"0x{target_addr:08X}",
                        dst=dst,
                        byte_count=unit_count,
                        tile_count=tile_count,
                        tile_columns=columns,
                        tile_rows=rows,
                        layout_role=layout_role,
                        width=columns * 8,
                        height=rows * 8,
                        **layout_metadata,
                    )
                palette_variant_paths = []
                if export_common_formats:
                    for variant in _native_direct_exact_palette_variants(rom, source_addr):
                        variant_name = str(variant["name"])
                        variant_stem = f"{stem}_{variant_name}"
                        palette_addr = int(variant["palette_addr"])
                        _write_palette_image(
                            root,
                            entries,
                            variant_stem,
                            image,
                            kind_base="native_direct_memcpy_tile_load_palette",
                            export_common_formats=True,
                            palette_bgr555=tuple(int(v) for v in tuple(variant["palette"])),
                            palette_addr=palette_addr,
                            palette_role=str(variant["palette_role"]),
                            transparent_index=0,
                            write_pgm=False,
                            source_addr=f"0x{source_addr:08X}",
                            call_addr=f"0x{call_addr:08X}",
                            target_addr=f"0x{target_addr:08X}",
                            dst=dst,
                            byte_count=unit_count,
                            tile_count=tile_count,
                            tile_columns=columns,
                            tile_rows=rows,
                            layout_role=layout_role,
                            exact_palette_source=str(variant["exact_palette_source"]),
                            matched_resource_id=int(variant["matched_resource_id"]),
                            width=columns * 8,
                            height=rows * 8,
                            **layout_metadata,
                        )
                        variant_x4_paths = _write_native_direct_readable_x4_image(
                            root,
                            entries,
                            variant_stem,
                            image,
                            kind_base="native_direct_memcpy_tile_load_palette",
                            export_common_formats=True,
                            palette_bgr555=tuple(int(v) for v in tuple(variant["palette"])),
                            palette_addr=palette_addr,
                            palette_role=str(variant["palette_role"]),
                            transparent_index=0,
                            write_pgm=False,
                            source_addr=f"0x{source_addr:08X}",
                            call_addr=f"0x{call_addr:08X}",
                            target_addr=f"0x{target_addr:08X}",
                            dst=dst,
                            byte_count=unit_count,
                            tile_count=tile_count,
                            tile_columns=columns,
                            tile_rows=rows,
                            layout_role=layout_role,
                            exact_palette_source=str(variant["exact_palette_source"]),
                            matched_resource_id=int(variant["matched_resource_id"]),
                            width=columns * 8,
                            height=rows * 8,
                            **layout_metadata,
                        )
                        palette_variant_paths.append({
                            "name": variant_name,
                            "bmp_path": f"{variant_stem}.bmp",
                            "png_path": f"{variant_stem}.png",
                            "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                            "x4_png_path": str(variant_x4_paths.get("png_path", "")),
                            "palette_addr": f"0x{palette_addr:08X}",
                            "palette_role": str(variant["palette_role"]),
                            "exact_palette_source": str(variant["exact_palette_source"]),
                            "matched_resource_id": int(variant["matched_resource_id"]),
                        })
                image_paths = {
                    "pgm_path": f"{stem}.pgm",
                    "bmp_path": f"{stem}.bmp" if export_common_formats else "",
                    "png_path": f"{stem}.png" if export_common_formats else "",
                    "tile_count": tile_count,
                    "tile_columns": columns,
                    "tile_rows": rows,
                    "layout_role": layout_role,
                    "readable_x4_paths": readable_x4_paths,
                    "palette_variant_paths": palette_variant_paths,
                    **layout_metadata,
                }
            data_paths = _write_native_direct_memcpy_data_common(
                root,
                entries,
                stem,
                payload,
                source_addr=source_addr,
                call_addr=call_addr,
                target_addr=target_addr,
                dst=dst,
                export_common_formats=export_common_formats,
            )
            index.append({
                "kind": kind,
                "source_addr": f"0x{source_addr:08X}",
                "call_addr": f"0x{call_addr:08X}",
                "target_addr": f"0x{target_addr:08X}",
                "dst": dst,
                "byte_count": unit_count,
                "raw_path": raw_path,
                **image_paths,
                **data_paths,
            })
    _write_json(
        root,
        entries,
        "graphics/native_direct_loads/resources.json",
        {
            "targets": {f"0x{addr:08X}": kind for addr, kind in sorted(GBA_NATIVE_DIRECT_LOAD_TARGETS.items())},
            "resources": index,
        },
        kind="native_direct_load_index",
        resource_count=len(index),
    )


def _extract_battle_numeric_glyph_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    palette = _read_bgr555_palette(
        rom,
        GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR,
        color_count=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_COLOR_COUNT,
    )
    palette_stem = "font/battle_numeric_glyphs/palette_0827dd54"
    _write_bgr555_palette(
        root,
        entries,
        palette_stem,
        palette,
        palette_addr=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR,
        role="battle_numeric_glyph_palette_loaded_by_0x08021682",
        kind="battle_numeric_glyph_palette",
        export_common_formats=export_common_formats,
    )

    palette_windows = (
        ("palette_window_00", palette[:16], 0),
        ("palette_window_01", palette[16:32], 16),
    )
    glyph_index: list[dict[str, Any]] = []
    glyph_images: list[tuple[tuple[int, ...], ...]] = []
    for glyph_id in range(GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT):
        source_addr = GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR + glyph_id * GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE
        payload = _rom_slice(rom, source_addr, GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE)
        raw_stem = f"font/battle_numeric_glyphs/glyph_{glyph_id:02d}_src_{source_addr:08X}"
        _write_bytes(
            root,
            entries,
            f"{raw_stem}.4bpp.bin",
            payload,
            kind="battle_numeric_glyph_4bpp",
            glyph_id=glyph_id,
            source_addr=f"0x{source_addr:08X}",
            record_size=GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE,
        )
        image = _tile_sheet_image_from_4bpp(payload, columns=1)
        glyph_images.append(image)
        variant_paths: list[dict[str, Any]] = []
        for variant_name, variant_palette, variant_offset in palette_windows:
            variant_stem = f"{raw_stem}_{variant_name}"
            _write_palette_image(
                root,
                entries,
                variant_stem,
                image,
                kind_base="battle_numeric_glyph",
                export_common_formats=export_common_formats,
                palette_bgr555=variant_palette,
                palette_addr=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR + variant_offset * 2,
                palette_role=f"battle_numeric_glyph_{variant_name}",
                transparent_index=0,
                glyph_id=glyph_id,
                source_addr=f"0x{source_addr:08X}",
                record_size=GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE,
                width=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                height=int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            )
            variant_x4_paths = _write_readable_x4_image(
                root,
                entries,
                variant_stem,
                image,
                kind_base="battle_numeric_glyph",
                export_common_formats=export_common_formats,
                palette_bgr555=variant_palette,
                palette_addr=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR + variant_offset * 2,
                palette_role=f"battle_numeric_glyph_{variant_name}_scaled_for_inspection",
                transparent_index=0,
                glyph_id=glyph_id,
                source_addr=f"0x{source_addr:08X}",
                record_size=GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE,
                width=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                height=int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                layout_role="battle_numeric_glyph_8x8",
            )
            variant_paths.append({
                "name": variant_name,
                "pgm_path": f"{variant_stem}.pgm",
                "bmp_path": f"{variant_stem}.bmp" if export_common_formats else "",
                "png_path": f"{variant_stem}.png" if export_common_formats else "",
                "palette_addr": f"0x{GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR + variant_offset * 2:08X}",
                "x4_pgm_path": str(variant_x4_paths.get("pgm_path", "")),
                "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                "x4_png_path": str(variant_x4_paths.get("png_path", "")),
            })
        glyph_index.append({
            "glyph_id": glyph_id,
            "source_addr": f"0x{source_addr:08X}",
            "raw_path": f"{raw_stem}.4bpp.bin",
            "palette_variants": variant_paths,
        })

    sheet = _image_contact_sheet(glyph_images, columns=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT)
    zoom_sheet = _scale_index_image(sheet, scale=4)
    for variant_name, variant_palette, variant_offset in palette_windows:
        sheet_stem = f"font/battle_numeric_glyphs/contact_{variant_name}"
        _write_palette_image(
            root,
            entries,
            sheet_stem,
            sheet,
            kind_base="battle_numeric_glyph_contact_sheet",
            export_common_formats=export_common_formats,
            palette_bgr555=variant_palette,
            palette_addr=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR + variant_offset * 2,
            palette_role=f"battle_numeric_glyph_{variant_name}",
            transparent_index=0,
            glyph_count=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT,
            glyph_columns=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT,
            glyph_rows=1,
            width=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            height=int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
        )
        zoom_stem = f"font/battle_numeric_glyphs/contact_{variant_name}_x4"
        _write_palette_image(
            root,
            entries,
            zoom_stem,
            zoom_sheet,
            kind_base="battle_numeric_glyph_contact_sheet",
            export_common_formats=export_common_formats,
            palette_bgr555=variant_palette,
            palette_addr=GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR + variant_offset * 2,
            palette_role=f"battle_numeric_glyph_{variant_name}",
            transparent_index=0,
            glyph_count=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT,
            glyph_columns=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT,
            glyph_rows=1,
            width=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT * int(_battle_rom.GBA_4BPP_TILE_WIDTH) * 4,
            height=int(_battle_rom.GBA_4BPP_TILE_HEIGHT) * 4,
            scale=4,
            layout_role="battle_numeric_glyph_contact_sheet_scaled_for_inspection",
        )

    _write_json(
        root,
        entries,
        "font/battle_numeric_glyphs/resources.json",
        {
            "palette_addr": f"0x{GBA_BATTLE_NUMERIC_GLYPH_PALETTE_ADDR:08X}",
            "palette_color_count": GBA_BATTLE_NUMERIC_GLYPH_PALETTE_COLOR_COUNT,
            "record_table_addr": f"0x{GBA_BATTLE_NUMERIC_GLYPH_RECORD_TABLE_ADDR:08X}",
            "record_count": GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT,
            "record_size": GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE,
            "runtime_record_base": f"0x{int(_battle_display.GBA_BATTLE_DIGIT_RECORD_BASE):08X}",
            "runtime_record_stride": GBA_BATTLE_NUMERIC_GLYPH_RECORD_SIZE,
            "palette_loader_call_addr": "0x08021682",
            "digit_pointer_getter_addr": f"0x{int(_battle_display.GBA_BATTLE_NUMERIC_GLYPH_PTR_GETTER_ADDR):08X}",
            "glyph_materializer_addr": f"0x{int(_battle_display.GBA_BATTLE_NUMERIC_GLYPH_MATERIALIZER_ADDR):08X}",
            "glyphs": glyph_index,
        },
        kind="battle_numeric_glyph_index",
        glyph_count=GBA_BATTLE_NUMERIC_GLYPH_RECORD_COUNT,
    )


def _extract_referenced_4bpp_pointer_table_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    table_raw = _rom_slice(
        rom,
        GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR,
        GBA_REFERENCED_4BPP_POINTER_COUNT * 4,
    )
    pointers = tuple(_read_u32(table_raw, i * 4) for i in range(GBA_REFERENCED_4BPP_POINTER_COUNT))
    battle_table_raw = _rom_slice(
        rom,
        GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR,
        GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT * 4,
    )
    battle_pointers = tuple(_read_u32(battle_table_raw, i * 4) for i in range(GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT))
    battle_unique_pointers = tuple(sorted(set(int(value) for value in battle_pointers)))
    battle_resource_by_addr = {int(value): resource_id for resource_id, value in enumerate(battle_unique_pointers)}
    battle_palette = _read_bgr555_palette(
        rom,
        GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR,
        color_count=GBA_REFERENCED_BATTLE_4BPP_PALETTE_COLOR_COUNT,
    )
    battle_palette_windows = (
        ("palette_window_00", battle_palette[:16], 0),
        ("palette_window_01", battle_palette[16:32], 16),
    )
    global_targets = _referenced_4bpp_global_targets(rom)
    table_stem = f"graphics/referenced_4bpp_pointer_table_{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08x}"
    _write_bytes(
        root,
        entries,
        f"{table_stem}/pointer_table.bin",
        table_raw,
        kind="referenced_4bpp_pointer_table",
        table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
        pointer_count=GBA_REFERENCED_4BPP_POINTER_COUNT,
        bits_per_pixel=4,
        layout_role="referenced_linear_4bpp_tile_pointer_table",
    )

    resources: list[dict[str, Any]] = []
    contact_images: list[tuple[tuple[int, ...], ...]] = []
    for resource_id, source_addr in enumerate(pointers):
        next_table_addr = pointers[resource_id + 1] if resource_id + 1 < len(pointers) else 0
        if 0 < int(next_table_addr) - int(source_addr) <= 0x4000:
            byte_count = int(next_table_addr) - int(source_addr)
            boundary_source = "next_pointer_in_table"
            next_resource_addr = int(next_table_addr)
        else:
            next_resource_addr = _next_referenced_4bpp_global_target(global_targets, int(source_addr))
            byte_count = int(next_resource_addr) - int(source_addr)
            boundary_source = "next_global_aligned_pointer"
        if byte_count <= 0 or byte_count % int(_battle_rom.GBA_4BPP_TILE_BYTES):
            raise ValueError(
                f"referenced 4bpp resource {resource_id} at 0x{int(source_addr):08X} "
                f"has invalid byte count 0x{byte_count:X}"
            )

        payload = _rom_slice(rom, int(source_addr), byte_count)
        tile_count = byte_count // int(_battle_rom.GBA_4BPP_TILE_BYTES)
        columns = _native_tile_sheet_columns(tile_count, bits_per_pixel=4, source_addr=int(source_addr))
        rows = (tile_count + columns - 1) // columns
        layout_role = _native_tile_sheet_layout_role(
            "referenced_pointer_table_linear_16_tile_vram_rows",
            tile_count=tile_count,
            bits_per_pixel=4,
            source_addr=int(source_addr),
        )
        image = _native_tile_sheet_image(
            payload,
            bits_per_pixel=4,
            columns=columns,
            layout_role=layout_role,
        )
        layout_metadata = _native_tile_sheet_layout_metadata(layout_role)
        if export_common_formats:
            contact_images.append(image)
        stem = f"{table_stem}/resources/resource_{resource_id:03d}_src_{int(source_addr):08X}"
        _write_bytes(
            root,
            entries,
            f"{stem}.4bpp.bin",
            payload,
            kind="referenced_4bpp_resource",
            table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{int(source_addr):08X}",
            next_resource_addr=f"0x{int(next_resource_addr):08X}",
            boundary_source=boundary_source,
            byte_count=byte_count,
            tile_count=tile_count,
            bits_per_pixel=4,
        )
        _write_palette_image(
            root,
            entries,
            stem,
            image,
            kind_base="referenced_4bpp_resource",
            export_common_formats=export_common_formats,
            max_value=15,
            table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{int(source_addr):08X}",
            next_resource_addr=f"0x{int(next_resource_addr):08X}",
            boundary_source=boundary_source,
            byte_count=byte_count,
            tile_count=tile_count,
            tile_columns=columns,
            tile_rows=rows,
            bits_per_pixel=4,
            layout_role=layout_role,
            width=columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            height=rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            **layout_metadata,
        )
        readable_x4_paths: dict[str, Any] = {}
        if export_common_formats:
            readable_x4_paths = _write_native_direct_readable_x4_image(
                root,
                entries,
                stem,
                image,
                kind_base="referenced_4bpp_resource",
                export_common_formats=True,
                max_value=15,
                table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
                resource_id=resource_id,
                resource_addr=f"0x{int(source_addr):08X}",
                next_resource_addr=f"0x{int(next_resource_addr):08X}",
                boundary_source=boundary_source,
                byte_count=byte_count,
                tile_count=tile_count,
                tile_columns=columns,
                tile_rows=rows,
                bits_per_pixel=4,
                layout_role=layout_role,
                **layout_metadata,
            )
        exact_palette_variant_paths: list[dict[str, Any]] = []
        for variant in _native_direct_exact_palette_variants(rom, int(source_addr)):
            if str(variant.get("exact_palette_source", "")) != "native_direct_adjacent_palette":
                continue
            variant_name = str(variant["name"])
            variant_stem = f"{stem}_{variant_name}"
            palette_addr = int(variant["palette_addr"])
            _write_palette_image(
                root,
                entries,
                variant_stem,
                image,
                kind_base="referenced_4bpp_resource_palette",
                export_common_formats=export_common_formats,
                palette_bgr555=tuple(int(v) for v in tuple(variant["palette"])),
                palette_addr=palette_addr,
                palette_role=str(variant["palette_role"]),
                transparent_index=0,
                write_pgm=False,
                table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
                resource_id=resource_id,
                resource_addr=f"0x{int(source_addr):08X}",
                next_resource_addr=f"0x{int(next_resource_addr):08X}",
                boundary_source=boundary_source,
                byte_count=byte_count,
                tile_count=tile_count,
                tile_columns=columns,
                tile_rows=rows,
                bits_per_pixel=4,
                layout_role=layout_role,
                width=columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                height=rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                exact_palette_source=str(variant["exact_palette_source"]),
                palette_source_table_addr="",
                palette_source_resource_id=-1,
                matched_resource_id=int(variant["matched_resource_id"]),
                **layout_metadata,
            )
            variant_x4_paths = _write_native_direct_readable_x4_image(
                root,
                entries,
                variant_stem,
                image,
                kind_base="referenced_4bpp_resource_palette",
                export_common_formats=export_common_formats,
                palette_bgr555=tuple(int(v) for v in tuple(variant["palette"])),
                palette_addr=palette_addr,
                palette_role=str(variant["palette_role"]),
                transparent_index=0,
                write_pgm=False,
                table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
                resource_id=resource_id,
                resource_addr=f"0x{int(source_addr):08X}",
                next_resource_addr=f"0x{int(next_resource_addr):08X}",
                boundary_source=boundary_source,
                byte_count=byte_count,
                tile_count=tile_count,
                tile_columns=columns,
                tile_rows=rows,
                bits_per_pixel=4,
                layout_role=layout_role,
                exact_palette_source=str(variant["exact_palette_source"]),
                palette_source_table_addr="",
                palette_source_resource_id=-1,
                matched_resource_id=int(variant["matched_resource_id"]),
                **layout_metadata,
            )
            exact_palette_variant_paths.append({
                "name": variant_name,
                "exact_palette_source": str(variant["exact_palette_source"]),
                "palette_source_table_addr": "",
                "palette_source_resource_id": -1,
                "matched_resource_id": int(variant["matched_resource_id"]),
                "palette_addr": f"0x{palette_addr:08X}",
                "palette_role": str(variant["palette_role"]),
                "bmp_path": f"{variant_stem}.bmp" if export_common_formats else "",
                "png_path": f"{variant_stem}.png" if export_common_formats else "",
                "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                "x4_png_path": str(variant_x4_paths.get("png_path", "")),
            })
        exact_battle_resource_id = battle_resource_by_addr.get(int(source_addr), -1)
        if exact_battle_resource_id >= 0:
            for variant_name, variant_palette, variant_offset in battle_palette_windows:
                variant_stem = f"{stem}_battle_{variant_name}"
                _write_palette_image(
                    root,
                    entries,
                    variant_stem,
                    image,
                    kind_base="referenced_4bpp_resource_palette",
                    export_common_formats=export_common_formats,
                    palette_bgr555=variant_palette,
                    palette_addr=GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR + variant_offset * 2,
                    palette_role=f"referenced_battle_4bpp_table_0827dd28_{variant_name}",
                    transparent_index=0,
                    write_pgm=False,
                    table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
                    resource_id=resource_id,
                    resource_addr=f"0x{int(source_addr):08X}",
                    next_resource_addr=f"0x{int(next_resource_addr):08X}",
                    boundary_source=boundary_source,
                    byte_count=byte_count,
                    tile_count=tile_count,
                    tile_columns=columns,
                    tile_rows=rows,
                    bits_per_pixel=4,
                    layout_role=layout_role,
                    width=columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    height=rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                    exact_palette_source="referenced_battle_4bpp_table_0827dd28",
                    palette_source_table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
                    palette_source_resource_id=exact_battle_resource_id,
                    palette_source_resource_addr=f"0x{int(source_addr):08X}",
                    **layout_metadata,
                )
                exact_palette_variant_paths.append({
                    "name": f"battle_{variant_name}",
                    "exact_palette_source": "referenced_battle_4bpp_table_0827dd28",
                    "palette_source_table_addr": f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
                    "palette_source_resource_id": exact_battle_resource_id,
                    "palette_addr": f"0x{GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR + variant_offset * 2:08X}",
                    "bmp_path": f"{variant_stem}.bmp" if export_common_formats else "",
                    "png_path": f"{variant_stem}.png" if export_common_formats else "",
                })
        resources.append({
            "resource_id": resource_id,
            "resource_addr": f"0x{int(source_addr):08X}",
            "next_resource_addr": f"0x{int(next_resource_addr):08X}",
            "boundary_source": boundary_source,
            "byte_count": byte_count,
            "tile_count": tile_count,
            "tile_columns": columns,
            "tile_rows": rows,
            "raw_path": f"{stem}.4bpp.bin",
            "pgm_path": f"{stem}.pgm",
            "bmp_path": f"{stem}.bmp" if export_common_formats else "",
            "png_path": f"{stem}.png" if export_common_formats else "",
            "readable_x4_paths": readable_x4_paths,
            "exact_palette_variant_paths": exact_palette_variant_paths,
            "layout_role": layout_role,
            **layout_metadata,
        })

    contact_sheet_paths: dict[str, str] = {}
    if export_common_formats:
        contact_columns = 16
        cell_width = max(len(image[0]) for image in contact_images)
        cell_height = max(len(image) for image in contact_images)
        contact_rows = (len(contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _fixed_cell_image_contact_sheet(
            contact_images,
            columns=contact_columns,
            cell_width=cell_width,
            cell_height=cell_height,
        )
        contact_stem = f"{table_stem}/contact_sheet"
        _write_palette_image(
            root,
            entries,
            contact_stem,
            contact_sheet,
            kind_base="referenced_4bpp_resource_contact_sheet",
            export_common_formats=True,
            max_value=15,
            table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
            resource_count=len(contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=cell_width,
            cell_height=cell_height,
            width=len(contact_sheet[0]),
            height=len(contact_sheet),
            bits_per_pixel=4,
            layout_role="referenced_4bpp_fixed_cell_contact_sheet",
            contact_sheet_order="resource_id row-major, 16 columns",
        )
        contact_scale = 2
        zoom_sheet = _scale_index_image(contact_sheet, scale=contact_scale)
        zoom_stem = f"{table_stem}/contact_sheet_x2"
        _write_palette_image(
            root,
            entries,
            zoom_stem,
            zoom_sheet,
            kind_base="referenced_4bpp_resource_contact_sheet_x2",
            export_common_formats=True,
            max_value=15,
            table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
            resource_count=len(contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=cell_width,
            cell_height=cell_height,
            scale=contact_scale,
            width=len(zoom_sheet[0]),
            height=len(zoom_sheet),
            bits_per_pixel=4,
            layout_role="referenced_4bpp_fixed_cell_contact_sheet_scaled_for_inspection",
            contact_sheet_order="resource_id row-major, 16 columns",
        )
        contact_sheet_paths.update({
            "contact_sheet_pgm_path": f"{contact_stem}.pgm",
            "contact_sheet_bmp_path": f"{contact_stem}.bmp",
            "contact_sheet_png_path": f"{contact_stem}.png",
            "contact_sheet_x2_pgm_path": f"{zoom_stem}.pgm",
            "contact_sheet_x2_bmp_path": f"{zoom_stem}.bmp",
            "contact_sheet_x2_png_path": f"{zoom_stem}.png",
        })

    _write_json(
        root,
        entries,
        f"{table_stem}/resources.json",
        {
            "table_addr": f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
            "pointer_count": GBA_REFERENCED_4BPP_POINTER_COUNT,
            "bits_per_pixel": 4,
            "layout_role": "referenced_pointer_table_linear_16_tile_vram_rows",
            "contact_sheet": {
                "contact_columns": 16,
                "contact_rows": (len(resources) + 15) // 16,
                "cell_width": 128,
                "cell_height": 128,
                "scale": 2 if export_common_formats else 0,
                "contact_sheet_order": "resource_id row-major, 16 columns",
                **contact_sheet_paths,
            },
            "resources": resources,
        },
        kind="referenced_4bpp_resource_index",
        table_addr=f"0x{GBA_REFERENCED_4BPP_POINTER_TABLE_ADDR:08X}",
        resource_count=len(resources),
    )


def _extract_referenced_battle_4bpp_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    table_raw = _rom_slice(
        rom,
        GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR,
        GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT * 4,
    )
    pointers = tuple(_read_u32(table_raw, i * 4) for i in range(GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT))
    unique_pointers = tuple(sorted(set(int(value) for value in pointers)))
    palette = _read_bgr555_palette(
        rom,
        GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR,
        color_count=GBA_REFERENCED_BATTLE_4BPP_PALETTE_COLOR_COUNT,
    )
    table_stem = f"graphics/referenced_battle_4bpp_table_{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08x}"

    _write_bytes(
        root,
        entries,
        f"{table_stem}/pointer_table.bin",
        table_raw,
        kind="referenced_battle_4bpp_pointer_table",
        table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
        pointer_count=GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT,
        palette_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR:08X}",
        bits_per_pixel=4,
    )
    _write_bgr555_palette(
        root,
        entries,
        f"{table_stem}/palette_0827dd54",
        palette,
        palette_addr=GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR,
        role="referenced_battle_4bpp_table_0827dd28_palette",
        kind="referenced_battle_4bpp_palette",
        export_common_formats=export_common_formats,
    )

    palette_windows = (
        ("palette_window_00", palette[:16], 0),
        ("palette_window_01", palette[16:32], 16),
    )
    resources: list[dict[str, Any]] = []
    contact_images_by_slot: dict[tuple[int, int], tuple[tuple[tuple[int, int, int], ...], ...]] = {}
    for resource_id, source_addr in enumerate(unique_pointers):
        next_addr = unique_pointers[resource_id + 1] if resource_id + 1 < len(unique_pointers) else 0
        if next_addr:
            byte_count = int(next_addr) - int(source_addr)
            boundary_source = "next_pointer_in_table"
            next_resource_addr = int(next_addr)
        else:
            byte_count, table_name, table_addr = _native_pointer_table_size_for_addr(rom, int(source_addr))
            boundary_source = f"{table_name}_size_to_next_pointer" if table_name else ""
            next_resource_addr = int(source_addr) + int(byte_count)

        item: dict[str, Any] = {
            "resource_id": resource_id,
            "resource_addr": f"0x{int(source_addr):08X}",
            "next_resource_addr": f"0x{int(next_resource_addr):08X}" if next_resource_addr else "",
            "boundary_source": boundary_source,
            "byte_count": byte_count,
        }

        if byte_count <= 0:
            raise ValueError(f"referenced battle 4bpp resource 0x{int(source_addr):08X} has no byte count")

        native_size, native_table_name, native_table_addr = _native_pointer_table_size_for_addr(rom, int(source_addr))
        if native_table_name and int(native_table_addr) != GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:
            item.update({
                "covered_by_native_pointer_table": native_table_name,
                "covered_by_native_pointer_table_addr": f"0x{int(native_table_addr):08X}",
                "layout_role": "covered_by_native_pointer_table",
            })
            resources.append(item)
            continue

        if byte_count % int(_battle_rom.GBA_4BPP_TILE_BYTES):
            raise ValueError(
                f"referenced battle 4bpp resource 0x{int(source_addr):08X} "
                f"has non-4bpp byte count 0x{byte_count:X}"
            )

        payload = _rom_slice(rom, int(source_addr), byte_count)
        tile_count = byte_count // int(_battle_rom.GBA_4BPP_TILE_BYTES)
        columns = _native_tile_sheet_columns(tile_count, bits_per_pixel=4, source_addr=int(source_addr))
        rows = (tile_count + columns - 1) // columns
        layout_role = _native_tile_sheet_layout_role(
            "referenced_battle_4bpp_linear_tile_order",
            tile_count=tile_count,
            bits_per_pixel=4,
            source_addr=int(source_addr),
        )
        image = _native_tile_sheet_image(
            payload,
            bits_per_pixel=4,
            columns=columns,
            layout_role=layout_role,
        )
        layout_metadata = _native_tile_sheet_layout_metadata(layout_role)
        stem = f"{table_stem}/resources/resource_{resource_id:02d}_src_{int(source_addr):08X}"
        resource_width = columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH)
        resource_height = rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT)
        _write_bytes(
            root,
            entries,
            f"{stem}.4bpp.bin",
            payload,
            kind="referenced_battle_4bpp_resource",
            table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{int(source_addr):08X}",
            next_resource_addr=f"0x{int(next_resource_addr):08X}",
            boundary_source=boundary_source,
            byte_count=byte_count,
            tile_count=tile_count,
            bits_per_pixel=4,
        )
        _write_palette_image(
            root,
            entries,
            stem,
            image,
            kind_base="referenced_battle_4bpp_resource",
            export_common_formats=export_common_formats,
            max_value=15,
            table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{int(source_addr):08X}",
            next_resource_addr=f"0x{int(next_resource_addr):08X}",
            boundary_source=boundary_source,
            byte_count=byte_count,
            tile_count=tile_count,
            tile_columns=columns,
            tile_rows=rows,
            bits_per_pixel=4,
            layout_role=layout_role,
            width=resource_width,
            height=resource_height,
            **layout_metadata,
        )
        readable_x4_paths = _write_readable_x4_image(
            root,
            entries,
            stem,
            image,
            kind_base="referenced_battle_4bpp_resource",
            export_common_formats=export_common_formats,
            max_value=15,
            table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
            resource_id=resource_id,
            resource_addr=f"0x{int(source_addr):08X}",
            next_resource_addr=f"0x{int(next_resource_addr):08X}",
            boundary_source=boundary_source,
            byte_count=byte_count,
            tile_count=tile_count,
            tile_columns=columns,
            tile_rows=rows,
            bits_per_pixel=4,
            layout_role=layout_role,
            width=resource_width,
            height=resource_height,
            **layout_metadata,
        )
        variant_paths: list[dict[str, Any]] = []
        for variant_index, (variant_name, variant_palette, variant_offset) in enumerate(palette_windows):
            if export_common_formats:
                contact_images_by_slot[(variant_index, resource_id)] = _indexed_image_to_rgb(image, variant_palette, transparent_index=0)
            variant_stem = f"{stem}_{variant_name}"
            _write_palette_image(
                root,
                entries,
                variant_stem,
                image,
                kind_base="referenced_battle_4bpp_resource_palette",
                export_common_formats=export_common_formats,
                palette_bgr555=variant_palette,
                palette_addr=GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR + variant_offset * 2,
                palette_role=f"referenced_battle_4bpp_table_0827dd28_{variant_name}",
                transparent_index=0,
                write_pgm=False,
                table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
                resource_id=resource_id,
                resource_addr=f"0x{int(source_addr):08X}",
                next_resource_addr=f"0x{int(next_resource_addr):08X}",
                boundary_source=boundary_source,
                byte_count=byte_count,
                tile_count=tile_count,
                tile_columns=columns,
                tile_rows=rows,
                bits_per_pixel=4,
                layout_role=layout_role,
                width=resource_width,
                height=resource_height,
                **layout_metadata,
            )
            variant_x4_paths = _write_readable_x4_image(
                root,
                entries,
                variant_stem,
                image,
                kind_base="referenced_battle_4bpp_resource_palette",
                export_common_formats=export_common_formats,
                palette_bgr555=variant_palette,
                palette_addr=GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR + variant_offset * 2,
                palette_role=f"referenced_battle_4bpp_table_0827dd28_{variant_name}_scaled_for_inspection",
                transparent_index=0,
                write_pgm=False,
                table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
                resource_id=resource_id,
                resource_addr=f"0x{int(source_addr):08X}",
                next_resource_addr=f"0x{int(next_resource_addr):08X}",
                boundary_source=boundary_source,
                byte_count=byte_count,
                tile_count=tile_count,
                tile_columns=columns,
                tile_rows=rows,
                bits_per_pixel=4,
                layout_role=layout_role,
                width=resource_width,
                height=resource_height,
                **layout_metadata,
            )
            variant_paths.append({
                "name": variant_name,
                "palette_addr": f"0x{GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR + variant_offset * 2:08X}",
                "bmp_path": f"{variant_stem}.bmp" if export_common_formats else "",
                "png_path": f"{variant_stem}.png" if export_common_formats else "",
                "x4_bmp_path": str(variant_x4_paths.get("bmp_path", "")),
                "x4_png_path": str(variant_x4_paths.get("png_path", "")),
            })
        item.update({
            "raw_path": f"{stem}.4bpp.bin",
            "pgm_path": f"{stem}.pgm",
            "bmp_path": f"{stem}.bmp" if export_common_formats else "",
            "png_path": f"{stem}.png" if export_common_formats else "",
            "x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
            "x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
            "x4_png_path": str(readable_x4_paths.get("png_path", "")),
            "palette_variant_paths": variant_paths,
            "tile_count": tile_count,
            "tile_columns": columns,
            "tile_rows": rows,
            "layout_role": layout_role,
            "bits_per_pixel": 4,
            "width": resource_width,
            "height": resource_height,
            **layout_metadata,
        })
        resources.append(item)

    contact_sheet_paths: dict[str, str] = {}
    if export_common_formats:
        rendered_resource_ids = [
            int(item["resource_id"])
            for item in resources
            if item.get("layout_role") == "referenced_battle_4bpp_linear_tile_order"
        ]
        contact_columns = len(rendered_resource_ids)
        contact_columns = max(1, int(contact_columns))
        contact_rows = len(palette_windows)
        contact_images = [
            contact_images_by_slot[(variant_index, resource_id)]
            for variant_index in range(len(palette_windows))
            for resource_id in rendered_resource_ids
        ]
        cell_width = max(len(image[0]) for image in contact_images)
        cell_height = max(len(image) for image in contact_images)
        contact_sheet = _rgb_fixed_cell_contact_sheet(
            contact_images,
            columns=contact_columns,
            cell_width=cell_width,
            cell_height=cell_height,
        )
        contact_stem = f"{table_stem}/contact_sheet"
        contact_metadata = {
            "resource_count": sum(1 for item in resources if item.get("layout_role") == "referenced_battle_4bpp_linear_tile_order"),
            "palette_window_count": len(palette_windows),
            "contact_columns": contact_columns,
            "contact_rows": contact_rows,
            "cell_width": cell_width,
            "cell_height": cell_height,
            "width": len(contact_sheet[0]),
            "height": len(contact_sheet),
            "palette_color_format": "RGB888 rendered from referenced battle GBA BGR555 palette windows",
            "palette_role": "referenced_battle_4bpp palette windows pre-rendered into truecolor contact sheet",
            "layout_role": "referenced_battle_4bpp_palette_window_contact_sheet",
            "contact_sheet_order": "palette window rows, resource_id columns",
        }
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.bmp",
            _rgb_bmp_bytes(contact_sheet),
            kind="referenced_battle_4bpp_contact_sheet_bmp",
            **contact_metadata,
        )
        _write_bytes(
            root,
            entries,
            f"{contact_stem}.png",
            _rgb_png_bytes(contact_sheet),
            kind="referenced_battle_4bpp_contact_sheet_png",
            **contact_metadata,
        )
        contact_sheet_paths.update({
            "contact_sheet_bmp_path": f"{contact_stem}.bmp",
            "contact_sheet_png_path": f"{contact_stem}.png",
        })

    _write_json(
        root,
        entries,
        f"{table_stem}/resources.json",
        {
            "table_addr": f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
            "pointer_count": GBA_REFERENCED_BATTLE_4BPP_POINTER_COUNT,
            "unique_target_count": len(unique_pointers),
            "palette_addr": f"0x{GBA_REFERENCED_BATTLE_4BPP_PALETTE_ADDR:08X}",
            "palette_color_count": GBA_REFERENCED_BATTLE_4BPP_PALETTE_COLOR_COUNT,
            "contact_sheet": {
                "palette_window_count": len(palette_windows),
                "contact_columns": sum(1 for item in resources if item.get("layout_role") == "referenced_battle_4bpp_linear_tile_order"),
                "contact_rows": len(palette_windows),
                "cell_width": 128,
                "cell_height": 128,
                "contact_sheet_order": "palette window rows, resource_id columns",
                **contact_sheet_paths,
            },
            "resources": resources,
        },
        kind="referenced_battle_4bpp_resource_index",
        table_addr=f"0x{GBA_REFERENCED_BATTLE_4BPP_TABLE_ADDR:08X}",
        resource_count=len(resources),
        rendered_resource_count=sum(1 for item in resources if item.get("layout_role") == "referenced_battle_4bpp_linear_tile_order"),
    )


def _extract_referenced_bgr555_palette_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    target_sources: dict[int, list[int]] = {}
    for source_off in range(0, len(rom) - 3, 4):
        target_addr = _read_u32(rom, source_off)
        if (
            GBA_REFERENCED_BGR555_PALETTE_ADDR_MIN <= target_addr < GBA_REFERENCED_BGR555_PALETTE_ADDR_MAX
            and target_addr % 4 == 0
        ):
            target_sources.setdefault(target_addr, []).append(int(_rom_integrity.GBA_ROM_BASE) + source_off)

    known_ranges = _known_bgr555_palette_ranges(rom)
    direct_specs = {
        int(spec["palette_addr"]): dict(spec)
        for spec in GBA_REFERENCED_BGR555_DIRECT_PALETTE_SPECS
    }
    all_targets = sorted(set(target_sources) | set(direct_specs))
    resources: list[dict[str, Any]] = []
    table_stem = "graphics/referenced_bgr555_palettes"
    for target_index, palette_addr in enumerate(all_targets):
        if _addr_in_ranges(palette_addr, known_ranges):
            continue
        direct_spec = direct_specs.get(palette_addr)
        role = "code_or_table_referenced_bgr555_palette"
        if direct_spec is None:
            next_addr = all_targets[target_index + 1] if target_index + 1 < len(all_targets) else GBA_REFERENCED_BGR555_PALETTE_ADDR_MAX
            for known_start, _known_stop in known_ranges:
                if int(known_start) > palette_addr:
                    next_addr = min(next_addr, int(known_start))
                    break
            byte_count = int(next_addr) - int(palette_addr)
            if byte_count < 0x20 or byte_count % 2:
                continue
            if _read_u16(rom, _rom_file_offset(palette_addr)) != GBA_REFERENCED_BGR555_PALETTE_TRANSPARENT_COLOR:
                continue
            color_count = byte_count // 2
        else:
            color_count = int(direct_spec["color_count"])
            byte_count = color_count * 2
            role = str(direct_spec["role"])
        if not 1 <= color_count <= 256:
            continue
        palette = _read_bgr555_palette(rom, palette_addr, color_count=color_count)
        source_addrs = tuple(int(v) for v in target_sources.get(palette_addr, ()))
        resource_id = len(resources)
        stem = f"{table_stem}/palette_{resource_id:03d}_src_{palette_addr:08X}"
        _write_bgr555_palette(
            root,
            entries,
            stem,
            palette,
            palette_addr=palette_addr,
            role=role,
            kind="referenced_bgr555_palette",
            export_common_formats=export_common_formats,
        )
        resources.append({
            "resource_id": resource_id,
            "palette_addr": f"0x{palette_addr:08X}",
            "byte_count": byte_count,
            "color_count": color_count,
            "source_count": len(source_addrs),
            "source_addrs": [f"0x{value:08X}" for value in source_addrs[:32]],
            "source_addrs_truncated": len(source_addrs) > 32,
            "bgr555_path": f"{stem}.bgr555.bin",
            "json_path": f"{stem}.json",
            "swatch_pgm_path": f"{stem}.swatch.pgm" if export_common_formats else "",
            "swatch_bmp_path": f"{stem}.swatch.bmp" if export_common_formats else "",
            "swatch_png_path": f"{stem}.swatch.png" if export_common_formats else "",
        })

    _write_json(
        root,
        entries,
        f"{table_stem}/resources.json",
        {
            "target_range": {
                "start": f"0x{GBA_REFERENCED_BGR555_PALETTE_ADDR_MIN:08X}",
                "end": f"0x{GBA_REFERENCED_BGR555_PALETTE_ADDR_MAX:08X}",
            },
            "transparent_color": f"0x{GBA_REFERENCED_BGR555_PALETTE_TRANSPARENT_COLOR:04X}",
            "resources": resources,
        },
        kind="referenced_bgr555_palette_index",
        palette_count=len(resources),
    )


def _extract_referenced_bgr555_palette_container_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    master_index: list[dict[str, Any]] = []
    for spec in GBA_REFERENCED_BGR555_PALETTE_CONTAINER_SPECS:
        name = str(spec["name"])
        container_addr = int(spec["container_addr"])
        pointer_count = int(spec["pointer_count"])
        palette_addr = int(spec["palette_addr"])
        palette_color_count = int(spec["palette_color_count"])
        chunk_color_count = int(spec["chunk_color_count"])
        role = str(spec["role"])
        if palette_addr != container_addr + pointer_count * 4:
            raise ValueError(f"{name} palette_addr does not follow pointer table")
        if palette_color_count <= 0 or chunk_color_count <= 0 or palette_color_count % chunk_color_count:
            raise ValueError(f"{name} palette counts must split into equal chunks")
        pointer_raw = _rom_slice(rom, container_addr, pointer_count * 4)
        pointers = tuple(_read_u32(pointer_raw, i * 4) for i in range(pointer_count))
        container_stem = f"graphics/referenced_bgr555_palette_containers/{name}"
        pointer_table_path = f"{container_stem}/pointer_table.bin"
        _write_bytes(
            root,
            entries,
            pointer_table_path,
            pointer_raw,
            kind="referenced_bgr555_palette_container_pointer_table",
            source_addr=f"0x{container_addr:08X}",
            source_offset=f"0x{container_addr - int(_rom_integrity.GBA_ROM_BASE):06X}",
            byte_count=len(pointer_raw),
            pointer_count=pointer_count,
            stride=4,
            role=role,
        )

        resources: list[dict[str, Any]] = []
        chunk_count = palette_color_count // chunk_color_count
        for chunk_id in range(chunk_count):
            chunk_addr = palette_addr + chunk_id * chunk_color_count * 2
            colors = _read_bgr555_palette(rom, chunk_addr, color_count=chunk_color_count)
            stem = f"{container_stem}/palette_{chunk_id:02d}_src_{chunk_addr:08X}_colors_{chunk_color_count:03d}"
            chunk_role = f"{role}_chunk_{chunk_id:02d}"
            _write_bgr555_palette(
                root,
                entries,
                stem,
                colors,
                palette_addr=chunk_addr,
                role=chunk_role,
                kind="referenced_bgr555_palette_container_palette",
                export_common_formats=export_common_formats,
            )
            resources.append({
                "resource_id": chunk_id,
                "palette_addr": f"0x{chunk_addr:08X}",
                "byte_count": chunk_color_count * 2,
                "color_count": chunk_color_count,
                "role": chunk_role,
                "bgr555_path": f"{stem}.bgr555.bin",
                "json_path": f"{stem}.json",
                "swatch_pgm_path": f"{stem}.swatch.pgm" if export_common_formats else "",
                "swatch_bmp_path": f"{stem}.swatch.bmp" if export_common_formats else "",
                "swatch_png_path": f"{stem}.swatch.png" if export_common_formats else "",
            })

        index = {
            "name": name,
            "container_addr": f"0x{container_addr:08X}",
            "pointer_table_path": pointer_table_path,
            "pointer_count": pointer_count,
            "pointers": [f"0x{value:08X}" for value in pointers],
            "palette_addr": f"0x{palette_addr:08X}",
            "palette_color_count": palette_color_count,
            "chunk_color_count": chunk_color_count,
            "chunk_count": chunk_count,
            "source_addrs": [f"0x{int(value):08X}" for value in tuple(spec.get("source_addrs", ()))],
            "role": role,
            "resources": resources,
        }
        _write_json(
            root,
            entries,
            f"{container_stem}/resources.json",
            index,
            kind="referenced_bgr555_palette_container_index",
            source_addr=f"0x{container_addr:08X}",
            source_offset=f"0x{container_addr - int(_rom_integrity.GBA_ROM_BASE):06X}",
            byte_count=(pointer_count * 4) + palette_color_count * 2,
            pointer_count=pointer_count,
            palette_count=chunk_count,
            role=role,
        )
        master_index.append({
            "name": name,
            "container_addr": f"0x{container_addr:08X}",
            "index_path": f"{container_stem}/resources.json",
            "pointer_count": pointer_count,
            "palette_count": chunk_count,
            "palette_color_count": palette_color_count,
            "chunk_color_count": chunk_color_count,
        })

    _write_json(
        root,
        entries,
        "graphics/referenced_bgr555_palette_containers/resources.json",
        {"containers": master_index},
        kind="referenced_bgr555_palette_container_master_index",
        container_count=len(master_index),
        palette_count=sum(int(item["palette_count"]) for item in master_index),
    )


def _extract_referenced_bgr555_pointer_table_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    master_index: list[dict[str, Any]] = []
    for spec in GBA_REFERENCED_BGR555_POINTER_TABLE_SPECS:
        name = str(spec["name"])
        table_addr = int(spec["table_addr"])
        pointer_count = int(spec["pointer_count"])
        color_count = int(spec["color_count"])
        role = str(spec["role"])
        table_raw = _rom_slice(rom, table_addr, pointer_count * 4)
        pointers = tuple(_read_u32(table_raw, i * 4) for i in range(pointer_count))
        table_stem = f"graphics/referenced_bgr555_pointer_tables/{name}"
        _write_bytes(
            root,
            entries,
            f"{table_stem}/pointer_table.bin",
            table_raw,
            kind="referenced_bgr555_pointer_table",
            table_name=name,
            table_addr=f"0x{table_addr:08X}",
            pointer_count=pointer_count,
            color_count=color_count,
        )

        resources: list[dict[str, Any]] = []
        for resource_id, palette_addr in enumerate(pointers):
            palette = _read_bgr555_palette(rom, int(palette_addr), color_count=color_count)
            stem = f"{table_stem}/palette_{resource_id:02d}_src_{int(palette_addr):08X}"
            _write_bgr555_palette(
                root,
                entries,
                stem,
                palette,
                palette_addr=int(palette_addr),
                role=role,
                kind="referenced_bgr555_pointer_table_palette",
                export_common_formats=export_common_formats,
            )
            resources.append({
                "resource_id": resource_id,
                "palette_addr": f"0x{int(palette_addr):08X}",
                "color_count": color_count,
                "bgr555_path": f"{stem}.bgr555.bin",
                "json_path": f"{stem}.json",
                "swatch_pgm_path": f"{stem}.swatch.pgm" if export_common_formats else "",
                "swatch_bmp_path": f"{stem}.swatch.bmp" if export_common_formats else "",
                "swatch_png_path": f"{stem}.swatch.png" if export_common_formats else "",
            })

        _write_json(
            root,
            entries,
            f"{table_stem}/resources.json",
            {
                "table_name": name,
                "table_addr": f"0x{table_addr:08X}",
                "pointer_count": pointer_count,
                "color_count": color_count,
                "resources": resources,
            },
            kind="referenced_bgr555_pointer_table_index",
            table_name=name,
            table_addr=f"0x{table_addr:08X}",
            palette_count=len(resources),
            color_count=color_count,
        )
        master_index.append({
            "table_name": name,
            "table_addr": f"0x{table_addr:08X}",
            "pointer_count": pointer_count,
            "color_count": color_count,
            "resource_index_path": f"{table_stem}/resources.json",
        })

    _write_json(
        root,
        entries,
        "graphics/referenced_bgr555_pointer_tables/resources.json",
        master_index,
        kind="referenced_bgr555_pointer_table_master_index",
        table_count=len(master_index),
        palette_count=sum(int(item["pointer_count"]) for item in master_index),
    )


def _referenced_variable_palette_target_sizes(pointers: Sequence[int], *, target_end_addr: int) -> dict[int, int]:
    unique_targets = sorted(set(int(pointer) for pointer in pointers))
    sizes: dict[int, int] = {}
    for target_index, target_addr in enumerate(unique_targets):
        next_addr = unique_targets[target_index + 1] if target_index + 1 < len(unique_targets) else int(target_end_addr)
        byte_count = int(next_addr) - int(target_addr)
        if byte_count <= 0 or byte_count % 2:
            raise ValueError(f"invalid BGR555 block size for 0x{int(target_addr):08X}: 0x{byte_count:X}")
        sizes[int(target_addr)] = byte_count
    return sizes


def _extract_referenced_bgr555_variable_pointer_table_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    master_index: list[dict[str, Any]] = []
    for spec in GBA_REFERENCED_BGR555_VARIABLE_POINTER_TABLE_SPECS:
        name = str(spec["name"])
        table_addr = int(spec["table_addr"])
        pointer_count = int(spec["pointer_count"])
        target_end_addr = int(spec["target_end_addr"])
        role = str(spec["role"])
        table_raw = _rom_slice(rom, table_addr, pointer_count * 4)
        pointers = tuple(_read_u32(table_raw, i * 4) for i in range(pointer_count))
        target_sizes = _referenced_variable_palette_target_sizes(pointers, target_end_addr=target_end_addr)
        table_stem = f"graphics/referenced_bgr555_variable_pointer_tables/{name}"
        _write_bytes(
            root,
            entries,
            f"{table_stem}/pointer_table.bin",
            table_raw,
            kind="referenced_bgr555_variable_pointer_table",
            table_name=name,
            table_addr=f"0x{table_addr:08X}",
            pointer_count=pointer_count,
            unique_target_count=len(target_sizes),
            target_end_addr=f"0x{target_end_addr:08X}",
        )

        resources: list[dict[str, Any]] = []
        for resource_id, palette_addr in enumerate(pointers):
            byte_count = int(target_sizes[int(palette_addr)])
            color_count = byte_count // 2
            palette = _read_bgr555_palette(rom, int(palette_addr), color_count=color_count)
            stem = f"{table_stem}/palette_{resource_id:02d}_src_{int(palette_addr):08X}_colors_{color_count:03d}"
            _write_bgr555_palette(
                root,
                entries,
                stem,
                palette,
                palette_addr=int(palette_addr),
                role=role,
                kind="referenced_bgr555_variable_pointer_table_palette",
                export_common_formats=export_common_formats,
            )
            resources.append({
                "resource_id": resource_id,
                "palette_addr": f"0x{int(palette_addr):08X}",
                "byte_count": byte_count,
                "color_count": color_count,
                "bgr555_path": f"{stem}.bgr555.bin",
                "json_path": f"{stem}.json",
                "swatch_pgm_path": f"{stem}.swatch.pgm" if export_common_formats else "",
                "swatch_bmp_path": f"{stem}.swatch.bmp" if export_common_formats else "",
                "swatch_png_path": f"{stem}.swatch.png" if export_common_formats else "",
            })

        color_counts: dict[str, int] = {}
        for item in resources:
            key = str(item["color_count"])
            color_counts[key] = color_counts.get(key, 0) + 1
        _write_json(
            root,
            entries,
            f"{table_stem}/resources.json",
            {
                "table_name": name,
                "table_addr": f"0x{table_addr:08X}",
                "pointer_count": pointer_count,
                "unique_target_count": len(target_sizes),
                "target_end_addr": f"0x{target_end_addr:08X}",
                "color_count_histogram": color_counts,
                "resources": resources,
            },
            kind="referenced_bgr555_variable_pointer_table_index",
            table_name=name,
            table_addr=f"0x{table_addr:08X}",
            pointer_count=pointer_count,
            palette_count=len(resources),
            unique_target_count=len(target_sizes),
        )
        master_index.append({
            "table_name": name,
            "table_addr": f"0x{table_addr:08X}",
            "pointer_count": pointer_count,
            "unique_target_count": len(target_sizes),
            "target_end_addr": f"0x{target_end_addr:08X}",
            "resource_index_path": f"{table_stem}/resources.json",
        })

    _write_json(
        root,
        entries,
        "graphics/referenced_bgr555_variable_pointer_tables/resources.json",
        master_index,
        kind="referenced_bgr555_variable_pointer_table_master_index",
        table_count=len(master_index),
        palette_count=sum(int(item["pointer_count"]) for item in master_index),
        unique_target_count=sum(int(item["unique_target_count"]) for item in master_index),
    )


def _extract_battle_palette_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> dict[str, tuple[int, ...]]:
    palettes: dict[str, tuple[int, ...]] = {}
    battle_specs: tuple[tuple[str, int, str], ...] = (
        ("battle_setup_bg_palette_0x20", GBA_BATTLE_SETUP_BG_PALETTE_ADDR, "loaded by battle setup 0x08047448 at palette offset 0x20"),
        ("battle_visual_decode_palette", GBA_BATTLE_VISUAL_DECODE_PALETTE_ADDR, "referenced by battle visual decode chain 0x08046E18"),
        ("battle_setup_obj_palette_0x150", GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[0], "loaded by battle setup 0x08047448 at palette offset 0x150"),
        ("battle_setup_obj_palette_0x1B0", GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[1], "loaded by battle setup 0x08047448 at palette offset 0x1B0"),
        ("battle_setup_obj_palette_0x1A0", GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2], "loaded by battle setup 0x08047448 at palette offset 0x1A0"),
    )
    index: list[dict[str, Any]] = []
    for name, addr, role in battle_specs:
        palette = _read_bgr555_palette(rom, addr)
        palettes[name] = palette
        stem = f"graphics/battle_palettes/{name}"
        _write_bgr555_palette(root, entries, stem, palette, palette_addr=addr, role=role, kind="battle_palette", export_common_formats=export_common_formats)
        index.append({
            "name": name,
            "palette_addr": f"0x{addr:08X}",
            "role": role,
            "path": f"{stem}.bgr555.bin",
            "json_path": f"{stem}.json",
        })
    _write_json(root, entries, "graphics/battle_palettes.json", index, kind="battle_palette_index", palette_count=len(index))
    return palettes


def _extract_graphics_assets(root: Path, entries: list[dict[str, Any]], rom: bytes, *, export_common_formats: bool = False) -> None:
    _extract_face_portrait_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_city_info_graphics_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_native_embedded_4bpp_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_native_pointer_table_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_native_tilemap_copy_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_native_direct_load_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_referenced_4bpp_pointer_table_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_referenced_battle_4bpp_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_referenced_bgr555_palette_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_referenced_bgr555_palette_container_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_referenced_bgr555_pointer_table_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_referenced_bgr555_variable_pointer_table_assets(root, entries, rom, export_common_formats=export_common_formats)
    _extract_battle_numeric_glyph_assets(root, entries, rom, export_common_formats=export_common_formats)
    battle_palettes = _extract_battle_palette_assets(root, entries, rom, export_common_formats=export_common_formats)
    battle_bg_palette = battle_palettes["battle_setup_bg_palette_0x20"]
    battle_label_palette = battle_palettes["battle_setup_obj_palette_0x1A0"]
    atlas = _battle_rom.read_gba_battle_command_label_atlas(rom)
    atlas_resource_indices = [
        idx
        for idx in range(_battle_resource_count())
        if _battle_rom.gba_battle_resource_offset(idx, rom) == int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET)
    ]
    if len(atlas_resource_indices) != 1:
        raise ValueError(f"battle command label atlas offset maps to {len(atlas_resource_indices)} battle resources")
    atlas_resource_index = int(atlas_resource_indices[0])
    atlas_compressed_size = _battle_rom.battle_resource_compressed_stream_size_by_offset(
        int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET),
        rom,
    )
    atlas_compressed_addr = int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) + int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET)
    atlas_compressed_path = (
        f"graphics/battle_resources/compressed/resource_{atlas_resource_index:02X}_src_{atlas_compressed_addr:08X}.lz.bin"
    )
    _write_bytes(
        root,
        entries,
        _assets.BATTLE_COMMAND_LABEL_ATLAS_PATH,
        atlas,
        kind="battle_command_label_atlas_4bpp",
        label_count=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_COUNT),
        resource_index=atlas_resource_index,
        resource_offset=f"0x{int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET):X}",
        decompressed_byte_count=len(atlas),
        **_compressed_source_metadata(
            atlas_compressed_addr,
            atlas_compressed_size,
            compressed_path=atlas_compressed_path,
            compression="koei_gba_lz",
        ),
    )

    label_images = _battle_rom.read_gba_battle_command_label_images(rom)
    label_index: list[dict[str, Any]] = []
    for idx, image in enumerate(label_images):
        label_stem = f"graphics/battle_command_labels/label_{idx:02d}"
        _write_palette_image(
            root,
            entries,
            label_stem,
            image,
            kind_base="battle_command_label",
            export_common_formats=export_common_formats,
            palette_bgr555=battle_label_palette,
            palette_addr=GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2],
            palette_role="battle_setup_obj_palette_0x1A0",
            transparent_index=0,
            label_index=idx,
            width=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
            height=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
        )
        label_x4_paths = _write_readable_x4_image(
            root,
            entries,
            label_stem,
            image,
            kind_base="battle_command_label",
            export_common_formats=export_common_formats,
            palette_bgr555=battle_label_palette,
            palette_addr=GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2],
            palette_role="battle_setup_obj_palette_0x1A0_scaled_for_inspection",
            transparent_index=0,
            label_index=idx,
            width=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
            height=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
            layout_role="battle_command_label_24x24",
        )
        label_index.append({
            "label_index": idx,
            "pgm_path": f"{label_stem}.pgm",
            "bmp_path": f"{label_stem}.bmp" if export_common_formats else "",
            "png_path": f"{label_stem}.png" if export_common_formats else "",
            "x4_pgm_path": str(label_x4_paths.get("pgm_path", "")),
            "x4_bmp_path": str(label_x4_paths.get("bmp_path", "")),
            "x4_png_path": str(label_x4_paths.get("png_path", "")),
        })
    label_sheet_columns = 5
    label_sheet_rows = (len(label_images) + label_sheet_columns - 1) // label_sheet_columns
    label_sheet = _image_contact_sheet(label_images, columns=label_sheet_columns)
    battle_resource_label_atlas_paths: dict[str, str] = {}
    _write_palette_image(
        root,
        entries,
        "graphics/battle_command_labels/atlas_contact",
        label_sheet,
        kind_base="battle_command_label_contact_sheet",
        export_common_formats=export_common_formats,
        palette_bgr555=battle_label_palette,
        palette_addr=GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2],
        palette_role="battle_setup_obj_palette_0x1A0",
        transparent_index=0,
        label_count=len(label_images),
        label_columns=label_sheet_columns,
        label_rows=label_sheet_rows,
        label_width=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
        label_height=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
        width=label_sheet_columns * int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
        height=label_sheet_rows * int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
    )
    if export_common_formats:
        battle_resource_label_atlas_stem = (
            f"graphics/battle_resources/command_label_atlas/resource_{atlas_resource_index:02X}_labels_contact"
        )
        label_sheet_width = label_sheet_columns * int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH)
        label_sheet_height = label_sheet_rows * int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT)
        _write_palette_image(
            root,
            entries,
            battle_resource_label_atlas_stem,
            label_sheet,
            kind_base="battle_resource_command_label_atlas_contact_sheet",
            export_common_formats=True,
            palette_bgr555=battle_label_palette,
            palette_addr=GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2],
            palette_role="battle_setup_obj_palette_0x1A0",
            transparent_index=0,
            resource_index=atlas_resource_index,
            resource_offset=f"0x{int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET):X}",
            compressed_addr=f"0x{atlas_compressed_addr:08X}",
            compressed_size=int(atlas_compressed_size),
            raw_atlas_path=_assets.BATTLE_COMMAND_LABEL_ATLAS_PATH,
            decoded_label_index_path="graphics/battle_command_labels.json",
            label_count=len(label_images),
            label_columns=label_sheet_columns,
            label_rows=label_sheet_rows,
            label_width=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
            label_height=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
            width=label_sheet_width,
            height=label_sheet_height,
            layout_role="battle_resource_command_label_atlas_30_labels_contact",
        )
        scale = 4
        label_sheet_x4 = _scale_index_image(label_sheet, scale=scale)
        _write_palette_image(
            root,
            entries,
            f"{battle_resource_label_atlas_stem}_x{scale}",
            label_sheet_x4,
            kind_base=f"battle_resource_command_label_atlas_contact_sheet_x{scale}",
            export_common_formats=True,
            palette_bgr555=battle_label_palette,
            palette_addr=GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2],
            palette_role="battle_setup_obj_palette_0x1A0_scaled_for_inspection",
            transparent_index=0,
            resource_index=atlas_resource_index,
            resource_offset=f"0x{int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET):X}",
            compressed_addr=f"0x{atlas_compressed_addr:08X}",
            compressed_size=int(atlas_compressed_size),
            raw_atlas_path=_assets.BATTLE_COMMAND_LABEL_ATLAS_PATH,
            decoded_label_index_path="graphics/battle_command_labels.json",
            label_count=len(label_images),
            label_columns=label_sheet_columns,
            label_rows=label_sheet_rows,
            label_width=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
            label_height=int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
            width=label_sheet_width * scale,
            height=label_sheet_height * scale,
            scale=scale,
            layout_role=f"battle_resource_command_label_atlas_30_labels_contact_readable_x{scale}",
        )
        battle_resource_label_atlas_paths = {
            "contact_pgm_path": f"{battle_resource_label_atlas_stem}.pgm",
            "contact_bmp_path": f"{battle_resource_label_atlas_stem}.bmp",
            "contact_png_path": f"{battle_resource_label_atlas_stem}.png",
            "contact_x4_pgm_path": f"{battle_resource_label_atlas_stem}_x4.pgm",
            "contact_x4_bmp_path": f"{battle_resource_label_atlas_stem}_x4.bmp",
            "contact_x4_png_path": f"{battle_resource_label_atlas_stem}_x4.png",
        }
    _write_json(
        root,
        entries,
        "graphics/battle_command_labels.json",
        {
            "label_count": len(label_images),
            "label_width": int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH),
            "label_height": int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT),
            "palette_addr": f"0x{GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2]:08X}",
            "palette_role": "battle_setup_obj_palette_0x1A0",
            "labels": label_index,
        },
        kind="battle_command_label_palette_images",
        label_count=len(label_images),
    )

    battle_resource_index: list[dict[str, Any]] = []
    battle_resource_contact_images: list[tuple[tuple[int, ...], ...]] = []
    for idx in range(_battle_resource_count()):
        resource_offset = _battle_rom.gba_battle_resource_offset(idx, rom)
        payload = _battle_rom.decompress_battle_resource_exact(idx, rom, is_offset=False)
        compressed_size = _battle_rom.battle_resource_compressed_stream_size_by_offset(resource_offset, rom)
        compressed_addr = int(_battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR) + int(resource_offset)
        compressed_rel = f"graphics/battle_resources/compressed/resource_{idx:02X}_src_{compressed_addr:08X}.lz.bin"
        _write_bytes(
            root,
            entries,
            compressed_rel,
            _rom_slice(rom, compressed_addr, compressed_size),
            kind="battle_resource_compressed_stream",
            source_addr=f"0x{compressed_addr:08X}",
            resource_index=int(idx),
            resource_offset=f"0x{int(resource_offset):X}",
            byte_count=int(compressed_size),
            decompressed_byte_count=len(payload),
            compression="koei_gba_lz",
        )
        rel = _assets.BATTLE_RESOURCE_TEMPLATE.format(resource_index=idx)
        _write_bytes(
            root,
            entries,
            rel,
            payload,
            kind="battle_resource_decompressed",
            resource_index=int(idx),
            resource_offset=f"0x{int(resource_offset):X}",
            decompressed_byte_count=len(payload),
            **_compressed_source_metadata(
                compressed_addr,
                compressed_size,
                compressed_path=compressed_rel,
                compression="koei_gba_lz",
            ),
        )
        item: dict[str, Any] = {
            "resource_index": int(idx),
            "resource_offset": f"0x{int(resource_offset):X}",
            "path": rel,
            "compressed_path": compressed_rel,
            "compressed_addr": f"0x{compressed_addr:08X}",
            "compressed_size": int(compressed_size),
            "size": len(payload),
            "sha256_hex": sha256(payload).hexdigest(),
            "is_4bpp_tile_multiple": bool(len(payload) and len(payload) % int(_battle_rom.GBA_4BPP_TILE_BYTES) == 0),
        }
        template_role = GBA_BATTLE_TEMPLATE_RESOURCE_ROLE_BY_INDEX.get(int(idx), "")
        if template_role:
            item.update({
                "battle_template_role": template_role,
                "battle_template_selector_addr": "0x080474BC",
                "battle_template_summary_tsv_path": "data/battle_template_payload_summary.tsv",
                "battle_template_bytes_tsv_path": "data/battle_template_payload_bytes.tsv",
            })
        if int(idx) == atlas_resource_index:
            item.update({
                "command_label_atlas_role": "battle_command_label_atlas",
                "command_label_palette_addr": f"0x{GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2]:08X}",
                "command_label_palette_role": "battle_setup_obj_palette_0x1A0",
                "command_label_atlas_raw_path": _assets.BATTLE_COMMAND_LABEL_ATLAS_PATH,
                "command_label_index_path": "graphics/battle_command_labels.json",
                **battle_resource_label_atlas_paths,
            })
        if bool(item["is_4bpp_tile_multiple"]):
            tile_count = len(payload) // int(_battle_rom.GBA_4BPP_TILE_BYTES)
            sheet_columns = 16
            sheet_rows = (tile_count + sheet_columns - 1) // sheet_columns
            sheet_width = sheet_columns * int(_battle_rom.GBA_4BPP_TILE_WIDTH)
            sheet_height = sheet_rows * int(_battle_rom.GBA_4BPP_TILE_HEIGHT)
            sheet_layout_role = (
                "battle_template_payload_4bpp_index_visualization"
                if template_role
                else "battle_resource_linear_4bpp_tile_order"
            )
            sheet = _tile_sheet_image_from_4bpp(payload, columns=sheet_columns)
            if export_common_formats:
                battle_resource_contact_images.append(sheet)
            sheet_stem = f"graphics/battle_resources/tile_sheets/resource_{idx:02X}"
            _write_palette_image(
                root,
                entries,
                sheet_stem,
                sheet,
                kind_base="battle_resource_tilesheet",
                export_common_formats=export_common_formats,
                resource_index=int(idx),
                tile_count=tile_count,
                tile_columns=sheet_columns,
                tile_rows=sheet_rows,
                layout_role=sheet_layout_role,
                width=sheet_width,
                height=sheet_height,
            )
            readable_x4_paths = _write_readable_x4_image(
                root,
                entries,
                sheet_stem,
                sheet,
                kind_base="battle_resource_tilesheet",
                export_common_formats=export_common_formats,
                resource_index=int(idx),
                tile_count=tile_count,
                tile_columns=sheet_columns,
                tile_rows=sheet_rows,
                layout_role=sheet_layout_role,
                width=sheet_width,
                height=sheet_height,
            )
            tile_sheet_palette_variant_paths: list[dict[str, Any]] = []
            if int(idx) == atlas_resource_index:
                variant_name = "battle_setup_obj_palette_0x1a0"
                variant_stem = f"{sheet_stem}_{variant_name}"
                _write_palette_image(
                    root,
                    entries,
                    variant_stem,
                    sheet,
                    kind_base="battle_resource_tilesheet_palette",
                    export_common_formats=export_common_formats,
                    palette_bgr555=battle_label_palette,
                    palette_addr=GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2],
                    palette_role="battle_command_label_atlas_obj_palette_0x1A0",
                    transparent_index=0,
                    write_pgm=False,
                    resource_index=int(idx),
                    tile_count=tile_count,
                    tile_columns=sheet_columns,
                    tile_rows=sheet_rows,
                    layout_role="battle_command_label_atlas_linear_4bpp_tile_order",
                    command_label_atlas_role="battle_command_label_atlas",
                    width=sheet_width,
                    height=sheet_height,
                )
                tile_sheet_palette_variant_paths.append({
                    "name": variant_name,
                    "palette_addr": f"0x{GBA_BATTLE_SETUP_OBJ_PALETTE_ADDRS[2]:08X}",
                    "palette_role": "battle_command_label_atlas_obj_palette_0x1A0",
                    "exact_palette_source": "battle_setup_obj_palette_0x1A0",
                    "bmp_path": f"{variant_stem}.bmp" if export_common_formats else "",
                    "png_path": f"{variant_stem}.png" if export_common_formats else "",
                })
            item.update({
                "tile_count": tile_count,
                "tile_columns": sheet_columns,
                "tile_rows": sheet_rows,
                "layout_role": sheet_layout_role,
                "tile_sheet_pgm_path": f"{sheet_stem}.pgm",
                "tile_sheet_bmp_path": f"{sheet_stem}.bmp" if export_common_formats else "",
                "tile_sheet_png_path": f"{sheet_stem}.png" if export_common_formats else "",
                "tile_sheet_x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
                "tile_sheet_x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
                "tile_sheet_x4_png_path": str(readable_x4_paths.get("png_path", "")),
                "tile_sheet_palette_variant_paths": tile_sheet_palette_variant_paths,
            })
        elif int(idx) in GBA_BATTLE_RESOURCE_TILEMAP_LAYOUTS:
            layout = GBA_BATTLE_RESOURCE_TILEMAP_LAYOUTS[int(idx)]
            width_tiles = int(layout["width_tiles"])
            height_tiles = int(layout["height_tiles"])
            layout_role = str(layout["layout_role"])
            entry_count = width_tiles * height_tiles
            if len(payload) != entry_count * 2:
                raise ValueError(
                    f"battle resource {idx} tilemap size mismatch: "
                    f"0x{len(payload):X} != 0x{entry_count * 2:X}"
                )
            tilemap_entries = _tilemap_copy_entries(payload, width_tiles=width_tiles, height_tiles=height_tiles)
            tilemap_summary = _tilemap_copy_summary(tilemap_entries)
            tilemap_stem = f"graphics/battle_resources/tilemaps/resource_{idx:02X}"
            tile_index_image = _tilemap_copy_index_image(tilemap_entries, width_tiles=width_tiles, height_tiles=height_tiles)
            tile_index_stem = f"{tilemap_stem}_tile_indices"
            _write_palette_image(
                root,
                entries,
                tile_index_stem,
                tile_index_image,
                kind_base="battle_resource_tilemap_tile_index",
                export_common_formats=export_common_formats,
                max_value=1023,
                resource_index=int(idx),
                resource_offset=f"0x{int(resource_offset):X}",
                width_tiles=width_tiles,
                height_tiles=height_tiles,
                entry_count=entry_count,
                layout_role=f"{layout_role}_tile_index_visualization",
                width=width_tiles * 8,
                height=height_tiles * 8,
            )
            palette_bank_image = _tilemap_copy_palette_bank_image(tilemap_entries, width_tiles=width_tiles, height_tiles=height_tiles)
            palette_bank_stem = f"{tilemap_stem}_palette_banks"
            _write_palette_image(
                root,
                entries,
                palette_bank_stem,
                palette_bank_image,
                kind_base="battle_resource_tilemap_palette_bank",
                export_common_formats=export_common_formats,
                max_value=15,
                resource_index=int(idx),
                resource_offset=f"0x{int(resource_offset):X}",
                width_tiles=width_tiles,
                height_tiles=height_tiles,
                entry_count=entry_count,
                layout_role=f"{layout_role}_palette_bank_visualization",
                width=width_tiles * 8,
                height=height_tiles * 8,
            )
            item.update({
                "tilemap_width_tiles": width_tiles,
                "tilemap_height_tiles": height_tiles,
                "tilemap_entry_count": entry_count,
                "tilemap_summary": tilemap_summary,
                "layout_role": layout_role,
                "tile_index_pgm_path": f"{tile_index_stem}.pgm",
                "tile_index_bmp_path": f"{tile_index_stem}.bmp" if export_common_formats else "",
                "tile_index_png_path": f"{tile_index_stem}.png" if export_common_formats else "",
                "palette_bank_pgm_path": f"{palette_bank_stem}.pgm",
                "palette_bank_bmp_path": f"{palette_bank_stem}.bmp" if export_common_formats else "",
                "palette_bank_png_path": f"{palette_bank_stem}.png" if export_common_formats else "",
            })
            render_paths: list[dict[str, Any]] = []
            for render_spec in tuple(layout.get("render_specs", ())):
                tile_resource_index = int(render_spec["tile_resource_index"])
                tile_payload = _battle_rom.decompress_battle_resource_exact(tile_resource_index, rom, is_offset=False)
                bits_per_pixel = int(render_spec["bits_per_pixel"])
                rendered = _render_tilemap_image(
                    tile_payload,
                    payload,
                    bits_per_pixel=bits_per_pixel,
                    width_tiles=width_tiles,
                    height_tiles=height_tiles,
                    tile_base=int(render_spec["tile_base"]),
                )
                windows = tuple(tuple(int(v) for v in window) for window in tuple(render_spec["palette_windows"]))
                palette = _combined_bgr555_palette(rom, windows)
                render_name = str(render_spec["name"])
                render_stem = f"graphics/battle_resources/tilemaps/{render_name}"
                render_metadata = {
                    "resource_index": int(idx),
                    "resource_offset": f"0x{int(resource_offset):X}",
                    "tile_resource_index": tile_resource_index,
                    "tile_resource_path": _assets.BATTLE_RESOURCE_TEMPLATE.format(resource_index=tile_resource_index),
                    "width_tiles": width_tiles,
                    "height_tiles": height_tiles,
                    "entry_count": entry_count,
                    "bits_per_pixel": bits_per_pixel,
                    "tile_base": int(render_spec["tile_base"]),
                    "palette_windows": _palette_window_metadata(windows),
                    "palette_window_count": len(windows),
                    "render_evidence": str(render_spec["evidence"]),
                    "layout_role": f"{layout_role}_render",
                    "width": width_tiles * 8,
                    "height": height_tiles * 8,
                }
                _write_palette_image(
                    root,
                    entries,
                    render_stem,
                    rendered,
                    kind_base="battle_resource_tilemap_render",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(windows[0][1]),
                    palette_role=str(render_spec["palette_role"]),
                    transparent_index=None,
                    **render_metadata,
                )
                readable_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    render_stem,
                    rendered,
                    kind_base="battle_resource_tilemap_render",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    palette_bgr555=palette,
                    palette_addr=int(windows[0][1]),
                    palette_role=f"{render_spec['palette_role']}_readable_x4",
                    transparent_index=None,
                    **render_metadata,
                )
                render_paths.append({
                    "name": render_name,
                    "tile_resource_index": tile_resource_index,
                    "tile_resource_path": _assets.BATTLE_RESOURCE_TEMPLATE.format(resource_index=tile_resource_index),
                    "bits_per_pixel": bits_per_pixel,
                    "tile_base": int(render_spec["tile_base"]),
                    "palette_windows": _palette_window_metadata(windows),
                    "render_evidence": str(render_spec["evidence"]),
                    "pgm_path": f"{render_stem}.pgm",
                    "bmp_path": f"{render_stem}.bmp" if export_common_formats else "",
                    "png_path": f"{render_stem}.png" if export_common_formats else "",
                    "x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
                    "x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
                    "x4_png_path": str(readable_x4_paths.get("png_path", "")),
                })
            if render_paths:
                item["render_paths"] = render_paths
        battle_resource_index.append(item)
    battle_resource_contact_sheet_paths: dict[str, str] = {}
    if export_common_formats and battle_resource_contact_images:
        contact_columns = 8
        cell_width = max(len(image[0]) for image in battle_resource_contact_images)
        cell_height = max(len(image) for image in battle_resource_contact_images)
        contact_rows = (len(battle_resource_contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _fixed_cell_image_contact_sheet(
            battle_resource_contact_images,
            columns=contact_columns,
            cell_width=cell_width,
            cell_height=cell_height,
        )
        contact_stem = "graphics/battle_resources/tile_sheets_contact"
        _write_palette_image(
            root,
            entries,
            contact_stem,
            contact_sheet,
            kind_base="battle_resource_tilesheet_contact_sheet",
            export_common_formats=True,
            max_value=15,
            resource_count=len(battle_resource_contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=cell_width,
            cell_height=cell_height,
            width=len(contact_sheet[0]),
            height=len(contact_sheet),
            bits_per_pixel=4,
            layout_role="battle_resource_tilesheet_fixed_cell_contact_sheet",
        )
        battle_resource_contact_sheet_paths.update({
            "contact_sheet_pgm_path": f"{contact_stem}.pgm",
            "contact_sheet_bmp_path": f"{contact_stem}.bmp",
            "contact_sheet_png_path": f"{contact_stem}.png",
        })
    if battle_resource_contact_sheet_paths:
        _write_json(
            root,
            entries,
            "graphics/battle_resource_contact_sheets.json",
            {
                "tile_sheet_contact": {
                    "resource_count": len(battle_resource_contact_images),
                    "contact_columns": 8,
                    **battle_resource_contact_sheet_paths,
                },
            },
            kind="battle_resource_contact_sheet_index",
            resource_count=len(battle_resource_contact_images),
        )
    _write_json(root, entries, "graphics/battle_resources.json", battle_resource_index, kind="battle_resource_index", resource_count=len(battle_resource_index))

    battle_map_index: list[dict[str, Any]] = []
    terrain_resource_indices: set[int] = set()
    for family, mode_flag, count in (
        ("compact", 0, int(_battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT)),
        ("direct", 1, int(_battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT)),
    ):
        for map_class in range(count):
            raw_idx, packed_idx = _battle_rom.gba_battle_terrain_resource_indices(map_class=map_class, mode_flag=mode_flag)
            visual_idx = _battle_rom.gba_battle_visual_resource_index(map_class=map_class, mode_flag=mode_flag)
            terrain_resource_indices.update((int(raw_idx), int(packed_idx), int(visual_idx)))
            battle_map_index.append({
                "family": family,
                "map_class": int(map_class),
                "mode_flag": int(mode_flag),
                "raw_resource_index": int(raw_idx),
                "packed_resource_index": int(packed_idx),
                "visual_resource_index": int(visual_idx),
                "visual_bin_path": f"graphics/battle_backgrounds/{family}/bg_m{map_class:02X}_mode{mode_flag}.bin",
                "terrain_summary_path": f"data/battle_terrain/{family}/m{map_class:02X}_mode{mode_flag}_summary.json",
            })
    terrain_resource_index: list[dict[str, Any]] = []
    terrain_grid_contact_images: list[tuple[tuple[int, ...], ...]] = []
    terrain_background_contact_images: list[tuple[tuple[int, ...], ...]] = []
    for idx in sorted(terrain_resource_indices):
        payload = _battle_rom.decompress_gba_battle_terrain_resource(idx, rom)
        resource_offset = _battle_rom.gba_battle_terrain_resource_offset(idx, rom)
        compressed_size = _battle_rom.battle_terrain_resource_compressed_stream_size(idx, rom)
        compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(resource_offset)
        compressed_rel = f"graphics/battle_terrain_resources/compressed/resource_{idx:03X}_src_{compressed_addr:08X}.lz.bin"
        _write_bytes(
            root,
            entries,
            compressed_rel,
            _rom_slice(rom, compressed_addr, compressed_size),
            kind="battle_terrain_resource_compressed_stream",
            source_addr=f"0x{compressed_addr:08X}",
            resource_index=int(idx),
            resource_offset=f"0x{int(resource_offset):X}",
            byte_count=int(compressed_size),
            decompressed_byte_count=len(payload),
            compression="koei_gba_lz",
        )
        resource_path = _assets.BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=idx)
        _write_bytes(
            root,
            entries,
            resource_path,
            payload,
            kind="battle_terrain_resource_decompressed",
            resource_index=int(idx),
            resource_offset=f"0x{int(resource_offset):X}",
            decompressed_byte_count=len(payload),
            **_compressed_source_metadata(
                compressed_addr,
                compressed_size,
                compressed_path=compressed_rel,
                compression="koei_gba_lz",
            ),
        )
        item: dict[str, Any] = {
            "resource_index": int(idx),
            "resource_offset": f"0x{int(resource_offset):X}",
            "compressed_path": compressed_rel,
            "compressed_addr": f"0x{compressed_addr:08X}",
            "compressed_size": int(compressed_size),
            "payload_size": len(payload),
            "raw_path": resource_path,
        }
        if len(payload) == int(_battle_rom.GBA_BATTLE_GRID_CELL_COUNT):
            image = _scaled_grid_image(
                payload,
                width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                cell_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            )
            if export_common_formats:
                terrain_grid_contact_images.append(image)
            stem = f"graphics/battle_terrain_resources/resource_{idx:03X}_grid"
            _write_palette_image(
                root,
                entries,
                stem,
                image,
                kind_base="battle_terrain_resource_grid",
                export_common_formats=export_common_formats,
                max_value=255,
                resource_index=int(idx),
                payload_size=len(payload),
                grid_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                grid_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                cell_pixel_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                layout_role="battle_terrain_resource_20x11_byte_grid",
                width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            )
            readable_x4_paths = _write_readable_x4_image(
                root,
                entries,
                stem,
                image,
                kind_base="battle_terrain_resource_grid",
                export_common_formats=export_common_formats,
                max_value=255,
                resource_index=int(idx),
                payload_size=len(payload),
                grid_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                grid_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                cell_pixel_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                layout_role="battle_terrain_resource_20x11_byte_grid",
                width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            )
            item.update({
                "layout_role": "battle_terrain_resource_20x11_byte_grid",
                "grid_width": int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                "grid_height": int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                "width": int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                "height": int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                "grid_pgm_path": f"{stem}.pgm",
                "grid_bmp_path": f"{stem}.bmp" if export_common_formats else "",
                "grid_png_path": f"{stem}.png" if export_common_formats else "",
                "grid_x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
                "grid_x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
                "grid_x4_png_path": str(readable_x4_paths.get("png_path", "")),
            })
        elif len(payload) >= int(_battle_rom.GBA_4BPP_TILE_BYTES) * int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT):
            tiles = _battle_rom.decode_gba_4bpp_tiles(
                payload,
                tile_count=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT),
            )
            image = _battle_rom.stitch_gba_4bpp_tile_grid(
                tiles,
                tile_width=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_WIDTH),
                tile_height=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_HEIGHT),
            )
            if export_common_formats:
                terrain_background_contact_images.append(image)
            stem = f"graphics/battle_terrain_resources/resource_{idx:03X}_background"
            _write_palette_image(
                root,
                entries,
                stem,
                image,
                kind_base="battle_terrain_resource_background",
                export_common_formats=export_common_formats,
                palette_bgr555=battle_bg_palette,
                palette_addr=GBA_BATTLE_SETUP_BG_PALETTE_ADDR,
                palette_role="battle_setup_bg_palette_0x20",
                transparent_index=0,
                resource_index=int(idx),
                payload_size=len(payload),
                tile_count=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT),
                tile_columns=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_WIDTH),
                tile_rows=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_HEIGHT),
                layout_role="battle_terrain_resource_10x11_4bpp_background",
                width=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
                height=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
            )
            readable_x4_paths = _write_readable_x4_image(
                root,
                entries,
                stem,
                image,
                kind_base="battle_terrain_resource_background",
                export_common_formats=export_common_formats,
                palette_bgr555=battle_bg_palette,
                palette_addr=GBA_BATTLE_SETUP_BG_PALETTE_ADDR,
                palette_role="battle_setup_bg_palette_0x20_scaled_for_inspection",
                transparent_index=0,
                resource_index=int(idx),
                payload_size=len(payload),
                tile_count=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT),
                tile_columns=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_WIDTH),
                tile_rows=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_HEIGHT),
                layout_role="battle_terrain_resource_10x11_4bpp_background",
                width=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
                height=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
            )
            item.update({
                "layout_role": "battle_terrain_resource_10x11_4bpp_background",
                "tile_count": int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT),
                "tile_columns": int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_WIDTH),
                "tile_rows": int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_HEIGHT),
                "width": int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
                "height": int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
                "background_pgm_path": f"{stem}.pgm",
                "background_bmp_path": f"{stem}.bmp" if export_common_formats else "",
                "background_png_path": f"{stem}.png" if export_common_formats else "",
                "background_x4_pgm_path": str(readable_x4_paths.get("pgm_path", "")),
                "background_x4_bmp_path": str(readable_x4_paths.get("bmp_path", "")),
                "background_x4_png_path": str(readable_x4_paths.get("png_path", "")),
            })
        terrain_resource_index.append(item)
    terrain_resource_contact_sheets: dict[str, dict[str, Any]] = {}
    if export_common_formats and terrain_grid_contact_images:
        contact_columns = 8
        contact_rows = (len(terrain_grid_contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _image_contact_sheet(terrain_grid_contact_images, columns=contact_columns)
        contact_stem = "graphics/battle_terrain_resources/contact_sheet_grids"
        _write_palette_image(
            root,
            entries,
            contact_stem,
            contact_sheet,
            kind_base="battle_terrain_resource_grid_contact_sheet",
            export_common_formats=True,
            max_value=255,
            resource_count=len(terrain_grid_contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            cell_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            width=len(contact_sheet[0]),
            height=len(contact_sheet),
            layout_role="battle_terrain_resource_grid_contact_sheet",
        )
        terrain_resource_contact_sheets["grid_resources"] = {
            "resource_count": len(terrain_grid_contact_images),
            "contact_columns": contact_columns,
            "pgm_path": f"{contact_stem}.pgm",
            "bmp_path": f"{contact_stem}.bmp",
            "png_path": f"{contact_stem}.png",
        }
    if export_common_formats and terrain_background_contact_images:
        contact_columns = 11
        contact_rows = (len(terrain_background_contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _image_contact_sheet(terrain_background_contact_images, columns=contact_columns)
        contact_stem = "graphics/battle_terrain_resources/contact_sheet_backgrounds"
        _write_palette_image(
            root,
            entries,
            contact_stem,
            contact_sheet,
            kind_base="battle_terrain_resource_background_contact_sheet",
            export_common_formats=True,
            palette_bgr555=battle_bg_palette,
            palette_addr=GBA_BATTLE_SETUP_BG_PALETTE_ADDR,
            palette_role="battle_setup_bg_palette_0x20",
            transparent_index=0,
            resource_count=len(terrain_background_contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
            cell_height=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
            width=len(contact_sheet[0]),
            height=len(contact_sheet),
            layout_role="battle_terrain_resource_background_contact_sheet",
        )
        terrain_resource_contact_sheets["background_resources"] = {
            "resource_count": len(terrain_background_contact_images),
            "contact_columns": contact_columns,
            "pgm_path": f"{contact_stem}.pgm",
            "bmp_path": f"{contact_stem}.bmp",
            "png_path": f"{contact_stem}.png",
        }
    if terrain_resource_contact_sheets:
        _write_json(
            root,
            entries,
            "graphics/battle_terrain_resource_contact_sheets.json",
            terrain_resource_contact_sheets,
            kind="battle_terrain_resource_contact_sheet_index",
            grid_resource_count=len(terrain_grid_contact_images),
            background_resource_count=len(terrain_background_contact_images),
        )
    _write_json(
        root,
        entries,
        "graphics/battle_terrain_resources.json",
        terrain_resource_index,
        kind="battle_terrain_resource_index",
        resource_count=len(terrain_resource_index),
        grid_resource_count=sum(1 for item in terrain_resource_index if item.get("layout_role") == "battle_terrain_resource_20x11_byte_grid"),
        background_resource_count=sum(1 for item in terrain_resource_index if item.get("layout_role") == "battle_terrain_resource_10x11_4bpp_background"),
    )
    _write_json(root, entries, "data/battle_maps.json", battle_map_index, kind="battle_map_resource_index", map_count=len(battle_map_index), resource_count=len(terrain_resource_indices))

    background_index: list[dict[str, Any]] = []
    battle_background_contact_images: list[tuple[tuple[int, ...], ...]] = []
    battle_visual_layer_contact_images: list[tuple[tuple[int, ...], ...]] = []
    battle_terrain_layer_contact_images: dict[tuple[str, str], list[tuple[tuple[int, ...], ...]]] = {}
    for family, mode_flag, count in (
        ("compact", 0, int(_battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT)),
        ("direct", 1, int(_battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT)),
    ):
        for map_class in range(count):
            raw_idx, packed_idx = _battle_rom.gba_battle_terrain_resource_indices(map_class=map_class, mode_flag=mode_flag)
            visual_idx = _battle_rom.gba_battle_visual_resource_index(map_class=map_class, mode_flag=mode_flag)
            bg_stem = f"graphics/battle_backgrounds/{family}/bg_m{map_class:02X}_mode{mode_flag}"
            visual = _battle_rom.decompress_gba_battle_visual_resource(map_class=map_class, mode_flag=mode_flag, rom=rom)
            visual_resource_offset = _battle_rom.gba_battle_terrain_resource_offset(int(visual_idx), rom)
            visual_compressed_size = _battle_rom.battle_terrain_resource_compressed_stream_size(int(visual_idx), rom)
            visual_compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(visual_resource_offset)
            visual_compressed_path = (
                f"graphics/battle_terrain_resources/compressed/resource_{int(visual_idx):03X}_src_{visual_compressed_addr:08X}.lz.bin"
            )
            _write_bytes(
                root,
                entries,
                f"{bg_stem}.bin",
                visual,
                kind="battle_background_decompressed",
                map_family=family,
                map_class=map_class,
                mode_flag=mode_flag,
                visual_resource_index=int(visual_idx),
                visual_resource_offset=f"0x{int(visual_resource_offset):X}",
                decompressed_byte_count=len(visual),
                **_compressed_source_metadata(
                    visual_compressed_addr,
                    visual_compressed_size,
                    compressed_path=visual_compressed_path,
                    compression="koei_gba_lz",
                ),
            )
            background_full = len(visual) >= int(_battle_rom.GBA_4BPP_TILE_BYTES) * int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT)
            background_x4_paths: dict[str, Any] = {}
            visual_layer_paths: dict[str, str] = {}
            if background_full:
                tiles = _battle_rom.decode_gba_4bpp_tiles(visual, tile_count=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_COUNT))
                bg = _battle_rom.stitch_gba_4bpp_tile_grid(
                    tiles,
                    tile_width=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_WIDTH),
                    tile_height=int(_battle_display.GBA_BATTLE_BACKGROUND_TILE_HEIGHT),
                )
                if export_common_formats:
                    battle_background_contact_images.append(bg)
                _write_palette_image(
                    root,
                    entries,
                    bg_stem,
                    bg,
                    kind_base="battle_background",
                    export_common_formats=export_common_formats,
                    palette_bgr555=battle_bg_palette,
                    palette_addr=GBA_BATTLE_SETUP_BG_PALETTE_ADDR,
                    palette_role="battle_setup_bg_palette_0x20",
                    transparent_index=0,
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    visual_resource_index=int(visual_idx),
                    width=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
                    height=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
                )
                background_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    bg_stem,
                    bg,
                    kind_base="battle_background",
                    export_common_formats=export_common_formats,
                    palette_bgr555=battle_bg_palette,
                    palette_addr=GBA_BATTLE_SETUP_BG_PALETTE_ADDR,
                    palette_role="battle_setup_bg_palette_0x20_scaled_for_inspection",
                    transparent_index=0,
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    visual_resource_index=int(visual_idx),
                    width=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
                    height=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
                )
            elif len(visual) == int(_battle_rom.GBA_BATTLE_GRID_CELL_COUNT):
                visual_layer = _scaled_grid_image(
                    visual,
                    width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                    height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                    cell_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                )
                if export_common_formats:
                    battle_visual_layer_contact_images.append(visual_layer)
                visual_layer_stem = f"{bg_stem}_visual_layer"
                _write_palette_image(
                    root,
                    entries,
                    visual_layer_stem,
                    visual_layer,
                    kind_base="battle_visual_layer",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    visual_resource_index=int(visual_idx),
                    grid_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                    grid_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                    cell_pixel_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                )
                readable_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    visual_layer_stem,
                    visual_layer,
                    kind_base="battle_visual_layer",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    visual_resource_index=int(visual_idx),
                    grid_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                    grid_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                    cell_pixel_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                )
                visual_layer_paths["visual_layer_pgm_path"] = f"{visual_layer_stem}.pgm"
                if export_common_formats:
                    visual_layer_paths["visual_layer_bmp_path"] = f"{visual_layer_stem}.bmp"
                    visual_layer_paths["visual_layer_png_path"] = f"{visual_layer_stem}.png"
                    visual_layer_paths["visual_layer_x4_pgm_path"] = str(readable_x4_paths.get("pgm_path", ""))
                    visual_layer_paths["visual_layer_x4_bmp_path"] = str(readable_x4_paths.get("bmp_path", ""))
                    visual_layer_paths["visual_layer_x4_png_path"] = str(readable_x4_paths.get("png_path", ""))
            layers = _battle_rom.load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=rom)
            layer_paths: dict[str, str] = {}
            raw_resource_offset = _battle_rom.gba_battle_terrain_resource_offset(int(raw_idx), rom)
            packed_resource_offset = _battle_rom.gba_battle_terrain_resource_offset(int(packed_idx), rom)
            raw_compressed_size = _battle_rom.battle_terrain_resource_compressed_stream_size(int(raw_idx), rom)
            packed_compressed_size = _battle_rom.battle_terrain_resource_compressed_stream_size(int(packed_idx), rom)
            raw_compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(raw_resource_offset)
            packed_compressed_addr = int(_battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR) + int(packed_resource_offset)
            for layer_name, payload in (
                ("raw", layers.raw_layer),
                ("low", layers.low_layer),
                ("high", layers.high_layer),
            ):
                data_path = f"data/battle_terrain/{family}/m{map_class:02X}_mode{mode_flag}_{layer_name}.bin"
                _write_bytes(
                    root,
                    entries,
                    data_path,
                    payload,
                    kind=f"battle_terrain_{layer_name}_layer",
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    raw_resource_index=int(raw_idx),
                    packed_resource_index=int(packed_idx),
                    raw_resource_offset=f"0x{int(raw_resource_offset):X}",
                    packed_resource_offset=f"0x{int(packed_resource_offset):X}",
                    derived_from_raw_resource_path=_assets.BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=int(raw_idx)),
                    derived_from_packed_resource_path=_assets.BATTLE_TERRAIN_RESOURCE_TEMPLATE.format(resource_index=int(packed_idx)),
                    raw_compressed_source_addr=f"0x{raw_compressed_addr:08X}",
                    raw_compressed_source_offset=f"0x{_rom_file_offset(raw_compressed_addr):06X}",
                    raw_compressed_byte_count=int(raw_compressed_size),
                    packed_compressed_source_addr=f"0x{packed_compressed_addr:08X}",
                    packed_compressed_source_offset=f"0x{_rom_file_offset(packed_compressed_addr):06X}",
                    packed_compressed_byte_count=int(packed_compressed_size),
                    derived_from_chain="0x08047140 terrain loader -> 0x08046F24 unpack",
                )
                image = _scaled_grid_image(
                    payload,
                    width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                    height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                    cell_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                )
                if export_common_formats:
                    battle_terrain_layer_contact_images.setdefault((family, layer_name), []).append(image)
                layer_stem = f"graphics/battle_terrain_layers/{family}/m{map_class:02X}_mode{mode_flag}_{layer_name}"
                _write_palette_image(
                    root,
                    entries,
                    layer_stem,
                    image,
                    kind_base=f"battle_terrain_{layer_name}_layer",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    raw_resource_index=int(raw_idx),
                    packed_resource_index=int(packed_idx),
                    grid_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                    grid_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                    cell_pixel_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                )
                readable_x4_paths = _write_readable_x4_image(
                    root,
                    entries,
                    layer_stem,
                    image,
                    kind_base=f"battle_terrain_{layer_name}_layer",
                    export_common_formats=export_common_formats,
                    max_value=255,
                    map_family=family,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    raw_resource_index=int(raw_idx),
                    packed_resource_index=int(packed_idx),
                    grid_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH),
                    grid_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT),
                    cell_pixel_size=int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                    height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                )
                layer_paths[f"{layer_name}_bin_path"] = data_path
                layer_paths[f"{layer_name}_pgm_path"] = f"{layer_stem}.pgm"
                if export_common_formats:
                    layer_paths[f"{layer_name}_bmp_path"] = f"{layer_stem}.bmp"
                    layer_paths[f"{layer_name}_png_path"] = f"{layer_stem}.png"
                    layer_paths[f"{layer_name}_x4_pgm_path"] = str(readable_x4_paths.get("pgm_path", ""))
                    layer_paths[f"{layer_name}_x4_bmp_path"] = str(readable_x4_paths.get("bmp_path", ""))
                    layer_paths[f"{layer_name}_x4_png_path"] = str(readable_x4_paths.get("png_path", ""))
            summary_path = f"data/battle_terrain/{family}/m{map_class:02X}_mode{mode_flag}_summary.json"
            summary = layers.summary()
            _write_json(root, entries, summary_path, summary, kind="battle_terrain_summary", map_family=family, map_class=map_class, mode_flag=mode_flag, raw_resource_index=int(raw_idx), packed_resource_index=int(packed_idx))
            background_index.append({
                "family": family,
                "map_class": int(map_class),
                "mode_flag": int(mode_flag),
                "raw_resource_index": int(raw_idx),
                "packed_resource_index": int(packed_idx),
                "visual_resource_index": int(visual_idx),
                "visual_payload_size": len(visual),
                "has_full_background_image": background_full,
                "background_pgm_path": f"{bg_stem}.pgm" if background_full else "",
                "background_bmp_path": f"{bg_stem}.bmp" if export_common_formats and background_full else "",
                "background_png_path": f"{bg_stem}.png" if export_common_formats and background_full else "",
                "background_x4_pgm_path": str(background_x4_paths.get("pgm_path", "")),
                "background_x4_bmp_path": str(background_x4_paths.get("bmp_path", "")),
                "background_x4_png_path": str(background_x4_paths.get("png_path", "")),
                "background_bin_path": f"{bg_stem}.bin",
                "visual_layer_paths": visual_layer_paths,
                "terrain_summary_path": summary_path,
                "terrain_layer_paths": layer_paths,
                "terrain_summary": summary,
            })
    battle_background_contact_sheets: dict[str, dict[str, Any]] = {}
    if export_common_formats and battle_background_contact_images:
        contact_columns = 12
        contact_rows = (len(battle_background_contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _image_contact_sheet(battle_background_contact_images, columns=contact_columns)
        contact_stem = "graphics/battle_backgrounds/contact_sheet_full_backgrounds"
        _write_palette_image(
            root,
            entries,
            contact_stem,
            contact_sheet,
            kind_base="battle_background_contact_sheet",
            export_common_formats=True,
            palette_bgr555=battle_bg_palette,
            palette_addr=GBA_BATTLE_SETUP_BG_PALETTE_ADDR,
            palette_role="battle_setup_bg_palette_0x20",
            transparent_index=0,
            background_count=len(battle_background_contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_WIDTH),
            cell_height=int(_battle_display.GBA_BATTLE_BACKGROUND_PIXEL_HEIGHT),
            width=len(contact_sheet[0]),
            height=len(contact_sheet),
            layout_role="battle_background_full_contact_sheet",
        )
        battle_background_contact_sheets["full_backgrounds"] = {
            "background_count": len(battle_background_contact_images),
            "contact_columns": contact_columns,
            "pgm_path": f"{contact_stem}.pgm",
            "bmp_path": f"{contact_stem}.bmp",
            "png_path": f"{contact_stem}.png",
        }
    if export_common_formats and battle_visual_layer_contact_images:
        contact_columns = 4
        contact_rows = (len(battle_visual_layer_contact_images) + contact_columns - 1) // contact_columns
        contact_sheet = _image_contact_sheet(battle_visual_layer_contact_images, columns=contact_columns)
        contact_stem = "graphics/battle_backgrounds/contact_sheet_visual_layers"
        _write_palette_image(
            root,
            entries,
            contact_stem,
            contact_sheet,
            kind_base="battle_visual_layer_contact_sheet",
            export_common_formats=True,
            max_value=255,
            visual_layer_count=len(battle_visual_layer_contact_images),
            contact_columns=contact_columns,
            contact_rows=contact_rows,
            cell_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
            cell_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
            width=len(contact_sheet[0]),
            height=len(contact_sheet),
            layout_role="battle_visual_layer_grid_contact_sheet",
        )
        battle_background_contact_sheets["visual_layers"] = {
            "visual_layer_count": len(battle_visual_layer_contact_images),
            "contact_columns": contact_columns,
            "pgm_path": f"{contact_stem}.pgm",
            "bmp_path": f"{contact_stem}.bmp",
            "png_path": f"{contact_stem}.png",
        }
    if battle_background_contact_sheets:
        _write_json(
            root,
            entries,
            "graphics/battle_background_contact_sheets.json",
            battle_background_contact_sheets,
            kind="battle_background_contact_sheet_index",
            full_background_count=len(battle_background_contact_images),
            visual_layer_count=len(battle_visual_layer_contact_images),
        )

    terrain_layer_contact_sheets: dict[str, dict[str, Any]] = {}
    if export_common_formats:
        for (family, layer_name), images in sorted(battle_terrain_layer_contact_images.items()):
            contact_columns = 8
            contact_rows = (len(images) + contact_columns - 1) // contact_columns
            contact_sheet = _image_contact_sheet(images, columns=contact_columns)
            contact_stem = f"graphics/battle_terrain_layers/{family}/contact_sheet_{layer_name}"
            _write_palette_image(
                root,
                entries,
                contact_stem,
                contact_sheet,
                kind_base=f"battle_terrain_{layer_name}_layer_contact_sheet",
                export_common_formats=True,
                max_value=255,
                map_family=family,
                layer_name=layer_name,
                map_count=len(images),
                contact_columns=contact_columns,
                contact_rows=contact_rows,
                cell_width=int(_battle_rom.GBA_BATTLE_GRID_WIDTH) * int(_battle_rom.GBA_4BPP_TILE_WIDTH),
                cell_height=int(_battle_rom.GBA_BATTLE_GRID_HEIGHT) * int(_battle_rom.GBA_4BPP_TILE_HEIGHT),
                width=len(contact_sheet[0]),
                height=len(contact_sheet),
                layout_role="battle_terrain_layer_grid_contact_sheet",
            )
            terrain_layer_contact_sheets[f"{family}_{layer_name}"] = {
                "family": family,
                "layer": layer_name,
                "map_count": len(images),
                "contact_columns": contact_columns,
                "pgm_path": f"{contact_stem}.pgm",
                "bmp_path": f"{contact_stem}.bmp",
                "png_path": f"{contact_stem}.png",
            }
    if terrain_layer_contact_sheets:
        _write_json(
            root,
            entries,
            "graphics/battle_terrain_layers/contact_sheets.json",
            terrain_layer_contact_sheets,
            kind="battle_terrain_layer_contact_sheet_index",
            sheet_count=len(terrain_layer_contact_sheets),
        )
    _write_json(root, entries, "graphics/battle_backgrounds.json", background_index, kind="battle_background_index", map_count=len(background_index))


def extract_gba_assets(
    output_dir: str | Path | None = None,
    *,
    rom_path: str | Path | None = None,
    include_text: bool = True,
    include_font: bool = True,
    include_audio: bool = True,
    include_graphics: bool = True,
    export_common_formats: bool = False,
) -> dict[str, Any]:
    root = _assets.resolve_asset_dir(output_dir)
    rom = _rom_integrity.load_gba_rom_bytes(rom_path)
    if rom is None:
        raise FileNotFoundError("GBA ROM image not available")
    identity = _rom_integrity.identify_gba_rom(rom)
    if identity.title != _rom_integrity.GBA_EXPECTED_TITLE or identity.game_code != _rom_integrity.GBA_EXPECTED_GAME_CODE:
        raise ValueError(f"unexpected GBA ROM identity: title={identity.title!r} code={identity.game_code!r}")

    if root.exists():
        if not root.is_dir():
            raise NotADirectoryError(f"asset output path is not a directory: {root}")
        if root.name != _assets.GBA_ASSET_DIR_NAME and not (root / "manifest.json").is_file() and any(root.iterdir()):
            raise FileExistsError(f"refusing to overwrite non-asset directory without manifest: {root}")
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    if export_common_formats:
        _write_bytes(root, entries, "README.txt", _GBA_ASSET_PACK_README, kind="asset_pack_readme")
        _write_bytes(root, entries, "data/README.txt", _GBA_DATA_README, kind="data_readme")
    _extract_data_assets(root, entries, bytes(rom))
    if include_text:
        if export_common_formats:
            _write_bytes(root, entries, "text/README.txt", _GBA_TEXT_README, kind="text_readme")
        _extract_text_assets(root, entries, bytes(rom))
    if include_font:
        if export_common_formats:
            _write_bytes(root, entries, "font/README.txt", _GBA_FONT_README, kind="font_readme")
        _extract_font_assets(root, entries, bytes(rom), export_common_formats=bool(export_common_formats))
    if include_audio:
        _extract_audio_assets(root, entries, bytes(rom), export_common_formats=bool(export_common_formats))
    if include_graphics:
        if export_common_formats:
            _write_bytes(root, entries, "graphics/README.txt", _GBA_GRAPHICS_README, kind="graphics_readme")
        _extract_graphics_assets(root, entries, bytes(rom), export_common_formats=bool(export_common_formats))

    kinds: dict[str, int] = {}
    for entry in entries:
        kind = str(entry.get("kind", ""))
        kinds[kind] = kinds.get(kind, 0) + 1
    manifest = {
        "asset_format": str(_assets.GBA_ASSET_FORMAT_ID),
        "extractor": GBA_EXTRACTOR_NAME,
        "rom_identity": identity.as_dict(),
        "common_format_exports": bool(export_common_formats),
        "entry_count": len(entries),
        "kind_counts": kinds,
        "entries": entries,
    }
    manifest["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in manifest.items() if k != "manifest_sha256"})).hexdigest()
    (root / "manifest.json").write_bytes(_stable_json_bytes(manifest, pretty=True))
    return manifest


def describe_extracted_assets(manifest: Mapping[str, Any]) -> list[str]:
    identity = dict(manifest.get("rom_identity", {}) or {})
    entries = [dict(item) for item in manifest.get("entries", ()) if isinstance(item, Mapping)]
    data_count = sum(1 for entry in entries if str(entry.get("path", "")).startswith("data/"))
    text_count = sum(1 for entry in entries if str(entry.get("path", "")).startswith("text/"))
    font_count = sum(1 for entry in entries if str(entry.get("path", "")).startswith("font/"))
    audio_count = sum(1 for entry in entries if str(entry.get("path", "")).startswith("audio/"))
    graphics_count = sum(1 for entry in entries if str(entry.get("path", "")).startswith("graphics/"))
    common_count = sum(
        1 for entry in entries
        if str(entry.get("path", "")).lower().endswith((".bmp", ".png", ".mid", ".wav", ".txt", ".tsv"))
    )
    return [
        f"GBA asset extraction: entries={int(manifest.get('entry_count', 0))}",
        f"  rom={identity.get('title', '')}/{identity.get('game_code', '')} size=0x{int(identity.get('size', 0)):X}",
        f"  data={data_count} text={text_count} font={font_count} audio={audio_count} graphics={graphics_count}",
        f"  common_format_exports={bool(manifest.get('common_format_exports', False))} common_entries={common_count}",
        f"  manifest_sha256={manifest.get('manifest_sha256', '')}",
    ]


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract known GBA Sangokushi IV assets into a standalone directory.")
    parser.add_argument("--rom", dest="rom_path", default=None, help="Path to Sangokushi (Japan).gba. Uses the usual local search path when omitted.")
    parser.add_argument("--out", dest="output_dir", default=None, help=f"Output asset directory. Defaults to ./{_assets.GBA_ASSET_DIR_NAME}.")
    parser.add_argument("--no-text", action="store_true", help="Skip text/message window extraction.")
    parser.add_argument("--no-font", action="store_true", help="Skip font-glyph window extraction.")
    parser.add_argument("--no-audio", action="store_true", help="Skip audio song/table extraction.")
    parser.add_argument("--no-graphics", action="store_true", help="Skip graphics/terrain extraction.")
    parser.add_argument("--common-formats", action="store_true", help="Also export BMP/PNG images, decoded UTF-8 text tables, Standard MIDI files, and native GBA M4A/Sappy sequence copies.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    manifest = extract_gba_assets(
        args.output_dir,
        rom_path=args.rom_path,
        include_text=not bool(args.no_text),
        include_font=not bool(args.no_font),
        include_audio=not bool(args.no_audio),
        include_graphics=not bool(args.no_graphics),
        export_common_formats=bool(args.common_formats),
    )
    for line in describe_extracted_assets(manifest):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "GBA_EXTRACTOR_NAME", "GBA_AUDIO_SONG_TABLE_OFFSET", "GBA_AUDIO_SONG_COUNT",
    "GBA_AUDIO_SONG_TABLE_STRIDE", "extract_gba_assets", "describe_extracted_assets", "main",
]
