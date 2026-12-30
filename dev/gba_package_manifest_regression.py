"""Package reproducibility / zip manifest regression.

This module locks the packaging contract for the flat source bundle of this folder; a bundle that
can be made says nothing about the rules in it:

- every Python script is listed with size / SHA-256 / line count;
- an in-memory deterministic source zip containing every flat Python script
  and the authoritative boundary ledger is built twice and compared;
- validation entry commands are written as machine-readable metadata, each with
  a word that its program really prints;
- artifact naming templates are captured; and
- everything in the repository that ``.gitignore`` lets into a commit is a text without a private
  path or a mail address, and no local ``_*.py`` is among it.

The exact source zip hash is intentionally reported rather than stored as
an expected constant in this file.  Storing a hash of a zip that contains this
file would be self-referential.  Static expected hashes cover the script-name
list and schema/command matrices, while the dynamic verifier checks that the zip
is reproducible within the current source tree and that every script has a
content hash.
"""

from __future__ import annotations

import gba_local_files as _local_files
from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from fnmatch import fnmatchcase
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any, Iterator, Mapping
import json
import re
import zipfile

PACKAGE_MANIFEST_REGRESSION_VERSION = 1
PACKAGE_MANIFEST_STAGE_NAME = "post_boundary_package_reproducibility_v1"
PACKAGE_MANIFEST_QUALITY_PLAN_ITEM = "Q12"
DETERMINISTIC_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
DETERMINISTIC_ZIP_MODE = 0o100644 << 16

VALIDATION_ENTRY_COMMANDS: tuple[dict[str, Any], ...] = (
    {
        "name": "compile_all_scripts",
        "command": "python3 -m py_compile *.py",
        "kind": "syntax",
        "expected_token": "",
    },
    {
        "name": "package_reproducibility_regression",
        "command": "python3 -S gba_package_manifest_regression.py",
        "kind": "q12",
        "expected_token": "GBA package reproducibility regression",
    },
    {
        "name": "source_only_entrypoint_matrix",
        "command": "python3 -S gba_source_entrypoint_regression.py",
        "kind": "source-only",
        "expected_token": "GBA source-only entrypoint regression",
    },
    {
        "name": "quality_corpus_child",
        "command": "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD=1 python3 -S gba_quality_corpus.py",
        "kind": "corpus",
        "expected_token": "GBA quality corpus",
    },
    {
        "name": "post_boundary_audit_child",
        "command": "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD=1 python3 -S gba_post_boundary_audit.py",
        "kind": "audit",
        "expected_token": "GBA post-boundary audit",
    },
    {
        "name": "rom_coverage_child",
        "command": "python3 -S gba_rom_coverage_audit.py --forbid-rom",
        "kind": "audit",
        "expected_token": "gba_rom_coverage_audit: checked",
    },
    {
        "name": "strict_verify_child",
        "command": "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD=1 python3 -S gba_strict_verify.py",
        "kind": "strict",
        "expected_token": "gba_strict_verify: checked",
    },
)

ROUND_ARTIFACT_SCHEMA: tuple[dict[str, Any], ...] = (
    {
        "kind": "script_zip",
        "name_template": "rotk4_gba_python_scripts_round_v{round}.zip",
        "required": True,
        "contains": "current flat Python scripts plus the authoritative whole-ROM boundary ledger",
    },
    {
        "kind": "remaining_boundaries_md",
        "name_template": "rotk4_remaining_boundaries_v{round}.md",
        "required": True,
        "contains": "current authoritative whole-ROM remaining-boundary ledger",
    },
    {
        "kind": "remaining_boundaries_csv",
        "name_template": "rotk4_remaining_boundaries_v{round}.csv",
        "required": True,
        "contains": "machine-readable projection of the current authoritative boundary ledger",
    },
    {
        "kind": "quality_plan_md",
        "name_template": "rotk4_post_boundary_remaining_plan_v{round}.md",
        "required": True,
        "contains": "post-boundary quality plan status",
    },
    {
        "kind": "quality_plan_csv",
        "name_template": "rotk4_post_boundary_remaining_plan_v{round}.csv",
        "required": True,
        "contains": "machine-readable post-boundary quality plan status",
    },
    {
        "kind": "quality_corpus_json",
        "name_template": "rotk4_quality_corpus_v{round}.json",
        "required": True,
        "contains": "aggregate deterministic quality corpus",
    },
    {
        "kind": "post_boundary_audit_json",
        "name_template": "rotk4_post_boundary_audit_v{round}.json",
        "required": True,
        "contains": "aggregate audit report",
    },
    {
        "kind": "package_manifest_json",
        "name_template": "rotk4_package_manifest_v{round}.json",
        "required": True,
        "contains": "script inventory, deterministic zip digest, validation commands, artifact schema",
    },
)

