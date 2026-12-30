"""The runner of the comparison: made-up ends, and short games really played.

The five classes of an end and the sentence of each; what happens to a number of the force table that gets a new ruler; a game
that stops, one whose process is killed, one that goes on from what was kept, the same game in another process; the numbers of a
game counted once more from the game that was kept; the command line; the summary of a folder.  Some worlds are led to their end by
the game's own functions, for no short game gets there by itself.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import ctypes
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
import audit_result
import strategy_comparison as runner

player, commands = runner.auto_player_strategy, runner.commands
WORLD = runner.Case(5, -1, runner.COMPUTER, "advanced", "kasou", 7)
RULER = runner.Case(5, 1, "player_fast_unify", "normal", "shijitsu", 11)
FELL = runner.Case(3, -1, runner.COMPUTER, "normal", "shijitsu", 4)  # force 1 loses 江夏 in the fifth month
checks, faults = 0, []


def check(what: str, fine: bool, seen: Any = "") -> None:
    global checks
    checks += 1
    if not fine:
        faults.append(f"{what}: {seen}")
        print(f"FAULT {what}: {str(seen)[:600]}", flush=True)


def quiet(run: Callable[..., Any], *args: Any) -> Any:
    with contextlib.redirect_stdout(io.StringIO()):
        return run(*args)


def same_end(what: str, one: dict[str, Any], other: dict[str, Any]) -> None:
    wrong = [key for key in sorted({*one, *other} - {"seconds"}) if one.get(key) != other.get(key)]
    check(what, not wrong, [(key, str(one.get(key))[:80], str(other.get(key))[:80]) for key in wrong])


# ---- made-up ends --------------------------------------------------------------------------------------------------
def made_up_ends() -> None:
    plain = {
        "months": 12, "asked": 12, "timeout": True, "stop": None, "announced": False, "unified_by": None, "unified_name": "",
        "rulers_left": ["甲", "乙"], "empty_cities": 3,
    }
    over = {**plain, "months": 9, "timeout": False}
    stop = {"sentence": "ValueError: 0x080658D4 x", "address": "0x080658D4", "place": ["a.py:1 f", "commands.py:2 g"]}
    lost = {"month": 5, "date": [191, 4], "city": "城", "battle": True, "by": 2, "by_name": "乙"}
    holds, gone = {"last_city": None, "exists": True, "cities": [3, 2]}, {"last_city": lost, "exists": False, "cities": [1, 0]}
    for what, end, ruler, name, month, words in (
        ("the months are over", plain, holds, runner.TIMEOUT, 12, "2 名君主"),
        ("one ruler and empty cities", {**plain, "rulers_left": ["甲"]}, holds, runner.TIMEOUT, 12, "只剩 甲 一名君主，另有 3 座空城，ROM 不结束游戏"),
        ("all cities his, not announced", {**plain, "rulers_left": ["甲"], "empty_cities": 0}, holds, runner.TIMEOUT, 12, "全部城池归 甲，ROM 尚未宣布统一"),
        ("a city found again", plain, {**holds, "last_city": lost}, runner.TIMEOUT, 12, "2 名君主"),
        ("the ruler unifies", {**over, "unified_by": 1, "unified_name": "甲", "announced": True}, holds, runner.UNIFIED, 9, "0x0807A4E4"),
        ("somebody else unifies", {**over, "unified_by": 2, "unified_name": "乙"}, holds, runner.OTHER_UNIFIED, 9, "由 乙 统一全国"),
        ("lost, then unified", {**over, "unified_by": 2, "unified_name": "乙"}, gone, runner.OTHER_UNIFIED, 9, "第 5 月（191年4月）最后一城 城 被 乙 攻取"),
        ("unified in the last month", {**over, "months": 12, "unified_by": 1}, holds, runner.UNIFIED, 12, "第 12 月"),
        ("the last city is taken", over, gone, runner.ELIMINATED, 5, "被 乙 攻取；势力已不存在（0x080658D4）"),
        ("lost while the world goes on", plain, gone, runner.ELIMINATED, 5, "最后一城 城"),
        ("without a battle", over, {**gone, "last_city": {**lost, "battle": False}}, runner.ELIMINATED, 5, "不经战斗归 乙"),
        ("the cities are empty", over, {**gone, "last_city": {**lost, "battle": False, "by": None, "by_name": ""}}, runner.ELIMINATED, 5, "成为空城"),
        ("the ruler wanders", over, {**gone, "exists": True}, runner.ELIMINATED, 5, "0x08052618"),
        ("an exception", {**over, "stop": stop}, holds, runner.STOP, 10, "0x080658D4：ValueError"),
        ("an exception behind a lost city", {**over, "stop": stop}, gone, runner.STOP, 10, "commands.py:2 g"),
        ("an exception in a unified world", {**over, "stop": stop, "unified_by": 1}, holds, runner.STOP, 10, "第 10 月"),
    ):
        seen = runner.classify(end, ruler, 1)
        check(what, seen[:2] == (name, month) and words in seen[2] and name in runner.CLASSES, seen)
    for what, end, ruler in (("an end without a reason", over, holds), ("a ruler who never had a city", plain, {**holds, "cities": [0, 0]})):
        try:
            check(what, False, runner.classify(end, ruler, 1))
        except ValueError:
            check(what, True)


def stop_sentences() -> None:
    def _gba_made_up_08012344(text: str) -> None:
        raise KeyError(text)

    for text, address in (("no address", "0x08012344"), ("0x080ABCDE stopped", "0x080ABCDE"), (f"{runner.ROOT} 0x02001234", "0x08012344")):
        try:
            _gba_made_up_08012344(text)
        except KeyError as error:
            seen = runner.describe_stop(error)
            check(f"stop at {address}", seen["address"] == address and seen["place"][-1].endswith("_gba_made_up_08012344"), seen)
            check("no path in a stop", runner.ROOT.name not in json.dumps(seen), seen)


def case_list() -> None:
    rulers = runner.enumerate_cases()
    games = runner.games_of(rulers, runner.STRATEGIES, runner.LEVELS, runner.MODES)
    kinds = collections.Counter(case.strategy for case in games)
    check("58 rulers", len(rulers) == 58 and len({(row["scenario_id"], row["force_id"]) for row in rulers}) == 58, len(rulers))
    check("256 games", kinds == {"player_fast_unify": 232, runner.COMPUTER: 24} and len({case.name for case in games}) == 256, kinds)
    check("other games have other seeds", len({case.seed for case in games}) == 256)
    for case in (WORLD, RULER, games[0], games[-1]):
        args = runner.parse_args(shlex.split(case.command(6))[3:])
        again = runner.games_of([row for row in rulers if row["scenario_id"] in args.scenario and (args.force is None or row["force_id"] in args.force)], args.strategy, [args.difficulty], [args.history_mode], args.seed)
        check("the command line names its game", again == [case] and args.months == 6, (case, again))


def fingerprints() -> None:
    """Every section of memory and the seed count."""
    state, sections = runner._prepare_state(WORLD.scenario, 7), runner.cartridge_save.SECTIONS
    plain, seen = runner.fingerprint(state), {runner.fingerprint(runner._prepare_state(WORLD.scenario, 8))}
    for _offset, address, size in sections:
        last = address + size - 1
        kept = state.read(last, 1)
        state.write(last, bytes((kept[0] ^ 1,)))
        seen.add(runner.fingerprint(state))
        state.write(last, kept)
    check("the fingerprint of the memory", len(sections) == 16 and len(seen) == 17 and plain not in seen and plain == runner.fingerprint(runner._prepare_state(WORLD.scenario, 7)), len(seen))


def orders_by_kind() -> None:
    """Made-up orders of a player."""
    order = player.StrategyAction
    months = [
        [order("war", True, "", "won"), order("recruit", False, "", "asked\n  nobody came  \n\n"), order("recruit", False, "", " nobody came")],
        [order("recruit", True, "", "came"), order("war", False, "", ""), order("recruit", False, "", "no gold")],
    ]
    seen = runner._orders(RULER, SimpleNamespace(records=[SimpleNamespace(actions=actions) for actions in months]))
    check("orders by kind", seen[0] == {"war": [2, 1], "recruit": [4, 3]}, seen[0])
    check("reasons of failed orders", sorted(seen[1]) == [["recruit", "no gold", 1], ["recruit", "nobody came", 2], ["war", "没有说明", 1]] and seen[1][0][2] == 2, seen[1])


def the_program(folder: Path) -> None:
    """What makes another program."""
    (folder / "game" / "game_data").mkdir(parents=True)
    folders, (runner.ROOT, runner.GAME) = (runner.ROOT, runner.GAME), (folder, folder / "game")
    marks = []
    try:
        for name, content in (
            ("a.py", b"1\n2\n"), ("game/game_data/x.csv", b"a,b\n"), ("a.py", b"1\n3\n"), ("game/game_data/x.csv", b"a,c\n"), ("game/game_data/y.csv", b""), ("game/b.py", b""),
            ("a.py", b"1\r\n3\r\n"), ("a_audit.py", b"1"), ("notes.txt", b"1"),
        ):
            (folder / name).write_bytes(content)
            marks.append(runner.program_fingerprint())
    finally:
        runner.ROOT, runner.GAME = folders
    check("code and data make the program", len(set(marks[:6])) == 6, marks)
    check("line ends, audits and other files do not", len(set(marks[5:])) == 1, marks[5:])


def the_command_line(folder: Path) -> None:
    """The games a call plays, and what it answers."""
    folder.mkdir()
    called, real = [], runner.play_all
    try:
        for words, games, strategies in (
            (["--difficulty", "both", "--history-mode", "both"], 256, 2), ([], 64, 2), (["--scenario", "5", "--force", "1", "--history-mode", "both"], 4, 2),
            (["--scenario", "5", "--scenario", "4", "--strategy", runner.COMPUTER, "--difficulty", "advanced"], 2, 1),
        ):
            for broken in ([], ["a_game"]):
                runner.play_all = lambda *args, broken=broken: called.append(args) or broken
                answer = quiet(runner.main, ["--out-dir", str(folder), "--workers", "3", "--months", "7", *words])
                (played, months, place, workers, *_rest), seen = called[-1], {(case.level, case.mode) for case in called[-1][0]}
                check(f"the games of {words}", (len(played), len({case.strategy for case in played}), len(seen)) == (games, strategies, 2 ** words.count("both")), (len(played), seen))
                check("months, folder, workers and answer", (months, place, workers, answer) == (7, folder, 3, len(broken)), (months, place, workers, answer))
        check("one ruler only", {case.force for case in called[4][0]} == {-1, 1}, called[4][0])
        check("the level is asked for", {case.level for case in called[-1][0]} == {"advanced"}, called[-1][0])
    finally:
        runner.play_all = real


def workers_at_once(folder: Path) -> None:
    """Never more processes than were asked for."""
    alive, most, start = [], [], runner._worker

    class Process:
        returncode = 1

        def __init__(self) -> None:
            self.looks = 0
            alive.append(self)

        def poll(self) -> int | None:
            most.append(len(alive))
            self.looks += 1
            if self.looks > 2 and self in alive:
                alive.remove(self)
            return None if self in alive else 1

    runner._worker = lambda *_args: Process()
    try:
        games = [RULER._replace(seed=seed, force=seed) for seed in range(7)]
        check("games without an end are named", quiet(runner.play_all, games, 1, folder, 3, 0) == [case.name for case in games])
        check("three at once", max(most) == 3, max(most))
    finally:
        runner._worker = start


# ---- worlds led to an end ------------------------------------------------------------------------------------------
@contextlib.contextmanager
def nudged(nudges: dict[int, Callable[[Any, Any], None]]) -> Iterator[None]:
    """Behind the month N the function ``nudges[N]`` gets the game and its memory."""
    real = runner.play_months

    def play(case: Any, months: int, state: Any, *, under_way: Any = None, between_months: Any = None, log: Any = None) -> Any:
        def between(now: Any) -> None:
            between_months(now)
            nudges.get(len(now.records), lambda _game, _state: None)(now.game, now.game.state)

        return real(case, months, state, under_way=under_way, between_months=between, log=log)

    runner.play_months = play
    try:
        yield
    finally:
        runner.play_months = real


def owners(state: Any) -> list[int]:
    return [commands.gba_city_owner_force_080a8960(state, city.id) & 0xFF for city in state.cities]


def people(state: Any, force: int) -> dict[int, list[int]]:
    """The officers of a ruler in every city, himself in front."""
    head = commands.gba_force_valid_word_080609b0(state, force) & 0xFFFF
    found = {city: [] for city in range(len(state.cities))}
    for officer in sorted(state.officers, key=lambda officer: officer.id != head):
        if bytes(officer.gba_runtime_a_raw_record)[0x0A] == force and officer.city_id in found:
            found[officer.city_id].append(officer.id)
    return found


def hand_over(state: Any, loser: int, winner: int) -> None:
    """All cities and officers of one ruler go to another one, and his force ends (``0x080658D4``)."""
    for officer in state.officers:
        record = bytes(officer.gba_runtime_a_raw_record)
        if record[0x0A] == loser and officer.id != commands.gba_force_valid_word_080609b0(state, loser) & 0xFFFF:
            commands._gba_set_owner_08006f7c(state, officer.id, winner)
    for city, owner in enumerate(owners(state)):
        if owner == loser:
            commands._gba_transfer_city_080ac004(state, city, winner)
    commands._gba_force_ends_080658d4(state, loser)


def worlds_led_to_their_end(folder: Path) -> None:
    rulers = [row["force_id"] for row in runner.enumerate_cases() if row["scenario_id"] == WORLD.scenario]
    first, second, third = rulers

    def all_to_the_first(_game: Any, state: Any) -> None:
        for loser in (second, third):
            hand_over(state, loser, first)
        for city, owner in enumerate(owners(state)):  # a city without an officer does not stay his
            if owner == runner.NOBODY or not people(state, first)[city]:
                commands._gba_transfer_city_080ac004(state, city, first)
                commands._gba_move_officer_08009d94(state, max(people(state, first).values(), key=len)[-1], city)

    with nudged({1: all_to_the_first}):
        end = runner.play_game(WORLD, 6, folder / "unified", "p", 1)
        won = runner.play_game(RULER._replace(force=first), 6, folder / "unified", "p")
        beaten = runner.play_game(RULER, 6, folder / "unified", "p")
    seen = {row["force"]: (row["class"], row["month"]) for row in end["ends"]}
    check("a unified world", seen == {first: (runner.UNIFIED, 2), second: (runner.OTHER_UNIFIED, 2), third: (runner.OTHER_UNIFIED, 2)}, seen)
    check("the announcement of the game", end["game_over"] and not end["timeout"] and "0x0807A4E4" in end["ends"][0]["cause"], end["ends"][0]["cause"])
    check("the losses before the unification", "最后一城" in end["ends"][1]["cause"], end["ends"][1]["cause"])
    check("the player unifies", [row["class"] for row in won["ends"]] == [runner.UNIFIED] and won["announced"], won["ends"][0]["cause"])
    row = beaten["ends"][0]
    check("another ruler unifies in the player's game", (row["class"], row["month"], beaten["timeout"]) == (runner.OTHER_UNIFIED, 2, False), row["cause"])
    check("his force has ended before the announcement", beaten["game_over"] and not beaten["announced"] and "月末全部城池归一人" in row["cause"], row["cause"])
    check("a game that is over is not kept", not list((folder / "unified").glob("*.game")))

    def only_the_first(_game: Any, state: Any) -> None:
        for loser in (second, third):
            hand_over(state, loser, first)

    with nudged({1: only_the_first}):
        end = runner.play_game(WORLD, 2, folder / "alone", "p")
        beaten = runner.play_game(RULER, 6, folder / "alone", "p")
    row = end["ends"][0]
    check("one ruler among empty cities", (row["class"], row["month"], end["unified_by"]) == (runner.TIMEOUT, 2, None) and f"另有 {end['empty_cities']} 座空城" in row["cause"] and end["empty_cities"] > 0, row["cause"])
    seen = beaten["ends"][0]["class"], beaten["ends"][0]["month"], beaten["timeout"], len(beaten["rulers_left"]), beaten["empty_cities"] > 0
    check("beaten by the one ruler among empty cities", seen == (runner.ELIMINATED, 2, False, 1, True), seen)

    looks, looked = [], commands._gba_same_owner_080ac4e4
    commands._gba_same_owner_080ac4e4 = lambda state: looks.append(looked(state)) or 0  # as if a city were under attack
    try:
        with nudged({1: all_to_the_first}):
            end = runner.play_game(WORLD, 2, folder / "unannounced", "p")
    finally:
        commands._gba_same_owner_080ac4e4 = looked
    seen = [(row["class"], row["month"]) for row in end["ends"]]
    check("all cities his before the game says so", 1 in looks and end["timeout"] and seen == [(runner.TIMEOUT, 2), (runner.ELIMINATED, 2), (runner.ELIMINATED, 2)] and "尚未宣布统一" in end["ends"][0]["cause"], (seen, end["ends"][0]["cause"]))

    own = []

    def attack(game: Any) -> None:
        game.wars.append(player.WarStart(game.month_index, second, 0, 0, first))
        game.battles.append(player.BattleFought(game.month_index, 0, (second,), (first,), first, "", 0, 0, True, first))

    def last_attack(game: Any, state: Any) -> None:
        attack(game)
        hand_over(state, second, first)

    def new_house(game: Any, state: Any) -> None:
        own[:] = sum(war.force_id == second for war in game.wars), sum(second in (*battle.attackers, *battle.defenders) for battle in game.battles)
        city, officers = max(people(state, first).items(), key=lambda row: len(row[1]))
        governor = officers[-1]
        commands._gba_found_force_0800a468(state, second, governor)
        commands._gba_transfer_city_080ac004(state, city, second)
        attack(game)

    with nudged({1: last_attack, 2: new_house}):
        end = runner.play_game(WORLD, 3, folder / "house", "p")
    old = next(row for row in end["ends"] if row["force"] == second)
    check("a new ruler with an old number", (old["class"], old["month"], old["cities"][-1], old["exists"]) == (runner.ELIMINATED, 2, 0, False), old)
    check("the new ruler is there", len(end["rulers_left"]) == 3 and len(end["ends"]) == 3, end["rulers_left"])
    check("his wars are not those of the old one", [old["wars"], old["battles"]] == own and min(own) > 0 and end["world"]["wars"] > sum(row["wars"] for row in end["ends"]), (old, own, end["world"]))

    with nudged({1: lambda _game, state: hand_over(state, RULER.force, first)}):
        end = runner.play_game(RULER, 6, folder / "lost", "p")
    row = end["ends"][0]
    check("the player's last city", (row["class"], row["month"], end["months"], end["timeout"]) == (runner.ELIMINATED, 2, 2, False) and "不经战斗归" in row["cause"], (row["class"], row["month"], row["cause"]))


def a_ruler_falls_in_battle(folder: Path) -> None:
    end = runner.play_game(FELL, 6, folder / "fell", "p")
    fallen = [(row["force"], row["month"], row["cities_lost"], "被 曹操 攻取" in row["cause"]) for row in end["ends"] if row["class"] == runner.ELIMINATED]
    check("a ruler falls in a real battle", fallen == [(1, 5, 1, True)], (fallen, [row["cause"] for row in end["ends"]]))


def counted_again(folder: Path) -> None:
    """The numbers of an end beside the game that was kept: its records, wars, battles and memory."""
    def held(text: str) -> dict[int, int]:
        return {int(force): int(count) for force, count in re.findall(r"(\d+):[^,]*? (\d+)城", text)}

    for case, place in ((FELL, "fell"), (RULER, "parts")):
        end = runner.read_end(folder / place / f"{case.name}.json")
        under_way, notes = runner.load_game(folder / place / f"{case.name}.game")
        game, records = under_way.game, under_way.records
        state, flags = game.state, int.from_bytes(bytes(game.state.gba_global_02013500_raw)[:4], "little")
        months = [held(records[0].force_snapshot), *(held(record.com_summary) for record in records)]
        for row in end["ends"]:
            force, fights = row["force"], [battle for battle in game.battles if battle.decided and battle.owner_after != battle.owner_before]
            count = collections.Counter(war.force_id for war in game.wars)[force], sum(force in {*battle.attackers, *battle.defenders} for battle in game.battles)
            changed = [sum(getattr(battle, name) == force for battle in fights) for name in ("owner_after", "owner_before")]
            check(f"the cities of {case.name} {force}", row["cities"] == [month.get(force, 0) for month in months], (row["cities"], months))
            check(f"the wars of {case.name} {force}", (row["wars"], row["battles"], row["cities_taken"], row["cities_lost"]) == (*count, *changed), (count, changed, row))
        empty, memory = 43 - sum(months[-1].values()), runner.fingerprint(state)
        check(f"empty cities of {case.name}", (end["empty_cities"], len(end["rulers_left"])) == (empty, len(months[-1])), (end["empty_cities"], empty))
        check(f"the seeds of {case.name}", end["seed_at_the_end"] == state.gba_rng_seed_word_020111bc != case.seed == end["case"]["seed"], end["seed_at_the_end"])
        check(f"the memory of {case.name}", end["fingerprint"] == end["fingerprints"][-1] == memory and len(set(end["fingerprints"])) == end["months"] + 1 == len(records) + 1, end["fingerprints"])
        check(f"events and sentences of {case.name}", (end["events"], end["sentences"]) == (sum(len(record.events_before + record.events) for record in records), len(game.lines)), end["events"])
        check(f"the date of {case.name}", end["date_at_the_end"] == [int.from_bytes(bytes(state.gba_scenario_header_raw)[:2], "little"), bytes(state.gba_scenario_header_raw)[2]] and end["year"] == records[0].year, end["date_at_the_end"])
        check(f"level and mode of {case.name}", (flags >> 21 & 3 != 0, flags & 0x10 != 0) == (case.level == "advanced", case.mode == "kasou"), hex(flags))
        falls = [(row["last_city"]["date"], records[row["last_city"]["month"] - 1]) for row in end["ends"] if row["last_city"]]
        check(f"the dates of the falls of {case.name}", len(falls) == (case == FELL) and all(date == [record.year, record.month] for date, record in falls), falls)
        humans = [force for force in range(0x15) if commands.gba_force_human_by_id_080615d0(state, force)]
        check(f"who plays {case.name}", humans == ([case.force] if case.force >= 0 else []), humans)
        given = game.orders_done if case.force < 0 else sum(len(record.actions) for record in records)
        check(f"the orders of {case.name}", sum(row[0] for row in end["orders"].values()) == given > 0, end["orders"])
        game.lines[-1] += "x"
        spoiled = runner.end_of_game(case, end["asked"], under_way, notes, None, True, "p")
        check(f"another sentence of {case.name}", spoiled["sentences_fingerprint"] != end["sentences_fingerprint"] and spoiled["fingerprint"] == end["fingerprint"])
    flags = int.from_bytes(bytes(runner.load_game(folder / "alone" / f"{WORLD.name}.game")[0].game.state.gba_global_02013500_raw)[:4], "little")
    check("a world of 上级 假想", (WORLD.level, WORLD.mode, flags >> 21 & 3 != 0, flags & 0x10 != 0) == ("advanced", "kasou", True, True), hex(flags))


# ---- games that break off ------------------------------------------------------------------------------------------
@contextlib.contextmanager
def month_that_fails(error: Exception) -> Iterator[None]:
    """The second month of the game raises."""
    real, months = commands._gba_month_run_08062f38, []

    def fails(state: Any) -> Any:
        months.append(1)
        if len(months) == 2:
            raise error
        return real(state)

    commands._gba_month_run_08062f38 = fails
    try:
        yield
    finally:
        commands._gba_month_run_08062f38 = real


def exceptions(folder: Path) -> None:
    folder, name = folder / "stop", WORLD.name
    with month_that_fails(LookupError("0x080658D4 made up")):
        end = runner.play_game(WORLD, 6, folder, "p")
    rows = {(row["class"], row["month"]) for row in end["ends"]}
    check("every ruler of a stopped world", rows == {(runner.STOP, 2)} and len(end["ends"]) == 3, rows)
    check("sentence, address and place", end["stop"]["sentence"] == "LookupError: 0x080658D4 made up" and end["stop"]["address"] == "0x080658D4" and end["stop"]["place"][-1].startswith("strategy_comparison_audit.py:"), end["stop"])
    check("a stop is an end", runner.plan(WORLD, 6, folder, "p").what == "done" and runner.read_end(folder / f"{name}.json") == json.loads(json.dumps(end)))
    for error in (OSError("disk"), MemoryError()):
        broken = folder.with_name(f"machine_{type(error).__name__}")
        broken.mkdir()
        try:
            with month_that_fails(error):
                runner.play_game(WORLD, 6, broken, "p")
            check("a failure of the machine", False, "it was taken for the end of the game")
        except (OSError, MemoryError):
            check("a failure of the machine", not list(broken.iterdir()), list(broken.iterdir()))


    def hold_a_function(game: Any, _state: Any) -> None:
        game.made_up = lambda: None

    def hold_a_deep_list(game: Any, _state: Any) -> None:
        game.made_up = []
        for _ in range(200000):
            game.made_up = [game.made_up]

    for hold in (hold_a_function, hold_a_deep_list):
        try:
            with nudged({1: hold}):
                runner.play_game(WORLD, 2, folder.with_name("drawn"), "p")
            check("a game that cannot be kept", False, f"{hold.__name__}: it was taken for the end of the game")
        except runner.NotKept as error:
            check("a game that cannot be kept", WORLD.name in str(error) and "month 2" in str(error) and not list(folder.with_name("drawn").iterdir()), error)
    real = runner.play_months
    runner.play_months = lambda *args, **more: (real(*args, **more), runner.rom_rng.rng.rand(5))[0]
    try:
        runner.play_game(WORLD, 1, folder.with_name("drawn"), "p")
        check("a draw outside of the game", False, "it was not seen")
    except RuntimeError:
        check("a draw outside of the game", True)
    finally:
        runner.play_months = real


def an_interrupted_run(folder: Path) -> None:
    """The processes of a run end with it."""
    started, start, clock = [], runner._worker, runner.time

    class Clock:
        @staticmethod
        def sleep(_seconds: float) -> None:
            raise KeyboardInterrupt

    runner._worker = lambda *args: started.append(start(*args)) or started[-1]
    runner.time = Clock
    try:
        quiet(runner.play_all, [WORLD], 6, folder / "interrupted", 1, 0)
        check("an interrupted run", False, "it went on")
    except KeyboardInterrupt:
        check("an interrupted run", len(started) == 1 and started[0].poll() is not None, started)
    finally:
        runner._worker, runner.time = start, clock


def process_priority(process: subprocess.Popen[bytes]) -> bool:
    """Whether a worker has the lowest priority of the system."""
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetPriorityClass.argtypes = (ctypes.c_void_p,)
        return kernel.GetPriorityClass(int(process._handle)) == subprocess.IDLE_PRIORITY_CLASS
    return os.getpriority(os.PRIO_PROCESS, process.pid) == 19


def processes(folder: Path) -> None:
    """The same world whole, from the killed worker's last month, and by its command line in another folder."""
    program, whole, cut, again = runner.program_fingerprint(), folder / "whole", folder / "cut", folder / "again"
    check("whole games end", quiet(runner.play_all, [WORLD], 6, whole, 1, 24) == [])
    end = runner.read_end(whole / f"{WORLD.name}.json")
    check("six months", (end["months"], end["timeout"], len(end["fingerprints"])) == (6, True, 7), end["months"])

    cut.mkdir()
    kept, seen = cut / f"{WORLD.name}.game", set()
    with tempfile.TemporaryFile() as said:
        worker = runner._worker(WORLD, 6, cut, program, 1, False, said)
        while worker.poll() is None and len(seen) < 2:
            time.sleep(0.01)
            with contextlib.suppress(FileNotFoundError):
                seen.add(kept.stat().st_mtime_ns)
        check("the priority of a worker", process_priority(worker))
        worker.kill()
        worker.wait()
    check("a killed worker leaves no end", not (cut / f"{WORLD.name}.json").exists())
    plan = runner.plan(WORLD, 6, cut, program)
    check("a killed game goes on", plan.what == "goes on" and 0 < plan.month < 6, plan)
    before = kept.stat().st_mtime_ns
    check("the second call plays it on", quiet(runner.play_all, [WORLD], 6, cut, 1, 0) == [] and kept.stat().st_mtime_ns != before)
    same_end("a killed game ends like a whole one", end, runner.read_end(cut / f"{WORLD.name}.json"))

    words = shlex.split(end["command"])
    words[words.index("--out-dir") + 1] = str(again)
    again.mkdir()
    answer = audit_result.run_child(
        [sys.executable, "-S", str(ROOT / words[2]), *words[3:], "--workers", "1"], 600, cwd=again,
        env={**os.environ, "PYTHONHASHSEED": "77", "PYTHONUTF8": "1", "ROTK4_LANG": "ja"},
    )
    check("the command line of an end", answer.returncode == 0, answer.stderr[-500:])
    same_end("the same game again", end, runner.read_end(again / f"{WORLD.name}.json") or {})
    seen = runner.play_game(WORLD, 6, folder / "here", "p")
    same_end("the same game behind others in one process", {**end, "program": "p"}, json.loads(json.dumps(seen)))

    real = runner.program_fingerprint
    runner.program_fingerprint = lambda: "another"
    try:
        check("no end is told", quiet(runner.play_all, [WORLD], 6, folder / "none", 1, 0) == [WORLD.name] and not list((folder / "none").glob("*.json")))
    finally:
        runner.program_fingerprint = real


