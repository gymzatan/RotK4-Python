"""The capture of a unit ``0x0805E788``, the death in a duel ``0x0805F198``, and what becomes of the men, the food and the command.

Every function has the address of its ROM function in its name and takes the state and the registers of the call; a unit is the
number of an officer.  The same functions run in a battle on the map, in a calculated one (``0x080726BC``) and in the settlement.
"""
from __future__ import annotations

from ..game import commands
from . import battle_ending, battle_init, battle_loop, rom_tables
from .battle_contact import _consume_presenter_wait_0807f5f0, battle_box_080b1444, battle_numbers_080375e4, battle_text_0807f5b0
from .battle_records import (
    CHAIN_HEAD, CHAINED, CONFUSED, DELEGATED, ENDED, HORSE, NOBODY, ON_MAP, RAM, SUPPLY,
    battle_work, byte, cached_human_080401f4, cached_name_080406f0, cell_0805a780, chief_0805bf08, commanded,
    commander_0805bea8, crew_of, gain_food_0803da58, half, human_0805c5dc, kind_0805ba08, mark, men_0805acf8, mode_down_0805dba4,
    mode_up_0805dbd0, occupant_0803df98, occupy_0803e078, place_0805a7c4, put, side_0805bd18, supplies_0805c0dc, units_08040834,
)
from .rom_text import form_text, with_facts
from .structures import Force, GameState


def unit_marks(state: GameState) -> dict[int, str]:
    """What the player calls the units: ``D1..`` on the side of the city, ``A1..`` for the attackers, in the order of the officer numbers.

    The mode rings begin with the commander, and the map of the ROM does not show which unit is his (``0x080BA194``).
    """
    marks: dict[int, str] = {}
    for letter, modes in (('D', (0, 1, 2)), ('A', (3, 4, 5))):
        units = sorted(unit for mode in modes for unit in commands._gba_battle_ring(state, mode))
        marks.update((unit, f'{letter}{number}') for number, unit in enumerate(units, 1))
    return marks


def unit_name(state: GameState, officer: int) -> str:
    """The unit in a line beside the map: its leader and its mark, ``曹仁(A2)``.

    The map of the ROM shows no officer of the other side before the fee of ``0x0804B01C`` (battle work ``+0x1CE``): until then it is
    ``袁紹軍(D1)``, as in ``battle_player.unit_lines``, without a ruler ``守軍(D1)`` or ``攻軍(A1)``.  A battle without a player, which the
    ROM shows on the map when ``戦争`` is set to ``見る`` (``0x0801903C``), is printed without the table of the units: there the kind
    stands behind it, ``袁紹軍(D1) 歩兵``.
    """
    mark, work = unit_marks(state).get(officer), battle_work(state)
    if mark is None:  # he stands on a cell and in no ring
        return commands._gba_visit_officer_name(state, officer)
    kind = battle_init.GBA_BATTLE_UNIT_NAMES[kind_0805ba08(state, officer)]

    def force_of(number: int) -> Force | None:
        person = state.get_officer(number)
        return None if person is None else state.get_force(person.force_id)

    chiefs = [int.from_bytes(work[at:at + 2], 'little') for at in range(0x0A, 0x16, 2)]  # of the six modes, as the battle began
    played = {letter for letter, force in zip('DDDAAA', map(force_of, chiefs)) if force is not None and commands._gba_human_byte_0201351d(state, force.id)}
    shown = played if len(played) < 2 else {'DDDAAA'[work[2]]}  # two players: the one whose turn it is
    if mark[0] in shown or played and any(work[0x1CE:0x1D0]):
        return form_text('%s(%s)') % (commands._gba_visit_officer_name(state, officer), mark)
    force = force_of(officer)
    ruler = '' if force is None else commands._gba_visit_officer_name(state, force.head_officer_id)
    army = form_text('%s軍(%s)') % (ruler, mark) if ruler else form_text('守軍(%s)' if mark[0] == 'D' else '攻軍(%s)') % mark
    return army if played else army + ' ' + kind


def _box(state: GameState, text: str) -> None:
    """``0x080B1540`` over the map; without one the sentence stands among those of the month."""
    if state.battle is None:
        commands._gba_month_show_080b1540(state, text, 0x15)
    else:
        battle_box_080b1444(state, text)


