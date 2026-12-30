"""The player's log beside the game: every text has its event, every line comes back from its record, and the game does not notice.

``tables``: every text and message of the ROM has one row, its roles fit its places, the program's own words exist in four languages;
where the documents of the repository are there, the ledger names as many texts and messages of a family as the tables have.
``source``: no function that shows a sentence gets one that the program has written itself.
``battles``: the sentences and questions of the ``battle_rom_cases_audit`` cases, taken from the records, are those of the ROM.
``life``: the cases of ``life_cases_audit`` run with the log; memory, draws, questions and, from the records, the sentences are those of the ROM.
``branches``: every line that a rule keeps in the cases of ``branch_cases_audit`` becomes a record and comes back from it.
``games``: the recorded games of ``play_log_games.csv`` (a new game and every answer of its player) with and without the log: same draws,
sentences and memory; the file is the recorded one to the byte; it holds every sentence and question of the game in their order and no other,
every event family the recipe names and every month, and a game that ends has its end; no field of a stop holds a sentence that is not told.
``recorded``: the games of ``recorded_games_audit`` that the code of the ROM played, with the log: the game stays that of the ROM, and every
sentence that the ROM has shown stands in the records, one behind the other; every answer and every end of a game is written as it was.
``ends``: several games in one file, each with its own beginning and its own end: won, left or lost.
``away``: a game that was put away goes on in its file, and what was told after that moment is no part of it.
``console``: sessions of the console, typed by chance in four languages: the log holds the sentences, windows and questions of the screen.
``expansion``: such sessions of a game with the expansion, in which the player changes officers and cities.
``names``: a new ruler and officers are registered with names that are words, people, cities and treasures of the game (``NAMED``), and with names
that mean nothing; the same session of the console, typed by chance in four languages, prints the same in both, but for the names as they were typed.
``loads``: a saved game that is read in the middle of another one begins anew, and none of its cities has changed hands by that.
``months``: months in which nothing is said stand in the log as the ROM draws their dates, and a city changes hands in the month it does.
``faults``: planted faults, each of which must be found.

``python -S play_log_audit.py [WORD ...]`` runs the parts named, all without words.
"""

from __future__ import annotations

import ast
import contextlib
import itertools
import json
import pickle
import random
import re
import sys
import tempfile
import zlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple
from unittest import mock

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
import battle_rom_cases_audit as battles
import branch_cases_audit as branches
import life_cases_audit as life
import panel_text_audit as panels
import recorded_games as tapes
import recorded_games_audit as beside
from rotk_game.data import auto_player_strategy, cartridge_save, csv_game_data, localization, rom_tables, rom_text, scenario_data
from rotk_game.data.rom_rng import rng
from rotk_game.game import commands, game_loop, play_log, registered_officers

ROOT = Path(__file__).resolve().parent
NONE = 0xFFFF
LANGUAGES = ("chs", "cht", "ja", "en")
FAMILIES = {
    "council", "works", "disaster", "special", "diplomacy", "counsel", "force", "wandering", "officer", "scheme", "city", "war", "tribe",
    "battle", "aftermath", "general", "system", "label", "name", "internal",
}
ROLE = re.compile(r"\^?(actor|target|other|to|city|target_city|weapon|item|-)|amount\.[a-z_]+(\*\d+)?")
KINDS = {"begin", "end", "date", "turn", "owner", "battle", "say", "numbers", "panel", "ask"}
FIELDS = {
    "kind", "event_type", "visibility", "year", "month", "turn", "battle", "actor_force_id", "actor_officer_id", "target_force_id", "target_officer_id",
    "city_id", "target_city_id", "units", "amounts", "result", "speaker", "text_key", "args", "wording", "typed", "parts", "text",
    "title", "rows", "closed", "low", "high", "map", "answer",
}
FORBIDDEN = re.compile(
    r"\[策略评分\]|\[出征前源城\]|\[出征前目标\]|native_call_pending|gba_runtime_raw|0x0[0-9A-Fa-f]{7}|\b(seed|score|stop_addr|trace)\b|%[-+0-9]*l?[a-z]|\{\w*\}|\x1b"
)
JAPANESE = re.compile("[\u3040-\u30ff\u4e00-\u9fff\uff00-\uffef]")
SHOWS = {  # who shows or asks a sentence, and at which places of the call it stands
    "_gba_show_080b1540": (1,), "_gba_month_show_080b1540": (1,), "_gba_report_show_0801c8f0": (2,),
    "_gba_keep_lines": (1,), "battle_box_080b1444": (1,), "_say_080b156c": (1,), "_gba_player_agrees_080b00d8": (0,),
    "_gba_player_amount_080b1064": (0,), "_gba_player_officer_080af800": (1,), "_gba_player_officers_080af768": (1,),
}
MENUS = {"_gba_player_menu_080c6478": 0, "_asks_city_and_row": 2}  # whose heading may be one of HEADINGS, and where it stands
MAKERS = {"panel_text", "numbers_text"}  # what they are given is a window of values, not a sentence
UNTOLD = {  # sentences in the fields of a stop that the player does not see there
    "cli_08021c84",  # the window of the place under the ruler's title, which the log holds as ``panel.place``
    "cli_080b0138",  # the question behind the choice of a row; it is asked of the chosen one alone
}


LEDGER = ROOT.parent / "docs" / "REMAINING_BOUNDARIES.md"
NAMED_ROWS = re.compile(r"`([a-z]+)`（(\d+) 个(?:文字)?(?:、(\d+) 条(?:消息)?)?）")


class Recipe(NamedTuple):
    """A new game and every answer of its player: scenario, ruler, mode, level, random word, how it ends (``unified``, ``defeat`` or
    nothing: the months are over), the event families its log must hold, how it stands at the end, as ``Played.proof``, its Japanese log, as
    ``proof_of`` gives it, and the answers of every month, ``question:answer`` in their order."""

    scenario: int
    ruler: int
    mode: str
    level: str
    seed: int
    end: str
    families: str
    proof: str
    log: str
    answers: tuple[str, ...]


def _assert(good: Any, words: str) -> None:
    if not good:
        raise AssertionError(words)


# ---- the tables ------------------------------------------------------------------------------------------------------
def check_tables() -> str:
    texts, forms, firsts, messages = play_log._tables()
    text_rows, _message_rows = csv_game_data.load_event_rows()
    _assert(len(texts) == len(text_rows), "event_texts.csv has an address twice")
    for address, event in texts.items():
        roles = [role for role in event.roles if not role.startswith("^")]
        _assert(event.family in FAMILIES, f"0x{address:08X}: no family {event.family!r}")
        _assert(all(ROLE.fullmatch(role) for role in event.roles), f"0x{address:08X}: roles {event.roles}")
        if event.form is None:
            signs = event.family == "internal" or play_log.GLUE.fullmatch(rom_tables.cstring(address).decode("cp932"))
            _assert(signs, f"0x{address:08X} is a text and has no string_id")
        else:
            _assert(len(roles) == rom_text.count_slots(event.form), f"0x{address:08X}: {len(roles)} roles for {event.form!r}")
    numbers = {int(row[0], 0) for row in rom_tables.table(csv_game_data._asset_dir(None), rom_tables.MESSAGES_PATH)[1]}
    told = Counter()
    for first, (last, family, roles, _result) in zip(firsts, messages, strict=True):
        _assert(family in FAMILIES, f"message {first}: no family {family!r}")
        _assert(all(ROLE.fullmatch(role) for role in roles.values()), f"message {first}: roles {roles}")
        told.update(range(first, last + 1))
    _assert(not told or max(told.values()) == 1, "event_messages.csv has a message twice")
    _assert(numbers <= set(told), f"event_messages.csv lacks {sorted(numbers - set(told))[:5]}")
    if LEDGER.is_file():
        rows = Counter(event.family for event in texts.values()), Counter(
            row[1] for first, row in zip(firsts, messages, strict=True) for number in range(first, row[0] + 1) if number in numbers)
        named = NAMED_ROWS.findall(LEDGER.read_text(encoding="utf-8"))
        _assert(named, f"{LEDGER.name} names no event family")
        for family, *said in named:
            said, real = [int(number or 0) for number in said], [row[family] for row in rows]
            _assert(said == real, f"{LEDGER.name} names {said} texts and messages of {family}, the tables have {real}")
    names, words = set(), set()
    for path in sources():
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                words.add(node.value)
            if isinstance(node, ast.Call) and _name(node.func) == "panel_text" and path.stem != "rom_text":
                names |= {word.value for word in ast.walk(node.args[0]) if isinstance(word, ast.Constant)}
    _assert(names <= set(play_log.PANELS) <= words, f"windows without an event {names - set(play_log.PANELS)}, without a call {set(play_log.PANELS) - words}")
    menus = {row[0] for table in (game_loop._COMMAND_MENUS_08019658, game_loop._COMMAND_SUBMENUS_08019850) for row in table.values()}
    _assert(menus <= play_log.HEADINGS, f"headings of menus that the log does not know: {sorted(menus - play_log.HEADINGS)}")
    for language in LANGUAGES:
        with speaking(language):
            _assert(all(map(localization.t, play_log.OWN_KEYS)), f"{language}: a line of the log is empty")
    return f"{len(texts)} texts, {len(numbers)} messages, {len(play_log.PANELS)} windows, {len(play_log.OWN_KEYS)} lines of the log"