PACKAGE_REPRODUCIBILITY_SCHEMA: tuple[dict[str, Any], ...] = (
    {"field": "schema_version", "type": "int", "required": True},
    {"field": "stage_name", "type": "str", "required": True},
    {"field": "script_count", "type": "int", "required": True},
    {"field": "script_inventory", "type": "list[script-record]", "required": True},
    {"field": "script_inventory_sha256", "type": "sha256", "required": True},
    {"field": "required_support_files", "type": "list[path]", "required": True},
    {"field": "deterministic_zip_sha256", "type": "sha256", "required": True},
    {"field": "deterministic_zip_size", "type": "int", "required": True},
    {"field": "deterministic_zip_rebuild_sha256", "type": "sha256", "required": True},
    {"field": "validation_entry_commands", "type": "list[command-record]", "required": True},
    {"field": "artifact_schema", "type": "list[artifact-record]", "required": True},
)

# Static hashes that do not depend on this file's content hash: a change of the
# script list, the commands or the schemas has to be written down here.
EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "package_artifact_schema_json": (1405, "07d57f6ea95190523a620e5f368ddf9145a7368def64fb251543aa2218272727"),
    "package_entry_commands_json": (1167, "76492431b3a14e6394a287c51b64d38275cd0889713b7caad41ecb07d59214e8"),
    "package_reproducibility_schema_json": (756, "c02a80c16b614b464a1f958e2e74d980525edb7e4f2786aadbd72c86d798692d"),
    "package_script_list_json": (1404, "6c731ffc8f0d03e3a2edd243a5bab8783790b3d634e8d5c6c5b4ee26df44d85a"),
}


@dataclass(frozen=True)
class GbaPackageManifestRegressionReport:
    ok: bool
    version: int
    stage_name: str
    script_count: int
    entry_count: int
    matched_expected_count: int
    expected_count: int
    deterministic_zip_size: int
    deterministic_zip_sha256: str
    manifest_sha256: str
    mismatch_count: int
    mismatches: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# What a commit may hold, and the folders that a text names as an example only.
REPOSITORY_SUFFIXES = (".bat", ".csv", ".json", ".jsonl", ".lua", ".md", ".py", ".sh", ".txt")
REPOSITORY_NAMES = (".gitattributes", ".gitignore")
MADE_UP_FOLDERS = ("Somewhere", "存档")
_PRIVATE = (
    ("a path of one machine", re.compile(r"(?:(?<![A-Za-z0-9])[A-Za-z]:(?:\\+|/)|/(?:home|Users)/)([^\s\\/\"'`|)]+)")),
    ("a mail address", re.compile(r"([\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:com|net|org|edu|gov|io|dev|info|me|cn|jp|tw|hk|kr|uk|de|fr)(?:\.[a-z]{2})?)\b")),
)


def repository_files(root: Path) -> Iterator[Path]:
    """The files that ``.gitignore`` does not keep out of a commit."""
    rules = []
    for line in (root / ".gitignore").read_text(encoding="utf-8").splitlines():
        rule = line.strip()
        if not rule or rule.startswith("#"):
            continue
        if rule.startswith("!") or "/" in rule.strip("/"):
            raise ValueError(f".gitignore: this check cannot read the rule {rule}")
        rules.append((rule.strip("/"), rule.endswith("/"), rule.startswith("/")))
    folders = [root]
    while folders:
        folder = folders.pop()
        for path in sorted(folder.iterdir()):
            inside = path.is_dir()
            if path.name == ".git" or any(
                fnmatchcase(path.name, name) and (inside or not only_folders) and (folder == root or not only_top) for name, only_folders, only_top in rules
            ):
                continue
            if inside:
                folders.append(path)
            else:
                yield path


