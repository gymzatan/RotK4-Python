"""Run the playable CLI game.

A GBA file on the command line is turned into ``game_data`` before the game starts; without one the game starts from the
``game_data`` that is there, and asks for the file while there is none.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.abc
import importlib.util
import json
import os
import pathlib
import shlex
import sys
import types
from typing import Any

import assets as _assets


ROOT = pathlib.Path(__file__).resolve().parent
FOLDERS = [ROOT]  # where the modules stand; the checks in dev/checks add the folder of their own player
PKG = "rotk_game"
# Every file of these folders is one module of a package that exists in memory only: ``rotk_game.game`` and ``rotk_game.ui``
# hold these, ``rotk_game.data`` all others. ``assets`` and this file are read before it and keep their plain names.
GAME_FILES = frozenset((
    "army_editor", "commands", "expansion_combat", "expansion_duels", "expansion_editing", "expansion_events", "expansion_people", "game_loop", "month_events",
    "new_game", "play_log", "registered_officers", "roving", "schemes", "system_menu", "war_command",
))
UI_FILES = frozenset(("country_map", "display"))


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Play the game; the first time with your own GBA file of it.")
    parser.add_argument(
        "rom",
        type=pathlib.Path,
        nargs="?",
        default=None,
        help="your GBA file of the Japanese cartridge; the game data are made from it, and the game itself does not need it again",
    )
    parser.add_argument(
        "--asset-dir",
        type=pathlib.Path,
        default=None,
        help="another folder with game data that are already made",
    )
    parser.add_argument(
        "--lang",
        "--language",
        dest="language",
        choices=("chs", "cht", "ja", "en"),
        default=None,
        help="the language of this start: chs, cht, ja, or en; without it the one chosen last in the main menu, and chs before any choice",
    )
    parser.add_argument(
        "--play-log",
        type=pathlib.Path,
        default=None,
        help="write what the game shows and what is answered to this file, one JSON object per line; a file that exists goes on",
    )
    args = parser.parse_args(argv)
    if args.rom is not None and args.asset_dir is not None:
        parser.error("the data made from a GBA file go into the folder of the game: give either the file or --asset-dir")
    return args


def _data_module(name: str) -> Any:
    _install_package_shell()
    return importlib.import_module(f"{PKG}.data.{name}")


def _start_language(asked: str | None) -> bool:
    """``--lang`` or ``ROTK4_LANG`` for this start alone, else the language that the player has chosen in the game.

    False, and the reason on the screen, when the file of that choice names no language.
    """
    if asked:
        os.environ["ROTK4_LANG"] = asked
    if "ROTK4_LANG" in os.environ:
        return True
    localization = _data_module("localization")
    localization.set_language(localization.DEFAULT_LANGUAGE)
    try:
        saved = localization.saved_language()
    except ValueError:
        print(localization.t("settings.unreadable", path=localization.SETTINGS_PATH))
        return False
    if saved is not None:
        localization.set_language(saved)
    return True


class DataNotMade(FileNotFoundError):
    """There is no ``game_data``, or a part of it is missing."""


def _validate_game_data_pack(asset_dir: pathlib.Path) -> None:
    """Every file is there.  What stands in them is not asked: the player may change the data."""
    rom_tables, manifest_path = _data_module("rom_tables"), asset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise DataNotMade(f"missing game-data manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    asset_format = str(manifest.get("asset_format", ""))
    if asset_format != _assets.GBA_CSV_GAME_DATA_FORMAT_ID:
        raise ValueError(
            f"{manifest_path} is {asset_format!r}; expected {_assets.GBA_CSV_GAME_DATA_FORMAT_ID!r}"
        )
    for rel in sorted((*rom_tables.PATHS, *rom_tables.RECORD_PATHS, rom_tables.TERRAIN_PATH)):
        if not (asset_dir / rel).is_file():
            raise DataNotMade(f"required game-data file is missing: {asset_dir / rel}")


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
        file_path = next((folder / f"{stem}.py" for folder in FOLDERS if (folder / f"{stem}.py").is_file()), None)
        if fullname != module_name(stem) or file_path is None:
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
        if source.stem.endswith("_audit"):
            return
        if source.parent == ROOT:
            raise FileNotFoundError(f"{source.name} opens {name}: the game reads game_data/ and no ROM")
        frame = frame.f_back


def _install_rom_forbid_hooks() -> None:
    """Stop every module of the game that opens a ROM or its extracted assets, for the rest of the process.

    The ``*_audit.py`` tools may read the ROM of the user to hold the rules against it.
    """
    sys.addaudithook(_no_rom)


def _make_game_data(rom: pathlib.Path) -> bool:
    """Makes the ``game_data`` of the game from a GBA file; false, and the reason on the screen, when the file cannot serve."""
    rom_import, t = _data_module("rom_import"), _data_module("localization").t
    if not rom.is_file():
        print(t("import.not_found", path=rom))
        return False
    try:
        cartridge = rom_import.read_rom(rom)
    except rom_import.WrongFile as wrong:
        print(t(wrong.key))
        return False
    print(t("import.working"), flush=True)
    rom_import.make_game_data(cartridge, _assets.default_asset_dir())
    print(t("import.done"))
    return True


def _ask_for_rom() -> pathlib.Path | None:
    """The file that the player drags into the window; ``None`` when nothing is typed."""
    try:
        typed = input(_data_module("localization").t("import.ask")).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        typed = ""
    if os.name != "nt":  # there a terminal writes a dragged file with the signs of the shell
        try:
            typed = " ".join(shlex.split(typed))
        except ValueError:  # typed by hand: a single ' is part of the name
            pass
    typed = typed.strip('"')
    return pathlib.Path(typed) if typed else None


def _data_ready(rom: pathlib.Path | None) -> bool:
    """The ``game_data`` of the game itself, made now when a GBA file is given or when they are not there; false when the player gives none."""
    if rom is None:
        try:
            _validate_game_data_pack(_assets.default_asset_dir())
            return True
        except DataNotMade:
            print(_data_module("localization").t("import.needed"))
        rom = _ask_for_rom()
    while rom is not None and not _make_game_data(rom):
        rom = _ask_for_rom()
    return rom is not None


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    asset_dir = _resolve_asset_dir(args.asset_dir)
    os.environ[_assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
    try:
        if not _start_language(args.language):
            return 2
        if asset_dir == _assets.default_asset_dir() and not _data_ready(args.rom):
            return 2
        _validate_game_data_pack(asset_dir)
        _data_module("rom_tables").tables()  # a mistake in the files shows before the game begins
    except _data_module("rom_tables").DataMistake as wrong:
        print(_data_module("localization").t(wrong.key, **wrong.places))
        return 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"cannot start game: {exc}", file=sys.stderr)
        return 2
    _install_rom_forbid_hooks()
    game_loop = importlib.import_module(f"{PKG}.game.game_loop")
    play_log = importlib.import_module(f"{PKG}.game.play_log")
    game = game_loop.SangokushiGame(play_log.PlayLog(args.play_log.resolve()) if args.play_log is not None else None)
    game.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
