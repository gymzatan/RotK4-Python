"""GBA local-war battle init-work and runtime-B projection helpers.

This module models the confirmed pre-scene battle initialization surface without
claiming that the full local-war engine is complete.

Grounded anchors:
- `0x020221FC` is the 0x280-byte battle init work block.
- `base+0x10 .. base+0x160` holds 22 officer-addressable 0x10-byte entries.
- entry fields: +0x00 anchor, +0x02 packed descriptor, +0x04 aux/pointer,
  +0x08 officer id, +0x0A active/materialized flag, +0x0C processed flag.
- runtime-B battle coordinates live at +0x0A/+0x0B, troop gauge at +0x12,
  and +0x1A carries low-3-bit unit type plus bits 8..10 battle class.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Iterable, Mapping, Sequence, Any

try:  # package layout
    from .structures import GameState, BattleState, Officer
except Exception:  # pragma: no cover - standalone uploaded-file layout
    try:
        from structures import GameState, BattleState, Officer  # type: ignore
    except Exception:
        GameState = object  # type: ignore[assignment]
        BattleState = object  # type: ignore[assignment]
        Officer = object  # type: ignore[assignment]


GBA_BATTLE_INIT_WORK_BASE = 0x020221FC
GBA_BATTLE_INIT_WORK_SIZE = 0x280
GBA_BATTLE_INIT_POWER_ON_ARM_ENTRY_ADDR = 0x080000C0
GBA_BATTLE_INIT_POWER_ON_THUMB_ENTRY_ADDR = 0x0807F55C
GBA_BATTLE_INIT_POWER_ON_EWRAM_CLEAR_ADDR = 0x0800020C
GBA_BATTLE_INIT_POWER_ON_EWRAM_CLEAR_END_ADDR = 0x08000242
GBA_BATTLE_INIT_POWER_ON_EWRAM_BASE = 0x02000000
GBA_BATTLE_INIT_POWER_ON_EWRAM_SIZE = 0x40000
GBA_BATTLE_INIT_POWER_ON_DMA3_BASE = 0x040000D4
GBA_BATTLE_INIT_POWER_ON_DMA3_CONTROL = 0x85010000
GBA_BATTLE_INIT_POWER_ON_CLEAR_SHA256 = "43c9e3ecec90e9d032136b969bb4733f0c798a167d7e38c6a909df145d8835a1"
GBA_BATTLE_CURRENT_WORK_BASE = 0x0200F450
GBA_BATTLE_CURRENT_WORK_SIZE = 0x1F8
GBA_BATTLE_CURRENT_WORK_FRESH_INIT_ADDR = 0x08047578
GBA_BATTLE_CURRENT_WORK_FRESH_INIT_END_ADDR = 0x08047668
GBA_BATTLE_CURRENT_WORK_FRESH_INIT_SHA256 = "f09d01a6209a309aabe453218b19548ece1b76ee3c01a2b4cc6d9b8c498df882"
GBA_BATTLE_CURRENT_WORK_MODE_HEAD_CACHE_ADDR = 0x080410C0
GBA_BATTLE_CURRENT_WORK_OCCUPANCY_CLEAR_ADDR = 0x08040C58
GBA_BATTLE_CURRENT_WORK_OCCUPANCY_REBUILD_ADDR = 0x08040C7C
GBA_BATTLE_CURRENT_WORK_OCCUPANCY_WRAPPER_ADDR = 0x08040DE8
GBA_BATTLE_CURRENT_WORK_TAIL_CLEAR_ADDR = 0x0803F428
GBA_BATTLE_CURRENT_WORK_DEPLOY_APPLY_ADDR = 0x08047770
GBA_BATTLE_CURRENT_WORK_OCCUPANT_SETTER_ADDR = 0x0803E078
GBA_BATTLE_CURRENT_WORK_OCCUPANCY_OFFSET = 0x16
GBA_BATTLE_CURRENT_WORK_OCCUPANCY_COUNT = 20 * 11
GBA_BATTLE_CURRENT_WORK_SIEGE_SIDE_TABLE_ADDR = 0x0827E138
GBA_BATTLE_CURRENT_WORK_SIEGE_SIDE_TABLE: tuple[int, ...] = (
    0x00D7, 0x0040, 0x00D8, 0x0057, 0x002D, 0x0020, 0x0000, 0x0000,
    0x0001, 0x0001, 0x0000, 0xFFFF, 0xFFFF, 0x0000, 0x0001, 0x0002,
)
GBA_BATTLE_INIT_ENTRY_BASE_OFFSET = 0x10
GBA_BATTLE_INIT_ENTRY_COUNT = 22
GBA_BATTLE_INIT_ENTRY_STRIDE = 0x10
GBA_BATTLE_INIT_ENTRY_REGION_END = GBA_BATTLE_INIT_ENTRY_BASE_OFFSET + GBA_BATTLE_INIT_ENTRY_COUNT * GBA_BATTLE_INIT_ENTRY_STRIDE
GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET = GBA_BATTLE_INIT_ENTRY_REGION_END
GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET = GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET + 0x08

GBA_BATTLE_TEMPLATE_LOADER_ADDR = 0x080474F0
GBA_BATTLE_TEMPLATE_TRANSFER_ADDR = 0x080BAEFC
GBA_BATTLE_INIT_MATERIALIZE_ADDR = 0x080BAF68
GBA_BATTLE_INIT_ENTRY_OFFICER_SETTER_ADDR = 0x080BA3E8
GBA_BATTLE_INIT_ENTRY_OFFICER_GETTER_ADDR = 0x080BA410
GBA_BATTLE_INIT_ENTRY_ACTIVE_SET_ADDR = 0x080BA424
GBA_BATTLE_INIT_ENTRY_ACTIVE_GET_ADDR = 0x080BA478
GBA_BATTLE_INIT_ENTRY_ACTIVE_CLEAR_ADDR = 0x080BA464
GBA_BATTLE_INIT_ENTRY_PROCESSED_GET_ADDR = 0x080BA48C
GBA_BATTLE_INIT_ENTRY_CLEAR_SCENE_ADDR = 0x080BA914
GBA_BATTLE_INIT_ENTRY_CLEAR_NO_SCENE_ADDR = 0x080BA958
GBA_BATTLE_INIT_WORK_POST_BATTLE_CLEAR_ADDR = 0x080BAE44
GBA_BATTLE_INIT_WORK_CLEAR_ADDR = 0x080BAEA0
GBA_BATTLE_INIT_ENTRY_VISUAL_CLEAR_ADDR = 0x080BA95C
GBA_BATTLE_INIT_ENTRY_RESET_ADDR = 0x080BA990
GBA_BATTLE_INIT_ENTRY_DESCRIPTOR_APPLY_ADDR = 0x080BA04C
GBA_BATTLE_INIT_ENTRY_TILE_MATERIALIZE_ADDR = 0x080B9F44
GBA_BATTLE_INIT_ENTRY_MOVEMENT_TWEEN_ADDR = 0x080BB390
GBA_BATTLE_INIT_SENTINEL_OFFICER_SET_ADDR = 0x080BAF1C
GBA_BATTLE_INIT_REAL_ENTRY_PREDICATE_ADDR = 0x080BAF44
GBA_BATTLE_INIT_ACTIVE_SET_BY_OFFICER_ADDR = 0x080BB660
GBA_BATTLE_INIT_ACTIVE_SET_ALL_ADDR = 0x080BB6C0
GBA_BATTLE_INIT_ACTIVE_CLEAR_BY_OFFICER_ADDR = 0x080BB714
GBA_BATTLE_INIT_ACTIVE_CLEAR_ALL_ADDR = 0x080BB774
GBA_BATTLE_INIT_ACTIVE_SUMMARY_REBUILD_ADDR = 0x080BB7C8
GBA_BATTLE_INIT_ENTRY_RESET_BY_OFFICER_ADDR = 0x080BB1E4
GBA_BATTLE_INIT_ENTRY_INSERT_BY_OFFICER_ADDR = 0x080BB178
GBA_BATTLE_INIT_ACTIVE_GET_BY_OFFICER_ADDR = 0x080BB5F4
GBA_BATTLE_INIT_ACTIVE_SUMMARY_COPY_ADDR = 0x08001BD8

# ``0x080BB7C8`` projects the 22 entry-active halfwords onto five header
# halfwords.  The repeated slots are intentional: native code restarts the
# entry pointer while composing the fourth and fifth output words.
GBA_BATTLE_INIT_ACTIVE_SUMMARY_SLOT_MASKS: tuple[tuple[tuple[int, int], ...], ...] = (
    ((0, 0xC000), (1, 0x3000), (2, 0x0C00), (3, 0x0300)),
    ((4, 0x00C0), (5, 0x0030), (6, 0x000C), (7, 0x0003),
     (8, 0xC000), (9, 0x3000), (10, 0x0C00), (11, 0x0300)),
    ((12, 0x00C0), (13, 0x0030), (14, 0x000C), (15, 0x0003),
     (16, 0xC000), (17, 0x3000), (18, 0x0C00), (19, 0x0300)),
    ((20, 0x00C0), (21, 0x0030), (0, 0x000C), (1, 0x0003),
     (2, 0xC000), (3, 0x3000), (4, 0x0C00), (5, 0x0300)),
    ((6, 0x00C0), (7, 0x0030), (8, 0x000C), (9, 0x0003),
     (10, 0xC000), (11, 0x3000), (12, 0x0C00), (13, 0x0300)),
)

GBA_BATTLE_RUNTIME_B_BASE_HELPER_ADDR = 0x0805A68C
GBA_BATTLE_RUNTIME_B_LINKED_ROOT_GETTER_ADDR = 0x0805A6B8
GBA_BATTLE_RUNTIME_B_LINKED_ROOT_SETTER_ADDR = 0x0805A6DC
GBA_BATTLE_RUNTIME_B_X_GETTER_ADDR = 0x0805A738
GBA_BATTLE_RUNTIME_B_Y_GETTER_ADDR = 0x0805A75C
GBA_BATTLE_RUNTIME_B_XY_GETTER_ADDR = 0x0805A780
GBA_BATTLE_RUNTIME_B_XY_SETTER_ADDR = 0x0805A7C4
GBA_BATTLE_RUNTIME_B_MODE_NEXT_GETTER_ADDR = 0x0805A890
GBA_BATTLE_RUNTIME_B_LINKED_NEXT_GETTER_ADDR = 0x0805AB40
GBA_BATTLE_RUNTIME_B_LINKED_NEXT_SETTER_ADDR = 0x0805AB64
GBA_BATTLE_RUNTIME_B_TROOP_GETTER_ADDR = 0x0805ACF8
GBA_BATTLE_RUNTIME_B_TROOP_SETTER_ADDR = 0x0805AD1C
GBA_BATTLE_RUNTIME_B_B14_SETTER_ADDR = 0x0805AF0C
GBA_BATTLE_RUNTIME_B_B15_SETTER_ADDR = 0x0805AF6C
GBA_BATTLE_PACKET_ROOT_QUALITY_APPLY_ADDR = 0x080B81C2
GBA_BATTLE_RUNTIME_B_FLAGS1A_UNITTYPE_GETTER_ADDR = 0x0805BA08
GBA_BATTLE_RUNTIME_B_BATTLE_CLASS_GETTER_ADDR = 0x0805BC24
GBA_BATTLE_RUNTIME_B_SIDE_FROM_CLASS_ADDR = 0x0803FF80
GBA_BATTLE_RUNTIME_B_READINESS_SEED_ADDR = 0x0805B6F8

GBA_BATTLE_WIDTH = 20
GBA_BATTLE_HEIGHT = 11
GBA_BATTLE_EMPTY_ENTRY_OFFICER_ID = 0
GBA_BATTLE_U16_EMPTY = 0xFFFF

GBA_BATTLE_UNIT_INFANTRY = 0
GBA_BATTLE_UNIT_CAVALRY = 1
GBA_BATTLE_UNIT_XBOW = 2
GBA_BATTLE_UNIT_STRONG_XBOW = 3
GBA_BATTLE_UNIT_AUTO_XBOW = 4
GBA_BATTLE_UNIT_RAM = 5
GBA_BATTLE_UNIT_CATAPULT = 6
GBA_BATTLE_UNIT_NAMES: tuple[str, ...] = ('歩兵', '騎兵', '弩兵', '強弩', '連弩', '衝車', '発石車')

GBA_BATTLE_PLACEMENT_DESCRIPTOR_BUILDER_ADDR = 0x080BA194
GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_TABLE_ADDR = 0x081F9260
GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_TABLE: tuple[int, ...] = (
    0x1000, 0x1000, 0x3000, 0x0000, 0x0000, 0x2000,
)
GBA_BATTLE_DEPLOY_SLOT_PICKER_MODELED_ADDR = 0x080BAF68
GBA_BATTLE_ATTACKER_SLOT_BASE = 0
GBA_BATTLE_DEFENDER_SLOT_BASE = 11
GBA_BATTLE_SIDE_SLOT_CAPACITY = 11
# Per-side battlefield deploy UNIT cap (5), distinct from the 11-slot init-work
# TABLE capacity above.  This is the packet ``0x41`` unit_cap
# (``commands.GBA_WAR_PACKET_UNIT_CAP``) and the materialize defender cap
# (``battle_loop._city_defender_rows`` ``cap``).  Init-work entries must match
# the materialized units so the mode-ring ``0x0805A890`` chain terminates at the
# last deployed root instead of linking to an un-materialized garrison officer.
GBA_BATTLE_SIDE_DEPLOY_UNIT_CAP = 5


@dataclass(frozen=True)
class GbaBattleInitEntry:
    slot: int = 0
    base_slot_or_anchor: int = 0
    packed_placement_descriptor: int = 0
    placement_aux_or_ptr: int = 0
    officer_id: int = GBA_BATTLE_EMPTY_ENTRY_OFFICER_ID
    active_or_materialized_flag: int = 0
    processed_flag: int = 0
    runtime_x: int = -1
    runtime_y: int = -1
    runtime_troops: int = 0
    runtime_flags1a: int = 0
    unit_type_code: int = 0
    battle_class: int = -1
    battle_side: int = -1
    linked_root_officer_id: int = -1
    linked_next_officer_id: int = -1
    mode_next_officer_id: int = -1

    def as_dict(self) -> dict[str, int]:
        return {k: int(v) for k, v in asdict(self).items()}


@dataclass(frozen=True)
class GbaBattleInitWorkSummary:
    work_base: int
    work_size: int
    active_count: int
    officer_ids: tuple[int, ...]
    entry_count: int = GBA_BATTLE_INIT_ENTRY_COUNT
    entry_stride: int = GBA_BATTLE_INIT_ENTRY_STRIDE
    materialize_addr: int = GBA_BATTLE_INIT_MATERIALIZE_ADDR
    runtime_xy_setter_addr: int = GBA_BATTLE_RUNTIME_B_XY_SETTER_ADDR
    runtime_flags1a_unit_type_addr: int = GBA_BATTLE_RUNTIME_B_FLAGS1A_UNITTYPE_GETTER_ADDR
    native_template_decompressor_pending: bool = False
    native_deploy_slot_picker_pending: bool = False


# ---------------------------------------------------------------------------
# Fixed-width helpers
# ---------------------------------------------------------------------------

def _u8(value: int) -> int:
    return max(0, int(value)) & 0xFF


def _u16(value: int) -> int:
    return max(0, int(value)) & 0xFFFF


def _u32(value: int) -> int:
    return max(0, int(value)) & 0xFFFFFFFF


def _read_u16(raw: bytes | bytearray | memoryview, off: int) -> int:
    off_i = int(off)
    return int(raw[off_i]) | (int(raw[off_i + 1]) << 8)


def _read_u32(raw: bytes | bytearray | memoryview, off: int) -> int:
    off_i = int(off)
    return (
        int(raw[off_i])
        | (int(raw[off_i + 1]) << 8)
        | (int(raw[off_i + 2]) << 16)
        | (int(raw[off_i + 3]) << 24)
    )


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    v = _u16(value)
    off_i = int(off)
    buf[off_i] = v & 0xFF
    buf[off_i + 1] = (v >> 8) & 0xFF


def _write_u32(buf: bytearray, off: int, value: int) -> None:
    v = _u32(value)
    off_i = int(off)
    for i in range(4):
        buf[off_i + i] = (v >> (8 * i)) & 0xFF


def _slot_u16(value: int) -> int:
    value_i = int(value)
    return GBA_BATTLE_U16_EMPTY if value_i < 0 else value_i & 0xFFFF


def _state_get_officer(state: GameState | None, officer_id: int):
    if state is None or int(officer_id) < 0:
        return None
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        return getter(int(officer_id))
    for off in list(getattr(state, 'officers', []) or []):
        if int(getattr(off, 'id', -1)) == int(officer_id):
            return off
    return None


# ---------------------------------------------------------------------------
# Init-work block codecs
# ---------------------------------------------------------------------------

def gba_battle_init_entry_offset(slot: int) -> int:
    slot_i = int(slot)
    if not 0 <= slot_i < GBA_BATTLE_INIT_ENTRY_COUNT:
        raise IndexError(f'GBA battle init entry slot out of range: {slot_i}')
    return GBA_BATTLE_INIT_ENTRY_BASE_OFFSET + slot_i * GBA_BATTLE_INIT_ENTRY_STRIDE


def encode_gba_battle_init_entry(entry: GbaBattleInitEntry | dict[str, Any]) -> bytes:
    e = entry if isinstance(entry, GbaBattleInitEntry) else GbaBattleInitEntry(**{k: v for k, v in dict(entry).items() if k in GbaBattleInitEntry.__dataclass_fields__})
    raw = bytearray(GBA_BATTLE_INIT_ENTRY_STRIDE)
    _write_u16(raw, 0x00, e.base_slot_or_anchor)
    _write_u16(raw, 0x02, e.packed_placement_descriptor)
    _write_u32(raw, 0x04, e.placement_aux_or_ptr)
    _write_u16(raw, 0x08, e.officer_id if int(e.officer_id) >= 0 else GBA_BATTLE_EMPTY_ENTRY_OFFICER_ID)
    _write_u16(raw, 0x0A, e.active_or_materialized_flag)
    _write_u16(raw, 0x0C, e.processed_flag)
    _write_u16(raw, 0x0E, 0)
    return bytes(raw)


def decode_gba_battle_init_entry(raw: bytes | bytearray | memoryview, *, slot: int = 0) -> GbaBattleInitEntry:
    data = bytes(raw)
    if len(data) < GBA_BATTLE_INIT_ENTRY_STRIDE:
        raise ValueError(f'battle init entry must be 0x10 bytes, got {len(data)}')
    return GbaBattleInitEntry(
        slot=int(slot),
        base_slot_or_anchor=_read_u16(data, 0x00),
        packed_placement_descriptor=_read_u16(data, 0x02),
        placement_aux_or_ptr=_read_u32(data, 0x04),
        officer_id=_read_u16(data, 0x08),
        active_or_materialized_flag=_read_u16(data, 0x0A),
        processed_flag=_read_u16(data, 0x0C),
    )


def encode_gba_battle_init_work_block(
    entries: Iterable[GbaBattleInitEntry | dict[str, Any]],
    *,
    base_block: bytes | bytearray | memoryview | None = None,
) -> bytes:
    if base_block is not None and len(base_block) >= GBA_BATTLE_INIT_WORK_SIZE:
        out = bytearray(bytes(base_block[:GBA_BATTLE_INIT_WORK_SIZE]))
    else:
        out = bytearray(GBA_BATTLE_INIT_WORK_SIZE)
    for raw_entry in list(entries or []):
        entry = raw_entry if isinstance(raw_entry, GbaBattleInitEntry) else GbaBattleInitEntry(**{k: v for k, v in dict(raw_entry).items() if k in GbaBattleInitEntry.__dataclass_fields__})
        off = gba_battle_init_entry_offset(entry.slot)
        out[off:off + GBA_BATTLE_INIT_ENTRY_STRIDE] = encode_gba_battle_init_entry(entry)
    return bytes(out)


def decode_gba_battle_init_work_block(raw_block: bytes | bytearray | memoryview) -> tuple[GbaBattleInitEntry, ...]:
    raw = bytes(raw_block)
    if len(raw) < GBA_BATTLE_INIT_WORK_SIZE:
        raise ValueError(f'battle init work block must be 0x280 bytes, got {len(raw)}')
    entries: list[GbaBattleInitEntry] = []
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        off = gba_battle_init_entry_offset(slot)
        entries.append(decode_gba_battle_init_entry(raw[off:off + GBA_BATTLE_INIT_ENTRY_STRIDE], slot=slot))
    return tuple(entries)


def _require_exact_gba_battle_init_work_block(
    raw_block: bytes | bytearray | memoryview,
) -> bytes:
    raw = bytes(raw_block)
    if len(raw) != GBA_BATTLE_INIT_WORK_SIZE:
        raise ValueError(
            f'battle init work block must be exactly 0x{GBA_BATTLE_INIT_WORK_SIZE:X} bytes, '
            f'got 0x{len(raw):X}'
        )
    return raw


def gba_battle_initialize_init_work_from_power_on_0800020c(state: GameState) -> dict[str, Any]:
    """Materialize the init-work bytes produced by the native power-on EWRAM clear.

    The ARM entry at ``0x080000C0`` jumps through ``0x0807F55C`` to
    ``0x0800020C``.  That routine starts DMA3 with source-fixed, 32-bit control
    ``0x85010000`` from a zero word on the stack to ``0x02000000``.  A zero DMA
    count means 0x10000 words, so the complete 0x40000-byte EWRAM range is
    cleared and necessarily includes ``0x020221FC..0x0202247B``.

    This is an explicit lifecycle event for fresh scenario construction.  It
    is not a normalizer fallback and must not be called while hydrating an
    already-running or saved state.
    """
    if state is None:
        raise ValueError("power-on init-work initialization requires GameState")
    raw = bytes(GBA_BATTLE_INIT_WORK_SIZE)
    current_battle_work = bytes(GBA_BATTLE_CURRENT_WORK_SIZE)
    state.gba_last_battle_init_work = {}
    state.gba_last_battle_init_block_raw = raw
    state.gba_last_battle_init_entries = []
    state.gba_last_battle_current_battle_work = current_battle_work
    state.gba_last_battle_current_battle_work_summary = {}
    battle = getattr(state, "battle", None)
    if battle is not None:
        battle.battle_template_init_block = raw
        battle.battle_template_init_entries = []
        battle.gba_current_battle_work_raw = current_battle_work
        battle.gba_current_battle_work_summary = {}
    return {
        "addr": GBA_BATTLE_INIT_POWER_ON_EWRAM_CLEAR_ADDR,
        "arm_entry_addr": GBA_BATTLE_INIT_POWER_ON_ARM_ENTRY_ADDR,
        "thumb_entry_addr": GBA_BATTLE_INIT_POWER_ON_THUMB_ENTRY_ADDR,
        "ewram_base": GBA_BATTLE_INIT_POWER_ON_EWRAM_BASE,
        "ewram_size": GBA_BATTLE_INIT_POWER_ON_EWRAM_SIZE,
        "dma3_base": GBA_BATTLE_INIT_POWER_ON_DMA3_BASE,
        "dma3_control": GBA_BATTLE_INIT_POWER_ON_DMA3_CONTROL,
        "dma_word_count": 0x10000,
        "init_work_base": GBA_BATTLE_INIT_WORK_BASE,
        "init_work_size": GBA_BATTLE_INIT_WORK_SIZE,
        "current_battle_work_base": GBA_BATTLE_CURRENT_WORK_BASE,
        "current_battle_work_size": GBA_BATTLE_CURRENT_WORK_SIZE,
        "current_battle_work_raw": current_battle_work,
        "raw": raw,
        "rom_body_sha256": GBA_BATTLE_INIT_POWER_ON_CLEAR_SHA256,
    }


def _gba_battle_current_work_exact_bytes(value: Any, size: int, label: str) -> bytes:
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise ValueError(f'{label} must be a bytes-like raw mirror')
    raw = bytes(value)
    if len(raw) != int(size):
        raise ValueError(
            f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}'
        )
    return raw


def _gba_battle_current_work_unit_rows(state: GameState, battle: Any, mode: int) -> tuple[tuple[Any, Any], ...]:
    mode_i = int(mode)
    candidates: list[tuple[Any, Any]] = []
    for unit in list(getattr(battle, 'units', []) or []):
        officer_id = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        officer = _state_get_officer(state, officer_id)
        if officer is None:
            raise ValueError(f'0x0803FE9C mode ring references missing officer {officer_id}')
        battle_class = int(getattr(unit, 'entry_battle_class', -1))
        if not 0 <= battle_class <= 5:
            flags = int(getattr(unit, 'battle_runtime_flags1a', getattr(officer, 'battle_runtime_flags1a', 0))) & 0xFFFF
            battle_class = ((flags >> 8) & 0x07) - 1
        if battle_class == mode_i:
            candidates.append((officer, unit))
    if not candidates:
        return ()

    ids = {int(getattr(officer, 'id', -1)) for officer, _unit in candidates}
    referenced: set[int] = set()
    for officer, unit in candidates:
        next_id = int(getattr(unit, 'mode_next_officer_id', getattr(officer, 'battle_runtime_mode_next_officer_id', -1)))
        if next_id in ids:
            referenced.add(next_id)
        elif next_id not in (-1, 0xFFFF):
            raise ValueError(
                f'0x0805A890 mode {mode_i} points outside its materialized ring: {next_id}'
            )
    heads = [row for row in candidates if int(getattr(row[0], 'id', -1)) not in referenced]
    if len(heads) != 1:
        raise ValueError(f'0x0803FE9C mode {mode_i} requires one exact head, got {len(heads)}')
    by_id = {int(getattr(officer, 'id', -1)): (officer, unit) for officer, unit in candidates}
    rows: list[tuple[Any, Any]] = []
    current = heads[0]
    seen: set[int] = set()
    while current is not None:
        officer, unit = current
        officer_id = int(getattr(officer, 'id', -1))
        if officer_id in seen:
            raise ValueError(f'0x0805A890 mode {mode_i} ring cycles at officer {officer_id}')
        seen.add(officer_id)
        rows.append((officer, unit))
        next_id = int(getattr(unit, 'mode_next_officer_id', getattr(officer, 'battle_runtime_mode_next_officer_id', -1)))
        current = None if next_id in (-1, 0xFFFF) else by_id.get(next_id)
    if len(rows) != len(candidates):
        raise ValueError(f'0x0803FE9C mode {mode_i} has unreachable materialized rows')
    return tuple(rows)


def _gba_battle_current_work_force_head_08009000(state: GameState, officer: Any) -> int:
    owner = int(getattr(officer, 'force_id', -1))
    getter = getattr(state, 'get_force', None)
    force = getter(owner) if callable(getter) else None
    if force is None:
        raise ValueError(f'0x08009000 cannot resolve owner force {owner}')
    raw = _gba_battle_current_work_exact_bytes(
        getattr(force, 'gba_runtime_raw_record', b''),
        0x38,
        f'0x080609B0 force {owner} runtime record',
    )
    raw_head = _read_u16(raw, 0)
    projected = int(getattr(force, 'head_officer_id', -1))
    projected = 0xFFFF if projected < 0 else projected & 0xFFFF
    if raw_head != projected:
        raise ValueError(
            f'0x080609B0 force {owner} head mirror mismatch: {raw_head} != {projected}'
        )
    return int(raw_head)


def _gba_battle_current_work_xy(officer: Any, unit: Any) -> tuple[int, int]:
    x = int(getattr(unit, 'x', getattr(officer, 'battle_runtime_x', -1)))
    y = int(getattr(unit, 'y', getattr(officer, 'battle_runtime_y', -1)))
    if not 0 <= x < GBA_BATTLE_WIDTH or not 0 <= y < GBA_BATTLE_HEIGHT:
        raise ValueError(f'0x0805A780 invalid deployed coordinate ({x},{y})')
    return x, y


def _gba_battle_current_work_projection_direction(battle: Any) -> int:
    current_city_work = _gba_battle_current_work_exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0803F050 current-city work',
    )
    if int(current_city_work[0x10]) != 0:
        return 6
    gate_byte = int(current_city_work[0x0C]) & 0xFF
    table_index = (gate_byte >> 3) & 0x1F
    if table_index >= len(GBA_BATTLE_CURRENT_WORK_SIEGE_SIDE_TABLE):
        raise ValueError(f'0x0803F050 map-class table index out of range: {table_index}')
    mask = 0x80 >> (gate_byte & 0x07)
    return 2 if (int(GBA_BATTLE_CURRENT_WORK_SIEGE_SIDE_TABLE[table_index]) & mask) != 0 else 6


def _gba_battle_current_work_occupancy_write(
    work: bytearray,
    battle: Any,
    officer: Any,
    unit: Any,
    *,
    source_addr: int,
) -> tuple[dict[str, Any], ...]:
    try:
        from .battle_route import gba_battle_project_neighbor
    except Exception:  # pragma: no cover - standalone uploaded-file layout
        from battle_route import gba_battle_project_neighbor  # type: ignore

    officer_id = int(getattr(officer, 'id', -1)) & 0xFFFF
    x, y = _gba_battle_current_work_xy(officer, unit)
    unit_type = int(getattr(unit, 'unit_type', getattr(officer, 'battle_runtime_unit_type_code', 0))) & 0x07
    cells: list[tuple[int, int, str]] = [(x, y, 'primary')]
    if unit_type in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT):
        direction = _gba_battle_current_work_projection_direction(battle)
        low = _gba_battle_current_work_exact_bytes(
            getattr(battle, 'terrain_low_layer', b''),
            GBA_BATTLE_WIDTH * GBA_BATTLE_HEIGHT,
            '0x0803F7F0 terrain-low layer',
        )
        projected = gba_battle_project_neighbor(low, x, y, direction, mode=1)
        if not bool(projected.get('ok', False)):
            raise ValueError(
                f'0x0803F7F0 could not project siege occupancy for officer {officer_id}'
            )
        cells.append((int(projected['x']), int(projected['y']), 'siege_projected'))

    writes: list[dict[str, Any]] = []
    for cell_x, cell_y, role in cells:
        offset = GBA_BATTLE_CURRENT_WORK_OCCUPANCY_OFFSET + 2 * (cell_x + GBA_BATTLE_WIDTH * cell_y)
        before = _read_u16(work, offset)
        _write_u16(work, offset, officer_id)
        writes.append({
            'source_addr': int(source_addr),
            'setter_addr': GBA_BATTLE_CURRENT_WORK_OCCUPANT_SETTER_ADDR,
            'officer_id': int(officer_id),
            'role': str(role),
            'x': int(cell_x),
            'y': int(cell_y),
            'offset': int(offset),
            'before': int(before),
            'after': int(officer_id),
        })
    return tuple(writes)


def gba_battle_initialize_current_work_08047578(
    state: GameState,
    battle: Any,
    *,
    rng_like: Any,
    current_city_blocked_080aa790: bool,
    replay_deployed_08047770: bool,
) -> dict[str, Any]:
    """Replay the fresh-battle current-work producer and deployment overlay.

    ``0x08047578`` is reached only from ``0x080476D8`` when runtime flag bit
    ``0x20`` is clear.  The helper requires the power-on/save-owned 0x1F8-byte
    backing block; it never creates or pads one.  Wind RNG calls are fixed at
    ``rand(6)`` followed by ``rand(3)``.  When deployment has already been
    materialized by the Python handoff, ``replay_deployed_08047770`` applies the
    matching occupant writes after the native reset.
    """
    if state is None or battle is None or getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x08047578 requires the active GameState/BattleState pair')
    if rng_like is None or not callable(getattr(rng_like, 'rand', None)):
        raise ValueError('0x08047578 requires an explicit ROM RNG object')
    before = _gba_battle_current_work_exact_bytes(
        getattr(battle, 'gba_current_battle_work_raw', b''),
        GBA_BATTLE_CURRENT_WORK_SIZE,
        '0x0200F450 current-battle work',
    )
    state_before = _gba_battle_current_work_exact_bytes(
        getattr(state, 'gba_last_battle_current_battle_work', b''),
        GBA_BATTLE_CURRENT_WORK_SIZE,
        'GameState 0x0200F450 current-battle work',
    )
    if state_before != before:
        raise ValueError('0x08047578 GameState/BattleState current-work mirrors diverged')

    work = bytearray(before)
    _write_u16(work, 0x00, 1)
    work[0x02] = 0
    wind_direction = int(rng_like.rand(6))
    wind_state = int(rng_like.rand(3))
    if not 0 <= wind_direction < 6 or not 0 <= wind_state < 3:
        raise ValueError('0x08071500 returned an out-of-range fresh wind value')
    work[0x03] = wind_direction
    work[0x04] = wind_state
    work[0x05] = 0xFF
    work[0x06] = 0xFF
    work[0x08] = 0
    _write_u16(work, 0x1D0, 0)
    _write_u16(work, 0x1D2, 0)
    _write_u16(work, 0x1D4, 0)

    mode_rows: list[dict[str, Any]] = []
    mode_ring_rows: dict[int, tuple[tuple[Any, Any], ...]] = {}
    for mode in range(6):
        rows = _gba_battle_current_work_unit_rows(state, battle, mode)
        mode_ring_rows[mode] = rows
        head_id = 0xFFFF if not rows else int(getattr(rows[0][0], 'id', -1)) & 0xFFFF
        cached_head = 0xFFFF if not rows else _gba_battle_current_work_force_head_08009000(state, rows[0][0])
        _write_u16(work, 0x0A + mode * 2, cached_head)
        mode_rows.append({
            'mode': int(mode),
            'mode_head_0803fe9c': int(head_id),
            'cached_force_head_08009000': int(cached_head),
            'officer_ids': tuple(int(getattr(row[0], 'id', -1)) for row in rows),
        })

    for index in range(GBA_BATTLE_CURRENT_WORK_OCCUPANCY_COUNT):
        _write_u16(work, GBA_BATTLE_CURRENT_WORK_OCCUPANCY_OFFSET + index * 2, 0xFFFF)
    occupancy_writes: list[dict[str, Any]] = []
    if bool(current_city_blocked_080aa790):
        for mode in range(6):
            for officer, unit in mode_ring_rows[mode]:
                occupancy_writes.extend(_gba_battle_current_work_occupancy_write(
                    work,
                    battle,
                    officer,
                    unit,
                    source_addr=GBA_BATTLE_CURRENT_WORK_OCCUPANCY_REBUILD_ADDR,
                ))

    _write_u16(work, 0x1CE, 0)
    _write_u16(work, 0x1D8, 0xFFFF)
    work[0x1DA:0x1F6] = bytes(0x1C)

    deployment_writes: list[dict[str, Any]] = []
    if bool(replay_deployed_08047770):
        for unit in list(getattr(battle, 'units', []) or []):
            officer_id = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
            officer = _state_get_officer(state, officer_id)
            if officer is None:
                raise ValueError(f'0x08047770 deployment references missing officer {officer_id}')
            deployment_writes.extend(_gba_battle_current_work_occupancy_write(
                work,
                battle,
                officer,
                unit,
                source_addr=GBA_BATTLE_CURRENT_WORK_DEPLOY_APPLY_ADDR,
            ))

    after = bytes(work)
    battle.gba_current_battle_work_raw = after
    state.gba_last_battle_current_battle_work = after
    battle.wind_direction = int(wind_direction)
    battle.wind_state = int(wind_state)
    battle.battle_result_winner_side_0200f450_5 = 0xFF
    battle.battle_result_state_0200f450_6 = 0xFF
    battle.battle_ruler_defeat_bits_0200f450_8 = 0
    summary = {
        'wind_direction': int(wind_direction),
        'wind_state': int(wind_state),
        'winner_side': 0xFF,
        'state_byte_6': 0xFF,
        'ruler_defeat_bits': 0,
        'current_battle_city': int(after[0x07]),
    }
    battle.gba_current_battle_work_summary = dict(summary)
    state.gba_last_battle_current_battle_work_summary = dict(summary)
    changed_offsets = tuple(index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1])
    trace = {
        'fresh_init_addr': GBA_BATTLE_CURRENT_WORK_FRESH_INIT_ADDR,
        'only_direct_caller_addr': 0x080476D8,
        'parent_addr': 0x080476C0,
        'rom_body_sha256': GBA_BATTLE_CURRENT_WORK_FRESH_INIT_SHA256,
        'rng_calls': ((0x0804759E, 6, int(wind_direction)), (0x080475B8, 3, int(wind_state))),
        'mode_head_cache_addr': GBA_BATTLE_CURRENT_WORK_MODE_HEAD_CACHE_ADDR,
        'mode_rows': tuple(mode_rows),
        'occupancy_clear_addr': GBA_BATTLE_CURRENT_WORK_OCCUPANCY_CLEAR_ADDR,
        'occupancy_wrapper_addr': GBA_BATTLE_CURRENT_WORK_OCCUPANCY_WRAPPER_ADDR,
        'current_city_blocked_080aa790': bool(current_city_blocked_080aa790),
        'occupancy_rebuild_called': bool(current_city_blocked_080aa790),
        'occupancy_rebuild_writes': tuple(occupancy_writes),
        'deployment_replay_08047770': bool(replay_deployed_08047770),
        'deployment_writes': tuple(deployment_writes),
        'tail_clear_addr': GBA_BATTLE_CURRENT_WORK_TAIL_CLEAR_ADDR,
        'changed_offsets': tuple(int(value) for value in changed_offsets),
        'current_battle_work_raw': after,
    }
    battle.last_battle_current_work_fresh_init_08047578 = {
        key: value for key, value in trace.items() if key != 'current_battle_work_raw'
    }
    return trace


def gba_battle_init_entry_active_write_by_officer(
    raw_block: bytes | bytearray | memoryview,
    officer_id: int,
    *,
    active: bool,
    guard_0805c290: bool = False,
    guard_0805c3f0: bool = False,
) -> dict[str, Any]:
    """Replay ``0x080BB660`` or ``0x080BB714`` on one raw init-work block.

    Native code first writes the requested officer id into the sentinel entry
    at ``base+0x170``.  The unbounded linear scan therefore always terminates;
    ``0x080BAF44`` rejects the sentinel match, making an absent officer an exact
    no-op rather than an error or fallback.  The set helper also preserves the
    two status guards inside ``0x080BA424``.
    """
    out = bytearray(_require_exact_gba_battle_init_work_block(raw_block))
    requested = int(officer_id) & 0xFFFF
    _write_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET, requested)

    matched_slot = GBA_BATTLE_INIT_ENTRY_COUNT
    matched_offset = GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_off = gba_battle_init_entry_offset(slot)
        if _read_u16(out, entry_off + 0x08) == requested:
            matched_slot = int(slot)
            matched_offset = int(entry_off)
            break

    real_entry = matched_offset != GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    before = _read_u16(out, matched_offset + 0x0A)
    blocked_by = ''
    if not real_entry:
        blocked_by = 'sentinel_match_0x080baf44'
    elif bool(active) and bool(guard_0805c290):
        blocked_by = 'linked_root_status_0x0805c290'
    elif bool(active) and bool(guard_0805c3f0):
        blocked_by = 'linked_root_status_0x0805c3f0'
    else:
        _write_u16(out, matched_offset + 0x0A, 1 if bool(active) else 0)
    after = _read_u16(out, matched_offset + 0x0A)
    return {
        'runner_addr': (
            GBA_BATTLE_INIT_ACTIVE_SET_BY_OFFICER_ADDR
            if bool(active)
            else GBA_BATTLE_INIT_ACTIVE_CLEAR_BY_OFFICER_ADDR
        ),
        'sentinel_setter_addr': GBA_BATTLE_INIT_SENTINEL_OFFICER_SET_ADDR,
        'real_entry_predicate_addr': GBA_BATTLE_INIT_REAL_ENTRY_PREDICATE_ADDR,
        'entry_active_helper_addr': (
            GBA_BATTLE_INIT_ENTRY_ACTIVE_SET_ADDR
            if bool(active)
            else GBA_BATTLE_INIT_ENTRY_ACTIVE_CLEAR_ADDR
        ),
        'requested_officer_id': int(requested),
        'sentinel_entry_offset': GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET,
        'sentinel_officer_offset': GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET,
        'matched_slot': int(matched_slot) if real_entry else -1,
        'matched_entry_offset': int(matched_offset),
        'real_entry': bool(real_entry),
        'guard_0805c290': bool(guard_0805c290),
        'guard_0805c3f0': bool(guard_0805c3f0),
        'blocked_by': str(blocked_by),
        'active_before': int(before),
        'active_after': int(after),
        'changed': bool(before != after),
        'raw': bytes(out),
    }


def gba_battle_init_entry_active_read_by_officer_080bb5f4(
    raw_block: bytes | bytearray | memoryview,
    officer_id: int,
) -> dict[str, Any]:
    """Replay the persistent writes and return value of ``0x080BB5F4``.

    The native search writes the requested officer into the sentinel first,
    then scans the 22 real entries.  A sentinel match returns zero; a real
    match returns the entry ``+0x0A`` halfword without normalizing it.
    """
    out = bytearray(_require_exact_gba_battle_init_work_block(raw_block))
    requested = int(officer_id) & 0xFFFF
    sentinel_before = _read_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET)
    _write_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET, requested)

    matched_slot = GBA_BATTLE_INIT_ENTRY_COUNT
    matched_offset = GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_off = gba_battle_init_entry_offset(slot)
        if _read_u16(out, entry_off + 0x08) == requested:
            matched_slot = int(slot)
            matched_offset = int(entry_off)
            break

    real_entry = matched_offset != GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    active_value = _read_u16(out, matched_offset + 0x0A) if real_entry else 0
    return {
        'runner_addr': GBA_BATTLE_INIT_ACTIVE_GET_BY_OFFICER_ADDR,
        'sentinel_setter_addr': GBA_BATTLE_INIT_SENTINEL_OFFICER_SET_ADDR,
        'real_entry_predicate_addr': GBA_BATTLE_INIT_REAL_ENTRY_PREDICATE_ADDR,
        'entry_active_getter_addr': GBA_BATTLE_INIT_ENTRY_ACTIVE_GET_ADDR,
        'requested_officer_id': int(requested),
        'sentinel_entry_offset': GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET,
        'sentinel_officer_offset': GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET,
        'sentinel_before': int(sentinel_before),
        'sentinel_after': int(requested),
        'matched_slot': int(matched_slot) if real_entry else -1,
        'matched_entry_offset': int(matched_offset),
        'real_entry': bool(real_entry),
        'active_value': int(active_value),
        'raw': bytes(out),
    }


def gba_battle_init_entry_reset_by_officer_080bb1e4(
    raw_block: bytes | bytearray | memoryview,
    officer_id: int,
    *,
    scene_active_0201ce48: int,
) -> dict[str, Any]:
    """Replay the persistent raw writes of ``0x080BB1E4(base, officer)``.

    The native search first writes the requested officer into the sentinel at
    ``base+0x178``.  A real match executes ``0x080BA914`` and then
    ``0x080BA990``; the latter clears ``+0x02/+0x04/+0x08/+0x0A/+0x0C``
    regardless of the scene gate, while preserving ``+0x00/+0x0E``.
    Presenter/tile effects below ``0x080BA914`` are reported but not emulated.
    """
    scene_active = int(scene_active_0201ce48)
    if scene_active not in (0, 1):
        raise ValueError('0x080BB1E4 scene-active 0x0201CE48 must be 0 or 1')
    out = bytearray(_require_exact_gba_battle_init_work_block(raw_block))
    requested = int(officer_id) & 0xFFFF
    sentinel_before = _read_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET)
    _write_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET, requested)

    matched_slot = GBA_BATTLE_INIT_ENTRY_COUNT
    matched_offset = GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_off = gba_battle_init_entry_offset(slot)
        if _read_u16(out, entry_off + 0x08) == requested:
            matched_slot = int(slot)
            matched_offset = int(entry_off)
            break

    real_entry = matched_offset != GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    entry_before = (
        bytes(out[matched_offset:matched_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        if real_entry else b''
    )
    if real_entry:
        _write_u16(out, matched_offset + 0x02, 0)
        _write_u32(out, matched_offset + 0x04, 0)
        _write_u16(out, matched_offset + 0x08, 0)
        _write_u16(out, matched_offset + 0x0A, 0)
        _write_u16(out, matched_offset + 0x0C, 0)
    entry_after = (
        bytes(out[matched_offset:matched_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        if real_entry else b''
    )
    return {
        'runner_addr': GBA_BATTLE_INIT_ENTRY_RESET_BY_OFFICER_ADDR,
        'sentinel_setter_addr': GBA_BATTLE_INIT_SENTINEL_OFFICER_SET_ADDR,
        'real_entry_predicate_addr': GBA_BATTLE_INIT_REAL_ENTRY_PREDICATE_ADDR,
        'visual_clear_addr': GBA_BATTLE_INIT_ENTRY_CLEAR_SCENE_ADDR,
        'entry_reset_addr': GBA_BATTLE_INIT_ENTRY_RESET_ADDR,
        'requested_officer_id': int(requested),
        'scene_active_0201ce48': int(scene_active),
        'native_visual_clear_called': bool(real_entry and scene_active == 1),
        'native_visual_side_effects_excluded': True,
        'sentinel_entry_offset': GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET,
        'sentinel_officer_offset': GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET,
        'sentinel_before': int(sentinel_before),
        'sentinel_after': int(requested),
        'matched_slot': int(matched_slot) if real_entry else -1,
        'matched_entry_offset': int(matched_offset),
        'real_entry': bool(real_entry),
        'entry_before_raw': entry_before,
        'entry_after_raw': entry_after,
        'cleared_offsets': (0x02, 0x04, 0x08, 0x0A, 0x0C) if real_entry else (),
        'preserved_offsets': (0x00, 0x0E) if real_entry else (),
        'raw': bytes(out),
    }


def gba_battle_init_active_summary_rebuild(
    raw_block: bytes | bytearray | memoryview,
) -> dict[str, Any]:
    """Replay the raw five-halfword projection performed by ``0x080BB7C8``."""
    out = bytearray(_require_exact_gba_battle_init_work_block(raw_block))
    active_flags = tuple(
        _read_u16(out, gba_battle_init_entry_offset(slot) + 0x0A)
        for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT)
    )
    before = tuple(_read_u16(out, 0x04 + index * 2) for index in range(5))
    summary: list[int] = []
    for word_index, slot_masks in enumerate(GBA_BATTLE_INIT_ACTIVE_SUMMARY_SLOT_MASKS):
        bits = (before[0] & 0x00FF) if word_index == 0 else 0
        for slot, mask in slot_masks:
            if active_flags[int(slot)] != 0:
                bits |= int(mask)
        _write_u16(out, 0x04 + word_index * 2, bits)
        summary.append(int(bits) & 0xFFFF)
    return {
        'runner_addr': GBA_BATTLE_INIT_ACTIVE_SUMMARY_REBUILD_ADDR,
        'header_offsets': (0x04, 0x06, 0x08, 0x0A, 0x0C),
        'summary_before': tuple(int(v) for v in before),
        'summary_after': tuple(summary),
        'active_flags': tuple(int(v) for v in active_flags),
        'active_slots': tuple(index for index, value in enumerate(active_flags) if value != 0),
        'slot_mask_rows': GBA_BATTLE_INIT_ACTIVE_SUMMARY_SLOT_MASKS,
        'copy_call': {
            'addr': GBA_BATTLE_INIT_ACTIVE_SUMMARY_COPY_ADDR,
            'args': (1, 0x10, 0xFFFF, 4, GBA_BATTLE_INIT_WORK_BASE),
            'native_visual_side_effect_excluded': True,
        },
        'raw': bytes(out),
    }


_GBA_BATTLE_INIT_RAW_ENTRY_FIELDS = (
    'slot',
    'base_slot_or_anchor',
    'packed_placement_descriptor',
    'placement_aux_or_ptr',
    'officer_id',
    'active_or_materialized_flag',
    'processed_flag',
)


def _merge_gba_battle_init_entry_mirrors(
    raw_block: bytes,
    existing_rows: Iterable[Mapping[str, Any] | GbaBattleInitEntry],
) -> list[dict[str, Any]]:
    existing_by_slot: dict[int, dict[str, Any]] = {}
    for row in list(existing_rows or []):
        data = row.as_dict() if isinstance(row, GbaBattleInitEntry) else dict(row)
        try:
            existing_by_slot[int(data.get('slot', -1))] = data
        except Exception:
            continue
    merged: list[dict[str, Any]] = []
    for decoded in decode_gba_battle_init_work_block(raw_block):
        decoded_row = decoded.as_dict()
        row = dict(existing_by_slot.get(int(decoded.slot), {}))
        for key in _GBA_BATTLE_INIT_RAW_ENTRY_FIELDS:
            row[key] = int(decoded_row[key])
        merged.append(row)
    return merged


def _resolve_gba_battle_init_work_mirror(state: GameState, battle: BattleState) -> tuple[bytes, str]:
    candidates: list[tuple[str, bytes]] = []
    for source, value in (
        ('BattleState.battle_template_init_block', getattr(battle, 'battle_template_init_block', b'')),
        ('GameState.gba_last_battle_init_block_raw', getattr(state, 'gba_last_battle_init_block_raw', b'')),
    ):
        raw = bytes(value or b'')
        if not raw:
            continue
        if len(raw) != GBA_BATTLE_INIT_WORK_SIZE:
            raise ValueError(
                f'{source} must be exactly 0x{GBA_BATTLE_INIT_WORK_SIZE:X} bytes, got 0x{len(raw):X}'
            )
        candidates.append((source, raw))
    if not candidates:
        raise ValueError('battle init-work raw mirror is not materialized')
    first_source, first_raw = candidates[0]
    for source, raw in candidates[1:]:
        if raw != first_raw:
            raise ValueError(f'battle init-work raw mirrors diverged: {first_source} != {source}')
    return first_raw, '+'.join(source for source, _raw in candidates)


def gba_battle_sync_init_work_raw(
    state: GameState,
    battle: BattleState,
    raw_block: bytes | bytearray | memoryview,
) -> list[dict[str, Any]]:
    """Synchronize the authoritative 0x280 raw block and decoded mirrors."""
    raw = _require_exact_gba_battle_init_work_block(raw_block)
    existing = list(getattr(battle, 'battle_template_init_entries', []) or [])
    if not existing:
        existing = list(getattr(state, 'gba_last_battle_init_entries', []) or [])
    entries = _merge_gba_battle_init_entry_mirrors(raw, existing)
    battle.battle_template_init_block = raw
    battle.battle_template_init_entries = list(entries)
    state.gba_last_battle_init_block_raw = raw
    state.gba_last_battle_init_entries = list(entries)
    init_work = dict(getattr(state, 'gba_last_battle_init_work', {}) or {})
    if init_work:
        summary = gba_battle_init_work_summary(entries)
        init_work['raw'] = raw
        init_work['entries'] = tuple(entries)
        init_work['active_count'] = int(summary.active_count)
        init_work['officer_ids'] = tuple(int(v) for v in summary.officer_ids)
        state.gba_last_battle_init_work = init_work
    return entries


def gba_battle_clear_init_work_080bae44(
    state: GameState,
    battle: BattleState,
    *,
    scene_active_0201ce48: bool,
) -> dict[str, Any]:
    """Replay post-battle ``0x080BAE44(0x020221FC)`` exactly.

    ``0x080BA914`` clears ``entry+0x0C`` only while the scene state getter for
    ``0x0201CE48`` returns one.  ``0x080BA990`` then clears descriptor, aux,
    officer and active fields unconditionally.  Entry ``+0x00/+0x0E`` and all
    bytes outside the confirmed writes are preserved; no replacement block is
    synthesized when the two authoritative raw mirrors are absent.
    """
    raw, mirror_source = _resolve_gba_battle_init_work_mirror(state, battle)
    out = bytearray(raw)
    header_before = bytes(out[:8])
    rows: list[dict[str, Any]] = []
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_offset = gba_battle_init_entry_offset(slot)
        before = bytes(out[entry_offset:entry_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        _write_u16(out, entry_offset + 0x02, 0)
        _write_u32(out, entry_offset + 0x04, 0)
        _write_u16(out, entry_offset + 0x08, 0)
        _write_u16(out, entry_offset + 0x0A, 0)
        if bool(scene_active_0201ce48):
            _write_u16(out, entry_offset + 0x0C, 0)
        after = bytes(out[entry_offset:entry_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        rows.append({
            'slot': int(slot),
            'entry_offset': int(entry_offset),
            'before_raw': before,
            'after_raw': after,
            'scene_active_0201ce48': bool(scene_active_0201ce48),
            'processed_plus0c_cleared': bool(scene_active_0201ce48),
            'anchor_plus00_preserved': before[0:2] == after[0:2],
            'tail_plus0e_preserved': before[0x0E:0x10] == after[0x0E:0x10],
            'entry_clear_080ba914': GBA_BATTLE_INIT_ENTRY_CLEAR_SCENE_ADDR,
            'entry_reset_080ba990': GBA_BATTLE_INIT_ENTRY_RESET_ADDR,
        })
    sentinel_before = _read_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET)
    _write_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET, 0)
    out[:8] = bytes(8)
    entries = gba_battle_sync_init_work_raw(state, battle, bytes(out))
    return {
        'clear_addr': GBA_BATTLE_INIT_WORK_POST_BATTLE_CLEAR_ADDR,
        'work_base': GBA_BATTLE_INIT_WORK_BASE,
        'mirror_source': str(mirror_source),
        'scene_active_0201ce48': bool(scene_active_0201ce48),
        'entry_count': GBA_BATTLE_INIT_ENTRY_COUNT,
        'entry_rows': tuple(rows),
        'sentinel_officer_offset': GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET,
        'sentinel_before': int(sentinel_before),
        'sentinel_after': 0,
        'header_before_raw': header_before,
        'header_after_raw': bytes(out[:8]),
        'header_memset_addr': 0x080010A0,
        'decoded_active_after': tuple(
            int(row.get('active_or_materialized_flag', 0)) for row in entries
        ),
        'raw': bytes(out),
    }


def gba_battle_clear_init_work_080baea0(
    state: GameState,
    battle: BattleState,
) -> dict[str, Any]:
    """Replay the load-success ``0x080BAEA0(0x020221FC)`` reset."""
    raw, mirror_source = _resolve_gba_battle_init_work_mirror(state, battle)
    out = bytearray(raw)
    header_before = bytes(out[:8])
    rows: list[dict[str, Any]] = []
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_offset = gba_battle_init_entry_offset(slot)
        before = bytes(out[entry_offset:entry_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        _write_u16(out, entry_offset + 0x02, 0)
        _write_u32(out, entry_offset + 0x04, 0)
        _write_u16(out, entry_offset + 0x08, 0)
        _write_u16(out, entry_offset + 0x0A, 0)
        _write_u16(out, entry_offset + 0x0C, 0)
        after = bytes(out[entry_offset:entry_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        rows.append({
            'slot': int(slot),
            'entry_offset': int(entry_offset),
            'before_raw': before,
            'after_raw': after,
            'anchor_plus00_preserved': before[0:2] == after[0:2],
            'tail_plus0e_preserved': before[0x0E:0x10] == after[0x0E:0x10],
            'visual_clear_080ba95c': {
                'addr': GBA_BATTLE_INIT_ENTRY_VISUAL_CLEAR_ADDR,
                'native_visual_side_effects_excluded': True,
            },
            'entry_reset_080ba990': {
                'addr': GBA_BATTLE_INIT_ENTRY_RESET_ADDR,
                'descriptor_apply_addr': GBA_BATTLE_INIT_ENTRY_DESCRIPTOR_APPLY_ADDR,
                'active_clear_addr': GBA_BATTLE_INIT_ENTRY_ACTIVE_CLEAR_ADDR,
                'officer_setter_addr': GBA_BATTLE_INIT_ENTRY_OFFICER_SETTER_ADDR,
            },
        })
    sentinel_before = _read_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET)
    _write_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET, 0)
    out[:8] = bytes(8)
    entries = gba_battle_sync_init_work_raw(state, battle, bytes(out))
    return {
        'clear_addr': GBA_BATTLE_INIT_WORK_CLEAR_ADDR,
        'work_base': GBA_BATTLE_INIT_WORK_BASE,
        'mirror_source': str(mirror_source),
        'entry_count': GBA_BATTLE_INIT_ENTRY_COUNT,
        'entry_rows': tuple(rows),
        'sentinel_officer_offset': GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET,
        'sentinel_before': int(sentinel_before),
        'sentinel_after': 0,
        'header_before_raw': header_before,
        'header_after_raw': bytes(out[:8]),
        'header_memset_addr': 0x080010A0,
        'decoded_active_after': tuple(
            int(row.get('active_or_materialized_flag', 0)) for row in entries
        ),
        'raw': bytes(out),
    }


def gba_battle_apply_init_entry_active_write(
    state: GameState,
    battle: BattleState,
    officer_id: int,
    *,
    active: bool,
    guard_0805c290: bool = False,
    guard_0805c3f0: bool = False,
) -> dict[str, Any]:
    raw, mirror_source = _resolve_gba_battle_init_work_mirror(state, battle)
    result = gba_battle_init_entry_active_write_by_officer(
        raw,
        officer_id,
        active=bool(active),
        guard_0805c290=bool(guard_0805c290),
        guard_0805c3f0=bool(guard_0805c3f0),
    )
    entries = gba_battle_sync_init_work_raw(state, battle, result['raw'])
    result['mirror_source'] = str(mirror_source)
    result['decoded_active_after'] = tuple(
        int(row.get('active_or_materialized_flag', 0)) for row in entries
    )
    return result


def gba_battle_apply_init_active_summary_rebuild(
    state: GameState,
    battle: BattleState,
) -> dict[str, Any]:
    raw, mirror_source = _resolve_gba_battle_init_work_mirror(state, battle)
    result = gba_battle_init_active_summary_rebuild(raw)
    entries = gba_battle_sync_init_work_raw(state, battle, result['raw'])
    result['mirror_source'] = str(mirror_source)
    result['decoded_active_after'] = tuple(
        int(row.get('active_or_materialized_flag', 0)) for row in entries
    )
    init_work = dict(getattr(state, 'gba_last_battle_init_work', {}) or {})
    if init_work:
        init_work['aggregate_active_summary_halfwords'] = tuple(result['summary_after'])
        state.gba_last_battle_init_work = init_work
    return result


# ---------------------------------------------------------------------------
# Runtime-B projection helpers
# ---------------------------------------------------------------------------

def gba_battle_flags1a_from_unit(unit_type_code: int, battle_class: int, *, base_flags: int = 0) -> int:
    """Compose runtime-B +0x1A with low 3 bits unit type and bits 8..10 class."""
    flags = int(base_flags) & 0xFFFF
    flags &= ~0x0707
    flags |= int(unit_type_code) & 0x07
    cls = int(battle_class)
    if 0 <= cls <= 5:
        flags |= ((cls + 1) & 0x07) << 8
    return flags & 0xFFFF


def gba_battle_unit_type_code_from_flags(flags1a: int) -> int:
    return int(flags1a) & 0x07


def gba_battle_class_from_flags(flags1a: int) -> int:
    encoded = (int(flags1a) >> 8) & 0x07
    decoded = encoded - 1
    return decoded if 0 <= decoded <= 5 else -1


def gba_battle_side_from_class(battle_class: int) -> int:
    cls = int(battle_class)
    if cls < 0:
        return -1
    return 0 if cls <= 2 else 1


def gba_battle_unit_type_name(unit_type_code: int) -> str:
    code = int(unit_type_code)
    if 0 <= code < len(GBA_BATTLE_UNIT_NAMES):
        return GBA_BATTLE_UNIT_NAMES[code]
    return f'unit#{code}'


def gba_battle_initial_readiness_seed(officer: Officer) -> int:
    """Exact formula shell for `0x0805B6F8(officer)` using persisted bytes."""
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1))
    unit_type = gba_battle_unit_type_code_from_flags(flags if flags >= 0 else 0)
    if unit_type == GBA_BATTLE_UNIT_CAVALRY:
        return 0x0F
    if unit_type in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT):
        return 0x06
    b14 = int(getattr(officer, 'battle_runtime_b14', -1))
    b15 = int(getattr(officer, 'battle_runtime_b15', -1))
    if b14 < 0:
        b14 = 0
    if b15 < 0:
        b15 = 0
    seed = 6 if b14 <= 0x1E else 7 + ((b14 - 0x1F) // 0x14)
    if b15 <= 0x1E:
        seed -= 1
    else:
        seed += (b15 - 0x1F) // 0x1E
    return max(0, min(0xFF, seed))


def gba_battle_project_runtime_b(
    officer: Officer,
    *,
    x: int,
    y: int,
    troop_gauge: int,
    unit_type_code: int,
    battle_class: int,
    linked_root_officer_id: int = -1,
    linked_next_officer_id: int = -1,
    mode_next_officer_id: int = -1,
    deployed_active_head_08047770: bool = False,
) -> int:
    """Project confirmed battle runtime-B fields onto one Python Officer.

    ``0x08047770`` writes the selected deployment coordinate and then calls
    ``0x0805BDD0(officer, 1)``.  The latter resolves ``+0x10`` to the linked
    root and sets root ``+0x1A bit 0x08``.  Init-work projection happens before
    that apply, so callers must opt in only after the visible root is deployed.
    """
    x_i = max(0, min(GBA_BATTLE_WIDTH - 1, int(x)))
    y_i = max(0, min(GBA_BATTLE_HEIGHT - 1, int(y)))
    flags1a = gba_battle_flags1a_from_unit(unit_type_code, battle_class, base_flags=int(getattr(officer, 'battle_runtime_flags1a', 0) if int(getattr(officer, 'battle_runtime_flags1a', -1)) >= 0 else 0))
    if bool(deployed_active_head_08047770):
        officer_id = int(getattr(officer, 'id', -1))
        root_id = int(linked_root_officer_id) if int(linked_root_officer_id) >= 0 else officer_id
        if officer_id < 0 or root_id != officer_id:
            raise ValueError('0x08047770 active-head projection requires the linked root')
        flags1a |= 0x0008
    officer.battle_runtime_x = x_i
    officer.battle_runtime_y = y_i
    officer.battle_runtime_b12 = max(0, min(0xFFFF, int(troop_gauge)))
    officer.battle_runtime_flags1a = flags1a
    officer.battle_entry_battle_class = gba_battle_class_from_flags(flags1a)
    officer.linked_root_officer_id = int(linked_root_officer_id) if int(linked_root_officer_id) >= 0 else int(getattr(officer, 'id', -1))
    officer.linked_next_officer_id = int(linked_next_officer_id) if int(linked_next_officer_id) >= 0 else -1
    officer.battle_runtime_mode_next_officer_id = int(mode_next_officer_id) if int(mode_next_officer_id) >= 0 else -1
    officer.battle_runtime_b16 = gba_battle_initial_readiness_seed(officer)
    return flags1a


def gba_battle_default_deploy_xy(index: int, side: int = 0) -> tuple[int, int]:
    """Deterministic battle-entry coordinate chosen by the modeled slot picker.

    The native deployment path writes a packed placement descriptor and then
    materializes it through ``0x080BAF68``.  The descriptor controls tiles/OAM,
    while runtime-B ``+0x0A/+0x0B`` becomes the gameplay coordinate.  The ROM's
    exact slot chooser is represented here as two 11-entry side banks inside
    the confirmed 22-entry init-work table; this keeps the entry table stable
    and prevents attacker/defender overlap before later presenter-only details
    are refined.
    """
    idx = max(0, int(index)) % GBA_BATTLE_SIDE_SLOT_CAPACITY
    side_i = 0 if int(side) <= 0 else 1
    if side_i == 0:
        x = 2 + (idx // 6)
    else:
        x = GBA_BATTLE_WIDTH - 3 - (idx // 6)
    y = min(GBA_BATTLE_HEIGHT - 2, 1 + (idx % 6))
    return x, y


def gba_battle_deploy_slot_base(side: int) -> int:
    return GBA_BATTLE_ATTACKER_SLOT_BASE if int(side) <= 0 else GBA_BATTLE_DEFENDER_SLOT_BASE


def gba_battle_pick_deploy_slot(side: int, ordinal: int, occupied: Iterable[int] | None = None) -> int:
    """Modeled 22-entry deploy-slot picker.

    The table has 22 officer-addressable entries.  Native code scans that table
    by officer id, so the important invariant for the runtime rebuild is a
    unique active slot per officer.  We allocate side-local banks of 11 entries
    and, if a bank is exhausted, fall back to the first global free slot.  The
    fallback is recorded by callers through the slot number rather than hidden.
    """
    occ = {int(v) for v in list(occupied or [])}
    base = gba_battle_deploy_slot_base(side)
    ordinal_i = max(0, int(ordinal))
    primary = base + (ordinal_i % GBA_BATTLE_SIDE_SLOT_CAPACITY)
    for delta in range(GBA_BATTLE_SIDE_SLOT_CAPACITY):
        slot = base + ((ordinal_i + delta) % GBA_BATTLE_SIDE_SLOT_CAPACITY)
        if 0 <= slot < GBA_BATTLE_INIT_ENTRY_COUNT and slot not in occ:
            return slot
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        if slot not in occ:
            return slot
    raise IndexError('GBA battle init-work deploy slots exhausted')


def gba_battle_packed_placement_descriptor(
    unit_type_code: int,
    battle_class: int,
    *,
    side_flag: int = 0,
    current_city_work_mode_flag: int = 0,
    fd20_flag: int = 0,
) -> int:
    """Build the packed descriptor produced by ``0x080BA194(entry, side)``.

    Recovered formula:
    - non-siege units use either the ``0x280`` or ``0x2B0`` base family, plus
      the class OR table at ``0x081F9260`` and a side high-bit mask.
    - siege units use the ``0x2E0`` family and ``0x4800/0x4C00`` masks.
    """
    unit = max(0, int(unit_type_code)) & 0x07
    cls = max(0, min(5, int(battle_class)))
    side = 1 if int(side_flag) != 0 else 0
    if unit <= GBA_BATTLE_UNIT_AUTO_XBOW:
        if (int(current_city_work_mode_flag) != 0 and int(fd20_flag) == 0) or cls > 2:
            base = 0x280 + unit * 8
        else:
            base = 0x2B0 + unit * 8
        class_or = GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_TABLE[cls] if cls < len(GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_TABLE) else 0
        high = 0x0C00 if side else 0x0800
        return (base | class_or | high) & 0xFFFF
    base = 0x2E0 + (unit - GBA_BATTLE_UNIT_RAM) * 0x20
    high = 0x4C00 if side else 0x4800
    return (base | high) & 0xFFFF


def gba_battle_placement_descriptor_aux(unit_type_code: int, battle_class: int) -> int:
    """Current recovered ``0x080BA04C`` aux argument: zero for all entry types."""
    return 0


def gba_battle_init_entry_insert_by_officer_080bb178(
    raw_block: bytes | bytearray | memoryview,
    officer_id: int,
    *,
    unit_type_code: int,
    battle_class: int,
    current_city_work_mode_flag: int,
    fd20_flag: int,
) -> dict[str, Any]:
    """Replay ``0x080BB178(base, officer)`` and its ``0x080BA194`` writes.

    Native code first writes officer zero into the sentinel, scans for the
    first real entry whose officer field is zero, writes the selected officer,
    and rebuilds only ``+0x02/+0x04``.  A full table reaches the sentinel and
    performs no insertion; no replacement slot or other fallback is used.
    """
    out = bytearray(_require_exact_gba_battle_init_work_block(raw_block))
    requested = int(officer_id) & 0xFFFF
    unit = int(unit_type_code)
    cls = int(battle_class)
    mode_flag = int(current_city_work_mode_flag)
    fd20 = int(fd20_flag)
    if not 0 <= unit <= 7:
        raise ValueError(f'0x080BB178 unit type must be in 0..7, got {unit}')
    if cls not in range(6):
        raise ValueError(f'0x080BB178 battle class must be in 0..5, got {cls}')
    if not 0 <= mode_flag <= 0xFF:
        raise ValueError(
            f'0x080BB178 current-city mode byte must be in 0..255, got {mode_flag}'
        )
    if fd20 not in (0, 1):
        raise ValueError(f'0x080BB178 0x0200FD20 must be 0 or 1, got {fd20}')

    sentinel_before = _read_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET)
    _write_u16(out, GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET, 0)
    matched_slot = GBA_BATTLE_INIT_ENTRY_COUNT
    matched_offset = GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    for slot in range(GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_off = gba_battle_init_entry_offset(slot)
        if _read_u16(out, entry_off + 0x08) == 0:
            matched_slot = int(slot)
            matched_offset = int(entry_off)
            break

    real_entry = matched_offset != GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET
    entry_before = (
        bytes(out[matched_offset:matched_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        if real_entry else b''
    )
    descriptor = 0
    if real_entry:
        _write_u16(out, matched_offset + 0x08, requested)
        descriptor = gba_battle_packed_placement_descriptor(
            unit,
            cls,
            side_flag=0,
            current_city_work_mode_flag=mode_flag,
            fd20_flag=fd20,
        )
        _write_u16(out, matched_offset + 0x02, descriptor)
        _write_u32(
            out,
            matched_offset + 0x04,
            gba_battle_placement_descriptor_aux(unit, cls),
        )
    entry_after = (
        bytes(out[matched_offset:matched_offset + GBA_BATTLE_INIT_ENTRY_STRIDE])
        if real_entry else b''
    )
    return {
        'runner_addr': GBA_BATTLE_INIT_ENTRY_INSERT_BY_OFFICER_ADDR,
        'sentinel_setter_addr': GBA_BATTLE_INIT_SENTINEL_OFFICER_SET_ADDR,
        'real_entry_predicate_addr': GBA_BATTLE_INIT_REAL_ENTRY_PREDICATE_ADDR,
        'entry_officer_setter_addr': GBA_BATTLE_INIT_ENTRY_OFFICER_SETTER_ADDR,
        'placement_descriptor_builder_addr': GBA_BATTLE_PLACEMENT_DESCRIPTOR_BUILDER_ADDR,
        'placement_descriptor_apply_addr': GBA_BATTLE_INIT_ENTRY_DESCRIPTOR_APPLY_ADDR,
        'requested_officer_id': int(requested),
        'unit_type_code': int(unit),
        'battle_class': int(cls),
        'side_flag': 0,
        'current_city_work_mode_flag': int(mode_flag),
        'fd20_flag': int(fd20),
        'sentinel_entry_offset': GBA_BATTLE_INIT_SENTINEL_ENTRY_OFFSET,
        'sentinel_officer_offset': GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET,
        'sentinel_before': int(sentinel_before),
        'sentinel_after': 0,
        'matched_slot': int(matched_slot) if real_entry else -1,
        'matched_entry_offset': int(matched_offset),
        'real_entry': bool(real_entry),
        'packed_placement_descriptor': int(descriptor),
        'placement_aux_or_ptr': 0,
        'entry_before_raw': entry_before,
        'entry_after_raw': entry_after,
        'native_visual_side_effects_excluded': bool(real_entry),
        'raw': bytes(out),
    }


def _normalize_unit_rows(rows: Iterable[dict[str, Any]], *, limit: int = GBA_BATTLE_SIDE_SLOT_CAPACITY) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in list(rows or []):
        row = dict(raw or {})
        ids = [int(v) for v in list(row.get('officer_ids', row.get('ids', ())) or ()) if int(v) not in (GBA_BATTLE_U16_EMPTY, GBA_BATTLE_EMPTY_ENTRY_OFFICER_ID)]
        if not ids and int(row.get('officer_id', -1)) > 0:
            ids = [int(row.get('officer_id'))]
        if not ids:
            continue
        row['officer_ids'] = ids[:3]
        row['unit_type'] = int(row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY)) & 0x07
        troops = int(row.get('troops', row.get('troop_count', row.get('troops_100', 0))))
        if 'troops_100' in row and 'troop_count' not in row and 'troops' not in row:
            troops *= 100
        row['troops'] = max(0, troops)
        out.append(row)
        if len(out) >= int(limit):
            break
    return out


def _war_packet_unit_rows(packet: dict[str, Any]) -> list[dict[str, Any]]:
    triplets = list(packet.get('officer_triplets', ()) or ())
    unit_types = list(packet.get('unit_type', ()) or ())
    troop_counts = list(packet.get('troop_count', ()) or ())
    rows: list[dict[str, Any]] = []
    for idx, row in enumerate(triplets[:5]):
        ids = [int(v) for v in list(row) if int(v) not in (GBA_BATTLE_U16_EMPTY, GBA_BATTLE_EMPTY_ENTRY_OFFICER_ID)]
        if not ids:
            continue
        if 'city_toboku' not in packet or 'city_sanzoku' not in packet:
            raise ValueError('0x080B81C2 packet root quality requires city_toboku and city_sanzoku')
        runtime_b14 = int(packet['city_sanzoku'])
        runtime_b15 = int(packet['city_toboku'])
        if not 0 <= runtime_b14 <= 0xFF or not 0 <= runtime_b15 <= 0xFF:
            raise ValueError('0x080B81C2 packet root quality bytes must fit u8')
        rows.append({
            'officer_ids': ids[:3],
            'unit_type': int(unit_types[idx]) if idx < len(unit_types) else GBA_BATTLE_UNIT_INFANTRY,
            'troops': int(troop_counts[idx]) if idx < len(troop_counts) else 0,
            'runtime_b14': runtime_b14,
            'runtime_b15': runtime_b15,
            'packet_unit_index': idx,
        })
    return _normalize_unit_rows(rows, limit=GBA_BATTLE_SIDE_SLOT_CAPACITY)


def _default_unit_type_from_officer(officer: Any | None) -> int:
    if officer is None:
        return GBA_BATTLE_UNIT_INFANTRY
    raw = int(getattr(officer, 'battle_runtime_flags1a', -1))
    if raw >= 0:
        unit = gba_battle_unit_type_code_from_flags(raw)
        if 0 <= unit <= GBA_BATTLE_UNIT_CATAPULT:
            return unit
    if int(getattr(officer, 'horses', 0)) > 0 or bool(getattr(officer, 'is_cavalry', False)):
        return GBA_BATTLE_UNIT_CAVALRY
    return GBA_BATTLE_UNIT_INFANTRY


def _city_defender_rows_from_state(state: GameState | None, city_id: int, *, limit: int = GBA_BATTLE_SIDE_SLOT_CAPACITY) -> list[dict[str, Any]]:
    if state is None or int(city_id) < 0:
        return []
    getter = getattr(state, 'get_city', None)
    city = getter(int(city_id)) if callable(getter) else None
    if city is None:
        for c in list(getattr(state, 'cities', []) or []):
            if int(getattr(c, 'id', -1)) == int(city_id):
                city = c
                break
    if city is None:
        return []
    city_raw_value = getattr(city, 'gba_runtime_raw_record', b'')
    if not isinstance(city_raw_value, (bytes, bytearray, memoryview)) or len(bytes(city_raw_value)) != 0x5C:
        raise ValueError(f'0x080B81C2 defender city {int(city_id)} requires an exact 0x5C-byte runtime record')
    city_raw = bytes(city_raw_value)
    runtime_b14 = int(city_raw[0x20])
    runtime_b15 = int(city_raw[0x1F])
    owner = int(getattr(city, 'force_id', -1))
    rows: list[dict[str, Any]] = []
    seen: set[int] = set()
    for oid in list(getattr(city, 'stationed_officers', []) or []):
        oid_i = int(oid)
        if oid_i in seen:
            continue
        off = _state_get_officer(state, oid_i)
        if off is None or not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        if owner >= 0 and int(getattr(off, 'force_id', -1)) != owner:
            continue
        troops = max(0, int(getattr(off, 'unit_soldiers', 0)))
        if troops <= 0:
            troops = max(100, int(getattr(city, 'draft_pool', 0)) * 100 // max(1, len(getattr(city, 'stationed_officers', []) or [1])))
        rows.append({
            'officer_ids': [oid_i],
            'unit_type': _default_unit_type_from_officer(off),
            'troops': min(0xFFFF, troops),
            'runtime_b14': runtime_b14,
            'runtime_b15': runtime_b15,
        })
        seen.add(oid_i)
        if len(rows) >= int(limit):
            break
    return _normalize_unit_rows(rows, limit=limit)


def _entries_from_unit_rows(
    state: GameState,
    rows: Iterable[dict[str, Any]],
    *,
    battle_side: int,
    battle_class: int,
    occupied_slots: set[int] | None = None,
    mode_flag: int = 0,
    fd20_flag: int = 0,
) -> tuple[GbaBattleInitEntry, ...]:
    clean_rows = _normalize_unit_rows(rows)
    occupied = set(occupied_slots or set())
    entries: list[GbaBattleInitEntry] = []
    commanders = [int(row['officer_ids'][0]) for row in clean_rows if row.get('officer_ids')]
    ordinal = 0
    for unit_index, row in enumerate(clean_rows):
        ids = list(row['officer_ids'])[:3]
        unit_type = int(row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY)) & 0x07
        troops = max(0, int(row.get('troops', 0)))
        if 'runtime_b14' not in row or 'runtime_b15' not in row:
            raise ValueError('0x080B81C2 unit row requires explicit runtime-B +0x14/+0x15 bytes')
        runtime_b14 = int(row['runtime_b14'])
        runtime_b15 = int(row['runtime_b15'])
        if not 0 <= runtime_b14 <= 0xFF or not 0 <= runtime_b15 <= 0xFF:
            raise ValueError('0x080B81C2 unit-row quality bytes must fit u8')
        x, y = gba_battle_default_deploy_xy(unit_index, battle_side)
        commander = int(ids[0])
        next_commander = commanders[unit_index + 1] if unit_index + 1 < len(commanders) else -1
        for chain_index, oid in enumerate(ids):
            try:
                slot = gba_battle_pick_deploy_slot(battle_side, ordinal, occupied)
            except IndexError:
                break
            occupied.add(slot)
            linked_next = ids[chain_index + 1] if chain_index + 1 < len(ids) else -1
            troop_gauge = troops if chain_index == 0 else 0
            off = _state_get_officer(state, oid)
            if off is not None:
                # 0x0805CD38 clears the row members first.  0x080B81C2 then
                # writes +0x14/+0x15 only for a troop-bearing row root.
                off.battle_runtime_b14 = 0
                off.battle_runtime_b15 = 0
                if chain_index == 0 and troops != 0:
                    off.battle_runtime_b14 = runtime_b14
                    off.battle_runtime_b15 = runtime_b15
                gba_battle_project_runtime_b(
                    off,
                    x=x,
                    y=y,
                    troop_gauge=troop_gauge,
                    unit_type_code=unit_type,
                    battle_class=battle_class,
                    linked_root_officer_id=commander,
                    linked_next_officer_id=linked_next,
                    mode_next_officer_id=next_commander if chain_index == 0 else -1,
                )
                runtime_flags1a = int(getattr(off, 'battle_runtime_flags1a', 0)) & 0xFFFF
                readiness = int(getattr(off, 'battle_runtime_b16', 0)) & 0xFF
            else:
                runtime_flags1a = gba_battle_flags1a_from_unit(unit_type, battle_class)
                readiness = 0
            desc = gba_battle_packed_placement_descriptor(
                unit_type,
                battle_class,
                side_flag=1 if int(battle_side) != 0 else 0,
                current_city_work_mode_flag=mode_flag,
                fd20_flag=fd20_flag,
            )
            entries.append(GbaBattleInitEntry(
                slot=slot,
                base_slot_or_anchor=slot,
                packed_placement_descriptor=desc,
                placement_aux_or_ptr=gba_battle_placement_descriptor_aux(unit_type, battle_class),
                officer_id=int(oid),
                active_or_materialized_flag=1,
                processed_flag=0,
                runtime_x=x,
                runtime_y=y,
                runtime_troops=troop_gauge,
                runtime_flags1a=runtime_flags1a,
                unit_type_code=unit_type,
                battle_class=battle_class,
                battle_side=gba_battle_side_from_class(battle_class),
                linked_root_officer_id=commander,
                linked_next_officer_id=linked_next,
                mode_next_officer_id=next_commander if chain_index == 0 else -1,
            ))
            ordinal += 1
    return tuple(entries)


def gba_battle_rebuild_linked_root_readiness(state: GameState | None, entries: Iterable[GbaBattleInitEntry | dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Apply linked-root readiness semantics after entry materialization.

    Native readiness getter/setter follows ``runtime-B +0x10`` to the root and
    then reads/writes root ``+0x16``.  Python keeps a byte mirror per officer, so
    this helper records the root group and mirrors the root seed to members for
    callers that have not yet followed the root pointer themselves.
    """
    groups: dict[int, list[int]] = {}
    for raw in list(entries or []):
        e = raw if isinstance(raw, GbaBattleInitEntry) else GbaBattleInitEntry(**{k: v for k, v in dict(raw).items() if k in GbaBattleInitEntry.__dataclass_fields__})
        if int(e.officer_id) <= 0 or int(e.active_or_materialized_flag) == 0:
            continue
        root = int(e.linked_root_officer_id) if int(e.linked_root_officer_id) > 0 else int(e.officer_id)
        groups.setdefault(root, []).append(int(e.officer_id))
    summary: dict[int, dict[str, Any]] = {}
    for root, ids in groups.items():
        root_off = _state_get_officer(state, root)
        seed = gba_battle_initial_readiness_seed(root_off) if root_off is not None else 0
        chain_rows = []
        member_tail = [int(oid) for oid in ids[1:]]
        for i, oid in enumerate(ids):
            off = _state_get_officer(state, oid)
            next_id = ids[i + 1] if i + 1 < len(ids) else -1
            if off is not None:
                off.linked_root_officer_id = root
                off.linked_next_officer_id = next_id
                off.linked_member_officer_ids = list(member_tail)
                off.linked_row_col = i
                off.battle_runtime_b16 = seed
                off.battle_runtime_linked_root_readiness_byte = seed
            chain_rows.append({'officer_id': oid, 'linked_next_officer_id': next_id})
        summary[root] = {'root_officer_id': root, 'member_ids': tuple(ids), 'linked_member_officer_ids': tuple(member_tail), 'readiness_seed': seed, 'chain': tuple(chain_rows)}
    return summary


