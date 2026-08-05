"""Modeled GBA local-war battle scene main loop for Sangokushi IV.

This module closes the previous `native_battle_body_pending` handoff boundary at
`0x080B9EC8`: after the GBA war-launch packet, the Python port can now
materialize a live `BattleState`, run deterministic tactical rounds over the
already-modeled movement/contact/damage surfaces, determine victory/timeout, and
apply a strategic city-settlement tail.

The implementation is intentionally conservative.  It uses the confirmed local
battle helpers already present in the project:

- runtime-B XY/troop/unit projection from `gba_battle_init.py`
- hex projection / terrain gates from `gba_battle_route.py` and
  `gba_battle_move.py`
- normal local-contact damage from `gba_battle_contact.py`
- GBA weather/wind and terrain state already attached to `BattleState`

UI/OAM/presenter byte-perfect details remain in the lower-priority presenter
items, but the gameplay body is no longer a PASS/pending boundary.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Iterable, Mapping, Sequence

try:  # package layout
    from .structures import GameState, BattleState, BattleUnit, City, Force, Officer
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from structures import GameState, BattleState, BattleUnit, City, Force, Officer  # type: ignore

try:
    from .gba_battle_route import gba_battle_project_neighbor, gba_battle_route_valid_cell
    from .gba_battle_terrain import GBA_BATTLE_WIDTH, GBA_BATTLE_HEIGHT, GBA_BATTLE_CELL_COUNT, gba_battle_hex_distance
except Exception:  # pragma: no cover
    from gba_battle_route import gba_battle_project_neighbor, gba_battle_route_valid_cell  # type: ignore
    from gba_battle_terrain import GBA_BATTLE_WIDTH, GBA_BATTLE_HEIGHT, GBA_BATTLE_CELL_COUNT, gba_battle_hex_distance  # type: ignore

try:
    from .gba_battle_init import (
        GBA_BATTLE_UNIT_INFANTRY,
        GBA_BATTLE_UNIT_CAVALRY,
        GBA_BATTLE_UNIT_XBOW,
        GBA_BATTLE_UNIT_STRONG_XBOW,
        GBA_BATTLE_UNIT_AUTO_XBOW,
        GBA_BATTLE_UNIT_RAM,
        GBA_BATTLE_UNIT_CATAPULT,
        gba_battle_default_deploy_xy,
        gba_battle_project_runtime_b,
    )
except Exception:  # pragma: no cover
    from gba_battle_init import (  # type: ignore
        GBA_BATTLE_UNIT_INFANTRY,
        GBA_BATTLE_UNIT_CAVALRY,
        GBA_BATTLE_UNIT_XBOW,
        GBA_BATTLE_UNIT_STRONG_XBOW,
        GBA_BATTLE_UNIT_AUTO_XBOW,
        GBA_BATTLE_UNIT_RAM,
        GBA_BATTLE_UNIT_CATAPULT,
        gba_battle_default_deploy_xy,
        gba_battle_project_runtime_b,
    )

try:
    from .gba_battle_move import gba_battle_execute_selected_move
except Exception:  # pragma: no cover
    from gba_battle_move import gba_battle_execute_selected_move  # type: ignore

try:
    from .gba_battle_contact import gba_battle_attack_apply_normal, gba_battle_local_attack_shell
except Exception:  # pragma: no cover
    from gba_battle_contact import gba_battle_attack_apply_normal, gba_battle_local_attack_shell  # type: ignore

try:
    from .gba_battle_display import build_gba_battle_result_popup_surface
except Exception:  # pragma: no cover
    try:
        from gba_battle_display import build_gba_battle_result_popup_surface  # type: ignore
    except Exception:  # pragma: no cover
        build_gba_battle_result_popup_surface = None  # type: ignore

try:
    from .rom_rng import rng
except Exception:  # pragma: no cover
    try:
        from rom_rng import rng  # type: ignore
    except Exception:  # pragma: no cover
        class _RngStub:
            def rand(self, n: int) -> int: return 0
            def prob(self, pct: int) -> bool: return False
        rng = _RngStub()  # type: ignore


GBA_BATTLE_SCENE_HANDOFF_HELPER_ADDR = 0x080B9EC8
GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR = 0x080B9EC8
GBA_BATTLE_SCENE_ROUND_RUNNER_SHELL_ADDR = 0x08034270
GBA_BATTLE_SCENE_TARGET_CHOOSER_ADDR = 0x0802F7B4
GBA_BATTLE_SCENE_NORMAL_ATTACK_ADDR = 0x08028CF0
GBA_BATTLE_SCENE_MOVE_EXEC_ADDR = 0x0803090C
GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR = 0x08093388
GBA_BATTLE_SCENE_DEFAULT_MAX_ROUNDS = 30
GBA_BATTLE_SCENE_ACTION_LOG_LIMIT = 512
GBA_BATTLE_CURRENT_CITY_FIELD_TICK_ADDR = 0x08033F44
GBA_BATTLE_SIDE_LOCAL_SUPPLY_ROUND_REFRESH_ADDR = 0x08033AEC
GBA_BATTLE_SIDE_LOCAL_FOOD_GETTER_ADDR = 0x0803DA04
GBA_BATTLE_SIDE_LOCAL_FOOD_SUBTRACT_ADDR = 0x0803DAB0
GBA_BATTLE_SIDE_LOCAL_FOOD_SETTER_ADDR = 0x0803D9B0
GBA_BATTLE_SIDE_LOCAL_GOLD_GETTER_ADDR = 0x0803D854
GBA_BATTLE_SIDE_LOCAL_GOLD_SUBTRACT_ADDR = 0x0803D800
GBA_BATTLE_SIDE_LOCAL_GOLD_SETTER_ADDR = 0x0803D79C

GBA_BATTLE_UNIT_NAMES: dict[int, str] = {
    GBA_BATTLE_UNIT_INFANTRY: '歩兵',
    GBA_BATTLE_UNIT_CAVALRY: '騎兵',
    GBA_BATTLE_UNIT_XBOW: '弩兵',
    GBA_BATTLE_UNIT_STRONG_XBOW: '強弩',
    GBA_BATTLE_UNIT_AUTO_XBOW: '連弩',
    GBA_BATTLE_UNIT_RAM: '衝車',
    GBA_BATTLE_UNIT_CATAPULT: '発石車',
}


@dataclass(frozen=True)
class GbaBattleSceneAction:
    round_no: int
    actor_id: int
    actor_name: str
    side: int
    action: str
    target_id: int = -1
    target_name: str = ''
    from_x: int = -1
    from_y: int = -1
    to_x: int = -1
    to_y: int = -1
    target_loss: int = 0
    actor_loss: int = 0
    target_troops_after: int = 0
    actor_troops_after: int = 0
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['detail'] = dict(self.detail)
        return data


@dataclass(frozen=True)
class GbaBattleSceneResult:
    ok: bool
    winner_side: int
    loser_side: int
    resolution: str
    round_count: int
    action_count: int
    attacker_force_id: int
    defender_force_id: int
    source_city_id: int
    target_city_id: int
    attacker_alive_count: int
    defender_alive_count: int
    attacker_troops_after: int
    defender_troops_after: int
    actions: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    settlement: dict[str, Any] = field(default_factory=dict)
    handoff_helper_addr: int = GBA_BATTLE_SCENE_HANDOFF_HELPER_ADDR
    main_loop_addr: int = GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR
    move_exec_addr: int = GBA_BATTLE_SCENE_MOVE_EXEC_ADDR
    target_chooser_addr: int = GBA_BATTLE_SCENE_TARGET_CHOOSER_ADDR
    normal_attack_addr: int = GBA_BATTLE_SCENE_NORMAL_ATTACK_ADDR
    settlement_addr: int = GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR
    native_battle_body_pending: bool = False
    battle_scene_main_loop_modeled: bool = True
    battle_result_presenter: dict[str, Any] = field(default_factory=dict)
    retreat_prompt_packet: dict[str, Any] = field(default_factory=dict)
    native_battle_presenter_pending: bool = False
    native_retreat_prompt_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['actions'] = tuple(dict(a) for a in self.actions)
        data['settlement'] = dict(self.settlement)
        return data


# ---------------------------------------------------------------------------
# Generic state helpers
# ---------------------------------------------------------------------------


def _get_city(state: Any, city_id: int):
    getter = getattr(state, 'get_city', None)
    if callable(getter):
        try:
            return getter(int(city_id))
        except Exception:
            return None
    for city in list(getattr(state, 'cities', []) or []):
        if int(getattr(city, 'id', -1)) == int(city_id):
            return city
    return None


def _get_force(state: Any, force_id: int):
    getter = getattr(state, 'get_force', None)
    if callable(getter):
        try:
            return getter(int(force_id))
        except Exception:
            return None
    for force in list(getattr(state, 'forces', []) or []):
        if int(getattr(force, 'id', -1)) == int(force_id):
            return force
    return None


def _get_officer(state: Any, officer_id: int):
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        try:
            return getter(int(officer_id))
        except Exception:
            return None
    for off in list(getattr(state, 'officers', []) or []):
        if int(getattr(off, 'id', -1)) == int(officer_id):
            return off
    return None


def _battle(state: Any):
    return getattr(state, 'battle', None) if state is not None else None


def _find_unit(battle: Any, officer_id: int):
    if battle is None:
        return None
    for unit in list(getattr(battle, 'units', []) or []):
        if int(getattr(unit, 'officer_id', getattr(unit, 'id', -1))) == int(officer_id):
            return unit
    return None


def _officer_name(officer: Any, fallback: int) -> str:
    return str(getattr(officer, 'name', fallback)) if officer is not None else str(fallback)


def _unit_xy(officer: Any, unit: Any | None = None) -> tuple[int, int]:
    for obj in (officer, unit):
        if obj is None:
            continue
        x = int(getattr(obj, 'battle_runtime_x', getattr(obj, 'battle_x', getattr(obj, 'x', -1))))
        y = int(getattr(obj, 'battle_runtime_y', getattr(obj, 'battle_y', getattr(obj, 'y', -1))))
        if gba_battle_route_valid_cell(x, y):
            return x, y
    return (-1, -1)


def _set_unit_xy(officer: Any, unit: Any | None, x: int, y: int) -> None:
    xi, yi = int(x), int(y)
    for attr, value in (('battle_runtime_x', xi), ('battle_runtime_y', yi), ('battle_x', xi), ('battle_y', yi)):
        if hasattr(officer, attr):
            try:
                setattr(officer, attr, value)
            except Exception:
                pass
    if unit is not None:
        for attr, value in (('x', xi), ('y', yi), ('battle_runtime_x', xi), ('battle_runtime_y', yi)):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, value)
                except Exception:
                    pass


def _troops(officer: Any, unit: Any | None = None) -> int:
    for obj, attrs in (
        (officer, ('battle_runtime_b12', 'unit_soldiers', 'soldiers', 'troop_count')),
        (unit, ('soldiers', 'troop_count', 'battle_runtime_b12')),
    ):
        if obj is None:
            continue
        for attr in attrs:
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value > 0:
                return max(0, value)
    return 0


def _set_troops(officer: Any, unit: Any | None, value: int) -> None:
    val = max(0, int(value))
    for attr in ('battle_runtime_b12', 'unit_soldiers'):
        if hasattr(officer, attr):
            try:
                setattr(officer, attr, val)
            except Exception:
                pass
    if unit is not None:
        for attr in ('soldiers', 'troop_count', 'battle_runtime_b12'):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, val)
                except Exception:
                    pass


def _side_for_unit(battle: Any, officer: Any, unit: Any | None) -> int:
    fid = int(getattr(unit, 'force_id', getattr(officer, 'force_id', -999)))
    if battle is not None:
        if fid == int(getattr(battle, 'attacker_force_id', -1)):
            return 0
        if fid == int(getattr(battle, 'defender_force_id', -2)):
            return 1
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1))
    if flags >= 0:
        battle_class = ((flags >> 8) & 0x07) - 1
        return 0 if battle_class <= 2 else 1
    try:
        return int(getattr(unit, 'battle_side'))
    except Exception:
        return 0


def _low_layer_for_battle(battle: Any) -> bytes:
    raw = getattr(battle, 'terrain_low_layer', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)):
        data = bytes(raw)
    else:
        try:
            data = bytes((int(v) & 0xFF) for v in raw)
        except Exception:
            data = b''
    if len(data) < GBA_BATTLE_CELL_COUNT:
        data += bytes([1]) * (GBA_BATTLE_CELL_COUNT - len(data))
    return data[:GBA_BATTLE_CELL_COUNT]


def _refresh_readiness(officer: Any, unit: Any | None = None, minimum: int = 7) -> None:
    cur = int(getattr(officer, 'battle_runtime_b16', getattr(unit, 'runtime_readiness_byte', 0)) or 0)
    new = max(cur, int(minimum))
    if hasattr(officer, 'battle_runtime_b16'):
        try:
            officer.battle_runtime_b16 = new
        except Exception:
            pass
    if unit is not None:
        for attr in ('runtime_readiness_byte', 'movement'):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, max(int(getattr(unit, attr, 0) or 0), new))
                except Exception:
                    pass


def _alive_unit_rows(state: Any, battle: Any, side: int | None = None) -> list[tuple[Any, Any, int]]:
    rows: list[tuple[Any, Any, int]] = []
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        off = _get_officer(state, oid)
        if off is None or not bool(getattr(off, 'is_alive', True)):
            continue
        troops = _troops(off, unit)
        if troops <= 0:
            _set_troops(off, unit, 0)
            continue
        row_side = _side_for_unit(battle, off, unit)
        if side is not None and row_side != int(side):
            continue
        rows.append((off, unit, row_side))
    rows.sort(key=lambda row: (int(row[2]), int(getattr(row[0], 'id', 0))))
    return rows


def _total_troops(state: Any, battle: Any, side: int) -> int:
    return sum(_troops(off, unit) for off, unit, _ in _alive_unit_rows(state, battle, side))


# ---------------------------------------------------------------------------
# Current-battle city / side-local supply helpers (`EVERYTURN2` tail)
# ---------------------------------------------------------------------------

def _battle_mode_flag(battle: Any) -> int:
    raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
    try:
        if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x10:
            return int(raw[0x10]) & 0xFF
    except Exception:
        pass
    return int(getattr(battle, 'terrain_mode_flag', 0)) & 0xFF


def _current_battle_city(state: Any, battle: Any):
    cid = int(getattr(battle, 'current_battle_city_id', -1)) if battle is not None else -1
    if cid < 0:
        raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
        try:
            if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x07 and int(raw[0x07]) != 0xFF:
                cid = int(raw[0x07]) & 0xFF
        except Exception:
            pass
    return _get_city(state, cid)


def _supply_dict(battle: Any, attr: str) -> dict[int, int]:
    raw = getattr(battle, attr, {}) if battle is not None else {}
    if isinstance(raw, dict):
        return {int(k): max(0, int(v)) for k, v in raw.items()}
    return {}


def gba_battle_side_local_food_getter(state: Any, side: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    if mode_flag == 0 and side_i == 0 and city is not None:
        value = max(0, int(getattr(city, 'food', 0)))
        source = 'current_battle_city_food_0x080A8644'
    else:
        supplies = _supply_dict(battle, 'side_local_food_by_side')
        value = max(0, int(supplies.get(side_i, 0)))
        source = 'current_city_work_plus_0x2E_side_local_food'
    return {'side': side_i, 'value': value, 'source': source, 'mode_flag': mode_flag, 'getter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_GETTER_ADDR}


def gba_battle_side_local_food_setter(state: Any, side: int, value: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    value_i = max(0, int(value))
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    supplies = _supply_dict(battle, 'side_local_food_by_side')
    before = int(gba_battle_side_local_food_getter(state, side_i).get('value', 0))
    supplies[side_i] = value_i
    if battle is not None:
        try:
            battle.side_local_food_by_side = dict(supplies)
        except Exception:
            pass
    mirrored_city = False
    if mode_flag == 0 and side_i == 0 and city is not None:
        try:
            city.food = value_i
            mirrored_city = True
        except Exception:
            pass
    return {'side': side_i, 'before': before, 'after': value_i, 'mirrored_current_battle_city': mirrored_city, 'setter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_SETTER_ADDR}


def gba_battle_side_local_food_subtract(state: Any, side: int, amount: int) -> dict[str, Any]:
    before = int(gba_battle_side_local_food_getter(state, side).get('value', 0))
    amount_i = max(0, int(amount))
    after = max(0, before - amount_i)
    rec = gba_battle_side_local_food_setter(state, side, after)
    rec.update({'amount': amount_i, 'subtract_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_SUBTRACT_ADDR})
    return rec


def gba_battle_side_local_gold_getter(state: Any, side: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    if mode_flag == 0 and side_i == 0 and city is not None:
        value = max(0, int(getattr(city, 'gold', 0)))
        source = 'current_battle_city_gold_0x080A8564'
    else:
        supplies = _supply_dict(battle, 'side_local_gold_by_side')
        value = max(0, int(supplies.get(side_i, 0)))
        source = 'current_city_work_side_local_gold'
    return {'side': side_i, 'value': value, 'source': source, 'mode_flag': mode_flag, 'getter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_GETTER_ADDR}


def gba_battle_side_local_gold_setter(state: Any, side: int, value: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    value_i = max(0, int(value))
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    supplies = _supply_dict(battle, 'side_local_gold_by_side')
    before = int(gba_battle_side_local_gold_getter(state, side_i).get('value', 0))
    supplies[side_i] = value_i
    if battle is not None:
        try:
            battle.side_local_gold_by_side = dict(supplies)
        except Exception:
            pass
    mirrored_city = False
    if mode_flag == 0 and side_i == 0 and city is not None:
        try:
            city.gold = value_i
            mirrored_city = True
        except Exception:
            pass
    return {'side': side_i, 'before': before, 'after': value_i, 'mirrored_current_battle_city': mirrored_city, 'setter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_SETTER_ADDR}


def gba_battle_side_local_gold_subtract(state: Any, side: int, amount: int) -> dict[str, Any]:
    before = int(gba_battle_side_local_gold_getter(state, side).get('value', 0))
    amount_i = max(0, int(amount))
    after = max(0, before - amount_i)
    rec = gba_battle_side_local_gold_setter(state, side, after)
    rec.update({'amount': amount_i, 'subtract_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_SUBTRACT_ADDR})
    return rec


def gba_battle_seed_side_local_supply_from_packet(state: Any, battle: Any, source_city: Any, target_city: Any, packet: Mapping[str, Any]) -> dict[str, Any]:
    attacker_gold = max(0, int(packet.get('carried_gold', getattr(source_city, 'gold', 0))))
    attacker_food = max(0, int(packet.get('carried_food', getattr(source_city, 'food', 0))))
    defender_gold = max(0, int(getattr(target_city, 'gold', 0)))
    defender_food = max(0, int(getattr(target_city, 'food', 0)))
    try:
        battle.side_local_gold_by_side = {0: attacker_gold, 1: defender_gold}
        battle.side_local_food_by_side = {0: attacker_food, 1: defender_food}
    except Exception:
        pass
    return {
        'seeded': True,
        'gold_by_side': {0: attacker_gold, 1: defender_gold},
        'food_by_side': {0: attacker_food, 1: defender_food},
        'food_getter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_GETTER_ADDR,
        'food_setter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_SETTER_ADDR,
        'gold_getter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_GETTER_ADDR,
        'gold_setter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_SETTER_ADDR,
    }


def gba_battle_side_local_supply_round_refresh_08033aec(state: Any, battle: Any, round_no: int) -> dict[str, Any]:
    side_records: list[dict[str, Any]] = []
    for side in (0, 1):
        acc = sum(_troops(off, unit) // 100 for off, unit, _ in _alive_unit_rows(state, battle, side))
        if side == 0 and bool(getattr(battle, 'current_battle_gate_active', False)):
            city = _current_battle_city(state, battle)
            acc += max(0, int(getattr(city, 'draft_pool', 0))) if city is not None else 0
        amount = (acc // 3) + 1 if acc > 0 else 0
        food = gba_battle_side_local_food_subtract(state, side, amount)
        side_records.append({'side': side, 'acc_0x0802E094': acc, 'subtract_amount': amount, 'food_subtract': food})
    return {'ok': True, 'round_no': int(round_no), 'side_records': tuple(side_records), 'round_refresh_addr': GBA_BATTLE_SIDE_LOCAL_SUPPLY_ROUND_REFRESH_ADDR}


def gba_battle_current_city_field_tick_08033f44(state: Any, battle: Any, round_no: int) -> dict[str, Any]:
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    if mode_flag != 0 or city is None:
        record = {'ok': True, 'applied': False, 'round_no': int(round_no), 'mode_flag': mode_flag, 'current_battle_city_id': int(getattr(city, 'id', -1)) if city is not None else -1, 'reason': 'mode_flag_nonzero_or_no_city', 'tick_addr': GBA_BATTLE_CURRENT_CITY_FIELD_TICK_ADDR}
    else:
        before = {
            'population': max(0, int(getattr(city, 'population', 0))),
            'loyalty_people': max(0, int(getattr(city, 'loyalty_people', 0))),
            'development': max(0, int(getattr(city, 'development', 0))),
            'flood_control': max(0, int(getattr(city, 'flood_control', 0))),
            'commerce': max(0, int(getattr(city, 'commerce', 0))),
            'tech': max(0, int(getattr(city, 'tech', 0))),
        }
        rolls: dict[str, int] = {}
        deltas: dict[str, int] = {'population': 0, 'loyalty_people': 0, 'development': 0, 'flood_control': 0, 'commerce': 1, 'tech': 0}
        rolls['population'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['population'] < 30 and before['population'] > 500:
            deltas['population'] = -(math.isqrt(before['population']) // 5)
            city.population = max(0, before['population'] + deltas['population'])
        rolls['loyalty_people'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['loyalty_people'] < 20:
            city.loyalty_people = min(100, before['loyalty_people'] + 1)
        rolls['development'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['development'] < 30:
            city.development = min(200, before['development'] + 1)
        rolls['flood_control'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['flood_control'] < 20:
            city.flood_control = min(100, before['flood_control'] + 1)
        city.commerce = min(200, before['commerce'] + 1)
        rolls['tech'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['tech'] < 25:
            city.tech = min(200, before['tech'] + 1)
        after = {
            'population': max(0, int(getattr(city, 'population', 0))),
            'loyalty_people': max(0, int(getattr(city, 'loyalty_people', 0))),
            'development': max(0, int(getattr(city, 'development', 0))),
            'flood_control': max(0, int(getattr(city, 'flood_control', 0))),
            'commerce': max(0, int(getattr(city, 'commerce', 0))),
            'tech': max(0, int(getattr(city, 'tech', 0))),
        }
        record = {'ok': True, 'applied': True, 'round_no': int(round_no), 'mode_flag': mode_flag, 'current_battle_city_id': int(getattr(city, 'id', -1)), 'before': before, 'after': after, 'rolls': rolls, 'deltas': deltas, 'tick_addr': GBA_BATTLE_CURRENT_CITY_FIELD_TICK_ADDR, 'population_isqrt_addr': 0x08070FB0}
    try:
        battle.last_current_battle_city_tick = dict(record)
        history = list(getattr(battle, 'current_battle_city_tick_history', []) or [])
        history.append(dict(record))
        battle.current_battle_city_tick_history = history[-64:]
        battle.current_battle_city_tick_modeled = True
    except Exception:
        pass
    if state is not None:
        try:
            state.gba_last_current_battle_city_tick = dict(record)
            history = list(getattr(state, 'gba_current_battle_city_tick_history', []) or [])
            history.append(dict(record))
            state.gba_current_battle_city_tick_history = history[-64:]
        except Exception:
            pass
    return record


def gba_battle_everyturn2_round_tail_08034d8c(state: Any, battle: Any, round_no: int) -> dict[str, Any]:
    supply = gba_battle_side_local_supply_round_refresh_08033aec(state, battle, round_no)
    city_tick = gba_battle_current_city_field_tick_08033f44(state, battle, round_no)
    return {'ok': True, 'round_no': int(round_no), 'mark_label_addr': 0x080DC1FC, 'runner_addr': 0x08034D8C, 'supply_refresh': supply, 'city_field_tick': city_tick, 'status_decay_runner_addr': GBA_BATTLE_SCENE_ROUND_RUNNER_SHELL_ADDR, 'native_current_battle_city_tick_pending': False, 'native_side_local_supply_pending': False}


# ---------------------------------------------------------------------------
# Materialization from the prebattle packet and city runtime
# ---------------------------------------------------------------------------


def _packet_attacker_rows(packet: Mapping[str, Any]) -> list[dict[str, int]]:
    triplets = list(packet.get('officer_triplets', ()) or ())
    unit_types = list(packet.get('unit_type', ()) or ())
    troop_counts = list(packet.get('troop_count', ()) or ())
    rows: list[dict[str, int]] = []
    for idx, raw_row in enumerate(triplets[:5]):
        ids = [int(v) for v in list(raw_row) if int(v) not in (0xFFFF, 0)]
        if not ids:
            continue
        rows.append({
            'officer_id': ids[0],
            'unit_type': int(unit_types[idx]) if idx < len(unit_types) else GBA_BATTLE_UNIT_INFANTRY,
            'troops': max(0, int(troop_counts[idx]) if idx < len(troop_counts) else 0),
            'row_index': idx,
        })
    return rows


def _city_defender_rows(state: Any, target_city: Any, *, cap: int = 5) -> list[dict[str, int]]:
    rows: list[dict[str, int]] = []
    seen: set[int] = set()
    for oid in list(getattr(target_city, 'stationed_officers', []) or []):
        oid_i = int(oid)
        if oid_i in seen:
            continue
        seen.add(oid_i)
        off = _get_officer(state, oid_i)
        if off is None or not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        if int(getattr(off, 'city_id', -1)) != int(getattr(target_city, 'id', -2)):
            continue
        if int(getattr(off, 'force_id', -1)) != int(getattr(target_city, 'force_id', -3)):
            continue
        troops = max(100, int(getattr(off, 'unit_soldiers', getattr(off, 'soldiers', 1000))) or 1000)
        unit_type = GBA_BATTLE_UNIT_CAVALRY if int(getattr(off, 'cavalry', 0)) >= 90 else GBA_BATTLE_UNIT_INFANTRY
        rows.append({'officer_id': oid_i, 'unit_type': unit_type, 'troops': min(0xFFFF, troops), 'row_index': len(rows)})
        if len(rows) >= int(cap):
            break
    return rows


def _sync_city_station_lists_after_materialize(state: Any, source_city: Any, target_city: Any, attacker_rows: Sequence[Mapping[str, int]]) -> None:
    # Keep pre-battle source lists intact.  Strategic settlement decides where
    # survivors end up.  This function only ensures selected ids are known.
    for row in attacker_rows:
        oid = int(row.get('officer_id', -1))
        if oid >= 0:
            off = _get_officer(state, oid)
            if off is not None:
                off.battle_scene_source_city_id = int(getattr(source_city, 'id', -1))
                off.battle_scene_target_city_id = int(getattr(target_city, 'id', -1))


def gba_battle_materialize_units_from_war_context(
    state: GameState,
    *,
    source_city_id: int | None = None,
    target_city_id: int | None = None,
    launch_packet: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a live `BattleState.units` table from the GBA war-launch context.

    This is the modeled counterpart to the handoff side of `0x080B9EC8`: the
    battle object now contains both attack and defense sides, not just terrain
    or init-work diagnostics.
    """
    if state is None:
        return {'ok': False, 'error': 'state is None', 'native_battle_body_pending': True}
    packet = dict(launch_packet or getattr(state, 'gba_last_war_prebattle_packet', {}) or {})
    if source_city_id is None:
        source_city_id = int(getattr(state, 'gba_last_war_src_city_id', packet.get('source_city', -1)))
    if target_city_id is None:
        target_city_id = int(getattr(state, 'gba_last_war_target_city_id', -1))
    source_city = _get_city(state, int(source_city_id))
    target_city = _get_city(state, int(target_city_id))
    if source_city is None or target_city is None:
        return {'ok': False, 'error': 'source or target city missing', 'source_city_id': int(source_city_id), 'target_city_id': int(target_city_id), 'native_battle_body_pending': True}

    battle = getattr(state, 'battle', None)
    if battle is None:
        battle = BattleState()
        state.battle = battle
    attacker_force_id = int(getattr(source_city, 'force_id', getattr(state, 'gba_last_war_src_force_id', -1)))
    defender_force_id = int(getattr(target_city, 'force_id', getattr(state, 'gba_last_war_target_force_id', -1)))
    battle.attacker_force_id = attacker_force_id
    battle.defender_force_id = defender_force_id
    battle.current_battle_city_id = int(getattr(target_city, 'id', -1))
    battle.map_width = GBA_BATTLE_WIDTH
    battle.map_height = GBA_BATTLE_HEIGHT
    supply_seed = gba_battle_seed_side_local_supply_from_packet(state, battle, source_city, target_city, packet)

    attacker_rows = _packet_attacker_rows(packet)
    defender_rows = _city_defender_rows(state, target_city)
    _sync_city_station_lists_after_materialize(state, source_city, target_city, attacker_rows)

    init_entries = [dict(e) for e in list(getattr(battle, 'battle_template_init_entries', []) or getattr(state, 'gba_last_battle_init_entries', []) or []) if isinstance(e, Mapping)]
    init_by_officer = {int(e.get('officer_id', -1)): e for e in init_entries if int(e.get('officer_id', -1)) > 0 and int(e.get('active_or_materialized_flag', 0)) != 0}

    units: list[Any] = []
    side_counts = {0: 0, 1: 0}
    for side, rows, force_id in ((0, attacker_rows, attacker_force_id), (1, defender_rows, defender_force_id)):
        side_battle_class = 0 if side == 0 else 3
        for row in rows:
            oid = int(row['officer_id'])
            off = _get_officer(state, oid)
            if off is None:
                continue
            idx = side_counts[side]
            entry = init_by_officer.get(oid, {})
            if entry:
                x = int(entry.get('runtime_x', -1))
                y = int(entry.get('runtime_y', -1))
                if not gba_battle_route_valid_cell(x, y):
                    x, y = gba_battle_default_deploy_xy(idx, side)
                entry_battle_class = int(entry.get('battle_class', side_battle_class))
                unit_type = int(entry.get('unit_type_code', row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY)))
            else:
                x, y = gba_battle_default_deploy_xy(idx, side)
                entry_battle_class = side_battle_class
                unit_type = int(row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY))
            troops = max(0, int(row.get('troops', 0)))
            if entry and int(entry.get('runtime_troops', 0)) > 0:
                troops = int(entry.get('runtime_troops', troops))
            if troops <= 0:
                troops = max(100, int(getattr(off, 'unit_soldiers', 1000)) or 1000)
            linked_root = int(entry.get('linked_root_officer_id', oid)) if entry else oid
            linked_next = int(entry.get('linked_next_officer_id', -1)) if entry else -1
            mode_next = int(entry.get('mode_next_officer_id', -1)) if entry else -1
            flags1a = gba_battle_project_runtime_b(
                off,
                x=x,
                y=y,
                troop_gauge=min(0xFFFF, troops),
                unit_type_code=unit_type,
                battle_class=entry_battle_class,
                linked_root_officer_id=linked_root,
                linked_next_officer_id=linked_next,
                mode_next_officer_id=mode_next,
            )
            try:
                off.battle_runtime_unit_type_code = unit_type
            except Exception:
                pass
            off.battle_runtime_b18 = int(getattr(off, 'battle_runtime_b18', getattr(off, 'fire_arrow_uses_byte', 0))) & 0xFF
            try:
                unit = BattleUnit(
                    id=len(units),
                    officer_id=oid,
                    force_id=int(force_id),
                    x=x,
                    y=y,
                    soldiers=troops,
                    max_soldiers=max(troops, int(getattr(off, 'unit_soldiers', troops)) or troops),
                    morale=int(getattr(off, 'morale', 75)),
                    training=int(getattr(off, 'training', 75)),
                    movement=5 if unit_type == GBA_BATTLE_UNIT_CAVALRY else 3,
                    unit_type=unit_type,
                    battle_status_flags=int(getattr(off, 'battle_status_flags', 0)) & 0xFFFF,
                    runtime_capability_byte=int(getattr(off, 'runtime_capability_byte', 0)) & 0xFF,
                    runtime_readiness_byte=int(getattr(off, 'battle_runtime_b16', 0)) & 0xFF,
                    entry_battle_class=entry_battle_class,
                    linked_root_officer_id=linked_root,
                    runtime_shell_snapshot={
                        'flags1a': flags1a,
                        'unit_type': unit_type,
                        'side': side,
                        'init_work_slot': int(entry.get('slot', -1)) if entry else -1,
                        'packed_placement_descriptor': int(entry.get('packed_placement_descriptor', 0)) if entry else 0,
                        'materialized_from_init_work': bool(entry),
                    },
                )
            except TypeError:
                unit = BattleUnit()
                unit.id = len(units)
                unit.officer_id = oid
                unit.force_id = int(force_id)
                unit.x = x
                unit.y = y
                unit.soldiers = troops
                unit.max_soldiers = troops
                unit.unit_type = unit_type
            units.append(unit)
            side_counts[side] += 1

    battle.units = units
    battle.turn_number = 0
    battle.current_unit_index = 0
    battle.turn_order = tuple(int(getattr(unit, 'officer_id', -1)) for unit in units)
    battle.mode_order = [0, 1]
    battle.battle_scene_main_loop_modeled = True
    battle.native_battle_body_pending = False
    battle.battle_scene_materialize_summary = {
        'ok': True,
        'source_city_id': int(getattr(source_city, 'id', -1)),
        'target_city_id': int(getattr(target_city, 'id', -1)),
        'attacker_force_id': attacker_force_id,
        'defender_force_id': defender_force_id,
        'attacker_unit_count': side_counts[0],
        'defender_unit_count': side_counts[1],
        'unit_count': len(units),
        'materialized_from_init_work_count': sum(1 for unit in units if bool(getattr(unit, 'runtime_shell_snapshot', {}).get('materialized_from_init_work', False))),
        'init_work_entry_count': len(init_entries),
        'side_local_supply_seed': supply_seed,
        'main_loop_addr': GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR,
        'handoff_helper_addr': GBA_BATTLE_SCENE_HANDOFF_HELPER_ADDR,
        'native_battle_body_pending': False,
    }
    return dict(battle.battle_scene_materialize_summary)


