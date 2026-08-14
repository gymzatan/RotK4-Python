"""
Core game data structures for Sangokushi IV.

Based on ROM analysis:
  - Officer attribute names at D0:BEFE (Shift-JIS)
  - 38 Battle AI debug symbols in bank CB
  - Format strings throughout C1-D5
  - Decompressed data block size analysis
"""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

try:
    from . import assets as _assets
except Exception:
    try:
        import assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore


# ============================================================
# Officer runtime flags (ROM Table B, 27B record, offset $08)
# ============================================================

# ROM: CD:82D9 → C9:59BE checks bit $0200 at (D1:CDD9(officer) + $08)
# Used as a binary trait gate in some logic (e.g., recruitment).  We keep
# it as a bitfield to stay close to the ROM representation.
OFFICER_FLAG_HIGH_GIRI = 0x0200
# ROM base officer record (+$0D) command-state bits observed in training trace
OFFICER_BASEFLAG_CMD_1000 = 0x1000
OFFICER_BASEFLAG_CMD_4000 = 0x4000


# ============================================================
# City task system (ROM C8 command state machine)
# ============================================================
#
# Many commands in the original SNES ROM follow a 3-phase pipeline:
#   1) 入力/录入: write a task record ("city task" slot)
#   2) 耗时: advance the global day counter while the task runs
#   3) 结算: write back results and clear the task slot
#
# We model that explicitly so command logic can mirror the ROM flow.
#
# Kind values (expand as more subsystems are traced)
CITY_TASK_KIND_DOMESTIC = 0  # 内政 (C5/C8 chain)
CITY_TASK_KIND_BUILD = 1     # 建造/兵装 (BUILD)
CITY_TASK_KIND_GBA_MANUFACTURE = 2  # GBA 製造 timed-task shell

# Status values (kept as small ints to match ROM-style state machines)
CITY_TASK_STATUS_ENTERED = 0
CITY_TASK_STATUS_RUNNING = 1
CITY_TASK_STATUS_DONE = 2
CITY_TASK_STATUS_CANCELLED = 3


@dataclass
class CityTask:
    """城市任务 (ROM-style task record).

    This record is intentionally simple and save-friendly:
    - only primitive ints/bools (no callables / closures)
    - all computation happens at task registration time

    The CLI currently runs tasks to completion immediately, but the data model
    still preserves the ROM ordering: 录入 → 耗时 → 结算.
    """

    # What subsystem owns this task (currently only domestic)
    kind: int = CITY_TASK_KIND_DOMESTIC

    # Domestic cmd_type (ROM C5:8F86 / C5:9074 / C5:9203): 0..4
    cmd_type: int = 0

    # Routing / ownership
    city_id: int = -1
    force_id: int = -1
    officer_id: int = -1

    # 投入 (only meaningful for cmd_type 0-2); 0 otherwise.
    param: int = 0

    # Time cost in "days" (ROM internal turns)
    turns_total: int = 0
    turns_remaining: int = 0

    # Upfront resource cost (gold is paid at task start)
    gold_cost: int = 0
    gold_paid: bool = False

    # Deterministic effect payload (meaning depends on cmd_type)
    effect_total: int = 0

    # Debug/trace helpers (do not affect gameplay logic)
    base_1b: int = 0
    eff_limit: int = 0
    effect_per_unit: int = 0
    description: str = ""

    status: int = CITY_TASK_STATUS_ENTERED

# ============================================================
# CITY command (内政四项) persistent tasks
# ============================================================
#
# Manual (ROTK4/WoF) calls these the CITY command tasks:
#   0) Farm   (开发)
#   1) Dam    (治水)
#   2) Economy(商业)
#   3) Tech   (技术)
#
# They are *monthly* background tasks: you invest a gold budget per task,
# assign 1-2 officers, and the invested gold decreases each month while
# the corresponding city stat increases.
#
# NOTE: This is distinct from the ROM C5/C8 multi-turn BUILD system
# (crossbows/ram/catapult).  Do not confuse the two.
CITY_POLICY_FARM = 0
CITY_POLICY_DAM = 1
CITY_POLICY_ECON = 2
CITY_POLICY_TECH = 3
CITY_POLICY_INVESTMENT_MAX = 50000

# ============================================================
# GBA merchant / market runtime constants
# ============================================================
# Runtime city +0x56 bitfield (availability bits)
MERCHANT_FLAG_SELL_RICE = 0x2000
MERCHANT_FLAG_BUY_RICE = 0x1000
MERCHANT_FLAG_WEAPON = 0x8000
MERCHANT_FLAG_HORSE = 0x4000

# Static city-trade flags (GBA static city +0x1C)
MERCHANT_STATIC_UNLIMITED_SELL_RICE = 0x20
MERCHANT_STATIC_UNLIMITED_BUY_RICE = 0x10
MERCHANT_STATIC_UNLIMITED_WEAPON = 0x80
MERCHANT_STATIC_UNLIMITED_HORSE = 0x40

# Global runtime flags (`0x02013500`) currently modeled by the strict shell.
# Only bit 0x40 is grounded here: new-game first-month market normal-branch latch.
GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH = 0x0040
# Battle-scene root uses bit 0x20 to preserve current battle weather/env on entry.
GBA_RUNTIME_FLAG_BATTLE_ENV_PRESERVE = 0x00000020
# War launch tail sets 0x02013500 bit 0x00020000 before immediate battle-scene handoff.
GBA_RUNTIME_FLAG_BATTLE_SCENE_HANDOFF = 0x00020000
GBA_GLOBAL_RUNTIME_02013500_SIZE = 0x588
GBA_GLOBAL_RUNTIME_SCENARIO_INDEX_OFFSET = 0x05
GBA_SCENARIO_HEADER_WORK_0201345C_SIZE = 0xA4
GBA_SCENARIO_COUNT = 6
GBA_FORCE_RUNTIME_RECORD_SIZE = 0x38
GBA_FORCE_RUNTIME_RELATION_BASE = 0x0E
GBA_FORCE_RUNTIME_RELATION_COUNT = 21

# GBA city +0x58 raw runtime word helpers currently grounded enough for mainline use.
GBA_CITY_RUNTIME58_TRAINING_PENDING = 0x0002
GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_MASK = 0x0700
GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_SHIFT = 8
GBA_CITY_RUNTIME58_TOP2_MASK = 0xC000

# GBA 製造 / manufacture command constants
MANUFACTURE_CHOICE_XBOW = 0
MANUFACTURE_CHOICE_STRONG_XBOW = 1
MANUFACTURE_CHOICE_AUTO_XBOW = 2
MANUFACTURE_CHOICE_RAM = 3
MANUFACTURE_CHOICE_CATAPULT = 4
MANUFACTURE_CHOICE_NAMES = {
    MANUFACTURE_CHOICE_XBOW: '弩',
    MANUFACTURE_CHOICE_STRONG_XBOW: '強弩',
    MANUFACTURE_CHOICE_AUTO_XBOW: '連弩',
    MANUFACTURE_CHOICE_RAM: '衝車',
    MANUFACTURE_CHOICE_CATAPULT: '発石車',
}
MANUFACTURE_CHOICES = tuple(sorted(MANUFACTURE_CHOICE_NAMES))

# Exact GBA static city-table layout for merchant flags.
GBA_ROM_BASE = 0x08000000
GBA_STATIC_CITY_TABLE_BASE = 0x0821C724
GBA_STATIC_CITY_RECORD_STRIDE = 0x20
GBA_STATIC_CITY_TRADE_FLAG_OFFSET = 0x1C
GBA_STATIC_CITY_COUNT = 43


def _candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / "Sangokushi (Japan).gba",
        here.parent.parent / "Sangokushi (Japan).gba",
        here.parent.parent.parent / "Sangokushi (Japan).gba",
        Path("/mnt/data/Sangokushi (Japan).gba"),
    ]


@lru_cache(maxsize=1)
def _load_gba_rom_bytes() -> bytes | None:
    for path in _candidate_gba_rom_paths():
        try:
            if path.is_file():
                return path.read_bytes()
        except Exception:
            continue
    return None


def gba_static_city_trade_flags_exact(city_id: int) -> int:
    """Exact GBA static city `+0x1C` trade-flag byte.

    Source table: `0x0821C724 + city_id * 0x20`, byte offset `+0x1C`.
    Reads only the pre-extracted game data pack.  Runtime ROM reads are not
    allowed in the standalone data build.
    """
    city_id = int(city_id)
    if city_id < 0 or city_id >= GBA_STATIC_CITY_COUNT:
        return 0
    if _assets is not None:
        manifest = _assets.load_asset_manifest()
        if manifest is not None and str(manifest.get("asset_format", "")) == _assets.GBA_CSV_GAME_DATA_FORMAT_ID:
            try:
                from .csv_game_data import read_static_city_trade_flags
            except Exception:
                from csv_game_data import read_static_city_trade_flags  # type: ignore
            return read_static_city_trade_flags(city_id)
        table = _assets.read_static_city_table()
        if table is not None:
            off = city_id * GBA_STATIC_CITY_RECORD_STRIDE + GBA_STATIC_CITY_TRADE_FLAG_OFFSET
            if off >= len(table):
                raise ValueError("extracted static city table is too small for requested trade flag")
            return int(table[off]) & 0xFF
    raise FileNotFoundError("static city data is not available in game_data/")


def hydrate_city_merchant_static_flags_exact(city: "City") -> int:
    """Populate `city.merchant_static_flags` directly from the GBA static table.

    Standalone runtime builds read this byte from the pre-extracted game-data
    pack only.  If the table is missing, the caller receives the data error
    instead of silently using the original ROM.
    """
    try:
        city_id = int(getattr(city, 'id', -1))
    except Exception:
        city_id = -1
    if city_id < 0 or city_id >= GBA_STATIC_CITY_COUNT:
        return int(getattr(city, 'merchant_static_flags', 0)) & 0xFF
    flags = gba_static_city_trade_flags_exact(city_id)
    try:
        city.merchant_static_flags = flags
    except Exception:
        pass
    return flags


@dataclass
class CityPolicyTask:
    """CITY command task slot (per city, persistent across months)."""
    kind: int = CITY_POLICY_FARM
    investment: int = 0  # remaining gold invested for this task
    officer1_id: int = -1
    officer2_id: int = -1

    def officer_ids(self) -> list[int]:
        return [oid for oid in (self.officer1_id, self.officer2_id) if oid is not None and oid >= 0]




