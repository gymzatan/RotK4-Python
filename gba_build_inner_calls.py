#!/usr/bin/env python3
"""Make ``rom_free_csv_runtime/branch_calls.csv``: what the functions inside the runs of ``branch_cases.jsonl`` are handed and give back in the ROM.

    gba_build_inner_calls.py [WORD ...] [--jobs N]            compares the lines whose names contain a word (else all) with the table
    gba_build_inner_calls.py [WORD ...] [--jobs N] --write    writes their words

It needs the ROM beside the repository and the package ``unicorn``.  Every line runs twice, in Python and in the ROM; both are watched at
the functions of ``inner_calls.csv`` (``rom_free_csv_runtime/inner_calls.py`` says what its columns and the words mean).  Where a rule gets another
name, its name in ``inner_calls.csv`` changes; where a rule takes over the work of another one, the words are written again, and
every word that turns into ``?`` is a call that the ROM does not make: read the ROM there.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import multiprocessing
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

import gba_build_branch_cases as branches
import gba_local_files
from gba_rom_machine import BASE, BLANK, Machine, find_rom, ready

sys.path.insert(0, str(Path(__file__).resolve().parent / "rom_free_csv_runtime"))
audit = branches.audit
inner_calls = audit.inner_calls


class RomCalls:
    """The calls of the functions of the table in the machine: seen at the first instruction and at every ``bx`` of the function."""

    def __init__(self, vm: Machine) -> None:
        self.on, self.calls = False, defaultdict(set)
        self.open: list[tuple[int, int, list[int], tuple[int, ...]]] = []
        starts = vm.code.starts
        for address in sorted({int(call[:8], 16) for call in inner_calls.table()}):
            vm.on(address, self._enter(address, vm.hooks.get(address)))
            at = starts.index(address)
            end = starts[at + 1] if at + 1 < len(starts) else address + 0x400
            for place in range(address, end, 2):
                if vm.code.halves[(place - BASE) // 2] & 0xFF87 == 0x4700:
                    vm.on(place, self._leave(address, vm.hooks.get(place)))

    def _enter(self, address: int, old: Any) -> Any:
        def enter(vm: Machine, regs: list[int]) -> int | None:
            if self.on:
                sp = vm.sp()
                while self.open and self.open[-1][1] <= sp:  # left without an end that was seen
                    self.open.pop()
                self.open.append((address, sp, list(regs), tuple(vm.u32(sp + 4 * at) for at in range(3))))
            got = old(vm, regs) if old is not None else None
            if got is not None and self.on and self.open and self.open[-1][0] == address:
                self._note(got)
            return got
        return enter

    def _leave(self, address: int, old: Any) -> Any:
        def leave(vm: Machine, regs: list[int]) -> int | None:
            if self.on and self.open:
                sp = vm.sp()
                while self.open and self.open[-1][1] < sp:
                    self.open.pop()
                if self.open and self.open[-1][0] == address and self.open[-1][1] == sp:
                    self._note(regs[0])
            return old(vm, regs) if old is not None else None
        return leave

    def _note(self, result: int) -> None:
        address, _sp, regs, stack = self.open.pop()
        self.calls[address].add((*regs[:4], *stack, result & 0xFFFFFFFF))

    @contextlib.contextmanager
    def watching(self) -> Iterator[None]:
        self.calls, self.open, self.on = defaultdict(set), [], True
        try:
            yield
        finally:
            self.on = False

    def as_rows(self) -> dict[str, set[tuple[int, ...]]]:
        """The calls with the places and masks of the table."""
        out = {}
        for call, (places, _functions) in inner_calls.table().items():
            rows = self.calls.get(int(call[:8], 16))
            if rows:
                where, mask = inner_calls.places_of(places)
                out[call] = {(*(row[at] & size for at, size in where), *((row[-1] & mask,) if mask else ())) for row in rows}
        return out


_console: branches.Console | None = None
_rom: RomCalls | None = None


def one(case: dict[str, Any]) -> tuple[str, str]:
    """The line and the words of its calls."""
    global _console, _rom
    if _console is None:
        branches.game_loop.set_language("ja")
        _console = branches.Console(find_rom().read_bytes(), None)
        _rom = RomCalls(_console.vm)
        call = _console.vm.call

        def watched(entry: int, *args: Any, **more: Any) -> Any:
            """Only the call of the line, not what the console does to lay it."""
            if _console.quiet:
                return call(entry, *args, **more)
            with _rom.watching():
                return call(entry, *args, **more)
        _console.vm.call = watched
    with contextlib.redirect_stdout(io.StringIO()):
        mine = audit.run(case, case.get("copy", 0), branches.Noted)
        _console.play(case, mine["before"], mine["player"].seen, mine["player"].held, mine["player"].state, mine.get("chip", BLANK))
    return f"{case['area']} {case['no']}", inner_calls.words(mine["calls"], _rom.as_rows())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="*", metavar="WORD", help="only lines whose names contain one of the words")
    parser.add_argument("--jobs", type=int, default=1, help="lines at the same time")
    parser.add_argument("--write", action="store_true", help="write the words into the table")
    args = parser.parse_args()
    try:
        ready()
    except gba_local_files.LocalFileMissing as missing:
        return gba_local_files.finish("gba_build_inner_calls", "", (gba_local_files.left_out("the calls inside the runs of the ROM", missing),), ())
    cases = [case for case in audit.load() if "page" not in case and (not args.words or any(word in case["name"] for word in args.words))]
    held, found, faults = inner_calls.lines(), {}, []
    with multiprocessing.Pool(args.jobs, audit.load) as pool:
        for name, words in pool.imap_unordered(one, cases, chunksize=4):
            found[name] = words
            if held.get(name) != words:
                before, now = set(held.get(name, "").split()), set(words.split())
                print(name, "-", " ".join(sorted(before - now)[:12]), "+", " ".join(sorted(now - before)[:12]), flush=True)
                faults += [] if args.write else [f"{name}: {inner_calls.LINES.name} does not hold the calls of the ROM"]
    if args.write:
        rows = [(name, found.get(name, held.get(name, ""))) for case in audit.load() if "page" not in case for name in [f"{case['area']} {case['no']}"]]
        with inner_calls.LINES.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, lineterminator="\n").writerows([("line", "calls"), *rows])
    return gba_local_files.finish("gba_build_inner_calls", f"{len(cases)} lines {'written' if args.write else 'compared'}", (), faults)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_build_inner_calls", main))
