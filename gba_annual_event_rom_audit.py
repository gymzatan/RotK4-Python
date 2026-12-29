"""ROM-backed audit for the GBA January root and appearance tables.

The ROM is a local read-only fixture and is never copied into the repository.
The source-only runtime consumes the checked-in CSV rows verified here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import gba_local_files
import gba_rom_integrity

sys.path.insert(0, str(Path(__file__).resolve().parent / "rom_free_csv_runtime"))
import run_game as _run_game

os.environ[_run_game._assets.GBA_ASSET_DIR_ENV] = str(_run_game._resolve_asset_dir(None))
_run_game._install_package_shell()
from rotk_game.data import csv_game_data


ROM_BASE = 0x08000000

FUNCTION_BODIES: tuple[tuple[str, int, int, str], ...] = (
    ("annual_payroll_08069af4", 0x08069AF4, 0x08069E2C, "d203380c84593b881d7db1663123611b38c68c9788028df67cb5070f814368fa"),
    ("annual_population_08069e2c", 0x08069E2C, 0x08069E94, "eb3f65a4bd73985cfc822eeacee9a33733c0d2c6a9178db78fc1deab67310f7d"),
    ("annual_service_08069e94", 0x08069E94, 0x08069F28, "c3c6d18729398a5155609b178f3d208450d40f5191641b4e28f2eb3e2b090edd"),
    ("annual_random_free_08069f28", 0x08069F28, 0x08069F8C, "ae8c6921f56a850f15fded7c945602084c44a472316a1bc2dcf955854ecd268d"),
    ("annual_activate_insert_08069f8c", 0x08069F8C, 0x0806A144, "db63e04d1d0dfcf2df2df7350e503c7f6e80dbc437c5825ca1cf108a966ba9fe"),
    ("annual_randomize_0806a144", 0x0806A144, 0x0806A1E8, "9b94ec02d35b9ada5ad5084c4b715bb01c9d55af17a6a5d123c5c704276d75ef"),
    ("annual_hidden_0806a1e8", 0x0806A1E8, 0x0806A47C, "18b45116c0fb58b421358f01d7e9b2aff2184c0ee4aa7885ffe467ae867bd876"),
    ("annual_place_0806a47c", 0x0806A47C, 0x0806A790, "714fba796c82f92a39fe6352d99b6d919716b5397b7a845076085358e6062753"),
    ("annual_appearance_0806a790", 0x0806A790, 0x0806A920, "183dd35af1d1c3d44b4a91775619f5a45369a5667474772a7e3884fb6a5b5598"),
    ("annual_loyalty_0806a920", 0x0806A920, 0x0806A9D4, "b34c0dbe2cc2791dcf1be9c1352eade67cf4674c00f25475e303791f35fb018a"),
    ("annual_people_loyalty_0806a9d4", 0x0806A9D4, 0x0806AA30, "831b0ad40b89799f1cd9a4f13701c207213c7acb759c588c98bd864d489eb9e6"),
    ("annual_root_0806aa30", 0x0806AA30, 0x0806AA54, "4144f097f306348b9c458e94f631dd808fa6ba7b79aedeb46d09e0fae7853e2b"),
    ("scenario_init_08086d6c", 0x08086D6C, 0x08086EE6, "e911d5aac80aa4620bf1889ac03175a1440b595cc58c257a0667963bb99fc62e"),
    ("runtime_b_init_08008b34", 0x08008B34, 0x08008B5C, "7abc4dabe006fbdd6ae5e0b73c20e2bfbca9643f5f4568c31e0ffc38c2804c49"),
    ("officer_death_cleanup_0800a2f0", 0x0800A2F0, 0x0800A468, "1a603e7066d02ebd5437bd44c5106d32d4b25dbcef9200821cb734edf200e763"),
    ("ruler_succession_08065a9c", 0x08065A9C, 0x08065C78, "2b66c384417f4de829eb1a46f64d6eef6f8e1ab30330f029375c8c78efcfc768"),
    ("officer_death_handler_08066010", 0x08066010, 0x080662C8, "eac3f6c03ec73dc7df8bd8c2b347c587926238dba3e4c8b380adce48abeb73bb"),
    ("quarterly_death_chain_080662c8", 0x080662C8, 0x0806632C, "22bbc8d081e8eb05f6104aee050b855707d33f0ce5f4b0d751e471378900337f"),
)

ANNUAL_ROOT_CALLS = (
    (0x0806AA34, 0x08069AF4),
    (0x0806AA38, 0x08069E2C),
    (0x0806AA3C, 0x08069E94),
    (0x0806AA40, 0x0806A790),
    (0x0806AA44, 0x0806A920),
    (0x0806AA48, 0x0806A9D4),
)

MONTH_ROOT_CALLS = (
    (0x08062F52, 0x08069A9C),
    (0x08062F5E, 0x0806AA30),
    (0x08062F62, 0x0807EFDC),
)

RULER_DEATH_CALLS = (
    (0x08066314, 0x08066010),
    (0x08066130, 0x0800A2F0),
    (0x08066176, 0x0800A2F0),
    (0x08066244, 0x0800A2F0),
    (0x080662BA, 0x0800A2F0),
    (0x0800A408, 0x08009640),
    (0x0800A42E, 0x08065A9C),
    (0x0800A456, 0x08007210),
)

SCENARIO_RUNTIME_A_BLANK = bytes.fromhex("ffff00000000000000ffff00000000000700ffff")
RUNTIME_B_TEMPLATE = bytes.fromhex("01ffffff00ff00000000ffffffffffffffff00000000000000000000")


def _slice(rom: bytes, start_addr: int, end_addr: int) -> bytes:
    start = start_addr - ROM_BASE
    end = end_addr - ROM_BASE
    if start < 0 or end > len(rom) or end < start:
        raise ValueError(f"ROM range is invalid: 0x{start_addr:08X}..0x{end_addr:08X}")
    return rom[start:end]


def _u16(rom: bytes, addr: int) -> int:
    return int.from_bytes(_slice(rom, addr, addr + 2), "little")


def _u32(rom: bytes, addr: int) -> int:
    return int.from_bytes(_slice(rom, addr, addr + 4), "little")


def _sign_extend(value: int, bits: int) -> int:
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def _thumb_bl_target(rom: bytes, call_site: int) -> int:
    hi = _u16(rom, call_site)
    lo = _u16(rom, call_site + 2)
    if (hi & 0xF800) != 0xF000 or (lo & 0xF800) != 0xF800:
        raise AssertionError(f"0x{call_site:08X} is not a Thumb BL")
    encoded = ((hi & 0x07FF) << 12) | ((lo & 0x07FF) << 1)
    return (call_site + 4 + _sign_extend(encoded, 23))


def audit_annual_rom(rom_path: str | Path | None = None) -> dict[str, Any]:
    rom = gba_rom_integrity.load_gba_rom_bytes(rom_path)
    if rom is None:
        raise gba_local_files.rom_missing(rom_path)
    identity = gba_rom_integrity.identify_gba_rom(rom)
    if identity.sha256_hex != gba_rom_integrity.GBA_EXPECTED_FULL_SHA256:
        raise AssertionError(f"unexpected GBA ROM SHA-256: {identity.sha256_hex}")

    body_rows: list[dict[str, Any]] = []
    for name, start, end, expected in FUNCTION_BODIES:
        actual = hashlib.sha256(_slice(rom, start, end)).hexdigest()
        if actual != expected:
            raise AssertionError(f"{name} body hash mismatch: {actual}")
        body_rows.append({"name": name, "start": start, "end": end, "sha256": actual})

    for call_site, expected_target in ANNUAL_ROOT_CALLS + MONTH_ROOT_CALLS + RULER_DEATH_CALLS:
        actual_target = _thumb_bl_target(rom, call_site)
        if actual_target != expected_target:
            raise AssertionError(
                f"BL target mismatch at 0x{call_site:08X}: 0x{actual_target:08X}"
            )

    blank = _slice(rom, 0x081F7F10, 0x081F7F24)
    template_b = _slice(rom, 0x080D2F84, 0x080D2FA0)
    if blank != SCENARIO_RUNTIME_A_BLANK:
        raise AssertionError(f"0x081F7F10 blank runtime-A template mismatch: {blank.hex()}")
    if template_b != RUNTIME_B_TEMPLATE:
        raise AssertionError(f"0x080D2F84 runtime-B template mismatch: {template_b.hex()}")
    if _thumb_bl_target(rom, 0x08086E18) != 0x0806AF2C:
        raise AssertionError("0x08086E04 template fill no longer calls 0x0806AF2C")
    if _thumb_bl_target(rom, 0x08086EBE) != 0x08008B34:
        raise AssertionError("scenario runtime-B loop no longer calls 0x08008B34")

    cap_table = _u32(rom, 0x080A851C)
    population_cap = _u16(rom, cap_table + 0x10)
    if cap_table != 0x080FA2BC or population_cap != 30000:
        raise AssertionError(
            f"population cap source mismatch: ptr=0x{cap_table:08X} value={population_cap}"
        )

    record_ptrs = tuple(_u32(rom, 0x081F6D10 + sid * 4) for sid in range(6))
    year_ptrs = tuple(_u32(rom, 0x081F6D28 + sid * 4) for sid in range(6))
    table_rows: list[dict[str, Any]] = []
    for sid, count in enumerate(csv_game_data.ANNUAL_APPEARANCE_COUNTS):
        records, years = csv_game_data.read_annual_appearance_tables(sid)
        rom_records = _slice(rom, record_ptrs[sid], record_ptrs[sid] + count * 0x14)
        rom_years = _slice(rom, year_ptrs[sid], year_ptrs[sid] + count)
        if records != rom_records or years != rom_years:
            raise AssertionError(f"scenario {sid} checked-in annual table differs from ROM")
        if tuple(years) != tuple(sorted(years)):
            raise AssertionError(f"scenario {sid} annual year table is not sorted")
        table_rows.append(
            {
                "scenario_id": sid,
                "count": count,
                "record_ptr": record_ptrs[sid],
                "year_ptr": year_ptrs[sid],
                "record_sha256": hashlib.sha256(records).hexdigest(),
                "year_sha256": hashlib.sha256(years).hexdigest(),
            }
        )

    return {
        "ok": True,
        "rom_sha256": identity.sha256_hex,
        "function_bodies": body_rows,
        "annual_root_calls": ANNUAL_ROOT_CALLS,
        "month_root_calls": MONTH_ROOT_CALLS,
        "ruler_death_calls": RULER_DEATH_CALLS,
        "population_cap": population_cap,
        "annual_tables": table_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", help="the ROM; without it the places of gba_rom_integrity are searched")
    args = parser.parse_args()

    def check() -> str:
        result = audit_annual_rom(args.rom)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return (f"{len(result['function_bodies'])} function bodies, {len(result['annual_root_calls']) + len(result['month_root_calls']) + len(result['ruler_death_calls'])} calls, "
                f"{len(result['annual_tables'])} appearance tables of the CSV data")

    return gba_local_files.whole("gba_annual_event_rom_audit", "the January root 0x08069AF4 and the six appearance tables of the ROM", check)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_annual_event_rom_audit", main))
