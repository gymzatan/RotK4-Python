"""Inventory of the ROM's code: every function, every byte of the executable area, and what each function does to the game.

The audit reads the local ROM (found like the other ``gba_*`` tools find it) and builds everything again from the bytes:

1. the code map: recursive descent from the entry, the interrupt handler, every code address in literal pools and in data,
   direct ``bl``, tail branches, switch tables, ARM code, code that the program copies to RAM;
2. the class of every byte of the executable area;
3. what every function reads, writes and calls (constants followed through registers, stack slots and arguments);
4. the class of every function (``implemented``, ``partial``, ``inlined``, ``presentation``, ``library``, ``hardware``, ``dead``,
   ``open``) with its proof: ``name`` or ``table`` = the runtime has a function or a table with that address in its name;
   ``closure`` = no way to the saved state, the random numbers or RAM that a rule function uses, at the addresses that callers
   hand over neither; ``games`` = entered in
   recordings in which Python and the ROM agreed; ``range`` = the address decides; ``unreachable`` = nothing leads there;
   ``read`` = decided by reading the code, the reason is in ``note``;
5. every place of the ROM, of the RAM and of the hardware that live code names, with its readers and writers;
6. who holds every RAM cell that a rule uses or that is saved (``held_by``): ``state.``, ``battle.``, ``officer.``, ``city.`` or
   ``force.`` and a name = a place in the tables of ``rom_free_csv_runtime/structures.py``, the smallest one that covers the
   cell; ``window`` = an object that its builder fills once with constants; ``call`` = inside each call of these functions
   the cell is written before it is read, on every way through the code; otherwise the words of
   ``docs/ROM_RAM_WORK.csv``: which functions share the cell, that no reader is reached but through them, and why.  The words
   stand also behind the name of a cell that ``rom_free_csv_runtime/console_memory.py`` leaves out of the comparison beside the ROM.

Without options it compares all this with ``docs/ROM_FUNCTION_COVERAGE.csv`` and ``docs/ROM_DATA_COVERAGE.csv`` and fails when a
function has no class or reason, a byte is unexplained or a table is not up to date. It writes only with ``--write``, which also
finds the Python function of an address again after a change of names.

``docs/ROM_BRANCH_COVERAGE.csv`` is made by hand: one verdict for every basic block that was judged alone (``rule`` = compared
with the ROM in the named case of the repository, ``display`` = picture, sound, movement of a cursor or hardware, ``dead`` = nothing leads there,
``endless`` = the ROM itself does not come back). The audit checks that the blocks are blocks of the ROM, that no function without a
recording lacks one, that a display block from which the random generator is reached says what becomes of the draws, that none writes the
saved state, at an address that a caller hands over neither, that one from which a writer of the state is reached says what becomes of the
state, and that the verdicts agree with the branches and calls of the code: nothing that runs may lead only to dead blocks, and nothing
may live behind dead blocks alone. The function table counts the verdicts of each function in ``unrun``, so that no row gets lost or
changes alone.

The sources are read in the other direction: a Python function that a table names must be reached from ``run_game.main``, and every
place where Python stops (a ``raise``, a ``stop_addr``, a name with ``pending`` or ``placeholder``) must lead to a function of the table.
``docs/ROM_STOP_COVERAGE.csv`` holds these places; a new one, or one that is gone, fails until ``--write`` has entered it.

``docs/REMAINING_BOUNDARIES.md`` says in ``LEDGER_NUMBERS`` how many functions, places, blocks and recorded cases there are: each sentence has to
stand there with the numbers of the tables.

Without the ROM only the tables among themselves and the sources are checked; the audit prints what it has left out.
"""

from __future__ import annotations

import argparse
import ast
import bisect
import csv
import importlib
import json
import re
import struct
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import gba_local_files
from gba_rom_integrity import forbid_gba_rom, load_gba_rom_bytes

BASE = 0x08000000
CODE_LOW, CODE_HIGH = 0x080000C0, 0x080D1AEC  # the last function ends where the constants 0x080D1AEC begin
ARM_ROOTS = (0x080000C0, 0x080000FC)  # the cartridge entry; the interrupt handler that is copied to 0x02000004

# Code that runs from RAM: (RAM address, ROM address, length, who copies it)
RAM_COPIES = (
    (0x02000004, 0x080000FC, 0x800, 0x0800020C),
    (0x03001380, 0x080C8DF4, 0x400, 0x080C9A20),
)


@dataclass
class Function:
    start: int
    arm: bool = False
    code: set = field(default_factory=set)      # addresses of the halfwords (Thumb) or of both halfwords of a word (ARM)
    order: list = field(default_factory=list)   # instruction addresses, ascending
    pools: dict = field(default_factory=dict)   # literal address -> word
    tables: dict = field(default_factory=dict)  # switch table -> targets
    calls: list = field(default_factory=list)   # (site, target)
    tails: list = field(default_factory=list)   # (site, target): a branch or a fall into another function
    indirect: list = field(default_factory=list)  # (site, register)
    far: list = field(default_factory=list)     # (site, target): bl used as a long branch inside the function
    swi: list = field(default_factory=list)
    faults: list = field(default_factory=list)
    dead: set = field(default_factory=set)      # halfwords inside the function that nothing reaches

    @property
    def size(self) -> int:
        return len(self.code) + len(self.code)


class CodeMap:
    def __init__(self, rom: bytes):
        self.rom = rom
        self.half = struct.unpack("<%dH" % (CODE_HIGH - BASE >> 1), rom[:CODE_HIGH - BASE])
        self.functions: dict[int, Function] = {}
        self.why: dict[int, str] = {}
        self.starts: set[int] = set()
        self._jumps: dict[int, bool] = {}
        self._build()

    def h(self, address: int) -> int:
        return self.half[address - BASE >> 1]

    def blocks(self, start: int) -> list[int]:
        """Where the basic blocks of a function begin: its entry, the targets of its branches and what stands behind a condition."""
        item = self.functions[start]
        out = {start, *(target for _, target in item.far), *(target for targets in item.tables.values() for target in targets)}
        for at in item.order:
            op = self.h(at)
            if self.call_target(at) is None and op & 0xF000 == 0xD000 and op >> 8 & 15 < 14:
                offset = op & 0xFF
                out.update((at + 2, at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset)))
            elif op & 0xF800 == 0xE000:
                offset = op & 0x7FF
                out.add(at + 4 + 2 * (offset - 0x800 if offset & 0x400 else offset))
        return sorted(out & item.code)

    def flow(self, start: int) -> dict[int, tuple[list, bool, list]]:
        """For every block: the blocks that it goes to, whether these are all its ways, and what it calls."""
        item, blocks = self.functions[start], self.blocks(start)
        far, leaders, out = dict(item.far), set(blocks), {}
        for block in blocks:
            at, ways, calls = block, [], []
            while at in item.code:
                op, target = self.h(at), self.call_target(at)
                if at in far:
                    ways = [far[at]]
                elif target is not None:
                    calls.append(target)
                elif op & 0xF000 == 0xD000 and op >> 8 & 15 < 14:
                    offset = op & 0xFF
                    ways = [at + 2, at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset)]
                elif op & 0xF800 == 0xE000:
                    offset = op & 0x7FF
                    ways = [at + 4 + 2 * (offset - 0x800 if offset & 0x400 else offset)]
                elif op & 0xFF87 == 0x4687 and op != 0x46F7:
                    before = self.h(at - 2)
                    near = item.pools.get((at + 2 & ~3) + (before & 0xFF) * 4) if before & 0xF800 == 0x4800 and before >> 8 & 7 == op >> 3 & 15 else None
                    ways = [near] if near in leaders else [to for targets in item.tables.values() for to in targets]
                if ways or op & 0xFF00 == 0xBD00 or op & 0xFF87 in (0x4700, 0x4687):
                    break
                at += 2 if target is None else 4
                if at in leaders:
                    ways = [at]
                    break
            inside = [way for way in dict.fromkeys(ways) if way in leaders]
            out[block] = inside, len(inside) == len(set(ways)), calls
        return out

    def w(self, address: int) -> int:
        return struct.unpack_from("<I", self.rom, address - BASE)[0]

    # ---- instructions ---------------------------------------------------------------------------------------
    def call_target(self, address: int) -> int | None:
        first, second = self.h(address), self.h(address + 2) if address + 2 < CODE_HIGH else 0
        if first & 0xF800 == 0xF000 and second & 0xF800 == 0xF800:
            high = first & 0x7FF
            high -= 0x800 if high & 0x400 else 0
            return address + 4 + (high << 12) + ((second & 0x7FF) << 1) & 0xFFFFFFFF
        return None

    def _far_jump(self, start: int, target: int) -> bool:
        """The compiler branches over long distances with ``bl``: the target closes a stack frame that it does not open."""
        if not start < target < start + 0x8000 or self.h(target) & 0xFF00 == 0xB500 or target >= 0x080C8D60:
            return False
        if target not in self._jumps:
            at, steps = target, 0
            while steps < 400:
                op = self.h(at)
                steps += 1
                if self.call_target(at) is not None:
                    at += 4
                    continue
                if op & 0xFF00 in (0xB400, 0xB500) or op == 0x4770:
                    break
                if op & 0xFE00 == 0xBC00 or op & 0xFF80 == 0xB000:
                    self._jumps[target] = True
                    return True
                if op & 0xF800 == 0xE000:
                    offset = op & 0x7FF
                    at += 4 + 2 * (offset - 0x800 if offset & 0x400 else offset)
                    continue
                at += 2
            self._jumps[target] = False
        return self._jumps[target]

    def _switch(self, function: Function, address: int) -> tuple[int, list[int]]:
        """The table behind ``mov pc, rN``: the literal that names it lies in front of it or in a pool near."""
        word = address + 2 + (address + 2 & 2)
        if self.w(word) == word + 4:
            function.pools[word] = word + 4
            word += 4
        else:
            near = [value for value in function.pools.values() if value and address < value < address + 0x400 and value % 4 == 0]
            word = min(near) if near else word
        table, targets, stop = word, [], None
        while stop is None or word < stop:
            entry = self.w(word)
            if entry & 1 or not function.start <= entry < function.start + 0x8000:
                break
            if entry > table:
                stop = entry if stop is None else min(stop, entry)
            targets.append(entry)
            word += 4
        return table, targets

    def _walk_thumb(self, start: int) -> Function:
        out = Function(start)
        todo, seen, code, known = [start], set(), out.code, {}
        while todo:
            at = todo.pop()
            while at not in seen:
                if not CODE_LOW <= at < CODE_HIGH:
                    out.faults.append((at, "leaves the area"))
                    break
                if at != start and at in self.starts:
                    out.tails.append((at, at))
                    break
                seen.add(at)
                code.add(at)
                op = self.h(at)
                target = self.call_target(at)
                if target is not None:
                    code.add(at + 2)
                    if self._far_jump(start, target):
                        out.far.append((at, target))
                        at = target
                        continue
                    out.calls.append((at, target))
                    at += 4
                    continue
                if op & 0xF800 == 0x4800:
                    pool = (at + 4 & ~3) + (op & 0xFF) * 4
                    out.pools[pool] = known[op >> 8 & 7] = value = self.w(pool)
                    if value == pool + 4 and not start <= self.w(value) < start + 0x8000:  # a landing pad of the C++ runtime
                        todo.append(value)
                elif op & 0xF800 == 0xA000:
                    known[op >> 8 & 7] = (at + 4 & ~3) + (op & 0xFF) * 4
                elif op & 0xF000 == 0xD000:
                    condition = op >> 8 & 15
                    if condition == 15:
                        out.swi.append((at, op & 0xFF))
                    elif condition == 14:
                        out.faults.append((at, "undefined"))
                        break
                    else:
                        offset = op & 0xFF
                        todo.append(at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset))
                elif op & 0xF800 == 0xE000:
                    offset = op & 0x7FF
                    target = at + 4 + 2 * (offset - 0x800 if offset & 0x400 else offset)
                    if target in self.starts and target != start:
                        out.tails.append((at, target))
                        break
                    at = target
                    continue
                elif op & 0xFF00 == 0xBD00:
                    break
                elif op & 0xFF87 == 0x4700:
                    register = op >> 3 & 15
                    value = known.get(register)
                    before = self.h(at - 2) if at > start else 0
                    if register < 8 and (before & 0xF800 in (0xA000, 0x4800)) and before >> 8 & 7 == register and value is not None:
                        value = next((rom + (value & ~1) - ram | value & 1 for ram, rom, size, _ in RAM_COPIES if ram <= value < ram + size), value)
                        if value & 1:
                            out.tails.append((at, value & ~1))
                        else:
                            self._walk_arm(value, out, todo)
                    else:
                        out.indirect.append((at, register))
                    break
                elif op & 0xFF87 == 0x4687:
                    if op == 0x46F7:  # mov pc, lr
                        break
                    register, before = op >> 3 & 15, self.h(at - 2)
                    if before & 0xF800 == 0x4800 and before >> 8 & 7 == register and known[register] % 4 == 0:  # a long branch
                        todo.append(known[register])
                        break
                    table, targets = self._switch(out, at)
                    if targets:
                        out.tables[table] = targets
                        todo.extend(targets)
                    else:
                        out.indirect.append((at, register))
                    break
                elif op & 0xF800 == 0xE800 or op & 0xF800 == 0xF800 or op & 0xF000 == 0xB000 and op & 0x0F00 not in (0, 0x400, 0x500, 0xC00, 0xD00):
                    out.faults.append((at, "undefined %04X" % op))
                    break
                at += 2
        out.order = sorted(seen)
        return out

    def _walk_arm(self, start: int, out: Function, back: list[int]) -> None:
        """ARM code of one block; a branch exchange to an odd address goes back into ``back``."""
        todo, seen, known = [start], set(), {}
        while todo:
            at = todo.pop()
            while at not in seen and CODE_LOW <= at < CODE_HIGH:
                if self.w(at) >> 28 == 15:
                    out.faults.append((at, "undefined ARM %08X" % self.w(at)))
                    break
                seen.add(at)
                out.code.update((at, at + 2))
                op, always = self.w(at), self.w(at) >> 28 == 14
                if op & 0x0E000000 == 0x0A000000:
                    offset = op & 0xFFFFFF
                    target = at + 8 + 4 * (offset - 0x1000000 if offset & 0x800000 else offset)
                    if op & 0x01000000:
                        out.calls.append((at, target))
                    else:
                        todo.append(target)
                        if always:
                            break
                elif op & 0x0FFFFFF0 == 0x012FFF10:
                    value = known.get(op & 15)
                    if op & 15 != 14 and value is not None and value & 1 and CODE_LOW <= value < CODE_HIGH:
                        if self.w(at - 4) == 0xE1A0E00F:  # mov lr, pc: a call
                            out.calls.append((at, value & ~1))
                        else:
                            back.append(value & ~1)
                            if always:
                                break
                    else:
                        out.indirect.append((at, op & 15))
                        if always and self.w(at - 4) != 0xE1A0E00F:
                            break
                elif op & 0x0E108000 == 0x08108000 and always:  # ldm with pc
                    break
                if op & 0x0F7F0000 == 0x051F0000:  # ldr rD, [pc, #n]
                    offset = op & 0xFFF
                    pool = at + 8 + (offset if op & 0x00800000 else -offset)
                    out.pools[pool] = known[op >> 12 & 15] = self.w(pool)
                elif op & 0x0FFF0000 == 0x028F0000:  # add rD, pc, #n
                    shift = (op >> 8 & 15) * 2
                    value = op & 0xFF
                    known[op >> 12 & 15] = at + 8 + ((value >> shift | value << 32 - shift) & 0xFFFFFFFF if shift else value)
                at += 4

    # ---- the map --------------------------------------------------------------------------------------------
    def _add(self, address: int, why: str) -> None:
        address &= ~1
        if CODE_LOW <= address < CODE_HIGH and address not in self.starts:
            self.starts.add(address)
            self.why[address] = why
            self._pending.append(address)

    def _drain(self) -> None:
        while self._pending:
            start = self._pending.pop()
            if start in ARM_ROOTS:
                out = Function(start, arm=True)
                self._walk_arm(start, out, [])
                out.order = sorted(address for address in out.code if address % 4 == 0)
            else:
                out = self._walk_thumb(start)
            self.functions[start] = out
            for site, target in out.calls:
                self._add(target, "called at %08X" % site)
            for site, target in out.tails:
                self._add(target, "branch at %08X" % site)
            for pool, value in out.pools.items():
                if value & 1 and CODE_LOW <= value < CODE_HIGH and self._plausible(value & ~1):
                    self._add(value, "literal %08X" % pool)

    def _plausible(self, address: int) -> bool:
        """A code pointer: it names the first instruction of something, not a number that looks like an address."""
        return self.h(address) & 0xFF00 == 0xB500 or address in self.starts or address % 4 == 0

    def _settle(self) -> None:
        """Walk again every function that runs over a start found after it was walked."""
        while True:
            self._drain()
            again = [start for start, item in self.functions.items() if not item.arm and any(at != start and at in self.starts for at in item.order)]
            if not again:
                return
            for start in again:
                self.functions[start] = self._walk_thumb(start)

    def _build(self) -> None:
        self._pending: list[int] = []
        for root in ARM_ROOTS:
            self._add(root, "hardware")
        words = struct.unpack("<%dI" % (len(self.rom) - (CODE_HIGH - BASE) >> 2), self.rom[CODE_HIGH - BASE:len(self.rom) & ~3])
        self.data_pointers = [(CODE_HIGH + index * 4, word & ~1) for index, word in enumerate(words)
                              if word & 1 and CODE_LOW <= word < CODE_HIGH]
        sure = [(at, target) for at, target in self.data_pointers if self.h(target) & 0xFF00 == 0xB500]
        for at, target in sure:
            self._add(target, "word %08X" % at)
        self._settle()
        # data words that name a leaf (no push): only in one row with a word that is a sure code address
        targets, places = dict(self.data_pointers), {at for at, _ in sure}
        beside = [at + step for at in places for step in (-4, 4)]
        while beside:
            at = beside.pop()
            if at not in places and targets.get(at, 1) % 4 == 0:
                places.add(at)
                beside += (at - 4, at + 4)
                self._add(targets[at], "word %08X" % at)
        self._settle()
        while self._fill_gaps():
            self._settle()
        self.owner: dict[int, int] = {}
        for start in sorted(self.functions):
            for at in self.functions[start].code:
                self.owner.setdefault(at, start)

    def kinds(self) -> dict[int, str]:
        """The class of every halfword that belongs to a function."""
        out: dict[int, str] = {}
        for item in self.functions.values():
            for at in item.code:
                out[at] = "code"
            for at in item.dead:
                out.setdefault(at, "dead code")
        for item in self.functions.values():
            for pool in item.pools:
                for at in (pool, pool + 2):
                    out.setdefault(at, "literal pool")
            for table, targets in item.tables.items():
                for at in range(table, table + 4 * len(targets), 2):
                    out.setdefault(at, "switch table")
        return out

    def gaps(self) -> list[tuple[int, int]]:
        kinds, out, at = self.kinds(), [], CODE_LOW
        while at < CODE_HIGH:
            end = at
            while end < CODE_HIGH and end not in kinds:
                end += 2
            if end > at:
                out.append((at, end))
            at = end + 2
        return out

    def _fill_gaps(self) -> bool:
        """Code nothing refers to: whole functions, and blocks inside a function behind an unconditional branch."""
        found = False
        order = sorted(self.functions)
        covered = {at for item in self.functions.values() for at in item.code}
        for low, high in self.gaps():
            at = low
            while at < high and self.h(at) in (0, 0x46C0):
                at += 2
            if at >= high:
                continue
            if self.h(at) & 0xFF00 == 0xB500:
                self._add(at, "nothing refers to it")
                found = True
                continue
            before = order[bisect.bisect_right(order, at) - 1]
            block = self._walk_thumb(at)
            inside = [x for x in block.code if low <= x < high]
            touches = any(self.functions[before].start <= x < at and x in covered or x >= high and x in self.functions[before].code for x in block.code)
            if inside and not block.faults and (touches or at == low and at % 4):
                self.functions[before].dead.update(inside)
                found = True
            elif not block.faults and at % 4 == 0:
                self._add(at, "nothing refers to it")
                found = True
        return found


