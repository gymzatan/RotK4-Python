"""The scenario tables of the forces: 25 records of 0x38 bytes for each of the six scenarios."""

from __future__ import annotations

from pathlib import Path

import gba_assets as _assets
import gba_local_files as _local_files

GBA_ROM_BASE = 0x08000000
GBA_FORCE_RUNTIME_STRIDE = 0x38
GBA_FORCE_RUNTIME_COUNT = 25
GBA_NORMAL_FORCE_COUNT = 21
GBA_FORCE_RUNTIME_TABLE_SIZE = GBA_FORCE_RUNTIME_COUNT * GBA_FORCE_RUNTIME_STRIDE

GBA_U8_SENTINEL = 0xFF
GBA_U16_SENTINEL = 0xFFFF
GBA_FORCE_BREAK_ALLIANCE_MARKER_OFFSET = 0x0A


def _decode_slot_u8(value: int) -> int:
    value = int(value) & 0xFF
    return -1 if value == GBA_U8_SENTINEL else value


def _decode_slot_u16(value: int) -> int:
    value = int(value) & 0xFFFF
    return -1 if value == GBA_U16_SENTINEL else value


def _read_u8(buf: bytes | bytearray, off: int) -> int:
    return int(buf[int(off)]) & 0xFF


def _read_u16(buf: bytes | bytearray, off: int) -> int:
    off = int(off)
    return int(buf[off]) | (int(buf[off + 1]) << 8)


def decode_gba_force_runtime_record(record: bytes | bytearray) -> dict[str, int | tuple[int, ...] | bytes]:
    """Decode one 0x38-byte GBA force runtime record into grounded fields."""
    raw = bytes(record)
    if len(raw) != GBA_FORCE_RUNTIME_STRIDE:
        raise ValueError(f"force runtime record must be {GBA_FORCE_RUNTIME_STRIDE} bytes, got {len(raw)}")
    relations = tuple(_read_u8(raw, 0x0E + idx) for idx in range(GBA_NORMAL_FORCE_COUNT))
    return {
        "head_officer_id": _decode_slot_u16(_read_u16(raw, 0x00)),
        "head_city_id": _decode_slot_u8(_read_u8(raw, 0x02)),
        "com_alliance_target_force_slot": _decode_slot_u8(_read_u8(raw, 0x08)),
        "com_attack_target_force_slot": _decode_slot_u8(_read_u8(raw, 0x09)),
        "break_alliance_marker_0a": _read_u8(raw, GBA_FORCE_BREAK_ALLIANCE_MARKER_OFFSET),
        "force_composite_summary": _read_u16(raw, 0x0C),
        "directed_relations": relations,
        "target_force_slot": _decode_slot_u8(_read_u8(raw, 0x23)),
        "target_city_id": _decode_slot_u8(_read_u8(raw, 0x24)),
        "wandering_pending_city_id": _decode_slot_u8(_read_u8(raw, 0x2A)),
        "wandering_pending_city_gold": _read_u16(raw, 0x2C),
        "wandering_pending_city_food": _read_u16(raw, 0x2E),
        "wandering_pending_city_metric": _read_u16(raw, 0x30),
        "wandering_pending_city_sanzoku": _read_u16(raw, 0x32),
        "wandering_pending_city_toboku": _read_u16(raw, 0x34),
        "diplomacy_descriptor_field": _read_u16(raw, 0x36),
        "raw": raw,
    }


def candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / "Sangokushi (Japan).gba",
        here.parent.parent / "Sangokushi (Japan).gba",
        here.parent.parent.parent / "Sangokushi (Japan).gba",
        Path("/mnt/data/Sangokushi (Japan).gba"),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    paths = [Path(path)] if path is not None else candidate_gba_rom_paths()
    for candidate in paths:
        if candidate.is_file():
            return candidate.read_bytes()
    raise _local_files.rom_missing(path)

# ---------------------------------------------------------------------------
# Scenario force/special-slot init tables (`0x080616A0`)
# ---------------------------------------------------------------------------

GBA_ROM_SIZE = 0x00800000
GBA_SCENARIO_COUNT = 6
GBA_SCENARIO_FORCE_POINTER_TABLE_OFFSET = 0x001E5E2C
GBA_SCENARIO_FORCE_INIT_TABLE_SIZE = GBA_FORCE_RUNTIME_TABLE_SIZE


def extract_gba_scenario_force_init_pointer_table(*, rom: bytes | None = None) -> tuple[int, ...]:
    """Read the exact six-entry force-init pointer table at ROM VA 0x081E5E2C.

    The copied routine at `0x080616A0` indexes this array as `(scenario_id - 1)`
    and then copies `count * 0x38` bytes into the runtime table at 0x020194FC.
    This helper exposes the decompiled data source directly for byte-to-byte
    startup verification.
    """
    if rom is None:
        rom = load_gba_rom_bytes()
    start = GBA_SCENARIO_FORCE_POINTER_TABLE_OFFSET
    end = start + GBA_SCENARIO_COUNT * 4
    if end > len(rom):
        raise ValueError('ROM image too small for GBA force-init pointer table')
    return tuple(int.from_bytes(rom[start + i * 4:start + i * 4 + 4], 'little') for i in range(GBA_SCENARIO_COUNT))


def gba_scenario_force_init_table_offset(scenario_id: int, *, rom: bytes | None = None) -> int:
    """Return the ROM file offset for a 25-record scenario force table.

    `scenario_id` is 0-based here, matching the city-init helpers.
    The native copy routine receives a 1-based scenario id and subtracts one
    before indexing the pointer table.
    """
    scenario_id = int(scenario_id)
    if not 0 <= scenario_id < GBA_SCENARIO_COUNT:
        raise ValueError(f'scenario_id must be 0..{GBA_SCENARIO_COUNT - 1}, got {scenario_id}')
    ptr = extract_gba_scenario_force_init_pointer_table(rom=rom)[scenario_id]
    if not (GBA_ROM_BASE <= ptr < GBA_ROM_BASE + GBA_ROM_SIZE):
        raise ValueError(f'invalid scenario force-table pointer for scenario {scenario_id}: 0x{ptr:08X}')
    return int(ptr) - GBA_ROM_BASE


def extract_gba_scenario_force_init_table(scenario_id: int, *, rom: bytes | None = None) -> bytes:
    """Read one exact 25*0x38 scenario force/special-slot init table."""
    if rom is None and _assets is not None:
        table = _assets.read_scenario_force_init_table(scenario_id)
        if table is not None:
            if len(table) < GBA_SCENARIO_FORCE_INIT_TABLE_SIZE:
                raise ValueError('extracted scenario force init table is truncated')
            return bytes(table[:GBA_SCENARIO_FORCE_INIT_TABLE_SIZE])
    if rom is None:
        rom = load_gba_rom_bytes()
    start = gba_scenario_force_init_table_offset(int(scenario_id), rom=rom)
    end = start + GBA_SCENARIO_FORCE_INIT_TABLE_SIZE
    if end > len(rom):
        raise ValueError('ROM image too small for requested scenario force table')
    return bytes(rom[start:end])


def decode_gba_scenario_force_init_record(record: bytes | bytearray) -> dict[str, int | tuple[int, ...] | bytes]:
    """Alias for force-runtime decoding; scenario force records use the same 0x38 layout."""
    return decode_gba_force_runtime_record(record)


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_force_runtime"))
