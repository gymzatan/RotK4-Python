"""The game for the checks and the tools: its folder and this one on the path, and the modules of both in the package ``rotk_game``."""

from __future__ import annotations

import sys
from pathlib import Path

CHECKS = Path(__file__).resolve().parent
GAME = CHECKS.parents[1] / "game"
for _folder in (CHECKS, GAME):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import run_game  # noqa: E402

run_game.FOLDERS.append(CHECKS)
HELPERS = ("game_data_ready", "game_folder")  # they prepare the checks and are no part of what is checked


def sources() -> list[Path]:
    """The modules of the game, and those of this folder that are no audits: the player of the checks and what plays games for them."""
    return sorted(path for folder in (GAME, CHECKS) for path in folder.glob("*.py") if not path.stem.endswith("_audit") and path.stem not in HELPERS)


def source(stem: str) -> Path:
    """The file of a module; the one in ``game`` when there is none."""
    return next((folder / f"{stem}.py" for folder in (GAME, CHECKS) if (folder / f"{stem}.py").is_file()), GAME / f"{stem}.py")
