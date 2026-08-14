"""Q05 RNG expected-call fixture regression for post-boundary validation.

This quality gate turns the A09 RNG-call alignment adapter into checked-in
expected-call fixtures.  It is intentionally emulator-trace shaped: fixtures are
JSON documents that can be compared against emulator-exported ``rand`` /
``randint`` / ``prob`` call streams, while still being source-only friendly when
no ROM or emulator dump is present.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # package layout
    from . import gba_rng_trace as _rng_trace
    from . import gba_trace_fixtures as _trace_fixtures
    from . import gba_playthrough_regression as _playthrough_regression
    from . import gba_turn_regression as _turn_regression
except Exception:  # standalone uploaded-file layout
    import gba_rng_trace as _rng_trace  # type: ignore
    import gba_trace_fixtures as _trace_fixtures  # type: ignore
    import gba_playthrough_regression as _playthrough_regression  # type: ignore
    import gba_turn_regression as _turn_regression  # type: ignore

RNG_FIXTURE_REGRESSION_VERSION = 1
RNG_FIXTURE_STAGE_NAME = "post_boundary_emulator_rng_expected_call_fixtures_v1"
RNG_FIXTURE_QUALITY_PLAN_ITEM = "Q05"

# Filled from the deterministic v95 run.  Source hashes are checked even when
# the GBA ROM is unavailable; ROM-backed turn fixtures are checked only when the
# ROM-backed all-scenario turn smoke is available.
EXPECTED_RNG_FIXTURE_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "rng_expected_fixture_schema_matrix_json": (1163, "b9e5f69aaf36734eaee6396c6730935ce759213e6598daf1ecbed0fa473993d1"),
    "rng_expected_key_path_module_manifest_json": (601, "26aa763e1e6dfc1332bc895a73efb678b450225f6fbcbf8ffd92f097e11f4638"),
    "rng_expected_cli_playthrough_fixture_json": (1187, "e398286b29585df4d6f233a0bee94f42f00b820a3486ca514b0dd334a7e7c165"),
}
EXPECTED_RNG_FIXTURE_ROM_HASHES: dict[str, tuple[int, str]] = {
    "rng_expected_turn_first128_fixture_json": (8981, "e94611206b556f97f263559c654e132c774f59be2f6482393d5eba1823fda02f"),
    "rng_expected_turn_last32_fixture_json": (3098, "23d033624233bf82d1c1584e0e21a580c7458f9bec94929e8a80c9e6649b6458"),
    "rng_expected_turn_stride257_sample_fixture_json": (41549, "52780b2f2044d98f52f9354316b022ad4d5756c08248a68f6994dba1ba08c24d"),
}


@dataclass(frozen=True)
class GbaRngFixtureRegressionReport:
    ok: bool
    version: int
    stage_name: str
    available: bool
    rom_available: bool
    fixture_count: int
    source_fixture_count: int
    rom_fixture_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    total_expected_call_count: int = 0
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
    raw = payload if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    raw_b = bytes(raw)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw_b),
        "sha256_hex": sha256(raw_b).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _fixture_from_calls(calls: Any, *, label: str, metadata: Mapping[str, Any] | None = None) -> dict[str, Any]:
    fixture = _trace_fixtures.build_rng_trace_fixture(calls, label=label, metadata=metadata or {})
    compare = _trace_fixtures.compare_rng_trace_to_fixture(calls, fixture, compare_values=True, compare_sources=False)
    if not bool(compare.get("ok", False)):
        raise AssertionError(f"self-compare failed for {label}: {compare.get('mismatches')}")
    replay = _trace_fixtures.replay_rng_expected_calls(
        _FixtureValueRng(_trace_fixtures.normalize_rng_fixture_calls(fixture)),
        fixture,
        strict=True,
        label=f"{label}.replay",
    )
    if int(replay.get("mismatch_count", 0)) != 0:
        raise AssertionError(f"replay failed for {label}: {replay.get('mismatches')}")
    fixture["self_compare"] = compare
    fixture["strict_replay"] = {k: v for k, v in replay.items() if k not in ("calls",)}
    return fixture


class _FixtureValueRng:
    """RNG stub that returns the next expected fixture value for strict replay."""

    def __init__(self, calls: Sequence[Mapping[str, Any]]) -> None:
        self.calls = [dict(c) for c in calls]
        self.index = 0
        self.seed = 0x51505235  # 'QPR5'

    def _next(self, kind: str, args: Sequence[int]) -> Any:
        if self.index >= len(self.calls):
            raise AssertionError("fixture replay exhausted")
        item = self.calls[self.index]
        self.index += 1
        if str(item.get("kind")) != str(kind):
            raise AssertionError(f"fixture replay kind mismatch: expected {item.get('kind')} got {kind}")
        if tuple(int(v) for v in item.get("args", ())) != tuple(int(v) for v in args):
            raise AssertionError(f"fixture replay args mismatch: expected {item.get('args')} got {tuple(args)}")
        return item.get("value")

    def rand(self, n: int) -> int:
        return int(self._next("rand", (int(n),)))

    def randint(self, a: int, b: int) -> int:
        return int(self._next("randint", (int(a), int(b))))

    def prob(self, pct: int) -> bool:
        return bool(self._next("prob", (int(pct),)))

    def get_seed32(self) -> int:
        return self.seed & 0xFFFFFFFF

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


def _schema_matrix_fixture() -> dict[str, Any]:
    calls = (
        {"index": 0, "kind": "rand", "args": (16,), "value": 3, "source": "emulator.schema.rand"},
        {"index": 1, "kind": "randint", "args": (2, 8), "value": 7, "source": "emulator.schema.randint"},
        {"index": 2, "kind": "prob", "args": (40,), "value": False, "source": "emulator.schema.prob"},
    )
    return _fixture_from_calls(
        calls,
        label="emulator_rng_fixture_schema_matrix",
        metadata={
            "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
            "format": "rand/randint/prob expected-call sequence",
            "requires_values": True,
            "source_labels_supported": True,
        },
    )


def _key_path_manifest() -> dict[str, Any]:
    modules = tuple(_rng_trace.gba_rng_key_path_modules())
    return {
        "schema_version": RNG_FIXTURE_REGRESSION_VERSION,
        "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
        "key_path_module_count": len(modules),
        "key_path_modules": modules,
        "fixture_labels": (
            "cli_playthrough_rng_expected_calls",
            "all_scenario_turn_rng_first128_expected_calls",
            "all_scenario_turn_rng_last32_expected_calls",
            "all_scenario_turn_rng_stride257_sample_expected_calls",
        ),
        "rng_call_sequence_alignment_modeled": True,
        "native_rng_call_sequence_pending": False,
        "emulator_trace_import_ready": True,
    }


def _playthrough_rng_fixture(root: Path) -> dict[str, Any]:
    manifest = _playthrough_regression.build_gba_playthrough_regression_manifest(root)
    calls = tuple(dict(c) for c in dict(manifest.get("state_summary", {}) or {}).get("rng_calls", ()) if isinstance(c, Mapping))
    if not calls:
        raise AssertionError("playthrough manifest did not expose RNG calls")
    return _fixture_from_calls(
        calls,
        label="cli_playthrough_rng_expected_calls",
        metadata={
            "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
            "source_manifest_sha256": str(manifest.get("manifest_sha256", "")),
            "command_count": int(manifest.get("command_count", 0)),
            "origin": "deterministic_python_key_path_trace",
            "emulator_trace_replaceable": True,
        },
    )


def _turn_rng_fixtures(root: Path, *, include_rom: bool = True) -> tuple[dict[str, Any], ...]:
    manifest = _turn_regression.build_gba_turn_regression_manifest(root, include_rom=include_rom)
    if not bool(manifest.get("rom_available", False)):
        return ()
    summary = dict(manifest.get("rng_summary", {}) or {})
    if not summary:
        # v94 exposed only a hash entry.  v95 exposes the fixture summary; keep
        # this fallback for older bundles that run the new module against v94.
        return ()
    first128 = tuple(dict(c) for c in summary.get("first_128", ()) if isinstance(c, Mapping))
    last32 = tuple(dict(c) for c in summary.get("last_32", ()) if isinstance(c, Mapping))
    stride = tuple(dict(c) for c in summary.get("stride_257", ()) if isinstance(c, Mapping))
    out: list[dict[str, Any]] = []
    if first128:
        out.append(_fixture_from_calls(
            first128,
            label="all_scenario_turn_rng_first128_expected_calls",
            metadata={
                "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
                "source_manifest_sha256": str(manifest.get("manifest_sha256", "")),
                "total_rng_call_count": int(summary.get("call_count", manifest.get("rng_call_count", 0))),
                "segment": "first_128",
                "origin": "rom_backed_all_scenario_turn_trace",
            },
        ))
    if last32:
        out.append(_fixture_from_calls(
            last32,
            label="all_scenario_turn_rng_last32_expected_calls",
            metadata={
                "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
                "source_manifest_sha256": str(manifest.get("manifest_sha256", "")),
                "total_rng_call_count": int(summary.get("call_count", manifest.get("rng_call_count", 0))),
                "segment": "last_32",
                "origin": "rom_backed_all_scenario_turn_trace",
            },
        ))
    if stride:
        # This is a sampled ledger, not a contiguous replay sequence.  The calls
        # remain normalized so emulator traces can verify each sampled operation,
        # but replay is not used for this entry.
        fixture = _trace_fixtures.build_rng_trace_fixture(
            stride,
            label="all_scenario_turn_rng_stride257_sample_expected_calls",
            metadata={
                "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
                "source_manifest_sha256": str(manifest.get("manifest_sha256", "")),
                "total_rng_call_count": int(summary.get("call_count", manifest.get("rng_call_count", 0))),
                "segment": "stride_257_sample",
                "origin": "rom_backed_all_scenario_turn_trace",
                "contiguous_sequence": False,
            },
        )
        fixture["self_compare"] = _trace_fixtures.compare_rng_trace_to_fixture(stride, fixture, compare_values=True, compare_sources=False)
        out.append(fixture)
    return tuple(out)


def build_gba_rng_fixture_regression_manifest(root: str | Path | None = None, *, include_rom: bool = True) -> dict[str, Any]:
    root_path = _root_dir(root)
    fixtures: list[tuple[str, str, dict[str, Any], bool]] = []
    fixtures.append(("rng_expected_fixture_schema_matrix_json", "rng_expected_call_fixture", _schema_matrix_fixture(), False))
    fixtures.append(("rng_expected_key_path_module_manifest_json", "rng_key_path_manifest", _key_path_manifest(), False))
    fixtures.append(("rng_expected_cli_playthrough_fixture_json", "rng_expected_call_fixture", _playthrough_rng_fixture(root_path), False))
    for idx, fixture in enumerate(_turn_rng_fixtures(root_path, include_rom=include_rom)):
        label = str(fixture.get("label", f"turn_rng_fixture_{idx}"))
        name = {
            "all_scenario_turn_rng_first128_expected_calls": "rng_expected_turn_first128_fixture_json",
            "all_scenario_turn_rng_last32_expected_calls": "rng_expected_turn_last32_fixture_json",
            "all_scenario_turn_rng_stride257_sample_expected_calls": "rng_expected_turn_stride257_sample_fixture_json",
        }.get(label, f"rng_expected_turn_fixture_{idx:02d}_json")
        fixtures.append((name, "rng_expected_call_fixture", fixture, True))

    entries: list[dict[str, Any]] = []
    total_calls = 0
    for name, kind, fixture, rom_backed in fixtures:
        if kind == "rng_expected_call_fixture":
            total_calls += len(_trace_fixtures.normalize_rng_fixture_calls(fixture))
        entries.append(_entry(name, kind, fixture, rom_backed=bool(rom_backed), label=str(fixture.get("label", name))))

    body: dict[str, Any] = {
        "version": RNG_FIXTURE_REGRESSION_VERSION,
        "stage_name": RNG_FIXTURE_STAGE_NAME,
        "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
        "available": True,
        "rom_available": any(bool(e.get("metadata", {}).get("rom_backed", False)) for e in entries),
        "fixture_count": len(fixtures),
        "source_fixture_count": sum(1 for _n, _k, _f, rom_backed in fixtures if not rom_backed),
        "rom_fixture_count": sum(1 for _n, _k, _f, rom_backed in fixtures if rom_backed),
        "total_expected_call_count": total_calls,
        "entries": tuple(entries),
        "fixtures": tuple({"name": n, "kind": k, "rom_backed": rb, "fixture": f} for n, k, f, rb in fixtures),
        "emulator_trace_import_ready": True,
        "native_rng_call_sequence_pending": False,
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


def verify_gba_rng_fixture_regression(manifest: Mapping[str, Any] | None = None) -> GbaRngFixtureRegressionReport:
    data = build_gba_rng_fixture_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    expected = dict(EXPECTED_RNG_FIXTURE_SOURCE_HASHES)
    if int(data.get("rom_fixture_count", 0)) > 0:
        expected.update(EXPECTED_RNG_FIXTURE_ROM_HASHES)
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in expected.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing RNG fixture entry")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
            continue
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            continue
        matched += 1
    if int(data.get("fixture_count", 0)) < 3:
        mismatches.append("fixture_count below source baseline")
    if int(data.get("total_expected_call_count", 0)) <= 0:
        mismatches.append("no RNG expected calls recorded")
    return GbaRngFixtureRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", RNG_FIXTURE_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", RNG_FIXTURE_STAGE_NAME)),
        available=bool(data.get("available", False)),
        rom_available=bool(data.get("rom_available", False)),
        fixture_count=int(data.get("fixture_count", 0)),
        source_fixture_count=int(data.get("source_fixture_count", 0)),
        rom_fixture_count=int(data.get("rom_fixture_count", 0)),
        matched_expected_count=matched,
        expected_count=len(expected),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        total_expected_call_count=int(data.get("total_expected_call_count", 0)),
        manifest_sha256=str(data.get("manifest_sha256", "")),
        skipped_reason=str(data.get("skipped_reason", "")),
    )


def describe_gba_rng_fixture_regression(report_or_manifest: GbaRngFixtureRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_rng_fixture_regression_manifest()
        report = verify_gba_rng_fixture_regression(manifest)
    elif isinstance(report_or_manifest, GbaRngFixtureRegressionReport):
        report = report_or_manifest
    else:
        report = verify_gba_rng_fixture_regression(report_or_manifest)
    return [
        f"GBA RNG expected-call fixture regression v{report.version}: ok={report.ok} "
        f"fixtures={report.fixture_count} expected={report.matched_expected_count}/{report.expected_count} "
        f"calls={report.total_expected_call_count} rom_backed={report.rom_fixture_count}",
        f"manifest_sha256={report.manifest_sha256}",
    ]


def rng_fixture_regression_surface() -> dict[str, Any]:
    return {
        "quality_plan_item": RNG_FIXTURE_QUALITY_PLAN_ITEM,
        "emulator_rng_expected_call_fixtures_modeled": True,
        "rng_call_sequence_alignment_modeled": True,
        "native_rng_call_sequence_pending": False,
        "boundary_count": current_remaining_boundary_count(),
        "source_expected_entry_count": len(EXPECTED_RNG_FIXTURE_SOURCE_HASHES),
        "rom_expected_entry_count": len(EXPECTED_RNG_FIXTURE_ROM_HASHES),
    }


def write_gba_rng_fixture_regression(path: str | Path, manifest: Mapping[str, Any] | None = None) -> str:
    data = build_gba_rng_fixture_regression_manifest() if manifest is None else dict(manifest)
    out = Path(path)
    out.write_text(json.dumps(_json_safe(data), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(out)


def read_gba_rng_fixture_regression(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    manifest = build_gba_rng_fixture_regression_manifest()
    report = verify_gba_rng_fixture_regression(manifest)
    for line in describe_gba_rng_fixture_regression(report):
        print(line)
    if report.mismatches:
        for item in report.mismatches[:12]:
            print(f"- {item}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "RNG_FIXTURE_REGRESSION_VERSION",
    "RNG_FIXTURE_STAGE_NAME",
    "RNG_FIXTURE_QUALITY_PLAN_ITEM",
    "EXPECTED_RNG_FIXTURE_SOURCE_HASHES",
    "EXPECTED_RNG_FIXTURE_ROM_HASHES",
    "GbaRngFixtureRegressionReport",
    "build_gba_rng_fixture_regression_manifest",
    "verify_gba_rng_fixture_regression",
    "describe_gba_rng_fixture_regression",
    "write_gba_rng_fixture_regression",
    "read_gba_rng_fixture_regression",
    "rng_fixture_regression_surface",
]
