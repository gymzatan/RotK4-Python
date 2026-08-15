"""Audit the CSV-only gameplay data pack."""

from __future__ import annotations

import argparse
import importlib.abc
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any, Sequence

import assets as _assets
import csv_game_data as _csv_data
import officer_runtime as _officer_runtime
import profile_runtime as _profile_runtime
import reference_text as _reference_text


class _RuntimeNoPrefixAliasFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if not str(fullname).startswith("gba_"):
            return None
        candidates = (str(fullname)[4:],)
        if str(fullname) == "gba_battle_rom":
            candidates = ("battle_data", "battle_rom")
        for candidate in candidates:
            file_path = Path(__file__).resolve().parent / f"{candidate}.py"
            if file_path.is_file():
                return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
        return None

    def create_module(self, spec: Any) -> Any:
        return None

    def exec_module(self, module: Any) -> None:
        origin = Path(module.__spec__.origin)
        code = origin.read_text(encoding="utf-8")
        exec(compile(code, str(origin), "exec"), module.__dict__)


sys.meta_path.insert(0, _RuntimeNoPrefixAliasFinder())


DISALLOWED_SUFFIXES = frozenset((
    ".bin",
    ".4bpp",
    ".png",
    ".bmp",
    ".pgm",
    ".mid",
    ".midi",
    ".wav",
    ".m4a",
    ".gba",
))


def _forbid_rom(*_args: Any, **_kwargs: Any) -> bytes:
    raise AssertionError("ROM loader was called during CSV game-data audit")


def _install_rom_forbid_hooks() -> None:
    try:
        import force_runtime
        import profile_runtime
        import runtime as runtime_tables
        import runtime_codec
    except Exception:
        import gba_force_runtime as force_runtime  # type: ignore
        import gba_profile_runtime as profile_runtime  # type: ignore
        import gba_runtime as runtime_tables  # type: ignore
        import gba_runtime_codec as runtime_codec  # type: ignore
    import scenario_data
    import structures

    runtime_tables.load_gba_rom_bytes = _forbid_rom  # type: ignore[assignment]
    profile_runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[assignment]
    force_runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[assignment]
    runtime_codec.load_gba_rom = _forbid_rom  # type: ignore[assignment]
    structures._load_gba_rom_bytes = lambda: (_forbid_rom())  # type: ignore[attr-defined]
    scenario_data._runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[attr-defined]
    scenario_data._profile.load_gba_rom_bytes = _forbid_rom  # type: ignore[attr-defined]
    scenario_data._force_runtime.load_gba_rom_bytes = _forbid_rom  # type: ignore[attr-defined]
    scenario_data._runtime_codec.load_gba_rom = _forbid_rom  # type: ignore[attr-defined]