@dataclass
class Officer:
    """武将 (Bushou) - Officer/General data.

    18 attributes identified from D0:BEFE name table.
    Officers are the core units in both strategic and battle modes.

    ROM storage: ~32 bytes per officer, ~454 total officers across scenarios.
    RAM location during gameplay: $7E43E0 region for active unit.
    """
    id: int = 0                     # Officer ID (0-453)
    name: str = ''                  # Japanese name (Shift-JIS in ROM)
    name_ch: str = ''               # Chinese name used before language split
    name_chs: str = ''              # Simplified Chinese display name
    name_cht: str = ''              # Traditional Chinese display name
    name_ja: str = ''               # Japanese display name
    name_en: str = ''               # English display name

    # -- Core stats (0-100 each, from D0:BEFE table) --
    leadership: int = 0            # 統率 (tousotsu) - army command
    martial: int = 0               # 武力 (buryoku) - personal combat
    intelligence: int = 0          # 知力 (chiryoku) - strategy
    politics: int = 0              # 政治 (seiji) - governance
    charm: int = 0                 # 魅力 (miryoku) - charisma

    # -- Military skills (0-100, from D0:BF09 table) --
    infantry: int = 0              # 步兵
    archers: int = 0               # 弓兵
    cavalry: int = 0               # 骑马
    naval: int = 0                 # 海战

    # -- Special abilities / stratagems (boolean flags) --
    # From D0:BF1D table, map to TRICK_ENEMY_* in battle AI (bank CB)
    skill_rockfall: bool = False     # 落石
    skill_infighting: bool = False   # 反间
    skill_weather: bool = False      # 天候变化
    skill_wind: bool = False         # 风向变化
    skill_fire: bool = False         # 火计
    skill_confusion: bool = False    # 混乱
    skill_chain: bool = False        # 连环
    skill_lightning: bool = False    # 落雷
    skill_repair: bool = False       # 修复
    skill_taunt: bool = False        # 骂声
    skill_false_report: bool = False # 虚报
    skill_espionage: bool = False    # 谍报

    # -- Personality (ROM byte 27: hi=ambition 0-15, lo=loyalty 0-15) --
    ambition: int = 0              # 野望 - 0-15 from ROM personality byte
    loyalty_base: int = 0          # 义理 - 0-15 from ROM personality byte

    # -- Status --
    force_id: int = -1             # Allegiance (-1 = unaffiliated)
    city_id: int = -1              # Current location
    hp: int = 100                  # Health points in battle
    morale: int = 75               # Morale (0-100); strict default aligned with D3:5EFD init ($4B=75)
    training: int = 75             # 訓練 Drill level (0-100), ROM WRAM offset $15; strict default $4B=75
    experience: int = 0            # Combat experience
    # Loyalty to lord.
    #
    # ROM storage is a single byte (0-255). Normal UI range is 0-100, but
    # the JP SFC ROM uses out-of-band values in a few subsystems:
    # - 250 ($FA) is a sentinel "pending/undefined" marker used by the annual
    #   loyalty adjustment routine (C5:B913→B69D).
    # - Reward logic has a path capped at 255 (C5:AAF7) before later clamping.
    loyalty: int = 100
    age: int = 20                  # Age in years
    birth_year: int = 0            # Birth year (AD), 0 when not decoded
    death_year: int = 0            # Death year (AD), 0 disables scheduled death

    # -- Item system (D4:D841, CE:8505, D3:7D32) --
    item_id: int = -1              # Equipped item (-1=none, 0-23 from D4:D841, 24 items)
    # ROM base-record +$0D word. Traced meanings include:
    #   $0800 = sword item present
    #   $0200 = book item present
    #   $1000 / $4000 = multi-month command state bits (training trace via C5:8C39)
    item_flags: int = 0

    # -- Battle state (from $7E43E0 region) --
    battle_x: int = 0              # Hex grid X position
    battle_y: int = 0              # Hex grid Y position
    unit_soldiers: int = 0         # Troops under command
    is_alive: bool = True
    is_captured: bool = False
    is_sick: bool = False
    has_acted: bool = False            # Has acted this month (1 action per month in CLI)

    # -- Hidden parameters (ROM) --
    # Compatibility (相性): 0..149 on a 150-point ring. Used by CITY cost formula.
    compatibility: int = 75

    # 内政经验: hidden counter for civil talent learning; also affects CITY growth rate.
    civil_experience: int = 0

    # CITY monthly-efficiency reducer uses this as a "has acted this month" flag.
    # Strict build intentionally clears it after each CITY monthly settlement
    # instead of reproducing the original ROM bug where the boolean array was
    # not reset and penalties could accumulate forever.
    citydev_action_flag: bool = False

    # Raw bytes from ROM officer current-status Table B ($7E:8E42, 27-byte records).
    # Training submission trace (CB:9E84 -> C5:8C39) definitely writes +$04 and
    # updates +$03 through C9:5165; strict code persists these bytes verbatim.
    # Table B +$03 uses 0xF / 0xFF sentinels for empty command slots.
    # A truly idle officer record therefore defaults to 0xFF, not 0x00.
    status_b03: int = 0xFF
    status_b04: int = 0
    # Exact lane byte used by GBA `0x08006DC8(officer)` during placement validity.
    # `0xFF` remains the sentinel for "no persisted raw byte yet".
    status_b09: int = 0xFF
    # Exact selected training month count cached alongside the raw low-counter
    # byte so the 16-month option can be reconstructed reliably after saves.
    training_initial_months_cache: int = 0
    # Exact selected manufacture month count cached alongside the kind=5 raw
    # low-counter byte so save/load and audit surfaces can reconstruct the
    # initial duration after monthly decrements.
    manufacture_initial_months_cache: int = 0

    # -- Runtime flags (ROM Table B, 27B record, offset $08 word) --
    # We only strictly model OFFICER_FLAG_HIGH_GIRI ($0200) for now, but keep
    # it as a bitfield to stay close to the ROM representation.
    runtime_flags: int = 0

    # -- GBA officer runtime-A mirror (0x02013A88 + (id-1)*0x14) --
    gba_runtime_a_next_officer_id: int = -1
    gba_runtime_a_capability_flags: int = 0
    gba_profile_index: int = -1
    gba_runtime_a_raw_record: bytes = b''

    # -- GBA profile record mirror (0x082095C0 / 0x02019A74, stride 0x24) --
    profile_family_id: int = 0
    profile_personality_byte: int = 0
    profile_hidden_traits_word: int = 0
    gba_profile_raw_record: bytes = b''

    # -- GBA officer runtime-B mirror (0x020159C8 + (id-1)*0x1C) --
    assigned_area_id: int = -1
    # GBA 0x0801C8F0 assignment result byte mirror for 搜索(kind=7)/密偵(kind=6).
    gba_assignment_result_code: int = 0
    gba_assignment_result_kind: int = -1
    gba_assignment_result_area: int = -1
    # GBA 埋伏/内应 hidden owner mirrors.  The visible city/force can be the
    # cover identity while strategy support reads the hidden owner force.
    gba_mole_owner_force_id: int = -1
    gba_mole_cover_force_id: int = -1
    gba_mole_origin_city_id: int = -1
    gba_mole_target_city_id: int = -1
    city4_monthly_gain_side_effect: int = 0
    battle_side_cost_byte: int = 0
    gba_runtime_b_raw_record: bytes = b''

    # -- Battle linked-root / local-war runtime bytes (GBA, runtime-B sidecar) --
    # These are persisted explicitly so future exact local-war materialization can
    # stop guessing at per-unit ownership / capability state.
    linked_root_officer_id: int = -1
    linked_next_officer_id: int = -1
    # Exact current-mode ring next pointer (`runtime-B +0x0C`).  `-1` means the
    # strategic/runtime layer has not yet persisted the raw byte-for-byte value.
    battle_runtime_mode_next_officer_id: int = -1
    # Additional raw runtime-B bytes traced from the GBA local-war shell.
    # `-1` means the strategic/runtime layer has not yet provided the original
    # raw byte, so higher-level code must fall back conservatively.
    battle_runtime_b12: int = -1  # runtime-B +0x12 raw halfword (0..0xFFFF)
    battle_runtime_b14: int = -1  # runtime-B +0x14 raw byte used by 0x0805B6F8 / damage families
    battle_runtime_b15: int = -1  # runtime-B +0x15 raw byte used by 0x0805B6F8 / damage families
    battle_runtime_b16: int = 0   # linked-root runtime-B +0x16 shared readiness byte
    battle_runtime_b17: int = 0   # linked-root runtime-B +0x17 wait/recovery byte
    battle_runtime_b18: int = 0   # linked-root runtime-B +0x18 raw capability byte
    # Exact raw runtime-B +0x1A halfword. `0x0805BC24(officer)` decodes its
    # bits 8..10 into the battle-class used by placement validity.
    battle_runtime_flags1a: int = -1
    # GBA local-war persistent-status shell.  The currently confirmed bits are
    # surfaced by the battle stratagem layer:
    #   0x0800 = 混乱 persistent bit (`0x0805C21C` family)
    #   0x1000 = 連環 root bit (`0x0805C2CC` family)
    #   0x2000 = 連環 propagated bit (`0x0805C37C` family)
    battle_status_flags: int = 0
    # GBA duel result status written by `0x08046080 -> 0x0805AFEC`:
    #   3 = draw / no decisive victor, 8 = duel winner marker.
    battle_duel_status_code: int = 0

    # Placement/runtime bytes cached by the Python GBA rebuild shell.
    # When the strategic layer does not yet persist the original raw entry bytes,
    # the battle builder projects them once and stores them here so subsequent
    # battle materialization / save-load cycles no longer need to re-project.
    battle_entry_battle_class: int = -1
    battle_entry_lane_value: int = -1
    battle_runtime_x: int = -1
    battle_runtime_y: int = -1
    battle_entry_runtime_family_rand100_roll: int = -1
    battle_entry_runtime_xy_rand_stream: tuple | None = None
    battle_entry_runtime_edge_flag: int = -1
    battle_entry_runtime_adjacency_zero_cells: tuple | None = None
    battle_entry_runtime_zone_gate_open_cells: tuple | None = None
    battle_entry_manual_chooser_plan: tuple | None = None
    battle_entry_manual_initial_cursor_xy: tuple | None = None
    battle_entry_manual_reseed_cursor_xy: tuple | None = None

    @property
    def high_giri(self) -> bool:
        """ROM 'high giri/loyalty trait' flag ($0200 in Table B +$08)."""
        return (self.runtime_flags & OFFICER_FLAG_HIGH_GIRI) != 0

    @property
    def base_flag_1000(self) -> bool:
        """ROM base-record +$0D bit $1000 (set by training helper C5:8C39)."""
        return (self.item_flags & OFFICER_BASEFLAG_CMD_1000) != 0

    @property
    def base_flag_4000(self) -> bool:
        """ROM base-record +$0D bit $4000 (set by CD:8298 wrapper used by C5:8C39)."""
        return (self.item_flags & OFFICER_BASEFLAG_CMD_4000) != 0

    @property
    def linked_root_key(self) -> int:
        """Best-effort linked-root key for GBA local-war runtime shells."""
        root = int(getattr(self, 'linked_root_officer_id', -1))
        return self.id if root < 0 else root

    @property
    def battle_runtime_battle_class(self) -> int:
        """Exact decode of GBA `0x0805BC24(officer)` from persisted raw flags."""
        flags = int(getattr(self, 'battle_runtime_flags1a', -1))
        if flags < 0:
            return -1
        encoded = (flags >> 8) & 0x07
        decoded = encoded - 1
        return decoded if 0 <= decoded <= 5 else -1

    @property
    def battle_runtime_unit_type_code(self) -> int:
        """Exact low-3-bit GBA unit-type code from raw `runtime-B +0x1A`."""
        flags = int(getattr(self, 'battle_runtime_flags1a', -1))
        if flags < 0:
            return -1
        code = flags & 0x07
        return code if 0 <= code <= 6 else -1

    @battle_runtime_unit_type_code.setter
    def battle_runtime_unit_type_code(self, value: int) -> None:
        """Overlay the low-3-bit unit code into `runtime-B +0x1A`."""
        code = max(0, int(value)) & 0x07
        flags = int(getattr(self, 'battle_runtime_flags1a', -1))
        if flags < 0:
            flags = 0
        self.battle_runtime_flags1a = (flags & ~0x0007) | code

    @property
    def status_b09_lane_value(self) -> int:
        """Exact lane byte returned by GBA `0x08006DC8(officer)`."""
        value = int(getattr(self, 'status_b09', 0xFF)) & 0xFF
        return -1 if value == 0xFF else value

    @property
    def battle_wait_recovery_wound_bucket(self) -> int:
        """Exact wound bucket used by the GBA wait-recovery cap family.

        `0x08007D5C(officer)` reads the low three bits of current-status/runtime
        word `+0x08`.  In the Python rebuild that raw word is already persisted as
        `runtime_flags`, so the bucket is simply `runtime_flags & 7`.
        """
        return int(self.runtime_flags) & 0x0007

    @property
    def battle_wait_recovery_cap(self) -> int:
        """Exact wait-recovery cap `100 - 5 * wound_bucket`."""
        cap = 100 - self.battle_wait_recovery_wound_bucket * 5
        return max(0, int(cap))

    @property
    def battle_runtime_wait_gate(self) -> bool:
        """Exact battle-side wait/acted gate (`runtime-B +0x1A bit 0x80`)."""
        flags = int(getattr(self, 'battle_runtime_flags1a', -1))
        return flags >= 0 and (flags & 0x0080) != 0

    @property
    def status_b03_high_raw(self) -> int:
        """ROM Table B +$03 high nibble (raw 0..15).

        Getter semantics traced separately at C9:524C; this property exposes the
        stored nibble verbatim without interpreting command meaning.
        """
        return (int(self.status_b03) >> 4) & 0x0F

    @property
    def status_b03_low_raw(self) -> int:
        """ROM Table B +$03 low nibble (raw 0..15)."""
        return int(self.status_b03) & 0x0F

    @staticmethod
    def _decode_b03_high_nibble(raw_nibble: int) -> int:
        """Exact ROM getter post-processing from C9:524C.

        C9:524C reads Table B +$03, shifts the high nibble down, masks with
        ``0x0F``, and returns:
          - ``0x00FF`` when the nibble is ``0x0F``
          - otherwise the nibble unchanged

        The high-nibble getter is therefore *not* symmetric with C9:527E.
        """
        n = int(raw_nibble) & 0x0F
        return 0xFF if n == 0x0F else n

    @staticmethod
    def _decode_b03_low_nibble(raw_nibble: int) -> int:
        """Exact ROM getter post-processing from C9:527E.

        C9:527E reads the low nibble of Table B +$03 and returns:
          - ``0x00FF`` when the nibble is ``0x0F``
          - otherwise ``raw_nibble + 4``
        """
        n = int(raw_nibble) & 0x0F
        return 0xFF if n == 0x0F else (n + 4) & 0xFF

    @property
    def status_b03_high_decoded(self) -> int:
        """ROM-decoded value from Table B +$03 high nibble (C9:524C)."""
        return self._decode_b03_high_nibble(self.status_b03_high_raw)

    @property
    def status_b03_low_decoded(self) -> int:
        """ROM-decoded value from Table B +$03 low nibble (C9:527E)."""
        return self._decode_b03_low_nibble(self.status_b03_low_raw)

    @property
    def status_b03_high_kind(self) -> Optional[int]:
        """Decoded high-slot command kind, or ``None`` when the slot is empty.

        Strict ROM basis:
          - C9:524C decodes the high nibble directly
          - 0x0F is the empty sentinel and is returned as 0x00FF
          - C9:5165 writes kinds 0..3 into the high nibble
        """
        v = self.status_b03_high_decoded
        return None if v == 0xFF else v

    @property
    def status_b03_low_kind(self) -> Optional[int]:
        """Decoded low-slot command kind, or ``None`` when the slot is empty.

        Strict ROM basis:
          - C9:527E decodes the low nibble as nibble+4
          - 0x0F is the empty sentinel and is returned as 0x00FF
          - C9:5165 writes kinds 4..7 into the low nibble as (kind-4)
        """
        v = self.status_b03_low_decoded
        return None if v == 0xFF else v

    @property
    def status_b03_is_idle(self) -> bool:
        """True when both Table B +$03 command slots are empty (0xFF sentinel)."""
        return self.status_b03_high_kind is None and self.status_b03_low_kind is None

    @property
    def status_b03_active_kinds(self) -> list[int]:
        """List active command kinds decoded from Table B +$03 in ROM order."""
        out: list[int] = []
        if self.status_b03_high_kind is not None:
            out.append(self.status_b03_high_kind)
        if self.status_b03_low_kind is not None:
            out.append(self.status_b03_low_kind)
        return out

    @property
    def training_kind4_pending(self) -> bool:
        """True when the low-slot runtime kind is exactly the traced training kind ``4``.

        Strict ROM basis:
          - Training submission path `CB:9E84 -> C5:8C39` pushes `kind=#0004`
          - `C9:5165` stores kinds `4..7` in Table B +$03 low nibble as `(kind-4)`
          - `C9:527E` decodes that low nibble back as `nibble + 4`
        """
        return self.status_b03_low_kind == 4

    @property
    def status_b04_low_raw(self) -> int:
        """Raw low nibble of ROM Table B +$04."""
        return int(self.status_b04) & 0x0F

    @property
    def status_b04_high_raw(self) -> int:
        """Raw high nibble of ROM Table B +$04."""
        return (int(self.status_b04) >> 4) & 0x0F

    def status_b03_has_kind(self, kind: int) -> bool:
        """Exact boolean predicate reconstructed from C9:52B0.

        Confirmed ROM behaviour of ``C9:52B0(kind, record)``:
          - read high slot through ``C9:524C``
          - if high != 0x00FF and high == kind -> return nonzero
          - otherwise read low slot through ``C9:527E``
          - if low != 0x00FF and low == kind -> return nonzero
          - else return zero

        This helper mirrors only that traced decision rule; it does not assign
        any additional semantics to the command ``kind`` itself.
        """
        k = int(kind) & 0xFF
        hi = self.status_b03_high_decoded
        if hi != 0xFF and hi == k:
            return True
        lo = self.status_b03_low_decoded
        if lo != 0xFF and lo == k:
            return True
        return False

    def status_b04_low_raw_if_kind(self, kind: int) -> int:
        """Strict wrapper for C5:8B14(kind, record).

        C5:8B14 first calls ``C9:52B0(kind, record)``; when that returns zero it
        returns zero immediately. Otherwise it returns the low nibble of
        ``Table B +$04`` unchanged.
        """
        return self.status_b04_low_raw if self.status_b03_has_kind(kind) else 0

    def status_b04_high_raw_if_kind(self, kind: int) -> int:
        """Strict wrapper for C5:8B3A(kind, record).

        C5:8B3A first calls ``C9:52B0(kind, record)``; when that returns zero it
        returns zero immediately. Otherwise it returns the high nibble of
        ``Table B +$04`` unchanged.
        """
        return self.status_b04_high_raw if self.status_b03_has_kind(kind) else 0

    @property
    def status_b04_training_months(self) -> Optional[int]:
        """Decode Table B +$04 only when it still matches submission-time encoding.

        C5:8C39 writes months through:
            enc = (months & 0x00FF) | ((months << 4) & 0x00F0)

        Combined with the confirmed training month menu values
        ``4/6/8/10/12/14/16`` (CB:BE78..BEA6), the legal submission encodings are:
            0x44, 0x66, 0x88, 0xAA, 0xCC, 0xEE, 0x10

        This property intentionally decodes *only* those exact bytes. Later
        runtime transformations of ``Table B +$04`` are exposed separately
        through the raw high/low nibble helpers above.
        """
        b = int(self.status_b04) & 0xFF
        mapping = {0x44: 4, 0x66: 6, 0x88: 8, 0xAA: 10, 0xCC: 12, 0xEE: 14, 0x10: 16}
        return mapping.get(b)

    @property
    def training_kind4_remaining_counter(self) -> Optional[int]:
        """Strict raw remaining-month counter for the traced training kind ``4``.

        ROM basis:
          - submission stores one of ``0x44/0x66/0x88/0xAA/0xCC/0xEE/0x10``
          - monthly helper ``C5:8BAB(kind=#4, record)`` decrements the *full*
            16-bit low-counter word, then only the low byte is persisted via
            ``C9:5331``
          - because of that, the special submission byte ``0x10`` becomes
            ``0xFF`` after the first monthly decrement (not ``0x1F``)

        Therefore the currently confirmed strict decoder is:
          - if kind 4 is not active -> ``None``
          - if raw ``Table B+$04 == 0x10`` -> remaining counter is ``16``
          - otherwise -> remaining counter is simply the low nibble ``0..15``

        This exposes only the confirmed raw counter semantics; it does not add
        any higher-level interpretation beyond the training kind already traced.
        """
        if not self.training_kind4_pending:
            return None
        b = int(self.status_b04) & 0xFF
        if b == 0x10:
            return 16
        return b & 0x0F

    def task_kind_pending(self, kind: int) -> bool:
        """Whether the decoded Table-B command slots contain ``kind``."""
        return self.status_b03_has_kind(int(kind))

    def task_kind_remaining_counter(self, kind: int) -> int:
        """Current low-counter value for a timed task kind, or 0 when absent.

        GBA/SFC timed tasks in this project share the traced ``B+$04`` layout:
        a special byte ``0x10`` denotes the 16-month submit value; otherwise the
        low nibble is the current remaining counter.
        """
        if not self.task_kind_pending(int(kind)):
            return 0
        b = int(getattr(self, 'status_b04', 0)) & 0xFF
        if b == 0x10:
            return 16
        return b & 0x0F

    def task_kind_initial_counter(self, kind: int) -> int:
        """Initial/high counter for a timed task kind, using Python caches when known."""
        k = int(kind)
        if not self.task_kind_pending(k):
            return 0
        if k == 4:
            cached = int(getattr(self, 'training_initial_months_cache', 0) or 0)
            if cached > 0:
                return cached
        if k == 5:
            cached = int(getattr(self, 'manufacture_initial_months_cache', 0) or 0)
            if cached > 0:
                return cached
        b = int(getattr(self, 'status_b04', 0)) & 0xFF
        if b == 0x10:
            return 16
        high = (b >> 4) & 0x0F
        low = b & 0x0F
        return high if high > 0 else low

    @property
    def manufacture_kind5_pending(self) -> bool:
        """True when this officer has the GBA 製造 timed-task kind ``5``."""
        return self.task_kind_pending(5)

    @property
    def manufacture_kind5_remaining_counter(self) -> int:
        """Current remaining raw counter for GBA 製造 kind ``5``."""
        return self.task_kind_remaining_counter(5)

    @property
    def manufacture_kind5_initial_counter(self) -> int:
        """Initial/cache raw counter for GBA 製造 kind ``5``."""
        return self.task_kind_initial_counter(5)

    def effective_stat(self, stat_index: int) -> int:
        """Get effective stat including item bonus (C9 stat getter chain).

        ROM trace (HiROM):
          - C9:4D1D/4D6F/4E35: base stat + item bonus (no general cap)
          - C9:4C71 and C9:4DC1: special-case when item bonus == 100 (Imperial Seal / 玉璽),
            stat is set to 100 (not base + 100).

        Args:
            stat_index: OfficerStat value (0=Lead, 1=War, 2=Int, 3=Pol, 4=Charm)

        Returns:
            Effective stat (base + best item bonus). No general cap to 100;
            only a +100 item bonus forces the result to exactly 100.
        """
        try:
            from sangokushi4_py.data.constants import get_item_stat_bonus, OfficerStat
            charm_index = int(OfficerStat.CHARM)
        except Exception:
            def get_item_stat_bonus(_item_id, _stat_index):
                return 0
            charm_index = 4

        if stat_index < 0 or stat_index > 4:
            return 0
        if stat_index == charm_index:
            return self.effective_charm

        base_stats = [self.leadership, self.martial, self.intelligence, self.politics]
        base = base_stats[stat_index]

        bonus = get_item_stat_bonus(self.item_id, stat_index)
        # ROM special-case: a +100 bonus (e.g., Imperial Seal / 玉璽) sets the stat to 100.
        if bonus >= 100:
            return 100
        return base + bonus

    @property
    def effective_leadership(self) -> int:
        """Leadership + item bonus (C9:4C71, which_stat=0)."""
        return self.effective_stat(0)

    @property
    def effective_martial(self) -> int:
        """War/Martial + item bonus (C9:4D1D, which_stat=1)."""
        return self.effective_stat(1)

    @property
    def effective_intelligence(self) -> int:
        """Intelligence + item bonus (C9:4D6F, which_stat=2)."""
        return self.effective_stat(2)

    @property
    def effective_politics(self) -> int:
        """Politics + item bonus (C9:4E35, which_stat=3)."""
        return self.effective_stat(3)

    @property
    def effective_charm(self) -> int:
        """Charisma + item bonus.

        ROM trace:
          - C9:4DAE: base charm
          - C9:4DC1: adds best charm-related item bonus
            * if the chosen bonus is 100 (Imperial Seal / 玉璽), result is forced to 100
              (not base + 100)
            * otherwise: base + bonus (no general cap)

        Note: the ROM scans multiple item slots and uses the maximum bonus; our model
        keeps a single `item_id`, so this matches as long as the equipped item is the best one.
        """
        try:
            from sangokushi4_py.data.constants import get_item_stat_bonus
        except Exception:
            def get_item_stat_bonus(_item_id, _stat_index):
                return 0

        base = self.charm
        # which_stat=4 bonus (type 6 Imperial Seal: record[2])
        bonus_4 = get_item_stat_bonus(self.item_id, 4)
        # which_stat=5 bonus (universal charm: record[1], all items)
        bonus_5 = get_item_stat_bonus(self.item_id, 5)
        bonus = max(bonus_4, bonus_5)

        if bonus >= 100:
            return 100
        return base + bonus

    @property
    def war_ability(self) -> int:
        """Overall military capability (average of core combat stats)."""
        return (self.leadership + self.martial) // 2

    @property
    def stratagem_ability(self) -> int:
        """Overall stratagem capability."""
        return (self.intelligence + self.leadership) // 2

    @property
    def skills(self) -> list[str]:
        """List of available special abilities."""
        result = []
        skill_map = [
            ('skill_rockfall', '落石'), ('skill_infighting', '反间'),
            ('skill_weather', '天候变化'), ('skill_wind', '风向变化'),
            ('skill_fire', '火计'), ('skill_confusion', '混乱'),
            ('skill_chain', '连环'), ('skill_lightning', '落雷'),
            ('skill_repair', '修复'), ('skill_taunt', '骂声'),
            ('skill_false_report', '虚报'), ('skill_espionage', '谍报'),
        ]
        for attr, name in skill_map:
            if getattr(self, attr):
                result.append(name)
        return result


