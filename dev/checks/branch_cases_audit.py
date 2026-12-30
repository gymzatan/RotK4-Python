"""The branches of the rules beside the ROM: one recipe per line of ``branch_cases.jsonl``.

A line names a new game, the bytes that differ from it, the random word, a function of the ROM with its arguments and the
answers of the player.  The rest of the line is what the ROM did: its own code ran in an emulated ARM7 (Unicorn) on the same
memory with the same answers.  No ROM code runs here: neither the cartridge file nor Unicorn is needed.

There is one builder (``lay``, ``enter``), one player (``Player``) and one comparison (``check``) for all areas.  Compared are the
number and the bounds of the random draws and the random word behind them; place, offer, sentence and moment of every question;
the sentences of the ROM in their order, those above a question too, and that Python says no other (``BESIDE`` names the pictures,
panels and lists that it prints between them); ``r0`` where a caller reads it; and every byte of the work memory outside of the
ranges that ``console_memory.LEFT_OUT`` names, behind the call and at every question (``branch_cases_questions.csv``: one CRC-32
of the changed bytes for each question of a line).  The command line has to print every question and every sentence in the other
languages too.

The recipe: ``from`` the start or the line whose memory the line takes, ``pokes`` the bytes that differ from it, ``seed`` the
random word, ``reseed`` draws that found another word, ``call`` and ``args`` the function, ``months`` how long the main
loop runs, ``chosen`` the officer of the open battle, ``quiet`` waits that return at once, ``empty`` with ``fallen``, ``steer`` and ``gate`` as in
the functions of these names, ``saved`` [start, bytes that differ] the game on the cartridge, which is else erased, ``held`` the
keys that 0x08018F88 finds pressed, ``hand`` [question, keys, order] the keys in an officer list before the answer and half the CRC-32
of the officers behind them (``S3`` SELECT on column 3, ``S`` SELECT beside the columns, ``> <`` the page, ``^ v`` the row,
``R L`` the page of columns), ``aside`` words that are not compared.  What the ROM did: ``asked`` its questions with the given
answers, ``draws``, ``word``, ``told``, ``result`` under ``mask``, ``end``, ``page`` its texts, ``changes``, ``blows`` the kinds of
attack that its pictures showed (0x0803BB48, 0x0803BC54, 0x0803C3C8, 0x0803BE38, 0x0802B620), and ``card`` the CRC-32 of the
cartridge.  ``blocks``: the blocks of the ROM for whose sake the line is here.  ``holds``: the percentages whose limit the line
meets, as address behind the call of 0x08071468:percentage and ``+`` for the last draw that is a hit, ``-`` for the first that
is none; its draws were set to them with ``reseed``.  A limit without a draw stands there as the address of its comparison:limit,
``-`` for the last value inside and ``+`` for the first one outside.  Four keys are only for a new run of the ROM: ``keys`` [question, key] where
its own loop 0x080C6478 got a key and not the answer, ``astray`` [question, cell] a press of A on a cell that the ROM refuses,
before the answer, ``screen`` the text layer 0x02010DA4 = 1, and ``chip`` that its own 0x080CB280 read the cartridge at 0x0E000000.

``python branch_cases_audit.py [--area NAME] [--jobs N] [WORD ...]``   WORD: a part of the name of a line
"""
from __future__ import annotations

import argparse
import builtins
import contextlib
import csv
import io
import json
import multiprocessing
import re
import tempfile
import time
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import inner_calls
import life_cases_audit as life
import panel_text_audit as panels
from console_memory import blocks, blocks_sum, changed
from rotk_game.data import (  # noqa: E402
    battle_contact, battle_ending, battle_loop, battle_opening, battle_orders, battle_player, battle_scene, battle_units, cartridge_save, csv_game_data,
    localization, rom_rng, scenario_data,
)
from rotk_game.game import army_editor, commands, game_loop, month_events, new_game, registered_officers, roving, schemes, system_menu, war_command  # noqa: E402

ROOT = Path(__file__).resolve().parent
CASES, QUESTIONS = ROOT / "branch_cases.jsonl", ROOT / "branch_cases_questions.csv"
AREAS = ("com", "orders", "pages", "warfield", "warcase", "months", "more", "words")
NONE = 0xFFFF
SEED, REALM = 0x020111BC, 0x02013500

# ---- the memory -----------------------------------------------------------------------------------------------------
RECORDS = {"c": (0x02018588, 0x5C, 0, 43), "f": (0x020194FC, 0x38, 0, 25), "a": (0x02013A88, 0x14, 1, 400), "b": (0x020159C8, 0x1C, 1, 400)}


def address_of(word: str) -> int:
    """``c12.56`` city 12 +0x56, ``f3.2A`` force 3, ``a301.10`` and ``b301.10`` the two records of officer 301, ``g.1D`` 0x0201351D, else the address."""
    row, _, at = word.partition(".")
    if row == "g":
        return REALM + int(at, 16)
    if row[0] in RECORDS and _:
        start, size, first, _count = RECORDS[row[0]]
        return start + (int(row[1:]) - first) * size + int(at, 16)
    return 0x02000000 + int(row, 16)


def words_of(pieces: Iterable[tuple[int, bytes]]) -> str:
    """The bytes as text, cut at the ends of the records."""
    out = []
    for address, data in pieces:
        while data:
            word, size = f"{address - 0x02000000:X}", len(data)
            for letter, (start, length, first, count) in RECORDS.items():
                number, at = divmod(address - start, length)
                if 0 <= number < count:
                    word, size = f"{letter}{number + first}.{at:X}", length - at
            if REALM <= address < REALM + 0x588:
                word = f"g.{address - REALM:X}"
            out.append(f"{word}:{data[:size].hex()}")
            address, data = address + size, data[size:]
    return " ".join(out)


def pieces_of(text: str) -> list[tuple[int, bytes]]:
    return [(address_of(word), bytes.fromhex(data)) for word, data in (one.split(":") for one in text.split())]


def held(state: Any) -> dict[int, bytes]:
    """The compared blocks of the memory, by address."""
    return blocks(state.view)


def lay(state: Any, memory: dict[int, bytes]) -> None:
    """The state holds exactly this memory."""
    for address, raw in memory.items():
        state.write(address, raw)
    state.gba_month_lines_08062ea0 = ()


def aside_of(case: dict[str, Any]) -> list[tuple[int, int]]:
    """What is not compared: the random word, which stands beside the draws, and the bytes ``aside`` of the line."""
    return [(SEED, SEED + 4), *((address, address + 1) for address in map(address_of, case.get("aside", "").split()))]


def poked(memory: dict[int, bytes], pieces: Iterable[tuple[int, bytes]]) -> dict[int, bytes]:
    out = {address: bytearray(raw) for address, raw in memory.items()}
    for address, data in pieces:
        while data:  # a piece can go on in the next block
            start = next((start for start, raw in out.items() if start <= address < start + len(raw)), None)
            if start is None:
                raise ValueError(f"no memory of the state at 0x{address:08X}, {len(data)} bytes")
            size = min(len(data), start + len(out[start]) - address)
            out[start][address - start:address - start + size] = data[:size]
            address, data = address + size, data[size:]
    return {address: bytes(raw) for address, raw in out.items()}


def byte_of(memory: dict[int, bytes], address: int) -> int:
    return next(raw[address - start] for start, raw in memory.items() if start <= address < start + len(raw))


# ---- the draws ------------------------------------------------------------------------------------------------------
def step(word: int) -> int:
    return word * 0x41C64E6D + 0x3039 & 0xFFFFFFFF


class Draws:
    """The draws of the one random word.  A computer tries some moves on a copy and puts the word back: then the list goes back too.

    ``instead``: a draw that finds the first word in 0x020111BC takes the second one, as the ROM's run was made to."""

    def __init__(self, instead: dict[int, int], most: int) -> None:
        self.rows: list[tuple[int | None, int]] = []
        self.most = most  # a run that has lost its way must end
        self.place: dict[int, int] = {}
        self.instead = instead

    def note(self, count: int, word: int) -> int:
        if self.rows and word != step(self.rows[-1][1]):
            at = self.place.get(word)
            if at is not None:
                for row in self.rows[at:]:
                    self.place.pop(row[1], None)
                del self.rows[at:]
            else:
                walk, skipped = step(self.rows[-1][1]), []
                while walk != word and len(skipped) < 5000:
                    skipped.append(walk)
                    walk = step(walk)
                if walk != word:
                    raise AssertionError(f"a draw begins with the word 0x{word:08X} that no draw before it leaves")
                for old in skipped:  # drawn without a note, the bound is not known here
                    self.place[old] = len(self.rows)
                    self.rows.append((None, old))
        if len(self.rows) > self.most:
            raise AssertionError(f"draws more than {self.most} times")
        self.place[word] = len(self.rows)
        word = self.instead.get(word, word)
        self.place[word] = len(self.rows)
        self.rows.append((count, word))
        return word

    def text(self) -> str:
        counts = [count for count, _word in self.rows]
        return f"{len(counts)}:{'?' if None in counts else f'{life.bounds(counts):08X}'}"


# ---- the player -----------------------------------------------------------------------------------------------------
def listed_in(detail: dict[str, Any]) -> Any:
    branch = str(detail["branch"])
    if branch in game_loop._COMMAND_LISTS_08019658:
        return detail[game_loop._COMMAND_LISTS_08019658[branch][2]]
    if branch in game_loop._COMMAND_MARKS_080AF768:
        return detail["picker_rows_080af768"]
    return next((detail[key] for key in detail if key.startswith(("picker_rows_", "item_rows_"))), None)


def misnamed(state: Any, detail: dict[str, Any]) -> str:
    """The first row whose name is not that of its officer (0x08008034), city (0x080AA960) or treasure (0x0805F87C).

    The list of the rulers (0x080AFB44) is drawn from the numbers alone."""
    if str(detail["branch"]).endswith("_080afb44"):
        return ""
    for row in listed_in(detail) or ():
        if not isinstance(row, dict) or "name" not in row:
            continue
        for key, name in (("id", commands._gba_officer_cli_name_08008034), ("city", lambda _state, city: commands._gba_city_name_shift_jis_080aa960(city)),
                          ("slot", lambda _state, slot: commands._gba_visit_item_name(slot))):
            if key in row and str(row["name"]).removesuffix(" 配置済") != str(name(state, row[key])):
                return f"the row of {key} {row[key]} has the name {row['name']!r}"
    return ""


def rows_of(detail: dict[str, Any]) -> list[int] | None:
    """The rows of a list by what names them: an officer, a city, a treasure; else their places."""
    listed = listed_in(detail)
    if listed is None:
        return None
    return [row.get("id", row.get("city", row.get("slot", at))) if isinstance(row, dict) else at for at, row in enumerate(listed)]


# The menus whose lines the ROM draws as text (0x080BFF08); those of the others are pictures.
TEXT_MENUS = {
    0x0802B0E6, 0x0802B232, 0x08031DFA, 0x0804D080, 0x0804E52E, 0x0804EA96, 0x08050594, 0x080552E4, 0x08057D02, 0x080582FC, 0x08058582, 0x080588AE,
    0x08059BA2, 0x0805A1FE, 0x080BFEE6,
}


def words_mark(lines: Iterable[Any]) -> str:
    return f"{zlib.crc32(chr(10).join(life.plain(line) for line in lines).encode('utf-16-le')) & 0xFFFF:04X}"


