"""Audit interactive tactical handlers for visible output and state writeback."""

from __future__ import annotations

import builtins
import contextlib
import io
import os
from pathlib import Path
from typing import Callable

import assets
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from battle_ui_audit import _assert_clean, _battle_actor_and_target, _build_game, _contains_battlefield_title  # noqa: E402
from battle_gameplay_audit import _new_fixture, _place_unit  # noqa: E402
from rotk_game.data.battle_move import gba_battle_move_target_candidates  # noqa: E402
from rotk_game.data.localization import apply_language_to_state, set_language, t, translate_output  # noqa: E402
from rotk_game.game.game_loop import SangokushiGame  # noqa: E402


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


def _battle_unit(game, officer_id: int):
    unit = game._battle_unit_for_officer(int(officer_id))
    if unit is None:
        raise AssertionError(f"battle unit missing for officer {officer_id}")
    return unit


def _localized_template_fragments(key: str, *fields: str) -> list[str]:
    rendered = t(key, **{field: f"__{field}__" for field in fields})
    rendered = translate_output(rendered)
    fragments = [rendered]
    for field in fields:
        marker = f"__{field}__"
        next_fragments: list[str] = []
        for fragment in fragments:
            next_fragments.extend(fragment.split(marker))
        fragments = next_fragments
    return [fragment.strip() for fragment in fragments if len(fragment.strip()) >= 2]


def _assert_template_fragments(language: str, name: str, output: str, key: str, *fields: str) -> None:
    missing = [fragment for fragment in _localized_template_fragments(key, *fields) if fragment not in output]
    if missing:
        raise AssertionError(f"{language}/{name}: missing localized template {key} fragments {missing}\n{output}")


def _assert_battle_resolution_text(language: str, name: str, output: str) -> None:
    _assert_template_fragments(language, name, output, "battle.scene.summary", "rounds", "actions", "result", "winner")
    _assert_template_fragments(language, name, output, "battle.scene.troops", "attacker", "defender")
    resolution_labels = (
        translate_output(t("battle.resolution.attacker_victory")),
        translate_output(t("battle.resolution.defender_victory")),
        translate_output(t("battle.resolution.attacker_troop_total_timeout")),
        translate_output(t("battle.resolution.defender_troop_total_timeout")),
        translate_output(t("battle.resolution.draw_timeout")),
        translate_output(t("battle.resolution.mutual_elimination")),
    )
    if not any(label in output for label in resolution_labels):
        raise AssertionError(f"{language}/{name}: localized resolution label missing\n{output}")
    settlement_changed = all(
        fragment in output for fragment in _localized_template_fragments("battle.scene.settlement.changed", "city", "owner")
    )
    settlement_unchanged = all(
        fragment in output for fragment in _localized_template_fragments("battle.scene.settlement.unchanged", "city", "owner")
    )
    if not (settlement_changed or settlement_unchanged):
        raise AssertionError(f"{language}/{name}: settlement line missing\n{output}")


def _pick_empty_move_target_index(game, actor_id: int, before_xy: tuple[int, int], language: str, audit_name: str) -> int:
    candidates = [dict(cand) for cand in tuple(gba_battle_move_target_candidates(game.state, actor_id).get("candidates", ()) or ())]
    for idx, cand in enumerate(candidates, 1):
        candidate_xy = (int(cand.get("x", -1)), int(cand.get("y", -1)))
        occupant_id = int(cand.get("occupant_id", -1) or -1)
        if candidate_xy != before_xy and occupant_id < 0:
            return idx
    raise AssertionError(f"{language}/{audit_name}: no usable movement target")


def _audit_interactive_move(language: str) -> None:
    game = _build_game(language, "move")
    actor_id, _target_id = _battle_actor_and_target(game)
    actor_unit = _battle_unit(game, actor_id)
    before_xy = (int(actor_unit.x), int(actor_unit.y))

    picked_idx = _pick_empty_move_target_index(game, actor_id, before_xy, language, "interactive_move")

    output = _capture_with_inputs(lambda: game._handle_battle_move_shell(), ["1", str(picked_idx), ""])
    _assert_clean(language, "interactive_move", output)
    after_xy = (int(actor_unit.x), int(actor_unit.y))
    if after_xy == before_xy:
        raise AssertionError(f"{language}/interactive_move: actor did not move\n{output}")
    print(f"{language} interactive_move OK")


