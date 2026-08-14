"""Q13 manual parity matrix for post-boundary validation.

The original gameplay/decompilation boundary list is closed.  This module locks
an explicit matrix from visible manual/game-guide topics to the Python command,
runtime, presenter, and quality-fixture surfaces that currently cover them.

This is intentionally a *parity matrix*, not OCR.  The manual anchors are stable
section/page references from the available manuals, while the checker validates
that the corresponding code tokens and regression fixture entrypoints still
exist in the source bundle.  It therefore catches accidental removal or renaming
of a manual-facing feature surface without requiring manual PDFs in source-only
CI.
"""

from __future__ import annotations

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
        "title_setup", ("game_loop.SangokushiGame._scenario_select", "gba_scenario_regression"),
        ("gba_scenario_regression.py", "gba_static_data_regression.py"),
        {"rom_free_csv_runtime/game_loop.py": ("def _scenario_select", "SCENARIOS", "build_scenario"), "gba_scenario_regression.py": ("EXPECTED_SCENARIO_RUNTIME_HASHES",)},
        notes="Six-scenario manual surface is locked through ROM-backed scenario runtime fixtures.",
    ),
    _row(
        "M02", "Selecting playable forces / game start flow", "US Saturn p.7; JP 32X p.7",
        "title_setup", ("game_loop.SangokushiGame._select_player_forces", "display.display_force_overview"),
        ("gba_playthrough_regression.py",),
        {"rom_free_csv_runtime/game_loop.py": ("def _select_player_forces", "def _title_screen"), "display.py": ("def display_force_overview",)},
    ),
    _row(
        "M03", "Saving, resuming, strict slot payload", "US Saturn p.4; JP 32X p.4",
        "save_load", ("save_load.save_game", "save_load.load_game", "gba_snapshot"),
        ("gba_save_schema_regression.py", "gba_save_payload_corpus.py", "gba_wram_snapshot_corpus.py"),
        {"save_load.py": ("def save_game", "def load_game", "STRICT_SAVE_VERSION"), "gba_snapshot.py": ("build_gba_main_snapshot_payload",)},
    ),
    _row(
        "M04", "Main display / strategic map", "US Saturn p.19; JP 32X p.14/p.16",
        "display", ("display.render_strategic_map", "game_loop._show_map"),
        ("gba_playthrough_regression.py",),
        {"display.py": ("def render_strategic_map", "def display_strategic_map"), "rom_free_csv_runtime/game_loop.py": ("def _show_map",)},
    ),
    _row(
        "M05", "City data page / city resources", "US Saturn p.13; JP 32X p.48",
        "resources", ("display.display_city_info", "gba_runtime_codec city table"),
        ("gba_static_data_regression.py", "gba_scenario_regression.py"),
        {"display.py": ("def display_city_info",), "gba_runtime_codec.py": ("CITY_RT_POPULATION_100", "CITY_RT_GOLD", "CITY_RT_FOOD", "CITY_RT_SOLDIERS_100")},
    ),
    _row(
        "M06", "Officer data page / officer profile", "US Saturn p.13; JP 32X p.48",
        "resources", ("display.display_officer_detail", "gba_profile_runtime profile bank", "gba_officer_runtime tables"),
        ("gba_static_data_regression.py", "gba_save_schema_regression.py"),
        {"display.py": ("def display_officer_detail",), "gba_profile_runtime.py": ("GBA_PROFILE_ROM_BANK_BASE", "PROFILE_LEADERSHIP"), "gba_officer_runtime.py": ("GBA_OFFICER_RUNTIME_A_FIELDS",)},
    ),
    _row(
        "M07", "Weapons and special items", "US Saturn p.16/p.17; JP 32X p.48",
        "resources", ("city weapon stock fields", "item custody / effective stat mirrors"),
        ("gba_static_data_regression.py", "gba_save_schema_regression.py"),
        {"structures.py": ("gba_item_owner_table", "item_id", "effective_stat"), "gba_runtime_codec.py": ("CITY_RT_XBOW", "CITY_RT_STRONG_XBOW", "CITY_RT_AUTO_XBOW", "CITY_RT_RAM", "CITY_RT_CATAPULT")},
    ),
    _row(
        "M08", "CITY command: development / flood / commerce / tech", "US Saturn p.19; JP 32X p.16",
        "city_commands", ("commands.gba_city_policy_editor_state_machine", "cmd_city_policy_set_*"),
        ("gba_playthrough_regression.py", "gba_turn_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def gba_city_policy_editor_state_machine", "def cmd_city_policy_set_officers", "def cmd_city_policy_set_investment"), "turn_manager.py": ("process_city_policy", "CITY_POLICY_FARM")},
    ),
    _row(
        "M09", "CITY policy domains / construction", "US Saturn p.19; JP 32X p.16",
        "city_commands", ("CITY_POLICY_FARM", "CITY_POLICY_DAM", "CITY_POLICY_ECON", "cmd_fortify", "cmd_build_catapult"),
        ("gba_playthrough_regression.py",),
        {"rom_free_csv_runtime/commands.py": ("CITY_POLICY_FARM", "CITY_POLICY_DAM", "CITY_POLICY_ECON", "def cmd_fortify", "def cmd_build_catapult")},
    ),
    _row(
        "M10", "Personnel: search / recruit / reward / banish", "US Saturn p.19/p.28; JP 32X p.16",
        "personnel", ("cmd_search_area", "cmd_recruit", "cmd_reward", "cmd_banish"),
        ("gba_assignment_reports.py", "gba_playthrough_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_search_area", "def cmd_recruit", "def cmd_reward", "def cmd_banish"), "gba_assignment_reports.py": ("build_gba_search_monthly_result_packet", "build_gba_secret_agent_monthly_report_packet")},
    ),
    _row(
        "M11", "Merchant: rice / crossbows / horses", "US Saturn p.15/p.16; JP 32X p.16",
        "merchant", ("cmd_sell_rice", "cmd_buy_rice", "cmd_buy_crossbows", "cmd_buy_horses"),
        ("gba_turn_regression.py", "gba_playthrough_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_sell_rice", "def cmd_buy_rice", "def cmd_buy_crossbows", "def cmd_buy_horses"), "turn_manager.py": ("_seed_monthly_merchants", "MERCHANT_FLAG_SELL_RICE")},
    ),
    _row(
        "M12", "Manufacture / weapons production", "US Saturn p.16; JP 32X p.16",
        "merchant", ("cmd_manufacture", "manufacture month-end presenter"),
        ("gba_playthrough_regression.py", "gba_save_schema_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_manufacture", "def build_gba_manufacture_month_end_dispatch_bundle", "def gba_manufacture_kind5_raw_closure_report")},
    ),
    _row(
        "M13", "Military outside war: move / transport / conscript / train / secret agent", "US Saturn p.19/p.31; JP 32X p.16/p.32",
        "military", ("cmd_gba_move", "cmd_gba_transport", "cmd_conscript", "cmd_train", "cmd_gba_secret_agent"),
        ("gba_playthrough_regression.py", "gba_assignment_reports.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_gba_move", "def cmd_gba_transport", "def cmd_conscript", "def cmd_train", "def cmd_gba_secret_agent")},
    ),
    _row(
        "M14", "Diplomacy: alliance / joint op / present / recommend / break / prisoner / request", "US Saturn p.19; JP 32X p.16",
        "diplomacy", ("cmd_alliance", "cmd_gba_joint_operation", "cmd_gba_present", "cmd_gba_recommend_surrender", "cmd_break_alliance", "cmd_gba_prisoner_return", "cmd_gba_request_tribe_invasion"),
        ("gba_playthrough_regression.py", "gba_command_surface_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_alliance", "def cmd_gba_joint_operation", "def cmd_gba_present", "def cmd_gba_recommend_surrender", "def cmd_break_alliance", "def cmd_gba_prisoner_return", "def cmd_gba_request_tribe_invasion")},
    ),
    _row(
        "M15", "Strategy commands: ambush / betray / tiger / rumor / arson / intelligence", "US Saturn p.19; JP 32X p.16",
        "strategy", ("cmd_gba_ambush", "cmd_gba_betray", "cmd_gba_tiger", "cmd_gba_rumor", "cmd_gba_arson", "cmd_gba_intelligence"),
        ("gba_playthrough_regression.py", "gba_command_surface_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_gba_ambush", "def cmd_gba_betray", "def cmd_gba_tiger", "def cmd_gba_rumor", "def cmd_gba_arson", "def cmd_gba_intelligence")},
    ),
    _row(
        "M16", "Ruler commands: appoint / dispose / wander / delegation", "US Saturn p.19; JP 32X p.16",
        "ruler", ("appoint cache roles", "disposal state machine", "wandering pipeline", "delegation storage"),
        ("gba_command_surface_regression.py", "gba_save_schema_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_gba_appoint_governor", "def gba_disposal_state_machine", "def cmd_gba_wander_apply", "def cmd_gba_set_city_delegation"), "structures.py": ("gba_item_owner_table", "wandering_pending_city_id")},
    ),
    _row(
        "M17", "Consultation / advice", "US Saturn p.28; JP 32X p.7/p.16",
        "advice_visit", ("cmd_gba_advice", "gba_advice_surface"),
        ("gba_command_surface_regression.py", "gba_text_message_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_gba_advice", "def gba_advice_surface"), "gba_text_message_regression.py": ("advice_message_id_table",)},
    ),
    _row(
        "M18", "Visit NPC modes", "US Saturn p.28; JP 32X p.16",
        "advice_visit", ("cmd_gba_visit_preview", "gba_visit_modes"),
        ("gba_command_surface_regression.py",),
        {"rom_free_csv_runtime/commands.py": ("def cmd_gba_visit_preview", "def gba_visit_modes", "華佗", "馬鈞")},
    ),
    _row(
        "M19", "Information menu: officer / land / city / event / report", "US Saturn p.28; JP 32X p.48",
        "information", ("gba_info_menu_surface", "city viewer", "dossier", "land viewer", "event/report gates"),
        ("gba_command_surface_regression.py", "gba_playthrough_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def gba_info_menu_surface", "def gba_info_city_viewer_state_machine", "def gba_info_officer_dossier_entries", "def gba_info_land_viewer_state_machine", "def gba_info_report_visibility_gate")},
    ),
    _row(
        "M20", "Events and annual/monthly processing", "US Saturn p.29; JP 32X p.56",
        "events", ("TurnManager monthly/annual", "gba_annual CE:7620/7E36/8505"),
        ("gba_turn_regression.py",),
        {"turn_manager.py": ("def process_turn", "process_ce7620_annual_reports"), "gba_annual.py": ("def process_ce7620_annual_reports", "def process_ce7e36_officer_annual", "def process_ce8505_d38e7c_special_events")},
    ),
    _row(
        "M21", "COM turn / non-player ruler actions", "US Saturn p.11; JP 32X p.5",
        "events", ("StrategicAI", "execute_strategic_com_turn"),
        ("gba_turn_regression.py",),
        {"rom_free_csv_runtime/strategic_ai.py": ("class StrategicAI", "def execute_strategic_com_turn", "StrategicAction")},
    ),
    _row(
        "M22", "War flow: target selection and launch", "US Saturn p.31; JP 32X p.32",
        "war_entry", ("gba_war_target_candidates", "gba_war_launch_apply"),
        ("gba_playthrough_regression.py", "gba_battle_ai_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def gba_war_target_candidates", "def gba_war_launch_apply", "GBA_WAR_PACKET_BUILDER_ADDR")},
    ),
    _row(
        "M23", "Preparing for battle / organizing army", "US Saturn p.32/p.33; JP 32X p.32",
        "war_entry", ("formation editor", "prebattle packet", "init-work materializer"),
        ("gba_visual_oam_regression.py", "gba_battle_ai_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def gba_war_formation_editor_state_machine", "def gba_war_build_prebattle_packet"), "gba_battle_init.py": ("GBA_BATTLE_INIT_WORK_BASE", "def gba_battle_build_init_work_from_war_packet")},
    ),
    _row(
        "M24", "Battle display / terrain / background", "US Saturn p.36; JP 32X p.14/p.32",
        "battle_display", ("terrain loader", "background visual", "display surface"),
        ("gba_battle_resource_regression.py", "gba_visual_oam_regression.py"),
        {"gba_battle_rom.py": ("GBA_BATTLE_TERRAIN_LOADER_ADDR", "GBA_BATTLE_TERRAIN_UNPACKER_ADDR"), "gba_battle_display.py": ("def build_gba_battle_display_surface", "def gba_battle_background_visual_image")},
    ),
    _row(
        "M25", "Battle movement / route preview", "US Saturn p.36/p.40; JP 32X p.32",
        "battle_commands", ("gba_battle_execute_selected_move", "route score grid"),
        ("gba_battle_ai_regression.py", "gba_battle_resource_regression.py"),
        {"gba_battle_move.py": ("def gba_battle_execute_selected_move", "GBA_BATTLE_SELECTED_MOVE_ADDR"), "gba_battle_route.py": ("def gba_battle_build_route_score_grid", "GBA_BATTLE_ROUTE_SCORE_GRID_BASE")},
    ),
    _row(
        "M26", "War commands: attack / ranged / catapult / cooperative", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("local attack", "ranged", "catapult", "cooperative assault"),
        ("gba_battle_ai_regression.py",),
        {"rom_free_csv_runtime/battle_contact.py": ("def gba_battle_mutual_damage_resolver", "def gba_battle_apply_ranged_attack", "def gba_battle_apply_catapult_bombard", "def gba_battle_cooperative_attack_shell")},
    ),
    _row(
        "M27", "War commands: assault / fire arrow / duel", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("direct assault", "fire arrow", "duel resolver"),
        ("gba_battle_ai_regression.py",),
        {"rom_free_csv_runtime/battle_contact.py": ("def gba_battle_direct_assault_shell", "def gba_battle_fire_arrow_shell", "def gba_battle_duel_resolve_08046c14")},
    ),
    _row(
        "M28", "Battle stratagems: fire / rockfall / friendly fire / confusion / chain / false report", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("battle stratagem family",),
        ("gba_battle_ai_regression.py", "gba_command_surface_regression.py"),
        {"rom_free_csv_runtime/battle_contact.py": ("def gba_battle_fire_stratagem_shell", "def gba_battle_rockfall_shell", "def gba_battle_friendly_fire_shell", "def gba_battle_confusion_shell", "def gba_battle_chain_shell", "def gba_battle_false_report_shell")},
    ),
    _row(
        "M29", "Battle commands: taunt / extinguish fire / gate repair", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("taunt", "fire clear", "gate repair"),
        ("gba_battle_ai_regression.py", "gba_visual_oam_regression.py"),
        {"rom_free_csv_runtime/battle_contact.py": ("def gba_battle_taunt_shell", "def gba_battle_fire_clear_shell", "def gba_battle_gate_repair_shell")},
    ),
    _row(
        "M30", "Weather / wind battle commands", "US Saturn p.40; JP 32X p.32",
        "battle_commands", ("weather change", "wind change", "lock expiry"),
        ("gba_battle_ai_regression.py", "gba_text_message_regression.py"),
        {"rom_free_csv_runtime/commands.py": ("def cmd_gba_battle_weather_change", "def cmd_gba_battle_wind_change"), "gba_battle_terrain.py": ("GBA_BATTLE_WEATHER_DRIFT_RUNNER_ADDR", "GBA_BATTLE_WIND_DRIFT_RUNNER_ADDR")},
    ),
    _row(
        "M31", "After-war settlement", "US Saturn p.45; JP 32X p.32",
        "after_war", ("battle scene main loop", "strategic settlement"),
        ("gba_battle_ai_regression.py", "gba_playthrough_regression.py"),
        {"gba_battle_loop.py": ("def gba_battle_scene_main_loop", "def gba_battle_apply_strategic_settlement", "battle_settlement_city_owner_changed")},
    ),
    _row(
        "M32", "Character profiles / age of three kingdoms data pages", "US Saturn p.46/p.49; JP 32X p.58/p.64",
        "static_data", ("profile bank", "static city table", "scenario header"),
        ("gba_static_data_regression.py", "gba_scenario_regression.py"),
        {"gba_static_data_regression.py": ("profile_count", "years"), "gba_profile_runtime.py": ("GBA_PROFILE_ROM_COUNT",), "gba_runtime_codec.py": ("GBA_STATIC_CITY_TABLE_BASE",)},
    ),
    _row(
        "M33", "Command menus / cursor and prompt UI", "US Saturn p.7; JP 32X p.7",
        "ui", ("display_menu", "battle command menu surface"),
        ("gba_battle_label_regression.py", "gba_visual_oam_regression.py"),
        {"display.py": ("def display_menu", "def confirm"), "gba_battle_display.py": ("def build_gba_battle_command_menu_surface",)},
    ),
    _row(
        "M34", "Battle command label graphics", "US Saturn p.40; JP 32X p.32",
        "ui", ("battle command label atlas", "OAM-like templates"),
        ("gba_battle_label_regression.py", "gba_visual_oam_regression.py"),
        {"gba_battle_rom.py": ("def read_gba_battle_command_label_images", "0xA803"), "gba_battle_display.py": ("def gba_battle_command_label_oam_templates",)},
    ),
    _row(
        "M35", "Manual resources table vs code runtime field labels", "US Saturn p.12-p.17; JP 32X p.48",
        "resources", ("manual-visible resource field aliases",),
        ("gba_static_data_regression.py", "gba_text_message_regression.py"),
        {"structures.py": ("MERCHANT_FLAG_SELL_RICE", "MANUFACTURE_CHOICE_NAMES"), "gba_runtime_codec.py": ("CITY_RT_PEOPLE_LOYALTY", "CITY_RT_TOBOKU", "CITY_RT_SANZOKU")},
    ),
    _row(
        "M36", "Manual parity for command handler tables", "US Saturn p.19/p.40; JP 32X p.16/p.32",
        "dispatch", ("strategic command handler tables", "battle command handler tables"),
        ("gba_command_surface_regression.py",),
        {"gba_command_surface_regression.py": ("military_handler_table", "ruler_handler_table", "battle_top_descriptor_table", "battle_stratagem_handler_table")},
    ),
    _row(
        "M37", "Manual parity reads the authoritative whole-ROM boundary ledger", "docs/REMAINING_BOUNDARIES.md",
        "quality", ("remaining boundaries", "post-boundary audit", "quality corpus"),
        ("gba_post_boundary_audit.py", "gba_quality_corpus.py"),
        {"gba_post_boundary_audit.py": ("REMAINING_BOUNDARY_LEDGER_PATH", "current_remaining_boundary_count"), "gba_quality_corpus.py": ("current_remaining_boundary_count",)},
        notes="Manual parity is a validation fixture; open work and completion status come only from the authoritative ledger.",
    ),
)

