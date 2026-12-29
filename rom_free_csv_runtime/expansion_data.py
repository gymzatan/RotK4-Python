"""The data of the expansion, which only the Chinese DOS version of the game has: ``game_data/expansion``, written by ``dos_export_expansion.py``.

The cartridge knows nothing of them, and no rule reads them while the expansion is off. The records of the three scenarios have the
shape of the cartridge's own, and so have the people; a message is put together with the codes of the cartridge's messages, so that
``0x080771F0`` reads it like one of them.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from . import assets as _assets
from . import profile_runtime as _profile
from . import rom_tables as _rom_tables

DIRECTORY = "expansion"
NEW_SCENARIOS = (6, 7, 8)
SCENARIOS_PATH = f"{DIRECTORY}/scenarios.csv"
SCENARIO_PATHS = tuple(f"{DIRECTORY}/scenario_{scenario}_{kind}.csv" for scenario in NEW_SCENARIOS for kind in ("cities", "forces", "officers", "appearances"))
WATER_MARGIN_PATH, DUELISTS_PATH = f"{DIRECTORY}/water_margin.csv", f"{DIRECTORY}/duelists.csv"
BIOGRAPHIES_PATH, MESSAGES_PATH = f"{DIRECTORY}/biographies.csv", f"{DIRECTORY}/messages.csv"
EVENT_MESSAGES_PATH = f"{DIRECTORY}/event_messages.csv"  # the rows of ``event_messages.csv`` for the messages here
PATHS = (SCENARIOS_PATH, *SCENARIO_PATHS, WATER_MARGIN_PATH, DUELISTS_PATH, BIOGRAPHIES_PATH, MESSAGES_PATH, EVENT_MESSAGES_PATH)

LANGUAGES = ("ja", "chs", "cht", "en")
FIRST_MESSAGE = 34000  # the cartridge ends with the bank 25
TREASURES, EVENTS, EDITING, HEIRS, TITLES, WINNERS = 34000, 35000, 37000, 38000, 39000, 40000
TREASURE_STORIES = 31  # the last of the 32 records is no treasure
# What the rules ask about the scenario in the memory, by its number at 0x02013505, which counts from 1.
FIRST_YEARS = {7: 189, 8: 190, 9: 224}  # the year of the header
FIRST_MONTHS = {7: 189 * 12 + 6, 8: 190 * 12 + 5, 9: 225 * 12 + 1}  # from which the level counts
EMPERORS = {7: (59,), 9: (35, 60)}  # the keys of the rulers who call themselves emperor
ZHUGE_LIANG_WAITS = {7: 16, 8: 16}  # the city of his hut
OFFICER_LAYOUT = "u16 x8*2 x32 u8 u8 u8 x8 x32 x16 u16"  # a runtime-A record

_END = b"\x05\x05\x05"


class Scenario(NamedTuple):
    header: bytes
    cities: bytes
    forces: bytes
    officers: bytes  # runtime-A records of the officers 1, 2, 3 ...
    later: tuple[tuple[int, bytes], ...]  # the year less 100 and the record of each officer who appears later


class Person(NamedTuple):
    """One of 水滸傳: the 36 bytes of his profile, his runtime-A record without a number, his names."""

    profile: bytes
    officer: bytes
    names: dict[str, str]


class Duelist(NamedTuple):
    """One of the people of the single combats."""

    profile: int
    birth: int
    traits: int
    items: int
    abilities: int
    office: int


def of_scenario(state: Any, table: dict[int, Any], otherwise: Any) -> Any:
    """What one of the tables above has for the scenario in the memory; ``otherwise`` for those of the cartridge."""
    return table.get(state.scenario_id + 1, otherwise) if state.expansion else otherwise


def _records(names: list[str], rows: list[list[str]], left_out: tuple[str, ...] = ()) -> list[bytes]:
    fields = [at for at, name in enumerate(names) if ":" in name and name not in left_out]
    layout = _rom_tables.parse_layout(" ".join(names[at].partition(":")[2] for at in fields))
    return [_rom_tables.row_bytes(layout, " ".join(row[at] for at in fields)) for row in rows]


class Expansion:
    """All files of one ``game_data`` folder."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._banks: dict[int, bytes] = {}

    def _dicts(self, relative: str) -> list[dict[str, str]]:
        names, rows = _rom_tables.table(self.root, relative)
        return [dict(zip(names, row, strict=True)) for row in rows]

    @lru_cache(maxsize=None)
    def scenario(self, scenario_id: int) -> Scenario:
        names, rows = _rom_tables.table(self.root, SCENARIOS_PATH)
        header = _records(names, [row for row in rows if int(row[0]) == scenario_id])
        parts = {kind: _rom_tables.table(self.root, f"{DIRECTORY}/scenario_{scenario_id}_{kind}.csv") for kind in ("cities", "forces", "officers", "appearances")}
        names, rows = parts["appearances"]
        years = [int(row[names.index("year:u8")]) for row in rows]
        return Scenario(
            header[0], *(b"".join(_records(*parts[kind])) for kind in ("cities", "forces", "officers")),
            tuple(zip(years, _records(names, rows, ("year:u8",)), strict=True)))

    @lru_cache(maxsize=None)
    def messages(self) -> list[dict[str, str]]:
        return self._dicts(MESSAGES_PATH)

    def message_bank(self, bank: int) -> bytes:
        """The halfword offsets of the messages, then their texts, as the cartridge has them."""
        if bank not in self._banks:
            texts: list[bytes] = []
            for row in self.messages():
                group, place = divmod(int(row["message"]), _rom_tables.MESSAGES_PER_BANK)
                if group != bank:
                    continue
                if place == len(texts):
                    texts.append(b"")
                elif place != len(texts) - 1:
                    raise ValueError(f"{MESSAGES_PATH} has no row for the message {bank * _rom_tables.MESSAGES_PER_BANK + len(texts)}")
                texts[-1] += _sentence(row)
            if not texts:
                raise LookupError(f"no message bank {bank}")
            offsets, at = [], 2 * len(texts)
            for text in texts:
                offsets.append(at.to_bytes(2, "little"))
                at += len(text)
            self._banks[bank] = b"".join(offsets + texts)
        return self._banks[bank]

    def message(self, number: int, language: str) -> str:
        """A message with one wording and without codes: the title of a scenario, the words about a treasure."""
        row, = (row for row in self.messages() if int(row["message"]) == number)
        return row[f"text_{language}"]

    @lru_cache(maxsize=None)
    def water_margin(self) -> tuple[Person, ...]:
        names, rows = _rom_tables.table(self.root, WATER_MARGIN_PATH)
        own = ("items:x32", "loyalty:u8", "abilities:x32", "office:x16")
        people = []
        for row, profile in zip(rows, _records(names, rows, own), strict=True):
            one = dict(zip(names, row, strict=True))
            officer = _rom_tables.row_bytes(_rom_tables.parse_layout(OFFICER_LAYOUT), " ".join((
                "65535 0x00 0x00", one["items:x32"], one["loyalty:u8"], "0 255 0x00", one["abilities:x32"], one["office:x16"], "0")))
            people.append(Person(profile, officer, {"ja": _profile.decode_gba_cp932_text(profile[:9]), **{lang: one[f"name_{lang}"] for lang in LANGUAGES[1:]}}))
        return tuple(people)

    @lru_cache(maxsize=None)
    def duelists(self) -> tuple[Duelist, ...]:
        return tuple(Duelist(*(int(row[name], 0) for name in ("profile", "birth:u8", "traits:x16", "items:x32", "abilities:x32", "office:x16"))) for row in self._dicts(DUELISTS_PATH))

    @lru_cache(maxsize=None)
    def biographies(self) -> dict[int, dict[str, str]]:
        """What is told about a person, by the number of his profile; there is only the Chinese."""
        return {int(row["profile_id"]): {"chs": row["text_chs"], "cht": row["text_cht"]} for row in self._dicts(BIOGRAPHIES_PATH)}

    def sentences(self) -> list[dict[str, str]]:
        """Every wording of every message and every name in all languages."""
        return [{lang: row[f"text_{lang}"] for lang in LANGUAGES} for row in self.messages()] + [person.names for person in self.water_margin()]


