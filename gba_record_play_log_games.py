"""Bring the games of ``rom_free_csv_runtime/play_log_games.csv`` up to the present rules and the present log.

``play_log_audit.py games`` plays each of them from its first month with every answer of its player.  A game whose answers fit all its
questions keeps them, and what it proves is written anew.  When a corrected rule lets it ask something else, another game is searched:

``year``: twelve months, in which a guesser gives commands of every menu after the automatic player's own; every event family but
``wandering`` must come up.  ``unified``: the automatic player unites the country.  ``defeat``: it loses its last city.  ``wanderer``: the
ruler leaves his cities in the first month and every answer is a guess.

They are played with ``NativeGame``.  ``console``: the random words of the sessions that ``play_log_audit.py console`` types.  They stay while they meet what the audit wants of
them; else others are looked for and added.

A game that does not hold what is asked of it is told with its reason and the next random word is
tried.  No ROM is opened.

``python -S gba_record_play_log_games.py [year|unified|defeat|wanderer|console ...]``: the games named, all without words; the others stay.
"""

from __future__ import annotations

import csv
import random
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple

import gba_local_files

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "rom_free_csv_runtime"
TABLE = RUNTIME / "play_log_games.csv"
MENUS = (1, 2, 3, 4, 4, 5, 5, 6, 7, 8)  # 人事 内政 商人 計略 計略 外交 外交 君主 情報 訪問
WANDER = (6, 3)  # 君主, 放浪
COMMANDS_A_MONTH = 12
SEEDS = 40  # random words that are tried for one game
SESSIONS = 3000  # and for the sessions of the console


class Plan(NamedTuple):
    scenario: int
    ruler: int
    mode: str
    level: str
    seed: int
    months: int
    end: str


PLANS = {
    "year": Plan(2, 0, "kasou", "advanced", 28, 12, ""),
    "unified": Plan(5, 0, "shijitsu", "normal", 1445316963, 40, "unified"),
    "defeat": Plan(3, 6, "shijitsu", "advanced", 2107546585, 24, "defeat"),
    "wanderer": Plan(2, 1, "kasou", "normal", 34, 10, ""),
}


class Unfit(Exception):
    """A game that does not hold what the table wants of it."""


