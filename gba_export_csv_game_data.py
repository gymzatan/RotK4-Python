"""Build the readable CSV-only game-data pack for the CLI runtime."""

from __future__ import annotations

import argparse
import csv
import json
import os
from dataclasses import fields
from hashlib import sha256
from pathlib import Path
from typing import Any, Sequence

import gba_assets as _assets
import gba_csv_game_data as _csv_data
import gba_officer_runtime as _officer_runtime
import gba_profile_runtime as _profile_runtime
import gba_reference_text as _reference_text
import localization as _localization
from structures import City, Force, GameState, Officer


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE_DIR = ROOT / _assets.GBA_ASSET_DIR_NAME
DEFAULT_OUTPUT_DIR = ROOT / _assets.GBA_CSV_ASSET_DIR_NAME
SFC_EN_ROM_NAME = "Romance of the Three Kingdoms IV - Wall of Fire (USA).sfc"
SFC_OFFICER_NAME_ANCHOR = b"Zhang Fei"
SFC_OFFICER_NAME_STRIDE = 31
SFC_OFFICER_NAME_SIZE = 16
SFC_CITY_NAME_ANCHOR = b"Xiang Ping"
SFC_CITY_NAME_STRIDE = 35
SFC_CITY_NAME_SIZE = 12
SFC_CITY_COUNT = 43
GBA_ROM_BASE = 0x08000000
GBA_GLOBAL_RUNTIME_TEMPLATE_08219238_ADDR = 0x08219238
GBA_ANNUAL_APPEARANCE_RECORD_POINTER_TABLE_081F6D10_ADDR = 0x081F6D10
GBA_ANNUAL_APPEARANCE_YEAR_POINTER_TABLE_081F6D28_ADDR = 0x081F6D28
GBA_ANNUAL_APPEARANCE_COUNTS = (296, 235, 200, 160, 114, 60)
GBA_ANNUAL_APPEARANCE_RECORD_SIZE = 0x14

_TRADITIONAL_TO_SIMPLIFIED = str.maketrans({
    "倉": "仓", "倫": "伦", "倹": "俭", "備": "备", "儀": "仪", "儁": "俊",
    "凱": "凯", "劉": "刘", "勳": "勋", "厳": "严", "双": "双", "叡": "睿",
    "呂": "吕", "呉": "吴", "喬": "乔", "図": "图", "国": "国", "堅": "坚",
    "嬰": "婴", "孫": "孙", "寧": "宁", "審": "审", "寵": "宠", "寿": "寿",
    "嵩": "嵩", "嶷": "嶷", "師": "师", "幹": "干", "広": "广", "廬": "庐",
    "張": "张", "当": "当", "徳": "德", "恵": "惠", "憲": "宪", "懌": "怿",
    "懐": "怀", "懿": "懿", "曄": "晔", "曠": "旷", "栄": "荣", "業": "业",
    "楽": "乐", "権": "权", "横": "横", "欽": "钦", "歩": "步", "沢": "泽",
    "涼": "凉", "淵": "渊", "済": "济", "渾": "浑", "満": "满", "滕": "滕",
    "漢": "汉", "濬": "浚", "濮": "濮", "瀋": "沈", "煕": "熙", "玠": "玠",
    "瑁": "瑁", "璋": "璋", "瓊": "琼", "瓚": "瓒", "県": "县", "矯": "矫",
    "礼": "礼", "禅": "禅", "禕": "祎", "節": "节", "範": "范", "簡": "简",
    "粛": "肃", "純": "纯", "紘": "纮", "紹": "绍", "経": "经", "統": "统",
    "続": "续", "綜": "综", "綱": "纲", "績": "绩", "繍": "绣", "羣": "群",
    "義": "义", "習": "习", "翻": "翻", "興": "兴", "華": "华", "蒋": "蒋",
    "蓋": "盖", "蘇": "苏", "蘭": "兰", "虞": "虞", "術": "术", "衛": "卫",
    "襲": "袭", "覇": "霸", "覧": "览", "許": "许", "評": "评", "詡": "诩",
    "詩": "诗", "詮": "诠", "誕": "诞", "諸": "诸", "謖": "谡", "謙": "谦",
    "謝": "谢", "譙": "谯", "譚": "谭", "豊": "丰", "費": "费", "賈": "贾",
    "賢": "贤", "趙": "赵", "車": "车", "輿": "舆", "農": "农", "進": "进",
    "遜": "逊", "遼": "辽", "邳": "邳", "鄧": "邓", "鄴": "邺", "醜": "丑",
    "鉄": "铁", "銀": "银", "銅": "铜", "鍾": "钟", "長": "长", "関": "关",
    "閻": "阎", "闓": "闿", "闞": "阚", "陳": "陈", "陸": "陆", "陽": "阳",
    "隲": "骘", "雲": "云", "零": "零", "霊": "灵", "鞏": "巩", "韋": "韦",
    "韓": "韩", "韶": "韶", "順": "顺", "預": "预", "顔": "颜", "顧": "顾",
    "馮": "冯", "駱": "骆", "馬": "马", "騰": "腾", "魯": "鲁", "魴": "鲂", "鮑": "鲍",
    "鳳": "凤", "鵬": "鹏", "黄": "黄", "龐": "庞",
})


