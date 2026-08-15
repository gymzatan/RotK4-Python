"""Audit player-visible battle command UI output."""

from __future__ import annotations

import builtins
import csv
import contextlib
import io
import os
import re
import sys
from pathlib import Path
from typing import Callable

import assets
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data.localization import apply_language_to_state, set_language, t, translate_output  # noqa: E402
from rotk_game.data.scenario_data import build_scenario  # noqa: E402
from rotk_game.data.battle_loop import format_gba_battle_scene_result  # noqa: E402
from rotk_game.data.battle_route import (  # noqa: E402
    GBA_BATTLE_CELL_COUNT,
    gba_battle_cell_index,
    gba_battle_project_neighbor,
)
from rotk_game.data.battle_move import (  # noqa: E402
    format_gba_battle_move_result,
    gba_battle_move_target_candidates,
)
from rotk_game.data.battle_init import gba_battle_flags1a_from_unit  # noqa: E402
from rotk_game.data.officer_runtime import pack_gba_officer_runtime_b_record  # noqa: E402
from rotk_game.data.battle_contact import (  # noqa: E402
    format_gba_battle_attack_result,
    format_gba_battle_contact_result,
    format_gba_battle_defection_result,
    format_gba_battle_duel_result,
    format_gba_battle_fire_stratagem_result,
    format_gba_battle_hazard_result,
    format_gba_battle_status_decay_result,
    gba_battle_fire_stratagem_targets,
    gba_battle_local_enemy_list,
    gba_battle_rockfall_targets,
)
from rotk_game.game.commands import (  # noqa: E402
    gba_war_launch_apply,
    gba_war_candidate_officers,
    _gba_war_default_unit_type,
    cmd_battle_environment_preview,
    cmd_battle_contact_preview,
    cmd_gba_battle_catapult_bombard,
    cmd_gba_battle_chain,
    cmd_gba_battle_confusion,
    cmd_gba_battle_cooperative_assault,
    cmd_gba_battle_defection,
    cmd_gba_battle_direct_assault,
    cmd_gba_battle_duel,
    cmd_gba_battle_engineering_hazard,
    cmd_gba_battle_false_report,
    cmd_gba_battle_fire_arrow,
    cmd_gba_battle_fire_clear,
    cmd_gba_battle_fire_stratagem,
    cmd_gba_battle_friendly_fire,
    cmd_gba_battle_gate_repair,
    cmd_gba_battle_local_attack,
    cmd_battle_move_preview,
    cmd_gba_battle_post_step_contact,
    cmd_gba_battle_ranged_attack,
    cmd_gba_battle_rockfall,
    cmd_gba_battle_selected_move,
    cmd_gba_battle_status_decay,
    cmd_gba_battle_taunt,
    cmd_gba_battle_weather_change,
    cmd_gba_battle_wind_change,
    format_gba_battle_weather_wind_result,
)
from rotk_game.game.game_loop import SangokushiGame  # noqa: E402
from rotk_game.ui.display import HEX_TERRAIN  # noqa: E402


INTERNAL_TEXT = re.compile(
    r"("
    r"\bGBA\b|"
    r"\u624b\u52a8\u76ee\u6807|"  # hand target
    r"\u76ee\u6807X|\u76ee\u6807Y|"
    r"stop_reason|no_local_enemy_targets|manual_|pending|modeled|native_|"
    r"\bmode[_ ]+[0-9A-Za-z]+|"
    r"0x[0-9A-Fa-f]{4,}|current: no active|damage core|force_trigger|"
    r"actor_not_found|actor_or_target_not_found|selected_officer_not_found|"
    r"target_cell_invalid|invalid_cell|cell_invalid|route_score_|reverse_path_|"
    r"target_gate_failed|not_allowed|gate_failed|"
    r"blocked_reason|target_id|officer_id|post_step|"
    r"attacker_victory|defender_victory|attacker_troop_total_timeout|"
    r"defender_troop_total_timeout|draw_timeout|mutual_elimination"
    r")"
)
ENGLISH_CJK = re.compile(r"[\u3400-\u9fff\u3040-\u30ff]")
NON_ENGLISH_ENGLISH_UI = re.compile(
    r"\b("
    r"Battlefield|Select|Back|Current|Weather|Wind|Field size|Valid cells|"
    r"Start a war|Reason|Round|used|lost|remaining|attacked|cannot|moved|"
    r"No active|No adjacent|Target|Officer|Map ID|Position|Troops|Status|"
    r"Info|Retreat|Resolve|Military|Gold|Food|Owner|Ruler|Unit Type|"
    r"Action|Move|Attack|Defense|Loyalty|Morale|Training"
    r")\b"
)
RAW_OFFICER_TEXT = re.compile(r"(\u6b66\u5c06\s*#?\d+|\u6b66\u5c07\s*#?\d+|officer\s+#?\d+)", re.IGNORECASE)


Handler = tuple[str, Callable[[SangokushiGame], None]]


def _handlers() -> list[Handler]:
    return [
        ("status", lambda game: game._show_battlefield()),
        ("move", lambda game: game._handle_battle_move_shell()),
        ("move_no_targets", lambda game: game._handle_battle_move_shell()),
        ("normal_attack", lambda game: game._handle_battle_contact_shell()),
        ("normal_attack_no_targets", lambda game: game._handle_battle_contact_shell()),
        ("cooperative_attack", lambda game: game._handle_gba_battle_cooperative_shell()),
        ("assault", lambda game: game._handle_gba_battle_assault_shell()),
        ("fire_arrow", lambda game: game._handle_gba_battle_fire_arrow_shell()),
        ("taunt", lambda game: game._handle_gba_battle_taunt_shell()),
        ("defection", lambda game: game._handle_gba_battle_defection_shell()),
        ("false_report", lambda game: game._handle_gba_battle_false_report_shell()),
        ("friendly_fire", lambda game: game._handle_gba_battle_friendly_fire_shell()),
        ("confusion", lambda game: game._handle_gba_battle_confusion_shell()),
        ("chain", lambda game: game._handle_gba_battle_chain_shell()),
        ("fire_clear", lambda game: game._handle_gba_battle_fire_clear_shell()),
        ("gate_repair", lambda game: game._handle_gba_battle_gate_repair_shell()),
        ("fire_stratagem", lambda game: game._handle_gba_battle_fire_stratagem_shell()),
        ("rockfall", lambda game: game._handle_gba_battle_rockfall_shell()),
        ("duel", lambda game: game._handle_gba_battle_duel_shell()),
        ("ranged", lambda game: game._handle_gba_battle_ranged_shell(catapult=False)),
        ("catapult", lambda game: game._handle_gba_battle_ranged_shell(catapult=True)),
        ("hazard", lambda game: game._handle_gba_battle_hazard_shell()),
        ("weather_change", lambda game: game._handle_gba_battle_weather_change_shell()),
        ("wind_change", lambda game: game._handle_gba_battle_wind_change_shell()),
        ("info", lambda game: game._handle_gba_battle_info_shell()),
        ("retreat", lambda game: game._handle_gba_battle_retreat_shell()),
    ]


def _build_game(language: str, handler_name: str) -> SangokushiGame:
    set_language(language)
    state = build_scenario(2)
    apply_language_to_state(state, language)

    force = state.get_force(1)
    source_city = state.get_city(22)
    target_city = state.get_city(23)
    available_attackers = gba_war_candidate_officers(state, source_city, force)
    if not available_attackers:
        raise AssertionError("battle preview audit source city has no attackers")
    selected_attackers = available_attackers[:3] if handler_name == "cooperative_attack" else available_attackers[:1]
    unit_rows = [
        {
            "officer_ids": [int(officer.id)],
            "unit_type": int(_gba_war_default_unit_type(officer, source_city)),
            "troops_100": 7,
        }
        for officer in selected_attackers
    ]
    launch = gba_war_launch_apply(
        state,
        force,
        source_city,
        target_city,
        [int(officer.id) for officer in selected_attackers],
        unit_rows=unit_rows,
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
    )
    if not launch.get("battle_scene_ready"):
        raise AssertionError(launch)
    _assert_units_on_valid_deploy_cells(language, handler_name, state)

    _shape_battle_for_command(state, handler_name)
    if handler_name == "info" and len(available_attackers) > 1 and getattr(state, "battle", None) is not None:
        attacker_units = [
            unit for unit in list(getattr(state.battle, "units", []) or [])
            if int(getattr(unit, "force_id", -1)) == int(getattr(state.battle, "attacker_force_id", -2))
        ]
        if attacker_units:
            attacker_units[0].linked_member_officer_ids = [int(available_attackers[1].id)]
    game = SangokushiGame()
    game.state = state
    game.player_force_ids = [1]
    return game


