"""Post-boundary scenario runtime regression fixtures for GBA Sangokushi IV.

The boundary list is closed, so this module adds a higher-value regression gate
for startup data: all six GBA scenario runtime init tables are hashed, decoded,
hydrated into Python state, and re-packed with raw-byte preservation.  It is a
ROM-backed golden corpus companion to ``gba_quality_corpus.py``.

The checks are non-fatal when the ROM image is not present, matching the rest of
the post-boundary fixture tools.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # package layout
    from . import gba_runtime as _runtime
    from . import gba_force_runtime as _force_runtime
    from .structures import GameState, City, Force
except Exception:  # standalone uploaded-file layout
    import gba_runtime as _runtime  # type: ignore
    import gba_force_runtime as _force_runtime  # type: ignore
    from structures import GameState, City, Force  # type: ignore

SCENARIO_REGRESSION_SCHEMA_VERSION = 1
SCENARIO_REGRESSION_STAGE_NAME = "post_boundary_scenario_runtime_v1"
GBA_SCENARIO_COUNT = 6

# Golden SHA-256 values for the exact GBA scenario init tables:
# - city section:  43 * 0x5C bytes from the scenario-city init table;
# - force section: 25 * 0x38 bytes from the pointer-indexed force/special table.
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
        return {
            "name": str(self.name),
            "kind": str(self.kind),
            "scenario_id": int(self.scenario_id),
            "section": str(self.section),
            "size": int(self.size),
            "sha256_hex": str(self.sha256_hex),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class GbaScenarioRegressionReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    closure_exact_count: int
    closure_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""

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


def _stable_json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(_json_safe(dict(payload)), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _decode_city_records(city_table: bytes) -> list[dict[str, Any]]:
    stride = int(_runtime.GBA_CITY_RUNTIME_STRIDE)
    return [
        dict(_runtime.decode_gba_city_runtime_record(city_table[i * stride:(i + 1) * stride]))
        for i in range(int(_runtime.GBA_CITY_RUNTIME_COUNT))
    ]


def _decode_force_records(force_table: bytes) -> list[dict[str, Any]]:
    stride = int(_force_runtime.GBA_FORCE_RUNTIME_STRIDE)
    return [
        dict(_force_runtime.decode_gba_force_runtime_record(force_table[i * stride:(i + 1) * stride]))
        for i in range(int(_force_runtime.GBA_FORCE_RUNTIME_COUNT))
    ]


def _city_table_summary(city_table: bytes) -> dict[str, Any]:
    records = _decode_city_records(city_table)
    owned = 0
    owner_hist: dict[str, int] = {}
    totals = {"gold": 0, "food": 0, "population_100": 0, "draft_pool": 0}
    for rec in records:
        force_id = int(rec.get("force_id", 0xFF)) & 0xFF
        if force_id != 0xFF:
            owned += 1
            owner_hist[str(force_id)] = owner_hist.get(str(force_id), 0) + 1
        totals["gold"] += int(rec.get("gold", 0))
        totals["food"] += int(rec.get("food", 0))
        totals["population_100"] += int(rec.get("population", 0))
        totals["draft_pool"] += int(rec.get("draft_pool", 0))
    return {
        "city_count": len(records),
        "owned_city_count": owned,
        "neutral_city_count": len(records) - owned,
        "owner_histogram": owner_hist,
        **totals,
    }


def _force_table_summary(force_table: bytes) -> dict[str, Any]:
    records = _decode_force_records(force_table)
    active_normal = 0
    active_special = 0
    relation_nonzero = 0
    for idx, rec in enumerate(records):
        active = int(rec.get("head_officer_id", -1)) >= 0 or int(rec.get("head_city_id", -1)) >= 0
        if active and idx < int(_force_runtime.GBA_NORMAL_FORCE_COUNT):
            active_normal += 1
        elif active:
            active_special += 1
        for value in tuple(rec.get("directed_relations", ()) or ()):  # type: ignore[arg-type]
            if int(value) != 0:
                relation_nonzero += 1
    return {
        "force_slot_count": len(records),
        "active_normal_force_slots": active_normal,
        "active_special_force_slots": active_special,
        "nonzero_relation_bytes": relation_nonzero,
    }


def build_gba_scenario_runtime_entries(*, rom: bytes | None = None) -> tuple[GbaScenarioRuntimeEntry, ...]:
    """Return ROM-backed city/force runtime entries for all six scenarios."""
    if rom is None:
        rom = _runtime.load_gba_rom_bytes()
    entries: list[GbaScenarioRuntimeEntry] = []
    for scenario_id in range(GBA_SCENARIO_COUNT):
        tables = _runtime.extract_gba_scenario_runtime_tables(scenario_id, rom=rom)
        entries.append(GbaScenarioRuntimeEntry(
            name=f"scenario_{scenario_id}_city_runtime_init",
            kind="scenario_city_runtime_init",
            scenario_id=scenario_id,
            section="city_runtime",
            size=len(tables.city_table),
            sha256_hex=_hash_bytes(tables.city_table),
            metadata=_city_table_summary(tables.city_table),
        ))
        entries.append(GbaScenarioRuntimeEntry(
            name=f"scenario_{scenario_id}_force_runtime_init",
            kind="scenario_force_runtime_init",
            scenario_id=scenario_id,
            section="force_runtime",
            size=len(tables.force_table),
            sha256_hex=_hash_bytes(tables.force_table),
            metadata=_force_table_summary(tables.force_table),
        ))
    return tuple(entries)


def _scenario_closure_status(scenario_id: int, *, rom: bytes | None = None) -> dict[str, Any]:
    """Hydrate one scenario's init tables and verify raw-preserving repack."""
    state = GameState(
        cities=[City(id=i) for i in range(int(_runtime.GBA_CITY_RUNTIME_COUNT))],
        forces=[Force(id=i) for i in range(int(_force_runtime.GBA_FORCE_RUNTIME_COUNT))],
    )
    _runtime.hydrate_state_from_gba_scenario_init(state, scenario_id, rom=rom)
    diffs = _runtime.diff_state_against_gba_scenario_init(state, scenario_id, rom=rom)
    return {
        "scenario_id": int(scenario_id),
        "byte_exact": len(diffs) == 0,
        "diff_count": len(diffs),
        "sample_diffs": tuple(d.format() for d in diffs[:8]),
    }


