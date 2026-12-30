"""The game lives in one memory: no value of it is kept anywhere else.

Every game here is played twice by the same player.  The first time it just runs.  The second time the state is given up after
every question and after every battle and built again from three things only: the bytes ``0x02000000..0x0203FFFF``, whether a
battle is running, and the names of ``structures.PROGRESS``.  At a question of the command menus, where nothing of the program
runs any more, that is a new object, and the old one is filled with 0xEE; in the middle of a turn the memory is wiped and
filled again.  At every question both games must ask the same with the same memory.  A value beside the memory, in an object, in
a property that remembers, in a cache or behind a name that no table lists, is lost or old in the second game, and the two part.
At the beginning of a month and in the menu of the commands no name of ``structures.PROGRESS`` but those of ``STANDING`` has a value.

What a module, a class or a function keeps would be there in both games.  So the values of all modules are compared as well with
those of a process that has only loaded them, after every game: only the names of ``KEPT`` may differ.  A function with a cache
is such a value when it holds an answer.  The tables of ``KEPT`` are emptied now and then in the second game and are read from
the files again, so that no value of the game can hide in one of them.  And the objects of the state have no place for a value of
their own: every one is compared with that of a new state.

The players press anything the game offers, or are ``FastUnifyPlayer``, or nobody.  One of them saves in the third month, puts the
game into the memory of another one from the title and goes on there.
"""
from __future__ import annotations

import argparse
import contextvars
import functools
import importlib
import json
import os
import pickle
import random
import re
import subprocess
import sys
import tempfile
import time
import types
import zlib
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import audit_result
import run_game

NONE = 0xFFFF
EWRAM = 0x02000000
FULL = 0x3FFFFF  # more questions than any game asks
battle_scene = cartridge_save = commands = loop = player = scenario_data = structures = None  # the modules of the game, loaded by boot()

# The memory, its views and the rows in it: every object of a state has the same ones.
SHARED = {"memory", "view", "halves", "words", "state", "officers", "cities", "forces", "battle", "estimate_0200efb0"}

# What a module may keep between two calls, and why it is no value of the game.
KEPT = {
    "battle_records._commands_module": "the module of the commands",
    "cartridge_save._inserted": "the cartridge in the slot, which is no work memory",
    "commands._gba_policy_layers_08228d34": "words of the ROM",
    "csv_game_data._PROFILE_DISPLAY_NAMES": "a table of the files, read when it is asked for",
    "expansion_data.Expansion.biographies": "a table of the files, read when it is asked for",
    "expansion_data.Expansion.messages": "a table of the files, read when it is asked for",
    "expansion_data.Expansion.scenario": "a table of the files, read when it is asked for",
    "expansion_data.Expansion.water_margin": "a table of the files, read when it is asked for",
    "expansion_data.data": "the tables of the files",
    "localization._endings": "texts of the ROM, read when they are asked for",
    "localization._places_by_sign": "the sentences of the ROM by a letter in them, read when they are asked for",
    "localization._shown": "the translation of each sentence that the command line has shown",
    "localization._native": "the sentences of the ROM in the languages of the command line, read when they are asked for",
    "localization._texts": "the words of the command line",
    "localization._typed_names": "the same the other way round",
    "localization._typed_signs": "the letter that stands for a name of the player while a sentence is translated",
    "play_log._tables": "tables of the files, read when they are asked for",
    "rom_tables.tables": "the tables of the files",
    "structures._CITIES": "a table of the cartridge, read when it is asked for",
    "structures._CITY_NAMES": "a table of the files, read when it is asked for",
    "structures._PEOPLE": "a table of the cartridge, read when it is asked for",
    "structures._PEOPLE_NAMES": "a table of the files, read when it is asked for",
}

# The names of PROGRESS that may have a value where no command and no question of one is open: at the beginning of a month and in the menu of
# the commands.  A turn or the next list writes each of them anew before it reads it.
STANDING = frozenset((
    "gba_month_lines_08062ea0", "gba_command_loop_once_08019bdc", "gba_first_force_0801a17c", "gba_officer_list_080af594", "gba_turn_human_0801a21a",
    "gba_turn_resumed_0801a158", "gba_marked_rows_080af768",
))
NOT_FROM_FILES = "cartridge_save._inserted"  # the only name of KEPT that no reading brings back
FORGET_EVERY = 200  # questions of the second game from one emptying of the tables to the next

