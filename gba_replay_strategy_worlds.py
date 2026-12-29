#!/usr/bin/env python3
"""Let the ROM's own code play the computer worlds of ``strategy_comparison.py`` and compare every month.

    gba_replay_strategy_worlds.py [WORD ...] [--reports DIR] [--jobs N]

DIR is the folder that ``strategy_comparison.py --out-dir`` wrote (``rom_free_csv_runtime/strategy_reports`` without it); a WORD picks the
worlds whose file name contains it.  It needs the ROM beside the repository and the package ``unicorn``.

The console is switched on, the title gets the scenario, no ruler and the four cells of the case, and the seed of the case is written where
the choices are over (0x080899B4).  No key is pressed from there on, so the wait behind the first sentence draws as it does in the matrix.
At the head of every month (0x08062F38) and where the game ends, the seed and the sixteen sections of a save give the word of
``strategy_comparison.fingerprint``.  Python wrote the same words into the file of the game, one for the start, for every month and for the end.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
from hashlib import sha256
from pathlib import Path
from typing import Any

import gba_build_recorded_games as recorded
import gba_local_files
from gba_rom_machine import BLANK, Machine, find_rom, ready

NAME = "gba_replay_strategy_worlds"
REPORTS = Path(__file__).resolve().parent / "rom_free_csv_runtime" / "strategy_reports"
MONTH_BEGINS = 0x08062F38
MODES, LEVELS = {"shijitsu": 0, "kasou": 1}, {"normal": 0, "advanced": 1}
MORE_MONTHS = 2  # beyond those of the matrix: a game that ends there has to end by itself


class World(recorded.Recorder):
    """The console without a player; ``words`` are its fingerprints."""

    def __init__(self, *args: Any) -> None:
        self.words: list[str] = []
        super().__init__(*args)

    def keep(self) -> None:
        whole = sha256(self.vm.u32(recorded.SEED).to_bytes(4, "little"))
        for _offset, address, size in recorded.SECTIONS:
            whole.update(self.vm.read(address, size))
        self.words.append(whole.hexdigest()[:16])

    def sections(self) -> tuple[bytes, ...]:
        return ()

    def note(self, what: str, **more: Any) -> None:
        if what == "title" and not self.quiet:
            self.keep()
        super().note(what, **more)

    def told(self, _vm: Machine, _regs: list[int]) -> None:
        """The recorder gives back the seed before the wait, because a player may press a key there; here nobody does."""
        self.note("told")

    def _hooks(self) -> None:
        super()._hooks()
        self.vm.on(MONTH_BEGINS, lambda _vm, _regs: self.keep())


def one(path: Path) -> tuple[str, int, int, str]:
    """The world of one file: its name, how many words were compared, the draws of the ROM, and what differs."""
    game = json.loads(path.read_text(encoding="utf-8"))
    case, python = game["case"], game["fingerprints"]
    start = recorded.Start(case["seed"], case["scenario"], (), (1, MODES[case["mode"]], 1, LEVELS[case["level"]]))
    nobody = recorded.recipe(0)._replace(
        number=9200000, kind="looker-on", starts=(start,), wishes=(), months=len(python) + MORE_MONTHS, after=-1, takeover=0.0, cities=0, ending="look on",
        plan=(), unites=-1, gives=False, crown=False, heir=0, begins=0, people="", says=())
    world = World(find_rom().read_bytes(), nobody, BLANK, None, 400000).play()
    asked = sum(event.what == "ask" for event in world.events)
    apart = next((at for at, (rom, mine) in enumerate(zip(world.words, python)) if rom != mine), None)
    fault = ""
    if asked:
        fault = f"the ROM asked {asked} questions in a world without a player"
    elif apart is not None:
        fault = f"word {apart} of {len(python)}: ROM {world.words[apart]}, Python {python[apart]}"
    elif len(world.words) < len(python) or world.why == "title" and len(world.words) != len(python):
        fault = f"the ROM has {len(world.words)} words and ends with {world.why}, Python has {len(python)}"
    elif world.why not in ("title", "months"):
        fault = f"the ROM ends with {world.why}"
    return path.stem, len(python), len(world.draws), fault


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="*", metavar="WORD", help="only worlds whose file names contain one of the words")
    parser.add_argument("--reports", type=Path, default=REPORTS, metavar="DIR", help="the folder of the matrix")
    parser.add_argument("--jobs", type=int, default=1, help="worlds at the same time")
    args = parser.parse_args()
    paths = [path for path in sorted(args.reports.glob("scenario_*_world_*.json")) if not args.words or any(word in path.name for word in args.words)]
    try:
        ready()
        if not paths:
            raise gba_local_files.LocalFileMissing(args.reports.name, "run rom_free_csv_runtime/strategy_comparison.py --out-dir DIR, then --reports DIR")
    except gba_local_files.LocalFileMissing as missing:
        return gba_local_files.finish(NAME, "", (gba_local_files.left_out("the computer worlds of the matrix played by the ROM", missing),), ())
    compared = draws = 0
    faults = []
    with multiprocessing.Pool(args.jobs, maxtasksperchild=1) as pool:
        for name, words, drawn, fault in pool.imap_unordered(one, paths, chunksize=1):
            compared, draws = compared + words, draws + drawn
            print(f"{name}: {fault or f'{words} words like the ROM, {drawn} draws'}", flush=True)
            faults += [f"{name}: {fault}"] if fault else []
    return gba_local_files.finish(NAME, f"{len(paths)} worlds, {compared} words of the seed and the sections of a save, {draws} draws of the ROM", (), faults)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended(NAME, main))
