"""Boundary audit harness for the GBA Sangokushi IV reconstruction.

The Markdown boundary ledger is authoritative for remaining native-logic gaps.
Open rows describe the current project state and are not audit failures by
themselves.  This module validates that the ledger is structurally complete and
also checks that already closed runtime surfaces do not reintroduce
boundary-level pending flags.

The audit deliberately avoids heavy emulator dependencies.  It checks the
surfaces that are already represented in Python:

- the authoritative Markdown ledger is parsed and counted directly;
- runtime surfaces no longer advertise boundary-level pending flags;
- RNG call-sequence alignment can enforce expected call order;
- the WRAM staged snapshot hydrate/repack loop remains byte-exact; and
- ROM-backed battle resource loaders still return the known payload sizes when
  the GBA ROM image is available.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
import ast
import importlib
import os
import re
import sys

POST_BOUNDARY_AUDIT_VERSION = 21
POST_BOUNDARY_STAGE_NAME = "boundary_inventory_known_deviation_ledger_stage"
REMAINING_BOUNDARY_LEDGER_PATH = Path("docs") / "REMAINING_BOUNDARIES.md"
REQUIRED_BOUNDARY_SECTIONS = (
    "战略 COM 与势力生命周期",
    "年度、月度事件与玩家战略命令",
    "战争入口、战前与战后结算",
    "玩家战场行动与 local-war 状态机",
    "战场 COM",
    "玩家可见事件日志",
    "通常与上级难度",
    "UI、presenter、输入与 GBA 硬件副作用",
    "Runtime 结构、存档、RNG 与素材验证",
    "外部自动玩家与最终策略矩阵",
    "当前验证基础设施红项",
    "全 ROM 覆盖与未知边界消除",
)
_BOUNDARY_CHECKBOX_RE = re.compile(r"^- \[(?P<mark>[ xX])\] (?P<text>.+?)\s*$")


@dataclass(frozen=True)
class GbaPostBoundaryAuditIssue:
    category: str
    message: str
    severity: str = "error"
    detail: str = ""

    def as_dict(self) -> dict[str, str]:
        return {k: str(v) for k, v in asdict(self).items()}


@dataclass(frozen=True)
class GbaPostBoundaryAuditReport:
    ok: bool
    issue_count: int
    warning_count: int
    audit_version: int
    stage_name: str
    checks: dict[str, Any]
    issues: tuple[GbaPostBoundaryAuditIssue, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": bool(self.ok),
            "issue_count": int(self.issue_count),
            "warning_count": int(self.warning_count),
            "audit_version": int(self.audit_version),
            "stage_name": str(self.stage_name),
            "checks": dict(self.checks),
            "issues": tuple(issue.as_dict() for issue in self.issues),
        }


def _prefer_repo_root_imports() -> None:
    root = str(_root_dir())
    sys.path[:] = [path for path in sys.path if str(path) != root]
    sys.path.insert(0, root)
    sys.meta_path[:] = [
        finder for finder in sys.meta_path
        if not str(getattr(type(finder), "__module__", "")).startswith("rotk4_csv_runtime_runner")
    ]


def _purge_runtime_top_level_modules() -> None:
    runtime_dir = (_root_dir() / "rom_free_csv_runtime").resolve()
    for module_name, module in tuple(sys.modules.items()):
        if "." in str(module_name):
            continue
        path = getattr(module, "__file__", None)
        if not path:
            continue
        try:
            Path(path).resolve().relative_to(runtime_dir)
        except Exception:
            continue
        sys.modules.pop(module_name, None)


def _module(name: str):
    _prefer_repo_root_imports()
    if name.startswith("gba_") or name in {"commands", "save_load", "structures", "turn_manager"}:
        _purge_runtime_top_level_modules()
    return importlib.import_module(name)


def _root_dir() -> Path:
    return Path(__file__).resolve().parent


def remaining_boundary_ledger_surface(root: str | Path | None = None) -> dict[str, Any]:
    root_path = _root_dir() if root is None else Path(root).resolve()
    ledger_path = root_path / REMAINING_BOUNDARY_LEDGER_PATH
    if not ledger_path.is_file():
        return {
            "ok": False,
            "path": REMAINING_BOUNDARY_LEDGER_PATH.as_posix(),
            "errors": ("authoritative boundary ledger is missing",),
            "total_count": 0,
            "open_count": 0,
            "closed_count": 0,
        }

    section = ""
    subsection = ""
    rows: list[dict[str, Any]] = []
    ledger_text = ledger_path.read_text(encoding="utf-8")
    lines = ledger_text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("## "):
            section = line[3:].strip()
            subsection = ""
            index += 1
            continue
        if line.startswith("### "):
            subsection = line[4:].strip()
            index += 1
            continue
        match = _BOUNDARY_CHECKBOX_RE.match(line)
        if match is None:
            index += 1
            continue
        if not section:
            return {
                "ok": False,
                "path": REMAINING_BOUNDARY_LEDGER_PATH.as_posix(),
                "errors": (f"boundary checkbox before a level-two section at line {index + 1}",),
                "total_count": 0,
                "open_count": 0,
                "closed_count": 0,
            }
        text_parts = [match.group("text").strip()]
        next_index = index + 1
        while next_index < len(lines):
            continuation = lines[next_index]
            if (
                continuation.startswith("#")
                or _BOUNDARY_CHECKBOX_RE.match(continuation) is not None
                or continuation.startswith("- ")
                or not continuation.strip()
            ):
                break
            if continuation.startswith("  "):
                text_parts.append(continuation.strip())
                next_index += 1
                continue
            break
        rows.append(
            {
                "section": section,
                "subsection": subsection,
                "line": index + 1,
                "text": " ".join(text_parts),
                "closed": match.group("mark").lower() == "x",
            }
        )
        index = next_index

    errors: list[str] = []
    by_section: dict[str, dict[str, int]] = {}
    for row in rows:
        counts = by_section.setdefault(str(row["section"]), {"total": 0, "open": 0, "closed": 0})
        counts["total"] += 1
        counts["closed" if bool(row["closed"]) else "open"] += 1
    for required in REQUIRED_BOUNDARY_SECTIONS:
        if int(by_section.get(required, {}).get("total", 0)) <= 0:
            errors.append(f"required boundary section has no checklist rows: {required}")
    normalized: dict[str, list[int]] = {}
    for row in rows:
        key = " ".join(str(row["text"]).split()).casefold()
        normalized.setdefault(key, []).append(int(row["line"]))
    duplicates = tuple(
        {"lines": tuple(row_lines), "text": text}
        for text, row_lines in normalized.items()
        if len(row_lines) > 1
    )
    if duplicates:
        errors.append("duplicate boundary checklist text exists")
    if not rows:
        errors.append("boundary ledger contains no checklist rows")
    open_rows = tuple(row for row in rows if not bool(row["closed"]))
    closed_rows = tuple(row for row in rows if bool(row["closed"]))
    snapshot_total_match = re.search(r"当前共有 `(?P<count>\d+)` 个开放验收项", ledger_text)
    snapshot_open_count = -1
    if snapshot_total_match is None:
        errors.append("current ledger snapshot open count is missing")
    else:
        snapshot_open_count = int(snapshot_total_match.group("count"))
        if snapshot_open_count != len(open_rows):
            errors.append(
                f"current ledger snapshot open count {snapshot_open_count} != parsed open count {len(open_rows)}"
            )
    snapshot_section_counts: dict[str, int] = {}
    for required in REQUIRED_BOUNDARY_SECTIONS:
        table_match = re.search(
            rf"^\| {re.escape(required)} \| (?P<count>\d+) \|$",
            ledger_text,
            flags=re.MULTILINE,
        )
        if table_match is None:
            errors.append(f"current ledger snapshot section row is missing: {required}")
            continue
        snapshot_count = int(table_match.group("count"))
        snapshot_section_counts[required] = snapshot_count
        parsed_count = int(by_section.get(required, {}).get("open", 0))
        if snapshot_count != parsed_count:
            errors.append(
                f"current ledger snapshot section count {required}={snapshot_count} != parsed open count {parsed_count}"
            )
    return {
        "ok": not errors,
        "path": REMAINING_BOUNDARY_LEDGER_PATH.as_posix(),
        "total_count": len(rows),
        "open_count": len(open_rows),
        "closed_count": len(closed_rows),
        "section_counts": {name: dict(counts) for name, counts in by_section.items()},
        "snapshot_open_count": snapshot_open_count,
        "snapshot_section_counts": snapshot_section_counts,
        "required_sections": REQUIRED_BOUNDARY_SECTIONS,
        "duplicate_rows": duplicates,
        "errors": tuple(errors),
        "open_rows": open_rows,
        "closed_rows": closed_rows,
        "whole_rom_complete": bool(rows) and not open_rows and not errors,
        "obsolete_zero_boundary_claim_allowed": bool(rows) and not open_rows and not errors,
    }


def current_remaining_boundary_count(root: str | Path | None = None) -> int:
    surface = remaining_boundary_ledger_surface(root)
    if not bool(surface.get("ok", False)):
        raise RuntimeError(f"invalid whole-ROM boundary ledger: {surface.get('errors', ())}")
    return int(surface.get("open_count", 0))


_SOURCE_PENDING_OWNER_SECTION = "源码开放面与总账归属"
_SOURCE_PENDING_OWNER_TOKEN_RE = re.compile(
    r"`(?P<token>[A-Za-z0-9_./-]+\.py::[A-Za-z0-9_<>]+)`"
)


class _SourcePendingMarkerVisitor(ast.NodeVisitor):
    """Collect literal open-boundary markers with their nearest source owner."""

    def __init__(self, relative_path: str) -> None:
        self.relative_path = str(relative_path)
        self.owner_stack: list[str] = []
        self.markers: list[dict[str, Any]] = []

    def _visit_owner(self, node: ast.AST, name: str) -> None:
        self.owner_stack.append(str(name))
        self.generic_visit(node)
        self.owner_stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        self._visit_owner(node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self._visit_owner(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        self._visit_owner(node, node.name)

    def _append(self, node: ast.AST, kind: str, marker: str) -> None:
        owner = self.owner_stack[-1] if self.owner_stack else "<module>"
        self.markers.append(
            {
                "path": self.relative_path,
                "line": int(getattr(node, "lineno", 0)),
                "kind": str(kind),
                "marker": str(marker),
                "owner": str(owner),
                "owner_token": f"{self.relative_path}::{owner}",
            }
        )

    @staticmethod
    def _target_name(target: ast.AST) -> str:
        if isinstance(target, ast.Name):
            return str(target.id)
        if isinstance(target, ast.Attribute):
            return str(target.attr)
        return ""

    def visit_Assign(self, node: ast.Assign) -> None:  # noqa: N802
        for target in node.targets:
            name = self._target_name(target)
            if (
                "pending" in name.casefold()
                and isinstance(node.value, ast.Constant)
                and node.value.value is True
            ):
                self._append(node, "literal_pending_true", name)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:  # noqa: N802
        name = self._target_name(node.target)
        if (
            "pending" in name.casefold()
            and isinstance(node.value, ast.Constant)
            and node.value.value is True
        ):
            self._append(node, "literal_pending_true", name)
        self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise) -> None:  # noqa: N802
        call = node.exc
        if (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "NotImplementedError"
        ):
            self._append(node, "not_implemented_error", "NotImplementedError")
        self.generic_visit(node)


def _source_pending_owner_tokens_from_ledger(ledger_text: str) -> tuple[str, ...]:
    heading = f"## {_SOURCE_PENDING_OWNER_SECTION}"
    start = ledger_text.find(heading)
    if start < 0:
        return ()
    section_text = ledger_text[start + len(heading):]
    next_heading = re.search(r"^## ", section_text, flags=re.MULTILINE)
    if next_heading is not None:
        section_text = section_text[:next_heading.start()]
    return tuple(sorted(set(
        match.group("token") for match in _SOURCE_PENDING_OWNER_TOKEN_RE.finditer(section_text)
    )))


def source_pending_marker_ownership_surface(root: str | Path | None = None) -> dict[str, Any]:
    """Map every literal source pending/NotImplemented marker to the boundary ledger.

    Audit and regression programs are consumers of these markers, not gameplay
    owners, so they are deliberately excluded.  Conditional expressions that do
    not literally open a boundary remain covered by the broader public-entry and
    runtime-surface checks in the ledger.
    """

    root_path = _root_dir() if root is None else Path(root).resolve()
    markers: list[dict[str, Any]] = []
    parse_errors: list[str] = []
    for source_path in sorted(root_path.rglob("*.py")):
        try:
            relative = source_path.relative_to(root_path)
        except ValueError:
            continue
        if any(
            part in {".git", ".tox", ".venv", "__pycache__", "build", "dist", "env", "venv"}
            for part in relative.parts
        ):
            continue
        name = source_path.name
        if (
            name == "gba_post_boundary_audit.py"
            or name.endswith("_audit.py")
            or name.endswith("_regression.py")
            or name.endswith("_verify.py")
        ):
            continue
        relative_text = relative.as_posix()
        try:
            tree = ast.parse(source_path.read_text(encoding="utf-8-sig"), filename=relative_text)
        except Exception as exc:
            parse_errors.append(f"{relative_text}: {exc!r}")
            continue
        visitor = _SourcePendingMarkerVisitor(relative_text)
        visitor.visit(tree)
        markers.extend(visitor.markers)

    owner_tokens = tuple(sorted(set(str(row["owner_token"]) for row in markers)))
    ledger_path = root_path / REMAINING_BOUNDARY_LEDGER_PATH
    ledger_text = ledger_path.read_text(encoding="utf-8") if ledger_path.is_file() else ""
    mapped_tokens = _source_pending_owner_tokens_from_ledger(ledger_text)
    missing_tokens = tuple(sorted(set(owner_tokens) - set(mapped_tokens)))
    stale_tokens = tuple(sorted(set(mapped_tokens) - set(owner_tokens)))
    kind_counts: dict[str, int] = {}
    for row in markers:
        kind = str(row["kind"])
        kind_counts[kind] = int(kind_counts.get(kind, 0)) + 1
    errors = tuple(parse_errors) + tuple(
        f"unmapped source pending owner: {token}" for token in missing_tokens
    ) + tuple(
        f"stale source pending owner mapping: {token}" for token in stale_tokens
    )
    return {
        "ok": not errors,
        "marker_count": len(markers),
        "owner_count": len(owner_tokens),
        "mapped_owner_count": len(mapped_tokens),
        "kind_counts": dict(sorted(kind_counts.items())),
        "owner_tokens": owner_tokens,
        "mapped_owner_tokens": mapped_tokens,
        "missing_owner_tokens": missing_tokens,
        "stale_owner_tokens": stale_tokens,
        "errors": errors,
        "markers": tuple(markers),
    }


def _pending_true_paths(value: Any, *, path: str = "root") -> tuple[str, ...]:
    """Return recursive paths for boundary-level ``*_pending=True`` flags.

    This helper is intentionally conservative.  It only treats literal True on a
    key ending in ``_pending`` as a failure; strings/comments are ignored, and an
    empty ``pending_native_flags`` tuple is accepted.
    """
    out: list[str] = []
    if isinstance(value, Mapping):
        for key, item in value.items():
            key_s = str(key)
            next_path = f"{path}.{key_s}"
            if key_s.endswith("_pending") and item is True:
                out.append(next_path)
            elif key_s == "pending_native_flags":
                try:
                    if tuple(item):
                        out.append(next_path)
                except Exception:
                    out.append(next_path)
            else:
                out.extend(_pending_true_paths(item, path=next_path))
    elif isinstance(value, (list, tuple)):
        for idx, item in enumerate(value):
            out.extend(_pending_true_paths(item, path=f"{path}[{idx}]"))
    return tuple(out)


def _runtime_surfaces() -> dict[str, Mapping[str, Any]]:
    surfaces: dict[str, Mapping[str, Any]] = {}
    for module_name, function_name in (
        ("gba_battle_route", "gba_battle_route_runtime_surface"),
        ("gba_battle_move", "gba_battle_move_runtime_surface"),
        ("gba_battle_contact", "gba_battle_contact_runtime_surface"),
        ("gba_battle_terrain", "gba_battle_terrain_runtime_surface"),
    ):
        mod = _module(module_name)
        func = getattr(mod, function_name)
        surfaces[f"{module_name}.{function_name}"] = dict(func())
    return surfaces


class _DeterministicRng:
    def __init__(self, values: Sequence[int] = (3, 7, 42, 99)) -> None:
        self.values = [int(v) for v in values]
        self.index = 0
        self.seed = 0x12345678

    def rand(self, n: int) -> int:
        n_i = max(1, int(n))
        value = self.values[self.index % len(self.values)] % n_i
        self.index += 1
        return value

    def randint(self, a: int, b: int) -> int:
        a_i, b_i = int(a), int(b)
        if b_i < a_i:
            a_i, b_i = b_i, a_i
        value = a_i + self.rand(b_i - a_i + 1)
        return max(a_i, min(b_i, value))

    def prob(self, pct: int) -> bool:
        return self.rand(100) < max(0, min(100, int(pct)))

    def get_seed32(self) -> int:
        return self.seed & 0xFFFFFFFF

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


def _rng_alignment_smoke() -> dict[str, Any]:
    trace = _module("gba_rng_trace")
    aligner = trace.RomRngCallSequenceAligner(
        _DeterministicRng((12, 5, 88)),
        expected=(
            {"kind": "rand", "args": (100,), "value": 12, "source": "post_boundary.rand"},
            {"kind": "randint", "args": (10, 20), "value": 15, "source": "post_boundary.randint"},
            {"kind": "prob", "args": (90,), "value": True, "source": "post_boundary.prob"},
        ),
        strict=True,
        label="post-boundary smoke",
    )
    aligner.rand(100, source="post_boundary.rand")
    aligner.randint(10, 20, source="post_boundary.randint")
    aligner.prob(90, source="post_boundary.prob")
    return dict(aligner.surface())


def _snapshot_closure_smoke() -> dict[str, Any]:
    structures = _module("structures")
    snapshot = _module("gba_snapshot")
    state = structures.GameState(
        cities=[structures.City(id=0, name="洛陽", gold=1234, food=2345, development=67)],
        forces=[structures.Force(id=0, head_city_id=0, cities=[0], alliance_terms={})],
        officers=[structures.Officer(id=1, name="曹操", city_id=0, force_id=0, loyalty=95)],
    )
    payload = snapshot.build_gba_main_snapshot_payload(state)
    hydrated = structures.GameState(
        cities=[structures.City(id=0)],
        forces=[structures.Force(id=0)],
        officers=[structures.Officer(id=1)],
    )
    report = snapshot.close_gba_main_snapshot_full_diff_loop(hydrated, payload, hydrate_first=True, limit=8)
    return dict(report)


def _battle_resource_smoke() -> dict[str, Any]:
    rom = _module("gba_battle_rom")
    try:
        surface = rom.build_gba_battle_resource_surface(map_class=0, mode_flag=0).as_dict()
        atlas = rom.gba_battle_command_label_atlas_summary()
        return {
            "ok": True,
            "rom_available": True,
            "surface": surface,
            "command_label_atlas_size": int(atlas.get("atlas_size", atlas.get("payload_size", atlas.get("size", 0))) or 0),
            "command_label_count": int(atlas.get("label_count", 0) or 0),
            "native_decompressor_pending": bool(surface.get("native_decompressor_pending", True)),
        }
    except FileNotFoundError as exc:
        return {"ok": True, "rom_available": False, "reason": str(exc)}


def _strict_save_version_smoke() -> dict[str, Any]:
    save_load = _module("save_load")
    version = int(getattr(save_load, "STRICT_SAVE_VERSION", -1))
    return {"ok": version >= 78, "strict_save_version": version, "minimum_expected": 78}


def run_gba_post_boundary_audit(root: str | Path | None = None) -> GbaPostBoundaryAuditReport:
    root_path = _root_dir() if root is None else Path(root)
    issues: list[GbaPostBoundaryAuditIssue] = []
    checks: dict[str, Any] = {}

    ledger = remaining_boundary_ledger_surface(root_path)
    checks["remaining_boundary_ledger"] = ledger
    if not bool(ledger.get("ok", False)):
        issues.append(
            GbaPostBoundaryAuditIssue(
                "boundaries",
                "authoritative whole-ROM boundary ledger is invalid",
                detail=str(tuple(ledger.get("errors", ()) or ())),
            )
        )

    source_pending_ownership = source_pending_marker_ownership_surface(root_path)
    checks["source_pending_ownership"] = {
        key: value for key, value in source_pending_ownership.items() if key != "markers"
    }
    if not bool(source_pending_ownership.get("ok", False)):
        issues.append(
            GbaPostBoundaryAuditIssue(
                "source_pending_ownership",
                "literal source pending/NotImplemented owners are not fully mapped to the ledger",
                detail=str(tuple(source_pending_ownership.get("errors", ()) or ())),
            )
        )

    save_check = _strict_save_version_smoke()
    checks["strict_save_version"] = save_check
    if not save_check.get("ok", False):
        issues.append(GbaPostBoundaryAuditIssue("save_schema", "strict save version is below post-boundary baseline", detail=str(save_check)))

    try:
        surfaces = _runtime_surfaces()
        surface_summary: dict[str, Any] = {}
        for name, surface in surfaces.items():
            pending_paths = _pending_true_paths(surface, path=name)
            surface_summary[name] = {"ok": len(pending_paths) == 0, "pending_paths": pending_paths}
            for p in pending_paths:
                issues.append(GbaPostBoundaryAuditIssue("runtime_surface", "boundary-level pending flag is still exposed", detail=p))
        checks["runtime_surfaces"] = surface_summary
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("runtime_surface", "failed to collect runtime surfaces", detail=repr(exc)))
        checks["runtime_surfaces"] = {"ok": False, "error": repr(exc)}

    try:
        rng_surface = _rng_alignment_smoke()
        checks["rng_alignment"] = rng_surface
        if int(rng_surface.get("mismatch_count", 0)) != 0 or not bool(rng_surface.get("rng_call_sequence_alignment_modeled", False)):
            issues.append(GbaPostBoundaryAuditIssue("rng", "RNG call-sequence smoke mismatch", detail=str(rng_surface.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("rng", "RNG call-sequence smoke failed", detail=repr(exc)))
        checks["rng_alignment"] = {"ok": False, "error": repr(exc)}

    try:
        snap = _snapshot_closure_smoke()
        checks["snapshot_closure"] = {k: v for k, v in snap.items() if k != "section_summary"}
        if not bool(snap.get("full_wram_staged_snapshot_diff_closed", False)):
            issues.append(GbaPostBoundaryAuditIssue("snapshot", "full staged snapshot closure smoke has byte mismatches", detail=str(snap.get("sample_mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("snapshot", "snapshot closure smoke failed", detail=repr(exc)))
        checks["snapshot_closure"] = {"ok": False, "error": repr(exc)}

    try:
        res = _battle_resource_smoke()
        checks["battle_resource"] = res
        if bool(res.get("rom_available", False)) and bool(res.get("native_decompressor_pending", True)):
            issues.append(GbaPostBoundaryAuditIssue("battle_resource", "battle resource surface reports decompressor pending"))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("battle_resource", "battle resource smoke failed", detail=repr(exc)))
        checks["battle_resource"] = {"ok": False, "error": repr(exc)}

    try:
        corpus_mod = _module("gba_quality_corpus")
        corpus = corpus_mod.build_gba_quality_corpus()
        corpus_report = corpus_mod.verify_gba_quality_corpus(corpus).as_dict()
        checks["quality_corpus"] = {
            "ok": bool(corpus_report.get("ok", False)),
            "available": bool(corpus_report.get("available", False)),
            "entry_count": int(corpus_report.get("entry_count", 0)),
            "matched_expected_count": int(corpus_report.get("matched_expected_count", 0)),
            "expected_count": int(corpus_report.get("expected_count", 0)),
            "corpus_sha256": str(corpus.get("corpus_sha256", "")),
            "skipped_reason": str(corpus_report.get("skipped_reason", "")),
        }
        if not bool(corpus_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("quality_corpus", "quality corpus verification failed", detail=str(corpus_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("quality_corpus", "quality corpus smoke failed", detail=repr(exc)))
        checks["quality_corpus"] = {"ok": False, "error": repr(exc)}

    try:
        scenario_mod = _module("gba_scenario_regression")
        manifest = scenario_mod.build_gba_scenario_regression_manifest()
        scenario_report = scenario_mod.verify_gba_scenario_regression(manifest).as_dict()
        checks["scenario_regression"] = {
            "ok": bool(scenario_report.get("ok", False)),
            "available": bool(scenario_report.get("available", False)),
            "entry_count": int(scenario_report.get("entry_count", 0)),
            "matched_expected_count": int(scenario_report.get("matched_expected_count", 0)),
            "expected_count": int(scenario_report.get("expected_count", 0)),
            "closure_exact_count": int(scenario_report.get("closure_exact_count", 0)),
            "closure_count": int(scenario_report.get("closure_count", 0)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
            "skipped_reason": str(scenario_report.get("skipped_reason", "")),
        }
        if not bool(scenario_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("scenario_regression", "scenario runtime regression verification failed", detail=str(scenario_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("scenario_regression", "scenario regression smoke failed", detail=repr(exc)))
        checks["scenario_regression"] = {"ok": False, "error": repr(exc)}


    try:
        battle_res_mod = _module("gba_battle_resource_regression")
        manifest = battle_res_mod.build_gba_battle_resource_regression_manifest()
        battle_res_report = battle_res_mod.verify_gba_battle_resource_regression(manifest).as_dict()
        checks["battle_resource_regression"] = {
            "ok": bool(battle_res_report.get("ok", False)),
            "available": bool(battle_res_report.get("available", False)),
            "entry_count": int(battle_res_report.get("entry_count", 0)),
            "expected_entry_count": int(battle_res_report.get("expected_entry_count", 0)),
            "matched_aggregate_count": int(battle_res_report.get("matched_aggregate_count", 0)),
            "expected_aggregate_count": int(battle_res_report.get("expected_aggregate_count", 0)),
            "full_visual_count": int(battle_res_report.get("full_visual_count", 0)),
            "compact_entry_count": int(battle_res_report.get("compact_entry_count", 0)),
            "direct_entry_count": int(battle_res_report.get("direct_entry_count", 0)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
            "skipped_reason": str(battle_res_report.get("skipped_reason", "")),
        }
        if not bool(battle_res_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("battle_resource_regression", "battle map resource regression verification failed", detail=str(battle_res_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("battle_resource_regression", "battle resource regression smoke failed", detail=repr(exc)))
        checks["battle_resource_regression"] = {"ok": False, "error": repr(exc)}

    try:
        static_mod = _module("gba_static_data_regression")
        manifest = static_mod.build_gba_static_data_regression_manifest()
        static_report = static_mod.verify_gba_static_data_regression(manifest).as_dict()
        checks["static_data_regression"] = {
            "ok": bool(static_report.get("ok", False)),
            "available": bool(static_report.get("available", False)),
            "entry_count": int(static_report.get("entry_count", 0)),
            "matched_expected_count": int(static_report.get("matched_expected_count", 0)),
            "expected_count": int(static_report.get("expected_count", 0)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
            "skipped_reason": str(static_report.get("skipped_reason", "")),
        }
        if not bool(static_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("static_data_regression", "static data regression verification failed", detail=str(static_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("static_data_regression", "static data regression smoke failed", detail=repr(exc)))
        checks["static_data_regression"] = {"ok": False, "error": repr(exc)}

    try:
        command_mod = _module("gba_command_surface_regression")
        manifest = command_mod.build_gba_command_surface_regression_manifest()
        command_report = command_mod.verify_gba_command_surface_regression(manifest).as_dict()
        checks["command_surface_regression"] = {
            "ok": bool(command_report.get("ok", False)),
            "available": bool(command_report.get("available", False)),
            "entry_count": int(command_report.get("entry_count", 0)),
            "matched_expected_count": int(command_report.get("matched_expected_count", 0)),
            "expected_count": int(command_report.get("expected_count", 0)),
            "window_count": int(manifest.get("window_count", 0)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
            "skipped_reason": str(command_report.get("skipped_reason", "")),
        }
        if not bool(command_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("command_surface_regression", "command surface regression verification failed", detail=str(command_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("command_surface_regression", "command surface regression smoke failed", detail=repr(exc)))
        checks["command_surface_regression"] = {"ok": False, "error": repr(exc)}

    try:
        label_mod = _module("gba_battle_label_regression")
        manifest = label_mod.build_gba_battle_label_regression_manifest()
        label_report = label_mod.verify_gba_battle_label_regression(manifest).as_dict()
        checks["battle_label_regression"] = {
            "ok": bool(label_report.get("ok", False)),
            "available": bool(label_report.get("available", False)),
            "entry_count": int(label_report.get("entry_count", 0)),
            "matched_expected_count": int(label_report.get("matched_expected_count", 0)),
            "expected_count": int(label_report.get("expected_count", 0)),
            "label_count": int(manifest.get("label_count", 0)),
            "atlas_size": int(manifest.get("atlas_size", 0)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
            "skipped_reason": str(label_report.get("skipped_reason", "")),
        }
        if not bool(label_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("battle_label_regression", "battle command-label regression verification failed", detail=str(label_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("battle_label_regression", "battle command-label regression smoke failed", detail=repr(exc)))
        checks["battle_label_regression"] = {"ok": False, "error": repr(exc)}

    try:
        save_schema_mod = _module("gba_save_schema_regression")
        manifest = save_schema_mod.build_gba_save_schema_regression_manifest()
        save_schema_report = save_schema_mod.verify_gba_save_schema_regression(manifest).as_dict()
        checks["save_schema_regression"] = {
            "ok": bool(save_schema_report.get("ok", False)),
            "entry_count": int(save_schema_report.get("entry_count", 0)),
            "matched_expected_count": int(save_schema_report.get("matched_expected_count", 0)),
            "expected_count": int(save_schema_report.get("expected_count", 0)),
            "strict_save_version": int(save_schema_report.get("strict_save_version", -1)),
            "decode_reencode_byte_exact": bool(manifest.get("decode_reencode_byte_exact", False)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
        }
        if not bool(save_schema_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("save_schema_regression", "strict save/schema regression verification failed", detail=str(save_schema_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("save_schema_regression", "strict save/schema regression smoke failed", detail=repr(exc)))
        checks["save_schema_regression"] = {"ok": False, "error": repr(exc)}

    try:
        source_mod = _module("gba_source_entrypoint_regression")
        child_env = getattr(source_mod, "SOURCE_ENTRYPOINT_CHILD_ENV", "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD")
        if os.environ.get(child_env):
            checks["source_entrypoint_regression"] = {"ok": True, "skipped": True, "reason": "nested source-entrypoint child"}
        else:
            source_manifest = source_mod.build_gba_source_entrypoint_regression_manifest(root_path)
            source_report = source_mod.verify_gba_source_entrypoint_regression(source_manifest).as_dict()
            checks["source_entrypoint_regression"] = {
                "ok": bool(source_report.get("ok", False)),
                "script_count": int(source_report.get("script_count", 0)),
                "py_compile_ok_count": int(source_report.get("py_compile_ok_count", 0)),
                "package_import_ok_count": int(source_report.get("package_import_ok_count", 0)),
                "entrypoint_ok_count": int(source_report.get("entrypoint_ok_count", 0)),
                "expected_entrypoint_count": int(source_report.get("expected_entrypoint_count", 0)),
                "manifest_sha256": str(source_report.get("manifest_sha256", "")),
            }
            if not bool(source_report.get("ok", False)):
                issues.append(GbaPostBoundaryAuditIssue("source_entrypoint_regression", "source-only import/entrypoint regression verification failed", detail=str(source_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("source_entrypoint_regression", "source-only import/entrypoint regression smoke failed", detail=repr(exc)))
        checks["source_entrypoint_regression"] = {"ok": False, "error": repr(exc)}

    try:
        play_mod = _module("gba_playthrough_regression")
        play_manifest = play_mod.build_gba_playthrough_regression_manifest(root_path)
        play_report = play_mod.verify_gba_playthrough_regression(play_manifest).as_dict()
        checks["playthrough_regression"] = {
            "ok": bool(play_report.get("ok", False)),
            "command_count": int(play_report.get("command_count", 0)),
            "entry_count": int(play_report.get("entry_count", 0)),
            "matched_expected_count": int(play_report.get("matched_expected_count", 0)),
            "expected_count": int(play_report.get("expected_count", 0)),
            "manifest_sha256": str(play_report.get("manifest_sha256", "")),
        }
        if not bool(play_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("playthrough_regression", "deterministic CLI command playthrough verification failed", detail=str(play_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("playthrough_regression", "deterministic CLI command playthrough smoke failed", detail=repr(exc)))
        checks["playthrough_regression"] = {"ok": False, "error": repr(exc)}

    try:
        turn_mod = _module("gba_turn_regression")
        turn_manifest = turn_mod.build_gba_turn_regression_manifest(root_path)
        turn_report = turn_mod.verify_gba_turn_regression(turn_manifest).as_dict()
        checks["turn_regression"] = {
            "ok": bool(turn_report.get("ok", False)),
            "available": bool(turn_report.get("available", False)),
            "scenario_count": int(turn_report.get("scenario_count", 0)),
            "month_count": int(turn_report.get("month_count", 0)),
            "entry_count": int(turn_report.get("entry_count", 0)),
            "matched_expected_count": int(turn_report.get("matched_expected_count", 0)),
            "expected_count": int(turn_report.get("expected_count", 0)),
            "rng_call_count": int(turn_manifest.get("rng_call_count", 0)),
            "annual_triggered_count": int(turn_manifest.get("annual_triggered_count", 0)),
            "com_executed_count": int(turn_manifest.get("com_executed_count", 0)),
            "manifest_sha256": str(turn_report.get("manifest_sha256", "")),
        }
        if not bool(turn_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("turn_regression", "all-scenario monthly/annual turn verification failed", detail=str(turn_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("turn_regression", "all-scenario monthly/annual turn smoke failed", detail=repr(exc)))
        checks["turn_regression"] = {"ok": False, "error": repr(exc)}

    try:
        rng_fixture_mod = _module("gba_rng_fixture_regression")
        rng_fixture_manifest = rng_fixture_mod.build_gba_rng_fixture_regression_manifest(root_path)
        rng_fixture_report = rng_fixture_mod.verify_gba_rng_fixture_regression(rng_fixture_manifest).as_dict()
        checks["rng_fixture_regression"] = {
            "ok": bool(rng_fixture_report.get("ok", False)),
            "available": bool(rng_fixture_report.get("available", False)),
            "rom_available": bool(rng_fixture_report.get("rom_available", False)),
            "fixture_count": int(rng_fixture_report.get("fixture_count", 0)),
            "source_fixture_count": int(rng_fixture_report.get("source_fixture_count", 0)),
            "rom_fixture_count": int(rng_fixture_report.get("rom_fixture_count", 0)),
            "matched_expected_count": int(rng_fixture_report.get("matched_expected_count", 0)),
            "expected_count": int(rng_fixture_report.get("expected_count", 0)),
            "total_expected_call_count": int(rng_fixture_report.get("total_expected_call_count", 0)),
            "manifest_sha256": str(rng_fixture_report.get("manifest_sha256", "")),
        }
        if not bool(rng_fixture_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("rng_fixture_regression", "emulator RNG expected-call fixture verification failed", detail=str(rng_fixture_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("rng_fixture_regression", "emulator RNG expected-call fixture regression smoke failed", detail=repr(exc)))
        checks["rng_fixture_regression"] = {"ok": False, "error": repr(exc)}

    try:
        wram_mod = _module("gba_wram_snapshot_corpus")
        wram_manifest = wram_mod.build_gba_wram_snapshot_corpus_manifest(root_path)
        wram_report = wram_mod.verify_gba_wram_snapshot_corpus(wram_manifest).as_dict()
        checks["wram_snapshot_corpus"] = {
            "ok": bool(wram_report.get("ok", False)),
            "available": bool(wram_report.get("available", False)),
            "rom_available": bool(wram_report.get("rom_available", False)),
            "entry_count": int(wram_report.get("entry_count", 0)),
            "external_fixture_count": int(wram_report.get("external_fixture_count", 0)),
            "synthetic_fixture_count": int(wram_report.get("synthetic_fixture_count", 0)),
            "rom_fixture_count": int(wram_report.get("rom_fixture_count", 0)),
            "matched_expected_count": int(wram_report.get("matched_expected_count", 0)),
            "expected_count": int(wram_report.get("expected_count", 0)),
            "closure_exact_count": int(wram_report.get("closure_exact_count", 0)),
            "closure_count": int(wram_report.get("closure_count", 0)),
            "manifest_sha256": str(wram_report.get("manifest_sha256", "")),
            "skipped_reason": str(wram_report.get("skipped_reason", "")),
        }
        if not bool(wram_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("wram_snapshot_corpus", "WRAM staged snapshot corpus verification failed", detail=str(wram_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("wram_snapshot_corpus", "WRAM staged snapshot corpus smoke failed", detail=repr(exc)))
        checks["wram_snapshot_corpus"] = {"ok": False, "error": repr(exc)}



    try:
        save_payload_mod = _module("gba_save_payload_corpus")
        save_payload_manifest = save_payload_mod.build_gba_save_payload_corpus_manifest(root_path)
        save_payload_report = save_payload_mod.verify_gba_save_payload_corpus(save_payload_manifest).as_dict()
        checks["save_payload_corpus"] = {
            "ok": bool(save_payload_report.get("ok", False)),
            "available": bool(save_payload_report.get("available", False)),
            "rom_available": bool(save_payload_report.get("rom_available", False)),
            "entry_count": int(save_payload_report.get("entry_count", 0)),
            "external_fixture_count": int(save_payload_report.get("external_fixture_count", 0)),
            "synthetic_fixture_count": int(save_payload_report.get("synthetic_fixture_count", 0)),
            "rom_fixture_count": int(save_payload_report.get("rom_fixture_count", 0)),
            "matched_expected_count": int(save_payload_report.get("matched_expected_count", 0)),
            "expected_count": int(save_payload_report.get("expected_count", 0)),
            "closure_exact_count": int(save_payload_report.get("closure_exact_count", 0)),
            "closure_count": int(save_payload_report.get("closure_count", 0)),
            "manifest_sha256": str(save_payload_report.get("manifest_sha256", "")),
            "skipped_reason": str(save_payload_report.get("skipped_reason", "")),
        }
        if not bool(save_payload_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("save_payload_corpus", "strict-save/staged-payload corpus verification failed", detail=str(save_payload_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("save_payload_corpus", "strict-save/staged-payload corpus smoke failed", detail=repr(exc)))
        checks["save_payload_corpus"] = {"ok": False, "error": repr(exc)}

    try:
        text_message_mod = _module("gba_text_message_regression")
        text_message_manifest = text_message_mod.build_gba_text_message_regression_manifest()
        text_message_report = text_message_mod.verify_gba_text_message_regression(text_message_manifest).as_dict()
        checks["text_message_regression"] = {
            "ok": bool(text_message_report.get("ok", False)),
            "available": bool(text_message_report.get("available", False)),
            "entry_count": int(text_message_report.get("entry_count", 0)),
            "matched_expected_count": int(text_message_report.get("matched_expected_count", 0)),
            "expected_count": int(text_message_report.get("expected_count", 0)),
            "text_string_window_count": int(text_message_manifest.get("text_string_window_count", 0)),
            "table_window_count": int(text_message_manifest.get("table_window_count", 0)),
            "code_window_count": int(text_message_manifest.get("code_window_count", 0)),
            "manifest_sha256": str(text_message_manifest.get("manifest_sha256", "")),
            "skipped_reason": str(text_message_report.get("skipped_reason", "")),
        }
        if not bool(text_message_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("text_message_regression", "ROM text/message/font regression verification failed", detail=str(text_message_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("text_message_regression", "ROM text/message/font regression smoke failed", detail=repr(exc)))
        checks["text_message_regression"] = {"ok": False, "error": repr(exc)}

    try:
        battle_ai_mod = _module("gba_battle_ai_regression")
        battle_ai_manifest = battle_ai_mod.build_gba_battle_ai_regression_manifest(root_path)
        battle_ai_report = battle_ai_mod.verify_gba_battle_ai_regression(battle_ai_manifest).as_dict()
        checks["battle_ai_regression"] = {
            "ok": bool(battle_ai_report.get("ok", False)),
            "entry_count": int(battle_ai_report.get("entry_count", 0)),
            "matched_expected_count": int(battle_ai_report.get("matched_expected_count", 0)),
            "expected_count": int(battle_ai_report.get("expected_count", 0)),
            "command_case_count": int(battle_ai_report.get("command_case_count", 0)),
            "ok_command_case_count": int(battle_ai_report.get("ok_command_case_count", 0)),
            "scene_action_count": int(battle_ai_report.get("scene_action_count", 0)),
            "scene_attack_count": int(battle_ai_report.get("scene_attack_count", 0)),
            "manifest_sha256": str(battle_ai_manifest.get("manifest_sha256", "")),
        }
        if not bool(battle_ai_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("battle_ai_regression", "battle AI tactical scenario regression verification failed", detail=str(battle_ai_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("battle_ai_regression", "battle AI tactical scenario regression smoke failed", detail=repr(exc)))
        checks["battle_ai_regression"] = {"ok": False, "error": repr(exc)}

    try:
        visual_oam_mod = _module("gba_visual_oam_regression")
        visual_oam_manifest = visual_oam_mod.build_gba_visual_oam_regression_manifest(root_path)
        visual_oam_report = visual_oam_mod.verify_gba_visual_oam_regression(visual_oam_manifest).as_dict()
        checks["visual_oam_regression"] = {
            "ok": bool(visual_oam_report.get("ok", False)),
            "available": bool(visual_oam_report.get("available", False)),
            "rom_available": bool(visual_oam_report.get("rom_available", False)),
            "entry_count": int(visual_oam_report.get("entry_count", 0)),
            "source_entry_count": int(visual_oam_report.get("source_entry_count", 0)),
            "rom_entry_count": int(visual_oam_report.get("rom_entry_count", 0)),
            "matched_expected_count": int(visual_oam_report.get("matched_expected_count", 0)),
            "expected_count": int(visual_oam_report.get("expected_count", 0)),
            "background_sample_count": int(visual_oam_report.get("background_sample_count", 0)),
            "menu_row_count": int(visual_oam_report.get("menu_row_count", 0)),
            "popup_sample_count": int(visual_oam_report.get("popup_sample_count", 0)),
            "formation_oam_entry_count": int(visual_oam_report.get("formation_oam_entry_count", 0)),
            "manifest_sha256": str(visual_oam_manifest.get("manifest_sha256", "")),
            "skipped_reason": str(visual_oam_report.get("skipped_reason", "")),
        }
        if not bool(visual_oam_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("visual_oam_regression", "visual/OAM presenter regression verification failed", detail=str(visual_oam_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("visual_oam_regression", "visual/OAM presenter regression smoke failed", detail=repr(exc)))
        checks["visual_oam_regression"] = {"ok": False, "error": repr(exc)}

    try:
        perf_mod = _module("gba_performance_regression")
        perf_manifest = perf_mod.build_gba_performance_regression_manifest(root_path, run_probes=False)
        perf_report = perf_mod.verify_gba_performance_regression(perf_manifest).as_dict()
        checks["performance_regression"] = {
            "ok": bool(perf_report.get("ok", False)),
            "entry_count": int(perf_report.get("entry_count", 0)),
            "matched_expected_count": int(perf_report.get("matched_expected_count", 0)),
            "expected_count": int(perf_report.get("expected_count", 0)),
            "probe_count": int(perf_report.get("probe_count", 0)),
            "probe_ok_count": int(perf_report.get("probe_ok_count", 0)),
            "skipped_probe_count": int(perf_report.get("skipped_probe_count", 0)),
            "probe_mode": str(perf_report.get("probe_mode", "")),
            "manifest_sha256": str(perf_manifest.get("manifest_sha256", "")),
        }
        if not bool(perf_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("performance_regression", "performance/timeout regression verification failed", detail=str(perf_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("performance_regression", "performance/timeout regression smoke failed", detail=repr(exc)))
        checks["performance_regression"] = {"ok": False, "error": repr(exc)}

    try:
        package_mod = _module("gba_package_manifest_regression")
        package_manifest = package_mod.build_gba_package_manifest_regression_manifest(root_path)
        package_report = package_mod.verify_gba_package_manifest_regression(package_manifest).as_dict()
        checks["package_manifest_regression"] = {
            "ok": bool(package_report.get("ok", False)),
            "script_count": int(package_report.get("script_count", 0)),
            "entry_count": int(package_report.get("entry_count", 0)),
            "matched_expected_count": int(package_report.get("matched_expected_count", 0)),
            "expected_count": int(package_report.get("expected_count", 0)),
            "deterministic_zip_size": int(package_report.get("deterministic_zip_size", 0)),
            "deterministic_zip_sha256": str(package_report.get("deterministic_zip_sha256", "")),
            "manifest_sha256": str(package_report.get("manifest_sha256", "")),
        }
        if not bool(package_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("package_manifest_regression", "package reproducibility regression verification failed", detail=str(package_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("package_manifest_regression", "package reproducibility regression smoke failed", detail=repr(exc)))
        checks["package_manifest_regression"] = {"ok": False, "error": repr(exc)}

    try:
        manual_mod = _module("gba_manual_parity_regression")
        manual_manifest = manual_mod.build_gba_manual_parity_regression_manifest(root_path)
        manual_report = manual_mod.verify_gba_manual_parity_regression(manual_manifest).as_dict()
        checks["manual_parity_regression"] = {
            "ok": bool(manual_report.get("ok", False)),
            "row_count": int(manual_report.get("row_count", 0)),
            "manual_reference_count": int(manual_report.get("manual_reference_count", 0)),
            "feature_group_count": int(manual_report.get("feature_group_count", 0)),
            "fixture_link_count": int(manual_report.get("fixture_link_count", 0)),
            "token_check_count": int(manual_report.get("token_check_count", 0)),
            "missing_token_count": int(manual_report.get("missing_token_count", 0)),
            "matched_expected_count": int(manual_report.get("matched_expected_count", 0)),
            "expected_count": int(manual_report.get("expected_count", 0)),
            "manifest_sha256": str(manual_report.get("manifest_sha256", "")),
        }
        if not bool(manual_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("manual_parity_regression", "manual parity matrix verification failed", detail=str(manual_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("manual_parity_regression", "manual parity matrix smoke failed", detail=repr(exc)))
        checks["manual_parity_regression"] = {"ok": False, "error": repr(exc)}

    try:
        ledger_mod = _module("gba_emulator_diff_ledger")
        ledger_manifest = ledger_mod.build_gba_emulator_diff_ledger_manifest(root_path)
        ledger_report = ledger_mod.verify_gba_emulator_diff_ledger(ledger_manifest).as_dict()
        checks["emulator_diff_ledger"] = {
            "ok": bool(ledger_report.get("ok", False)),
            "row_count": int(ledger_report.get("row_count", 0)),
            "category_count": int(ledger_report.get("category_count", 0)),
            "external_fixture_directory_count": int(ledger_report.get("external_fixture_directory_count", 0)),
            "external_fixture_file_count": int(ledger_report.get("external_fixture_file_count", 0)),
            "token_check_count": int(ledger_report.get("token_check_count", 0)),
            "missing_token_count": int(ledger_report.get("missing_token_count", 0)),
            "functional_boundary_reopened_count": int(ledger_report.get("functional_boundary_reopened_count", 0)),
            "matched_expected_count": int(ledger_report.get("matched_expected_count", 0)),
            "expected_count": int(ledger_report.get("expected_count", 0)),
            "manifest_sha256": str(ledger_report.get("manifest_sha256", "")),
        }
        if not bool(ledger_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("emulator_diff_ledger", "known deviation / emulator diff ledger verification failed", detail=str(ledger_report.get("mismatches", ()))))
        if int(ledger_report.get("functional_boundary_reopened_count", 0)) != 0:
            issues.append(GbaPostBoundaryAuditIssue("emulator_diff_ledger", "ledger reopened a functional boundary"))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("emulator_diff_ledger", "known deviation / emulator diff ledger smoke failed", detail=repr(exc)))
        checks["emulator_diff_ledger"] = {"ok": False, "error": repr(exc)}

    error_count = sum(1 for issue in issues if issue.severity != "warning")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    return GbaPostBoundaryAuditReport(
        ok=error_count == 0,
        issue_count=error_count,
        warning_count=warning_count,
        audit_version=POST_BOUNDARY_AUDIT_VERSION,
        stage_name=POST_BOUNDARY_STAGE_NAME,
        checks=checks,
        issues=tuple(issues),
    )


def describe_gba_post_boundary_audit(report: GbaPostBoundaryAuditReport | Mapping[str, Any]) -> list[str]:
    data = report.as_dict() if isinstance(report, GbaPostBoundaryAuditReport) else dict(report)
    lines = [
        f"GBA post-boundary audit v{int(data.get('audit_version', 0))}: ok={bool(data.get('ok', False))} "
        f"issues={int(data.get('issue_count', 0))} warnings={int(data.get('warning_count', 0))}",
    ]
    checks = dict(data.get("checks", {}) or {})
    boundary = dict(checks.get("remaining_boundary_ledger", {}) or {})
    if boundary:
        lines.append(
            f"  boundaries: {boundary.get('path', '(none)')} "
            f"open={boundary.get('open_count', '?')} closed={boundary.get('closed_count', '?')} "
            f"total={boundary.get('total_count', '?')}"
        )
    source_ownership = dict(checks.get("source_pending_ownership", {}) or {})
    if source_ownership:
        kind_counts = dict(source_ownership.get("kind_counts", {}) or {})
        lines.append(
            f"  source pending ownership: markers={source_ownership.get('marker_count', '?')} "
            f"owners={source_ownership.get('mapped_owner_count', '?')}/{source_ownership.get('owner_count', '?')} "
            f"literal_true={kind_counts.get('literal_pending_true', '?')} "
            f"not_implemented={kind_counts.get('not_implemented_error', '?')}"
        )
    save = dict(checks.get("strict_save_version", {}) or {})
    if save:
        lines.append(f"  strict save schema: v{save.get('strict_save_version', '?')}")
    rng = dict(checks.get("rng_alignment", {}) or {})
    if rng:
        lines.append(f"  rng trace: calls={rng.get('call_count', '?')} mismatches={rng.get('mismatch_count', '?')}")
    snap = dict(checks.get("snapshot_closure", {}) or {})
    if snap:
        lines.append(f"  snapshot: byte_exact={snap.get('byte_exact', False)} mismatches={snap.get('mismatch_count', '?')}")
    resources = dict(checks.get("battle_resource", {}) or {})
    if resources:
        if resources.get("rom_available", False):
            lines.append(
                f"  battle resource: ROM-backed labels={resources.get('command_label_count', '?')} "
                f"atlas_size={resources.get('command_label_atlas_size', '?')}"
            )
        else:
            lines.append("  battle resource: ROM unavailable; skipped ROM-backed payload smoke")
    corpus = dict(checks.get("quality_corpus", {}) or {})
    if corpus:
        if corpus.get("available", False):
            lines.append(
                f"  quality corpus: entries={corpus.get('entry_count', '?')} "
                f"expected={corpus.get('matched_expected_count', '?')}/{corpus.get('expected_count', '?')} "
                f"sha256={corpus.get('corpus_sha256', '')}"
            )
        else:
            lines.append("  quality corpus: ROM-backed entries skipped; source-only entries verified")
    scenario = dict(checks.get("scenario_regression", {}) or {})
    if scenario:
        if scenario.get("available", False):
            lines.append(
                f"  scenario regression: entries={scenario.get('entry_count', '?')} "
                f"expected={scenario.get('matched_expected_count', '?')}/{scenario.get('expected_count', '?')} "
                f"closures={scenario.get('closure_exact_count', '?')}/{scenario.get('closure_count', '?')} "
                f"sha256={scenario.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  scenario regression: ROM-backed fixtures skipped")

    battle_reg = dict(checks.get("battle_resource_regression", {}) or {})
    if battle_reg:
        if battle_reg.get("available", False):
            lines.append(
                f"  battle resource regression: entries={battle_reg.get('entry_count', '?')}/{battle_reg.get('expected_entry_count', '?')} "
                f"aggregates={battle_reg.get('matched_aggregate_count', '?')}/{battle_reg.get('expected_aggregate_count', '?')} "
                f"visual_full={battle_reg.get('full_visual_count', '?')} "
                f"sha256={battle_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  battle resource regression: ROM-backed fixtures skipped")
    static_reg = dict(checks.get("static_data_regression", {}) or {})
    if static_reg:
        if static_reg.get("available", False):
            lines.append(
                f"  static data regression: entries={static_reg.get('entry_count', '?')} "
                f"expected={static_reg.get('matched_expected_count', '?')}/{static_reg.get('expected_count', '?')} "
                f"sha256={static_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  static data regression: ROM-backed fixtures skipped")

    command_reg = dict(checks.get("command_surface_regression", {}) or {})
    if command_reg:
        if command_reg.get("available", False):
            lines.append(
                f"  command surface regression: windows={command_reg.get('window_count', '?')} "
                f"entries={command_reg.get('entry_count', '?')} "
                f"expected={command_reg.get('matched_expected_count', '?')}/{command_reg.get('expected_count', '?')} "
                f"sha256={command_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  command surface regression: ROM-backed fixtures skipped")

    label_reg = dict(checks.get("battle_label_regression", {}) or {})
    if label_reg:
        if label_reg.get("available", False):
            lines.append(
                f"  battle label regression: labels={label_reg.get('label_count', '?')} "
                f"entries={label_reg.get('entry_count', '?')} "
                f"expected={label_reg.get('matched_expected_count', '?')}/{label_reg.get('expected_count', '?')} "
                f"atlas_size=0x{int(label_reg.get('atlas_size', 0)):X} "
                f"sha256={label_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  battle label regression: ROM-backed fixtures skipped")

    save_reg = dict(checks.get("save_schema_regression", {}) or {})
    if save_reg:
        lines.append(
            f"  save schema regression: entries={save_reg.get('entry_count', '?')} "
            f"expected={save_reg.get('matched_expected_count', '?')}/{save_reg.get('expected_count', '?')} "
            f"strict-v{save_reg.get('strict_save_version', '?')} "
            f"decode_reencode={save_reg.get('decode_reencode_byte_exact', '?')} "
            f"sha256={save_reg.get('manifest_sha256', '')}"
        )

    source_reg = dict(checks.get("source_entrypoint_regression", {}) or {})
    if source_reg:
        if source_reg.get("skipped", False):
            lines.append(f"  source-only entrypoint regression: skipped ({source_reg.get('reason', 'separate entrypoint')})")
        else:
            lines.append(
                f"  source-only entrypoint regression: scripts={source_reg.get('script_count', '?')} "
                f"py_compile={source_reg.get('py_compile_ok_count', '?')}/{source_reg.get('script_count', '?')} "
                f"package_import={source_reg.get('package_import_ok_count', '?')}/{source_reg.get('script_count', '?')} "
                f"entrypoints={source_reg.get('entrypoint_ok_count', '?')}/{source_reg.get('expected_entrypoint_count', '?')} "
                f"sha256={source_reg.get('manifest_sha256', '')}"
            )

    play_reg = dict(checks.get("playthrough_regression", {}) or {})
    if play_reg:
        lines.append(
            f"  CLI command playthrough regression: commands={play_reg.get('command_count', '?')} "
            f"entries={play_reg.get('entry_count', '?')} "
            f"expected={play_reg.get('matched_expected_count', '?')}/{play_reg.get('expected_count', '?')} "
            f"sha256={play_reg.get('manifest_sha256', '')}"
        )

    turn_reg = dict(checks.get("turn_regression", {}) or {})
    if turn_reg:
        if turn_reg.get("available", False):
            lines.append(
                f"  all-scenario turn regression: scenarios={turn_reg.get('scenario_count', '?')} "
                f"months={turn_reg.get('month_count', '?')} "
                f"entries={turn_reg.get('entry_count', '?')} "
                f"expected={turn_reg.get('matched_expected_count', '?')}/{turn_reg.get('expected_count', '?')} "
                f"annual={turn_reg.get('annual_triggered_count', '?')} COM={turn_reg.get('com_executed_count', '?')} "
                f"rng_calls={turn_reg.get('rng_call_count', '?')} "
                f"sha256={turn_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  all-scenario turn regression: ROM-backed fixtures skipped")

    rng_fixture_reg = dict(checks.get("rng_fixture_regression", {}) or {})
    if rng_fixture_reg:
        lines.append(
            f"  RNG expected-call fixtures: fixtures={rng_fixture_reg.get('fixture_count', '?')} "
            f"source={rng_fixture_reg.get('source_fixture_count', '?')} "
            f"rom={rng_fixture_reg.get('rom_fixture_count', '?')} "
            f"expected={rng_fixture_reg.get('matched_expected_count', '?')}/{rng_fixture_reg.get('expected_count', '?')} "
            f"calls={rng_fixture_reg.get('total_expected_call_count', '?')} "
            f"sha256={rng_fixture_reg.get('manifest_sha256', '')}"
        )

    wram_reg = dict(checks.get("wram_snapshot_corpus", {}) or {})
    if wram_reg:
        lines.append(
            f"  WRAM staged snapshot corpus: entries={wram_reg.get('entry_count', '?')} "
            f"external={wram_reg.get('external_fixture_count', '?')} "
            f"synthetic={wram_reg.get('synthetic_fixture_count', '?')} "
            f"rom={wram_reg.get('rom_fixture_count', '?')} "
            f"closures={wram_reg.get('closure_exact_count', '?')}/{wram_reg.get('closure_count', '?')} "
            f"expected={wram_reg.get('matched_expected_count', '?')}/{wram_reg.get('expected_count', '?')} "
            f"sha256={wram_reg.get('manifest_sha256', '')}"
        )



    save_payload_reg = dict(checks.get("save_payload_corpus", {}) or {})
    if save_payload_reg:
        lines.append(
            f"  save/staged payload corpus: entries={save_payload_reg.get('entry_count', '?')} "
            f"external={save_payload_reg.get('external_fixture_count', '?')} "
            f"synthetic={save_payload_reg.get('synthetic_fixture_count', '?')} "
            f"rom={save_payload_reg.get('rom_fixture_count', '?')} "
            f"closures={save_payload_reg.get('closure_exact_count', '?')}/{save_payload_reg.get('closure_count', '?')} "
            f"expected={save_payload_reg.get('matched_expected_count', '?')}/{save_payload_reg.get('expected_count', '?')} "
            f"sha256={save_payload_reg.get('manifest_sha256', '')}"
        )

    text_message_reg = dict(checks.get("text_message_regression", {}) or {})
    if text_message_reg:
        if text_message_reg.get("available", False):
            lines.append(
                f"  text/message/font regression: strings={text_message_reg.get('text_string_window_count', '?')} "
                f"tables={text_message_reg.get('table_window_count', '?')} "
                f"code={text_message_reg.get('code_window_count', '?')} "
                f"entries={text_message_reg.get('entry_count', '?')} "
                f"expected={text_message_reg.get('matched_expected_count', '?')}/{text_message_reg.get('expected_count', '?')} "
                f"sha256={text_message_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  text/message/font regression: ROM-backed fixtures skipped")

    battle_ai_reg = dict(checks.get("battle_ai_regression", {}) or {})
    if battle_ai_reg:
        lines.append(
            f"  battle AI tactical regression: cases={battle_ai_reg.get('command_case_count', '?')} "
            f"ok_cases={battle_ai_reg.get('ok_command_case_count', '?')} "
            f"scene_actions={battle_ai_reg.get('scene_action_count', '?')} "
            f"scene_attacks={battle_ai_reg.get('scene_attack_count', '?')} "
            f"entries={battle_ai_reg.get('entry_count', '?')} "
            f"expected={battle_ai_reg.get('matched_expected_count', '?')}/{battle_ai_reg.get('expected_count', '?')} "
            f"sha256={battle_ai_reg.get('manifest_sha256', '')}"
        )

    visual_oam_reg = dict(checks.get("visual_oam_regression", {}) or {})
    if visual_oam_reg:
        lines.append(
            f"  visual/OAM presenter regression: entries={visual_oam_reg.get('entry_count', '?')} "
            f"source={visual_oam_reg.get('source_entry_count', '?')} rom={visual_oam_reg.get('rom_entry_count', '?')} "
            f"expected={visual_oam_reg.get('matched_expected_count', '?')}/{visual_oam_reg.get('expected_count', '?')} "
            f"backgrounds={visual_oam_reg.get('background_sample_count', '?')} "
            f"menu_rows={visual_oam_reg.get('menu_row_count', '?')} "
            f"popup={visual_oam_reg.get('popup_sample_count', '?')} "
            f"formation_oam={visual_oam_reg.get('formation_oam_entry_count', '?')} "
            f"sha256={visual_oam_reg.get('manifest_sha256', '')}"
        )

    perf_reg = dict(checks.get("performance_regression", {}) or {})
    if perf_reg:
        lines.append(
            f"  performance/timeout regression: entries={perf_reg.get('entry_count', '?')} "
            f"expected={perf_reg.get('matched_expected_count', '?')}/{perf_reg.get('expected_count', '?')} "
            f"probes={perf_reg.get('probe_ok_count', '?')}/{perf_reg.get('probe_count', '?')} "
            f"skipped={perf_reg.get('skipped_probe_count', '?')} "
            f"mode={perf_reg.get('probe_mode', '')} sha256={perf_reg.get('manifest_sha256', '')}"
        )

    package_reg = dict(checks.get("package_manifest_regression", {}) or {})
    if package_reg:
        lines.append(
            f"  package reproducibility regression: scripts={package_reg.get('script_count', '?')} "
            f"entries={package_reg.get('entry_count', '?')} "
            f"expected={package_reg.get('matched_expected_count', '?')}/{package_reg.get('expected_count', '?')} "
            f"zip_size={package_reg.get('deterministic_zip_size', '?')} "
            f"zip_sha256={package_reg.get('deterministic_zip_sha256', '')}"
        )

    manual_reg = dict(checks.get("manual_parity_regression", {}) or {})
    if manual_reg:
        lines.append(
            f"  manual parity matrix: rows={manual_reg.get('row_count', '?')} "
            f"manual_refs={manual_reg.get('manual_reference_count', '?')} "
            f"groups={manual_reg.get('feature_group_count', '?')} "
            f"fixtures={manual_reg.get('fixture_link_count', '?')} "
            f"tokens={int(manual_reg.get('token_check_count', 0)) - int(manual_reg.get('missing_token_count', 0))}/{manual_reg.get('token_check_count', '?')} "
            f"expected={manual_reg.get('matched_expected_count', '?')}/{manual_reg.get('expected_count', '?')} "
            f"sha256={manual_reg.get('manifest_sha256', '')}"
        )

    ledger_reg = dict(checks.get("emulator_diff_ledger", {}) or {})
    if ledger_reg:
        lines.append(
            f"  known deviations / emulator diff ledger: rows={ledger_reg.get('row_count', '?')} "
            f"categories={ledger_reg.get('category_count', '?')} "
            f"external_files={ledger_reg.get('external_fixture_file_count', '?')} "
            f"tokens={int(ledger_reg.get('token_check_count', 0)) - int(ledger_reg.get('missing_token_count', 0))}/{ledger_reg.get('token_check_count', '?')} "
            f"reopened_boundaries={ledger_reg.get('functional_boundary_reopened_count', '?')} "
            f"expected={ledger_reg.get('matched_expected_count', '?')}/{ledger_reg.get('expected_count', '?')} "
            f"sha256={ledger_reg.get('manifest_sha256', '')}"
        )

    runtime = dict(checks.get("runtime_surfaces", {}) or {})
    if runtime:
        bad = [name for name, item in runtime.items() if not bool(dict(item).get("ok", False))]
        lines.append(f"  runtime surfaces: checked={len(runtime)} pending_surface_failures={len(bad)}")
    for issue in tuple(data.get("issues", ()) or ())[:8]:
        item = dict(issue)
        lines.append(f"  [{item.get('severity', 'error')}] {item.get('category', '')}: {item.get('message', '')} {item.get('detail', '')}".rstrip())
    return lines


def format_gba_post_boundary_audit(report: GbaPostBoundaryAuditReport | Mapping[str, Any]) -> list[str]:
    """Alias kept for callers that expect a formatter-style name."""
    return describe_gba_post_boundary_audit(report)


if __name__ == "__main__":
    rep = run_gba_post_boundary_audit()
    for line in describe_gba_post_boundary_audit(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "POST_BOUNDARY_AUDIT_VERSION",
    "POST_BOUNDARY_STAGE_NAME",
    "REMAINING_BOUNDARY_LEDGER_PATH",
    "REQUIRED_BOUNDARY_SECTIONS",
    "GbaPostBoundaryAuditIssue",
    "GbaPostBoundaryAuditReport",
    "remaining_boundary_ledger_surface",
    "current_remaining_boundary_count",
    "source_pending_marker_ownership_surface",
    "run_gba_post_boundary_audit",
    "describe_gba_post_boundary_audit",
    "format_gba_post_boundary_audit",
]