def gba_battle_init_entries_from_war_packet(
    state: GameState,
    packet: dict[str, Any],
    *,
    battle_side: int = 0,
    base_slot_start: int = 0,
    include_defenders: bool = False,
    target_city_id: int = -1,
    current_city_work_mode_flag: int | None = None,
    fd20_flag: int = 0,
) -> tuple[GbaBattleInitEntry, ...]:
    """Build materialized init entries from the modeled prebattle packet.

    This now performs the three pieces that used to be reported as pending:
    deploy-slot selection, packed descriptor construction, and runtime-B linked
    root/readiness projection.  ``base_slot_start`` is accepted for old callers;
    when non-zero and only attacker rows are built it offsets the side-local
    ordinal through the side bank rather than changing the table layout.
    """
    packet_d = dict(packet or {})
    mode_flag = int(packet_d.get('terrain_mode_flag', packet_d.get('mode_selector', 0))) if current_city_work_mode_flag is None else int(current_city_work_mode_flag)
    attacker_rows = _war_packet_unit_rows(packet_d)
    occupied: set[int] = set()
    entries: list[GbaBattleInitEntry] = []
    atk_class = 0 if int(battle_side) <= 0 else 3
    # Keep old base_slot_start compatibility by pre-occupying earlier attacker
    # slots when a caller explicitly asks for an offset.
    for old_slot in range(max(0, int(base_slot_start))):
        occupied.add(gba_battle_pick_deploy_slot(battle_side, old_slot, occupied))
    atk_entries = _entries_from_unit_rows(
        state,
        attacker_rows,
        battle_side=battle_side,
        battle_class=atk_class,
        occupied_slots=occupied,
        mode_flag=mode_flag,
        fd20_flag=fd20_flag,
    )
    entries.extend(atk_entries)
    occupied.update(int(e.slot) for e in atk_entries)

    if include_defenders:
        tgt = int(target_city_id if int(target_city_id) >= 0 else packet_d.get('target_city', -1))
        defender_rows = _city_defender_rows_from_state(
            state, tgt, limit=GBA_BATTLE_SIDE_DEPLOY_UNIT_CAP
        )
        def_side = 1 if int(battle_side) == 0 else 0
        def_class = 3 if def_side == 1 else 0
        def_entries = _entries_from_unit_rows(
            state,
            defender_rows,
            battle_side=def_side,
            battle_class=def_class,
            occupied_slots=occupied,
            mode_flag=mode_flag,
            fd20_flag=fd20_flag,
        )
        entries.extend(def_entries)
        occupied.update(int(e.slot) for e in def_entries)

    gba_battle_rebuild_linked_root_readiness(state, entries)
    return tuple(sorted(entries, key=lambda e: int(e.slot)))


