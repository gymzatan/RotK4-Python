"""Audit player-visible UI text source columns for internal residue."""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
UI_TEXT = ROOT / "game_data" / "ui_text.csv"
TEXT_COLUMNS = ("chs", "cht", "ja", "en")
INTERNAL_TEXT = re.compile(
    r"("
    r"\bGBA\b|\bROM\b|"
    r"0x[0-9A-Fa-f]{4,}|"
    r"\bmodeled\b|\bnative_\w*|\bpending\b|\bruntime\b|\braw\b|"
    r"\bmode[_ ]+[0-9A-Za-z]+|"
    r"\bshell\b|\bwrapper\b|\bselector\b|\bpresenter\b|\bpacket\b|\bfallback\b|"
    r"target_id|officer_id|manual_|stop_reason|post_step|"
    r"area=|report byte|old_report_byte|new_report_byte|report_kind|"
    r"officer#|unit_type|troops_100|"
    r"\u624b\u52a8\u76ee\u6807|\u6b66\u5c06ID|\u6b66\u5c07ID|\u76ee\u6807X|\u76ee\u6807Y|"
    r"\u672a\u5b8c\u6210|\u5c1a\u672a\u5b8c\u6210|incomplete|aborted"
    r")",
    re.IGNORECASE,
)
ENGLISH_CJK = re.compile(r"[\u3400-\u9fff\u3040-\u30ff]")


def _assert_clean_output(language: str, name: str, output: str) -> None:
    leak = INTERNAL_TEXT.search(output)
    if leak:
        raise AssertionError(f"{language}/{name}: internal text leaked: {leak.group(0)!r}\n{output}")
    if language == "en" and ENGLISH_CJK.search(output):
        raise AssertionError(f"{language}/{name}: English output contains CJK text\n{output}")


def _set_low_task(officer: object, kind: int) -> None:
    setattr(officer, "status_b03", 0xF0 | ((int(kind) - 4) & 0x0F))
    setattr(officer, "status_b04", 1)


def _audit_monthly_assignment_reports() -> None:
    import assets
    import run_game as runner

    os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)
    runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
    runner._install_package_shell()
    runner._install_rom_forbid_hooks()

    from rotk_game.data.localization import apply_language_to_state, set_language
    from rotk_game.data.scenario_data import build_scenario
    from rotk_game.data import assignment_reports
    from rotk_game.game.commands import GBA_SEARCH_TIMED_TASK_KIND, GBA_SECRET_AGENT_TIMED_TASK_KIND
    from rotk_game.game.turn_manager import TurnManager

    original_search = assignment_reports.build_gba_search_monthly_result_packet
    original_secret = assignment_reports.build_gba_secret_agent_monthly_report_packet
    original_attach = assignment_reports.attach_gba_assignment_packet_history
    try:
        for language in ("chs", "cht", "ja", "en"):
            set_language(language)
            state = build_scenario(2)
            apply_language_to_state(state, language)
            city = state.get_city(22)
            officers = state.get_city_officers(22)
            if city is None or len(officers) < 2:
                raise AssertionError(f"{language}/assignment_reports: fixture missing city/officers")
            search_officer = officers[0]
            secret_officer = officers[1]
            discovered = officers[-1]
            notifications: list[str] = []

            def _search_packet(_state: object, _actor: object, _rng_obj: object = None) -> dict[str, object]:
                return {
                    "result_kind": "officer_discovered",
                    "target_city_name": str(getattr(city, "name", "")),
                    "discovered_officer_name": str(getattr(discovered, "name", "")),
                    "area": 3,
                }

            def _secret_packet(_state: object, _actor: object, _rng_obj: object = None) -> dict[str, object]:
                return {
                    "report_kind": "force_city_report_byte_update",
                    "target_city_name": str(getattr(city, "name", "")),
                    "old_report_byte": 1,
                    "new_report_byte": 2,
                    "clear_assignment_immediately": False,
                }

            assignment_reports.build_gba_search_monthly_result_packet = _search_packet
            assignment_reports.build_gba_secret_agent_monthly_report_packet = _secret_packet
            assignment_reports.attach_gba_assignment_packet_history = lambda *_args, **_kwargs: None

            manager = TurnManager(state, player_force_ids=[1], notify_fn=notifications.append)
            _set_low_task(search_officer, GBA_SEARCH_TIMED_TASK_KIND)
            manager.process_gba_search_tasks()
            _assert_clean_output(language, "monthly_search_report", "\n".join(notifications))
            if not notifications:
                raise AssertionError(f"{language}/monthly_search_report: no player notification emitted")

            notifications.clear()
            _set_low_task(secret_officer, GBA_SECRET_AGENT_TIMED_TASK_KIND)
            manager.process_gba_search_tasks()
            _assert_clean_output(language, "monthly_secret_report", "\n".join(notifications))
            if not notifications:
                raise AssertionError(f"{language}/monthly_secret_report: no player notification emitted")
    finally:
        assignment_reports.build_gba_search_monthly_result_packet = original_search
        assignment_reports.build_gba_secret_agent_monthly_report_packet = original_secret
        assignment_reports.attach_gba_assignment_packet_history = original_attach