# ---- what a function does ---------------------------------------------------------------------------------------
# A value is a set of atoms:
#   ("c", n) a number; ("g", base) an address behind base, distance unknown; ("a", i, d) argument i + d; ("s", d) the
#   stack, d from the entry's sp; ("m", cell, d) the word stored at cell + d; ("t", base, d) a word of the table at base
#   + d; ("d", i, e, d) the word at argument i + e, + d; ("?",) anything.  A distance of None is unknown.
ANY = frozenset({("?",)})
DMA_TARGETS = (0x040000B4, 0x040000C0, 0x040000CC, 0x040000D8)
BIOS_COPY = 0x080CAF14  # swi 0x0B: r0 source, r1 target
RESULTS = {0x080CBC5C: 0x02023A28}  # the exception context: 0x080CBC98 through the pointer 0x084C613C
NOTHING: frozenset = frozenset()
MANY = 8


def _address_like(number: int) -> bool:
    return 0x02000000 <= number < 0x08800000 or 0x0E000000 <= number < 0x0E010000


def _signed(number: int) -> int:
    return number - 0x100000000 if number & 0x80000000 else number


def _shift(distance, by):
    return None if distance is None or by is None else distance + by


def _moved(atom, by):
    """The atom plus a number; by None is an unknown one."""
    kind = atom[0]
    if kind == "c":
        if by is None:
            return ("g", atom[1]) if _address_like(atom[1]) else ("?",)
        return ("c", atom[1] + by & 0xFFFFFFFF)
    if kind in "?g":
        return atom
    return atom[:-1] + (_shift(atom[-1], by),)


def _join(first, second):
    if first == second:
        return first
    out = first | second
    return out if len(out) <= MANY else _widen(out)


def _widen(out):
    """The same objects, distances unknown."""
    kept, near = set(), {}
    for atom in out:
        if atom[0] == "c" and _address_like(atom[1]):
            near[atom[1] >> 10] = min(atom[1], near.get(atom[1] >> 10, atom[1]))
        elif atom[0] in "asmtd":
            kept.add(atom[:-1] + (None,))
        elif atom[0] == "g":
            kept.add(atom)
        else:
            kept.add(("?",))
    kept |= {("g", base) for base in near.values()}
    return frozenset(kept) if len(kept) <= 2 * MANY else ANY


def _plus(first, second):
    out = set()
    for one in first:
        for two in second:
            for x, y in ((one, two), (two, one)):
                if x[0] == "c" and not _address_like(x[1]):
                    out.add(_moved(y, _signed(x[1])))
                    break
            else:
                strong = [atom for atom in (one, two) if atom[0] == "g" or atom[0] == "c"]
                if strong:  # a known address and an index
                    out.update(("g", atom[1]) for atom in strong)
                else:
                    pointers = [atom for atom in (one, two) if atom[0] != "?"]
                    out.update(_moved(atom, None) for atom in pointers)
                    if not pointers:
                        out.add(("?",))
    return _join(frozenset(out), NOTHING) if len(out) <= MANY else _join(frozenset(list(out)[:1]), frozenset(out))


def _minus(first, second):
    out = set()
    for one in first:
        for two in second:
            if two[0] == "c" and not (_address_like(two[1]) and one[0] != "c"):
                out.add(_moved(one, -_signed(two[1])))
            elif one[0] == "?":
                out.add(one)
            else:
                out.add(("?",) if two[0] == one[0] != "a" else _moved(one, None))
    return frozenset(out) if len(out) <= MANY else ANY


def _sure(address):
    """Where an address is known on one way and unknown on another, the known one counts."""
    if len(address) > 1:
        return frozenset(atom for atom in address if atom[0] not in "c?" or atom[0] == "c" and _address_like(atom[1])) or address
    return address


def _spill(stack, low):
    """A write somewhere into the frame from low on: numbers there are no longer known; pointers are taken to survive."""
    for key, held in stack.items():
        if key >= low and all(atom[0] in "c?" for atom in held[0]):
            stack[key] = (ANY, 0) if not any(atom[0] == "c" and _address_like(atom[1]) for atom in held[0]) else held


def _numbers(first, second, work):
    if len(first) == 1 and len(second) == 1:
        (one,), (two,) = first, second
        if one[0] == "c" and two[0] == "c":
            return frozenset({("c", work(one[1], two[1]) & 0xFFFFFFFF)})
    return ANY


@dataclass
class Effect:
    """What one function does itself; atoms with arguments are left for its callers."""
    writes: set = field(default_factory=set)      # (atom, site)
    reads: set = field(default_factory=set)
    kept: set = field(default_factory=set)        # (address atom, value atom): pointers it stores
    through: set = field(default_factory=set)     # (atom, site) of calls through a pointer
    calls: set = field(default_factory=set)       # functions it calls, called pointers included
    lends: set = field(default_factory=set)       # (function it calls, atom that this one writes, the place it gets for it)
    given: dict = field(default_factory=dict)     # (site, function called there) -> the atoms of its first ten arguments
    result: frozenset = NOTHING
    returns: bool = False                         # the epilogue hands a value to the caller


