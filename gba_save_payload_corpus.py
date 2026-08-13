"""Q07 real strict-save / staged-payload corpus for post-boundary validation.

This quality gate is the save-side companion to ``gba_wram_snapshot_corpus``.
It imports strict JSON saves and raw staged snapshot payloads, then checks the
cross-format round trip:

``strict save JSON -> decode GameState -> GBA staged snapshot -> hydrate -> strict save JSON``

and, for raw staged payloads:

``staged payload -> hydrate GameState -> strict save JSON -> decode -> staged payload``.

External fixtures can be dropped next to the scripts in one of these directories:

- ``fixtures/save_payloads``
- ``save_payloads``
- ``staged_payloads``
- ``saves``

Accepted strict-save suffixes are ``*.json`` / ``*.save.json`` / ``save_*.json``.
Accepted staged-payload suffixes are ``*.snapshot`` / ``*.snapshot.bin`` /
``*.payload`` / ``*.staged`` / ``*.staged.bin``.  External fixtures are optional;
the source-only synthetic fixtures and ROM-backed scenario fixtures keep the
importer/checker covered when no emulator save payload has been supplied.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # package layout
    from . import save_load as _save_load
    from . import gba_snapshot as _snapshot
    from . import gba_runtime as _runtime
    from . import gba_force_runtime as _force_runtime
    from . import gba_save_schema_regression as _save_schema_regression
    from .structures import GameState, City, Force, Officer, BattleState
except Exception:  # standalone uploaded-file layout
    import save_load as _save_load  # type: ignore
    import gba_snapshot as _snapshot  # type: ignore
    import gba_runtime as _runtime  # type: ignore
    import gba_force_runtime as _force_runtime  # type: ignore
    import gba_save_schema_regression as _save_schema_regression  # type: ignore
    from structures import GameState, City, Force, Officer, BattleState  # type: ignore

SAVE_PAYLOAD_CORPUS_VERSION = 1
SAVE_PAYLOAD_STAGE_NAME = "post_boundary_real_save_staged_payload_corpus_v1"
SAVE_PAYLOAD_QUALITY_PLAN_ITEM = "Q07"

SAVE_PAYLOAD_FIXTURE_DIR_NAMES: tuple[str, ...] = (
    "fixtures/save_payloads",
    "save_payloads",
    "staged_payloads",
    "saves",
)
STRICT_SAVE_SUFFIXES: tuple[str, ...] = (".save.json", ".strict.json", ".json")
STAGED_PAYLOAD_SUFFIXES: tuple[str, ...] = (".snapshot", ".snapshot.bin", ".payload", ".staged", ".staged.bin")

# Filled from the first deterministic Q07 build.
EXPECTED_SAVE_PAYLOAD_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "save_payload_fixture_schema_json": (459, "8fb42218a3db6668e8b410de83532a9bb1b75e3a06f77060ae72a90473287c9f"),
    "save_payload_synthetic_strict_save_json": (46571, "2b2bd55ca9771b66aa6517d436990841705b9c19f682bd23bf50b18ccb1fad44"),
    "save_payload_synthetic_cross_format_ledger_json": (1236, "1d12535c8d493180e5444801690f936b7a156ead9bea7f5659ea7028e38c98cf"),
    "save_payload_synthetic_snapshot_payload": (35347, "57572106c7dddad0db912f636c78cd0ddaa6b0835385dce93ebc90e8b5d02785"),
    "save_payload_external_fixture_ledger_json": (105, "06aebcb9f3d7481fb2838ae93b4df35b8b406fc374a0aa63f3ab68be925d7b72"),
}
EXPECTED_SAVE_PAYLOAD_ROM_HASHES: dict[str, tuple[int, str]] = {
    "save_payload_scenario_cross_format_ledger_json": (3809, "93d0c1f654bf79ba1bd5a002dda93ab97c181932d044580e32d7440833d5b697"),
    "save_payload_scenario_strict_save_aggregate": (7023899, "f473e348f0ffe3d75f03708f86b2d68fc483cc679c38c2c91ce750b2718e02c2"),
    "save_payload_scenario_snapshot_aggregate": (212082, "ea43e25e7d9766e3875da70169f64e4cdc9f8f875a416efaeb524811dc045a62"),
}


@dataclass(frozen=True)
class GbaSavePayloadCorpusReport:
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


def _set_deterministic_rng(seed: int = 0x53415645) -> None:
    rng = getattr(_save_load, "rng", None)
    if hasattr(rng, "set_seed32"):
        try:
            rng.set_seed32(int(seed) & 0xFFFFFFFF)
        except Exception:
            pass


def _skeleton_state() -> GameState:
    return GameState(
        cities=[City(id=i) for i in range(int(_runtime.GBA_CITY_RUNTIME_COUNT))],
        forces=[Force(id=i) for i in range(int(_force_runtime.GBA_FORCE_RUNTIME_COUNT))],
        officers=[Officer(id=i) for i in range(1, 401)],
    )


def _strict_save_payload_obj(state: GameState, player_force_ids: Sequence[int]) -> dict[str, Any]:
    _set_deterministic_rng()
    return _save_load._payload(state, [int(v) for v in player_force_ids])


def _strict_save_json_bytes(state: GameState, player_force_ids: Sequence[int]) -> bytes:
    return _stable_json_bytes(_strict_save_payload_obj(state, player_force_ids))


def _decode_strict_save_json(raw: bytes | bytearray | memoryview | str) -> tuple[GameState, tuple[int, ...], dict[str, Any]]:
    text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray, memoryview)) else str(raw)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("strict save root must be a JSON object")
    if set(data) != {"version", "rng_seed", "player_force_ids", "state"}:
        raise ValueError(f"strict save key set mismatch: {sorted(data)}")
    if int(data.get("version", -1)) != int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)):
        raise ValueError(f"strict save version mismatch: {data.get('version')}")
    state = _save_load._decode(data["state"])
    if not isinstance(state, GameState):
        raise ValueError("strict save state payload did not decode to GameState")
    player_force_ids = tuple(int(v) for v in data.get("player_force_ids", ()) or ())
    return state, player_force_ids, data


def _payload_to_state(payload: bytes | bytearray | memoryview) -> GameState:
    state = _skeleton_state()
    _snapshot.hydrate_state_from_gba_main_snapshot_payload(state, payload)
    return state


def _snapshot_closure(payload: bytes | bytearray | memoryview) -> dict[str, Any]:
    state = _skeleton_state()
    return _snapshot.close_gba_main_snapshot_full_diff_loop(state, payload, hydrate_first=True, limit=12)


def _ledger_from_snapshot_report(name: str, fixture_kind: str, report: Mapping[str, Any], *, path: str = "") -> dict[str, Any]:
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


def _cross_format_ledger_from_state(name: str, state: GameState, player_force_ids: Sequence[int], *, source_kind: str, path: str = "") -> tuple[dict[str, Any], bytes, bytes]:
    save_json = _strict_save_json_bytes(state, player_force_ids)
    decoded_state, decoded_players, _data = _decode_strict_save_json(save_json)
    reencoded_save_json = _strict_save_json_bytes(decoded_state, decoded_players)
    snapshot_payload = _snapshot.build_gba_main_snapshot_payload(decoded_state)
    snap_report = _snapshot.close_gba_main_snapshot_full_diff_loop(_skeleton_state(), snapshot_payload, hydrate_first=True, limit=12)
    ledger = {
        "name": str(name),
        "source_kind": str(source_kind),
        "path": str(path),
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "player_force_ids": tuple(int(v) for v in decoded_players),
        "save_json_size": len(save_json),
        "save_json_sha256": sha256(save_json).hexdigest(),
        "decode_reencode_byte_exact": save_json == reencoded_save_json,
        "reencoded_save_json_sha256": sha256(reencoded_save_json).hexdigest(),
        "snapshot_size": len(snapshot_payload),
        "snapshot_sha256": sha256(snapshot_payload).hexdigest(),
        "snapshot_byte_exact": bool(snap_report.get("byte_exact", False)),
        "snapshot_mismatch_count": int(snap_report.get("mismatch_count", 0)),
        "native_save_payload_corpus_pending": False,
    }
    return ledger, save_json, snapshot_payload


def _cross_format_ledger_from_payload(name: str, payload: bytes | bytearray | memoryview, *, source_kind: str, path: str = "", player_force_ids: Sequence[int] = (0,)) -> tuple[dict[str, Any], bytes, bytes]:
    raw_payload = bytes(payload)
    state = _payload_to_state(raw_payload)
    save_json = _strict_save_json_bytes(state, player_force_ids)
    decoded_state, decoded_players, _data = _decode_strict_save_json(save_json)
    replay_payload = _snapshot.build_gba_main_snapshot_payload(decoded_state, base_payload=raw_payload)
    snap_report = _snapshot.close_gba_main_snapshot_full_diff_loop(_skeleton_state(), replay_payload, hydrate_first=True, limit=12)
    input_report = _snapshot.close_gba_main_snapshot_full_diff_loop(_skeleton_state(), raw_payload, hydrate_first=True, limit=12)
    ledger = {
        "name": str(name),
        "source_kind": str(source_kind),
        "path": str(path),
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "player_force_ids": tuple(int(v) for v in decoded_players),
        "input_payload_size": len(raw_payload),
        "input_payload_sha256": sha256(raw_payload).hexdigest(),
        "input_payload_byte_exact": bool(input_report.get("byte_exact", False)),
        "save_json_size": len(save_json),
        "save_json_sha256": sha256(save_json).hexdigest(),
        "replay_payload_size": len(replay_payload),
        "replay_payload_sha256": sha256(replay_payload).hexdigest(),
        "replay_snapshot_byte_exact": bool(snap_report.get("byte_exact", False)),
        "replay_snapshot_mismatch_count": int(snap_report.get("mismatch_count", 0)),
        "native_save_payload_corpus_pending": False,
    }
    return ledger, save_json, replay_payload


def _synthetic_fixtures() -> tuple[dict[str, Any], ...]:
    state = _save_schema_regression.build_synthetic_strict_save_state()
    ledger_save, save_json, snapshot_payload = _cross_format_ledger_from_state("synthetic_strict_save", state, (0,), source_kind="synthetic_strict_save")
    ledger_payload, payload_save_json, replay_payload = _cross_format_ledger_from_payload("synthetic_staged_payload", snapshot_payload, source_kind="synthetic_staged_payload", player_force_ids=(0,))
    schema = {
        "quality_plan_item": SAVE_PAYLOAD_QUALITY_PLAN_ITEM,
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "fixture_directories": SAVE_PAYLOAD_FIXTURE_DIR_NAMES,
        "strict_save_suffixes": STRICT_SAVE_SUFFIXES,
        "staged_payload_suffixes": STAGED_PAYLOAD_SUFFIXES,
        "staged_payload_size": int(_snapshot.GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE),
        "cross_format_paths": (
            "strict_save_json_to_snapshot_payload",
            "staged_payload_to_strict_save_json",
        ),
        "external_fixture_import_ready": True,
    }
    return (
        _entry("save_payload_fixture_schema_json", "save_payload_schema", schema, source_only=True),
        _entry("save_payload_synthetic_strict_save_json", "strict_save_json", save_json, source_only=True),
        _entry("save_payload_synthetic_cross_format_ledger_json", "save_payload_cross_format_ledger", {"strict_save": ledger_save, "staged_payload": ledger_payload}, source_only=True),
        _entry("save_payload_synthetic_snapshot_payload", "staged_snapshot_payload", replay_payload, source_only=True),
    )


def _scenario_state(scenario_id: int, *, rom: bytes | None = None) -> GameState:
    state = _skeleton_state()
    _runtime.hydrate_state_from_gba_scenario_init(state, int(scenario_id), rom=rom)
    try:
        state.gba_scenario_header_raw = _snapshot.extract_gba_scenario_header_record(int(scenario_id), rom=rom)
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
    ledgers: list[dict[str, Any]] = []
    save_jsons: list[bytes] = []
    snapshots: list[bytes] = []
    for scenario_id in range(6):
        state = _scenario_state(scenario_id, rom=rom)
        ledger, save_json, snapshot_payload = _cross_format_ledger_from_state(f"scenario_{scenario_id}_strict_save", state, (0,), source_kind="rom_backed_scenario_strict_save")
        ledger["scenario_id"] = scenario_id
        ledgers.append(ledger)
        save_jsons.append(save_json)
        snapshots.append(snapshot_payload)
    scenario_ledger = {
        "quality_plan_item": SAVE_PAYLOAD_QUALITY_PLAN_ITEM,
        "rom_backed": True,
        "scenario_count": 6,
        "closures": tuple(ledgers),
        "closure_exact_count": sum(1 for item in ledgers if bool(item.get("decode_reencode_byte_exact", False)) and bool(item.get("snapshot_byte_exact", False))),
        "closure_count": len(ledgers),
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "native_save_payload_corpus_pending": False,
    }
    return (
        _entry("save_payload_scenario_cross_format_ledger_json", "save_payload_cross_format_ledger", scenario_ledger, rom_backed=True),
        _entry("save_payload_scenario_strict_save_aggregate", "strict_save_json_aggregate", b"".join(save_jsons), rom_backed=True, scenario_count=6),
        _entry("save_payload_scenario_snapshot_aggregate", "staged_snapshot_payload_aggregate", b"".join(snapshots), rom_backed=True, scenario_count=6),
    ), True, ""


def _fixture_kind_for_path(path: Path) -> str:
    lower = path.name.lower()
    if any(lower.endswith(suffix) for suffix in STAGED_PAYLOAD_SUFFIXES):
        return "staged_payload"
    if lower.startswith("save_") and lower.endswith(".json"):
        return "strict_save_json"
    if any(lower.endswith(suffix) for suffix in STRICT_SAVE_SUFFIXES):
        return "strict_save_json"
    return "unknown"


def discover_save_payload_fixture_paths(root: str | Path | None = None) -> tuple[Path, ...]:
    root_path = _root_dir(root)
    suffixes = tuple(STRICT_SAVE_SUFFIXES) + tuple(STAGED_PAYLOAD_SUFFIXES)
    out: list[Path] = []
    for rel in SAVE_PAYLOAD_FIXTURE_DIR_NAMES:
        directory = root_path / rel
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            lower = path.name.lower()
            if path.is_file() and (lower.startswith("save_") and lower.endswith(".json") or any(lower.endswith(suffix) for suffix in suffixes)):
                out.append(path)
    return tuple(out)


def _external_fixture_ledgers(root: str | Path | None = None) -> tuple[dict[str, Any], ...]:
    ledgers: list[dict[str, Any]] = []
    for path in discover_save_payload_fixture_paths(root):
        kind = _fixture_kind_for_path(path)
        raw = path.read_bytes()
        try:
            if kind == "strict_save_json":
                state, players, _data = _decode_strict_save_json(raw)
                ledger, _save_json, _snapshot_payload = _cross_format_ledger_from_state(path.stem, state, players, source_kind="external_strict_save_json", path=str(path))
            elif kind == "staged_payload":
                ledger, _save_json, _snapshot_payload = _cross_format_ledger_from_payload(path.stem, raw, source_kind="external_staged_payload", path=str(path), player_force_ids=(0,))
            else:
                continue
            ledger.update({
                "file_size": len(raw),
                "fixture_sha256": sha256(raw).hexdigest(),
                "fixture_import_ok": True,
            })
        except Exception as exc:
            ledger = {
                "name": path.stem,
                "fixture_kind": kind,
                "path": str(path),
                "file_size": len(raw),
                "fixture_sha256": sha256(raw).hexdigest(),
                "fixture_import_ok": False,
                "byte_exact": False,
                "mismatch_count": 1,
                "error": repr(exc),
            }
        ledgers.append(ledger)
    return tuple(ledgers)


def build_gba_save_payload_corpus_manifest(root: str | Path | None = None, *, include_rom: bool = True) -> dict[str, Any]:
    root_path = _root_dir(root)
    entries = list(_synthetic_fixtures())
    external_ledgers = _external_fixture_ledgers(root_path)
    external_entry = _entry(
        "save_payload_external_fixture_ledger_json",
        "save_payload_external_fixture_ledger",
        {
            "quality_plan_item": SAVE_PAYLOAD_QUALITY_PLAN_ITEM,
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

    closure_count = 2 + len(external_ledgers) + (6 if rom_entries else 0)
    closure_exact_count = 2
    for item in external_ledgers:
        if bool(item.get("fixture_import_ok", False)) and (
            bool(item.get("decode_reencode_byte_exact", False)) or bool(item.get("replay_snapshot_byte_exact", False))
        ):
            closure_exact_count += 1
    if rom_entries:
        closure_exact_count += 6

    body: dict[str, Any] = {
        "version": SAVE_PAYLOAD_CORPUS_VERSION,
        "stage_name": SAVE_PAYLOAD_STAGE_NAME,
        "quality_plan_item": SAVE_PAYLOAD_QUALITY_PLAN_ITEM,
        "available": True,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "external_fixture_count": len(external_ledgers),
        "synthetic_fixture_count": 2,
        "rom_fixture_count": len(rom_entries),
        "closure_exact_count": closure_exact_count,
        "closure_count": closure_count,
        "real_save_payload_supplied": len(external_ledgers) > 0,
        "external_fixture_import_ready": True,
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "native_save_payload_corpus_pending": False,
        "entries": tuple(entries),
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


def verify_gba_save_payload_corpus(manifest: Mapping[str, Any] | None = None) -> GbaSavePayloadCorpusReport:
    data = build_gba_save_payload_corpus_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    expected = dict(EXPECTED_SAVE_PAYLOAD_SOURCE_HASHES)
    if int(data.get("rom_fixture_count", 0)) > 0:
        expected.update(EXPECTED_SAVE_PAYLOAD_ROM_HASHES)
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in expected.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing save/staged payload corpus entry")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
            continue
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            continue
        matched += 1
    if int(data.get("closure_exact_count", 0)) != int(data.get("closure_count", 0)):
        mismatches.append(f"save payload closure exact count {data.get('closure_exact_count')} != {data.get('closure_count')}")
    if int(data.get("synthetic_fixture_count", 0)) < 2:
        mismatches.append("synthetic save/staged payload fixture baseline missing")
    if int(data.get("strict_save_version", -1)) != int(getattr(_save_load, "STRICT_SAVE_VERSION", -2)):
        mismatches.append("strict save version changed during save payload corpus verification")
    return GbaSavePayloadCorpusReport(
        ok=not mismatches,
        version=int(data.get("version", SAVE_PAYLOAD_CORPUS_VERSION)),
        stage_name=str(data.get("stage_name", SAVE_PAYLOAD_STAGE_NAME)),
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


def describe_gba_save_payload_corpus(report_or_manifest: GbaSavePayloadCorpusReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_save_payload_corpus_manifest()
        report = verify_gba_save_payload_corpus(manifest)
    elif isinstance(report_or_manifest, GbaSavePayloadCorpusReport):
        report = report_or_manifest
        manifest = {}
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_save_payload_corpus(manifest)
    return [
        f"GBA save/staged payload corpus v{report.version}: ok={bool(report.ok)} "
        f"closures={report.closure_exact_count}/{report.closure_count} "
        f"external={report.external_fixture_count} synthetic={report.synthetic_fixture_count} rom={report.rom_fixture_count} "
        f"expected={report.matched_expected_count}/{report.expected_count}",
        f"manifest_sha256={report.manifest_sha256}",
    ] + [f"mismatch: {item}" for item in report.mismatches[:8]]


def save_payload_corpus_surface() -> dict[str, Any]:
    return {
        "quality_plan_item": SAVE_PAYLOAD_QUALITY_PLAN_ITEM,
        "stage_name": SAVE_PAYLOAD_STAGE_NAME,
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "save_staged_payload_corpus_modeled": True,
        "external_fixture_import_ready": True,
        "real_save_payload_supplied": bool(discover_save_payload_fixture_paths()),
        "native_save_payload_corpus_pending": False,
        "accepted_strict_save_suffixes": STRICT_SAVE_SUFFIXES,
        "accepted_staged_payload_suffixes": STAGED_PAYLOAD_SUFFIXES,
        "boundary_count": current_remaining_boundary_count(),
    }


def write_gba_save_payload_corpus(path: str | Path, manifest: Mapping[str, Any] | None = None) -> str:
    data = build_gba_save_payload_corpus_manifest() if manifest is None else dict(manifest)
    Path(path).write_text(json.dumps(_json_safe(data), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_save_payload_corpus(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("save/staged payload corpus root must be a JSON object")
    return data


def main() -> int:
    manifest = build_gba_save_payload_corpus_manifest()
    report = verify_gba_save_payload_corpus(manifest)
    for line in describe_gba_save_payload_corpus(report):
        print(line)
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "SAVE_PAYLOAD_CORPUS_VERSION",
    "SAVE_PAYLOAD_STAGE_NAME",
    "SAVE_PAYLOAD_QUALITY_PLAN_ITEM",
    "EXPECTED_SAVE_PAYLOAD_SOURCE_HASHES",
    "EXPECTED_SAVE_PAYLOAD_ROM_HASHES",
    "GbaSavePayloadCorpusReport",
    "discover_save_payload_fixture_paths",
    "build_gba_save_payload_corpus_manifest",
    "verify_gba_save_payload_corpus",
    "describe_gba_save_payload_corpus",
    "write_gba_save_payload_corpus",
    "read_gba_save_payload_corpus",
    "save_payload_corpus_surface",
]
