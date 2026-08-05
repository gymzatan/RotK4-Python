"""Post-boundary emulator trace fixture harness for GBA Sangokushi IV.

The v63 boundary inventory is closed.  This module supports the next phase:
turning emulator evidence into repeatable fixtures instead of adding new
blocking gameplay surfaces.

Fixture families:

- RNG call-sequence fixtures for A09.  They compare or replay native/Python
  ``rand`` / ``randint`` / ``prob`` calls with argument, value and optional
  source-label checks.
- staged snapshot fixtures for B12.  They run hydrate -> repack -> full-section
  diff loops against raw staged payloads or WRAM dumps.

The API intentionally accepts plain dictionaries and JSON-safe byte markers so
external tracer scripts can generate fixtures without importing this package.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import base64
import json

try:  # package layout
    from .gba_rng_trace import RomRngCall, RomRngSequenceMismatch, RomRngCallSequenceAligner
    from . import gba_snapshot as _snapshot
except Exception:  # standalone uploaded-file layout
    from gba_rng_trace import RomRngCall, RomRngSequenceMismatch, RomRngCallSequenceAligner  # type: ignore
    import gba_snapshot as _snapshot  # type: ignore

TRACE_FIXTURE_SCHEMA_VERSION = 1
TRACE_FIXTURE_KIND_RNG = "rng_sequence"
TRACE_FIXTURE_KIND_SNAPSHOT = "snapshot_payload"
TRACE_FIXTURE_KIND_SNAPSHOT_WRAM = "snapshot_wram"


@dataclass(frozen=True)
class GbaTraceFixtureSummary:
    kind: str
    ok: bool
    mismatch_count: int = 0
    call_count: int = 0
    section_count: int = 0
    label: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaTraceFixtureReport:
    kind: str
    name: str
    ok: bool
    details: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": str(self.kind),
            "name": str(self.name),
            "ok": bool(self.ok),
            "details": _json_safe(self.details),
        }


# ---------------------------------------------------------------------------
# JSON and byte helpers
# ---------------------------------------------------------------------------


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


def dumps_trace_fixture(fixture: Mapping[str, Any]) -> str:
    return json.dumps(_json_safe(dict(fixture)), ensure_ascii=False, indent=2, sort_keys=True)


def loads_trace_fixture(text: str | bytes | bytearray) -> dict[str, Any]:
    raw = text.decode("utf-8") if isinstance(text, (bytes, bytearray)) else str(text)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("trace fixture root must be a JSON object")
    return data


def load_trace_fixture_json(path: str | Path) -> dict[str, Any]:
    return loads_trace_fixture(Path(path).read_text(encoding="utf-8"))


def write_trace_fixture_json(path: str | Path, payload: Mapping[str, Any]) -> str:
    return write_trace_fixture(path, payload)


def write_trace_fixture(path: str | Path, fixture: Mapping[str, Any]) -> str:
    Path(path).write_text(dumps_trace_fixture(fixture), encoding="utf-8")
    return str(path)


def read_trace_fixture(path: str | Path) -> dict[str, Any]:
    return load_trace_fixture_json(path)


def _stable_json_text(payload: Mapping[str, Any]) -> str:
    return json.dumps(_json_safe(dict(payload)), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _with_sha256(payload: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(payload)
    out.pop("sha256", None)
    out["sha256"] = sha256(_stable_json_text(out).encode("utf-8")).hexdigest()
    return out


def _decode_fixture_bytes(value: Any, *, base_dir: str | Path | None = None) -> bytes:
    if value is None:
        return b""
    if isinstance(value, bytes):
        return bytes(value)
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, memoryview):
        return value.tobytes()
    if isinstance(value, Mapping):
        if "__bytes__" in value:
            return bytes.fromhex(str(value["__bytes__"]))
        if "hex" in value:
            return bytes.fromhex("".join(str(value["hex"]).split()))
        if "base64" in value:
            return base64.b64decode(str(value["base64"]))
        if "path" in value:
            path = Path(str(value["path"]))
            if not path.is_absolute() and base_dir is not None:
                path = Path(base_dir) / path
            return path.read_bytes()
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return b""
        candidate = Path(s)
        if candidate.suffix:
            path = candidate if candidate.is_absolute() else (Path(base_dir) / candidate if base_dir is not None else candidate)
            if path.is_file():
                return path.read_bytes()
        try:
            return bytes.fromhex("".join(s.split()))
        except ValueError:
            return base64.b64decode(s)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return bytes(int(v) & 0xFF for v in value)
    raise TypeError(f"cannot decode fixture bytes from {type(value).__name__}")


# ---------------------------------------------------------------------------
# RNG call-sequence fixtures
# ---------------------------------------------------------------------------


def _coerce_bool_or_int(value: Any) -> int | bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, str):
        lower = value.strip().lower()
        if lower in ("true", "yes", "y"):
            return True
        if lower in ("false", "no", "n"):
            return False
        if lower == "":
            return None
        return int(value, 0)
    return int(value)


def normalize_rng_fixture_calls(fixture: Mapping[str, Any] | Sequence[Any] | RomRngCallSequenceAligner) -> tuple[dict[str, Any], ...]:
    """Return canonical RNG-call dictionaries from dict/list/proxy inputs."""
    if isinstance(fixture, RomRngCallSequenceAligner):
        calls: Any = tuple(call.as_dict() for call in fixture.calls)
    elif isinstance(fixture, Mapping):
        calls = fixture.get("calls", fixture.get("expected_calls", fixture.get("actual_calls", ())))
    else:
        calls = fixture
    out: list[dict[str, Any]] = []
    for idx, entry in enumerate(list(calls or ())):
        if isinstance(entry, RomRngCall):
            item = entry.as_dict()
        elif isinstance(entry, Mapping):
            item = dict(entry)
        elif isinstance(entry, (tuple, list)):
            if not entry:
                item = {}
            else:
                kind = str(entry[0])
                if len(entry) >= 2 and isinstance(entry[1], (tuple, list)):
                    args = tuple(int(v) for v in entry[1])
                    value = entry[2] if len(entry) >= 3 else None
                    source = entry[3] if len(entry) >= 4 else ""
                elif kind == "randint" and len(entry) >= 3:
                    args = (int(entry[1]), int(entry[2]))
                    value = entry[3] if len(entry) >= 4 else None
                    source = entry[4] if len(entry) >= 5 else ""
                else:
                    args = (int(entry[1]),) if len(entry) >= 2 else ()
                    value = entry[2] if len(entry) >= 3 else None
                    source = entry[3] if len(entry) >= 4 else ""
                item = {"kind": kind, "args": args, "value": value, "source": source}
        else:
            raise TypeError(f"unsupported RNG fixture entry at index {idx}: {entry!r}")
        out.append({
            "index": int(item.get("index", idx)),
            "kind": str(item.get("kind", item.get("op", ""))),
            "args": tuple(int(v) for v in item.get("args", ())),
            "value": _coerce_bool_or_int(item.get("value", None)),
            "source": str(item.get("source", "")),
        })
    return tuple(out)


def compare_rng_call_traces(
    expected: Mapping[str, Any] | Sequence[Any] | RomRngCallSequenceAligner,
    actual: Mapping[str, Any] | Sequence[Any] | RomRngCallSequenceAligner,
    *,
    require_values: bool = True,
    require_sources: bool = False,
) -> dict[str, Any]:
    exp = normalize_rng_fixture_calls(expected)
    act = normalize_rng_fixture_calls(actual)
    mismatches: list[RomRngSequenceMismatch] = []
    for idx in range(max(len(exp), len(act))):
        e = exp[idx] if idx < len(exp) else None
        a = act[idx] if idx < len(act) else None
        if e is None:
            mismatches.append(RomRngSequenceMismatch(idx, "<end>", str(a["kind"]), (), tuple(a["args"]), None, a.get("value"), "", str(a.get("source", ""))))
            continue
        if a is None:
            mismatches.append(RomRngSequenceMismatch(idx, str(e["kind"]), "<missing>", tuple(e["args"]), (), e.get("value"), None, str(e.get("source", "")), ""))
            continue
        bad = str(e["kind"]) != str(a["kind"]) or tuple(e["args"]) != tuple(a["args"])
        if require_values and e.get("value") is not None and e.get("value") != a.get("value"):
            bad = True
        if require_sources and e.get("source") and e.get("source") != a.get("source"):
            bad = True
        if bad:
            mismatches.append(RomRngSequenceMismatch(
                idx, str(e["kind"]), str(a["kind"]), tuple(e["args"]), tuple(a["args"]),
                e.get("value"), a.get("value"), str(e.get("source", "")), str(a.get("source", "")),
            ))
    return {
        "kind": TRACE_FIXTURE_KIND_RNG,
        "ok": not mismatches,
        "expected_count": len(exp),
        "actual_count": len(act),
        "mismatch_count": len(mismatches),
        "mismatches": tuple(m.describe() for m in mismatches),
        "rng_call_sequence_alignment_modeled": True,
        "native_rng_call_sequence_pending": False,
    }


def replay_rng_expected_calls(
    rng_like: Any,
    fixture: Mapping[str, Any] | Sequence[Any] | RomRngCallSequenceAligner,
    *,
    strict: bool = False,
    label: str = "",
) -> dict[str, Any]:
    calls = normalize_rng_fixture_calls(fixture)
    proxy = RomRngCallSequenceAligner(rng_like, calls, strict=strict, label=label)
    for item in calls:
        kind = str(item["kind"])
        args = tuple(int(v) for v in item["args"])
        source = str(item.get("source", ""))
        if kind == "rand":
            proxy.rand(args[0], source=source)
        elif kind == "randint":
            proxy.randint(args[0], args[1], source=source)
        elif kind == "prob":
            proxy.prob(args[0], source=source)
        else:
            raise ValueError(f"unsupported RNG fixture call kind: {kind}")
    return proxy.surface()


def build_rng_trace_fixture(
    calls: Mapping[str, Any] | Sequence[Any] | RomRngCallSequenceAligner,
    *,
    label: str = "",
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    fixture = {
        "schema_version": TRACE_FIXTURE_SCHEMA_VERSION,
        "kind": TRACE_FIXTURE_KIND_RNG,
        "label": str(label),
        "metadata": dict(metadata or {}),
        "calls": tuple(normalize_rng_fixture_calls(calls)),
    }
    return _with_sha256(fixture)


def rng_calls_from_fixture(fixture: Mapping[str, Any] | Sequence[Any]) -> tuple[RomRngCall, ...]:
    out: list[RomRngCall] = []
    for idx, item in enumerate(normalize_rng_fixture_calls(fixture)):
        out.append(RomRngCall(
            int(item.get("index", idx)),
            str(item.get("kind", "")),
            tuple(int(v) for v in item.get("args", ())),
            item.get("value"),
            str(item.get("source", "")),
        ))
    return tuple(out)


def compare_rng_trace_to_fixture(
    actual_trace: RomRngCallSequenceAligner | Sequence[Any] | Mapping[str, Any],
    fixture: Mapping[str, Any] | Sequence[Any],
    *,
    compare_values: bool = True,
    compare_sources: bool = False,
) -> dict[str, Any]:
    expected = fixture.get("calls", fixture.get("expected", ())) if isinstance(fixture, Mapping) else fixture
    actual = actual_trace.calls if isinstance(actual_trace, RomRngCallSequenceAligner) else actual_trace
    return compare_rng_call_traces(expected, actual, require_values=compare_values, require_sources=compare_sources)


# ---------------------------------------------------------------------------
# Snapshot fixtures
# ---------------------------------------------------------------------------


def _default_snapshot_state() -> Any:
    try:
        from . import structures  # type: ignore
    except Exception:
        import structures  # type: ignore
    return structures.GameState(
        cities=[structures.City(id=i) for i in range(43)],
        forces=[structures.Force(id=i) for i in range(25)],
        officers=[structures.Officer(id=i) for i in range(1, 401)],
    )


def run_snapshot_payload_fixture(
    state: Any,
    payload: bytes | bytearray | memoryview,
    *,
    hydrate_first: bool = True,
    limit: int | None = 20,
) -> dict[str, Any]:
    report = _snapshot.close_gba_main_snapshot_full_diff_loop(state, bytes(payload), hydrate_first=hydrate_first, limit=limit)
    report["kind"] = TRACE_FIXTURE_KIND_SNAPSHOT
    report["schema_version"] = TRACE_FIXTURE_SCHEMA_VERSION
    return report


def run_snapshot_wram_fixture(
    state: Any,
    wram: bytes | bytearray | memoryview,
    *,
    wram_base: int = 0x02000000,
    base_payload: bytes | bytearray | memoryview | None = None,
    limit: int | None = 20,
) -> dict[str, Any]:
    report = _snapshot.close_gba_main_snapshot_full_diff_loop_from_wram(
        state, bytes(wram), wram_base=wram_base, base_payload=base_payload, limit=limit,
    )
    report["kind"] = TRACE_FIXTURE_KIND_SNAPSHOT_WRAM
    report["schema_version"] = TRACE_FIXTURE_SCHEMA_VERSION
    return report


def summarize_snapshot_fixture_report(report: Mapping[str, Any]) -> dict[str, Any]:
    sections = report.get("section_summary", {}) or {}
    if isinstance(sections, Mapping):
        section_count = len(sections)
        mismatching_sections = tuple(str(name) for name, row in sections.items() if isinstance(row, Mapping) and int(row.get("mismatch_count", 0)) != 0)
    else:
        section_count = 0
        mismatching_sections = ()
    return {
        "kind": str(report.get("kind", TRACE_FIXTURE_KIND_SNAPSHOT)),
        "ok": bool(report.get("ok", report.get("byte_exact", False))),
        "byte_exact": bool(report.get("byte_exact", False)),
        "mismatch_count": int(report.get("mismatch_count", 0)),
        "payload_size": int(report.get("payload_size", 0)),
        "section_count": section_count,
        "mismatching_sections": mismatching_sections,
        "full_wram_staged_snapshot_diff_closed": bool(report.get("full_wram_staged_snapshot_diff_closed", False)),
        "native_full_snapshot_diff_pending": bool(report.get("native_full_snapshot_diff_pending", True)),
    }


def build_snapshot_fixture_report(
    report: Mapping[str, Any],
    *,
    label: str = "",
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": TRACE_FIXTURE_SCHEMA_VERSION,
        "kind": TRACE_FIXTURE_KIND_SNAPSHOT,
        "label": str(label),
        "metadata": dict(metadata or {}),
        "summary": summarize_snapshot_fixture_report(report),
        "report": dict(report),
    }


def build_snapshot_diff_fixture(
    state: Any,
    payload: bytes | bytearray | memoryview,
    *,
    label: str = "",
    metadata: Mapping[str, Any] | None = None,
    include_payload: bool = False,
    limit: int | None = 20,
) -> dict[str, Any]:
    raw = bytes(payload)
    report = run_snapshot_payload_fixture(state, raw, hydrate_first=True, limit=limit)
    fixture = {
        "schema_version": TRACE_FIXTURE_SCHEMA_VERSION,
        "kind": "snapshot_payload",
        "label": str(label),
        "metadata": dict(metadata or {}),
        "payload_size": len(raw),
        "payload_sha256": sha256(raw).hexdigest(),
        "section_count": len(_snapshot.GBA_MAIN_SNAPSHOT_SECTIONS),
        "summary": summarize_snapshot_fixture_report(report),
    }
    if include_payload:
        fixture["payload"] = {"__bytes__": raw.hex()}
    return _with_sha256(fixture)


def verify_snapshot_diff_fixture(state: Any, fixture: Mapping[str, Any], *, limit: int | None = 20) -> dict[str, Any]:
    payload = _decode_fixture_bytes(fixture.get("payload"))
    if not payload:
        return {"ok": False, "error": "snapshot fixture has no payload", "full_wram_staged_snapshot_diff_closed": False}
    digest = sha256(payload).hexdigest()
    if fixture.get("payload_sha256") and str(fixture.get("payload_sha256")) != digest:
        return {"ok": False, "error": "payload_sha256 mismatch", "full_wram_staged_snapshot_diff_closed": False}
    report = run_snapshot_payload_fixture(state, payload, hydrate_first=True, limit=limit)
    summary = summarize_snapshot_fixture_report(report)
    out = dict(summary)
    out["report"] = report
    return out


# ---------------------------------------------------------------------------
# Unified fixture runner / public surface
# ---------------------------------------------------------------------------


def run_gba_trace_fixture(fixture: Any, *, base_dir: str | Path | None = None) -> GbaTraceFixtureReport | dict[str, Any]:
    if isinstance(fixture, (str, Path)):
        path = Path(fixture)
        obj = read_trace_fixture(path if path.is_absolute() else (Path(base_dir) / path if base_dir else path))
    else:
        obj = fixture
    if isinstance(obj, Mapping) and "fixtures" in obj:
        return run_gba_trace_fixtures(list(obj.get("fixtures") or ()), base_dir=base_dir)
    if not isinstance(obj, Mapping):
        raise ValueError("trace fixture must be a mapping, path, or bundle")
    kind = str(obj.get("kind", obj.get("type", "")))
    name = str(obj.get("name", obj.get("label", kind or "fixture")))
    if kind in (TRACE_FIXTURE_KIND_RNG, "rng-call-sequence"):
        expected = obj.get("expected", obj.get("expected_calls", obj.get("calls", ())))
        actual = obj.get("actual", obj.get("actual_calls", obj.get("calls", ())))
        details = compare_rng_call_traces(expected, actual, require_values=bool(obj.get("require_values", True)), require_sources=bool(obj.get("require_sources", False)))
        return GbaTraceFixtureReport(kind=TRACE_FIXTURE_KIND_RNG, name=name, ok=bool(details.get("ok")), details=details)
    if kind in ("snapshot_payload", TRACE_FIXTURE_KIND_SNAPSHOT, "gba-main-snapshot-diff"):
        payload = _decode_fixture_bytes(obj.get("payload", obj.get("payload_hex", b"")), base_dir=base_dir)
        state = obj.get("state") or _default_snapshot_state()
        details = run_snapshot_payload_fixture(state, payload, hydrate_first=bool(obj.get("hydrate_first", True)), limit=int(obj.get("limit", 20)))
        return GbaTraceFixtureReport(kind=TRACE_FIXTURE_KIND_SNAPSHOT, name=name, ok=bool(details.get("ok")), details=summarize_snapshot_fixture_report(details))
    if kind in ("snapshot_wram", TRACE_FIXTURE_KIND_SNAPSHOT_WRAM, "gba-main-snapshot-wram-diff"):
        wram = _decode_fixture_bytes(obj.get("wram", obj.get("wram_hex", b"")), base_dir=base_dir)
        base_payload_value = obj.get("base_payload", obj.get("base_payload_hex", None))
        base_payload = _decode_fixture_bytes(base_payload_value, base_dir=base_dir) if base_payload_value is not None else None
        state = obj.get("state") or _default_snapshot_state()
        details = run_snapshot_wram_fixture(state, wram, wram_base=int(obj.get("wram_base", 0x02000000)), base_payload=base_payload, limit=int(obj.get("limit", 20)))
        return GbaTraceFixtureReport(kind=TRACE_FIXTURE_KIND_SNAPSHOT_WRAM, name=name, ok=bool(details.get("ok")), details=summarize_snapshot_fixture_report(details))
    return GbaTraceFixtureReport(kind=kind or "unknown", name=name, ok=False, details={"error": f"unsupported fixture kind: {kind}"})


def run_gba_trace_fixtures(fixtures: Sequence[Any], *, base_dir: str | Path | None = None) -> dict[str, Any]:
    reports: list[dict[str, Any]] = []
    for item in list(fixtures or ()):  # dicts or file paths
        report = run_gba_trace_fixture(item, base_dir=base_dir)
        if isinstance(report, Mapping) and "reports" in report:
            reports.extend(dict(r) for r in report.get("reports", ()))
        else:
            reports.append(report.as_dict() if hasattr(report, "as_dict") else dict(report))
    return {
        "schema_version": TRACE_FIXTURE_SCHEMA_VERSION,
        "kind": "gba_trace_fixture_bundle",
        "ok": all(bool(r.get("ok")) for r in reports),
        "fixture_count": len(reports),
        "reports": tuple(reports),
    }


def summarize_gba_trace_fixture_reports(report_or_bundle: Any) -> list[str]:
    if hasattr(report_or_bundle, "as_dict"):
        rows = [report_or_bundle.as_dict()]
    elif isinstance(report_or_bundle, Mapping) and "reports" in report_or_bundle:
        rows = [dict(r) for r in report_or_bundle.get("reports", ())]
    elif isinstance(report_or_bundle, Mapping):
        rows = [dict(report_or_bundle)]
    else:
        rows = []
    lines: list[str] = []
    for row in rows:
        status = "OK" if bool(row.get("ok")) else "NG"
        details = row.get("details", {}) if isinstance(row.get("details", {}), Mapping) else {}
        mismatch = details.get("mismatch_count")
        suffix = f" mismatches={mismatch}" if mismatch not in (None, 0, "0") else ""
        lines.append(f"[{status}] {row.get('name', row.get('kind', 'fixture'))}: {row.get('kind', 'fixture')}{suffix}")
    if not lines:
        lines.append("[OK] no trace fixtures supplied")
    return lines


def trace_fixture_surface() -> dict[str, Any]:
    return {
        "schema_version": TRACE_FIXTURE_SCHEMA_VERSION,
        "rng_fixture_kind": TRACE_FIXTURE_KIND_RNG,
        "snapshot_fixture_kind": TRACE_FIXTURE_KIND_SNAPSHOT,
        "rng_call_sequence_alignment_modeled": True,
        "native_rng_call_sequence_pending": False,
        "full_wram_staged_snapshot_diff_closed_fixture_supported": True,
        "native_full_snapshot_diff_pending": False,
    }


__all__ = [
    "TRACE_FIXTURE_SCHEMA_VERSION", "TRACE_FIXTURE_KIND_RNG", "TRACE_FIXTURE_KIND_SNAPSHOT",
    "TRACE_FIXTURE_KIND_SNAPSHOT_WRAM", "GbaTraceFixtureSummary", "GbaTraceFixtureReport",
    "load_trace_fixture_json", "write_trace_fixture_json", "dumps_trace_fixture", "loads_trace_fixture",
    "write_trace_fixture", "read_trace_fixture", "normalize_rng_fixture_calls", "compare_rng_call_traces",
    "replay_rng_expected_calls", "build_rng_trace_fixture", "rng_calls_from_fixture", "compare_rng_trace_to_fixture",
    "run_snapshot_payload_fixture", "run_snapshot_wram_fixture", "summarize_snapshot_fixture_report",
    "build_snapshot_fixture_report", "build_snapshot_diff_fixture", "verify_snapshot_diff_fixture",
    "run_gba_trace_fixture", "run_gba_trace_fixtures", "summarize_gba_trace_fixture_reports",
    "trace_fixture_surface",
]
