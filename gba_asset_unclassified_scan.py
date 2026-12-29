"""Scan for ROM pointer targets outside the extracted asset ranges.

Run after:
    python -S gba_extract_assets.py --common-formats

The output is an investigation aid under ``gba_extracted_assets/audits/``.  It
does not prove completeness by itself; it narrows the remaining unknown space
for follow-up extraction work.
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Sequence

import gba_battle_rom as _battle_rom
import gba_assets as _assets
import gba_extract_assets as _extract
import gba_local_files as _local_files
import gba_rom_integrity as _rom_integrity


DEFAULT_ASSET_DIR = _assets.resolve_asset_dir()
DEFAULT_SCAN_MIN_ADDR = 0x080D0000


_ADDRESS_METADATA_KEYS = (
    "source_addr",
    "resource_addr",
    "palette_addr",
    "addr",
    "table_addr",
    "header_addr",
    "track_addr",
    "sample_addr",
    "tone_bank_addr",
    "glyph_table_addr",
    "code_table_addr",
    "map_resource_addr",
    "tile_resource_addr",
)

_ROM_SOURCE_PATH_SUFFIXES = (
    ".bin",
    ".4bpp.bin",
    ".bgr555.bin",
    ".pcm8s.bin",
    ".gba_wave.bin",
    ".portrait.bin",
    ".u16le.bin",
    ".bgmap.bin",
)

_NON_POINTER_PAYLOAD_SOURCE_KINDS = frozenset((
    "audio_pcm8_signed_sample",
    "audio_song_track",
    "battle_resource_compressed_stream",
    "battle_terrain_resource_compressed_stream",
    "face_portrait_palette_bgr555",
    "main_text_glyph_4bpp",
    "native_direct_palette_load_bgr555",
    "native_direct_tile_load_4bpp",
    "native_pointer_table_combined_palette_bgr555",
    "native_pointer_table_palette_window_bgr555",
    "native_pointer_table_resource",
    "native_tilemap_copy_bgmap",
    "native_tilemap_copy_tile_source_4bpp",
    "referenced_4bpp_resource",
    "referenced_bgr555_palette_container_palette_bgr555",
    "referenced_bgr555_palette_container_pointer_table",
    "referenced_bgr555_pointer_table_palette_bgr555",
    "referenced_bgr555_variable_pointer_table_palette_bgr555",
))


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _parse_hex_int(value: Any) -> int | None:
    if isinstance(value, int):
        return int(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return int(value, 16) if value.lower().startswith("0x") else int(value)
    except ValueError:
        return None


def _rom_addr_text(value: int) -> str:
    return f"0x{value:08X}"


def _tsv_cell(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict, tuple)) else str(value)
    return text.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n")


def _write_tsv(path: Path, rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> None:
    lines = ["\t".join(columns)]
    for row in rows:
        lines.append("\t".join(_tsv_cell(row.get(column, "")) for column in columns))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _metadata_range_size(entry: dict[str, Any], key: str, addr: int) -> int:
    metadata = dict(entry.get("metadata", {}) or {})
    file_size = int(entry.get("size", 0))
    path = str(entry.get("path", ""))
    if not path.endswith(_ROM_SOURCE_PATH_SUFFIXES):
        return 0
    if key == "table_addr" and not (
        ("record_count" in metadata and "stride" in metadata)
        or "pointer_count" in metadata
        or ("resource_count" in metadata and "stride" in metadata)
    ):
        return 0
    if key == "addr" and "byte_len" in metadata:
        return int(metadata["byte_len"])
    if "record_count" in metadata and "stride" in metadata:
        return int(metadata["record_count"]) * int(metadata["stride"])
    if "pointer_count" in metadata and "stride" in metadata:
        return int(metadata["pointer_count"]) * int(metadata["stride"])
    if "pointer_count" in metadata:
        return int(metadata["pointer_count"]) * 4
    if "resource_count" in metadata and "stride" in metadata:
        return int(metadata["resource_count"]) * int(metadata["stride"])
    if "color_count" in metadata and str(entry.get("path", "")).endswith(".bgr555.bin"):
        return int(metadata["color_count"]) * 2
    if "glyph_count" in metadata and "glyph_record_size" in metadata:
        return int(metadata["glyph_count"]) * int(metadata["glyph_record_size"])
    if "glyph_count" in metadata and "record_size" in metadata:
        return int(metadata["glyph_count"]) * int(metadata["record_size"])
    if "tile_count" in metadata and str(entry.get("path", "")).endswith(".4bpp.bin"):
        return int(metadata["tile_count"]) * _battle_rom.GBA_4BPP_TILE_BYTES
    if "tile_count" in metadata and int(metadata.get("bits_per_pixel", 0)) == 8:
        return int(metadata["tile_count"]) * 0x40
    if "byte_count" in metadata:
        return int(metadata["byte_count"])
    if "sample_size" in metadata and str(entry.get("path", "")).endswith(".pcm8s.bin"):
        return int(metadata["sample_size"])
    if file_size > 0:
        return file_size
    return 0


def _covered_ranges_from_manifest(manifest: dict[str, Any], rom_size: int) -> list[dict[str, Any]]:
    base = _rom_integrity.GBA_ROM_BASE
    ranges: list[dict[str, Any]] = []
    for entry in list(manifest.get("entries", []) or []):
        if not isinstance(entry, dict):
            continue
        metadata = dict(entry.get("metadata", {}) or {})
        starts: list[tuple[str, int]] = []
        for key in _ADDRESS_METADATA_KEYS:
            value = _parse_hex_int(metadata.get(key))
            if value is not None:
                starts.append((key, value))
        offset = _parse_hex_int(metadata.get("offset"))
        if offset is not None:
            starts.append(("offset_as_rom_addr", base + offset))
        for key, start in starts:
            if not (base <= start < base + rom_size):
                continue
            size = _metadata_range_size(entry, key, start)
            if size <= 0 or size > 0x200000:
                continue
            stop = min(base + rom_size, start + size)
            if stop <= start:
                continue
            ranges.append({
                "start": start,
                "stop": stop,
                "path": str(entry.get("path", "")),
                "kind": str(entry.get("kind", "")),
                "metadata_key": key,
            })
    return ranges


def _merge_ranges(ranges: Iterable[dict[str, Any]]) -> list[tuple[int, int]]:
    pairs = sorted((int(item["start"]), int(item["stop"])) for item in ranges if int(item["stop"]) > int(item["start"]))
    merged: list[list[int]] = []
    for start, stop in pairs:
        if not merged or start > merged[-1][1]:
            merged.append([start, stop])
        else:
            merged[-1][1] = max(merged[-1][1], stop)
    return [(start, stop) for start, stop in merged]


def _range_contains(merged_ranges: Sequence[tuple[int, int]], value: int) -> bool:
    target = value
    for start, stop in merged_ranges:
        if start <= target < stop:
            return True
        if start > target:
            return False
    return False


def _source_context_for_addr(ranges: Sequence[dict[str, Any]], source_addr: int) -> dict[str, Any]:
    target = source_addr
    hits = [
        item for item in ranges
        if int(item["start"]) <= target < int(item["stop"])
    ]
    if not hits:
        return {
            "source_addr": _rom_addr_text(target),
            "source_kind": "",
            "source_path": "",
            "source_range": "",
        }
    hit = min(hits, key=lambda item: (int(item["stop"]) - int(item["start"]), str(item.get("path", ""))))
    return {
        "source_addr": _rom_addr_text(target),
        "source_kind": str(hit.get("kind", "")),
        "source_path": str(hit.get("path", "")),
        "source_range": f"{_rom_addr_text(int(hit['start']))}..{_rom_addr_text(int(hit['stop']))}",
    }


def _decode_possible_cp932(raw: bytes, target_addr: int) -> tuple[bool, str]:
    stop = raw.find(b"\x00", 0, min(len(raw), 160))
    if stop < 0:
        return False, ""
    candidate = raw[:stop]
    if not candidate:
        return False, ""
    for encoding in ("cp932", "ascii"):
        try:
            text = candidate.decode(encoding)
        except UnicodeDecodeError:
            continue
        if _readable_text(text, target_addr=target_addr):
            return True, text
    return False, ""


def _readable_text(text: str, *, target_addr: int) -> bool:
    stripped = text.strip()
    if len(stripped) < 1:
        return False
    meaningful = 0
    has_non_ascii = False
    has_format_token = False
    for ch in text:
        if ch in "\n\r\t\x1b":
            continue
        if unicodedata.category(ch)[0] == "C":
            return False
        if ord(ch) > 0x7F:
            has_non_ascii = True
        if ch == "%":
            has_format_token = True
        if ord(ch) > 0x7F or ch.isalnum() or ch in "%？。、！・ー()[]/+-_=<>:;":
            meaningful += 1
    if len(stripped) >= 2:
        return meaningful >= 3 or (meaningful >= 2 and (has_non_ascii or has_format_token))
    return target_addr < _extract.GBA_REFERENCED_SHORT_TEXT_ADDR_MAX and has_non_ascii and meaningful >= 1


def _pointer_table_like(raw: bytes, *, min_addr: int, max_addr: int) -> bool:
    if len(raw) < 16:
        return False
    count = 0
    for offset in range(0, min(len(raw), 32), 4):
        value = int.from_bytes(raw[offset:offset + 4], "little")
        if min_addr <= value < max_addr:
            count += 1
    return count >= 3


def _low_rom_code_pointer_table_like(raw: bytes) -> bool:
    base = int(_rom_integrity.GBA_ROM_BASE)
    if len(raw) < 16:
        return False
    count = 0
    for offset in range(0, min(len(raw), 32), 4):
        value = int.from_bytes(raw[offset:offset + 4], "little")
        if base <= value < DEFAULT_SCAN_MIN_ADDR:
            count += 1
    return count >= 3


def _candidate_class(raw: bytes, target_addr: int, *, scan_min_addr: int, rom_end_addr: int) -> tuple[str, str]:
    if all(value == 0xFF for value in raw[:32]) or all(value == 0x00 for value in raw[:32]):
        return "blank_or_erased_region", ""
    if target_addr >= _battle_rom.GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR:
        return "inside_large_compressed_resource_blob", ""
    if target_addr >= _battle_rom.GBA_BATTLE_RESOURCE_BLOB_ADDR:
        return "inside_battle_resource_blob", ""
    if target_addr % 4:
        return "unaligned_pointer_value", ""
    if scan_min_addr < DEFAULT_SCAN_MIN_ADDR and target_addr < DEFAULT_SCAN_MIN_ADDR:
        if _low_rom_code_pointer_table_like(raw):
            return "low_rom_code_pointer_table", ""
        return "low_rom_code_or_literal", ""
    text_like, text = _decode_possible_cp932(raw, target_addr)
    if text_like:
        return "cp932_or_ascii_text_candidate", text[:80]
    if _pointer_table_like(raw, min_addr=scan_min_addr, max_addr=rom_end_addr):
        return "rom_pointer_table_candidate", ""
    return "aligned_data_candidate", ""


def _thumb_function_pointer_preview(rom: bytes, target_addr: int) -> str:
    base = _rom_integrity.GBA_ROM_BASE
    aligned_addr = target_addr & ~1
    offset = aligned_addr - base
    if target_addr % 2 != 1 or offset < 0 or offset + 2 > len(rom):
        return ""
    first_halfword = int.from_bytes(rom[offset:offset + 2], "little")
    if 0xB400 <= first_halfword <= 0xB5FF:
        return f"thumb_entry={_rom_addr_text(aligned_addr)} first_halfword=0x{first_halfword:04X}"
    return ""


def _all_sources_are_extracted_non_pointer_payloads(source_contexts: Sequence[dict[str, Any]]) -> bool:
    if not source_contexts:
        return False
    kinds = [str(item.get("source_kind", "")) for item in source_contexts]
    return all(kind in _NON_POINTER_PAYLOAD_SOURCE_KINDS for kind in kinds)


def scan_unclassified_rom_sources(
    asset_dir: Path = DEFAULT_ASSET_DIR,
    *,
    rom_path: str | Path | None = None,
    scan_min_addr: int = DEFAULT_SCAN_MIN_ADDR,
) -> dict[str, Any]:
    asset_dir = Path(asset_dir)
    manifest = _local_files.pack_manifest(asset_dir)
    rom = _rom_integrity.load_gba_rom_bytes(rom_path)
    if rom is None:
        raise _local_files.rom_missing(rom_path)
    rom = bytes(rom)
    base = _rom_integrity.GBA_ROM_BASE
    rom_end = base + len(rom)

    covered_ranges = _covered_ranges_from_manifest(manifest, len(rom))
    merged_ranges = _merge_ranges(covered_ranges)
    target_sources: dict[int, list[int]] = {}
    pointer_count = 0
    for source_offset in range(0, len(rom) - 3, 4):
        target_addr = int.from_bytes(rom[source_offset:source_offset + 4], "little")
        if scan_min_addr <= target_addr < rom_end:
            pointer_count += 1
            if not _range_contains(merged_ranges, target_addr):
                target_sources.setdefault(target_addr, []).append(base + source_offset)

    candidates: list[dict[str, Any]] = []
    for target_addr in sorted(target_sources):
        offset = target_addr - base
        raw = rom[offset:min(len(rom), offset + 64)]
        classification, preview_text = _candidate_class(
            raw,
            target_addr,
            scan_min_addr=scan_min_addr,
            rom_end_addr=rom_end,
        )
        thumb_preview = _thumb_function_pointer_preview(rom, target_addr)
        if classification == "unaligned_pointer_value" and thumb_preview:
            classification = "thumb_code_pointer_value"
            preview_text = thumb_preview
        sources = tuple(int(v) for v in target_sources[target_addr])
        source_contexts = [
            _source_context_for_addr(covered_ranges, source_addr)
            for source_addr in sources[:8]
        ]
        if _all_sources_are_extracted_non_pointer_payloads(source_contexts):
            classification = "inside_extracted_non_pointer_payload"
            preview_text = ""
        candidates.append({
            "target_addr": _rom_addr_text(target_addr),
            "target_offset": f"0x{offset:06X}",
            "source_count": len(sources),
            "source_addrs": [_rom_addr_text(value) for value in sources[:24]],
            "source_contexts": source_contexts,
            "source_addrs_truncated": len(sources) > 24,
            "target_alignment": target_addr % 4,
            "classification": classification,
            "preview_text": preview_text,
            "preview_hex": raw[:32].hex(),
        })

    class_counts: dict[str, int] = {}
    for item in candidates:
        key = str(item["classification"])
        class_counts[key] = class_counts.get(key, 0) + 1

    high_confidence_classes = {
        "cp932_or_ascii_text_candidate",
        "rom_pointer_table_candidate",
        "aligned_data_candidate",
    }
    high_confidence = [
        item for item in candidates
        if str(item["classification"]) in high_confidence_classes and int(item["source_count"]) >= 2
    ]
    return {
        "rom_identity": _rom_integrity.identify_gba_rom(rom).as_dict(),
        "asset_manifest_sha256": str(manifest.get("manifest_sha256", "")),
        "scan_min_addr": _rom_addr_text(scan_min_addr),
        "rom_end_addr": _rom_addr_text(rom_end),
        "manifest_range_count": len(covered_ranges),
        "merged_manifest_range_count": len(merged_ranges),
        "merged_manifest_covered_bytes": sum(stop - start for start, stop in merged_ranges),
        "rom_pointer_value_count": pointer_count,
        "unclassified_unique_target_count": len(candidates),
        "high_confidence_review_count": len(high_confidence),
        "classification_counts": dict(sorted(class_counts.items())),
        "high_confidence_review": high_confidence,
        "candidates": candidates,
    }


def write_unclassified_scan_report(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "unclassified_rom_sources.json"
    tsv_path = output_dir / "unclassified_rom_sources.tsv"
    json_path.write_bytes(_json_bytes(report))
    rows = list(report.get("candidates", []) or [])
    _write_tsv(
        tsv_path,
        rows,
        (
            "target_addr",
            "target_offset",
            "source_count",
            "target_alignment",
            "classification",
            "preview_text",
            "preview_hex",
            "source_addrs",
            "source_contexts",
            "source_addrs_truncated",
        ),
    )
    return json_path, tsv_path


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Scan ROM pointer targets not claimed by extracted asset ranges.")
    parser.add_argument("--asset-dir", default=str(DEFAULT_ASSET_DIR), help="Extracted asset directory.")
    parser.add_argument("--rom", dest="rom_path", default=None, help="Path to Sangokushi (Japan).gba. Uses local search when omitted.")
    parser.add_argument("--out-dir", default="", help="Report directory. Defaults to <asset-dir>/audits.")
    parser.add_argument("--scan-min-addr", default=f"0x{DEFAULT_SCAN_MIN_ADDR:08X}", help="Minimum ROM target address to scan.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    asset_dir = Path(args.asset_dir)
    out_dir = Path(args.out_dir) if str(args.out_dir) else asset_dir / "audits"
    scan_min = int(str(args.scan_min_addr), 16) if str(args.scan_min_addr).lower().startswith("0x") else int(args.scan_min_addr)
    try:
        report = scan_unclassified_rom_sources(asset_dir, rom_path=args.rom_path, scan_min_addr=scan_min)
        json_path, tsv_path = write_unclassified_scan_report(report, out_dir)
    except _local_files.LocalFileMissing as missing:
        return _local_files.finish("gba_asset_unclassified_scan", "", (_local_files.left_out("the pointers of the ROM beside the asset pack", missing),), ())
    except Exception as exc:
        print(f"asset_dir={asset_dir.resolve()}")
        return _local_files.finish("gba_asset_unclassified_scan", "", (), (f"{type(exc).__name__}: {exc}",))
    print(f"asset_dir={asset_dir.resolve()}")
    print(f"json={json_path.resolve()}")
    print(f"tsv={tsv_path.resolve()}")
    print(
        "unclassified_unique_targets={unclassified_unique_target_count} "
        "high_confidence_review={high_confidence_review_count} "
        "class_counts={classification_counts}".format(**report)
    )
    print(f"manifest_sha256={report['asset_manifest_sha256']}")
    return _local_files.finish(
        "gba_asset_unclassified_scan", f"{report['unclassified_unique_target_count']} pointer targets outside the asset pack, listed for a reader", (), ())


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_asset_unclassified_scan", main))
