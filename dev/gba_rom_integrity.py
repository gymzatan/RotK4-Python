"""GBA ROM integrity fixtures.

These checks are intentionally small and deterministic.  They make sure the ROM
image used for exact table/resource helpers is the same GBA build that the
reverse-engineered constants target: `SANGOKUSHI` / `ASXJ` / maker `C8`, 8 MiB.

Without the ROM nothing is checked: the report says so in ``left_out``.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
import hashlib
import os
import sys

import gba_local_files as _local_files

GBA_EXPECTED_TITLE = 'SANGOKUSHI'
GBA_EXPECTED_GAME_CODE = 'ASXJ'
GBA_EXPECTED_MAKER_CODE = 'C8'
GBA_EXPECTED_VERSION = 0
GBA_EXPECTED_ROM_SIZE = 0x800000
GBA_EXPECTED_FULL_SHA256 = '6cbbb79a51d6b886c353da0a6562be9b5bacb05d4d212c1f3325a0dc35959af7'

GBA_ROM_BASE = 0x08000000


@dataclass(frozen=True)
class GbaRomIdentity:
    title: str
    game_code: str
    maker_code: str
    version: int
    size: int
    sha256_hex: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaRomSectionFixture:
    name: str
    offset: int
    size: int
    sha256_hex: str
    note: str = ''

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaRomIntegrityReport:
    ok: bool
    available: bool
    identity: GbaRomIdentity
    section_count: int
    matched_sections: int
    mismatches: tuple[str, ...]
    left_out: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d['identity'] = self.identity.as_dict()
        return d


GBA_ROM_SECTION_FIXTURES: tuple[GbaRomSectionFixture, ...] = (
    GbaRomSectionFixture('header', 0x000000, 0x00C0, '984b128d5ef4b05d41698230fe5dd6275811e78a2d5489d14a49a15a77358fcf', 'GBA header / logo / identity window'),
    GbaRomSectionFixture('scenario_header_table', 0x21C34C, 0x03D8, 'b345e2b8ea65e45908d1a8709d7250259de81b0f99724331dcb6f573c1190064', '6 * 0xA4 scenario headers'),
    GbaRomSectionFixture('city_static_table', 0x21C724, 0x0560, '4e705259d05d05f670c2c7dbf4ed4b68e6c09a25a55811bfc8a168a39365ca35', '43 * 0x20 static city table'),
    GbaRomSectionFixture('scenario_city_init_table', 0x21CC84, 0x5CB8, 'e092b579b4475c7667a3e9703061691fc069942cd861b0a28c9068d93f7bc9ae', '6 * 43 * 0x5C city init records'),
    GbaRomSectionFixture('profile_rom_bank', 0x2095C0, 0x40F8, '1384dbbe3fce4c2e8a7be29f5b52e8490fd8eaed92a2c8721ec3f8fad1b9d90d', '462 * 0x24 profile bank records'),
    GbaRomSectionFixture('battle_resource_table', 0x27E138, 0x0400, 'fce492d420b338d27a41d1e92c1a1026ac0240273d1762e84206006b257ebcf5', 'battle resource offset table window'),
    GbaRomSectionFixture('battle_resource_blob_head', 0x4BA43D, 0x10000, '17991f599bceaa183a18053814a8d7f738f49f57fd19dbfb9586db877bd245e8', 'battle compressed resource blob prefix'),
    GbaRomSectionFixture('terrain_resource_table', 0x27E1D8, 0x0200, 'a4490934cd46b8c699648c0e0d16b9e2ab2ba04190eb9717ba6f9d64adf20c9d', 'terrain resource offset table window'),
    GbaRomSectionFixture('terrain_resource_blob_head', 0x4A2442, 0x10000, '055b565d2540987cb4135723a7ca9fd1a5392d6ef8dd4b6c3c85a764c2d6c6c0', 'terrain compressed resource blob prefix'),
    GbaRomSectionFixture('battle_terrain_cost_table', 0x1E3648, 0x0020, 'f784ccd1dd731b826ff7acabb204c1e58ae19e2af073f7ab1c48fc5c99a79f99', '16-entry terrain cost table'),
    GbaRomSectionFixture('battle_weather_tables', 0x1E3AF8, 0x0060, '5cb1707ed62a977f0bbe1e20d66bc9465b859a183414e318c77bfa4d316e2a99', 'weather/wind threshold tables window'),
)


def candidate_gba_rom_paths() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        here.parents[1] / 'Sangokushi (Japan).gba',
        here.parents[2] / 'Sangokushi (Japan).gba',
        Path('/mnt/data/Sangokushi (Japan).gba'),
    ]


def load_gba_rom_bytes(path: str | Path | None = None) -> bytes | None:
    paths = [Path(path)] if path is not None else candidate_gba_rom_paths()
    for candidate in paths:
        try:
            if candidate.is_file():
                return candidate.read_bytes()
        except OSError:
            continue
    return None


def forbid_gba_rom(what: str) -> None:
    """From here on this process fails with an ``AssertionError`` when any module opens a ``.gba`` file."""

    def opened(event: str, args: tuple[Any, ...]) -> None:
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)) and os.fsdecode(args[0]).lower().endswith('.gba'):
            raise AssertionError(f'{what} opened the ROM: {os.fsdecode(args[0])}')

    sys.addaudithook(opened)


def identify_gba_rom(rom: bytes | bytearray | memoryview) -> GbaRomIdentity:
    raw = bytes(rom)
    title = raw[0xA0:0xAC].rstrip(b'\x00 ').decode('ascii', errors='replace') if len(raw) >= 0xC0 else ''
    game_code = raw[0xAC:0xB0].decode('ascii', errors='replace') if len(raw) >= 0xB0 else ''
    maker_code = raw[0xB0:0xB2].decode('ascii', errors='replace') if len(raw) >= 0xB2 else ''
    version = raw[0xBC] if len(raw) > 0xBC else -1
    return GbaRomIdentity(title, game_code, maker_code, version, len(raw), hashlib.sha256(raw).hexdigest())


def iter_gba_rom_section_fixtures() -> tuple[GbaRomSectionFixture, ...]:
    return GBA_ROM_SECTION_FIXTURES


def verify_gba_rom_integrity(
    path: str | Path | None = None,
    *,
    strict_full_hash: bool = False,
) -> GbaRomIntegrityReport:
    rom = load_gba_rom_bytes(path)
    if rom is None:
        empty = GbaRomIdentity('', '', '', -1, 0, '')
        return GbaRomIntegrityReport(True, False, empty, len(GBA_ROM_SECTION_FIXTURES), 0, (),
                                     (_local_files.left_out(f'header, size, SHA-256 and {len(GBA_ROM_SECTION_FIXTURES)} sections of the ROM', _local_files.rom_missing(path)),))

    identity = identify_gba_rom(rom)
    mismatches: list[str] = []
    if identity.title != GBA_EXPECTED_TITLE:
        mismatches.append(f'title expected={GBA_EXPECTED_TITLE!r} actual={identity.title!r}')
    if identity.game_code != GBA_EXPECTED_GAME_CODE:
        mismatches.append(f'game_code expected={GBA_EXPECTED_GAME_CODE!r} actual={identity.game_code!r}')
    if identity.maker_code != GBA_EXPECTED_MAKER_CODE:
        mismatches.append(f'maker expected={GBA_EXPECTED_MAKER_CODE!r} actual={identity.maker_code!r}')
    if identity.version != GBA_EXPECTED_VERSION:
        mismatches.append(f'version expected={GBA_EXPECTED_VERSION} actual={identity.version}')
    if identity.size != GBA_EXPECTED_ROM_SIZE:
        mismatches.append(f'size expected=0x{GBA_EXPECTED_ROM_SIZE:X} actual=0x{identity.size:X}')
    if strict_full_hash and identity.sha256_hex != GBA_EXPECTED_FULL_SHA256:
        mismatches.append('full_sha256 mismatch')

    matched = 0
    for fixture in GBA_ROM_SECTION_FIXTURES:
        start, end = int(fixture.offset), int(fixture.offset) + int(fixture.size)
        if end > len(rom):
            mismatches.append(f'{fixture.name}: range exceeds ROM')
            continue
        actual = hashlib.sha256(rom[start:end]).hexdigest()
        if actual == fixture.sha256_hex:
            matched += 1
        else:
            mismatches.append(f'{fixture.name}: sha256 expected={fixture.sha256_hex} actual={actual}')
    return GbaRomIntegrityReport(not mismatches, True, identity, len(GBA_ROM_SECTION_FIXTURES), matched, tuple(mismatches))


def format_gba_rom_integrity_report(report: GbaRomIntegrityReport) -> str:
    if not report.available:
        return f'GBA ROM integrity: LEFT OUT; {report.left_out[0]}'
    status = 'OK' if report.ok else 'NG'
    return (
        f'GBA ROM integrity: {status}; title={report.identity.title} code={report.identity.game_code} '
        f'maker={report.identity.maker_code} version={report.identity.version}; '
        f'sections={report.matched_sections}/{report.section_count}; sha256={report.identity.sha256_hex}'
    )


def post_boundary_quality_surface(*, rom_available: bool | None = None) -> dict[str, Any]:
    if rom_available is None:
        rom_available = load_gba_rom_bytes() is not None
    return {
        'remaining_boundary_count': current_remaining_boundary_count(),
        'rom_integrity_fixture_modeled': True,
        'trace_fixture_schema_version': 1,
        'rom_available': bool(rom_available),
        'section_fixture_count': len(GBA_ROM_SECTION_FIXTURES),
        'expected_title': GBA_EXPECTED_TITLE,
        'expected_game_code': GBA_EXPECTED_GAME_CODE,
        'expected_maker_code': GBA_EXPECTED_MAKER_CODE,
        'expected_rom_size': GBA_EXPECTED_ROM_SIZE,
    }


__all__ = [
    'GBA_EXPECTED_TITLE', 'GBA_EXPECTED_GAME_CODE', 'GBA_EXPECTED_MAKER_CODE',
    'GBA_EXPECTED_VERSION', 'GBA_EXPECTED_ROM_SIZE', 'GBA_EXPECTED_FULL_SHA256',
    'GbaRomIdentity', 'GbaRomSectionFixture', 'GbaRomIntegrityReport',
    'candidate_gba_rom_paths', 'load_gba_rom_bytes', 'forbid_gba_rom', 'identify_gba_rom',
    'iter_gba_rom_section_fixtures', 'verify_gba_rom_integrity',
    'format_gba_rom_integrity_report', 'post_boundary_quality_surface',
]


def main() -> int:
    result = verify_gba_rom_integrity(strict_full_hash=True)
    print(format_gba_rom_integrity_report(result))
    return _local_files.finish(
        'gba_rom_integrity', f'header, size, SHA-256 and {result.matched_sections} sections of the ROM' if result.available else '', result.left_out, result.mismatches)


if __name__ == '__main__':
    raise SystemExit(_local_files.ended('gba_rom_integrity', main))
