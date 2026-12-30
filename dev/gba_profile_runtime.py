"""The profile records of the ROM, 0x24 bytes each, with their CP932 names."""

from __future__ import annotations

from pathlib import Path

import gba_assets as _assets
import gba_local_files as _local_files

GBA_ROM_BASE = 0x08000000
GBA_PROFILE_ROM_BANK_BASE = 0x082095C0
GBA_PROFILE_STRIDE = 0x24
GBA_PROFILE_ROM_COUNT = 462

PROFILE_FAMILY_PERSONALITY = 0x1A
PROFILE_HIDDEN_TRAITS = 0x1C
PROFILE_LEADERSHIP = 0x1E
PROFILE_MARTIAL = 0x1F
PROFILE_INTELLIGENCE = 0x20
PROFILE_POLITICS = 0x21
PROFILE_CHARM = 0x22
PROFILE_NAME_OFFSET = 0x00
PROFILE_NAME_BYTES = 0x08
PROFILE_READING_OFFSET = 0x09
PROFILE_READING_BYTES = 0x0B

# The GBA text surfaces are CP932 plus a small game-local gaiji range for
# 三国志 names that are outside the standard codec.
GBA_CP932_GAIJI: dict[bytes, str] = {
    b"\xEB\x9F": "瓚",
    b"\xEB\xA0": "昱",
    b"\xEB\xA1": "彧",
    b"\xEB\xA2": "郃",
    b"\xEB\xA3": "蒯",
    b"\xEB\xA5": "傕",
    b"\xEB\xA6": "邕",
    b"\xEB\xA7": "汜",
    b"\xEB\xA8": "詡",
    b"\xEB\xA9": "鄧",
    b"\xEB\xAA": "兗",
    b"\xEB\xAB": "龐",
    b"\xEB\xAC": "繇",
    b"\xEB\xAD": "邈",
    b"\xEB\xAE": "隲",
    b"\xEB\xB0": "闞",
    b"\xEB\xB1": "玠",
    b"\xEB\xB3": "邢",
    b"\xEB\xB4": "歆",
    b"\xEB\xB5": "闓",
    b"\xEB\xB6": "禕",
    b"\xEB\xB7": "譙",
    b"\xEB\xB8": "琬",
    b"\xEB\xB9": "郝",
    b"\xEB\xBA": "琮",
    b"\xEB\xBB": "伷",
    b"\xEB\xBC": "褚",
    b"\xEB\xBD": "璜",
    b"\xEB\xBF": "邳",
    b"\xEB\xC0": "琦",
    b"\xEB\xC3": "并",
    b"\xEB\xC6": "彤",
    b"\xEB\xC8": "釭",
    b"\xEB\xC9": "涪",
    b"\xEB\xCC": "鄴",
    b"\xEB\xD1": "綝",
    b"\xEB\xD2": "諶",
    b"\xEB\xD4": "昕",
    b"\xEB\xD6": "笮",
    b"\xEB\xD7": "祜",
    b"\xEB\xDA": "毌",
    b"\xEB\xDD": "靚",
    b"\xEB\xDF": "頎",
    b"\xEB\xEC": "毗",
    b"\xEB\xEE": "宓",
    b"\xEB\xF5": "蹋",
    b"\xEB\xF6": "滎",
    b"\xEB\xF8": "蒺",
    b"\xEB\xF9": "湞",
    b"\xEB\xFA": "溫",
    b"\xEB\xFB": "溱",
    b"\xEB\xFC": "滁",
}


def _read_u16(raw: bytes | bytearray | memoryview, off: int) -> int:
    off = int(off)
    return int(raw[off]) | (int(raw[off + 1]) << 8)


def decode_gba_cp932_text(raw: bytes | bytearray | memoryview) -> str:
    """Decode one zero-terminated GBA CP932/gaiji byte string.

    ``0x80..0x9F`` and ``0xE0..0xFC`` begin a sign of two bytes, as in ``0x080B2B84``; every other byte is a sign of its own.
    """
    data = bytes(raw).split(b"\x00", 1)[0]
    out: list[str] = []
    pos = 0
    while pos < len(data):
        b0 = int(data[pos]) & 0xFF
        if b0 < 0x80 or 0xA0 <= b0 <= 0xDF or b0 >= 0xFD:
            out.append(bytes((b0,)).decode("cp932"))
            pos += 1
            continue
        if pos + 1 >= len(data):
            raise UnicodeDecodeError("cp932", data, pos, pos + 1, "truncated GBA lead byte")
        pair = data[pos:pos + 2]
        mapped = GBA_CP932_GAIJI.get(pair)
        if mapped is not None:
            out.append(mapped)
        else:
            out.append(pair.decode("cp932"))
        pos += 2
    return "".join(out)


