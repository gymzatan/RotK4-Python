"""Audit what the player reads and types when an army marches and the battle begins."""

from __future__ import annotations

import builtins
import contextlib
import io
import os
import re
from pathlib import Path

import game_data_ready  # the folder of the game on the path, and its data there
import assets
import audit_result
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(assets.default_asset_dir())

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data import battle_scene  # noqa: E402
from rotk_game.game import war_command  # noqa: E402
from rotk_game.data.localization import set_language  # noqa: E402
from rotk_game.data.rom_rng import rng  # noqa: E402
from rotk_game.data.scenario_data import build_scenario  # noqa: E402
from rotk_game.game import commands  # noqa: E402
from rotk_game.game.game_loop import SangokushiGame, question_of  # noqa: E402


# What never belongs on the screen of a player: addresses, names of the program and of its fields.
INTERNAL_TEXT = re.compile(
    r"(\bGBA\b|officer id|stop_addr|next_native|pending|\bruntime\b|\braw\b|\bpacket\b|\bselector\b|\bpresenter\b|\bfallback\b|"
    r"0x[0-9A-Fa-f]{4,}|[a-z]+_[a-z_]+|\bNone\b|\bTrue\b|\bFalse\b)"
)
ENGLISH_CJK = re.compile(r"[㐀-鿿぀-ヿ]")

# Where the game asks, and what is typed: scenario 2, the ruler marches out of Xin Ye against city 23.
MARCH = (
    (0x08093CC4, "1"),  # the only target
    (0x080B8874, "1"), (0x080B8640, "1"),  # the first cell of the editor and the first officer
    (0x080B8874, None),  # 決定, the last row
    (0x080B8C98, "1"), (0x080B7326, "60"),  # the first unit and its men
    (0x080B8C98, None), (0x080B8DE8, "y"),  # 決定
    (0x080940CC, "100"), (0x08094164, "900"),  # gold and food
    (0x0801F278, "y"),  # the counsellor's last word
    (0x080965B4, "1"),  # the ruler marches: who governs
)
# The first cell for the unit, the unit on it, its own cell, 退却, yes, the first city.
BATTLE = ((0x080478D0, "cell"), (0x0804C264, "cell"), (0x0804BE5C, "cell"), (0x08032F54, 1), (0x08057F26, 1), (0x08057D02, 0))


def _console(language: str):
    set_language(language)
    state = build_scenario(2)
    state.write(0x0201351D + 1, b"\x01")  # a player leads force 1
    rng._state = state
    rng.set_seed32(1)
    state.gba_strategic_com_current_force_byte_0201069c = 1
    state.gba_global_0201069e = commands.gba_force_valid_word_080609b0(state, 1) & 0xFFFF
    commands._gba_store_current_city_020101b8(state, 22)
    game = SangokushiGame()
    game.state = state
    return game, state


def _played(game: SangokushiGame, run, script) -> tuple[list[int], str]:
    """``run`` with the questions of ``script`` answered by typing; the questions that came and everything on the screen."""
    asked: list[int] = []
    cell: list[int] = []
    page = io.StringIO()
    rows = iter(script)

    def answer(detail: dict):
        stop = detail["stop_addr"]
        asked.append(stop)
        expected, typed = next(rows, (0, "0"))
        if stop != expected:
            raise AssertionError(f"question {stop:08X} for {expected:08X}: {[hex(a) for a in asked]}\n{page.getvalue()[-1500:]}")
        if typed == "cell":
            cell[:] = cell or [detail["cells"][0]]
            return cell[0]
        if isinstance(typed, int):  # a row
            return typed
        begin = page.tell()

        def read(prompt: str = "") -> str:
            page.write(prompt)
            if typed is not None:
                return typed
            page.seek(begin)
            shown = page.read()
            return re.findall(r"^\s*(\d+)\. ", shown, re.M)[-2 if re.search(r"^\s*0\. ", shown, re.M) else -1]

        held, builtins.input = builtins.input, read
        try:
            return game._answer_player_question(detail)
        finally:
            builtins.input = held

    with contextlib.redirect_stdout(page), commands.gba_player_console(answer):
        run()
    return asked, page.getvalue()


def _assert_clean(language: str, name: str, output: str) -> None:
    leak = INTERNAL_TEXT.search(output)
    if leak:
        raise AssertionError(f"{language}/{name}: internal text {leak.group(0)!r}\n{output}")
    if language == "en" and ENGLISH_CJK.search(output):
        raise AssertionError(f"{language}/{name}: untranslated text {ENGLISH_CJK.search(output).group(0)!r}\n{output}")


