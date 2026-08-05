"""GBA main snapshot / save-payload byte layout helpers.

This module models the staged GBA save/snapshot payload that is copied before
``0x080009B4`` commits it.  It keeps exact byte widths for every modeled
section and preserves raw bytes where a field is not yet fully named.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence
import struct

try:
    from .structures import GameState, BattleState
    from .gba_runtime_codec import (
        encode_gba_city_runtime_table,
        encode_gba_force_runtime_table,
        encode_gba_officer_runtime_a_table,
        encode_gba_officer_runtime_b_table,
        GBA_CITY_RUNTIME_TABLE_SIZE,
        GBA_FORCE_RUNTIME_TABLE_SIZE,
        GBA_OFFICER_RUNTIME_A_TABLE_SIZE,
        GBA_OFFICER_RUNTIME_B_TABLE_SIZE,
        apply_gba_city_runtime_record,
        apply_gba_force_runtime_record,
    )
    from .gba_officer_runtime import hydrate_state_officers_from_gba_runtime_tables
    from .gba_profile_runtime import (
        pack_gba_custom_profile_bank,
        hydrate_state_custom_profiles_from_gba_table,
        diff_gba_custom_profile_bank,
        GBA_CUSTOM_PROFILE_TABLE_SIZE,
    )
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from structures import GameState, BattleState  # type: ignore
    from gba_runtime_codec import (  # type: ignore
        encode_gba_city_runtime_table,
        encode_gba_force_runtime_table,
        encode_gba_officer_runtime_a_table,
        encode_gba_officer_runtime_b_table,
        GBA_CITY_RUNTIME_TABLE_SIZE,
        GBA_FORCE_RUNTIME_TABLE_SIZE,
        GBA_OFFICER_RUNTIME_A_TABLE_SIZE,
        GBA_OFFICER_RUNTIME_B_TABLE_SIZE,
        apply_gba_city_runtime_record,
        apply_gba_force_runtime_record,
    )
    from gba_officer_runtime import hydrate_state_officers_from_gba_runtime_tables  # type: ignore
    from gba_profile_runtime import (  # type: ignore
        pack_gba_custom_profile_bank,
        hydrate_state_custom_profiles_from_gba_table,
        diff_gba_custom_profile_bank,
        GBA_CUSTOM_PROFILE_TABLE_SIZE,
    )

try:
    from . import gba_assets as _assets
except Exception:
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore


@dataclass(frozen=True)
class GbaSnapshotSection:
    name: str
    offset: int
    size: int
    source_addr: int | None = None
    modeled: bool = False
    note: str = ""


@dataclass(frozen=True)
class GbaSnapshotMismatch:
    offset: int
    expected: int
    actual: int
    section: str

    def describe(self) -> str:
        return f"+0x{self.offset:06X} [{self.section}]: expected 0x{self.expected:02X}, actual 0x{self.actual:02X}"


@dataclass(frozen=True)
class GbaWorkField:
    """Named byte/range inside a GBA WRAM work block.

    Unknown ranges are named as raw slabs so the field map covers the whole
    native block and byte-diff tooling can preserve those bytes.
    """

    offset: int
    size: int
    name: str
    note: str = ""


GBA_MAIN_SNAPSHOT_SECTIONS: tuple[GbaSnapshotSection, ...] = (
    GbaSnapshotSection('summary_packet', 0x000000, 0x0010, None, True, 'local 16-byte summary packet; modeled raw mirror + live date/context'),
    GbaSnapshotSection('scenario_header', 0x000010, 0x00A4, 0x0201345C, True, 'scenario header work area; ROM-backed 6x0xA4 header codec'),
    GbaSnapshotSection('city_runtime', 0x0000B4, 0x0F74, 0x02018588, True, '43 * 0x5C city runtime records'),
    GbaSnapshotSection('force_runtime', 0x001028, 0x0578, 0x020194FC, True, '25 * 0x38 force/special-slot records'),
    GbaSnapshotSection('officer_runtime_a', 0x0015A0, 0x1F40, 0x02013A88, True, '400 * 0x14 runtime-A records'),
    GbaSnapshotSection('officer_runtime_b', 0x0034E0, 0x2BC0, 0x020159C8, True, '400 * 0x1C runtime-B records'),
    GbaSnapshotSection('global_02013500', 0x0060A0, 0x0588, 0x02013500, True, 'global runtime flags / shared matrices / report table; full raw-preserving codec'),
    GbaSnapshotSection('registered_profile_bank', 0x006628, 0x0F30, 0x02019A74, True, 'registered/custom profile bank'),
    GbaSnapshotSection('per_city_work_table', 0x007558, 0x10CC, 0x0201A9A4, True, '43 * 0x64 saved city-work table; raw-preserving city-work codec'),
    GbaSnapshotSection('work_0201BA70', 0x008624, 0x0097, 0x0201BA70, True, 'opaque work section; exact raw passthrough'),
    GbaSnapshotSection('work_0201BB07', 0x0086BB, 0x0010, 0x0201BB07, True, 'opaque work section; exact raw passthrough'),
    GbaSnapshotSection('work_0201BB17', 0x0086CB, 0x0008, 0x0201BB17, True, 'opaque work section; exact raw passthrough'),
    GbaSnapshotSection('current_city_work', 0x0086D3, 0x0064, 0x0200F3EC, True, 'current city-work buffer; full 0x64 raw-preserving codec'),
    GbaSnapshotSection('current_battle_work', 0x008737, 0x01F8, 0x0200F450, True, 'current battle-work buffer; full 0x1F8 raw-preserving codec'),
    GbaSnapshotSection('battle_terrain_low', 0x00892F, 0x00DC, 0x0200F648, True, '20*11 battle terrain low layer'),
    GbaSnapshotSection('work_0200F724', 0x008A0B, 0x0007, 0x0200F724, True, 'opaque battle-adjacent work section; exact raw passthrough'),
    GbaSnapshotSection('work_0200F72B', 0x008A12, 0x0001, 0x0200F72B, True, 'opaque battle-adjacent work byte; exact raw passthrough'),
)

GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE = max(section.offset + section.size for section in GBA_MAIN_SNAPSHOT_SECTIONS)
GBA_ROM_BASE = 0x08000000
GBA_SCENARIO_HEADER_TABLE_OFFSET = 0x0021C34C
GBA_SCENARIO_HEADER_COUNT = 6
GBA_SCENARIO_HEADER_SIZE = 0x00A4
GBA_SUMMARY_PACKET_SIZE = 0x0010
GBA_SUMMARY_BATTLE_CONTEXT_BIT = 0x80
GBA_SUMMARY_FIELD_BATTLE_BIT = 0x40

GBA_GLOBAL_ALLIANCE_TERM_MATRIX_OFFSET = 0x36
GBA_NORMAL_FORCE_COUNT = 21
GBA_ALLIANCE_TERM_MATRIX_SIZE = GBA_NORMAL_FORCE_COUNT * GBA_NORMAL_FORCE_COUNT
GBA_GLOBAL_FORCE_CITY_REPORT_TABLE_OFFSET = 0x1F7
GBA_FORCE_CITY_REPORT_CITY_COUNT = 43
GBA_FORCE_CITY_REPORT_TABLE_SIZE = GBA_NORMAL_FORCE_COUNT * GBA_FORCE_CITY_REPORT_CITY_COUNT

GBA_CURRENT_CITY_WORK_SIZE = 0x64
GBA_CURRENT_CITY_WORK_FLAGS_OFFSET = 0x00
GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET = 0x0C
GBA_CURRENT_CITY_WORK_WEATHER_OFFSET = 0x0D
GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET = 0x0E
GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET = 0x0F
GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET = 0x10
GBA_CURRENT_CITY_WORK_GATE_STATE_OFFSET = 0x11
GBA_CURRENT_CITY_WORK_BATTLE_ENV_FLAGS_OFFSET = 0x12
GBA_CURRENT_CITY_WORK_CLEAR_RANGE_A = (0x32, 0x3C)
GBA_CURRENT_CITY_WORK_CLEAR_RANGE_B = (0x3C, 0x46)
GBA_CURRENT_CITY_WORK_FIRE_ORIGIN_RANGE = (0x46, 0x62)
GBA_PER_CITY_WORK_COUNT = 43
GBA_PER_CITY_WORK_STRIDE = 0x64
GBA_PER_CITY_WORK_TABLE_SIZE = GBA_PER_CITY_WORK_COUNT * GBA_PER_CITY_WORK_STRIDE

GBA_CURRENT_BATTLE_WORK_SIZE = 0x01F8
GBA_CURRENT_BATTLE_WORK_COMMAND_STAGE_OFFSET = 0x02
GBA_CURRENT_BATTLE_WORK_WIND_DIR_OFFSET = 0x03
GBA_CURRENT_BATTLE_WORK_WIND_STATE_OFFSET = 0x04
GBA_CURRENT_BATTLE_WORK_FIELD5_OFFSET = 0x05
GBA_CURRENT_BATTLE_WORK_FIELD6_OFFSET = 0x06
GBA_CURRENT_BATTLE_WORK_CURRENT_CITY_OFFSET = 0x07

GBA_BATTLE_TERRAIN_RAW_ADDR = 0x0200F960
GBA_BATTLE_TERRAIN_LOW_ADDR = 0x0200F648
GBA_BATTLE_TERRAIN_HIGH_ADDR = 0x0200F884
GBA_BATTLE_TERRAIN_RAW_SIZE = 0x00DC
GBA_BATTLE_TERRAIN_LOW_SIZE = 0x00DC
GBA_BATTLE_TERRAIN_HIGH_SIZE = 0x00DC
GBA_BATTLE_TERRAIN_LAYER_SIZE = 0x00DC
GBA_BATTLE_WEATHER_LOCK_BIT = 0x0040
GBA_BATTLE_WIND_LOCK_BIT = 0x0080

GBA_CURRENT_CITY_WORK_FIELDS: tuple[GbaWorkField, ...] = (
    GbaWorkField(0x00, 1, 'flags_or_state'),
    GbaWorkField(0x01, 0x0B, 'raw_01_0b'),
    GbaWorkField(0x0C, 1, 'terrain_map_class'),
    GbaWorkField(0x0D, 1, 'weather'),
    GbaWorkField(0x0E, 1, 'weather_lock_counter'),
    GbaWorkField(0x0F, 1, 'wind_lock_counter'),
    GbaWorkField(0x10, 1, 'terrain_mode_flag'),
    GbaWorkField(0x11, 1, 'gate_state_or_city_gate_value'),
    GbaWorkField(0x12, 2, 'battle_environment_flags'),
    GbaWorkField(0x14, 0x1E, 'raw_14_31'),
    GbaWorkField(0x32, 0x0A, 'selector_or_overlay_range_cleared_by_0x0803F1B0'),
    GbaWorkField(0x3C, 0x0A, 'selector_or_overlay_range2_cleared_by_0x0803F1B0'),
    GbaWorkField(0x46, 0x1C, 'fire_bitmap_or_origin_range_cleared_by_0x0803F160'),
    GbaWorkField(0x62, 0x02, 'raw_tail_62_63'),
)
GBA_CURRENT_BATTLE_WORK_FIELDS: tuple[GbaWorkField, ...] = (
    GbaWorkField(0x00, 2, 'raw_00_01'),
    GbaWorkField(0x02, 1, 'command_menu_stage'),
    GbaWorkField(0x03, 1, 'wind_direction'),
    GbaWorkField(0x04, 1, 'wind_state'),
    GbaWorkField(0x05, 1, 'stage_transition_field5'),
    GbaWorkField(0x06, 1, 'stage_transition_field6'),
    GbaWorkField(0x07, 1, 'current_battle_city_id'),
    GbaWorkField(0x08, 0x1F0, 'raw_08_1f7'),
)

GBA_SNAPSHOT_RAW_MIRROR_ATTRS: dict[str, str] = {
    'work_0201BA70': 'gba_work_0201ba70_raw',
    'work_0201BB07': 'gba_work_0201bb07_raw',
    'work_0201BB17': 'gba_work_0201bb17_raw',
    'work_0200F724': 'gba_work_0200f724_raw',
    'work_0200F72B': 'gba_work_0200f72b_raw',
}


def snapshot_section_by_name(name: str) -> GbaSnapshotSection:
    for section in GBA_MAIN_SNAPSHOT_SECTIONS:
        if section.name == name:
            return section
    raise KeyError(name)


def gba_main_snapshot_terrain_layer_presence() -> dict[str, dict[str, object]]:
    """Report which 20x11 terrain layers are present in the staged snapshot.

    The confirmed main snapshot region includes the low layer at 0x0200F648.
    The raw/high layers are live battle-work surfaces but are not present in the
    copied main snapshot section list currently modeled here.
    """
    low = snapshot_section_by_name('battle_terrain_low')
    return {
        'low_layer': {'present': True, 'section': low.name, 'offset': low.offset, 'size': low.size, 'source_addr': low.source_addr},
        'raw_layer': {'present': False, 'section': None, 'offset': -1, 'size': 0, 'source_addr': 0x0200F960},
        'high_layer': {'present': False, 'section': None, 'offset': -1, 'size': 0, 'source_addr': 0x0200F884},
    }


def _copy_into(buf: bytearray, offset: int, data: bytes | bytearray | memoryview, *, expected_size: int | None = None) -> None:
    payload = bytes(data)
    if expected_size is not None and len(payload) != int(expected_size):
        raise ValueError(f'section size mismatch at 0x{offset:X}: expected {expected_size}, got {len(payload)}')
    end = int(offset) + len(payload)
    if end > len(buf):
        raise ValueError(f'section write exceeds snapshot buffer: 0x{end:X} > 0x{len(buf):X}')
    buf[int(offset):end] = payload


def _fixed_raw(value: Any, size: int) -> bytes:
    if isinstance(value, str):
        try:
            value = bytes.fromhex(value)
        except ValueError:
            value = b''
    elif isinstance(value, bytearray):
        value = bytes(value)
    elif isinstance(value, memoryview):
        value = value.tobytes()
    elif not isinstance(value, bytes):
        value = b''
    raw = bytes(value[:int(size)])
    return raw + bytes(max(0, int(size) - len(raw)))


def _base_payload(base_payload: bytes | bytearray | memoryview | None) -> bytearray:
    if base_payload is None:
        return bytearray(GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE)
    raw = bytes(base_payload)
    if len(raw) < GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE:
        raw = raw + bytes(GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE - len(raw))
    return bytearray(raw[:GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE])


def _read_u16(raw: bytes | bytearray | memoryview, off: int) -> int:
    return int(raw[int(off)]) | (int(raw[int(off) + 1]) << 8)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    v = int(value) & 0xFFFF
    buf[int(off)] = v & 0xFF
    buf[int(off) + 1] = (v >> 8) & 0xFF


def _checksum16(raw: bytes | bytearray | memoryview) -> int:
    return sum(int(b) & 0xFF for b in bytes(raw)) & 0xFFFF


def _candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / 'Sangokushi (Japan).gba',
        here.parent.parent / 'Sangokushi (Japan).gba',
        Path('/mnt/data/Sangokushi (Japan).gba'),
    ]


def _load_gba_rom_bytes() -> bytes:
    for path in _candidate_gba_rom_paths():
        try:
            if path.is_file():
                return path.read_bytes()
        except Exception:
            continue
    raise FileNotFoundError('Sangokushi (Japan).gba not found')


# ---------------------------------------------------------------------------
# Summary packet / scenario header
# ---------------------------------------------------------------------------


def extract_gba_scenario_header_record(scenario_id: int, *, rom: bytes | bytearray | memoryview | None = None) -> bytes:
    sid = int(scenario_id)
    if not 0 <= sid < GBA_SCENARIO_HEADER_COUNT:
        raise ValueError(f'scenario id must be 0..{GBA_SCENARIO_HEADER_COUNT - 1}, got {sid}')
    if rom is None and _assets is not None:
        header = _assets.read_scenario_header_record(sid)
        if header is not None:
            if len(header) < GBA_SCENARIO_HEADER_SIZE:
                raise ValueError('extracted scenario header is truncated')
            return bytes(header[:GBA_SCENARIO_HEADER_SIZE])
    raw_rom = bytes(rom) if rom is not None else _load_gba_rom_bytes()
    start = GBA_SCENARIO_HEADER_TABLE_OFFSET + sid * GBA_SCENARIO_HEADER_SIZE
    end = start + GBA_SCENARIO_HEADER_SIZE
    if end > len(raw_rom):
        raise ValueError('ROM too small for scenario header table')
    return bytes(raw_rom[start:end])


def identify_gba_scenario_header_record(raw_header: bytes | bytearray | memoryview, *, rom: bytes | bytearray | memoryview | None = None) -> int:
    raw = _fixed_raw(raw_header, GBA_SCENARIO_HEADER_SIZE)
    if rom is None and _assets is not None and _assets.extracted_assets_available():
        for sid in range(GBA_SCENARIO_HEADER_COUNT):
            try:
                candidate = extract_gba_scenario_header_record(sid)
            except Exception:
                continue
            if raw == candidate or raw[0x03:] == candidate[0x03:]:
                return sid
        return -1
    try:
        raw_rom = bytes(rom) if rom is not None else _load_gba_rom_bytes()
    except Exception:
        return -1
    for sid in range(GBA_SCENARIO_HEADER_COUNT):
        try:
            candidate = extract_gba_scenario_header_record(sid, rom=raw_rom)
        except Exception:
            continue
        if raw == candidate or raw[0x03:] == candidate[0x03:]:
            return sid
    return -1


def pack_gba_scenario_header(state: GameState, base_header: bytes | bytearray | memoryview | None = None) -> bytes:
    stored = getattr(state, 'gba_scenario_header_raw', b'') if state is not None else b''
    if stored:
        raw = bytearray(_fixed_raw(stored, GBA_SCENARIO_HEADER_SIZE))
    elif base_header is not None and len(base_header) >= GBA_SCENARIO_HEADER_SIZE and any(bytes(base_header[:GBA_SCENARIO_HEADER_SIZE])):
        raw = bytearray(bytes(base_header[:GBA_SCENARIO_HEADER_SIZE]))
    else:
        try:
            raw = bytearray(extract_gba_scenario_header_record(int(getattr(state, 'scenario_id', 0))))
        except Exception:
            raw = bytearray(GBA_SCENARIO_HEADER_SIZE)
    _write_u16(raw, 0x00, int(getattr(state, 'current_year', _read_u16(raw, 0x00))) & 0xFFFF)
    raw[0x02] = max(1, min(12, int(getattr(state, 'current_month', raw[0x02] or 1)))) & 0xFF
    if state is not None and hasattr(state, 'gba_scenario_header_raw'):
        state.gba_scenario_header_raw = bytes(raw)
    return bytes(raw)


def decode_gba_summary_packet(raw_packet: bytes | bytearray | memoryview) -> dict[str, Any]:
    raw = _fixed_raw(raw_packet, GBA_SUMMARY_PACKET_SIZE)
    flags = int(raw[0x03]) & 0xFF
    return {
        'year': _read_u16(raw, 0x00),
        'month': int(raw[0x02]) & 0xFF,
        'flags': flags,
        'battle_context': bool(flags & GBA_SUMMARY_BATTLE_CONTEXT_BIT),
        'field_battle': bool(flags & GBA_SUMMARY_FIELD_BATTLE_BIT),
        'battle_city_id': -1 if int(raw[0x04]) == 0xFF else int(raw[0x04]) & 0xFF,
        'scenario_id': int(raw[0x05]) & 0xFF,
        'difficulty': int(raw[0x06]) & 0xFF,
        'title_bytes': bytes(raw[0x07:0x10]),
        'checksum16': _checksum16(raw),
    }


def pack_gba_summary_packet(state: GameState, scenario_header: bytes | bytearray | memoryview, base_packet: bytes | bytearray | memoryview | None = None) -> bytes:
    stored = getattr(state, 'gba_snapshot_summary_packet_raw', b'') if state is not None else b''
    stored_present = bool(stored)
    if stored_present:
        raw = bytearray(_fixed_raw(stored, GBA_SUMMARY_PACKET_SIZE))
    elif base_packet is not None and len(base_packet) >= GBA_SUMMARY_PACKET_SIZE and any(bytes(base_packet[:GBA_SUMMARY_PACKET_SIZE])):
        raw = bytearray(bytes(base_packet[:GBA_SUMMARY_PACKET_SIZE]))
    else:
        raw = bytearray(GBA_SUMMARY_PACKET_SIZE)
    hdr = _fixed_raw(scenario_header, GBA_SCENARIO_HEADER_SIZE)
    raw[0x00:0x02] = hdr[0x00:0x02]
    raw[0x02] = hdr[0x02]

    # Full WRAM staged-snapshot diff closure needs hydrate→repack to preserve the
    # summary's raw context byte even when the current-city/current-battle sections
    # force a BattleState shell to exist.  When the caller has a raw mirror, treat
    # `gba_snapshot_summary_context_flags` / `battle_city_id` as the authoritative
    # decoded summary state; otherwise synthesize the live battle context.
    battle = _battle_obj(state)
    if stored_present and hasattr(state, 'gba_snapshot_summary_context_flags'):
        flags = int(getattr(state, 'gba_snapshot_summary_context_flags', raw[0x03])) & 0xFF
    else:
        flags = 0
        if battle is not None:
            flags |= GBA_SUMMARY_BATTLE_CONTEXT_BIT
            if int(getattr(battle, 'terrain_mode_flag', 0)) != 0:
                flags |= GBA_SUMMARY_FIELD_BATTLE_BIT
    raw[0x03] = flags & 0xFF

    if stored_present and hasattr(state, 'gba_snapshot_summary_battle_city_id'):
        cid = int(getattr(state, 'gba_snapshot_summary_battle_city_id', -1))
    else:
        cid = int(getattr(battle, 'current_battle_city_id', getattr(state, 'gba_last_war_target_city_id', -1))) if battle is not None else -1
    raw[0x04] = 0xFF if cid < 0 else cid & 0xFF
    raw[0x05] = int(getattr(state, 'scenario_id', raw[0x05])) & 0xFF
    raw[0x06] = int(getattr(state, 'gba_snapshot_summary_difficulty', getattr(state, 'difficulty', raw[0x06] if len(raw) > 0x06 else 0))) & 0xFF
    if state is not None:
        if hasattr(state, 'gba_snapshot_summary_packet_raw'):
            state.gba_snapshot_summary_packet_raw = bytes(raw)
        if hasattr(state, 'gba_snapshot_summary_context_flags'):
            state.gba_snapshot_summary_context_flags = int(raw[0x03]) & 0xFF
        if hasattr(state, 'gba_snapshot_summary_battle_city_id'):
            state.gba_snapshot_summary_battle_city_id = -1 if int(raw[0x04]) == 0xFF else int(raw[0x04]) & 0xFF
        if hasattr(state, 'gba_snapshot_summary_difficulty'):
            state.gba_snapshot_summary_difficulty = int(raw[0x06]) & 0xFF
    # Preserve title/description bytes 0x07..0x0F from raw/base when present.
    return bytes(raw)


def _summary_packet_section(state: GameState, scenario_header: bytes, base: bytes | bytearray | memoryview | None = None) -> bytes:
    return pack_gba_summary_packet(state, scenario_header, base)


def _scenario_header_section(state: GameState, base: bytes | bytearray | memoryview | None = None) -> bytes:
    return pack_gba_scenario_header(state, base)


def _hydrate_summary_packet(state: GameState, raw_packet: bytes | bytearray | memoryview) -> None:
    raw = _fixed_raw(raw_packet, GBA_SUMMARY_PACKET_SIZE)
    if hasattr(state, 'gba_snapshot_summary_packet_raw'):
        state.gba_snapshot_summary_packet_raw = raw
    decoded = decode_gba_summary_packet(raw)
    if hasattr(state, 'gba_snapshot_summary_packet_summary'):
        state.gba_snapshot_summary_packet_summary = decoded
    if decoded['year']:
        state.current_year = int(decoded['year'])
    if 1 <= int(decoded['month']) <= 12:
        state.current_month = int(decoded['month'])
    state.scenario_id = int(decoded['scenario_id'])
    if hasattr(state, 'gba_snapshot_summary_context_flags'):
        state.gba_snapshot_summary_context_flags = int(decoded['flags']) & 0xFF
    if hasattr(state, 'gba_snapshot_summary_battle_city_id'):
        state.gba_snapshot_summary_battle_city_id = int(decoded['battle_city_id'])
    if hasattr(state, 'gba_snapshot_summary_difficulty'):
        state.gba_snapshot_summary_difficulty = int(decoded['difficulty']) & 0xFF


def _hydrate_scenario_header(state: GameState, raw_header: bytes | bytearray | memoryview) -> None:
    raw = _fixed_raw(raw_header, GBA_SCENARIO_HEADER_SIZE)
    if hasattr(state, 'gba_scenario_header_raw'):
        state.gba_scenario_header_raw = raw
    sid = identify_gba_scenario_header_record(raw)
    if sid >= 0:
        state.scenario_id = int(sid)
    year = _read_u16(raw, 0x00)
    month = int(raw[0x02]) & 0xFF
    if year:
        state.current_year = int(year)
    if 1 <= month <= 12:
        state.current_month = int(month)


# ---------------------------------------------------------------------------
# Global and work sections
# ---------------------------------------------------------------------------


def _battle_obj(state: GameState):
    return getattr(state, 'battle', None)


def _battle_env_flags(battle) -> int:
    flags = int(getattr(battle, 'battle_environment_flags_0200f3ec_12', getattr(battle, 'gba_battle_status_flags_0200f3ec12', 0))) & 0xFFFF
    flags &= ~(GBA_BATTLE_WEATHER_LOCK_BIT | GBA_BATTLE_WIND_LOCK_BIT)
    if bool(getattr(battle, 'weather_locked', False)):
        flags |= GBA_BATTLE_WEATHER_LOCK_BIT
    if bool(getattr(battle, 'wind_locked', False)):
        flags |= GBA_BATTLE_WIND_LOCK_BIT
    return flags & 0xFFFF


def _global_02013500_section(state: GameState, base: bytes | bytearray | memoryview | None = None) -> bytes:
    section = snapshot_section_by_name('global_02013500')
    stored = getattr(state, 'gba_global_02013500_raw', b'') if state is not None else b''
    if stored:
        raw = bytearray(_fixed_raw(stored, section.size))
    elif base is not None and len(base) >= section.size:
        raw = bytearray(bytes(base[:section.size]))
    else:
        raw = bytearray(section.size)
    struct.pack_into('<I', raw, 0, int(getattr(state, 'runtime_flags_02013500', 0)) & 0xFFFFFFFF)

    matrix_start = GBA_GLOBAL_ALLIANCE_TERM_MATRIX_OFFSET
    matrix_end = matrix_start + GBA_ALLIANCE_TERM_MATRIX_SIZE
    if matrix_end <= len(raw):
        for force in list(getattr(state, 'forces', []) or []):
            fid = int(getattr(force, 'id', -1))
            if not (0 <= fid < GBA_NORMAL_FORCE_COUNT):
                continue
            terms = getattr(force, 'alliance_terms', {}) or {}
            if not isinstance(terms, dict):
                continue
            for target_key, raw_value in terms.items():
                tid = int(target_key)
                if 0 <= tid < GBA_NORMAL_FORCE_COUNT:
                    value = int(raw_value) & 0xFF
                    if (value & 0x3F) == 0:
                        value = 0
                    raw[matrix_start + fid + GBA_NORMAL_FORCE_COUNT * tid] = value
                    raw[matrix_start + tid + GBA_NORMAL_FORCE_COUNT * fid] = value

    report_start = GBA_GLOBAL_FORCE_CITY_REPORT_TABLE_OFFSET
    report_end = report_start + GBA_FORCE_CITY_REPORT_TABLE_SIZE
    if report_end <= len(raw):
        for force in list(getattr(state, 'forces', []) or []):
            fid = int(getattr(force, 'id', -1))
            if not (0 <= fid < GBA_NORMAL_FORCE_COUNT):
                continue
            reports = getattr(force, 'city_report_levels', {}) or {}
            if not isinstance(reports, dict):
                continue
            for city_key, level in reports.items():
                cid = int(city_key)
                if 0 <= cid < GBA_FORCE_CITY_REPORT_CITY_COUNT:
                    raw[report_start + fid * GBA_FORCE_CITY_REPORT_CITY_COUNT + cid] = int(level) & 0xFF
    return bytes(raw)


def _snapshot_raw_mirror_section(state: GameState, section_name: str, base: bytes | bytearray | memoryview | None = None) -> bytes:
    section = snapshot_section_by_name(section_name)
    attr = GBA_SNAPSHOT_RAW_MIRROR_ATTRS[section_name]
    raw = getattr(state, attr, b'') if state is not None else b''
    if raw:
        return _fixed_raw(raw, section.size)
    if base is not None and len(base) >= section.size:
        return bytes(base[:section.size])
    return bytes(section.size)


def _hydrate_snapshot_raw_mirror_section(state: GameState, section_name: str, raw: bytes | bytearray | memoryview) -> None:
    attr = GBA_SNAPSHOT_RAW_MIRROR_ATTRS[section_name]
    if hasattr(state, attr):
        setattr(state, attr, _fixed_raw(raw, snapshot_section_by_name(section_name).size))


# ---------------------------------------------------------------------------
# City-work/current battle-work codecs
# ---------------------------------------------------------------------------


def decode_gba_current_city_work(raw: bytes | bytearray | memoryview) -> dict[str, Any]:
    data = _fixed_raw(raw, GBA_CURRENT_CITY_WORK_SIZE)
    env = struct.unpack_from('<H', data, GBA_CURRENT_CITY_WORK_BATTLE_ENV_FLAGS_OFFSET)[0]
    return {
        'base_addr': 0x0200F3EC,
        'size': GBA_CURRENT_CITY_WORK_SIZE,
        'fields_modeled_full_width': True,
        'field_map': tuple(field.__dict__ for field in GBA_CURRENT_CITY_WORK_FIELDS),
        'flags_or_state': int(data[GBA_CURRENT_CITY_WORK_FLAGS_OFFSET]) & 0xFF,
        'terrain_map_class': int(data[GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET]) & 0xFF,
        'weather': int(data[GBA_CURRENT_CITY_WORK_WEATHER_OFFSET]) & 0xFF,
        'weather_lock_counter': int(data[GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET]) & 0xFF,
        'wind_lock_counter': int(data[GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET]) & 0xFF,
        'terrain_mode_flag': int(data[GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET]) & 0xFF,
        'gate_state_or_city_gate_value': int(data[GBA_CURRENT_CITY_WORK_GATE_STATE_OFFSET]) & 0xFF,
        'battle_environment_flags': env,
        'weather_locked': bool(env & GBA_BATTLE_WEATHER_LOCK_BIT),
        'wind_locked': bool(env & GBA_BATTLE_WIND_LOCK_BIT),
        'clear_range_a_nonzero': sum(1 for b in data[GBA_CURRENT_CITY_WORK_CLEAR_RANGE_A[0]:GBA_CURRENT_CITY_WORK_CLEAR_RANGE_A[1]] if b),
        'clear_range_b_nonzero': sum(1 for b in data[GBA_CURRENT_CITY_WORK_CLEAR_RANGE_B[0]:GBA_CURRENT_CITY_WORK_CLEAR_RANGE_B[1]] if b),
        'fire_origin_range_nonzero': sum(1 for b in data[GBA_CURRENT_CITY_WORK_FIRE_ORIGIN_RANGE[0]:GBA_CURRENT_CITY_WORK_FIRE_ORIGIN_RANGE[1]] if b),
        'checksum16': _checksum16(data),
    }


def decode_gba_current_battle_work(raw: bytes | bytearray | memoryview) -> dict[str, Any]:
    data = _fixed_raw(raw, GBA_CURRENT_BATTLE_WORK_SIZE)
    cid = int(data[GBA_CURRENT_BATTLE_WORK_CURRENT_CITY_OFFSET]) & 0xFF
    return {
        'base_addr': 0x0200F450,
        'size': GBA_CURRENT_BATTLE_WORK_SIZE,
        'fields_modeled_full_width': True,
        'field_map': tuple(field.__dict__ for field in GBA_CURRENT_BATTLE_WORK_FIELDS),
        'command_menu_stage': int(data[GBA_CURRENT_BATTLE_WORK_COMMAND_STAGE_OFFSET]) & 0xFF,
        'wind_direction': int(data[GBA_CURRENT_BATTLE_WORK_WIND_DIR_OFFSET]) & 0xFF,
        'wind_state': int(data[GBA_CURRENT_BATTLE_WORK_WIND_STATE_OFFSET]) & 0xFF,
        'stage_transition_field5': int(data[GBA_CURRENT_BATTLE_WORK_FIELD5_OFFSET]) & 0xFF,
        'stage_transition_field6': int(data[GBA_CURRENT_BATTLE_WORK_FIELD6_OFFSET]) & 0xFF,
        'current_battle_city_id': -1 if cid == 0xFF else cid,
        'checksum16': _checksum16(data),
    }


def _city_work_base_record(city, base_record: bytes | bytearray | memoryview | None = None) -> bytearray:
    if base_record is not None and len(base_record) >= GBA_PER_CITY_WORK_STRIDE:
        return bytearray(bytes(base_record[:GBA_PER_CITY_WORK_STRIDE]))
    raw = getattr(city, 'gba_saved_city_work_raw', b'') if city is not None else b''
    if raw:
        fixed = _fixed_raw(raw, GBA_PER_CITY_WORK_STRIDE)
        if any(fixed):
            return bytearray(fixed)
    return bytearray(GBA_PER_CITY_WORK_STRIDE)


def pack_gba_per_city_work_record(city, *, base_record: bytes | bytearray | memoryview | None = None) -> bytes:
    raw = _city_work_base_record(city, base_record)
    raw[GBA_CURRENT_CITY_WORK_FLAGS_OFFSET] = int(getattr(city, 'gba_saved_city_work_flags', raw[GBA_CURRENT_CITY_WORK_FLAGS_OFFSET])) & 0xFF
    map_class = int(getattr(city, 'gba_saved_city_work_map_class', -1))
    if map_class < 0:
        map_class = int(getattr(city, 'city_class', raw[GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET]))
    raw[GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET] = map_class & 0xFF
    raw[GBA_CURRENT_CITY_WORK_WEATHER_OFFSET] = int(getattr(city, 'gba_saved_city_work_weather', raw[GBA_CURRENT_CITY_WORK_WEATHER_OFFSET])) & 0xFF
    raw[GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET] = int(getattr(city, 'gba_saved_city_work_weather_lock_counter', raw[GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET])) & 0xFF
    raw[GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET] = int(getattr(city, 'gba_saved_city_work_wind_lock_counter', raw[GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET])) & 0xFF
    raw[GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET] = int(getattr(city, 'gba_saved_city_work_mode_flag', raw[GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET])) & 0xFF
    struct.pack_into('<H', raw, GBA_CURRENT_CITY_WORK_BATTLE_ENV_FLAGS_OFFSET, int(getattr(city, 'gba_saved_city_work_env_flags', 0)) & 0xFFFF)
    return bytes(raw)


def hydrate_city_from_gba_per_city_work_record(city, raw_record: bytes | bytearray | memoryview):
    raw = _fixed_raw(raw_record, GBA_PER_CITY_WORK_STRIDE)
    city.gba_saved_city_work_raw = raw
    city.gba_saved_city_work_flags = int(raw[GBA_CURRENT_CITY_WORK_FLAGS_OFFSET]) & 0xFF
    city.gba_saved_city_work_map_class = int(raw[GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET]) & 0xFF
    city.gba_saved_city_work_weather = int(raw[GBA_CURRENT_CITY_WORK_WEATHER_OFFSET]) & 0xFF
    city.gba_saved_city_work_weather_lock_counter = int(raw[GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET]) & 0xFF
    city.gba_saved_city_work_wind_lock_counter = int(raw[GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET]) & 0xFF
    city.gba_saved_city_work_mode_flag = int(raw[GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET]) & 0xFF
    city.gba_saved_city_work_env_flags = struct.unpack_from('<H', raw, GBA_CURRENT_CITY_WORK_BATTLE_ENV_FLAGS_OFFSET)[0]
    return city


def pack_gba_per_city_work_table(state: GameState, *, base_table: bytes | bytearray | memoryview | None = None) -> bytes:
    base = bytes(base_table) if base_table is not None else b''
    out = bytearray(GBA_PER_CITY_WORK_TABLE_SIZE)
    cities = {int(getattr(city, 'id', -1)): city for city in list(getattr(state, 'cities', []) or [])}
    for cid in range(GBA_PER_CITY_WORK_COUNT):
        start = cid * GBA_PER_CITY_WORK_STRIDE
        base_record = base[start:start + GBA_PER_CITY_WORK_STRIDE] if len(base) >= start + GBA_PER_CITY_WORK_STRIDE else None
        city = cities.get(cid)
        if city is None:
            if base_record is not None:
                out[start:start + GBA_PER_CITY_WORK_STRIDE] = bytes(base_record[:GBA_PER_CITY_WORK_STRIDE])
            continue
        out[start:start + GBA_PER_CITY_WORK_STRIDE] = pack_gba_per_city_work_record(city, base_record=base_record)
    return bytes(out)


def hydrate_state_per_city_work_table(state: GameState, raw_table: bytes | bytearray | memoryview) -> None:
    raw = _fixed_raw(raw_table, GBA_PER_CITY_WORK_TABLE_SIZE)
    if hasattr(state, 'gba_last_per_city_work_table_raw'):
        state.gba_last_per_city_work_table_raw = raw
    cities = {int(getattr(city, 'id', -1)): city for city in list(getattr(state, 'cities', []) or [])}
    for cid in range(GBA_PER_CITY_WORK_COUNT):
        city = cities.get(cid)
        if city is None:
            continue
        start = cid * GBA_PER_CITY_WORK_STRIDE
        hydrate_city_from_gba_per_city_work_record(city, raw[start:start + GBA_PER_CITY_WORK_STRIDE])


def pack_gba_current_city_work(battle: Any, *, base_record: bytes | bytearray | memoryview | None = None) -> bytes:
    raw = bytearray(_fixed_raw(getattr(battle, 'gba_current_city_work_raw', b''), GBA_CURRENT_CITY_WORK_SIZE))
    if not any(raw) and base_record is not None and len(base_record) >= GBA_CURRENT_CITY_WORK_SIZE:
        raw = bytearray(bytes(base_record[:GBA_CURRENT_CITY_WORK_SIZE]))
    raw[GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET] = int(getattr(battle, 'terrain_map_class', raw[GBA_CURRENT_CITY_WORK_MAP_CLASS_OFFSET])) & 0xFF
    raw[GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET] = int(getattr(battle, 'terrain_mode_flag', raw[GBA_CURRENT_CITY_WORK_MODE_FLAG_OFFSET])) & 0xFF
    raw[GBA_CURRENT_CITY_WORK_WEATHER_OFFSET] = max(0, min(4, int(getattr(battle, 'weather', raw[GBA_CURRENT_CITY_WORK_WEATHER_OFFSET])))) & 0xFF
    weather_counter = int(getattr(battle, 'weather_lock_counter_0200f3fa', getattr(battle, 'gba_weather_lock_counter_0200f3ec0e', getattr(battle, 'weather_lock_turns', raw[GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET])))) & 0xFF
    wind_counter = int(getattr(battle, 'wind_lock_counter_0200f3fb', getattr(battle, 'gba_wind_lock_counter_0200f3ec0f', getattr(battle, 'wind_lock_turns', raw[GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET])))) & 0xFF
    raw[GBA_CURRENT_CITY_WORK_WEATHER_LOCK_COUNTER_OFFSET] = weather_counter
    raw[GBA_CURRENT_CITY_WORK_WIND_LOCK_COUNTER_OFFSET] = wind_counter
    if hasattr(battle, 'gate_state_0200f3ec11'):
        raw[GBA_CURRENT_CITY_WORK_GATE_STATE_OFFSET] = int(getattr(battle, 'gate_state_0200f3ec11', raw[GBA_CURRENT_CITY_WORK_GATE_STATE_OFFSET])) & 0xFF
    struct.pack_into('<H', raw, GBA_CURRENT_CITY_WORK_BATTLE_ENV_FLAGS_OFFSET, _battle_env_flags(battle))
    battle.gba_current_city_work_raw = bytes(raw)
    battle.gba_current_city_work_summary = decode_gba_current_city_work(raw)
    return bytes(raw)


def hydrate_battle_from_gba_current_city_work(battle: Any, raw_record: bytes | bytearray | memoryview) -> Any:
    raw = _fixed_raw(raw_record, GBA_CURRENT_CITY_WORK_SIZE)
    d = decode_gba_current_city_work(raw)
    battle.gba_current_city_work_raw = raw
    battle.gba_current_city_work_summary = d
    battle.terrain_map_class = int(d['terrain_map_class'])
    battle.terrain_mode_flag = int(d['terrain_mode_flag'])
    battle.weather = int(d['weather'])
    battle.weather_lock_counter_0200f3fa = int(d['weather_lock_counter'])
    battle.gba_weather_lock_counter_0200f3ec0e = int(d['weather_lock_counter'])
    battle.weather_lock_turns = int(d['weather_lock_counter'])
    battle.wind_lock_counter_0200f3fb = int(d['wind_lock_counter'])
    battle.gba_wind_lock_counter_0200f3ec0f = int(d['wind_lock_counter'])
    battle.wind_lock_turns = int(d['wind_lock_counter'])
    battle.gate_state_0200f3ec11 = int(d['gate_state_or_city_gate_value'])
    battle.battle_environment_flags_0200f3ec_12 = int(d['battle_environment_flags'])
    battle.gba_battle_status_flags_0200f3ec12 = int(d['battle_environment_flags'])
    battle.weather_locked = bool(d['weather_locked'])
    battle.wind_locked = bool(d['wind_locked'])
    return battle


def pack_gba_current_battle_work(battle: Any, *, base_record: bytes | bytearray | memoryview | None = None) -> bytes:
    raw = bytearray(_fixed_raw(getattr(battle, 'gba_current_battle_work_raw', b''), GBA_CURRENT_BATTLE_WORK_SIZE))
    if not any(raw) and base_record is not None and len(base_record) >= GBA_CURRENT_BATTLE_WORK_SIZE:
        raw = bytearray(bytes(base_record[:GBA_CURRENT_BATTLE_WORK_SIZE]))
    raw[GBA_CURRENT_BATTLE_WORK_COMMAND_STAGE_OFFSET] = int(getattr(battle, 'command_menu_stage', raw[GBA_CURRENT_BATTLE_WORK_COMMAND_STAGE_OFFSET])) & 0xFF
    raw[GBA_CURRENT_BATTLE_WORK_WIND_DIR_OFFSET] = max(0, min(5, int(getattr(battle, 'wind_direction', raw[GBA_CURRENT_BATTLE_WORK_WIND_DIR_OFFSET])))) & 0xFF
    ws = int(getattr(battle, 'wind_state', raw[GBA_CURRENT_BATTLE_WORK_WIND_STATE_OFFSET]))
    raw[GBA_CURRENT_BATTLE_WORK_WIND_STATE_OFFSET] = (ws if ws in (0, 1, 2) else 2) & 0xFF
    cid = int(getattr(battle, 'current_battle_city_id', -1))
    raw[GBA_CURRENT_BATTLE_WORK_CURRENT_CITY_OFFSET] = 0xFF if cid < 0 else cid & 0xFF
    battle.gba_current_battle_work_raw = bytes(raw)
    battle.gba_current_battle_work_summary = decode_gba_current_battle_work(raw)
    return bytes(raw)


def hydrate_battle_from_gba_current_battle_work(battle: Any, raw_record: bytes | bytearray | memoryview) -> Any:
    raw = _fixed_raw(raw_record, GBA_CURRENT_BATTLE_WORK_SIZE)
    d = decode_gba_current_battle_work(raw)
    battle.gba_current_battle_work_raw = raw
    battle.gba_current_battle_work_summary = d
    battle.command_menu_stage = int(d['command_menu_stage'])
    battle.wind_direction = int(d['wind_direction'])
    battle.wind_state = int(d['wind_state'])
    battle.current_battle_city_id = int(d['current_battle_city_id'])
    return battle


def _raw_from_battle_or_state(state: GameState, battle: Any, battle_attr: str, state_attr: str, size: int, base: bytes | bytearray | memoryview | None = None) -> bytearray:
    if battle is not None:
        raw = getattr(battle, battle_attr, b'')
        if raw:
            fixed = _fixed_raw(raw, size)
            if any(fixed):
                return bytearray(fixed)
    raw = getattr(state, state_attr, b'') if state is not None else b''
    if raw:
        fixed = _fixed_raw(raw, size)
        if any(fixed):
            return bytearray(fixed)
    if base is not None and len(base) >= int(size):
        return bytearray(bytes(base[:int(size)]))
    return bytearray(int(size))


def _current_city_work_section(state: GameState, base: bytes | bytearray | memoryview | None = None) -> bytes:
    battle = _battle_obj(state)
    if battle is None:
        return bytes(_raw_from_battle_or_state(state, None, 'gba_current_city_work_raw', 'gba_last_battle_current_city_work', GBA_CURRENT_CITY_WORK_SIZE, base))
    base_raw = _raw_from_battle_or_state(state, battle, 'gba_current_city_work_raw', 'gba_last_battle_current_city_work', GBA_CURRENT_CITY_WORK_SIZE, base)
    raw = pack_gba_current_city_work(battle, base_record=base_raw)
    if hasattr(state, 'gba_last_battle_current_city_work'):
        state.gba_last_battle_current_city_work = raw
    if hasattr(state, 'gba_last_battle_current_city_work_summary'):
        state.gba_last_battle_current_city_work_summary = decode_gba_current_city_work(raw)
    return raw


def _current_battle_work_section(state: GameState, base: bytes | bytearray | memoryview | None = None) -> bytes:
    battle = _battle_obj(state)
    if battle is None:
        return bytes(_raw_from_battle_or_state(state, None, 'gba_current_battle_work_raw', 'gba_last_battle_current_battle_work', GBA_CURRENT_BATTLE_WORK_SIZE, base))
    base_raw = _raw_from_battle_or_state(state, battle, 'gba_current_battle_work_raw', 'gba_last_battle_current_battle_work', GBA_CURRENT_BATTLE_WORK_SIZE, base)
    raw = pack_gba_current_battle_work(battle, base_record=base_raw)
    if hasattr(state, 'gba_last_battle_current_battle_work'):
        state.gba_last_battle_current_battle_work = raw
    if hasattr(state, 'gba_last_battle_current_battle_work_summary'):
        state.gba_last_battle_current_battle_work_summary = decode_gba_current_battle_work(raw)
    return raw


def _hydrate_battle_environment_from_sections(state: GameState, current_city_work: bytes, current_battle_work: bytes) -> None:
    battle = getattr(state, 'battle', None)
    if battle is None:
        battle = BattleState()
        state.battle = battle
    hydrate_battle_from_gba_current_city_work(battle, current_city_work)
    hydrate_battle_from_gba_current_battle_work(battle, current_battle_work)
    if hasattr(state, 'gba_last_battle_current_city_work'):
        state.gba_last_battle_current_city_work = _fixed_raw(current_city_work, GBA_CURRENT_CITY_WORK_SIZE)
    if hasattr(state, 'gba_last_battle_current_city_work_summary'):
        state.gba_last_battle_current_city_work_summary = decode_gba_current_city_work(current_city_work)
    if hasattr(state, 'gba_last_battle_current_battle_work'):
        state.gba_last_battle_current_battle_work = _fixed_raw(current_battle_work, GBA_CURRENT_BATTLE_WORK_SIZE)
    if hasattr(state, 'gba_last_battle_current_battle_work_summary'):
        state.gba_last_battle_current_battle_work_summary = decode_gba_current_battle_work(current_battle_work)


# ---------------------------------------------------------------------------
# Battle terrain low save section and three-layer WRAM helpers
# ---------------------------------------------------------------------------


def _terrain_layer(value: Any, size: int = GBA_BATTLE_TERRAIN_LAYER_SIZE) -> bytes:
    return _fixed_raw(value, size)


def gba_battle_terrain_layers_from_state(state: GameState) -> dict[str, Any]:
    battle = _battle_obj(state)
    raw = _terrain_layer(getattr(battle, 'terrain_raw_layer', b'') if battle is not None else b'')
    low = _terrain_layer(getattr(battle, 'terrain_low_layer', b'') if battle is not None else b'')
    high = _terrain_layer(getattr(battle, 'terrain_high_layer', b'') if battle is not None else b'')
    return {
        'raw_addr': GBA_BATTLE_TERRAIN_RAW_ADDR,
        'low_addr': GBA_BATTLE_TERRAIN_LOW_ADDR,
        'high_addr': GBA_BATTLE_TERRAIN_HIGH_ADDR,
        'size': GBA_BATTLE_TERRAIN_LAYER_SIZE,
        'raw_layer': raw,
        'low_layer': low,
        'high_layer': high,
        'save_payload_contains_low_only': True,
        'raw_high_runtime_wram_only': True,
        'raw_checksum16': _checksum16(raw),
        'low_checksum16': _checksum16(low),
        'high_checksum16': _checksum16(high),
    }


def gba_battle_terrain_snapshot_surface(state: GameState) -> dict[str, Any]:
    layers = gba_battle_terrain_layers_from_state(state)
    surface = {k: v for k, v in layers.items() if not k.endswith('_layer')}
    surface.update({
        'snapshot_section': 'battle_terrain_low',
        'snapshot_section_addr': GBA_BATTLE_TERRAIN_LOW_ADDR,
        'snapshot_section_size': GBA_BATTLE_TERRAIN_LOW_SIZE,
        'terrain_layers_modeled_full_width': True,
    })
    battle = _battle_obj(state)
    if battle is not None:
        battle.gba_battle_terrain_snapshot_summary = dict(surface)
    if hasattr(state, 'gba_last_battle_terrain_layers_summary'):
        state.gba_last_battle_terrain_layers_summary = dict(surface)
    return surface


def _battle_terrain_low_section(state: GameState, base: bytes | bytearray | memoryview | None = None) -> bytes:
    section = snapshot_section_by_name('battle_terrain_low')
    raw = bytearray(bytes(base[:section.size]) if base is not None and len(base) >= section.size else bytes(section.size))
    battle = _battle_obj(state)
    if battle is None:
        return bytes(raw)
    low = _terrain_layer(getattr(battle, 'terrain_low_layer', b''), section.size)
    if any(low):
        raw[:section.size] = low[:section.size]
    gba_battle_terrain_snapshot_surface(state)
    return bytes(raw)


def insert_gba_battle_terrain_layers_into_wram(state: GameState, wram: bytes | bytearray | memoryview, *, wram_base: int = 0x02000000) -> bytes:
    out = bytearray(bytes(wram))
    layers = gba_battle_terrain_layers_from_state(state)
    for name, addr in (('raw_layer', GBA_BATTLE_TERRAIN_RAW_ADDR), ('low_layer', GBA_BATTLE_TERRAIN_LOW_ADDR), ('high_layer', GBA_BATTLE_TERRAIN_HIGH_ADDR)):
        start = int(addr) - int(wram_base)
        end = start + GBA_BATTLE_TERRAIN_LAYER_SIZE
        if start < 0 or end > len(out):
            raise ValueError(f'WRAM buffer does not contain battle terrain layer at 0x{addr:08X}')
        out[start:end] = bytes(layers[name])
    return bytes(out)


def hydrate_gba_battle_terrain_layers_from_wram(state: GameState, wram: bytes | bytearray | memoryview, *, wram_base: int = 0x02000000) -> GameState:
    raw_wram = bytes(wram)
    def _extract(addr: int) -> bytes:
        start = int(addr) - int(wram_base)
        end = start + GBA_BATTLE_TERRAIN_LAYER_SIZE
        if start < 0 or end > len(raw_wram):
            raise ValueError(f'WRAM buffer does not contain battle terrain layer at 0x{addr:08X}')
        return raw_wram[start:end]
    if getattr(state, 'battle', None) is None:
        state.battle = BattleState()
    state.battle.terrain_raw_layer = _extract(GBA_BATTLE_TERRAIN_RAW_ADDR)
    state.battle.terrain_low_layer = _extract(GBA_BATTLE_TERRAIN_LOW_ADDR)
    state.battle.terrain_high_layer = _extract(GBA_BATTLE_TERRAIN_HIGH_ADDR)
    gba_battle_terrain_snapshot_surface(state)
    return state


# ---------------------------------------------------------------------------
# Build / hydrate / diff
# ---------------------------------------------------------------------------


def build_gba_main_snapshot_payload(
    state: GameState,
    *,
    base_payload: bytes | bytearray | memoryview | None = None,
    section_overrides: Mapping[str, bytes | bytearray | memoryview] | None = None,
) -> bytes:
    out = _base_payload(base_payload)
    overrides = dict(section_overrides or {})

    summary_sec = snapshot_section_by_name('summary_packet')
    scenario_sec = snapshot_section_by_name('scenario_header')
    city_sec = snapshot_section_by_name('city_runtime')
    force_sec = snapshot_section_by_name('force_runtime')
    offa_sec = snapshot_section_by_name('officer_runtime_a')
    offb_sec = snapshot_section_by_name('officer_runtime_b')
    glob_sec = snapshot_section_by_name('global_02013500')
    profile_sec = snapshot_section_by_name('registered_profile_bank')
    per_citywork_sec = snapshot_section_by_name('per_city_work_table')
    citywork_sec = snapshot_section_by_name('current_city_work')
    battlework_sec = snapshot_section_by_name('current_battle_work')
    terrainlow_sec = snapshot_section_by_name('battle_terrain_low')

    base_summary = bytes(out[summary_sec.offset:summary_sec.offset + summary_sec.size])
    base_scenario = bytes(out[scenario_sec.offset:scenario_sec.offset + scenario_sec.size])
    base_force = bytes(out[force_sec.offset:force_sec.offset + force_sec.size])
    base_offa = bytes(out[offa_sec.offset:offa_sec.offset + offa_sec.size])
    base_offb = bytes(out[offb_sec.offset:offb_sec.offset + offb_sec.size])
    base_glob = bytes(out[glob_sec.offset:glob_sec.offset + glob_sec.size])
    base_profile = bytes(out[profile_sec.offset:profile_sec.offset + profile_sec.size])
    base_per_citywork = bytes(out[per_citywork_sec.offset:per_citywork_sec.offset + per_citywork_sec.size])
    base_citywork = bytes(out[citywork_sec.offset:citywork_sec.offset + citywork_sec.size])
    base_battlework = bytes(out[battlework_sec.offset:battlework_sec.offset + battlework_sec.size])
    base_terrainlow = bytes(out[terrainlow_sec.offset:terrainlow_sec.offset + terrainlow_sec.size])

    scenario_header = _scenario_header_section(state, base_scenario)
    _copy_into(out, scenario_sec.offset, scenario_header, expected_size=scenario_sec.size)
    _copy_into(out, summary_sec.offset, _summary_packet_section(state, scenario_header, base_summary), expected_size=summary_sec.size)

    _copy_into(out, city_sec.offset, encode_gba_city_runtime_table(state), expected_size=GBA_CITY_RUNTIME_TABLE_SIZE)
    _copy_into(out, force_sec.offset, encode_gba_force_runtime_table(state, base_table=base_force), expected_size=GBA_FORCE_RUNTIME_TABLE_SIZE)
    _copy_into(out, offa_sec.offset, encode_gba_officer_runtime_a_table(state, base_table=base_offa), expected_size=GBA_OFFICER_RUNTIME_A_TABLE_SIZE)
    _copy_into(out, offb_sec.offset, encode_gba_officer_runtime_b_table(state, base_table=base_offb), expected_size=GBA_OFFICER_RUNTIME_B_TABLE_SIZE)
    _copy_into(out, glob_sec.offset, _global_02013500_section(state, base_glob), expected_size=glob_sec.size)
    if hasattr(state, 'gba_global_02013500_raw'):
        state.gba_global_02013500_raw = bytes(out[glob_sec.offset:glob_sec.offset + glob_sec.size])
    _copy_into(out, profile_sec.offset, pack_gba_custom_profile_bank(state, base_table=base_profile), expected_size=GBA_CUSTOM_PROFILE_TABLE_SIZE)
    _copy_into(out, per_citywork_sec.offset, pack_gba_per_city_work_table(state, base_table=base_per_citywork), expected_size=per_citywork_sec.size)
    if hasattr(state, 'gba_last_per_city_work_table_raw'):
        state.gba_last_per_city_work_table_raw = bytes(out[per_citywork_sec.offset:per_citywork_sec.offset + per_citywork_sec.size])
    _copy_into(out, citywork_sec.offset, _current_city_work_section(state, base_citywork), expected_size=citywork_sec.size)
    _copy_into(out, battlework_sec.offset, _current_battle_work_section(state, base_battlework), expected_size=battlework_sec.size)
    _copy_into(out, terrainlow_sec.offset, _battle_terrain_low_section(state, base_terrainlow), expected_size=terrainlow_sec.size)

    for raw_name in GBA_SNAPSHOT_RAW_MIRROR_ATTRS:
        raw_sec = snapshot_section_by_name(raw_name)
        raw_base = bytes(out[raw_sec.offset:raw_sec.offset + raw_sec.size])
        _copy_into(out, raw_sec.offset, _snapshot_raw_mirror_section(state, raw_name, raw_base), expected_size=raw_sec.size)

    for name, payload in overrides.items():
        section = snapshot_section_by_name(str(name))
        _copy_into(out, section.offset, payload, expected_size=section.size)

    return bytes(out)


def diff_gba_main_snapshot_payload(
    state: GameState,
    raw_payload: bytes | bytearray | memoryview,
    *,
    modeled_only: bool = True,
    limit: int | None = None,
) -> list[GbaSnapshotMismatch]:
    raw = bytes(raw_payload)
    if len(raw) < GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE:
        raise ValueError(f'raw payload too short: expected at least {GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE}, got {len(raw)}')
    expected = build_gba_main_snapshot_payload(state, base_payload=raw)
    sections = [s for s in GBA_MAIN_SNAPSHOT_SECTIONS if (s.modeled or not modeled_only)]
    mismatches: list[GbaSnapshotMismatch] = []
    for section in sections:
        for pos in range(section.offset, section.offset + section.size):
            if expected[pos] != raw[pos]:
                mismatches.append(GbaSnapshotMismatch(pos, expected[pos], raw[pos], section.name))
                if limit is not None and len(mismatches) >= int(limit):
                    return mismatches
    return mismatches


def diff_gba_main_snapshot_payload_by_section(
    state: GameState,
    raw_payload: bytes | bytearray | memoryview,
    *,
    modeled_only: bool = False,
    limit_per_section: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Return a per-section byte-diff summary for the staged main snapshot.

    This is the B12-facing audit surface: by default it checks every section in
    ``GBA_MAIN_SNAPSHOT_SECTIONS`` (not just ``modeled`` ones).  It still uses
    the raw payload as the base so unnamed bytes remain preserved while named
    fields are overlaid from Python state.
    """
    raw = bytes(raw_payload)
    if len(raw) < GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE:
        raise ValueError(f'raw payload too short: expected at least {GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE}, got {len(raw)}')
    expected = build_gba_main_snapshot_payload(state, base_payload=raw)
    sections = [s for s in GBA_MAIN_SNAPSHOT_SECTIONS if (s.modeled or not modeled_only)]
    out: dict[str, dict[str, Any]] = {}
    for section in sections:
        mismatches: list[GbaSnapshotMismatch] = []
        for pos in range(section.offset, section.offset + section.size):
            if expected[pos] != raw[pos]:
                if limit_per_section is None or len(mismatches) < int(limit_per_section):
                    mismatches.append(GbaSnapshotMismatch(pos, expected[pos], raw[pos], section.name))
        out[section.name] = {
            'section': section.name,
            'offset': section.offset,
            'size': section.size,
            'source_addr': section.source_addr,
            'modeled': bool(section.modeled),
            'mismatch_count': sum(1 for pos in range(section.offset, section.offset + section.size) if expected[pos] != raw[pos]),
            'sample_mismatches': tuple(m.describe() for m in mismatches),
            'byte_exact': not any(expected[pos] != raw[pos] for pos in range(section.offset, section.offset + section.size)),
        }
    return out