class Effects:
    """The same for all functions, callees first."""

    def __init__(self, code: CodeMap):
        self.map, self.rom = code, code.rom
        self.of: dict[int, Effect] = {}
        self._run()
        self._pointers()

    # ---- order ----------------------------------------------------------------------------------------------
    def _components(self) -> list[list[int]]:
        """Tarjan without recursion: callees come first."""
        functions, index, low, out, stack, on, count = self.map.functions, {}, {}, [], [], set(), 0
        near = {start: [target for _, target in item.calls + item.tails if target in functions and target != start] for start, item in functions.items()}
        for root in functions:
            if root in index:
                continue
            work = [(root, iter(near[root]))]
            index[root] = low[root] = count
            count += 1
            stack.append(root)
            on.add(root)
            while work:
                node, rest = work[-1]
                for target in rest:
                    if target not in index:
                        index[target] = low[target] = count
                        count += 1
                        stack.append(target)
                        on.add(target)
                        work.append((target, iter(near[target])))
                        break
                    if target in on:
                        low[node] = min(low[node], index[target])
                else:
                    work.pop()
                    if work:
                        low[work[-1][0]] = min(low[work[-1][0]], low[node])
                    if low[node] == index[node]:
                        group = []
                        while True:
                            item = stack.pop()
                            on.discard(item)
                            group.append(item)
                            if item == node:
                                break
                        out.append(group)
        return out

    def _run(self) -> None:
        for group in self._components():
            for start in group:
                self.of[start] = Effect()
            for _round in range(6 if len(group) > 1 else 1):
                before = [self._outside(self.of[start]) for start in group]
                for start in group:
                    self.of[start] = self._function(self.map.functions[start])
                    if start in RESULTS:
                        self.of[start].result = frozenset({("c", RESULTS[start])})
                if before == [self._outside(self.of[start]) for start in group]:
                    break

    @staticmethod
    def _outside(effect: Effect):
        """What callers use."""
        return (effect.result, frozenset(atom for atom, _ in effect.writes if atom[0] in "ad"), frozenset(atom for atom, _ in effect.reads if atom[0] in "ad"),
                frozenset(pair for pair in effect.kept if pair[0][0] in "ad"), frozenset(atom for atom, _ in effect.through if atom[0] in "ad"))

    # ---- one function ---------------------------------------------------------------------------------------
    def _load(self, stack, address, size, sign=False):
        out = set()
        for atom in address:
            kind = atom[0]
            if kind == "c":
                at = atom[1]
                if 0x08000000 <= at < 0x08000000 + len(self.rom) - 4:
                    out.add(("c", int.from_bytes(self.rom[at - BASE:at - BASE + size], "little", signed=sign) & 0xFFFFFFFF))
                else:
                    out.add(("m", at, 0) if size == 4 and _address_like(at) else ("?",))
            elif size != 4 and kind != "s":
                out.add(("?",))
            elif kind == "g":
                out.add(("t", atom[1], 0))
            elif kind == "a":
                out.add(("d", atom[1], atom[2], 0))
            elif kind == "s" and atom[1] is not None:
                held = stack.get(atom[1])
                if held is not None and held[1] == size:
                    out |= held[0]
                elif held is None and atom[1] >= 0 and atom[1] % 4 == 0 and size == 4:
                    out.add(("a", 4 + atom[1] // 4, 0))
                else:
                    out.add(("?",))
            elif kind == "s" and size == 4:  # an array of the frame
                held = {value for values, width in stack.values() if width == 4 for value in values if value[0] in "gmtad" or value[0] == "c" and _address_like(value[1])}
                out |= held or {("?",)}
            else:
                out.add(("?",))
        return frozenset(out) if len(out) <= 4 * MANY else ANY

    def _given(self, atom, arguments, stack, place=False):
        """An atom of a callee in the words of its caller; as a place, a null pointer names nothing."""
        kind = atom[0]
        if kind in "ad":
            values = arguments(atom[1])
            if place or kind == "d":
                values = [value for value in values if value[0] != "c" or _address_like(value[1])]
        if kind == "a":
            return frozenset(_moved(value, atom[2]) for value in values)
        if kind == "d":
            place = frozenset(_moved(value, atom[2]) for value in values)
            return frozenset(_moved(value, atom[3]) for value in self._load(stack, place, 4))
        return frozenset({atom}) if kind != "s" else ANY

    def _function(self, item: Function) -> Effect:
        effect = Effect()
        if item.arm or item.start in ARM_ROOTS:
            effect.calls = {target for _, target in item.calls + item.tails}
            return effect
        half, start = self.map.h, item.start
        far = dict(item.far)
        if start == BIOS_COPY:
            effect.reads, effect.writes = {(("a", 0, None), start)}, {(("a", 1, None), start)}
            return effect
        leaders = {start}
        order = item.order
        for at in order:
            op = half(at)
            if at in far:
                leaders.add(far[at])
            elif op & 0xF000 == 0xD000 and op & 0x0F00 < 0x0E00:
                offset = op & 0xFF
                leaders.add(at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset))
                leaders.add(at + 2)
            elif op & 0xF800 == 0xE000:
                offset = op & 0x7FF
                leaders.add(at + 4 + 2 * (offset - 0x800 if offset & 0x400 else offset))
        for targets in item.tables.values():
            leaders.update(targets)
        first = [frozenset({("a", i, 0)}) for i in range(4)] + [ANY] * 9 + [frozenset({("s", 0)}), ANY, ANY]
        entry = {start: (first, {})}
        todo, visits = [start], {}
        while todo:
            at = todo.pop()
            visits[at] = visits.get(at, 0) + 1
            for target, regs, stack in self._block(item, at, entry[at], leaders, far, None):
                if target not in item.code:
                    continue
                old = entry.get(target)
                if old is None:
                    entry[target] = (regs, stack)
                    todo.append(target)
                    continue
                joined = [_join(x, y) for x, y in zip(old[0], regs)]
                merged = {}
                for key, held in old[1].items():
                    other = stack.get(key)
                    if other is not None:
                        merged[key] = held if held == other else (_join(held[0], other[0]), held[1]) if held[1] == other[1] else (ANY, 0)
                if visits.get(target, 0) > 6:
                    joined = [x if x == y else _join(x, _widen(y)) for x, y in zip(old[0], joined)]
                    merged = {key: held if held == old[1][key] else (_join(old[1][key][0], _widen(held[0])), held[1]) for key, held in merged.items()}
                if visits.get(target, 0) > 40:
                    joined = [x if x == y else ANY for x, y in zip(old[0], joined)]
                    merged = {key: held if held == old[1][key] else (ANY, held[1]) for key, held in merged.items()}
                if joined != old[0] or merged != old[1]:
                    entry[target] = (joined, merged)
                    if target not in todo:
                        todo.append(target)
        for at in sorted(entry):
            for _ in self._block(item, at, entry[at], leaders, far, effect):
                pass
        effect.calls.update(target for _, target in item.tails)
        return effect

    def _block(self, item, at, state, leaders, far, effect):
        """Run from a leader to the next branch; yields (target, registers, stack) of every way out."""
        regs, stack = list(state[0]), dict(state[1])
        half, begin = self.map.h, at

        def note(kept, address, site):
            if effect is not None:
                kept.update((atom, site) for atom in _sure(address))

        def store(address, value, size, site):
            if effect is not None:
                effect.writes.update((atom, site) for atom in _sure(address))
                if size == 4:
                    if any(place[0] == "c" and place[1] in DMA_TARGETS for place in address):
                        effect.writes.update((atom, site) for atom in _sure(value))
                    if any(place[0] == "c" and place[1] + 4 in DMA_TARGETS for place in address):
                        effect.reads.update((atom, site) for atom in _sure(value))
                    for place in address:
                        if place[0] in "cgamd":
                            effect.kept.update((place, atom) for atom in value if atom[0] in "gmtad" or atom[0] == "c" and _address_like(atom[1]))
            for atom in sorted(address, key=repr):  # the order decides what stays known in the frame
                if atom[0] == "s":
                    if atom[1] is None:
                        _spill(stack, min(stack, default=0))
                    else:
                        stack[atom[1]] = (value if len(address) == 1 else ANY, size)

        while True:
            if at != begin and at in leaders or at not in item.code:
                yield at, regs, stack
                return
            op = half(at)
            top = op >> 12
            if at in far:
                yield far[at], regs, stack
                return
            if top == 15:
                target = self.map.call_target(at)
                self._call(item, at, target, regs, stack, effect)
                at += 4
                continue
            if top < 2:  # shifts, add and sub of registers and small numbers
                d, s = op & 7, op >> 3 & 7
                kind = op >> 11 & 3
                if kind == 3:
                    other = frozenset({("c", op >> 6 & 7)}) if op & 0x400 else regs[op >> 6 & 7]
                    regs[d] = _minus(regs[s], other) if op & 0x200 else _plus(regs[s], other)
                else:
                    n = op >> 6 & 31
                    if kind == 0 and n == 0:
                        regs[d] = regs[s]
                    else:
                        regs[d] = _numbers(regs[s], frozenset({("c", n)}), (lambda x, y: x << y) if kind == 0 else (lambda x, y: x >> (y or 32)) if kind == 1 else (lambda x, y: _signed(x) >> (y or 32)))
            elif top < 4:
                d, number = op >> 8 & 7, frozenset({("c", op & 0xFF)})
                kind = op >> 11 & 3
                if kind == 0:
                    regs[d] = number
                elif kind == 2:
                    regs[d] = _plus(regs[d], number)
                elif kind == 3:
                    regs[d] = _minus(regs[d], number)
            elif top == 4:
                if op & 0xFC00 == 0x4000:
                    d, s, kind = op & 7, op >> 3 & 7, op >> 6 & 15
                    if kind == 0:
                        value = _numbers(regs[d], regs[s], lambda x, y: x & y)
                        if value is ANY:  # an address rounded down keeps its object
                            value = frozenset(_moved(atom, None) for side, other in ((regs[d], regs[s]), (regs[s], regs[d])) for atom in side
                                              if atom[0] in "gasmtd" and all(x[0] == "c" and x[1] >= 0xFFFFF000 for x in other)) or ANY
                        regs[d] = value
                    elif kind in (8, 10, 11):
                        pass
                    elif kind == 9:
                        regs[d] = _numbers(regs[s], regs[s], lambda x, y: -x)
                    elif kind == 12:
                        regs[d] = _numbers(regs[d], regs[s], lambda x, y: x | y)
                    elif kind == 13:
                        regs[d] = _numbers(regs[d], regs[s], lambda x, y: x * y)
                    elif kind == 14:
                        regs[d] = _numbers(regs[d], regs[s], lambda x, y: x & ~y)
                    elif kind == 15:
                        regs[d] = _numbers(regs[s], regs[s], lambda x, y: ~x)
                    elif kind == 2:
                        regs[d] = _numbers(regs[d], regs[s], lambda x, y: x << (y & 63))
                    elif kind == 3:
                        regs[d] = _numbers(regs[d], regs[s], lambda x, y: x >> (y & 63))
                    else:
                        regs[d] = ANY
                elif op & 0xFC00 == 0x4400:
                    d, s, kind = op & 7 | op >> 4 & 8, op >> 3 & 15, op >> 8 & 3
                    if kind == 3 or kind == 2 and d == 15:
                        if effect is not None and (kind == 3 or s == 14):  # pop {r0}; bx r0 returns nothing
                            effect.result = _join(effect.result, regs[0])
                            effect.returns = effect.returns or s != 0
                        elif kind == 2 and s != 14:
                            for table, targets in item.tables.items():
                                if at < table <= at + 0x400 and not any(at < other < table for other in item.tables):
                                    for target in set(targets):
                                        yield target, regs, stack
                        return
                    if kind == 0:
                        regs[d] = _plus(regs[d], regs[s])
                    elif kind == 2:
                        regs[d] = regs[s]
                else:
                    regs[op >> 8 & 7] = frozenset({("c", self.map.w((at + 4 & ~3) + (op & 0xFF) * 4))})
            elif top == 5:
                address = _plus(regs[op >> 3 & 7], regs[op >> 6 & 7])
                kind, d = op >> 9 & 7, op & 7
                size = (4, 2, 1, 1, 4, 2, 1, 2)[kind]
                if kind < 3:
                    store(address, regs[d], size, at)
                else:
                    note(effect.reads if effect else None, address, at)
                    regs[d] = self._load(stack, address, size, kind in (3, 7))
            elif top in (6, 7, 8):
                size = 4 if top == 6 else 1 if top == 7 else 2
                by = frozenset({("c", (op >> 6 & 31) * size)})
                address, d = _plus(regs[op >> 3 & 7], by), op & 7
                if op & 0x800:
                    note(effect.reads if effect else None, address, at)
                    regs[d] = self._load(stack, address, size)
                else:
                    store(address, regs[d], size, at)
            elif top == 9:
                address, d = _plus(regs[13], frozenset({("c", (op & 0xFF) * 4)})), op >> 8 & 7
                if op & 0x800:
                    regs[d] = self._load(stack, address, 4)
                else:
                    store(address, regs[d], 4, at)
            elif top == 10:
                by = (op & 0xFF) * 4
                regs[op >> 8 & 7] = _plus(regs[13], frozenset({("c", by)})) if op & 0x800 else frozenset({("c", (at + 4 & ~3) + by)})
            elif top == 11:
                kind = op >> 8 & 15
                if kind == 0:
                    by = (op & 0x7F) * 4
                    regs[13] = _plus(regs[13], frozenset({("c", -by & 0xFFFFFFFF if op & 0x80 else by)}))
                else:
                    listed = [i for i in range(8) if op >> i & 1]
                    if kind in (4, 5):
                        listed += [14] if kind == 5 else []
                        regs[13] = _plus(regs[13], frozenset({("c", -4 * len(listed) & 0xFFFFFFFF)}))
                        for n, i in enumerate(listed):
                            store(_plus(regs[13], frozenset({("c", 4 * n)})), regs[i], 4, at)
                    elif kind in (12, 13):
                        for n, i in enumerate(listed):
                            regs[i] = self._load(stack, _plus(regs[13], frozenset({("c", 4 * n)})), 4)
                        regs[13] = _plus(regs[13], frozenset({("c", 4 * (len(listed) + kind - 12))}))
                        if kind == 13:
                            if effect is not None:
                                effect.result, effect.returns = _join(effect.result, regs[0]), True
                            return
            elif top == 12:
                b, listed = op >> 8 & 7, [i for i in range(8) if op >> i & 1]
                for n, i in enumerate(listed):
                    address = _plus(regs[b], frozenset({("c", 4 * n)}))
                    if op & 0x800:
                        note(effect.reads if effect else None, address, at)
                        if i != b:
                            regs[i] = self._load(stack, address, 4)
                    else:
                        store(address, regs[i], 4, at)
                regs[b] = _plus(regs[b], frozenset({("c", 4 * len(listed))}))
            elif top == 13:
                condition = op >> 8 & 15
                if condition == 15:
                    regs[0] = regs[1] = regs[2] = regs[3] = ANY
                else:
                    offset = op & 0xFF
                    yield at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset), list(regs), dict(stack)
                    yield at + 2, regs, stack
                    return
            elif top == 14:
                offset = op & 0x7FF
                yield at + 4 + 2 * (offset - 0x800 if offset & 0x400 else offset), regs, stack
                return
            at += 2

    def _call(self, item, site, target, regs, stack, effect):
        sp = regs[13]

        def arguments(i):
            if i < 4:
                return regs[i]
            return self._load(stack, frozenset(_moved(atom, 4 * (i - 4)) for atom in sp), 4)

        targets = [target]
        if 0x080CBB30 <= target <= 0x080CBB68:  # bx rN: a call through a pointer
            pointer = regs[(target - 0x080CBB30) // 4]
            targets = [atom[1] & ~1 for atom in pointer if atom[0] == "c" and atom[1] & 1 and atom[1] & ~1 in self.map.functions]
            if effect is not None:
                effect.through.update((atom, site) for atom in pointer if atom[0] != "c")
        result = NOTHING if targets else ANY
        for callee in targets:
            if effect is not None:
                effect.calls.add(callee)
                handed = effect.given.setdefault((site, callee), {})
                for i in range(10):
                    handed[i] = handed.get(i, NOTHING) | arguments(i)
            known = self.of.get(callee)
            if known is None or callee not in self.map.functions:
                result = ANY
                continue
            for atom in sorted({atom for atom, _ in known.writes}, key=repr):
                if atom[0] in "ad":
                    places = _sure(self._given(atom, arguments, stack, True))
                    if effect is not None:
                        effect.writes.update((place, site) for place in places)
                        effect.lends.update((callee, atom, place) for place in places)
                    for place in sorted(places, key=repr):
                        if place[0] == "s":
                            if place[1] is None:
                                low = [value[1] for i in range(4) for value in regs[i] if value[0] == "s" and value[1] is not None]
                                if low:
                                    _spill(stack, min(low))
                            else:
                                stack[place[1]] = (ANY, 0)
            if effect is not None:
                for atom, _ in known.reads:
                    if atom[0] in "ad":
                        effect.reads.update((place, site) for place in _sure(self._given(atom, arguments, stack, True)))
                for place, value in known.kept:
                    if place[0] in "ad" or value[0] in "ad":
                        for where in self._given(place, arguments, stack, True):
                            if where[0] in "cgamd":
                                effect.kept.update((where, what) for what in self._given(value, arguments, stack) if what[0] in "gmtad" or what[0] == "c" and _address_like(what[1]))
                for atom, _ in known.through:
                    if atom[0] in "ad":
                        for pointer in self._given(atom, arguments, stack):
                            if pointer[0] == "c" and pointer[1] & 1 and pointer[1] & ~1 in self.map.functions:
                                effect.calls.add(pointer[1] & ~1)
                            elif pointer[0] != "c":
                                effect.through.add((pointer, site))
            given = set()
            for atom in known.result:
                given |= self._given(atom, arguments, stack)
            result = _join(result, frozenset(given)) if given else _join(result, ANY)
        regs[0] = result if result else ANY
        regs[1] = regs[2] = regs[3] = regs[12] = ANY

    # ---- pointers in memory ---------------------------------------------------------------------------------
    def _pointers(self, live=None) -> None:
        """What the pointer cells hold: every address that a function, or one of the live functions, stores there."""
        self.cells: dict[int, set] = {}
        for start, effect in self.of.items():
            for place, value in effect.kept if live is None or start in live else ():
                if place[0] in "cg" and value[0] in "cgmt":
                    self.cells.setdefault(place[1], set()).add(value)

    def table(self, base: int) -> list[int]:
        """The pointers of a ROM table: words from base on as long as they are addresses."""
        out, at = [], base & ~3
        while at - BASE + 4 <= len(self.rom) and len(out) < 512:
            word = self.map.w(at)
            if not (_address_like(word) or word == 0):
                break
            out.append(word)
            at += 4
        return out

    def places(self, atom, seen=()) -> set:
        """An atom as addresses: {("c", address) | ("g", base) | ("?",)}."""
        kind = atom[0]
        if kind in "cg?":
            return {atom}
        if kind in "mt" and atom[1] not in seen and len(seen) < 4:
            if 0x08000000 <= atom[1] < 0x08800000:
                held = {("c", word) for word in self.table(atom[1]) if word}
            else:
                held = self.cells.get(atom[1], set())
            out = set()
            for value in held:
                for place in self.places(value, seen + (atom[1],)):
                    out.add(_moved(place, atom[2]))
            return out or {("?",)}
        return {("?",)}


def load(path=None) -> CodeMap | None:
    """The code of the local ROM; None when no place was given and there is none beside the repository."""
    rom = load_gba_rom_bytes(path)
    if rom is None and path is not None:
        raise gba_local_files.rom_missing(path)
    return CodeMap(rom) if rom is not None else None


# ---- what the program does with it ------------------------------------------------------------------------------
# The sixteen saved sections (0x08075214) and the seed of the random generator.
STATE = ((0x0201345C, 0xA4), (0x02018588, 0xF74), (0x020194FC, 0x578), (0x02013A88, 0x1F40), (0x020159C8, 0x2BC0), (0x02013500, 0x588),
         (0x02019A74, 0xF30), (0x0201A9A4, 0x10CC), (0x0201BA70, 0x97), (0x0201BB07, 0x10), (0x0201BB17, 0x8), (0x0200F3EC, 0x64),
         (0x0200F450, 0x1F8), (0x0200F648, 0xDC), (0x0200F724, 0x7), (0x0200F72B, 0x1), (0x020111BC, 0x4))
GENERATOR = (0x08071498, 0x08071500)
KEY_POLL = 0x0807F5F0
# Ranges of code that is not the game's own. From 0x080D0548 on lie the inline functions of the game that the compiler has put behind its
# library, and between them the type functions that only the tables 0x084C6880..0x084C69C0 of the C++ runtime name.
RANGES = ((0x080000C0, 0x08000A60, "hardware"), (0x080C8D60, 0x080CAF14, "hardware"), (0x080CAF14, 0x080CAF20, "hardware"),
          (0x080CAF20, 0x080CBB18, "hardware"), (0x080CBB18, 0x080D0548, "library"), (0x080D1434, 0x080D1460, "library"),
          (0x080D1494, 0x080D14C8, "library"), (0x080D1884, 0x080D1AEC, "library"))


def range_of(start: int) -> str | None:
    return next((name for low, high, name in RANGES if low <= start < high), None)


def _ram(address: int) -> bool:
    return 0x02000000 <= address < 0x02040000 or 0x03000000 <= address < 0x03008000


def in_state(address: int) -> bool:
    return any(low <= address < low + size for low, size in STATE)


class Program:
    """The functions as one graph: who is reachable, who reaches the state, who only shows something."""

    def __init__(self, code: CodeMap, effects: Effects):
        self.map, self.effects = code, effects
        starts = code.functions
        self.wants: dict[int, bool] = {}
        self._graph()
        self.live = self._live()
        while True:  # what only dead code stores in a pointer cell is never called through it
            before = self.live
            effects._pointers(before)
            self._graph()
            self.live = self._live()
            if self.live == before:
                break
        self.callers: dict[int, set] = {start: set() for start in starts}
        for start in self.live:
            for target in self.calls[start]:
                self.callers[target].add(start)
        self.lent = self._lent()
        self.writers = {start for start in starts if any(in_state(cell) for cell in self.writes[start])}
        self.reach = self.above(self.writers)
        self.draws = self.above(set(GENERATOR))

    def _graph(self) -> None:
        """Who calls whom, and what everyone reads and writes, with the pointers that are known now."""
        starts, effects = self.map.functions, self.effects
        self.calls: dict[int, set] = {}
        self.pointed: dict[int, set] = {}  # calls through tables and pointer cells
        for start, effect in effects.of.items():
            found = set()
            for atom, _ in effect.through:
                for place in effects.places(atom) if atom[0] in "mt" else ():
                    if place[0] == "c" and place[1] & 1 and place[1] & ~1 in starts:
                        found.add(place[1] & ~1)
            self.pointed[start] = found
            self.calls[start] = {target for target in effect.calls if target in starts} | found
        self.writes = {start: self._cells(effect.writes) for start, effect in effects.of.items()}
        self.reads = {start: self._cells(effect.reads) for start, effect in effects.of.items()}

    def _cells(self, kept) -> set:
        """The addresses of a set of atoms; -1 stands for one that the analysis does not know."""
        out = set()
        for atom, _ in kept:
            for place in self.effects.places(atom) if atom[0] in "mtcg?" else ():
                out.add(place[1] if place[0] in "cg" else -1)
        return out

    def _lent(self) -> dict[int, set]:
        """What a live function writes at addresses that live callers hand over, over any number of calls; -1 as in ``_cells``."""
        given = self.given = {}  # (function, atom of its arguments) -> cells
        pairs = [((callee, atom), start, place) for start in self.live for callee, atom, place in self.effects.of[start].lends if callee in self.live]
        for own, _, place in pairs:
            given.setdefault(own, set()).update(self._cells({(place, 0)}) if place[0] not in "ads" else ())
        size = -1
        while size != (size := sum(map(len, given.values()))):
            for own, start, place in pairs:
                given[own] |= given.get((start, place), set())
        out: dict[int, set] = {start: set() for start in self.map.functions}
        for (start, _), cells in given.items():
            out[start] |= cells
        return out

    def _live(self) -> set:
        """Everything the entry reaches: calls, code addresses in literal pools, pointer tables that live code names."""
        code = self.map
        runs = []  # neighbouring code pointers in data, with the gaps of record tables
        for at in sorted(at for at, to in code.data_pointers if to in code.functions and not code.why[to].startswith("nothing")):
            if runs and at - runs[-1][-1] <= 0x40:
                runs[-1].append(at)
            else:
                runs.append([at])
        self.runs = runs
        owner = {at: run[0] for run in runs for at in run}
        named = {run[0]: False for run in runs}
        inside = {run[0]: run for run in runs}
        words = {}  # data words that point to a run
        low = [run[0] for run in runs]

        def run_of(address):
            i = bisect.bisect_right(low, address + 0x3F) - 1
            if i >= 0 and runs[i][0] - 0x40 <= address <= runs[i][-1]:
                return runs[i][0]
            return None

        names = sorted({word for item in code.functions.values() for word in item.pools.values() if CODE_HIGH <= word < BASE + len(code.rom)})
        belongs = {}  # a pointer belongs to the nearest address before it that some function names
        for at in owner:
            i = bisect.bisect_right(names, at) - 1
            belongs[at] = names[i] if i >= 0 else 0
        live, todo = set(), list(ARM_ROOTS)
        self.run_reader: dict[int, set] = {}
        seen_data = set()

        def touch(address, by):
            """A data address in live hands: the run there and, one step on, what its words point to."""
            found = run_of(address)
            if found is not None:
                self.run_reader.setdefault(found, set()).add(by)
                named[found] = True
                for at in inside[found]:
                    if belongs[at] <= address <= at:
                        todo.append(code.w(at) & ~1)
            if address in seen_data or not CODE_HIGH <= address < BASE + len(code.rom) - 4:
                return
            seen_data.add(address)
            if address % 4 == 0:
                for word in self.effects.table(address)[:64]:
                    if word >= CODE_HIGH and word < BASE + len(code.rom):
                        touch(word, by)

        while todo:
            start = todo.pop()
            if start in live or start not in code.functions:
                continue
            live.add(start)
            todo.extend(self.calls[start])
            item = code.functions[start]
            todo.extend(target for _, target in item.calls + item.tails)
            for word in item.pools.values():
                if word & 1 and word & ~1 in code.functions and code.why.get(word & ~1) != "nothing refers to it":
                    todo.append(word & ~1)
                if CODE_HIGH <= word < BASE + len(code.rom):
                    touch(word, start)
        self.owner_of_run, self.named_runs = owner, named
        return live

    def takes(self, caller: int, target: int) -> bool:
        """Whether the caller looks at r0 after a call of the target; calls through pointers count as if it did, and so do those of a
        function to which the caller hands the target."""
        item = self.map.functions[caller]
        if item.arm or target in self.pointed[caller] or target in self.calls[caller] and all(to != target for _, to in item.calls + item.tails):
            return True
        return any(self._reads_r0(item, site + 4) for site, to in item.calls if to == target) or any(to == target for _, to in item.tails)

    def _wants_r0(self, start: int) -> bool:
        """Whether a function reads its first argument before it writes r0."""
        if start not in self.wants:
            self.wants[start] = True  # the answer inside a circle of calls
            item = self.map.functions.get(start)
            self.wants[start] = item is None or item.arm or self._reads_r0(item, start)
        return self.wants[start]

    def _reads_r0(self, item, at: int) -> bool:
        """Thumb code from an address on: is r0 read, or handed back, on some way before it is written?"""
        calls, far = {}, dict(item.far)
        for site, to in item.calls:
            calls.setdefault(site, []).append(to)
        seen, todo = set(), [at]
        while todo:
            at = todo.pop()
            while at not in seen:
                seen.add(at)
                if at not in item.code:
                    return True  # out of the function
                h = self.map.h(at)
                top, low, second = h >> 11, h & 7, h >> 3 & 7
                wide, listed = h >> 8 & 7, h & 1
                reads = writes = False
                if top < 3:  # shifts by a number
                    reads, writes = second == 0, low == 0
                elif top == 3:  # add, sub of registers
                    reads, writes = second == 0 or not h & 0x400 and h >> 6 & 7 == 0, low == 0
                elif top < 8:  # mov, cmp, add, sub with a number
                    reads, writes = wide == 0 and top != 4, wide == 0 and top != 5
                elif h >> 10 == 0x10:
                    op = h >> 6 & 15
                    reads, writes = second == 0 or low == 0 and op not in (9, 15), low == 0 and op not in (8, 10, 11)
                elif h >> 10 == 0x11:
                    op, to, source = h >> 8 & 3, low | h >> 4 & 8, h >> 3 & 15
                    if op == 3:  # bx: back to the caller with r0 as it is
                        return True
                    reads, writes = source == 0 or to == 0 and op != 2, to == 0 and op != 1
                    if to == 15:
                        return True
                elif top == 9:
                    writes = wide == 0
                elif h >> 12 == 5:
                    store = h >> 9 & 7 < 3
                    reads, writes = second == 0 or h >> 6 & 7 == 0 or store and low == 0, not store and low == 0
                elif top < 18:
                    store = not h & 0x800
                    reads, writes = second == 0 or store and low == 0, not store and low == 0
                elif top < 20:
                    reads, writes = wide == 0 and not h & 0x800, wide == 0 and bool(h & 0x800)
                elif top < 22:
                    writes = wide == 0
                elif h >> 12 == 11:
                    if h & 0xFE00 == 0xB400:
                        reads = bool(listed)
                    elif h & 0xFE00 == 0xBC00:
                        writes = bool(listed)
                        if not writes and h & 0x100:
                            return True
                elif h >> 12 == 12:
                    reads, writes = wide == 0 or not h & 0x800 and bool(listed), bool(h & 0x800 and listed)
                elif h >> 12 == 13:
                    if h >> 8 == 0xDF:
                        return True
                    offset = h & 0xFF
                    todo.append(at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset))
                elif top == 28:
                    offset = h & 0x7FF
                    at += 4 + 2 * (offset - 0x800 if offset & 0x400 else offset)
                    continue
                elif h >> 11 == 30:
                    if at in far:
                        at = far[at]
                        continue
                    if at not in calls or any(self._wants_r0(to) for to in calls[at]):
                        return True
                    break  # the call leaves another r0
                else:
                    return True
                if reads:
                    return True
                if writes:
                    break
                at += 2
        return False

    def above(self, seed) -> set:
        """The functions from which one of the given is reached."""
        out, todo = set(seed), list(seed)
        while todo:
            for caller in self.callers[todo.pop()]:
                if caller not in out:
                    out.add(caller)
                    todo.append(caller)
        return out

    def below(self, seed) -> set:
        out, todo = set(seed), list(seed)
        while todo:
            for target in self.calls[todo.pop()]:
                if target not in out:
                    out.add(target)
                    todo.append(target)
        return out


