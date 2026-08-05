"""Byte-oriented GBA runtime helpers for Sangokushi IV.

The project already models many gameplay values as Python attributes.  This
module adds a deliberately lower-level surface: pack, unpack and diff the known
GBA city runtime record bytes directly.  It is meant for byte-to-byte alignment
work and for replacing high-level shells with decompiled record logic one field
at a time.

Grounded city layout used here:
- runtime city table base: 0x02018588
- city record stride:      0x5C
- city count:              43
- scenario city init table: file offset 0x0021CC84, 6 * 43 * 0x5C bytes

Unknown bytes are preserved when a caller supplies ``base_record`` or when the
City carries ``gba_runtime_raw_record``.  Known fields are then overlaid using
little-endian GBA storage semantics.  That makes the helper useful before the
entire record has been decompiled.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

try:  # Normal package import path.
    from .structures import (
        City,
        GameState,
        CityPolicyTask,
        CITY_POLICY_FARM,
        CITY_POLICY_DAM,
        CITY_POLICY_ECON,
        CITY_POLICY_TECH,
    )
except Exception:  # pragma: no cover - allows running this file in isolation.
    City = object  # type: ignore[assignment]
    GameState = object  # type: ignore[assignment]
    CityPolicyTask = None  # type: ignore[assignment]
    CITY_POLICY_FARM = 0
    CITY_POLICY_DAM = 1
    CITY_POLICY_ECON = 2
    CITY_POLICY_TECH = 3

try:
    from . import gba_assets as _assets
except Exception:
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore


GBA_ROM_BASE = 0x08000000
GBA_ROM_SIZE = 0x00800000

GBA_CITY_RUNTIME_BASE = 0x02018588
GBA_CITY_RUNTIME_STRIDE = 0x5C
GBA_CITY_RUNTIME_COUNT = 43

GBA_SCENARIO_COUNT = 6
GBA_SCENARIO_CITY_INIT_TABLE_OFFSET = 0x0021CC84
GBA_SCENARIO_CITY_INIT_STRIDE = GBA_CITY_RUNTIME_STRIDE

GBA_CITY_POLICY_KINDS = (
    CITY_POLICY_FARM,
    CITY_POLICY_DAM,
    CITY_POLICY_ECON,
    CITY_POLICY_TECH,
)

GBA_U16_SENTINEL = 0xFFFF
GBA_U8_SENTINEL = 0xFF
GBA_CITY_DELEGATE_ACTIVE_BIT_56 = 0x0800
GBA_CITY_DELEGATE_MODE_MASK_58 = 0xC000
GBA_CITY_DELEGATE_MODE_SHIFT_58 = 14


@dataclass(frozen=True)
class GbaRuntimeField:
    offset: int
    size: int
    name: str
    note: str = ""


@dataclass(frozen=True)
class GbaByteDiff:
    offset: int
    expected: int
    actual: int
    field: str = ""

    def format(self) -> str:
        label = f" {self.field}" if self.field else ""
        return f"+0x{self.offset:02X}{label}: expected 0x{self.expected:02X}, actual 0x{self.actual:02X}"


GBA_CITY_RUNTIME_FIELDS: tuple[GbaRuntimeField, ...] = (
    GbaRuntimeField(0x00, 1, "next_owned_city_id_u8"),
    GbaRuntimeField(0x02, 2, "head_owned_officer_id_u16"),
    GbaRuntimeField(0x04, 2, "head_slot5_ff_officer_id_u16"),
    GbaRuntimeField(0x06, 2, "head_slot6_ff_officer_id_u16"),
    GbaRuntimeField(0x08, 2, "head_captive_officer_id_u16"),
    GbaRuntimeField(0x0A, 1, "frontier_tribe_slot_link_id"),
    GbaRuntimeField(0x0C, 2, "city_military_advisor_cache_id"),
    GbaRuntimeField(0x0E, 2, "city_civil_officer_cache_id"),
    GbaRuntimeField(0x10, 2, "population_100"),
    GbaRuntimeField(0x12, 2, "gold"),
    GbaRuntimeField(0x14, 2, "food"),
    GbaRuntimeField(0x16, 2, "soldiers_100"),
    GbaRuntimeField(0x18, 1, "owner_force_slot"),
    GbaRuntimeField(0x19, 1, "development"),
    GbaRuntimeField(0x1A, 1, "flood_control"),
    GbaRuntimeField(0x1B, 1, "commerce"),
    GbaRuntimeField(0x1C, 1, "tech"),
    GbaRuntimeField(0x1D, 1, "city_class"),
    GbaRuntimeField(0x1E, 1, "people_loyalty"),
    GbaRuntimeField(0x1F, 1, "toboku"),
    GbaRuntimeField(0x20, 1, "sanzoku"),
    GbaRuntimeField(0x22, 2, "crossbows"),
    GbaRuntimeField(0x24, 2, "strong_crossbows"),
    GbaRuntimeField(0x26, 2, "horses"),
    GbaRuntimeField(0x28, 2, "auto_crossbows"),
    GbaRuntimeField(0x2A, 1, "catapults"),
    GbaRuntimeField(0x2B, 1, "battering_rams"),
    GbaRuntimeField(0x2C, 1, "rice_sell_rate"),
    GbaRuntimeField(0x2D, 1, "rice_buy_rate"),
    GbaRuntimeField(0x2E, 1, "xbow_price"),
    GbaRuntimeField(0x2F, 1, "strong_xbow_price"),
    GbaRuntimeField(0x30, 1, "horse_price"),
    GbaRuntimeField(0x32, 2, "policy_invest_farm"),
    GbaRuntimeField(0x34, 2, "policy_invest_dam"),
    GbaRuntimeField(0x36, 2, "policy_invest_econ"),
    GbaRuntimeField(0x38, 2, "policy_invest_tech"),
    GbaRuntimeField(0x3A, 16, "policy_officer_table_4x2_u16"),
    GbaRuntimeField(0x4A, 2, "manufacture_count"),
    GbaRuntimeField(0x4C, 2, "rice_sell_quota"),
    GbaRuntimeField(0x4E, 2, "rice_buy_quota"),
    GbaRuntimeField(0x50, 2, "horse_quota"),
    GbaRuntimeField(0x52, 2, "xbow_quota"),
    GbaRuntimeField(0x54, 2, "strong_xbow_quota"),
    GbaRuntimeField(0x56, 2, "merchant_bits / delegate_active_bit_0x0800"),
    GbaRuntimeField(0x58, 2, "runtime_flags_58 / delegate_mode_bits_14_15"),
    GbaRuntimeField(0x5A, 2, "tail_5a_unknown_or_preserved"),
)

_FIELD_BY_OFFSET = {field.offset: field for field in GBA_CITY_RUNTIME_FIELDS}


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
    raise FileNotFoundError("Sangokushi (Japan).gba not found")


def _u8(value: int) -> int:
    return max(0, int(value)) & 0xFF


def _u16(value: int) -> int:
    return max(0, int(value)) & 0xFFFF


def _slot_u8(value: int) -> int:
    value = int(value)
    return GBA_U8_SENTINEL if value < 0 else value & 0xFF


def _slot_u16(value: int) -> int:
    value = int(value)
    return GBA_U16_SENTINEL if value < 0 else value & 0xFFFF


def _gba_delegate_overlay(city: City, merchant_bits: int, runtime_flags_58: int) -> tuple[int, int, int, int]:
    """Return (merchant_bits, runtime58, delegate_type, delegate_mode)."""
    m = int(merchant_bits) & 0xFFFF
    r = int(runtime_flags_58) & 0xFFFF
    delegate_type = 1 if int(getattr(city, 'delegate_type', 0)) else 0
    raw_mode = int(getattr(city, 'gba_delegate_mode', delegate_type)) & 0x03
    if delegate_type:
        if raw_mode == 0:
            raw_mode = 1
        m |= GBA_CITY_DELEGATE_ACTIVE_BIT_56
        r = (r & (~GBA_CITY_DELEGATE_MODE_MASK_58 & 0xFFFF)) | ((raw_mode << GBA_CITY_DELEGATE_MODE_SHIFT_58) & GBA_CITY_DELEGATE_MODE_MASK_58)
    else:
        raw_mode = 0
        m &= (~GBA_CITY_DELEGATE_ACTIVE_BIT_56) & 0xFFFF
        r &= (~GBA_CITY_DELEGATE_MODE_MASK_58) & 0xFFFF
    return m & 0xFFFF, r & 0xFFFF, delegate_type, raw_mode


def _gba_delegate_decode(merchant_bits: int, runtime_flags_58: int) -> tuple[int, int]:
    active = bool(int(merchant_bits) & GBA_CITY_DELEGATE_ACTIVE_BIT_56)
    mode = (int(runtime_flags_58) & GBA_CITY_DELEGATE_MODE_MASK_58) >> GBA_CITY_DELEGATE_MODE_SHIFT_58
    return (1 if active else 0, int(mode) & 0x03)


def _read_u8(buf: bytes | bytearray, off: int) -> int:
    return int(buf[int(off)]) & 0xFF


def _read_u16(buf: bytes | bytearray, off: int) -> int:
    off = int(off)
    return int(buf[off]) | (int(buf[off + 1]) << 8)


def _write_u8(buf: bytearray, off: int, value: int) -> None:
    buf[int(off)] = _u8(value)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    value = _u16(value)
    off = int(off)
    buf[off] = value & 0xFF
    buf[off + 1] = (value >> 8) & 0xFF


def _empty_city_runtime_record() -> bytearray:
    rec = bytearray(GBA_CITY_RUNTIME_STRIDE)
    _write_u8(rec, 0x00, GBA_U8_SENTINEL)
    for off in (0x02, 0x04, 0x06, 0x08, 0x0C, 0x0E):
        _write_u16(rec, off, GBA_U16_SENTINEL)
    _write_u8(rec, 0x0A, GBA_U8_SENTINEL)
    for off in range(0x3A, 0x4A, 2):
        _write_u16(rec, off, GBA_U16_SENTINEL)
    return rec


def _base_record_for_city(city: City, base_record: bytes | bytearray | None = None) -> bytearray:
    if base_record is None:
        raw = getattr(city, "gba_runtime_raw_record", b"") if city is not None else b""
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b""
        if isinstance(raw, (bytes, bytearray)) and len(raw) >= GBA_CITY_RUNTIME_STRIDE:
            base_record = raw[:GBA_CITY_RUNTIME_STRIDE]
    if base_record is not None:
        if len(base_record) < GBA_CITY_RUNTIME_STRIDE:
            raise ValueError(f"base_record must be at least 0x5C bytes, got {len(base_record)}")
        return bytearray(base_record[:GBA_CITY_RUNTIME_STRIDE])
    return _empty_city_runtime_record()


def _state_get_force(state: GameState | None, force_id: int):
    if state is None or int(force_id) < 0:
        return None
    getter = getattr(state, "get_force", None)
    if callable(getter):
        return getter(int(force_id))
    for force in getattr(state, "forces", []) or []:
        if int(getattr(force, "id", -1)) == int(force_id):
            return force
    return None


def _state_get_officer(state: GameState | None, officer_id: int):
    if state is None or int(officer_id) < 0:
        return None
    getter = getattr(state, "get_officer", None)
    if callable(getter):
        return getter(int(officer_id))
    for officer in getattr(state, "officers", []) or []:
        if int(getattr(officer, "id", -1)) == int(officer_id):
            return officer
    return None


def _next_owned_city_id(city: City, state: GameState | None) -> int:
    explicit = int(getattr(city, "next_owned_city_id", -1))
    if explicit >= 0:
        return explicit & 0xFF
    force = _state_get_force(state, int(getattr(city, "force_id", -1)))
    if force is None:
        return GBA_U8_SENTINEL
    city_ids = [int(cid) for cid in list(getattr(force, "cities", []) or [])]
    try:
        idx = city_ids.index(int(getattr(city, "id", -1)))
    except ValueError:
        return GBA_U8_SENTINEL
    if idx + 1 >= len(city_ids):
        return GBA_U8_SENTINEL
    return city_ids[idx + 1] & 0xFF


def _resident_head_officer_id(city: City, state: GameState | None) -> int:
    explicit = int(getattr(city, "head_owned_officer_id", -1))
    if explicit >= 0:
        return explicit & 0xFFFF
    owner = int(getattr(city, "force_id", -1))
    for oid in list(getattr(city, "stationed_officers", []) or []):
        off = _state_get_officer(state, int(oid))
        if off is None:
            if state is None:
                return int(oid) & 0xFFFF
            continue
        if bool(getattr(off, "is_alive", True)) and int(getattr(off, "city_id", -1)) == int(getattr(city, "id", -2)):
            if owner < 0 or int(getattr(off, "force_id", -1)) == owner:
                return int(oid) & 0xFFFF
    return GBA_U16_SENTINEL


def _policy_tasks_by_kind(city: City) -> dict[int, object]:
    out: dict[int, object] = {}
    for task in list(getattr(city, "policy_tasks", []) or []):
        try:
            out[int(getattr(task, "kind"))] = task
        except Exception:
            continue
    return out


def _policy_task_officers(task: object | None) -> tuple[int, int]:
    if task is None:
        return (GBA_U16_SENTINEL, GBA_U16_SENTINEL)
    try:
        ids = list(task.officer_ids())
    except Exception:
        ids = [int(getattr(task, "officer1_id", -1)), int(getattr(task, "officer2_id", -1))]
    clean = [_slot_u16(int(oid)) for oid in ids if int(oid) >= 0]
    while len(clean) < 2:
        clean.append(GBA_U16_SENTINEL)
    return (clean[0], clean[1])


def pack_gba_city_runtime_record(
    city: City,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> bytes:
    """Pack one Python City into the known GBA 0x5C-byte runtime record.

    Unknown / not-yet-modeled offsets are preserved from ``base_record`` or the
    city's ``gba_runtime_raw_record``.  Known offsets are overwritten.
    """
    rec = _base_record_for_city(city, base_record)

    _write_u8(rec, 0x00, _next_owned_city_id(city, state))
    _write_u16(rec, 0x02, _resident_head_officer_id(city, state))
    _write_u16(rec, 0x04, _slot_u16(getattr(city, "head_slot5_ff_officer_id", -1)))
    _write_u16(rec, 0x06, _slot_u16(getattr(city, "head_slot6_ff_officer_id", -1)))
    _write_u16(rec, 0x08, _slot_u16(getattr(city, "head_captive_officer_id", -1)))
    _write_u8(rec, 0x0A, _slot_u8(getattr(city, "frontier_tribe_slot_link_id", -1)))
    _write_u16(rec, 0x0C, _slot_u16(getattr(city, "city_military_advisor_cache_id", -1)))
    _write_u16(rec, 0x0E, _slot_u16(getattr(city, "city_civil_officer_cache_id", -1)))

    _write_u16(rec, 0x10, getattr(city, "population", 0))
    _write_u16(rec, 0x12, getattr(city, "gold", 0))
    _write_u16(rec, 0x14, getattr(city, "food", 0))
    _write_u16(rec, 0x16, getattr(city, "draft_pool", 0))
    _write_u8(rec, 0x18, _slot_u8(getattr(city, "force_id", -1)))
    _write_u8(rec, 0x19, getattr(city, "development", 0))
    _write_u8(rec, 0x1A, getattr(city, "flood_control", 0))
    _write_u8(rec, 0x1B, getattr(city, "commerce", 0))
    _write_u8(rec, 0x1C, getattr(city, "tech", 0))
    _write_u8(rec, 0x1D, getattr(city, "city_class", 0))
    _write_u8(rec, 0x1E, getattr(city, "loyalty_people", 0))
    _write_u8(rec, 0x1F, getattr(city, "toboku", getattr(city, "toboku", 0)))
    _write_u8(rec, 0x20, getattr(city, "sanzoku", getattr(city, "sanzoku", 0)))

    _write_u16(rec, 0x22, getattr(city, "crossbows", 0))
    _write_u16(rec, 0x24, getattr(city, "strong_crossbows", 0))
    _write_u16(rec, 0x26, getattr(city, "horses", 0))
    _write_u16(rec, 0x28, getattr(city, "auto_crossbows", 0))
    _write_u8(rec, 0x2A, getattr(city, "catapults", 0))
    _write_u8(rec, 0x2B, getattr(city, "battering_rams", 0))

    _write_u8(rec, 0x2C, getattr(city, "rice_sell_rate", 0))
    _write_u8(rec, 0x2D, getattr(city, "rice_buy_rate", 0))
    _write_u8(rec, 0x2E, getattr(city, "xbow_price", 0))
    _write_u8(rec, 0x2F, getattr(city, "strong_xbow_price", 0))
    _write_u8(rec, 0x30, getattr(city, "horse_price", 0))

    tasks = _policy_tasks_by_kind(city)
    for idx, kind in enumerate(GBA_CITY_POLICY_KINDS):
        task = tasks.get(int(kind))
        investment = int(getattr(task, "investment", 0)) if task is not None else 0
        _write_u16(rec, 0x32 + idx * 2, investment)
        o1, o2 = _policy_task_officers(task)
        _write_u16(rec, 0x3A + idx * 4, o1)
        _write_u16(rec, 0x3C + idx * 4, o2)

    _write_u16(rec, 0x4A, getattr(city, "manufacture_count", 0))
    _write_u16(rec, 0x4C, getattr(city, "rice_sell_quota", 0))
    _write_u16(rec, 0x4E, getattr(city, "rice_buy_quota", 0))
    _write_u16(rec, 0x50, getattr(city, "horse_quota", 0))
    _write_u16(rec, 0x52, getattr(city, "xbow_quota", 0))
    _write_u16(rec, 0x54, getattr(city, "strong_xbow_quota", 0))
    merchant_bits, runtime_flags_58, delegate_type, delegate_mode = _gba_delegate_overlay(
        city, getattr(city, "merchant_bits", 0), getattr(city, "runtime_flags_58", 0)
    )
    try:
        city.delegate_type = delegate_type
        city.gba_delegate_mode = delegate_mode
        city.merchant_bits = merchant_bits
        city.runtime_flags_58 = runtime_flags_58
    except Exception:
        pass
    _write_u16(rec, 0x56, merchant_bits)
    _write_u16(rec, 0x58, runtime_flags_58)
    if hasattr(city, "gba_runtime_tail_5a"):
        _write_u16(rec, 0x5A, getattr(city, "gba_runtime_tail_5a", 0))

    return bytes(rec)


def pack_gba_city_runtime_table(state: GameState, *, base_table: bytes | bytearray | None = None) -> bytes:
    """Pack all 43 city runtime records in city-id order."""
    records: list[bytes] = []
    for city_id in range(GBA_CITY_RUNTIME_COUNT):
        getter = getattr(state, "get_city", None)
        city = getter(city_id) if callable(getter) else None
        if city is None:
            for candidate in getattr(state, "cities", []) or []:
                if int(getattr(candidate, "id", -1)) == city_id:
                    city = candidate
                    break
        if city is None:
            records.append(bytes(_empty_city_runtime_record()))
            continue
        base = None
        if base_table is not None:
            start = city_id * GBA_CITY_RUNTIME_STRIDE
            end = start + GBA_CITY_RUNTIME_STRIDE
            if len(base_table) >= end:
                base = base_table[start:end]
        records.append(pack_gba_city_runtime_record(city, state, base_record=base))
    return b"".join(records)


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
        "frontier_tribe_slot_link_id": _read_u8(rec, 0x0A),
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


def _decode_slot_u8(value: int) -> int:
    value = int(value) & 0xFF
    return -1 if value == GBA_U8_SENTINEL else value


def _decode_slot_u16(value: int) -> int:
    value = int(value) & 0xFFFF
    return -1 if value == GBA_U16_SENTINEL else value


def hydrate_city_from_gba_runtime_record(city: City, record: bytes | bytearray) -> City:
    """Overlay one GBA city runtime record onto an existing Python City."""
    d = decode_gba_city_runtime_record(record)
    city.gba_runtime_raw_record = bytes(d["raw"])  # type: ignore[index]
    city.next_owned_city_id = _decode_slot_u8(int(d["next_owned_city_id"]))
    city.head_owned_officer_id = _decode_slot_u16(int(d["head_owned_officer_id"]))
    city.head_slot5_ff_officer_id = _decode_slot_u16(int(d["head_slot5_ff_officer_id"]))
    city.head_slot6_ff_officer_id = _decode_slot_u16(int(d["head_slot6_ff_officer_id"]))
    city.head_captive_officer_id = _decode_slot_u16(int(d["head_captive_officer_id"]))
    city.frontier_tribe_slot_link_id = _decode_slot_u8(int(d["frontier_tribe_slot_link_id"]))
    city.city_military_advisor_cache_id = _decode_slot_u16(int(d["city_military_advisor_cache_id"]))
    city.city_civil_officer_cache_id = _decode_slot_u16(int(d["city_civil_officer_cache_id"]))

    city.population = int(d["population"])
    city.gold = int(d["gold"])
    city.food = int(d["food"])
    city.draft_pool = int(d["draft_pool"])
    city.force_id = _decode_slot_u8(int(d["force_id"]))
    city.development = int(d["development"])
    city.flood_control = int(d["flood_control"])
    city.commerce = int(d["commerce"])
    city.tech = int(d["tech"])
    city.city_class = int(d["city_class"])
    city.loyalty_people = int(d["loyalty_people"])
    city.toboku = int(d["toboku"])
    city.sanzoku = int(d["sanzoku"])
    city.crossbows = int(d["crossbows"])
    city.strong_crossbows = int(d["strong_crossbows"])
    city.horses = int(d["horses"])
    city.auto_crossbows = int(d["auto_crossbows"])
    city.catapults = int(d["catapults"])
    city.battering_rams = int(d["battering_rams"])
    city.rice_sell_rate = int(d["rice_sell_rate"])
    city.rice_buy_rate = int(d["rice_buy_rate"])
    city.xbow_price = int(d["xbow_price"])
    city.strong_xbow_price = int(d["strong_xbow_price"])
    city.horse_price = int(d["horse_price"])
    city.manufacture_count = int(d["manufacture_count"])
    city.rice_sell_quota = int(d["rice_sell_quota"])
    city.rice_buy_quota = int(d["rice_buy_quota"])
    city.horse_quota = int(d["horse_quota"])
    city.xbow_quota = int(d["xbow_quota"])
    city.strong_xbow_quota = int(d["strong_xbow_quota"])
    city.merchant_bits = int(d["merchant_bits"])
    city.runtime_flags_58 = int(d["runtime_flags_58"])
    city.delegate_type = int(d.get("delegate_type", 0))
    city.gba_delegate_mode = int(d.get("gba_delegate_mode", 0))
    city.gba_runtime_tail_5a = int(d["gba_runtime_tail_5a"])

    if CityPolicyTask is not None:
        investments = tuple(int(v) for v in d["policy_investment"])  # type: ignore[index]
        officer_pairs = tuple(d["policy_officers"])  # type: ignore[index]
        tasks = []
        for idx, kind in enumerate(GBA_CITY_POLICY_KINDS):
            o1, o2 = officer_pairs[idx]
            tasks.append(
                CityPolicyTask(
                    kind=int(kind),
                    investment=investments[idx],
                    officer1_id=_decode_slot_u16(int(o1)),
                    officer2_id=_decode_slot_u16(int(o2)),
                )
            )
        city.policy_tasks = tasks
    return city


def diff_gba_city_runtime_record(
    city: City,
    expected_record: bytes | bytearray,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> list[GbaByteDiff]:
    """Compare a packed Python City against an expected GBA runtime record."""
    if len(expected_record) < GBA_CITY_RUNTIME_STRIDE:
        raise ValueError(f"expected_record must be at least 0x5C bytes, got {len(expected_record)}")
    actual = pack_gba_city_runtime_record(city, state, base_record=base_record)
    expected = bytes(expected_record[:GBA_CITY_RUNTIME_STRIDE])
    diffs: list[GbaByteDiff] = []
    for off, (exp, got) in enumerate(zip(expected, actual)):
        if exp == got:
            continue
        field = ""
        for spec in GBA_CITY_RUNTIME_FIELDS:
            if spec.offset <= off < spec.offset + spec.size:
                field = spec.name
                break
        diffs.append(GbaByteDiff(offset=off, expected=exp, actual=got, field=field))
    return diffs


def format_gba_city_runtime_diffs(diffs: Sequence[GbaByteDiff], *, limit: int = 32) -> list[str]:
    """Format byte diffs with a bounded output size."""
    lines = [d.format() for d in list(diffs)[: max(0, int(limit))]]
    if len(diffs) > limit:
        lines.append(f"... {len(diffs) - limit} more byte diffs")
    return lines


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


@dataclass(frozen=True)
class GbaScenarioRuntimeTables:
    scenario_id: int
    city_table: bytes
    force_table: bytes


@dataclass(frozen=True)
class GbaScenarioRuntimeDiff:
    section: str
    index: int
    offset: int
    expected: int
    actual: int
    field: str = ""

    def format(self) -> str:
        label = f" {self.field}" if self.field else ""
        return f"{self.section} {self.index:02d} +0x{self.offset:02X}{label}: expected 0x{self.expected:02X}, actual 0x{self.actual:02X}"


def _force_runtime_module():
    try:
        from . import gba_force_runtime as mod  # type: ignore
    except Exception:
        import gba_force_runtime as mod  # type: ignore
    return mod


def extract_gba_scenario_runtime_tables(scenario_id: int, *, rom: bytes | None = None) -> GbaScenarioRuntimeTables:
    """Extract one scenario's city and force/special-slot init runtime tables."""
    if rom is None and _assets is not None and _assets.extracted_assets_available():
        force_rt = _force_runtime_module()
        return GbaScenarioRuntimeTables(
            scenario_id=int(scenario_id),
            city_table=extract_gba_scenario_city_init_table(int(scenario_id), rom=None),
            force_table=force_rt.extract_gba_scenario_force_init_table(int(scenario_id), rom=None),
        )
    if rom is None:
        rom = load_gba_rom_bytes()
    force_rt = _force_runtime_module()
    return GbaScenarioRuntimeTables(
        scenario_id=int(scenario_id),
        city_table=extract_gba_scenario_city_init_table(int(scenario_id), rom=rom),
        force_table=force_rt.extract_gba_scenario_force_init_table(int(scenario_id), rom=rom),
    )


