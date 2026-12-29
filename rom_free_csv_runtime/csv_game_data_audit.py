"""Audit the CSV-only gameplay data pack."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from typing import Any, Sequence
import unicodedata

import assets as _assets
import audit_result
import run_game as _run_game

_run_game._install_package_shell()
from rotk_game.data import battle_data as _battle_data
from rotk_game.data import csv_game_data as _csv_data
from rotk_game.data import expansion_data as _expansion_data
from rotk_game.data import reference_text as _reference_text
from rotk_game.data import rom_tables as _rom_tables
from rotk_game.data import scenario_data as _scenario_data


REFERENCE_TEXT_COUNT = 1322  # rows of game_text.csv
DISALLOWED_SUFFIXES = frozenset((
    ".bin",
    ".4bpp",
    ".png",
    ".bmp",
    ".pgm",
    ".mid",
    ".midi",
    ".wav",
    ".m4a",
    ".gba",
))


def _audit_records(asset_dir: Path, tables: Any) -> list[dict[str, Any]]:
    """Every row of the record files carries its number and lies where the pointer tables of the cartridge look for it."""
    def rows(relative: str, number: str, first: int, address: int, stride: int, count: int) -> list[dict[str, str]]:
        have = _csv_data._read_rows(asset_dir / relative)
        want = [(first + index, address + index * stride) for index in range(count)]
        if [(int(row[number]), int(row["address"], 16)) for row in have] != want:
            raise AssertionError(f"{relative}: numbers or addresses of its {len(have)} rows are not those of the {count} records")
        return have

    rows(_rom_tables.STATIC_CITIES_PATH, "city_id", 0, 0x0821C724, 0x20, 43)
    rows(_rom_tables.PROFILES_PATH, "profile_id", 0, 0x082095C0, 0x24, 462)
    headers = rows(_rom_tables.SCENARIOS_PATH, "scenario_id", 0, tables.u32(0x081F7F48), 0xA4, 6)
    for sid, header in enumerate(headers):
        rows(_rom_tables.CITIES_PATHS[sid], "city_id", 0, tables.u32(0x080F9CC0 + 4 * sid), 0x5C, 43)
        rows(_rom_tables.FORCES_PATHS[sid], "force_id", 0, tables.u32(0x081E5E2C + 4 * sid), 0x38, 25)
        rows(_rom_tables.OFFICERS_PATHS[sid], "officer_id", 1, tables.u32(0x081E1914 + 4 * sid), 0x14, int(header["officers:u16"]))
        if int(header["appearances:u16"]) != _csv_data.ANNUAL_APPEARANCE_COUNTS[sid]:
            raise AssertionError(f"scenario {sid}: another number of officers who appear later")
    return headers


# The signs of a language: simplified texts keep to GB 2312 and traditional ones to Big5. These rarer signs of names, and of
# the marks and words beside them, are in neither list and right all the same.
SIGN_SETS = {"chs": "gb2312", "cht": "big5"}
RARE_SIGNS = {"chs": "·—乾伷傕啰彧惇旻楙毌濬玠珪祎綝纮覈郃郤釭闿", "cht": "伷儁嘞坂～"}
FOREIGN_WORDS = ("menu.language_multilingual", "register.not_on_the_keys")  # rows that show words of the other languages


def _sign_problems(text: str, lang: str) -> list[str]:
    """The signs of a text that its language does not write; a narrow mark behind a wide sign is one of them."""
    wrong = [mark.group() for mark in re.finditer(r"(?<=[^\x00-\xff])[?!,;:]", text)]
    for sign in text:
        if sign not in RARE_SIGNS[lang]:
            try:
                sign.encode(SIGN_SETS[lang])
            except UnicodeEncodeError:
                wrong.append(sign)
    return wrong


def _audit_signs(asset_dir: Path) -> None:
    """Every Chinese text is written with the signs of its language, and no English one holds a Chinese or Japanese sign."""
    problems = []
    for relative, number, column in (
        (_rom_tables.PROFILES_PATH, "profile_id", "name_"), (_rom_tables.STATIC_CITIES_PATH, "city_id", "name_"),
        (_csv_data.REFERENCE_TEXT_PATH, "string_id", "text_"), ("ui_text.csv", "key", ""),
        (_expansion_data.MESSAGES_PATH, "message", "text_"), (_expansion_data.WATER_MARGIN_PATH, "person", "name_"),
        (_expansion_data.BIOGRAPHIES_PATH, "profile_id", "text_"),
    ):
        for row in _csv_data._read_rows(asset_dir / relative):
            if row[number] in FOREIGN_WORDS:
                continue
            for lang in SIGN_SETS:
                text = row[column + lang]
                wrong = _sign_problems(text, lang)
                if wrong or not text.strip():
                    problems.append(f"{relative} {row[number]} {lang}: {wrong} in {text!r}")
            if column + "en" not in row:  # the lives of the officers are told in Chinese alone
                continue
            text = row[column + "en"]
            if not text.strip() or re.search(r"[\u3040-\u30ff\u4e00-\u9fff\uff66-\uff9f]", text):
                problems.append(f"{relative} {row[number]} en: {text!r}")
    if problems:
        raise AssertionError("\n".join(problems))


def _audit_expansion(asset_dir: Path) -> None:
    """The files of the DOS version among themselves: the records of each scenario, the people of the lists, the places of each message."""
    data = _expansion_data.data(asset_dir)
    for scenario_id in _expansion_data.NEW_SCENARIOS:
        new = data.scenario(scenario_id)
        count, later = (int.from_bytes(new.header[at:at + 2], "little") for at in (6, 8))
        years = [year for year, _record in new.later]
        shape = (len(new.header), len(new.cities), len(new.forces), len(new.officers), len(new.later))
        if shape != (0xA4, 43 * 0x5C, 25 * 0x38, count * 0x14, later) or years != sorted(years):
            raise AssertionError(f"scenario {scenario_id} of the expansion: {shape}")
        for record in [new.officers[at:at + 0x14] for at in range(0, len(new.officers), 0x14)] + [record for _year, record in new.later]:
            if len(record) != 0x14 or int.from_bytes(record[0x12:0x14], "little") >= 462:
                raise AssertionError(f"scenario {scenario_id} of the expansion has an officer without a profile: {record.hex()}")
    people = data.water_margin()
    if len(people) != 117 or any(len(person.profile) != 0x24 or len(person.officer) != 0x14 for person in people):
        raise AssertionError("water_margin.csv does not hold 117 people")
    if len(data.duelists()) != 400 or len({one.profile for one in data.duelists()}) != 400 or any(not 0 <= one.profile < 462 for one in data.duelists()):
        raise AssertionError("duelists.csv does not hold 400 different people")
    for row in data.messages():
        places = {lang: row[f"text_{lang}"].count("%s") for lang in _expansion_data.LANGUAGES}
        if set(places.values()) != {len(row["places"].split())} or "%" in row["text_ja"].replace("%s", ""):
            raise AssertionError(f"the message {row['message']} {row['part']} has other places in another language: {places}")
    for bank in sorted({int(row["message"]) // 1000 for row in data.messages()}):
        data.message_bank(bank)


def _audit_named_texts(asset_dir: Path) -> None:
    """Every number of ``game_text.csv`` that the sources name has a row."""
    numbers = set(_csv_data.load_reference_texts(asset_dir))
    for path in sorted(Path(__file__).resolve().parent.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        named = re.findall(r"reference_text\(\s*(\d+)", source)
        for constants in re.findall(r"^GBA_\w+_TEXT_IDS? = (\d+|\([^)]*\))", source, re.M):
            named += re.findall(r"\d+", constants)
        for number in named:
            if int(number) not in numbers:
                raise AssertionError(f"{path.name} names text {number}, which game_text.csv does not hold")


_BAD_EXACT = {
    "453473463",
    "隘隘隘隘隘隘隘隘",
    "ﾘuﾜu炒臚",
}
_BAD_PREFIXES = (
    "DEF_",
    "OFF_",
    "SUP_",
    "MOVEFOR",
    "MOVE_TO_",
    "ATACK_",
    "MAKE_AWAY",
    "TOUSEKI_",
    "SHOOT_",
    "CHARGE_",
    "FIGHT_",
    "MVATK_",
    "MVDEF_",
    "FIRE_TRICK_",
    "APPEAR_BUSHOU",
    "TRICK_ENEMY_",
    "SET_ENSHOU",
    "EVERYTURN",
    "TAIKI_",
    "ENGUN_",
    "DSP_ALL_POINT_SUB",
    "HUCOM_MAIN",
    "NEVER CALL",
    "17__",
    "14__",
    "16__",
    "10bad_",
    "4Draw",
    "5Draw",
)


def is_bad_referenced_text(text: str) -> bool:
    stripped = str(text or "").strip()
    if not stripped:
        return True
    if stripped in _BAD_EXACT:
        return True
    if any(stripped.startswith(prefix) for prefix in _BAD_PREFIXES):
        return True
    if re.fullmatch(r"[A-Z0-9_]+", stripped) and len(stripped) > 8:
        return True

    chars = [ch for ch in stripped if ch not in "\n\r\t\x1b "]
    if any(unicodedata.category(ch)[0] == "C" and ch not in "\n\r\t\x1b" for ch in stripped):
        return True

    halfwidth = sum(0xFF61 <= ord(ch) <= 0xFF9F for ch in chars)
    cjk = sum("\u4e00" <= ch <= "\u9fff" for ch in chars)
    hiragana = sum("\u3040" <= ch <= "\u309f" for ch in chars)
    katakana = sum("\u30a0" <= ch <= "\u30ff" for ch in chars)
    latin = sum(ch.isascii() and (ch.isalpha() or ch.isdigit() or ch in "%_") for ch in chars)

    if halfwidth and (cjk + hiragana + katakana) > 0 and len(chars) <= 8:
        return True
    if len(chars) >= 8 and cjk / max(1, len(chars)) > 0.75 and hiragana + katakana + latin == 0 and len(set(chars)) <= 3:
        return True
    return False


def audit_csv_game_data_pack(asset_dir: Path) -> dict[str, Any]:
    asset_dir = asset_dir.resolve()
    manifest_path = asset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing CSV game-data manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if str(manifest.get("asset_format", "")) != _assets.GBA_CSV_GAME_DATA_FORMAT_ID:
        raise ValueError(f"expected {_assets.GBA_CSV_GAME_DATA_FORMAT_ID}, got {manifest.get('asset_format')!r}")
    if bool(manifest.get("binary_runtime_tables_included", True)):
        raise ValueError("CSV manifest says binary runtime tables are included")
    if bool(manifest.get("media_exports_included", True)):
        raise ValueError("CSV manifest says media exports are included")
    if bool(manifest.get("rom_file_included", True)):
        raise ValueError("CSV manifest says a ROM file is included")

    entries = [dict(entry) for entry in list(manifest.get("entries", []) or []) if isinstance(entry, dict)]
    problems: list[str] = []
    for entry in entries:
        rel = str(entry.get("path", ""))
        path = asset_dir / rel
        if path.suffix.lower() in DISALLOWED_SUFFIXES:
            problems.append(f"disallowed binary/media/ROM file is present in CSV manifest: {rel}")
        if not path.is_file():
            problems.append(f"manifest entry missing on disk: {rel}")
        elif entry.get("size", -1) != path.stat().st_size:
            problems.append(f"manifest size mismatch: {rel}")
        elif str(entry.get("sha256", "")) != sha256(path.read_bytes()).hexdigest():
            problems.append(f"manifest sha256 mismatch: {rel}")
    actual_files = {
        path.relative_to(asset_dir).as_posix()
        for path in asset_dir.rglob("*")
        if path.is_file()
    }
    manifest_files = {str(entry.get("path", "")) for entry in entries}
    extra_files = sorted(actual_files - manifest_files - {"manifest.json"})
    for rel in extra_files:
        problems.append(f"file exists but is not listed in manifest: {rel}")
    for rel in manifest_files:
        if Path(rel).suffix.lower() not in (".csv", ".txt"):
            problems.append(f"CSV game-data entry is not CSV/TXT: {rel}")
    if problems:
        raise AssertionError("\n".join(problems))

    _run_game._install_rom_forbid_hooks()
    tables = _rom_tables.RomTables(asset_dir)
    for bank in range(26):
        tables.message_bank(bank)
    maps = {(1, number) for number in range(_battle_data.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT)}
    maps |= {(0, number) for number in range(_battle_data.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT)}
    held = [(int(row["mode_flag"]), int(row["map_class"])) for row in _csv_data._read_rows(asset_dir / _rom_tables.TERRAIN_PATH)]
    if len(held) != len(maps) or set(held) != maps:
        raise AssertionError(f"battle_terrain_layers.csv holds {len(held)} maps, not one for each road class and each city: {sorted(set(held) ^ maps)}")
    for map_class in range(len(maps)):
        tables.field_tiles(map_class)
    tables.brushwood_cells(0)
    global_template = _csv_data.read_global_runtime_template_02013500(asset_dir)
    if len(global_template) != _csv_data.GLOBAL_RUNTIME_02013500_SIZE:
        raise AssertionError("0x02013500 global runtime template size mismatch")
    headers = _audit_records(asset_dir, tables)
    for scenario_id in range(6):
        annual_records, annual_years = _csv_data.read_annual_appearance_tables(scenario_id, asset_dir)
        expected_count = _csv_data.ANNUAL_APPEARANCE_COUNTS[scenario_id]
        if len(annual_records) != expected_count * _csv_data.ANNUAL_APPEARANCE_RECORD_SIZE:
            raise AssertionError(f"scenario {scenario_id} annual appearance record size mismatch")
        if len(annual_years) != expected_count or tuple(annual_years) != tuple(sorted(annual_years)):
            raise AssertionError(f"scenario {scenario_id} annual appearance year table mismatch")
    _audit_named_texts(asset_dir)
    _audit_expansion(asset_dir)
    _audit_signs(asset_dir)
    reference_rows = _csv_data.load_reference_texts(asset_dir)
    if len(reference_rows) != REFERENCE_TEXT_COUNT:
        raise AssertionError(f"game_text.csv holds {len(reference_rows)} texts, not {REFERENCE_TEXT_COUNT}")
    for string_id, row in sorted(reference_rows.items()):
        text_ja = str(row.get("text_ja", ""))
        if is_bad_referenced_text(text_ja):
            raise AssertionError(f"bad/garbled reference text remains: string_id={string_id} text={text_ja!r}")
        signature = _reference_text.format_signature(text_ja)
        control_signature = _reference_text.control_signature(text_ja)
        for lang in ("chs", "cht", "en"):
            text = str(row.get(f"text_{lang}", ""))
            if not text:
                raise AssertionError(f"reference text missing {lang}: string_id={string_id}")
            if _reference_text.format_signature(text) != signature:
                raise AssertionError(f"reference text {lang} placeholder mismatch: string_id={string_id}")
            if _reference_text.control_signature(text) != control_signature:
                raise AssertionError(f"reference text {lang} control-code mismatch: string_id={string_id}")

    os.environ[_assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
    scenario_summaries: list[dict[str, Any]] = []
    for scenario_id, header in enumerate(headers):
        state = _scenario_data.build_scenario(scenario_id)
        active_forces = [force for force in state.forces if force.cities]
        if len(active_forces) != int(header["forces:u16"]):
            raise AssertionError(f"scenario {scenario_id}: {len(active_forces)} forces hold cities, the header names {header['forces:u16']}")
        scenario_summaries.append({
            "scenario_id": scenario_id,
            "year": state.current_year,
            "month": state.current_month,
            "cities": len(state.cities),
            "forces": len(state.forces),
            "active_forces": len(active_forces),
            "officers": int(header["officers:u16"]),
        })
        if len(state.cities) != 43:
            raise AssertionError(f"scenario {scenario_id} city count mismatch: {len(state.cities)}")

    return {
        "ok": True,
        "asset_dir": str(asset_dir),
        "entry_count": len(entries),
        "manifest_sha256": str(manifest.get("manifest_sha256", "")),
        "reference_text_count": len(reference_rows),
        "scenario_count": len(scenario_summaries),
        "scenarios": scenario_summaries,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit CSV-only GBA gameplay data pack")
    parser.add_argument("--asset-dir", type=Path, default=Path(__file__).resolve().parent / _assets.GBA_CSV_ASSET_DIR_NAME)
    args = parser.parse_args(argv)
    return audit_result.whole("csv_game_data_audit", "the CSV data of the game", lambda: checked_pack(args.asset_dir))


def checked_pack(asset_dir: Path) -> str:
    summary = audit_csv_game_data_pack(asset_dir)
    print(f"asset_dir={summary['asset_dir']}")
    print(f"entries={summary['entry_count']} manifest_sha256={summary['manifest_sha256']}")
    print(f"reference_texts={summary['reference_text_count']}")
    for item in summary["scenarios"]:
        print(
            "scenario={scenario_id} date={year}/{month} "
            "cities={cities} active_forces={active_forces} officers={officers}".format(**item)
        )
    return f"{summary['entry_count']} files of game_data, {summary['reference_text_count']} texts, {len(summary['scenarios'])} scenarios"


if __name__ == "__main__":
    raise SystemExit(main())
