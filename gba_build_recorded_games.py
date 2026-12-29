#!/usr/bin/env python3
"""Make ``rom_free_csv_runtime/recorded_games.csv``: whole games with a player, played by the code of the local ROM.

    gba_build_recorded_games.py [NUMBER ...] [--output FOLDER] [--jobs N] [--blocks FILE]

It needs the ROM beside the repository and the package ``unicorn``.  Without numbers the games of ``CHOSEN`` are played; the
number of a game decides everything about it (``recipe``).  The console is switched on, the title appears, and from there the
main loop ``0x0807F444`` runs.  Where the ROM waits for a key (``0x080C6478`` and the few other places in ``Recorder``) a
player answers who picks by chance, so no picture is shown and no time passes.  The table holds what was asked and answered,
how many random numbers were drawn, the numbers and words that stood on the screens, and hashes;
``rom_free_csv_runtime/recorded_games_audit.py`` plays the same games.
"""
from __future__ import annotations

import argparse
import csv
import functools
import multiprocessing
import random
import re
import struct
from collections import Counter
from pathlib import Path
from typing import Any, Callable, NamedTuple

import gba_local_files
from gba_rom_machine import BASE, BLANK, CODE_END, REGISTERS, Machine, find_rom, ready, write_blocks
from rom_free_csv_runtime import recorded_games as table
from rom_free_csv_runtime.console_memory import KEPT
from rom_free_csv_runtime.recorded_games import SECTIONS, base36

NONE = 0xFFFF
SIGNATURE = b"SAN_AGB"

# addresses in the work memory
FORCES, FORCE_SIZE = 0x020194FC, 0x38
FLAGS, HUMAN, WORD_PHASE, SEED = 0x02013500, 0x0201351D, 0x020106A4, 0x020111BC
CITY, CITY_SIZE, SOLDIERS, OWNER, FORCE_NOW, CITY_NOW = 0x02018588, 0x5C, 0x16, 0x18, 0x0201069C, 0x020101B8
OFFICER_A, OFFICER_B, BATTLE, CITY_WORK, PACKET = 0x02013A88, 0x020159C8, 0x0200F450, 0x0200F3EC, 0x020220E8
LIST, LIST_PACKET = 0x0201C770, 0x0203FFE0
NEIGHBOURS = 0x0821C724 + 0x0C
PROFILES = 0x082095C0  # records of 0x24 bytes: +0x19 the birth, +0x1E the leadership, +0x21 the politics
CAPITAL = 10  # 洛陽
SAGES = 0x02013500 + 0x1EF + 5  # the cities of 管輅 and 普浄, who can give a longer life (0x080A5E70)

MENU, AMOUNT = 0x080C6478, 0x080B0FDC
# who calls 0x080C6478 for a special kind of question
KINDS = {
    0x080BC7CC: "cell", 0x080BCA4C: "target", 0x080AFDC0: "yesno", 0x080BF360: "icons", 0x080BFF08: "lines", 0x080AE62C: "list",
    0x080AEC0C: "columns", 0x080B87DC: "formation", 0x080B8BD4: "troops", 0x080BD250: "members", 0x080B9A40: "engines",
    0x0804B0F4: "browse", 0x0804C200: "system", 0x0805158C: "answer",
    0x080C3834: "rulers", 0x080C4694: "cities", 0x0801C450: "treasures", 0x0801B5DC: "areas",
}
# pictures that take time and draw no random number
PICTURES = (0x0803D228, 0x0803D2E8, 0x08036544, 0x0807F658, 0x080B19F4, 0x080BBF94, 0x0806CD60)
PICTURE_ENDS = (
    0x08051FB8, 0x08065B36, 0x080664D2, 0x08066D7C, 0x080678D6, 0x08068312, 0x08068798, 0x08068C6A, 0x08068F5E, 0x080691A2, 0x080692F0,
)
# what writes a text on the screen: the registers of its form and of its first values, the other values lie on the stack
WRITERS = {
    0x080B3B64: (2, (3,)), 0x080B3AF4: (3, ()), 0x080B3B38: (0, (1, 2, 3)), 0x080B3ACC: (1, (2, 3)),
    0x080B1A68: (3, ()), 0x08021C84: (3, ()), 0x08021C00: (3, ()), 0x08021B7C: (3, ()),
}
PLAIN_WRITERS = {0x080B2B84: 1, 0x080B19F4: 3}  # the register of a text without a form
SIGN = re.compile(rb"%(-?)(0?)(\d*)(?:\.(\d+))?l?([a-zA-Z%])")
PAGE = re.compile(rb"(\x1bC0)? *\d+/ *\d+")  # the page of a list, which the command line prints as a whole
LISTS = (0x0801C1E4, 0x080ADF14, 0x080C33C8, 0x080C41C0)  # they write it
PHASES = {0x4000: "turn", 0x5000: "own battle", 0x6000: "computer's battle", 0x7000: "month battle"}


class Ends(Exception):
    """The game is over, or long enough."""


# ---- a game by its number --------------------------------------------------------------------------------------------
class Start(NamedTuple):
    """What the player does at the title: a new game, or the saved one (``scenario`` is -1)."""

    seed: int
    scenario: int = -1
    rulers: tuple[int, ...] = ()
    options: tuple[int, int, int, int] = (1, 0, 1, 0)  # the cells of 0x08088C70: wars, mode, registered officers, level


class Drill(NamedTuple):
    """The day of a unit: the first of these things that the menus offer, else a way towards the enemy."""

    orders: tuple[int, ...] = ()  # rows of the unit's own menu 0x08032EF0
    tricks: tuple[int, ...] = ()  # rows of 計略, 0x08056E5C: 火計 落石 同士討ち 天候 風向き 混乱 連環 落雷 虚報
    strikes: tuple[int, ...] = ()  # rows of the menu over an enemy, 0x0802C85C
    truce: int = -1  # row of 停戦, 0x0805A528: 降伏勧告 開城 和議
    near: bool = True  # goes to the enemy
    out: bool = False  # his garrison comes out of the city, 0x08098880
    pits: bool = True  # else he lays brushwood, 0x08048C60
    side: int = -1  # only for the defender (0) or the attacker (1)
    since: int = 0  # only from this month on
    rest: bool = False  # his units stand still, he only ends his turns
    men: tuple[int, ...] = ()  # who takes the 15 seats when he is attacked, 0 for nobody
    few: int = 1  # his army takes only one of so many soldiers along
    stay: int = 1  # when he is attacked, only one of so many goes into the battle; but for 1 nobody helps him
    city: int = -1  # only in the battle for this city
    pile: int = -1  # about this cell he lays his brushwood
    bows: bool = False  # his units take crossbows when he is attacked
    close: bool = False  # his stratagems are for the nearest enemy


class Manner(NamedTuple):
    """How the player plays.  ``wants`` are rows of the command menu with a row of the menu behind it (None: any) and a weight."""

    wants: tuple[tuple[int, int | None, float], ...]
    visits: int = 14  # orders of a turn
    yes: float = 0.75
    fight: int = 60  # questions of a battle, then he only ends his turns
    leave: float = 0.1  # the B key
    sorts: float = 0.2  # SELECT in a list of officers
    border: bool = True  # he likes the cities at the border
    pages: float = 0.4
    clever: float = 0.0  # his favourite orders in a battle
    order: int = 0  # of the menu 0x08032EF0: 計略 退却 停戦 消火 寝返 修復 罵声 情報 委任 罠 出陣
    waits: bool = False  # in his castle, until the gate is broken
    storms: bool = False  # goes to the gate of the other and breaks it
    strike: int = -1  # of the menu at 0x0802C908: 通常 一斉 弩射 火矢 突撃 一騎 発石
    roams: bool = False  # without a city he moves every month
    drill: tuple[Drill, ...] = ()  # what every unit of his does on every day of a battle; the first one that fits


class Step(NamedTuple):
    """Something a ruler does from a month on, month after month until it is reached."""

    month: int  # counted from the start of the game
    ruler: int
    what: str  # "move", "search", "recruit", "appoint", "conscript", "war", "save", "end"
    city: int
    target: int = 0  # the other city, or the row of the office
    people: tuple[int, ...] = ()  # numbers of officers


class Order(NamedTuple):
    """A command of the menu 0x08019658 with its answers, once or in every month up to ``last``.

    An answer is ``o88`` an officer of a list, ``c26`` a city, ``r3`` a ruler, ``m2`` a row, ``y`` and ``n``, ``hi``, ``lo`` or ``=500`` a number,
    ``ok`` 決定 and ``B`` the key.  A question takes the next answer of its kind; without one the player answers by chance, and behind the last one he leaves.
    """

    month: int
    ruler: int
    city: int
    chapter: int
    row: int | None
    answers: tuple[str, ...] = ()
    last: int = -1


class Recipe(NamedTuple):
    number: int
    kind: str
    starts: tuple[Start, ...]
    player: int
    manner: Manner
    wishes: tuple[tuple[str, str], ...]  # what he wants from 機能, and in which phase
    months: int
    after: int = -1  # the game whose cartridge is in the console
    takeover: float = 0.0
    cities: int = 0  # he takes a ruler over when one has so many cities, and then this one
    reign: int = 8  # and for how many months
    ending: str = ""  # what he says after 終了: "title", "look on", or by chance
    plan: tuple[Step | Order, ...] = ()
    unites: int = -1  # the ruler who goes into every empty city
    gives: bool = False
    crown: bool = False
    heir: int = 0
    begins: int = 0
    people: str = ""  # the registered people of his cartridge, for ``new_game_audit.cartridge_of``
    says: tuple[tuple[int, int], ...] = ()


RULERS = (18, 16, 8, 10, 3, 3)  # of the scenarios
# the smallest set found that enters every function that any of 512 games entered, and 1558, where 0x0805FC84 is asked about the treasure 0x18
CHOSEN = (
    7, 101, 102, 139, 202, 208, 302, 304, 305, 314, 407, 440, 702, 704, 714, 731, 900, 1001, 1006, 1103, 1110, 1112, 1115, 1200, 1204,
    1213, 1300, 1302, 1303, 1313, 1322, 1337, 1342, 1424, 1432, 1448, 1464, 1474, 1502, 1513, 1558, 1600, 1613, 1622, 1629,
    1714, 1729, 1808, 1813, 1814, 1826, 1827, 1830, 1839, 1843, 1889, 1899, 71112, 251195, 321194,
    803,  # goes back to the title twice: there it begins another game, then it loads the saved one
    # one game or two for each row of TASKS
    1900, 11901, 1902, 1905, 31906, 1907, 1908, 1909, 41914, 61914, 11915, 1917, 21918, 11920, 1923, 1924, 221926, 1927,
    1928, 1929, 1930, 81934, 171934, 1935, 1936, 1937, 11938, 611939, 1940, 11941, 1942, 61943, 91944, 31945, 51945, 61946,
    11947, 21948, 1949, 161950, 261951, 111952, 11953, 41954, 1955, 21956, 21957, 1958, 1959, 1960, 271961, 21962, 31963,
    81964, 11965, 1966,
    8300807,  # besieges with deputies: the army editor writes who sits where and does not ask for the seats
)


ANYTHING = tuple((chapter, None, weight) for chapter, weight in ((0, 3.0), (1, 2.0), (2, 1.0), (3, 1.0), (4, 2.0), (5, 2.0), (6, 1.5), (7, 1.0), (8, 0.5), (9, 2.0)))
MANNERS = {
    "commander": Manner(((0, 2, 6.0), (0, 3, 1.0), (0, 4, 0.7), (0, 0, 0.7), (9, None, 3.0), (7, None, 0.3))),
    "steward": Manner(((2, None, 2.0), (0, 3, 1.0), (0, 4, 1.0), (0, 5, 1.0), (0, 6, 1.0), (0, 0, 1.0), (0, 1, 1.0), (1, None, 3.0), (3, None, 2.0), (8, None, 0.7), (9, None, 2.0)), border=False),
    "schemer": Manner(((4, None, 6.0), (0, 6, 1.0), (1, 1, 1.0), (0, 2, 0.5), (9, None, 1.5)), visits=20),
    "envoy": Manner(((5, None, 6.0), (0, 2, 0.4), (0, 0, 0.4), (1, None, 0.5), (9, None, 1.0)), visits=16),
    "lord": Manner(((6, 0, 1.0), (6, 1, 3.0), (6, 2, 3.0), (6, 4, 0.7), (6, 5, 0.5), (1, 2, 2.0), (0, 0, 1.0), (7, None, 1.0), (9, None, 2.0)), visits=20),
    "wanderer": Manner(((6, 3, 3.0), (0, 2, 0.7), (1, 1, 0.5), (9, None, 0.7)), visits=20, yes=0.9),
    "sleeper": Manner(((9, None, 1.0), (7, None, 0.2)), visits=2),
    "anything": Manner(ANYTHING, visits=20),
}
GENERAL = Manner(((0, 2, 1.0),), visits=5, yes=0.95)


SEATS = (0, 3, 6, 9, 12, 1, 4, 7, 10, 13, 2, 5, 8, 11, 14)  # of the five units with three officers each, the heads first
MANNERS_BEFORE = 8  # the kinds that start a new game
KINDS_OF_GAMES = (*MANNERS, "chain", "load", "looker-on", "loser", "winner", "historian", "tactician", "visitor", "follower", "besieger", "besieged", "artisan")
HERMIT = Manner((), visits=30, yes=1.0)
GUEST = Manner(((8, 1, 3.0), (8, 0, 1.0), (1, 2, 2.0), (1, 1, 0.5), (1, 0, 1.0)), visits=5, yes=0.9)
_XU_SHU = (Step(73, 1, "save", 22), Step(0, 0, "move", 20, 19, (133,)), Step(1, 0, "move", 19, 18, (133,)),
           Step(0, 1, "search", 22, 22, (88,)), Step(0, 1, "recruit", 22, 22, (88,)), Step(0, 1, "appoint", 22, 0, (88,)))
_COURT = (122, 144, 10, 160, 145, 18, 99, 127, 123)
# scenario, rulers, months, plan: the people and cities that the events 0x0807EFDC ask for
HISTORY = (
    (3, (0,), 7, (  # the emperor in 洛陽: 曹操 takes the seven empty cities beside his own and goes there with the seal
        *(Step(0, 0, "move", home, empty, (officer,)) for home, empty, officer in (
            (12, 13, 23), (12, 38, 24), (7, 16, 139), (8, 17, 12), (9, 19, 19), (21, 20, 39), (22, 24, 4))),
        Step(0, 0, "move", 23, 22, (98, 75, 26)), Step(1, 0, "move", 22, 21, (98, 75, 26)), Step(2, 0, "move", 21, 10, (98, 75, 26)),
        Step(0, 0, "appoint", 10, 1, (73, 84, 75, 26)))),
    (0, (6,), 5, (Step(0, 6, "move", 9, 18, (20, 22)),)),  # the league against 董卓
    (2, (0, 1), 80, _XU_SHU),  # 徐庶 and 諸葛亮
    (0, (3,), 31, (Step(24, 3, "save", 12), Step(0, 3, "move", 10, 11, _COURT), Step(1, 3, "move", 11, 12, _COURT), Step(16, 3, "conscript", 12))),  # 貂蝉
    (2, (1,), 80, _XU_SHU),
    (2, (0, 1), 80, _XU_SHU),  # twice, for this one hangs on many answers
)


