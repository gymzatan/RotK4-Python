"""Audit war launch materialization across every scenario war target."""

from __future__ import annotations

import os
from pathlib import Path

import assets
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data.localization import apply_language_to_state, set_language  # noqa: E402
from rotk_game.data.scenario_data import build_scenario  # noqa: E402
from rotk_game.data.battle_terrain import gba_battle_cell_blocked  # noqa: E402
from rotk_game.data.battle_route import gba_battle_project_neighbor, gba_battle_route_valid_cell  # noqa: E402
from rotk_game.game.commands import (  # noqa: E402
    GBA_WAR_GLOBAL_IMMEDIATE_BATTLE_FLAG,
    GBA_WAR_REINFORCEMENT_TAIL_ADDR,
    _gba_war_default_unit_type,
    gba_war_launch_apply,
    gba_war_target_candidates,
)


def _active_officers_with_troops(state, city_id: int) -> list:
    return [
        officer for officer in state.get_city_officers(int(city_id))
        if officer.is_alive
        and not officer.is_captured
        and int(getattr(officer, "unit_soldiers", 0)) > 0
    ]


def _assert_battle_units_on_valid_deploy_cells(scenario_id: int, force_id: int, source_city_id: int, target_city_id: int, battle) -> None:
    low_layer = bytes(getattr(battle, "terrain_low_layer", b"") or b"")
    if len(low_layer) != 220:
        raise AssertionError(
            f"scenario={scenario_id} force={force_id} {source_city_id}->{target_city_id}: "
            f"battle terrain layer has {len(low_layer)} cells"
        )
    summary = dict(getattr(battle, "battle_scene_materialize_summary", {}) or {})
    traces = tuple(dict(row) for row in tuple(summary.get("deployment_traces", ()) or ()) if isinstance(row, dict))
    if not traces:
        raise AssertionError(
            f"scenario={scenario_id} force={force_id} {source_city_id}->{target_city_id}: "
            "deployment trace is missing"
        )
    for trace in traces:
        officer_id = int(trace.get("officer_id", -1))
        trace_x = int(trace.get("x", -1))
        trace_y = int(trace.get("y", -1))
        if not (0 <= trace_x < 20 and 0 <= trace_y < 11):
            raise AssertionError(
                f"scenario={scenario_id} force={force_id} {source_city_id}->{target_city_id}: "
                f"officer {officer_id} deployment trace outside battle map at ({trace_x},{trace_y})"
            )
        deploy = dict(trace.get("deploy", {}) or {})
        candidate_count = int(deploy.get("candidate_count", trace.get("candidate_count", 0)) or 0)
        if candidate_count <= 0:
            raise AssertionError(
                f"scenario={scenario_id} force={force_id} {source_city_id}->{target_city_id}: "
                f"officer {officer_id} deployment selector produced no candidates at ({trace_x},{trace_y})"
            )

    for unit in list(getattr(battle, "units", []) or []):
        officer_id = int(getattr(unit, "officer_id", -1))
        x = int(getattr(unit, "x", -1))
        y = int(getattr(unit, "y", -1))
        if not (0 <= x < 20 and 0 <= y < 11):
            raise AssertionError(
                f"scenario={scenario_id} force={force_id} {source_city_id}->{target_city_id}: "
                f"officer {officer_id} deployed outside battle map at ({x},{y})"
            )


def _battle_passable_components(low_layer: bytes) -> tuple[frozenset[tuple[int, int]], ...]:
    passable = {
        (x, y)
        for y in range(11)
        for x in range(20)
        if gba_battle_route_valid_cell(x, y) and not gba_battle_cell_blocked(low_layer, x, y)
    }
    components: list[frozenset[tuple[int, int]]] = []
    seen: set[tuple[int, int]] = set()
    for start in sorted(passable, key=lambda cell: (cell[1], cell[0])):
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        cells: set[tuple[int, int]] = set()
        while stack:
            x, y = stack.pop()
            cells.add((x, y))
            for direction in range(1, 7):
                projected = gba_battle_project_neighbor(low_layer, x, y, direction, mode=1)
                if not bool(projected.get("ok", False)):
                    continue
                neighbor = (int(projected.get("x", -1)), int(projected.get("y", -1)))
                if neighbor in passable and neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
        components.append(frozenset(cells))
    return tuple(components)


def _assert_battle_units_share_passable_component(scenario_id: int, force_id: int, source_city_id: int, target_city_id: int, battle) -> None:
    low_layer = bytes(getattr(battle, "terrain_low_layer", b"") or b"")
    components = _battle_passable_components(low_layer)
    unit_components: dict[int, int] = {}
    for unit in list(getattr(battle, "units", []) or []):
        if not bool(getattr(unit, "is_alive", True)):
            continue
        cell = (int(getattr(unit, "x", -1)), int(getattr(unit, "y", -1)))
        for index, component in enumerate(components):
            if cell in component:
                unit_components[int(getattr(unit, "officer_id", -1))] = index
                break
    used = set(unit_components.values())
    if len(used) > 1:
        raise AssertionError(
            f"scenario={scenario_id} force={force_id} {source_city_id}->{target_city_id}: "
            f"battle units are split across disconnected passable components {unit_components}"
        )