def offer(detail: dict[str, Any]) -> str:
    """What the question offers: ``m4`` a menu of four lines, ``m4/..`` one with these words, ``n0-78`` a number, ``l5/..`` a list of rows,
    ``c21/..`` cells, ``y`` yes or no."""
    branch = str(detail["branch"])
    if branch in game_loop._COMMAND_CONFIRMS_080B00D8 or branch.endswith(("080b00d8", "080b0138", "080a128c")):
        return "y"
    if branch in game_loop._COMMAND_AMOUNTS_080B1064:
        _text, low, high, _attribute = game_loop._COMMAND_AMOUNTS_080B1064[branch]
        return f"n{low}-{detail[high] if isinstance(high, str) else high}"
    for low, high in (("low_080b1064", "high_080b1064"), ("min_080b1064", "max_080b1064")):
        if low in detail and "amount" in branch:  # a detail can still hold the bounds of an earlier question
            return f"n{detail[low]}-{detail[high]}"
    if "cells" in detail:
        cells = sorted(cell if not isinstance(cell, (tuple, list)) else cell[0] + 20 * cell[1] for cell in detail["cells"])
        if detail["stop_addr"] == 0x0804B1D0:
            if len(cells) != 210:
                raise AssertionError(f"the cursor beside a sheet takes {len(cells)} cells of 210")
            cells = sorted(detail["listed_cells"])
        return f"c{len(cells)}/{life.bounds(cells) & 0xFFFF:04X}{'' if detail.get('can_leave', True) else '!'}"
    if branch == "choice_080c6478":  # the commands
        return f"m{len(detail['cli_08019658'])}"
    if branch == "submenu_080c6478":  # the orders of one command
        return f"m@{detail['menu_0806c908']}"
    if branch == "diplomacy_condition_menu_080c6478":
        return f"m{len(detail['condition_rows_080c6478'])}"
    if branch == "city_080190dc":  # the cursor goes over the whole map
        return f"l{len(detail['cli_080190dc'])}"
    if branch in game_loop._COMMAND_MENUS_08019658:
        rows = game_loop._COMMAND_MENUS_08019658[branch][1]
        return f"m{len(detail[rows] if isinstance(rows, str) else rows)}"
    rows = rows_of(detail)
    if rows is not None:
        most = f"+{detail['limit_080af768']}" if "limit_080af768" in detail else ""
        return f"l{len(rows)}/{life.bounds(rows) & 0xFFFF:04X}{most}{'' if detail.get('can_leave', True) else '!'}"
    if "menu_080c6478" in detail:
        shut = tuple(detail.get("closed_080c6478", ()))
        words = "/" + words_mark(detail["menu_080c6478"]) if detail["stop_addr"] in TEXT_MENUS else ""
        return f"m{len(detail['menu_080c6478'])}{words}" + (f"-{len(shut)}" if shut else "")
    return "k"


# the player's loop prints the words of a question under the name that its tables give, and some sentences before them
ASKED_WITH = {branch: row[at] for table, at in (
    (game_loop._COMMAND_LISTS_08019658, 1), (game_loop._COMMAND_MARKS_080AF768, 1), (game_loop._COMMAND_CONFIRMS_080B00D8, 0), (game_loop._COMMAND_AMOUNTS_080B1064, 0),
) for branch, row in table.items()}
SAID_BEFORE = {
    **{branch: row[-1] for table in (game_loop._COMMAND_LISTS_08019658, game_loop._COMMAND_MARKS_080AF768, game_loop._COMMAND_CONFIRMS_080B00D8) for branch, row in table.items()},
    **dict.fromkeys(game_loop._COMMAND_AMOUNTS_080B1064, ("cli_0809af78",)),
    "diplomacy_condition_menu_080c6478": ("cli_0809d8f4", "cli_080a02c0"), "info_city_page_080c6478": ("cli_08091dd8",), "player_city_080afa4c": ("cli_080afa4c",),
}
TITLES = ("cli_080b00d8", "cli_080af800", "cli_080af768", "cli_cell", "cli_080b1064", "cli_080d716c", "cli_0801bbbc", "title_080c6478")


def sentence(detail: dict[str, Any]) -> str:
    """The words above the question that the command line shows; a detail can still hold those of an earlier one."""
    branch = str(detail["branch"])
    if branch in ("choice_080c6478", "submenu_080c6478") or branch in game_loop._COMMAND_MENUS_08019658:
        return ""
    if branch in ASKED_WITH:
        return life.plain(detail[ASKED_WITH[branch]])
    return life.plain(next((detail[key] for key in sorted(TITLES, key=lambda key: key.split("_", 1)[1] not in branch) if detail.get(key)), ""))


def mark(text: str) -> str:
    """Length and CRC-32 (UTF-16) of a sentence without blanks."""
    return f"{len(text)}:{zlib.crc32(text.encode('utf-16-le')):08X}"


BLOW = re.compile(r"(?:(\S+)：)?(?:\S+ )?\S+ が (?:\S+ )?\S+ を攻撃  .*")  # the line of an attack on a unit; without a word before it the usual one


# What the command line prints beside the sentences, without blanks: the pictures, panels and lists that the ROM draws there, by the function that draws them.
# A line beyond ``told`` that is none of these is a sentence that the ROM does not say.
_KIND = r"(?:歩兵|騎兵|弩兵|強弩|連弩|衝車|発石車?)"
_NAME = r"[^\d：]{1,5}"
_UNIT = rf"(?:{_NAME}\([AD]\d+\){_KIND}?|\(\d+,\d+\))"  # the cell stands for the record 0xFFFF, where nobody is
_ARMS = r"弩\d+強弩\d+連弩\d+(?:軍馬\d+)?衝車\d+発石車?\d+"
BESIDE = re.compile("|".join({
    "080375E4": rf"(?:\w\w\w?：)?(?:{_UNIT}が(?:{_UNIT}を|城門を)攻撃)?(?:(?:兵の損失|残りの兵（百人）)(?:{_UNIT}-?\d+)+|城門の(?:損傷|耐久)\d+)",
    "08023354": rf"{_NAME}の戦略",
    "0803D138": r"\d+年\d+月\d+日.{1,5}天候(?:晴|曇|雨|雨雲|豪雨)風(?:無風|[上下左右]{1,2})",
    "0805574C": r"風向き(?:無風|[上下左右]{1,2})|天候(?:晴|曇|雨|雨雲|豪雨)",
    "0806D138": rf"\d+年\d+月(?:{_NAME}(?:/{_NAME})*)?",
    "08041F74": rf"体力(?:{_NAME}\d+/\d+){{2}}|武力(?:{_NAME}\d+){{2}}",
    "080B62BC": rf"{_NAME}軍ＶＳ{_NAME}軍",
    "0804F57C": rf"[１３５]番勝負|決勝戦|(?:{_NAME}：)?[○×▲]?{_NAME}ＶＳ{_NAME}[○×▲]?",
    "0804F958": rf"(?:先鋒|次鋒|中堅|副将|大将|代表){_NAME}",
    "0803D4EC": rf"[攻守](?:{_NAME})?軍大将(?:{_NAME})?兵士\d+兵糧\d+金\d+",
    "080BF948": "退却可能都市",
    "080BD250": rf"{_NAME}軍(?:正規|応援|共同)部隊{_NAME}\D\D兵\d+訓練\d+士気\d+(?:配下.*)?",
    "080B9118": rf"(?:{_NAME}\d+{_KIND})*(?:金\d+兵糧\d+|残り)(?:衝車\d+発石車\d+)?",
    "080B7660": rf"(?:第\d部隊(?:大将|副将)(?:{_NAME}|－－－))+",
    "080C26A0": r"[ｦ-ﾟ]+[^\d：]{1,4}身分.*",
    "080C1FC8": r"[ｦ-ﾟ]+[^\d：]{1,3}君主.*",
    "080C1A04": rf"\(長期戦中\)守軍(?:{_NAME})?対攻軍(?:{_NAME})?大将(?:{_NAME})?対(?:{_NAME})?金\d+対\d+兵糧\d+対\d+武将\d+対\d+兵士\d+対\d+応援\d+対共同\d+",
    "080C5880": r".{1,7}?(?:(?:武力|知力|政治|魅力|統率)＋?\d+)+(?:風変|天変)?|.{1,7}?(?:退却確率上昇|病・ケガの回復)",
    "08075C5C": r"セーブデータシナリオ\d+年\d+月(?:君主|攻城戦|野戦).*レベル(?:通常|上級)",
    "080B550C": rf"(?:要請：{_NAME}|進物|同盟\d+年)/{_NAME}->{_NAME}",
    "0809CB98": rf"(?:条件|返答)：(?:金|兵糧|弩|強弩|連弩|軍馬|衝車|発石車)\d+|(?:条件|返答)：[^\d：]+|{_NAME}との(?:同盟|戦争)",
    "0809D8F4": rf"(?:{_NAME})?金\d+兵糧\d+(?:兵士\d+)?(?:軍馬\d+)?{_ARMS}|金:\d+糧:\d+",
    "08094B10": rf"金\d+(?:武将\d+|兵糧\d+|技術\d+{_ARMS})?|兵士\d+訓練\d+士気\d+|兵糧\d+民忠\d+|人口\d+金\d+兵糧\d+兵士\d+訓練\d+士気\d+民忠\d+",
    "080A1970": r"相場米売\d+米買\d+弩\d+強弩\d+軍馬\d+金\d+兵糧\d+",
    "08091DD8": rf"(?:治水|商業|土地開発|技術)担当:{_NAME}.*度\d+残資金\d+|訓練担当:{_NAME}残り\d+カ月|武器製造担当:{_NAME}製造中|金\d+、\d+カ月掛かります",
}.values()))


class Over(Exception):
    """The months of the line are played, or the next force moves."""