def audit_csv_game_data_pack(asset_dir: Path) -> dict[str, Any]:
    asset_dir = asset_dir.resolve()
    manifest_path = asset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing CSV game-data manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if str(manifest.get("asset_format", "")) != _assets.GBA_CSV_GAME_DATA_FORMAT_ID:
        raise ValueError(f"expected {_assets.GBA_CSV_GAME_DATA_FORMAT_ID}, got {manifest.get('asset_format')!r}")
    if bool(manifest.get("binary_runtime_tables_included", True)):
        raise ValueError("CSV manifest says binary runtime tables are included")
    if bool(manifest.get("media_exports_included", True)):
        raise ValueError("CSV manifest says media exports are included")
    if bool(manifest.get("rom_file_included", True)):
        raise ValueError("CSV manifest says a ROM file is included")

    entries = [dict(entry) for entry in list(manifest.get("entries", []) or []) if isinstance(entry, dict)]
    problems: list[str] = []
    for entry in entries:
        rel = str(entry.get("path", ""))
        path = asset_dir / rel
        if path.suffix.lower() in DISALLOWED_SUFFIXES:
            problems.append(f"disallowed binary/media/ROM file is present in CSV manifest: {rel}")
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
    for rel in manifest_files:
        if Path(rel).suffix.lower() not in (".csv", ".txt"):
            problems.append(f"CSV game-data entry is not CSV/TXT: {rel}")
    if problems:
        raise AssertionError("\n".join(problems))

    _install_rom_forbid_hooks()
    global_template = _csv_data.read_global_runtime_template_02013500(asset_dir)
    if len(global_template) != _csv_data.GLOBAL_RUNTIME_02013500_SIZE:
        raise AssertionError("0x02013500 global runtime template size mismatch")
    _csv_data.read_runtime_raw_table("profile_table", _profile_runtime.GBA_PROFILE_ROM_COUNT * _profile_runtime.GBA_PROFILE_STRIDE, asset_dir)
    _csv_data.read_runtime_raw_table("custom_profile_table", _profile_runtime.GBA_CUSTOM_PROFILE_TABLE_SIZE, asset_dir)
    for scenario_id in range(6):
        _csv_data.read_runtime_raw_table(
            f"scenario_{scenario_id}_officer_runtime_a",
            _officer_runtime.GBA_OFFICER_RUNTIME_A_TABLE_SIZE,
            asset_dir,
        )
        annual_records, annual_years = _csv_data.read_annual_appearance_tables(scenario_id, asset_dir)
        expected_count = int(_csv_data.ANNUAL_APPEARANCE_COUNTS[scenario_id])
        if len(annual_records) != expected_count * int(_csv_data.ANNUAL_APPEARANCE_RECORD_SIZE):
            raise AssertionError(f"scenario {scenario_id} annual appearance record size mismatch")
        if len(annual_years) != expected_count or tuple(annual_years) != tuple(sorted(annual_years)):
            raise AssertionError(f"scenario {scenario_id} annual appearance year table mismatch")
    reference_rows = _csv_data.load_reference_texts(asset_dir)
    if not reference_rows:
        raise AssertionError("reference text table is empty")
    for string_id, row in sorted(reference_rows.items()):
        text_ja = str(row.get("text_ja", ""))
        if _reference_text.is_bad_referenced_text(text_ja):
            raise AssertionError(f"bad/garbled reference text remains: string_id={string_id} text={text_ja!r}")
        text_type = str(row.get("text_type", ""))
        expected_type = _reference_text.classify_reference_text(text_ja)
        if text_type != expected_type:
            raise AssertionError(
                f"reference text type mismatch: string_id={string_id} {text_type!r} != {expected_type!r}"
            )
        signature = str(row.get("format_signature", ""))
        control_signature = _reference_text.control_signature(text_ja)
        if str(row.get("control_signature", "")) != control_signature:
            raise AssertionError(f"reference text control signature mismatch: string_id={string_id}")
        if _reference_text.format_signature(text_ja) != signature:
            raise AssertionError(f"reference text format signature mismatch: string_id={string_id}")
        for lang in ("chs", "cht", "en"):
            text = str(row.get(f"text_{lang}", ""))
            if not text:
                raise AssertionError(f"reference text missing {lang}: string_id={string_id}")
            if _reference_text.format_signature(text) != signature:
                raise AssertionError(f"reference text {lang} placeholder mismatch: string_id={string_id}")
            if _reference_text.control_signature(text) != control_signature:
                raise AssertionError(f"reference text {lang} control-code mismatch: string_id={string_id}")

    scenario_summaries: list[dict[str, Any]] = []
    for scenario_id in range(6):
        state = _csv_data.load_scenario_from_csv(scenario_id, asset_dir)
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
        _csv_data.read_static_city_trade_flags(0, asset_dir)

    return {
        "ok": True,
        "asset_dir": str(asset_dir),
        "entry_count": len(entries),
        "manifest_sha256": str(manifest.get("manifest_sha256", "")),
        "reference_text_count": len(reference_rows),
        "scenario_count": len(scenario_summaries),
        "scenarios": scenario_summaries,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit CSV-only GBA gameplay data pack")
    parser.add_argument("--asset-dir", type=Path, default=Path(__file__).resolve().parent / _assets.GBA_CSV_ASSET_DIR_NAME)
    args = parser.parse_args(argv)
    summary = audit_csv_game_data_pack(args.asset_dir)
    print("CSV game data audit OK")
    print(f"asset_dir={summary['asset_dir']}")
    print(f"entries={summary['entry_count']} manifest_sha256={summary['manifest_sha256']}")
    print(f"reference_texts={summary['reference_text_count']}")
    for item in summary["scenarios"]:
        print(
            "scenario={scenario_id} date={year}/{month} "
            "cities={cities} active_forces={active_forces} officers={officers}".format(**item)
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
