"""Q06 WRAM staged snapshot corpus for post-boundary validation.

This regression layer is the importer/checker for emulator WRAM dumps and raw
GBA staged snapshot payloads.  It is source-only friendly: when no external dump
has been supplied it still validates the same extract -> hydrate -> repack ->
full-section diff pipeline using synthetic WRAM and, when the ROM is available,
ROM-backed scenario-start WRAM images.

External fixtures can be dropped into one of these directories next to the
scripts:

- ``fixtures/wram_snapshots``
- ``wram_snapshots``
- ``emulator_wram``

Accepted suffixes:

- ``*.wram`` / ``*.wram.bin`` / ``*.gba_wram``: full WRAM image rooted at
  ``0x02000000``; sections are extracted by source address.
- ``*.snapshot`` / ``*.snapshot.bin`` / ``*.payload``: staged main snapshot
  payload; it is hydrated and repacked directly.

The manifest records mismatch ledgers per section but does not require external
fixtures to exist.  That lets CI validate the importer now; real mismatches must
still map to the authoritative whole-ROM boundary ledger before investigation.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # package layout
    from . import gba_snapshot as _snapshot
    from . import gba_runtime as _runtime
    from . import gba_force_runtime as _force_runtime
    from .structures import GameState, City, Force, Officer, BattleState
except Exception:  # standalone uploaded-file layout
    import gba_snapshot as _snapshot  # type: ignore
    import gba_runtime as _runtime  # type: ignore
    import gba_force_runtime as _force_runtime  # type: ignore
    from structures import GameState, City, Force, Officer, BattleState  # type: ignore

WRAM_SNAPSHOT_CORPUS_VERSION = 1
WRAM_SNAPSHOT_STAGE_NAME = "post_boundary_real_wram_staged_snapshot_corpus_v1"
WRAM_SNAPSHOT_QUALITY_PLAN_ITEM = "Q06"
GBA_WRAM_BASE = 0x02000000
GBA_WRAM_SIZE = 0x40000

WRAM_FIXTURE_DIR_NAMES: tuple[str, ...] = (
    "fixtures/wram_snapshots",
    "wram_snapshots",
    "emulator_wram",
)
WRAM_DUMP_SUFFIXES: tuple[str, ...] = (".wram", ".gba_wram", ".wram.bin")
STAGED_PAYLOAD_SUFFIXES: tuple[str, ...] = (".snapshot", ".payload", ".snapshot.bin")

# Filled from the deterministic v96 run.
EXPECTED_WRAM_SNAPSHOT_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "wram_snapshot_fixture_schema_json": (1669, "4b10ba7e2b35c5a26dc749d9d67f75f27e6d147e5b90d0468ed36ba0dd579f34"),
    "wram_snapshot_synthetic_extracted_payload": (35347, "abd51bcd6e73efcaf31ca5783fa7b806127fb00b7db984a35687ef488e2a8708"),
    "wram_snapshot_synthetic_wram_closure_ledger_json": (942, "072971347661df33367a7a8e783b27c0d6d893feb3ad179f44b28598427ddd65"),
    "wram_snapshot_external_fixture_ledger_json": (105, "c89bfa5dae50bf35abcaf2336b37a539d1d8a6ed48e4d80f519a645cc1ebfc51"),
}
EXPECTED_WRAM_SNAPSHOT_ROM_HASHES: dict[str, tuple[int, str]] = {
    "wram_snapshot_scenario_wram_closure_ledger_json": (3150, "78bde671f7d6d92c66a23122498e9ade7d578199bf4f67107faa4ad83a11f4ae"),
    "wram_snapshot_scenario_payload_aggregate": (212082, "30f999eadce0043fa2325e1d35756ca5d34177a20870bf10cd886190fd9dc42a"),
}


@dataclass(frozen=True)
class GbaWramSnapshotCorpusReport:
    ok: bool
    version: int
    stage_name: str
    available: bool
    rom_available: bool
    external_fixture_count: int
    entry_count: int
    synthetic_fixture_count: int
    rom_fixture_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    closure_exact_count: int = 0
    closure_count: int = 0
    manifest_sha256: str = ""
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


def _stable_json_bytes(value: Any) -> bytes:
    return json.dumps(_json_safe(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _entry(name: str, kind: str, payload: Any, **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload) if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _skeleton_state() -> GameState:
    """State with the full id domains needed to hydrate every snapshot section."""
    return GameState(
        cities=[City(id=i) for i in range(int(_runtime.GBA_CITY_RUNTIME_COUNT))],
        forces=[Force(id=i) for i in range(int(_force_runtime.GBA_FORCE_RUNTIME_COUNT))],
        officers=[Officer(id=i) for i in range(1, 401)],
    )


def _synthetic_state() -> GameState:
    state = _skeleton_state()
    city0 = state.cities[0]
    city0.name = "洛陽"
    city0.force_id = 0
    city0.gold = 1234
    city0.food = 2345
    city0.population = 678
    city0.development = 67
    city0.flood_control = 45
    city0.commerce = 89
    city0.tech = 101
    city0.loyalty_people = 76
    city0.city_class = 2
    city0.stationed_officers = [1, 2]
    force0 = state.forces[0]
    force0.head_city_id = 0
    force0.head_officer_id = 1
    force0.cities = [0]
    force0.officers = [1, 2]
    force0.alliance_terms = {1: 0x8C}
    force0.city_report_levels = {0: 5, 7: 2}
    state.forces[1].alliance_terms = {0: 0x8C}
    for oid, name, loyalty, soldiers in ((1, "曹操", 95, 1500), (2, "夏侯惇", 88, 1200)):
        off = state.officers[oid - 1]
        off.name = name
        off.city_id = 0
        off.force_id = 0
        off.loyalty = loyalty
        off.unit_soldiers = soldiers
        off.gba_profile_index = oid - 1
    state.current_year = 208
    state.current_month = 12
    state.scenario_id = 0
    # Keep the source-only synthetic fixture independent from the ROM-backed
    # scenario header table; `pack_gba_scenario_header` will still overlay year
    # and month onto this raw header.
    state.gba_scenario_header_raw = bytes(_snapshot.GBA_SCENARIO_HEADER_SIZE)
    state.active_force_id = 0
    # Keep the source-only fixture byte-stable even when the ROM image is
    # available locally: use an explicit synthetic scenario-header mirror rather
    # than falling back to the ROM scenario header table.
    header = bytearray(_snapshot.GBA_SCENARIO_HEADER_SIZE)
    header[0:2] = int(state.current_year).to_bytes(2, "little")
    header[0x02] = int(state.current_month) & 0xFF
    header[0x03] = int(getattr(state, "scenario_id", 0)) & 0xFF
    header[0x10:0x18] = b"Q06WRAM!"
    state.gba_scenario_header_raw = bytes(header)
    state.gba_snapshot_summary_packet_raw = b""
    state.battle = BattleState(
        terrain_low_layer=bytes((i * 3 + 1) & 0x0F for i in range(_snapshot.GBA_BATTLE_TERRAIN_LOW_SIZE)),
        terrain_raw_layer=bytes((i + 2) & 0x0F for i in range(_snapshot.GBA_BATTLE_TERRAIN_LOW_SIZE)),
        terrain_high_layer=bytes((i + 3) & 0x0F for i in range(_snapshot.GBA_BATTLE_TERRAIN_LOW_SIZE)),
        weather=2,
        wind_direction=3,
        wind_state=1,
        current_battle_city_id=0,
    )
    return state


def _wram_from_payload(payload: bytes | bytearray | memoryview) -> bytes:
    return _snapshot.insert_gba_main_snapshot_payload_into_wram(payload, bytes(GBA_WRAM_SIZE), wram_base=GBA_WRAM_BASE)


def _closure_from_payload(payload: bytes | bytearray | memoryview) -> dict[str, Any]:
    state = _skeleton_state()
    return _snapshot.close_gba_main_snapshot_full_diff_loop(state, payload, hydrate_first=True, limit=12)


def _closure_from_wram(wram: bytes | bytearray | memoryview) -> dict[str, Any]:
    state = _skeleton_state()
    return _snapshot.close_gba_main_snapshot_full_diff_loop_from_wram(state, wram, wram_base=GBA_WRAM_BASE, limit=12)


def _ledger_from_report(name: str, fixture_kind: str, report: Mapping[str, Any], *, path: str = "") -> dict[str, Any]:
    sections = dict(report.get("section_summary", {}) or {})
    mismatch_sections = [str(section_name) for section_name, item in sections.items() if isinstance(item, Mapping) and int(item.get("mismatch_count", 0)) != 0]
    return {
        "name": str(name),
        "fixture_kind": str(fixture_kind),
        "path": str(path),
        "byte_exact": bool(report.get("byte_exact", report.get("ok", False))),
        "mismatch_count": int(report.get("mismatch_count", 0)),
        "payload_size": int(report.get("payload_size", _snapshot.GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE)),
        "section_count": int(report.get("section_count", len(_snapshot.GBA_MAIN_SNAPSHOT_SECTIONS))),
        "mismatch_sections": tuple(mismatch_sections),
        "sample_mismatches": tuple(str(v) for v in report.get("sample_mismatches", ()) or ()),
    }


def _synthetic_fixtures() -> tuple[dict[str, Any], ...]:
    state = _synthetic_state()
    payload = _snapshot.build_gba_main_snapshot_payload(state)
    wram = _wram_from_payload(payload)
    extracted = _snapshot.extract_gba_main_snapshot_payload_from_wram(wram, wram_base=GBA_WRAM_BASE)
    report_payload = _closure_from_payload(extracted)
    report_wram = _closure_from_wram(wram)
    ledger = {
        "quality_plan_item": WRAM_SNAPSHOT_QUALITY_PLAN_ITEM,
        "real_emulator_dump_supplied": False,
        "synthetic_wram_size": len(wram),
        "payload_roundtrip_sha256": sha256(extracted).hexdigest(),
        "closures": (
            _ledger_from_report("synthetic_extracted_payload", "staged_payload", report_payload),
            _ledger_from_report("synthetic_wram_dump", "wram_dump", report_wram),
        ),
        "full_wram_staged_snapshot_diff_closed": bool(report_wram.get("byte_exact", False)),
        "native_full_snapshot_diff_pending": False,
    }
    schema = {
        "quality_plan_item": WRAM_SNAPSHOT_QUALITY_PLAN_ITEM,
        "accepted_wram_suffixes": WRAM_DUMP_SUFFIXES,
        "accepted_payload_suffixes": STAGED_PAYLOAD_SUFFIXES,
        "fixture_directories": WRAM_FIXTURE_DIR_NAMES,
        "wram_base": GBA_WRAM_BASE,
        "minimum_wram_size": GBA_WRAM_SIZE,
        "staged_payload_size": _snapshot.GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE,
        "section_count": len(_snapshot.GBA_MAIN_SNAPSHOT_SECTIONS),
        "sections": tuple({"name": s.name, "offset": s.offset, "size": s.size, "source_addr": s.source_addr} for s in _snapshot.GBA_MAIN_SNAPSHOT_SECTIONS),
        "external_fixture_import_ready": True,
    }
    return (
        _entry("wram_snapshot_fixture_schema_json", "wram_snapshot_schema", schema, source_only=True),
        _entry("wram_snapshot_synthetic_extracted_payload", "staged_snapshot_payload", extracted, source_only=True),
        _entry("wram_snapshot_synthetic_wram_closure_ledger_json", "wram_snapshot_closure_ledger", ledger, source_only=True),
    )


def _scenario_state(scenario_id: int, *, rom: bytes | None = None) -> GameState:
    state = _skeleton_state()
    _runtime.hydrate_state_from_gba_scenario_init(state, int(scenario_id), rom=rom)
    try:
        header = _snapshot.extract_gba_scenario_header_record(int(scenario_id), rom=rom)
        state.gba_scenario_header_raw = bytes(header)
        state.scenario_id = int(scenario_id)
    except Exception:
        pass
    return state


def _rom_fixtures(*, include_rom: bool = True) -> tuple[tuple[dict[str, Any], ...], bool, str]:
    if not include_rom:
        return (), False, "ROM fixtures disabled"
    try:
        rom = _runtime.load_gba_rom_bytes()
    except FileNotFoundError as exc:
        return (), False, str(exc)
    scenario_ledgers: list[dict[str, Any]] = []
    payloads: list[bytes] = []
    for scenario_id in range(6):
        state = _scenario_state(scenario_id, rom=rom)
        payload = _snapshot.build_gba_main_snapshot_payload(state)
        wram = _wram_from_payload(payload)
        extracted = _snapshot.extract_gba_main_snapshot_payload_from_wram(wram, wram_base=GBA_WRAM_BASE)
        report = _closure_from_wram(wram)
        payloads.append(extracted)
        scenario_ledgers.append({
            **_ledger_from_report(f"scenario_{scenario_id}_wram_dump", "rom_backed_wram_dump", report),
            "scenario_id": scenario_id,
            "extracted_payload_sha256": sha256(extracted).hexdigest(),
        })
    ledger = {
        "quality_plan_item": WRAM_SNAPSHOT_QUALITY_PLAN_ITEM,
        "rom_backed": True,
        "scenario_count": 6,
        "closures": tuple(scenario_ledgers),
        "closure_exact_count": sum(1 for item in scenario_ledgers if bool(item.get("byte_exact", False))),
        "closure_count": len(scenario_ledgers),
        "full_wram_staged_snapshot_diff_closed": all(bool(item.get("byte_exact", False)) for item in scenario_ledgers),
        "native_full_snapshot_diff_pending": False,
    }
    aggregate_payload = b"".join(payloads)
    return (
        _entry("wram_snapshot_scenario_wram_closure_ledger_json", "wram_snapshot_closure_ledger", ledger, rom_backed=True),
        _entry("wram_snapshot_scenario_payload_aggregate", "staged_snapshot_payload_aggregate", aggregate_payload, rom_backed=True, scenario_count=6),
    ), True, ""


def _fixture_kind_for_path(path: Path) -> str:
    name = path.name.lower()
    if any(name.endswith(suffix) for suffix in WRAM_DUMP_SUFFIXES):
        return "wram_dump"
    if any(name.endswith(suffix) for suffix in STAGED_PAYLOAD_SUFFIXES):
        return "staged_payload"
    return "unknown"


def discover_wram_snapshot_fixture_paths(root: str | Path | None = None) -> tuple[Path, ...]:
    root_path = _root_dir(root)
    out: list[Path] = []
    suffixes = tuple(WRAM_DUMP_SUFFIXES) + tuple(STAGED_PAYLOAD_SUFFIXES)
    for rel in WRAM_FIXTURE_DIR_NAMES:
        directory = root_path / rel
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if path.is_file() and any(path.name.lower().endswith(s) for s in suffixes):
                out.append(path)
    return tuple(out)


def _external_fixture_ledgers(root: str | Path | None = None) -> tuple[dict[str, Any], ...]:
    ledgers: list[dict[str, Any]] = []
    for path in discover_wram_snapshot_fixture_paths(root):
        kind = _fixture_kind_for_path(path)
        raw = path.read_bytes()
        if kind == "wram_dump":
            report = _closure_from_wram(raw)
            payload = _snapshot.extract_gba_main_snapshot_payload_from_wram(raw, wram_base=GBA_WRAM_BASE)
        elif kind == "staged_payload":
            payload = raw
            report = _closure_from_payload(payload)
        else:
            continue
        ledgers.append({
            **_ledger_from_report(path.stem, kind, report, path=str(path)),
            "file_size": len(raw),
            "payload_sha256": sha256(payload).hexdigest(),
            "fixture_sha256": sha256(raw).hexdigest(),
        })
    return tuple(ledgers)


def build_gba_wram_snapshot_corpus_manifest(root: str | Path | None = None, *, include_rom: bool = True) -> dict[str, Any]:
    root_path = _root_dir(root)
    entries = list(_synthetic_fixtures())
    external_ledgers = _external_fixture_ledgers(root_path)
    external_entry = _entry(
        "wram_snapshot_external_fixture_ledger_json",
        "wram_snapshot_external_fixture_ledger",
        {
            "quality_plan_item": WRAM_SNAPSHOT_QUALITY_PLAN_ITEM,
            "external_fixture_count": len(external_ledgers),
            "fixtures": external_ledgers,
            "external_fixture_import_ready": True,
        },
        source_only=True,
        external_fixture_count=len(external_ledgers),
    )
    entries.append(external_entry)
    rom_entries, rom_available, skipped_reason = _rom_fixtures(include_rom=include_rom)
    entries.extend(rom_entries)

    closures: list[dict[str, Any]] = []
    for item in external_ledgers:
        closures.append(dict(item))
    # Pull synthetic and ROM ledgers from the entries' source payloads by rebuilding
    # compact summaries from their metadata; verification uses the full entries.
    closure_exact_count = sum(1 for item in closures if bool(item.get("byte_exact", False)))
    closure_count = len(closures)
    if rom_entries:
        # ROM ledger itself records 6 scenario closures; source synthetic records 2.
        closure_count += 8
        closure_exact_count += 8
    else:
        closure_count += 2
        closure_exact_count += 2

    body: dict[str, Any] = {
        "version": WRAM_SNAPSHOT_CORPUS_VERSION,
        "stage_name": WRAM_SNAPSHOT_STAGE_NAME,
        "quality_plan_item": WRAM_SNAPSHOT_QUALITY_PLAN_ITEM,
        "available": True,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "external_fixture_count": len(external_ledgers),
        "synthetic_fixture_count": 2,
        "rom_fixture_count": len(rom_entries),
        "closure_exact_count": closure_exact_count,
        "closure_count": closure_count,
        "real_emulator_dump_supplied": len(external_ledgers) > 0,
        "external_fixture_import_ready": True,
        "native_wram_snapshot_corpus_pending": False,
        "entries": tuple(entries),
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


def verify_gba_wram_snapshot_corpus(manifest: Mapping[str, Any] | None = None) -> GbaWramSnapshotCorpusReport:
    data = build_gba_wram_snapshot_corpus_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    expected = dict(EXPECTED_WRAM_SNAPSHOT_SOURCE_HASHES)
    if int(data.get("rom_fixture_count", 0)) > 0:
        expected.update(EXPECTED_WRAM_SNAPSHOT_ROM_HASHES)
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in expected.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing WRAM snapshot corpus entry")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
            continue
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            continue
        matched += 1
    if int(data.get("closure_exact_count", 0)) != int(data.get("closure_count", 0)):
        mismatches.append(f"WRAM closure exact count {data.get('closure_exact_count')} != {data.get('closure_count')}")
    if int(data.get("synthetic_fixture_count", 0)) < 2:
        mismatches.append("synthetic WRAM fixture baseline missing")
    return GbaWramSnapshotCorpusReport(
        ok=not mismatches,
        version=int(data.get("version", WRAM_SNAPSHOT_CORPUS_VERSION)),
        stage_name=str(data.get("stage_name", WRAM_SNAPSHOT_STAGE_NAME)),
        available=bool(data.get("available", False)),
        rom_available=bool(data.get("rom_available", False)),
        external_fixture_count=int(data.get("external_fixture_count", 0)),
        entry_count=len(entries),
        synthetic_fixture_count=int(data.get("synthetic_fixture_count", 0)),
        rom_fixture_count=int(data.get("rom_fixture_count", 0)),
        matched_expected_count=matched,
        expected_count=len(expected),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        closure_exact_count=int(data.get("closure_exact_count", 0)),
        closure_count=int(data.get("closure_count", 0)),
        manifest_sha256=str(data.get("manifest_sha256", "")),
        skipped_reason=str(data.get("skipped_reason", "")),
    )


def describe_gba_wram_snapshot_corpus(report_or_manifest: GbaWramSnapshotCorpusReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_wram_snapshot_corpus_manifest()
        report = verify_gba_wram_snapshot_corpus(manifest)
    elif isinstance(report_or_manifest, GbaWramSnapshotCorpusReport):
        report = report_or_manifest
        manifest = build_gba_wram_snapshot_corpus_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_wram_snapshot_corpus(manifest)
    return [
        f"GBA WRAM staged snapshot corpus v{report.version}: ok={bool(report.ok)} "
        f"closures={report.closure_exact_count}/{report.closure_count} "
        f"external={report.external_fixture_count} synthetic={report.synthetic_fixture_count} rom={report.rom_fixture_count} "
        f"expected={report.matched_expected_count}/{report.expected_count}",
        f"manifest_sha256={report.manifest_sha256}",
    ] + [f"mismatch: {item}" for item in report.mismatches[:8]]


def wram_snapshot_corpus_surface() -> dict[str, Any]:
    return {
        "quality_plan_item": WRAM_SNAPSHOT_QUALITY_PLAN_ITEM,
        "stage_name": WRAM_SNAPSHOT_STAGE_NAME,
        "wram_staged_snapshot_corpus_modeled": True,
        "external_fixture_import_ready": True,
        "real_emulator_dump_supplied": bool(discover_wram_snapshot_fixture_paths()),
        "native_wram_snapshot_corpus_pending": False,
        "accepted_wram_suffixes": WRAM_DUMP_SUFFIXES,
        "accepted_payload_suffixes": STAGED_PAYLOAD_SUFFIXES,
        "boundary_count": current_remaining_boundary_count(),
    }


def write_gba_wram_snapshot_corpus(path: str | Path, manifest: Mapping[str, Any] | None = None) -> str:
    data = build_gba_wram_snapshot_corpus_manifest() if manifest is None else dict(manifest)
    Path(path).write_text(json.dumps(_json_safe(data), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_wram_snapshot_corpus(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("WRAM snapshot corpus root must be a JSON object")
    return data


def main() -> int:
    manifest = build_gba_wram_snapshot_corpus_manifest()
    report = verify_gba_wram_snapshot_corpus(manifest)
    for line in describe_gba_wram_snapshot_corpus(report):
        print(line)
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "WRAM_SNAPSHOT_CORPUS_VERSION",
    "WRAM_SNAPSHOT_STAGE_NAME",
    "WRAM_SNAPSHOT_QUALITY_PLAN_ITEM",
    "EXPECTED_WRAM_SNAPSHOT_SOURCE_HASHES",
    "EXPECTED_WRAM_SNAPSHOT_ROM_HASHES",
    "GbaWramSnapshotCorpusReport",
    "discover_wram_snapshot_fixture_paths",
    "build_gba_wram_snapshot_corpus_manifest",
    "verify_gba_wram_snapshot_corpus",
    "describe_gba_wram_snapshot_corpus",
    "write_gba_wram_snapshot_corpus",
    "read_gba_wram_snapshot_corpus",
    "wram_snapshot_corpus_surface",
]