def _set_battle_low_tag(battle, x: int, y: int, tag: int) -> None:
    raw_src = getattr(battle, "terrain_low_layer", b"")
    if isinstance(raw_src, (bytes, bytearray, memoryview)):
        raw = bytearray(bytes(raw_src))
    else:
        raw = bytearray((int(v) & 0xFF) for v in raw_src)
    if len(raw) < GBA_BATTLE_CELL_COUNT:
        raw.extend(bytes([1]) * (GBA_BATTLE_CELL_COUNT - len(raw)))
    idx = gba_battle_cell_index(int(x), int(y))
    raw[idx] = (raw[idx] & 0xF0) | (int(tag) & 0x0F)
    battle.terrain_low_layer = bytes(raw[:GBA_BATTLE_CELL_COUNT])


def _shape_battle_for_command(state, handler_name: str) -> None:
    battle = state.battle
    attackers = [unit for unit in battle.units if unit.force_id == battle.attacker_force_id]
    defenders = [unit for unit in battle.units if unit.force_id == battle.defender_force_id]
    if not attackers or not defenders:
        return
    if handler_name in {"fire_arrow", "fire_stratagem"}:
        battle.weather = 0
    if handler_name == "fire_arrow":
        battle.is_naval = True

    actor_x, actor_y = (3, 5) if handler_name == "catapult" else (5, 5)
    actor_unit = attackers[0]
    target_unit = defenders[0]
    actor_unit.x = actor_x
    actor_unit.y = actor_y
    actor_unit.soldiers = 700
    actor_unit.max_soldiers = max(700, int(getattr(actor_unit, "max_soldiers", 700)))
    if handler_name == "normal_attack_no_targets":
        for offset, defender in enumerate(defenders):
            defender.x = min(19, 14 + offset)
            defender.y = min(10, 8 + (offset % 2))
            defender.soldiers = max(1, int(getattr(defender, "soldiers", 700) or 700))
            defender.max_soldiers = max(defender.soldiers, int(getattr(defender, "max_soldiers", defender.soldiers)))
            defender_officer = state.get_officer(defender.officer_id)
            if defender_officer is not None:
                defender_officer.battle_runtime_x = int(defender.x)
                defender_officer.battle_runtime_y = int(defender.y)
                defender_officer.battle_runtime_b12 = int(defender.soldiers)
                defender_officer.battle_runtime_b14 = 100
                defender_officer.battle_runtime_b15 = 100
                defender_officer.battle_runtime_b16 = 6
                defender_officer.battle_runtime_b17 = 90
                defender_officer.battle_runtime_b18 = 3
                defender_officer.battle_runtime_unit_type_code = 1
    else:
        target_unit.x = 6
        target_unit.y = 5
        target_unit.soldiers = 700
        target_unit.max_soldiers = max(700, int(getattr(target_unit, "max_soldiers", 700)))

    actor = state.get_officer(actor_unit.officer_id)
    target = state.get_officer(target_unit.officer_id)
    actor_unit_type = 6 if handler_name == "catapult" else 2

    target_x = int(getattr(target_unit, "x", 6))
    target_y = int(getattr(target_unit, "y", 5))
    for officer, x, y in ((actor, actor_x, actor_y), (target, target_x, target_y)):
        if officer is None:
            continue
        officer.battle_runtime_x = x
        officer.battle_runtime_y = y
        officer.battle_runtime_b12 = 700
        officer.battle_runtime_b14 = 100
        officer.battle_runtime_b15 = 100
        officer.battle_runtime_b16 = 6
        officer.battle_runtime_b17 = 90
        officer.battle_runtime_b18 = 3
        officer.battle_runtime_unit_type_code = actor_unit_type if officer is actor else 1
        officer.gba_runtime_a_capability_flags = (
            (1 << 16) | (1 << 18) | (1 << 19) | (1 << 20) |
            (1 << 21) | (1 << 22) | (1 << 24) | (1 << 25) | (1 << 26)
        )
        officer.skill_fire = True
        officer.skill_taunt = True
        officer.skill_false_report = True
        officer.skill_infighting = True
        officer.skill_confusion = True
        officer.skill_chain = True
        officer.skill_repair = True
        officer.skill_weather = True
        officer.skill_wind = True
        officer.skill_rockfall = True
        officer.loyalty = 50
        officer.loyalty_base = 0
        officer.compatibility = int(getattr(actor, "compatibility", 75)) if actor is not None else 75
        officer.item_flags = int(getattr(officer, "item_flags", 0)) & ~0x0008
        owning_unit = actor_unit if officer is actor else target_unit
        owning_unit.morale = 100
        owning_unit.training = 100

    if handler_name == "defection" and target is not None:
        target.loyalty = 50
        target.loyalty_base = 0
        target.compatibility = int(getattr(actor, "compatibility", 75)) if actor is not None else 75
        target_unit.unit_type = 1
        target_unit.battle_runtime_unit_type_code = 1
        target.battle_runtime_unit_type_code = 1
        target_force = state.get_force(int(getattr(target, "force_id", -1)))
        if target_force is not None and int(getattr(target_force, "ruler_id", -2)) == int(getattr(target, "id", -1)):
            target_force.ruler_id = -1

    if handler_name == "false_report" and target is not None:
        target.battle_entry_battle_class = 4
        target_unit.entry_battle_class = 4

    if handler_name in {"friendly_fire", "chain"} and len(defenders) > 1:
        victim_unit = defenders[1]
        victim = state.get_officer(victim_unit.officer_id)
        victim_unit.x = 6
        victim_unit.y = 4
        victim_unit.soldiers = max(700, int(getattr(victim_unit, "soldiers", 700) or 700))
        victim_unit.max_soldiers = max(victim_unit.soldiers, int(getattr(victim_unit, "max_soldiers", victim_unit.soldiers)))
        if victim is not None:
            victim.battle_runtime_x = 6
            victim.battle_runtime_y = 4
            victim.battle_runtime_b12 = int(victim_unit.soldiers)
            victim.battle_runtime_b14 = 100
            victim.battle_runtime_b15 = 100
            victim.battle_runtime_b16 = 6
            victim.battle_runtime_b17 = 90
            victim.battle_runtime_b18 = 3
            victim.gba_runtime_a_capability_flags = int(getattr(victim, "gba_runtime_a_capability_flags", 0)) | (1 << 18) | (1 << 22)
            victim_unit.morale = 100
            victim_unit.training = 100

    if handler_name == "move_no_targets":
        state.battle.current_battle_gate_active = True
        actor_unit.runtime_readiness_byte = 0
        actor_unit.battle_runtime_b16 = 0
        if actor is not None:
            actor.battle_runtime_b16 = 0
            actor.battle_runtime_linked_root_readiness_byte = 0

    if handler_name == "rockfall" and actor is not None:
        state.battle.terrain_mode_flag = 0
        actor.battle_runtime_b12 = 1600
        actor.unit_soldiers = 1600
        actor_unit.soldiers = 1600
        _set_battle_low_tag(state.battle, int(actor_unit.x), int(actor_unit.y), 0x0A)
        low = bytes(getattr(state.battle, "terrain_low_layer", b"") or b"")
        first = gba_battle_project_neighbor(low, int(actor_unit.x), int(actor_unit.y), 4, mode=1)
        second = gba_battle_project_neighbor(low, int(first["x"]), int(first["y"]), 4, mode=1)
        if not bool(first.get("ok", False)) or not bool(second.get("ok", False)):
            raise AssertionError(f"rockfall UI fixture projection failed: {first} {second}")
        _set_battle_low_tag(state.battle, int(first["x"]), int(first["y"]), 0x0C)
        target_unit.x = int(second["x"])
        target_unit.y = int(second["y"])
        target_unit.soldiers = 700
        target_unit.max_soldiers = max(700, int(getattr(target_unit, "max_soldiers", 700)))
        if target is not None:
            target.battle_runtime_x = int(second["x"])
            target.battle_runtime_y = int(second["y"])
            target.battle_runtime_b12 = 700
            target.battle_runtime_b14 = 100
            target.battle_runtime_b15 = 100

    actor_unit.unit_type = actor_unit_type
    actor_unit.battle_runtime_unit_type_code = actor_unit_type

    if handler_name == "cooperative_attack" and len(attackers) >= 3:
        helper_positions = ((5, 4), (6, 4))
        for helper_unit, (hx, hy) in zip(attackers[1:3], helper_positions):
            helper = state.get_officer(helper_unit.officer_id)
            helper_unit.x = hx
            helper_unit.y = hy
            helper_unit.soldiers = 700
            helper_unit.max_soldiers = max(700, int(getattr(helper_unit, "max_soldiers", 700)))
            helper_unit.unit_type = 2
            helper_unit.battle_runtime_unit_type_code = 2
            if helper is not None:
                helper.battle_runtime_x = hx
                helper.battle_runtime_y = hy
                helper.battle_runtime_b12 = 700
                helper.battle_runtime_b14 = 100
                helper.battle_runtime_b15 = 100
                helper.battle_runtime_b16 = 6
                helper.battle_runtime_b17 = 90
                helper.battle_runtime_b18 = 3
                helper.battle_runtime_unit_type_code = 2
                helper_unit.morale = 100
                helper_unit.training = 100

    _sync_shaped_battle_raw_fixture(state)