# ---- what the runtime names ------------------------------------------------------------------------------------
_IN_NAME = re.compile(r"(?<![0-9a-f])(080[0-9a-f]{5})(?![0-9a-f])")
_IN_TEXT = re.compile(r"(?i)(?<![0-9a-z_])(?:0x)?(080[0-9a-f]{5})(?![0-9a-z_])")
_RAM_NAME = re.compile(r"(?<![0-9a-f])(0[23]0[0-9a-f]{5})(?![0-9a-f])")




class Reach:
    """The definitions of the package that a game reaches, followed by name from ``run_game.main`` and from what a module does when it is loaded.

    A bare name is looked up in its own module and in what that module imports; an attribute reaches every definition with that name,
    a string none. So the answer errs on the side of "reached"; what it calls unreached at most a ``getattr`` with a string calls.
    """

    ROOTS = (("run_game", "main"),)
    ALIAS = {"battle_rom": "battle_data", "gba_battle_rom": "battle_data"}

    def __init__(self, folder: Path):
        self.defs: dict[tuple[str, str], list] = {}  # (module, name) -> what each definition uses
        self._by_name: dict[str, set] = {}
        self._imports: dict[str, dict[str, set]] = {}
        self._stems = {path.stem for path in folder.glob("*.py")}
        self._loaded: list = []  # (module, uses) of the statements that run when the module is loaded
        for path in sorted(folder.glob("*.py")):
            if not path.name.endswith("_audit.py"):
                self._module(path)
        self.live = self._follow()

    def _home(self, name: str) -> str | None:
        return next((one for one in (name, name.removeprefix("gba_"), self.ALIAS.get(name, name)) if one in self._stems), None)

    @staticmethod
    def _uses(node, skip=()) -> tuple[set, set]:
        """(bare names, names that any module may answer to)"""
        bare, wide, stack = set(), set(), [node]
        while stack:
            now = stack.pop()
            if now in skip:
                continue
            if isinstance(now, ast.Name):
                bare.add(now.id)
            elif isinstance(now, ast.Attribute):
                wide.add(now.attr)
            stack.extend(ast.iter_child_nodes(now))
        return bare, wide

    def _define(self, stem: str, label: str, uses) -> None:
        self.defs.setdefault((stem, label), []).append(uses)
        self._by_name.setdefault(label.rpartition(".")[2], set()).add((stem, label))

    def _module(self, path: Path) -> None:
        stem, tree = path.stem, ast.parse(path.read_bytes())
        table = self._imports.setdefault(stem, {})
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                source = self._home((node.module or "").rpartition(".")[2])
                for item in node.names if source else ():
                    table.setdefault(item.asname or item.name, set()).add((source, item.name))
        for node in tree.body:
            targets = [target.id for target in getattr(node, "targets", [getattr(node, "target", None)]) if isinstance(target, ast.Name)]
            if isinstance(node, (ast.Import, ast.ImportFrom)) or isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) or targets == ["__all__"]:
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._define(stem, node.name, self._uses(node))
            elif isinstance(node, ast.ClassDef):
                methods = [item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]
                self._define(stem, node.name, self._uses(node, methods))
                for item in methods:
                    self._define(stem, node.name + "." + item.name, self._uses(item))
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and targets:
                for name in targets:
                    self._define(stem, name, self._uses(node))
            else:
                self._loaded.append((stem, self._uses(node)))

    def _follow(self) -> set:
        live, todo, asked = set(), [], set()

        def add(key):
            if key in self.defs and key not in live:
                live.add(key)
                todo.append(key)

        def want(stem, uses):
            bare, wide = uses
            for name in bare:
                add((stem, name))
                for source, real in self._imports[stem].get(name, ()):
                    if (source, real) in self.defs:
                        add((source, real))
                    else:
                        for further in self._imports.get(source, {}).get(real, ()):
                            add(further)
            for name in wide - asked:
                asked.add(name)
                for key in self._by_name.get(name, ()):
                    add(key)

        for stem, uses in self._loaded:
            want(stem, uses)
        for key in self.ROOTS:
            add(key)
        while todo:
            stem, label = todo.pop()
            for uses in self.defs[stem, label]:
                want(stem, uses)
            if "." not in label:
                for key in [key for key in self.defs if key[0] == stem and key[1].startswith(label + ".__")]:
                    add(key)
        return live

    def reached(self, module: str, name: str) -> bool:
        """An inner function is reached with the function or method that holds it."""
        parts = name.split(".")
        method = (module, ".".join(parts[:2]))
        return (method if method in self.defs else (module, parts[0])) in self.live


class Runtime:
    """The names, comments and strings of the package that carry ROM addresses."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.defs: dict[int, list] = {}      # address -> [(module, qualified name, line, last line)]
        self.words: dict[int, set] = {}      # address -> {(module, function around it or "")}: comments, docstrings, numbers
        self.names: set[str] = set()         # module.name of every function
        self.data: dict[int, list] = {}      # address -> [(module, constant)]: a function rebuilt as a table that a function uses
        self.ram: dict[int, set] = {}        # RAM address in a name -> {(module, name)}
        self.used: dict[str, set] = {}       # name of a function with an address -> {(module, function that uses it)}
        self.reach = Reach(folder)
        self.stored: set[str] = set()        # attributes that some function reads or stores
        self.numbers: set[int] = set()       # numbers in the functions, addresses of the work memory among them
        for path in sorted(folder.glob("*.py")):
            if not path.name.endswith("_audit.py"):
                self._module(path)
        self.idle = {start: [item for item in found if not self.reach.reached(*item[:2])] for start, found in self.defs.items()}
        self.idle = {start: found for start, found in self.idle.items() if found}  # definitions that no game reaches implement nothing
        self.defs = {start: found for start, found in ((start, [item for item in found if self.reach.reached(*item[:2])]) for start, found in self.defs.items()) if found}

    def called(self, start: int) -> list:
        """The definitions with the address in the name, those that end in it alone if there are any."""
        ends = ("%08x" % start, "%08x" % (start + 1))
        found = self.defs.get(start, [])
        return [item for item in found if item[1].lower().endswith(ends)] or found

    def present(self, owner: str) -> str:
        """The recorded owner by its name of today: one that is gone is looked up again by the address in its name."""
        module, _, name = owner.partition("+")[0].strip().partition(".")
        if name and not ("%s.%s" % (module, name) in self.names and self.reach.reached(module, name)):
            for hit in reversed(_IN_NAME.findall(owner.lower())):
                for module, name, *_ in self.called(int(hit, 16) & ~1):
                    return "%s.%s" % (module, name)
        return owner

    def _module(self, path: Path) -> None:
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()
        around = [""] * (len(lines) + 2)

        def walk(node, prefix):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + child.name
                    first = min([child.lineno] + [item.lineno for item in child.decorator_list])
                    around[first:child.end_lineno + 1] = [name] * (child.end_lineno + 1 - first)
                    self.names.add(path.stem + "." + name)
                    for hit in _IN_NAME.findall(child.name.lower()):
                        self.defs.setdefault(int(hit, 16) & ~1, []).append((path.stem, name, child.lineno, child.end_lineno))
                    walk(child, name + ".")
                else:
                    walk(child, prefix)

        tree = ast.parse(source)
        walk(tree, "")
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                self.stored.add(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and path.name != "structures.py":
                self.stored.add(node.value)
            elif isinstance(node, ast.Constant) and isinstance(node.value, int):
                self.numbers.add(node.value)
            name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
            if name is None:
                continue
            for hit in _RAM_NAME.findall(name.lower()):
                self.ram.setdefault(int(hit, 16), set()).add((path.stem, name))
            if _IN_NAME.search(name.lower()):
                self.used.setdefault(name, set()).add((path.stem, around[node.lineno]))
        for node in tree.body:
            if isinstance(node, ast.Assign) and not isinstance(node.value, ast.Constant):
                for target in node.targets:
                    if isinstance(target, ast.Name) and any(function for _, function in self.used.get(target.id, ())):
                        for hit in _IN_NAME.findall(target.id.lower()):
                            self.data.setdefault(int(hit, 16) & ~1, []).append((path.stem, target.id))
        for number, line in enumerate(lines, 1):
            for hit in _IN_TEXT.findall(line):
                self.words.setdefault(int(hit, 16) & ~1, set()).add((path.stem, around[number]))


# ---- the classes -----------------------------------------------------------------------------------------------
# 0x0807F5F0 steps the generator once per poll of the keys; how often depends on the player's fingers, not on the game.
KEY_WAITS = frozenset({0x0807F5F0, 0x0807F61C, 0x0807F67C, 0x0807F6A8, 0x0807F6C4, 0x0807F6E0, 0x0807F6FC, 0x0807F768, 0x0807F7A0})
SEED = 0x020111BC
# 128 sprites that the VBlank copies to OAM; only 0x08039F60, the picture of the wind, reads positions back from it.
SPRITES = range(0x0200D854, 0x0200DC54)
COLUMNS = ("address", "size", "class", "proof", "owner", "state", "draws", "keys", "hardware", "callers", "calls", "equal_runs", "unrun", "note")


def _hardware(cells) -> str:
    """The register groups, palette, VRAM, OAM and cartridge memory among the addresses."""
    names = set()
    for cell in cells:
        if 0x04000000 <= cell < 0x04000060:
            names.add("lcd")
        elif 0x04000060 <= cell < 0x040000B0:
            names.add("sound")
        elif 0x040000B0 <= cell < 0x040000E0:
            names.add("dma")
        elif 0x04000100 <= cell < 0x04000110:
            names.add("timer")
        elif 0x04000120 <= cell < 0x04000130 or 0x04000134 <= cell < 0x04000160:
            names.add("serial")
        elif 0x04000130 <= cell < 0x04000134:
            names.add("keys")
        elif 0x04000200 <= cell < 0x04000804:
            names.add("interrupt")
        elif 0x05000000 <= cell < 0x05000400:
            names.add("palette")
        elif 0x06000000 <= cell < 0x06018000:
            names.add("vram")
        elif 0x07000000 <= cell < 0x07000400:
            names.add("oam")
        elif 0x0E000000 <= cell < 0x0E010000:
            names.add("flash")
    return " ".join(sorted(names))


# So begins the note of a function that Python has under its own name, when the code was read for the day that this name goes: class and reason.
WITHOUT_NAME = "没有同名函数时："


class Classes:
    """One class and its proof for every function."""

    def __init__(self, program: Program, runtime: Runtime, kept: dict[int, dict]):
        self.program, self.runtime, self.kept = program, runtime, kept
        p, code = program, program.map
        self.own = {start for start in p.live if any(in_state(cell) and cell != SEED for cell in p.writes[start])}
        self.state = self._above(self.own)
        self.draws = self._above(set(GENERATOR) & p.live)
        self.keys = p.above({KEY_POLL}) & p.live
        self.rule = self.state | self.draws
        self.values = self._values()
        self.used = self._used()
        self.filled = {start for start in p.live if any(_ram(cell) and (cell in self.used or in_state(cell)) for cell in p.lent[start])}
        self.closed = self._closed()
        self.rows = {start: self._row(start) for start in sorted(code.functions)}

    def _above(self, seed) -> set:
        out, todo = set(seed), list(seed)
        while todo:
            for caller in self.program.callers[todo.pop()]:
                if caller not in out and caller not in KEY_WAITS:
                    out.add(caller)
                    todo.append(caller)
        return out

    def _values(self) -> set:
        """The functions whose value a rule function takes, over any number of calls: as result, or written through a pointer into
        variables that the caller reads, itself or by a function whose value it takes. The state of the keys is the player's, no rule."""
        p, out = self.program, set()
        filled: set[int] = set()  # functions whose writes through their own pointers matter
        self.back: dict[int, set] = {}  # caller -> sites of the calls that fill variables which are read again
        frames = {}
        for start in p.live:
            calls: dict[int, set] = {}
            for site, target in p.map.functions[start].calls:
                calls.setdefault(site, set()).add(target)
            effect = p.effects.of[start]
            frames[start] = (calls, [(atom[1], site) for atom, site in effect.reads if atom[0] == "s"],
                             [(atom[1], site) for atom, site in effect.writes if atom[0] == "s" and site in calls],
                             {site for atom, site in effect.writes if atom[0] in "ad" and site in calls})
        while True:
            size = len(out), len(filled)
            for caller in sorted(self.rule | out):
                calls, reads, writes, handed = frames[caller]
                seen = {place for place, site in reads if site not in calls or any(to in self.rule or to in out for to in calls[site])}
                back = {site for place, site in writes if place in seen or None in seen or place is None and seen}
                if caller in filled:
                    back |= handed
                self.back[caller] = back
                through = {to for site in back for to in calls[site]}
                filled |= through
                out.update(to for to in p.calls[caller] if to in p.live and to not in self.rule and to not in KEY_WAITS and (to in through or self._takes(caller, to)))
            if (len(out), len(filled)) == size:
                return out

    def _takes(self, caller: int, target: int) -> bool:
        return self.program.effects.of[target].returns and self.program.takes(caller, target)

    def _used(self) -> set:
        """RAM that a rule function or a function whose value reaches one reads, or has copied to such RAM or the state."""
        p, effects, out = self.program, self.program.effects, set()
        self.rule_rom: dict[int, set] = {}

        def places(atom):
            for place in effects.places(atom) if atom[0] in "mtcg?" else ():
                if place[0] in "cg" and (_ram(place[1]) or place[1] >= CODE_HIGH):
                    yield place[1]

        def use(start, atom):
            for place in places(atom):
                if _ram(place):
                    if place not in SPRITES:
                        out.add(place)
                else:
                    self.rule_rom.setdefault(place, set()).add(start)

        handed = []  # (function, what it hands over, where the function called writes)
        for start in sorted(self.rule | self.values):
            calls: dict[int, set] = {}
            for site, target in p.map.functions[start].calls:
                calls.setdefault(site, set()).add(target)
            written: dict[int, set] = {}
            for atom, site in effects.of[start].writes:
                if site in calls:
                    written.setdefault(site, set()).update(place for place in places(atom) if _ram(place))
            for atom, site in effects.of[start].reads:
                targets = calls.get(site)
                if targets and site not in self.back[start] and all(target in p.map.functions and target not in self.rule and not self._takes(start, target) for target in targets):
                    handed.append((start, atom, written.get(site, set())))
                else:
                    use(start, atom)
        while handed:
            left = []
            for start, atom, written in handed:
                if any(in_state(cell) or cell in out for cell in written):
                    use(start, atom)
                else:
                    left.append((start, atom, written))
            if len(left) == len(handed):
                break
            handed = left
        return out

    def _closed(self) -> set:
        """Presentation by closure: no way to the state or the generator, no RAM that a rule function uses, no value for one."""
        p, effects = self.program, self.program.effects
        good = {start for start in p.live - self.rule - self.filled if not any(cell == -1 or _ram(cell) and cell in self.used for cell in p.writes[start])}
        while True:
            bad = {start for start in good if any(target not in good and target not in KEY_WAITS and not self._harmless(target) for target in p.calls[start])
                   or start in self.values}
            if not bad:
                return good
            good -= bad

    def _harmless(self, target: int) -> bool:
        """A function that only computes a value for its caller."""
        p = self.program
        return target not in self.rule and all(cell != -1 and not (_ram(cell) and cell in self.used) for inner in p.below({target}) for cell in p.writes[inner])

    def _implemented_above(self, start: int) -> list:
        """The nearest callers that have a Python function."""
        p, r, out, seen, todo = self.program, self.runtime, [], {start}, [start]
        while todo:
            following = []
            for node in todo:
                for caller in sorted(p.callers[node]):
                    if caller in seen:
                        continue
                    seen.add(caller)
                    if caller in r.defs and range_of(caller) is None:
                        out.append(caller)
                    else:
                        following.append(caller)
            todo = following
        return out

    def _owner(self, start: int) -> str:
        r = self.runtime
        if start in r.defs:
            names = ["%s.%s" % (item[0], item[1]) for item in r.called(start)]
            return names[0] + (" +%d" % (len(names) - 1) if len(names) > 1 else "")
        if start in r.data:
            return "%s.%s" % r.data[start][0]
        inside = sorted("%s.%s" % pair for pair in r.words.get(start, ()) if pair[1] and r.reach.reached(*pair))
        if inside:
            return inside[0] + (" +%d" % (len(inside) - 1) if len(inside) > 1 else "")
        above = self._implemented_above(start)
        return " ".join("%08X" % caller for caller in above[:3]) + (" +%d" % (len(above) - 3) if len(above) > 3 else "")

    def _row(self, start: int) -> dict:
        p, r, code = self.program, self.runtime, self.program.map
        kept = self.kept.get(start, {})
        games = int(kept.get("equal_runs") or 0)
        place = range_of(start)
        note = kept.get("note", "")
        if start not in p.live:
            kind, proof = "dead", "unreachable"
        elif place:
            kind, proof = place, "range"
        elif kept.get("proof") == "read" and not (kept["class"] in ("open", "partial", "inlined") and (start in r.defs or start in r.data)):
            kind, proof = kept["class"], "read"
        elif start in r.defs:
            kind, proof = "implemented", "name"
        elif start in r.data:
            kind, proof = "implemented", "table"
        elif note.startswith(WITHOUT_NAME):
            kind, _, note = note[len(WITHOUT_NAME):].partition("：")
            proof = "read"
        elif start in self.closed:
            kind, proof = "presentation", "closure"
        elif games and start not in self.rule | self.values | self.filled and not any(_ram(cell) and cell in self.used for cell in p.writes[start]):
            kind, proof = "presentation", "games"
        elif games:
            kind, proof = "inlined", "games"
        elif any(function and r.reach.reached(module, function) for module, function in r.words.get(start, ())):
            kind, proof = "inlined", "text"
        else:
            kind, proof = "open", ""
        return {"address": "%08X" % start, "size": str(code.functions[start].size), "class": kind, "proof": proof,
                "owner": r.present(kept["owner"]) if proof == "read" and "owner" in kept else self._owner(start) if kind in ("implemented", "inlined") else "",
                "state": "writes" if start in self.own else "reaches" if start in self.state else "",
                "draws": "yes" if start in self.draws else "", "keys": "yes" if start in self.keys else "",
                "hardware": _hardware(p.writes[start]), "callers": str(len(p.callers[start])), "calls": str(len(p.calls[start])),
                "equal_runs": str(games) if games else "", "unrun": "", "note": note}


