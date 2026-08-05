"""Annual strategic/report processors for the GBA/SFC Sangokushi IV rebuild.

This module models the annual processing surface inside the traced
``CE:853E`` chain:

- ``CE:7620 -> CE:73A4`` recruit / ambush report flow with the 4000-gold input
  path represented as an explicit annual offer packet.
- ``CE:7E36`` officer annual status processing: age/death, sickness/status
  cleanup and force/city link repair for deaths.
- ``CE:8505`` and ``D3:8E7C`` special annual events: deterministic write-back
  packets for the six public event families already exposed in the information
  overlay (いなご / 疫病 / 洪水 / 台風 / 豊作 / 凶作).

The records expose RNG rolls, state mutations, and native address anchors so
emulator-diff fixtures can refine per-branch cadence without changing the
playable state model.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
import math
from typing import Any, Iterable, Sequence


# ---------------------------------------------------------------------------
# Native anchors / constants
# ---------------------------------------------------------------------------

CE_ANNUAL_ROOT_ADDR = 0xCE853E
CE_ANNUAL_CITY_LOOP_ADDR = 0xCE732F
CE_ANNUAL_REPORT_CHAIN_ADDR = 0xCE7620
CE_ANNUAL_REPORT_DIALOG_ADDR = 0xCE73A4
C8_ANNUAL_GOLD_INPUT_ADDR = 0xC87F60
CE_OFFICER_ANNUAL_PROCESS_ADDR = 0xCE7E36
CE_SPECIAL_EVENT_PROCESS_ADDR = 0xCE8505
D3_RANDOM_EVENT_PROCESS_ADDR = 0xD38E7C
C5_ANNUAL_LOYALTY_PROCESS_ADDR = 0xC5B913
CE_ANNUAL_TRAINING_PROCESS_ADDR = 0xCE8160
CE_STATUS_DEGRADATION_ADDR = 0xCE8387
CE_TALENT_POTENTIAL_ADDR = 0xCE83DC

GBA_AMBUSH_MOLE_FLAG = 0x0008
GBA_ASSIGNMENT_FLAG = 0x8000
GBA_REWARD_TARGET_FLAG = 0x2000
GBA_ANNUAL_REPORT_GOLD_INPUT_MAX = 4000
GBA_ANNUAL_REPORT_HISTORY_LIMIT = 64
GBA_ANNUAL_EVENT_HISTORY_LIMIT = 96

EVENT_LOCUST = 0
EVENT_PLAGUE = 1
EVENT_FLOOD = 2
EVENT_TYPHOON = 3
EVENT_GOOD_HARVEST = 4
EVENT_BAD_HARVEST = 5
EVENT_NAMES: dict[int, str] = {
    EVENT_LOCUST: "いなご",
    EVENT_PLAGUE: "疫病",
    EVENT_FLOOD: "洪水",
    EVENT_TYPHOON: "台風",
    EVENT_GOOD_HARVEST: "豊作",
    EVENT_BAD_HARVEST: "凶作",
}


@dataclass(frozen=True)
class GbaAnnualReportRecord:
    kind: str
    city_id: int
    city_name: str = ""
    officer_id: int = -1
    officer_name: str = ""
    target_officer_id: int = -1
    target_officer_name: str = ""
    acting_force_id: int = -1
    target_force_id: int = -1
    home_city_id: int = -1
    report_byte: int = 0
    support_score: int = 0
    offer_amount: int = 0
    score: int = 0
    roll: int = -1
    success: bool = False
    outcome: str = "report_only"
    message: str = ""
    annual_root_addr: int = CE_ANNUAL_ROOT_ADDR
    report_chain_addr: int = CE_ANNUAL_REPORT_CHAIN_ADDR
    dialog_addr: int = CE_ANNUAL_REPORT_DIALOG_ADDR
    gold_input_addr: int = C8_ANNUAL_GOLD_INPUT_ADDR
    gold_input_max: int = GBA_ANNUAL_REPORT_GOLD_INPUT_MAX

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaAnnualOfficerRecord:
    officer_id: int
    officer_name: str = ""
    old_age: int = 0
    new_age: int = 0
    birth_year: int = 0
    death_year: int = 0
    old_force_id: int = -1
    old_city_id: int = -1
    new_force_id: int = -1
    new_city_id: int = -1
    was_alive: bool = True
    is_alive: bool = True
    old_sick: bool = False
    new_sick: bool = False
    old_hp: int = 100
    new_hp: int = 100
    old_status_b03: int = 0xFF
    new_status_b03: int = 0xFF
    old_item_flags: int = 0
    new_item_flags: int = 0
    outcome: str = "unchanged"
    successor_id: int = -1
    annual_root_addr: int = CE_ANNUAL_ROOT_ADDR
    annual_officer_addr: int = CE_OFFICER_ANNUAL_PROCESS_ADDR
    status_degradation_addr: int = CE_STATUS_DEGRADATION_ADDR
    talent_potential_addr: int = CE_TALENT_POTENTIAL_ADDR

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaAnnualSpecialEventRecord:
    event_id: int
    event_name: str
    city_id: int
    city_name: str = ""
    force_id: int = -1
    probability: int = 0
    roll: int = -1
    triggered: bool = False
    deltas: dict[str, int] = field(default_factory=dict)
    affected_officer_ids: tuple[int, ...] = field(default_factory=tuple)
    message: str = ""
    annual_root_addr: int = CE_ANNUAL_ROOT_ADDR
    special_event_addr: int = CE_SPECIAL_EVENT_PROCESS_ADDR
    random_event_addr: int = D3_RANDOM_EVENT_PROCESS_ADDR

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["deltas"] = dict(self.deltas)
        data["affected_officer_ids"] = tuple(int(v) for v in self.affected_officer_ids)
        return data


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _int_attr(obj: Any, name: str, default: int = 0) -> int:
    try:
        return int(getattr(obj, name, default))
    except Exception:
        return int(default)


def _bool_attr(obj: Any, name: str, default: bool = False) -> bool:
    try:
        return bool(getattr(obj, name, default))
    except Exception:
        return bool(default)


def _display_name(obj: Any) -> str:
    return str(getattr(obj, "name_ch", "") or getattr(obj, "name", "") or getattr(obj, "id", ""))


def _rng_rand(rng_obj: Any, n: int) -> int:
    n_i = max(1, int(n))
    if rng_obj is None:
        return 0
    fn = getattr(rng_obj, "rand", None)
    if callable(fn):
        return int(fn(n_i)) % n_i
    fn = getattr(rng_obj, "randint", None)
    if callable(fn):
        try:
            return int(fn(0, n_i - 1)) % n_i
        except TypeError:
            return int(fn(n_i)) % n_i
    return 0


def _rng_prob_roll(rng_obj: Any, percent: int) -> tuple[bool, int]:
    pct = max(0, min(100, int(percent)))
    if pct <= 0:
        return False, 99
    if pct >= 100:
        return True, 0
    roll = _rng_rand(rng_obj, 100)
    return roll < pct, roll


def _state_get_city(state: Any, city_id: int) -> Any | None:
    getter = getattr(state, "get_city", None)
    if callable(getter):
        found = getter(int(city_id))
        if found is not None:
            return found
    for city in list(getattr(state, "cities", []) or []):
        if _int_attr(city, "id", -1) == int(city_id):
            return city
    return None


def _state_get_force(state: Any, force_id: int) -> Any | None:
    getter = getattr(state, "get_force", None)
    if callable(getter):
        found = getter(int(force_id))
        if found is not None:
            return found
    for force in list(getattr(state, "forces", []) or []):
        if _int_attr(force, "id", -1) == int(force_id):
            return force
    return None


def _state_get_officer(state: Any, officer_id: int) -> Any | None:
    getter = getattr(state, "get_officer", None)
    if callable(getter):
        found = getter(int(officer_id))
        if found is not None:
            return found
    for officer in list(getattr(state, "officers", []) or []):
        if _int_attr(officer, "id", -1) == int(officer_id):
            return officer
    return None


def _state_city_officers(state: Any, city_id: int) -> list[Any]:
    getter = getattr(state, "get_city_officers", None)
    if callable(getter):
        try:
            return list(getter(int(city_id)) or [])
        except Exception:
            pass
    city = _state_get_city(state, city_id)
    ids = list(getattr(city, "stationed_officers", []) or []) if city is not None else []
    out: list[Any] = []
    for oid in ids:
        off = _state_get_officer(state, int(oid))
        if off is not None:
            out.append(off)
    return out


def _append_limited(obj: Any, attr: str, row: dict[str, Any], limit: int = 64) -> None:
    try:
        current = list(getattr(obj, attr, []) or [])
        current.append(dict(row))
        setattr(obj, attr, current[-int(limit):])
    except Exception:
        pass


def _remove_id(seq: Any, value: int) -> None:
    if not isinstance(seq, list):
        return
    v = int(value)
    seq[:] = [int(x) for x in seq if int(x) != v]


def _add_unique_id(seq: Any, value: int) -> None:
    if not isinstance(seq, list):
        return
    v = int(value)
    if v >= 0 and v not in [int(x) for x in seq]:
        seq.append(v)


def _move_officer(state: Any, officer: Any, new_city: Any | None, new_force: Any | None) -> dict[str, int]:
    oid = _int_attr(officer, "id", -1)
    old_city_id = _int_attr(officer, "city_id", -1)
    old_force_id = _int_attr(officer, "force_id", -1)
    old_city = _state_get_city(state, old_city_id)
    old_force = _state_get_force(state, old_force_id)
    if old_city is not None:
        _remove_id(getattr(old_city, "stationed_officers", []), oid)
    if old_force is not None:
        _remove_id(getattr(old_force, "officers", []), oid)
    if new_city is not None:
        _add_unique_id(getattr(new_city, "stationed_officers", []), oid)
        officer.city_id = _int_attr(new_city, "id", -1)
    else:
        officer.city_id = -1
    if new_force is not None:
        _add_unique_id(getattr(new_force, "officers", []), oid)
        officer.force_id = _int_attr(new_force, "id", -1)
    else:
        officer.force_id = -1
    return {
        "old_city_id": old_city_id,
        "old_force_id": old_force_id,
        "new_city_id": _int_attr(officer, "city_id", -1),
        "new_force_id": _int_attr(officer, "force_id", -1),
    }


def _force_home_city(state: Any, force: Any | None) -> Any | None:
    if force is None:
        return None
    for cid in (
        _int_attr(force, "head_city_id", -1),
        _int_attr(force, "capital_city_id", -1),
    ):
        city = _state_get_city(state, cid)
        if city is not None and _int_attr(city, "force_id", -1) == _int_attr(force, "id", -2):
            return city
    for cid in list(getattr(force, "cities", []) or []):
        city = _state_get_city(state, int(cid))
        if city is not None and _int_attr(city, "force_id", -1) == _int_attr(force, "id", -2):
            return city
    return None


def _force_city_report_byte(force: Any | None, city_id: int) -> int:
    if force is None:
        return 0
    levels = getattr(force, "city_report_levels", {}) or {}
    if not isinstance(levels, dict):
        return 0
    try:
        return int(levels.get(int(city_id), 0)) & 0xFF
    except Exception:
        return 0


def _set_force_city_report_byte(force: Any | None, city_id: int, value: int) -> None:
    if force is None:
        return
    if not hasattr(force, "city_report_levels") or not isinstance(getattr(force, "city_report_levels", None), dict):
        force.city_report_levels = {}
    if int(value) <= 0:
        force.city_report_levels.pop(int(city_id), None)
    else:
        force.city_report_levels[int(city_id)] = max(0, min(255, int(value)))


def _is_ruler(state: Any, officer: Any) -> bool:
    fid = _int_attr(officer, "force_id", -1)
    force = _state_get_force(state, fid)
    return force is not None and _int_attr(force, "ruler_id", -1) == _int_attr(officer, "id", -2)


def _living_force_officers(state: Any, force: Any | None, *, exclude_id: int = -1) -> list[Any]:
    if force is None:
        return []
    out: list[Any] = []
    for oid in list(getattr(force, "officers", []) or []):
        oid_i = int(oid)
        if oid_i == int(exclude_id):
            continue
        off = _state_get_officer(state, oid_i)
        if off is not None and _bool_attr(off, "is_alive", True) and _int_attr(off, "force_id", -1) == _int_attr(force, "id", -2):
            out.append(off)
    return out


def _kill_officer_for_annual(state: Any, officer: Any) -> int:
    """Mark an officer dead and repair force/city lists; return successor id."""
    oid = _int_attr(officer, "id", -1)
    old_force_id = _int_attr(officer, "force_id", -1)
    old_city_id = _int_attr(officer, "city_id", -1)
    force = _state_get_force(state, old_force_id)
    city = _state_get_city(state, old_city_id)
    successor_id = -1
    if force is not None and _int_attr(force, "ruler_id", -1) == oid:
        candidates = _living_force_officers(state, force, exclude_id=oid)
        if candidates:
            candidates.sort(key=lambda o: (-(max(_int_attr(o, "leadership", 0), _int_attr(o, "charm", 0))), _int_attr(o, "id", 0)))
            successor_id = _int_attr(candidates[0], "id", -1)
            force.ruler_id = successor_id
        else:
            # No successor: dissolve ownership conservatively while preserving raw records.
            for cid in list(getattr(force, "cities", []) or []):
                c = _state_get_city(state, int(cid))
                if c is not None:
                    c.force_id = -1
            force.cities = []
    if city is not None:
        _remove_id(getattr(city, "stationed_officers", []), oid)
    if force is not None:
        _remove_id(getattr(force, "officers", []), oid)
    officer.is_alive = False
    officer.is_captured = False
    officer.is_sick = False
    officer.force_id = -1
    officer.city_id = -1
    officer.unit_soldiers = 0
    officer.has_acted = False
    return successor_id


# ---------------------------------------------------------------------------
# CE:7620 / CE:73A4 annual reports
# ---------------------------------------------------------------------------


def _low_loyalty_targets(state: Any, city: Any, acting_force_id: int) -> list[Any]:
    out: list[Any] = []
    target_force = _int_attr(city, "force_id", -1)
    for off in _state_city_officers(state, _int_attr(city, "id", -1)):
        if not _bool_attr(off, "is_alive", True) or _bool_attr(off, "is_captured", False):
            continue
        if _int_attr(off, "force_id", -1) == acting_force_id:
            continue
        if _int_attr(off, "force_id", -1) != target_force:
            continue
        if _is_ruler(state, off):
            continue
        out.append(off)
    out.sort(key=lambda o: (_int_attr(o, "loyalty", 100), -_int_attr(o, "politics", 0), _int_attr(o, "id", 0)))
    return out


def _annual_recruit_offer_amount(home_city: Any | None, target: Any | None, *, max_gold: int = GBA_ANNUAL_REPORT_GOLD_INPUT_MAX) -> int:
    if home_city is None or target is None:
        return 0
    city_gold = max(0, _int_attr(home_city, "gold", 0))
    if city_gold <= 0:
        return 0
    loyalty = max(0, min(100, _int_attr(target, "loyalty", 100)))
    # Explicitly mirrors the CE:73A4 -> C8:7F60 input cap: never exceed 4000.
    suggested = 200 + (100 - loyalty) * 25
    return max(0, min(int(max_gold), city_gold, suggested))


def process_ce7620_annual_reports(
    state: Any,
    rng_obj: Any,
    *,
    player_force_ids: Iterable[int] = (),
    notify_fn: Any | None = None,
    force_success: bool = False,
) -> list[dict[str, Any]]:
    """Run the annual recruit / ambush report surface.

    The report path is intentionally packet-oriented.  It always records reports
    for active ambush moles, and it uses the native 4000-gold input cap when an
    automatic recruit offer is attempted.
    """
    records: list[dict[str, Any]] = []
    player_ids = {int(v) for v in player_force_ids or ()}
    for city in list(getattr(state, "cities", []) or []):
        city_id = _int_attr(city, "id", -1)
        target_force_id = _int_attr(city, "force_id", -1)
        if city_id < 0 or target_force_id < 0:
            continue
        for mole in list(_state_city_officers(state, city_id)):
            mole_force_id = _int_attr(mole, "force_id", -1)
            if mole_force_id < 0 or mole_force_id == target_force_id:
                continue
            if not (_int_attr(mole, "item_flags", 0) & GBA_AMBUSH_MOLE_FLAG):
                continue
            acting_force = _state_get_force(state, mole_force_id)
            home_city = _force_home_city(state, acting_force)
            report_byte = _force_city_report_byte(acting_force, city_id)
            support_score = 10 if report_byte == 0 else report_byte * 4
            target = _low_loyalty_targets(state, city, mole_force_id)
            target_officer = target[0] if target else None
            offer = _annual_recruit_offer_amount(home_city, target_officer)
            score = 0
            roll = -1
            success = False
            outcome = "ambush_report"
            message = f"{_display_name(city)}で埋伏中の{_display_name(mole)}からの報告です。"

            if target_officer is not None and offer > 0:
                loyalty = max(0, min(100, _int_attr(target_officer, "loyalty", 100)))
                score = max(5, min(95, 15 + ((100 - loyalty) // 2) + (offer // 160) + (_int_attr(mole, "charm", 0) // 5) + min(20, support_score)))
                success, roll = (True, 0) if force_success else _rng_prob_roll(rng_obj, score)
                outcome = "recruit_offer_success" if success else "recruit_offer_failed"
                if home_city is not None:
                    home_city.gold = max(0, _int_attr(home_city, "gold", 0) - offer)
                if success and acting_force is not None and home_city is not None:
                    _move_officer(state, target_officer, home_city, acting_force)
                    target_officer.loyalty = max(0, min(100, min(_int_attr(target_officer, "loyalty", 0), 50)))
                    target_officer.item_flags = _int_attr(target_officer, "item_flags", 0) & ~(0x0100 | 0x4000)
                    message = f"{_display_name(mole)}の報告により{_display_name(target_officer)}を登用しました。"
                else:
                    message = f"{_display_name(mole)}の報告を受けましたが、登用は成立しませんでした。"
            else:
                # Report-only path still improves the force×city report byte.
                if acting_force is not None:
                    _set_force_city_report_byte(acting_force, city_id, min(255, max(1, report_byte + 1)))

            rec = GbaAnnualReportRecord(
                kind="ce7620_ambush_recruit_report",
                city_id=city_id,
                city_name=_display_name(city),
                officer_id=_int_attr(mole, "id", -1),
                officer_name=_display_name(mole),
                target_officer_id=_int_attr(target_officer, "id", -1) if target_officer is not None else -1,
                target_officer_name=_display_name(target_officer) if target_officer is not None else "",
                acting_force_id=mole_force_id,
                target_force_id=target_force_id,
                home_city_id=_int_attr(home_city, "id", -1) if home_city is not None else -1,
                report_byte=report_byte,
                support_score=support_score,
                offer_amount=offer,
                score=score,
                roll=roll,
                success=success,
                outcome=outcome,
                message=message,
            ).as_dict()
            records.append(rec)
            if mole_force_id in player_ids and callable(notify_fn):
                try:
                    notify_fn(message)
                except Exception:
                    pass

    try:
        state.gba_last_annual_ce7620_reports = list(records)
        state.gba_annual_ce7620_report_history = (list(getattr(state, "gba_annual_ce7620_report_history", []) or []) + list(records))[-GBA_ANNUAL_REPORT_HISTORY_LIMIT:]
    except Exception:
        pass
    return records


# ---------------------------------------------------------------------------
# CE:7E36 annual officer status / age / death
# ---------------------------------------------------------------------------


def process_ce7e36_officer_annual(
    state: Any,
    rng_obj: Any,
    *,
    current_year: int,
    player_force_ids: Iterable[int] = (),
    notify_fn: Any | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    player_ids = {int(v) for v in player_force_ids or ()}
    # Scheduled deaths run only when decoded or explicit data supplies death_year.
    # 仮想(=1) disables that gate; scenario loading does not synthesize it.
    hypothetical_mode = int(getattr(state, "gba_scenario_history_mode", 0) or 0) == 1
    for officer in list(getattr(state, "officers", []) or []):
        old_age = _int_attr(officer, "age", 0)
        old_force_id = _int_attr(officer, "force_id", -1)
        old_city_id = _int_attr(officer, "city_id", -1)
        was_alive = _bool_attr(officer, "is_alive", True)
        old_sick = _bool_attr(officer, "is_sick", False)
        old_hp = _int_attr(officer, "hp", 100)
        old_status_b03 = _int_attr(officer, "status_b03", 0xFF) & 0xFF
        old_item_flags = _int_attr(officer, "item_flags", 0) & 0xFFFF
        successor_id = -1
        outcome = "unchanged"
        birth_year = _int_attr(officer, "birth_year", 0)
        death_year = _int_attr(officer, "death_year", 0)

        if was_alive:
            if birth_year > 0:
                officer.age = max(old_age, max(0, int(current_year) - birth_year))
            else:
                officer.age = max(0, old_age + 1)

            new_age = _int_attr(officer, "age", old_age)
            deterministic_death = (not hypothetical_mode) and death_year > 0 and int(current_year) >= death_year
            age_death_chance = 0
            if new_age >= 80:
                age_death_chance = min(70, 10 + (new_age - 80) * 5)
            elif new_age >= 70 and old_sick:
                age_death_chance = min(45, 5 + (new_age - 70) * 4)
            age_death, _ = _rng_prob_roll(rng_obj, age_death_chance)
            if deterministic_death or age_death:
                successor_id = _kill_officer_for_annual(state, officer)
                outcome = "death_year" if deterministic_death else "age_or_sickness_death"
            else:
                if old_sick:
                    recover, _ = _rng_prob_roll(rng_obj, max(20, 65 - max(0, new_age - 50)))
                    officer.is_sick = not recover
                    officer.hp = min(100, old_hp + (30 if recover else 10))
                    outcome = "sickness_recovered" if recover else "sickness_continues"
                elif new_age >= 65:
                    sick_chance = min(35, 3 + (new_age - 65) * 2)
                    sick, _ = _rng_prob_roll(rng_obj, sick_chance)
                    if sick:
                        officer.is_sick = True
                        officer.hp = max(1, min(100, old_hp - 10))
                        outcome = "became_sick"
                    else:
                        officer.hp = min(100, old_hp + 10)
                else:
                    officer.hp = min(100, old_hp + 10)

                # CE:7E36 status cleanup surface: invalid completed assignment bytes
                # are not allowed to leak into the next year.
                if _int_attr(officer, "assigned_area_id", -1) < 0:
                    officer.item_flags = _int_attr(officer, "item_flags", 0) & ~GBA_ASSIGNMENT_FLAG
                officer.item_flags = _int_attr(officer, "item_flags", 0) & ~GBA_REWARD_TARGET_FLAG
                if _int_attr(officer, "status_b04", 0) <= 0 and old_status_b03 != 0xFF and _int_attr(officer, "assigned_area_id", -1) < 0:
                    officer.status_b03 = 0xFF
                    officer.status_b04 = 0
                    if outcome == "unchanged":
                        outcome = "status_cleanup"

        rec = GbaAnnualOfficerRecord(
            officer_id=_int_attr(officer, "id", -1),
            officer_name=_display_name(officer),
            old_age=old_age,
            new_age=_int_attr(officer, "age", old_age),
            birth_year=birth_year,
            death_year=death_year,
            old_force_id=old_force_id,
            old_city_id=old_city_id,
            new_force_id=_int_attr(officer, "force_id", old_force_id),
            new_city_id=_int_attr(officer, "city_id", old_city_id),
            was_alive=was_alive,
            is_alive=_bool_attr(officer, "is_alive", was_alive),
            old_sick=old_sick,
            new_sick=_bool_attr(officer, "is_sick", old_sick),
            old_hp=old_hp,
            new_hp=_int_attr(officer, "hp", old_hp),
            old_status_b03=old_status_b03,
            new_status_b03=_int_attr(officer, "status_b03", old_status_b03) & 0xFF,
            old_item_flags=old_item_flags,
            new_item_flags=_int_attr(officer, "item_flags", old_item_flags) & 0xFFFF,
            outcome=outcome,
            successor_id=successor_id,
        ).as_dict()
        records.append(rec)
        if outcome in ("death_year", "age_or_sickness_death") and old_force_id in player_ids and callable(notify_fn):
            try:
                notify_fn(f"【死亡】{_display_name(officer)}が亡くなりました。")
            except Exception:
                pass

    try:
        state.gba_last_annual_officer_processing = list(records)
        state.gba_annual_officer_processing_history = (list(getattr(state, "gba_annual_officer_processing_history", []) or []) + list(records))[-GBA_ANNUAL_EVENT_HISTORY_LIMIT:]
    except Exception:
        pass
    return records


# ---------------------------------------------------------------------------
# CE:8505 / D3:8E7C annual special events
# ---------------------------------------------------------------------------


def _city_delta_apply(city: Any, attr: str, delta: int, lo: int = 0, hi: int = 50000) -> int:
    old = _int_attr(city, attr, 0)
    new = max(int(lo), min(int(hi), old + int(delta)))
    try:
        setattr(city, attr, new)
    except Exception:
        pass
    return new - old


def _event_probability(city: Any, event_id: int) -> int:
    pop = max(0, _int_attr(city, "population", 0))
    flood = max(0, min(100, _int_attr(city, "flood_control", 0)))
    commerce = max(0, min(200, _int_attr(city, "commerce", 0)))
    dev = max(0, min(200, _int_attr(city, "development", 0)))
    flags = _int_attr(city, "harvest_flags", 0) & 0xFFFF
    product_count = sum(1 for bit in (0x2000, 0x1000, 0x4000, 0x8000) if flags & bit)
    if event_id == EVENT_LOCUST:
        return max(0, min(20, 3 + max(0, 80 - commerce) // 8))
    if event_id == EVENT_PLAGUE:
        return max(0, min(18, 2 + pop // 5000 + max(0, 50 - flood) // 10))
    if event_id == EVENT_FLOOD:
        return max(0, min(25, 2 + max(0, 70 - flood) // 3))
    if event_id == EVENT_TYPHOON:
        return max(0, min(14, 2 + max(0, 60 - flood) // 8))
    if event_id == EVENT_GOOD_HARVEST:
        return max(0, min(40, 4 + product_count * 6 + commerce // 20))
    if event_id == EVENT_BAD_HARVEST:
        return max(0, min(22, 3 + max(0, 80 - dev) // 10 + max(0, 2 - product_count) * 5))
    return 0


def _apply_special_event(state: Any, city: Any, event_id: int, rng_obj: Any) -> tuple[dict[str, int], tuple[int, ...], str]:
    deltas: dict[str, int] = {}
    affected: list[int] = []
    city_name = _display_name(city)
    if event_id == EVENT_LOCUST:
        food_loss = max(100, _int_attr(city, "food", 0) // 5)
        deltas["food"] = _city_delta_apply(city, "food", -food_loss, 0, 50000)
        deltas["harvest_flags"] = -(_int_attr(city, "harvest_flags", 0) & 0xF000)
        city.harvest_flags = _int_attr(city, "harvest_flags", 0) & ~0xF000
        return deltas, tuple(affected), f"{city_name}でいなごが発生し、兵糧が減少しました。"
    if event_id == EVENT_PLAGUE:
        pop_loss = max(10, int(math.isqrt(max(0, _int_attr(city, "population", 0))) * 4))
        deltas["population"] = _city_delta_apply(city, "population", -pop_loss, 0, 30000)
        for off in _state_city_officers(state, _int_attr(city, "id", -1))[:3]:
            sick, _ = _rng_prob_roll(rng_obj, 35)
            if sick:
                off.is_sick = True
                off.hp = max(1, _int_attr(off, "hp", 100) - 20)
                affected.append(_int_attr(off, "id", -1))
        return deltas, tuple(affected), f"{city_name}で疫病が流行しました。"
    if event_id == EVENT_FLOOD:
        deltas["flood_control"] = _city_delta_apply(city, "flood_control", -max(3, 10 + _rng_rand(rng_obj, 8)), 0, 100)
        deltas["development"] = _city_delta_apply(city, "development", -max(2, 5 + _rng_rand(rng_obj, 8)), 0, 200)
        deltas["population"] = _city_delta_apply(city, "population", -max(10, _int_attr(city, "population", 0) // 50), 0, 30000)
        return deltas, tuple(affected), f"{city_name}で洪水が発生しました。"
    if event_id == EVENT_TYPHOON:
        deltas["food"] = _city_delta_apply(city, "food", -max(50, _int_attr(city, "food", 0) // 10), 0, 50000)
        deltas["commerce"] = _city_delta_apply(city, "commerce", -max(1, 3 + _rng_rand(rng_obj, 6)), 0, 200)
        deltas["flood_control"] = _city_delta_apply(city, "flood_control", -max(1, 2 + _rng_rand(rng_obj, 5)), 0, 100)
        return deltas, tuple(affected), f"{city_name}に台風が襲来しました。"
    if event_id == EVENT_GOOD_HARVEST:
        gain = 300 + _rng_rand(rng_obj, 700) + max(0, _int_attr(city, "commerce", 0)) * 2
        deltas["food"] = _city_delta_apply(city, "food", gain, 0, 50000)
        deltas["loyalty_people"] = _city_delta_apply(city, "loyalty_people", 2, 0, 100)
        return deltas, tuple(affected), f"{city_name}は豊作です。"
    if event_id == EVENT_BAD_HARVEST:
        loss = 200 + _rng_rand(rng_obj, 500) + max(0, 100 - _int_attr(city, "development", 0))
        deltas["food"] = _city_delta_apply(city, "food", -loss, 0, 50000)
        deltas["loyalty_people"] = _city_delta_apply(city, "loyalty_people", -2, 0, 100)
        return deltas, tuple(affected), f"{city_name}は凶作です。"
    return deltas, tuple(affected), ""


def process_ce8505_d38e7c_special_events(
    state: Any,
    rng_obj: Any,
    *,
    player_force_ids: Iterable[int] = (),
    notify_fn: Any | None = None,
    force_event_id: int | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    player_ids = {int(v) for v in player_force_ids or ()}
    for city in list(getattr(state, "cities", []) or []):
        cid = _int_attr(city, "id", -1)
        fid = _int_attr(city, "force_id", -1)
        if cid < 0 or fid < 0:
            continue
        candidate_ids = (int(force_event_id),) if force_event_id is not None else (EVENT_LOCUST, EVENT_PLAGUE, EVENT_FLOOD, EVENT_TYPHOON, EVENT_GOOD_HARVEST, EVENT_BAD_HARVEST)
        triggered_this_city = False
        for event_id in candidate_ids:
            if event_id not in EVENT_NAMES:
                continue
            prob = _event_probability(city, event_id)
            triggered, roll = (True, 0) if force_event_id is not None else _rng_prob_roll(rng_obj, prob)
            if not triggered:
                continue
            deltas, affected, message = _apply_special_event(state, city, event_id, rng_obj)
            rec = GbaAnnualSpecialEventRecord(
                event_id=event_id,
                event_name=EVENT_NAMES[event_id],
                city_id=cid,
                city_name=_display_name(city),
                force_id=fid,
                probability=prob,
                roll=roll,
                triggered=True,
                deltas=deltas,
                affected_officer_ids=tuple(affected),
                message=message,
            ).as_dict()
            records.append(rec)
            triggered_this_city = True
            if fid in player_ids and callable(notify_fn):
                try:
                    notify_fn(message)
                except Exception:
                    pass
            # Native event processors are serialized through presenters; one
            # visible city event per city/year keeps the same high-level shape.
            break
        if force_event_id is not None and triggered_this_city:
            continue

    try:
        state.gba_last_annual_special_events = list(records)
        state.gba_annual_special_event_history = (list(getattr(state, "gba_annual_special_event_history", []) or []) + list(records))[-GBA_ANNUAL_EVENT_HISTORY_LIMIT:]
    except Exception:
        pass
    return records


__all__ = [
    "CE_ANNUAL_ROOT_ADDR",
    "CE_ANNUAL_REPORT_CHAIN_ADDR",
    "CE_ANNUAL_REPORT_DIALOG_ADDR",
    "C8_ANNUAL_GOLD_INPUT_ADDR",
    "CE_OFFICER_ANNUAL_PROCESS_ADDR",
    "CE_SPECIAL_EVENT_PROCESS_ADDR",
    "D3_RANDOM_EVENT_PROCESS_ADDR",
    "GBA_ANNUAL_REPORT_GOLD_INPUT_MAX",
    "EVENT_NAMES",
    "process_ce7620_annual_reports",
    "process_ce7e36_officer_annual",
    "process_ce8505_d38e7c_special_events",
]
