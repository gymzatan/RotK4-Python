"""Audit the ROM-free gameplay data pack.

This verifier is intentionally narrower than the full asset audit: it checks
that the game can build all six scenarios from pre-extracted non-media data
without touching the original ``.gba`` file.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Sequence

import gba_assets as _assets
import gba_force_runtime as _force_runtime
import gba_profile_runtime as _profile_runtime
import gba_runtime as _runtime
import gba_runtime_codec as _runtime_codec
import scenario_data as _scenario_data
import structures as _structures


MEDIA_SUFFIXES = frozenset((
    ".png",
    ".bmp",
    ".pgm",
    ".mid",
    ".midi",
    ".wav",
    ".m4a",
))


def _forbid_rom(*_args: Any, **_kwargs: Any) -> bytes:
    raise AssertionError("ROM loader was called during ROM-free game-data audit")


def _install_rom_forbid_hooks() -> None:
    _runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[assignment]
    _profile_runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[assignment]
    _force_runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[assignment]
    _runtime_codec.load_gba_rom = _forbid_rom  # type: ignore[assignment]
    _structures._load_gba_rom_bytes = lambda: (_forbid_rom())  # type: ignore[attr-defined]
    _scenario_data._runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[attr-defined]
    _scenario_data._profile.load_gba_rom_bytes = _forbid_rom  # type: ignore[attr-defined]
    _scenario_data._force_runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[attr-defined]
    _scenario_data._runtime_codec.load_gba_rom = _forbid_rom  # type: ignore[attr-defined]


def audit_game_data_pack(asset_dir: Path) -> dict[str, Any]:
    asset_dir = asset_dir.resolve()
    manifest = _assets.load_asset_manifest(asset_dir)
    if manifest is None:
        raise FileNotFoundError(f"missing game-data manifest: {asset_dir / 'manifest.json'}")
    if str(manifest.get("asset_format", "")) != _assets.GBA_GAME_DATA_FORMAT_ID:
        raise ValueError(f"expected {_assets.GBA_GAME_DATA_FORMAT_ID}, got {manifest.get('asset_format')!r}")
    if bool(manifest.get("media_exports_included", True)):
        raise ValueError("game-data manifest says media exports are included")
    if bool(manifest.get("rom_file_included", True)):
        raise ValueError("game-data manifest says a ROM file is included")

    entries = [dict(entry) for entry in list(manifest.get("entries", []) or []) if isinstance(entry, dict)]
    problems: list[str] = []
    for entry in entries:
        rel = str(entry.get("path", ""))
        path = asset_dir / rel
        suffix = path.suffix.lower()
        if suffix in MEDIA_SUFFIXES or rel.lower().endswith(".gba"):
            problems.append(f"media/ROM file is present in game-data manifest: {rel}")
        if not path.is_file():
            problems.append(f"manifest entry missing on disk: {rel}")
        elif int(entry.get("size", -1)) != path.stat().st_size:
            problems.append(f"manifest size mismatch: {rel}")
    actual_files = {
        path.relative_to(asset_dir).as_posix()
        for path in asset_dir.rglob("*")
        if path.is_file()
    }
    manifest_files = {str(entry.get("path", "")) for entry in entries}
    extra_files = sorted(actual_files - manifest_files - {"manifest.json"})
    for rel in extra_files:
        problems.append(f"file exists but is not listed in manifest: {rel}")
    if problems:
        raise AssertionError("\n".join(problems))

    _install_rom_forbid_hooks()
    scenario_summaries: list[dict[str, Any]] = []
    for scenario_id in sorted(_scenario_data.SCENARIOS):
        state = _scenario_data.build_scenario(int(scenario_id))
        _structures.gba_static_city_trade_flags_exact(0)
        active_forces = [force for force in state.forces if force.is_alive]
        scenario_summaries.append({
            "scenario_id": int(scenario_id),
            "year": int(state.current_year),
            "month": int(state.current_month),
            "cities": len(state.cities),
            "forces": len(state.forces),
            "active_forces": len(active_forces),
            "officers": len(state.officers),
        })
        if len(state.cities) != 43:
            raise AssertionError(f"scenario {scenario_id} city count mismatch: {len(state.cities)}")
        if not active_forces:
            raise AssertionError(f"scenario {scenario_id} has no active forces")
        if not state.officers:
            raise AssertionError(f"scenario {scenario_id} has no active officers")

    return {
        "ok": True,
        "asset_dir": str(asset_dir),
        "entry_count": len(entries),
        "manifest_sha256": str(manifest.get("manifest_sha256", "")),
        "scenario_count": len(scenario_summaries),
        "scenarios": scenario_summaries,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit ROM-free GBA gameplay data pack")
    parser.add_argument("--asset-dir", type=Path, default=_assets.resolve_asset_dir(), help="game-data directory")
    args = parser.parse_args(argv)
    summary = audit_game_data_pack(args.asset_dir)
    print("GBA game data audit OK")
    print(f"asset_dir={summary['asset_dir']}")
    print(f"entries={summary['entry_count']} manifest_sha256={summary['manifest_sha256']}")
    for item in summary["scenarios"]:
        print(
            "scenario={scenario_id} date={year}/{month} "
            "cities={cities} active_forces={active_forces} officers={officers}".format(**item)
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