class Player:
    """Gives the recorded answers; every question must be the recorded one."""

    def __init__(self, state: Any, draws: Draws, asked: str) -> None:
        self.state, self.draws, self.rows, self.at, self.menu = state, draws, life.unpack(asked), 0, False
        self.text: list[str] = []
        self.above: set[int] = set()  # the lines right above a question
        self.hand: dict[int, list[str]] = {}
        self.unshown: list[str] = []
        self.before: dict[int, bytes] = {}
        self.aside: list[tuple[int, int]] = []
        self.stands: list[int] = []  # what the memory was at each question
        self.lost = False  # the main loop has come to the end of the game

    def hear(self, detail: dict[str, Any]) -> None:
        """The sentences of a stop in the order of ``game_loop._show_command_lines_080b1540``, then what stands above the question."""
        said = len(self.text)
        self.text += [str(line) for line in (*(detail.get("cli_lines_08062ea0") or ()), *commands._gba_take_month_lines(self.state))]
        self.text += [str(line) for line in detail.get("cli_0809d490") or ()]
        lines = [str(line) for line in detail.get("cli_lines_080b1540") or ()]
        for key in ("cli_080b1540", "cli_08091250", "cli_080a5fe8"):
            if detail.get(key) and str(detail[key]) not in lines:
                lines.append(str(detail[key]))
        self.text += lines
        if detail.get("branch") == "recruit_mode_080c6478":  # 0x0809A752 shows the question as a sentence before the menu
            self.text.append(str(detail["cli_080c6478"]))
        for key in SAID_BEFORE.get(str(detail.get("branch")), ()) if detail.get("stop_addr", 0) or 0 else ():  # behind the answer the detail still holds them
            lines = detail.get(key) or ()
            self.text += [str(line) for line in (lines if isinstance(lines, tuple) else (lines,))]
        # 侍中 is a part of the ROM's text (0x0801EFE4); 0x0806ECF2 draws the adviser's name on the board, not in the sentence
        self.text[said:] = [re.sub("^侍中 .+?：", "侍中：", line) for line in self.text[said:]]

    def row(self, detail: dict[str, Any], moment: bool) -> str:
        """``place.offer.sentence`` and, where the ROM's run noted it, the number of draws before the question."""
        words = sentence(detail)
        return ".".join((f"{detail['stop_addr'] - 0x08000000:X}", offer(detail), f"{zlib.crc32(words.encode('utf-16-le')) & 0xFFFF:04X}" if words else "",
                         *([str(len(self.draws.rows))] if moment else ())))

    def ask(self, detail: dict[str, Any]) -> Any:
        self.stands.append(blocks_sum(self.before, held(self.state), *self.aside))
        self.unshown += panels.unshown(self.state, detail, self.menu)
        self.hear(detail)
        self.above.add(len(self.text) - 1)
        if self.at >= len(self.rows):
            raise AssertionError(f"asks {self.row(detail, True)}, the ROM asks no more")
        wanted, _, answer = self.rows[self.at].partition("=")
        if offer(detail)[0] == "l" and misnamed(self.state, detail):
            raise AssertionError(f"question {self.at + 1}: {misnamed(self.state, detail)}")
        mine = self.row(detail, wanted.count(".") == 3)
        if mine != wanted:
            raise AssertionError(f"question {self.at + 1} is {mine}, the ROM's {wanted}")
        if self.at in self.hand:
            self.sorts(*self.hand[self.at])
        self.at += 1
        given = life.answer_value(answer)
        if detail["branch"] == "month_pick_080af800":  # 0x08065DFC asks once more; a no only opens the list again
            self.text.append(str(detail["picker_rows_080af800"][given]["cli_080b0138"]))
        return given

    def selects(self, keys: str) -> None:
        """The SELECT key in an officer list, ``S3`` for line 3 of its columns; the other keys only turn pages."""
        for key in keys.split():
            if key[0] == "S" and key != "S":
                commands.gba_list_sort_080aec0c(self.state, int(key[1:]))

    def sorts(self, keys: str, order: str) -> None:
        """After these keys the officers stand as in the ROM."""
        self.selects(keys)
        if order_mark(self.state) != order:
            raise AssertionError(f"question {self.at + 1}: the order of the list is {order_mark(self.state)}, in the ROM {order}")

    def console(self, detail: dict[str, Any]) -> Any:
        self.menu = False
        given, branch = self.ask(detail), str(detail["branch"])
        if branch not in life.BY_FIELD:
            return given
        setattr(self.state, life.ANSWERS[branch], given)
        return 1

    def play(self, detail: dict[str, Any], resume: Callable[..., dict[str, Any]]) -> Any:
        """The stops of the main loop are questions, until it runs through or the game is over."""
        while (detail.get("stop_addr", 0) or 0) != 0:
            if str(detail.get("branch")) == "redraw_0807f47e":
                self.lost = True
                break
            self.menu = True
            setattr(self.state, life.ANSWERS[str(detail["branch"])], self.ask(detail))
            detail = resume(self.state, detail)
        self.hear(detail)
        return detail


def order_mark(state: Any) -> str:
    """The officers of the open list as they stand on the screen."""
    listed = state.gba_officer_list_080af594
    return f"{life.bounds(listed['officers'][row] for row in listed['order']) & 0xFFFF:04X}"


# ---- the functions ---------------------------------------------------------------------------------------------------
def went(detail: Any) -> Any:
    """The dict of a helper that must have come to its end."""
    if isinstance(detail, dict) and (detail.get("stop_addr", 0) or 0) != 0:
        raise AssertionError(f"stops at 0x{int(detail['stop_addr']):08X}, {detail.get('branch')}")
    return detail


def number(got: Any) -> int | None:
    """The number in the usual results of helpers: n, (n, stop)."""
    if isinstance(got, tuple):
        if isinstance(got[1], dict) and "stop_addr" not in got[1]:
            return int(got[0])
        if got[1] is not None and not isinstance(got[1], int):
            raise AssertionError(f"stops: {got}")
        got = got[0]
    return None if got is None else got


def ok(function: Callable[..., Any]) -> Callable[..., int | None]:
    """A helper that must come to its end; the number it gives back, if it is one."""
    def called(state: Any, *args: Any) -> int | None:
        got = function(state, *args)
        if isinstance(got, dict) and "stop_addr" in got:
            went(got)
        return int(got) if isinstance(got, int) else None
    return called


def num(function: Callable[..., Any]) -> Callable[..., int | None]:
    return lambda state, *args: number(function(state, *args))


def told(function: Callable[..., Any]) -> Callable[..., None]:
    """A helper that hands its sentence to the caller, who shows it."""
    def called(state: Any, *args: Any) -> None:
        detail = went(function(state, *args))
        commands._gba_keep_lines(state, dict.fromkeys(str(detail[key]) for key in ("cli_080b1540", "cli_080a5fe8", "cli_080a7e38") if detail and detail.get(key)))
    return called


def signed(function: Callable[[int, int], int]) -> Callable[..., int]:
    """The compiler's division on two words with a sign."""
    return lambda _state, one, two: function(*(word - (1 << 32) if word >> 31 else word for word in (one, two)))


def unsigned(function: Callable[[int, int], int]) -> Callable[..., int]:
    return lambda _state, one, two: function(one, two)


def _tribe_answer_080a5fe8(state: Any, city: int, officer: int, sage: int) -> int:
    got, detail = commands._gba_visit_apply_080a5fe8(state, city, officer, sage)
    told(lambda _state: detail)(state)
    return got


def _force_count_08062260(state: Any, mask: int, force: int) -> int:
    """The runtime counts the list 0x0806212C, which asks the same 0x0806202C of every other ruler."""
    return len(commands._gba_diplomacy_forces_0806212c(state, mask, force))


def _food_question_0801af30(state: Any, form: int, *_limits: int) -> None:
    commands._gba_keep_lines(state, [commands._gba_diplomacy_amount_prompt_0801ad30(4, form)])


def _asked_080a095c(state: Any, asked: int, asking: int, envoy: int) -> Any:
    work = commands._gba_diplomacy_scratch_bytes(state)  # 0x0200EA94; +8 the envoy, whom the ROM reads there
    work[8:10] = envoy.to_bytes(2, "little")
    state.gba_diplomacy_scratch_0200ea94_raw = bytes(work)
    return commands.gba_auto_diplomacy_result_precheck_c_mode3_080a095c(state, asked, asking)


def _calculated_0807f1ec(state: Any) -> None:
    commands._gba_auto_battle_080726bc(state)
    commands._gba_after_battle_0808db50(state)


def _closing_words_0807a4ac(state: Any, ruler: int) -> None:
    for message in commands._gba_epilogues_0807a4ac(state, ruler):
        commands._gba_keep_lines(state, (commands._gba_visit_say_0807732c(state, message, []),))
        went(commands._gba_delay_0807f6fc(state, 0x50))


def _loyalty_0801ec00(state: Any, one: int, two: int) -> None:
    state.gba_half_0200eb10, state.gba_half_0200eb12 = one, two
    went(commands._gba_search_loyalty_0801ec00(state))


def _thanked_0808d6b8(state: Any, units: int, *promised: int) -> None:
    state.gba_byte_0201c1fc, state.gba_byte_0201c1fd, state.gba_byte_0201c1fe, state.gba_byte_0201c1ff = promised
    commands._gba_ally_thanked_0808d6b8(state, units)


def _won_0809aca0(state: Any, old: int, officer: int, new: int) -> None:
    lines: list[str] = []
    tail = commands._gba_recruit_tail_0809aca0(state, old, officer, new, lines)
    commands._gba_keep_lines(state, lines)
    if tail:
        commands._gba_delegate_08096488(state, old)


def _found_0801d70c(state: Any, city: int, officer: int) -> int:
    return commands._gba_search_month_result_0801d70c(state, city, officer) or 0


def _new_skills_080810e0(state: Any, ruler: int, name: str) -> int:
    form = registered_officers._Form(state)
    form.profile[0:9] = bytes.fromhex(name).ljust(9, b"\0")  # 0x0201BDD0
    return registered_officers._skills_080810e0(form, bool(ruler))


def _packet_080971f4(state: Any, _packet: int, *args: int) -> None:
    built = bytearray(commands.gba_war_packet_build_080971f4(state, *args))
    for place in (0x03, 0x27):  # not written
        built[place] = state.gba_war_packet_020220e8_raw[place]
    state.gba_war_packet_020220e8_raw = bytes(built)


def _no_new_skill(skill: int | None) -> int:
    return 0xFF if skill is None else skill


def _window_080c8a94(state: Any, _window: int, city: int) -> None:
    went(commands._gba_mark_work_080c8a94(state, city))


def _columns_080adb90(_state: Any, mask: int) -> int:
    return len(commands._gba_list_columns_080adc04(mask - (1 << 32) if mask >> 31 else mask))