# scenario, ruler, city, target, heads of the units: the attack comes back every month
CAMPAIGNS = (
    (3, 1, 25, 26, (83, 28, 115, 30, 3)),  # 諸葛亮 on the river
    (3, 2, 36, 26, (142, 214, 209, 108, 71)),
    (3, 1, 25, 36, (83, 115, 28, 30, 3)),
    (3, 0, 23, 25, (98, 75, 140, 26, 14)),
    (3, 1, 25, 28, (83, 28, 115, 30, 3)),
    (3, 6, 37, 12, (132, 5)),
    (3, 2, 35, 25, (69, 35, 86, 48, 67)),
    (3, 1, 25, 23, (83, 28, 115, 30, 3)),
    (4, 2, 26, 41, (61, 170, 32)),
    (0, 2, 4, 7, (8, 34, 21, 162, 89)),
    (0, 3, 10, 6, (122, 161, 100, 18, 10)),
    (3, 0, 26, 28, (130, 60, 62, 61, 114)),
)
SIEGES = (  # rulers with one city, who can flee nowhere
    (0, 2, 4, 5, (7, 8, 34, 21, 162)),
    (3, 0, 26, 27, (130, 60, 62, 61, 114)),
    (0, 6, 9, 19, (20, 22, 24, 84, 85)),
    (3, 2, 36, 28, (142, 71, 72, 108, 110)),
    (0, 2, 4, 7, (7, 8, 34, 21, 162)),
    (3, 0, 26, 28, (130, 60, 62, 61, 114)),
    (0, 3, 10, 6, (122, 161, 100, 18, 10)),
)
HISTORIES = (1322, 1302, 1303)  # their saves


class Task(NamedTuple):
    """A game for one rule that chance does not bring: who plays, for how many months, and what he does."""

    scenario: int
    rulers: tuple[int, ...]
    months: int
    plan: tuple[Step | Order, ...] = ()
    drill: tuple[Drill, ...] = ()
    options: tuple[int, int, int, int] = (1, 0, 1, 0)
    manner: Manner | None = None
    ending: str = ""
    people: str = ""
    after: int = -1  # the game whose save he loads
    says: tuple[tuple[int, int], ...] = ()  # his yes (0) or no (1) to the question of a function
    cities: int = 0  # behind 終了 he takes the ruler over who has so many cities
    unites: int = -1  # this ruler goes into every empty city; the other players take to the road (放浪) and stay on it
    gives: bool = False  # they stay instead until his envoys ask them to surrender (勧告), and he attacks whoever is weaker
    crown: bool = False  # he wants to be emperor (0x0807DE8C)
    heir: int = 0  # not before the officer with this profile is the ruler; the heirs before him are old men
    begins: int = 0  # before this month he only goes into empty cities and looks for those who can give him a longer life
    wishes: tuple[tuple[str, str], ...] = ()  # what he wants from 機能, and in which phase


_RIVER = (Drill(orders=(3, 0), tricks=(0, 6), strikes=(3, 0), out=True),)
_CASTLE = Drill(side=0, strikes=(0,))
_HANDED_OVER = Drill(side=1, orders=(8,))  # 委任: the computer moves the attacker's units
_SIEGE_TRAIN = (  # 長安 learns to build a catapult and takes it to 漢中
    Step(0, 0, "move", 11, 12, (68, 171)), Order(0, 0, 12, 2, None, ("c12", "m3", "hi", "m10", "o20", "m11", "o18", "m12")), Order(1, 0, 12, 2, None, ("c12", "m3", "hi", "m12")),
    Order(9, 0, 12, 0, 5, ("m4", "o20", "ok", "y"), 9), Step(22, 0, "war", 12, 37, (11, 140, 18, 166, 20)))


def _asks(ruler: int, city: int, first: int, last: int) -> tuple[Order, ...]:
    """Eight times a month for advice in a city."""
    return tuple(Order(first, ruler, city, 8, 0, ("n",), last) for _ in range(8))


def _sends(city: int, target: int, first: int, last: int, *words: str) -> Order:
    """A transport of a city's gold, food, soldiers and arms, month after month."""
    return Order(first, 0, city, 0, 1, (f"c{target}", *words, "y"), last)


_TO_THE_CAPITAL = (_sends(18, 10, 0, 1, "hi"), _sends(21, 10, 0, 1, "hi"))
_NOTHING = ("lo",) * 4
_NEWCOMERS = "officers=100 women=30 lots=41"  # four of them are after the heart of 孫権, half of them know 落雷
TASKS = {  # the last two digits of the number
    0: Task(3, (0, 1), 4, (Step(0, 0, "war", 23, 25, (98, 26, 42, 120, 140)),), (Drill(orders=(2,), truce=2, strikes=(0,)),)),  # 和議 between two players
    1: Task(2, (0, 5, 6), 24, _SIEGE_TRAIN, (_CASTLE, _HANDED_OVER)),  # the computer moves the catapult
    2: Task(3, (1, 2), 3, (Step(0, 1, "war", 25, 36, (83, 115, 28, 173, 202)),), _RIVER),  # the river
    5: Task(3, (0, 1), 4, (Step(0, 0, "war", 23, 25, (98, 26, 42, 120, 140)),), (Drill(orders=(9, 0), tricks=(0,), strikes=(3, 0), out=True),)),  # what is known of the traps
    6: Task(2, (0, 5, 6), 24, _SIEGE_TRAIN, (Drill(strikes=(6, 0)),)),  # catapults
    7: Task(3, (0,), 6, (Step(0, 0, "move", 23, 22, (26, 42, 75, 77, 99, 120, 140, 14, 198)), *(Order(3, 0, 22, 3, row, ("hi", "y")) for row in (1, 2, 3, 4)))),  # no gold for the stipends
    8: Task(3, (0, 1), 3, (Order(0, 1, 25, 4, 0, ("c23", "o127", "y")), Order(1, 0, 23, 6, 2, ("m1", "c23", "o127", "y")), Order(2, 0, 23, 6, 2, ("m1", "c23", "o127", "y")))),  # a mole is dismissed
    9: Task(5, (0,), 14, (Order(0, 0, 18, 0, 1, ("c10", "hi", "y"), 1), Order(0, 0, 21, 0, 1, ("c10", "hi", "y"), 1), Order(1, 0, 10, 8, 0, ("n",), 14))),  # advice in a great city
    14: Task(3, (1, 2), 8, (Order(0, 1, 25, 5, 0, ("r2", "o83", "n", "y", "m0")), Order(1, 1, 25, 5, 1, ("c28", "r2", "o83", "y", "m0", "=500", "y", "y", "m0"), 5),
                        Step(1, 1, "war", 25, 28, (83, 115, 28, 30, 202))), (_CASTLE, _HANDED_OVER)),  # a promise is paid
    15: Task(3, (0, 1), 7, (Step(0, 1, "war", 25, 23, (115, 28, 30, 3, 202)), Order(1, 1, 25, 5, 5, ("r0", "o83", "y", "m0", "=1000", "y", "y", "m0"), 6)),
         (Drill(side=0, orders=(8,), out=True), _HANDED_OVER)),  # a prisoner is given back
    17: Task(5, (1,), 12, (), (Drill(orders=(2,), truce=2, strikes=(0,)),)),  # 和議 offered to a computer
    18: Task(5, (0, 2), 9, (Step(0, 0, "move", 7, 5, (10,)), *(Order(0, 2, 32, 4, 2, ("c16", f"o{who}", "y"), 1) for who in (137, 84, 66)), Step(1, 0, "move", 16, 7, (67,)))),  # a turncoat behind a governor
    20: Task(3, (0,), 36, (Step(0, 0, "end", 23),), options=(0, 0, 0, 0), ending="look on", people=_NEWCOMERS),  # 落雷 of registered officers
    23: Task(3, (0, 1, 2), 12, (Step(0, 1, "war", 25, 23, (115, 28, 127, 36, 128, 30, 66, 18, 207)), Step(2, 2, "war", 35, 25, (69, 35, 86, 48, 67)), Step(3, 2, "war", 36, 25, (142, 214, 209, 108, 71))),
         (Drill(city=25, side=1, strikes=(0,)), Drill(rest=True))),  # a ruler dies while his men besiege another city
    24: Task(3, (0, 1), 3, (Step(0, 0, "war", 23, 25, (98, 26, 42, 120, 140)),),
         (Drill(side=0, strikes=(3,), out=True, pits=False, pile=54, bows=True, near=False), Drill(side=1))),  # the brushwood burns
    26: Task(3, (0, 1), 3, (Step(0, 0, "war", 23, 25, (42, 26, 120, 98, 140)),), (Drill(side=0, rest=True, out=True, few=2, men=(195, 165, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)), _HANDED_OVER)),  # a volunteer against the computer's challenge
    27: Task(-1, (), 3, (), after=1302, says=((0x0807C5A0, 1),)),  # no visit to 諸葛亮
    28: Task(-1, (), 5, (), after=1302, says=((0x0807C5A0, 0), (0x0807C6AC, 0), (0x0807C7AC, 1))),  # no third visit
    29: Task(-1, (), 5, (Step(1, 1, "end", 22),), after=1302, ending="look on"),  # 諸葛亮 comes to a 劉備 without a player
    30: Task(-1, (), 7, (Step(2, 3, "move", 12, 11, (127,)),), after=1303),  # the plan of 王允 comes to nothing
    34: Task(3, (0,), 200, (), options=(1, 0, 1, 1), manner=GENERAL, ending="look on", cities=42),  # the whole land for a ruler who is no emperor
    35: Task(4, (0, 1, 2), 24, (), options=(1, 0, 1, 0), unites=1),  # 劉備, the emperor, has the whole land
    36: Task(4, (0, 1, 2), 24, (), options=(1, 0, 1, 0), unites=0),  # 曹丕
    37: Task(5, (0, 1, 2), 24, (), options=(1, 0, 1, 0), unites=1),  # 劉禅
    38: Task(5, (0, 1, 2), 40, (), options=(1, 0, 1, 0), unites=2),  # 孫権
    39: Task(2, (0, 1, 2, 3, 4, 5, 6, 7), 40, (), options=(1, 0, 1, 0), unites=3),  # 袁紹
    40: Task(2, (0, 1, 2, 3, 4, 5, 6, 7), 40, (), options=(1, 0, 1, 0), unites=6),  # 張魯
    41: Task(2, (0, 1, 2, 3, 4, 5, 6, 7), 24, (), options=(1, 0, 1, 0), unites=1),  # 劉備 before the last emperor of 漢 is dead
    42: Task(4, (0, 1, 2), 40, (), options=(1, 0, 1, 0), unites=2),  # 孫権, who was no emperor in 221
    43: Task(5, (0,), 10, (*(_sends(city, 10, 0, 6, "hi") for city in (18, 21, 11)), Order(0, 0, 18, 0, 0, ("c10", "o1", "o2", "o32", "o42", "o79", "ok", *_NOTHING, "lo", "lo", "y")),
                       Order(1, 0, 10, 2, None, ("c10", "m0", "=1500", "m1", "=8000", "m2", "=1500", "m3", "=1500", "m4", "o1", "m5", "o2", "m6", "o32", "m7", "o40", "m8", "o42", "m9", "o79", "m10", "o51", "m11", "o144", "m12", "B")),
                       Order(2, 0, 10, 2, None, ("c10", "m0", "=1200", "m1", "=2400", "m2", "=1200", "m3", "=1200", "m12", "B"), 10),
                       *(_sends(10, city, 7, 10, "hi", "hi") for city in (18, 9)), *_asks(0, 10, 5, 10))),  # advice in a city that has given everything away
    44: Task(5, (0,), 13, (*_TO_THE_CAPITAL, *(_sends(city, 10, 8, 8, "lo", "lo", "hi", *_NOTHING) for city in (22, 9)),
                       Order(7, 0, 18, 0, 0, ("c10", "o1", "o2", "o32", "ok", *_NOTHING, "lo", "lo", "y"), 7), *_asks(0, 10, 9, 13))),  # advice in a city full of officers
    45: Task(5, (0,), 13, (*_TO_THE_CAPITAL, _sends(10, 18, 8, 8, "lo", "hi", *_NOTHING), *_asks(0, 10, 9, 13))),  # advice in a city without food
    46: Task(5, (0,), 13, (*_TO_THE_CAPITAL, Order(8, 0, 10, 0, 3, ("=30", "y"), 8), *_asks(0, 10, 8, 13))),  # advice in a city with new soldiers
    47: Task(3, (0, 1), 6, (*(Order(0, 1, 25, 4, 0, (f"c{city}", f"o{who}", "y"), 1) for city, who in ((22, 127), (26, 66), (22, 18), (26, 36))),
                        *(Order(1, 0, city, 8, 1, ("y", "y"), 6) for city in (22, 26, 22, 26)))),  # what a sage says of a mole
    48: Task(5, (0,), 8, tuple(Order(0, 0, city, 8, 1, ("y", f"o{who}", "y"), 8) for city, who in ((2, 138), (20, 34), (23, 129), (24, 102)))),  # what a sage says of an old man
    49: Task(0, (1, 3), 12, (*(Order(0, 3, city, 0, 1, ("c10", "hi", "hi", *_NOTHING, "lo", "y"), 6) for city in (12, 11)), Order(0, 3, 10, 0, 1, ("c12", "lo", "lo", "=100", *_NOTHING, "y"), 0),
                          Order(1, 3, 10, 2, None, ("c10", "m0", "=800", "m1", "=6000", "m2", "=1600", "m3", "=800", "m4", "o144", "m5", "o64", "m6", "o161", "m7", "o139", "m8", "o10", "m9", "o99", "m10", "o145", "m11", "o123", "m12", "B")),
                          Order(2, 3, 10, 2, None, ("c10", "m0", "=800", "m1", "=2000", "m2", "=1600", "m3", "=800", "m12", "B"), 12),
                          *(Order(first, 3, 10, 1, 3, ("hi", "y"), last) for first, last in ((1, 8), (1, 8), (1, 8), (10, 12))),
                          Order(0, 1, 21, 0, 3, ("hi", "y"), 12), Order(4, 1, 21, 3, 0, ("hi", "y"), 12), Order(8, 3, 10, 0, 1, ("c11", "o122", "lo", "lo", "=150", *_NOTHING, "y"), 8),
                          *(Order(9, 3, 10, 0, 0, ("c11", *(f"o{who}" for who in people), "ok", *_NOTHING, "lo", "lo", "y"), 9) for people in ((99, 100, 127, 18, 123, 160), (145, 10, 64, 161, 139, 122))),
                          *_asks(3, 10, 9, 12))),  # advice in a well built city between two enemies
    50: Task(5, (0, 1, 2), 12, (), manner=Manner((), visits=30, yes=1.0)),  # the council of January sends an army from one of several cities
    51: Task(0, (0, 2), 12, (), manner=Manner(((6, 3, 3.0),), visits=20, yes=1.0, leave=0.0, roams=True)),  # the chief of the bandits
    52: Task(3, (0, 1), 5, (Step(0, 1, "war", 25, 23, (115, 28, 30, 3, 202)),), (Drill(side=0, orders=(5,), near=False, men=(98, 0, 0, 75, 0, 0, 140, 0, 0, 14, 0, 0, 26, 0, 0)), Drill(side=1, rest=True)),
         manner=Manner((), storms=True, waits=True)),  # the besieged mend their gate until one of them learns a stratagem
    53: Task(0, (0, 2), 3, (), manner=Manner(((6, 3, 3.0),), visits=20, yes=1.0, leave=0.0, roams=True), wishes=(("save", "roving"),)),  # 機能 on the road
    54: Task(5, (0, 1, 2), 24, (Step(0, 0, "move", 18, 10, (40,)), Order(0, 0, 10, 0, 5, ("m3", "o144", "ok", "y")), Order(0, 0, 18, 2, None, ("c18", "m3", "=2500", "m10", "o1", "m11", "o2", "m12")),
                                 Order(9, 0, 18, 0, 5, ("m4", "o53", "ok", "y"), 11), Order(13, 0, 10, 5, 0, ("r1", "o40", "y", "m7", "hi", "y", "y"), 15),
                                 Order(22, 0, 18, 5, 0, ("r2", "o55", "y", "m6", "hi", "y", "y"), 24))),  # engines as gifts
    55: Task(3, (0,), 4, tuple(Order(first, 0, 23, 1, 1, (f"c{city}", f"o{who}", "y", "o98", "n", f"m{row}", "y"), first) for row, (first, city, who) in enumerate(
        ((0, 25, 83), (1, 25, 115), (2, 25, 28), (3, 25, 30))))),  # the ruler himself asks, in the four tones
    56: Task(3, (0, 1), 2, (Step(0, 0, "war", 23, 25, (98, 26, 75, 140, 14)),),
             (Drill(side=0, orders=(8,), out=True, men=(83, 0, 0, 28, 0, 0, 115, 0, 0, 202, 0, 0, 127, 0, 0)), Drill(side=1, orders=(0,), tricks=(5, 0, 2), strikes=(0,), close=True))),  # 混乱, 同討 and fire
    57: Task(3, (0, 1), 2, (Step(0, 0, "war", 23, 25, (98, 26, 42, 120, 140)),),
             (Drill(side=0, orders=(0,), tricks=(1,), strikes=(2,), near=False, bows=True, men=(28, 0, 0, 36, 0, 0, 115, 0, 0, 127, 0, 0, 128, 0, 0)), Drill(side=1, strikes=(0,)))),  # stones and arrows from the wall
    58: Task(3, (1, 2), 3, (Step(0, 1, "war", 25, 36, (83, 115, 28, 173, 202)),), (Drill(side=0, orders=(8,), out=True), Drill(side=1, orders=(3, 0), tricks=(0,), strikes=(3, 0), close=True))),  # the computer's units burn on the river
    59: Task(1, (1, 6), 2, (Step(0, 1, "war", 21, 10, (46, 6, 114, 176, 4)),),
             (Drill(side=0, orders=(8,), stay=2, men=(131, 0, 0, 80, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)), Drill(side=1, strikes=(0,)))),  # who stayed in the city comes to the wall
    60: Task(1, (1, 6), 3, (Order(0, 6, 10, 0, 1, ("c11", "lo", "lo", "=170", *_NOTHING, "y"), 0), Step(1, 1, "war", 21, 10, (46, 6, 114, 176, 4))),
             (Drill(side=0, orders=(8,), stay=0, men=(131, 0, 0, 80, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)), Drill(side=1, strikes=(0,)))),  # the officers without a unit leave the city
    61: Task(3, (0, 1), 2, (Step(0, 0, "war", 23, 25, (98, 26, 75, 140, 14)),),
             (Drill(side=0, orders=(8,), out=True, men=(202, 0, 0, 28, 0, 0, 115, 0, 0, 127, 0, 0, 83, 0, 0)), Drill(side=1, orders=(0,), tricks=(0, 5), strikes=(0,), close=True))),  # the computer calls the rain
    62: Task(3, (1, 2), 10, (Step(0, 2, "search", 36, 36, (346,)), Step(0, 2, "recruit", 36, 36, (346,)), Step(7, 2, "war", 36, 25, (346, 142, 214))), (Drill(side=0, orders=(8,), out=True), Drill(side=1, orders=(0,), tricks=(7, 3), strikes=(0,))),
             options=(1, 0, 0, 0), people=_NEWCOMERS),  # a thunderstorm and 落雷
    63: Task(1, (0, 2, 3, 5, 6, 7, 9, 11), 100, unites=9, gives=True),  # 呂布 has the whole land
    64: Task(1, (0, 1, 2, 3, 5, 6, 7, 11), 100, (*(Order(0, 6, city, 6, 2, ("m1", f"c{city}", f"o{who}", "y")) for city, who in ((10, 21), (10, 80), (11, 82), (11, 167))),
                                                 Step(0, 6, "move", 10, 11, (27, 28, 95, 96, 98, 99, 131, 141, 168, 181, 190)),
                                                 ), manner=HERMIT._replace(visits=4), unites=1, gives=True, crown=True),  # 袁術 with the emperor
    65: Task(2, (0, 1, 2, 3, 4, 5, 6, 7), 440, unites=1, gives=True, begins=386),  # 劉備 after the end of the 漢
    66: Task(5, (0, 1, 2), 440, unites=0, gives=True, heir=185),  # 司馬炎 with the emperor
}