def hydrate_state_from_gba_scenario_init(state: GameState, scenario_id: int, *, rom: bytes | None = None) -> GameState:
    """Hydrate city and force runtime mirrors from GBA scenario init tables."""
    tables = extract_gba_scenario_runtime_tables(int(scenario_id), rom=rom)
    for city in list(getattr(state, 'cities', []) or []):
        cid = int(getattr(city, 'id', -1))
        if 0 <= cid < GBA_CITY_RUNTIME_COUNT:
            start = cid * GBA_CITY_RUNTIME_STRIDE
            hydrate_city_from_gba_runtime_record(city, tables.city_table[start:start + GBA_CITY_RUNTIME_STRIDE])
    _force_runtime_module().hydrate_state_forces_from_gba_force_runtime_table(state, tables.force_table)
    return state


def diff_state_against_gba_scenario_init(state: GameState, scenario_id: int, *, rom: bytes | None = None) -> list[GbaScenarioRuntimeDiff]:
    """Diff modeled city and force bytes against one scenario's init tables."""
    tables = extract_gba_scenario_runtime_tables(int(scenario_id), rom=rom)
    out: list[GbaScenarioRuntimeDiff] = []
    for city in list(getattr(state, 'cities', []) or []):
        cid = int(getattr(city, 'id', -1))
        if not 0 <= cid < GBA_CITY_RUNTIME_COUNT:
            continue
        start = cid * GBA_CITY_RUNTIME_STRIDE
        rec = tables.city_table[start:start + GBA_CITY_RUNTIME_STRIDE]
        for d in diff_gba_city_runtime_record(city, rec, state, base_record=rec):
            out.append(GbaScenarioRuntimeDiff('city', cid, d.offset, d.expected, d.actual, d.field))
    force_rt = _force_runtime_module()
    for d in force_rt.diff_gba_force_runtime_table(state, tables.force_table, base_table=tables.force_table):
        out.append(GbaScenarioRuntimeDiff('force', int(getattr(d, 'force_id', -1)), int(getattr(d, 'offset', 0)), int(getattr(d, 'expected', 0)), int(getattr(d, 'actual', 0)), str(getattr(d, 'field', ''))))
    return out