def _fieldnames(cls: type[Any], *, skip: set[str] | None = None) -> list[str]:
    skipped = skip or set()
    return [field.name for field in fields(cls) if field.name not in skipped]


def _write_plain_csv(path: Path, fieldnames: Sequence[str], rows: Sequence[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(fieldnames), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: _csv_data.encode_cell(row.get(name)) for name in fieldnames})


def _simplified(text: str) -> str:
    return str(text or "").translate(_TRADITIONAL_TO_SIMPLIFIED)


def _traditional(text: str) -> str:
    return _reference_text.simplified_to_traditional(str(text or ""))


def _sfc_rom_path() -> Path:
    return ROOT / SFC_EN_ROM_NAME


def _ascii_name(raw: bytes) -> str:
    name = bytes(raw).split(b"\0", 1)[0].strip()
    if not name:
        return ""
    if any(byte < 0x20 or byte > 0x7E for byte in name):
        return ""
    return name.decode("ascii")


def _load_sfc_english_names(max_profile_index: int) -> tuple[dict[int, str], dict[int, str]]:
    path = _sfc_rom_path()
    if not path.is_file():
        raise FileNotFoundError(f"missing SFC English ROM for CSV language columns: {path}")
    data = path.read_bytes()

    officer_start = data.find(SFC_OFFICER_NAME_ANCHOR)
    if officer_start < 0:
        raise ValueError("could not locate SFC officer English name table")
    officer_names: dict[int, str] = {}
    for profile_index in range(int(max_profile_index) + 1):
        off = officer_start + profile_index * SFC_OFFICER_NAME_STRIDE
        name = _ascii_name(data[off:off + SFC_OFFICER_NAME_SIZE])
        if name:
            officer_names[profile_index] = name

    city_start = data.find(SFC_CITY_NAME_ANCHOR)
    if city_start < 0:
        raise ValueError("could not locate SFC city English name table")
    city_names: dict[int, str] = {}
    for city_id in range(SFC_CITY_COUNT):
        off = city_start + city_id * SFC_CITY_NAME_STRIDE
        name = _ascii_name(data[off:off + SFC_CITY_NAME_SIZE])
        if not name:
            raise ValueError(f"SFC city English name table is incomplete at city {city_id}")
        city_names[city_id] = name

    return city_names, officer_names


