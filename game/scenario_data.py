"""The start of the machine and the scenarios of the cartridge.

``power_on_0800020c`` gives the memory that the title finds, ``load_scenario_08086d6c`` copies the records of a scenario into it, and
``build_scenario`` gives the tools a memory of their own with the first month begun.
"""

from __future__ import annotations

from . import csv_game_data, expansion_data, profile_runtime, rom_tables
from .structures import EWRAM, OFFICER_COUNT, GameState

GBA_SCENARIO_HEADER_SIZE = 0xA4
GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK = 0x10
GBA_SCENARIO_RANDOM_SETUP_OFFICER_COUNT = 0x190
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_SIZE = 0x97
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_SIZE = 0x10
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_SIZE = 0x08
GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10 = bytes.fromhex(
    "ffff00000000000000ffff00000000000700ffff"
)
GBA_SCENARIO_HEADER_POINTERS_081F7F48 = 0x081F7F48
GBA_SCENARIO_CITY_POINTERS_080F9CC0 = 0x080F9CC0
GBA_SCENARIO_FORCE_POINTERS_081E5E2C = 0x081E5E2C
GBA_SCENARIO_OFFICER_POINTERS_081E1914 = 0x081E1914

SCENARIO_HEADER_YEARS: tuple[int, ...] = (189, 194, 201, 208, 221, 235)
SCENARIO_HEADER_MONTHS: tuple[int, ...] = (11, 10, 9, 8, 3, 1)

# The month after the one in the header; none of the six stands in December.
SCENARIO_DATES: tuple[tuple[int, int], ...] = tuple(
    (year, month + 1) for year, month in zip(SCENARIO_HEADER_YEARS, SCENARIO_HEADER_MONTHS, strict=True)
)

SCENARIOS: dict[int, dict[str, object]] = {
    sid: {"year": year, "month": month} for sid, (year, month) in enumerate(SCENARIO_DATES)
}

# ROM 0x081E1B2C, copied to work table 0x0200E278 as four 0x18-byte records.
GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C = bytes.fromhex(
    "93ec94d800000000d000ffff1a1b1e2728292affff000000"
    "e3b3000000000100bd00ffff0b0c0d0e0f2526ffff000000"
    "89478adb00000100bd00cf00000102030405ffffff000000"
    "8e52897a00000100bd00ffff191c1d1f2021222324000000"
)

# What the constructor 0x080B6350 leaves at 0x020220E8 (byte +3 and the last word are gaps and a pointer).
GBA_EMPTY_ARMY_PACKET_080B6350 = bytes((1, 0xFF, 3, 0)) + b"\xff" * 30 + bytes(30) + bytes((10, 5)) + bytes(6)
GBA_REGISTERED_EMPTY_PROFILE_0201BDD0 = bytes(0x14) + b"\xff" * 4 + bytes(0x0C)
GBA_REGISTERED_EMPTY_OFFICER_0201BDBC = bytes.fromhex("ffff0000000000006400ff00000000000000")  # behind it the number of the profile


def _rules():
    from ..game import commands
    return commands


# ---- the start of the machine --------------------------------------------------------------------------------------------
def _constructors_084c69f0(state: GameState) -> None:
    """The texts on the screen: ``0x080B3BAC`` for the one at ``0x0201CE48`` and ``0x080B5028`` for the one at ``0x0202207C``.

    Both run ``0x080B1C80``: the texts begin at the left of the first line and are drawn in the plain colour 0x100."""
    state.write(0x0201CE64, (0x084C687C).to_bytes(4, 'little'))
    state.gba_half_0201ce6c, state.gba_half_0201ce6e = 1, 0x100
    state.write(0x02022090, (2).to_bytes(2, 'little'))
    state.write(0x02022098, (0x084C688C).to_bytes(4, 'little'))


def _policy_struct_080605dc(state: GameState) -> None:
    """``0x0807F38E`` runs ``0x080605DC(0x0200FDE0, 0x020133F4, 0x08228D34, 0)``: how the net of the policies lies in the memory."""
    widths = [rom_tables.u16(0x08228D36 + 2 * layer) for layer in range(3)]
    places, end = [], 0x0200FE00  # the values of the three layers
    for width in widths:
        places.append(end)
        end += 2 * width
    weights = [0x08228D3C]  # and the weights between them
    weights.append(weights[0] + (widths[0] + 1) * widths[1] * 4)
    state.gba_policy_descriptor_020133f4 = 0x0200FE00
    state.write(0x0200FDE0, b''.join((
        *(width.to_bytes(2, 'little') for width in widths), bytes(2), *(place.to_bytes(4, 'little') for place in (*places, *weights)))))
    state.write(0x0200FE00, bytes(end - 0x0200FE00))


