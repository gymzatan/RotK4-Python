"""Audit war launch materialization across every scenario war target."""

from __future__ import annotations

import os
import zlib
from pathlib import Path

import game_data_ready  # the folder of the game on the path, and its data there
import assets
import audit_result
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(assets.default_asset_dir())

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data.localization import set_language  # noqa: E402
from rotk_game.data import battle_opening, battle_records, battle_scene  # noqa: E402
from rotk_game.data.battle_terrain import GBA_BATTLE_BLOCKED_TERRAIN_CODES, gba_battle_low_code_at  # noqa: E402
from rotk_game.data.rom_rng import rng  # noqa: E402
from rotk_game.data import scenario_data as scenario_data_module  # noqa: E402
from rotk_game.game.war_command import launch_08093388  # noqa: E402
from rotk_game.game.commands import (  # noqa: E402
    _gba_city_blocked_080aa790,
    _gba_set_city_field,
    gba_war_packet_build_080971f4,
)
from battle_gameplay_audit import _memory_changes, _raw_memory  # noqa: E402

SEED = 0x13579BDF

# Scenario, force, city, target: the CRC-32 of what 0x0804AA38 of the ROM changed in memory when it opened this battle
# (battle_gameplay_audit._memory_changes; units, cells, rings, weather, ground and the seed 0x020111BC are in it).
ROM_OPENINGS = {
    (0, 0, 31, 16): 0x2754A036, (0, 0, 31, 17): 0x57CCB419, (0, 0, 32, 16): 0x406009C2, (0, 0, 32, 33): 0x2BE51F23, (0, 1, 21, 10): 0xDA1EB7CA,
    (0, 1, 21, 12): 0x9709F350, (0, 2, 4, 1): 0xD838C28F, (0, 2, 4, 5): 0xE6BA7B03, (0, 2, 4, 7): 0x1D9A8FA3, (0, 3, 10, 6): 0x8AA6A2D6,
    (0, 3, 10, 21): 0xAF722BB2, (0, 3, 12, 21): 0xC221B3DD, (0, 4, 34, 33): 0x13EB854C, (0, 5, 25, 28): 0x6D462DF7, (0, 5, 26, 28): 0xF2A51D6F,
    (0, 6, 9, 6): 0x3B11B0F6, (0, 6, 9, 8): 0x898CDCF8, (0, 6, 9, 17): 0x2F78F6E9, (0, 6, 9, 19): 0x90876583, (0, 7, 5, 4): 0xB18F2632,
    (0, 7, 5, 6): 0xA56AE1C1, (0, 7, 5, 7): 0x4715EDC8, (0, 7, 5, 8): 0xE62E15A3, (0, 8, 28, 25): 0x96C3BA7C, (0, 8, 28, 26): 0xA5C10F50,
    (0, 9, 6, 5): 0xE25B34F3, (0, 9, 6, 8): 0xFDD7ACBE, (0, 9, 6, 9): 0x0D22BF36, (0, 9, 6, 10): 0x34928822, (0, 10, 8, 5): 0x1EE1F2A1,
    (0, 10, 8, 6): 0xE01DE50B, (0, 10, 8, 9): 0x8AF6D7EA, (0, 10, 8, 17): 0x73B31BBA, (0, 10, 8, 19): 0x808BF37F, (0, 12, 1, 4): 0x03B1FEF5,
    (0, 13, 33, 32): 0xD3150352, (0, 13, 33, 34): 0x19BEE52E, (0, 15, 19, 8): 0xA93A26F6, (0, 15, 19, 9): 0xCBC0AD22, (0, 15, 19, 17): 0x6DE387A7,
    (0, 16, 7, 4): 0x360544CC, (0, 16, 7, 5): 0x7E227156, (0, 16, 7, 16): 0x89A82402, (0, 17, 16, 7): 0x5D48FA1C, (0, 17, 16, 31): 0x41C181B4,
    (0, 17, 16, 32): 0x71EEC313, (0, 17, 17, 8): 0x70FADE0B, (0, 17, 17, 9): 0x40A8DE96, (0, 17, 17, 19): 0x4B676A01, (0, 17, 17, 31): 0x9C9D6B8E,
    (1, 0, 31, 16): 0xB17864BC, (1, 0, 31, 17): 0xAB889D5F, (1, 0, 31, 35): 0xC2A26C29, (1, 0, 32, 16): 0x2A88AE40, (1, 0, 32, 33): 0xC9925383,
    (1, 0, 32, 35): 0xFDDF61B9, (1, 1, 21, 10): 0xDBB7DC56, (1, 1, 21, 12): 0x769171FD, (1, 2, 4, 1): 0x667DDF7E, (1, 2, 4, 7): 0xD8362355,
    (1, 2, 5, 7): 0x1EB6B8D6, (1, 2, 5, 8): 0xCEBA22C5, (1, 2, 6, 8): 0xCF021008, (1, 2, 6, 10): 0x4AE92209, (1, 3, 12, 11): 0x462A668A,
    (1, 3, 12, 21): 0x035452D8, (1, 3, 12, 37): 0x308F450E, (1, 4, 34, 33): 0xA0463012, (1, 5, 25, 35): 0x97666DF6, (1, 6, 10, 6): 0x996A30D3,
    (1, 6, 10, 21): 0x3101129E, (1, 6, 11, 12): 0x9FDE08C9, (1, 7, 16, 7): 0x935880EC, (1, 7, 16, 31): 0xF06624C4, (1, 7, 16, 32): 0x3D39BC37,
    (1, 7, 17, 8): 0x5198B101, (1, 7, 17, 31): 0x02733C32, (1, 8, 35, 25): 0xF9916A5F, (1, 8, 35, 31): 0xA92EF449, (1, 8, 35, 32): 0x6235A925,
    (1, 9, 8, 5): 0xFF1E5337, (1, 9, 8, 6): 0xEEA692E8, (1, 9, 8, 17): 0x9DECCB86, (1, 10, 37, 12): 0x8C3185D5, (1, 10, 37, 39): 0x9C49F2D1,
    (1, 11, 39, 37): 0x715DAF90, (1, 12, 1, 4): 0x5DBCE595, (1, 13, 33, 32): 0xF0870B94, (1, 13, 33, 34): 0xC7FB5F57, (1, 15, 7, 4): 0x7AE2AF94,
    (1, 15, 7, 5): 0x2CE8080B, (1, 15, 7, 16): 0x7EE941C6, (2, 0, 8, 5): 0x12EFE46D, (2, 0, 8, 6): 0xA86FFF21, (2, 0, 9, 6): 0x1FB1C3E4,
    (2, 0, 10, 6): 0xF629C014, (2, 0, 12, 37): 0x005E7A59, (2, 0, 16, 7): 0x319E0C6E, (2, 0, 16, 32): 0x5BD11612, (2, 0, 18, 6): 0x270CE304,
    (2, 1, 22, 23): 0xEA8B26C5, (2, 2, 32, 16): 0x8CF047B8, (2, 2, 35, 25): 0x66EB4F3A, (2, 2, 36, 25): 0xEA8D1077, (2, 2, 36, 26): 0xE1DA368E,
    (2, 3, 5, 8): 0xF5C30AA1, (2, 3, 6, 8): 0xC459D3B1, (2, 3, 6, 9): 0x1270FCA5, (2, 3, 6, 10): 0xA03AAFB7, (2, 3, 6, 18): 0x75F4B638,
    (2, 3, 7, 16): 0x40251EEB, (2, 4, 39, 37): 0x02DCC04A, (2, 4, 41, 26): 0x9E48C326, (2, 4, 41, 27): 0x7A4A427D, (2, 6, 37, 12): 0xA344EDAB,
    (2, 6, 37, 39): 0x355EE55A, (2, 7, 23, 22): 0xED6D72AD, (2, 7, 25, 35): 0xCDB00D39, (2, 7, 25, 36): 0x594F47E5, (2, 7, 26, 36): 0xBACE3966,
    (2, 7, 26, 41): 0x061F644E, (2, 7, 27, 41): 0x52BB191D, (3, 0, 12, 37): 0x51BE2DBA, (3, 0, 23, 25): 0x93787D9A, (3, 0, 26, 25): 0x9D0C454B,
    (3, 0, 26, 27): 0xF70F80CA, (3, 0, 26, 28): 0xFFA0539A, (3, 0, 26, 36): 0x8F25D41C, (3, 0, 26, 41): 0x897CA275, (3, 1, 25, 23): 0xD419B41F,
    (3, 1, 25, 26): 0xD2486358, (3, 1, 25, 28): 0x5DD4ADA7, (3, 1, 25, 35): 0xD1AA2F32, (3, 1, 25, 36): 0x5C4C4EF8, (3, 2, 35, 25): 0x36ED4B73,
    (3, 2, 36, 25): 0x1E597032, (3, 2, 36, 26): 0x9E5A5243, (3, 2, 36, 28): 0x84EB6A72, (3, 3, 28, 25): 0x7899FA87, (3, 3, 28, 26): 0x9E91F84F,
    (3, 3, 28, 27): 0x891A1F53, (3, 3, 28, 29): 0x0C9A0929, (3, 3, 28, 30): 0x757FAFF7, (3, 3, 28, 36): 0xE98FA83A, (3, 4, 39, 37): 0x9DE1C6C6,
    (3, 4, 41, 26): 0x3E63A0DB, (3, 4, 41, 27): 0x59A8CA9E, (3, 6, 37, 12): 0x4830F3A3, (3, 6, 37, 39): 0x927A5664, (3, 7, 27, 26): 0x72447161,
    (3, 7, 27, 28): 0x755B22AD, (3, 7, 27, 30): 0x350A5323, (3, 7, 27, 41): 0x96DB3BE4, (3, 8, 29, 28): 0xAA9860A8, (3, 8, 29, 30): 0x0B007B19,
    (3, 9, 30, 27): 0x0F8E1A3F, (3, 9, 30, 28): 0x5209C7DE, (3, 9, 30, 29): 0xB117D490, (4, 0, 12, 37): 0x0756CD94, (4, 0, 12, 38): 0x62EAFA77,
    (4, 0, 14, 38): 0x4CD6B8AE, (4, 0, 16, 31): 0xDF95ACB9, (4, 0, 16, 32): 0x0FD9FC42, (4, 0, 17, 31): 0xE17C9A51, (4, 0, 20, 31): 0x8D62FB37,
    (4, 0, 23, 25): 0xFACF27A8, (4, 0, 23, 26): 0xA39BE833, (4, 0, 24, 37): 0x1D6BACA7, (4, 0, 24, 41): 0x0277B4E2, (4, 1, 37, 12): 0x1F74E13F,
    (4, 1, 37, 24): 0xD367B1B5, (4, 1, 38, 12): 0x03BFF448, (4, 1, 38, 14): 0x67828A99, (4, 1, 41, 24): 0x07A4E3D2, (4, 1, 41, 26): 0x41B93539,
    (4, 1, 41, 27): 0xFFF8D0D7, (4, 2, 25, 23): 0x7BD429D6, (4, 2, 26, 23): 0x4E013D03, (4, 2, 26, 41): 0xD53908DB, (4, 2, 27, 41): 0xAC8F89BE,
    (4, 2, 31, 16): 0x17D26E01, (4, 2, 31, 17): 0x28B30023, (4, 2, 31, 20): 0xD808711A, (4, 2, 32, 16): 0xFDC13B70, (5, 0, 12, 37): 0x88666CC1,
    (5, 0, 12, 38): 0x8E46F17D, (5, 0, 14, 38): 0x79CA2880, (5, 0, 16, 31): 0x8D4C66AC, (5, 0, 16, 32): 0x1CBCC4D8, (5, 0, 17, 31): 0xA7D45FC8,
    (5, 0, 20, 31): 0xBF4D1B14, (5, 0, 23, 25): 0x836F0975, (5, 0, 23, 26): 0x16D08FE9, (5, 0, 24, 37): 0xA6E6EF93, (5, 0, 24, 41): 0x11D679F4,
    (5, 1, 37, 12): 0x761DEBF4, (5, 1, 37, 24): 0x8ECEBE6C, (5, 1, 38, 12): 0x5DAD4EC3, (5, 1, 38, 14): 0x1D29D369, (5, 1, 41, 24): 0xB3F48A6C,
    (5, 1, 41, 26): 0x81BB90F1, (5, 1, 41, 27): 0x9250EC4F, (5, 2, 25, 23): 0x6A369ADF, (5, 2, 26, 23): 0xBB579506, (5, 2, 26, 41): 0x9F1D5F47,
    (5, 2, 27, 41): 0x93A8549B, (5, 2, 31, 16): 0x4F04BD0F, (5, 2, 31, 17): 0x2813765A, (5, 2, 31, 20): 0x40E2E71E, (5, 2, 32, 16): 0x72D893CD,
}


