"""Whole games with a player beside the ROM: every question, answer, random number, month, battle and save.

``recorded_games.csv`` was recorded: ``gba_build_recorded_games.py`` ran the code of the ROM from the title on, and a player who
chooses by chance answered.  Here the same games begin at the title with the same choices and the same seed.  Python has to
ask the same questions in the same order (place, words, what can be chosen) and gets the answers of the table.  Between two
questions it has to draw as many random numbers with the same limits and to print the sentences of the ROM.  ``game_loop`` asks
every question a second time, with the keys of the recorded player: it has to come to the same answer and to print the sentences,
the question and the numbers and words that the ROM wrote on the screen (``typed_command_line.py``), and shows the same page and every
sentence in the other languages (``panel_text_audit.unshown``, ``untold``).  The seed is
compared at every turn, and each month, behind a battle and after a load the sixteen sections of the memory that a saved game keeps and
the whole work memory outside of ``console_memory.LEFT_OUT``; a save gives the same 64 KiB.  No recording is needed beside the table, which holds hashes and no text of the ROM.

The first thing that differs ends a game: the line names the game, the question or the month, and what differs.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import multiprocessing
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import console_memory

import audit_result
import recorded_games as table
import run_game
from recorded_games import NONE, Asked, Drawn, Event, Mark, Said, Sorted
from typed_command_line import CommandLine, Printed, numbers_of

run_game._install_package_shell()
commands = importlib.import_module(f"{run_game.PKG}.game.commands")
game_loop = importlib.import_module(f"{run_game.PKG}.game.game_loop")
battle_ending = importlib.import_module(f"{run_game.PKG}.data.battle_ending")
battle_orders = importlib.import_module(f"{run_game.PKG}.data.battle_orders")
battle_player = importlib.import_module(f"{run_game.PKG}.data.battle_player")
battle_scene = importlib.import_module(f"{run_game.PKG}.data.battle_scene")
new_game = importlib.import_module(f"{run_game.PKG}.game.new_game")
system_menu = importlib.import_module(f"{run_game.PKG}.game.system_menu")
cartridge_save = importlib.import_module(f"{run_game.PKG}.data.cartridge_save")
csv_game_data = importlib.import_module(f"{run_game.PKG}.data.csv_game_data")
localization = importlib.import_module(f"{run_game.PKG}.data.localization")
rom_rng = importlib.import_module(f"{run_game.PKG}.data.rom_rng")
rom_tables = importlib.import_module(f"{run_game.PKG}.data.rom_tables")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")
panels = importlib.import_module("panel_text_audit")

CORE = (  # the games of the default run
    "7-commander", "102-steward", "139-steward", "208-schemer", "304-envoy", "305-envoy", "702-anything", "714-anything",
    "803-chain", "900-load", "1313-historian", "1432-tactician", "1448-tactician", "1899-besieged",
)
START, NO_CITY = 0xFFFE, 0xFF
HEARD = ("cli_lines_08062ea0", "cli_0809d490", "cli_lines_080b1540", "cli_080b1540", "cli_08091250", "cli_080a5fe8")
STOPS = (
    game_loop._COMMAND_LISTS_08019658, game_loop._COMMAND_MENUS_08019658, game_loop._COMMAND_MARKS_080AF768,
    game_loop._COMMAND_CONFIRMS_080B00D8, game_loop._COMMAND_AMOUNTS_080B1064,
)
# The other stops of the command loop: what they print of a detail that still holds the fields of the questions before.
ASKS = {
    "choice_080c6478": (), "submenu_080c6478": (),
    "diplomacy_condition_menu_080c6478": ("cli_0809d8f4", "cli_080a02c0"), "diplomacy_condition_amount_080b1064": ("cli_080d716c",),
    "diplomacy_condition_item_0801c5a4": ("cli_080f72d4",), **dict.fromkeys(game_loop._DIPLOMACY_QUESTIONS_080A02C0, ("cli_080b00d8",)),
}
KNOWN: set[str] = set()  # the texts, and the pages, that were shown in every language
GLOBAL, PICTURE = 0x02013500, 0x00100000
# Pages that the command line prints at once; the ROM waits for a key there: the traps of a battle, a treasure, the officers of a side.
SHOWN = ((0x0804B614, 0x0804B7E0), (0x0808BA3C, 0x0808BB4A), (0x08048F0C, 0x08048FE4))
# The keys under which a question holds its words.
WORDS = ("cli_080b00d8", "cli_080af800", "cli_080af768", "cli_cell", "cli_080b1064", "cli_080d716c", "cli_0801bbbc", "cli_080afa4c", "cli_080afb44", "title_080c6478")
ICONS = {  # the orders behind the pictures of 0x080BF360
    0x08032F54: battle_player.OWN_ORDERS, 0x0802C908: battle_orders.ATTACKS, 0x08056EE8: battle_orders.STRATAGEMS,
    0x0805A5B4: tuple(battle_ending._text_behind(0x081E4AA0 + 4 * kind) for kind in range(3)),
}
WIDE = {"policy_080c6478": 3}  # 終了 covers four cells of this board
LOOPS = {"page": 0x080C2BEA, "map city": 0x08019142}  # one key loop of the ROM asks this and nothing else does
FIXED = ("yesno", "page", "city page", "war page", "map city")  # two answers, or the keys of a page
SHELVES = ("rulers", "cities", "treasures", "areas")  # lists of which the ROM shows a part at a time
KEYS = {0x080196F8: 2, 0x080199F8: 1}  # the last lines of Python's menu are keys: START (機能) and SELECT (次の都市)
DIPLOMACY_YES = {
    "diplomacy_condition_accept_080b00d8": "gba_diplomacy_condition_confirm_080b00d8",
    "diplomacy_offer_080b0138": "gba_diplomacy_offer_confirm_080b0138",
    "diplomacy_propose_080b00d8": "gba_diplomacy_propose_confirm_080b00d8",
    "diplomacy_quit_080a128c": "gba_diplomacy_quit_confirm_080a128c",
}
DIPLOMACY_CONDITIONS = {
    "diplomacy_condition_menu_080c6478": "gba_diplomacy_condition_choice_080c6478",
    "diplomacy_condition_amount_080b1064": "gba_diplomacy_condition_amount_080b1064",
    "diplomacy_condition_item_0801c5a4": "gba_diplomacy_condition_item_0801c5a4",
}
UNASKED = (0x0804C8F2, 0x08018F88)  # the command line asks where 0x0804C594 waits 300 ticks for the B key, and behind every turn while nobody plays
STANDS = (0x0803D138, 0x0803D184, 0x0803D1D0, 0x0803D380, 0x0806D138)  # date and place of a battle and the flag of the month are drawn again and again; the command line prints them when they are new
WAITS = 0x0804C594  # it counts the 300 ticks in seconds, which the command line does not have
PUT_BACK = {0x080B5BAC: 0x080B550C}  # behind the words of the adviser stands the name again that the second function wrote
UNITS = (0x080B7A04, 0x080B9418)  # a unit without an officer stands there as 0 歩兵; the command line leaves it out
FOOT = table.screen_words("歩兵")[0]
SPREAD = (0x080ADF14, 0x080C26A0, 0x080C33C8, 0x080C41C0)  # pages of a list or of an officer: the command line prints all pages at once
ENGINES = 0x080B9118  # the units, and behind them the rams and catapults that are left; the command line names these in the question in front of the units
GOLD = 0x0809AF78  # one number behind a picture of gold
KEPT = {"choice_080c6478": "gba_menu_choice_080c609c", "submenu_080c6478": "gba_submenu_choice_080c609c"}  # where the answers of the two menus go


class Over(Exception):
    """The recorded game is played to its end."""


def named(event: Event | None) -> str:
    if event is None:
        return "is over"
    if isinstance(event, Mark):
        return f"is at '{event.what}'"
    if isinstance(event, Asked):
        return f"asks ({event.place.kind}) at {' '.join(f'{call:08X}' for call, _function in event.place.calls[:4])}"
    return "sorts a list"


class Beside:
    """Python's game, held against the events of one recorded game."""

    def __init__(self, name: str, events: list[Event]) -> None:
        self.name, self.events, self.at = name, events, 0
        self.state: Any = None
        self.drawn, self.running, self.limit = 0, 0, 0
        self.lines: list[object] = []
        self.said: list[str] = []
        self.turns, self.fighting, self.telling, self.months, self.question = False, False, False, 0, 0
        self.counts: Counter[str] = Counter()
        self.unseen: set[str] = set()  # what of the last question is not compared yet
        self.line = CommandLine()
        self.typed: list[int | str] = []  # the keys of the player since the command line asked
        self.asking: list[object] = []  # the words of the questions since then
        self.month_lines: list[object] = []  # what the command line has not printed yet
        self.before = ""  # what it printed since then beside the questions
        self.told: list[str] = []  # the sentences of the ROM since then
        self.unsorted: tuple[list[tuple[int, bytes]], dict[str, Any]] = [], {}  # the open list as it was before the player sorted it
        self.shown: list[Drawn] = []  # what the ROM wrote on the screen since then
        self.stands: dict[int, tuple[str, ...]] = {}  # what each function of the ROM wrote last
        self.spoken: dict[str, None] = {}  # every sentence of the game

    # ---- the tape ----
    def fails(self, what: str) -> None:
        raise AssertionError(f"game {self.name}, month {self.months}, question {self.question}: {what}")

    def next(self, pages: bool = False) -> Event | None:
        """The next event that Python has to match; the sentences before it are kept."""
        while self.at < len(self.events):
            event = self.events[self.at]
            if isinstance(event, Said):
                self.said.append(event.word)
            elif isinstance(event, Drawn):
                self.shown.append(event)
            elif isinstance(event, Sorted):
                self.sorts(event)
            elif not isinstance(event, Asked) or pages and event.place.kind == "page" or not self.only_shown(event):
                return event
            else:
                self.question = event.number
            self.at += 1
        return None

    @staticmethod
    def only_shown(asked: Asked) -> bool:
        calls, kind = asked.place.calls, asked.place.kind
        if kind in ("city page", "war page"):  # the page before a proposal to another ruler
            return any(call == 0x0809CD44 for call, _function in calls)
        return kind == "page" or any(low <= call + 4 < high for low, high in SHOWN for call, _function in calls[:5])

    def comes_to(self, event: Event | None, where: str) -> None:
        """Python has done what the ROM did up to this event."""
        if isinstance(event, Mark) and event.what == "stop":  # the recorder stopped in the middle
            if self.drawn != event.draws:
                self.fails(f"{where}: Python has drawn {self.drawn} random numbers, the ROM {event.draws}")
            self.at = len(self.events)
            raise Over
        if event is None:
            raise Over
        if event.draws != self.drawn:
            self.fails(f"{where}: Python has drawn {self.drawn} random numbers, the ROM {event.draws}")
        if event.bounds and event.bounds != table.bounds_word(self.running):
            self.fails(f"{where}: the limits of the random numbers up to number {self.drawn} are others")

    def passed(self) -> None:
        self.at += 1
        ahead = (event for event in self.events[self.at:] if isinstance(event, Mark) or isinstance(event, Asked) and not self.only_shown(event))
        self.limit = next((event.draws for event in ahead), self.drawn)
        if self.at >= len(self.events):
            raise Over

    def draws(self, bound: int) -> None:
        bound = bound & NONE
        if bound:
            if self.drawn >= self.limit:
                self.next()
                self.comes_to(self.next(), "one more random number") if self.at >= len(self.events) else None
                self.fails(f"Python draws one of {bound} as number {self.drawn + 1}, the ROM {named(self.next())} before that")
            self.drawn += 1
            self.running = table.bounds_hash(self.running, bound)

    def sorts(self, event: Sorted) -> None:
        """SELECT in the open list."""
        self.counts["sorts"] += 1
        listed = self.state.gba_officer_list_080af594
        self.typed += ["s", event.line]
        memory, _fights, beside = self.state.held()
        order = commands.gba_list_sort_080aec0c(self.state, event.line)
        cells, names = self.unsorted  # those of the first sorting count
        cells = console_memory.changed(console_memory.blocks(self.state.view), console_memory.blocks(memory)) + cells
        self.unsorted = cells, {name: value for name, value in beside.items() if value is not getattr(self.state, name)} | names
        if table.rows_hash(listed["officers"][row] for row in order) != event.rows:
            self.fails(f"the list of {listed['call']:08X} sorted by line {event.line} has another order")

    # ---- the command line ----

    def screen(self, question: Callable[[Any], Any], detail: dict[str, Any], answer: Any, *keys: int | str) -> None:
        """``game_loop`` asks what has just been answered: with the same keys it comes to the same answer, and changes nothing else.

        What it prints at a place where the ROM does not ask stands before the next question.
        """
        where = f"the command line at {detail.get('stop_addr', 0):08X}"
        state = self.line.game.state = self.state
        keys, self.typed = [*self.typed, *keys], []
        (after, _fights, beside), taken = state.held(), self.drawn
        lines, self.month_lines = tuple(self.month_lines), []
        state.gba_month_lines_08062ea0 = lines
        for address, raw in self.unsorted[0]:
            state.write(address, raw)
        for name, value in self.unsorted[1].items():
            setattr(state, name, value)
        self.unsorted = [], {}
        try:
            mine, text = self.line.asks(question, detail, keys)
        except (AssertionError, ValueError) as error:
            self.fails(f"{where}: {error}")
        self.spoken.update(dict.fromkeys(lines))
        if "branch" in detail and text not in KNOWN:
            KNOWN.add(text)
            left, state.gba_month_lines_08062ea0 = state.gba_month_lines_08062ea0, lines
            if unshown := panels.unshown(state, detail, question == self.commanded, KNOWN):
                self.fails(f"{where} cannot be shown: {unshown}")
            state.gba_month_lines_08062ea0 = left
        memory, _fights, now = state.held()
        apart = [name for name, value in now.items() if name not in beside or value != beside[name]]
        apart += [f"{address:08X}" for address, _raw in console_memory.changed(console_memory.blocks(after), console_memory.blocks(memory))]
        if mine != answer or apart or self.drawn != taken:
            self.fails(f"{where} answers {mine!r} and not {answer!r}, and leaves other values in {apart}")
        self.before += text
        if detail["stop_addr"] in UNASKED:
            return
        text, self.before = self.before, ""
        self.printed(Printed(text), where)

    def printed(self, paper: Printed, where: str) -> None:
        """The sentences in their order, the words of the questions, and everything that stood on the screen of the ROM."""
        missing = paper.out_of_order(self.told) or next((said for said in self.asking if not paper.has(said)), "")
        if missing:
            self.fails(f"{where} does not print {missing!r}: {paper.text}")
        for screen in self.shown:
            stood, self.stands[screen.screen] = self.stands.get(screen.screen, ()), screen.words
            self.counts["screens"] += 1
            words = Counter(screen.words)
            if screen.screen in STANDS:
                words -= Counter(stood)
            elif screen.screen == WAITS:
                words = Counter({word: times for word, times in words.items() if not word.isdigit()})
            elif screen.screen in PUT_BACK:
                words -= Counter(self.stands[PUT_BACK[screen.screen]])
            elif screen.screen in UNITS:
                packet = self.state.gba_war_packet_020220e8_raw
                empty = sum(packet[at:at + 2] == b"\xff\xff" for at in range(4, 34, 6))
                words -= Counter({"0": empty, FOOT: empty})
            numbers = numbers_of(screen.words)
            if screen.screen in (WAITS, *UNITS) or screen.screen in STANDS and numbers == numbers_of(stood):
                numbers = []
            runs = (numbers[:-2], numbers[-2:]) if screen.screen == ENGINES else (numbers,)
            if not all(paper.in_a_row(run, screen.screen in SPREAD) for run in runs) or screen.screen == GOLD and f"金 {numbers[0]}" not in paper.text:
                self.fails(f"{where} does not print the numbers {' '.join(numbers)} of the screen {screen.screen:08X} in this order: {paper.text}")
            for word, times in words.items():
                self.counts["words on a screen"] += times
                if paper.count(word) < times:
                    self.lacks(screen, word, paper.text, where)
        self.told, self.asking, self.shown = [], [], []

    def lacks(self, screen: Drawn, word: str, text: str, where: str) -> None:
        self.fails(f"{where} does not print {word} of the screen {screen.screen:08X}: {text}")

    # ---- sentences ----
    def heard(self, detail: dict[str, Any]) -> None:
        """The sentences of a stop in the order of ``game_loop._show_command_lines_080b1540``."""
        self.lines += detail.get("cli_lines_08062ea0") or ()
        self.kept()
        self.lines += detail.get("cli_0809d490") or ()
        self.lines += detail.get("cli_lines_080b1540") or ()
        self.lines += [detail[key] for key in ("cli_080b1540", "cli_08091250", "cli_080a5fe8") if detail.get(key)]
        for key in self.prompts(detail):
            shown = detail.get(key)
            self.lines += [line for line in (shown if isinstance(shown, (tuple, list)) else (shown,)) if isinstance(line, str)]

    @staticmethod
    def prompts(detail: dict[str, Any]) -> tuple[str, ...]:
        """The keys whose text ``game_loop`` prints with the question: the lines before it and its own."""
        for table_of_stops in STOPS:
            if detail.get("branch") in table_of_stops:
                entry = table_of_stops[detail["branch"]]
                return (*(entry[-1] if isinstance(entry[-1], tuple) else ()), *(key for key in entry if isinstance(key, str) and key.startswith("cli_")))
        if detail.get("branch") in ASKS:
            return ASKS[detail["branch"]]
        return tuple(key for key in detail if key.startswith("cli_") and key not in HEARD)

    def kept(self) -> None:
        kept = self.state.gba_month_lines_08062ea0 or ()
        self.lines += kept
        self.month_lines += kept
        self.state.gba_month_lines_08062ea0 = ()

    def sentences(self, where: str) -> None:
        """What the ROM has printed since the last question, Python has printed too."""
        self.kept()
        if self.said:
            told, begin = table.Told(self.lines), 0
            for word in self.said:
                self.counts["sentences"] += 1
                place = told.find(word, begin)
                if place < 0:
                    self.fails(f"{where}: a sentence of {int(word.split('-')[0], 36)} letters is missing in {self.lines}")
                begin = place + int(word.split("-")[0], 36)
        self.told += self.said
        self.said, self.lines = [], []

    # ---- marks ----
    def memory(self, what: str, event: Mark) -> None:
        """The sixteen sections as a save would take them, and the whole work memory."""
        whole = bytearray(self.state.view)
        mine = {address: self.state.read(address, size) for _offset, address, size in cartridge_save.SECTIONS}
        if what == "game over":  # the ROM shows the picture first and sets the bit behind it
            flags = int.from_bytes(mine[GLOBAL][:4], "little") & ~PICTURE
            mine[GLOBAL] = flags.to_bytes(4, "little") + mine[GLOBAL][4:]
            whole[GLOBAL - console_memory.EWRAM:GLOBAL - console_memory.EWRAM + 4] = flags.to_bytes(4, "little")
        word = table.memory_word([*mine.values(), b"".join(console_memory.blocks(whole).values())])
        apart = table.parts_apart(event.memory, word, (*(f"{address:08X}" for address in mine), "of the rest"))
        if apart:
            self.fails(f"{what}: another memory in the section {', '.join(apart)}")
        self.counts["memories"] += 1

    def mark(self, what: str, detail: str = "") -> Mark:
        self.all_seen()
        event = self.next()
        if not isinstance(event, Mark) or event.what not in (what, "stop"):
            self.fails(f"Python is at '{what}', the ROM {named(event)}")
        self.comes_to(event, what)
        self.sentences(what)
        if detail != event.detail:
            self.fails(f"'{what}' with {detail or 'nothing'}, the ROM has {event.detail or 'nothing'}")
        seed = self.state.gba_rng_seed_word_020111bc
        if seed != event.seed:
            self.fails(f"{what}: the seed is {seed:08X}, that of the ROM {event.seed:08X}")
        self.counts[what] += 1
        if event.memory and what not in ("saved", "cartridge"):
            self.memory(what, event)
        self.months += what == "month"
        return event

    def reaches(self, what: str, detail: str = "") -> None:
        self.mark(what, detail)
        self.passed()

    def saved(self) -> None:
        """The chip after ``0x08075214``."""
        event = self.mark("saved", {0x4000: "turn", 0x5000: "own battle", 0x6000: "computer's battle", 0x7000: "month battle"}[self.state.gba_word_020106a4 & 0x7000])
        self.flash(event)
        self.passed()

    def flash(self, event: Mark) -> None:
        chip = b"".join(cartridge_save.inserted().read(page, 0, cartridge_save.PAGE_SIZE) for page in range(cartridge_save.PAGE_COUNT))
        mine = table.flash_word(chip)
        if mine != event.memory:
            apart = table.parts_apart(event.memory[8:], mine[8:], (name for name, _at, _size in table.FLASH_PARTS))
            self.fails(f"another cartridge after the save: {', '.join(apart)}")

    # ---- questions ----
    def asked(self, address: int, *, kind: str = "", pages: bool = False) -> Asked:
        """The next question of the ROM, which has to come from ``address``: the call itself or its function."""
        self.all_seen()
        event = self.next(pages)
        where = f"question at {address:08X}"
        if not isinstance(event, Asked):
            if event is None or event.what == "stop":
                self.comes_to(event, where)
            self.fails(f"Python asks at {address:08X}, the ROM {named(event)}")
        if kind and event.place.kind != kind or LOOPS.get(kind) != address and not any(address in call for call in event.place.calls):
            self.fails(f"Python asks at {address:08X} {kind}, the ROM {named(event)}")
        self.question = event.number
        self.comes_to(event, where)
        self.sentences(where)
        self.counts["questions"] += 1
        self.unseen = {part for part, word in (("words", event.text), ("choice", event.rows if event.place.kind not in FIXED else "")) if word}
        self.passed_question()
        return event

    def all_seen(self) -> None:
        """No question may go by of which the ROM's words or choice were not held against Python's."""
        if self.unseen:
            self.fails(f"the {' and the '.join(sorted(self.unseen))} of this question were not compared")

    def passed_question(self) -> None:
        try:
            self.passed()
        except Over:  # the answer is still to be given
            pass

    def words(self, event: Asked, said: object, where: str) -> None:
        self.unseen.discard("words")
        self.asking += [said] if event.text else []
        if event.text and event.text != table.text_hash(said or ""):
            self.fails(f"{where}: other words than {said!r}")

    def rows(self, event: Asked, rows: Iterable[object], where: str) -> None:
        rows = tuple(rows)
        self.unseen.discard("choice")
        if event.rows != table.rows_hash(rows):
            self.fails(f"{where}: the ROM offers another choice than {rows}")

    def in_list(self, event: Asked, where: str, can_leave: bool = True) -> None:
        """The officers of the open list in the order in which they stand there."""
        listed = self.state.gba_officer_list_080af594
        if listed is None or not listed["open"]:
            self.fails(f"{where}: the ROM asks from a list, Python has none open")
        self.rows(event, table.with_key((listed["officers"][row] for row in listed["order"]), can_leave), where)

    def console(self, detail: dict[str, Any]) -> int | tuple[int, ...]:
        """The player of ``commands.gba_player_console``."""
        self.kind = ""
        answer = self.answer(detail)
        row, names = answer, detail.get("menu_080c6478", ())
        if answer in detail.get("closed_080c6478", ()):
            if names[answer] != "決定":  # the ROM keeps the cursor there and asks again; the command line does not offer the row
                self.counts["closed rows"] += 1
                self.asking = []
                return answer
            row = names.index("決定")  # it stands behind every unit, in the command line once
        key = self.answered if str(detail["branch"]) in DIPLOMACY_CONDITIONS else row
        keys = {"yesno": ("n" if self.answered else "y",), "amount": ("b" if self.answered == NONE else str(self.answered),), "": ()}.get(self.kind, (key,))
        self.screen(self.line.game._answer_player_question, detail, row, *keys)
        return answer

    kind, answered = "", 0  # of the last question that takes one key

    def answer(self, detail: dict[str, Any]) -> int | tuple[int, ...]:
        self.heard(detail)
        branch, address = str(detail["branch"]), detail["stop_addr"]
        if address in UNASKED:
            self.typed.append("n")
            return 0  # the player of the ROM lets the 300 ticks pass
        if branch == "month_pick_080af800":
            return self.month_pick(detail)
        where = f"question at {address:08X}"
        heading = (self.lines or [""])[-1]  # 0x080BFF08: Python prints it as a line
        event = self.asked(0x080B00F0 if address == 0x080B00D8 else address)  # 0x080B00D8 asks for every caller
        said = next((detail[key] for key in WORDS if key in detail), heading)
        self.words(event, said, where)
        answer = event.answer
        if branch == "player_cell":
            return self.cell(event, detail, address, said)
        self.kind, self.answered = event.place.kind, answer
        if branch in ("player_agrees_080b00d8", "month_choice_080b00d8"):
            return int(answer == 0)
        if branch in DIPLOMACY_YES:
            setattr(self.state, DIPLOMACY_YES[branch], int(answer == 0))
            return 1
        if branch in DIPLOMACY_CONDITIONS:
            if branch == "diplomacy_condition_amount_080b1064":
                self.rows(event, (detail["min_080b1064"], detail["max_080b1064"]), where)
            elif branch == "diplomacy_condition_item_0801c5a4":
                self.rows(event, table.with_key((row["name"] for row in detail["item_rows_0801c5a4"]), True), where)
            else:
                self.rows(event, (len(detail["condition_rows_080c6478"]), True), where)
            setattr(self.state, DIPLOMACY_CONDITIONS[branch], NO_CITY if answer == NONE and branch == "diplomacy_condition_item_0801c5a4" else answer)
            return 1
        if branch == "player_amount_080b1064":
            self.rows(event, (detail["low_080b1064"], detail["high_080b1064"]), where)
        elif branch == "player_city_0801bbbc":
            self.rows(event, (row["city"] for row in detail["picker_rows_0801bbbc"]), where)
        elif branch == "player_force_080afb44":
            self.rows(event, table.with_key((row["id"] for row in detail["picker_rows_080afb44"]), True), where)
        elif branch == "player_city_080afa4c":
            self.rows(event, table.with_key((row["city"] for row in detail["picker_rows_080afa4c"]), False), where)
            return NO_CITY if answer == NONE else int(detail["picker_rows_080afa4c"][answer]["city"])
        elif branch == "player_officers_080af768":
            self.kind = ""
            return self.marked(event, detail, address, said)
        elif "picker_rows_080af800" in detail:
            self.in_list(event, where, bool(detail["can_leave"]))
            return self.officer(event, detail["picker_rows_080af800"], where)
        elif "menu_080c6478" in detail:
            names = detail["menu_080c6478"]
            self.menu(event, names[:len(names) - KEYS.get(address, 0)], branch != "player_picks_080c6478", where)
        return answer

    def menu(self, event: Asked, names: tuple[str, ...], can_leave: bool, where: str) -> None:
        """The lines of a menu: their words where the ROM hands them over, else how many there are and whether the B key counts."""
        if event.place.kind == "lines":
            self.rows(event, table.with_key(names, can_leave), where)
        elif event.place.kind == "icons":
            orders = next(orders for call, orders in ICONS.items() if any(call in place for place in event.place.calls))
            self.rows(event, table.with_key((orders.index(name) for name in names), can_leave), where)
        else:  # the line 決定 of the formation stands beside its fifteen cells
            self.rows(event, (len(names) - (event.place.kind == "formation"), can_leave), where)

    def officer(self, event: Asked, rows: Iterable[dict[str, Any]], where: str) -> int:
        if event.officer is None:
            return event.answer
        officers = [row["id"] for row in rows]
        if event.officer not in officers:
            self.fails(f"{where}: officer {event.officer} is not in Python's list {officers}")
        return officers.index(event.officer)

    def cell(self, event: Asked, detail: dict[str, Any], address: int, said: object) -> int:
        """A cell of the field.  The ROM asks again after one that is not allowed; Python offers the allowed ones only."""
        can_leave, can_start = bool(detail.get("can_leave", True)), bool(detail.get("can_start"))
        where = f"question at {address:08X}"
        cells = [row[0] + 20 * row[1] if isinstance(row, (tuple, list)) else row for row in detail["cells"]]
        while True:
            self.words(event, said, where)
            self.rows(event, (can_leave, can_start) if event.place.kind == "cell" else (can_leave,), where)
            if event.answer == 1 and can_start:
                self.typed.append("1")
                return START
            if event.answer == NONE and can_leave:
                self.typed.append("0")
                return NONE
            self.typed.append("%d,%d" % ((event.answer - 1000) % 20, (event.answer - 1000) // 20))
            if event.answer - 1000 in cells:
                return event.answer - 1000
            following = self.next()
            if not isinstance(following, Asked) and (following is None or following.what == "stop"):
                self.comes_to(following, where)
            if not isinstance(following, Asked) or not any(address in call for call in following.place.calls):
                if can_leave:
                    self.typed.append("0")
                    return NONE  # a cell that is not allowed ends the choice like the B key
                self.fails(f"the ROM takes the cell {event.answer - 1000} at {address:08X}, Python offers {cells}")
            for _wait in range(self.drawn, following.draws):  # the box of a refusal waits for a key: rand(1)
                commands._gba_rng_advance_08071500(self.state, 1)
            self.counts["refusals"] += 1
            self.said = []  # the refusal itself, for which Python has no cell
            event = self.asked(address)

    def month_pick(self, detail: dict[str, Any]) -> int:
        """A list of the month's events, some of whose officers have to be confirmed."""
        rows = [dict(row) for row in detail["picker_rows_080af800"]]
        while True:
            event = self.asked(0x080AF86C)
            self.words(event, detail["cli_080af800"], "question at 080AF86C")
            self.in_list(event, "question at 080AF86C", can_leave=False)
            picked = self.officer(event, rows, "question at 080AF86C")
            self.typed.append(picked)
            if not rows[picked]["cli_080b0138"]:
                return picked
            event = self.asked(0x080B0138, kind="yesno")
            self.words(event, rows[picked]["cli_080b0138"], "question at 080B0138")
            self.typed.append("n" if event.answer else "y")
            if event.answer == 0:
                return picked

    def marked(self, event: Asked, detail: dict[str, Any], address: int, said: object) -> tuple[int, ...]:
        """``0x080AF768``: every pick marks a row or takes its mark away, until 決定 (the row behind the list) or the B key."""
        rows, chosen = [row["id"] for row in detail["picker_rows_080af768"]], []
        while True:
            self.words(event, said, f"question at {address:08X}")
            self.in_list(event, f"question at {address:08X}")
            if event.answer == NONE:
                self.typed.append(NONE)
                return NONE, *chosen
            if event.officer is None:
                self.typed.append("done")
                return tuple(chosen)
            place = rows.index(event.officer)
            self.typed.append(place)
            if place in chosen:
                chosen.remove(place)
            elif len(chosen) < detail["limit_080af768"]:
                chosen.append(place)
            event = self.asked(address)

    # ---- the menus of a turn ----
    def answers(self, detail: dict[str, Any]) -> bool:
        """Answer a stop of the command loop as ``game_loop`` does; False when it is no question."""
        branch = str(detail.get("branch", ""))
        if branch in DIPLOMACY_YES or branch in DIPLOMACY_CONDITIONS:
            self.console(detail)
            return True
        if not self.stop(detail, branch):
            return False
        keys: tuple[int | str, ...] = ()
        if branch in game_loop._COMMAND_CONFIRMS_080B00D8:
            keys = ("y" if getattr(self.state, game_loop._COMMAND_CONFIRMS_080B00D8[branch][1]) else "n",)
        elif branch in game_loop._COMMAND_AMOUNTS_080B1064:
            number = getattr(self.state, game_loop._COMMAND_AMOUNTS_080B1064[branch][3])
            keys = ("b" if number == NONE else str(number),)
        elif branch not in game_loop._COMMAND_MARKS_080AF768:
            keys = (getattr(self.state, KEPT[branch] if branch in KEPT else (
                game_loop._COMMAND_LISTS_08019658[branch][4] if branch in game_loop._COMMAND_LISTS_08019658 else game_loop._COMMAND_MENUS_08019658[branch][2])),)
        self.screen(self.commanded, detail, True, *keys)
        return True

    def commanded(self, detail: dict[str, Any]) -> bool:
        self.line.game._show_command_lines_080b1540(detail)
        return self.line.game._answer_command_08019658(detail)

    def stop(self, detail: dict[str, Any], branch: str) -> bool:
        state, address = self.state, detail.get("stop_addr", 0)
        where = f"question at {address:08X}"
        self.heard(detail)
        if branch == "recruit_mode_080c6478":  # the heading of this menu
            self.lines.append(detail["cli_080c6478"])
        if branch == "choice_080c6478":
            event = self.asked(address)
            self.rows(event, (len(detail["cli_08019658"]) - KEYS[address], True), where)
            state.gba_menu_choice_080c609c = event.answer
        elif branch == "submenu_080c6478":
            event = self.asked(address)
            self.rows(event, (len(game_loop._COMMAND_SUBMENUS_08019850[detail["choice_080c609c"]][1]), True), where)
            state.gba_submenu_choice_080c609c = event.answer
        elif branch == "city_080190dc":
            state.gba_map_city_choice_080190dc = self.asked(address, kind="map city").answer
        elif branch == "info_dossier_080010cc":
            state.gba_info_dossier_choice_080010cc = self.asked(address, kind="page", pages=True).answer - 1  # the A key, the B key
        elif branch in ("info_cityinfo_080010cc", "info_war_0807f5f0"):
            state.gba_info_cityinfo_choice_080010cc = self.asked(address).answer - 1
        elif branch in ("info_event_080c6478", "info_city_page_080c6478", "info_menu_080c6478"):
            place = {"info_event_080c6478": 0x080C55EC, "info_city_page_080c6478": 0x080C54A6}.get(branch, address)
            event = self.asked(place)
            self.rows(event, (len(detail[game_loop._COMMAND_MENUS_08019658[branch][1]]), True), where)
            setattr(state, game_loop._COMMAND_MENUS_08019658[branch][2], event.answer)
        elif branch in game_loop._COMMAND_CONFIRMS_080B00D8:
            key, attribute, before = game_loop._COMMAND_CONFIRMS_080B00D8[branch]
            event = self.asked(address, kind="yesno")
            if event.text == table.text_hash(detail[key]):  # some boxes hold the lines before the question too
                before = ()
            self.words(event, "".join(str(detail.get(part, "")) for part in (*before, key)), where)
            setattr(state, attribute, int(event.answer == 0))
        elif branch in game_loop._COMMAND_AMOUNTS_080B1064:
            key, low, high, attribute = game_loop._COMMAND_AMOUNTS_080B1064[branch]
            event = self.asked(address, kind="amount")
            self.words(event, detail[key], where)
            self.rows(event, (low, detail[high] if isinstance(high, str) else high), where)
            setattr(state, attribute, event.answer)
        elif branch in game_loop._COMMAND_LISTS_08019658:
            self.from_list(detail, branch, address, where)
        elif branch in game_loop._COMMAND_MARKS_080AF768:
            _title, key, attribute, _before = game_loop._COMMAND_MARKS_080AF768[branch]
            setattr(state, attribute, self.marked(self.asked(address), detail, address, detail[key]))
        elif branch in game_loop._COMMAND_MENUS_08019658:
            _title, rows, attribute, cancel, _before = game_loop._COMMAND_MENUS_08019658[branch]
            event = self.asked(address)
            allowed = [row[0] for row in (detail[rows] if isinstance(rows, str) else rows)]
            self.rows(event, (len(allowed) + WIDE.get(branch, 0), cancel == NONE), where)
            if event.answer not in (NONE, *allowed):
                self.fails(f"{where}: the answer {event.answer} is not among {allowed}")
            setattr(state, attribute, cancel if event.answer == NONE else event.answer)
        else:
            return False
        return True

    def from_list(self, detail: dict[str, Any], branch: str, address: int, where: str) -> None:
        _title, text, rows_key, key, attribute, cancel, _before = game_loop._COMMAND_LISTS_08019658[branch]
        rows, event = detail[rows_key], self.asked(address)
        self.words(event, detail.get(text), where)
        answer = event.answer
        if event.place.kind in SHELVES:
            what = {"rulers": "id", "treasures": "name"}.get(event.place.kind, "city")
            self.rows(event, table.with_key((row[what] for row in rows if not row.get("gray")), True), where)
        elif event.place.kind == "menu":
            self.rows(event, (len(rows), True), where)
        if branch == "area_080c6478":
            answer = NONE if answer == NONE else rom_tables.read(0x081E1EF0 + 2 * answer, 1)[0] - 1
        elif branch == "info_land_city_080c50d8":
            answer = NO_CITY if answer == NONE else rows[answer]["city"]
        elif key == "city":
            self.rows(event, (row["city"] for row in rows), where)
        elif event.place.kind == "list":
            self.in_list(event, where)
            answer = cancel if answer == NONE else self.officer(event, rows, where)
        elif answer == NONE:
            answer = cancel
        elif key:
            answer = dict(rows[answer])[key]
        setattr(self.state, attribute, answer)

    def keys(self, _state: Any, place: int) -> int | None:
        """The keys held after a computer's turn in a world without a player (``0x08018F88``); elsewhere a console without frames."""
        if place != 0x08018F88:
            return None
        event = self.next()
        taken = isinstance(event, Mark) and event.what == "keys" and event.draws == self.drawn
        self.kept()
        self.screen(lambda _detail: self.line.game._held_keys_08018f74(self.state, place), {"stop_addr": place}, 8 if taken else 0, "take_over" if taken else "next_turn")
        if taken:
            self.reaches("keys")
        return 8 if taken else 0

    # ---- the game ----
    def play(self) -> None:
        """From the title to the last event."""
        with contextlib.suppress(Over):
            while True:
                event = self.next()
                if not isinstance(event, Mark) or event.what != "start":
                    self.fails(f"Python is at the title, the ROM {named(event)}")
                detail = self.new_game(event) if event.detail != "load" else self.saved_game(event)
                while self.answers(detail) or not self.ends(detail):
                    detail = commands.gba_player_command_menu_resume(self.state)

    def title(self) -> None:
        """``0x08089C3C`` in the memory of the console: a cold start, or the game before."""
        self.turns = False
        if self.state is None:
            self.state = cartridge_save.boot_state()
        else:
            scenario_data.title_global_08089ad8(self.state, csv_game_data.read_global_runtime_template_02013500())
        cartridge_save.title_08089c3c(self.state)

    def new_game(self, event: Mark) -> dict[str, Any]:
        """The pages from ``0x08089820`` on with the choices of the recorded player."""
        scenario, rulers, options = event.detail.split()
        chosen, cells = [int(ruler) for ruler in rulers.split("+")], [int(cell) for cell in options.split(".")]

        def choose(detail: dict[str, Any]) -> int:
            branch = detail["branch"]
            if branch == "player_scenario_08089f28":
                return int(scenario)
            if branch == "player_rulers_08088698":  # the ninth cell is 決定
                return chosen.pop(0) if chosen else len(detail["rulers_08088698"])
            if branch == "player_menu_080c6478":
                return cells.pop(0)
            if branch == "player_agrees_080b00d8":
                return 1
            return self.fails(f"question at {int(detail['stop_addr']):08X} ({branch}) in a new game")

        self.title()
        with commands.gba_player_console(choose):
            if not new_game.new_game_08089820(self.state):
                self.fails("Python is back at the title, the ROM is not")
        self.lines.append(commands.gba_new_game_resume_08089c9c(self.state)["prompt"])
        self.telling = True
        return commands.gba_new_game_resume_08089c9c(self.state, 0)

    def saved_game(self, _event: Mark) -> dict[str, Any]:
        """ロード at the title, ``0x08089CBE``."""
        self.title()
        self.begins()
        if system_menu.title_load_08089cbe(self.state) == 0:
            self.reaches("title menu")
            self.fails("Python is back at the title, the ROM is not")
        return commands.gba_loaded_game_resume_0807f4ac(self.state)

    def begins(self) -> None:
        """``0x080899B4`` or ``0x08089CBE``: the choices are over, here the seed of the ROM is taken over."""
        event = self.next()
        self.state.gba_rng_seed_word_020111bc, self.turns = event.seed, False
        self.state.gba_month_lines_08062ea0 = ()
        self.reaches("start", event.detail)

    def ends(self, detail: dict[str, Any]) -> bool:
        """True at the title; a lost game ends in ``reaches``.  Everything else at which Python stops is a fault."""
        event = self.next()
        if detail.get("branch") != "redraw_0807f47e" or not isinstance(event, Mark) or event.what not in ("title", "game over"):
            self.fails(f"Python stops at {detail.get('branch')} {int(detail.get('stop_addr', 0)):08X}, the ROM {named(event)}")
        self.reaches(event.what)
        return True


@contextlib.contextmanager
def watched(beside: Beside) -> Iterator[None]:
    """The functions of the runtime at which the recorder made its marks."""
    replaced: list[tuple[Any, str, Any]] = []

    def replace(owner: Any, name: str, watch: Callable[..., Any]) -> None:
        plain = getattr(owner, name)
        replaced.append((owner, name, plain))
        setattr(owner, name, lambda *args, **more: watch(plain, *args, **more))

    def before(what: str) -> Callable[..., Any]:
        def watch(plain: Callable[..., Any], state: Any, *args: Any, **more: Any) -> Any:
            if what == "turns":
                beside.turns = True
            if what != "month" or beside.turns:  # 0x08089D38 and 0x080635F4 run the same window before the first turn
                beside.reaches(what)
            return plain(state, *args, **more)
        return watch

    def drawn(plain: Callable[..., Any], owner: Any, bound: int) -> Any:
        beside.draws(bound)
        return plain(owner, bound)

    def lines(plain: Callable[..., Any], state: Any) -> Any:
        taken = plain(state)
        beside.lines += taken
        return taken

    def battle(first: str, last: str) -> Callable[..., Any]:
        def watch(plain: Callable[..., Any], state: Any, word: int) -> Any:
            if beside.fighting:
                return plain(state, word)
            beside.reaches(first, f"{word & NONE:X}")
            beside.fighting = True
            try:
                result = plain(state, word)
            finally:
                beside.fighting = False
            beside.reaches(last)
            return result
        return watch

    def saved(plain: Callable[..., Any], state: Any, *args: Any) -> Any:
        result = plain(state, *args)
        beside.saved()
        return result

    def read(plain: Callable[..., Any], state: Any, *args: Any) -> Any:
        result = plain(state, *args)
        beside.reaches("read", str(result))
        return result

    def restored(plain: Callable[..., Any], state: Any, *args: Any) -> Any:
        result = plain(state, *args)
        beside.fighting, beside.turns = False, True
        beside.reaches("restored")
        return result

    def starts(plain: Callable[..., Any], setup: Any) -> Any:
        beside.begins()
        return plain(setup)

    def told(plain: Callable[..., Any], state: Any, count: int) -> Any:
        """``0x08089CA0``: the player's keys decide how long the sentence of the start waits, so the game goes on with the seed before it."""
        if not beside.telling:
            return plain(state, count)
        before, beside.telling = state.gba_rng_seed_word_020111bc, False
        result = plain(state, count)
        state.gba_rng_seed_word_020111bc = before
        beside.reaches("told")
        beside.told = []  # 0x08089C9E stands in the title of the command line, which new_game_audit.py goes through
        return result

    replace(new_game, "_start_080899b4", starts)
    replace(commands, "_gba_result_delay_0807f768", told)
    replace(commands, "_gba_rng_advance_08071500", drawn)
    replace(rom_rng.RomRng, "rand", drawn)
    replace(commands, "_gba_take_month_lines", lines)
    for name, what in (
        ("_gba_open_actor_0801a11c", "turns"), ("_gba_post_turn_0807f508", "turns over"), ("_gba_city_mark_0807f0e4", "month's end"),
        ("_gba_special_window_0806357c", "month"), ("_gba_unified_0807a4e4", "unified"),
    ):
        replace(commands, name, before(what))
    replace(battle_scene, "battle_0807f1a4", battle("battle", "battle over"))
    replace(battle_scene, "battle_month_0807f038", battle("month battle", "month battle over"))
    replace(cartridge_save, "collect_08075214", saved)
    replace(cartridge_save, "read_main_0800085c", read)
    replace(cartridge_save, "restore_080755cc", restored)
    try:
        with commands.gba_player_console(beside.console, beside.keys):
            yield
    finally:
        for owner, name, plain in reversed(replaced):
            setattr(owner, name, plain)


def play(name: str, events: list[Event], cartridge: Path) -> Counter[str]:
    """Play one recorded game with this cartridge in the console; the result counts what was the same."""
    beside, language = Beside(name, events), localization.get_language()
    cartridge_save.insert(cartridge_save.Cartridge(cartridge))
    localization.set_language("ja")
    try:
        first = events[0]
        if isinstance(first, Mark) and first.what == "cartridge":  # that of the game before
            beside.flash(first)
            beside.at = 1
        with watched(beside):
            beside.play()
    finally:
        localization.set_language(language)
        cartridge_save.insert(None)
    if beside.at < len(events):
        beside.fails(f"Python's game is over, the ROM {named(beside.next())}")
    if untold := panels.untold(beside.spoken):
        beside.fails(f"the command line cannot show it: {untold}")
    beside.counts["draws"] = beside.drawn
    return beside.counts


def before(events: list[Event]) -> str:
    """The game whose cartridge this one gets."""
    first = events[0]
    return first.detail if isinstance(first, Mark) and first.what == "cartridge" and not first.detail.startswith("people ") else ""


def one(names: tuple[str, ...]) -> list[tuple[str, Counter[str], str]]:
    """Games that hand on a cartridge, one after the other."""
    results = []
    recorded = table.read_games(names)
    with tempfile.TemporaryDirectory() as folder:
        for name in names:
            cartridge = Path(folder) / f"{name}.sav"
            earlier = before(recorded[name])
            if earlier and (Path(folder) / f"{earlier}.sav").exists():
                cartridge.write_bytes((Path(folder) / f"{earlier}.sav").read_bytes())
            elif recorded[name][0].detail.startswith("people "):  # one with registered people
                cartridge.write_bytes(importlib.import_module("new_game_audit").cartridge_of(recorded[name][0].detail.partition(" ")[2]))
            try:
                results.append((name, play(name, recorded[name], cartridge), ""))
            except AssertionError as error:
                results.append((name, Counter(), str(error)))
            except Exception as error:  # noqa: BLE001 - a place that Python lacks stops with its address
                results.append((name, Counter(), f"game {name}: {type(error).__name__} {error}"))
    return results


def groups(names: list[str], recorded: dict[str, list[Event]]) -> list[tuple[str, ...]]:
    """A game that gets a cartridge stands behind the one that saved it."""
    found: dict[str, list[str]] = {}
    root: dict[str, str] = {}
    for name in recorded:
        root[name] = root.get(before(recorded[name]), name)
    wanted = set(names)
    for name in names:
        while before(recorded[name]):
            name = before(recorded[name])
            wanted.add(name)
    for name in recorded:
        if name in wanted:
            found.setdefault(root[name], []).append(name)
    return [tuple(group) for group in found.values()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--games", nargs="*", help="names or numbers of recorded games")
    parser.add_argument("--all", action="store_true", help="every recorded game; without it and without --games a chosen core")
    parser.add_argument("--jobs", type=int, default=1, help="games at the same time")
    args = parser.parse_args()
    began, recorded = time.time(), table.read_games()
    names = [name for name in recorded if args.all or not args.games and name in CORE or name in (args.games or ()) or name.split("-")[0] in (args.games or ())]
    if not names:
        return audit_result.finish("recorded_games_audit", "", (), ("no game with such a name",))
    jobs = sorted(groups(names, recorded), key=lambda group: -sum(len(recorded[name]) for name in group))
    if args.jobs > 1:
        with multiprocessing.Pool(args.jobs) as pool:
            results = [result for group in pool.map(one, jobs, chunksize=1) for result in group]
    else:
        results = [result for group in jobs for result in one(group)]
    total: Counter[str] = Counter()
    for name, counts, bad in results:
        total.update(counts)
        print(f"{name}: " + (f"FAILED: {bad}" if bad else f"{counts['month']} months, {counts['battle'] + counts['month battle']} battles, {counts['saved']} saves, {counts['questions']} questions, {counts['draws']} draws"))
    return audit_result.finish("recorded_games_audit", f"{len(results)} games, {total['month']} months, {total['battle'] + total['month battle']} battles, {total['saved']} saves, {total['restored']} loads, "
                               f"{total['questions']} questions, {total['sentences']} sentences, {total['draws']} draws, {time.time() - began:.0f} s; "
                               f"not compared: the words of {total['refusals']} refused cells", (), [f"{name}: {bad}" for name, _counts, bad in results if bad])


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("recorded_games_audit", main))
