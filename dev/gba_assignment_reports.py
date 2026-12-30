"""The table of the search areas ``0x081F6D4D``: 8 rows of 20 bytes, the first seven are city choices, ``0xFF`` ends them."""

from __future__ import annotations

from pathlib import Path

import gba_assets as _assets
import gba_local_files as _local_files

GBA_ROM_BASE = 0x08000000
GBA_SEARCH_AREA_CITY_TABLE_ADDR = 0x081F6D4D
GBA_SEARCH_AREA_COUNT = 8
GBA_SEARCH_AREA_ROW_STRIDE = 20
GBA_SEARCH_AREA_RANDOM_SLOTS = 7

# Native area table, copied from 0x081F6D4D.  Each row is 20 bytes; only the
# first seven entries are sampled by ``rand(7)``.  Keeping the rest in ROM is not
# necessary for packet construction, but the row stride and table address are
# returned for traceability.
GBA_SEARCH_AREA_CITY_CHOICES: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6),
    (7, 16, 17, 0xFF, 0xFF, 0xFF, 0xFF),
    (8, 9, 18, 19, 20, 0xFF, 0xFF),
    (31, 32, 33, 34, 35, 36, 0xFF),
    (10, 11, 12, 13, 14, 15, 0xFF),
    (21, 22, 23, 24, 25, 26, 0xFF),
    (27, 28, 29, 30, 0xFF, 0xFF, 0xFF),
    (37, 39, 40, 41, 42, 38, 0xFF),
)


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parents[1] / 'Sangokushi (Japan).gba',
        here.parents[2] / 'Sangokushi (Japan).gba',
        Path('/mnt/data/Sangokushi (Japan).gba'),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes:
    paths = [Path(path)] if path is not None else _candidate_gba_rom_paths()
    for candidate in paths:
        if candidate.is_file():
            return candidate.read_bytes()
    raise _local_files.rom_missing(path)


def read_gba_search_area_city_choices(rom: bytes | bytearray | memoryview | None = None) -> tuple[tuple[int, ...], ...]:
    """Read the first seven city slots from the native 8-area table."""
    if rom is None and _assets is not None:
        asset = _assets.read_search_area_city_table()
        if asset is not None:
            expected = GBA_SEARCH_AREA_COUNT * GBA_SEARCH_AREA_ROW_STRIDE
            if len(asset) < expected:
                raise ValueError("extracted search-area city table is truncated")
            rows: list[tuple[int, ...]] = []
            for area in range(GBA_SEARCH_AREA_COUNT):
                start = area * GBA_SEARCH_AREA_ROW_STRIDE
                rows.append(tuple(int(v) & 0xFF for v in asset[start:start + GBA_SEARCH_AREA_RANDOM_SLOTS]))
            return tuple(rows)
    try:
        raw = load_gba_rom_bytes() if rom is None else bytes(rom)
        off = GBA_SEARCH_AREA_CITY_TABLE_ADDR - GBA_ROM_BASE
        rows: list[tuple[int, ...]] = []
        for area in range(GBA_SEARCH_AREA_COUNT):
            start = off + area * GBA_SEARCH_AREA_ROW_STRIDE
            rows.append(tuple(int(v) & 0xFF for v in raw[start:start + GBA_SEARCH_AREA_RANDOM_SLOTS]))
        if len(rows) == GBA_SEARCH_AREA_COUNT and all(len(row) == GBA_SEARCH_AREA_RANDOM_SLOTS for row in rows):
            return tuple(rows)
    except Exception:
        pass
    return GBA_SEARCH_AREA_CITY_CHOICES


__all__ = [
    'GBA_SEARCH_AREA_CITY_TABLE_ADDR',
    'GBA_SEARCH_AREA_CITY_CHOICES',
    'read_gba_search_area_city_choices',
]


if __name__ == "__main__":
    raise SystemExit(_local_files.library("gba_assignment_reports"))