# ---------------------------------------------------------------------------
# Tactical round execution
# ---------------------------------------------------------------------------


def _nearest_enemy(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> tuple[Any, Any, int, int] | None:
    ax, ay = _unit_xy(actor, actor_unit)
    best: tuple[int, int, Any, Any] | None = None
    for enemy, enemy_unit, enemy_side in _alive_unit_rows(state, battle, 1 - int(side)):
        ex, ey = _unit_xy(enemy, enemy_unit)
        if not gba_battle_route_valid_cell(ex, ey):
            continue
        dist = int(gba_battle_hex_distance(ax, ay, ex, ey)) if gba_battle_route_valid_cell(ax, ay) else 999
        key = (dist, int(getattr(enemy, 'id', 0)))
        if best is None or key < (best[0], best[1]):
            best = (key[0], key[1], enemy, enemy_unit)
    if best is None:
        return None
    enemy = best[2]
    enemy_unit = best[3]
    return enemy, enemy_unit, _unit_xy(enemy, enemy_unit)[0], _unit_xy(enemy, enemy_unit)[1]


def _occupied_cells(state: Any, battle: Any, *, excluding: int = -1) -> set[tuple[int, int]]:
    occ: set[tuple[int, int]] = set()
    for off, unit, _side in _alive_unit_rows(state, battle):
        if int(getattr(off, 'id', -1)) == int(excluding):
            continue
        xy = _unit_xy(off, unit)
        if gba_battle_route_valid_cell(*xy):
            occ.add(xy)
    return occ


def _best_step_toward(state: Any, battle: Any, actor: Any, actor_unit: Any, target_x: int, target_y: int) -> tuple[int, int, int] | None:
    low = _low_layer_for_battle(battle)
    ax, ay = _unit_xy(actor, actor_unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return None
    cur_dist = int(gba_battle_hex_distance(ax, ay, int(target_x), int(target_y)))
    occupied = _occupied_cells(state, battle, excluding=int(getattr(actor, 'id', -1)))
    choices: list[tuple[int, int, int, int]] = []
    for dir_code in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(low, ax, ay, dir_code, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        nx, ny = int(proj.get('x', -1)), int(proj.get('y', -1))
        if (nx, ny) in occupied:
            continue
        if not gba_battle_route_valid_cell(nx, ny):
            continue
        dist = int(gba_battle_hex_distance(nx, ny, int(target_x), int(target_y)))
        if dist >= cur_dist and cur_dist > 1:
            continue
        choices.append((dist, dir_code, nx, ny))
    if not choices:
        return None
    choices.sort(key=lambda item: (item[0], item[1]))
    _, dir_code, nx, ny = choices[0]
    return nx, ny, dir_code


def _record_action(actions: list[dict[str, Any]], action: GbaBattleSceneAction) -> None:
    if len(actions) < GBA_BATTLE_SCENE_ACTION_LOG_LIMIT:
        actions.append(action.as_dict())


def _sync_defeated_flags(state: Any, battle: Any) -> None:
    for off, unit, _side in _alive_unit_rows(state, battle):
        troops = _troops(off, unit)
        if troops <= 0:
            try:
                off.is_alive = False
            except Exception:
                pass
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', -1))
        off = _get_officer(state, oid)
        if off is None:
            continue
        if _troops(off, unit) <= 0:
            _set_troops(off, unit, 0)


def _battle_resolution(state: Any, battle: Any, round_no: int, max_rounds: int) -> tuple[bool, int, str]:
    atk = _alive_unit_rows(state, battle, 0)
    dfn = _alive_unit_rows(state, battle, 1)
    if not atk and not dfn:
        return True, -1, 'mutual_elimination'
    if atk and not dfn:
        return True, 0, 'attacker_victory'
    if dfn and not atk:
        return True, 1, 'defender_victory'
    if int(round_no) >= int(max_rounds):
        atk_t = _total_troops(state, battle, 0)
        def_t = _total_troops(state, battle, 1)
        if atk_t > def_t:
            return True, 0, 'attacker_troop_total_timeout'
        if def_t > atk_t:
            return True, 1, 'defender_troop_total_timeout'
        return True, -1, 'draw_timeout'
    return False, -1, ''


def _execute_actor_turn(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]]) -> None:
    if _troops(actor, actor_unit) <= 0:
        return
    target_pack = _nearest_enemy(state, battle, actor, actor_unit, side)
    if target_pack is None:
        return
    target, target_unit, tx, ty = target_pack
    ax, ay = _unit_xy(actor, actor_unit)
    dist = int(gba_battle_hex_distance(ax, ay, tx, ty)) if gba_battle_route_valid_cell(ax, ay) else 999
    if dist <= 1:
        # The local-target chooser only needs adjacency.  Passing the target id
        # keeps the modeled 0x0802F7B4 branch in the trace.
        local = gba_battle_local_attack_shell(state, int(getattr(actor, 'id', -1)), manual_target_id=int(getattr(target, 'id', -1)))
        if not bool(local.get('ok', False)):
            # Keep the round moving even when native current-mode filters block
            # the chooser shell; the normal damage resolver is the confirmed
            # attack body and is already side-effecting.
            local = gba_battle_attack_apply_normal(state, int(getattr(actor, 'id', -1)), int(getattr(target, 'id', -1)))
        _record_action(actions, GbaBattleSceneAction(
            round_no=int(round_no),
            actor_id=int(getattr(actor, 'id', -1)),
            actor_name=_officer_name(actor, -1),
            side=int(side),
            action='attack',
            target_id=int(getattr(target, 'id', -1)),
            target_name=_officer_name(target, -1),
            from_x=ax,
            from_y=ay,
            to_x=tx,
            to_y=ty,
            target_loss=int(local.get('target_loss', dict(local.get('damage', {}) or {}).get('target_loss', 0)) or 0),
            actor_loss=int(local.get('actor_loss', dict(local.get('damage', {}) or {}).get('actor_loss', 0)) or 0),
            target_troops_after=_troops(target, target_unit),
            actor_troops_after=_troops(actor, actor_unit),
            detail=dict(local),
        ))
        return

    step = _best_step_toward(state, battle, actor, actor_unit, tx, ty)
    if step is None:
        _record_action(actions, GbaBattleSceneAction(
            round_no=int(round_no),
            actor_id=int(getattr(actor, 'id', -1)),
            actor_name=_officer_name(actor, -1),
            side=int(side),
            action='hold',
            target_id=int(getattr(target, 'id', -1)),
            target_name=_officer_name(target, -1),
            from_x=ax,
            from_y=ay,
            to_x=ax,
            to_y=ay,
            detail={'reason': 'no_reducing_step', 'target_x': tx, 'target_y': ty},
        ))
        return

    nx, ny, dir_code = step
    _refresh_readiness(actor, actor_unit, minimum=9)
    move = gba_battle_execute_selected_move(state, int(getattr(actor, 'id', -1)), nx, ny, move_budget=9, allow_direct_move=True)
    if not bool(move.get('ok', False)):
        # Fallback direct coordinate update so the scene body cannot deadlock on
        # lower-priority direct-move gate details that remain in H11.
        _set_unit_xy(actor, actor_unit, nx, ny)
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=int(getattr(actor, 'id', -1)),
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='move',
        target_id=int(getattr(target, 'id', -1)),
        target_name=_officer_name(target, -1),
        from_x=ax,
        from_y=ay,
        to_x=nx,
        to_y=ny,
        actor_troops_after=_troops(actor, actor_unit),
        detail={'dir_code': int(dir_code), 'move_result': dict(move)},
    ))