def _calls() -> dict[int, tuple[Callable[..., Any], ...]]:
    c = commands
    force_now = lambda s: int(s.gba_strategic_com_current_force_byte_0201069c)  # noqa: E731
    table: dict[int, Any] = {
        # the computer's rules
        0x0800A574: num(c._gba_free_officer_0800a574),
        0x0800A7D0: num(lambda s, mask, city, kind, able, _out: c._gba_city_selector_candidates_0800a7d0(s, mask, city, kind, able, 0)),
        0x0800ADE8: ok(c._gba_release_captive_0800ade8),
        0x0800B768: c._gba_class_order_0800b768,
        0x0800B8D8: num(c._gba_officer_rank_score_0800b8d8),
        0x0800C244: num(c._gba_mole_chance_0800c244),
        0x0800C4CC: ok(c._gba_mole_call_0800c4cc),
        0x0800C50C: c._gba_wavering_0800c50c,
        0x0800C7F4: c._gba_estranged_0800c7f4,
        0x0800C8C8: ok(c._gba_estrange_call_0800c8c8),
        0x0800C9C4: ok(c._gba_rumor_call_0800c9c4),
        0x0800CA64: ok(c._gba_arson_call_0800ca64),
        0x0800CC40: c._gba_free_tribe_0800cc40,
        0x0800CD7C: ok(c._gba_tribe_call_0800cd7c),
        0x0800CF40: ok(c._gba_gift_0800cf40),
        0x0800D130: ok(c._gba_alliance_0800d130),
        0x0800DEB0: c.gba_city_report_shared_gate_core_0800deb0,
        0x0800E828: c.gba_city_report_value_internal_a_0800e828,
        0x0800EA60: c.gba_city_report_value_internal_b_0800ea60,
        0x0800FC0C: ok(c._gba_city_category_0800fc0c),
        0x0800FF0C: ok(c._gba_planner_0800ff0c),
        0x080108DC: ok(c._gba_recruit_helper_080108dc),
        0x08010BA4: ok(c._gba_recruit_abroad_08010ba4),
        0x08010D40: num(c._gba_item_picker_08010d40),
        0x08010ED8: num(c._gba_item_target_08010ed8),
        0x08011838: ok(c._gba_prisoner_return_08011838),
        0x08011ECC: c.gba_strategic_move_packet_setup_08011ecc,
        0x080145A0: ok(c._gba_joint_call_080145a0),
        0x08014880: lambda s, _owner, city, near: c._gba_ally_called_08014880(s, city, (near,)),
        0x080149C4: c._gba_partner_army_080149c4,
        0x08014B6C: c._gba_ally_would_help_08014b6c,
        0x08014EC8: c._gba_launch_08014ec8,
        0x08015360: num(c._gba_relief_score_08015360),
        0x08015E20: ok(c._gba_profile_prefix_08015e20),
        0x080164D8: num(c._gba_gold_target_080164d8),
        0x08016694: num(c._gba_food_target_08016694),
        0x08016DF4: c._gba_grain_sale_08016df4,
        0x08017AC4: ok(lambda s, city, count, _list: c._gba_sanzoku_task_08017ac4(s, city, count)),
        0x08018798: ok(c._gba_city_planner_08018798),
        0x0801AF30: _food_question_0801af30,
        0x080D058C: c.gba_city_selector_count_wrapper_080d058c,
        # the compiler's divisions; every copy
        0x080A3E64: c._gba_spread_rumor_080a3e64,
        0x080971F4: _packet_080971f4,
        0x080B7068: army_editor._is_ready_080b7068,
        0x080CBB6C: tuple(map(signed, (c.gba_signed_quotient_080cbb6c,))),
        0x080CBEE0: signed(c._gba_signed_remainder_080cbee0),
        0x080CBFB0: tuple(map(unsigned, (c._gba_unsigned_floor_quotient, c._gba_udiv_080cbfb0))),
        0x080CC028: unsigned(c.gba_unsigned_remainder_080cc028),
        # rulers without a city, moles, answers of other rulers
        0x08051B80: lambda s: bool(roving.march_08051b80(s)),
        0x08051E00: ok(roving.asks_aid_08051e00),
        0x08051ED4: lambda s: bool(roving.begs_08051ed4(s)),
        0x080517A0: ok(roving.caught_080517a0),
        0x08074A48: ok(c._gba_wander_apply_08074a48),
        0x0809B494: roving.won_over_0809b494,
        0x0809F7F4: ok(c._gba_force_clear_targets_0809f7f4),
        0x080A095C: _asked_080a095c,
        # the calendar: tasks, markets, disasters, deaths, scenes
        0x0800A2F0: ok(c._gba_remove_officer_0800a2f0),
        0x0801C6A4: num(c._gba_info_task_months_0801c6a4),
        0x0801C754: ok(c._gba_task_clear_0801c754),
        0x0801C7B0: num(c._gba_task_month_dec_0801c7b0),
        0x0801CCF8: num(lambda s, city, choice, man: c._gba_manufacture_unit_cost_0801ccf8(s, city, choice, man)),
        0x0801CE9C: num(c._gba_manufacture_months_0801ce9c),
        0x0801D444: num(c._gba_search_item_0801d444),
        0x0801D70C: _found_0801d70c,
        0x0801DF00: ok(c._gba_city_monthly_0801df00),
        0x0801E1E0: battle_opening._barred_from_traps_0801e1e0,
        0x0801E5E4: num(c._gba_preselect_second_0801e5e4),
        0x0801EC00: _loyalty_0801ec00,
        0x0801EF64: ok(c._gba_skill_growth_0801ef64),
        0x080506B4: battle_ending._last_fight_080506b4,
        0x08050A18: lambda s, dies: bool(roving.hurt_08050a18(s, dies)),
        0x08050BE4: ok(roving.bandit_chief_08050be4),
        0x08050F84: lambda s: bool(roving.road_event_08050f84(s)),
        0x080512F8: lambda s, man: bool(roving.changes_side_080512f8(s, man)),
        0x080518F8: lambda s, man, city: bool(roving.guards_080518f8(s, man, city)),
        0x08051CC0: lambda s: bool(roving.recruits_08051cc0(s)),
        0x0805213C: lambda s: bool(roving.settles_0805213c(s)),
        0x08052220: lambda s: bool(roving.hears_08052220(s)),
        0x08052618: ok(roving.month_08052618),
        0x08060B68: ok(c._gba_add_relation_08060b68),
        0x08061170: num(c.gba_force_resource_a_08061170),
        0x08061704: c._gba_force_officers_08061704,
        0x0806180C: c.gba_force_summary_city_count_0806180c,
        0x08061A08: c.gba_force_composite_summary_08061a08,
        0x08061A74: c._gba_sum_add_08061a74,
        0x08061ADC: c._gba_sum_sub_08061adc,
        0x08061CCC: lambda s, force: {"": 0x081E1B10}[c._gba_force_name_08061ccc(s, force)],
        0x08061DA0: c.gba_force_alliance_term_08061da0,
        0x08061E00: c.gba_force_alliance_formal_08061e00,
        0x08061F64: ok(c._gba_set_alliance_08061f64),
        0x0806202C: num(c._gba_is_diplomacy_partner_0806202c),
        0x08062260: _force_count_08062260,
        0x08062BE8: c.gba_force_relation_score_08062be8,
        0x0806320C: ok(c._gba_city_fill_0806320c),
        0x08063CF0: ok(c._gba_month_cities_08063cf0),
        0x08063FF4: ok(c._gba_city_roster_08063ff4),
        0x08064774: ok(c._gba_officer_pass_08064774),
        0x08064AE4: ok(c._gba_relations_08064ae4),
        0x08064D34: ok(c._gba_force_timers_08064cd4),
        0x08064E80: ok(c._gba_healing_books_08064e80),
        0x0806632C: ok(c._gba_deaths_0806632c),
        0x08066C54: ok(c._gba_independence_08066c54),
        0x080675AC: ok(c._gba_defection_080675ac),
        0x08067D28: ok(c._gba_illness_08067d28),
        0x08067D98: ok(c._gba_epidemic_clear_08067d98),
        0x080687FC: ok(c._gba_locust_080687fc),
        0x08069000: ok(c._gba_bumper_harvest_08069000),
        0x080691B0: ok(c._gba_poor_harvest_080691b0),
        0x080695C8: ok(c._gba_volunteers_080695c8),
        0x08069644: ok(c._gba_autumn_food_08069644),
        0x08069A9C: ok(c._gba_month_event_08069a9c),
        0x08069AF4: ok(c._gba_january_scan_08069af4),
        0x0806AA30: ok(c._gba_january_0806aa30),
        0x0807104C: lambda _s, *args: c.gba_mul_div_floor_0807104c(*args),
        0x080710D8: lambda _s, *args: c._gba_interp_080710d8(*args),
        0x08071278: lambda _s, *args: c._gba_banner_ratio_08071278(*args),
        0x080713A8: lambda _s, *args: c._gba_masked_value_080713a8(*args),
        0x08072EF8: ok(c._gba_rewrite_office_cache_08072ef8),
        0x08072FB8: num(c._gba_best_office_08072fb8),
        0x0807A4AC: _closing_words_0807a4ac,
        0x0807EFDC: ok(month_events.special_events),
        0x0809A398: num(c._gba_hard_fail_0809a398),
        0x0809A560: num(c._gba_recruit_resolve_0809a560),
        0x0809ACA0: _won_0809aca0,
        0x0807DDE4: month_events._emperor_near_0807dde4,
        0x08074588: lambda s, officer, slot, force: went(c._gba_confiscate_core_08074588(s, officer, slot, force))["result_08074588"],
        0x0807F0E4: lambda s: c._gba_city_mark_0807f0e4(s, int.from_bytes(bytes(s.gba_global_02013500_raw)[:4], "little")),
        0x0808C2C4: num(c._gba_prisoner_fate_0808c2c4),
        0x0808D6B8: _thanked_0808d6b8,
        0x08018F74: ok(system_menu.takeover_08018f74),
        # events, offices and pages of the map
        0x080063C8: ok(c._gba_tribe_invades_080063c8),
        0x08008FA4: ok(c._gba_month_of_service_08008fa4),
        0x08009590: c._gba_find_role_08009590,
        0x08009640: ok(c._gba_leave_city_08009640),
        0x080097AC: ok(c._gba_leave_posts_080097ac),
        0x0801ED4C: ok(c._gba_learn_ability_0801ed4c),
        0x0806A144: ok(c._gba_randomize_0806a144),
        0x0806A1E8: ok(c._gba_registered_grown_0806a1e8),
        0x0808F630: ok(c._gba_council_0808f630),
        0x080A32FC: num(c._gba_scheme_support_080a32fc),
        0x080A5FE8: _tribe_answer_080a5fe8,
        0x080A76F0: num(lambda s, city, _out: c._gba_advice_fallback_080a76f0(s, city, [0xFF])),
        0x080A77CC: num(lambda s, city, _out: c._gba_advice_fallback_080a77cc(s, city, [0xFF])),
        0x080A7B88: num(lambda s, city, _out: c._gba_advice_fallback_080a7b88(s, city, [0xFF])),
        0x080A7C3C: num(lambda s, city, _out: c._gba_advice_fallback_080a7c3c(s, city, [0xFF])),
        0x080A7C80: num(lambda s, city, _out: c._gba_advice_fallback_080a7c80(s, city, [0xFF])),
        0x080A7534: num(c._gba_advice_validator_080a7534),
        0x080A7CF4: num(lambda s, _out: c._gba_advice_fallback_080a7cf4(s, s.gba_strategic_com_current_city_byte_020101b8, [0xFF])),
        0x080A80E4: lambda s: ok(c._gba_advice_command_080a80e4)(s) or 0,
        0x080A9FDC: ok(c._gba_set_policy_officer_080a9fdc),
        0x080AB0DC: ok(c._gba_clear_neighbor_flags_080ab0dc),
        0x080AB1AC: c._gba_clear_force_flags_080ab1ac,
        0x080AB754: num(c.gba_city_report_metric_d_080ab754),
        0x080ABD14: num(c.gba_city_representative_officer_080abd14),
        0x080ACD28: told(lambda s, _city: c._gba_home_city_080acd28(s)),
        0x080ACF70: told(lambda s, _city: c._gba_next_city_080acf70(s)),
        0x080C0F04: ok(c._gba_set_city_view_080c0f04),
        0x080C152C: ok(c._gba_selector_row_080c152c),
        # treasures, the council, the march and the end of a battle
        0x0805D044: ok(c._gba_member_leads_0805d044),
        0x0805FA44: ok(lambda s, _man, item: c._gba_item_transfer_0805faf8(s, item, NONE)),  # the only way the runtime takes one item away
        0x0805FAA0: ok(lambda s, man: c._gba_hand_over_items_0805fb58(s, man, NONE)),
        0x0805FBB8: lambda s, man, _out, mark: len(c.gba_item_candidate_slots_0805fbb8(s, man, mark)),
        0x0805FC84: lambda _s, slot: c._gba_visit_item_kind_0805fc84(slot),
        0x0805FF2C: c.gba_officer_item_effect_scan_0805ff2c,
        0x0805FFD0: lambda _s, slot, stat: c._gba_item_effect_0805ffd0(slot, stat),
        0x0807F1A4: battle_scene.battle_0807f1a4,
        0x0807A4E4: ok(c._gba_unified_0807a4e4),
        0x080A1854: _policy_080a1854,
        0x0807F1EC: _calculated_0807f1ec,
        0x0808DB50: c._gba_after_battle_0808db50,
        0x0808DD44: lambda s, city, alliance: c._gba_council_proposer_0808dd44(s, city, bool(alliance)),
        0x080932F0: ok(lambda s, force, _owner, _source, target: c._gba_relief_notice_080932f0(s, force, target)),
        0x080934EC: war_command.advice_gate_080934ec,
        0x08093C08: war_command.war_command_08093c08,
        0x08097C34: c._gba_partner_answer_08097c34,
        0x08097EA0: c.gba_war_attack_notice_08097ea0,
        0x08098428: c._gba_com_reinforcement_notice_08098428,
        0x08098880: c._gba_player_defends_08098880,
        0x08098B84: c._gba_may_conscript_08098b84,
        0x08098CD0: c._gba_may_train_08098cd0,
        0x08098D68: c._gba_may_manufacture_08098d68,
        # schemes, a new officer, a new ruler's city, the columns of a list, the typhoon
        0x08068B30: ok(c._gba_typhoon_08068b30),
        0x08080E4C: lambda state, ruler, skills: _no_new_skill(None if ruler else registered_officers._some_skill(state, skills, 0x0F, 0, 4, 4)),
        0x08080EE0: lambda state, _ruler, skills: _no_new_skill(registered_officers._some_skill(state, skills, 0x1F0, 4, 5, 5)),
        0x08080F74: lambda state, _ruler, skills: _no_new_skill(registered_officers._some_skill(state, skills, 0xF000, 9, 4, 4)),
        0x08081008: lambda state, ruler, skills: _no_new_skill(registered_officers._high_skill_08081008(state, bool(ruler), skills)),
        0x080810E0: _new_skills_080810e0,
        0x08088CA8: ok(new_game._furnish_city_08088ca8),
        0x080A2C84: ok(c._gba_scheme_reply_080a2c84),
        0x080A59C0: num(schemes.scheme_command_080a59c0),
        0x080ADB90: _columns_080adb90,
        0x080C8A94: _window_080c8a94,
    }
    return {entry: function if isinstance(function, tuple) else (function,) for entry, function in table.items()}