@contextlib.contextmanager
def speaking(language: str) -> Iterator[None]:
    before = localization.get_language()
    localization.set_language(language)
    try:
        yield
    finally:
        localization.set_language(before)


# ---- the source ------------------------------------------------------------------------------------------------------
def sources() -> list[Path]:
    return [path for path in game_folder.sources() if path.stem != "play_log"]


def _name(node: ast.AST) -> str:
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


def prompts() -> frozenset[str]:
    """The fields of a stop in which its question and the sentences before it stand."""
    loop, names = game_loop, set()
    for table, at in (
        (loop._COMMAND_LISTS_08019658, 1), (loop._COMMAND_MARKS_080AF768, 1), (loop._COMMAND_CONFIRMS_080B00D8, 0), (loop._COMMAND_AMOUNTS_080B1064, 0),
        (loop._PLAYER_LISTS, 0),
    ):
        names |= {row[at] for row in table.values()}
    for table in (loop._COMMAND_LISTS_08019658, loop._COMMAND_MENUS_08019658, loop._COMMAND_MARKS_080AF768, loop._COMMAND_CONFIRMS_080B00D8):
        names |= {name for row in table.values() for name in row[-1]}
    for path, functions in (("game_loop.py", ("question_of", "_lines_before")), ("play_log.py", ("shown_lines",))):
        for node in ast.parse((game_folder.GAME / path).read_bytes()).body:
            if isinstance(node, ast.FunctionDef) and node.name in functions:
                names |= {word.value for word in ast.walk(node) if isinstance(word, ast.Constant) and re.fullmatch(r"(cli|title)_\w+", str(word.value))}
    return frozenset(names - {"cli_08019658", "cli_080010cc", "cli_0807812c"})  # the rows of a menu, the values of a window


def own_sentences(text: str) -> list[tuple[int, str]]:
    """Lines at which a sentence function, or the field of a stop, gets words that stand in the program: a literal, an f-string, a joined or a formatted one."""
    found, fields = [], prompts()

    def written(node: ast.AST, names: dict[str, list[ast.AST]], seen: frozenset[str]) -> ast.AST | None:
        if isinstance(node, ast.Call) and _name(node.func) in MAKERS:
            return None
        if isinstance(node, ast.JoinedStr) or isinstance(node, ast.Constant) and isinstance(node.value, str) and JAPANESE.search(node.value.strip("：、　 ")):
            return node
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("join", "format") and isinstance(node.func.value, ast.Constant):
            return node
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
            return node
        if isinstance(node, ast.Name) and node.id in names and node.id not in seen:
            return next(filter(None, (written(value, names, seen | {node.id}) for value in names[node.id])), None)
        if isinstance(node, ast.IfExp):
            return written(node.body, names, seen) or written(node.orelse, names, seen)
        if isinstance(node, (ast.BinOp, ast.Tuple, ast.List, ast.Starred, ast.GeneratorExp, ast.ListComp)):
            return next(filter(None, (written(child, names, seen) for child in ast.iter_child_nodes(node))), None)
        if isinstance(node, ast.Call) and _name(node.func) in ("join_texts", "spoken_text", "with_facts", "tuple"):
            return next(filter(None, (written(child, names, seen) for child in node.args)), None)
        return None

    for function in ast.walk(ast.parse(text)):
        if not isinstance(function, ast.FunctionDef):
            continue
        names: dict[str, list[ast.AST]] = {}
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                names.setdefault(node.targets[0].id, []).append(node.value)
        given: list[tuple[str, ast.AST]] = []
        for node in ast.walk(function):
            if isinstance(node, ast.Call):
                shows = SHOWS.get(_name(node.func), ()) or ((MENUS[_name(node.func)],) if _name(node.func) in MENUS else ())
                given += [(_name(node.func), node.args[place]) for place in shows if place < len(node.args)]
            elif isinstance(node, ast.Dict):
                given += [(key.value, value) for key, value in zip(node.keys, node.values) if isinstance(key, ast.Constant) and key.value in fields]
            elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Subscript) and isinstance(node.targets[0].slice, ast.Constant):
                given += [(node.targets[0].slice.value, node.value)] if node.targets[0].slice.value in fields else []
        for where, value in given:
            own = written(value, names, frozenset())
            if own is not None and not (where in MENUS and isinstance(own, ast.Constant) and own.value in play_log.HEADINGS):
                found.append((own.lineno, f"{where} in {function.name}"))
    return sorted(set(found))


def check_source() -> str:
    twice = [name for name in sys.modules if name.endswith((".rom_text", ".play_log"))]
    _assert(sorted(twice) == ["rotk_game.data.rom_text", "rotk_game.game.play_log"], f"loaded twice, so that a text loses its origin: {twice}")
    menus = {row[0] for table in (game_loop._COMMAND_SUBMENUS_08019850, game_loop._COMMAND_MENUS_08019658) for row in table.values()}
    _assert(menus <= play_log.HEADINGS, f"menus without a heading: {menus - play_log.HEADINGS}")
    calls, faults = 0, []
    for path in sources():
        text = path.read_text(encoding="utf-8")
        calls += len(re.findall(r"\b(?:%s)\(" % "|".join((*SHOWS, *MENUS)), text))
        faults += [f"{path.name}:{line} {where} is given the program's own words" for line, where in own_sentences(text)]
    _assert(not faults, "\n".join(faults))
    return f"{calls} calls that show or ask a sentence, {len(prompts())} fields of a stop"


# ---- a file ----------------------------------------------------------------------------------------------------------
def faults_of(path: Path, *, ended: bool = False) -> list[str]:
    """What is wrong with a log: its form, its words, its order."""
    data, faults = path.read_bytes().decode("utf-8"), []
    lines = data.split("\n")
    if lines.pop() != "":
        faults.append("the last line is cut")
    date, fight, last = None, None, ""
    for number, line in enumerate(lines, 1):
        def wrong(words: str) -> None:
            faults.append(f"line {number}: {words}")

        try:
            record = json.loads(line)
        except ValueError:
            wrong("no JSON object")
            continue
        kind, text = record.get("kind"), record.get("text", "")
        if kind not in KINDS or record.get("event_type") not in FAMILIES | {"calendar"} or record.get("visibility") != "player":
            wrong(f"{kind} of {record.get('event_type')}")
            continue
        if set(record) - FIELDS or not {"year", "month", "text"} <= set(record):
            wrong(f"fields {sorted(set(record) ^ FIELDS)}")
        try:
            made = play_log.render(record) if "text_key" in record or "parts" in record else text
        except (KeyError, ValueError, TypeError) as error:
            made = repr(error)
        if made != text:
            wrong(f"{text!r} is not {made!r}")
        words = [text, *record.get("rows", ()), record.get("title", ""), *record.get("map", ()), *([record["answer"]] if isinstance(record.get("answer"), str) else ())]
        for word in words:
            if FORBIDDEN.search(word) or any(word.count(one) != word.count(two) for one, two in ("「」", "（）", "『』", "()", "[]")):
                wrong(f"words of the program, an open place or an open bracket in {word!r}")
        if not text.strip():
            wrong("an empty text")
        if kind == "ask" and "answer" not in record:
            wrong("a question without its answer")
        for words in nameless(record):
            wrong(words)
        now = record["year"], record["month"]
        if kind == "begin":
            date = fight = None
        elif kind == "date":
            if fight is not None:
                wrong(f"month {now} begins inside the battle of city {fight}")
            if date is not None and now[0] * 12 + now[1] != date[0] * 12 + date[1] + 1:
                wrong(f"month {now} after {date}")
            date = now
        elif now != date and kind != "battle":
            wrong(f"month {now} under the heading of {date}")
        if kind == "battle":
            begins = record["text_key"] == "log.battle_begins"
            if begins != (fight is None) or not begins and fight != record["city_id"]:
                wrong(f"the battle of city {record['city_id']} while the one of {fight} goes on")
            fight = record["city_id"] if begins else None
        elif "battle" in record and record["battle"]["city_id"] != fight:
            wrong(f"a line of the battle of city {record['battle']['city_id']} outside of it")
        last = kind
    if fight is not None and ended:
        faults.append(f"the battle of city {fight} has no end")
    if ended and last != "end":
        faults.append(f"the game is over and the log stops at {last}")
    return faults


