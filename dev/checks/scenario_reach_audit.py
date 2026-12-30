"""What each of the six scenarios can reach: ``docs/ROM_SCENARIO_REACH.csv``.

The table has a row for every event, command, special force, kind of battle, ending and family of screens, and one for every function of the ROM
that reads the scenario, the mode or the level.  ``rule`` is where Python does it: ``module.function``, with ``@text`` the lines of it that hold
the text, with ``?name=value`` only while that local name has the number or is the function of that name, with ``?word`` only while a test of
``PLACES`` holds; several are parted by blanks, and one of them is enough.  ``limit`` is the part of the ROM's condition that numbers of the scenario decide, in the words of ``LIMITS``.

A cell of a scenario, a mode or a level says one of four things:

- ``见 GAME``: this recorded game runs the rule there; the audit plays it beside the ROM's record until it has seen it
- ``晚 GAME``: this one does too, but only after more than ``LONGEST`` seconds of play; ``--late`` plays it
- ``可 WHY``: the condition can become true there, though no recorded game shows it
- ``否 WHY``: it cannot

The audit computes every WHY from ``game_data`` and ``limit`` and compares it.  The columns of modes and levels are empty where the ROM reads neither.
A row that can come in some scenario needs a game that shows it.

    scenario_reach_audit.py [--rows WORD ...] [--jobs N] [--late] [--write]

``--jobs`` is half of the processors when nothing is said.  ``--write`` plays all games to their ends, chooses the cheapest ones that show
everything, and writes the cells.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import functools
import importlib
import io
import math
import multiprocessing
import os
import re
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
import audit_result  # noqa: E402
import run_game  # noqa: E402

run_game._install_package_shell()
commands = importlib.import_module(f"{run_game.PKG}.game.commands")
battle_orders = importlib.import_module(f"{run_game.PKG}.data.battle_orders")
battle_player = importlib.import_module(f"{run_game.PKG}.data.battle_player")
battle_records = importlib.import_module(f"{run_game.PKG}.data.battle_records")
data = importlib.import_module(f"{run_game.PKG}.data.csv_game_data")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")

TABLE = ROOT.parent / "docs" / "ROM_SCENARIO_REACH.csv"
SCREENS = ROOT.parent / "docs" / "ROM_SCREENS.csv"
FIXED = ("family", "item", "address", "rule", "condition", "limit")
YEARS = ("189", "194", "201", "208", "221", "235")
CELLS = (*YEARS, "史実", "仮想", "通常", "上級")
COLUMNS = (*FIXED, *CELLS)
SCREEN_FAMILY = "画面"
SCREEN_RULES = {  # screens for which ROM_SCREENS.csv names only what prints them: who opens them
    "080C41C0 080C4694": "commands._gba_council_launch_0808f1d8@'branch': 'player_city_080afa4c'",
}
SCREEN_LIMITS = {"080C87F0": "当前城不交战"}
EVENTS = (  # the functions that show the pages of the historic events
    "_letter_0807b74c", "_xu_shu_0807b7bc", "_first_visit_0807c5a0", "_second_visit_0807c6ac", "_third_visit_0807c7ac", "_diao_chan_0807dcf8", "_emperor_0807de8c", "_coalition_0807ef60",
)

# the only functions of the ROM that read the scenario 0x02013505, the mode (bit 0x10 of 0x02013500) and the level (0x08070CE4)
SCENARIO_READERS = (
    "08086D6C", "0808A084", "08075214", "08086C8C", "0808458C", "08008A30", "0806A790", "0806A744", "08070F40", "0801E1E0", "0807C380", "0807C7AC", "0807A238",
)
MODE_READERS = ("08009120", "0800921C", "08009288", "080512F8", "08069F28", "0806A1E8", "0807A238", "0807A3B0", "0808937C", "0808BD3C")
LEVEL_READERS = (
    "08005F6C", "0800C244", "08012B74", "08012EA4", "08013C30", "08015694", "08016AD0", "08016DF4", "08017AC4", "08017D30", "08018798", "0801C9F8",
    "08034028", "08052EF4", "080534B0", "08056858", "080699F8", "08075214", "0808A084", "080AB27C", "080AB43C", "080ACAEC",
)
READERS = {"读剧本号的函数": SCENARIO_READERS, "读模式的函数": MODE_READERS, "读难度的函数": LEVEL_READERS}
PHASES = {  # what the end of a month calls in turn
    "每月事件": (  # 0x08064ECC, and 0x08063CF0 for each city
        "08063CF0", "08063630", "08063878", "08063AB4", "08063FF4", "08064774", "08064E80", "0801EF64", "08064AE4", "08064CD4", "08064D34", "080912CC", "08064EF4",
    ),
    "每季事件": (  # 0x08069A9C
        "0806632C", "08066C54", "080675AC", "080678E8", "08067D28", "08067D98", "08068370", "080687FC", "08068B30", "08068F6C", "08069000", "080691B0",
        "080692FC", "08069344", "080695C8", "08069644", "080699F8",
    ),
    "每年一月": ("08069AF4", "08069E2C", "08069E94", "0806A790", "0806A920", "0806A9D4"),  # 0x0806AA30
    "历史事件": ("0807DC68", "0807DCF8", "0807DE8C", "0807EF60"),  # 0x0807EFDC
}
MONTH = {"commands": "_gba_month_run_08062f38", "month_events": "special_events"}  # where the runtime does them
SPEAKERS = {  # they show a sentence of the month and hold no event of their own
    "_gba_keep_lines", "_gba_month_show_080b1540", "_play", "_message",
}
SENTENCES = r"\b(%s)\(" % "|".join(SPEAKERS - {"_message"})


# ---- the rules -------------------------------------------------------------------------------------------------------
class Rule(NamedTuple):
    function: str  # module.function, module.Class.method or module.function.inner
    text: str
    test: str


def rules_of(text: str) -> list[Rule]:
    """The rules of a cell; a rule begins behind a blank with ``module.function``."""
    found = []
    for part in re.split(r" (?=[a-z_]+\.[A-Za-z_])", text):
        head, _, test = part.rpartition("?") if re.search(r"\?[a-z_]+\d?(=\w+)?$", part) else (part, "", "")
        function, _, words = (head or part).partition("@")
        found.append(Rule(function, words, test))
    return found


@functools.cache
def lines_of(module: str) -> list[str]:
    path = game_folder.source(module)
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


@functools.cache
def body_of(function: str) -> range:
    """The lines of a function, its ``def`` first; empty when the runtime does not define it."""
    module, *names = function.split(".")
    lines, inside, column = lines_of(module), range(len(lines_of(module))), 0
    for name in names:
        start = next((at for at in inside if re.match(r" {%d,}(?:async )?(?:def|class) %s\b" % (column, re.escape(name)), lines[at])), None)
        if start is None:
            return range(0)
        column = len(lines[start]) - len(lines[start].lstrip()) + 1
        # the lines of a signature that ends at the left edge belong to it
        opened = next(at for at in range(start, len(lines)) if lines[at].rstrip().endswith(":"))
        ends = next((at for at in range(opened + 1, len(lines)) if lines[at].strip() and len(lines[at]) - len(lines[at].lstrip()) < column), len(lines))
        inside = range(start, ends)
    return range(inside.start + 1, inside.stop + 1)


def places_of(rule: Rule) -> list[int]:
    """The lines at which a rule is seen."""
    lines = lines_of(rule.function.partition(".")[0])
    return [line for line in body_of(rule.function) if rule.text in lines[line - 1]] if rule.text else list(body_of(rule.function)[:1])


# ---- tests of a rule -------------------------------------------------------------------------------------------------
def _city_work(names: dict[str, Any]) -> bytes:
    return battle_records.city_work(names["state"])


def _humans(names: dict[str, Any]) -> tuple[bool, bool]:
    """Whether the city's side and the other one belong to players."""
    state = names["state"]
    owner = commands.gba_city_owner_force_080a8960(state, battle_records.city_0200f457(state))
    return owner in range(0x15) and commands.gba_force_human_by_id_080615d0(state, owner) != 0, battle_records.cached_human_080401f4(state, 3)


