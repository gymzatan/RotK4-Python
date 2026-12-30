"""Play the comparison of the strategies: every ruler, level and mode, each game in a process of its own.

A folder holds one matrix.  ``<game>.json`` is the end of a game and ``<game>.game`` the game itself between two months: a
longer run, or one after an interruption, goes on from there.  ``--log`` adds
``<game>.jsonl``, what the game showed, asked and was answered, ``<game>.md``, the same to read, and ``<game>.diagnostic.jsonl``, the
seed, the orders and the forces of every month.
``ends.jsonl``, ``summary.json`` and ``summary.md`` are made from the ``.json`` files of the folder.

A game is fixed by its case, its seed and the program.  What another program or another seed has played begins again.
A computer world has no player: it is played once and gives one end for every ruler of the scenario.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import importlib
import json
import os
import pickle
import re
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, NamedTuple


ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import game_folder
import run_game

GAME = game_folder.GAME
run_game._install_package_shell()

rom_rng = importlib.import_module(f"{run_game.PKG}.data.rom_rng")
rom_tables = importlib.import_module(f"{run_game.PKG}.data.rom_tables")
localization = importlib.import_module(f"{run_game.PKG}.data.localization")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")
cartridge_save = importlib.import_module(f"{run_game.PKG}.data.cartridge_save")
auto_player_strategy = importlib.import_module(f"{run_game.PKG}.data.auto_player_strategy")
play_log = importlib.import_module(f"{run_game.PKG}.game.play_log")
commands = auto_player_strategy.commands

run_builtin_com_strategy = auto_player_strategy.run_builtin_com_strategy
run_external_player_strategy = auto_player_strategy.run_external_player_strategy


COMPUTER = "com_builtin"
STRATEGIES = ("player_fast_unify", COMPUTER)
LEVELS = {"normal": "通常", "advanced": "上级"}
MODES = {"shijitsu": "史实", "kasou": "假想"}
NOBODY = 0xFF
FORCES = 25  # numbers of the force table

UNIFIED, OTHER_UNIFIED, ELIMINATED, TIMEOUT, STOP = CLASSES = (
    "player_ruler_unification", "world_unification", "elimination", "timeout", "stop",
)
CLASS_LABELS = dict(zip(CLASSES, ("本主角统一", "他人统一", "主角失去全部城池", "月数用尽", "程序停止"), strict=True))


class Case(NamedTuple):
    """One game.  Force -1 is the world without a player."""

    scenario: int
    force: int
    strategy: str
    level: str
    mode: str
    seed: int

    @property
    def name(self) -> str:
        who = "world" if self.force < 0 else f"force_{self.force:02d}"
        return f"scenario_{self.scenario}_{who}_{self.strategy}_{self.level}_{self.mode}"

    def command(self, months: int) -> str:
        """The line that plays this game again from its beginning."""
        ruler = "" if self.force < 0 else f" --force {self.force}"
        return (
            f"python -S strategy_comparison.py --out-dir strategy_reports_again --scenario {self.scenario}{ruler} --strategy {self.strategy}"
            f" --difficulty {self.level} --history-mode {self.mode} --seed {self.seed} --months {months}"
        )


# ---- the cases -----------------------------------------------------------------------------------------------------
def _scenario_title(scenario_id: int) -> str:
    """The title at ``0x081F7F24`` behind its date, in the chosen language."""
    text = rom_tables.cstring(rom_tables.u32(0x081F7F24 + 4 * scenario_id) + 8)
    return localization.rom_text(text.decode("cp932"))


def enumerate_cases() -> list[dict[str, Any]]:
    """Every ruler who holds a city when his scenario begins."""
    cases: list[dict[str, Any]] = []
    for sid in sorted(scenario_data.SCENARIOS):
        state = scenario_data.build_scenario(sid)
        cities = collections.Counter(city.force_id for city in state.cities)
        for force in state.forces:
            if cities[force.id]:
                cases.append({
                    "scenario_id": sid,
                    "scenario_title": _scenario_title(sid),
                    "year": int.from_bytes(bytes(state.gba_scenario_header_raw)[:2], "little"),
                    "force_id": force.id,
                    "force_name": str(force.name),
                    "ruler_id": force.ruler_id,
                    "initial_city_count": cities[force.id],
                })
    return cases


def _seed_for(scenario_id: int, force_id: int, strategy: str, difficulty: str, history_mode: str) -> int:
    payload = f"{scenario_id}:{force_id}:{strategy}:{difficulty}:{history_mode}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:4], "little") & 0x7FFFFFFF


def _prepare_state(scenario_id: int, seed: int) -> Any:
    """The scenario behind a cold start with the run's seed in 0x020111BC; the start menus of the strategy store level and mode."""
    state = cartridge_save.boot_state()
    scenario_data.load_scenario_08086d6c(state, scenario_id)
    state.gba_rng_seed_word_020111bc = seed
    rom_rng.rng.set_seed32(seed)
    return state


