"""Q09 battle-AI tactical scenario corpus for post-boundary validation.

This post-boundary quality gate exercises the already-modeled GBA local-war
movement/contact/tactical command surfaces as a deterministic synthetic corpus.
It is deliberately ROM-optional: the fixtures use small in-memory battle states
so source-only bundles can still verify tactical behaviour without emulator
assets.

The corpus covers:
- selected-unit movement and post-step contact shape;
- local attack / target chooser;
- ranged, catapult, cooperative assault, direct assault and duel command paths;
- fire-arrow / fire-stratagem / taunt / confusion command paths; and
- a bounded battle-scene loop that performs both movement and attacks.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # repository-root layout
    from rom_free_csv_runtime.structures import GameState, BattleState, BattleUnit, City, Force, Officer
    if __package__ == "rotk_source.data":
        from ..game import commands as _commands
    else:
        import commands as _commands
    from rom_free_csv_runtime import battle_contact as _contact
    from rom_free_csv_runtime import battle_init as _init
    from rom_free_csv_runtime import battle_move as _move
    from rom_free_csv_runtime import battle_loop as _loop
    from rom_free_csv_runtime import battle_route as _route
    from rom_free_csv_runtime import battle_terrain as _terrain
except Exception:
    try:  # package layout
        from .structures import GameState, BattleState, BattleUnit, City, Force, Officer
        from . import commands as _commands
        from . import battle_contact as _contact
        from . import battle_init as _init
        from . import battle_move as _move
        from . import battle_loop as _loop
        from . import battle_route as _route
        from . import battle_terrain as _terrain
    except Exception:  # standalone uploaded-file layout
        from structures import GameState, BattleState, BattleUnit, City, Force, Officer  # type: ignore
        import commands as _commands  # type: ignore
        import battle_contact as _contact  # type: ignore
        import battle_init as _init  # type: ignore
        import battle_move as _move  # type: ignore
        import battle_loop as _loop  # type: ignore
        import battle_route as _route  # type: ignore
        import battle_terrain as _terrain  # type: ignore

try:  # repository-root layout
    from rom_free_csv_runtime.rom_rng import rng as _rng  # type: ignore
except Exception:
    try:
        from .rom_rng import rng as _rng  # type: ignore
    except Exception:  # pragma: no cover - standalone source-only bundles use stubs in imported modules
        try:
            from rom_rng import rng as _rng  # type: ignore
        except Exception:  # pragma: no cover
            _rng = None  # type: ignore

BATTLE_AI_REGRESSION_VERSION = 1
BATTLE_AI_STAGE_NAME = "post_boundary_battle_ai_tactical_scenario_corpus_v1"
BATTLE_AI_QUALITY_PLAN_ITEM = "Q09"

# Filled after the first deterministic Q09 corpus build.  Keeping these hashes
# here lets strict_verify/quality_corpus catch tactical-surface drift without
# embedding the full trace in every smoke test.
EXPECTED_BATTLE_AI_HASHES: dict[str, tuple[int, str]] = {
    "battle_ai_action_hashes_json": (957, "c094eebab5eeb2728ba2a2a0b877318b2bd9a97f7f7275a03f58cf7f41d42871"),
    "battle_ai_scenario_matrix_json": (738, "be17945547cdea1f648382a263898fecb295bd37347292412591c8199471163e"),
    "battle_ai_scene_loop_json": (4677, "46653e27032950714d250abafe38e8b5189858e7d35d21dba438ccd285bdf9b6"),
    "battle_ai_state_summary_json": (8066, "15b9d5e6d775f8c38a919aef4d5c3a8f13a1b46990919a0eb978ab5e6f94dcd0"),
    "battle_ai_surface_anchor_json": (403, "d1363b3ee2834bb318fb181ae797f3ac430236ca4994f810aad95ec17b4718ce"),
    "battle_ai_tactical_trace_json": (133723, "c8b0c93a6901e3c929e4fb5b66efef9b8714f1f007ff6c3c4c5658f447b6463b"),
}


@dataclass(frozen=True)
class GbaBattleAiRegressionReport:
    ok: bool
    version: int
    stage_name: str
    scenario_count: int
    command_case_count: int
    ok_command_case_count: int
    scene_action_count: int
    scene_attack_count: int
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    manifest_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# JSON / hash helpers
# ---------------------------------------------------------------------------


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


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview | Mapping[str, Any] | Sequence[Any], **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload) if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


def _set_seed(seed: int = 0x0BA17E99) -> None:
    value = int(seed) & 0xFFFFFFFF
    if _rng is not None and hasattr(_rng, "set_seed32"):
        try:
            _rng.set_seed32(value)
        except Exception:
            pass
    # The battle modules import their own `rng` object.  Patch those too when a
    # package layout provides a real RNG; source-only stubs are already stable.
    for mod in (_commands, _contact, _move, _loop):
        rng_obj = getattr(mod, "rng", None)
        if hasattr(rng_obj, "set_seed32"):
            try:
                rng_obj.set_seed32(value)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Synthetic battle state builders
# ---------------------------------------------------------------------------


def _mk_city_force_state(officers: list[Officer], battle: BattleState) -> GameState:
    city0 = City(id=0, name="攻城", force_id=0, gold=5000, food=6000, toboku=84, sanzoku=82)
    city1 = City(id=1, name="守城", force_id=1, gold=5000, food=6000, toboku=84, sanzoku=82)
    city0.stationed_officers = [int(o.id) for o in officers if int(getattr(o, "force_id", -1)) == 0]
    city1.stationed_officers = [int(o.id) for o in officers if int(getattr(o, "force_id", -1)) == 1]
    force0 = Force(id=0, name="攻方", cities=[0], officers=list(city0.stationed_officers), head_city_id=0)
    force1 = Force(id=1, name="守方", cities=[1], officers=list(city1.stationed_officers), head_city_id=1)
    for city in (city0, city1):
        raw = bytearray(0x5C)
        raw[0x1F] = 84
        raw[0x20] = 82
        city.gba_runtime_raw_record = bytes(raw)
    for force, officer_ids in (
        (force0, list(city0.stationed_officers)),
        (force1, list(city1.stationed_officers)),
    ):
        if not officer_ids:
            raise ValueError(f'Q09 force {force.id} requires one explicit head officer')
        head = int(officer_ids[0])
        force.head_officer_id = head
        raw = bytearray(0x38)
        raw[0:2] = head.to_bytes(2, 'little')
        force.gba_runtime_raw_record = bytes(raw)
    state = GameState(cities=[city0, city1], forces=[force0, force1], officers=officers, battle=battle)
    _materialize_command_fixture_raw(state)
    return state


def _new_officer(
    oid: int,
    side: int,
    x: int,
    y: int,
    unit_type: int,
    troops: int,
    *,
    name: str | None = None,
    leadership: int = 84,
    martial: int = 78,
    intelligence: int = 76,
    charm: int = 70,
    skills: Sequence[str] = (),
) -> Officer:
    off = Officer(
        id=int(oid),
        name=str(name or f"将{oid}"),
        force_id=int(side),
        city_id=int(side),
        leadership=int(leadership),
        martial=int(martial),
        intelligence=int(intelligence),
        politics=55,
        charm=int(charm),
        unit_soldiers=int(troops),
        morale=82,
        training=84,
        is_alive=True,
    )
    for skill in skills:
        try:
            setattr(off, str(skill), True)
        except Exception:
            pass
    # Mirrors consumed by the GBA battle runtime helpers.
    off.battle_runtime_x = int(x)
    off.battle_runtime_y = int(y)
    off.battle_x = int(x)
    off.battle_y = int(y)
    battle_class = 0 if int(side) == 0 else 3
    off.battle_runtime_b12 = int(troops)
    off.battle_runtime_b14 = 82
    off.battle_runtime_b15 = 84
    off.battle_runtime_b16 = 9
    off.battle_runtime_b17 = 0
    off.battle_runtime_b18 = 5 if (unit_type in (2, 3, 4) or "skill_fire" in skills) else 0
    off.battle_runtime_unit_type_code = int(unit_type)
    off.battle_runtime_flags1a = (
        (int(unit_type) & 0x07)
        | (((int(battle_class) + 1) & 0x07) << 8)
        | 0x0008
    )
    off.battle_entry_battle_class = int(battle_class)
    off.battle_runtime_mode_next_officer_id = -1
    off.linked_next_officer_id = -1
    off.battle_side = int(side)
    off.linked_root_officer_id = int(oid)
    return off


def _new_unit(idx: int, off: Officer, unit_type: int, troops: int) -> BattleUnit:
    unit = BattleUnit(
        id=int(idx),
        officer_id=int(off.id),
        force_id=int(off.force_id),
        x=int(getattr(off, "battle_runtime_x", 0)),
        y=int(getattr(off, "battle_runtime_y", 0)),
        soldiers=int(troops),
        max_soldiers=int(troops),
        morale=82,
        training=84,
        unit_type=int(unit_type),
    )
    unit.runtime_readiness_byte = 9
    unit.runtime_capability_byte = int(getattr(off, "battle_runtime_b18", 0)) & 0xFF
    unit.linked_root_officer_id = int(off.id)
    unit.battle_runtime_flags1a = int(getattr(off, "battle_runtime_flags1a", 0)) & 0xFFFF
    unit.entry_battle_class = 0 if int(off.force_id) == 0 else 3
    return unit


def _materialize_command_fixture_raw(state: GameState) -> None:
    """Build the exact raw battle mirrors owned by a fresh Q09 fixture.

    Q09 intentionally constructs a small battle without launching a scenario.
    The command paths nevertheless consume the same fixed-size EWRAM tables as
    the ROM.  This explicit fixture lifecycle writes those tables once; it is
    not a production normalizer and does not synthesize missing state on demand.
    """
    battle = getattr(state, "battle", None)
    if battle is None:
        raise ValueError("Q09 raw fixture materialization requires BattleState")
    current_seed = bytes(getattr(battle, "gba_current_city_work_raw", b"") or b"")
    if len(current_seed) != 0x64:
        raise ValueError("Q09 current-city work seed must be exactly 0x64 bytes")

    officers_by_id = {
        int(getattr(officer, "id", -1)): officer
        for officer in list(getattr(state, "officers", []) or [])
    }
    rows_by_mode: dict[int, list[tuple[Officer, BattleUnit]]] = {}
    for unit in list(getattr(battle, "units", []) or []):
        officer_id = int(getattr(unit, "officer_id", -1))
        if not 1 <= officer_id <= 400 or officer_id not in officers_by_id:
            raise ValueError(f"Q09 battle unit references invalid officer {officer_id}")
        officer = officers_by_id[officer_id]
        battle_class = int(getattr(unit, "entry_battle_class", -1))
        if battle_class not in range(6):
            raise ValueError(f"Q09 officer {officer_id} has invalid battle class {battle_class}")
        rows_by_mode.setdefault(battle_class, []).append((officer, unit))

    mode_first: dict[int, int] = {}
    mode_next: dict[int, int] = {}
    for battle_class, rows in rows_by_mode.items():
        mode_first[int(battle_class)] = int(rows[0][0].id)
        for index, (officer, unit) in enumerate(rows):
            next_id = int(rows[index + 1][0].id) if index + 1 < len(rows) else -1
            unit_type = int(getattr(unit, "unit_type", 0)) & 0x07
            flags = int(getattr(officer, "battle_runtime_flags1a", 0)) & ~0x0707
            flags |= unit_type | (((int(battle_class) + 1) & 0x07) << 8) | 0x0008
            x = int(getattr(unit, "x", -1))
            y = int(getattr(unit, "y", -1))
            troops = max(0, min(0xFFFF, int(getattr(unit, "soldiers", 0))))
            morale = max(0, min(0xFF, int(getattr(unit, "morale", 0))))
            training = max(0, min(0xFF, int(getattr(unit, "training", 0))))

            officer.battle_runtime_x = x
            officer.battle_runtime_y = y
            officer.battle_runtime_mode_next_officer_id = next_id
            officer.linked_next_officer_id = -1
            officer.linked_root_officer_id = int(officer.id)
            officer.battle_runtime_b12 = troops
            officer.battle_runtime_b14 = morale
            officer.battle_runtime_b15 = training
            officer.battle_runtime_b16 = int(getattr(unit, "runtime_readiness_byte", 9)) & 0xFF
            officer.battle_runtime_b17 = 0
            officer.battle_runtime_b18 = int(getattr(unit, "runtime_capability_byte", 0)) & 0xFF
            officer.battle_runtime_flags1a = int(flags) & 0xFFFF
            officer.battle_entry_battle_class = int(battle_class)

            unit.mode_next_officer_id = next_id
            unit.linked_root_officer_id = int(officer.id)
            unit.linked_member_officer_ids = []
            unit.runtime_readiness_byte = int(officer.battle_runtime_b16)
            unit.battle_runtime_flags1a = int(officer.battle_runtime_flags1a)
            unit.entry_battle_class = int(battle_class)
            mode_next[int(officer.id)] = int(next_id)

    runtime_b = bytearray(400 * 0x1C)
    for slot in range(400):
        start = slot * 0x1C
        runtime_b[start + 0x03] = 0xFF
        runtime_b[start + 0x05] = 0xFF
        runtime_b[start + 0x09] = 0xFF
        for offset in (0x0C, 0x0E, 0x12, 0x1A):
            runtime_b[start + offset:start + offset + 2] = (0xFFFF).to_bytes(2, "little")
    for officer_id, officer in officers_by_id.items():
        if not 1 <= officer_id <= 400:
            raise ValueError(f"Q09 officer id outside ROM runtime table: {officer_id}")
        start = (officer_id - 1) * 0x1C
        record = bytearray(runtime_b[start:start + 0x1C])
        record[0x0A] = int(getattr(officer, "battle_runtime_x", -1)) & 0xFF
        record[0x0B] = int(getattr(officer, "battle_runtime_y", -1)) & 0xFF
        next_id = int(getattr(officer, "battle_runtime_mode_next_officer_id", -1))
        record[0x0C:0x0E] = (0xFFFF if next_id < 0 else next_id).to_bytes(2, "little")
        record[0x0E:0x10] = (0xFFFF).to_bytes(2, "little")
        record[0x10:0x12] = int(officer_id).to_bytes(2, "little")
        record[0x12:0x14] = int(getattr(officer, "battle_runtime_b12", 0)).to_bytes(2, "little")
        record[0x14] = int(getattr(officer, "battle_runtime_b14", 0)) & 0xFF
        record[0x15] = int(getattr(officer, "battle_runtime_b15", 0)) & 0xFF
        record[0x16] = int(getattr(officer, "battle_runtime_b16", 0)) & 0xFF
        record[0x17] = int(getattr(officer, "battle_runtime_b17", 0)) & 0xFF
        record[0x18] = int(getattr(officer, "battle_runtime_b18", 0)) & 0xFF
        record[0x1A:0x1C] = int(getattr(officer, "battle_runtime_flags1a", 0)).to_bytes(2, "little")
        runtime_b[start:start + 0x1C] = record
        officer.gba_runtime_b_raw_record = bytes(record)
    state.gba_officer_runtime_b_table_raw = bytes(runtime_b)

    runtime_a = bytearray(400 * 0x14)
    for slot in range(400):
        start = slot * 0x14
        runtime_a[start:start + 2] = (0xFFFF).to_bytes(2, "little")
        runtime_a[start + 0x12:start + 0x14] = (0xFFFF).to_bytes(2, "little")
    for officer_id, officer in officers_by_id.items():
        start = (officer_id - 1) * 0x14
        record = bytearray(runtime_a[start:start + 0x14])
        record[0x08] = int(getattr(officer, "loyalty", 0)) & 0xFF
        record[0x0C:0x10] = int(
            getattr(officer, "gba_runtime_a_capability_flags", 0)
        ).to_bytes(4, "little")
        record[0x10:0x12] = int(getattr(officer, "item_flags", 0)).to_bytes(2, "little")
        runtime_a[start:start + 0x14] = record
        officer.gba_runtime_a_raw_record = bytes(record)
    state.gba_officer_runtime_a_table_raw = bytes(runtime_a)

    current = bytearray(current_seed)
    for mode in range(6):
        current[mode * 2:mode * 2 + 2] = (0xFFFF).to_bytes(2, "little")
        current[0x1E + mode * 2:0x20 + mode * 2] = (0xFFFF).to_bytes(2, "little")
    for mode, head_id in mode_first.items():
        current[int(mode) * 2:int(mode) * 2 + 2] = int(head_id).to_bytes(2, "little")
    battle.gba_current_city_work_raw = bytes(current)
    state.gba_last_battle_current_city_work = bytes(current)
    city_summary = {
        "active_mode_heads_u16": tuple(
            int.from_bytes(current[mode * 2:mode * 2 + 2], "little")
            for mode in range(6)
        ),
        "retired_mode_heads_u16": tuple(
            int.from_bytes(current[0x1E + mode * 2:0x20 + mode * 2], "little")
            for mode in range(6)
        ),
    }
    battle.gba_current_city_work_summary = dict(city_summary)
    state.gba_last_battle_current_city_work_summary = dict(city_summary)
    battle.mode_first_officers = dict(mode_first)
    battle.mode_next_by_officer = dict(mode_next)
    battle.linked_root_groups = {
        int(unit.officer_id): (int(unit.id),)
        for unit in list(getattr(battle, "units", []) or [])
    }

    _init.gba_battle_initialize_init_work_from_power_on_0800020c(state)
    init_raw = bytes(getattr(battle, "battle_template_init_block", b"") or b"")
    for unit in list(getattr(battle, "units", []) or []):
        result = _init.gba_battle_init_entry_insert_by_officer_080bb178(
            init_raw,
            int(unit.officer_id),
            unit_type_code=int(getattr(unit, "unit_type", 0)),
            battle_class=int(getattr(unit, "entry_battle_class", -1)),
            current_city_work_mode_flag=int(current[0x10]),
            fd20_flag=0,
        )
        if not bool(result.get("real_entry", False)):
            raise ValueError("Q09 synthetic battle exceeds the 22-entry ROM init table")
        init_raw = bytes(result["raw"])
    _init.gba_battle_sync_init_work_raw(state, battle, init_raw)
    for unit in list(getattr(battle, "units", []) or []):
        _init.gba_battle_apply_init_entry_active_write(
            state,
            battle,
            int(unit.officer_id),
            active=True,
        )
    _init.gba_battle_apply_init_active_summary_rebuild(state, battle)

    battle_work = bytearray(0x1F8)
    battle_work[0x00:0x02] = (1).to_bytes(2, "little")
    battle_work[0x03] = int(getattr(battle, "wind_direction", 0)) & 0xFF
    battle_work[0x04] = int(getattr(battle, "wind_state", 0)) & 0xFF
    battle_work[0x05] = 0xFF
    battle_work[0x06] = 0xFF
    battle_work[0x07] = int(getattr(battle, "current_battle_city_id", 0)) & 0xFF
    for mode in range(6):
        cached_head = 0xFFFF
        rows = rows_by_mode.get(mode, [])
        if rows:
            force_id = int(getattr(rows[0][0], "force_id", -1))
            force = state.get_force(force_id)
            if force is None:
                raise ValueError(f"Q09 mode {mode} cannot resolve force {force_id}")
            cached_head = int(getattr(force, "head_officer_id", -1)) & 0xFFFF
        offset = 0x0A + mode * 2
        battle_work[offset:offset + 2] = int(cached_head).to_bytes(2, "little")
    for cell in range(20 * 11):
        offset = 0x16 + cell * 2
        battle_work[offset:offset + 2] = (0xFFFF).to_bytes(2, "little")
    occupied: set[tuple[int, int]] = set()
    for unit in list(getattr(battle, "units", []) or []):
        x = int(getattr(unit, "x", -1))
        y = int(getattr(unit, "y", -1))
        if not 0 <= x < 20 or not 0 <= y < 11:
            raise ValueError(f"Q09 officer {unit.officer_id} has invalid coordinate {(x, y)}")
        if (x, y) in occupied:
            raise ValueError(f"Q09 duplicate deployed coordinate {(x, y)}")
        occupied.add((x, y))
        offset = 0x16 + (y * 20 + x) * 2
        battle_work[offset:offset + 2] = int(unit.officer_id).to_bytes(2, "little")
    battle_work[0x1D8:0x1DA] = (0xFFFF).to_bytes(2, "little")
    battle.gba_current_battle_work_raw = bytes(battle_work)
    state.gba_last_battle_current_battle_work = bytes(battle_work)
    battle_summary = {
        "wind_direction": int(battle_work[0x03]),
        "wind_state": int(battle_work[0x04]),
        "winner_side": int(battle_work[0x05]),
        "state_byte_6": int(battle_work[0x06]),
        "ruler_defeat_bits": int(battle_work[0x08]),
        "current_battle_city": int(battle_work[0x07]),
    }
    battle.gba_current_battle_work_summary = dict(battle_summary)
    state.gba_last_battle_current_battle_work_summary = dict(battle_summary)


def _base_battle_state(*, naval: bool = False, low_layer: bytes | None = None) -> BattleState:
    low = bytes([1]) * int(_terrain.GBA_BATTLE_CELL_COUNT) if low_layer is None else bytes(low_layer)[: int(_terrain.GBA_BATTLE_CELL_COUNT)]
    if len(low) < int(_terrain.GBA_BATTLE_CELL_COUNT):
        low = low + bytes([1]) * (int(_terrain.GBA_BATTLE_CELL_COUNT) - len(low))
    battle = BattleState(
        attacker_force_id=0,
        defender_force_id=1,
        map_width=int(_terrain.GBA_BATTLE_WIDTH),
        map_height=int(_terrain.GBA_BATTLE_HEIGHT),
        terrain_low_layer=low,
        terrain_raw_layer=bytes(low),
        terrain_high_layer=bytes(int(_terrain.GBA_BATTLE_CELL_COUNT)),
        weather=0,
        wind_direction=0,
        wind_state=2,
        is_naval=bool(naval),
        current_battle_city_id=1,
    )
    current_city_work = bytearray(0x64)
    current_city_work[0x0C] = 0
    current_city_work[0x0D] = int(getattr(battle, "weather", 0)) & 0xFF
    current_city_work[0x10] = 0
    current_city_work[0x13] = 0
    current_city_work[0x32] = 0xFF
    current_city_work[0x33] = 0xFF
    battle.gba_current_city_work_raw = bytes(current_city_work)
    return battle


def _state_for_specs(specs: Sequence[Mapping[str, Any]], *, naval: bool = False, low_layer: bytes | None = None) -> GameState:
    battle = _base_battle_state(naval=naval, low_layer=low_layer)
    officers: list[Officer] = []
    units: list[BattleUnit] = []
    for idx, spec in enumerate(specs):
        off = _new_officer(
            int(spec["id"]), int(spec["side"]), int(spec["x"]), int(spec["y"]), int(spec.get("unit_type", 0)), int(spec.get("troops", 2400)),
            name=str(spec.get("name", f"将{spec['id']}")),
            leadership=int(spec.get("leadership", 84)),
            martial=int(spec.get("martial", 78)),
            intelligence=int(spec.get("intelligence", 76)),
            charm=int(spec.get("charm", 70)),
            skills=tuple(str(v) for v in tuple(spec.get("skills", ()) or ())),
        )
        officers.append(off)
        units.append(_new_unit(idx, off, int(spec.get("unit_type", 0)), int(spec.get("troops", 2400))))
    battle.units = units
    return _mk_city_force_state(officers, battle)


def _adjacent_state(*, actor_unit: int = 0, target_unit: int = 0, actor_skills: Sequence[str] = (), naval: bool = False) -> GameState:
    return _state_for_specs(
        (
            {"id": 1, "side": 0, "x": 2, "y": 2, "unit_type": actor_unit, "troops": 3200, "name": "攻将", "leadership": 92, "martial": 86, "intelligence": 82, "skills": tuple(actor_skills)},
            {"id": 2, "side": 1, "x": 3, "y": 2, "unit_type": target_unit, "troops": 2600, "name": "守将", "leadership": 76, "martial": 74, "intelligence": 66},
        ),
        naval=naval,
    )


def _ranged_state(*, actor_unit: int, target_x: int = 5, target_y: int = 2, actor_skills: Sequence[str] = (), naval: bool = False) -> GameState:
    return _state_for_specs(
        (
            {"id": 1, "side": 0, "x": 2, "y": 2, "unit_type": actor_unit, "troops": 3200, "name": "射手", "leadership": 88, "martial": 80, "intelligence": 74, "skills": tuple(actor_skills)},
            {"id": 2, "side": 1, "x": int(target_x), "y": int(target_y), "unit_type": 0, "troops": 2600, "name": "目標", "leadership": 76, "martial": 74, "intelligence": 66},
        ),
        naval=naval,
    )


def _cooperative_state() -> GameState:
    return _state_for_specs(
        (
            {"id": 1, "side": 0, "x": 2, "y": 2, "unit_type": 0, "troops": 3200, "name": "主攻", "leadership": 94, "martial": 86},
            {"id": 3, "side": 0, "x": 3, "y": 1, "unit_type": 0, "troops": 1900, "name": "副攻一", "leadership": 82, "martial": 77},
            {"id": 4, "side": 0, "x": 4, "y": 2, "unit_type": 0, "troops": 1800, "name": "副攻二", "leadership": 80, "martial": 76},
            {"id": 2, "side": 1, "x": 3, "y": 2, "unit_type": 0, "troops": 2600, "name": "被囲", "leadership": 74, "martial": 70},
        )
    )


def _fire_state() -> GameState:
    return _state_for_specs(
        (
            {"id": 1, "side": 0, "x": 2, "y": 2, "unit_type": 0, "troops": 3200, "name": "火計", "leadership": 88, "martial": 72, "intelligence": 92, "skills": ("skill_fire",)},
            {"id": 2, "side": 1, "x": 3, "y": 2, "unit_type": 0, "troops": 2600, "name": "火目標", "leadership": 74, "martial": 70, "intelligence": 62},
        )
    )


def _movement_state() -> GameState:
    state = _state_for_specs(
        (
            {"id": 1, "side": 0, "x": 2, "y": 2, "unit_type": 1, "troops": 3200, "name": "移動騎", "leadership": 90, "martial": 84, "intelligence": 70},
            {"id": 2, "side": 1, "x": 4, "y": 2, "unit_type": 0, "troops": 2600, "name": "接触守", "leadership": 74, "martial": 70, "intelligence": 62},
        )
    )
    try:
        state.battle.current_battle_gate_active = False
        state.battle.cell_bit_carry_gate = True
    except Exception:
        pass
    return state


def _scene_loop_state() -> tuple[GameState, dict[str, Any]]:
    state = _adjacent_state()
    battle = state.battle
    power_on = _init.gba_battle_initialize_init_work_from_power_on_0800020c(state)
    state.gba_last_battle_current_city_work = bytes(battle.gba_current_city_work_raw)
    # This source-only corpus starts from an explicit, byte-distinct EWRAM
    # fixture, then replays post-battle 0x080BAE44 and the packet-root
    # 0x080B7FAC -> 0x0805A924 -> 0x080BB178 chain.  The pattern makes any
    # accidental zero-table fallback or graphics-template copy observable.
    preclear_raw = bytes(((index * 73) + 0x31) & 0xFF for index in range(0x280))
    battle.battle_template_init_block = preclear_raw
    state.gba_last_battle_init_block_raw = preclear_raw
    cleared = _init.gba_battle_clear_init_work_080bae44(
        state,
        battle,
        scene_active_0201ce48=True,
    )
    packet = {
        "source_city": 0,
        "target_city": 1,
        "officer_triplets": ((1, 0xFFFF, 0xFFFF),),
        "unit_type": (0,),
        "troop_count": (3200,),
        "city_toboku": 84,
        "city_sanzoku": 82,
    }
    init_work = _init.gba_battle_build_init_work_from_war_packet(
        state,
        packet,
        battle_side=0,
        base_block=bytes(cleared["raw"]),
        include_defenders=True,
        target_city_id=1,
        current_city_work_mode_flag=0,
    )
    _init.apply_gba_battle_init_work_to_state(
        state,
        init_work,
        current_battle_city_id=1,
    )
    deployment_rows: list[dict[str, int]] = []
    for unit in list(battle.units):
        officer = state.get_officer(int(unit.officer_id))
        if officer is None:
            raise ValueError(f'Q09 0x08047770 deployment officer is missing: {unit.officer_id}')
        flags1a = _init.gba_battle_project_runtime_b(
            officer,
            x=int(unit.x),
            y=int(unit.y),
            troop_gauge=int(unit.soldiers),
            unit_type_code=int(unit.unit_type),
            battle_class=int(unit.entry_battle_class),
            linked_root_officer_id=int(unit.officer_id),
            linked_next_officer_id=-1,
            mode_next_officer_id=int(unit.mode_next_officer_id),
            deployed_active_head_08047770=True,
        )
        unit.battle_runtime_flags1a = int(flags1a)
        unit.runtime_readiness_byte = int(officer.battle_runtime_b16)
        deployment_rows.append({
            'officer_id': int(unit.officer_id),
            'x': int(unit.x),
            'y': int(unit.y),
            'flags1a': int(flags1a),
        })
    target_city = state.get_city(1)
    if target_city is None:
        raise ValueError('Q09 scene-loop target city 1 is missing')
    target_city_trace = _commands.gba_war_source_finalizer_target_city_work_080969f0(
        state,
        1,
    )
    # 0x0804D1D4 calls 0x08023C08 before 0x0804AA38.  This source-only
    # fixture bypasses the war-launch wrapper, so replay that exact atlas
    # materialization instead of letting the movement selector invent one.
    battle.direction_priority_atlas = _commands.gba_battle_direction_priority_atlas()
    fresh_work = _commands.gba_battle_scene_fresh_work_entry_0804aa38(
        state,
        battle,
        target_city,
        rng_like=_rng,
    )
    attacker_unit = next(
        (unit for unit in list(battle.units) if int(unit.officer_id) == 1),
        None,
    )
    defender_unit = next(
        (unit for unit in list(battle.units) if int(unit.officer_id) == 2),
        None,
    )
    if attacker_unit is None or defender_unit is None:
        raise ValueError('Q09 contact constraint requires deployed officers 1 and 2')
    contact_bitmap = bytearray((int(_terrain.GBA_BATTLE_CELL_COUNT) + 7) // 8)
    blocked_cells: list[tuple[int, int]] = []
    open_contact_cells: list[tuple[int, int]] = []
    for move_code in range(1, 7):
        projected = _route.gba_battle_project_neighbor(
            bytes(battle.terrain_low_layer),
            int(defender_unit.x),
            int(defender_unit.y),
            move_code,
            mode=0,
        )
        if not bool(projected.get('ok', False)):
            continue
        xy = (int(projected['x']), int(projected['y']))
        if xy == (int(attacker_unit.x), int(attacker_unit.y)):
            open_contact_cells.append(xy)
            continue
        index = xy[1] * int(_terrain.GBA_BATTLE_WIDTH) + xy[0]
        contact_bitmap[index // 8] |= 1 << (index % 8)
        blocked_cells.append(xy)
    if len(open_contact_cells) != 1 or len(blocked_cells) != 5:
        raise ValueError(
            'Q09 contact constraint requires one open occupied contact cell and five blocked empty neighbors'
        )
    battle.battle_cell_bitmap = bytes(contact_bitmap)
    current_city_raw = bytearray(bytes(getattr(battle, 'gba_current_city_work_raw', b'') or b''))
    if len(current_city_raw) != 0x64:
        raise ValueError('Q09 contact constraint requires exact 0x64-byte current-city work')
    current_city_raw[0x46:0x46 + len(contact_bitmap)] = contact_bitmap
    battle.gba_current_city_work_raw = bytes(current_city_raw)
    state.gba_last_battle_current_city_work = bytes(current_city_raw)
    contact_constraint = {
        'predicate_addr': 0x0803E8EC,
        'selector_addr': 0x08025BC0,
        'current_city_work_base': 0x0200F3EC,
        'bitmap_offset': 0x46,
        'defender_officer_id': 2,
        'defender_xy': (int(defender_unit.x), int(defender_unit.y)),
        'open_contact_xy': open_contact_cells[0],
        'blocked_empty_neighbors': tuple(blocked_cells),
        'bitmap_hex': bytes(contact_bitmap).hex(),
    }
    battle.battle_ai_regression_init_work_fixture = {
        "power_on_addr": int(power_on["addr"]),
        "preclear_raw_sha256": sha256(preclear_raw).hexdigest(),
        "clear_addr": int(cleared["clear_addr"]),
        "root_insert_chain": tuple(
            dict(row) for row in tuple(init_work.get("root_insertion_rows", ()) or ())
        ),
        "inserted_root_officer_ids": tuple(
            int(value) for value in tuple(init_work.get("inserted_root_officer_ids", ()) or ())
        ),
        "deployment_apply_addr": 0x08047770,
        "deployment_rows": tuple(deployment_rows),
        "target_city_trace": dict(target_city_trace),
        "direction_atlas_reload_addr": int(_commands.GBA_BATTLE_DIRECTION_ATLAS_RELOAD_ADDR),
        "direction_atlas_rows": tuple(tuple(row) for row in battle.direction_priority_atlas),
        "contact_constraint": contact_constraint,
        "fresh_work_entry": {
            key: value for key, value in fresh_work.items()
            if key not in ("current_city_work_raw", "current_battle_work_raw")
        },
    }
    return state, packet


# ---------------------------------------------------------------------------
# Scenario runners
# ---------------------------------------------------------------------------


def _result_nested_int(result: Mapping[str, Any], key: str, nested_key: str | None = None, default: int = 0) -> int:
    if key in result:
        try:
            return int(result.get(key) or 0)
        except Exception:
            return int(default)
    if nested_key:
        nested = result.get(nested_key, {})
        if isinstance(nested, Mapping):
            try:
                return int(nested.get(key, default) or 0)
            except Exception:
                return int(default)
    return int(default)


def _summarize_result(name: str, family: str, result: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "name": str(name),
        "family": str(family or result.get("family", result.get("action", ""))),
        "ok": bool(result.get("ok", False)),
        "blocked_reason": str(result.get("blocked_reason", result.get("reason", "")) or ""),
        "target_officer_id": int(result.get("target_officer_id", result.get("target_id", -1)) or -1),
        "target_loss": _result_nested_int(result, "target_loss", "damage", 0),
        "actor_loss": _result_nested_int(result, "actor_loss", "damage", 0),
        "target_troops_after": _result_nested_int(result, "target_troops_after", "damage", 0),
        "actor_troops_after": _result_nested_int(result, "actor_troops_after", "damage", 0),
        "candidate_count": int(result.get("candidate_count", len(tuple(result.get("candidates", ()) or ()))) or 0),
        "selected_by": str(result.get("selected_by", result.get("chosen_by", "")) or ""),
        "anchor_addrs": _extract_anchor_addrs(result),
    }


def _extract_anchor_addrs(result: Mapping[str, Any]) -> dict[str, int]:
    keys = (
        "selected_move_addr", "post_step_contact_addr", "target_chooser_addr", "attack_apply_addr",
        "apply_addr", "handler_addr", "wrapper_addr", "direct_apply_addr", "duel_resolver_addr",
        "ranged_damage_core_addr", "catapult_damage_core_addr", "mutual_damage_resolver_addr",
    )
    out: dict[str, int] = {}
    for key in keys:
        if key in result:
            try:
                out[key] = int(result[key])
            except Exception:
                pass
    return out


def _battle_state_summary(state: GameState) -> dict[str, Any]:
    battle = getattr(state, "battle", None)
    return {
        "officers": tuple(
            {
                "id": int(getattr(off, "id", -1)),
                "force_id": int(getattr(off, "force_id", -1)),
                "xy": (int(getattr(off, "battle_runtime_x", getattr(off, "battle_x", -1))), int(getattr(off, "battle_runtime_y", getattr(off, "battle_y", -1)))),
                "troops": int(getattr(off, "battle_runtime_b12", getattr(off, "unit_soldiers", 0)) or 0),
                "cost": int(getattr(off, "battle_side_cost_byte", getattr(off, "battle_runtime_b07", 0)) or 0),
                "status": int(getattr(off, "battle_status_flags", 0) or 0),
                "morale": int(getattr(off, "morale", 0) or 0),
            }
            for off in sorted(list(getattr(state, "officers", []) or []), key=lambda o: int(getattr(o, "id", -1)))
        ),
        "battle": {
            "fire_cells": tuple(getattr(battle, "fire_cells", ()) or ()) if battle is not None else (),
            "last_attack_family": str(dict(getattr(battle, "last_battle_attack", {}) or {}).get("family", "")) if battle is not None else "",
            "move_history_count": len(list(getattr(battle, "battle_move_history", []) or [])) if battle is not None else 0,
            "attack_history_count": len(list(getattr(battle, "battle_attack_history", []) or [])) if battle is not None else 0,
            "contact_history_count": len(list(getattr(battle, "battle_contact_history", []) or [])) if battle is not None else 0,
            "gate_state": int(getattr(battle, "gate_state_0200f3ec11", 0) or 0) if battle is not None else 0,
        },
    }


def _run_command_cases() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, str]]:
    cases: list[tuple[str, str, Any]] = [
        ("movement_selected_step", "movement", lambda: (_movement_state(), lambda s: _move.gba_battle_execute_selected_move(s, 1, 3, 2, move_budget=9, allow_direct_move=True))),
        ("local_attack_adjacent", "normal_attack", lambda: (_adjacent_state(), lambda s: _contact.gba_battle_local_attack_shell(s, 1, manual_target_id=2))),
        ("ranged_xbow_distance", "ranged", lambda: (_ranged_state(actor_unit=2), lambda s: _contact.gba_battle_ranged_or_bombard_attack_shell(s, 1, target_id=2))),
        ("catapult_bombard", "catapult", lambda: (_ranged_state(actor_unit=6), lambda s: _contact.gba_battle_ranged_or_bombard_attack_shell(s, 1, target_id=2, catapult=True))),
        ("cooperative_issei", "cooperative", lambda: (_cooperative_state(), lambda s: _contact.gba_battle_cooperative_attack_shell(s, 1, target_id=2))),
        ("direct_assault", "assault", lambda: (_adjacent_state(actor_unit=1), lambda s: _contact.gba_battle_direct_assault_shell(s, 1, target_id=2))),
        ("duel_resolver", "duel", lambda: (_adjacent_state(actor_unit=1), lambda s: _contact.gba_battle_duel_challenge_shell(s, 1, target_id=2))),
        ("fire_arrow_naval", "fire_arrow", lambda: (_ranged_state(actor_unit=2, target_x=3, target_y=2, actor_skills=("skill_fire",), naval=True), lambda s: _contact.gba_battle_fire_arrow_shell(s, 1, target_id=2))),
        ("fire_stratagem_cell", "fire_stratagem", lambda: (_fire_state(), lambda s: _contact.gba_battle_fire_stratagem_shell(s, 1))),
        ("taunt_morale", "taunt", lambda: (_adjacent_state(actor_skills=("skill_taunt",)), lambda s: _contact.gba_battle_taunt_shell(s, 1, target_id=2))),
        ("confusion_status", "confusion", lambda: (_adjacent_state(actor_skills=("skill_confusion",)), lambda s: _contact.gba_battle_confusion_shell(s, 1, target_id=2))),
    ]
    trace: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    per_hash: dict[str, str] = {}
    for idx, (name, family, builder) in enumerate(cases):
        _set_seed(0xBA1000 + idx)
        state, runner = builder()
        result = dict(runner(state))
        summary = _summarize_result(name, family, result)
        state_summary = _battle_state_summary(state)
        trace.append({"case_index": idx, "summary": summary, "result": result})
        summaries.append({"case_index": idx, "name": name, "family": family, "summary": summary, "state_summary": state_summary})
        per_hash[name] = sha256(_stable_json_bytes({"result": result, "state": state_summary})).hexdigest()
    return trace, summaries, per_hash


def _run_scene_loop_case() -> dict[str, Any]:
    _set_seed(0xBA2000)
    state, packet = _scene_loop_state()
    result = dict(_loop.gba_battle_scene_main_loop(state, source_city_id=0, target_city_id=1, launch_packet=packet, max_rounds=15, apply_settlement=False))
    actions = tuple(dict(a) for a in tuple(result.get("actions", ()) or ()))
    action_counts: dict[str, int] = {}
    for action in actions:
        name = str(action.get("action", ""))
        action_counts[name] = action_counts.get(name, 0) + 1
    contact_constraint = dict(
        dict(getattr(state.battle, 'battle_ai_regression_init_work_fixture', {}) or {}).get(
            'contact_constraint',
            {},
        )
        or {}
    )
    post_battle_clear = dict(result.get("post_battle_init_work_clear_0804e304_080bae44", {}) or {})
    init_raw_after = bytes(getattr(state, "gba_last_battle_init_block_raw", b"") or b"")
    init_officer_ids_after = (
        tuple(
            int.from_bytes(init_raw_after[0x10 + slot * 0x10 + 0x08:0x10 + slot * 0x10 + 0x0A], "little")
            for slot in range(22)
        )
        if len(init_raw_after) == 0x280
        else ()
    )
    compact_actions = tuple(
        {
            "round_no": int(a.get("round_no", 0) or 0),
            "actor_id": int(a.get("actor_id", -1) or -1),
            "side": int(a.get("side", -1) or -1),
            "action": str(a.get("action", "")),
            "target_id": int(a.get("target_id", -1) or -1),
            "from": (int(a.get("from_x", -1) or -1), int(a.get("from_y", -1) or -1)),
            "to": (int(a.get("to_x", -1) or -1), int(a.get("to_y", -1) or -1)),
            "target_loss": int(a.get("target_loss", 0) or 0),
            "actor_loss": int(a.get("actor_loss", 0) or 0),
        }
        for a in actions
    )
    return {
        "ok": bool(result.get("ok", False)),
        "resolution": str(result.get("resolution", "")),
        "winner_side": int(result.get("winner_side", -1) or -1),
        "round_count": int(result.get("round_count", 0) or 0),
        "action_count": int(result.get("action_count", len(actions)) or 0),
        "action_counts": action_counts,
        "fixture_contact_constraint": contact_constraint,
        "attacker_troops_after": int(result.get("attacker_troops_after", 0) or 0),
        "defender_troops_after": int(result.get("defender_troops_after", 0) or 0),
        "native_battle_body_pending": bool(result.get("native_battle_body_pending", True)),
        "current_battle_city_tick_modeled": bool(result.get("current_battle_city_tick_modeled", False)),
        "post_battle_init_work_clear": {
            "clear_addr": int(post_battle_clear.get("clear_addr", 0) or 0),
            "scene_active_0201ce48": bool(post_battle_clear.get("scene_active_0201ce48", False)),
            "entry_count": int(post_battle_clear.get("entry_count", 0) or 0),
            "officer_ids_after": init_officer_ids_after,
            "state_battle_raw_match": bool(
                state.battle is not None
                and init_raw_after == bytes(getattr(state.battle, "battle_template_init_block", b"") or b"")
            ),
        },
        "actions_compact": compact_actions,
        "anchors": {
            "main_loop_addr": int(result.get("main_loop_addr", 0) or 0),
            "move_exec_addr": int(result.get("move_exec_addr", 0) or 0),
            "target_chooser_addr": int(result.get("target_chooser_addr", 0) or 0),
            "normal_attack_addr": int(result.get("normal_attack_addr", 0) or 0),
        },
    }


def _surface_anchor_matrix() -> dict[str, Any]:
    route_surface = dict(_route.gba_battle_route_runtime_surface())
    move_surface = dict(_move.gba_battle_move_runtime_surface())
    contact_surface = dict(_contact.gba_battle_contact_runtime_surface())
    return {
        "route": {
            "builder": int(route_surface.get("route_builder_addr", 0) or 0),
            "core": int(route_surface.get("route_core_addr", 0) or 0),
            "reverse": int(route_surface.get("reverse_path_addr", 0) or 0),
            "score_grid_base": int(route_surface.get("route_score_grid_base", 0) or 0),
        },
        "move": {
            "selected": int(move_surface.get("selected_move_addr", 0) or 0),
            "direct": int(move_surface.get("direct_move_predicate_addr", 0) or 0),
            "reach": int(move_surface.get("reachability_predicate_addr", 0) or 0),
            "runtime_xy": int(move_surface.get("runtime_xy_write_addr", 0) or 0),
            "local_target": int(move_surface.get("local_target_chooser_addr", 0) or 0),
        },
        "contact": {
            "post_step": int(contact_surface.get("post_step_contact_addr", 0) or 0),
            "hazard": int(contact_surface.get("engineering_hazard_apply_addr", 0) or 0),
            "target": int(contact_surface.get("local_target_chooser_addr", 0) or 0),
            "attack": int(contact_surface.get("attack_apply_addr", 0) or 0),
            "mutual": int(contact_surface.get("mutual_damage_resolver_addr", 0) or 0),
            "ranged": int(contact_surface.get("ranged_apply_addr", 0) or 0),
            "catapult": int(contact_surface.get("catapult_apply_addr", 0) or 0),
            "duel": int(contact_surface.get("duel_resolver_addr", 0) or 0),
            "pending_native_flags": tuple(contact_surface.get("pending_native_flags", ()) or ()),
        },
    }


def build_gba_battle_ai_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    trace, summaries, per_hash = _run_command_cases()
    scene_loop = _run_scene_loop_case()
    anchor_matrix = _surface_anchor_matrix()
    scenario_matrix = {
        "quality_plan_item": BATTLE_AI_QUALITY_PLAN_ITEM,
        "command_case_count": len(trace),
        "ok_command_case_count": sum(1 for row in trace if bool(dict(row.get("summary", {}) or {}).get("ok", False))),
        "families": tuple(str(dict(row.get("summary", {}) or {}).get("family", "")) for row in trace),
        "scene_action_count": int(scene_loop.get("action_count", 0) or 0),
        "scene_attack_count": int(dict(scene_loop.get("action_counts", {}) or {}).get("attack", 0) or 0),
        "scene_move_count": int(dict(scene_loop.get("action_counts", {}) or {}).get("move", 0) or 0),
        "surface_anchor_matrix": anchor_matrix,
        "root": "source_bundle",
    }
    payloads: dict[str, tuple[str, Any]] = {
        "battle_ai_tactical_trace_json": ("battle_ai_tactical_trace", trace),
        "battle_ai_state_summary_json": ("battle_ai_state_summary", summaries),
        "battle_ai_action_hashes_json": ("battle_ai_action_hashes", per_hash),
        "battle_ai_scene_loop_json": ("battle_ai_scene_loop", scene_loop),
        "battle_ai_surface_anchor_json": ("battle_ai_surface_anchor", anchor_matrix),
        "battle_ai_scenario_matrix_json": ("battle_ai_scenario_matrix", scenario_matrix),
    }
    entries = [
        _entry(name, kind, payload, version=BATTLE_AI_REGRESSION_VERSION, stage_name=BATTLE_AI_STAGE_NAME)
        for name, (kind, payload) in sorted(payloads.items())
    ]
    body: dict[str, Any] = {
        "version": BATTLE_AI_REGRESSION_VERSION,
        "stage_name": BATTLE_AI_STAGE_NAME,
        "quality_plan_item": BATTLE_AI_QUALITY_PLAN_ITEM,
        "scenario_count": 2,
        "command_case_count": len(trace),
        "ok_command_case_count": scenario_matrix["ok_command_case_count"],
        "scene_action_count": scenario_matrix["scene_action_count"],
        "scene_attack_count": scenario_matrix["scene_attack_count"],
        "trace": trace,
        "summaries": summaries,
        "scene_loop": scene_loop,
        "surface_anchor_matrix": anchor_matrix,
        "scenario_matrix": scenario_matrix,
        "entries": entries,
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


def verify_gba_battle_ai_regression(manifest: Mapping[str, Any] | None = None) -> GbaBattleAiRegressionReport:
    data = build_gba_battle_ai_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in tuple(data.get("entries", ()) or ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_BATTLE_AI_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1
    if int(data.get("command_case_count", 0)) < 10:
        mismatches.append("command_case_count: expected at least 10 tactical command cases")
    if int(data.get("ok_command_case_count", 0)) < 9:
        mismatches.append("ok_command_case_count: expected at least 9 successful tactical command cases")
    if int(data.get("scene_action_count", 0)) < 20:
        mismatches.append("scene_action_count: expected battle scene loop to produce actions")
    if int(data.get("scene_attack_count", 0)) < 1:
        mismatches.append("scene_attack_count: expected battle scene loop to produce attacks")
    scene_counts = dict(dict(data.get("scene_loop", {}) or {}).get("action_counts", {}) or {})
    if int(scene_counts.get("move", 0) or 0) < 1:
        mismatches.append("scene_move_count: expected battle scene loop to produce movement")
    post_battle_clear = dict(dict(data.get("scene_loop", {}) or {}).get("post_battle_init_work_clear", {}) or {})
    if int(post_battle_clear.get("clear_addr", 0) or 0) != 0x080BAE44:
        mismatches.append(f"post-battle init-work clear address mismatch: {post_battle_clear}")
    if int(post_battle_clear.get("entry_count", 0) or 0) != 22:
        mismatches.append(f"post-battle init-work clear entry count mismatch: {post_battle_clear}")
    if tuple(post_battle_clear.get("officer_ids_after", ()) or ()) != (0,) * 22:
        mismatches.append(f"post-battle init-work officer slots were not cleared: {post_battle_clear}")
    if post_battle_clear.get("state_battle_raw_match") is not True:
        mismatches.append(f"post-battle init-work mirrors diverged: {post_battle_clear}")
    contact_anchors = dict(dict(data.get("surface_anchor_matrix", {}) or {}).get("contact", {}) or {})
    if tuple(contact_anchors.get("pending_native_flags", ()) or ()):  # Q09 should not reopen boundary-level flags.
        mismatches.append(f"contact pending_native_flags reopened: {contact_anchors.get('pending_native_flags')}")
    return GbaBattleAiRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", BATTLE_AI_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", BATTLE_AI_STAGE_NAME)),
        scenario_count=int(data.get("scenario_count", 0)),
        command_case_count=int(data.get("command_case_count", 0)),
        ok_command_case_count=int(data.get("ok_command_case_count", 0)),
        scene_action_count=int(data.get("scene_action_count", 0)),
        scene_attack_count=int(data.get("scene_attack_count", 0)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_BATTLE_AI_HASHES),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        manifest_sha256=str(data.get("manifest_sha256", "")),
    )


def describe_gba_battle_ai_regression(report_or_manifest: GbaBattleAiRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_battle_ai_regression_manifest()
        report = verify_gba_battle_ai_regression(manifest)
    elif isinstance(report_or_manifest, GbaBattleAiRegressionReport):
        report = report_or_manifest
        manifest = build_gba_battle_ai_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_battle_ai_regression(manifest)
    lines = [
        f"GBA battle AI tactical scenario regression v{report.version}: ok={bool(report.ok)} "
        f"cases={report.command_case_count} ok_cases={report.ok_command_case_count} "
        f"scene_actions={report.scene_action_count} scene_attacks={report.scene_attack_count} "
        f"entries={report.entry_count} expected={report.matched_expected_count}/{report.expected_count}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_battle_ai_regression(path: str | Path, *, root: str | Path | None = None) -> str:
    payload = build_gba_battle_ai_regression_manifest(root)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_battle_ai_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("battle AI regression root must be a JSON object")
    return data


def battle_ai_regression_surface() -> dict[str, Any]:
    return {
        "version": BATTLE_AI_REGRESSION_VERSION,
        "stage_name": BATTLE_AI_STAGE_NAME,
        "quality_plan_item": BATTLE_AI_QUALITY_PLAN_ITEM,
        "battle_ai_tactical_scenario_corpus_modeled": True,
        "expected_entry_count": len(EXPECTED_BATTLE_AI_HASHES),
        "source_only": True,
        "native_battle_ai_tactical_corpus_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    manifest = build_gba_battle_ai_regression_manifest()
    report = verify_gba_battle_ai_regression(manifest)
    for line in describe_gba_battle_ai_regression(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "BATTLE_AI_REGRESSION_VERSION",
    "BATTLE_AI_STAGE_NAME",
    "BATTLE_AI_QUALITY_PLAN_ITEM",
    "EXPECTED_BATTLE_AI_HASHES",
    "GbaBattleAiRegressionReport",
    "build_gba_battle_ai_regression_manifest",
    "verify_gba_battle_ai_regression",
    "describe_gba_battle_ai_regression",
    "write_gba_battle_ai_regression",
    "read_gba_battle_ai_regression",
    "battle_ai_regression_surface",
]
