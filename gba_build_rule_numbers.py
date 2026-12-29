#!/usr/bin/env python3
"""Make ``rom_free_csv_runtime/rom_numbers.csv`` and ``rule_numbers.csv``: the numbers in the code of the ROM, and how the rules hold them.

    gba_build_rule_numbers.py            both tables again; prints what is new in rule_numbers.csv
    gba_build_rule_numbers.py --check    compares rom_numbers.csv with the ROM, writes nothing
    gba_build_rule_numbers.py ADDRESS    the numbers of one function of the ROM

It needs the ROM beside the repository.  ``rom_free_csv_runtime/rule_numbers_audit.py`` says what the letters mean and compares.
Every new line of ``rule_numbers.csv`` is a number that the code of the ROM does not have in that place: read the ROM there.
"""
from __future__ import annotations

import argparse
import ast
import csv
import io
import re
import struct
import sys
from pathlib import Path

import gba_local_files
from gba_rom_machine import BASE, CODE_END, Code, find_rom

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "rom_free_csv_runtime"))
import rule_numbers_audit as audit  # noqa: E402

ALL = 0xFFFFFFFF
BEHIND = {0x2: 0, 0x3: 0, 0x8: 1, 0x9: 1, 0xA: 0, 0xB: 0, 0xC: 1, 0xD: 1}  # condition -> the first number above the limit: N or N + 1
CASTS = (16, 24)
LONGEST = 0x8000  # no function of the ROM is longer


def signed(value: int, bits: int = 32) -> int:
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> bits - 1 else value