def power_on_0800020c() -> GameState:
    """The memory behind ``0x0800020C``, which leaves zero everywhere, and behind the constructors, which write what is no zero."""
    state = GameState()
    _constructors_084c69f0(state)
    # 0x0806DDAC: the size of the map on the screen and its corner
    state.gba_half_02010bce, state.gba_half_02010bd0 = 0x1E, 0x14
    state.gba_strategic_com_coord_x_020110fa = 0x18
    state.gba_half_0201059a = 0xFFFF  # 0x0807F248
    state.gba_work_object_0202261c_raw = bytes((1, 0, 0, 0, 0, 0, 0xFF, 0))  # 0x080C8B3C -> 0x080C7D78: page 1, no city
    state.gba_war_packet_020220e8_raw = GBA_EMPTY_ARMY_PACKET_080B6350
    state.gba_half_0200eb10 = state.gba_half_0200eb12 = 0xFFFF
    state.gba_byte_0201c222 = 0xFF  # 0x0808DC6C
    # 0x0807F292..0x0807F2C2
    state.gba_strategic_com_current_force_byte_0201069c = 0xFF
    state.gba_global_0201069e = 0xFFFF
    state.gba_strategic_com_current_city_byte_020101b8 = 0xFF
    # 0x0807F304: nobody is registered. The title reads them from the cartridge (cartridge_save.read_people_08075540).
    state.gba_custom_profile_table_raw = GBA_REGISTERED_EMPTY_PROFILE_0201BDD0 * profile_runtime.GBA_CUSTOM_PROFILE_COUNT
    # 0x08084404 fills them from the form of 0x0808458C, with the number of the last one in it
    state.write(0x0201BDBC, GBA_REGISTERED_EMPTY_OFFICER_0201BDBC + (0x1CE + 0x6B).to_bytes(2, 'little'))
    state.gba_work_0201bdd0_raw = GBA_REGISTERED_EMPTY_PROFILE_0201BDD0
    _policy_struct_080605dc(state)
    state.write(0x02013370, b'\xff' * 0x18)  # 0x0807F392 -> 0x08077464: the texts have no arguments
    return state


def title_global_08089ad8(state: GameState, template: bytes) -> None:
    """``0x08089AD8``: every title clears the choice of a new ruler ``0x0201C150``, lays the template ``0x08219238`` over ``0x02013500``
    and keeps only flag bit 1."""
    state.write(0x0201C160, b'\xff' * 13)
    state.write(0x0201C152, bytes(6))
    state.write(0x0201C16E, bytes(3))
    state.write(0x0201C178, bytes(15))
    state.write(0x0201C150, bytes(1))
    state.write(0x0201C187, b'\xff\0\0\0')
    state.write(0x0201C18C, b'\xff\xff')
    kept = state.runtime_flags_02013500 & 2
    state.gba_global_02013500_raw = template
    state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~2 | kept


# ---- a scenario ----------------------------------------------------------------------------------------------------------
def expansion_title(scenario_id: int) -> str:
    """The title of a scenario of the expansion, without its date, in Japanese like the six of the cartridge."""
    return expansion_data.data().message(expansion_data.TITLES + scenario_id - len(SCENARIOS), "ja")


def expansion_date(scenario_id: int) -> tuple[int, int]:
    """The first month of a scenario of the expansion, one month behind its header."""
    header = expansion_data.data().scenario(scenario_id).header
    year, month = int.from_bytes(header[:2], "little"), header[2]
    return (year, month + 1) if month < 12 else (year + 1, 1)


def _copy_scenario_08086d6c(state: GameState, scenario_id: int, expansion: bool) -> None:
    """The records of a scenario and its emperors: ``0x08086D6C..0x08086ED5``."""
    if scenario_id not in SCENARIOS and scenario_id not in expansion_data.NEW_SCENARIOS:
        raise ValueError(f"scenario_id must be one of {[*SCENARIOS, *expansion_data.NEW_SCENARIOS]}, got {scenario_id}")

    def records(pointers: int, size: int) -> bytes:
        if scenario_id not in SCENARIOS:
            new = expansion_data.data().scenario(scenario_id)
            return {GBA_SCENARIO_HEADER_POINTERS_081F7F48: new.header, GBA_SCENARIO_CITY_POINTERS_080F9CC0: new.cities,
                    GBA_SCENARIO_FORCE_POINTERS_081E5E2C: new.forces, GBA_SCENARIO_OFFICER_POINTERS_081E1914: new.officers}[pointers]
        return rom_tables.read(rom_tables.u32(pointers + 4 * scenario_id), size)

    # the template 0x08219238; the flags and the wait of the messages at +0x04 stay, +0x05 is the number of the scenario
    state.write(0x02013505, bytes((scenario_id + 1,)) + csv_game_data.read_global_runtime_template_02013500()[6:])
    state.expansion = expansion
    state.gba_scenario_header_raw = records(GBA_SCENARIO_HEADER_POINTERS_081F7F48, GBA_SCENARIO_HEADER_SIZE)
    state.gba_city_runtime_table_raw = records(GBA_SCENARIO_CITY_POINTERS_080F9CC0, len(state.gba_city_runtime_table_raw))
    state.gba_force_runtime_table_raw = records(GBA_SCENARIO_FORCE_POINTERS_081E5E2C, len(state.gba_force_runtime_table_raw))
    # his officers; the places behind them are empty in the first table and stay as they are in the second
    count = state.halves[0x02013462 - EWRAM >> 1]
    state.gba_officer_runtime_a_table_raw = (
        records(GBA_SCENARIO_OFFICER_POINTERS_081E1914, count * 0x14)
        + GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10 * (OFFICER_COUNT - count))
    state.gba_strategic_com_current_force_byte_0201069c = 0xFF
    state.gba_global_0201069e = 0xFFFF
    for officer in range(1, count + 1):
        _rules()._gba_fresh_unit_record_08008b34(state, officer)  # 0x08086E94
    _rules().gba_crown_emperors_08086c8c(state)


