"""The layout of the profile records ``0x082095C0`` and ``0x02019A74``, and the characters of their names."""

from __future__ import annotations

import codecs

GBA_ROM_BASE = 0x08000000
GBA_PROFILE_ROM_BANK_BASE = 0x082095C0
GBA_PROFILE_STRIDE = 0x24
GBA_PROFILE_ROM_COUNT = 462
GBA_CUSTOM_PROFILE_COUNT = 108
PROFILE_FAMILY_PERSONALITY = 0x1A
PROFILE_HIDDEN_TRAITS = 0x1C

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
_GBA_GAIJI_BYTES = {char: pair for pair, char in GBA_CP932_GAIJI.items()}


def decode_gba_cp932_text(raw: bytes | bytearray | memoryview) -> str:
    """Decode one zero-terminated GBA CP932/gaiji byte string.

    ``0x80..0x9F`` and ``0xE0..0xFC`` begin a sign of two bytes, as in ``0x080B2B84``; every other byte is a sign of its own.
    """
    data = bytes(raw).split(b"\x00", 1)[0]
    out: list[str] = []
    pos = 0
    while pos < len(data):
        b0 = data[pos]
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


def _gba_text_error(error: UnicodeError) -> tuple[str | bytes, int]:
    """Translate the game's own characters, and the CP932 extensions, in both directions."""
    if isinstance(error, UnicodeDecodeError):
        pair = bytes(error.object[error.start:error.start + 2])
        return GBA_CP932_GAIJI.get(pair) or pair.decode("cp932"), error.start + 2
    if isinstance(error, UnicodeEncodeError):
        return b"".join(
            _GBA_GAIJI_BYTES.get(char) or char.encode("cp932") for char in error.object[error.start:error.end]
        ), error.end
    raise error


GBA_TEXT_ERRORS = "gba_text"
codecs.register_error(GBA_TEXT_ERRORS, _gba_text_error)


__all__ = [name for name in globals() if name.startswith("GBA_") or name.startswith("PROFILE_")]
__all__ += ["decode_gba_cp932_text"]