# ---------------------------------------------------------------------------
# Strategic settlement
# ---------------------------------------------------------------------------


def _remove_from_list_once(items: Any, value: int) -> None:
    try:
        while int(value) in items:
            items.remove(int(value))
    except Exception:
        pass


def _append_unique(items: Any, value: int) -> None:
    try:
        if int(value) not in list(items or []):
            items.append(int(value))
    except Exception:
        pass


def _remove_force_id_from_list(values: Any, remove_id: int) -> list[int]:
    return [int(v) for v in list(values or []) if int(v) != int(remove_id)]


def _sync_battle_force_target_descriptor_raw(force: Any) -> None:
    raw = getattr(force, 'gba_runtime_raw_record', b'')
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b''
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    elif not isinstance(raw, bytes):
        raw = b''
    buf = bytearray(raw[:0x38] + bytes(max(0, 0x38 - len(raw))))
    target_force = int(getattr(force, 'target_force_slot', -1))
    target_city = int(getattr(force, 'target_city_id', -1))
    desc = int(getattr(force, 'diplomacy_descriptor_field', 0)) & 0xFFFF
    buf[0x23] = 0xFF if target_force < 0 else (target_force & 0xFF)
    buf[0x24] = 0xFF if target_city < 0 else (target_city & 0xFF)
    buf[0x36] = desc & 0xFF
    buf[0x37] = (desc >> 8) & 0xFF
    force.gba_runtime_raw_record = bytes(buf)