def memory_places() -> list[tuple[int, int, str]]:
    """The places of the work memory that ``rom_free_csv_runtime/structures.py`` names: address, bytes, ``state.``, ``battle.`` or a record and the name."""
    tables = importlib.import_module("rom_free_csv_runtime.structures")
    wide = {"u8": 1, "u16": 2, "u32": 4}
    out = []
    for owner, fields in (("state", tables.WORK_FIELDS), ("battle", tables.BATTLE_FIELDS)):
        for name, address, kind in fields:
            size = kind if isinstance(kind, int) else wide[kind] if isinstance(kind, str) else kind[1] * (2 if kind[0] == "halves" else 1)
            out.append((address, size, "%s.%s" % (owner, name)))
    for owner, base, stride, count, fields in (
        ("officer", tables.OFFICERS_A_02013A88, tables.OFFICER_A_SIZE, tables.OFFICER_COUNT, tables.OFFICER_A_FIELDS),
        ("officer", tables.OFFICERS_B_020159C8, tables.OFFICER_B_SIZE, tables.OFFICER_COUNT, tables.OFFICER_B_FIELDS),
        ("city", tables.CITIES_02018588, tables.CITY_SIZE, tables.CITY_COUNT, tables.CITY_FIELDS),
        ("force", tables.FORCES_020194FC, tables.FORCE_SIZE, tables.FORCE_COUNT, tables.FORCE_FIELDS),
    ):
        out += [(base + row * stride + offset, width, "%s.%s" % (owner, name)) for row in range(count) for name, offset, width, _empty in fields]
    return out


# ---- how long a cell lives -------------------------------------------------------------------------------------
MEMCPY = 0x080CFD14  # r0 target, r1 source, r2 length
WINDOW = 0x080C5E80  # fills the 0x14 bytes at r0 with its other arguments; the word behind them says that it has run
EVERY = None         # what a function has written that never returns


class Lifetime:
    """For every function which of the given cells it reads without having written them on the same way, and which it has
    written whenever it returns.  A cell that no caller leaves open lives inside one call."""

    def __init__(self, program: Program, cells):
        self.program, self.effects, self.map = program, program.effects, program.map
        self.cells = set(cells)
        self.near = {byte for cell in cells for byte in range(cell, cell + 4)}
        self.must: dict[int, frozenset | None] = {}
        self.open: dict[int, frozenset] = {}
        self.own: dict[int, set] = {}  # what a function opens with its own loads or by handing the address on
        for group in self.effects._components():
            group = [start for start in group if start in program.live]
            for start in group:
                self.must[start], self.open[start] = EVERY, frozenset()
            for _round in range(8 if len(group) > 1 else 1):
                before = [(self.must[start], self.open[start]) for start in group]
                for start in group:
                    self.must[start], self.open[start] = self._function(start)
                if before == [(self.must[start], self.open[start]) for start in group]:
                    break

    def leaves(self, start: int, cell: int) -> bool:
        return cell in self.open[start] or ("g", cell) in self.open[start]

    def _size(self, site: int) -> int:
        op = self.map.h(site)
        if op >> 12 == 5:
            return (4, 2, 1, 1, 4, 2, 1, 2)[op >> 9 & 7]
        return {7: 1, 8: 2}.get(op >> 12, 4)

    def _cleared(self, site: int) -> bool:
        """A load whose value the next two instructions turn into 0: a field that takes the whole cell is stored so."""
        zero, both = self.map.h(site + 2), self.map.h(site + 4)
        return zero & 0xF8FF == 0x2000 and both == 0x4000 | (zero >> 8 & 7) << 3 | self.map.h(site) & 7

    def _spots(self, atom, sure: bool) -> list:
        """An atom as places: a number for a byte, ("g", base) for some place behind a base, ("a", argument, offset) for the caller."""
        kind = atom[0]
        if kind == "a":
            return [] if atom[2] is None else [atom]
        places = [place for place in self.effects.places(atom) if place[0] != "?"] if kind in "mtcg" else []
        if sure and len(places) != 1:
            return []
        return [place[1] if place[0] == "c" else place for place in places if place[1] in self.near or place[0] == "g" and place[1] in self.cells]

    def _called(self, site: int, target: int, given: dict):
        """What a called function leaves open and what it has written, in its own words."""
        if target == MEMCPY:
            length = given.get(2, ())
            if len(length) == 1 and next(iter(length))[0] == "c" and next(iter(length))[1] <= 0x100:
                size = next(iter(length))[1]
                return {("a", 1, k) for k in range(size)}, {("a", 0, k) for k in range(size)}
        return self.open.get(target, frozenset()), self.must.get(target, frozenset())

    def _function(self, start: int):
        item, effect = self.map.functions[start], self.effects.of[start]
        if item.arm:
            return EVERY, frozenset(spot for target in self.program.calls[start] for spot in self.open.get(target, ()) if type(spot) is int or spot[0] == "g")
        half = self.map.h
        calls: dict[int, list] = {}
        for site, target in item.calls + item.tails:
            calls.setdefault(site, []).append(target)
        reads: dict[int, set] = {}
        writes: dict[int, set] = {}
        for found, atoms in ((reads, effect.reads), (writes, effect.writes)):
            for atom, site in atoms:
                if site not in calls:
                    found.setdefault(site, set()).add(atom)
        far, order = dict(item.far), set(item.order)
        opened: set = set()
        own = self.own.setdefault(start, set())
        state, todo = {start: frozenset()}, [start]
        result = EVERY

        def covered(spot, size, have):
            if type(spot) is int:
                return all(spot + n in have for n in range(size)) or ("g", spot) in have
            if spot[0] == "a":
                return all((*spot[:2], spot[2] + n) in have for n in range(size))
            return spot in have or spot[1] in have

        def reach(target, have):
            if target in order:
                old = state.get(target)
                new = have if old is None else old & have
                if new != old:
                    state[target] = new
                    todo.append(target)

        def after(at, target, have):
            given = effect.given.get((at, target), {})
            left, must = self._called(at, target, given)
            for spot in left:
                if type(spot) is int or spot[0] == "g":
                    spots = [spot]
                else:
                    spots = [mine for atom in given.get(spot[1], ()) for mine in self._spots(_moved(atom, spot[2]), False)]
                more = {mine for mine in spots if not covered(mine, 1, have)}
                opened.update(more)
                if spot not in spots:
                    own.update(more)
            if must is EVERY:
                return EVERY
            more = set()
            for spot in must:
                if type(spot) is int or spot[0] == "g":
                    more.add(spot)
                else:
                    atoms = given.get(spot[1], ())
                    if len(atoms) == 1:
                        more.update(self._spots(_moved(next(iter(atoms)), spot[2]), True))
            return more

        while todo:
            at = todo.pop()
            have = state[at]
            while at in order:
                op = half(at)
                if at in far:
                    reach(far[at], have)
                    break
                if at in calls:
                    if at in calls[at]:  # falls into the next function
                        more = after(at, at, have)
                        if more is not EVERY:
                            result = have | more if result is EVERY else result & (have | more)
                        break
                    targets = [target for target in calls[at] if target in self.program.live]
                    if targets and 0x080CBB30 <= targets[0] <= 0x080CBB68:
                        targets = sorted(self.program.pointed[start]) or [target for target in effect.calls if target in self.program.live and (at, target) in effect.given]
                    got = [after(at, target, have) for target in targets]
                    if got and all(one is EVERY for one in got):
                        break
                    got = [set(one) for one in got if one is not EVERY]
                    if got:
                        have = have | set.intersection(*got)
                    if op >> 12 != 15:  # a tail branch
                        result = have if result is EVERY else result & have
                        break
                    at += 4
                else:
                    if not self._cleared(at):
                        more = {spot for atom in reads.get(at, ()) for spot in self._spots(atom, False) if not covered(spot, self._size(at), have)}
                        opened.update(more)
                        own.update(more)
                    stored = writes.get(at, ())
                    if len(stored) == 1:
                        more = set()
                        for spot in self._spots(next(iter(stored)), True):
                            if type(spot) is int:
                                more.update(range(spot, spot + self._size(at)))
                            elif spot[0] == "a":
                                more.update((*spot[:2], spot[2] + n) for n in range(self._size(at)))
                            else:
                                more.add(spot)
                        have = have | more
                    if op >> 12 == 13 and op >> 8 & 15 < 14:
                        offset = op & 0xFF
                        reach(at + 4 + 2 * (offset - 0x100 if offset & 0x80 else offset), have)
                        reach(at + 2, have)
                        break
                    if op & 0xF800 == 0xE000:
                        offset = op & 0x7FF
                        reach(at + 4 + 2 * (offset - 0x800 if offset & 0x400 else offset), have)
                        break
                    if op & 0xFF00 == 0xBD00 or op & 0xFF87 in (0x4700, 0x4687):
                        targets = []
                        if op & 0xFF87 == 0x4687 and op != 0x46F7:
                            for table, listed in item.tables.items():
                                if at < table <= at + 0x400 and not any(at < other < table for other in item.tables):
                                    targets = sorted(set(listed))
                            targets = targets or [word for word in item.pools.values() if word in order]  # else a long branch over a literal
                        for target in targets:
                            reach(target, have)
                        if not targets:
                            result = have if result is EVERY else result & have
                        break
                    at += 2
                if at in state:
                    reach(at, have)
                    break
        return result, frozenset(opened)


_SAME_PLACE = re.compile("Python[^；]*(?:写同一个半字|在同处写)")
_COMPARED = re.compile("[^；]*另行比较")


def said_compared(first: int, reason: str) -> list[int]:
    """The cells of which the words of a work cell say that Python writes them like the ROM, or that they are compared."""
    cells = [first] if _SAME_PLACE.search(reason) else []
    return cells + [int(hit, 16) for clause in _COMPARED.findall(reason) for hit in re.findall("0x(02[0-9A-F]{6})", clause)]


