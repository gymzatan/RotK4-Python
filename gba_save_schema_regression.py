"""Strict save/schema regression fixtures for the post-boundary GBA port.

This quality gate locks the source-only strict-save surface.  It is not a new
playability boundary: v83 closed the original boundary inventory.  The purpose
here is to make later schema edits intentional by hashing:

- the dataclass field manifest consumed by strict JSON saves;
- a deterministic synthetic strict-save payload;
- a decode -> re-encode closure of that payload; and
- a companion staged snapshot payload produced from the same decoded state.

The fixture is deliberately ROM-independent so script-only CI can execute it.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict, fields, is_dataclass, MISSING
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import json

try:  # package layout
    from . import save_load as _save_load
    from . import structures as _structures
    from . import gba_snapshot as _snapshot
except Exception:  # standalone uploaded-file layout
    import save_load as _save_load  # type: ignore
    import structures as _structures  # type: ignore
    import gba_snapshot as _snapshot  # type: ignore

SAVE_SCHEMA_REGRESSION_VERSION = 1
SAVE_SCHEMA_REGRESSION_STAGE_NAME = "post_boundary_strict_save_schema_regression_stage"


@dataclass(frozen=True)
class GbaSaveSchemaRegressionEntry:
    name: str
    kind: str
    size: int
    sha256_hex: str
    metadata: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": str(self.name),
            "kind": str(self.kind),
            "size": int(self.size),
            "sha256_hex": str(self.sha256_hex),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class GbaSaveSchemaRegressionReport:
    ok: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    strict_save_version: int
    mismatches: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# Filled with hashes generated from the current post-boundary source bundle.
# These are source-only, so they are checked regardless of ROM availability.
EXPECTED_SAVE_SCHEMA_HASHES: dict[str, tuple[int, str]] = {
    "save_schema_dataclass_fields_json": (83874, "fe2070cc6bbd1453188a31e58ef4c23a6bae262156352b77e710fadb06e77a42"),
    "save_schema_synthetic_payload_json": (45411, "9a51eae092a67bfa26b11142b36f62fec912bbae0f0f976f36205280f89bdc31"),
    "save_schema_decode_reencode_payload_json": (45411, "9a51eae092a67bfa26b11142b36f62fec912bbae0f0f976f36205280f89bdc31"),
    "save_schema_decoded_snapshot_payload": (35347, "8f72b9df655c052404e131e4dd6ad2de75b0da9f580622c46b7c18fb0259b8d4"),
}


_DATACLASS_NAMES: tuple[str, ...] = (
    "CityTask",
    "CityPolicyTask",
    "Officer",
    "City",
    "Force",
    "BattleUnit",
    "BattleState",
    "GbaWarLaunchRecord",
    "GameState",
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, memoryview):
        return {"__bytes__": value.tobytes().hex()}
    if hasattr(value, "as_dict") and callable(getattr(value, "as_dict")):
        return _json_safe(value.as_dict())
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _stable_json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(_json_safe(dict(payload)), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaSaveSchemaRegressionEntry:
    raw = bytes(payload)
    return GbaSaveSchemaRegressionEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _field_default_kind(field: Any) -> str:
    if field.default is not MISSING:
        return "default"
    if field.default_factory is not MISSING:  # type: ignore[attr-defined]
        return "default_factory"
    return "required"


def _stable_field_type_name(owner_name: str, field_name: str, field_type: Any) -> str:
    """Keep the two legacy Optional field names stable on Python 3.14."""
    name = str(field_type)
    if owner_name == "GameState" and field_name in {"battle", "rng_seed"} and name.endswith(" | None"):
        return f"typing.Optional[{name[:-7]}]"
    return name


def build_strict_save_dataclass_field_manifest() -> dict[str, Any]:
    classes: dict[str, Any] = {}
    for name in _DATACLASS_NAMES:
        cls = getattr(_structures, name, None)
        if cls is None or not is_dataclass(cls):
            classes[name] = {"missing": True, "fields": []}
            continue
        field_rows: list[dict[str, Any]] = []
        for idx, f in enumerate(fields(cls)):
            field_rows.append({
                "index": idx,
                "name": f.name,
                "type": _stable_field_type_name(name, f.name, f.type),
                "default_kind": _field_default_kind(f),
                "init": bool(f.init),
                "repr": bool(f.repr),
                "compare": bool(f.compare),
            })
        classes[name] = {
            "missing": False,
            "field_count": len(field_rows),
            "fields": field_rows,
        }
    return {
        "schema_version": SAVE_SCHEMA_REGRESSION_VERSION,
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "dataclass_count": len(_DATACLASS_NAMES),
        "classes": classes,
    }


def build_synthetic_strict_save_state() -> Any:
    City = _structures.City
    Force = _structures.Force
    Officer = _structures.Officer
    BattleState = _structures.BattleState
    BattleUnit = _structures.BattleUnit
    GameState = _structures.GameState

    c0 = City(
        id=0,
        name="洛陽",
        name_ch="洛阳",
        force_id=0,
        governor_id=1,
        stationed_officers=[1, 2],
        population=543,
        gold=12345,
        food=23456,
        loyalty_people=76,
        development=88,
        flood_control=54,
        commerce=99,
        tech=111,
        draft_pool=2345,
        horses=345,
        crossbows=456,
        strong_crossbows=123,
        auto_crossbows=22,
        battering_rams=3,
        catapults=4,
        city_class=0x1A,
        merchant_bits=0xF000,
        gba_runtime_raw_record=bytes((i * 3 + 7) & 0xFF for i in range(0x5C)),
        gba_saved_city_work_raw=bytes((i * 5 + 1) & 0xFF for i in range(0x64)),
    )
    c1 = City(
        id=1,
        name="許昌",
        name_ch="许昌",
        force_id=1,
        governor_id=3,
        stationed_officers=[3],
        population=321,
        gold=2222,
        food=3333,
        loyalty_people=55,
        development=44,
        flood_control=33,
        commerce=66,
        tech=77,
        draft_pool=1111,
        city_class=0x02,
        gba_runtime_raw_record=bytes((i * 7 + 9) & 0xFF for i in range(0x5C)),
        gba_saved_city_work_raw=bytes((i * 11 + 2) & 0xFF for i in range(0x64)),
    )
    f0 = Force(
        id=0,
        name="曹操",
        ruler_id=1,
        cities=[0],
        officers=[1, 2],
        head_officer_id=1,
        head_city_id=0,
        directed_relations={1: 64},
        alliance_terms={1: 0x8C},
        city_report_levels={1: 7},
        target_force_slot=1,
        target_city_id=1,
        diplomacy_descriptor_field=1,
        gba_runtime_raw_record=bytes((i * 13 + 4) & 0xFF for i in range(0x38)),
    )
    f1 = Force(
        id=1,
        name="劉備",
        ruler_id=3,
        cities=[1],
        officers=[3],
        head_officer_id=3,
        head_city_id=1,
        directed_relations={0: 61},
        alliance_terms={0: 0x8C},
        gba_runtime_raw_record=bytes((i * 17 + 5) & 0xFF for i in range(0x38)),
    )
    o1 = Officer(
        id=1,
        name="曹操",
        name_ch="曹操",
        force_id=0,
        city_id=0,
        loyalty=100,
        leadership=92,
        martial=72,
        intelligence=91,
        politics=94,
        charm=96,
        unit_soldiers=1200,
        gba_profile_index=1,
        profile_family_id=5,
        profile_personality_byte=7,
        profile_hidden_traits_word=0x1234,
        gba_profile_raw_record=bytes((i * 19 + 6) & 0xFF for i in range(0x24)),
        gba_runtime_a_raw_record=bytes((i * 23 + 8) & 0xFF for i in range(0x14)),
        gba_runtime_b_raw_record=bytes((i * 29 + 10) & 0xFF for i in range(0x1C)),
    )
    o2 = Officer(
        id=2,
        name="夏侯惇",
        name_ch="夏侯惇",
        force_id=0,
        city_id=0,
        loyalty=93,
        leadership=82,
        martial=89,
        intelligence=63,
        politics=58,
        charm=75,
        unit_soldiers=900,
        gba_profile_index=2,
    )
    o3 = Officer(
        id=3,
        name="劉備",
        name_ch="刘备",
        force_id=1,
        city_id=1,
        loyalty=100,
        leadership=85,
        martial=72,
        intelligence=78,
        politics=80,
        charm=99,
        unit_soldiers=1000,
        gba_profile_index=3,
    )
    battle = BattleState(
        attacker_force_id=0,
        defender_force_id=1,
        current_battle_city_id=1,
        units=[
            BattleUnit(officer_id=1, force_id=0, x=2, y=3, soldiers=1200, morale=80),
            BattleUnit(officer_id=3, force_id=1, x=5, y=3, soldiers=1000, morale=75),
        ],
        terrain_low_layer=bytes([1] * 220),
        terrain_raw_layer=bytes([0] * 220),
        terrain_high_layer=bytes([0] * 220),
    )
    return GameState(
        current_year=208,
        current_month=7,
        active_force_id=0,
        cities=[c0, c1],
        forces=[f0, f1],
        officers=[o1, o2, o3],
        battle=battle,
        runtime_flags_02013500=0x00020040,
        gba_snapshot_summary_packet_raw=bytes(range(0x10)),
        gba_scenario_header_raw=bytes((i * 31 + 12) & 0xFF for i in range(0xA4)),
        gba_global_02013500_raw=bytes((i * 37 + 13) & 0xFF for i in range(0x588)),
        gba_last_per_city_work_table_raw=bytes((i * 41 + 14) & 0xFF for i in range(43 * 0x64)),
        gba_last_battle_current_city_work=bytes((i * 43 + 15) & 0xFF for i in range(0x64)),
        gba_last_battle_current_battle_work=bytes((i * 47 + 16) & 0xFF for i in range(0x1F8)),
        gba_work_0201ba70_raw=bytes((i * 3 + 17) & 0xFF for i in range(0x97)),
        gba_work_0201bb07_raw=bytes((i * 5 + 18) & 0xFF for i in range(0x10)),
        gba_work_0201bb17_raw=bytes((i * 7 + 19) & 0xFF for i in range(0x08)),
        gba_work_0200f724_raw=bytes((i * 9 + 20) & 0xFF for i in range(0x07)),
        gba_work_0200f72b_raw=bytes([0xAB]),
    )


def _strict_save_payload_json_bytes(state: Any, player_force_ids: list[int]) -> bytes:
    payload = _save_load._payload(state, player_force_ids)
    return _stable_json_bytes(payload)


def build_gba_save_schema_regression_manifest() -> dict[str, Any]:
    entries: list[GbaSaveSchemaRegressionEntry] = []

    schema_manifest = build_strict_save_dataclass_field_manifest()
    entries.append(_entry(
        "save_schema_dataclass_fields_json",
        "strict_save_schema",
        _stable_json_bytes(schema_manifest),
        dataclass_count=schema_manifest.get("dataclass_count", 0),
        strict_save_version=schema_manifest.get("strict_save_version", -1),
    ))

    state = build_synthetic_strict_save_state()
    payload_json = _strict_save_payload_json_bytes(state, [0])
    entries.append(_entry(
        "save_schema_synthetic_payload_json",
        "strict_save_payload",
        payload_json,
        player_force_ids=(0,),
        strict_save_version=int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
    ))

    decoded_state = _save_load._decode(json.loads(payload_json.decode("utf-8"))["state"])
    reencoded_json = _strict_save_payload_json_bytes(decoded_state, [0])
    entries.append(_entry(
        "save_schema_decode_reencode_payload_json",
        "strict_save_payload_closure",
        reencoded_json,
        byte_exact=(payload_json == reencoded_json),
    ))

    snapshot_payload = _snapshot.build_gba_main_snapshot_payload(decoded_state)
    entries.append(_entry(
        "save_schema_decoded_snapshot_payload",
        "strict_save_snapshot_payload",
        snapshot_payload,
        snapshot_size=len(snapshot_payload),
    ))

    entry_dicts = [entry.as_dict() for entry in entries]
    manifest = {
        "schema_version": SAVE_SCHEMA_REGRESSION_VERSION,
        "stage_name": SAVE_SCHEMA_REGRESSION_STAGE_NAME,
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_count": len(EXPECTED_SAVE_SCHEMA_HASHES),
        "decode_reencode_byte_exact": payload_json == reencoded_json,
        "boundary_count": current_remaining_boundary_count(),
    }
    manifest["manifest_sha256"] = sha256(_stable_json_bytes(manifest)).hexdigest()
    return manifest


def verify_gba_save_schema_regression(manifest: Mapping[str, Any] | None = None) -> GbaSaveSchemaRegressionReport:
    data = build_gba_save_schema_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_SAVE_SCHEMA_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing from manifest")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1
    if not bool(data.get("decode_reencode_byte_exact", False)):
        mismatches.append("strict save decode->reencode closure is not byte-exact")
    expected_boundary_count = current_remaining_boundary_count()
    if int(data.get("boundary_count", -1)) != expected_boundary_count:
        mismatches.append(
            "save schema regression boundary_count does not match the authoritative ledger: "
            f"expected={expected_boundary_count} actual={data.get('boundary_count')}"
        )
    return GbaSaveSchemaRegressionReport(
        ok=not mismatches,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_SAVE_SCHEMA_HASHES),
        strict_save_version=int(data.get("strict_save_version", -1)),
        mismatches=tuple(mismatches),
    )


def describe_gba_save_schema_regression(report_or_manifest: GbaSaveSchemaRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_save_schema_regression_manifest()
        report = verify_gba_save_schema_regression(manifest)
    elif isinstance(report_or_manifest, GbaSaveSchemaRegressionReport):
        report = report_or_manifest
        manifest = build_gba_save_schema_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_save_schema_regression(manifest)
    lines = [
        f"GBA strict save/schema regression v{SAVE_SCHEMA_REGRESSION_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
        f"  strict_save_version={int(report.strict_save_version)} manifest_sha256={manifest.get('manifest_sha256', '')}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_save_schema_regression(path: str | Path) -> str:
    payload = build_gba_save_schema_regression_manifest()
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def save_schema_regression_surface() -> dict[str, Any]:
    return {
        "schema_version": SAVE_SCHEMA_REGRESSION_VERSION,
        "stage_name": SAVE_SCHEMA_REGRESSION_STAGE_NAME,
        "strict_save_version": int(getattr(_save_load, "STRICT_SAVE_VERSION", -1)),
        "expected_count": len(EXPECTED_SAVE_SCHEMA_HASHES),
        "save_schema_regression_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    manifest = build_gba_save_schema_regression_manifest()
    report = verify_gba_save_schema_regression(manifest)
    for line in describe_gba_save_schema_regression(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "SAVE_SCHEMA_REGRESSION_VERSION", "SAVE_SCHEMA_REGRESSION_STAGE_NAME",
    "EXPECTED_SAVE_SCHEMA_HASHES", "GbaSaveSchemaRegressionEntry", "GbaSaveSchemaRegressionReport",
    "build_strict_save_dataclass_field_manifest", "build_synthetic_strict_save_state",
    "build_gba_save_schema_regression_manifest", "verify_gba_save_schema_regression",
    "describe_gba_save_schema_regression", "write_gba_save_schema_regression",
    "save_schema_regression_surface",
]
