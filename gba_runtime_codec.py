"""The static city table of the ROM: neighbours, position and trade flags of the 43 cities."""

from __future__ import annotations

from pathlib import Path

import gba_assets as _assets
import gba_local_files as _local_files

# ---------------------------------------------------------------------------
# GBA ROM / runtime constants
# ---------------------------------------------------------------------------

GBA_ROM_BASE = 0x08000000

GBA_STATIC_CITY_TABLE_BASE = 0x0821C724
GBA_STATIC_CITY_RECORD_STRIDE = 0x20
GBA_STATIC_CITY_COUNT = 43


# ---------------------------------------------------------------------------
# ROM byte helpers / tiny Thumb BL scanner for direct decompilation work
# ---------------------------------------------------------------------------

def candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parent / 'Sangokushi (Japan).gba',
        here.parent.parent / 'Sangokushi (Japan).gba',
        here.parent.parent.parent / 'Sangokushi (Japan).gba',
        Path('/mnt/data/Sangokushi (Japan).gba'),
    ]


def load_gba_rom(path: str | Path | None = None) -> bytes:
    if path is not None:
        return Path(path).read_bytes()
    for candidate in candidate_gba_rom_paths():
        if candidate.is_file():
            return candidate.read_bytes()
    raise _local_files.rom_missing(path)


def va_to_rom_offset(addr: int) -> int:
    return int(addr) - GBA_ROM_BASE


def extract_static_city_table(rom: bytes | None = None) -> bytes:
    if rom is None and _assets is not None:
        table = _assets.read_static_city_table()
        if table is not None:
            expected = GBA_STATIC_CITY_COUNT * GBA_STATIC_CITY_RECORD_STRIDE
            if len(table) < expected:
                raise ValueError("extracted static city table is truncated")
            return bytes(table[:expected])
    rom = load_gba_rom() if rom is None else bytes(rom)
    off = va_to_rom_offset(GBA_STATIC_CITY_TABLE_BASE)
    size = GBA_STATIC_CITY_COUNT * GBA_STATIC_CITY_RECORD_STRIDE
    return bytes(rom[off:off + size])


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_runtime_codec"))
