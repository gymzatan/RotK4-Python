"""Whole games without a player, month by month beside the real machine.

``long_game_months.csv`` was recorded: BizHawk ran the ROM from its title, and ``gba_month_recorder_bizhawk.lua`` pressed the
keys of a new game.  At the first turn (``0x0807F504``) the recorder cleared the bytes of the human rulers, so the computer
plays every ruler.  At every ``0x0807F46E`` it noted the date, the seed of the random numbers, how many numbers the rules had
drawn since the first turn, and the hashes of seven sections of the memory.  Neither the emulator nor its memory is needed to run the checks.

Here the same game begins at the title of ``run_game.py`` with the same choices and the seed of the machine.  Every month
has to end with the same date, seed, number of draws and memory.

Some loops of the ROM ask the keys as fast as the processor can and draw a number each time (``0x0807F5F0``).  How many
they draw is no rule of the game: a row ``wait`` gives the seed with which the machine leaves such a loop.  So does a row
``asked`` for a question to the player, which can only come before the first turn; the recorder says yes.  The machine also
waits for keys on its way from the menus to the first month: ``setup`` is the seed of ``0x0808937C``, which mixes the forces
in the mode 仮想 (without such a row it must not draw), and ``title`` the seed of the first ``0x08062EA0``.  Between the two
only the sentence of the start (``0x08089C9E``) draws while it waits.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import multiprocessing
import sys
import tempfile
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import audit_result
import run_game

run_game._install_package_shell()
player = importlib.import_module(f"{run_game.PKG}.data.auto_player_strategy")
cartridge_save = importlib.import_module(f"{run_game.PKG}.data.cartridge_save")
rom_rng = importlib.import_module(f"{run_game.PKG}.data.rom_rng")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")
commands = player.commands

TABLE = ROOT / "long_game_months.csv"
SECTIONS = (0x0201345C, 0x02018588, 0x020194FC, 0x02013A88, 0x020159C8, 0x02013500, 0x0201A9A4)
MONTHS = 24
RULERS = 25


class Row(NamedTuple):
    """One line of the table.  ``number`` counts the months; ``draws`` counts the rules' numbers since the first turn."""

    game: str
    what: str
    number: int
    year: int
    month: int
    draws: int
    seed: str
    memory: str


class Reached(Exception):
    """The last month to compare is over."""


def digest(sections: list[bytes]) -> str:
    """The hash of the seven hashes the recorder writes."""
    hashes = " ".join(hashlib.sha256(raw).hexdigest()[:12].upper() for raw in sections)
    return hashlib.sha256(hashes.encode()).hexdigest()[:12].upper()


def games() -> dict[str, list[Row]]:
    found: dict[str, list[Row]] = {}
    with TABLE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            line = Row(row["game"], row["what"], int(row["number"]), int(row["year"]), int(row["month"]), int(row["draws"]), row["seed"], row["memory"])
            found.setdefault(line.game, []).append(line)
    return found


class Beside:
    """Python's game, watched at every draw and every month."""

    def __init__(self, rows: list[Row], months: int) -> None:
        self.setup = next((row for row in rows if row.what == "setup"), None)
        self.begin = next(row for row in rows if row.what == "title")
        self.first = next(row for row in rows if row.what == "turn")
        self.months = [row for row in rows if row.what == "month"][:months or None]
        self.waits = [row for row in rows if row.what == "wait"]
        self.asked = [row for row in rows if row.what == "asked"]
        self.end = next((row for row in rows if row.what == "end"), None) if len(self.months) == sum(row.what == "month" for row in rows) else None
        self.state: Any = None
        self.began = False
        self.waited: int | None = None  # the seed behind the sentence of the start
        self.draws = -1  # before the first turn nothing is counted
        self.done = 0

    def compare(self, row: Row, what: str) -> None:
        state = self.state
        date = state.gba_scenario_header_raw
        seen = Row(row.game, row.what, row.number, int.from_bytes(date[:2], "little"), date[2], self.draws,
                   f"{state.gba_rng_seed_word_020111bc:08X}", digest([state.read(address, size) for _offset, address, size in cartridge_save.SECTIONS if address in SECTIONS]))
        if seen != row:
            wrong = [f"{name}: ROM {theirs}, Python {ours}" for name, theirs, ours in zip(Row._fields, row, seen, strict=True) if theirs != ours]
            raise AssertionError(f"{row.game}, {what}: {'; '.join(wrong)}")

    def leave_the_loops(self) -> None:
        while self.waits and self.waits[0].draws <= self.draws:
            row = self.waits.pop(0)
            if row.draws < self.draws:
                raise AssertionError(f"{row.game}: the machine waits after {row.draws} draws, Python has drawn {self.draws}")
            self.state.gba_rng_seed_word_020111bc = int(row.seed, 16)

    def drawn(self, bound: int) -> None:
        if self.draws >= 0 and bound & 0xFFFF:
            self.leave_the_loops()
            self.draws += 1

    def answer(self, _detail: dict[str, Any]) -> int:
        if self.draws >= 0 or not self.asked:
            raise AssertionError(f"{self.begin.game}: Python asks the player, the ROM does not")
        self.state.gba_rng_seed_word_020111bc = int(self.asked.pop(0).seed, 16)
        return 1

    def start_is_told(self, wait: Any, count: int) -> Any:
        """``0x08089C9E``: how often the machine draws while the sentence of the start waits is up to its keys."""
        if self.setup is None and self.state.gba_rng_seed_word_020111bc != int(self.begin.seed, 16):
            raise AssertionError(f"{self.begin.game}: Python draws before the start, and the table has no row setup")
        result = wait(self.state, count)
        self.waited = self.state.gba_rng_seed_word_020111bc
        return result

    def month_begins(self) -> None:
        """``0x08062EA0``: the first one begins with the seed the machine has there."""
        if self.began:
            return
        if self.state.gba_rng_seed_word_020111bc != self.waited:
            raise AssertionError(f"{self.begin.game}: Python draws between the sentence of the start and the first month")
        self.began = True
        self.state.gba_rng_seed_word_020111bc = int(self.begin.seed, 16)

    def turn_begins(self) -> None:
        """``0x0807F504`` of the first month: the recorder makes the player's ruler one of the computer's."""
        if self.draws >= 0:
            return
        raw = bytearray(self.state.gba_global_02013500_raw)
        raw[0x1D:0x1D + RULERS] = bytes(RULERS)
        self.state.gba_global_02013500_raw = bytes(raw)
        self.draws = 0
        self.compare(self.first, "the first turn")

    def unified(self) -> None:
        """``0x0807A4E4``: one ruler holds every city, and the game is over."""
        self.leave_the_loops()
        if self.end is None:
            raise AssertionError(f"{self.begin.game}: Python's game ends after month {self.done}, that of the ROM goes on")
        self.compare(self.end, "the end of the game")
        raise Reached

    def month_ends(self) -> None:
        if self.draws < 0:
            return
        self.leave_the_loops()
        row = self.months[self.done]
        self.compare(row, f"month {row.number} ({row.year}/{row.month})")
        self.done += 1
        if self.done == len(self.months) and self.end is None:
            raise Reached


