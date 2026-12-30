"""The samples that ``docs/ROM_SCREENS.csv`` names for the screens of the ROM.

A sample is one case of an audit of this folder: its result was recorded from the ROM.  ``run`` lets every named sample check itself and
notes through which of the named functions it goes, so a row with a sample that is gone, that fails or that never comes to the screen is a fault.
"""
from __future__ import annotations

import contextlib
import importlib
import io
import re
import sys
import types
from collections.abc import Callable, Iterable

import game_data_ready  # the folder of the game on the path, and its data there
import recorded_games as table
import run_game

if run_game.PKG not in sys.modules:
    run_game._install_package_shell()
# What an audit compares of a screen with the recording of the ROM: names and other words, numbers, sentences, the words of a question, what can be
# chosen, what stands there and cannot be chosen, the limits of a number, the order of all this, what a picture or a colour says, and the bytes of the
# cartridge.
KINDS = ("词", "数", "句子", "问句", "选项", "关着的项", "上下限", "次序", "图形", "存档")
COMPARED = {
    "recorded_games_audit": ("词", "数", "句子", "问句", "选项", "上下限", "次序"),
    "branch_cases_audit": ("词", "数", "句子", "问句", "选项", "关着的项", "上下限", "次序"),
    "battle_rom_cases_audit": ("数", "句子", "图形"),
    "life_cases_audit": ("句子", "次序"),
    "level_pairs_audit": ("句子",),
    "key_waits_audit": ("数", "句子", "选项"),
    "new_game_audit": ("词", "数", "句子", "问句", "选项", "上下限", "次序", "存档"),
    "real_machine_audit": ("选项", "上下限"),
    "panel_text_audit": ("词", "数", "图形"),
}
ASKS = {  # what the kinds of question of ``new_game_audit.py`` compare beside words, numbers and sentences
    **dict.fromkeys("srf", ("选项",)), **dict.fromkeys("nv", ("问句",)), **dict.fromkeys("yktclmi", ("问句", "选项")), **dict.fromkeys("ap", ("问句", "上下限")),
}
Sample = tuple[str, str]  # the audit and the name of its case


def named(check: str) -> list[Sample]:
    """``audit.py：sample、sample；audit.py：…`` of the column ``check``."""
    parts = [part.partition("：") for part in check.split("；") if part]
    return [(audit.removesuffix(".py"), name) for audit, _colon, names in parts for name in names.split("、")]


def compared(audit: str, name: str) -> set[str]:
    """What a case compares; of a line of ``branch_cases.jsonl`` what the ROM gave there: ``page``, ``told``, ``blows``, ``card`` and ``asked``."""
    if audit == "new_game_audit":
        asked = {answer[0] for step in importlib.import_module(audit).ROM_SESSIONS[name].steps for answer in step.answers.split()}
        return set(COMPARED[audit]) - {"问句", "选项", "上下限"} | {kind for letter in asked for kind in ASKS[letter]}
    if audit != "branch_cases_audit":
        return set(COMPARED[audit]) | ({"关着的项"} if (audit, name) == ("panel_text_audit", "closed areas") else set())
    module = importlib.import_module(audit)
    case = module.STARTS[name]
    kinds = {"次序"} | ({"词", "数"} if "page" in case else set()) | ({"句子"} if case.get("told") else set()) | ({"存档"} if "card" in case else set())
    kinds |= {"图形"} if "blows" in case else set()
    for word in module.life.unpack(case.get("asked", "")):
        _place, offer, words = word.partition("=")[0].split(".")[:3]
        kinds |= {"上下限" if offer.startswith("n") else "选项", *(("问句",) if words else ())}
        kinds |= {"关着的项"} if re.fullmatch(r"m\d+(/[0-9A-F]{4})?-\d+", offer) else set()
    return kinds


def samples(audit: str) -> dict[str, Callable[[], object]]:
    """Every case of an audit by its name; calling it gives what is not as in the ROM, or raises."""
    module = importlib.import_module(audit)
    if audit in ("battle_rom_cases_audit", "life_cases_audit"):
        return {name: lambda name=name: module.check(name) for name in module.CASES}
    if audit == "level_pairs_audit":  # it counts what it has compared
        return {name: lambda name=name: None if module.check(name) else "compares nothing" for name in module.CASES}
    if audit == "key_waits_audit":
        return dict(module.AUDITS)
    if audit == "branch_cases_audit":
        module._begin()
        return {f"{case['area']} {case['no']}": lambda case=case: module.check(case) for case in module.ALL}
    if audit == "new_game_audit":
        cold = module.cold_start()
        return {name: lambda name=name: module.check(name, cold) for name in module.ROM_SESSIONS}
    if audit == "recorded_games_audit":  # a game that gets a cartridge plays behind the one that saved it
        games = table.read_games()
        return {name: lambda name=name: [bad for group in module.groups([name], games) for _name, _counts, bad in module.one(group) if bad] for name in games}
    if audit == "real_machine_audit":
        def play(name: str) -> object:
            before, sys.argv = sys.argv, [audit, "--games", name]
            try:
                return module.main()
            finally:
                sys.argv = before
        return {name: lambda name=name: play(name) for name in module.games()}
    raise ValueError(f"no samples of {audit}")


