"""Run the playable CLI game from the CSV-only data pack."""

from __future__ import annotations

import argparse
import importlib
import importlib.abc
import importlib.util
import json
import os
import pathlib
import sys
import types
from typing import Any

import assets as _assets


ROOT = pathlib.Path(__file__).resolve().parent
PKG = "rotk_game"
# Every file of this folder is one module of a package that exists in memory only: ``rotk_game.game`` and ``rotk_game.ui``
# hold these, ``rotk_game.data`` all others. ``assets`` and this file are read before it and keep their plain names.
GAME_FILES = frozenset((
    "army_editor", "commands", "expansion_combat", "expansion_duels", "expansion_editing", "expansion_events", "expansion_people", "game_loop", "month_events",
    "new_game", "play_log", "registered_officers", "roving", "schemes", "system_menu", "war_command",
))
UI_FILES = frozenset(("display",))

MEDIA_OR_ROM_SUFFIXES = frozenset((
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


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the CLI game from the ROM-free CSV-only data pack."
    )
    parser.add_argument(
        "--asset-dir",
        type=pathlib.Path,
        default=None,
        help="path to a CSV-only game data directory",
    )
    parser.add_argument(
        "--lang",
        "--language",
        dest="language",
        choices=("chs", "cht", "ja", "en"),
        default=None,
        help="startup language: chs, cht, ja, or en; defaults to chs",
    )
    parser.add_argument(
        "--play-log",
        type=pathlib.Path,
        default=None,
        help="write what the game shows and what is answered to this file, one JSON object per line; a file that exists goes on",
    )
    return parser.parse_args(argv)


def _required_game_data_paths() -> list[str]:
    _install_package_shell()
    _rom_tables, _expansion_data = (importlib.import_module(f"{PKG}.data.{name}") for name in ("rom_tables", "expansion_data"))
    required = [
        "README.txt",
        "game_text.csv",
        "ui_text.csv",
        "event_texts.csv",
        "event_messages.csv",
        "battle_terrain_layers.csv",
        *_rom_tables.PATHS,
        *_rom_tables.RECORD_PATHS,
        *_expansion_data.PATHS,
    ]
    return required


def _validate_game_data_pack(asset_dir: pathlib.Path) -> None:
    manifest_path = asset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing game-data manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    asset_format = str(manifest.get("asset_format", ""))
    if asset_format != _assets.GBA_CSV_GAME_DATA_FORMAT_ID:
        raise ValueError(
            f"{manifest_path} is {asset_format!r}; expected {_assets.GBA_CSV_GAME_DATA_FORMAT_ID!r}"
        )
    if bool(manifest.get("binary_runtime_tables_included", True)):
        raise ValueError("CSV game-data manifest must have binary_runtime_tables_included=false")
    if bool(manifest.get("media_exports_included", True)):
        raise ValueError("game-data manifest must have media_exports_included=false")
    if bool(manifest.get("rom_file_included", True)):
        raise ValueError("game-data manifest must have rom_file_included=false")

    entries = [
        dict(entry)
        for entry in list(manifest.get("entries", []) or [])
        if isinstance(entry, dict)
    ]
    entry_paths = {str(entry.get("path", "")) for entry in entries}
    for rel in sorted(_required_game_data_paths()):
        if rel not in entry_paths or not (asset_dir / rel).is_file():
            raise FileNotFoundError(f"required game-data file is missing: {asset_dir / rel}")

    for entry in entries:
        rel = str(entry.get("path", ""))
        suffix = pathlib.Path(rel).suffix.lower()
        if suffix in MEDIA_OR_ROM_SUFFIXES:
            raise ValueError(f"binary, media, or ROM file is listed in CSV game-data manifest: {rel}")
        path = asset_dir / rel
        if not path.is_file():
            raise FileNotFoundError(f"manifest entry is missing on disk: {path}")


def _resolve_asset_dir(asset_arg: pathlib.Path | None) -> pathlib.Path:
    if asset_arg is not None:
        return asset_arg.resolve()
    env_value = os.environ.get(_assets.GBA_ASSET_DIR_ENV)
    if env_value:
        return pathlib.Path(env_value).resolve()
    return (ROOT / _assets.GBA_CSV_ASSET_DIR_NAME).resolve()


def module_name(stem: str) -> str:
    """The one name of the module in ``stem``.py."""
    return f"{PKG}.{'game' if stem in GAME_FILES else 'ui' if stem in UI_FILES else 'data'}.{stem}"


class _SourceFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        package, _, stem = fullname.rpartition(".")
        if package not in (f"{PKG}.data", f"{PKG}.game", f"{PKG}.ui"):
            return None
        file_path = ROOT / f"{stem}.py"
        if fullname != module_name(stem) or not file_path.is_file():
            return None
        return importlib.util.spec_from_file_location(fullname, file_path, loader=self)

    def create_module(self, spec: Any) -> Any:
        return None

    def exec_module(self, module: Any) -> None:
        origin = pathlib.Path(module.__spec__.origin)
        code = origin.read_text(encoding="utf-8")
        exec(compile(code, str(origin), "exec"), module.__dict__)


def _install_package_shell() -> None:
    """The package ``rotk_game``; a second call finds it there."""
    if PKG in sys.modules:
        return
    for pkg_name in (PKG, f"{PKG}.data", f"{PKG}.game", f"{PKG}.ui"):
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = []
        sys.modules[pkg_name] = pkg
    sys.modules[f"{PKG}.data.assets"] = sys.modules[f"{PKG}.data"].assets = _assets

    sys.meta_path.insert(0, _SourceFinder())


def _no_rom(event: str, args: tuple[Any, ...]) -> None:
    if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    name = os.fsdecode(args[0])
    if not name.lower().endswith(".gba") and "gba_extracted_assets" not in name.lower():
        return
    frame = sys._getframe(1)
    while frame is not None:
        source = pathlib.PurePath(frame.f_code.co_filename)
        if source.parent == ROOT and source.name != "audit_result.py":  # it reads for the audit that asks
            if source.stem.endswith("_audit"):
                return
            raise FileNotFoundError(f"{source.name} opens {name}: the game reads game_data/ and no ROM")
        frame = frame.f_back


def _install_rom_forbid_hooks() -> None:
    """Stop every module of this folder that opens a ROM or its extracted assets, for the rest of the process.

    The ``*_audit.py`` tools may read the ROM of the user to hold the rules against it.
    """
    sys.addaudithook(_no_rom)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.language:
        os.environ["ROTK4_LANG"] = str(args.language)
    asset_dir = _resolve_asset_dir(args.asset_dir)
    os.environ[_assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
    try:
        _validate_game_data_pack(asset_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"cannot start game: {exc}", file=sys.stderr)
        return 2
    _install_package_shell()
    _install_rom_forbid_hooks()
    game_loop = importlib.import_module(f"{PKG}.game.game_loop")
    play_log = importlib.import_module(f"{PKG}.game.play_log")
    game = game_loop.SangokushiGame(play_log.PlayLog(args.play_log.resolve()) if args.play_log is not None else None)
    game.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
