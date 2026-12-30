"""The files of ``game/game_data`` beside the ROM.

    python dev/gba_export_rom_tables.py            write the files, as ``play.py`` does with a GBA file
    python dev/gba_export_rom_tables.py --check    compare them with the ROM, write nothing

``game/rom_import.py`` makes the files; this script proves them.  It builds them a second time with another decoder of the packed
data, reads the files as the game reads them and compares every byte with the ROM.  The rows ``native.*`` of ``ui_text.csv``
translate texts that the ROM gives, or that the runtime puts together from them; the script names each row whose Japanese can be
neither: no screen needs it, a sentence with filled places goes by the row with the places.

Both ways end with the addresses that the runtime names and no table covers: a text needs its address in ``NAMED_TEXTS`` of the
importer, a number table a line in ``TABLES``. The exit code is 1 while one is left, while a file differs or while such a row is there.
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Sequence

import gba_battle_rom
import gba_local_files
from gba_rom_integrity import load_gba_rom_bytes

import game_folder
import run_game as _run_game

_run_game._install_package_shell()
from rotk_game.data import assets as _assets
from rotk_game.data import localization as _localization
from rotk_game.data import profile_runtime as _profile
from rotk_game.data import reference_text as _reference_text
from rotk_game.data import rom_import
from rotk_game.data import rom_tables as _rom_tables
from rotk_game.data.rom_import import (
    BASE, CODE_END, FIELD_TILE_BYTES, FIELD_TILE_CLASSES, FIELD_TILE_RESOURCE, MESSAGE_BANK_POINTERS, NAMED_TEXTS, NOT_DATA, RESOURCE_OFFSETS_0827E1D8,
    RESOURCES_084A2442, TEXT_SECTION,
)


class Rom(rom_import.Rom):
    """The cartridge with the other decoder of its packed data, that of ``gba_battle_rom``."""

    def unpacked(self, address: int) -> bytes:
        return bytes(gba_battle_rom._decompress_gba_lz_by_offset(0, self.data, blob_addr=address, label=f"0x{address:08X}"))


# ---- what the code names ------------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _source_trees() -> tuple[tuple[str, ast.Module], ...]:
    """The sources of the game and of the player of the checks, parsed; the importer names every address and asks for none."""
    return tuple((path.name, ast.parse(path.read_text(encoding="utf-8"))) for path in game_folder.sources() if path.stem != "rom_import")


def named_addresses() -> dict[int, list[str]]:
    """Every number between the texts and the end of the ROM in the sources of the game, with its places."""
    found: dict[int, list[str]] = defaultdict(list)
    for source, tree in _source_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and type(node.value) is int and TEXT_SECTION[0] <= node.value < 0x08800000:
                found[node.value].append(f"{source}:{node.lineno}")
    return dict(found)


def _addends(node: ast.AST) -> list[ast.AST]:
    return _addends(node.left) + _addends(node.right) if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) else [node]


def _step(node: ast.AST) -> int:
    """How far apart the entries stand that an index picks."""
    if isinstance(node, ast.IfExp):
        ends = [part.value for part in (node.body, node.orelse) if isinstance(part, ast.Constant) and type(part.value) is int]
        return max(ends, default=1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        return next((side.value for side in (node.left, node.right) if isinstance(side, ast.Constant) and type(side.value) is int), 1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift) and isinstance(node.right, ast.Constant):
        return 1 << int(node.right.value)
    return 1


def indexed_addresses() -> dict[int, list[str]]:
    """The second entry of every table whose address stands in a sum with something that varies."""
    found: dict[int, list[str]] = defaultdict(list)
    for source, tree in _source_trees():
        names = {node.targets[0].id: node.value.value for node in tree.body
                 if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                 and isinstance(node.value, ast.Constant) and type(node.value.value) is int}
        inner: set[int] = set()
        for node in ast.walk(tree):
            if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)) or id(node) in inner:
                continue
            inner.update(id(part) for part in ast.walk(node) if part is not node)
            fixed, steps = 0, []
            for part in _addends(node):
                value = part.value if isinstance(part, ast.Constant) else names.get(part.id) if isinstance(part, ast.Name) else None
                if type(value) is int:
                    fixed += value
                else:
                    steps.append(_step(part))
            if steps and TEXT_SECTION[0] <= fixed < 0x08800000:
                found[fixed + min(steps)].append(f"{source}:{node.lineno} by index from 0x{fixed:08X}")
    return dict(found)


# ---- the Japanese of ui_text.csv ----------------------------------------------------------------------------------
_SLOT = re.compile(r"%(?:\d+\$)?-?\d*l?[sdu]|\\n|\n")


def _letters(text: str) -> str:
    """A text without blanks, colours and slots, all kana as hiragana: the messages write both kinds with the narrow kana."""
    text = _SLOT.sub("", re.sub(r"(?:\x1b|\\x1B)(?:C\d)?", "", text)).replace("%%", "%").replace("^", "・")
    text = unicodedata.normalize("NFKC", text)
    return "".join(chr(ord(sign) - 0x60) if "\u30a1" <= sign <= "\u30f6" else sign for sign in text if not sign.isspace())


class _Sayings:
    """Every text a message can give: ``0x080771F0`` with each condition both ways, each choice and each word it calls."""

    ARGUMENTS = {0x1B: 2, 0x1C: 4, 0x16: 4, 0x17: 4, 0x18: 4, 0x19: 4, 0x1D: 4, 0x1E: 4}  # bytes behind a kind, 0x080768C8

    def __init__(self, tables: Any) -> None:
        self.tables, self.known = tables, {}

    def texts(self, message: int) -> frozenset[bytes]:
        if message not in self.known:
            self.known[message] = frozenset()  # a message that calls itself adds nothing
            self.known[message] = frozenset(self._walk(message))
        return self.known[message]

    @staticmethod
    def _number(raw: bytes, at: int) -> int:
        for _digit in range(4):
            if not 0x30 <= raw[at] <= 0x39:
                break
            at += 1
        return at

    def _primary(self, raw: bytes, at: int) -> int:
        """The place behind one value of ``0x080768C8``."""
        first, at = raw[at], at + 1
        if first != 2:
            return self._number(raw, at) if 0x30 <= first <= 0x39 else at
        kind, at = raw[at], at + 1
        if kind <= 0x0A:
            return at + (2 if raw[at] == 0x30 else 1)
        if kind in (0x14, 0x15):
            return self._number(raw, at + 1) if 0x30 <= raw[at] <= 0x39 else at + 1
        return at + (1 if kind <= 0x0D else self.ARGUMENTS.get(kind, 0))

    def _value(self, raw: bytes, at: int) -> int:
        at = self._primary(raw, at)
        while raw[at] == 3:
            at = self._primary(raw, at + 2)
        return at

    def _condition(self, raw: bytes, at: int) -> int:
        while True:
            at = self._value(raw, at)
            if raw[at] == 4:
                at = self._value(raw, at + 2)
            if raw[at] != 6:
                return at
            at += 2

    def _walk(self, message: int) -> set[bytes]:
        raw = self.tables.message_bank(message // 1000)
        offsets = [int.from_bytes(raw[at:at + 2], "little") for at in range(0, int.from_bytes(raw[:2], "little"), 2)]
        if message % 1000 >= len(offsets):
            return set()
        start = offsets[message % 1000]
        end = min((at for at in offsets if at > start), default=len(raw))

        def behind(at: int) -> int:  # 0x08076EB8
            found = re.compile(b"[^\0]\5\5", re.DOTALL).search(raw, at)
            return found.end() if found else end

        out, todo, seen = set(), [(start, b"")], set()
        while todo:
            at, text = todo.pop()
            if (at, text) in seen or at >= end:
                continue
            seen.add((at, text))
            byte, at = raw[at], at + 1
            if 0xA6 <= byte <= 0xDF:  # 0x08076358
                low = self.tables.read(0x081F764C + byte - 0xA6, 1)[0]
                if raw[at] in (0xDE, 0xDF):
                    low, at = (0x94 if low == 0x45 else low + 1) if raw[at] == 0xDE else low + 2, at + 1
                todo.append((at, text + bytes((0x82, (low + (0x5E if low >= 0x80 else 0x5F)) & 0xFF))))
            elif byte > 0x1F:
                size = 2 if 0x80 <= byte <= 0x9F or 0xE0 <= byte <= 0xFC else 1
                todo.append((at + size - 1, text + raw[at - 1:at + size - 1]))
            elif byte == 1:
                letter, at = raw[at:at + 1], at + 1
                if letter == b"I":
                    at = self._condition(raw, at)
                    todo += [(at, text), (behind(at), text)]
                elif letter == b"S":
                    at = self._value(raw, at)
                    while at < end:
                        todo.append((at, text))
                        at = behind(at)
                elif letter == b"J":
                    out.update(text + word for word in self.texts(int.from_bytes(raw[at:at + 2], "little")))
                elif letter == b"C":  # a row may also leave the word open
                    todo += [(at + 2, text + word) for word in {b"%s", *self.texts(int.from_bytes(raw[at:at + 2], "little"))}]
                else:
                    todo.append((at, text))
            elif byte == 2:
                todo.append((self._value(raw, at - 1), text + b"%s"))
            elif raw[at - 1:at + 2] == b"\5\5\5":
                out.add(text)
            else:
                todo.append((at + (0 if byte != 0x1B else 2 if raw[at:at + 1] in (b"C", b"W") else 1), text))
        return out


def _own_words() -> set[str]:
    """The texts in the sources of the runtime, whole and between their slots."""
    out = set()
    for _source, tree in _source_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                text = "".join(part.value if isinstance(part, ast.Constant) else "%s" for part in node.values)
            else:
                text = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""
            if _SLOT.search(text) or any(sign > "\u2fff" for sign in text):
                out.update(map(_letters, (text, *_SLOT.split(text))))
    return out


def native_origins(output_dir: Path) -> dict[str, list[str]]:
    """The rows ``native.*``, by which the runtime finds the translation of a Japanese text, by where that text comes from.

    The rows ``native.expansion.*`` belong to the expansion, of which the ROM knows nothing.
    """
    decode = _profile.decode_gba_cp932_text
    data = _rom_tables.RomTables(output_dir)
    sayings, whole, pieces = _Sayings(data), set(), _own_words()

    def rows_of(relative: str, folder: Path = output_dir) -> list[dict[str, str]]:
        with (folder / relative).open("r", encoding="utf-8-sig", newline="") as fp:
            return list(csv.DictReader(fp))

    for row in rows_of(_rom_tables.MESSAGES_PATH):
        for text in map(decode, sayings.texts(int(row["message_id"]))):
            whole.add(_letters(text))
            pieces.update(map(_letters, text.split("%s")))
    for row in rows_of(_rom_tables.STRINGS_PATH):
        text = decode(_rom_tables.text_bytes(row["text"]))
        whole.add(_letters(text))
        pieces.update(map(_letters, _SLOT.split(text)))
    layouts = {row["name"]: _rom_tables.parse_layout(row["layout"]) for row in rows_of(_rom_tables.TABLES_PATH)}
    for row in rows_of(_rom_tables.TABLE_ROWS_PATH):
        raw, at = _rom_tables.row_bytes(layouts[row["name"]], row["values"]), 0
        for kind, width, number in layouts[row["name"]]:
            for _index in range(number or (len(raw) - at) // width):
                if kind == "text":
                    whole.add(_letters(decode(raw[at:at + width])))
                at += width
    for relative in (_rom_tables.PROFILES_PATH, _rom_tables.STATIC_CITIES_PATH):
        for (_address, raw) in _rom_tables.record_parts(*_rom_tables.table(output_dir, relative)):
            whole.add(_letters(decode(raw[:9])))
    pieces |= whole
    pieces.discard("")
    texts = "\n".join(sorted(whole))
    out: dict[str, list[str]] = {"in a text of the ROM": [], "put together from texts of the ROM and our own words": [], "not found in the ROM": []}
    for row in rows_of(_localization.UI_TEXT_PATH, _assets.GAME_DIR):
        if not row["key"].startswith("native.") or row["key"].startswith("native.expansion."):
            continue
        parts = [_letters(part) for part in _SLOT.split(row["ja"])]
        if any(parts) and re.search("[^\n]*?".join(map(re.escape, parts)), texts):
            kind = "in a text of the ROM"
        elif all(_is_chain(part, pieces) for part in parts):
            kind = "put together from texts of the ROM and our own words"
        else:
            kind = "not found in the ROM"
        out[kind].append(row["key"])
    return out


def _is_chain(text: str, pieces: set[str]) -> bool:
    ends = {0}
    for at in range(len(text)):
        if at in ends:
            ends.update(stop for stop in range(at + 1, len(text) + 1) if text[at:stop] in pieces)
    return len(text) in ends


# ---- the proof ----------------------------------------------------------------------------------------------------
def differing_files(rom: Rom, output_dir: Path) -> list[str]:
    """Every file that is not what the ROM gives, with its first row and column that differ, and a manifest that is not theirs."""
    wrong = []
    for relative, (names, rows) in rom_import.build(rom).items():
        with (output_dir / relative).open("r", encoding="utf-8-sig", newline="") as fp:
            reader = csv.reader(fp)
            have = [next(reader), *reader]
        want = [list(names), *([str(row[name]) for name in names] for row in rows)]
        if have == want:
            if (output_dir / relative).read_bytes() != rom_import.csv_bytes(names, rows):
                wrong.append(f"{relative} holds the right values, but its line ends, quotes or first bytes are not those of the export")
            continue
        at = next((index for index, (left, right) in enumerate(zip(have, want)) if left != right), min(len(have), len(want)))
        if at == len(have) or at == len(want) or len(have[at]) != len(want[at]):
            wrong.append(f"{relative} line {at + 1}: {len(have)} lines and {len(want)} from the ROM")
            continue
        column = next(index for index, (left, right) in enumerate(zip(have[at], want[at])) if left != right)
        left, right = have[at][column], want[at][column]
        start = next((index for index, (one, other) in enumerate(zip(left, right)) if one != other), min(len(left), len(right)))
        shown = max(0, start - 20)
        wrong.append(f"{relative} row {at} column {names[column]} character {start}: "
                     f"{left[shown:start + 40]!r}, the ROM has {right[shown:start + 40]!r}")
    files = {relative: (output_dir / relative).read_bytes() for relative in rom_import.KINDS}
    if (output_dir / "manifest.json").read_bytes() != rom_import.manifest_bytes(files):
        wrong.append("manifest.json does not fit the files")
    return wrong


def compare_with_rom(rom: Rom, output_dir: Path) -> dict[str, int]:
    """Reads the files as the game does and compares every byte with the ROM."""
    check_function_lists(rom)
    data = _rom_tables.RomTables(output_dir)
    counted = {"addresses": 0, "messages": 0, "field tiles": 0, "battle terrain": 0}
    for start, part in zip(data.starts, data.parts):
        if rom.read(start, len(part)) != part:
            wrong = next(index for index, byte in enumerate(part) if rom.data[start - BASE + index] != byte)
            raise AssertionError(f"game_data differs from the ROM at 0x{start + wrong:08X}")
        counted["addresses"] += len(part)
    for bank, pointer in enumerate(MESSAGE_BANK_POINTERS):
        source, got = rom.number(pointer), data.message_bank(bank)
        if got != (rom.data[source - BASE:rom.number(MESSAGE_BANK_POINTERS[1]) - BASE] if bank == 0 else rom.unpacked(source)):
            raise AssertionError(f"message bank {bank} differs from the ROM")
        counted["messages"] += len(got)
    for map_class in range(FIELD_TILE_CLASSES):
        offset = rom.number(RESOURCE_OFFSETS_0827E1D8 + 4 * (FIELD_TILE_RESOURCE + map_class))
        if data.field_tiles(map_class) != rom.unpacked(RESOURCES_084A2442 + offset):
            raise AssertionError(f"field {map_class} differs from the ROM")
        counted["field tiles"] += FIELD_TILE_BYTES
    for row in rom_import.brushwood_rows(rom):
        if " ".join(map(str, data.brushwood_cells(row["round"]))) != row["cells"]:
            raise AssertionError(f"round {row['round']} of 0x08048B24 differs from the ROM")
    for row in rom_import.terrain_rows(rom):
        have = data.battle_terrain(row["map_class"], row["mode_flag"])
        if any(have[name] != str(value) for name, value in row.items()):
            raise AssertionError(f"battle terrain {row['map_class']} {row['mode_flag']} differs from the ROM")
        counted["battle terrain"] += sum(len(row[name]) // 2 for name in ("raw_hex", "low_hex", "high_hex"))
    return counted


def check_function_lists(rom: Rom) -> None:
    """A list of functions holds pointers into the code, or none, so no text and no number hides in one."""
    for low, high, what in NOT_DATA:
        if what.startswith("functions"):
            for address in range(low, high, 4):
                target = rom.number(address)
                if target and not (BASE <= target < CODE_END and target & 1):
                    raise AssertionError(f"0x{address:08X} is no function, but NOT_DATA calls it one")


def text_names(rom: Rom) -> list[str]:
    """``NAMED_TEXTS`` of the importer against the addresses that the sources and ``game_text.csv`` name, both ways."""
    with (_assets.GAME_DIR / _reference_text.REFERENCE_TEXT_PATH).open("r", encoding="utf-8-sig", newline="") as fp:
        translated = {int(row["address"], 16) for row in csv.DictReader(fp)}
    _index, rows = rom_import.table_rows(rom)
    found, wanted = (set(rom_import.texts_and_pointers(rom, rows, named)[0]) for named in ((), sorted(translated | set(named_addresses()))))
    needed, named = wanted - found, set(NAMED_TEXTS)
    return [*(f"0x{address:08X} is a text that NAMED_TEXTS lacks" for address in sorted(needed - named)),
            *(f"0x{address:08X} stands in NAMED_TEXTS, and the files hold it without that or need it no more" for address in sorted(named - needed)),
            *(["NAMED_TEXTS is not in order"] if list(NAMED_TEXTS) != sorted(named) else ())]


def not_covered(output_dir: Path) -> dict[int, list[str]]:
    """The addresses the sources name that neither a table nor ``NOT_DATA`` holds."""
    data = _rom_tables.RomTables(output_dir)
    asked = {**indexed_addresses(), **named_addresses()}
    return {address: places for address, places in sorted(asked.items())
            if not data.covers(address) and not any(low <= address < high for low, high, _what in NOT_DATA)}


def describe_missing(rom: Rom | None, missing: dict[int, list[str]]) -> list[str]:
    lines = []
    for address, places in missing.items():
        stands = "" if rom is None else rom.read(address, 16).hex(" ")
        lines.append(f"0x{address:08X}  {', '.join(places[:4])}  {stands}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The files of game_data beside the ROM")
    parser.add_argument("--rom", type=Path, help="the ROM; without it the places of gba_rom_integrity are searched")
    parser.add_argument("--output", type=Path, default=_assets.default_asset_dir())
    parser.add_argument("--check", action="store_true", help="compare the files with the ROM, write nothing")
    args = parser.parse_args(argv)
    raw = load_gba_rom_bytes(args.rom)
    if raw is None:
        what = "the files of game_data beside the ROM" if args.check else "game_data, nothing was written"
        return gba_local_files.finish("gba_export_rom_tables", "", (gba_local_files.left_out(what, gba_local_files.rom_missing(args.rom)),), ())
    if not args.check:
        rom_import.make_game_data(rom_import.Rom(raw), args.output)
    elif not (args.output / "manifest.json").is_file():
        absent = gba_local_files.LocalFileMissing("game/game_data", "run this script without --check")
        return gba_local_files.finish("gba_export_rom_tables", "", (gba_local_files.left_out("the files of game_data beside the ROM", absent),), ())
    rom = Rom(raw)
    wrong = differing_files(rom, args.output)
    if wrong:
        return gba_local_files.finish("gba_export_rom_tables", "the files of game_data beside the ROM", (), [f"differs: {line}" for line in wrong])
    counted = compare_with_rom(rom, args.output)
    print("equal to the ROM: " + ", ".join(f"{number} bytes of {name}" for name, number in counted.items()))
    origins = native_origins(args.output)
    print("Japanese of ui_text.csv: " + ", ".join(f"{len(keys)} rows {origin}" for origin, keys in origins.items()))
    unknown = origins["not found in the ROM"]
    if unknown:
        print("no text of the ROM reads like these rows, with its places open or put together:", *unknown)
    return gba_local_files.finish(
        "gba_export_rom_tables", f"{sum(counted.values())} bytes of game_data against the ROM, every address that the runtime names", (),
        [*text_names(rom), *(f"no table covers: {line}" for line in describe_missing(rom, not_covered(args.output))),
         *(f"no text of the ROM reads like the row {row} of ui_text.csv, with its places open or put together" for row in unknown)])


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_export_rom_tables", main))
