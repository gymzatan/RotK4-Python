"""Audit player-visible war launch and battle-entry UI output."""

from __future__ import annotations

import builtins
import contextlib
import io
import os
import re
from pathlib import Path
from typing import Any, Callable

import assets
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data.localization import apply_language_to_state, set_language, t  # noqa: E402
from rotk_game.data.runtime_codec import encode_gba_city_runtime_record  # noqa: E402
from rotk_game.data.scenario_data import build_scenario  # noqa: E402
from rotk_game.game.commands import (  # noqa: E402
    GBA_WAR_UNIT_AUTO_XBOW,
    GBA_WAR_UNIT_CATAPULT,
    GBA_WAR_UNIT_CAVALRY,
    GBA_WAR_UNIT_RAM,
    GBA_WAR_UNIT_STRONG_XBOW,
    GBA_WAR_UNIT_XBOW,
    cmd_gba_war_launch,
    cmd_gba_move,
    cmd_gba_transport,
    format_gba_war_launch_result,
    gba_war_available_stock,
    gba_war_launch_apply,
    gba_war_unit_resource_cost,
    _gba_war_default_unit_type,
    gba_war_target_candidates,
)
from rotk_game.game.game_loop import SangokushiGame  # noqa: E402
from rotk_game.ui.display import display_city_select, display_officer_select, display_strategic_map  # noqa: E402