def recipe(number: int) -> Recipe:
    """The game of a number.  The hundreds say what kind of game it is, the rest is chance."""
    rnd = random.Random(f"game {number}")
    kind = KINDS_OF_GAMES[number // 100 % 100]
    manner = MANNERS.get(kind) or MANNERS[{"loser": "sleeper", "winner": "sleeper"}.get(kind) or rnd.choice(("commander", "commander", "steward", "schemer", "envoy", "lord", "anything"))]
    manner = manner._replace(fight=rnd.choice((20, 60, 150)), sorts=rnd.choice((0.0, 0.2, 0.5)), yes=rnd.choice((0.7, 0.8, 0.9)))
    people = 1 if kind in ("sleeper", "wanderer", "looker-on", "loser", "winner") else rnd.choice((1, 1, 1, 2, 2, 3))

    def new_game() -> Start:
        scenario = rnd.randrange(6)
        rulers = tuple(sorted(rnd.sample(range(RULERS[scenario]), min(people, RULERS[scenario]))))
        return Start(rnd.getrandbits(32), scenario, rulers, (rnd.choice((0, 1, 1)), rnd.randrange(2), rnd.randrange(2), rnd.randrange(2)))

    def where() -> str:
        return rnd.choice(("turn", "turn", "own battle", "own battle", "month battle", "anywhere"))

    starts, wishes = [new_game()], []
    for _save in range(rnd.choice((0, 1, 1, 2))):
        wishes.append(("save", where()))
    if wishes and rnd.random() < 0.6:
        wishes.append(("load", where()))
    for what, chance in (("wait", 0.15), ("war", 0.2)):
        if rnd.random() < chance:
            wishes.insert(rnd.randint(0, len(wishes)), (what, "turn"))
    game = Recipe(number, kind, tuple(starts), rnd.getrandbits(32), manner, tuple(wishes), rnd.choice((2, 3, 4, 6)))
    end = ("end", "turn")
    if kind == "chain":  # 終了, and from the title another game or the saved one
        wishes = [("save", where()), end, *([("save", where())] if rnd.random() < 0.5 else []), end]
        starts += [Start(rnd.getrandbits(32)) if rnd.random() < 0.6 else new_game() for _more in range(2)]
        return game._replace(starts=tuple(starts), wishes=tuple(wishes), months=5, ending="title")
    if kind == "load":  # the console is switched on with the cartridge of another game
        saved = [other for other in range(100 * MANNERS_BEFORE) if other % 100 < 20 and any(what == "save" for what, _where in recipe(other).wishes)]
        return game._replace(starts=(Start(rnd.getrandbits(32)),), after=rnd.choice(saved), months=rnd.choice((2, 3)))
    if kind == "looker-on":
        return game._replace(wishes=(end, *(wishes if rnd.random() < 0.5 else ()), *([end] if rnd.random() < 0.4 else [])), months=12, ending="look on", takeover=rnd.choice((0.01, 0.04)))
    if kind == "loser":
        weak = manner._replace(wants=((9, None, 1.0),), visits=1, fight=20, yes=0.3)
        return game._replace(starts=(starts[0]._replace(options=(1, rnd.randrange(2), 1, 1)),), manner=weak, wishes=(), months=80)
    if kind == "historian":  # the same histories again and again, with other seeds and other answers
        scenario, rulers, months, plan = HISTORY[number % 100 % len(HISTORY)]
        begins = starts[0]._replace(scenario=scenario, rulers=rulers, options=(1, 0, 0, 0))
        return game._replace(starts=(begins,), manner=HERMIT._replace(yes=rnd.choice((1.0, 1.0, 0.75, 0.5)), fight=1 if months > 70 else 60), wishes=(), months=months, plan=plan)
    if kind in ("tactician", "besieger"):  # the rulers with the great strategists, or with many soldiers beside a ruler with one city
        campaigns = CAMPAIGNS if kind == "tactician" else SIEGES
        scenario, ruler, city, target, people = campaigns[number % 100 % len(campaigns)]
        begins, attack = starts[0]._replace(scenario=scenario, rulers=(ruler,)), Step(0, ruler, "war", city, target, people)
        return game._replace(starts=(begins,), manner=HERMIT._replace(yes=0.8, fight=rnd.choice((3, 40, 100, 200)), clever=0.6, **(
            {} if kind == "tactician" else {"order": rnd.choice((0, 2, 2, 3, 9)), "strike": rnd.choice((3, 5, 4))})), wishes=(), months=4, plan=(attack,))
    if kind == "besieged":  # his army is away when the neighbour comes, or he is the one before the gate
        manner = HERMIT._replace(yes=rnd.choice((0.5, 0.8)), fight=rnd.choice((0, 0, 0, 40)), clever=0.6, order=rnd.choice((2, 2, 3, 3, 9)))
        if manner.fight or rnd.random() < 0.3:
            manner = manner._replace(waits=not manner.fight)
            return game._replace(starts=(starts[0]._replace(scenario=4, rulers=(2,)),), manner=manner, wishes=(), months=10, plan=(Step(0, 2, "war", 26, 41, (61, 170, 32)),))
        manner = manner._replace(waits=True, storms=True)
        if rnd.random() < 0.6:
            scenario, ruler, city, target, people = rnd.choice(SIEGES)
            return game._replace(starts=(starts[0]._replace(scenario=scenario, rulers=(ruler,)),), manner=manner, wishes=(), months=5, plan=(Step(0, ruler, "war", city, target, people),))
        attack = Step(0, 0, "war", *rnd.choice(((23, 25, (98, 75, 140, 26, 14)), (26, 28, (130, 60, 62, 61, 114)))))
        return game._replace(starts=(starts[0]._replace(scenario=3, rulers=(0, 1)),), manner=manner, wishes=(), months=5, plan=(attack,))
    if kind == "artisan":
        task = TASKS[number % 100]
        manner = (task.manner or HERMIT)._replace(yes=1.0, fight=100, drill=task.drill)
        begins = Start(rnd.getrandbits(32)) if task.after >= 0 else starts[0]._replace(scenario=task.scenario, rulers=task.rulers, options=task.options)
        return game._replace(starts=(begins,), manner=manner, wishes=(end,) if task.cities else task.wishes, months=task.months, plan=task.plan, ending=task.ending, people=task.people, after=task.after, says=task.says,
                             takeover=float(task.cities > 0), cities=task.cities, reign=40, unites=task.unites, gives=task.gives, crown=task.crown, heir=task.heir, begins=task.begins)
    if kind == "visitor":  # a ruler with one city, where the visitors of the month then are
        scenario, ruler = rnd.choice(((2, 1), (0, 5), (0, 0), (1, 1)))
        return game._replace(starts=(starts[0]._replace(scenario=scenario, rulers=(ruler,)),), manner=GUEST._replace(yes=rnd.choice((0.8, 1.0))), wishes=(), months=30)
    if kind == "follower":
        after = HISTORIES[number % 100 % len(HISTORIES)]
        return game._replace(starts=(Start(rnd.getrandbits(32)),), after=after, manner=HERMIT._replace(yes=rnd.choice((0.2, 0.4, 0.6)), fight=1), wishes=(), months=7)
    if kind == "winner":
        begins = starts[0]._replace(scenario=rnd.choice((3, 4, 5)), rulers=(0,), options=(1, 1, 1, 1))  # there one ruler wins soonest
        return game._replace(starts=(begins,), manner=GENERAL, wishes=(end,), months=150, ending="look on", takeover=1.0, cities=rnd.choice((40, 41, 42)))
    return game


# ---- the player ------------------------------------------------------------------------------------------------------
class Player:
    """Answers the questions by chance, in the manner of the recipe."""

    def __init__(self, machine: Machine, game: Recipe) -> None:
        self.vm, self.game, self.manner = machine, game, game.manner
        self.rnd = random.Random(game.player)
        self.fighting, self.count, self.visits, self.when, self.row = False, 0, 0, None, None
        self.editing, self.edited, self.listed = 0, "", 0
        self.turned: list[int] = []  # the units whose arms he changed
        self.led, self.struck = set(), False  # the units that had an order this day; whether the gate was struck
        self.wishes, self.age, self.pressed, self.asks = list(game.wishes), 0, None, 0
        self.plan, self.doing, self.months, self.tries = list(game.plan), None, 0, 0
        self.sent: dict[Step | Order, int] = {}  # the month of the last attack, of the save or of the order
        self.words: list[str] = []  # the answers of the order that are still to be given
        self.day: set[str] = set()  # what the unit has tried since it was chosen
        self.wanted, self.refused = b"", set()  # the cells that did not do for this question
        self.aimed = (NONE, 0)  # whose stratagem looks for a target, and which question that is
        self.refuses: Step | None = None  # the move for which he has named the city
        self.gone: dict[int, int] = {}  # the month in which an officer was sent away, and 1000 + city: in which somebody went there

    @property
    def drill(self) -> Drill | None:
        side = int(self.fighting and self.vm.u8(BATTLE + 2) > 2)
        city = self.vm.u8(BATTLE + 7) if self.fighting else -1
        return next((drill for drill in self.manner.drill if drill.since <= self.months and drill.side in (-1, side) and drill.city in (-1, city)), None)

    # -- what he sees --
    def owner(self, city: int) -> int:
        return self.vm.u8(CITY + city * CITY_SIZE + OWNER)

    def border(self, city: int) -> bool:
        around = self.vm.read(NEIGHBOURS + city * 0x20, 6).split(b"\xFF")[0]
        return any(self.owner(near) not in (self.vm.u8(FORCE_NOW), 0xFF) for near in around)

    def units(self) -> dict[int, list[int]]:
        """The officers on the field and their cells."""
        found: dict[int, list[int]] = {}
        for cell, officer in enumerate(struct.unpack("<220H", self.vm.read(BATTLE + 0x16, 440))):
            if officer != NONE:
                found.setdefault(officer, []).append(cell)
        return found

    def ready(self) -> list[int]:
        """The units of the side that moves which may still act."""
        found, officer = [], self.vm.u16(CITY_WORK + 2 * self.vm.u8(BATTLE + 2))
        while officer != NONE and officer not in found and 1 <= officer <= 400:
            found.append(officer)
            officer = self.vm.u16(OFFICER_B + (officer - 1) * 0x1C + 0x0C)
        return [officer for officer in found if self.vm.u8(OFFICER_B + (officer - 1) * 0x1C + 0x15)]

    def phase(self) -> str:
        return PHASES.get(self.vm.u32(WORD_PHASE) & 0x7000, "")

    def saved(self) -> bool:
        return self.vm.chip[0xAFF8:0xAFFF] == SIGNATURE

    # -- 機能 --
    def presses(self, phase: str) -> bool:
        """START, for the first of his wishes; ``pressed`` is then the row he wants."""
        if not self.wishes or phase not in ("turn", "roving") and self.wishes[0][0] not in ("save", "load"):
            return False
        what, where = self.wishes[0]
        self.age += 1
        patience = {"computer's battle": 700, "month battle": 700, "own battle": 300, "roving": 200}.get(where, 60)
        if where not in (phase, "anywhere") and self.age <= patience:
            return False
        if not self.game.cities and not self.plan and self.rnd.random() > {"turn": 0.12, "roving": 0.5, "computer's battle": 0.3}.get(phase, 0.2):
            return False
        self.pressed = what
        return True

    def granted(self) -> None:
        self.wishes.pop(0)
        self.age = 0

    def system(self) -> int:
        """The rows セーブ ロード ウェイト 戦争 終了."""
        what, self.pressed = self.pressed, None
        if what is None or self.rnd.random() < 0.06:
            return NONE
        if what in ("wait", "war") or what == "load" and not self.saved():  # no yes or no comes
            self.granted()
        return ("save", "load", "wait", "war", "end").index(what)

    def agrees(self, what: str, callers: list[int]) -> int:
        """The yes or no of セーブ, ロード and 終了; 0 is yes."""
        if 0x08089CCE in callers:
            return 0  # at the title
        if what == "end" and 0x08075028 not in callers:  # the second question
            if not self.game.ending:
                return self.rnd.choice((0, 1))
            nobody = 0x080750B0 in callers  # there yes is the title, at 0x0807505C no
            return int(nobody == (self.game.ending == "look on"))
        self.asks += 1
        if self.rnd.random() > 0.85 and self.asks < 40:
            return 1
        if self.wishes and self.wishes[0][0] == what:
            self.granted()
        return 0

    def rulers(self) -> dict[int, int]:
        """The rulers with cities, and how many they have."""
        found: dict[int, int] = {}
        for city in range(43):
            owner = self.owner(city)
            if owner != 0xFF:
                found[owner] = found.get(owner, 0) + 1
        return found

    def takes_over(self) -> bool:
        cities = self.rulers()
        first = max(cities, key=lambda ruler: cities[ruler])
        return self.rnd.random() < self.game.takeover and (not self.game.cities or cities[first] >= self.game.cities and self.fronts(first) != [])

    def fronts(self, ruler: int) -> list[int]:
        """His cities with more than twice the soldiers of a hostile neighbour, the greatest army first."""
        def soldiers(city: int) -> int:
            return self.vm.u16(CITY + city * CITY_SIZE + SOLDIERS)

        def beside(city: int) -> list[int]:
            return [near for near in self.vm.read(NEIGHBOURS + city * 0x20, 6).split(b"\xFF")[0] if self.owner(near) not in (ruler, 0xFF)]

        found = [city for city in range(43) if self.owner(city) == ruler and any(soldiers(city) > 2 * soldiers(near) for near in beside(city))]
        return sorted(found, key=lambda city: -soldiers(city))

    # -- the plan --
    def reached(self, step: Step) -> bool:
        def half(officer: int, at: int) -> int:
            return self.vm.u16(OFFICER_A + (officer - 1) * 0x14 + at)

        ruler, city = self.vm.u8(FORCE_NOW), CITY + step.city * CITY_SIZE
        if isinstance(step, Order):
            return step in self.sent and (self.sent[step] == self.months or self.months > step.last)
        if step.what in ("save", "end"):
            return step in self.sent
        if step.what == "war":
            if self.drill and self.vm.u16(CITY + step.target * CITY_SIZE + 0x56) & 0x0300:
                return True  # the battle goes on
            return self.sent.get(step) == self.months or self.owner(step.city) != ruler or self.owner(step.target) in (ruler, 0xFF)
        if step.what == "move":
            return not any(half(officer, 8) >> 8 == step.city and half(officer, 10) & 0xFF == ruler for officer in step.people)
        if step.what == "search":
            return half(step.people[0], 0x10) & 15 != 6
        if step.what == "recruit":
            return half(step.people[0], 10) & 0xFF == ruler
        if step.what == "appoint":
            return self.vm.u16(city + (0x0C, 0x0E)[step.target]) != NONE
        return self.vm.u8(city + 0x1E) <= 10  # the loyalty of the people

    def planned(self) -> int:
        """The next command for the plan; the rest when nothing is left for this month."""
        ruler = self.vm.u8(FORCE_NOW)
        self.doing = None
        for step in self.plan:
            if step.ruler != ruler or step.month > self.months or self.owner(step.city) != ruler or self.reached(step):
                continue
            if isinstance(step, Order):
                if self.vm.u8(CITY_NOW) != step.city:
                    self.doing = step
                    return 9
                self.sent[step], self.doing, self.words, self.row = self.months, step, list(step.answers), step.row
                return step.chapter
            self.tries += 1
            if self.tries > self.manner.visits:
                break
            self.doing = step
            if step.what in ("save", "end"):  # START comes with the next question for a command
                self.sent[step] = self.months
                self.wishes.append((step.what, "turn"))
                return 9
            if self.vm.u8(CITY_NOW) != step.city:
                return 9
            if step.what == "war":
                self.sent[step] = self.months
            chapter, self.row = {"war": (0, 2), "move": (0, 0), "search": (1, 0), "recruit": (1, 1), "appoint": (6, 1), "conscript": (0, 3)}[step.what]
            return chapter
        return NONE

    def unites(self) -> int:
        """The next command of the ruler who wants the whole land, or of one who leaves it to him."""
        ruler, self.doing = self.vm.u8(FORCE_NOW), None
        if ruler != self.game.unites:
            if self.game.gives:
                return self.planned()
            if self.tries:
                return NONE
            self.tries, self.words, self.row = 1, ["y"], 3
            self.doing = Order(0, ruler, self.vm.u8(CITY_NOW), 6, 3, ("y",))
            return 6
        if self.plan and (chapter := self.planned()) != NONE:
            return chapter
        if (chapter := self.waits(ruler)) is not None:
            return chapter
        works = self.game.gives and self.months >= self.game.begins
        self.doing = move = works and (self.hires(ruler) or self.crowns(ruler) or self.asks_for(ruler)) or self.walks(ruler) or works and self.conquers(ruler) or None
        if move is None or self.visits > 400:
            return NONE
        if self.vm.u8(CITY_NOW) != move.city:
            return 9
        self.gone |= dict.fromkeys((*move.people, {"surrender": 2000, "war": 3000, "conscript": 4000, "appoint": 5000}.get(move.what, 1000) + move.target), self.months)
        chapter, self.row = {"recruit": (1, 1), "surrender": (5, 3), "war": (0, 2), "conscript": (0, 3), "appoint": (6, 1), "move": (0, 0), "march": (0, 0)}[move.what]
        return chapter

    def way_to(self, ruler: int, goals: list[int]) -> dict[int, int]:
        """The next city on the way through his own land to the nearest goal, for every city that has such a way."""
        way, edge = dict(zip(goals, goals)), list(goals)
        for city in edge:
            for near in self.vm.read(NEIGHBOURS + city * 0x20, 6).split(b"\xFF")[0]:
                if self.owner(near) == ruler and near not in way:
                    way[near] = city
                    edge.append(near)
        return way

    def waits(self, ruler: int) -> int | None:
        """What he does as long as he waits for his month or for the heir; None when nothing holds him back."""
        head = self.vm.u16(FORCES + ruler * FORCE_SIZE)
        raw = self.vm.read(OFFICER_A + (head - 1) * 0x14, 0x14)
        sages = [city for city in self.vm.read(SAGES, 2) if self.owner(city) == ruler]
        if self.months < self.game.begins and raw[0x10] >> 4 & 7 < 7 and sages and self.owner(raw[9]) == ruler and self.gone.get(head) != self.months:
            if self.vm.u8(CITY_NOW) != raw[9]:
                self.doing = Step(0, ruler, "visit", raw[9], raw[9])
                return 9
            self.gone[head] = self.months
            if raw[9] in sages:
                self.doing, self.words, self.row = Order(0, ruler, raw[9], 8, 1, ("y", f"o{head}")), ["y", f"o{head}"], 1
                return 8
            if raw[9] in (way := self.way_to(ruler, sages)):
                self.doing, self.row = Step(0, ruler, "move", raw[9], way[raw[9]], (head,)), 0
                return 0
        rests = self.months < self.game.begins and self.visits > 30
        return NONE if rests or self.game.heir not in (0, int.from_bytes(raw[0x12:0x14], "little")) else None

    def own(self, ruler: int) -> dict[int, list[int]]:
        """His cities with the officers who have done nothing in this month, the best leaders first, without himself."""
        here: dict[int, list[int]] = {city: [] for city in range(43) if self.owner(city) == ruler}
        for officer in range(1, 401):
            raw = self.vm.read(OFFICER_A + (officer - 1) * 0x14, 0x14)
            if raw[0x0A] == ruler and 1 <= raw[0x10] & 15 <= 4 and raw[9] in here and self.gone.get(officer) != self.months:
                here[raw[9]].append(officer)
        return {city: sorted(people, key=lambda officer: -self.vm.u8(PROFILES + self.vm.u16(OFFICER_A + (officer - 1) * 0x14 + 0x12) * 0x24 + 0x1E)) for city, people in here.items()}

    def hires(self, ruler: int) -> Step | None:
        """As long as nobody can speak for him he goes himself to a free officer who can, in one of his cities, and asks him to join."""
        head, found = self.vm.u16(FORCES + ruler * FORCE_SIZE), []
        for officer in range(1, 401):
            raw = self.vm.read(OFFICER_A + (officer - 1) * 0x14, 0x14)
            if raw[0x0A] == ruler and raw[0x10] & 15 <= 4 and raw[0x0C] & 1 and raw[9] < 43:
                return None
            if raw[0x10] & 15 == 5 and raw[0x0C] & 1 and self.owner(raw[9]) == ruler:
                found.append((officer, raw[9]))
        here = self.vm.u8(OFFICER_A + (head - 1) * 0x14 + 9)
        if self.gone.get(head) == self.months or self.owner(here) != ruler:
            return None
        for officer, city in found:
            if city == here:
                self.gone[head] = self.months
                return Step(0, ruler, "recruit", here, here, (officer,))
        for _officer, city in found:
            if city in self.vm.read(NEIGHBOURS + here * 0x20, 6).split(b"\xFF")[0]:
                return Step(0, ruler, "move", here, city, (head,))
        return None

    def crowns(self, ruler: int) -> Step | None:
        """With the seal (item 23) and half of the land he goes to 洛陽 and has a 侍中 there, politics above 84: 0x0807DDE4 asks for both."""
        vm, head = self.vm, self.vm.u16(FORCES + ruler * FORCE_SIZE)
        raw = vm.read(OFFICER_A + (head - 1) * 0x14, 0x14)
        if not self.game.crown or not raw[6] & 0x80 or raw[0x0F] & 0x10 or self.owner(CAPITAL) != ruler or self.owner(raw[9]) != ruler or len(self.own(ruler)) < 22:
            return None
        way = self.way_to(ruler, [CAPITAL])
        if raw[9] != CAPITAL and raw[9] in way and self.gone.get(head) != self.months:
            return Step(0, ruler, "move", raw[9], way[raw[9]], (head,))
        if vm.u16(CITY + CAPITAL * CITY_SIZE + 0x0E) != NONE:
            return None
        wise = {city: [officer for officer in people if vm.u8(PROFILES + vm.u16(OFFICER_A + (officer - 1) * 0x14 + 0x12) * 0x24 + 0x21) > 84] for city, people in self.own(ruler).items()}
        if wise[CAPITAL]:
            return Step(0, ruler, "appoint", CAPITAL, 1) if self.gone.get(5001) != self.months else None
        return next((Step(0, ruler, "move", city, way[city], (people[0],)) for city, people in wise.items() if people and city in way), None)

    def asks_for(self, ruler: int) -> Step | None:
        """An officer who can speak for him (bit 0 of the skills) goes to a player who still has cities, or to a ruler who must give in (0x080A095C)."""
        others = [other for other in self.rulers() if other != ruler and self.gone.get(2000 + other) != self.months and (self.vm.u8(HUMAN + other) or self.beaten(ruler, other))]
        for city, people in self.own(ruler).items():
            for officer in people:
                if others and self.vm.u8(OFFICER_A + (officer - 1) * 0x14 + 0x0C) & 1:
                    return Step(0, ruler, "surrender", city, others[0], (officer,))
        return None

    def beaten(self, ruler: int, other: int) -> bool:
        """He has one city between those of the ruler, none of the neighbours is empty, and he has a twentieth of the strength."""
        vm, cities = self.vm, [city for city in range(43) if self.owner(city) == other]
        near = vm.read(NEIGHBOURS + cities[0] * 0x20, 6).split(b"\xFF")[0]
        weight, his = (vm.u16(FORCES + one * FORCE_SIZE + 0x0C) for one in (ruler, other))
        around = sum(vm.u16(CITY + city * CITY_SIZE + SOLDIERS) + 100 for city in near if self.owner(city) == ruler)
        return len(cities) == 1 and all(self.owner(city) != 0xFF for city in near) and weight > 20 * (his + 1) and around > 6 * (his + 1) and vm.u8(FORCES + other * FORCE_SIZE + 0x0E + ruler) < 70

    def strange(self, city: int) -> bool:
        """It belongs to a ruler of the computer."""
        owner = self.owner(city)
        return owner != 0xFF and not self.vm.u8(HUMAN + owner)

    def conquers(self, ruler: int) -> Step | None:
        """With half as many soldiers again as a stranger beside a city he attacks him; the others go with all soldiers to the nearest front, where he takes recruits."""
        def soldiers(city: int) -> int:
            return self.vm.u16(CITY + city * CITY_SIZE + SOLDIERS)

        around = {city: self.vm.read(NEIGHBOURS + city * 0x20, 6).split(b"\xFF")[0] for city in range(43)}
        here = self.own(ruler)
        front = {city: sorted(filter(self.strange, around[city]), key=soldiers) for city in sorted(here, key=soldiers, reverse=True) if any(map(self.strange, around[city]))}
        for city, foes in front.items():
            for foe in foes:
                if len(here[city]) > 3 and soldiers(city) > max(100, 1.5 * soldiers(foe)) and self.gone.get(3000 + foe) != self.months:
                    return Step(0, ruler, "war", city, foe, tuple(here[city][:min(10, len(here[city]) - 1)]))
        far, edge = dict.fromkeys(front, 0), list(front)
        for city in edge:
            for near in around[city]:
                if near in here and near not in far:
                    far[near] = far[city] + 1
                    edge.append(near)
        for city, people in here.items():
            if len(people) < 2 or city not in far:
                continue
            onward = [near for near in around[city] if far.get(near, 99) < far[city]] or [near for near in around[city] if near in front and front.get(city) and front[city][0] in front[near] and soldiers(near) > soldiers(city)]
            if onward:
                return Step(0, ruler, "march", city, max(onward, key=lambda near: (len(here[near]) < 5, soldiers(near))), tuple(people[:min(10, len(people) - 1)]))
        for city in front:
            if here[city] and self.gone.get(4000 + city) != self.months:
                return Step(0, ruler, "conscript", city, city, (here[city][-1],))
        return None

    def walks(self, ruler: int) -> Step | None:
        """An officer goes to an empty city beside his own, and those who are left over to the city from which one is nearest; free officers are asked to join."""
        around = {city: self.vm.read(NEIGHBOURS + city * 0x20, 6).split(b"\xFF")[0] for city in range(43)}
        here: dict[int, list[int]] = {city: [] for city in range(43) if self.owner(city) == ruler}
        free = []
        for officer in range(1, 401):
            raw = self.vm.read(OFFICER_A + (officer - 1) * 0x14, 0x14)
            if raw[0x0A] == ruler and 1 <= raw[0x10] & 15 <= 4 and raw[9] in here:  # not the ruler himself
                here[raw[9]].append(officer)
            if raw[0x10] & 15 == 5 and raw[9] in here and self.gone.get(officer) != self.months:
                free.append(Step(0, ruler, "recruit", raw[9], raw[9], (officer,)))
        far = dict.fromkeys((city for city in range(43) if self.owner(city) == 0xFF), 0)
        edge = list(far)
        for city in edge:  # how far the nearest empty city is
            for near in around[city]:
                if near not in far:
                    far[near] = far[city] + 1
                    edge.append(near)
        for city, people in here.items():
            spare = [officer for officer in people[1:] if self.gone.get(officer) != self.months]
            if not spare or not far:
                continue
            if fresh := [near for near in around[city] if far[near] == 0 and self.gone.get(1000 + near) != self.months]:
                return Step(0, ruler, "move", city, fresh[0], (spare[0],))
            if self.game.gives and any(map(self.strange, range(43))):
                continue  # the others are needed at the front
            if onward := [near for near in around[city] if near in here and 0 < far[near] < far[city]]:
                return Step(0, ruler, "move", city, onward[0], tuple(spare[:5]))
        if far and sum(map(len, here.values())) < 44:  # one for every city, and the ruler
            return next((step for step in free if any(self.gone.get(officer) != self.months for officer in here[step.city])), None)
        return None

    def carries_out(self, asked: "Question") -> int | None:
        """The answers inside a command of the plan."""
        step, kind = self.doing, asked.kind
        if isinstance(step, Order):
            return self.obeys(asked)
        if step.what == "war":
            return self.attacks(asked)
        if kind == "list":
            wanted = [officer for officer in step.people if officer in asked.options and officer not in asked.marked]
            if asked.marked and not wanted:
                return asked.size  # 決定
            if step.what == "recruit" and not wanted:
                self.gone[asked.options[0]] = self.months  # he is the one who asks
            return asked.options.index(wanted[0]) % asked.size if wanted else 0 if step.what in ("search", "recruit", "conscript") or not asked.mask & 2 else NONE
        if step.what == "surrender" and (kind == "rulers" or asked.function == 0x0809CA70):  # and the other one accepts
            return 0 if kind != "rulers" else asked.options.index(step.target) if step.target in asked.options else NONE
        if kind == "amount":
            return asked.high if step.what in ("recruit", "conscript", "march") else asked.low
        if kind == "yesno":
            return 0
        if asked.back[0] == 0x08073C54:  # the offices, again and again
            return NONE if self.reached(step) or self.rnd.random() < 0.2 else step.target
        if asked.function == 0x0801B5DC:
            cells = [cell for cell in range(272) if self.vm.u8(0x081E1EF0 + 2 * cell) == step.target + 1]
            return cells[0] if step.target in self.vm.read(0x02010BA1, 44).split(b"\xFF")[0] else NONE
        return None

    def obeys(self, asked: "Question") -> int | None:
        """The next answer of the order that fits the question."""
        kind = asked.kind
        if asked.function == 0x0801994C:  # his ruler has no city: he moves on
            return 0 if self.rnd.random() < 0.8 else NONE
        signs = {"list": ("o", "ok", "B"), "yesno": ("y", "n"), "amount": ("hi", "lo", "="), "rulers": ("r", "B")}.get(kind, ("c", "B") if asked.function == 0x0801B5DC else ("m", "B"))
        word = next((word for word in self.words if any(word == sign or word[1:].isdigit() and word[0] == sign for sign in signs)), None)
        if word is None:
            return NONE if not self.words and asked.mask & 2 and kind != "yesno" else None
        if kind == "list" and word[0] == "o" and word != "ok" and int(word[1:]) not in asked.options:
            return None
        self.words.remove(word)
        if word == "B":
            return NONE
        if word == "ok":
            return asked.size
        if kind == "list":
            return asked.options.index(int(word[1:])) % asked.size
        if kind == "yesno":
            return int(word == "n")
        if kind == "amount":
            return {"hi": asked.high, "lo": asked.low}.get(word) if word[0] != "=" else min(asked.high, max(asked.low, int(word[1:])))
        if kind == "rulers":
            return asked.options.index(int(word[1:])) if int(word[1:]) in asked.options else NONE  # an ally already
        if asked.function == 0x0801B5DC:
            return next(cell for cell in range(272) if self.vm.u8(0x081E1EF0 + 2 * cell) == int(word[1:]) + 1)
        return int(word[1:]) if int(word[1:]) < asked.size else NONE  # the row is not there yet

    def heads(self, officers: tuple[int, ...]) -> list[int]:
        """Who of the list can still lead a unit, the wanted ones first."""
        busy = struct.unpack("<15H", self.vm.read(PACKET + 4, 30))
        free = [officer for officer in officers if officer not in busy]
        return [officer for officer in self.doing.people if officer in free] + [officer for officer in free if officer not in self.doing.people]

    def attacks(self, asked: "Question") -> int | None:
        """The questions of 出陣: five units share the soldiers and take everything the city has."""
        kind = asked.kind
        if kind == "list":
            free = self.heads(asked.options) if not asked.text else asked.options  # else who commands
            return asked.options.index(free[0]) % asked.size if free else NONE if asked.mask & 2 else 0
        if kind == "amount":
            if self.edited != "troops":
                return asked.high
            units = sum(self.vm.u16(PACKET + 4 + 6 * row) != NONE for row in range(5))
            few = 1 if not self.drill else self.drill.stay if 0x08098880 in map(self.vm.code.function, asked.back) else self.drill.few
            return -(-asked.high // (few * units if few > 1 else max(1, units - self.editing)))
        if kind == "yesno":
            if self.manner.drill and any(word.encode("shift_jis") in asked.text for word in ("進言", "策を")):
                return 1
            if any(word.encode("shift_jis") in asked.text for word in ("進言", "策を", "条件", "援軍")):
                return None
            if self.game.gives and "共同作戦".encode("shift_jis") in asked.text:
                return 1
            return 1 if "出陣をやめますか".encode("shift_jis") in asked.text else 0
        if kind in ("formation", "troops"):  # a head, and then all soldiers, for each row
            self.editing = self.editing + 1 if kind == self.edited else 0
            self.edited = kind
            if self.editing > max(7, len(self.doing.people) + 2):
                return NONE  # 決定 did not help
            if kind == "formation" and len(self.doing.people) > 5:  # the heads, and behind them the others
                return SEATS[self.editing] if self.editing < len(self.doing.people) else 15
            return 3 * self.editing if self.editing < 5 else 15 if kind == "formation" else 2
        return None

    def page(self, officers: tuple[int, ...], marked: tuple[int, ...], size: int) -> int:
        """The page of a list on which he goes on."""
        if isinstance(self.doing, Order):
            wanted = [int(word[1:]) for word in self.words if word[0] == "o" and word[1:].isdigit() and int(word[1:]) in officers]
            return officers.index(wanted[0]) // size if wanted else 0
        if self.doing is not None:
            wanted = self.heads(officers) if self.doing.what == "war" else [officer for officer in self.doing.people if officer in officers and officer not in marked]
            return officers.index(wanted[0]) // size if wanted else 0
        return self.rnd.randrange((len(officers) + size - 1) // size)

    def one_city(self, cities: tuple[int, ...]) -> int:
        """``0x0801BBBC``"""
        if isinstance(self.doing, Order):
            word = next((word for word in self.words if word[0] == "c" and word[1:].isdigit()), None)
            if word is not None:
                self.words.remove(word)
                return int(word[1:]) if int(word[1:]) in cities else 0xFF
            return self.rnd.choice(cities) if cities and self.words else 0xFF
        if self.doing is not None:
            step = self.doing
            if self.game.unites >= 0:
                if step is self.refuses:
                    return 0xFF  # nobody can go
                self.refuses = step
            wanted = step.target if step.what in ("move", "march", "war") else step.city
            if step.what == "war" and wanted not in cities and self.rnd.random() < 0.8:  # who else sends an army
                return self.rnd.choice(cities)
            return wanted if wanted in cities else 0xFF
        return 0xFF if self.rnd.random() < 0.08 or not cities else self.rnd.choice(cities)

    # -- the map of the realm --
    def city(self) -> int:
        """The city under the cursor of ``0x080190DC``, or ``0xFF`` for the B key."""
        if isinstance(self.doing, Order) and self.doing.chapter == 9 and self.words:  # he looks at another city
            return int(self.words.pop(0)[1:])
        if self.doing is not None:
            return self.doing.city
        if self.game.cities and (fronts := self.fronts(self.vm.u8(FORCE_NOW))):
            return fronts[self.visits // 2 % len(fronts)]
        own, roll = [city for city in range(43) if self.owner(city) == self.vm.u8(FORCE_NOW)], self.rnd.random()
        if roll < 0.02:
            return 0xFF
        if roll < 0.15 or not own:
            return self.rnd.randrange(43)
        near = [city for city in own if self.border(city)]
        return self.rnd.choice(near if near and self.manner.border and self.rnd.random() < 0.9 else own)

    def command(self) -> int:
        """A row of the command menu; NONE is the rest."""
        when = self.vm.read(0x0201345C, 3), self.vm.u8(FORCE_NOW)
        if when != self.when:
            self.when, self.visits, self.tries = when, 0, 0
        self.visits += 1
        if self.game.unites >= 0:
            return self.unites()
        if self.plan or not self.manner.wants:
            return self.planned()
        if self.visits > self.manner.visits or self.rnd.random() < 0.05:
            return NONE
        if self.game.cities and self.vm.u8(CITY_NOW) not in self.fronts(self.vm.u8(FORCE_NOW)):
            return 9  # to another city
        chapter, self.row, _weight = self.rnd.choices(self.manner.wants, [want[2] for want in self.manner.wants])[0]
        return chapter

    def realm(self, asked: "Question") -> int:
        vm, rnd, kind, first = self.vm, self.rnd, asked.kind, asked.function
        if self.game.unites >= 0 and first == 0x0801994C:
            return NONE  # on the road he does nothing
        if self.game.heir and kind == "list" and (sought := self.seeks(asked.options, asked.back)) is not None:
            return sought % asked.size
        if self.game.gives and (self.game.begins or vm.u8(FORCE_NOW) != self.game.unites) and any(0x08063C00 <= back < 0x08063F00 for back in asked.back[:3]):
            return int(vm.u8(FORCE_NOW) != self.game.unites)  # only he takes volunteers
        if self.game.gives and kind == "yesno" and 0x0807DE8C in map(vm.code.function, asked.back):
            return int(not self.game.crown)
        if self.game.gives and 0x08098942 in asked.back[:3]:  # he stays in the city, with units like those of his own attacks
            self.doing, self.edited, self.editing = Step(0, vm.u8(FORCE_NOW), "war", 0, 0), "", 0
            return 1
        if self.drill and kind == "yesno" and 0x08098942 in asked.back[:3]:
            return int(not self.drill.out)
        if self.doing is not None and first != 0x08019658 and (carried := self.carries_out(asked)) is not None:
            return carried
        if asked.marked and rnd.random() < 0.4:
            return asked.size  # 決定
        if kind == "yesno":
            return 0 if rnd.random() < self.manner.yes else 1
        if kind == "amount":
            self.editing += 1
            return NONE if rnd.random() < 0.05 else rnd.choice((asked.low, asked.high, asked.high, (asked.low + asked.high) // 2, rnd.randint(asked.low, asked.high)))
        if first == 0x08019658:
            if asked.back[0] == 0x080196FC:
                return self.command()
            return NONE if rnd.random() < 0.05 else self.row if self.row is not None else rnd.randrange(asked.rows)
        if first == 0x0801994C:  # a ruler without a city: 移動 登用 援助 旗揚 噂 情報 地図
            if self.manner.roams:
                before, self.when = self.when, (vm.read(0x0201345C, 3), vm.u8(FORCE_NOW))
                return 0 if before != self.when else NONE
            return NONE if rnd.random() < 0.15 else rnd.choice((0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 5, 6))
        if kind == "formation":  # five rows of three officers, then 決定
            self.editing += 1
            heads = [vm.u16(PACKET + 4 + 6 * row) for row in range(5)]
            if any(head != NONE for head in heads) and rnd.random() < (0.15 if self.editing % 60 < 30 else 0.7):
                return 15
            return NONE if rnd.random() < 0.04 else rnd.choice((rnd.randrange(15), rnd.randrange(5) * 3))
        if kind == "troops":  # soldiers, kind of unit, 決定
            self.editing += 1
            if rnd.random() < (0.12 if self.editing % 60 < 30 else 0.5):
                return rnd.randrange(5) * 3 + 2
            return NONE if rnd.random() < 0.04 else rnd.randrange(5) * 3 + rnd.choice((0, 0, 0, 1))
        if kind == "page":
            return rnd.choice((1, 2, 2))
        if first == 0x0801B5DC:  # the map of the areas 0x02010BA1
            free = vm.read(0x02010BA1, 44).split(b"\xFF")[0]
            if not free or rnd.random() < 0.1:
                return NONE
            city = rnd.choice(free)
            return next(cell for cell in range(272) if vm.u8(0x081E1EF0 + 2 * cell) == city + 1)
        if first == 0x0807812C:
            return NONE if rnd.random() < 0.05 else rnd.randrange(13)
        if self.game.cities and 0x08018FE4 in asked.back:
            listed, cities = vm.read(self.listed, 44).split(b"\xFF")[0], self.rulers()
            return max(range(len(listed)), key=lambda row: cities.get(listed[row], 0))
        if first in (0x080C3834, 0x080C4694):  # rulers, own cities: the cursor stays on the lines that are filled
            filled = len(vm.read(self.listed if first == 0x080C3834 else 0x020109CA, 44).split(b"\xFF")[0])
            leaves = 0.15 if first == 0x080C3834 else 0.4 if asked.mask & 2 else 0  # 0x0808F21E opens it without the B key
            return NONE if rnd.random() < leaves else rnd.randrange(min(filled, asked.rows))
        if asked.mask & 2 and rnd.random() < self.manner.leave + 0.3 * any(0x080C5000 <= back < 0x080C5E5C for back in asked.back[1:4]):
            return NONE
        return rnd.randrange(max(1, asked.rows))

    # -- the field --
    def field(self, asked: "Question") -> int:
        rnd, kind = self.rnd, asked.kind
        self.count += 1
        tired = self.count > self.manner.fight
        inside = self.manner.waits and self.vm.u8(BATTLE + 2) < 3
        if self.drill and any(at in asked.back[:3] for at in (0x0804D084, 0x08050598, 0x0804EA9A)):
            return 0  # the city fights on, and the officers decide, not the soldiers
        if self.manner.storms and not inside and (order := self.to_the_gate(asked)) is not None:
            return order
        if self.drill and self.count < 60 * self.manner.fight and (drilled := self.drilled(asked, self.drill)) is not None:
            return drilled
        by_others = not inside and self.count < 600 + 6 * self.manner.fight if self.manner.clever and tired else (self.game.cities or self.game.gives) and not tired
        if by_others and (handed := self.hands_over(asked)) is not None:
            return handed
        if kind == "cell":
            return self.points(asked, tired)
        if kind == "target":
            if tired or rnd.random() < 0.15:
                return NONE
            cells = [cell for cells in self.units().values() for cell in cells]
            return 1000 + (rnd.choice(cells) if cells and rnd.random() < 0.7 else rnd.randrange(220))
        if kind == "page":
            return 1
        if kind == "yesno":
            return 0 if tired or rnd.random() < 0.8 else 1
        if kind == "amount":
            return rnd.choice((asked.low, asked.high, (asked.low + asked.high) // 2, NONE))
        if kind == "formation":
            if any(self.vm.u16(PACKET + 4 + 6 * row) != NONE for row in range(5)):
                return 15 if tired or rnd.random() < 0.3 else rnd.randrange(15)
            return 0 if tired else rnd.randrange(15)
        if kind == "troops":
            return 2 if tired or rnd.random() < 0.3 else rnd.randrange(15)
        if kind == "system":
            return NONE
        if not asked.mask & 2 and kind not in ("list", "members", "browse", "icons"):
            return rnd.randrange(max(1, asked.size))  # no way back
        if kind == "list":
            if asked.marked and rnd.random() < 0.5:
                return asked.size  # 決定
            return NONE if asked.mask & 2 and rnd.random() < 0.1 else rnd.randrange(max(1, asked.rows))
        if kind == "icons" and rnd.random() < self.manner.clever:
            if asked.back[1] == 0x08056EEC:  # what few can do stands behind
                return max(0, len(asked.options) - rnd.randint(1, 3))
            if asked.back[1] == 0x08032F58 and self.manner.order in asked.options:
                return asked.options.index(self.manner.order)
            if asked.back[1] == 0x0802C90C and self.manner.strike in asked.options:
                return asked.options.index(self.manner.strike)
        if kind in ("members", "browse") and rnd.random() < 0.6 or tired or rnd.random() < 0.1:
            return NONE if asked.mask & 2 else 0
        return rnd.randrange(len(asked.options) if kind == "icons" else max(1, asked.size))

    def side(self, officer: int) -> int:
        return int((self.vm.u16(OFFICER_B + (officer - 1) * 0x1C + 0x1A) >> 8 & 7) > 3)

    def defends(self, asked: "Question", drill: Drill) -> int | None:
        """Who leads and who rides behind him where the attacked forms up (``0x08098880``, ``0x08049394``), and whether others help him."""
        vm, places = self.vm, set(map(self.vm.code.function, asked.back))
        if (drill.rest or drill.stay != 1) and asked.kind == "yesno" and any(word.encode("shift_jis") in asked.text for word in ("援軍", "共同")):
            return 1
        if asked.kind == "list" and (sought := self.seeks(asked.options, asked.back)) is not None:
            return sought % asked.size
        if drill.bows and asked.kind == "formation":
            self.turned = []
        if drill.bows and asked.kind == "troops":
            arms = vm.read(PACKET + 0x22, 5)  # from 2 on they shoot
            row = next((row for row in range(5) if arms[row] < 2 and self.turned.count(row) < 5), 5)
            if row < 5 and all(vm.u16(PACKET + 0x28 + 2 * line) for line in range(5) if vm.u16(PACKET + 4 + 6 * line) != NONE):
                self.turned.append(row)
                return 3 * row + 1
        if drill.men and asked.kind == "formation" and places & {0x08098880, 0x08049394}:
            self.editing = self.editing + 1 if self.edited == "men" else 0
            self.edited = "men"
            self.seat = next((seat for seat in SEATS[self.editing:] if drill.men[seat] and vm.u16(PACKET + 4 + 2 * seat) == NONE), 15)
            return self.seat
        return None

    def seeks(self, officers: tuple[int, ...], back: list[int]) -> int | None:
        """Where in a list the officer stands whom the drill wants: an heir, or who takes the seat."""
        places = set(map(self.vm.code.function, back)) if self.drill or self.game.heir else set()
        if 0x0806534C in places and self.game.heir:
            people = [self.vm.u16(OFFICER_A + (officer - 1) * 0x14 + 0x12) for officer in officers]
            return people.index(self.game.heir) if self.game.heir in people else min(range(len(people)), key=lambda row: self.vm.u8(PROFILES + people[row] * 0x24 + 0x19))
        if 0x0806534C in places:
            return self.heir(officers)
        if places & {0x08098880, 0x08049394} and self.edited == "men" and self.seat < 15 and self.drill.men[self.seat] in officers:
            return officers.index(self.drill.men[self.seat])
        return None

    def heir(self, officers: tuple[int, ...]) -> int:
        """The first of the list who rides behind another one in a battle, else the first who is in a battle, else the first."""
        heads = [self.vm.u16(OFFICER_B + (officer - 1) * 0x1C + 0x10) for officer in officers]
        away = [at for at, head in enumerate(heads) if head not in (0, NONE)]
        return next((at for at in away if heads[at] != officers[at]), away[0] if away else 0)

    def drilled(self, asked: "Question", drill: Drill) -> int | None:
        """What the drill says; None where it says nothing."""
        vm = self.vm
        if asked.kind == "icons":
            wanted = {0x08056EEC: drill.tricks, 0x08032F58: drill.orders, 0x0802C90C: drill.strikes, 0x0805A5B8: (drill.truce,)}.get(asked.back[1])
            if wanted is None:
                return None
            wanted = [row for row in wanted if row in asked.options]
            return asked.options.index(self.rnd.choice(wanted) if self.rnd.random() < 0.3 else wanted[0]) if wanted else NONE
        units = self.units()
        if asked.kind == "target":
            officer = vm.u16(0x0200FA3C)
            if 0x0804B58A in asked.back[:3]:  # whom he hands over: this unit, once
                if officer not in units or "handed over" in self.day:
                    return NONE
                self.day.add("handed over")
                return 1000 + units[officer][0]
            if (officer, asked.back[0]) != self.aimed:
                self.aimed, self.refused = (officer, asked.back[0]), set()
            foes = [cells[0] for other, cells in units.items() if self.side(other) != self.side(officer) and cells[0] not in self.refused]
            if 1 in drill.tricks and 0x08054A74 in asked.back[:4]:  # a stone falls on an empty cell beside him
                here, full = units.get(officer, [0])[0], {cell for cells in units.values() for cell in cells}
                foes = [here + step for step in (-21, -20, -19, -1, 1, 19, 20, 21) if 0 <= here + step < 220 and here + step not in full | self.refused]
            if not foes:
                self.refused = set()
                return NONE
            here = units.get(officer, [0])[0]
            cell = min(foes, key=lambda foe: abs(foe // 20 - here // 20) + abs(foe % 20 - here % 20)) if drill.close else self.rnd.choice(foes)
            self.refused.add(cell)
            return 1000 + cell
        if asked.kind == "yesno":
            return int(not drill.pits and "落し穴".encode("shift_jis") in asked.text or 0x0804B478 in asked.back[:4])  # nor does he take a unit back
        if asked.kind == "amount":
            return asked.high
        if asked.kind == "cell" and asked.place not in (0x0804C200, 0x0804BD8C):
            return self.somewhere(asked, units)
        if asked.kind != "cell":
            return None
        if asked.place == 0x0804C200:
            waiting = [officer for officer in self.ready() if officer in units and officer not in self.led]
            if not waiting or drill.rest:
                self.led = set()
                return NONE
            self.led.add(waiting[0])
            self.day = set()
            return 1000 + units[waiting[0]][0]
        officer = vm.u16(0x0200FA3C)
        here = units.get(officer, [0])[0]
        foes = [cell for other, cells in units.items() if self.side(other) != self.side(officer) for cell in cells]
        far = lambda cell: min((abs(cell // 20 - foe // 20) + max(0, abs(cell % 20 - foe % 20) - abs(cell // 20 - foe // 20) // 2) for foe in foes), default=0)
        for what in ("own", "strike", "own again", "go"):
            if what in self.day:
                continue
            self.day.add(what)
            if what == "own" and drill.orders and self.rnd.random() < 0.7 or what == "own again" and drill.orders:
                return 1000 + here
            if what == "strike" and drill.pile >= 0:  # only at those beside his brushwood
                x, y = vm.read(CITY_WORK + 0x32, 2)
                beside = [cells[0] for other, cells in units.items() if self.side(other) != self.side(officer) and abs(cells[0] % 20 - x) <= 1 and abs(cells[0] // 20 - y) <= 1]
                if beside:
                    return 1000 + self.rnd.choice(beside)
            elif what == "strike" and drill.strikes and foes:
                close = sorted(foes, key=lambda foe: abs(foe // 20 - here // 20) + max(0, abs(foe % 20 - here % 20) - abs(foe // 20 - here // 20) // 2))
                return 1000 + close[0]
            if what == "go" and drill.near and foes:
                full = {cell for cells in units.values() for cell in cells}
                costs, strength = struct.unpack("<220H", vm.read(0x0200F03C, 440)), vm.u8(OFFICER_B + (officer - 1) * 0x1C + 0x16)
                ways = [cell for cell in range(220) if costs[cell] <= strength and cell not in full]  # as 0x080300E0 has it
                if ways and min(map(far, ways)) < far(here):
                    return 1000 + min(ways, key=lambda cell: (far(cell), costs[cell]))
        return NONE

    def somewhere(self, asked: "Question", units: dict[int, list[int]]) -> int:
        """Another cell of the map: a place beside his last unit, one of his units, or an enemy."""
        if asked.text != self.wanted:
            self.wanted, self.refused = asked.text, set()
        side = int(self.vm.u8(BATTLE + 2) > 2)
        ours = [cells[0] for officer, cells in units.items() if self.side(officer) == side]
        foes = [cells[0] for officer, cells in units.items() if self.side(officer) != side]
        beside = lambda some: [cell + 20 * row + step for cell in some for row in (-1, 0, 1) for step in (-1, 0, 1) if 0 <= cell + 20 * row + step < 220]
        first = beside(ours) if "配置".encode("shift_jis") in asked.text else ours if "部隊に".encode("shift_jis") in asked.text else foes + beside(foes)
        if self.drill and self.drill.pile >= 0 and any(0x08048A00 <= back < 0x08048BC4 for back in asked.back):
            first = sorted((cell for cell in range(220) if cell not in self.refused), key=lambda cell: abs(cell // 20 - self.drill.pile // 20) + abs(cell % 20 - self.drill.pile % 20))[:1]
        free = [cell for cell in first if cell not in self.refused] or [cell for cell in range(220) if cell not in self.refused]
        if not free:
            self.refused = set()
            return NONE if asked.mask & 2 else 1000 + self.rnd.randrange(220)
        cell = self.rnd.choice(free)
        self.refused.add(cell)
        return 1000 + cell

    def hands_over(self, asked: "Question") -> int | None:
        """委任 for the first unit that is ready; its chief hands all units over."""
        units = self.units()
        if asked.place == 0x0804C200:
            ready = [units[officer][0] for officer in self.ready() if officer in units]
            return 1000 + ready[self.count % len(ready)] if ready else NONE
        if asked.place == 0x0804BD8C or asked.kind == "target" and asked.back[0] == 0x0804B58A:
            here = units.get(self.vm.u16(0x0200FA3C))
            return 1000 + here[0] if here else NONE
        if asked.kind == "icons":
            return asked.options.index(8) if 8 in asked.options else NONE
        return 0 if asked.kind == "yesno" else None

    def to_the_gate(self, asked: "Question") -> int | None:
        """Unit after unit strikes the gate beside it or goes as near to it as it can; None where there is no gate."""
        vm = self.vm
        gates = [cell for cell, kind in enumerate(vm.read(0x0200F648, 220)) if kind & 15 == 13]
        if not gates or asked.kind != "cell" or asked.place not in (0x0804C200, 0x0804BD8C):
            return None
        units = self.units()
        if asked.place == 0x0804C200:
            waiting = [officer for officer in self.ready() if officer in units and officer not in self.led]
            if not waiting:
                self.led = set()
                return NONE
            self.led.add(waiting[0])
            self.struck = False
            return 1000 + units[waiting[0]][0]
        officer = vm.u16(0x0200FA3C)
        here, full = units.get(officer, [0]), {cell for cells in units.values() for cell in cells}
        far = lambda cell: min(max(abs(cell % 20 - gate % 20), abs(cell // 20 - gate // 20)) for gate in gates)
        if min(map(far, here)) <= 1 and not self.struck:
            self.struck = True
            return 1000 + min(gates, key=lambda gate: abs(gate % 20 - here[0] % 20) + abs(gate // 20 - here[0] // 20))
        costs, strength = struct.unpack("<220H", vm.read(0x0200F03C, 440)), vm.u8(OFFICER_B + (officer - 1) * 0x1C + 0x15)
        ways = [cell for cell in range(220) if costs[cell] <= strength and cell not in full]
        return 1000 + min(ways, key=lambda cell: (far(cell), costs[cell])) if ways and min(map(far, ways)) < min(map(far, here)) else NONE

    def points(self, asked: "Question", tired: bool) -> int:
        """1000 + the cell under the cursor: a unit that is ready, or a place near the chosen unit."""
        rnd, units = self.rnd, self.units()
        if asked.place == 0x0804787C and self.manner.waits and rnd.random() < 0.9:
            full = {cell for cells in units.values() for cell in cells}
            inside = [cell for cell, kind in enumerate(self.vm.read(0x0200F648, 220)) if kind & 15 == 15 and cell not in full]
            if inside:
                return 1000 + rnd.choice(inside)
        if not asked.mask & 2:
            return 1000 + rnd.randrange(220)
        if tired:
            return NONE
        if asked.place not in (0x0804C200, 0x0804BD8C):
            return NONE if rnd.random() < 0.05 else 1000 + rnd.randrange(220)
        if asked.place == 0x0804C200:
            ready = [units[officer][0] for officer in self.ready() if officer in units]
            return NONE if not ready or rnd.random() < 0.1 else 1000 + rnd.choice(ready)
        here, roll = units.get(self.vm.u16(0x0200FA3C), [105])[0], rnd.random()
        if roll < 0.15:
            return NONE
        if roll < 0.40:
            return 1000 + here
        x, y = here % 20, here // 20
        if roll < 0.70:
            near = [cell for cells in units.values() for cell in cells if abs(cell % 20 - x) <= 3 and abs(cell // 20 - y) <= 3 and cell != here]
            if near:
                return 1000 + rnd.choice(near)
        return 1000 + min(10, max(0, y + rnd.randint(-2, 2))) * 20 + min(19, max(0, x + rnd.randint(-3, 3)))

    def answer(self, asked: "Question") -> int:
        if any(0x0808BA3C <= back < 0x0808BB48 for back in asked.back[:4]):
            return NONE  # the picture of a treasure
        if asked.function == 0x0801C450:  # the cursor stays on the treasures of the page (0x0801BED8)
            there = min(6, self.vm.u16(0x0200EB78) - 6 * self.vm.u16(0x0200EB7A))
            return NONE if there < 1 or self.rnd.random() < (0.6 if self.fighting else 0.1) else self.rnd.randrange(there)
        if asked.back[0] == 0x080196FC and self.presses("turn"):
            return 10
        if asked.back[0] == 0x080199FC and self.presses("roving"):
            return 7
        if self.pressed and asked.back[0] in (0x080198B0, 0x08019AE2, 0x0804C31A):
            return self.system()
        if asked.back[0] == 0x0804C31A:
            return NONE
        if asked.kind == "cell" and asked.place == 0x0804C200 and asked.mask & 8 and self.presses(self.phase()):
            return 1
        if asked.kind == "yesno":
            for function, said in self.game.says:
                if function in map(self.vm.code.function, asked.back):
                    return said
            for what, function in (("save", 0x08075DD8), ("load", 0x08075F0C), ("end", 0x08075010)):
                if function in map(self.vm.code.function, asked.back[1:9]):
                    return self.agrees(what, asked.back)
        if self.drill and (seat := self.defends(asked, self.drill)) is not None:
            return seat
        return self.field(asked) if self.fighting else self.realm(asked)


# ---- the ROM's side --------------------------------------------------------------------------------------------------
class Question(NamedTuple):
    kind: str
    back: list[int]  # the addresses behind the calls, the last call first
    function: int  # who called 0x080C6478
    place: int  # who called that one
    text: bytes = b""
    options: tuple[Any, ...] = ()  # lines, cities, officers in their order
    rows: int = 1  # lines that hold something
    size: int = 1
    mask: int = 3  # the keys that count
    low: int = 0
    high: int = 0
    marked: tuple[int, ...] = ()  # the officers with a mark


class Event(NamedTuple):
    """Something the table tells about.  ``draws`` were drawn before it."""

    what: str
    draws: int
    seed: int
    asked: Question | None = None
    answer: int = 0
    officer: int | None = None
    text: bytes = b""
    memory: tuple[bytes, ...] = ()  # the sections and the blocks of ``KEPT`` together, where they are compared
    detail: str = ""
    flash: bytes = b""


class Drawing(NamedTuple):
    """A text that a function wrote on the screen in its call of this number, before the event ``at``."""

    at: int
    function: int
    call: int
    text: bytes


class Recorder:
    """The console with one player from the title on; ``events`` and ``draws`` are the tape."""

    def __init__(self, rom: bytes, game: Recipe, cartridge: bytes = BLANK, seen: set[tuple[int, int]] | None = None, longest: int = 6000) -> None:
        vm = self.vm = Machine(rom, seen)
        self.game, self.longest = game, longest
        self.events: list[Event] = []
        self.drawn: list[Drawing] = []
        self.calls: Counter[int] = Counter()  # of the functions that write on the screen
        self.draws: list[int] = []
        self.why, self.months, self.taken = "", 0, 0
        self.starts, self.start = list(game.starts), None
        self.prompt: tuple[int, bytes, tuple[Any, ...]] = (0, b"", ())
        self.title: list[int] = []
        self.picture = self.running = self.fresh = self.unified = False
        self.quiet = True  # until the seed of the game stands in the memory
        self.untold = 0
        self.city, self.sorting, self.list_text, self.treasures = 0xFF, None, b"", ()
        vm.switch_on()
        vm.chip[:] = cartridge
        self.player = Player(vm, game)
        self._hooks()

    def play(self) -> "Recorder":
        try:
            self.vm.call(0x0807F444)
        except Ends as end:
            self.why = str(end)
        if self.events[-1].what in ("ask", "say", "sort"):
            self.events.append(Event("stop", len(self.draws), self.vm.u32(SEED)))
        return self

    # -- notes --
    def note(self, what: str, **more: Any) -> None:
        if self.quiet:
            return
        if len(self.events) >= self.longest:
            raise Ends("long enough")
        self.events.append(Event(what, len(self.draws), self.vm.u32(SEED), **more))

    def sections(self) -> tuple[bytes, ...]:
        return (*(self.vm.read(address, size) for _offset, address, size in SECTIONS), b"".join(self.vm.read(address, size) for address, size in KEPT))

    def ends(self, why: str) -> None:
        raise Ends(why)

    def draw(self, times: int = 1) -> None:
        """Draws of a key loop that is left out."""
        for _time in range(times):
            self.draws.append(1)
            self.vm.write(SEED, (1103515245 * self.vm.u32(SEED) + 12345 & 0xFFFFFFFF).to_bytes(4, "little"))

    # -- questions --
    def answer(self, asked: Question) -> int:
        """What the player says; it has to be something that the keys of 0x080C6478 can say."""
        answer = self.player.answer(asked) & NONE
        if answer == NONE and not asked.mask & 2:
            raise ValueError(f"game {self.game.number}: the B key does not count at {' '.join(f'{back - 4:08X}' for back in asked.back[:5])}")
        return answer

    def ask(self, asked: Question) -> int:
        answer = self.answer(asked)
        self.note("ask", asked=asked, answer=answer)
        return answer

    def back(self, limit: int = 8, sp: int = 0) -> list[int]:
        return [self.vm.lr(), *self.vm.callers(self.vm.sp() + sp, limit)]

    def on_menu(self, vm: Machine, regs: list[int]) -> int | None:
        function = vm.code.function(vm.lr())
        if self.at_title_now(function):
            return self.at_title(function)
        if self.sorting is not None:
            return self.sorts(function, regs)
        cells = struct.unpack("<10H", struct.pack("<3I", *regs[1:]) + vm.read(vm.sp(), 8))
        columns, rows, mask = cells[4], cells[5], cells[8]
        back = self.back(8, 12)
        kind = KINDS.get(function, "menu")
        text, options = self.prompt[1:] if self.prompt[0] == function else (b"", ())
        size = used = columns * rows
        if kind in ("rulers", "cities", "areas"):  # all of them, on whatever page they stand
            options = tuple(vm.read({"rulers": self.player.listed, "cities": 0x020109CA, "areas": 0x02010BA1}[kind], 44).split(b"\xFF")[0])
        elif kind == "treasures":
            options = self.treasures
        if kind == "list":
            count, page_size = vm.u16(LIST + 0x60), vm.u16(LIST + 0x5E)
            officers = vm.read(vm.u32(LIST + 0x14), 2 * count)
            if self.wants_sorting():
                self.sorting = (regs, vm.lr(), vm.read(LIST_PACKET, 0x10))
                vm.write(LIST_PACKET, struct.pack("<8H", 0, 0, 0, 0, 4, 0, 0, 0))  # SELECT
                vm.mu.reg_write(REGISTERS[0], LIST_PACKET)
                vm.mu.reg_write(REGISTERS[4], MENU | 1)
                vm.mu.reg_write(REGISTERS[5], 0x080AEFE8 | 1)
                return None
            options, marked = struct.unpack(f"<{count}H", officers), ()
            if back[0] == 0x080AE7E0:  # 0x080AF768: every pick sets or takes a mark until 決定, the row behind the page
                marked = tuple(officer for officer, mark in zip(options, vm.read(vm.u32(LIST + 0x18), count)) if mark & 1)
                self.marks = [one for one in self.marks if one in marked] + [one for one in marked if one not in self.marks]
            first = min(vm.u16(0x0201C7E4), (count - 1) // page_size)  # where a list opens; LIST + 0x62 may still hold the page at which he gave up before
            if (sought := self.player.seeks(options, back)) is not None:
                vm.write(LIST + 0x62, (sought // page_size).to_bytes(2, "little"))
            elif count > page_size and (self.player.doing is not None or self.player.rnd.random() < self.game.manner.pages):
                vm.write(LIST + 0x62, self.player.page(options, marked, page_size).to_bytes(2, "little"))
            page = vm.u16(LIST + 0x62)
            used = min(page_size, count - page * page_size)
            asked = Question(kind, back, function, vm.code.function(back[1]), self.list_text, options, used, size, mask, marked=marked)
            answer = self.answer(asked)
            officer = asked.options[answer + page * page_size] if answer < used else None
            if back[0] != 0x080AE7E0:  # 0x080AD518; who gives up turns back first
                if officer is not None and page != first:
                    vm.write(0x0201C7E4, page.to_bytes(2, "little"))
            elif officer is None:  # who ends a list with marks leaves it at the page of the officer he marked last
                for one in self.marks:
                    if (turned := options.index(one) // page_size) != min(vm.u16(0x0201C7E4), (count - 1) // page_size):
                        vm.write(0x0201C7E4, turned.to_bytes(2, "little"))
            self.note("ask", asked=asked, answer=answer, officer=officer)
            self.sorted = False
            return answer
        return self.ask(Question(kind, back, function, vm.code.function(back[1]), text, options, used, size, mask))

    sorted = False
    marks: list[int] = []  # the officers with a mark in the open list, in the order in which he marked them

    def wants_sorting(self) -> bool:
        wants = not self.sorted and self.player.rnd.random() < self.game.manner.sorts
        self.sorted = True
        return wants

    def sorts(self, function: int, regs: list[int]) -> int | None:
        """``0x080AEFE8`` with the SELECT key asks for the column (``0x080AEC0C``) and comes back to the list."""
        vm = self.vm
        if function == 0x080AEC0C:
            mask, style = vm.u32(LIST + 0x70), vm.u16(LIST + 0x6A)
            lines = (5 if vm.u16(LIST + 0x68) & 1 else 4) if style == 0 else (mask & 0x3FFF).bit_count()
            self.column = NONE if self.player.rnd.random() < 0.08 or lines == 0 else self.player.rnd.randrange(lines)
            return self.column
        kept, lr, packet = self.sorting
        vm.write(LIST_PACKET, packet)
        self.sorting = None
        for register, value in zip(REGISTERS, (*kept, lr | 1)):
            vm.mu.reg_write(register, value)
        if self.column != NONE:
            count = vm.u16(LIST + 0x60)
            self.note("sort", answer=vm.u16(0x0201C7E6), asked=Question("sort", [], 0, 0, b"", struct.unpack(f"<{count}H", vm.read(vm.u32(LIST + 0x14), 2 * count))))
        self.column = NONE
        return self.on_menu(vm, kept)

    column = NONE

    def on_amount(self, vm: Machine, regs: list[int]) -> int:
        low, high = vm.u16(regs[0] + 0x14), vm.u16(regs[0] + 0x16)
        back = self.back()
        assert self.prompt[0] == 0x080B1064, back
        return self.ask(Question("amount", back, vm.code.function(back[0]), vm.code.function(back[1]), self.prompt[1], (low, high), high - low + 1, high - low + 1, 3, low, high))

    def on_page(self, vm: Machine, _regs: list[int]) -> None:
        """``0x080C2B40`` shows an officer until A (1) or B (2) is down."""
        back = self.back()
        vm.mu.reg_write(REGISTERS[0], self.ask(Question("page", back, vm.code.function(back[0]), vm.code.function(back[1]))))

    def on_city(self, vm: Machine, regs: list[int]) -> int:
        """``0x0801BBBC``: one of the cities of a list."""
        cities = tuple(vm.read(regs[0], 44).split(b"\xFF")[0])
        got = self.player.one_city(cities)
        self.note("ask", asked=Question("city", self.back(), 0x0801BBBC, vm.code.function(vm.lr()), vm.text(regs[1]), cities), answer=got)
        return got

    def on_cursor(self, vm: Machine, _regs: list[int]) -> None:
        """``0x080190DC``: any city of the map; the key loop and the reading of the cell are left out."""
        self.city = self.player.city()
        self.note("ask", asked=Question("map city", [0x08019146], 0x080190DC, 0x08019658), answer=self.city)
        vm.goes_on(0x08019146, 2 if self.city == 0xFF else 1)

    def on_key(self, site: int, kind: str, draws: int) -> None:
        """The key loop with its BL at ``site``: A or B comes at once."""
        def pressed(vm: Machine, _regs: list[int]) -> None:
            got = 1 if self.player.rnd.random() < 0.3 else 2
            self.note("ask", asked=Question(kind, [site + 4, *vm.callers(vm.sp(), 6)], vm.code.function(site), 0), answer=got)
            self.draw(draws)
            vm.goes_on(site + 4, got)
        self.vm.on(site, pressed)

    def on_prompt(self, owner: int, read: Callable[[Machine, list[int]], tuple[bytes, tuple[Any, ...]]]) -> None:
        def noted(vm: Machine, regs: list[int]) -> None:
            self.prompt = owner, *read(vm, regs)
        self.vm.on(owner, noted)

    # -- the title --
    def at_title_now(self, function: int) -> bool:
        return self.quiet or function == 0x08089D98

    def at_title(self, function: int) -> int:
        """The menus from ``0x08089D98`` to ``0x08088C70`` get the choices of the recipe."""
        if function == 0x08089D98:
            if self.start is not None:  # the saved game was not read
                self.note("title menu")
                raise Ends("title menu")
            self.start = self.starts.pop(0)
            self.title = [*self.start.rulers]
            self.options = [*self.start.options]
            return int(self.start.scenario < 0)
        if function == 0x08089F28:
            return self.start.scenario
        if function == 0x08088698:  # eight rulers on a page, then 決定
            if not self.title:
                return 9
            page, row = divmod(self.title.pop(0), 8)
            self.vm.write(0x0201C15C, bytes((page,)))
            return row + 1
        return 0 if function == 0x080AFDC0 else self.options.pop(0)

    def plants(self, _vm: Machine, _regs: list[int]) -> None:
        """The seed of the game, where the choices of the title are over or the saved game is shown."""
        if self.start is not None and self.quiet:
            self.quiet = False
            self.vm.write(SEED, self.start.seed.to_bytes(4, "little"))
            rulers, options = "+".join(map(str, self.start.rulers)), ".".join(map(str, self.start.options))
            self.note("start", detail="load" if self.start.scenario < 0 else f"{self.start.scenario} {rulers} {options}")

    def tells(self, vm: Machine, _regs: list[int]) -> None:
        """``0x08089CA0`` shows the sentence of the start and waits."""
        self.untold = vm.u32(SEED)

    def told(self, vm: Machine, _regs: list[int]) -> None:
        """How often the machine draws in that wait is up to the player's keys, so the game goes on with the seed before it."""
        vm.write(SEED, self.untold.to_bytes(4, "little"))
        self.note("told")

    def to_title(self, vm: Machine, _regs: list[int]) -> None:
        """``0x0807F3E0`` from the head of the main loop: the game has ended."""
        if vm.lr() != 0x0807F482 or self.start is None:
            return
        self.note("title", memory=self.sections())
        if not self.starts or self.starts[0].scenario < 0 and not self.player.saved():
            raise Ends("title")
        self.start, self.quiet, self.running, self.unified = None, True, False, False

    # -- marks --
    def mark(self, what: str, *, compared: bool = False) -> Callable[[Machine, list[int]], None]:
        def noted(_vm: Machine, _regs: list[int]) -> None:
            if what == "month":
                if not self.running:
                    return
                self.note(what, memory=self.sections())
                self.months += not self.fresh  # what follows a load is no new month
                self.player.months = self.months
                self.fresh = False
                if self.game.cities and self.taken and self.months >= self.taken + self.game.reign:
                    raise Ends("months")
                if self.months >= self.game.months:
                    raise Ends("months")
                return
            if what in ("turns", "restored"):
                self.running = True
            if what == "restored":
                self.fresh = True
            if what in ("restored", "battle over", "month battle over"):
                self.player.fighting = False
            self.note(what, memory=self.sections() if compared else ())
        return noted

    def battle(self, what: str) -> Callable[[Machine, list[int]], None]:
        def noted(_vm: Machine, regs: list[int]) -> None:
            self.player.fighting, self.player.count = True, 0
            self.note(what, detail=f"{regs[0] & NONE:X}")
        return noted

    def say(self, where: int, but: tuple[int, ...] = ()) -> Callable[[Machine, list[int]], None]:
        """A text that is drawn; ``but`` names the calls below a function that is heard itself."""
        def noted(vm: Machine, regs: list[int]) -> None:
            if not self.quiet and vm.lr() not in but:
                self.events.append(Event("say", len(self.draws), 0, text=vm.text(regs[where])))
        return noted

    # -- the screen --
    def also(self, address: int, action: Callable[[Machine, list[int]], None]) -> None:
        """``action`` before the hook that is there already."""
        there = self.vm.hooks.get(address)

        def both(vm: Machine, regs: list[int]) -> int | None:
            action(vm, regs)
            return there(vm, regs) if there else None
        self.vm.on(address, both)

    def on_screen(self) -> None:
        """Notes behind everything that writes a text; the call of the function tells a new picture from the next line."""
        code = self.vm.code
        writers = {*WRITERS, *PLAIN_WRITERS, 0x080B2C84}
        for function in {code.function(at) for at in range(BASE + 0x200, CODE_END, 2) if code.target(at) in writers} - writers:
            self.also(function, lambda _vm, _regs, function=function: self.calls.update((function,)))
        for address, (form, values) in WRITERS.items():
            self.also(address, lambda vm, regs, form=form, values=values: self.write(vm, filled(vm, vm.text(regs[form]), [regs[at] for at in values])))
        for address, at in PLAIN_WRITERS.items():
            self.also(address, lambda vm, regs, at=at: self.write(vm, vm.text(regs[at])))
        self.also(0x080B2C84, lambda vm, _regs: self.write(vm, vm.text(vm.u32(vm.sp()))))

    def write(self, vm: Machine, text: bytes) -> None:
        back = vm.lr()
        if self.quiet or self.sorting is not None or 0x080B1A68 <= back < 0x080B3C00:  # one writer calls another
            return
        function = vm.code.function(back)
        if function not in LISTS or not PAGE.fullmatch(text):
            self.drawn.append(Drawing(len(self.events), function, self.calls[function], text))

    def on_rand(self, vm: Machine, regs: list[int]) -> None:
        bound = regs[0] & NONE
        if bound and not self.quiet:
            self.draws.append(1 if self.picture else bound)

    def picture_starts(self, _vm: Machine, regs: list[int]) -> None:
        """``0x080215EC`` draws for the eye until its caller goes on; the storm (9) decides with a draw how many follow."""
        self.picture = regs[0] & NONE != 9

    def picture_ends(self, _vm: Machine, _regs: list[int]) -> None:
        self.picture = False

    def key_goes_down(self, _vm: Machine, _regs: list[int]) -> int:
        """``0x0807F7A0`` polls until a key goes down; the shortest wait has three polls."""
        if not self.quiet:
            self.draw(3)
        return 2

    def on_saved(self, vm: Machine, _regs: list[int]) -> None:
        self.note("saved", flash=bytes(vm.chip), detail=self.player.phase())

    def watches(self, vm: Machine, _regs: list[int]) -> None:
        """``0x08018F88`` has polled the keys after a computer's turn in a world without a player."""
        if self.player.takes_over():
            self.note("keys")
            self.taken = self.months
            vm.mu.reg_write(REGISTERS[0], 8)

    def sound(self, vm: Machine, regs: list[int]) -> int:
        """``0x08000380`` around the use of the chip: 0 stops the song."""
        if regs[0] & NONE == 0:
            vm.write(0x0200D851, b"\xFF")
        return 0

    def _hooks(self) -> None:
        vm, quick = self.vm, lambda result: lambda _vm, _regs: result
        by_r2 = lambda m, regs: (m.text(regs[2]), ())
        for owner in (0x080BC7CC, 0x080BCA4C, 0x080AFDC0):
            self.on_prompt(owner, by_r2)
        self.on_prompt(0x080B1064, by_r2)
        self.on_prompt(0x080BFF08, lambda m, regs: (m.text(m.u32(m.sp() + 0x18)), tuple(
            m.text(m.u32(m.u32(m.sp() + 8) + 4 * at)) for at in range(m.u32(m.sp() + 4) & 0xFF))))
        self.on_prompt(0x080BF360, lambda m, regs: (b"", tuple(at for at in range(regs[3] & NONE) if m.u16(m.u32(m.sp()) + 2 * at))))
        vm.on(MENU, self.on_menu)
        vm.on(AMOUNT, self.on_amount)
        vm.on(0x080C2BEA, self.on_page)
        vm.on(0x0801BBBC, self.on_city)
        vm.on(0x08019142, self.on_cursor)
        vm.on(0x0801922A, lambda m, regs: m.goes_on(0x0801922E, self.city))
        self.on_key(0x080C20BC, "city page", 0)
        self.on_key(0x080C1A36, "war page", 1)
        vm.on(0x080AF594, self.list_named)
        vm.on(0x080AE62C, self.list_opens)
        vm.on(0x080C4FB4, lambda _vm, regs: setattr(self.player, "listed", regs[0]))
        vm.on(0x0801C518, self.treasures_open)
        vm.on(0x08018F8C, self.watches)

        vm.on(0x08071500, self.on_rand)
        vm.on(0x080215EC, self.picture_starts)
        for address in PICTURE_ENDS:
            vm.on(address, self.picture_ends)
        vm.on(0x0807F7A0, self.key_goes_down)
        vm.on(0x08034C36, lambda m, _regs: m.goes_on(0x08034CE4, 0))  # after round 30 the keys are polled for 0x168 pictures

        for address, where, but in (
            (0x080B1444, 0, ()), (0x080B01C0, 1, ()), (0x0801C8F0, 1, ()), (0x0807AA40, 0, ()), (0x08091160, 1, ()),
            (0x08021D08, 2, (0x0801C932, 0x0807AA8C, 0x0807AAA4, 0x080911CC)), (0x0806F2CC, 2, (0x08091230, 0x080BC19A)),
        ):
            vm.on(address, self.say(where, but))
        vm.on(0x0807A1F2, self.say(0))  # the last sentences, as 0x0807738C has built them

        for address, what, compared in (
            (0x0801A11C, "turns", False), (0x0807F508, "turns over", False), (0x0807F0E4, "month's end", False), (0x0807F4D4, "month", True),
            (0x0807F4BE, "restored", True), (0x0807F1E4, "battle over", True), (0x0807F0DC, "month battle over", True), (0x0807A4E4, "unified", False),
        ):
            vm.on(address, self.mark(what, compared=compared))
        vm.on(0x0807F1A4, self.battle("battle"))
        vm.on(0x0807F038, self.battle("month battle"))
        vm.on(0x080754C2, self.on_saved)
        vm.on(0x08075802, lambda _vm, regs: self.note("read", detail=str(regs[0] & NONE)))
        vm.on(0x0807F3E0, self.to_title)
        vm.on(0x08074F3C, self.lost)
        vm.on(0x080899B4, self.plants)
        vm.on(0x08089CBE, self.plants)

        # hardware and pictures
        for address in (*PICTURES, 0x08079F84, 0x0806F9A4, 0x080B6118, 0x08000BEC, 0x0807A07C):
            vm.on(address, quick(0))
        vm.on(0x08079DC8, quick(1))
        vm.on(0x08089CA0, self.tells)
        vm.on(0x08089CA4, self.told)
        vm.on(0x0807F6C4, lambda m, _regs: 0 if 0x0807A4E4 <= m.lr() < 0x0807A6F4 else None)  # the picture of a unified realm
        vm.on(0x08000380, self.sound)
        self.on_screen()
        vm.on(0x080B60B8, lambda m, _regs: int(m.lr() in (0x0802ECE6, 0x0802ED7E, 0x0802EDC4) and m.u8(0x0200D851) != 0xFF))  # a song plays on

    def list_named(self, vm: Machine, _regs: list[int]) -> None:
        at = vm.u32(vm.sp() + 4)
        self.list_text = vm.text(at) if at else b""

    def list_opens(self, vm: Machine, _regs: list[int]) -> None:
        if vm.lr() != 0x080AF71A:  # 0x0804F0AE and 0x080B8640 give no words
            self.list_text = b""
        self.sorted = False

    def treasures_open(self, vm: Machine, regs: list[int]) -> None:
        self.treasures = tuple(vm.text(vm.u32(regs[1] + 4 * at)) for at in range(regs[0] & NONE))

    def lost(self, _vm: Machine, _regs: list[int]) -> None:
        """``0x08074F3C``: the last player has lost."""
        self.note("game over", memory=self.sections())
        raise Ends("game over")


# ---- the table -------------------------------------------------------------------------------------------------------
def rows_of(asked: Question) -> str:
    """What the player can choose from."""
    if asked.kind in ("list", "lines", "icons", "rulers", "cities", "treasures", "areas"):
        return table.rows_hash(table.with_key(asked.options, bool(asked.mask & 2)))
    if asked.kind in ("city", "amount", "sort"):
        return table.rows_hash(asked.options)
    if asked.kind == "cell":  # whether the B key and START count
        return table.rows_hash((asked.mask >> 1 & 1, asked.mask >> 3 & 1))
    if asked.kind in ("target", "browse"):  # 0x080BCC28: every other key is a way back
        return table.rows_hash((asked.mask >> 1 & 1,))
    return table.rows_hash((asked.size, asked.mask >> 1 & 1))


def filled(vm: Machine, form: bytes, first: list[int]) -> bytes:
    """What ``0x080B3578`` makes of a text with ``%`` in it; the values behind the registers are taken from the stack."""
    values = iter([*first, *struct.unpack("<8I", vm.read(vm.sp(), 32))])

    def one(sign: re.Match[bytes]) -> bytes:
        left, zero, width, short, kind = sign.groups()
        if kind == b"%":
            return kind
        value = next(values)
        if kind == b"s":
            word = vm.text(value)[:int(short) if short else None]
        elif kind in (b"d", b"u"):
            word = b"%d" % (value - (1 << 32) if kind == b"d" and value >> 31 else value)
        else:
            raise ValueError(f"the sign {sign[0]!r} of a text at {vm.lr():08X}")
        wide = int(width or 0)
        return word.ljust(wide) if left else word.rjust(wide, b"0" if zero else b" ")
    return SIGN.sub(one, form)


def pictures(drawn: list[Drawing], told: set[tuple[int, ...]]) -> list[table.Drawn]:
    """The different pictures among the texts: what one call of a function wrote, without the sentences that are told anyway."""
    calls: dict[tuple[int, int], list[str]] = {}
    for one in drawn:
        if tuple(table.letters_of(one.text)) not in told:
            calls.setdefault((one.function, one.call), []).extend(table.screen_words(one.text))
    return list(dict.fromkeys(table.Drawn(function, tuple(words)) for (function, _call), words in calls.items() if words))


Line = tuple[str, str, int, str, str, str, tuple[Any, ...]]  # the columns behind the name of the game; the last one is ``since``


def lines_of(tape: Recorder) -> list[Line]:
    """The rows of a game.  A question is a pair of its place and the rest of its word."""
    lines: list[Line] = []
    since: list[Any] = []
    last = running = done = shown = 0
    told: set[tuple[int, ...]] = set()
    for at, event in enumerate(tape.events):
        while done < event.draws:
            running = table.bounds_hash(running, tape.draws[done])
            done += 1
        if event.what == "say":
            letters = table.letters_of(event.text)
            if letters:
                since.append("~" + table.sentence_word(letters))
                told.add(tuple(letters))
            continue
        begin, told = shown, told | ({tuple(table.letters_of(event.asked.text))} if event.asked else set())
        while shown < len(tape.drawn) and tape.drawn[shown].at <= at:
            shown += 1
        since += pictures(tape.drawn[begin:shown], told)
        told = set()
        if event.what == "sort":
            since.append(f"^{base36(event.answer)}.{rows_of(event.asked)}")
        elif event.what == "ask":
            asked = event.asked
            calls = tuple((back - 4, tape.vm.code.function(back)) for back in asked.back)
            answer = base36(event.answer) + (f":{base36(event.officer)}" if event.officer is not None else "")
            drawn = base36(event.draws - last) if event.draws != last else ""
            since.append(((asked.kind, calls), f".{table.text_hash(asked.text)}.{rows_of(asked)}.{answer}.{drawn}.{table.bounds_word(running) if drawn else ''}"))
            last = event.draws
        else:
            memory = table.flash_word(event.flash) if event.flash else table.memory_word(event.memory) if event.memory else ""
            lines.append((event.what, event.detail, event.draws, table.bounds_word(running), f"{event.seed:08X}", memory, tuple(since)))
            since, last = [], event.draws
    if since:
        raise ValueError("the tape has no end")
    return lines


def name_of(game: Recipe) -> str:
    return f"{game.number}-{game.kind}"


def founders(people: str) -> bytes:
    """The cartridge that such a game begins with."""
    from rom_free_csv_runtime.new_game_audit import cartridge_of
    return cartridge_of(people)


def record(numbers: tuple[int, ...], blocks: bool = False) -> list[tuple[str, list[Line], set[tuple[int, int]], str]]:
    """Play games of which each one may need the cartridge of one before it; ``blocks`` counts the code that runs."""
    rom, chips, done = find_rom().read_bytes(), {}, []
    for number in numbers:
        game, seen = recipe(number), set()
        if game.after >= 0 and game.after not in chips:
            raise ValueError(f"game {number} needs the cartridge of game {game.after}")
        cartridge = founders(game.people) if game.people else chips.get(game.after, BLANK)
        tape = Recorder(rom, game, cartridge, seen if blocks else None, 15000 if game.gives else 6000).play()
        chips[number] = bytes(tape.vm.chip)
        lines = lines_of(tape)
        if game.after >= 0 or game.people:
            lines.insert(0, ("cartridge", f"people {game.people}" if game.people else name_of(recipe(game.after)), 0, "", "0", table.flash_word(cartridge), ()))
        done.append((name_of(game), lines, seen, tape.why))
    return done


def groups(numbers: list[int]) -> list[tuple[int, ...]]:
    """Games that hand on a cartridge belong together."""
    found: dict[int, list[int]] = {}
    root: dict[int, int] = {}
    for number in numbers:
        root[number] = root[recipe(number).after] if recipe(number).after >= 0 else number
        found.setdefault(root[number], []).append(number)
    return [tuple(group) for group in found.values()]


def write(games: list[tuple[str, list[Line], set[tuple[int, int]], str]], folder: Path) -> None:
    places: dict[Any, str] = {}
    screens: dict[table.Drawn, str] = {}

    def word_of(word: Any) -> str:
        if isinstance(word, table.Drawn):
            return "#" + screens.setdefault(word, base36(len(screens)))
        return word if isinstance(word, str) else places.setdefault(word[0], base36(len(places))) + word[1]

    with (folder / table.TABLE.name).open("w", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle, lineterminator="\n")
        out.writerow(table.COLUMNS)
        for name, lines, _seen, _why in games:
            for what, detail, draws, bounds, seed, memory, since in lines:
                out.writerow((name, what, detail, draws, bounds, seed, memory, " ".join(map(word_of, since))))
    with (folder / table.PLACES.name).open("w", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle, lineterminator="\n")
        out.writerow(("place", "kind", "calls"))
        for (kind, calls), place in places.items():
            out.writerow((place, kind, " ".join(f"{call - 0x08000000:05X}/{function - 0x08000000:05X}" for call, function in calls)))
    with (folder / table.SCREENS.name).open("w", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle, lineterminator="\n")
        out.writerow(("screen", "function", "words"))
        for (function, words), screen in screens.items():
            out.writerow((screen, f"{function:08X}", " ".join(words)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("numbers", nargs="*", type=int, help="numbers of games, with those whose cartridge they need; the chosen ones without it")
    parser.add_argument("--output", type=Path, default=table.ROOT, help="folder of the three tables")
    parser.add_argument("--jobs", type=int, default=1, help="games at the same time")
    parser.add_argument("--blocks", type=Path, help="write the code that ran for each game into this file (three times slower)")
    args = parser.parse_args()
    try:
        ready()
    except gba_local_files.LocalFileMissing as missing:
        return gba_local_files.finish("gba_build_recorded_games", "", (gba_local_files.left_out("the tables of the recorded games, nothing was written", missing),), ())
    numbers = sorted({number for asked in args.numbers or CHOSEN for number in (asked, recipe(asked).after) if number >= 0})
    with multiprocessing.Pool(args.jobs) as pool:
        played = pool.imap_unordered(functools.partial(record, blocks=args.blocks is not None), groups(numbers), chunksize=1)
        done = {game[0]: game for group in played for game in group}
    games = [done[name_of(recipe(number))] for number in numbers]
    for name, lines, _seen, why in games:
        kinds = Counter(line[0] for line in lines)
        asked = sum(isinstance(word, tuple) and not isinstance(word, table.Drawn) for line in lines for word in line[6])
        print(f"{name}: {kinds['month']} months, {kinds['battle'] + kinds['month battle']} battles, {kinds['saved']} saves, {asked} questions, {lines[-1][2]} draws, ends with {why}")
    write(games, args.output)
    if args.blocks:
        write_blocks(args.blocks, {name: seen for name, _lines, seen, _why in games})
    return gba_local_files.finish("gba_build_recorded_games", f"{len(games)} games written", (), ())


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_build_recorded_games", main))