NAVAL = range(0x13, 0x16)  # the numbers of the three maps on the water, 0x0803EF78
PLACES: dict[str, Callable[[dict[str, Any]], bool]] = {
    "attacker": lambda names: _humans(names)[1],
    "defender": lambda names: _humans(names)[0],
    "both": lambda names: _humans(names) == (True, True),
    "neither": lambda names: _humans(names) == (False, False),
    "computer": lambda names: commands._gba_human_officer_08009070(names["state"], names["ruler"]) == 0,
    "empty": lambda names: commands._gba_city_is_free_080aa7c8(names["state"], names["run"]["city"]) != 0,
    "tribes": lambda names: commands._gba_request_tribes(names["state"]) != (),
    "leaves": lambda names: commands._gba_loyalty_08006fc8(names["state"], names["officer"]) < 9 + 20,  # 0x08064F0C
    "castle": lambda names: _city_work(names)[0x10] == 0,
    "field": lambda names: _city_work(names)[0x10] != 0,
    "naval": lambda names: _city_work(names)[0x10] != 0 and _city_work(names)[0x0C] in NAVAL,
    **{f"weather{number}": lambda names, number=number: _city_work(names)[0x0D] == number for number in range(5)},
}


def holds(test: str, names: dict[str, Any]) -> bool:
    name, equal, value = test.partition("=")
    if not equal:
        return PLACES[name](names)
    return names[name].__name__ == value if callable(names[name]) else names[name] == int(value, 0)


# ---- the numbers of a scenario ---------------------------------------------------------------------------------------
class Scenario:
    """What ``game_data`` says of one scenario before its first month."""

    def __init__(self, number: int) -> None:
        folder = data._asset_dir()
        head = data._read_rows(folder / "scenarios.csv")[number]
        self.number, self.year, self.month = number, int(head["year:u16"]), int(head["month:u8"]) + 1  # the first turn is that of the month behind it
        self.forces = int(head["forces:u16"])
        words = [int(word) for word in head["items:u16*64"].split()]
        self.treasures = {slot: words[2 * slot] for slot in range(32)}  # treasure -> officer, 65535 for none
        self.officers = data._read_rows(folder / f"scenarios/scenario_{number}_officers.csv")
        self.cities = data._read_rows(folder / f"scenarios/scenario_{number}_cities.csv")
        records, years = data.read_annual_appearance_tables(number)
        self.arrivals = [(100 + year, records[20 * at:20 * at + 20]) for at, year in enumerate(years)]
        self.people = {int(row["profile_id"]): row for row in data._read_rows(folder / "profiles.csv")}
        self.names = {int(row["city_id"]): row["name_ja:text5"] for row in data._read_rows(folder / "static_cities.csv")}

    @staticmethod
    def role(row: dict[str, str]) -> int:
        return int(row["office:x16"], 16) & 15

    def holds_role(self, *roles: int) -> list[dict[str, str]]:
        return [row for row in self.officers if self.role(row) in roles]

    def person(self, key: int, until: int = 9999) -> tuple[bool, str]:
        """Whether somebody with this profile key is in the world by a year, and where."""
        numbers = [number for number, person in self.people.items() if int(person["key:u16"]) == key]
        stride = data._profile.GBA_PROFILE_STRIDE
        name = data._profile.decode_gba_cp932_text(data.read_profile_table_082095c0()[numbers[0] * stride:numbers[0] * stride + 9])
        for row in self.officers:
            if int(row["profile:u16"]) in numbers and self.role(row) != 7:
                return True, f"{name}在城 {row['city:u8']}（身份 {self.role(row)}）"
        for year, record in self.arrivals:
            if int.from_bytes(record[0x12:0x14], "little") in numbers and year <= until:
                return True, f"{name} {year} 年登场"
        return False, f"没有{name}"

    def owned(self) -> dict[int, int]:
        """The rulers with cities, and how many."""
        found: dict[int, int] = defaultdict(int)
        for city in self.cities:
            if int(city["force:u8"]) != 0xFF:
                found[int(city["force:u8"])] += 1
        return dict(found)

    def able(self, bit: int) -> tuple[int, int]:
        """How many know a skill at the start, and how many of those who arrive."""
        now = sum(int(row["abilities:x32"], 16) >> bit & 1 for row in self.officers if self.role(row) != 7)
        return now, sum(int.from_bytes(record[0x0C:0x10], "little") >> bit & 1 for _year, record in self.arrivals)

    @functools.cached_property
    def emperors(self) -> set[int]:
        """The officers whom the start marks as emperor, ``0x08086C8C``."""
        state = scenario_data.build_scenario(self.number)
        return {int(row["officer_id"]) for row in self.officers if state.get_officer(int(row["officer_id"])).gba_runtime_a_raw_record[0x0F] & 0x10}