def build_gba_scenario_regression_manifest(*, include_rom: bool = True) -> dict[str, Any]:
    """Build a JSON-safe manifest for all scenario runtime fixtures."""
    entries: tuple[GbaScenarioRuntimeEntry, ...] = ()
    closures: list[dict[str, Any]] = []
    rom_available = False
    skipped_reason = ""
    if include_rom:
        try:
            rom = _runtime.load_gba_rom_bytes()
            rom_available = True
        except FileNotFoundError as exc:
            rom = b""
            skipped_reason = str(exc)
        if rom_available:
            entries = build_gba_scenario_runtime_entries(rom=rom)
            closures = [_scenario_closure_status(sid, rom=rom) for sid in range(GBA_SCENARIO_COUNT)]
    body = {
        "schema_version": SCENARIO_REGRESSION_SCHEMA_VERSION,
        "stage_name": SCENARIO_REGRESSION_STAGE_NAME,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "expected_entry_count": len(EXPECTED_SCENARIO_RUNTIME_HASHES),
        "entry_count": len(entries),
        "entries": [entry.as_dict() for entry in entries],
        "closure_count": len(closures),
        "closures": tuple(closures),
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
    return body


def verify_gba_scenario_regression(manifest: Mapping[str, Any] | None = None) -> GbaScenarioRegressionReport:
    """Verify all scenario runtime golden hashes and hydrate/repack closures."""
    data = build_gba_scenario_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    closures = [dict(item) for item in data.get("closures", ()) if isinstance(item, Mapping)]
    rom_available = bool(data.get("rom_available", False))
    skipped_reason = str(data.get("skipped_reason", ""))
    mismatches: list[str] = []
    matched = 0
    closure_exact = 0

    if rom_available:
        for name, (expected_size, expected_hash) in EXPECTED_SCENARIO_RUNTIME_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"{name}: missing from manifest")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(entry.get('size', -1)):X}")
            if str(entry.get("sha256_hex", "")) != expected_hash:
                mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            else:
                matched += 1
        if len(closures) != GBA_SCENARIO_COUNT:
            mismatches.append(f"scenario closures: expected {GBA_SCENARIO_COUNT}, actual {len(closures)}")
        for closure in closures:
            if bool(closure.get("byte_exact", False)):
                closure_exact += 1
            else:
                mismatches.append(f"scenario {closure.get('scenario_id')}: diff_count={closure.get('diff_count')} sample={closure.get('sample_diffs')}")
    return GbaScenarioRegressionReport(
        ok=not mismatches,
        available=rom_available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_SCENARIO_RUNTIME_HASHES),
        closure_exact_count=closure_exact,
        closure_count=len(closures),
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not rom_available else "",
    )


def describe_gba_scenario_regression(report_or_manifest: GbaScenarioRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_scenario_regression_manifest()
        report = verify_gba_scenario_regression(manifest)
    elif isinstance(report_or_manifest, GbaScenarioRegressionReport):
        report = report_or_manifest
        manifest = build_gba_scenario_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_scenario_regression(manifest)
    lines = [
        f"GBA scenario runtime regression v{SCENARIO_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)} "
        f"closures={int(report.closure_exact_count)}/{int(report.closure_count)}",
    ]
    if not report.available:
        lines.append(f"  ROM-backed scenario fixtures skipped: {report.skipped_reason or 'ROM unavailable'}")
    else:
        lines.append(f"  manifest_sha256={manifest.get('manifest_sha256', '')}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_scenario_regression_manifest(path: str | Path, *, include_rom: bool = True) -> str:
    payload = build_gba_scenario_regression_manifest(include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_scenario_regression_manifest(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("scenario regression manifest root must be a JSON object")
    return data


def scenario_regression_surface() -> dict[str, Any]:
    try:
        available = _runtime.load_gba_rom_bytes() is not None
    except FileNotFoundError:
        available = False
    return {
        "schema_version": SCENARIO_REGRESSION_SCHEMA_VERSION,
        "stage_name": SCENARIO_REGRESSION_STAGE_NAME,
        "rom_available": bool(available),
        "scenario_count": GBA_SCENARIO_COUNT,
        "expected_entry_count": len(EXPECTED_SCENARIO_RUNTIME_HASHES),
        "scenario_regression_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    rep = verify_gba_scenario_regression()
    for line in describe_gba_scenario_regression(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "SCENARIO_REGRESSION_SCHEMA_VERSION", "SCENARIO_REGRESSION_STAGE_NAME",
    "EXPECTED_SCENARIO_RUNTIME_HASHES", "GbaScenarioRuntimeEntry", "GbaScenarioRegressionReport",
    "build_gba_scenario_runtime_entries", "build_gba_scenario_regression_manifest",
    "verify_gba_scenario_regression", "describe_gba_scenario_regression",
    "write_gba_scenario_regression_manifest", "read_gba_scenario_regression_manifest",
    "scenario_regression_surface",
]
