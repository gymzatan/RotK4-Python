"""Post-boundary battle resource regression fixtures for GBA Sangokushi IV.

The gameplay boundary list is closed.  This module extends the quality layer to
all extracted or ROM-backed battle map resources rather than a few sentinel maps.  It walks
both native terrain families:

- compact family: 51 map classes, resource indices ``map_class+0x2D`` and
  ``map_class+0x85`` with visual index ``map_class+0xDD``;
- direct family: 96 map classes, resource indices ``map_class+0x00`` and
  ``map_class+0x58`` with visual index ``map_class+0xB0``.

For each map class it exercises the exact decompressor, terrain unpacker, visual
resource selector, and layer summaries.  The aggregate hashes below are golden
values for the target asset/ROM identity (``SANGOKUSHI / ASXJ / C8 / version
0``).  The fixture can run from ``gba_extracted_assets`` without consulting the
ROM image, and remains non-fatal when neither asset pack nor ROM is present.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import json

try:  # package layout
    from . import gba_assets as _assets
    from . import gba_battle_rom as _battle_rom
except Exception:  # standalone uploaded-file layout
    import gba_assets as _assets  # type: ignore
    import gba_battle_rom as _battle_rom  # type: ignore

BATTLE_RESOURCE_REGRESSION_SCHEMA_VERSION = 1
BATTLE_RESOURCE_REGRESSION_STAGE_NAME = "post_boundary_battle_resource_map_v1"

# Map-family order is fixed for aggregate hashing.  Do not change without
# bumping the schema version: compact first, then direct; classes ascending.
BATTLE_MAP_FAMILY_ORDER: tuple[tuple[str, int, int], ...] = (
    ("compact", 0, int(_battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT)),
    ("direct", 1, int(_battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT)),
)
EXPECTED_BATTLE_MAP_ENTRY_COUNT = sum(count for _family, _mode, count in BATTLE_MAP_FAMILY_ORDER)
EXPECTED_BATTLE_MAP_AGGREGATE_HASHES: dict[str, tuple[int, str]] = {
    "all_terrain_raw_layers": (0x7E54, "980d4ef29df007a07c50c1a57469bd9b37a303039ab25506941f6794be27f8a2"),
    "all_terrain_low_layers": (0x7E54, "19f0d7eef440a655122236a8bc592c348ae387490d187af0f24e818f295729d0"),
    "all_terrain_high_layers": (0x7E54, "f634dcb64436ce0bcdaf00001f716f4f004b17c251f7487b503285270adccdc0"),
    "all_visual_payloads": (0x71700, "f65ba657a29b51916be25666d624baa446d029be96cf17608e6607c9be85e15c"),
}


@dataclass(frozen=True)
class GbaBattleMapResourceEntry:
    name: str
    family: str
    map_class: int
    mode_flag: int
    raw_resource_index: int
    packed_resource_index: int
    visual_resource_index: int
    raw_resource_offset: int
    packed_resource_offset: int
    visual_resource_offset: int
    raw_size: int
    low_size: int
    high_size: int
    visual_size: int
    raw_sha256: str
    low_sha256: str
    high_sha256: str
    visual_sha256: str
    summary: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return _json_safe(asdict(self))


@dataclass(frozen=True)
class GbaBattleResourceRegressionReport:
    ok: bool
    available: bool
    asset_available: bool
    rom_available: bool
    resource_source: str
    entry_count: int
    expected_entry_count: int
    matched_aggregate_count: int
    expected_aggregate_count: int
    full_visual_count: int
    compact_entry_count: int
    direct_entry_count: int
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


def _stable_json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(_json_safe(dict(payload)), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _map_name(family: str, map_class: int, mode_flag: int) -> str:
    return f"battle_map_{family}_m{int(map_class):02X}_mode{int(mode_flag)}"


def _iter_map_specs() -> tuple[tuple[str, int, int], ...]:
    specs: list[tuple[str, int, int]] = []
    for family, mode_flag, count in BATTLE_MAP_FAMILY_ORDER:
        for map_class in range(int(count)):
            specs.append((str(family), int(mode_flag), int(map_class)))
    return tuple(specs)


def _assets_available() -> bool:
    try:
        return bool(_assets.extracted_assets_available())
    except Exception:
        return False


def build_gba_battle_resource_regression_entries(*, rom: bytes | None = None) -> tuple[GbaBattleMapResourceEntry, ...]:
    """Build per-map terrain/visual resource entries for all battle maps."""
    if rom is None and not _assets_available():
        rom = _battle_rom.load_gba_rom_bytes()
    entries: list[GbaBattleMapResourceEntry] = []
    for family, mode_flag, map_class in _iter_map_specs():
        raw_idx, packed_idx = _battle_rom.gba_battle_terrain_resource_indices(map_class=map_class, mode_flag=mode_flag)
        visual_idx = _battle_rom.gba_battle_visual_resource_index(map_class=map_class, mode_flag=mode_flag)
        layers = _battle_rom.load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=rom)
        visual_payload = _battle_rom.decompress_gba_battle_visual_resource(map_class=map_class, mode_flag=mode_flag, rom=rom)
        entries.append(GbaBattleMapResourceEntry(
            name=_map_name(family, map_class, mode_flag),
            family=family,
            map_class=map_class,
            mode_flag=mode_flag,
            raw_resource_index=int(raw_idx),
            packed_resource_index=int(packed_idx),
            visual_resource_index=int(visual_idx),
            raw_resource_offset=int(_battle_rom.gba_battle_terrain_resource_offset(raw_idx, rom)),
            packed_resource_offset=int(_battle_rom.gba_battle_terrain_resource_offset(packed_idx, rom)),
            visual_resource_offset=int(_battle_rom.gba_battle_terrain_resource_offset(visual_idx, rom)),
            raw_size=len(layers.raw_layer),
            low_size=len(layers.low_layer),
            high_size=len(layers.high_layer),
            visual_size=len(visual_payload),
            raw_sha256=_hash_bytes(layers.raw_layer),
            low_sha256=_hash_bytes(layers.low_layer),
            high_sha256=_hash_bytes(layers.high_layer),
            visual_sha256=_hash_bytes(visual_payload),
            summary=layers.summary(),
        ))
    return tuple(entries)


def _aggregate_entries(entries: tuple[GbaBattleMapResourceEntry, ...], *, rom: bytes | None = None) -> dict[str, dict[str, Any]]:
    """Return aggregate hashes in the fixed map-family order.

    The per-entry dataclass stores only hashes, so this helper reloads payloads
    by resource index for aggregate bytes.  It is intentionally separate to keep
    JSON manifests compact while still locking end-to-end byte streams.
    """
    if rom is None and not _assets_available():
        rom = _battle_rom.load_gba_rom_bytes()
    raw_all = bytearray()
    low_all = bytearray()
    high_all = bytearray()
    visual_all = bytearray()
    for entry in entries:
        layers = _battle_rom.load_gba_battle_terrain_layers(
            map_class=int(entry.map_class),
            mode_flag=int(entry.mode_flag),
            rom=rom,
        )
        raw_all.extend(layers.raw_layer)
        low_all.extend(layers.low_layer)
        high_all.extend(layers.high_layer)
        visual_all.extend(_battle_rom.decompress_gba_battle_visual_resource(
            map_class=int(entry.map_class),
            mode_flag=int(entry.mode_flag),
            rom=rom,
        ))
    return {
        "all_terrain_raw_layers": {"size": len(raw_all), "sha256_hex": _hash_bytes(raw_all)},
        "all_terrain_low_layers": {"size": len(low_all), "sha256_hex": _hash_bytes(low_all)},
        "all_terrain_high_layers": {"size": len(high_all), "sha256_hex": _hash_bytes(high_all)},
        "all_visual_payloads": {"size": len(visual_all), "sha256_hex": _hash_bytes(visual_all)},
    }


def build_gba_battle_resource_regression_manifest(*, include_rom: bool = True) -> dict[str, Any]:
    entries: tuple[GbaBattleMapResourceEntry, ...] = ()
    aggregates: dict[str, dict[str, Any]] = {}
    asset_available = _assets_available()
    rom_available = False
    resource_available = False
    resource_source = ""
    skipped_reason = ""
    if asset_available:
        resource_available = True
        resource_source = "asset_pack"
        entries = build_gba_battle_resource_regression_entries(rom=None)
        aggregates = _aggregate_entries(entries, rom=None)
    elif include_rom:
        try:
            rom = _battle_rom.load_gba_rom_bytes()
            rom_available = True
            resource_available = True
            resource_source = "rom"
        except FileNotFoundError as exc:
            rom = b""
            skipped_reason = str(exc)
        if rom_available:
            entries = build_gba_battle_resource_regression_entries(rom=rom)
            aggregates = _aggregate_entries(entries, rom=rom)
    else:
        skipped_reason = "battle resource regression requires an extracted asset pack when ROM reads are disabled"
    family_counts: dict[str, int] = {}
    visual_size_histogram: dict[str, int] = {}
    for entry in entries:
        family_counts[entry.family] = family_counts.get(entry.family, 0) + 1
        key = f"0x{int(entry.visual_size):04X}"
        visual_size_histogram[key] = visual_size_histogram.get(key, 0) + 1
    body = {
        "schema_version": BATTLE_RESOURCE_REGRESSION_SCHEMA_VERSION,
        "stage_name": BATTLE_RESOURCE_REGRESSION_STAGE_NAME,
        "resource_available": bool(resource_available),
        "asset_available": bool(asset_available),
        "rom_available": bool(rom_available),
        "resource_source": resource_source,
        "skipped_reason": skipped_reason,
        "expected_entry_count": EXPECTED_BATTLE_MAP_ENTRY_COUNT,
        "entry_count": len(entries),
        "family_counts": family_counts,
        "visual_size_histogram": visual_size_histogram,
        "expected_aggregate_count": len(EXPECTED_BATTLE_MAP_AGGREGATE_HASHES),
        "aggregates": aggregates,
        "entries": [entry.as_dict() for entry in entries],
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
    return body


def verify_gba_battle_resource_regression(manifest: Mapping[str, Any] | None = None) -> GbaBattleResourceRegressionReport:
    data = build_gba_battle_resource_regression_manifest() if manifest is None else dict(manifest)
    entries = [dict(item) for item in data.get("entries", ()) if isinstance(item, Mapping)]
    aggregates = {str(k): dict(v) for k, v in dict(data.get("aggregates", {}) or {}).items() if isinstance(v, Mapping)}
    available = bool(data.get("resource_available", data.get("rom_available", False)))
    asset_available = bool(data.get("asset_available", False))
    rom_available = bool(data.get("rom_available", False))
    resource_source = str(data.get("resource_source", "rom" if rom_available else "asset_pack" if asset_available else ""))
    skipped_reason = str(data.get("skipped_reason", ""))
    mismatches: list[str] = []
    matched_aggregates = 0
    compact_count = sum(1 for entry in entries if str(entry.get("family")) == "compact")
    direct_count = sum(1 for entry in entries if str(entry.get("family")) == "direct")
    full_visual_count = sum(1 for entry in entries if int(entry.get("visual_size", 0)) == int(_battle_rom.GBA_BATTLE_VISUAL_COPY_SIZE))

    if available:
        if len(entries) != EXPECTED_BATTLE_MAP_ENTRY_COUNT:
            mismatches.append(f"entry count expected={EXPECTED_BATTLE_MAP_ENTRY_COUNT} actual={len(entries)}")
        if compact_count != int(_battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT):
            mismatches.append(f"compact entry count expected={_battle_rom.GBA_BATTLE_TERRAIN_COMPACT_CLASS_COUNT} actual={compact_count}")
        if direct_count != int(_battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT):
            mismatches.append(f"direct entry count expected={_battle_rom.GBA_BATTLE_TERRAIN_DIRECT_CLASS_COUNT} actual={direct_count}")
        for entry in entries:
            name = str(entry.get("name", "?"))
            for key in ("raw_size", "low_size", "high_size"):
                if int(entry.get(key, -1)) != int(_battle_rom.GBA_BATTLE_GRID_CELL_COUNT):
                    mismatches.append(f"{name}: {key} expected={_battle_rom.GBA_BATTLE_GRID_CELL_COUNT} actual={entry.get(key)}")
            visual_size = int(entry.get("visual_size", -1))
            if visual_size not in (int(_battle_rom.GBA_BATTLE_GRID_CELL_COUNT), int(_battle_rom.GBA_BATTLE_VISUAL_COPY_SIZE)):
                mismatches.append(f"{name}: unexpected visual size 0x{visual_size:X}")
        for name, (expected_size, expected_hash) in EXPECTED_BATTLE_MAP_AGGREGATE_HASHES.items():
            agg = aggregates.get(name)
            if agg is None:
                mismatches.append(f"{name}: aggregate missing")
                continue
            if int(agg.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(agg.get('size', -1)):X}")
            if str(agg.get("sha256_hex", "")) != expected_hash:
                mismatches.append(f"{name}: sha256 expected={expected_hash} actual={agg.get('sha256_hex')}")
            else:
                matched_aggregates += 1
    return GbaBattleResourceRegressionReport(
        ok=not mismatches,
        available=available,
        asset_available=asset_available,
        rom_available=rom_available,
        resource_source=resource_source,
        entry_count=len(entries),
        expected_entry_count=EXPECTED_BATTLE_MAP_ENTRY_COUNT,
        matched_aggregate_count=matched_aggregates,
        expected_aggregate_count=len(EXPECTED_BATTLE_MAP_AGGREGATE_HASHES),
        full_visual_count=full_visual_count,
        compact_entry_count=compact_count,
        direct_entry_count=direct_count,
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not available else "",
    )


def describe_gba_battle_resource_regression(report_or_manifest: GbaBattleResourceRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_battle_resource_regression_manifest()
        report = verify_gba_battle_resource_regression(manifest)
    elif isinstance(report_or_manifest, GbaBattleResourceRegressionReport):
        report = report_or_manifest
        manifest = build_gba_battle_resource_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_battle_resource_regression(manifest)
    lines = [
        f"GBA battle resource regression v{BATTLE_RESOURCE_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)}/{int(report.expected_entry_count)} "
        f"aggregates={int(report.matched_aggregate_count)}/{int(report.expected_aggregate_count)} "
        f"visual_full={int(report.full_visual_count)}",
    ]
    if not report.available:
        lines.append(f"  battle-map fixtures skipped: {report.skipped_reason or 'asset pack and ROM unavailable'}")
    else:
        lines.append(f"  manifest_sha256={manifest.get('manifest_sha256', '')}")
        lines.append(f"  source={report.resource_source or 'unknown'} families: compact={int(report.compact_entry_count)} direct={int(report.direct_entry_count)}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_battle_resource_regression_manifest(path: str | Path, *, include_rom: bool = True) -> str:
    payload = build_gba_battle_resource_regression_manifest(include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_battle_resource_regression_manifest(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("battle resource regression manifest root must be a JSON object")
    return data


def battle_resource_regression_surface() -> dict[str, Any]:
    asset_available = _assets_available()
    rom_available = False
    try:
        rom_available = _battle_rom.load_gba_rom_bytes() is not None
    except FileNotFoundError:
        rom_available = False
    return {
        "schema_version": BATTLE_RESOURCE_REGRESSION_SCHEMA_VERSION,
        "stage_name": BATTLE_RESOURCE_REGRESSION_STAGE_NAME,
        "resource_available": bool(asset_available or rom_available),
        "asset_available": bool(asset_available),
        "rom_available": bool(rom_available),
        "expected_entry_count": EXPECTED_BATTLE_MAP_ENTRY_COUNT,
        "expected_aggregate_count": len(EXPECTED_BATTLE_MAP_AGGREGATE_HASHES),
        "battle_resource_regression_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    rep = verify_gba_battle_resource_regression()
    for line in describe_gba_battle_resource_regression(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "BATTLE_RESOURCE_REGRESSION_SCHEMA_VERSION",
    "BATTLE_RESOURCE_REGRESSION_STAGE_NAME",
    "BATTLE_MAP_FAMILY_ORDER",
    "EXPECTED_BATTLE_MAP_ENTRY_COUNT",
    "EXPECTED_BATTLE_MAP_AGGREGATE_HASHES",
    "GbaBattleMapResourceEntry",
    "GbaBattleResourceRegressionReport",
    "build_gba_battle_resource_regression_entries",
    "build_gba_battle_resource_regression_manifest",
    "verify_gba_battle_resource_regression",
    "describe_gba_battle_resource_regression",
    "write_gba_battle_resource_regression_manifest",
    "read_gba_battle_resource_regression_manifest",
    "battle_resource_regression_surface",
]
