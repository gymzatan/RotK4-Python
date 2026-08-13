"""Post-boundary static-data regression fixtures for GBA Sangokushi IV.

The boundary list is closed, so this module locks the static ROM data surfaces
that feed the runtime codecs.  It is complementary to ``gba_rom_integrity``:
that module hashes raw ROM windows, while this one also exercises the decoded
field views that Python code depends on.

Covered surfaces:
- profile ROM bank: ``0x082095C0``, ``462 * 0x24`` records;
- static city table: ``0x0821C724``, ``43 * 0x20`` records;
- scenario header table: file offset ``0x21C34C``, ``6 * 0xA4`` records.

The verifier is non-fatal when the GBA ROM image is not present, matching the
rest of the post-boundary quality tools.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import json

try:  # package layout
    from . import gba_profile_runtime as _profile
    from . import gba_runtime_codec as _runtime_codec
    from . import gba_rom_integrity as _rom_integrity
except Exception:  # standalone uploaded-file layout
    import gba_profile_runtime as _profile  # type: ignore
    import gba_runtime_codec as _runtime_codec  # type: ignore
    import gba_rom_integrity as _rom_integrity  # type: ignore

STATIC_DATA_REGRESSION_SCHEMA_VERSION = 1
STATIC_DATA_REGRESSION_STAGE_NAME = "post_boundary_static_data_v1"

GBA_SCENARIO_HEADER_TABLE_OFFSET = 0x21C34C
GBA_SCENARIO_HEADER_COUNT = 6
GBA_SCENARIO_HEADER_STRIDE = 0xA4
GBA_SCENARIO_HEADER_TABLE_SIZE = GBA_SCENARIO_HEADER_COUNT * GBA_SCENARIO_HEADER_STRIDE

GBA_STATIC_CITY_NAME_BYTES = 0x0C
GBA_STATIC_CITY_NEIGHBOR_OFFSET = 0x0C
GBA_STATIC_CITY_NEIGHBOR_COUNT = 0x0E
GBA_STATIC_CITY_X_OFFSET = 0x1A
GBA_STATIC_CITY_Y_OFFSET = 0x1B
GBA_STATIC_CITY_TRADE_FLAGS_OFFSET = 0x1C

# Golden hashes for the target ROM identity (SANGOKUSHI / ASXJ / C8 / v0).
# ``*_raw`` entries are raw ROM windows; ``*_decoded_json`` entries are stable
# JSON normalizations of the known decoded field views.
EXPECTED_STATIC_DATA_HASHES: dict[str, tuple[int, str]] = {
    "static_profile_rom_bank_raw": (0x40F8, "1384dbbe3fce4c2e8a7be29f5b52e8490fd8eaed92a2c8721ec3f8fad1b9d90d"),
    "static_profile_rom_bank_decoded_json": (0x1B0D8, "fd388f76fc547e6978da7695f722901acb910dc6c30eeaebb4ed98f3ae6873dd"),
    "static_city_table_raw": (0x0560, "4e705259d05d05f670c2c7dbf4ed4b68e6c09a25a55811bfc8a168a39365ca35"),
    "static_city_table_decoded_json": (0x1CD3, "9b4a7838ec11c7fb9bf0a028eb8a105c1b8d4632d2fc17f5e62ba610254048b3"),
    "scenario_header_table_raw": (0x03D8, "b345e2b8ea65e45908d1a8709d7250259de81b0f99724331dcb6f573c1190064"),
    "scenario_header_table_decoded_json": (1649, "19e760c0f5741af02ed70e9acd8defc3c937c6e4a9663e02de4e2503e5a3f543"),
}


@dataclass(frozen=True)
class GbaStaticDataEntry:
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
class GbaStaticDataRegressionReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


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


def _stable_json_bytes(payload: Any) -> bytes:
    return json.dumps(_json_safe(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaStaticDataEntry:
    raw = bytes(payload)
    return GbaStaticDataEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _rom_slice(rom: bytes | bytearray | memoryview, offset: int, size: int) -> bytes:
    start = int(offset)
    end = start + int(size)
    raw = bytes(rom)
    if start < 0 or end > len(raw):
        raise ValueError(f"ROM slice out of range: 0x{start:X}..0x{end:X}")
    return raw[start:end]


def decode_gba_static_city_record(raw: bytes | bytearray | memoryview, *, city_id: int = -1) -> dict[str, Any]:
    """Decode the known fields of one 0x20-byte static city record."""
    data = bytes(raw)
    if len(data) < int(_runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE):
        raise ValueError(f"static city record must be at least 0x20 bytes, got {len(data)}")
    name_window = data[:GBA_STATIC_CITY_NAME_BYTES]
    name = _profile.decode_gba_cp932_text(name_window)
    neighbors = tuple(
        int(v) for v in data[GBA_STATIC_CITY_NEIGHBOR_OFFSET:GBA_STATIC_CITY_NEIGHBOR_OFFSET + GBA_STATIC_CITY_NEIGHBOR_COUNT]
        if int(v) != 0xFF
    )
    return {
        "city_id": int(city_id),
        "name": name,
        "name_raw_hex": name_window.hex(),
        "neighbors": neighbors,
        "neighbor_count": len(neighbors),
        "x": int(data[GBA_STATIC_CITY_X_OFFSET]) & 0xFF,
        "y": int(data[GBA_STATIC_CITY_Y_OFFSET]) & 0xFF,
        "trade_flags": int(data[GBA_STATIC_CITY_TRADE_FLAGS_OFFSET]) & 0xFF,
        "tail_1d_1f_hex": data[0x1D:0x20].hex(),
    }


def decode_gba_static_city_table(raw_table: bytes | bytearray | memoryview) -> tuple[dict[str, Any], ...]:
    raw = bytes(raw_table)
    stride = int(_runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE)
    count = int(_runtime_codec.GBA_STATIC_CITY_COUNT)
    if len(raw) < stride * count:
        raise ValueError(f"static city table must be at least 0x{stride * count:X} bytes")
    return tuple(decode_gba_static_city_record(raw[i * stride:(i + 1) * stride], city_id=i) for i in range(count))


def _static_city_summary(records: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    edge_count = sum(int(rec.get("neighbor_count", 0)) for rec in records)
    reciprocal = 0
    edge_set = {(int(rec["city_id"]), int(n)) for rec in records for n in tuple(rec.get("neighbors", ()) or ())}
    for a, b in edge_set:
        if (b, a) in edge_set:
            reciprocal += 1
    trade_hist: dict[str, int] = {}
    max_x = max((int(rec.get("x", 0)) for rec in records), default=0)
    max_y = max((int(rec.get("y", 0)) for rec in records), default=0)
    for rec in records:
        flags = int(rec.get("trade_flags", 0)) & 0xFF
        trade_hist[f"0x{flags:02X}"] = trade_hist.get(f"0x{flags:02X}", 0) + 1
    return {
        "city_count": len(records),
        "directed_neighbor_edges": edge_count,
        "reciprocal_neighbor_edges": reciprocal,
        "max_x": max_x,
        "max_y": max_y,
        "trade_flag_histogram": trade_hist,
    }


def decode_gba_profile_rom_table(raw_table: bytes | bytearray | memoryview) -> tuple[dict[str, int | str], ...]:
    raw = bytes(raw_table)
    stride = int(_profile.GBA_PROFILE_STRIDE)
    count = int(_profile.GBA_PROFILE_ROM_COUNT)
    if len(raw) < stride * count:
        raise ValueError(f"profile ROM table must be at least 0x{stride * count:X} bytes")
    return tuple(
        dict(_profile.decode_gba_profile_record(raw[i * stride:(i + 1) * stride], profile_index=i))
        for i in range(count)
    )


def _profile_summary(records: tuple[dict[str, int | str], ...]) -> dict[str, Any]:
    totals = {"leadership": 0, "martial": 0, "intelligence": 0, "politics": 0, "charm": 0}
    family_hist: dict[str, int] = {}
    personality_hist: dict[str, int] = {}
    for rec in records:
        for key in totals:
            totals[key] += int(rec.get(key, 0))
        family = int(rec.get("profile_family_id", 0)) & 0xFF
        personality = int(rec.get("profile_personality_byte", 0)) & 0xFF
        family_hist[str(family)] = family_hist.get(str(family), 0) + 1
        personality_hist[str(personality)] = personality_hist.get(str(personality), 0) + 1
    return {
        "profile_count": len(records),
        "stat_totals": totals,
        "distinct_family_ids": len(family_hist),
        "distinct_personality_bytes": len(personality_hist),
        "family_histogram_sha256": _hash_bytes(_stable_json_bytes(family_hist)),
        "personality_histogram_sha256": _hash_bytes(_stable_json_bytes(personality_hist)),
    }


def decode_gba_scenario_header_table(raw_table: bytes | bytearray | memoryview) -> tuple[dict[str, Any], ...]:
    raw = bytes(raw_table)
    if len(raw) < GBA_SCENARIO_HEADER_TABLE_SIZE:
        raise ValueError(f"scenario header table must be at least 0x{GBA_SCENARIO_HEADER_TABLE_SIZE:X} bytes")
    out: list[dict[str, Any]] = []
    for sid in range(GBA_SCENARIO_HEADER_COUNT):
        rec = raw[sid * GBA_SCENARIO_HEADER_STRIDE:(sid + 1) * GBA_SCENARIO_HEADER_STRIDE]
        halfwords = tuple(int(rec[i]) | (int(rec[i + 1]) << 8) for i in range(0, 0x20, 2))
        out.append({
            "scenario_id": sid,
            "year": halfwords[0],
            "first_16_halfwords": halfwords,
            "header_sha256": _hash_bytes(rec),
            "raw_head_hex": rec[:0x20].hex(),
        })
    return tuple(out)


def _scenario_header_summary(records: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    years = tuple(int(rec.get("year", 0)) for rec in records)
    return {
        "scenario_count": len(records),
        "years": years,
        "min_year": min(years) if years else 0,
        "max_year": max(years) if years else 0,
    }


def build_gba_static_data_regression_entries(*, rom: bytes | None = None) -> tuple[GbaStaticDataEntry, ...]:
    if rom is None:
        loaded = _rom_integrity.load_gba_rom_bytes()
        if loaded is None:
            raise FileNotFoundError("GBA ROM image not available in this layout")
        rom = loaded
    raw_rom = bytes(rom)
    entries: list[GbaStaticDataEntry] = []

    profile_raw = _profile.extract_gba_rom_profile_table(rom=raw_rom)
    profile_decoded = decode_gba_profile_rom_table(profile_raw)
    profile_decoded_bytes = _stable_json_bytes(profile_decoded)
    entries.append(_entry("static_profile_rom_bank_raw", "profile_rom_bank_raw", profile_raw, record_count=int(_profile.GBA_PROFILE_ROM_COUNT), stride=int(_profile.GBA_PROFILE_STRIDE)))
    entries.append(_entry("static_profile_rom_bank_decoded_json", "profile_rom_bank_decoded", profile_decoded_bytes, **_profile_summary(profile_decoded)))

    city_raw = _runtime_codec.extract_static_city_table(rom=raw_rom)
    city_decoded = decode_gba_static_city_table(city_raw)
    city_decoded_bytes = _stable_json_bytes(city_decoded)
    entries.append(_entry("static_city_table_raw", "static_city_table_raw", city_raw, record_count=int(_runtime_codec.GBA_STATIC_CITY_COUNT), stride=int(_runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE)))
    entries.append(_entry("static_city_table_decoded_json", "static_city_table_decoded", city_decoded_bytes, **_static_city_summary(city_decoded)))

    header_raw = _rom_slice(raw_rom, GBA_SCENARIO_HEADER_TABLE_OFFSET, GBA_SCENARIO_HEADER_TABLE_SIZE)
    header_decoded = decode_gba_scenario_header_table(header_raw)
    header_decoded_bytes = _stable_json_bytes(header_decoded)
    entries.append(_entry("scenario_header_table_raw", "scenario_header_table_raw", header_raw, record_count=GBA_SCENARIO_HEADER_COUNT, stride=GBA_SCENARIO_HEADER_STRIDE))
    entries.append(_entry("scenario_header_table_decoded_json", "scenario_header_table_decoded", header_decoded_bytes, **_scenario_header_summary(header_decoded)))

    return tuple(entries)


def build_gba_static_data_regression_manifest(*, include_rom: bool = True) -> dict[str, Any]:
    entries: tuple[GbaStaticDataEntry, ...] = ()
    rom_available = False
    skipped_reason = ""
    if include_rom:
        try:
            entries = build_gba_static_data_regression_entries()
            rom_available = True
        except FileNotFoundError as exc:
            skipped_reason = str(exc)
    entry_dicts = [entry.as_dict() for entry in entries]
    body = {
        "schema_version": STATIC_DATA_REGRESSION_SCHEMA_VERSION,
        "stage_name": STATIC_DATA_REGRESSION_STAGE_NAME,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_count": len(EXPECTED_STATIC_DATA_HASHES),
    }
    body["manifest_sha256"] = _hash_bytes(_stable_json_bytes(body))
    return body


def verify_gba_static_data_regression(manifest: Mapping[str, Any] | None = None) -> GbaStaticDataRegressionReport:
    data = build_gba_static_data_regression_manifest() if manifest is None else dict(manifest)
    rom_available = bool(data.get("rom_available", False))
    skipped_reason = str(data.get("skipped_reason", ""))
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    if rom_available:
        for name, (expected_size, expected_hash) in EXPECTED_STATIC_DATA_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"{name}: missing from manifest")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(entry.get('size', -1)):X}")
            if str(entry.get("sha256_hex", "")) != str(expected_hash):
                mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            else:
                matched += 1
    return GbaStaticDataRegressionReport(
        ok=not mismatches,
        available=rom_available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_STATIC_DATA_HASHES),
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not rom_available else "",
    )


def describe_gba_static_data_regression(report_or_manifest: GbaStaticDataRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_static_data_regression_manifest()
        report = verify_gba_static_data_regression(manifest)
    elif isinstance(report_or_manifest, GbaStaticDataRegressionReport):
        report = report_or_manifest
        manifest = build_gba_static_data_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_static_data_regression(manifest)
    lines = [
        f"GBA static data regression v{STATIC_DATA_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    if not report.available:
        lines.append(f"  ROM-backed static fixtures skipped: {report.skipped_reason or 'ROM unavailable'}")
    else:
        lines.append(f"  manifest_sha256={manifest.get('manifest_sha256', '')}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_static_data_regression_manifest(path: str | Path, *, include_rom: bool = True) -> str:
    payload = build_gba_static_data_regression_manifest(include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_static_data_regression_manifest(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("static data regression manifest root must be a JSON object")
    return data


def static_data_regression_surface() -> dict[str, Any]:
    return {
        "schema_version": STATIC_DATA_REGRESSION_SCHEMA_VERSION,
        "stage_name": STATIC_DATA_REGRESSION_STAGE_NAME,
        "static_data_regression_modeled": True,
        "profile_record_count": int(_profile.GBA_PROFILE_ROM_COUNT),
        "static_city_record_count": int(_runtime_codec.GBA_STATIC_CITY_COUNT),
        "scenario_header_count": GBA_SCENARIO_HEADER_COUNT,
        "expected_count": len(EXPECTED_STATIC_DATA_HASHES),
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    rep = verify_gba_static_data_regression()
    for line in describe_gba_static_data_regression(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "STATIC_DATA_REGRESSION_SCHEMA_VERSION", "STATIC_DATA_REGRESSION_STAGE_NAME",
    "EXPECTED_STATIC_DATA_HASHES", "GbaStaticDataEntry", "GbaStaticDataRegressionReport",
    "decode_gba_static_city_record", "decode_gba_static_city_table",
    "decode_gba_profile_rom_table", "decode_gba_scenario_header_table",
    "build_gba_static_data_regression_entries", "build_gba_static_data_regression_manifest",
    "verify_gba_static_data_regression", "describe_gba_static_data_regression",
    "write_gba_static_data_regression_manifest", "read_gba_static_data_regression_manifest",
    "static_data_regression_surface",
]
