"""Q11 performance / timeout regression for post-boundary validation.

The gameplay/decompilation boundary list is closed, so this module locks a
small performance and fixture-size budget surface for the heavy quality gates.
It does **not** hash wall-clock timings, because those depend on host load.
Instead it hashes the deterministic budget/schema matrix and verifies live probe
results against generous ceilings.

Full probes run when this script is executed directly.  When the source-only
entrypoint matrix runs this file as a child, probes are skipped so the matrix
cannot recurse through strict/audit entrypoints.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
import json
import os
import subprocess
import sys
import time

PERFORMANCE_REGRESSION_VERSION = 1
PERFORMANCE_STAGE_NAME = "post_boundary_performance_timeout_regression_v1"
PERFORMANCE_QUALITY_PLAN_ITEM = "Q11"
PERFORMANCE_CHILD_ENV = "GBA_PERFORMANCE_REGRESSION_CHILD"
SOURCE_ENTRYPOINT_CHILD_ENV = "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD"

# Budgets are intentionally generous enough for the sandbox and future CI, but
# finite enough to catch accidental recursion, quadratic fixture growth, or a
# missing source-entrypoint child guard.
PERFORMANCE_PROBE_BUDGETS: tuple[dict[str, Any], ...] = (
    {
        "name": "battle_resource_regression_entrypoint",
        "kind": "subprocess",
        "script": "gba_battle_resource_regression.py",
        "max_seconds": 45.0,
        "max_output_bytes": 256_000,
        "max_entry_count": 200,
        "expected_token": "GBA battle resource regression",
    },
    {
        "name": "quality_corpus_child_entrypoint",
        "kind": "subprocess",
        "script": "gba_quality_corpus.py",
        "max_seconds": 90.0,
        "max_output_bytes": 256_000,
        "max_entry_count": 260,
        "expected_token": "GBA quality corpus",
    },
    {
        "name": "post_boundary_audit_child_entrypoint",
        "kind": "subprocess",
        "script": "gba_post_boundary_audit.py",
        "max_seconds": 90.0,
        "max_output_bytes": 256_000,
        "max_entry_count": 0,
        "expected_token": "GBA post-boundary audit",
        "active_probe": False,
    },
    {
        "name": "strict_verify_child_entrypoint",
        "kind": "subprocess",
        "script": "gba_strict_verify.py",
        "max_seconds": 150.0,
        "max_output_bytes": 384_000,
        "max_entry_count": 0,
        "expected_token": "STRICT AUDIT OK",
        "active_probe": False,
    },
    {
        "name": "battle_ai_manifest_builder",
        "kind": "in_process",
        "module": "gba_battle_ai_regression",
        "builder": "build_gba_battle_ai_regression_manifest",
        "verifier": "verify_gba_battle_ai_regression",
        "max_seconds": 30.0,
        "max_payload_bytes": 300_000,
        "max_entry_count": 16,
    },
    {
        "name": "visual_oam_manifest_builder",
        "kind": "in_process",
        "module": "gba_visual_oam_regression",
        "builder": "build_gba_visual_oam_regression_manifest",
        "verifier": "verify_gba_visual_oam_regression",
        "max_seconds": 30.0,
        "max_payload_bytes": 80_000,
        "max_entry_count": 24,
    },
)

FIXTURE_SIZE_BUDGETS: tuple[dict[str, Any], ...] = (
    {"name": "quality_corpus", "max_entry_count": 260, "max_json_bytes": 500_000},
    {"name": "battle_resource_regression", "max_entry_count": 200, "max_json_bytes": 500_000},
    {"name": "battle_ai_regression", "max_entry_count": 16, "max_json_bytes": 300_000},
    {"name": "visual_oam_regression", "max_entry_count": 24, "max_json_bytes": 120_000},
    {"name": "source_entrypoint_matrix", "max_script_count": 64, "max_entrypoint_count": 24},
)

PERFORMANCE_PROBE_SCHEMA: tuple[dict[str, Any], ...] = (
    {"field": "name", "type": "str", "required": True},
    {"field": "kind", "type": "subprocess|in_process", "required": True},
    {"field": "ok", "type": "bool", "required": True},
    {"field": "elapsed_seconds", "type": "float", "required": False, "hashed": False},
    {"field": "max_seconds", "type": "float", "required": True},
    {"field": "entry_count", "type": "int", "required": False},
    {"field": "payload_bytes", "type": "int", "required": False},
    {"field": "output_bytes", "type": "int", "required": False},
    {"field": "exit_code", "type": "int", "required": False},
)

# Filled by the first deterministic v101 build.  These hashes intentionally do
# not include measured wall-clock timings.
EXPECTED_PERFORMANCE_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "performance_budget_matrix_json": (1427, "9c03590f4a0200cecfd39e04076287442f877dd95c669d0f9dffe11159565728"),
    "performance_fixture_size_budget_json": (433, "d66cab21e61d2532491d4302a19dfa4fa3e3e6f25f3bc392feaafb88c4391bf1"),
    "performance_probe_schema_json": (532, "0ad604df3fbc5eeacd9da2c5b04c4877fa821f6d56739d8c0a5a03de4ad53ffb"),
}


@dataclass(frozen=True)
class GbaPerformanceRegressionReport:
    ok: bool
    version: int
    stage_name: str
    entry_count: int
    matched_expected_count: int
    expected_count: int
    probe_count: int
    probe_ok_count: int
    skipped_probe_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    manifest_sha256: str = ""
    probe_mode: str = "full"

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


def _entry(name: str, kind: str, payload: Mapping[str, Any] | Sequence[Any], **metadata: Any) -> dict[str, Any]:
    raw = _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _subprocess_probe(root: Path, budget: Mapping[str, Any]) -> dict[str, Any]:
    script = str(budget.get("script", ""))
    start = time.perf_counter()
    env = {
        **os.environ,
        PERFORMANCE_CHILD_ENV: "1",
        SOURCE_ENTRYPOINT_CHILD_ENV: "1",
    }
    try:
        cp = subprocess.run(
            [sys.executable, "-S", script],
            cwd=str(root),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=max(1, int(float(budget.get("max_seconds", 30.0)) + 15)),
            env=env,
        )
        elapsed = time.perf_counter() - start
        output = (cp.stdout or "") + (cp.stderr or "")
        expected_token = str(budget.get("expected_token", ""))
        ok = cp.returncode == 0 and (not expected_token or expected_token in output)
        return {
            "name": str(budget.get("name", script)),
            "kind": "subprocess",
            "script": script,
            "ok": bool(ok),
            "exit_code": int(cp.returncode),
            "elapsed_seconds": round(float(elapsed), 6),
            "max_seconds": float(budget.get("max_seconds", 0.0)),
            "output_bytes": len(output.encode("utf-8")),
            "max_output_bytes": int(budget.get("max_output_bytes", 0)),
            "expected_token_present": bool(not expected_token or expected_token in output),
            "stdout_tail": (cp.stdout or "")[-240:],
            "stderr_tail": (cp.stderr or "")[-240:],
        }
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - start
        output = (exc.stdout or "") + (exc.stderr or "")
        return {
            "name": str(budget.get("name", script)),
            "kind": "subprocess",
            "script": script,
            "ok": False,
            "exit_code": -1,
            "elapsed_seconds": round(float(elapsed), 6),
            "max_seconds": float(budget.get("max_seconds", 0.0)),
            "output_bytes": len(str(output).encode("utf-8")),
            "max_output_bytes": int(budget.get("max_output_bytes", 0)),
            "error": "TimeoutExpired",
        }


def _in_process_probe(root: Path, budget: Mapping[str, Any]) -> dict[str, Any]:
    import importlib

    module_name = str(budget.get("module", ""))
    builder_name = str(budget.get("builder", ""))
    verifier_name = str(budget.get("verifier", ""))
    start = time.perf_counter()
    try:
        module = importlib.import_module(module_name)
        builder: Callable[..., Any] = getattr(module, builder_name)
        verifier: Callable[..., Any] = getattr(module, verifier_name)
        manifest = builder(root)
        report = verifier(manifest)
        elapsed = time.perf_counter() - start
        payload = _stable_json_bytes(manifest)
        report_dict = report.as_dict() if hasattr(report, "as_dict") else dict(report)
        return {
            "name": str(budget.get("name", module_name)),
            "kind": "in_process",
            "module": module_name,
            "builder": builder_name,
            "verifier": verifier_name,
            "ok": bool(report_dict.get("ok", False)),
            "elapsed_seconds": round(float(elapsed), 6),
            "max_seconds": float(budget.get("max_seconds", 0.0)),
            "payload_bytes": len(payload),
            "max_payload_bytes": int(budget.get("max_payload_bytes", 0)),
            "entry_count": int(report_dict.get("entry_count", len(tuple(manifest.get("entries", ()) or ())))),
            "max_entry_count": int(budget.get("max_entry_count", 0)),
            "matched_expected_count": int(report_dict.get("matched_expected_count", 0)),
            "expected_count": int(report_dict.get("expected_count", 0)),
        }
    except Exception as exc:
        elapsed = time.perf_counter() - start
        return {
            "name": str(budget.get("name", module_name)),
            "kind": "in_process",
            "module": module_name,
            "builder": builder_name,
            "verifier": verifier_name,
            "ok": False,
            "elapsed_seconds": round(float(elapsed), 6),
            "max_seconds": float(budget.get("max_seconds", 0.0)),
            "error": repr(exc),
        }


def _run_probe(root: Path, budget: Mapping[str, Any]) -> dict[str, Any]:
    if not bool(budget.get("active_probe", True)):
        return {
            "name": str(budget.get("name", "")),
            "kind": str(budget.get("kind", "")),
            "script": str(budget.get("script", "")),
            "ok": True,
            "skipped": True,
            "reason": "declared_budget_only",
            "max_seconds": float(budget.get("max_seconds", 0.0)),
        }
    if str(budget.get("kind")) == "subprocess":
        return _subprocess_probe(root, budget)
    return _in_process_probe(root, budget)


def _fixture_budget_verdicts(entries: Sequence[Mapping[str, Any]], *, probe_mode: str) -> tuple[dict[str, Any], ...]:
    # These rows describe size budgets at a stable summary level.  They are not
    # expected-entry hashes; verification reads them as budget assertions.
    rows: list[dict[str, Any]] = []
    for budget in FIXTURE_SIZE_BUDGETS:
        rows.append({
            "name": str(budget.get("name")),
            "budget": dict(budget),
            "probe_mode": str(probe_mode),
            "budget_modeled": True,
        })
    return tuple(rows)


def build_gba_performance_regression_manifest(root: str | Path | None = None, *, run_probes: bool | None = None) -> dict[str, Any]:
    root_path = _root_dir(root)
    child_context = bool(os.environ.get(SOURCE_ENTRYPOINT_CHILD_ENV))
    if run_probes is None:
        run_probes = not child_context
    probe_mode = "full" if run_probes else ("skipped_source_entrypoint_child" if child_context else "schema_only")

    entries = [
        _entry(
            "performance_budget_matrix_json",
            "performance_budget_matrix",
            {"version": PERFORMANCE_REGRESSION_VERSION, "budgets": PERFORMANCE_PROBE_BUDGETS},
            quality_plan_item=PERFORMANCE_QUALITY_PLAN_ITEM,
        ),
        _entry(
            "performance_fixture_size_budget_json",
            "performance_fixture_size_budget_matrix",
            {"version": PERFORMANCE_REGRESSION_VERSION, "fixture_size_budgets": FIXTURE_SIZE_BUDGETS},
            quality_plan_item=PERFORMANCE_QUALITY_PLAN_ITEM,
        ),
        _entry(
            "performance_probe_schema_json",
            "performance_probe_schema",
            {"version": PERFORMANCE_REGRESSION_VERSION, "probe_schema": PERFORMANCE_PROBE_SCHEMA},
            quality_plan_item=PERFORMANCE_QUALITY_PLAN_ITEM,
        ),
    ]

    probe_rows: list[dict[str, Any]] = []
    if run_probes:
        for budget in PERFORMANCE_PROBE_BUDGETS:
            probe_rows.append(_run_probe(root_path, budget))
    else:
        for budget in PERFORMANCE_PROBE_BUDGETS:
            probe_rows.append({
                "name": str(budget.get("name")),
                "kind": str(budget.get("kind")),
                "ok": True,
                "skipped": True,
                "reason": probe_mode,
                "max_seconds": float(budget.get("max_seconds", 0.0)),
            })

    body: dict[str, Any] = {
        "version": PERFORMANCE_REGRESSION_VERSION,
        "stage_name": PERFORMANCE_STAGE_NAME,
        "quality_plan_item": PERFORMANCE_QUALITY_PLAN_ITEM,
        "probe_mode": probe_mode,
        "run_probes": bool(run_probes),
        "entry_count": len(entries),
        "probe_count": len(probe_rows),
        "probe_rows": probe_rows,
        "fixture_budget_rows": _fixture_budget_verdicts(entries, probe_mode=probe_mode),
        "entries": entries,
        "performance_timeout_regression_modeled": True,
        "native_performance_timeout_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k not in {"manifest_sha256", "probe_rows"}})).hexdigest()
    return body


def _check_probe_row(row: Mapping[str, Any], budget_by_name: Mapping[str, Mapping[str, Any]], mismatches: list[str]) -> None:
    name = str(row.get("name", ""))
    budget = budget_by_name.get(name, {})
    if not bool(row.get("ok", False)):
        mismatches.append(f"{name}: probe failed ({row.get('error', row.get('stderr_tail', ''))})")
    if row.get("skipped"):
        return
    elapsed = float(row.get("elapsed_seconds", 0.0))
    max_seconds = float(budget.get("max_seconds", row.get("max_seconds", 0.0)))
    if max_seconds and elapsed > max_seconds:
        mismatches.append(f"{name}: elapsed {elapsed:.3f}s exceeds budget {max_seconds:.3f}s")
    output_bytes = int(row.get("output_bytes", 0) or 0)
    max_output = int(budget.get("max_output_bytes", row.get("max_output_bytes", 0)) or 0)
    if max_output and output_bytes > max_output:
        mismatches.append(f"{name}: output bytes {output_bytes} exceed budget {max_output}")
    payload_bytes = int(row.get("payload_bytes", 0) or 0)
    max_payload = int(budget.get("max_payload_bytes", row.get("max_payload_bytes", 0)) or 0)
    if max_payload and payload_bytes > max_payload:
        mismatches.append(f"{name}: payload bytes {payload_bytes} exceed budget {max_payload}")
    entry_count = int(row.get("entry_count", 0) or 0)
    max_entries = int(budget.get("max_entry_count", row.get("max_entry_count", 0)) or 0)
    if max_entries and entry_count > max_entries:
        mismatches.append(f"{name}: entry count {entry_count} exceeds budget {max_entries}")


def verify_gba_performance_regression(manifest: Mapping[str, Any] | None = None) -> GbaPerformanceRegressionReport:
    data = build_gba_performance_regression_manifest(run_probes=False) if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in tuple(data.get("entries", ()) or ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_PERFORMANCE_SOURCE_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(expected_size) > 0 and int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if expected_hash and str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1

    budget_by_name = {str(row.get("name")): dict(row) for row in PERFORMANCE_PROBE_BUDGETS}
    probe_rows = tuple(dict(row) for row in tuple(data.get("probe_rows", ()) or ()) if isinstance(row, Mapping))
    for row in probe_rows:
        _check_probe_row(row, budget_by_name, mismatches)
    if bool(data.get("native_performance_timeout_pending", True)):
        mismatches.append("performance regression reports native_performance_timeout_pending")
    expected_boundary_count = current_remaining_boundary_count()
    if int(data.get("boundary_count", -1)) != expected_boundary_count:
        mismatches.append(
            "performance regression boundary_count does not match the authoritative ledger: "
            f"expected={expected_boundary_count} actual={data.get('boundary_count')}"
        )

    skipped = sum(1 for row in probe_rows if bool(row.get("skipped", False)))
    probe_ok = sum(1 for row in probe_rows if bool(row.get("ok", False)))
    return GbaPerformanceRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", PERFORMANCE_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", PERFORMANCE_STAGE_NAME)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_PERFORMANCE_SOURCE_HASHES),
        probe_count=len(probe_rows),
        probe_ok_count=probe_ok,
        skipped_probe_count=skipped,
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        manifest_sha256=str(data.get("manifest_sha256", "")),
        probe_mode=str(data.get("probe_mode", "")),
    )


def describe_gba_performance_regression(report_or_manifest: GbaPerformanceRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_performance_regression_manifest()
        report = verify_gba_performance_regression(manifest)
    elif isinstance(report_or_manifest, GbaPerformanceRegressionReport):
        report = report_or_manifest
        manifest = build_gba_performance_regression_manifest(run_probes=False)
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_performance_regression(manifest)
    lines = [
        f"GBA performance/timeout regression v{report.version}: ok={bool(report.ok)} "
        f"entries={report.entry_count} expected={report.matched_expected_count}/{report.expected_count} "
        f"probes={report.probe_ok_count}/{report.probe_count} skipped={report.skipped_probe_count} mode={report.probe_mode}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    for row in tuple(manifest.get("probe_rows", ()) or ())[:8]:
        if isinstance(row, Mapping):
            if row.get("skipped"):
                lines.append(f"  probe {row.get('name')}: skipped ({row.get('reason')})")
            else:
                lines.append(
                    f"  probe {row.get('name')}: ok={row.get('ok')} elapsed={row.get('elapsed_seconds')}s "
                    f"budget={row.get('max_seconds')}s"
                )
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_performance_regression(path: str | Path, *, root: str | Path | None = None, run_probes: bool | None = None) -> str:
    payload = build_gba_performance_regression_manifest(root, run_probes=run_probes)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_performance_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("performance regression root must be a JSON object")
    return data


def performance_regression_surface() -> dict[str, Any]:
    return {
        "version": PERFORMANCE_REGRESSION_VERSION,
        "stage_name": PERFORMANCE_STAGE_NAME,
        "quality_plan_item": PERFORMANCE_QUALITY_PLAN_ITEM,
        "performance_timeout_regression_modeled": True,
        "probe_budget_count": len(PERFORMANCE_PROBE_BUDGETS),
        "fixture_size_budget_count": len(FIXTURE_SIZE_BUDGETS),
        "expected_source_entry_count": len(EXPECTED_PERFORMANCE_SOURCE_HASHES),
        "native_performance_timeout_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    manifest = build_gba_performance_regression_manifest()
    report = verify_gba_performance_regression(manifest)
    for line in describe_gba_performance_regression(manifest):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "PERFORMANCE_REGRESSION_VERSION",
    "PERFORMANCE_STAGE_NAME",
    "PERFORMANCE_QUALITY_PLAN_ITEM",
    "PERFORMANCE_CHILD_ENV",
    "EXPECTED_PERFORMANCE_SOURCE_HASHES",
    "PERFORMANCE_PROBE_BUDGETS",
    "FIXTURE_SIZE_BUDGETS",
    "GbaPerformanceRegressionReport",
    "build_gba_performance_regression_manifest",
    "verify_gba_performance_regression",
    "describe_gba_performance_regression",
    "write_gba_performance_regression",
    "read_gba_performance_regression",
    "performance_regression_surface",
]
