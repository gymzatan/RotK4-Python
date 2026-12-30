"""The data of the cartridge by address, read from ``game_data``.

The rules name their tables and texts by the address in the ROM. Every one of them stands in
the CSV files written by ``gba_export_rom_tables.py``; this module is the only reader. An
address that no table covers raises ``RomDataMissing`` and is kept in ``MISSING``.

A text is written as it reads. A byte that is no character of it stands as ``<1b>``.

The records of a scenario, the people and the cities have a file with a column for each field: ``gold:u16``.
A column without a layout is no field of the cartridge: the number of the row, its address, a translated name.
"""

from __future__ import annotations

import csv
import re
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from . import assets as _assets
from .rom_text import RomBytes, text_bytes as _known_bytes


ROM_BASE = 0x08000000
TABLE_DIR = "rom_tables"
STRINGS_PATH = f"{TABLE_DIR}/strings.csv"
TEXT_POINTERS_PATH = f"{TABLE_DIR}/text_pointers.csv"
TABLES_PATH = f"{TABLE_DIR}/tables.csv"
TABLE_ROWS_PATH = f"{TABLE_DIR}/table_rows.csv"
MESSAGES_PATH = f"{TABLE_DIR}/messages.csv"
FIELD_TILES_PATH = f"{TABLE_DIR}/field_tiles.csv"
BRUSHWOOD_PATH = f"{TABLE_DIR}/brushwood.csv"
TERRAIN_PATH = "battle_terrain_layers.csv"
PATHS = (STRINGS_PATH, TEXT_POINTERS_PATH, TABLES_PATH, TABLE_ROWS_PATH, MESSAGES_PATH, FIELD_TILES_PATH, BRUSHWOOD_PATH)
SCENARIO_COUNT = 6
SCENARIOS_PATH = "scenarios.csv"
PROFILES_PATH = "profiles.csv"
STATIC_CITIES_PATH = "static_cities.csv"
CITIES_PATHS = tuple(f"scenarios/scenario_{scenario}_cities.csv" for scenario in range(SCENARIO_COUNT))
FORCES_PATHS = tuple(f"scenarios/scenario_{scenario}_forces.csv" for scenario in range(SCENARIO_COUNT))
OFFICERS_PATHS = tuple(f"scenarios/scenario_{scenario}_officers.csv" for scenario in range(SCENARIO_COUNT))
RECORD_PATHS = (SCENARIOS_PATH, PROFILES_PATH, STATIC_CITIES_PATH, *CITIES_PATHS, *FORCES_PATHS, *OFFICERS_PATHS)
DEPLOYMENT_081E3780, MAP_RESOURCES_0827E1D8 = 0x081E3780, 0x0827E1D8
MESSAGES_PER_BANK = 1000
FIELD_TILE_BYTES = 0x0DC0

MISSING: dict[int, int] = {}

_BYTE = re.compile(r"<([0-9a-f]{2})>")
_FIELD = re.compile(r"(text|sjis|[usx])(\d*)(?:\*(\d+|n))?")


class RomDataMissing(LookupError):
    """The rules asked for cartridge data that ``game_data`` does not hold."""

    def __init__(self, address: int, length: int = 1) -> None:
        self.address = int(address)
        MISSING[self.address] = max(int(length), MISSING.get(self.address, 0))
        super().__init__(f"0x{self.address:08X} (+0x{int(length):X}) is not in game_data")


class DataMistake(ValueError):
    """A file of ``game_data`` cannot be read as it stands, most likely since the player changed it; ``key`` is the text that says so."""

    def __init__(self, key: str, **places: object) -> None:
        super().__init__(f"{key}: {places}")
        self.key, self.places = key, places


def text_bytes(text: str) -> bytes:
    """The bytes of a written text, without the NUL behind it."""
    if "<" not in text:
        return text.encode("cp932")
    out, at = bytearray(), 0
    for found in _BYTE.finditer(text):
        out += text[at:found.start()].encode("cp932")
        out.append(int(found[1], 16))
        at = found.end()
    return bytes(out + text[at:].encode("cp932"))


