"""Q14 known deviations / emulator diff ledger.

The gameplay/decompilation boundary inventory is closed.  This module keeps the
remaining *quality* differences explicitly separated from functional boundaries:
frame cadence, hardware presentation timing, audio timing, controller debounce,
and external emulator fixture ingestion.  The ledger is machine-readable so a
future emulator trace can be dropped into the fixture directories and compared
without reopening the 95 closed gameplay boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

EMULATOR_DIFF_LEDGER_VERSION = 1
EMULATOR_DIFF_LEDGER_STAGE_NAME = "post_boundary_known_deviation_emulator_diff_ledger_v1"
EMULATOR_DIFF_LEDGER_QUALITY_PLAN_ITEM = "Q14"

LEDGER_STATUSES: tuple[str, ...] = (
    "tracked_non_boundary",
    "external_fixture_ready",
    "accepted_cosmetic_delta",
    "needs_emulator_capture",
)

EMULATOR_FIXTURE_DIRECTORIES: tuple[dict[str, Any], ...] = (
    {
        "id": "emulator_rng_traces",
        "path": "fixtures/emulator_diff/rng",
        "extensions": (".json", ".rng.json", ".trace.json"),
        "consumer": "gba_rng_fixture_regression.py",
    },
    {
        "id": "emulator_wram_snapshots",
        "path": "fixtures/wram_snapshots",
        "extensions": (".wram", ".wram.bin", ".gba_wram"),
        "consumer": "gba_wram_snapshot_corpus.py",
    },
    {
        "id": "emulator_staged_payloads",
        "path": "fixtures/save_payloads",
        "extensions": (".snapshot", ".snapshot.bin", ".payload", ".staged", ".staged.bin"),
        "consumer": "gba_save_payload_corpus.py",
    },
    {
        "id": "emulator_visual_samples",
        "path": "fixtures/emulator_diff/visual_oam",
        "extensions": (".json", ".png", ".bmp", ".oam.json"),
        "consumer": "gba_visual_oam_regression.py",
    },
    {
        "id": "emulator_audio_samples",
        "path": "fixtures/emulator_diff/audio",
        "extensions": (".json", ".sfx.json", ".bgm.json"),
        "consumer": "gba_emulator_diff_ledger.py",
    },
)

EMULATOR_DIFF_IMPORT_SCHEMA: tuple[dict[str, Any], ...] = (
    {"field": "fixture_id", "type": "str", "required": True},
    {"field": "source", "type": "str", "required": True},
    {"field": "game_version", "type": "str", "required": True, "expected": "SANGOKUSHI ASXJ/C8 v0"},
    {"field": "scenario_id", "type": "int|optional", "required": False},
    {"field": "frame", "type": "int|optional", "required": False},
    {"field": "rng_calls", "type": "list|optional", "required": False},
    {"field": "wram_sha256", "type": "sha256|optional", "required": False},
    {"field": "payload_sha256", "type": "sha256|optional", "required": False},
    {"field": "oam_sample", "type": "object|optional", "required": False},
    {"field": "notes", "type": "str|optional", "required": False},
)


def _row(
    row_id: str,
    category: str,
    title: str,
    status: str,
    impact: str,
    python_surface: Sequence[str],
    emulator_fixture: str,
    acceptance: str,
    tokens: Mapping[str, Sequence[str]],
    notes: str = "",
    boundary_reopened: bool = False,
) -> dict[str, Any]:
    if status not in LEDGER_STATUSES:
        raise ValueError(f"unknown ledger status: {status}")
    return {
        "id": row_id,
        "category": category,
        "title": title,
        "status": status,
        "impact": impact,
        "python_surface": tuple(str(v) for v in python_surface),
        "emulator_fixture": str(emulator_fixture),
        "acceptance": str(acceptance),
        "source_tokens": {str(k): tuple(str(t) for t in v) for k, v in tokens.items()},
        "boundary_reopened": bool(boundary_reopened),
        "notes": str(notes),
    }


EMULATOR_DIFF_LEDGER_ROWS: tuple[dict[str, Any], ...] = (
    _row(
        "L01", "rng", "Emulator RNG call-order fixtures beyond synthetic key paths", "external_fixture_ready",
        "external_trace_only", ("gba_rng_trace.RomRngCallSequenceAligner", "gba_rng_fixture_regression"),
        "fixtures/emulator_diff/rng/*.rng.json",
        "Import an emulator RNG call stream and require exact rand/randint/prob replay for the named key path.",
        {"gba_rng_fixture_regression.py": ("EXPECTED_RNG_FIXTURE", "build_gba_rng_fixture_regression_manifest"), "gba_rng_trace.py": ("RomRngCallSequenceAligner",)},
        notes="The Python schema is locked; no emulator export is bundled in this source-only round.",
    ),
    _row(
        "L02", "snapshot", "Real WRAM staged snapshot dump corpus", "external_fixture_ready",
        "external_dump_only", ("gba_wram_snapshot_corpus", "gba_snapshot.close_gba_main_snapshot_full_diff_loop_from_wram"),
        "fixtures/wram_snapshots/*.{wram,wram.bin,gba_wram}",
        "Every captured WRAM dump must extract, hydrate, repack, and diff-close section-by-section.",
        {"gba_wram_snapshot_corpus.py": ("_external_fixture_ledgers", "closures"), "gba_snapshot.py": ("close_gba_main_snapshot_full_diff_loop_from_wram",)},
    ),
    _row(
        "L03", "save_payload", "Real manual-slot staged payload / strict-save corpus", "external_fixture_ready",
        "external_payload_only", ("gba_save_payload_corpus", "save_load strict schema"),
        "fixtures/save_payloads/*.{json,snapshot,payload,staged}",
        "Imported save/staged payloads must round-trip through strict save JSON and GBA staged snapshot bytes.",
        {"gba_save_payload_corpus.py": ("_external_fixture_ledgers", "closures"), "save_load.py": ("STRICT_SAVE_VERSION", "def save_game", "def load_game")},
    ),
    _row(
        "L04", "visual", "Exact frame cadence for battle background/OAM presentation", "needs_emulator_capture",
        "cosmetic_frame_timing", ("gba_visual_oam_regression", "gba_battle_display"),
        "fixtures/emulator_diff/visual_oam/battle_frame_*.json",
        "Frame-by-frame BG/OAM dumps should match the presenter matrix, or record a cosmetic delta with frame numbers.",
        {"gba_visual_oam_regression.py": ("build_gba_visual_oam_regression_manifest", "formation_oam"), "gba_battle_display.py": ("build_gba_battle_command_menu_surface", "build_gba_battle_result_popup_surface")},
        notes="Current model locks OAM-like surfaces, not exact hardware VBlank timing.",
    ),
    _row(
        "L05", "visual", "Menu cursor repeat and controller debounce timing", "accepted_cosmetic_delta",
        "input_timing_cosmetic", ("manual parity matrix", "CLI menu surfaces"),
        "fixtures/emulator_diff/input/menu_cursor_*.json",
        "Diff ledger should record button sequence, frame, selected index, and expected Python logical state.",
        {"gba_manual_parity_regression.py": ("manual_parity_matrix", "source_tokens"), "rom_free_csv_runtime/game_loop.py": ("display_menu",)},
    ),
    _row(
        "L06", "visual", "Fade, wipe, and scene-transition palette timing", "accepted_cosmetic_delta",
        "palette_transition_cosmetic", ("gba_visual_oam_regression",),
        "fixtures/emulator_diff/visual_oam/fade_*.json",
        "Palette/transition fixtures may be added without changing command/runtime state hashes.",
        {"gba_visual_oam_regression.py": ("visual_oam_presenter", "backgrounds"), "gba_battle_display.py": ("palette", "background")},
    ),
    _row(
        "L07", "audio", "BGM and SFX trigger/frame timing", "tracked_non_boundary",
        "audio_cosmetic", ("gba_extract_assets audio song table", "known-deviation ledger"),
        "fixtures/emulator_diff/audio/*.{json,sfx.json,bgm.json}",
        "Audio samples should record event id, frame, scene, and optional SFX/BGM code when emulator instrumentation is available.",
        {"gba_extract_assets.py": ("GBA_AUDIO_SONG_TABLE_OFFSET", "audio_song_track"), "gba_emulator_diff_ledger.py": ("EMULATOR_FIXTURE_DIRECTORIES", "emulator_audio_samples")},
        notes="The asset pack carries raw song table/header/track/tone-bank bytes; frame timing remains non-gameplay quality data.",
    ),
    _row(
        "L08", "text", "Pixel-exact glyph kerning and text-window pacing", "accepted_cosmetic_delta",
        "text_rendering_cosmetic", ("gba_text_message_regression", "gba_manual_parity_regression"),
        "fixtures/emulator_diff/visual_oam/text_window_*.json",
        "Message ids and CP932 strings are locked; frame pacing/glyph kerning can be fixture-diffed separately.",
        {"gba_text_message_regression.py": ("EXPECTED_TEXT_MESSAGE_HASHES", "FORMAT_PRINT_STRING"), "gba_manual_parity_regression.py": ("manual_refs",)},
    ),
    _row(
        "L09", "battle_animation", "Attack, duel, fire, rockfall, and gate-repair animation frame traces", "needs_emulator_capture",
        "animation_cosmetic", ("gba_battle_ai_regression", "gba_battle_contact"),
        "fixtures/emulator_diff/visual_oam/battle_animation_*.json",
        "Animation trace should attach to an existing battle action hash, not replace damage/state validation.",
        {"gba_battle_ai_regression.py": ("battle_ai_tactical_trace", "scene_actions"), "rom_free_csv_runtime/battle_contact.py": ("GBA_BATTLE_ATTACK_RESULT_POPUP_ADDR", "GBA_BATTLE_GATE_REPAIR_PRESENTER_ADDR")},
    ),
    _row(
        "L10", "battle_ai", "Emulator tactical scenario expansion beyond synthetic cases", "external_fixture_ready",
        "external_scenario_only", ("gba_battle_ai_regression", "gba_battle_loop"),
        "fixtures/emulator_diff/battle_ai/*.json",
        "Captured tactical scenes should map to the same action schema and compare action hashes / final tactical state.",
        {"gba_battle_ai_regression.py": ("command_case_count", "scene_loop"), "gba_battle_loop.py": ("gba_battle_scene_main_loop",)},
    ),
    _row(
        "L11", "manual", "Manual OCR / image-only page parity expansion", "tracked_non_boundary",
        "documentation_quality", ("gba_manual_parity_regression",),
        "fixtures/emulator_diff/manual_ocr/*.json",
        "Image-only manual page OCR can add anchors to the parity matrix without changing runtime fixtures.",
        {"gba_manual_parity_regression.py": ("MANUAL_REFERENCES", "MANUAL_PARITY_ROWS")},
    ),
    _row(
        "L12", "performance", "Long-running emulator-assisted corpus budget", "external_fixture_ready",
        "ci_budget_external", ("gba_performance_regression",),
        "fixtures/emulator_diff/performance/*.json",
        "External performance fixtures should declare time budget, observed seconds, and skipped heavy probes.",
        {"gba_performance_regression.py": ("EXPECTED_PERFORMANCE_SOURCE_HASHES", "probe_mode")},
    ),
    _row(
        "L13", "packaging", "Release artifact traceability for emulator-diff attachments", "tracked_non_boundary",
        "release_hygiene", ("gba_package_manifest_regression",),
        "rotk4_emulator_diff_ledger_v{round}.json",
        "Every release should carry the ledger manifest so external emulator diffs can be tied to a scripts zip hash.",
        {"gba_package_manifest_regression.py": ("ROUND_ARTIFACT_SCHEMA", "deterministic_scripts_zip_bytes")},
    ),
    _row(
        "L14", "deviation_policy", "No known gameplay/runtime byte boundary remains open", "tracked_non_boundary",
        "policy_guard", ("remaining boundary CSV", "post-boundary audit"),
        "rotk4_remaining_boundaries_v*.csv",
        "Any future actual gameplay/byte mismatch must create a new explicit issue instead of hiding in cosmetic ledger rows.",
        {"gba_post_boundary_audit.py": ("remaining_boundary_csv", "runtime_surfaces"), "gba_quality_corpus.py": ("boundary_count",)},
    ),
)

EXPECTED_EMULATOR_DIFF_LEDGER_HASHES: dict[str, tuple[int, str]] = {
    "emulator_diff_boundary_policy_json": (233, "d9d931d924c240b2a05f67a7cac032d61b4affb824690019eed121c840d56eb5"),
    "emulator_diff_external_inventory_json": (549, "14985b913b1d5a1ad79a868ca36f2de8106d8d2cc49b803e759a390e0212d8e1"),
    "emulator_diff_fixture_directories_json": (821, "c6eba03507e7769a38abe9d7258145ee0aceccc4593d5c8d4ca143408b6424db"),
    "emulator_diff_import_schema_json": (629, "e373e724bbe79598f269a438852c34d9f7a8a697c9f76cad7ac1bb790fbf8bd8"),
    "emulator_diff_ledger_rows_json": (8759, "0032d562a134ea2c40b29d0f15229104b68bcc6c0320260ee83d60a3eb51b75d"),
    "emulator_diff_source_token_matrix_json": (4655, "7128e283f999be5b444c97f64cf435d0c8e7ecb6b5c5f4b85f18c8ad1fe382a4"),
}


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "as_dict"):
        return _json_safe(value.as_dict())
    if hasattr(value, "__dataclass_fields__"):
        return _json_safe(asdict(value))
    return value


def _stable_json_bytes(value: Any) -> bytes:
    return json.dumps(_json_safe(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _entry(name: str, kind: str, payload: bytes, **metadata: Any) -> dict[str, Any]:
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(payload),
        "sha256_hex": sha256(payload).hexdigest(),
        "metadata": _json_safe(metadata),
    }


def _token_checks(root: Path) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    for row in EMULATOR_DIFF_LEDGER_ROWS:
        for filename, tokens in dict(row.get("source_tokens", {}) or {}).items():
            path = root / str(filename)
            try:
                text = path.read_text(encoding="utf-8")
            except Exception:
                text = ""
            for token in tuple(tokens):
                rows.append({
                    "ledger_id": row["id"],
                    "file": str(filename),
                    "token": str(token),
                    "present": bool(token and token in text),
                })
    return tuple(rows)


def _external_fixture_inventory(root: Path) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    for directory in EMULATOR_FIXTURE_DIRECTORIES:
        rel = Path(str(directory["path"]))
        exts = tuple(str(v) for v in directory.get("extensions", ()) or ())
        base = root / rel
        if not base.is_dir():
            rows.append({
                "id": directory["id"],
                "path": rel.as_posix(),
                "exists": False,
                "file_count": 0,
                "files": (),
            })
            continue
        files = []
        for candidate in sorted(base.rglob("*")):
            if candidate.is_file() and (not exts or candidate.name.endswith(exts)):
                payload = candidate.read_bytes()
                files.append({
                    "path": candidate.relative_to(root).as_posix(),
                    "size": len(payload),
                    "sha256_hex": sha256(payload).hexdigest(),
                })
        rows.append({
            "id": directory["id"],
            "path": rel.as_posix(),
            "exists": True,
            "file_count": len(files),
            "files": tuple(files),
        })
    return tuple(rows)


def build_gba_emulator_diff_ledger_manifest(root: str | Path | None = None) -> dict[str, Any]:
    root_path = Path(__file__).resolve().parent if root is None else Path(root)
    token_rows = _token_checks(root_path)
    inventory = _external_fixture_inventory(root_path)
    source_payloads = {
        "emulator_diff_ledger_rows_json": _stable_json_bytes(EMULATOR_DIFF_LEDGER_ROWS),
        "emulator_diff_import_schema_json": _stable_json_bytes(EMULATOR_DIFF_IMPORT_SCHEMA),
        "emulator_diff_fixture_directories_json": _stable_json_bytes(EMULATOR_FIXTURE_DIRECTORIES),
        "emulator_diff_source_token_matrix_json": _stable_json_bytes(token_rows),
        "emulator_diff_boundary_policy_json": _stable_json_bytes({
            "quality_plan_item": EMULATOR_DIFF_LEDGER_QUALITY_PLAN_ITEM,
            "boundary_count": 0,
            "functional_boundary_reopened_count": 0,
            "ledger_rows_do_not_reopen_boundaries": True,
            "future_gameplay_mismatch_policy": "create a new explicit issue; do not hide it in cosmetic ledger rows",
        }),
        "emulator_diff_external_inventory_json": _stable_json_bytes(inventory),
    }
    entries = [
        _entry(name, "known_deviation_emulator_diff_ledger", payload, version=EMULATOR_DIFF_LEDGER_VERSION)
        for name, payload in sorted(source_payloads.items())
    ]
    boundary_reopened = tuple(str(row["id"]) for row in EMULATOR_DIFF_LEDGER_ROWS if bool(row.get("boundary_reopened", False)))
    missing_tokens = tuple(row for row in token_rows if not bool(row.get("present", False)))
    external_file_count = sum(int(item.get("file_count", 0)) for item in inventory)
    status_counts: dict[str, int] = {status: 0 for status in LEDGER_STATUSES}
    category_counts: dict[str, int] = {}
    for row in EMULATOR_DIFF_LEDGER_ROWS:
        status_counts[str(row["status"])] = status_counts.get(str(row["status"]), 0) + 1
        category_counts[str(row["category"])] = category_counts.get(str(row["category"]), 0) + 1
    summary = {
        "row_count": len(EMULATOR_DIFF_LEDGER_ROWS),
        "category_count": len(category_counts),
        "status_counts": status_counts,
        "category_counts": category_counts,
        "external_fixture_directory_count": len(EMULATOR_FIXTURE_DIRECTORIES),
        "external_fixture_file_count": external_file_count,
        "token_check_count": len(token_rows),
        "missing_token_count": len(missing_tokens),
        "functional_boundary_reopened_count": len(boundary_reopened),
    }
    body: dict[str, Any] = {
        "version": EMULATOR_DIFF_LEDGER_VERSION,
        "stage_name": EMULATOR_DIFF_LEDGER_STAGE_NAME,
        "quality_plan_item": EMULATOR_DIFF_LEDGER_QUALITY_PLAN_ITEM,
        "ledger_rows": EMULATOR_DIFF_LEDGER_ROWS,
        "fixture_directories": EMULATOR_FIXTURE_DIRECTORIES,
        "import_schema": EMULATOR_DIFF_IMPORT_SCHEMA,
        "external_fixture_inventory": inventory,
        "source_token_matrix": token_rows,
        "coverage_summary": summary,
        "entries": tuple(entries),
        "boundary_reopened_ids": boundary_reopened,
        "missing_tokens": missing_tokens,
        "expected_count": len(EXPECTED_EMULATOR_DIFF_LEDGER_HASHES),
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


@dataclass(frozen=True)
class GbaEmulatorDiffLedgerReport:
    ok: bool
    version: int
    stage_name: str
    row_count: int
    category_count: int
    external_fixture_directory_count: int
    external_fixture_file_count: int
    token_check_count: int
    missing_token_count: int
    functional_boundary_reopened_count: int
    matched_expected_count: int
    expected_count: int
    manifest_sha256: str
    mismatch_count: int
    mismatches: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def verify_gba_emulator_diff_ledger(manifest: Mapping[str, Any] | None = None) -> GbaEmulatorDiffLedgerReport:
    data = build_gba_emulator_diff_ledger_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in tuple(data.get("entries", ()) or ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_EMULATOR_DIFF_LEDGER_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(expected_size) > 0 and int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if expected_hash and str(entry.get("sha256_hex", "")) != expected_hash:
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        elif expected_hash:
            matched += 1
    summary = dict(data.get("coverage_summary", {}) or {})
    row_count = int(summary.get("row_count", 0))
    category_count = int(summary.get("category_count", 0))
    missing_token_count = int(summary.get("missing_token_count", 0))
    reopened = int(summary.get("functional_boundary_reopened_count", 0))
    if row_count < 12:
        mismatches.append(f"ledger row count unexpectedly small: {row_count}")
    if category_count < 8:
        mismatches.append(f"ledger category count unexpectedly small: {category_count}")
    if missing_token_count:
        mismatches.append(f"source token misses: {missing_token_count}")
    if reopened:
        mismatches.append(f"functional boundary reopened count must be zero, got {reopened}")
    statuses = set(str(row.get("status", "")) for row in tuple(data.get("ledger_rows", ()) or ()) if isinstance(row, Mapping))
    if not {"external_fixture_ready", "needs_emulator_capture", "tracked_non_boundary"}.issubset(statuses):
        mismatches.append(f"ledger statuses incomplete: {sorted(statuses)}")
    return GbaEmulatorDiffLedgerReport(
        ok=not mismatches,
        version=int(data.get("version", EMULATOR_DIFF_LEDGER_VERSION)),
        stage_name=str(data.get("stage_name", EMULATOR_DIFF_LEDGER_STAGE_NAME)),
        row_count=row_count,
        category_count=category_count,
        external_fixture_directory_count=int(summary.get("external_fixture_directory_count", 0)),
        external_fixture_file_count=int(summary.get("external_fixture_file_count", 0)),
        token_check_count=int(summary.get("token_check_count", 0)),
        missing_token_count=missing_token_count,
        functional_boundary_reopened_count=reopened,
        matched_expected_count=matched,
        expected_count=len(EXPECTED_EMULATOR_DIFF_LEDGER_HASHES),
        manifest_sha256=str(data.get("manifest_sha256", "")),
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
    )


def describe_gba_emulator_diff_ledger(report_or_manifest: GbaEmulatorDiffLedgerReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_emulator_diff_ledger_manifest()
        report = verify_gba_emulator_diff_ledger(manifest)
    elif isinstance(report_or_manifest, GbaEmulatorDiffLedgerReport):
        report = report_or_manifest
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_emulator_diff_ledger(manifest)
    lines = [
        f"GBA known deviations / emulator diff ledger v{report.version}: ok={bool(report.ok)} "
        f"rows={report.row_count} categories={report.category_count} "
        f"external_files={report.external_fixture_file_count} "
        f"tokens={report.token_check_count - report.missing_token_count}/{report.token_check_count} "
        f"expected={report.matched_expected_count}/{report.expected_count}",
        f"  reopened_boundaries={report.functional_boundary_reopened_count} manifest_sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_emulator_diff_ledger(path: str | Path, *, root: str | Path | None = None) -> str:
    manifest = build_gba_emulator_diff_ledger_manifest(root=root)
    Path(path).write_text(json.dumps(_json_safe(manifest), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def emulator_diff_ledger_surface() -> dict[str, Any]:
    return {
        "version": EMULATOR_DIFF_LEDGER_VERSION,
        "stage_name": EMULATOR_DIFF_LEDGER_STAGE_NAME,
        "quality_plan_item": EMULATOR_DIFF_LEDGER_QUALITY_PLAN_ITEM,
        "known_deviations_emulator_diff_ledger_modeled": True,
        "native_known_deviation_ledger_pending": False,
        "ledger_row_count": len(EMULATOR_DIFF_LEDGER_ROWS),
        "fixture_directory_count": len(EMULATOR_FIXTURE_DIRECTORIES),
        "import_schema_field_count": len(EMULATOR_DIFF_IMPORT_SCHEMA),
        "functional_boundary_reopened_count": 0,
        "boundary_count": 0,
    }


if __name__ == "__main__":
    manifest = build_gba_emulator_diff_ledger_manifest()
    report = verify_gba_emulator_diff_ledger(manifest)
    for line in describe_gba_emulator_diff_ledger(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "EMULATOR_DIFF_LEDGER_VERSION", "EMULATOR_DIFF_LEDGER_STAGE_NAME", "EMULATOR_DIFF_LEDGER_QUALITY_PLAN_ITEM",
    "LEDGER_STATUSES", "EMULATOR_FIXTURE_DIRECTORIES", "EMULATOR_DIFF_IMPORT_SCHEMA", "EMULATOR_DIFF_LEDGER_ROWS",
    "EXPECTED_EMULATOR_DIFF_LEDGER_HASHES", "GbaEmulatorDiffLedgerReport",
    "build_gba_emulator_diff_ledger_manifest", "verify_gba_emulator_diff_ledger", "describe_gba_emulator_diff_ledger",
    "write_gba_emulator_diff_ledger", "emulator_diff_ledger_surface",
]