def _first_enemy_launch_fixture():
    for scenario_id in range(6):
        base_state = build_scenario(scenario_id)
        apply_language_to_state(base_state, "chs")
        for force in list(getattr(base_state, "forces", []) or []):
            if not bool(getattr(force, "is_alive", False)):
                continue
            force_id = int(getattr(force, "id", -1))
            for source_city_id in list(getattr(force, "cities", []) or []):
                source_city = base_state.get_city(int(source_city_id))
                if source_city is None or int(getattr(source_city, "force_id", -1)) != force_id:
                    continue
                if not _active_officers_with_troops(base_state, int(source_city.id)):
                    continue
                for target_city in list(gba_war_target_candidates(base_state, force, source_city)):
                    if target_city is None or int(getattr(target_city, "force_id", -1)) == force_id:
                        continue
                    return scenario_id, force_id, int(source_city.id), int(target_city.id)
    raise AssertionError("no enemy launch fixture found")


def audit_reinforcement_tail_mode_flag_split() -> None:
    scenario_id, force_id, source_city_id, target_city_id = _first_enemy_launch_fixture()
    for mode_flag, expect_immediate in ((0, True), (1, False)):
        state = build_scenario(scenario_id)
        apply_language_to_state(state, "chs")
        force = state.get_force(force_id)
        source_city = state.get_city(source_city_id)
        target_city = state.get_city(target_city_id)
        if force is None or source_city is None or target_city is None:
            raise AssertionError("reinforcement launch fixture missing")
        selected = _active_officers_with_troops(state, source_city_id)[:1]
        if not selected:
            raise AssertionError("reinforcement launch fixture has no officer")
        officer = selected[0]
        unit_row = {
            "officer_ids": [int(officer.id)],
            "unit_type": int(_gba_war_default_unit_type(officer, source_city)),
            "troops_100": 1,
        }
        result = gba_war_launch_apply(
            state,
            force,
            source_city,
            target_city,
            [int(officer.id)],
            unit_rows=[unit_row],
            carried_gold=0,
            carried_food=0,
            carried_catapults=0,
            carried_rams=0,
            reinforcement=True,
            current_city_work_mode_flag=mode_flag,
        )
        if not bool(result.get("ok", False)):
            raise AssertionError(f"reinforcement launch failed mode_flag={mode_flag}: {result}")
        if int(result.get("handoff_addr", 0)) != GBA_WAR_REINFORCEMENT_TAIL_ADDR:
            raise AssertionError(f"reinforcement launch used wrong tail mode_flag={mode_flag}: {result}")
        if int(result.get("current_city_work_mode_flag", -1)) != mode_flag:
            raise AssertionError(f"reinforcement launch lost current_city_work mode flag: {result}")
        if bool(result.get("immediate_battle_handoff", False)) != expect_immediate:
            raise AssertionError(f"reinforcement immediate split mismatch mode_flag={mode_flag}: {result}")
        expected_flag = GBA_WAR_GLOBAL_IMMEDIATE_BATTLE_FLAG if expect_immediate else 0
        if int(result.get("global_flag_02013500_bit", 0)) != expected_flag:
            raise AssertionError(f"reinforcement global flag mismatch mode_flag={mode_flag}: {result}")
        launch = dict(getattr(state, "gba_last_war_launch", {}) or {})
        expected_kind = "immediate_reinforcement_handoff" if expect_immediate else "deferred_or_reinforcement_return"
        if str(launch.get("handoff_kind", "")) != expected_kind:
            raise AssertionError(f"reinforcement handoff kind mismatch mode_flag={mode_flag}: {launch}")
        battle_scene = result.get("battle_scene_loop", {})
        if not isinstance(battle_scene, dict):
            battle_scene = {}
        resolution = str(battle_scene.get("resolution", "unresolved") or "unresolved")
        if expect_immediate:
            if not bool(result.get("battle_scene_ready", False)):
                raise AssertionError(f"reinforcement immediate handoff did not report ready battle mode_flag={mode_flag}: {result}")
            if bool(result.get("battle_scene_main_loop_modeled", False)) or resolution != "unresolved":
                raise AssertionError(f"reinforcement immediate handoff unexpectedly auto-resolved mode_flag={mode_flag}: {result}")
            if getattr(state, "battle", None) is None:
                raise AssertionError(f"reinforcement immediate handoff did not leave active battle mode_flag={mode_flag}: {result}")
        else:
            if bool(result.get("battle_scene_ready", False)) or bool(result.get("battle_scene_main_loop_modeled", False)):
                raise AssertionError(f"reinforcement deferred return unexpectedly entered battle loop mode_flag={mode_flag}: {result}")
            if str(battle_scene.get("reason", "")) != "no_immediate_battle_handoff":
                raise AssertionError(f"reinforcement deferred return reason mismatch mode_flag={mode_flag}: {result}")
        records = list(getattr(state, "gba_war_launch_records", []) or [])
        if not records or bool(records[-1].immediate_battle_handoff) != expect_immediate:
            raise AssertionError(f"reinforcement launch record mismatch mode_flag={mode_flag}: {records}")


