"""Compatibility entry for the CSV-only runtime game loop.

The playable implementation lives in ``rom_free_csv_runtime``.  This module is
kept only so older imports from the repository root resolve to the same runtime
instead of the obsolete interactive loop.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Any


ROOT = Path(__file__).resolve().parent
RUNTIME_DIR = ROOT / "rom_free_csv_runtime"
RUNTIME_RUNNER = RUNTIME_DIR / "run_game.py"
PKG_GAME_LOOP = "rotk_game.game.game_loop"


def _load_runtime_runner() -> ModuleType:
    if not RUNTIME_RUNNER.is_file():
        raise FileNotFoundError(f"runtime runner is missing: {RUNTIME_RUNNER}")
    runtime_dir = str(RUNTIME_DIR)
    if runtime_dir not in sys.path:
        sys.path.insert(0, runtime_dir)
    spec = importlib.util.spec_from_file_location("rotk4_csv_runtime_runner_for_game_loop", RUNTIME_RUNNER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load runtime runner: {RUNTIME_RUNNER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_runtime_game_loop() -> ModuleType:
    runner = _load_runtime_runner()
    asset_dir = runner._resolve_asset_dir(None)
    os.environ[runner._assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
    runner._validate_game_data_pack(asset_dir)
    if PKG_GAME_LOOP not in sys.modules:
        runner._install_package_shell()
    return importlib.import_module(PKG_GAME_LOOP)


_runtime_game_loop = _load_runtime_game_loop()
SangokushiGame = _runtime_game_loop.SangokushiGame


def main(argv: list[str] | None = None) -> int:
    runner = _load_runtime_runner()
    return int(runner.main(argv))


def __getattr__(name: str) -> Any:
    return getattr(_runtime_game_loop, name)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