def _officers_with_troops(state, city_id: int) -> list:
    """The officers of a city that has soldiers (+0x16), by number."""
    city = state.get_city(city_id)
    return [state.get_officer(number) for number in sorted(city.stationed_officers)] if city.draft_pool else []


def _unit_kind(officer, city, troops_100: int) -> int:
    """0 foot, 1 horse, 2 to 4 the crossbows: the kinds for which the city has the arms take turns by the number of the officer."""
    kinds = [0] + [kind for kind, stock in enumerate((city.horses, city.crossbows, city.strong_crossbows, city.auto_crossbows), 1) if stock >= troops_100]
    return kinds[officer.id % len(kinds)]


def _launch(state, source_id: int, target_id: int, officers: list, troops_100: int, *, food: int = 0, relief: bool = False, arms: bool = False):
    """0x08093388 with one unit for each officer; the packet 0x020220E8 is what 0x080971F4 builds with the rows the editor fills in."""
    source = state.get_city(source_id)
    rng._state = state
    packet = bytearray(gba_war_packet_build_080971f4(state, source_id, 3, 10, 5, int(relief)))
    for row, officer in enumerate(officers):
        kind = _unit_kind(officer, source, troops_100) if arms else 0
        packet[4 + row * 6:6 + row * 6] = officer.id.to_bytes(2, "little")
        packet[0x22 + row] = kind
        packet[0x28 + row * 2:0x2A + row * 2] = troops_100.to_bytes(2, "little")
        for at in {0x32, 0x32 + kind * 2}:  # the men and the arms left in the city
            packet[at:at + 2] = (int.from_bytes(packet[at:at + 2], "little") - troops_100).to_bytes(2, "little")
    state.gba_war_packet_020220e8_raw = bytes(packet)
    launch_08093388(state, source_id, target_id, bytes(packet), officers[0].id, 0, food, 0, 0, int(relief))
    if state.battle is not None:
        raise AssertionError(f"{source_id}->{target_id}: the battle is open before 0x0804AA38")