def audit_war_launch_matrix() -> int:
    set_language("chs")
    checked = 0
    for scenario_id in range(6):
        base_state = build_scenario(scenario_id)
        apply_language_to_state(base_state, "chs")
        for force in list(getattr(base_state, "forces", []) or []):
            if not bool(getattr(force, "is_alive", False)):
                continue
            force_id = int(getattr(force, "id", -1))
            for source_city_id in list(getattr(force, "cities", []) or []):
                source_city = base_state.get_city(int(source_city_id))
                if source_city is None or int(getattr(source_city, "force_id", -1)) != force_id:
                    continue
                if not _active_officers_with_troops(base_state, int(source_city.id)):
                    continue
                targets = list(gba_war_target_candidates(base_state, force, source_city))
                for target_city in targets:
                    if target_city is None or int(getattr(target_city, "force_id", -1)) == force_id:
                        continue
                    state = build_scenario(scenario_id)
                    apply_language_to_state(state, "chs")
                    launch_force = state.get_force(force_id)
                    launch_source = state.get_city(int(source_city.id))
                    launch_target = state.get_city(int(target_city.id))
                    if launch_force is None or launch_source is None or launch_target is None:
                        raise AssertionError(
                            f"scenario={scenario_id} force={force_id} "
                            f"{int(source_city.id)}->{int(target_city.id)}: launch fixture missing"
                        )
                    selected = _active_officers_with_troops(state, int(launch_source.id))[:1]
                    if not selected:
                        continue
                    officer = selected[0]
                    unit_row = {
                        "officer_ids": [int(officer.id)],
                        "unit_type": int(_gba_war_default_unit_type(officer, launch_source)),
                        "troops_100": 1,
                    }
                    result = gba_war_launch_apply(
                        state,
                        launch_force,
                        launch_source,
                        launch_target,
                        [int(officer.id)],
                        unit_rows=[unit_row],
                        carried_gold=0,
                        carried_food=0,
                        carried_catapults=0,
                        carried_rams=0,
                        reinforcement=False,
                    )
                    battle = getattr(state, "battle", None)
                    if not bool(result.get("ok", False)):
                        raise AssertionError(
                            f"scenario={scenario_id} force={force_id} "
                            f"{int(launch_source.id)}->{int(launch_target.id)}: launch failed {result}"
                        )
                    battle_scene = result.get("battle_scene_loop", {})
                    if not isinstance(battle_scene, dict):
                        battle_scene = {}
                    resolution = str(battle_scene.get("resolution", "unresolved") or "unresolved")
                    if resolution != "unresolved":
                        if battle is not None:
                            raise AssertionError(
                                f"scenario={scenario_id} force={force_id} "
                                f"{int(launch_source.id)}->{int(launch_target.id)}: resolved battle left active state {result}"
                            )
                        settlement = battle_scene.get("settlement", {})
                        if isinstance(settlement, dict) and "target_city_owner_after" in settlement:
                            expected_owner = int(settlement.get("target_city_owner_after", -1))
                            actual_owner = int(getattr(launch_target, "force_id", -2))
                            if actual_owner != expected_owner:
                                raise AssertionError(
                                    f"scenario={scenario_id} force={force_id} "
                                    f"{int(launch_source.id)}->{int(launch_target.id)}: settlement owner mismatch {actual_owner}!={expected_owner}"
                                )
                    else:
                        if battle is None:
                            raise AssertionError(
                                f"scenario={scenario_id} force={force_id} "
                                f"{int(launch_source.id)}->{int(launch_target.id)}: unresolved launch missing active battle {result}"
                            )
                        _assert_battle_units_on_valid_deploy_cells(
                            scenario_id,
                            force_id,
                            int(launch_source.id),
                            int(launch_target.id),
                            battle,
                        )
                        _assert_battle_units_share_passable_component(
                            scenario_id,
                            force_id,
                            int(launch_source.id),
                            int(launch_target.id),
                            battle,
                        )
                    checked += 1
    if checked <= 0:
        raise AssertionError("war launch matrix did not check any battles")
    return checked


def main() -> int:
    checked = audit_war_launch_matrix()
    audit_reinforcement_tail_mode_flag_split()
    print(f"war launch matrix audit OK: checked={checked}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
