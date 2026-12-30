"""Where the files of the game stand.

``game_data`` is made from the player's GBA file by ``rom_import.py`` and is no part of the repository.  ``texts`` (translations and
our own words) and ``expansion`` (what only the Power-Up Kit has) are, and their paths begin at the folder of the game.
"""

from __future__ import annotations

import os
from pathlib import Path


GBA_CSV_GAME_DATA_FORMAT_ID = "sangokushi_csv_game_data"
GBA_ASSET_DIR_ENV = "ROTK4_ASSET_DIR"
GBA_CSV_ASSET_DIR_NAME = "game_data"
GAME_DIR = Path(__file__).resolve().parent


def default_asset_dir() -> Path:
    return GAME_DIR / GBA_CSV_ASSET_DIR_NAME


def resolve_asset_dir(root: str | Path | None = None) -> Path:
    if root is not None:
        return Path(root)
    env = os.environ.get(GBA_ASSET_DIR_ENV, "")
    if env:
        return Path(env)
    return default_asset_dir()