class Numbers:
    """The numbers of one function, in the order of its code, with the constants followed through the registers."""

    def __init__(self, rom: bytes, code: Code) -> None:
        self.rom, self.starts, self.target = rom, code.starts, code.target

    def half(self, at: int) -> int:
        return struct.unpack_from("<H", self.rom, at - BASE)[0]

    def word(self, at: int) -> int:
        return struct.unpack_from("<I", self.rom, at - BASE)[0]

    def walk(self, address: int) -> tuple[list[int], set[int], dict[int, int]]:
        """The instructions that run, the places that are jumped to, and the jumps through a table: place -> number of cases."""
        todo, seen, targets, tables, end = [address], set(), set(), {}, min(address + LONGEST, BASE + len(self.rom) - 4)
        while todo:
            at = todo.pop()
            while address <= at < end and at not in seen:
                seen.add(at)
                op = self.half(at)
                if op & 0xF000 == 0xD000 and op >> 8 & 15 < 14:
                    targets.add(at + 4 + 2 * signed(op & 0xFF, 8))
                    todo.append(at + 4 + 2 * signed(op & 0xFF, 8))
                elif op & 0xF800 == 0xE000:
                    at += 4 + 2 * signed(op & 0x7FF, 11)
                    targets.add(at)
                    continue
                elif op & 0xF800 == 0xF000:
                    at += 4
                    continue
                elif op & 0xFF87 == 0x4700 or op & 0xFF00 == 0xBD00 or op == 0x46F7:  # bx, pop pc, mov pc lr
                    break
                elif op & 0xFF87 == 0x4687:  # mov pc, r: a table of places behind it
                    table, first, tables[at] = self.cases(at), end, 0
                    while table < first and address <= self.word(table) < end:
                        target = self.word(table)
                        first = min(first, target) if target > table else first
                        targets.add(target)
                        todo.append(target)
                        tables[at] += 1
                        table += 4
                    break
                at += 2
        return sorted(seen), targets, tables

    def cases(self, at: int) -> int:
        """The table of the ``mov pc`` at ``at``: the address that the code has loaded just before."""
        for place in range(at - 2, at - 18, -2):
            op = self.half(place)
            if op & 0xF800 == 0x4800:
                table = self.word(((place + 4) & ~3) + (op & 0xFF) * 4)
                if at < table < at + 0x200:
                    return table
        raise LookupError(f"0x{at:08X}: no table of the jump found")

    def of(self, address: int) -> list[str]:
        places, targets, tables = self.walk(address)
        out: list[str] = []
        regs: dict[int, tuple] = {}  # register -> base (None: a constant), factor, addend, (left shift, what was shifted)
        stack: dict[int, int] = {}  # slot -> constant, for the call that follows
        asked, last, tick = None, None, 0

        def say(letter: str, *numbers: int) -> None:
            word = letter + ":".join(str(number) for number in numbers)
            if out[-1:] != [word]:
                out.append(word)

        def fresh() -> tuple:
            nonlocal tick
            tick += 1
            return tick, 1, 0, None

        def get(reg: int) -> tuple:
            if reg not in regs:
                regs[reg] = fresh()
            return regs[reg]

        def constant(reg: int) -> int | None:
            base, _factor, add, _cut = get(reg)
            return add & ALL if base is None else None

        def put(reg: int, base, factor: int, add: int) -> None:
            regs[reg] = base, factor, add, None
            if base is None:
                say("K", signed(add))
                if add & 1 and add - 1 in self.starts:  # a function that is handed to another
                    out.append(f"C{add - 1:08X}")
            else:
                if factor not in (0, 1):
                    say("F", factor)
                if add:
                    say("A", add)

        def compared(left: tuple, right: tuple) -> tuple:
            if right[0] is None:
                return right[2] & ALL, 0 if left[0] is None else left[2], False
            return (left[2] & ALL, right[2], True) if left[0] is None else (None, 0, False)

        def limits(cond: int) -> None:
            number, add, turned = asked
            if number is None:  # two registers
                say("T", cond if cond in (0, 1) else 2 if BEHIND.get(cond) == 0 else 3)
                return
            for value in dict.fromkeys((signed(number), signed(number) - add)):
                if cond in BEHIND:
                    say("L", value + (1 - BEHIND[cond] if turned else BEHIND[cond]))
                else:
                    say("EN"[cond] if cond in (0, 1) else "L", value)
            if add and cond in (0x2, 0x3, 0x8, 0x9):  # a range: x - a <= n
                say("L", -add)

        for at in places:
            if at != last or at in targets:
                if at == last and 0 in regs and constant(0) is not None:
                    say("R", signed(constant(0)))
                regs, stack, asked = {}, {}, asked if at == last else None
            op = self.half(at)
            last = at + (4 if op & 0xF800 == 0xF000 else 2)
            rd, rs = op & 7, op >> 3 & 7
            if (op & 0xF800 == 0xE000 or op & 0xFF87 == 0x4700 or op & 0xFE00 == 0xBC00 or op & 0xFF80 == 0xB000) and 0 in regs and constant(0) is not None:
                say("R", signed(constant(0)))
            if op & 0xF000 == 0xD000 and op >> 8 & 15 < 14:
                if asked is not None:
                    limits(op >> 8 & 15)
            elif op & 0xE000 == 0x0000 and op & 0x1800 != 0x1800:  # lsls lsrs asrs
                right, by = op >> 11 & 3, op >> 6 & 31
                base, factor, add, cut = get(rs)
                if not right:
                    if base is None:
                        put(rd, None, 0, add << by & ALL)
                    elif by:
                        if by not in CASTS:
                            say("S", by)
                            if factor != 1:
                                say("F", factor << by)
                            if add:
                                say("A", add << by)
                        regs[rd] = base, factor << by, add << by, (by, get(rs))
                    else:
                        regs[rd] = get(rs)
                elif base is None:
                    by = by or 32
                    put(rd, None, 0, (add & ALL) >> by if right == 1 else signed(add) >> by)
                elif cut and cut[0] == (by or 32):
                    regs[rd] = cut[1]  # a cast
                    say("M", ALL >> (by or 32))
                elif cut and cut[0] > (by or 32):
                    base, factor, add, _cut = cut[1]
                    more = cut[0] - by
                    say("S", more)
                    regs[rd] = base, factor << more, add << more, None
                    if factor != 1:
                        say("F", factor << more)
                    if add:
                        say("A", add << more)
                else:
                    by = by or 32
                    say("S", by - (cut[0] if cut else 0))
                    if cut:
                        say("M", ALL >> by)
                        say("M", (ALL >> by) << by - cut[0] & ALL >> cut[0])
                    regs[rd] = fresh()
            elif op & 0xF800 == 0x1800:  # adds subs
                other = (None, 0, op >> 6 & 7, None) if op & 0x400 else get(op >> 6 & 7)
                sign = -1 if op & 0x200 else 1
                base, factor, add, _cut = get(rs)
                if op & 0x400 and not other[2]:
                    regs[rd] = get(rs)
                elif other[0] is None:
                    if add or base is None:
                        say("A", sign * signed(other[2]))
                    put(rd, base, factor, add + sign * signed(other[2]))
                elif base is None:
                    put(rd, other[0], sign * other[1], signed(add) + sign * other[2])
                elif other[0] == base:
                    put(rd, base if factor + sign * other[1] else None, factor + sign * other[1], add + sign * other[2])
                else:
                    regs[rd] = fresh()
            elif op & 0xE000 == 0x2000:  # movs cmp adds subs with a number
                kind, reg, number = op >> 11 & 3, op >> 8 & 7, op & 0xFF
                if kind == 0:
                    put(reg, None, 0, number)
                elif kind == 1:
                    asked = number, get(reg)[2] if get(reg)[0] is not None else 0, False
                else:
                    base, factor, add, _cut = get(reg)
                    number = number if kind == 2 else -number
                    if add or base is None:
                        say("A", number)
                    put(reg, base, factor, add + number)
            elif op & 0xFC00 == 0x4000:
                kind = op >> 6 & 15
                mine, other = (None if kind in (9, 15) else constant(rd)), constant(rs)
                if kind == 10:
                    asked = compared(get(rd), get(rs))
                elif kind == 8:
                    asked = 0, 0, False
                    for number in (mine, other):
                        if number is not None:
                            say("M", number)
                elif kind == 9:
                    base, factor, add, _cut = get(rs)
                    put(rd, base, -factor, -add)
                elif kind == 15 and other is not None:
                    put(rd, None, 0, ~other)
                elif kind == 13 and (mine is not None or other is not None):
                    number, base = (other, get(rd)) if other is not None else (mine, get(rs))
                    put(rd, base[0], base[1] * signed(number), base[2] * signed(number))
                    say("F", signed(number))
                elif kind in (0, 1, 12, 14):
                    for number in (mine, other):
                        if number is not None:
                            say("M", number)
                    if mine is not None and other is not None:
                        put(rd, None, 0, {0: mine & other, 12: mine | other, 1: mine ^ other, 14: mine & ~other}[kind])
                    else:
                        regs[rd] = fresh()
                else:
                    regs[rd] = fresh()
            elif op & 0xFC00 == 0x4400:
                kind, rd, rs = op >> 8 & 3, op & 7 | op >> 4 & 8, op >> 3 & 15
                if at in tables:
                    say("J", -asked[1], tables[at])
                elif kind == 1:
                    asked = compared(get(rd), get(rs))
                elif kind == 2:
                    regs[rd] = get(rs)
                elif kind == 0:
                    (base, factor, add, _cut), other = get(rd), get(rs)
                    if other[0] is None:
                        put(rd, base, factor, add + signed(other[2]))
                    elif other[0] == base:
                        put(rd, base, factor + other[1], add + other[2])
                    else:
                        regs[rd] = fresh()
            elif op & 0xF800 == 0x4800:
                put(op >> 8 & 7, None, 0, self.word(((at + 4) & ~3) + (op & 0xFF) * 4))
            elif op & 0xF000 == 0x5000:
                if op & 0x0800 or op & 0x0E00 == 0x0600:
                    regs[rd] = fresh()
            elif op & 0xE000 == 0x6000 or op & 0xF000 == 0x8000:
                size = 2 if op & 0xF000 == 0x8000 else 1 if op & 0x1000 else 4
                base, _factor, add, _cut = get(rs)
                offset = (op >> 6 & 31) * size
                say("O", offset + (signed(add) if base is not None else 0), size)
                if base is None:
                    say("O", (add & ALL) + offset, size)
                elif add:
                    say("O", offset, size)
                if op & 0x0800:
                    regs[rd] = fresh()
            elif op & 0xF000 == 0x9000:
                if op & 0x0800:
                    regs[op >> 8 & 7] = fresh()
                else:
                    stack.pop(op & 0xFF, None)
                    if constant(op >> 8 & 7) is not None:
                        stack[op & 0xFF] = constant(op >> 8 & 7)
            elif op & 0xF000 == 0xA000:
                regs[op >> 8 & 7] = fresh()
            elif op & 0xF800 == 0xF000:
                target = self.target(at)
                if target is not None:
                    out.append(f"C{target:08X}")
                    out.extend(f"P{signed(constant(reg))}" for reg in range(4) if reg in regs and constant(reg) is not None)
                    out.extend(f"P{signed(stack[slot])}" for slot in sorted(stack) if slot < 6)
                for reg in (0, 1, 2, 3, 12):
                    regs.pop(reg, None)
            elif op & 0xF600 == 0xB400 and op & 0x0800:
                for reg in range(8):
                    if op >> reg & 1:
                        regs.pop(reg, None)
        return out


