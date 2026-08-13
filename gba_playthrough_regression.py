"""Deterministic CLI command playthrough regression for the GBA port.

This post-boundary quality fixture replays a small synthetic command sequence
through the real command surfaces.  It is intentionally ROM-optional and
source-only friendly: the replay runs in a child process with a synthetic package
shim so the flat uploaded script bundle can import the package-facing command
modules without copying the GBA ROM.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json
import os
import subprocess
import sys

PLAYTHROUGH_REGRESSION_VERSION = 1
PLAYTHROUGH_STAGE_NAME = "post_boundary_cli_command_playthrough_v1"
PLAYTHROUGH_CHILD_ENV = "GBA_PLAYTHROUGH_REGRESSION_CHILD"

# Filled after the first deterministic build.  These constants let the quality
# corpus and strict verifier detect command-surface drift without comparing huge
# human-readable messages in every smoke test.
EXPECTED_PLAYTHROUGH_HASHES: dict[str, tuple[int, str]] = {
    "cli_playthrough_trace_json": (3228, "39b016c4b752a7d8783ea255e8827aae7ea257ba0ac0aef0215fcaad504db611"),
    "cli_playthrough_state_summary_json": (4805, "e90595f3b9f4f47629654c0a999854021af22ee6f5ea1b18cad16357525cefa6"),
    "cli_playthrough_snapshot_payload": (35347, "becea60c1aa71f276d3159aa5f607361453cb753f80df8f66a8d567300e6dbcc"),
    "cli_playthrough_command_hashes_json": (1284, "c7fc0c5b467ed9582e2ae0c1c60b4cccb763f3158ee48c1de0959336e8abf195"),
}


@dataclass(frozen=True)
class GbaPlaythroughRegressionReport:
    ok: bool
    version: int
    stage_name: str
    command_count: int
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    manifest_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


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


def _stable_json_bytes(value: Any) -> bytes:
    return json.dumps(_json_safe(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


_PLAYTHROUGH_CHILD = r'''
import enum, importlib, importlib.abc, importlib.util, json, pathlib, sys, types, hashlib
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))

PKG = 'rotk_play'
for pkg_name in (PKG, f'{PKG}.data', f'{PKG}.game', f'{PKG}.ui', f'{PKG}.battle'):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = []
    sys.modules[pkg_name] = pkg

cpu = types.ModuleType(f'{PKG}.data.cpu_math')
def _clamp(value, lo, hi): return max(int(lo), min(int(hi), int(value)))
cpu.clamp = _clamp
cpu.clamp_0_100 = lambda value: _clamp(value, 0, 100)
cpu.clamp_0_200 = lambda value: _clamp(value, 0, 200)
cpu.mul_u16_lo = lambda a, b: (int(a) * int(b)) & 0xFFFF
cpu.sat_add_0_100 = lambda a, b: _clamp(int(a) + int(b), 0, 100)
cpu.sat_add_0_200 = lambda a, b: _clamp(int(a) + int(b), 0, 200)
cpu.sat_add_0_max = lambda a, b, cap: _clamp(int(a) + int(b), 0, int(cap))
cpu.u8 = lambda value: int(value) & 0xFF
cpu.u16 = lambda value: int(value) & 0xFFFF
sys.modules[cpu.__name__] = cpu

caps = types.ModuleType(f'{PKG}.data.rom_caps')
for key, value in {
    'CITY_DEV_MAX': 200, 'CITY_COMMERCE_MAX': 200, 'CITY_TECH_MAX': 200,
    'CITY_DEFENSE_MAX': 200, 'CITY_DEFENSE_NO_WALL': 0xFF,
    'CITY_FLOOD_MAX': 100, 'CITY_LOYALTY_MAX': 100,
    'CITY_POP_MAX': 30000, 'CITY_DRAFT_MAX': 9999,
    'CITY_GOLD_MAX': 50000, 'CITY_FOOD_MAX': 50000,
    'CITY_HORSES_MAX': 9999, 'CITY_CROSSBOWS_MAX': 9999,
    'CITY_STRONG_CROSSBOWS_MAX': 9999, 'CITY_AUTO_CROSSBOWS_MAX': 9999,
    'CITY_RAM_MAX': 100, 'CITY_CATAPULT_MAX': 100,
    'OFFICER_LOYALTY_MAX': 255, 'OFFICER_MORALE_MAX': 100,
    'OFFICER_TRAINING_MAX': 100, 'OFFICER_SOLDIERS_MAX': 999900,
    'FORCE_TURN_DAYS_MAX': 30,
}.items():
    setattr(caps, key, value)
sys.modules[caps.__name__] = caps

class _RngStub:
    def __init__(self):
        self.seed = 0x13579BDF
        self.values = [4, 11, 23, 37, 58, 73, 89, 5, 17, 29, 41, 53]
        self.index = 0
        self.calls = []
    def rand(self, n):
        n_i = max(1, int(n))
        raw = self.values[self.index % len(self.values)]
        self.index += 1
        value = raw % n_i
        self.calls.append({'kind': 'rand', 'args': [n_i], 'value': value})
        return value
    def randint(self, a, b):
        a_i, b_i = int(a), int(b)
        if b_i < a_i:
            a_i, b_i = b_i, a_i
        value = a_i + self.rand(b_i - a_i + 1)
        self.calls.append({'kind': 'randint', 'args': [a_i, b_i], 'value': value})
        return value
    def prob(self, pct):
        pct_i = max(0, min(100, int(pct)))
        value = self.rand(100) < pct_i
        self.calls.append({'kind': 'prob', 'args': [pct_i], 'value': value})
        return value
    def get_seed32(self): return self.seed & 0xFFFFFFFF
    def set_seed32(self, value): self.seed = int(value) & 0xFFFFFFFF
rom_rng = types.ModuleType(f'{PKG}.data.rom_rng')
rom_rng.rng = _RngStub()
sys.modules[rom_rng.__name__] = rom_rng

constants = types.ModuleType(f'{PKG}.data.constants')
class TurnPhase(enum.Enum):
    STANDBY_RECOVER = 0
    STANDBY_FIRE = 1
    SET_TURN_TABLE = 2
    HCOM_PROCESS = 3
constants.TurnPhase = TurnPhase
constants.get_item_name = lambda item_id, english=False: f'item{int(item_id)}'
constants.get_item_stat_bonus = lambda *args, **kwargs: 0
sys.modules[constants.__name__] = constants

scenario_data = types.ModuleType(f'{PKG}.data.scenario_data')
scenario_data.SCENARIOS = {0: {'name_ch': 'playthrough', 'year': 189, 'month': 1, 'description': 'synthetic playthrough'}}
def _build_scenario(_scenario_id):
    return sys.modules[f'{PKG}.data.structures'].GameState()
scenario_data.build_scenario = _build_scenario
sys.modules[scenario_data.__name__] = scenario_data

combat = types.ModuleType(f'{PKG}.battle.combat')
class AttackType(enum.Enum): NORMAL = 0
class StratagemType(enum.Enum): FIRE = 0
combat.AttackType = AttackType
combat.StratagemType = StratagemType
combat.execute_attack = lambda *args, **kwargs: {}
combat.execute_stratagem = lambda *args, **kwargs: {}
combat.generate_turn_order = lambda *args, **kwargs: []
combat.hex_distance = lambda *args, **kwargs: 0
sys.modules[combat.__name__] = combat
battle_engine = types.ModuleType(f'{PKG}.battle.battle_engine')
battle_engine.BattleEngine = type('BattleEngine', (), {})
sys.modules[battle_engine.__name__] = battle_engine

class _FlatSourceFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        mapping = {
            f'{PKG}.data.': 'data',
            f'{PKG}.game.': 'game',
            f'{PKG}.ui.': 'ui',
        }
        for prefix, group in mapping.items():
            if fullname.startswith(prefix):
                mod_name = fullname.rsplit('.', 1)[1]
                if group == 'ui' and mod_name != 'display':
                    return None
                file_path = root / f'{mod_name}.py'
                if file_path.is_file():
                    return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
        return None
    def create_module(self, spec): return None
    def exec_module(self, module):
        origin = pathlib.Path(module.__spec__.origin)
        code = origin.read_text(encoding='utf-8')
        exec(compile(code, str(origin), 'exec'), module.__dict__)

sys.meta_path.insert(0, _FlatSourceFinder())

S = importlib.import_module(f'{PKG}.data.structures')
C = importlib.import_module(f'{PKG}.game.commands')
N = importlib.import_module(f'{PKG}.data.normalize')
SNAP = importlib.import_module(f'{PKG}.data.gba_snapshot')
RC = importlib.import_module(f'{PKG}.data.gba_runtime_codec')
RNG = sys.modules[f'{PKG}.data.rom_rng'].rng
if hasattr(C, '_runtime_module'):
    C._runtime_module.rng = RNG

def _synthetic_static_trade_flags(_city_id):
    return (
        S.MERCHANT_STATIC_UNLIMITED_SELL_RICE
        | S.MERCHANT_STATIC_UNLIMITED_BUY_RICE
        | S.MERCHANT_STATIC_UNLIMITED_WEAPON
        | S.MERCHANT_STATIC_UNLIMITED_HORSE
    )
def _synthetic_hydrate_city_merchant_static_flags(city):
    flags = int(getattr(city, 'merchant_static_flags', 0)) & 0xFF
    if flags == 0:
        flags = _synthetic_static_trade_flags(getattr(city, 'id', -1))
        city.merchant_static_flags = flags
    return flags
S.gba_static_city_trade_flags_exact = _synthetic_static_trade_flags
S.hydrate_city_merchant_static_flags_exact = _synthetic_hydrate_city_merchant_static_flags
C.hydrate_city_merchant_static_flags_exact = _synthetic_hydrate_city_merchant_static_flags
if hasattr(C, '_runtime_module'):
    C._runtime_module.hydrate_city_merchant_static_flags_exact = _synthetic_hydrate_city_merchant_static_flags

# Build a compact but representative synthetic strategic state.
c0 = S.City(id=0, name='洛陽', name_ch='洛阳', force_id=0, connected_cities=[1, 2], stationed_officers=[1,2,3,4,6,7,8,9,13,14,15],
            population=900, gold=18000, food=24000, development=82, commerce=77, flood_control=55, tech=92,
            loyalty_people=58, draft_pool=140, horses=1300, crossbows=900, strong_crossbows=500, auto_crossbows=120,
            battering_rams=5, catapults=4, rice_sell_rate=12, rice_buy_rate=4, rice_sell_quota=9000, rice_buy_quota=10000,
            xbow_price=24, strong_xbow_price=36, horse_price=18, xbow_quota=500, strong_xbow_quota=300, horse_quota=450,
            merchant_bits=S.MERCHANT_FLAG_SELL_RICE | S.MERCHANT_FLAG_BUY_RICE | S.MERCHANT_FLAG_WEAPON | S.MERCHANT_FLAG_HORSE,
            merchant_static_flags=S.MERCHANT_STATIC_UNLIMITED_SELL_RICE | S.MERCHANT_STATIC_UNLIMITED_WEAPON)
c1 = S.City(id=1, name='許昌', name_ch='许昌', force_id=1, connected_cities=[0], stationed_officers=[10,11,12],
            population=760, gold=12000, food=18000, development=62, commerce=66, flood_control=40, tech=70,
            loyalty_people=52, draft_pool=95, horses=700, crossbows=450, strong_crossbows=240, battering_rams=2, catapults=2)
c2 = S.City(id=2, name='鄴', name_ch='邺', force_id=0, connected_cities=[0], stationed_officers=[],
            population=510, gold=9000, food=15000, development=60, commerce=63, flood_control=41, tech=58,
            loyalty_people=61, draft_pool=40, horses=350, crossbows=250, strong_crossbows=100)

f0 = S.Force(id=0, name='魏', ruler_id=1, head_officer_id=1, head_city_id=0, capital_city_id=0,
             cities=[0,2], officers=[1,2,3,4,6,7,8,9,13,14,15], directed_relations={1: 48}, diplomacy_tier1={1:4}, diplomacy_tier2={1:0})
f1 = S.Force(id=1, name='蜀', ruler_id=10, head_officer_id=10, head_city_id=1, capital_city_id=1,
             cities=[1], officers=[10,11,12], directed_relations={0: 62}, diplomacy_tier1={0:2}, diplomacy_tier2={0:0})

def off(oid, name, city, force, pol=60, ch=60, intel=60, war=60, lead=60, loyalty=80, soldiers=800, flags=0, item=-1):
    return S.Officer(id=oid, name=name, name_ch=name, city_id=city, force_id=force, politics=pol, charm=ch,
                     intelligence=intel, martial=war, leadership=lead, loyalty=loyalty, unit_soldiers=soldiers,
                     is_alive=True, item_flags=flags, item_id=item, compatibility=75)

officers = [
    off(1,'曹操',0,0,pol=88,ch=92,intel=90,war=74,lead=95,loyalty=100,soldiers=1500,item=3),
    off(2,'荀彧',0,0,pol=96,ch=82,intel=95,war=38,lead=70,loyalty=96,soldiers=700),
    off(3,'夏侯惇',0,0,pol=48,ch=70,intel=64,war=92,lead=88,loyalty=94,soldiers=1200),
    off(4,'于禁',0,0,pol=58,ch=65,intel=66,war=77,lead=82,loyalty=78,soldiers=1000),
    off(5,'田豊',0,-1,pol=92,ch=73,intel=94,war=40,lead=66,loyalty=0,soldiers=0),
    off(6,'郭嘉',0,0,pol=84,ch=76,intel=98,war=35,lead=72,loyalty=97,soldiers=500),
    off(7,'典韋',0,0,pol=25,ch=72,intel=48,war=96,lead=76,loyalty=95,soldiers=1100),
    off(8,'程昱',0,0,pol=86,ch=66,intel=90,war=45,lead=68,loyalty=93,soldiers=500,item=8),
    off(9,'楽進',0,0,pol=45,ch=55,intel=58,war=82,lead=80,loyalty=99,soldiers=900,flags=0x4100),
    off(10,'劉備',1,1,pol=78,ch=99,intel=80,war=70,lead=86,loyalty=100,soldiers=1400),
    off(11,'糜竺',1,1,pol=81,ch=78,intel=74,war=32,lead=50,loyalty=38,soldiers=500),
    off(12,'関羽',1,1,pol=64,ch=88,intel=78,war=98,lead=95,loyalty=100,soldiers=1600),
    off(13,'曹洪',0,0,pol=40,ch=55,intel=52,war=74,lead=72,loyalty=90,soldiers=900),
    off(14,'李典',0,0,pol=64,ch=62,intel=70,war=72,lead=75,loyalty=88,soldiers=800),
    off(15,'張遼',0,0,pol=55,ch=74,intel=78,war=94,lead=95,loyalty=92,soldiers=1300),
]
state = S.GameState(cities=[c0,c1,c2], forces=[f0,f1], officers=officers, current_year=189, current_month=1, active_force_id=0)
# City 0 contains one local free officer for same-city 登用.
c0.stationed_officers.append(5)
state.runtime_flags_02013500 = 0x40
N.normalize_state(state)
for _city in state.cities:
    _city.gba_runtime_raw_record = RC.encode_gba_city_runtime_record(_city, state)
# Re-assert free target after normalize link repair.
state.get_officer(5).force_id = -1
state.get_officer(5).city_id = 0
if 5 not in c0.stationed_officers: c0.stationed_officers.append(5)

trace = []
def digest_text(text):
    return hashlib.sha256(str(text).encode('utf-8')).hexdigest()
def add_step(step_id, category, command, result, extra=None):
    if isinstance(result, dict):
        ok = bool(result.get('success', result.get('ok', True)))
        message = str(result.get('message', result.get('error', '')))
        result_digest = hashlib.sha256(json.dumps(result, ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')).hexdigest()
    else:
        text = str(result).replace('\r\n', '\n').replace('\r', '\n')
        ok = not any(tok in text for tok in ('失败', '不足', '不能', '无法', '无效', '不在', '没有找到'))
        message = text.splitlines()[0] if text else ''
        result_digest = digest_text(text)
    trace.append({'step': len(trace)+1, 'id': step_id, 'category': category, 'command': command, 'ok': ok, 'message_head': message[:120], 'result_sha256': result_digest, 'extra': extra or {}})

# CITY / domestic surfaces.
add_step('city_policy_invest', 'domestic', 'cmd_city_policy_set_investment', C.cmd_city_policy_set_investment(c0, S.CITY_POLICY_FARM, 1200))
add_step('city_policy_officers', 'domestic', 'cmd_city_policy_set_officers', C.cmd_city_policy_set_officers(state, c0, S.CITY_POLICY_FARM, [2,3]))
add_step('build_xbow', 'domestic.build', 'cmd_build_xbow', C.cmd_build_xbow(state, c0, state.get_officer(3), param=12))
add_step('give_food', 'personnel', 'cmd_give_food', C.cmd_give_food(state, c0, state.get_officer(2), 500))
add_step('reward', 'personnel', 'cmd_reward', C.cmd_reward(state, state.get_officer(1), state.get_officer(4), 60, c0))
# Reset only the acting flag for one personnel actor to cover same-city recruitment without consuming a second synthetic officer.
state.get_officer(6).has_acted = False
recruit_msg, recruited = C.cmd_recruit(state, c0, state.get_officer(6), target=state.get_officer(5), mode=C.GBA_RECRUIT_MODE_COURTEOUS, carry_gold=0)
add_step('recruit_local', 'personnel', 'cmd_recruit', recruit_msg, {'recruited_id': getattr(recruited, 'id', -1) if recruited else -1})
# Merchant surface.
add_step('buy_rice', 'merchant', 'cmd_buy_rice', C.cmd_buy_rice(state, c0, state.get_officer(7), 800))
# Diplomacy surface.
add_step('alliance', 'diplomacy', 'cmd_alliance', C.cmd_alliance(state, f0, f1, state.get_officer(8), years=2))
# Strategy surface (uses exact ambush candidate flags).
add_step('ambush', 'strategy', 'cmd_gba_ambush', C.cmd_gba_ambush(state, c0, c1, state.get_officer(9)))
# Military movement and transport surfaces.
add_step('move', 'military', 'cmd_gba_move', C.cmd_gba_move(state, c0, c2, [14], payload={'gold': 100, 'food': 150}))
add_step('transport', 'military', 'cmd_gba_transport', C.cmd_gba_transport(state, c0, c2, state.get_officer(13), {'gold': 200, 'food': 300, 'soldiers': 5}))
# War-entry packet/editor surface without requiring the ROM-backed battle scene.
war_units = [{'officer_ids': [15], 'unit_type': C.GBA_WAR_UNIT_INFANTRY, 'troops_100': 10}]
war_packet = C.gba_war_formation_editor_state_machine(state, f0, c0, c1, war_units, carried_gold=300, carried_food=600, confirm=True)
add_step('war_formation_editor', 'war_entry', 'gba_war_formation_editor_state_machine', war_packet, {'state_count': len(war_packet.get('states', ())) if isinstance(war_packet, dict) else 0})

N.normalize_state(state)

# Deterministic summaries only; keep full dataclasses out of the manifest.
def city_summary(city):
    return {
        'id': int(city.id), 'force_id': int(city.force_id), 'gold': int(city.gold), 'food': int(city.food),
        'development': int(city.development), 'commerce': int(city.commerce), 'flood_control': int(city.flood_control),
        'tech': int(city.tech), 'loyalty_people': int(city.loyalty_people), 'draft_pool': int(city.draft_pool),
        'horses': int(city.horses), 'crossbows': int(city.crossbows), 'strong_crossbows': int(city.strong_crossbows),
        'stationed_officers': [int(v) for v in list(city.stationed_officers)],
        'policy_tasks': [{'kind': int(pt.kind), 'investment': int(pt.investment), 'officer1_id': int(pt.officer1_id), 'officer2_id': int(pt.officer2_id)} for pt in list(city.policy_tasks)],
    }
def force_summary(force):
    return {
        'id': int(force.id), 'cities': [int(v) for v in list(force.cities)], 'officers': [int(v) for v in list(force.officers)],
        'allied_with': [int(v) for v in list(force.allied_with)],
        'alliance_terms': {str(k): int(v) for k, v in sorted(dict(force.alliance_terms).items())},
        'directed_relations': {str(k): int(v) for k, v in sorted(dict(force.directed_relations).items())},
        'turn_days_used': int(getattr(force, 'turn_days_used', 0)),
    }
def officer_summary(officer):
    return {
        'id': int(officer.id), 'force_id': int(officer.force_id), 'city_id': int(officer.city_id),
        'loyalty': int(officer.loyalty), 'item_flags': int(officer.item_flags), 'item_id': int(officer.item_id),
        'has_acted': bool(officer.has_acted), 'unit_soldiers': int(officer.unit_soldiers),
        'assigned_area_id': int(getattr(officer, 'assigned_area_id', -1)),
        'mole_owner_force_id': int(getattr(officer, 'gba_mole_owner_force_id', -1)),
        'mole_target_city_id': int(getattr(officer, 'gba_mole_target_city_id', -1)),
    }
state_summary = {
    'current_year': int(state.current_year), 'current_month': int(state.current_month),
    'active_force_id': int(state.active_force_id), 'runtime_flags_02013500': int(state.runtime_flags_02013500),
    'cities': [city_summary(c) for c in state.cities],
    'forces': [force_summary(f) for f in state.forces],
    'officers': [officer_summary(o) for o in state.officers],
    'rng_calls': RNG.calls,
}
snapshot_payload = SNAP.build_gba_main_snapshot_payload(state)
trace_json = json.dumps(trace, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
state_json = json.dumps(state_summary, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
command_hashes = {
    'command_count': len(trace),
    'all_steps_ok': all(bool(row.get('ok')) for row in trace),
    'step_hashes': {row['id']: row['result_sha256'] for row in trace},
    'trace_sha256': hashlib.sha256(trace_json).hexdigest(),
    'state_summary_sha256': hashlib.sha256(state_json).hexdigest(),
    'snapshot_sha256': hashlib.sha256(snapshot_payload).hexdigest(),
}
command_hashes_json = json.dumps(command_hashes, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
entries = [
    {'name': 'cli_playthrough_trace_json', 'kind': 'cli_command_playthrough', 'size': len(trace_json), 'sha256_hex': hashlib.sha256(trace_json).hexdigest(), 'metadata': {'command_count': len(trace), 'all_steps_ok': command_hashes['all_steps_ok']}},
    {'name': 'cli_playthrough_state_summary_json', 'kind': 'cli_command_playthrough', 'size': len(state_json), 'sha256_hex': hashlib.sha256(state_json).hexdigest(), 'metadata': {'city_count': len(state.cities), 'force_count': len(state.forces), 'officer_count': len(state.officers)}},
    {'name': 'cli_playthrough_snapshot_payload', 'kind': 'cli_command_playthrough_snapshot', 'size': len(snapshot_payload), 'sha256_hex': hashlib.sha256(snapshot_payload).hexdigest(), 'metadata': {'snapshot_size': len(snapshot_payload)}},
    {'name': 'cli_playthrough_command_hashes_json', 'kind': 'cli_command_playthrough', 'size': len(command_hashes_json), 'sha256_hex': hashlib.sha256(command_hashes_json).hexdigest(), 'metadata': {'command_count': len(trace), 'all_steps_ok': command_hashes['all_steps_ok']}},
]
body = {
    'version': 1,
    'stage_name': 'post_boundary_cli_command_playthrough_v1',
    'command_count': len(trace),
    'all_steps_ok': command_hashes['all_steps_ok'],
    'trace': trace,
    'state_summary': state_summary,
    'command_hashes': command_hashes,
    'entries': entries,
}
body['manifest_sha256'] = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')).hexdigest()
print(json.dumps(body, ensure_ascii=False, sort_keys=True, default=str))
'''


def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _run_child(root: Path, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, PLAYTHROUGH_CHILD_ENV: "1"}
    return subprocess.run(
        [sys.executable, "-S", "-c", _PLAYTHROUGH_CHILD, str(root)],
        cwd=str(root),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        env=env,
    )


def _parse_last_json(stdout: str) -> Any:
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError("playthrough child produced no JSON")


def build_gba_playthrough_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    root_path = _root_dir(root)
    cp = _run_child(root_path)
    if cp.returncode != 0:
        body: dict[str, Any] = {
            "version": PLAYTHROUGH_REGRESSION_VERSION,
            "stage_name": PLAYTHROUGH_STAGE_NAME,
            "ok": False,
            "command_count": 0,
            "all_steps_ok": False,
            "trace": (),
            "state_summary": {},
            "command_hashes": {},
            "entries": (),
            "mismatches": (f"child failed rc={cp.returncode}: {((cp.stderr or '') + (cp.stdout or ''))[-500:]}",),
        }
        body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
        return body
    data = _parse_last_json(cp.stdout)
    if not isinstance(data, dict):
        raise ValueError("playthrough child JSON root must be an object")
    data.setdefault("version", PLAYTHROUGH_REGRESSION_VERSION)
    data.setdefault("stage_name", PLAYTHROUGH_STAGE_NAME)
    mismatches: list[str] = []
    if not bool(data.get("all_steps_ok", False)):
        bad = [row.get("id") for row in data.get("trace", ()) if isinstance(row, Mapping) and not bool(row.get("ok", False))]
        mismatches.append(f"playthrough steps failed: {bad}")
    if int(data.get("command_count", 0)) < 10:
        mismatches.append(f"command_count too low: {data.get('command_count')}")
    entries = tuple(dict(e) for e in data.get("entries", ()) if isinstance(e, Mapping))
    if len(entries) < 4:
        mismatches.append("expected at least 4 playthrough corpus entries")
    data["entries"] = entries
    data["mismatches"] = tuple(str(v) for v in mismatches)
    data["ok"] = not mismatches
    data["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in data.items() if k != "manifest_sha256"})).hexdigest()
    return data


def verify_gba_playthrough_regression(manifest: Mapping[str, Any] | None = None) -> GbaPlaythroughRegressionReport:
    data = build_gba_playthrough_regression_manifest() if manifest is None else dict(manifest)
    mismatches = list(data.get("mismatches", ()) or [])
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_PLAYTHROUGH_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing playthrough entry")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1
    return GbaPlaythroughRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", PLAYTHROUGH_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", PLAYTHROUGH_STAGE_NAME)),
        command_count=int(data.get("command_count", 0)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_PLAYTHROUGH_HASHES),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        manifest_sha256=str(data.get("manifest_sha256", "")),
    )


def describe_gba_playthrough_regression(report_or_manifest: GbaPlaythroughRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_playthrough_regression_manifest()
        report = verify_gba_playthrough_regression(manifest)
    elif isinstance(report_or_manifest, GbaPlaythroughRegressionReport):
        report = report_or_manifest
        manifest = build_gba_playthrough_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_playthrough_regression(manifest)
    lines = [
        f"GBA CLI command playthrough regression v{report.version}: ok={bool(report.ok)} "
        f"commands={report.command_count} entries={report.entry_count} "
        f"expected={report.matched_expected_count}/{report.expected_count} "
        f"sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_playthrough_regression(path: str | Path, *, root: str | Path | None = None) -> str:
    manifest = build_gba_playthrough_regression_manifest(root)
    Path(path).write_text(json.dumps(_json_safe(manifest), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_playthrough_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("playthrough regression root must be a JSON object")
    return data


def playthrough_regression_surface() -> dict[str, Any]:
    return {
        "version": PLAYTHROUGH_REGRESSION_VERSION,
        "stage_name": PLAYTHROUGH_STAGE_NAME,
        "cli_command_playthrough_regression_modeled": True,
        "expected_entry_count": len(EXPECTED_PLAYTHROUGH_HASHES),
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    manifest = build_gba_playthrough_regression_manifest()
    report = verify_gba_playthrough_regression(manifest)
    for line in describe_gba_playthrough_regression(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "PLAYTHROUGH_REGRESSION_VERSION",
    "PLAYTHROUGH_STAGE_NAME",
    "EXPECTED_PLAYTHROUGH_HASHES",
    "GbaPlaythroughRegressionReport",
    "build_gba_playthrough_regression_manifest",
    "verify_gba_playthrough_regression",
    "describe_gba_playthrough_regression",
    "write_gba_playthrough_regression",
    "read_gba_playthrough_regression",
    "playthrough_regression_surface",
]
