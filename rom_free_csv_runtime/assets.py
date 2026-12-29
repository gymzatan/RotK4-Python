"""CSV-only game data helpers for the standalone runtime package."""

from __future__ import annotations

import os
from pathlib import Path


GBA_CSV_GAME_DATA_FORMAT_ID = "sangokushi_csv_game_data"
GBA_ASSET_DIR_ENV = "ROTK4_ASSET_DIR"
GBA_CSV_ASSET_DIR_NAME = "game_data"


def default_asset_dir() -> Path:
    return Path(__file__).resolve().parent / GBA_CSV_ASSET_DIR_NAME


def resolve_asset_dir(root: str | Path | None = None) -> Path:
    if root is not None:
        return Path(root)
    env = os.environ.get(GBA_ASSET_DIR_ENV, "")
    if env:
        return Path(env)
    return default_asset_dir()
