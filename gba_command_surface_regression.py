"""Command-surface regression fixtures for GBA Sangokushi IV.

The whole-ROM boundary ledger remains open.  This module locks the ROM command
dispatch surfaces that route the reconstructed systems: strategic
military/ruler/info handlers, advice/visit tables, and battle command pointer /
ID tables.  It complements the static-data and battle-resource regressions by
hashing the command tables themselves and their decoded views.

The verifier is non-fatal when the GBA ROM image is not present.  This local
surface check does not close its parent gameplay or presenter boundaries.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json

try:  # package layout
    from . import gba_rom_integrity as _rom_integrity
except Exception:  # standalone uploaded-file layout
    import gba_rom_integrity as _rom_integrity  # type: ignore

COMMAND_SURFACE_REGRESSION_SCHEMA_VERSION = 1
COMMAND_SURFACE_REGRESSION_STAGE_NAME = "post_boundary_command_surface_v1"
GBA_ROM_BASE = 0x08000000


@dataclass(frozen=True)
class GbaCommandSurfaceWindow:
    name: str
    addr: int
    size: int
    kind: str
    decode: str = "raw"
    notes: str = ""


@dataclass(frozen=True)
class GbaCommandSurfaceEntry:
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
class GbaCommandSurfaceRegressionReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# Command routing windows.  Sizes intentionally stop before the next unrelated
# table so raw hashes stay stable and semantically scoped.
COMMAND_SURFACE_WINDOWS: tuple[GbaCommandSurfaceWindow, ...] = (
    GbaCommandSurfaceWindow("military_handler_table", 0x081F8374, 7 * 4, "strategic_command_table", "pointer32", "軍事 handler table"),
    GbaCommandSurfaceWindow("ruler_handler_table", 0x081F7610, 4 * 4, "strategic_command_table", "pointer32", "委任/任命/処分/放浪"),
    GbaCommandSurfaceWindow("info_handler_table", 0x081F9670, 5 * 4, "info_command_table", "pointer32", "情報 handler table"),
    GbaCommandSurfaceWindow("info_remap_table", 0x081F9684, 5 * 2, "info_command_table", "u16", "情報 remap table"),
    GbaCommandSurfaceWindow("visit_handler_table", 0x081F8690, 8 * 4, "advice_visit_table", "pointer32", "訪問 8 NPC handler table"),
    GbaCommandSurfaceWindow("advice_fallback_handler_table", 0x081F86C8, 16 * 4, "advice_visit_table", "pointer32", "助言 fallback/primary handlers"),
    GbaCommandSurfaceWindow("advice_primary_validator_table", 0x081F86E4, 9 * 4, "advice_visit_table", "pointer32", "助言 primary validators"),
    GbaCommandSurfaceWindow("advice_message_id_table", 0x081F8708, 16 * 2, "advice_visit_table", "u16", "助言 message IDs"),
    GbaCommandSurfaceWindow("battle_top_descriptor_table", 0x081E373E, 0x16, "battle_command_table", "u16", "battle top command descriptors"),
    GbaCommandSurfaceWindow("battle_top_ptr_table", 0x081E3754, 11 * 4, "battle_command_table", "pointer32", "battle top command handlers"),
    GbaCommandSurfaceWindow("battle_stratagem_command_id_table", 0x081E4A14, 0x14, "battle_command_table", "u16", "battle stratagem command IDs"),
    GbaCommandSurfaceWindow("battle_stratagem_handler_table", 0x081E4A28, 9 * 4, "battle_command_table", "pointer32", "battle stratagem handlers"),
    GbaCommandSurfaceWindow("battle_duel_prompt_window", 0x081E3594, 0x24, "battle_command_text_window", "raw", "一騎討ち prompt bytes"),
    GbaCommandSurfaceWindow("battle_gate_cap_table", 0x081E3938, 0x10, "battle_command_text_window", "raw", "門の修復 related text/cap window"),
)

EXPECTED_DECODED_POINTERS: dict[str, tuple[int, ...]] = {
    "military_handler_table": (0x0809280D, 0x08092D8D, 0x08093C09, 0x08094619, 0x08094969, 0x08094E51, 0x08095475),
    "ruler_handler_table": (0x08072CA5, 0x08073B79, 0x08074885, 0x08074C79),
    "info_handler_table": (0x080C5B61, 0x080C5995, 0x080C5A95, 0x080C5569, 0x080C5391),
    "visit_handler_table": (0x080A5B95, 0x080A5CC9, 0x080A5CC9, 0x080A5B95, 0x080A5A39, 0x080A5E71, 0x080A5E71, 0x080A5F39),
    "advice_fallback_handler_table": (0x080A76F1, 0x080A779D, 0x080A77CD, 0x080A7B89, 0x080A7BE9, 0x080A7C3D, 0x080A7C81, 0x080A7111, 0x080A743D, 0x080A74D5, 0x080A7535, 0x080A7601, 0x080A7631, 0x080A7661, 0x080A7691, 0x080A76C1),
    "advice_primary_validator_table": (0x080A7111, 0x080A743D, 0x080A74D5, 0x080A7535, 0x080A7601, 0x080A7631, 0x080A7661, 0x080A7691, 0x080A76C1),
    "battle_top_ptr_table": (0x08056E5D, 0x08058EE9, 0x0805A529, 0x080311A5, 0x08032239, 0x080323C5, 0x08032A95, 0x0804B339, 0x0804B5FD, 0x0804B615, 0x0804BAC5),
    "battle_stratagem_handler_table": (0x08055085, 0x08054A49, 0x080538C1, 0x080554F9, 0x0805582D, 0x08053171, 0x08055C31, 0x08056341, 0x08056BE5),
}

EXPECTED_DECODED_U16: dict[str, tuple[int, ...]] = {
    "info_remap_table": (0, 1, 2, 3, 4),
    "advice_message_id_table": (0x2719, 0x271F, 0x271E, 0x2720, 0x2714, 0x2715, 0x2716, 0x2717, 0x2723, 0x2718, 0x271A, 0x271B, 0x271C, 0x271D, 0x2721, 0x2722),
    "battle_top_descriptor_table": (0x0000, 0x0001, 0x0002, 0x0003, 0x0004, 0x0005, 0x0006, 0x0007, 0x0008, 0x0009, 0x000A),
    "battle_stratagem_command_id_table": (0x000B, 0x000C, 0x000D, 0x000E, 0x000F, 0x0010, 0x0011, 0x0012, 0x0013, 0x0000),
    "battle_gate_cap_table": (0x2710, 0x0005, 0x000A, 0x0014, 0x0032, 0x0064, 0x0064, 0x0064),
}

# Golden hashes for the target ROM identity (SANGOKUSHI / ASXJ / C8 / v0).
# Each command-surface window contributes a raw ROM-window hash and a stable
# decoded JSON hash.
EXPECTED_COMMAND_SURFACE_HASHES: dict[str, tuple[int, str]] = {
    "command_surface_military_handler_table_raw": (28, "ad3855c1c5de04626d888aae8b025584f190f251fd405f8904c220fb740fcacb"),
    "command_surface_military_handler_table_decoded_json": (378, "66edb67ebfd8aeb97b2478a6655d69257e8c40d224d73056494cc523fce9f407"),
    "command_surface_ruler_handler_table_raw": (16, "126f7fe1b7f32636b72a7f6046b62d3347f3a17b21ebaeff78d1697aba1950c9"),
    "command_surface_ruler_handler_table_decoded_json": (343, "0222c025ecc35f5a654211cc2152b6084184ad256ecc5bd1b0a7b17ae1ba61c6"),
    "command_surface_info_handler_table_raw": (20, "3565c5c66bb9834679baa7363484aefc85f8ee10e1d92eda5eebbc365316bb55"),
    "command_surface_info_handler_table_decoded_json": (343, "f31bbc46b44703a6f600bcd973d09cee5d1f2d6a2b352a07ebc2ca3847377519"),
    "command_surface_info_remap_table_raw": (10, "092977d86764722166958b9307b445c3054aab39bd8f9dddc80363777cecc197"),
    "command_surface_info_remap_table_decoded_json": (275, "6daef1caa54473467e0c64d4306480e2e04ee0a8fd8538bcf55f07f864b6008c"),
    "command_surface_visit_handler_table_raw": (32, "f0393702b5627b653611ad2ce451aa1edccaabf4b90eb3e01b8f2401095d3825"),
    "command_surface_visit_handler_table_decoded_json": (389, "2d59856830bd95e9137b33e29f3cadc7b0bd2f79f9f1296085ad3769c48c52d4"),
    "command_surface_advice_fallback_handler_table_raw": (64, "caa421c091f695e7ac16c59f276fb193e6db9079e6326048b76115544b3ab08a"),
    "command_surface_advice_fallback_handler_table_decoded_json": (510, "860fe2a3c9c1cac60e19efe46e815cb9fa746650cf4b6cb7fa159dc637479e5c"),
    "command_surface_advice_primary_validator_table_raw": (36, "2c616eb5b3e0fc8bac46f80795474e0f22ccfbd65e1d541b2f1cc3dcab9fd721"),
    "command_surface_advice_primary_validator_table_decoded_json": (412, "46f61a6d20bb5cd98ddc4d43bafe66c770c2cba89f840aac875a2c51039260f7"),
    "command_surface_advice_message_id_table_raw": (32, "88f9c348eafe5449320e184fa381692384c4faeee0e747785c9b6e85f2028d87"),
    "command_surface_advice_message_id_table_decoded_json": (369, "a34b8ccb197a338cad5461a040b48bfb0cb897a832e5d0a2a03a379e59a021eb"),
    "command_surface_battle_top_descriptor_table_raw": (22, "88a381d1dbffb097497f610d58fd3d8b22c4cf4ff5357d9194e1f3e7accf2597"),
    "command_surface_battle_top_descriptor_table_decoded_json": (314, "625c37121c38b4556690c260133ddd0daeb3f9988126eb6e30f0a393828e82a8"),
    "command_surface_battle_top_ptr_table_raw": (44, "64598203401791b307c84c68955bd9771ff06642241a33b8f24c70b230e0a219"),
    "command_surface_battle_top_ptr_table_decoded_json": (433, "3fdd8c7d2b76e80a0047e3e5e33b613800165b688e7d30368e33891362cda69e"),
    "command_surface_battle_stratagem_command_id_table_raw": (20, "0dfa68f17e60fbb7dd833ad6091d285bf4dff599939e7fafa13787ffcf2ef7b7"),
    "command_surface_battle_stratagem_command_id_table_decoded_json": (324, "cfdef0baa53d15515d4d2e639cc88bb331a018ed62f1e7e07b3551cefce1604d"),
    "command_surface_battle_stratagem_handler_table_raw": (36, "27cf60aacb7a915e3695841a548f57060befa2dd29a85ebb02849ae49910d522"),
    "command_surface_battle_stratagem_handler_table_decoded_json": (414, "88066930ebefb931f1ba16ba44d0d0f306d164d408d086d211be25e5b1e19f2f"),
    "command_surface_battle_duel_prompt_window_raw": (36, "3494484a0b69144391dc2aaea87c3be2e792d561dabbc087d6605d03dfda7afa"),
    "command_surface_battle_duel_prompt_window_decoded_json": (279, "a73dcf649d8a997e44dcd5edc139981843ef1b3477400ae0ba228084c14890be"),
    "command_surface_battle_gate_cap_table_raw": (16, "26b5ca4a688da25b4eea9eb87e04ccf1ed0dcba8e03d3cdef410ffbc5c409e33"),
    "command_surface_battle_gate_cap_table_decoded_json": (286, "19ecbe48dda9ef8fa4948722bd9171fa609ad7b50f12252d42374307a7ad3bdf"),
}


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


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaCommandSurfaceEntry:
    raw = bytes(payload)
    return GbaCommandSurfaceEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _rom_offset(addr: int) -> int:
    addr_i = int(addr)
    return addr_i - GBA_ROM_BASE if addr_i >= GBA_ROM_BASE else addr_i


def _rom_slice(rom: bytes | bytearray | memoryview, addr: int, size: int) -> bytes:
    raw = bytes(rom)
    start = _rom_offset(addr)
    end = start + int(size)
    if start < 0 or end > len(raw):
        raise ValueError(f"ROM command-surface slice out of range: 0x{addr:X} size=0x{size:X}")
    return raw[start:end]


def _decode_pointer32_table(raw: bytes | bytearray | memoryview) -> tuple[int, ...]:
    data = bytes(raw)
    if len(data) % 4:
        raise ValueError("pointer32 table size must be multiple of 4")
    return tuple(int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4))


def _decode_u16_table(raw: bytes | bytearray | memoryview) -> tuple[int, ...]:
    data = bytes(raw)
    if len(data) % 2:
        raise ValueError("u16 table size must be multiple of 2")
    return tuple(int(data[i]) | (int(data[i + 1]) << 8) for i in range(0, len(data), 2))


def decode_gba_command_surface_window(window: GbaCommandSurfaceWindow, raw: bytes | bytearray | memoryview) -> dict[str, Any]:
    data = bytes(raw)
    decoded: dict[str, Any] = {
        "name": window.name,
        "addr": f"0x{int(window.addr):08X}",
        "size": int(window.size),
        "kind": window.kind,
        "decode": window.decode,
        "notes": window.notes,
        "raw_sha256": _hash_bytes(data),
    }
    if window.decode == "pointer32":
        targets = _decode_pointer32_table(data)
        decoded["targets"] = tuple(f"0x{v:08X}" for v in targets)
        decoded["target_count"] = len(targets)
        decoded["expected_targets_match"] = tuple(targets) == tuple(EXPECTED_DECODED_POINTERS.get(window.name, ()))
    elif window.decode == "u16":
        values = _decode_u16_table(data)
        decoded["values"] = tuple(int(v) for v in values)
        decoded["value_count"] = len(values)
        decoded["expected_values_match"] = tuple(values) == tuple(EXPECTED_DECODED_U16.get(window.name, ()))
    else:
        decoded["head_hex"] = data[: min(16, len(data))].hex()
    return decoded


def build_gba_command_surface_regression_entries(*, rom: bytes | None = None) -> tuple[GbaCommandSurfaceEntry, ...]:
    if rom is None:
        loaded = _rom_integrity.load_gba_rom_bytes()
        if loaded is None:
            raise FileNotFoundError("GBA ROM image not available in this layout")
        rom = loaded
    raw_rom = bytes(rom)
    entries: list[GbaCommandSurfaceEntry] = []
    for window in COMMAND_SURFACE_WINDOWS:
        raw = _rom_slice(raw_rom, window.addr, window.size)
        decoded = decode_gba_command_surface_window(window, raw)
        entries.append(_entry(
            f"command_surface_{window.name}_raw",
            f"{window.kind}_raw",
            raw,
            addr=f"0x{window.addr:08X}",
            decode=window.decode,
            notes=window.notes,
        ))
        entries.append(_entry(
            f"command_surface_{window.name}_decoded_json",
            f"{window.kind}_decoded",
            _stable_json_bytes(decoded),
            addr=f"0x{window.addr:08X}",
            decode=window.decode,
            notes=window.notes,
            decoded=decoded,
        ))
    return tuple(entries)


def _decoded_expectation_mismatches(entries: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    mismatches: list[str] = []
    by_name = {str(e.get("name", "")): dict(e) for e in entries}
    for window in COMMAND_SURFACE_WINDOWS:
        decoded_entry = by_name.get(f"command_surface_{window.name}_decoded_json")
        if not decoded_entry:
            mismatches.append(f"{window.name}: decoded entry missing")
            continue
        metadata = dict(decoded_entry.get("metadata", {}) or {})
        decoded = dict(metadata.get("decoded", {}) or {})
        if window.decode == "pointer32":
            expected = tuple(EXPECTED_DECODED_POINTERS.get(window.name, ()))
            if expected and not bool(decoded.get("expected_targets_match", False)):
                mismatches.append(f"{window.name}: decoded pointer targets differ from expected anchors")
        elif window.decode == "u16":
            expected = tuple(EXPECTED_DECODED_U16.get(window.name, ()))
            if expected and not bool(decoded.get("expected_values_match", False)):
                mismatches.append(f"{window.name}: decoded u16 values differ from expected anchors")
    return tuple(mismatches)


def build_gba_command_surface_regression_manifest(*, include_rom: bool = True) -> dict[str, Any]:
    entries: tuple[GbaCommandSurfaceEntry, ...] = ()
    rom_available = False
    skipped_reason = ""
    if include_rom:
        try:
            entries = build_gba_command_surface_regression_entries()
            rom_available = True
        except FileNotFoundError as exc:
            skipped_reason = str(exc)
    entry_dicts = [entry.as_dict() for entry in entries]
    body = {
        "schema_version": COMMAND_SURFACE_REGRESSION_SCHEMA_VERSION,
        "stage_name": COMMAND_SURFACE_REGRESSION_STAGE_NAME,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "window_count": len(COMMAND_SURFACE_WINDOWS),
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_count": len(EXPECTED_COMMAND_SURFACE_HASHES),
    }
    body["manifest_sha256"] = _hash_bytes(_stable_json_bytes(body))
    return body


def verify_gba_command_surface_regression(manifest: Mapping[str, Any] | None = None) -> GbaCommandSurfaceRegressionReport:
    data = build_gba_command_surface_regression_manifest() if manifest is None else dict(manifest)
    rom_available = bool(data.get("rom_available", False))
    skipped_reason = str(data.get("skipped_reason", ""))
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    if rom_available:
        for name, (expected_size, expected_hash) in EXPECTED_COMMAND_SURFACE_HASHES.items():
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
        mismatches.extend(_decoded_expectation_mismatches(tuple(entries.values())))
    return GbaCommandSurfaceRegressionReport(
        ok=not mismatches,
        available=rom_available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_COMMAND_SURFACE_HASHES),
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not rom_available else "",
    )


def describe_gba_command_surface_regression(report_or_manifest: GbaCommandSurfaceRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_command_surface_regression_manifest()
        report = verify_gba_command_surface_regression(manifest)
    elif isinstance(report_or_manifest, GbaCommandSurfaceRegressionReport):
        report = report_or_manifest
        manifest = build_gba_command_surface_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_command_surface_regression(manifest)
    lines = [
        f"GBA command surface regression v{COMMAND_SURFACE_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    if not report.available:
        lines.append(f"  ROM-backed command-surface fixtures skipped: {report.skipped_reason or 'ROM unavailable'}")
    else:
        lines.append(f"  windows={manifest.get('window_count', '?')} manifest_sha256={manifest.get('manifest_sha256', '')}")
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_command_surface_regression_manifest(path: str | Path, *, include_rom: bool = True) -> str:
    payload = build_gba_command_surface_regression_manifest(include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_command_surface_regression_manifest(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("command surface regression manifest root must be a JSON object")
    return data


def command_surface_regression_surface() -> dict[str, Any]:
    return {
        "schema_version": COMMAND_SURFACE_REGRESSION_SCHEMA_VERSION,
        "stage_name": COMMAND_SURFACE_REGRESSION_STAGE_NAME,
        "command_surface_regression_modeled": True,
        "window_count": len(COMMAND_SURFACE_WINDOWS),
        "expected_count": len(EXPECTED_COMMAND_SURFACE_HASHES),
        "pointer_table_count": len(EXPECTED_DECODED_POINTERS),
        "u16_table_count": len(EXPECTED_DECODED_U16),
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    rep = verify_gba_command_surface_regression()
    for line in describe_gba_command_surface_regression(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "COMMAND_SURFACE_REGRESSION_SCHEMA_VERSION", "COMMAND_SURFACE_REGRESSION_STAGE_NAME",
    "COMMAND_SURFACE_WINDOWS", "EXPECTED_COMMAND_SURFACE_HASHES",
    "EXPECTED_DECODED_POINTERS", "EXPECTED_DECODED_U16",
    "GbaCommandSurfaceWindow", "GbaCommandSurfaceEntry", "GbaCommandSurfaceRegressionReport",
    "decode_gba_command_surface_window", "build_gba_command_surface_regression_entries",
    "build_gba_command_surface_regression_manifest", "verify_gba_command_surface_regression",
    "describe_gba_command_surface_regression", "write_gba_command_surface_regression_manifest",
    "read_gba_command_surface_regression_manifest", "command_surface_regression_surface",
]