def _stone_08053e04(state: Any, officer: int, *ways: int) -> bool:
    """The ways of a stone are written to 0x0200FD90; ``ways`` are the ROM's six bytes."""
    found, mine = battle_orders.stone_cells_08053e04(state, officer), [0] * 6
    for direction, way in found.values():
        mine[direction - 1] = way
    if mine != list(ways):
        raise AssertionError(f"the ways of the stone are {mine}, in the ROM {list(ways)}")
    return bool(found)


def _policy_080a1854(state: Any, _row: int) -> int:
    """The order that asks for a city first; without one it ends with a sentence."""
    detail = went(commands._gba_domestic_command_080a1854(state))
    commands._gba_keep_lines(state, [str(detail["cli_080b1540"])] if detail.get("cli_080b1540") else [])
    return detail["result_080a1854"]


def _calls_in_battle() -> dict[int, Callable[..., Any]]:
    contact, ending, loop, opening, orders, player, units = battle_contact, battle_ending, battle_loop, battle_opening, battle_orders, battle_player, battle_units
    return {
        0x080259EC: lambda s, x, y, way, left: loop.step_away_080259ec(s, s.battle.current_selected_officer_id, x, y, way, left),
        0x08028CF0: lambda s, one, other: contact.gba_battle_attack_apply_normal(s, one, other),
        0x08028DC8: contact._whom_it_wounds_08028dc8,
        0x0802A8F0: contact.gba_battle_apply_fire_arrow,
        0x0802B3B8: orders.duel_0802b3b8,
        0x0802B620: contact.gba_battle_apply_catapult_bombard,
        0x0802F544: contact._pit_wound_0802f544,
        0x0803090C: player.move_0803090c,
        0x08031B1C: orders._defects_08031b1c,
        0x08031CA8: orders.persuade_08031ca8,
        0x08031D80: orders._talks_to_08031d80,
        0x080323C4: orders.repair_gate_080323c4,
        0x08032A54: orders.insult_08032a54,
        0x08032EF0: player.own_menu_08032ef0,
        0x08034CF8: loop.gba_battle_everyturn_08034cf8,
        0x08034D8C: loop.gba_battle_everyturn2_round_tail_08034d8c,
        0x08046C14: contact.gba_battle_duel_resolve_08046c14,
        0x08046C5C: contact.gba_battle_duel_resolve_08046c5c,
        0x0804822C: opening.deploy_side_0804822c,
        0x08048898: opening.pits_08048898,
        0x08048BC4: opening.brushwood_08048bc4,
        0x0804900C: opening.search_0804900c,
        0x0804A0C4: opening.regroup_0804a0c4,
        0x0804B338: player.information_0804b338,
        0x0804B554: player.delegate_0804b554,
        0x0804B614: player.show_traps_0804b614,
        0x0804BAC4: opening.sortie_0804bac4,
        0x0804BC54: player.occupied_cell_0804bc54,
        0x0804BD8C: player.unit_orders_0804bd8c,
        0x0804C818: loop.mode_acts_0804c818,
        0x0804CD3C: loop.gba_battle_hcom_turn_order_loop_0804cd3c,
        0x0804CEB4: ending.result_line_0804ceb4,
        0x0804EAB8: ending._soldiers_decide_0804eab8,
        0x0804EC48: ending._fights_0804ec48,
        0x0804FBF4: ending._tournament_0804fbf4,
        0x0804FE00: ending._helpers_decide_0804fe00,
        0x08053094: orders.confuse_08053094,
        0x08053610: orders.friendly_fire_08053610,
        0x08053E04: _stone_08053e04,
        0x080291E0: contact.gba_battle_assault_wound_apply_shell,
        0x08030F44: lambda s, x, y: loop.walks_08030f44(s, s.battle.current_selected_officer_id, x, y),
        0x0804BAC4: opening.sortie_0804bac4,
        0x080506E4: ending.gate_broken_080506e4,
        0x080549A0: orders.rockfall_080549a0,
        0x08054F10: orders.set_fire_08054f10,
        0x08055464: orders.change_weather_08055464,
        0x08055798: orders.change_wind_08055798,
        0x08055B3C: orders.chain_08055b3c,
        0x080562D4: orders.thunder_080562d4,
        0x08056858: orders.false_report_08056858,
        0x08056E5C: orders.stratagem_08056e5c,
        0x08057130: ending._food_into_the_city_08057130,
        0x0805746C: ending._flee_0805746c,
        0x0805899C: ending._some_residents_0805899c,
        0x08058BAC: ending.city_given_up_08058bac,
        0x08058EE8: ending.retreat_08058ee8,
        0x080594F0: ending._surrenders_080594f0,
        0x08059654: ending._surrender_08059654,
        0x08059960: ending._takes_the_city_08059960,
        0x0805A528: ending.negotiate_0805a528,
        0x0805E788: units.taken_0805e788,
        0x0805F198: units.killed_0805f198,
    }


# ---- pages, lists, numbers and texts ---------------------------------------------------------------------------------
# A page gives the texts that the ROM's writers put on the screen, in their order; a line holds one mark for all of them.
_SIGNS = {"[": "年", "_\\": "カ月", "－": "-", "−": "-"}  # pictures of the words for year and month; two signs for minus


def bare(text: Any) -> str:
    text = re.sub(r"\x1b?C\d|[\s\u3000]", "", str(text))
    for sign, word in _SIGNS.items():
        text = text.replace(sign, word)
    return text


def _game(state: Any) -> Any:
    game = game_loop.SangokushiGame()
    game.state = state
    return game


def _cells(line: str, count: int) -> list[str]:
    """The cells of a printed row; a city without a governor has one less."""
    cells = [bare(cell) for cell in re.split(r" {2,}", line.strip())]
    if len(cells) == count - 1 == 15:
        cells.insert(1, "")
    if len(cells) != count:
        raise AssertionError(f"{len(cells)} cells of {count}: {line}")
    return cells


def _officers_080ad67c(state: Any, *men: int) -> list[str]:
    state.gba_officer_list_080af594 = {"columns": tuple(range(13))}
    _head, lines = _game(state)._officer_table_080af594([{"id": man, "name": commands._gba_officer_cli_name_08008034(state, man)} for man in men])
    return ["|".join(_cells(line, 14)) for line in lines]


def _rulers_080c2ec0(state: Any, *forces: int) -> list[str]:
    rows = [{"id": force, "name": commands._gba_officer_cli_name_08008034(state, commands.gba_force_valid_word_080609b0(state, force))} for force in forces]
    _head, lines = _game(state)._ruler_table_080c33c8(rows)
    return ["|".join(bare(cell) for cell in re.split(r" {2,}", line.strip())) for line in lines]


_COLUMNS = ("都市", "太守", "金", "兵糧", "人口", "開発", "治水", "商業", "技術", "兵士", "訓練", "士気", "武将", "捕虜", "民忠", "在野")  # as 0x081F951C orders them


def _cities_080c3de0(state: Any, *cities: int) -> list[str]:
    head, lines = _game(state)._city_table_080c3de0([{"city": city, "name": commands._gba_city_name_shift_jis_080aa960(city)} for city in cities])
    names = [bare(name) for name in re.split(r" {2,}", head.strip())]
    return ["|".join(dict(zip(names, _cells(line, len(names))))[name] for name in _COLUMNS) for line in lines]


def _city_page_080c1ac8(state: Any, city: int, known: int, page: int) -> list[str]:
    payload = commands._gba_info_cityinfo_payload_080c1ac8(state, city, known, page)
    lines = payload["cli_080c1fc8"].split("\n")
    out = [payload["city_type_080aa990"], payload["city_name_080aa960"], *lines[0].split("委任")[1:]]
    if payload["owner_080a8960"] == 0xFF:
        out.append(lines[1])
    else:
        ruler, sage = re.fullmatch(r"君主 (.*?)  軍師 (.*)", lines[1]).groups()
        governor, chief = re.fullmatch(r"太守 (.*?)  侍中 (.*)", lines[2]).groups()
        out += [ruler, governor, sage, chief]
        if page == 0:
            out += re.fullmatch(r"敵対 (.*?)  同盟 (.*)", lines[-1]).groups()
    words = [bare(text) for text in (*out, *(one["value"] for one in payload["fields_080c1ac8"]))]
    return words if page else ["".join(words)]


_LABELS = ("所在", "身分", "健康", "行動", "内政", "年齢", "統率", "政治", "忠誠", "武力", "魅力", "知力", "体力", "仕官")  # in the order of the ROM


