"""The orders of a player beside the ROM: whole months with drawn orders in drawn countries.

A row of ``player_months.csv`` is a recipe like those of ``life_cases_audit`` and what the ROM did with it: its own main loop
``0x0807F46E`` ran in an emulated ARM7 (Unicorn) for one month on the memory of the recipe, and a player gave the orders that
``orders`` names, with drawn lists, amounts and answers.  ``asked`` holds every question with its answer; here the player says
the same.  ``life_cases_audit.play`` compares the questions, the number and the bounds of the random draws and the memory of the
realm at every turn, the fields of ``shows`` in clear, the sentences, and the words and limits of the questions, and shows all of them in
the other languages.  The rows are those months of a long search that reach
rules nothing else reaches or find a wrong number in them.  No ROM code runs here: neither the cartridge file nor Unicorn is
needed.

``python player_months_audit.py [WORD ...]`` plays the months whose orders contain one of the words, all without words.
"""
from __future__ import annotations

import csv
import functools
import sys
from pathlib import Path
from typing import Iterable

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import life_cases_audit as life

ROWS = Path(__file__).resolve().parent / "player_months.csv"
COLUMNS = ("orders", "scenario", "players", "mode", "opening", "steps", "seed", "first", "months", "shows", *life.Run._fields)


def rows() -> list[tuple[str, life.Case, life.Run]]:
    with ROWS.open(encoding="utf-8", newline="") as handle:
        table = [
            (
                f"{number}, {line['orders']}",
                life.Case(
                    (int(line["scenario"]), tuple(map(int, line["players"].split())), int(line["mode"]), int(line["opening"])),
                    line["steps"], int(line["seed"]), line["first"], int(line["months"]), line["shows"],
                ),
                life.Run(*(line[field] for field in life.Run._fields)),
            )
            for number, line in enumerate(csv.DictReader(handle), 1)
        ]
    if not table:
        raise ValueError(f"{ROWS.name} holds no month")
    return table


AUDITS = tuple((name, functools.partial(life.play, name, case, run, None)) for name, case, run in rows())


def every_question_has_its_run() -> None:
    lost = set(life.QUESTIONS) - set(life.CASES) - {name for name, _call in AUDITS}
    if lost:
        raise AssertionError(f"question_words.csv names runs that neither audit plays: {sorted(lost)}")


def main(words: Iterable[str] = ()) -> int:
    words = tuple(words)
    chosen = [(name, call) for name, call in AUDITS if not words or any(word in name for word in words)]
    if not chosen:
        return audit_result.finish("player_months_audit", "", (), (f"no month has orders with {words}",))
    runs = [call.args[2] for _name, call in chosen]
    draws = sum(int(run.marks.split()[-1].split(":")[1]) for run in runs)
    questions = sum(len(life.unpack(run.asked)) for run in runs)
    if not words:
        chosen.append(("every_question_has_its_run", every_question_has_its_run))
    return audit_result.parts("player_months_audit", chosen, f"parts, {len(runs)} months of the ROM with {draws} draws and {questions} questions")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