scenario = functools.cache(Scenario)


# ---- the limits ------------------------------------------------------------------------------------------------------
Why = tuple[bool, str]


def _month(word: str) -> tuple[int, int]:
    year, month = word.split("/")
    return int(year), int(month)


def _date(world: Scenario, words: list[str]) -> Why:
    last = max(_month(word) for word in words)
    if (world.year, world.month) <= last:
        return True, f"开局 {world.year} 年 {world.month} 月，{last[0]} 年 {last[1]} 月还没有到"
    return False, f"开局 {world.year} 年 {world.month} 月，已过 {last[0]} 年 {last[1]} 月"


def _until(world: Scenario, words: list[str]) -> Why:
    year, month = _month(words[0])
    left = 12 * (year - world.year) + month - world.month + 1
    return (True, f"开局后还有 {left} 个月，到 {year} 年 {month} 月为止") if left > 0 else (False, f"开局 {world.year} 年 {world.month} 月，已过 {year} 年 {month} 月")


def _people(world: Scenario, words: list[str]) -> Why:
    found = [world.person(int(word, 16)) for word in words]
    missing = [text for there, text in found if not there]
    return not missing, "、".join(missing or [text for _there, text in found])


def _emperors(world: Scenario, _words: list[str]) -> Why:
    count = len(world.emperors)
    return count > 0, f"开局有 {count} 名皇帝" if count else "开局没有皇帝，0x08086C8C 只认剧本 5 和 6"


def _emperor(world: Scenario, words: list[str]) -> Why:
    """An emperor unifies the land; behind him stand ``KEY FIRST LAST`` for a sentence that asks for a man and for scenarios."""
    if not words:
        if world.emperors:
            return True, f"开局有 {len(world.emperors)} 名皇帝，继承人也是皇帝"
        return True, "玩家可以在洛陽迎帝得到标记，继承人也有"
    why = []
    for key, first, last in zip(*[iter(words)] * 3, strict=True):
        there, text = world.person(int(key, 16))
        level = int(first) <= world.number + 1 <= int(last)
        if there and level:
            return True, text
        why.append(text if level else f"{text}，但句子只在剧本 {first}" + ("" if first == last else f" 至 {last}"))
    return False, "；".join(why)


def _no_emperor(world: Scenario, words: list[str]) -> Why:
    """A ruler with this key and without the mark."""
    there, text = world.person(int(words[0], 16))
    numbers = {number for number, person in world.people.items() if int(person["key:u16"]) == int(words[0], 16)}
    marked = any(int(row["profile:u16"]) in numbers and int(row["officer_id"]) in world.emperors for row in world.officers)
    return (False, f"{text}，开局就是皇帝") if marked else (there, text)


def _arrivals(world: Scenario, words: list[str]) -> Why:
    records = [record for _year, record in world.arrivals]
    if words:
        records = [record for record in records if int(world.people[int.from_bytes(record[0x12:0x14], "little")]["parent:u16"]) != 0xFFFF]
    return bool(records), f"年表有 {len(records)} 名{'有父亲的' if words else ''}人物"


def _skill(world: Scenario, words: list[str]) -> Why:
    now, later = world.able(int(words[0]))
    if now or later:
        return True, f"开局 {now} 人会，年表里 {later} 人会"
    return len(words) > 1, "开局和年表里都没有人会" + ("；登録武将可以会，在每个剧本里都能登场" if len(words) > 1 else "")


def _registered(world: Scenario, _words: list[str]) -> Why:
    return True, f"开局选登録武将登场，年龄从 {world.year} 年算起，满 15 岁的一月登场"


def _treasures(world: Scenario, words: list[str]) -> Why:
    held = {int(word): world.treasures[int(word)] for word in words} if words else {slot: who for slot, who in world.treasures.items() if who != 0xFFFF}
    if not words:
        return bool(held), f"开局 {len(held)} 件宝物有主"
    return True, "，".join(f"宝物 {slot} {'无主' if who == 0xFFFF else f'在武将 {who} 手里'}" for slot, who in held.items())


def _lost_treasures(world: Scenario, _words: list[str]) -> Why:
    count = sum(who == 0xFFFF for who in world.treasures.values())
    return count > 0, f"开局 {count} 件宝物无主"


def _empty(world: Scenario, _words: list[str]) -> Why:
    count = sum(int(city["force:u8"]) == 0xFF for city in world.cities)
    return True, f"开局有 {count} 座无主的城" + ("" if count else "，弃城后才有")