ASKED_YES = {
    "diplomacy_condition_accept_080b00d8": "gba_diplomacy_condition_confirm_080b00d8",
    "diplomacy_offer_080b0138": "gba_diplomacy_offer_confirm_080b0138",
    "diplomacy_propose_080b00d8": "gba_diplomacy_propose_confirm_080b00d8",
    "diplomacy_quit_080a128c": "gba_diplomacy_quit_confirm_080a128c",
}


class Enough(Exception):
    """The months of the game are over."""


class Parted(Exception):
    """The two games are not the same any more."""


# ---- the player -------------------------------------------------------------------------------------------------------
class Anybody:
    """A player who presses anything the game offers; the seed decides."""

    def __init__(self, seed: int) -> None:
        self.rnd = random.Random(seed)
        self.left = 0
        self.game: Any = None

    def keys(self, _state: Any, _place: int) -> int:
        return 8 if self.rnd.random() < 0.02 else 0

    def console(self, d: dict[str, Any]) -> int | tuple[int, ...]:
        rnd, branch = self.rnd, str(d["branch"])
        if branch in ("player_agrees_080b00d8", "month_choice_080b00d8"):
            return int(rnd.random() < 0.5)
        if branch in ("player_picks_080c6478", "council_seat_080c6478"):
            rows = range(len(d["menu_080c6478"]))
            return rnd.choice(rows if branch == "player_picks_080c6478" else [NONE, *rows])
        if branch == "month_pick_080af800":
            return rnd.randrange(len(d["picker_rows_080af800"]))
        if branch == "player_city_0801bbbc":
            return rnd.choice([0xFF, *(dict(row)["city"] for row in d["picker_rows_0801bbbc"])])
        if branch == "player_city_080afa4c":
            return rnd.choice([int(dict(row)["city"]) for row in d["picker_rows_080afa4c"]])
        if branch == "player_menu_080c6478":
            names = tuple(d["menu_080c6478"])
            if "委任" in names and rnd.random() < 0.4:
                return names.index("委任")
            return NONE if rnd.random() < 0.05 else rnd.choice([row for row in range(len(names)) if row not in set(d["closed_080c6478"])])
        if branch == "player_amount_080b1064":
            low, high = d["low_080b1064"], d["high_080b1064"]
            return rnd.choice([NONE, low, high, high, rnd.randint(low, high)])
        if branch == "player_officer_080af800":
            rows = len(d["picker_rows_080af800"])
            return NONE if d["can_leave"] and rnd.random() < 0.1 else rnd.randrange(rows)
        if branch == "player_officers_080af768":
            return self.marks(d)
        if branch == "player_force_080afb44":
            return rnd.choice([NONE, *range(len(d["picker_rows_080afb44"]))])
        if branch == "player_cell":
            if not d["cells"] or d["can_leave"] and rnd.random() < 0.15:
                return NONE
            return 0xFFFE if d["can_start"] and rnd.random() < 0.02 else rnd.choice(d["cells"])
        if self.terms(d):
            return 1
        raise RuntimeError("no answer for %s 0x%08X" % (branch, int(d["stop_addr"])))

    def marks(self, d: dict[str, Any]) -> tuple[int, ...]:
        rows, limit = len(d["picker_rows_080af768"]), d["limit_080af768"]
        if not rows or self.rnd.random() < 0.1:
            return (NONE,)
        return tuple(self.rnd.sample(range(rows), self.rnd.randint(1, max(1, min(rows, limit)))))

    def terms(self, d: dict[str, Any]) -> bool:
        """The questions of an embassy take their answers from the state."""
        rnd, branch, state = self.rnd, str(d["branch"]), self.game.state
        if branch == "diplomacy_condition_menu_080c6478":
            rows = [dict(row).get("choice", k) for k, row in enumerate(d.get("condition_rows_080c6478") or [])]
            state.gba_diplomacy_condition_choice_080c6478 = rnd.choice([NONE, *rows, *rows])
        elif branch == "diplomacy_condition_amount_080b1064":
            state.gba_diplomacy_condition_amount_080b1064 = rnd.randint(1, max(1, d.get("max_080b1064", 1)))
        elif branch == "diplomacy_condition_item_0801c5a4":
            state.gba_diplomacy_condition_item_0801c5a4 = rnd.choice([0xFF, *range(len(d.get("item_rows_0801c5a4") or []))])
        elif branch in ASKED_YES:
            setattr(state, ASKED_YES[branch], int(rnd.random() < 0.6))
        else:
            return False
        return True

    def play(self) -> None:
        """One answer to the question of the command menus the game stands at."""
        rnd, game = self.rnd, self.game
        d, branch = game.detail, game.branch
        if branch == player.MAIN_MENU:
            self.left -= 1
            value = NONE if self.left < 0 else rnd.choice((0, 0, 0, 0, 1, 1, 1, 2, 3, 4, 5, 5, 5, 6, 6, 7, 8, 9, 9, 10))
            if self.left < -5:
                self.left = 3
        elif branch == "submenu_080c6478":
            menu = d["choice_080c609c"]
            count = len(loop._COMMAND_SUBMENUS_08019850[menu][1])
            value = rnd.choice([NONE, *range(count), *range(count)])
            if menu == 10 and value == 4 and rnd.random() < 0.7:  # the end of the game
                value = 0
        elif branch in loop._COMMAND_LISTS_08019658:
            _title, _text, rows, key, _attr, cancel, _before = loop._COMMAND_LISTS_08019658[branch]
            rows = list(d[rows])
            row = rnd.randrange(len(rows)) if rows and rnd.random() > 0.08 else None
            value = cancel if row is None else row if key is None else dict(rows[row])[key]
        elif branch in loop._COMMAND_MENUS_08019658:
            _title, rows, _attr, cancel, _before = loop._COMMAND_MENUS_08019658[branch]
            cells = [int(row[0]) for row in (d[rows] if isinstance(rows, str) else rows)]
            value = cancel if not cells or rnd.random() < 0.08 else rnd.choice(cells)
        elif branch in loop._COMMAND_MARKS_080AF768:
            value = self.marks(d)
        elif branch in loop._COMMAND_CONFIRMS_080B00D8:
            value = int(rnd.random() < 0.85)
        elif branch in loop._COMMAND_AMOUNTS_080B1064:
            _text, low, high, _attr = loop._COMMAND_AMOUNTS_080B1064[branch]
            high = max(low, d[high] if isinstance(high, str) else high)
            value = rnd.choice([NONE, low, high, high, rnd.randint(low, high)])
        elif self.terms(d):
            game.resume()
            return
        else:
            raise RuntimeError("the game stops at %s 0x%08X" % (branch, int(d.get("stop_addr", 0))))
        game.answer(value)


