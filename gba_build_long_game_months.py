#!/usr/bin/env python3
"""Make ``rom_free_csv_runtime/long_game_months.csv`` from the recordings of ``gba_month_recorder_bizhawk.lua``.

    gba_build_long_game_months.py NAME=FOLDER [NAME=FOLDER ...] [--output FILE]

``NAME`` is ``scenario-level-mode``, for example ``0-normal-shijitsu``.  ``FOLDER`` holds ``months.txt``, ``idle.txt`` and
``play.txt`` of the recorder.  A game that was named before keeps its rows unless it is named again.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
from pathlib import Path

import gba_local_files

OUTPUT = Path(__file__).resolve().parent / "rom_free_csv_runtime" / "long_game_months.csv"
FIELDS = ("game", "what", "number", "year", "month", "draws", "seed", "memory")


def digest(hashes: list[str]) -> str:
    return hashlib.sha256(" ".join(hashes).encode()).hexdigest()[:12].upper()


def rows_of(name: str, folder: Path) -> list[tuple[object, ...]]:
    """The rows of one recording: the title, the first turn, then waits and months in the order of the draws, and the end."""
    said = [line.split() for line in (folder / "play.txt").read_text(encoding="utf-8").splitlines()]
    months = [line.split() for line in (folder / "months.txt").read_text(encoding="utf-8").splitlines() if len(line.split()) == 14]
    waits = [line.split() for line in (folder / "idle.txt").read_text(encoding="utf-8").splitlines() if len(line.split()) == 5]
    title = next(words for words in said if words[0] == "title")
    first = next(words for words in said if words[0] == "turn")
    out: list[tuple[object, ...]] = [
        (name, "title", 0, 0, 0, 0, title[1], ""),
        (name, "turn", 0, int(first[1]), int(first[2]), 0, first[3], digest(first[4:11])),
    ]
    out[:0] = [(name, "setup", 0, 0, 0, 0, words[1], "") for words in said if words[0] == "setup"]
    asked = [(name, "asked", 0, 0, 0, 0, words[1], "") for words in said if words[0] == "asked"]
    for _mark, _place, draws, seed, _idle in waits:
        out.append((name, "wait", 0, 0, 0, int(draws), seed, ""))
    for words in months:
        out.append((name, "month", int(words[0]), int(words[1]), int(words[2]), int(words[4]) - int(words[13]), words[3], digest(words[6:13])))
    begin = [row[1] for row in out].index("turn")
    out[begin + 1:] = sorted(out[begin + 1:], key=lambda row: (row[5], row[1] == "month"))
    out[begin:begin] = asked
    for words in said:
        if words[0] == "end":
            out.append((name, "end", int(words[1]), int(words[2]), int(words[3]), int(words[4]), words[5], digest(words[6:13])))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recordings", nargs="*", metavar="NAME=FOLDER")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    folders = [(recording.split("=", 1)[0], Path(recording.partition("=")[2])) for recording in args.recordings]
    absent = [folder / file for _name, folder in folders for file in ("play.txt", "months.txt", "idle.txt") if not (folder / file).is_file()]
    if absent or not folders:
        missing = gba_local_files.trace_missing(absent[0] if absent else Path("play.txt"), "gba_month_recorder_bizhawk.lua")
        return gba_local_files.finish("gba_build_long_game_months", "", (gba_local_files.left_out("the table of the recorded months, nothing was written", missing),), ())
    games: dict[str, list[tuple[object, ...]]] = {}
    if args.output.exists():
        with args.output.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                games.setdefault(row["game"], []).append(tuple(row[field] for field in FIELDS))
    for name, folder in folders:
        games[name] = rows_of(name, folder)
        print(f"{name}: {sum(row[1] == 'month' for row in games[name])} months")
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(FIELDS)
        for name in sorted(games):
            writer.writerows(games[name])
    return gba_local_files.finish("gba_build_long_game_months", f"{len(folders)} recordings, {sum(map(len, games.values()))} rows written", (), ())


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_build_long_game_months", main))