def _two_cities(world: Scenario, _words: list[str]) -> Why:
    count = sum(cities > 1 for cities in world.owned().values())
    return True, f"开局 {count} 名君主有两座以上的城"


def _free(world: Scenario, _words: list[str]) -> Why:
    return True, f"开局 {len(world.holds_role(5))} 名在野、{len(world.holds_role(6))} 名未发现的武将"


def _rulers(world: Scenario, _words: list[str]) -> Why:
    return world.forces > 1, f"可选的君主有 {world.forces} 名"


def _slots(world: Scenario, _words: list[str]) -> Why:
    return True, f"开局用了 21 个势力号中的 {world.forces} 个"


def _technology(world: Scenario, words: list[str]) -> Why:
    best = max(world.cities, key=lambda city: int(city["technology:u8"]))
    return True, f"开局技术最高的是{world.names[int(best['city_id'])]}的 {best['technology:u8']}，投资可到 {words[0]}"


def _river(world: Scenario, _words: list[str]) -> Why:
    owner = {int(city["city_id"]): int(city["force:u8"]) for city in world.cities}
    pairs = [(one, other) for other, ones in ((26, (27, 41)), (32, (31, 35)), (36, (25, 26, 28))) for one in ones]
    hostile = [f"{one} 对 {other}" for one, other in pairs if owner[one] != owner[other] and 0xFF not in (owner[one], owner[other])]
    return True, f"开局在 {'、'.join(hostile)} 之间有敌国" if hostile else "开局水路两边没有敌国，城易手后才有"


def _tribes(_world: Scenario, _words: list[str]) -> Why:
    return True, "四个异民族在每个剧本里都有"


def _open_city(_world: Scenario, _words: list[str]) -> Why:
    return False, "交战的城不会成为当前城：全部的城都交战就没有回合（0x08062B94），开菜单、战后和换城只取没有交战的城（0x080ACD28、0x080623BC、0x08019CB6、0x080ACF70）"


