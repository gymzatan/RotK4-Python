"""All-scenario monthly / annual turn smoke regression for the GBA port.

This post-boundary quality fixture exercises the strategic turn layer over all
six playable GBA scenarios built by ``scenario_data.build_scenario``.  It is
intentionally source-only friendly: when neither an extracted asset pack nor the
GBA ROM image is available the manifest records a skipped result, so flat script
bundles can still execute the entrypoint.  When scenario data is available, each
scenario is advanced for a full year with every active force handled by COM,
including the year-boundary annual processors.

Passing ``--full-game`` runs the heavier completion fixture: each real GBA
scenario is isolated in its own child process, all active forces are handled by
COM, and the run must end with one force owning all 43 cities before the fixed
month budget expires.  The trace ``owned_count`` field is the total number of
non-neutral cities across all forces; only ``winner_city_ids`` belongs to the
single winning force.  Add ``--forbid-rom`` to make either fixture fail on any
ROM loader call and prove that the extracted asset pack is sufficient.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import json
import os
import subprocess
import sys

try:  # package layout
    from . import gba_assets as _assets
    from . import gba_runtime as _runtime
    from . import gba_playthrough_regression as _playthrough_regression
except Exception:  # standalone uploaded-file layout
    import gba_assets as _assets  # type: ignore
    import gba_runtime as _runtime  # type: ignore
    import gba_playthrough_regression as _playthrough_regression  # type: ignore

TURN_REGRESSION_VERSION = 1
TURN_REGRESSION_STAGE_NAME = "post_boundary_all_scenario_turn_smoke_v1"
TURN_REGRESSION_MONTHS_PER_SCENARIO = 12
TURN_REGRESSION_SCENARIO_COUNT = 6
FULL_GAME_REGRESSION_STAGE_NAME = "post_boundary_all_scenario_full_game_completion_v1"
FULL_GAME_REGRESSION_MAX_MONTHS = 600
FULL_GAME_REGRESSION_CITY_COUNT = 43

# Filled from the deterministic real-scenario run.  Verification is skipped when
# neither the extracted asset pack nor the GBA ROM is available, matching the
# rest of the source-friendly quality corpus.
EXPECTED_TURN_REGRESSION_HASHES: dict[str, tuple[int, str]] = {
    "all_scenario_turn_trace_json": (26529, "d23d05ee4a81e3e10eb0b343e91b6a1b0a0af8a72f1c5bbb5486f05b811bbad8"),
    "all_scenario_turn_summary_json": (30114, "3833a63c7c7641d47f6f2bc81ae8203561005180485cb553d4cc8ad0dff5b655"),
    "all_scenario_turn_snapshot_hashes_json": (481, "aecb9f3f1255f2ed3a558721aaec67f20058dfbd09608be4d0534a74447cfc63"),
    "all_scenario_turn_final_snapshots_concat": (212082, "dbee1ae529d67e04647edac47d7e639c64225f9034402816463e64c2c9fb8400"),
    "all_scenario_turn_rng_summary_json": (49034, "2e454f8e696e013441ea3b2499cb8ebe060ee27a71f2311657d117504fbdeed7"),
}
EXPECTED_FULL_GAME_REGRESSION_HASHES: dict[str, tuple[int, str]] = {
    "full_game_completion_summary_json": (4200, "e6501cfdbf1c01601fc91fdcc5cec6a409dec0438acb693305dd19ac97062faf"),
    "full_game_completion_trace_json": (40666, "500efa6dd4df41c6b10acdb67abb5dd4fa2da28692cc1022a3c3f09745c3ecae"),
    "full_game_completion_snapshot_hashes_json": (481, "708eb05d2bda3c3cc9ec7618bce584a110eaf95bf1b5142501975353dd374a54"),
    "full_game_completion_final_snapshots_concat": (212082, "0eee06aa2b07b1b74ca875c6d485e6d77ce5d11c9bf390cc1b2ab53178cdcdf0"),
    "full_game_completion_rng_summary_json": (391699, "98fc43d296b5afd3b9d69dbdaff5dd2a11f536f8b8703f1d7e2de6118d26965a"),
}


@dataclass(frozen=True)
class GbaTurnRegressionReport:
    ok: bool
    available: bool
    version: int
    stage_name: str
    scenario_count: int
    month_count: int
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""
    manifest_sha256: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaFullGameRegressionReport:
    ok: bool
    available: bool
    version: int
    stage_name: str
    scenario_count: int
    completed_count: int
    max_month_count: int
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""
    manifest_sha256: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, memoryview):
        return {"__bytes__": value.tobytes().hex()}
    if hasattr(value, "as_dict") and callable(getattr(value, "as_dict")):
        return _json_safe(value.as_dict())
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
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


def _rom_available() -> tuple[bool, str]:
    if _assets.extracted_assets_available():
        return True, ""
    try:
        _runtime.load_gba_rom_bytes()
        return True, ""
    except FileNotFoundError as exc:
        return False, str(exc)
    except Exception as exc:
        return False, repr(exc)


_SETUP_PREFIX = _playthrough_regression._PLAYTHROUGH_CHILD.split("S = importlib.import_module", 1)[0]

_TURN_CHILD = _SETUP_PREFIX + r'''
import os
S = importlib.import_module(f'{PKG}.data.structures')
N = importlib.import_module(f'{PKG}.data.normalize')
RUNTIME = importlib.import_module(f'{PKG}.data.gba_runtime')
SNAP = importlib.import_module(f'{PKG}.data.gba_snapshot')
TM = importlib.import_module(f'{PKG}.game.turn_manager')
RNG = sys.modules[f'{PKG}.data.rom_rng'].rng
sys.modules.pop(f'{PKG}.data.scenario_data', None)
SCENARIO = importlib.import_module(f'{PKG}.data.scenario_data')

if os.environ.get('GBA_TURN_REGRESSION_FORBID_ROM') == '1':
    def _forbid_rom_load(*_args, **_kwargs):
        raise AssertionError('turn regression attempted ROM load while extracted assets were required')
    for module_obj, attr_name in (
        (RUNTIME, 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_runtime', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_profile', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_force_runtime', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_runtime_codec', None), 'load_gba_rom'),
    ):
        if module_obj is not None and hasattr(module_obj, attr_name):
            setattr(module_obj, attr_name, _forbid_rom_load)

SCENARIO_YEARS = [189, 194, 201, 208, 221, 235]
SCENARIO_MONTHS_PER_SCENARIO = 12


def _safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return int(default)


def _force_city_ids(state, fid):
    return sorted(int(c.id) for c in state.cities if int(getattr(c, 'force_id', -1)) == int(fid))


def _make_officer(oid, force_id, city_id, scenario_id, ordinal, *, ruler=False):
    base = (scenario_id * 17 + ordinal * 7 + int(oid)) % 37
    return S.Officer(
        id=int(oid),
        name=f'Q04_{scenario_id}_{oid:03d}',
        name_ch=f'Q04_{scenario_id}_{oid:03d}',
        leadership=70 + (base % 25) if ruler else 52 + (base % 35),
        martial=64 + (base % 30) if ruler else 45 + (base % 45),
        intelligence=60 + ((base * 3) % 35),
        politics=62 + ((base * 5) % 30),
        charm=58 + ((base * 7) % 35),
        infantry=65,
        archers=55,
        cavalry=50,
        naval=35,
        ambition=base % 15,
        loyalty_base=5 + (base % 7),
        force_id=int(force_id),
        city_id=int(city_id),
        loyalty=100 if ruler else 76 + (base % 20),
        age=30 + (base % 20),
        birth_year=0,
        death_year=0,
        unit_soldiers=1400 + ((base + ordinal) % 16) * 100,
        morale=70 + (base % 25),
        training=68 + (base % 25),
        compatibility=(75 + base) % 150,
        civil_experience=20 + base,
        profile_family_id=base & 0xFF,
        profile_personality_byte=((base << 1) & 0xFF),
        profile_hidden_traits_word=(base * 0x111) & 0xFFFF,
        gba_profile_index=int(oid) - 1 if 1 <= int(oid) <= 400 else -1,
    )


def _repair_state_for_turns(state, scenario_id):
    used = set()
    next_oid = 1
    state.scenario_id = int(scenario_id)
    state.current_year = SCENARIO_YEARS[int(scenario_id)]
    state.current_month = 12
    state.current_turn = 0
    state.runtime_flags_02013500 = int(getattr(state, 'runtime_flags_02013500', 0)) | 0x40

    for force in state.forces:
        force.cities = _force_city_ids(state, int(force.id))
        if force.cities:
            force.capital_city_id = int(force.cities[0])
            if int(getattr(force, 'head_city_id', -1)) < 0:
                force.head_city_id = int(force.cities[0])
        force.officers = []
        force.ruler_id = -1
        if not getattr(force, 'name', ''):
            force.name = f'F{int(force.id):02d}'

    officers = []
    for force in state.forces:
        if not force.cities:
            continue
        fid = int(force.id)
        raw_head = _safe_int(getattr(force, 'head_officer_id', -1), -1)
        if not (1 <= raw_head <= 400) or raw_head in used:
            while next_oid in used:
                next_oid += 1
            raw_head = next_oid
        used.add(raw_head)
        ruler_city = int(getattr(force, 'head_city_id', -1)) if int(getattr(force, 'head_city_id', -1)) >= 0 else int(force.cities[0])
        if ruler_city not in force.cities:
            ruler_city = int(force.cities[0])
        ruler = _make_officer(raw_head, fid, ruler_city, int(scenario_id), len(officers), ruler=True)
        officers.append(ruler)
        force.ruler_id = raw_head
        force.head_officer_id = raw_head
        force.officers.append(raw_head)

        for cid in force.cities:
            city = state.get_city(int(cid))
            if city is None:
                continue
            city.stationed_officers = []
            city.governor_id = raw_head if int(cid) == ruler_city else -1
            if int(cid) == ruler_city:
                city.stationed_officers.append(raw_head)
            if int(getattr(city, 'gold', 0)) < 500:
                city.gold = 500 + 25 * int(scenario_id) + 10 * fid
            if int(getattr(city, 'food', 0)) < 500:
                city.food = 800 + 25 * int(scenario_id) + 10 * fid
            if int(getattr(city, 'draft_pool', 0)) < 800:
                city.draft_pool = 900 + 10 * fid
            if int(getattr(city, 'loyalty_people', 0)) <= 0:
                city.loyalty_people = 50 + (fid % 30)
            for _ in range(1 if int(cid) == ruler_city else 2):
                while next_oid in used:
                    next_oid += 1
                oid = next_oid
                used.add(oid)
                off = _make_officer(oid, fid, int(cid), int(scenario_id), len(officers), ruler=False)
                officers.append(off)
                force.officers.append(oid)
                city.stationed_officers.append(oid)
                if int(getattr(city, 'governor_id', -1)) < 0:
                    city.governor_id = oid
        # Keep at least two officers per active force for COM choices.
        if len(force.officers) < 2:
            cid = int(force.cities[0])
            city = state.get_city(cid)
            while next_oid in used:
                next_oid += 1
            oid = next_oid
            used.add(oid)
            off = _make_officer(oid, fid, cid, int(scenario_id), len(officers), ruler=False)
            officers.append(off)
            force.officers.append(oid)
            if city is not None:
                city.stationed_officers.append(oid)

    # Add one low-loyalty officer and one search/secret-agent pending task in the
    # first two active forces so annual/monthly tails are exercised deterministically.
    active = [f for f in state.forces if f.cities]
    if active:
        f0 = active[0]
        c0 = state.get_city(int(f0.cities[0]))
        if c0 is not None:
            off0 = state.get_officer(int(f0.officers[-1])) if f0.officers else None
            if off0 is not None:
                off0.loyalty = 250
                off0.assigned_area_id = 0
                off0.status_b03 = 0x77
                off0.status_b04 = 0x22
    if len(active) > 1:
        f1 = active[1]
        c1 = state.get_city(int(f1.cities[0]))
        if c1 is not None:
            off1 = state.get_officer(int(f1.officers[-1])) if f1.officers else None
            if off1 is not None:
                off1.assigned_area_id = 1
                off1.status_b03 = 0x66
                off1.status_b04 = 0x22

    state.officers = officers
    # Backfill city stationed lists now that state.get_officer works.
    for city in state.cities:
        ids = []
        for oid in list(getattr(city, 'stationed_officers', []) or []):
            if oid not in ids:
                ids.append(int(oid))
        city.stationed_officers = ids
    N.normalize_state(state)
    return state


def _state_summary(state, scenario_id, month_records):
    active_forces = [f for f in state.forces if f.is_alive]
    owned_cities = [c for c in state.cities if int(getattr(c, 'force_id', -1)) >= 0]
    officers = [o for o in state.officers if bool(getattr(o, 'is_alive', True))]
    return {
        'scenario_id': int(scenario_id),
        'year': int(state.current_year),
        'month': int(state.current_month),
        'turn': int(state.current_turn),
        'active_force_count': len(active_forces),
        'owned_city_count': len(owned_cities),
        'officer_count': len(officers),
        'total_gold': sum(_safe_int(getattr(c, 'gold', 0)) for c in state.cities),
        'total_food': sum(_safe_int(getattr(c, 'food', 0)) for c in state.cities),
        'total_population_100': sum(_safe_int(getattr(c, 'population', 0)) for c in state.cities),
        'merchant_seed_year': _safe_int(getattr(state, 'merchant_seed_year', 0)),
        'merchant_seed_month': _safe_int(getattr(state, 'merchant_seed_month', 0)),
        'annual_history_count': len(getattr(state, 'gba_annual_processing_history', []) or []),
        'search_history_count': len(getattr(state, 'gba_search_result_history', []) or []),
        'secret_agent_history_count': len(getattr(state, 'gba_secret_agent_report_history', []) or []),
        'rebellion_history_count': len(getattr(state, 'gba_d0_rebellion_history', []) or []),
        'desertion_history_count': len(getattr(state, 'gba_d0_desertion_history', []) or []),
        'last_com_history_count': len(getattr(state, 'gba_last_strategic_com_history', []) or []),
        'month_records': month_records,
    }


def _prepare_real_state_for_turns(state, scenario_id):
    state.scenario_id = int(scenario_id)
    state.runtime_flags_02013500 = int(getattr(state, 'runtime_flags_02013500', 0)) | 0x40
    for active_force in list(getattr(state, 'forces', []) or []):
        if not bool(getattr(active_force, 'is_alive', False)):
            continue
        for cid in list(getattr(active_force, 'cities', []) or []):
            city = state.get_city(int(cid))
            if city is None:
                continue
            city.gold = max(int(getattr(city, 'gold', 0)), 1500)
            city.food = max(int(getattr(city, 'food', 0)), 1500)
            city.draft_pool = max(int(getattr(city, 'draft_pool', 0)), 180)
            city.horses = max(int(getattr(city, 'horses', 0)), 120)
            city.crossbows = max(int(getattr(city, 'crossbows', 0)), 120)
        for oid in list(getattr(active_force, 'officers', []) or []):
            officer = state.get_officer(int(oid))
            if officer is None:
                continue
            officer.unit_soldiers = max(int(getattr(officer, 'unit_soldiers', 0)), 1200)
            officer.morale = max(int(getattr(officer, 'morale', 0)), 70)
            officer.training = max(int(getattr(officer, 'training', 0)), 70)
    active = [force for force in list(getattr(state, 'forces', []) or []) if bool(getattr(force, 'is_alive', False))]
    if active:
        f0 = active[0]
        if list(getattr(f0, 'officers', []) or []):
            off0 = state.get_officer(int(f0.officers[-1]))
            if off0 is not None:
                off0.loyalty = 250
                off0.assigned_area_id = 0
                off0.status_b03 = 0x77
                off0.status_b04 = 0x22
    if len(active) > 1:
        f1 = active[1]
        if list(getattr(f1, 'officers', []) or []):
            off1 = state.get_officer(int(f1.officers[-1]))
            if off1 is not None:
                off1.assigned_area_id = 1
                off1.status_b03 = 0x66
                off1.status_b04 = 0x22
    N.normalize_state(state)
    return state


def _run_one_scenario(scenario_id):
    state = SCENARIO.build_scenario(int(scenario_id))
    _prepare_real_state_for_turns(state, int(scenario_id))
    start_year = int(state.current_year)
    start_month = int(state.current_month)
    active_ids = [int(f.id) for f in state.forces if f.is_alive]
    tm = TM.TurnManager(state, player_force_ids=[], notify_fn=lambda msg: None)
    month_records = []
    snapshots = []
    for step in range(SCENARIO_MONTHS_PER_SCENARIO):
        before = {
            'year': int(state.current_year),
            'month': int(state.current_month),
            'turn': int(state.current_turn),
            'gold': sum(_safe_int(getattr(c, 'gold', 0)) for c in state.cities),
            'food': sum(_safe_int(getattr(c, 'food', 0)) for c in state.cities),
        }
        tm.process_turn()
        payload = SNAP.build_gba_main_snapshot_payload(state)
        snapshots.append(payload)
        month_records.append({
            'step': int(step),
            'before': before,
            'after': {
                'year': int(state.current_year),
                'month': int(state.current_month),
                'turn': int(state.current_turn),
                'gold': sum(_safe_int(getattr(c, 'gold', 0)) for c in state.cities),
                'food': sum(_safe_int(getattr(c, 'food', 0)) for c in state.cities),
                'merchant_nonzero_city_count': sum(1 for c in state.cities if _safe_int(getattr(c, 'merchant_bits', 0)) != 0),
                'annual_history_count': len(getattr(state, 'gba_annual_processing_history', []) or []),
                'last_com_history_count': len(getattr(state, 'gba_last_strategic_com_history', []) or []),
                'last_rebellion_count': len(getattr(state, 'gba_last_d0_rebellion_events', []) or []),
                'last_desertion_count': len(getattr(state, 'gba_last_d0_desertion_events', []) or []),
            },
            'snapshot_sha256': hashlib.sha256(payload).hexdigest(),
        })
    summary = _state_summary(state, scenario_id, month_records)
    summary['start_year'] = start_year
    summary['start_month'] = start_month
    summary['com_force_count'] = len(active_ids)
    summary['player_force_count'] = 0
    summary['real_profile_name_sample'] = [
        str(getattr(off, 'name', ''))
        for off in list(getattr(state, 'officers', []) or [])[:8]
    ]
    return {
        'scenario_id': int(scenario_id),
        'summary': summary,
        'final_snapshot': snapshots[-1] if snapshots else b'',
    }

results = [_run_one_scenario(sid) for sid in range(6)]
trace = []
for item in results:
    trace.extend(item['summary']['month_records'])
summaries = [item['summary'] for item in results]
snapshot_hashes = {
    f"scenario_{item['scenario_id']}": hashlib.sha256(item['final_snapshot']).hexdigest()
    for item in results
}
concat_snapshots = b''.join(item['final_snapshot'] for item in results)
rng_trace = getattr(RNG, 'calls', [])
rng_summary = {
    'call_count': len(rng_trace),
    'first_64': rng_trace[:64],
    'last_16': rng_trace[-16:],
    'first_128': rng_trace[:128],
    'last_32': rng_trace[-32:],
    'stride_257': [dict(row, original_index=i) for i, row in enumerate(rng_trace) if i % 257 == 0],
}
entries = [
    {'name': 'all_scenario_turn_trace_json', 'kind': 'all_scenario_turn_smoke', 'payload': json.dumps(trace, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')},
    {'name': 'all_scenario_turn_summary_json', 'kind': 'all_scenario_turn_smoke', 'payload': json.dumps(summaries, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')},
    {'name': 'all_scenario_turn_snapshot_hashes_json', 'kind': 'all_scenario_turn_smoke', 'payload': json.dumps(snapshot_hashes, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')},
    {'name': 'all_scenario_turn_final_snapshots_concat', 'kind': 'snapshot_payload', 'payload': concat_snapshots},
    {'name': 'all_scenario_turn_rng_summary_json', 'kind': 'rng_trace_summary', 'payload': json.dumps(rng_summary, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')},
]
entry_dicts = []
for e in entries:
    raw = bytes(e['payload'])
    entry_dicts.append({
        'name': e['name'],
        'kind': e['kind'],
        'size': len(raw),
        'sha256_hex': hashlib.sha256(raw).hexdigest(),
        'metadata': {'scenario_count': 6, 'months_per_scenario': SCENARIO_MONTHS_PER_SCENARIO},
    })
body = {
    'schema_version': 1,
    'stage_name': 'post_boundary_all_scenario_turn_smoke_v1',
    'rom_available': True,
    'scenario_count': 6,
    'month_count': 6 * SCENARIO_MONTHS_PER_SCENARIO,
    'all_months_ok': all(len(s['month_records']) == SCENARIO_MONTHS_PER_SCENARIO for s in summaries),
    'annual_triggered_count': sum(1 for s in summaries if int(s.get('annual_history_count', 0)) > 0),
    'com_executed_count': sum(
        1 for s in summaries
        if any(int(m.get('after', {}).get('last_com_history_count', 0)) > 0 for m in s.get('month_records', ()))
    ),
    'entries': entry_dicts,
    'summaries': summaries,
    'rng_call_count': len(rng_trace),
    'rng_summary': rng_summary,
}
body['manifest_sha256'] = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
print(json.dumps(body, ensure_ascii=False, sort_keys=True))
'''


_FULL_GAME_CHILD = _SETUP_PREFIX + r'''
import hashlib, json, os, sys
RUNTIME = importlib.import_module(f'{PKG}.data.gba_runtime')
SNAP = importlib.import_module(f'{PKG}.data.gba_snapshot')
TM = importlib.import_module(f'{PKG}.game.turn_manager')
RNG = sys.modules[f'{PKG}.data.rom_rng'].rng
sys.modules.pop(f'{PKG}.data.scenario_data', None)
SCENARIO = importlib.import_module(f'{PKG}.data.scenario_data')

if os.environ.get('GBA_TURN_REGRESSION_FORBID_ROM') == '1':
    def _forbid_rom_load(*_args, **_kwargs):
        raise AssertionError('full-game regression attempted ROM load while extracted assets were required')
    for module_obj, attr_name in (
        (RUNTIME, 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_runtime', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_profile', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_force_runtime', None), 'load_gba_rom_bytes'),
        (getattr(SCENARIO, '_runtime_codec', None), 'load_gba_rom'),
    ):
        if module_obj is not None and hasattr(module_obj, attr_name):
            setattr(module_obj, attr_name, _forbid_rom_load)

scenario_id = int(sys.argv[2])
max_months = int(sys.argv[3])
if hasattr(RNG, 'set_seed32'):
    RNG.set_seed32(0x4A17C0DE + scenario_id * 0x101)
state = SCENARIO.build_scenario(scenario_id)
tm = TM.TurnManager(state, player_force_ids=[])

def _alive_force_ids():
    return [int(f.id) for f in state.forces if bool(getattr(f, 'is_alive', False))]

def _neutral_city_ids():
    return [int(c.id) for c in state.cities if int(getattr(c, 'force_id', -1)) < 0]

def _owned_city_ids():
    return [int(c.id) for c in state.cities if int(getattr(c, 'force_id', -1)) >= 0]

def _force_city_ids(fid):
    return [int(c.id) for c in state.cities if int(getattr(c, 'force_id', -1)) == int(fid)]

def _active_officer_ids(fid):
    return [
        int(o.id) for o in state.officers
        if int(getattr(o, 'force_id', -1)) == int(fid)
        and not bool(getattr(o, 'is_captured', False))
        and bool(getattr(o, 'is_alive', True))
    ]

def _history_action(row):
    if not isinstance(row, dict):
        return ''
    decision = row.get('decision', {})
    if isinstance(decision, dict):
        action = str(decision.get('action', '') or '')
        if action:
            return action
    return str(row.get('action', '') or '')

trace = []
action_counts = {}
completed_month = -1
final_snapshot = b''
last_alive = _alive_force_ids()
last_owned_count = len(_owned_city_ids())
for month in range(max_months):
    tm.process_turn()
    month_actions = {}
    for force in list(getattr(state, 'forces', []) or []):
        for row in list(getattr(force, 'gba_last_strategic_com_history', []) or []):
            action = _history_action(row)
            if not action:
                continue
            action_counts[action] = action_counts.get(action, 0) + 1
            month_actions[action] = month_actions.get(action, 0) + 1
    alive = _alive_force_ids()
    neutral = _neutral_city_ids()
    owned_count = len(_owned_city_ids())
    if (
        month == 0
        or (month + 1) % 12 == 0
        or alive != last_alive
        or owned_count != last_owned_count
        or len(alive) == 1
    ):
        trace.append({
            'month': month + 1,
            'date': [int(getattr(state, 'current_year', 0)), int(getattr(state, 'current_month', 0))],
            'alive_force_ids': alive,
            'owned_count': owned_count,
            'neutral_count': len(neutral),
            'month_actions': month_actions,
        })
    last_alive = list(alive)
    last_owned_count = int(owned_count)
    if len(alive) == 1 and len(_force_city_ids(int(alive[0]))) == len(state.cities):
        completed_month = month + 1
        final_snapshot = SNAP.build_gba_main_snapshot_payload(state)
        break
else:
    final_snapshot = SNAP.build_gba_main_snapshot_payload(state)

alive = _alive_force_ids()
winner_force_id = int(alive[0]) if len(alive) == 1 else -1
rng_trace = list(getattr(RNG, 'calls', []) or [])
result = {
    'scenario_id': scenario_id,
    'completed': completed_month >= 0,
    'months_run': completed_month if completed_month >= 0 else max_months,
    'date': [int(getattr(state, 'current_year', 0)), int(getattr(state, 'current_month', 0))],
    'winner_force_id': winner_force_id,
    'alive_force_ids': alive,
    'owned_count': len(_owned_city_ids()),
    'neutral_city_ids': _neutral_city_ids(),
    'winner_city_ids': _force_city_ids(winner_force_id) if winner_force_id >= 0 else [],
    'winner_officer_ids': _active_officer_ids(winner_force_id) if winner_force_id >= 0 else [],
    'action_counts': action_counts,
    'trace': trace,
    'final_snapshot_sha256': hashlib.sha256(final_snapshot).hexdigest(),
    'final_snapshot_hex': final_snapshot.hex(),
    'rng_summary': {
        'call_count': len(rng_trace),
        'first_32': rng_trace[:32],
        'last_16': rng_trace[-16:],
        'stride_257': [dict(row, original_index=i) for i, row in enumerate(rng_trace) if i % 257 == 0],
    },
}
print(json.dumps(result, ensure_ascii=False, sort_keys=True))
'''


def _run_turn_child(root: str | Path | None = None, *, forbid_rom: bool = False) -> dict[str, Any]:
    root_path = Path(__file__).resolve().parent if root is None else Path(root)
    env = dict(os.environ)
    if forbid_rom:
        env["GBA_TURN_REGRESSION_FORBID_ROM"] = "1"
    proc = subprocess.run(
        [sys.executable, "-S", "-c", _TURN_CHILD, str(root_path)],
        cwd=str(root_path),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"turn regression child failed rc={proc.returncode}: {proc.stderr[-2000:] or proc.stdout[-2000:]}")
    return json.loads(proc.stdout)


def _run_full_game_child(
    root: str | Path | None,
    scenario_id: int,
    *,
    max_months: int = FULL_GAME_REGRESSION_MAX_MONTHS,
    forbid_rom: bool = False,
) -> dict[str, Any]:
    root_path = Path(__file__).resolve().parent if root is None else Path(root)
    env = dict(os.environ)
    if forbid_rom:
        env["GBA_TURN_REGRESSION_FORBID_ROM"] = "1"
    proc = subprocess.run(
        [sys.executable, "-S", "-c", _FULL_GAME_CHILD, str(root_path), str(int(scenario_id)), str(int(max_months))],
        cwd=str(root_path),
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=900,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"full-game regression child scenario={scenario_id} failed rc={proc.returncode}: "
            f"{proc.stderr[-2000:] or proc.stdout[-2000:]}"
        )
    return json.loads(proc.stdout)


def build_gba_turn_regression_manifest(root: str | Path | None = None, *, include_rom: bool = True, forbid_rom: bool = False) -> dict[str, Any]:
    available, skipped = _rom_available() if include_rom else (False, "ROM-backed turn smoke disabled")
    if not available:
        body = {
            "schema_version": TURN_REGRESSION_VERSION,
            "stage_name": TURN_REGRESSION_STAGE_NAME,
            "rom_available": False,
            "skipped_reason": skipped,
            "scenario_count": 0,
            "month_count": 0,
            "all_months_ok": True,
            "annual_triggered_count": 0,
            "com_executed_count": 0,
            "entries": [],
            "summaries": [],
            "rng_call_count": 0,
        }
        body["manifest_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
        return body
    return _run_turn_child(root, forbid_rom=bool(forbid_rom))


def build_gba_full_game_regression_manifest(
    root: str | Path | None = None,
    *,
    include_rom: bool = True,
    forbid_rom: bool = False,
    max_months: int = FULL_GAME_REGRESSION_MAX_MONTHS,
    progress: bool = False,
) -> dict[str, Any]:
    available, skipped = _rom_available() if include_rom else (False, "ROM-backed full-game smoke disabled")
    if not available:
        body = {
            "schema_version": TURN_REGRESSION_VERSION,
            "stage_name": FULL_GAME_REGRESSION_STAGE_NAME,
            "rom_available": False,
            "skipped_reason": skipped,
            "scenario_count": 0,
            "completed_count": 0,
            "max_month_count": 0,
            "all_scenarios_completed": True,
            "entries": [],
            "summaries": [],
            "traces": [],
            "rng_summaries": [],
        }
        body["manifest_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
        return body

    results: list[dict[str, Any]] = []
    for sid in range(TURN_REGRESSION_SCENARIO_COUNT):
        if progress:
            print(
                f"[full-game] scenario {sid}/{TURN_REGRESSION_SCENARIO_COUNT - 1} start "
                f"budget={int(max_months)} forbid_rom={bool(forbid_rom)}",
                flush=True,
            )
        item = _run_full_game_child(root, sid, max_months=int(max_months), forbid_rom=bool(forbid_rom))
        results.append(item)
        if progress:
            print(
                f"[full-game] scenario {sid} done completed={bool(item.get('completed', False))} "
                f"months={int(item.get('months_run', 0))} winner={int(item.get('winner_force_id', -1))} "
                f"owned={int(item.get('owned_count', 0))} neutral={len(tuple(item.get('neutral_city_ids', ()) or ()))}",
                flush=True,
            )
    summaries = [
        {k: v for k, v in dict(item).items() if k not in ("trace", "final_snapshot_hex", "rng_summary")}
        for item in results
    ]
    traces = [
        {"scenario_id": int(item.get("scenario_id", -1)), "trace": item.get("trace", [])}
        for item in results
    ]
    rng_summaries = [
        {"scenario_id": int(item.get("scenario_id", -1)), "rng_summary": item.get("rng_summary", {})}
        for item in results
    ]
    snapshot_hashes = {
        f"scenario_{int(item.get('scenario_id', -1))}": str(item.get("final_snapshot_sha256", ""))
        for item in results
    }
    concat_snapshots = b"".join(bytes.fromhex(str(item.get("final_snapshot_hex", ""))) for item in results)
    entries = [
        _entry("full_game_completion_summary_json", "full_game_completion", _stable_json_bytes(summaries), max_months=int(max_months)),
        _entry("full_game_completion_trace_json", "full_game_completion", _stable_json_bytes(traces), max_months=int(max_months)),
        _entry("full_game_completion_snapshot_hashes_json", "full_game_completion", _stable_json_bytes(snapshot_hashes), max_months=int(max_months)),
        _entry("full_game_completion_final_snapshots_concat", "snapshot_payload", concat_snapshots, max_months=int(max_months)),
        _entry("full_game_completion_rng_summary_json", "rng_trace_summary", _stable_json_bytes(rng_summaries), max_months=int(max_months)),
    ]
    body: dict[str, Any] = {
        "schema_version": TURN_REGRESSION_VERSION,
        "stage_name": FULL_GAME_REGRESSION_STAGE_NAME,
        "rom_available": True,
        "scenario_count": TURN_REGRESSION_SCENARIO_COUNT,
        "completed_count": sum(1 for item in results if bool(item.get("completed", False))),
        "max_month_count": max(int(item.get("months_run", 0)) for item in results) if results else 0,
        "month_budget": int(max_months),
        "all_scenarios_completed": all(bool(item.get("completed", False)) for item in results),
        "all_scenarios_have_single_winner": all(
            len(tuple(item.get("alive_force_ids", ()) or ())) == 1
            and int(item.get("winner_force_id", -1)) >= 0
            for item in results
        ),
        "entries": entries,
        "summaries": summaries,
        "traces": traces,
        "snapshot_hashes": snapshot_hashes,
        "rng_summaries": rng_summaries,
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
    return body


def verify_gba_turn_regression(manifest: Mapping[str, Any] | None = None) -> GbaTurnRegressionReport:
    data = build_gba_turn_regression_manifest() if manifest is None else dict(manifest)
    available = bool(data.get("rom_available", False))
    skipped = str(data.get("skipped_reason", ""))
    mismatches: list[str] = []
    matched = 0
    entries = {str(e.get("name")): dict(e) for e in data.get("entries", ()) if isinstance(e, Mapping)}
    if available:
        if int(data.get("scenario_count", 0)) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append(f"scenario_count {data.get('scenario_count')} != {TURN_REGRESSION_SCENARIO_COUNT}")
        expected_months = TURN_REGRESSION_SCENARIO_COUNT * TURN_REGRESSION_MONTHS_PER_SCENARIO
        if int(data.get("month_count", 0)) != expected_months:
            mismatches.append(f"month_count {data.get('month_count')} != {expected_months}")
        if not bool(data.get("all_months_ok", False)):
            mismatches.append("not all scenario month records completed")
        if int(data.get("annual_triggered_count", 0)) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append("annual processors did not trigger in every scenario")
        if int(data.get("com_executed_count", 0)) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append("COM executor did not run in every scenario")
        for name, (expected_size, expected_hash) in EXPECTED_TURN_REGRESSION_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"missing turn regression entry {name}")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name} size {entry.get('size')} != {expected_size}")
                continue
            if str(entry.get("sha256_hex", "")) != str(expected_hash):
                mismatches.append(f"{name} sha256 {entry.get('sha256_hex')} != {expected_hash}")
                continue
            matched += 1
    ok = len(mismatches) == 0
    return GbaTurnRegressionReport(
        ok=ok,
        available=available,
        version=TURN_REGRESSION_VERSION,
        stage_name=TURN_REGRESSION_STAGE_NAME,
        scenario_count=int(data.get("scenario_count", 0)),
        month_count=int(data.get("month_count", 0)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_TURN_REGRESSION_HASHES) if available else 0,
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
        skipped_reason=skipped,
        manifest_sha256=str(data.get("manifest_sha256", "")),
    )


def verify_gba_full_game_regression(manifest: Mapping[str, Any] | None = None) -> GbaFullGameRegressionReport:
    data = build_gba_full_game_regression_manifest() if manifest is None else dict(manifest)
    available = bool(data.get("rom_available", False))
    skipped = str(data.get("skipped_reason", ""))
    mismatches: list[str] = []
    matched = 0
    entries = {str(e.get("name")): dict(e) for e in data.get("entries", ()) if isinstance(e, Mapping)}
    if available:
        if int(data.get("scenario_count", 0)) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append(f"scenario_count {data.get('scenario_count')} != {TURN_REGRESSION_SCENARIO_COUNT}")
        if int(data.get("completed_count", 0)) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append(f"completed_count {data.get('completed_count')} != {TURN_REGRESSION_SCENARIO_COUNT}")
        if int(data.get("max_month_count", FULL_GAME_REGRESSION_MAX_MONTHS + 1)) > int(data.get("month_budget", FULL_GAME_REGRESSION_MAX_MONTHS)):
            mismatches.append("full-game completion exceeded configured month budget")
        if not bool(data.get("all_scenarios_completed", False)):
            mismatches.append("not all scenarios completed")
        if not bool(data.get("all_scenarios_have_single_winner", False)):
            mismatches.append("one or more full-game scenarios did not end with a single winner")
        for summary in data.get("summaries", ()) or ():
            if not isinstance(summary, Mapping):
                mismatches.append("non-mapping full-game scenario summary")
                continue
            sid = int(summary.get("scenario_id", -1))
            if len(tuple(summary.get("alive_force_ids", ()) or ())) != 1:
                mismatches.append(f"scenario {sid} did not finish with exactly one living force")
        for name, (expected_size, expected_hash) in EXPECTED_FULL_GAME_REGRESSION_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"missing full-game regression entry {name}")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name} size {entry.get('size')} != {expected_size}")
                continue
            if str(entry.get("sha256_hex", "")) != str(expected_hash):
                mismatches.append(f"{name} sha256 {entry.get('sha256_hex')} != {expected_hash}")
                continue
            matched += 1
    return GbaFullGameRegressionReport(
        ok=len(mismatches) == 0,
        available=available,
        version=TURN_REGRESSION_VERSION,
        stage_name=FULL_GAME_REGRESSION_STAGE_NAME,
        scenario_count=int(data.get("scenario_count", 0)),
        completed_count=int(data.get("completed_count", 0)),
        max_month_count=int(data.get("max_month_count", 0)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_FULL_GAME_REGRESSION_HASHES) if available else 0,
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
        skipped_reason=skipped,
        manifest_sha256=str(data.get("manifest_sha256", "")),
    )


def describe_gba_turn_regression(report: GbaTurnRegressionReport | Mapping[str, Any]) -> list[str]:
    data = report.as_dict() if isinstance(report, GbaTurnRegressionReport) else dict(report)
    if not bool(data.get("available", False)):
        return [
            f"GBA all-scenario turn regression v{int(data.get('version', 0))}: ok={bool(data.get('ok', False))} ROM-backed fixtures skipped",
            f"skipped_reason={data.get('skipped_reason', '')}",
        ]
    return [
        f"GBA all-scenario turn regression v{int(data.get('version', 0))}: ok={bool(data.get('ok', False))} "
        f"scenarios={int(data.get('scenario_count', 0))} months={int(data.get('month_count', 0))} "
        f"entries={int(data.get('entry_count', 0))} expected={int(data.get('matched_expected_count', 0))}/{int(data.get('expected_count', 0))}",
        f"manifest_sha256={data.get('manifest_sha256', '')}",
    ]


def describe_gba_full_game_regression(report: GbaFullGameRegressionReport | Mapping[str, Any]) -> list[str]:
    data = report.as_dict() if isinstance(report, GbaFullGameRegressionReport) else dict(report)
    if not bool(data.get("available", False)):
        return [
            f"GBA all-scenario full-game regression v{int(data.get('version', 0))}: ok={bool(data.get('ok', False))} ROM-backed fixtures skipped",
            f"skipped_reason={data.get('skipped_reason', '')}",
        ]
    return [
        f"GBA all-scenario full-game regression v{int(data.get('version', 0))}: ok={bool(data.get('ok', False))} "
        f"scenarios={int(data.get('scenario_count', 0))} completed={int(data.get('completed_count', 0))} "
        f"max_months={int(data.get('max_month_count', 0))} entries={int(data.get('entry_count', 0))} "
        f"expected={int(data.get('matched_expected_count', 0))}/{int(data.get('expected_count', 0))}",
        f"manifest_sha256={data.get('manifest_sha256', '')}",
    ]


def turn_regression_surface() -> dict[str, Any]:
    return {
        "all_scenario_turn_regression_modeled": True,
        "scenario_count": TURN_REGRESSION_SCENARIO_COUNT,
        "months_per_scenario": TURN_REGRESSION_MONTHS_PER_SCENARIO,
        "boundary_count": 0,
        "quality_plan_item": "Q04",
    }


def full_game_regression_surface() -> dict[str, Any]:
    return {
        "all_scenario_full_game_regression_modeled": True,
        "scenario_count": TURN_REGRESSION_SCENARIO_COUNT,
        "max_months": FULL_GAME_REGRESSION_MAX_MONTHS,
        "city_count": FULL_GAME_REGRESSION_CITY_COUNT,
        "native_full_game_completion_pending": False,
        "boundary_count": 0,
        "quality_plan_item": "Q04",
    }


def main() -> int:
    forbid_rom = "--forbid-rom" in sys.argv[1:]
    if "--full-game" in sys.argv[1:]:
        manifest = build_gba_full_game_regression_manifest(forbid_rom=forbid_rom, progress=True)
        report = verify_gba_full_game_regression(manifest)
        for line in describe_gba_full_game_regression(report):
            print(line)
        if bool(report.available):
            print(f"completed_count={int(manifest.get('completed_count', 0))} max_month_count={int(manifest.get('max_month_count', 0))}")
        if report.mismatches:
            for item in report.mismatches[:12]:
                print(f"- {item}")
        return 0 if report.ok else 1
    manifest = build_gba_turn_regression_manifest(forbid_rom=forbid_rom)
    report = verify_gba_turn_regression(manifest)
    for line in describe_gba_turn_regression(report):
        print(line)
    if bool(report.available):
        print(f"rng_call_count={int(manifest.get('rng_call_count', 0))}")
    if report.mismatches:
        for item in report.mismatches[:12]:
            print(f"- {item}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
