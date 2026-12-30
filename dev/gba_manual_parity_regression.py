"""Manual parity matrix.

This module locks an explicit matrix from visible manual/game-guide topics to the
Python functions behind them and to the checks of this folder that run these
functions or hold the ROM tables they read.  ``parity_status`` says how far that
goes: ``covered``, ``partly`` or ``unchecked``; ``notes`` names what no check runs.

This is intentionally a *parity matrix*, not OCR.  The manual anchors are stable
section/page references from the available manuals, while the checker validates
that the corresponding code tokens and regression fixture entrypoints still
exist in the source bundle.  It therefore catches accidental removal or renaming
of a manual-facing feature surface without requiring manual PDFs in source-only
CI.
"""

from __future__ import annotations

import gba_local_files as _local_files
from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

MANUAL_PARITY_REGRESSION_VERSION = 1
MANUAL_PARITY_STAGE_NAME = "post_boundary_manual_parity_matrix_v1"
MANUAL_PARITY_QUALITY_PLAN_ITEM = "Q13"

MANUAL_REFERENCES: tuple[dict[str, Any], ...] = (
    {
        "id": "manual_saturn_us_toc",
        "file": "Rottk4_sat_us_manual.pdf",
        "pages": (4, 5),
        "topics": (
            "Key to Play", "Your Resources", "Commanding Your City", "Events",
            "The Art of War", "After War", "The Age of the Three Kingdoms", "Character Profiles",
        ),
        "note": "US Saturn manual table of contents surface used as English manual-feature anchor.",
    },
    {
        "id": "manual_saturn_us_intro",
        "file": "Rottk4_sat_us_manual.pdf",
        "pages": (6,),
        "topics": ("Your Goal", "Scenarios"),
        "note": "Manual goal/scenario page lists conquest objective and six scenarios.",
    },
    {
        "id": "manual_32x_jp_toc",
        "file": "Sangokushiiv_32x_jp_manual.pdf",
        "pages": (4,),
        "topics": ("戦略の進め方", "戦争の進め方", "データの見方", "イベント", "シナリオ解説"),
        "note": "Japanese 32X guide table of contents used as Japanese manual-feature anchor.",
    },
    {
        "id": "manual_32x_jp_overview",
        "file": "Sangokushiiv_32x_jp_manual.pdf",
        "pages": (5, 7),
        "topics": ("ゲームの流れ", "ゲームの勝敗", "操作コマンド"),
        "note": "Japanese guide overview/control-command pages anchor high-level flow and command UI.",
    },
)


_GAME, _CHECKS = "../game/", "checks/"


def _row(
    row_id: str,
    manual_topic: str,
    manual_anchor: str,
    feature_group: str,
    code_surfaces: Sequence[str],
    fixture_surfaces: Sequence[str],
    tokens: Mapping[str, Sequence[str]],
    parity_status: str = "covered",
    notes: str = "",
) -> dict[str, Any]:
    return {
        "id": row_id,
        "manual_topic": manual_topic,
        "manual_anchor": manual_anchor,
        "feature_group": feature_group,
        "code_surfaces": tuple(str(v) for v in code_surfaces),
        "fixture_surfaces": tuple(str(v) for v in fixture_surfaces),
        "source_tokens": {str(k): tuple(str(t) for t in v) for k, v in tokens.items()},
        "parity_status": parity_status,
        "notes": notes,
    }