def repository_content_faults(root: str | Path | None = None) -> tuple[str, ...]:
    """What must not come into a commit, with the file and the line."""
    root_path = _local_files.REPOSITORY if root is None else Path(root).resolve()
    faults: list[str] = []
    for path in repository_files(root_path):
        name = path.relative_to(root_path).as_posix()
        if path.suffix not in REPOSITORY_SUFFIXES and name not in REPOSITORY_NAMES:
            faults.append(f"{name}: a file of this kind does not belong into the repository")
            continue
        if path.name.startswith("_"):
            faults.append(f"{name}: a local script, and .gitignore does not keep it out")
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError as error:
            faults.append(f"{name}: no UTF-8 text: {error}")
            continue
        if "\0" in text:
            faults.append(f"{name}: a zero byte in line {text.count(chr(10), 0, text.index(chr(0))) + 1}")
        for what, form in _PRIVATE:
            lines = [text.count(chr(10), 0, hit.start()) + 1 for hit in form.finditer(text) if hit[1] not in MADE_UP_FOLDERS]
            faults += [f"{name}: {what} in line {line}" for line in lines]
    return tuple(faults)


def entry_command_faults(root: str | Path | None = None) -> tuple[str, ...]:
    """Every program of ``VALIDATION_ENTRY_COMMANDS`` stands in the folder and prints its word: a text of its own or its named result."""
    faults = []
    for row in VALIDATION_ENTRY_COMMANDS:
        for name in re.findall(r"\w+\.py", row["command"]):
            path, token = _root_dir(root) / name, str(row["expected_token"])
            if not path.is_file():
                faults.append(f"{row['name']}: {name} is not there")
            elif not token or token != f"{path.stem}: checked" and token not in path.read_text(encoding="utf-8"):
                faults.append(f"{row['name']}: {name} never prints {token!r}")
    return tuple(faults)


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


def _sha256_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _py_script_paths(root: Path) -> tuple[Path, ...]:
    return tuple(sorted(p for p in root.glob("[!_]*.py") if p.is_file()))  # _*.py are local and never enter the repository


def _required_support_paths(root: Path) -> tuple[tuple[str, Path], ...]:
    ledger = root / "docs" / "REMAINING_BOUNDARIES.md"
    if not ledger.is_file():
        raise FileNotFoundError("authoritative whole-ROM boundary ledger is required")
    return (("docs/REMAINING_BOUNDARIES.md", ledger),)


def _script_role(name: str) -> str:
    if name.endswith("_regression.py") or name.endswith("_corpus.py") or name in {"gba_post_boundary_audit.py", "gba_strict_verify.py", "gba_quality_corpus.py"}:
        return "quality_entrypoint"
    if name.startswith("gba_battle"):
        return "battle_runtime"
    if name.startswith("gba_"):
        return "gba_runtime"
    return "support"


def build_script_inventory(root: str | Path | None = None) -> tuple[dict[str, Any], ...]:
    root_path = _root_dir(root)
    rows: list[dict[str, Any]] = []
    for path in _py_script_paths(root_path):
        raw = path.read_bytes()
        rows.append({
            "name": path.name,
            "size": len(raw),
            "sha256_hex": _sha256_bytes(raw),
            "line_count": raw.count(b"\n") + (0 if raw.endswith(b"\n") or not raw else 1),
            "role": _script_role(path.name),
        })
    return tuple(rows)


