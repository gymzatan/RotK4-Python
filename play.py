"""Play the game: ``python play.py`` with your GBA file the first time, and without it from then on."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


ROOT = Path(__file__).resolve().parent
RUNTIME_RUNNER = ROOT / "game" / "run_game.py"


def _load_runtime_runner() -> ModuleType:
    if not RUNTIME_RUNNER.is_file():
        raise FileNotFoundError(f"runtime runner is missing: {RUNTIME_RUNNER}")
    sys.path.insert(0, str(RUNTIME_RUNNER.parent))  # the runner imports assets.py beside it
    spec = importlib.util.spec_from_file_location("rotk4_csv_runtime_runner", RUNTIME_RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    runner = _load_runtime_runner()
    return int(runner.main(argv))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