MANUAL_PARITY_ROWS: tuple[dict[str, Any], ...] = (
    _row(
        "M01", "Scenarios / start a new game", "US Saturn p.4/p.6; JP 32X p.4",
        "title_setup", ("new_game.new_game_08089820", "game_data/scenarios"),
        ("gba_scenario_regression.py", "gba_static_data_regression.py", _CHECKS + "long_game_audit.py", _CHECKS + "new_game_audit.py"),
        {_GAME + "new_game.py": ("def new_game_08089820", "def set_up_080898a2"), _GAME + "scenario_data.py": ("def load_scenario_08086d6c", "def apply_gba_scenario_random_setup_0808937c"), "gba_scenario_regression.py": ("EXPECTED_SCENARIO_RUNTIME_HASHES",)},
    ),
    _row(
        "M02", "Selecting playable forces / game start flow", "US Saturn p.7; JP 32X p.7",
        "title_setup", ("new_game._choose_rulers_08088b0c", "game_loop.SangokushiGame._pick_ruler_08088698"),
        (_CHECKS + "long_game_audit.py", _CHECKS + "new_game_audit.py"),
        {_GAME + "game_loop.py": ("def _pick_ruler_08088698", "def _title_screen"), _GAME + "new_game.py": ("def _choose_rulers_08088b0c", "def _start_080899b4")},
        notes="The recorded sessions answer through the console's title; the printed page itself is seen in rom_free_audit.py only.",
    ),
    _row(
        "M03", "Saving, resuming, strict slot payload", "US Saturn p.4; JP 32X p.4",
        "save_load", ("system_menu.save_08075dd8", "system_menu.load_08075f0c", "cartridge_save"),
        (_CHECKS + "level_pairs_audit.py", _CHECKS + "new_game_audit.py", _CHECKS + "real_machine_audit.py", "gba_strict_verify.py"),
        {_GAME + "system_menu.py": ("def save_08075dd8", "def load_08075f0c", "def title_load_08089cbe"), _GAME + "cartridge_save.py": ("def write_main_080009b4", "def read_main_0800085c", "def collect_08075214", "def restore_080755cc")},
        notes="new_game_audit.py plays the title's row 0x08089CBE and the bank, real_machine_audit.py the saves 0x08075DD8 of the menu with the CRC-32 of the 64 KiB.",
    ),
    _row(
        "M04", "Main display / strategic map", "US Saturn p.19; JP 32X p.14/p.16",
        "display", ("game_loop._answer_command_menu_08019658", "game_loop._city_window_080c89ec"),
        (),
        {_GAME + "game_loop.py": ("def _answer_command_menu_08019658", "def _city_window_080c89ec", "def _place_0801a2c4")},
        parity_status="unchecked",
        notes="No check of this folder runs the command menu and the window of the city.",
    ),
    _row(
        "M05", "City data page / city resources", "US Saturn p.13; JP 32X p.48",
        "resources", ("commands._gba_info_cityinfo_080c1fc8", "structures.City"),
        ("gba_scenario_regression.py", _CHECKS + "strategic_ai_audit.py"),
        {_GAME + "commands.py": ("def _gba_info_cityinfo_080c1fc8", "def _gba_info_city_080c5390"), _GAME + "structures.py": ("('population', 0x10", "('gold', 0x12", "('food', 0x14", "('draft_pool', 0x16")},
        parity_status="partly",
        notes="0x080C5390 runs in no check of this folder.",
    ),
    _row(
        "M06", "Officer data page / officer profile", "US Saturn p.13; JP 32X p.48",
        "resources", ("commands._gba_info_officer_page_080c5880", "structures.Officer"),
        ("gba_static_data_regression.py",),
        {_GAME + "commands.py": ("def _gba_info_officer_page_080c5880",), _GAME + "structures.py": ("leadership = property", "PROFILES_082095C0", "class Officer")},
        parity_status="partly",
        notes="The data is checked; the page 0x080C5880 runs in no check of this folder.",
    ),
    _row(
        "M07", "Weapons and special items", "US Saturn p.16/p.17; JP 32X p.48",
        "resources", ("city weapon stock fields", "item bits of runtime-A +0x04 and the effective abilities"),
        ("gba_scenario_regression.py", _CHECKS + "battle_rom_cases_audit.py"),
        {_GAME + "commands.py": ("def gba_officer_item_effect_scan_0805ff2c", "def _gba_officer_number", "def _gba_item_transfer_0805faf8"), _GAME + "structures.py": ("('crossbows', 0x22", "('strong_crossbows', 0x24", "('auto_crossbows', 0x28", "('battering_rams', 0x2B", "('catapults', 0x2A")},
    ),
    _row(
        "M08", "CITY command: development / flood / commerce / tech", "US Saturn p.19; JP 32X p.16",
        "city_commands", ("commands._gba_domestic_command_080a1854", "commands._gba_city_policy_editor_0807812c", "commands._gba_policy_month_0801dd18"),
        (_CHECKS + "long_game_audit.py", "gba_strict_verify.py"),
        {_GAME + "commands.py": ("def _gba_domestic_command_080a1854", "def _gba_city_policy_editor_0807812c", "def _gba_policy_month_0801dd18")},
        notes="The month is compared with the ROM; the command itself is only given by the automatic player of gba_strict_verify.",
    ),
    _row(
        "M09", "CITY policy domains / construction", "US Saturn p.19; JP 32X p.16",
        "city_commands", ("commands._gba_policy_monthly_gain_0801da50", "commands._gba_city_policy_invest_08077c38", "commands._gba_manufacture_command_08094e50"),
        (_CHECKS + "long_game_audit.py", "gba_strict_verify.py"),
        {_GAME + "commands.py": ("def _gba_policy_monthly_gain_0801da50", "def _gba_city_policy_officer_08077d5c", "def _gba_city_policy_invest_08077c38")},
        parity_status="partly",
        notes="The month is compared with the ROM; 0x08077D5C and 0x08077C38 are only used by the automatic player of gba_strict_verify, 0x08094E50 runs in no check.",
    ),
    _row(
        "M10", "Personnel: search / recruit / reward / banish", "US Saturn p.19/p.28; JP 32X p.16",
        "personnel", ("commands._gba_personnel_dispatch_08099ed8",),
        (_CHECKS + "long_game_audit.py", "gba_strict_verify.py"),
        {_GAME + "commands.py": ("def _gba_personnel_dispatch_08099ed8", "def _gba_search_command_08098ee4", "def _gba_recruit_command_08098fc0", "def _gba_reward_command_0809989c", "def _gba_alms_command_08099b8c", "def _gba_search_month_0801d874")},
        parity_status="partly",
        notes="0x08098EE4, 0x0809989C and 0x08099B8C run in no check of this folder; 0x08098FC0 is only given by the automatic player of gba_strict_verify.",
    ),
    _row(
        "M11", "Merchant: rice / crossbows / horses", "US Saturn p.15/p.16; JP 32X p.16",
        "merchant", ("commands._gba_merchant_dispatch_080a281c",),
        (),
        {_GAME + "commands.py": ("def _gba_merchant_dispatch_080a281c", "def _gba_merchant_sell_080a1b9c", "def _gba_merchant_buy_080a1e5c", "def _gba_merchant_weapon_080a2170", "def _gba_merchant_horse_080a255c")},
        parity_status="unchecked",
        notes="No check of this folder runs the merchant of the player.",
    ),
    _row(
        "M12", "Manufacture / weapons production", "US Saturn p.16; JP 32X p.16",
        "merchant", ("commands._gba_manufacture_command_08094e50", "commands._gba_manufacture_month_0801cf70"),
        (_CHECKS + "long_game_audit.py",),
        {_GAME + "commands.py": ("def _gba_manufacture_command_08094e50", "def _gba_manufacture_month_0801cf70")},
        parity_status="partly",
        notes="The month is compared with the ROM; the command 0x08094E50 runs in no check of this folder.",
    ),
    _row(
        "M13", "Military outside war: move / transport / conscript / train / secret agent", "US Saturn p.19/p.31; JP 32X p.16/p.32",
        "military", ("commands._gba_military_dispatch_08095518",),
        ("gba_strict_verify.py", "gba_command_surface_regression.py"),
        {_GAME + "commands.py": ("def _gba_move_command_0809280c", "def _gba_transport_command_08092d8c", "def _gba_conscript_command_08094618", "def _gba_train_command_08094968", "def _gba_spy_command_08095474")},
        parity_status="partly",
        notes="0x0809280C, 0x08094618 and 0x08094968 are only given by the automatic player; 0x08092D8C and 0x08095474 run in no check of this folder.",
    ),
    _row(
        "M14", "Diplomacy: alliance / joint op / present / recommend / break / prisoner / request", "US Saturn p.19; JP 32X p.16",
        "diplomacy", ("commands._gba_diplomacy_dispatch_0809f71c",),
        (_CHECKS + "strategic_ai_audit.py",),
        {_GAME + "commands.py": ("def _gba_alliance_result_0809df74", "def _gba_joint_result_0809e578", "def _gba_present_result_0809e63c", "def _gba_recommend_result_0809e87c", "def _gba_break_command_0809ea88", "def _gba_prisoner_result_0809edc0", "def _gba_request_result_0809f488")},
        parity_status="unchecked",
        notes="The check holds the calls and the words of the ROM and the shared helpers; the commands themselves run in no check of this folder.",
    ),
    _row(
        "M15", "Strategy commands: ambush / betray / tiger / rumor / arson / intelligence", "US Saturn p.19; JP 32X p.16",
        "strategy", ("commands._gba_strategy_dispatch_080a59c0", "schemes.scheme_command_080a59c0"),
        (_CHECKS + "strategic_ai_audit.py",),
        {_GAME + "commands.py": ("def _gba_strategy_dispatch_080a59c0",), _GAME + "schemes.py": ("def scheme_command_080a59c0", "COMMANDS_081F8648")},
    ),
    _row(
        "M16", "Ruler commands: appoint / dispose / wander / delegation", "US Saturn p.19; JP 32X p.16",
        "ruler", ("commands._gba_ruler_dispatch_08074d30", "roving.menu_0801a508"),
        ("gba_command_surface_regression.py",),
        {_GAME + "commands.py": ("def _gba_ruler_appoint_08073b78", "def _gba_ruler_disposal_08074884", "def _gba_ruler_wander_08074c78", "def _gba_ruler_delegate_08072ca4"), _GAME + "roving.py": ("def menu_0801a508", "COMMANDS_081F8FE4")},
        parity_status="unchecked",
        notes="The check holds the table 0x081F7610; the commands themselves run in no check of this folder.",
    ),
    _row(
        "M17", "Consultation / advice", "US Saturn p.28; JP 32X p.7/p.16",
        "advice_visit", ("commands._gba_advice_command_080a80e4",),
        ("gba_command_surface_regression.py", "gba_text_message_regression.py"),
        {_GAME + "commands.py": ("def _gba_advice_command_080a80e4", "def _gba_advice_select_080a7d8c"), "gba_text_message_regression.py": ("advice_message_id_table",)},
        parity_status="unchecked",
        notes="The checks hold the tables and the words of the ROM; the command itself runs in no check of this folder.",
    ),
    _row(
        "M18", "Visit NPC modes", "US Saturn p.28; JP 32X p.16",
        "advice_visit", ("commands._gba_visit_command_080a605c",),
        ("gba_command_surface_regression.py",),
        {_GAME + "commands.py": ("def _gba_visit_command_080a605c", "_GBA_VISIT_HANDLERS", "def _gba_visit_apply_080a5fe8")},
        parity_status="unchecked",
        notes="The check holds the table 0x081F8690; the visits themselves run in no check of this folder.",
    ),
    _row(
        "M19", "Information menu: officer / land / city / event / report", "US Saturn p.28; JP 32X p.48",
        "information", ("commands._gba_info_command_08072784",),
        (_CHECKS + "strategic_ai_audit.py", "gba_command_surface_regression.py"),
        {_GAME + "commands.py": ("def _gba_info_dispatch_080c5d38", "def _gba_info_officer_080c5b60", "def _gba_info_land_080c5994", "def _gba_info_city_080c5390", "def _gba_info_event_080c5568", "def _gba_info_report_080c5a94")},
        parity_status="partly",
        notes="The pages 0x080C181C and 0x080C1FC8 and the order of the lists are checked; the menus run in no check of this folder.",
    ),
    _row(
        "M20", "Events and annual/monthly processing", "US Saturn p.29; JP 32X p.56",
        "events", ("commands._gba_month_step_08062ea0", "month_events.special_events"),
        (_CHECKS + "long_game_audit.py", _CHECKS + "strategic_ai_audit.py", "gba_annual_event_rom_audit.py", "gba_monthly_special_event_rom_audit.py"),
        {_GAME + "commands.py": ("def _gba_month_step_08062ea0", "def _gba_january_0806aa30", "def _gba_month_event_08069a9c"), _GAME + "month_events.py": ("def special_events",)},
    ),
    _row(
        "M21", "COM turn / non-player ruler actions", "US Saturn p.11; JP 32X p.5",
        "events", ("commands._gba_com_turn_0801a25c", "commands._gba_city_dispatch_08012968"),
        (_CHECKS + "long_game_audit.py", _CHECKS + "strategic_ai_audit.py", "gba_monthly_target_planner_trace_audit.py"),
        {_GAME + "commands.py": ("def _gba_com_turn_0801a25c", "def _gba_com_city_loop_0801a2b2", "def _gba_city_dispatch_08012968", "def _gba_planner_0800ff0c")},
    ),
    _row(
        "M22", "War flow: target selection and launch", "US Saturn p.31; JP 32X p.32",
        "war_entry", ("commands._gba_war_command_08093c08", "war_command.war_command_08093c08"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "war_launch_matrix_audit.py", _CHECKS + "war_flow_ui_audit.py"),
        {_GAME + "commands.py": ("def _gba_war_command_08093c08", "def _gba_com_battle_08019fe4"), _GAME + "war_command.py": ("def war_command_08093c08", "def launch_08093388")},
    ),
    _row(
        "M23", "Preparing for battle / organizing army", "US Saturn p.32/p.33; JP 32X p.32",
        "war_entry", ("army_editor.edit_army_080b8e10", "battle_opening.deploy_side_0804822c"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "war_flow_ui_audit.py"),
        {_GAME + "army_editor.py": ("def edit_army_080b8e10",), _GAME + "battle_opening.py": ("def deploy_side_0804822c", "def enter_0804aa38")},
    ),
    _row(
        "M24", "Battle display / terrain / background", "US Saturn p.36; JP 32X p.14/p.32",
        "battle_display", ("battle_data.load_gba_battle_terrain_layers",),
        ("gba_battle_resource_regression.py", _CHECKS + "battle_gameplay_audit.py", _CHECKS + "war_flow_ui_audit.py"),
        {_GAME + "battle_data.py": ("def load_gba_battle_terrain_layers",), "gba_battle_rom.py": ("def decompress_battle_resource_exact", "def unpack_gba_battle_terrain_layers")},
    ),
    _row(
        "M25", "Battle movement / route preview", "US Saturn p.36/p.40; JP 32X p.32",
        "battle_commands", ("battle_player.move_0803090c", "battle_move.build_route_0802e7e4"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "battle_gameplay_audit.py", "gba_battle_ai_regression.py"),
        {_GAME + "battle_player.py": ("def move_0803090c", "def unit_orders_0804bd8c"), _GAME + "battle_move.py": ("def build_route_0802e7e4",)},
    ),
    _row(
        "M26", "War commands: attack / ranged / catapult / cooperative", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("battle_orders.enemy_menu_0802c85c", "battle_contact.gba_battle_mutual_damage_resolver"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "battle_gameplay_audit.py", "gba_battle_ai_regression.py"),
        {_GAME + "battle_contact.py": ("def gba_battle_mutual_damage_resolver", "def gba_battle_apply_ranged_attack", "def gba_battle_apply_catapult_bombard", "def gba_battle_apply_cooperative_assault")},
    ),
    _row(
        "M27", "War commands: assault / fire arrow / duel", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("battle_orders.duel_0802b3b8", "battle_contact.gba_battle_apply_direct_assault"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "battle_gameplay_audit.py", "gba_battle_ai_regression.py"),
        {_GAME + "battle_contact.py": ("def gba_battle_apply_direct_assault", "def gba_battle_duel_resolve_08046c14"), _GAME + "battle_orders.py": ("def enemy_menu_0802c85c", "def duel_0802b3b8")},
    ),
    _row(
        "M28", "Battle stratagems: fire / rockfall / friendly fire / confusion / chain / false report", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("battle stratagem family",),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "battle_gameplay_audit.py", "gba_battle_ai_regression.py", "gba_command_surface_regression.py"),
        {_GAME + "battle_orders.py": ("def set_fire_08054f10", "def rockfall_080549a0", "def friendly_fire_08053610", "def confuse_08053094", "def chain_08055b3c", "def false_report_08056858")},
    ),
    _row(
        "M29", "Battle commands: taunt / extinguish fire / gate repair", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("taunt", "fire clear", "gate repair"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "battle_gameplay_audit.py"),
        {_GAME + "battle_orders.py": ("def taunt_08032a94", "def put_out_fire_080311a4", "def repair_gate_080323c4")},
    ),
    _row(
        "M30", "Weather / wind battle commands", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("weather change", "wind change", "lock expiry"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "battle_gameplay_audit.py", "gba_text_message_regression.py"),
        {_GAME + "battle_orders.py": ("def change_weather_08055464", "def change_wind_08055798")},
    ),
    _row(
        "M31", "After-war settlement", "US Saturn p.45; JP 32X p.32",
        "after_war", ("battle_scene.battle_0807f1a4", "commands._gba_after_battle_0808db50"),
        (_CHECKS + "battle_rom_cases_audit.py", _CHECKS + "long_game_audit.py", _CHECKS + "war_flow_ui_audit.py"),
        {_GAME + "battle_scene.py": ("def battle_0807f1a4",), _GAME + "battle_ending.py": ("def into_the_city_08057008",), _GAME + "commands.py": ("def _gba_after_battle_0808db50", "def _gba_command_after_08019e78")},
        parity_status="partly",
        notes="0x08019E78 runs in no check of this folder.",
    ),
    _row(
        "M32", "Character profiles / age of three kingdoms data pages", "US Saturn p.46/p.49; JP 32X p.58/p.64",
        "static_data", ("profile bank", "static city table", "scenario header"),
        ("gba_static_data_regression.py", "gba_scenario_regression.py", _CHECKS + "csv_game_data_audit.py"),
        {"gba_static_data_regression.py": ("profile_count", "years"), _GAME + "profile_runtime.py": ("GBA_PROFILE_ROM_COUNT",), _GAME + "csv_game_data.py": ("STATIC_CITIES_0821C724", "def read_profile_display_names")},
    ),
    _row(
        "M33", "Command menus / cursor and prompt UI", "US Saturn p.7; JP 32X p.7",
        "ui", ("display.display_menu", "game_loop._answer_player_question", "battle_player.unit_orders_0804bd8c"),
        (_CHECKS + "war_flow_ui_audit.py", _CHECKS + "player_text_source_audit.py"),
        {_GAME + "display.py": ("def display_menu", "def confirm"), _GAME + "game_loop.py": ("def _answer_player_question",)},
    ),
    _row(
        "M34", "Battle command label graphics", "US Saturn p.40; JP 32X p.32",
        "ui", ("battle command label atlas",),
        ("gba_quality_corpus.py", "gba_battle_resource_regression.py"),
        {"gba_battle_rom.py": ("def read_gba_battle_command_label_atlas",)},
        notes="The game prints the names of the commands; the atlas belongs to the extraction tools.",
    ),
    _row(
        "M35", "Manual resources table vs code runtime field labels", "US Saturn p.12-p.17; JP 32X p.48",
        "resources", ("manual-visible resource field aliases",),
        ("gba_scenario_regression.py", "gba_text_message_regression.py"),
        {_GAME + "structures.py": ("('loyalty_people', 0x1E", "('toboku', 0x1F", "('sanzoku', 0x20")},
    ),
    _row(
        "M36", "Manual parity for command handler tables", "US Saturn p.19/p.40; JP 32X p.16/p.32",
        "dispatch", ("commands._gba_command_080ad060", "battle command handler tables"),
        ("gba_command_surface_regression.py",),
        {_GAME + "commands.py": ("def _gba_command_080ad060",), "gba_command_surface_regression.py": ("military_handler_table", "ruler_handler_table", "battle_top_descriptor_table", "battle_stratagem_handler_table")},
        parity_status="partly",
        notes="The tables of the ROM are checked; 0x080AD060 runs in no check of this folder.",
    ),
    _row(
        "M37", "Manual parity reads the authoritative whole-ROM boundary ledger", "docs/REMAINING_BOUNDARIES.md",
        "quality", ("remaining boundaries", "post-boundary audit", "quality corpus"),
        ("gba_post_boundary_audit.py", "gba_quality_corpus.py"),
        {"gba_post_boundary_audit.py": ("REMAINING_BOUNDARY_LEDGER_PATH", "current_remaining_boundary_count"), "gba_quality_corpus.py": ("current_remaining_boundary_count",)},
        notes="Manual parity is a validation fixture; open work and completion status come only from the authoritative ledger.",
    ),
)

