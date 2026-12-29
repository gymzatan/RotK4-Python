#!/usr/bin/env python3
"""Play the lines of ``rom_free_csv_runtime/branch_cases.jsonl`` with the code of the local ROM.

A line is played twice: with the Python of the runtime, which puts the questions, and with the ROM on the same memory, the
same random word and the same answers.  Both must ask the same questions, say the same sentences, draw the same numbers and
leave the same memory, and the line must say what the ROM did.  ``blocks`` of the line have to be among the code that ran, and the
ROM has to meet each limit of ``holds``.

    python gba_build_branch_cases.py [WORD ...] [--area NAME] [--jobs N] [--blocks FILE] [--write | --changes]

WORD is a part of the name of a line.  ``--blocks`` writes the code of the ROM that ran for each line.  ``--write`` completes
lines that are only a recipe: ``area``, ``no``, ``name``, ``from``, ``pokes``, ``seed``, ``call``, ``args``, ``blocks`` and what
else a recipe has.  The words of their ``asked`` are ``=1``, the answer to the next question whatever it is, and at last ``?7``,
from here on the random player number 7.  A line with a ``mask`` gets the ``result`` too, one with a ``card`` the CRC-32 of the
cartridge, one with ``blows`` the kinds of attack, and the rows of ``hand`` get the order of their officers.

A line with ``page`` holds one page, list, menu, keyboard or small text (``Screen``): the function of the ROM that draws it gets
the registers its callers give it, and the page is what it puts on the screen.  A loop that waits for keys is led through all of
them, also those it must refuse, to the answer of the line.  A recipe has an empty ``page``.  ``--changes`` writes the ``changes``
of all lines and the sums of ``branch_cases_questions.csv``, the memory at every question, anew: for a change of the ranges in
``rom_free_csv_runtime/console_memory.py``.

It needs the ROM beside the repository and the package ``unicorn``.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import multiprocessing
import random
import re
import sys
import time
import traceback
import zlib
from pathlib import Path
from typing import Any, Iterator

import gba_build_recorded_games as games
import gba_local_files
from gba_rom_machine import BLANK, EWRAM, IWRAM, PC, R0, R1, STACK, Machine, find_rom, ready, write_blocks

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "rom_free_csv_runtime"))
import branch_cases_audit as audit  # noqa: E402

NONE, START = audit.NONE, 0xFFFE
R4, R7 = 70, 73  # of ``unicorn.arm_const``
life, commands, game_loop = audit.life, audit.commands, audit.game_loop
CITIES = ("info_land_city_080c50d8", "player_city_080afa4c", "player_city_0801bbbc", "diplomacy_request_city_0801bbbc",
          "diplomacy_joint_city_0801bbbc")  # answered with the city, not with its row
KEY_ROWS = {"196F8": 2, "199F8": 1}  # the menus of the turn and of a roving ruler: START and SELECT are commands without a line
KEYS = {">": 0x10, "<": 0x20, "^": 0x40, "v": 0x80, "R": 0x100, "L": 0x200}
SELECTED, SCREEN, GATES = 0x0200FA3C, 0x02010DA4, 0x081E3963
OFFICER_B, BATTLE = 0x020159C8, 0x0200F450
RECIPE = games.recipe(0)._replace(months=10 ** 6, wishes=(), manner=games.HERMIT._replace(sorts=0.0, pages=1.0))
# The places of the traps, a pit that was found and the treasures of a prisoner: Python prints them, the ROM waits for a key.
PICTURES = {  # the picture of an attack, before the losses 0x08036E74
    0x0803BB48: lambda _regs: "通常", 0x0803BC54: lambda _regs: "一斉", 0x0803C3C8: lambda regs: "火矢" if regs[2] & 0xFF else "弓矢", 0x0803BE38: lambda _regs: "突撃",
    0x0802B620: lambda _regs: "発石",
}
SHOWN = ((0x0804B614, 0x0804B774), (0x08048F0C, 0x08048FE4), (0x0808BA3C, 0x0808BB48))
OPENING = (0x0804D17C, 0x08022290, 0x08023C08, 0x0803C4F4, 0x0804AA38)  # what 0x0804D1D4 calls before the first turn
PERCENT = 0x08071484  # in 0x08071468: the draw in r1 below the percentage in r2 is a hit
LIMITS = {  # the comparisons without a draw: which r0 and r1 are the last inside, which are outside
    0x08053CB2: lambda r0, _r1, limit: {"-": r0 == limit == 3, "+": r0 == limit + 1 == 4},
    0x08053C1C: lambda r0, _r1, limit: {"-": r0 == limit == 3, "+": r0 > limit == 3},  # no field map has a fall of 4 to 6 here
    0x08025B22: lambda _r0, r1, limit: {"-": r1 == limit == 0x0F, "+": r1 != limit == 0x0F},
    0x08025B84: lambda r0, r1, limit: {"-": r1 == limit == r0, "+": r1 == limit == r0 + 1},
}


def decoded(raw: bytes) -> str:
    return commands.decode_gba_cp932_text(raw + b"\0")


# ---- the player ------------------------------------------------------------------------------------------------------
class Noted(audit.Player):
    """The player of the audit.  He keeps every question as Python puts it, and answers what the recipe leaves open."""

    def __init__(self, state: Any, draws: Any, asked: str) -> None:
        super().__init__(state, draws, asked)
        self.seen: list[tuple[str, dict[str, Any], Any]] = []
        self.held: list[dict[int, bytes]] = []  # the memory at each question
        self.rnd = random.Random(self.rows.pop()[1:]) if self.rows and self.rows[-1].startswith("?") else None

    def ask(self, detail: dict[str, Any]) -> Any:
        if self.at < len(self.rows) and self.rows[self.at].startswith("="):
            self.rows[self.at] = self.row(detail, True) + self.rows[self.at]
        elif self.at == len(self.rows) and self.rnd is not None:
            answer = chance(self.rnd, detail)
            self.rows.append(f"{self.row(detail, True)}={''.join(f'{one},' for one in answer) if isinstance(answer, tuple) else answer}")
        self.held.append(audit.held(self.state))
        answer = super().ask(detail)
        listed = self.state.gba_officer_list_080af594
        shown = () if listed is None else tuple(listed["officers"][row] for row in listed["order"]) or tuple(range(6))
        self.seen.append((self.rows[self.at - 1], {**detail, "said": self.text[-3:], "shown": shown}, answer))
        return answer

    def sorts(self, keys: str, order: str) -> None:
        if order:
            super().sorts(keys, order)
        else:
            self.selects(keys)
            self.hand[self.at][1] = audit.order_mark(self.state)


def chance(rnd: random.Random, detail: dict[str, Any]) -> Any:
    """Any answer that the keys can give to this question."""
    offer, branch = audit.offer(detail), str(detail["branch"])
    back = not offer.endswith("!") and "player_picks" not in branch and rnd.random() < 0.08
    if offer == "y":
        return int(rnd.random() < 0.75)
    if offer == "k":
        return rnd.randrange(2)
    if offer[0] == "n":
        low, high = map(int, offer[1:].split("-"))
        return NONE if back else rnd.choice((low, high, rnd.randint(low, high)))
    if offer[0] == "c":
        cells = sorted(detail["cells"])
        return NONE if back or not cells else rnd.choice(cells)
    if offer[0] == "l":
        rows = int(re.match(r"l(\d+)", offer)[1])
        if "+" in offer:
            most = int(re.search(r"\+(\d+)", offer)[1])
            return (NONE, NONE) if back else tuple(rnd.sample(range(rows), rnd.randint(1, min(rows, most)))) + (() if most > 1 else (NONE,))
        cancel = game_loop._COMMAND_LISTS_08019658[branch][5] if branch in game_loop._COMMAND_LISTS_08019658 else NONE
        return cancel if back or not rows else rnd.choice(audit.rows_of(detail)) if branch in CITIES else rnd.randrange(rows)
    shut = detail.get("closed_080c6478", ())
    rows = [row for row in range(int(re.match(r"m@?(\d+)", offer)[1])) if row not in shut]
    return NONE if back else rnd.choice(rows)


class Given:
    """Answers the questions of the ROM as Python's questions were answered; it must be the same question."""

    def __init__(self, vm: Machine) -> None:
        self.vm, self.manner, self.doing, self.rnd = vm, RECIPE.manner, None, self
        self.fighting, self.count, self.listed, self.editing, self.months = False, 0, 0, 0, 0
        self.rows: list[tuple[str, dict[str, Any], Any]] = []
        self.at, self.sure, self.refused = 0, False, False
        self.marks: list[int] | None = None
        self.state: Any = None
        self.console: Any = None

    def random(self) -> float:
        return 0.0

    def phase(self) -> str:
        return ""

    def follow(self, rows: list[tuple[str, dict[str, Any], Any]], state: Any, astray: list[list[int]]) -> None:
        self.astray = [list(one) for one in astray]
        self.rows, self.at, self.marks, self.sure, self.fighting, self.state = rows, 0, None, False, False, state

    def here(self, back: list[int]) -> bool:
        """Python's next question has its place among these calls."""
        if self.at >= len(self.rows):
            return False
        place, function = 0x08000000 + int(self.rows[self.at][0].split(".")[0], 16), self.vm.code.function
        return place + 4 in back or place in (0x080B00D8, 0x080B0138) or function(place) in map(function, back)

    def next(self, back: list[int], kind: str) -> tuple[dict[str, Any], Any]:
        if not self.here(back):
            row = self.rows[self.at][0] if self.at < len(self.rows) else "none"
            raise AssertionError(f"question {self.at + 1} is {row}, the ROM asks {kind} at {' '.join(f'{one - 4:08X}' for one in back[:6])}")
        self.console.stand(self.at)
        return self.rows[self.at][1:]

    def same(self, asked: Any, draws: int) -> None:
        """The words, the rows, the bounds and the moment of the question."""
        row, detail, _answer = self.rows[self.at]
        place, offer, words, *moment = row.partition("=")[0].split(".")
        text = life.plain(decoded(asked.text)) if asked.text else ""
        bad = ""
        if text and f"{zlib.crc32(text.encode('utf-16-le')) & 0xFFFF:04X}" != words:
            mine = life.plain("".join(detail["said"])) + audit.sentence(detail)
            bad = "" if mine.endswith(text) else f"the ROM says {text}, Python {mine}"
        if moment and int(moment[0]) != draws:
            bad = f"the ROM has drawn {draws} times"
        if (offer == "y") != (asked.kind == "yesno"):
            bad = f"the ROM asks {asked.kind}"
        if asked.kind == "amount" and offer != f"n{asked.low}-{asked.high}":
            bad = f"the ROM offers {asked.low} to {asked.high}"
        if asked.kind in ("list", "cities", "city") and audit.rows_of(detail) is not None and sorted(audit.rows_of(detail)) != sorted(asked.options):
            bad = f"the ROM offers {asked.options}"
        if asked.kind == "list" and detail["shown"] != tuple(asked.options):
            bad = f"in the ROM the officers stand {asked.options}, in Python {detail['shown']}"
        if asked.kind == "menu" and offer[0] == "m" and offer[1] != "@" and int(re.match(r"m(\d+)", offer)[1]) > asked.rows + KEY_ROWS.get(place, 0):
            bad = f"the ROM offers {asked.rows} lines"
        if asked.kind == "lines" and offer[1:].partition("-")[0] != f"{len(asked.options)}/{audit.words_mark(map(decoded, asked.options))}":
            bad = f"the ROM offers {[decoded(line) for line in asked.options]}"
        if bad:
            raise AssertionError(f"question {self.at + 1} is {row}: {bad}")

    def city(self) -> int:
        return self.taken([0x08019146], "map city")

    def one_city(self, _cities: tuple[int, ...]) -> int:
        return self.taken([self.vm.lr(), *self.vm.callers(self.vm.sp(), 8)], "city")

    def taken(self, back: list[int], kind: str) -> int:
        answer = self.next(back, kind)[1]
        self.at += 1
        return int(answer)

    def key(self, back: list[int]) -> int:
        """A page: A (1) or B (2).  Python prints some pages without a question."""
        return self.taken(back, "page") + 1 if self.here(back) and back[0] - 4 == 0x08000000 + int(self.rows[self.at][0].split(".")[0], 16) else 2

    def place(self, asked: Any) -> int | None:
        """The place in the list that the next answer means; None when it is none of the rows."""
        detail, answer = self.next(asked.back, asked.kind)
        rows = audit.rows_of(detail)
        if isinstance(answer, tuple):
            if self.marks is None:
                self.marks = [asked.options.index(rows[one]) for one in answer if one != NONE]
            return self.marks[0] if self.marks else None
        if rows is None:
            return answer
        return asked.options.index(rows[answer]) if 0 <= answer < len(rows) else None

    def answer(self, asked: Any, draws: int) -> int:
        kind, sure, self.sure = asked.kind, self.sure, False
        if sure and kind == "yesno" and self.vm.code.function(asked.back[2]) == 0x080B0138:
            self.console.speech("", asked.text)
            return 0  # the ROM asks once more whether it is this officer; Python says it beside the row
        if any(low <= back < high for back in asked.back[:4] for low, high in SHOWN):
            return NONE if asked.mask & 2 else 1000
        detail, answer = self.next(asked.back, kind)
        if self.marks is None:
            self.same(asked, draws)
        if kind == "list":  # the place in the whole list, or START for the row 決定 behind the page
            place = self.place(asked)
            if isinstance(answer, tuple):
                if place is not None:
                    self.marks.pop(0)
                    return place
                self.at, self.marks = self.at + 1, None
                return NONE if NONE in answer else START
            self.at += 1
            rows = detail.get("picker_rows_080af800")
            self.sure = bool(rows) and 0 <= answer < len(rows) and isinstance(rows[answer], dict) and bool(rows[answer].get("cli_080b0138"))
            return NONE if place is None else place
        if kind == "yesno":
            self.at += 1
            return int(not answer)
        if kind in ("cell", "browse", "city") and self.astray and self.astray[0][0] == self.at:
            _question, cell, *leaves = self.astray.pop(0)
            self.at += bool(leaves)
            self.refused = not leaves
            return cell + (1000 if kind != "city" else 0)
        self.at += 1
        if kind in ("cell", "target", "browse"):
            return NONE if answer == NONE else 1 if answer == START else 1000 + int(answer)
        if kind in ("rulers", "cities"):
            rows = audit.rows_of(detail)
            if str(detail["branch"]) in CITIES:
                return NONE if answer == 0xFF else asked.options.index(answer)
            if rows is not None:
                return asked.options.index(rows[answer]) if 0 <= answer < len(rows) else NONE
        if kind in ("areas", "city"):
            return NONE if answer in (0xFF, NONE) else next(cell for cell in range(272) if self.vm.u8(0x081E1EF0 + 2 * cell) == answer + 1)
        return NONE if answer in (0xFF, NONE) else int(answer)


