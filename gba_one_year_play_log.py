"""Run a real-scenario one-year play session and save a detailed log."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import argparse
import json
import os
import subprocess
import sys

try:
    from . import gba_playthrough_regression as _play_reg
except Exception:
    import gba_playthrough_regression as _play_reg  # type: ignore


ONE_YEAR_PLAY_LOG_VERSION = 1
ONE_YEAR_PLAY_LOG_STAGE_NAME = "gba_real_scenario_one_year_play_log_v1"
ONE_YEAR_PLAY_LOG_DEFAULT_PATH = "play_logs/gba_one_year_play_log.json"
ONE_YEAR_PLAY_LOG_CHILD_ENV = "GBA_ONE_YEAR_PLAY_LOG_CHILD"


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, memoryview):
        return {"__bytes__": value.tobytes().hex()}
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if hasattr(value, "as_dict") and callable(getattr(value, "as_dict")):
        return _json_safe(value.as_dict())
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


_SETUP_PREFIX = _play_reg._PLAYTHROUGH_CHILD.split("S = importlib.import_module", 1)[0]

_ONE_YEAR_CHILD = _SETUP_PREFIX + r'''
import os
S = importlib.import_module(f'{PKG}.data.structures')
C = importlib.import_module(f'{PKG}.game.commands')
N = importlib.import_module(f'{PKG}.data.normalize')
SNAP = importlib.import_module(f'{PKG}.data.gba_snapshot')
TM = importlib.import_module(f'{PKG}.game.turn_manager')
RUNTIME = importlib.import_module(f'{PKG}.data.gba_runtime')
BATTLE_ROM = importlib.import_module(f'{PKG}.data.gba_battle_rom')
RNG = sys.modules[f'{PKG}.data.rom_rng'].rng
sys.modules.pop(f'{PKG}.data.scenario_data', None)
SCENARIO = importlib.import_module(f'{PKG}.data.scenario_data')

if os.environ.get('GBA_ONE_YEAR_PLAY_LOG_FORBID_ROM') == '1':
    def _forbid_rom_load(*_args, **_kwargs):
        raise AssertionError('one-year play log attempted ROM load while extracted assets were required')
    for module_obj, attr_name in (
        (RUNTIME, 'load_gba_rom_bytes'),
        (BATTLE_ROM, 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_runtime', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_profile', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_force_runtime', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_runtime_codec', None), 'load_gba_rom'),
    ):
        if module_obj is not None and hasattr(module_obj, attr_name):
            setattr(module_obj, attr_name, _forbid_rom_load)

scenario_id = int(sys.argv[2])
player_force_id = int(sys.argv[3])
month_count = int(sys.argv[4])
if hasattr(RNG, 'set_seed32'):
    RNG.set_seed32(0x1A2B3C4D)
if hasattr(RNG, 'index'):
    RNG.index = 0
if hasattr(RNG, 'calls'):
    RNG.calls = []

state = SCENARIO.build_scenario(scenario_id)
state.active_force_id = player_force_id
if hasattr(state, 'set_merchant_first_month_normal_latch'):
    state.set_merchant_first_month_normal_latch(True)
else:
    state.runtime_flags_02013500 = int(getattr(state, 'runtime_flags_02013500', 0)) | 0x40
N.normalize_state(state)
tm = TM.TurnManager(state, player_force_ids=[player_force_id], notify_fn=lambda _msg: None)

def si(value, default=0):
    try:
        return int(value)
    except Exception:
        return int(default)

def date_record():
    return {'year': si(getattr(state, 'current_year', 0)), 'month': si(getattr(state, 'current_month', 0)), 'turn': si(getattr(state, 'current_turn', 0))}

def city(cid):
    item = state.get_city(int(cid))
    if item is None:
        raise AssertionError(f'missing city {cid}')
    return item

def force(fid):
    item = state.get_force(int(fid))
    if item is None:
        raise AssertionError(f'missing force {fid}')
    return item

def officer(oid):
    item = state.get_officer(int(oid))
    if item is None:
        raise AssertionError(f'missing officer {oid}')
    return item

def city_record(c):
    return {
        'id': si(getattr(c, 'id', -1)),
        'name': str(getattr(c, 'name', '')),
        'force_id': si(getattr(c, 'force_id', -1), -1),
        'gold': si(getattr(c, 'gold', 0)),
        'food': si(getattr(c, 'food', 0)),
        'population': si(getattr(c, 'population', 0)),
        'loyalty_people': si(getattr(c, 'loyalty_people', 0)),
        'development': si(getattr(c, 'development', 0)),
        'commerce': si(getattr(c, 'commerce', 0)),
        'flood_control': si(getattr(c, 'flood_control', 0)),
        'tech': si(getattr(c, 'tech', 0)),
        'defense': si(getattr(c, 'defense', 0)),
        'draft_pool': si(getattr(c, 'draft_pool', 0)),
        'horses': si(getattr(c, 'horses', 0)),
        'crossbows': si(getattr(c, 'crossbows', 0)),
        'strong_crossbows': si(getattr(c, 'strong_crossbows', 0)),
        'auto_crossbows': si(getattr(c, 'auto_crossbows', 0)),
        'battering_rams': si(getattr(c, 'battering_rams', 0)),
        'catapults': si(getattr(c, 'catapults', 0)),
        'merchant_bits': si(getattr(c, 'merchant_bits', 0)),
        'stationed_officers': [si(v) for v in list(getattr(c, 'stationed_officers', []) or [])],
        'connected_cities': [si(v) for v in list(getattr(c, 'connected_cities', []) or [])],
        'policy_tasks': [
            {
                'kind': si(getattr(task, 'kind', -1), -1),
                'investment': si(getattr(task, 'investment', 0)),
                'officer1_id': si(getattr(task, 'officer1_id', -1), -1),
                'officer2_id': si(getattr(task, 'officer2_id', -1), -1),
            }
            for task in list(getattr(c, 'policy_tasks', []) or [])
        ],
        'city_tasks': [
            {
                'kind': si(getattr(task, 'kind', -1), -1),
                'cmd_type': si(getattr(task, 'cmd_type', -1), -1),
                'officer_id': si(getattr(task, 'officer_id', -1), -1),
                'turns_remaining': si(getattr(task, 'turns_remaining', 0)),
                'description': str(getattr(task, 'description', '')),
            }
            for task in list(getattr(c, 'tasks', []) or [])
        ],
    }

def force_record(f):
    return {
        'id': si(getattr(f, 'id', -1)),
        'name': str(getattr(f, 'name', '')),
        'is_alive': bool(getattr(f, 'is_alive', False)),
        'ruler_id': si(getattr(f, 'ruler_id', -1), -1),
        'cities': [si(v) for v in list(getattr(f, 'cities', []) or [])],
        'officers': [si(v) for v in list(getattr(f, 'officers', []) or [])],
        'at_war_with': [si(v) for v in list(getattr(f, 'at_war_with', []) or [])],
        'turn_days_used': si(getattr(f, 'turn_days_used', 0)),
    }

def officer_record(o):
    return {
        'id': si(getattr(o, 'id', -1)),
        'name': str(getattr(o, 'name', '')),
        'force_id': si(getattr(o, 'force_id', -1), -1),
        'city_id': si(getattr(o, 'city_id', -1), -1),
        'is_alive': bool(getattr(o, 'is_alive', True)),
        'is_captured': bool(getattr(o, 'is_captured', False)),
        'loyalty': si(getattr(o, 'loyalty', 0)),
        'unit_soldiers': si(getattr(o, 'unit_soldiers', 0)),
        'morale': si(getattr(o, 'morale', 0)),
        'training': si(getattr(o, 'training', 0)),
        'politics': si(getattr(o, 'politics', 0)),
        'charm': si(getattr(o, 'charm', 0)),
        'martial': si(getattr(o, 'martial', 0)),
        'leadership': si(getattr(o, 'leadership', 0)),
        'intelligence': si(getattr(o, 'intelligence', 0)),
        'has_acted': bool(getattr(o, 'has_acted', False)),
        'item_flags': si(getattr(o, 'item_flags', 0)),
    }

def state_summary():
    return {
        'date': date_record(),
        'player_force_id': player_force_id,
        'player_force': force_record(force(player_force_id)),
        'cities': [city_record(c) for c in list(getattr(state, 'cities', []) or [])],
        'forces': [force_record(f) for f in list(getattr(state, 'forces', []) or [])],
        'officers': [officer_record(o) for o in list(getattr(state, 'officers', []) or [])],
        'alive_force_ids': [si(getattr(f, 'id', -1)) for f in list(getattr(state, 'forces', []) or []) if bool(getattr(f, 'is_alive', False))],
    }

def compact_city_record(city_id):
    c = state.get_city(int(city_id))
    if c is None:
        return {'id': int(city_id), 'name': '', 'force_id': -1}
    return {'id': si(getattr(c, 'id', -1)), 'name': str(getattr(c, 'name', '')), 'force_id': si(getattr(c, 'force_id', -1), -1)}

def compact_force_record(force_id):
    f = state.get_force(int(force_id))
    if f is None:
        return {'id': int(force_id), 'name': '', 'ruler_id': -1}
    return {'id': si(getattr(f, 'id', -1)), 'name': str(getattr(f, 'name', '')), 'ruler_id': si(getattr(f, 'ruler_id', -1), -1)}

def compact_officer_record(officer_id, fallback_name=''):
    o = state.get_officer(int(officer_id))
    if o is None:
        return {'id': int(officer_id), 'name': str(fallback_name), 'force_id': -1, 'city_id': -1}
    return {
        'id': si(getattr(o, 'id', -1)),
        'name': str(getattr(o, 'name', fallback_name)),
        'force_id': si(getattr(o, 'force_id', -1), -1),
        'city_id': si(getattr(o, 'city_id', -1), -1),
    }

def battle_side_name(side):
    side_i = si(side, -1)
    if side_i == 0:
        return '攻撃側'
    if side_i == 1:
        return '防御側'
    return '不明'

def battle_action_description(row):
    action = str(row.get('action', ''))
    side_name = str(row.get('side_name', ''))
    actor = dict(row.get('actor', {}) or {})
    target = dict(row.get('target', {}) or {})
    actor_name = str(actor.get('name', ''))
    target_name = str(target.get('name', ''))
    round_no = si(row.get('round_no', 0))
    from_pos = dict(row.get('from', {}) or {})
    to_pos = dict(row.get('to', {}) or {})
    if action == 'move':
        return (
            f"第{round_no}回合 {side_name}{actor_name} 从({si(from_pos.get('x', -1))},{si(from_pos.get('y', -1))})"
            f"移动到({si(to_pos.get('x', -1))},{si(to_pos.get('y', -1))})，逼近{target_name}。"
        )
    if action == 'attack':
        return (
            f"第{round_no}回合 {side_name}{actor_name} 在({si(from_pos.get('x', -1))},{si(from_pos.get('y', -1))})"
            f"攻击{target_name}，目标损失{si(row.get('target_loss', 0))}，自身损失{si(row.get('actor_loss', 0))}；"
            f"{target_name}剩余{si(row.get('target_troops_after', 0))}，{actor_name}剩余{si(row.get('actor_troops_after', 0))}。"
        )
    if action == 'hold':
        return (
            f"第{round_no}回合 {side_name}{actor_name} 在({si(from_pos.get('x', -1))},{si(from_pos.get('y', -1))})待机，"
            f"目标{target_name}。"
        )
    return f"第{round_no}回合 {side_name}{actor_name} 执行 {action}。"

def battle_scene_action_record(index, raw_action):
    raw = dict(raw_action or {})
    actor_id = si(raw.get('actor_id', -1), -1)
    target_id = si(raw.get('target_id', -1), -1)
    row = {
        'index': int(index),
        'round_no': si(raw.get('round_no', 0)),
        'side': si(raw.get('side', -1), -1),
        'side_name': battle_side_name(raw.get('side', -1)),
        'action': str(raw.get('action', '')),
        'actor': compact_officer_record(actor_id, raw.get('actor_name', '')),
        'target': compact_officer_record(target_id, raw.get('target_name', '')) if target_id >= 0 else {'id': -1, 'name': '', 'force_id': -1, 'city_id': -1},
        'from': {'x': si(raw.get('from_x', -1), -1), 'y': si(raw.get('from_y', -1), -1)},
        'to': {'x': si(raw.get('to_x', -1), -1), 'y': si(raw.get('to_y', -1), -1)},
        'target_loss': si(raw.get('target_loss', 0)),
        'actor_loss': si(raw.get('actor_loss', 0)),
        'target_troops_after': si(raw.get('target_troops_after', 0)),
        'actor_troops_after': si(raw.get('actor_troops_after', 0)),
        'detail': dict(raw.get('detail', {}) or {}) if isinstance(raw.get('detail', {}), dict) else raw.get('detail', {}),
        'raw_action': raw,
    }
    row['description'] = battle_action_description(row)
    return row

def battle_scene_record(month_index, command_index):
    raw = dict(getattr(state, 'gba_last_battle_scene_loop', {}) or {})
    if not raw:
        return {}
    raw_actions = list(raw.get('actions', []) or [])
    source_city_id = si(raw.get('source_city_id', -1), -1)
    target_city_id = si(raw.get('target_city_id', -1), -1)
    attacker_force_id = si(raw.get('attacker_force_id', -1), -1)
    defender_force_id = si(raw.get('defender_force_id', -1), -1)
    winner_side = si(raw.get('winner_side', -1), -1)
    winner_force_id = attacker_force_id if winner_side == 0 else defender_force_id if winner_side == 1 else -1
    settlement = dict(raw.get('settlement', {}) or {}) if isinstance(raw.get('settlement', {}), dict) else {}
    return {
        'month_index': int(month_index),
        'source_command_index': int(command_index),
        'date_after_battle': date_record(),
        'ok': bool(raw.get('ok', False)),
        'source_city': compact_city_record(source_city_id),
        'target_city': compact_city_record(target_city_id),
        'attacker_force': compact_force_record(attacker_force_id),
        'defender_force': compact_force_record(defender_force_id),
        'winner_side': winner_side,
        'winner_side_name': battle_side_name(winner_side),
        'winner_force': compact_force_record(winner_force_id),
        'resolution': str(raw.get('resolution', '')),
        'round_count': si(raw.get('round_count', 0)),
        'action_count': si(raw.get('action_count', len(raw_actions))),
        'attacker_alive_count': si(raw.get('attacker_alive_count', 0)),
        'defender_alive_count': si(raw.get('defender_alive_count', 0)),
        'attacker_troops_after': si(raw.get('attacker_troops_after', 0)),
        'defender_troops_after': si(raw.get('defender_troops_after', 0)),
        'settlement': settlement,
        'actions': [battle_scene_action_record(i + 1, action) for i, action in enumerate(raw_actions)],
        'raw_summary': {k: v for k, v in raw.items() if k != 'actions'},
    }

def focus(city_ids=(), officer_ids=(), force_ids=()):
    return {
        'date': date_record(),
        'cities': [city_record(city(cid)) for cid in city_ids],
        'officers': [officer_record(officer(oid)) for oid in officer_ids],
        'forces': [force_record(force(fid)) for fid in force_ids],
    }

def message_ok(text):
    bad_tokens = ('不足', '无法', '不能', '没有', '无效', '不在', '必须', '效果がありませんでした', 'not ', 'failed', 'unavailable')
    return not any(token in str(text) for token in bad_tokens)

actions = []
battle_scene_logs = []
coverage = {
    'city_policy_farm': False,
    'city_policy_dam': False,
    'city_policy_econ': False,
    'city_policy_tech': False,
    'build_xbow': False,
    'build_strong_xbow': False,
    'build_auto_xbow': False,
    'fortify': False,
    'build_catapult': False,
    'give_food': False,
    'market_sell_rice': False,
    'market_buy_rice': False,
    'market_buy_crossbows': False,
    'market_buy_strong_crossbows': False,
    'market_buy_horses': False,
    'conscript': False,
    'train': False,
    'manufacture': False,
    'war_launch': False,
    'battle_scene': False,
}

def record(month_index, category, command, inputs, func, city_ids=(), officer_ids=(), force_ids=(), validator=None, coverage_key=None):
    before = focus(city_ids, officer_ids, force_ids)
    try:
        result = func()
        error = ''
    except Exception as exc:
        result = {'exception_type': type(exc).__name__, 'exception': str(exc)}
        error = repr(exc)
    N.normalize_state(state)
    after = focus(city_ids, officer_ids, force_ids)
    if validator is None:
        ok = (not error) and message_ok(result)
    else:
        ok = (not error) and bool(validator(before, after, result))
    if coverage_key:
        coverage[coverage_key] = bool(coverage.get(coverage_key, False) or ok)
    payload = json.dumps({'before': before, 'after': after, 'result': result}, ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')
    actions.append({
        'index': len(actions) + 1,
        'month_index': int(month_index),
        'date_before': before['date'],
        'category': str(category),
        'command': str(command),
        'inputs': inputs,
        'ok': bool(ok),
        'error': error,
        'result': result,
        'before': before,
        'after': after,
        'sha256_hex': hashlib.sha256(payload).hexdigest(),
    })
    return bool(ok)

def available_officer(c):
    for oid in list(getattr(c, 'stationed_officers', []) or []):
        off = state.get_officer(int(oid))
        if off is None:
            continue
        if int(getattr(off, 'force_id', -1)) != player_force_id or bool(getattr(off, 'has_acted', False)):
            continue
        if not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        return off
    return None

def player_cities():
    return [city(cid) for cid in list(getattr(force(player_force_id), 'cities', []) or [])]

def try_market(month_index, coverage_key, command_name, merchant_kind, qty, call):
    if coverage.get(coverage_key):
        return False
    for c in player_cities():
        cons = C.get_merchant_constraints(c, merchant_kind)
        if not bool(cons.get('available', False)) or int(cons.get('max_qty', 0) or 0) < int(qty):
            continue
        off = available_officer(c)
        if off is None:
            continue
        return record(
            month_index, 'domestic.market', command_name,
            {'city_id': int(c.id), 'officer_id': int(off.id), 'qty': int(qty), 'merchant_kind': int(merchant_kind)},
            lambda c=c, off=off: call(c, off),
            city_ids=[c.id], officer_ids=[off.id], force_ids=[player_force_id],
            validator=lambda before, after, result: message_ok(result),
            coverage_key=coverage_key,
        )
    return False

def append_battle_scene_log(month_index, command_index):
    rec = battle_scene_record(month_index, command_index)
    if rec and list(rec.get('actions', []) or []):
        battle_scene_logs.append(rec)
        return rec
    return {}

monthly = []
main_city = city(10)
develop_city = city(4)
dam_city = city(5)
econ_city = city(12)
give_city = city(1)
tech_city = city(18)
player_force = force(player_force_id)
if scenario_id != 5 or player_force_id != 0 or int(getattr(main_city, 'force_id', -1)) != player_force_id:
    raise AssertionError('one-year play log currently expects scenario 5 force 0 owning the northern Wei cities')

for month_index in range(1, month_count + 1):
    month_entry = {
        'month_index': month_index,
        'start_date': date_record(),
        'state_before_player': state_summary(),
        'actions_start_index': len(actions) + 1,
    }
    tm.seed_monthly_merchants()
    if month_index == 1:
        record(
            month_index, 'military', 'cmd_gba_move',
            {'from_city_id': 21, 'to_city_id': 10, 'officer_ids': [100], 'payload': {}},
            lambda: C.cmd_gba_move(state, city(21), main_city, [100], {}),
            city_ids=[21, 10], officer_ids=[100], force_ids=[player_force_id],
        )
        for key, c, kind, oids, investment in [
            ('city_policy_farm', develop_city, S.CITY_POLICY_FARM, [108, 4], 400),
            ('city_policy_dam', dam_city, S.CITY_POLICY_DAM, [6], 300),
            ('city_policy_econ', econ_city, S.CITY_POLICY_ECON, [111, 56], 300),
            ('city_policy_tech', tech_city, S.CITY_POLICY_TECH, [53, 55], 2000),
        ]:
            record(month_index, 'domestic.city_policy', 'cmd_city_policy_set_investment', {'city_id': int(c.id), 'kind': int(kind), 'investment': investment}, lambda c=c, kind=kind, investment=investment: C.cmd_city_policy_set_investment(c, kind, investment), city_ids=[c.id], force_ids=[player_force_id], coverage_key=key)
            record(month_index, 'domestic.city_policy', 'cmd_city_policy_set_officers', {'city_id': int(c.id), 'kind': int(kind), 'officer_ids': oids}, lambda c=c, kind=kind, oids=oids: C.cmd_city_policy_set_officers(state, c, kind, oids), city_ids=[c.id], officer_ids=oids, force_ids=[player_force_id], coverage_key=key)
        record(month_index, 'domestic.build', 'cmd_build_auto_xbow', {'city_id': 12, 'officer_id': 9, 'param': 2}, lambda: C.cmd_build_auto_xbow(state, econ_city, officer(9), param=2), city_ids=[12], officer_ids=[9], force_ids=[player_force_id], coverage_key='build_auto_xbow')
        target_city = city(37)
        attackers = [oid for oid in [12] if state.get_officer(oid) is not None and int(getattr(state.get_officer(oid), 'city_id', -1)) == 12]
        record(
            month_index, 'battle', 'gba_war_launch_apply',
            {'source_city_id': 12, 'target_city_id': 37, 'attacker_ids': attackers, 'carried_gold': 100, 'carried_food': 200},
            lambda attackers=attackers: C.gba_war_launch_apply(state, player_force, econ_city, target_city, attackers, carried_gold=100, carried_food=200),
            city_ids=[12, 37], officer_ids=attackers, force_ids=[player_force_id, 1],
            validator=lambda before, after, result: isinstance(result, dict) and bool(result.get('ok', False)),
            coverage_key='war_launch',
        )
        battle_log = append_battle_scene_log(month_index, actions[-1]['index'] if actions else -1)
        if battle_log and not bool(dict(battle_log.get('raw_summary', {}) or {}).get('native_battle_body_pending', True)):
            coverage['battle_scene'] = True
        last_war = dict(getattr(state, 'gba_last_war_launch', {}) or {})
        if last_war and not bool(last_war.get('native_battle_body_pending', True)):
            coverage['battle_scene'] = True
        record(month_index, 'battle', 'cmd_gba_battle_environment_preview', {'source': 'after_war'}, lambda: C.cmd_gba_battle_environment_preview(state), city_ids=[12, 37], force_ids=[player_force_id, 1], validator=lambda before, after, result: 'unavailable' not in str(result).lower())
    elif month_index == 2:
        record(month_index, 'domestic.build', 'cmd_build_xbow', {'city_id': 4, 'officer_id': 108, 'param': 2}, lambda: C.cmd_build_xbow(state, develop_city, officer(108), param=2), city_ids=[4], officer_ids=[108], force_ids=[player_force_id], coverage_key='build_xbow')
        record(month_index, 'domestic.build', 'cmd_build_strong_xbow', {'city_id': 5, 'officer_id': 6, 'param': 2}, lambda: C.cmd_build_strong_xbow(state, dam_city, officer(6), param=2), city_ids=[5], officer_ids=[6], force_ids=[player_force_id], coverage_key='build_strong_xbow')
    elif month_index == 3:
        record(month_index, 'domestic', 'cmd_fortify', {'city_id': 10, 'officer_id': 144}, lambda: C.cmd_fortify(state, main_city, officer(144)), city_ids=[10], officer_ids=[144], force_ids=[player_force_id], coverage_key='fortify')
    elif month_index == 4:
        record(month_index, 'domestic', 'cmd_give_food', {'city_id': 1, 'officer_id': 43, 'amount': 100}, lambda: C.cmd_give_food(state, give_city, officer(43), 100), city_ids=[1], officer_ids=[43], force_ids=[player_force_id], coverage_key='give_food')
    elif month_index == 5:
        amount = max(1, min(3, int(C.gba_conscript_max_amount(state, main_city))))
        record(month_index, 'military', 'cmd_conscript', {'city_id': 10, 'officer_id': 51, 'amount_100': amount}, lambda amount=amount: C.cmd_conscript(state, main_city, officer(51), amount), city_ids=[10], officer_ids=[51], force_ids=[player_force_id], coverage_key='conscript')
    elif month_index == 6:
        record(month_index, 'military', 'cmd_train', {'city_id': 11, 'officer_ids': [115, 16], 'months': 4}, lambda: C.cmd_train(state, city(11), [officer(115), officer(16)], 4), city_ids=[11], officer_ids=[115, 16], force_ids=[player_force_id], coverage_key='train')
    elif month_index == 8:
        record(month_index, 'military', 'cmd_manufacture', {'city_id': 10, 'officer_id': 144, 'choice': int(S.MANUFACTURE_CHOICE_XBOW), 'qty': 1}, lambda: C.cmd_manufacture(state, main_city, officer(144), S.MANUFACTURE_CHOICE_XBOW, 1), city_ids=[10], officer_ids=[144], force_ids=[player_force_id], coverage_key='manufacture')
    elif month_index == 10:
        record(
            month_index, 'military', 'cmd_gba_move',
            {'from_city_id': 10, 'to_city_id': 18, 'officer_ids': [100], 'payload': {'gold': 3000}},
            lambda: C.cmd_gba_move(state, main_city, tech_city, [100], {'gold': 3000}),
            city_ids=[10, 18], officer_ids=[100], force_ids=[player_force_id],
        )
    elif month_index == 11:
        record(month_index, 'domestic', 'cmd_build_catapult', {'city_id': 18, 'officer_id': 2}, lambda: C.cmd_build_catapult(state, tech_city, officer(2)), city_ids=[18], officer_ids=[2], force_ids=[player_force_id], coverage_key='build_catapult')

    try_market(month_index, 'market_sell_rice', 'cmd_sell_rice', C.MERCHANT_SELL_RICE, 50, lambda c, off: C.cmd_sell_rice(state, c, off, 50))
    try_market(month_index, 'market_buy_rice', 'cmd_buy_rice', C.MERCHANT_BUY_RICE, 50, lambda c, off: C.cmd_buy_rice(state, c, off, 50))
    try_market(month_index, 'market_buy_crossbows', 'cmd_buy_crossbows', C.MERCHANT_BUY_XBOW, 1, lambda c, off: C.cmd_buy_crossbows(state, c, off, 1, strong=False))
    try_market(month_index, 'market_buy_strong_crossbows', 'cmd_buy_crossbows_strong', C.MERCHANT_BUY_STRONG_XBOW, 1, lambda c, off: C.cmd_buy_crossbows(state, c, off, 1, strong=True))
    try_market(month_index, 'market_buy_horses', 'cmd_buy_horses', C.MERCHANT_BUY_HORSE, 1, lambda c, off: C.cmd_buy_horses(state, c, off, 1))

    old_seed = tm.seed_monthly_merchants
    tm.seed_monthly_merchants = lambda: None
    try:
        tm.process_turn()
    finally:
        tm.seed_monthly_merchants = old_seed
    month_entry['actions_end_index'] = len(actions)
    month_entry['end_date'] = date_record()
    month_entry['state_after_month'] = state_summary()
    month_entry['com_history_count'] = sum(len(list(getattr(f, 'gba_last_strategic_com_history', []) or [])) for f in list(getattr(state, 'forces', []) or []) if int(getattr(f, 'id', -1)) != player_force_id)
    monthly.append(month_entry)

final_snapshot = SNAP.build_gba_main_snapshot_payload(state)
coverage['battle_scene'] = bool(coverage.get('battle_scene', False) or not bool((getattr(state, 'gba_last_war_launch', {}) or {}).get('native_battle_body_pending', True)))
missing_coverage = [key for key, ok in sorted(coverage.items()) if not bool(ok)]
log = {
    'version': 1,
    'stage_name': 'gba_real_scenario_one_year_play_log_v1',
    'scenario_id': scenario_id,
    'player_force_id': player_force_id,
    'months_requested': month_count,
    'months_completed': len(monthly),
    'start_date': monthly[0]['start_date'] if monthly else date_record(),
    'end_date': date_record(),
    'forbid_rom': os.environ.get('GBA_ONE_YEAR_PLAY_LOG_FORBID_ROM') == '1',
    'coverage': coverage,
    'missing_coverage': missing_coverage,
    'ok': len(missing_coverage) == 0 and len(monthly) == month_count and all(bool(item.get('ok')) for item in actions if item.get('command') != 'cmd_gba_battle_environment_preview'),
    'action_count': len(actions),
    'battle_scene_log_count': len(battle_scene_logs),
    'battle_scene_action_count': sum(len(list(item.get('actions', []) or [])) for item in battle_scene_logs),
    'actions': actions,
    'battle_scene_logs': battle_scene_logs,
    'months': monthly,
    'final_state': state_summary(),
    'last_war_launch': dict(getattr(state, 'gba_last_war_launch', {}) or {}),
    'rng_calls': list(getattr(RNG, 'calls', []) or []),
    'final_snapshot_sha256': hashlib.sha256(final_snapshot).hexdigest(),
}
log['log_sha256'] = hashlib.sha256(json.dumps(log, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')).hexdigest()
print(json.dumps(log, ensure_ascii=False, sort_keys=True, default=str))
'''


def build_one_year_play_log(
    root: str | Path | None = None,
    *,
    scenario_id: int = 5,
    player_force_id: int = 0,
    months: int = 12,
    forbid_rom: bool = False,
    timeout: int = 240,
) -> dict[str, Any]:
    root_path = Path(__file__).resolve().parent if root is None else Path(root).resolve()
    env = dict(os.environ)
    env[ONE_YEAR_PLAY_LOG_CHILD_ENV] = "1"
    if forbid_rom:
        env["GBA_ONE_YEAR_PLAY_LOG_FORBID_ROM"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "-S",
            "-c",
            _ONE_YEAR_CHILD,
            str(root_path),
            str(int(scenario_id)),
            str(int(player_force_id)),
            str(int(months)),
        ],
        cwd=str(root_path),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=int(timeout),
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"one-year play log child failed rc={proc.returncode}: {proc.stderr[-4000:] or proc.stdout[-4000:]}")
    data = json.loads(proc.stdout)
    if not isinstance(data, dict):
        raise ValueError("one-year play log child JSON root must be an object")
    return data


def write_one_year_play_log(
    path: str | Path | None = None,
    *,
    root: str | Path | None = None,
    scenario_id: int = 5,
    player_force_id: int = 0,
    months: int = 12,
    forbid_rom: bool = False,
) -> str:
    root_path = Path(__file__).resolve().parent if root is None else Path(root).resolve()
    out_path = root_path / ONE_YEAR_PLAY_LOG_DEFAULT_PATH if path is None else Path(path)
    if not out_path.is_absolute():
        out_path = root_path / out_path
    log = build_one_year_play_log(root_path, scenario_id=scenario_id, player_force_id=player_force_id, months=months, forbid_rom=forbid_rom)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(_json_safe(log), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(out_path)


def describe_one_year_play_log(log: Mapping[str, Any]) -> list[str]:
    coverage = dict(log.get("coverage", {}) or {})
    missing = list(log.get("missing_coverage", ()) or ())
    return [
        (
            f"GBA one-year play log v{int(log.get('version', 0))}: ok={bool(log.get('ok', False))} "
            f"scenario={int(log.get('scenario_id', -1))} player_force={int(log.get('player_force_id', -1))} "
            f"months={int(log.get('months_completed', 0))}/{int(log.get('months_requested', 0))} "
            f"actions={int(log.get('action_count', 0))} battle_actions={int(log.get('battle_scene_action_count', 0))} "
            f"coverage={sum(1 for v in coverage.values() if bool(v))}/{len(coverage)}"
        ),
        f"  start={log.get('start_date', {})} end={log.get('end_date', {})} forbid_rom={bool(log.get('forbid_rom', False))}",
        f"  missing_coverage={missing}",
        f"  log_sha256={log.get('log_sha256', '')}",
    ]


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a real GBA Sangokushi IV one-year play session and save a JSON log.")
    parser.add_argument("--out", default=ONE_YEAR_PLAY_LOG_DEFAULT_PATH, help=f"Output log path. Defaults to {ONE_YEAR_PLAY_LOG_DEFAULT_PATH}.")
    parser.add_argument("--scenario", type=int, default=5, help="Scenario id to play. The current scripted route expects scenario 5.")
    parser.add_argument("--force", type=int, default=0, help="Player force id. The current scripted route expects force 0.")
    parser.add_argument("--months", type=int, default=12, help="Number of in-game months to play.")
    parser.add_argument("--forbid-rom", action="store_true", help="Fail if any covered path attempts to load the ROM instead of extracted assets.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    out_path = write_one_year_play_log(
        args.out,
        scenario_id=int(args.scenario),
        player_force_id=int(args.force),
        months=int(args.months),
        forbid_rom=bool(args.forbid_rom),
    )
    log = json.loads(Path(out_path).read_text(encoding="utf-8"))
    for line in describe_one_year_play_log(log):
        print(line)
    print(f"  written={out_path}")
    return 0 if bool(log.get("ok", False)) else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "ONE_YEAR_PLAY_LOG_VERSION",
    "ONE_YEAR_PLAY_LOG_STAGE_NAME",
    "ONE_YEAR_PLAY_LOG_DEFAULT_PATH",
    "build_one_year_play_log",
    "write_one_year_play_log",
    "describe_one_year_play_log",
    "main",
]