def gba_battle_build_init_work_from_war_packet(
    state: GameState,
    packet: dict[str, Any],
    *,
    battle_side: int = 0,
    base_block: bytes | bytearray | memoryview | None = None,
    include_defenders: bool = True,
    target_city_id: int = -1,
    current_city_work_mode_flag: int | None = None,
    fd20_flag: int = 0,
) -> dict[str, Any]:
    """Apply the packet materializer's root insertion chain to exact raw work.

    ``0x080B7FAC`` projects every packet member into runtime-B, but only calls
    ``0x0805A924`` for each row root.  That call reaches ``0x0805A8E0`` and
    ``0x080BB178``, which inserts the root into the first empty real init entry
    and leaves the entry active halfword unchanged.  The resource selected by
    ``0x080474BC..0x08047538`` is graphics data uploaded by ``0x080BAEFC`` and
    is not an init-work base block.
    """
    if base_block is None:
        raise ValueError('battle init-work builder requires an exact caller-owned 0x280 raw block')
    base_raw = _require_exact_gba_battle_init_work_block(base_block)
    packet_d = dict(packet or {})
    if target_city_id < 0:
        target_city_id = int(packet_d.get('target_city', -1))
    projected_entries = gba_battle_init_entries_from_war_packet(
        state,
        packet_d,
        battle_side=battle_side,
        include_defenders=bool(include_defenders),
        target_city_id=target_city_id,
        current_city_work_mode_flag=current_city_work_mode_flag,
        fd20_flag=fd20_flag,
    )
    root_summary = gba_battle_rebuild_linked_root_readiness(state, projected_entries)
    projected_roots = tuple(
        entry for entry in projected_entries
        if int(entry.officer_id) > 0
        and int(entry.officer_id) == int(entry.linked_root_officer_id)
    )
    raw = bytes(base_raw)
    entries: list[GbaBattleInitEntry] = []
    insertion_rows: list[dict[str, Any]] = []
    for projected in projected_roots:
        inserted = gba_battle_init_entry_insert_by_officer_080bb178(
            raw,
            int(projected.officer_id),
            unit_type_code=int(projected.unit_type_code),
            battle_class=int(projected.battle_class),
            current_city_work_mode_flag=(
                int(packet_d.get('terrain_mode_flag', packet_d.get('mode_selector', 0)))
                if current_city_work_mode_flag is None
                else int(current_city_work_mode_flag)
            ),
            fd20_flag=int(fd20_flag),
        )
        if not bool(inserted.get('real_entry', False)):
            raise ValueError(
                f"0x080BB178 init-work table exhausted while inserting root {int(projected.officer_id)}"
            )
        raw = bytes(inserted['raw'])
        slot = int(inserted['matched_slot'])
        decoded = decode_gba_battle_init_work_block(raw)[slot]
        entries.append(GbaBattleInitEntry(
            slot=slot,
            base_slot_or_anchor=int(decoded.base_slot_or_anchor),
            packed_placement_descriptor=int(decoded.packed_placement_descriptor),
            placement_aux_or_ptr=int(decoded.placement_aux_or_ptr),
            officer_id=int(decoded.officer_id),
            active_or_materialized_flag=int(decoded.active_or_materialized_flag),
            processed_flag=int(decoded.processed_flag),
            runtime_x=int(projected.runtime_x),
            runtime_y=int(projected.runtime_y),
            runtime_troops=int(projected.runtime_troops),
            runtime_flags1a=int(projected.runtime_flags1a),
            unit_type_code=int(projected.unit_type_code),
            battle_class=int(projected.battle_class),
            battle_side=int(projected.battle_side),
            linked_root_officer_id=int(projected.linked_root_officer_id),
            linked_next_officer_id=int(projected.linked_next_officer_id),
            mode_next_officer_id=int(projected.mode_next_officer_id),
        ))
        insertion_rows.append({
            'caller_addr': 0x0805A924,
            'bridge_addr': 0x0805A8E0,
            'insert_addr': GBA_BATTLE_INIT_ENTRY_INSERT_BY_OFFICER_ADDR,
            'officer_id': int(projected.officer_id),
            'matched_slot': slot,
            'active_before_preserved': int(decoded.active_or_materialized_flag),
        })
    entries = sorted(entries, key=lambda entry: int(entry.slot))
    summary = gba_battle_init_work_summary(entries)
    descriptor_rows = tuple({
        'slot': int(e.slot),
        'officer_id': int(e.officer_id),
        'unit_type_code': int(e.unit_type_code),
        'unit_type_name': gba_battle_unit_type_name(e.unit_type_code),
        'battle_class': int(e.battle_class),
        'battle_side': int(e.battle_side),
        'packed_placement_descriptor': int(e.packed_placement_descriptor),
        'placement_aux_or_ptr': int(e.placement_aux_or_ptr),
        'runtime_x': int(e.runtime_x),
        'runtime_y': int(e.runtime_y),
        'linked_root_officer_id': int(e.linked_root_officer_id),
        'linked_next_officer_id': int(e.linked_next_officer_id),
        'mode_next_officer_id': int(e.mode_next_officer_id),
    } for e in entries)
    root_quality_rows = tuple({
        'apply_addr': GBA_BATTLE_PACKET_ROOT_QUALITY_APPLY_ADDR,
        'b14_setter_addr': GBA_BATTLE_RUNTIME_B_B14_SETTER_ADDR,
        'b15_setter_addr': GBA_BATTLE_RUNTIME_B_B15_SETTER_ADDR,
        'officer_id': int(e.officer_id),
        'runtime_troops': int(e.runtime_troops),
        'runtime_b14': int(getattr(_state_get_officer(state, int(e.officer_id)), 'battle_runtime_b14', 0)),
        'runtime_b15': int(getattr(_state_get_officer(state, int(e.officer_id)), 'battle_runtime_b15', 0)),
    } for e in projected_roots)
    return {
        'work_base': GBA_BATTLE_INIT_WORK_BASE,
        'work_size': GBA_BATTLE_INIT_WORK_SIZE,
        'entry_base_offset': GBA_BATTLE_INIT_ENTRY_BASE_OFFSET,
        'entry_count': GBA_BATTLE_INIT_ENTRY_COUNT,
        'entry_stride': GBA_BATTLE_INIT_ENTRY_STRIDE,
        'template_loader_addr': GBA_BATTLE_TEMPLATE_LOADER_ADDR,
        'template_transfer_addr': GBA_BATTLE_TEMPLATE_TRANSFER_ADDR,
        'materialize_addr': GBA_BATTLE_INIT_MATERIALIZE_ADDR,
        'placement_descriptor_builder_addr': GBA_BATTLE_PLACEMENT_DESCRIPTOR_BUILDER_ADDR,
        'placement_descriptor_apply_addr': GBA_BATTLE_INIT_ENTRY_DESCRIPTOR_APPLY_ADDR,
        'placement_descriptor_class_table_addr': GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_TABLE_ADDR,
        'deploy_slot_picker_modeled_addr': GBA_BATTLE_DEPLOY_SLOT_PICKER_MODELED_ADDR,
        'entry_officer_getter_addr': GBA_BATTLE_INIT_ENTRY_OFFICER_GETTER_ADDR,
        'entry_active_getter_addr': GBA_BATTLE_INIT_ENTRY_ACTIVE_GET_ADDR,
        'runtime_xy_setter_addr': GBA_BATTLE_RUNTIME_B_XY_SETTER_ADDR,
        'runtime_troop_setter_addr': GBA_BATTLE_RUNTIME_B_TROOP_SETTER_ADDR,
        'runtime_b14_setter_addr': GBA_BATTLE_RUNTIME_B_B14_SETTER_ADDR,
        'runtime_b15_setter_addr': GBA_BATTLE_RUNTIME_B_B15_SETTER_ADDR,
        'packet_root_quality_apply_addr': GBA_BATTLE_PACKET_ROOT_QUALITY_APPLY_ADDR,
        'runtime_linked_root_getter_addr': GBA_BATTLE_RUNTIME_B_LINKED_ROOT_GETTER_ADDR,
        'runtime_linked_root_setter_addr': GBA_BATTLE_RUNTIME_B_LINKED_ROOT_SETTER_ADDR,
        'runtime_linked_next_getter_addr': GBA_BATTLE_RUNTIME_B_LINKED_NEXT_GETTER_ADDR,
        'runtime_linked_next_setter_addr': GBA_BATTLE_RUNTIME_B_LINKED_NEXT_SETTER_ADDR,
        'runtime_mode_next_getter_addr': GBA_BATTLE_RUNTIME_B_MODE_NEXT_GETTER_ADDR,
        'runtime_readiness_seed_addr': GBA_BATTLE_RUNTIME_B_READINESS_SEED_ADDR,
        'runtime_flags1a_unit_type_getter_addr': GBA_BATTLE_RUNTIME_B_FLAGS1A_UNITTYPE_GETTER_ADDR,
        'runtime_battle_class_getter_addr': GBA_BATTLE_RUNTIME_B_BATTLE_CLASS_GETTER_ADDR,
        'entries': tuple(e.as_dict() for e in entries),
        'projected_packet_entries': tuple(e.as_dict() for e in projected_entries),
        'root_insertion_rows': tuple(insertion_rows),
        'descriptor_rows': descriptor_rows,
        'root_quality_rows_080b81c2': root_quality_rows,
        'linked_root_groups': {int(k): dict(v) for k, v in root_summary.items()},
        'active_count': summary.active_count,
        'officer_ids': summary.officer_ids,
        'inserted_root_officer_ids': tuple(int(e.officer_id) for e in entries),
        'raw': raw,
        'raw_base_source': 'caller_owned_exact_init_work_mirror',
        'raw_base_size': len(base_raw),
        'graphics_resource_is_init_work': False,
        'root_insert_chain_modeled': True,
        'materialize_modeled': True,
        'deploy_slot_picker_modeled': True,
        'placement_descriptor_modeled': True,
        'runtime_b_readiness_seed_modeled': True,
        'runtime_b_root_quality_modeled': True,
        'runtime_b_linked_root_modeled': True,
        'native_template_decompressor_pending': False,
        'native_deploy_slot_picker_pending': False,
        'native_placement_descriptor_pending': False,
    }


