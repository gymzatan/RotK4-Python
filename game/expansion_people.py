"""What the expansion adds to the pages of a new game: the new people can be those of 水滸傳 in place of the registered ones.

``o1_0988`` of the Power-Up Kit asks for the first new ruler. All 117 of them, the officers 284 to 400, can be rulers as well as officers.
"""

from __future__ import annotations

from typing import Any

from ..data import expansion_data, scenario_data
from ..data.structures import WATER_MARGIN_PROFILES
from . import commands as c
from . import registered_officers as people
from .commands import GameState

NONE = 0xFFFF
WATER_MARGIN = range(0x11C, 0x191)  # where the people of 水滸傳 stand
_USURPED = 6  # the scenario with one ruler, whom only the new rulers fight


def cannot_be_chosen(state: GameState, place: int) -> bool:
    """``place`` is negative for the rulers of the scenario itself."""
    return place < 0 and state.scenario_id == _USURPED


def choose_people_o1_0988(setup: Any) -> bool:
    """Which people the new rulers are taken from; False for the cancel key."""
    cell = people.choose_0808a8a0('どちらを使いますか？', '登録ファイル', '水滸伝ファイル', True, 0, 0x08087E3C)
    if cell != NONE:
        take_people_o1_061c(setup, cell == 1)
    return cell != NONE


def take_people_o1_061c(setup: Any, water_margin: bool) -> None:
    """The people of 水滸傳 or the registered ones stand in the last records and wait."""
    state = setup.state
    if water_margin == setup.water_margin:
        return
    setup.water_margin = water_margin
    if water_margin:
        for number, person in enumerate(expansion_data.data().water_margin()):
            officer = WATER_MARGIN.start + number
            people._store_record_08008d28(state, officer, person.officer[:people._PROFILE] + (WATER_MARGIN_PROFILES + number).to_bytes(2, 'little'))
            c._gba_clear_status_08007a70(state, officer, 0xFF00)
        people.set_roles(state, WATER_MARGIN, 7)
        state.gba_byte_0201c189 = len(WATER_MARGIN)
    else:
        for officer in range(WATER_MARGIN.start, people.PEOPLE.start):
            people._store_record_08008d28(state, officer, scenario_data.GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10)
        c.gba_bind_custom_profile_indices_080898ac(state)
        c.gba_count_registered_officers_080891e8(state)


def pick_ruler(setup: Any) -> int:
    """The number of the new ruler, 0 for the cancel key."""
    free = [officer for officer in WATER_MARGIN if officer not in setup.busy]
    row = c._gba_player_officer_080af800(setup.state, people._text(0x080F02A4), free, 0x08087494, can_leave=True)
    return 0 if row == NONE else free[row] - WATER_MARGIN.start + 1


def appear_o1_2160(state: GameState) -> None:
    """Those who serve nobody wait in a city for their January."""
    for officer in WATER_MARGIN:
        if c._gba_role_080071e0(state, officer) == 7:
            city = c._gba_rng_advance_08071500(state, 0x2B)
            c._gba_set_role_08007210(state, officer, 8)
            c._gba_set_officer_city_08006dfc(state, officer, city)
            c._gba_fresh_unit_record_08008b34(state, officer)
            c._gba_set_items_080074d0(state, officer, 0)