def _open_battle(state) -> str:
    """0x0804AA38 opens the battle; the bytes it changes, as _memory_changes writes them."""
    battle_scene.open_battle(state)
    before = _raw_memory(state)
    battle_opening.enter_0804aa38(state)
    return _memory_changes(before, _raw_memory(state))


def _assert_battle_units_on_valid_deploy_cells(name: str, state) -> None:
    """Every unit that found a place stands alone on a cell of the map which is not blocked (0x0804787C, 0x08047AF4)."""
    placed = {unit: battle_records.cell_0805a780(state, unit) for mode in range(6) for unit in battle_records.units_08040834(state, mode, False)}
    cells = list(placed.values())
    if len(set(cells)) != len(cells):
        raise AssertionError(f"{name}: two units on one cell {cells}")
    for x, y in cells:
        if not (0 <= x < 20 and 0 <= y < 11) or gba_battle_low_code_at(state.battle.terrain_low_layer, x, y) in GBA_BATTLE_BLOCKED_TERRAIN_CODES:
            raise AssertionError(f"{name}: a unit stands on ({x},{y})")
    if {battle_records.side_0805bd18(state, unit) for unit in placed} != {0, 1}:
        raise AssertionError(f"{name}: one side has nobody on the map {cells}")


def build_scenario(scenario_id: int):
    """A new game with the message speed 0x02013504 at 0: the runs of the ROM were recorded with it, and the wait 0x0807F768 draws with the speed."""
    state = scenario_data_module.build_scenario(scenario_id)
    state.write(0x02013504, b"\0")
    return state


