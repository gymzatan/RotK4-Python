"""Readable CSV game-data loader for the standalone CLI runtime."""

from __future__ import annotations

import csv
import json
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence, TypeVar

if __package__:
    from . import reference_text as _reference_text
    from . import assets as _assets
    from . import structures as _structures
    from .localization import apply_language_to_state
    from .normalize import normalize_state
    from .structures import City, Force, GameState, Officer
else:
    import reference_text as _reference_text  # type: ignore
    import assets as _assets  # type: ignore
    import structures as _structures  # type: ignore
    from localization import apply_language_to_state  # type: ignore
    from normalize import normalize_state  # type: ignore
    from structures import City, Force, GameState, Officer  # type: ignore


T = TypeVar("T")

SCENARIO_DIR = "scenarios"
STATE_TEMPLATE = "scenarios/scenario_{scenario_id}_state.csv"
CITY_TEMPLATE = "scenarios/scenario_{scenario_id}_cities.csv"
FORCE_TEMPLATE = "scenarios/scenario_{scenario_id}_forces.csv"
OFFICER_TEMPLATE = "scenarios/scenario_{scenario_id}_officers.csv"
STATIC_CITY_PATH = "static_cities.csv"
GLOBAL_RUNTIME_TEMPLATE_PATH = "runtime/global_02013500_template.csv"
GLOBAL_RUNTIME_02013500_SIZE = 0x588
RUNTIME_RAW_TABLES_PATH = "runtime/raw_runtime_tables.csv"
REFERENCE_TEXT_PATH = _reference_text.REFERENCE_TEXT_PATH
ANNUAL_APPEARANCE_COUNTS = (296, 235, 200, 160, 114, 60)
ANNUAL_APPEARANCE_RECORD_SIZE = 0x14


def _asset_dir(root: str | Path | None = None) -> Path:
    return Path(root).resolve() if root is not None else _assets.resolve_asset_dir()


def _read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"missing CSV game-data file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        return [dict(row) for row in csv.DictReader(fp)]


def read_global_runtime_template_02013500(root: str | Path | None = None) -> bytes:
    rows = _read_rows(_asset_dir(root) / GLOBAL_RUNTIME_TEMPLATE_PATH)
    if len(rows) != GLOBAL_RUNTIME_02013500_SIZE:
        raise ValueError(
            f"{GLOBAL_RUNTIME_TEMPLATE_PATH} must contain {GLOBAL_RUNTIME_02013500_SIZE} rows"
        )
    out = bytearray()
    for index, row in enumerate(rows):
        offset_text = str(row.get("offset", ""))
        value_text = str(row.get("value", ""))
        try:
            offset = int(offset_text, 0)
            value = int(value_text, 0)
        except ValueError as exc:
            raise ValueError(f"{GLOBAL_RUNTIME_TEMPLATE_PATH} row {index + 1} has invalid integer field") from exc
        if offset != index:
            raise ValueError(f"{GLOBAL_RUNTIME_TEMPLATE_PATH} row {index + 1} offset {offset} != {index}")
        if not (0 <= value <= 0xFF):
            raise ValueError(f"{GLOBAL_RUNTIME_TEMPLATE_PATH} row {index + 1} value out of byte range: {value}")
        out.append(value)
    return bytes(out)


def read_runtime_raw_table(name: str, expected_size: int, root: str | Path | None = None) -> bytes:
    rows = _read_rows(_asset_dir(root) / RUNTIME_RAW_TABLES_PATH)
    wanted = str(name)
    for row in rows:
        if str(row.get("name", "")) != wanted:
            continue
        size_text = str(row.get("size", ""))
        hex_text = str(row.get("hex", ""))
        try:
            size = int(size_text, 0)
            data = bytes.fromhex(hex_text)
        except ValueError as exc:
            raise ValueError(f"{RUNTIME_RAW_TABLES_PATH} row {wanted!r} has invalid size/hex") from exc
        if size != int(expected_size) or len(data) != int(expected_size):
            raise ValueError(
                f"{RUNTIME_RAW_TABLES_PATH} row {wanted!r} size mismatch: "
                f"declared={size} actual={len(data)} expected={expected_size}"
            )
        return data
    raise FileNotFoundError(f"{RUNTIME_RAW_TABLES_PATH} is missing row {wanted!r}")


def read_annual_appearance_tables(scenario_id: int, root: str | Path | None = None) -> tuple[bytes, bytes]:
    """Read the source-only tables consumed by GBA ``0x0806A790``."""
    sid = int(scenario_id)
    if not 0 <= sid < len(ANNUAL_APPEARANCE_COUNTS):
        raise ValueError(f"annual appearance scenario id must be 0..5, got {sid}")
    count = int(ANNUAL_APPEARANCE_COUNTS[sid])
    records = read_runtime_raw_table(
        f"annual_scenario_{sid}_records",
        count * ANNUAL_APPEARANCE_RECORD_SIZE,
        root,
    )
    years = read_runtime_raw_table(f"annual_scenario_{sid}_years", count, root)
    return records, years


