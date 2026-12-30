"""Source-only audit for the emulator differential of GBA ``0x0800FF0C``.

The checked-in rows are the compact, non-ROM part of two byte-identical
BizHawk runs from one savestate.  Raw WRAM dumps, savestates and the ROM are
deliberately not included.  Each row records one planner call, its exact ROM
RNG stream, seed transition and the current force's ``+0x08/+0x09`` bytes.
"""

from __future__ import annotations

import gba_local_files
import gba_local_files  # the folder of the checks on the path
import game_folder  # and that of the game
import run_game

run_game._install_package_shell()
from rotk_game.data.rom_rng import RomRng


EMULATOR_TRACE_SHA256 = "21f48aefb146b417f638bddc3c5761836f53e16de2da476012217f1147e59b3d"
PLANNER_CALLERS = (0x0801A2AE, 0x0801A06E)

# planner, force, caller, seed before, seed after, ((limit, result), ...),
# current-force +08/+09 before, current-force +08/+09 after
EMULATOR_MONTHLY_TARGET_PLANNER_ROWS = (
    (1, 9, 0x0801A2AE, 0x397E45BD, 0xBA346303, ((3, 2), (3, 2)), "FF03", "FF03"),
    (2, 9, 0x0801A06E, 0x718C7F44, 0xFC133162, ((3, 1), (100, 63)), "FF03", "FFFF"),
    (3, 10, 0x0801A2AE, 0x88C2EB4F, 0xF35A1FE5, ((3, 0), (100, 30)), "FF03", "FFFF"),
    (4, 10, 0x0801A06E, 0x79304174, 0xE36EB712, ((3, 0), (100, 54)), "FFFF", "FFFF"),
    (5, 11, 0x0801A2AE, 0x61EBCC55, 0x8E48075B, ((3, 1), (100, 56)), "FF03", "FFFF"),
    (6, 11, 0x0801A06E, 0xFF4F08C2, 0xA54F6210, ((3, 1), (100, 51)), "FFFF", "FFFF"),
    (7, 17, 0x0801A2AE, 0xFE7BFF0F, 0x91A4B9A5, ((3, 2), (100, 16)), "FF03", "FFFF"),
    (8, 17, 0x0801A06E, 0x1DE0C9FF, 0x5FF05615, ((3, 0), (100, 60)), "FFFF", "FFFF"),
    (9, 8, 0x0801A2AE, 0xC30B33DF, 0x61C682F5, ((3, 1), (100, 30)), "FF03", "FFFF"),
    (10, 8, 0x0801A06E, 0x7C491BAD, 0x65F88273, ((3, 0), (100, 4)), "FFFF", "FFFF"),
    (11, 7, 0x0801A2AE, 0xF3F00DBF, 0xBA749FD5, ((3, 0), (100, 64)), "FF03", "FFFF"),
    (12, 7, 0x0801A06E, 0xC0DF9124, 0x8DA64642, ((3, 1), (100, 94)), "FFFF", "FFFF"),
    (13, 16, 0x0801A2AE, 0x801008C0, 0x09332D3E, ((3, 0), (100, 55)), "FF03", "FFFF"),
    (14, 16, 0x0801A06E, 0xEC2E5F31, 0xF7269B97, ((3, 2), (3, 1)), "FFFF", "FFFF"),
    (15, 13, 0x0801A2AE, 0x3A6476A1, 0x23C743B4, ((3, 1), (3, 0), (100, 59)), "FF04", "FFFF"),
    (16, 13, 0x0801A06E, 0xFC2B554C, 0xE509CAAA, ((3, 2), (3, 2)), "FFFF", "FFFF"),
    (17, 13, 0x0801A2AE, 0xD929D2C8, 0xD4090F47, ((3, 0), (3, 0), (100, 13)), "FFFF", "FFFF"),
    (18, 13, 0x0801A06E, 0xA6A640D3, 0x1C919B09, ((3, 0), (3, 2)), "FFFF", "FFFF"),
    (19, 9, 0x0801A2AE, 0x1968217D, 0xCED104C3, ((3, 1), (100, 77)), "FFFF", "FFFF"),
    (20, 9, 0x0801A06E, 0x492963ED, 0x91ECA4B3, ((3, 2), (3, 1)), "FFFF", "FFFF"),
    (21, 2, 0x0801A2AE, 0x04CD27D2, 0x8CD9BFA0, ((3, 2), (100, 89)), "FFFF", "FFFF"),
    (22, 2, 0x0801A06E, 0x242F011B, 0x1AE3C891, ((3, 0), (100, 83)), "FFFF", "FFFF"),
    (23, 17, 0x0801A2AE, 0x451F1D18, 0x7E4F7556, ((3, 2), (100, 35)), "FFFF", "FFFF"),
    (24, 17, 0x0801A06E, 0x05DDD65C, 0x0D045A3A, ((3, 0), (100, 32)), "FFFF", "FFFF"),
    (25, 15, 0x0801A2AE, 0x92FE25F2, 0x68113AC0, ((3, 1), (3, 1)), "FFFF", "FFFF"),
    (26, 15, 0x0801A06E, 0x46CFC8BB, 0xD2A56816, ((3, 2), (3, 0), (100, 57)), "FFFF", "FFFF"),
    (27, 0, 0x0801A2AE, 0xE4909725, 0xAB3BD0FA, ((100, 67),), "FFFF", "FFFF"),
)


def audit_monthly_target_planner_emulator_trace() -> None:
    assert EMULATOR_TRACE_SHA256 == EMULATOR_TRACE_SHA256.lower()
    assert tuple(row[0] for row in EMULATOR_MONTHLY_TARGET_PLANNER_ROWS) == tuple(range(1, 28))
    assert all(row[2] in PLANNER_CALLERS for row in EMULATOR_MONTHLY_TARGET_PLANNER_ROWS)
    assert sum(len(row[5]) for row in EMULATOR_MONTHLY_TARGET_PLANNER_ROWS) == 56

    cleared_rows = []
    for planner, force_id, caller, seed_before, seed_after, calls, slot_before, slot_after in EMULATOR_MONTHLY_TARGET_PLANNER_ROWS:
        assert 0 <= force_id <= 20, (planner, force_id)
        assert caller in PLANNER_CALLERS, (planner, caller)
        rng = RomRng(seed_before)
        actual = tuple((limit, rng.rand(limit)) for limit, _result in calls)
        assert actual == tuple(calls), (planner, actual, calls)
        assert rng.get_seed32() == seed_after, (planner, rng.get_seed32(), seed_after)
        assert len(slot_before) == 4 and len(slot_after) == 4
        if slot_before != slot_after:
            cleared_rows.append(planner)
            assert slot_before[:2] == "FF" and slot_after == "FFFF"

    assert tuple(cleared_rows) == (2, 3, 5, 7, 9, 11, 13, 15)

    zero_rng = RomRng(0x397E45BD)
    assert zero_rng.rand(0) == 0
    assert zero_rng.get_seed32() == 0x397E45BD


def main() -> int:
    def check() -> str:
        audit_monthly_target_planner_emulator_trace()
        return f"{len(EMULATOR_MONTHLY_TARGET_PLANNER_ROWS)} recorded calls of 0x0800FF0C"

    return gba_local_files.whole("gba_monthly_target_planner_trace_audit", "the recorded calls of 0x0800FF0C", check)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_monthly_target_planner_trace_audit", main))