def _sync_shaped_battle_raw_fixture(state) -> None:
    """Commit the UI-only unit reshaping to the exact battle raw mirrors."""
    battle = getattr(state, "battle", None)
    if battle is None:
        raise AssertionError("shaped battle fixture has no BattleState")
    table_value = getattr(state, "gba_officer_runtime_b_table_raw", b"")
    if not isinstance(table_value, (bytes, bytearray, memoryview)) or len(bytes(table_value)) != 400 * 0x1C:
        raise AssertionError("shaped battle fixture requires the exact runtime-B table")
    table = bytearray(bytes(table_value))
    units = list(getattr(battle, "units", []) or [])
    for unit in units:
        officer_id = int(getattr(unit, "officer_id", -1))
        officer = state.get_officer(officer_id)
        if officer is None or not 1 <= officer_id <= 400:
            raise AssertionError(f"shaped battle fixture has invalid officer {officer_id}")
        officer.battle_runtime_x = int(getattr(unit, "x", -1))
        officer.battle_runtime_y = int(getattr(unit, "y", -1))
        officer.battle_runtime_b12 = max(0, min(0xFFFF, int(getattr(unit, "soldiers", 0))))
        officer.unit_soldiers = int(officer.battle_runtime_b12)
        officer.battle_runtime_b14 = max(0, min(0xFF, int(getattr(unit, "morale", 0))))
        officer.battle_runtime_b15 = max(0, min(0xFF, int(getattr(unit, "training", 0))))
        battle_class = int(getattr(unit, "entry_battle_class", getattr(officer, "battle_entry_battle_class", -1)))
        unit_type = int(getattr(unit, "unit_type", 0)) & 0x07
        flags1a = gba_battle_flags1a_from_unit(
            unit_type,
            battle_class,
            base_flags=int(getattr(officer, "battle_runtime_flags1a", 0)),
        )
        officer.battle_runtime_flags1a = int(flags1a)
        unit.battle_runtime_flags1a = int(flags1a)
        unit.runtime_readiness_byte = int(getattr(officer, "battle_runtime_b16", 0)) & 0xFF
        unit.wait_recovery = int(getattr(officer, "battle_runtime_b17", 0)) & 0xFF
        unit.runtime_capability_byte = int(getattr(officer, "battle_runtime_b18", 0)) & 0xFF
        start = (officer_id - 1) * 0x1C
        packed = pack_gba_officer_runtime_b_record(
            officer,
            state,
            base_record=bytes(table[start:start + 0x1C]),
        )
        table[start:start + 0x1C] = packed
        officer.gba_runtime_b_raw_record = bytes(packed)
    state.gba_officer_runtime_b_table_raw = bytes(table)

    work_value = getattr(battle, "gba_current_battle_work_raw", b"")
    if not isinstance(work_value, (bytes, bytearray, memoryview)) or len(bytes(work_value)) != 0x1F8:
        raise AssertionError("shaped battle fixture requires the exact 0x1F8 battle-work mirror")
    work = bytearray(bytes(work_value))
    for cell in range(20 * 11):
        offset = 0x16 + cell * 2
        work[offset:offset + 2] = (0xFFFF).to_bytes(2, "little")
    occupied: set[tuple[int, int]] = set()
    for unit in units:
        if int(getattr(unit, "soldiers", 0)) <= 0:
            continue
        x = int(getattr(unit, "x", -1))
        y = int(getattr(unit, "y", -1))
        if not 0 <= x < 20 or not 0 <= y < 11:
            continue
        if (x, y) in occupied:
            raise AssertionError(f"shaped battle fixture duplicates occupied cell {(x, y)}")
        occupied.add((x, y))
        offset = 0x16 + (y * 20 + x) * 2
        work[offset:offset + 2] = int(getattr(unit, "officer_id", -1)).to_bytes(2, "little")
    battle.gba_current_battle_work_raw = bytes(work)
    state.gba_last_battle_current_battle_work = bytes(work)


def _run_handler(game: SangokushiGame, handler_name: str, handler: Callable[[SangokushiGame], None]) -> str:
    answers = iter(["1", "1", "1", ""] if handler_name == "defection" else ["1", "1", "0", ""])
    old_input = builtins.input
    builtins.input = lambda prompt="": (print(prompt, end=""), next(answers, ""))[1]
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            handler(game)
    finally:
        builtins.input = old_input
    return buffer.getvalue()


def _capture_with_inputs(func: Callable[[], object], answers: list[str]) -> str:
    stream = iter(answers)
    old_input = builtins.input
    builtins.input = lambda prompt="": (print(prompt, end=""), next(stream, ""))[1]
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            func()
    finally:
        builtins.input = old_input
    return buffer.getvalue()


def _assert_clean(language: str, handler_name: str, output: str) -> None:
    leak = INTERNAL_TEXT.search(output)
    if leak:
        raise AssertionError(f"{language}/{handler_name}: internal text leaked: {leak.group(0)!r}\n{output}")
    if language == "en" and ENGLISH_CJK.search(output):
        raise AssertionError(f"{language}/{handler_name}: English output contains CJK text\n{output}")
    if language != "en":
        english = NON_ENGLISH_ENGLISH_UI.search(output)
        if english:
            raise AssertionError(f"{language}/{handler_name}: non-English output contains English UI text {english.group(0)!r}\n{output}")
    if not _contains_battlefield_title(output):
        raise AssertionError(f"{language}/{handler_name}: battlefield was not shown\n{output}")
    for key in ("battle.map.axis_hint", "battle.map.unit_legend", "battle.map.terrain_legend"):
        expected = t(key)
        if expected not in output:
            raise AssertionError(f"{language}/{handler_name}: battlefield guidance missing {key}\n{output}")
    if " ### " in output:
        raise AssertionError(f"{language}/{handler_name}: blocked terrain must render as a single # cell\n{output}")
    for key in (
        "label.map_marker",
        "label.position_short",
        "label.unit_type",
        "label.training_short",
        "label.status",
        "label.action_power",
        "label.action_available",
        "label.move_available",
    ):
        expected = t(key)
        if expected not in output:
            raise AssertionError(f"{language}/{handler_name}: battle status column missing {key}\n{output}")