def parse_layout(layout: str) -> tuple[tuple[str, int, int], ...]:
    """``"text5 u8*20"`` as ``(kind, bytes of one value, count)``; count 0 runs to the end of the row."""
    fields = []
    for word in layout.split():
        found = _FIELD.fullmatch(word)
        if found is None:
            raise ValueError(f"unknown field {word!r} in a table layout")
        kind, size, count = found[1], int(found[2] or 16), found[3]
        fields.append((kind, size if kind == "text" else size // 8, 0 if count == "n" else int(count or 1)))
    return tuple(fields)


def row_bytes(fields: tuple[tuple[str, int, int], ...], values: str) -> bytes:
    """One row of ``table_rows.csv``."""
    words, out, at = values.split(" "), bytearray(), 0
    for kind, size, count in fields:
        if kind in ("text", "sjis"):
            raw = text_bytes(words[at])
            at += 1
            if kind == "text":
                if len(raw) > size:
                    raise ValueError(f"text {words[at - 1]} is longer than {size} bytes")
                out += raw.ljust(size, b"\0")
            else:
                for index in range(0, len(raw), 2):
                    out += raw[index + 1:index + 2] + raw[index:index + 1]
            continue
        stop = at + count if count else len(words)
        for word in words[at:stop]:
            value = int(word, 16) if kind == "x" else int(word)
            out += value.to_bytes(size, "little", signed=kind == "s")
        at = stop
    if at != len(words):
        raise ValueError(f"a table row has {len(words)} values where its layout has {at}")
    return bytes(out)


def _rows(root: Path, relative: str) -> list[list[str]]:
    return table(root, relative)[1]


def table(root: Path, relative: str) -> tuple[list[str], list[list[str]]]:
    """The column names and the rows of a file."""
    path = root / relative
    if not path.is_file():
        raise FileNotFoundError(f"missing CSV game-data file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.reader(fp)
        try:
            return next(reader), list(reader)
        except UnicodeDecodeError:
            raise DataMistake("data.not_utf8", file=relative) from None


def record_parts(names: list[str], rows: list[list[str]], relative: str = "") -> list[tuple[int, bytes]]:
    """Address and bytes of each record of the file ``relative`` with a column for each field."""
    fields = [at for at, name in enumerate(names) if ":" in name]
    layout = parse_layout(" ".join(names[at].partition(":")[2] for at in fields))
    where, parts = names.index("address"), []
    for line, row in enumerate(rows, 2):
        try:
            parts.append((int(row[where], 16), row_bytes(layout, " ".join(row[at] for at in fields))))
        except (ValueError, OverflowError, IndexError):
            at = next(at for at in (where, *fields) if not _readable(names[at], row[at:at + 1]))
            raise DataMistake("data.mistake", file=relative, line=line, column=names[at], value="".join(row[at:at + 1])) from None
    return parts


def _readable(name: str, cell: list[str]) -> bool:
    """Whether a cell holds what its column asks for."""
    try:
        row_bytes(parse_layout(name.partition(":")[2]), cell[0]) if ":" in name else int(cell[0], 16)
    except (ValueError, OverflowError, IndexError):
        return False
    return True


class RomTables:
    """All exported data of one ``game_data`` folder."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        parts = [(int(address, 16), text_bytes(text) + b"\0") for address, text in _rows(self.root, STRINGS_PATH)]
        parts += [(int(address, 16), int(target, 16).to_bytes(4, "little"))
                  for address, target in _rows(self.root, TEXT_POINTERS_PATH)]
        layouts = {row[0]: parse_layout(row[2]) for row in _rows(self.root, TABLES_PATH)}
        parts += [(int(address, 16), row_bytes(layouts[name], values))
                  for name, _row, address, values in _rows(self.root, TABLE_ROWS_PATH)]
        for relative in RECORD_PATHS:
            parts += record_parts(*table(self.root, relative), relative)
        self._join(parts)
        self._banks: dict[int, bytes] = {}
        self._messages: dict[int, list[tuple[int, str]]] | None = None
        self._brushwood: list[tuple[int, ...]] | None = None

    def _join(self, parts: list[tuple[int, bytes]]) -> None:
        joined: list[tuple[int, bytearray]] = []
        for address, data in sorted(parts):
            if joined and address <= joined[-1][0] + len(joined[-1][1]):
                start, have = joined[-1]
                known = have[address - start:]
                if bytes(known[:len(data)]) != data[:len(known)]:
                    raise ValueError(f"game_data has two different values at 0x{address:08X}")
                have += data[len(known):]
            else:
                joined.append((address, bytearray(data)))
        self.starts = [start for start, _data in joined]
        self.parts = [bytes(data) for _start, data in joined]

    def _part(self, address: int, length: int) -> tuple[bytes, int]:
        at = bisect_right(self.starts, address) - 1
        if at < 0 or address - self.starts[at] >= len(self.parts[at]):
            raise RomDataMissing(address, length)
        return self.parts[at], address - self.starts[at]

    def covers(self, address: int, length: int = 1) -> bool:
        at = bisect_right(self.starts, int(address)) - 1
        return at >= 0 and int(address) - self.starts[at] + int(length) <= len(self.parts[at])

    def read(self, address: int, length: int) -> bytes:
        part, off = self._part(int(address), int(length))
        if off + length > len(part):
            raise RomDataMissing(int(address) - off + len(part), off + length - len(part))
        return part[off:off + length]

    def u32(self, address: int) -> int:
        return int.from_bytes(self.read(address, 4), "little")

    def cstring(self, address: int) -> RomBytes:
        """The text at an address, without its NUL; it knows where it comes from."""
        part, off = self._part(int(address), 1)
        end = part.find(0, off)
        if end < 0:
            raise RomDataMissing(int(address) - off + len(part))
        return _known_bytes(int(address), part[off:end])

    def message_bank(self, bank: int) -> bytes:
        """The bank of 1000 messages that ``0x0807649C`` picks: the halfword offsets, then the texts."""
        number = int(bank)
        if number not in self._banks:
            if self._messages is None:
                self._messages = {}
                for message, offset, text in _rows(self.root, MESSAGES_PATH):
                    group, place = divmod(int(message), MESSAGES_PER_BANK)
                    held = self._messages.setdefault(group, [])
                    if place != len(held):  # the offsets of a bank stand in the order of the numbers
                        raise ValueError(f"{MESSAGES_PATH} has no row for the message {group * MESSAGES_PER_BANK + len(held)}")
                    held.append((int(offset, 16), text))
            entries = self._messages.get(number)
            if entries is None:  # the pointer tables of 0x0807649C
                raise RomDataMissing(0x0820606C + number * 4 if number <= 0x12 else 0x082095A4 + (number - 0x13) * 4, 4)
            out = bytearray(b"".join(offset.to_bytes(2, "little") for offset, _text in entries))
            for offset, text in entries:
                raw = text_bytes(text)
                out[offset:offset + len(raw)] = raw
            self._banks[number] = bytes(out)
        return self._banks[number]

    def field_tiles(self, map_class: int) -> bytes:
        """The tile numbers of a battlefield, 2 layers of 22 rows of 40, as ``0x08046EAC`` copies them."""
        wanted, out = str(int(map_class)), bytearray()
        for name, _layer, _row, tiles in _rows(self.root, FIELD_TILES_PATH):
            if name != wanted:
                continue
            for word in tiles.split(" "):
                tile, _star, times = word.partition("*")
                out += int(tile, 16).to_bytes(2, "little") * int(times or 1)
        if len(out) != FIELD_TILE_BYTES:
            raise RomDataMissing(MAP_RESOURCES_0827E1D8 + (0xB0 + int(map_class)) * 4, 4)
        return bytes(out)

    def brushwood_cells(self, turn: int) -> tuple[int, ...]:
        """The cells that round ``turn`` of ``0x08048B24`` may take: those with a zero halfword at ``0x081E3780`` + 440 * turn."""
        if self._brushwood is None:
            self._brushwood = [tuple(map(int, cells.split())) for _turn, _address, cells in _rows(self.root, BRUSHWOOD_PATH)]
        if not 0 <= turn < len(self._brushwood):
            raise RomDataMissing(DEPLOYMENT_081E3780 + 440 * turn, 440)
        return self._brushwood[turn]

    def battle_terrain(self, map_class: int, mode_flag: int) -> dict[str, str]:
        """The terrain that ``0x08047140`` unpacks: 3 layers of 11 rows of 20 cells, for a road (mode not 0) or a city's walls."""
        wanted = int(map_class), int(int(mode_flag) != 0)
        path = self.root / TERRAIN_PATH
        if not path.is_file():
            raise FileNotFoundError(f"missing CSV game-data file: {path}")
        with path.open("r", encoding="utf-8-sig", newline="") as fp:
            for row in csv.DictReader(fp):
                if (int(row["map_class"]), int(row["mode_flag"])) == wanted:
                    return row
        raise RomDataMissing(MAP_RESOURCES_0827E1D8 + 4 * (wanted[0] + (0 if wanted[1] else 0x2D)), 4)


@lru_cache(maxsize=None)
def tables(root: str | Path | None = None) -> RomTables:
    """The data of the ``game_data`` folder in use."""
    return RomTables(_assets.resolve_asset_dir(root))


def read(address: int, length: int) -> bytes:
    return tables().read(address, length)


def u8(address: int) -> int:
    return tables().read(address, 1)[0]


def u16(address: int) -> int:
    return int.from_bytes(tables().read(address, 2), "little")


def u32(address: int) -> int:
    return tables().u32(address)


def cstring(address: int) -> RomBytes:
    return tables().cstring(address)


def message_bank(bank: int) -> bytes:
    return tables().message_bank(bank)


def field_tiles(map_class: int) -> bytes:
    return tables().field_tiles(map_class)


def brushwood_cells(turn: int) -> tuple[int, ...]:
    return tables().brushwood_cells(turn)


def battle_terrain(map_class: int, mode_flag: int) -> dict[str, str]:
    return tables().battle_terrain(map_class, mode_flag)


__all__ = [
    "DataMistake", "MISSING", "PATHS", "RECORD_PATHS", "RomDataMissing", "RomTables", "battle_terrain", "brushwood_cells", "cstring", "field_tiles", "message_bank",
    "parse_layout", "read", "record_parts", "row_bytes", "table", "tables", "text_bytes", "u16", "u32", "u8",
]