# Filled after the deterministic v103 matrix build.
EXPECTED_MANUAL_PARITY_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "manual_parity_matrix_json": (19886, "d807bf72b81473543ac4ce317f8f302df4d1f8902c1eb9f64fc6d1114c698972"),
    "manual_parity_summary_json": (1428, "23c77ebbb774cad1f99dc566518c1a492bfd33a54bb83d48eef7f952260f8b8d"),
    "manual_parity_fixture_links_json": (6449, "b2f24f5720f1299a807c3d0cc430a9e0b847af0fd671414760815a96480b0b84"),
    "manual_parity_token_matrix_json": (17813, "e9e4c954dc51489f2ce1c875ec00d1c8e47c2c676d2e15e147407d13bb278a08"),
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


def write_gba_manual_parity_regression(path: str | Path, *, root: str | Path | None = None) -> str:
    payload = build_gba_manual_parity_regression_manifest(root)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_manual_parity_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("manual parity regression root must be a JSON object")
    return data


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


if __name__ == "__main__":
    manifest = build_gba_manual_parity_regression_manifest()
    report = verify_gba_manual_parity_regression(manifest)
    for line in describe_gba_manual_parity_regression(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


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
    "write_gba_manual_parity_regression",
    "read_gba_manual_parity_regression",
    "manual_parity_regression_surface",
]