def _audit_battle_menu_move(language: str) -> None:
    game = _build_game(language, "move")
    actor_id, _target_id = _battle_actor_and_target(game)
    actor_unit = _battle_unit(game, actor_id)
    before_xy = (int(actor_unit.x), int(actor_unit.y))
    picked_idx = _pick_empty_move_target_index(game, actor_id, before_xy, language, "battle_menu_move")
    output = _capture_with_inputs(
        lambda: game._battle_command_loop(),
        [
            "2",  # move from the battlefield menu
            "1",  # acting officer
            str(picked_idx),  # target cell
            "",   # move result pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message pause
        ],
    )
    _assert_clean(language, "battle_menu_move", output)
    after_xy = (int(actor_unit.x), int(actor_unit.y))
    if after_xy == before_xy:
        raise AssertionError(f"{language}/battle_menu_move: actor did not move\n{output}")
    if game.state.battle is None:
        raise AssertionError(f"{language}/battle_menu_move: unresolved battle was cleared\n{output}")
    print(f"{language} battle_menu_move OK")


def _audit_battle_menu_show_status(language: str) -> None:
    game = _build_game(language, "normal_attack")
    output = _capture_with_inputs(
        lambda: game._battle_command_loop(),
        [
            "1",  # show battlefield from the battlefield menu
            "",   # status pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message pause
        ],
    )
    _assert_clean(language, "battle_menu_show_status", output)
    axis_hint = t("battle.map.axis_hint")
    if output.count(axis_hint) < 2:
        raise AssertionError(f"{language}/battle_menu_show_status: explicit status command did not redraw battlefield\n{output}")
    if game.state.battle is None:
        raise AssertionError(f"{language}/battle_menu_show_status: unresolved battle was cleared\n{output}")
    print(f"{language} battle_menu_show_status OK")


def _audit_interactive_normal_attack(language: str) -> None:
    game = _build_game(language, "normal_attack")
    _actor_id, target_id = _battle_actor_and_target(game)
    target_unit = _battle_unit(game, target_id)
    before_troops = int(target_unit.soldiers)
    output = _capture_with_inputs(lambda: game._handle_battle_contact_shell(), ["1", "1", ""])
    _assert_clean(language, "interactive_normal_attack", output)
    after_troops = int(target_unit.soldiers)
    if after_troops >= before_troops:
        raise AssertionError(
            f"{language}/interactive_normal_attack: target troops did not decrease "
            f"({before_troops}->{after_troops})\n{output}"
        )
    print(f"{language} interactive_normal_attack OK")


def _audit_battle_menu_normal_attack(language: str) -> None:
    game = _build_game(language, "normal_attack")
    _actor_id, target_id = _battle_actor_and_target(game)
    target_unit = _battle_unit(game, target_id)
    before_troops = int(target_unit.soldiers)
    output = _capture_with_inputs(
        lambda: game._battle_command_loop(),
        [
            "3",  # attack group from the battlefield menu
            "1",  # normal attack
            "1",  # acting officer
            "1",  # target officer
            "",   # attack result pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message pause
        ],
    )
    _assert_clean(language, "battle_menu_normal_attack", output)
    after_troops = int(target_unit.soldiers)
    if after_troops >= before_troops:
        raise AssertionError(
            f"{language}/battle_menu_normal_attack: target troops did not decrease "
            f"({before_troops}->{after_troops})\n{output}"
        )
    if game.state.battle is None:
        raise AssertionError(f"{language}/battle_menu_normal_attack: unresolved battle was cleared\n{output}")
    print(f"{language} battle_menu_normal_attack OK")


def _audit_battle_menu_normal_attack_no_targets(language: str) -> None:
    game = _build_game(language, "normal_attack_no_targets")
    output = _capture_with_inputs(
        lambda: game._battle_command_loop(),
        [
            "3",  # attack group from the battlefield menu
            "1",  # normal attack
            "",   # no-target message pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message pause
        ],
    )
    _assert_clean(language, "battle_menu_normal_attack_no_targets", output)
    if not _contains_battlefield_title(output):
        raise AssertionError(f"{language}/battle_menu_normal_attack_no_targets: battlefield was not shown\n{output}")
    if game.state.battle is None:
        raise AssertionError(f"{language}/battle_menu_normal_attack_no_targets: unresolved battle was cleared\n{output}")
    print(f"{language} battle_menu_normal_attack_no_targets OK")