def _assert_units_on_valid_deploy_cells(language: str, handler_name: str, game_state) -> None:
    battle = getattr(game_state, "battle", None)
    low_layer = bytes(getattr(battle, "terrain_low_layer", b"") or b"") if battle is not None else b""
    if battle is None or len(low_layer) != 220:
        raise AssertionError(f"{language}/{handler_name}: battle terrain layer is missing")
    summary = dict(getattr(battle, "battle_scene_materialize_summary", {}) or {})
    traces = tuple(dict(row) for row in tuple(summary.get("deployment_traces", ()) or ()) if isinstance(row, dict))
    if not traces:
        raise AssertionError(f"{language}/{handler_name}: deployment trace is missing")
    invalid_units = []
    for trace in traces:
        oid = int(trace.get("officer_id", -1))
        tx = int(trace.get("x", -1))
        ty = int(trace.get("y", -1))
        if not (0 <= tx < 20 and 0 <= ty < 11):
            invalid_units.append((oid, tx, ty, "deployment_trace_out_of_range"))
            continue
        deploy = dict(trace.get("deploy", {}) or {})
        if int(deploy.get("candidate_count", trace.get("candidate_count", 0)) or 0) <= 0:
            invalid_units.append((oid, tx, ty, "deployment_selector_no_candidates"))
    for unit in list(getattr(battle, "units", []) or []):
        oid = int(getattr(unit, "officer_id", -1))
        x = int(getattr(unit, "x", -1))
        y = int(getattr(unit, "y", -1))
        if not (0 <= x < 20 and 0 <= y < 11):
            invalid_units.append((oid, x, y, "out_of_range"))
    if invalid_units:
        raise AssertionError(f"{language}/{handler_name}: invalid deployment units {invalid_units}")


def _audit_terrain_legend_coverage(language: str) -> None:
    set_language(language)
    path = ROOT / assets.GBA_CSV_ASSET_DIR_NAME / "battle_terrain_layers.csv"
    terrain_codes: set[int] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            terrain_codes.update(int(code) & 0x0F for code in bytes.fromhex(row["low_hex"]))
    legend = t("battle.map.terrain_legend")
    missing = []
    for code in sorted(terrain_codes):
        symbol = str(HEX_TERRAIN.get(code, " ? ")).strip()
        if not symbol or symbol in legend:
            continue
        missing.append((code, symbol))
    if missing:
        raise AssertionError(f"{language}/terrain_legend_coverage: missing symbols {missing} in {legend}")
    print(f"{language} terrain_legend_coverage OK")


def _assert_move_no_targets_action_power(language: str, game: SangokushiGame, output: str) -> None:
    actor_id, _target_id = _battle_actor_and_target(game)
    actor = game.state.get_officer(actor_id)
    actor_name = str(getattr(actor, "name", ""))
    listing = gba_battle_move_target_candidates(game.state, actor_id)
    if int(listing.get("readiness", -1)) != 0:
        raise AssertionError(f"{language}/move_no_targets: readiness is not zero\n{listing}\n{output}")
    if tuple(listing.get("candidates", ()) or ()):
        raise AssertionError(f"{language}/move_no_targets: unreachable cells were still listed\n{listing}\n{output}")
    if ">>>" not in output:
        raise AssertionError(f"{language}/move_no_targets: no visible no-target message was shown\n{output}")
    matching_lines = [line for line in output.splitlines() if actor_name and actor_name in line]
    if not matching_lines:
        raise AssertionError(f"{language}/move_no_targets: actor status row missing\n{output}")
    if not any(re.search(r"(?<!\d)0(?!\d)", line) for line in matching_lines):
        raise AssertionError(f"{language}/move_no_targets: zero action power not shown for {actor_name}\n{output}")


def _assert_normal_attack_no_targets(language: str, output: str) -> None:
    expected = translate_output(t("battle.attack.no_local_targets"))
    if expected not in output:
        raise AssertionError(f"{language}/normal_attack_no_targets: no local-target message missing\n{output}")
    blocked_prompts = (
        t("battle.select_officer", action=t("battle.action.normal_attack")),
        t("battle.select_target", action=t("battle.action.normal_attack")),
    )
    for prompt in blocked_prompts:
        if prompt in output:
            raise AssertionError(f"{language}/normal_attack_no_targets: prompt should not appear when no adjacent target: {prompt}\n{output}")


def _assert_battle_info_detail(language: str, output: str) -> None:
    required = (
        "battle.info.select_unit",
        "label.side",
        "label.force",
        "label.name",
        "label.position_short",
        "label.unit_type",
        "label.unit_members",
        "label.troops",
        "label.action_power",
        "label.action_available",
        "label.move_available",
        "label.leadership",
        "label.martial",
        "label.intelligence",
        "label.politics",
        "label.charm",
        "label.morale_short",
        "label.training",
        "label.status",
        "battle.info.status.normal",
    )
    missing = [key for key in required if t(key) not in output]
    if missing:
        raise AssertionError(f"{language}/battle_info_detail: missing detail labels {missing}\n{output}")
    separator = t("list.separator")
    if separator not in output:
        raise AssertionError(f"{language}/battle_info_detail: unit member separator missing\n{output}")


def _assert_preview_clean(language: str, handler_name: str, output: str) -> None:
    leak = INTERNAL_TEXT.search(output)
    if leak:
        raise AssertionError(f"{language}/{handler_name}: internal text leaked: {leak.group(0)!r}\n{output}")
    raw_officer = RAW_OFFICER_TEXT.search(output)
    if raw_officer:
        raise AssertionError(f"{language}/{handler_name}: raw officer id leaked: {raw_officer.group(0)!r}\n{output}")
    if language == "en" and ENGLISH_CJK.search(output):
        raise AssertionError(f"{language}/{handler_name}: English output contains CJK text\n{output}")
    if language != "en":
        english = NON_ENGLISH_ENGLISH_UI.search(output)
        if english:
            raise AssertionError(f"{language}/{handler_name}: non-English output contains English UI text {english.group(0)!r}\n{output}")


def _template_fragments(key: str, *fields: str) -> list[str]:
    rendered = t(key, **{field: f"__{field}__" for field in fields})
    fragments = [rendered]
    for field in fields:
        marker = f"__{field}__"
        next_fragments: list[str] = []
        for fragment in fragments:
            next_fragments.extend(fragment.split(marker))
        fragments = next_fragments
    return [fragment.strip() for fragment in fragments if len(fragment.strip()) >= 2]


def _assert_template_fragments(language: str, handler_name: str, output: str, key: str, *fields: str) -> None:
    missing = [fragment for fragment in _template_fragments(key, *fields) if fragment not in output]
    if missing:
        raise AssertionError(f"{language}/{handler_name}: missing localized template {key} fragments {missing}\n{output}")


def _contains_battlefield_title(output: str) -> bool:
    return any(token in output for token in ("Battlefield", "\u6218\u573a", "\u6230\u5834", "\u6226\u5834"))


def _battle_actor_and_target(game: SangokushiGame) -> tuple[int, int]:
    battle = game.state.battle
    attackers = [unit for unit in battle.units if unit.force_id == battle.attacker_force_id]
    defenders = [unit for unit in battle.units if unit.force_id == battle.defender_force_id]
    if not attackers or not defenders:
        raise AssertionError("battle preview audit missing attacker or defender")
    return int(attackers[0].officer_id), int(defenders[0].officer_id)


def _audit_previews(language: str) -> None:
    no_battle_game = _build_game(language, "environment_preview")
    no_battle_game.state.battle = None
    no_battle_preview = cmd_battle_environment_preview(no_battle_game.state)
    _assert_preview_clean(language, "environment_preview_no_battle", no_battle_preview)
    _assert_template_fragments(language, "environment_preview_no_battle", no_battle_preview, "battle.env.no_active", "width", "height")
    _assert_template_fragments(language, "environment_preview_no_battle", no_battle_preview, "battle.env.valid_cells", "count")
    if t("battle.env.enter_first") not in no_battle_preview:
        raise AssertionError(f"{language}/environment_preview_no_battle: missing enter-first prompt\n{no_battle_preview}")

    env_game = _build_game(language, "environment_preview")
    env_preview = cmd_battle_environment_preview(env_game.state)
    _assert_preview_clean(language, "environment_preview_active", env_preview)
    _assert_template_fragments(language, "environment_preview_active", env_preview, "battle.env.active", "weather", "wind", "width", "height")
    _assert_template_fragments(language, "environment_preview_active", env_preview, "battle.env.valid_cells", "count")
    _assert_template_fragments(language, "environment_preview_active", env_preview, "battle.env.locks", "weather_locked", "wind_locked")
    print(f"{language} environment_preview OK")

    move_game = _build_game(language, "move_preview")
    actor_id, _target_id = _battle_actor_and_target(move_game)
    candidates = tuple(gba_battle_move_target_candidates(move_game.state, actor_id).get("candidates", ()) or ())
    target = next((cand for cand in candidates if int(cand.get("occupant_id", -1)) < 0), None)
    if target is None:
        raise AssertionError(f"{language}/move_preview: no empty move target")
    cmd_gba_battle_selected_move(move_game.state, actor_id, int(target["x"]), int(target["y"]))
    move_preview = cmd_battle_move_preview(move_game.state)
    _assert_preview_clean(language, "move_preview", move_preview)
    print(f"{language} move_preview OK")

    contact_game = _build_game(language, "normal_attack")
    actor_id, target_id = _battle_actor_and_target(contact_game)
    cmd_gba_battle_local_attack(contact_game.state, actor_id, target_id)
    contact_preview = cmd_battle_contact_preview(contact_game.state)
    _assert_preview_clean(language, "contact_preview", contact_preview)
    print(f"{language} contact_preview OK")

    post_step_game = _build_game(language, "normal_attack")
    actor_id, target_id = _battle_actor_and_target(post_step_game)
    post_step_output = cmd_gba_battle_post_step_contact(post_step_game.state, actor_id, target_id)
    _assert_preview_clean(language, "post_step_contact", post_step_output)
    if not (
        all(fragment in post_step_output for fragment in _template_fragments("battle.attack.success", "actor", "target"))
        or all(fragment in post_step_output for fragment in _template_fragments("battle.result.contact", "target", "x", "y"))
    ):
        raise AssertionError(f"{language}/post_step_contact: missing readable contact or attack result\n{post_step_output}")
    print(f"{language} post_step_contact OK")


