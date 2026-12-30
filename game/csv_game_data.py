"""The people, cities and texts for the standalone CLI runtime: the cartridge's own from ``game_data``, our translations from ``texts``."""

from __future__ import annotations

import csv
from pathlib import Path

from . import assets as _assets
from . import expansion_data as _expansion_data
from . import profile_runtime as _profile
from . import reference_text as _reference_text
from . import rom_tables as _rom_tables


GLOBAL_RUNTIME_TEMPLATE_08219238 = 0x08219238
STATIC_CITIES_0821C724 = 0x0821C724
STATIC_CITY_SIZE = 0x20
GLOBAL_RUNTIME_02013500_SIZE = 0x588
REFERENCE_TEXT_PATH = _reference_text.REFERENCE_TEXT_PATH
EVENT_PATHS = ("texts/event_texts.csv", "texts/event_messages.csv")
PEOPLE_NAMES_PATH, CITY_NAMES_PATH = "texts/people_names.csv", "texts/city_names.csv"
PATHS = (REFERENCE_TEXT_PATH, *EVENT_PATHS, PEOPLE_NAMES_PATH, CITY_NAMES_PATH)
ANNUAL_APPEARANCE_COUNTS = (296, 235, 200, 160, 114, 60)
ANNUAL_APPEARANCE_RECORD_SIZE = 0x14
APPEARANCE_POINTERS_081F6D10 = 0x081F6D10
APPEARANCE_YEAR_POINTERS_081F6D28 = 0x081F6D28
_PROFILE_DISPLAY_NAMES: dict[Path, dict[int, dict[str, str]]] = {}


def _asset_dir(root: str | Path | None = None) -> Path:
    return Path(root).resolve() if root is not None else _assets.resolve_asset_dir()


def _read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"missing CSV game-data file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        return [dict(row) for row in csv.DictReader(fp)]


def read_global_runtime_template_02013500(root: str | Path | None = None) -> bytes:
    return _rom_tables.tables(root).read(GLOBAL_RUNTIME_TEMPLATE_08219238, GLOBAL_RUNTIME_02013500_SIZE)


def read_profile_table_082095c0(root: str | Path | None = None) -> bytes:
    """The 462 people of the cartridge."""
    return _rom_tables.tables(root).read(_profile.GBA_PROFILE_ROM_BANK_BASE, _profile.GBA_PROFILE_ROM_COUNT * _profile.GBA_PROFILE_STRIDE)


def read_annual_appearance_tables(scenario_id: int, root: str | Path | None = None) -> tuple[bytes, bytes]:
    """Read the source-only tables consumed by GBA ``0x0806A790``."""
    sid = int(scenario_id)
    if sid in _expansion_data.NEW_SCENARIOS:
        later = _expansion_data.data().scenario(sid).later
        return b"".join(record for _year, record in later), bytes(year for year, _record in later)
    if not 0 <= sid < len(ANNUAL_APPEARANCE_COUNTS):
        raise ValueError(f"annual appearance scenario id must be 0..8, got {sid}")
    count = int(ANNUAL_APPEARANCE_COUNTS[sid])
    tables = _rom_tables.tables(root)
    records = tables.read(tables.u32(APPEARANCE_POINTERS_081F6D10 + 4 * sid), count * ANNUAL_APPEARANCE_RECORD_SIZE)
    return records, tables.read(tables.u32(APPEARANCE_YEAR_POINTERS_081F6D28 + 4 * sid), count)


def _static_city_record(city_id: int, root: str | Path | None = None) -> bytes:
    return _rom_tables.tables(root).read(STATIC_CITIES_0821C724 + int(city_id) * STATIC_CITY_SIZE, STATIC_CITY_SIZE)


def read_static_city_names(root: str | Path | None = None) -> dict[int, dict[str, str]]:
    """City names by city number: the cartridge's own and our translations."""
    rows = _read_rows(_assets.GAME_DIR / CITY_NAMES_PATH)
    return {int(row["city_id"]): _names(row, _static_city_record(int(row["city_id"]), root)[:0x0C]) for row in rows}


def _names(row: dict[str, str], japanese: bytes) -> dict[str, str]:
    return {"chs": row["name_chs"], "cht": row["name_cht"], "ja": _profile.decode_gba_cp932_text(japanese), "en": row["name_en"]}


def read_profile_display_names(root: str | Path | None = None) -> dict[int, dict[str, str]]:
    """The names of the 462 people by the number of their profile: the cartridge's own and our translations."""
    asset_dir = _asset_dir(root)
    names = _PROFILE_DISPLAY_NAMES.get(asset_dir)
    if names is not None:
        return names
    table, stride = read_profile_table_082095c0(root), _profile.GBA_PROFILE_STRIDE
    names = {}
    for row in _read_rows(_assets.GAME_DIR / PEOPLE_NAMES_PATH):
        index = int(row["profile_id"])
        names[index] = _names(row, table[index * stride:index * stride + 9])
    _PROFILE_DISPLAY_NAMES[asset_dir] = names
    return names


def load_reference_texts(root: str | Path | None = None) -> dict[int, dict[str, str]]:
    """The rows of ``game_text.csv`` with ``text_ja``, the cartridge's own text at their address: ``\\n`` is a line end, ``\\x1B`` the colour sign."""
    rows, tables = _read_rows(_assets.GAME_DIR / REFERENCE_TEXT_PATH), _rom_tables.tables(root)
    out: dict[int, dict[str, str]] = {}
    required = set(_reference_text.REFERENCE_TEXT_FIELDNAMES)
    for row in rows:
        missing = sorted(required - set(row))
        if missing:
            raise ValueError(f"reference text row is missing columns: {missing}")
        string_id = int(row["string_id"])
        if string_id in out:
            raise ValueError(f"duplicate reference text string_id: {string_id}")
        text = _profile.decode_gba_cp932_text(tables.cstring(int(row["address"], 16)))
        out[string_id] = {**row, "text_ja": text.replace("\\", "\\\\").replace("\n", "\\n").replace("\x1b", "\\x1B")}
    return out


def load_event_rows() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """The event each text and each run of messages tells, and who stands in its places."""
    texts, messages, added = (_read_rows(_assets.GAME_DIR / path) for path in (*EVENT_PATHS, _expansion_data.EVENT_MESSAGES_PATH))
    return texts, messages + added


__all__ = [
    "read_global_runtime_template_02013500", "read_profile_table_082095c0", "read_annual_appearance_tables",
    "read_profile_display_names", "read_static_city_names", "load_reference_texts", "load_event_rows", "EVENT_PATHS", "PATHS",
]