def gba_battle_init_work_summary(entries: Iterable[GbaBattleInitEntry | dict[str, Any]]) -> GbaBattleInitWorkSummary:
    clean: list[GbaBattleInitEntry] = []
    for raw in list(entries or []):
        e = raw if isinstance(raw, GbaBattleInitEntry) else GbaBattleInitEntry(**{k: v for k, v in dict(raw).items() if k in GbaBattleInitEntry.__dataclass_fields__})
        if int(e.officer_id) != GBA_BATTLE_EMPTY_ENTRY_OFFICER_ID and int(e.active_or_materialized_flag) != 0:
            clean.append(e)
    return GbaBattleInitWorkSummary(
        work_base=GBA_BATTLE_INIT_WORK_BASE,
        work_size=GBA_BATTLE_INIT_WORK_SIZE,
        active_count=len(clean),
        officer_ids=tuple(int(e.officer_id) for e in clean),
    )


def apply_gba_battle_init_work_to_state(state: GameState, init_work: dict[str, Any], *, current_battle_city_id: int = -1) -> None:
    """Persist init-work shell into GameState and active BattleState."""
    if state is None:
        return
    raw = _require_exact_gba_battle_init_work_block(init_work.get('raw', b''))
    state.gba_last_battle_init_work = dict(init_work)
    state.gba_last_battle_init_block_raw = raw
    state.gba_last_battle_init_entries = list(init_work.get('entries', ()) or [])
    try:
        state.gba_last_battle_init_descriptor_rows = list(init_work.get('descriptor_rows', ()) or [])
        state.gba_last_battle_linked_root_groups = dict(init_work.get('linked_root_groups', {}) or {})
    except Exception:
        pass
    battle = getattr(state, 'battle', None)
    if battle is None:
        try:
            battle = BattleState()
            state.battle = battle
        except Exception:
            battle = None
    if battle is not None:
        battle.battle_template_init_block = raw
        battle.battle_template_init_entries = list(init_work.get('entries', ()) or [])
        battle.battle_template_init_descriptor_rows = list(init_work.get('descriptor_rows', ()) or [])
        battle.entry_linked_root_groups = dict(init_work.get('linked_root_groups', {}) or {})
        battle.current_battle_city_id = int(current_battle_city_id)