def _audit_scene_result_name_fallbacks(language: str) -> None:
    output = format_gba_battle_scene_result({
        "ok": True,
        "winner_side": 0,
        "resolution": "attacker_victory",
        "round_count": 1,
        "action_count": 2,
        "attacker_troops_after": 900,
        "defender_troops_after": 300,
        "actions": (
            {
                "action": "attack",
                "round_no": 1,
                "actor_id": 9876,
                "actor_name": "9876",
                "target_id": 9877,
                "target_name": 9877,
                "target_loss": 12,
                "actor_loss": 3,
                "target_troops_after": 44,
                "actor_troops_after": 55,
            },
        ),
        "settlement": {
            "city_owner_changed": True,
            "target_city_id": 7654,
            "target_city_name": "7654",
            "target_city_owner_after": 8765,
            "target_city_owner_after_name": 8765,
        },
    })
    _assert_preview_clean(language, "scene_result_name_fallbacks", output)
    for raw_id in ("9876", "9877", "7654", "8765"):
        if raw_id in output:
            raise AssertionError(f"{language}/scene_result_name_fallbacks: raw id leaked: {raw_id}\n{output}")
    for key in ("label.unknown_officer", "label.unknown_city", "label.unknown_force"):
        expected = t(key)
        if expected not in output:
            raise AssertionError(f"{language}/scene_result_name_fallbacks: missing {key}\n{output}")
    print(f"{language} scene_result_name_fallbacks OK")


def _audit_command_result_name_fallbacks(language: str) -> None:
    output = "\n".join((
        format_gba_battle_move_result({
            "ok": True,
            "selected_officer_id": 9876,
            "selected_name": "9876",
            "start_x": 1,
            "start_y": 1,
            "target_x": 2,
            "target_y": 1,
            "final_x": 2,
            "final_y": 1,
            "initial_readiness": 5,
            "remaining_readiness": 3,
            "consumed_readiness": 2,
            "steps": ({},),
            "post_step_contact_triggered": True,
            "post_step_contact": {
                "ok": True,
                "selected_officer_id": 9876,
                "selected_name": "9876",
                "x": 2,
                "y": 1,
                "attack": {
                    "ok": True,
                    "actor_id": 9876,
                    "actor_name": "9876",
                    "target_id": 9877,
                    "target_name": 9877,
                    "damage": 23,
                    "target_troops_before": 700,
                    "target_troops_after": 677,
                    "actor_troops_before": 700,
                    "actor_troops_after": 700,
                },
            },
        }),
        format_gba_battle_attack_result({
            "ok": False,
            "selected_officer_id": 9876,
            "target_officer_id": 9877,
            "blocked_reason": "no_local_enemy_targets",
        }),
        format_gba_battle_duel_result({
            "ok": True,
            "success": True,
            "actor_officer_id": 9876,
            "target_officer_id": 9877,
            "winner_officer_id": 9876,
            "actor_duel_hp_before": 100,
            "actor_duel_hp_after": 80,
            "target_duel_hp_before": 100,
            "target_duel_hp_after": 0,
            "rounds": ({"round": 1, "winner": 9876, "damage": 20},),
        }),
        format_gba_battle_defection_result({
            "ok": True,
            "success": True,
            "actor_officer_id": 9876,
            "target_officer_id": 9877,
        }),
        format_gba_battle_weather_wind_result({
            "family": "weather_change",
            "selected_officer_id": 9876,
            "weather_idx": 0,
            "success": True,
        }),
        format_gba_battle_hazard_result({
            "triggered": True,
            "selected_officer_id": 9876,
            "selected_name": "9876",
            "x": 3,
            "y": 4,
            "troops_before": 500,
            "troops_after": 450,
            "damage": 50,
            "wound_applied": True,
            "wounded_officer_id": 9877,
            "wounded_officer_name": 9877,
            "wound_level": 1,
        }),
        format_gba_battle_status_decay_result({
            "event_count": 1,
            "events": (
                {
                    "officer_id": 9877,
                    "name": "9877",
                    "recovered": False,
                    "b15_before": 1,
                    "b15_after": 2,
                },
            ),
        }),
        format_gba_battle_contact_result({
            "ok": False,
            "selected_officer_id": 9876,
            "selected_name": "9876",
            "x": 5,
            "y": 6,
            "blocked_reason": "no_local_enemy_targets",
        }),
    ))
    _assert_preview_clean(language, "command_result_name_fallbacks", output)
    for raw_id in ("9876", "9877"):
        if raw_id in output:
            raise AssertionError(f"{language}/command_result_name_fallbacks: raw id leaked: {raw_id}\n{output}")
    if t("label.unknown_officer") not in output:
        raise AssertionError(f"{language}/command_result_name_fallbacks: missing unknown officer label\n{output}")
    print(f"{language} command_result_name_fallbacks OK")


def _audit_block_reason_localization(language: str) -> None:
    cases = (
        (
            "move",
            format_gba_battle_move_result({
                "ok": False,
                "selected_name": "9876",
                "target_x": 4,
                "target_y": 5,
                "blocked_reason": "direct target blocked or exceeds readiness",
            }),
            "battle.move.reason.exceeds_action",
            ("direct target blocked or exceeds readiness",),
        ),
        (
            "normal_attack",
            format_gba_battle_attack_result({
                "ok": False,
                "selected_name": "9876",
                "blocked_reason": "manual_target_not_in_local_enemy_list",
            }),
            "battle.attack.reason.target_not_available",
            ("manual_target_not_in_local_enemy_list",),
        ),
        (
            "fire_stratagem",
            format_gba_battle_fire_stratagem_result({
                "ok": False,
                "success": False,
                "actor_name": "9876",
                "target_x": 6,
                "target_y": 5,
                "blocked_reason": "target_cell_invalid",
            }),
            "battle.result.reason.cell_unavailable",
            ("target_cell_invalid",),
        ),
        (
            "hazard",
            format_gba_battle_hazard_result({
                "triggered": False,
                "selected_name": "9876",
                "x": 5,
                "y": 5,
                "blocked_reason": "no_family0_hazard_marker_at_cell",
            }),
            "battle.result.reason.no_trap",
            ("no_family0_hazard_marker_at_cell",),
        ),
    )
    output = "\n".join(text for _name, text, _key, _raw in cases)
    _assert_preview_clean(language, "block_reason_localization", output)
    if t("label.unknown_officer") not in output:
        raise AssertionError(f"{language}/block_reason_localization: missing unknown officer label\n{output}")
    for name, text, expected_key, raw_values in cases:
        expected = t(expected_key)
        if expected not in text:
            raise AssertionError(f"{language}/block_reason_localization_{name}: missing localized reason {expected_key}\n{text}")
        for raw in raw_values:
            if raw in text:
                raise AssertionError(f"{language}/block_reason_localization_{name}: raw reason leaked: {raw}\n{text}")
    print(f"{language} block_reason_localization OK")


