"""The two local files behind the scripts of this folder: the ROM of the cartridge and the asset pack made from it.

Neither is part of the repository.  A script that needs one and does not find it says so with ``LocalFileMissing``; the
words, the exit codes and the last line of every script are those of ``checks/audit_result.py``.

This module also puts ``checks`` on the path.  A script that uses the game brings in ``game_data_ready`` of that folder behind it.
"""

from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY / "dev" / "checks"))
from audit_result import (  # noqa: E402
    EXIT_FAILED, EXIT_LEFT_OUT, EXIT_OK, ROM_HOW, ROM_NAME, LeftOut, LocalFileMissing, ended, fault_of, finish, left_out, run_child, whole,
)

PACK_NAME = "gba_extracted_assets/manifest.json"
PACK_HOW = ("python -B -S dev/gba_extract_assets.py --rom PATH --out DIR --common-formats, "
            "then GBA_SANGOKUSHI_ASSET_DIR=DIR (without it the folder gba_extracted_assets is read)")


def rom_missing(path: str | Path | None = None) -> LocalFileMissing:
    """The ROM is not there, or not at the place the command line names."""
    return LocalFileMissing(ROM_NAME, ROM_HOW) if path is None else LocalFileMissing(Path(path).name, f"--rom PATH with the place of {ROM_NAME!r}")


def pack_missing() -> LocalFileMissing:
    """There is no asset pack at all."""
    return LocalFileMissing(PACK_NAME, PACK_HOW)


def asset_missing(relative_path: str) -> LocalFileMissing:
    """The asset pack is there and incomplete.  The ROM never stands in for one of its files."""
    return LocalFileMissing(relative_path, PACK_HOW)


# One file of every family; the extractor writes them all with --common-formats and without a --no- option.
PACK_FAMILIES = ("README.txt", "data/README.txt", "text/README.txt", "font/README.txt", "audio/README.txt", "graphics/README.txt")


def pack_manifest(folder: Path) -> dict[str, Any]:
    """The manifest of the asset pack in ``folder``."""
    path = Path(folder) / "manifest.json"
    if not path.is_file():
        raise pack_missing()
    return json.loads(path.read_text(encoding="utf-8"))


def absent_files(folder: Path, manifest: Mapping[str, Any]) -> tuple[str, ...]:
    """What the pack in ``folder`` lacks: files that its manifest names, and whole families that it was made without."""
    named = [str(entry["path"]) for entry in manifest["entries"]]
    return (*(file for file in PACK_FAMILIES if file not in set(named)), *(file for file in named if not (Path(folder) / file).is_file()))


def pack_incomplete(absent: tuple[str, ...]) -> LocalFileMissing:
    return asset_missing(absent[0] if len(absent) == 1 else f"{absent[0]} and {len(absent) - 1} more files of the pack")


def require_whole_pack(folder: Path, manifest: Mapping[str, Any]) -> None:
    """A check that compares the files of a pack with one another has nothing to say about a part of a pack."""
    absent = absent_files(folder, manifest)
    if absent:
        raise pack_incomplete(absent)


def present_file_faults(folder: Path, manifest: Mapping[str, Any]) -> tuple[int, list[str]]:
    """The files that are there against size and SHA-256 of the manifest: how many, and which differ."""
    count, faults = 0, []
    for entry in manifest["entries"]:
        path = Path(folder) / str(entry["path"])
        if path.is_file():
            count += 1
            raw = path.read_bytes()
            if (len(raw), sha256(raw).hexdigest()) != (int(entry["size"]), str(entry["sha256_hex"])):
                faults.append(f"{entry['path']}: not the file of the manifest")
    return count, faults


def trace_missing(path: Path, recorder: str) -> LocalFileMissing:
    """The recording of an emulator, which is no part of the repository."""
    return LocalFileMissing(Path(path).name, f"record it in BizHawk with {recorder}, then name the file on the command line")


def left_out_by_child(output: str) -> tuple[LeftOut, ...]:
    """The parts that another script left out, from the lines ``finish`` printed there."""
    lines = [line.split(": left out: ", 1)[1] for line in output.splitlines() if ": left out: " in line]
    files = [line.rpartition("; missing: ")[2] for line in lines]
    return tuple(LeftOut(line, file, ROM_HOW if file == ROM_NAME else PACK_HOW) for line, file in zip(lines, files))


def library(name: str) -> int:
    """A module that only other scripts use was started: it checks nothing."""
    print(f"{name}: a library of the other scripts of dev; it checks nothing of its own")
    return EXIT_OK


__all__ = [
    "EXIT_FAILED", "EXIT_LEFT_OUT", "EXIT_OK", "LeftOut", "LocalFileMissing", "PACK_HOW", "PACK_NAME", "REPOSITORY", "ROM_HOW", "ROM_NAME",
    "absent_files", "asset_missing", "ended", "fault_of", "finish", "left_out", "left_out_by_child", "library", "pack_incomplete", "pack_manifest",
    "pack_missing", "present_file_faults", "require_whole_pack", "rom_missing", "run_child", "trace_missing", "whole",
]


if __name__ == "__main__":
    raise SystemExit(library("gba_local_files"))