INTERNAL_TEXT = re.compile(
    r"("
    r"\bGBA\b|"
    r"\u624b\u52a8\u76ee\u6807|"
    r"\u6b66\u5c06ID|\u6b66\u5c07ID|officer id|"
    r"\u76ee\u6807X|\u76ee\u6807Y|"
    r"stop_reason|no_local_enemy_targets|manual_|post_step|pending|modeled|native_|"
    r"\bmode[_ ]+[0-9A-Za-z]+|"
    r"0x[0-9A-Fa-f]{4,}|shell|packet|presenter|wrapper|selector|"
    r"battle_scene|handoff|\bruntime\b|\braw\b|\bfallback\b|"
    r"source_city|target_city|attacker_ids|target_id|officer_id|"
    r"officer#|unit_type|troops_100|row resource|formation editor|"
    r"\u672a\u5b8c\u6210|\u5c1a\u672a\u5b8c\u6210|incomplete|aborted|"
    r"attacker_victory|defender_victory|attacker_troop_total_timeout|"
    r"defender_troop_total_timeout|draw_timeout|mutual_elimination"
    r")",
    re.IGNORECASE,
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


def _build_game(language: str) -> tuple[SangokushiGame, object, object, list]:
    set_language(language)
    state = build_scenario(2)
    apply_language_to_state(state, language)
    force = state.get_force(1)
    city = state.get_city(22)
    if force is None or city is None:
        raise AssertionError("scenario 2 Liu Bei/Xin Ye fixture is missing")
    officers = state.get_city_officers(int(city.id))
    game = SangokushiGame()
    game.state = state
    game.player_force_ids = [int(force.id)]
    return game, force, city, officers


def _sync_fixture_city_runtime(state: object, city: object) -> None:
    """Keep synthetic object edits and the authoritative city raw table identical."""
    record = encode_gba_city_runtime_record(city, state=state)
    table = bytearray(getattr(state, "gba_city_runtime_table_raw", b"") or b"")
    base = int(getattr(city, "id", -1)) * len(record)
    if len(record) != 0x5C or base < 0 or base + len(record) > len(table):
        raise AssertionError("war-flow fixture requires a complete city runtime table mirror")
    table[base:base + len(record)] = record
    city.gba_runtime_raw_record = record
    state.gba_city_runtime_table_raw = bytes(table)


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


def _assert_clean(language: str, name: str, output: str) -> None:
    leak = INTERNAL_TEXT.search(output)
    if leak:
        raise AssertionError(f"{language}/{name}: internal text leaked: {leak.group(0)!r}\n{output}")
    if language == "en" and ENGLISH_CJK.search(output):
        raise AssertionError(f"{language}/{name}: English output contains CJK text\n{output}")
    if language != "en":
        english = NON_ENGLISH_ENGLISH_UI.search(output)
        if english:
            raise AssertionError(f"{language}/{name}: non-English output contains English UI text {english.group(0)!r}\n{output}")


def _assert_no_true_pending(language: str, name: str, value: Any, path: str = "") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            item_path = f"{path}.{key}" if path else str(key)
            if str(key).endswith("_pending") and bool(item):
                raise AssertionError(f"{language}/{name}: pending marker remains at {item_path}")
            _assert_no_true_pending(language, name, item, item_path)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            item_path = f"{path}[{index}]" if path else f"[{index}]"
            _assert_no_true_pending(language, name, item, item_path)


def _contains_battlefield_title(output: str) -> bool:
    return any(token in output for token in ("Battlefield", "\u6218\u573a", "\u6230\u5834", "\u6226\u5834"))


def _contains_battle_grid(output: str) -> bool:
    return all(f"{idx:02d}" in output for idx in range(20))


def _assert_battlefield_guidance(language: str, name: str, output: str) -> None:
    if not (_contains_battlefield_title(output) or _contains_battle_grid(output)):
        raise AssertionError(f"{language}/{name}: battlefield was not shown\n{output}")
    for key in ("battle.map.axis_hint", "battle.map.unit_legend", "battle.map.terrain_legend"):
        expected = t(key)
        if expected not in output:
            raise AssertionError(f"{language}/{name}: battlefield guidance missing {key}\n{output}")


def _launch_battle_scene(result: dict[str, object]) -> dict[str, object]:
    battle_scene = result.get("battle_scene_loop", {})
    if not isinstance(battle_scene, dict):
        return {}
    return battle_scene


def _launch_resolution(result: dict[str, object]) -> str:
    return str(_launch_battle_scene(result).get("resolution", "unresolved") or "unresolved")


def _launch_is_resolved(result: dict[str, object]) -> bool:
    return _launch_resolution(result) != "unresolved"


def _battle_init_entries_by_officer(result: dict[str, object]) -> dict[int, dict[str, object]]:
    init_work = result.get("battle_init_work", {})
    if not isinstance(init_work, dict):
        return {}
    out: dict[int, dict[str, object]] = {}
    for raw in list(init_work.get("entries", ()) or []):
        if not isinstance(raw, dict):
            continue
        officer_id = int(raw.get("officer_id", -1))
        if officer_id >= 0:
            out[officer_id] = dict(raw)
    return out


def _assert_launch_result_ready_or_resolved(
    language: str,
    name: str,
    game: SangokushiGame,
    result: dict[str, object],
    output: str,
) -> str:
    if not bool(result.get("ok", False)):
        raise AssertionError(f"{language}/{name}: launch did not complete\n{output}")
    _assert_no_true_pending(language, name, result)

    battle_active = getattr(game.state, "battle", None) is not None
    if bool(result.get("battle_scene_ready", False)):
        if not battle_active:
            raise AssertionError(f"{language}/{name}: ready launch did not leave an active battlefield\n{output}")
        if not _contains_war_launch_ready(output):
            raise AssertionError(f"{language}/{name}: ready message missing\n{output}")
        return "ready"

    if _launch_is_resolved(result):
        if not bool(result.get("battle_scene_main_loop_modeled", False)):
            raise AssertionError(f"{language}/{name}: resolved battle scene main loop metadata was not modeled\n{result}")
        if battle_active:
            raise AssertionError(f"{language}/{name}: resolved launch left an active battlefield\n{result}")
        resolution_key = f"battle.resolution.{_launch_resolution(result)}"
        if t(resolution_key) not in output:
            raise AssertionError(f"{language}/{name}: resolved result text missing\n{output}")
        battle_scene = _launch_battle_scene(result)
        settlement = battle_scene.get("settlement", {})
        if isinstance(settlement, dict) and "target_city_owner_after" in settlement:
            target_id = int(result.get("target_city_id", result.get("target_city", -1)) or -1)
            target_city = game.state.get_city(target_id)
            expected_owner = int(settlement.get("target_city_owner_after", -1))
            if target_city is None or int(getattr(target_city, "force_id", -2)) != expected_owner:
                raise AssertionError(f"{language}/{name}: resolved battle did not apply target-city ownership\n{result}")
        return "resolved"

    raise AssertionError(f"{language}/{name}: launch produced neither active battlefield nor resolved battle\n{result}")


def _assert_launch_deferred_return(
    language: str,
    name: str,
    game: SangokushiGame,
    result: dict[str, object],
    output: str,
) -> None:
    if not bool(result.get("ok", False)):
        raise AssertionError(f"{language}/{name}: launch did not complete\n{output}")
    _assert_no_true_pending(language, name, result)
    if bool(result.get("immediate_battle_handoff", False)):
        raise AssertionError(f"{language}/{name}: deferred fixture unexpectedly used immediate handoff\n{result}")
    if bool(result.get("battle_scene_ready", False)):
        raise AssertionError(f"{language}/{name}: deferred fixture unexpectedly reported ready battle scene\n{result}")
    battle_scene = _launch_battle_scene(result)
    if str(battle_scene.get("reason", "")) != "no_immediate_battle_handoff":
        raise AssertionError(f"{language}/{name}: deferred handoff reason mismatch\n{battle_scene}\n{result}")
    if bool(result.get("battle_scene_main_loop_modeled", False)):
        raise AssertionError(f"{language}/{name}: deferred path unexpectedly modeled immediate battle loop\n{result}")
    if getattr(game.state, "battle", None) is None:
        raise AssertionError(f"{language}/{name}: deferred launch did not leave resumable battle state\n{result}")


def _contains_war_launch_ready(output: str) -> bool:
    return any(token in output for token in (
        "\u6218\u573a\u5df2\u5c55\u5f00",
        "\u6230\u5834\u5df2\u5c55\u958b",
        "\u6226\u5834\u304c\u5c55\u958b",
        "battlefield is ready",
    ))


def _contains_rich_city_row(output: str) -> bool:
    for line in output.splitlines():
        if not re.match(r"\s*1\s+", line):
            continue
        numeric_columns = re.findall(r"(?<![\w])\d+(?![\w])", line)
        if len(numeric_columns) >= 10:
            return True
    return False


def _assert_city_owner_column(language: str, game: SangokushiGame, targets: list, output: str) -> None:
    if t("label.owner") not in output:
        raise AssertionError(f"{language}/war_target_city_select: owner column missing\n{output}")
    expected = []
    for city in targets:
        force_id = int(getattr(city, "force_id", -1))
        if force_id < 0:
            expected.append(t("map.empty"))
            continue
        force = game.state.get_force(force_id)
        expected.append(str(getattr(force, "name", "") or t("label.unknown_force")))
    missing = [name for name in expected if name and name not in output]
    if missing:
        raise AssertionError(f"{language}/war_target_city_select: owner names missing {missing}\n{output}")


def _assert_sortie_candidate_table(language: str, output: str) -> None:
    required = (
        t("label.troops"),
        t("label.leadership"),
        t("label.martial"),
        t("label.intelligence"),
        t("label.politics"),
        t("label.charm"),
        t("label.loyalty_short"),
        t("label.morale_short"),
        t("label.training_short"),
        t("label.infantry_short"),
        t("label.archers_short"),
        t("label.cavalry_short"),
        t("label.naval_short"),
        t("label.default_unit"),
    )
    missing = [label for label in required if label not in output]
    if missing:
        raise AssertionError(f"{language}/sortie_candidate_table: missing columns {missing}\n{output}")


def _assert_officer_select_table(language: str, output: str) -> None:
    required = (
        t("label.name"),
        t("label.leadership"),
        t("label.martial"),
        t("label.intelligence"),
        t("label.politics"),
        t("label.troops_short"),
        t("label.loyalty_short"),
        t("label.morale_short"),
        t("label.training_short"),
        t("label.action_available"),
    )
    missing = [label for label in required if label not in output]
    if missing:
        raise AssertionError(f"{language}/officer_select_table: missing columns {missing}\n{output}")
    if t("label.yes_short") not in output and t("label.no_short") not in output:
        raise AssertionError(f"{language}/officer_select_table: action availability values missing\n{output}")


def _assert_transfer_prompt(language: str, output: str, src_name: str, dst_name: str) -> None:
    if t("transfer.title") not in output or t("transfer.note") not in output:
        raise AssertionError(f"{language}/transfer_prompt: transfer title or note missing\n{output}")
    if f"{src_name} -> {dst_name}" not in output:
        raise AssertionError(f"{language}/transfer_prompt: route line missing\n{output}")
    for label in (t("label.gold"), t("label.food"), t("transfer.soldiers_hundred")):
        if label not in output:
            raise AssertionError(f"{language}/transfer_prompt: resource prompt missing {label!r}\n{output}")


def _assert_unit_type_costs(language: str, output: str) -> None:
    required = (
        t("battle.stock_line", soldiers=0, horse=0, crossbow=0, strong=0, repeat=0, ram=0, catapult=0).split(":")[0],
        t("battle.unit_cost_per_100", cost=""),
        t("label.hundred_men"),
    )
    missing = [label for label in required if label and label not in output]
    if missing:
        raise AssertionError(f"{language}/unit_type_costs: missing cost text {missing}\n{output}")


def _audit_military_menu(language: str) -> None:
    game, force, city, officers = _build_game(language)
    output = _capture_with_inputs(lambda: game._military_commands(force, city, officers), ["0"])
    _assert_clean(language, "military_menu", output)
    if _contains_battlefield_title(output):
        raise AssertionError(f"{language}/military_menu: battlefield command leaked into strategic military menu\n{output}")
    print(f"{language} military_menu OK")


def _audit_strategic_map_guidance(language: str) -> None:
    game, force, city, _officers = _build_game(language)
    output = _capture_with_inputs(
        lambda: display_strategic_map(game.state.cities, game.state.forces, current_force_id=int(force.id)),
        [],
    )
    _assert_clean(language, "strategic_map_guidance", output)
    for expected in (t("map.title"), t("map.current_force_hint"), city.name, force.name):
        if expected not in output:
            raise AssertionError(f"{language}/strategic_map_guidance: missing {expected!r}\n{output}")
    if not any("*" in line and city.name in line for line in output.splitlines()):
        raise AssertionError(f"{language}/strategic_map_guidance: current-force city marker missing\n{output}")
    if "?" in output:
        raise AssertionError(f"{language}/strategic_map_guidance: raw unknown marker leaked\n{output}")
    print(f"{language} strategic_map_guidance OK")


def _audit_war_target_city_select(language: str) -> None:
    game, force, city, _officers = _build_game(language)
    targets = gba_war_target_candidates(game.state, force, city)
    output = _capture_with_inputs(lambda: display_city_select(targets, t("battle.select_war_target"), game.state), ["0"])
    _assert_clean(language, "war_target_city_select", output)
    required_columns = (
        "label.name",
        "label.owner",
        "label.gold_short",
        "label.food_short",
        "label.population_short",
        "label.development_short",
        "label.commerce_short",
        "label.tech_short",
        "label.flood_short",
        "label.people_loyalty_short",
        "label.troops_short",
        "label.officers_short",
    )
    missing_columns = [key for key in required_columns if t(key) not in output]
    if missing_columns:
        raise AssertionError(f"{language}/war_target_city_select: missing city table columns {missing_columns}\n{output}")
    if not _contains_rich_city_row(output):
        raise AssertionError(f"{language}/war_target_city_select: target city row is not a rich resource table\n{output}")
    _assert_city_owner_column(language, game, targets, output)
    print(f"{language} war_target_city_select OK")


def _audit_war_name_fallbacks(language: str) -> None:
    game, force, city, _officers = _build_game(language)
    target_city = game.state.get_city(23)
    if target_city is None:
        raise AssertionError(f"{language}/war_name_fallbacks: fixture target city missing")
    target_force = game.state.get_force(int(getattr(target_city, "force_id", -1)))
    original_city_name = str(getattr(target_city, "name", ""))
    original_force_name = str(getattr(target_force, "name", "")) if target_force is not None else ""
    try:
        target_city.name = ""
        if target_force is not None:
            target_force.name = ""
        targets = gba_war_target_candidates(game.state, force, city)
        map_output = _capture_with_inputs(
            lambda: display_strategic_map(game.state.cities, game.state.forces, current_force_id=int(force.id)),
            [],
        )
        select_output = _capture_with_inputs(
            lambda: display_city_select(targets, t("battle.select_war_target"), game.state),
            ["0"],
        )
    finally:
        target_city.name = original_city_name
        if target_force is not None:
            target_force.name = original_force_name

    output = map_output + "\n" + select_output
    _assert_clean(language, "war_name_fallbacks", output)
    if language == "en":
        if "Unknown" not in output:
            raise AssertionError(f"{language}/war_name_fallbacks: English unknown label missing\n{output}")
    else:
        if t("label.unknown_city") not in output or t("label.unknown_force") not in output:
            raise AssertionError(f"{language}/war_name_fallbacks: localized unknown labels missing\n{output}")
    forbidden = (
        "城23", "都市23", "City 23",
        f"势力{int(getattr(target_city, 'force_id', -1))}",
        f"勢力{int(getattr(target_city, 'force_id', -1))}",
        f"Force {int(getattr(target_city, 'force_id', -1))}",
    )
    for token in forbidden:
        if token in output:
            raise AssertionError(f"{language}/war_name_fallbacks: raw fallback leaked {token!r}\n{output}")
    print(f"{language} war_name_fallbacks OK")


def _audit_sortie_selection_surfaces(language: str) -> None:
    game, force, city, officers = _build_game(language)
    candidates = [off for off in officers if off.is_alive and not off.is_captured and int(getattr(off, "unit_soldiers", 0)) > 0]
    if not candidates:
        raise AssertionError(f"{language}/sortie_selection_surfaces: no sortie candidates")
    original_name = str(getattr(candidates[0], "name", ""))
    try:
        candidates[0].name = ""
        candidate_output = _capture_with_inputs(lambda: game._print_sortie_candidates(candidates, city), [])
        _assert_clean(language, "sortie_candidate_table", candidate_output)
        _assert_sortie_candidate_table(language, candidate_output)
        if t("label.unknown_officer") not in candidate_output:
            raise AssertionError(f"{language}/sortie_candidate_table: missing unknown officer label\n{candidate_output}")

        stock = {
            "soldiers": 10,
            "horse": 10,
            "crossbow": 10,
            "strong": 10,
            "repeat": 10,
            "ram": 2,
            "catapult": 2,
        }
        unit_output = _capture_with_inputs(lambda: game._prompt_sortie_unit(candidates[0], city, stock), ["0"])
        _assert_clean(language, "unit_type_costs", unit_output)
        _assert_unit_type_costs(language, unit_output)
        if t("label.unknown_officer") not in unit_output:
            raise AssertionError(f"{language}/unit_type_costs: missing unknown officer label\n{unit_output}")
    finally:
        candidates[0].name = original_name
    print(f"{language} sortie_selection_surfaces OK")


def _first_connected_city(game: SangokushiGame, city: object) -> object:
    for city_id in list(getattr(city, "connected_cities", []) or []):
        target = game.state.get_city(int(city_id))
        if target is not None:
            return target
    raise AssertionError("fixture city has no connected target")


def _audit_transfer_surfaces(language: str) -> None:
    game, force, city, officers = _build_game(language)
    officer = next((o for o in officers if bool(getattr(o, "is_alive", True)) and not bool(getattr(o, "is_captured", False))), None)
    target_city = _first_connected_city(game, city)
    if officer is None:
        raise AssertionError(f"{language}/transfer_surfaces: fixture officer missing")

    original_officer_name = str(getattr(officer, "name", ""))
    try:
        officer.name = "1234567"
        officer_select_output = _capture_with_inputs(
            lambda: display_officer_select([officer], t("select.move_officer_number", number=1)),
            ["0"],
        )
    finally:
        officer.name = original_officer_name
    _assert_clean(language, "transfer_officer_select", officer_select_output)
    _assert_officer_select_table(language, officer_select_output)
    if t("label.unknown_officer") not in officer_select_output or "1234567" in officer_select_output:
        raise AssertionError(f"{language}/transfer_officer_select: numeric officer name leaked\n{officer_select_output}")

    city.gold = max(100, int(getattr(city, "gold", 0)))
    city.food = max(100, int(getattr(city, "food", 0)))
    city.draft_pool = max(100, int(getattr(city, "draft_pool", 0)))
    prompt_output = _capture_with_inputs(lambda: game._prompt_gba_transfer_payload(city, target_city), [])
    _assert_clean(language, "transfer_prompt", prompt_output)
    src_name = game._battle_display_name(getattr(city, "name", ""), unknown_key="label.unknown_city")
    dst_name = game._battle_display_name(getattr(target_city, "name", ""), unknown_key="label.unknown_city")
    _assert_transfer_prompt(language, prompt_output, src_name, dst_name)

    move_game, move_force, move_city, move_officers = _build_game(language)
    move_officer = next((o for o in move_officers if bool(getattr(o, "is_alive", True)) and not bool(getattr(o, "is_captured", False))), None)
    move_target = _first_connected_city(move_game, move_city)
    if move_officer is None:
        raise AssertionError(f"{language}/transfer_surfaces: move officer missing")
    move_city.gold = max(10, int(getattr(move_city, "gold", 0)))
    move_target.force_id = int(move_force.id)
    move_city.name = ""
    move_target.name = "7654321"
    move_officer.name = "2345678"
    move_officer.has_acted = False
    move_output = cmd_gba_move(move_game.state, move_city, move_target, [int(move_officer.id)], {"gold": 1})
    _assert_clean(language, "cmd_gba_move_transfer", move_output)
    for expected in (t("label.unknown_city"), t("label.unknown_officer")):
        if expected not in move_output:
            raise AssertionError(f"{language}/cmd_gba_move_transfer: missing {expected!r}\n{move_output}")
    for raw in ("7654321", "2345678"):
        if raw in move_output:
            raise AssertionError(f"{language}/cmd_gba_move_transfer: raw numeric name leaked {raw}\n{move_output}")

    transport_game, transport_force, transport_city, transport_officers = _build_game(language)
    transport_officer = next((o for o in transport_officers if bool(getattr(o, "is_alive", True)) and not bool(getattr(o, "is_captured", False))), None)
    transport_target = transport_game.state.get_city(23) or _first_connected_city(transport_game, transport_city)
    if transport_officer is None:
        raise AssertionError(f"{language}/transfer_surfaces: transport officer missing")
    transport_city.gold = max(10, int(getattr(transport_city, "gold", 0)))
    transport_target.force_id = int(transport_force.id)
    transport_city.name = "3456789"
    transport_target.name = ""
    transport_officer.name = "4567890"
    transport_officer.has_acted = False
    transport_output = cmd_gba_transport(transport_game.state, transport_city, transport_target, transport_officer, {"gold": 1})
    _assert_clean(language, "cmd_gba_transport_transfer", transport_output)
    for expected in (t("label.unknown_city"), t("label.unknown_officer")):
        if expected not in transport_output:
            raise AssertionError(f"{language}/cmd_gba_transport_transfer: missing {expected!r}\n{transport_output}")
    for raw in ("3456789", "4567890"):
        if raw in transport_output:
            raise AssertionError(f"{language}/cmd_gba_transport_transfer: raw numeric name leaked {raw}\n{transport_output}")

    print(f"{language} transfer_surfaces OK")


def _audit_war_launch_result(language: str) -> None:
    game, force, city, officers = _build_game(language)
    target_city = game.state.get_city(23)
    officer = next((o for o in officers if o.is_alive and not o.is_captured and int(getattr(o, "unit_soldiers", 0)) > 0), None)
    if target_city is None or officer is None:
        raise AssertionError(f"{language}/war_launch_result: fixture missing target or officer")
    unit_type = _gba_war_default_unit_type(officer, city)
    result = gba_war_launch_apply(
        game.state,
        force,
        city,
        target_city,
        [int(officer.id)],
        unit_rows=[{"officer_ids": [int(officer.id)], "unit_type": int(unit_type), "troops_100": 1}],
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
    )
    output = format_gba_war_launch_result(result, game.state)
    _assert_clean(language, "war_launch_result", output)
    _assert_launch_result_ready_or_resolved(language, "war_launch_result", game, result, output)
    _assert_no_true_pending(language, "war_launch_snapshot", getattr(game.state, "gba_last_war_launch", {}))
    original_source_name = str(getattr(city, "name", ""))
    original_target_name = str(getattr(target_city, "name", ""))
    original_officer_name = str(getattr(officer, "name", ""))
    try:
        city.name = ""
        target_city.name = ""
        officer.name = ""
        missing_name_output = format_gba_war_launch_result(result, game.state)
    finally:
        city.name = original_source_name
        target_city.name = original_target_name
        officer.name = original_officer_name
    _assert_clean(language, "war_launch_result_missing_names", missing_name_output)
    for expected in (t("label.unknown_city"), t("label.unknown_officer")):
        if expected not in missing_name_output:
            raise AssertionError(f"{language}/war_launch_result_missing_names: missing {expected!r}\n{missing_name_output}")
    forbidden_ids = (str(int(city.id)), str(int(target_city.id)), str(int(officer.id)))
    for raw_id in forbidden_ids:
        if raw_id in missing_name_output:
            raise AssertionError(f"{language}/war_launch_result_missing_names: raw id leaked {raw_id}\n{missing_name_output}")
    print(f"{language} war_launch_result OK")


def _audit_cmd_gba_war_launch(language: str) -> None:
    game, force, city, officers = _build_game(language)
    target_city = game.state.get_city(23)
    officer = next((o for o in officers if o.is_alive and not o.is_captured and int(getattr(o, "unit_soldiers", 0)) > 0), None)
    if target_city is None or officer is None:
        raise AssertionError(f"{language}/cmd_gba_war_launch: fixture missing target or officer")
    output = cmd_gba_war_launch(
        game.state,
        force,
        city,
        target_city,
        [int(officer.id)],
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
    )
    _assert_clean(language, "cmd_gba_war_launch", output)
    last = getattr(game.state, "gba_last_war_launch", {})
    if not isinstance(last, dict):
        raise AssertionError(f"{language}/cmd_gba_war_launch: launch metadata missing\n{output}")
    _assert_launch_result_ready_or_resolved(language, "cmd_gba_war_launch", game, last, output)
    print(f"{language} cmd_gba_war_launch OK")


def _audit_war_launch_failure_clean(language: str) -> None:
    game, force, city, officers = _build_game(language)
    target_city = game.state.get_city(23)
    officer = next((o for o in officers if o.is_alive and not o.is_captured and int(getattr(o, "unit_soldiers", 0)) > 0), None)
    if target_city is None or officer is None:
        raise AssertionError(f"{language}/war_launch_failure_clean: fixture missing target or officer")
    result = gba_war_launch_apply(
        game.state,
        force,
        city,
        target_city,
        [int(officer.id)],
        unit_rows=[{"officer_ids": [int(officer.id)], "unit_type": 999, "troops_100": 1}],
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
    )
    if bool(result.get("ok", False)):
        raise AssertionError(f"{language}/war_launch_failure_clean: invalid formation unexpectedly launched")
    output = format_gba_war_launch_result(result, game.state)
    _assert_clean(language, "war_launch_failure_clean", output)
    if t("battle.launch.failed", error="").split("：")[0].split(":")[0] not in output:
        raise AssertionError(f"{language}/war_launch_failure_clean: localized failure header missing\n{output}")
    print(f"{language} war_launch_failure_clean OK")


def _war_launch_writeback_case(language: str, *, engine_stock: int, requested_carry: int, expected_carry: int) -> None:
    game, force, city, officers = _build_game(language)
    target_city = game.state.get_city(23)
    selected = [
        officer for officer in officers
        if officer.is_alive and not officer.is_captured and int(getattr(officer, "unit_soldiers", 0)) > 0
    ][:2]
    if target_city is None or len(selected) < 2:
        raise AssertionError(f"{language}/war_launch_writeback: fixture missing target or officers")

    city.draft_pool = 20
    city.gold = 1000
    city.food = 2000
    city.horses = 0
    city.crossbows = 0
    city.strong_crossbows = 0
    city.auto_crossbows = 0
    city.battering_rams = int(engine_stock)
    city.catapults = int(engine_stock)
    for officer in selected:
        officer.unit_soldiers = max(1000, int(getattr(officer, "unit_soldiers", 0)))
        officer.has_acted = False
    _sync_fixture_city_runtime(game.state, city)

    rows = [
        {"officer_ids": [int(selected[0].id)], "unit_type": GBA_WAR_UNIT_RAM, "troops_100": 2},
        {"officer_ids": [int(selected[1].id)], "unit_type": GBA_WAR_UNIT_CATAPULT, "troops_100": 3},
    ]
    before = gba_war_available_stock(city)
    result = gba_war_launch_apply(
        game.state,
        force,
        city,
        target_city,
        [int(officer.id) for officer in selected],
        unit_rows=rows,
        carried_gold=120,
        carried_food=230,
        carried_catapults=int(requested_carry),
        carried_rams=int(requested_carry),
        reinforcement=True,
        current_city_work_mode_flag=1,
    )
    output = format_gba_war_launch_result(result, game.state)
    _assert_clean(language, f"war_launch_writeback_{engine_stock}_{requested_carry}", output)
    _assert_launch_deferred_return(language, "war_launch_writeback", game, result, output)
    if int(result.get("carried_catapults", -1)) != int(expected_carry):
        raise AssertionError(f"{language}/war_launch_writeback: catapult carry mismatch\n{result}")
    if int(result.get("carried_rams", -1)) != int(expected_carry):
        raise AssertionError(f"{language}/war_launch_writeback: ram carry mismatch\n{result}")

    expected_soldiers = int(before["soldiers"]) - 5
    expected_engines = int(engine_stock) - 1 - int(expected_carry)
    after = gba_war_available_stock(city)
    checks = {
        "soldiers": (expected_soldiers, int(after["soldiers"])),
        "gold": (880, int(after["gold"])),
        "food": (1770, int(after["food"])),
        "ram": (expected_engines, int(after["ram"])),
        "catapult": (expected_engines, int(after["catapult"])),
    }
    for label, (expected, actual) in checks.items():
        if actual != expected:
            raise AssertionError(f"{language}/war_launch_writeback: {label} {actual} != {expected}\n{result}")

    packet = result.get("packet", {}) if isinstance(result.get("packet", {}), dict) else {}
    if int(packet.get("remaining_ram", -1)) != expected_engines or int(packet.get("remaining_catapult", -1)) != expected_engines:
        raise AssertionError(f"{language}/war_launch_writeback: packet remaining engines mismatch\n{packet}")
    resource_cost = packet.get("resource_cost", {}) if isinstance(packet.get("resource_cost", {}), dict) else {}
    expected_cost = {"soldiers": 5, "ram": 1, "catapult": 1}
    for key, expected in expected_cost.items():
        if int(resource_cost.get(key, -1)) != expected:
            raise AssertionError(f"{language}/war_launch_writeback: resource cost {key} mismatch\n{resource_cost}")

    by_officer = _battle_init_entries_by_officer(result)
    expected_units = {
        int(selected[0].id): (GBA_WAR_UNIT_RAM, 200),
        int(selected[1].id): (GBA_WAR_UNIT_CATAPULT, 300),
    }
    for officer_id, (unit_type, soldiers) in expected_units.items():
        entry = by_officer.get(officer_id)
        if entry is None:
            raise AssertionError(f"{language}/war_launch_writeback: battle init entry missing for {officer_id}\n{result}")
        if int(entry.get("unit_type_code", -1)) != unit_type or int(entry.get("runtime_troops", -1)) != soldiers:
            raise AssertionError(f"{language}/war_launch_writeback: battle init entry mismatch\n{entry}\n{result}")

    record = list(getattr(game.state, "gba_war_launch_records", []) or [])[-1]
    if int(getattr(record, "carried_catapults", -1)) != int(expected_carry):
        raise AssertionError(f"{language}/war_launch_writeback: launch record catapult carry mismatch\n{record}")
    if int(getattr(record, "carried_rams", -1)) != int(expected_carry):
        raise AssertionError(f"{language}/war_launch_writeback: launch record ram carry mismatch\n{record}")


def _audit_war_launch_writeback(language: str) -> None:
    _war_launch_writeback_case(language, engine_stock=1, requested_carry=1, expected_carry=0)
    _war_launch_writeback_case(language, engine_stock=3, requested_carry=1, expected_carry=1)
    print(f"{language} war_launch_writeback OK")


def _audit_war_launch_equipment_writeback(language: str) -> None:
    game, force, city, officers = _build_game(language)
    target_city = game.state.get_city(23)
    selected = [
        officer for officer in officers
        if officer.is_alive and not officer.is_captured and int(getattr(officer, "unit_soldiers", 0)) > 0
    ][:4]
    if target_city is None or len(selected) < 4:
        raise AssertionError(f"{language}/war_launch_equipment_writeback: fixture missing target or officers")

    city.draft_pool = 30
    city.gold = 1000
    city.food = 2000
    city.horses = 10
    city.crossbows = 10
    city.strong_crossbows = 10
    city.auto_crossbows = 10
    city.battering_rams = 0
    city.catapults = 0
    for officer in selected:
        officer.unit_soldiers = 1000
        officer.has_acted = False
    _sync_fixture_city_runtime(game.state, city)

    rows = [
        {"officer_ids": [int(selected[0].id)], "unit_type": GBA_WAR_UNIT_CAVALRY, "troops_100": 2},
        {"officer_ids": [int(selected[1].id)], "unit_type": GBA_WAR_UNIT_XBOW, "troops_100": 3},
        {"officer_ids": [int(selected[2].id)], "unit_type": GBA_WAR_UNIT_STRONG_XBOW, "troops_100": 4},
        {"officer_ids": [int(selected[3].id)], "unit_type": GBA_WAR_UNIT_AUTO_XBOW, "troops_100": 5},
    ]
    expected_cost = {key: 0 for key in ("soldiers", "horse", "crossbow", "strong", "repeat", "ram", "catapult")}
    for row in rows:
        cost = gba_war_unit_resource_cost(int(row["unit_type"]), int(row["troops_100"]))
        for key, value in cost.items():
            expected_cost[key] = int(expected_cost.get(key, 0)) + int(value)

    before = gba_war_available_stock(city)
    result = gba_war_launch_apply(
        game.state,
        force,
        city,
        target_city,
        [int(officer.id) for officer in selected],
        unit_rows=rows,
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=True,
        current_city_work_mode_flag=1,
    )
    output = format_gba_war_launch_result(result, game.state)
    _assert_clean(language, "war_launch_equipment_writeback", output)
    _assert_launch_deferred_return(language, "war_launch_equipment_writeback", game, result, output)

    after = gba_war_available_stock(city)
    stock_keys = {
        "soldiers": "soldiers",
        "horse": "horse",
        "crossbow": "crossbow",
        "strong": "strong",
        "repeat": "repeat",
    }
    for cost_key, stock_key in stock_keys.items():
        expected = int(before[stock_key]) - int(expected_cost[cost_key])
        actual = int(after[stock_key])
        if actual != expected:
            raise AssertionError(
                f"{language}/war_launch_equipment_writeback: {stock_key} {actual} != {expected}\n{result}"
            )

    packet = result.get("packet", {}) if isinstance(result.get("packet", {}), dict) else {}
    resource_cost = packet.get("resource_cost", {}) if isinstance(packet.get("resource_cost", {}), dict) else {}
    for key, expected in expected_cost.items():
        if int(resource_cost.get(key, 0)) != int(expected):
            raise AssertionError(
                f"{language}/war_launch_equipment_writeback: resource cost {key} mismatch\n{resource_cost}"
            )

    by_officer = _battle_init_entries_by_officer(result)
    for row in rows:
        officer_id = int(row["officer_ids"][0])
        entry = by_officer.get(officer_id)
        expected_soldiers = int(row["troops_100"]) * 100
        if entry is None:
            raise AssertionError(f"{language}/war_launch_equipment_writeback: battle init entry missing for {officer_id}")
        if int(entry.get("unit_type_code", -1)) != int(row["unit_type"]):
            raise AssertionError(f"{language}/war_launch_equipment_writeback: unit type mismatch\n{entry}\n{result}")
        if int(entry.get("runtime_troops", -1)) != expected_soldiers:
            raise AssertionError(f"{language}/war_launch_equipment_writeback: soldiers mismatch\n{entry}\n{result}")

    print(f"{language} war_launch_equipment_writeback OK")


def _audit_full_war_entry(language: str) -> None:
    game, force, city, officers = _build_game(language)
    output = _capture_with_inputs(
        lambda: game._initiate_attack(force, city, officers),
        [
            "1",  # target city
            "1",  # sortie officer
            "1",  # unit type
            "",   # maximum troops for selected unit type
            "0",  # confirm attacker list
            "0", "0", "0", "0",  # carried resources
            "",   # confirm sortie
            "",   # launch message
            "1",  # battle status
            "",   # status pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message
        ],
    )
    _assert_clean(language, "full_war_entry", output)
    last = getattr(game.state, "gba_last_war_launch", {})
    if not isinstance(last, dict):
        raise AssertionError(f"{language}/full_war_entry: launch metadata missing\n{output}")
    state = _assert_launch_result_ready_or_resolved(language, "full_war_entry", game, last, output)
    if state == "ready":
        _assert_battlefield_guidance(language, "full_war_entry", output)
    print(f"{language} full_war_entry OK")


def _audit_resume_battlefield_from_military_menu(language: str) -> None:
    game, force, city, officers = _build_game(language)
    target_city = game.state.get_city(23)
    officer = next((o for o in officers if o.is_alive and not o.is_captured and int(getattr(o, "unit_soldiers", 0)) > 0), None)
    if target_city is None or officer is None:
        raise AssertionError(f"{language}/resume_battlefield: fixture missing target or officer")
    unit_type = _gba_war_default_unit_type(officer, city)
    result = gba_war_launch_apply(
        game.state,
        force,
        city,
        target_city,
        [int(officer.id)],
        unit_rows=[{"officer_ids": [int(officer.id)], "unit_type": int(unit_type), "troops_100": 1}],
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=True,
        current_city_work_mode_flag=1,
    )
    if getattr(game.state, "battle", None) is None:
        raise AssertionError(f"{language}/resume_battlefield: deferred launch did not leave an active battle")

    output = _capture_with_inputs(
        lambda: game._military_commands(force, city, officers),
        [
            "9",  # Battlefield in the military menu after an active battle exists
            "1",  # battle status
            "",   # status pause
            "0",  # leave battle menu
            "y",  # confirm unresolved leave
            "",   # leave message
        ],
    )
    _assert_clean(language, "resume_battlefield", output)
    if getattr(game.state, "battle", None) is None:
        raise AssertionError(f"{language}/resume_battlefield: unresolved battle was cleared\n{output}")
    _assert_battlefield_guidance(language, "resume_battlefield", output)
    print(f"{language} resume_battlefield OK")


def main() -> int:
    for language in ("chs", "cht", "ja", "en"):
        _audit_military_menu(language)
        _audit_strategic_map_guidance(language)
        _audit_war_target_city_select(language)
        _audit_war_name_fallbacks(language)
        _audit_sortie_selection_surfaces(language)
        _audit_transfer_surfaces(language)
        _audit_war_launch_result(language)
        _audit_cmd_gba_war_launch(language)
        _audit_war_launch_failure_clean(language)
        _audit_war_launch_writeback(language)
        _audit_war_launch_equipment_writeback(language)
        _audit_full_war_entry(language)
        _audit_resume_battlefield_from_military_menu(language)
    print("war flow UI audit OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
