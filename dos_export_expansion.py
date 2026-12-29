"""Write ``rom_free_csv_runtime/game_data/expansion`` from the Chinese DOS version of the game (威力加強版).

    python dos_export_expansion.py            write the files and the manifest
    python dos_export_expansion.py --check    compare them with the DOS files, write nothing

The cartridge knows nothing of these data; the game reads them only when the player turns the expansion on. The numbers and
the traditional Chinese are those of the DOS files, which stand in ``三国志4/`` (``--folder``) and belong to no commit. The Japanese,
English and simplified Chinese are our own: they are taken from the files of the repository by the number of their row and written
back as they stand. ``iconv`` turns the characters of the DOS
version, which are places in CNS 11643, into Unicode.

A person of a DOS record is written as the number of his profile in ``profiles.csv``: his abilities, his birth and his family are the
same in both versions, his picture may have another number.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import struct
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Sequence

import gba_export_rom_tables as rom_export
import gba_local_files

from rotk_game.data import expansion_data

ROOT = Path(__file__).resolve().parent
GAME_DATA = ROOT / "rom_free_csv_runtime" / "game_data"
FOLDER = ROOT / "三国志4"
NEEDED = ("MESSAGE.S4", "SNDATA.S4", "TAIKI.S4", "NBDATA.SUI", "MAIN.EXE")
ROSTER = 9  # the part of SNDATA.S4 with the people of the single combats
WATER_MARGIN_PEOPLE = 117

# ---- the shape of the DOS records -------------------------------------------------------------------------------------
HEADER, CITIES, FORCES, OFFICERS = 0x584, 0x94E, 0x1CCA, 0x21C5
CITY_SIZE, FORCE_SIZE, OFFICER_SIZE, PERSON_SIZE = 87, 51, 20, 30
ITEMS, ITEM_SIZE, COLOURS = 9, 20, 0x289  # behind HEADER; the years of the later officers follow the colours
BIOGRAPHIES_BEHIND_249, DATA_SEGMENT = 0x5A00 + 0x37570 + 0x1B28, 0x5A00 + 0x46860
BIOGRAPHY_BANK, BIOGRAPHIES_IN_A_BANK, KEYED_BIOGRAPHIES, OTHER_BIOGRAPHIES = 24, 50, 250, 204

# Columns of the cartridge's files and the byte of the DOS record; None is a byte that only the cartridge has, always 0.
CITY_PLACES = {
    "next_city:u8": 0, "byte_01:x8": None, "first_officer:u16": 1, "first_free:u16": 3, "first_hidden:u16": 5, "first_captive:u16": 7,
    "tribe_force:u8": 9, "byte_0b:x8": 10, "adviser:u16": 11, "chamberlain:u16": 13, "population:u16": 15, "gold:u16": 17, "food:u16": 19,
    "soldiers:u16": 21, "force:u8": 23, "development:u8": 24, "flood_control:u8": 25, "commerce:u8": 26, "technology:u8": 27, "city_class:u8": 28,
    "people_loyalty:u8": 29, "morale:u8": 30, "training:u8": 31, "byte_21:x8": None, "crossbows:u16": 32, "strong_crossbows:u16": 34,
    "horses:u16": 36, "repeating_crossbows:u16": 38, "catapults:u8": 40, "battering_rams:u8": 41, "rice_sell_rate:u8": 42, "rice_buy_rate:u8": 43,
    "crossbow_price:u8": 44, "strong_crossbow_price:u8": 45, "horse_price:u8": 46, "byte_31:x8": None, "invested:u16*4": 47,
    "policy_officers:u16*8": 55, "manufactured:u16": 71, "rice_sell_quota:u16": 73, "rice_buy_quota:u16": 75, "horse_quota:u16": 77,
    "crossbow_quota:u16": 79, "strong_crossbow_quota:u16": 81, "flags_56:x16": 83, "flags_58:x16": 85, "word_5a:x16": None,
}
FORCE_PLACES = {
    "first_officer:u16": 0, "first_city:u8": 2, "bytes_03:x8*5": (None, 3, 4, 5, 6), "alliance_target:u8": 7, "attack_target:u8": 8,
    "break_alliance:u8": 9, "byte_0b:x8": None, "strength:u16": 10, "relations:u8*21": 12, "target_force:u8": 33, "target_city:u8": 34,
    "bytes_25:x8*5": (35, None, 36, 37, 38), "pending_city:u8": 39, "byte_2b:x8": None, "pending_gold:u16": 40, "pending_food:u16": 42,
    "pending_soldiers:u16": 44, "pending_training:u16": 46, "pending_morale:u16": 48, "descriptor:u16": (50, None),
}
OFFICER_PLACES = {
    "next_officer:u16": 0, "bytes_02:x8*2": None, "items:x32": 7, "loyalty:u8": 11, "city:u8": 12, "force:u8": 13, "byte_0b:x8": None,
    "abilities:x32": 14, "office:x16": 18,
}
PERSON_PLACES = {"key:u16": 20, "parent:u16": 22, "compatibility:u8": 24, "birth:u8": 25, "family:u8": 26, "personality:x8": 27, "traits:x16": 28}
STATS = ("leadership:u8", "martial:u8", "intelligence:u8", "politics:u8", "charm:u8")

SCENARIO_NAMES = ("scenario_id", "year:u16", "month:u8", "season:u8", "forces:u16", "officers:u16", "appearances:u16", "half_0a:x16",
                  "items:u16*64", "colours:u8*21", "bytes_a1:x8*3")
CITY_NAMES, FORCE_NAMES = ("city_id", *CITY_PLACES), ("force_id", *FORCE_PLACES)
OFFICER_NAMES, APPEARANCE_NAMES = ("officer_id", *OFFICER_PLACES, "profile:u16"), ("place", "year:u8", *OFFICER_PLACES, "profile:u16")
PEOPLE_NAMES = ("person", "name_ja:text9", "reading:text11", *PERSON_PLACES, *STATS, "byte_23:x8", "items:x32", "loyalty:u8", "abilities:x32", "office:x16",
                "name_chs", "name_cht", "name_en")
ROSTER_NAMES = ("officer_id", "profile", "birth:u8", "traits:x16", "items:x32", "abilities:x32", "office:x16")
BIOGRAPHY_NAMES = ("profile_id", "text_chs", "text_cht")
MESSAGE_NAMES = ("message", "part", "dos", "code", "places", "text_ja", "text_chs", "text_cht", "text_en")

# The messages of the DOS version that the cartridge has no counterpart for, and the bank of 1000 in which the game keeps them.
MESSAGE_RANGES = ((34, 0, 31, 34000), (35, 0, 110, 35000), (37, 0, 15, 37000), (17, 33, 61, 38000), (6, 26, 29, 39000), (15, 15, 18, 40000))

# What the log says of them: the first and the last message, the kind of event, the people in the places, the result.
MESSAGE_EVENT_NAMES = ("first", "last", "family", "roles", "result")
_ONE, _TWO = "a1=target a2=other", "a1=actor a2=target"
MESSAGE_EVENTS = (
    (34000, 34030, "label", "", ""), (35000, 35061, "special", _ONE, ""), (35062, 35064, "special", _ONE, "accepted"),
    (35065, 35065, "special", _ONE, "refused"), (35066, 35075, "special", _ONE, ""), (35076, 35077, "special", _ONE, "accepted"),
    (35078, 35080, "special", _ONE, "success"), (35081, 35082, "special", _ONE, "refused"), (35083, 35084, "special", _ONE, "failure"),
    (35085, 35091, "special", _ONE, ""), (35092, 35095, "special", _ONE, "accepted"), (35096, 35098, "special", _ONE, "refused"),
    (35099, 35099, "special", _ONE, ""), (35100, 35100, "special", _TWO, ""), (35101, 35102, "special", _ONE, ""),
    (35103, 35103, "special", _ONE, "accepted"), (35104, 35104, "special", _ONE, "refused"), (35105, 35106, "special", _ONE, ""),
    (35107, 35108, "special", _ONE, "accepted"), (35109, 35109, "special", _ONE, "refused"), (37000, 37014, "officer", _ONE, ""),
    (38000, 38027, "force", _ONE, ""), (39000, 39002, "label", "", ""), (40000, 40002, "battle", "a1=actor a2=target", ""),
)


# ---- the texts --------------------------------------------------------------------------------------------------------
_TRAILS = (*range(0x30, 0x3A), *range(0x41, 0x5B), *range(0x61, 0x7B), *range(0x80, 0xFE))
_PLACE = {trail: at for at, trail in enumerate(_TRAILS)}


def _plane(lead: bytes) -> dict[int, str]:
    raw = b"".join(lead + bytes((row + 0xA1, cell + 0xA1, 10)) for row in range(94) for cell in range(94))
    done = subprocess.run(["iconv", "-c", "-f", "EUC-TW", "-t", "UTF-8"], input=raw, capture_output=True)
    lines = done.stdout.decode("utf-8").split("\n")
    if len(lines) != 94 * 94 + 1:
        raise RuntimeError(f"iconv does not know EUC-TW: {done.stderr[:200]!r}")
    return {place: line for place, line in enumerate(lines) if line}


@lru_cache(maxsize=1)
def _characters() -> dict[int, str]:
    """Planes 1 and 2 of CNS 11643: two rows of 94 for each first byte from 0x81."""
    return _plane(b"") | {94 * 94 + place: one for place, one in _plane(bytes((0x8E, 0xA2))).items()}


def dos_text(raw: bytes) -> str:
    """A control byte is written as ``[05]``."""
    out, at = [], 0
    while at < len(raw):
        high = raw[at]
        if 0x81 <= high <= 0xDE and at + 1 < len(raw) and raw[at + 1] in _PLACE:
            out.append(_characters()[(high - 0x81) * 188 + _PLACE[raw[at + 1]]])
            at += 2
            continue
        out.append(chr(high) if 0x20 <= high < 0x7F or high == 0x0A else f"[{high:02X}]")
        at += 1
    return "".join(out)


def unpacked(raw: bytes) -> list[bytes]:
    """The parts of a file packed as ``LS11``."""
    if raw[:4] != b"LS11":
        raise ValueError("no LS11 file")
    table, at, parts = raw[16:272], 272, []
    while (part := struct.unpack_from(">III", raw, at))[0]:
        parts.append(part)
        at += 12
    return [_part(raw[offset:offset + packed], plain, table) for packed, plain, offset in parts]


def _part(data: bytes, plain: int, table: bytes) -> bytes:
    if len(data) == plain:
        return data
    bits, place, got = "".join(f"{byte:08b}" for byte in data), 0, bytearray()

    def number() -> int:
        nonlocal place
        high, count, more = 0, 0, True
        while more:
            more = bits[place] == "1"
            high = high * 2 + more
            count += 1
            place += 1
        place += count
        return high + int(bits[place - count:place], 2)

    while len(got) < plain:
        code = number()
        if code < 256:
            got.append(table[code])
            continue
        for _ in range(number() + 3):
            got.append(got[len(got) - (code - 256)])
    return bytes(got)


def messages(raw: bytes) -> list[list[str]]:
    """The texts of each bank, with their control bytes, the ends ``[05][05][05]`` included."""
    banks = []
    for bank in unpacked(raw):
        first = int.from_bytes(bank[:2], "little")
        places = [*struct.unpack_from(f"<{first // 2}H", bank), len(bank)]
        banks.append([dos_text(bank[start:end]) for start, end in zip(places, places[1:])])
    return banks


_END, _NAME = "[05][05][05]", re.compile(r"\[02\]\[(0[1-9])\]d|\[01\]C\[(..)\]\[00\]")  # a person, a message for its place
_VALUE = r"(?:\[02\]\[1[45]\]\d+|\[02\]\[0[1-9A-F]\]\[[0-9A-F]{2}\]|\d+)"  # a chance or a random number, a field of a person, a number
_TEST = rf"{_VALUE}(?:\[04\][=>]{_VALUE})?"
_CODE = re.compile(rf"\[01\](?:I{_TEST}(?:\[06\]&{_TEST})*|S{_VALUE})")


# the signs that our files write in another way; 曄 and 佗 are those of the names 劉曄 and 華佗
_SIGNS = str.maketrans({"“": "「", "”": "」", "﹑": "、", "・": "·", "彞": "彝", "瞱": "曄", "詑": "佗"})


def spoken(bank: int, text: str) -> str:
    """A sentence as our files write it: in one line, 。 for ．, 「」 for “” and without the full stop at its end."""
    lines = [line.strip(" ") for line in re.split(r"[/\n]", text)]
    if bank == 34:  # what the thing does, then what it is
        gives = ("　" if "＋" in lines[0] else "").join(line for line in lines[:2] if line)
        lines = [gives and gives + "　", *lines[2:]]
    if bank == 6 and text:  # the title of a scenario stands behind its date
        lines = [line.split(" ", 2)[2] for line in lines]
    text = "".join(lines).replace("・・・", "……").replace("到那裡去了？", "到哪裡去了？").translate(_SIGNS)
    return text.replace("．」", "」").strip().removesuffix("．").removesuffix("，").replace("．", "。")


def message_parts(bank: int, text: str) -> list[tuple[str, str, str]]:
    """Each wording of a message: the codes before it, the values in its places, the sentence with ``%s``."""
    out = []
    for piece in text.split(_END):
        if "[01]J" in piece:  # goes on with another message; the game itself decides that
            continue
        found = _CODE.match(piece)
        code, words = (found.group(), piece[found.end():]) if found else ("", piece)
        said = spoken(bank, _NAME.sub("%s", words))
        if said and said != "[00]":
            code = re.sub(r"\[(..)\]", lambda one: f"<{one[1].lower()}>", code)
            out.append((code, " ".join(str(int(one)) if one else f"C{int(message, 16)}" for one, message in _NAME.findall(words)), said))
    return out


# ---- the records ------------------------------------------------------------------------------------------------------
def scenario_parts(raw: bytes) -> list[bytes]:
    count = int.from_bytes(raw[:2], "little")
    first = 2 + 6 * count
    table = [struct.unpack_from("<IH", raw, 2 + 6 * at) for at in range(count)]
    return [raw[first + start:first + start + size] for start, size in table]


def columns(places: dict[str, Any], record: bytes, size: int) -> dict[str, str]:
    """The columns of the cartridge out of a DOS record; every byte of the record must have its column."""
    out, used = {}, set()
    for name, place in places.items():
        kind, _, count = name.partition(":")[2].partition("*")
        width, count = int(kind[1:]) // 8, int(count or 1)
        at = [None if place is None else place + one for one in range(width * count)] if not isinstance(place, tuple) else place
        used.update(one for one in at if one is not None)
        raw = bytes(0 if one is None else record[one] for one in at)
        values = [int.from_bytes(raw[one:one + width], "little") for one in range(0, len(raw), width)]
        out[name] = " ".join(str(value) if kind[0] == "u" else f"0x{value:0{2 * width}X}" for value in values)
    left = {at: record[at] for at in range(size) if at not in used and record[at]}
    if left:
        raise ValueError(f"the DOS record has values without a column: {left}")
    return out


class People:
    """The number of a profile for a person of the DOS version."""

    def __init__(self) -> None:
        with (GAME_DATA / "profiles.csv").open(encoding="utf-8-sig", newline="") as file:
            self.rows = list(csv.DictReader(file))
        self.by_stats: dict[tuple[int, ...], list[dict[str, str]]] = {}
        for row in self.rows:
            self.by_stats.setdefault(tuple(int(row[name]) for name in STATS), []).append(row)
        self.keys: dict[int, int] = {}  # the key of the DOS version by the number of the profile

    def number(self, officer: bytes, person: bytes) -> int:
        rows = self.by_stats.get(tuple(officer[2:7]), [])
        if len(rows) > 1:  # the four tribes
            name = dos_text(person[:14].split(b"\0")[0])
            rows = [row for row in rows if row["name_cht"] == name]
        if len(rows) != 1:
            raise ValueError(f"{len(rows)} profiles for the DOS person {dos_text(person[:14])}")
        own = columns(PERSON_PLACES, person[:0x1E], 0)
        for name in ("parent:u16", "compatibility:u8", "family:u8", "personality:x8"):
            if int(own[name], 0) != int(rows[0][name], 0):
                raise ValueError(f"{name} of the profile {rows[0]['profile_id']} is another one in the DOS version")
        number = int(rows[0]["profile_id"])
        self.keys[number] = int(own["key:u16"])
        return number


def officers(body: bytes) -> list[tuple[bytes, bytes]]:
    """20 bytes of each officer, behind them 30 of each person."""
    count = len(body) // (OFFICER_SIZE + PERSON_SIZE)
    people = body[OFFICER_SIZE * count:]
    return [(body[OFFICER_SIZE * at:OFFICER_SIZE * (at + 1)], people[PERSON_SIZE * at:PERSON_SIZE * (at + 1)]) for at in range(count)]


def later_officers(body: bytes) -> list[tuple[bytes, bytes]]:
    size = OFFICER_SIZE + PERSON_SIZE
    return [(body[at:at + OFFICER_SIZE], body[at + OFFICER_SIZE:at + size]) for at in range(0, len(body), size)]


def header(scenario: int, body: bytes) -> dict[str, str]:
    year, month, season, forces, people, later = struct.unpack_from("<HBBBHH", body, HEADER)
    items = []
    for at in range(32):
        holder, _kind, flag = struct.unpack_from("<HBB", body, HEADER + ITEMS + ITEM_SIZE * at)
        items += [holder, flag]
    colours = body[HEADER + COLOURS:HEADER + COLOURS + 21]
    values = (scenario, year, month, season, forces, people, later, "0x0000", " ".join(map(str, items)), " ".join(map(str, colours)), "0x00 0x00 0x00")
    return dict(zip(SCENARIO_NAMES, map(str, values)))


def _own_rows(relative: str, *key: str) -> dict[tuple[str, ...], dict[str, str]]:
    path = GAME_DATA / relative
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        return {tuple(row[name] for name in key): row for row in csv.DictReader(file)}


def build(folder: Path) -> dict[str, tuple[Sequence[str], list[dict[str, Any]]]]:
    """The names of the columns and the rows of every file."""
    files = {name: (folder / name).read_bytes() for name in NEEDED}
    scenarios, waiting = scenario_parts(files["SNDATA.S4"]), scenario_parts(files["TAIKI.S4"])
    people = People()
    out: dict[str, tuple[Sequence[str], list[dict[str, Any]]]] = {}
    for body, later in zip(scenarios, waiting):  # every person of the DOS version, for the keys of the biographies
        for officer, person in (*officers(body[OFFICERS:]), *later_officers(later)):
            people.number(officer, person)
    out[expansion_data.SCENARIOS_PATH] = SCENARIO_NAMES, [header(scenario, scenarios[scenario]) for scenario in expansion_data.NEW_SCENARIOS]
    for scenario in expansion_data.NEW_SCENARIOS:
        body, later = scenarios[scenario], later_officers(waiting[scenario])
        name = f"{expansion_data.DIRECTORY}/scenario_{scenario}"
        out[f"{name}_cities.csv"] = CITY_NAMES, [
            {"city_id": at, **columns(CITY_PLACES, body[CITIES + CITY_SIZE * at:], CITY_SIZE)} for at in range(43)]
        out[f"{name}_forces.csv"] = FORCE_NAMES, [
            {"force_id": at, **columns(FORCE_PLACES, body[FORCES + FORCE_SIZE * at:], FORCE_SIZE)} for at in range(25)]
        out[f"{name}_officers.csv"] = OFFICER_NAMES, [
            {"officer_id": at, **columns(OFFICER_PLACES, officer, 0), "profile:u16": people.number(officer, person)}
            for at, (officer, person) in enumerate(officers(body[OFFICERS:]), 1)]
        years = body[HEADER + COLOURS + 21:][:len(later)]
        out[f"{name}_appearances.csv"] = APPEARANCE_NAMES, [
            {"place": at, "year:u8": years[at], **columns(OFFICER_PLACES, officer, 0), "profile:u16": people.number(officer, person)}
            for at, (officer, person) in enumerate(later)]
    out[expansion_data.WATER_MARGIN_PATH] = PEOPLE_NAMES, list(water_margin(files["NBDATA.SUI"]))
    out[expansion_data.DUELISTS_PATH] = ROSTER_NAMES, [
        {"officer_id": at, "profile": people.number(officer, person), **{name: columns(PERSON_PLACES, person, 0)[name] for name in ("birth:u8", "traits:x16")},
         **{name: columns(OFFICER_PLACES, officer, 0)[name] for name in ("items:x32", "abilities:x32", "office:x16")}}
        for at, (officer, person) in enumerate(officers(scenarios[ROSTER][OFFICERS:]), 1)]
    banks = messages(files["MESSAGE.S4"])
    out[expansion_data.BIOGRAPHIES_PATH] = BIOGRAPHY_NAMES, list(biographies(files["MAIN.EXE"], banks, people.keys))
    out[expansion_data.MESSAGES_PATH] = MESSAGE_NAMES, list(message_rows(banks))
    out[expansion_data.EVENT_MESSAGES_PATH] = MESSAGE_EVENT_NAMES, [dict(zip(MESSAGE_EVENT_NAMES, row, strict=True)) for row in MESSAGE_EVENTS]
    return out


def water_margin(raw: bytes) -> Iterable[dict[str, Any]]:
    own = _own_rows(expansion_data.WATER_MARGIN_PATH, "person")
    for at, (officer, person) in enumerate(officers(raw[:WATER_MARGIN_PEOPLE * (OFFICER_SIZE + PERSON_SIZE)])):
        ours, record = own.get((str(at),), {}), columns(OFFICER_PLACES, officer, 0)
        yield {
            "person": at, "name_ja:text9": ours.get("name_ja:text9", ""), "reading:text11": ours.get("reading:text11", ""), **columns(PERSON_PLACES, person, 0),
            **dict(zip(STATS, officer[2:7])), "byte_23:x8": "0x00", **{name: record[name] for name in ("items:x32", "loyalty:u8", "abilities:x32", "office:x16")},
            "name_chs": ours.get("name_chs", ""), "name_cht": dos_text(person[:14].split(b"\0")[0]), "name_en": ours.get("name_en", ""),
        }


def biographies(program: bytes, banks: list[list[str]], keys: dict[int, int]) -> Iterable[dict[str, Any]]:
    """The place of a biography is the key of the person up to 249; the others stand in a table of 204 keys behind them."""
    others = struct.unpack_from(f"<{OTHER_BIOGRAPHIES}H", program, BIOGRAPHIES_BEHIND_249)
    own = _own_rows(expansion_data.BIOGRAPHIES_PATH, "profile_id")
    for number, key in sorted(keys.items()):
        if key < KEYED_BIOGRAPHIES:
            place = key
        elif key in others:
            place = KEYED_BIOGRAPHIES + others.index(key)
        else:
            continue
        bank, at = divmod(place, BIOGRAPHIES_IN_A_BANK)
        if at >= len(banks[BIOGRAPHY_BANK + bank]):
            continue
        yield {"profile_id": number, "text_chs": own.get((str(number),), {}).get("text_chs", ""),
               "text_cht": spoken(BIOGRAPHY_BANK, banks[BIOGRAPHY_BANK + bank][at].split(_END)[0])}


def message_rows(banks: list[list[str]]) -> Iterable[dict[str, Any]]:
    own = _own_rows(expansion_data.MESSAGES_PATH, "message", "part")
    for bank, first, end, number in MESSAGE_RANGES:
        for at in range(first, end):
            for part, (code, places, text) in enumerate(message_parts(bank, banks[bank][at])):
                key = str(number + at - first), str(part)
                ours = own.get(key, {})
                yield {"message": key[0], "part": key[1], "dos": f"{bank}.{at}", "code": code, "places": places, "text_ja": ours.get("text_ja", ""),
                       "text_chs": ours.get("text_chs", ""), "text_cht": text, "text_en": ours.get("text_en", "")}


# ---- the files --------------------------------------------------------------------------------------------------------
def csv_bytes(names: Sequence[str], rows: Iterable[dict[str, Any]]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, names, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return ("\ufeff" + out.getvalue()).encode("utf-8")


def write(folder: Path) -> None:
    built = {relative: csv_bytes(names, rows) for relative, (names, rows) in build(folder).items()}
    (GAME_DATA / expansion_data.DIRECTORY).mkdir(exist_ok=True)
    for relative, data in built.items():
        (GAME_DATA / relative).write_bytes(data)
    write_manifest()


def write_manifest() -> None:
    (GAME_DATA / "manifest.json").write_bytes(rom_export.manifest_bytes({relative: (GAME_DATA / relative).read_bytes() for relative in rom_export.KINDS}))


def differences(folder: Path) -> list[str]:
    out = []
    for relative, (names, rows) in build(folder).items():
        path = GAME_DATA / relative
        if not path.is_file():
            out.append(f"{relative} is missing")
        elif path.read_bytes() != csv_bytes(names, rows):
            out.append(f"{relative} differs from the DOS version")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the data of the expansion from the DOS version")
    parser.add_argument("--folder", type=Path, default=FOLDER, help="where the DOS version stands")
    parser.add_argument("--check", action="store_true", help="compare the files with the DOS version, write nothing")
    args = parser.parse_args(argv)
    missing = [name for name in NEEDED if not (args.folder / name).is_file()]
    if missing or shutil.which("iconv") is None:
        absent = gba_local_files.LocalFileMissing(missing[0], f"--folder with {', '.join(NEEDED)} of your own DOS version") if missing else (
            gba_local_files.LocalFileMissing("iconv", "a program iconv that knows EUC-TW"))
        return gba_local_files.finish("dos_export_expansion", "", (gba_local_files.left_out("the data of the expansion beside the DOS version", absent),), ())
    if not args.check:
        write(args.folder)
    problems = differences(args.folder)
    count = sum(len(rows) for _names, rows in build(args.folder).values())
    return gba_local_files.finish("dos_export_expansion", f"{count} rows of {len(expansion_data.PATHS)} files beside the DOS version", (), problems)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("dos_export_expansion", main))