# ---- the state that is built again -----------------------------------------------------------------------------------
def forget_tables() -> None:
    """Empty every table of ``KEPT`` that comes from the files."""
    for short, module in modules():
        for name, value in vars(module).items():
            if "%s.%s" % (short, name) in KEPT.keys() - {NOT_FROM_FILES}:
                value.cache_clear() if isinstance(value, functools._lru_cache_wrapper) else value.clear()
    structures._load_cartridge()


def held(state: Any) -> tuple:
    """What a state is: the bytes of the memory, whether a battle runs, the names of PROGRESS."""
    return pickle.loads(pickle.dumps(state.__reduce__()[2]))


def anew(state: Any) -> Any:
    """A new object with the same memory; the old one is unusable."""
    fresh = structures.GameState()
    fresh.__setstate__(held(state))
    state.view[:] = b"\xEE" * len(state.view)
    for name in structures.PROGRESS:
        setattr(state, name, None)
    return fresh


def again(state: Any) -> None:
    """The same in the same object, because the running program holds it and its battle."""
    everything, battle = held(state), state.battle
    state.view[:] = b"\xEE" * len(state.view)
    for name in structures.PROGRESS:
        setattr(state, name, None)
    state.__setstate__(everything)
    if battle is not None:
        own = beside(battle, state.battle) + beside(battle.estimate_0200efb0, state.battle.estimate_0200efb0)
        if own:
            raise Parted(own)
        state.battle = battle


