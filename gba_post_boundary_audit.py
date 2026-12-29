"""Boundary audit harness for the GBA Sangokushi IV reconstruction.

The Markdown boundary ledger is authoritative for remaining native-logic gaps.
Open rows describe the current project state and are not audit failures by
themselves.  The audit needs no emulator.  It checks:

- the ledger is structurally complete, is parsed and counted directly, and
  its snapshot says the same numbers of open and closed rows;
- the literal pending markers of the sources and the owners in the ledger are
  the same, and each owner names a row of the ledger;
- the battle resource loaders return the known payload sizes; and
- the data, command, text, battle and package regressions pass.

A part whose local file (the ROM or a file of the asset pack) is missing is no
issue: it stands in ``left_out``, and the script ends with another exit code.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Mapping
import ast
import importlib
import os
import re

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
    left_out: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": bool(self.ok),
            "issue_count": int(self.issue_count),
            "warning_count": int(self.warning_count),
            "audit_version": int(self.audit_version),
            "stage_name": str(self.stage_name),
            "checks": dict(self.checks),
            "issues": tuple(issue.as_dict() for issue in self.issues),
            "left_out": tuple(self.left_out),
        }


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
    snapshot_total_match = re.search(r"当前共有 `(?P<open>\d+)` 个开放验收项、`(?P<closed>\d+)` 个已闭合验收项", ledger_text)
    snapshot_open_count = snapshot_closed_count = -1
    if snapshot_total_match is None:
        errors.append("current ledger snapshot counts are missing")
    else:
        snapshot_open_count = int(snapshot_total_match.group("open"))
        snapshot_closed_count = int(snapshot_total_match.group("closed"))
        if snapshot_open_count != len(open_rows):
            errors.append(
                f"current ledger snapshot open count {snapshot_open_count} != parsed open count {len(open_rows)}"
            )
        if snapshot_closed_count != len(closed_rows):
            errors.append(
                f"current ledger snapshot closed count {snapshot_closed_count} != parsed closed count {len(closed_rows)}"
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
        "snapshot_closed_count": snapshot_closed_count,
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
_SOURCE_PENDING_OWNER_ROW_RE = re.compile(
    r"^\| (?P<parent>[^|]+?) \| `(?P<token>[A-Za-z0-9_./-]+\.py::[A-Za-z0-9_<>]+)` \|\s*$", flags=re.MULTILINE
)
_SOURCE_PENDING_COUNT_RE = re.compile(r"当前为 `(?P<markers>\d+)` 个 marker、`(?P<owners>\d+)`\s*个 owner")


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
    def _target_name(target: ast.AST | None) -> str:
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

    def _literal(self, node: ast.AST, name: object, value: ast.AST) -> None:
        if isinstance(name, str) and "pending" in name.casefold() and isinstance(value, ast.Constant) and value.value is True:
            self._append(node, "literal_pending_true", name)

    def visit_keyword(self, node: ast.keyword) -> None:
        self._literal(node.value, node.arg, node.value)
        self.generic_visit(node)

    def visit_Dict(self, node: ast.Dict) -> None:  # noqa: N802
        for key, value in zip(node.keys, node.values):
            self._literal(value, getattr(key, "value", None), value)
        self.generic_visit(node)

    def visit_Raise(self, node: ast.Raise) -> None:  # noqa: N802
        raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        if self._target_name(raised) == "NotImplementedError":
            self._append(node, "not_implemented_error", "NotImplementedError")
        self.generic_visit(node)


def _source_pending_owner_section(ledger_text: str) -> str:
    heading = f"## {_SOURCE_PENDING_OWNER_SECTION}"
    start = ledger_text.find(heading)
    if start < 0:
        return ""
    section_text = ledger_text[start + len(heading):]
    next_heading = re.search(r"^## ", section_text, flags=re.MULTILINE)
    return section_text if next_heading is None else section_text[:next_heading.start()]


def _source_pending_owner_tokens_from_ledger(ledger_text: str) -> tuple[str, ...]:
    return tuple(sorted(set(
        match.group("token") for match in _SOURCE_PENDING_OWNER_TOKEN_RE.finditer(_source_pending_owner_section(ledger_text))
    )))


def _source_pending_table_errors(ledger_text: str, marker_count: int, owner_count: int) -> list[str]:
    """The numbers under the table, and the row of the ledger that each owner is said to belong to."""
    section_text = _source_pending_owner_section(ledger_text)
    said = _SOURCE_PENDING_COUNT_RE.search(section_text)
    out = []
    if said is None:
        out.append("the ledger does not say how many markers and owners there are")
    elif (int(said["markers"]), int(said["owners"])) != (marker_count, owner_count):
        out.append(f"the ledger says {said['markers']} markers and {said['owners']} owners, the sources have {marker_count} and {owner_count}")
    rows = [
        " ".join(item.split())
        for item in re.findall(r"^- \[[ xX]\] (.+(?:\r?\n {2}.+)*)", ledger_text, flags=re.MULTILINE)
    ]
    return out + [
        f"the owner {row['token']} names no row of the ledger: {row['parent']}"
        for row in _SOURCE_PENDING_OWNER_ROW_RE.finditer(section_text) if not any(row["parent"] in item for item in rows)
    ]


def source_pending_marker_ownership_surface(root: str | Path | None = None) -> dict[str, Any]:
    """Map every literal source pending/NotImplemented marker to the boundary ledger.

    Audit and regression programs are consumers of these markers, not gameplay
    owners, so they are deliberately excluded.  Conditional expressions that do
    not literally open a boundary remain covered by the broader public-entry and
    runtime-surface checks in the ledger.

    A marker without an owner in the ledger is an error, and so are an owner in
    the ledger whose markers are gone, other numbers of markers and owners than
    the ledger says, and an owner whose parent is no row of the ledger.  Every
    other stop and pending word is mapped to its ROM function by
    ``gba_rom_coverage_audit.py``.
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
            or part.startswith("_diag")  # local material, never in the repository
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
    errors = (
        *parse_errors,
        *(f"unmapped source pending owner: {token}" for token in missing_tokens),
        *(f"the ledger names an owner without a marker: {token}" for token in stale_tokens),
        *_source_pending_table_errors(ledger_text, len(markers), len(owner_tokens)),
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


def _battle_resource_smoke() -> dict[str, Any]:
    rom, local_files = importlib.import_module("gba_battle_rom"), importlib.import_module("gba_local_files")
    try:
        surface = rom.build_gba_battle_resource_surface(map_class=0, mode_flag=0).as_dict()
        atlas = rom.gba_battle_command_label_atlas_summary()
        return {
            "ok": True,
            "resource_available": True,
            "surface": surface,
            "command_label_atlas_size": int(atlas.get("atlas_size", atlas.get("payload_size", atlas.get("size", 0))) or 0),
            "command_label_count": int(atlas.get("label_count", 0) or 0),
            "native_decompressor_pending": bool(surface.get("native_decompressor_pending", True)),
        }
    except local_files.LocalFileMissing as missing:
        return {"ok": True, "resource_available": False, "left_out": (local_files.left_out("battle map 0 and the pictures of the command labels", missing),)}


def run_gba_post_boundary_audit(root: str | Path | None = None) -> GbaPostBoundaryAuditReport:
    root_path = _root_dir() if root is None else Path(root)
    issues: list[GbaPostBoundaryAuditIssue] = []
    left: list[str] = []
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

    try:
        res = _battle_resource_smoke()
        checks["battle_resource"] = res
        left.extend(res.get("left_out", ()))
        if bool(res.get("resource_available", False)) and bool(res.get("native_decompressor_pending", True)):
            issues.append(GbaPostBoundaryAuditIssue("battle_resource", "battle resource surface reports decompressor pending"))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("battle_resource", "battle resource smoke failed", detail=repr(exc)))
        checks["battle_resource"] = {"ok": False, "error": repr(exc)}

    try:
        corpus_mod = importlib.import_module("gba_quality_corpus")
        corpus = corpus_mod.build_gba_quality_corpus()
        corpus_report = corpus_mod.verify_gba_quality_corpus(corpus).as_dict()
        checks["quality_corpus"] = {
            "ok": bool(corpus_report.get("ok", False)),
            "available": bool(corpus_report.get("available", False)),
            "entry_count": int(corpus_report.get("entry_count", 0)),
            "matched_expected_count": int(corpus_report.get("matched_expected_count", 0)),
            "expected_count": int(corpus_report.get("expected_count", 0)),
            "corpus_sha256": str(corpus.get("corpus_sha256", "")),
        }
        left.extend(corpus_report["left_out"])
        if not bool(corpus_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("quality_corpus", "quality corpus verification failed", detail=str(corpus_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("quality_corpus", "quality corpus smoke failed", detail=repr(exc)))
        checks["quality_corpus"] = {"ok": False, "error": repr(exc)}

    try:
        scenario_mod = importlib.import_module("gba_scenario_regression")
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
        }
        if not bool(scenario_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("scenario_regression", "scenario runtime regression verification failed", detail=str(scenario_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("scenario_regression", "scenario regression smoke failed", detail=repr(exc)))
        checks["scenario_regression"] = {"ok": False, "error": repr(exc)}


    try:
        battle_res_mod = importlib.import_module("gba_battle_resource_regression")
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
        }
        left.extend(battle_res_report["left_out"])
        if not bool(battle_res_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("battle_resource_regression", "battle map resource regression verification failed", detail=str(battle_res_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("battle_resource_regression", "battle resource regression smoke failed", detail=repr(exc)))
        checks["battle_resource_regression"] = {"ok": False, "error": repr(exc)}

    try:
        static_mod = importlib.import_module("gba_static_data_regression")
        manifest = static_mod.build_gba_static_data_regression_manifest()
        static_report = static_mod.verify_gba_static_data_regression(manifest).as_dict()
        checks["static_data_regression"] = {
            "ok": bool(static_report.get("ok", False)),
            "available": bool(static_report.get("available", False)),
            "entry_count": int(static_report.get("entry_count", 0)),
            "matched_expected_count": int(static_report.get("matched_expected_count", 0)),
            "expected_count": int(static_report.get("expected_count", 0)),
            "manifest_sha256": str(manifest.get("manifest_sha256", "")),
        }
        left.extend(static_report["left_out"])
        if not bool(static_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("static_data_regression", "static data regression verification failed", detail=str(static_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("static_data_regression", "static data regression smoke failed", detail=repr(exc)))
        checks["static_data_regression"] = {"ok": False, "error": repr(exc)}

    try:
        command_mod = importlib.import_module("gba_command_surface_regression")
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
        }
        left.extend(command_report["left_out"])
        if not bool(command_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("command_surface_regression", "command surface regression verification failed", detail=str(command_report.get("mismatches", ()))) )
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("command_surface_regression", "command surface regression smoke failed", detail=repr(exc)))
        checks["command_surface_regression"] = {"ok": False, "error": repr(exc)}

    try:
        source_mod = importlib.import_module("gba_source_entrypoint_regression")
        if os.environ.get(source_mod.SOURCE_ENTRYPOINT_CHILD_ENV):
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
        text_message_mod = importlib.import_module("gba_text_message_regression")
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
        }
        left.extend(text_message_report["left_out"])
        if not bool(text_message_report.get("ok", False)):
            issues.append(GbaPostBoundaryAuditIssue("text_message_regression", "ROM text/message/font regression verification failed", detail=str(text_message_report.get("mismatches", ()))))
    except Exception as exc:
        issues.append(GbaPostBoundaryAuditIssue("text_message_regression", "ROM text/message/font regression smoke failed", detail=repr(exc)))
        checks["text_message_regression"] = {"ok": False, "error": repr(exc)}

    try:
        battle_ai_mod = importlib.import_module("gba_battle_ai_regression")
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
        perf_mod = importlib.import_module("gba_performance_regression")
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
        package_mod = importlib.import_module("gba_package_manifest_regression")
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
        manual_mod = importlib.import_module("gba_manual_parity_regression")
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
        left_out=tuple(dict.fromkeys(left)),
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
    resources = dict(checks.get("battle_resource", {}) or {})
    if resources:
        if resources.get("resource_available", False):
            lines.append(
                f"  battle resource: labels={resources.get('command_label_count', '?')} "
                f"atlas_size={resources.get('command_label_atlas_size', '?')}"
            )
        else:
            lines.append("  battle resource: left out")
    corpus = dict(checks.get("quality_corpus", {}) or {})
    if corpus:
        if corpus.get("available", False):
            lines.append(
                f"  quality corpus: entries={corpus.get('entry_count', '?')} "
                f"expected={corpus.get('matched_expected_count', '?')}/{corpus.get('expected_count', '?')} "
                f"sha256={corpus.get('corpus_sha256', '')}"
            )
        else:
            lines.append(f"  quality corpus: entries={corpus.get('entry_count', '?')} "
                         f"expected={corpus.get('matched_expected_count', '?')}/{corpus.get('expected_count', '?')}, the others left out")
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
            lines.append("  scenario regression: left out")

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
            lines.append("  battle resource regression: left out")
    static_reg = dict(checks.get("static_data_regression", {}) or {})
    if static_reg:
        if static_reg.get("available", False):
            lines.append(
                f"  static data regression: entries={static_reg.get('entry_count', '?')} "
                f"expected={static_reg.get('matched_expected_count', '?')}/{static_reg.get('expected_count', '?')} "
                f"sha256={static_reg.get('manifest_sha256', '')}"
            )
        else:
            lines.append("  static data regression: left out")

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
            lines.append("  command surface regression: left out")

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
            lines.append("  text/message/font regression: left out")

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
    for issue in tuple(data.get("issues", ()) or ())[:8]:
        item = dict(issue)
        lines.append(f"  [{item.get('severity', 'error')}] {item.get('category', '')}: {item.get('message', '')} {item.get('detail', '')}".rstrip())
    return lines


def main() -> int:
    rep = run_gba_post_boundary_audit()
    for line in describe_gba_post_boundary_audit(rep):
        print(line)
    local_files = importlib.import_module("gba_local_files")
    return local_files.finish(
        "gba_post_boundary_audit", f"{len(rep.checks)} parts: {', '.join(rep.checks)}", rep.left_out,
        [f"{issue.category}: {issue.message} {issue.detail}".rstrip() for issue in rep.issues if issue.severity != "warning"])


if __name__ == "__main__":
    raise SystemExit(importlib.import_module("gba_local_files").ended("gba_post_boundary_audit", main))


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
]