def _audit_strategic_ai_visible_messages() -> None:
    import assets
    import run_game as runner

    os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)
    runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
    runner._install_package_shell()
    runner._install_rom_forbid_hooks()

    from rotk_game.data.localization import apply_language_to_state, set_language
    from rotk_game.data.scenario_data import build_scenario
    from rotk_game.game import commands

    for language in ("chs", "cht", "ja", "en"):
        set_language(language)
        state = build_scenario(0)
        apply_language_to_state(state, language)
        src = state.get_city(10)
        dst = state.get_city(11)
        far = state.get_city(0)
        if src is None or dst is None or far is None:
            raise AssertionError(f"{language}/strategic_ai_visible_messages: fixture city missing")
        officers = list(state.get_city_officers(int(src.id)) or [])
        if not officers:
            raise AssertionError(f"{language}/strategic_ai_visible_messages: fixture officer missing")
        oid = int(getattr(officers[0], "id"))
        samples = [
            commands.cmd_gba_move(state, src, far, [oid], {}),
            commands.cmd_gba_move(state, src, dst, [oid], {}),
            commands.format_gba_war_launch_result({"ok": False, "error_key": "battle.launch.reason.target_not_adjacent"}, state),
        ]
        output = "\n".join(str(v) for v in samples)
        _assert_clean_output(language, "strategic_ai_visible_messages", output)


def _audit_battle_command_visible_messages() -> None:
    import assets
    import run_game as runner

    os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)
    runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
    runner._install_package_shell()
    runner._install_rom_forbid_hooks()

    from rotk_game.data.localization import set_language
    from rotk_game.game import commands

    for language in ("chs", "cht", "ja", "en"):
        set_language(language)
        records = [
            commands.gba_battle_lock_expiry_08033038(None, 0),
            commands.gba_battle_apply_weather_change(None, 0),
            commands.gba_battle_apply_wind_change(None, 0),
            commands.gba_battle_natural_weather_drift(None),
            commands.gba_battle_natural_wind_drift(None),
        ]
        samples = []
        for record in records:
            if isinstance(record, dict):
                for key in ("message", "reason"):
                    if record.get(key):
                        samples.append(str(record.get(key)))
            else:
                samples.append(str(record))
        _assert_clean_output(language, "battle_command_visible_messages", "\n".join(samples))


def main() -> int:
    problems: list[str] = []
    with UI_TEXT.open("r", encoding="utf-8", newline="") as fp:
        reader = csv.DictReader(fp)
        for row_no, row in enumerate(reader, 2):
            key = str(row.get("key", ""))
            for column in TEXT_COLUMNS:
                text = str(row.get(column, "") or "")
                leak = INTERNAL_TEXT.search(text)
            if leak:
                problems.append(f"{UI_TEXT.name}:{row_no}:{key}:{column}: {leak.group(0)!r} in {text!r}")
    if problems:
        raise AssertionError("\n".join(problems))
    _audit_monthly_assignment_reports()
    _audit_strategic_ai_visible_messages()
    _audit_battle_command_visible_messages()
    print("player text source audit OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