def _owners(module: str) -> list[types.ModuleType]:
    """The loaded module of the runtime; the harness of ``real_machine_audit.py`` has copies of its own."""
    return list({id(one): one for name, one in list(sys.modules.items()) if name.startswith(f"{run_game.PKG}.") and name.endswith(f".{module}")}.values())


def _codes(name: str) -> list[types.CodeType]:
    module, *path = name.split(".")
    found = []
    owners = _owners(module)
    if not owners:
        raise LookupError(f"{module}.py is not loaded")
    for owner in owners:
        for part in path:
            owner = getattr(owner, part)
        if isinstance(owner, types.FunctionType):
            found.append(owner.__code__)
    return found


def _is_story(name: str) -> bool:
    """The lines of a story are data that ``month_events._play`` tells."""
    return name.startswith("month_events.") and not _codes(name)


def runs(name: str) -> bool:
    """Whether the name stands for something that runs, and not for a table of words."""
    return bool(_codes(name)) or _is_story(name)


class Watch:
    """Notes which of the named functions run and which of the named stories are told."""

    TOOL = 4

    def __init__(self, names: Iterable[str]) -> None:
        self.names, self.hit = sorted(set(names)), set[str]()

    def __enter__(self) -> "Watch":
        self.places: dict[types.CodeType, list[str]] = {}
        for name in self.names:
            for code in _codes(name):
                self.places.setdefault(code, []).append(name)
        watching, events = sys.monitoring, sys.monitoring.events
        watching.use_tool_id(self.TOOL, "screen_samples")
        watching.register_callback(self.TOOL, events.PY_START, self._starts)
        for code in self.places:
            watching.set_local_events(self.TOOL, code, events.PY_START)
        stories = [name for name in self.names if _is_story(name)]
        self.plain = [(owner, owner._play) for owner in _owners("month_events")]
        for owner, play in self.plain:
            lines = {name: getattr(owner, name.split(".")[1]) for name in stories}
            owner._play = lambda state, told, *more, play=play, lines=lines: self._told(lines, told) or play(state, told, *more)
        return self

    def __exit__(self, *_error: object) -> None:
        for owner, play in self.plain:
            owner._play = play
        for code in self.places:
            sys.monitoring.set_local_events(self.TOOL, code, 0)
        sys.monitoring.free_tool_id(self.TOOL)

    def _starts(self, code: types.CodeType, _offset: int) -> None:
        self.hit.update(self.places[code])

    def _told(self, lines: dict[str, tuple[object, ...]], told: tuple[object, ...]) -> None:
        self.hit.update(name for name, own in lines.items() if all(any(line is other for other in told) for line in own))

    def taken(self) -> set[str]:
        """What ran since the last call."""
        hit, self.hit = self.hit, set()
        return hit


def run(wanted: Iterable[Sample], functions: Iterable[str]) -> tuple[dict[Sample, set[str]], list[str]]:
    """Every sample once: the functions it goes through, and what is wrong.  A sample that is not there is missing in the first result."""
    through: dict[Sample, set[str]] = {}
    faults: list[str] = []
    watched = set(functions)
    by_audit: dict[str, list[str]] = {}
    for audit, name in dict.fromkeys(wanted):
        by_audit.setdefault(audit, []).append(name)
    for audit, names in by_audit.items():
        there = samples(audit)
        with Watch(watched) as watch:
            for name in names:
                if name not in there:
                    continue
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        bad = there[name]()
                except Exception as error:  # noqa: BLE001  an audit says by an exception what is wrong
                    bad = f"{type(error).__name__}: {error}"
                if bad:
                    faults.append(f"{audit}.py：{name} fails: {str(bad)[:300]}")
                through[audit, name] = watch.taken()
    return through, faults


def recorded(games: Iterable[str]) -> dict[int, set[str]]:
    """For each function of the ROM what the recordings of these whole games hold of it: the kinds of what it wrote and asked."""
    kinds: dict[int, set[str]] = {}
    names = tuple(games)
    for events in table.read_games(names).values() if names else ():
        for event in events:
            if isinstance(event, table.Drawn):
                kinds.setdefault(event.screen, set()).update("数" if word.isdigit() or word == "-" else "词" for word in event.words)
            elif isinstance(event, table.Asked):
                for _call, function in event.place.calls:
                    kinds.setdefault(function, set()).update(("上下限" if event.place.kind == "amount" else "选项", *(("问句",) if event.text else ())))
    return kinds