def format_gba_scenario_runtime_diffs(diffs: Sequence[GbaScenarioRuntimeDiff], *, limit: int = 64) -> list[str]:
    rows = [d.format() for d in list(diffs)[: max(0, int(limit))]]
    if len(diffs) > len(rows):
        rows.append(f"... {len(diffs) - len(rows)} more scenario runtime diff(s)")
    if not rows:
        rows.append("scenario runtime modeled fields: byte-exact match")
    return rows


__all__ = [
    "GBA_CITY_RUNTIME_BASE",
    "GBA_CITY_RUNTIME_STRIDE",
    "GBA_CITY_RUNTIME_COUNT",
    "GBA_SCENARIO_CITY_INIT_TABLE_OFFSET",
    "GBA_SCENARIO_CITY_INIT_STRIDE",
    "GBA_CITY_RUNTIME_FIELDS",
    "GbaRuntimeField",
    "GbaByteDiff",
    "candidate_gba_rom_paths",
    "load_gba_rom_bytes",
    "pack_gba_city_runtime_record",
    "pack_gba_city_runtime_table",
    "decode_gba_city_runtime_record",
    "hydrate_city_from_gba_runtime_record",
    "diff_gba_city_runtime_record",
    "format_gba_city_runtime_diffs",
    "extract_gba_scenario_city_init_record",
    "extract_gba_scenario_city_init_table",
    "decode_gba_scenario_city_init_record",
    "format_gba_scenario_runtime_diffs",
    "diff_state_against_gba_scenario_init",
    "hydrate_state_from_gba_scenario_init",
    "extract_gba_scenario_runtime_tables",
    "GbaScenarioRuntimeDiff",
    "GbaScenarioRuntimeTables",
]
