"""Strict JSON save/load for the current GBA byte-runtime schema.

No schema migration is performed.  A save is accepted only when its version and
all dataclass field sets match the current code.  Byte mirrors are stored with an
explicit marker so JSON cannot alter binary payloads.
"""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any, Optional

try:  # package layout
    from ..data import structures as _structures
    from ..data.structures import GameState
    from ..data.rom_rng import rng
    from ..data.normalize import normalize_state
except Exception:  # standalone uploaded-file layout
    import structures as _structures  # type: ignore
    from structures import GameState  # type: ignore
    try:
        from rom_rng import rng  # type: ignore
    except Exception:
        class _RngStub:
            def get_seed32(self) -> int: return 0
            def set_seed32(self, _value: int) -> None: return None
        rng = _RngStub()  # type: ignore
    try:
        from normalize import normalize_state  # type: ignore
    except Exception:
        def normalize_state(_state: GameState) -> None: return None  # type: ignore

STRICT_SAVE_VERSION = 80
SAVE_DIR = Path(__file__).resolve().parent / "saves"


def ensure_save_dir() -> None:
    SAVE_DIR.mkdir(parents=True, exist_ok=True)


def _registry() -> dict[str, type]:
    return {
        name: obj for name, obj in vars(_structures).items()
        if isinstance(obj, type) and is_dataclass(obj)
    }


def _encode(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if is_dataclass(value):
        return {
            "__dataclass__": value.__class__.__name__,
            "fields": {f.name: _encode(getattr(value, f.name)) for f in fields(value)},
        }
    if isinstance(value, tuple):
        return {"__tuple__": [_encode(v) for v in value]}
    if isinstance(value, list):
        return [_encode(v) for v in value]
    if isinstance(value, dict):
        return {"__dict__": [[_encode(k), _encode(v)] for k, v in value.items()]}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"unsupported strict-save value type: {type(value).__name__}")


def _decode(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode(v) for v in value]
    if not isinstance(value, dict):
        return value
    keys = set(value)
    if keys == {"__bytes__"}:
        return bytes.fromhex(str(value["__bytes__"]))
    if keys == {"__tuple__"}:
        return tuple(_decode(v) for v in value["__tuple__"])
    if keys == {"__dict__"}:
        return {_decode(k): _decode(v) for k, v in value["__dict__"]}
    if keys == {"__dataclass__", "fields"}:
        cls_name = str(value["__dataclass__"])
        reg = _registry()
        if cls_name not in reg:
            raise ValueError(f"unknown dataclass in strict save: {cls_name}")
        cls = reg[cls_name]
        payload = value["fields"]
        if not isinstance(payload, dict):
            raise ValueError(f"invalid field payload for {cls_name}")
        expected = {f.name for f in fields(cls)}
        actual = set(payload)
        if actual != expected:
            raise ValueError(
                f"strict field mismatch for {cls_name}: "
                f"missing={sorted(expected - actual)}, extra={sorted(actual - expected)}"
            )
        return cls(**{name: _decode(payload[name]) for name in sorted(expected)})
    raise ValueError("unmarked dict is not valid in strict save schema")


def _payload(state: GameState, player_force_ids: list[int]) -> dict[str, Any]:
    normalize_state(state)
    seed = int(rng.get_seed32()) if hasattr(rng, "get_seed32") else int(getattr(state, "rng_seed", 0))
    state.rng_seed = seed & 0xFFFFFFFF
    return {
        "version": STRICT_SAVE_VERSION,
        "rng_seed": state.rng_seed,
        "player_force_ids": [int(v) for v in player_force_ids],
        "state": _encode(state),
    }


def save_game(state: GameState, player_force_ids: list[int], slot: int = 0) -> str:
    ensure_save_dir()
    path = SAVE_DIR / f"save_{int(slot)}.json"
    with path.open("w", encoding="utf-8") as fp:
        json.dump(_payload(state, player_force_ids), fp, ensure_ascii=False, indent=2, sort_keys=True)
    return str(path)


def load_game(slot: int = 0) -> Optional[tuple[GameState, list[int]]]:
    path = SAVE_DIR / f"save_{int(slot)}.json"
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
        if set(data) != {"version", "rng_seed", "player_force_ids", "state"}:
            return None
        if int(data["version"]) != STRICT_SAVE_VERSION:
            return None
        state = _decode(data["state"])
        if not isinstance(state, GameState):
            return None
        player_force_ids = [int(v) for v in data["player_force_ids"]]
        if hasattr(rng, "set_seed32"):
            rng.set_seed32(int(data["rng_seed"]) & 0xFFFFFFFF)
        state.rng_seed = int(data["rng_seed"]) & 0xFFFFFFFF
        normalize_state(state)
        return state, player_force_ids
    except Exception:
        return None


def list_saves() -> list[tuple[int, str]]:
    ensure_save_dir()
    out: list[tuple[int, str]] = []
    for path in sorted(SAVE_DIR.glob("save_*.json")):
        try:
            slot = int(path.stem.split("_", 1)[1])
        except Exception:
            continue
        try:
            with path.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
            if int(data.get("version", -1)) != STRICT_SAVE_VERSION:
                continue
            state_payload = data.get("state", {})
            desc = f"slot {slot} strict-v{STRICT_SAVE_VERSION}"
            if isinstance(state_payload, dict):
                fields_payload = state_payload.get("fields", {})
                if isinstance(fields_payload, dict):
                    year = fields_payload.get("current_year", "?")
                    month = fields_payload.get("current_month", "?")
                    desc = f"{year}年{month}月 strict-v{STRICT_SAVE_VERSION}"
            out.append((slot, desc))
        except Exception:
            continue
    return out


__all__ = ["STRICT_SAVE_VERSION", "save_game", "load_game", "list_saves", "ensure_save_dir"]
