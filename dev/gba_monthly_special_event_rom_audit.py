"""ROM-backed audit for the GBA monthly fixed tail ``0x0807EFDC``.

The ROM is a local read-only fixture.  This audit hashes the reconstructed
control-flow bodies and checks their direct calls and profile-key tables; it
does not export any ROM data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import gba_local_files
import gba_rom_integrity


ROM_BASE = 0x08000000

FUNCTION_BODIES: tuple[tuple[str, int, int, str], ...] = (
    ("profile_in_city_0807b46c", 0x0807B46C, 0x0807B538, "7e1aae8027b73054015925bcd3b243ab55631cb55cff8db5c73a5e63c33579da"),
    ("xu_shu_cast_gate_0807b538", 0x0807B538, 0x0807B618, "05cecc8706d8477ac3ca22dbd62b12d9e0eaf84cc2706d5004a12f8ef0a27a10"),
    ("xu_shu_predicate_0807b618", 0x0807B618, 0x0807B74C, "45e28b7075524f447bdcb82f432031e2d22ac38cab69613796f9e2e211f1a4f4"),
    ("xu_shu_apply_0807b774", 0x0807B774, 0x0807B7BC, "e4c2e4717e97955726409a8b2cb7bbf870c37d493279b7da111d4fe33883ea4f"),
    ("xu_shu_december_0807b7bc", 0x0807B7BC, 0x0807B984, "3b00bf0979cb425eed0bd8576be7ad6a3db955561933eb96a295341a90864df6"),
    ("zhuge_recruit_apply_0807c380", 0x0807C380, 0x0807C3F8, "535c911a9b57705faffbf346979f374510f495d6fead73f6152ce55810a27cd7"),
    ("three_visits_predicate_0807c3f8", 0x0807C3F8, 0x0807C5A0, "0b6c8dc43093cb3ce00c457e1f829fc9800437f780b7757149c201d5710dd98b"),
    ("three_visits_january_0807c5a0", 0x0807C5A0, 0x0807C6AC, "d9c5be82d439ce0faa469761d35532a5f143a9beb97092292ef3df54ca9e2922"),
    ("three_visits_february_0807c6ac", 0x0807C6AC, 0x0807C7AC, "6895ae48c6de6074cb876e7453ef2915078df7d34efeea48c6a5bb61ce4d04e2"),
    ("three_visits_march_0807c7ac", 0x0807C7AC, 0x0807C8A0, "b6e65590ef422b7463388d3671951bada8245709fcfd93180194c7f06c57764b"),
    ("diao_chan_apply_0807d34c", 0x0807D34C, 0x0807D4D8, "5ada97b2e113a7778d2e5422ab976727f31f74e1a8281ae683e9e72b4396cff8"),
    ("diao_chan_predicate_0807d4d8", 0x0807D4D8, 0x0807D574, "97d9f4f713bec177a36f002874b6a53e00842228d687180118e3a35a1c0e320a"),
    ("diao_chan_january_0807d574", 0x0807D574, 0x0807D620, "5b74f4f9174c930c51a40ed1943e2ae1159b6ec2a4f41a218c73ede583721408"),
    ("diao_chan_march_0807d620", 0x0807D620, 0x0807D6A4, "b020140dab777bfb9082268d053e9bc83e8e5a3fb79e5cb5e460ed79cbb3ec65"),
    ("diao_chan_april_0807d6a4", 0x0807D6A4, 0x0807D71C, "44fefcd5c4f99550481e67edff50834bc048ebabf3a395933dc9ec32730d4faf"),
    ("emperor_choice_0807d71c", 0x0807D71C, 0x0807D824, "481789192f24f74bc8343ad009784219e15904b4088ede14777d754472cdf356"),
    ("emperor_accept_0807d9c4", 0x0807D9C4, 0x0807DBB4, "1077115233d5eb3b3c76501734b612554a8bf7254d7e917d419dab8e0c103c1f"),
    ("emperor_decline_0807dbb4", 0x0807DBB4, 0x0807DC0C, "a43314f65a694db34100fff4433acca5b650dee7749194c5308db88cea66daa0"),
    ("emperor_dispatch_0807dc0c", 0x0807DC0C, 0x0807DC68, "b169d22d3889480d304fa8400e3de3529ec598be73ba7204e0a33af06d0b3234"),
    ("xu_shu_three_visits_root_0807dc68", 0x0807DC68, 0x0807DCF8, "41a0c3241d08018854e9b02c1ee18e71c2676e618619eace99cce820b7a9c783"),
    ("diao_chan_root_0807dcf8", 0x0807DCF8, 0x0807DDE4, "02b8ee8d6c4b152df3328563c48866e70fc9d5712d828955bd6824c3ce4c9f9c"),
    ("emperor_predicate_0807dde4", 0x0807DDE4, 0x0807DE8C, "e332641975d2edf4d061b85fe260c5de59c13b746f3926486b2c044410398eca"),
    ("emperor_scan_0807de8c", 0x0807DE8C, 0x0807DF68, "d3d4a58b8771ccee3c2d08d9cdd2ef8b88ab3322315c152b3f5a9d76a164a458"),
    ("anti_dong_apply_0807e8c8", 0x0807E8C8, 0x0807EA6C, "1940e61cdcdfcf720b00a58af136a0e6fad9bf01ff7c645c3d5ac93d644ac7be"),
    ("anti_dong_required_cast_0807ea6c", 0x0807EA6C, 0x0807EB0C, "d2228dd5419616e2f388fcd9d0af0353d0eb8d68a3fffee86e23840c238b9364"),
    ("anti_dong_dong_gate_0807eb0c", 0x0807EB0C, 0x0807EB70, "515a3c9faaa8dc915324eaca03e3a9b4ebbdbd75e4a6e6cb381dbba3343b1df3"),
    ("anti_dong_cao_gate_0807eb70", 0x0807EB70, 0x0807EC20, "b398531015c7231e01cf2b88d42436ae3a71da6a7d63ba1b3928dd6dd73003ba"),
    ("anti_dong_predicate_0807ec20", 0x0807EC20, 0x0807EF60, "10c3608404bb89f98bd30ede4c5579dea4ef695167a93e44ed60d4ec6afffa54"),
    ("anti_dong_date_root_0807ef60", 0x0807EF60, 0x0807EFDC, "d1537e31cab904e5b52527ad700fbb4b7f44a3c3499948d7e48d0b92aeca8e51"),
    ("monthly_fixed_tail_0807efdc", 0x0807EFDC, 0x0807EFFC, "7415e2e8fd4da620270a1b512711424ddaa232dd08905b70076c2b9bbe9df733"),
    ("unused_setter_08006cf4", 0x08006CF4, 0x08006D10, "430c052e88e8585971e05c731d46e843079ddb82719112a42db3aceefdf502ab"),
)

DIRECT_CALLS: tuple[tuple[int, int], ...] = (
    (0x08062F62, 0x0807EFDC),
    (0x0807EFE0, 0x0807DC68),
    (0x0807EFE4, 0x0807DCF8),
    (0x0807EFE8, 0x0807DE8C),
    (0x0807EFEC, 0x0807EF60),
    (0x0807EFF2, 0x0806E2F0),
    (0x0807DC7C, 0x0807B7BC),
    (0x0807DC90, 0x0807C5A0),
    (0x0807DCA4, 0x0807C6AC),
    (0x0807DCB8, 0x0807C7AC),
    (0x0807DD0C, 0x0807D574),
    (0x0807DD20, 0x0807D620),
    (0x0807DD34, 0x0807D6A4),
    (0x0807EF74, 0x0807EC20),
    (0x0807EF96, 0x0807DF68),
    (0x0807EF9A, 0x0807E174),
    (0x0807EFA6, 0x0807E5E8),
    (0x0807EFB4, 0x0807E694),
    (0x0807EFBE, 0x0807E714),
    (0x0807EFC8, 0x0807E8C8),
    (0x0807B78C, 0x08009E44),
    (0x0807B798, 0x08009EE4),
    (0x0807B7A4, 0x080070D4),
    (0x0807B7B0, 0x08007070),
    (0x0807DC46, 0x0807D9C4),
    (0x0807DC5C, 0x0807DBB4),
    (0x0807DBEE, 0x08006CF4),
    (0x0807DBFA, 0x0805FA44),
)

CHOICE_CALLS: tuple[tuple[int, int], ...] = (
    (0x0807B18C, 0x080B00D8),
    (0x0807B750, 0x0807ADD0),
    (0x0807BACC, 0x080B00D8),
    (0x0807BBA8, 0x080B00D8),
    (0x0807BDC0, 0x080B00D8),
    (0x0807C01C, 0x080B00D8),
    (0x0807CDC6, 0x080B00D8),
    (0x0807D7D8, 0x080B00D8),
)

HALFWORD_TABLES: tuple[tuple[str, int, tuple[int, ...]], ...] = (
    ("diao_chan_escape_081f7b24", 0x081F7B24, (0x0044, 0x00EB, 0xF8CD, 0xE107, 0x0029)),
    ("diao_chan_cast_081f7b2e", 0x081F7B2E, (0x0076, 0x00AA, 0x0002, 0xFDDA, 0x0044, 0x00EB, 0xF8CD, 0xE107, 0x0029, 0xF905)),
    ("anti_dong_candidates_081f7b42", 0x081F7B42, (0x0004, 0x001F, 0x0038, 0x0035, 0x0039, 0x0042, 0x001A, 0x003D, 0x0023, 0x0025)),
    ("anti_dong_participants_081f7b56", 0x081F7B56, (0x003B, 0x0004, 0x001F, 0x0038, 0x0035, 0x0039, 0x0042, 0x001A, 0x003D, 0x0023, 0x0025)),
    ("anti_dong_required_081f7b6c", 0x081F7B6C, (0x0076, 0x0002, 0x0007)),
    ("anti_dong_roots_081f7b72", 0x081F7B72, (0x0043, 0x003B, 0x0004)),
)


def _slice(rom: bytes, start_addr: int, end_addr: int) -> bytes:
    start = start_addr - ROM_BASE
    end = end_addr - ROM_BASE
    if start < 0 or end > len(rom) or end < start:
        raise ValueError(f"ROM range is invalid: 0x{start_addr:08X}..0x{end_addr:08X}")
    return rom[start:end]


def _u16(rom: bytes, addr: int) -> int:
    return int.from_bytes(_slice(rom, addr, addr + 2), "little")


def _sign_extend(value: int, bits: int) -> int:
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def _thumb_bl_target(rom: bytes, call_site: int) -> int:
    hi = _u16(rom, call_site)
    lo = _u16(rom, call_site + 2)
    if (hi & 0xF800) != 0xF000 or (lo & 0xF800) != 0xF800:
        raise AssertionError(f"0x{call_site:08X} is not a Thumb BL")
    encoded = ((hi & 0x07FF) << 12) | ((lo & 0x07FF) << 1)
    return (call_site + 4 + _sign_extend(encoded, 23))


def audit_monthly_special_rom(rom_path: str | Path | None = None) -> dict[str, Any]:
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

    for call_site, expected_target in DIRECT_CALLS + CHOICE_CALLS:
        actual_target = _thumb_bl_target(rom, call_site)
        if actual_target != expected_target:
            raise AssertionError(
                f"BL target mismatch at 0x{call_site:08X}: 0x{actual_target:08X}"
            )

    table_rows: list[dict[str, Any]] = []
    for name, addr, expected_values in HALFWORD_TABLES:
        values = tuple(_u16(rom, addr + index * 2) for index in range(len(expected_values)))
        if values != expected_values:
            raise AssertionError(f"{name} halfword table changed: {values!r}")
        table_rows.append({"name": name, "addr": addr, "values": values})

    noop_halfwords = tuple(_u16(rom, addr) for addr in range(0x08006CF4, 0x08006D10, 2))
    expected_noop_halfwords = (
        0xB580, 0xB081, 0x466F, 0x1C02, 0x1C08, 0x1C39, 0x800A,
        0x1CB9, 0x8008, 0xB001, 0xBC80, 0xBC01, 0x4700, 0x0000,
    )
    if noop_halfwords != expected_noop_halfwords:
        raise AssertionError("0x08006CF4 is no longer the exact argument-store no-op body")

    return {
        "ok": True,
        "rom_sha256": identity.sha256_hex,
        "function_bodies": body_rows,
        "direct_calls": DIRECT_CALLS,
        "choice_calls": CHOICE_CALLS,
        "halfword_tables": table_rows,
        "unused_setter_08006cf4_halfwords": noop_halfwords,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", help="the ROM; without it the places of gba_rom_integrity are searched")
    args = parser.parse_args()

    def check() -> str:
        result = audit_monthly_special_rom(args.rom)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return (f"{len(result['function_bodies'])} function bodies, {len(result['direct_calls']) + len(result['choice_calls'])} calls, {len(result['halfword_tables'])} tables")

    return gba_local_files.whole("gba_monthly_special_event_rom_audit", "the fixed tail of a month 0x0807EFDC in the ROM", check)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_monthly_special_event_rom_audit", main))
