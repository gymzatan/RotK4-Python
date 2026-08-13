"""Battle command-label visual regression fixtures.

The whole-ROM boundary ledger remains open.  This module protects the small but
highly visible 3x3-tile battle command-label chain from drift.  It locks
both the decoded 24x24 palette-index labels and the OAM/menu surfaces that
consume them:

- resource loader: ``0x080473E8 -> 0x08034DB0(offset 0xA803)``;
- native blitter semantics: ``0x080BF360`` uses ``command_id * 9 + 0x272``;
- label atlas shape: 30 labels * 9 tiles * 32 bytes = ``0x21C0`` bytes.

The verifier is non-fatal when the GBA ROM image is not present, matching the
other post-boundary quality tools.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import json

try:  # package layout
    from . import gba_battle_rom as _battle_rom
    from . import gba_battle_display as _battle_display
except Exception:  # standalone uploaded-file layout
    import gba_battle_rom as _battle_rom  # type: ignore
    import gba_battle_display as _battle_display  # type: ignore

BATTLE_LABEL_REGRESSION_SCHEMA_VERSION = 1
BATTLE_LABEL_REGRESSION_STAGE_NAME = "post_boundary_battle_command_labels_v1"

# Golden hashes for the target ROM identity (SANGOKUSHI / ASXJ / C8 / v0).
# ``battle_label_image_XX`` entries are the 24x24 palette-index image bytes for
# each decoded command label.  The final JSON entries lock the higher-level
# summary/OAM/menu surfaces built from the same atlas.
EXPECTED_BATTLE_LABEL_HASHES: dict[str, tuple[int, str]] = {
    "battle_label_image_00": (576, "3efce456c77f5bec7c04702449870e4e771b6b83ab4a61099cd79e697dfd1737"),
    "battle_label_image_01": (576, "05607da8e45f52d08cb53bafdd1b4917c473dbe2d46c491e9aa5809514543221"),
    "battle_label_image_02": (576, "c1856358599525d05117dd95aec77480b534a010228fa81d361d599535a59331"),
    "battle_label_image_03": (576, "8af1c8a2bc32a3345ffcdeb01b460c7988563a53e74f5e2feae5723f0bd89bf7"),
    "battle_label_image_04": (576, "9e230e4936f0a0d33b318712a9f7b2af113d77e698933f9f3983d838c8aad94c"),
    "battle_label_image_05": (576, "53dc9cd96cfd9dcb7065df7776d357eabb13b10a1d0c256fe9b530f70791efeb"),
    "battle_label_image_06": (576, "b367650f5b8821d837e3275bb1da5014db534fbd2f95734a5200d7debf8b7da5"),
    "battle_label_image_07": (576, "fa9edb8d24993c84c41ab5ff9ea2b27381a2c3e683b7365e9d4706f73a2231c7"),
    "battle_label_image_08": (576, "5372cf6191a89f7801f9a72b83f086cbcef8ad2842e481b98eb7dcdb57b6243d"),
    "battle_label_image_09": (576, "a9041879d7043c2129384d695f708f41c74d7ac0e0426ba1379b43f353491aa0"),
    "battle_label_image_10": (576, "88281b8394e03a41c398c83dc5dd267ae7cb4bf1b0846525da93addf1bc43082"),
    "battle_label_image_11": (576, "f2027c8cd841b54b2c422a812c3fc824f43b94fccb24cc714bbed6d4ad055424"),
    "battle_label_image_12": (576, "86815271d451c875c0bc502f3cb318c186dd6268a6bb660ff6a2ef2a269fce8b"),
    "battle_label_image_13": (576, "725d6bfc3011e891a52379df18334b5a351490a8deb08d08a8b1834e7912c6d2"),
    "battle_label_image_14": (576, "1bb578a4942277369914d6091932e8b8f4bb109ec11228208f190637623b9e40"),
    "battle_label_image_15": (576, "ea23b6d09929de5cc9f47be2e69776144193356327a73bb7a8ace5f6e98ac981"),
    "battle_label_image_16": (576, "ea93f27c1b7709f86631de49ac57fc54a03cd6fd32b86ab8c1bf575b6ecb296e"),
    "battle_label_image_17": (576, "e37d0f97dec0b5ff2f4b83222df56edf8679147b4454274407c1ac0a6742fc06"),
    "battle_label_image_18": (576, "8b08fedc8be98f9cfa32abfe168833255d09a32238f002483b8c72e6928dbafe"),
    "battle_label_image_19": (576, "66e17e71098e9cb1ac2b7a76beec10f8a56e0a62d7d943847bc31c89c34409c6"),
    "battle_label_image_20": (576, "d7b3b13d591d9bb2578aad818ab4680377ab623c03f2576f697557d8a6401ad3"),
    "battle_label_image_21": (576, "4ae58e47447ca018e10c3eec9b96c3945a759708b4ede50c121530168f73f57b"),
    "battle_label_image_22": (576, "abb560e0c6048db021d02bafdd0415ab1618cf474d53f985130ee9af4099942b"),
    "battle_label_image_23": (576, "8846527482b25520d96b3da80de5e57543e0357b2c41ddb5ec5b924a4a36b302"),
    "battle_label_image_24": (576, "24aa4c00759f3839aaae401d9290f522c8714008b840408a7eb3c0b5b1c1cbcd"),
    "battle_label_image_25": (576, "106508c9f96c789466ff033354012d1ec6b679f3d64a58367dbb39f33864b13a"),
    "battle_label_image_26": (576, "ac7e7df12ca288b7b28e09f9743d12e0efc5997c825b8d544bf8577c41fdc499"),
    "battle_label_image_27": (576, "a080040b13a5f5ad06d391192d44edef106d6ba2adc57ca73c15d2c0cbe1e77a"),
    "battle_label_image_28": (576, "a2227942752e559640fcdc432c04e73cb5b5349c6fcffa922b98657a9d1cb46f"),
    "battle_label_image_29": (576, "dede16f13f672f5131411365738632092a4e0f3638d337dfefcd12481c595465"),
    "battle_label_images_concat": (17280, "dc195d8b6e235f944a7132edd516fbbad9f34a6e9f5047db608bd0b068903bcb"),
    "battle_label_summary_json": (957, "eff749d96404fff9f591fa9ab080a8076ad377f4b7fb3e300a11d79b661b2c0f"),
    "battle_label_oam_templates_json": (37061, "6ff2946ea99815355f1c95b24a2ccc34a6c5fa11bfc382025b2e3e9308ae8b54"),
    "battle_command_menu_surface_json": (41075, "56b4bc54f5ad43090cc8fcb5d8c5901fc967ef300c8d01ba866daf48aa1c3485"),
}


@dataclass(frozen=True)
class GbaBattleLabelEntry:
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
class GbaBattleLabelRegressionReport:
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


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaBattleLabelEntry:
    raw = bytes(payload)
    return GbaBattleLabelEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _label_image_bytes(label: Any) -> bytes:
    return bytes((int(px) & 0x0F) for row in label for px in row)


def build_gba_battle_label_entries(rom: bytes | bytearray | memoryview | None = None) -> tuple[GbaBattleLabelEntry, ...]:
    """Build decoded-label and menu-surface regression entries."""
    raw_rom = _battle_rom.load_gba_rom_bytes() if rom is None else bytes(rom)
    labels = _battle_rom.read_gba_battle_command_label_images(raw_rom)
    entries: list[GbaBattleLabelEntry] = []
    image_payloads: list[bytes] = []
    for label_id, label in enumerate(labels):
        payload = _label_image_bytes(label)
        image_payloads.append(payload)
        palette = tuple(sorted({int(px) & 0x0F for row in label for px in row}))
        nonzero = sum(1 for row in label for px in row if int(px) != 0)
        entries.append(_entry(
            f"battle_label_image_{label_id:02d}",
            "battle_command_label_image",
            payload,
            label_id=label_id,
            pixel_width=_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH,
            pixel_height=_battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT,
            nonzero_pixels=nonzero,
            palette_indices=palette,
        ))
    entries.append(_entry(
        "battle_label_images_concat",
        "battle_command_label_image_aggregate",
        b"".join(image_payloads),
        label_count=len(labels),
        bytes_per_label=len(image_payloads[0]) if image_payloads else 0,
    ))
    entries.append(_entry(
        "battle_label_summary_json",
        "battle_command_label_summary",
        _stable_json_bytes(_battle_rom.gba_battle_command_label_atlas_summary(raw_rom)),
        atlas_offset=_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_OFFSET,
        atlas_size=_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE,
    ))
    entries.append(_entry(
        "battle_label_oam_templates_json",
        "battle_command_label_oam_templates",
        _stable_json_bytes(_battle_display.gba_battle_command_label_oam_templates()),
        label_count=_battle_rom.GBA_BATTLE_COMMAND_LABEL_COUNT,
        sprites_per_label=_battle_rom.GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL,
        blitter_addr=_battle_display.GBA_BATTLE_COMMAND_LABEL_BLITTER_ADDR,
    ))
    entries.append(_entry(
        "battle_command_menu_surface_json",
        "battle_command_menu_surface",
        _stable_json_bytes(_battle_display.build_gba_battle_command_menu_surface(
            selected_command_id=5,
            enabled_command_ids=range(13),
        )),
        selected_command_id=5,
        enabled_count=13,
        menu_builder_addr=_battle_display.GBA_BATTLE_COMMAND_MENU_BUILDER_ADDR,
        menu_runner_addr=_battle_display.GBA_BATTLE_COMMAND_MENU_RUNNER_ADDR,
    ))
    return tuple(entries)


def build_gba_battle_label_regression_manifest() -> dict[str, Any]:
    """Return JSON-safe manifest for the command-label visual regression."""
    try:
        entries = build_gba_battle_label_entries()
        available = True
        skipped_reason = ""
    except FileNotFoundError as exc:
        entries = ()
        available = False
        skipped_reason = str(exc)
    entry_dicts = [entry.as_dict() for entry in entries]
    manifest: dict[str, Any] = {
        "schema_version": BATTLE_LABEL_REGRESSION_SCHEMA_VERSION,
        "stage_name": BATTLE_LABEL_REGRESSION_STAGE_NAME,
        "available": bool(available),
        "skipped_reason": skipped_reason,
        "entry_count": len(entry_dicts),
        "expected_count": len(EXPECTED_BATTLE_LABEL_HASHES),
        "entries": entry_dicts,
        "label_count": _battle_rom.GBA_BATTLE_COMMAND_LABEL_COUNT,
        "tiles_per_label": _battle_rom.GBA_BATTLE_COMMAND_LABEL_TILES_PER_LABEL,
        "pixel_width": _battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_WIDTH,
        "pixel_height": _battle_rom.GBA_BATTLE_COMMAND_LABEL_PIXEL_HEIGHT,
        "atlas_size": _battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE,
    }
    manifest["manifest_sha256"] = sha256(_stable_json_bytes(manifest)).hexdigest()
    return manifest


def verify_gba_battle_label_regression(manifest: Mapping[str, Any] | None = None) -> GbaBattleLabelRegressionReport:
    data = build_gba_battle_label_regression_manifest() if manifest is None else dict(manifest)
    available = bool(data.get("available", False))
    skipped_reason = str(data.get("skipped_reason", ""))
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    if available:
        for name, (expected_size, expected_hash) in EXPECTED_BATTLE_LABEL_HASHES.items():
            entry = entries.get(name)
            if entry is None:
                mismatches.append(f"{name}: missing from manifest")
                continue
            if int(entry.get("size", -1)) != int(expected_size):
                mismatches.append(f"{name}: size expected=0x{expected_size:X} actual=0x{int(entry.get('size', -1)):X}")
            if str(entry.get("sha256_hex", "")) != expected_hash:
                mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
            else:
                matched += 1
        if int(data.get("label_count", 0)) != int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_COUNT):
            mismatches.append("label_count mismatch")
        if int(data.get("atlas_size", 0)) != int(_battle_rom.GBA_BATTLE_COMMAND_LABEL_ATLAS_SIZE):
            mismatches.append("atlas_size mismatch")
    return GbaBattleLabelRegressionReport(
        ok=not mismatches,
        available=available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_BATTLE_LABEL_HASHES),
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not available else "",
    )


def describe_gba_battle_label_regression(report_or_manifest: GbaBattleLabelRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_battle_label_regression_manifest()
        report = verify_gba_battle_label_regression(manifest)
    elif isinstance(report_or_manifest, GbaBattleLabelRegressionReport):
        report = report_or_manifest
        manifest = build_gba_battle_label_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_battle_label_regression(manifest)
    lines = [
        f"GBA battle command-label regression v{BATTLE_LABEL_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    if report.available:
        lines.append(
            f"  labels={manifest.get('label_count', '?')} tiles_per_label={manifest.get('tiles_per_label', '?')} "
            f"atlas_size=0x{int(manifest.get('atlas_size', 0)):X} sha256={manifest.get('manifest_sha256', '')}"
        )
    else:
        lines.append(f"  ROM-backed command-label fixtures skipped: {report.skipped_reason or 'ROM unavailable'}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_battle_label_regression(path: str | Path) -> str:
    manifest = build_gba_battle_label_regression_manifest()
    Path(path).write_text(json.dumps(_json_safe(manifest), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_battle_label_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("battle label regression root must be a JSON object")
    return data


def battle_label_regression_surface() -> dict[str, Any]:
    try:
        _battle_rom.load_gba_rom_bytes()
        available = True
    except FileNotFoundError:
        available = False
    return {
        "schema_version": BATTLE_LABEL_REGRESSION_SCHEMA_VERSION,
        "stage_name": BATTLE_LABEL_REGRESSION_STAGE_NAME,
        "rom_available": bool(available),
        "expected_entry_count": len(EXPECTED_BATTLE_LABEL_HASHES),
        "battle_label_regression_modeled": True,
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    rep = verify_gba_battle_label_regression()
    for line in describe_gba_battle_label_regression(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "BATTLE_LABEL_REGRESSION_SCHEMA_VERSION", "BATTLE_LABEL_REGRESSION_STAGE_NAME",
    "EXPECTED_BATTLE_LABEL_HASHES", "GbaBattleLabelEntry", "GbaBattleLabelRegressionReport",
    "build_gba_battle_label_entries", "build_gba_battle_label_regression_manifest",
    "verify_gba_battle_label_regression", "describe_gba_battle_label_regression",
    "write_gba_battle_label_regression", "read_gba_battle_label_regression",
    "battle_label_regression_surface",
]
