"""Post-boundary ROM text / message / font-glyph regression fixtures.

This quality fixture locks the GBA ROM surfaces that feed the reconstructed
message/presenter layer.  It covers Shift-JIS/CP932 zero-terminated strings,
message-id tables, formatting wrappers, and the battle numeric-glyph helper
anchors used by presenter code.  It is non-fatal without the GBA ROM so a
source-only script bundle can still be verified.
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

try:
    from . import gba_assets as _assets
except Exception:
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore

TEXT_MESSAGE_REGRESSION_SCHEMA_VERSION = 1
TEXT_MESSAGE_STAGE_NAME = "post_boundary_text_message_font_v1"
GBA_ROM_BASE = 0x08000000


@dataclass(frozen=True)
class GbaTextWindow:
    name: str
    addr: int
    size: int
    kind: str
    decode: str = "cp932_string"
    expected_text: str = ""
    notes: str = ""


@dataclass(frozen=True)
class GbaTextMessageEntry:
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
class GbaTextMessageRegressionReport:
    ok: bool
    available: bool
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatches: tuple[str, ...]
    skipped_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# CP932/Shift-JIS message strings used by already reconstructed presenter
# surfaces.  Sizes are scoped to the nul-terminated string plus a small padding
# guard when useful; decoded entries use the string up to the first nul byte.
TEXT_STRING_WINDOWS: tuple[GbaTextWindow, ...] = (
    GbaTextWindow("confirm_yes_no_prompt", 0x081E1A64, 0x12, "shared_confirm_text", expected_text="よろしいですか？", notes="shared 0x080B0138 confirm suffix"),
    GbaTextWindow("registration_final_confirm", 0x080EF000, 0x08, "registration_text", expected_text="すべて", notes="shared registration final-confirm master block"),
    GbaTextWindow("registration_create_ruler", 0x080EEFEC, 0x16, "registration_text", expected_text="新君主を作成します", notes="registration descriptor text"),
    GbaTextWindow("formatter_pair_inline", 0x080FB9E4, 0x06, "formatter_text", expected_text="%s%s", notes="inline message+confirm format"),
    GbaTextWindow("formatter_pair_newline", 0x080FB9EC, 0x08, "formatter_text", expected_text="%s\n%s", notes="newline message+confirm format"),
    GbaTextWindow("secondary_end_all_commands", 0x080DF18C, 0x20, "battle_secondary_text", expected_text="すべての命令を終了します\n%s", notes="selected-unit secondary command index 0"),
    GbaTextWindow("battle_attack_target_prompt", 0x081E3678, 0x12, "battle_command_text", expected_text="どの部隊ですか？", notes="normal attack target prompt"),
    GbaTextWindow("battle_attack_confirm", 0x081E368C, 0x08, "battle_command_text", expected_text="攻撃%s", notes="normal attack confirm text"),
    GbaTextWindow("battle_gate_repair_prompt", 0x081E36DC, 0x14, "battle_command_text", expected_text="門を修復します\n%s", notes="門の修復 prompt"),
    GbaTextWindow("battle_gate_repair_fail", 0x081E3704, 0x12, "battle_command_text", expected_text="門の修復に失敗%s", notes="門の修復 failure text"),
    GbaTextWindow("battle_rockfall_prompt", 0x081E4958, 0x10, "battle_stratagem_text", expected_text="どこに石を落%s", notes="落石 prompt head"),
    GbaTextWindow("battle_fire_prompt", 0x081E4968, 0x18, "battle_stratagem_text", expected_text="どこに火を掛けますか？", notes="火計 prompt"),
    GbaTextWindow("battle_duel_challenge", 0x081E35AB, 0x1A, "battle_command_text", expected_text="一騎討ちを挑んできました", notes="一騎討ち challenge tail"),
    GbaTextWindow("battle_taunt_morale_down", 0x080DB418, 0x20, "battle_result_text", expected_text="%sの部隊は\n士気が下がりました", notes="罵声 morale-down message"),
    GbaTextWindow("battle_taunt_morale_reverse", 0x080DB438, 0x26, "battle_result_text", expected_text="逆に、%sの部隊は\n士気が上がりました", notes="罵声 reverse morale-up message"),
    GbaTextWindow("strategy_rumor_action", 0x080F8B5C, 0x14, "strategy_message_text", expected_text="%sにて流言飛語を%s", notes="流言 action text"),
    GbaTextWindow("strategy_rumor_result", 0x080F8B70, 0x22, "strategy_message_text", expected_text="%sで、%sの悪い噂が\n流れて%s……", notes="流言 result text"),
    GbaTextWindow("strategy_arson_action", 0x080F8BD0, 0x14, "strategy_message_text", expected_text="%sにて焼き討ちを%s", notes="焼討 action text"),
    GbaTextWindow("strategy_arson_result", 0x080F8BE4, 0x24, "strategy_message_text", expected_text="%sの街に、火の手が\n上がりました！", notes="焼討 result text"),
)

TABLE_WINDOWS: tuple[GbaTextWindow, ...] = (
    GbaTextWindow("advice_message_id_table", 0x081F8708, 16 * 2, "message_id_table", decode="u16", notes="助言 message IDs"),
    GbaTextWindow("format_pair_pointer_window", 0x080FB9E4, 0x20, "formatter_string_window", decode="raw", notes="%s%s / %s\\n%s and nearby references"),
    GbaTextWindow("duel_prompt_pointer_window", 0x081E3594, 0x30, "battle_prompt_pointer_window", decode="raw", notes="一騎討ち prompt pointer + string window"),
)

CODE_WINDOWS: tuple[GbaTextWindow, ...] = (
    GbaTextWindow("format_print_integer_code", 0x080B3220, 0x80, "formatting_code", decode="code_head", notes="FORMAT_PRINT_INTEGER over %d/%i/%u/%o/%x/%X"),
    GbaTextWindow("format_print_string_code", 0x080B3498, 0x80, "formatting_code", decode="code_head", notes="FORMAT_PRINT_STRING over width/precision/left/zero-pad"),
    GbaTextWindow("format_to_buffer_wrapper_code", 0x080B4FEC, 0x60, "formatting_code", decode="code_head", notes="FORMAT_TO_BUFFER_WRAPPER"),
    GbaTextWindow("shared_confirm_wrapper_code", 0x080B0138, 0xA0, "message_wrapper_code", decode="code_head", notes="shared formatted confirm wrapper"),
    GbaTextWindow("numeric_digit_pointer_getter_code", 0x0803657C, 0x24, "font_glyph_code", decode="code_head", notes="shared digit-record pointer getter"),
    GbaTextWindow("numeric_glyph_materializer_code", 0x080365A4, 0xEC, "font_glyph_code", decode="code_head", notes="shared battle numeric-glyph materializer"),
    GbaTextWindow("numeric_sprite_relocate_code", 0x08036984, 0x24, "font_glyph_code", decode="code_head", notes="numeric-sprite relocate/apply wrapper"),
    GbaTextWindow("numeric_sprite_clear_code", 0x080369BC, 0x20, "font_glyph_code", decode="code_head", notes="numeric-sprite clear wrapper"),
)

EXPECTED_U16_TABLES: dict[str, tuple[int, ...]] = {
    "advice_message_id_table": (0x2719, 0x271F, 0x271E, 0x2720, 0x2714, 0x2715, 0x2716, 0x2717, 0x2723, 0x2718, 0x271A, 0x271B, 0x271C, 0x271D, 0x2721, 0x2722),
}

# Filled after deterministic build against target ROM (SANGOKUSHI / ASXJ / C8 / v0).
EXPECTED_TEXT_MESSAGE_HASHES: dict[str, tuple[int, str]] = {
    'text_message_confirm_yes_no_prompt_raw': (18, '7ea60b341e7b19a1e1097d8eb4b655e80e7bb0e254243cf5a75182be44423b02'),
    'text_message_confirm_yes_no_prompt_decoded_json': (359, '955509cc00bdab6499e8bf9cdb5ee5fe2771304f3a7d393c0b68328246029f14'),
    'text_message_registration_final_confirm_raw': (8, '7d38037b4ecf35da341dddefe92b2f380a644299fcb25b5528e38dbd0f2a412b'),
    'text_message_registration_final_confirm_decoded_json': (344, '4855e48ae263c190146fa207fcfe1e049ab9423d705287d91e118b85e0473876'),
    'text_message_registration_create_ruler_raw': (22, 'fb8e560709e76c363d50aebb73ae5e670d6038b33ebcafa77dd0f18cbce9fe5d'),
    'text_message_registration_create_ruler_decoded_json': (363, '4c242520c4d8ccdeedadcc25df54a7bc169a208dd5a33c2e5d9dd6793f59b269'),
    'text_message_formatter_pair_inline_raw': (6, 'db637963bf086395dc5b4a3369240414184806045c3f6408c7d76f0c43808eb3'),
    'text_message_formatter_pair_inline_decoded_json': (309, '0a1d5495fa9b50e75777a873a447f51088ec938b4494759065b06b11037838b4'),
    'text_message_formatter_pair_newline_raw': (8, '66f943f2080d14d455e420efb588e85d1dfb274d7ca9d24e37ce5d39d3407b3f'),
    'text_message_formatter_pair_newline_decoded_json': (315, '083459722b2a4706fb685f1cf95e7e8fcd9bbd00ca880ca776e3c7ae9ab8fda1'),
    'text_message_secondary_end_all_commands_raw': (32, '4170196bb5e2dfa171f95495de1fc6647d61114f2c30bf53e2b0d90fd2e7a55f'),
    'text_message_secondary_end_all_commands_decoded_json': (405, '05008ee10df5adf1537fbb09e5d0e4cb19e23c148df943ed8b19865ca1421a77'),
    'text_message_battle_attack_target_prompt_raw': (18, 'd591cc42fab0b2a25215187e1f0b8ef7d07b13ed6bbc046b409fe51983e65d5b'),
    'text_message_battle_attack_target_prompt_decoded_json': (360, 'caebd00491fa71de8c45f4769664f04ff184bc65d74ae832cfaf15c1ec13cc0d'),
    'text_message_battle_attack_confirm_raw': (8, '9ae3eeaf8777c8eeef20b0c1a2fbea437c8e7867a0b1e6109bc86325cd73a6b7'),
    'text_message_battle_attack_confirm_decoded_json': (319, '4194024e0e9948f58b51dc77690e7ab71e7ec8eda537d23bb5acc24059d21fbe'),
    'text_message_battle_gate_repair_prompt_raw': (20, 'bc5c0c984900dea81cdea29c0070878b5b8c0138dbed0a95de653eeb990be7da'),
    'text_message_battle_gate_repair_prompt_decoded_json': (352, 'e65df12c0a1a0629ea895bd107503fb8711bd546cc0fd58cc54f7a1bc224bb3f'),
    'text_message_battle_gate_repair_fail_raw': (18, '806f1dd99e7e226ef1a44843050d78589c2b9ceaea41a8aee149d837bd40d6d2'),
    'text_message_battle_gate_repair_fail_decoded_json': (352, '0fe8345d556bf7455a0ef1f6f687a9dcece387f98eb35bcfa419714740498022'),
    'text_message_battle_rockfall_prompt_raw': (16, '100c18cae799adb9985d267087bd203c352a00cb85b15bda80604ff7b13470cc'),
    'text_message_battle_rockfall_prompt_decoded_json': (340, 'f528b72382c8f1b5b2f29e2909a80a5510f3759bfde1f0ac477e1fb4ab21bbc9'),
    'text_message_battle_fire_prompt_raw': (24, 'a6642536bf37bb1391915897d5df9aeade01253b4df54960b1e08e052da484f9'),
    'text_message_battle_fire_prompt_decoded_json': (357, 'b73974c10d19bb634ca5a641dc9d8ca0233606744df8ee2975b2c2ad821c7837'),
    'text_message_battle_duel_challenge_raw': (26, 'fe66b57bb821161b83ab69b9c4d1280b60f7a1b62745ac29f82bfb6372f7077c'),
    'text_message_battle_duel_challenge_decoded_json': (378, 'f082bec02422a73ad6a4eaa26ffcba869e446e231409245116fed01f0d1d881e'),
    'text_message_battle_taunt_morale_down_raw': (32, 'f00bab9ce20ca97363bc88f5a434f36dce9068d3e4a5c7d841765aaea4a7a263'),
    'text_message_battle_taunt_morale_down_decoded_json': (393, '162679e00477fda8ee423784852341df010f17bf385d974be555b07249251497'),
    'text_message_battle_taunt_morale_reverse_raw': (38, '1055c32e970e48322e9185a6dc1de0eebaafc33dc955de10ebbf77befa8fc138'),
    'text_message_battle_taunt_morale_reverse_decoded_json': (420, '87fd14412a659d761aa01c02a7a7e8e14c9c0b8c5db01f80aa62abdaa39cb532'),
    'text_message_strategy_rumor_action_raw': (20, '0cc301a9572d9ffb863c44581bc82280529a3f5d83fc07bf6d3087396b467550'),
    'text_message_strategy_rumor_action_decoded_json': (349, '062ffe73615e3d642c453231223e4efef563d52b9fb904327a23a66b048da406'),
    'text_message_strategy_rumor_result_raw': (34, 'fab38512dd8eb3926936b4ef3fce7301a0d399e4547aec75df3eecfe37272d79'),
    'text_message_strategy_rumor_result_decoded_json': (387, 'a6c6e8aeeece6b7797e985839a63623f9c6781957aa37eedb9b8d315a5ae0d9a'),
    'text_message_strategy_arson_action_raw': (20, '22ef1c274392d749de24bb729206b24e7c08be521ea11c55052291deb680ea61'),
    'text_message_strategy_arson_action_decoded_json': (349, 'a80ba9dc0287f7c43fc65bc87ee1b2042f039dcb43ee405080bf82c12d279cca'),
    'text_message_strategy_arson_result_raw': (36, '1e91312a43ce574791b43135d327031c5189ce39a9346900173bd6a3151e1926'),
    'text_message_strategy_arson_result_decoded_json': (397, '4922af7426196a16a2e92abd06d6ab2424396c69a0d17d7a79e3dd0f522ef3d1'),
    'text_message_advice_message_id_table_raw': (32, '88f9c348eafe5449320e184fa381692384c4faeee0e747785c9b6e85f2028d87'),
    'text_message_advice_message_id_table_decoded_json': (367, '7c6f69b14b787853d57aef5f0c1835ffeb7a6457c0deb1465a6fe4e725a3e017'),
    'text_message_format_pair_pointer_window_raw': (32, '517807ba49b4a6c7b36d9da928056491cc811eb1f748884df9390ade2100e2ca'),
    'text_message_format_pair_pointer_window_decoded_json': (304, '3eb986566b5902388796bb31e26d885a64453ba0c49f8c97905c17d28e03af70'),
    'text_message_duel_prompt_pointer_window_raw': (48, 'd50e436879befa9732e83782bf67d777e43b860c24f39e419b9e3e3ce98056c2'),
    'text_message_duel_prompt_pointer_window_decoded_json': (316, '8d82551f12c90671012a8e3bb2772bc1b3dc9a6c562c94c2fdbdd6306cfc0617'),
    'text_message_format_print_integer_code_raw': (128, 'f757094eb33dbf9365e4a58751bfc6311bd943c0a4af8b7511bb5d24a29dec29'),
    'text_message_format_print_integer_code_decoded_json': (347, '2d1c04cda6ae5b9a9e549bf830bf5da6ca0e0e5b4463e16a3bc6ec1acff48eb0'),
    'text_message_format_print_string_code_raw': (128, 'b209d1dc4a5337408deb8dc77875f9fe8400ecaccabd3f621c4e574ba903c053'),
    'text_message_format_print_string_code_decoded_json': (357, 'e6470cadc6de550fd0b5b4297578bc6926903cace790c07715bb8bfbd8f6847f'),
    'text_message_format_to_buffer_wrapper_code_raw': (96, '62542e3ef2fd4f56d45b9efc48632783f8e6696e93546fcadc541b32c8a5a455'),
    'text_message_format_to_buffer_wrapper_code_decoded_json': (331, 'e34feac0786724f7f44c7905244dac14bf8322808ac8d16cf1c2fb6557391808'),
    'text_message_shared_confirm_wrapper_code_raw': (160, '974f183657f3c73a56b5b9b84f89935d47bb7be7661a3dcdef59c03d5597f3f8'),
    'text_message_shared_confirm_wrapper_code_decoded_json': (343, 'c89c54f91d462728244cac64eeefca265ce7b061ee6423c114c5e8c51b6ac09c'),
    'text_message_numeric_digit_pointer_getter_code_raw': (36, 'b991c0b7554ec6603d6b1c5739af79dea646c218ad1a203d85db13fc44462d26'),
    'text_message_numeric_digit_pointer_getter_code_decoded_json': (345, 'de59d648e5036776d65ced90752b53f64bc450b2d3c6060dd0b33e2a7188f70c'),
    'text_message_numeric_glyph_materializer_code_raw': (236, '5570f337ab47cdcd7a1b09a59996ff2441406972ea2bbbaef07f75b37b40debd'),
    'text_message_numeric_glyph_materializer_code_decoded_json': (350, '740007914ff0e531e3dc815581e885185a13fb309dc6e6619474b80e717aed14'),
    'text_message_numeric_sprite_relocate_code_raw': (36, '532c085afa4adb8f751dbd1d49f1e03b630ecad4ef6c780d030d40f4a0e5e20b'),
    'text_message_numeric_sprite_relocate_code_decoded_json': (343, '225023e33f627cf067152ca45c75287f7ba277406da54b9c1c65715aec99bcd8'),
    'text_message_numeric_sprite_clear_code_raw': (32, 'cd4ceeb43b351bc54bcad250934cce2c82e52ea61f1a0217a24be06b58918ab4'),
    'text_message_numeric_sprite_clear_code_decoded_json': (331, 'f918dd67929cd0fe88ad58237ee64dc14d02c1ed63d124605f13aeb576f087e6'),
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


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview, **metadata: Any) -> GbaTextMessageEntry:
    raw = bytes(payload)
    return GbaTextMessageEntry(str(name), str(kind), len(raw), _hash_bytes(raw), dict(metadata))


def _rom_offset(addr: int) -> int:
    addr_i = int(addr)
    return addr_i - GBA_ROM_BASE if addr_i >= GBA_ROM_BASE else addr_i


def _rom_slice(rom: bytes | bytearray | memoryview, addr: int, size: int) -> bytes:
    raw = bytes(rom)
    start = _rom_offset(addr)
    end = start + int(size)
    if start < 0 or end > len(raw):
        raise ValueError(f"ROM text-message slice out of range: 0x{addr:X} size=0x{size:X}")
    return raw[start:end]


def _decode_cp932_string(raw: bytes | bytearray | memoryview) -> str:
    data = bytes(raw)
    head = data.split(b"\x00", 1)[0]
    return head.decode("cp932")


def _decode_u16_table(raw: bytes | bytearray | memoryview) -> tuple[int, ...]:
    data = bytes(raw)
    if len(data) % 2:
        raise ValueError("u16 table size must be multiple of two")
    return tuple(int(data[i]) | (int(data[i + 1]) << 8) for i in range(0, len(data), 2))


def decode_gba_text_message_window(window: GbaTextWindow, raw: bytes | bytearray | memoryview) -> dict[str, Any]:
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
    if window.decode == "cp932_string":
        text = _decode_cp932_string(data)
        decoded["text"] = text
        decoded["expected_text"] = window.expected_text
        decoded["expected_text_match"] = text == window.expected_text
        decoded["encoded_len"] = len(data.split(b"\x00", 1)[0])
    elif window.decode == "u16":
        values = _decode_u16_table(data)
        decoded["values"] = tuple(int(v) for v in values)
        decoded["value_count"] = len(values)
        decoded["expected_values_match"] = tuple(values) == tuple(EXPECTED_U16_TABLES.get(window.name, ()))
    elif window.decode == "code_head":
        decoded["head_hex"] = data[:24].hex()
        decoded["tail_hex"] = data[-12:].hex()
    else:
        decoded["head_hex"] = data[:24].hex()
    return decoded


def _all_windows() -> tuple[GbaTextWindow, ...]:
    return TEXT_STRING_WINDOWS + TABLE_WINDOWS + CODE_WINDOWS


def read_gba_text_window_bytes(window: GbaTextWindow | str, *, rom: bytes | bytearray | memoryview | None = None) -> bytes:
    if isinstance(window, GbaTextWindow):
        spec = window
    else:
        matches = [item for item in _all_windows() if item.name == str(window)]
        if not matches:
            raise KeyError(f"unknown GBA text window: {window!r}")
        spec = matches[0]
    if rom is None and _assets is not None:
        asset = _assets.read_text_window(spec.name)
        if asset is not None:
            if len(asset) < int(spec.size):
                raise ValueError(f"extracted text window {spec.name!r} is truncated")
            return bytes(asset[:int(spec.size)])
    raw_rom = bytes(rom) if rom is not None else None
    if raw_rom is None:
        loaded = _rom_integrity.load_gba_rom_bytes()
        if loaded is None:
            raise FileNotFoundError("GBA ROM image not available in this layout")
        raw_rom = bytes(loaded)
    return _rom_slice(raw_rom, spec.addr, spec.size)


def decode_gba_text_window(window: GbaTextWindow | str, *, rom: bytes | bytearray | memoryview | None = None) -> dict[str, Any]:
    spec = window if isinstance(window, GbaTextWindow) else next(item for item in _all_windows() if item.name == str(window))
    return decode_gba_text_message_window(spec, read_gba_text_window_bytes(spec, rom=rom))


def build_gba_text_message_regression_entries(*, rom: bytes | None = None) -> tuple[GbaTextMessageEntry, ...]:
    entries: list[GbaTextMessageEntry] = []
    for window in _all_windows():
        raw = read_gba_text_window_bytes(window, rom=rom)
        decoded = decode_gba_text_message_window(window, raw)
        entries.append(_entry(
            f"text_message_{window.name}_raw",
            f"{window.kind}_raw",
            raw,
            addr=f"0x{window.addr:08X}",
            decode=window.decode,
            notes=window.notes,
        ))
        entries.append(_entry(
            f"text_message_{window.name}_decoded_json",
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
    for window in TEXT_STRING_WINDOWS:
        decoded_entry = by_name.get(f"text_message_{window.name}_decoded_json")
        if not decoded_entry:
            mismatches.append(f"{window.name}: decoded entry missing")
            continue
        decoded = dict(dict(decoded_entry.get("metadata", {}) or {}).get("decoded", {}) or {})
        if not bool(decoded.get("expected_text_match", False)):
            mismatches.append(f"{window.name}: decoded text mismatch expected={window.expected_text!r} actual={decoded.get('text')!r}")
    for window in TABLE_WINDOWS:
        if window.decode != "u16" or window.name not in EXPECTED_U16_TABLES:
            continue
        decoded_entry = by_name.get(f"text_message_{window.name}_decoded_json")
        if not decoded_entry:
            mismatches.append(f"{window.name}: decoded entry missing")
            continue
        decoded = dict(dict(decoded_entry.get("metadata", {}) or {}).get("decoded", {}) or {})
        if not bool(decoded.get("expected_values_match", False)):
            mismatches.append(f"{window.name}: decoded u16 table mismatch")
    return tuple(mismatches)


def build_gba_text_message_regression_manifest(*, include_rom: bool = True) -> dict[str, Any]:
    entries: tuple[GbaTextMessageEntry, ...] = ()
    rom_available = False
    skipped_reason = ""
    if include_rom:
        try:
            entries = build_gba_text_message_regression_entries()
            rom_available = True
        except FileNotFoundError as exc:
            skipped_reason = str(exc)
    entry_dicts = [entry.as_dict() for entry in entries]
    body = {
        "schema_version": TEXT_MESSAGE_REGRESSION_SCHEMA_VERSION,
        "stage_name": TEXT_MESSAGE_STAGE_NAME,
        "rom_available": bool(rom_available),
        "skipped_reason": skipped_reason,
        "text_string_window_count": len(TEXT_STRING_WINDOWS),
        "table_window_count": len(TABLE_WINDOWS),
        "code_window_count": len(CODE_WINDOWS),
        "window_count": len(_all_windows()),
        "entry_count": len(entry_dicts),
        "entries": entry_dicts,
        "expected_count": len(EXPECTED_TEXT_MESSAGE_HASHES),
    }
    body["manifest_sha256"] = _hash_bytes(_stable_json_bytes(body))
    return body


def verify_gba_text_message_regression(manifest: Mapping[str, Any] | None = None) -> GbaTextMessageRegressionReport:
    data = build_gba_text_message_regression_manifest() if manifest is None else dict(manifest)
    rom_available = bool(data.get("rom_available", False))
    skipped_reason = str(data.get("skipped_reason", ""))
    entries = {str(entry.get("name")): dict(entry) for entry in data.get("entries", ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    if rom_available:
        for name, (expected_size, expected_hash) in EXPECTED_TEXT_MESSAGE_HASHES.items():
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
    return GbaTextMessageRegressionReport(
        ok=not mismatches,
        available=rom_available,
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_TEXT_MESSAGE_HASHES),
        mismatches=tuple(mismatches),
        skipped_reason=skipped_reason if not rom_available else "",
    )


def describe_gba_text_message_regression(report_or_manifest: GbaTextMessageRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_text_message_regression_manifest()
        report = verify_gba_text_message_regression(manifest)
    elif isinstance(report_or_manifest, GbaTextMessageRegressionReport):
        report = report_or_manifest
        manifest = build_gba_text_message_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_text_message_regression(manifest)
    lines = [
        f"GBA text/message/font regression v{TEXT_MESSAGE_REGRESSION_SCHEMA_VERSION}: ok={bool(report.ok)} "
        f"entries={int(report.entry_count)} expected={int(report.matched_expected_count)}/{int(report.expected_count)}",
    ]
    if not report.available:
        lines.append(f"  ROM-backed text/message/font fixtures skipped: {report.skipped_reason or 'ROM unavailable'}")
    else:
        lines.append(
            f"  strings={manifest.get('text_string_window_count', '?')} tables={manifest.get('table_window_count', '?')} "
            f"code_windows={manifest.get('code_window_count', '?')} manifest_sha256={manifest.get('manifest_sha256', '')}"
        )
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_text_message_regression_manifest(path: str | Path, *, include_rom: bool = True) -> str:
    payload = build_gba_text_message_regression_manifest(include_rom=include_rom)
    Path(path).write_text(json.dumps(_json_safe(payload), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return str(path)


def read_gba_text_message_regression_manifest(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("text/message/font regression manifest root must be a JSON object")
    return data


def text_message_regression_surface() -> dict[str, Any]:
    return {
        "schema_version": TEXT_MESSAGE_REGRESSION_SCHEMA_VERSION,
        "stage_name": TEXT_MESSAGE_STAGE_NAME,
        "text_message_font_regression_modeled": True,
        "text_string_window_count": len(TEXT_STRING_WINDOWS),
        "table_window_count": len(TABLE_WINDOWS),
        "code_window_count": len(CODE_WINDOWS),
        "expected_count": len(EXPECTED_TEXT_MESSAGE_HASHES),
        "boundary_count": current_remaining_boundary_count(),
    }


if __name__ == "__main__":
    rep = verify_gba_text_message_regression()
    for line in describe_gba_text_message_regression(rep):
        print(line)
    raise SystemExit(0 if rep.ok else 1)


__all__ = [
    "TEXT_MESSAGE_REGRESSION_SCHEMA_VERSION", "TEXT_MESSAGE_STAGE_NAME",
    "TEXT_STRING_WINDOWS", "TABLE_WINDOWS", "CODE_WINDOWS", "EXPECTED_TEXT_MESSAGE_HASHES", "EXPECTED_U16_TABLES",
    "GbaTextWindow", "GbaTextMessageEntry", "GbaTextMessageRegressionReport",
    "decode_gba_text_message_window", "read_gba_text_window_bytes", "decode_gba_text_window",
    "build_gba_text_message_regression_entries",
    "build_gba_text_message_regression_manifest", "verify_gba_text_message_regression",
    "describe_gba_text_message_regression", "write_gba_text_message_regression_manifest",
    "read_gba_text_message_regression_manifest", "text_message_regression_surface",
]