EXPECTED_MANUAL_PARITY_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "manual_parity_matrix_json": (22009, "c55516636f77a556fce5ddf9fff1366ff31b1c07f1c0b7cdd03b75fcd5d2e9dc"),
    "manual_parity_summary_json": (1702, "177c9b35478312cb70b1cab18b5e6c250d8e24f36715108027d1513edeac3fa0"),
    "manual_parity_fixture_links_json": (6899, "3c512fedcfc85c5b1e7f853ea301812bda0cd552283d855f0872a28a334bf2de"),
    "manual_parity_token_matrix_json": (16502, "33aecd2f223ae2563a960003b6870c0a6b4debaaf508219fc6426c9978046c5a"),
    "manual_parity_group_matrix_json": (1237, "8fbbb86b0cc8258ba7495453ffd299d2a19bba2fc4586abbc7aef21bc13e60db"),
    "manual_parity_manual_references_json": (1047, "7d500cfa3b1c9e44d32c7a52210f8da07ff173b5f0ad3c9020820312c7ab4f30"),
}


@dataclass(frozen=True)
class GbaManualParityRegressionReport:
    ok: bool
    version: int
    stage_name: str
    row_count: int
    manual_reference_count: int
    feature_group_count: int
    fixture_link_count: int
    token_check_count: int
    missing_token_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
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