def deterministic_scripts_zip_bytes(root: str | Path | None = None) -> bytes:
    root_path = _root_dir(root)
    bio = BytesIO()
    with zipfile.ZipFile(bio, mode="w", compression=zipfile.ZIP_STORED) as zf:
        for path in _py_script_paths(root_path):
            info = zipfile.ZipInfo(path.name, DETERMINISTIC_ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = DETERMINISTIC_ZIP_MODE
            zf.writestr(info, path.read_bytes())
        for archive_name, path in _required_support_paths(root_path):
            info = zipfile.ZipInfo(archive_name, DETERMINISTIC_ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = DETERMINISTIC_ZIP_MODE
            zf.writestr(info, path.read_bytes())
    return bio.getvalue()


def _entry(name: str, kind: str, payload: Any, **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload) if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": _sha256_bytes(raw),
        "metadata": _json_safe(dict(metadata)),
    }


def build_gba_package_manifest_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    root_path = _root_dir(root)
    inventory = build_script_inventory(root_path)
    script_names = tuple(row["name"] for row in inventory)
    required_support_files = tuple(name for name, _path in _required_support_paths(root_path))
    inventory_sha = _sha256_bytes(_stable_json_bytes(inventory))
    zip_a = deterministic_scripts_zip_bytes(root_path)
    zip_b = deterministic_scripts_zip_bytes(root_path)
    zip_sha = _sha256_bytes(zip_a)
    zip_rebuild_sha = _sha256_bytes(zip_b)
    entries = [
        _entry("package_script_list_json", "package_manifest_static", {"scripts": script_names}, script_count=len(script_names)),
        _entry("package_entry_commands_json", "package_manifest_static", {"commands": VALIDATION_ENTRY_COMMANDS}, command_count=len(VALIDATION_ENTRY_COMMANDS)),
        _entry("package_artifact_schema_json", "package_manifest_static", {"artifacts": ROUND_ARTIFACT_SCHEMA}, artifact_kind_count=len(ROUND_ARTIFACT_SCHEMA)),
        _entry("package_reproducibility_schema_json", "package_manifest_static", {"schema": PACKAGE_REPRODUCIBILITY_SCHEMA}, schema_field_count=len(PACKAGE_REPRODUCIBILITY_SCHEMA)),
        _entry("package_script_inventory_json", "package_manifest_dynamic", inventory, script_count=len(inventory), script_inventory_sha256=inventory_sha),
        _entry("package_deterministic_scripts_zip_json", "package_manifest_dynamic", {
            "zip_sha256": zip_sha,
            "zip_rebuild_sha256": zip_rebuild_sha,
            "zip_size": len(zip_a),
            "script_count": len(script_names),
            "compression": "ZIP_STORED",
            "timestamp": DETERMINISTIC_ZIP_TIMESTAMP,
        }),
        _entry("package_validation_summary_json", "package_manifest_dynamic", {
            "schema_version": PACKAGE_MANIFEST_REGRESSION_VERSION,
            "stage_name": PACKAGE_MANIFEST_STAGE_NAME,
            "script_count": len(script_names),
            "script_inventory_sha256": inventory_sha,
            "deterministic_zip_sha256": zip_sha,
            "deterministic_zip_size": len(zip_a),
            "validation_command_count": len(VALIDATION_ENTRY_COMMANDS),
            "artifact_schema_count": len(ROUND_ARTIFACT_SCHEMA),
            "required_support_files": required_support_files,
        }),
    ]
    body = {
        "schema_version": PACKAGE_MANIFEST_REGRESSION_VERSION,
        "stage_name": PACKAGE_MANIFEST_STAGE_NAME,
        "quality_plan_item": PACKAGE_MANIFEST_QUALITY_PLAN_ITEM,
        "script_count": len(script_names),
        "script_names": script_names,
        "script_inventory": inventory,
        "script_inventory_sha256": inventory_sha,
        "required_support_files": required_support_files,
        "deterministic_zip_size": len(zip_a),
        "deterministic_zip_sha256": zip_sha,
        "deterministic_zip_rebuild_sha256": zip_rebuild_sha,
        "deterministic_zip_rebuild_exact": zip_a == zip_b,
        "deterministic_zip_compression": "ZIP_STORED",
        "deterministic_zip_timestamp": DETERMINISTIC_ZIP_TIMESTAMP,
        "validation_entry_commands": VALIDATION_ENTRY_COMMANDS,
        "artifact_schema": ROUND_ARTIFACT_SCHEMA,
        "entries": entries,
    }
    body["manifest_sha256"] = _sha256_bytes(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"}))
    return _json_safe(body)


def verify_gba_package_manifest_regression(manifest: Mapping[str, Any] | None = None) -> GbaPackageManifestRegressionReport:
    data = build_gba_package_manifest_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(e.get("name", "")): dict(e) for e in tuple(data.get("entries", ()) or ()) if isinstance(e, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES.items():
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
    script_count = int(data.get("script_count", 0))
    if script_count <= 0:
        mismatches.append("script_count must be positive")
    names = tuple(str(v) for v in data.get("script_names", ()) or ())
    if len(names) != script_count:
        mismatches.append(f"script_names length {len(names)} != script_count {script_count}")
    if len(set(names)) != len(names):
        mismatches.append("script_names contains duplicates")
    if not all(name.endswith(".py") for name in names):
        mismatches.append("script_names must contain only .py files")
    support_files = tuple(str(v) for v in data.get("required_support_files", ()) or ())
    if support_files != ("docs/REMAINING_BOUNDARIES.md",):
        mismatches.append(f"required_support_files mismatch: {support_files}")
    if str(data.get("deterministic_zip_sha256", "")) != str(data.get("deterministic_zip_rebuild_sha256", "")):
        mismatches.append("deterministic scripts zip hash is not stable across rebuilds")
    if not bool(data.get("deterministic_zip_rebuild_exact", False)):
        mismatches.append("deterministic scripts zip bytes are not identical across rebuilds")
    if int(data.get("deterministic_zip_size", 0)) <= 0:
        mismatches.append("deterministic_zip_size must be positive")
    if len(tuple(data.get("validation_entry_commands", ()) or ())) < 6:
        mismatches.append("validation_entry_commands unexpectedly small")
    if len(tuple(data.get("artifact_schema", ()) or ())) < 8:
        mismatches.append("artifact_schema unexpectedly small")
    mismatches += entry_command_faults() + repository_content_faults()
    return GbaPackageManifestRegressionReport(
        ok=not mismatches,
        version=int(data.get("schema_version", PACKAGE_MANIFEST_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", PACKAGE_MANIFEST_STAGE_NAME)),
        script_count=script_count,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES),
        deterministic_zip_size=int(data.get("deterministic_zip_size", 0)),
        deterministic_zip_sha256=str(data.get("deterministic_zip_sha256", "")),
        manifest_sha256=str(data.get("manifest_sha256", "")),
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
    )


def describe_gba_package_manifest_regression(report_or_manifest: GbaPackageManifestRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_package_manifest_regression_manifest()
        report = verify_gba_package_manifest_regression(manifest)
    elif isinstance(report_or_manifest, GbaPackageManifestRegressionReport):
        report = report_or_manifest
        manifest = build_gba_package_manifest_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_package_manifest_regression(manifest)
    lines = [
        f"GBA package reproducibility regression v{PACKAGE_MANIFEST_REGRESSION_VERSION}: "
        f"ok={bool(report.ok)} scripts={int(report.script_count)} entries={int(report.entry_count)} "
        f"expected={int(report.matched_expected_count)}/{int(report.expected_count)} "
        f"zip_size={int(report.deterministic_zip_size)}",
        f"  deterministic_zip_sha256={report.deterministic_zip_sha256}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def package_manifest_regression_surface() -> dict[str, Any]:
    return {
        "schema_version": PACKAGE_MANIFEST_REGRESSION_VERSION,
        "stage_name": PACKAGE_MANIFEST_STAGE_NAME,
        "quality_plan_item": PACKAGE_MANIFEST_QUALITY_PLAN_ITEM,
        "static_expected_entry_count": len(EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES),
        "validation_entry_command_count": len(VALIDATION_ENTRY_COMMANDS),
        "artifact_schema_count": len(ROUND_ARTIFACT_SCHEMA),
        "deterministic_zip_timestamp": DETERMINISTIC_ZIP_TIMESTAMP,
        "package_reproducibility_manifest_modeled": True,
        "native_package_manifest_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


def main() -> int:
    manifest = build_gba_package_manifest_regression_manifest()
    report = verify_gba_package_manifest_regression(manifest)
    for line in describe_gba_package_manifest_regression(report):
        print(line)
    return _local_files.finish("gba_package_manifest_regression", f"{report.matched_expected_count} of {report.expected_count} tables of the package", (), report.mismatches)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_package_manifest_regression", main))


__all__ = [
    "PACKAGE_MANIFEST_REGRESSION_VERSION", "PACKAGE_MANIFEST_STAGE_NAME", "PACKAGE_MANIFEST_QUALITY_PLAN_ITEM",
    "VALIDATION_ENTRY_COMMANDS", "ROUND_ARTIFACT_SCHEMA", "PACKAGE_REPRODUCIBILITY_SCHEMA",
    "EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES", "GbaPackageManifestRegressionReport",
    "build_script_inventory", "deterministic_scripts_zip_bytes", "build_gba_package_manifest_regression_manifest",
    "repository_files", "repository_content_faults", "entry_command_faults",
    "verify_gba_package_manifest_regression", "describe_gba_package_manifest_regression",
    "package_manifest_regression_surface",
]