def _heir(world: Scenario, _words: list[str]) -> Why:
    """``0x08064F0C`` compares rand(10) + 20 with (old loyalty + 100 - distance / 2) / 2 of ``0x08009F88``; nobody is farther away than the ring allows."""
    ring = {*range(1, 151), *(int(person["compatibility:u8"]) for person in world.people.values())}  # registered people have 1 to 150
    far = max(min(abs(one - other), 150 - abs(one - other)) for one in ring for other in ring)
    least, most = (0 + 100 - far // 2) // 2, 10 - 1 + 20
    return least < most, f"相性最远相差 {far}，即位以后的忠诚至少 {least}，与它比较的 rand(10)+20 至多 {most}"


LIMITS: dict[str, Callable[[Scenario, list[str]], Why]] = {
    "日期": _date, "到": _until, "人物": _people, "开局皇帝": _emperors, "皇帝": _emperor, "非皇帝": _no_emperor, "年表": _arrivals, "能力": _skill, "登録武将": _registered,
    "宝物": _treasures, "无主宝物": _lost_treasures, "无主城": _empty, "两座城": _two_cities, "在野": _free, "多名君主": _rulers, "空势力": _slots, "技术": _technology,
    "水路": _river, "异民族": _tribes, "当前城不交战": _open_city, "即位的忠诚": _heir,
}
# words for the columns of modes and levels, and for rows in front of the choice of a scenario
MARKS = {"读模式", "读难度", "只限史実", "只限仮想", "只限上級", "开局前", "新局"}
ONLY = {"只限史実": "仮想", "只限仮想": "史実", "只限上級": "通常"}
ANY = "条件只看当时的状态"


def limits_of(text: str) -> list[list[str]]:
    return [part.split() for part in text.split("；") if part]


def why(limit: str, cell: str) -> tuple[bool, str] | None:
    """Whether the condition of a row can become true in the scenario, the mode or the level of a cell; ``None`` for a cell that stays empty."""
    parts = limits_of(limit)
    marks = {part[0] for part in parts} & MARKS
    if cell in YEARS:
        if "开局前" in marks:
            return True, "在选剧本之前"
        if "新局" in marks:
            return True, "开局的画面每个剧本都一样"
        reasons = [LIMITS[part[0]](scenario(YEARS.index(cell)), part[1:]) for part in parts if part[0] not in MARKS]
        if not all(can for can, _text in reasons):
            return False, "；".join(text for can, text in reasons if not can)
        return True, "；".join(text for _can, text in reasons) or ANY
    first, second = ("史実", "仮想") if cell in ("史実", "仮想") else ("通常", "上級")
    if any(ONLY.get(mark) == cell for mark in marks):
        return False, f"ROM 在{cell}时不走这里"
    if marks & {"读模式" if first == "史実" else "读难度"} or any(ONLY.get(mark) in (first, second) for mark in marks):
        return True, ANY
    return None


# ---- seeing ----------------------------------------------------------------------------------------------------------
class Enough(BaseException):
    """Everything that was asked of a game has been seen."""


class Hit(NamedTuple):
    row: int
    cells: frozenset[str]
    seconds: float


class Watch:
    """Hears where the runtime goes while a game is played: ``sys.monitoring`` tells of the lines of the rules only."""

    TOOL = 3
    # behind these the scenario, the mode or the level is another one
    ANEW = {("new_game.py", "set_up_080898a2"), ("new_game.py", "_start_080899b4"), ("cartridge_save.py", "_seats_and_names"), ("cartridge_save.py", "restore_080755cc")}

    def __init__(self, rows: dict[int, str], titles: Iterable[int] = ()) -> None:
        self.titles = set(titles)  # rows in front of the choice of a scenario
        self.starts: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
        self.lines: dict[tuple[str, str], dict[int, list[tuple[int, str]]]] = defaultdict(lambda: defaultdict(list))
        for row, text in rows.items():
            for rule in rules_of(text):
                module, _, name = rule.function.partition(".")
                if rule.text:
                    for line in places_of(rule):
                        self.lines[f"{module}.py", name][line].append((row, rule.test))
                else:
                    self.starts[f"{module}.py", name].append((row, rule.test))
        self.known: dict[Any, tuple[str, str] | None] = {}
        self.began, self.hits, self.wanted = 0.0, [], None
        self.heard: set[tuple[int, frozenset[str]]] = set()

    def __enter__(self) -> Watch:
        events = sys.monitoring.events
        sys.monitoring.use_tool_id(self.TOOL, "scenario reach")
        sys.monitoring.register_callback(self.TOOL, events.PY_START, self._starts)
        sys.monitoring.register_callback(self.TOOL, events.LINE, self._line)
        sys.monitoring.set_events(self.TOOL, events.PY_START)
        return self

    def __exit__(self, *_error: object) -> None:
        sys.monitoring.set_events(self.TOOL, 0)
        for code in self.known:
            sys.monitoring.set_local_events(self.TOOL, code, 0)
        sys.monitoring.free_tool_id(self.TOOL)

    def begin(self, wanted: set[tuple[int, str]] | None = None) -> None:
        """A new game; ``wanted`` holds what it has to show, as rows with cells."""
        self.began, self.hits, self.heard, self.wanted = time.process_time(), [], set(), wanted
        sys.monitoring.restart_events()

    def _place(self, code: Any) -> tuple[str, str] | None:
        if code not in self.known:
            path = Path(code.co_filename)
            place = (path.name, code.co_qualname.replace(".<locals>", ""))
            self.known[code] = place if path.parent in (ROOT, game_folder.GAME) and (place in self.starts or place in self.lines or place in self.ANEW) else None
            if self.known[code] and place in self.lines:
                sys.monitoring.set_local_events(self.TOOL, code, sys.monitoring.events.LINE)
        return self.known[code]

    def _starts(self, code: Any, _offset: int) -> object:
        place = self._place(code)
        if place is None:
            return sys.monitoring.DISABLE
        if place in self.ANEW:
            sys.monitoring.restart_events()
            self.heard.clear()
        rules = self.starts.get(place, ())
        done = [self._seen(row, test, sys._getframe(1)) for row, test in rules]
        return None if place in self.ANEW or not all(done) else sys.monitoring.DISABLE

    def _line(self, code: Any, line: int) -> object:
        place = self._place(code)
        rules = self.lines.get(place, {}).get(line, ()) if place else ()
        done = [self._seen(row, test, sys._getframe(1)) for row, test in rules]
        return sys.monitoring.DISABLE if all(done) else None

    def _seen(self, row: int, test: str, frame: Any) -> bool:
        if test and not holds(test, frame.f_locals):
            return False
        cells = frozenset(YEARS) if row in self.titles else self._where(frame)
        if (row, cells) not in self.heard:
            self.heard.add((row, cells))
            self.hits.append(Hit(row, cells, time.process_time() - self.began))
            if self.wanted is not None:
                self.wanted -= {(row, cell) for cell in cells}
                if not self.wanted:
                    raise Enough
        return True

    @staticmethod
    def _where(frame: Any) -> frozenset[str]:
        """The scenario, the mode and the level of the state that the function or one of its callers holds."""
        while frame is not None:
            names = frame.f_locals
            for name in ("state", "setup", "self", "game", "beside"):
                held = names.get(name)
                state = held if hasattr(held, "gba_scenario_header_raw") else getattr(held, "state", None)
                if hasattr(state, "gba_scenario_header_raw"):
                    raw = bytes(state.gba_global_02013500_raw)
                    flags, number = int.from_bytes(raw[:4], "little"), raw[5]
                    if not 1 <= number <= 6:
                        raise ValueError(f"0x02013505 is {number}")
                    return frozenset((YEARS[number - 1], "仮想" if flags & 0x10 else "史実", "上級" if flags & 0x600000 else "通常"))
            frame = frame.f_back
        raise ValueError("no state is at hand")


# ---- the games -------------------------------------------------------------------------------------------------------
class Played(NamedTuple):
    before: str  # the game whose cartridge it needs
    seconds: float
    hits: list[Hit]


@contextlib.contextmanager
def _quiet() -> Iterator[None]:
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def _recorded(names: list[str], watch: Watch, wanted: dict[str, set[tuple[int, str]]] | None) -> dict[str, Played]:
    audit = importlib.import_module("recorded_games_audit")
    recorded, done, plain = audit.table.read_games(), {}, audit.play
    for group in audit.groups(names, recorded):
        needed = {audit.before(recorded[name]) for name in group}

        def play(name: str, *rest: Any) -> Any:
            wishes = None if wanted is None else set(wanted.get(name, ()))
            if wishes and name in needed:
                wishes = None  # its cartridge is needed, so it goes on to its end
            watch.begin(wishes or None)
            try:
                return plain(name, *rest)
            except Enough:
                return None
            finally:
                done[name] = Played(audit.before(recorded[name]), time.process_time() - watch.began, watch.hits)
        audit.play = play
        try:
            for name, _counts, bad in audit.one(group):
                if bad:
                    raise AssertionError(f"recorded:{name} is not the game of the ROM: {bad}")
        finally:
            audit.play = plain
    return done


def _real(names: list[str], watch: Watch, _wanted: dict[str, set[tuple[int, str]]] | None) -> dict[str, Played]:
    audit = importlib.import_module("real_machine_audit")
    recorded, done, plain = audit.games(), {}, audit.play

    def play(rows: list[Any]) -> str:
        watch.begin()
        try:
            return plain(rows)
        finally:
            done[rows[0].game] = Played(rows[0].where if rows[0].what == "load" else "", time.process_time() - watch.began, watch.hits)
    chain = list(dict.fromkeys(name for wish in names for name in _chain(wish, lambda name: recorded[name][0].where if recorded[name][0].what == "load" else "")))
    arguments, sys.argv = sys.argv, ["real_machine_audit.py", "--games", *chain]
    audit.play = play
    try:
        with _quiet():
            failed = audit.main()
    finally:
        audit.play, sys.argv = plain, arguments
    if failed:
        raise AssertionError("a game of the real machine is another one")
    return done


def _chain(name: str, before: Callable[[str], str]) -> list[str]:
    chain = [name]
    while before(chain[0]):
        chain.insert(0, before(chain[0]))
    return chain


def _long(names: list[str], watch: Watch, wanted: dict[str, set[tuple[int, str]]] | None) -> dict[str, Played]:
    audit = importlib.import_module("long_game_audit")
    recorded, done = audit.games(), {}
    for name in names:
        watch.begin(None if wanted is None else set(wanted[name]))
        try:
            _name, _text, bad = audit.one((name, recorded[name], 0))
        except Enough:
            bad = ""
        done[name] = Played("", time.process_time() - watch.began, watch.hits)
        if bad:
            raise AssertionError(f"long:{name} is not the game of the ROM: {bad}")
    return done


def _title(names: list[str], watch: Watch, wanted: dict[str, set[tuple[int, str]]] | None) -> dict[str, Played]:
    audit = importlib.import_module("new_game_audit")
    cold, done = audit.cold_start(), {}
    for name in names:
        watch.begin(None if wanted is None else set(wanted[name]))
        with contextlib.suppress(Enough):
            audit.check(name, cold)
        done[name] = Played("", time.process_time() - watch.began, watch.hits)
    return done


KINDS: dict[str, Callable[..., dict[str, Played]]] = {"recorded": _recorded, "real": _real, "long": _long, "title": _title}


def all_games() -> dict[str, list[str]]:
    return {
        "recorded": list(importlib.import_module("recorded_games_audit").table.read_games()), "real": list(importlib.import_module("real_machine_audit").games()),
        "long": list(importlib.import_module("long_game_audit").games()), "title": list(importlib.import_module("new_game_audit").ROM_SESSIONS),
    }


def one(job: tuple[str, list[str], dict[str, set[tuple[int, str]]] | None, dict[int, str], set[int]]) -> tuple[str, dict[str, Played]]:
    """Games of one kind, one after the other."""
    kind, names, wanted, rules, titles = job
    with Watch(rules, titles) as watch:
        return kind, KINDS[kind](names, watch, wanted)


def play(jobs: list[tuple[Any, ...]], at_once: int) -> dict[str, Played]:
    if at_once > 1 and len(jobs) > 1:
        with multiprocessing.Pool(at_once) as pool:
            results = list(pool.imap_unordered(one, jobs, chunksize=1))
    else:
        results = [one(job) for job in jobs]
    return {f"{kind}:{name}": game for kind, games in results for name, game in games.items()}


# ---- the table -------------------------------------------------------------------------------------------------------
def read_table() -> list[dict[str, str]]:
    source = TABLE.read_bytes()
    if b"\r" in source or source.startswith(b"\xef\xbb\xbf"):
        raise AssertionError("the table has a carriage return or a byte order mark")
    header, *rows = csv.reader(io.StringIO(source.decode("utf-8")))
    if tuple(header) != COLUMNS:
        raise AssertionError(f"columns {header}")
    return [dict(zip(COLUMNS, row, strict=True)) for row in rows]


def screen_rows() -> list[dict[str, str]]:
    """The families of screens are those of ``docs/ROM_SCREENS.csv``, without the pages that only the hardware needs."""
    with SCREENS.open(encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if not row["screen"].startswith("只属于硬件")]
    found = []
    for row in rows:
        names = row["python"].split()
        # the words of an event are a table of month_events, which one of its functions names
        words = [name.partition(".")[2] for name in names if name.split(".")[0] == "month_events" and not body_of(name)]
        pages = [f"month_events.{function}@{word}" for word in words for function in EVENTS if places_of(Rule(f"month_events.{function}", word, ""))]
        rule = SCREEN_RULES.get(row["address"]) or " ".join(pages) or next(name for name in names if name.split(".")[0] != "game_loop" and body_of(name))
        before = rule.startswith("registered_officers.") or rule.partition(".")[2].startswith(("title_", "_choose_scenario"))
        found.append({"family": SCREEN_FAMILY, "item": row["screen"], "address": row["address"], "rule": rule, "condition": "",
                      "limit": "开局前" if before else SCREEN_LIMITS.get(row["address"], "")})
    return found


def table_faults(rows: list[dict[str, str]]) -> list[str]:
    """What is wrong with the table without playing."""
    faults, names = [], set()
    for row in rows:
        title = f"{row['family']}/{row['item']}"
        if title in names:
            faults.append(f"{title} stands twice")
        names.add(title)
        for rule in rules_of(row["rule"]):
            if not body_of(rule.function):
                faults.append(f"{title}: the runtime has no function {rule.function}")
            elif not places_of(rule):
                faults.append(f"{title}: {rule.function} has no line with {rule.text}")
            elif rule.test and "=" not in rule.test and rule.test not in PLACES:
                faults.append(f"{title}: no test {rule.test}")
        if any(not re.fullmatch(r"[0-9A-F]{8}", address) for address in row["address"].split()) or not row["address"]:
            faults.append(f"{title}: addresses {row['address']}")
        unknown = [part[0] for part in limits_of(row["limit"]) if part[0] not in LIMITS and part[0] not in MARKS]
        if unknown:
            faults.append(f"{title}: no limit {unknown}")
            continue
        for cell in CELLS:
            reason, text = why(row["limit"], cell), row[cell]
            if reason is None:
                if text:
                    faults.append(f"{title}, {cell}: the ROM reads neither mode nor level, but the cell says {text}")
            elif not reason[0]:
                if text != f"否 {reason[1]}":
                    faults.append(f"{title}, {cell}: {text or 'nothing'}, but it cannot come: {reason[1]}")
            elif not re.fullmatch(r"[见晚] (%s):\S+" % "|".join(KINDS), text) and text != f"可 {reason[1]}":
                faults.append(f"{title}, {cell}: {text or 'nothing'}, but it can come: {reason[1]}")
        if all(row[cell][:1] not in ("见", "晚") for cell in YEARS) and any(row[cell][:1] == "可" for cell in YEARS):
            faults.append(f"{title}: it can come, but no game shows it")
        if set(row["address"].split()) & set(SCENARIO_READERS) and not row["limit"] and row["family"] not in (*READERS, SCREEN_FAMILY):
            faults.append(f"{title}: its function reads the scenario, but the row has no limit")
    for family, addresses in (READERS | PHASES).items():
        held = [address for row in rows if row["family"] == family for address in row["address"].split()]
        if missing := set(addresses) - set(held):
            faults.append(f"{family} lacks {sorted(missing)}")
    faults += command_faults(rows) + month_faults(rows)
    screens = {row["item"]: row for row in screen_rows()}
    held = {row["item"]: row for row in rows if row["family"] == SCREEN_FAMILY}
    faults += [f"the screen {name} has no row; --write takes it" for name in screens.keys() - held.keys()]
    faults += [f"the screen {name} is not in {SCREENS.name}; --write lets it go" for name in held.keys() - screens.keys()]
    faults += [f"the screen {name} has other fixed columns than in {SCREENS.name}; --write takes them"
               for name in screens.keys() & held.keys() if any(screens[name][key] != held[name][key] for key in ("address", "rule", "limit"))]
    return faults


def month_faults(rows: list[dict[str, str]]) -> list[str]:
    """Every function that shows a sentence at the end of a month has a row."""
    bodies = {}
    for module in MONTH:
        lines = lines_of(module)
        starts = [at for at, line in enumerate(lines) if line.startswith(("def ", "class "))]
        for start, end in zip(starts, [*starts[1:], len(lines)]):
            bodies[f"{module}.{re.findall(r'\w+', lines[start])[1]}"] = "\n".join(lines[start + 1:end])
    homes = {name.partition(".")[2]: name for name in bodies}
    below, waiting = set(), [f"{module}.{root}" for module, root in MONTH.items()]
    while waiting:
        name = waiting.pop()
        if name not in below:
            below.add(name)
            waiting += {homes[word] for word in re.findall(r"\w+", bodies[name]) if word in homes}
    named = {rule.function for row in rows for rule in rules_of(row["rule"])}
    return [f"{name} shows a sentence at the end of a month and has no row" for name in sorted(below - named)
            if name.partition(".")[2] not in SPEAKERS and re.search(SENTENCES, bodies[name])]


CHAPTERS = {  # the menus of 0x081F7234 whose words are commands -> the family of their rows
    0x01: "玩家命令：軍事", 0x02: "玩家命令：人事", 0x04: "玩家命令：商人", 0x05: "玩家命令：計略", 0x03: "玩家命令：外交", 0x07: "玩家命令：君主", 0x0F: "玩家命令：情報", 0x06: "玩家命令：助言",
    0x08: "玩家命令：機能", 0x09: "没有城的君主", 0x14: "玩家命令：君主", 0x17: "玩家命令：君主", 0x0C: "玩家答复使者", 0x13: "玩家命令：人事", 0x15: "玩家命令：君主",
    0x18: "玩家命令：内政", 0x19: "每年一月", 0x1B: "玩家命令：計略", 0x1C: "战后处理", 0x1F: "玩家命令：計略", 0x20: "玩家命令：君主", 0x22: "玩家命令：人事",
}


def command_faults(rows: list[dict[str, str]]) -> list[str]:
    """Every word of the command menus, of the eleven orders on the battlefield and of the nine stratagems has a row."""
    menus = commands.GBA_MENU_WORDS_081F7234
    asked = [(family, word) for menu, family in CHAPTERS.items() for word in menus[menu]]
    asked += [("战斗命令", word) for word in battle_player.OWN_ORDERS]
    asked += [("野战计略", word) for word in battle_orders.STRATAGEMS]
    items = defaultdict(str)
    for row in rows:
        items[row["family"]] += f"{row['item']}\n"
    return [f"the command {word} has no row in {family}" for family, word in asked if word not in items[family]]


def wishes_of(rows: list[dict[str, str]], late: bool) -> dict[str, dict[str, set[tuple[int, str]]]]:
    """What each game has to show: kind -> game -> rows with cells."""
    wanted: dict[str, dict[str, set[tuple[int, str]]]] = {kind: defaultdict(set) for kind in KINDS}
    for number, row in enumerate(rows):
        for cell in CELLS:
            if row[cell][:1] == "见" or late and row[cell][:1] == "晚":
                kind, _, game = row[cell][2:].partition(":")
                wanted[kind][game].add((number, cell))
    return wanted


def titles_of(rows: list[dict[str, str]]) -> set[int]:
    return {number for number, row in enumerate(rows) if "开局前" in row["limit"]}


def jobs_of(names: dict[str, list[str]], wanted: dict[str, dict[str, set[tuple[int, str]]]] | None, rows: list[dict[str, str]]) -> list[tuple[Any, ...]]:
    """Games that hand on a cartridge stay together; every other one is a job of its own."""
    rules, titles = {number: row["rule"] for number, row in enumerate(rows)}, titles_of(rows)
    jobs = []
    for kind, games in names.items():
        if not games:
            continue
        groups: Iterable[Iterable[str]] = [games]
        if kind == "recorded":
            audit = importlib.import_module("recorded_games_audit")
            groups = audit.groups(games, audit.table.read_games())
        elif kind == "long":
            groups = [[name] for name in games]
        jobs += [(kind, list(group), None if wanted is None else wanted[kind], rules, titles) for group in groups]
    return jobs


def check(rows: list[dict[str, str]], at_once: int, late: bool) -> tuple[list[str], int, float]:
    """Play what the cells name; what is missing, the number of games, and their seconds."""
    wanted = wishes_of(rows, late)
    known = all_games()
    faults = [f"there is no game {kind}:{name}" for kind, games in wanted.items() for name in games if name not in known[kind]]
    if faults:
        return faults, 0, 0.0
    played = play(jobs_of({kind: [name for name in known[kind] if name in games] for kind, games in wanted.items()}, wanted, rows), at_once)
    for kind, games in wanted.items():
        for name, cells in games.items():
            seen = {(hit.row, cell) for hit in played[f"{kind}:{name}"].hits for cell in hit.cells}
            faults += [f"{rows[row]['family']}/{rows[row]['item']}, {cell}: {kind}:{name} does not run {rows[row]['rule']} there" for row, cell in sorted(cells - seen)]
    return faults, len(played), sum(game.seconds for game in played.values())


LONGEST = 60.0  # seconds of play for one game in the common run


def cover(played: dict[str, Played], rows: list[dict[str, str]]) -> dict[tuple[int, str], str]:
    """For every cell that some game shows ``见`` or ``晚`` with one game: again and again the one that shows the most for a second more of play."""
    firsts: dict[str, dict[tuple[int, str], float]] = {}
    for name, game in played.items():
        firsts[name] = {}
        for hit in game.hits:
            for cell in hit.cells:
                if (reason := why(rows[hit.row]["limit"], cell)) is None:
                    continue
                if not reason[0]:
                    raise AssertionError(f"{name} shows {rows[hit.row]['family']}/{rows[hit.row]['item']} in {cell}, which cannot come: {reason[1]}")
                at = game.seconds if name.startswith("real:") else hit.seconds
                firsts[name][hit.row, cell] = min(at, firsts[name].get((hit.row, cell), at))
    paid, chosen = dict.fromkeys(played, 0.0), {}
    for word, longest in (("见", LONGEST), ("晚", math.inf)):
        _choose(word, {name: {cell: at for cell, at in found.items() if at <= longest and cell not in chosen} for name, found in firsts.items()}, played, paid, chosen)
    return chosen


def _choose(word: str, firsts: dict[str, dict[tuple[int, str], float]], played: dict[str, Played], paid: dict[str, float], chosen: dict[tuple[int, str], str]) -> None:
    left = {cell for found in firsts.values() for cell in found}
    while left:
        best = (0.0, "", 0.0)
        for name, found in firsts.items():
            kind = name.partition(":")[0]
            chain = _chain(name.partition(":")[2], lambda game, kind=kind: played[f"{kind}:{game}"].before)[:-1]
            ahead = sum(played[f"{kind}:{game}"].seconds - paid[f"{kind}:{game}"] for game in chain)
            gained = 0
            for cell, at in sorted(found.items(), key=lambda item: item[1]):
                if cell in left:
                    gained += 1
                    best = max(best, (gained / (ahead + max(0.0, at - paid[name]) + 0.01), name, at))
        _worth, name, until = best
        kind = name.partition(":")[0]
        for game in _chain(name.partition(":")[2], lambda game: played[f"{kind}:{game}"].before)[:-1]:
            paid[f"{kind}:{game}"] = played[f"{kind}:{game}"].seconds
        paid[name] = max(paid[name], until)
        for cell in [cell for cell, at in firsts[name].items() if at <= until and cell in left]:
            chosen[cell] = f"{word} {name}"
            left.discard(cell)


def write(rows: list[dict[str, str]], played: dict[str, Played]) -> None:
    """The cells anew from what the games have shown."""
    chosen = cover(played, rows)
    for number, row in enumerate(rows):
        for cell in CELLS:
            reason = why(row["limit"], cell)
            game = chosen.get((number, cell))
            row[cell] = "" if reason is None else game if game else f"{'可' if reason[0] else '否'} {reason[1]}"
    with TABLE.open("w", encoding="utf-8", newline="") as handle:
        out = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", nargs="*", default=[], help="only rows whose family, item or rule holds one of these words")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 1) // 2), help="games at the same time")
    parser.add_argument("--late", action="store_true", help="play the games of the late cells as well")
    parser.add_argument("--write", action="store_true", help="play all games and write the cells of the table")
    args = parser.parse_args()
    began = time.time()
    rows = read_table()
    if args.write:
        rows = [row for row in rows if row["family"] != SCREEN_FAMILY]
        rows += [{**dict.fromkeys(COLUMNS, ""), **row} for row in screen_rows()]
        write(rows, play(jobs_of(all_games(), None, rows), args.jobs))
    faults = table_faults(rows)
    if args.rows:
        rows = [row for row in rows if any(word in row["family"] + row["item"] + row["rule"] for word in args.rows)]
    games, seconds = 0, 0.0
    if not faults:
        faults, games, seconds = check(rows, args.jobs, args.late)
    cells = [row[cell][:1] for row in rows for cell in YEARS]
    checked = (f"{len(rows)} rows, {cells.count('见')} cells seen and {cells.count('晚')} seen late, {games} games played ({seconds:.0f} s), {cells.count('可')} can come, {cells.count('否')} cannot; {time.time() - began:.0f} s")
    return audit_result.finish("scenario_reach_audit", checked, (), faults)


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("scenario_reach_audit", main))