def describe_gba_battle_init_work(init_work: dict[str, Any]) -> str:
    entries = tuple(init_work.get('entries', ()) or ())
    ids = tuple(int(e.get('officer_id', 0)) for e in entries if isinstance(e, dict) and int(e.get('officer_id', 0)) != 0)
    return (
        f"GBA battle init-work 0x{int(init_work.get('work_base', GBA_BATTLE_INIT_WORK_BASE)):08X} "
        f"size=0x{int(init_work.get('work_size', GBA_BATTLE_INIT_WORK_SIZE)):03X} "
        f"entries={len(entries)}/{GBA_BATTLE_INIT_ENTRY_COUNT} active={int(init_work.get('active_count', len(ids)))} "
        f"officers={ids} materialize=0x{int(init_work.get('materialize_addr', GBA_BATTLE_INIT_MATERIALIZE_ADDR)):08X} "
        f"runtimeXY=0x{int(init_work.get('runtime_xy_setter_addr', GBA_BATTLE_RUNTIME_B_XY_SETTER_ADDR)):08X} "
        f"runtimeB+0x1A unit/class=0x{int(init_work.get('runtime_flags1a_unit_type_getter_addr', GBA_BATTLE_RUNTIME_B_FLAGS1A_UNITTYPE_GETTER_ADDR)):08X}/"
        f"0x{int(init_work.get('runtime_battle_class_getter_addr', GBA_BATTLE_RUNTIME_B_BATTLE_CLASS_GETTER_ADDR)):08X} "
        f"desc=0x{int(init_work.get('placement_descriptor_builder_addr', GBA_BATTLE_PLACEMENT_DESCRIPTOR_BUILDER_ADDR)):08X}; "
        f"template_pending={bool(init_work.get('native_template_decompressor_pending', False))} "
        f"deploy_pending={bool(init_work.get('native_deploy_slot_picker_pending', False))} "
        f"placement_pending={bool(init_work.get('native_placement_descriptor_pending', False))}"
    )


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_') or name in {'apply_gba_battle_init_work_to_state', 'describe_gba_battle_init_work'}]