def _candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parents[1] / "Sangokushi (Japan).gba",
        here.parents[2] / "Sangokushi (Japan).gba",
        Path("/mnt/data/Sangokushi (Japan).gba"),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    paths = [Path(path)] if path is not None else _candidate_gba_rom_paths()
    for candidate in paths:
        if candidate.is_file():
            return candidate.read_bytes()
    raise _local_files.rom_missing(path)


def _profile_rom_offset(profile_index: int) -> int:
    index = int(profile_index)
    if not 0 <= index < GBA_PROFILE_ROM_COUNT:
        raise ValueError(f"ROM profile index must be 0..{GBA_PROFILE_ROM_COUNT - 1}, got {index}")
    return (GBA_PROFILE_ROM_BANK_BASE - GBA_ROM_BASE) + index * GBA_PROFILE_STRIDE


def decode_gba_profile_record(raw: bytes | bytearray | memoryview, *, profile_index: int = -1) -> dict[str, int | str]:
    if len(raw) < GBA_PROFILE_STRIDE:
        raise ValueError(f"profile record must be at least 0x24 bytes, got {len(raw)}")
    mv = memoryview(raw)[:GBA_PROFILE_STRIDE]
    return {
        "profile_index": int(profile_index),
        "profile_name": decode_gba_cp932_text(mv[PROFILE_NAME_OFFSET:PROFILE_NAME_OFFSET + PROFILE_NAME_BYTES]),
        "profile_reading": decode_gba_cp932_text(mv[PROFILE_READING_OFFSET:PROFILE_READING_OFFSET + PROFILE_READING_BYTES]),
        "profile_family_id": int(mv[PROFILE_FAMILY_PERSONALITY]) & 0xFF,
        "profile_personality_byte": int(mv[PROFILE_FAMILY_PERSONALITY + 1]) & 0xFF,
        "profile_hidden_traits_word": _read_u16(mv, PROFILE_HIDDEN_TRAITS),
        "leadership": int(mv[PROFILE_LEADERSHIP]) & 0xFF,
        "martial": int(mv[PROFILE_MARTIAL]) & 0xFF,
        "intelligence": int(mv[PROFILE_INTELLIGENCE]) & 0xFF,
        "politics": int(mv[PROFILE_POLITICS]) & 0xFF,
        "charm": int(mv[PROFILE_CHARM]) & 0xFF,
    }


def extract_gba_rom_profile_record(profile_index: int, *, rom: bytes | None = None) -> bytes:
    if rom is None and _assets is not None:
        table = _assets.read_profile_rom_bank()
        if table is not None:
            start = int(profile_index) * GBA_PROFILE_STRIDE
            end = start + GBA_PROFILE_STRIDE
            if start < 0 or end > len(table):
                raise ValueError("profile record exceeds extracted profile table")
            return bytes(table[start:end])
    rom = load_gba_rom_bytes() if rom is None else bytes(rom)
    start = _profile_rom_offset(profile_index)
    end = start + GBA_PROFILE_STRIDE
    if end > len(rom):
        raise ValueError("profile record exceeds ROM image")
    return bytes(rom[start:end])


def extract_gba_rom_profile_table(*, start_index: int = 0, count: int = GBA_PROFILE_ROM_COUNT, rom: bytes | None = None) -> bytes:
    if rom is None and _assets is not None:
        table = _assets.read_profile_rom_bank()
        if table is not None:
            start = int(start_index) * GBA_PROFILE_STRIDE
            end = start + int(count) * GBA_PROFILE_STRIDE
            if start < 0 or end > len(table):
                raise ValueError("profile table slice exceeds extracted profile table")
            return bytes(table[start:end])
    rom = load_gba_rom_bytes() if rom is None else bytes(rom)
    start = _profile_rom_offset(start_index)
    size = int(count) * GBA_PROFILE_STRIDE
    end = start + size
    if end > len(rom):
        raise ValueError("profile table exceeds ROM image")
    return bytes(rom[start:end])


__all__ = [name for name in globals() if name.startswith("GBA_") or name.startswith("PROFILE_") or name.startswith("Gba")]
__all__ += [
    "load_gba_rom_bytes", "decode_gba_cp932_text",
    "pack_gba_profile_record", "decode_gba_profile_record",
    "hydrate_officer_from_gba_profile_record", "diff_gba_profile_record",
    "extract_gba_rom_profile_record", "extract_gba_rom_profile_table",
    "pack_gba_custom_profile_bank", "decode_gba_custom_profile_bank",
    "hydrate_state_custom_profiles_from_gba_table", "diff_gba_custom_profile_bank",
    "format_gba_profile_diffs",
]


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_profile_runtime"))