def _attach_language_columns(state: GameState, city_names_en: dict[int, str], officer_names_en: dict[int, str]) -> None:
    officers_by_id = {int(off.id): off for off in state.officers}
    for city in state.cities:
        name_ja = str(city.name or city.name_ch)
        city.name_ja = name_ja
        city.name_chs = _simplified(str(city.name_ch or city.name or name_ja))
        city.name_cht = _traditional(city.name_chs)
        city.name_en = str(city_names_en[int(city.id)])

    for officer in state.officers:
        name_ja = str(officer.name or officer.name_ch)
        profile_index = int(getattr(officer, "gba_profile_index", -1))
        officer.name_ja = name_ja
        officer.name_chs = _simplified(str(officer.name_ch or officer.name or name_ja))
        officer.name_cht = _traditional(officer.name_chs)
        officer.name_en = str(officer_names_en.get(profile_index, ""))
        if not officer.name_en:
            raise ValueError(f"missing SFC English officer name for profile index {profile_index}")

    for force in state.forces:
        ruler = officers_by_id.get(int(force.ruler_id))
        if ruler is None:
            force.name_ja = str(force.name)
            force.name_chs = _simplified(str(force.name))
            force.name_cht = _traditional(force.name_chs)
            force.name_en = ""
        else:
            force.name_ja = str(ruler.name_ja)
            force.name_chs = str(ruler.name_chs)
            force.name_cht = str(ruler.name_cht)
            force.name_en = str(ruler.name_en)


def _manifest_entry(path: Path, output_dir: Path, *, kind: str) -> dict[str, Any]:
    raw = path.read_bytes()
    return {
        "path": path.relative_to(output_dir).as_posix(),
        "kind": kind,
        "size": len(raw),
        "sha256": sha256(raw).hexdigest(),
    }


def _load_source_manifest(source_dir: Path) -> dict[str, Any]:
    manifest_path = source_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing source game-data manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if str(manifest.get("asset_format", "")) != _assets.GBA_GAME_DATA_FORMAT_ID:
        raise ValueError(
            f"{manifest_path} is {manifest.get('asset_format')!r}; "
            f"expected {_assets.GBA_GAME_DATA_FORMAT_ID!r}"
        )
    return manifest


def _write_reference_text(source_dir: Path, output_dir: Path) -> list[tuple[Path, str]]:
    raw_src = source_dir / "readable" / "text" / "referenced_strings.csv"
    translated_src = ROOT / _reference_text.REFERENCE_TEXT_TRANSLATION_SOURCE
    if not raw_src.is_file():
        raise FileNotFoundError(f"missing source referenced text CSV: {raw_src}")
    if not translated_src.is_file():
        raise FileNotFoundError(
            f"missing translated referenced text CSV: {translated_src}; "
            "run python -S gba_build_referenced_text_translations.py"
        )
    raw_rows = _reference_text.read_csv_rows(raw_src)
    translated_rows = _reference_text.read_csv_rows(translated_src)
    _reference_text.validate_translated_reference_rows(raw_rows, translated_rows)
    expected_rows = _reference_text.expected_reference_text_rows(raw_rows)
    translated_by_id = {str(row.get("string_id", "")): dict(row) for row in translated_rows}

    runtime_rows: list[dict[str, Any]] = []
    source_doc_rows: list[dict[str, Any]] = []
    for expected in expected_rows:
        string_id = str(expected["string_id"])
        translated = translated_by_id[string_id]
        runtime_rows.append({
            "string_id": string_id,
            "text_type": str(expected["text_type"]),
            "text_ja": str(expected["text_ja"]),
            "text_chs": str(translated["text_chs"]),
            "text_cht": str(translated["text_cht"]),
            "text_en": str(translated["text_en"]),
            "format_signature": str(expected["format_signature"]),
            "control_signature": str(expected["control_signature"]),
        })
        source_doc_rows.append({
            "string_id": string_id,
            "text_type": str(expected["text_type"]),
            "addr": str(expected["addr"]),
            "offset": str(expected["offset"]),
            "byte_len": str(expected["byte_len"]),
            "source_count": str(expected["source_count"]),
            "text_role": str(expected["text_role"]),
            "text_ja": str(expected["text_ja"]),
            "format_signature": str(expected["format_signature"]),
            "control_signature": str(expected["control_signature"]),
        })

    dst = output_dir / _reference_text.REFERENCE_TEXT_PATH
    runtime_rows.sort(key=lambda row: (str(row["text_type"]), int(row["string_id"])))
    _reference_text.write_csv_rows(dst, runtime_rows, _reference_text.REFERENCE_TEXT_FIELDNAMES)

    stale_doc_dst = output_dir / _reference_text.REFERENCE_TEXT_SOURCE_DOC_PATH
    if stale_doc_dst.is_file():
        stale_doc_dst.unlink()
    stale_doc_dir = stale_doc_dst.parent
    if stale_doc_dir.is_dir() and not any(stale_doc_dir.iterdir()):
        stale_doc_dir.rmdir()

    for stale_runtime_dst in (
        output_dir / "text" / "referenced_strings.csv",
        output_dir / "text" / "game_text.csv",
    ):
        if stale_runtime_dst.is_file():
            stale_runtime_dst.unlink()
    stale_text_dir = output_dir / "text"
    if stale_text_dir.is_dir() and not any(stale_text_dir.iterdir()):
        stale_text_dir.rmdir()

    doc_dst = ROOT / _reference_text.REFERENCE_TEXT_SOURCE_DOC_PATH
    _reference_text.write_csv_rows(doc_dst, source_doc_rows, _reference_text.REFERENCE_TEXT_SOURCE_DOC_FIELDNAMES)
    return [(dst, "csv_reference_text")]


