"""Static-data regression fixtures for GBA Sangokushi IV.

This module locks the static ROM data surfaces that the game and the decoding
tools of this folder read.  It is complementary to ``gba_rom_integrity``:
that module hashes raw ROM windows, while this one also exercises the decoded
field views that Python code depends on.

The text files of ``rom_free_csv_runtime/game_data`` are read as the game reads them and compared with the ROM byte for
byte, and so are the number tables that stand in the sources of the runtime.

Covered surfaces:
- profile ROM bank: ``0x082095C0``, ``462 * 0x24`` records;
- static city table: ``0x0821C724``, ``43 * 0x20`` records;
- scenario header table: file offset ``0x21C34C``, ``6 * 0xA4`` records;
- every CSV of ``game_data``, column by column;
- the tables of ``RUNTIME_SOURCE_TABLES`` and ``RUNTIME_SOURCE_ROWS``.

What needs the ROM is left out by name when the image is not there, and the exit
code says so.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import ast
import json

import gba_local_files as _local_files

import gba_profile_runtime as _profile
import gba_runtime_codec as _runtime_codec
import gba_rom_integrity as _rom_integrity

STATIC_DATA_REGRESSION_SCHEMA_VERSION = 1
STATIC_DATA_REGRESSION_STAGE_NAME = "post_boundary_static_data_v1"

GBA_SCENARIO_HEADER_TABLE_OFFSET = 0x21C34C
GBA_SCENARIO_HEADER_COUNT = 6
GBA_SCENARIO_HEADER_STRIDE = 0xA4
GBA_SCENARIO_HEADER_TABLE_SIZE = GBA_SCENARIO_HEADER_COUNT * GBA_SCENARIO_HEADER_STRIDE

GBA_STATIC_CITY_NAME_BYTES = 0x0C
GBA_STATIC_CITY_NEIGHBOR_OFFSET = 0x0C
GBA_STATIC_CITY_NEIGHBOR_COUNT = 0x0E
GBA_STATIC_CITY_X_OFFSET = 0x1A
GBA_STATIC_CITY_Y_OFFSET = 0x1B
GBA_STATIC_CITY_TRADE_FLAGS_OFFSET = 0x1C

# Golden hashes for the target ROM identity (SANGOKUSHI / ASXJ / C8 / v0).
# ``*_raw`` entries are raw ROM windows; ``*_decoded_json`` entries are stable
# JSON normalizations of the known decoded field views.
EXPECTED_STATIC_DATA_HASHES: dict[str, tuple[int, str]] = {
    "static_profile_rom_bank_raw": (0x40F8, "1384dbbe3fce4c2e8a7be29f5b52e8490fd8eaed92a2c8721ec3f8fad1b9d90d"),
    "static_profile_rom_bank_decoded_json": (0x1B0D8, "a1a20bc4f30f3f0a8ea627d5a928271b16b7519e25f7dff5ab3885236e314a02"),
    "static_city_table_raw": (0x0560, "4e705259d05d05f670c2c7dbf4ed4b68e6c09a25a55811bfc8a168a39365ca35"),
    "static_city_table_decoded_json": (0x1CD3, "9b4a7838ec11c7fb9bf0a028eb8a105c1b8d4632d2fc17f5e62ba610254048b3"),
    "scenario_header_table_raw": (0x03D8, "b345e2b8ea65e45908d1a8709d7250259de81b0f99724331dcb6f573c1190064"),
    "scenario_header_table_decoded_json": (1649, "19e760c0f5741af02ed70e9acd8defc3c937c6e4a9663e02de4e2503e5a3f543"),
}


# (module, table or function.table, address, bytes of one number, signed)
RUNTIME_SOURCE_TABLES: tuple[tuple[str, str, int, int, bool], ...] = (
    ("battle_contact", "GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE", 0x081E3AE2, 1, False),
    ("battle_contact", "GBA_BATTLE_CELL_POSITION_BASE_TABLE", 0x081E3548, 1, False),
    ("battle_contact", "GBA_BATTLE_GATE_CAP_TABLE", 0x081E3938, 1, False),
    ("battle_ending", "ANSWERS_081E4AF6", 0x081E4AF6, 2, False),
    ("battle_ending", "ANSWERS_081E4B02", 0x081E4B02, 2, False),
    ("battle_ending", "THANKS_081E4B12", 0x081E4B12, 2, False),
    ("battle_ending", "THANKS_081E4B06", 0x081E4B06, 2, False),
    ("battle_init", "GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_TABLE", 0x081F9260, 2, False),
    ("battle_init", "GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_081F945E", 0x081F945E, 2, False),
    ("battle_init", "BRIDGE_TILES", 0x081E3C60, 2, False),
    ("battle_init", "BRIDGE_TILES_08263C48", 0x08263C48, 2, False),
    ("battle_loop", "GBA_BATTLE_TURN_TABLE_SOURCE", 0x081E47D4, 1, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_COMMON_SKILL_BITS", 0x081E3BD0, 4, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_RARE_SKILL_BITS", 0x081E3BE0, 4, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_FIRE_TERRAIN_CLASS", 0x081E3B3E, 1, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_FIRE_DIRECTIONS", 0x081E3B73, 1, False),
    ("battle_loop", "GBA_BATTLE_ARRIVAL_MODES", 0x081E3BB4, 4, False),
    ("battle_loop", "GBA_BATTLE_ARRIVAL_MODE_MASKS", 0x081E3F88, 2, False),
    ("battle_loop", "GBA_BATTLE_ENEMY_TARGET_DISPATCH", 0x081E362C, 4, False),
    ("battle_loop", "GBA_BATTLE_PRIMARY_COMMAND_DISPATCH", 0x081E3754, 4, False),
    ("battle_loop", "GBA_BATTLE_STRATAGEM_DISPATCH", 0x081E4A28, 4, False),
    ("battle_loop", "GBA_BATTLE_CEASEFIRE_DISPATCH", 0x081E4B50, 4, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE0", 0x081E3B4E, 1, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE1", 0x081E3B55, 1, False),
    ("battle_loop", "GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE1_DISTANCE2", 0x081E3B5C, 1, False),
    ("battle_loop", "GBA_BATTLE_GROUND_WORTH_081E2E30", 0x081E2E30, 1, False),
    ("battle_route", "GBA_BATTLE_ROUTE_X_DELTA_TABLE", 0x081E3EA8, 2, True),
    ("battle_route", "GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE", 0x081E3EF2, 2, True),
    ("battle_route", "GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE", 0x081E3F3C, 2, True),
    ("battle_terrain", "GBA_BATTLE_TERRAIN_COST_TABLE", 0x081E3648, 2, False),
    ("cartridge_save", "SIGNATURE_081E1718", 0x081E1718, 1, False),
    ("commands", "GBA_BATTLE_DIRECTION_PRIORITY_ATLAS", 0x081E2E40, 1, False),
    ("commands", "_GBA_AGELESS_KEYS_081E1784", 0x081E1784, 2, False),
    ("commands", "_GBA_SCENARIO_YEARS_081E178E", 0x081E178E, 2, False),
    ("commands", "GBA_BATTLE_GATE_CAP_TABLE", 0x081E3938, 1, False),
    ("commands", "GBA_BATTLE_GATE_CLASS_CAP_TABLE", 0x081E3963, 1, False),
    ("commands", "GBA_BATTLE_WEATHER_THRESHOLD_TABLE", 0x081E3AF8, 1, False),
    ("commands", "GBA_BATTLE_WIND_DIR_THRESHOLD_TABLE", 0x081E3B11, 1, False),
    ("commands", "GBA_BATTLE_WIND_STATE_THRESHOLD_TABLE", 0x081E3B35, 1, False),
    ("commands", "GBA_CITY_REPORT_LEVEL_FLAG_PARAMS", 0x081F87B4, 2, False),
    ("commands", "GBA_ITEM_RECORD_TABLE_082197C0_RAW", 0x082197C0, 1, False),
    ("commands", "_GBA_ASK_SUFFIXES_0801F246", 0x080D75A4, 4, False),
    ("commands", "_GBA_CITY_LANE_BYTE_TABLE_081E39E0", 0x081E39E0, 1, False),
    ("scenario_data", "SCENARIO_HEADER_YEARS", 0x081E178E, 2, False),
    ("scenario_data", "GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10", 0x081F7F10, 1, False),
    ("scenario_data", "GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C", 0x081E1B2C, 1, False),
    ("battle_contact", "_duel_escape_selector_08043c60.table", 0x081E4570, 2, False),
    ("commands", "_gba_scheme_slots_0800d430.abilities", 0x081E194C, 2, False),
    ("commands", "_gba_city_disaster_08063be4.masks", 0x081E5E44, 2, False),
    ("commands", "_gba_city_disaster_08063be4.firsts", 0x081E5E54, 2, False),
    ("commands", "_gba_city_disaster_08063be4.seconds", 0x081E5E4C, 2, False),
    ("commands", "_gba_policy_monthly_gain_0801da50.parts", 0x081E2394, 2, False),
    ("commands", "_gba_epidemic_08068370.chances", 0x081F6A22, 2, False),
    ("commands", "_gba_locust_080687fc.chances", 0x081F6B0C, 2, False),
    ("commands", "_gba_locust_city_08068430.factors", 0x081F6A2A, 2, False),
)

# (module, table, address, bytes of one row): rows of bytes, filled up with 0xFF
RUNTIME_SOURCE_ROWS: tuple[tuple[str, str, int, int], ...] = (
    ("commands", "_GBA_FLOOD_REGIONS_081F6B4C", 0x081F6B4C, 8),
)


@dataclass(frozen=True)
class GbaStaticDataEntry:
    name: str
    kind: str
    size: int
    sha256_hex: str
    metadata: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": str(self.name),
            "kind": str(self.kind),
            "size": int(self.size),
            "sha256_hex": str(self.sha256_hex),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class GbaStaticDataRegressionReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]
    left_out: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, memoryview):
        return {"__bytes__": value.tobytes().hex()}
    if hasattr(value, "as_dict") and callable(getattr(value, "as_dict")):
        return _json_safe(value.as_dict())
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _stable_json_bytes(payload: Any) -> bytes:
    return json.dumps(_json_safe(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaStaticDataEntry:
    raw = bytes(payload)
    return GbaStaticDataEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _rom_slice(rom: bytes | bytearray | memoryview, offset: int, size: int) -> bytes:
    start = offset
    end = start + size
    raw = bytes(rom)
    if start < 0 or end > len(raw):
        raise ValueError(f"ROM slice out of range: 0x{start:X}..0x{end:X}")
    return raw[start:end]


def decode_gba_static_city_record(raw: bytes | bytearray | memoryview, *, city_id: int = -1) -> dict[str, Any]:
    """Decode the known fields of one 0x20-byte static city record."""
    data = bytes(raw)
    if len(data) < _runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE:
        raise ValueError(f"static city record must be at least 0x20 bytes, got {len(data)}")
    name_window = data[:GBA_STATIC_CITY_NAME_BYTES]
    name = _profile.decode_gba_cp932_text(name_window)
    neighbors = tuple(
        v for v in data[GBA_STATIC_CITY_NEIGHBOR_OFFSET:GBA_STATIC_CITY_NEIGHBOR_OFFSET + GBA_STATIC_CITY_NEIGHBOR_COUNT]
        if v != 0xFF
    )
    return {
        "city_id": city_id,
        "name": name,
        "name_raw_hex": name_window.hex(),
        "neighbors": neighbors,
        "neighbor_count": len(neighbors),
        "x": data[GBA_STATIC_CITY_X_OFFSET],
        "y": data[GBA_STATIC_CITY_Y_OFFSET],
        "trade_flags": data[GBA_STATIC_CITY_TRADE_FLAGS_OFFSET],
        "tail_1d_1f_hex": data[0x1D:0x20].hex(),
    }


def decode_gba_static_city_table(raw_table: bytes | bytearray | memoryview) -> tuple[dict[str, Any], ...]:
    raw = bytes(raw_table)
    stride = _runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE
    count = _runtime_codec.GBA_STATIC_CITY_COUNT
    if len(raw) < stride * count:
        raise ValueError(f"static city table must be at least 0x{stride * count:X} bytes")
    return tuple(decode_gba_static_city_record(raw[i * stride:(i + 1) * stride], city_id=i) for i in range(count))


def _static_city_summary(records: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    edge_count = sum(int(rec.get("neighbor_count", 0)) for rec in records)
    reciprocal = 0
    edge_set = {(int(rec["city_id"]), int(n)) for rec in records for n in tuple(rec.get("neighbors", ()) or ())}
    for a, b in edge_set:
        if (b, a) in edge_set:
            reciprocal += 1
    trade_hist: dict[str, int] = {}
    max_x = max((int(rec.get("x", 0)) for rec in records), default=0)
    max_y = max((int(rec.get("y", 0)) for rec in records), default=0)
    for rec in records:
        flags = int(rec.get("trade_flags", 0)) & 0xFF
        trade_hist[f"0x{flags:02X}"] = trade_hist.get(f"0x{flags:02X}", 0) + 1
    return {
        "city_count": len(records),
        "directed_neighbor_edges": edge_count,
        "reciprocal_neighbor_edges": reciprocal,
        "max_x": max_x,
        "max_y": max_y,
        "trade_flag_histogram": trade_hist,
    }


def decode_gba_profile_rom_table(raw_table: bytes | bytearray | memoryview) -> tuple[dict[str, int | str], ...]:
    raw = bytes(raw_table)
    stride = _profile.GBA_PROFILE_STRIDE
    count = _profile.GBA_PROFILE_ROM_COUNT
    if len(raw) < stride * count:
        raise ValueError(f"profile ROM table must be at least 0x{stride * count:X} bytes")
    return tuple(
        dict(_profile.decode_gba_profile_record(raw[i * stride:(i + 1) * stride], profile_index=i))
        for i in range(count)
    )


def _profile_summary(records: tuple[dict[str, int | str], ...]) -> dict[str, Any]:
    totals = {"leadership": 0, "martial": 0, "intelligence": 0, "politics": 0, "charm": 0}
    family_hist: dict[str, int] = {}
    personality_hist: dict[str, int] = {}
    for rec in records:
        for key in totals:
            totals[key] += int(rec.get(key, 0))
        family = int(rec.get("profile_family_id", 0)) & 0xFF
        personality = int(rec.get("profile_personality_byte", 0)) & 0xFF
        family_hist[str(family)] = family_hist.get(str(family), 0) + 1
        personality_hist[str(personality)] = personality_hist.get(str(personality), 0) + 1
    return {
        "profile_count": len(records),
        "stat_totals": totals,
        "distinct_family_ids": len(family_hist),
        "distinct_personality_bytes": len(personality_hist),
        "family_histogram_sha256": _hash_bytes(_stable_json_bytes(family_hist)),
        "personality_histogram_sha256": _hash_bytes(_stable_json_bytes(personality_hist)),
    }


def decode_gba_scenario_header_table(raw_table: bytes | bytearray | memoryview) -> tuple[dict[str, Any], ...]:
    raw = bytes(raw_table)
    if len(raw) < GBA_SCENARIO_HEADER_TABLE_SIZE:
        raise ValueError(f"scenario header table must be at least 0x{GBA_SCENARIO_HEADER_TABLE_SIZE:X} bytes")
    out: list[dict[str, Any]] = []
    for sid in range(GBA_SCENARIO_HEADER_COUNT):
        rec = raw[sid * GBA_SCENARIO_HEADER_STRIDE:(sid + 1) * GBA_SCENARIO_HEADER_STRIDE]
        halfwords = tuple(rec[i] | (rec[i + 1] << 8) for i in range(0, 0x20, 2))
        out.append({
            "scenario_id": sid,
            "year": halfwords[0],
            "first_16_halfwords": halfwords,
            "header_sha256": _hash_bytes(rec),
            "raw_head_hex": rec[:0x20].hex(),
        })
    return tuple(out)


def _scenario_header_summary(records: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    years = tuple(int(rec.get("year", 0)) for rec in records)
    return {
        "scenario_count": len(records),
        "years": years,
        "min_year": min(years) if years else 0,
        "max_year": max(years) if years else 0,
    }


def _numbers(value: Any) -> list[int]:
    if isinstance(value, dict):
        value = tuple(value.values())
    return [value] if isinstance(value, int) else [number for item in value for number in _numbers(item)]


def _literal(node: ast.expr) -> Any:
    """The value of a literal, of ``bytes.fromhex("...")`` and ``bytes((...))`` too; both tables of a choice."""
    if isinstance(node, ast.IfExp):
        return _literal(node.body), _literal(node.orelse)
    if isinstance(node, ast.Call) and ast.unparse(node.func) == "bytes":
        return bytes(ast.literal_eval(node.args[0]))
    if isinstance(node, ast.Call) and ast.unparse(node.func) == "bytes.fromhex":
        return bytes.fromhex(ast.literal_eval(node.args[0]))
    return ast.literal_eval(node)


def _source_tables(module: str) -> dict[str, Any]:
    """The literals that a module of the runtime gives to the names of its first level, and ``function.name`` inside of a function."""
    found = {}
    body = ast.parse((Path(__file__).resolve().parent / "rom_free_csv_runtime" / f"{module}.py").read_text(encoding="utf-8")).body
    inside = [(f"{function.name}.", node) for function in body if isinstance(function, ast.FunctionDef) for node in ast.walk(function)]
    for place, node in [("", node) for node in body] + inside:
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target if isinstance(node, ast.AnnAssign) else None
        if isinstance(target, ast.Name) and node.value is not None:
            found[place + target.id] = node.value
    return found


@lru_cache(maxsize=None)
def game_data_mismatches(rom: bytes) -> tuple[str, ...]:
    """Where the data of the game that needs no ROM differs from the ROM."""
    import gba_export_rom_tables as _export

    cartridge, folder = _export.Rom(rom), _export.RUNTIME_DIR / "game_data"
    problems = [f"game_data: {line}" for line in _export.describe_missing(cartridge, _export.not_covered(folder))]
    problems += [f"game_data: {line}" for line in _export.differing_files(cartridge, folder)]
    try:
        _export.compare_with_rom(cartridge, folder)
    except AssertionError as exc:
        problems.append(f"game_data: {exc}")
    sources = {module: _source_tables(module) for module in sorted({row[0] for row in (*RUNTIME_SOURCE_TABLES, *RUNTIME_SOURCE_ROWS)})}
    for module, name, address, width, signed in RUNTIME_SOURCE_TABLES:
        if name not in sources[module]:
            problems.append(f"{module}.{name} is gone")
            continue
        raw = b"".join(number.to_bytes(width, "little", signed=signed) for number in _numbers(_literal(sources[module][name])))
        if cartridge.read(address, len(raw)) != raw:
            problems.append(f"{module}.{name} differs from the ROM at 0x{address:08X}")
    for module, name, address, size in RUNTIME_SOURCE_ROWS:
        if name not in sources[module]:
            problems.append(f"{module}.{name} is gone")
            continue
        raw = b"".join(bytes(row).ljust(size, b"\xff") for row in _literal(sources[module][name]))
        if cartridge.read(address, len(raw)) != raw:
            problems.append(f"{module}.{name} differs from the ROM at 0x{address:08X}")
    return tuple(problems)


def build_gba_static_data_regression_entries(*, rom: bytes | None = None) -> tuple[GbaStaticDataEntry, ...]:
    if rom is None:
        loaded = _rom_integrity.load_gba_rom_bytes()
        if loaded is None:
            raise _local_files.rom_missing()
        rom = loaded
    raw_rom = bytes(rom)
    entries: list[GbaStaticDataEntry] = []

    profile_raw = _profile.extract_gba_rom_profile_table(rom=raw_rom)
    profile_decoded = decode_gba_profile_rom_table(profile_raw)
    profile_decoded_bytes = _stable_json_bytes(profile_decoded)
    entries.append(_entry("static_profile_rom_bank_raw", "profile_rom_bank_raw", profile_raw, record_count=_profile.GBA_PROFILE_ROM_COUNT, stride=_profile.GBA_PROFILE_STRIDE))
    entries.append(_entry("static_profile_rom_bank_decoded_json", "profile_rom_bank_decoded", profile_decoded_bytes, **_profile_summary(profile_decoded)))

    city_raw = _runtime_codec.extract_static_city_table(rom=raw_rom)
    city_decoded = decode_gba_static_city_table(city_raw)
    city_decoded_bytes = _stable_json_bytes(city_decoded)
    entries.append(_entry("static_city_table_raw", "static_city_table_raw", city_raw, record_count=_runtime_codec.GBA_STATIC_CITY_COUNT, stride=_runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE))
    entries.append(_entry("static_city_table_decoded_json", "static_city_table_decoded", city_decoded_bytes, **_static_city_summary(city_decoded)))

    header_raw = _rom_slice(raw_rom, GBA_SCENARIO_HEADER_TABLE_OFFSET, GBA_SCENARIO_HEADER_TABLE_SIZE)
    header_decoded = decode_gba_scenario_header_table(header_raw)
    header_decoded_bytes = _stable_json_bytes(header_decoded)
    entries.append(_entry("scenario_header_table_raw", "scenario_header_table_raw", header_raw, record_count=GBA_SCENARIO_HEADER_COUNT, stride=GBA_SCENARIO_HEADER_STRIDE))
    entries.append(_entry("scenario_header_table_decoded_json", "scenario_header_table_decoded", header_decoded_bytes, **_scenario_header_summary(header_decoded)))

    return tuple(entries)


def build_gba_static_data_regression_manifest() -> dict[str, Any]:
    entries: tuple[GbaStaticDataEntry, ...] = ()
    rom_available = False
    left: tuple[_local_files.LeftOut, ...] = ()
    try:
        entries = build_gba_static_data_regression_entries()
        rom_available = True
    except _local_files.LocalFileMissing as missing:
        left = (_local_files.left_out("the profile bank, the city table and the scenario headers, game_data and the source tables of the runtime against the ROM", missing),)
    entry_dicts = [entry.as_dict() for entry in entries]
    body = {
        "schema_version": STATIC_DATA_REGRESSION_SCHEMA_VERSION,
        "stage_name": STATIC_DATA_REGRESSION_STAGE_NAME,
        "rom_available": bool(rom_available),
        "left_out": left,
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_count": len(EXPECTED_STATIC_DATA_HASHES),
    }
    body["manifest_sha256"] = _hash_bytes(_stable_json_bytes(body))
    return body


def verify_gba_static_data_regression(manifest: Mapping[str, Any] | None = None) -> GbaStaticDataRegressionReport:
    data = build_gba_static_data_regression_manifest() if manifest is None else dict(manifest)
    rom_available = bool(data.get("rom_available", False))
    left = tuple(data["left_out"])
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    if rom_available:
        for name, (expected_size, expected_hash) in EXPECTED_STATIC_DATA_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"{name}: missing from manifest")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(entry.get('size', -1)):X}")
            if str(entry.get("sha256_hex", "")) != str(expected_hash):
                mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            else:
                matched += 1
        mismatches.extend(game_data_mismatches(_rom_integrity.load_gba_rom_bytes()))
    return GbaStaticDataRegressionReport(
        ok=not mismatches,
        available=rom_available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_STATIC_DATA_HASHES),
        mismatches=tuple(mismatches),
        left_out=left,
    )


def describe_gba_static_data_regression(report_or_manifest: GbaStaticDataRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_static_data_regression_manifest()
        report = verify_gba_static_data_regression(manifest)
    elif isinstance(report_or_manifest, GbaStaticDataRegressionReport):
        report = report_or_manifest
        manifest = build_gba_static_data_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_static_data_regression(manifest)
    lines = [
        f"GBA static data regression v{STATIC_DATA_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    if not report.available:
        lines.append("  nothing was compared: no ROM")
    else:
        lines.append(f"  manifest_sha256={manifest.get('manifest_sha256', '')}")
        lines.append(f"  game_data and {len(RUNTIME_SOURCE_TABLES) + len(RUNTIME_SOURCE_ROWS)} source tables against the ROM: "
                     f"{len(game_data_mismatches(_rom_integrity.load_gba_rom_bytes()))} mismatches")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def static_data_regression_surface() -> dict[str, Any]:
    return {
        "schema_version": STATIC_DATA_REGRESSION_SCHEMA_VERSION,
        "stage_name": STATIC_DATA_REGRESSION_STAGE_NAME,
        "static_data_regression_modeled": True,
        "profile_record_count": int(_profile.GBA_PROFILE_ROM_COUNT),
        "static_city_record_count": int(_runtime_codec.GBA_STATIC_CITY_COUNT),
        "scenario_header_count": GBA_SCENARIO_HEADER_COUNT,
        "expected_count": len(EXPECTED_STATIC_DATA_HASHES),
        "boundary_count": current_remaining_boundary_count(),
    }


def main() -> int:
    rep = verify_gba_static_data_regression()
    for line in describe_gba_static_data_regression(rep):
        print(line)
    checked = f"{rep.matched_expected_count} static tables, game_data and {len(RUNTIME_SOURCE_TABLES) + len(RUNTIME_SOURCE_ROWS)} source tables of the runtime" if rep.available else ""
    return _local_files.finish("gba_static_data_regression", checked, rep.left_out, rep.mismatches)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_static_data_regression", main))


__all__ = [
    "STATIC_DATA_REGRESSION_SCHEMA_VERSION", "STATIC_DATA_REGRESSION_STAGE_NAME",
    "EXPECTED_STATIC_DATA_HASHES", "GbaStaticDataEntry", "GbaStaticDataRegressionReport",
    "decode_gba_static_city_record", "decode_gba_static_city_table",
    "decode_gba_profile_rom_table", "decode_gba_scenario_header_table",
    "build_gba_static_data_regression_entries", "build_gba_static_data_regression_manifest",
    "verify_gba_static_data_regression", "describe_gba_static_data_regression",
    "static_data_regression_surface",
]