@dataclass
class City:
    """都市 (Toshi) - City/Province data.

    43 cities on the strategic map (from ROM CB:B0BC, 29-byte records).
    Tilemaps stored in banks E6-E7 (220-3520 byte blocks).
    """
    id: int = 0                    # City ID (0-42)
    name: str = ''                 # Japanese name
    name_ch: str = ''              # Chinese name used before language split
    name_chs: str = ''             # Simplified Chinese display name
    name_cht: str = ''             # Traditional Chinese display name
    name_ja: str = ''              # Japanese display name
    name_en: str = ''              # English display name

    # -- Ownership --
    force_id: int = -1             # Controlling faction (-1 = neutral)
    governor_id: int = -1          # Governor officer ID

    # -- Resources --
    population: int = 0            # Population in ROM units of 100 people
    gold: int = 0                  # Gold reserves
    food: int = 0                  # Food stores
    loyalty_people: int = 50       # People's loyalty (0-100)

    # -- Infrastructure --
    development: int = 0           # Economic development (0-200)
    commerce: int = 0              # Commercial development (0-200)

    # Technology / engineering base value used by several internal-affairs formulas.
    # ROM reference (HiROM): C6:6578 reads city +$1B (8-bit) as the internal “base”.
    # Modeled as 0-200 (see rom_caps.CITY_TECH_MAX).
    tech: int = 0                  # Technology / engineering (0-200)

    defense_level: int = 0         # Wall/fortification level (0-200, 0xFF=no wall)
    flood_control: int = 0         # Flood control (0-100)

    # -- Armaments / strategic inventory --
    # Manual: Possessions screen
    # - Crossbows/Strong/Auto/Horses are counted in units of 100.
    # - Rams/Catapults are single machines.
    horses: int = 0                # Horses (0-9999, units of 100)
    crossbows: int = 0             # Crossbows (0-9999, units of 100)
    strong_crossbows: int = 0      # Strong crossbows (0-9999, units of 100)
    auto_crossbows: int = 0        # Auto crossbows (0-9999, units of 100)
    battering_rams: int = 0        # Battering rams (0-1)
    catapults: int = 0             # Catapults (0-1)

    # -- GBA merchant / market runtime shell --
    # Exact runtime city fields from the GBA command family:
    #   +0x2C..+0x30 = rates / prices
    #   +0x4C..+0x54 = monthly remaining quotas
    #   +0x56        = availability bits
    # `merchant_static_flags` models the static city +0x1C trade flag byte.
    merchant_static_flags: int = 0
    rice_sell_rate: int = 0
    rice_buy_rate: int = 0
    xbow_price: int = 0
    strong_xbow_price: int = 0
    horse_price: int = 0
    rice_sell_quota: int = 0
    rice_buy_quota: int = 0
    horse_quota: int = 0
    xbow_quota: int = 0
    strong_xbow_quota: int = 0
    merchant_bits: int = 0
    runtime_flags_58: int = 0          # GBA city +0x58 raw runtime word
    manufacture_count: int = 0         # GBA city +0x4A manufacture count payload

    # -- Military --
    draft_pool: int = 0            # Available conscription pool (ROM units of 100 soldiers)
    stationed_officers: list = field(default_factory=list)  # Officer IDs

    # -- Geography --
    x: int = 0                     # Map X coordinate
    y: int = 0                     # Map Y coordinate
    # Raw static city +0x0C..+0x11 neighbor slots used by GBA `0x080AAACC`.
    static_neighbor_slots: list = field(default_factory=list)
    connected_cities: list = field(default_factory=list)  # Adjacent city IDs
    terrain_type: int = 0          # Dominant terrain

    # Map record flags (ROM CB:B0BC record last byte)
    map_flags: int = 0               # Bitfield (raw)

    # Wall state / fortification flags
    wall_flag: int = 0               # $7E:6E4B+city_id (0/1)
    fortified_flag: int = 0          # city[$08] fortification present (0/1)

    # Annual economy scratch values (ROM city struct stores these; we persist for determinism)
    yearly_dev_rate: int = 0         # city[$2A] (0-100)
    yearly_aux_rate: int = 0         # city[$2B] (0-100)
    land_rating: int = 0             # city[$2C] (0-255)
    pop_rating: int = 0              # city[$2D] (0-255)
    food_rating: int = 0             # city[$2E] (0-255)
    food_produced: int = 0           # city[$4D] (0-65535)
    harvest_flags: int = 0           # city[$53] bit flags
    flags_55: int = 0                # city[$55] bit flags (C6:7768 set / C6:777D clear)

    # Additional raw runtime bytes/words confirmed on traced paths.
    runtime_0b: int = 0xFFFF         # city candidate/officer word; 0xFFFF sentinel
    runtime_0d: int = 0xFFFF         # city candidate/officer word; 0xFFFF sentinel
    runtime_15: int = 0              # still-unnamed city-side raw word
    toboku: int = 0                  # GBA city +0x1F = 土木
    sanzoku: int = 0                 # GBA city +0x20 = 山賊

    # -- GBA city runtime mirror (0x02018588 + id*0x5C) --
    next_owned_city_id: int = -1
    head_owned_officer_id: int = -1
    head_slot5_ff_officer_id: int = -1
    head_slot6_ff_officer_id: int = -1
    head_captive_officer_id: int = -1
    frontier_tribe_slot_link_id: int = -1
    city_military_advisor_cache_id: int = -1
    city_civil_officer_cache_id: int = -1
    # GBA 君主「委任/属領」apply helper 0x080727C8 writes city+0x56 bit
    # 0x0800 and the delegate mode in city+0x58 bits 14..15.
    # delegate_type is the gameplay direct/delegated view; gba_delegate_mode
    # preserves the raw two-bit mode written by the native helper.
    delegate_type: int = 0
    gba_delegate_mode: int = 0
    city_class: int = 0
    gba_runtime_tail_5a: int = 0
    gba_city_command_dirty_flags: int = 0
    gba_runtime_raw_record: bytes = b''

    # -- GBA saved city-work mirror (0x0201A9A4 + id*0x64) --
    # This is the per-city companion of current city-work 0x0200F3EC.
    # Unknown bytes are preserved in the raw record; the traced battle-facing
    # bytes mirror the same offsets used by the current city-work terrain/env
    # loader: +0x0C map class, +0x0D weather, +0x0E/+0x0F lock counters,
    # +0x10 mode flag and +0x12 env flags.
    gba_saved_city_work_raw: bytes = b''
    gba_saved_city_work_flags: int = 0
    gba_saved_city_work_map_class: int = -1
    gba_saved_city_work_weather: int = 0
    gba_saved_city_work_weather_lock_counter: int = 0
    gba_saved_city_work_wind_lock_counter: int = 0
    gba_saved_city_work_mode_flag: int = 0
    gba_saved_city_work_env_flags: int = 0

    def harvest_flags_has(self, mask: int) -> bool:
        """Exact boolean wrapper for `C6:7705(mask, city)`.

        Confirmed ROM behaviour:
          - resolve city runtime struct via `D1:CE0C(city)`
          - read word `city[$53]`
          - AND with `mask`
          - return `C1:F61A(...)` => nonzero -> 1, zero -> 0

        Strict code exposes this as a Python bool while preserving the raw bitfield in
        `City.harvest_flags`.
        """
        return (int(self.harvest_flags) & int(mask)) != 0

    def flags55_has(self, mask: int) -> bool:
        """Exact boolean wrapper for `C6:775A(mask, city)`.

        Confirmed ROM behaviour mirrors `C6:7705`, but reads `city[$55]`.
        """
        return (int(self.flags_55) & int(mask)) != 0

    def runtime58_has(self, mask: int) -> bool:
        """Raw bit test over GBA city `+0x58`."""
        return (int(getattr(self, 'runtime_flags_58', 0)) & int(mask)) != 0

    def set_runtime58_bits(self, mask: int, enabled: bool = True) -> int:
        """Set/clear raw bits in GBA city `+0x58`."""
        value = int(getattr(self, 'runtime_flags_58', 0)) & 0xFFFF
        mask16 = int(mask) & 0xFFFF
        if enabled:
            value |= mask16
        else:
            value &= (~mask16) & 0xFFFF
        self.runtime_flags_58 = value & 0xFFFF
        return self.runtime_flags_58

    @property
    def runtime58_training_pending(self) -> bool:
        """GBA 訓練 city-side pending latch on `city +0x58 bit 0x0002`."""
        return self.runtime58_has(GBA_CITY_RUNTIME58_TRAINING_PENDING)

    def set_runtime58_training_pending(self, enabled: bool = True) -> int:
        """Set/clear the traced city-side 訓練 pending latch on `+0x58`."""
        return self.set_runtime58_bits(GBA_CITY_RUNTIME58_TRAINING_PENDING, enabled)

    @property
    def runtime58_top2(self) -> int:
        """Raw getter for `(city+0x58 & 0xC000) >> 14`."""
        return (int(getattr(self, 'runtime_flags_58', 0)) & GBA_CITY_RUNTIME58_TOP2_MASK) >> 14

    @property
    def manufacture_choice(self) -> int:
        """Current manufacture choice decoded from GBA city `+0x58 bits 8..10`.

        Choice ``0`` is a real item (弩), while an empty raw bit-field also
        decodes to ``0``.  The city-side quantity at ``city+0x4A`` is therefore
        the active/inactive discriminator.
        """
        if int(getattr(self, 'manufacture_count', 0)) <= 0:
            return -1
        raw = (int(getattr(self, 'runtime_flags_58', 0)) & GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_MASK) >> GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_SHIFT
        return raw if raw in MANUFACTURE_CHOICES else -1

    def set_manufacture_choice(self, choice: int) -> int:
        """Write manufacture choice into GBA city `+0x58 bits 8..10`."""
        raw = int(getattr(self, 'runtime_flags_58', 0)) & (~GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_MASK & 0xFFFF)
        c = int(choice)
        if c in MANUFACTURE_CHOICES:
            raw |= (c << GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_SHIFT) & GBA_CITY_RUNTIME58_MANUFACTURE_CHOICE_MASK
        self.runtime_flags_58 = raw & 0xFFFF
        return self.runtime_flags_58

    @property
    def manufacture_choice_name(self) -> str:
        """Human-readable manufacture choice label."""
        return MANUFACTURE_CHOICE_NAMES.get(int(getattr(self, 'manufacture_choice', -1)), '(无)')

    @property
    def manufacture_active(self) -> bool:
        """Whether the city currently has a pending manufacture payload."""
        return int(getattr(self, 'manufacture_choice', -1)) in MANUFACTURE_CHOICES and int(getattr(self, 'manufacture_count', 0)) > 0

    def set_manufacture_count(self, count: int) -> int:
        """Write the city-side manufacture count payload (`city+0x4A`)."""
        self.manufacture_count = max(0, int(count)) & 0xFFFF
        if int(self.manufacture_count) <= 0:
            self.set_manufacture_choice(-1)
        return self.manufacture_count

    def set_manufacture_state(self, choice: int, count: int) -> None:
        """Commit the current city-side manufacture payload."""
        self.set_manufacture_choice(choice)
        self.set_manufacture_count(count)
        if int(self.manufacture_count) > 0 and int(choice) in MANUFACTURE_CHOICES:
            self.set_manufacture_choice(choice)

    def clear_manufacture_state(self) -> None:
        """Clear the current city-side manufacture payload."""
        self.manufacture_count = 0
        self.set_manufacture_choice(-1)

    def merchant_has(self, mask: int) -> bool:
        """GBA merchant availability-bit test over city `+0x56`."""
        return (int(self.merchant_bits) & int(mask)) != 0

    @property
    def merchant_can_sell_rice(self) -> bool:
        return self.merchant_has(MERCHANT_FLAG_SELL_RICE)

    @property
    def merchant_can_buy_rice(self) -> bool:
        return self.merchant_has(MERCHANT_FLAG_BUY_RICE)

    @property
    def merchant_can_buy_weapons(self) -> bool:
        return self.merchant_has(MERCHANT_FLAG_WEAPON)

    @property
    def merchant_can_buy_horses(self) -> bool:
        return self.merchant_has(MERCHANT_FLAG_HORSE)

    @property
    def merchant_unlimited_sell_rice(self) -> bool:
        return (int(self.merchant_static_flags) & MERCHANT_STATIC_UNLIMITED_SELL_RICE) != 0

    @property
    def merchant_unlimited_buy_rice(self) -> bool:
        return (int(self.merchant_static_flags) & MERCHANT_STATIC_UNLIMITED_BUY_RICE) != 0

    @property
    def merchant_unlimited_weapon(self) -> bool:
        return (int(self.merchant_static_flags) & MERCHANT_STATIC_UNLIMITED_WEAPON) != 0

    @property
    def merchant_unlimited_horse(self) -> bool:
        return (int(self.merchant_static_flags) & MERCHANT_STATIC_UNLIMITED_HORSE) != 0

    @property
    def wall_flag_exists_runtime17(self) -> bool:
        """Strict wrapper for `C5:BEC5(city)`.

        Confirmed ROM chain:
          - `C5:BEC5(city)` -> `C6:6203(city)` -> raw byte `city[$17]`
          - if `city[$17] == 0xFF` => return 0
          - else `D1:D606(city[$17])` => boolean on the separate `$7E:6E4B+idx` wall-flag array

        In the strict Python model, `city[$17]` is persisted as `City.defense_level` and the
        separate wall array is persisted as `City.wall_flag`, so the exact currently-modelled
        equivalent is:
          `defense_level != 0xFF and wall_flag != 0`
        """
        return int(self.defense_level) != 0xFF and int(self.wall_flag) != 0

    @property
    def flags55_training_pending(self) -> bool:
        """ROM-confirmed city[$55] bit $0002 used by the training submission path.

        Evidence chain:
          - `CB:9E84` tail does `JSL C6:7768(mask=#0002, city)` after training submission
          - the traced completion-tail block begins at `C5:8F0F`, after the preceding `C6:6864` city[$1E] add-cap write, and its first raw write is `JSL C6:777D(mask=#0002, city)`
        """
        return self.flags55_has(0x0002)


    @property
    def runtime_0b_candidate_officer_id(self) -> Optional[int]:
        """Strict interpretation of city[$0B] as an officer-id candidate slot.

        This is now hard-confirmed because `C5:B996` passes the chosen value
        into `C9:50ED`, which is an officer-id based getter. The strict model
        keeps the field raw and only exposes `None` for the `0xFFFF` sentinel.
        """
        v = int(self.runtime_0b) & 0xFFFF
        return None if v == 0xFFFF else v

    @property
    def runtime_0d_candidate_officer_id(self) -> Optional[int]:
        """Strict interpretation of city[$0D] as an officer-id candidate slot."""
        v = int(self.runtime_0d) & 0xFFFF
        return None if v == 0xFFFF else v

    # City task slot(s) (ROM C8 state machine)
    # CITY command (内政四项) persistent task slots (Farm/Dam/Econ/Tech)
    policy_tasks: list = field(default_factory=lambda: [
        CityPolicyTask(kind=CITY_POLICY_FARM),
        CityPolicyTask(kind=CITY_POLICY_DAM),
        CityPolicyTask(kind=CITY_POLICY_ECON),
        CityPolicyTask(kind=CITY_POLICY_TECH),
    ])

    tasks: list = field(default_factory=list)  # CityTask records

    # ROM BUILD input cache (city work +$47). Used as the default param for
    # 弩/强弩/连弩 numeric input; default 20 when empty/invalid.
    domestic_param_cache: int = 20


    # --- Convenience helpers (keep gameplay rules in one place) ---
    def set_defense_level(self, value: int) -> None:
        """Set 城防(defense_level) using the SFC byte/sentinel convention.

        Strict note:
        - defense_level itself is an 8-bit runtime field.
        - 0xFF is the ROM sentinel used by siege routines for "no walls".
        - wall_flag / fortified_flag live in separate ROM arrays and are **not**
          derived from defense_level here. Any caller that knows those flags must
          set them explicitly.
        """
        self.defense_level = int(value) & 0xFF