def named() -> set[int]:
    """The addresses that the functions of the rules carry."""
    found = set()
    for stem in audit.modules():
        found.update(address for _name, addresses, _node in audit.functions(stem, *audit.parsed(stem)) for address in addresses)
    return found


def rom_table(reader: Numbers) -> str:
    """The functions that the rules name and those that these call, two calls deep."""
    rows, now = {}, named()
    for _depth in range(3):
        more = set()
        for address in sorted(one for one in now - rows.keys() if BASE < one < CODE_END and one % 2 == 0):
            rows[address] = reader.of(address)
            more.update(int(word[1:], 16) for word in rows[address] if word[0] == "C")
        now = more
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows([("address", "numbers"), *((f"{address:08X}", " ".join(row)) for address, row in sorted(rows.items()))])
    return out.getvalue()


def beside() -> dict[str, tuple[int, ...]]:
    """For the functions of the rules whose name has no address of a ROM function: those functions of their callers that have the most of the numbers which their own text's functions do not have."""
    own, nodes, users = {}, {}, {}
    for stem in audit.modules():
        for name, addresses, node in audit.functions(stem, *audit.parsed(stem)):
            own[name], nodes[name] = tuple(one for one in addresses if one in audit.rom()), node
            for sub in ast.walk(node):
                word = sub.id if isinstance(sub, ast.Name) else sub.attr if isinstance(sub, ast.Attribute) else ""
                if word:
                    users.setdefault(word, {})[name] = None
    out = {}
    for name, node in nodes.items():
        if any(one in audit.rom() for one in audit.addresses_in(name)) or not isinstance(node, ast.FunctionDef):
            continue
        parts = name.split(":")[1].split(".")
        found, seen, now = {}, {name}, [parts[-2] if parts[-1] == "__init__" else parts[-1]]
        while now and len(seen) < 400:
            callers = [one for word in now for one in users.get(word, ()) if one not in seen]
            seen.update(callers)
            found.update((address, None) for one in callers for address in own[one])
            now = [one.split(":")[1].split(".")[-1] for one in callers if not own[one]]
        wanted = {(one.use, one.value, one.address) for one in audit.used(node, []) if not (one.use == "mask" and one.value in audit.WIDTHS)}
        gains = {address: {key for key in wanted if any(audit.fits(*key, item) for item in set(audit.code_of((address,), frozenset((address,)))))} for address in sorted({*found, *own[name]})}
        wanted = wanted.difference(*(gains.pop(address) for address in own[name]))
        gains = {address: keys & wanted for address, keys in gains.items()}
        chosen: list[int] = []
        while gains and len(chosen) < 3:
            best = max(gains, key=lambda address: (len(gains[address]), -address))
            if not gains[best]:
                break
            chosen.append(best)
            held = gains.pop(best)
            gains = {address: keys - held for address, keys in gains.items()}
        out[name] = tuple(chosen)
    return out


