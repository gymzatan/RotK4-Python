"""Compatibility entry for the CSV-only strategic COM implementation.

The playable implementation lives in ``rom_free_csv_runtime``.  This module is
kept so older imports from the repository root resolve to the same runtime
strategic AI instead of the obsolete diagnostic COM dispatcher.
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
PKG_MODULE = "rotk_game.data.strategic_ai"


def _load_runtime_runner() -> ModuleType:
    if not RUNTIME_RUNNER.is_file():
        raise FileNotFoundError(f"runtime runner is missing: {RUNTIME_RUNNER}")
    runtime_dir = str(RUNTIME_DIR)
    if runtime_dir not in sys.path:
        sys.path.insert(0, runtime_dir)
    spec = importlib.util.spec_from_file_location("rotk4_csv_runtime_runner_for_strategic_ai", RUNTIME_RUNNER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load runtime runner: {RUNTIME_RUNNER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_runtime_module() -> ModuleType:
    runner = _load_runtime_runner()
    asset_dir = runner._resolve_asset_dir(None)
    os.environ[runner._assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
    runner._validate_game_data_pack(asset_dir)
    if PKG_MODULE not in sys.modules:
        runner._install_package_shell()
        runner._install_rom_forbid_hooks()
    return importlib.import_module(PKG_MODULE)


_runtime_module = _load_runtime_module()

for _name in dir(_runtime_module):
    if _name in {"__builtins__", "__cached__", "__loader__", "__name__", "__package__", "__spec__"}:
        continue
    globals()[_name] = getattr(_runtime_module, _name)

__all__ = getattr(
    _runtime_module,
    "__all__",
    [name for name in dir(_runtime_module) if not name.startswith("_")],
)


def __getattr__(name: str) -> Any:
    return getattr(_runtime_module, name)