def games_of(rulers: Iterable[dict[str, Any]], strategies: Iterable[str], levels: Iterable[str], modes: Iterable[str], seed: int | None = None) -> list[Case]:
    """The games that give an end for each of these rulers; the longer ones of a player come first."""
    found: dict[Case, None] = {}
    for strategy in sorted(strategies, key=(COMPUTER,).count):
        for row in rulers:
            force = -1 if strategy == COMPUTER else row["force_id"]
            for level in levels:
                for mode in modes:
                    words = (row["scenario_id"], force, strategy, level, mode)
                    found[Case(*words, _seed_for(*words) if seed is None else seed)] = None
    return list(found)


# ---- one game ------------------------------------------------------------------------------------------------------
def play_months(
    case: Case, months: int, state: Any, *, under_way: Any = None, between_months: Callable[[Any], None] | None = None, log: Any = None,
) -> Any:
    """Play the game that begins with ``state``, or the one ``under_way``, until its month ``months`` or its end."""
    if case.strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy: {case.strategy}")
    run = run_builtin_com_strategy if case.strategy == COMPUTER else run_external_player_strategy
    return run(
        state,
        case.force,
        scenario_id=case.scenario,
        difficulty=case.level,
        history_mode=case.mode,
        seed=case.seed,
        max_months=months,
        under_way=under_way,
        between_months=between_months,
        play_log=log,
    )


def fingerprint(state: Any) -> str:
    """The sixteen sections of memory a saved game holds, and the seed."""
    whole = hashlib.sha256(state.gba_rng_seed_word_020111bc.to_bytes(4, "little"))
    for _offset, address, size in cartridge_save.SECTIONS:
        whole.update(state.read(address, size))
    return whole.hexdigest()[:16]


def new_notes() -> dict[str, Any]:
    """What is kept from month to month beside the game: plain values, for they go into ``<game>.game`` too.

    A house is a ruler with his heirs.  The first houses have the numbers of their forces; ``house`` says whose a number is now.
    """
    return {
        "began": [], "date": [], "first_names": {}, "names": {}, "owners": [], "house": {}, "rose": 0, "until": {}, "cities": {}, "last_city": {},
        "open": [], "seen": 0, "fingerprints": [], "seconds": 0.0,
    }


def note_losses(notes: dict[str, Any], game: Any) -> None:
    """Who has lost his last city since the last look, and to whom."""
    state = game.state
    owners = [commands.gba_city_owner_force_080a8960(state, city.id) & 0xFF for city in state.cities]
    fought = [*notes["open"], *range(notes["seen"], len(game.battles))]
    settled = sorted((game.battles[at] for at in fought if game.battles[at].decided), key=lambda battle: battle.lines_to)
    notes["open"], notes["seen"] = [at for at in fought if not game.battles[at].decided], len(game.battles)
    for force in sorted({*notes["owners"]} - {NOBODY, *owners}):
        taken = [battle for battle in settled if battle.taken and battle.owner_before == force]
        fallen = {battle.city_id for battle in taken}
        others = [city for city, owner in enumerate(notes["owners"]) if owner == force and city not in fallen]
        city, by = (others[-1], owners[others[-1]]) if others else (taken[-1].city_id, taken[-1].owner_after)
        notes["last_city"][notes["house"][force]] = {
            "month": len(notes["fingerprints"]), "date": notes["date"], "city": auto_player_strategy.city_name(city), "battle": not others,
            "by": None if by == NOBODY else by, "by_name": "" if by == NOBODY else auto_player_strategy.force_name(state, by),
        }
    notes["owners"] = owners


def note_founding(notes: dict[str, Any], game: Any, force: int) -> None:
    """``0x0800A468`` gives a number of the force table to a new ruler; what the house before him did stays its own."""
    note_losses(notes, game)
    if force in notes["house"]:
        notes["until"][notes["house"][force]] = [len(game.wars), len(game.battles)]
    notes["house"][force] = FORCES + notes["rose"]
    notes["rose"] += 1


def note_month(notes: dict[str, Any], under_way: Any) -> None:
    """The cities of every house at the end of a month."""
    game, state = under_way.game, under_way.game.state
    month, header = len(notes["fingerprints"]), bytes(state.gba_scenario_header_raw)
    note_losses(notes, game)
    held = collections.Counter(owner for owner in notes["owners"] if owner != NOBODY)
    for force in held:
        notes["names"][force] = auto_player_strategy.force_name(state, force)
        notes["house"].setdefault(force, force)
    notes["date"] = [int.from_bytes(header[:2], "little"), header[2]]
    if not month:
        notes["began"], notes["first_names"] = notes["date"], dict(notes["names"])
    now = {notes["house"][force]: count for force, count in held.items()}
    for house in sorted({*now, *notes["cities"]}):
        notes["cities"].setdefault(house, [0] * month).append(now.get(house, 0))
    notes["fingerprints"].append(fingerprint(state))


