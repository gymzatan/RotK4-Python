"""Canonical byte codec for GBA profile records and custom profile bank."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

try:
    from .structures import GameState, Officer
except Exception:  # pragma: no cover - standalone uploaded-file layout
    try:
        from structures import GameState, Officer  # type: ignore
    except Exception:
        GameState = object  # type: ignore[assignment]
        Officer = object  # type: ignore[assignment]

try:
    from . import gba_assets as _assets
except Exception:
    try:
        import gba_assets as _assets  # type: ignore
    except Exception:
        _assets = None  # type: ignore

GBA_ROM_BASE = 0x08000000
GBA_PROFILE_ROM_BANK_BASE = 0x082095C0
GBA_PROFILE_STRIDE = 0x24
GBA_PROFILE_ROM_COUNT = 462
GBA_CUSTOM_PROFILE_INDEX_BASE = 462
GBA_CUSTOM_PROFILE_COUNT = 108
GBA_CUSTOM_PROFILE_TABLE_SIZE = GBA_CUSTOM_PROFILE_COUNT * GBA_PROFILE_STRIDE
GBA_CUSTOM_PROFILE_RUNTIME_BASE = 0x02019A74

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
    b"\xEB\xA2": "遼",
    b"\xEB\xA3": "蒯",
    b"\xEB\xA5": "傕",
    b"\xEB\xA6": "瑁",
    b"\xEB\xA7": "汜",
    b"\xEB\xA8": "詡",
    b"\xEB\xA9": "鄧",
    b"\xEB\xAA": "橅",
    b"\xEB\xAB": "龐",
    b"\xEB\xAC": "繇",
    b"\xEB\xAD": "謖",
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
    b"\xEB\xBA": "璋",
    b"\xEB\xBB": "伷",
    b"\xEB\xBC": "褚",
    b"\xEB\xBD": "璜",
    b"\xEB\xBF": "邳",
    b"\xEB\xC0": "備",
    b"\xEB\xC3": "歷",
    b"\xEB\xC6": "僉",
    b"\xEB\xC8": "每",
    b"\xEB\xC9": "毖",
    b"\xEB\xCC": "鄴",
    b"\xEB\xD1": "綝",
    b"\xEB\xD2": "禅",
    b"\xEB\xD4": "魴",
    b"\xEB\xD6": "笮",
    b"\xEB\xD7": "祜",
    b"\xEB\xDA": "毌",
    b"\xEB\xDD": "瞻",
    b"\xEB\xDF": "甫",
    b"\xEB\xEC": "毗",
    b"\xEB\xEE": "宓",
    b"\xEB\xF5": "蹋",
    b"\xEB\xF6": "渴",
    b"\xEB\xF8": "湜",
    b"\xEB\xF9": "湞",
    b"\xEB\xFA": "溫",
    b"\xEB\xFB": "溱",
    b"\xEB\xFC": "滁",
}


@dataclass(frozen=True)
class GbaProfileField:
    offset: int
    size: int
    name: str
    note: str = ""


@dataclass(frozen=True)
class GbaProfileByteDiff:
    profile_index: int
    offset: int
    expected: int
    actual: int
    field: str = ""

    def format(self) -> str:
        label = f" {self.field}" if self.field else ""
        return f"profile {self.profile_index:03d} +0x{self.offset:02X}{label}: expected 0x{self.expected:02X}, actual 0x{self.actual:02X}"


GBA_PROFILE_FIELDS: tuple[GbaProfileField, ...] = (
    GbaProfileField(PROFILE_FAMILY_PERSONALITY, 1, "profile_family_id"),
    GbaProfileField(PROFILE_FAMILY_PERSONALITY + 1, 1, "profile_personality_byte"),
    GbaProfileField(PROFILE_HIDDEN_TRAITS, 2, "profile_hidden_traits_word"),
    GbaProfileField(PROFILE_LEADERSHIP, 1, "leadership"),
    GbaProfileField(PROFILE_MARTIAL, 1, "martial"),
    GbaProfileField(PROFILE_INTELLIGENCE, 1, "intelligence"),
    GbaProfileField(PROFILE_POLITICS, 1, "politics"),
    GbaProfileField(PROFILE_CHARM, 1, "charm"),
)


def _u8(value: int) -> int:
    return max(0, int(value)) & 0xFF


def _u16(value: int) -> int:
    return max(0, int(value)) & 0xFFFF


def _read_u16(raw: bytes | bytearray | memoryview, off: int) -> int:
    off = int(off)
    return int(raw[off]) | (int(raw[off + 1]) << 8)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    value = _u16(value)
    buf[int(off)] = value & 0xFF
    buf[int(off) + 1] = (value >> 8) & 0xFF


def decode_gba_cp932_text(raw: bytes | bytearray | memoryview) -> str:
    """Decode one zero-terminated GBA CP932/gaiji byte string."""
    data = bytes(raw).split(b"\x00", 1)[0]
    out: list[str] = []
    pos = 0
    while pos < len(data):
        b0 = int(data[pos]) & 0xFF
        if b0 < 0x80 or 0xA1 <= b0 <= 0xDF:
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
        here.parent / "Sangokushi (Japan).gba",
        here.parent.parent / "Sangokushi (Japan).gba",
        Path("/mnt/data/Sangokushi (Japan).gba"),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    paths = [Path(path)] if path is not None else _candidate_gba_rom_paths()
    for candidate in paths:
        if candidate.is_file():
            return candidate.read_bytes()
    raise FileNotFoundError("Sangokushi (Japan).gba not found")


def _profile_rom_offset(profile_index: int) -> int:
    index = int(profile_index)
    if not 0 <= index < GBA_PROFILE_ROM_COUNT:
        raise ValueError(f"ROM profile index must be 0..{GBA_PROFILE_ROM_COUNT - 1}, got {index}")
    return (GBA_PROFILE_ROM_BANK_BASE - GBA_ROM_BASE) + index * GBA_PROFILE_STRIDE


def _profile_raw(officer: Officer | None, base_record: bytes | bytearray | memoryview | None = None) -> bytearray:
    if base_record is not None:
        raw = bytes(base_record)
        if len(raw) < GBA_PROFILE_STRIDE:
            raise ValueError(f"profile base_record must be at least 0x24 bytes, got {len(raw)}")
        return bytearray(raw[:GBA_PROFILE_STRIDE])
    raw = getattr(officer, "gba_profile_raw_record", b"") if officer is not None else b""
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b""
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) >= GBA_PROFILE_STRIDE:
        return bytearray(bytes(raw)[:GBA_PROFILE_STRIDE])
    return bytearray(GBA_PROFILE_STRIDE)


def pack_gba_profile_record(officer: Officer, *, base_record: bytes | bytearray | memoryview | None = None) -> bytes:
    rec = _profile_raw(officer, base_record)
    rec[PROFILE_FAMILY_PERSONALITY] = _u8(getattr(officer, "profile_family_id", 0))
    rec[PROFILE_FAMILY_PERSONALITY + 1] = _u8(getattr(officer, "profile_personality_byte", 0))
    _write_u16(rec, PROFILE_HIDDEN_TRAITS, getattr(officer, "profile_hidden_traits_word", 0))
    rec[PROFILE_LEADERSHIP] = _u8(getattr(officer, "leadership", 0))
    rec[PROFILE_MARTIAL] = _u8(getattr(officer, "martial", 0))
    rec[PROFILE_INTELLIGENCE] = _u8(getattr(officer, "intelligence", 0))
    rec[PROFILE_POLITICS] = _u8(getattr(officer, "politics", 0))
    rec[PROFILE_CHARM] = _u8(getattr(officer, "charm", 0))
    return bytes(rec)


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


def hydrate_officer_from_gba_profile_record(officer: Officer, raw: bytes | bytearray | memoryview, *, profile_index: int = -1) -> Officer:
    d = decode_gba_profile_record(raw, profile_index=profile_index)
    for attr in ("profile_family_id", "profile_personality_byte", "profile_hidden_traits_word", "leadership", "martial", "intelligence", "politics", "charm"):
        setattr(officer, attr, int(d[attr]))
    profile_name = str(d.get("profile_name", ""))
    if profile_name:
        officer.name = profile_name
        officer.name_ch = profile_name
    profile_reading = str(d.get("profile_reading", ""))
    if profile_reading:
        setattr(officer, "name_kana", profile_reading)
    if int(profile_index) >= 0:
        officer.gba_profile_index = int(profile_index)
    officer.gba_profile_raw_record = bytes(memoryview(raw)[:GBA_PROFILE_STRIDE])
    return officer


def diff_gba_profile_record(
    officer: Officer,
    raw_record: bytes | bytearray | memoryview,
    *,
    profile_index: int | None = None,
    base_record: bytes | bytearray | memoryview | None = None,
) -> list[GbaProfileByteDiff]:
    idx = int(getattr(officer, "gba_profile_index", -1) if profile_index is None else profile_index)
    expected = pack_gba_profile_record(officer, base_record=base_record or raw_record)
    actual = bytes(raw_record)[:GBA_PROFILE_STRIDE]
    out: list[GbaProfileByteDiff] = []
    for off, (e, a) in enumerate(zip(expected, actual)):
        if e != a:
            field = ""
            for spec in GBA_PROFILE_FIELDS:
                if spec.offset <= off < spec.offset + spec.size:
                    field = spec.name
                    break
            out.append(GbaProfileByteDiff(idx, off, int(e), int(a), field))
    return out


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


def _officer_profile_slot(officer: Officer) -> int:
    idx = int(getattr(officer, "gba_profile_index", -1))
    if GBA_CUSTOM_PROFILE_INDEX_BASE <= idx < GBA_CUSTOM_PROFILE_INDEX_BASE + GBA_CUSTOM_PROFILE_COUNT:
        return idx - GBA_CUSTOM_PROFILE_INDEX_BASE
    return -1


def pack_gba_custom_profile_bank(state: GameState, *, base_table: bytes | bytearray | memoryview | None = None) -> bytes:
    raw = bytearray(bytes(base_table[:GBA_CUSTOM_PROFILE_TABLE_SIZE]) if base_table is not None and len(base_table) >= GBA_CUSTOM_PROFILE_TABLE_SIZE else bytes(GBA_CUSTOM_PROFILE_TABLE_SIZE))
    for officer in list(getattr(state, "officers", []) or []):
        slot = _officer_profile_slot(officer)
        if slot < 0:
            continue
        start = slot * GBA_PROFILE_STRIDE
        raw[start:start + GBA_PROFILE_STRIDE] = pack_gba_profile_record(officer, base_record=raw[start:start + GBA_PROFILE_STRIDE])
    return bytes(raw)


def decode_gba_custom_profile_bank(raw_table: bytes | bytearray | memoryview) -> list[dict[str, int | str]]:
    if len(raw_table) < GBA_CUSTOM_PROFILE_TABLE_SIZE:
        raise ValueError(f"custom profile bank must be at least {GBA_CUSTOM_PROFILE_TABLE_SIZE} bytes")
    return [
        decode_gba_profile_record(
            raw_table[i * GBA_PROFILE_STRIDE:(i + 1) * GBA_PROFILE_STRIDE],
            profile_index=GBA_CUSTOM_PROFILE_INDEX_BASE + i,
        )
        for i in range(GBA_CUSTOM_PROFILE_COUNT)
    ]


def hydrate_state_custom_profiles_from_gba_table(state: GameState, raw_table: bytes | bytearray | memoryview) -> GameState:
    if len(raw_table) < GBA_CUSTOM_PROFILE_TABLE_SIZE:
        raise ValueError(f"custom profile bank must be at least {GBA_CUSTOM_PROFILE_TABLE_SIZE} bytes")
    by_profile = {int(getattr(o, "gba_profile_index", -1)): o for o in list(getattr(state, "officers", []) or [])}
    for slot in range(GBA_CUSTOM_PROFILE_COUNT):
        profile_index = GBA_CUSTOM_PROFILE_INDEX_BASE + slot
        officer = by_profile.get(profile_index)
        if officer is None:
            continue
        start = slot * GBA_PROFILE_STRIDE
        hydrate_officer_from_gba_profile_record(officer, raw_table[start:start + GBA_PROFILE_STRIDE], profile_index=profile_index)
    return state


def diff_gba_custom_profile_bank(state: GameState, raw_table: bytes | bytearray | memoryview, *, base_table: bytes | bytearray | memoryview | None = None) -> list[GbaProfileByteDiff]:
    if len(raw_table) < GBA_CUSTOM_PROFILE_TABLE_SIZE:
        raise ValueError(f"custom profile bank must be at least {GBA_CUSTOM_PROFILE_TABLE_SIZE} bytes")
    out: list[GbaProfileByteDiff] = []
    for officer in list(getattr(state, "officers", []) or []):
        slot = _officer_profile_slot(officer)
        if slot < 0:
            continue
        start = slot * GBA_PROFILE_STRIDE
        record = bytes(raw_table[start:start + GBA_PROFILE_STRIDE])
        base = None
        if base_table is not None and len(base_table) >= start + GBA_PROFILE_STRIDE:
            base = bytes(base_table[start:start + GBA_PROFILE_STRIDE])
        out.extend(diff_gba_profile_record(officer, record, profile_index=GBA_CUSTOM_PROFILE_INDEX_BASE + slot, base_record=base or record))
    return out


def format_gba_profile_diffs(diffs: Sequence[GbaProfileByteDiff], *, limit: int = 64) -> list[str]:
    rows = [d.format() for d in list(diffs)[: max(0, int(limit))]]
    if len(diffs) > len(rows):
        rows.append(f"... {len(diffs) - len(rows)} more profile byte diffs")
    if not rows:
        rows.append("no modeled profile diffs")
    return rows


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