class Track:
    """What the first game said at each question.  The second says the same, or the two part."""

    def __init__(self, months: int, until: int = FULL) -> None:
        self.months, self.until = months, until
        self.rows: list[tuple[str, int, int]] = []
        self.first, self.at, self.in_battles, self.stop, self.state = True, 0, 0, None, None

    def second(self) -> None:
        self.first, self.at = False, 0

    def meet(self, state: Any, where: str, detail: dict[str, Any] | None = None) -> None:
        kept = {name: getattr(state, name) for name in structures.PROGRESS if getattr(state, name) is not None}
        left = sorted(kept.keys() - STANDING) if where.startswith("month ") or where == "choice_080c6478" else ()
        if left:
            raise Parted(["%s of PROGRESS still has the value %.60r at %s" % (name, kept[name], where) for name in left])
        words = repr((sorted((str(key), repr(value)) for key, value in detail.items()) if detail is not None else None, kept))
        row = (where, zlib.crc32(state.view), zlib.crc32(words.encode("utf-8", "surrogatepass")))
        self.in_battles += self.first and state.battle is not None
        self.state = state
        if self.at == self.until:
            self.stop = (where, bytes(state.view), words)
            raise Enough
        if self.first:
            self.rows.append(row)
        elif self.at >= len(self.rows) or self.rows[self.at] != row:
            raise Parted(self.at)
        elif self.at % FORGET_EVERY == 0:
            forget_tables()
        self.at += 1


def watched(track: Track) -> Any:
    """``NativeGame`` that keeps the track; in the second game its state is built again at every stop."""

    class Watched(player.NativeGame):
        begun = 0
        keys = None

        def _ask(self, detail: dict[str, Any]) -> int | tuple[int, ...]:
            track.meet(self.state, "0x%08X" % detail["stop_addr"], detail)
            answer = super()._ask(detail)
            if not track.first:
                again(self.state)
            return answer

        def _go(self, run: Callable[[Any], dict[str, Any]]) -> None:
            with commands.gba_player_console(self._ask, self.keys):
                self.detail = run(self.state)
            self.branch = str(self.detail.get("branch", ""))
            self._hear(self.detail)
            self.begun += self.branch == player.MONTH_BEGINS
            if self.begun > track.months:
                raise Enough
            track.meet(self.state, "month %d" % self.begun if self.branch == player.MONTH_BEGINS else self.branch, self.detail)
            if track.first:
                return
            if self.begun and (self.console is None or self.keys is not None):
                self.state = anew(self.state)
            else:  # start() goes on with the object it began with, and FastUnifyPlayer looks at the same one all the time
                again(self.state)

    return Watched


def after(owner: Any, name: str, track: Track, where: str) -> Callable[[], None]:
    plain = getattr(owner, name)

    @functools.wraps(plain)
    def and_meet(state: Any, *args: Any, **names: Any) -> Any:
        done = plain(state, *args, **names)
        track.meet(state, where)
        if not track.first:
            again(state)
        return done

    setattr(owner, name, and_meet)
    return lambda: setattr(owner, name, plain)


def new_state(scenario: int, seed: int) -> Any:
    state = cartridge_save.boot_state()
    cartridge_save.title_08089c3c(state)
    scenario_data.load_scenario_08086d6c(state, scenario, scenario not in scenario_data.SCENARIOS)
    state.gba_rng_seed_word_020111bc = seed
    return state


def through_the_cartridge(game: Any, scenario: int) -> None:
    """Save, switch the machine off, choose the saved game behind the title of another one: ``0x08075214``, ``0x080755CC``."""
    error = cartridge_save.collect_08075214(game.state)
    if error is not None:
        raise error
    state = new_state((scenario + 1) % 6, 1)
    if cartridge_save.read_main_0800085c(state) != 0:
        raise RuntimeError("the saved game cannot be read")
    state.runtime_flags_02013500 |= 4
    game.state = state
    game._go(commands.gba_loaded_game_resume_0807f4ac)