def _sentence(row: dict[str, str]) -> bytes:
    """The codes of a wording, the Japanese with the values in its places, the end."""
    places = [f"<01>C<{int(place[1:]):02x}><00>" if place[0] == "C" else f"<02><{int(place):02x}>d" for place in row["places"].split()]
    parts = row["text_ja"].split("%s")
    if len(parts) != len(places) + 1:
        raise ValueError(f"the message {row['message']} has {len(places)} values and {len(parts) - 1} places")
    text = parts[0] + "".join(place + part for place, part in zip(places, parts[1:], strict=True))
    return _rom_tables.text_bytes(row["code"] + text) + _END


@lru_cache(maxsize=None)
def data(root: str | Path | None = None) -> Expansion:
    """The data of the ``game_data`` folder in use."""
    return Expansion(_assets.resolve_asset_dir(root))


__all__ = [
    "BIOGRAPHIES_PATH", "DIRECTORY", "DUELISTS_PATH", "Duelist", "EDITING", "EMPERORS", "EVENTS", "EVENT_MESSAGES_PATH", "Expansion", "FIRST_MESSAGE", "FIRST_MONTHS", "FIRST_YEARS",
    "HEIRS", "MESSAGES_PATH",
    "NEW_SCENARIOS", "PATHS", "Person", "SCENARIOS_PATH", "Scenario", "TITLES", "TREASURES", "TREASURE_STORIES", "WATER_MARGIN_PATH", "WINNERS",
    "ZHUGE_LIANG_WAITS", "data", "of_scenario",
]
