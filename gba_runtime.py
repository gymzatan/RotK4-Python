"""The scenario tables of the cities: file offset ``0x0021CC84``, 6 * 43 records of 0x5C bytes."""

from __future__ import annotations

from pathlib import Path

import gba_assets as _assets
import gba_local_files as _local_files

GBA_CITY_RUNTIME_STRIDE = 0x5C
GBA_CITY_RUNTIME_COUNT = 43

GBA_SCENARIO_COUNT = 6
GBA_SCENARIO_CITY_INIT_TABLE_OFFSET = 0x0021CC84
GBA_SCENARIO_CITY_INIT_STRIDE = GBA_CITY_RUNTIME_STRIDE
GBA_CITY_DELEGATE_ACTIVE_BIT_56 = 0x0800
GBA_CITY_DELEGATE_MODE_MASK_58 = 0xC000
GBA_CITY_DELEGATE_MODE_SHIFT_58 = 14


def candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / "Sangokushi (Japan).gba",
        here.parent.parent / "Sangokushi (Japan).gba",
        here.parent.parent.parent / "Sangokushi (Japan).gba",
        Path("/mnt/data/Sangokushi (Japan).gba"),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    """Load the GBA ROM image used by exact table helpers."""
    paths = [Path(path)] if path is not None else candidate_gba_rom_paths()
    for candidate in paths:
        try:
            if candidate.is_file():
                data = candidate.read_bytes()
                if len(data) < GBA_SCENARIO_CITY_INIT_TABLE_OFFSET + GBA_SCENARIO_COUNT * GBA_CITY_RUNTIME_COUNT * GBA_CITY_RUNTIME_STRIDE:
                    raise ValueError(f"ROM image too small for GBA city tables: {candidate}")
                return data
        except FileNotFoundError:
            continue
    raise _local_files.rom_missing(path)


def _gba_delegate_decode(merchant_bits: int, runtime_flags_58: int) -> tuple[int, int]:
    active = bool(int(merchant_bits) & GBA_CITY_DELEGATE_ACTIVE_BIT_56)
    mode = (int(runtime_flags_58) & GBA_CITY_DELEGATE_MODE_MASK_58) >> GBA_CITY_DELEGATE_MODE_SHIFT_58
    return (1 if active else 0, int(mode) & 0x03)


def _read_u8(buf: bytes | bytearray, off: int) -> int:
    return int(buf[int(off)]) & 0xFF


def _read_u16(buf: bytes | bytearray, off: int) -> int:
    off = int(off)
    return int(buf[off]) | (int(buf[off + 1]) << 8)


def decode_gba_city_runtime_record(record: bytes | bytearray) -> dict[str, int | tuple[int, ...] | bytes]:
    """Decode one 0x5C-byte city runtime record into primitive values."""
    if len(record) < GBA_CITY_RUNTIME_STRIDE:
        raise ValueError(f"record must be at least 0x5C bytes, got {len(record)}")
    rec = bytes(record[:GBA_CITY_RUNTIME_STRIDE])
    policy_investment = tuple(_read_u16(rec, 0x32 + i * 2) for i in range(4))
    policy_officers: list[tuple[int, int]] = []
    for i in range(4):
        policy_officers.append((_read_u16(rec, 0x3A + i * 4), _read_u16(rec, 0x3C + i * 4)))
    return {
        "raw": rec,
        "next_owned_city_id": _read_u8(rec, 0x00),
        "head_owned_officer_id": _read_u16(rec, 0x02),
        "head_slot5_ff_officer_id": _read_u16(rec, 0x04),
        "head_slot6_ff_officer_id": _read_u16(rec, 0x06),
        "head_captive_officer_id": _read_u16(rec, 0x08),
        "frontier_tribe_slot_link_id": _read_u16(rec, 0x0A),
        "city_military_advisor_cache_id": _read_u16(rec, 0x0C),
        "city_civil_officer_cache_id": _read_u16(rec, 0x0E),
        "population": _read_u16(rec, 0x10),
        "gold": _read_u16(rec, 0x12),
        "food": _read_u16(rec, 0x14),
        "draft_pool": _read_u16(rec, 0x16),
        "force_id": _read_u8(rec, 0x18),
        "development": _read_u8(rec, 0x19),
        "flood_control": _read_u8(rec, 0x1A),
        "commerce": _read_u8(rec, 0x1B),
        "tech": _read_u8(rec, 0x1C),
        "city_class": _read_u8(rec, 0x1D),
        "loyalty_people": _read_u8(rec, 0x1E),
        "toboku": _read_u8(rec, 0x1F),
        "sanzoku": _read_u8(rec, 0x20),
        "crossbows": _read_u16(rec, 0x22),
        "strong_crossbows": _read_u16(rec, 0x24),
        "horses": _read_u16(rec, 0x26),
        "auto_crossbows": _read_u16(rec, 0x28),
        "catapults": _read_u8(rec, 0x2A),
        "battering_rams": _read_u8(rec, 0x2B),
        "rice_sell_rate": _read_u8(rec, 0x2C),
        "rice_buy_rate": _read_u8(rec, 0x2D),
        "xbow_price": _read_u8(rec, 0x2E),
        "strong_xbow_price": _read_u8(rec, 0x2F),
        "horse_price": _read_u8(rec, 0x30),
        "policy_investment": policy_investment,
        "policy_officers": tuple(policy_officers),
        "manufacture_count": _read_u16(rec, 0x4A),
        "rice_sell_quota": _read_u16(rec, 0x4C),
        "rice_buy_quota": _read_u16(rec, 0x4E),
        "horse_quota": _read_u16(rec, 0x50),
        "xbow_quota": _read_u16(rec, 0x52),
        "strong_xbow_quota": _read_u16(rec, 0x54),
        "merchant_bits": _read_u16(rec, 0x56),
        "runtime_flags_58": _read_u16(rec, 0x58),
        "delegate_type": _gba_delegate_decode(_read_u16(rec, 0x56), _read_u16(rec, 0x58))[0],
        "gba_delegate_mode": _gba_delegate_decode(_read_u16(rec, 0x56), _read_u16(rec, 0x58))[1],
        "gba_runtime_tail_5a": _read_u16(rec, 0x5A),
    }


