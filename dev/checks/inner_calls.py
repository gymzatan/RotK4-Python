"""The calls inside a run: what the functions of the ROM were handed and gave back, for the audits whose lines the ROM ran.

The end of a run hides much: a wrong score that still wins, a limit that no unit stands on.  Most functions of the runtime
carry the address of their ROM function in the name.  ``inner_calls.csv`` has a row for every address whose calls agree:
``call`` the address, behind it a letter where functions of the runtime take other arguments of the same address; ``places`` the
registers and words of the stack (``s0`` is the fifth argument) with their masks, behind ``=`` the mask of r0; ``functions`` the functions of
the runtime with their arguments in the order of the places (``city.id``: the number of the record that is handed over) and the
part of the answer that is r0.  Nobody (None) is 0xFFFF.

A line holds a word for every such address that the runtime comes to in its run, without the leading ``080``:
``1C6F8=3f2a``  the runtime makes the calls of the ROM; CRC-32 of the different calls, the lower half;
``1C6F8<3f2a``  the runtime makes some of the calls of the ROM (it reads the rest itself); CRC-32 of those that it makes;
``1C6F8?``  not compared: the runtime makes a call that the ROM does not make.
An address without a word may not be called by the runtime: the ROM does not come there, or the rule does the work itself.

The words stand in ``branch_calls.csv`` for the lines of ``branch_cases.jsonl``; ``gba_build_inner_calls.py`` in the root of the repository takes them from the ROM.
"""
from __future__ import annotations

import csv
import dis
import importlib
import re
import sys
import types
import zlib
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, NamedTuple

import game_data_ready  # the folder of the game on the path, and its data there
import run_game

TABLE = Path(__file__).resolve().parent / "inner_calls.csv"
LINES = Path(__file__).resolve().parent / "branch_calls.csv"
NONE = 0xFFFF
TOOL = 5  # of sys.monitoring; scenario_reach_audit.py has 3 and screen_samples.py 4, and they watch while cases run
PLACES = ("r0", "r1", "r2", "r3", "s0", "s1", "s2")
FUNCTION = re.compile(r"(\w+):([\w.]+)\(([\w.,]*)\)([\w.]*)")
Calls = dict[str, set[tuple[int, ...]]]


class Plan(NamedTuple):
    """How a call of one function of the runtime is written down: the plain values; ``Watch.on`` lays the masks of the ROM over them."""

    call: str
    row: Callable[[Any, Any], tuple[Any, ...]]  # from the local names, or from what ``given`` has kept, and from the answer
    given: Callable[[Any], tuple[Any, ...]] | None  # from the local names at the start; None: they are the same at the end


def _value(name: str, way: str) -> str:
    """The source of a value that is handed over or given back."""
    if way == "int":
        return name
    part = {"len": "len(v)", "first": "v[0]"}.get(way, f"v[{way!r}] if type(v) is dict else v.{way}")
    return f"(None if (v := {name}) is None else {part})"


def _stay(code: types.CodeType, args: Iterable[tuple[str, str]]) -> bool:
    """Whether the arguments are the same when the function returns: plain values under names that it does not give anew."""
    given = set(code.co_cellvars)
    for step in dis.get_instructions(code):
        if step.opname.startswith(("STORE_FAST", "DELETE_FAST")):
            given.update(step.argval if isinstance(step.argval, tuple) else (step.argval,))
    return all(part == "int" and arg not in given for arg, part in args)


def _plan(call: str, code: types.CodeType, args: list[tuple[str, str]], way: str) -> Plan:
    given = "".join(_value(f"held[{arg!r}]", part) + ", " for arg, part in args)
    back = _value("value", way) + ", " if way else ""
    if _stay(code, args):
        return Plan(call, eval(f"lambda held, value: ({given}{back})"), None)  # noqa: S307  made here: called very often
    return Plan(call, eval(f"lambda held, value: (*held, {back})"), eval(f"lambda held: ({given})"))  # noqa: S307


def code_of(stem: str, name: str) -> types.CodeType:
    """The code of ``function``, ``Class.method`` or ``function.inner``."""
    thing: Any = importlib.import_module(run_game.module_name(stem))
    code = None
    for part in name.split("."):
        if code is not None:
            code = next(one for one in code.co_consts if isinstance(one, types.CodeType) and one.co_name == part)
            continue
        thing = vars(thing)[part]
        thing = thing.__func__ if isinstance(thing, (staticmethod, classmethod)) else thing.fget if isinstance(thing, property) else thing
        code = thing.__code__ if isinstance(thing, types.FunctionType) else None
    if code is None:
        raise ValueError(f"{TABLE.name}: {stem}:{name} is no function")
    return code