def goes_on(folder: Path) -> None:
    """A player's game of one month that is played on, beside one run."""
    parts, whole, program = folder / "parts", folder / "at_once", runner.program_fingerprint()
    runner.play_game(RULER, 1, parts, program, log=True)
    under_way, notes = runner.load_game(parts / f"{RULER.name}.game")
    runner.save_game(parts / f"{RULER.name}.game", RULER, program, under_way, {**notes, "seconds": 5000.0})
    end = runner.play_game(RULER, 3, parts, program, log=True)
    check("the seconds of both parts", 5000 < end["seconds"] < 5900, end["seconds"])
    same_end("a player's game goes on", runner.play_game(RULER, 3, whole, program, 1, True), end)
    texts = [(place / f"{RULER.name}.md").read_text(encoding="utf-8") for place in (parts, whole)]
    check("every sentence of the game that went on", texts[0] == texts[1] and len(texts[0]) > 1000)
    check("orders are counted", sum(given for given, _failed in end["orders"].values()) > 0 and end["ends"][0]["cities"][0] > 0, end["orders"])
    for what, case, months, played_with, plan in (
        ("nothing to do", RULER, 3, program, "done"), ("a longer run", RULER, 4, program, "goes on"), ("a shorter run", RULER, 2, program, "too long"),
        ("another seed", RULER._replace(seed=12), 3, program, "begins"), ("another program", RULER, 3, "q", "begins"), ("another program and a longer run", RULER, 4, "q", "begins"),
    ):
        seen = runner.plan(case, months, parts, played_with)
        check(what, seen.what == plan and (plan != "begins" or seen.why), seen)
    try:
        quiet(runner.play_all, [RULER], 2, parts, 1, 0)
        check("a folder with longer games", False, "it was not refused")
    except SystemExit:
        check("a folder with longer games", True)


