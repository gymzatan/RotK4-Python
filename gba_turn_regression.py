"""All-scenario monthly / annual turn smoke regression for the GBA port.

This post-boundary quality fixture exercises the strategic turn layer over all
six playable GBA scenarios built by ``scenario_data.build_scenario``.  It is
intentionally source-only friendly: when neither an extracted asset pack nor the
GBA ROM image is available the manifest records a skipped result, so flat script
bundles can still execute the entrypoint.  When scenario data is available, each
scenario is advanced for a full year with every active force handled by COM,
including the year-boundary annual processors.

Passing ``--full-game`` runs the heavier outcome fixture: each real GBA
scenario is isolated in its own child process and all active forces are handled
by COM for at most the fixed month budget.  Unification, elimination and timeout
are recorded outcomes rather than pass/fail criteria; verification still locks
the exact summaries, snapshots and RNG traces.  The trace ``owned_count`` field
is the total number of non-neutral cities across all forces; only
``winner_city_ids`` belongs to the sole surviving force when one exists.  Add
``--forbid-rom`` to make either fixture fail on any ROM loader call and prove
that the extracted asset pack is sufficient.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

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
TARGET_SLOT_REGRESSION_STAGE_NAME = "strategic_com_target_slot_long_run"
TARGET_SLOT_REGRESSION_MONTHS_PER_SCENARIO = 36
TARGET_SLOT_REGRESSION_SEED = 0x4A17C0DE

# Filled from the deterministic real-scenario run.  Verification is skipped when
# neither the extracted asset pack nor the GBA ROM is available, matching the
# rest of the source-friendly quality corpus.
EXPECTED_TURN_REGRESSION_HASHES: dict[str, tuple[int, str]] = {
    "all_scenario_turn_trace_json": (26481, "439c7c9faae55eb3a3125e10fda588508321c6afff5973fef27d71753c763966"),
    "all_scenario_turn_summary_json": (30058, "d3a136d7a17ae1f33cdf2426b502d2f715a2e1aff535125dc349963023c1c060"),
    "all_scenario_turn_snapshot_hashes_json": (481, "596ab5ab74b26aae7e57dde9625af2dc7b59ac3975784fbafcfa4f042371a2c3"),
    "all_scenario_turn_final_snapshots_concat": (212082, "e118f6eea9e9be799674434a241efe277f6f90ce0cc811c79e75e4959e672084"),
    "all_scenario_turn_rng_summary_json": (50626, "55a242b4c7bce70725187b294250e37ec477d2eb3aacbcf29d70248975624714"),
}
EXPECTED_FULL_GAME_REGRESSION_HASHES: dict[str, tuple[int, str]] = {
    "full_game_completion_summary_json": (2709, "a606cc64596c9d5ea5abd5d8115a1be1784996141ab3bc4b45ba20f1052b8a0e"),
    "full_game_completion_trace_json": (57604, "89069f350201c7758116b815dbcedb8bff50f758d99df160ad8cf5f4abdd340c"),
    "full_game_completion_snapshot_hashes_json": (481, "aaf44d17c28a054df2456f14be3397fce8826f8a9c0fea0f557f3912af7b1d5d"),
    "full_game_completion_final_snapshots_concat": (212082, "3c7cbdbdb269b241f83baad2d346f56e2f217d0c731a1e200236ae6a8f1a62ff"),
    "full_game_completion_rng_summary_json": (1955307, "8c2c0e15e3a813e4e990af531e8a4258217e2717e9d45bf0540f22b8d6d20156"),
}
EXPECTED_TARGET_SLOT_REGRESSION_HASHES: dict[str, tuple[int, str]] = {
    "target_slot_summary_json": (46535, "c66d2b9bc01056064ff65ad2ef6fb65fd3bb47f4f9287c95789bc6cc78195841"),
    "target_slot_monthly_trace_json": (3026777, "a2f335b831934385bddc5d51378f4183a25a3287f8d3f7c97c115d300068d890"),
    "target_slot_rng_requests_json": (8522321, "0a5a4363efa5999ab7ebd2d5b9e348efdc843ed18654b399a4a7e693d1b0837a"),
    "target_slot_load_checks_json": (12664, "5271526a75d636ed240e77e768f0b225b40594e51813956402365d4020c044a3"),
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


@dataclass(frozen=True)
class GbaTargetSlotRegressionReport:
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
    unexplained_change_count: int = 0
    raw_mismatch_count: int = 0
    stale_slot_count: int = 0
    initial_owned_chain_issue_count: int = 0
    owned_chain_issue_count: int = 0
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


class _StableJsonArrayDigest:
    """Hash a stable JSON array incrementally without retaining its elements."""

    def __init__(self) -> None:
        self._digest = sha256()
        self._size = 0
        self._count = 0
        self._finished = False
        self._feed(b"[")

    def _feed(self, raw: bytes) -> None:
        self._digest.update(raw)
        self._size += len(raw)

    def append(self, value: Any) -> None:
        if self._finished:
            raise RuntimeError("stable JSON array digest is already finished")
        if self._count:
            self._feed(b",")
        self._feed(_stable_json_bytes(value))
        self._count += 1

    def entry(self, name: str, kind: str, **metadata: Any) -> dict[str, Any]:
        if not self._finished:
            self._feed(b"]")
            self._finished = True
        return {
            "name": str(name),
            "kind": str(kind),
            "size": int(self._size),
            "sha256_hex": self._digest.hexdigest(),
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
        try:
            tm.process_turn()
        except Exception as exc:
            raise RuntimeError(
                f'turn regression scenario={scenario_id} step={step} '
                f'date={int(state.current_year)}/{int(state.current_month)} '
                f'active_force_id={int(getattr(state, "active_force_id", -1))}: {exc}'
            ) from exc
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


_TARGET_SLOT_CHILD = r'''
import hashlib, importlib, json, os, pathlib, sys

repo_root = pathlib.Path(sys.argv[1]).resolve()
runtime_root = repo_root / 'rom_free_csv_runtime'
sys.path.insert(0, str(runtime_root))
import run_game

asset_dir = run_game._resolve_asset_dir(None)
os.environ[run_game._assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
run_game._validate_game_data_pack(asset_dir)
run_game._install_package_shell()


class RecordingRomRng:
    def __init__(self, seed):
        self.seed = int(seed) & 0xFFFFFFFF
        self.calls = []

    def rand(self, n):
        n_i = int(n) & 0xFFFF
        if n_i == 0:
            value = 0
        else:
            self.seed = (1103515245 * self.seed + 12345) & 0xFFFFFFFF
            value = ((self.seed >> 16) & 0x7FFF) % n_i
        self.calls.append({'n': n_i, 'value': int(value)})
        return int(value)

    def randint(self, a, b):
        a_i, b_i = int(a), int(b)
        if b_i < a_i:
            a_i, b_i = b_i, a_i
        return a_i + self.rand(b_i - a_i + 1)

    def prob(self, pct):
        pct_i = max(0, min(100, int(pct)))
        return self.rand(100) < pct_i

    def get_seed32(self):
        return self.seed & 0xFFFFFFFF

    def set_seed32(self, value):
        self.seed = int(value) & 0xFFFFFFFF


scenario_id = int(sys.argv[2])
month_budget = int(sys.argv[3])
seed = int(sys.argv[4]) & 0xFFFFFFFF
rng_module = importlib.import_module(f'{run_game.PKG}.data.rom_rng')
RNG = RecordingRomRng(seed)
rng_module.rng = RNG
SCENARIO = importlib.import_module(f'{run_game.PKG}.data.scenario_data')
TM = importlib.import_module(f'{run_game.PKG}.game.turn_manager')
STRATEGIC = importlib.import_module(f'{run_game.PKG}.data.strategic_ai')
run_game._install_rom_forbid_hooks()


def _slot_value(force, attr):
    return int(getattr(force, attr, -1))


def _slot_rows(state):
    rows = {}
    for force in list(getattr(state, 'forces', []) or []):
        fid = int(getattr(force, 'id', -1))
        if not 0 <= fid < int(STRATEGIC.GBA_NORMAL_FORCE_COUNT):
            continue
        rows[fid] = {
            'force_id': fid,
            'alliance': _slot_value(force, 'com_alliance_target_force_slot'),
            'attack': _slot_value(force, 'com_attack_target_force_slot'),
        }
    return rows


def _owned_city_counts(state):
    counts = {}
    for force in list(getattr(state, 'forces', []) or []):
        fid = int(getattr(force, 'id', -1))
        if 0 <= fid < int(STRATEGIC.GBA_NORMAL_FORCE_COUNT):
            counts[fid] = 0
    for city in list(getattr(state, 'cities', []) or []):
        fid = int(getattr(city, 'force_id', -1))
        if fid >= 0:
            counts[fid] = counts.get(fid, 0) + 1
    return counts


def _raw_slot_mismatches(state):
    rows = []
    for force in list(getattr(state, 'forces', []) or []):
        fid = int(getattr(force, 'id', -1))
        if not 0 <= fid < int(STRATEGIC.GBA_NORMAL_FORCE_COUNT):
            continue
        raw = bytes(getattr(force, 'gba_runtime_raw_record', b'') or b'')
        if len(raw) <= 0x09:
            rows.append({'force_id': fid, 'reason': 'short_raw', 'raw_size': len(raw)})
            continue
        expected_alliance = 0xFF if _slot_value(force, 'com_alliance_target_force_slot') < 0 else _slot_value(force, 'com_alliance_target_force_slot') & 0xFF
        expected_attack = 0xFF if _slot_value(force, 'com_attack_target_force_slot') < 0 else _slot_value(force, 'com_attack_target_force_slot') & 0xFF
        if int(raw[0x08]) != expected_alliance or int(raw[0x09]) != expected_attack:
            rows.append({
                'force_id': fid,
                'alliance': _slot_value(force, 'com_alliance_target_force_slot'),
                'attack': _slot_value(force, 'com_attack_target_force_slot'),
                'raw_alliance': int(raw[0x08]),
                'raw_attack': int(raw[0x09]),
            })
    return rows


def _owned_chain_issues(state):
    city_table = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    runtime_a = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
    city_stride = int(STRATEGIC.GBA_CITY_RUNTIME_STRIDE)
    officer_stride = int(STRATEGIC.GBA_OFFICER_RUNTIME_A_STRIDE)
    head_offset = int(STRATEGIC.GBA_CITY_RUNTIME_HEAD_OWNED_OFFICER_OFFSET)
    officer_count = len(runtime_a) // officer_stride if officer_stride > 0 else 0
    rows = []
    member_city = {}
    for city in list(getattr(state, 'cities', []) or []):
        city_id = int(getattr(city, 'id', -1))
        base = city_id * city_stride
        if city_id < 0 or base + head_offset + 1 >= len(city_table):
            continue
        current = int(city_table[base + head_offset]) | (int(city_table[base + head_offset + 1]) << 8)
        path = []
        seen = set()
        while current != 0xFFFF:
            if current in seen:
                rows.append({'kind': 'cycle', 'city_id': city_id, 'path': list(path), 'repeated_officer_id': int(current)})
                break
            if not 1 <= current <= officer_count:
                rows.append({'kind': 'invalid_officer_id', 'city_id': city_id, 'path': list(path), 'officer_id': int(current), 'officer_count': officer_count})
                break
            seen.add(current)
            path.append(int(current))
            prior_city = member_city.get(int(current))
            if prior_city is not None and int(prior_city) != city_id:
                rows.append({'kind': 'duplicate_city_membership', 'city_id': city_id, 'prior_city_id': int(prior_city), 'officer_id': int(current), 'path': list(path)})
                break
            member_city[int(current)] = city_id
            officer = state.get_officer(int(current))
            if officer is None or int(getattr(officer, 'city_id', -1)) != city_id:
                rows.append({
                    'kind': 'officer_city_projection_mismatch',
                    'city_id': city_id,
                    'officer_id': int(current),
                    'officer_city_id': int(getattr(officer, 'city_id', -1)) if officer is not None else -1,
                    'path': list(path),
                })
                break
            start = (int(current) - 1) * officer_stride
            current = int(runtime_a[start]) | (int(runtime_a[start + 1]) << 8)
    return rows


def _owned_chain_memberships(state):
    city_table = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    runtime_a = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
    city_stride = int(STRATEGIC.GBA_CITY_RUNTIME_STRIDE)
    officer_stride = int(STRATEGIC.GBA_OFFICER_RUNTIME_A_STRIDE)
    head_offset = int(STRATEGIC.GBA_CITY_RUNTIME_HEAD_OWNED_OFFICER_OFFSET)
    officer_count = len(runtime_a) // officer_stride if officer_stride > 0 else 0
    memberships = {}
    for city in list(getattr(state, 'cities', []) or []):
        city_id = int(getattr(city, 'id', -1))
        base = city_id * city_stride
        if city_id < 0 or base + head_offset + 1 >= len(city_table):
            continue
        current = int(city_table[base + head_offset]) | (int(city_table[base + head_offset + 1]) << 8)
        seen = set()
        while current != 0xFFFF and current not in seen and 1 <= current <= officer_count:
            seen.add(current)
            memberships.setdefault(int(current), []).append(city_id)
            start = (int(current) - 1) * officer_stride
            current = int(runtime_a[start]) | (int(runtime_a[start + 1]) << 8)
    return memberships


def _stale_slots(state, slots):
    owned = _owned_city_counts(state)
    rows = []
    for fid, row in sorted(slots.items()):
        for slot in ('alliance', 'attack'):
            target = int(row[slot])
            if target < 0:
                continue
            target_force = state.get_force(target)
            target_head = int(getattr(target_force, 'head_city_id', -1)) if target_force is not None else -1
            if target_force is None or int(owned.get(target, 0)) == 0 or target_head < 0:
                rows.append({'force_id': int(fid), 'slot': slot, 'target_force_id': target, 'target_head_city_id': target_head, 'target_city_count': int(owned.get(target, 0))})
    return rows


def _history_rows(state, attr, start_index):
    return [
        dict(row) for row in list(getattr(state, attr, []) or [])
        if int(dict(row).get('history_index', -1)) >= int(start_index)
    ]


def _compact_planner(row):
    sub = dict(row.get('alliance_subplanner', {}) or {})
    return {
        'history_index': int(row.get('history_index', -1)),
        'force_id': int(row.get('current_force_id', -1)),
        'caller_addr': int(row.get('caller_addr', 0)),
        'caller_kind': str(row.get('caller_kind', '')),
        'year': int(row.get('year', -1)),
        'month': int(row.get('month', -1)),
        'rng_before': int(row.get('rng_call_index_before', -1)),
        'rng_after': int(row.get('rng_call_index_after', -1)),
        'executed': bool(row.get('executed', False)),
        'reason': str(row.get('reason', '')),
        'attack_before': int(row.get('attack_target_before', -1)),
        'attack_after': int(row.get('attack_target_after', row.get('attack_target_before', -1))),
        'alliance_before': int(row.get('alliance_target_before', -1)),
        'alliance_after': int(row.get('alliance_target_after', row.get('alliance_target_before', -1))),
        'selected_attack_target': int(row.get('selected_attack_target', -1)),
        'selected_alliance_target': int(sub.get('selected_alliance_target', -1)),
    }


def _compact_decision(row):
    decision = dict(row.get('decision', {}) or {})
    selector = dict(decision.get('war_target_selector', {}) or {})
    gate = dict(decision.get('war_gate', {}) or {})
    return {
        'history_index': int(row.get('history_index', -1)),
        'force_id': int(row.get('force_id', -1)),
        'year': int(row.get('year', -1)),
        'month': int(row.get('month', -1)),
        'rng_before': int(row.get('rng_call_index_before', -1)),
        'rng_after': int(row.get('rng_call_index_after', -1)),
        'alliance_slot': int(row.get('alliance_target_force_slot', -1)),
        'attack_slot': int(row.get('attack_target_force_slot', -1)),
        'action': str(decision.get('action', '')),
        'reason': str(decision.get('reason', '')),
        'selected_slot': str(selector.get('selected_slot', '')),
        'target_mode': int(selector.get('target_mode', -1)),
        'selected_target_force_id': int(selector.get('selected_target_force_id', -1)),
        'selector_target_force_head_city_id': int(row.get('selector_target_force_head_city_id', -1)),
        'decision_target_force_id': int(decision.get('target_force_id', -1)),
        'decision_target_city_id': int(decision.get('target_city_id', -1)),
        'decision_target_city_owner_id': int(row.get('decision_target_city_owner_id', -1)),
        'candidate_count_08062260': int(gate.get('candidate_count_mask_0x30', -1)),
        'source_candidate_count_0808f100': int(gate.get('source_candidate_count_0808f100', -1)),
        'max_source_soldiers_080a8724': int(gate.get('max_source_soldiers_080a8724', -1)),
    }


def _fresh_load_check(mode):
    local_rng = RecordingRomRng(seed ^ (0x5A5A0000 + int(mode)))
    fresh = SCENARIO.build_scenario(scenario_id)
    record = SCENARIO.configure_gba_scenario_history_mode_0808937c(fresh, int(mode), rng=local_rng)
    slots = _slot_rows(fresh)
    return {
        'history_mode': int(mode),
        'randomized': bool(dict(record).get('randomized', False)),
        'runtime_flag_0x10': bool(int(getattr(fresh, 'runtime_flags_02013500', 0)) & 0x10),
        'rng_request_count': len(local_rng.calls),
        'nonempty_alliance_slot_count': sum(1 for row in slots.values() if int(row['alliance']) >= 0),
        'nonempty_attack_slot_count': sum(1 for row in slots.values() if int(row['attack']) >= 0),
        'slot_rows': [slots[fid] for fid in sorted(slots)],
        'raw_mismatches': _raw_slot_mismatches(fresh),
    }


state = SCENARIO.build_scenario(scenario_id)
state.rng_seed = int(seed)
RNG.set_seed32(seed)
history_setup = SCENARIO.configure_gba_scenario_history_mode_0808937c(state, 0, rng=RNG)
tm = TM.TurnManager(state, player_force_ids=[], notify_fn=lambda _message: None)
initial_slots = _slot_rows(state)
initial_owned_chain_issues = _owned_chain_issues(state)
timeline = {(fid, slot): [int(row[slot])] for fid, row in initial_slots.items() for slot in ('alliance', 'attack')}
monthly_trace = []
cause_counts = {}
unexplained_changes = []
raw_mismatches = []
stale_slots_seen = []
invalid_selected_targets = []
owned_chain_issues = []

for step in range(month_budget):
    process_year = int(getattr(state, 'current_year', -1))
    process_month = int(getattr(state, 'current_month', -1))
    before_slots = _slot_rows(state)
    before_city_counts = _owned_city_counts(state)
    before_chain_memberships = _owned_chain_memberships(state)
    planner_start = int(getattr(state, 'gba_force_target_planner_history_index', 0) or 0)
    decision_start = int(getattr(state, 'gba_strategic_com_decision_history_index', 0) or 0)
    alliance_start = int(getattr(state, 'gba_alliance_apply_history_index', 0) or 0)
    rng_before = len(RNG.calls)
    try:
        tm.process_turn()
    except Exception as exc:
        neutral_officer_rows = []
        for city in list(getattr(state, 'cities', []) or []):
            if int(getattr(city, 'force_id', -1)) >= 0:
                continue
            cid = int(getattr(city, 'id', -1))
            residents = [
                {
                    'officer_id': int(getattr(officer, 'id', -1)),
                    'force_id': int(getattr(officer, 'force_id', -1)),
                    'captured': bool(getattr(officer, 'is_captured', False)),
                }
                for officer in list(getattr(state, 'officers', []) or [])
                if int(getattr(officer, 'city_id', -1)) == cid
            ]
            stationed = [int(value) for value in list(getattr(city, 'stationed_officers', []) or [])]
            if residents or stationed:
                neutral_officer_rows.append({'city_id': cid, 'residents': residents, 'stationed_officers': stationed})
        raise RuntimeError(
            f'target-slot process failed scenario={scenario_id} step={step} '
            f'date={process_year}/{process_month} '
            f'current_force_0201069c={int(getattr(state, "gba_strategic_com_current_force_byte_0201069c", -1))} '
            f'current_head_0201069e={int(getattr(state, "gba_global_0201069e", -1))} '
            f'neutral_officer_rows={neutral_officer_rows}'
        ) from exc
    rng_after = len(RNG.calls)
    month_chain_issues = _owned_chain_issues(state)
    owned_chain_issues.extend({'scenario_id': scenario_id, 'step': step, **row} for row in month_chain_issues)
    if month_chain_issues:
        capture_clear_history = [
            {
                'city_id': int(dict(row).get('city_id', -1)),
                'removed_officer_ids': list(dict(row).get('removed_officer_ids', ()) or ()),
            }
            for row in list(getattr(state, 'gba_battle_capture_city_owned_chain_clear_history_0808b7c4', []) or [])
        ]
        last_scene = dict(getattr(state, 'gba_last_battle_scene_loop', {}) or {})
        last_settlement = dict(last_scene.get('settlement', {}) or {})
        issue_city_ids = {int(row.get('city_id', -1)) for row in month_chain_issues}
        issue_officer_ids = {
            int(value)
            for issue in month_chain_issues
            for value in list(issue.get('path', []) or []) + [issue.get('officer_id', -1), issue.get('repeated_officer_id', -1)]
            if int(value) >= 0
        }
        for officer_id in issue_officer_ids:
            issue_city_ids.update(int(value) for value in before_chain_memberships.get(officer_id, []) if int(value) >= 0)
        officer_projection_history = []
        for row in list(getattr(state, 'gba_battle_officer_city_projection_history', []) or []):
            row = dict(row)
            insert = dict(row.get('city_insert_08009924', {}) or {})
            insert_trace = dict(insert.get('insert_trace_080092fc', {}) or {})
            if not bool(row.get('strategic_chain_removed_pending_insert', False)):
                continue
            if int(row.get('target_city_id', -1)) not in issue_city_ids and int(row.get('officer_id', -1)) not in issue_officer_ids:
                continue
            officer_projection_history.append({
                'officer_id': int(row.get('officer_id', -1)),
                'target_city_id': int(row.get('target_city_id', -1)),
                'force_id': int(row.get('force_id', -1)),
                'prelaunch_removed': bool(row.get('prelaunch_owned_chain_removed_08097734', False)),
                'strategic_chain_removed': bool(row.get('strategic_chain_removed_pending_insert', False)),
                'remove_addr': int(row.get('strategic_chain_remove_addr', 0)),
                'insert_mode': str(insert_trace.get('insert_mode', '')),
                'insert_head_before': int(insert_trace.get('head_before', -1)),
                'insert_tail_before': int(insert_trace.get('tail_before', -1)),
                'insert_target_next_after': int(insert_trace.get('target_next_after', -1)),
            })
        city_insert_history = [
            dict(row)
            for row in list(getattr(state, 'gba_recruit_relocate_city_insert_history_08009924', []) or [])
            if int(dict(row).get('city_id', -1)) in issue_city_ids
            or int(dict(row).get('officer_id', -1)) in issue_officer_ids
        ]
        month_decision_rows = []
        for history_row in _history_rows(state, 'gba_strategic_com_decision_history', decision_start):
            decision = dict(history_row.get('decision', {}) or {})
            referenced_officers = {
                int(decision.get('officer_id', -1)),
                int(decision.get('target_officer_id', -1)),
                *(int(value) for value in list(decision.get('officer_ids', []) or [])),
                *(int(value) for value in list(decision.get('attacker_ids', []) or [])),
            }
            referenced_cities = {
                int(decision.get('city_id', -1)),
                int(decision.get('target_city_id', -1)),
            }
            if referenced_officers.isdisjoint(issue_officer_ids) and referenced_cities.isdisjoint(issue_city_ids):
                continue
            month_decision_rows.append({
                'history_index': int(history_row.get('history_index', -1)),
                'force_id': int(history_row.get('force_id', -1)),
                'action': str(decision.get('action', '')),
                'city_id': int(decision.get('city_id', -1)),
                'target_city_id': int(decision.get('target_city_id', -1)),
                'officer_id': int(decision.get('officer_id', -1)),
                'officer_ids': list(decision.get('officer_ids', []) or []),
                'attacker_ids': list(decision.get('attacker_ids', []) or []),
            })
        issue_officer_rows = []
        for officer_id in sorted(issue_officer_ids):
            officer = state.get_officer(officer_id)
            if officer is None:
                continue
            runtime_a_record = bytes(getattr(officer, 'gba_runtime_a_raw_record', b'') or b'')
            issue_officer_rows.append({
                'officer_id': officer_id,
                'force_id': int(getattr(officer, 'force_id', -1)),
                'city_id': int(getattr(officer, 'city_id', -1)),
                'status_b09': int(getattr(officer, 'status_b09', -1)),
                'runtime_a_next': int.from_bytes(runtime_a_record[:2], 'little') if len(runtime_a_record) >= 2 else -1,
                'chain_cities_before_month': list(before_chain_memberships.get(officer_id, [])),
                'chain_cities_after_month': list(_owned_chain_memberships(state).get(officer_id, [])),
            })
        issue_city_rows = []
        city_table_now = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
        for city_id in sorted(issue_city_ids):
            city = state.get_city(city_id)
            if city is None:
                continue
            start = city_id * int(STRATEGIC.GBA_CITY_RUNTIME_STRIDE)
            head_offset = int(STRATEGIC.GBA_CITY_RUNTIME_HEAD_OWNED_OFFICER_OFFSET)
            issue_city_rows.append({
                'city_id': city_id,
                'force_id': int(getattr(city, 'force_id', -1)),
                'head_attr': int(getattr(city, 'head_owned_officer_id', -1)),
                'head_table': int.from_bytes(city_table_now[start + head_offset:start + head_offset + 2], 'little'),
                'stationed_officers': list(getattr(city, 'stationed_officers', []) or []),
            })
        force_execution_rows = []
        for force in list(getattr(state, 'forces', []) or []):
            for execution in list(getattr(force, 'gba_last_strategic_com_history', []) or []):
                execution = dict(execution)
                decision = dict(execution.get('decision', {}) or {})
                referenced_officers = {
                    int(decision.get('officer_id', -1)),
                    int(decision.get('target_officer_id', -1)),
                    *(int(value) for value in list(decision.get('officer_ids', []) or [])),
                    *(int(value) for value in list(decision.get('attacker_ids', []) or [])),
                }
                referenced_cities = {
                    int(decision.get('city_id', -1)),
                    int(decision.get('target_city_id', -1)),
                }
                if referenced_officers.isdisjoint(issue_officer_ids) and referenced_cities.isdisjoint(issue_city_ids):
                    continue
                force_execution_rows.append({
                    'force_id': int(getattr(force, 'id', -1)),
                    'ok': bool(execution.get('ok', False)),
                    'action': str(decision.get('action', '')),
                    'city_id': int(decision.get('city_id', -1)),
                    'target_city_id': int(decision.get('target_city_id', -1)),
                    'officer_id': int(decision.get('officer_id', -1)),
                    'officer_ids': list(decision.get('officer_ids', []) or []),
                    'attacker_ids': list(decision.get('attacker_ids', []) or []),
                    'message': str(execution.get('message', '')),
                })
        battle_scene_rows = []
        for scene in list(getattr(state, 'gba_battle_scene_history', []) or [])[-8:]:
            scene = dict(scene)
            settlement = dict(scene.get('settlement', {}) or {})
            battle_scene_rows.append({
                'source_city_id': int(settlement.get('source_city_id', -1)),
                'target_city_id': int(settlement.get('target_city_id', -1)),
                'winner_side': int(settlement.get('winner_side', -1)),
                'attacker_ids': list(scene.get('attacker_ids', []) or []),
                'defender_ids': list(scene.get('defender_ids', []) or []),
            })
        raise RuntimeError(
            f'target-slot owned chain integrity failed scenario={scenario_id} step={step} '
            f'date={process_year}/{process_month} issues={month_chain_issues} '
            f'capture_clear_history={capture_clear_history} '
            f'officer_projection_history={officer_projection_history} '
            f'city_insert_history={city_insert_history} '
            f'month_decision_rows={month_decision_rows} '
            f'force_execution_rows={force_execution_rows} battle_scene_rows={battle_scene_rows} '
            f'issue_officer_rows={issue_officer_rows} issue_city_rows={issue_city_rows} '
            f'd0_rebellion_history={list(getattr(state, "gba_d0_rebellion_history", []) or [])[-4:]} '
            f'd0_desertion_history={list(getattr(state, "gba_d0_desertion_history", []) or [])[-4:]} '
            f'strategic_rebellion_history={list(getattr(state, "strategic_rebellion_history", []) or [])[-4:]} '
            f'strategic_desertion_history={list(getattr(state, "strategic_desertion_history", []) or [])[-4:]} '
            f'force_collapse_history={list(getattr(state, "gba_force_collapse_history", []) or [])[-4:]} '
            f'last_settlement={{"source": {int(last_settlement.get("source_city_id", -1))}, '
            f'"target": {int(last_settlement.get("target_city_id", -1))}, '
            f'"winner_side": {int(last_settlement.get("winner_side", -1))}}}'
        )
    after_slots = _slot_rows(state)
    after_city_counts = _owned_city_counts(state)
    collapsed_force_ids = sorted(
        fid for fid, count in before_city_counts.items()
        if int(count) > 0 and int(after_city_counts.get(fid, 0)) == 0
    )
    planners = [_compact_planner(row) for row in _history_rows(state, 'gba_force_target_planner_history', planner_start)]
    decisions = [_compact_decision(row) for row in _history_rows(state, 'gba_strategic_com_decision_history', decision_start)]
    alliances = _history_rows(state, 'gba_alliance_apply_history', alliance_start)
    write_events = []
    for row in planners:
        for slot in ('alliance', 'attack'):
            before_value = int(row[f'{slot}_before'])
            after_value = int(row[f'{slot}_after'])
            if before_value != after_value:
                write_events.append({'cause': 'planner', 'force_id': int(row['force_id']), 'slot': slot, 'before': before_value, 'after': after_value, 'history_index': int(row['history_index']), 'caller_addr': int(row['caller_addr'])})
    for row in alliances:
        for prefix in ('source', 'target'):
            before_value = int(row.get(f'{prefix}_attack_slot_before', -1))
            after_value = int(row.get(f'{prefix}_attack_slot_after', -1))
            if before_value != after_value:
                write_events.append({'cause': 'alliance_apply_0809fc68', 'force_id': int(row.get(f'{prefix}_force_id', -1)), 'slot': 'attack', 'before': before_value, 'after': after_value, 'history_index': int(row.get('history_index', -1))})
    for fid, before_row in before_slots.items():
        after_row = after_slots.get(fid, {'alliance': -1, 'attack': -1})
        for slot in ('alliance', 'attack'):
            before_value = int(before_row[slot])
            after_value = int(after_row[slot])
            if before_value == after_value:
                continue
            matching = [event for event in write_events if int(event['force_id']) == int(fid) and str(event['slot']) == slot and int(event['after']) == after_value]
            source_cityless_cleanup = (
                int(before_city_counts.get(fid, 0)) == 0
                and int(after_city_counts.get(fid, 0)) == 0
                and after_value < 0
            )
            target_cityless_cleanup = (
                before_value >= 0
                and int(before_city_counts.get(before_value, 0)) == 0
                and int(after_city_counts.get(before_value, 0)) == 0
                and after_value < 0
            )
            collapse_cause = (
                int(fid) in collapsed_force_ids
                or before_value in collapsed_force_ids
                or source_cityless_cleanup
                or target_cityless_cleanup
            )
            if not matching and collapse_cause:
                event = {
                    'cause': 'force_collapse_cleanup',
                    'force_id': int(fid),
                    'slot': slot,
                    'before': before_value,
                    'after': after_value,
                    'collapsed_force_ids': collapsed_force_ids,
                    'source_cityless_cleanup': bool(source_cityless_cleanup),
                    'target_cityless_cleanup': bool(target_cityless_cleanup),
                }
                write_events.append(event)
                matching = [event]
            if not matching:
                unexplained_changes.append({'scenario_id': scenario_id, 'step': step, 'year': process_year, 'month': process_month, 'force_id': int(fid), 'slot': slot, 'before': before_value, 'after': after_value})
    for event in write_events:
        cause = str(event['cause'])
        cause_counts[cause] = int(cause_counts.get(cause, 0)) + 1
    for fid, row in after_slots.items():
        for slot in ('alliance', 'attack'):
            timeline.setdefault((fid, slot), []).append(int(row[slot]))
    month_raw = _raw_slot_mismatches(state)
    raw_mismatches.extend({'scenario_id': scenario_id, 'step': step, **row} for row in month_raw)
    month_stale = _stale_slots(state, after_slots)
    stale_slots_seen.extend({'scenario_id': scenario_id, 'step': step, **row} for row in month_stale)
    for row in decisions:
        selected_force = int(row['selected_target_force_id'])
        if selected_force >= 0 and int(row['selector_target_force_head_city_id']) < 0:
            invalid_selected_targets.append({'scenario_id': scenario_id, 'step': step, 'reason': 'selected_force_has_no_head_city', **row})
        target_city = int(row['decision_target_city_id'])
        decision_target_force = int(row['decision_target_force_id'])
        if target_city >= 0 and decision_target_force >= 0 and int(row['decision_target_city_owner_id']) != decision_target_force:
            invalid_selected_targets.append({'scenario_id': scenario_id, 'step': step, 'reason': 'target_city_owner_mismatch', **row})
    monthly_trace.append({
        'scenario_id': scenario_id,
        'step': step,
        'process_year': process_year,
        'process_month': process_month,
        'after_year': int(getattr(state, 'current_year', -1)),
        'after_month': int(getattr(state, 'current_month', -1)),
        'rng_before': rng_before,
        'rng_after': rng_after,
        'planner_calls': planners,
        'decisions': decisions,
        'alliance_apply_calls': [{
            'history_index': int(row.get('history_index', -1)),
            'source_force_id': int(row.get('source_force_id', -1)),
            'target_force_id': int(row.get('target_force_id', -1)),
            'source_attack_slot_before': int(row.get('source_attack_slot_before', -1)),
            'source_attack_slot_after': int(row.get('source_attack_slot_after', -1)),
            'target_attack_slot_before': int(row.get('target_attack_slot_before', -1)),
            'target_attack_slot_after': int(row.get('target_attack_slot_after', -1)),
        } for row in alliances],
        'collapsed_force_ids': collapsed_force_ids,
        'slot_write_events': write_events,
        'slots_after': [after_slots[fid] for fid in sorted(after_slots)],
        'raw_mismatches': month_raw,
        'stale_slots': month_stale,
    })

slot_summary = []
for (fid, slot), values in sorted(timeline.items()):
    uniques = []
    for value in values:
        if int(value) not in uniques:
            uniques.append(int(value))
    slot_summary.append({'force_id': int(fid), 'slot': slot, 'first': int(values[0]), 'last': int(values[-1]), 'unique_values': uniques})

planner_reason_counts = {}
planner_caller_counts = {}
decision_action_counts = {}
target_mode_counts = {}
selected_target_counts = {}
selected_city_counts = {}
for month in monthly_trace:
    for row in month['planner_calls']:
        reason = str(row['reason'])
        caller = str(row['caller_kind'])
        planner_reason_counts[reason] = int(planner_reason_counts.get(reason, 0)) + 1
        planner_caller_counts[caller] = int(planner_caller_counts.get(caller, 0)) + 1
    for row in month['decisions']:
        action = str(row['action'])
        decision_action_counts[action] = int(decision_action_counts.get(action, 0)) + 1
        mode = str(int(row['target_mode']))
        target = str(int(row['selected_target_force_id']))
        city = str(int(row['decision_target_city_id']))
        target_mode_counts[mode] = int(target_mode_counts.get(mode, 0)) + 1
        selected_target_counts[target] = int(selected_target_counts.get(target, 0)) + 1
        selected_city_counts[city] = int(selected_city_counts.get(city, 0)) + 1

summary = {
    'scenario_id': scenario_id,
    'seed': seed,
    'month_count': month_budget,
    'history_setup_randomized': bool(dict(history_setup).get('randomized', False)),
    'initial_slots': [initial_slots[fid] for fid in sorted(initial_slots)],
    'initial_owned_chain_issues': initial_owned_chain_issues,
    'slot_summary': slot_summary,
    'planner_call_count': sum(len(month['planner_calls']) for month in monthly_trace),
    'planner_reason_counts': planner_reason_counts,
    'planner_caller_counts': planner_caller_counts,
    'decision_count': sum(len(month['decisions']) for month in monthly_trace),
    'decision_action_counts': decision_action_counts,
    'target_mode_counts': target_mode_counts,
    'selected_target_counts': selected_target_counts,
    'selected_city_counts': selected_city_counts,
    'slot_change_cause_counts': cause_counts,
    'unexplained_changes': unexplained_changes,
    'raw_mismatches': raw_mismatches,
    'stale_slots': stale_slots_seen,
    'invalid_selected_targets': invalid_selected_targets,
    'owned_chain_issues': owned_chain_issues,
    'load_checks': [_fresh_load_check(0), _fresh_load_check(1)],
    'rng_request_count': len(RNG.calls),
    'rng_first_32': RNG.calls[:32],
    'rng_last_16': RNG.calls[-16:],
}
print(json.dumps({'summary': summary, 'monthly_trace': monthly_trace, 'rng_requests': RNG.calls}, ensure_ascii=False, sort_keys=True, separators=(',', ':')))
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
        raise RuntimeError(
            f"turn regression child failed rc={proc.returncode}: "
            f"{proc.stderr[-12000:] or proc.stdout[-12000:]}"
        )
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


def _run_target_slot_child(
    root: str | Path | None,
    scenario_id: int,
    *,
    months: int = TARGET_SLOT_REGRESSION_MONTHS_PER_SCENARIO,
    seed: int = TARGET_SLOT_REGRESSION_SEED,
) -> dict[str, Any]:
    root_path = Path(__file__).resolve().parent if root is None else Path(root)
    proc = subprocess.run(
        [
            sys.executable,
            "-S",
            "-",
            str(root_path),
            str(int(scenario_id)),
            str(int(months)),
            str((int(seed) + int(scenario_id) * 0x101) & 0xFFFFFFFF),
        ],
        cwd=str(root_path),
        env=dict(os.environ),
        input=_TARGET_SLOT_CHILD,
        text=True,
        capture_output=True,
        check=False,
        timeout=900,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"target-slot regression child scenario={scenario_id} failed rc={proc.returncode}: "
            f"{proc.stderr[-3000:] or proc.stdout[-3000:]}"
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


def build_gba_target_slot_regression_manifest(
    root: str | Path | None = None,
    *,
    months: int = TARGET_SLOT_REGRESSION_MONTHS_PER_SCENARIO,
    progress: bool = False,
) -> dict[str, Any]:
    root_path = Path(__file__).resolve().parent if root is None else Path(root)
    manifest_path = root_path / "rom_free_csv_runtime" / "game_data" / "manifest.json"
    if not manifest_path.is_file():
        body = {
            "schema_version": TURN_REGRESSION_VERSION,
            "stage_name": TARGET_SLOT_REGRESSION_STAGE_NAME,
            "rom_available": False,
            "skipped_reason": f"CSV runtime manifest missing: {manifest_path}",
            "scenario_count": 0,
            "month_count": 0,
            "entries": [],
            "summaries": [],
        }
        body["manifest_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
        return body

    summaries: list[dict[str, Any]] = []
    load_checks: list[dict[str, Any]] = []
    trace_digest = _StableJsonArrayDigest()
    rng_digest = _StableJsonArrayDigest()
    for sid in range(TURN_REGRESSION_SCENARIO_COUNT):
        if progress:
            print(
                f"[target-slots] scenario {sid}/{TURN_REGRESSION_SCENARIO_COUNT - 1} "
                f"start months={int(months)}",
                flush=True,
            )
        item = _run_target_slot_child(root_path, sid, months=int(months))
        summary = dict(item.get("summary", {}) or {})
        scenario_id = int(summary.get("scenario_id", -1))
        summaries.append(summary)
        load_checks.append(
            {
                "scenario_id": scenario_id,
                "load_checks": list(summary.get("load_checks", []) or []),
            }
        )
        trace_digest.append(
            {
                "scenario_id": scenario_id,
                "months": list(item.get("monthly_trace", []) or []),
            }
        )
        rng_digest.append(
            {
                "scenario_id": scenario_id,
                "requests": list(item.get("rng_requests", []) or []),
            }
        )
        if progress:
            print(
                f"[target-slots] scenario {sid} done planner={int(summary.get('planner_call_count', 0))} "
                f"decisions={int(summary.get('decision_count', 0))} "
                f"rng={int(summary.get('rng_request_count', 0))} "
                f"unexplained={len(tuple(summary.get('unexplained_changes', ()) or ()))}",
                flush=True,
            )

    entries = [
        _entry("target_slot_summary_json", "strategic_com_target_slots", _stable_json_bytes(summaries), months=int(months)),
        trace_digest.entry("target_slot_monthly_trace_json", "strategic_com_target_slots", months=int(months)),
        rng_digest.entry("target_slot_rng_requests_json", "rng_request_sequence", months=int(months)),
        _entry("target_slot_load_checks_json", "strategic_com_target_slots", _stable_json_bytes(load_checks), months=int(months)),
    ]
    unexplained_count = sum(len(tuple(summary.get("unexplained_changes", ()) or ())) for summary in summaries)
    raw_mismatch_count = sum(len(tuple(summary.get("raw_mismatches", ()) or ())) for summary in summaries)
    stale_slot_count = sum(len(tuple(summary.get("stale_slots", ()) or ())) for summary in summaries)
    invalid_selected_target_count = sum(len(tuple(summary.get("invalid_selected_targets", ()) or ())) for summary in summaries)
    initial_owned_chain_issue_count = sum(len(tuple(summary.get("initial_owned_chain_issues", ()) or ())) for summary in summaries)
    owned_chain_issue_count = sum(len(tuple(summary.get("owned_chain_issues", ()) or ())) for summary in summaries)
    body: dict[str, Any] = {
        "schema_version": TURN_REGRESSION_VERSION,
        "stage_name": TARGET_SLOT_REGRESSION_STAGE_NAME,
        "rom_available": True,
        "scenario_count": len(summaries),
        "months_per_scenario": int(months),
        "month_count": len(summaries) * int(months),
        "unexplained_change_count": int(unexplained_count),
        "raw_mismatch_count": int(raw_mismatch_count),
        "stale_slot_count": int(stale_slot_count),
        "invalid_selected_target_count": int(invalid_selected_target_count),
        "initial_owned_chain_issue_count": int(initial_owned_chain_issue_count),
        "owned_chain_issue_count": int(owned_chain_issue_count),
        "planner_call_count": sum(int(summary.get("planner_call_count", 0)) for summary in summaries),
        "decision_count": sum(int(summary.get("decision_count", 0)) for summary in summaries),
        "rng_request_count": sum(int(summary.get("rng_request_count", 0)) for summary in summaries),
        "entries": entries,
        "summaries": summaries,
        "load_checks": load_checks,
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
        if int(data.get("max_month_count", FULL_GAME_REGRESSION_MAX_MONTHS + 1)) > int(data.get("month_budget", FULL_GAME_REGRESSION_MAX_MONTHS)):
            mismatches.append("full-game outcome run exceeded configured month budget")
        summaries = tuple(data.get("summaries", ()) or ())
        if len(summaries) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append(f"summary_count {len(summaries)} != {TURN_REGRESSION_SCENARIO_COUNT}")
        completed_from_summaries = 0
        seen_scenarios: set[int] = set()
        month_budget = int(data.get("month_budget", FULL_GAME_REGRESSION_MAX_MONTHS))
        max_months_from_summaries = 0
        for summary in summaries:
            if not isinstance(summary, Mapping):
                mismatches.append("non-mapping full-game scenario summary")
                continue
            sid = int(summary.get("scenario_id", -1))
            if not 0 <= sid < TURN_REGRESSION_SCENARIO_COUNT or sid in seen_scenarios:
                mismatches.append(f"invalid or duplicate full-game scenario id {sid}")
            seen_scenarios.add(sid)
            months_run = int(summary.get("months_run", -1))
            max_months_from_summaries = max(max_months_from_summaries, months_run)
            if not 1 <= months_run <= month_budget:
                mismatches.append(f"scenario {sid} months_run {months_run} outside 1..{month_budget}")
            alive = tuple(int(value) for value in tuple(summary.get("alive_force_ids", ()) or ()))
            neutral = tuple(int(value) for value in tuple(summary.get("neutral_city_ids", ()) or ()))
            owned_count = int(summary.get("owned_count", -1))
            if owned_count + len(neutral) != FULL_GAME_REGRESSION_CITY_COUNT:
                mismatches.append(
                    f"scenario {sid} owned+neutral {owned_count}+{len(neutral)} != {FULL_GAME_REGRESSION_CITY_COUNT}"
                )
            completed = bool(summary.get("completed", False))
            if completed:
                completed_from_summaries += 1
                winner_force_id = int(summary.get("winner_force_id", -1))
                winner_cities = tuple(summary.get("winner_city_ids", ()) or ())
                if len(alive) != 1 or winner_force_id != alive[0] or len(winner_cities) != FULL_GAME_REGRESSION_CITY_COUNT:
                    mismatches.append(f"scenario {sid} completed outcome lacks one 43-city winner")
            elif months_run != month_budget:
                mismatches.append(f"scenario {sid} incomplete outcome stopped before month budget")
        if int(data.get("completed_count", -1)) != completed_from_summaries:
            mismatches.append(
                f"completed_count {data.get('completed_count')} != summary count {completed_from_summaries}"
            )
        if int(data.get("max_month_count", -1)) != max_months_from_summaries:
            mismatches.append(
                f"max_month_count {data.get('max_month_count')} != summary max {max_months_from_summaries}"
            )
        if bool(data.get("all_scenarios_completed", False)) != (
            completed_from_summaries == TURN_REGRESSION_SCENARIO_COUNT
        ):
            mismatches.append("all_scenarios_completed is inconsistent with summaries")
        single_winner_from_summaries = all(
            isinstance(summary, Mapping)
            and len(tuple(summary.get("alive_force_ids", ()) or ())) == 1
            and int(summary.get("winner_force_id", -1)) >= 0
            for summary in summaries
        )
        if bool(data.get("all_scenarios_have_single_winner", False)) != single_winner_from_summaries:
            mismatches.append("all_scenarios_have_single_winner is inconsistent with summaries")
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


def verify_gba_target_slot_regression(
    manifest: Mapping[str, Any] | None = None,
) -> GbaTargetSlotRegressionReport:
    data = build_gba_target_slot_regression_manifest() if manifest is None else dict(manifest)
    available = bool(data.get("rom_available", False))
    skipped = str(data.get("skipped_reason", ""))
    mismatches: list[str] = []
    matched = 0
    entries = {str(e.get("name")): dict(e) for e in data.get("entries", ()) if isinstance(e, Mapping)}
    if available:
        if int(data.get("scenario_count", 0)) != TURN_REGRESSION_SCENARIO_COUNT:
            mismatches.append(
                f"scenario_count {data.get('scenario_count')} != {TURN_REGRESSION_SCENARIO_COUNT}"
            )
        expected_months = TURN_REGRESSION_SCENARIO_COUNT * int(data.get("months_per_scenario", 0))
        if int(data.get("month_count", 0)) != expected_months:
            mismatches.append(f"month_count {data.get('month_count')} != {expected_months}")
        for field in (
            "unexplained_change_count",
            "raw_mismatch_count",
            "stale_slot_count",
            "invalid_selected_target_count",
            "initial_owned_chain_issue_count",
            "owned_chain_issue_count",
        ):
            if int(data.get(field, 0)) != 0:
                mismatches.append(f"{field}={int(data.get(field, 0))}")
        if int(data.get("planner_call_count", 0)) <= 0:
            mismatches.append("target-slot run recorded no planner calls")
        if int(data.get("decision_count", 0)) <= 0:
            mismatches.append("target-slot run recorded no COM decisions")
        if int(data.get("rng_request_count", 0)) <= 0:
            mismatches.append("target-slot run recorded no RNG requests")
        for summary in data.get("summaries", ()) or ():
            if not isinstance(summary, Mapping):
                mismatches.append("non-mapping target-slot scenario summary")
                continue
            sid = int(summary.get("scenario_id", -1))
            caller_counts = dict(summary.get("planner_caller_counts", {}) or {})
            if int(caller_counts.get("outer_0801a2ae", 0)) <= 0:
                mismatches.append(f"scenario {sid} has no outer 0x0801A2AE planner calls")
            if int(caller_counts.get("nested_0801a06e", 0)) <= 0:
                mismatches.append(f"scenario {sid} has no nested 0x0801A06E planner calls")
            checks = {int(row.get("history_mode", -1)): dict(row) for row in summary.get("load_checks", ()) if isinstance(row, Mapping)}
            shijitsu = checks.get(0, {})
            kasou = checks.get(1, {})
            if bool(shijitsu.get("randomized", True)) or bool(shijitsu.get("runtime_flag_0x10", True)):
                mismatches.append(f"scenario {sid} 史实载入错误地启用 0x0808937C 随机设置")
            if not bool(kasou.get("randomized", False)) or not bool(kasou.get("runtime_flag_0x10", False)):
                mismatches.append(f"scenario {sid} 假想载入未启用 0x0808937C 随机设置")
            if tuple(shijitsu.get("raw_mismatches", ()) or ()) or tuple(kasou.get("raw_mismatches", ()) or ()):
                mismatches.append(f"scenario {sid} 载入后 target slot/raw 不同步")
            if tuple(summary.get("initial_owned_chain_issues", ()) or ()):
                mismatches.append(f"scenario {sid} 初始 owned-officer chain 结构异常")
            if tuple(summary.get("owned_chain_issues", ()) or ()):
                mismatches.append(f"scenario {sid} 长期 owned-officer chain 结构异常")
        for name, (expected_size, expected_hash) in EXPECTED_TARGET_SLOT_REGRESSION_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"missing target-slot regression entry {name}")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name} size {entry.get('size')} != {expected_size}")
                continue
            if str(entry.get("sha256_hex", "")) != str(expected_hash):
                mismatches.append(f"{name} sha256 {entry.get('sha256_hex')} != {expected_hash}")
                continue
            matched += 1
    return GbaTargetSlotRegressionReport(
        ok=len(mismatches) == 0,
        available=available,
        version=TURN_REGRESSION_VERSION,
        stage_name=TARGET_SLOT_REGRESSION_STAGE_NAME,
        scenario_count=int(data.get("scenario_count", 0)),
        month_count=int(data.get("month_count", 0)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_TARGET_SLOT_REGRESSION_HASHES) if available else 0,
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
        unexplained_change_count=int(data.get("unexplained_change_count", 0)),
        raw_mismatch_count=int(data.get("raw_mismatch_count", 0)),
        stale_slot_count=int(data.get("stale_slot_count", 0)),
        initial_owned_chain_issue_count=int(data.get("initial_owned_chain_issue_count", 0)),
        owned_chain_issue_count=int(data.get("owned_chain_issue_count", 0)),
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


def describe_gba_target_slot_regression(
    report: GbaTargetSlotRegressionReport | Mapping[str, Any],
) -> list[str]:
    data = report.as_dict() if isinstance(report, GbaTargetSlotRegressionReport) else dict(report)
    if not bool(data.get("available", False)):
        return [
            f"GBA strategic COM target-slot regression: ok={bool(data.get('ok', False))} CSV fixtures skipped",
            f"skipped_reason={data.get('skipped_reason', '')}",
        ]
    return [
        f"GBA strategic COM target-slot regression: ok={bool(data.get('ok', False))} "
        f"scenarios={int(data.get('scenario_count', 0))} months={int(data.get('month_count', 0))} "
        f"entries={int(data.get('entry_count', 0))} expected={int(data.get('matched_expected_count', 0))}/{int(data.get('expected_count', 0))}",
        f"unexplained={int(data.get('unexplained_change_count', 0))} "
        f"raw_mismatches={int(data.get('raw_mismatch_count', 0))} "
        f"stale_slots={int(data.get('stale_slot_count', 0))} "
        f"initial_chain_issues={int(data.get('initial_owned_chain_issue_count', 0))} "
        f"chain_issues={int(data.get('owned_chain_issue_count', 0))}",
        f"manifest_sha256={data.get('manifest_sha256', '')}",
    ]


def turn_regression_surface() -> dict[str, Any]:
    return {
        "all_scenario_turn_regression_modeled": True,
        "scenario_count": TURN_REGRESSION_SCENARIO_COUNT,
        "months_per_scenario": TURN_REGRESSION_MONTHS_PER_SCENARIO,
        "boundary_count": current_remaining_boundary_count(),
        "quality_plan_item": "Q04",
    }


def full_game_regression_surface() -> dict[str, Any]:
    return {
        "all_scenario_full_game_regression_modeled": True,
        "scenario_count": TURN_REGRESSION_SCENARIO_COUNT,
        "max_months": FULL_GAME_REGRESSION_MAX_MONTHS,
        "city_count": FULL_GAME_REGRESSION_CITY_COUNT,
        "native_full_game_completion_pending": False,
        "boundary_count": current_remaining_boundary_count(),
        "quality_plan_item": "Q04",
    }


def target_slot_regression_surface() -> dict[str, Any]:
    return {
        "strategic_com_target_slot_regression_modeled": True,
        "scenario_count": TURN_REGRESSION_SCENARIO_COUNT,
        "months_per_scenario": TARGET_SLOT_REGRESSION_MONTHS_PER_SCENARIO,
        "stage_name": TARGET_SLOT_REGRESSION_STAGE_NAME,
    }


def main() -> int:
    forbid_rom = "--forbid-rom" in sys.argv[1:]
    if "--target-slots" in sys.argv[1:]:
        manifest = build_gba_target_slot_regression_manifest(progress=True)
        report = verify_gba_target_slot_regression(manifest)
        for line in describe_gba_target_slot_regression(report):
            print(line)
        if bool(report.available):
            print(
                f"planner_call_count={int(manifest.get('planner_call_count', 0))} "
                f"decision_count={int(manifest.get('decision_count', 0))} "
                f"rng_request_count={int(manifest.get('rng_request_count', 0))}"
            )
            for entry in manifest.get("entries", ()) or ():
                print(
                    f"entry {entry.get('name')}: size={int(entry.get('size', 0))} "
                    f"sha256={entry.get('sha256_hex', '')}"
                )
        if report.mismatches:
            for item in report.mismatches[:20]:
                print(f"- {item}")
        return 0 if report.ok else 1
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