def places_of(places: str) -> tuple[tuple[tuple[int, int], ...], int]:
    """The places with their masks, and the mask of the result (0: none)."""
    args, _, result = places.partition("=")
    return tuple((PLACES.index(place), int(mask, 16)) for place, mask in (word.split("/") for word in args.split())), int(result or "0", 16)


def table() -> dict[str, tuple[str, str]]:
    with TABLE.open(encoding="utf-8", newline="") as handle:
        return {row["call"]: (row["places"], row["functions"]) for row in csv.DictReader(handle)}


def lines() -> dict[str, str]:
    """The words of every line of ``branch_cases.jsonl``, by its area and number."""
    with LINES.open(encoding="utf-8", newline="") as handle:
        return {row["line"]: row["calls"] for row in csv.DictReader(handle)}


def plans() -> dict[types.CodeType, Plan]:
    out = {}
    for call, (places, functions) in table().items():
        where, mask = places_of(places)
        for word in functions.split():
            stem, name, args, way = FUNCTION.fullmatch(word).groups()
            code = code_of(stem, name)
            known = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
            named = [arg.partition(".") for arg in args.split(",") if arg]
            if len(named) != len(where) or bool(way) != bool(mask) or not {arg for arg, _dot, _part in named} <= set(known):
                raise ValueError(f"{TABLE.name}: {word} does not take the places {places} of 0x{call[:8]}")
            out[code] = _plan(call, code, [(arg, part or "int") for arg, _dot, part in named], way)
    return out


class Watch:
    """Sees the calls of the functions of the table; ``with watch.on() as calls:`` has them when it is over."""

    def __init__(self) -> None:
        self.plans = plans()
        self.masks = {call: (*(size for _at, size in where), mask) for call, (places, _functions) in table().items() for where, mask in [places_of(places)]}
        self.rows: dict[str, set[tuple[Any, ...]]] | None = None
        self.open: list[tuple[types.CodeType, tuple[Any, ...]]] = []
        events = sys.monitoring.events
        sys.monitoring.use_tool_id(TOOL, "inner_calls")
        sys.monitoring.register_callback(TOOL, events.PY_START, self._start)
        sys.monitoring.register_callback(TOOL, events.PY_RETURN, self._back)
        for code, plan in self.plans.items():
            sys.monitoring.set_local_events(TOOL, code, events.PY_RETURN | (events.PY_START if plan.given else 0))

    def _start(self, code: types.CodeType, _offset: int) -> None:
        if self.rows is not None:
            self.open.append((code, self.plans[code].given(sys._getframe(1).f_locals)))

    def _back(self, code: types.CodeType, _offset: int, value: Any) -> None:
        if self.rows is None:
            return
        call, row, given = self.plans[code]
        if given is None:
            self.rows[call].add(row(sys._getframe(1).f_locals, value))
            return
        while self.open:
            found, held = self.open.pop()
            if found is code:  # what lies above it was left by an exception
                self.rows[call].add(row(held, value))
                return

    @contextmanager
    def on(self) -> Iterator[Calls]:
        calls: Calls = {}
        self.rows, self.open = defaultdict(set), []
        try:
            yield calls
        finally:
            seen, self.rows = self.rows, None
            for call, rows in seen.items():
                masks = self.masks[call]
                calls[call] = {tuple([(NONE if one is None else one) & mask for one, mask in zip(row, masks)]) for row in rows}


def digest(rows: Iterable[tuple[int, ...]]) -> str:
    return f"{zlib.crc32(repr(sorted(rows)).encode()) & NONE:04x}"


def words(mine: Calls, rom: Calls) -> str:
    """The calls of the ROM in the words of a line."""
    out = []
    for call in sorted(mine):
        own, theirs = mine[call], rom.get(call, set())
        sign = "=" if own == theirs else "<" if own < theirs else "?"
        out.append(call[3:] + sign + (digest(own & theirs) if sign != "?" else ""))
    return " ".join(out)


def differs(line: str, mine: Calls) -> list[str]:
    """What the runtime handed over or got back otherwise than the ROM."""
    bad, named = [], set()
    for word in line.split():
        call, sign, number = re.fullmatch(r"(\w+)([=<?])(\w*)", word).groups()
        named.add("080" + call)
        own = mine.get("080" + call, set())
        if sign != "?" and (not own or digest(own) != number):
            bad.append(f"the calls of 0x080{call} are not those of the ROM: {sorted(own)[:6]}")
    return bad + [f"0x{call} is not called in the ROM's run: {sorted(mine[call])[:6]}" for call in sorted(set(mine) - named)]


_watch: Watch | None = None


def watch() -> Watch:
    global _watch
    if _watch is None:
        _watch = Watch()
    return _watch