def _dossier_080c26a0(state: Any, man: int, view: int, battle: int, page: int) -> list[str]:
    """The two names, the values in the order in which the ROM writes them, then the skills one by one."""
    payload = commands._gba_info_dossier_payload_080c26a0(state, man, page, view, battle)
    skills = ["有" if one["have_08008c3c"] else "無" for one in payload["skills_080c24d8"]] if page else []
    lines = payload["cli_080c2b40"].split("\n")
    names, *parts = re.split(f"(?:^|  |\n)({'|'.join(_LABELS)}) ", "\n".join(lines[:len(lines) - len(skills) // 6]))
    values = dict(zip(parts[::2], parts[1::2], strict=True))
    return ["".join([bare(names), *(bare(values[label]) for label in _LABELS if label in values)]), *skills]


def _panel_080c89ec(state: Any, city: int, page: int) -> list[str]:
    if commands._gba_city_blocked_080aa790(state, city):
        out: list[str] = []
        for line in str(commands._gba_blocked_panel_080c87f0(state, city)["cli_080c87f0"]).split("\n")[1:]:
            out += re.fullmatch(r"[守攻] (\S*)軍  大将 (\S*)  金 (\d+)  兵士 (\d+)  兵糧 (\d+)  (?:応援|共同) (\d+)", line).groups()
        return out
    detail = commands._gba_city_page_080c84d4(state, city, page)
    rows = {1: "cli_080c7e88", 2: "cli_080c7f68", 3: "cli_080c800c"}.get(page)
    names = ("gold_080a8564", "food_080a8644", "gold_in_080ab3d4", "gold_out_080ab640", "food_in_080ab540", "food_out_080ab754")
    numbers = [one for one in detail[rows] if isinstance(one, int)] if rows else [detail[name] for name in names]
    return [*map(bare, detail["cli_080c7dc4"]), *map(str, numbers)]


def _war_page_080c181c(state: Any, city: int) -> list[str]:
    page = re.sub(r"守 (.*?軍 対 )攻 ", r"\1", commands._gba_info_war_page_080c181c(state, city), count=1)  # the ROM shows left and right
    text = "".join(page.split()).replace("対", "")
    for word in ("大将", "兵糧", "武将", "兵士", "金"):
        text = text.replace(word, "", 1)
    return [re.sub(r"\d", "", text), re.sub(r"\D", "", text)]


def _banner_080c81cc(state: Any, city: int) -> list[str]:
    month, *sign, name = game_loop._banner_080c81cc(state, city).split("  ")
    return [" ".join(re.findall(r"\d+", month)), name, bare("".join(sign))]


def _event_080c5504(state: Any, event: int, _flag: int) -> list[str]:
    page = commands._gba_info_event_overlay_080c5174(state, event + 1)
    return [bare(page["name_081f9638"]), " ".join(str(row["city"]) for row in page["marked_cities_080c5174"])]


def _turning(state: Any, what: str, who: int, view: int, keys: list[int]) -> list[str]:
    """0x080C2B40 and 0x080C1FC8: the pages one after the other while the keys are pressed, and what the page gives back."""
    attribute, name = {"officer": ("gba_info_dossier_choice_080010cc", "080c2b40"), "city": ("gba_info_cityinfo_choice_080010cc", "080c1fc8")}[what]

    def page() -> Any:
        return commands._gba_info_dossier_080c2b40(state, who, view) if what == "officer" else commands._gba_info_cityinfo_080c1fc8(state, who)
    shown = page()
    pages, got = [shown["page_" + name]], None
    for key in keys:
        if key & 0x300 and view == 5:
            setattr(state, attribute, 2)
        elif key & 3:
            setattr(state, attribute, key - 1)
        else:
            continue
        shown = page()
        if key & 3:
            got = shown["result_" + name]
        else:
            pages.append(shown["page_" + name])
    return [f"{pages} -> {got}"]


def _message_080771f0(state: Any, message: int, people: list[int], cities: list[int]) -> list[str]:
    state.gba_format_city_block_02013384_raw = bytes(cities)
    commands._gba_message_arg_store_0807720c(state, list(people))
    got = commands._gba_message_bytes_080771f0(state, message)
    return [got.split(b"\0", 1)[0].hex()]


def _digits_0806aa88(state: Any, value: int) -> list[str]:
    """A message that is only the number 0x02010BD6: the bytes ``02 1F``."""
    class Text(commands._GbaWarConfirmCursor):
        def __init__(self, _message: int) -> None:
            self.bank, self.pos = b"\x02\x1f\x05\x05\x05", 0

    kept, state.gba_half_02010bd6 = state.gba_half_02010bd6, value
    with instead((commands, "_GbaWarConfirmCursor", Text)):
        digits = commands._gba_message_bytes_080771f0(state, 0).split(b"\0", 1)[0].decode("ascii")
    state.gba_half_02010bd6 = kept  # the ROM has the value in a register
    return [digits]


def _answered(answer: Any, ask: Callable[[], Any]) -> Any:
    with commands.gba_player_console(lambda _detail: answer):
        return ask()


class _Again(Exception):
    """The command line asks the same question once more."""


def _typed(state: Any, words: Iterable[Any], ask: Callable[[Any], int]) -> str:
    """What the command line gives back for each word that is typed; ``-``: it is refused."""
    out = []
    for word in words:
        left, game = [str(word)], _game(state)

        def typed(_prompt: str = "") -> str:
            if not left:
                raise _Again
            return left.pop()
        with instead((builtins, "input", typed)), contextlib.redirect_stdout(io.StringIO()), commands.gba_player_console(game._answer_player_question):
            try:
                got = str(int(ask(game)))
            except _Again:
                got = "-"
        if left:
            raise AssertionError(f"nobody asks for {word}")
        out.append(f"{word}:{got}")
    return " ".join(out)


def numbers_tried(low: int, high: int) -> list[int]:
    """The numbers round both limits, the last of the box and the first that is too long, and what ``0x080B0768`` brings round the halfword."""
    longer = 10 ** len(str(high))
    tried = {0, longer - 1, longer, *(limit + step + turn for limit in (low, high) for step in (-1, 0, 1) for turn in (0, 0x10000))}
    return sorted(number for number in tried if number >= (low > 0))  # 0 leads back where it is not a number of the question


def _typed_amount(state: Any, low: int, high: int) -> str:
    def ask(_game: Any = None) -> int:
        return commands._gba_player_amount_080b1064("", low, high, 0x080B1064)
    return str(ask()) if low >= high else _typed(state, (*numbers_tried(low, high), "b"), ask)


def _typed_force(state: Any, listed: list[int]) -> str:
    """A ruler is chosen in the command menu, and with START in the turn of another force."""
    rows = commands._gba_diplomacy_force_picker_080afb44(state, {}, tuple(listed), "")

    def command(game: Any) -> int:
        game._answer_command_08019658(dict(rows))
        return commands._gba_diplomacy_force_picker_080afb44(state, {}, tuple(listed), "").get("force_080afb44", 0xFF)

    def turn(_game: Any) -> int:
        row = commands._gba_ask_player({**rows, "branch": "player_force_080afb44"})
        return 0xFF if row == NONE else listed[row]
    words = (*range(1, len(listed) + 2), 0)
    if (got := _typed(state, words, command)) != _typed(state, words, turn):
        raise AssertionError(f"two answers: {got}")
    return got


def _typed_city(state: Any, listed: list[int]) -> str:
    detail = {"branch": "player_city_080afa4c", "cli_080afa4c": "", "picker_rows_080afa4c": commands._gba_city_rows_0801bbbc(tuple(listed))}
    return _typed(state, (*range(1, len(listed) + 2), 0), lambda _game: commands._gba_ask_player(detail))


_TYPED: dict[str, Callable[..., str]] = {
    "amounts": _typed_amount, "forces": _typed_force, "cities": _typed_city,
    "yesnos": lambda state: _typed(state, ("", "y", "n"), lambda _game: commands._gba_player_agrees_080b00d8("", 0x080B00F0)),
}


def _keys(state: Any, kind: str, *rest: Any) -> list[str]:
    """What a question, a list or a number gives back for the keys that were pressed; ``rest`` ends with the ROM's own answer, but for the ``_TYPED``."""
    if kind in ("force", "forces"):  # the caller has its list there
        state.write(0x020109F6, bytes((*rest[0], 0xFF)))
    elif kind in ("city", "cities"):
        state.write(0x020109CA, bytes((*rest[0], 0xFF)))
    if kind in _TYPED:
        return [_TYPED[kind](state, *rest)]
    if kind == "yesno":
        return [str(int(_answered(rest[0], lambda: commands._gba_player_agrees_080b00d8("", 0x080B00F0))))]
    if kind == "amount":
        return [str(_answered(rest[2], lambda: commands._gba_player_amount_080b1064("", rest[0], rest[1], 0x080B1064)))]
    listed, got = rest
    if kind == "force":
        state.gba_diplomacy_force_choice_080afb44 = 0xFF if got == 0xFF else listed.index(got)
        return [str(commands._gba_diplomacy_force_picker_080afb44(state, {}, tuple(listed), "").get("force_080afb44", 0xFF))]
    cities = [row["city"] for row in commands._gba_city_rows_0801bbbc(tuple(listed))]
    return [str(0xFF if got == 0xFF else cities[cities.index(got)])]


def _opening_08079f84(_state: Any) -> list[str]:
    """The rows of the opening, as they are printed."""
    words, kept = [], game_loop.t
    game_loop.t = lambda key, **more: (words.append(str(key)), kept(key, **more))[1]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            game_loop.SangokushiGame()._opening_08079f84()
    finally:
        game_loop.t = kept
    return words


def _format_080b4fec(_state: Any, form: str, *values: Any) -> list[str]:
    """0x080B4FEC knows the forms of C; the texts of the runtime are made with Python's."""
    raw = form.encode("cp932").replace(b"ld", b"d").replace(b"lu", b"d").replace(b"u", b"d")
    return [(raw % tuple(value.encode("cp932") if isinstance(value, str) else value for value in values)).hex()]


def _name_08086480(_state: Any, kind: str, text: str) -> list[str]:
    return [(registered_officers.name_bytes_08086480 if kind == "name" else registered_officers.reading_bytes_08086898)(text).hex()]


def _abilities_08081534(state: Any, kind: str, sex: int, band: int, word: int, sure: list[int], wanted: list[int], name: str) -> list[str]:
    """The points a new ruler (0x08081534) or officer (0x08082E94) is given, the random word behind them, and the lowest and the highest number of each value."""
    answers, rolled, people = iter(sure), [word], registered_officers
    form = people._Form(state)
    form.profile[:9] = bytes.fromhex(name).ljust(9, b"\0")
    reach: list[str] = []

    def ask(detail: dict[str, Any]) -> Any:
        if detail["branch"] == "player_abilities":
            reach[:] = [f"{low}-{min(detail['most'], low + detail['points'])}" for low in detail["base"]]
            return tuple(wanted)
        return next(answers) if detail["stop_addr"] == 0x0808305C else 1

    def rand(_state: Any, count: int) -> int:
        rolled[0] = step(rolled[0])
        return (rolled[0] >> 16 & 0x7FFF) % count
    with commands.gba_player_console(ask), instead((commands, "_gba_rng_advance_08071500", rand)):
        people._ruler_abilities_08081534(form, sex, band) if kind == "ruler" else people._officer_abilities_08082e94(form)
    return [str(list(form.profile[people._ABILITY:people._ABILITY + 5])), f"{rolled[0]:08X}", " ".join(reach)]


@contextlib.contextmanager
def kept(state: Any, first: int, last: int) -> Iterator[None]:
    """The ROM ran the page alone: the cells that its caller fills before it and after it have their bytes again at the end."""
    data = state.read(first, last - first)
    yield
    state.write(first, data)


def _faces_0808f98c(state: Any, group: int, officer: int) -> list[str]:
    """How many faces a new person can have and which of them others wear."""
    asked: list[dict[str, Any]] = []
    form = registered_officers._Form(state)

    def ask(detail: dict[str, Any]) -> int:
        asked.append(detail)
        return next(face for face in range(1, detail["count"] + 1) if face not in detail["taken"])
    with kept(state, 0x0201BDBC, 0x0201BE46), commands.gba_player_console(ask):
        form.male = not group & 1
        registered_officers._face_0808fe3c(form, group < 2, officer)
    return [str(asked[0]["count"]), " ".join(map(str, sorted(asked[0]["taken"])))]


def _new_rulers_08088698(state: Any) -> list[str]:
    """How many forces a scenario offers, and that the cell behind them ends the page."""
    asked: list[int] = []

    def ask(detail: dict[str, Any]) -> int:
        asked.append(len(detail["rulers_08088698"]))
        return asked[0]
    with kept(state, 0x0201351D, 0x02013532), commands.gba_player_console(ask), instead((new_game, "_row_name_08088444", lambda *_args: "")):
        ended = new_game._choose_rulers_08088b0c(new_game._Setup(state))
    return [str(asked[0]), str(int(ended))]


@contextlib.contextmanager
def instead(*rows: tuple[Any, str, Any]) -> Iterator[None]:
    """Other functions in their places for a while."""
    old = [(owner, name, getattr(owner, name)) for owner, name, _new in rows]
    for owner, name, new in rows:
        setattr(owner, name, new)
    try:
        yield
    finally:
        for owner, name, function in old:
            setattr(owner, name, function)


def _numbers() -> dict[int, tuple[Callable[..., Any], ...]]:
    """Small functions that only answer a number or a text; with every copy the runtime has of them."""
    c = commands

    def profile(state: Any, man: int) -> bytes:
        return c._gba_profile_08006728(state, man)

    def reading(state: Any, man: int) -> str:
        return b"".hex() if man == 0 or man > 400 else profile(state, man)[9:0x14].split(b"\0")[0].hex()
    return {
        0x080068E0: (c._gba_rank_080068e0,),
        0x08006E38: (num(c._gba_spy_area_08006e38),),
        0x08006EBC: (num(c._gba_search_area_08006ebc),),
        0x08007110: (num(c._gba_mole_force_08007110),),
        0x08007180: (lambda s, man: c._gba_b_byte(s, man, 2),),
        0x080081C0: (reading,),
        0x08008818: (c._gba_trait_span_08008818,),
        0x080088CC: (c._gba_trait_span_080088cc,),
        0x08008A30: (num(c._gba_age_08008a30),),
        0x08008B60: (c._gba_officer_field_08008b60,),
        0x08009120: (c._gba_same_family_08009120,),
        0x0800921C: (c._gba_same_father_0800921c,),
        0x08009288: (c._gba_father_and_child_08009288,),
        0x080A81C0: (lambda _s, city: 0x0821C724 + c._gba_city_slot(city) * 0x20,),
        0x080A8960: (c.gba_city_owner_force_080a8960,),
        0x080AA790: (c._gba_city_blocked_080aa790,),
        0x080AA960: (lambda _s, city: c._gba_city_name_shift_jis_080aa960(city),),
        0x080AAACC: (lambda _s, city, slot: c._gba_neighbor_byte_080aaacc(city, slot),),
        0x080AAB0C: (lambda _s, one, two: c._gba_are_neighbors_080aab0c(one, two),),
        0x080AB3D4: (c.gba_city_report_metric_a_080ab3d4,),
        0x080AB540: (c.gba_city_report_metric_b_080ab540,),
        0x080AB640: (c.gba_city_report_metric_c_080ab640,),
        0x080AB754: (c.gba_city_report_metric_d_080ab754,),
        0x080AB7BC: (c.gba_city_report_weight_sum_080ab7bc,),
        0x080ABA80: (c.gba_city_report_neighbor_pressure_080aba80,),
        0x080AC090: (c.gba_city_selector_predicate_080ac090,),
        0x080AC57C: (lambda _s, one, two: c.gba_city_route_term_080ac57c(one, two),),
        0x080ACC44: (lambda _s, city: c._gba_city_area_080acc44(city),),
    }


def _leaf(entry: int) -> Callable[..., list[str]]:
    """The answer of every copy, which must be one."""
    def called(state: Any, *args: Any) -> list[str]:
        got = {str(one if isinstance(one, str) else number(one)) for one in (function(state, *args) for function in _numbers()[entry])}
        return sorted(got)
    return called


def _pages() -> dict[int, Callable[..., list[str]]]:
    return {
        0x0806AA88: _digits_0806aa88, 0x080771F0: _message_080771f0, 0x08079F84: _opening_08079f84, 0x08081534: _abilities_08081534, 0x08082E94: _abilities_08081534, 0x08086480: _name_08086480,
        0x08086898: _name_08086480, 0x08088698: _new_rulers_08088698, 0x0808F98C: _faces_0808f98c, 0x080AD67C: _officers_080ad67c, 0x080AFA4C: _keys, 0x080AFB44: _keys,
        0x080AFDC0: _keys, 0x080B1064: _keys, 0x080B4FEC: _format_080b4fec, 0x080C181C: _war_page_080c181c, 0x080C1AC8: _city_page_080c1ac8, 0x080C1FC8: _turning, 0x080C26A0: _dossier_080c26a0,
        0x080C2B40: _turning, 0x080C2EC0: _rulers_080c2ec0, 0x080C3DE0: _cities_080c3de0, 0x080C5504: _event_080c5504, 0x080C6478: _keys, 0x080C81CC: _banner_080c81cc,
        0x080C89EC: _panel_080c89ec, **{entry: _leaf(entry) for entry in _numbers()},
    }


# ---- the runs that go on behind a question --------------------------------------------------------------------------
def until(owner: Any, name: str, count: int) -> tuple[Any, str, Any]:
    """The function that ends the run when it is called for the ``count``-th time."""
    real, left = getattr(owner, name), [count]

    def reached(*args: Any, **more: Any) -> Any:
        left[0] -= 1
        if left[0] == 0:
            raise Over
        return real(*args, **more)
    return owner, name, reached


def first_month() -> tuple[Any, str, Any]:
    """The run ends where the main loop calls 0x0806357C; a scenario that is laid out calls the same function."""
    real = commands._gba_loop_head_0807f4ac

    def head(state: Any) -> Any:
        with instead(until(commands, "_gba_special_window_0806357c", 1)):
            return real(state)
    return commands, "_gba_loop_head_0807f4ac", head


def title_08089c3c(player: Player) -> dict[str, Any]:
    """The rows of the title ``0x08089C5C`` until one of them begins a game: a new one runs on to its first month, a loaded one lies in the work buffer."""
    cartridge_save.title_08089c3c(player.state)
    scenario_data.title_global_08089ad8(player.state, csv_game_data.read_global_runtime_template_02013500())
    while True:
        row = player.console({"branch": "player_picks_080c6478", "stop_addr": 0x08089EBC, "next_native": 0x080C6478, "menu_080c6478": system_menu.title_rows_08089d98()})
        if row == 0 and new_game.new_game_08089820(player.state):
            player.text.append(commands.gba_new_game_resume_08089c9c(player.state)["prompt"])
            return commands.gba_new_game_resume_08089c9c(player.state, 0)
        if row == 1 and system_menu.title_load_08089cbe(player.state):
            return {}
        if row == 2:
            registered_officers.registered_officers_0808458c(player.state)


def loop_of(case: dict[str, Any], player: Player) -> tuple[list[tuple[Any, str, Any]], Callable[[Any], Any], Callable[..., Any]] | None:
    """(what ends it, begin, go on) of the loops that stop at their questions."""
    entry, args, c = int(case["call"], 16), case["args"], commands

    def goes_on(state: Any, _detail: Any) -> Any:
        return c.gba_player_command_menu_resume(state)
    if entry == 0x0801A11C:  # the turn of one force, until 0x0801A180 takes the next one
        return [until(c, "_gba_force_list_0801a180", 2)], lambda state: c._gba_open_actor_0801a11c(state, {}), goes_on
    if entry == 0x08019B4C:  # the commands of a human force
        return [], lambda state: c._gba_command_loop_enter_08019b4c(state, args[1]), lambda state, _detail: c.gba_player_command_loop_resume_08019c4e(state)
    if entry == 0x08019658:  # one command is chosen
        return [], c._gba_command_menu_08019658, lambda state, detail: (
            c._gba_command_submenu_08019850(state, state.gba_command_submenu_pending_08019850) if detail["stop_addr"] == 0x080198AC else c._gba_command_menu_08019658(state))
    if entry == 0x08074D30:  # one order of the ruler
        return [], lambda state: c._gba_ruler_dispatch_08074d30(state, args[0]), lambda state, _detail: c._gba_ruler_dispatch_08074d30(state, args[0])
    if entry == 0x0801EC94:  # an officer who offers himself
        def offers(state: Any, _detail: Any = None) -> Any:
            chosen, detail = c._gba_officer_preselect_0801ec94(state, *args)
            return {**detail, "chosen_0801ec94": chosen}
        return [], lambda state: (c._gba_preselect_clear(state), offers(state))[1], offers
    if entry == 0x0809280C:  # officers move to another city
        return [], c._gba_move_command_0809280c, lambda state, _detail: c._gba_move_command_0809280c(state)
    if entry == 0x080A605C:  # the visit to a guest
        return [], c._gba_visit_command_080a605c, lambda state, _detail: c._gba_visit_command_080a605c(state)
    if entry in (0x0807F4D8, 0x0807F504):  # the main loop: turns, end of the month, next month
        return [until(c, "_gba_special_window_0806357c", case["months"])], c._gba_after_fill_0807f4d8, goes_on
    if entry == 0x08089C3C:  # the title
        return [first_month()], lambda _state: title_08089c3c(player), goes_on
    return None


# ---- one line -------------------------------------------------------------------------------------------------------
def enter(state: Any, chosen: int) -> Any:
    """The battle that the blocks describe, opened by 0x0804AA38 as behind a load.  With the flag 0x20 the line itself begins with the load."""
    flags, mark = state.runtime_flags_02013500, state.read(0x0200F450 + 0x1D6, 1)
    state.runtime_flags_02013500 = flags | 0x20
    with rom_rng.rng.follow(state):
        battle = battle_scene.open_battle(state)
        battle_opening.enter_0804aa38(state)
    state.runtime_flags_02013500 = flags & ~0x20
    if not flags & 0x20:  # the mark of the song is of the last turn, not of a load
        state.write(0x0200F450 + 0x1D6, mark)
    battle.current_selected_officer_id = chosen
    state.gba_month_lines_08062ea0 = ()
    return battle


def listening(draws: Draws, quiet: bool) -> list[tuple[Any, str, Any]]:
    """Every draw is noted; ``quiet``: the waits 0x0807F5F0, 0x0807F6FC and 0x0807F768 return at once, as in the ROM's run."""
    kind = type(rom_rng.rng)
    plain_rand, plain_advance = kind.rand, commands._gba_rng_advance_08071500

    def rand(generator: Any, count: int) -> int:
        if count & NONE:
            generator.seed = draws.note(count & NONE, generator.seed)
        return plain_rand(generator, count)

    def advance(state: Any, count: int) -> Any:
        if count & NONE:
            state.gba_rng_seed_word_020111bc = draws.note(count & NONE, state.gba_rng_seed_word_020111bc)
        return plain_advance(state, count)

    rows: list[tuple[Any, str, Any]] = [(kind, "rand", rand), (commands, "_gba_rng_advance_08071500", advance)]
    if quiet:
        rows += [(commands, "_gba_key_poll_0807f5f0", lambda *_args, **_more: None), (commands, "_gba_key_ticks_0807f726", lambda *_args, **_more: 0)]
    return rows


def steered(rows: list[list[Any]]) -> tuple[Any, str, Any]:
    """Bytes that were put into the battle when the computer thinks for the n-th time: [turn, officer or 0 for 0x0200F450, place, bytes]."""
    real, turn = battle_loop.look_at_the_battle_08023050, [0]

    def thinks(state: Any, unit: int) -> None:
        now = [row[1:] for row in rows if row[0] == turn[0]]
        turn[0] += 1
        for officer, at, data in now:
            raw = bytes.fromhex(data)
            if officer:
                for place, byte in enumerate(raw, at):
                    commands._gba_b_put(state, officer, place, byte)
            else:
                commands._gba_battle_put_0200f450(state, at, raw)
        real(state, unit)
    return battle_loop, "look_at_the_battle_08023050", thinks


def empty_battles(often: int, fallen: int | None) -> list[tuple[Any, str, Any]]:
    """The battle 0x0804D1D4 and what follows it do nothing; in the call ``often`` the player loads another game: flag 4.  The ruler ``fallen`` dies in it."""
    calls = [0]

    def scene(state: Any) -> None:
        calls[0] += 1
        state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~0x20 | (4 if calls[0] == often else 0)
        if fallen:
            commands._gba_ruler_dies_08065a9c(state, fallen, True)
    return [(battle_scene, "battle_scene_0804d1d4", scene), (commands, "_gba_after_battle_0808db50", lambda _state: None)]


def told_apart(theirs: str, mine: list[str], above: set[int]) -> str:
    """The first sentence of the ROM that is missing, or a line that is neither one of its sentences nor a picture or panel, or nothing."""
    lines = [life.plain(line) for line in mine]
    data, at = "".join(lines).encode("utf-16-le"), 0
    words, covered = theirs.split(), bytearray(len(data) // 2)
    for place, word in enumerate(words):
        size, wanted = 2 * int(word.split(":")[0]), int(word.split(":")[1], 16)
        at = next((start + size for start in range(at, len(data) - size + 1, 2) if zlib.crc32(data[start:start + size]) == wanted), -1)
        if at < 0:
            return f"sentence {place + 1} of the {len(words)} of the ROM is missing: {data.decode('utf-16-le')[-300:]}"
        covered[(at - size) // 2:at // 2] = b"\1" * (size // 2)
    start = 0
    for number, line in enumerate(lines):
        rest = covered[start:start + len(line)]
        start += len(line)
        speaker = line.find("：") + 1  # the ROM draws the speaker's name beside the window
        if all(rest) or speaker < len(line) and speaker and all(rest[speaker:]) or BESIDE.fullmatch(line):
            continue
        if re.fullmatch(r"(?:\(\d+,\d+\))+", "".join(sign for sign, there in zip(line, rest) if not there)):  # the traps that the ROM shows on the map
            continue
        if number in above and line.endswith("？"):
            continue
        return f"the ROM does not say {line!r}, line {number + 1} of {len(lines)}"
    return ""


STARTS: dict[str, dict[str, Any]] = {}
_MEMORY: dict[str, dict[int, bytes]] = {}
CALLS, IN_BATTLE, PAGES = _calls(), _calls_in_battle(), _pages()


def start_of(name: str) -> dict[int, bytes]:
    """The memory behind a name: a shared start is a new game with some bytes changed, a line with its area and number can be the start of others."""
    if name not in _MEMORY:
        row = STARTS[name]
        _MEMORY[name] = poked(held(life.new_game(row["scenario"], (0,), 0, 1)) if "start" in row else start_of(row["from"]), pieces_of(row["pokes"]))
    return _MEMORY[name]


def scenario_of(name: str) -> int:
    row = STARTS[name]
    return row["scenario"] if "start" in row else scenario_of(row["from"])


def build(case: dict[str, Any]) -> tuple[Any, dict[int, bytes]]:
    memory = poked(start_of(case["from"]), [*pieces_of(case["pokes"]), (SEED, int(case["seed"], 16).to_bytes(4, "little"))])
    state = life.new_game(scenario_of(case["from"]), (0,), 0, 1)
    lay(state, memory)
    mine = held(state)
    wrong = [f"0x{address:08X}" for address, raw in memory.items() if mine[address] != raw]
    if wrong:
        raise AssertionError(f"the state does not hold the memory of the line at {wrong}")
    return state, memory


def saves(name: str, pokes: str) -> None:
    """``0x08075214`` with the memory of a start or a line, with some bytes changed."""
    state = life.new_game(scenario_of(name), (0,), 0, 1)
    lay(state, poked(start_of(name), pieces_of(pokes)))
    error = cartridge_save.collect_08075214(state)
    if error is not None:
        raise error


def run(case: dict[str, Any], copy: int, player_kind: type[Player] = Player) -> dict[str, Any]:
    """Play the line; what happened, in the words of the line.  ``card``: with a cartridge, erased or with the game ``saved``, that the ROM left with this CRC-32."""
    if "card" not in case:
        return played(case, copy, player_kind)
    with tempfile.TemporaryDirectory() as folder:
        chip = cartridge_save.Cartridge(Path(folder) / "chip.sav")
        cartridge_save.insert(chip)
        try:
            if "saved" in case:
                saves(*case["saved"])
            first = bytes(chip.pages)
            return {**played(case, copy, player_kind), "chip": first, "card": zlib.crc32(bytes(chip.pages))}
        finally:
            cartridge_save.insert(None)


def played(case: dict[str, Any], copy: int, player_kind: type[Player]) -> dict[str, Any]:
    state, before = build(case)
    draws = Draws({int(old, 16): int(new, 16) for old, new in (pair.split(">") for pair in case.get("reseed", "").split())}, int(case.get("draws", "0:").split(":")[0]) + 3000)
    player, entry, value, battle, end = player_kind(state, draws, case.get("asked", "")), int(case["call"], 16), None, None, "returned"
    player.hand = {question: [keys, order] for question, keys, order in case.get("hand", ())}
    player.before, player.aside = before, aside_of(case)
    if "chosen" in case:
        battle = enter(state, case["chosen"])
    loop = None if battle or "page" in case else loop_of(case, player)
    others = listening(draws, bool(case.get("quiet"))) + (loop[0] if loop else [])
    if case.get("end") == "battle":
        others.append(until(battle_scene, "battle_0807f1a4", 1))
    if "steer" in case:
        others.append(steered(case["steer"]))
    if "empty" in case:
        others += empty_battles(case["empty"], case.get("fallen"))
    if "gate" in case:  # the table 0x081E3963 of the run
        others.append((commands, "GBA_BATTLE_GATE_CLASS_CAP_TABLE", bytes.fromhex(case["gate"])))
    keys = (lambda _state, place: case["held"] if place == 0x08018F88 else None) if "held" in case else None
    with inner_calls.watch().on() as calls, instead(*others), commands.gba_player_console(player.console, keys):
        try:
            if "page" in case:
                player.text = PAGES[entry](state, *case["args"])
            elif loop:
                value = (player.play(loop[1](state), loop[2]) or {}).get(
                    {0x08019658: "menu_result_08019658", 0x0801EC94: "chosen_0801ec94", 0x080A605C: "result_080a605c"}.get(entry))
            elif battle is not None:
                with rom_rng.rng.follow(state):
                    value = IN_BATTLE[entry](state, *case["args"])
            else:
                value = CALLS[entry][copy](state, *case["args"])
        except Over:
            end = case.get("end", "returned")
        except commands._GbaMonthStop08062ea0 as stop:
            if loop or str(stop.detail.get("branch")) != "redraw_0807f47e":  # the loop itself has to take the end of the game
                raise AssertionError(f"stops at {stop.detail.get('branch')}") from None
            player.hear(stop.detail)
            end = "game over"
    if player.lost:
        end = "game over"
    if battle is not None:
        battle_scene.close_battle(state)
    if "page" not in case:
        player.hear({})
    word = state.gba_rng_seed_word_020111bc
    if draws.rows and word != step(draws.rows[-1][1]):  # the last ones came without a note, or were taken back
        draws.note(1, word)
        draws.rows.pop()
    return {"draws": draws.text(), "word": f"{word:08X}", "value": value, "end": end, "left": len(player.rows) - player.at, "text": player.text, "player": player,
            "before": before, "after": held(state), "stands": player.stands, "calls": calls}


def differs(case: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """The one comparison."""
    bad = unlike(case, got)
    if "page" in case:
        mine = mark(life.plain("|".join(got["text"])))
        return bad if mine == case["page"] else [f"the texts are {mine}, in the ROM {case['page']}: {got['text']}", *bad]
    if "calls" in case:  # not in a recipe
        bad += [f"{inner_calls.LINES.name} does not hold the line"] if case["calls"] is None else inner_calls.differs(case["calls"], got["calls"])
    apart = told_apart(case["told"], got["text"], got["player"].above)
    if apart:
        bad.append(apart)
    if "blows" in case:
        mine = [found[1] or "通常" for line in got["text"] for found in [BLOW.fullmatch(line)] if found]
        if mine != case["blows"].split():
            bad.append(f"the attacks are {' '.join(mine)}, in the ROM {case['blows']}")
    return bad


def unlike(case: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """What a run did otherwise than the line, without what it said."""
    bad = []
    if got["end"] != case.get("end", "returned"):
        bad.append(f"{got['end']}, the ROM {case.get('end', 'returned')}")
    if got["left"]:
        bad.append(f"the ROM asks {got['left']} more")
    if got["draws"] != case["draws"]:
        bad.append(f"draws {got['draws']}, the ROM {case['draws']}")
    if got["word"] != case["word"]:
        bad.append(f"the random word is {got['word']}, in the ROM {case['word']}")
    if got.get("card") != case.get("card"):
        bad.append(f"the cartridge is {got.get('card', 0):08X}, in the ROM {case.get('card', 0):08X}")
    if case.get("result") is not None:
        value = got["value"]
        if value is None or int(value) & case.get("mask", NONE) != case["result"]:
            bad.append(f"r0 {value}, the ROM 0x{case['result']:X}")
    if got["stands"] != case["stands"]:
        other = next((at for at, (mine, theirs) in enumerate(zip(got["stands"], case["stands"])) if mine != theirs), min(len(got["stands"]), len(case["stands"])))
        bad.append(f"the memory at question {other + 1} is not the ROM's")
    unseen = {address_of(word) for word in case.get("aside", "").split()}
    mine = {address + at: byte for address, data in changed(got["before"], got["after"]) for at, byte in enumerate(data)}
    theirs = {address + at: byte for address, data in pieces_of(case["changes"]) for at, byte in enumerate(data)}
    theirs = {at: byte for at, byte in theirs.items() if byte != byte_of(got["before"], at)}  # a row goes on over a few bytes that stay
    apart = sorted(at for at in mine.keys() | theirs.keys() if mine.get(at) != theirs.get(at) and at not in unseen and not SEED <= at < SEED + 4)
    if apart:
        bad.append(f"{len(apart)} bytes: " + ", ".join(
            f"{words_of([(at, b'?')]).split(':')[0]} {'%02X' % mine[at] if at in mine else 'left'}, the ROM {'%02X' % theirs[at] if at in theirs else 'left'}" for at in apart[:8]))
    return bad


def check(case: dict[str, Any]) -> list[str]:
    """What is not as in the ROM's run."""
    entry = int(case["call"], 16)
    copies = [0] if "chosen" in case or "page" in case or entry not in CALLS else range(len(CALLS[entry]))
    bad = []
    for copy in copies:
        try:
            got = run(case, copy)
            bad += differs(case, got) + list(dict.fromkeys(got["player"].unshown + ([] if "page" in case else panels.untold(got["text"]))))
        except Exception as wrong:  # noqa: BLE001  a rule that stops or fails is a finding, the other lines go on
            bad.append(f"{type(wrong).__name__}: {str(wrong)[:500]}")
    return bad


# ---- all lines ------------------------------------------------------------------------------------------------------
def load(path: Path = CASES) -> list[dict[str, Any]]:
    out, calls = [], inner_calls.lines()
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if "start" in row:
            STARTS[row["start"]] = row
        else:
            STARTS[f"{row['area']} {row['no']}"] = row
            out.append(row)
            if "page" not in row and "draws" in row:
                row["calls"] = calls.get(f"{row['area']} {row['no']}")
    if path == CASES:
        stands = {}
        with QUESTIONS.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                stands[row["area"], int(row["no"])] = [int(word, 16) for word in row["sums"].split()]
        for case in out:
            if "draws" in case:
                case["stands"] = stands.pop((case["area"], case["no"]), [])
        if stands:
            raise SystemExit(f"{QUESTIONS.name} has lines without a case: {list(stands)[:5]}")
    return out


def one(number: int) -> tuple[int, list[str]]:
    return number, check(ALL[number])


ALL: list[dict[str, Any]] = []


def _begin() -> None:
    localization.set_language("ja")  # the tables of the command line in the words of the ROM
    ALL[:] = load()


def main(words: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The branches of the rules beside recorded runs of the ROM.")
    parser.add_argument("--area", choices=AREAS, action="append", help="only the lines of this area")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("words", nargs="*", metavar="WORD", help="only lines whose names contain one of the words")
    options = parser.parse_args(None if words is None else list(words))
    began = time.time()
    _begin()
    numbers = [number for number, case in enumerate(ALL) if (not options.area or case["area"] in options.area) and (
        not options.words or any(word in case["name"] for word in options.words))]
    if not numbers:
        return audit_result.finish("branch_cases_audit", "", (), ("no line has such a name",))
    if options.jobs > 1:
        with multiprocessing.get_context("spawn").Pool(options.jobs, _begin) as pool:
            done = pool.map(one, numbers, chunksize=4)
    else:
        done = map(one, numbers)
    faults = [f"{ALL[number]['area']} {ALL[number]['no']} {ALL[number]['name']}: " + "; ".join(bad) for number, bad in done if bad]
    counts = {area: sum(ALL[number]["area"] == area for number in numbers) for area in AREAS}
    blocks = len({block for number in numbers for block in ALL[number]["blocks"].split()})
    return audit_result.finish("branch_cases_audit", f"{len(numbers) - len(faults)} of {len(numbers)} lines like the ROM ("
                               + ", ".join(f"{area} {count}" for area, count in counts.items() if count) + f"), {blocks} blocks, {time.time() - began:.0f} s", (), faults)


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("branch_cases_audit", main))