class Player:
    """The automatic player of the tree, a guesser, or both by turns; every answer is kept with the month it belongs to."""

    def __init__(self, audit: Any, name: str, plan: Plan, seed: int) -> None:
        self.audit, self.name, self.plan, self.guesses = audit, name, plan, random.Random(seed)
        self.strategy, self.loop = audit.auto_player_strategy, audit.game_loop
        self.automatic = self.strategy.FastUnifyPlayer(self.strategy.StrategyConfig(difficulty=plan.level))
        self.guessing = name == "wanderer"
        self.months: list[list[str]] = []

    def keep(self, detail: dict[str, Any], value: Any) -> Any:
        self.months[-1].append(f"{int(detail['stop_addr']):08X}:{self.audit.life.answer_word(value)}")
        return value

    def console(self, detail: dict[str, Any]) -> Any:
        state = self.game.state
        guesses = self.name == "wanderer" or self.guessing and state.battle is None
        return self.keep(detail, self.guess(detail) if guesses else self.automatic.console(detail))

    def guess(self, detail: dict[str, Any], tired: bool = False) -> Any:
        """A legal answer; ``tired`` takes the way back where the question has one."""
        question, rnd = self.loop.question_of(self.game.state, detail), self.guesses
        branch = str(detail["branch"])
        if question.way == "yes_no":
            return int(rnd.random() < 0.85)
        if question.way == "amount":
            low, high = question.low, question.high
            return low if high <= low else rnd.randint(low, max(low, high if high < 10 else high // 2))
        if question.way == "cell":
            return rnd.choice(detail["cells"])
        if question.way == "rows":
            many = min(len(question.rows), int(detail["limit_080af768"]), rnd.randint(1, 3))
            return tuple(sorted(rnd.sample(range(len(question.rows)), many)))
        open_rows = [row for row, name in question.rows if row not in question.closed and row != self.strategy.NONE]
        if int(detail["stop_addr"]) == 0x080199F8:  # the menu of a force without a city
            open_rows = [row for row, name in question.rows if row in open_rows and name != "機能"]
            return rnd.choice(open_rows) if open_rows and rnd.random() < 0.75 else self.strategy.NONE
        if tired:
            if branch in self.loop._COMMAND_LISTS_08019658:
                return self.loop._COMMAND_LISTS_08019658[branch][5]
            if branch in self.loop._COMMAND_MENUS_08019658:
                return self.loop._COMMAND_MENUS_08019658[branch][3]
            if branch == "submenu_080c6478":
                return self.strategy.NONE
        return rnd.choice([row for row in open_rows if self.name == "wanderer" or dict(question.rows)[row] != "放浪"])

    def between(self) -> bool:
        """The game stands between two commands or two months."""
        return self.game.branch in (self.strategy.MAIN_MENU, self.strategy.MONTH_BEGINS, self.strategy.GAME_OVER)

    def guess_until_between(self) -> None:
        asked = 0
        while not self.between():
            asked += 1
            if asked > 60:
                raise Unfit(f"no way out of {self.game.branch}")
            self.game.answer(self.guess(self.game.detail, asked > 7))

    def turn(self, month: int) -> None:
        if self.name == "wanderer":
            if month == 1:
                for row in WANDER:
                    self.game.answer(row)
                while not self.between():
                    self.game.answer(1 if self.loop.question_of(self.game.state, self.game.detail).way == "yes_no" else self.guess(self.game.detail))
            return
        record = self.strategy.StrategyMonth(month_index=month, year=0, month=0, force_snapshot="")
        self.automatic.play_month(self.game, self.plan.ruler, month, record)
        if self.name == "year":
            self.guessing = True
            for _ in range(COMMANDS_A_MONTH):
                if self.game.branch != self.strategy.MAIN_MENU:
                    break
                self.game.answer(self.guesses.choice(MENUS))
                self.guess_until_between()
            self.guessing = False

    def play(self, seed: int) -> None:
        plan, strategy = self.plan, self.strategy
        state = self.audit.cartridge_save.boot_state()
        self.audit.scenario_data.load_scenario_08086d6c(state, plan.scenario)
        state.gba_rng_seed_word_020111bc = seed
        self.game = self.automatic.game = strategy.NativeGame(state, self.console)
        answer = self.game.answer

        def kept(value: Any) -> None:
            self.keep(self.game.detail, value)
            answer(value)

        self.game.answer = kept
        with self.game.running():
            self.game.start((plan.ruler,), difficulty=plan.level, history_mode=plan.mode)
            while self.game.branch != strategy.GAME_OVER and len(self.months) < plan.months:
                self.months.append([])
                self.game.month_index = len(self.months)
                self.game.resume()
                if self.game.branch == strategy.MAIN_MENU:
                    self.turn(len(self.months))
                while self.game.branch not in (strategy.MONTH_BEGINS, strategy.GAME_OVER):
                    if self.game.branch == strategy.MAIN_MENU:
                        self.game.rest()
                    elif self.name == "wanderer":
                        self.game.answer(self.guess(self.game.detail, self.guesses.random() < 0.5))
                    else:
                        raise Unfit(f"month {len(self.months)} stops at {self.game.branch}")


def searched(audit: Any, name: str, plan: Plan, seed: int) -> Any:
    """The recipe of the game that the player of a plan plays with a random word."""
    player = Player(audit, name, plan, seed)
    with audit.speaking("ja"):
        try:
            player.play(seed)
        except (RuntimeError, player.strategy.SelectedForceWanders) as error:  # the answers lead nowhere, or the ruler has lost everything and goes on
            raise Unfit(f"{type(error).__name__} {error}") from error
    if (player.game.branch == player.strategy.GAME_OVER) != bool(plan.end):
        raise Unfit(f"{'over' if plan.end == '' else 'not over'} after {len(player.months)} months")
    return audit.Recipe(plan.scenario, plan.ruler, plan.mode, plan.level, seed, plan.end, "", "", "", tuple(audit.life.pack(month) for month in player.months))


def kept(audit: Any, name: str, rows: list[tuple[str, ...]]) -> Any:
    """The recipe that stands in the table; ``Unfit`` when the game asks something else now or an answer is none of its rows."""
    lines: dict[str, list[str]] = {}
    for _name, what, value in rows:
        lines.setdefault(what, []).append(value)
    scenario, ruler, mode, level, seed = lines["start"][0].split()
    recipe = audit.Recipe(int(scenario), int(ruler), mode, level, int(seed), PLANS[name].end, "", "", "", tuple(lines["month"]))
    answers = audit.recorded(recipe)
    with tempfile.TemporaryDirectory() as folder, audit.speaking("ja"):
        try:
            audit.play(recipe, answers, audit.play_log.PlayLog(Path(folder) / "game.jsonl"))
        except (AssertionError, RuntimeError, ValueError) as error:
            raise Unfit(f"the recorded answers do not fit: {error}") from error
    if answers.left:
        raise Unfit(f"{len(answers.left)} recorded answers are left")
    return recipe


def record(audit: Any, name: str, recipe: Any) -> list[tuple[str, str, str]]:
    """The lines of the table for a game, which is played from its answers alone; ``Unfit`` says why it is none."""
    with tempfile.TemporaryDirectory() as folder, audit.speaking("ja"):
        path = Path(folder) / "game.jsonl"
        played = audit.play(recipe, audit.recorded(recipe), audit.play_log.PlayLog(path))
        records = audit.play_log.read_records(path)
        end = records[-1]["result"] if played.over else ""
        if end != recipe.end:
            raise Unfit(f"ends with {end or 'nothing'} after {played.months} months")
        families = Counter(row["event_type"] for row in records) + Counter(row["kind"] for row in records if row["kind"] in ("date", "turn", "owner", "end"))
        wanted = {"wandering"} if name == "wanderer" else audit.FAMILIES - {"name", "internal", "wandering"} if name == "year" else {"battle", "end"}
        if missing := wanted - set(families):
            raise Unfit(f"no {', '.join(sorted(missing))}")
        if faults := audit.faults_of(path, ended=played.over):
            raise AssertionError(f"{name}, random word {recipe.seed}: {faults[0]}")
        proof = audit.proof_of(path)
    start = f"{recipe.scenario} {recipe.ruler} {recipe.mode} {recipe.level} {recipe.seed}"
    asked = sum(row["kind"] == "ask" for row in records)
    print(f"{name}: {start}, {played.months} months, {asked} answers, {len(records)} records, {played.proof}, {proof}", flush=True)
    return [(name, "start", start), (name, "end", end), (name, "families", " ".join(sorted(families))), (name, "proof", played.proof),
            (name, "log", proof), *((name, "month", month) for month in recipe.answers)]


def sessions(audit: Any, seeds: list[int]) -> list[int]:
    """The random words of the sessions, and before them new ones as long as something is lacking."""
    found: set[str] = set()

    def new(seed: int) -> set[str]:
        with tempfile.TemporaryDirectory() as folder, audit.speaking("ja"):
            log = audit.play_log.PlayLog(Path(folder) / "game.jsonl")
            audit.typed(seed, log, Path(folder))
            return audit.met(audit.play_log.read_records(log.path)) - found

    for seed in seeds:
        found |= new(seed)
    for seed in range(1, SESSIONS):
        if not (left := audit.lacking(found)):
            print(f"console: {len(seeds)} sessions, {len(found - audit.WANTED)} different questions", flush=True)
            return seeds
        if seed not in seeds and (more := new(seed)) and (more & audit.WANTED or len(more) >= 5 and "questions" in left[-1]):
            print(f"  console, random word {seed}: {', '.join(sorted(more & audit.WANTED)) or f'{len(more)} questions'}", flush=True)
            seeds, found = [seed, *seeds], found | more
    raise SystemExit(f"console: {SESSIONS} sessions do not meet {', '.join(audit.lacking(found))}; {TABLE.name} stays as it is")


def main(words: list[str]) -> int:
    if unknown := set(words) - {*PLANS, "console"}:
        return gba_local_files.finish("gba_record_play_log_games", "", (), (f"no game {sorted(unknown)}; there are {', '.join(PLANS)} and console",))
    sys.path.insert(0, str(RUNTIME))
    import play_log_audit as audit

    with TABLE.open(encoding="utf-8", newline="") as handle:
        head, *rows = [tuple(row) for row in csv.reader(handle)]
    games = {name: [row for row in rows if row[0] == name] for name in (*PLANS, audit.CONSOLE)}
    for name in words or games:
        if name == audit.CONSOLE:
            games[name] = [(name, "session", str(seed)) for seed in sessions(audit, [int(row[2]) for row in games[name]])]
            continue
        plan = PLANS[name]
        try:
            games[name] = record(audit, name, kept(audit, name, games[name]))
            continue
        except Unfit as why:
            print(f"  {name}: {why}", flush=True)
        for seed in range(plan.seed, plan.seed + SEEDS):
            try:
                games[name] = record(audit, name, searched(audit, name, plan, seed))
                break
            except Unfit as why:
                print(f"  {name}, random word {seed}: {why}", flush=True)
        else:
            return gba_local_files.finish("gba_record_play_log_games", "", (), (f"{name}: none of {SEEDS} games holds what the table wants; {TABLE.name} stays as it is",))
    with TABLE.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(head)
        writer.writerows(row for kept_rows in games.values() for row in kept_rows)
    return gba_local_files.finish("gba_record_play_log_games", f"{len(words or games)} games written, {TABLE.name} has {TABLE.stat().st_size} bytes", (), ())


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_record_play_log_games", lambda: main(sys.argv[1:])))