_ROM_ADDRESS = re.compile(r"0x0[89][0-9A-Fa-f]{6}(?![0-9A-Fa-f])")
_NAMED_ADDRESS = re.compile(r"_(0[89][0-9a-f]{6})(?![0-9a-f])")


def describe_stop(error: BaseException) -> dict[str, Any]:
    """The sentence of an exception, the ROM address it speaks of, and its place in the program."""
    frames = traceback.extract_tb(error.__traceback__)
    text = str(error)
    for path in (str(ROOT), str(ROOT).replace("\\", "\\\\"), ROOT.as_posix()):
        text = text.replace(path, ".")
    spoken = _ROM_ADDRESS.search(text)
    named = next((found[1] for frame in reversed(frames) if (found := _NAMED_ADDRESS.search(frame.name))), None)
    return {
        "sentence": f"{type(error).__name__}: {text}",
        "address": spoken[0] if spoken else f"0x{named.upper()}" if named else None,
        "place": [f"{Path(frame.filename).name}:{frame.lineno} {frame.name}" for frame in frames][-8:],
    }


def classify(end: dict[str, Any], ruler: dict[str, Any], force: int) -> tuple[str, int, str]:
    """The one class of an end for one ruler, its month and its cause in words."""
    last, months = ruler["last_city"], end["months"]
    lost = ""
    if last:
        how = f"{'被 ' + last['by_name'] + ' 攻取' if last['battle'] else '不经战斗归 ' + last['by_name']}" if last["by"] is not None else "成为空城"
        lost = f"第 {last['month']} 月（{last['date'][0]}年{last['date'][1]}月）最后一城 {last['city']} {how}"
    if end["stop"]:
        stop = end["stop"]
        return STOP, months + 1, f"第 {months + 1} 月 {stop['address'] or '无地址'}：{stop['sentence']}（{stop['place'][-1] if stop['place'] else '无位置'}）"
    if end["unified_by"] is not None:
        said = "0x0807A4E4 宣布统一" if end["announced"] else "月末全部城池归一人"
        if end["unified_by"] == force:
            return UNIFIED, months, f"第 {months} 月统一全国，{said}"
        return OTHER_UNIFIED, months, f"第 {months} 月由 {end['unified_name']} 统一全国，{said}" + (f"；{lost}" if lost else "")
    if not ruler["cities"][-1]:
        if not last:
            raise ValueError(f"ruler {force} never held a city")
        return ELIMINATED, last["month"], f"{lost}；" + ("君主无城流浪（0x08052618）" if ruler["exists"] else "势力已不存在（0x080658D4）")
    if not end["timeout"]:
        raise ValueError(f"the game ended in month {months} of {end['asked']} for no known reason")
    if len(end["rulers_left"]) == 1 and not end["empty_cities"]:
        return TIMEOUT, months, f"{months} 个月用尽：全部城池归 {end['rulers_left'][0]}，ROM 尚未宣布统一（0x0801A42A 在回合尾检查）"
    if len(end["rulers_left"]) == 1:
        return TIMEOUT, months, f"{months} 个月用尽：只剩 {end['rulers_left'][0]} 一名君主，另有 {end['empty_cities']} 座空城，ROM 不结束游戏"
    return TIMEOUT, months, f"{months} 个月用尽：{len(end['rulers_left'])} 名君主有城，{end['empty_cities']} 座空城"


def _orders(case: Case, under_way: Any) -> tuple[dict[str, list[int]], list[list[Any]]]:
    """Orders by kind as [given, failed], and the failed ones by what the game said last.

    The computer's orders are counted where all rulers send officers out (``0x08008EB0``), without a kind.
    """
    if case.strategy == COMPUTER:
        return {"all_rulers": [under_way.game.orders_done, 0]}, []
    kinds: dict[str, list[int]] = {}
    reasons: collections.Counter[tuple[str, str]] = collections.Counter()
    for record in under_way.records:
        for action in record.actions:
            row = kinds.setdefault(action.kind, [0, 0])
            row[0] += 1
            if not action.ok:
                row[1] += 1
                said = [line.strip() for line in str(action.output).splitlines() if line.strip()]
                reasons[action.kind, said[-1] if said else "没有说明"] += 1
    return kinds, [[kind, reason, count] for (kind, reason), count in reasons.most_common()]


