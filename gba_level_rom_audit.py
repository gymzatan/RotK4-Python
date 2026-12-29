"""ROM-backed audit of every use of the game level (通常 / 上級).

The level is the two bits ``0x00600000`` of ``*0x02013500``: ``0x08070CE4``
reads them and ``0x08070D0C`` writes them.  The audit scans the whole code
area for the calls of both functions, for any other code that builds the mask
or reads the byte that holds the bits, and compares the result with the table
below and with the table of the fact source: every call, its function and its
condition, as the branches of the ROM have it.  It does not export ROM data.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import gba_local_files
import gba_rom_integrity


ROM_BASE = 0x08000000
CODE_END = 0x080D1E78  # the last function ends below this address; the rest is data
FLAGS_ADDR = 0x02013500
LEVEL_MASK = 0x00600000
LEVEL_BYTE_ADDR = FLAGS_ADDR + 2
LEVEL_GETTER = 0x08070CE4
LEVEL_SETTER = 0x08070D0C
MASK_BUILDERS = (0x08070CEC, 0x08070D1E)
SETTER_CALLS = ((0x0808A518, 0x0808A37C),)
FACT_SOURCE = Path(__file__).resolve().parent / "docs" / "GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md"

# Call site, containing function, and the compare with the branch that follows
# it at once.  ``None`` means that the value goes into arithmetic, a stored
# field, or a local that is compared later.
LEVEL_READS: tuple[tuple[int, int, tuple[int, str] | None], ...] = (
    (0x08005FBC, 0x08005F6C, (2, "bne")),
    (0x0800C25C, 0x0800C244, (2, "beq")),
    (0x08012DF0, 0x08012B74, (1, "bgt")),
    (0x08012EAE, 0x08012EA4, (0, "bne")),
    (0x08013D22, 0x08013C30, (0, "ble")),
    (0x08013EBE, 0x08013C30, (0, "bne")),
    (0x080159A2, 0x08015694, (0, "ble")),
    (0x08016AE8, 0x08016AD0, (0, "bne")),
    (0x08016E0C, 0x08016DF4, (0, "bne")),
    (0x08017B18, 0x08017AC4, (2, "bne")),
    (0x08017EDA, 0x08017D30, (2, "bne")),
    (0x08018B7A, 0x08018798, (2, "bne")),
    (0x0801CB02, 0x0801C9F8, (2, "bne")),
    (0x0803404C, 0x08034028, None),
    (0x08052FF2, 0x08052EF4, (2, "bne")),
    (0x08053572, 0x080534B0, None),
    (0x08056980, 0x08056858, None),
    (0x08069A5E, 0x080699F8, None),
    (0x080752E0, 0x08075214, None),
    (0x0808A2F4, 0x0808A084, (0, "beq")),
    (0x080AB35C, 0x080AB27C, None),
    (0x080AB4CA, 0x080AB43C, None),
    (0x080ACB6A, 0x080ACAEC, (0, "ble")),
)

# The conditions of the table in the fact source: what holds behind the branch, or at the branch for the calls whose row tells that side.
NOT_TAKEN = {"beq": "不为", "bne": "等于", "bgt": "不大于", "ble": "大于"}
TAKEN = {"beq": "等于", "bne": "不为"}
TOLD_WHEN_TAKEN = (0x0800C25C, 0x08016AE8, 0x08016E0C)
PLAYER_TESTS = {0x080ABC04: "城", 0x0805C5DC: "部队"}  # 1 for a city, and for a unit, of a player

BRANCH_NAMES = ("beq", "bne", "bhs", "blo", "bmi", "bpl", "bvs", "bvc", "bhi", "bls", "bge", "blt", "bgt", "ble")


def _u16(rom: bytes, addr: int) -> int:
    offset = addr - ROM_BASE
    return int.from_bytes(rom[offset:offset + 2], "little")


def _u32(rom: bytes, addr: int) -> int:
    offset = addr - ROM_BASE
    return int.from_bytes(rom[offset:offset + 4], "little")


def _bl_target(rom: bytes, addr: int) -> int | None:
    first, second = _u16(rom, addr), _u16(rom, addr + 2)
    if first & 0xF800 != 0xF000 or second & 0xF800 != 0xF800:
        return None
    offset = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
    if offset & 0x400000:
        offset -= 0x800000
    return addr + 4 + offset


def _calls_of(rom: bytes, target: int) -> tuple[int, ...]:
    return tuple(addr for addr in range(ROM_BASE, CODE_END, 2) if _bl_target(rom, addr) == target)


def _function_of(rom: bytes, addr: int) -> int:
    """The nearest ``push {..., lr}`` at or before ``addr``.  Some functions have no direct caller."""
    while _u16(rom, addr) & 0xFF00 != 0xB500:
        addr -= 2
    return addr


def _condition_after(rom: bytes, call: int) -> tuple[int, str] | None:
    """The ``(s16)result`` compare that starts right after the call."""
    if (_u16(rom, call + 4), _u16(rom, call + 6)) != (0x0401, 0x1408):  # lsls r1, r0, #16; asrs r0, r1, #16
        return None
    compare, branch = _u16(rom, call + 8), _u16(rom, call + 10)
    if compare & 0xFF00 != 0x2800 or branch & 0xF000 != 0xD000:  # cmp r0, #imm; b<cond>
        return None
    return compare & 0xFF, BRANCH_NAMES[(branch >> 8) & 0xF]


def _condition_words(rom: bytes, site: int) -> tuple[str, str]:
    """What the code tests around a read, in the words of the fact source: the level, and whose city or unit it is.

    A test for the player that follows a value which is not compared at once does not decide whether the value is used."""
    condition, level, player = _condition_after(rom, site), "", ""
    if condition is not None:
        level = f"{(TAKEN if site in TOLD_WHEN_TAKEN else NOT_TAKEN)[condition[1]]} {condition[0]}"
    for call in range(site - 0x10, site + 0x14 if condition is not None else site, 2):
        noun = PLAYER_TESTS.get(_bl_target(rom, call))
        if noun is None:
            continue
        after = [_u16(rom, call + step) for step in (4, 6, 8)]
        if player or after != [0x0401, 0x0C08, 0x2800]:  # lsls r1, r0, #16; lsrs r0, r1, #16; cmp r0, #0
            raise AssertionError(f"0x{call:08X}: another test for the player")
        player = {"beq": "是", "bne": "不是"}[BRANCH_NAMES[(_u16(rom, call + 10) >> 8) & 0xF]] + f"玩家的{noun}"
    return level, player


def _words_of(cell: str) -> tuple[str, str]:
    """The level and the player in a condition of the table."""
    level, player = re.findall(r"(?:不大于|大于|等于|不为) \d", cell), re.findall(r"(不是)?玩家的(城|部队)", cell)
    if len(level) > 1 or len(player) > 1 or not level and not player and cell != "总是":
        raise AssertionError(f"the fact source has another condition: {cell}")
    return "".join(level), "".join(f"{no or '是'}玩家的{noun}" for no, noun in player)


def _mask_builders(rom: bytes) -> tuple[int, ...]:
    """Code that makes a constant with one of the level bits and no other flag."""
    masks = {LEVEL_MASK, 0x00200000, 0x00400000}
    masks |= {~mask & 0xFFFFFFFF for mask in masks}
    found = []
    for addr in range(ROM_BASE, CODE_END, 2):
        op = _u16(rom, addr)
        register = (op >> 8) & 7
        if op & 0xF800 == 0x4800:
            if _u32(rom, ((addr + 4) & ~3) + (op & 0xFF) * 4) in masks:
                found.append(addr)
        elif op & 0xF800 == 0x2000:
            for step in (2, 4, 6):
                shift = _u16(rom, addr + step)
                if shift & 0xF800 == 0 and shift & 7 == register and (shift >> 3) & 7 == register:
                    if ((op & 0xFF) << ((shift >> 6) & 31)) & 0xFFFFFFFF in masks:
                        found.append(addr)
                    break
    return tuple(found)


def _narrow_accesses(rom: bytes) -> tuple[int, ...]:
    """Byte and halfword accesses with an immediate offset that cover the level byte, within 30 instructions of the loaded address."""
    sizes = {0x0C: 4, 0x0D: 4, 0x0E: 1, 0x0F: 1, 0x10: 2, 0x11: 2}
    found = []
    for load in range(ROM_BASE, CODE_END, 2):
        op = _u16(rom, load)
        if op & 0xF800 != 0x4800:
            continue
        value = _u32(rom, ((load + 4) & ~3) + (op & 0xFF) * 4)
        if not LEVEL_BYTE_ADDR - 0x82 <= value <= LEVEL_BYTE_ADDR + 1:
            continue
        held = {(op >> 8) & 7: value}
        for addr in range(load + 2, load + 60, 2):
            ins = _u16(rom, addr)
            kind, target_register, base = ins >> 11, ins & 7, (ins >> 3) & 7
            if kind in sizes:
                size = sizes[kind]
                if base in held and size < 4:
                    start = held[base] + ((ins >> 6) & 31) * size
                    if start <= LEVEL_BYTE_ADDR < start + size:
                        found.append(addr)
                if kind & 1:
                    held.pop(target_register, None)
            elif ins & 0xFE00 == 0x1C00 and base in held:  # adds rd, rb, #imm3
                held[target_register] = held[base] + ((ins >> 6) & 7)
            elif ins & 0xF800 == 0x3000:  # adds rd, #imm8
                if (ins >> 8) & 7 in held:
                    held[(ins >> 8) & 7] += ins & 0xFF
            elif ins & 0xE000 == 0:  # shifts and three-operand add or sub
                held.pop(target_register, None)
            elif ins & 0xF800 in (0x2000, 0x3800, 0x4800):
                held.pop((ins >> 8) & 7, None)
            elif ins & 0xF800 == 0xF000:  # a call may change r0-r3
                for register in range(4):
                    held.pop(register, None)
            if not held:
                break
    return tuple(found)


def _documented_reads(path: Path) -> tuple[tuple[int, int, tuple[str, str]], ...]:
    """Call site, function and condition of every row of the level table in the fact source."""
    rows: list[tuple[int, int, tuple[str, str]]] = []
    inside = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| 调用点（函数） | 条件 | 作用 |"):
            inside = True
        elif inside and not line.startswith("|"):
            break
        elif inside:
            site = re.match(r"\| `0x([0-9A-F]{8})`（(?:`0x([0-9A-F]{8})`|同上)", line)
            if site:
                function = int(site.group(2), 16) if site.group(2) else rows[-1][1]
                rows.append((int(site.group(1), 16), function, _words_of(line.split("|")[2].strip())))
    return tuple(rows)


def audit_level_rom(rom_path: str | Path | None = None) -> dict[str, Any]:
    rom = gba_rom_integrity.load_gba_rom_bytes(rom_path)
    if rom is None:
        raise gba_local_files.rom_missing(rom_path)
    identity = gba_rom_integrity.identify_gba_rom(rom)
    if identity.sha256_hex != gba_rom_integrity.GBA_EXPECTED_FULL_SHA256:
        raise AssertionError(f"unexpected GBA ROM SHA-256: {identity.sha256_hex}")

    reads = tuple(
        (site, _function_of(rom, site), _condition_after(rom, site))
        for site in _calls_of(rom, LEVEL_GETTER)
    )
    if reads != LEVEL_READS:
        changed = sorted(set(reads) ^ set(LEVEL_READS))
        raise AssertionError("level reads differ: " + ", ".join(f"0x{row[0]:08X} {row[1]:08X} {row[2]}" for row in changed))
    writes = tuple((site, _function_of(rom, site)) for site in _calls_of(rom, LEVEL_SETTER))
    if writes != SETTER_CALLS:
        raise AssertionError(f"level writes differ: {writes!r}")
    builders = _mask_builders(rom)
    if builders != MASK_BUILDERS:
        raise AssertionError("other code builds a level mask: " + ", ".join(f"0x{addr:08X}" for addr in builders))
    narrow = _narrow_accesses(rom)
    if narrow:
        raise AssertionError("code reads the level byte directly: " + ", ".join(f"0x{addr:08X}" for addr in narrow))
    documented = _documented_reads(FACT_SOURCE)
    if tuple(row[:2] for row in documented) != tuple(row[:2] for row in LEVEL_READS):
        raise AssertionError(f"the fact source lists {len(documented)} level reads, the ROM has {len(LEVEL_READS)}")
    for site, _function, told in documented:
        if told != _condition_words(rom, site):
            raise AssertionError(f"0x{site:08X}: the fact source has the condition {told}, the ROM {_condition_words(rom, site)}")
    return {
        "ok": True,
        "rom_sha256": identity.sha256_hex,
        "level_reads": len(reads),
        "level_reads_compared_at_once": sum(row[2] is not None for row in reads),
        "level_writes": len(writes),
        "documented_reads": len(documented),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", help="the ROM; without it the places of gba_rom_integrity are searched")
    args = parser.parse_args()

    def check() -> str:
        result = audit_level_rom(args.rom)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return (f"{result['level_reads']} reads of the level, {result['level_reads_compared_at_once']} with their condition, {result['level_writes']} writes, "
                f"{result['documented_reads']} rows of the fact source")

    return gba_local_files.whole("gba_level_rom_audit", "every use of the level bits 0x00600000 in the ROM", check)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_level_rom_audit", main))