def _attacks(scenario_id: int):
    """Every attack of the first month: force, city with an officer who leads men, target."""
    base = build_scenario(scenario_id)
    for force in base.forces:
        if not force.is_alive:
            continue
        for city_id in force.cities:
            source = base.get_city(city_id)
            if source.force_id != force.id or not _officers_with_troops(base, city_id):
                continue
            for target_id in source.connected_cities:
                if base.get_city(target_id).force_id not in (-1, force.id):
                    yield force.id, city_id, target_id


def _state(scenario_id: int):
    state = build_scenario(scenario_id)
    state.gba_rng_seed_word_020111bc = SEED
    return state


def audit_relief_joins_the_saved_battle() -> None:
    """0x080932F0: the relief joins the battle that went on into the next month, and no battle begins at once."""
    state = _state(2)
    for city_id, stock in ((26, 260), (27, 80)):
        _gba_set_city_field(state, city_id, 0x16, stock)
    _launch(state, 26, 41, _officers_with_troops(state, 26)[:4], 60, food=1000)
    _gba_set_city_field(state, 41, 0x16, 300)
    battle_scene.battle_0807f1a4(state, 0x5000)
    if _gba_city_blocked_080aa790(state, 41) == 0:
        raise AssertionError("the battle for city 41 is decided in its first month")
    before = state.read(0x0201A9A4 + 41 * 0x64, 0x64)
    state.gba_strategic_com_current_force_byte_0201069c = 7
    helper = _officers_with_troops(state, 27)[0]
    _launch(state, 27, 41, [helper], 10, food=500, relief=True)
    after = state.read(0x0201A9A4 + 41 * 0x64, 0x64)
    changed = {at: (before[at], after[at]) for at in range(0x64) if before[at] != after[at]}
    food = [int.from_bytes(row[0x30:0x32], "little") for row in (before, after)]
    record = bytes(helper.gba_runtime_b_raw_record)
    if record[0x1A] & 7 != 0 or record[0x1B] & 7 != 4 or food[1] - food[0] != 500:
        raise AssertionError(f"relief: saved row {changed}, unit {record.hex(' ')}, food {food}")


def audit_war_launch_matrix() -> int:
    set_language("chs")
    checked = 0
    for scenario_id in range(6):
        for force_id, source_id, target_id in _attacks(scenario_id):
            state = _state(scenario_id)
            _launch(state, source_id, target_id, _officers_with_troops(state, source_id)[:1], 1, arms=True)
            changes = _open_battle(state)
            name = f"scenario={scenario_id} force={force_id} {source_id}->{target_id}"
            _assert_battle_units_on_valid_deploy_cells(name, state)
            if zlib.crc32(changes.encode()) != ROM_OPENINGS[scenario_id, force_id, source_id, target_id]:
                raise AssertionError(f"{name}: 0x0804AA38 of the ROM opens this battle otherwise; here {changes}")
            checked += 1
    if checked != len(ROM_OPENINGS):
        raise AssertionError(f"{checked} attacks for {len(ROM_OPENINGS)} openings of the ROM")
    return checked


def main() -> int:
    return audit_result.parts("war_launch_matrix_audit", (
        ("war_launch_matrix", lambda: print(f"wars launched: {audit_war_launch_matrix()}")), ("relief_joins_the_saved_battle", audit_relief_joins_the_saved_battle)))


if __name__ == "__main__":
    raise SystemExit(main())