# ---- the men ------------------------------------------------------------------------------------------------------------
def give_troops_0805d36c(state: GameState, giver: int, taker: int) -> int:
    """The taker's morale and training become the average by hundreds of men; at most 30000 men.  How many the giver keeps."""
    own, others = men_0805acf8(state, giver), men_0805acf8(state, taker)
    moved = min(own, (0x7530 - others) & 0xFFFF)
    hundreds = (moved + others) // 100
    for at in (0x15, 0x14):
        total = moved // 100 * byte(state, giver, at) + others // 100 * byte(state, taker, at)
        put(state, taker, at, (total & 0xFFFF) // hundreds if hundreds else 0, 1)
    put(state, giver, 0x12, own - moved)
    put(state, taker, 0x12, min(0x7530, others + moved))
    if moved and battle_init.map_shown_080d0b78(state):
        battle_numbers_080375e4(state, ((taker, men_0805acf8(state, taker)),), left=True)  # 0x0805D5A8
        _consume_presenter_wait_0807f5f0()
    return own - moved


def share_troops_0805d5c8(state: GameState, officer: int) -> None:
    """The unit's men go to the units of its mode: foot and engines among themselves, the others by kind, then to foot."""
    def foot(unit: int) -> bool:
        return not HORSE <= kind_0805ba08(state, unit) < RAM

    units = units_08040834(state, commands._gba_unit_mode_0805bc24(state, officer), False)
    commands._gba_write_candidate_ids_020106a8(state, units)
    if len(units) == 1 or not men_0805acf8(state, officer):
        return
    for unit in units:
        alike = foot(officer) and foot(unit) or kind_0805ba08(state, officer) == kind_0805ba08(state, unit)
        if unit != officer and alike and give_troops_0805d36c(state, officer, unit) == 0:
            break
    if men_0805acf8(state, officer) and not foot(officer):
        for unit in units:
            if unit != officer and foot(unit) and give_troops_0805d36c(state, officer, unit) == 0:
                break


# ---- the command --------------------------------------------------------------------------------------------------------
def heir_0805dac4(state: GameState, officer: int) -> int:
    """Who leads the unit when its leader is gone: the player's choice, or loyalty and leadership ``0x0805D770``."""
    members = commands._gba_members(state, officer)
    if len(members) < 2:
        return members[0] if members else NOBODY
    if commanded(state, officer):
        commands._gba_keep_lines(state, (battle_text_0807f5b0(
            rom_tables.u32(0x081F92B4), battle_text_0807f5b0(0x081E1A88)),))
        return members[commands._gba_player_picks([commands._gba_visit_officer_name(state, member) for member in members], 0x080BFEE6)]
    first, second = (commands._gba_loyalty_08006fc8(state, member) for member in members[:2])
    if abs(first - second) <= 9 and min(first, second) > 0x4F:
        first, second = (commands.gba_officer_effective_leadership_080069d8(state, member) for member in members[:2])
    return members[1] if second > first else members[0]


def new_chief_0805dbfc(state: GameState, officer: int, morale: int) -> None:
    """The commander's mark goes from ``officer`` to another unit of his mode, which steps to the front of the ring.

    When only units beside the map are left in the ring, the list of the player is empty and he takes one of its blank lines.
    """
    mode = commands._gba_unit_mode_0805bc24(state, officer)
    chief = commands._gba_battle_head_0803fe9c(state, mode)
    if not commander_0805bea8(state, officer) or chief == NOBODY:
        return
    units = units_08040834(state, mode, False)
    commands._gba_write_candidate_ids_020106a8(state, units)
    if len(units) != 1:
        if commanded(state, officer):
            row = commands._gba_player_officer_080af800(
                state, battle_text_0807f5b0(0x081E4B68, battle_text_0807f5b0(0x081E1A88)), units, 0x0805DCBA, can_leave=False)
            chief = commands._gba_row_officer(state, units, row)
        else:
            chief = battle_loop._battle_ordinary_successor_auto_select_0805d8b4(state, units)
    chief_0805bf08(state, chief, True)
    chief_0805bf08(state, officer, False)
    lit = battle_init.lit_080bb5f4(state, chief)
    commands._gba_unlink_mode_0805aa40(state, chief)
    commands._gba_relink_class_0805a924(state, chief)
    if lit:
        battle_init.light_080bb660(state, chief)
    else:
        battle_init.darken_080bb714(state, chief)
    if morale:
        mode_down_0805dba4(state, mode, 10)


def a_ruler_falls(state: GameState, on: int) -> None:
    """The half ``0x0200FDD8``: 1 while ``0x0805E3FC`` or ``0x0805EF18`` runs, whatever they call; ``0x0805DD80`` then names no new commander."""
    state.write(0x0200FDD8, bytes((on, 0)))


def lead_unit_0805dd80(state: GameState, officer: int, heir: int, morale: int) -> None:
    """The heir takes over cell, men, marks and readiness of the leader ``officer``, who leaves the ring."""
    first = commands._gba_next_member_0805ab40(state, officer)
    second = commands._gba_next_member_0805ab40(state, first)
    if heir == second:
        put(state, officer, 0x0E, heir)
        put(state, heir, 0x0E, first)
        put(state, first, 0x0E, NOBODY)
        second = first
    commands._gba_detach_member_0805ac1c(state, heir)
    if second != NOBODY:
        put(state, second, 0x10, heir)
        put(state, heir, 0x0E, second)
    put(state, heir, 0x10, heir)
    for at in (0x0A, 0x12):
        put(state, heir, at, half(state, officer, at))
    for at in (0x14, 0x15, 0x16, 0x18):
        put(state, heir, at, byte(state, officer, at), 1)
    kept = half(state, officer, 0x1A) & (SUPPLY | ENDED | DELEGATED | CONFUSED | CHAIN_HEAD | CHAINED)
    put(state, heir, 0x1A, half(state, heir, 0x1A) | ON_MAP | kept)
    put(state, officer, 0x12, 0)
    put(state, officer, 0x14, 0)  # +0x14 and +0x15
    commands._gba_unlink_mode_0805aa40(state, officer)
    commands._gba_relink_class_0805a924(state, heir)
    put(state, officer, 0x0E, NOBODY)
    occupy_0803e078(state, heir, True)
    if state.read(0x0200FDD8, 2) == bytes(2):  # 0x0805E052
        new_chief_0805dbfc(state, officer, morale)


# ---- the food -----------------------------------------------------------------------------------------------------------
def food_changes_hands(state: GameState, side: int) -> int:
    """The whole food of ``side`` goes to the other one (``0x0803DA04``, ``0x0803D9B0``, ``0x0803DA58``); how much it was."""
    food = commands._gba_battle_supply(state, side, 0x2E)
    if food:
        commands._gba_battle_supply_put_0803d800(state, side, 0x2E, 0)
        gain_food_0803da58(state, side ^ 1, food)
    return food


def lose_food_0805e2e0(state: GameState, officer: int, mode: int, morale: int) -> None:
    """The unit with the supplies loses the whole food of its side to the other one."""
    if not supplies_0805c0dc(state, officer):
        return
    if morale:
        mode_down_0805dba4(state, commands._gba_unit_mode_0805bc24(state, officer), 2)
        mode_up_0805dbd0(state, mode, 1)
    side = side_0805bd18(state, officer)
    food = food_changes_hands(state, side)
    if not food:
        return
    won = not human_0805c5dc(state, officer) and cached_human_080401f4(state, mode)
    named, sides = side if won else side ^ 1, ('defender', 'attacker')
    line = battle_text_0807f5b0(rom_tables.u32(0x081E4B98 if won else 0x081E4B9C), cached_name_080406f0(state, 3 if named else 0))
    _box(state, with_facts(line, amounts={'food': food, 'from_side': sides[side], 'to_side': sides[side ^ 1]}))


# ---- the capture --------------------------------------------------------------------------------------------------------
def off_the_map_0805cf0c(state: GameState, officer: int) -> None:
    """No cell, no strength; the officer leads himself and has acted."""
    x, y = cell_0805a780(state, officer)
    if occupant_0803df98(state, x, y) == officer and state.gba_battle_scene_mode_0201ce70 == 1:
        battle_init.hide_picture_080bb540(state, officer)
        occupy_0803e078(state, officer, False)
    if commands._gba_leads_unit_0805a708(state, officer):
        put(state, officer, 0x16, 0, 1)
    place_0805a7c4(state, officer, 0xFF, 0xFF)
    put(state, officer, 0x12, 0)
    put(state, officer, 0x14, 0)  # +0x14 and +0x15
    mode = commands._gba_unit_mode_0805bc24(state, officer)
    put(state, officer, 0x1A, 0)  # 0x0805B9E0
    commands._gba_put_unit_mode_0805bc70(state, officer, mode)
    put(state, officer, 0x10, officer)
    mark(state, officer, ENDED, True)
    if x != 0xFF:
        battle_init.draw_cell_08035e50(state, x, y)


def names_0805e1a4(state: GameState, officer: int) -> str:
    """The unit's officers for the sentence of the capture; the third one stands on the second line.

    ``0x08040BC0`` writes the list and 0xFFFF behind it to the stack without a look at its four places.  The next three hold
    the count, the place and the number of the names; what follows is free and the saved r4, which no caller reads again.
    The end of ten officers reaches the saved r7.
    """
    names, crew = commands._gba_visit_officer_name(state, officer), crew_of(state, officer)
    if len(crew) > 9:
        raise ValueError(f'0x0805E1C4: the list of {len(crew)} officers reaches the saved r7 on the stack, the ROM is lost behind it')
    stack = [*crew, NOBODY, *bytes(7)]
    stack[4] = len(crew)
    for place in range(len(crew) if len(crew) > 1 else 0):
        stack[5] = place
        if stack[place] != officer:
            stack[6] = stack[6] + 1 & 0xFFFF
            names += battle_text_0807f5b0(0x080E3450) + (battle_text_0807f5b0(0x080E3454) if stack[6] == 2 else '') + commands._gba_visit_officer_name(state, stack[place])
    return names


def tell_taken_0805e280(state: GameState, officer: int, mode: int, names: str) -> None:
    if battle_init.map_shown_080d0b78(state):
        won = not human_0805c5dc(state, officer) and cached_human_080401f4(state, mode)
        _box(state, names + battle_text_0807f5b0(0x081E4B78 if won else 0x081E4B88))


def into_hands_0805e080(state: GameState, officer: int, mode: int) -> None:
    off_the_map_0805cf0c(state, officer)
    commands._gba_relist_0805c71c(state, officer, mode)


def members_taken_0805e0b4(state: GameState, officer: int, mode: int) -> None:
    """Two links and no more."""
    first = commands._gba_next_member_0805ab40(state, officer)
    for member in (NOBODY if first == NOBODY else commands._gba_next_member_0805ab40(state, first), first):
        if member != NOBODY:
            commands._gba_detach_member_0805ac1c(state, member)
            into_hands_0805e080(state, member, mode)


def _ruler_beaten(state: GameState, mode: int) -> None:
    """The byte ``0x0200F458``: 1 the ruler of the city's side is lost, 2 the one of the attackers."""
    commands._gba_battle_put_0200f450(state, 8, bytes((battle_work(state)[8] | (2 if mode > 2 else 1),)))


def ruler_taken_0805e3fc(state: GameState, officer: int, mode: int, morale: int, share: int) -> None:
    """A ruler: his mode loses 10 morale, retreats at once when ``morale`` is set, and the side is marked as lost."""
    a_ruler_falls(state, 1)
    own = commands._gba_unit_mode_0805bc24(state, officer)
    mode_down_0805dba4(state, own, 10)
    names = commands._gba_visit_officer_name(state, officer)
    if share or men_0805acf8(state, officer):
        heir = commands._gba_next_member_0805ab40(state, officer)
        if heir != NOBODY:
            lead_unit_0805dd80(state, officer, heir, morale)
        else:
            lose_food_0805e2e0(state, officer, mode, morale)
            if share:
                share_troops_0805d5c8(state, officer)
            commands._gba_unlink_mode_0805aa40(state, officer)
    else:
        lose_food_0805e2e0(state, officer, mode, morale)
        names = names_0805e1a4(state, officer)
        members_taken_0805e0b4(state, officer, mode)
        commands._gba_unlink_mode_0805aa40(state, officer)
    head = commands._gba_battle_head_0803fe9c(state, own)
    into_hands_0805e080(state, officer, mode)
    tell_taken_0805e280(state, officer, mode, names)
    if head != NOBODY and morale:
        battle_ending.side_leaves_08058e88(state, own)
    _ruler_beaten(state, own)
    a_ruler_falls(state, 0)


def officer_taken_0805e6d0(state: GameState, officer: int, mode: int, morale: int, share: int) -> None:
    if not commands._gba_leads_unit_0805a708(state, officer):
        tell_taken_0805e280(state, officer, mode, commands._gba_visit_officer_name(state, officer))
        commands._gba_detach_member_0805ac1c(state, officer)
    elif men_0805acf8(state, officer) or share:
        tell_taken_0805e280(state, officer, mode, commands._gba_visit_officer_name(state, officer))
        if commands._gba_next_member_0805ab40(state, officer) != NOBODY:
            lead_unit_0805dd80(state, officer, heir_0805dac4(state, officer), morale)
        else:
            lose_food_0805e2e0(state, officer, mode, morale)
            if share:
                share_troops_0805d5c8(state, officer)
            commands._gba_unlink_mode_0805aa40(state, officer)
            new_chief_0805dbfc(state, officer, morale)
    else:
        tell_taken_0805e280(state, officer, mode, names_0805e1a4(state, officer))
        members_taken_0805e0b4(state, officer, mode)
        commands._gba_unlink_mode_0805aa40(state, officer)
        new_chief_0805dbfc(state, officer, morale)
        lose_food_0805e2e0(state, officer, mode, morale)
    into_hands_0805e080(state, officer, mode)


def taken_0805e788(state: GameState, officer: int, mode: int, morale: int, share: int) -> None:
    """The officer falls into the hands of ``mode``; without troops and ``share`` his whole unit does."""
    if morale:
        mode_down_0805dba4(state, commands._gba_unit_mode_0805bc24(state, officer), 3)
        mode_up_0805dbd0(state, mode, 2)
    if commands._gba_is_ruler_08009040(state, officer):
        ruler_taken_0805e3fc(state, officer, mode, morale, share)
    else:
        officer_taken_0805e6d0(state, officer, mode, morale, share)
        battle_ending.map_sweep_08041028(state)


# ---- the death in a duel ------------------------------------------------------------------------------------------------
def officer_dies_0805eed8(state: GameState, officer: int, winner: int) -> None:
    """The dead man's treasures go to the winner; he leaves the map and gets the role 7."""
    commands._gba_hand_over_items_0805fb58(state, officer, winner)
    off_the_map_0805cf0c(state, officer)
    commands._gba_set_role_08007210(state, officer, 7)


def killed_0805f198(state: GameState, officer: int, winner: int) -> None:
    """The loser of a duel is dead: ``0x0805EF18`` for a ruler, whoever leads his unit, ``0x0805F0EC`` for the others."""
    own, mode = commands._gba_unit_mode_0805bc24(state, officer), commands._gba_unit_mode_0805bc24(state, winner)
    ruler = commands._gba_is_ruler_08009040(state, officer) != 0
    mode_down_0805dba4(state, own, 3)
    mode_up_0805dbd0(state, mode, 2)
    if ruler:
        a_ruler_falls(state, 1)
        mode_down_0805dba4(state, own, 10)
        commands._gba_force_flags_08060fc8(state, commands._gba_mode_force_080402a0(state, own), 0x80)
    _box(state, battle_text_0807f5b0(rom_tables.u32(0x081E4BA4), commands._gba_visit_officer_name(state, officer), battle_text_0807f5b0(0x081E1B04)))
    if not ruler and not commands._gba_leads_unit_0805a708(state, officer):
        commands._gba_detach_member_0805ac1c(state, officer)
    elif commands._gba_next_member_0805ab40(state, officer) != NOBODY:
        heir = commands._gba_next_member_0805ab40(state, officer) if ruler else heir_0805dac4(state, officer)
        lead_unit_0805dd80(state, officer, heir, 1)
    else:
        lose_food_0805e2e0(state, officer, mode, 1)
        share_troops_0805d5c8(state, officer)
        commands._gba_unlink_mode_0805aa40(state, officer)
        if not ruler:
            new_chief_0805dbfc(state, officer, 1)
    officer_dies_0805eed8(state, officer, winner)
    if ruler:
        if commands._gba_battle_head_0803fe9c(state, own) != NOBODY:
            battle_ending.side_leaves_08058e88(state, own)
        _ruler_beaten(state, own)
        a_ruler_falls(state, 0)
