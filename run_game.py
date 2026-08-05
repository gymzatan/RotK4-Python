"""Run the CSV-only game package from the repository root."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


ROOT = Path(__file__).resolve().parent
RUNTIME_RUNNER = ROOT / "rom_free_csv_runtime" / "run_game.py"


def _load_runtime_runner() -> ModuleType:
    if not RUNTIME_RUNNER.is_file():
        raise FileNotFoundError(f"runtime runner is missing: {RUNTIME_RUNNER}")
    runtime_dir = str(RUNTIME_RUNNER.parent)
    if runtime_dir not in sys.path:
        sys.path.insert(0, runtime_dir)
    spec = importlib.util.spec_from_file_location("rotk4_csv_runtime_runner", RUNTIME_RUNNER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load runtime runner: {RUNTIME_RUNNER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    runner = _load_runtime_runner()
    return int(runner.main(argv))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