def _audit_direct_normal_attack_failures(language: str) -> None:
    game = _build_game(language, "normal_attack_no_targets")
    actor_id, _target_id = _battle_actor_and_target(game)
    auto_output = cmd_gba_battle_local_attack(game.state, actor_id)
    _assert_preview_clean(language, "direct_normal_attack_auto_no_targets", auto_output)
    if t("battle.attack.reason.no_local_targets") not in auto_output:
        raise AssertionError(f"{language}/direct_normal_attack_auto_no_targets: missing readable no-target reason\n{auto_output}")

    manual_game = _build_game(language, "normal_attack")
    manual_actor_id, _manual_target_id = _battle_actor_and_target(manual_game)
    invalid_target_id = max(int(getattr(officer, "id", -1)) for officer in manual_game.state.officers) + 1
    manual_output = cmd_gba_battle_local_attack(manual_game.state, manual_actor_id, invalid_target_id)
    _assert_preview_clean(language, "direct_normal_attack_manual_invalid", manual_output)
    if t("battle.attack.reason.target_not_available") not in manual_output:
        raise AssertionError(f"{language}/direct_normal_attack_manual_invalid: missing readable invalid-target reason\n{manual_output}")
    print(f"{language} direct_normal_attack_failures OK")


def _audit_direct_defection_output(language: str) -> None:
    game = _build_game(language, "defection")
    actor_id, target_id = _battle_actor_and_target(game)
    output = cmd_gba_battle_defection(game.state, actor_id, target_id)
    _assert_preview_clean(language, "direct_defection_output", output)
    print(f"{language} direct_defection_output OK")


def _first_cell_target(game: SangokushiGame, actor_id: int, listing_func, label: str) -> tuple[int, int]:
    listing = listing_func(game.state, int(actor_id))
    candidates = [dict(v) for v in tuple(listing.get("candidates", ()) or ())]
    if not candidates:
        raise AssertionError(f"{label}: no cell target candidates")
    return int(candidates[0].get("x", -1)), int(candidates[0].get("y", -1))


def _audit_direct_battle_command_wrappers(language: str) -> None:
    target_commands = [
        ("cooperative_attack", cmd_gba_battle_cooperative_assault),
        ("assault", cmd_gba_battle_direct_assault),
        ("fire_arrow", cmd_gba_battle_fire_arrow),
        ("taunt", cmd_gba_battle_taunt),
        ("false_report", cmd_gba_battle_false_report),
        ("friendly_fire", cmd_gba_battle_friendly_fire),
        ("confusion", cmd_gba_battle_confusion),
        ("chain", cmd_gba_battle_chain),
        ("duel", cmd_gba_battle_duel),
        ("ranged", cmd_gba_battle_ranged_attack),
        ("catapult", cmd_gba_battle_catapult_bombard),
    ]
    for action_key, command in target_commands:
        game = _build_game(language, action_key)
        actor_id, target_id = _battle_actor_and_target(game)
        output = command(game.state, actor_id, target_id)
        _assert_preview_clean(language, f"direct_wrapper_{action_key}", output)

    no_target_commands = [
        ("fire_clear", cmd_gba_battle_fire_clear),
        ("gate_repair", cmd_gba_battle_gate_repair),
        ("hazard", cmd_gba_battle_engineering_hazard),
        ("weather_change", lambda state, actor_id: cmd_gba_battle_weather_change(state, actor_id, 3)),
        ("wind_change", lambda state, actor_id: cmd_gba_battle_wind_change(state, actor_id, 3)),
    ]
    for action_key, command in no_target_commands:
        game = _build_game(language, action_key)
        actor_id, _target_id = _battle_actor_and_target(game)
        output = command(game.state, actor_id)
        _assert_preview_clean(language, f"direct_wrapper_{action_key}", output)

    fire_game = _build_game(language, "fire_stratagem")
    fire_actor_id, _fire_target_id = _battle_actor_and_target(fire_game)
    fire_x, fire_y = _first_cell_target(fire_game, fire_actor_id, gba_battle_fire_stratagem_targets, "fire_stratagem")
    fire_output = cmd_gba_battle_fire_stratagem(fire_game.state, fire_actor_id, fire_x, fire_y)
    _assert_preview_clean(language, "direct_wrapper_fire_stratagem", fire_output)

    rock_game = _build_game(language, "rockfall")
    rock_actor_id, _rock_target_id = _battle_actor_and_target(rock_game)
    rock_x, rock_y = _first_cell_target(rock_game, rock_actor_id, gba_battle_rockfall_targets, "rockfall")
    rock_output = cmd_gba_battle_rockfall(rock_game.state, rock_actor_id, rock_x, rock_y)
    _assert_preview_clean(language, "direct_wrapper_rockfall", rock_output)

    status_game = _build_game(language, "confusion")
    status_output = cmd_gba_battle_status_decay(status_game.state)
    _assert_preview_clean(language, "direct_wrapper_status_decay", status_output)
    print(f"{language} direct_battle_command_wrappers OK")


def _audit_selection_name_resolution(language: str) -> None:
    game = _build_game(language, "normal_attack")
    actor_id, _target_id = _battle_actor_and_target(game)

    def officer_listing(_state, _actor_id):
        return {
            "candidates": (
                {
                    "target_officer_id": 9877,
                    "x": 6,
                    "y": 5,
                    "troops": 500,
                    "chance": 50,
                },
            )
        }

    officer_output = _capture_with_inputs(
        lambda: game._select_battle_officer_target(actor_id, "normal_attack", officer_listing),
        ["0"],
    )
    _assert_clean(language, "selection_name_resolution_officer", officer_output)
    if "9877" in officer_output:
        raise AssertionError(f"{language}/selection_name_resolution_officer: raw id leaked\n{officer_output}")
    if t("label.unknown_officer") not in officer_output:
        raise AssertionError(f"{language}/selection_name_resolution_officer: missing unknown officer label\n{officer_output}")

    selected_holder: dict[str, int | None] = {"value": None}
    selected_output = _capture_with_inputs(
        lambda: selected_holder.__setitem__(
            "value",
            game._select_battle_officer_target(actor_id, "normal_attack", officer_listing),
        ),
        ["1"],
    )
    _assert_clean(language, "selection_target_officer_id_return", selected_output)
    if selected_holder["value"] != 9877:
        raise AssertionError(
            f"{language}/selection_target_officer_id_return: selected {selected_holder['value']} instead of 9877\n{selected_output}"
        )

    def cell_listing(_state, _actor_id):
        return {
            "candidates": (
                {
                    "target_officer_id": 9878,
                    "x": 7,
                    "y": 5,
                    "chance": 40,
                },
            )
        }

    cell_output = _capture_with_inputs(
        lambda: game._select_battle_cell_target(actor_id, "fire_stratagem", cell_listing),
        ["0"],
    )
    _assert_clean(language, "selection_name_resolution_cell", cell_output)
    if "9878" in cell_output:
        raise AssertionError(f"{language}/selection_name_resolution_cell: raw id leaked\n{cell_output}")
    if t("label.unknown_officer") not in cell_output:
        raise AssertionError(f"{language}/selection_name_resolution_cell: missing unknown officer label\n{cell_output}")
    print(f"{language} selection_name_resolution OK")


def _audit_move_target_visual_guidance(language: str) -> None:
    game = _build_game(language, "move")
    actor_id, _target_id = _battle_actor_and_target(game)
    output = _capture_with_inputs(lambda: game._select_battle_move_target(actor_id), ["0"])
    _assert_clean(language, "move_target_visual_guidance", output)
    for key in (
        "battle.map.marker_hint",
        "battle.move.select_target",
        "label.map_marker",
        "label.position_short",
        "label.cost",
        "label.terrain",
        "label.target",
    ):
        expected = t(key)
        if expected not in output:
            raise AssertionError(f"{language}/move_target_visual_guidance: missing {key}\n{output}")
    print(f"{language} move_target_visual_guidance OK")


def _audit_actor_selection_visual_guidance(language: str) -> None:
    game = _build_game(language, "normal_attack")
    eligible = game._gba_battle_runtime_officers(require_action=True)
    output = _capture_with_inputs(
        lambda: game._select_battle_officer(eligible, "normal_attack"),
        ["0"],
    )
    _assert_clean(language, "actor_selection_visual_guidance", output)
    for key in (
        "battle.map.marker_hint",
        "battle.select_officer",
        "label.map_marker",
        "label.name",
        "label.position_short",
        "label.unit_type",
        "label.troops",
        "label.morale_short",
        "label.training_short",
        "label.action_power",
        "label.action_available",
        "label.move_available",
        "label.status",
    ):
        expected = t(key, action=t("battle.action.normal_attack")) if key == "battle.select_officer" else t(key)
        if expected not in output:
            raise AssertionError(f"{language}/actor_selection_visual_guidance: missing {key}\n{output}")
    print(f"{language} actor_selection_visual_guidance OK")


