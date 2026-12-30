"""The automatic player: does it see only what a player sees, does it write down why, and does it keep that to itself?"""

from __future__ import annotations

import ast
import hashlib
import importlib
import io
import pickle
import re
import sys
import tempfile
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import audit_result
import run_game

run_game._install_package_shell()
strategy = importlib.import_module(f"{run_game.PKG}.data.auto_player_strategy")
values = importlib.import_module(f"{run_game.PKG}.data.auto_player_values")
army = importlib.import_module(f"{run_game.PKG}.data.auto_player_army")
plan = importlib.import_module(f"{run_game.PKG}.data.auto_player_plan")
sight = importlib.import_module(f"{run_game.PKG}.data.auto_player_sight")
comparison = importlib.import_module("strategy_comparison")
console = importlib.import_module(f"{run_game.PKG}.game.game_loop")
play_log = importlib.import_module(f"{run_game.PKG}.game.play_log")
commands = strategy.commands

PLANNER = ("values", "army", "route", "war", "supply", "home", "people", "talks", "plan")
LIBRARY = {"__future__", "collections", "collections.abc", "dataclasses", "math", "typing"}
BANNED_NAMES = {
    "eval", "exec", "compile", "open", "globals", "locals", "vars", "dir", "getattr", "setattr", "delattr", "hasattr", "__import__", "type", "object", "super",
}
PLAIN_TYPES = (dict, list, set, frozenset, tuple, str, int, float, deque, type(iter(())))
RULER, SCENARIO, SEED, MONTHS = 2, 0, 20260101, 5


# ---- 1. the source of the planner ------------------------------------------------------------------------------------
def words_of(tree: ast.AST) -> set[str]:
    """The names a module makes itself: functions, classes, fields, constants, arguments and attributes of ``self``."""
    made: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            made.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            made.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and isinstance(node.value, ast.Name) and node.value.id == "self":
            made.add(node.attr)
    return made


