"""What the console's work memory ``0x02000000..0x0203FFFF`` holds beside the game: the ranges ``structures.GameState`` does not fill.

Everywhere else, in the blocks ``KEPT``, the memory of the program is the memory of the ROM, byte for byte.  A range stands here because
only code of the screen, of the sound or of the library uses it, or because the function that reads it has written it itself since the last
question (Python keeps such a value in a local variable).  docs/ROM_RAM_WORK.csv names the functions and says why.
"""
from __future__ import annotations

import re
import zlib

EWRAM, SIZE = 0x02000000, 0x40000

LEFT_OUT: tuple[tuple[int, int, str], ...] = (
    (0x02000000, 0x02000850, "flags of the interrupts and of the saved pages"),
    (0x0200D6F4, 0x0200D704, "0x080BAE44 puts out the picture 0xFFFF of a unit without one: 0x0208D6F4 is this place"),
    (0x0200D850, 0x0200E080, "what is shown, registers of the display, objects, copies for the next picture, lines of text"),
    (0x0200EAD8, 0x0200EB10, "windows of the orders of a city"),
    (0x0200EB18, 0x0200EB7C, "windows of the maps of cities and of the treasures"),
    (0x0200EB80, 0x0200EFB0, "the words of a speaker, windows of the information, the label of a city under the cursor"),
    (0x0200F000, 0x0200F038, "the flight of the arrows"),
    (0x0200FA44, 0x0200FB0C, "clouds and marks of the battle map"),
    (0x0200FB10, 0x0200FC5C, "marks and names of the battle map"),
    (0x0200FCC0, 0x0200FD20, "the picture of a duel"),
    (0x0200FD24, 0x0200FD28, "the picture of the battle map"),
    (0x0200FD30, 0x0200FD60, "windows of the viewer of the battle map"),
    (0x0200FD64, 0x0200FDD4, "windows and lists of one order in a battle"),
    (0x0201001C, 0x020101AD, "how often 0x0806320C has met each officer, which nobody reads"),
    (0x020101BA, 0x0201069C, "the face of a speaker, a line of text that is put together"),
    (0x02010BA1, 0x02010BCE, "names of the cities on the map"),
    (0x02010BD2, 0x02010BD6, "what the battle map shows"),
    (0x02010DA4, 0x02010DAA, "layers of the screen"),
    (0x02010DAC, 0x020111BC, "layers of the screen, the cursor, the sound"),
    (0x020111C2, 0x020133A4, "a text while its words are filled in"),
    (0x020133C8, 0x020133CA, "whether a key has ended the opening, which alone reads it"),
    (0x020133D0, 0x020133F4, "people of a talk that is just shown"),
    (0x020133FE, 0x02013408, "people of a talk that is just shown"),
    (0x0201341C, 0x0201345C, "the event of a month while it is told"),
    (0x0201BDA8, 0x0201BDBC, "windows of the editor of officers"),
    (0x0201BDF4, 0x0201BE2C, "the records of the person whose family 0x0807FB74 writes anew, it loads them first"),
    (0x0201BE30, 0x0201BE3C, "points that are left, row and page of the editor"),
    (0x0201BE42, 0x0201BE44, "the cursor of the editor"),
    (0x0201BE46, 0x0201BEBE, "the squares of the screen under a sentence, 0x0807FA40"),
    (0x0201BEBE, 0x0201BEC2, "whether an ability was turned, for nobody"),
    (0x0201BEC8, 0x0201BEDC, "windows of the title"),
    (0x0201BEDC, 0x0201C13E, "the keyboard for a name and its reading"),
    (0x0201C158, 0x0201C16E, "the cursor of the page of the rulers, the officers picked on a page"),
    (0x0201C198, 0x0201C1F8, "the menus of the title"),
    (0x0201C208, 0x0201C220, "windows of a choice"),
    (0x0201C224, 0x0201C228, "the window of a choice stands"),
    (0x0201C250, 0x0201C27E, "windows of the council"),
    (0x0201C280, 0x0201C2AC, "the page on which a face is chosen"),
    (0x0201C2AC, 0x0201C3DC, "windows of the title, pictures of the works in a city and the clock of these pictures"),
    (0x0201C400, 0x0201C448, "windows of the rumours"),
    (0x0201C6FC, 0x0201C700, "a pointer to the stack"),
    (0x0201C770, 0x0201C7E4, "the window of a list"),
    (0x0201C7EA, 0x020220A0, "the lines of a list, windows, lines of text"),
    (0x020220B0, 0x020220E8, "the answer that is pointed at, pictures of the battle map"),
    (0x0202212C, 0x020221BA, "a pointer to a list, the window of the armies"),
    (0x02022200, 0x0202237C, "pictures of the units"),
    (0x02022380, 0x020223F0, "pictures of the units"),
    (0x020223F2, 0x0202261C, "the cursor, pictures"),
    (0x02022624, 0x02023B80, "pictures, the library"),
    (0x02030000, 0x02040000, "pictures"),
)


# The rest: address and size of the blocks between those ranges.
KEPT: tuple[tuple[int, int], ...] = tuple(
    (first, end - first) for first, end in zip((EWRAM, *(end for _first, end, _what in LEFT_OUT)), (*(first for first, _end, _what in LEFT_OUT), EWRAM + SIZE)) if first < end)

RUN = re.compile(rb"[^\0]+")
# The four bytes of the address of every byte of the memory, the lowest first: one column for each.
ADDRESS: tuple[bytes, ...] = (bytes(range(0x100)) * (SIZE >> 8), b"".join(bytes((page,)) * 0x100 for page in range(0x100)) * (SIZE >> 16),
                              b"".join(bytes((part,)) * 0x10000 for part in range(SIZE >> 16)), bytes((EWRAM >> 24,)) * SIZE)


def blocks(memory: bytes | bytearray | memoryview) -> dict[int, bytes]:
    """The blocks of ``KEPT`` of a whole work memory, by address."""
    return {address: bytes(memory[address - EWRAM:address - EWRAM + size]) for address, size in KEPT}


def changed(before: dict[int, bytes], after: dict[int, bytes]) -> list[tuple[int, bytes]]:
    """The runs of bytes of the same blocks that differ."""
    out: list[tuple[int, bytes]] = []
    for start, old in before.items():
        new = after[start]
        if old != new:
            apart = (int.from_bytes(old, "little") ^ int.from_bytes(new, "little")).to_bytes(len(old), "little")
            out += [(start + run.start(), new[run.start():run.end()]) for run in RUN.finditer(apart)]
    return out


def blocks_sum(before: dict[int, bytes], after: dict[int, bytes], *aside: tuple[int, int]) -> int:
    """The CRC-32 of the bytes of the same blocks that differ, each behind its address (four bytes); ``aside`` are ranges that are not compared."""
    total, runs = 0, changed(before, after)
    for first, end in aside:
        runs = [part for start, data in runs for part in ((start, data[:max(0, first - start)]), (max(start, end), data[max(0, end - start):])) if part[1]]
    for start, data in runs:
        rows = bytearray(5 * len(data))
        for place, column in enumerate(ADDRESS):
            rows[place::5] = column[start - EWRAM:start - EWRAM + len(data)]
        rows[4::5] = data
        total = zlib.crc32(rows, total)
    return total


def change_sum(before: bytes | bytearray | memoryview, after: bytes | bytearray | memoryview, *aside: tuple[int, int]) -> int:
    """``blocks_sum`` of the bytes of ``KEPT`` in two whole work memories."""
    return blocks_sum(blocks(before), blocks(after), *aside)