def _audit_officer_target_visual_guidance(language: str) -> None:
    game = _build_game(language, "normal_attack")
    actor_id, _target_id = _battle_actor_and_target(game)
    output = _capture_with_inputs(
        lambda: game._select_battle_officer_target(actor_id, "normal_attack", gba_battle_local_enemy_list),
        ["0"],
    )
    _assert_clean(language, "officer_target_visual_guidance", output)
    for key in (
        "battle.map.marker_hint",
        "battle.select_target",
        "label.map_marker",
        "label.name",
        "label.position_short",
        "label.troops",
        "battle.target_metric",
    ):
        expected = t(key, action=t("battle.action.normal_attack")) if key == "battle.select_target" else t(key)
        if expected not in output:
            raise AssertionError(f"{language}/officer_target_visual_guidance: missing {key}\n{output}")
    print(f"{language} officer_target_visual_guidance OK")


def _audit_cell_target_visual_guidance(language: str) -> None:
    game = _build_game(language, "fire_stratagem")
    actor_id, _target_id = _battle_actor_and_target(game)
    output = _capture_with_inputs(
        lambda: game._select_battle_cell_target(actor_id, "fire_stratagem", gba_battle_fire_stratagem_targets),
        ["0"],
    )
    _assert_clean(language, "cell_target_visual_guidance", output)
    for key in (
        "battle.map.marker_hint",
        "battle.select_target",
        "label.map_marker",
        "label.position_short",
        "label.terrain",
        "label.target",
        "battle.target_metric",
    ):
        expected = t(key, action=t("battle.action.fire_stratagem")) if key == "battle.select_target" else t(key)
        if expected not in output:
            raise AssertionError(f"{language}/cell_target_visual_guidance: missing {key}\n{output}")
    print(f"{language} cell_target_visual_guidance OK")


def _audit_defection_member_visual_guidance(language: str) -> None:
    game = _build_game(language, "defection")
    actor_id, target_id = _battle_actor_and_target(game)
    output = _capture_with_inputs(
        lambda: game._select_battle_defection_member(actor_id, target_id),
        ["0"],
    )
    _assert_clean(language, "defection_member_visual_guidance", output)
    expected_highlight = "*D1*" if language == "en" else "*守1*"
    if expected_highlight not in output:
        raise AssertionError(f"{language}/defection_member_visual_guidance: target unit was not highlighted\n{output}")
    for key in (
        "battle.select_defection_member",
        "label.name",
        "label.troops",
        "label.loyalty_short",
        "label.chance",
    ):
        if key == "battle.select_defection_member":
            target = game.state.get_officer(target_id)
            expected = t(key, target=game._battle_display_name(getattr(target, "name", "")))
        else:
            expected = t(key)
        if expected not in output:
            raise AssertionError(f"{language}/defection_member_visual_guidance: missing {key}\n{output}")
    print(f"{language} defection_member_visual_guidance OK")


def _audit_retreat_side_visual_guidance(language: str) -> None:
    game = _build_game(language, "retreat")
    battle = game.state.battle
    game.player_force_ids = [
        int(getattr(battle, "attacker_force_id", -1)),
        int(getattr(battle, "defender_force_id", -1)),
    ]
    output = _capture_with_inputs(lambda: game._select_battle_retreat_force_id(), ["0"])
    _assert_clean(language, "retreat_side_visual_guidance", output)
    if t("battle.retreat.select_side") not in output:
        raise AssertionError(f"{language}/retreat_side_visual_guidance: missing retreat side title\n{output}")
    for side_key, force_id in (
        ("battle.attacker", int(getattr(battle, "attacker_force_id", -1))),
        ("battle.defender", int(getattr(battle, "defender_force_id", -1))),
    ):
        expected = t(
            "battle.retreat.side_option",
            side=t(side_key),
            force=game._battle_retreat_force_name(force_id),
        )
        if expected not in output:
            raise AssertionError(f"{language}/retreat_side_visual_guidance: missing side option {expected}\n{output}")
    print(f"{language} retreat_side_visual_guidance OK")


def _audit_actor_name_fallbacks(language: str) -> None:
    game = _build_game(language, "move")
    actor_id, _target_id = _battle_actor_and_target(game)
    actor = game.state.get_officer(actor_id)
    if actor is None:
        raise AssertionError(f"{language}/actor_name_fallbacks: actor missing")
    original_name = str(getattr(actor, "name", ""))
    try:
        actor.name = ""
        move_output = _capture_with_inputs(lambda: game._handle_battle_move_shell(), ["1", "0"])
        _assert_clean(language, "actor_name_fallbacks_move", move_output)
        if t("label.unknown_officer") not in move_output:
            raise AssertionError(f"{language}/actor_name_fallbacks_move: missing unknown officer label\n{move_output}")

        attack_game = _build_game(language, "normal_attack")
        attack_actor_id, _attack_target_id = _battle_actor_and_target(attack_game)
        attack_actor = attack_game.state.get_officer(attack_actor_id)
        if attack_actor is None:
            raise AssertionError(f"{language}/actor_name_fallbacks: attack actor missing")
        attack_actor.name = ""
        attack_output = _capture_with_inputs(lambda: attack_game._handle_battle_contact_shell(), ["1", "0"])
        _assert_clean(language, "actor_name_fallbacks_attack", attack_output)
        if t("label.unknown_officer") not in attack_output:
            raise AssertionError(f"{language}/actor_name_fallbacks_attack: missing unknown officer label\n{attack_output}")
    finally:
        actor.name = original_name
    print(f"{language} actor_name_fallbacks OK")


def _numbered_menu_text(output: str) -> str:
    return "\n".join(
        line for line in output.splitlines() if re.match(r"^\s*(?:\d+|0)\.\s", line)
    )


def _audit_battle_grouped_menu(language: str) -> None:
    game = _build_game(language, "normal_attack")
    main_output = _capture_with_inputs(lambda: game._battle_command_loop(), ["0", "y", ""])
    _assert_clean(language, "battle_grouped_menu_main", main_output)
    main_menu = _numbered_menu_text(main_output)
    for key in (
        "battle.group.attack",
        "battle.group.strategy",
        "battle.group.support",
        "battle.action.info",
        "battle.action.end_round",
        "battle.action.retreat",
    ):
        expected = t(key)
        if expected not in main_menu:
            raise AssertionError(f"{language}/battle_grouped_menu_main: missing {key}\n{main_output}")
    forbidden_resolve_labels = (
        "自动战斗到胜负",
        "自動戰鬥到勝負",
        "勝敗まで自動戦闘",
        "Auto Battle to Finish",
    )
    if any(label in main_menu for label in forbidden_resolve_labels):
        raise AssertionError(f"{language}/battle_grouped_menu_main: auto-resolve leaked into player menu\n{main_output}")
    flat_only = (
        "normal_attack",
        "cooperative_attack",
        "assault",
        "fire_arrow",
        "taunt",
        "defection",
        "false_report",
        "friendly_fire",
        "confusion",
        "chain",
        "fire_clear",
        "gate_repair",
        "fire_stratagem",
        "rockfall",
        "duel",
        "ranged",
        "catapult",
        "hazard",
        "weather_change",
        "wind_change",
    )
    for action_key in flat_only:
        label = t(f"battle.action.{action_key}")
        if label in main_menu:
            raise AssertionError(f"{language}/battle_grouped_menu_main: flat command leaked into main menu: {label}\n{main_output}")

    groups = (
        ("attack", "3", ("normal_attack", "cooperative_attack", "assault", "fire_arrow", "duel", "ranged", "catapult"), ("taunt", "defection", "fire_clear", "weather_change")),
        ("strategy", "4", ("taunt", "defection", "false_report", "friendly_fire", "confusion", "chain", "fire_stratagem", "rockfall"), ("normal_attack", "fire_clear", "wind_change")),
        ("support", "5", ("fire_clear", "gate_repair", "hazard", "weather_change", "wind_change"), ("normal_attack", "taunt", "defection", "ranged")),
    )
    for group_name, menu_choice, expected_keys, excluded_keys in groups:
        output = _capture_with_inputs(lambda: _build_game(language, "normal_attack")._battle_command_loop(), [menu_choice, "0", "0", "y", ""])
        _assert_clean(language, f"battle_grouped_menu_{group_name}", output)
        menu = _numbered_menu_text(output)
        for action_key in expected_keys:
            label = t(f"battle.action.{action_key}")
            if label not in menu:
                raise AssertionError(f"{language}/battle_grouped_menu_{group_name}: missing {label}\n{output}")
        for action_key in excluded_keys:
            label = t(f"battle.action.{action_key}")
            if label in menu:
                raise AssertionError(f"{language}/battle_grouped_menu_{group_name}: wrong command leaked: {label}\n{output}")
    print(f"{language} battle_grouped_menu OK")