def extract_gba_scenario_city_init_record(scenario_id: int, city_id: int, *, rom: bytes | None = None) -> bytes:
    """Read one exact 0x5C-byte scenario city init record from the GBA ROM."""
    scenario_id = int(scenario_id)
    city_id = int(city_id)
    if not 0 <= scenario_id < GBA_SCENARIO_COUNT:
        raise ValueError(f"scenario_id must be 0..{GBA_SCENARIO_COUNT - 1}, got {scenario_id}")
    if not 0 <= city_id < GBA_CITY_RUNTIME_COUNT:
        raise ValueError(f"city_id must be 0..{GBA_CITY_RUNTIME_COUNT - 1}, got {city_id}")
    if rom is None and _assets is not None:
        table = _assets.read_scenario_city_init_table(scenario_id)
        if table is not None:
            start = city_id * GBA_CITY_RUNTIME_STRIDE
            end = start + GBA_CITY_RUNTIME_STRIDE
            if end > len(table):
                raise ValueError("extracted scenario city init table is too small for requested record")
            return bytes(table[start:end])
    if rom is None:
        rom = load_gba_rom_bytes()
    start = GBA_SCENARIO_CITY_INIT_TABLE_OFFSET + (
        scenario_id * GBA_CITY_RUNTIME_COUNT + city_id
    ) * GBA_SCENARIO_CITY_INIT_STRIDE
    end = start + GBA_SCENARIO_CITY_INIT_STRIDE
    if end > len(rom):
        raise ValueError("ROM image is too small for requested scenario/city record")
    return bytes(rom[start:end])


def extract_gba_scenario_city_init_table(scenario_id: int, *, rom: bytes | None = None) -> bytes:
    """Read the exact 43-record scenario city init table for one scenario."""
    if rom is None and _assets is not None:
        table = _assets.read_scenario_city_init_table(scenario_id)
        if table is not None:
            expected = GBA_CITY_RUNTIME_COUNT * GBA_CITY_RUNTIME_STRIDE
            if len(table) < expected:
                raise ValueError("extracted scenario city init table is truncated")
            return bytes(table[:expected])
    if rom is None:
        rom = load_gba_rom_bytes()
    return b"".join(
        extract_gba_scenario_city_init_record(int(scenario_id), city_id, rom=rom)
        for city_id in range(GBA_CITY_RUNTIME_COUNT)
    )


def decode_gba_scenario_city_init_record(record: bytes | bytearray) -> dict[str, int | tuple[int, ...] | bytes]:
    """Alias for city-runtime decoding; the scenario city block uses the same stride."""
    return decode_gba_city_runtime_record(record)


__all__ = [
    "GBA_CITY_RUNTIME_STRIDE",
    "GBA_CITY_RUNTIME_COUNT",
    "GBA_SCENARIO_CITY_INIT_TABLE_OFFSET",
    "GBA_SCENARIO_CITY_INIT_STRIDE",
    "candidate_gba_rom_paths",
    "load_gba_rom_bytes",
    "decode_gba_city_runtime_record",
    "extract_gba_scenario_city_init_record",
    "extract_gba_scenario_city_init_table",
    "decode_gba_scenario_city_init_record",
]


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_runtime"))