def end_of_game(case: Case, months: int, under_way: Any, notes: dict[str, Any], stop: dict[str, Any] | None, timeout: bool, program: str) -> dict[str, Any]:
    """Everything that is recorded about a game that is over, and its end for each of its rulers."""
    game = under_way.game
    state, records = game.state, under_way.records
    header = bytes(state.gba_scenario_header_raw)
    owners = set(notes["owners"])
    left = sorted(owners - {NOBODY})
    unified = left[0] if len(owners) == 1 and left and not timeout else None  # the number of a force; the end names its house
    orders, failed = _orders(case, under_way)
    end: dict[str, Any] = {
        "case": case._asdict(),
        "scenario_title": _scenario_title(case.scenario),
        "year": notes["began"][0],
        "program": program,
        "command": case.command(months),
        "asked": months,
        "months": len(records),
        "timeout": timeout,
        "stop": stop,
        "game_over": game.branch == auto_player_strategy.GAME_OVER,
        "announced": game.branch == auto_player_strategy.GAME_OVER and bool(game.detail.get("flag_0807f50a", 0) & 0x00040000),
        "unified_by": notes["house"][unified] if unified is not None else None,
        "unified_name": notes["names"][unified] if unified is not None else "",
        "rulers_left": [notes["names"][force] for force in left],
        "empty_cities": notes["owners"].count(NOBODY),
        "date_at_the_end": [int.from_bytes(header[:2], "little"), header[2]],
        "seed_at_the_end": state.gba_rng_seed_word_020111bc,
        "fingerprint": notes["fingerprints"][-1],
        "fingerprints": notes["fingerprints"],
        "sentences": len(game.lines),
        "sentences_fingerprint": hashlib.sha256("\n".join(game.lines).encode("utf-8")).hexdigest()[:16],
        "events": sum(len(record.events_before) + len(record.events) for record in records),
        "orders": orders,
        "failed_orders": failed,
        "world": {"wars": len(game.wars), "battles": len(game.battles), "cities_taken": sum(battle.taken for battle in game.battles)},
        "seconds": round(notes["seconds"], 1),
    }
    end["ends"] = []
    for force in sorted(notes["first_names"]) if case.force < 0 else [case.force]:
        wars, battles = notes["until"].get(force, (len(game.wars), len(game.battles)))
        ruler = {
            "force": force,
            "ruler": notes["first_names"][force],
            "exists": notes["house"][force] == force and commands.gba_force_valid_word_080609b0(state, force) & 0xFFFF != 0xFFFF,
            "last_city": notes["last_city"].get(force),
            "wars": sum(war.force_id == force for war in game.wars[:wars]),
            "battles": sum(force in (*battle.attackers, *battle.defenders) for battle in game.battles[:battles]),
            "cities_taken": sum(battle.taken and battle.owner_after == force for battle in game.battles[:battles]),
            "cities_lost": sum(battle.taken and battle.owner_before == force for battle in game.battles[:battles]),
            "cities": notes["cities"][force],
        }
        name, month, cause = classify(end, ruler, force)
        end["ends"].append({"class": name, "month": month, "cause": cause, **ruler})
    return end


