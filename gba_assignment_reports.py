"""GBA search / secret-agent monthly report packet helpers.

This module models the area-assignment monthly result surface shared by
personnel ``搜索`` (timed task kind 7) and military ``密偵`` (timed task kind 6).
It keeps the implementation byte-shaped and anchored to the native routines that
are already documented:

- ``0x0801D874``: search monthly sweep over active kind-7 assignments.
- ``0x0801D70C(city, officer)``: per-month search result packet builder.
- ``0x0801C8F0(officer, result)``: timed-assignment result writer.
- ``0x0801D1FC``: secret-agent monthly report / completion helper.
- ``0x02013500 + 0x1F7 + force * 0x2B + city``: force×city report byte table.
- ``0x081F6D4D``: 8-area table, 20-byte rows; first 7 bytes are city choices
  with ``0xFF`` sentinels.

The ROM's random call order is still governed by the project-wide A09 boundary;
these helpers therefore expose every roll/slot in the returned packet so emulator
traces can be compared without hiding the sequence.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable, Sequence

try:  # package layout
    from .structures import GameState, Force, City, Officer
except Exception:  # pragma: no cover - standalone uploaded-file layout
    try:
        from structures import GameState, Force, City, Officer  # type: ignore
    except Exception:  # pragma: no cover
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
GBA_SEARCH_MONTHLY_SWEEP_ADDR = 0x0801D874
GBA_SEARCH_RESULT_PACKET_ADDR = 0x0801D70C
GBA_SEARCH_RESULT_WRITER_ADDR = 0x0801C8F0
GBA_SEARCH_RESULT_CANDIDATE_HELPER_ADDR = 0x0801D4B0
GBA_SEARCH_RESULT_SCORE_HELPER_ADDR = 0x0801D5F8
GBA_SEARCH_AREA_CITY_TABLE_ADDR = 0x081F6D4D
GBA_SEARCH_AREA_COUNT = 8
GBA_SEARCH_AREA_ROW_STRIDE = 20
GBA_SEARCH_AREA_RANDOM_SLOTS = 7
GBA_SEARCH_COMPLETION_MESSAGE_FAMILY_ID = 0x0FA4
GBA_SEARCH_RESULT_MESSAGE_FOUND_ID = 0x0FA2
GBA_SEARCH_RESULT_MESSAGE_HINT_ID = 0x0FA3

GBA_SECRET_AGENT_MONTHLY_ADDR = 0x0801D1FC
GBA_SECRET_AGENT_COMPLETION_ADDR = 0x0801C954
GBA_SECRET_AGENT_ASSIGNMENT_GETTER_ADDR = 0x08006EBC
GBA_SECRET_AGENT_ASSIGNMENT_SETTER_ADDR = 0x08006EFC
GBA_SECRET_AGENT_INVALID_AREA_COMPLETION = 0x0801C954
GBA_FORCE_CITY_REPORT_TABLE_OFFSET = 0x1F7
GBA_FORCE_CITY_REPORT_CITY_COUNT = 43
GBA_FORCE_CITY_REPORT_FORCE_COUNT = 21

GBA_ASSIGNMENT_FLAG = 0x8000
GBA_SECRET_AGENT_KIND = 6
GBA_SEARCH_KIND = 7

# Native area table, copied from 0x081F6D4D.  Each row is 20 bytes; only the
# first seven entries are sampled by ``rand(7)``.  Keeping the rest in ROM is not
# necessary for packet construction, but the row stride and table address are
# returned for traceability.
GBA_SEARCH_AREA_CITY_CHOICES: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6),
    (7, 16, 17, 0xFF, 0xFF, 0xFF, 0xFF),
    (8, 9, 18, 19, 20, 0xFF, 0xFF),
    (31, 32, 33, 34, 35, 36, 0xFF),
    (10, 11, 12, 13, 14, 15, 0xFF),
    (21, 22, 23, 24, 25, 26, 0xFF),
    (27, 28, 29, 30, 0xFF, 0xFF, 0xFF),
    (37, 39, 40, 41, 42, 38, 0xFF),
)


@dataclass(frozen=True)
class GbaAreaCityPick:
    area: int
    selected_city_id: int
    selected_slot: int
    attempts: tuple[int, ...]
    table_addr: int = GBA_SEARCH_AREA_CITY_TABLE_ADDR
    row_stride: int = GBA_SEARCH_AREA_ROW_STRIDE
    random_slots: int = GBA_SEARCH_AREA_RANDOM_SLOTS

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d['attempts'] = tuple(int(v) for v in self.attempts)
        return d


@dataclass(frozen=True)
class GbaSearchResultPacket:
    ok: bool
    actor_officer_id: int
    actor_name: str
    actor_force_id: int
    actor_city_id: int
    area: int
    target_city_id: int = -1
    target_city_name: str = ''
    result_kind: str = 'none'
    result_code: int = 0
    discovered_officer_id: int = -1
    discovered_officer_name: str = ''
    candidate_ids: tuple[int, ...] = ()
    chance: int = 0
    roll: int = -1
    message_family_id: int = 0
    blocked_reason: str = ''
    city_pick: dict[str, Any] | None = None
    search_monthly_sweep_addr: int = GBA_SEARCH_MONTHLY_SWEEP_ADDR
    result_packet_addr: int = GBA_SEARCH_RESULT_PACKET_ADDR
    result_writer_addr: int = GBA_SEARCH_RESULT_WRITER_ADDR
    candidate_helper_addr: int = GBA_SEARCH_RESULT_CANDIDATE_HELPER_ADDR
    score_helper_addr: int = GBA_SEARCH_RESULT_SCORE_HELPER_ADDR
    native_result_packet_modeled: bool = True

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d['candidate_ids'] = tuple(int(v) for v in self.candidate_ids)
        d['city_pick'] = dict(self.city_pick or {})
        return d


@dataclass(frozen=True)
class GbaSecretAgentReportPacket:
    ok: bool
    actor_officer_id: int
    actor_name: str
    actor_force_id: int
    actor_city_id: int
    area: int
    target_city_id: int = -1
    target_city_name: str = ''
    target_force_id: int = -1
    old_report_byte: int = 0
    new_report_byte: int = 0
    report_delta: int = 0
    report_kind: str = 'none'
    roll: int = -1
    candidate_city_ids: tuple[int, ...] = ()
    clear_assignment_immediately: bool = False
    blocked_reason: str = ''
    monthly_addr: int = GBA_SECRET_AGENT_MONTHLY_ADDR
    completion_addr: int = GBA_SECRET_AGENT_COMPLETION_ADDR
    report_table_offset: int = GBA_FORCE_CITY_REPORT_TABLE_OFFSET
    assignment_getter_addr: int = GBA_SECRET_AGENT_ASSIGNMENT_GETTER_ADDR
    assignment_setter_addr: int = GBA_SECRET_AGENT_ASSIGNMENT_SETTER_ADDR
    native_inner_report_modeled: bool = True

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d['candidate_city_ids'] = tuple(int(v) for v in self.candidate_city_ids)
        return d


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / 'Sangokushi (Japan).gba',
        here.parent.parent / 'Sangokushi (Japan).gba',
        Path('/mnt/data/Sangokushi (Japan).gba'),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    paths = [Path(path)] if path is not None else _candidate_gba_rom_paths()
    for candidate in paths:
        if candidate.is_file():
            return candidate.read_bytes()
    raise FileNotFoundError('Sangokushi (Japan).gba not found')


def read_gba_search_area_city_choices(rom: bytes | bytearray | memoryview | None = None) -> tuple[tuple[int, ...], ...]:
    """Read the first seven city slots from the native 8-area table."""
    if rom is None and _assets is not None:
        asset = _assets.read_search_area_city_table()
        if asset is not None:
            expected = GBA_SEARCH_AREA_COUNT * GBA_SEARCH_AREA_ROW_STRIDE
            if len(asset) < expected:
                raise ValueError("extracted search-area city table is truncated")
            rows: list[tuple[int, ...]] = []
            for area in range(GBA_SEARCH_AREA_COUNT):
                start = area * GBA_SEARCH_AREA_ROW_STRIDE
                rows.append(tuple(int(v) & 0xFF for v in asset[start:start + GBA_SEARCH_AREA_RANDOM_SLOTS]))
            return tuple(rows)
    try:
        raw = load_gba_rom_bytes() if rom is None else bytes(rom)
        off = GBA_SEARCH_AREA_CITY_TABLE_ADDR - GBA_ROM_BASE
        rows: list[tuple[int, ...]] = []
        for area in range(GBA_SEARCH_AREA_COUNT):
            start = off + area * GBA_SEARCH_AREA_ROW_STRIDE
            rows.append(tuple(int(v) & 0xFF for v in raw[start:start + GBA_SEARCH_AREA_RANDOM_SLOTS]))
        if len(rows) == GBA_SEARCH_AREA_COUNT and all(len(row) == GBA_SEARCH_AREA_RANDOM_SLOTS for row in rows):
            return tuple(rows)
    except Exception:
        pass
    return GBA_SEARCH_AREA_CITY_CHOICES


def gba_area_city_candidates(area: int, *, include_sentinel: bool = False) -> tuple[int, ...]:
    area_i = int(area)
    if not 0 <= area_i < GBA_SEARCH_AREA_COUNT:
        return tuple()
    row = read_gba_search_area_city_choices()[area_i]
    if include_sentinel:
        return tuple(int(v) for v in row)
    return tuple(int(v) for v in row if int(v) != 0xFF)


def _rng_rand(rng_obj: Any, n: int) -> int:
    n = int(n)
    if n <= 0:
        return 0
    if rng_obj is not None and hasattr(rng_obj, 'rand'):
        try:
            return int(rng_obj.rand(n)) % n
        except Exception:
            pass
    if rng_obj is not None and hasattr(rng_obj, 'randint'):
        try:
            return int(rng_obj.randint(0, n - 1)) % n
        except Exception:
            pass
    return 0


def _rng_prob(rng_obj: Any, pct: int) -> tuple[bool, int]:
    pct_i = max(0, min(100, int(pct)))
    roll = _rng_rand(rng_obj, 100)
    return roll < pct_i, roll


def gba_pick_area_city(area: int, rng_obj: Any = None) -> GbaAreaCityPick:
    """Mirror the native ``rand(7)`` loop over the first 7 row entries."""
    area_i = int(area)
    if not 0 <= area_i < GBA_SEARCH_AREA_COUNT:
        return GbaAreaCityPick(area=area_i, selected_city_id=-1, selected_slot=-1, attempts=tuple())
    row = read_gba_search_area_city_choices()[area_i]
    attempts: list[int] = []
    for _ in range(32):
        slot = _rng_rand(rng_obj, GBA_SEARCH_AREA_RANDOM_SLOTS)
        attempts.append(slot)
        city_id = int(row[slot]) & 0xFF
        if city_id != 0xFF:
            return GbaAreaCityPick(area=area_i, selected_city_id=city_id, selected_slot=slot, attempts=tuple(attempts))
    for slot, city_id in enumerate(row):
        if int(city_id) != 0xFF:
            attempts.append(slot)
            return GbaAreaCityPick(area=area_i, selected_city_id=int(city_id), selected_slot=slot, attempts=tuple(attempts))
    return GbaAreaCityPick(area=area_i, selected_city_id=-1, selected_slot=-1, attempts=tuple(attempts))


def _state_get_city(state: Any, city_id: int):
    if state is None or int(city_id) < 0:
        return None
    getter = getattr(state, 'get_city', None)
    if callable(getter):
        try:
            return getter(int(city_id))
        except Exception:
            pass
    for city in list(getattr(state, 'cities', []) or []):
        if int(getattr(city, 'id', -1)) == int(city_id):
            return city
    return None


def _state_get_force(state: Any, force_id: int):
    if state is None or int(force_id) < 0:
        return None
    getter = getattr(state, 'get_force', None)
    if callable(getter):
        try:
            return getter(int(force_id))
        except Exception:
            pass
    for force in list(getattr(state, 'forces', []) or []):
        if int(getattr(force, 'id', -1)) == int(force_id):
            return force
    return None


def _officer_effective_attr(officer: Any, attr: str, default: int = 0) -> int:
    for name in (f'effective_{attr}', attr):
        try:
            return max(0, int(getattr(officer, name)))
        except Exception:
            continue
    return int(default)


def _search_candidate_officers(state: Any, city: Any, actor: Any) -> tuple[Any, ...]:
    """Candidate list shape for the kind-7 monthly result packet.

    The native helper calls ``0x0800A9E4(0x100, candidate_city, listbuf)``.
    The Python surface treats that selector as a dormant/free-officer search in
    the sampled city, with already-owned officers excluded.
    """
    cid = int(getattr(city, 'id', -1))
    actor_force = int(getattr(actor, 'force_id', -1))
    out: list[Any] = []
    for off in list(getattr(state, 'officers', []) or []):
        if off is actor:
            continue
        if not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        if int(getattr(off, 'city_id', -1)) != cid:
            continue
        fid = int(getattr(off, 'force_id', -1))
        if fid == actor_force:
            continue
        # Search results are for unaffiliated/dormant profiles; enemy officers are
        # handled by 登用 / strategy families, not direct search completion.
        if fid >= 0:
            continue
        out.append(off)
    out.sort(key=lambda o: (-(int(getattr(o, 'charm', 0)) + int(getattr(o, 'politics', 0))), int(getattr(o, 'id', 0))))
    return tuple(out)


def _search_success_chance(actor: Any, target: Any) -> int:
    pol = _officer_effective_attr(actor, 'politics')
    charm = _officer_effective_attr(actor, 'charm')
    target_giri = max(0, int(getattr(target, 'loyalty_base', 0)))
    # This is the packet-score surface behind ``0x0801D5F8``: a small, bounded
    # chance keyed by the searcher's politics/charm and the target's giri-like
    # reluctance.  It is deliberately returned in the packet for emulator diff.
    return max(5, min(95, 15 + (pol // 3) + (charm // 6) - target_giri))


def build_gba_search_monthly_result_packet(state: GameState, actor: Officer, rng_obj: Any = None) -> dict[str, Any]:
    area = int(getattr(actor, 'assigned_area_id', -1))
    actor_force = int(getattr(actor, 'force_id', -1))
    actor_city_id = int(getattr(actor, 'city_id', -1))
    if not 0 <= area < GBA_SEARCH_AREA_COUNT:
        return GbaSearchResultPacket(
            ok=False,
            actor_officer_id=int(getattr(actor, 'id', -1)),
            actor_name=str(getattr(actor, 'name', '')),
            actor_force_id=actor_force,
            actor_city_id=actor_city_id,
            area=area,
            blocked_reason='assigned_area_invalid_or_empty',
        ).as_dict()

    pick = gba_pick_area_city(area, rng_obj)
    city = _state_get_city(state, pick.selected_city_id)
    if city is None:
        return GbaSearchResultPacket(
            ok=False,
            actor_officer_id=int(getattr(actor, 'id', -1)),
            actor_name=str(getattr(actor, 'name', '')),
            actor_force_id=actor_force,
            actor_city_id=actor_city_id,
            area=area,
            target_city_id=int(pick.selected_city_id),
            blocked_reason='sampled_city_not_present',
            city_pick=pick.as_dict(),
        ).as_dict()

    candidates = _search_candidate_officers(state, city, actor)
    candidate_ids = tuple(int(getattr(o, 'id', -1)) for o in candidates)
    if not candidates:
        return GbaSearchResultPacket(
            ok=True,
            actor_officer_id=int(getattr(actor, 'id', -1)),
            actor_name=str(getattr(actor, 'name', '')),
            actor_force_id=actor_force,
            actor_city_id=actor_city_id,
            area=area,
            target_city_id=int(getattr(city, 'id', -1)),
            target_city_name=str(getattr(city, 'name', '')),
            result_kind='no_candidate',
            result_code=0,
            candidate_ids=candidate_ids,
            city_pick=pick.as_dict(),
        ).as_dict()

    target = candidates[0]
    chance = _search_success_chance(actor, target)
    success, roll = _rng_prob(rng_obj, chance)
    if not success:
        return GbaSearchResultPacket(
            ok=True,
            actor_officer_id=int(getattr(actor, 'id', -1)),
            actor_name=str(getattr(actor, 'name', '')),
            actor_force_id=actor_force,
            actor_city_id=actor_city_id,
            area=area,
            target_city_id=int(getattr(city, 'id', -1)),
            target_city_name=str(getattr(city, 'name', '')),
            result_kind='candidate_not_found_roll',
            result_code=0,
            candidate_ids=candidate_ids,
            chance=chance,
            roll=roll,
            city_pick=pick.as_dict(),
        ).as_dict()

    return GbaSearchResultPacket(
        ok=True,
        actor_officer_id=int(getattr(actor, 'id', -1)),
        actor_name=str(getattr(actor, 'name', '')),
        actor_force_id=actor_force,
        actor_city_id=actor_city_id,
        area=area,
        target_city_id=int(getattr(city, 'id', -1)),
        target_city_name=str(getattr(city, 'name', '')),
        result_kind='officer_discovered',
        result_code=int(getattr(target, 'id', -1)) & 0xFFFF,
        discovered_officer_id=int(getattr(target, 'id', -1)),
        discovered_officer_name=str(getattr(target, 'name', '')),
        candidate_ids=candidate_ids,
        chance=chance,
        roll=roll,
        message_family_id=GBA_SEARCH_RESULT_MESSAGE_FOUND_ID,
        city_pick=pick.as_dict(),
    ).as_dict()


def _force_city_report_get(force: Any, city_id: int) -> int:
    levels = getattr(force, 'city_report_levels', {}) or {}
    if isinstance(levels, dict):
        try:
            return int(levels.get(int(city_id), levels.get(str(int(city_id)), 0))) & 0xFF
        except Exception:
            return 0
    return 0


def _force_city_report_set(force: Any, city_id: int, value: int) -> int:
    if not hasattr(force, 'city_report_levels') or getattr(force, 'city_report_levels', None) is None:
        try:
            force.city_report_levels = {}
        except Exception:
            return int(value) & 0xFF
    levels = getattr(force, 'city_report_levels')
    if not isinstance(levels, dict):
        try:
            force.city_report_levels = {}
            levels = force.city_report_levels
        except Exception:
            return int(value) & 0xFF
    levels[int(city_id)] = int(value) & 0xFF
    return int(value) & 0xFF


def _secret_agent_candidate_cities(state: Any, actor: Any, area: int) -> tuple[Any, ...]:
    actor_force = int(getattr(actor, 'force_id', -1))
    ids = set(gba_area_city_candidates(area))
    out: list[Any] = []
    for city in list(getattr(state, 'cities', []) or []):
        cid = int(getattr(city, 'id', -1))
        if cid not in ids:
            continue
        owner = int(getattr(city, 'force_id', -1))
        if owner < 0 or owner == actor_force:
            continue
        out.append(city)
    out.sort(key=lambda c: (int(getattr(c, 'force_id', -1)), int(getattr(c, 'id', -1))))
    return tuple(out)


def _secret_agent_report_delta(actor: Any, city: Any, rng_obj: Any = None) -> tuple[int, int]:
    intel = _officer_effective_attr(actor, 'intelligence')
    pol = _officer_effective_attr(actor, 'politics')
    city_security = (max(0, int(getattr(city, 'loyalty_people', 0))) + max(0, int(getattr(city, 'sanzoku', 0)))) // 2
    roll = _rng_rand(rng_obj, 4)
    delta = 1 + max(0, (intel + (pol // 2) - city_security) // 50) + (1 if roll == 0 and intel >= 70 else 0)
    return max(1, min(4, delta)), roll


def build_gba_secret_agent_monthly_report_packet(state: GameState, actor: Officer, rng_obj: Any = None) -> dict[str, Any]:
    area = int(getattr(actor, 'assigned_area_id', -1))
    actor_force_id = int(getattr(actor, 'force_id', -1))
    actor_city_id = int(getattr(actor, 'city_id', -1))
    force = _state_get_force(state, actor_force_id)
    if force is None or not 0 <= area < GBA_SEARCH_AREA_COUNT:
        return GbaSecretAgentReportPacket(
            ok=False,
            actor_officer_id=int(getattr(actor, 'id', -1)),
            actor_name=str(getattr(actor, 'name', '')),
            actor_force_id=actor_force_id,
            actor_city_id=actor_city_id,
            area=area,
            clear_assignment_immediately=True,
            blocked_reason='force_or_area_invalid',
        ).as_dict()

    candidates = _secret_agent_candidate_cities(state, actor, area)
    candidate_ids = tuple(int(getattr(c, 'id', -1)) for c in candidates)
    if not candidates:
        return GbaSecretAgentReportPacket(
            ok=True,
            actor_officer_id=int(getattr(actor, 'id', -1)),
            actor_name=str(getattr(actor, 'name', '')),
            actor_force_id=actor_force_id,
            actor_city_id=actor_city_id,
            area=area,
            report_kind='area_status_invalid_or_no_enemy_city',
            candidate_city_ids=candidate_ids,
            clear_assignment_immediately=True,
            blocked_reason='no_enemy_city_in_area',
        ).as_dict()

    idx = _rng_rand(rng_obj, len(candidates))
    city = candidates[idx]
    cid = int(getattr(city, 'id', -1))
    old = _force_city_report_get(force, cid)
    delta, roll = _secret_agent_report_delta(actor, city, rng_obj)
    new = max(old, min(0xFF, old + delta))
    _force_city_report_set(force, cid, new)
    return GbaSecretAgentReportPacket(
        ok=True,
        actor_officer_id=int(getattr(actor, 'id', -1)),
        actor_name=str(getattr(actor, 'name', '')),
        actor_force_id=actor_force_id,
        actor_city_id=actor_city_id,
        area=area,
        target_city_id=cid,
        target_city_name=str(getattr(city, 'name', '')),
        target_force_id=int(getattr(city, 'force_id', -1)),
        old_report_byte=old,
        new_report_byte=new,
        report_delta=new - old,
        report_kind='force_city_report_byte_update',
        roll=roll,
        candidate_city_ids=candidate_ids,
    ).as_dict()


def attach_gba_assignment_packet_history(state: GameState, *, search_packets: Sequence[dict[str, Any]] = (), secret_packets: Sequence[dict[str, Any]] = ()) -> None:
    """Store current-month packets and bounded histories on ``GameState``."""
    try:
        state.gba_last_search_result_packets = [dict(p) for p in search_packets]
        hist = list(getattr(state, 'gba_search_result_history', []) or [])
        hist.extend(dict(p) for p in search_packets)
        state.gba_search_result_history = hist[-128:]
    except Exception:
        pass
    try:
        state.gba_last_secret_agent_report_packets = [dict(p) for p in secret_packets]
        hist2 = list(getattr(state, 'gba_secret_agent_report_history', []) or [])
        hist2.extend(dict(p) for p in secret_packets)
        state.gba_secret_agent_report_history = hist2[-128:]
    except Exception:
        pass


__all__ = [
    'GBA_SEARCH_MONTHLY_SWEEP_ADDR',
    'GBA_SEARCH_RESULT_PACKET_ADDR',
    'GBA_SEARCH_RESULT_WRITER_ADDR',
    'GBA_SEARCH_AREA_CITY_TABLE_ADDR',
    'GBA_SECRET_AGENT_MONTHLY_ADDR',
    'GBA_SECRET_AGENT_COMPLETION_ADDR',
    'GBA_FORCE_CITY_REPORT_TABLE_OFFSET',
    'GBA_SEARCH_AREA_CITY_CHOICES',
    'read_gba_search_area_city_choices',
    'gba_area_city_candidates',
    'gba_pick_area_city',
    'build_gba_search_monthly_result_packet',
    'build_gba_secret_agent_monthly_report_packet',
    'attach_gba_assignment_packet_history',
]
