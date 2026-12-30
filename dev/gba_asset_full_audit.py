"""Aggregate audit for the extracted GBA asset package.

Run after:
    python -S gba_extract_assets.py --common-formats

This entrypoint validates the existing asset directory. It does not extract
from ROM and does not run gameplay regressions.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Callable, Sequence

import gba_asset_common_format_audit as _common
import gba_asset_source_coverage_audit as _source
import gba_asset_unclassified_scan as _unclassified
import gba_assets as _assets
import gba_local_files as _local_files


DEFAULT_ASSET_DIR = _assets.resolve_asset_dir()
DEFAULT_SCAN_MIN_ADDR = _unclassified.DEFAULT_SCAN_MIN_ADDR
LOW_ROM_POINTER_PROBE_SCAN_MIN_ADDR = 0x08000000
LOW_ROM_CODE_REGION_STOP_ADDR = DEFAULT_SCAN_MIN_ADDR

ALLOWED_UNCLASSIFIED_CLASS_MAX_COUNTS = {
    "blank_or_erased_region": 36,
    "inside_extracted_non_pointer_payload": 262,
    "thumb_code_pointer_value": 25,
    "unaligned_pointer_value": 16,
}

ALLOWED_LOW_ROM_PROBE_HIGH_CONFIDENCE_CLASS_MAX_COUNTS = {
}


def _load_manifest(asset_dir: Path) -> dict[str, Any]:
    return _local_files.pack_manifest(asset_dir)


def _write_unclassified_report(report: dict[str, Any], asset_dir: Path, out_dir: Path | None) -> tuple[Path, Path]:
    report_dir = Path(out_dir) if out_dir is not None else asset_dir / "audits"
    return _unclassified.write_unclassified_scan_report(report, report_dir)


def _unclassified_gate_problems(report: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    high_confidence_count = int(report.get("high_confidence_review_count", -1))
    if high_confidence_count != 0:
        sample = list(report.get("high_confidence_review", []) or [])[:5]
        sample_targets = [
            f"{item.get('target_addr', '')}:{item.get('classification', '')}"
            for item in sample
            if isinstance(item, dict)
        ]
        problems.append(
            "unclassified scan found high-confidence unextracted ROM targets: "
            f"{high_confidence_count} {sample_targets}"
        )

    class_counts = dict(report.get("classification_counts", {}) or {})
    allowed_classes = set(ALLOWED_UNCLASSIFIED_CLASS_MAX_COUNTS)
    unknown_classes = sorted(str(key) for key in class_counts if str(key) not in allowed_classes)
    if unknown_classes:
        problems.append(f"unclassified scan found unexpected classes: {unknown_classes}")

    for class_name, max_count in sorted(ALLOWED_UNCLASSIFIED_CLASS_MAX_COUNTS.items()):
        count = int(class_counts.get(class_name, 0))
        if count > int(max_count):
            problems.append(
                "unclassified low-confidence class count exceeded audited ceiling: "
                f"{class_name} {count} > {max_count}"
            )

    total_count = int(report.get("unclassified_unique_target_count", -1))
    total_ceiling = sum(ALLOWED_UNCLASSIFIED_CLASS_MAX_COUNTS.values())
    if total_count > total_ceiling:
        problems.append(
            "unclassified unique target count exceeded audited ceiling: "
            f"{total_count} > {total_ceiling}"
        )
    return problems


def _parse_hex_addr(value: Any) -> int:
    text = str(value)
    return int(text, 16) if text.lower().startswith("0x") else int(text)


def _emit_progress(progress: Callable[[str], None] | None, message: str) -> None:
    if progress is not None:
        progress(message)


def _high_confidence_class_counts(report: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in list(report.get("high_confidence_review", []) or []):
        if not isinstance(item, dict):
            continue
        class_name = str(item.get("classification", ""))
        counts[class_name] = counts.get(class_name, 0) + 1
    return dict(sorted(counts.items()))


def _low_rom_probe_gate_problems(report: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    high_confidence = [
        item for item in list(report.get("high_confidence_review", []) or [])
        if isinstance(item, dict)
    ]
    high_count = int(report.get("high_confidence_review_count", -1))
    if high_count != len(high_confidence):
        problems.append(
            "low-ROM probe high-confidence count does not match review list: "
            f"{high_count} != {len(high_confidence)}"
        )

    leaked_asset_region_targets = [
        str(item.get("target_addr", ""))
        for item in high_confidence
        if _parse_hex_addr(item.get("target_addr", "0")) >= int(LOW_ROM_CODE_REGION_STOP_ADDR)
    ]
    if leaked_asset_region_targets:
        problems.append(
            "low-ROM probe found high-confidence candidates at or above asset scan floor: "
            f"{leaked_asset_region_targets[:8]}"
        )
    if high_count != 0:
        sample_targets = [
            f"{item.get('target_addr', '')}:{item.get('classification', '')}"
            for item in high_confidence[:8]
        ]
        problems.append(
            "low-ROM probe found high-confidence unextracted ROM targets: "
            f"{high_count} {sample_targets}"
        )

    class_counts = _high_confidence_class_counts(report)
    allowed_classes = set(ALLOWED_LOW_ROM_PROBE_HIGH_CONFIDENCE_CLASS_MAX_COUNTS)
    unknown_classes = sorted(str(key) for key in class_counts if str(key) not in allowed_classes)
    if unknown_classes:
        problems.append(f"low-ROM probe found unexpected high-confidence classes: {unknown_classes}")
    for class_name, max_count in sorted(ALLOWED_LOW_ROM_PROBE_HIGH_CONFIDENCE_CLASS_MAX_COUNTS.items()):
        count = int(class_counts.get(class_name, 0))
        if count > int(max_count):
            problems.append(
                "low-ROM probe high-confidence class count exceeded audited ceiling: "
                f"{class_name} {count} > {max_count}"
            )

    high_count_ceiling = sum(ALLOWED_LOW_ROM_PROBE_HIGH_CONFIDENCE_CLASS_MAX_COUNTS.values())
    if high_count > high_count_ceiling:
        problems.append(
            "low-ROM probe high-confidence count exceeded audited ceiling: "
            f"{high_count} > {high_count_ceiling}"
        )
    return problems


def audit_asset_package(
    asset_dir: Path = DEFAULT_ASSET_DIR,
    *,
    rom_path: str | Path | None = None,
    scan_min_addr: int = DEFAULT_SCAN_MIN_ADDR,
    unclassified_out_dir: Path | None = None,
    progress: Callable[[str], None] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    asset_dir = Path(asset_dir)
    problems: list[str] = []
    stats: dict[str, Any] = {
        "asset_dir": str(asset_dir.resolve()),
        "unclassified_report_json": "",
        "unclassified_report_tsv": "",
        "left_out": [],
    }

    def leave_out(part: str, missing: _local_files.LocalFileMissing) -> None:
        stats["left_out"].append(_local_files.left_out(part, missing))

    try:
        manifest = _load_manifest(asset_dir)
    except _local_files.LocalFileMissing as missing:
        leave_out("the whole asset pack", missing)
        return problems, stats
    except Exception as exc:
        return [f"manifest load failed: {exc}"], stats

    stats["entry_count"] = int(manifest.get("entry_count", -1))
    stats["manifest_sha256"] = str(manifest.get("manifest_sha256", ""))

    _emit_progress(progress, "audit stage: common-format")
    try:
        common_problems = _common.audit_asset_common_formats(
            asset_dir,
            progress=lambda message: _emit_progress(progress, message),
        )
    except _local_files.LocalFileMissing as missing:
        leave_out("the common formats of the asset pack", missing)
        stats["present_file_count"], common_problems = _local_files.present_file_faults(asset_dir, manifest)
    except Exception as exc:
        common_problems = [f"common-format audit crashed: {exc}"]
    _emit_progress(progress, f"audit stage done: common-format problems={len(common_problems)}")
    if common_problems:
        problems.extend(f"common-format: {item}" for item in common_problems)
    stats["common_problem_count"] = len(common_problems)

    _emit_progress(progress, "audit stage: source-coverage")
    try:
        source_problems, source_stats = _source.audit_asset_source_coverage(asset_dir, rom_path=rom_path)
    except _local_files.LocalFileMissing as missing:
        leave_out("the sources in the ROM of the asset pack", missing)
        source_problems, source_stats = [], {}
    except Exception as exc:
        source_problems = [f"source coverage audit crashed: {exc}"]
        source_stats = {}
    _emit_progress(progress, f"audit stage done: source-coverage problems={len(source_problems)}")
    if source_problems:
        problems.extend(f"source-coverage: {item}" for item in source_problems)
    stats["source_problem_count"] = len(source_problems)
    stats["source_checks"] = int(source_stats.get("checks", -1)) if source_stats else -1
    stats["referenced_strings"] = int(source_stats.get("referenced_strings", -1)) if source_stats else -1
    stats["referenced_data_pointer_table_targets"] = (
        int(source_stats.get("referenced_data_pointer_table_targets", -1)) if source_stats else -1
    )
    stats["audio_songs"] = int(source_stats.get("audio_songs", -1)) if source_stats else -1
    stats["audio_samples"] = int(source_stats.get("audio_samples", -1)) if source_stats else -1
    stats["battle_maps"] = int(source_stats.get("battle_maps", -1)) if source_stats else -1
    stats["battle_compressed_blob_bytes"] = (
        int(source_stats.get("battle_compressed_blob_bytes", -1)) if source_stats else -1
    )
    stats["battle_terrain_compressed_blob_bytes"] = (
        int(source_stats.get("battle_terrain_compressed_blob_bytes", -1)) if source_stats else -1
    )

    _emit_progress(progress, "audit stage: unclassified-scan")
    try:
        unclassified_report = _unclassified.scan_unclassified_rom_sources(
            asset_dir,
            rom_path=rom_path,
            scan_min_addr=scan_min_addr,
        )
        json_path, tsv_path = _write_unclassified_report(unclassified_report, asset_dir, unclassified_out_dir)
        stats["unclassified_report_json"] = str(json_path.resolve())
        stats["unclassified_report_tsv"] = str(tsv_path.resolve())
        unclassified_problems = _unclassified_gate_problems(unclassified_report)
    except _local_files.LocalFileMissing as missing:
        leave_out("the pointers of the ROM beside the asset pack", missing)
        unclassified_report, unclassified_problems = {}, []
    except Exception as exc:
        unclassified_report = {}
        unclassified_problems = [f"unclassified scan crashed: {exc}"]
    _emit_progress(progress, f"audit stage done: unclassified-scan problems={len(unclassified_problems)}")
    if unclassified_problems:
        problems.extend(f"unclassified-scan: {item}" for item in unclassified_problems)
    stats["unclassified_problem_count"] = len(unclassified_problems)
    stats["unclassified_unique_target_count"] = int(unclassified_report.get("unclassified_unique_target_count", -1))
    stats["unclassified_high_confidence_review_count"] = int(
        unclassified_report.get("high_confidence_review_count", -1)
    )
    stats["unclassified_class_counts"] = dict(unclassified_report.get("classification_counts", {}) or {})

    _emit_progress(progress, "audit stage: low-rom-probe")
    try:
        low_rom_probe_report = _unclassified.scan_unclassified_rom_sources(
            asset_dir,
            rom_path=rom_path,
            scan_min_addr=LOW_ROM_POINTER_PROBE_SCAN_MIN_ADDR,
        )
        low_rom_probe_problems = _low_rom_probe_gate_problems(low_rom_probe_report)
    except _local_files.LocalFileMissing as missing:
        leave_out("the pointers of the ROM into its code", missing)
        low_rom_probe_report, low_rom_probe_problems = {}, []
    except Exception as exc:
        low_rom_probe_report = {}
        low_rom_probe_problems = [f"low-ROM pointer probe crashed: {exc}"]
    _emit_progress(progress, f"audit stage done: low-rom-probe problems={len(low_rom_probe_problems)}")
    if low_rom_probe_problems:
        problems.extend(f"low-rom-probe: {item}" for item in low_rom_probe_problems)
    stats["low_rom_probe_problem_count"] = len(low_rom_probe_problems)
    stats["low_rom_probe_unique_target_count"] = int(
        low_rom_probe_report.get("unclassified_unique_target_count", -1)
    )
    stats["low_rom_probe_high_confidence_review_count"] = int(
        low_rom_probe_report.get("high_confidence_review_count", -1)
    )
    stats["low_rom_probe_class_counts"] = dict(low_rom_probe_report.get("classification_counts", {}) or {})
    stats["low_rom_probe_high_confidence_class_counts"] = _high_confidence_class_counts(low_rom_probe_report)
    low_rom_high = [
        item for item in list(low_rom_probe_report.get("high_confidence_review", []) or [])
        if isinstance(item, dict)
    ]
    stats["low_rom_probe_high_confidence_max_target"] = (
        f"0x{max(_parse_hex_addr(item.get('target_addr', '0')) for item in low_rom_high):08X}"
        if low_rom_high else ""
    )
    return problems, stats


def _parse_int(text: str) -> int:
    value = str(text).strip()
    return int(value, 16) if value.lower().startswith("0x") else int(value)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the full extracted GBA asset package audit.")
    parser.add_argument("--asset-dir", default=str(DEFAULT_ASSET_DIR), help="Extracted asset directory to audit.")
    parser.add_argument("--rom", dest="rom_path", default=None, help="Path to Sangokushi (Japan).gba. Uses local search when omitted.")
    parser.add_argument("--scan-min-addr", default=f"0x{DEFAULT_SCAN_MIN_ADDR:08X}", help="Minimum ROM target address for unclassified pointer scan.")
    parser.add_argument("--unclassified-out-dir", default="", help="Unclassified report directory. Defaults to <asset-dir>/audits.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    asset_dir = Path(args.asset_dir)
    out_dir = Path(args.unclassified_out_dir) if str(args.unclassified_out_dir) else None
    problems, stats = audit_asset_package(
        asset_dir,
        rom_path=args.rom_path,
        scan_min_addr=_parse_int(str(args.scan_min_addr)),
        unclassified_out_dir=out_dir,
        progress=lambda message: print(message, flush=True),
    )

    if problems or stats["left_out"]:
        print(f"asset_dir={stats.get('asset_dir', str(asset_dir.resolve()))}")
        print(f"entries={stats.get('entry_count', -1)} manifest_sha256={stats.get('manifest_sha256', '')}")
        done = [f"{stats['present_file_count']} files by size and SHA-256"] if "present_file_count" in stats else []
        left = {str(line).partition(";")[0] for line in stats["left_out"]}
        done += [part for part in ("the common formats of the asset pack", "the sources in the ROM of the asset pack", "the pointers of the ROM beside the asset pack",
                                   "the pointers of the ROM into its code") if part not in left and "the whole asset pack" not in left]
        return _local_files.finish("gba_asset_full_audit", ", ".join(done), stats["left_out"], problems)

    print(f"asset_dir={stats['asset_dir']}")
    print(f"entries={stats['entry_count']} manifest_sha256={stats['manifest_sha256']}")
    print(
        "source_checks={source_checks} referenced_strings={referenced_strings} "
        "referenced_data_pointer_table_targets={referenced_data_pointer_table_targets} "
        "audio_songs={audio_songs} audio_samples={audio_samples} battle_maps={battle_maps}".format(**stats)
    )
    print(
        "compressed_blob_bytes battle={battle_compressed_blob_bytes} "
        "battle_terrain={battle_terrain_compressed_blob_bytes}".format(**stats)
    )
    print(
        "unclassified_unique_targets={unclassified_unique_target_count} "
        "high_confidence_review={unclassified_high_confidence_review_count} "
        "class_counts={unclassified_class_counts}".format(**stats)
    )
    print(
        "low_rom_probe_unique_targets={low_rom_probe_unique_target_count} "
        "high_confidence_review={low_rom_probe_high_confidence_review_count} "
        "max_high_confidence_target={low_rom_probe_high_confidence_max_target} "
        "class_counts={low_rom_probe_class_counts} "
        "high_confidence_class_counts={low_rom_probe_high_confidence_class_counts}".format(**stats)
    )
    print(f"unclassified_report_json={stats['unclassified_report_json']}")
    print(f"unclassified_report_tsv={stats['unclassified_report_tsv']}")
    return _local_files.finish(
        "gba_asset_full_audit", f"{stats['entry_count']} files of the asset pack, {stats['source_checks']} comparisons with the ROM, two scans of its pointers", (), ())


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_asset_full_audit", main))