class Holders:
    """``held_by`` of every RAM cell that a rule uses or that is saved."""

    def __init__(self, classes: Classes, blocks, work, uncompared):
        self.program = p = classes.program
        self.blocks, self.uncompared = blocks, uncompared
        self.ruled = {cell for start in p.live if classes.rows[start]["class"] in ("implemented", "partial", "inlined") for cell in p.reads[start]}
        self.named: dict[int, tuple] = {}  # every byte that has a name -> the smallest place that covers it
        for place in sorted(blocks, key=lambda place: -place[1]):
            for byte in range(place[0], place[0] + place[1]):
                self.named[byte] = place
        self.work = [(int(row["first"], 16), int(row["last"], 16), row) for row in work]
        self.cells = [cell for cell in sorted(set().union(*p.reads.values(), *p.writes.values())) if _ram(cell) and (in_state(cell) or cell in classes.used and any(
            classes.rows[start]["class"] not in ("library", "hardware") for start in p.live if cell in p.reads[start] or cell in p.writes[start]))]
        self.readers: dict[int, set] = {}
        for start in p.live:
            for cell in p.reads[start]:
                self.readers.setdefault(cell, set()).add(start)
        self.windows: dict[int, set] = {}
        for start in p.live:
            for (_site, target), given in p.effects.of[start].given.items():
                if target == WINDOW and all(atom[0] == "c" for i in range(1, 10) for atom in given[i]):
                    for atom in given[0]:
                        if atom[0] == "c":
                            self.windows.setdefault(atom[1], set()).add(start)
        self.life = Lifetime(p, self.cells)
        self.unused = {row["first"] for _, _, row in self.work}
        self.worded: dict[str, list] = {}  # first cell of a row of words -> the cells that need it
        self.of = {cell: self._cell(cell) for cell in self.cells}

    def _cell(self, cell: int) -> str:
        p = self.program
        if cell in self.named:
            address, size, holder = self.named[cell]
            holder += " +0x%02X" % (cell - address) if size > 4 else ""
            if cell not in self.ruled or not any(first <= cell < end for first, end, _what in self.uncompared):
                return holder
            words = self._words(cell)
            return holder + "；" + words if words else ""
        for base, starts in self.windows.items():
            if base <= cell < base + 0x18 and all(start in starts for start in p.live if cell in p.writes[start]):
                return "window 0x%08X" % base
        opened = {start for start in p.live if self.life.leaves(start, cell)}
        if all(p.callers[start] for start in opened):
            closed = {caller for start in opened for caller in p.callers[start] if caller not in opened} | {start for start in self.readers.get(cell, ()) if start not in opened}
            return "call " + (_few(closed) if closed else "nobody reads it")
        return self._words(cell)

    def _words(self, cell: int) -> str:
        for first, last, row in self.work:
            if first <= cell <= last:
                self.unused.discard(row["first"])
                self.worded.setdefault(row["first"], []).append(cell)
                return row["reason"] + ("；只在 %s 之内" % row["frames"] if row["frames"] else "")
        return ""

    def reached(self, frames=()) -> set[int]:
        """What the program reaches, by calls and by functions it points at, without entering one of the given functions."""
        p = self.program
        seen, todo = set(ARM_ROOTS[:1]), [ARM_ROOTS[0]]
        while todo:
            start = todo.pop()
            for target in p.calls[start] | {word & ~1 for word in p.map.functions[start].pools.values() if word & 1}:
                if target in p.live and target not in seen and target not in frames:
                    seen.add(target)
                    todo.append(target)
        return seen

    def faults(self) -> list[str]:
        out = ["nobody holds %08X or says why it is not compared, read by %s" % (cell, _few(self.readers.get(cell, ()))) for cell, holder in self.of.items() if not holder]
        out += ["%08X is saved and not compared" % cell for cell in self.cells if in_state(cell) and any(first <= cell < end for first, end, _what in self.uncompared)]
        out += ["the words for %s fit no cell" % first for first in sorted(self.unused)]
        out += ["%08X is not compared, and the words for %s say that it is" % (cell, row["first"]) for first, _last, row in self.work
                for cell in said_compared(first, row["reason"]) if any(low <= cell < end for low, end, _what in self.uncompared)]
        p, everything = self.program, self.reached()
        for _first, _last, row in self.work:
            if row["frames"]:
                beside = self.reached({int(word, 16) for word in row["frames"].split()})
                for cell in self.worded.get(row["first"], ()):
                    readers = {start for start in p.live if cell in self.life.own.get(start, ()) or ("g", cell) in self.life.own.get(start, ())}
                    if readers & beside or readers - everything:
                        out.append("%08X is read outside %s: %s" % (cell, row["frames"], _few(readers & beside | readers - everything)))
        return out


# ---- data ------------------------------------------------------------------------------------------------------
DATA_COLUMNS = ("address", "kind", "bytes", "class", "readers", "writers", "python", "held_by", "note")
_ROM_WORD = re.compile(r"(?i)(?<![0-9a-f])(?:0x)?(08[0-7][0-9a-f]{5})(?![0-9a-f])")