# ---- the summary ---------------------------------------------------------------------------------------------------
def the_folder(folder: Path) -> None:
    """All the ends of this run in one folder."""
    matrix = folder / "matrix"
    matrix.mkdir()
    for number, place in enumerate(("unified/scenario_*.json", "lost/*.json", "stop/*.json", "parts/*.json", "fell/*.json")):
        for path in sorted(folder.glob(place)):
            end = runner.read_end(path)
            end["case"]["mode"] = list(runner.MODES)[number % 2]
            end["case"]["level"] = list(runner.LEVELS)[number // 2 % 2]
            (matrix / runner.Case(**end["case"]).name).with_suffix(".json").write_text(json.dumps(end), encoding="utf-8")
    (matrix / f"{RULER.name}.json").write_bytes((folder / "lost" / f"{RULER.name}.json").read_bytes())  # beside the unified world
    ends = [json.loads(path.read_text(encoding="utf-8")) for path in matrix.glob("*.json")]
    summary = runner.write_summary(matrix, ["a_game_without_an_end"])
    want = collections.Counter(row["class"] for end in ends for row in end["ends"])
    check("all five classes", set(want) == set(runner.CLASSES), want)
    for name, table in summary["tables"].items():
        seen = collections.Counter()
        for row in table:
            seen.update(row["classes"])
            check("every end has one class", sum(row["classes"].values()) == row["ends"], row)
        check(f"the table {name}", +seen == want and sum(row["games"] for row in table) == len(ends), seen)
        check(f"orders, events and seconds of {name}", all(
            sum(row[key] for row in table) == total for key, total in (
                ("events", sum(end["events"] for end in ends)), ("orders", sum(given for end in ends for given, _failed in end["orders"].values())),
            )
        ))
    listed = summary["not_unified_by_the_ruler"]
    check("every other end is listed", len(listed) == summary["ends"] - want[runner.UNIFIED] and all(row["cause"] and row["command"] for row in listed), len(listed))
    text = (matrix / "summary.md").read_text(encoding="utf-8")
    check("the summary to read", all(row["cause"].replace("|", "\\|") in text for row in listed) and "a_game_without_an_end" in text and "0x080658D4" in text)
    rows = [json.loads(line) for line in (matrix / "ends.jsonl").read_text(encoding="utf-8").splitlines()]
    check("the ends in one file", len(rows) == summary["ends"] == sum(len(end["ends"]) for end in ends), len(rows))

    def cells(heading: str) -> list[list[str]]:
        table = text.split(f"## {heading}\n\n", 1)[1].split("\n\n", 1)[0]
        return [line.strip("| ").split(" | ") for line in table.splitlines()[2:]]

    want, labels = [], runner.CLASS_LABELS
    for strategy, scenario, level, mode in sorted({tuple(row[key] for key in ("strategy", "scenario", "level", "mode")) for row in rows}):
        games = [end for end in ends if (end["case"]["strategy"], end["case"]["scenario"], end["case"]["level"], end["case"]["mode"]) == (strategy, scenario, level, mode)]
        mine = [(end, row) for end in games for row in end["ends"]]
        want.append([
            strategy, str(scenario), runner.LEVELS[level], runner.MODES[mode], str(len(mine)), *(str([row["class"] for _end, row in mine].count(name)) for name in labels),
            f"{sum(end['months'] for end, _row in mine) / len(mine):.1f}", *(str(sum(row[key] for _end, row in mine)) for key in ("wars", "battles", "cities_taken", "cities_lost")),
            str(sum(row["cities"][-1] for _end, row in mine)), *(str(sum(row[at] for end in games for row in end["orders"].values())) for at in (0, 1)),
            str(sum(end["events"] for end in games)),
        ])
    check("every cell of the last table", [line[:-1] for line in cells("按策略、剧本、难度、模式")] == want, (cells("按策略、剧本、难度、模式"), want))
    pairs = {(line[0], line[1].split(":")[0], line[2], line[3]): line[4:] for line in cells("逐主角对照")}
    check("a ruler with two classes", any(line[0] != line[3] and "未运行" not in line for line in pairs.values()))
    for end in ends:
        for row in end["ends"]:
            line = pairs[str(end["case"]["scenario"]), str(row["force"]), runner.LEVELS[end["case"]["level"]], runner.MODES[end["case"]["mode"]]]
            at = 3 * runner.STRATEGIES.index(end["case"]["strategy"])
            check("the rulers side by side", line[at:at + 3] == [labels[row["class"]], str(row["month"]), str(row["cities"][-1])], (line, row["class"], row["month"]))


def what_is_written(folder: Path) -> None:
    """No file names a folder of this machine, and git sees none of them."""
    names = {str(path) for path in (ROOT, game_folder.GAME, game_folder.GAME.parent, Path.home(), folder)}
    signs = [name.encode("utf-8") for path in names for name in (path, path.replace("\\", "\\\\"), path.replace("\\", "/")) if len(path) > 3]
    count = 0
    for path in folder.rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            whole = raw if path.suffix != ".game" else raw + zlib.decompress(raw.split(b"\n", 1)[1])
            count += 1
            check("no path of this machine", not any(sign in whole for sign in signs), path.name)
    check("files were written", count > 15, count)
    check("git sees nothing", all((folder / name / ".gitignore").read_text(encoding="ascii") == "*\n" for name in ("whole", "cut", "again")))


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    began = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="strategy_comparison_audit_") as name:
        folder = Path(name).resolve()
        alone = (made_up_ends, stop_sentences, case_list, fingerprints, orders_by_kind)
        own = {the_program: "program", the_command_line: "command_line", workers_at_once: "at_work"}
        for part in (*alone, *own, worlds_led_to_their_end, a_ruler_falls_in_battle, exceptions, goes_on, counted_again, an_interrupted_run, processes, the_folder, what_is_written):
            for place in ("unified", "alone", "unannounced", "house", "lost", "fell", "stop", "drawn", "parts", "at_once", "here"):
                (folder / place).mkdir(exist_ok=True)
            try:
                part(*(() if part in alone else (folder / own.get(part, ""),)))
            except Exception as error:  # the runner itself stopped
                faults.append(f"{part.__name__}: {audit_result.fault_of(error)}")
            print(f"{part.__name__}: {time.perf_counter() - began:.0f} s", flush=True)
    return audit_result.finish("strategy_comparison_audit", f"{checks} comparisons", (), faults)


if __name__ == "__main__":
    raise SystemExit(main())
