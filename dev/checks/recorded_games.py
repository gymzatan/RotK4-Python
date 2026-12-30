"""The tables of recorded games: ``recorded_games.csv`` with its marks, ``recorded_games_places.csv`` with the places that ask,
``recorded_games_screens.csv`` with the words on the screens.

A row of the games is a mark, a point that the ROM and Python both reach: a start at the title, the turns, the end of a month,
a battle, a save.  ``since`` holds what came between the mark before and this one, one word for each event:

``PLACE.TEXT.ROWS.ANSWER.DRAWS.BOUNDS``  a question; ANSWER is ``row:officer`` in a list of officers
``~LENGTH-HASH``                         a sentence; with a ``*`` before it one word of the card of a saved game
``^LINE.ROWS``                           SELECT sorted the open list by a line of the column menu
``#SCREEN``                              a function of the ROM has drawn the words of this row of the table of screens

Numbers are written to the base 36.  DRAWS counts the random numbers since the event before, BOUNDS is the running hash of
their upper limits, TEXT and ROWS are hashes of what the player sees.  The words of a screen are numbers as they stand there,
``-`` for a row of dashes and LENGTH-HASH for every other word.  The tables hold no text and no memory of the ROM.
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
TABLE, PLACES, SCREENS = (ROOT / f"recorded_games{part}.csv" for part in ("", "_places", "_screens"))
NONE = 0xFFFF
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
# offset in the saved game, address and size of its sixteen sections
SECTIONS = (
    (0x0010, 0x0201345C, 0x00A4), (0x00B4, 0x02018588, 0x0F74), (0x1028, 0x020194FC, 0x0578), (0x15A0, 0x02013A88, 0x1F40),
    (0x34E0, 0x020159C8, 0x2BC0), (0x60A0, 0x02013500, 0x0588), (0x6628, 0x02019A74, 0x0F30), (0x7558, 0x0201A9A4, 0x10CC),
    (0x8624, 0x0201BA70, 0x0097), (0x86BB, 0x0201BB07, 0x0010), (0x86CB, 0x0201BB17, 0x0008), (0x86D3, 0x0200F3EC, 0x0064),
    (0x8737, 0x0200F450, 0x01F8), (0x892F, 0x0200F648, 0x00DC), (0x8A0B, 0x0200F724, 0x0007), (0x8A12, 0x0200F72B, 0x0001),
)
FLASH_PARTS = (
    ("summary", 0, 0x10), *((f"{address:08X}", offset, size) for offset, address, size in SECTIONS), ("rest of the game", 0x8A13, 0x25E1),
    ("sum and signature", 0xAFF4, 0x0C), ("registered people", 0xB000, 0x2000), ("free pages", 0xD000, 0x3000),
)
PART = 4  # letters for one part of a memory: the sixteen sections, and all blocks of ``console_memory.KEPT`` together


# ---- hashes ----------------------------------------------------------------------------------------------------------
def base36(value: int) -> str:
    word = ""
    while True:
        value, digit = divmod(value, 36)
        word = DIGITS[digit] + word
        if not value:
            return word


def short(raw: bytes, letters: int = 4) -> str:
    value = int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), "little") % 36 ** letters
    return base36(value).rjust(letters, "0")


TWICE = {0xEBAE: 0xE8AB, 0xEBC3: 0x9BF3, 0x5E: 0x8145}  # two of the ROM's own characters are in Shift JIS too; its small font has ^ for the middle dot
SIGNS = {0xEBFA: "委任 内政", 0xEBFB: "委任 軍事", 0xEBF9: "交戦中"}  # the pictures of 0x080C81CC beside a city and the words of the command line for them


def chunks_of(text: object) -> list[list[int]]:
    """The letters of a text between its colours, line ends and blanks.

    The ROM gives Shift JIS with some characters of its own; a text of the runtime is turned back into it.
    """
    chunks: list[list[int]] = [[]]
    at = 0
    try:
        raw = text if isinstance(text, bytes) else str(text).encode("shift_jis", errors="gba_text")
    except UnicodeEncodeError:  # a letter that no text of the ROM has
        for one in str(text):
            more = chunks_of(one) if len(str(text)) > 1 else [[0x10000 + ord(one)]]
            chunks[-1] += more[0]
            chunks += more[1:]
        return chunks
    while at < len(raw):
        byte = raw[at]
        if byte == 0x1B:  # a colour: a letter and perhaps a digit
            at += 2 + raw[at + 2:at + 3].isdigit()
            letter = 0
        elif byte < 0x81 or 0xA0 <= byte <= 0xDF:
            letter = TWICE.get(byte, byte) if byte > 0x20 else 0
            at += 1
        else:
            letter = int.from_bytes(raw[at:at + 2], "big")
            letter = TWICE.get(letter, letter) if letter != 0x8140 else 0
            at += 2
            if letter in SIGNS:
                chunks += [*chunks_of(SIGNS[letter]), []]
                continue
        if letter:
            chunks[-1].append(letter)
        else:
            chunks.append([])
    return chunks


def letters_of(text: object) -> list[int]:
    """The letters of a text without colours, line ends and blanks, which the command line sets in its own way."""
    return [letter for chunk in chunks_of(text) for letter in chunk]


def words_of(text: object) -> list[tuple[str, list[int]]]:
    """The numbers, the rows of dashes and the other words of a text; signs like ``/`` and ``:`` stand between them."""
    words: list[tuple[str, list[int]]] = []
    for chunk in chunks_of(text):
        kind = ""
        for letter in chunk:
            now = "number" if 0x30 <= letter <= 0x39 else "dashes" if letter in (0x2D, 0x817C) else "word" if letter >= 0xA0 else ""
            if now and now != kind:
                words.append((now, []))
            kind = now
            if now:
                words[-1][1].append(letter)
    return words


def text_hash(text: object) -> str:
    letters = letters_of(text)
    return short(repr(letters).encode()) if letters else ""


def rows_hash(rows: Iterable[object]) -> str:
    """Numbers (officers, cities, limits) or lines of text, in their order."""
    words = [letters_of(row) if isinstance(row, (str, bytes)) else int(row) for row in rows]  # type: ignore[call-overload]
    return short(repr(words).encode()) if words else ""


def with_key(rows: Iterable[object], can_leave: bool) -> tuple[object, ...]:
    """The rows, and a mark behind them where the B key does not count."""
    return tuple(rows) if can_leave else (*rows, -1)


def bounds_hash(before: int, bound: int) -> int:
    return (before * 1_000_003 + bound) & 0xFFFFFFFF


def bounds_word(running: int) -> str:
    return base36(running % 36 ** 3).rjust(3, "0")


PRIME, STEP, LETTERS = (1 << 61) - 1, 1_000_003, 36 ** 5


def sentence_word(letters: list[int]) -> str:
    """The length and the hash of a sentence; ``Told`` finds it again inside a longer text."""
    value = 0
    for letter in letters:
        value = (value * STEP + letter) % PRIME
    return f"{base36(len(letters))}-{base36(value % LETTERS)}"


def screen_words(text: object) -> list[str]:
    """What a screen says, word by word: a number, ``-`` for something that is hidden or not there, or the length and hash of a word."""
    return ["".join(map(chr, word)) if kind == "number" else "-" if kind == "dashes" else sentence_word(word) for kind, word in words_of(text)]


class Told:
    """What Python has printed; the sentences of the ROM are looked for in it, one behind the other."""

    def __init__(self, lines: Iterable[object]) -> None:
        self.sums = [0]
        self.found: dict[int, Counter[int]] = {}  # for a length: the hashes of all its places
        for line in lines:
            for letter in letters_of(line):
                self.sums.append((self.sums[-1] * STEP + letter) % PRIME)

    def count(self, word: str) -> int:
        """How often the word stands in it."""
        size, wanted = word.split("-")
        length = int(size, 36)
        if length not in self.found:
            power, sums = pow(STEP, length, PRIME), self.sums
            self.found[length] = Counter((sums[at + length] - sums[at] * power) % PRIME % LETTERS for at in range(len(sums) - length))
        return self.found[length][int(wanted, 36)]

    def find(self, word: str, begin: int) -> int:
        size, wanted = word.split("-")
        length, value = int(size, 36), int(wanted, 36)
        power, sums = pow(STEP, length, PRIME), self.sums
        for start in range(begin, len(sums) - length):
            if (sums[start + length] - sums[start] * power) % PRIME % LETTERS == value:
                return start
        return -1


def memory_word(sections: Iterable[bytes]) -> str:
    return "".join(short(raw, PART) for raw in sections)


def flash_word(flash: bytes) -> str:
    return short(flash, 8) + "".join(short(flash[at:at + size], PART) for _name, at, size in FLASH_PARTS)


def parts_apart(theirs: str, mine: str, names: Iterable[str]) -> list[str]:
    return [name for at, name in enumerate(names) if theirs[at * PART:(at + 1) * PART] != mine[at * PART:(at + 1) * PART]]


# ---- the lines -------------------------------------------------------------------------------------------------------
class Place(NamedTuple):
    """Where a question comes from: its kind, and the calls that lead to it as (address of the BL, start of its function)."""

    kind: str
    calls: tuple[tuple[int, int], ...]


class Asked(NamedTuple):
    place: Place
    text: str
    rows: str
    answer: int
    officer: int | None
    draws: int  # since the first event of the game
    bounds: str
    number: int  # of the question in its game


class Said(NamedTuple):
    word: str


class Sorted(NamedTuple):
    line: int
    rows: str


class Drawn(NamedTuple):
    screen: int  # the function that draws
    words: tuple[str, ...]


class Mark(NamedTuple):
    what: str
    detail: str
    draws: int
    bounds: str
    seed: int
    memory: str


Event = Asked | Said | Sorted | Drawn | Mark
COLUMNS = ("game", "what", "detail", "draws", "bounds", "seed", "memory", "since")


def read_places() -> dict[str, Place]:
    with PLACES.open(encoding="utf-8", newline="") as handle:
        return {row["place"]: Place(row["kind"], tuple(
            (int(call[:5], 16) + 0x08000000, int(call[6:], 16) + 0x08000000) for call in row["calls"].split())) for row in csv.DictReader(handle)}


def read_screens() -> dict[str, Drawn]:
    with SCREENS.open(encoding="utf-8", newline="") as handle:
        return {row["screen"]: Drawn(int(row["function"], 16), tuple(row["words"].split())) for row in csv.DictReader(handle)}


def read_games(names: Iterable[str] = ()) -> dict[str, list[Event]]:
    """The events of every game, or of those that are named."""
    places, screens, wanted = read_places(), read_screens(), set(names)
    games: dict[str, list[Event]] = {}
    draws: dict[str, int] = {}
    asked: dict[str, int] = {}
    with TABLE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            name = row["game"]
            if wanted and name not in wanted:
                continue
            events = games.setdefault(name, [])
            for word in row["since"].split():
                if word[0] == "~":
                    events.append(Said(word[1:]))
                elif word[0] == "^":
                    line, rows = word[1:].split(".")
                    events.append(Sorted(int(line, 36), rows))
                elif word[0] == "#":
                    events.append(screens[word[1:]])
                else:
                    place, text, rows, answer, drawn, bounds = word.split(".")
                    answer, _, officer = answer.partition(":")
                    draws[name] = draws.get(name, 0) + int(drawn or "0", 36)
                    asked[name] = asked.get(name, 0) + 1
                    events.append(Asked(places[place], text, rows, int(answer, 36), int(officer, 36) if officer else None, draws[name], bounds, asked[name]))
            draws[name] = int(row["draws"])
            events.append(Mark(row["what"], row["detail"], draws[name], row["bounds"], int(row["seed"], 16), row["memory"]))
    return games