@dataclass
class Force:
    """勢力 (Seiryoku) - Faction/Force data.

    Up to 42 active forces. Each force controls cities and commands officers.
    AI behavior routed through CE:HUCOM_MAIN → D0:EVERYTURN → D1 strategic AI.
    """
    id: int = 0                    # Force ID
    name: str = ''                 # Force name (often the ruler's name)
    name_chs: str = ''             # Simplified Chinese display name
    name_cht: str = ''             # Traditional Chinese display name
    name_ja: str = ''              # Japanese display name
    name_en: str = ''              # English display name
    ruler_id: int = -1             # Ruler officer ID

    # -- Territory --
    cities: list = field(default_factory=list)      # Controlled city IDs
    capital_city_id: int = -1      # Capital city

    # -- Officers --
    officers: list = field(default_factory=list)     # Officer IDs in service

    # -- GBA force/special-slot runtime mirror (0x020194FC + id*0x38) --
    head_officer_id: int = -1
    head_city_id: int = -1
    # GBA force runtime +0x08/+0x09 are separate COM target slots.
    force_soldiers_100_total: int = 0
    com_alliance_target_force_slot: int = -1
    com_attack_target_force_slot: int = -1
    force_composite_summary: int = 0
    directed_relations: dict = field(default_factory=dict)
    break_alliance_marker_0a: int = 0
    target_force_slot: int = -1
    target_city_id: int = -1
    wandering_pending_city_id: int = -1
    wandering_pending_city_gold: int = 0
    wandering_pending_city_food: int = 0
    wandering_pending_city_metric: int = 0
    wandering_pending_city_sanzoku: int = 0
    wandering_pending_city_toboku: int = 0
    diplomacy_descriptor_field: int = 0
    gba_runtime_raw_record: bytes = b''

    # -- Resources --
    total_gold: int = 0            # Total gold across all cities
    total_food: int = 0            # Total food across all cities
    total_soldiers: int = 0        # Total army size

    # -- Diplomacy --
    # ROM: Two-tier Markov chain relation model (D0:44D8, D0:45B2)
    # tier1 ($7E3DAB): long-term strategic relation (0-4), updated per-turn via BD4A matrix
    # tier2 ($7E3E04): short-term diplomatic stance (0-2), updated per-turn via BD87 matrix
    diplomacy_tier1: dict = field(default_factory=dict)  # {force_id: int 0-4}
    diplomacy_tier2: dict = field(default_factory=dict)  # {force_id: int 0-2}
    # strict: numeric display value derived from tiers
    relations: dict = field(default_factory=dict)    # {force_id: int}
    allied_with: list = field(default_factory=list)  # Allied force IDs
    # GBA `0x02013536` normal-force alliance-term matrix mirror.
    # key = target normal force id, value byte: low6=remaining months, bit7=formal alliance.
    alliance_terms: dict = field(default_factory=dict)
    # GBA `0x02013500 + 0x1F7 + force*0x2B + city` report / infiltration table.
    # key = city id 0..42, value byte = report/infiltration level consumed by strategy/info helpers.
    city_report_levels: dict = field(default_factory=dict)
    at_war_with: list = field(default_factory=list)  # Enemy force IDs (hostile bits)
    # ROM: D1:93AE trade state is a bit set/clear, not numeric
    trade_partners: list = field(default_factory=list)  # Force IDs with active trade

    # -- Turn Time (Multi-turn System) --
    # ROM: Domestic commands consume an internal "turn" count (C5:9203) and the
    # UI advances a global remaining-time counter during the active force's turn.
    # CLI model: we track *used* time (0..30) on the force for the current month.
    # It resets every month after all forces have acted.
    turn_days_used: int = 0

    @property
    def is_alive(self) -> bool:
        """Force exists if it has cities or an active GBA wandering packet.

        GBA 放浪 stores a living-but-cityless force in force runtime +0x2A..+0x34.
        Treating that packet as alive keeps the pipeline available until
        旗揚げ consumes the pending-city payload.
        """
        return len(self.cities) > 0 or int(getattr(self, 'wandering_pending_city_id', -1)) >= 0

    def sync_directed_relations_raw_record(self) -> None:
        raw = self.gba_runtime_raw_record
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b''
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        elif isinstance(raw, memoryview):
            raw = raw.tobytes()
        if not isinstance(raw, bytes):
            raw = b''
        buf = bytearray(raw[:GBA_FORCE_RUNTIME_RECORD_SIZE])
        if len(buf) < GBA_FORCE_RUNTIME_RECORD_SIZE:
            buf.extend(bytes(GBA_FORCE_RUNTIME_RECORD_SIZE - len(buf)))
        rel = getattr(self, 'directed_relations', {}) or {}
        for target in range(GBA_FORCE_RUNTIME_RELATION_COUNT):
            value = 0
            if isinstance(rel, dict):
                if target in rel:
                    value = int(rel[target])
                elif str(target) in rel:
                    value = int(rel[str(target)])
            buf[GBA_FORCE_RUNTIME_RELATION_BASE + target] = max(0, min(255, value)) & 0xFF
        self.gba_runtime_raw_record = bytes(buf)

    def sync_com_target_slots_raw_record(self) -> None:
        raw = self.gba_runtime_raw_record
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b''
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        elif isinstance(raw, memoryview):
            raw = raw.tobytes()
        if not isinstance(raw, bytes):
            raw = b''
        buf = bytearray(raw[:GBA_FORCE_RUNTIME_RECORD_SIZE])
        if len(buf) < GBA_FORCE_RUNTIME_RECORD_SIZE:
            buf.extend(bytes(GBA_FORCE_RUNTIME_RECORD_SIZE - len(buf)))
        alliance = int(getattr(self, 'com_alliance_target_force_slot', -1))
        attack = int(getattr(self, 'com_attack_target_force_slot', -1))
        buf[0x08] = 0xFF if alliance < 0 else alliance & 0xFF
        buf[0x09] = 0xFF if attack < 0 else attack & 0xFF
        self.gba_runtime_raw_record = bytes(buf)