def _encode_marked(value: Any) -> Any:
    if is_dataclass(value):
        return {
            "__dataclass__": value.__class__.__name__,
            "fields": {
                field.name: _encode_marked(getattr(value, field.name))
                for field in fields(value)
            },
        }
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, tuple):
        return {"__tuple__": [_encode_marked(item) for item in value]}
    if isinstance(value, list):
        return [_encode_marked(item) for item in value]
    if isinstance(value, dict):
        return {
            "__dict__": [
                [_encode_marked(key), _encode_marked(item)]
                for key, item in value.items()
            ]
        }
    return value


def _decode_marked(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode_marked(item) for item in value]
    if not isinstance(value, dict):
        return value
    keys = set(value)
    if keys == {"__bytes__"}:
        return bytes.fromhex(str(value["__bytes__"]))
    if keys == {"__tuple__"}:
        return tuple(_decode_marked(item) for item in value["__tuple__"])
    if keys == {"__dict__"}:
        return {
            _decode_marked(key): _decode_marked(item)
            for key, item in value["__dict__"]
        }
    if keys == {"__dataclass__", "fields"}:
        cls_name = str(value["__dataclass__"])
        cls = getattr(_structures, cls_name, None)
        if cls is None or not is_dataclass(cls):
            raise ValueError(f"unknown dataclass in CSV game data: {cls_name}")
        obj = cls()
        payload = value["fields"]
        if not isinstance(payload, dict):
            raise ValueError(f"invalid dataclass payload in CSV game data: {cls_name}")
        valid = {field.name for field in fields(cls)}
        for name, item in payload.items():
            if name in valid:
                setattr(obj, name, _decode_marked(item))
        return obj
    return {key: _decode_marked(item) for key, item in value.items()}


def encode_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return value
    return json.dumps(_encode_marked(value), ensure_ascii=False, sort_keys=True)


def _decode_cell(raw: str, default: Any) -> Any:
    text = "" if raw is None else str(raw)
    if default is None:
        if text == "":
            return None
        return _decode_marked(json.loads(text))
    if isinstance(default, bool):
        return text.strip().lower() in ("1", "true", "yes", "y")
    if isinstance(default, int):
        return int(text) if text != "" else 0
    if isinstance(default, str):
        return text
    if isinstance(default, bytes):
        if text == "":
            return b""
        return _decode_marked(json.loads(text))
    if isinstance(default, list):
        return [] if text == "" else _decode_marked(json.loads(text))
    if isinstance(default, dict):
        return {} if text == "" else _decode_marked(json.loads(text))
    if isinstance(default, tuple):
        return () if text == "" else tuple(_decode_marked(json.loads(text)))
    if text == "":
        return default
    return _decode_marked(json.loads(text))


def dataclass_fieldnames(cls: type[Any]) -> list[str]:
    if not is_dataclass(cls):
        raise TypeError(f"{cls!r} is not a dataclass")
    return [field.name for field in fields(cls)]


def dataclass_to_row(obj: Any, fieldnames: Sequence[str]) -> dict[str, str]:
    return {name: encode_cell(getattr(obj, name)) for name in fieldnames}


def _object_from_row(cls: type[T], row: dict[str, str], *, skip: Iterable[str] = ()) -> T:
    obj = cls()  # type: ignore[call-arg]
    skipped = set(skip)
    valid = {field.name for field in fields(cls)}  # type: ignore[arg-type]
    for name, raw in row.items():
        if name in skipped or name not in valid:
            continue
        default = getattr(obj, name)
        setattr(obj, name, _decode_cell(raw, default))
    return obj


def _decode_int_list(raw: str) -> list[int]:
    if str(raw or "").strip() == "":
        return []
    data = json.loads(str(raw))
    if not isinstance(data, list):
        raise ValueError(f"expected JSON list, got {raw!r}")
    return [int(item) for item in data]