def load_scenario_08086d6c(state: GameState, scenario_id: int, expansion: bool = False) -> None:
    """``0x08086D6C``: a scenario is copied into the memory; what it does not write stays what it was."""
    _copy_scenario_08086d6c(state, scenario_id, expansion)
    _rules()._gba_rebuild_force_summary_08061b4c(state)  # 0x08086ED6
    _rules().gba_selector_refresh_080c1648(state)


def apply_gba_scenario_random_setup_0808937c(state: GameState) -> None:
    """``0x0808937C``: the three tables behind the profiles in their order; the invented game (flag bit ``0x10``) shuffles them.

    It also moves the officers without a master, rolls the characters and deals out the relations and first targets of the forces.
    """
    tables = [bytearray(range(size)) for size in (
        GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_SIZE, GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_SIZE, GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_SIZE,
    )]
    commands = _rules()
    if state.runtime_flags_02013500 & GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK:
        for officer in range(1, GBA_SCENARIO_RANDOM_SETUP_OFFICER_COUNT + 1):
            role = commands._gba_role_080071e0(state, officer)
            if role == 7:
                continue
            if role in (5, 6):
                city = commands._gba_rng_advance_08071500(state, 0x2B)
                before = commands._gba_officer_city_byte_08006dc8(state, officer)
                if role == 5:
                    commands._gba_leave_free_list_08009af8(state, before, officer)
                    commands._gba_enter_free_list_08009b28(state, city, officer)
                else:
                    commands._gba_leave_hidden_list_08009b8c(state, before, officer)
                    commands._gba_enter_hidden_list_08009bbc(state, city, officer)
                    commands._gba_set_officer_city_08006dfc(state, officer, city)
            commands._gba_randomize_0806a144(state, officer)  # the same seven draws stand here in line
        for table in tables:
            for place in range(len(table)):
                other = commands._gba_rng_advance_08071500(state, len(table))
                table[place], table[other] = table[other], table[place]
        count = state.gba_scenario_header_raw[4]
        for force in range(count):
            for other in range(count):
                if other != force:
                    commands._gba_store_relation_08060bfc(state, force, other, commands._gba_rng_advance_08071500(state, 0x29) + 0x0A)
            target = commands._gba_rng_advance_08071500(state, count)
            if target != force:
                commands._gba_set_attack_target_08060afc(state, force, target)
    state.gba_work_0201ba70_raw, state.gba_work_0201bb07_raw, state.gba_work_0201bb17_raw = tables


def build_scenario(scenario_id: int, expansion: bool = False) -> GameState:
    """A memory of its own for a tool: the scenario behind a cold start, in the month that the step ``0x08062EA0`` makes of its date.

    A game that begins by the menus loads its scenario with ``load_scenario_08086d6c``."""
    state = power_on_0800020c()
    title_global_08089ad8(state, csv_game_data.read_global_runtime_template_02013500())
    _copy_scenario_08086d6c(state, scenario_id, expansion)
    year, month = SCENARIO_DATES[scenario_id] if scenario_id in SCENARIOS else expansion_date(scenario_id)
    state.write(0x0201345C, year.to_bytes(2, "little"))
    state.write(0x0201345E, bytes((month, (month - 1) // 3)))
    state.gba_present_shared_record_table_0200e278_raw = GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C
    _rules()._gba_special_window_0806357c(state)
    state.set_merchant_first_month_normal_latch(True)
    _rules()._gba_refresh_borders_0806270c(state)
    apply_gba_scenario_random_setup_0808937c(state)
    return state


__all__ = [
    "SCENARIOS",
    "SCENARIO_HEADER_YEARS",
    "SCENARIO_HEADER_MONTHS",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10",
    "apply_gba_scenario_random_setup_0808937c",
    "build_scenario",
    "expansion_date",
    "expansion_title",
    "load_scenario_08086d6c",
    "power_on_0800020c",
    "title_global_08089ad8",
]