@dataclass
class BattleUnit:
    """战斗单位 - Battle unit on the hex grid.

    Corresponds to the battle system in banks CB (AI) and CF (mechanics).
    State tracked at $7E43E0 (active unit), $7E46A4 (target).
    Maximum 20 units per battle.
    """
    id: int = 0                    # Unit slot (0-19)
    officer_id: int = -1           # Commanding officer
    force_id: int = -1             # Which side

    # -- Position (hex grid) --
    x: int = 0                     # Hex column
    y: int = 0                     # Hex row

    # -- Combat stats --
    soldiers: int = 0              # Troop count (HP equivalent)
    max_soldiers: int = 0          # Starting troop count
    attack: int = 0                # ATK (derived from officer martial + unit type)
    defense: int = 0               # DEF
    morale: int = 75               # Unit morale (0-100), ROM offset $14; strict default $4B=75
    training: int = 75             # Drill level (0-100), ROM offset $15; strict default $4B=75
    movement: int = 3              # Movement range per turn (hex tiles)

    # -- Unit type --
    unit_type: int = 0             # 0=infantry, 1=archers, 2=cavalry, 3=naval

    # -- Status effects --
    # ROM uses a numeric counter at offset $17 (D1:6930), initial=50.
    # Visual type at offset $16 (C4:62BE): 2=confusion, 3=chain, 4=stun.
    # Counter decremented ONLY by combat: CA:6CAD (iter+1)*7, CA:B88E value*5.
    # NO per-turn auto-decrement in ROM.
    is_confused: bool = False      # C4:62BE type 2
    is_stunned: bool = False       # C4:62BE type 4
    is_poisoned: bool = False      # (not a ROM status; kept for compat)
    is_paralyzed: bool = False     # C4:62BE type 3 (chain)
    morale_debuff: bool = False
    atk_debuff: bool = False
    def_debuff: bool = False
    status_turns: int = 0          # ROM offset $17 numeric counter (initial 50)

    # -- AI state (from $7E43E6-$7E43EB) --
    formation_mode: int = 0        # 0=solo, 1=leader, 2=member
    formation_leader_id: int = -1  # Formation leader unit ID
    can_act: bool = True           # Action available flag
    can_move: bool = True          # Movement available flag
    can_retreat: bool = False      # Retreat flag
    is_defending: bool = False     # CB:3B6A wait → defending stance
    wait_recovery: int = 0         # Internal wait-recovery gauge (runtime-B +0x17 semantic alias)
    fire_arrow_uses_byte: int = 0  # Exact runtime-B +0x18 raw byte
    battle_runtime_flags1a: int = -1  # Exact runtime-B +0x1A halfword mirror
    # GBA local-war persistent-status shell.  Kept in sync with the owning
    # officer where possible so CLI battle units survive strict save/load.
    battle_status_flags: int = 0

    # ROM-backed materialization metadata (template/init-entry shell)
    template_init_entry_index: int = -1
    template_base_slot_or_anchor: int = 0
    template_packed_placement_descriptor: int = 0
    template_active_materialized_flag: int = 0
    template_processed_flag: int = 0

    # Linked-root / multi-officer ownership shell
    linked_root_officer_id: int = -1
    linked_member_officer_ids: list = field(default_factory=list)
    linked_row_index: int = -1
    linked_row_col: int = -1
    runtime_capability_byte: int = 0
    runtime_readiness_byte: int = 0
    mode_next_officer_id: int = -1
    entry_battle_class: int = -1
    entry_lane_value: int = -1
    entry_branch: str = ''
    entry_first_placement_param: int = 0
    entry_placement_bias_flag: int = 0
    entry_selected_family: str = ''
    entry_projection_trace_source: str = ''
    entry_placement_order_index: int = -1
    entry_runtime_valid_cell_source: str = ''
    entry_runtime_distance_source: str = ''
    entry_runtime_rand_source: str = ''
    entry_runtime_edge_flag_source: str = ''
    entry_runtime_adjacency_source: str = ''
    entry_runtime_zone_gate_source: str = ''
    entry_runtime_family_reason: str = ''
    entry_runtime_family_city_gate_open: bool = False
    entry_runtime_family_cd4_hint: bool = False
    entry_runtime_family_rand100_roll: int = -1
    entry_manual_replay_source: str = ''
    entry_manual_initial_cursor_source: str = ''
    entry_manual_reseed_cursor_source: str = ''
    entry_live_state_rng_seed_before: int = 0
    entry_live_state_rng_seed_after: int = 0
    entry_live_state_score_table: tuple = field(default_factory=tuple)
    entry_live_state_occupancy_map: tuple = field(default_factory=tuple)
    entry_live_state_runtime_a_after: bytes = b''
    entry_live_state_runtime_b_after: bytes = b''
    entry_live_state_first_officer_runtime_a_after: bytes = b''
    entry_live_state_first_officer_runtime_b_after: bytes = b''
    entry_live_state_current_city_work_after: bytes = b''
    entry_live_state_current_battle_work_after: bytes = b''
    entry_live_state_fire_bitmap_after: bytes = b''
    entry_live_state_wram_diff_regions: tuple = field(default_factory=tuple)
    entry_live_state_untracked_ewram_diff_regions: tuple = field(default_factory=tuple)
    entry_live_state_iwram_diff_regions: tuple = field(default_factory=tuple)

    # Battle-runtime provenance / command-shell mirrors.
    last_ai_decision: dict = field(default_factory=dict)
    last_command_shell: tuple = field(default_factory=tuple)
    last_command_shell_reasons: dict = field(default_factory=dict)
    runtime_shell_snapshot: dict = field(default_factory=dict)
    runtime_provenance_events: list = field(default_factory=list)

    @property
    def mobility(self) -> int:
        """Semantic alias for movement / 機動力."""
        return int(self.movement)

    @mobility.setter
    def mobility(self, value: int) -> None:
        self.movement = max(0, int(value))

    @property
    def troop_count(self) -> int:
        """Semantic alias for battle troop count / 兵数."""
        return int(self.soldiers)

    @troop_count.setter
    def troop_count(self, value: int) -> None:
        self.soldiers = max(0, int(value))

    @property
    def is_alive(self) -> bool:
        return self.soldiers > 0

    @property
    def hp_ratio(self) -> float:
        """Current HP as fraction of max."""
        if self.max_soldiers == 0:
            return 0.0
        return self.soldiers / self.max_soldiers