def _write_ui_text(output_dir: Path) -> Path:
    path = output_dir / _localization.UI_TEXT_PATH
    _write_plain_csv(
        path,
        ("key", "chs", "cht", "ja", "en"),
        _localization.default_ui_text_rows(),
    )
    return path


def _write_global_runtime_template_02013500(output_dir: Path) -> Path:
    rom = _profile_runtime.load_gba_rom_bytes()
    start = GBA_GLOBAL_RUNTIME_TEMPLATE_08219238_ADDR - GBA_ROM_BASE
    end = start + _csv_data.GLOBAL_RUNTIME_02013500_SIZE
    if start < 0 or end > len(rom):
        raise ValueError("0x08219238 global runtime template is outside the GBA ROM image")
    template = bytes(rom[start:end])
    path = output_dir / _csv_data.GLOBAL_RUNTIME_TEMPLATE_PATH
    _write_plain_csv(
        path,
        ("offset", "value"),
        [
            {"offset": f"0x{index:03X}", "value": f"0x{value:02X}"}
            for index, value in enumerate(template)
        ],
    )
    return path


def _write_runtime_raw_tables(output_dir: Path) -> Path:
    rom = _profile_runtime.load_gba_rom_bytes()
    rows: list[dict[str, Any]] = [
        {
            "name": "profile_table",
            "size": len(profile := _profile_runtime.extract_gba_rom_profile_table(rom=rom)),
            "hex": profile.hex(),
        },
        {
            "name": "custom_profile_table",
            "size": int(_profile_runtime.GBA_CUSTOM_PROFILE_TABLE_SIZE),
            "hex": bytes(int(_profile_runtime.GBA_CUSTOM_PROFILE_TABLE_SIZE)).hex(),
        },
    ]
    for scenario_id in range(6):
        runtime_a = _officer_runtime.extract_gba_scenario_officer_runtime_a_table(scenario_id, rom=rom)
        rows.append({
            "name": f"scenario_{scenario_id}_officer_runtime_a",
            "size": len(runtime_a),
            "hex": runtime_a.hex(),
        })
    for scenario_id, count in enumerate(GBA_ANNUAL_APPEARANCE_COUNTS):
        record_pointer_offset = (
            GBA_ANNUAL_APPEARANCE_RECORD_POINTER_TABLE_081F6D10_ADDR
            - GBA_ROM_BASE
            + scenario_id * 4
        )
        year_pointer_offset = (
            GBA_ANNUAL_APPEARANCE_YEAR_POINTER_TABLE_081F6D28_ADDR
            - GBA_ROM_BASE
            + scenario_id * 4
        )
        record_addr = int.from_bytes(rom[record_pointer_offset:record_pointer_offset + 4], "little")
        year_addr = int.from_bytes(rom[year_pointer_offset:year_pointer_offset + 4], "little")
        record_start = record_addr - GBA_ROM_BASE
        year_start = year_addr - GBA_ROM_BASE
        records = bytes(rom[record_start:record_start + count * GBA_ANNUAL_APPEARANCE_RECORD_SIZE])
        years = bytes(rom[year_start:year_start + count])
        if len(records) != count * GBA_ANNUAL_APPEARANCE_RECORD_SIZE or len(years) != count:
            raise ValueError(f"scenario {scenario_id} annual appearance table is outside the GBA ROM image")
        rows.extend((
            {
                "name": f"annual_scenario_{scenario_id}_records",
                "size": len(records),
                "hex": records.hex(),
            },
            {
                "name": f"annual_scenario_{scenario_id}_years",
                "size": len(years),
                "hex": years.hex(),
            },
        ))
    path = output_dir / _csv_data.RUNTIME_RAW_TABLES_PATH
    _write_plain_csv(path, ("name", "size", "hex"), rows)
    return path