def _sha(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _entry(name: str, kind: str, payload: Any, **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload) if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": _sha(raw),
        "metadata": _json_safe(dict(metadata)),
    }


def _root(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _read_source(root_path: Path, filename: str) -> str:
    path = root_path / str(filename)
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _token_matrix(root_path: Path) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    source_cache: dict[str, str] = {}
    for row in MANUAL_PARITY_ROWS:
        for filename, tokens in dict(row.get("source_tokens", {}) or {}).items():
            if filename not in source_cache:
                source_cache[filename] = _read_source(root_path, filename)
            text = source_cache[filename]
            for token in tuple(tokens or ()):  # type: ignore[arg-type]
                token_s = str(token)
                rows.append({
                    "manual_row_id": row.get("id"),
                    "file": filename,
                    "token": token_s,
                    "present": bool(token_s in text),
                })
    return tuple(rows)


def _coverage_summary(rows: Sequence[Mapping[str, Any]], token_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    feature_groups = sorted({str(row.get("feature_group", "")) for row in rows})
    fixtures = sorted({str(fix) for row in rows for fix in tuple(row.get("fixture_surfaces", ()) or ())})
    statuses = sorted({str(row.get("parity_status", "")) for row in rows})
    status_counts = {status: sum(1 for row in rows if str(row.get("parity_status", "")) == status) for status in statuses}
    group_counts = {group: sum(1 for row in rows if str(row.get("feature_group", "")) == group) for group in feature_groups}
    return {
        "row_count": len(rows),
        "manual_reference_count": len(MANUAL_REFERENCES),
        "feature_group_count": len(feature_groups),
        "feature_groups": feature_groups,
        "feature_group_counts": group_counts,
        "fixture_link_count": len(fixtures),
        "fixture_surfaces": fixtures,
        "parity_status_counts": status_counts,
        "token_check_count": len(token_rows),
        "missing_token_count": sum(1 for row in token_rows if not bool(row.get("present", False))),
        "quality_plan_item": MANUAL_PARITY_QUALITY_PLAN_ITEM,
        "manual_parity_matrix_modeled": True,
        "native_manual_parity_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


def build_gba_manual_parity_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    root_path = _root(root)
    rows = tuple(MANUAL_PARITY_ROWS)
    token_rows = _token_matrix(root_path)
    summary = _coverage_summary(rows, token_rows)
    fixture_links = tuple({
        "manual_row_id": row.get("id"),
        "fixtures": tuple(row.get("fixture_surfaces", ()) or ()),
        "code_surfaces": tuple(row.get("code_surfaces", ()) or ()),
    } for row in rows)
    group_matrix = tuple({
        "feature_group": group,
        "manual_rows": tuple(row.get("id") for row in rows if row.get("feature_group") == group),
    } for group in summary["feature_groups"])
    entries = (
        _entry("manual_parity_matrix_json", "manual_parity_matrix", rows, row_count=len(rows)),
        _entry("manual_parity_summary_json", "manual_parity_summary", summary, **summary),
        _entry("manual_parity_fixture_links_json", "manual_parity_fixture_links", fixture_links, fixture_link_count=len(summary["fixture_surfaces"])),
        _entry("manual_parity_token_matrix_json", "manual_parity_code_surface_tokens", token_rows, token_check_count=len(token_rows), missing_token_count=summary["missing_token_count"]),
        _entry("manual_parity_group_matrix_json", "manual_parity_feature_group_matrix", group_matrix, feature_group_count=len(summary["feature_groups"])),
        _entry("manual_parity_manual_references_json", "manual_parity_manual_references", MANUAL_REFERENCES, manual_reference_count=len(MANUAL_REFERENCES)),
    )
    body: dict[str, Any] = {
        "version": MANUAL_PARITY_REGRESSION_VERSION,
        "stage_name": MANUAL_PARITY_STAGE_NAME,
        "quality_plan_item": MANUAL_PARITY_QUALITY_PLAN_ITEM,
        "available": True,
        "manual_references": MANUAL_REFERENCES,
        "rows": rows,
        "token_matrix": token_rows,
        "coverage_summary": summary,
        "entries": entries,
        "manual_parity_matrix_modeled": True,
        "native_manual_parity_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }
    body["manifest_sha256"] = _sha(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"}))
    return body


def verify_gba_manual_parity_regression(manifest: Mapping[str, Any] | None = None) -> GbaManualParityRegressionReport:
    data = build_gba_manual_parity_regression_manifest() if manifest is None else dict(manifest)
    rows = tuple(data.get("rows", ()) or ())
    summary = dict(data.get("coverage_summary", {}) or {})
    token_rows = tuple(data.get("token_matrix", ()) or ())
    entries = {str(entry.get("name")): dict(entry) for entry in tuple(data.get("entries", ()) or ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_MANUAL_PARITY_SOURCE_HASHES.items():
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
    if len(rows) < 30:
        mismatches.append("manual parity matrix should include at least 30 feature rows")
    if len(data.get("manual_references", ()) or ()) < 4:
        mismatches.append("manual reference surface should include both US/Japanese manual anchors")
    if int(summary.get("feature_group_count", 0)) < 10:
        mismatches.append("feature group coverage should include at least 10 groups")
    if int(summary.get("fixture_link_count", 0)) < 10:
        mismatches.append("manual parity should link to at least 10 regression fixtures")
    for name in summary.get("fixture_surfaces", ()):
        if not (_root() / name).is_file():
            mismatches.append(f"{name}: no such check")
    missing_tokens = [row for row in token_rows if not bool(dict(row).get("present", False))]
    if missing_tokens:
        for miss in missing_tokens[:12]:
            mismatches.append(f"missing source token: {miss.get('file')}::{miss.get('token')} for {miss.get('manual_row_id')}")
    if bool(data.get("native_manual_parity_pending", True)):
        mismatches.append("manual parity matrix reports pending")
    return GbaManualParityRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", MANUAL_PARITY_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", MANUAL_PARITY_STAGE_NAME)),
        row_count=len(rows),
        manual_reference_count=len(tuple(data.get("manual_references", ()) or ())),
        feature_group_count=int(summary.get("feature_group_count", 0)),
        fixture_link_count=int(summary.get("fixture_link_count", 0)),
        token_check_count=len(token_rows),
        missing_token_count=len(missing_tokens),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_MANUAL_PARITY_SOURCE_HASHES),
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
        manifest_sha256=str(data.get("manifest_sha256", "")),
    )


def describe_gba_manual_parity_regression(report_or_manifest: GbaManualParityRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_manual_parity_regression_manifest()
        report = verify_gba_manual_parity_regression(manifest)
    elif isinstance(report_or_manifest, GbaManualParityRegressionReport):
        report = report_or_manifest
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_manual_parity_regression(manifest)
    lines = [
        f"GBA manual parity matrix regression v{report.version}: ok={bool(report.ok)} "
        f"rows={report.row_count} manual_refs={report.manual_reference_count} "
        f"groups={report.feature_group_count} fixtures={report.fixture_link_count} "
        f"tokens={report.token_check_count - report.missing_token_count}/{report.token_check_count} "
        f"expected={report.matched_expected_count}/{report.expected_count}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def manual_parity_regression_surface() -> dict[str, Any]:
    return {
        "version": MANUAL_PARITY_REGRESSION_VERSION,
        "stage_name": MANUAL_PARITY_STAGE_NAME,
        "quality_plan_item": MANUAL_PARITY_QUALITY_PLAN_ITEM,
        "manual_parity_matrix_modeled": True,
        "row_count": len(MANUAL_PARITY_ROWS),
        "manual_reference_count": len(MANUAL_REFERENCES),
        "expected_source_entry_count": len(EXPECTED_MANUAL_PARITY_SOURCE_HASHES),
        "native_manual_parity_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


def main() -> int:
    manifest = build_gba_manual_parity_regression_manifest()
    report = verify_gba_manual_parity_regression(manifest)
    for line in describe_gba_manual_parity_regression(report):
        print(line)
    return _local_files.finish("gba_manual_parity_regression", f"{report.matched_expected_count} of {report.expected_count} tables of the manual", (), report.mismatches)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_manual_parity_regression", main))


__all__ = [
    "MANUAL_PARITY_REGRESSION_VERSION",
    "MANUAL_PARITY_STAGE_NAME",
    "MANUAL_PARITY_QUALITY_PLAN_ITEM",
    "MANUAL_REFERENCES",
    "MANUAL_PARITY_ROWS",
    "EXPECTED_MANUAL_PARITY_SOURCE_HASHES",
    "GbaManualParityRegressionReport",
    "build_gba_manual_parity_regression_manifest",
    "verify_gba_manual_parity_regression",
    "describe_gba_manual_parity_regression",
    "manual_parity_regression_surface",
]