def _audit_battle_menu_defection(language: str) -> None:
    game = _build_game(language, "defection")
    actor_id, target_id = _battle_actor_and_target(game)
    actor = game.state.get_officer(actor_id)
    target = game.state.get_officer(target_id)
    target_unit = _battle_unit(game, target_id)
    if actor is None or target is None:
        raise AssertionError(f"{language}/battle_menu_defection: actor or target missing")
    target.battle_defection_promised = True
    before_force = int(getattr(target, "force_id", -1))
    output = _capture_with_inputs(
        lambda: game._battle_command_loop(),
        [
            "4",  # strategy group from the battlefield menu
            "2",  # defection
            "1",  # acting officer
            "1",  # target unit
            "1",  # target member
            "",   # defection result pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message pause
        ],
    )
    _assert_clean(language, "battle_menu_defection", output)
    if int(getattr(target, "force_id", -1)) == before_force:
        raise AssertionError(f"{language}/battle_menu_defection: target force did not change\n{output}")
    if int(getattr(target, "force_id", -1)) != int(getattr(actor, "force_id", -2)):
        raise AssertionError(f"{language}/battle_menu_defection: target did not join actor force\n{output}")
    if int(getattr(target_unit, "force_id", -1)) != int(getattr(actor, "force_id", -2)):
        raise AssertionError(f"{language}/battle_menu_defection: visible unit force did not change\n{output}")
    if game.state.battle is None:
        raise AssertionError(f"{language}/battle_menu_defection: unresolved battle was cleared\n{output}")
    print(f"{language} battle_menu_defection OK")


def _audit_battle_menu_group_command(
    language: str,
    *,
    action_key: str,
    handler_name: str,
    main_choice: str,
    sub_choice: str | None,
    command_inputs: list[str],
) -> None:
    game = _build_game(language, handler_name)
    actor_id, _target_id = _battle_actor_and_target(game)
    actor_unit = _battle_unit(game, actor_id)
    if handler_name == "fire_clear":
        game.state.battle.fire_cells = ((int(actor_unit.x), int(actor_unit.y)),)
    answers = [main_choice]
    if sub_choice is not None:
        answers.append(sub_choice)
    answers.extend(command_inputs)
    answers.extend([
        "0",  # leave battle menu
        "y",  # confirm unresolved leave
        "",   # leave message pause
    ])
    audit_name = f"battle_menu_{action_key}"
    output = _capture_with_inputs(lambda: game._battle_command_loop(), answers)
    _assert_clean(language, audit_name, output)
    action_label = translate_output(t(f"battle.action.{action_key}"))
    if action_label not in output:
        raise AssertionError(f"{language}/{audit_name}: action label missing\n{output}")
    if action_key != "info":
        if bool(getattr(actor_unit, "can_act", True)):
            raise AssertionError(f"{language}/{audit_name}: command did not consume action\n{output}")
        if not bool(getattr(actor_unit, "can_move", False)):
            raise AssertionError(f"{language}/{audit_name}: command consumed movement\n{output}")
    print(f"{language} {audit_name} OK")


def _audit_battle_menu_all_group_commands(language: str) -> None:
    target_command_inputs = ["1", "1", ""]
    actor_only_inputs = ["1", ""]
    specs = (
        ("cooperative_attack", "cooperative_attack", "3", "2", target_command_inputs),
        ("assault", "assault", "3", "3", target_command_inputs),
        ("fire_arrow", "fire_arrow", "3", "4", target_command_inputs),
        ("duel", "duel", "3", "5", target_command_inputs),
        ("ranged", "ranged", "3", "6", target_command_inputs),
        ("catapult", "catapult", "3", "7", target_command_inputs),
        ("taunt", "taunt", "4", "1", target_command_inputs),
        ("false_report", "false_report", "4", "3", target_command_inputs),
        ("friendly_fire", "friendly_fire", "4", "4", target_command_inputs),
        ("confusion", "confusion", "4", "5", target_command_inputs),
        ("chain", "chain", "4", "6", target_command_inputs),
        ("fire_stratagem", "fire_stratagem", "4", "7", target_command_inputs),
        ("rockfall", "rockfall", "4", "8", target_command_inputs),
        ("fire_clear", "fire_clear", "5", "1", actor_only_inputs),
        ("gate_repair", "gate_repair", "5", "2", actor_only_inputs),
        ("hazard", "hazard", "5", "3", actor_only_inputs),
        ("weather_change", "weather_change", "5", "4", ["1", "1", ""]),
        ("wind_change", "wind_change", "5", "5", ["1", "1", ""]),
        ("info", "info", "6", None, ["1", ""]),
    )
    for action_key, handler_name, main_choice, sub_choice, command_inputs in specs:
        _audit_battle_menu_group_command(
            language,
            action_key=action_key,
            handler_name=handler_name,
            main_choice=main_choice,
            sub_choice=sub_choice,
            command_inputs=list(command_inputs),
        )


