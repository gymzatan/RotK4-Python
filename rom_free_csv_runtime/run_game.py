"""Run the playable CLI game from the CSV-only data pack."""

from __future__ import annotations

import argparse
import enum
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
    return parser.parse_args(argv)


def _required_game_data_paths() -> list[str]:
    required = [
        "README.txt",
        "scenarios.csv",
        "static_cities.csv",
        "ui_text.csv",
        "battle_terrain_layers.csv",
        "runtime/global_02013500_template.csv",
        "runtime/raw_runtime_tables.csv",
    ]
    for sid in range(6):
        required.extend((
            f"scenarios/scenario_{sid}_state.csv",
            f"scenarios/scenario_{sid}_cities.csv",
            f"scenarios/scenario_{sid}_forces.csv",
            f"scenarios/scenario_{sid}_officers.csv",
        ))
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


def _install_package_shell() -> None:
    sys.path.insert(0, str(ROOT))
    for pkg_name in (PKG, f"{PKG}.data", f"{PKG}.game", f"{PKG}.ui", f"{PKG}.battle"):
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = []
        sys.modules[pkg_name] = pkg

    cpu = types.ModuleType(f"{PKG}.data.cpu_math")

    def _clamp(value: int, lo: int, hi: int) -> int:
        return max(int(lo), min(int(hi), int(value)))

    cpu.clamp = _clamp
    cpu.clamp_0_100 = lambda value: _clamp(value, 0, 100)
    cpu.clamp_0_200 = lambda value: _clamp(value, 0, 200)
    cpu.mul_u16_lo = lambda a, b: (int(a) * int(b)) & 0xFFFF
    cpu.sat_add_0_100 = lambda a, b: _clamp(int(a) + int(b), 0, 100)
    cpu.sat_add_0_200 = lambda a, b: _clamp(int(a) + int(b), 0, 200)
    cpu.sat_add_0_max = lambda a, b, cap: _clamp(int(a) + int(b), 0, int(cap))
    cpu.u8 = lambda value: int(value) & 0xFF
    cpu.u16 = lambda value: int(value) & 0xFFFF
    sys.modules[cpu.__name__] = cpu

    caps = types.ModuleType(f"{PKG}.data.rom_caps")
    for key, value in {
        "CITY_DEV_MAX": 200,
        "CITY_COMMERCE_MAX": 200,
        "CITY_TECH_MAX": 200,
        "CITY_DEFENSE_MAX": 200,
        "CITY_DEFENSE_NO_WALL": 0xFF,
        "CITY_FLOOD_MAX": 100,
        "CITY_LOYALTY_MAX": 100,
        "CITY_POP_MAX": 30000,
        "CITY_DRAFT_MAX": 9999,
        "CITY_GOLD_MAX": 50000,
        "CITY_FOOD_MAX": 50000,
        "CITY_HORSES_MAX": 9999,
        "CITY_CROSSBOWS_MAX": 9999,
        "CITY_STRONG_CROSSBOWS_MAX": 9999,
        "CITY_AUTO_XBOWS_MAX": 9999,
        "CITY_AUTO_CROSSBOWS_MAX": 9999,
        "CITY_RAM_MAX": 100,
        "CITY_CATAPULT_MAX": 100,
        "OFFICER_LOYALTY_MAX": 255,
        "OFFICER_MORALE_MAX": 100,
        "OFFICER_TRAINING_MAX": 100,
        "OFFICER_SOLDIERS_MAX": 999900,
        "FORCE_TURN_DAYS_MAX": 30,
    }.items():
        setattr(caps, key, value)
    sys.modules[caps.__name__] = caps

    constants = types.ModuleType(f"{PKG}.data.constants")

    class TurnPhase(enum.Enum):
        STANDBY_RECOVER = 0
        STANDBY_FIRE = 1
        SET_TURN_TABLE = 2
        HCOM_PROCESS = 3

    class OfficerStat(enum.IntEnum):
        LEADERSHIP = 0
        MARTIAL = 1
        INTELLIGENCE = 2
        POLITICS = 3
        CHARM = 4

    constants.TurnPhase = TurnPhase
    constants.OfficerStat = OfficerStat
    constants.get_item_name = lambda item_id, english=False: f"item{int(item_id)}"
    constants.get_item_stat_bonus = lambda *_args, **_kwargs: 0
    sys.modules[constants.__name__] = constants
    legacy_pkg = sys.modules.setdefault("sangokushi4_py", types.ModuleType("sangokushi4_py"))
    legacy_data = sys.modules.setdefault("sangokushi4_py.data", types.ModuleType("sangokushi4_py.data"))
    legacy_pkg.data = legacy_data
    legacy_data.constants = constants
    sys.modules["sangokushi4_py.data.constants"] = constants

    battle_combat = types.ModuleType(f"{PKG}.battle.combat")
    battle_combat.AttackType = enum.Enum("AttackType", {"NORMAL": 0})
    battle_combat.StratagemType = enum.Enum("StratagemType", {"FIRE": 0})
    battle_combat.execute_attack = lambda *args, **kwargs: {}
    battle_combat.execute_stratagem = lambda *args, **kwargs: {}
    battle_combat.generate_turn_order = lambda *args, **kwargs: []
    battle_combat.hex_distance = lambda *args, **kwargs: 0
    sys.modules[battle_combat.__name__] = battle_combat

    battle_engine = types.ModuleType(f"{PKG}.battle.battle_engine")
    battle_engine.BattleEngine = type("BattleEngine", (), {})
    sys.modules[battle_engine.__name__] = battle_engine

    def _source_module_file_names(module_name: str) -> tuple[str, ...]:
        name = str(module_name)
        special = {
            "gba_battle_rom": ("gba_battle_rom", "battle_rom", "battle_data"),
        }
        if name in special:
            return special[name]
        if name.startswith("gba_"):
            return (name, name[4:])
        return (name,)

    class _FlatSourceFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
            mapping = {
                f"{PKG}.data.": "data",
                f"{PKG}.game.": "game",
                f"{PKG}.ui.": "ui",
            }
            for prefix, group in mapping.items():
                if not fullname.startswith(prefix):
                    continue
                mod_name = fullname.rsplit(".", 1)[1]
                if group == "ui" and mod_name != "display":
                    return None
                for candidate_name in _source_module_file_names(mod_name):
                    file_path = ROOT / f"{candidate_name}.py"
                    if file_path.is_file():
                        return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
            if fullname.startswith("gba_"):
                for candidate_name in _source_module_file_names(fullname):
                    file_path = ROOT / f"{candidate_name}.py"
                    if file_path.is_file():
                        return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
            return None

        def create_module(self, spec: Any) -> Any:
            return None

        def exec_module(self, module: Any) -> None:
            origin = pathlib.Path(module.__spec__.origin)
            code = origin.read_text(encoding="utf-8")
            exec(compile(code, str(origin), "exec"), module.__dict__)

    sys.meta_path.insert(0, _FlatSourceFinder())


def _install_rom_forbid_hooks() -> None:
    def _forbid_rom(*_args: Any, **_kwargs: Any) -> bytes:
        raise FileNotFoundError("runtime ROM reads are disabled; use game_data/")

    for module_name, attr_name in (
        (f"{PKG}.data.gba_runtime", "load_gba_rom_bytes"),
        (f"{PKG}.data.gba_profile_runtime", "load_gba_rom_bytes"),
        (f"{PKG}.data.gba_force_runtime", "load_gba_rom_bytes"),
        (f"{PKG}.data.gba_runtime_codec", "load_gba_rom"),
        (f"{PKG}.data.gba_battle_rom", "load_gba_rom_bytes"),
    ):
        try:
            module = importlib.import_module(module_name)
        except Exception:
            module = sys.modules.get(module_name)
        if module is not None and hasattr(module, attr_name):
            setattr(module, attr_name, _forbid_rom)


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
    game_loop = importlib.import_module(f"{PKG}.game.game_loop")
    _install_rom_forbid_hooks()
    game = game_loop.SangokushiGame()
    game.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
