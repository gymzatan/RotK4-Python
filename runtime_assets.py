"""CSV-only game data helpers for the standalone runtime package."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


GBA_CSV_GAME_DATA_FORMAT_ID = "sangokushi_csv_game_data"
GBA_GAME_DATA_FORMAT_ID = "sangokushi_game_data"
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


def manifest_path(root: str | Path | None = None) -> Path:
    return resolve_asset_dir(root) / "manifest.json"


def load_asset_manifest(root: str | Path | None = None) -> dict[str, Any] | None:
    path = manifest_path(root)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("game data manifest root must be a JSON object")
    asset_format = str(data.get("asset_format", ""))
    if asset_format != GBA_CSV_GAME_DATA_FORMAT_ID:
        raise ValueError(f"unsupported game data manifest format: {asset_format!r}")
    return data


def extracted_assets_available(root: str | Path | None = None) -> bool:
    return False


def read_asset_bytes(relative_path: str | Path, root: str | Path | None = None) -> bytes | None:
    raise FileNotFoundError(f"binary game data is not available in this runtime package: {relative_path}")


def __getattr__(name: str) -> Any:
    if name.startswith("read_"):
        def _missing_binary_asset(*_args: Any, **_kwargs: Any) -> bytes | None:
            return None
        return _missing_binary_asset
    raise AttributeError(name)