def outside(source: str, made: set[str]) -> list[str]:
    """Everything in a planner module that reaches beyond the planner, its values and the few helpers of the library."""
    found = []
    plain = {name for kind in PLAIN_TYPES for name in dir(kind) if not name.startswith("_")}
    for node in ast.walk(ast.parse(source)):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            found += [f"line {line}: import {alias.name}" for alias in node.names if alias.name not in LIBRARY]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [module] if module else [alias.name for alias in node.names]
            good = all(name in LIBRARY for name in names) if node.level == 0 else (
                node.level == 1 and all(name.startswith("auto_player_") and name.removeprefix("auto_player_") in PLANNER for name in names))
            if not good:
                found.append(f"line {line}: from {'.' * node.level}{module} import {', '.join(alias.name for alias in node.names)}")
        elif isinstance(node, ast.Name) and (node.id in BANNED_NAMES or node.id in ("state", "commands")):
            found.append(f"line {line}: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr not in made and node.attr not in plain:
            found.append(f"line {line}: .{node.attr}")
        elif isinstance(node, ast.arg) and node.arg in ("state", "game"):
            found.append(f"line {line}: argument {node.arg}")
    return found


def check_source() -> str:
    sources = {name: (ROOT / f"auto_player_{name}.py").read_text(encoding="utf-8") for name in PLANNER}
    made = set().union(*(words_of(ast.parse(source)) for source in sources.values())) | {"look"}
    for name, source in sources.items():
        found = outside(source, made)
        assert not found, f"auto_player_{name}.py reaches past the gate: {'; '.join(found[:5])}"
    bad = (
        "from . import commands", "import pickle", "def f(plan):\n    return plan.world.state", "def f(state):\n    return 1",
        "def f(plan):\n    return plan.world.city(1).gba_runtime_raw_record", "def f(plan):\n    return plan._look.__closure__",
        "def f(city):\n    return getattr(city, 'soldiers')", "from .auto_player_sight import city_name",
    )
    missed = [source for source in bad if not outside(source, made)]
    assert not missed, f"the check of the source does not see {missed}"
    keeps = [ast.unparse(node) for node in ast.walk(ast.parse(sources["plan"])) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sight"]
    assert set(keeps) == {"sight.look"}, f"the planner takes more than the look from its gate: {keeps}"
    return f"{len(sources)} planner modules name nothing outside the planner; {len(bad)} wrong modules are found"


# ---- 2. the planner without a game -----------------------------------------------------------------------------------
def made_up_world(grade: int) -> Any:
    """Four cities in a row: two own, one of another ruler behind a page of the given grade, one empty."""
    def officer(number: int, city: int, post: int, shown: int, **more: Any) -> Any:
        abilities = {"leadership": 90 - number, "martial": 70, "intelligence": 60, "politics": 65, "charm": 55} if shown >= 3 else {}
        if shown >= 4 and post not in (0, 11):
            abilities["loyalty"] = 70
        if shown >= 5:
            abilities["skills"] = frozenset((0, 1, 2, 9))
        return values.Officer(number, f"甲{number}", post, city, 30, 0, **abilities, **more)

    def city(number: int, owner: int, shown: int, near: tuple[int, ...], men: int, people: tuple[Any, ...]) -> Any:
        numbers = dict.fromkeys(("development", "flood", "commerce", "tech"), 60)
        numbers.update(population=2000, gold=6000, food=9000, loyalty=70, rams=0, catapults=0, repeaters=0) if shown else numbers.clear()
        if shown >= 2:
            numbers.update(soldiers=men, training=60, morale=60, horses=0, bows=0, strong_bows=0)
        if owner == 0:
            numbers.update(free=(), prisoners=(), rank=1, prices=(10, 6, 25, 35, 20), investments=(0, 0, 0, 0), policy_officers=((), (), (), ()))
        return values.City(number, f"城{number}", owner, shown, False, near, number // 2, people[0].id if people else values.NONE, officers=people, **numbers)

    own = tuple(officer(number, 0, {0: 0, 1: 9}.get(number, 4), 5, idle=True) for number in range(8))
    rear = tuple(officer(number, 1, {10: 9}.get(number, 4), 5, idle=True) for number in range(10, 14))
    foe = tuple(officer(number, 2, {20: 0}.get(number, 4), grade) for number in range(20, 23))
    cities = (
        city(0, 0, 5, (1, 2), 300, own), city(1, 0, 5, (0, 3), 200, rear), city(2, 1, grade, (0, 3), 90, foe), city(3, values.NO_FORCE, 0, (1, 2), 0, ()),
    )
    return values.World(190, 3, 0, False, cities, (values.Force(0, "甲", values.UNKNOWN, 0, 0), values.Force(1, "乙", 60, 0, 2)))


class StillGate:
    """A gate that always shows the same map."""

    def __init__(self, world: Any) -> None:
        self.look = lambda before=None, changed=(): world


# What a part writes down without an order and without a reason: the aim of the month, the numbers of a city, what became of a war, a yes.
SAYS_ITSELF = {"aim", "city", "taken", "accept", "second army"}


def faults_of_record(rows: list[dict[str, Any]]) -> list[str]:
    """What is wrong with the diagnostic record: no part, no numbers, a value that is not plain, a failure or a part that waits without a reason."""
    found = []
    for row in rows:
        where = f"month {row.get('month_index')}, {row.get('part')}, {row.get('chosen')}"
        if not row.get("part") or not row.get("chosen") or not isinstance(row.get("month_index"), int):
            found.append(f"{where}: unnamed")
        if not row.get("inputs") and row.get("reason") != "no neighbour to attack":
            found.append(f"{where}: no inputs")
        if row.get("ok") is not True and not row.get("reason"):
            found.append(f"{where}: failed without a reason")
        if row.get("score") is None and not row.get("reason") and row.get("chosen") not in SAYS_ITSELF:
            found.append(f"{where}: gives no order and no reason")
        for table in (row.get("inputs", {}), *row.get("rejected", ())):
            found += [f"{where}: {name} = {value!r}" for name, value in table.items() if not isinstance(value, (int, float, str, list, type(None)))]
        found += [f"{where}: a rejected choice without a reason" for other in row.get("rejected", ()) if "score" not in other and not other.get("why")]
    return found


def check_planner_alone() -> str:
    given, unknown = 0, 0
    for grade in range(6):
        planner = plan.Planner(StillGate(made_up_world(grade)))
        planner.month_begins(1)
        for _step in range(300):
            order = planner.next_order()
            if order is None:
                break
            given += 1
            planner.told(True, ())
        else:
            raise AssertionError(f"with a report of grade {grade} the orders of one month do not end")
        faults = faults_of_record(planner.record)
        assert not faults, f"grade {grade}: {'; '.join(faults[:3])}"
        marks = sum(value == "unknown" for row in planner.record if row["part"] == "attack" for value in row["inputs"].values())
        assert (marks > 0) == (grade < 2), f"with a report of grade {grade} {marks} numbers of the attack are marked unknown"
        unknown += marks
    for wrong in ({"month_index": 1, "part": "a", "chosen": "b", "inputs": {"x": 1}, "ok": False, "reason": ""},
                  {"month_index": 1, "part": "a", "chosen": "b", "inputs": {"x": object()}, "ok": True, "reason": ""},
                  {"month_index": 1, "part": "a", "chosen": "b", "inputs": {}, "ok": True, "reason": "", "score": 1.0},
                  {"month_index": 1, "part": "a", "chosen": "wait", "inputs": {"x": 1}, "ok": True, "reason": "", "score": None}):
        assert faults_of_record([wrong]), f"the check of the record does not see {wrong}"
    for use in (bool, lambda mark: mark < 1, lambda mark: mark + 1):
        try:
            use(values.UNKNOWN)
        except TypeError:
            continue
        raise AssertionError("an unknown number can be used like a number")
    world = made_up_world(1)
    slow = replace(world.cities[0].officers[2], politics=20)
    home = replace(world.cities[0], officers=tuple(slow if officer.id == slow.id else officer for officer in world.cities[0].officers))
    planner = plan.Planner(StillGate(replace(world, cities=(home, *world.cities[1:]))))
    planner.month_begins(1)
    while planner.next_order() is not None:
        planner.told(True, ())
    turned_down = [row["rejected"] for row in planner.record if row["part"] == "spying" and row["chosen"] == "spy"]
    assert turned_down and all([other["officer"] for other in row] == [slow.id] for row in turned_down), f"the spying does not say whom it turned down: {turned_down}"
    return f"{given} orders on a made-up map seen with six grades, {unknown} unknown numbers marked"


def fought_for(city: Any, own: bool) -> Any:
    """The city as the gate has to show it while a battle goes on in it."""
    hidden = dict.fromkeys((*sight._CITY_FIELDS, "free", "prisoners", "rank"), values.UNKNOWN)
    if not own:
        hidden.update(officers=values.UNKNOWN, governor_id=values.NONE)
    return replace(city, fighting=True, prices=(), investments=(), policy_officers=(), **hidden)


def check_battles_that_go_on() -> str:
    """From the second month on cities are fought for: nothing starts there, and nothing hidden is asked for.  Spies and searches go to a 方面."""
    given = 0
    for grade, places in ((grade, places) for grade in range(6) for places in ((0,), (1, 2), (0, 2))):
        world = made_up_world(grade)
        planner = plan.Planner(StillGate(world))
        planner.month_begins(1)
        cities = tuple(fought_for(city, city.force_id == 0) if city.id in places else city for city in world.cities)
        planner._look = StillGate(replace(world, cities=cities)).look
        planner.month_begins(2)
        for order in iter(planner.next_order, None):
            given += 1
            there = {order.city_id} if order.kind in ("spy", "search") else {order.city_id, order.target_id}
            assert not there & set(places), f"{order.kind} from {order.city_id} to {order.target_id}, where a battle goes on"
            planner.told(True, ())
        faults = faults_of_record(planner.record)
        assert not faults, f"a battle that goes on, grade {grade}: {'; '.join(faults[:3])}"
    return f"{given} orders beside own and foreign cities that are fought for, none of them there"


def check_answers() -> str:
    """The officers of several duels are named one after another; ``0x080AEB52`` takes nobody twice."""
    planner = plan.Planner(StillGate(made_up_world(2)))
    rows = ((3, "甲3 配置済"), (4, "甲4 配置済"), (5, "甲5"), (6, "甲6"))
    row = planner.answer(values.Question(address=0x0804F0AE, text="", rows=rows))
    assert row == 2, f"the next fighter of the duels is row {row}, who has a place already"
    units = {"cells": (5, 7, 9), "chief_cell": 5}
    said = [planner.answer(values.Question(address=address, text="", menu=("移動", "委任"), **units))
            for address in (0x08032F54, 0x0804B586, 0x0804B474, 0x0804B586, 0x0804B50A)]
    assert said == [1, 5, 0, 7, 1], f"a unit joins an army that obeys already: {said}"
    try:
        planner.answer(values.Question(address=0x08000000, text=""))
    except LookupError:
        return "the duels take the first officer without a place, a new unit of an army that obeys is handed over; a question without an answer stops the game"
    raise AssertionError("a question nobody has thought of is answered")


# ---- 3. the words of the player's log ---------------------------------------------------------------------------------
REPORT_WORDS = {  # Latin words that belong to the head of a report
    "GBA", "COM", "AI", "RNG", "seed", "True", "False", "normal", "advanced", "player_fast_unify", "com_builtin", "run_game", "py", "Player", "text", "x",
}


def inner_words(text: str, allowed: set[str] = frozenset()) -> list[str]:
    """Words and numbers in a text for the player that only the planner can have put there."""
    found = [word for word in ("评分", "得分", "分数", "权重", "公式", "诊断", "突破口", "候选", "未知数") if word in text]
    found += [word for word in re.findall(r"[A-Za-z_]{2,}", text) if word not in allowed and not re.fullmatch(r"[A-Fa-f]+", word)]
    return found + re.findall(r"\d+\.\d+", text)


def check_words(records: list[dict[str, Any]], title: str) -> None:
    found = inner_words(play_log.report(records))
    assert records and not found, f"{title}: the log of the player has {found[:5]}"
    typed = "\n".join(str(record["answer"]) for record in records if record["kind"] == "ask")
    found = re.findall("[ぁ-んァ-ヶ売買歩騎強連軍衝発]", typed)
    assert not found, f"{title}: Japanese signs in the Chinese log: {found[:5]}"


def check_report_words() -> str:
    for name in ("player_fast_unify", "com_builtin"):
        found = inner_words("\n".join(strategy.strategy_policy_lines(name)), REPORT_WORDS)
        assert not found, f"the rules of {name} have {found}"
    for bad in ("突破口集结 3", "score=1.5", "need 40", "评分 12", "1.35"):
        assert inner_words(bad), f"the check of the words does not see {bad!r}"
    return "the rules in the head of the reports are written for a reader"


# ---- 4. played games ---------------------------------------------------------------------------------------------------
def memory_of(state: Any) -> str:
    """Every value of the running game, the seed of the random numbers among them."""
    return hashlib.sha256(pickle.dumps(state)).hexdigest()


@contextmanager
def replaced(owner: Any, name: str, new: Any) -> Iterator[None]:
    old = getattr(owner, name)
    setattr(owner, name, new)
    try:
        yield
    finally:
        setattr(owner, name, old)


def played(months: int = MONTHS, log: Any = None) -> tuple[Any, Any]:
    """The same few months every time; the result and the state the game ends with."""
    state = comparison._prepare_state(SCENARIO, SEED)
    result = strategy.run_external_player_strategy(
        state, RULER, scenario_id=SCENARIO, difficulty="normal", history_mode="shijitsu", seed=SEED, max_months=months, config=strategy.StrategyConfig(),
        play_log=log)
    return result, state


def with_log(run: Callable[[Any], Any]) -> tuple[Any, list[dict[str, Any]]]:
    """What ``run(log)`` gives, and the records of the player's log it has written."""
    with tempfile.TemporaryDirectory() as folder:
        log = play_log.PlayLog(Path(folder) / "game.jsonl")
        try:
            given = run(log)
        finally:
            log.close()
        return given, play_log.read_records(log.path)


def check_game() -> tuple[str, list[dict[str, Any]], Any]:
    """The record beside the orders the game got."""
    looks = {"looks": 0, "questions": 0}
    real = sight.Sight

    def watched(state: Any, name: str, function: Callable[..., Any]) -> Callable[..., Any]:
        def run(*args: Any, **kwargs: Any) -> Any:
            looks[name] += 1
            if looks[name] % 11 != 1:
                return function(*args, **kwargs)
            before = memory_of(state)
            shown = function(*args, **kwargs)
            assert memory_of(state) == before, f"the {name[:-1]} of the player has changed the game"
            return shown
        return run

    class WatchedGate:
        def __init__(self, state: Any, force_id: int) -> None:
            gate = real(state, force_id)
            self.look = watched(state, "looks", gate.look)
            self.question = watched(state, "questions", gate.question)

    with replaced(strategy, "Sight", WatchedGate):
        (result, state), records = with_log(lambda log: played(log=log))
    orders = [action for month in result.month_records for action in month.actions]
    faults = faults_of_record(result.diagnostics)
    assert not faults, "; ".join(faults[:3])
    for part in ("attack", "works"):
        assert any(row["rejected"] for row in result.diagnostics if row["part"] == part), f"{part} names no choice that it did not take"
    given = [row for row in result.diagnostics if row["score"] is not None]
    assert orders and len(orders) == len(given), f"{len(orders)} orders, {len(given)} of them in the record"
    for action, row in zip(orders, given, strict=True):
        assert (action.ok, action.source_city_id) == (row["ok"], row["city"]), f"{action.simulated_input}: the record says {row}"
        said = [line for line in action.output.splitlines() if line]
        assert row["ok"] or not said or said[-1] in row["reason"], f"{action.simulated_input}: the reason of the failure is not {said[-1]!r}"
    check_words(records, "the game of a player")
    return f"{len(orders)} orders in {result.months_run} months, all in the record; {looks['looks']} looks and {looks['questions']} questions change nothing", records, state


def check_record_is_mute(records: list[dict[str, Any]], state: Any) -> str:
    """The same game with every number of the record falsified: whoever used the record for a decision or a sentence would play or write another one."""
    real = values.Decision.as_dict

    def falsified(decision: Any) -> dict[str, Any]:
        row = real(decision)
        return {**row, "score": -1.0, "inputs": {name: 987654321 for name in row["inputs"]}, "rejected": [], "reason": "zzz"}

    with replaced(values.Decision, "as_dict", falsified):
        (other, other_state), other_records = with_log(lambda log: played(log=log))
    assert memory_of(state) == memory_of(other_state), "the same seed gives another game, or the record is read again by the planner"
    assert records == other_records, "the text for the player depends on the record"
    assert all(row["reason"] == "zzz" for row in other.diagnostics), "the second game kept another record"
    return "the same seed gives the same game and the same text, whatever stands in the record"


def check_gone_ruler() -> str:
    """The game has no name for a ruler without a city; the log names him by the one he had."""
    real_owners, real_name, asked = strategy.owners, strategy.force_name, []

    def owners(state: Any) -> tuple[int, ...]:
        asked.append(real_owners(state))
        return asked[-1] if len(asked) == 1 else tuple(RULER + 1 if owner == RULER else owner for owner in asked[-1])

    def force_name(state: Any, force_id: int) -> str:
        return "" if len(asked) > 1 and force_id == RULER else real_name(state, force_id)

    with replaced(strategy, "owners", owners), replaced(strategy, "force_name", force_name):
        result, _state = played(1)
    name = result.selected_force_name
    events = result.month_records[-1].events
    lost = [line for line in events if line.startswith("【失城】")]
    assert name and lost and all(f"：{name} → " in line for line in lost), f"a lost city without its ruler: {lost[:2]}"
    assert f"【灭亡】{name} 失去全部城池" in events, f"the end of a ruler without his name: {events[-1]}"
    return "a ruler who is gone keeps his name in the log"


def check_wanderer() -> str:
    """A question of ``0x080199F8`` to a ruler without a city ends his game; to a ruler with a city it is a failure, and so is a month that does not end."""
    def asked(self: Any) -> None:
        self._ask({"stop_addr": 0x080199F8})

    def stands(_self: Any) -> None:
        """The turn is not over."""

    def gone(state: Any) -> tuple[int, ...]:
        first = not seen
        seen.append(1)
        return tuple(RULER + 1 if owner == RULER and not first else owner for owner in real_owners(state))

    real_owners, seen, said = strategy.owners, [], io.StringIO()
    state = comparison._prepare_state(SCENARIO, SEED)
    with replaced(strategy, "owners", gone), replaced(strategy.NativeGame, "rest", asked), redirect_stdout(said):
        result = strategy.run_external_player_strategy(
            state, RULER, scenario_id=SCENARIO, difficulty="normal", history_mode="shijitsu", seed=SEED, max_months=3,
            progress_label="the wanderer", progress_interval=1)
    assert len(result.month_records) == 1 and result.month_records[0].events[-1].startswith("【灭亡】"), f"a wandering ruler plays on: {result.month_records[-1].events[-2:]}"
    assert said.getvalue().startswith("  progress the wanderer month=1 summary="), f"the progress of a month: {said.getvalue()!r}"
    for rest, words in ((asked, "month 1: a question to a ruler without a city, but the selected ruler has one"), (stands, "month 1 stopped at choice_080c6478")):
        with replaced(strategy.NativeGame, "rest", rest):
            try:
                played(1)
            except RuntimeError as failure:
                assert str(failure).startswith(words), f"{failure}, wanted {words}"
                continue
        raise AssertionError(f"no failure: {words}")
    return "the game of a ruler without a city ends at the first question; a question to a ruler with one and a month that stops are failures"


def check_computer_alone() -> str:
    """No part of the automatic player may run in a game of the built-in computer."""
    def trap(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("com_builtin has entered the automatic player")

    owners = [(plan.Planner, "__init__"), (sight.Sight, "__init__"), (strategy.Keys, "__init__"), (strategy.FastUnifyPlayer, "__init__"), (army.Commander, "__init__")]
    kept = [(owner, name, getattr(owner, name)) for owner, name in owners]
    try:
        for owner, name in owners:
            setattr(owner, name, trap)
        state = comparison._prepare_state(SCENARIO, SEED)
        result, records = with_log(lambda log: strategy.run_builtin_com_strategy(
            state, RULER, scenario_id=SCENARIO, difficulty="normal", history_mode="shijitsu", seed=SEED, max_months=2, play_log=log))
    finally:
        for owner, name, old in kept:
            setattr(owner, name, old)
    assert result.months_run == 2 and not result.diagnostics and not any(month.actions for month in result.month_records), "com_builtin has a record"
    check_words(records, "the game of the computer")
    return "com_builtin never enters the automatic player"


def check_grades(state: Any) -> str:
    """A foreign city with every grade of report, beside the two pages ``0x080C1AC8`` of the game itself."""
    look = sight.Sight(state, RULER).look
    world = look()
    fields = {**{at: name for name, at in sight._CITY_FIELDS.items()}}
    compared = 0
    grid = bytes(state.gba_global_02013500_raw)
    cities = [city for city in world.cities if city.force_id not in (RULER, values.NO_FORCE) and not city.fighting and city.officers][:4]
    try:
        for city in cities:
            for grade in range(6):
                raw = bytearray(grid)
                raw[sight._REPORT_GRID + RULER * 0x2B + city.id] = grade
                state.gba_global_02013500_raw = bytes(raw)
                shown = look(world, (city.id,)).city(city.id)
                for page in (0, 1):
                    payload = commands._gba_info_cityinfo_payload_080c1ac8(state, city.id, grade, page)
                    for line in payload["fields_080c1ac8"]:
                        if line["field"] == 0xFF:
                            continue
                        number = vars(shown)[fields[line["field"]]]
                        written = "----" if number is values.UNKNOWN else str(number * 100 if line["field"] == 15 else number)
                        assert written == line["value"], f"{city.name}, grade {grade}, {line['label']}: the page shows {line['value']}, the gate {written}"
                        compared += 1
                assert {shown.free, shown.prisoners, shown.rank} == {values.UNKNOWN} and not shown.prices and not shown.investments, f"{city.name} shows its own ruler's pages"
                for officer in shown.officers:
                    seen = values.known(officer.leadership, officer.martial, officer.intelligence, officer.politics, officer.charm)
                    assert seen == (grade >= 3) and (grade >= 4 or officer.loyalty is values.UNKNOWN) and values.known(officer.skills) == (grade >= 5), (
                        f"{officer.name}, grade {grade}: too much or too little of him is seen")
                    assert not officer.idle and not officer.task, f"{officer.name}: the task of a foreign officer is seen"
    finally:
        state.gba_global_02013500_raw = grid
    return f"{compared} numbers of {len(cities)} foreign cities agree with the pages of the game, the hidden ones hidden"


def check_fought_for(state: Any) -> str:
    """The sign of a battle ``+0x56 & 0x300`` on own and foreign cities: their pages are gone, the officers of a foreign one too."""
    look = sight.Sight(state, RULER).look
    world = look()
    quiet = [city for city in world.cities if city.force_id != values.NO_FORCE and not city.fighting and city.officers]
    own = [city for city in quiet if city.force_id == RULER]
    foreign = [city for city in quiet if city.force_id != RULER]
    assert own and foreign, "no own or no foreign city to look at"
    for city in (*own[:3], *foreign[:6]):
        kept = state.memory[commands._gba_city_place(city.id, 0x57)]
        try:
            for mask in (0x100, 0x200):
                commands._gba_city_put(state, city.id, 0x57, kept | mask >> 8, 1)
                shown = look(world, (city.id,)).city(city.id)
                wanted = fought_for(city, city.force_id == RULER)
                more = [name for name, value in vars(wanted).items() if vars(shown)[name] != value]
                assert not more, f"{city.name} is fought for, and the gate shows {', '.join(more)}"
        finally:
            commands._gba_city_put(state, city.id, 0x57, kept, 1)
    return f"{len(own[:3])} own and {len(foreign[:6])} foreign cities hide their pages while they are fought for"


def check_rulers(state: Any) -> str:
    """Every line of the list ``0x080C33C8`` as the command line prints it, beside the rulers of the gate; each has another treaty."""
    table = console.SangokushiGame._ruler_table_080c33c8
    raw = bytearray(state.gba_global_02013500_raw)
    for other in range(0x15):
        if other != RULER:
            raw[0x36 + RULER * 0x15 + other] = raw[0x36 + other * 0x15 + RULER] = 2 * other + 1  # 0x02013536, months
    with replaced(state, "gba_global_02013500_raw", bytes(raw)), replaced(state, "gba_strategic_com_current_force_byte_0201069c", RULER):
        world = sight.Sight(state, RULER).look()
        for force in world.forces:
            _head, (line,) = table(SimpleNamespace(state=state), [{"id": force.id, "name": force.name}])
            years, months = divmod(force.pact_months, 12)
            wanted = [
                force.name, str(force.hostility) if values.known(force.hostility) else "---",
                (f"{years}年" if years else "") + (f"{months}个月" if months else "") or "------", sight.city_name(force.city_id),
            ]
            assert line.split() == wanted, f"the list of rulers shows {line.split()}, the gate {wanted}"
    assert sum(force.pact_months > 0 for force in world.forces) == len(world.forces) - 1 > 3, "the gate leaves rulers or treaties out"
    return f"{len(world.forces)} rulers and their treaties agree with the list of the game"


def check_caught_wanderer(state: Any) -> str:
    """``0x0805158C``: the guards of an own city have caught an officer of a wandering ruler; he is asked to serve, then jailed."""
    roving, state = strategy.roving, pickle.loads(pickle.dumps(state))
    player = strategy.FastUnifyPlayer(strategy.StrategyConfig())
    game = player.game = strategy.NativeGame(state, player.console)
    owned = sight.owners(state).index(RULER)
    ruler = commands.gba_city_valid_word_080abcd4(state, owned) & 0xFFFF
    choices = []
    with game.running(), commands.gba_player_console(game._ask):
        for officer, agrees in ((ruler + 1, True), (ruler + 1, False), (ruler + 2, False), (ruler + 2, True)):
            with replaced(roving, "changes_side_080512f8", lambda *_args, answer=agrees: answer):
                try:
                    choices.append(roving.judged_by_player_0805158c(state, ruler, officer))
                except strategy.SelectedForceWanders:
                    raise AssertionError("the owner of a city is taken for a ruler without one") from None
    assert choices == [0, 2, 2, 0], f"caught wanderers are judged {choices}"
    return "a wanderer caught in an own city is asked to serve, and jailed when he refuses"


def check_rewarded_elsewhere(state: Any) -> str:
    """``0x0809B6D0``: an officer whom his former ruler has rewarded this month is not in the list; the others get their gold."""
    said = []
    for already in (1, 2):
        copied = pickle.loads(pickle.dumps(state))
        city = next(city for city, owner in enumerate(sight.owners(copied)) if owner == RULER and len(sight._listed(copied, city, 0x10)) > 2)
        game = strategy.NativeGame(copied)
        rows = commands._gba_reward_candidates_0809b6d0(copied, city)
        two = tuple(rows[:2])
        for officer in two[:already]:
            commands._gba_set_officer_bits_08007a0c(copied, officer, 0x2000)
        rows = commands._gba_reward_candidates_0809b6d0(copied, city)
        assert not set(two[:already]) & set(rows) and set(two[already:]) <= set(rows), f"the list {rows} of city {city} with {two[:already]} rewarded"
        world = sight.Sight(copied, RULER).look()
        _cells, answers, typed = strategy.Keys(game)._reward(values.Order("rewards", "reward", city, city, two, 40), world.city(city), world)
        reply = answers["picker_080af768"]({"picker_rows_080af768": tuple({"id": officer} for officer in rows)})
        names = [world.officer(officer).name for officer in two]
        assert reply == (tuple(rows.index(officer) for officer in two[already:]) or strategy.NONE), f"the marks {reply} in the list {rows}"
        assert all((name in typed()) == (place >= already) for place, name in enumerate(names)), f"{typed()} names {names}"
        said.append(len(two) - already)
    return f"of two officers {said[0]} is rewarded when his former ruler was first with the other, and {said[1]} when he was with both"


def check_failures_stop() -> str:
    """A failure inside the planner ends the game; nobody catches it and plays on."""
    class Failure(Exception):
        pass

    def fails(*_args: Any, **_kwargs: Any) -> None:
        raise Failure

    for part in ("month_begins", "next_order", "told", "answer"):
        with replaced(plan.Planner, part, fails):
            try:
                played(1)
            except Failure:
                continue
        raise AssertionError(f"the game goes on after a failure in Planner.{part}")
    return "a failure of the planner ends the game"


def main() -> int:
    game: list[Any] = []

    def played() -> str:
        text, *rest = check_game()
        game.extend(rest)
        return text

    def said(check: Callable[..., str], *words: int) -> Callable[[], None]:
        def run() -> None:
            print(f"{check.__name__.removeprefix('check_')}: {check(*(game[word] for word in words))}")
        return run

    alone = (check_source, check_planner_alone, check_battles_that_go_on, check_answers, check_report_words)
    of_the_state = (check_grades, check_fought_for, check_rulers, check_caught_wanderer, check_rewarded_elsewhere)
    checks = (*((check, ()) for check in alone), (played, ()), (check_record_is_mute, (0, 1)), *((check, (1,)) for check in of_the_state),
              *((check, ()) for check in (check_failures_stop, check_gone_ruler, check_wanderer, check_computer_alone)))
    return audit_result.parts("auto_player_audit", ((check.__name__.removeprefix("check_"), said(check, *words)) for check, words in checks))


if __name__ == "__main__":
    raise SystemExit(audit_result.ended("auto_player_audit", main))
