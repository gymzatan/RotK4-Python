"""The six scenarios as the game builds them against the ROM's own scenario tables.

``scenario_data.build_scenario`` gives every city and force the record the game
starts from.  The hashes below belong to the ROM's tables: 43
records of 0x5C bytes for the cities, 25 records of 0x38 bytes for the forces.
Every value of ``rom_free_csv_runtime/game_data/scenarios`` must stand at its place
in these records, and the fields of ``City`` and ``Force`` must read it from there.
The check needs no ROM.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import csv
import json
import os
import sys

import gba_local_files as _local_files
from gba_post_boundary_audit import current_remaining_boundary_count

_RUNTIME = Path(__file__).resolve().parent / "rom_free_csv_runtime"
sys.path.insert(0, str(_RUNTIME))
import run_game as _run_game

os.environ[_run_game._assets.GBA_ASSET_DIR_ENV] = str(_run_game._resolve_asset_dir(None))
_run_game._install_package_shell()
from rotk_game.data import scenario_data as _scenario_data
from rotk_game.data import structures as _structures

SCENARIO_REGRESSION_STAGE_NAME = "scenario_tables_of_the_csv_pack"
GBA_SCENARIO_COUNT = 6

EXPECTED_SCENARIO_RUNTIME_HASHES: dict[str, tuple[int, str]] = {
    "scenario_0_city_runtime_init": (0x0F74, "36a21dc45b29355f7b55b9e444aaae17e60c812a9f1094e8d5dc3a68dc15218e"),
    "scenario_0_force_runtime_init": (0x0578, "22e0bf9228c4189597323a64e01248e55154fe938b705fb8c79f6090aae5bfe2"),
    "scenario_1_city_runtime_init": (0x0F74, "28d67d4ebb555af99059d88d2d2abd91cb3fbf7b7615de002fc1d0f14fe93dfb"),
    "scenario_1_force_runtime_init": (0x0578, "cd4f57d7812908f862a60f5206a7743b9b73c3be5b5794e411dd4ee08af27484"),
    "scenario_2_city_runtime_init": (0x0F74, "105052b29de21dbf212a484bfdf587bcf798f4e3b1038b92d4be8868fe1d4105"),
    "scenario_2_force_runtime_init": (0x0578, "3b189f8b9919e5776bf8f506064b647f53f93c0b9138da7f0c82beacb57d1ede"),
    "scenario_3_city_runtime_init": (0x0F74, "608c8b96cf7b45635f7e140ffc9b999b102709906e1d37ad8b37e58650552d23"),
    "scenario_3_force_runtime_init": (0x0578, "0f882765a9c4719991ef154822f002b3a5cbf55eb7fc871a17e9938df38ac215"),
    "scenario_4_city_runtime_init": (0x0F74, "c59874c9aa9af8a187b723cb26717ae28ce5d702aafa81bdf001aca88a14381a"),
    "scenario_4_force_runtime_init": (0x0578, "fb9b1145c97d87d1092c6537d05d319ae6d194ec3c13ca92c9d419fa9d92e5f6"),
    "scenario_5_city_runtime_init": (0x0F74, "e27eb2f0767b827857c9c1301243e7f2a9dae3d0c5604c297ff8f459a51347df"),
    "scenario_5_force_runtime_init": (0x0578, "43694281a821f1a41600703d809ae6b3183311bfe293b41e02e80535c42d1818"),
}
# 0x08086C8C crowns these forces at the start: bit 0x40 of +0x04, which no record of the ROM's tables has.
_CROWNED = {4: (0, 1), 5: (0, 1, 2)}


@dataclass(frozen=True)
class GbaScenarioRuntimeEntry:
    name: str
    kind: str
    scenario_id: int
    section: str
    size: int
    sha256_hex: str
    metadata: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaScenarioRegressionReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _values(header: list[str], line: list[str]) -> list[tuple[str, int, int, int]]:
    """Name, offset, width and value of everything in a record; the heads name them ``name:u16`` or, for a row of values, ``name:x8*5``."""
    found, offset = [], 0
    for head, words in zip(header, line, strict=True):
        name, colon, kind = head.partition(":")
        if not colon:
            continue
        kind, _, count = kind.partition("*")
        width, values = int(kind[1:]) // 8, [int(word, 0) for word in words.split()]
        if len(values) != int(count or 1):
            raise ValueError(f"{head}: {len(values)} values")
        for value in values:
            found.append((name, offset, width, value))
            offset += width
    return found


def _table_entry(state: Any, scenario_id: int, section: str, fields: tuple) -> GbaScenarioRuntimeEntry:
    """The records of the state beside the columns: every value at its place, and every field that has a column of its own read through the class of the record."""
    table = b"".join(row.gba_runtime_raw_record for row in getattr(state, section))
    with (_RUNTIME / "game_data" / "scenarios" / f"scenario_{scenario_id}_{section}.csv").open(encoding="utf-8-sig", newline="") as handle:
        header, *lines = csv.reader(handle)
    names = {(offset, width): (name, empty) for name, offset, width, empty in fields}
    compared, other = 0, []
    for line in lines:
        row = getattr(state, section)[int(line[0])]
        record, values = row.gba_runtime_raw_record, _values(header, line)
        if sum(width for _name, _offset, width, _value in values) != len(record):
            other.append(f"{section} {row.id}: the columns are not the whole record")
        for name, offset, width, value in values:
            compared += 1
            held = int.from_bytes(record[offset:offset + width], "little")
            if held != value:
                other.append(f"{section} {row.id} {name} +0x{offset:02X}: column {value}, record {held}")
            if (offset, width) in names:
                field, empty = names[offset, width]
                if getattr(row, field) != (-1 if value == empty else value):
                    other.append(f"{section} {row.id} {field}: column {value}, field {getattr(row, field)}")
    kind = {"cities": "city", "forces": "force"}[section]
    return GbaScenarioRuntimeEntry(
        name=f"scenario_{scenario_id}_{kind}_runtime_init",
        kind=f"scenario_{kind}_runtime_init",
        scenario_id=scenario_id,
        section=kind,
        size=len(table),
        sha256_hex=sha256(table).hexdigest(),
        metadata={"records": len(lines), "compared_columns": compared, "other_columns": other},
    )


def build_gba_scenario_runtime_entries() -> tuple[GbaScenarioRuntimeEntry, ...]:
    entries: list[GbaScenarioRuntimeEntry] = []
    for scenario_id in range(GBA_SCENARIO_COUNT):
        state = _scenario_data.build_scenario(scenario_id)
        crowned = tuple(force.id for force in state.forces if force.gba_runtime_raw_record[4] & 0x40)
        if crowned != _CROWNED.get(scenario_id, ()):
            raise ValueError(f"scenario {scenario_id}: 0x08086C8C crowned {crowned}")
        for force in state.forces:
            record = bytearray(force.gba_runtime_raw_record)
            record[4] &= ~0x40
            force.gba_runtime_raw_record = bytes(record)
        entries.append(_table_entry(state, scenario_id, "cities", _structures.CITY_FIELDS))
        entries.append(_table_entry(state, scenario_id, "forces", _structures.FORCE_FIELDS))
    return tuple(entries)


def build_gba_scenario_regression_manifest() -> dict[str, Any]:
    entries = [entry.as_dict() for entry in build_gba_scenario_runtime_entries()]
    body = {
        "stage_name": SCENARIO_REGRESSION_STAGE_NAME,
        "expected_entry_count": len(EXPECTED_SCENARIO_RUNTIME_HASHES),
        "entry_count": len(entries),
        "entries": entries,
    }
    text = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    body["manifest_sha256"] = sha256(text.encode("utf-8")).hexdigest()
    return body


def verify_gba_scenario_regression(manifest: Mapping[str, Any] | None = None) -> GbaScenarioRegressionReport:
    data = build_gba_scenario_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry["name"]): entry for entry in data["entries"]}
    mismatches: list[str] = []
    matched = 0
    for name, (size, digest) in EXPECTED_SCENARIO_RUNTIME_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing from the pack")
        elif (entry["size"], entry["sha256_hex"]) != (size, digest):
            mismatches.append(f"{name}: expected {size:#x} bytes {digest}, actual {entry['size']:#x} bytes {entry['sha256_hex']}")
        else:
            matched += 1
    for name, entry in entries.items():
        mismatches += [f"{name}: {line}" for line in entry["metadata"]["other_columns"]]
        if not entry["metadata"]["compared_columns"]:
            mismatches.append(f"{name}: no column was compared")
    return GbaScenarioRegressionReport(
        ok=not mismatches,
        available=True,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_SCENARIO_RUNTIME_HASHES),
        mismatches=tuple(mismatches),
    )


def describe_gba_scenario_regression(report: GbaScenarioRegressionReport, manifest: Mapping[str, Any]) -> list[str]:
    columns = sum(entry["metadata"]["compared_columns"] for entry in manifest["entries"])
    lines = [
        f"GBA scenario runtime regression: ok={report.ok} tables={report.matched_expected_count}/{report.expected_count} columns={columns}",
        f"  manifest_sha256={manifest['manifest_sha256']}",
    ]
    return lines + [f"  mismatch: {line}" for line in report.mismatches[:8]]


def scenario_regression_surface() -> dict[str, Any]:
    return {
        "stage_name": SCENARIO_REGRESSION_STAGE_NAME,
        "scenario_count": GBA_SCENARIO_COUNT,
        "expected_entry_count": len(EXPECTED_SCENARIO_RUNTIME_HASHES),
        "scenario_regression_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


def main() -> int:
    manifest = build_gba_scenario_regression_manifest()
    report = verify_gba_scenario_regression(manifest)
    for line in describe_gba_scenario_regression(report, manifest):
        print(line)
    return _local_files.finish(
        "gba_scenario_regression", f"{report.matched_expected_count} of {report.expected_count} tables of the six scenarios", (), report.mismatches)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_scenario_regression", main))