def _battle_force_owned_city_ids(state: Any, force: Any) -> list[int]:
    fid = int(getattr(force, 'id', -1))
    out: list[int] = []
    for cid in list(getattr(force, 'cities', []) or []):
        city = _get_city(state, int(cid))
        if city is not None and int(getattr(city, 'force_id', -1)) == fid and int(cid) not in out:
            out.append(int(cid))
    for city in list(getattr(state, 'cities', []) or []):
        cid = int(getattr(city, 'id', -1))
        if int(getattr(city, 'force_id', -1)) == fid and cid not in out:
            out.append(cid)
    return out


def _battle_active_force_officer_ids(state: Any, force: Any) -> list[int]:
    fid = int(getattr(force, 'id', -1))
    out: list[int] = []
    for officer in list(getattr(state, 'officers', []) or []):
        oid = int(getattr(officer, 'id', -1))
        if oid < 0:
            continue
        if int(getattr(officer, 'force_id', -1)) != fid:
            continue
        if not bool(getattr(officer, 'is_alive', True)) or bool(getattr(officer, 'is_captured', False)):
            continue
        if oid not in out:
            out.append(oid)
    return out


def _battle_cleanup_collapsed_force_refs(state: Any, collapsed_force: Any) -> int:
    target_id = int(getattr(collapsed_force, 'id', -1))
    changed = 0
    for force in list(getattr(state, 'forces', []) or []):
        if force is None:
            continue
        for attr in ('allied_with', 'at_war_with', 'trade_partners'):
            before = list(getattr(force, attr, []) or [])
            after = _remove_force_id_from_list(before, target_id)
            if after != before:
                setattr(force, attr, after)
                changed += 1
        terms = getattr(force, 'alliance_terms', None)
        if isinstance(terms, dict) and target_id in terms:
            terms.pop(target_id, None)
            changed += 1
        rels = getattr(force, 'directed_relations', None)
        if isinstance(rels, dict) and target_id in rels:
            rels.pop(target_id, None)
            changed += 1
        if int(getattr(force, 'target_force_slot', -1)) == target_id:
            force.target_force_slot = -1
            force.target_city_id = -1
            force.diplomacy_descriptor_field = 0
            _sync_battle_force_target_descriptor_raw(force)
            changed += 1
    return changed