def build_csv_game_data_pack(source_dir: Path, output_dir: Path) -> dict[str, Any]:
    source_dir = source_dir.resolve()
    output_dir = output_dir.resolve()
    source_manifest = _load_source_manifest(source_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    old_asset_dir = os.environ.get(_assets.GBA_ASSET_DIR_ENV)
    os.environ[_assets.GBA_ASSET_DIR_ENV] = str(source_dir)
    try:
        import scenario_data

        states = [scenario_data.build_scenario(sid) for sid in sorted(scenario_data.SCENARIOS)]
    finally:
        if old_asset_dir is None:
            os.environ.pop(_assets.GBA_ASSET_DIR_ENV, None)
        else:
            os.environ[_assets.GBA_ASSET_DIR_ENV] = old_asset_dir

    max_profile_index = max(
        int(getattr(officer, "gba_profile_index", -1))
        for state in states
        for officer in state.officers
    )
    city_names_en, officer_names_en = _load_sfc_english_names(max_profile_index)
    for state in states:
        _attach_language_columns(state, city_names_en, officer_names_en)

    state_fields = _fieldnames(GameState, skip={"cities", "forces", "officers", "battle"})
    city_fields = _fieldnames(City, skip={"name_ch"})
    force_fields = _fieldnames(Force)
    officer_fields = _fieldnames(Officer, skip={"name_ch"})

    written: list[tuple[Path, str]] = []
    summary_rows: list[dict[str, Any]] = []
    for state in states:
        sid = int(state.scenario_id)
        _csv_data.write_single_dataclass_csv(
            output_dir / _csv_data.STATE_TEMPLATE.format(scenario_id=sid),
            state,
            state_fields,
        )
        written.append((output_dir / _csv_data.STATE_TEMPLATE.format(scenario_id=sid), "csv_game_state"))
        _csv_data.write_dataclass_csv(
            output_dir / _csv_data.CITY_TEMPLATE.format(scenario_id=sid),
            list(state.cities),
            city_fields,
        )
        written.append((output_dir / _csv_data.CITY_TEMPLATE.format(scenario_id=sid), "csv_game_cities"))
        _csv_data.write_dataclass_csv(
            output_dir / _csv_data.FORCE_TEMPLATE.format(scenario_id=sid),
            list(state.forces),
            force_fields,
        )
        written.append((output_dir / _csv_data.FORCE_TEMPLATE.format(scenario_id=sid), "csv_game_forces"))
        _csv_data.write_dataclass_csv(
            output_dir / _csv_data.OFFICER_TEMPLATE.format(scenario_id=sid),
            list(state.officers),
            officer_fields,
        )
        written.append((output_dir / _csv_data.OFFICER_TEMPLATE.format(scenario_id=sid), "csv_game_officers"))

        active_forces = [force for force in state.forces if force.is_alive]
        scenario_meta = scenario_data.SCENARIOS[sid]
        summary_rows.append({
            "scenario_id": sid,
            "title": str(scenario_meta["title_chs"]),
            "title_chs": str(scenario_meta["title_chs"]),
            "title_cht": str(scenario_meta["title_cht"]),
            "title_ja": str(scenario_meta["title_ja"]),
            "title_en": str(scenario_meta["title_en"]),
            "year": int(state.current_year),
            "month": int(state.current_month),
            "city_count": len(state.cities),
            "force_count": len(state.forces),
            "active_force_count": len(active_forces),
            "officer_count": len(state.officers),
        })

    static_rows = []
    for city in states[0].cities:
        static_rows.append({
            "city_id": int(city.id),
            "city_name": str(city.name),
            "city_name_chs": str(city.name_chs),
            "city_name_cht": str(city.name_cht),
            "city_name_ja": str(city.name_ja),
            "city_name_en": str(city.name_en),
            "x": int(city.x),
            "y": int(city.y),
            "connected_cities": list(city.connected_cities),
            "merchant_static_flags": int(city.merchant_static_flags),
        })
    _write_plain_csv(
        output_dir / _csv_data.STATIC_CITY_PATH,
        (
            "city_id", "city_name", "city_name_chs", "city_name_cht", "city_name_ja", "city_name_en",
            "x", "y", "connected_cities", "merchant_static_flags",
        ),
        static_rows,
    )
    written.append((output_dir / _csv_data.STATIC_CITY_PATH, "csv_static_cities"))

    _write_plain_csv(
        output_dir / "scenarios.csv",
        (
            "scenario_id", "title", "title_chs", "title_cht", "title_ja", "title_en",
            "year", "month", "city_count", "force_count", "active_force_count", "officer_count",
        ),
        summary_rows,
    )
    written.append((output_dir / "scenarios.csv", "csv_scenario_index"))
    written.append((_write_ui_text(output_dir), "csv_ui_text"))
    written.append((_write_global_runtime_template_02013500(output_dir), "csv_global_runtime_template_02013500"))
    written.append((_write_runtime_raw_tables(output_dir), "csv_runtime_raw_tables"))

    written.extend(_write_reference_text(source_dir, output_dir))

    readme = output_dir / "README.txt"
    readme.write_text(
        "\n".join((
            "Sangokushi CSV-only gameplay data pack",
            "",
            "The standalone runtime reads this directory directly.",
            "All gameplay records are stored as UTF-8 CSV text.",
            "No binary runtime tables, images, audio files, or ROM files are included.",
            "",
        )),
        encoding="utf-8",
    )
    written.append((readme, "csv_game_data_readme"))

    entries = [_manifest_entry(path, output_dir, kind=kind) for path, kind in written]
    entries.sort(key=lambda entry: str(entry["path"]))
    manifest_payload = {
        "asset_format": _assets.GBA_CSV_GAME_DATA_FORMAT_ID,
        "source_asset_format": _assets.GBA_GAME_DATA_FORMAT_ID,
        "source_manifest_sha256": str(source_manifest.get("manifest_sha256", "")),
        "binary_runtime_tables_included": False,
        "media_exports_included": False,
        "rom_file_included": False,
        "entry_count": len(entries),
        "entries": entries,
    }
    raw_without_hash = json.dumps(
        manifest_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    manifest_payload["manifest_sha256"] = sha256(raw_without_hash).hexdigest()
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest_payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build CSV-only GBA gameplay data pack")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE_DIR, help="source gba_game_data directory")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR, help="output gba_csv_game_data directory")
    args = parser.parse_args(argv)

    manifest = build_csv_game_data_pack(args.source, args.output)
    print(f"CSV game data pack: entries={int(manifest['entry_count'])}")
    print(f"  source={args.source}")
    print(f"  output={args.output}")
    print(f"  manifest_sha256={manifest['manifest_sha256']}")
    print("  binary_runtime_tables_included=False")
    print("  media_exports_included=False")
    print("  rom_file_included=False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