def audit_ruler_marches_and_retreats(language: str) -> None:
    """``0x08093C08`` with the governor of ``0x080965B4``, then ``0x0807F1A4`` until the unit went home."""
    game, state = _console(language)
    asked, output = _played(game, lambda: war_command.war_command_08093c08(state), MARCH)
    _assert_clean(language, "march", output)
    if len(asked) != len(MARCH) or not output.strip():
        raise AssertionError(f"{language}/march: {[hex(a) for a in asked]}\n{output}")
    ruler = state.gba_global_0201069e
    marched = int.from_bytes(state.read(0x0200F3EC + 6, 2), "little")
    if marched != ruler:
        raise AssertionError(f"{language}/march: ring 3 begins with {marched}, the ruler is {ruler}")
    governors = [row.id for row in state.officers if row.city_id == 22 and bytes(row.gba_runtime_a_raw_record)[0x11] & 1 and row.id != ruler]
    if len(governors) != 1:
        raise AssertionError(f"{language}/march: {governors} govern city 22")
    asked, output = _played(game, lambda: battle_scene.battle_0807f1a4(state, 0x5000), BATTLE)
    _assert_clean(language, "battle", output)
    if len(asked) != len(BATTLE) or state.battle is not None or state.get_city(23).force_id != 7:
        raise AssertionError(f"{language}/battle: {[hex(a) for a in asked]}, city 23 of {state.get_city(23).force_id}\n{output}")
    if state.get_officer(ruler).city_id != 22:
        raise AssertionError(f"{language}/battle: the ruler is in {state.get_officer(ruler).city_id}")


def audit_typed_answers() -> None:
    """The number that a rule gets for what is typed: the one that the ROM function in the name of the question leaves in r0, 0xFFFF for the key B."""
    game, state = _console("ja")
    names = ("武力", "知力", "政治", "魅力", "陸指")
    points = {"base": (10,) * 5, "now": (10,) * 5, "points": 2, "most": 100, "names": names, "cli_080eef38": "配分"}
    seats = {"branch": "council_seat_080c6478", "stop_addr": 0x080C6478, "menu_080c6478": ("軍師", "武官", "文官")}
    marks = {"picker_rows_080af768": tuple({"name": name} for name in names), "limit_080af768": 2}
    state.gba_officer_list_080af594 = {"order": range(len(names)), "officers": (), "columns": ()}
    field = {"map_lines": (), "unit_lines": (), "offer_lines": (), "cli_cell": "", "cells": (21,), "can_leave": True, "can_start": True, "stop_addr": 0x0804C264, "mark_cells": {}}
    back = {"branch": "player_agrees_080b00d8", "stop_addr": 0x0804C8F2, "cli_080b00d8": "戻る"}
    terms = {"branch": "diplomacy_condition_menu_080c6478", "stop_addr": 0x080A027E, "cli_080a02c0": "条件", "condition_rows_080c6478": ({"choice": 3, "name": "金"},)}
    amount = {"branch": "diplomacy_condition_amount_080b1064", "stop_addr": 0x080A027E, "cli_080d716c": "金", "max_080b1064": 5}
    typed = (
        ("the second seat", lambda: game._ask_player(seats), ("2",), 1),
        ("no seat", lambda: game._ask_player(seats), ("0",), 0xFFFF),
        ("a unit goes back", lambda: game._ask_player(back), ("y",), 1),
        ("a unit stays", lambda: game._ask_player(back), ("n",), 0),
        ("START after a turn", lambda: game._held_keys_08018f74(state, 0x08018F88), ("4",), 8),  # 0x08018F8C asks the bit 8
        ("the next turn", lambda: game._held_keys_08018f74(state, 0x08018F88), ("1",), 0),
        ("no more than the limit", lambda: game._pick_many_080af768("武将", marks), ("1", "2", "3", "6"), (0, 1)),
        ("the points of a new officer", lambda: game._spread_points_08081534(points), ("1", "b", "2", "12", "6"), (10, 12, 10, 10, 10)),
        ("a column behind the map", lambda: game._pick_cell(field), ("21 0", "1 1"), 21),
        ("save and load", lambda: game._pick_cell(field), ("1",), 0xFFFE),
        ("the only condition", lambda: question_of(state, terms).rows, (), ((3, "金"),)),
        ("an amount from 1 on", lambda: (question_of(state, amount).low, question_of(state, amount).high), (), (1, 5)),
    )
    held = builtins.input
    try:
        for name, call, words, expected in typed:
            left = list(words)
            builtins.input = lambda _prompt="", left=left: left.pop(0)
            with contextlib.redirect_stdout(io.StringIO()):
                got = call()
            if (got, left) != (expected, []):
                raise AssertionError(f"{name}: {words} give {got}, not {expected}; not read: {left}")
    finally:
        builtins.input = held


def main() -> int:
    return audit_result.parts("war_flow_ui_audit", (
        ("typed answers", audit_typed_answers),
        *((f"{language} ruler_marches_and_retreats", lambda language=language: audit_ruler_marches_and_retreats(language)) for language in ("chs", "cht", "ja", "en"))))


if __name__ == "__main__":
    raise SystemExit(main())
