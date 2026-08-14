"""Strategic monthly event processors for Sangokushi IV.

This module implements the playable write-back surface for the two
D0:EVERYTURN2 families used by ``turn_manager``:

- ``D0:50BC`` rebellion check.
- ``D0:55CB`` low-loyalty desertion / defection check.

The rebellion numeric core is grounded by the project trace: low public loyalty,
low development, soldiers >= 1000, a 50% probability gate, then rebel strength
``100 + random(400)``.  ``D0:55CB`` has less formula detail in the current
notes, so its implementation is intentionally conservative: only low-loyalty,
non-ruler, non-captive, non-assigned officers can leave, and all checks/writebacks
are exposed in history packets for future emulator diff refinement.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Iterable


# ---------------------------------------------------------------------------
# ROM anchors / constants
# ---------------------------------------------------------------------------

D0_REBELLION_CHECK_ADDR = 0xD050BC
D1_REBELLION_STATUS_GATE_ADDR = 0xD170A1
D1_REBELLION_ZERO_GATE_ADDR = 0xD1674B
D1_REBELLION_SOLDIER_GETTER_ADDR = 0xD16606
D1_REBELLION_SOLDIER_SUBTRACT_ADDR = 0xD16648
D0_DESERTION_CHECK_ADDR = 0xD055CB

D0_REBELLION_PROBABILITY = 50
D0_REBELLION_MIN_SOLDIERS = 1000
D0_REBELLION_LOW_LOYALTY_THRESHOLD = 50
D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD = 50
D0_REBELLION_STRENGTH_BASE = 100
D0_REBELLION_STRENGTH_RANDOM = 400

D0_DESERTION_LOW_LOYALTY_THRESHOLD = 35
D0_DESERTION_MAX_CHANCE_PERCENT = 30
D0_DEFECTION_RESET_LOYALTY = 30
D0_DESERTION_ASSIGNMENT_FLAG = 0x8000
D0_DESERTION_AMBUSH_MOLE_FLAG = 0x0008
D0_DESERTION_REWARD_TARGET_FLAG = 0x2000
D0_DESERTION_EXPLICIT_BLOCK_FLAGS = (
    D0_DESERTION_ASSIGNMENT_FLAG | D0_DESERTION_AMBUSH_MOLE_FLAG | D0_DESERTION_REWARD_TARGET_FLAG
)
GBA_CITY_RUNTIME_RECORD_SIZE = 0x5C
GBA_CITY_SOLDIERS_OFFSET = 0x16


def _set_city_soldiers_100_mirror(city: Any, soldiers_100: int) -> int:
    value = max(0, min(0xFFFF, int(soldiers_100)))
    city.draft_pool = int(value)
    raw_value = getattr(city, "gba_runtime_raw_record", b"")
    if isinstance(raw_value, str):
        try:
            raw_value = bytes.fromhex(raw_value)
        except ValueError:
            raw_value = b""
    raw = bytearray(raw_value if isinstance(raw_value, (bytes, bytearray)) else b"")
    if len(raw) < GBA_CITY_RUNTIME_RECORD_SIZE:
        raw.extend(bytes(GBA_CITY_RUNTIME_RECORD_SIZE - len(raw)))
    raw[GBA_CITY_SOLDIERS_OFFSET] = value & 0xFF
    raw[GBA_CITY_SOLDIERS_OFFSET + 1] = (value >> 8) & 0xFF
    city.gba_runtime_raw_record = bytes(raw[:GBA_CITY_RUNTIME_RECORD_SIZE])
    return int(value)


@dataclass(frozen=True)
class StrategicRebellionRecord:
    ok: bool
    triggered: bool
    city_id: int
    city_name: str = ""
    old_force_id: int = -1
    new_force_id: int = -1
    public_loyalty: int = 0
    development: int = 0
    soldiers_before: int = 0
    soldiers_after: int = 0
    soldiers_drained: int = 0
    rebel_strength: int = 0
    captured_city: bool = False
    blocked_reason: str = ""
    status_gate: dict[str, Any] = field(default_factory=dict)
    losses: tuple[dict[str, int], ...] = field(default_factory=tuple)
    officer_moves: tuple[dict[str, int | str], ...] = field(default_factory=tuple)
    rebellion_check_addr: int = D0_REBELLION_CHECK_ADDR
    check_addr: int = D0_REBELLION_CHECK_ADDR
    status_gate_addr: int = D1_REBELLION_STATUS_GATE_ADDR
    zero_gate_addr: int = D1_REBELLION_ZERO_GATE_ADDR
    soldier_getter_addr: int = D1_REBELLION_SOLDIER_GETTER_ADDR
    soldier_subtract_addr: int = D1_REBELLION_SOLDIER_SUBTRACT_ADDR
    chance_percent: int = D0_REBELLION_PROBABILITY
    soldier_threshold: int = D0_REBELLION_MIN_SOLDIERS
    loyalty_threshold: int = D0_REBELLION_LOW_LOYALTY_THRESHOLD
    development_threshold: int = D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["losses"] = tuple(dict(v) for v in self.losses)
        data["officer_moves"] = tuple(dict(v) for v in self.officer_moves)
        data["status_gate"] = dict(self.status_gate)
        return data


@dataclass(frozen=True)
class StrategicDesertionRecord:
    ok: bool
    triggered: bool
    officer_id: int
    officer_name: str = ""
    old_force_id: int = -1
    old_city_id: int = -1
    new_force_id: int = -1
    new_city_id: int = -1
    loyalty: int = 0
    chance_percent: int = 0
    mode: str = "none"  # none / desertion / defection
    blocked_reason: str = ""
    candidate_city_ids: tuple[int, ...] = field(default_factory=tuple)
    status_gate: dict[str, Any] = field(default_factory=dict)
    move: dict[str, Any] = field(default_factory=dict)
    desertion_check_addr: int = D0_DESERTION_CHECK_ADDR
    check_addr: int = D0_DESERTION_CHECK_ADDR

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["candidate_city_ids"] = tuple(int(v) for v in self.candidate_city_ids)
        data["status_gate"] = dict(self.status_gate)
        data["move"] = dict(self.move)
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


def _name(obj: Any) -> str:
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


def _rng_prob(rng_obj: Any, percent: int) -> bool:
    pct = max(0, min(100, int(percent)))
    if pct <= 0:
        return False
    if pct >= 100:
        return True
    fn = getattr(rng_obj, "prob", None)
    if callable(fn):
        try:
            return bool(fn(pct))
        except Exception:
            pass
    return _rng_rand(rng_obj, 100) < pct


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


def _append_limited(obj: Any, attr: str, row: dict[str, Any], limit: int = 64) -> None:
    try:
        current = list(getattr(obj, attr, []) or [])
        current.append(dict(row))
        setattr(obj, attr, current[-int(limit):])
    except Exception:
        pass


def _remove_all(seq: Any, value: int) -> None:
    if not isinstance(seq, list):
        return
    v = int(value)
    while v in seq:
        seq.remove(v)


def _append_unique(seq: Any, value: int) -> None:
    if not isinstance(seq, list):
        return
    v = int(value)
    if v not in seq:
        seq.append(v)


# ---------------------------------------------------------------------------
# Rebellion (D0:50BC)
# ---------------------------------------------------------------------------


def _city_resident_officers(state: Any, city: Any, force_id: int | None = None) -> list[Any]:
    city_id = _int_attr(city, "id", -1)
    if city_id < 0:
        return []
    getter = getattr(state, "get_city_officers", None)
    if callable(getter):
        officers = list(getter(city_id) or [])
    else:
        officers = [o for o in list(getattr(state, "officers", []) or []) if _int_attr(o, "city_id", -2) == city_id]
    out: list[Any] = []
    for officer in officers:
        if not _bool_attr(officer, "is_alive", True) or _bool_attr(officer, "is_captured", False):
            continue
        if force_id is not None and _int_attr(officer, "force_id", -2) != int(force_id):
            continue
        out.append(officer)
    return out


def strategic_city_soldiers_actual(state: Any, city: Any) -> int:
    """Return a city garrison in actual soldiers for the D0:50BC comparison."""
    owner = _int_attr(city, "force_id", -1)
    total = 0
    for officer in _city_resident_officers(state, city, owner if owner >= 0 else None):
        total += max(0, _int_attr(officer, "unit_soldiers", 0))
    reserve = max(0, _int_attr(city, "draft_pool", 0)) * 100
    return max(total, reserve)


# Backward-compatible name for older smoke tests / notes.  Despite the suffix,
# this returns actual soldier count, not hundreds.
def strategic_city_soldiers_100(state: Any, city: Any) -> int:
    return strategic_city_soldiers_actual(state, city)


def rebellion_city_status_gate(city: Any) -> dict[str, Any]:
    """Modeled city-status gate for D0:50BC.

    ``D0:50BC`` calls a status helper before the numeric gates.  The current
    Python runtime does not yet have a fully named SFC city-status byte, so this
    helper exposes explicit opt-in raw masks and otherwise lets the low-stat gates
    make the decision.  This keeps the destructive writeback deterministic while
    preserving a hook for future byte-diff naming.
    """
    blocked: list[str] = []
    if city is None:
        blocked.append("missing_city")
    elif _int_attr(city, "force_id", -1) < 0:
        blocked.append("no_owner")
    if city is not None and (_bool_attr(city, "rebellion_blocked", False) or _bool_attr(city, "no_rebellion", False)):
        blocked.append("explicit_city_block")
    raw_flags = _int_attr(city, "rebellion_status_flags", 0) if city is not None else 0
    required = _int_attr(city, "rebellion_status_required_mask", 0) if city is not None else 0
    blocked_mask = _int_attr(city, "rebellion_status_block_mask", 0) if city is not None else 0
    zero_gate = _int_attr(city, "rebellion_zero_gate_value", _int_attr(city, "rebellion_cooldown", 0)) if city is not None else 0
    if required and not (raw_flags & required):
        blocked.append("required_status_bit_clear")
    if blocked_mask and (raw_flags & blocked_mask):
        blocked.append("raw_status_block")
    if zero_gate != 0:
        blocked.append("zero_gate_nonzero")
    return {
        "ok": not blocked,
        "blocked_reasons": tuple(blocked),
        "raw_status_flags": raw_flags & 0xFFFF,
        "required_mask": required & 0xFFFF,
        "block_mask": blocked_mask & 0xFFFF,
        "zero_gate_value": zero_gate & 0xFFFF,
        "city_status_gate_modeled": True,
        "status_gate_addr": D1_REBELLION_STATUS_GATE_ADDR,
        "zero_gate_addr": D1_REBELLION_ZERO_GATE_ADDR,
    }


# Backward-compatible alias.
def rebellion_status_bit_gate(city: Any) -> tuple[bool, str]:
    gate = rebellion_city_status_gate(city)
    reasons = tuple(gate.get("blocked_reasons", ()))
    return bool(gate.get("ok", False)), "+".join(str(r) for r in reasons)


def rebellion_candidate_detail(state: Any, city: Any) -> dict[str, Any]:
    loyalty = max(0, _int_attr(city, "loyalty_people", 0))
    development = max(0, _int_attr(city, "development", 0))
    soldiers = strategic_city_soldiers_actual(state, city)
    gate = rebellion_city_status_gate(city)
    eligible = (
        bool(gate["ok"])
        and loyalty < D0_REBELLION_LOW_LOYALTY_THRESHOLD
        and development < D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD
        and soldiers >= D0_REBELLION_MIN_SOLDIERS
    )
    reason = ""
    if not gate["ok"]:
        reason = "+".join(str(v) for v in gate.get("blocked_reasons", ()))
    elif loyalty >= D0_REBELLION_LOW_LOYALTY_THRESHOLD:
        reason = "public_loyalty_not_low"
    elif development >= D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD:
        reason = "development_not_low"
    elif soldiers < D0_REBELLION_MIN_SOLDIERS:
        reason = "soldiers_below_1000"
    return {
        "eligible": bool(eligible),
        "city_id": _int_attr(city, "id", -1),
        "city_name": _name(city),
        "old_force_id": _int_attr(city, "force_id", -1),
        "new_force_id": _int_attr(city, "force_id", -1),
        "public_loyalty": loyalty,
        "loyalty_people": loyalty,
        "development": development,
        "soldiers_before": soldiers,
        "soldiers_actual": soldiers,
        "low_loyalty": loyalty < D0_REBELLION_LOW_LOYALTY_THRESHOLD,
        "low_development": development < D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD,
        "soldiers_gate": soldiers >= D0_REBELLION_MIN_SOLDIERS,
        "status_gate": gate,
        "blocked_reason": reason,
        "rebellion_check_addr": D0_REBELLION_CHECK_ADDR,
        "check_addr": D0_REBELLION_CHECK_ADDR,
        "probability": D0_REBELLION_PROBABILITY,
    }


def rebellion_candidate_reason(state: Any, city: Any) -> str:
    return str(rebellion_candidate_detail(state, city).get("blocked_reason", ""))


def _drain_city_soldiers(state: Any, city: Any, owner_force_id: int, amount: int) -> tuple[int, tuple[dict[str, int], ...]]:
    remaining = max(0, int(amount))
    losses: list[dict[str, int]] = []
    officers = sorted(
        _city_resident_officers(state, city, owner_force_id if owner_force_id >= 0 else None),
        key=lambda o: (_int_attr(o, "loyalty", 100), -_int_attr(o, "unit_soldiers", 0), _int_attr(o, "id", 0)),
    )
    for officer in officers:
        if remaining <= 0:
            break
        before = max(0, _int_attr(officer, "unit_soldiers", 0))
        if before <= 0:
            continue
        loss = min(before, remaining)
        officer.unit_soldiers = before - loss
        remaining -= loss
        losses.append({"officer_id": _int_attr(officer, "id", -1), "before": before, "loss": loss, "after": before - loss})
    if remaining > 0:
        before_pool = max(0, _int_attr(city, "draft_pool", 0))
        pool_loss = min(before_pool, (remaining + 99) // 100)
        if pool_loss > 0:
            used = min(remaining, pool_loss * 100)
            _set_city_soldiers_100_mirror(city, max(0, before_pool - pool_loss))
            remaining -= used
            losses.append({"officer_id": -1, "before": before_pool * 100, "loss": used, "after": max(0, _int_attr(city, "draft_pool", 0)) * 100})
    # Keep the GBA city+0x16 high-level mirror in sync after officer drains.
    after = strategic_city_soldiers_actual(state, city)
    if hasattr(city, "draft_pool"):
        _set_city_soldiers_100_mirror(city, max(0, min(9999, after // 100)))
    return max(0, int(amount) - remaining), tuple(losses)


def _evacuate_city_officers_after_rebellion(state: Any, city: Any, old_force: Any | None) -> tuple[dict[str, int | str], ...]:
    old_force_id = _int_attr(old_force, "id", _int_attr(city, "force_id", -1)) if old_force is not None else _int_attr(city, "force_id", -1)
    city_id = _int_attr(city, "id", -1)
    fallback_city = None
    if old_force is not None:
        for cid in list(getattr(old_force, "cities", []) or []):
            cid_i = int(cid)
            if cid_i == city_id:
                continue
            candidate = _state_get_city(state, cid_i)
            if candidate is not None and _int_attr(candidate, "force_id", -1) == old_force_id:
                fallback_city = candidate
                break
    moves: list[dict[str, int | str]] = []
    for officer in list(_city_resident_officers(state, city, old_force_id)):
        oid = _int_attr(officer, "id", -1)
        _remove_all(getattr(city, "stationed_officers", []), oid)
        if fallback_city is not None:
            officer.city_id = _int_attr(fallback_city, "id", -1)
            officer.force_id = old_force_id
            _append_unique(getattr(fallback_city, "stationed_officers", []), oid)
            moves.append({"officer_id": oid, "mode": "evacuated", "to_city_id": officer.city_id, "to_force_id": old_force_id})
        else:
            if old_force is not None:
                _remove_all(getattr(old_force, "officers", []), oid)
            officer.force_id = -1
            officer.city_id = -1
            officer.has_acted = False
            moves.append({"officer_id": oid, "mode": "unaffiliated", "to_city_id": -1, "to_force_id": -1})
    return tuple(moves)


def apply_rebellion_event(state: Any, city: Any, rng_obj: Any, *, force_trigger: bool = False) -> dict[str, Any]:
    detail = rebellion_candidate_detail(state, city)
    if not bool(detail["eligible"]):
        rec = StrategicRebellionRecord(
            ok=True,
            triggered=False,
            city_id=int(detail["city_id"]),
            city_name=str(detail.get("city_name", "")),
            old_force_id=int(detail.get("old_force_id", -1)),
            new_force_id=int(detail.get("new_force_id", -1)),
            public_loyalty=int(detail.get("public_loyalty", 0)),
            development=int(detail.get("development", 0)),
            soldiers_before=int(detail.get("soldiers_before", 0)),
            soldiers_after=int(detail.get("soldiers_before", 0)),
            blocked_reason=str(detail.get("blocked_reason", "not_eligible")),
            status_gate=dict(detail.get("status_gate", {})),
        )
        return rec.as_dict()
    if not force_trigger and not _rng_prob(rng_obj, D0_REBELLION_PROBABILITY):
        rec = StrategicRebellionRecord(
            ok=True,
            triggered=False,
            city_id=int(detail["city_id"]),
            city_name=str(detail.get("city_name", "")),
            old_force_id=int(detail.get("old_force_id", -1)),
            new_force_id=int(detail.get("new_force_id", -1)),
            public_loyalty=int(detail.get("public_loyalty", 0)),
            development=int(detail.get("development", 0)),
            soldiers_before=int(detail.get("soldiers_before", 0)),
            soldiers_after=int(detail.get("soldiers_before", 0)),
            blocked_reason="probability_failed",
            status_gate=dict(detail.get("status_gate", {})),
        )
        return rec.as_dict()

    strength = D0_REBELLION_STRENGTH_BASE + _rng_rand(rng_obj, D0_REBELLION_STRENGTH_RANDOM)
    old_force_id = _int_attr(city, "force_id", -1)
    old_force = _state_get_force(state, old_force_id)
    soldiers_before = strategic_city_soldiers_actual(state, city)
    drained, losses = _drain_city_soldiers(state, city, old_force_id, strength)
    soldiers_after = strategic_city_soldiers_actual(state, city)
    if hasattr(city, "loyalty_people"):
        city.loyalty_people = max(0, min(_int_attr(city, "loyalty_people", 0), 10))
    if hasattr(city, "sanzoku"):
        city.sanzoku = max(0, min(255, _int_attr(city, "sanzoku", 0) + max(1, strength // 10)))
    if hasattr(city, "runtime_flags_58"):
        city.runtime_flags_58 = _int_attr(city, "runtime_flags_58", 0) | 0x0001

    captured = soldiers_after < D0_REBELLION_MIN_SOLDIERS
    officer_moves: tuple[dict[str, int | str], ...] = ()
    if captured:
        if old_force is not None:
            _remove_all(getattr(old_force, "cities", []), _int_attr(city, "id", -1))
            if _int_attr(old_force, "capital_city_id", -1) == _int_attr(city, "id", -1):
                remaining = list(getattr(old_force, "cities", []) or [])
                old_force.capital_city_id = int(remaining[0]) if remaining else -1
        officer_moves = _evacuate_city_officers_after_rebellion(state, city, old_force)
        city.force_id = -1
        city.governor_id = -1
        city.next_owned_city_id = -1
        city.head_owned_officer_id = -1
        _set_city_soldiers_100_mirror(city, max(0, min(9999, strength // 100)))

    rec = StrategicRebellionRecord(
        ok=True,
        triggered=True,
        city_id=_int_attr(city, "id", -1),
        city_name=_name(city),
        old_force_id=old_force_id,
        new_force_id=_int_attr(city, "force_id", -1),
        public_loyalty=int(detail.get("public_loyalty", 0)),
        development=int(detail.get("development", 0)),
        soldiers_before=soldiers_before,
        soldiers_after=strategic_city_soldiers_actual(state, city),
        soldiers_drained=drained,
        rebel_strength=strength,
        captured_city=bool(captured),
        status_gate=dict(detail.get("status_gate", {})),
        losses=losses,
        officer_moves=officer_moves,
    )
    row = rec.as_dict()
    _append_limited(state, "strategic_rebellion_history", row)
    _append_limited(state, "strategic_rebellion_check_history", row)
    try:
        state.last_strategic_rebellion = row
    except Exception:
        pass
    return row


def process_rebellion_checks(state: Any, rng_obj: Any, *, player_force_ids: Iterable[int] | None = None, notify_fn: Callable[[str], None] | None = None) -> list[dict[str, Any]]:
    player_ids = {int(v) for v in list(player_force_ids or [])}
    records: list[dict[str, Any]] = []
    for city in list(getattr(state, "cities", []) or []):
        rec = apply_rebellion_event(state, city, rng_obj)
        _append_limited(state, "strategic_rebellion_check_history", rec)
        if bool(rec.get("triggered", False)):
            records.append(rec)
            if callable(notify_fn) and int(rec.get("old_force_id", -1)) in player_ids:
                notify_fn(f"【反乱】{rec.get('city_name', '都市')}で住民反乱が発生！兵力-{int(rec.get('soldiers_drained', 0))}")
    return records


# Alias used by newer notes.
def process_strategic_rebellions(state: Any, rng_obj: Any, *, player_force_ids: Iterable[int] | None = None, notify_fn: Callable[[str], None] | None = None) -> list[dict[str, Any]]:
    return process_rebellion_checks(state, rng_obj, player_force_ids=player_force_ids, notify_fn=notify_fn)


# Backward-compatible smoke name.
def check_and_apply_rebellion(state: Any, city: Any, rng_obj: Any, *, force_trigger: bool = False) -> dict[str, Any]:
    return apply_rebellion_event(state, city, rng_obj, force_trigger=force_trigger)


# ---------------------------------------------------------------------------
# Desertion / defection (D0:55CB)
# ---------------------------------------------------------------------------


def desertion_officer_status_gate(state: Any, officer: Any, city: Any | None = None) -> dict[str, Any]:
    blocked: list[str] = []
    if officer is None:
        blocked.append("missing_officer")
    elif not _bool_attr(officer, "is_alive", True):
        blocked.append("dead")
    elif _bool_attr(officer, "is_captured", False):
        blocked.append("captured")
    force_id = _int_attr(officer, "force_id", -1)
    force = _state_get_force(state, force_id)
    if force_id < 0:
        blocked.append("no_force")
    if force is not None and _int_attr(force, "ruler_id", -1) == _int_attr(officer, "id", -2):
        blocked.append("ruler")
    if city is None:
        city = _state_get_city(state, _int_attr(officer, "city_id", -1))
    if city is None or _int_attr(city, "force_id", -1) != force_id:
        blocked.append("invalid_city")
    raw_flags = (_int_attr(officer, "item_flags", 0) | _int_attr(officer, "runtime_flags", 0)) & 0xFFFF
    if raw_flags & D0_DESERTION_EXPLICIT_BLOCK_FLAGS:
        blocked.append("officer_status_block")
    if _bool_attr(officer, "no_desertion", False) or (city is not None and _bool_attr(city, "no_desertion", False)):
        blocked.append("explicit_block")
    return {
        "ok": not blocked,
        "blocked_reasons": tuple(blocked),
        "item_runtime_flags": raw_flags,
        "officer_city_bitflags_gate_modeled": True,
        "desertion_check_addr": D0_DESERTION_CHECK_ADDR,
    }


# Backward-compatible tuple gate.
def desertion_gate(state: Any, officer: Any, city: Any | None = None) -> tuple[bool, str]:
    gate = desertion_officer_status_gate(state, officer, city)
    return bool(gate.get("ok", False)), "+".join(str(v) for v in gate.get("blocked_reasons", ()))


def desertion_score(officer: Any, city: Any | None = None) -> int:
    loyalty = max(0, min(255, _int_attr(officer, "loyalty", 100)))
    if loyalty == 250:
        return 0
    if loyalty >= D0_DESERTION_LOW_LOYALTY_THRESHOLD:
        return 0
    people = max(0, _int_attr(city, "loyalty_people", 50)) if city is not None else 50
    dev = max(0, _int_attr(city, "development", 50)) if city is not None else 50
    score = D0_DESERTION_LOW_LOYALTY_THRESHOLD - loyalty
    score += max(0, D0_REBELLION_LOW_LOYALTY_THRESHOLD - people) // 4
    score += max(0, D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD - dev) // 8
    return max(0, min(D0_DESERTION_MAX_CHANCE_PERCENT, score))


# Compatibility name from the previous partial file.
def desertion_chance_percent(officer: Any, city: Any | None = None) -> int:
    return desertion_score(officer, city)


def _adjacent_defection_destinations(state: Any, city: Any, old_force_id: int) -> list[Any]:
    out: list[Any] = []
    seen: set[int] = set()
    for cid in list(getattr(city, "connected_cities", []) or []):
        target = _state_get_city(state, int(cid))
        if target is None:
            continue
        target_force_id = _int_attr(target, "force_id", -1)
        if target_force_id < 0 or target_force_id == old_force_id:
            continue
        if _state_get_force(state, target_force_id) is None:
            continue
        tid = _int_attr(target, "id", -1)
        if tid in seen:
            continue
        seen.add(tid)
        out.append(target)
    return sorted(out, key=lambda c: (_int_attr(c, "force_id", 99), _int_attr(c, "id", 99)))


# Compatibility name.
def _adjacent_defection_cities(state: Any, old_city: Any, old_force_id: int) -> list[Any]:
    return _adjacent_defection_destinations(state, old_city, old_force_id)


def _move_officer_between_forces(state: Any, officer: Any, from_city: Any, from_force: Any | None, to_city: Any | None, to_force: Any | None) -> dict[str, Any]:
    oid = _int_attr(officer, "id", -1)
    old_force_id = _int_attr(from_force, "id", _int_attr(officer, "force_id", -1)) if from_force is not None else _int_attr(officer, "force_id", -1)
    old_city_id = _int_attr(from_city, "id", _int_attr(officer, "city_id", -1)) if from_city is not None else _int_attr(officer, "city_id", -1)
    if from_city is not None:
        _remove_all(getattr(from_city, "stationed_officers", []), oid)
    if from_force is not None:
        _remove_all(getattr(from_force, "officers", []), oid)
    if to_city is not None and to_force is not None:
        officer.city_id = _int_attr(to_city, "id", -1)
        officer.force_id = _int_attr(to_force, "id", -1)
        officer.loyalty = max(D0_DEFECTION_RESET_LOYALTY, min(100, _int_attr(officer, "loyalty", 0) + D0_DEFECTION_RESET_LOYALTY))
        officer.has_acted = False
        officer.is_captured = False
        _append_unique(getattr(to_city, "stationed_officers", []), oid)
        _append_unique(getattr(to_force, "officers", []), oid)
        return {"mode": "defection", "old_force_id": old_force_id, "old_city_id": old_city_id, "new_force_id": officer.force_id, "new_city_id": officer.city_id}
    officer.city_id = -1
    officer.force_id = -1
    officer.has_acted = False
    officer.is_captured = False
    officer.loyalty = 0
    return {"mode": "desertion", "old_force_id": old_force_id, "old_city_id": old_city_id, "new_force_id": -1, "new_city_id": -1}


def _commit_gba_desertion_runtime_projection(
    state: Any,
    officer: Any,
    from_city: Any | None,
    to_city: Any | None,
) -> dict[str, Any]:
    """Commit an already-selected event move to the GBA raw mirrors.

    The event selector owns the move decision.  This helper changes no target,
    probability, or loyalty result; it only mirrors the resulting officer and
    city-list state into runtime-A and the owned-city chains.
    """
    try:
        from .strategic_ai import (
            gba_officer_city_lane_set_surface_08006dfc,
            gba_officer_loyalty_set_surface_08006fec,
            gba_officer_owner_force_set_surface_08006f7c,
        )
        from ..game.commands import _sync_gba_city_owned_officer_chain
    except Exception:  # standalone uploaded-file layout
        from strategic_ai import (  # type: ignore
            gba_officer_city_lane_set_surface_08006dfc,
            gba_officer_loyalty_set_surface_08006fec,
            gba_officer_owner_force_set_surface_08006f7c,
        )
        from commands import _sync_gba_city_owned_officer_chain  # type: ignore

    oid = _int_attr(officer, "id", -1)
    if not 1 <= oid <= 400:
        raise ValueError(f"desertion runtime projection requires officer id 1..400, got {oid}")
    desired_force_id = _int_attr(officer, "force_id", -1)
    desired_city_id = _int_attr(officer, "city_id", -1)
    desired_loyalty = _int_attr(officer, "loyalty", 0)
    owner_trace = gba_officer_owner_force_set_surface_08006f7c(
        state,
        oid,
        0xFF if desired_force_id < 0 else desired_force_id,
    )
    loyalty_trace = gba_officer_loyalty_set_surface_08006fec(state, oid, desired_loyalty)
    source_chain = _sync_gba_city_owned_officer_chain(state, from_city)
    target_chain = _sync_gba_city_owned_officer_chain(state, to_city) if to_city is not None else None
    lane_trace = None
    if to_city is None:
        lane_trace = gba_officer_city_lane_set_surface_08006dfc(state, oid, 0xFF)
    return {
        "officer_id": oid,
        "source_city_id": _int_attr(from_city, "id", -1) if from_city is not None else -1,
        "target_city_id": desired_city_id,
        "target_force_id": desired_force_id,
        "owner_setter_addr": int(owner_trace["addr"]),
        "loyalty_setter_addr": int(loyalty_trace["addr"]),
        "lane_setter_addr": int(lane_trace["addr"]) if lane_trace is not None else 0x08006DFC,
        "source_owned_chain": tuple(source_chain.get("owned_chain", ())),
        "target_owned_chain": tuple(target_chain.get("owned_chain", ())) if target_chain is not None else (),
        "runtime_a_record_table_synced": True,
    }


def apply_desertion_event(state: Any, officer: Any, rng_obj: Any, *, force_trigger: bool = False) -> dict[str, Any]:
    city = _state_get_city(state, _int_attr(officer, "city_id", -1))
    force = _state_get_force(state, _int_attr(officer, "force_id", -1))
    gate = desertion_officer_status_gate(state, officer, city)
    score = desertion_score(officer, city)
    old_force_id = _int_attr(force, "id", _int_attr(officer, "force_id", -1)) if force is not None else _int_attr(officer, "force_id", -1)
    old_city_id = _int_attr(city, "id", _int_attr(officer, "city_id", -1)) if city is not None else _int_attr(officer, "city_id", -1)
    destinations = _adjacent_defection_destinations(state, city, old_force_id) if city is not None else []
    eligible = bool(gate["ok"]) and city is not None and force is not None and score > 0
    base = {
        "ok": True,
        "officer_id": _int_attr(officer, "id", -1),
        "officer_name": _name(officer),
        "old_force_id": old_force_id,
        "old_city_id": old_city_id,
        "new_force_id": old_force_id,
        "new_city_id": old_city_id,
        "loyalty": _int_attr(officer, "loyalty", 0),
        "chance_percent": score,
        "candidate_city_ids": tuple(_int_attr(c, "id", -1) for c in destinations),
        "status_gate": gate,
        "desertion_check_addr": D0_DESERTION_CHECK_ADDR,
        "check_addr": D0_DESERTION_CHECK_ADDR,
    }
    if not eligible:
        rec = StrategicDesertionRecord(triggered=False, blocked_reason="not_eligible", mode="none", move={}, **base)
        return rec.as_dict()
    if not force_trigger and not _rng_prob(rng_obj, score):
        rec = StrategicDesertionRecord(triggered=False, blocked_reason="probability_failed", mode="none", move={}, **base)
        return rec.as_dict()

    to_city = destinations[_rng_rand(rng_obj, len(destinations))] if destinations else None
    to_force = _state_get_force(state, _int_attr(to_city, "force_id", -1)) if to_city is not None else None
    move = _move_officer_between_forces(state, officer, city, force, to_city, to_force)
    gba_runtime_projection = _commit_gba_desertion_runtime_projection(state, officer, city, to_city)
    mode = str(move.get("mode", "desertion"))
    rec = StrategicDesertionRecord(
        triggered=True,
        blocked_reason="",
        mode=mode,
        move=move,
        new_force_id=int(move.get("new_force_id", -1)),
        new_city_id=int(move.get("new_city_id", -1)),
        **{k: v for k, v in base.items() if k not in ("new_force_id", "new_city_id")},
    )
    row = rec.as_dict()
    row["gba_runtime_projection"] = dict(gba_runtime_projection)
    _append_limited(state, "strategic_desertion_history", row)
    _append_limited(state, "strategic_desertion_check_history", row)
    try:
        state.last_strategic_desertion = row
    except Exception:
        pass
    return row


# Compatibility name.
def check_and_apply_desertion(state: Any, officer: Any, rng_obj: Any, *, force_trigger: bool = False) -> dict[str, Any]:
    return apply_desertion_event(state, officer, rng_obj, force_trigger=force_trigger)


def process_desertion_checks(state: Any, rng_obj: Any, *, player_force_ids: Iterable[int] | None = None, notify_fn: Callable[[str], None] | None = None) -> list[dict[str, Any]]:
    player_ids = {int(v) for v in list(player_force_ids or [])}
    records: list[dict[str, Any]] = []
    for officer in sorted(list(getattr(state, "officers", []) or []), key=lambda o: _int_attr(o, "id", 0)):
        rec = apply_desertion_event(state, officer, rng_obj)
        _append_limited(state, "strategic_desertion_check_history", rec)
        if bool(rec.get("triggered", False)):
            records.append(rec)
            if callable(notify_fn):
                move = dict(rec.get("move", {}) or {})
                old_force = int(move.get("old_force_id", rec.get("old_force_id", -1)))
                new_force = int(move.get("new_force_id", -1))
                if old_force in player_ids or new_force in player_ids:
                    label = "寝返り" if move.get("mode") == "defection" else "出走"
                    notify_fn(f"【{label}】{rec.get('officer_name', '武将')}が{label}しました。")
    return records


# Alias used by newer notes.
def process_strategic_desertions(state: Any, rng_obj: Any, *, player_force_ids: Iterable[int] | None = None, notify_fn: Callable[[str], None] | None = None) -> list[dict[str, Any]]:
    return process_desertion_checks(state, rng_obj, player_force_ids=player_force_ids, notify_fn=notify_fn)


__all__ = [
    "D0_REBELLION_CHECK_ADDR",
    "D1_REBELLION_STATUS_GATE_ADDR",
    "D1_REBELLION_ZERO_GATE_ADDR",
    "D1_REBELLION_SOLDIER_GETTER_ADDR",
    "D1_REBELLION_SOLDIER_SUBTRACT_ADDR",
    "D0_DESERTION_CHECK_ADDR",
    "D0_REBELLION_PROBABILITY",
    "D0_REBELLION_MIN_SOLDIERS",
    "D0_REBELLION_LOW_LOYALTY_THRESHOLD",
    "D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD",
    "D0_REBELLION_STRENGTH_BASE",
    "D0_REBELLION_STRENGTH_RANDOM",
    "D0_DESERTION_LOW_LOYALTY_THRESHOLD",
    "D0_DESERTION_MAX_CHANCE_PERCENT",
    "StrategicRebellionRecord",
    "StrategicDesertionRecord",
    "strategic_city_soldiers_actual",
    "strategic_city_soldiers_100",
    "rebellion_city_status_gate",
    "rebellion_status_bit_gate",
    "rebellion_candidate_detail",
    "rebellion_candidate_reason",
    "apply_rebellion_event",
    "check_and_apply_rebellion",
    "process_rebellion_checks",
    "process_strategic_rebellions",
    "desertion_officer_status_gate",
    "desertion_gate",
    "desertion_score",
    "desertion_chance_percent",
    "apply_desertion_event",
    "check_and_apply_desertion",
    "process_desertion_checks",
    "process_strategic_desertions",
]
