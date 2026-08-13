"""Quality corpus for the GBA Sangokushi IV reconstruction.

The whole-ROM boundary ledger remains open.  This corpus protects deterministic
ROM-backed outputs and byte-runtime products while those listed boundaries are
closed; passing this corpus is not evidence that the whole reconstruction is
complete.

The corpus is intentionally source-only friendly.  If the GBA ROM image is not
present, ROM-backed entries are marked as skipped and verification remains OK so
script-only bundles can still run.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json
import os

try:  # package layout
    from . import gba_battle_rom as _battle_rom
    from . import gba_rom_integrity as _rom_integrity
    from . import gba_trace_fixtures as _trace_fixtures
    from . import gba_snapshot as _snapshot
    from . import gba_scenario_regression as _scenario_regression
    from . import gba_battle_resource_regression as _battle_resource_regression
    from . import gba_static_data_regression as _static_data_regression
    from . import gba_command_surface_regression as _command_surface_regression
    from . import gba_battle_label_regression as _battle_label_regression
    from . import gba_save_schema_regression as _save_schema_regression
    from . import gba_source_entrypoint_regression as _source_entrypoint_regression
    from . import gba_playthrough_regression as _playthrough_regression
    from . import gba_turn_regression as _turn_regression
    from . import gba_rng_fixture_regression as _rng_fixture_regression
    from . import gba_wram_snapshot_corpus as _wram_snapshot_corpus
    from . import gba_save_payload_corpus as _save_payload_corpus
    from . import gba_text_message_regression as _text_message_regression
    from . import gba_battle_ai_regression as _battle_ai_regression
    from . import gba_visual_oam_regression as _visual_oam_regression
    from . import gba_performance_regression as _performance_regression
    from . import gba_package_manifest_regression as _package_manifest_regression
    from . import gba_manual_parity_regression as _manual_parity_regression
    from . import gba_emulator_diff_ledger as _emulator_diff_ledger
    from .structures import GameState, City, Force, Officer
except Exception:  # standalone uploaded-file layout
    import gba_battle_rom as _battle_rom  # type: ignore
    import gba_rom_integrity as _rom_integrity  # type: ignore
    import gba_trace_fixtures as _trace_fixtures  # type: ignore
    import gba_snapshot as _snapshot  # type: ignore
    import gba_scenario_regression as _scenario_regression  # type: ignore
    import gba_battle_resource_regression as _battle_resource_regression  # type: ignore
    import gba_static_data_regression as _static_data_regression  # type: ignore
    import gba_command_surface_regression as _command_surface_regression  # type: ignore
    import gba_battle_label_regression as _battle_label_regression  # type: ignore
    import gba_save_schema_regression as _save_schema_regression  # type: ignore
    import gba_source_entrypoint_regression as _source_entrypoint_regression  # type: ignore
    import gba_playthrough_regression as _playthrough_regression  # type: ignore
    import gba_turn_regression as _turn_regression  # type: ignore
    import gba_rng_fixture_regression as _rng_fixture_regression  # type: ignore
    import gba_wram_snapshot_corpus as _wram_snapshot_corpus  # type: ignore
    import gba_save_payload_corpus as _save_payload_corpus  # type: ignore
    import gba_text_message_regression as _text_message_regression  # type: ignore
    import gba_battle_ai_regression as _battle_ai_regression  # type: ignore
    import gba_visual_oam_regression as _visual_oam_regression  # type: ignore
    import gba_performance_regression as _performance_regression  # type: ignore
    import gba_package_manifest_regression as _package_manifest_regression  # type: ignore
    import gba_manual_parity_regression as _manual_parity_regression  # type: ignore
    import gba_emulator_diff_ledger as _emulator_diff_ledger  # type: ignore
    from structures import GameState, City, Force, Officer  # type: ignore

QUALITY_CORPUS_SCHEMA_VERSION = 20
QUALITY_CORPUS_STAGE_NAME = "post_boundary_quality_corpus_v20"


@dataclass(frozen=True)
class GbaQualityCorpusEntry:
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
class GbaQualityCorpusReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# Golden entries are intentionally few and high-value.  They cover:
# - exact custom battle-resource decompressor;
# - command-label atlas output;
# - terrain-grid resource unpacker, including the 0x1A mode special case;
# - visual/background resource family. Battle-map aggregates can now be supplied
#   by the extracted asset pack without consulting the ROM.
EXPECTED_ROM_BACKED_ENTRY_HASHES: dict[str, tuple[int, str]] = {
    "battle_command_label_atlas": (0x21C0, "86aa26d797c3b893093dcde8fd6d1e8a461965905fa9178a08d0d0f9307271aa"),
    "battle_resource_001C": (0x0C00, "9e7ad0346f12b0421ef3e860fbf0fcc5cb3c4a1fb286725c207a16691ebdd6b8"),
    "battle_resource_001D": (0x0C00, "41e358abb4f848cc2fa73a6a3674bc5159a9b984f7d7b711a25e614380fa518b"),
    "battle_resource_001E": (0x0800, "14a82e24f2d6d390a1a0acac5836283013e5fb64bd318f0068ded833bff6ea03"),
    "battle_resource_001F": (0x0580, "49ebeeba27297a9cc44bdfdcad063fd0d2e30e06a19fdc9f832a638b5ef24c52"),
    "terrain_low_m00_mode0": (0x00DC, "4d6edb58899dcdd58eb8b80b550970ca3c3779559092bf1c3f8e59100f5d978d"),
    "terrain_low_m1A_mode1": (0x00DC, "7d1add90061a75a3ba68b1c103173454ca7136719e903dda032a66d6c9536f4a"),
    "visual_m00_mode0": (0x0DC0, "ce0a6a73d029d919333d68054045050c6877e9c39d33d4f427a2bedad606eb67"),
}
EXPECTED_ROM_BACKED_ENTRY_HASHES.update(_scenario_regression.EXPECTED_SCENARIO_RUNTIME_HASHES)
for _agg_name, (_agg_size, _agg_hash) in _battle_resource_regression.EXPECTED_BATTLE_MAP_AGGREGATE_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"battle_map_{_agg_name}"] = (_agg_size, _agg_hash)

for _static_name, (_static_size, _static_hash) in _static_data_regression.EXPECTED_STATIC_DATA_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"static_data_{_static_name}"] = (_static_size, _static_hash)

for _command_name, (_command_size, _command_hash) in _command_surface_regression.EXPECTED_COMMAND_SURFACE_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"command_surface_{_command_name}"] = (_command_size, _command_hash)

for _label_name, (_label_size, _label_hash) in _battle_label_regression.EXPECTED_BATTLE_LABEL_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"battle_label_{_label_name}"] = (_label_size, _label_hash)

for _turn_name, (_turn_size, _turn_hash) in _turn_regression.EXPECTED_TURN_REGRESSION_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"turn_regression_{_turn_name}"] = (_turn_size, _turn_hash)
for _rng_name, (_rng_size, _rng_hash) in _rng_fixture_regression.EXPECTED_RNG_FIXTURE_ROM_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"rng_fixture_{_rng_name}"] = (_rng_size, _rng_hash)

for _wram_name, (_wram_size, _wram_hash) in _wram_snapshot_corpus.EXPECTED_WRAM_SNAPSHOT_ROM_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"wram_snapshot_{_wram_name}"] = (_wram_size, _wram_hash)
for _wram_name, (_wram_size, _wram_hash) in _wram_snapshot_corpus.EXPECTED_WRAM_SNAPSHOT_ROM_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"wram_snapshot_{_wram_name}"] = (_wram_size, _wram_hash)

for _savep_name, (_savep_size, _savep_hash) in _save_payload_corpus.EXPECTED_SAVE_PAYLOAD_ROM_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"save_payload_{_savep_name}"] = (_savep_size, _savep_hash)

for _text_name, (_text_size, _text_hash) in _text_message_regression.EXPECTED_TEXT_MESSAGE_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"text_message_{_text_name}"] = (_text_size, _text_hash)

for _visual_name, (_visual_size, _visual_hash) in _visual_oam_regression.EXPECTED_VISUAL_OAM_ROM_HASHES.items():
    EXPECTED_ROM_BACKED_ENTRY_HASHES[f"visual_oam_{_visual_name}"] = (_visual_size, _visual_hash)

EXPECTED_SOURCE_ONLY_ENTRY_HASHES: dict[str, tuple[int, str]] = {
    "rng_fixture_schema_smoke": (0, ""),
    "synthetic_snapshot_payload": (0, ""),
}
for _save_name, (_save_size, _save_hash) in _save_schema_regression.EXPECTED_SAVE_SCHEMA_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"save_schema_{_save_name}"] = (_save_size, _save_hash)
for _src_name, (_src_size, _src_hash) in _source_entrypoint_regression.EXPECTED_SOURCE_ENTRYPOINT_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"source_entrypoint_{_src_name}"] = (_src_size, _src_hash)
for _play_name, (_play_size, _play_hash) in _playthrough_regression.EXPECTED_PLAYTHROUGH_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"playthrough_{_play_name}"] = (_play_size, _play_hash)
for _rng_name, (_rng_size, _rng_hash) in _rng_fixture_regression.EXPECTED_RNG_FIXTURE_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"rng_fixture_{_rng_name}"] = (_rng_size, _rng_hash)

for _wram_name, (_wram_size, _wram_hash) in _wram_snapshot_corpus.EXPECTED_WRAM_SNAPSHOT_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"wram_snapshot_{_wram_name}"] = (_wram_size, _wram_hash)
for _wram_name, (_wram_size, _wram_hash) in _wram_snapshot_corpus.EXPECTED_WRAM_SNAPSHOT_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"wram_snapshot_{_wram_name}"] = (_wram_size, _wram_hash)

for _savep_name, (_savep_size, _savep_hash) in _save_payload_corpus.EXPECTED_SAVE_PAYLOAD_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"save_payload_{_savep_name}"] = (_savep_size, _savep_hash)

for _battle_ai_name, (_battle_ai_size, _battle_ai_hash) in _battle_ai_regression.EXPECTED_BATTLE_AI_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"battle_ai_{_battle_ai_name}"] = (_battle_ai_size, _battle_ai_hash)

for _visual_name, (_visual_size, _visual_hash) in _visual_oam_regression.EXPECTED_VISUAL_OAM_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"visual_oam_{_visual_name}"] = (_visual_size, _visual_hash)

for _perf_name, (_perf_size, _perf_hash) in _performance_regression.EXPECTED_PERFORMANCE_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"performance_{_perf_name}"] = (_perf_size, _perf_hash)

for _pkg_name, (_pkg_size, _pkg_hash) in _package_manifest_regression.EXPECTED_PACKAGE_MANIFEST_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"package_manifest_{_pkg_name}"] = (_pkg_size, _pkg_hash)

for _manual_name, (_manual_size, _manual_hash) in _manual_parity_regression.EXPECTED_MANUAL_PARITY_SOURCE_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"manual_parity_{_manual_name}"] = (_manual_size, _manual_hash)

for _ledger_name, (_ledger_size, _ledger_hash) in _emulator_diff_ledger.EXPECTED_EMULATOR_DIFF_LEDGER_HASHES.items():
    EXPECTED_SOURCE_ONLY_ENTRY_HASHES[f"emulator_diff_ledger_{_ledger_name}"] = (_ledger_size, _ledger_hash)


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


def _hash_bytes(payload: bytes | bytearray | memoryview) -> str:
    return sha256(bytes(payload)).hexdigest()


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaQualityCorpusEntry:
    raw = bytes(payload)
    return GbaQualityCorpusEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _stable_json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(_json_safe(dict(payload)), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def build_gba_quality_corpus(*, include_rom: bool = True) -> dict[str, Any]:
    """Build the current deterministic quality corpus.

    The returned dict is JSON-safe and includes a corpus-level SHA-256 over all
    entries.  ROM-backed entries are included only when the target GBA ROM is
    available and ``include_rom`` is true.
    """
    entries: list[GbaQualityCorpusEntry] = []
    rom_available = False
    skipped_reason = ""

    if include_rom:
        try:
            rom = _battle_rom.load_gba_rom_bytes()
            rom_available = True
        except FileNotFoundError as exc:
            rom = b""
            skipped_reason = str(exc)
        if rom_available:
            entries.append(_entry(
                "battle_command_label_atlas",
                "battle_resource",
                _battle_rom.read_gba_battle_command_label_atlas(rom),
                resource_index="0xA803",
                expected_size=0x21C0,
            ))
            for idx in (0x1C, 0x1D, 0x1E, 0x1F):
                entries.append(_entry(
                    f"battle_resource_{idx:04X}",
                    "battle_resource",
                    _battle_rom.decompress_battle_resource_exact(idx, rom=rom),
                    resource_index=idx,
                ))
            for map_class, mode_flag in ((0x00, 0), (0x1A, 1)):
                layers = _battle_rom.load_gba_battle_terrain_layers(map_class=map_class, mode_flag=mode_flag, rom=rom)
                entries.append(_entry(
                    f"terrain_low_m{map_class:02X}_mode{mode_flag}",
                    "terrain_low_layer",
                    layers.low_layer,
                    map_class=map_class,
                    mode_flag=mode_flag,
                    summary=layers.summary(),
                ))
            entries.append(_entry(
                "visual_m00_mode0",
                "battle_visual_resource",
                _battle_rom.decompress_gba_battle_visual_resource(map_class=0, mode_flag=0, rom=rom),
                map_class=0,
                mode_flag=0,
                summary=_battle_rom.gba_battle_visual_resource_summary(map_class=0, mode_flag=0, rom=rom),
            ))
            for scenario_entry in _scenario_regression.build_gba_scenario_runtime_entries(rom=rom):
                entries.append(GbaQualityCorpusEntry(
                    name=scenario_entry.name,
                    kind=scenario_entry.kind,
                    size=scenario_entry.size,
                    sha256_hex=scenario_entry.sha256_hex,
                    metadata={
                        "scenario_id": scenario_entry.scenario_id,
                        "section": scenario_entry.section,
                        **dict(scenario_entry.metadata),
                    },
                ))
            battle_manifest = _battle_resource_regression.build_gba_battle_resource_regression_manifest()
            for agg_name, aggregate in dict(battle_manifest.get("aggregates", {}) or {}).items():
                if not isinstance(aggregate, Mapping):
                    continue
                entries.append(GbaQualityCorpusEntry(
                    name=f"battle_map_{agg_name}",
                    kind="battle_map_resource_aggregate",
                    size=int(aggregate.get("size", 0)),
                    sha256_hex=str(aggregate.get("sha256_hex", "")),
                    metadata={
                        "battle_resource_regression_manifest_sha256": battle_manifest.get("manifest_sha256", ""),
                        "entry_count": battle_manifest.get("entry_count", 0),
                        "family_counts": battle_manifest.get("family_counts", {}),
                        "visual_size_histogram": battle_manifest.get("visual_size_histogram", {}),
                    },
                ))
            static_manifest = _static_data_regression.build_gba_static_data_regression_manifest()
            for static_entry in tuple(static_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
                if not isinstance(static_entry, Mapping):
                    continue
                entries.append(GbaQualityCorpusEntry(
                    name=f"static_data_{static_entry.get('name', '')}",
                    kind=str(static_entry.get("kind", "static_data")),
                    size=int(static_entry.get("size", 0)),
                    sha256_hex=str(static_entry.get("sha256_hex", "")),
                    metadata={
                        "static_data_regression_manifest_sha256": static_manifest.get("manifest_sha256", ""),
                        **dict(static_entry.get("metadata", {}) or {}),
                    },
                ))
            command_manifest = _command_surface_regression.build_gba_command_surface_regression_manifest()
            for command_entry in tuple(command_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
                if not isinstance(command_entry, Mapping):
                    continue
                entries.append(GbaQualityCorpusEntry(
                    name=f"command_surface_{command_entry.get('name', '')}",
                    kind=str(command_entry.get("kind", "command_surface")),
                    size=int(command_entry.get("size", 0)),
                    sha256_hex=str(command_entry.get("sha256_hex", "")),
                    metadata={
                        "command_surface_regression_manifest_sha256": command_manifest.get("manifest_sha256", ""),
                        **dict(command_entry.get("metadata", {}) or {}),
                    },
                ))
            label_manifest = _battle_label_regression.build_gba_battle_label_regression_manifest()
            for label_entry in tuple(label_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
                if not isinstance(label_entry, Mapping):
                    continue
                entries.append(GbaQualityCorpusEntry(
                    name=f"battle_label_{label_entry.get('name', '')}",
                    kind=str(label_entry.get("kind", "battle_label")),
                    size=int(label_entry.get("size", 0)),
                    sha256_hex=str(label_entry.get("sha256_hex", "")),
                    metadata={
                        "battle_label_regression_manifest_sha256": label_manifest.get("manifest_sha256", ""),
                        **dict(label_entry.get("metadata", {}) or {}),
                    },
                ))

            turn_manifest = _turn_regression.build_gba_turn_regression_manifest()
            for turn_entry in tuple(turn_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
                if not isinstance(turn_entry, Mapping):
                    continue
                entries.append(GbaQualityCorpusEntry(
                    name=f"turn_regression_{turn_entry.get('name', '')}",
                    kind=str(turn_entry.get("kind", "all_scenario_turn_smoke")),
                    size=int(turn_entry.get("size", 0)),
                    sha256_hex=str(turn_entry.get("sha256_hex", "")),
                    metadata={
                        "turn_regression_manifest_sha256": turn_manifest.get("manifest_sha256", ""),
                        "turn_regression_scenario_count": turn_manifest.get("scenario_count", 0),
                        "turn_regression_month_count": turn_manifest.get("month_count", 0),
                        **dict(turn_entry.get("metadata", {}) or {}),
                    },
                ))

    # Always include source-only entries that do not depend on the ROM.
    save_manifest = _save_schema_regression.build_gba_save_schema_regression_manifest()
    for save_entry in tuple(save_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(save_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"save_schema_{save_entry.get('name', '')}",
            kind=str(save_entry.get("kind", "strict_save_schema")),
            size=int(save_entry.get("size", 0)),
            sha256_hex=str(save_entry.get("sha256_hex", "")),
            metadata={
                "save_schema_regression_manifest_sha256": save_manifest.get("manifest_sha256", ""),
                "strict_save_version": save_manifest.get("strict_save_version", -1),
                **dict(save_entry.get("metadata", {}) or {}),
            },
        ))

    # Avoid recursive entrypoint execution when the source-only regression itself
    # launches this script as a child entrypoint.  Normal corpus/audit runs still
    # include the source-entrypoint matrix below.
    if not os.environ.get(_source_entrypoint_regression.SOURCE_ENTRYPOINT_CHILD_ENV):
        source_manifest = _source_entrypoint_regression.build_gba_source_entrypoint_regression_manifest()
        for source_entry in tuple(source_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
            if not isinstance(source_entry, Mapping):
                continue
            entries.append(GbaQualityCorpusEntry(
                name=f"source_entrypoint_{source_entry.get('name', '')}",
                kind=str(source_entry.get("kind", "source_only_import_entrypoint_matrix")),
                size=int(source_entry.get("size", 0)),
                sha256_hex=str(source_entry.get("sha256_hex", "")),
                metadata={
                    "source_entrypoint_regression_manifest_sha256": source_manifest.get("manifest_sha256", ""),
                    "source_entrypoint_script_count": source_manifest.get("script_count", 0),
                    **dict(source_entry.get("metadata", {}) or {}),
                },
            ))

    playthrough_manifest = _playthrough_regression.build_gba_playthrough_regression_manifest()
    for play_entry in tuple(playthrough_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(play_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"playthrough_{play_entry.get('name', '')}",
            kind=str(play_entry.get("kind", "cli_command_playthrough")),
            size=int(play_entry.get("size", 0)),
            sha256_hex=str(play_entry.get("sha256_hex", "")),
            metadata={
                "playthrough_regression_manifest_sha256": playthrough_manifest.get("manifest_sha256", ""),
                "playthrough_command_count": playthrough_manifest.get("command_count", 0),
                **dict(play_entry.get("metadata", {}) or {}),
            },
        ))

    rng_fixture_manifest = _rng_fixture_regression.build_gba_rng_fixture_regression_manifest(include_rom=include_rom)
    for rng_entry in tuple(rng_fixture_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(rng_entry, Mapping):
            continue
        if bool(dict(rng_entry.get("metadata", {}) or {}).get("rom_backed", False)) and not rom_available:
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"rng_fixture_{rng_entry.get('name', '')}",
            kind=str(rng_entry.get("kind", "rng_expected_call_fixture")),
            size=int(rng_entry.get("size", 0)),
            sha256_hex=str(rng_entry.get("sha256_hex", "")),
            metadata={
                "rng_fixture_regression_manifest_sha256": rng_fixture_manifest.get("manifest_sha256", ""),
                "rng_fixture_count": rng_fixture_manifest.get("fixture_count", 0),
                "rng_expected_call_count": rng_fixture_manifest.get("total_expected_call_count", 0),
                **dict(rng_entry.get("metadata", {}) or {}),
            },
        ))

    wram_manifest = _wram_snapshot_corpus.build_gba_wram_snapshot_corpus_manifest(include_rom=include_rom)
    for wram_entry in tuple(wram_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(wram_entry, Mapping):
            continue
        if bool(dict(wram_entry.get("metadata", {}) or {}).get("rom_backed", False)) and not rom_available:
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"wram_snapshot_{wram_entry.get('name', '')}",
            kind=str(wram_entry.get("kind", "wram_snapshot_corpus")),
            size=int(wram_entry.get("size", 0)),
            sha256_hex=str(wram_entry.get("sha256_hex", "")),
            metadata={
                "wram_snapshot_corpus_manifest_sha256": wram_manifest.get("manifest_sha256", ""),
                "wram_snapshot_closure_exact_count": wram_manifest.get("closure_exact_count", 0),
                "wram_snapshot_closure_count": wram_manifest.get("closure_count", 0),
                "wram_external_fixture_count": wram_manifest.get("external_fixture_count", 0),
                **dict(wram_entry.get("metadata", {}) or {}),
            },
        ))

    wram_manifest = _wram_snapshot_corpus.build_gba_wram_snapshot_corpus_manifest(root=Path(__file__).resolve().parent, include_rom=include_rom)
    for wram_entry in tuple(wram_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(wram_entry, Mapping):
            continue
        if bool(dict(wram_entry.get("metadata", {}) or {}).get("rom_backed", False)) and not rom_available:
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"wram_snapshot_{wram_entry.get('name', '')}",
            kind=str(wram_entry.get("kind", "wram_snapshot_corpus")),
            size=int(wram_entry.get("size", 0)),
            sha256_hex=str(wram_entry.get("sha256_hex", "")),
            metadata={
                "wram_snapshot_corpus_manifest_sha256": wram_manifest.get("manifest_sha256", ""),
                "wram_snapshot_closure_exact_count": wram_manifest.get("closure_exact_count", 0),
                "wram_snapshot_closure_count": wram_manifest.get("closure_count", 0),
                **dict(wram_entry.get("metadata", {}) or {}),
            },
        ))


    save_payload_manifest = _save_payload_corpus.build_gba_save_payload_corpus_manifest(root=Path(__file__).resolve().parent, include_rom=include_rom)
    for savep_entry in tuple(save_payload_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(savep_entry, Mapping):
            continue
        if bool(dict(savep_entry.get("metadata", {}) or {}).get("rom_backed", False)) and not rom_available:
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"save_payload_{savep_entry.get('name', '')}",
            kind=str(savep_entry.get("kind", "save_payload_corpus")),
            size=int(savep_entry.get("size", 0)),
            sha256_hex=str(savep_entry.get("sha256_hex", "")),
            metadata={
                "save_payload_corpus_manifest_sha256": save_payload_manifest.get("manifest_sha256", ""),
                "save_payload_closure_exact_count": save_payload_manifest.get("closure_exact_count", 0),
                "save_payload_closure_count": save_payload_manifest.get("closure_count", 0),
                "save_payload_external_fixture_count": save_payload_manifest.get("external_fixture_count", 0),
                **dict(savep_entry.get("metadata", {}) or {}),
            },
        ))

    text_message_manifest = _text_message_regression.build_gba_text_message_regression_manifest(include_rom=include_rom)
    for text_entry in tuple(text_message_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(text_entry, Mapping):
            continue
        if not rom_available:
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"text_message_{text_entry.get('name', '')}",
            kind=str(text_entry.get("kind", "text_message_regression")),
            size=int(text_entry.get("size", 0)),
            sha256_hex=str(text_entry.get("sha256_hex", "")),
            metadata={
                "text_message_regression_manifest_sha256": text_message_manifest.get("manifest_sha256", ""),
                "text_string_window_count": text_message_manifest.get("text_string_window_count", 0),
                "table_window_count": text_message_manifest.get("table_window_count", 0),
                "code_window_count": text_message_manifest.get("code_window_count", 0),
                **dict(text_entry.get("metadata", {}) or {}),
            },
        ))

    battle_ai_manifest = _battle_ai_regression.build_gba_battle_ai_regression_manifest(root=Path(__file__).resolve().parent)
    for battle_ai_entry in tuple(battle_ai_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(battle_ai_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"battle_ai_{battle_ai_entry.get('name', '')}",
            kind=str(battle_ai_entry.get("kind", "battle_ai_tactical_scenario_corpus")),
            size=int(battle_ai_entry.get("size", 0)),
            sha256_hex=str(battle_ai_entry.get("sha256_hex", "")),
            metadata={
                "battle_ai_regression_manifest_sha256": battle_ai_manifest.get("manifest_sha256", ""),
                "battle_ai_command_case_count": battle_ai_manifest.get("command_case_count", 0),
                "battle_ai_ok_command_case_count": battle_ai_manifest.get("ok_command_case_count", 0),
                "battle_ai_scene_action_count": battle_ai_manifest.get("scene_action_count", 0),
                "battle_ai_scene_attack_count": battle_ai_manifest.get("scene_attack_count", 0),
                **dict(battle_ai_entry.get("metadata", {}) or {}),
            },
        ))

    visual_oam_manifest = _visual_oam_regression.build_gba_visual_oam_regression_manifest(root=Path(__file__).resolve().parent, include_rom=include_rom)
    for visual_entry in tuple(visual_oam_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(visual_entry, Mapping):
            continue
        is_rom_backed = bool(dict(visual_entry.get("metadata", {}) or {}).get("rom_backed", False))
        if is_rom_backed and not rom_available:
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"visual_oam_{visual_entry.get('name', '')}",
            kind=str(visual_entry.get("kind", "visual_oam_presenter_corpus")),
            size=int(visual_entry.get("size", 0)),
            sha256_hex=str(visual_entry.get("sha256_hex", "")),
            metadata={
                "visual_oam_regression_manifest_sha256": visual_oam_manifest.get("manifest_sha256", ""),
                "visual_oam_source_entry_count": visual_oam_manifest.get("source_entry_count", 0),
                "visual_oam_rom_entry_count": visual_oam_manifest.get("rom_entry_count", 0),
                "visual_oam_background_sample_count": visual_oam_manifest.get("background_sample_count", 0),
                **dict(visual_entry.get("metadata", {}) or {}),
            },
        ))

    performance_manifest = _performance_regression.build_gba_performance_regression_manifest(root=Path(__file__).resolve().parent, run_probes=False)
    for perf_entry in tuple(performance_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(perf_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"performance_{perf_entry.get('name', '')}",
            kind=str(perf_entry.get("kind", "performance_timeout_regression")),
            size=int(perf_entry.get("size", 0)),
            sha256_hex=str(perf_entry.get("sha256_hex", "")),
            metadata={
                "performance_regression_manifest_sha256": performance_manifest.get("manifest_sha256", ""),
                "performance_probe_count": performance_manifest.get("probe_count", 0),
                "performance_probe_mode": performance_manifest.get("probe_mode", ""),
                **dict(perf_entry.get("metadata", {}) or {}),
            },
        ))

    package_manifest = _package_manifest_regression.build_gba_package_manifest_regression_manifest(root=Path(__file__).resolve().parent)
    for pkg_entry in tuple(package_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(pkg_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"package_manifest_{pkg_entry.get('name', '')}",
            kind=str(pkg_entry.get("kind", "package_reproducibility_manifest")),
            size=int(pkg_entry.get("size", 0)),
            sha256_hex=str(pkg_entry.get("sha256_hex", "")),
            metadata={
                "package_manifest_sha256": package_manifest.get("manifest_sha256", ""),
                "package_script_count": package_manifest.get("script_count", 0),
                "deterministic_zip_size": package_manifest.get("deterministic_zip_size", 0),
                "deterministic_zip_sha256": package_manifest.get("deterministic_zip_sha256", ""),
                **dict(pkg_entry.get("metadata", {}) or {}),
            },
        ))

    manual_manifest = _manual_parity_regression.build_gba_manual_parity_regression_manifest(root=Path(__file__).resolve().parent)
    for manual_entry in tuple(manual_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(manual_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"manual_parity_{manual_entry.get('name', '')}",
            kind=str(manual_entry.get("kind", "manual_parity_matrix")),
            size=int(manual_entry.get("size", 0)),
            sha256_hex=str(manual_entry.get("sha256_hex", "")),
            metadata={
                "manual_parity_manifest_sha256": manual_manifest.get("manifest_sha256", ""),
                "manual_parity_row_count": dict(manual_manifest.get("coverage_summary", {}) or {}).get("row_count", 0),
                "manual_parity_feature_group_count": dict(manual_manifest.get("coverage_summary", {}) or {}).get("feature_group_count", 0),
                "manual_parity_fixture_link_count": dict(manual_manifest.get("coverage_summary", {}) or {}).get("fixture_link_count", 0),
                **dict(manual_entry.get("metadata", {}) or {}),
            },
        ))

    ledger_manifest = _emulator_diff_ledger.build_gba_emulator_diff_ledger_manifest(root=Path(__file__).resolve().parent)
    for ledger_entry in tuple(ledger_manifest.get("entries", ()) or ()):  # type: ignore[assignment]
        if not isinstance(ledger_entry, Mapping):
            continue
        entries.append(GbaQualityCorpusEntry(
            name=f"emulator_diff_ledger_{ledger_entry.get('name', '')}",
            kind=str(ledger_entry.get("kind", "known_deviation_emulator_diff_ledger")),
            size=int(ledger_entry.get("size", 0)),
            sha256_hex=str(ledger_entry.get("sha256_hex", "")),
            metadata={
                "emulator_diff_ledger_manifest_sha256": ledger_manifest.get("manifest_sha256", ""),
                "emulator_diff_ledger_row_count": dict(ledger_manifest.get("coverage_summary", {}) or {}).get("row_count", 0),
                "emulator_diff_ledger_category_count": dict(ledger_manifest.get("coverage_summary", {}) or {}).get("category_count", 0),
                "emulator_diff_ledger_external_fixture_file_count": dict(ledger_manifest.get("coverage_summary", {}) or {}).get("external_fixture_file_count", 0),
                **dict(ledger_entry.get("metadata", {}) or {}),
            },
        ))

    rng_fixture = _trace_fixtures.build_rng_trace_fixture(
        [
            {"kind": "rand", "args": (100,), "value": 12, "source": "quality.rand"},
            {"kind": "randint", "args": (10, 20), "value": 15, "source": "quality.randint"},
            {"kind": "prob", "args": (90,), "value": True, "source": "quality.prob"},
        ],
        label="quality_corpus_rng_smoke",
    )
    entries.append(_entry("rng_fixture_schema_smoke", "trace_fixture", _stable_json_bytes(rng_fixture), schema="rng_sequence"))

    state = GameState(
        cities=[City(id=0, name="洛陽", gold=1234, food=2345, development=67)],
        forces=[Force(id=0, head_city_id=0, cities=[0], officers=[1])],
        officers=[Officer(id=1, name="曹操", city_id=0, force_id=0, loyalty=95, unit_soldiers=1000)],
    )
    payload = _snapshot.build_gba_main_snapshot_payload(state)
    entries.append(_entry("synthetic_snapshot_payload", "snapshot_payload", payload, size=len(payload)))

    entry_dicts = [entry.as_dict() for entry in entries]
    body = {
        "schema_version": QUALITY_CORPUS_SCHEMA_VERSION,
        "stage_name": QUALITY_CORPUS_STAGE_NAME,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_rom_backed_entry_count": len(EXPECTED_ROM_BACKED_ENTRY_HASHES),
        "expected_source_only_entry_count": len(EXPECTED_SOURCE_ONLY_ENTRY_HASHES),
    }
    body["corpus_sha256"] = sha256(_stable_json_bytes(body)).hexdigest()
    return body


def verify_gba_quality_corpus(corpus: Mapping[str, Any] | None = None) -> GbaQualityCorpusReport:
    """Verify corpus hashes against the current build and golden ROM hashes."""
    data = build_gba_quality_corpus() if corpus is None else dict(corpus)
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    rom_available = bool(data.get("rom_available", False))
    skipped_reason = str(data.get("skipped_reason", ""))
    mismatches: list[str] = []
    matched = 0

    if rom_available:
        for name, (expected_size, expected_hash) in EXPECTED_ROM_BACKED_ENTRY_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"{name}: missing from corpus")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(entry.get('size', -1)):X}")
            if str(entry.get("sha256_hex", "")) != expected_hash:
                mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            else:
                matched += 1
    else:
        matched = 0

    # Source-only structural and hash checks.  When this script is being
    # executed as a child of the source-entrypoint regression, skip that one
    # recursive fixture family so the entrypoint matrix can test this script
    # without re-launching itself.
    skip_source_entrypoint_family = bool(os.environ.get(_source_entrypoint_regression.SOURCE_ENTRYPOINT_CHILD_ENV))
    for name, (expected_size, expected_hash) in EXPECTED_SOURCE_ONLY_ENTRY_HASHES.items():
        if skip_source_entrypoint_family and name.startswith("source_entrypoint_"):
            continue
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(expected_size) > 0 and int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if expected_hash and str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
    if "synthetic_snapshot_payload" in entries and int(entries["synthetic_snapshot_payload"].get("size", 0)) != int(_snapshot.GBA_MAIN_SNAPSHOT_PAYLOAD_SIZE):
        mismatches.append("synthetic_snapshot_payload: staged payload size mismatch")

    return GbaQualityCorpusReport(
        ok=not mismatches,
        available=rom_available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_ROM_BACKED_ENTRY_HASHES),
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not rom_available else "",
    )


def describe_gba_quality_corpus(report_or_corpus: GbaQualityCorpusReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_corpus is None:
        corpus = build_gba_quality_corpus()
        report = verify_gba_quality_corpus(corpus)
    elif isinstance(report_or_corpus, GbaQualityCorpusReport):
        report = report_or_corpus
        corpus = {}
    else:
        corpus = dict(report_or_corpus)
        report = verify_gba_quality_corpus(corpus)
    lines = [
        f"GBA quality corpus v{QUALITY_CORPUS_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    if not report.available:
        lines.append(f"  ROM-backed corpus skipped: {report.skipped_reason or 'ROM unavailable'}")
    else:
        lines.append(f"  corpus_sha256={corpus.get('corpus_sha256', '')}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_quality_corpus(path: str | Path, *, include_rom: bool = True) -> str:
    payload = build_gba_quality_corpus(include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_quality_corpus(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("quality corpus root must be a JSON object")
    return data


def quality_corpus_surface() -> dict[str, Any]:
    rom_available = _rom_integrity.load_gba_rom_bytes() is not None
    return {
        "schema_version": QUALITY_CORPUS_SCHEMA_VERSION,
        "stage_name": QUALITY_CORPUS_STAGE_NAME,
        "rom_available": bool(rom_available),
        "expected_rom_backed_entry_count": len(EXPECTED_ROM_BACKED_ENTRY_HASHES),
        "expected_source_only_entry_count": len(EXPECTED_SOURCE_ONLY_ENTRY_HASHES),
        "source_entrypoint_regression_modeled": True,
        "playthrough_regression_modeled": True,
        "turn_regression_modeled": True,
        "wram_snapshot_corpus_modeled": True,
        "save_payload_corpus_modeled": True,
        "text_message_font_regression_modeled": True,
        "battle_ai_tactical_scenario_corpus_modeled": True,
        "visual_oam_presenter_corpus_modeled": True,
        "performance_timeout_regression_modeled": True,
        "package_reproducibility_manifest_modeled": True,
        "manual_parity_matrix_modeled": True,
        "known_deviations_emulator_diff_ledger_modeled": True,
        "quality_corpus_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    corpus = build_gba_quality_corpus()
    report = verify_gba_quality_corpus(corpus)
    for line in describe_gba_quality_corpus(corpus):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "QUALITY_CORPUS_SCHEMA_VERSION", "QUALITY_CORPUS_STAGE_NAME",
    "EXPECTED_ROM_BACKED_ENTRY_HASHES", "EXPECTED_SOURCE_ONLY_ENTRY_HASHES", "GbaQualityCorpusEntry", "GbaQualityCorpusReport",
    "build_gba_quality_corpus", "verify_gba_quality_corpus", "describe_gba_quality_corpus",
    "write_gba_quality_corpus", "read_gba_quality_corpus", "quality_corpus_surface",
]