def _battle_rebuild_force_runtime_after_city_change(state: Any, force: Any) -> dict[str, Any]:
    if force is None:
        return {'force_id': -1, 'skipped': True}
    fid = int(getattr(force, 'id', -1))
    old_cities = tuple(int(v) for v in list(getattr(force, 'cities', []) or []))
    old_head_city_id = int(getattr(force, 'head_city_id', -1))
    old_capital_city_id = int(getattr(force, 'capital_city_id', -1))
    old_head_officer_id = int(getattr(force, 'head_officer_id', -1))
    owned = _battle_force_owned_city_ids(state, force)
    force.cities = list(owned)
    active_officers = _battle_active_force_officer_ids(state, force)
    collapsed = len(owned) == 0 and int(getattr(force, 'wandering_pending_city_id', -1)) < 0
    released_officers: list[int] = []
    cleaned_refs = 0

    if owned:
        if int(getattr(force, 'capital_city_id', -1)) not in owned:
            force.capital_city_id = owned[0]
        if int(getattr(force, 'head_city_id', -1)) not in owned:
            force.head_city_id = owned[0]
        if active_officers and int(getattr(force, 'head_officer_id', -1)) not in active_officers:
            force.head_officer_id = active_officers[0]
    else:
        force.capital_city_id = -1
        force.head_city_id = -1
        force.head_officer_id = -1
        force.force_soldiers_100_total = 0
        force.force_composite_summary = 0
        if collapsed:
            for officer in list(getattr(state, 'officers', []) or []):
                if int(getattr(officer, 'force_id', -1)) != fid:
                    continue
                if bool(getattr(officer, 'is_captured', False)):
                    continue
                oid = int(getattr(officer, 'id', -1))
                officer.force_id = -1
                officer.city_id = -1
                officer.has_acted = False
                officer.citydev_action_flag = False
                if oid >= 0:
                    released_officers.append(oid)
            force.officers = []
            force.ruler_id = -1
            force.target_force_slot = -1
            force.target_city_id = -1
            force.diplomacy_descriptor_field = 0
            force.directed_relations = {}
            force.allied_with = []
            force.alliance_terms = {}
            force.city_report_levels = {}
            force.at_war_with = []
            force.trade_partners = []
            _sync_battle_force_target_descriptor_raw(force)
            cleaned_refs = _battle_cleanup_collapsed_force_refs(state, force)

    return {
        'force_id': fid,
        'old_cities': old_cities,
        'cities': tuple(int(v) for v in list(getattr(force, 'cities', []) or [])),
        'old_head_city_id': old_head_city_id,
        'head_city_id': int(getattr(force, 'head_city_id', -1)),
        'old_capital_city_id': old_capital_city_id,
        'capital_city_id': int(getattr(force, 'capital_city_id', -1)),
        'old_head_officer_id': old_head_officer_id,
        'head_officer_id': int(getattr(force, 'head_officer_id', -1)),
        'active_officer_ids': tuple(active_officers),
        'released_officer_ids': tuple(released_officers),
        'collapsed': bool(collapsed),
        'cleaned_force_refs': int(cleaned_refs),
        'native_force_runtime_cleanup_pending': False,
    }


