"""Byte-oriented GBA force runtime helpers for Sangokushi IV.

This module is the force-table companion to ``gba_runtime.py``.  It models the
known 25-slot GBA force/special-slot runtime block as raw bytes so the Python
state can be packed, unpacked and diffed against emulator memory or staged save
payloads.

Grounded layout used here:
- runtime force table base: 0x020194FC
- force record stride:      0x38
- force slots:              25 total (0..20 normal, 21..24 frontier/special)
- main staged-bank offset:  0x001028, size 0x0578

Unknown bytes are preserved when a caller supplies ``base_record`` or when the
Force carries ``gba_runtime_raw_record``. Known fields are then overlaid
using little-endian GBA storage semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

try:  # Normal package import path.
    from .structures import GameState, Force, City, Officer
except Exception:  # pragma: no cover - allows running this file in isolation.
    try:
        from structures import GameState, Force, City, Officer  # type: ignore
    except Exception:
        GameState = object  # type: ignore[assignment]
        Force = object  # type: ignore[assignment]
        City = object  # type: ignore[assignment]
        Officer = object  # type: ignore[assignment]

try:
    from . import gba_assets as _assets
except Exception:
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore


GBA_ROM_BASE = 0x08000000
GBA_FORCE_RUNTIME_BASE = 0x020194FC
GBA_FORCE_RUNTIME_STRIDE = 0x38
GBA_FORCE_RUNTIME_COUNT = 25
GBA_NORMAL_FORCE_COUNT = 21
GBA_FRONTIER_FORCE_FIRST = 21
GBA_FRONTIER_FORCE_LAST = 24
GBA_FORCE_RUNTIME_TABLE_SIZE = GBA_FORCE_RUNTIME_COUNT * GBA_FORCE_RUNTIME_STRIDE

# ``0x08075214`` / ``0x080755CC`` main-bank snapshot copy order.
GBA_MAIN_SNAPSHOT_FORCE_TABLE_OFFSET = 0x001028
GBA_MAIN_SNAPSHOT_FORCE_TABLE_SIZE = 0x0578

GBA_U8_SENTINEL = 0xFF
GBA_U16_SENTINEL = 0xFFFF
GBA_FORCE_BREAK_ALLIANCE_MARKER_OFFSET = 0x0A
GBA_FORCE_BREAK_ALLIANCE_MARKER_VALUE = 36


@dataclass(frozen=True)
class GbaForceRuntimeField:
    offset: int
    size: int
    name: str
    note: str = ""


@dataclass(frozen=True)
class GbaForceByteDiff:
    force_id: int
    offset: int
    expected: int
    actual: int
    field: str = ""

    def format(self) -> str:
        label = f" {self.field}" if self.field else ""
        return (
            f"force {self.force_id:02d} +0x{self.offset:02X}{label}: "
            f"expected 0x{self.expected:02X}, actual 0x{self.actual:02X}"
        )


GBA_FORCE_RUNTIME_FIELDS: tuple[GbaForceRuntimeField, ...] = (
    GbaForceRuntimeField(0x00, 2, "head_officer_id_u16"),
    GbaForceRuntimeField(0x02, 1, "head_city_id_u8"),
    GbaForceRuntimeField(0x08, 1, "com_alliance_target_force_slot"),
    GbaForceRuntimeField(0x09, 1, "com_attack_target_force_slot"),
    GbaForceRuntimeField(0x0A, 1, "break_alliance_marker_0a"),
    GbaForceRuntimeField(0x0C, 2, "derived_composite_summary"),
    GbaForceRuntimeField(0x0E, 21, "directed_relation_bytes_0_20"),
    GbaForceRuntimeField(0x23, 1, "target_force_slot"),
    GbaForceRuntimeField(0x24, 1, "target_city_id"),
    GbaForceRuntimeField(0x2A, 1, "wandering_pending_city_id"),
    GbaForceRuntimeField(0x2C, 2, "wandering_pending_city_gold"),
    GbaForceRuntimeField(0x2E, 2, "wandering_pending_city_food"),
    GbaForceRuntimeField(0x30, 2, "wandering_pending_city_metric"),
    GbaForceRuntimeField(0x32, 2, "wandering_pending_city_sanzoku"),
    GbaForceRuntimeField(0x34, 2, "wandering_pending_city_toboku"),
    GbaForceRuntimeField(0x36, 2, "diplomacy_descriptor_field"),
)

_FIELD_BY_OFFSET = {field.offset: field for field in GBA_FORCE_RUNTIME_FIELDS}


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


def _write_u8(buf: bytearray, off: int, value: int) -> None:
    buf[int(off)] = _u8(value)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    value = _u16(value)
    off = int(off)
    buf[off] = value & 0xFF
    buf[off + 1] = (value >> 8) & 0xFF


def _empty_force_runtime_record() -> bytearray:
    rec = bytearray(GBA_FORCE_RUNTIME_STRIDE)
    _write_u16(rec, 0x00, GBA_U16_SENTINEL)
    _write_u8(rec, 0x02, GBA_U8_SENTINEL)
    _write_u8(rec, 0x08, GBA_U8_SENTINEL)
    _write_u8(rec, 0x09, GBA_U8_SENTINEL)
    _write_u8(rec, 0x23, GBA_U8_SENTINEL)
    _write_u8(rec, 0x24, GBA_U8_SENTINEL)
    _write_u8(rec, 0x2A, GBA_U8_SENTINEL)
    return rec



def _first_int_attr(obj, names: tuple[str, ...], default: int = 0) -> int:
    for name in names:
        if hasattr(obj, name):
            try:
                return int(getattr(obj, name))
            except Exception:
                continue
    return int(default)


def _first_raw_record(force: Force | None) -> bytes:
    if force is None:
        return b""
    for name in ("gba_runtime_raw_record", "gba_runtime_raw_record", "gba_force_raw_record"):
        raw = getattr(force, name, b"") if hasattr(force, name) else b""
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b""
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        elif not isinstance(raw, bytes):
            raw = b""
        if raw:
            return raw
    return b""

def _base_record_for_force(force: Force | None, base_record: bytes | bytearray | None = None) -> bytearray:
    if base_record is None:
        raw = _first_raw_record(force) if force is not None else b""
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b""
        if isinstance(raw, (bytes, bytearray)) and len(raw) >= GBA_FORCE_RUNTIME_STRIDE:
            return bytearray(bytes(raw[:GBA_FORCE_RUNTIME_STRIDE]))
        return _empty_force_runtime_record()

    raw = bytes(base_record)
    if len(raw) != GBA_FORCE_RUNTIME_STRIDE:
        raise ValueError(f"base force runtime record must be {GBA_FORCE_RUNTIME_STRIDE} bytes, got {len(raw)}")
    return bytearray(raw)


def _state_get_force(state: GameState | None, force_id: int):
    if state is None or int(force_id) < 0:
        return None
    getter = getattr(state, "get_force", None)
    if callable(getter):
        return getter(int(force_id))
    for force in list(getattr(state, "forces", []) or []):
        if int(getattr(force, "id", -1)) == int(force_id):
            return force
    return None


def _state_get_city(state: GameState | None, city_id: int):
    if state is None or int(city_id) < 0:
        return None
    getter = getattr(state, "get_city", None)
    if callable(getter):
        return getter(int(city_id))
    for city in list(getattr(state, "cities", []) or []):
        if int(getattr(city, "id", -1)) == int(city_id):
            return city
    return None


def _state_get_officer(state: GameState | None, officer_id: int):
    if state is None or int(officer_id) < 0:
        return None
    getter = getattr(state, "get_officer", None)
    if callable(getter):
        return getter(int(officer_id))
    for officer in list(getattr(state, "officers", []) or []):
        if int(getattr(officer, "id", -1)) == int(officer_id):
            return officer
    return None


def _ordered_force_city_ids(force: Force, state: GameState | None = None) -> list[int]:
    ids: list[int] = []
    seen: set[int] = set()
    for cid in list(getattr(force, "cities", []) or []):
        cid = int(cid)
        if cid in seen:
            continue
        city = _state_get_city(state, cid)
        if city is not None and int(getattr(city, "force_id", -1)) != int(getattr(force, "id", -2)):
            continue
        ids.append(cid)
        seen.add(cid)
    return ids


def _ordered_force_officer_ids(force: Force, state: GameState | None = None) -> list[int]:
    ids: list[int] = []
    seen: set[int] = set()
    for oid in list(getattr(force, "officers", []) or []):
        oid = int(oid)
        if oid in seen:
            continue
        officer = _state_get_officer(state, oid)
        if officer is not None:
            if not bool(getattr(officer, "is_alive", True)):
                continue
            if int(getattr(officer, "force_id", -1)) != int(getattr(force, "id", -2)):
                continue
        ids.append(oid)
        seen.add(oid)
    return ids


def _force_head_city_id(force: Force, state: GameState | None = None) -> int:
    raw = _first_int_attr(force, ("head_city_id",), -1)
    if raw >= 0:
        return raw
    ids = _ordered_force_city_ids(force, state)
    if ids:
        return ids[0]
    cap = int(getattr(force, "capital_city_id", -1))
    return cap if cap >= 0 else -1


def _force_head_officer_id(force: Force, state: GameState | None = None) -> int:
    raw = _first_int_attr(force, ("head_officer_id",), -1)
    if raw >= 0:
        return raw
    ids = _ordered_force_officer_ids(force, state)
    if ids:
        return ids[0]
    ruler = int(getattr(force, "ruler_id", -1))
    return ruler if ruler >= 0 else -1


def _city_soldiers_100(city: City, state: GameState | None = None) -> int:
    total = 0
    has_officers = False
    for oid in list(getattr(city, "stationed_officers", []) or []):
        off = _state_get_officer(state, int(oid))
        if off is None:
            continue
        if not bool(getattr(off, "is_alive", True)) or bool(getattr(off, "is_captured", False)):
            continue
        if int(getattr(off, "city_id", -1)) != int(getattr(city, "id", -2)):
            continue
        total += max(0, int(getattr(off, "unit_soldiers", 0)))
        has_officers = True
    if has_officers:
        return max(0, total // 100)
    return max(0, int(getattr(city, "draft_pool", 0)))


def _relation_byte(force: Force, target_force_id: int) -> int:
    target_force_id = int(target_force_id)
    raw = getattr(force, "directed_relations", None)
    if isinstance(raw, (list, tuple)) and 0 <= target_force_id < len(raw):
        try:
            return _u8(int(raw[target_force_id]))
        except Exception:
            pass
    if isinstance(raw, dict):
        try:
            if target_force_id in raw:
                return _u8(int(raw[target_force_id]))
            key = str(target_force_id)
            if key in raw:
                return _u8(int(raw[key]))
        except Exception:
            pass
    return 0


def pack_gba_force_runtime_record(
    force: Force | None,
    state: GameState | None = None,
    *,
    base_record: bytes | bytearray | None = None,
) -> bytes:
    """Pack one 0x38-byte GBA force runtime record.

    When ``force`` is ``None``, this emits an empty/sentinel record unless a
    ``base_record`` is provided, in which case the base record is returned with
    no overlays.  This is useful for unused special slots.
    """
    rec = _base_record_for_force(force, base_record)
    if force is None:
        return bytes(rec)

    _write_u16(rec, 0x00, _slot_u16(_force_head_officer_id(force, state)))
    _write_u8(rec, 0x02, _slot_u8(_force_head_city_id(force, state)))
    _write_u8(rec, 0x08, _slot_u8(getattr(force, "com_alliance_target_force_slot", -1)))
    _write_u8(rec, 0x09, _slot_u8(getattr(force, "com_attack_target_force_slot", -1)))
    _write_u8(rec, GBA_FORCE_BREAK_ALLIANCE_MARKER_OFFSET, getattr(force, "break_alliance_marker_0a", 0))
    _write_u16(rec, 0x0C, int(getattr(force, "force_composite_summary", 0)))

    for target in range(GBA_NORMAL_FORCE_COUNT):
        _write_u8(rec, 0x0E + target, _relation_byte(force, target))

    _write_u8(rec, 0x23, _slot_u8(getattr(force, "target_force_slot", -1)))
    _write_u8(rec, 0x24, _slot_u8(getattr(force, "target_city_id", -1)))

    _write_u8(rec, 0x2A, _slot_u8(getattr(force, "wandering_pending_city_id", -1)))
    _write_u16(rec, 0x2C, getattr(force, "wandering_pending_city_gold", 0))
    _write_u16(rec, 0x2E, getattr(force, "wandering_pending_city_food", 0))
    _write_u16(rec, 0x30, getattr(force, "wandering_pending_city_metric", 0))
    _write_u16(rec, 0x32, _first_int_attr(force, ("wandering_pending_city_sanzoku", "wandering_pending_city_sanzoku", "wandering_pending_city_sanzoku"), 0))
    _write_u16(rec, 0x34, _first_int_attr(force, ("wandering_pending_city_toboku", "wandering_pending_city_toboku", "wandering_pending_city_toboku"), 0))
    _write_u16(rec, 0x36, _first_int_attr(force, ("diplomacy_descriptor_field", "diplomacy_descriptor_field", "diplomacy_descriptor_field", "diplomacy_descriptor_field"), 0))
    return bytes(rec)


def pack_gba_force_runtime_table(state: GameState, *, base_table: bytes | bytearray | None = None) -> bytes:
    """Pack the full 25-slot force/special runtime table."""
    if base_table is not None:
        raw = bytes(base_table)
        if len(raw) != GBA_FORCE_RUNTIME_TABLE_SIZE:
            raise ValueError(f"base force runtime table must be {GBA_FORCE_RUNTIME_TABLE_SIZE} bytes, got {len(raw)}")
    out = bytearray()
    for force_id in range(GBA_FORCE_RUNTIME_COUNT):
        base_record = None
        if base_table is not None:
            start = force_id * GBA_FORCE_RUNTIME_STRIDE
            base_record = bytes(base_table[start:start + GBA_FORCE_RUNTIME_STRIDE])
        force = _state_get_force(state, force_id)
        out.extend(pack_gba_force_runtime_record(force, state, base_record=base_record))
    return bytes(out)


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


def decode_gba_force_runtime_table(table: bytes | bytearray) -> list[dict[str, int | tuple[int, ...] | bytes]]:
    raw = bytes(table)
    if len(raw) != GBA_FORCE_RUNTIME_TABLE_SIZE:
        raise ValueError(f"force runtime table must be {GBA_FORCE_RUNTIME_TABLE_SIZE} bytes, got {len(raw)}")
    return [
        decode_gba_force_runtime_record(raw[i * GBA_FORCE_RUNTIME_STRIDE:(i + 1) * GBA_FORCE_RUNTIME_STRIDE])
        for i in range(GBA_FORCE_RUNTIME_COUNT)
    ]


def hydrate_force_from_gba_force_runtime_record(force: Force, record: bytes | bytearray) -> Force:
    """Hydrate grounded raw force-runtime mirror fields from one 0x38 record."""
    data = decode_gba_force_runtime_record(record)
    head_officer = int(data["head_officer_id"])
    head_city = int(data["head_city_id"])
    setattr(force, "break_alliance_marker_0a", int(data.get("break_alliance_marker_0a", 0)))
    setattr(force, "head_officer_id", head_officer)
    setattr(force, "head_city_id", head_city)
    setattr(force, "com_alliance_target_force_slot", int(data["com_alliance_target_force_slot"]))
    setattr(force, "com_attack_target_force_slot", int(data["com_attack_target_force_slot"]))
    force.force_composite_summary = int(data["force_composite_summary"])
    setattr(force, "directed_relations", {idx: int(v) for idx, v in enumerate(data["directed_relations"])})  # type: ignore[arg-type]
    force.target_force_slot = int(data["target_force_slot"])
    force.target_city_id = int(data["target_city_id"])
    force.wandering_pending_city_id = int(data["wandering_pending_city_id"])
    force.wandering_pending_city_gold = int(data["wandering_pending_city_gold"])
    force.wandering_pending_city_food = int(data["wandering_pending_city_food"])
    force.wandering_pending_city_metric = int(data["wandering_pending_city_metric"])
    setattr(force, "wandering_pending_city_sanzoku", int(data["wandering_pending_city_sanzoku"]))
    setattr(force, "wandering_pending_city_toboku", int(data["wandering_pending_city_toboku"]))
    setattr(force, "diplomacy_descriptor_field", int(data["diplomacy_descriptor_field"]))
    raw = bytes(data["raw"])  # type: ignore[arg-type]
    setattr(force, "gba_runtime_raw_record", raw)
    return force


def hydrate_state_forces_from_gba_force_runtime_table(state: GameState, table: bytes | bytearray) -> GameState:
    """Hydrate all Force mirrors from a 25-slot raw table when matching Force ids exist."""
    raw = bytes(table)
    if len(raw) != GBA_FORCE_RUNTIME_TABLE_SIZE:
        raise ValueError(f"force runtime table must be {GBA_FORCE_RUNTIME_TABLE_SIZE} bytes, got {len(raw)}")
    for force_id in range(GBA_FORCE_RUNTIME_COUNT):
        force = _state_get_force(state, force_id)
        if force is None:
            continue
        start = force_id * GBA_FORCE_RUNTIME_STRIDE
        hydrate_force_from_gba_force_runtime_record(force, raw[start:start + GBA_FORCE_RUNTIME_STRIDE])
    return state


def diff_gba_force_runtime_record(
    expected_record: bytes | bytearray,
    actual_record: bytes | bytearray,
    *,
    force_id: int = -1,
) -> list[GbaForceByteDiff]:
    """Byte-diff two force runtime records and annotate known fields."""
    expected = bytes(expected_record)
    actual = bytes(actual_record)
    if len(expected) != GBA_FORCE_RUNTIME_STRIDE or len(actual) != GBA_FORCE_RUNTIME_STRIDE:
        raise ValueError("both force records must be exactly 0x38 bytes")
    diffs: list[GbaForceByteDiff] = []
    for off, (exp, act) in enumerate(zip(expected, actual)):
        if exp == act:
            continue
        field = ""
        for candidate in GBA_FORCE_RUNTIME_FIELDS:
            if candidate.offset <= off < candidate.offset + candidate.size:
                field = candidate.name
                break
        diffs.append(GbaForceByteDiff(force_id=force_id, offset=off, expected=exp, actual=act, field=field))
    return diffs


def diff_gba_force_runtime_table(
    state: GameState,
    actual_table: bytes | bytearray,
    *,
    base_table: bytes | bytearray | None = None,
) -> list[GbaForceByteDiff]:
    """Pack Python state and byte-diff it against a raw 25-slot table."""
    actual = bytes(actual_table)
    if len(actual) != GBA_FORCE_RUNTIME_TABLE_SIZE:
        raise ValueError(f"actual force table must be {GBA_FORCE_RUNTIME_TABLE_SIZE} bytes, got {len(actual)}")
    expected = pack_gba_force_runtime_table(state, base_table=base_table)
    out: list[GbaForceByteDiff] = []
    for force_id in range(GBA_FORCE_RUNTIME_COUNT):
        start = force_id * GBA_FORCE_RUNTIME_STRIDE
        out.extend(diff_gba_force_runtime_record(expected[start:start + GBA_FORCE_RUNTIME_STRIDE], actual[start:start + GBA_FORCE_RUNTIME_STRIDE], force_id=force_id))
    return out


def format_gba_force_runtime_diffs(diffs: Sequence[GbaForceByteDiff], *, limit: int = 40) -> list[str]:
    """Format force runtime byte diffs for CLI/debug output."""
    rows = [diff.format() for diff in list(diffs)[:max(0, int(limit))]]
    if len(diffs) > len(rows):
        rows.append(f"... {len(diffs) - len(rows)} more byte diffs")
    return rows


def extract_gba_force_runtime_table_from_snapshot(snapshot: bytes | bytearray) -> bytes:
    """Extract the force table from a full main staged-bank snapshot payload.

    ``0x08075214`` copies the force block at payload offset ``0x001028`` with
    size ``0x0578``.  This helper exists so captured save/staged-bank dumps can
    be fed directly into the runtime diff tools.
    """
    raw = bytes(snapshot)
    start = GBA_MAIN_SNAPSHOT_FORCE_TABLE_OFFSET
    end = start + GBA_MAIN_SNAPSHOT_FORCE_TABLE_SIZE
    if len(raw) < end:
        raise ValueError(f"snapshot too small for force runtime table: need at least {end} bytes, got {len(raw)}")
    return raw[start:end]


def insert_gba_force_runtime_table_into_snapshot(snapshot: bytes | bytearray, force_table: bytes | bytearray) -> bytes:
    """Return a snapshot copy with its 0x020194FC force block replaced."""
    table = bytes(force_table)
    if len(table) != GBA_FORCE_RUNTIME_TABLE_SIZE:
        raise ValueError(f"force table must be {GBA_FORCE_RUNTIME_TABLE_SIZE} bytes, got {len(table)}")
    raw = bytearray(snapshot)
    start = GBA_MAIN_SNAPSHOT_FORCE_TABLE_OFFSET
    end = start + GBA_MAIN_SNAPSHOT_FORCE_TABLE_SIZE
    if len(raw) < end:
        raise ValueError(f"snapshot too small for force runtime table: need at least {end} bytes, got {len(raw)}")
    raw[start:end] = table
    return bytes(raw)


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
    raise FileNotFoundError("Sangokushi (Japan).gba not found")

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


def extract_gba_scenario_force_init_record(scenario_id: int, force_slot: int, *, rom: bytes | None = None) -> bytes:
    """Read one exact 0x38-byte force/special-slot init record from the GBA ROM."""
    force_slot = int(force_slot)
    if not 0 <= force_slot < GBA_FORCE_RUNTIME_COUNT:
        raise ValueError(f'force_slot must be 0..{GBA_FORCE_RUNTIME_COUNT - 1}, got {force_slot}')
    if rom is None and _assets is not None:
        table = _assets.read_scenario_force_init_table(scenario_id)
        if table is not None:
            start = force_slot * GBA_FORCE_RUNTIME_STRIDE
            end = start + GBA_FORCE_RUNTIME_STRIDE
            if end > len(table):
                raise ValueError('extracted scenario force init table is too small for requested record')
            return bytes(table[start:end])
    if rom is None:
        rom = load_gba_rom_bytes()
    start = gba_scenario_force_init_table_offset(int(scenario_id), rom=rom) + force_slot * GBA_FORCE_RUNTIME_STRIDE
    end = start + GBA_FORCE_RUNTIME_STRIDE
    if end > len(rom):
        raise ValueError('ROM image too small for requested scenario/force record')
    return bytes(rom[start:end])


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