def play(name: str, rows: list[Row], months: int) -> str:
    """Play one recorded game and compare it; the result is what was compared."""
    beside = Beside(rows, months)
    scenario, level, mode = name.split("-")
    plain = commands._gba_rng_advance_08071500, rom_rng.RomRng.rand, commands._gba_open_actor_0801a11c, commands._gba_special_window_0806357c, commands._gba_unified_0807a4e4, commands._gba_month_step_08062ea0
    wait = commands._gba_result_delay_0807f768

    def advance(state: Any, bound: int) -> Any:
        beside.drawn(bound)
        return plain[0](state, bound)

    def rand(self: Any, bound: int) -> int:
        beside.drawn(bound)
        return plain[1](self, bound)

    def open_actor(state: Any, detail: dict[str, Any]) -> dict[str, Any]:
        beside.turn_begins()
        return plain[2](state, detail)

    def special_window(state: Any, *args: Any, **more: Any) -> Any:
        beside.month_ends()
        return plain[3](state, *args, **more)

    def delay(state: Any, count: int) -> dict[str, object]:
        return beside.start_is_told(wait, count) if beside.waited is None else wait(state, count)

    def month_step(state: Any) -> dict[str, object]:
        beside.month_begins()
        return plain[5](state)

    commands._gba_rng_advance_08071500, rom_rng.RomRng.rand, commands._gba_open_actor_0801a11c, commands._gba_special_window_0806357c = advance, rand, open_actor, special_window
    commands._gba_month_step_08062ea0, commands._gba_result_delay_0807f768 = month_step, delay
    commands._gba_unified_0807a4e4 = lambda _state: beside.unified()
    try:
        with tempfile.TemporaryDirectory() as folder:
            cartridge_save.insert(cartridge_save.Cartridge(Path(folder) / "empty.sav"))
            state = beside.state = cartridge_save.boot_state()
            cartridge_save.title_08089c3c(state)
            scenario_data.load_scenario_08086d6c(state, int(scenario))
            state.gba_rng_seed_word_020111bc = int((beside.setup or beside.begin).seed, 16)
            game = player.NativeGame(state, console=beside.answer)
            ruler = next(force.id for force in state.forces if force.ruler_id not in (None, 0xFFFF))
            try:
                game.start((ruler,), difficulty=level, history_mode=mode)
                game.resume()
            except Reached:
                pass
            else:
                raise AssertionError(f"{name}: Python's game stops at {game.branch} after month {beside.done}")
    finally:
        (commands._gba_rng_advance_08071500, rom_rng.RomRng.rand, commands._gba_open_actor_0801a11c, commands._gba_special_window_0806357c, commands._gba_unified_0807a4e4,
         commands._gba_month_step_08062ea0) = plain
        commands._gba_result_delay_0807f768 = wait
        cartridge_save.insert(None)
    return f"{beside.done} months, {beside.draws} draws{', to the end' if beside.end else ''}"


def one(job: tuple[str, list[Row], int]) -> tuple[str, str, str]:
    name, rows, months = job
    try:
        return name, play(name, rows, months), ""
    except Exception as error:  # a wrong rule may stop the runtime anywhere
        return name, "", audit_result.fault_of(error)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--games", nargs="*", help="names of recorded games; all without it")
    parser.add_argument("--months", type=int, default=MONTHS, help="months of every game, 0 for all that are recorded")
    parser.add_argument("--jobs", type=int, default=1, help="games at the same time")
    args = parser.parse_args()
    recorded = games()
    unknown = [name for name in args.games or () if name not in recorded]
    jobs = [(name, recorded[name], args.months) for name in args.games or recorded if name in recorded]
    if args.jobs > 1:
        with multiprocessing.Pool(args.jobs) as pool:
            results = pool.map(one, jobs, chunksize=1)
    else:
        results = [one(job) for job in jobs]
    for name, good, bad in results:
        if not bad:
            print(f"{name}: {good}")
    faults = [f"{name}: {bad}" for name, _good, bad in results if bad]
    good = len(results) - len(faults)
    faults += [f"{name}: no game has this name" for name in unknown]
    months = f"{args.months} months of each" if args.months else "all recorded months"
    return audit_result.finish("long_game_audit", f"{good} games like on the real machine, {months}", (), faults)


if __name__ == "__main__":
    raise SystemExit(main())