# ---- a game in its folder ------------------------------------------------------------------------------------------
def program_fingerprint() -> str:
    """The code and the data a game is played with; the line ends of a checkout do not count."""
    whole = hashlib.sha256()
    data = [path for name in ("texts", "expansion", "game_data") for path in (GAME / name).rglob("*") if path.is_file()]
    for path in sorted([*ROOT.glob("*.py"), *GAME.glob("*.py"), *data]):
        if path.name.endswith("_audit.py"):
            continue
        whole.update(path.relative_to(GAME if path.is_relative_to(GAME) else ROOT).as_posix().encode("utf-8") + b"\0")
        whole.update(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return whole.hexdigest()[:16]


def _replace(path: Path, content: bytes) -> None:
    """A file is there as a whole or not at all."""
    fresh = path.with_name(f"{path.name}.{os.getpid()}.new")
    fresh.write_bytes(content)
    os.replace(fresh, path)


class NotKept(Exception):
    """A game holds something that cannot be put away between two months."""


def save_game(path: Path, case: Case, program: str, under_way: Any, notes: dict[str, Any]) -> None:
    """One line that says what the file holds, then the game."""
    head = json.dumps({"program": program, "seed": case.seed, "months": len(under_way.records), "log": under_way.game.play_log is not None})
    try:
        whole = pickle.dumps((under_way, notes), protocol=pickle.HIGHEST_PROTOCOL)
    except (pickle.PicklingError, TypeError, AttributeError, RecursionError) as error:
        raise NotKept(f"{case.name}, month {len(under_way.records)}: {error}") from error
    _replace(path, head.encode("ascii") + b"\n" + zlib.compress(whole, 1))


def saved_head(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    with path.open("rb") as handle:
        return json.loads(handle.readline())


def load_game(path: Path) -> tuple[Any, dict[str, Any]]:
    return pickle.loads(zlib.decompress(path.read_bytes().split(b"\n", 1)[1]))


def read_end(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


class Plan(NamedTuple):
    """What a call does with a game: ``done``, ``goes on``, ``begins`` or ``too long``."""

    what: str
    month: int = 0
    why: str = ""


def plan(case: Case, months: int, folder: Path, program: str, log: bool = False) -> Plan:
    end, saved = read_end(folder / f"{case.name}.json"), saved_head(folder / f"{case.name}.game")
    why = ""
    if end is not None:
        if end["program"] != program:
            why = "another program has played it"
        elif end["case"]["seed"] != case.seed:
            why = "it was played with another seed"
        elif end["months"] > months:
            return Plan("too long", end["months"])
        elif end["months"] == months or not end["timeout"]:
            return Plan("done", end["months"])
        else:
            why = "the game itself was not kept"
    if saved is not None:
        if saved["program"] == program and saved["seed"] == case.seed and saved["months"] <= months:
            if saved["log"] or not log:
                return Plan("goes on", saved["months"])
            why = "what is kept was played without --log"
        why = why or "what is kept comes from another program, another seed or a longer run"
    return Plan("begins", 0, why)


def play_game(case: Case, months: int, folder: Path, program: str, save_months: int = 0, log: bool = False) -> dict[str, Any]:
    """Play one game to its end or to ``months`` and write its files; an exception of the game is its end."""
    path = folder / f"{case.name}.game"
    before = plan(case, months, folder, program, log)
    if before.what in ("done", "too long"):
        raise ValueError(f"{case.name} has {before.month} months already")
    under_way, notes = load_game(path) if before.what == "goes on" else (None, new_notes())
    state = _prepare_state(case.scenario, case.seed) if under_way is None else under_way.game.state
    held = under_way or auto_player_strategy.GameUnderWay(auto_player_strategy.NativeGame(state))
    page, book = folder / f"{case.name}.md", None
    if under_way is not None and under_way.game.play_log is not None:
        book = under_way.game.play_log
        book.path = page.with_suffix(".jsonl")
    elif under_way is None and log:
        page.with_suffix(".jsonl").unlink(missing_ok=True)
        book = play_log.PlayLog(page.with_suffix(".jsonl"))
    earlier, began = notes["seconds"], time.perf_counter()
    rom_rng.rng.set_seed32(case.seed)
    found_force = commands._gba_found_force_0800a468

    def founding(state: Any, force: int, officer: int) -> None:
        if notes["fingerprints"]:
            note_founding(notes, held.game, force)
        found_force(state, force, officer)

    def between_months(now: Any) -> None:
        nonlocal held
        held = now
        note_month(notes, now)
        notes["seconds"] = earlier + time.perf_counter() - began
        done = len(now.records)
        if done == months or done and save_months and done % save_months == 0:
            save_game(path, case, program, now, notes)

    result = stop = None
    commands._gba_found_force_0800a468 = founding
    try:
        result = play_months(case, months, state, under_way=under_way, between_months=between_months, log=book)
        if len(notes["fingerprints"]) == len(held.records):  # the last month of a game that is over
            note_month(notes, held)
    except (OSError, MemoryError, NotKept):
        raise  # the machine or the runner, not the game
    except Exception as error:  # noqa: BLE001 - the end of this game, with its place
        stop = describe_stop(error)
    finally:
        commands._gba_found_force_0800a468 = found_force
    if rom_rng.rng.seed != case.seed:
        raise RuntimeError("a random number was not drawn from 0x020111BC of the game")
    notes["seconds"] = earlier + time.perf_counter() - began
    if not notes["fingerprints"]:  # it stopped before its first month
        note_month(notes, held)
    end = end_of_game(case, months, held, notes, stop, result is not None and result.timeout, program)
    if book is not None:
        book.close()
        _replace(page, play_log.report(play_log.read_records(book.path)).encode("utf-8"))
        if result is not None:
            rows = auto_player_strategy.diagnostic_records(result)
            _replace(page.with_suffix(".diagnostic.jsonl"), "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8"))
    _replace(folder / f"{case.name}.json", json.dumps(end, ensure_ascii=False).encode("utf-8"))
    if stop is None and not end["timeout"]:
        path.unlink(missing_ok=True)
    return end


# ---- all games -----------------------------------------------------------------------------------------------------
def _worker(case: Case, months: int, folder: Path, program: str, save_months: int, log: bool, said: Any) -> subprocess.Popen[bytes]:
    """A process of its own for one game, with the lowest priority the system knows."""
    job = json.dumps([case, months, str(folder), program, save_months, log])
    flags = ["-S", *(["-B"] if sys.dont_write_bytecode else [])]
    environment = {**os.environ, "PYTHONUTF8": "1", "ROTK4_LANG": "chs", run_game._assets.GBA_ASSET_DIR_ENV: str(run_game._assets.default_asset_dir())}
    return subprocess.Popen(
        [sys.executable, *flags, str(Path(__file__).resolve()), "--play", job], stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT,
        env=environment, creationflags=getattr(subprocess, "IDLE_PRIORITY_CLASS", 0),
    )


def _play_job(job: str) -> int:
    """The worker's side of ``_worker``."""
    if hasattr(os, "nice"):
        os.nice(19)
    case, months, folder, program, save_months, log = json.loads(job)
    if program_fingerprint() != program:
        raise SystemExit("the program was changed while the games were played")
    play_game(Case(*case), months, Path(folder), program, save_months, log)
    return 0


def _line(end: dict[str, Any]) -> str:
    classes = collections.Counter(row["class"] for row in end["ends"])
    held = "" if len(end["ends"]) > 1 else f", {end['ends'][0]['cities'][-1]} cities"
    return f"{', '.join(f'{count} x {name}' if len(end['ends']) > 1 else name for name, count in classes.items())}, month {end['months']}{held}, {end['seconds']:.0f} s"


def play_all(games: list[Case], months: int, folder: Path, workers: int, save_months: int, log: bool = False) -> list[str]:
    """Play what is missing; the names of the games whose process broke off without an end."""
    program = program_fingerprint()
    plans = {case: plan(case, months, folder, program, log) for case in games}
    long = [f"{case.name}: {row.month} months" for case, row in plans.items() if row.what == "too long"]
    if long:
        raise SystemExit("this folder holds longer games than asked for; take another folder\n  " + "\n  ".join(long))
    count = collections.Counter(row.what for row in plans.values())
    print(f"{len(games)} games to month {months}: {count['done']} done, {count['goes on']} go on, {count['begins']} begin; {workers} workers, program {program}", flush=True)
    for case, row in plans.items():
        if row.why:
            print(f"  {case.name} begins again: {row.why}", flush=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitignore").write_text("*\n", encoding="ascii")
    waiting = collections.deque(case for case in games if plans[case].what != "done")
    running: dict[subprocess.Popen[bytes], tuple[Case, Any]] = {}
    broken, total, over = [], len(waiting), 0
    try:
        while waiting or running:
            while waiting and len(running) < workers:
                case, said = waiting.popleft(), tempfile.TemporaryFile()
                running[_worker(case, months, folder, program, save_months, log, said)] = case, said
            for process in [process for process in running if process.poll() is not None]:
                case, said = running.pop(process)
                over += 1
                if process.returncode == 0:
                    print(f"[{over}/{total}] {case.name}: {_line(read_end(folder / f'{case.name}.json'))}", flush=True)
                else:
                    said.seek(0)
                    words = [line.strip() for line in said.read().decode("utf-8", errors="replace").splitlines() if line.strip(" ^~")][-3:]
                    print(f"[{over}/{total}] {case.name}: NO END, the process ended with {process.returncode}; {' | '.join(words)}", flush=True)
                    broken.append(case.name)
                said.close()
            time.sleep(0.05)
    finally:
        for process, (_case, said) in running.items():
            process.kill()
            process.wait()
            said.close()
    return broken


# ---- the summary ---------------------------------------------------------------------------------------------------
_SHARED = ("scenario_title", "year", "asked", "months", "seed_at_the_end", "date_at_the_end", "fingerprint", "sentences_fingerprint", "events", "orders", "failed_orders", "seconds", "program", "command")


def ends_of_folder(folder: Path) -> list[dict[str, Any]]:
    """One row for every ruler of every game that has an end."""
    rows = []
    for path in sorted(folder.glob("scenario_?_*.json")):
        end = read_end(path)
        for ruler in end["ends"]:
            rows.append({
                "game": path.stem, **end["case"], **ruler, **{key: end[key] for key in _SHARED},
                "world": end["world"], "stop": end["stop"], "rulers_left": len(end["rulers_left"]), "empty_cities": end["empty_cities"],
            })
    return sorted(rows, key=lambda row: (row["scenario"], row["force"], row["level"], row["mode"], row["strategy"]))


def _count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The numbers of one line of a table.  Orders, events and seconds of a computer world count once."""
    worlds = {row["game"]: row for row in rows}.values()
    return {
        "ends": len(rows),
        "games": len(worlds),
        "classes": {name: sum(row["class"] == name for row in rows) for name in CLASSES},
        "months": sum(row["months"] for row in rows),
        **{key: sum(row[key] for row in rows) for key in ("wars", "battles", "cities_taken", "cities_lost")},
        "cities_at_the_end": sum(row["cities"][-1] for row in rows),
        "orders": sum(given for row in worlds for given, _failed in row["orders"].values()),
        "failed_orders": sum(failed for row in worlds for _given, failed in row["orders"].values()),
        "events": sum(row["events"] for row in worlds),
        "seconds": round(sum(row["seconds"] for row in worlds), 1),
    }


TABLES = (("strategy",), ("strategy", "scenario"), ("strategy", "level"), ("strategy", "mode"), ("strategy", "scenario", "level", "mode"))
_KEY_LABELS = {"strategy": "策略", "scenario": "剧本", "level": "难度", "mode": "模式"}


def summary_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    tables = {}
    for keys in TABLES:
        groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        for row in rows:
            groups.setdefault(tuple(row[key] for key in keys), []).append(row)
        tables[" x ".join(keys)] = [{**dict(zip(keys, group, strict=True)), **_count(found)} for group, found in sorted(groups.items())]
    return {
        "games": len({row["game"] for row in rows}),
        "ends": len(rows),
        "asked": sorted({row["asked"] for row in rows}),
        "programs": dict(collections.Counter(row["program"] for row in {row["game"]: row for row in rows}.values())),
        "tables": tables,
        "not_unified_by_the_ruler": [
            {key: row[key] for key in ("scenario", "year", "force", "ruler", "strategy", "level", "mode", "class", "month", "cause", "seed", "game", "command")}
            for row in rows if row["class"] != UNIFIED
        ],
    }


def _word(key: str, value: Any) -> str:
    return {"level": LEVELS, "mode": MODES}.get(key, {}).get(value, str(value))


def _table(head: list[str], rows: Iterable[Iterable[Any]]) -> list[str]:
    cells = [[str(cell).replace("|", "\\|").replace("\n", " ") for cell in row] for row in rows]
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(row) + " |" for row in cells), ""]


def summary_markdown(summary: dict[str, Any], rows: list[dict[str, Any]], missing: list[str]) -> str:
    lines = [
        "# 策略矩阵汇总", "",
        f"- 游戏: {summary['games']} 局，结局 {summary['ends']} 个。电脑世界（{COMPUTER}）每局代表该剧本全部初始君主，各得一个结局。",
        f"- 月数上限: {'、'.join(map(str, summary['asked']))}",
        f"- 程序指纹: {'、'.join(f'{name}（{count} 局）' for name, count in summary['programs'].items())}" + ("；**各局不是同一程序所玩**" if len(summary["programs"]) > 1 else ""),
        f"- 没有结局的游戏: {'、'.join(missing) if missing else '无'}",
        "- 分类: " + "；".join(f"`{name}` = {label}" for name, label in CLASS_LABELS.items()) + "。每个结局恰有一类；他人统一优先于此前的失城。",
        "- 战争、战斗、夺城、失城按该行君主计；命令、事件和秒数按局计，电脑世界只计一次。", "",
    ]
    for keys in TABLES:
        lines += [f"## 按{'、'.join(_KEY_LABELS[key] for key in keys)}", ""]
        lines += _table(
            [*(_KEY_LABELS[key] for key in keys), "结局", *CLASS_LABELS.values(), "平均月数", "战争", "战斗", "夺城", "失城", "末城数", "命令", "失败命令", "事件", "秒"],
            (
                [*(_word(key, row[key]) for key in keys), row["ends"], *row["classes"].values(), f"{row['months'] / row['ends']:.1f}", row["wars"], row["battles"], row["cities_taken"],
                 row["cities_lost"], row["cities_at_the_end"], row["orders"], row["failed_orders"], row["events"], f"{row['seconds']:.0f}"]
                for row in summary["tables"][" x ".join(keys)]
            ),
        )
    pairs: dict[tuple[Any, ...], dict[str, dict[str, Any]]] = {}
    for row in rows:
        pairs.setdefault((row["scenario"], row["force"], row["level"], row["mode"]), {})[row["strategy"]] = row
    lines += ["## 逐主角对照", ""]
    lines += _table(
        ["剧本", "主角", "难度", "模式", *(f"{strategy} {what}" for strategy in STRATEGIES for what in ("分类", "月", "末城数"))],
        (
            [scenario, f"{force}:{next(iter(pair.values()))['ruler']}", LEVELS[level], MODES[mode],
             *(cell for strategy in STRATEGIES for cell in ((CLASS_LABELS[pair[strategy]["class"]], pair[strategy]["month"], pair[strategy]["cities"][-1]) if strategy in pair else ("未运行", "", "")))]
            for (scenario, force, level, mode), pair in sorted(pairs.items())
        ),
    )
    failed: collections.Counter[tuple[str, str]] = collections.Counter()
    for row in {row["game"]: row for row in rows}.values():
        for kind, reason, count in row["failed_orders"]:
            failed[kind, reason] += count
    lines += ["## 失败命令的原因", "", *_table(["命令", "游戏最后说的话", "次数"], ((*key, count) for key, count in failed.most_common()))]
    lines += ["## 未由本主角统一的结局", ""]
    lines += _table(
        ["剧本", "年", "主角", "策略", "难度", "模式", "分类", "月", "原因", "seed", "游戏"],
        (
            [row["scenario"], row["year"], f"{row['force']}:{row['ruler']}", row["strategy"], LEVELS[row["level"]], MODES[row["mode"]], CLASS_LABELS[row["class"]], row["month"], row["cause"], row["seed"], row["game"]]
            for row in summary["not_unified_by_the_ruler"]
        ),
    )
    stops = {row["game"]: row for row in rows if row["class"] == STOP}
    lines += ["## 程序停止", ""]
    for name, row in stops.items():
        stop = row["stop"]
        lines += [f"- {name}，第 {row['month']} 月，{stop['address'] or '无地址'}：{stop['sentence']}", *(f"  - {place}" for place in stop["place"]), f"  - `{row['command']}`"]
    lines += ["" if stops else "无。", "", "每局的 JSON 有重放该局的命令行（`command`）。", ""]
    return "\n".join(lines)


def write_summary(folder: Path, missing: list[str]) -> dict[str, Any]:
    rows = ends_of_folder(folder)
    summary = {**summary_of(rows), "games_without_an_end": missing}
    _replace(folder / "ends.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8"))
    _replace(folder / "summary.json", json.dumps(summary, ensure_ascii=False, indent=1).encode("utf-8"))
    _replace(folder / "summary.md", summary_markdown(summary, rows, missing).encode("utf-8"))
    return summary


# ---- the command line ----------------------------------------------------------------------------------------------
def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Play and compare the external player and the computer for every ruler.")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "strategy_reports", help="folder of the matrix; default: strategy_reports beside this program")
    parser.add_argument("--scenario", type=int, action="append", help="scenario to play; repeatable")
    parser.add_argument("--force", type=int, action="append", help="ruler to play; repeatable")
    parser.add_argument("--strategy", choices=STRATEGIES, action="append", help="strategy to play; repeatable")
    parser.add_argument("--difficulty", choices=(*LEVELS, "both"), default="normal", help="通常, 上级 or both")
    parser.add_argument("--history-mode", choices=(*MODES, "both"), default="shijitsu", help="史实, 假想 (0x0808937C) or both")
    parser.add_argument("--months", type=int, default=600, help="last month of every game")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 1) // 2), help="games at the same time; default: half of the processors")
    parser.add_argument("--save-months", type=int, default=24, help="months after which a game is put away; 0 only at the end")
    parser.add_argument("--log", action="store_true", help="write the player's log of the games that are played now, <game>.jsonl and <game>.md, and <game>.diagnostic.jsonl")
    parser.add_argument("--seed", type=int, help="seed of every game; by default it follows from the case")
    parser.add_argument("--list-cases", action="store_true", help="print the rulers and play nothing")
    parser.add_argument("--play", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.months < 1 or args.workers < 1 or args.save_months < 0:
        parser.error("--months and --workers begin at 1, --save-months at 0")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.play is not None:
        return _play_job(args.play)
    rulers = [
        row for row in enumerate_cases()
        if (args.scenario is None or row["scenario_id"] in args.scenario) and (args.force is None or row["force_id"] in args.force)
    ]
    if args.list_cases:
        print(json.dumps(rulers, ensure_ascii=False, indent=2))
        return 0
    levels = tuple(LEVELS) if args.difficulty == "both" else (args.difficulty,)
    modes = tuple(MODES) if args.history_mode == "both" else (args.history_mode,)
    games = games_of(rulers, args.strategy or STRATEGIES, levels, modes, args.seed)
    if not games:
        raise SystemExit("no ruler fits --scenario and --force")
    folder = args.out_dir.resolve()
    broken = play_all(games, args.months, folder, args.workers, args.save_months, args.log)
    summary = write_summary(folder, broken)
    classes = collections.Counter()
    for row in summary["tables"]["strategy"]:
        classes.update(row["classes"])
    print(", ".join(f"{name} {classes[name]}" for name in CLASSES))
    print(f"SUMMARY={args.out_dir / 'summary.md'}")
    if broken:
        print(f"{len(broken)} games have no end; the same command goes on with them")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