def play(kind: str, scenario: int, seed: int, track: Track) -> None:
    """One game of ``kind``: ``fast`` the automatic player, ``any`` a player who presses anything, ``nobody``."""
    folder = tempfile.TemporaryDirectory()  # every game has an empty cartridge
    cartridge_save.insert(cartridge_save.Cartridge(Path(folder.name) / "memory_audit.sav"))
    state = new_state(scenario, seed)
    undo = [
        after(battle_scene, "battle_0807f1a4", track, "after a battle on the map"),
        after(commands, "_gba_auto_battle_080726bc", track, "after a computed battle"),
        after(commands, "_gba_after_battle_0808db50", track, "after the settlement"),
        after(cartridge_save, "restore_080755cc", track, "after a load"),
    ]
    plain, player.NativeGame = player.NativeGame, watched(track)
    history, level = ("kasou", "advanced") if (scenario + seed) % 2 else ("shijitsu", "normal")
    rulers = [force.id for force in state.forces if force.id < 21 and force.head_officer_id != -1 and force.head_city_id != -1]
    rnd = random.Random(seed)
    try:
        if kind == "fast":
            player.run_external_player_strategy(state, rnd.choice(rulers), scenario_id=scenario, difficulty=level, history_mode=history, seed=seed, max_months=track.months)
        elif kind == "nobody":
            player.run_builtin_com_strategy(state, rulers[0], scenario_id=scenario, difficulty=level, history_mode=history, seed=seed, max_months=track.months)
        else:
            hand = Anybody(seed)
            game = hand.game = player.NativeGame(state, hand.console)
            game.keys = hand.keys
            loaded = False
            with game.running():
                game.start(tuple(sorted(rnd.sample(rulers, min(len(rulers), rnd.choice((1, 2, 3)))))), difficulty=level, history_mode=history)
                while game.branch != player.GAME_OVER:
                    if game.branch == player.MONTH_BEGINS:
                        hand.left = rnd.choice((2, 6, 15))
                        if game.begun == 3 and not loaded:
                            loaded = True
                            through_the_cartridge(game, scenario)
                            continue
                        game.resume()
                    else:
                        hand.play()
    except (Enough, player.SelectedForceWanders):
        pass
    finally:
        player.NativeGame = plain
        for back in undo[::-1]:
            back()
        folder.cleanup()