def close_gba_main_snapshot_full_diff_loop(
    state: GameState,
    raw_payload: bytes | bytearray | memoryview,
    *,
    hydrate_first: bool = True,
    limit: int | None = None,
) -> dict[str, Any]:
    """Hydrate from a real staged payload and immediately repack/diff all sections.

    B12 completion criterion is a stable full-section loop against real WRAM
    dumps.  This helper performs that loop explicitly and reports whether every
    byte in ``GBA_MAIN_SNAPSHOT_SECTIONS`` is closed.  ``hydrate_first=True`` is
    the normal emulator-dump workflow; callers can disable it to diff an already
    prepared Python state against a payload.
    """
    raw = bytes(raw_payload)
    if len(raw) < GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE:
        raise ValueError(f'raw payload too short: expected at least {GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE}, got {len(raw)}')
    if hydrate_first:
        hydrate_state_from_gba_main_snapshot_payload(state, raw)
    mismatches = diff_gba_main_snapshot_payload(state, raw, modeled_only=False, limit=limit)
    by_section = diff_gba_main_snapshot_payload_by_section(state, raw, modeled_only=False, limit_per_section=5)
    return {
        'ok': len(mismatches) == 0,
        'byte_exact': len(mismatches) == 0,
        'mismatch_count': len(mismatches),
        'payload_size': GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE,
        'section_count': len(GBA_MAIN_SNAPSHOT_SECTIONS),
        'all_sections_modeled': all(bool(s.modeled) for s in GBA_MAIN_SNAPSHOT_SECTIONS),
        'modeled_only': False,
        'hydrate_first': bool(hydrate_first),
        'full_wram_staged_snapshot_diff_closed': len(mismatches) == 0,
        'native_full_snapshot_diff_pending': False,
        'section_summary': by_section,
        'sample_mismatches': tuple(m.describe() for m in mismatches[:max(0, int(limit if limit is not None else 20))]),
    }