# ---- the console -----------------------------------------------------------------------------------------------------
class Console(games.Recorder):
    """The console once switched on; every line starts from the same memory."""

    def __init__(self, rom: bytes, seen: set[tuple[int, int]] | None = None) -> None:
        super().__init__(rom, RECIPE, seen=seen, longest=10 ** 7)
        vm = self.vm
        self.player = Given(vm)
        self.player.console = self
        self.switched_on = [(address, vm.read(address, size)) for address, size in ((EWRAM, 0x40000), (IWRAM, 0x8000))]
        self.case: dict[str, Any] = {}
        self.passed: dict[str, int] = {}
        self.instead: dict[int, int] = {}
        self.taken_back, self.key = False, 0
        self.hand: Any = None  # the keys for the open officer list
        self.at_end: dict[int, bytes] | None = None
        self.met: set[tuple[int, int, int]] = set()  # what stood at the comparisons that ``holds`` names
        # what the recipe changes
        for address in (0x0807F5F0, 0x0807F6FC, 0x0807F768):
            self.before(address, lambda _vm, _regs: 0 if self.case.get("quiet") else None)
        self.before(0x0804D1D4, self.no_battle)
        self.before(0x0808DB50, lambda _vm, _regs: 0 if "empty" in self.case else None)
        self.before(0x08023050, self.steers)
        self.before(0x08018EE8, lambda vm, _regs: vm.write(SCREEN, b"\1") if "screen" in self.case else None)
        vm.on(0x080CB280, lambda vm, regs: None if "chip" in self.case else vm._read_page(vm, regs))
        vm.on(0x080010CC, self.pressed)
        self.before(0x0807F5F0, lambda _vm, _regs: 0 if self.key or self.hand is not None else None)  # no other key is held
        vm.on(0x08018F8C, lambda vm, _regs: vm.mu.reg_write(R0, self.case["held"]) if "held" in self.case else None)
        # where the run ends
        self.before(0x0806357C, lambda _vm, _regs: self.until("months", 1 if self.case["call"] == "08089C3C" else self.case.get("months"), "returned"))
        self.before(0x0801A180, lambda _vm, _regs: self.until("turns", 2 if self.case["call"] == "0801A11C" else None, "returned"))
        self.before(0x0807F1A4, lambda _vm, _regs: self.until("battles", 1 if self.case.get("end") == "battle" else None, "battle"))
        vm.on(0x08089C3C, lambda _vm, _regs: None if self.at_end is None else self.ends("game over"))
        # the last player has lost: the ROM says so and stays there, 0x08074F28 waits for a key for ever
        vm.on(0x08074F3C, lambda _vm, _regs: None)
        vm.on(0x08074F72, lambda _vm, _regs: self.ends("game over"))
        # here the ROM's own code says whether a song plays on
        song = vm.hooks[0x080B60B8]
        vm.on(0x080B60B8, lambda vm, regs: song(vm, regs) or None)
        for address in (0x08000380, 0x08000BEC):
            vm.on(address, lambda _vm, _regs: None)
        # the cursor that goes over the cities of a list runs itself
        vm.on(0x0801BBBC, self.over_cities)
        # more words than the recorded games compare
        vm.on(0x080B01C0, lambda _vm, _regs: None)  # its window 0x080BC004 knows the name of the speaker as well
        vm.on(0x080BC004, self.window)
        vm.on(0x0806F7A8, self.in_a_duel)
        vm.on(0x0806F454, self.say(2))  # the envoy, and the question about his condition
        self.before(0x080215EC, self.say(1))  # the sentence below a picture: storms, plagues, revolts
        vm.on(0x0807A1F2, self.say(0))  # 0x0807A1A0: the closing words
        # the formation refuses a choice; with 0 in r1 it is the standing prompt, and 0x080B9C32 writes the words of a question
        vm.on(0x080B6C74, lambda vm, regs: self.speech("", vm.text(regs[0])) if regs[1] and vm.lr() != 0x080B9C36 else None)
        # sentences that are drawn on a panel and not in a window: the battle goes on next month, a siege begins again, the alliance against 董卓, the realm is one
        vm.on(0x080B3B64, lambda vm, regs: self.speech("", games.filled(vm, vm.text(regs[2]), [regs[3]])) if vm.lr() in (0x0804E32E, 0x0807F080) else None)
        vm.on(0x080B2B84, lambda vm, regs: self.speech("", vm.text(regs[1])) if vm.lr() in (0x0807E0E8, 0x0807E412) else None)
        vm.on(0x080B2C84, lambda vm, _regs: self.speech("", vm.text(vm.u32(vm.sp()))) if vm.lr() == 0x0807A5B6 else None)
        # names one by one under a heading: who joined the alliance, the cities that the whole army can leave for
        vm.on(0x080B3AF4, lambda vm, regs: self.speech("", vm.text(regs[3])) if vm.lr() == 0x0807E54C else None)
        vm.on(0x0806AB70, lambda vm, regs: self.speech("", vm.text(regs[1])) if vm.lr() == 0x080BF9E8 else None)
        for address, word in PICTURES.items():
            self.before(address, self.picture_of(word))
        self.before(PERCENT, self.percent)
        for address in LIMITS:
            self.before(address, self.compared(address))
        self.before(0x08036E74, self.losses)
        # questions that only the map of a battle has
        vm.on(0x0804C594, self.taking_back)
        vm.on(0x0804C720, lambda vm, _regs: vm.mu.reg_write(R0, 2) if self.taken_back else None)

    def compared(self, address: int) -> Any:
        return lambda _vm, regs: self.met.add((address, regs[0] & NONE, regs[1] & NONE))

    def percent(self, vm: Machine, regs: list[int]) -> None:
        self.met.add((vm.u32(vm.sp() + 8) & ~1, regs[2] & NONE, regs[1] & NONE))

    def meets(self, mark: str) -> bool:
        """Has the ROM met the limit?  ``ADDRESS:PERCENTAGE+`` the last draw that is a hit, ``-`` the first that is none."""
        address, limit, sign = int(mark[:8], 16), int(mark[9:-1]), mark[-1]
        if address in LIMITS:
            return any(LIMITS[address](r0, r1, limit)[sign] for at, r0, r1 in self.met if at == address)
        return (address, limit, limit + {"-": 0, "+": -1}[sign]) in self.met

    def on_screen(self) -> None:
        """The words written on the screen belong to the whole games and to ``panel_text_audit.py``."""

    def before(self, address: int, action: Any) -> None:
        """An action before the one that the recorder has there."""
        old = self.vm.hooks.get(address)

        def both(vm: Machine, regs: list[int]) -> int | None:
            got = None if self.quiet else action(vm, regs)
            return old(vm, regs) if got is None and old is not None else got
        self.vm.on(address, both)

    def until(self, what: str, often: int | None, end: str) -> None:
        self.passed[what] = self.passed.get(what, 0) + 1
        if self.passed[what] == often:
            raise games.Ends(end)

    # -- the recipe --
    def no_battle(self, vm: Machine, _regs: list[int]) -> int | None:
        if "empty" not in self.case:
            return None
        self.passed["empty"] = self.passed.get("empty", 0) + 1
        flags = vm.u32(games.FLAGS) & ~0x20 | (4 if self.passed["empty"] == self.case["empty"] else 0)
        vm.write(games.FLAGS, flags.to_bytes(4, "little"))
        if "fallen" not in self.case:
            return 0
        for register, value in ((R0, self.case["fallen"]), (R1, 1), (PC, 0x08065A9D)):  # the caller of the battle calls this instead
            vm.mu.reg_write(register, value)
        return None

    def steers(self, vm: Machine, _regs: list[int]) -> None:
        now = self.passed.get("steer", 0)
        self.passed["steer"] = now + 1
        for turn, officer, at, data in self.case.get("steer", ()):
            if turn == now:
                vm.write((OFFICER_B + (officer - 1) * 0x1C if officer else BATTLE) + at, bytes.fromhex(data))

    def pressed(self, _vm: Machine, _regs: list[int]) -> int | None:
        """The key that the loop ``0x080C609C`` waits for."""
        if self.hand is not None:
            key = next(self.hand)
            if key in (1, 2):
                self.hand = None
            return key
        key, self.key = self.key, 0
        return key or None

    def in_a_list(self, back: list[int], mask: int) -> Iterator[int]:
        """The keys in an officer list ``0x080AE62C``: those of the recipe, then the way to the officer and A, or B."""
        vm, at = self.vm, games.LIST
        self.stand(self.player.at)  # before the keys that only sort or turn pages
        for word in self.keys.pop(self.player.at, "").split():
            if word[0] == "S":
                first = 4 if vm.u16(at + 0x6A) == 0 and vm.u16(at + 0x68) else 0  # the information shows nine columns on two pages
                self.column = NONE if word == "S" else int(word[1:]) - first
                yield 4
            else:
                yield KEYS[word]
        count, size = vm.u16(at + 0x60), vm.u16(at + 0x5E)
        options = games.struct.unpack(f"<{count}H", vm.read(vm.u32(at + 0x14), 2 * count)) or tuple(range(size))  # blank lines
        function = vm.code.function
        asked = games.Question("list", back, function(back[0]), function(back[1]), self.list_text, options, min(size, count), size, mask)
        answer = self.answer(asked)
        self.note("ask", asked=asked, answer=answer)
        if answer == NONE:
            yield 2
            return
        page, row = (vm.u16(at + 0x62), size) if answer == START else divmod(answer, size)
        while vm.u16(at + 0x62) != page:
            yield KEYS[">" if page > vm.u16(at + 0x62) else "<"]
        while (cursor := vm.u16(vm.mu.reg_read(R7) + 0x18)) != row:
            yield KEYS["v" if row > cursor and count else "^"]  # in an empty list v goes to the first line, ^ goes round
        yield 1

    def key_of(self, vm: Machine, regs: list[int], answer: int) -> int:
        """START, SELECT or A where the cursor stands, if one key gives the answer; else 0."""
        if vm.lr() == 0x080196FC:
            return {10: 8, 11: 4}.get(answer, 0)
        if vm.u32(vm.sp() + 8) & ~1 != 0x080BC2B4:
            return 0
        return 8 if answer == 1 else int(answer == 1000 + (regs[0] & NONE))

    def on_rand(self, vm: Machine, regs: list[int]) -> int | None:
        if (self.key or self.hand is not None) and vm.lr() == 0x080C61BA:
            return 0  # the picture in which the loop looks at the keys: nobody counts it
        if regs[0] & NONE and not self.quiet:
            word = self.instead.get(vm.u32(games.SEED))
            if word is not None:
                vm.write(games.SEED, word.to_bytes(4, "little"))
        super().on_rand(vm, regs)
        return None

    def picture_of(self, word: Any) -> Any:
        def shown(_vm: Machine, regs: list[int]) -> None:
            self.blow = self.blow or word(regs)
        return shown

    def losses(self, _vm: Machine, _regs: list[int]) -> None:
        """``0x08036E74`` shows the losses behind the picture of an attack."""
        if self.blow:
            self.blows.append(self.blow)
        self.blow = ""

    # -- words --
    def window(self, vm: Machine, _regs: list[int]) -> None:
        """``0x080BC004``: a speech, with the name of the speaker above it."""
        name = vm.u32(vm.sp() + 4)
        self.speech(decoded(vm.text(name)) if name else "", vm.text(vm.u32(vm.sp())))

    def in_a_duel(self, vm: Machine, regs: list[int]) -> None:
        """``0x0806F7A8`` from ``0x08041AF4``: [r7] is the side, 0x0804151C(side) + 2 the officer."""
        officer = vm.u16((0x0200FCF0 if vm.u16(vm.mu.reg_read(R7)) else 0x0200FD08) + 2)
        self.speech(commands._gba_visit_officer_name(self.player.state, officer), vm.text(regs[2]))

    def speech(self, name: str, words: bytes) -> None:
        if not self.quiet:
            self.events.append(games.Event("say", len(self.draws), 0, detail=name, text=words))

    def texts(self) -> list[str]:
        """What was said."""
        out: list[str] = []
        for event in self.events:
            if event.what in ("say", "card"):
                out.append((event.detail + "：" if event.detail else "") + decoded(event.text))
                if event.what == "card" and len(out) > 2 and "[" in out[-3]:  # 0x0807584C on the map: the date with the level, the scenario, the name; the small font has 年 and 月 as [ and \
                    date, level = out[-3].replace("[", "年").replace("\\", "月").split()
                    out[-3:] = [out[-2], date, out[-1], level]
        return out

    def told(self, _vm: Machine, _regs: list[int]) -> None:
        """The wait behind the greeting of a new game draws as Python does."""

    # -- questions --
    def on_page(self, vm: Machine, _regs: list[int]) -> None:
        vm.mu.reg_write(R0, self.player.key([0x080C2BEE, *vm.callers(vm.sp(), 8)]))

    def on_key(self, site: int, kind: str, draws: int) -> None:
        def pressed(vm: Machine, _regs: list[int]) -> None:
            got = self.player.key([site + 4, *vm.callers(vm.sp(), 6)])
            self.draw(draws)
            vm.goes_on(site + 4, got)
        self.vm.on(site, pressed)

    def over_cities(self, vm: Machine, regs: list[int]) -> None:
        self.prompt = (0x0801BBBC, vm.text(regs[1]), tuple(vm.read(regs[0], 44).split(b"\xFF")[0]))

    def taking_back(self, vm: Machine, _regs: list[int]) -> None:
        """``0x0804C594`` samples the keys for 300 ticks: the B key takes the command back from the officers."""
        self.taken_back = bool(self.player.taken([vm.lr()], "whether to take the command back"))

    def answer(self, asked: Any) -> int:
        if asked.kind == "cell" and any(low <= back < high for back in asked.back[:4] for low, high in SHOWN[:2]):
            self.speech("", asked.text)
        if asked.kind == "amount" and self.case["call"] == "0801AF30":
            self.speech("", asked.text)
            return NONE  # Python's caller asks for the number
        if asked.kind == "treasures" and any(SHOWN[2][0] <= back < SHOWN[2][1] for back in asked.back[:4]):
            for name in asked.options:
                self.speech("", name)
        if asked.function == 0x0801BBBC:
            asked = asked._replace(kind="city")
        if self.player.refused:  # Python has not offered the cell, so the draws of the wait 0x0807F768 behind the refusal do not count
            self.player.refused = False
            count, word = self.refusal
            del self.draws[count:]
            self.vm.write(games.SEED, word)
        self.refusal = len(self.draws), self.vm.read(games.SEED, 4)
        return self.player.answer(asked, len(self.draws)) & NONE

    def at_title_now(self, _function: int) -> bool:
        return self.quiet

    def on_menu(self, vm: Machine, regs: list[int]) -> int | None:
        if not self.quiet and vm.code.function(vm.lr()) == 0x080AE62C:
            self.hand = self.in_a_list(self.back(8, 12), vm.u16(vm.sp()))
            return None
        if not self.quiet and vm.code.function(vm.lr()) == 0x080AEC0C:
            return self.column
        if not self.quiet and vm.code.function(vm.lr()) == 0x08088698:  # eight rulers on a page, then 決定
            ruler = self.player.taken(self.back(8, 12), "rulers")
            if ruler >= vm.u8(0x02013460) + 3:
                return NONE if ruler == NONE else 9
            page, row = divmod(ruler, 8)
            vm.write(0x0201C15C, bytes((page,)))
            return row + 1
        got = super().on_menu(vm, regs)
        if not self.quiet and "keys" in self.case and got is not None:
            self.key = self.key_of(vm, regs, got)
        return None if self.key else got

    def to_title(self, vm: Machine, _regs: list[int]) -> None:
        if vm.lr() == 0x0807F482 and self.at_end is None:
            self.at_end = self.memory()

    def memory(self) -> dict[int, bytes]:
        return {address: self.vm.read(address, len(raw)) for address, raw in self.before_it.items()}

    def stand(self, question: int) -> None:
        """The memory at the question, when the ROM comes to it for the first time."""
        if question < len(self.stands):
            return
        if question > len(self.stands):
            raise AssertionError(f"the ROM passed over question {len(self.stands) + 1}")
        memory = self.memory()
        self.stands.append(audit.blocks_sum(self.before_it, memory, *self.aside))
        rows = [(address, data) for address, data in audit.changed(self.held[question], memory) if not any(first <= address < end for first, end in self.aside)]
        if rows:
            self.apart.append(f"question {question + 1}: " + " ".join(f"{address:08X} {data[:8].hex()}" for address, data in rows[:6]))

    # -- a line --
    def play(self, case: dict[str, Any], memory: dict[int, bytes], seen: list[tuple[str, dict[str, Any], Any]], held: list[dict[int, bytes]], state: Any,
             chip: bytes = BLANK) -> dict[str, Any]:
        """The ROM's run of a line, in the words of ``branch_cases_audit.played``."""
        vm, entry = self.vm, int(case["call"], 16)
        for address, raw in (*self.switched_on, *memory.items()):
            vm.write(address, raw)
        vm.chip[:] = chip
        self.case, self.passed, self.events, self.draws = case, {}, [], []
        self.before_it, self.at_end, self.key, self.hand, self.met = memory, None, 0, None, set()
        self.held, self.aside = held, audit.aside_of(case)
        self.stands: list[int] = []
        self.apart: list[str] = []  # where Python's memory was another
        self.keys = {question: keys for question, keys, *_order in case.get("hand", ())}
        self.prompt, self.blow, self.blows = (0, b"", ()), "", []
        self.quiet, self.picture, self.running, self.sorted, self.unified, self.sorting = True, False, False, False, False, None
        self.instead = {int(old, 16): int(new, 16) for old, new in (pair.split(">") for pair in case.get("reseed", "").split())}
        self.player.follow(seen, state, case.get("astray", []))
        gates = vm.read(GATES, len(case.get("gate", "")) // 2)
        vm.write(GATES, bytes.fromhex(case.get("gate", "")))
        if "screen" in case:
            vm.write(SCREEN, b"\1")
        if vm.seen is not None:
            vm.seen.clear()
        if "chosen" in case:
            self.opens(case["chosen"])
        args = LAID[entry](vm, list(case["args"])) if entry in LAID else list(case["args"])
        vm.write(STACK, b"".join((word & 0xFFFFFFFF).to_bytes(4, "little") for word in args[4:]))
        vm.write(audit.SEED, memory[audit.SEED])
        self.quiet, end, result = False, "returned", None
        try:
            result = vm.call(entry, *args[:4])
        except games.Ends as why:
            end = str(why)
        finally:
            vm.write(GATES, gates)
        got = {"end": end, "value": result, "draws": f"{len(self.draws)}:{life.bounds(self.draws):08X}", "word": f"{vm.u32(audit.SEED):08X}", "text": self.texts(),
               "left": len(seen) - self.player.at, "blows": " ".join(self.blows), "before": memory, "after": self.at_end or self.memory(),
               "stands": self.stands}
        return {**got, "card": zlib.crc32(vm.chip)} if "card" in case else got

    def opens(self, chosen: int) -> None:
        """The battle of the blocks, opened by the ROM itself as behind a load."""
        vm = self.vm
        flags, song = vm.u32(games.FLAGS), vm.u8(BATTLE + 0x1D6)
        vm.write(games.FLAGS, (flags | 0x20).to_bytes(4, "little"))
        for step in OPENING:
            vm.call(step)
        vm.write(games.FLAGS, (flags & ~0x20).to_bytes(4, "little"))
        if not flags & 0x20:
            vm.write(BATTLE + 0x1D6, bytes((song,)))
        vm.write(SELECTED, chosen.to_bytes(2, "little"))


# ---- pages, lists, numbers and keys ----------------------------------------------------------------------------------
A, B, SELECT, START_KEY, RIGHT, LEFT, UP, DOWN, TURN_R, TURN_L = (1 << at for at in range(10))
OFFICERS, RULERS, TOWNS, FORM = games.LIST, 0x02022468, 0x02022494, 0x0201BDD0  # the lists on the screen, the new person
SPARE = 0x0203F000  # behind the last variable of the game: what a caller has in its own frame
IDLE = (0, SELECT, START_KEY, A | RIGHT, LEFT | RIGHT)  # no key, or keys that do nothing
RINGS = {b"\xEB\xFA": "内政", b"\xEB\xFB": "軍事", b"\xEB\xF9": "交戦中"}  # one letter in a ring


class Screen:
    """The pages, lists, menus, keyboards and small texts of the lines with ``page``: the ROM's own function draws each from the memory of the line.

    A loop with keys gets the keys of a method ``*_keys``: first a round through everything the keys can do there, in which the ROM must refuse
    what it does not offer, then the way to the answer of the line.  Every look at the keys draws ``rand(1)``, which is 0: these draws are left
    out, so that the random word is that of the page itself; only behind a page that is turned they count, for there Python waits too."""

    def __init__(self, rom: bytes, seen: set[tuple[int, int]] | None = None) -> None:
        vm = self.vm = Machine(rom, seen)
        vm.switch_on()
        self.switched_on = [(address, vm.read(address, size)) for address, size in ((EWRAM, 0x40000), (IWRAM, 0x8000))]
        self.actions: dict[int, Any] = {}

    def on(self, address: int, action: Any) -> None:
        """``action(vm, regs)`` at ``address``, for this line only."""
        if address not in self.vm.hooks:
            self.vm.on(address, lambda vm, regs: self.actions[address](vm, regs) if address in self.actions else None)
        self.actions[address] = action

    def play(self, case: dict[str, Any], memory: dict[int, bytes]) -> dict[str, Any]:
        vm, entry = self.vm, int(case["call"], 16)
        for address, raw in (*self.switched_on, *memory.items()):
            vm.write(address, raw)
        vm.chip[:] = BLANK
        if vm.seen is not None:
            vm.seen.clear()
        self.actions, self.draws, self.keys, self.held, self.looks, self.waits = {}, [], iter(()), itertools.cycle((1, 0)), 0, False
        self.on(0x08071500, self.drawn)
        self.on(0x080010CC, self.pressed)
        text = DRAWN[entry](self, entry, *case["args"])
        if (left := next(self.keys, None)) is not None:
            raise AssertionError(f"the ROM ends before the key {left:X}")
        return {"text": text, "draws": f"{len(self.draws)}:{life.bounds(self.draws):08X}", "word": f"{vm.u32(audit.SEED):08X}", "end": "returned", "left": 0,
                "before": memory, "after": {address: vm.read(address, len(raw)) for address, raw in memory.items()}, "stands": []}

    def drawn(self, _vm: Machine, regs: list[int]) -> int | None:
        if regs[0] & NONE == 1 and not self.waits:
            return 0
        if regs[0] & NONE:
            self.draws.append(regs[0] & NONE)
        return None

    # -- keys --
    def pressed(self, vm: Machine, _regs: list[int]) -> int:
        """``0x0807F5F0`` waits here until the last key is up; everybody else wants the next key."""
        key = next(self.held if vm.code.function(vm.lr()) == 0x0807F5F0 else self.keys, None)
        self.looks += 1
        if key is None or self.looks > 50_000:
            raise AssertionError(f"the ROM wants another key at {vm.lr():08X}")
        return key

    def ask(self, keys: Iterator[int], entry: int, *args: int) -> int:
        """The halfword that the loop gives back for these keys; all of them must be used."""
        self.keys = keys
        got = self.call(entry, *args) & NONE
        if (left := next(keys, None)) is not None:
            raise AssertionError(f"the ROM ends before the key {left:X}")
        return got

    def goes(self, keys: Iterator[int], entry: int, *args: int) -> int:
        """Like ``ask``; the last of these keys are only for a loop that goes on although it was answered."""
        self.keys = keys
        got = self.call(entry, *args) & NONE
        self.keys = iter(())
        return got

    def call(self, entry: int, *args: int) -> int:
        self.vm.write(STACK, b"".join((word & 0xFFFFFFFF).to_bytes(4, "little") for word in args[4:]))
        return self.vm.call(entry, *(word & 0xFFFFFFFF for word in args[:4]))

    def cell(self) -> int:
        """Where the cursor of the menu ``0x080C609C`` stands while it looks at the keys."""
        return self.vm.u16(self.vm.mu.reg_read(R7) + 0x18)

    # -- words --
    def written(self) -> list[bytes]:
        """The texts that ``0x080B2B84`` puts on the screen from now on."""
        out: list[bytes] = []
        self.on(0x080B2B84, lambda vm, regs: out.append(vm.text(regs[1])))
        return out

    def formed(self) -> list[tuple[int, list[Any]]]:
        """The calls of ``0x08021C84(.., .., .., form, values)`` from now on: who calls, and the values or a form without values, a text as its bytes."""
        out: list[tuple[int, list[Any]]] = []

        def note(vm: Machine, regs: list[int]) -> None:
            form, sp = vm.text(regs[3]), vm.sp()
            marks = re.findall(rb"%-?\d*l?([sdu])", form)
            out.append((vm.lr(), [vm.text(vm.u32(sp + 4 * at)) if mark == b"s" else vm.u32(sp + 4 * at) for at, mark in enumerate(marks)] or [form]))
        self.on(0x08021C84, note)
        return out

    # -- small texts and numbers --
    def leaf(self, entry: int, *args: int) -> list[str]:
        got = self.call(entry, *args)
        if entry == 0x080AA960:
            return [decoded(self.vm.text(got))]
        return [self.vm.text(got).hex() if entry == 0x080081C0 else str(got)]

    def digits(self, entry: int, value: int) -> list[str]:
        """``0x080762EC``: the number is written into the buffer of its caller."""
        self.call(entry, SPARE, value)
        return [self.vm.text(SPARE).decode("ascii")]

    def message(self, entry: int, message: int, people: list[int], cities: list[int]) -> list[str]:
        self.vm.write(SPARE, b"".join(man.to_bytes(2, "little") for man in people) + bytes(cities))
        self.call(entry, message, SPARE, SPARE + 2 * len(people), 0)
        return [self.vm.text(0x0201059C).hex()]

    def format(self, entry: int, form: str, *values: Any) -> list[str]:
        at, words = SPARE + 0x100, []
        for value in (form, *values):
            if isinstance(value, str):
                raw = value.encode("cp932") + b"\0"
                self.vm.write(at, raw)
                value, at = at, at + len(raw) + 3 & ~3
            words.append(value)
        self.call(entry, 0x0202207C, SPARE, *words)
        return [self.vm.text(SPARE).hex()]

    # -- lists --
    def cells(self, entry: int, lists: int, rows: list[int], size: int, columns: Any) -> list[str]:
        """The cells of a list, row by row: the object of the list knows at +0x14 where its rows are."""
        self.vm.write(SPARE, b"".join(row.to_bytes(size, "little") for row in rows) + b"\xFF" * size)
        self.vm.write(lists + 0x14, SPARE.to_bytes(4, "little"))
        return ["|".join(audit.bare(decoded(self.vm.text(self.call(entry, lists, row, column)))) for column in columns) for row in range(len(rows))]

    def officers(self, entry: int, *men: int) -> list[str]:
        return self.cells(entry, OFFICERS, list(men), 2, range(14))

    def rulers(self, entry: int, *forces: int) -> list[str]:
        return self.cells(entry, RULERS, list(forces), 1, (0, 1, 2, 4))

    def cities(self, entry: int, *cities: int) -> list[str]:
        return self.cells(entry, TOWNS, list(cities), 1, range(16))

    # -- pages --
    def city_page(self, entry: int, city: int, known: int, page: int) -> list[str]:
        """Behind the domestic command that spies on a city (known 5) the caller gives 0 in r2, else 1."""
        out = self.written()
        self.call(entry, city, known, int(known != 5), page)
        words = [audit.bare(decoded(re.sub(b"\xEB[\xF9-\xFB]", lambda ring: RINGS[ring[0]].encode("cp932"), raw))) for raw in out]
        words = [word for word in words if word]  # the others only change the colour
        return words if page else ["".join(words)]  # years, months and the hundreds of people are texts of their own on the first page

    def dossier(self, entry: int, *args: int) -> list[str]:
        """The names and the values, then the marks of the skills."""
        out, skills = self.written(), []
        self.on(0x080C2348, lambda _vm, regs: skills.append({0x8000: "有", 0x9000: "無"}[regs[2]]))
        self.call(entry, *args)
        return ["".join(audit.bare(decoded(raw)) for raw in out), *skills]

    def war_page(self, entry: int, city: int) -> list[str]:
        out = self.written()
        self.held = iter((1, 0, 0, A))
        self.call(entry, city, SPARE)
        text = "".join(audit.bare(decoded(raw)) for raw in out).replace("対", "")
        return [re.sub(r"\d", "", text), re.sub(r"\D", "", text)]

    def panel(self, entry: int, city: int, page: int) -> list[str]:
        out = self.formed()
        self.vm.write(SPARE, bytes((page, 0, 1, 0, 0, 0, city)))
        self.on(0x0806F9A4, lambda _vm, _regs: 0)  # the picture of a face
        self.call(entry, SPARE)
        words = [value for caller, values in out if self.vm.code.function(caller) != 0x080C81CC for value in values]
        return [audit.bare(decoded(word)).removesuffix("軍") if isinstance(word, bytes) else str(word) for word in words]

    def banner(self, entry: int, city: int) -> list[str]:
        """The month, the name and the ring before it."""
        out, names = self.formed(), []
        self.on(0x08021C00, lambda vm, regs: names.append(vm.text(regs[3])))
        self.vm.write(0x0202263C, bytes(2))  # it is not on the screen yet
        self.call(entry, city)
        ring = RINGS.get(names[0][:2], "")
        return [" ".join(map(str, out[0][1])), audit.bare(decoded(names[0][2 * bool(ring):])), ring if ring in ("", "交戦中") else "委任" + ring]

    def event_page(self, entry: int, event: int, _key: int) -> list[str]:
        """``0x080C5568``: the six symbols, whose callback marks the cities of the one under the cursor."""
        out, marks = self.written(), []

        def begins(_vm: Machine, _regs: list[int]) -> None:
            out.clear()
            marks.clear()
        self.on(entry, begins)
        self.on(0x08001630, lambda vm, regs: marks.append(regs[0] - 0x54) if vm.code.function(vm.lr()) == 0x080C5174 and regs[3] != 0x68D9 else None)
        self.ask(self.event_keys(event), 0x080C5568)
        return ["".join(audit.bare(decoded(raw)) for raw in out), " ".join(map(str, marks))]

    def event_keys(self, event: int) -> Iterator[int]:
        yield from (0, A, UP, DOWN, LEFT, RIGHT)
        yield from (RIGHT,) * event
        yield B

    def turning(self, entry: int, what: str, who: int, view: int, keys: list[int]) -> list[str]:
        """The pages one after the other, and the key that ends them."""
        pages: list[int] = []
        self.waits, word = True, self.vm.read(audit.SEED, 4)
        self.on(0x080C26A0 if what == "officer" else 0x080C1AC8, lambda _vm, regs: pages.append(regs[3]))
        for self.held in (itertools.cycle((1, 0)), itertools.repeat(0)):  # with the key before it still down; the shortest wait, as in Python
            pages.clear()
            self.draws.clear()
            self.vm.write(audit.SEED, word)
            got = self.ask(iter(keys), entry, who, view, 0 if what == "officer" else 1)
        return [f"{pages} -> {got}"]

    def opening(self, entry: int) -> list[str]:
        """The pictures whose words Python prints; ``0x0807F444`` shows the title ``0x08079DC8`` before them.  A key ends both behind any picture."""
        clock, shown, looks = [0], [], [0]

        def timer(_vm: Machine, regs: list[int]) -> int:  # 0x08001970: 0 starts it again
            clock[0] = clock[0] + 7 if regs[0] else 0
            return clock[0]

        def run(function: int, moment: int) -> int:
            """With a key at this look at the keys, and with none for -1.  The first look of every place in the code is a moment."""
            shown.clear()
            looks[0] = 0

            def look(vm: Machine, _regs: list[int]) -> int:
                looks[0] += 1
                if moment < 0:
                    moments.setdefault((vm.lr(), *vm.callers(vm.sp(), 3)), looks[0])
                return A if looks[0] == moment else 0
            self.on(0x0807F5F0, look)
            return self.call(function) & NONE
        self.on(0x08001970, timer)
        self.on(0x08078310, lambda _vm, regs: shown.append(regs[0] & NONE))
        for function in (0x08079DC8, entry):
            moments: dict[tuple[int, ...], int] = {}
            ended, whole = run(function, -1), shown[:]
            until = max((moment for place, moment in moments.items() if place[0] == 0x08079E92), default=0)
            for place, moment in moments.items():
                goes_on = moment <= until  # the title waits until the key is up and forgets it
                if ended or run(function, moment) != int(not goes_on) or shown != (whole if goes_on else whole[:len(shown)]):
                    raise AssertionError(f"0x{function:08X} shows {shown} with a key at {place[0]:08X}")
        return [f"opening.{1 if picture == 2 else picture - 12}" for picture in whole if picture == 2 or 0x0E <= picture <= 0x1B]

    # -- questions --
    def key_loop(self, entry: int, kind: str, *args: Any) -> list[str]:
        return [str(getattr(self, "asked_" + kind)(entry, *args))]

    def asked_yesno(self, entry: int, answer: int) -> int:
        """Every place, flag and text with which a question is asked, and every way to this answer."""
        got = set()
        for x, y, text, flag in ((NONE, NONE, 0x080EFBEC, 0), (NONE, NONE, 0x080EFBEC, 1), (0x18, 0x0A, 0x080EFBEC, 0), (0x17, 0x0F, 0, 0)):
            for keys in ((A,), (*IDLE, RIGHT, LEFT, A), (LEFT, RIGHT, A)) if answer else ((B,), (*IDLE, RIGHT, LEFT, RIGHT, RIGHT, LEFT, A), (RIGHT, B), (LEFT, A)):
                got.add(self.ask(iter(keys), entry, x, y, text, flag))
        if len(got) != 1:
            raise AssertionError(f"the question gives {sorted(got)}")
        return got.pop()

    def asked_amount(self, entry: int, low: int, high: int, answer: int) -> int:
        """There is no question, and no key, where the lowest is not below the highest."""
        return self.ask(iter(()) if low >= high else self.amount_keys(low, high, answer), entry, low, high, 0x080F67F4, 1, 0x0D, 0)

    def asked_amounts(self, entry: int, low: int, high: int) -> str:
        """Which of the numbers round the limits are taken, and as what; and what B gives."""
        if low >= high:
            return str(self.asked_amount(entry, low, high, NONE))
        out = []
        for word in (*map(str, audit.numbers_tried(low, high)), "b"):
            again = []

            def keys() -> Iterator[int]:
                yield 0
                if word != "b" and int(word) < 10 ** (5 - self.column()):  # no longer number fits into the box
                    yield from self.number_keys(int(word))
                    yield A
                if word != "b":
                    again.append(word)
                yield B
            got = self.goes(keys(), entry, low, high, 0x080F67F4, 1, 0x0D, 0)
            out.append(f"{word}:{'-' if again else got}")
        return " ".join(out)

    def in_the_box(self) -> list[int]:
        """The five digits of a number that is asked for."""
        return list(self.vm.read(self.vm.mu.reg_read(R4) + 0x22, 5))

    def column(self) -> int:
        """The digit on which the cursor stands; at first the leftmost that the highest number has."""
        return self.vm.u16(self.vm.mu.reg_read(R4) + 0x1C)

    def number_keys(self, number: int) -> Iterator[int]:
        """From the leftmost digit to the last one."""
        for at in range(self.column(), 5):
            while (ways := (int(f"{number:05d}"[at]) - self.in_the_box()[at]) % 10):
                yield UP if ways <= 5 else DOWN
            if at < 4:
                yield RIGHT

    def amount_keys(self, low: int, high: int, answer: int) -> Iterator[int]:
        """Five digits; the first number is the lowest.  They are reckoned into a halfword (``0x080B0768``): 70000 is 4464."""
        digits, column = self.in_the_box, self.column
        yield from (*IDLE, TURN_R, TURN_L)
        first = column()
        if int("".join(map(str, digits()))) != low:
            raise AssertionError(f"the first number is {digits()}")
        for key, number in ((LEFT, high), (LEFT, 0), (DOWN, 9 * 10 ** (4 - first)), (UP, 0), (UP, 10 ** (4 - first)), (DOWN, 0)):
            yield key
            if int("".join(map(str, digits()))) != number:
                raise AssertionError(f"the key {key:X} gives {digits()}, not {number}")
            if not low <= number & NONE <= high:
                yield A  # refused, the question goes on
        while column() != 4:
            yield RIGHT
        for number in (low, 0):
            yield RIGHT
            if int("".join(map(str, digits()))) != number:
                raise AssertionError(f"behind the last digit comes {digits()}, not {number}")
        while column() != first:
            yield LEFT
        if answer == NONE:
            yield B
            return
        yield from self.number_keys(answer)
        yield A

    def asked_yesnos(self, entry: int) -> str:
        """The cursor stands on はい at first; B is いいえ."""
        out = []
        for word, ways in (("", ((A,),)), ("y", ((RIGHT, LEFT, A),)), ("n", ((RIGHT, A), (B,)))):
            got = {self.ask(iter(keys), entry, NONE, NONE, 0x080EFBEC, 0) for keys in ways}
            out.append(f"{word}:{' '.join(map(str, sorted(got)))}")
        return " ".join(out)

    def asked_forces(self, entry: int, forces: list[int]) -> str:
        self.vm.write(0x020109F6, bytes((*forces, 0xFF)))
        return self.every_row(RULERS, forces, entry, 0x020109F6, 0, 0x080F67F4)

    def asked_cities(self, entry: int, cities: list[int]) -> str:
        self.vm.write(0x020109CA, bytes((*cities, 0xFF)))
        return self.every_row(TOWNS, cities, entry, 0x020109CA, 1, 0x080F1E28)

    def every_row(self, lists: int, rows: list[int], entry: int, *args: int) -> str:
        """What A gives on every row, that nothing lies behind the last one, and what B gives."""
        out = []
        for word in (*range(1, len(rows) + 2), 0):
            again = []

            def keys() -> Iterator[int]:
                yield 0
                if 0 < word <= len(rows):
                    yield from self.to_row(lists, word - 1)
                    yield A
                elif word:
                    yield from self.to_row(lists, len(rows) - 1)
                    for key in (DOWN, RIGHT):
                        yield key
                        if self.cell() or self.vm.u16(lists + 0x20) != (key == DOWN) * ((len(rows) - 1) // 6):
                            raise AssertionError(f"the key {key:X} leads behind the last row")
                else:
                    yield B
                again.append(word)
                yield A
            got = self.goes(keys(), entry, *args)
            out.append(f"{word}:{'-' if again else got}")
        return " ".join(out)

    def to_row(self, lists: int, place: int) -> Iterator[int]:
        page, row = divmod(place, 6)
        while self.vm.u16(lists + 0x20) != page:
            yield RIGHT
        while self.cell() != row:
            yield DOWN

    def asked_force(self, entry: int, forces: list[int], answer: int) -> int:
        self.vm.write(0x020109F6, bytes((*forces, 0xFF)))
        return self.ask(self.list_keys(RULERS, forces, answer, True), entry, 0x020109F6, 0, 0x080F67F4)

    def asked_city(self, entry: int, cities: list[int], answer: int) -> int:
        """The only caller, the city from which a ruler marches, gives 1 in r1: nobody can go back."""
        self.vm.write(0x020109CA, bytes((*cities, 0xFF)))
        return self.ask(self.list_keys(TOWNS, cities, answer, False), entry, 0x020109CA, 1, 0x080F1E28)

    def list_keys(self, lists: int, rows: list[int], answer: int, leaves: bool) -> Iterator[int]:
        """Six rows on a page; the cursor goes round on the page, LEFT and RIGHT turn the pages round and keep the row where there is one, L and R turn the columns of the cities."""
        vm, last = self.vm, (len(rows) - 1) // 6

        def at(page: int, row: int, key: int) -> None:
            if (vm.u16(lists + 0x20), self.cell()) != (page, row):
                raise AssertionError(f"the key {key:X} leads to page {vm.u16(lists + 0x20)}, row {self.cell()}, not to {page}, {row}")

        def round_the_page(page: int) -> Iterator[int]:
            lowest = min(len(rows) - 6 * page, 6) - 1
            for key, row in ((0, 0), (UP, lowest), (UP, max(lowest - 1, 0)), (DOWN, lowest), (DOWN, 0)):
                yield key
                at(page, row, key)
        yield from IDLE if leaves else (*IDLE, B, TURN_L, TURN_R, TURN_R, TURN_R, TURN_R, TURN_R, TURN_R, TURN_L)
        at(0, 0, 0)
        yield from round_the_page(0)
        for key, pages in ((RIGHT, (*range(1, last + 1), 0)), (LEFT, (*range(last, -1, -1),) if last else (0,))):
            for page in pages:
                yield key
                at(page, 0, key)
                if last and page == last:
                    yield from round_the_page(page)
        if last:
            yield UP
            at(0, 5, UP)
            yield LEFT
            at(last, (len(rows) - 1) % 6, LEFT)
            yield RIGHT
        if answer == 0xFF:
            yield B
            return
        yield from self.to_row(lists, rows.index(answer))
        yield A

    # -- a new ruler or officer --
    def keyboard(self, entry: int, kind: str, text: str) -> list[str]:
        self.call_keys = self.name_keys(text) if kind == "name" else self.reading_keys(text)
        self.ask(self.call_keys, entry, SPARE)
        return [self.vm.text(SPARE).hex()]

    def every_move(self) -> Iterator[int]:
        """The four arrows on every cell that the cursor can reach."""
        ways: dict[int, dict[int, int]] = {}
        while True:
            here = self.cell()
            if key := next((key for key in (UP, DOWN, LEFT, RIGHT) if key not in ways.setdefault(here, {})), None):
                yield key
                ways[here][key] = self.cell()
                continue
            paths: dict[int, tuple[int, ...]] = {here: ()}
            for cell in (order := [here]):
                for key, there in ways.get(cell, {}).items():
                    if there not in paths:
                        paths[there] = (*paths[cell], key)
                        order.append(there)
            if (goal := next((cell for cell in order if len(ways.get(cell, {})) < 4), None)) is None:
                return
            yield from paths[goal]

    def to(self, target: int) -> Iterator[int]:
        """The way of the cursor to a letter (10 and more) or to one of the four fields above them (1 to 4)."""
        while target < 10 <= self.cell() or self.cell() >= 20:
            yield UP
        if target < 10:
            while (self.cell() + 1) // 2 != target:
                yield RIGHT
            return
        while self.cell() < 10:
            yield DOWN
        while self.cell() % 10 != target % 10:
            yield RIGHT if target % 10 > self.cell() % 10 else LEFT
        while self.cell() != target:
            yield DOWN

    def letters(self) -> list[int]:
        """The open page of the name keyboard."""
        return list(games.struct.unpack("<50H", self.vm.read(0x0201C0C0, 100))[:self.vm.u16(0x0201C13C)])

    def kind_of(self, letter: str) -> int:
        """The first page has the 48 kinds of letters, two of them in the fields 2 and 3."""
        code = int.from_bytes(letter.encode("cp932"), "big")
        first, last = (games.struct.unpack("<50H", self.vm.read(table, 100)) for table in (0x081F7D94, 0x081F7D30))
        return next(kind for kind in range(50) if kind != 0x2E and first[kind] <= code <= last[kind])

    def open_kind(self, kind: int) -> Iterator[int]:
        vm = self.vm
        if vm.u16(0x0201C130):  # letters are open
            yield from self.to(1)
            yield A
        if kind in (0x2C, 0x2D):
            yield from self.to(kind - 0x2A)
        else:
            grid = {0x24: 0x25, 0x25: 0x27, 0x26: 0x28, 0x27: 0x29, 0x28: 0x2A, 0x29: 0x2B, 0x2A: 0x2C, 0x2B: 0x2D, 0x30: 0x31}
            yield from self.to(10 + grid.get(kind, kind))
        yield A

    def every_page(self, kind: int) -> Iterator[int]:
        """R and L turn the pages of a kind; at last its first letter."""
        yield from self.open_kind(kind)
        yield from self.every_move()
        pages: list[list[int]] = []
        while self.letters() not in pages:
            pages.append(self.letters())
            yield TURN_R
        yield from self.every_move()
        for page in range(len(pages)):
            yield from self.to(1 + page % 4)
            yield TURN_L
        if self.letters() != pages[0]:
            raise AssertionError("L does not lead back to the first page")
        yield from self.to(10)
        yield A

    def name_letter(self, letter: str) -> Iterator[int]:
        yield from self.open_kind(self.kind_of(letter))
        while (code := int.from_bytes(letter.encode("cp932"), "big")) not in self.letters():
            yield TURN_R
        yield from self.to(10 + self.letters().index(code))
        yield A

    def name_keys(self, text: str) -> Iterator[int]:
        yield from (*IDLE, TURN_R, TURN_L)
        yield from self.every_move()
        for field in (1, 4):
            yield from self.to(field)
            yield from (TURN_R, TURN_L, A)  # no letters are open, and 決定 wants a letter: nothing
        for kind in (0x2C, 0x2D, 0x2F, 0x30, self.kind_of(text[0]), 0):  # hiragana and katakana, which stay open, signs, 旧字, the first sound
            yield from self.every_page(kind)
            yield B
        for place in (10, 4):  # B on a letter and on a field: back to the first page
            yield from self.to(10)
            yield A
            yield from self.to(place)
            yield B
            if self.vm.u16(0x0201C130):
                raise AssertionError("B does not lead back to the first page")
        for letter in text:
            yield from self.name_letter(letter)
        if len(text) == 4:
            yield from self.name_letter(text[0])  # there is no fifth
        yield from self.to(4)
        yield from (A, B)  # not yet
        yield from self.to(4)
        yield from (A, A)

    def reading_keys(self, text: str) -> Iterator[int]:
        vm = self.vm

        def letter(sign: str) -> Iterator[int]:
            page, at = divmod(vm.read(0x081F7ED4, 60).index(sign.encode("cp932")), 50)
            while vm.u16(0x0201C12A) != page:
                yield TURN_R if page else TURN_L
            yield from self.to(10 + at)
            yield A
        yield from (*IDLE, B, TURN_L)
        for turn in (TURN_R, TURN_R, TURN_L):
            yield from self.every_move()
            yield from self.to(4)
            yield turn
        for sign in text.strip():
            yield from letter(sign)
        if len(text) == 10:
            yield from letter(text[0])
        yield from self.to(4)
        yield from (A, B)
        yield from self.to(4)
        yield from (A, A)

    def points(self, entry: int, _kind: str, sex: int, band: int, _word: int, sure: list[int], wanted: list[int], name: str) -> list[str]:
        seed, reach = self.vm.read(audit.SEED, 4), []
        self.vm.write(FORM, bytes.fromhex(name).ljust(9, b"\0"))
        self.ask(self.points_keys(entry == 0x08082E94, sure, wanted, reach), entry, sex, band)
        text = [str(list(self.vm.read(FORM + 0x1E, 5))), f"{self.vm.u32(audit.SEED):08X}", " ".join(reach)]
        self.draws.clear()  # the word of the line tells of them; Python has the new person and his dice beside the game
        self.vm.write(audit.SEED, seed)
        return text

    def points_keys(self, officer: bool, sure: list[int], wanted: list[int], reach: list[str]) -> Iterator[int]:
        """The dice of an officer first, until the player agrees; then the points on five values: A and R add 1 and 10, B and L take them back.
        ``reach`` gets the lowest and the highest number of each value."""
        vm, asked, most = self.vm, iter(sure), 99 if officer else 100

        def now(at: int) -> int:
            return vm.u16(vm.mu.reg_read(R7) + (0x10 if officer else 0x20) + 2 * at)

        def spare() -> int:
            return vm.u16(vm.mu.reg_read(R7) + (8 if officer else 0x10))
        if officer:
            for answer in asked:
                yield A if answer else B
                if answer:
                    break
        for key, at in ((0, 0), (UP, 4), (UP, 3), (DOWN, 4), (DOWN, 0), *((key, 0) for key in (*IDLE, RIGHT, LEFT))):
            yield key
            if vm.u16(0x0201BE32) != at:
                raise AssertionError(f"the key {key:X} leads to the value {vm.u16(0x0201BE32)}, not to {at}")
        base, left = now(0), spare()
        steps = [(B, base), (TURN_L, base), (TURN_R, base + 10), (A, base + 11), (B, base + 10), (TURN_L, base), (A, base + 1), (TURN_L, base)]
        if left > most - base:  # up to the most and back
            steps += [*((TURN_R, min(base + 10 * step, most)) for step in range(1, 11)), (A, most), *((TURN_L, max(most - 10 * step, base)) for step in range(1, 11))]
        for key, value in steps:
            yield key
            if now(0) != value:
                raise AssertionError(f"the key {key:X} gives {now(0)}, not {value}")
        for at in range(5):
            while vm.u16(0x0201BE32) != at:
                yield DOWN
            low = now(at)
            for key, rest in ((TURN_R, 10), (A, 1)):  # the last point would end the window
                before = -1
                while spare() > rest and now(at) != before:
                    before = now(at)
                    yield key
            top = now(at) + (spare() == 1 and now(at) < most)
            yield from (TURN_L,) * 11
            if now(at) != low:
                raise AssertionError(f"the value {at} goes back to {now(at)}, not to {low}")
            reach.append(f"{low}-{top}")
        more = [value - now(at) for at, value in enumerate(wanted)]
        for at in (rows := [at for at in range(5) if more[at]]):
            while vm.u16(0x0201BE32) != at:
                yield DOWN
            if at == rows[-1] and more[at] % 10 == 0:
                yield A  # so that R uses up what is left
                more[at] -= 1
            yield from (TURN_R,) * (more[at] // 10)
            if more[at] % 10:
                yield from (TURN_R,) if at == rows[-1] else (A,) * (more[at] % 10)
        for answer in asked:
            yield from (A,) if answer else (B, B, A)

    def faces(self, entry: int, group: int, officer: int) -> list[str]:
        """``0x0808FE3C``: five faces at a time; how many there are, and which somebody else has."""
        shown: set[int] = set()
        taken: set[int] = set()
        self.ask(self.face_keys(shown, taken), 0x0808FE3C, group, officer)
        return [str(len(shown)), " ".join(map(str, sorted(taken)))]

    def face_keys(self, shown: set[int], taken: set[int]) -> Iterator[int]:
        vm = self.vm

        def look() -> list[int]:
            numbers, marks = (games.struct.unpack("<5H", vm.read(at, 10)) for at in (0x0201C292, 0x0201C288))
            first = vm.u16(0x0201C282)
            shown.update(number - first + 1 for number in numbers)
            taken.update(number - first + 1 for number, mark in zip(numbers, marks) if mark)
            return [row for row, mark in enumerate(marks) if mark]
        for turn in (TURN_R, TURN_L):
            yield 0
            before = set()
            while (page := vm.u16(0x0201C2A8)) not in before:
                before.add(page)
                look()
                yield turn
        yield 0
        while taken and not look():
            yield TURN_R
        for row in look()[:1]:
            while self.cell() != row:
                yield RIGHT
            yield A  # refused
            yield 0
        while self.cell() in look():
            yield RIGHT
        yield A

    def new_rulers(self, entry: int) -> list[str]:
        """The rulers of a scenario, eight on a page, then 決定; B goes back.  The dialogs behind a ruler are other functions.
        Its caller ``0x08088B0C`` forgets the rulers with a player first: Python keeps them beside the game."""
        rows: set[int] = set()
        players = self.vm.read(0x0201351D, 24)
        if back := self.ask(iter((B,)), 0x08088B0C, 0):
            raise AssertionError(f"B gives {back}")
        self.on(0x08087E3C, lambda _vm, _regs: 1)
        self.on(0x0808A560, lambda _vm, _regs: 0)
        self.on(0x0808713C, lambda _vm, _regs: 0)
        ended = self.ask(self.ruler_keys(rows), 0x08088B0C, 0)
        if rows != set(range(len(rows))) or any(self.vm.read(0x0201351D, len(rows))):
            raise AssertionError(f"the rulers {sorted(rows)} can be chosen")
        self.vm.write(0x0201351D, players)
        return [str(len(rows)), str(ended)]

    def ruler_keys(self, rows: set[int]) -> Iterator[int]:
        vm = self.vm
        chosen = 0x0201351D  # 1: this force has a player
        yield from (*IDLE, TURN_R, TURN_L, RIGHT, RIGHT, LEFT, LEFT, UP, UP, DOWN)
        for page in range(4):
            while self.cell() != 1:
                yield DOWN
            for _row in range(8):
                before = vm.read(chosen, 24)
                here = self.cell()
                yield A
                rows.update(at for at in range(24) if vm.read(chosen, 24)[at] != before[at])
                yield A
                yield DOWN
                if self.cell() in (1, 9) or self.cell() == here:
                    break
            yield RIGHT
        if len(rows) > 8:  # the ninth is refused
            for keys in ((A, A, A), (A,)):
                while vm.u8(0x0201C15C):
                    yield LEFT
                while self.cell() != 1:
                    yield DOWN
                for _row in range(8):
                    yield A
                    yield DOWN
                if len(keys) == 1:
                    break
                yield RIGHT
                while self.cell() != 1:
                    yield DOWN
                yield from keys
                if sum(vm.read(chosen, 24)) != 8:
                    raise AssertionError(f"{sum(vm.read(chosen, 24))} rulers have a player")
            while True:
                before = vm.u8(0x0201C15C)
                yield RIGHT
                if vm.u8(0x0201C15C) == before:
                    break
        for _way in range(2):
            while self.cell() != 9:
                yield DOWN
            yield UP  # to the last ruler of the page
            if self.cell() != (len(rows) - 1) % 8 + 1:
                raise AssertionError(f"above 決定 stands the row {self.cell()} of {len(rows)} rulers")
        yield DOWN
        yield A


DRAWN = {
    0x0806AA88: Screen.digits, 0x080771F0: Screen.message, 0x08079F84: Screen.opening, 0x08081534: Screen.points, 0x08082E94: Screen.points, 0x08086480: Screen.keyboard,
    0x08086898: Screen.keyboard, 0x08088698: Screen.new_rulers, 0x0808F98C: Screen.faces, 0x080AD67C: Screen.officers, 0x080AFA4C: Screen.key_loop, 0x080AFB44: Screen.key_loop,
    0x080AFDC0: Screen.key_loop, 0x080B1064: Screen.key_loop, 0x080B4FEC: Screen.format, 0x080C181C: Screen.war_page, 0x080C1AC8: Screen.city_page, 0x080C1FC8: Screen.turning,
    0x080C26A0: Screen.dossier, 0x080C2B40: Screen.turning, 0x080C2EC0: Screen.rulers, 0x080C3DE0: Screen.cities, 0x080C5504: Screen.event_page, 0x080C6478: Screen.key_loop,
    0x080C81CC: Screen.banner, 0x080C89EC: Screen.panel, **{entry: Screen.leaf for entry in audit._numbers()},
}


def _in_memory(*places: tuple[int, int, bytes], first: int = 0) -> Any:
    """The function reads all arguments behind the first ones in the work memory: address, size, what follows."""
    def lay(vm: Machine, args: list[int]) -> list[int]:
        for (address, size, behind), value in zip(places, args[first:], strict=True):
            vm.write(address, (value & (1 << 8 * size) - 1).to_bytes(size, "little") + behind)
        return args[:first]
    return lay


def _list_080adb90(vm: Machine, args: list[int]) -> list[int]:
    return [*_in_memory((games.LIST + 0x70, 4, b""))(vm, args), games.LIST]


def _name_080810e0(vm: Machine, args: list[Any]) -> list[int]:
    vm.write(0x0201BDD0, bytes.fromhex(args[1]).ljust(9, b"\0"))
    return args[:1]


# What the callers of a function have laid into the work memory.
LAID: dict[int, Any] = {
    0x08014880: _in_memory((0x020109CA, 1, b"\xFF"), first=2),  # the city that 0x08014514 may take
    0x0801EC00: _in_memory((0x0200EB10, 2, b""), (0x0200EB12, 2, b"")),
    0x0807A4AC: _in_memory((0x020133D8, 2, b"")),  # the ruler of the unified realm
    0x080810E0: _name_080810e0,
    0x0808D6B8: _in_memory(*((0x0201C1FC + at, 1, b"") for at in range(4)), first=1),  # what the ally was promised
    0x080A095C: _in_memory((0x0200EA9C, 2, b""), first=2),  # the envoy
    0x080ADB90: _list_080adb90,
}


# ---- a line ----------------------------------------------------------------------------------------------------------
def told(rom: list[str], python: list[str]) -> str:
    """The sentences of the ROM as the line keeps them: with the name of the speaker where Python writes it before them."""
    words, data, at = [], "".join(map(life.plain, python)), 0
    for text in map(life.plain, rom):
        if not text:
            continue
        name, colon, rest = text.partition("：")
        plain = rest if colon and data.find(text, at) < 0 else text
        at = max(at, data.find(plain, at) + len(plain))
        words.append(audit.mark(plain))
    return " ".join(words)


def ran_blocks(seen: set[tuple[int, int]]) -> set[int]:
    return {at for start, size in seen for at in range(start, start + size, 2)}


def beside(case: dict[str, Any], seen: set[tuple[int, int]] | None) -> list[str]:
    """The blocks of the line that the ROM has not run."""
    missing = sorted(set(case["blocks"].split()) - {f"{at - 0x08000000:06X}" for at in ran_blocks(seen)}) if seen is not None else []
    return ["does not run through " + " ".join(missing)] if missing else []


def draw(screen: Screen, case: dict[str, Any], write: bool, changes: bool) -> list[str]:
    """What differs between the page of the ROM, the page of Python and the line."""
    mine = audit.run(case, 0)
    got, bad = screen.play(case, mine["before"]), []
    if not case["page"]:
        if not write:
            return ["only a recipe"]
        case.update(draws=got["draws"], word=got["word"], page=audit.mark(life.plain("|".join(got["text"]))), stands=[])
    if "changes" not in case or changes:
        case["changes"] = audit.words_of(audit.changed(got["before"], got["after"]))
    bad += [f"Python: {one}" for one in audit.differs(case, mine)]
    bad += [f"the ROM now: {one}" for one in audit.differs(case, got)]
    return bad + beside(case, screen.vm.seen)


def play(console: Console, case: dict[str, Any], write: bool, changes: bool) -> list[str]:
    """What differs between the ROM, Python and the line.  With ``write`` a line that is only a recipe is completed, with ``changes`` the memory is written anew."""
    mine = audit.run(case, 0, Noted) if "draws" in case else audit.run({**case, "draws": "100000:"}, 0, Noted)
    player, bad = mine["player"], []
    got = console.play(case, mine["before"], player.seen, player.held, player.state, mine.get("chip", BLANK))
    if "draws" not in case:
        if not write:
            return ["only a recipe"]
        case.pop("asked", None)
        if player.rows:
            case["asked"] = life.pack(player.rows)
        if "hand" in case:
            case["hand"] = [[question, *player.hand[question]] for question, *_keys in case["hand"]]
        case.update(draws=got["draws"], word=got["word"], told=told(got["text"], mine["text"]))
        if "mask" in case:
            case["result"] = got["value"] & case["mask"]
        if "card" in case:
            case["card"] = got["card"]
        if "blows" in case:
            case["blows"] = got["blows"]
        if got["end"] != "returned":
            case["end"] = got["end"]
    if "changes" not in case or changes:
        case["changes"] = audit.words_of(audit.changed(got["before"], got["after"]))
        case["stands"] = got["stands"]
    bad += [f"the memory of the ROM at {one}" for one in console.apart]
    if told(got["text"], mine["text"]) != case["told"]:
        bad.append(f"the ROM says {' / '.join(map(life.plain, got['text']))}")
    bad += [f"Python: {one}" for one in audit.differs(case, mine)]
    if case.get("blows", got["blows"]) != got["blows"]:
        bad.append(f"the pictures of the ROM are {got['blows']}")
    bad += [f"the ROM now: {one}" for one in audit.unlike(case, got)]
    bad += [f"the ROM does not meet the limit {mark}" for mark in case.get("holds", "").split() if not console.meets(mark)]
    return bad + beside(case, console.vm.seen)


def one(task: tuple[dict[str, Any], bool, bool, bool]) -> tuple[dict[str, Any], list[str], set[tuple[int, int]], float]:
    case, blocks, write, changes = task
    began = time.time()
    game_loop.set_language("ja")
    kind, plays = (Screen, draw) if "page" in case else (Console, play)
    if kind not in _machines:
        _machines[kind] = kind(find_rom().read_bytes(), set() if blocks else None)
    try:
        bad = plays(_machines[kind], case, write, changes)
    except Exception as wrong:  # noqa: BLE001  a line that stops is a finding, the other lines go on
        frames = traceback.extract_tb(wrong.__traceback__)[-2:]
        bad = [f"{type(wrong).__name__}: {wrong} at {' < '.join(f'{frame.name}:{frame.lineno}' for frame in frames)}"]
    return case, bad, set(_machines[kind].vm.seen or ()), time.time() - began


_machines: dict[type, Any] = {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("words", nargs="*", metavar="WORD", help="only lines whose names contain one of the words")
    parser.add_argument("--area", choices=audit.AREAS, action="append", help="only the lines of this area")
    parser.add_argument("--jobs", type=int, default=1, help="lines at the same time")
    parser.add_argument("--blocks", type=Path, help="write the code that ran for each line into this file (slower)")
    parser.add_argument("--write", action="store_true", help="complete the lines that are only a recipe")
    parser.add_argument("--changes", action="store_true", help="write the bytes that every line changes anew")
    args = parser.parse_args()
    if args.write and args.changes:
        parser.error("--write or --changes")
    try:
        ready()
    except gba_local_files.LocalFileMissing as missing:
        return gba_local_files.finish("gba_build_branch_cases", "", (gba_local_files.left_out("the lines of branch_cases.jsonl on the ROM", missing),), ())
    every = audit.load()
    cases = [case for case in every if (not args.area or case["area"] in args.area)
             and (not args.words or any(word in case["name"] for word in args.words)) and (not args.write or not case.get("page", case.get("draws")))]
    ran, faults, done = {}, [], {}
    with multiprocessing.Pool(args.jobs, audit.load) as pool:
        for case, bad, seen, seconds in pool.imap(one, [(case, args.blocks is not None or args.write, args.write, args.changes) for case in cases], chunksize=1):
            name = f"{case['area']}/{case['no']} {case['name']}"
            ran[name], done[case["area"], case["no"]] = seen, None if bad else case
            faults += [f"{name} {case['call']}: {'; '.join(bad)[:900]}"] if bad else []
            if bad or args.write:
                print("OTHER" if bad else "same", name, case["call"], f"{seconds:.0f} s", "; ".join(bad)[:900], flush=True)
    if args.blocks:
        write_blocks(args.blocks, ran)
    if args.write or args.changes:
        rows = []
        for line in audit.CASES.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            case = done.get((row.get("area"), row.get("no")))
            rows.append(line if case is None else json.dumps(ordered(case), ensure_ascii=False, separators=(",", ":")))
        audit.CASES.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
        with audit.QUESTIONS.open("w", encoding="utf-8", newline="") as file:
            out = csv.writer(file, lineterminator="\n")
            out.writerow(("area", "no", "sums"))
            for case in every:
                case = done.get((case["area"], case["no"])) or case
                if case.get("stands"):
                    out.writerow((case["area"], case["no"], " ".join(f"{one:08X}" for one in case["stands"])))
    return gba_local_files.finish("gba_build_branch_cases", f"{len(cases) - len(faults)} of {len(cases)} lines are the ROM's", (), faults)


ORDER = ("area", "no", "name", "from", "pokes", "seed", "reseed", "saved", "call", "args", "months", "chosen", "quiet", "empty", "fallen", "steer", "gate", "held", "aside", "keys", "astray",
         "screen", "chip", "hand", "asked", "draws", "word", "told", "result", "mask", "end", "changes", "blows", "card", "page", "holds",
         "blocks")


def ordered(case: dict[str, Any]) -> dict[str, Any]:
    return {key: case[key] for key in ORDER if key in case}


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_build_branch_cases", main))
