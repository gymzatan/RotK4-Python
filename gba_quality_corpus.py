"""Quality corpus for the GBA Sangokushi IV reconstruction.

This corpus protects deterministic ROM-backed outputs and byte-runtime products.
What of the reconstruction is open stands in the boundary ledger, not here.

An entry that needs the ROM or the asset pack is left out by name when the file is
not there; the others are checked, and the exit code says that something is left out.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import json
import os

import gba_local_files as _local_files

import gba_battle_rom as _battle_rom
import gba_rom_integrity as _rom_integrity
import gba_battle_resource_regression as _battle_resource_regression
import gba_static_data_regression as _static_data_regression
import gba_command_surface_regression as _command_surface_regression
import gba_source_entrypoint_regression as _source_entrypoint_regression
import gba_text_message_regression as _text_message_regression
import gba_scenario_regression as _scenario_regression
import gba_battle_ai_regression as _battle_ai_regression
import gba_performance_regression as _performance_regression
import gba_package_manifest_regression as _package_manifest_regression
import gba_manual_parity_regression as _manual_parity_regression

QUALITY_CORPUS_SCHEMA_VERSION = 20
QUALITY_CORPUS_STAGE_NAME = "post_boundary_quality_corpus_v20"


@dataclass(frozen=True)
class GbaQualityCorpusEntry:
    name: str
    kind: str
    size: int
    sha256_hex: str
    metadata: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": str(self.name),
            "kind": str(self.kind),
            "size": int(self.size),
            "sha256_hex": str(self.sha256_hex),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class GbaQualityCorpusReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]
    left_out: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# Golden entries are intentionally few and high-value.  They cover:
# - exact custom battle-resource decompressor;
# - command-label atlas output;
# - terrain-grid resource unpacker, including the 0x1A mode special case;
# - visual/background resource family. The extracted asset pack holds the battle-map
#   aggregates, so they need no ROM.
EXPECTED_ROM_BACKED_ENTRY_HASHES: dict[str, tuple[int, str]] = {
    "battle_command_label_atlas": (0x21C0, "86aa26d797c3b893093dcde8fd6d1e8a461965905fa9178a08d0d0f9307271aa"),
    "battle_resource_001C": (0x0C00, "9e7ad0346f12b0421ef3e860fbf0fcc5cb3c4a1fb286725c207a16691ebdd6b8"),
    "battle_resource_001D": (0x0C00, "41e358abb4f848cc2fa73a6a3674bc5159a9b984f7d7b711a25e614380fa518b"),
    "battle_resource_001E": (0x0800, "14a82e24f2d6d390a1a0acac5836283013e5fb64bd318f0068ded833bff6ea03"),
    "battle_resource_001F": (0x0580, "49ebeeba27297a9cc44bdfdcad063fd0d2e30e06a19fdc9f832a638b5ef24c52"),
    "terrain_low_m00_mode0": (0x00DC, "4d6edb58899dcdd58eb8b80b550970ca3c3779559092bf1c3f8e59100f5d978d"),
    "terrain_low_m1A_mode1": (0x00DC, "7d1add90061a75a3ba68b1c103173454ca7136719e903dda032a66d6c9536f4a"),
    "visual_m00_mode0": (0x0DC0, "ce0a6a73d029d919333d68054045050c6877e9c39d33d4f427a2bedad606eb67"),
}
EXPECTED_ROM_BACKED_ENTRY_HASHES.update(_scenario_regression.EXPECTED_SCENARIO_RUNTIME_HASHES)
for _agg_name, (_agg_size, _agg_hash) in _battle_resource_regression.EXPECTED_BATTLE_MAP_AGGREGATE_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"battle_map_{_agg_name}"] = (_agg_size, _agg_hash)

for _static_name, (_static_size, _static_hash) in _static_data_regression.EXPECTED_STATIC_DATA_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"static_data_{_static_name}"] = (_static_size, _static_hash)

for _command_name, (_command_size, _command_hash) in _command_surface_regression.EXPECTED_COMMAND_SURFACE_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"command_surface_{_command_name}"] = (_command_size, _command_hash)

for _text_name, (_text_size, _text_hash) in _text_message_regression.EXPECTED_TEXT_MESSAGE_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"text_message_{_text_name}"] = (_text_size, _text_hash)

EXPECTED_SOURCE_ONLY_ENTRY_HASHES: dict[str, tuple[int, str]] = {
}
for _src_name, (_src_size, _src_hash) in _source_entrypoint_regression.EXPECTED_SOURCE_ENTRYPOINT_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"source_entrypoint_{_src_name}"] = (_src_size, _src_hash)

for _battle_ai_name, (_battle_ai_size, _battle_ai_hash) in _battle_ai_regression.EXPECTED_BATTLE_AI_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"battle_ai_{_battle_ai_name}"] = (_battle_ai_size, _battle_ai_hash)

for _perf_name, (_perf_size, _perf_hash) in _performance_regression.EXPECTED_PERFORMANCE_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"performance_{_perf_name}"] = (_perf_size, _perf_hash)

for _pkg_name, (_pkg_size, _pkg_hash) in _package_manifest_regression.EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"package_manifest_{_pkg_name}"] = (_pkg_size, _pkg_hash)

for _manual_name, (_manual_size, _manual_hash) in _manual_parity_regression.EXPECTED_MANUAL_PARITY_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"manual_parity_{_manual_name}"] = (_manual_size, _manual_hash)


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


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaQualityCorpusEntry:
    raw = bytes(payload)
    return GbaQualityCorpusEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _stable_json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(_json_safe(dict(payload)), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _command_label_atlas_entry(rom: bytes | None) -> GbaQualityCorpusEntry:
    return _entry(
        "battle_command_label_atlas",
        "battle_resource",
        _battle_rom.read_gba_battle_command_label_atlas(rom),
        resource_index="0xA803",
        expected_size=0x21C0,
    )


def _battle_resource_entry(idx: int, rom: bytes | None) -> GbaQualityCorpusEntry:
    return _entry(
        f"battle_resource_{idx:04X}",
        "battle_resource",
        _battle_rom.decompress_battle_resource_exact(idx, rom=rom),
        resource_index=idx,
    )


def _terrain_entry(map_class: int, mode_flag: int, rom: bytes | None) -> GbaQualityCorpusEntry:
    layers = _battle_rom.load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=rom)
    return _entry(
        f"terrain_low_m{map_class:02X}_mode{mode_flag}",
        "terrain_low_layer",
        layers.low_layer,
        map_class=map_class,
        mode_flag=mode_flag,
        summary=layers.summary(),
    )


def _visual_entry(rom: bytes | None) -> GbaQualityCorpusEntry:
    return _entry(
        "visual_m00_mode0",
        "battle_visual_resource",
        _battle_rom.decompress_gba_battle_visual_resource(map_class=0, mode_flag=0, rom=rom),
        map_class=0,
        mode_flag=0,
        summary=_battle_rom.gba_battle_visual_resource_summary(map_class=0, mode_flag=0, rom=rom),
    )


def _regression_entries(prefix: str, kind: str, manifest: Mapping[str, Any]) -> list[GbaQualityCorpusEntry]:
    """The entries of one of the regressions that need local files."""
    return [GbaQualityCorpusEntry(
        name=f"{prefix}_{entry['name']}",
        kind=str(entry.get("kind", kind)),
        size=int(entry["size"]),
        sha256_hex=str(entry["sha256_hex"]),
        metadata={f"{prefix}_regression_manifest_sha256": manifest["manifest_sha256"], **dict(entry.get("metadata", {}) or {})},
    ) for entry in manifest["entries"]]


def _battle_map_entries(manifest: Mapping[str, Any]) -> list[GbaQualityCorpusEntry]:
    return [GbaQualityCorpusEntry(
        name=f"battle_map_{name}",
        kind="battle_map_resource_aggregate",
        size=int(aggregate["size"]),
        sha256_hex=str(aggregate["sha256_hex"]),
        metadata={
            "battle_resource_regression_manifest_sha256": manifest["manifest_sha256"],
            "entry_count": manifest["entry_count"],
            "family_counts": manifest["family_counts"],
            "visual_size_histogram": manifest["visual_size_histogram"],
        },
    ) for name, aggregate in manifest["aggregates"].items()]


def build_gba_quality_corpus() -> dict[str, Any]:
    """Build the current deterministic quality corpus.

    The returned dict is JSON-safe and includes a corpus-level SHA-256 over all
    entries.  An entry whose local file is missing is not in it; ``left_out``
    says why, and ``without`` holds the names that are not there.
    """
    entries: list[GbaQualityCorpusEntry] = []
    left: list[_local_files.LeftOut] = []
    without: list[str] = []
    faults: list[str] = []
    rom = _rom_integrity.load_gba_rom_bytes()  # without the ROM the readers take the asset pack

    for name, build, which in (
        ("battle_command_label_atlas", _command_label_atlas_entry, ()),
        *((f"battle_resource_{idx:04X}", _battle_resource_entry, (idx,)) for idx in (0x1C, 0x1D, 0x1E, 0x1F)),
        ("terrain_low_m00_mode0", _terrain_entry, (0x00, 0)),
        ("terrain_low_m1A_mode1", _terrain_entry, (0x1A, 1)),
        ("visual_m00_mode0", _visual_entry, ()),
    ):
        try:
            entries.append(build(*which, rom))
        except _local_files.LocalFileMissing as missing:
            left.append(_local_files.left_out(name, missing))
            without.append(name)
    for scenario_entry in _scenario_regression.build_gba_scenario_runtime_entries():
        entries.append(GbaQualityCorpusEntry(
            name=scenario_entry.name,
            kind=scenario_entry.kind,
            size=scenario_entry.size,
            sha256_hex=scenario_entry.sha256_hex,
            metadata={
                "scenario_id": scenario_entry.scenario_id,
                "section": scenario_entry.section,
                **dict(scenario_entry.metadata),
            },
        ))
    battle_manifest = _battle_resource_regression.build_gba_battle_resource_regression_manifest()
    static_manifest = _static_data_regression.build_gba_static_data_regression_manifest()
    command_manifest = _command_surface_regression.build_gba_command_surface_regression_manifest()
    text_manifest = _text_message_regression.build_gba_text_message_regression_manifest()
    entries.extend(_battle_map_entries(battle_manifest))
    entries.extend(_regression_entries("static_data", "static_data", static_manifest))
    entries.extend(_regression_entries("command_surface", "command_surface", command_manifest))
    entries.extend(_regression_entries("text_message", "text_message_regression", text_manifest))
    for prefix, manifest, expected in (
        ("battle_map", battle_manifest, _battle_resource_regression.EXPECTED_BATTLE_MAP_AGGREGATE_HASHES),
        ("static_data", static_manifest, _static_data_regression.EXPECTED_STATIC_DATA_HASHES),
        ("command_surface", command_manifest, _command_surface_regression.EXPECTED_COMMAND_SURFACE_HASHES),
        ("text_message", text_manifest, _text_message_regression.EXPECTED_TEXT_MESSAGE_HASHES),
    ):
        left.extend(manifest["left_out"])
        parts = [line.split(";")[0].split(",")[0] for line in manifest["left_out"]]
        whole = bool(parts) and not manifest["entries"]
        without.extend(f"{prefix}_{name}" for name in expected if whole or any(name == part or name.startswith(f"{part}_") for part in parts))
    # The entries above hold only sums over all maps; a map or a text that differs is a fault whatever else is missing.
    faults.extend(_battle_resource_regression.verify_gba_battle_resource_regression(battle_manifest).mismatches)
    faults.extend(_text_message_regression.verify_gba_text_message_regression(text_manifest).mismatches)

    # Avoid recursive entrypoint execution when the source-only regression itself
    # launches this script as a child entrypoint.  Normal corpus/audit runs still
    # include the source-entrypoint matrix below.
    if not os.environ.get(_source_entrypoint_regression.SOURCE_ENTRYPOINT_CHILD_ENV):
        source_manifest = _source_entrypoint_regression.build_gba_source_entrypoint_regression_manifest()
        for source_entry in tuple(source_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
            if not isinstance(source_entry, Mapping):
                continue
            entries.append(GbaQualityCorpusEntry(
                name=f"source_entrypoint_{source_entry.get('name', '')}",
                kind=str(source_entry.get("kind", "source_only_import_entrypoint_matrix")),
                size=int(source_entry.get("size", 0)),
                sha256_hex=str(source_entry.get("sha256_hex", "")),
                metadata={
                    "source_entrypoint_regression_manifest_sha256": source_manifest.get("manifest_sha256", ""),
                    "source_entrypoint_script_count": source_manifest.get("script_count", 0),
                    **dict(source_entry.get("metadata", {}) or {}),
                },
            ))

    battle_ai_manifest = _battle_ai_regression.build_gba_battle_ai_regression_manifest(root=Path(__file__).resolve().parent)
    for battle_ai_entry in tuple(battle_ai_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(battle_ai_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"battle_ai_{battle_ai_entry.get('name', '')}",
            kind=str(battle_ai_entry.get("kind", "battle_ai_tactical_scenario_corpus")),
            size=int(battle_ai_entry.get("size", 0)),
            sha256_hex=str(battle_ai_entry.get("sha256_hex", "")),
            metadata={
                "battle_ai_regression_manifest_sha256": battle_ai_manifest.get("manifest_sha256", ""),
                "battle_ai_command_case_count": battle_ai_manifest.get("command_case_count", 0),
                "battle_ai_ok_command_case_count": battle_ai_manifest.get("ok_command_case_count", 0),
                "battle_ai_scene_action_count": battle_ai_manifest.get("scene_action_count", 0),
                "battle_ai_scene_attack_count": battle_ai_manifest.get("scene_attack_count", 0),
                **dict(battle_ai_entry.get("metadata", {}) or {}),
            },
        ))

    performance_manifest = _performance_regression.build_gba_performance_regression_manifest(root=Path(__file__).resolve().parent, run_probes=False)
    for perf_entry in tuple(performance_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(perf_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"performance_{perf_entry.get('name', '')}",
            kind=str(perf_entry.get("kind", "performance_timeout_regression")),
            size=int(perf_entry.get("size", 0)),
            sha256_hex=str(perf_entry.get("sha256_hex", "")),
            metadata={
                "performance_regression_manifest_sha256": performance_manifest.get("manifest_sha256", ""),
                "performance_probe_count": performance_manifest.get("probe_count", 0),
                "performance_probe_mode": performance_manifest.get("probe_mode", ""),
                **dict(perf_entry.get("metadata", {}) or {}),
            },
        ))

    package_manifest = _package_manifest_regression.build_gba_package_manifest_regression_manifest(root=Path(__file__).resolve().parent)
    for pkg_entry in tuple(package_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(pkg_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"package_manifest_{pkg_entry.get('name', '')}",
            kind=str(pkg_entry.get("kind", "package_reproducibility_manifest")),
            size=int(pkg_entry.get("size", 0)),
            sha256_hex=str(pkg_entry.get("sha256_hex", "")),
            metadata={
                "package_manifest_sha256": package_manifest.get("manifest_sha256", ""),
                "package_script_count": package_manifest.get("script_count", 0),
                "deterministic_zip_size": package_manifest.get("deterministic_zip_size", 0),
                "deterministic_zip_sha256": package_manifest.get("deterministic_zip_sha256", ""),
                **dict(pkg_entry.get("metadata", {}) or {}),
            },
        ))

    manual_manifest = _manual_parity_regression.build_gba_manual_parity_regression_manifest(root=Path(__file__).resolve().parent)
    for manual_entry in tuple(manual_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(manual_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"manual_parity_{manual_entry.get('name', '')}",
            kind=str(manual_entry.get("kind", "manual_parity_matrix")),
            size=int(manual_entry.get("size", 0)),
            sha256_hex=str(manual_entry.get("sha256_hex", "")),
            metadata={
                "manual_parity_manifest_sha256": manual_manifest.get("manifest_sha256", ""),
                "manual_parity_row_count": dict(manual_manifest.get("coverage_summary", {}) or {}).get("row_count", 0),
                "manual_parity_feature_group_count": dict(manual_manifest.get("coverage_summary", {}) or {}).get("feature_group_count", 0),
                "manual_parity_fixture_link_count": dict(manual_manifest.get("coverage_summary", {}) or {}).get("fixture_link_count", 0),
                **dict(manual_entry.get("metadata", {}) or {}),
            },
        ))

    entry_dicts = [entry.as_dict() for entry in entries]
    body = {
        "schema_version": QUALITY_CORPUS_SCHEMA_VERSION,
        "stage_name": QUALITY_CORPUS_STAGE_NAME,
        "rom_available": rom is not None,
        "left_out": tuple(left),
        "without": tuple(without),
        "faults": tuple(faults),
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_rom_backed_entry_count": len(EXPECTED_ROM_BACKED_ENTRY_HASHES),
        "expected_source_only_entry_count": len(EXPECTED_SOURCE_ONLY_ENTRY_HASHES),
    }
    body["corpus_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
    return body


def verify_gba_quality_corpus(corpus: Mapping[str, Any] | None = None) -> GbaQualityCorpusReport:
    """Verify corpus hashes against the current build and golden ROM hashes."""
    data = build_gba_quality_corpus() if corpus is None else dict(corpus)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    left = tuple(data["left_out"])
    without = tuple(data["without"])
    mismatches = list(data["faults"])
    matched = 0

    for name, (expected_size, expected_hash) in EXPECTED_ROM_BACKED_ENTRY_HASHES.items():
        entry = entries.get(name)
        if entry is None and name in without:
            continue
        if entry is None:
            mismatches.append(f"{name}: missing from corpus")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(entry.get('size', -1)):X}")
        if str(entry.get("sha256_hex", "")) != expected_hash:
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1

    # Source-only structural and hash checks.  When this script is being
    # executed as a child of the source-entrypoint regression, skip that one
    # recursive fixture family so the entrypoint matrix can test this script
    # without re-launching itself.
    skip_source_entrypoint_family = bool(os.environ.get(_source_entrypoint_regression.SOURCE_ENTRYPOINT_CHILD_ENV))
    for name, (expected_size, expected_hash) in EXPECTED_SOURCE_ONLY_ENTRY_HASHES.items():
        if skip_source_entrypoint_family and name.startswith("source_entrypoint_"):
            continue
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(expected_size) > 0 and int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if expected_hash and str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")

    return GbaQualityCorpusReport(
        ok=not mismatches,
        available=not left,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_ROM_BACKED_ENTRY_HASHES),
        mismatches=tuple(mismatches),
        left_out=left,
    )


def describe_gba_quality_corpus(report_or_corpus: GbaQualityCorpusReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_corpus is None:
        corpus = build_gba_quality_corpus()
        report = verify_gba_quality_corpus(corpus)
    elif isinstance(report_or_corpus, GbaQualityCorpusReport):
        report = report_or_corpus
        corpus = {}
    else:
        corpus = dict(report_or_corpus)
        report = verify_gba_quality_corpus(corpus)
    lines = [
        f"GBA quality corpus v{QUALITY_CORPUS_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    lines.append(f"  corpus_sha256={corpus.get('corpus_sha256', '')}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def quality_corpus_surface() -> dict[str, Any]:
    rom_available = _rom_integrity.load_gba_rom_bytes() is not None
    return {
        "schema_version": QUALITY_CORPUS_SCHEMA_VERSION,
        "stage_name": QUALITY_CORPUS_STAGE_NAME,
        "rom_available": bool(rom_available),
        "expected_rom_backed_entry_count": len(EXPECTED_ROM_BACKED_ENTRY_HASHES),
        "expected_source_only_entry_count": len(EXPECTED_SOURCE_ONLY_ENTRY_HASHES),
        "source_entrypoint_regression_modeled": True,
        "text_message_font_regression_modeled": True,
        "battle_ai_tactical_scenario_corpus_modeled": True,
        "performance_timeout_regression_modeled": True,
        "package_reproducibility_manifest_modeled": True,
        "manual_parity_matrix_modeled": True,
        "quality_corpus_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


def main() -> int:
    corpus = build_gba_quality_corpus()
    report = verify_gba_quality_corpus(corpus)
    for line in describe_gba_quality_corpus(corpus):
        print(line)
    return _local_files.finish(
        "gba_quality_corpus", f"{report.entry_count} entries, {report.matched_expected_count} of {report.expected_count} hashes of the ROM's data",
        report.left_out, report.mismatches)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_quality_corpus", main))


__all__ = [
    "QUALITY_CORPUS_SCHEMA_VERSION", "QUALITY_CORPUS_STAGE_NAME",
    "EXPECTED_ROM_BACKED_ENTRY_HASHES", "EXPECTED_SOURCE_ONLY_ENTRY_HASHES", "GbaQualityCorpusEntry", "GbaQualityCorpusReport",
    "build_gba_quality_corpus", "verify_gba_quality_corpus", "describe_gba_quality_corpus",
    "quality_corpus_surface",
]