def _audit_interactive_manual_victory_settlement(language: str) -> None:
    fx = _new_fixture(
        attacker_count=1,
        defender_count=1,
        troops_100=20,
        launch_unit_type=0,
        source_soldiers_100=500,
        target_defender_soldiers=500,
    )
    set_language(language)
    apply_language_to_state(fx.state, language)
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    target_city = fx.state.get_city(target_city_id)
    if target_city is None:
        raise AssertionError(f"{language}/interactive_manual_victory_settlement: target city missing")
    attacker_force_id = int(fx.battle.attacker_force_id)
    _place_unit(fx.state, fx.actor, fx.actor_unit, int(fx.actor_unit.x), int(fx.actor_unit.y), troops=9000, unit_type=0)
    _place_unit(fx.state, fx.target, fx.target_unit, int(fx.target_unit.x), int(fx.target_unit.y), troops=1, unit_type=1)
    game = SangokushiGame()
    game.state = fx.state
    game.player_force_ids = [attacker_force_id]
    output = _capture_with_inputs(lambda: game._handle_battle_contact_shell(), ["1", "1", ""])
    _assert_clean(language, "interactive_manual_victory_settlement", output)
    _assert_battle_resolution_text(language, "interactive_manual_victory_settlement", output)
    if fx.state.battle is not None:
        raise AssertionError(f"{language}/interactive_manual_victory_settlement: active battle was not cleared\n{output}")
    if int(target_city.force_id) != attacker_force_id:
        raise AssertionError(f"{language}/interactive_manual_victory_settlement: target city control was not transferred\n{output}")
    print(f"{language} interactive_manual_victory_settlement OK")


def _audit_battle_menu_end_round(language: str) -> None:
    game = _build_game(language, "normal_attack")
    actor_id, _target_id = _battle_actor_and_target(game)
    actor_unit = _battle_unit(game, actor_id)
    output = _capture_with_inputs(
        lambda: game._battle_command_loop(),
        [
            "3",  # attack group from the battlefield menu
            "1",  # normal attack
            "1",  # acting officer
            "1",  # target officer
            "",   # attack result pause
            "7",  # end battle turn
            "",   # confirm end round
            "",   # enemy phase pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message pause
        ],
    )
    _assert_clean(language, "battle_menu_end_round", output)
    if translate_output(t("battle.round.enemy_phase")) not in output:
        raise AssertionError(f"{language}/battle_menu_end_round: enemy phase label missing\n{output}")
    if translate_output(t("battle.scene.actions_header")) not in output:
        raise AssertionError(f"{language}/battle_menu_end_round: enemy action log missing\n{output}")
    if int(getattr(game.state.battle, "turn_number", 0) or 0) < 2:
        raise AssertionError(f"{language}/battle_menu_end_round: battle turn did not advance\n{output}")
    if not bool(getattr(actor_unit, "can_act", False)) or not bool(getattr(actor_unit, "can_move", False)):
        raise AssertionError(f"{language}/battle_menu_end_round: actor was not refreshed\n{output}")
    print(f"{language} battle_menu_end_round OK")


def _audit_battle_menu_retreat(language: str) -> None:
    fx = _new_fixture(
        attacker_count=2,
        troops_100=20,
        launch_unit_type=0,
        source_soldiers_100=500,
        target_defender_soldiers=500,
    )
    set_language(language)
    apply_language_to_state(fx.state, language)

    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    target_city = fx.state.get_city(target_city_id)
    if target_city is None:
        raise AssertionError(f"{language}/battle_menu_retreat: target city missing")
    defender_force_id = int(fx.battle.defender_force_id)
    attacker_force_id = int(fx.battle.attacker_force_id)

    game = SangokushiGame()
    game.state = fx.state
    game.player_force_ids = [attacker_force_id]
    output = _capture_with_inputs(lambda: game._battle_command_loop(), ["8", "", ""])
    _assert_clean(language, "battle_menu_retreat", output)
    _assert_template_fragments(language, "battle_menu_retreat", output, "battle.retreat.result", "force")
    _assert_battle_resolution_text(language, "battle_menu_retreat", output)
    if fx.state.battle is not None:
        raise AssertionError(f"{language}/battle_menu_retreat: active battle was not cleared\n{output}")
    if int(target_city.force_id) != defender_force_id:
        raise AssertionError(f"{language}/battle_menu_retreat: retreat changed target city owner\n{output}")
    print(f"{language} battle_menu_retreat OK")


def main() -> int:
    for language in ("chs", "cht", "ja", "en"):
        _audit_battle_menu_show_status(language)
        _audit_interactive_move(language)
        _audit_battle_menu_move(language)
        _audit_interactive_normal_attack(language)
        _audit_battle_menu_normal_attack(language)
        _audit_battle_menu_normal_attack_no_targets(language)
        _audit_battle_menu_defection(language)
        _audit_battle_menu_all_group_commands(language)
        _audit_interactive_manual_victory_settlement(language)
        _audit_battle_menu_end_round(language)
        _audit_battle_menu_retreat(language)
    print("battle interactive flow audit OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