@dataclass
class BattleState:
    """战斗状态 - Complete battle state.

    The battle system uses banks CB (AI) and CF (mechanics).
    CE:SET_TURNTBL builds the two-group mode-byte schedule.  Per-mode COM
    candidates are separately stable-sorted by the callback at 0x08023594.
    """
    # -- Participants --
    attacker_force_id: int = -1
    defender_force_id: int = -1
    units: list = field(default_factory=list)  # List[BattleUnit]

    # -- Map --
    map_width: int = 20
    map_height: int = 11          # GBA exact battle board height (0x0803F660)
    terrain: list = field(default_factory=list)  # 2D terrain grid (legacy display shell)
    terrain_raw_layer: bytes = b''              # Exact 0x0200F960 output
    terrain_low_layer: bytes = b''              # Exact 0x0200F648 output
    terrain_high_layer: bytes = b''             # Exact 0x0200F884 output
    terrain_map_class: int = 0                  # current_city_work[0x0C]
    terrain_mode_flag: int = 0                  # current_city_work[0x10]
    battle_template_index: int = -1             # Exact selected template index
    battle_template_offset: int = 0             # Exact selected resource offset
    battle_template_payload: bytes = b''        # Exact decompressed graphics payload at 0x02030000
    battle_template_init_block: bytes = b''     # Independent exact 0x020221FC/0x280 raw mirror
    battle_template_init_entries: list = field(default_factory=list)
    battle_template_prelude_index: int = -1     # Non-naval prelude index (0x1E) when present
    battle_template_prelude_offset: int = 0
    battle_template_prelude_payload: bytes = b''
    fixed_deployment_template: bytes = b''      # Exact 0x081E3780 payload
    current_battle_city_id: int = -1            # Mirrors current battle city work-context
    gba_current_city_work_raw: bytes = b''       # Full 0x0200F3EC current city-work block
    gba_current_city_work_summary: dict = field(default_factory=dict)
    gba_current_battle_work_raw: bytes = b''     # Full 0x0200F450 current battle-work block
    gba_current_battle_work_summary: dict = field(default_factory=dict)
    battle_result_winner_side_0200f450_5: int = -1
    battle_result_state_0200f450_6: int = -1
    battle_ruler_defeat_bits_0200f450_8: int = -1
    last_battle_stage_transition_0804a894: dict = field(default_factory=dict)
    last_battle_result_conversion_0804ae20: dict = field(default_factory=dict)
    battle_result_conversion_history: list = field(default_factory=list)
    gba_battle_terrain_snapshot_summary: dict = field(default_factory=dict)
    linked_root_groups: dict = field(default_factory=dict)          # current alive linked-root -> live unit ids
    linked_packet_rows: dict = field(default_factory=dict)          # current alive linked rows by side
    entry_linked_root_groups: dict = field(default_factory=dict)    # entry-time linked-root provenance snapshot
    entry_linked_packet_rows: dict = field(default_factory=dict)    # entry-time linked rows by side
    command_menu_stage: int = 0                 # Best-effort shell for 0x0200F450[2]
    initial_environment_seed_note: str = ''
    initial_environment_seed: dict = field(default_factory=dict)
    initial_environment_seed_modeled: bool = False
    battle_display_surface: dict = field(default_factory=dict)
    battle_display_surface_history: list = field(default_factory=list)
    native_battle_display_chain_pending: bool = False
    battle_entry_scene_flags: int = 0
    # 0x0804D17C calls 0x080B1ED4(..., 1) before the battle turn loop.  The
    # latter writes the global scene mode at 0x0201CE70; battle exit helpers
    # consume that live value through 0x080B3BD8.  BattleState represents this
    # active scene, so these are explicit ROM-rooted initial values, not a
    # missing-state fallback.
    battle_scene_gate_0201ce48: int = 1
    battle_scene_mode_0201ce70: int = 1
    battle_entry_runtime_xy_rand_streams: dict = field(default_factory=dict)
    battle_entry_runtime_edge_flags: dict = field(default_factory=dict)
    battle_entry_runtime_adjacency_zero_cells: dict = field(default_factory=dict)
    battle_entry_runtime_zone_gate_open_cells: dict = field(default_factory=dict)
    battle_entry_runtime_family_rand100_rolls: dict = field(default_factory=dict)
    battle_entry_manual_chooser_plans: dict = field(default_factory=dict)
    battle_entry_manual_initial_cursor_xy: dict = field(default_factory=dict)
    battle_entry_manual_reseed_cursor_xy: dict = field(default_factory=dict)
    entry_rng_seed_before: int = 0            # Seed before attacker/defender entry replay chain
    entry_rng_seed_after: int = 0             # Seed after both sides finish entry replay
    entry_live_state_score_tables: dict = field(default_factory=dict)
    entry_live_state_occupancy_maps: dict = field(default_factory=dict)
    entry_live_state_runtime_a_blocks: dict = field(default_factory=dict)
    entry_live_state_runtime_b_blocks: dict = field(default_factory=dict)
    entry_live_state_first_officer_runtime_a_blocks: dict = field(default_factory=dict)
    entry_live_state_first_officer_runtime_b_blocks: dict = field(default_factory=dict)
    entry_live_state_current_city_work_blocks: dict = field(default_factory=dict)
    entry_live_state_current_battle_work_blocks: dict = field(default_factory=dict)
    entry_live_state_fire_bitmaps: dict = field(default_factory=dict)
    entry_live_state_wram_diff_regions: dict = field(default_factory=dict)
    entry_live_state_untracked_ewram_diff_regions: dict = field(default_factory=dict)
    entry_live_state_iwram_diff_regions: dict = field(default_factory=dict)
    entry_live_state_rng_before: dict = field(default_factory=dict)
    entry_live_state_rng_after: dict = field(default_factory=dict)
    entry_live_state_last_score_table: tuple = field(default_factory=tuple)
    entry_live_state_last_occupancy_map: tuple = field(default_factory=tuple)

    # GBA route-score work shell (0x0200F03C / 0x0200F3C4 / 0x0802E7E4)
    route_score_grid: tuple = field(default_factory=tuple)
    route_reverse_dir_buffer: tuple = field(default_factory=tuple)
    route_work_snapshot: dict = field(default_factory=dict)
    last_route_build: dict = field(default_factory=dict)
    last_reverse_path: dict = field(default_factory=dict)
    # GBA selected-unit movement shell (0x0803090C / 0x080300E0 / 0x0802FFD0).
    last_battle_move: dict = field(default_factory=dict)
    battle_move_history: list = field(default_factory=list)
    # GBA post-step contact / local target chooser shell (0x0802F754 / 0x0802F7B4).
    last_battle_contact: dict = field(default_factory=dict)
    battle_contact_history: list = field(default_factory=list)
    last_battle_attack: dict = field(default_factory=dict)
    battle_attack_history: list = field(default_factory=list)
    last_force_head_no_city_group_exit: dict = field(default_factory=dict)
    force_head_no_city_group_exit_history: list = field(default_factory=list)
    last_player_unit_no_city_exit: dict = field(default_factory=dict)
    player_unit_no_city_exit_history: list = field(default_factory=list)
    engineering_hazard_cells: tuple = field(default_factory=tuple)

    # Battle-runtime provenance / shell mirrors.
    runtime_provenance_log: list = field(default_factory=list)
    runtime_shell_snapshots: dict = field(default_factory=dict)
    runtime_environment_snapshot: dict = field(default_factory=dict)
    runtime_environment_history: list = field(default_factory=list)
    direction_priority_atlas: tuple = field(default_factory=tuple)
    last_direction_priority: dict = field(default_factory=dict)
    ai_decision_provenance: dict = field(default_factory=dict)
    command_shell_options_by_officer: dict = field(default_factory=dict)
    command_shell_reason_by_officer: dict = field(default_factory=dict)
    last_ai_strategy_scratch: dict = field(default_factory=dict)
    ai_strategy_scratch_history: list = field(default_factory=list)
    last_lightning_chain: dict = field(default_factory=dict)
    last_fire_arrow_runtime: dict = field(default_factory=dict)
    last_rockfall_runtime: dict = field(default_factory=dict)
    last_weather_change: dict = field(default_factory=dict)
    weather_change_history: list = field(default_factory=list)
    last_wind_change: dict = field(default_factory=dict)
    wind_change_history: list = field(default_factory=list)
    # GBA per-round persistent-status decay over 混乱 / 連環 (`0x08034270`).
    last_status_decay: dict = field(default_factory=dict)
    status_decay_history: list = field(default_factory=list)
    # GBA top-level 消火 / 門の修復 command records.
    last_fire_clear: dict = field(default_factory=dict)
    fire_clear_history: list = field(default_factory=list)
    last_gate_repair: dict = field(default_factory=dict)
    gate_repair_history: list = field(default_factory=list)
    # GBA battle scene main-loop / settlement surface (`0x080B9EC8` handoff).
    last_battle_scene_loop: dict = field(default_factory=dict)
    battle_scene_history: list = field(default_factory=list)
    battle_scene_materialize_summary: dict = field(default_factory=dict)
    battle_scene_settlement: dict = field(default_factory=dict)
    battle_scene_main_loop_modeled: bool = False
    native_battle_body_pending: bool = False
    final_resolution: dict = field(default_factory=dict)
    round_runtime_mode_orders: dict = field(default_factory=dict)
    # GBA current-battle city field / side-local supply mirror.
    # The battle loop now calls the modeled 0x08033F44 per-round tick and
    # keeps attacker/defender gold-food stores separate from strategic city
    # inventories, matching the native side-local work-buffer shape.
    side_local_gold_by_side: dict = field(default_factory=dict)
    side_local_food_by_side: dict = field(default_factory=dict)
    last_current_battle_city_tick: dict = field(default_factory=dict)
    current_battle_city_tick_history: list = field(default_factory=list)
    current_battle_city_tick_modeled: bool = False

    # Shared fire-bit / presenter-origin shell (0x0200F3EC + 0x46 family)
    fire_bitmap: bytearray = field(default_factory=lambda: bytearray((20 * 11 + 7) // 8))
    fire_cells: tuple = field(default_factory=tuple)
    # GBA shared battle-cell bitmap at current city-work +0x46.  The same
    # getter/setter family (0x0803E8EC / 0x0803E968) is consumed by movement,
    # fire and several placement gates, so keep a byte mirror separate from the
    # user-facing fire-cell tuple.
    battle_cell_bitmap: bytearray = field(default_factory=lambda: bytearray((20 * 11 + 7) // 8))
    cell_bit_carry_gate: bool = True
    hidden_marker_cells: tuple = field(default_factory=tuple)
    hidden_marker_gate: bool = True
    current_battle_gate_active: bool = False
    direct_move_target_gate_blocked: bool = False
    direct_move_selected_gate_blocked: bool = False
    last_battle_cell_bit_carry: dict = field(default_factory=dict)
    battle_cell_bit_carry_history: list = field(default_factory=list)
    last_optional_attack_prompt: dict = field(default_factory=dict)
    optional_attack_prompt_history: list = field(default_factory=list)
    fire_origin_enabled: bool = False
    fire_origin_x: int = 0xFF
    fire_origin_y: int = 0xFF

    # Gate-state mirror for siege battle 門の修復 / gate assault families.
    gate_state_0200f3ec11: int = 0
    gate_cap_081e3938: int = 100

    # -- Turn management --
    turn_number: int = 0
    turn_order: list = field(default_factory=list)  # Unit IDs in action order
    mode_order: list = field(default_factory=list)  # SET_TURNTBL output bytes before the 0xFF terminator
    mode_order_terminated: tuple = field(default_factory=tuple)
    mode_first_officers: dict = field(default_factory=dict)  # current alive mode byte -> first officer shell
    entry_mode_first_officers: dict = field(default_factory=dict)  # entry-time first-officer provenance snapshot
    mode_next_by_officer: dict = field(default_factory=dict)  # current alive mode ring next pointers
    entry_mode_next_by_officer: dict = field(default_factory=dict)  # entry-time raw/provenance mode-next snapshot
    current_unit_index: int = 0    # Index into turn_order
    current_mode_byte: int = -1    # Current 0x0200F450+2 mode byte (0..5)
    current_mode_order_index: int = 0
    current_selected_officer_id: int = 0xFFFF
    selected_secondary_widget_created_0200fd5c: int = 0
    selected_secondary_widget_descriptor_0200fd48_raw: bytes = bytes(0x14)
    last_player_selected_unit_step: dict = field(default_factory=dict)
    player_selected_unit_step_history: list = field(default_factory=list)
    selected_unit_overlay_latch_0200fb0c: int = 0
    selected_unit_overlay_latch_0200fb0e: int = 0
    last_player_primary_command_dispatch: dict = field(default_factory=dict)
    player_primary_command_dispatch_history: list = field(default_factory=list)
    last_player_enemy_target_menu_dispatch: dict = field(default_factory=dict)
    player_enemy_target_menu_dispatch_history: list = field(default_factory=list)
    last_player_occupied_target_resolution: dict = field(default_factory=dict)
    player_occupied_target_resolution_history: list = field(default_factory=list)
    last_player_target_resolution: dict = field(default_factory=dict)
    player_target_resolution_history: list = field(default_factory=list)
    last_set_turn_table: dict = field(default_factory=dict)
    last_current_mode_auto_strategy: dict = field(default_factory=dict)
    current_mode_auto_strategy_history: list = field(default_factory=list)

    # -- Battle type --
    is_siege: bool = False         # Siege battle (affects gate/wall mechanics)
    is_naval: bool = False         # Naval battle

    # -- Weather / environment --
    weather: int = 0               # GBA: 0=晴, 1=曇, 2=雨雲, 3=雨, 4=豪雨
    wind_direction: int = 0        # GBA: 0..5 = 上/右上/右下/下/左下/左上
    wind_state: int = 2            # GBA: 0..2 where 2 = 無風 / calm
    weather_locked: bool = False   # Set by 天候変化 until lock-expiry helper clears it
    wind_locked: bool = False      # Set by 風向き変化 until lock-expiry helper clears it
    weather_lock_turns: int = 0    # Mirrors 0x0200F3FA counter semantics at a high level
    wind_lock_turns: int = 0       # Mirrors 0x0200F3FB counter semantics at a high level

    @property
    def active_unit(self) -> Optional['BattleUnit']:
        """Currently acting unit ($7E43E0)."""
        if 0 <= self.current_unit_index < len(self.turn_order):
            uid = self.turn_order[self.current_unit_index]
            for u in self.units:
                if u.id == uid and u.is_alive:
                    return u
        return None


@dataclass
class GbaWarLaunchRecord:
    """GBA military 戦争 prelaunch record / 0x020220E8 packet shell.

    Persistent diagnostic/history record for the confirmed GBA pre-battle
    launch chain.  It captures the values that `0x08093C09` prepares before
    `0x08093388` decides whether to hand off immediately to the battle scene
    or return through a deferred/support path.
    """

    source_city_id: int = -1
    target_city_id: int = -1
    source_force_id: int = -1
    target_force_id: int = -1
    attacker_ids: tuple = field(default_factory=tuple)
    carried_gold: int = 0
    carried_food: int = 0
    carried_catapults: int = 0
    carried_rams: int = 0
    remaining_catapults: int = 0
    remaining_rams: int = 0
    editor_ret: int = -1
    reinforcement_flag: int = 0
    immediate_battle_handoff: bool = False
    launch_tail_addr: int = 0
    final_apply_addr: int = 0
    source_finalizer_addr: int = 0
    native_battle_scene_pending: bool = False
    runtime_flag_02013500_bit_00020000: bool = False


@dataclass
class GameState:
    """游戏整体状态 - Complete game state.

    Orchestrated by CE:HUCOM_MAIN (main loop) and D0:EVERYTURN (per-turn).
    """
    # -- Core data --
    officers: list = field(default_factory=list)   # List[Officer]
    cities: list = field(default_factory=list)     # List[City]
    forces: list = field(default_factory=list)     # List[Force]

    # -- Turn management (from CE:SET_TURNTBL) --
    current_turn: int = 0          # Global turn counter
    current_month: int = 1         # Month (1-12)
    current_year: int = 190        # Year (AD)
    current_phase: int = 0         # TurnPhase enum value

    # -- Active player --
    active_force_id: int = 0       # Which force is acting
    is_human: bool = True          # Human or COM player

    # -- Battle (if active) --
    battle: Optional[BattleState] = None

    # -- Scenario --
    scenario_id: int = 0           # Historical scenario (0-5)
    gba_snapshot_summary_packet_raw: bytes = b''  # snapshot +0x000000 local 16-byte summary packet
    gba_snapshot_summary_context_flags: int = 0   # decoded summary byte +0x03
    gba_snapshot_summary_battle_city_id: int = -1 # decoded summary byte +0x04, 0xFF sentinel
    gba_snapshot_summary_difficulty: int = 0      # decoded summary byte +0x06
    gba_scenario_header_raw: bytes = b''          # 0x0201345C scenario header work area, 0xA4 bytes

    # -- RNG (optional) --
    rng_seed: Optional[int] = None  # ROM-style RNG seed (for reproducibility)

    # Raw mirrored runtime flags dword for `0x02013500`.
    # Grounded bits currently modeled:
    #   0x00000040 = new-game first-month market normal-branch latch
    #   0x00020000 = immediate battle-scene handoff after GBA 戦争 launch
    runtime_flags_02013500: int = 0
    # Full raw mirror for the staged global runtime section at 0x02013500.
    # Known fields (flags, alliance matrix, force×city report table) are overlaid
    # by the snapshot codec; all remaining bytes are preserved for byte diff.
    gba_global_02013500_raw: bytes = b''
    # Full officer/profile raw mirrors used by scenario setup and byte-diff audits.
    gba_officer_runtime_a_table_raw: bytes = b''
    gba_officer_runtime_b_table_raw: bytes = b''
    gba_city_runtime_table_raw: bytes = b''
    gba_profile_table_raw: bytes = b''
    gba_custom_profile_table_raw: bytes = b''
    # GBA force/city contact matrices used by force target planning.
    gba_city_contact_matrix_080aab0c_raw: bytes = b''
    gba_force_contact_matrix_02010bd8_raw: bytes = b''
    gba_city_summary_cache_0200f72c_raw: bytes = b''
    gba_city_report_cache_0201c44c_raw: bytes = b''
    gba_city_flag_table_0201c44c_raw: bytes = b''
    # 0x0200E278: four 0x18-byte special-force records copied from ROM
    # 0x081E1B2C.  Record +0x06 is the current-year active flag.
    gba_present_shared_record_table_0200e278_raw: bytes = b''
    gba_last_force_contact_matrix_bit1_dirty_calls: list = field(default_factory=list)
    gba_last_force_contact_matrix_rebuild_08062abc: dict = field(default_factory=dict)
    gba_force_candidate_count_020106a0: int = 0
    gba_last_force_target_planner_0800ff0c: dict = field(default_factory=dict)
    gba_force_target_planner_history: list = field(default_factory=list)


    # -- Strategic D0 monthly event history (D0:50BC / D0:55CB) --
    gba_last_d0_rebellion_events: list = field(default_factory=list)
    gba_d0_rebellion_history: list = field(default_factory=list)
    gba_last_d0_desertion_events: list = field(default_factory=list)
    gba_last_d0_desertion_checks: list = field(default_factory=list)
    gba_d0_desertion_history: list = field(default_factory=list)
    gba_last_force_collapse_events: list = field(default_factory=list)
    gba_force_collapse_history: list = field(default_factory=list)
    last_strategic_rebellion: dict = field(default_factory=dict)
    strategic_rebellion_history: list = field(default_factory=list)
    strategic_rebellion_check_history: list = field(default_factory=list)
    last_strategic_desertion: dict = field(default_factory=dict)
    strategic_desertion_history: list = field(default_factory=list)
    strategic_desertion_check_history: list = field(default_factory=list)

    # -- GBA annual strategic/report processors (CE:7620 / CE:7E36 / CE:8505 / D3:8E7C) --
    gba_last_annual_ce7620_reports: list = field(default_factory=list)
    gba_annual_ce7620_report_history: list = field(default_factory=list)
    gba_last_annual_officer_processing: list = field(default_factory=list)
    gba_annual_officer_processing_history: list = field(default_factory=list)
    gba_last_annual_special_events: list = field(default_factory=list)
    gba_annual_special_event_history: list = field(default_factory=list)
    gba_last_annual_processing_summary: dict = field(default_factory=dict)
    gba_annual_processing_history: list = field(default_factory=list)


    # -- GBA monthly assignment reports (搜索 kind=7 / 密偵 kind=6) --
    gba_last_search_result_packets: list = field(default_factory=list)
    gba_search_result_history: list = field(default_factory=list)
    gba_last_secret_agent_report_packets: list = field(default_factory=list)
    gba_secret_agent_report_history: list = field(default_factory=list)

    # -- GBA manufacture completion presenter packets (0x0801C954 / 0x0BCC) --
    gba_last_manufacture_completion_packets: list = field(default_factory=list)
    gba_manufacture_completion_history: list = field(default_factory=list)

    # -- GBA ruler command / item custody mirrors (処分 / 任命 / 放浪) --
    # item_code -> owner officer id.  A confiscated item can live in this table
    # even when the ruler already has a visible one-item equipment mirror.
    gba_item_owner_table: dict = field(default_factory=dict)
    gba_last_ruler_command: dict = field(default_factory=dict)
    gba_ruler_command_history: list = field(default_factory=list)

    # -- GBA personnel / CITY editor command mirrors (登用 / CITY editor / day-budget UI) --
    gba_last_recruit_cross_owner: dict = field(default_factory=dict)
    gba_recruit_cross_owner_history: list = field(default_factory=list)
    gba_last_city_policy_editor_packet: dict = field(default_factory=dict)
    gba_city_policy_editor_history: list = field(default_factory=list)
    gba_last_day_budget_packet: dict = field(default_factory=dict)
    gba_day_budget_history: list = field(default_factory=list)

    # -- GBA information / visit command mirrors (情報 / 訪問 / 要請 shared records) --
    gba_last_info_event_overlay: dict = field(default_factory=dict)
    gba_info_event_overlay_history: list = field(default_factory=list)
    gba_last_info_report: dict = field(default_factory=dict)
    gba_info_report_history: list = field(default_factory=list)
    gba_last_advice: dict = field(default_factory=dict)
    gba_advice_history: list = field(default_factory=list)
    gba_last_visit_result: dict = field(default_factory=dict)
    gba_visit_result_history: list = field(default_factory=list)
    gba_request_shared_record_history: list = field(default_factory=list)

    # -- GBA diplomacy negotiation / force-target descriptor linkage --
    gba_last_negotiation_packet: dict = field(default_factory=dict)
    gba_negotiation_history: list = field(default_factory=list)
    gba_last_force_target_descriptor_event: dict = field(default_factory=dict)
    gba_force_target_descriptor_event_history: list = field(default_factory=list)

    # -- GBA military 戦争 prelaunch records (0x020220E8 / 0x08093388) --
    gba_war_launch_records: list = field(default_factory=list)
    gba_last_war_prebattle_packet: dict = field(default_factory=dict)
    gba_last_war_launch: dict = field(default_factory=dict)
    gba_last_war_packet_raw: bytes = b''
    gba_last_war_src_city_id: int = -1
    gba_last_war_target_city_id: int = -1
    gba_last_war_src_force_id: int = -1
    gba_last_war_target_force_id: int = -1
    gba_last_war_carried_gold: int = 0
    gba_last_war_carried_food: int = 0
    gba_last_war_remaining_catapult: int = 0
    gba_last_war_remaining_ram: int = 0
    gba_last_war_reinforcement_flag: int = 0
    gba_last_war_handoff_kind: str = ''

    # -- GBA battle init-work shell (0x020221FC / runtime-B +0x0A/+0x0B/+0x12/+0x1A) --
    gba_last_battle_init_work: dict = field(default_factory=dict)
    gba_last_battle_init_entries: list = field(default_factory=list)
    gba_last_battle_init_block_raw: bytes = b''

    # -- GBA saved/current city-work mirrors (0x0201A9A4 / 0x0200F3EC) --
    gba_last_per_city_work_table_raw: bytes = b''
    gba_last_battle_current_city_work: bytes = b''
    gba_last_battle_current_city_work_summary: dict = field(default_factory=dict)
    gba_last_battle_current_battle_work: bytes = b''
    gba_last_battle_current_battle_work_summary: dict = field(default_factory=dict)
    gba_last_battle_terrain_layers_summary: dict = field(default_factory=dict)
    gba_work_0201ba70_raw: bytes = b''
    gba_work_0201bb07_raw: bytes = b''
    gba_work_0201bb17_raw: bytes = b''
    gba_work_0200f724_raw: bytes = b''
    gba_work_0200f72b_raw: bytes = b''

    # -- GBA battle weather/wind environment shell (0x0200F3EC / 0x0200F450) --
    gba_last_battle_environment: dict = field(default_factory=dict)
    gba_battle_environment_history: list = field(default_factory=list)
    gba_last_battle_initial_environment_seed: dict = field(default_factory=dict)
    gba_battle_initial_environment_seed_history: list = field(default_factory=list)
    gba_last_battle_display_surface: dict = field(default_factory=dict)
    gba_battle_display_surface_history: list = field(default_factory=list)
    gba_last_direction_priority: dict = field(default_factory=dict)
    gba_last_battle_weather_change: dict = field(default_factory=dict)
    gba_battle_weather_change_history: list = field(default_factory=list)
    gba_last_battle_wind_change: dict = field(default_factory=dict)
    gba_battle_wind_change_history: list = field(default_factory=list)
    gba_last_battle_status_decay: dict = field(default_factory=dict)
    gba_battle_status_decay_history: list = field(default_factory=list)
    gba_last_battle_fire_clear: dict = field(default_factory=dict)
    gba_battle_fire_clear_history: list = field(default_factory=list)
    gba_last_battle_gate_repair: dict = field(default_factory=dict)
    gba_battle_gate_repair_history: list = field(default_factory=list)
    # -- GBA battle scene main loop / settlement (0x080B9EC8 handoff) --
    gba_last_battle_scene_loop: dict = field(default_factory=dict)
    gba_battle_scene_history: list = field(default_factory=list)
    gba_last_battle_force_runtime_events: list = field(default_factory=list)
    gba_battle_force_runtime_history: list = field(default_factory=list)
    gba_last_current_battle_city_tick: dict = field(default_factory=dict)
    gba_current_battle_city_tick_history: list = field(default_factory=list)

    # -- GBA battle selected-unit movement shell (0x0803090C) --
    gba_last_battle_move: dict = field(default_factory=dict)
    gba_battle_move_history: list = field(default_factory=list)

    # -- GBA battle contact / local attack shell (0x0802F754 / 0x0802F7B4) --
    gba_last_battle_contact: dict = field(default_factory=dict)
    gba_battle_contact_history: list = field(default_factory=list)
    gba_last_battle_attack: dict = field(default_factory=dict)
    gba_battle_attack_history: list = field(default_factory=list)

    # -- Monthly merchant / market seeding stamp (GBA runtime shell) --
    merchant_seed_year: int = 0
    merchant_seed_month: int = 0

    @property
    def merchant_first_month_normal_latch(self) -> bool:
        return (int(self.runtime_flags_02013500) & GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH) != 0

    @property
    def gba_battle_scene_handoff_flag(self) -> bool:
        return (int(self.runtime_flags_02013500) & GBA_RUNTIME_FLAG_BATTLE_SCENE_HANDOFF) != 0

    def clear_battle_scene_handoff_flag(self) -> None:
        self.runtime_flags_02013500 = (
            int(self.runtime_flags_02013500) & ~GBA_RUNTIME_FLAG_BATTLE_SCENE_HANDOFF
        ) & 0xFFFFFFFF
        self.sync_runtime_flags_02013500_raw()

    def sync_runtime_flags_02013500_raw(self) -> None:
        raw = self.gba_global_02013500_raw
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b''
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        elif isinstance(raw, memoryview):
            raw = raw.tobytes()
        if not isinstance(raw, bytes) or len(raw) < 4:
            return
        buf = bytearray(raw)
        flags = int(getattr(self, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
        buf[0:4] = flags.to_bytes(4, "little")
        self.gba_global_02013500_raw = bytes(buf)

    def set_merchant_first_month_normal_latch(self, enabled: bool) -> None:
        flags = int(getattr(self, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
        if enabled:
            flags |= GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH
        else:
            flags &= ~GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH
        self.runtime_flags_02013500 = flags & 0xFFFFFFFF
        self.sync_gba_runtime_work_headers()

    def sync_gba_runtime_work_headers(self, *, initialize_global: bool = False) -> None:
        """Synchronize modeled date/flags into the GBA work-area raw mirrors."""
        raw_global = getattr(self, "gba_global_02013500_raw", b"")
        if isinstance(raw_global, str):
            try:
                raw_global = bytes.fromhex(raw_global)
            except ValueError:
                raw_global = b""
        elif isinstance(raw_global, memoryview):
            raw_global = raw_global.tobytes()
        elif isinstance(raw_global, bytearray):
            raw_global = bytes(raw_global)
        if not isinstance(raw_global, bytes):
            raw_global = b""
        if not raw_global and bool(initialize_global):
            raise ValueError("0x02013500 raw mirror must be initialized from the ROM template before synchronization")
        if raw_global:
            buf = bytearray(raw_global[:GBA_GLOBAL_RUNTIME_02013500_SIZE])
            if len(buf) < GBA_GLOBAL_RUNTIME_02013500_SIZE:
                buf.extend(bytes(GBA_GLOBAL_RUNTIME_02013500_SIZE - len(buf)))
            flags = int(getattr(self, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
            buf[0] = flags & 0xFF
            buf[1] = (flags >> 8) & 0xFF
            buf[2] = (flags >> 16) & 0xFF
            buf[3] = (flags >> 24) & 0xFF
            scenario_id = int(getattr(self, "scenario_id", 0))
            if not (0 <= scenario_id < GBA_SCENARIO_COUNT):
                raise ValueError(f"scenario id out of range for 0x02013500+5 mirror: {scenario_id}")
            buf[GBA_GLOBAL_RUNTIME_SCENARIO_INDEX_OFFSET] = (scenario_id + 1) & 0xFF
            self.gba_global_02013500_raw = bytes(buf)

        raw_header = getattr(self, "gba_scenario_header_raw", b"")
        if isinstance(raw_header, str):
            try:
                raw_header = bytes.fromhex(raw_header)
            except ValueError:
                raw_header = b""
        elif isinstance(raw_header, memoryview):
            raw_header = raw_header.tobytes()
        elif isinstance(raw_header, bytearray):
            raw_header = bytes(raw_header)
        if not isinstance(raw_header, bytes):
            raw_header = b""
        if raw_header:
            header = bytearray(raw_header[:GBA_SCENARIO_HEADER_WORK_0201345C_SIZE])
            if len(header) < GBA_SCENARIO_HEADER_WORK_0201345C_SIZE:
                header.extend(bytes(GBA_SCENARIO_HEADER_WORK_0201345C_SIZE - len(header)))
            year = int(getattr(self, "current_year", 0)) & 0xFFFF
            month = int(getattr(self, "current_month", 0))
            if not (1 <= month <= 12):
                raise ValueError(f"current month out of range for 0x0201345C mirror: {month}")
            header[0] = year & 0xFF
            header[1] = (year >> 8) & 0xFF
            header[2] = month & 0xFF
            header[3] = ((month - 1) // 3) & 0xFF
            self.gba_scenario_header_raw = bytes(header)
        self.sync_runtime_flags_02013500_raw()

    def get_officer(self, officer_id: int) -> Optional[Officer]:
        """Find officer by ID."""
        for o in self.officers:
            if o.id == officer_id:
                return o
        return None

    def get_city(self, city_id: int) -> Optional[City]:
        """Find city by ID."""
        for c in self.cities:
            if c.id == city_id:
                return c
        return None

    def get_force(self, force_id: int) -> Optional[Force]:
        """Find force by ID."""
        for f in self.forces:
            if f.id == force_id:
                return f
        return None

    def get_force_officers(self, force_id: int) -> list[Officer]:
        """Get all officers serving a force."""
        return [
            o for o in self.officers
            if o.force_id == force_id and not bool(getattr(o, 'is_captured', False))
        ]

    def get_city_officers(self, city_id: int) -> list[Officer]:
        """Get active, non-captive officers in a city.

        GBA city `+0x02` resident chain and `+0x08` captive overlay are distinct.
        Playable command menus should consume only resident officers; the captive
        overlay is exposed separately through ``get_city_captives``.
        """
        return [o for o in self.officers if o.city_id == city_id and not bool(getattr(o, 'is_captured', False))]

    def get_city_captives(self, city_id: int) -> list[Officer]:
        """Get GBA city +0x08 captive-overlay officers in a city."""
        return [o for o in self.officers if o.city_id == city_id and bool(getattr(o, 'is_captured', False))]

    def advance_month(self):
        """Advance game time by one month (EVERYTURN processing)."""
        self.current_month += 1
        if self.current_month > 12:
            self.current_month = 1
            self.current_year += 1
        self.current_turn += 1
        self.sync_gba_runtime_work_headers()