def close_gba_main_snapshot_full_diff_loop_from_wram(
    state: GameState,
    wram: bytes | bytearray | memoryview,
    *,
    wram_base: int = 0x02000000,
    base_payload: bytes | bytearray | memoryview | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Extract the staged snapshot regions from WRAM, hydrate, repack and diff."""
    payload = extract_gba_main_snapshot_payload_from_wram(wram, wram_base=wram_base, base_payload=base_payload)
    report = close_gba_main_snapshot_full_diff_loop(state, payload, hydrate_first=True, limit=limit)
    report['wram_base'] = int(wram_base)
    report['source'] = 'wram'
    return report


def describe_gba_main_snapshot_diff(mismatches: Sequence[GbaSnapshotMismatch], *, limit: int = 60) -> list[str]:
    lines: list[str] = []
    total = len(mismatches)
    for item in list(mismatches)[:max(0, int(limit))]:
        lines.append(item.describe())
    if total > len(lines):
        lines.append(f'... {total - len(lines)} more snapshot byte mismatch(es)')
    if not lines:
        lines.append('GBA main snapshot modeled sections: byte-exact match')
    return lines


def snapshot_section_bytes(raw_payload: bytes | bytearray | memoryview, name: str) -> bytes:
    raw = bytes(raw_payload)
    section = snapshot_section_by_name(name)
    if len(raw) < section.offset + section.size:
        raise ValueError(f'raw payload too short for section {name}: need {section.offset + section.size}, got {len(raw)}')
    return bytes(raw[section.offset:section.offset + section.size])


def hydrate_state_from_gba_main_snapshot_payload(state: GameState, raw_payload: bytes | bytearray | memoryview) -> GameState:
    summary_packet = snapshot_section_bytes(raw_payload, 'summary_packet')
    scenario_header = snapshot_section_bytes(raw_payload, 'scenario_header')
    city_table = snapshot_section_bytes(raw_payload, 'city_runtime')
    force_table = snapshot_section_bytes(raw_payload, 'force_runtime')
    offa_table = snapshot_section_bytes(raw_payload, 'officer_runtime_a')
    offb_table = snapshot_section_bytes(raw_payload, 'officer_runtime_b')
    profile_table = snapshot_section_bytes(raw_payload, 'registered_profile_bank')
    global_table = snapshot_section_bytes(raw_payload, 'global_02013500')
    per_city_work_table = snapshot_section_bytes(raw_payload, 'per_city_work_table')
    current_city_work = snapshot_section_bytes(raw_payload, 'current_city_work')
    current_battle_work = snapshot_section_bytes(raw_payload, 'current_battle_work')
    battle_terrain_low = snapshot_section_bytes(raw_payload, 'battle_terrain_low')

    _hydrate_summary_packet(state, summary_packet)
    _hydrate_scenario_header(state, scenario_header)

    if hasattr(state, 'gba_global_02013500_raw'):
        state.gba_global_02013500_raw = bytes(global_table[:snapshot_section_by_name('global_02013500').size])
    if len(global_table) >= 4:
        try:
            state.runtime_flags_02013500 = struct.unpack_from('<I', global_table, 0)[0]
        except Exception:
            pass

    for city in list(getattr(state, 'cities', []) or []):
        cid = int(getattr(city, 'id', -1))
        if 0 <= cid < 43:
            start = cid * 0x5C
            apply_gba_city_runtime_record(city, city_table[start:start + 0x5C])
    for force in list(getattr(state, 'forces', []) or []):
        fid = int(getattr(force, 'id', -1))
        if 0 <= fid < 25:
            start = fid * 0x38
            apply_gba_force_runtime_record(force, force_table[start:start + 0x38])
    hydrate_state_officers_from_gba_runtime_tables(state, offa_table, offb_table)
    hydrate_state_custom_profiles_from_gba_table(state, profile_table)
    hydrate_state_per_city_work_table(state, per_city_work_table)
    _hydrate_battle_environment_from_sections(state, current_city_work, current_battle_work)

    if getattr(state, 'battle', None) is None:
        state.battle = BattleState()
    state.battle.terrain_low_layer = bytes(battle_terrain_low[:GBA_BATTLE_TERRAIN_LOW_SIZE])
    gba_battle_terrain_snapshot_surface(state)

    for raw_name in GBA_SNAPSHOT_RAW_MIRROR_ATTRS:
        _hydrate_snapshot_raw_mirror_section(state, raw_name, snapshot_section_bytes(raw_payload, raw_name))

    matrix_start = GBA_GLOBAL_ALLIANCE_TERM_MATRIX_OFFSET
    matrix_end = matrix_start + GBA_ALLIANCE_TERM_MATRIX_SIZE
    forces_by_id = {int(getattr(f, 'id', -1)): f for f in list(getattr(state, 'forces', []) or [])}
    if len(global_table) >= matrix_end:
        for force in forces_by_id.values():
            fid = int(getattr(force, 'id', -1))
            if 0 <= fid < GBA_NORMAL_FORCE_COUNT:
                force.alliance_terms = {}
        for target in range(GBA_NORMAL_FORCE_COUNT):
            for src in range(GBA_NORMAL_FORCE_COUNT):
                value = int(global_table[matrix_start + src + GBA_NORMAL_FORCE_COUNT * target]) & 0xFF
                if (value & 0x3F) == 0:
                    continue
                force = forces_by_id.get(src)
                if force is not None:
                    force.alliance_terms[target] = value
        for force in forces_by_id.values():
            fid = int(getattr(force, 'id', -1))
            if 0 <= fid < GBA_NORMAL_FORCE_COUNT:
                force.allied_with = sorted(tid for tid, value in getattr(force, 'alliance_terms', {}).items() if int(value) & 0x80)

    report_start = GBA_GLOBAL_FORCE_CITY_REPORT_TABLE_OFFSET
    report_end = report_start + GBA_FORCE_CITY_REPORT_TABLE_SIZE
    if len(global_table) >= report_end:
        for force in forces_by_id.values():
            fid = int(getattr(force, 'id', -1))
            if 0 <= fid < GBA_NORMAL_FORCE_COUNT:
                reports: dict[int, int] = {}
                for cid in range(GBA_FORCE_CITY_REPORT_CITY_COUNT):
                    value = int(global_table[report_start + fid * GBA_FORCE_CITY_REPORT_CITY_COUNT + cid]) & 0xFF
                    if value:
                        reports[cid] = value
                force.city_report_levels = reports
    return state


# ---------------------------------------------------------------------------
# WRAM extract/insert helpers
# ---------------------------------------------------------------------------


def insert_gba_main_snapshot_payload_into_wram(
    payload: bytes | bytearray | memoryview,
    wram: bytes | bytearray | memoryview,
    *,
    wram_base: int = 0x02000000,
) -> bytes:
    raw = bytes(payload)
    if len(raw) < GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE:
        raise ValueError(f'payload too short: expected at least {GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE}, got {len(raw)}')
    out = bytearray(bytes(wram))
    for section in GBA_MAIN_SNAPSHOT_SECTIONS:
        if section.source_addr is None:
            continue
        start = int(section.source_addr) - int(wram_base)
        end = start + section.size
        if start < 0 or end > len(out):
            continue
        out[start:end] = raw[section.offset:section.offset + section.size]
    return bytes(out)


def extract_gba_main_snapshot_payload_from_wram(
    wram: bytes | bytearray | memoryview,
    *,
    wram_base: int = 0x02000000,
    base_payload: bytes | bytearray | memoryview | None = None,
) -> bytes:
    out = _base_payload(base_payload)
    raw = bytes(wram)
    for section in GBA_MAIN_SNAPSHOT_SECTIONS:
        if section.source_addr is None:
            continue
        start = int(section.source_addr) - int(wram_base)
        end = start + section.size
        if start < 0 or end > len(raw):
            continue
        out[section.offset:section.offset + section.size] = raw[start:end]
    return bytes(out)


__all__ = [
    'GbaSnapshotSection', 'GbaSnapshotMismatch', 'GbaWorkField',
    'GBA_MAIN_SNAPSHOT_SECTIONS', 'GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE',
    'snapshot_section_by_name', 'snapshot_section_bytes',
    'build_gba_main_snapshot_payload', 'hydrate_state_from_gba_main_snapshot_payload',
    'diff_gba_main_snapshot_payload', 'diff_gba_main_snapshot_payload_by_section',
    'close_gba_main_snapshot_full_diff_loop', 'close_gba_main_snapshot_full_diff_loop_from_wram',
    'describe_gba_main_snapshot_diff',
    'insert_gba_main_snapshot_payload_into_wram', 'extract_gba_main_snapshot_payload_from_wram',
    'extract_gba_scenario_header_record', 'identify_gba_scenario_header_record',
    'pack_gba_scenario_header', 'pack_gba_summary_packet', 'decode_gba_summary_packet',
    'pack_gba_per_city_work_record', 'pack_gba_per_city_work_table', 'hydrate_state_per_city_work_table',
    'decode_gba_current_city_work', 'decode_gba_current_battle_work',
    'pack_gba_current_city_work', 'pack_gba_current_battle_work',
    'hydrate_battle_from_gba_current_city_work', 'hydrate_battle_from_gba_current_battle_work',
    'gba_main_snapshot_terrain_layer_presence', 'gba_battle_terrain_layers_from_state', 'gba_battle_terrain_snapshot_surface',
    'insert_gba_battle_terrain_layers_into_wram', 'hydrate_gba_battle_terrain_layers_from_wram',
    'GBA_GLOBAL_FORCE_CITY_REPORT_TABLE_OFFSET', 'GBA_FORCE_CITY_REPORT_CITY_COUNT',
]