def _apply_static_city_overlay(state: GameState, asset_dir: Path) -> None:
    rows = _read_rows(asset_dir / STATIC_CITY_PATH)
    cities = {int(getattr(city, "id", -1)): city for city in list(getattr(state, "cities", []) or [])}
    for row in rows:
        cid = int(row.get("city_id", "-1"))
        city = cities.get(cid)
        if city is None:
            continue
        neighbors = _decode_int_list(row.get("connected_cities", "[]"))
        slots = [int(v) & 0xFF for v in neighbors[:6]]
        if len(slots) < 6:
            slots.extend([0xFF] * (6 - len(slots)))
        city.connected_cities = list(neighbors)
        city.static_neighbor_slots = slots[:6]
        city.name = str(row.get("city_name", city.name))
        city.name_ch = str(row.get("city_name_chs", city.name_ch))
        city.name_chs = str(row.get("city_name_chs", getattr(city, "name_chs", city.name_ch)))
        city.name_cht = str(row.get("city_name_cht", getattr(city, "name_cht", city.name_ch)))
        city.name_ja = str(row.get("city_name_ja", getattr(city, "name_ja", city.name)))
        city.name_en = str(row.get("city_name_en", getattr(city, "name_en", city.name)))
        city.x = int(row.get("x", "0") or 0)
        city.y = int(row.get("y", "0") or 0)
        city.merchant_static_flags = int(row.get("merchant_static_flags", "0") or 0) & 0xFF


def write_dataclass_csv(path: Path, rows: Sequence[Any], fieldnames: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(fieldnames), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(dataclass_to_row(row, fieldnames))


def write_single_dataclass_csv(path: Path, obj: Any, fieldnames: Sequence[str]) -> None:
    write_dataclass_csv(path, [obj], fieldnames)


def load_scenario_from_csv(scenario_id: int, root: str | Path | None = None) -> GameState:
    sid = int(scenario_id)
    asset_dir = _asset_dir(root)
    state_rows = _read_rows(asset_dir / STATE_TEMPLATE.format(scenario_id=sid))
    if len(state_rows) != 1:
        raise ValueError(f"scenario {sid} state CSV must contain exactly one row")

    city_rows = _read_rows(asset_dir / CITY_TEMPLATE.format(scenario_id=sid))
    force_rows = _read_rows(asset_dir / FORCE_TEMPLATE.format(scenario_id=sid))
    officer_rows = _read_rows(asset_dir / OFFICER_TEMPLATE.format(scenario_id=sid))

    state = _object_from_row(GameState, state_rows[0], skip=("cities", "forces", "officers", "battle"))
    state.scenario_id = sid
    state.cities = sorted((_object_from_row(City, row) for row in city_rows), key=lambda item: int(item.id))
    state.forces = sorted((_object_from_row(Force, row) for row in force_rows), key=lambda item: int(item.id))
    state.officers = sorted((_object_from_row(Officer, row) for row in officer_rows), key=lambda item: int(item.id))
    state.battle = None
    _apply_static_city_overlay(state, asset_dir)
    normalize_state(state)
    apply_language_to_state(state)
    return state


def read_static_city_trade_flags(city_id: int, root: str | Path | None = None) -> int:
    cid = int(city_id)
    rows = _read_rows(_asset_dir(root) / STATIC_CITY_PATH)
    for row in rows:
        if int(row.get("city_id", "-1")) == cid:
            return int(row.get("merchant_static_flags", "0")) & 0xFF
    raise ValueError(f"static city id not present in CSV data: {cid}")


def load_reference_texts(root: str | Path | None = None) -> dict[int, dict[str, str]]:
    rows = _read_rows(_asset_dir(root) / REFERENCE_TEXT_PATH)
    out: dict[int, dict[str, str]] = {}
    required = set(_reference_text.REFERENCE_TEXT_FIELDNAMES)
    for row in rows:
        missing = sorted(required - set(row))
        if missing:
            raise ValueError(f"reference text row is missing columns: {missing}")
        string_id = int(row["string_id"])
        if string_id in out:
            raise ValueError(f"duplicate reference text string_id: {string_id}")
        out[string_id] = dict(row)
    return out


def read_reference_text(string_id: int, language: str, root: str | Path | None = None) -> str:
    lang = str(language)
    if lang not in ("chs", "cht", "ja", "en"):
        raise ValueError(f"language must be chs, cht, ja, or en, got {language!r}")
    rows = load_reference_texts(root)
    sid = int(string_id)
    if sid not in rows:
        raise ValueError(f"reference text string_id not present in CSV data: {sid}")
    return str(rows[sid][f"text_{lang}"])


__all__ = [
    "SCENARIO_DIR", "STATE_TEMPLATE", "CITY_TEMPLATE", "FORCE_TEMPLATE",
    "OFFICER_TEMPLATE", "STATIC_CITY_PATH",
    "GLOBAL_RUNTIME_TEMPLATE_PATH", "read_global_runtime_template_02013500",
    "RUNTIME_RAW_TABLES_PATH", "read_runtime_raw_table",
    "dataclass_fieldnames", "dataclass_to_row", "encode_cell",
    "write_dataclass_csv", "write_single_dataclass_csv",
    "load_scenario_from_csv", "read_static_city_trade_flags",
    "load_reference_texts", "read_reference_text",
]