def rule_table() -> tuple[str, int]:
    """rule_numbers.csv for the rules as they are."""
    audit.rom.cache_clear()
    homes = beside()
    rules = [rule for stem in audit.modules() for rule in audit.read_module(stem, homes)]
    held = audit.table() if audit.RULES.exists() else {}
    for line in (line for rule in rules for line in audit.check(rule, held)) if held else ():
        print(line)
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows([
        ("function", "beside", *audit.COUNTS, "apart"), *((rule.name, " ".join(f"{one:08X}" for one in homes.get(rule.name, ())), *rule.counts, audit.words_of(rule.apart)) for rule in rules if rule.counts != audit.NOTHING or rule.apart)])
    return out.getvalue(), len(rules)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("address", nargs="?", type=lambda text: int(text, 16))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        rom = find_rom().read_bytes()
    except gba_local_files.LocalFileMissing as missing:
        return gba_local_files.finish("gba_build_rule_numbers", "", (gba_local_files.left_out("the numbers of the ROM", missing),), ())
    reader = Numbers(rom, Code(rom))
    if args.address:
        print(" ".join(reader.of(args.address)))
        return gba_local_files.finish("gba_build_rule_numbers", f"0x{args.address:08X} read", (), ())
    text = rom_table(reader)
    count = text.count("\n") - 1
    if args.check:
        same = audit.ROM.read_text(encoding="utf-8") == text
        return gba_local_files.finish("gba_build_rule_numbers", f"{count} functions of the ROM", (), () if same else (f"{audit.ROM.name} is not what the ROM says",))
    audit.ROM.write_text(text, encoding="utf-8", newline="\n")
    rules, many = rule_table()
    audit.RULES.write_text(rules, encoding="utf-8", newline="\n")
    return gba_local_files.finish("gba_build_rule_numbers", f"{count} functions of the ROM and {many} functions of the rules written", (), ())


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_build_rule_numbers", main))
