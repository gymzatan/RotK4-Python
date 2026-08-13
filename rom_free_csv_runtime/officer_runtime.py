"""Byte-oriented GBA officer runtime helpers for Sangokushi IV.

This module is the officer-side companion to ``gba_runtime.py``.  It models the
known byte layouts for the two GBA officer runtime tables so Python state can be
packed, hydrated and diffed against ROM/emulator memory dumps without inventing
missing high-level behavior.

Grounded layouts used here:
- runtime-A base: 0x02013A88, stride 0x14, valid officer ids 1..400
- runtime-B id=1 contiguous-table base: 0x020159C8, stride 0x1C, same id domain

Only confirmed fields are overlaid.  Unknown bytes are preserved from a supplied
base record or from ``Officer.gba_runtime_[a|b]_raw_record`` when available.
This is intentional: exact decompilation work can shrink the unknown byte set
one field at a time without losing already captured raw records.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

try:  # Normal package import path.
    from .structures import Officer, City, Force, GameState
except Exception:  # pragma: no cover - allows running this file in isolation.
    Officer = object  # type: ignore[assignment]
    City = object  # type: ignore[assignment]
    Force = object  # type: ignore[assignment]
    GameState = object  # type: ignore[assignment]

if __package__:
    from . import assets as _assets
else:
    import assets as _assets  # type: ignore


GBA_OFFICER_RUNTIME_A_DUMMY0_BASE = 0x02013A74
GBA_OFFICER_RUNTIME_A_BASE = 0x02013A88  # id=1 record; dummy/id0 lives one stride earlier
GBA_OFFICER_RUNTIME_A_STRIDE = 0x14
GBA_OFFICER_RUNTIME_B_DUMMY0_BASE = 0x020159AC
GBA_OFFICER_RUNTIME_B_BASE = 0x020159C8  # id=1 record; dummy/id0 lives one stride earlier
GBA_OFFICER_RUNTIME_B_STRIDE = 0x1C

GBA_WRAM_BASE = 0x02000000

GBA_OFFICER_RUNTIME_ID_MIN = 1
GBA_OFFICER_RUNTIME_ID_MAX = 400
GBA_OFFICER_RUNTIME_COUNT = GBA_OFFICER_RUNTIME_ID_MAX - GBA_OFFICER_RUNTIME_ID_MIN + 1
GBA_OFFICER_RUNTIME_A_TABLE_SIZE = GBA_OFFICER_RUNTIME_COUNT * GBA_OFFICER_RUNTIME_A_STRIDE
GBA_OFFICER_RUNTIME_B_TABLE_SIZE = GBA_OFFICER_RUNTIME_COUNT * GBA_OFFICER_RUNTIME_B_STRIDE

GBA_SCENARIO_COUNT = 6
GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET = 0x0020D6B8
GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE = GBA_OFFICER_RUNTIME_A_TABLE_SIZE

GBA_U16_SENTINEL = 0xFFFF
GBA_U8_SENTINEL = 0xFF


@dataclass(frozen=True)
class GbaOfficerRuntimeField:
    table: str
    offset: int
    size: int
    name: str
    note: str = ""


@dataclass(frozen=True)
class GbaOfficerByteDiff:
    officer_id: int
    table: str
    offset: int
    expected: int
    actual: int
    field: str = ""

    def format(self) -> str:
        label = f" {self.field}" if self.field else ""
        return (
            f"officer {self.officer_id:03d} {self.table}+0x{self.offset:02X}{label}: "
            f"expected 0x{self.expected:02X}, actual 0x{self.actual:02X}"
        )


GBA_OFFICER_RUNTIME_A_FIELDS: tuple[GbaOfficerRuntimeField, ...] = (
    GbaOfficerRuntimeField("A", 0x00, 2, "next_officer_id_u16"),
    GbaOfficerRuntimeField("A", 0x08, 1, "loyalty_u8"),
    GbaOfficerRuntimeField("A", 0x0C, 4, "battle_capability_flags_u32"),
    GbaOfficerRuntimeField("A", 0x10, 2, "flag_office_word_u16"),
    GbaOfficerRuntimeField("A", 0x12, 2, "profile_index_u16"),
)

GBA_OFFICER_RUNTIME_B_FIELDS: tuple[GbaOfficerRuntimeField, ...] = (
    GbaOfficerRuntimeField("B", 0x03, 1, "status_b03_selectors_u8"),
    GbaOfficerRuntimeField("B", 0x04, 1, "timed_task_counter_u8"),
    GbaOfficerRuntimeField("B", 0x05, 1, "assigned_area_id_u8"),
    GbaOfficerRuntimeField("B", 0x06, 1, "city4_monthly_gain_side_effect_u8"),
    GbaOfficerRuntimeField("B", 0x07, 1, "battle_side_cost_u8"),
    GbaOfficerRuntimeField("B", 0x09, 1, "status_b09_lane_u8"),
    GbaOfficerRuntimeField("B", 0x0A, 1, "battle_runtime_x_u8"),
    GbaOfficerRuntimeField("B", 0x0B, 1, "battle_runtime_y_u8"),
    GbaOfficerRuntimeField("B", 0x0C, 2, "mode_next_officer_id_u16"),
    GbaOfficerRuntimeField("B", 0x0E, 2, "linked_next_officer_id_u16"),
    GbaOfficerRuntimeField("B", 0x10, 2, "linked_root_officer_id_u16"),
    GbaOfficerRuntimeField("B", 0x12, 2, "runtime_b12_u16"),
    GbaOfficerRuntimeField("B", 0x14, 1, "runtime_b14_u8"),
    GbaOfficerRuntimeField("B", 0x15, 1, "runtime_b15_u8"),
    GbaOfficerRuntimeField("B", 0x16, 1, "runtime_b16_readiness_u8"),
    GbaOfficerRuntimeField("B", 0x17, 1, "runtime_b17_wait_u8"),
    GbaOfficerRuntimeField("B", 0x18, 1, "runtime_b18_capability_u8"),
    GbaOfficerRuntimeField("B", 0x1A, 2, "runtime_flags1a_u16"),
)


# ---------------------------------------------------------------------------
# Fixed-width helpers
# ---------------------------------------------------------------------------

def _u8(value: int) -> int:
    return max(0, int(value)) & 0xFF


def _u16(value: int) -> int:
    return max(0, int(value)) & 0xFFFF


def _u32(value: int) -> int:
    return max(0, int(value)) & 0xFFFFFFFF


def _slot_u8(value: int) -> int:
    value = int(value)
    return GBA_U8_SENTINEL if value < 0 else value & 0xFF


def _slot_u16(value: int) -> int:
    value = int(value)
    return GBA_U16_SENTINEL if value < 0 else value & 0xFFFF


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


def _read_u32(buf: bytes | bytearray, off: int) -> int:
    off = int(off)
    return (
        int(buf[off])
        | (int(buf[off + 1]) << 8)
        | (int(buf[off + 2]) << 16)
        | (int(buf[off + 3]) << 24)
    )


def _write_u8(buf: bytearray, off: int, value: int) -> None:
    buf[int(off)] = _u8(value)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    value = _u16(value)
    off = int(off)
    buf[off] = value & 0xFF
    buf[off + 1] = (value >> 8) & 0xFF


def _write_u32(buf: bytearray, off: int, value: int) -> None:
    value = _u32(value)
    off = int(off)
    buf[off] = value & 0xFF
    buf[off + 1] = (value >> 8) & 0xFF
    buf[off + 2] = (value >> 16) & 0xFF
    buf[off + 3] = (value >> 24) & 0xFF


def _write_optional_u8(buf: bytearray, off: int, value: int) -> None:
    """Write a raw byte only when Python has a non-negative mirror value."""
    if int(value) >= 0:
        _write_u8(buf, off, value)


def _write_optional_u16(buf: bytearray, off: int, value: int) -> None:
    """Write a raw halfword only when Python has a non-negative mirror value."""
    if int(value) >= 0:
        _write_u16(buf, off, value)


def _empty_runtime_a_record() -> bytearray:
    rec = bytearray(GBA_OFFICER_RUNTIME_A_STRIDE)
    _write_u16(rec, 0x00, GBA_U16_SENTINEL)
    _write_u16(rec, 0x12, GBA_U16_SENTINEL)
    return rec


def _empty_runtime_b_record() -> bytearray:
    rec = bytearray(GBA_OFFICER_RUNTIME_B_STRIDE)
    _write_u8(rec, 0x03, 0xFF)
    _write_u8(rec, 0x05, GBA_U8_SENTINEL)
    _write_u8(rec, 0x09, GBA_U8_SENTINEL)
    for off in (0x0C, 0x0E, 0x12):
        _write_u16(rec, off, GBA_U16_SENTINEL)
    _write_u16(rec, 0x1A, GBA_U16_SENTINEL)
    return rec


def gba_officer_runtime_a_address(officer_id: int, *, first_id: int = GBA_OFFICER_RUNTIME_ID_MIN) -> int:
    """Runtime-A address for one GBA officer id.

    The default id domain is the documented 1..400 range.  Passing a different
    ``first_id`` is useful only for synthetic 0-based experiments.
    """
    return GBA_OFFICER_RUNTIME_A_BASE + (int(officer_id) - int(first_id)) * GBA_OFFICER_RUNTIME_A_STRIDE


def gba_officer_runtime_b_address(officer_id: int, *, first_id: int = GBA_OFFICER_RUNTIME_ID_MIN) -> int:
    """Runtime-B address for one GBA officer id."""
    return GBA_OFFICER_RUNTIME_B_BASE + (int(officer_id) - int(first_id)) * GBA_OFFICER_RUNTIME_B_STRIDE


def extract_gba_officer_runtime_a_record_from_wram(
    wram: bytes | bytearray,
    officer_id: int,
    *,
    wram_base: int = GBA_WRAM_BASE,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
) -> bytes:
    """Extract one runtime-A record from a WRAM dump.

    ``wram`` may be either a full dump rooted at 0x02000000 or any buffer whose
    ``wram_base`` is supplied explicitly.
    """
    start = gba_officer_runtime_a_address(officer_id, first_id=first_id) - int(wram_base)
    end = start + GBA_OFFICER_RUNTIME_A_STRIDE
    if start < 0 or end > len(wram):
        raise ValueError("WRAM buffer does not contain the requested runtime-A record")
    return bytes(wram[start:end])


def extract_gba_officer_runtime_b_record_from_wram(
    wram: bytes | bytearray,
    officer_id: int,
    *,
    wram_base: int = GBA_WRAM_BASE,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
) -> bytes:
    """Extract one runtime-B record from a WRAM dump."""
    start = gba_officer_runtime_b_address(officer_id, first_id=first_id) - int(wram_base)
    end = start + GBA_OFFICER_RUNTIME_B_STRIDE
    if start < 0 or end > len(wram):
        raise ValueError("WRAM buffer does not contain the requested runtime-B record")
    return bytes(wram[start:end])


def extract_gba_officer_runtime_a_table_from_wram(wram: bytes | bytearray, *, wram_base: int = GBA_WRAM_BASE) -> bytes:
    """Extract the documented 400-record runtime-A table from a WRAM dump."""
    start = GBA_OFFICER_RUNTIME_A_BASE - int(wram_base)
    end = start + GBA_OFFICER_RUNTIME_A_TABLE_SIZE
    if start < 0 or end > len(wram):
        raise ValueError("WRAM buffer does not contain the runtime-A table")
    return bytes(wram[start:end])


def extract_gba_officer_runtime_b_table_from_wram(wram: bytes | bytearray, *, wram_base: int = GBA_WRAM_BASE) -> bytes:
    """Extract the documented 400-record runtime-B table from a WRAM dump."""
    start = GBA_OFFICER_RUNTIME_B_BASE - int(wram_base)
    end = start + GBA_OFFICER_RUNTIME_B_TABLE_SIZE
    if start < 0 or end > len(wram):
        raise ValueError("WRAM buffer does not contain the runtime-B table")
    return bytes(wram[start:end])


def _raw_record(obj: object, attr: str, size: int) -> bytes:
    raw = getattr(obj, attr, b"") if obj is not None else b""
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b""
    if isinstance(raw, bytearray):
        raw = bytes(raw)
    if isinstance(raw, bytes) and len(raw) >= size:
        return raw[:size]
    return b""


def _base_record_for_officer_a(officer: Officer, base_record: bytes | bytearray | None = None) -> bytearray:
    if base_record is None:
        raw = _raw_record(officer, "gba_runtime_a_raw_record", GBA_OFFICER_RUNTIME_A_STRIDE)
        if raw:
            base_record = raw
    if base_record is not None:
        if len(base_record) < GBA_OFFICER_RUNTIME_A_STRIDE:
            raise ValueError(f"runtime-A base_record must be at least 0x14 bytes, got {len(base_record)}")
        return bytearray(base_record[:GBA_OFFICER_RUNTIME_A_STRIDE])
    return _empty_runtime_a_record()


def _base_record_for_officer_b(officer: Officer, base_record: bytes | bytearray | None = None) -> bytearray:
    if base_record is None:
        raw = _raw_record(officer, "gba_runtime_b_raw_record", GBA_OFFICER_RUNTIME_B_STRIDE)
        if raw:
            base_record = raw
    if base_record is not None:
        if len(base_record) < GBA_OFFICER_RUNTIME_B_STRIDE:
            raise ValueError(f"runtime-B base_record must be at least 0x1C bytes, got {len(base_record)}")
        return bytearray(base_record[:GBA_OFFICER_RUNTIME_B_STRIDE])
    return _empty_runtime_b_record()


# ---------------------------------------------------------------------------
# State/query helpers
# ---------------------------------------------------------------------------

def _state_get_city(state: GameState | None, city_id: int):
    if state is None or int(city_id) < 0:
        return None
    getter = getattr(state, "get_city", None)
    if callable(getter):
        return getter(int(city_id))
    for city in getattr(state, "cities", []) or []:
        if int(getattr(city, "id", -1)) == int(city_id):
            return city
    return None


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


def _chain_next_from_ids(ids: Iterable[int], officer_id: int) -> int:
    clean: list[int] = []
    seen: set[int] = set()
    for value in ids:
        oid = int(value)
        if oid < 0 or oid in seen:
            continue
        clean.append(oid)
        seen.add(oid)
    try:
        idx = clean.index(int(officer_id))
    except ValueError:
        return -1
    if idx + 1 >= len(clean):
        return -1
    return clean[idx + 1]


def _valid_resident_ids(state: GameState | None, city: City) -> list[int]:
    owner = int(getattr(city, "force_id", -1))
    out: list[int] = []
    seen: set[int] = set()
    for oid in list(getattr(city, "stationed_officers", []) or []):
        oid = int(oid)
        if oid in seen:
            continue
        off = _state_get_officer(state, oid)
        if off is None:
            if state is None:
                out.append(oid)
                seen.add(oid)
            continue
        if not bool(getattr(off, "is_alive", True)) or bool(getattr(off, "is_captured", False)):
            continue
        if int(getattr(off, "city_id", -1)) != int(getattr(city, "id", -2)):
            continue
        if owner >= 0 and int(getattr(off, "force_id", -1)) != owner:
            continue
        out.append(oid)
        seen.add(oid)
    return out


def _captive_ids_at_city(state: GameState | None, city_id: int) -> list[int]:
    if state is None:
        return []
    out: list[int] = []
    for off in getattr(state, "officers", []) or []:
        try:
            if bool(getattr(off, "is_captured", False)) and int(getattr(off, "city_id", -1)) == int(city_id):
                out.append(int(getattr(off, "id")))
        except Exception:
            continue
    out.sort()
    return out


def derive_gba_runtime_a_next_officer_id(officer: Officer, state: GameState | None = None) -> int:
    """Derive the runtime-A ``+0x00`` chain next pointer when no raw mirror exists.

    Priority:
    1. explicit ``officer.gba_runtime_a_next_officer_id``
    2. captured-officer overlay chain in the officer's city
    3. resident city chain from ``city.stationed_officers``
    4. force officer list
    5. sentinel ``0xFFFF``
    """
    explicit = int(getattr(officer, "gba_runtime_a_next_officer_id", -1))
    if explicit >= 0:
        return explicit & 0xFFFF

    oid = int(getattr(officer, "id", -1))
    city_id = int(getattr(officer, "city_id", -1))
    if city_id >= 0:
        city = _state_get_city(state, city_id)
        if bool(getattr(officer, "is_captured", False)):
            nxt = _chain_next_from_ids(_captive_ids_at_city(state, city_id), oid)
            if nxt >= 0:
                return nxt & 0xFFFF
        if city is not None:
            # GBA ruler disposal uses city +0x04/+0x06 as FF officer-chain heads.
            # These free/local officers are not part of the resident +0x02 chain,
            # but they still consume runtime-A +0x00 next pointers.
            try:
                low_nibble = int(getattr(officer, "item_flags", 0)) & 0x000F
            except Exception:
                low_nibble = 0
            if int(getattr(officer, "force_id", -1)) == -1 and low_nibble in (5, 6):
                ff_ids = []
                for cand in list(getattr(state, "officers", []) or []):
                    try:
                        if int(getattr(cand, "city_id", -1)) != city_id:
                            continue
                        if int(getattr(cand, "force_id", -1)) != -1:
                            continue
                        if (int(getattr(cand, "item_flags", 0)) & 0x000F) != low_nibble:
                            continue
                        if not bool(getattr(cand, "is_alive", True)) or bool(getattr(cand, "is_captured", False)):
                            continue
                        ff_ids.append(int(getattr(cand, "id", -1)))
                    except Exception:
                        continue
                ff_ids = sorted(set(v for v in ff_ids if v >= 0))
                nxt = _chain_next_from_ids(ff_ids, oid)
                if nxt >= 0:
                    return nxt & 0xFFFF
                if oid in ff_ids:
                    return GBA_U16_SENTINEL

            nxt = _chain_next_from_ids(_valid_resident_ids(state, city), oid)
            if nxt >= 0:
                return nxt & 0xFFFF
            # If the officer is the tail of a known city chain, encode sentinel.
            if oid in _valid_resident_ids(state, city):
                return GBA_U16_SENTINEL

    force = _state_get_force(state, int(getattr(officer, "force_id", -1)))
    if force is not None:
        nxt = _chain_next_from_ids(list(getattr(force, "officers", []) or []), oid)
        if nxt >= 0:
            return nxt & 0xFFFF
    return GBA_U16_SENTINEL


# ---------------------------------------------------------------------------
# Runtime-A pack / decode / hydrate / diff
# ---------------------------------------------------------------------------

def pack_gba_officer_runtime_a_record(
    officer: Officer,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> bytes:
    """Pack one officer into the known GBA runtime-A 0x14-byte record."""
    rec = _base_record_for_officer_a(officer, base_record)
    _write_u16(rec, 0x00, derive_gba_runtime_a_next_officer_id(officer, state))
    _write_u8(rec, 0x08, getattr(officer, "loyalty", 0))
    _write_u32(rec, 0x0C, getattr(officer, "gba_runtime_a_capability_flags", 0))
    _write_u16(rec, 0x10, getattr(officer, "item_flags", 0))
    profile_index = int(getattr(officer, "gba_profile_index", -1))
    if profile_index < 0:
        profile_index = int(getattr(officer, "id", -1))
    _write_u16(rec, 0x12, _slot_u16(profile_index))
    return bytes(rec)


def decode_gba_officer_runtime_a_record(record: bytes | bytearray) -> dict[str, int | bytes]:
    if len(record) < GBA_OFFICER_RUNTIME_A_STRIDE:
        raise ValueError(f"runtime-A record must be at least 0x14 bytes, got {len(record)}")
    rec = bytes(record[:GBA_OFFICER_RUNTIME_A_STRIDE])
    return {
        "raw": rec,
        "next_officer_id": _read_u16(rec, 0x00),
        "loyalty": _read_u8(rec, 0x08),
        "gba_runtime_a_capability_flags": _read_u32(rec, 0x0C),
        "item_flags": _read_u16(rec, 0x10),
        "gba_profile_index": _read_u16(rec, 0x12),
    }


def hydrate_officer_from_gba_runtime_a_record(officer: Officer, record: bytes | bytearray) -> Officer:
    d = decode_gba_officer_runtime_a_record(record)
    officer.gba_runtime_a_raw_record = bytes(d["raw"])  # type: ignore[index]
    officer.gba_runtime_a_next_officer_id = _decode_slot_u16(int(d["next_officer_id"]))
    officer.loyalty = int(d["loyalty"])
    officer.gba_runtime_a_capability_flags = int(d["gba_runtime_a_capability_flags"])
    officer.item_flags = int(d["item_flags"])
    officer.gba_profile_index = _decode_slot_u16(int(d["gba_profile_index"]))
    return officer


def diff_gba_officer_runtime_a_record(
    officer: Officer,
    expected_record: bytes | bytearray,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> list[GbaOfficerByteDiff]:
    if len(expected_record) < GBA_OFFICER_RUNTIME_A_STRIDE:
        raise ValueError(f"expected runtime-A record must be at least 0x14 bytes, got {len(expected_record)}")
    actual = pack_gba_officer_runtime_a_record(officer, state, base_record=base_record)
    expected = bytes(expected_record[:GBA_OFFICER_RUNTIME_A_STRIDE])
    return _byte_diffs(int(getattr(officer, "id", -1)), "A", expected, actual, GBA_OFFICER_RUNTIME_A_FIELDS)


# ---------------------------------------------------------------------------
# Runtime-B pack / decode / hydrate / diff
# ---------------------------------------------------------------------------

def pack_gba_officer_runtime_b_record(
    officer: Officer,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> bytes:
    """Pack one officer into the known GBA runtime-B 0x1C-byte record."""
    rec = _base_record_for_officer_b(officer, base_record)
    _write_u8(rec, 0x03, getattr(officer, "status_b03", 0xFF))
    _write_u8(rec, 0x04, getattr(officer, "status_b04", 0))
    _write_u8(rec, 0x05, _slot_u8(getattr(officer, "assigned_area_id", -1)))
    _write_u8(rec, 0x06, min(0xFA, int(getattr(officer, "city4_monthly_gain_side_effect", 0))))
    _write_u8(rec, 0x07, getattr(officer, "battle_side_cost_byte", 0))
    _write_u8(rec, 0x09, getattr(officer, "status_b09", 0xFF))
    _write_optional_u8(rec, 0x0A, getattr(officer, "battle_runtime_x", -1))
    _write_optional_u8(rec, 0x0B, getattr(officer, "battle_runtime_y", -1))
    _write_u16(rec, 0x0C, _slot_u16(getattr(officer, "battle_runtime_mode_next_officer_id", -1)))
    _write_u16(rec, 0x0E, _slot_u16(getattr(officer, "linked_next_officer_id", -1)))
    _write_optional_u16(rec, 0x10, getattr(officer, "linked_root_officer_id", -1))
    _write_optional_u16(rec, 0x12, getattr(officer, "battle_runtime_b12", -1))
    _write_optional_u8(rec, 0x14, getattr(officer, "battle_runtime_b14", -1))
    _write_optional_u8(rec, 0x15, getattr(officer, "battle_runtime_b15", -1))
    _write_u8(rec, 0x16, getattr(officer, "battle_runtime_b16", 0))
    _write_u8(rec, 0x17, getattr(officer, "battle_runtime_b17", 0))
    _write_u8(rec, 0x18, getattr(officer, "battle_runtime_b18", 0))
    _write_optional_u16(rec, 0x1A, getattr(officer, "battle_runtime_flags1a", -1))
    return bytes(rec)


def decode_gba_officer_runtime_b_record(record: bytes | bytearray) -> dict[str, int | bytes]:
    if len(record) < GBA_OFFICER_RUNTIME_B_STRIDE:
        raise ValueError(f"runtime-B record must be at least 0x1C bytes, got {len(record)}")
    rec = bytes(record[:GBA_OFFICER_RUNTIME_B_STRIDE])
    return {
        "raw": rec,
        "status_b03": _read_u8(rec, 0x03),
        "status_b04": _read_u8(rec, 0x04),
        "assigned_area_id": _read_u8(rec, 0x05),
        "city4_monthly_gain_side_effect": _read_u8(rec, 0x06),
        "battle_side_cost_byte": _read_u8(rec, 0x07),
        "status_b09": _read_u8(rec, 0x09),
        "battle_runtime_x": _read_u8(rec, 0x0A),
        "battle_runtime_y": _read_u8(rec, 0x0B),
        "battle_runtime_mode_next_officer_id": _read_u16(rec, 0x0C),
        "linked_next_officer_id": _read_u16(rec, 0x0E),
        "linked_root_officer_id": _read_u16(rec, 0x10),
        "battle_runtime_b12": _read_u16(rec, 0x12),
        "battle_runtime_b14": _read_u8(rec, 0x14),
        "battle_runtime_b15": _read_u8(rec, 0x15),
        "battle_runtime_b16": _read_u8(rec, 0x16),
        "battle_runtime_b17": _read_u8(rec, 0x17),
        "battle_runtime_b18": _read_u8(rec, 0x18),
        "battle_runtime_flags1a": _read_u16(rec, 0x1A),
    }


def hydrate_officer_from_gba_runtime_b_record(officer: Officer, record: bytes | bytearray) -> Officer:
    d = decode_gba_officer_runtime_b_record(record)
    officer.gba_runtime_b_raw_record = bytes(d["raw"])  # type: ignore[index]
    officer.status_b03 = int(d["status_b03"])
    officer.status_b04 = int(d["status_b04"])
    officer.assigned_area_id = _decode_slot_u8(int(d["assigned_area_id"]))
    officer.city4_monthly_gain_side_effect = int(d["city4_monthly_gain_side_effect"])
    officer.battle_side_cost_byte = int(d["battle_side_cost_byte"])
    officer.status_b09 = int(d["status_b09"])
    officer.battle_runtime_x = int(d["battle_runtime_x"])
    officer.battle_runtime_y = int(d["battle_runtime_y"])
    officer.battle_runtime_mode_next_officer_id = _decode_slot_u16(int(d["battle_runtime_mode_next_officer_id"]))
    officer.linked_next_officer_id = _decode_slot_u16(int(d["linked_next_officer_id"]))
    linked_root = int(d["linked_root_officer_id"])
    officer.linked_root_officer_id = -1 if linked_root in (0, 0xFFFF) else linked_root
    officer.battle_runtime_b12 = _decode_slot_u16(int(d["battle_runtime_b12"]))
    officer.battle_runtime_b14 = int(d["battle_runtime_b14"])
    officer.battle_runtime_b15 = int(d["battle_runtime_b15"])
    officer.battle_runtime_b16 = int(d["battle_runtime_b16"])
    officer.battle_runtime_b17 = int(d["battle_runtime_b17"])
    officer.battle_runtime_b18 = int(d["battle_runtime_b18"])
    officer.battle_runtime_flags1a = _decode_slot_u16(int(d["battle_runtime_flags1a"]))
    return officer


def diff_gba_officer_runtime_b_record(
    officer: Officer,
    expected_record: bytes | bytearray,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> list[GbaOfficerByteDiff]:
    if len(expected_record) < GBA_OFFICER_RUNTIME_B_STRIDE:
        raise ValueError(f"expected runtime-B record must be at least 0x1C bytes, got {len(expected_record)}")
    actual = pack_gba_officer_runtime_b_record(officer, state, base_record=base_record)
    expected = bytes(expected_record[:GBA_OFFICER_RUNTIME_B_STRIDE])
    return _byte_diffs(int(getattr(officer, "id", -1)), "B", expected, actual, GBA_OFFICER_RUNTIME_B_FIELDS)


# ---------------------------------------------------------------------------
# Table-level helpers
# ---------------------------------------------------------------------------

def _officers_by_id(state: GameState) -> dict[int, Officer]:
    return {
        int(getattr(officer, "id", -1)): officer
        for officer in list(getattr(state, "officers", []) or [])
        if int(getattr(officer, "id", -1)) >= 0
    }


def pack_gba_officer_runtime_a_table(
    state: GameState,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
    base_table: bytes | bytearray | None = None,
) -> bytes:
    """Pack runtime-A records for the GBA valid officer-id range.

    Defaults to ids ``1..400``, matching the documented GBA getter domain.  The
    ``first_id`` parameter is exposed for experiments with 0-based synthetic
    states without changing the exact default.
    """
    by_id = _officers_by_id(state)
    records: list[bytes] = []
    for offset, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        officer = by_id.get(oid)
        start = offset * GBA_OFFICER_RUNTIME_A_STRIDE
        base = None
        if base_table is not None and len(base_table) >= start + GBA_OFFICER_RUNTIME_A_STRIDE:
            base = base_table[start:start + GBA_OFFICER_RUNTIME_A_STRIDE]
        if officer is None:
            records.append(bytes(_empty_runtime_a_record() if base is None else bytearray(base)))
        else:
            records.append(pack_gba_officer_runtime_a_record(officer, state, base_record=base))
    return b"".join(records)


def pack_gba_officer_runtime_b_table(
    state: GameState,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
    base_table: bytes | bytearray | None = None,
) -> bytes:
    """Pack runtime-B records for the GBA valid officer-id range."""
    by_id = _officers_by_id(state)
    records: list[bytes] = []
    for offset, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        officer = by_id.get(oid)
        start = offset * GBA_OFFICER_RUNTIME_B_STRIDE
        base = None
        if base_table is not None and len(base_table) >= start + GBA_OFFICER_RUNTIME_B_STRIDE:
            base = base_table[start:start + GBA_OFFICER_RUNTIME_B_STRIDE]
        if officer is None:
            records.append(bytes(_empty_runtime_b_record() if base is None else bytearray(base)))
        else:
            records.append(pack_gba_officer_runtime_b_record(officer, state, base_record=base))
    return b"".join(records)


def _byte_diffs(
    officer_id: int,
    table: str,
    expected: bytes,
    actual: bytes,
    fields: Sequence[GbaOfficerRuntimeField],
) -> list[GbaOfficerByteDiff]:
    diffs: list[GbaOfficerByteDiff] = []
    for off, (exp, got) in enumerate(zip(expected, actual)):
        if exp == got:
            continue
        field = ""
        for spec in fields:
            if spec.offset <= off < spec.offset + spec.size:
                field = spec.name
                break
        diffs.append(GbaOfficerByteDiff(officer_id=officer_id, table=table, offset=off, expected=exp, actual=got, field=field))
    return diffs


def decode_gba_officer_runtime_a_table(
    raw_table: bytes | bytearray,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
) -> list[dict[str, int | bytes]]:
    raw = bytes(raw_table)
    need = int(count) * GBA_OFFICER_RUNTIME_A_STRIDE
    if len(raw) < need:
        raise ValueError(f"runtime-A table too short: need {need}, got {len(raw)}")
    out: list[dict[str, int | bytes]] = []
    for index, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        start = index * GBA_OFFICER_RUNTIME_A_STRIDE
        d = decode_gba_officer_runtime_a_record(raw[start:start + GBA_OFFICER_RUNTIME_A_STRIDE])
        d["officer_id"] = int(oid)
        out.append(d)
    return out


def decode_gba_officer_runtime_b_table(
    raw_table: bytes | bytearray,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
) -> list[dict[str, int | bytes]]:
    raw = bytes(raw_table)
    need = int(count) * GBA_OFFICER_RUNTIME_B_STRIDE
    if len(raw) < need:
        raise ValueError(f"runtime-B table too short: need {need}, got {len(raw)}")
    out: list[dict[str, int | bytes]] = []
    for index, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        start = index * GBA_OFFICER_RUNTIME_B_STRIDE
        d = decode_gba_officer_runtime_b_record(raw[start:start + GBA_OFFICER_RUNTIME_B_STRIDE])
        d["officer_id"] = int(oid)
        out.append(d)
    return out


def extract_gba_scenario_officer_runtime_a_record(
    scenario_id: int,
    officer_id: int,
    *,
    rom: bytes | None = None,
) -> bytes:
    scenario_id = int(scenario_id)
    officer_id = int(officer_id)
    if not 0 <= scenario_id < GBA_SCENARIO_COUNT:
        raise ValueError(f"scenario_id must be 0..{GBA_SCENARIO_COUNT - 1}, got {scenario_id}")
    if not GBA_OFFICER_RUNTIME_ID_MIN <= officer_id <= GBA_OFFICER_RUNTIME_ID_MAX:
        raise ValueError(f"officer_id must be {GBA_OFFICER_RUNTIME_ID_MIN}..{GBA_OFFICER_RUNTIME_ID_MAX}, got {officer_id}")
    if rom is None and _assets is not None:
        table = _assets.read_scenario_officer_runtime_a_table(scenario_id)
        if table is not None:
            start = (officer_id - GBA_OFFICER_RUNTIME_ID_MIN) * GBA_OFFICER_RUNTIME_A_STRIDE
            end = start + GBA_OFFICER_RUNTIME_A_STRIDE
            if len(table) < end:
                raise ValueError("extracted scenario officer runtime-A table is truncated")
            return bytes(table[start:end])
    if rom is None:
        raise FileNotFoundError("GBA ROM/officer runtime-A scenario table not available")
    start = (
        GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET
        + scenario_id * GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE
        + (officer_id - GBA_OFFICER_RUNTIME_ID_MIN) * GBA_OFFICER_RUNTIME_A_STRIDE
    )
    end = start + GBA_OFFICER_RUNTIME_A_STRIDE
    if end > len(rom):
        raise ValueError("ROM image is too small for requested scenario officer runtime-A record")
    return bytes(rom[start:end])


def extract_gba_scenario_officer_runtime_a_table(scenario_id: int, *, rom: bytes | None = None) -> bytes:
    scenario_id = int(scenario_id)
    if not 0 <= scenario_id < GBA_SCENARIO_COUNT:
        raise ValueError(f"scenario_id must be 0..{GBA_SCENARIO_COUNT - 1}, got {scenario_id}")
    if rom is None and _assets is not None:
        table = _assets.read_scenario_officer_runtime_a_table(scenario_id)
        if table is not None:
            if len(table) < GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE:
                raise ValueError("extracted scenario officer runtime-A table is truncated")
            return bytes(table[:GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE])
    if rom is None:
        raise FileNotFoundError("GBA ROM/officer runtime-A scenario table not available")
    start = GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET + scenario_id * GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE
    end = start + GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE
    if end > len(rom):
        raise ValueError("ROM image is too small for requested scenario officer runtime-A table")
    return bytes(rom[start:end])


def decode_gba_scenario_officer_runtime_a_record(record: bytes | bytearray) -> dict[str, int | bytes]:
    return decode_gba_officer_runtime_a_record(record)


def hydrate_state_officers_from_gba_runtime_tables(
    state: GameState,
    runtime_a_table: bytes | bytearray,
    runtime_b_table: bytes | bytearray,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
) -> GameState:
    by_id = _officers_by_id(state)
    raw_a = bytes(runtime_a_table)
    raw_b = bytes(runtime_b_table)
    for index, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        officer = by_id.get(int(oid))
        if officer is None:
            continue
        a0 = index * GBA_OFFICER_RUNTIME_A_STRIDE
        b0 = index * GBA_OFFICER_RUNTIME_B_STRIDE
        if len(raw_a) >= a0 + GBA_OFFICER_RUNTIME_A_STRIDE:
            hydrate_officer_from_gba_runtime_a_record(officer, raw_a[a0:a0 + GBA_OFFICER_RUNTIME_A_STRIDE])
        if len(raw_b) >= b0 + GBA_OFFICER_RUNTIME_B_STRIDE:
            hydrate_officer_from_gba_runtime_b_record(officer, raw_b[b0:b0 + GBA_OFFICER_RUNTIME_B_STRIDE])
    return state


def diff_gba_officer_runtime_a_table(
    state: GameState,
    raw_table: bytes | bytearray,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
) -> list[GbaOfficerByteDiff]:
    raw = bytes(raw_table)
    need = int(count) * GBA_OFFICER_RUNTIME_A_STRIDE
    if len(raw) < need:
        raise ValueError(f"runtime-A table too short: need {need}, got {len(raw)}")
    by_id = _officers_by_id(state)
    out: list[GbaOfficerByteDiff] = []
    for index, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        officer = by_id.get(int(oid))
        if officer is None:
            continue
        start = index * GBA_OFFICER_RUNTIME_A_STRIDE
        rec = raw[start:start + GBA_OFFICER_RUNTIME_A_STRIDE]
        out.extend(diff_gba_officer_runtime_a_record(officer, rec, state, base_record=rec))
    return out


def diff_gba_officer_runtime_b_table(
    state: GameState,
    raw_table: bytes | bytearray,
    *,
    first_id: int = GBA_OFFICER_RUNTIME_ID_MIN,
    count: int = GBA_OFFICER_RUNTIME_COUNT,
) -> list[GbaOfficerByteDiff]:
    raw = bytes(raw_table)
    need = int(count) * GBA_OFFICER_RUNTIME_B_STRIDE
    if len(raw) < need:
        raise ValueError(f"runtime-B table too short: need {need}, got {len(raw)}")
    by_id = _officers_by_id(state)
    out: list[GbaOfficerByteDiff] = []
    for index, oid in enumerate(range(int(first_id), int(first_id) + int(count))):
        officer = by_id.get(int(oid))
        if officer is None:
            continue
        start = index * GBA_OFFICER_RUNTIME_B_STRIDE
        rec = raw[start:start + GBA_OFFICER_RUNTIME_B_STRIDE]
        out.extend(diff_gba_officer_runtime_b_record(officer, rec, state, base_record=rec))
    return out


def format_gba_officer_runtime_diffs(diffs: Sequence[GbaOfficerByteDiff], *, limit: int = 32) -> list[str]:
    lines = [d.format() for d in list(diffs)[: max(0, int(limit))]]
    if len(diffs) > limit:
        lines.append(f"... {len(diffs) - limit} more byte diffs")
    return lines


__all__ = [
    "GBA_OFFICER_RUNTIME_A_DUMMY0_BASE",
    "GBA_OFFICER_RUNTIME_A_BASE",
    "GBA_OFFICER_RUNTIME_A_STRIDE",
    "GBA_OFFICER_RUNTIME_B_DUMMY0_BASE",
    "GBA_OFFICER_RUNTIME_B_BASE",
    "GBA_OFFICER_RUNTIME_B_STRIDE",
    "GBA_OFFICER_RUNTIME_ID_MIN",
    "GBA_OFFICER_RUNTIME_ID_MAX",
    "GBA_OFFICER_RUNTIME_COUNT",
    "GBA_OFFICER_RUNTIME_A_TABLE_SIZE",
    "GBA_OFFICER_RUNTIME_B_TABLE_SIZE",
    "GBA_SCENARIO_COUNT",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_OFFSET",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_TABLE_SIZE",
    "GBA_OFFICER_RUNTIME_A_FIELDS",
    "GBA_OFFICER_RUNTIME_B_FIELDS",
    "gba_officer_runtime_a_address",
    "gba_officer_runtime_b_address",
    "extract_gba_officer_runtime_a_record_from_wram",
    "extract_gba_officer_runtime_b_record_from_wram",
    "extract_gba_officer_runtime_a_table_from_wram",
    "extract_gba_officer_runtime_b_table_from_wram",
    "GbaOfficerRuntimeField",
    "GbaOfficerByteDiff",
    "derive_gba_runtime_a_next_officer_id",
    "pack_gba_officer_runtime_a_record",
    "pack_gba_officer_runtime_b_record",
    "pack_gba_officer_runtime_a_table",
    "pack_gba_officer_runtime_b_table",
    "decode_gba_officer_runtime_a_record",
    "decode_gba_officer_runtime_b_record",
    "extract_gba_scenario_officer_runtime_a_record",
    "extract_gba_scenario_officer_runtime_a_table",
    "decode_gba_scenario_officer_runtime_a_record",
    "hydrate_officer_from_gba_runtime_a_record",
    "hydrate_officer_from_gba_runtime_b_record",
    "diff_gba_officer_runtime_a_record",
    "diff_gba_officer_runtime_b_record",
    "decode_gba_officer_runtime_a_table",
    "decode_gba_officer_runtime_b_table",
    "hydrate_state_officers_from_gba_runtime_tables",
    "diff_gba_officer_runtime_a_table",
    "diff_gba_officer_runtime_b_table",
    "format_gba_officer_runtime_diffs",
]