def names_of(address: int) -> str:
    """What stands at an address of the memory."""
    for title, first, size, count in (("officer A", 0x02013A88, 0x14, 400), ("officer B", 0x020159C8, 0x1C, 400), ("city", 0x02018588, 0x5C, 43), ("force", 0x020194FC, 0x38, 25)):
        if first <= address < first + size * count:
            return "%s %d +0x%02X" % (title, (address - first) // size + (title[0] == "o"), (address - first) % size)
    known = [(row[1], row[0]) for table in (structures.WORK_FIELDS, structures.BATTLE_FIELDS) for row in table if row[1] <= address]
    first, name = max(known)
    return "%s +0x%X" % (name, address - first)


def where_they_part(kind: str, scenario: int, seed: int, months: int, at: int) -> str:
    """Both games up to the question where they part, and what is different there."""
    said = []
    for second in (False, True):
        track = Track(months, at)
        track.first = not second
        track.rows = [("", 0, 0)] * 0
        if second:
            track.rows = rows
        try:
            play(kind, scenario, seed, track)
        except Parted:
            pass
        said.append(track.stop)
        rows = track.rows
    if None in said:
        return "one game has fewer questions than the other"
    (place, one, words), (place2, two, words2) = said
    wrong = [spot for spot in range(len(one)) if one[spot] != two[spot]]
    text = "at %s" % place if place == place2 else "one stands at %s, the other at %s" % (place, place2)
    for spot in wrong[:6]:
        text += "; 0x%08X %s is %02X and %02X" % (EWRAM + spot, names_of(EWRAM + spot), one[spot], two[spot])
    if words != words2:
        first = next((k for k, (a, b) in enumerate(zip(words, words2)) if a != b), min(len(words), len(words2)))
        text += "; the question or PROGRESS: ...%s and ...%s" % (words[max(0, first - 80):first + 40], words2[max(0, first - 80):first + 40])
    return text


# ---- what the modules keep --------------------------------------------------------------------------------------------
def modules() -> list[tuple[str, Any]]:
    """Every module of the game under the name of its file.  One file is one module."""
    found = {id(module): module for name, module in sys.modules.items() if name.startswith(run_game.PKG + ".") and hasattr(module, "__file__")}
    out: dict[str, Any] = {}
    for module in found.values():
        short = Path(module.__file__).stem
        if short in out:
            raise AssertionError("%s.py is loaded twice, as %s and as %s: its values exist twice" % (short, out[short].__name__, module.__name__))
        out[short] = module
    return sorted(out.items())


def look(value: Any, seen: set[int], depth: int = 0) -> Any:
    """A value in a form that says whether it is still the same."""
    if value is None or isinstance(value, (bool, int, float, str, bytes)):
        return value
    if isinstance(value, Path):  # it keeps its text once somebody has asked for it
        return str(value)
    if isinstance(value, (bytearray, memoryview)):
        return zlib.crc32(value), len(value)
    if isinstance(value, (type, types.ModuleType)) or id(value) in seen or depth > 6:
        return type(value).__name__
    seen = seen | {id(value)}
    inner = lambda one: look(one, seen, depth + 1)  # noqa: E731
    if isinstance(value, functools._lru_cache_wrapper):
        return "answers kept", value.cache_info().currsize, inner(value.__wrapped__)
    if isinstance(value, types.FunctionType):
        cells = [cell.cell_contents for cell in value.__closure__ or () if not isinstance(cell.cell_contents, types.FunctionType)] if value.__module__.startswith(run_game.PKG) else []
        return inner(value.__defaults__), inner(value.__kwdefaults__), inner({key: one for key, one in vars(value).items() if key != "__wrapped__"}), inner(cells)
    if isinstance(value, dict):
        return tuple(sorted((repr(key), inner(one)) for key, one in value.items())) if len(value) < 5000 else (len(value), zlib.crc32(repr(value).encode("utf-8", "replace")))
    if isinstance(value, (set, frozenset)):
        return tuple(sorted(repr(one) for one in value))
    if isinstance(value, (list, tuple)):
        return tuple(inner(one) for one in value) if len(value) < 5000 else (len(value), zlib.crc32(repr(value).encode("utf-8", "replace")))
    if isinstance(value, contextvars.ContextVar):
        try:
            return inner(value.get())
        except LookupError:  # it has no value and no default
            return None
    if isinstance(value, property):
        return inner(value.fget), inner(value.fset)
    own = {name: getattr(value, name) for one in type(value).__mro__ for name in getattr(one, "__slots__", ()) if isinstance(name, str) and hasattr(value, name)}
    own |= getattr(value, "__dict__", {})
    return type(value).__name__, inner(own), inner(inside(value))


def inside(value: Any) -> Any:
    """What an object holds beside its attributes: the variables of a waiting generator, what a method is bound to, bytes, or its own words."""
    if isinstance(value, types.GeneratorType):
        return dict(value.gi_frame.f_locals) if value.gi_frame else None
    if isinstance(value, (types.BuiltinMethodType, types.MethodWrapperType)):
        return value.__self__
    if isinstance(value, random.Random):
        return value.getstate()
    try:
        return memoryview(value).tobytes()
    except TypeError:
        return re.sub(r" at 0x[0-9A-Fa-f]+", "", repr(value))


def marks() -> dict[str, int]:
    """Every value that a module or a class of the game has, what its functions keep in their defaults, attributes and cells, and the names of the
    modules of Python that it uses."""
    out: dict[str, int] = {}
    crc = lambda value: zlib.crc32(repr(look(value, set())).encode("utf-8", "surrogatepass"))  # noqa: E731
    for short, module in modules():
        for name, value in vars(module).items():
            if isinstance(value, types.ModuleType) and not value.__name__.startswith(run_game.PKG):
                out["%s.%s" % (short, name)] = crc(sorted(part for part, one in vars(value).items() if not isinstance(one, types.ModuleType)))
            if name.startswith("__") or isinstance(value, types.ModuleType):
                continue
            if isinstance(value, type):
                if value.__module__ == module.__name__:
                    for part, one in vars(value).items():
                        if part not in ("__doc__", "__dict__", "__weakref__", "__module__", "__annotations_cache__", "__slotnames__"):  # the last two are caches of Python
                            out["%s.%s.%s" % (short, name, part)] = crc(one)
            elif not isinstance(value, (types.FunctionType, functools._lru_cache_wrapper)) or value.__module__ == module.__name__:
                out["%s.%s" % (short, name)] = crc(value)
    return out


def only_loaded() -> dict[str, int]:
    """The same in a process that has loaded the modules of this one and done nothing with them."""
    names = [module.__name__ for _short, module in modules()]
    site = ["-S"] if sys.flags.no_site else []  # site writes a name into sys
    done = subprocess.run([sys.executable, "-B", *site, str(ROOT / "memory_audit.py"), "--marks", *names], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def beside(mine: Any, new: Any) -> list[str]:
    """What an object of the state has that a new one at the same place has not."""
    title = type(mine).__name__
    slots = [name for one in type(mine).__mro__ for name in getattr(one, "__slots__", ()) if name not in SHARED and name not in structures.PROGRESS]
    faults = ["%s takes any name" % title] if hasattr(mine, "__dict__") else []
    return faults + ["%s.%s is a value beside the memory" % (title, name) for name in slots if getattr(mine, name, Enough) != getattr(new, name, Enough)]


def shapes(state: Any) -> list[str]:
    """The objects of a state beside those of a new one: a value of their own would show."""
    fresh = structures.GameState()
    pairs = [(state, fresh), (structures.BattleState(state), structures.BattleState(fresh))]
    for name in ("officers", "cities", "forces"):
        pairs += zip(getattr(state, name), getattr(fresh, name), strict=True)
    pairs.append((pairs[1][0].estimate_0200efb0, pairs[1][1].estimate_0200efb0))
    unknown = ["GameState.%s is in no table" % name for name in structures.GameState.__slots__ if name not in SHARED and name not in structures.PROGRESS]
    return sorted({fault for mine, new in pairs for fault in beside(mine, new)} | set(unknown))


# ---- the games ---------------------------------------------------------------------------------------------------------
GAMES = tuple((kind, scenario, 5 + scenario, months) for scenario in (*range(6), 7, 8) for kind, months in (("fast", 14), ("any", 7), ("nobody", 14)))
SHORT = (
    ("any", 0, 10, 5), ("any", 1, 1, 5), ("any", 2, 6, 5), ("any", 3, 4, 5), ("any", 4, 4, 5), ("any", 5, 11, 5), ("fast", 0, 1, 5), ("nobody", 3, 1, 3),
    ("any", 8, 3, 5),
)


def boot() -> None:
    global battle_scene, cartridge_save, commands, loop, player, scenario_data, structures
    run_game._install_package_shell()
    battle_scene, cartridge_save, commands, loop, player, scenario_data, structures = (
        importlib.import_module(run_game.module_name(stem))
        for stem in ("battle_scene", "cartridge_save", "commands", "game_loop", "auto_player_strategy", "scenario_data", "structures"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--game", nargs=4, metavar=("KIND", "SCENARIO", "SEED", "MONTHS"), help="play one game only")
    parser.add_argument("--long", action="store_true", help="play the long games")
    parser.add_argument("--marks", nargs="+", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    boot()
    if args.marks:
        for name in args.marks:
            importlib.import_module(name)
        print(json.dumps(marks()))
        return 0
    games = ((args.game[0], *map(int, args.game[1:])),) if args.game else GAMES if args.long else SHORT
    faults, questions, in_battles, begun, environment = [], 0, 0, time.time(), dict(os.environ)
    loaded: dict[str, int] = {}
    for kind, scenario, seed, months in games:
        title = "%s scenario %d seed %d" % (kind, scenario, seed)
        track = Track(months)
        play(kind, scenario, seed, track)
        questions, in_battles = questions + track.at, in_battles + track.in_battles
        total = track.at
        track.second()
        try:
            play(kind, scenario, seed, track)
            if track.at != total:
                faults.append("%s: %d questions, built again %d" % (title, total, track.at))
        except Parted as parted:
            at = parted.args[0]
            faults.append("%s: %s" % (title, "question %d, %s" % (at, where_they_part(kind, scenario, seed, months, at)) if isinstance(at, int) else "; ".join(at)))
        faults += ("%s: %s" % (title, fault) for fault in shapes(track.state))
        now = marks()
        if now.keys() - loaded.keys():
            loaded = only_loaded()
        for name in sorted(loaded.keys() | now.keys()):
            if loaded.get(name) != now.get(name) and name not in KEPT:
                faults.append("%s is a value beside the memory" % name)
    faults += ("%s is in the table of the audit, but in no module" % name for name in KEPT if name not in loaded)
    faults += ("%s in the environment is a value beside the memory" % name for name in sorted(environment.keys() | os.environ.keys()) if environment.get(name) != os.environ.get(name))
    return audit_result.finish("memory_audit", "%d games twice, %d questions (%d in battles), built again at each of them, %d values of modules and classes, %.0f s" % (
        len(games), questions, in_battles, len(loaded), time.time() - begun), (), list(dict.fromkeys(faults)))


if __name__ == "__main__":
    raise SystemExit(main())