class Data:
    """Every place of the ROM that live code names, every RAM cell and hardware address that code touches."""

    def __init__(self, classes: Classes, holders: Holders):
        self.classes, self.program, self.holders = classes, classes.program, holders
        self.map, self.effects, self.runtime = self.program.map, self.program.effects, classes.runtime
        self.rom = self.map.rom
        self.high = BASE + len(self.rom)
        self.python = self._python()
        self.rows = self._rom() + self._memory()

    def _python(self) -> dict[int, set]:
        out: dict[int, set] = {}
        for path in sorted(self.runtime.folder.glob("*.py")):
            if path.name.endswith("_audit.py"):
                continue
            for hit in _ROM_WORD.findall(path.read_text(encoding="utf-8")):
                address = int(hit, 16)
                if address >= CODE_HIGH:
                    out.setdefault(address, set()).add(path.stem)
        return out

    def text(self, address: int) -> str | None:
        """The string at an address, if there is one (Shift-JIS with the ROM's own signs, ends with 0)."""
        end = self.rom.find(b"\0", address - BASE, address - BASE + 400)
        raw = self.rom[address - BASE:end] if end >= 0 else b""
        if not raw or any(byte < 0x20 and byte not in (0x0A, 0x0D, 0x1B) for byte in raw):
            return None
        i, wide = 0, 0
        while i < len(raw):
            if 0x81 <= raw[i] <= 0x9F or 0xE0 <= raw[i] <= 0xFC:
                if i + 1 >= len(raw) or not 0x40 <= raw[i + 1] <= 0xFC or raw[i + 1] == 0x7F:
                    return None
                wide += 1
                i += 2
            elif raw[i] < 0x7F:
                i += 1
            else:
                return None
        printable = wide * 2 >= len(raw) // 2 or all(0x20 <= byte < 0x7F or byte == 0x0A for byte in raw)
        return raw.decode("cp932", "replace") if printable and len(raw) >= 2 else None

    def _in_text(self, address: int) -> bool:
        """An address behind the start of a string: the step of a reading loop, no place of its own."""
        start = self.rom.rfind(b"\0", 0, address - BASE) + 1 + BASE
        return start < address and self.text(start) is not None

    def _kind(self, address: int, size: int) -> str:
        if self.text(address) is not None:
            return "text"
        words = [self.map.w(address + 4 * i) for i in range(min(size // 4, 64))] if address % 4 == 0 else []
        while words and words[-1] == 0:
            words.pop()
        filled = [word for word in words if word]
        if filled:
            if all(word & 1 and word & ~1 in self.map.functions for word in filled):
                return "functions"
            if all(CODE_HIGH <= word < self.high for word in filled):
                return "texts" if all(self.text(word) is not None for word in filled) else "pointers"
            if any(word & 1 and word & ~1 in self.map.functions for word in filled[:8]):
                return "records with functions"
            if any(CODE_HIGH <= word < self.high for word in filled[:8]):
                return "records with pointers"
        return "values"

    def _rom(self) -> list[dict]:
        live = self.program.live
        named: dict[int, set] = {}
        for start in live:
            for word in self.map.functions[start].pools.values():
                if CODE_HIGH <= word < self.high:
                    named.setdefault(word, set()).add(start)
        read: dict[int, set] = {}
        for start in live:
            for cell in self.program.reads[start]:
                if CODE_HIGH <= cell < self.high:
                    read.setdefault(cell, set()).add(start)
        for cell in sorted(read):
            if cell not in named and not self._in_text(cell) and not any(base in named for base in range(cell - 0x40, cell)):
                named[cell] = set(read[cell])
        rule = self.classes.rule_rom
        places, rows = sorted(named), []
        for i, address in enumerate(places):
            size = (places[i + 1] if i + 1 < len(places) else self.high) - address
            kind = self._kind(address, size)
            if kind == "text":
                size = self.rom.find(b"\0", address - BASE) - (address - BASE) + 1
            by = named[address]
            game = {start for start in by if self.classes.rows[start]["class"] not in ("library", "hardware")}
            ruled = any(address <= cell < address + max(size, 1) for cell in rule.get(address, ())) or address in rule
            use = "library" if not game else "text" if kind in ("text", "texts") else "code" if kind == "functions" else "rule" if ruled else "presentation"
            rows.append({"address": "%08X" % address, "kind": kind, "bytes": str(size), "class": use, "readers": _few(by), "writers": "",
                         "python": " ".join(sorted(self.python.get(address, ())))[:60], "held_by": "", "note": ""})
        return rows

    def _memory(self) -> list[dict]:
        p, c = self.program, self.classes
        writers: dict[int, set] = {}
        readers: dict[int, set] = {}
        for start in p.live:
            for cell in p.writes[start]:
                writers.setdefault(cell, set()).add(start)
            for cell in p.reads[start]:
                readers.setdefault(cell, set()).add(start)
        rows = []
        for cell in sorted(set(writers) | set(readers)):
            if cell < 0x02000000 or 0x08000000 <= cell < 0x0E000000 or cell >= 0x0E010000:
                continue
            game = [start for start in writers.get(cell, set()) | readers.get(cell, set()) if c.rows[start]["class"] not in ("library", "hardware")]
            if _ram(cell):
                kind = "ram"
                use = "saved" if in_state(cell) else "rule" if cell in c.used and game else "presentation" if game else "library"
            else:
                kind, use = _hardware({cell}) or "unmapped", "hardware"
            names = sorted({name for _, name in self.runtime.ram.get(cell, ())}, key=lambda name: (name.isupper(), len(name), name))
            rows.append({"address": "%08X" % cell, "kind": kind, "bytes": "", "class": use, "readers": _few(readers.get(cell, ())), "writers": _few(writers.get(cell, ())),
                         "python": names[0][:60] if names else "", "held_by": self.holders.of.get(cell, "") if use in ("saved", "rule") else "", "note": ""})
        return rows


def _few(starts, most: int = 4) -> str:
    starts = sorted(starts)
    return " ".join("%08X" % start for start in starts[:most]) + (" +%d" % (len(starts) - most) if len(starts) > most else "")


# ---- the tables and the command line ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
FUNCTION_TABLE = ROOT / "docs" / "ROM_FUNCTION_COVERAGE.csv"
DATA_TABLE = ROOT / "docs" / "ROM_DATA_COVERAGE.csv"
BRANCH_TABLE = ROOT / "docs" / "ROM_BRANCH_COVERAGE.csv"
BRANCH_CASES = ROOT / "rom_free_csv_runtime" / "branch_cases.jsonl"
STOP_TABLE = ROOT / "docs" / "ROM_STOP_COVERAGE.csv"
LEDGER = ROOT / "docs" / "REMAINING_BOUNDARIES.md"
TECHNICAL_DOCUMENT = ROOT / "docs" / "GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md"
WORK_TABLE = ROOT / "docs" / "ROM_RAM_WORK.csv"
CLASSES = ("implemented", "partial", "inlined", "presentation", "library", "hardware", "dead", "open")
PROOFS = ("name", "table", "closure", "games", "range", "unreachable", "read", "text", "")
FACTS = ("size", "state", "draws", "keys", "hardware", "callers", "calls")  # what the ROM alone decides
PROOF_OF = {"name": ("implemented",), "table": ("implemented",), "closure": ("presentation",), "games": ("presentation", "inlined"), "text": ("inlined",),
            "unreachable": ("dead",), "range": ("library", "hardware"), "read": ("implemented", "partial", "inlined", "presentation", "dead", "open"), "": ("open",)}
BRANCH_COLUMNS = ("address", "function", "verdict", "evidence")
DRAWS_WORD = "抽签"  # stands in the evidence of every display block from which the generator is reached, or in the note of its function
STATE_WORD = "存档"  # the same for every function called presentation and every display block from which a writer of the saved state is reached
STOP_COLUMNS = ("module", "owner", "kind", "address", "function", "count")
VERDICTS = ("rule", "display", "dead", "endless")


def read_table(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_table(path: Path, columns, rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        out = csv.DictWriter(handle, columns, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def count_verdicts(branches) -> dict[str, str]:
    """For every function that stands in the table of the blocks, how many of its blocks have which verdict."""
    out: dict[str, dict] = {}
    for row in branches:
        found = out.setdefault(row["function"], {})
        found[row["verdict"]] = found.get(row["verdict"], 0) + 1
    return {function: " ".join("%s %d" % (verdict, found[verdict]) for verdict in sorted(found)) for function, found in out.items()}


def recorded(rows) -> dict[int, dict]:
    """What the table knows and the ROM does not say: compared recordings, and the classes given after reading the code."""
    out = {}
    for row in rows:
        item = {"equal_runs": row["equal_runs"], "note": row["note"]}
        if row["proof"] == "read":
            item.update({"proof": "read", "class": row["class"], "owner": row["owner"]})
        out[int(row["address"], 16)] = item
    return out


def count_runs(code: CodeMap, files) -> dict[int, int]:
    """Functions entered in files of executed blocks (one ``address size`` in hex per line), each of games equal to Python."""
    out: dict[int, int] = {}
    for name in files:
        blocks = {int(line.split()[0], 16) & ~1 for line in Path(name).read_text(encoding="ascii").splitlines() if line.strip()}
        for start in blocks & code.functions.keys():
            out[start] = out.get(start, 0) + 1
    return out


_PRIVATE = re.compile(r"(?i)[a-z]:[\\/]|\\|scratchpad|/users/|\.cov\b|\.gba\b")
_ROM_BYTES = re.compile(r"(?i)(?<![0-9a-z])(?:[0-9a-f]{2}[ ,:]){6,}|(?<![0-9a-z_])[0-9a-f]{12,}(?![0-9a-z_])")
DATA_CLASSES = ("saved", "rule", "presentation", "text", "code", "library", "hardware")


class Tables:
    """The three tables among themselves and against the sources; for this no ROM is needed."""

    def __init__(self, functions, data, branches, runtime: Runtime):
        self.functions, self.data, self.branches, self.runtime = functions, data, branches, runtime
        self.known = {row["address"]: row for row in functions}
        self.cases: dict[str, set] | None = None  # "area/number" of the store -> the blocks that the case runs, without the leading 08
        self.titles: dict[str, str] = {}
        self.limits: list[list[str]] = []  # the marks of ``holds`` of every line of the store that has some
        if BRANCH_CASES.exists():
            items = [json.loads(line) for line in BRANCH_CASES.read_text(encoding="utf-8").splitlines()]
            self.cases = {"%s/%d" % (item["area"], item["no"]): set(item["blocks"].split()) for item in items if "blocks" in item}
            self.titles = {"%s/%d" % (item["area"], item["no"]): item["name"] for item in items if "blocks" in item}
            self.limits = [item["holds"].split() for item in items if item.get("holds")]
        self.starts = sorted(int(address, 16) for address in self.known)
        self.verdicts = {row["address"]: row["verdict"] for row in branches}
        self.counted = count_verdicts(branches)
        self.left_out: list[str] = []

    def holder(self, address: int) -> str | None:
        """The function of the table that an address of the executable area lies in or behind."""
        place = bisect.bisect_right(self.starts, address)
        return "%08X" % self.starts[place - 1] if place and address < CODE_HIGH else None

    def stands(self, owner: str) -> bool:
        """A Python definition that a game reaches, or ROM functions that Python has."""
        owner = re.sub(r" \+\d+$", "", owner)
        if "." in owner:
            module, _, name = owner.partition(".")
            return (owner in self.runtime.names or (module, name) in self.runtime.reach.defs) and self.runtime.reach.reached(module, name)
        return bool(owner) and all(self.known.get(word, {}).get("class") in ("implemented", "inlined", "partial") for word in owner.split())

    def title(self, number: str) -> str:
        """How the table names a case of the store: its number and its name without the addresses."""
        return " ".join([number] + [word for word in self.titles[number].split() if not re.fullmatch("[0-9A-F]{8}", word)])[:60].strip()

    def renew(self) -> None:
        """Where the store no longer has the named case, another one that runs the block takes its place."""
        by_block: dict[str, str] = {}
        for name, blocks in (self.cases or {}).items():
            for block in blocks:
                by_block.setdefault(block, name)
        for row in self.branches:
            kind, _, case = row["evidence"].partition("：")
            if kind == "branch_cases" and row["address"][2:] not in (self.cases or {}).get(case.split()[0], ()) and row["address"][2:] in by_block:
                row["evidence"] = "branch_cases：" + self.title(by_block[row["address"][2:]])

    def faults(self) -> list[str]:
        out = []
        for name, rows, columns in (("function", self.functions, COLUMNS), ("data", self.data, DATA_COLUMNS), ("branch", self.branches, BRANCH_COLUMNS)):
            if not rows or tuple(rows[0]) != columns:
                return ["the %s table is missing or has other columns" % name]
            last, seen = "", set()
            for row in rows:
                if None in row or None in row.values() or not re.fullmatch("[0-9A-F]{8}", row["address"]):
                    out.append("%s table: a broken row after %s" % (name, last or "the head"))
                    continue
                if row["address"] in seen or name != "data" and row["address"] < last:
                    out.append("%s table: %s is out of order or there twice" % (name, row["address"]))
                last = row["address"]
                seen.add(last)
                text = ";".join(row.values())
                if _PRIVATE.search(text) or _ROM_BYTES.search(text):
                    out.append("%s table: %s holds a private place or bytes of the ROM" % (name, row["address"]))
        return out or self._functions() + self._data() + self._branches()

    def _functions(self) -> list[str]:
        out, r = [], self.runtime
        for row in self.functions:
            address, kind, proof, owner = row["address"], row["class"], row["proof"], row["owner"]
            start = int(address, 16)
            if kind not in CLASSES or proof not in PROOFS or (kind != "open" and not proof) or not CODE_LOW <= start < CODE_HIGH:
                out.append("no class: %s" % address)
            elif kind not in PROOF_OF[proof] or proof not in ("unreachable", "read") and (proof == "range" or range_of(start)) and kind != range_of(start):
                out.append("the class of %s does not follow from its proof or its place: %s/%s" % (address, kind, proof))
            elif proof == "read" and not row["note"]:
                out.append("decided by reading, but no reason: %s" % address)
            elif proof == "read" and kind == "presentation" and row["state"] == "writes":
                out.append("called presentation, but it writes the saved state itself: %s" % address)
            elif proof == "read" and kind == "presentation" and row["state"] and STATE_WORD not in row["note"]:
                out.append("called presentation, but a writer of the saved state is reached, and nothing says what becomes of it: %s" % address)
            elif row["equal_runs"] and not re.fullmatch("[1-9][0-9]*", row["equal_runs"]):
                out.append("no number of recordings: %s" % address)
            elif kind in ("open", "partial") and not row["note"]:
                out.append("open without a reason: %s" % address)
            elif row["note"].startswith(WITHOUT_NAME) and not re.fullmatch(WITHOUT_NAME + "(presentation|inlined)：.+", row["note"]):
                out.append("the note of %s names no class for the day its name goes" % address)
            elif kind == "dead" and row["equal_runs"]:
                out.append("called dead, but it ran: %s" % address)
            elif ("." in owner or kind in ("implemented", "inlined", "partial")) and not self.stands(owner):
                out.append("the owner of %s is gone or no game reaches it: %s" % (address, owner or "none named"))
            elif proof in ("name", "table") and not any(int(hit, 16) & ~1 == start for hit in _IN_NAME.findall(owner.lower())):
                out.append("the owner of %s does not carry the address: %s" % (address, owner))
            elif start in r.defs and proof in ("", "closure", "games", "text"):
                out.append("%s is %s, but there is %s.%s" % (address, kind, *r.called(start)[0][:2]))
            if kind != "dead" and not row["equal_runs"] and address not in self.verdicts:
                out.append("neither a recording nor a verdict for the entry of %s" % address)
            elif row["equal_runs"] and self.verdicts.get(address) in ("dead", "endless"):
                out.append("its entry is called %s, but it ran: %s" % (self.verdicts[address], address))
            if row["unrun"] != self.counted.get(address, ""):
                out.append("verdicts of %s: the function table says %r, the block table has %r" % (address, row["unrun"], self.counted.get(address, "")))
        return out

    def _data(self) -> list[str]:
        out = []
        stems = {path.stem for path in self.runtime.folder.glob("*.py")}
        names = {name for found in self.runtime.ram.values() for _, name in found}
        for row in self.data:
            if row["class"] not in DATA_CLASSES or not row["kind"]:
                out.append("place without a class: %s" % row["address"])
            strange = [word for word in (row["readers"] + " " + row["writers"]).split() if word[0] != "+" and word not in self.known]
            if strange:
                out.append("%s is read or written by what is no function: %s" % (row["address"], " ".join(strange)))
            python = row["python"].split() if len(row["python"]) < 60 else row["python"].split()[:-1]
            gone = [word for word in python if word not in stems and word not in names]
            if gone:
                out.append("%s names Python that is gone: %s" % (row["address"], " ".join(gone)))
        return out

    def _branches(self) -> list[str]:
        out, named, facts = [], {}, TECHNICAL_DOCUMENT.read_text(encoding="utf-8")
        for row in self.branches:
            address, function = row["address"], self.known.get(row["function"])
            if row["verdict"] not in VERDICTS or not row["evidence"]:
                out.append("block without a verdict or evidence: %s" % address)
            if function is None or not row["function"] <= address:
                out.append("block %s belongs to no function: %s" % (address, row["function"]))
                continue
            if function["class"] == "dead" and row["verdict"] != "dead":
                out.append("block %s is %s in the dead function %s" % (address, row["verdict"], row["function"]))
            if row["verdict"] == "endless" and "0x" + address not in facts:
                out.append("block %s never ends and the technical document does not say so" % address)
            kind, sign, case = row["evidence"].partition("：")
            if sign and (kind == "branch_cases" or re.fullmatch(r"\w+_audit", kind)):
                named.setdefault(kind, []).append((address, case))
            elif row["verdict"] == "rule":
                out.append("block %s is called a rule and names no case of the repository: %s" % (address, row["evidence"]))
        if self.cases is not None:
            out += ["the case of %s is not in the store or does not run it: %s" % (address, case)
                    for address, case in named.get("branch_cases", ()) if address[2:] not in self.cases.get(case.split()[0], ())]
            out += ["block %s is called dead, but the case %s runs it" % (address, case) for case, blocks in sorted(self.cases.items())
                    for address in sorted("08" + block for block in blocks) if self.verdicts.get(address) == "dead"]
        elif "branch_cases" in named:
            self.left_out.append("the cases of %d blocks (%s is not here)" % (len(named["branch_cases"]), BRANCH_CASES.name))
        for kind, items in sorted(named.items()):
            path = self.runtime.folder / (kind + ".py")
            if kind == "branch_cases":
                continue
            if not path.exists():
                self.left_out.append("the cases of %d blocks (%s is not here)" % (len(items), path.name))
            else:
                said = path.read_text(encoding="utf-8")
                out += ["the case of %s is not in %s: %s" % (address, kind, case) for address, case in items if '"%s' % case not in said and "'%s" % case not in said]
        return out


_OPEN_WORD = re.compile(r"(?i)pending|placeholder")
_LEDGER_NAME = re.compile(r"`([^`]+)`")
# Who answers for an open entry of the ledger that names no address, file or definition itself: ROM functions, which the function table
# leads to their Python function wherever that lies, and the modules of what the ROM does not have.
LEDGER_OWNERS = {
    "战略 COM 与势力生命周期": ("08015E20", "0800FF0C", "08065A9C"),
    "年度、月度事件与玩家战略命令": ("0807EFDC", "08069A9C", "0806AA30"),
    "战争入口、战前与战后结算": ("080130DC", "0804AA38", "0805A890"),
    "玩家战场行动与 local-war 状态机": ("0804BD8C", "0803090C"),
    "战场 COM": ("08026944",),
    "玩家可见事件日志": ("game_loop.py", "display.py", "localization.py"),
    "通常与上级难度": ("08070CE4",),
    "UI、presenter、输入与 GBA 硬件副作用": ("game_loop.py", "display.py", "system_menu.py", "cartridge_save.py"),
    "Runtime 结构、存档、RNG 与素材验证": ("08075214", "080755CC", "08071500"),
    "外部自动玩家与最终策略矩阵": ("auto_player_strategy.py", "strategy_comparison.py"),
    "当前验证基础设施红项": ("gba_strict_verify.py",),
    "全 ROM 覆盖与未知边界消除": ("gba_rom_coverage_audit.py",),
}


@dataclass
class Marker:
    module: str
    owner: str            # the Python function around it
    line: int
    kind: str             # "stop", "record" (a stop_addr), "word"
    address: int | None   # the ROM address that its own lines name
    function: str | None  # the ROM function that it belongs to


class Markers:
    """The other direction: every place where the sources stop or call something pending, with the ROM function it belongs to.

    That function is the one whose address stands in the lines of the marker itself, else in the name of the function around it, else in
    its description, else in its body, else in the name of a function that calls it. A ``raise`` without an address refuses a wrong
    argument (``checks``), and a word that is the name of a field of the game's records marks nothing (``fields``); both are only counted.
    """

    def __init__(self, tables: Tables):
        self.tables, self.rows, self.checks, self.fields = tables, [], 0, 0
        records = ast.parse((tables.runtime.folder / "structures.py").read_bytes())
        self.records = {item.target.id for node in records.body if isinstance(node, ast.ClassDef) for item in node.body if isinstance(item, ast.AnnAssign)}
        self.records |= {item.elts[0].value for node in records.body if isinstance(node, ast.Assign) for item in ast.walk(node)
                         if isinstance(item, ast.Tuple) and len(item.elts) > 1 and isinstance(item.elts[0], ast.Constant) and isinstance(item.elts[1], ast.Constant)
                         and isinstance(item.elts[0].value, str) and isinstance(item.elts[1].value, int)}
        self.callers: dict[str, list] = {}
        for (_, label), uses in tables.runtime.reach.defs.items():
            for bare, wide in uses if _IN_NAME.search(label.lower()) else ():
                for name in bare | wide:
                    self.callers.setdefault(name, []).append(label)
        for path in sorted(tables.runtime.folder.glob("*.py")):
            if not path.name.endswith("_audit.py"):
                self._module(path)

    def _place(self, text: str) -> int | None:
        return next((at for at in (int(hit, 16) for hit in _IN_TEXT.findall(text) + _IN_NAME.findall(text.lower())) if CODE_LOW <= at < CODE_HIGH), None)

    @staticmethod
    def _stop_addresses(node: ast.AST) -> list[ast.expr]:
        """What a node writes under ``stop_addr``: in a row of a dict, as an argument of that name, or into one place of a dict; a 0 is no stop."""
        if isinstance(node, ast.Dict):
            values = [value for key, value in zip(node.keys, node.values) if isinstance(key, ast.Constant) and key.value == "stop_addr"]
        elif isinstance(node, ast.keyword):
            values = [node.value] if node.arg == "stop_addr" else []
        elif isinstance(node, ast.Assign):
            values = [node.value for target in node.targets
                      if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and target.slice.value == "stop_addr"]
        else:
            values = []
        return [value for value in values if not (isinstance(value, ast.Constant) and not value.value)]

    def _module(self, path: Path) -> None:
        source = path.read_text(encoding="utf-8")
        lines = source.splitlines()

        def text(node):
            return "\n".join(lines[node.lineno - 1:node.end_lineno])

        def walk(node, around):
            for child in ast.iter_child_nodes(node):
                inside = around + [child] if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else around
                kind = own = None
                if isinstance(child, ast.Raise) and child.exc is not None:
                    raised = ast.unparse(child.exc.func if isinstance(child.exc, ast.Call) else child.exc)
                    own = self._place(text(child))
                    if own is not None or raised == "NotImplementedError" or "Stop" in raised:
                        kind = "stop"
                    else:
                        self.checks += 1
                elif stops := self._stop_addresses(child):
                    kind, own = "record", self._place("0x%08x" % stops[-1].value if isinstance(stops[-1], ast.Constant) and isinstance(stops[-1].value, int) else text(stops[-1]))
                else:
                    name = getattr(child, "id", None) or getattr(child, "arg", None) or getattr(child, "attr", None) or getattr(child, "name", None)
                    if isinstance(child, ast.Constant) and isinstance(child.value, str) and len(child.value) < 80:
                        name = child.value
                    if name in self.records and _OPEN_WORD.search(name):
                        self.fields += 1
                    elif isinstance(name, str) and _OPEN_WORD.search(name):
                        kind, own = "word", self._place(text(child))
                if kind:
                    self._add(path.stem, inside, child.lineno, kind, own, text)
                walk(child, inside)

        walk(ast.parse(source), [])

    def _add(self, module, inside, line, kind, own, text) -> None:
        place = own
        for said in ((node.name for node in reversed(inside)), (ast.get_docstring(node) or "" for node in reversed(inside)), (text(node) for node in reversed(inside)),
                     (label for node in reversed(inside) for label in sorted(self.callers.get(node.name, ())))):
            if place is None:
                place = next((at for at in map(self._place, said) if at is not None), None)
        self.rows.append(Marker(module, ".".join(node.name for node in inside), line, kind, own, self.tables.holder(place) if place is not None else None))

    def table(self) -> list[dict]:
        """The markers as rows, one for each definition, kind and address."""
        out: dict[tuple, int] = {}
        for row in self.rows:
            key = row.module, row.owner or "<module>", row.kind, "%08X" % row.address if row.address is not None else "", row.function or ""
            out[key] = out.get(key, 0) + 1
        return [dict(zip(STOP_COLUMNS, (*key, str(number)))) for key, number in sorted(out.items())]

    def differences(self, stops) -> list[str]:
        """The stops of the sources against the table that holds those which somebody has looked at."""
        if not stops or tuple(stops[0]) != STOP_COLUMNS:
            return ["the stop table is missing or has other columns"]
        was, now = ({tuple(row[name] for name in STOP_COLUMNS[:-1]): row["count"] for row in rows} for rows in (stops, self.table()))
        out = []
        for key in sorted(was.keys() | now.keys()):
            if was.get(key) != now.get(key):
                out.append("%s of %s.%s at %s: %s in the table, %s in the sources" % (key[2], key[0], key[1], key[3] or "no address", was.get(key, "0"), now.get(key, "0")))
        return out

    def faults(self, ledger: str) -> list[str]:
        """A marker without a ROM function must be named in the ledger."""
        out = {}
        for row in self.rows:
            if row.function is None and not re.search(r"`[^`]*\b%s\.py::%s`" % (row.module, re.escape(row.owner.rpartition(".")[2] or "<module>")), ledger):
                out.setdefault("%s.%s" % (row.module, row.owner or "<module>"), []).append(str(row.line))
        return ["a marker of the sources leads to no ROM function and to no line of the ledger: %s (line %s)" % (name, ", ".join(found[:6])) for name, found in sorted(out.items())]


def ledger_faults(ledger: str, tables: Tables) -> list[str]:
    """Every open entry names in backticks what it is about: a ROM address, a file of the repository or a definition of the package; for one
    that does not, one of its part in ``LEDGER_OWNERS`` answers."""
    names = {name.rpartition(".")[2] for name in tables.runtime.names} | {name for _, name in tables.runtime.reach.defs}

    def stands(text):
        for word in _LEDGER_NAME.findall(text):
            if any(CODE_LOW <= int(hit, 16) < CODE_HIGH for hit in _IN_TEXT.findall(word)) or word.rpartition(".")[2] in names or word.rpartition("::")[2] in names:
                return True
            file = word.split()[-1] if word.split() else ""
            if re.fullmatch(r"[\w./-]+\.(py|md|csv|jsonl)", file) and any((root / file).is_file() for root in (ROOT, ROOT / "docs", tables.runtime.folder)):
                return True
        return False

    out, part, lines, at = [], "", ledger.splitlines(), 0
    while at < len(lines):
        line = lines[at]
        if line.startswith("## "):
            part = line[3:].strip()
        elif line.startswith("- [ ] "):
            text = [line]
            while at + 1 < len(lines) and lines[at + 1].startswith("  "):
                at += 1
                text.append(lines[at])
            if not stands("\n".join(text)) and not LEDGER_OWNERS.get(part):
                out.append("the open entry of the ledger names no owner: %s: %s" % (part, line[6:46]))
        at += 1
    out += ["no owner of a part of the ledger stands any more: %s: %s" % (part, " ".join(names)) for part, names in LEDGER_OWNERS.items()
            if not any(any((root / name).is_file() for root in (ROOT, tables.runtime.folder)) if name.endswith(".py") else tables.stands(name) for name in names)]
    return out


# The sentences of the ledger that say numbers of the tables; ``#`` stands for a number, blanks and line ends do not count.
LEDGER_NUMBERS = {
    "functions": "共 # 个函数，每个字节归入",
    "classes": "已实现 #、并入调用者 #、呈现 #、运行库 #、硬件 #、不可达 #，待分类 #",
    "places": "共 # 处，每处有读者、写者和 Python 名；其中规则 #、存档 #",
    "blocks": "逐块定性的 # 个基本块都有结论：规则 #、显示 #、不可达 #、ROM 不返回 #",
    "proofs": "`branch_cases.jsonl` # 块，`new_game_audit.py` # 块，`key_waits_audit.py` # 块，`panel_text_audit.py` # 块，`battle_rom_cases_audit.py` # 块",
    "cases": "`branch_cases_audit.py` 的 # 行 ROM 记录守住 # 个基本块",
    "limits": "带 `holds` 的 # 行有 # 个界值标记，分在 # 处比较上",
    "reach": "`docs/ROM_SCENARIO_REACH.csv` 的 # 行",
    "sweep": "`rule_sweep.csv` 的 # 行把 # 条规则",
    "questions": "固定 # 次运行中 # 处提问",
}


def ledger_numbers(ledger: str, tables: Tables) -> list[str]:
    """A sentence of ``LEDGER_NUMBERS`` that is gone, or that says another number than the tables hold."""
    kinds, places = Counter(row["class"] for row in tables.functions), Counter(row["class"] for row in tables.data)
    verdicts = Counter(row["verdict"] for row in tables.branches)
    proofs = Counter(row["evidence"].partition("：")[0] for row in tables.branches if row["verdict"] == "rule")
    marks = [mark for line in tables.limits for mark in line]
    sweep, words = (read_table(tables.runtime.folder / name) for name in ("rule_sweep.csv", "question_words.csv"))
    held = {
        "functions": (len(tables.functions),),
        "classes": tuple(kinds[kind] for kind in ("implemented", "inlined", "presentation", "library", "hardware", "dead")) + (kinds["open"] + kinds["partial"],),
        "places": (len(tables.data), places["rule"], places["saved"]),
        "blocks": (len(tables.branches), *(verdicts[verdict] for verdict in ("rule", "display", "dead", "endless"))),
        "proofs": tuple(proofs[name] for name in ("branch_cases", "new_game_audit", "key_waits_audit", "panel_text_audit", "battle_rom_cases_audit")),
        "cases": (len(tables.cases or ()), len(set().union(*(tables.cases or {}).values()))),
        "limits": (len(tables.limits), len(marks), len({mark.partition(":")[0] for mark in marks})),
        "reach": (len(read_table(ROOT / "docs" / "ROM_SCENARIO_REACH.csv")),),
        "sweep": (len(sweep), len({row["rule"] for row in sweep})),
        "questions": (len(words), sum(len(row["questions"].split()) for row in words)),
    }
    text, out = re.sub(r"\s+", "", ledger), []
    for name, sentence in LEDGER_NUMBERS.items():
        said = re.search(re.escape(re.sub(r"\s+", "", sentence)).replace(re.escape("#"), r"(\d+)"), text)
        if said is None:
            out.append("the ledger does not say any more: %s" % sentence)
        elif tuple(map(int, said.groups())) != held[name]:
            out.append("the ledger says %s, the tables hold %s: %s" % (" ".join(said.groups()), " ".join(map(str, held[name])), sentence))
    return out


class Audit:
    """What comes out of the ROM and the sources together."""

    def __init__(self, code: CodeMap, runtime: Runtime, kept: dict | None = None):
        self.map, self.runtime = code, runtime
        self.effects = Effects(self.map)
        self.program = Program(self.map, self.effects)
        self.classes = Classes(self.program, self.runtime, kept or {})
        self.holders = Holders(self.classes, memory_places(), read_table(WORK_TABLE), importlib.import_module("rom_free_csv_runtime.console_memory").LEFT_OUT)
        self.data = Data(self.classes, self.holders)

    def bytes(self) -> dict[str, int]:
        """Every byte of the executable area by class; what is neither used nor padding is ``unexplained``."""
        out: dict[str, int] = {}
        for kind in self.map.kinds().values():
            out[kind] = out.get(kind, 0) + 2
        for low, high in self.map.gaps():
            kind = "padding" if all(self.map.h(at) in (0, 0x46C0) for at in range(low, high, 2)) else "unexplained"
            out[kind] = out.get(kind, 0) + high - low
        return out

    def faults(self) -> list[str]:
        """What is wrong without looking at a table."""
        out = []
        for low, high in self.map.gaps():
            if any(self.map.h(at) not in (0, 0x46C0) for at in range(low, high, 2)):
                out.append("bytes without a class %08X..%08X" % (low, high))
        out += ["cannot follow %08X: %s" % (start, item.faults[0][1]) for start, item in self.map.functions.items() if item.faults]
        # a rule may read a block by its address, and a field of a block or of a record by its offset
        blocks = [(address, address + size, holder.partition(".")[2]) for address, size, holder in self.holders.blocks if holder.startswith(("state.", "battle."))]
        used = [(first, end) for first, end, name in blocks if name in self.runtime.stored or any(first <= at < end for at in self.runtime.numbers)]
        out += ["structures.py names %s, and nobody uses it" % name for first, end, name in blocks if not any(low <= first and end <= high for low, high in used)]
        return out + self.holders.faults()

    def branch_faults(self, branches) -> list[str]:
        """The table of the blocks against the code: every row is a block of its function; a function that no recording has entered has all its blocks there."""
        out, given = [], {}
        for row in branches:
            given.setdefault(int(row["function"], 16), set()).add(int(row["address"], 16))
        for start, blocks in sorted(given.items()):
            if start in self.map.functions:  # the tables among themselves have named one that is none
                out += ["no block of %08X begins at %08X" % (start, block) for block in sorted(blocks - set(self.map.blocks(start)))]
        every = set().union(*given.values()) if given else set()
        for row in self.classes.rows.values():
            if row["class"] != "dead" and not row["equal_runs"]:
                missing = [block for block in self.map.blocks(int(row["address"], 16)) if block not in every]
                if missing:
                    out.append("no recording has entered %s and blocks have no verdict: %s" % (row["address"], _few(missing)))
        return out + self.draw_faults(branches) + self.state_faults(branches) + self.flow_faults({int(row["address"], 16): row["verdict"] for row in branches})

    def draw_faults(self, branches) -> list[str]:
        """A block of a picture, a sound or a key that draws random numbers moves the seed: its evidence, or the
        note of its function, has to say what becomes of the draws."""
        out, drawing, graphs = [], self.program.above(set(GENERATOR)), {}
        for row in branches:
            block, start = int(row["address"], 16), int(row["function"], 16)
            if row["verdict"] != "display" or start not in self.map.functions or self.map.functions[start].arm:
                continue
            if start not in graphs:
                graphs[start] = self.map.flow(start)
            targets = [target for target in graphs[start][block][2] if target in drawing] if block in graphs[start] else []
            if targets and DRAWS_WORD not in row["evidence"] + self.classes.rows[start]["note"]:
                out.append("block %s of %s is called display, but draws through %s, and nothing says what becomes of the draws"
                           % (row["address"], row["function"], _few(targets)))
        return out

    def state_faults(self, branches) -> list[str]:
        """A block of a picture, a sound or a key leaves the saved state alone, at the addresses that a caller hands over too; where it
        reaches a writer, its evidence, or the note of its function, has to say what becomes of the state."""
        out, p, blocks, graphs = [], self.program, {}, {}
        for row in branches:
            block, start = int(row["address"], 16), int(row["function"], 16)
            if row["verdict"] != "display" or start not in p.live or self.map.functions[start].arm:
                continue
            if start not in blocks:
                blocks[start], graphs[start] = {}, self.map.flow(start)
                order = self.map.blocks(start)
                for atom, site in p.effects.of[start].writes:
                    cells = p.given.get((start, atom), set()) if atom[0] in "ad" else p._cells({(atom, site)})
                    blocks[start].setdefault(order[bisect.bisect_right(order, site) - 1], set()).update(cell for cell in cells if in_state(cell) and cell != SEED)
            cells = blocks[start].get(block)
            if cells:
                out.append("block %s of %s is called display, but writes the saved state at %s" % (row["address"], row["function"], _few(cells)))
            targets = [target for target in graphs[start][block][2] if target in self.classes.state] if block in graphs[start] else []
            if targets and STATE_WORD not in row["evidence"] + self.classes.rows[start]["note"]:
                out.append("block %s of %s is called display, but reaches a writer of the saved state through %s, and nothing says what becomes of it"
                           % (row["address"], row["function"], _few(targets)))
        return out

    def flow_faults(self, verdicts: dict[int, str]) -> list[str]:
        """The verdicts against the branches and calls: a block lives when a recording ran it (it has no verdict) or its verdict is not dead."""
        out, called = [], {}
        pointed = {target for _, target in self.map.data_pointers} | {value & ~1 for item in self.map.functions.values() for value in item.pools.values()}
        pointed |= {target for item in self.map.functions.values() for _, target in item.tails}
        live = {start for start, row in self.classes.rows.items() if row["class"] != "dead" and not self.map.functions[start].arm}
        for start in sorted(live):
            graph, front = self.map.flow(start), {}
            for block, (ways, _, calls) in graph.items():
                for way in ways:
                    front.setdefault(way, []).append(block)
                for target in calls:
                    called.setdefault(target, []).append(block)
            for block, (ways, whole, calls) in graph.items():
                if verdicts.get(block) == "dead":
                    continue
                if whole and ways and verdicts.get(block) != "endless" and all(verdicts.get(way) == "dead" for way in ways):
                    out.append("block %08X of %08X lives, but goes only to dead blocks: %s" % (block, start, _few(ways)))
                if block != start and all(verdicts.get(one) == "dead" for one in front.get(block, ())):
                    out.append("block %08X of %08X lives, but only dead blocks lead to it: %s" % (block, start, _few(front.get(block, ()))))
                out += ["block %08X of %08X lives and calls %08X, whose entry is called dead" % (block, start, target) for target in calls if verdicts.get(target) == "dead"]
        for start in sorted(live - pointed):
            if verdicts.get(start) != "dead" and called.get(start) and all(verdicts.get(block) == "dead" for block in called[start]):
                out.append("the entry of %08X lives, but only dead blocks call it: %s" % (start, _few(called[start])))
        return out

    def differences(self, functions, data) -> list[str]:
        """The tables against what comes out now."""
        out = []
        old = {row["address"]: row for row in functions}
        for address, row in ((row["address"], row) for row in self.classes.rows.values()):
            was = old.pop(address, None)
            if was is None:
                out.append("function missing in the table: %s" % address)
                continue
            out += ["%s %s: table %r, now %r" % (address, name, was[name], row[name]) for name in FACTS if was[name] != row[name]]
            if (was["class"], was["proof"]) != (row["class"], row["proof"]):
                out.append("%s class: table %s/%s, now %s/%s" % (address, was["class"], was["proof"], row["class"], row["proof"]))
            elif row["proof"] != "read" and was["owner"] != row["owner"]:
                out.append("%s owner: table %r, now %r" % (address, was["owner"], row["owner"]))
        out += ["no such function: %s" % address for address in old]
        places = {row["address"]: row for row in data}
        for row in self.data.rows:
            was = places.pop(row["address"], None)
            if was is None:
                out.append("place missing in the data table: %s" % row["address"])
            else:
                out += ["%s %s: data table %r, now %r" % (row["address"], name, was.get(name), row[name]) for name in ("kind", "bytes", "class", "readers", "writers", "held_by") if was.get(name) != row[name]]
        out += ["no such place: %s" % address for address in places]
        return out

    def show(self, start: int) -> None:
        if start not in self.map.functions:
            owner = self.map.owner.get(start)
            print("%08X is no function start%s" % (start, "; inside %08X" % owner if owner else ""))
            return
        p, item, row = self.program, self.map.functions[start], self.classes.rows[start]
        for name, value in row.items():
            print("%-10s %s" % (name, value))
        print("found      %s" % self.map.why[start])
        print("callers    " + " ".join("%08X" % at for at in sorted(p.callers[start])))
        print("calls      " + " ".join("%08X" % at for at in sorted(p.calls[start])))
        for label, cells in (("reads", p.reads[start]), ("writes", p.writes[start])):
            print("%-10s %s" % (label, " ".join("%08X%s" % (cell, "*" if in_state(cell) else "") if cell != -1 else "unknown" for cell in sorted(cells))))
        for word in sorted(set(item.pools.values())):
            if CODE_HIGH <= word < BASE + len(self.map.rom) and self.data.text(word):
                print("text       %08X %s" % (word, self.data.text(word).replace("\n", "/")))
        print("python     " + "; ".join("%s:%d %s" % (module, line, name) for module, name, line, _ in self.runtime.defs.get(start, ())))


def executed(files) -> set[int]:
    """Every halfword that one of the recordings ran."""
    out: set[int] = set()
    for name in files:
        for line in Path(name).read_text(encoding="ascii").splitlines():
            if line.strip():
                start, size = (int(word, 16) for word in line.split())
                out.update(range(start & ~1, (start & ~1) + max(size, 2), 2))
    return out


def unseen(audit: Audit, branches, ran: set[int]) -> list[str]:
    """Blocks of live functions that neither a recording nor the table of the blocks holds, and dead ones that a recording holds."""
    given = {int(row["address"], 16) for row in branches}
    out = ["block %s is called %s, but a recording ran it" % (row["address"], row["verdict"]) for row in branches if row["verdict"] == "dead" and int(row["address"], 16) in ran]
    for start, row in audit.classes.rows.items():
        if row["class"] != "dead":
            missing = [block for block in audit.map.blocks(start) if block not in ran and block not in given]
            if missing:
                out.append("blocks of %08X ran in no recording and have no verdict: %s" % (start, _few(missing)))
    return out


def show_marks(markers: Markers, code: CodeMap | None, branches) -> None:
    """Every marker with the verdict of the block that its address lies in."""
    verdicts = {int(row["address"], 16): row["verdict"] for row in branches}
    for row in markers.rows:
        said = ""
        if code is not None and row.address is not None and row.address in code.owner:
            blocks = code.blocks(code.owner[row.address])
            said = verdicts.get(blocks[bisect.bisect_right(blocks, row.address) - 1], "ran")
        kind = markers.tables.known[row.function]["class"] if row.function else "ledger"
        print("%s.py:%d %s %s %s %s %s" % (row.module, row.line, row.kind, "%08X" % row.address if row.address else "-", row.function or "-", kind, " ".join((said, row.owner)).strip()))


def main() -> int:
    try:
        return run()
    except gba_local_files.LocalFileMissing as missing:
        return gba_local_files.finish("gba_rom_coverage_audit", "", (gba_local_files.left_out("the functions and data of the ROM against the sources", missing),), ())


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rom", type=Path, help="another place of the local ROM")
    parser.add_argument("--forbid-rom", action="store_true", help="check as if there were no ROM; opening one is an error")
    parser.add_argument("--write", action="store_true", help="write the tables under docs/ (recorded classes, notes and verdicts are kept) and enter the stops of the sources")
    parser.add_argument("--runs", nargs="+", metavar="FILE", help="count equal_runs from these files of executed blocks, and look for blocks without a verdict")
    parser.add_argument("--show", nargs="+", metavar="ADDRESS", help="print everything known about functions")
    parser.add_argument("--open", action="store_true", help="list what is open or partial, definitions that no game reaches, and the rules no compared recording has entered")
    parser.add_argument("--marks", action="store_true", help="list every stop and every pending word of the sources with its ROM function")
    options = parser.parse_args()
    if options.forbid_rom:
        forbid_gba_rom("gba_rom_coverage_audit.py --forbid-rom")
    code = None if options.forbid_rom else load(options.rom)
    if code is None and (options.write or options.runs or options.show):
        parser.error("--write, --runs and --show need the ROM image beside the repository")
    runtime = Runtime(ROOT / "rom_free_csv_runtime")
    functions, data, branches = (read_table(path) if path.exists() else [] for path in (FUNCTION_TABLE, DATA_TABLE, BRANCH_TABLE))
    audit = None
    if code is not None:
        kept = recorded(functions)
        if options.runs:
            counted = count_runs(code, options.runs)
            for start in kept.keys() | counted.keys():
                kept.setdefault(start, {"note": ""})["equal_runs"] = str(counted.get(start, ""))
        audit = Audit(code, runtime, kept)
        counted_verdicts = count_verdicts(branches)
        for row in audit.classes.rows.values():
            row["unrun"] = counted_verdicts.get(row["address"], "")
    if options.show:
        for word in options.show:
            audit.show(int(word, 16))
        return 0
    if options.write:
        rows, places = list(audit.classes.rows.values()), audit.data.rows
    else:
        rows, places = functions, data
    if options.open:
        for start, found in sorted(runtime.idle.items()):
            print("%08X" % start, "defined, but no game reaches it:", " ".join("%s.%s:%d" % (module, name, line) for module, name, line, _ in found))
        for row in rows:
            if row["class"] in ("open", "partial"):
                print(row["address"], row["size"], row["class"], row["owner"], row["note"])
        for row in rows:
            if row["class"] == "implemented" and not row["equal_runs"] and (row["state"] or row["draws"]):
                print(row["address"], row["size"], "not entered in a compared recording:", row["owner"])
        return 0
    tables = Tables(rows, places, branches, runtime)
    if options.write:
        tables.renew()
    faults = tables.faults()
    if faults and not tables.known:
        return gba_local_files.finish("gba_rom_coverage_audit", "", (), faults)
    markers = Markers(tables)
    if options.marks:
        show_marks(markers, code, branches)
        return 0
    if audit is not None:
        print("executable bytes: " + ", ".join("%s %d" % item for item in sorted(audit.bytes().items())))
        faults += audit.faults() + audit.branch_faults(branches)
        if options.runs:
            faults += unseen(audit, branches, executed(options.runs))
        if not options.write:
            faults += audit.differences(functions, data)
    ledger = LEDGER.read_text(encoding="utf-8")
    faults += markers.faults(ledger) + ledger_faults(ledger, tables) + ledger_numbers(ledger, tables)
    if not options.write:
        faults += markers.differences(read_table(STOP_TABLE) if STOP_TABLE.exists() else [])

    def counted_by(items) -> dict:
        out: dict = {}
        for item in items:
            out[item] = out.get(item, 0) + 1
        return dict(sorted(out.items()))

    print("functions: %d" % len(rows))
    for (kind, proof), number in counted_by((row["class"], row["proof"]) for row in rows).items():
        print("  %-13s %-12s %5d" % (kind, proof, number))
    print("data places: %d (%s)" % (len(places), ", ".join("%s %d" % item for item in counted_by(row["class"] for row in places).items())))
    print("blocks without a recording: %d (%s)" % (len(branches), ", ".join("%s %d" % item for item in counted_by(row["verdict"] for row in branches).items())))
    print("markers of the sources: %d (%s), besides %d checks of arguments and %d names of fields" % (len(markers.rows), ", ".join("%s %d" % item for item in counted_by(row.kind for row in markers.rows).items()), markers.checks, markers.fields))
    if audit is not None:
        held: dict[str, int] = {}
        for holder in audit.holders.of.values():
            kind = holder.split(" ")[0].split(".")[0] if holder.startswith(("state.", "battle.", "officer.", "city.", "force.", "window ", "call ")) else "words" if holder else "nobody"
            held[kind] = held.get(kind, 0) + 1
        print("RAM cells of the rules and of the save: %d (%s)" % (len(audit.holders.of), ", ".join("%s %d" % item for item in sorted(held.items()))))
    left = [gba_local_files.LeftOut(line, line, "a file of the runtime folder") for line in tables.left_out]
    if audit is None:
        left.insert(0, gba_local_files.left_out("whether the list of the functions is complete, their sizes, effects, callers and calls, kinds, sizes and users of the places, classes of the places, the bytes of the area, the starts of the blocks and their verdicts against the branches", gba_local_files.rom_missing()))
    if options.write:
        write_table(FUNCTION_TABLE, COLUMNS, rows)
        write_table(DATA_TABLE, DATA_COLUMNS, places)
        write_table(BRANCH_TABLE, BRANCH_COLUMNS, branches)
        write_table(STOP_TABLE, STOP_COLUMNS, markers.table())
    checked = "%d functions, %d data places, %d blocks without a recording, open=%d" % (len(rows), len(places), len(branches), sum(row["class"] in ("open", "partial") for row in rows))
    return gba_local_files.finish("gba_rom_coverage_audit", checked, left, faults)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_rom_coverage_audit", main))