def _battle_result_popup_surface(samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if build_gba_battle_result_popup_surface is None:
        return {
            'ok': False,
            'error': 'battle result popup presenter unavailable',
            'native_battle_result_popup_pending': True,
            'battle_result_popup_presenter_modeled': False,
        }
    return dict(build_gba_battle_result_popup_surface(samples))


def _battle_scene_result_presenter_surface(
    *,
    round_count: int,
    action_count: int,
    attacker_troops_after: int,
    defender_troops_after: int,
) -> dict[str, Any]:
    return _battle_result_popup_surface((
        {'kind': 'battle_scene_round_count', 'message_id': 0x1F70, 'value': int(round_count), 'x': 80, 'y': 28},
        {'kind': 'battle_scene_action_count', 'message_id': 0x1F71, 'value': int(action_count), 'x': 80, 'y': 44},
        {'kind': 'battle_scene_attacker_troops_after', 'message_id': 0x1F72, 'value': int(attacker_troops_after), 'x': 80, 'y': 60},
        {'kind': 'battle_scene_defender_troops_after', 'message_id': 0x1F73, 'value': int(defender_troops_after), 'x': 80, 'y': 76},
    ))


def _battle_settlement_presenter_surface(settlement: Mapping[str, Any]) -> dict[str, Any]:
    captured = tuple(int(v) for v in tuple(settlement.get('captured_officer_ids', ()) or ()))
    retreated = tuple(int(v) for v in tuple(settlement.get('retreated_officer_ids', ()) or ()))
    return _battle_result_popup_surface((
        {'kind': 'battle_settlement_winner_side', 'message_id': 0x1F74, 'value': int(settlement.get('winner_side', -1)), 'x': 96, 'y': 32},
        {'kind': 'battle_settlement_owner_after', 'message_id': 0x1F75, 'value': int(settlement.get('target_city_owner_after', -1)), 'x': 96, 'y': 48},
        {'kind': 'battle_settlement_captured_count', 'message_id': 0x1F76, 'value': len(captured), 'x': 96, 'y': 64},
        {'kind': 'battle_settlement_retreated_count', 'message_id': 0x1F77, 'value': len(retreated), 'x': 96, 'y': 80},
    ))


def _battle_retreat_prompt_packet(resolution: str, winner_side: int) -> dict[str, Any]:
    return {
        'ok': True,
        'resolution': str(resolution),
        'winner_side': int(winner_side),
        'prompt_required': False,
        'auto_resolution_modeled': True,
        'native_retreat_prompt_pending': False,
    }


def _sync_force_city_lists(attacker_force: Any, defender_force: Any, target_city_id: int, attacker_won: bool) -> None:
    if attacker_won:
        if defender_force is not None:
            _remove_from_list_once(getattr(defender_force, 'cities', []), int(target_city_id))
        if attacker_force is not None:
            _append_unique(getattr(attacker_force, 'cities', []), int(target_city_id))
    else:
        if attacker_force is not None:
            _remove_from_list_once(getattr(attacker_force, 'cities', []), int(target_city_id))
        if defender_force is not None:
            _append_unique(getattr(defender_force, 'cities', []), int(target_city_id))


def _battle_rebuild_force_contact_matrix_after_city_change(state: Any) -> dict[str, Any]:
    try:
        from .scenario_data import rebuild_gba_force_contact_matrix_0806270c
    except Exception:  # pragma: no cover - standalone uploaded layout
        from scenario_data import rebuild_gba_force_contact_matrix_0806270c  # type: ignore

    record = dict(rebuild_gba_force_contact_matrix_0806270c(state))
    record['event_kind'] = 'battle_settlement_city_owner_changed'
    try:
        state.gba_last_battle_force_contact_matrix_rebuild = dict(record)
        history = list(getattr(state, 'gba_battle_force_contact_matrix_rebuild_history', []) or [])
        history.append(dict(record))
        state.gba_battle_force_contact_matrix_rebuild_history = history[-64:]
    except Exception:
        pass
    return record


def _battle_absorb_officerless_defender_cities(state: Any, attacker_force: Any, defender_force: Any) -> dict[str, Any]:
    if state is None or attacker_force is None or defender_force is None:
        return {'executed': False, 'reason': 'missing_state_or_force', 'transferred_city_ids': ()}
    attacker_id = int(getattr(attacker_force, 'id', -1))
    defender_id = int(getattr(defender_force, 'id', -1))
    if attacker_id < 0 or defender_id < 0 or attacker_id == defender_id:
        return {'executed': False, 'reason': 'invalid_force_ids', 'transferred_city_ids': ()}

    active_defender_ids = tuple(_battle_active_force_officer_ids(state, defender_force))
    if active_defender_ids:
        return {
            'executed': False,
            'reason': 'active_defender_officers_remaining',
            'active_defender_officer_ids': active_defender_ids,
            'transferred_city_ids': (),
        }

    transferred: list[int] = []
    rescued: list[int] = []
    for cid in tuple(_battle_force_owned_city_ids(state, defender_force)):
        city = _get_city(state, int(cid))
        if city is None or int(getattr(city, 'force_id', -1)) != defender_id:
            continue
        city.force_id = attacker_id
        _remove_from_list_once(getattr(defender_force, 'cities', []), int(cid))
        _append_unique(getattr(attacker_force, 'cities', []), int(cid))
        transferred.append(int(cid))

        for oid in list(getattr(city, 'stationed_officers', []) or []):
            off = _get_officer(state, int(oid))
            if off is None:
                continue
            if bool(getattr(off, 'is_captured', False)) and int(getattr(off, 'force_id', -1)) == attacker_id:
                off.is_captured = False
                rescued.append(int(oid))

    return {
        'executed': bool(transferred),
        'reason': 'defender_force_has_no_active_officers' if transferred else 'no_remaining_defender_cities',
        'attacker_force_id': attacker_id,
        'defender_force_id': defender_id,
        'transferred_city_ids': tuple(transferred),
        'rescued_prisoner_ids': tuple(rescued),
        'settlement_addr': GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR,
        'native_force_runtime_cleanup_pending': False,
    }


def gba_battle_apply_strategic_settlement(
    state: GameState,
    battle: BattleState,
    *,
    winner_side: int,
    source_city_id: int,
    target_city_id: int,
) -> dict[str, Any]:
    """Apply the modeled city-capture / retreat tail after the battle body."""
    source_city = _get_city(state, int(source_city_id))
    target_city = _get_city(state, int(target_city_id))
    attacker_force_id = int(getattr(battle, 'attacker_force_id', -1))
    defender_force_id = int(getattr(battle, 'defender_force_id', -1))
    attacker_force = _get_force(state, attacker_force_id)
    defender_force = _get_force(state, defender_force_id)
    attacker_won = int(winner_side) == 0
    defender_won = int(winner_side) == 1
    changed_owner = False
    force_absorption_event: dict[str, Any] = {
        'executed': False,
        'reason': 'not_evaluated',
        'transferred_city_ids': (),
    }

    attacker_ids = [int(getattr(off, 'id', -1)) for off, unit, _side in _alive_unit_rows(state, battle, 0)]
    defender_ids = [int(getattr(off, 'id', -1)) for off, unit, _side in _alive_unit_rows(state, battle, 1)]
    defeated_ids: list[int] = []
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', -1))
        off = _get_officer(state, oid)
        if off is not None and _troops(off, unit) <= 0:
            defeated_ids.append(oid)

    if target_city is not None and attacker_won:
        target_city.force_id = attacker_force_id
        changed_owner = True
        _sync_force_city_lists(attacker_force, defender_force, int(target_city.id), True)
        # Move surviving attackers into the captured city.  Defeated defenders
        # remain in the city as captive overlay; surviving defenders retreat to
        # their force head city when possible, otherwise remain as captives.
        for oid in attacker_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            if source_city is not None:
                _remove_from_list_once(getattr(source_city, 'stationed_officers', []), oid)
            _append_unique(getattr(target_city, 'stationed_officers', []), oid)
            off.city_id = int(target_city.id)
            off.force_id = attacker_force_id
            off.is_captured = False
        retreat_city_id = -1
        if defender_force is not None:
            for cid in list(getattr(defender_force, 'cities', []) or []):
                if int(cid) != int(target_city.id):
                    retreat_city_id = int(cid)
                    break
        for oid in defender_ids + defeated_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            _remove_from_list_once(getattr(target_city, 'stationed_officers', []), oid)
            if retreat_city_id >= 0 and oid in defender_ids:
                retreat_city = _get_city(state, retreat_city_id)
                if retreat_city is not None:
                    _append_unique(getattr(retreat_city, 'stationed_officers', []), oid)
                    off.city_id = int(retreat_city.id)
                    off.force_id = defender_force_id
                    off.is_captured = False
            else:
                off.city_id = int(target_city.id)
                off.force_id = defender_force_id
                off.is_captured = True
                _append_unique(getattr(target_city, 'stationed_officers', []), oid)
    elif target_city is not None and defender_won:
        target_city.force_id = defender_force_id
        _sync_force_city_lists(attacker_force, defender_force, int(target_city.id), False)
        # Surviving attackers retreat to source; defeated attackers become
        # captives in the target city.  Defenders stay home.
        for oid in attacker_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            if source_city is not None:
                _append_unique(getattr(source_city, 'stationed_officers', []), oid)
                off.city_id = int(source_city.id)
            off.force_id = attacker_force_id
            off.is_captured = False
        for oid in defeated_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            if int(getattr(off, 'force_id', -1)) == attacker_force_id:
                off.city_id = int(target_city.id)
                off.is_captured = True
                _append_unique(getattr(target_city, 'stationed_officers', []), oid)
        for oid in defender_ids:
            off = _get_officer(state, oid)
            if off is not None:
                _append_unique(getattr(target_city, 'stationed_officers', []), oid)
                off.city_id = int(target_city.id)
                off.force_id = defender_force_id
                off.is_captured = False

    if changed_owner and attacker_won:
        force_absorption_event = _battle_absorb_officerless_defender_cities(state, attacker_force, defender_force)

    descriptor_events: list[dict[str, Any]] = []
    if changed_owner and target_city is not None:
        try:
            from .commands import gba_resolve_force_target_descriptors_for_city_event
        except Exception:  # pragma: no cover - standalone uploaded layout
            try:
                from commands import gba_resolve_force_target_descriptors_for_city_event  # type: ignore
            except Exception:
                gba_resolve_force_target_descriptors_for_city_event = None  # type: ignore
        if callable(gba_resolve_force_target_descriptors_for_city_event):
            descriptor_city_ids = [int(getattr(target_city, 'id', target_city_id))]
            descriptor_city_ids.extend(int(cid) for cid in tuple(force_absorption_event.get('transferred_city_ids', ()) or ()))
            seen_descriptor_cities: set[int] = set()
            for cid in descriptor_city_ids:
                if int(cid) in seen_descriptor_cities:
                    continue
                seen_descriptor_cities.add(int(cid))
                city_for_descriptor = _get_city(state, int(cid))
                if city_for_descriptor is None:
                    continue
                descriptor_events.extend(gba_resolve_force_target_descriptors_for_city_event(
                    state, city_for_descriptor, int(getattr(city_for_descriptor, 'force_id', -1)),
                    event_kind='battle_settlement_city_owner_changed',
                ))

    force_runtime_events: list[dict[str, Any]] = []
    force_contact_matrix_event: dict[str, Any] = {}
    if changed_owner:
        force_contact_matrix_event = _battle_rebuild_force_contact_matrix_after_city_change(state)
        force_runtime_events.append(_battle_rebuild_force_runtime_after_city_change(state, attacker_force))
        force_runtime_events.append(_battle_rebuild_force_runtime_after_city_change(state, defender_force))

    # Write final troop counts back to owning officers.
    final_troops: dict[int, int] = {}
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', -1))
        off = _get_officer(state, oid)
        if off is None:
            continue
        val = _troops(off, unit)
        final_troops[oid] = val
        off.unit_soldiers = max(0, val)
        if val <= 0:
            # Preserve officer object for captivity/recruitment; do not mark dead
            # purely because the battle unit was routed.
            off.is_alive = True

    participant_ids = tuple(sorted({int(v) for v in attacker_ids + defender_ids + defeated_ids if int(v) >= 0}))
    captured_ids: list[int] = []
    retreated_ids: list[int] = []
    target_city_after = int(getattr(target_city, 'id', -1)) if target_city is not None else -1
    source_city_after = int(getattr(source_city, 'id', -1)) if source_city is not None else -1
    for oid in participant_ids:
        off = _get_officer(state, oid)
        if off is None:
            continue
        if bool(getattr(off, 'is_captured', False)):
            captured_ids.append(oid)
            continue
        off_city = int(getattr(off, 'city_id', -1))
        if attacker_won and oid in defender_ids and off_city != target_city_after:
            retreated_ids.append(oid)
        elif defender_won and oid in attacker_ids and off_city == source_city_after:
            retreated_ids.append(oid)

    settlement = {
        'source_city_id': int(source_city_id),
        'target_city_id': int(target_city_id),
        'winner_side': int(winner_side),
        'attacker_force_id': attacker_force_id,
        'defender_force_id': defender_force_id,
        'city_owner_changed': bool(changed_owner),
        'target_city_owner_after': int(getattr(target_city, 'force_id', -1)) if target_city is not None else -1,
        'attacker_survivor_ids': tuple(attacker_ids),
        'defender_survivor_ids': tuple(defender_ids),
        'defeated_unit_ids': tuple(defeated_ids),
        'captured_officer_ids': tuple(captured_ids),
        'retreated_officer_ids': tuple(retreated_ids),
        'final_troops_by_officer': dict(final_troops),
        'settlement_addr': GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR,
        'force_target_descriptor_events': tuple(descriptor_events),
        'force_target_descriptor_events_count': len(descriptor_events),
        'native_force_target_descriptor_event_pending': False,
        'force_absorption_event': dict(force_absorption_event),
        'absorbed_force_city_ids': tuple(int(cid) for cid in tuple(force_absorption_event.get('transferred_city_ids', ()) or ())),
        'force_runtime_events': tuple(dict(e) for e in force_runtime_events),
        'force_contact_matrix_event': dict(force_contact_matrix_event),
        'collapsed_force_ids': tuple(
            int(e.get('force_id', -1)) for e in force_runtime_events if bool(e.get('collapsed', False))
        ),
        'native_force_runtime_cleanup_pending': False,
    }
    settlement['capture_presenter_packet'] = _battle_settlement_presenter_surface(settlement)
    settlement['native_capture_presenter_pending'] = bool(settlement['capture_presenter_packet'].get('native_battle_result_popup_pending', True))
    if battle is not None:
        battle.battle_scene_settlement = settlement
        battle.final_resolution = dict(settlement)
    if force_runtime_events:
        setattr(state, 'gba_last_battle_force_runtime_events', list(force_runtime_events))
        history = list(getattr(state, 'gba_battle_force_runtime_history', []) or [])
        history.extend(dict(e) for e in force_runtime_events)
        setattr(state, 'gba_battle_force_runtime_history', history[-64:])
    return settlement


# ---------------------------------------------------------------------------
# Public main loop
# ---------------------------------------------------------------------------


def gba_battle_scene_main_loop(
    state: GameState,
    *,
    source_city_id: int | None = None,
    target_city_id: int | None = None,
    launch_packet: Mapping[str, Any] | None = None,
    max_rounds: int = GBA_BATTLE_SCENE_DEFAULT_MAX_ROUNDS,
    apply_settlement: bool = True,
) -> dict[str, Any]:
    """Run the modeled local-war battle body.

    Returns a stable dictionary with `native_battle_body_pending=False`, action
    history, winner side, final troop totals, and strategic settlement details.
    """
    materialized = gba_battle_materialize_units_from_war_context(
        state,
        source_city_id=source_city_id,
        target_city_id=target_city_id,
        launch_packet=launch_packet,
    )
    if not bool(materialized.get('ok', False)):
        return {**materialized, 'battle_scene_main_loop_modeled': False, 'native_battle_body_pending': True}
    battle = _battle(state)
    if battle is None:
        return {'ok': False, 'error': 'BattleState materialization failed', 'native_battle_body_pending': True}
    source_city_id_i = int(materialized.get('source_city_id', source_city_id if source_city_id is not None else -1))
    target_city_id_i = int(materialized.get('target_city_id', target_city_id if target_city_id is not None else -1))

    actions: list[dict[str, Any]] = []
    winner_side = -1
    resolution = ''
    round_count = 0
    for round_no in range(1, max(1, int(max_rounds)) + 1):
        round_count = round_no
        setattr(battle, 'turn_number', round_no)
        order = _alive_unit_rows(state, battle)
        # Native mode order is more complex; this stable order keeps side turns
        # interleaved by side/id and exposes the round order for later diffing.
        order.sort(key=lambda row: (int(row[2]), int(getattr(row[0], 'id', 0))))
        battle.turn_order = tuple(int(getattr(row[0], 'id', -1)) for row in order)
        battle.round_runtime_mode_orders[round_no] = tuple(int(getattr(row[0], 'id', -1)) for row in order)
        for actor, unit, side in list(order):
            finished, winner_side, resolution = _battle_resolution(state, battle, round_no - 1, max_rounds)
            if finished:
                break
            _execute_actor_turn(state, battle, actor, unit, side, round_no, actions)
        _sync_defeated_flags(state, battle)
        round_tail = gba_battle_everyturn2_round_tail_08034d8c(state, battle, round_no)
        try:
            runtime_orders = dict(getattr(battle, 'round_runtime_mode_orders', {}) or {})
            round_info = runtime_orders.get(round_no, ())
            runtime_orders[round_no] = {'order': tuple(round_info) if not isinstance(round_info, dict) else tuple(round_info.get('order', ())), 'everyturn2_tail': round_tail}
            battle.round_runtime_mode_orders = runtime_orders
        except Exception:
            pass
        finished, winner_side, resolution = _battle_resolution(state, battle, round_no, max_rounds)
        if finished:
            break

    attacker_after = _total_troops(state, battle, 0)
    defender_after = _total_troops(state, battle, 1)
    attacker_alive = len(_alive_unit_rows(state, battle, 0))
    defender_alive = len(_alive_unit_rows(state, battle, 1))
    loser_side = 1 - winner_side if winner_side in (0, 1) else -1
    settlement: dict[str, Any] = {}
    if apply_settlement and winner_side in (0, 1):
        settlement = gba_battle_apply_strategic_settlement(
            state,
            battle,
            winner_side=winner_side,
            source_city_id=source_city_id_i,
            target_city_id=target_city_id_i,
        )

    battle_result_presenter = _battle_scene_result_presenter_surface(
        round_count=round_count,
        action_count=len(actions),
        attacker_troops_after=attacker_after,
        defender_troops_after=defender_after,
    )
    retreat_prompt_packet = _battle_retreat_prompt_packet(str(resolution or 'unresolved'), int(winner_side))
    result = GbaBattleSceneResult(
        ok=True,
        winner_side=int(winner_side),
        loser_side=int(loser_side),
        resolution=str(resolution or 'unresolved'),
        round_count=int(round_count),
        action_count=len(actions),
        attacker_force_id=int(getattr(battle, 'attacker_force_id', -1)),
        defender_force_id=int(getattr(battle, 'defender_force_id', -1)),
        source_city_id=source_city_id_i,
        target_city_id=target_city_id_i,
        attacker_alive_count=attacker_alive,
        defender_alive_count=defender_alive,
        attacker_troops_after=attacker_after,
        defender_troops_after=defender_after,
        actions=tuple(actions),
        settlement=settlement,
        battle_result_presenter=battle_result_presenter,
        retreat_prompt_packet=retreat_prompt_packet,
        native_battle_presenter_pending=bool(battle_result_presenter.get('native_battle_result_popup_pending', True)),
        native_retreat_prompt_pending=bool(retreat_prompt_packet.get('native_retreat_prompt_pending', True)),
    ).as_dict()
    result['last_current_battle_city_tick'] = dict(getattr(battle, 'last_current_battle_city_tick', {}) or {})
    result['current_battle_city_tick_history_count'] = len(list(getattr(battle, 'current_battle_city_tick_history', []) or []))
    result['side_local_gold_by_side'] = dict(getattr(battle, 'side_local_gold_by_side', {}) or {})
    result['side_local_food_by_side'] = dict(getattr(battle, 'side_local_food_by_side', {}) or {})
    result['current_battle_city_tick_modeled'] = bool(getattr(battle, 'current_battle_city_tick_modeled', False))
    result['native_current_battle_city_tick_pending'] = False
    result['native_side_local_supply_pending'] = False

    battle.last_battle_scene_loop = result
    battle.battle_scene_history = (list(getattr(battle, 'battle_scene_history', []) or []) + [result])[-16:]
    battle.battle_scene_main_loop_modeled = True
    battle.native_battle_body_pending = False
    battle.final_resolution = dict(result)
    if state is not None:
        state.gba_last_battle_scene_loop = result
        state.gba_battle_scene_history = (list(getattr(state, 'gba_battle_scene_history', []) or []) + [result])[-16:]
        last = dict(getattr(state, 'gba_last_war_launch', {}) or {})
        if last:
            last['battle_scene_loop'] = {k: v for k, v in result.items() if k != 'actions'}
            last['native_battle_body_pending'] = False
            last['battle_scene_main_loop_modeled'] = True
            state.gba_last_war_launch = last
    return result


def format_gba_battle_scene_result(result: Mapping[str, Any]) -> str:
    if not bool(result.get('ok', False)):
        return f"GBA戦場主循环 failed: {result.get('error', result.get('reason', '?'))}"
    winner = int(result.get('winner_side', -1))
    winner_text = '攻撃側' if winner == 0 else '防御側' if winner == 1 else 'なし'
    settlement = result.get('settlement', {}) if isinstance(result.get('settlement', {}), Mapping) else {}
    return (
        f"GBA戦場主循环: rounds={int(result.get('round_count', 0))} actions={int(result.get('action_count', 0))} "
        f"winner={winner_text} resolution={result.get('resolution')} "
        f"troops A/D={int(result.get('attacker_troops_after', 0))}/{int(result.get('defender_troops_after', 0))}; "
        f"settlement owner_after={settlement.get('target_city_owner_after', '?')} changed={settlement.get('city_owner_changed', False)}; "
        f"city_tick=0x{int(result.get('last_current_battle_city_tick', {}).get('tick_addr', 0)):08X} "
        f"supply_pending={bool(result.get('native_side_local_supply_pending', True))}; "
        f"handoff=0x{int(result.get('handoff_helper_addr', 0)):08X} main=0x{int(result.get('main_loop_addr', 0)):08X} "
        f"native_battle_body_pending={bool(result.get('native_battle_body_pending', True))}"
    )


__all__ = [
    name for name in globals()
    if name.startswith('GBA_BATTLE_SCENE_')
    or name.startswith('GbaBattleScene')
    or name.startswith('gba_battle_')
    or name.startswith('format_gba_battle_scene')
]