def _audit_manual_turn_flags(language: str) -> None:
    move_game = _build_game(language, "move")
    move_actor_id, _ = _battle_actor_and_target(move_game)
    move_unit = move_game._battle_unit_for_officer(move_actor_id)
    move_output = _capture_with_inputs(lambda: move_game._handle_battle_move_shell(), ["1", "1", ""])
    _assert_clean(language, "manual_turn_move_consumes_move", move_output)
    if not bool(getattr(move_unit, "can_act", True)):
        raise AssertionError(f"{language}/manual_turn_move_consumes_move: move consumed action\n{move_output}")
    if bool(getattr(move_unit, "can_move", True)):
        raise AssertionError(f"{language}/manual_turn_move_consumes_move: move did not consume movement\n{move_output}")
    move_repeat = _capture_with_inputs(lambda: move_game._handle_battle_move_shell(), [""])
    _assert_clean(language, "manual_turn_move_repeat_blocked", move_repeat)
    if t("battle.select_officer", action=t("battle.action.move")) in move_repeat:
        raise AssertionError(f"{language}/manual_turn_move_repeat_blocked: exhausted mover was selectable again\n{move_repeat}")

    attack_game = _build_game(language, "normal_attack")
    attack_actor_id, _ = _battle_actor_and_target(attack_game)
    attack_unit = attack_game._battle_unit_for_officer(attack_actor_id)
    for unit in list(getattr(attack_game.state.battle, "units", []) or []):
        unit.soldiers = max(9000, int(getattr(unit, "soldiers", 0) or 0))
        unit.max_soldiers = max(9000, int(getattr(unit, "max_soldiers", 0) or 0))
        officer = attack_game.state.get_officer(int(getattr(unit, "officer_id", -1)))
        if officer is not None:
            officer.battle_runtime_b12 = int(unit.soldiers)
    attack_output = _capture_with_inputs(lambda: attack_game._handle_battle_contact_shell(), ["1", "1", ""])
    _assert_clean(language, "manual_turn_attack_consumes_action", attack_output)
    if bool(getattr(attack_unit, "can_act", True)):
        raise AssertionError(f"{language}/manual_turn_attack_consumes_action: attack did not consume action\n{attack_output}")
    if not bool(getattr(attack_unit, "can_move", True)):
        raise AssertionError(f"{language}/manual_turn_attack_consumes_action: attack consumed movement\n{attack_output}")
    attack_repeat = _capture_with_inputs(lambda: attack_game._handle_battle_contact_shell(), [""])
    _assert_clean(language, "manual_turn_attack_repeat_blocked", attack_repeat)
    if t("battle.select_officer", action=t("battle.action.normal_attack")) in attack_repeat:
        raise AssertionError(f"{language}/manual_turn_attack_repeat_blocked: exhausted attacker was selectable again\n{attack_repeat}")

    end_output = _capture_with_inputs(lambda: attack_game._handle_gba_battle_end_round_shell(), ["", ""])
    _assert_clean(language, "manual_turn_end_round", end_output)
    if translate_output(t("battle.round.enemy_phase")) not in end_output:
        raise AssertionError(f"{language}/manual_turn_end_round: enemy phase label missing\n{end_output}")
    end_record = getattr(attack_game.state, "gba_last_battle_scene_loop", {}) or {}
    if (
        int(end_record.get("action_count", 0) or 0) > 0
        and tuple(end_record.get("actions", ()) or ())
        and translate_output(t("battle.scene.actions_header")) not in end_output
    ):
        raise AssertionError(f"{language}/manual_turn_end_round: enemy action log missing\n{end_output}")
    resolution = str(end_record.get("resolution", "unresolved"))
    if resolution == "unresolved":
        if translate_output(t("battle.scene.current_troops", attacker=0, defender=0)).split("0", 1)[0] not in end_output:
            raise AssertionError(f"{language}/manual_turn_end_round: current troop label missing\n{end_output}")
    elif resolution not in {
        "attacker_victory",
        "defender_victory",
        "attacker_troop_total_timeout",
        "defender_troop_total_timeout",
        "draw_timeout",
        "mutual_elimination",
    }:
        raise AssertionError(f"{language}/manual_turn_end_round: unexpected resolution {resolution!r}\n{end_output}")
    if not bool(getattr(attack_unit, "can_act", False)) or not bool(getattr(attack_unit, "can_move", False)):
        raise AssertionError(f"{language}/manual_turn_end_round: player unit was not refreshed\n{end_output}")
    if int(getattr(attack_game.state.battle, "turn_number", 0) or 0) < 2:
        raise AssertionError(f"{language}/manual_turn_end_round: battle turn did not advance\n{end_output}")
    print(f"{language} manual_turn_flags OK")


def _audit_action_command_turn_flags(language: str) -> None:
    action_handlers = {
        name: handler
        for name, handler in _handlers()
        if name not in {
            "status",
            "move",
            "move_no_targets",
            "normal_attack_no_targets",
            "info",
            "retreat",
        }
    }
    for handler_name, handler in action_handlers.items():
        game = _build_game(language, handler_name)
        actor_id, _target_id = _battle_actor_and_target(game)
        unit = game._battle_unit_for_officer(actor_id)
        if unit is None:
            raise AssertionError(f"{language}/action_command_turn_flags_{handler_name}: actor unit missing")
        unit.can_act = True
        unit.can_move = True
        output = _run_handler(game, handler_name, handler)
        _assert_clean(language, f"action_command_turn_flags_{handler_name}", output)
        if getattr(game.state, "battle", None) is None:
            raise AssertionError(f"{language}/action_command_turn_flags_{handler_name}: command unexpectedly cleared battle\n{output}")
        if bool(getattr(unit, "can_act", True)):
            raise AssertionError(f"{language}/action_command_turn_flags_{handler_name}: command did not consume action\n{output}")
        if not bool(getattr(unit, "can_move", False)):
            raise AssertionError(f"{language}/action_command_turn_flags_{handler_name}: command consumed movement\n{output}")
    print(f"{language} action_command_turn_flags OK")


def main() -> int:
    for language in ("chs", "cht", "ja", "en"):
        _audit_terrain_legend_coverage(language)
        for handler_name, handler in _handlers():
            game = _build_game(language, handler_name)
            output = _run_handler(game, handler_name, handler)
            _assert_clean(language, handler_name, output)
            if handler_name == "move_no_targets":
                _assert_move_no_targets_action_power(language, game, output)
            if handler_name == "normal_attack_no_targets":
                _assert_normal_attack_no_targets(language, output)
            if handler_name == "info":
                _assert_battle_info_detail(language, output)
            print(f"{language} {handler_name} OK")
        _audit_previews(language)
        _audit_scene_result_name_fallbacks(language)
        _audit_command_result_name_fallbacks(language)
        _audit_block_reason_localization(language)
        _audit_direct_normal_attack_failures(language)
        _audit_direct_defection_output(language)
        _audit_direct_battle_command_wrappers(language)
        _audit_selection_name_resolution(language)
        _audit_move_target_visual_guidance(language)
        _audit_actor_selection_visual_guidance(language)
        _audit_officer_target_visual_guidance(language)
        _audit_cell_target_visual_guidance(language)
        _audit_defection_member_visual_guidance(language)
        _audit_retreat_side_visual_guidance(language)
        _audit_actor_name_fallbacks(language)
        _audit_battle_grouped_menu(language)
        _audit_manual_turn_flags(language)
        _audit_action_command_turn_flags(language)
    print("battle UI audit OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
