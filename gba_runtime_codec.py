"""Byte-level GBA runtime codecs and decompilation helpers.

This module is intentionally data-structure-first: it models the exact byte
layout that the GBA build uses for the 43-city runtime table rather than another
high-level gameplay approximation.

Authoritative layout used here:
    city runtime base  : 0x02018588
    city runtime count : 43
    city runtime stride: 0x5C

The offsets are the ones recorded in ``GBA_SANGOKUSHI_INTERNAL_LOGIC...``.  The
codec lets the Python state emit a byte-for-byte comparable 43*0x5C city table,
consume such a table, or diff it against a raw memory dump captured from the ROM.

The small Thumb helpers at the bottom do not require Capstone.  They are enough
to scan for Thumb BL call-sites and to anchor future decompilation work directly
on ROM bytes when an address from the notes is available.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence
import struct

try:  # package layout: sangokushi4_py/data/gba_runtime_codec.py
    from .structures import (
        City,
        GameState,
        CityPolicyTask,
        CITY_POLICY_FARM,
        CITY_POLICY_DAM,
        CITY_POLICY_ECON,
        CITY_POLICY_TECH,
        CITY_POLICY_INVESTMENT_MAX,
    )
except Exception:  # standalone / uploaded-file layout
    from structures import (  # type: ignore
        City,
        GameState,
        CityPolicyTask,
        CITY_POLICY_FARM,
        CITY_POLICY_DAM,
        CITY_POLICY_ECON,
        CITY_POLICY_TECH,
        CITY_POLICY_INVESTMENT_MAX,
    )

try:
    from . import gba_assets as _assets
except Exception:
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore

# ---------------------------------------------------------------------------
# GBA ROM / runtime constants
# ---------------------------------------------------------------------------

GBA_ROM_BASE = 0x08000000
GBA_CITY_RUNTIME_BASE = 0x02018588
GBA_CITY_RUNTIME_COUNT = 43
GBA_CITY_RUNTIME_STRIDE = 0x5C
GBA_CITY_RUNTIME_TABLE_SIZE = GBA_CITY_RUNTIME_COUNT * GBA_CITY_RUNTIME_STRIDE

GBA_STATIC_CITY_TABLE_BASE = 0x0821C724
GBA_STATIC_CITY_RECORD_STRIDE = 0x20
GBA_STATIC_CITY_COUNT = 43

# Runtime city +0x5C layout.  Keep names close to the engineering terms in the
# revised GBA notes so later decompiled helpers can be connected directly.
CITY_RT_NEXT_OWNED_CITY = 0x00           # u8, 0xFF sentinel
CITY_RT_HEAD_OWNED_OFFICER = 0x02        # u16, 0xFFFF sentinel
CITY_RT_HEAD_SLOT5_FF_OFFICER = 0x04     # u16, 0xFFFF sentinel
CITY_RT_HEAD_SLOT6_FF_OFFICER = 0x06     # u16, 0xFFFF sentinel
CITY_RT_HEAD_CAPTIVE_OFFICER = 0x08      # u16, 0xFFFF sentinel
CITY_RT_FRONTIER_TRIBE_LINK = 0x0A       # u8, frontier tribe / special force link; +0x0B is preserved
CITY_RT_OFFICE_CODE2_CACHE = 0x0C        # u16, 軍師 cache
CITY_RT_OFFICE_CODE3_CACHE = 0x0E        # u16, 侍中 cache
CITY_RT_POPULATION_100 = 0x10            # u16
CITY_RT_GOLD = 0x12                      # u16
CITY_RT_FOOD = 0x14                      # u16
CITY_RT_SOLDIERS_100 = 0x16              # u16, 兵士, unit=100
CITY_RT_OWNER_FORCE = 0x18               # u8, 0xFF sentinel
CITY_RT_DEVELOPMENT = 0x19               # u8, 開発
CITY_RT_FLOOD = 0x1A                     # u8, 治水
CITY_RT_COMMERCE = 0x1B                  # u8, 商業
CITY_RT_TECH = 0x1C                      # u8, 技術
CITY_RT_CITY_CLASS = 0x1D                # u8
CITY_RT_PEOPLE_LOYALTY = 0x1E            # u8, 民忠
CITY_RT_TOBOKU = 0x1F                    # u8, 土木
CITY_RT_SANZOKU = 0x20                   # u8, 山賊
CITY_RT_XBOW = 0x22                      # u16, 弩
CITY_RT_STRONG_XBOW = 0x24               # u16, 強弩
CITY_RT_HORSE = 0x26                     # u16, 軍馬
CITY_RT_AUTO_XBOW = 0x28                 # u16, 連弩
CITY_RT_CATAPULT = 0x2A                  # u8, 発石車
CITY_RT_RAM = 0x2B                       # u8, 衝車
CITY_RT_RICE_SELL_RATE = 0x2C            # u8
CITY_RT_RICE_BUY_RATE = 0x2D             # u8
CITY_RT_XBOW_PRICE = 0x2E                # u8
CITY_RT_STRONG_XBOW_PRICE = 0x2F         # u8
CITY_RT_HORSE_PRICE = 0x30               # u8
CITY_RT_POLICY_INVEST_BASE = 0x32        # 4*u16, domains 0..3
CITY_RT_POLICY_OFFICER_BASE = 0x3A       # 4*2*u16
CITY_RT_MANUFACTURE_COUNT = 0x4A         # u16 payload used by current strict shell
CITY_RT_RICE_SELL_QUOTA = 0x4C           # u16
CITY_RT_RICE_BUY_QUOTA = 0x4E            # u16
CITY_RT_HORSE_QUOTA = 0x50               # u16
CITY_RT_XBOW_QUOTA = 0x52                # u16
CITY_RT_STRONG_XBOW_QUOTA = 0x54         # u16
CITY_RT_MERCHANT_BITS = 0x56             # u16; bit 0x0800 = 委任 active marker
CITY_RT_RUNTIME_FLAGS_58 = 0x58          # u16; bits 14..15 = 委任 delegate mode
CITY_RT_DELEGATE_ACTIVE_BIT_56 = 0x0800
CITY_RT_DELEGATE_MODE_MASK_58 = 0xC000
CITY_RT_DELEGATE_MODE_SHIFT_58 = 14
CITY_RT_RUNTIME_5A = 0x5A                # u16, currently unnamed tail word

CITY_POLICY_KINDS = (CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH)


@dataclass(frozen=True)
class GbaCityRuntimeMismatch:
    """One field/byte mismatch between Python state and a raw GBA table."""

    city_id: int
    offset: int
    field: str
    expected: int
    actual: int
    width: int

    def describe(self) -> str:
        exp = f"0x{self.expected:0{self.width * 2}X}"
        act = f"0x{self.actual:0{self.width * 2}X}"
        return f"city {self.city_id:02d} +0x{self.offset:02X} {self.field}: expected {exp}, actual {act}"


# ---------------------------------------------------------------------------
# Fixed-width integer helpers
# ---------------------------------------------------------------------------

def _u8(value: int) -> int:
    return max(0, min(0xFF, int(value))) & 0xFF


def _u16(value: int) -> int:
    return max(0, min(0xFFFF, int(value))) & 0xFFFF


def _sentinel_u8(value: int, sentinel: int = 0xFF) -> int:
    value = int(value)
    return sentinel if value < 0 else _u8(value)


def _sentinel_u16(value: int, sentinel: int = 0xFFFF) -> int:
    value = int(value)
    return sentinel if value < 0 else _u16(value)


def _read_u8(buf: bytes | bytearray | memoryview, off: int) -> int:
    return int(buf[int(off)]) & 0xFF


def _read_u16(buf: bytes | bytearray | memoryview, off: int) -> int:
    return struct.unpack_from('<H', buf, int(off))[0]


def _write_u8(buf: bytearray, off: int, value: int) -> None:
    buf[int(off)] = _u8(value)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    struct.pack_into('<H', buf, int(off), _u16(value))


def _city_attr(city: City, *names: str, default: int = 0) -> int:
    for name in names:
        if hasattr(city, name):
            try:
                return int(getattr(city, name))
            except Exception:
                pass
    return int(default)


def _gba_delegate_overlay(city: City, merchant_bits: int, runtime_flags_58: int) -> tuple[int, int, int, int]:
    m = int(merchant_bits) & 0xFFFF
    r = int(runtime_flags_58) & 0xFFFF
    delegate_type = 1 if _city_attr(city, 'delegate_type', default=0) else 0
    raw_mode = _city_attr(city, 'gba_delegate_mode', default=delegate_type) & 0x03
    if delegate_type:
        if raw_mode == 0:
            raw_mode = 1
        m |= CITY_RT_DELEGATE_ACTIVE_BIT_56
        r = (r & (~CITY_RT_DELEGATE_MODE_MASK_58 & 0xFFFF)) | ((raw_mode << CITY_RT_DELEGATE_MODE_SHIFT_58) & CITY_RT_DELEGATE_MODE_MASK_58)
    else:
        raw_mode = 0
        m &= (~CITY_RT_DELEGATE_ACTIVE_BIT_56) & 0xFFFF
        r &= (~CITY_RT_DELEGATE_MODE_MASK_58) & 0xFFFF
    return m & 0xFFFF, r & 0xFFFF, delegate_type, raw_mode


def _gba_delegate_decode(merchant_bits: int, runtime_flags_58: int) -> tuple[int, int]:
    active = bool(int(merchant_bits) & CITY_RT_DELEGATE_ACTIVE_BIT_56)
    mode = (int(runtime_flags_58) & CITY_RT_DELEGATE_MODE_MASK_58) >> CITY_RT_DELEGATE_MODE_SHIFT_58
    return (1 if active else 0, int(mode) & 0x03)


def _raw_record_from_city(city: City, base_record: bytes | bytearray | memoryview | None = None) -> bytearray:
    """Return a 0x5C city record initialized from raw bytes when available.

    Byte-to-byte work should not zero unknown bytes.  The GBA city record still
    has padding/unknown bytes such as +0x01, +0x0B, +0x21, +0x31, and +0x4B.
    When a caller has captured the original 0x5C record, preserve it first and
    overlay only the confirmed fields.
    """
    if base_record is not None:
        raw = bytes(base_record)
        if len(raw) < GBA_CITY_RUNTIME_STRIDE:
            raise ValueError(f'base_record needs at least {GBA_CITY_RUNTIME_STRIDE} bytes, got {len(raw)}')
        return bytearray(raw[:GBA_CITY_RUNTIME_STRIDE])

    stored = getattr(city, 'gba_runtime_raw_record', b'') if city is not None else b''
    if isinstance(stored, str):
        try:
            stored = bytes.fromhex(stored)
        except ValueError:
            stored = b''
    if isinstance(stored, (bytes, bytearray, memoryview)):
        raw = bytes(stored)
        if len(raw) >= GBA_CITY_RUNTIME_STRIDE:
            return bytearray(raw[:GBA_CITY_RUNTIME_STRIDE])

    return bytearray(GBA_CITY_RUNTIME_STRIDE)


# ---------------------------------------------------------------------------
# State-derived linked-head helpers
# ---------------------------------------------------------------------------

def _state_get_officer(state: Optional[GameState], officer_id: int):
    if state is None or int(officer_id) < 0:
        return None
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        return getter(int(officer_id))
    for off in list(getattr(state, 'officers', []) or []):
        if int(getattr(off, 'id', -1)) == int(officer_id):
            return off
    return None


def city_owned_officer_ids(state: Optional[GameState], city: City) -> list[int]:
    """Resident officers that should be reachable from city +0x02.

    The ROM stores these as a linked list.  The Python model stores a list of
    ids, so this returns the canonical order that the byte codec uses when it
    needs the linked-list head.
    """
    out: list[int] = []
    seen: set[int] = set()
    owner = int(getattr(city, 'force_id', -1))
    for oid in list(getattr(city, 'stationed_officers', []) or []):
        oid = int(oid)
        if oid in seen:
            continue
        off = _state_get_officer(state, oid)
        if off is None:
            continue
        if not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        if int(getattr(off, 'city_id', -1)) != int(getattr(city, 'id', -2)):
            continue
        if owner >= 0 and int(getattr(off, 'force_id', -1)) != owner:
            continue
        out.append(oid)
        seen.add(oid)
    return out


def city_captive_officer_ids(state: Optional[GameState], city: City) -> list[int]:
    """Captured officers currently attached to a city overlay, if modeled."""
    out: list[int] = []
    if state is None:
        return out
    for off in list(getattr(state, 'officers', []) or []):
        try:
            if bool(getattr(off, 'is_captured', False)) and int(getattr(off, 'city_id', -1)) == int(city.id):
                out.append(int(off.id))
        except Exception:
            continue
    out.sort()
    return out


def city_soldiers_100(state: Optional[GameState], city: City) -> int:
    """Exact unit semantics for city +0x16: total soldiers / 100."""
    total = 0
    for oid in city_owned_officer_ids(state, city):
        off = _state_get_officer(state, oid)
        if off is not None:
            total += max(0, int(getattr(off, 'unit_soldiers', 0)))
    if total <= 0:
        return _u16(_city_attr(city, 'draft_pool', default=0))
    return _u16(total // 100)


def _policy_task_by_kind(city: City, kind: int) -> Optional[CityPolicyTask]:
    for pt in list(getattr(city, 'policy_tasks', []) or []):
        if int(getattr(pt, 'kind', -1)) == int(kind):
            return pt
    return None


def _policy_officer_ids(pt: Optional[CityPolicyTask]) -> tuple[int, int]:
    if pt is None:
        return (-1, -1)
    o1 = int(getattr(pt, 'officer1_id', -1))
    o2 = int(getattr(pt, 'officer2_id', -1))
    return (o1, o2)


def _force_city_chain_next(state: Optional[GameState]) -> dict[int, int]:
    """Return city_id -> next_owned_city_id for the Python force.cities order."""
    out: dict[int, int] = {}
    if state is None:
        return out
    city_ids = {int(getattr(c, 'id', -1)) for c in list(getattr(state, 'cities', []) or [])}
    for force in list(getattr(state, 'forces', []) or []):
        chain = [int(cid) for cid in list(getattr(force, 'cities', []) or []) if int(cid) in city_ids]
        for i, cid in enumerate(chain):
            out[cid] = chain[i + 1] if i + 1 < len(chain) else 0xFF
    return out


# ---------------------------------------------------------------------------
# City runtime encode/decode/apply
# ---------------------------------------------------------------------------

def encode_gba_city_runtime_record(
    city: City,
    state: Optional[GameState] = None,
    *,
    next_owned_city_id: Optional[int] = None,
    base_record: bytes | bytearray | memoryview | None = None,
    preserve_unknown: bool = True,
) -> bytes:
    """Encode one Python City into the exact 0x5C-byte GBA city runtime record.

    This function deliberately does not normalize high-level state first.  It
    clamps at the storage boundary, the way a ROM write-back would.
    """
    raw = _raw_record_from_city(city, base_record) if preserve_unknown else bytearray(GBA_CITY_RUNTIME_STRIDE)

    if next_owned_city_id is None:
        next_owned_city_id = _city_attr(city, 'next_owned_city_id', default=0xFF)
    _write_u8(raw, CITY_RT_NEXT_OWNED_CITY, _sentinel_u8(next_owned_city_id))

    owned_ids = city_owned_officer_ids(state, city)
    captive_ids = city_captive_officer_ids(state, city)
    _write_u16(raw, CITY_RT_HEAD_OWNED_OFFICER, _sentinel_u16(owned_ids[0] if owned_ids else _city_attr(city, 'head_owned_officer_id', default=-1)))
    _write_u16(raw, CITY_RT_HEAD_SLOT5_FF_OFFICER, _sentinel_u16(_city_attr(city, 'head_slot5_ff_officer_id', default=-1)))
    _write_u16(raw, CITY_RT_HEAD_SLOT6_FF_OFFICER, _sentinel_u16(_city_attr(city, 'head_slot6_ff_officer_id', default=-1)))
    _write_u16(raw, CITY_RT_HEAD_CAPTIVE_OFFICER, _sentinel_u16(captive_ids[0] if captive_ids else _city_attr(city, 'head_captive_officer_id', default=-1)))
    _write_u8(raw, CITY_RT_FRONTIER_TRIBE_LINK, _sentinel_u8(_city_attr(city, 'frontier_tribe_slot_link_id', default=-1)))
    _write_u16(raw, CITY_RT_OFFICE_CODE2_CACHE, _sentinel_u16(_city_attr(city, 'city_military_advisor_cache_id', 'military_advisor_id', 'advisor_id', default=-1)))
    _write_u16(raw, CITY_RT_OFFICE_CODE3_CACHE, _sentinel_u16(_city_attr(city, 'city_civil_officer_cache_id', 'civil_officer_id', 'chamberlain_id', default=-1)))

    _write_u16(raw, CITY_RT_POPULATION_100, _city_attr(city, 'population', default=0))
    _write_u16(raw, CITY_RT_GOLD, _city_attr(city, 'gold', default=0))
    _write_u16(raw, CITY_RT_FOOD, _city_attr(city, 'food', default=0))
    _write_u16(raw, CITY_RT_SOLDIERS_100, city_soldiers_100(state, city))
    _write_u8(raw, CITY_RT_OWNER_FORCE, _sentinel_u8(_city_attr(city, 'force_id', default=-1)))
    _write_u8(raw, CITY_RT_DEVELOPMENT, _city_attr(city, 'development', default=0))
    _write_u8(raw, CITY_RT_FLOOD, _city_attr(city, 'flood_control', default=0))
    _write_u8(raw, CITY_RT_COMMERCE, _city_attr(city, 'commerce', default=0))
    _write_u8(raw, CITY_RT_TECH, _city_attr(city, 'tech', default=0))
    _write_u8(raw, CITY_RT_CITY_CLASS, _city_attr(city, 'city_class', default=0))
    _write_u8(raw, CITY_RT_PEOPLE_LOYALTY, _city_attr(city, 'loyalty_people', default=0))
    _write_u8(raw, CITY_RT_TOBOKU, _city_attr(city, 'toboku', default=0))
    _write_u8(raw, CITY_RT_SANZOKU, _city_attr(city, 'sanzoku', default=0))

    _write_u16(raw, CITY_RT_XBOW, _city_attr(city, 'crossbows', default=0))
    _write_u16(raw, CITY_RT_STRONG_XBOW, _city_attr(city, 'strong_crossbows', default=0))
    _write_u16(raw, CITY_RT_HORSE, _city_attr(city, 'horses', default=0))
    _write_u16(raw, CITY_RT_AUTO_XBOW, _city_attr(city, 'auto_crossbows', default=0))
    _write_u8(raw, CITY_RT_CATAPULT, _city_attr(city, 'catapults', default=0))
    _write_u8(raw, CITY_RT_RAM, _city_attr(city, 'battering_rams', default=0))

    _write_u8(raw, CITY_RT_RICE_SELL_RATE, _city_attr(city, 'rice_sell_rate', default=0))
    _write_u8(raw, CITY_RT_RICE_BUY_RATE, _city_attr(city, 'rice_buy_rate', default=0))
    _write_u8(raw, CITY_RT_XBOW_PRICE, _city_attr(city, 'xbow_price', default=0))
    _write_u8(raw, CITY_RT_STRONG_XBOW_PRICE, _city_attr(city, 'strong_xbow_price', default=0))
    _write_u8(raw, CITY_RT_HORSE_PRICE, _city_attr(city, 'horse_price', default=0))

    for domain_index, kind in enumerate(CITY_POLICY_KINDS):
        task = _policy_task_by_kind(city, kind)
        inv = max(0, min(CITY_POLICY_INVESTMENT_MAX, int(getattr(task, 'investment', 0) if task is not None else 0)))
        _write_u16(raw, CITY_RT_POLICY_INVEST_BASE + domain_index * 2, inv)
        o1, o2 = _policy_officer_ids(task)
        _write_u16(raw, CITY_RT_POLICY_OFFICER_BASE + domain_index * 4 + 0, _sentinel_u16(o1))
        _write_u16(raw, CITY_RT_POLICY_OFFICER_BASE + domain_index * 4 + 2, _sentinel_u16(o2))

    _write_u16(raw, CITY_RT_MANUFACTURE_COUNT, _city_attr(city, 'manufacture_count', default=0))
    _write_u16(raw, CITY_RT_RICE_SELL_QUOTA, _city_attr(city, 'rice_sell_quota', default=0))
    _write_u16(raw, CITY_RT_RICE_BUY_QUOTA, _city_attr(city, 'rice_buy_quota', default=0))
    _write_u16(raw, CITY_RT_HORSE_QUOTA, _city_attr(city, 'horse_quota', default=0))
    _write_u16(raw, CITY_RT_XBOW_QUOTA, _city_attr(city, 'xbow_quota', default=0))
    _write_u16(raw, CITY_RT_STRONG_XBOW_QUOTA, _city_attr(city, 'strong_xbow_quota', default=0))
    merchant_bits, runtime_flags_58, delegate_type, delegate_mode = _gba_delegate_overlay(
        city, _city_attr(city, 'merchant_bits', default=0), _city_attr(city, 'runtime_flags_58', default=0)
    )
    try:
        city.delegate_type = delegate_type
        city.gba_delegate_mode = delegate_mode
        city.merchant_bits = merchant_bits
        city.runtime_flags_58 = runtime_flags_58
    except Exception:
        pass
    _write_u16(raw, CITY_RT_MERCHANT_BITS, merchant_bits)
    _write_u16(raw, CITY_RT_RUNTIME_FLAGS_58, runtime_flags_58)
    _write_u16(raw, CITY_RT_RUNTIME_5A, _city_attr(city, 'gba_runtime_tail_5a', 'runtime_5a', default=0))
    return bytes(raw)


def encode_gba_city_runtime_table(state: GameState, *, base_table: bytes | bytearray | memoryview | None = None) -> bytes:
    """Encode all 43 city runtime records in city-id order.

    When ``base_table`` is supplied, unknown bytes are preserved record-by-record
    before confirmed fields are overlaid.
    """
    cities = sorted(list(getattr(state, 'cities', []) or []), key=lambda c: int(getattr(c, 'id', -1)))
    by_id = {int(getattr(c, 'id', -1)): c for c in cities}
    next_map = _force_city_chain_next(state)
    out = bytearray()
    for city_id in range(GBA_CITY_RUNTIME_COUNT):
        city = by_id.get(city_id)
        if city is None:
            out.extend(bytes(GBA_CITY_RUNTIME_STRIDE))
        else:
            base_record = None
            if base_table is not None:
                start = city_id * GBA_CITY_RUNTIME_STRIDE
                end = start + GBA_CITY_RUNTIME_STRIDE
                if len(base_table) >= end:
                    base_record = bytes(base_table[start:end])
            out.extend(encode_gba_city_runtime_record(city, state, next_owned_city_id=next_map.get(city_id, 0xFF), base_record=base_record))
    return bytes(out)


def decode_gba_city_runtime_record(raw: bytes | bytearray | memoryview, *, city_id: int = -1) -> dict[str, int]:
    """Decode a 0x5C-byte GBA city runtime record into engineering fields."""
    if len(raw) < GBA_CITY_RUNTIME_STRIDE:
        raise ValueError(f'city runtime record needs {GBA_CITY_RUNTIME_STRIDE} bytes, got {len(raw)}')
    mv = memoryview(raw)[:GBA_CITY_RUNTIME_STRIDE]
    decoded: dict[str, int] = {
        'city_id': int(city_id),
        'next_owned_city_id': _read_u8(mv, CITY_RT_NEXT_OWNED_CITY),
        'head_owned_officer_id': _read_u16(mv, CITY_RT_HEAD_OWNED_OFFICER),
        'head_slot5_ff_officer_id': _read_u16(mv, CITY_RT_HEAD_SLOT5_FF_OFFICER),
        'head_slot6_ff_officer_id': _read_u16(mv, CITY_RT_HEAD_SLOT6_FF_OFFICER),
        'head_captive_officer_id': _read_u16(mv, CITY_RT_HEAD_CAPTIVE_OFFICER),
        'frontier_tribe_slot_link_id': _read_u8(mv, CITY_RT_FRONTIER_TRIBE_LINK),
        'military_advisor_id': _read_u16(mv, CITY_RT_OFFICE_CODE2_CACHE),
        'civil_officer_id': _read_u16(mv, CITY_RT_OFFICE_CODE3_CACHE),
        'population': _read_u16(mv, CITY_RT_POPULATION_100),
        'gold': _read_u16(mv, CITY_RT_GOLD),
        'food': _read_u16(mv, CITY_RT_FOOD),
        'draft_pool': _read_u16(mv, CITY_RT_SOLDIERS_100),
        'force_id': _read_u8(mv, CITY_RT_OWNER_FORCE),
        'development': _read_u8(mv, CITY_RT_DEVELOPMENT),
        'flood_control': _read_u8(mv, CITY_RT_FLOOD),
        'commerce': _read_u8(mv, CITY_RT_COMMERCE),
        'tech': _read_u8(mv, CITY_RT_TECH),
        'city_class': _read_u8(mv, CITY_RT_CITY_CLASS),
        'loyalty_people': _read_u8(mv, CITY_RT_PEOPLE_LOYALTY),
        'toboku': _read_u8(mv, CITY_RT_TOBOKU),
        'sanzoku': _read_u8(mv, CITY_RT_SANZOKU),
        'crossbows': _read_u16(mv, CITY_RT_XBOW),
        'strong_crossbows': _read_u16(mv, CITY_RT_STRONG_XBOW),
        'horses': _read_u16(mv, CITY_RT_HORSE),
        'auto_crossbows': _read_u16(mv, CITY_RT_AUTO_XBOW),
        'catapults': _read_u8(mv, CITY_RT_CATAPULT),
        'battering_rams': _read_u8(mv, CITY_RT_RAM),
        'rice_sell_rate': _read_u8(mv, CITY_RT_RICE_SELL_RATE),
        'rice_buy_rate': _read_u8(mv, CITY_RT_RICE_BUY_RATE),
        'xbow_price': _read_u8(mv, CITY_RT_XBOW_PRICE),
        'strong_xbow_price': _read_u8(mv, CITY_RT_STRONG_XBOW_PRICE),
        'horse_price': _read_u8(mv, CITY_RT_HORSE_PRICE),
        'manufacture_count': _read_u16(mv, CITY_RT_MANUFACTURE_COUNT),
        'rice_sell_quota': _read_u16(mv, CITY_RT_RICE_SELL_QUOTA),
        'rice_buy_quota': _read_u16(mv, CITY_RT_RICE_BUY_QUOTA),
        'horse_quota': _read_u16(mv, CITY_RT_HORSE_QUOTA),
        'xbow_quota': _read_u16(mv, CITY_RT_XBOW_QUOTA),
        'strong_xbow_quota': _read_u16(mv, CITY_RT_STRONG_XBOW_QUOTA),
        'merchant_bits': _read_u16(mv, CITY_RT_MERCHANT_BITS),
        'runtime_flags_58': _read_u16(mv, CITY_RT_RUNTIME_FLAGS_58),
        'delegate_type': _gba_delegate_decode(_read_u16(mv, CITY_RT_MERCHANT_BITS), _read_u16(mv, CITY_RT_RUNTIME_FLAGS_58))[0],
        'gba_delegate_mode': _gba_delegate_decode(_read_u16(mv, CITY_RT_MERCHANT_BITS), _read_u16(mv, CITY_RT_RUNTIME_FLAGS_58))[1],
        'runtime_5a': _read_u16(mv, CITY_RT_RUNTIME_5A),
        'gba_runtime_tail_5a': _read_u16(mv, CITY_RT_RUNTIME_5A),
    }
    for domain_index, kind in enumerate(CITY_POLICY_KINDS):
        decoded[f'policy_{kind}_investment'] = _read_u16(mv, CITY_RT_POLICY_INVEST_BASE + domain_index * 2)
        decoded[f'policy_{kind}_officer1_id'] = _read_u16(mv, CITY_RT_POLICY_OFFICER_BASE + domain_index * 4 + 0)
        decoded[f'policy_{kind}_officer2_id'] = _read_u16(mv, CITY_RT_POLICY_OFFICER_BASE + domain_index * 4 + 2)
    return decoded


def decode_gba_city_runtime_table(raw_table: bytes | bytearray | memoryview) -> list[dict[str, int]]:
    """Decode a contiguous 43*0x5C city runtime table."""
    raw = memoryview(raw_table)
    if len(raw) < GBA_CITY_RUNTIME_TABLE_SIZE:
        raise ValueError(f'city runtime table needs {GBA_CITY_RUNTIME_TABLE_SIZE} bytes, got {len(raw)}')
    return [
        decode_gba_city_runtime_record(raw[i * GBA_CITY_RUNTIME_STRIDE:(i + 1) * GBA_CITY_RUNTIME_STRIDE], city_id=i)
        for i in range(GBA_CITY_RUNTIME_COUNT)
    ]


def apply_gba_city_runtime_record(city: City, raw: bytes | bytearray | memoryview) -> None:
    """Apply a raw GBA city runtime record to an existing Python City object."""
    d = decode_gba_city_runtime_record(raw, city_id=int(getattr(city, 'id', -1)))
    for attr in (
        'population', 'gold', 'food', 'draft_pool', 'development', 'flood_control',
        'commerce', 'tech', 'city_class', 'loyalty_people', 'crossbows',
        'strong_crossbows', 'horses', 'auto_crossbows', 'catapults',
        'battering_rams', 'rice_sell_rate', 'rice_buy_rate', 'xbow_price',
        'strong_xbow_price', 'horse_price', 'manufacture_count',
        'rice_sell_quota', 'rice_buy_quota', 'horse_quota', 'xbow_quota',
        'strong_xbow_quota', 'merchant_bits', 'runtime_flags_58',
        'delegate_type', 'gba_delegate_mode',
    ):
        setattr(city, attr, int(d[attr]))
    city.force_id = -1 if int(d['force_id']) == 0xFF else int(d['force_id'])
    city.next_owned_city_id = -1 if int(d['next_owned_city_id']) == 0xFF else int(d['next_owned_city_id'])
    city.head_owned_officer_id = -1 if int(d['head_owned_officer_id']) == 0xFFFF else int(d['head_owned_officer_id'])
    city.head_slot5_ff_officer_id = -1 if int(d['head_slot5_ff_officer_id']) == 0xFFFF else int(d['head_slot5_ff_officer_id'])
    city.head_slot6_ff_officer_id = -1 if int(d['head_slot6_ff_officer_id']) == 0xFFFF else int(d['head_slot6_ff_officer_id'])
    city.head_captive_officer_id = -1 if int(d['head_captive_officer_id']) == 0xFFFF else int(d['head_captive_officer_id'])
    city.frontier_tribe_slot_link_id = -1 if int(d['frontier_tribe_slot_link_id']) == 0xFF else int(d['frontier_tribe_slot_link_id'])
    city.city_military_advisor_cache_id = -1 if int(d['military_advisor_id']) == 0xFFFF else int(d['military_advisor_id'])
    city.city_civil_officer_cache_id = -1 if int(d['civil_officer_id']) == 0xFFFF else int(d['civil_officer_id'])
    city.gba_runtime_raw_record = bytes(memoryview(raw)[:GBA_CITY_RUNTIME_STRIDE])
    city.gba_runtime_tail_5a = int(d['runtime_5a'])
    # Keep a canonical field for older ad-hoc diagnostics.
    city.runtime_5a = int(d['runtime_5a'])
    city.toboku = int(d['toboku'])
    city.sanzoku = int(d['sanzoku'])
    # Keep the older raw aliases synchronized for existing display/command code.
    city.toboku = int(d['toboku'])
    city.sanzoku = int(d['sanzoku'])

    tasks: list[CityPolicyTask] = []
    for kind in CITY_POLICY_KINDS:
        inv = int(d[f'policy_{kind}_investment'])
        o1 = int(d[f'policy_{kind}_officer1_id'])
        o2 = int(d[f'policy_{kind}_officer2_id'])
        tasks.append(
            CityPolicyTask(
                kind=int(kind),
                investment=max(0, min(CITY_POLICY_INVESTMENT_MAX, inv)),
                officer1_id=-1 if o1 == 0xFFFF else o1,
                officer2_id=-1 if o2 == 0xFFFF else o2,
            )
        )
    city.policy_tasks = tasks


def diff_gba_city_runtime_table(state: GameState, raw_table: bytes | bytearray | memoryview) -> list[GbaCityRuntimeMismatch]:
    """Diff Python state against a raw GBA 43-city runtime table.

    ``expected`` means bytes produced from the Python state; ``actual`` means the
    supplied ROM/emulator memory bytes.
    """
    expected = encode_gba_city_runtime_table(state)
    actual = bytes(raw_table[:GBA_CITY_RUNTIME_TABLE_SIZE])
    if len(actual) < GBA_CITY_RUNTIME_TABLE_SIZE:
        raise ValueError(f'raw table too short: {len(actual)}')

    field_specs: tuple[tuple[int, int, str], ...] = (
        (CITY_RT_NEXT_OWNED_CITY, 1, 'next_owned_city_id'),
        (CITY_RT_HEAD_OWNED_OFFICER, 2, 'head_owned_officer_id'),
        (CITY_RT_HEAD_SLOT5_FF_OFFICER, 2, 'head_slot5_ff_officer_id'),
        (CITY_RT_HEAD_SLOT6_FF_OFFICER, 2, 'head_slot6_ff_officer_id'),
        (CITY_RT_HEAD_CAPTIVE_OFFICER, 2, 'head_captive_officer_id'),
        (CITY_RT_FRONTIER_TRIBE_LINK, 1, 'frontier_tribe_slot_link_id'),
        (CITY_RT_OFFICE_CODE2_CACHE, 2, 'military_advisor_id'),
        (CITY_RT_OFFICE_CODE3_CACHE, 2, 'civil_officer_id'),
        (CITY_RT_POPULATION_100, 2, 'population'),
        (CITY_RT_GOLD, 2, 'gold'),
        (CITY_RT_FOOD, 2, 'food'),
        (CITY_RT_SOLDIERS_100, 2, 'draft_pool'),
        (CITY_RT_OWNER_FORCE, 1, 'force_id'),
        (CITY_RT_DEVELOPMENT, 1, 'development'),
        (CITY_RT_FLOOD, 1, 'flood_control'),
        (CITY_RT_COMMERCE, 1, 'commerce'),
        (CITY_RT_TECH, 1, 'tech'),
        (CITY_RT_CITY_CLASS, 1, 'city_class'),
        (CITY_RT_PEOPLE_LOYALTY, 1, 'loyalty_people'),
        (CITY_RT_TOBOKU, 1, 'toboku'),
        (CITY_RT_SANZOKU, 1, 'sanzoku'),
        (CITY_RT_XBOW, 2, 'crossbows'),
        (CITY_RT_STRONG_XBOW, 2, 'strong_crossbows'),
        (CITY_RT_HORSE, 2, 'horses'),
        (CITY_RT_AUTO_XBOW, 2, 'auto_crossbows'),
        (CITY_RT_CATAPULT, 1, 'catapults'),
        (CITY_RT_RAM, 1, 'battering_rams'),
        (CITY_RT_RICE_SELL_RATE, 1, 'rice_sell_rate'),
        (CITY_RT_RICE_BUY_RATE, 1, 'rice_buy_rate'),
        (CITY_RT_XBOW_PRICE, 1, 'xbow_price'),
        (CITY_RT_STRONG_XBOW_PRICE, 1, 'strong_xbow_price'),
        (CITY_RT_HORSE_PRICE, 1, 'horse_price'),
        (CITY_RT_MANUFACTURE_COUNT, 2, 'manufacture_count'),
        (CITY_RT_RICE_SELL_QUOTA, 2, 'rice_sell_quota'),
        (CITY_RT_RICE_BUY_QUOTA, 2, 'rice_buy_quota'),
        (CITY_RT_HORSE_QUOTA, 2, 'horse_quota'),
        (CITY_RT_XBOW_QUOTA, 2, 'xbow_quota'),
        (CITY_RT_STRONG_XBOW_QUOTA, 2, 'strong_xbow_quota'),
        (CITY_RT_MERCHANT_BITS, 2, 'merchant_bits'),
        (CITY_RT_RUNTIME_FLAGS_58, 2, 'runtime_flags_58'),
        (CITY_RT_RUNTIME_5A, 2, 'gba_runtime_tail_5a'),
    )
    for domain_index, kind in enumerate(CITY_POLICY_KINDS):
        field_specs += (
            (CITY_RT_POLICY_INVEST_BASE + domain_index * 2, 2, f'policy_{kind}_investment'),
            (CITY_RT_POLICY_OFFICER_BASE + domain_index * 4 + 0, 2, f'policy_{kind}_officer1_id'),
            (CITY_RT_POLICY_OFFICER_BASE + domain_index * 4 + 2, 2, f'policy_{kind}_officer2_id'),
        )

    mismatches: list[GbaCityRuntimeMismatch] = []
    for city_id in range(GBA_CITY_RUNTIME_COUNT):
        base = city_id * GBA_CITY_RUNTIME_STRIDE
        for offset, width, name in field_specs:
            e = expected[base + offset] if width == 1 else struct.unpack_from('<H', expected, base + offset)[0]
            a = actual[base + offset] if width == 1 else struct.unpack_from('<H', actual, base + offset)[0]
            if e != a:
                mismatches.append(GbaCityRuntimeMismatch(city_id, offset, name, e, a, width))
    return mismatches


def describe_gba_city_runtime_diff(mismatches: Sequence[GbaCityRuntimeMismatch], *, limit: int = 40) -> list[str]:
    """Human-readable diff lines for UI/tests."""
    lines: list[str] = []
    total = len(mismatches)
    for item in list(mismatches)[:max(0, int(limit))]:
        lines.append(item.describe())
    if total > len(lines):
        lines.append(f'... {total - len(lines)} more mismatch(es)')
    if not lines:
        lines.append('GBA city runtime table: byte-exact match')
    return lines


# ---------------------------------------------------------------------------
# ROM byte helpers / tiny Thumb BL scanner for direct decompilation work
# ---------------------------------------------------------------------------

def candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / 'Sangokushi (Japan).gba',
        here.parent.parent / 'Sangokushi (Japan).gba',
        here.parent.parent.parent / 'Sangokushi (Japan).gba',
        Path('/mnt/data/Sangokushi (Japan).gba'),
    ]


def load_gba_rom(path: str | Path | None = None) -> bytes:
    if path is not None:
        return Path(path).read_bytes()
    for candidate in candidate_gba_rom_paths():
        if candidate.is_file():
            return candidate.read_bytes()
    raise FileNotFoundError('Sangokushi (Japan).gba not found')


def va_to_rom_offset(addr: int) -> int:
    return int(addr) - GBA_ROM_BASE


def read_rom_u8(rom: bytes, addr: int) -> int:
    return int(rom[va_to_rom_offset(addr)]) & 0xFF


def read_rom_u16(rom: bytes, addr: int) -> int:
    return struct.unpack_from('<H', rom, va_to_rom_offset(addr))[0]


def read_rom_u32(rom: bytes, addr: int) -> int:
    return struct.unpack_from('<I', rom, va_to_rom_offset(addr))[0]


def extract_static_city_table(rom: bytes | None = None) -> bytes:
    if rom is None and _assets is not None:
        table = _assets.read_static_city_table()
        if table is not None:
            expected = GBA_STATIC_CITY_COUNT * GBA_STATIC_CITY_RECORD_STRIDE
            if len(table) < expected:
                raise ValueError("extracted static city table is truncated")
            return bytes(table[:expected])
    rom = load_gba_rom() if rom is None else bytes(rom)
    off = va_to_rom_offset(GBA_STATIC_CITY_TABLE_BASE)
    size = GBA_STATIC_CITY_COUNT * GBA_STATIC_CITY_RECORD_STRIDE
    return bytes(rom[off:off + size])


def thumb_bl_target(first_halfword_addr: int, hi: int, lo: int) -> Optional[int]:
    """Decode a Thumb-1 BL pair target, or return None if the pair is not BL.

    GBA code is ARMv4T Thumb.  This scans the classic two-halfword BL encoding:
      first halfword  : 11110xxxxxxxxxxx
      second halfword : 11111xxxxxxxxxxx
    """
    hi = int(hi) & 0xFFFF
    lo = int(lo) & 0xFFFF
    if (hi & 0xF800) != 0xF000 or (lo & 0xF800) != 0xF800:
        return None
    offset = ((hi & 0x07FF) << 12) | ((lo & 0x07FF) << 1)
    # Sign-extend 23-bit signed offset.
    if offset & (1 << 22):
        offset -= 1 << 23
    return (int(first_halfword_addr) + 4 + offset) & 0xFFFFFFFF


def scan_thumb_bl_call_sites(
    target_addr: int,
    *,
    rom: bytes | None = None,
    search_start: int = GBA_ROM_BASE,
    search_end: int | None = None,
) -> tuple[int, ...]:
    """Find raw Thumb BL call-sites to a target address without Capstone."""
    rom = load_gba_rom() if rom is None else bytes(rom)
    target = int(target_addr) & 0xFFFFFFFF
    if search_end is None:
        search_end = GBA_ROM_BASE + len(rom)
    start_off = max(0, va_to_rom_offset(search_start))
    end_off = min(len(rom), va_to_rom_offset(search_end))
    sites: list[int] = []
    for off in range(start_off, max(start_off, end_off - 3), 2):
        hi = struct.unpack_from('<H', rom, off)[0]
        lo = struct.unpack_from('<H', rom, off + 2)[0]
        site_addr = GBA_ROM_BASE + off
        dest = thumb_bl_target(site_addr, hi, lo)
        if dest == target:
            sites.append(site_addr)
    return tuple(sites)


def dump_rom_bytes(addr: int, size: int, *, rom: bytes | None = None) -> bytes:
    rom = load_gba_rom() if rom is None else bytes(rom)
    off = va_to_rom_offset(addr)
    return bytes(rom[off:off + max(0, int(size))])


def make_decomp_anchor(addr: int, *, size: int = 0x40, name: str | None = None, rom: bytes | None = None) -> dict[str, object]:
    """Return a compact, serializable ROM-byte anchor for a function under trace."""
    rom = load_gba_rom() if rom is None else bytes(rom)
    blob = dump_rom_bytes(addr, size, rom=rom)
    return {
        'name': name or f'sub_{int(addr):08X}',
        'addr': int(addr),
        'size': len(blob),
        'bytes_hex': blob.hex(),
        'bl_call_sites': tuple(scan_thumb_bl_call_sites(int(addr), rom=rom)),
    }

# ---------------------------------------------------------------------------
# Force runtime encode/decode/apply/diff
# ---------------------------------------------------------------------------
# GBA force/special-slot runtime table, confirmed in the GBA notes:
#   base  = 0x020194FC
#   count = 25 slots (0..20 normal forces, 21..24 frontier/special slots)
#   stride= 0x38
# Only the fields that are currently pinned by ROM evidence are overlaid below;
# callers may pass/persist raw records to preserve still-unknown bytes.

GBA_FORCE_RUNTIME_BASE = 0x020194FC
GBA_FORCE_RUNTIME_COUNT = 25
GBA_NORMAL_FORCE_COUNT = 21
GBA_FORCE_RUNTIME_STRIDE = 0x38
GBA_FORCE_RUNTIME_TABLE_SIZE = GBA_FORCE_RUNTIME_COUNT * GBA_FORCE_RUNTIME_STRIDE

FORCE_RT_HEAD_OFFICER = 0x00          # u16
FORCE_RT_HEAD_CITY = 0x02             # u8
FORCE_RT_COM_ALLIANCE_TARGET_FORCE = 0x08 # u8, read by 0x08060A88
FORCE_RT_COM_ATTACK_TARGET_FORCE = 0x09  # u8, read by 0x08060AD8
FORCE_RT_BREAK_ALLIANCE_MARKER_0A = 0x0A # u8, 破棄 writes 36
FORCE_RT_BREAK_ALLIANCE_MARKER_VALUE = 36
FORCE_RT_COMPOSITE_SUMMARY = 0x0C     # u16, rebuilt by 0x08061B4C
FORCE_RT_RELATION_BASE = 0x0E         # 21*u8 directed relation bytes
FORCE_RT_TARGET_FORCE = 0x23          # u8
FORCE_RT_TARGET_CITY = 0x24           # u8
FORCE_RT_WANDERING_CITY = 0x2A        # u8
FORCE_RT_WANDERING_GOLD = 0x2C        # u16
FORCE_RT_WANDERING_FOOD = 0x2E        # u16
FORCE_RT_WANDERING_METRIC = 0x30      # u16
FORCE_RT_WANDERING_SANZOKU = 0x32     # u16 copy of city +0x20
FORCE_RT_WANDERING_TOBOKU = 0x34      # u16 copy of city +0x1F
FORCE_RT_DESCRIPTOR_36 = 0x36         # u16, joint-op/diplomacy descriptor field


@dataclass(frozen=True)
class GbaForceRuntimeMismatch:
    """One field/byte mismatch between Python state and a raw GBA force table."""

    force_id: int
    offset: int
    field: str
    expected: int
    actual: int
    width: int

    def describe(self) -> str:
        exp = f"0x{self.expected:0{self.width * 2}X}"
        act = f"0x{self.actual:0{self.width * 2}X}"
        return f"force {self.force_id:02d} +0x{self.offset:02X} {self.field}: expected {exp}, actual {act}"


def _raw_attr_bytes(obj: object, names: Sequence[str], size: int) -> bytes | None:
    for name in names:
        raw = getattr(obj, name, b'') if obj is not None else b''
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b''
        if isinstance(raw, bytearray):
            raw = bytes(raw)
        if isinstance(raw, bytes) and len(raw) >= int(size):
            return bytes(raw[:int(size)])
    return None


def _force_attr(force: Force, *names: str, default: int = 0) -> int:
    for name in names:
        if hasattr(force, name):
            try:
                return int(getattr(force, name))
            except Exception:
                pass
    return int(default)


def _state_get_city(state: Optional[GameState], city_id: int):
    if state is None or int(city_id) < 0:
        return None
    getter = getattr(state, 'get_city', None)
    if callable(getter):
        return getter(int(city_id))
    for city in list(getattr(state, 'cities', []) or []):
        if int(getattr(city, 'id', -1)) == int(city_id):
            return city
    return None


def _force_head_officer_id(force: Force) -> int:
    explicit = _force_attr(force, 'head_officer_id', default=-1)
    if explicit >= 0:
        return explicit
    ruler = int(getattr(force, 'ruler_id', -1))
    if ruler >= 0:
        return ruler
    officers = [int(v) for v in list(getattr(force, 'officers', []) or [])]
    return officers[0] if officers else -1


def _force_head_city_id(force: Force) -> int:
    explicit = _force_attr(force, 'head_city_id', default=-1)
    if explicit >= 0:
        return explicit
    cap = int(getattr(force, 'capital_city_id', -1))
    if cap >= 0:
        return cap
    cities = [int(v) for v in list(getattr(force, 'cities', []) or [])]
    return cities[0] if cities else -1


def _force_relation_byte(force: Force, target: int) -> int:
    target = int(target)
    # Prefer a raw directed-relations dict if future code stores one; fall back
    # to the current high-level relation display dict.
    for attr in ('directed_relations',):
        m = getattr(force, attr, None)
        if isinstance(m, Mapping):
            for key in (target, str(target)):
                if key in m:
                    try:
                        return _u8(int(m[key]))
                    except Exception:
                        return 0
    return 0


def encode_gba_force_runtime_record(
    force: Force,
    state: Optional[GameState] = None,
    *,
    base_record: bytes | bytearray | memoryview | None = None,
) -> bytes:
    """Encode one Python Force into a 0x38-byte GBA force runtime record.

    Unknown bytes are preserved from ``base_record`` or from the force raw-record
    mirror when present.  Known offsets are then overlaid using GBA storage
    semantics.  This makes the result suitable for byte-to-byte diffing while the
    remaining force fields are still being decompiled.
    """
    if base_record is not None:
        if len(base_record) < GBA_FORCE_RUNTIME_STRIDE:
            raise ValueError(f'base_record must be at least 0x38 bytes, got {len(base_record)}')
        raw = bytearray(bytes(base_record[:GBA_FORCE_RUNTIME_STRIDE]))
    else:
        raw0 = _raw_attr_bytes(force, ('gba_runtime_raw_record', 'gba_runtime_raw_record', 'gba_force_raw_record'), GBA_FORCE_RUNTIME_STRIDE)
        raw = bytearray(raw0 if raw0 is not None else bytes(GBA_FORCE_RUNTIME_STRIDE))

    _write_u16(raw, FORCE_RT_HEAD_OFFICER, _sentinel_u16(_force_head_officer_id(force)))
    _write_u8(raw, FORCE_RT_HEAD_CITY, _sentinel_u8(_force_head_city_id(force)))
    _write_u8(raw, FORCE_RT_COM_ALLIANCE_TARGET_FORCE, _sentinel_u8(_force_attr(force, 'com_alliance_target_force_slot', default=-1)))
    _write_u8(raw, FORCE_RT_COM_ATTACK_TARGET_FORCE, _sentinel_u8(_force_attr(force, 'com_attack_target_force_slot', default=-1)))
    _write_u8(raw, FORCE_RT_BREAK_ALLIANCE_MARKER_0A, _force_attr(force, 'break_alliance_marker_0a', default=0))
    _write_u16(raw, FORCE_RT_COMPOSITE_SUMMARY, _force_attr(force, 'force_composite_summary', default=0))

    for target in range(GBA_NORMAL_FORCE_COUNT):
        _write_u8(raw, FORCE_RT_RELATION_BASE + target, _force_relation_byte(force, target))

    _write_u8(raw, FORCE_RT_TARGET_FORCE, _sentinel_u8(_force_attr(force, 'target_force_slot', 'gba_target_force_slot', default=-1)))
    _write_u8(raw, FORCE_RT_TARGET_CITY, _sentinel_u8(_force_attr(force, 'target_city_id', 'gba_target_city_id', default=-1)))
    _write_u8(raw, FORCE_RT_WANDERING_CITY, _sentinel_u8(_force_attr(force, 'wandering_pending_city_id', default=-1)))
    _write_u16(raw, FORCE_RT_WANDERING_GOLD, _force_attr(force, 'wandering_pending_city_gold', default=0))
    _write_u16(raw, FORCE_RT_WANDERING_FOOD, _force_attr(force, 'wandering_pending_city_food', default=0))
    _write_u16(raw, FORCE_RT_WANDERING_METRIC, _force_attr(force, 'wandering_pending_city_metric', default=0))
    _write_u16(raw, FORCE_RT_WANDERING_SANZOKU, _force_attr(force, 'wandering_pending_city_sanzoku', 'wandering_pending_city_sanzoku', default=0))
    _write_u16(raw, FORCE_RT_WANDERING_TOBOKU, _force_attr(force, 'wandering_pending_city_toboku', 'wandering_pending_city_toboku', default=0))
    _write_u16(raw, FORCE_RT_DESCRIPTOR_36, _force_attr(force, 'diplomacy_descriptor_field', 'joint_operation_descriptor', 'diplomacy_descriptor_field', 'diplomacy_descriptor_field', default=0))
    return bytes(raw)


def encode_gba_force_runtime_table(state: GameState, *, base_table: bytes | bytearray | memoryview | None = None) -> bytes:
    """Encode all 25 GBA force/special-slot runtime records."""
    by_id = {int(getattr(force, 'id', -1)): force for force in list(getattr(state, 'forces', []) or [])}
    out = bytearray()
    for slot in range(GBA_FORCE_RUNTIME_COUNT):
        force = by_id.get(slot)
        base_record = None
        if base_table is not None and len(base_table) >= (slot + 1) * GBA_FORCE_RUNTIME_STRIDE:
            base_record = base_table[slot * GBA_FORCE_RUNTIME_STRIDE:(slot + 1) * GBA_FORCE_RUNTIME_STRIDE]
        if force is None:
            out.extend(bytes(base_record) if base_record is not None else bytes(GBA_FORCE_RUNTIME_STRIDE))
        else:
            out.extend(encode_gba_force_runtime_record(force, state, base_record=base_record))
    return bytes(out)


def decode_gba_force_runtime_record(raw: bytes | bytearray | memoryview, *, force_id: int = -1) -> dict[str, int]:
    """Decode one 0x38-byte GBA force runtime record into known fields."""
    mv = memoryview(raw)
    if len(mv) < GBA_FORCE_RUNTIME_STRIDE:
        raise ValueError(f'force runtime record needs 0x38 bytes, got {len(mv)}')
    decoded: dict[str, int] = {
        'force_id': int(force_id),
        'head_officer_id': _read_u16(mv, FORCE_RT_HEAD_OFFICER),
        'head_city_id': _read_u8(mv, FORCE_RT_HEAD_CITY),
        'com_alliance_target_force_slot': _read_u8(mv, FORCE_RT_COM_ALLIANCE_TARGET_FORCE),
        'com_attack_target_force_slot': _read_u8(mv, FORCE_RT_COM_ATTACK_TARGET_FORCE),
        'break_alliance_marker_0a': _read_u8(mv, FORCE_RT_BREAK_ALLIANCE_MARKER_0A),
        'force_composite_summary': _read_u16(mv, FORCE_RT_COMPOSITE_SUMMARY),
        'target_force_slot': _read_u8(mv, FORCE_RT_TARGET_FORCE),
        'target_city_id': _read_u8(mv, FORCE_RT_TARGET_CITY),
        'wandering_pending_city_id': _read_u8(mv, FORCE_RT_WANDERING_CITY),
        'wandering_pending_city_gold': _read_u16(mv, FORCE_RT_WANDERING_GOLD),
        'wandering_pending_city_food': _read_u16(mv, FORCE_RT_WANDERING_FOOD),
        'wandering_pending_city_metric': _read_u16(mv, FORCE_RT_WANDERING_METRIC),
        'wandering_pending_city_sanzoku': _read_u16(mv, FORCE_RT_WANDERING_SANZOKU),
        'wandering_pending_city_toboku': _read_u16(mv, FORCE_RT_WANDERING_TOBOKU),
        'diplomacy_descriptor_field': _read_u16(mv, FORCE_RT_DESCRIPTOR_36),
    }
    for target in range(GBA_NORMAL_FORCE_COUNT):
        decoded[f'relation_{target}'] = _read_u8(mv, FORCE_RT_RELATION_BASE + target)
    return decoded


def decode_gba_force_runtime_table(raw_table: bytes | bytearray | memoryview) -> list[dict[str, int]]:
    """Decode a contiguous 25*0x38 force runtime table."""
    raw = memoryview(raw_table)
    if len(raw) < GBA_FORCE_RUNTIME_TABLE_SIZE:
        raise ValueError(f'force runtime table needs {GBA_FORCE_RUNTIME_TABLE_SIZE} bytes, got {len(raw)}')
    return [
        decode_gba_force_runtime_record(raw[i * GBA_FORCE_RUNTIME_STRIDE:(i + 1) * GBA_FORCE_RUNTIME_STRIDE], force_id=i)
        for i in range(GBA_FORCE_RUNTIME_COUNT)
    ]


def apply_gba_force_runtime_record(force: Force, raw: bytes | bytearray | memoryview) -> None:
    """Apply a raw GBA force runtime record to an existing Python Force object."""
    d = decode_gba_force_runtime_record(raw, force_id=int(getattr(force, 'id', -1)))
    force.head_officer_id = -1 if d['head_officer_id'] == 0xFFFF else int(d['head_officer_id'])
    force.head_city_id = -1 if d['head_city_id'] == 0xFF else int(d['head_city_id'])
    force.com_alliance_target_force_slot = -1 if d['com_alliance_target_force_slot'] == 0xFF else int(d['com_alliance_target_force_slot'])
    force.com_attack_target_force_slot = -1 if d['com_attack_target_force_slot'] == 0xFF else int(d['com_attack_target_force_slot'])
    force.break_alliance_marker_0a = int(d.get('break_alliance_marker_0a', 0))
    force.force_composite_summary = int(d['force_composite_summary'])
    force.target_force_slot = -1 if d['target_force_slot'] == 0xFF else int(d['target_force_slot'])
    force.target_city_id = -1 if d['target_city_id'] == 0xFF else int(d['target_city_id'])
    force.wandering_pending_city_id = -1 if d['wandering_pending_city_id'] == 0xFF else int(d['wandering_pending_city_id'])
    force.wandering_pending_city_gold = int(d['wandering_pending_city_gold'])
    force.wandering_pending_city_food = int(d['wandering_pending_city_food'])
    force.wandering_pending_city_metric = int(d['wandering_pending_city_metric'])
    force.wandering_pending_city_sanzoku = int(d['wandering_pending_city_sanzoku'])
    force.wandering_pending_city_toboku = int(d['wandering_pending_city_toboku'])
    force.diplomacy_descriptor_field = int(d['diplomacy_descriptor_field'])
    force.directed_relations = {target: int(d[f'relation_{target}']) for target in range(GBA_NORMAL_FORCE_COUNT)}
    force.gba_runtime_raw_record = bytes(raw[:GBA_FORCE_RUNTIME_STRIDE])


def diff_gba_force_runtime_table(state: GameState, raw_table: bytes | bytearray | memoryview) -> list[GbaForceRuntimeMismatch]:
    """Diff Python state against a raw GBA 25-slot force runtime table."""
    expected = encode_gba_force_runtime_table(state)
    actual = bytes(raw_table[:GBA_FORCE_RUNTIME_TABLE_SIZE])
    if len(actual) < GBA_FORCE_RUNTIME_TABLE_SIZE:
        raise ValueError(f'raw table too short: {len(actual)}')

    field_specs: list[tuple[int, int, str]] = [
        (FORCE_RT_HEAD_OFFICER, 2, 'head_officer_id'),
        (FORCE_RT_HEAD_CITY, 1, 'head_city_id'),
        (FORCE_RT_COM_ALLIANCE_TARGET_FORCE, 1, 'com_alliance_target_force_slot'),
        (FORCE_RT_COM_ATTACK_TARGET_FORCE, 1, 'com_attack_target_force_slot'),
        (FORCE_RT_BREAK_ALLIANCE_MARKER_0A, 1, 'break_alliance_marker_0a'),
        (FORCE_RT_COMPOSITE_SUMMARY, 2, 'force_composite_summary'),
        (FORCE_RT_TARGET_FORCE, 1, 'target_force_slot'),
        (FORCE_RT_TARGET_CITY, 1, 'target_city_id'),
        (FORCE_RT_WANDERING_CITY, 1, 'wandering_pending_city_id'),
        (FORCE_RT_WANDERING_GOLD, 2, 'wandering_pending_city_gold'),
        (FORCE_RT_WANDERING_FOOD, 2, 'wandering_pending_city_food'),
        (FORCE_RT_WANDERING_METRIC, 2, 'wandering_pending_city_metric'),
        (FORCE_RT_WANDERING_SANZOKU, 2, 'wandering_pending_city_sanzoku'),
        (FORCE_RT_WANDERING_TOBOKU, 2, 'wandering_pending_city_toboku'),
        (FORCE_RT_DESCRIPTOR_36, 2, 'diplomacy_descriptor_field'),
    ]
    for target in range(GBA_NORMAL_FORCE_COUNT):
        field_specs.append((FORCE_RT_RELATION_BASE + target, 1, f'relation_{target}'))

    mismatches: list[GbaForceRuntimeMismatch] = []
    for force_id in range(GBA_FORCE_RUNTIME_COUNT):
        base = force_id * GBA_FORCE_RUNTIME_STRIDE
        for offset, width, name in field_specs:
            e = expected[base + offset] if width == 1 else struct.unpack_from('<H', expected, base + offset)[0]
            a = actual[base + offset] if width == 1 else struct.unpack_from('<H', actual, base + offset)[0]
            if e != a:
                mismatches.append(GbaForceRuntimeMismatch(force_id, offset, name, e, a, width))
    return mismatches


def describe_gba_force_runtime_diff(mismatches: Sequence[GbaForceRuntimeMismatch], *, limit: int = 40) -> list[str]:
    """Human-readable force-table diff lines for UI/tests."""
    lines: list[str] = []
    total = len(mismatches)
    for item in list(mismatches)[:max(0, int(limit))]:
        lines.append(item.describe())
    if total > len(lines):
        lines.append(f'... {total - len(lines)} more mismatch(es)')
    if not lines:
        lines.append('GBA force runtime table: byte-exact match')
    return lines


# ---------------------------------------------------------------------------
# Officer runtime-A/runtime-B byte codecs
# ---------------------------------------------------------------------------
# These cover confirmed fields only and preserve unknown bytes from per-officer
# raw mirrors when present.  They are enough to build/diff the save-payload
# sections copied from 0x02013A88 and 0x020159C8.

GBA_OFFICER_RUNTIME_A_BASE = 0x02013A88
GBA_OFFICER_RUNTIME_A_STRIDE = 0x14
GBA_OFFICER_RUNTIME_A_COUNT = 400
GBA_OFFICER_RUNTIME_A_TABLE_SIZE = GBA_OFFICER_RUNTIME_A_COUNT * GBA_OFFICER_RUNTIME_A_STRIDE

GBA_OFFICER_RUNTIME_B_BASE = 0x020159C8
GBA_OFFICER_RUNTIME_B_STRIDE = 0x1C
GBA_OFFICER_RUNTIME_B_COUNT = 400
GBA_OFFICER_RUNTIME_B_TABLE_SIZE = GBA_OFFICER_RUNTIME_B_COUNT * GBA_OFFICER_RUNTIME_B_STRIDE

OFFA_NEXT_OFFICER = 0x00
OFFA_LOYALTY = 0x08
OFFA_CAPABILITY_DWORD = 0x0C
OFFA_FLAGS_OFFICE_WORD = 0x10
OFFA_PROFILE_INDEX = 0x12

OFFB_SELECTOR_BYTE = 0x03
OFFB_TIMED_TASK_MONTH_BYTE = 0x04
OFFB_AREA_ID = 0x05
OFFB_CITY4_SIDE_EFFECT = 0x06
OFFB_BATTLE_COST_BYTE = 0x07
OFFB_STATUS_B09 = 0x09
OFFB_MODE_NEXT_OFFICER = 0x0C
OFFB_LINKED_NEXT_OFFICER = 0x0E
OFFB_B12 = 0x12
OFFB_B14 = 0x14
OFFB_B15 = 0x15
OFFB_B16 = 0x16
OFFB_B17 = 0x17
OFFB_B18 = 0x18
OFFB_FLAGS1A = 0x1A


def _officer_attr(officer: Officer, *names: str, default: int = 0) -> int:
    for name in names:
        if hasattr(officer, name):
            try:
                return int(getattr(officer, name))
            except Exception:
                pass
    return int(default)


def _officer_next_in_force(state: Optional[GameState], officer: Officer) -> int:
    explicit = _officer_attr(officer, 'gba_runtime_a_next_officer_id', 'next_officer_id', default=-1)
    if explicit >= 0:
        return explicit
    if state is None:
        return -1
    fid = int(getattr(officer, 'force_id', -1))
    if fid < 0:
        return -1
    force = None
    getter = getattr(state, 'get_force', None)
    if callable(getter):
        force = getter(fid)
    if force is None:
        for f in list(getattr(state, 'forces', []) or []):
            if int(getattr(f, 'id', -1)) == fid:
                force = f
                break
    if force is None:
        return -1
    ids = [int(v) for v in list(getattr(force, 'officers', []) or [])]
    try:
        idx = ids.index(int(getattr(officer, 'id', -1)))
    except ValueError:
        return -1
    return ids[idx + 1] if idx + 1 < len(ids) else -1


def _officer_by_table_index(state: Optional[GameState], index: int):
    # Runtime tables are id-addressable over the documented active 1..400 range.
    # A previous smoke helper tried the raw 0-based table index before ``index+1``;
    # that could alias table slot 1 back to officer id 1 and break full staged
    # snapshot diff closure after hydrate→repack.  Prefer the native id-domain
    # first, then keep the 0-based synthetic fallback only for tests that omit
    # normal GBA officer ids.
    if state is None:
        return None
    idx = int(index)
    oid_candidates = (idx + 1, idx)
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        for oid in oid_candidates:
            off = getter(oid)
            if off is not None:
                return off
    for oid in oid_candidates:
        for off in list(getattr(state, 'officers', []) or []):
            if int(getattr(off, 'id', -9999)) == int(oid):
                return off
    return None


def encode_gba_officer_runtime_a_record(
    officer: Officer,
    state: Optional[GameState] = None,
    *,
    table_index: Optional[int] = None,
    base_record: bytes | bytearray | memoryview | None = None,
) -> bytes:
    """Encode one confirmed runtime-A record while preserving unknown bytes."""
    if base_record is not None:
        if len(base_record) < GBA_OFFICER_RUNTIME_A_STRIDE:
            raise ValueError(f'base_record must be at least 0x14 bytes, got {len(base_record)}')
        raw = bytearray(bytes(base_record[:GBA_OFFICER_RUNTIME_A_STRIDE]))
    else:
        raw0 = _raw_attr_bytes(officer, ('gba_runtime_a_raw_record', 'runtime_a_raw_record'), GBA_OFFICER_RUNTIME_A_STRIDE)
        raw = bytearray(raw0 if raw0 is not None else bytes(GBA_OFFICER_RUNTIME_A_STRIDE))

    _write_u16(raw, OFFA_NEXT_OFFICER, _sentinel_u16(_officer_next_in_force(state, officer)))
    _write_u8(raw, OFFA_LOYALTY, _officer_attr(officer, 'loyalty', default=0))
    cap = _officer_attr(officer, 'gba_runtime_a_capability_flags', 'battle_capability_dword', 'runtime_capability_dword', default=0)
    struct.pack_into('<I', raw, OFFA_CAPABILITY_DWORD, max(0, int(cap)) & 0xFFFFFFFF)
    _write_u16(raw, OFFA_FLAGS_OFFICE_WORD, _officer_attr(officer, 'item_flags', 'runtime_a_flags_office_word', default=0))
    profile_index = _officer_attr(officer, 'gba_profile_index', 'profile_index', default=-1)
    if profile_index < 0:
        profile_index = int(getattr(officer, 'id', 0 if table_index is None else table_index))
    _write_u16(raw, OFFA_PROFILE_INDEX, profile_index)
    return bytes(raw)


def encode_gba_officer_runtime_a_table(state: GameState, *, base_table: bytes | bytearray | memoryview | None = None) -> bytes:
    """Encode the 400-record runtime-A table section."""
    out = bytearray()
    for idx in range(GBA_OFFICER_RUNTIME_A_COUNT):
        off = _officer_by_table_index(state, idx)
        base_record = None
        if base_table is not None and len(base_table) >= (idx + 1) * GBA_OFFICER_RUNTIME_A_STRIDE:
            base_record = base_table[idx * GBA_OFFICER_RUNTIME_A_STRIDE:(idx + 1) * GBA_OFFICER_RUNTIME_A_STRIDE]
        if off is None:
            out.extend(bytes(base_record) if base_record is not None else bytes(GBA_OFFICER_RUNTIME_A_STRIDE))
        else:
            out.extend(encode_gba_officer_runtime_a_record(off, state, table_index=idx, base_record=base_record))
    return bytes(out)


def encode_gba_officer_runtime_b_record(
    officer: Officer,
    *,
    base_record: bytes | bytearray | memoryview | None = None,
) -> bytes:
    """Encode one confirmed runtime-B record while preserving unknown bytes."""
    if base_record is not None:
        if len(base_record) < GBA_OFFICER_RUNTIME_B_STRIDE:
            raise ValueError(f'base_record must be at least 0x1C bytes, got {len(base_record)}')
        raw = bytearray(bytes(base_record[:GBA_OFFICER_RUNTIME_B_STRIDE]))
    else:
        raw0 = _raw_attr_bytes(officer, ('gba_runtime_b_raw_record', 'runtime_b_raw_record'), GBA_OFFICER_RUNTIME_B_STRIDE)
        raw = bytearray(raw0 if raw0 is not None else bytes(GBA_OFFICER_RUNTIME_B_STRIDE))

    _write_u8(raw, OFFB_SELECTOR_BYTE, _officer_attr(officer, 'status_b03', default=0xFF))
    _write_u8(raw, OFFB_TIMED_TASK_MONTH_BYTE, _officer_attr(officer, 'status_b04', default=0))
    _write_u8(raw, OFFB_AREA_ID, _officer_attr(officer, 'assigned_area_id', 'status_b05', default=0xFF))
    _write_u8(raw, OFFB_CITY4_SIDE_EFFECT, _officer_attr(officer, 'city4_monthly_gain_side_effect', 'city4_monthly_gain_side_effect_byte', 'civil_experience', default=0))
    _write_u8(raw, OFFB_BATTLE_COST_BYTE, _officer_attr(officer, 'battle_side_cost_byte', 'battle_runtime_b07', default=0))
    _write_u8(raw, OFFB_STATUS_B09, _officer_attr(officer, 'status_b09', default=0xFF))
    _write_u16(raw, OFFB_MODE_NEXT_OFFICER, _sentinel_u16(_officer_attr(officer, 'battle_runtime_mode_next_officer_id', default=-1)))
    _write_u16(raw, OFFB_LINKED_NEXT_OFFICER, _sentinel_u16(_officer_attr(officer, 'linked_next_officer_id', default=-1)))
    _write_u16(raw, OFFB_B12, _sentinel_u16(_officer_attr(officer, 'battle_runtime_b12', default=-1)))
    for off_pos, attr, default in (
        (OFFB_B14, 'battle_runtime_b14', -1),
        (OFFB_B15, 'battle_runtime_b15', -1),
        (OFFB_B16, 'battle_runtime_b16', 0),
        (OFFB_B17, 'battle_runtime_b17', 0),
        (OFFB_B18, 'battle_runtime_b18', 0),
    ):
        value = _officer_attr(officer, attr, default=default)
        _write_u8(raw, off_pos, 0xFF if value < 0 else value)
    _write_u16(raw, OFFB_FLAGS1A, _sentinel_u16(_officer_attr(officer, 'battle_runtime_flags1a', default=-1)))
    return bytes(raw)


def encode_gba_officer_runtime_b_table(state: GameState, *, base_table: bytes | bytearray | memoryview | None = None) -> bytes:
    """Encode the 400-record runtime-B table section."""
    out = bytearray()
    for idx in range(GBA_OFFICER_RUNTIME_B_COUNT):
        off = _officer_by_table_index(state, idx)
        base_record = None
        if base_table is not None and len(base_table) >= (idx + 1) * GBA_OFFICER_RUNTIME_B_STRIDE:
            base_record = base_table[idx * GBA_OFFICER_RUNTIME_B_STRIDE:(idx + 1) * GBA_OFFICER_RUNTIME_B_STRIDE]
        if off is None:
            out.extend(bytes(base_record) if base_record is not None else bytes(GBA_OFFICER_RUNTIME_B_STRIDE))
        else:
            out.extend(encode_gba_officer_runtime_b_record(off, base_record=base_record))
    return bytes(out)