def places_of(part: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """What stands in the places of the texts of a record."""
    for word in part.get("args", ()) if isinstance(part.get("args"), list) else ():
        if isinstance(word, dict):
            yield word
            yield from places_of(word)
    for inner in part.get("parts", ()):
        if isinstance(inner, dict):
            yield from places_of(inner)


def nameless(record: dict[str, Any]) -> list[str]:
    """The names in the texts of a record whose role, or the field of whose role, is missing."""
    faults = []
    for place in places_of(record):
        known = next((what for what in ("officer", "force", "city") if what in place), None)
        if known and "role" not in place:
            faults.append(f"nobody knows what {place['name']!r} does in {record['text']!r}")
        elif known and play_log.FIELDS.get((place["role"], known), "kind") not in record:
            faults.append(f"{place['name']!r} is the {place['role']} of {record['text']!r} and no field says so")
    return faults


def proof_of(path: Path) -> str:
    """The records of a log and the CRC-32 of its bytes."""
    data = path.read_bytes()
    return f"{data.count(10)}:{zlib.crc32(data):08X}"


# ---- the ROM's sentences ------------------------------------------------------------------------------------------------
def told_by(records: Iterable[dict[str, Any]]) -> str:
    return "".join(life.plain(play_log.japanese(record)) for record in records if record["kind"] in ("say", "numbers", "panel", "ask") and ("text_key" in record or "parts" in record))


def check_life(words: Iterable[str] = ()) -> str:
    """``life_cases_audit`` compares memory, draws, questions and sentences; the sentences are read from the log here."""
    names, records = [name for name in life.CASES if not words or any(word in name for word in words)], 0

    class Logged(life.Loop):
        def __init__(self, *args: Any) -> None:
            super().__init__(*args)
            self.log = play_log.PlayLog(folder / f"{len(list(folder.iterdir()))}.jsonl")

        def hear(self, detail: dict[str, Any]) -> None:
            lines = tuple(play_log.shown_lines(self.state, detail))
            self.text += map(str, lines)  # the words of a question may stand in the sentence before it
            self.log.hear(self.state, lines)
            if detail.get("branch") == "redraw_0807f47e":
                self.log.end(self.state)

        def ask(self, detail: dict[str, Any]) -> Any:
            self.hear(detail)
            question, given = game_loop.question_of(self.state, detail), self.answer(detail)
            self.asked.append((detail["stop_addr"], given))
            self.log.ask(self.state, question, given)
            return given

        def told(self) -> str:
            nonlocal records
            self.log.close()
            lines = play_log.read_records(self.log.path) if self.log.path.is_file() else []
            records += len(lines)
            faults = faults_of(self.log.path) if lines else []
            _assert(not faults, "\n".join(faults[:5]))
            return told_by(lines)

    plain = life.Loop
    life.Loop = Logged
    try:
        with tempfile.TemporaryDirectory() as place, speaking("ja"):
            folder = Path(place)
            for name in names:
                life.check(name)
    finally:
        life.Loop = plain
    return f"{len(names)} cases like the ROM, {sum(len(life.ROM_RUNS[name].told.split()) for name in names)} sentences of the ROM in {records} records"


def check_battles() -> str:
    """``battle_rom_cases_audit`` compares the sentences of a function of the battle; they come out of the records here."""
    count, now = Counter(), []
    plain_words, plain_call, plain_console = battles.words, battles.call, commands.gba_player_console

    def words(state: Any) -> str:
        kept, lines = state.gba_month_lines_08062ea0, []
        for line in kept:
            record = play_log.record_of(line, line.stamp)
            _assert(play_log.render(record) == record["text"], f"{line!r}")
            _assert(not (faults := nameless(record)), "; ".join(faults))
            lines.append(play_log.japanese(record))
        count["lines"] += len(lines)
        state.gba_month_lines_08062ea0 = lines
        try:
            return plain_words(state)
        finally:
            state.gba_month_lines_08062ea0 = kept

    def call(function: Callable[..., Any], state: Any, args: tuple[Any, ...]) -> Any:
        now[:] = [state]
        return plain_call(function, state, args)

    def console(answer: Callable[[dict[str, Any]], Any], *more: Any) -> Any:
        def asked(detail: dict[str, Any]) -> Any:
            question, given = game_loop.question_of(now[0], detail), answer(detail)
            record = play_log.question_record(question, given, commands._gba_line_stamp(now[0]))
            _assert(not (faults := nameless(record)), "; ".join(faults))
            count["questions"] += 1
            return given
        return plain_console(asked, *more)

    battles.words, battles.call, commands.gba_player_console = words, call, console
    try:
        with speaking("ja"):
            for name in battles.CASES:
                battles.check(name)
    finally:
        battles.words, battles.call, commands.gba_player_console = plain_words, plain_call, plain_console
    return f"{len(battles.CASES)} cases like the ROM, {count['lines']} lines, {count['questions']} questions"


def check_branches() -> str:
    """``branch_cases_audit`` compares the branches of the rules; a line whose origin is lost on one of them stops ``record_of``."""
    count, plain = Counter(), commands._gba_keep_lines

    def keep(state: Any, lines: Iterable[str]) -> None:
        lines, stamp = tuple(lines), commands._gba_line_stamp(state)
        for line in lines:
            if any(isinstance(piece, rom_text.Piece) and piece.kind == "turn" for piece in rom_text.pieces_of(line)):
                play_log._turns(line, stamp)
            else:
                record = play_log.record_of(line, stamp)
                _assert(play_log.render(record) == record["text"], f"{line!r}")
                _assert(not (faults := nameless(record)), "; ".join(faults))
            count["lines"] += 1
        plain(state, lines)

    commands._gba_keep_lines = keep
    try:
        with speaking("ja"):
            branches._begin()
            for case in branches.ALL:
                _assert(not (bad := branches.check(case)), f"{case['name']}: {bad[:1]}")
    finally:
        commands._gba_keep_lines = plain
    _assert(count["lines"], "no line came by")
    return f"{len(branches.ALL)} cases like the ROM, {count['lines']} lines"


# ---- whole games -----------------------------------------------------------------------------------------------------
class Played(NamedTuple):
    """``proof``: the CRC-32 of the memory with the random word, the draws with that of their limits, the lines with that of their words."""

    months: int
    over: bool
    proof: str
    told: tuple[str, ...]  # every line and every question, as the game shows them
    untold: tuple[str, ...]  # sentences in the fields of its stops that are not among them


def in_fields(value: Any) -> Iterator[str]:
    """The sentences and windows of the ROM in the fields of a stop."""
    if isinstance(value, rom_text.RomText):
        if any(isinstance(piece, rom_text.Piece) and piece.kind in ("text", "message", "panel", "numbers") for piece in rom_text.pieces_of(value)):
            yield life.plain(localization.rom_line(value))
    elif isinstance(value, dict):
        for name, inner in value.items():
            if name not in UNTOLD:
                yield from in_fields(inner)
    elif isinstance(value, (tuple, list)):
        for inner in value:
            yield from in_fields(inner)


def play(recipe: Recipe, answers: Callable[[Any, dict[str, Any]], Any], log: Any = None) -> Played:
    """The new game of a recipe, played with ``answers(game, detail)`` until its months or the game itself are over."""
    state = cartridge_save.boot_state()
    scenario_data.load_scenario_08086d6c(state, recipe.scenario)
    state.gba_rng_seed_word_020111bc = recipe.seed
    game = auto_player_strategy.NativeGame(state, lambda detail: given(detail))
    game.play_log = log
    draws, bounds, months, taken = 0, 0, 0, 0
    told: list[str] = []
    seen: set[str] = set()
    untold: dict[str, None] = {}
    plain_rand, plain_advance = type(rng).rand, commands._gba_rng_advance_08071500

    def drawn(count: int) -> None:
        nonlocal draws, bounds
        if count & 0xFFFF:
            draws += 1
            bounds = zlib.crc32((count & 0xFFFF).to_bytes(2, "little"), bounds)

    def rand(generator: Any, count: int) -> int:
        drawn(count)
        return plain_rand(generator, count)

    def advance(state: Any, count: int) -> Any:
        drawn(count)
        return plain_advance(state, count)

    def tell(lines: list[str]) -> None:
        told.extend(lines)
        seen.update(map(life.plain, lines))

    def heard() -> None:
        nonlocal taken
        tell(game.lines[taken:])
        taken = len(game.lines)

    def given(detail: dict[str, Any]) -> Any:
        heard()
        question = game_loop.question_of(state, detail)
        tell([localization.rom_line(line) for line in (*question.before, question.text)])
        seen.update(map(life.plain, (question.title, *(name for _row, name in question.rows), *question.field)))
        if left := [text for text in in_fields(detail) if text not in seen]:  # it may be a part of a line
            recent = "".join(map(life.plain, told[-400:]))
            untold.update((f"{detail['branch']}: {text}", None) for text in left if text not in recent)
        answer = answers(game, detail)
        if (sure := game_loop.sure_of(detail, answer)) is not None:  # asked behind the choice of a row
            tell([localization.rom_line(sure.text)])
        return answer

    type(rng).rand, commands._gba_rng_advance_08071500 = rand, advance
    try:
        with game.running():
            game.start((recipe.ruler,), difficulty=recipe.level, history_mode=recipe.mode)
            while game.branch != auto_player_strategy.GAME_OVER:
                if game.branch == auto_player_strategy.MONTH_BEGINS:
                    if months == len(recipe.answers):
                        break
                    months += 1
                    game.resume()
                else:
                    game.answer(given(game.detail))
    finally:
        type(rng).rand, commands._gba_rng_advance_08071500 = plain_rand, plain_advance
        if log is not None:
            log.close()
    heard()
    parts = life.whole(life.blocks(state))
    lines = zlib.crc32("\n".join(game.lines).encode("utf-8"))
    proof = f"{parts:08X} {draws}:{bounds:08X} {len(game.lines)}:{lines:08X}"
    return Played(months, game.branch == auto_player_strategy.GAME_OVER, proof, tuple(map(str, told)), tuple(untold))


def left_out(records: Iterable[dict[str, Any]], told: Iterable[str]) -> list[str]:
    """The first place where the log and the lines and questions of the game (``Played.told``, Japanese) do not agree."""
    records, shown = list(records), []
    dates = {record["text"] for record in records if record["kind"] == "date"}
    for line in told:
        if str(line).endswith("月") and str(line)[:-1].replace("年", "").isdigit():  # the banner of a new month, 0x08062F34
            if str(line) not in dates:
                return [f"no date {line} in the log"]
            continue
        date, blank, rulers = str(line).partition("月  ")
        if blank and " / " in rulers and date.replace("年", "").isdigit():  # several turns in one banner, 0x0806D138
            shown += (life.plain(f"{date}月{ruler}") for ruler in rulers.split(" / "))
        elif life.plain(line):
            shown.append(life.plain(line))
    written = [
        life.plain("{year}年{month}月".format_map(record) + record["args"]["ruler"]["name"] if record["kind"] == "turn" else record["text"])
        for record in records if record["kind"] in ("say", "numbers", "panel", "turn", "ask")]
    for place, (mine, wanted) in enumerate(itertools.zip_longest(written, shown), 1):
        if mine != wanted:
            return [f"sentence {place} of {len(shown)} is {wanted!r}, in the log {mine!r}"]
    return []


def recorded(recipe: Recipe) -> Callable[[Any, dict[str, Any]], Any]:
    left = [word.split(":") for month in recipe.answers for word in life.unpack(month)][::-1]

    def answer(_game: Any, detail: dict[str, Any]) -> Any:
        where = detail["stop_addr"]
        if not left or int(left[-1][0], 16) != where:
            raise AssertionError(
                f"0x{where:08X} asks, the recipe goes on at {left[-1:]}; after the correction of a rule gba_record_play_log_games.py records the games anew")
        return life.answer_value(left.pop()[1])

    answer.left = left
    return answer


def check_game(name: str, folder: Path) -> str:
    recipe, path = recipes()[name], folder / "game.jsonl"
    path.unlink(missing_ok=True)
    plain, answers = play(recipe, recorded(recipe)), recorded(recipe)
    logged = play(recipe, answers, play_log.PlayLog(path))
    _assert(plain == logged, f"{name}: the log changes the game: {plain} is {logged}")
    _assert(logged.proof == recipe.proof and not answers.left, f"{name}: another game than the recorded one: {logged}, {len(answers.left)} answers left")
    _assert(logged.over == bool(recipe.end) and logged.months == len(recipe.answers), f"{name}: {logged}")
    _assert(not logged.untold, f"{name}: neither told nor asked: " + "; ".join(logged.untold[:5]))
    faults = faults_of(path, ended=logged.over)
    _assert(not faults, f"{name}: " + "\n".join(faults[:5]))
    records = play_log.read_records(path)
    _assert(not (apart := left_out(records, plain.told)), f"{name}: " + "".join(apart))
    _assert((written := proof_of(path)) == recipe.log, f"{name}: the log is {written}, recorded is {recipe.log}; after a wanted change gba_record_play_log_games.py records it anew")
    families = Counter(record["event_type"] for record in records) + Counter(record["kind"] for record in records if record["kind"] in ("date", "turn", "owner", "end"))
    _assert(set(recipe.families.split()) <= set(families), f"{name}: no {sorted(set(recipe.families.split()) - set(families))}")
    begun = logged.months + (not logged.over)  # a game that is not over stands where the next month has begun
    _assert(families["date"] == begun, f"{name}: {families['date']} months in the log, {begun} have begun")
    if recipe.end:
        _assert(records[-1]["result"] == recipe.end, f"{name}: ends with {records[-1]}")
    for language in LANGUAGES:
        with speaking(language):
            for record in records:
                if "text_key" in record or "parts" in record:
                    text = play_log.render(record)
                    _assert(text and not FORBIDDEN.search(text), f"{name}, {language}: {text!r}")
    return f"{name}: {logged.months} months, {len(records)} records, {sum(record['kind'] == 'ask' for record in records)} answers, {dict(sorted(families.items()))}"


@cache
def recipes() -> dict[str, Recipe]:
    """``play_log_games.csv``: lines ``game, start | end | families | proof | log | month, value``."""
    games: dict[str, dict[str, list[str]]] = {}
    for game, what, value in rom_tables.table(ROOT, "play_log_games.csv")[1]:
        if game != CONSOLE:
            games.setdefault(game, {}).setdefault(what, []).append(value)
    out = {}
    for game, rows in games.items():
        scenario, ruler, mode, level, seed = rows["start"][0].split()
        words = (rows[what][0] for what in ("end", "families", "proof", "log"))
        out[game] = Recipe(int(scenario), int(ruler), mode, level, int(seed), *words, tuple(rows["month"]))
    return out


def check_games(words: Iterable[str] = ()) -> str:
    names = [name for name in recipes() if not words or any(word in name for word in words)]
    _assert(names, f"no recorded game for {words}")
    with tempfile.TemporaryDirectory() as folder, speaking("ja"):
        for name in names:
            print("  " + check_game(name, Path(folder)), flush=True)
    missing = FAMILIES - {"name", "internal"} - set(" ".join(recipes()[name].families for name in names).split())  # those two are never a sentence's own
    _assert(words or not missing, f"no recorded game has {sorted(missing)}")
    return f"{len(names)} recorded games, the same with and without the log"


# ---- the console -----------------------------------------------------------------------------------------------------
CONSOLE = "console"  # lines ``console, session, random word`` of play_log_games.csv; the first two are played in every language
MONTHS = 3  # of a session
START = 0x080F0520  # the last sentence of the menu of a new game, before the log begins
WORDS = {"text", "title", "rows", "closed", "map", "answer"}  # they stand in the language of the game
GOVERNOR = "text.460"  # 0x080E666C
WANTED = {"battle", "numbers", "panel", "governor False", "governor True"}  # what the sessions have to meet, a governor refused and appointed
QUESTIONS = 100  # and so many different questions


class Hears(play_log.PlayLog):
    """The log, and beside it every question with its answer as the game gave them."""

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.given: list[tuple[play_log.Question, Any]] = []

    def ask(self, state: Any, question: play_log.Question, answer: Any) -> None:
        self.given.append((question, answer))
        super().ask(state, question, answer)


def answer_told(question: play_log.Question, answer: Any) -> Any:
    """What the record has to say of an answer: yes or no, the number, the words of the rows, the place on the map; None for the way back."""
    marked, rows = (answer,) if isinstance(answer, int) else tuple(answer), dict(question.rows)
    if question.way == "yes_no":
        return answer != 0
    if 0xFFFF in marked and 0xFFFF not in rows:
        return None
    if question.way == "rows":
        return [localization.rom_line(rows[row]) for row in marked]
    if question.way == "amount" or answer not in rows:
        return answer if question.way == "amount" else [answer % 20, answer // 20] if question.way == "cell" and answer != 0xFFFE else None
    return localization.rom_line(rows[answer])


def ends_of(events: Iterable[Any]) -> list[str]:
    """How the games of a tape end: the country is united, the player leaves (the questions of ``0x08075010``), or nobody is left to play."""
    out, left, unified = [], False, False
    for event in events:
        if isinstance(event, tapes.Asked):
            left = any(call[0] in (0x0807505C, 0x080750AC) for call in event.place.calls)
        elif isinstance(event, tapes.Mark):
            unified = event.what != "start" and (unified or event.what == "unified")
            if event.what in ("title", "game over"):
                out.append("unified" if unified else "left" if left else "defeat")
    return out


def check_recorded(words: Iterable[str] = ()) -> str:
    """The games of the ROM with the log; ``recorded_games_audit`` compares their questions, draws and memory, here the records are read."""
    count, played, backs, ends = Counter(), [], Counter(), Counter()

    class Logged(beside.Beside):
        def __init__(self, name: str, events: list[Any]) -> None:
            super().__init__(name, events)
            self.shown_words: list[str] = []  # the sentences of the ROM in their order
            self.log = self.line.game._log = Hears(folder / f"{name}.jsonl")
            played.append(self)

        def printed(self, paper: Any, where: str) -> None:
            self.shown_words += self.told
            super().printed(paper, where)

        def commanded(self, detail: dict[str, Any]) -> bool:
            """As ``game_loop._run_command_loop_08019b4c`` writes it."""
            self.line.game._show_command_lines_080b1540(detail)
            field = game_loop.ANSWER_FIELDS_08019658.get(str(detail.get("branch", "")))
            question = game_loop.question_of(self.state, detail) if field else None
            if question is not None and question.before:
                self.log.hear(self.state, question.before)
                question = question._replace(before=())
            answered = self.line.game._answer_command_08019658(detail)
            if question is not None:
                self.log.ask(self.state, question, getattr(self.state, field))
            return answered

        def ends(self, detail: dict[str, Any]) -> bool:
            self.line.game._show_command_lines_080b1540(detail)
            self.log.end(self.state)
            return super().ends(detail)

    plain = commands.gba_player_console

    def console(ask: Any, keys: Any = None, month_begins: Any = None) -> Any:
        return plain(ask, keys, month_begins or played[-1].log.month_begins)

    tape = tapes.read_games()
    names = [name for name in tape if (any(word in name for word in words) if words else name in beside.CORE)]
    patched = mock.patch.object(beside, "Beside", Logged), mock.patch.object(commands, "gba_player_console", console)
    with tempfile.TemporaryDirectory() as place, speaking("ja"), patched[0], patched[1]:
        folder = Path(place)
        results = [result for group in beside.groups(names, tape) for result in beside.one(group)]
        for game in played:
            game.log.close()
        for name, _counts, bad in results:
            _assert(not bad, f"{name} with a log: {bad}")
        for game in played:
            if not game.log.path.is_file():
                asked = [event for event in game.events if isinstance(event, tapes.Asked) or isinstance(event, tapes.Mark) and event.what not in ("cartridge", "start", "title menu")]
                _assert(not asked, f"{game.name}: no log of {asked[:1]}")
                continue  # the title only: the saved game cannot be read
            faults, records = faults_of(game.log.path), play_log.read_records(game.log.path)
            _assert(not faults, f"{game.name}: " + "; ".join(faults[:5]))
            told, begin = tapes.Told([told_by(records)]), 0
            for number, word in enumerate(game.shown_words, 1):
                at = told.find(word, begin)
                _assert(at >= 0, f"{game.name}: sentence {number} of the {len(game.shown_words)} of the ROM is not in the records")
                begin = at + int(word.split("-")[0], 36)
            answers = [record["answer"] for record in records if record["kind"] == "ask"]
            _assert(len(answers) == len(game.log.given), f"{game.name}: {len(answers)} questions in the records, {len(game.log.given)} were put")
            for number, (answer, (question, given)) in enumerate(zip(answers, game.log.given), 1):
                _assert(answer == answer_told(question, given), f"{game.name}: question {number} {question.text!r} was answered with {given!r}, the record says {answer!r}")
                backs[question.way] += answer is None
            result, wanted = [record["result"] for record in records if record["kind"] == "end"], ends_of(game.events)
            _assert(result == wanted, f"{game.name}: the records end with {result}, the games of the ROM with {wanted}")
            ends.update(result)
            count.update(games=1, sentences=len(game.shown_words), records=len(records), questions=sum(record["kind"] == "ask" for record in records))
    _assert(words or ends["left"] and all(backs[way] for way in ("row", "rows", "amount", "cell")), f"the games do not meet every way back and a player who leaves: {backs}, {ends}")
    return (f"{count['games']} games of the ROM, {count['sentences']} of its sentences in {count['records']} records, {count['questions']} questions with their answers, "
            f"{backs.total()} of them the way back, {ends.total()} ends")


def sessions() -> list[int]:
    return [int(value) for game, _what, value in rom_tables.table(ROOT, "play_log_games.csv")[1] if game == CONSOLE]


def met(records: Iterable[dict[str, Any]]) -> set[str]:
    """What of ``WANTED`` a log holds, and the keys of its questions."""
    out = set()
    for record in records:
        out |= {record["kind"]} & WANTED
        if record["kind"] == "ask" and "text_key" in record:
            out.add(record["text_key"])
            if record["text_key"] == GOVERNOR:
                out.add(f"governor {record['answer']}")
    return out


def lacking(found: set[str]) -> list[str]:
    left, asked = sorted(WANTED - found), len(found - WANTED)
    return left if asked >= QUESTIONS else [*left, f"{QUESTIONS - asked} questions"]


def typed(seed: int, log: Any, folder: Path) -> Console:
    """The session of a random word, with a cartridge of its own that is empty."""
    cartridge = folder / "game.sav"
    cartridge.unlink(missing_ok=True)
    cartridge_save.insert(cartridge_save.Cartridge(cartridge))
    try:
        (console := Console(seed, log)).play()
    finally:
        cartridge_save.insert(None)
    return console


@contextlib.contextmanager
def inserted(card: Path) -> Iterator[None]:
    cartridge_save.insert(cartridge_save.Cartridge(card))
    try:
        yield
    finally:
        cartridge_save.insert(None)


WITHOUT, WITH = "1", "2"  # the rows of the first question of a new game, whether it has the expansion


class Over(Exception):
    """The months of a typed session are over."""


class Silence:
    """A log that writes nothing."""

    def hear(self, *_said: Any) -> None:
        """Every call of a log comes here."""

    ask = end = month_begins = close = hear


class Console:
    """A session of ``SangokushiGame`` typed by chance; the random word names scenario and ruler too. ``typed`` holds the answers, ``shown`` the sentences, windows and questions in the
    order in which the screen prints them, whether the log hears them or not; without the headings the program puts over its menus."""

    def __init__(self, seed: int, log: Any, first: Iterable[str] = (), months: int = MONTHS) -> None:
        """``first``: the rows of the menus of the new game instead of those that the random word names."""
        self.chance, self.months, self.first = random.Random(seed), months, [*first] or [WITHOUT, str(seed % 6 + 1), str(seed % 5 + 1)]
        self.typed: list[str] = []
        self.shown: list[str] = []
        self.printed: list[str] = []
        self.paper: list[str] = []  # everything that was printed
        self.window, self.cells, self.marking = "", {}, False
        self.game = game_loop.SangokushiGame(log)

    def print(self, *words: Any, **_more: Any) -> None:
        self.printed.append(" ".join(map(str, words)))
        self.paper.append(self.printed[-1])

    def input(self, prompt: Any = "") -> str:
        self.paper.append(str(prompt))
        self.typed.append(self.answer(str(prompt)))
        self.printed.clear()
        return self.typed[-1]

    def answer(self, prompt: str) -> str:
        chance, playing, t = self.chance.random(), self.game._log is not None, localization.t
        if t("common.press_enter") in prompt:
            return ""
        if t("confirm.suffix") in prompt:
            return "y" if not playing or chance < 0.6 else "n"
        if t("fieldmap.prompt") in prompt:
            if self.cells["can_start"] and chance < 0.03:
                return "1"
            if self.cells["can_leave"] and chance < 0.25:
                return "0"
            cell = self.chance.choice(list(self.cells["cells"]))
            return f"{cell % 20},{cell // 20}"
        if t("menu.choice_prompt") in prompt:
            rows: list[int] = []
            for line in reversed("\n".join(self.printed).split("\n")):
                if row := re.match(r"  ( ?\d+)\. ", line):
                    rows.append(int(row[1]))
                elif rows and not re.match(r"  s\. |\s*$", line):  # ``s`` sorts a list
                    break
            if t("map.legend") in "\n".join(self.printed):  # the cities stand on the map with their numbers
                rows += range(43, 0, -1)
            if not playing:
                return self.first.pop(0) if self.first else str(max(rows))
            return "0" if 0 in rows and chance < 0.25 else str(self.chance.choice([row for row in rows[::-1] if row]))
        if limits := re.search(r"\((\d+)-(\d+), (\w+)=", prompt):
            low, high = int(limits[1]), int(limits[2])
            return limits[3] if chance < 0.15 else str(self.chance.choice((low, high, self.chance.randint(low, high), high + 1)))
        raise AssertionError(f"the console asks {prompt!r}")

    def show(self, text: str, own: bool = False) -> None:
        """``own``: the text is in the language of the player already."""
        kinds = {piece.kind for piece in rom_text.pieces_of(text) if isinstance(piece, rom_text.Piece)}
        if self.game._log is None or "turn" in kinds or START in play_log._addresses(text):
            return
        if text and life.plain(text) not in headings():  # the icons of a battle have no heading
            self.shown.append(life.plain(text if own else localization.rom_text(text) if "panel" in kinds else localization.rom_line(text)))

    def play(self) -> None:
        loop, game = game_loop, self.game
        plain = {name: getattr(loop, name) for name in ("display_rom_message", "confirm_rom", "display_rom_menu", "display_menu")}
        amount, cell, month, marks = game._read_amount_080b1064, game._pick_cell, game._month_begins_08062f34, game._pick_many_080af768

        def message(text: str) -> None:
            if text is not self.window:
                self.show(text)
            if text is game._window_0202261c[1]:  # it stays, the console prints it again
                self.window = text
            plain["display_rom_message"](text)

        def asking(name: str) -> Callable[..., Any]:
            def asked(text: str, *more: Any, **words: Any) -> Any:
                if not self.marking:
                    self.show(text, own=name == "display_menu")
                return plain[name](text, *more, **words)
            return asked

        def many(text: str, detail: dict[str, Any], **more: Any) -> Any:  # the list is printed again after every mark, and is one question
            self.show(text)
            self.marking = True
            try:
                return marks(text, detail, **more)
            finally:
                self.marking = False

        def number(text: str, low: int, high: int) -> int:
            self.show(text)
            return amount(text, low, high)

        def place(detail: dict[str, Any]) -> int:
            self.cells = detail
            return cell(detail)

        def begins(state: Any) -> None:
            if game._log is not None:
                self.months -= 1
                if self.months < 0:
                    raise Over
            month(state)

        with contextlib.ExitStack() as stack:
            for name in ("confirm_rom", "display_rom_menu", "display_menu"):
                stack.enter_context(mock.patch.object(loop, name, asking(name)))
            stack.enter_context(mock.patch.multiple(loop, display_rom_message=message, clear_screen=lambda: None))
            stack.enter_context(mock.patch.multiple(game, _read_amount_080b1064=number, _pick_cell=place, _month_begins_08062f34=begins, _pick_many_080af768=many))
            for module in (loop, sys.modules[plain["display_menu"].__module__]):
                stack.enter_context(mock.patch.multiple(module, create=True, input=self.input, print=self.print))
            stack.callback(game.play_log.close)
            stack.enter_context(contextlib.suppress(Over))
            game._enter_title_08089c3c()
            game._new_game_08089c8e()


def headings() -> frozenset[str]:
    """The words of the program over its menus, as the screen shows them."""
    tables = game_loop._COMMAND_LISTS_08019658, game_loop._COMMAND_MENUS_08019658, game_loop._COMMAND_MARKS_080AF768
    names = *play_log.HEADINGS, *(row[0] for table in tables for row in table.values())
    return frozenset(map(life.plain, (*names, *map(localization.rom_line, names), localization.t("watch.title"))))


def not_on_screen(records: Iterable[dict[str, Any]], shown: Iterable[str]) -> list[str]:
    """The first place where the log and the screen of the console do not agree."""
    words = headings()
    written = [text for record in records if record["kind"] in ("say", "numbers", "panel", "ask") and (text := life.plain(record["text"])) not in words]
    for place, (mine, wanted) in enumerate(itertools.zip_longest(written, shown), 1):
        if mine != wanted:
            return [f"sentence {place} on the screen is {wanted!r}, in the log {mine!r}"]
    return []


def check_console() -> str:
    """Sessions typed by chance: the log holds what the screen prints, and the game does not notice."""
    said, found = Counter(), set()
    with tempfile.TemporaryDirectory() as place, speaking("ja"):
        folder = Path(place)
        for number, seed in enumerate(sessions()):
            silent, first = typed(seed, Silence(), folder), []
            memory = life.whole(life.blocks(silent.game.state))
            for language in LANGUAGES if number < 2 else LANGUAGES[number % 4:][:1]:
                path = folder / f"{seed}.{language}.jsonl"
                with speaking(language):
                    console = typed(seed, play_log.PlayLog(path), folder)
                    records, faults = play_log.read_records(path), faults_of(path)
                    left = life.whole(life.blocks(console.game.state))
                    _assert(console.typed == silent.typed and left == memory, f"session {seed}, {language}: the log changes the game")
                    _assert(not faults, f"session {seed}, {language}: " + "\n".join(faults[:5]))
                    _assert(not (apart := not_on_screen(records, console.shown)), f"session {seed}, {language}: " + "".join(apart))
                bare = [{name: value for name, value in record.items() if name not in WORDS} for record in records]
                _assert(bare == (first := first or bare), f"session {seed}: the game is told otherwise in {language}")
            said.update(record["kind"] for record in records)
            found |= met(records)
    left = lacking(found)
    _assert(not left, f"the sessions do not meet {', '.join(left)}; after the correction of a rule gba_record_play_log_games.py looks for others")
    return f"{len(sessions())} sessions like their screen, two of them in {len(LANGUAGES)} languages, {len(found - WANTED)} different questions, {dict(sorted(said.items()))}"


# A game with the expansion: the random word, its months, and the rows of the menus of the new game.  Together they ask everything that 修改档案 asks.
EXPANDED = ((91, 3, "2 3 1"), (57, 3, "2 3 1"), (114, 3, "2 3 1"))
EDITING = {"どのファイルですか？", "どの武将ですか？", "どの都市ですか？", "特技", "武力を入力してください", "人口（百人）を入力してください"}


def check_expansion() -> str:
    """Sessions with the expansion, typed by chance: the log holds what the screen prints, and what it says of the files that the player changes."""
    said, asked = Counter(), set()
    with tempfile.TemporaryDirectory() as place, speaking("ja"):
        for (seed, months, first), language in itertools.product(EXPANDED, LANGUAGES):
            path = Path(place) / f"{seed}.{language}.jsonl"
            with speaking(language), inserted(Path(place) / f"{seed}.{language}.sav"):
                console = Console(seed, play_log.PlayLog(path), first.split(), months)
                console.play()
                records, faults = play_log.read_records(path), faults_of(path)
                words = f"expansion, session {seed}, {language}"
                _assert(not faults, f"{words}: " + "\n".join(faults[:5]))
                _assert(not (apart := not_on_screen(records, console.shown)), f"{words}: " + "".join(apart))
            _assert(records[0].get("text_key") == "log.begin_expansion", f"{words}: the log begins with {records[0].get('text_key')}")
            said.update(record["kind"] for record in records)
            asked |= {record["wording"] for record in records if record.get("text_key") == "panel.editing"}
    _assert(EDITING <= asked, f"the sessions do not ask {sorted(EDITING - asked)}")
    return f"{len(EXPANDED)} sessions in {len(LANGUAGES)} languages, {len(asked)} different questions about the files, {dict(sorted(said.items()))}"


# ---- names that are words ---------------------------------------------------------------------------------------------
# A name that somebody registers and one of the same length that no text of the game holds.  The first two are new rulers.
NAMED = {"劉備": "噛覗", "金": "猫", "民": "鼠", "商人": "喋掴", "兵糧": "餓飢", "許昌": "泥塗", "玉璽": "棒捻", "休養": "飽脳"}
RULERS = 2
SESSIONS = (  # random word, months, and the rows of the menus of the new game: without the expansion, the scenario, a new ruler with his city and people, registered officers
    (3, 3, "1 2 17 2 7 1 2 3 4 5 7 18 1 1 1 2 20 2 2 1 2"),
)


def register(names: Iterable[str]) -> None:
    """The editor ``0x0808458C`` writes these people on the cartridge that is inserted, and shows every page in four languages."""
    names, state = list(names), cartridge_save.boot_state()
    state.gba_rng_seed_word_020111bc = 1
    rows = [row for at in range(len(names)) for row in (int(at >= RULERS), 0)] + [NONE]
    written = names[:]

    def answer(detail: dict[str, Any]) -> Any:
        branch, stop = detail["branch"], int(detail["stop_addr"])
        faults = panels.unshown(state, detail)
        _assert(not faults, f"the editor at 0x{stop:08X}: {faults}")
        if stop in (0x080905A4, 0x080906CC):
            return rows.pop(0)
        if branch == "player_name_08086480":
            return written.pop(0)
        if branch == "player_reading_08086898":
            return "ｱ"
        if branch == "player_abilities":
            left, given = detail["points"], []
            for low in detail["base"]:
                given.append(low + min(left, detail["most"] - low))
                left -= given[-1] - low
            return tuple(given)
        if branch == "player_face_0808fe3c":
            return next(face for face in range(1, detail["count"] + 1) if face not in detail["taken"])
        if branch == "player_amount_080b1064":
            return detail["high_080b1064"]
        return int(branch == "player_agrees_080b00d8" and stop != 0x08082AC4)  # nobody has a parent among them

    with commands.gba_player_console(answer):
        registered_officers.registered_officers_0808458c(state)
    _assert(not written, f"nobody is registered as {written}")


def check_names() -> str:
    """What the screen and the log of two sessions with other names print is the same, but for the names."""
    lines, records, said = 0, 0, Counter()
    with tempfile.TemporaryDirectory() as place, speaking("ja"):
        cards = []
        for names in (NAMED, NAMED.values()):
            cards.append(Path(place) / f"{len(cards)}.sav")
            with inserted(cards[-1]):
                register(names)
        for seed, months, first in SESSIONS:
            for language in LANGUAGES:
                papers, logs = [], []
                for card in cards:
                    path = Path(place) / f"{seed}.{language}.{card.stem}.jsonl"
                    with speaking(language), inserted(card):
                        console = Console(seed, play_log.PlayLog(path), first.split(), months)
                        console.play()
                        faults = faults_of(path)
                    papers.append(console.paper)
                    logs.append(path.read_text(encoding="utf-8").splitlines())
                    _assert(not faults, f"names, session {seed}, {language}: " + "\n".join(faults[:5]))
                for what, (mine, other) in (("screen", papers), ("log", logs)):
                    for at, (text, twin) in enumerate(itertools.zip_longest(mine, other, fillvalue="")):
                        for name, sign in NAMED.items():
                            said[name] += twin.count(sign)
                            twin = twin.replace(sign, name)
                        _assert(text == twin, f"names, session {seed}, {language}, line {at + 1} of the {what}: {text!r}, with other names {twin!r}")
                lines, records = lines + len(papers[0]), records + len(logs[0])
    silent = sorted(set(NAMED) - set(+said))
    _assert(not silent, f"the sessions do not name {silent}")
    return f"{len(SESSIONS)} sessions in {len(LANGUAGES)} languages, {lines} lines on the screen and {records} in the log, the names {dict(said)}"


def check_loads() -> str:
    before, after = scenario_data.build_scenario(1), scenario_data.build_scenario(3)
    line = commands._gba_ruler_text(0x080EACAC)
    question = play_log.Question("yes_no", commands._gba_visit_text(play_log.READ_IT) % (commands._gba_visit_text(0x081E1AF8), commands._gba_visit_text(0x081E1A64)))
    with tempfile.TemporaryDirectory() as folder, speaking("ja"):
        for answer, wanted in ((True, "begin date say ask begin date say"), (False, "begin date say ask say")):
            log = play_log.PlayLog(Path(folder) / f"{answer}.jsonl")
            log.hear(before, (line,))
            log.ask(before, question, answer)
            now = after if answer else before
            log.hear(now, ())  # the first look at the map may come before the first line
            log.hear(now, (line,))
            log.close()
            kinds = " ".join(record["kind"] for record in play_log.read_records(log.path))
            _assert(kinds == wanted, f"a load answered with {answer}: {kinds}, not {wanted}")
        log = play_log.PlayLog(Path(folder) / "unreadable.jsonl")
        log.hear(before, (line,))
        log.ask(before, question, True)
        log.hear(before, (commands._gba_visit_text(play_log.NOT_READ),))  # 0x080757EC: the checksum is wrong
        log.hear(before, (line,))
        log.close()
        kinds = " ".join(record["kind"] for record in play_log.read_records(log.path))
        _assert(kinds == "begin date say ask say say", f"a game that cannot be read: {kinds}")
    return "a loaded game begins anew without a change of owner; a refused one and one that cannot be read go on"


def check_ends() -> str:
    """The end of a game: the country is united, the player leaves (``0x08075010``), or nobody is left to play; the next game begins anew."""
    state = scenario_data.build_scenario(1)
    line = commands._gba_ruler_text(0x080EACAC)
    won = commands._gba_ruler_text(next(address for address, event in play_log._tables()[0].items() if event.result == "unified")) % (commands._gba_force_name_08061ccc(state, commands.gba_city_owner_force_080a8960(state, 0)), 200)
    again, over = commands._gba_ruler_text(0x080EAB14), commands._gba_ruler_text(0x080EAB34)  # 0x0807505C: no is the title, 0x080750AC: yes is
    games: tuple[tuple[str, tuple[Any, ...], tuple[tuple[Any, bool], ...]], ...] = (
        ("unified", (won, line), ()), ("defeat", (line,), ()), ("left", (line,), ((again, False),)), ("defeat", (line,), ((again, True),)),
        ("left", (line,), ((over, True),)), ("defeat", (line,), ((over, False),)), ("defeat", (line,), ((over, True), (again, True))),
    )
    with tempfile.TemporaryDirectory() as folder, speaking("ja"):
        log = play_log.PlayLog(Path(folder) / "games.jsonl")
        try:
            for _result, lines, asked in games:
                log.hear(state, lines)
                for question, answer in asked:
                    log.ask(state, play_log.Question("yes_no", question), answer)
                log.end(state)
        finally:
            log.close()
        records = play_log.read_records(log.path)
    ends, begins = [record["result"] for record in records if record["kind"] == "end"], sum(record["kind"] == "begin" for record in records)
    _assert(ends == [game[0] for game in games], f"seven games in one file end with {ends}")
    _assert(begins == len(games), f"{begins} of the {len(games)} games in one file begin")
    return f"{len(games)} games in one file, each with its own beginning and end"


def check_away() -> str:
    """A game that was put away goes on in its file: what was told after that moment is no part of it."""
    state = scenario_data.build_scenario(1)
    first, later, other = (commands._gba_ruler_text(address) for address in (0x080EACAC, 0x080EACB4, 0x080F0BB0))
    with tempfile.TemporaryDirectory() as folder, speaking("ja"):
        path = Path(folder) / "game.jsonl"
        log = play_log.PlayLog(path)
        log.hear(state, (first,))
        kept = pickle.dumps(log)
        log.hear(state, (later, later, later))
        log.close()
        again = pickle.loads(kept)
        again.path = path
        again.hear(state, (other,))
        again.close()
        said = [record["text"] for record in play_log.read_records(path) if record["kind"] == "say"]
        _assert(said == [localization.rom_line(first), localization.rom_line(other)], f"a game that was put away goes on with {said}")
        path.write_bytes(path.read_bytes()[:40])
        shorter = pickle.loads(kept)
        shorter.path = path
        try:
            shorter.hear(state, (other,))
        except ValueError:
            pass
        else:
            raise AssertionError("the game goes on in a file that has lost its beginning")
        finally:
            shorter.close()
    return "a game that was put away goes on where it stood, never in a file that has lost its beginning"


def check_months() -> str:
    state = scenario_data.build_scenario(1)
    line, city = commands._gba_ruler_text(0x080EACAC), state.get_city(0)

    def month_passes() -> None:
        raw = bytearray(state.gba_scenario_header_raw)
        raw[2] += 1
        state.gba_scenario_header_raw = bytes(raw)
        log.month_begins(state)

    header = bytearray(state.gba_scenario_header_raw)
    header[2] = 2
    state.gba_scenario_header_raw = bytes(header)
    with tempfile.TemporaryDirectory() as folder, speaking("ja"):
        log = play_log.PlayLog(Path(folder) / "game.jsonl")
        try:
            log.hear(state, (line,))
            state.gba_month_lines_08062ea0 = ()
            commands._gba_keep_lines(state, (line,))  # said in February, heard in April
            record = bytearray(city.gba_runtime_raw_record)
            record[0x18] = 1 if record[0x18] != 1 else 2
            city.gba_runtime_raw_record = bytes(record)
            month_passes()
            month_passes()
            log.hear(state, (*commands._gba_take_month_lines(state), line))
        finally:
            log.close()
        told = " ".join(f"{record['kind']}{record['month']}" for record in play_log.read_records(log.path))
    _assert(told == "begin2 date2 say2 say2 owner2 date3 date4 say4", f"two months without a stop: {told}")
    return "two months without a stop: their dates, and the city that changed hands before them"


# ---- planted faults -----------------------------------------------------------------------------------------------------
def check_faults() -> str:
    """Every check finds what it is there for."""
    def caught(what: str, run: Callable[[], Any]) -> None:
        try:
            left = run()
        except (AssertionError, ValueError):
            found.append(what)
            return
        _assert(left, f"nobody has found: {what}")
        found.append(what)

    found: list[str] = []
    stamp = (194, 12, 0, None)
    line = commands._gba_ruler_text(0x080EACAC)
    caught("a line whose origin is lost", lambda: play_log.record_of(str.__str__(line) + "だ", stamp))
    caught("a line with the program's own words", lambda: play_log.record_of(line + "敵だ", stamp))
    caught("an open place", lambda: play_log.record_of(commands._gba_ruler_text(0x080D8F6C), stamp))
    caught("a text without a row", lambda: play_log.record_of(rom_text.text_from_rom(0x080D8F6D, "戦略"), stamp))
    caught("a sentence in an f-string", lambda: own_sentences("def f(state, name):\n    _gba_show_080b1540(state, f'{name}が来た', 3)\n"))
    caught("a sentence behind a name", lambda: own_sentences("def f(state):\n    text = '敵が来た'\n    _gba_keep_lines(state, (text,))\n"))
    caught("joined words", lambda: own_sentences("def f(state, names):\n    battle_box_080b1444(state, '、'.join(names))\n"))
    caught("a closed row that is none", lambda: play_log.question_record(play_log.Question("row", line, "", ((1, line),), (2,)), 1, stamp))
    name, recipe = next((name, recipe) for name, recipe in recipes().items() if recipe.end == "defeat")
    with tempfile.TemporaryDirectory() as place, speaking("ja"):
        path, broken = Path(place) / "game.jsonl", Path(place) / "broken.jsonl"
        told = play(recipe, recorded(recipe), play_log.PlayLog(path)).told
        records = play_log.read_records(path)
        _assert(not faults_of(path, ended=True) and not left_out(records, told) and proof_of(path) == recipe.log, f"{name} is faulty itself")
        say = next(at for at, record in enumerate(records) if record["kind"] == "say" and "args" in record)
        fight = next(at for at, record in enumerate(records) if record["kind"] == "battle")
        month = [at for at, record in enumerate(records) if record["kind"] == "date"][1]
        ask = [at for at, record in enumerate(records) if record["kind"] == "ask"][5]
        deed, field = next((at, field) for at, record in enumerate(records) if record["kind"] == "say" and isinstance(record.get("args"), list)
                           if isinstance(first := record["args"][0], dict) and (field := play_log.FIELDS.get((first.get("role"), "officer"))) in record)

        def with_record(at: int, without: str = "", **changed: Any) -> list[str]:
            """The faults of the log without a record, or with a record that is changed or lacks a field."""
            rows = list(records)
            if changed or without:
                rows[at] = {name: value for name, value in {**rows[at], **changed}.items() if name != without}
            else:
                del rows[at]
            return written("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))

        def written(data: str) -> list[str]:
            broken.write_bytes(data.encode("utf-8"))
            return faults_of(broken, ended=True)

        whole = path.read_bytes().decode("utf-8")
        text = records[say]["text"]
        caught("a text cut short", lambda: with_record(say, text=text[:-1]))
        caught("another name in the text", lambda: with_record(say, args=[*records[say]["args"][:-1], "x"]))
        caught("the scores of a strategy", lambda: with_record(say, text=text + " [策略评分] 12"))
        caught("an address", lambda: with_record(say, text="0x080D8F6C"))
        caught("an unknown field", lambda: with_record(say, seed=1))
        caught("an empty text", lambda: with_record(say, text=""))
        who, *others = records[deed]["args"]
        caught("a name without a role", lambda: with_record(deed, args=[{name: value for name, value in who.items() if name != "role"}, *others]))
        caught("a role without its field", lambda: with_record(deed, without=field))
        caught("a question without its answer", lambda: with_record(ask, without="answer"))
        caught("a battle that never began", lambda: with_record(fight))
        caught("a month left out", lambda: with_record(month))
        caught("a game without its end", lambda: with_record(len(records) - 1))
        said = [at for at, record in enumerate(records) if record["kind"] == "say"]
        for what, at in (("the first sentence", said[0]), ("a sentence in the middle", said[len(said) // 2]), ("the last sentence", said[-1])):
            caught(f"{what} left out", lambda: left_out(records[:at] + records[at + 1:], told))
        caught("a question left out", lambda: left_out(records[:ask] + records[ask + 1:], told))
        pair = next(at for at in said[9:] if records[at + 1]["kind"] == "say" and records[at + 1]["text"] != records[at]["text"])
        caught("two sentences in the other order", lambda: left_out([*records[:pair], records[pair + 1], records[pair], *records[pair + 2:]], told))
        caught("a sentence told twice", lambda: left_out(records[:said[9]] + records[said[9]:said[9] + 1] + records[said[9]:], told))
        caught("a file cut in a line", lambda: written(whole[:-20]))
        caught("a file cut between two lines", lambda: written("".join(whole.splitlines(True)[:-30])))
    first = next(name for name in life.CASES if len(life.ROM_RUNS[name].told.split()) > 3)
    rom = life.ROM_RUNS[first].told.split()
    plain = play_log.PlayLog._write
    dropped: list[Any] = []

    def crc_word(record: dict[str, Any]) -> str:
        words = life.plain(play_log.japanese(record))
        return f"{len(words)}:{zlib.crc32(words.encode('utf-16-le')):08X}"

    def deaf(log: Any, records: Iterable[dict[str, Any]]) -> None:
        records = list(records)
        said = [record for record in records if record["kind"] == "say" and crc_word(record) in rom]
        if said and not dropped:
            dropped.append(said[0])
            records.remove(said[0])
        plain(log, records)

    play_log.PlayLog._write = deaf
    try:
        caught("a sentence of the ROM left out", lambda: check_life((first,)) and None)
        _assert(dropped, f"{first}: no sentence of the ROM came by")
    finally:
        play_log.PlayLog._write = plain
    return f"{len(found)} planted faults found: {', '.join(found)}"


PARTS: dict[str, Callable[[], str]] = {
    "tables": check_tables, "source": check_source, "battles": check_battles, "life": check_life, "branches": check_branches,
    "games": check_games, "recorded": check_recorded, "console": check_console, "expansion": check_expansion, "names": check_names, "loads": check_loads, "ends": check_ends, "away": check_away, "months": check_months, "faults": check_faults,
}


def main(words: Iterable[str] = ()) -> int:
    words = tuple(words)
    if unknown := set(words) - set(PARTS):
        return audit_result.finish("play_log_audit", "", (), (f"no part {sorted(unknown)}; there are {', '.join(PARTS)}",))

    def said(name: str) -> Callable[[], None]:
        return lambda: print(f"{name}: {PARTS[name]()}", flush=True)

    return audit_result.parts("play_log_audit", ((name, said(name)) for name in PARTS if not words or name in words))


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("play_log_audit", lambda: main(sys.argv[1:])))
