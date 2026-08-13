"""Visual / OAM-like presenter sample regression corpus.

The whole-ROM boundary ledger remains open.  This module locks a deterministic
set of visual presenter fixtures so code changes do not drift the battle
background, command menu, battle result popup, or formation-editor presenter
surfaces.  It is deliberately not a GBA PPU emulator.  Instead it records the
byte/palette-index images and compact OAM-like descriptor matrices already
exposed by ``gba_battle_display``.

ROM-backed fixtures are skipped when the GBA ROM image is unavailable.  Source
only fixtures still verify the presenter schemas and deterministic OAM layouts;
neither result closes the UI/hardware boundary by itself.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # package layout
    from . import gba_battle_rom as _battle_rom
    from . import gba_battle_display as _display
except Exception:  # standalone uploaded-file layout
    import gba_battle_rom as _battle_rom  # type: ignore
    import gba_battle_display as _display  # type: ignore

VISUAL_OAM_REGRESSION_VERSION = 1
VISUAL_OAM_STAGE_NAME = "post_boundary_visual_oam_presenter_corpus_v1"
VISUAL_OAM_QUALITY_PLAN_ITEM = "Q10"

# Filled after the deterministic v100 corpus build.
EXPECTED_VISUAL_OAM_SOURCE_HASHES: dict[str, tuple[int, str]] = {
    "visual_command_menu_surface_json": (41075, "56b4bc54f5ad43090cc8fcb5d8c5901fc967ef300c8d01ba866daf48aa1c3485"),
    "visual_result_popup_samples_json": (3127, "2c3f9f0f031886db29bd1696bb5cda57fb2b7ccb46a6c19666581afeca1294fd"),
    "visual_formation_editor_oam_json": (4767, "95629b61fdc1bc236f30af02d4759b1e46e84b961311a72a93b94d27fa0a05f0"),
    "visual_presenter_matrix_json": (495, "9dfd9ae974da785fb1e9d0262d3230f5016d0debf62bcb0d24d218fc33832b66"),
}
EXPECTED_VISUAL_OAM_ROM_HASHES: dict[str, tuple[int, str]] = {
    "visual_bg_image_m00_mode0": (7040, "a613ae05224e666842601242c87b570c1845daf7471abe48ed7569d8fa93e7ef"),
    "visual_bg_summary_m00_mode0_json": (381, "65e038d27b9aa86209ddde42f6c729c506dbfbccb7826f283030f103322180f6"),
    "visual_display_surface_m00_mode0_json": (596, "3bb85065219c8a6df76bba2f9f0cdb95fcbf72eeaf8ff3ec317b982ff6854300"),
    "visual_bg_image_m1A_mode1": (7040, "8e5d42c0c31f16432da44e3ee0738ab250f2a9ab903b86aaf243564d5ae3e79d"),
    "visual_bg_summary_m1A_mode1_json": (399, "c2a648b74677b6fa5fe55a551ab47a81af53ce5168b27345c4301afcaff85d6b"),
    "visual_display_surface_m1A_mode1_json": (597, "c59f942e5c43235e90154564e104bb8164f56c0255596e3c3ba01cc617993648"),
    "visual_bg_images_concat": (14080, "fbce5044d13d85b997bbc5d366e1446e32fce5cd9fcd34205588039f1a999067"),
    "visual_display_surface_matrix_json": (1903, "6a437e8cdfd1310ee28afab17d7a93a45383ab8e87807b9a32d11b74d7a6c4bf"),
}


@dataclass(frozen=True)
class GbaVisualOamRegressionReport:
    ok: bool
    version: int
    stage_name: str
    available: bool
    rom_available: bool
    entry_count: int
    source_entry_count: int
    rom_entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    background_sample_count: int = 0
    menu_row_count: int = 0
    popup_sample_count: int = 0
    formation_oam_entry_count: int = 0
    manifest_sha256: str = ""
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


def _stable_json_bytes(value: Any) -> bytes:
    return json.dumps(_json_safe(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview | Mapping[str, Any] | Sequence[Any], **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload) if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


def _image_bytes(image: Sequence[Sequence[int]]) -> bytes:
    return bytes((int(px) & 0x0F) for row in image for px in row)


def _background_summary(image: Sequence[Sequence[int]], *, map_class: int, mode_flag: int) -> dict[str, Any]:
    flat = [int(px) & 0x0F for row in image for px in row]
    histogram = {str(idx): flat.count(idx) for idx in range(16) if flat.count(idx)}
    rows = tuple(sum(int(px) & 0x0F for px in row) for row in image)
    return {
        "map_class": int(map_class),
        "mode_flag": int(mode_flag),
        "pixel_width": len(image[0]) if image else 0,
        "pixel_height": len(image),
        "palette_histogram": histogram,
        "row_palette_sums_first16": rows[:16],
        "nonzero_pixels": sum(1 for px in flat if px),
        "unique_palette_indices": tuple(sorted({px for px in flat})),
    }


def _build_source_entries() -> tuple[dict[str, Any], ...]:
    menu = _display.build_gba_battle_command_menu_surface(selected_command_id=5, enabled_command_ids=range(13))
    popup = _display.build_gba_battle_result_popup_surface()
    formation = _display.build_gba_formation_editor_oam_surface(selected_slot=2, commander_slot=0)
    matrix = _display.build_gba_visual_oam_presenter_matrix(map_class=0, mode_flag=0, selected_command_id=5, include_display_surface=False)
    entries = (
        _entry(
            "visual_command_menu_surface_json",
            "battle_command_menu_oam_surface",
            menu,
            source_only=True,
            selected_command_id=menu.get("selected_command_id", 0),
            row_count=len(tuple(menu.get("menu_rows", ()) or ())),
            cursor_oam_base=menu.get("cursor_oam_base", 0),
        ),
        _entry(
            "visual_result_popup_samples_json",
            "battle_result_popup_oam_surface",
            popup,
            source_only=True,
            sample_count=popup.get("sample_count", 0),
            oam_entry_count=popup.get("oam_entry_count", 0),
            presenter_addr=popup.get("result_popup_presenter_addr", 0),
        ),
        _entry(
            "visual_formation_editor_oam_json",
            "formation_editor_oam_surface",
            formation,
            source_only=True,
            row_count=formation.get("row_count", 0),
            oam_entry_count=formation.get("oam_entry_count", 0),
            editor_addr=formation.get("formation_editor_addr", 0),
        ),
        _entry(
            "visual_presenter_matrix_json",
            "visual_oam_presenter_matrix",
            matrix,
            source_only=True,
            visual_oam_presenter_corpus_modeled=matrix.get("visual_oam_presenter_corpus_modeled", False),
        ),
    )
    return entries


def _build_rom_entries(rom: bytes | bytearray | memoryview | None = None) -> tuple[tuple[dict[str, Any], ...], bool, str]:
    try:
        raw_rom = _battle_rom.load_gba_rom_bytes() if rom is None else bytes(rom)
    except FileNotFoundError as exc:
        return tuple(), False, str(exc)
    samples = ((0, 0), (0x1A, 1))
    entries: list[dict[str, Any]] = []
    concat_images: list[bytes] = []
    display_summaries: list[dict[str, Any]] = []
    for map_class, mode_flag in samples:
        image = _display.gba_battle_background_visual_image(map_class=map_class, mode_flag=mode_flag, rom=raw_rom)
        payload = _image_bytes(image)
        concat_images.append(payload)
        bg_summary = _background_summary(image, map_class=map_class, mode_flag=mode_flag)
        entries.append(_entry(
            f"visual_bg_image_m{map_class:02X}_mode{mode_flag}",
            "battle_background_palette_image",
            payload,
            rom_backed=True,
            **bg_summary,
        ))
        entries.append(_entry(
            f"visual_bg_summary_m{map_class:02X}_mode{mode_flag}_json",
            "battle_background_image_summary",
            bg_summary,
            rom_backed=True,
        ))
        surface = _display.build_gba_battle_display_surface(map_class=map_class, mode_flag=mode_flag, rom=raw_rom)
        compact_surface = {
            "map_class": surface.get("map_class"),
            "mode_flag": surface.get("mode_flag"),
            "background_visual_resource_index": surface.get("background_visual_resource_index"),
            "background_visual_resource_offset": surface.get("background_visual_resource_offset"),
            "background_visual_payload_size": surface.get("background_visual_payload_size"),
            "background_palette_indices_used": surface.get("background_palette_indices_used"),
            "background_tile_count": surface.get("background_tile_count"),
            "command_label_count": surface.get("command_label_count"),
            "command_label_tile_base": surface.get("command_label_tile_base"),
            "command_label_nonzero_pixels_by_label": surface.get("command_label_nonzero_pixels_by_label"),
            "battle_command_menu_row_count": len(tuple(dict(surface.get("battle_command_menu_surface", {}) or {}).get("menu_rows", ()) or ())),
            "native_battle_display_chain_pending": surface.get("native_battle_display_chain_pending"),
            "native_battle_command_menu_prompt_pending": surface.get("native_battle_command_menu_prompt_pending"),
        }
        display_summaries.append(compact_surface)
        entries.append(_entry(
            f"visual_display_surface_m{map_class:02X}_mode{mode_flag}_json",
            "battle_display_surface_compact",
            compact_surface,
            rom_backed=True,
        ))
    matrix_with_display = _display.build_gba_visual_oam_presenter_matrix(map_class=0, mode_flag=0, selected_command_id=5, include_display_surface=True, rom=raw_rom)
    entries.append(_entry(
        "visual_bg_images_concat",
        "battle_background_palette_image_aggregate",
        b"".join(concat_images),
        rom_backed=True,
        sample_count=len(samples),
    ))
    entries.append(_entry(
        "visual_display_surface_matrix_json",
        "battle_display_surface_matrix",
        {
            "samples": display_summaries,
            "presenter_matrix": matrix_with_display,
        },
        rom_backed=True,
        sample_count=len(samples),
        display_surface_included=True,
    ))
    return tuple(entries), True, ""


def build_gba_visual_oam_regression_manifest(root: str | Path | None = None, *, include_rom: bool = True) -> dict[str, Any]:
    source_entries = list(_build_source_entries())
    rom_entries: tuple[dict[str, Any], ...] = tuple()
    rom_available = False
    skipped_reason = "ROM fixtures disabled"
    if include_rom:
        rom_entries, rom_available, skipped_reason = _build_rom_entries()
    entries = tuple(source_entries) + tuple(rom_entries)
    menu_rows = 0
    popup_samples = 0
    formation_oam = 0
    for entry in source_entries:
        if entry.get("name") == "visual_command_menu_surface_json":
            menu_rows = int(dict(entry.get("metadata", {}) or {}).get("row_count", 0))
        if entry.get("name") == "visual_result_popup_samples_json":
            popup_samples = int(dict(entry.get("metadata", {}) or {}).get("sample_count", 0))
        if entry.get("name") == "visual_formation_editor_oam_json":
            formation_oam = int(dict(entry.get("metadata", {}) or {}).get("oam_entry_count", 0))
    body: dict[str, Any] = {
        "version": VISUAL_OAM_REGRESSION_VERSION,
        "stage_name": VISUAL_OAM_STAGE_NAME,
        "quality_plan_item": VISUAL_OAM_QUALITY_PLAN_ITEM,
        "available": True,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason if not rom_available else "",
        "source_entry_count": len(source_entries),
        "rom_entry_count": len(rom_entries),
        "background_sample_count": 2 if rom_entries else 0,
        "menu_row_count": menu_rows,
        "popup_sample_count": popup_samples,
        "formation_oam_entry_count": formation_oam,
        "visual_oam_presenter_corpus_modeled": True,
        "native_visual_oam_presenter_pending": False,
        "entries": entries,
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


def verify_gba_visual_oam_regression(manifest: Mapping[str, Any] | None = None) -> GbaVisualOamRegressionReport:
    data = build_gba_visual_oam_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in tuple(data.get("entries", ()) or ()) if isinstance(entry, Mapping)}
    expected = dict(EXPECTED_VISUAL_OAM_SOURCE_HASHES)
    if int(data.get("rom_entry_count", 0)) > 0:
        expected.update(EXPECTED_VISUAL_OAM_ROM_HASHES)
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in expected.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1
    if int(data.get("source_entry_count", 0)) < 4:
        mismatches.append("source_entry_count: expected at least 4 source-only presenter fixtures")
    if int(data.get("menu_row_count", 0)) != 30:
        mismatches.append("command menu row count should remain 30")
    if int(data.get("popup_sample_count", 0)) < 4:
        mismatches.append("popup sample count should be at least 4")
    if int(data.get("formation_oam_entry_count", 0)) < 10:
        mismatches.append("formation OAM sample should contain at least 10 entries")
    if bool(data.get("native_visual_oam_presenter_pending", True)):
        mismatches.append("visual/OAM presenter corpus reports pending")
    return GbaVisualOamRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", VISUAL_OAM_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", VISUAL_OAM_STAGE_NAME)),
        available=bool(data.get("available", False)),
        rom_available=bool(data.get("rom_available", False)),
        entry_count=len(entries),
        source_entry_count=int(data.get("source_entry_count", 0)),
        rom_entry_count=int(data.get("rom_entry_count", 0)),
        matched_expected_count=matched,
        expected_count=len(expected),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        background_sample_count=int(data.get("background_sample_count", 0)),
        menu_row_count=int(data.get("menu_row_count", 0)),
        popup_sample_count=int(data.get("popup_sample_count", 0)),
        formation_oam_entry_count=int(data.get("formation_oam_entry_count", 0)),
        manifest_sha256=str(data.get("manifest_sha256", "")),
        skipped_reason=str(data.get("skipped_reason", "")),
    )


def describe_gba_visual_oam_regression(report_or_manifest: GbaVisualOamRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_visual_oam_regression_manifest()
        report = verify_gba_visual_oam_regression(manifest)
    elif isinstance(report_or_manifest, GbaVisualOamRegressionReport):
        report = report_or_manifest
        manifest = build_gba_visual_oam_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_visual_oam_regression(manifest)
    lines = [
        f"GBA visual/OAM presenter regression v{report.version}: ok={bool(report.ok)} "
        f"entries={report.entry_count} source={report.source_entry_count} rom={report.rom_entry_count} "
        f"expected={report.matched_expected_count}/{report.expected_count} "
        f"backgrounds={report.background_sample_count} menu_rows={report.menu_row_count} "
        f"popup_samples={report.popup_sample_count} formation_oam={report.formation_oam_entry_count}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    if not report.rom_available:
        lines.append(f"  ROM-backed visual fixtures skipped: {report.skipped_reason or 'ROM unavailable'}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_visual_oam_regression(path: str | Path, *, root: str | Path | None = None, include_rom: bool = True) -> str:
    payload = build_gba_visual_oam_regression_manifest(root, include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_visual_oam_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("visual/OAM regression root must be a JSON object")
    return data


def visual_oam_regression_surface() -> dict[str, Any]:
    return {
        "version": VISUAL_OAM_REGRESSION_VERSION,
        "stage_name": VISUAL_OAM_STAGE_NAME,
        "quality_plan_item": VISUAL_OAM_QUALITY_PLAN_ITEM,
        "visual_oam_presenter_corpus_modeled": True,
        "expected_source_entry_count": len(EXPECTED_VISUAL_OAM_SOURCE_HASHES),
        "expected_rom_entry_count": len(EXPECTED_VISUAL_OAM_ROM_HASHES),
        "native_visual_oam_presenter_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    manifest = build_gba_visual_oam_regression_manifest()
    report = verify_gba_visual_oam_regression(manifest)
    for line in describe_gba_visual_oam_regression(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    "VISUAL_OAM_REGRESSION_VERSION",
    "VISUAL_OAM_STAGE_NAME",
    "VISUAL_OAM_QUALITY_PLAN_ITEM",
    "EXPECTED_VISUAL_OAM_SOURCE_HASHES",
    "EXPECTED_VISUAL_OAM_ROM_HASHES",
    "GbaVisualOamRegressionReport",
    "build_gba_visual_oam_regression_manifest",
    "verify_gba_visual_oam_regression",
    "describe_gba_visual_oam_regression",
    "write_gba_visual_oam_regression",
    "read_gba_visual_oam_regression",
    "visual_oam_regression_surface",
]
