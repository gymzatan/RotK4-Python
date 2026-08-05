"""Build the ROM-free gameplay data pack.

This copies only the pre-extracted non-media data needed by the Python game
runtime.  It does not copy PNG/BMP/PGM images, MIDI/WAV/M4A audio, or the GBA
ROM itself.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Sequence

import gba_assets as _assets


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE_DIR = ROOT / _assets.GBA_FULL_ASSET_DIR_NAME
DEFAULT_OUTPUT_DIR = ROOT / _assets.GBA_ASSET_DIR_NAME

MEDIA_SUFFIXES = frozenset((
    ".png",
    ".bmp",
    ".pgm",
    ".mid",
    ".midi",
    ".wav",
    ".m4a",
    ".pcm8s",
    ".gba_wave",
    ".portrait",
))

READABLE_DIR_NAME = "readable"


def _iter_source_paths(source_dir: Path) -> Iterable[Path]:
    for rel_root in ("data", "text"):
        root = source_dir / rel_root
        if root.is_dir():
            for path in sorted(root.rglob("*")):
                if path.is_file() and path.suffix.lower() not in MEDIA_SUFFIXES:
                    yield path

    battle_root = source_dir / "graphics" / "battle_resources"
    if battle_root.is_dir():
        for path in sorted(battle_root.glob("resource_*.bin")):
            if path.is_file():
                yield path


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _entry(path: Path, source_dir: Path, output_dir: Path, source_manifest_entries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rel = _relative(path, output_dir)
    raw = path.read_bytes()
    source_entry = source_manifest_entries.get(rel, {})
    return {
        "path": rel,
        "kind": str(source_entry.get("kind", "game_data_file")),
        "size": len(raw),
        "sha256": sha256(raw).hexdigest(),
        "source_path": _relative(source_dir / rel, source_dir),
    }


def _load_source_manifest(source_dir: Path) -> tuple[str, dict[str, dict[str, Any]]]:
    manifest_path = source_dir / "manifest.json"
    if not manifest_path.is_file():
        return "", {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = {
        str(entry.get("path", "")): dict(entry)
        for entry in list(data.get("entries", []) or [])
        if isinstance(entry, dict)
    }
    return str(data.get("manifest_sha256", "")), entries


def _write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def _copy_tsv_as_csv(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("r", encoding="utf-8", newline="") as in_fp:
        reader = csv.reader(in_fp, delimiter="\t")
        with dst.open("w", encoding="utf-8-sig", newline="") as out_fp:
            writer = csv.writer(out_fp)
            for row in reader:
                writer.writerow(row)


def _join_list(values: Any) -> str:
    if isinstance(values, list):
        return ";".join(str(value) for value in values)
    return str(values if values is not None else "")


def _write_readable_exports(output_dir: Path) -> list[Path]:
    readable_dir = output_dir / READABLE_DIR_NAME
    written: list[Path] = []

    readme = readable_dir / "README.txt"
    readme.parent.mkdir(parents=True, exist_ok=True)
    readme.write_text(
        "\n".join((
            "GBA Sangokushi readable gameplay data",
            "",
            "These CSV files are exported for inspection, diffing, and manual auditing.",
            "The Python runtime still uses the binary tables in ../data/ for byte-exact gameplay.",
            "Images, palettes, audio, and the original GBA ROM are intentionally not included.",
            "",
        )),
        encoding="utf-8",
    )
    written.append(readme)

    scenario_root = output_dir / "data" / "scenarios"
    readable_scenario_root = readable_dir / "scenarios"
    summary_rows: list[dict[str, Any]] = []
    force_rows: list[dict[str, Any]] = []
    if scenario_root.is_dir():
        for tsv_path in sorted(scenario_root.glob("*.tsv")):
            dst = readable_scenario_root / f"{tsv_path.stem}.csv"
            _copy_tsv_as_csv(tsv_path, dst)
            written.append(dst)

        for summary_path in sorted(scenario_root.glob("scenario_*_summary.json")):
            payload = json.loads(summary_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                continue
            scenario_id = int(payload.get("scenario_id", -1))
            summary_rows.append({
                "scenario_id": scenario_id,
                "city_count": int(payload.get("city_count", 0)),
                "force_slot_count": int(payload.get("force_slot_count", 0)),
                "active_force_count": int(payload.get("active_force_count", 0)),
                "active_officer_count": int(payload.get("active_officer_count", 0)),
            })
            for force in list(payload.get("active_forces", []) or []):
                if not isinstance(force, dict):
                    continue
                force_rows.append({
                    "scenario_id": scenario_id,
                    "force_slot": force.get("force_slot", ""),
                    "ruler_id": force.get("ruler_id", ""),
                    "ruler_name": force.get("ruler_name", ""),
                    "capital_city_id": force.get("capital_city_id", ""),
                    "capital_city_name": force.get("capital_city_name", ""),
                    "city_count": force.get("city_count", ""),
                    "officer_count": force.get("officer_count", ""),
                    "owned_city_names": _join_list(force.get("owned_city_names", [])),
                })

    if summary_rows:
        path = readable_scenario_root / "scenarios.csv"
        _write_csv(
            path,
            ("scenario_id", "city_count", "force_slot_count", "active_force_count", "active_officer_count"),
            sorted(summary_rows, key=lambda row: int(row["scenario_id"])),
        )
        written.append(path)
    if force_rows:
        path = readable_scenario_root / "active_forces.csv"
        _write_csv(
            path,
            (
                "scenario_id",
                "force_slot",
                "ruler_id",
                "ruler_name",
                "capital_city_id",
                "capital_city_name",
                "city_count",
                "officer_count",
                "owned_city_names",
            ),
            sorted(force_rows, key=lambda row: (int(row["scenario_id"]), int(row["force_slot"]))),
        )
        written.append(path)

    text_tsv = output_dir / "text" / "referenced_strings.tsv"
    if text_tsv.is_file():
        path = readable_dir / "text" / "referenced_strings.csv"
        _copy_tsv_as_csv(text_tsv, path)
        written.append(path)

    return written


def build_game_data_pack(source_dir: Path, output_dir: Path) -> dict[str, Any]:
    source_dir = source_dir.resolve()
    output_dir = output_dir.resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"source extracted asset directory not found: {source_dir}")

    source_manifest_sha256, source_manifest_entries = _load_source_manifest(source_dir)
    selected = list(dict.fromkeys(_iter_source_paths(source_dir)))
    if not selected:
        raise FileNotFoundError(f"no gameplay data files found under {source_dir}")

    copied_rel_paths: list[str] = []
    for src in selected:
        rel = src.relative_to(source_dir)
        dst = output_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied_rel_paths.append(rel.as_posix())

    readme = output_dir / "README.txt"
    readme.write_text(
        "\n".join((
            "GBA Sangokushi ROM-free gameplay data pack",
            "",
            "This directory contains only pre-extracted gameplay data.",
            "It intentionally excludes image and audio media exports.",
            "Keep this directory next to the Python files, or point",
            f"{_assets.GBA_ASSET_DIR_ENV} at it before running the game.",
            "",
        )),
        encoding="utf-8",
    )

    readable_paths = _write_readable_exports(output_dir)
    manifest_entries = [
        _entry(output_dir / rel, source_dir, output_dir, source_manifest_entries)
        for rel in sorted(copied_rel_paths)
    ]
    readme_raw = readme.read_bytes()
    manifest_entries.append({
        "path": "README.txt",
        "kind": "game_data_readme",
        "size": len(readme_raw),
        "sha256": sha256(readme_raw).hexdigest(),
        "source_path": "",
    })
    for path in readable_paths:
        raw = path.read_bytes()
        manifest_entries.append({
            "path": _relative(path, output_dir),
            "kind": "readable_game_data",
            "size": len(raw),
            "sha256": sha256(raw).hexdigest(),
            "source_path": "",
        })
    manifest_entries.sort(key=lambda item: str(item["path"]))

    manifest_payload = {
        "asset_format": _assets.GBA_GAME_DATA_FORMAT_ID,
        "source_asset_format": _assets.GBA_ASSET_FORMAT_ID,
        "source_manifest_sha256": source_manifest_sha256,
        "media_exports_included": False,
        "rom_file_included": False,
        "entry_count": len(manifest_entries),
        "entries": manifest_entries,
    }
    raw_without_hash = json.dumps(
        manifest_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    manifest_payload["manifest_sha256"] = sha256(raw_without_hash).hexdigest()
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest_payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build ROM-free GBA gameplay data pack")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE_DIR, help="source gba_extracted_assets directory")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR, help="output gba_game_data directory")
    args = parser.parse_args(argv)

    manifest = build_game_data_pack(args.source, args.output)
    print(f"GBA game data pack: entries={int(manifest['entry_count'])}")
    print(f"  source={args.source}")
    print(f"  output={args.output}")
    print(f"  manifest_sha256={manifest['manifest_sha256']}")
    print("  media_exports_included=False")
    print("  rom_file_included=False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
