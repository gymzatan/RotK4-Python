"""What one unit does to others on the map: the menu over an enemy, the duel, the gate, persuasion, taunts, stratagems.

The functions follow the ROM and work for both sides; whoever is played by a human is asked at once through
``commands.gba_player_console``.  Every function takes the state and the registers of the call and returns what the ROM
returns; a unit is the number of an officer.  The selected unit is ``0x0200FA3C``, ``battle.current_selected_officer_id``.
"""
from __future__ import annotations

from ..game import commands
from . import battle_contact, battle_ending, battle_init, battle_loop, battle_player, rom_tables
from .battle_contact import (
    _consume_presenter_wait_0807f5f0, battle_box_080b1444, battle_loss_080378d4, battle_numbers_080375e4, battle_say,
    battle_text_0807f5b0, tire_0805b88c,
)
from .battle_move import lower_bridge_0802ee9c, stands_before_bridge_0802ee18
from .battle_opening import put_unit_08047770
from .battle_records import (
    apart_0805c68c, at_home_0805cb4c, battle_work, best_wits_0805bf44, brushwood_0803e518, burn_0803e968, burning_0805c614,
    cached_08040184, cached_human_080401f4, cached_name_080406f0, capable_0804d9ec, castle_0803f000, cell_0805a780,
    CHAIN_HEAD, CHAINED, chained_0805c3f0, chief_0805bf08, city_0200f457, city_work, commanded, commander_0805bea8,
    CONFUSED, confused_0805c290, crew, crew_of, DELEGATED, delegated_0805be20, distance_0802cb60, ENDED,
    enemies_0804d658, exhaust_0805b298, fire_0803e8ec, fire_arrows_0805b820, forced_0200fd60, friends_0804d5a8,
    gate_0803eea8, ground_0805c470, height_0803eda0, HORSE, human_0805c5dc, kind_0805ba08, lake_0803ef78, look_0803f7f0,
    lose_men_0805ad9c, low_codes, mark, men_0805acf8, training_0805aee8, nearest_gate_0802d350, NOBODY, occupant_0803df98,
    occupy_0803e078, place_0805a7c4, primary_08040110, put, put_city, RAM, readiness_0805b044, rested_0804dc50,
    root_0805a6b8, side_0805bd18, siege_0805bb6c, softest_0805bfe8, spend_all_0805c194, stamina_0805b0b4, step_0803f7b8,
    supplies_0805c0dc, SUPPLY, cheer_0805afec, morale_0805af48, units_08040834, dishearten_0805afa8,
)
from .battle_route import gba_battle_route_direction_order
from .battle_terrain import GBA_BATTLE_MAP_CELLS
from .battle_units import food_changes_hands, heir_0805dac4, killed_0805f198, lead_unit_0805dd80, new_chief_0805dbfc, taken_0805e788
from .rom_rng import rng
from .rom_text import form_text, panel_text
from .structures import GameState

# The skills by their rows of the table 0x081E47F8.
ROCK, STRIFE, WEATHER, WIND, CONFUSION, CHAIN, FIRE, THUNDER, MEND, TAUNT, LIE = 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14
MOLE, PROMISED = 0x08, 0x100  # runtime-B +0x08

wits_08006bac = commands.gba_officer_effective_intelligence_08006bac


def _enemies(state: GameState, officer: int) -> list[int]:
    """The units of the other side on the map."""
    other = 0 if side_0805bd18(state, officer) else 3
    return [unit for mode in range(other, other + 3) for unit in units_08040834(state, mode, False)]


def _wisest(state: GameState, officers: list[int], later: bool = False) -> int:
    """The highest intelligence, the first or (``later``) the last of equals."""
    return max(reversed(officers) if later else officers, key=lambda officer: wits_08006bac(state, officer))


def _soldier() -> str:
    """The word 兵士 behind ``0x081E1BB8``, which stands over the words of a common soldier."""
    return battle_text_0807f5b0(rom_tables.u32(0x081E1BB8))


# ---- the menu over an enemy ---------------------------------------------------------------------------------------------
# The words of the menus 0x080BF360 are a picture (0x0827E138 + 0x84); the attacks stand there from 0x14, the stratagems from 0x0B.
ATTACKS = ('通常', '一斉', '弓矢', '火矢', '突撃', '一騎', '発石')


def enemy_menu_0802c85c(state: GameState, target: int) -> int:
    """``0x0802C85C``: the attacks the selected unit can make on ``target``; the player picks one or leaves."""
    selected = state.battle.current_selected_officer_id
    flags = battle_loop.enemy_orders_0802c658(state, selected, target)
    slots = [slot for slot in range(7) if flags[slot]]
    if not slots:
        return 0
    row = commands._gba_player_menu_080c6478('', [ATTACKS[slot] for slot in slots], 0x0802C908)
    if row == NOBODY:
        return 0
    slot = slots[row]
    if slot == 5:
        duel_0802b3b8(state, selected, target, len(slots))
        return 0
    (
        battle_contact.gba_battle_attack_apply_normal, battle_contact.gba_battle_cooperative_handler_08029bd4,
        battle_contact.gba_battle_apply_ranged_attack, battle_contact.gba_battle_apply_fire_arrow,
        battle_contact.gba_battle_apply_direct_assault, None, battle_contact.gba_battle_apply_catapult_bombard,
    )[slot](state, selected, target)
    return 0


# ---- the duel -----------------------------------------------------------------------------------------------------------
def _match_0802a9f8(state: GameState, foe: int, officer: int) -> int:
    """How good a duel against ``foe`` looks for ``officer``."""
    ratio, martial = commands._gba_banner_ratio_08071278, commands.gba_officer_effective_martial_08006af4
    fresh = ratio(stamina_0805b0b4(state, officer), stamina_0805b0b4(state, foe))
    return fresh ** 2 + 160 * ratio(martial(state, officer), martial(state, foe)) & 0xFFFF


def _fighter_0802ab38(state: GameState, foe: int, unit: int) -> int:
    """The member of ``unit`` who fights ``foe`` of his own will, or ``0xFFFF``."""
    members = crew_of(state, unit)
    scores = [_match_0802a9f8(state, foe, member) for member in members]
    alone = len(members) == 1
    for _ in members:
        best = scores.index(max(scores))
        member, score, scores[best] = members[best], scores[best], 0
        if commands._gba_unit_bit_08007ab4(state, member, MOLE | PROMISED) or not stamina_0805b0b4(state, member):
            continue
        ruler = commands._gba_is_ruler_08009040(state, member)
        if score > 0x2903:
            chance = 1 if ruler else 100
            if alone:
                chance = 0 if supplies_0805c0dc(state, member) else chance // 10
        elif score > 0x22B7:
            hard, soft = commands.gba_profile_table_value_080084b0(state, member), commands.gba_profile_table_value_0800842c(state, member)
            chance = 0 if ruler else 3 * hard + 2 * (0xF - soft) & 0xFF
            if alone:
                chance = 0 if supplies_0805c0dc(state, member) else chance >> 3
        else:
            continue
        if rng.chance(chance):
            return member
    return NOBODY


def _volunteer_0802aec8(state: GameState, foe: int, unit: int) -> int:
    """A member who takes the challenge without asking his player."""
    member = _fighter_0802ab38(state, foe, unit)
    if member == NOBODY or commander_0805bea8(state, member) or not stamina_0805b0b4(state, member) or _match_0802a9f8(state, foe, member) <= 0x22B7:
        return NOBODY
    hard, soft = commands.gba_profile_table_value_080084b0(state, member), commands.gba_profile_table_value_0800842c(state, member)
    return member if rng.chance(2 * (hard + 0xE - 2 * soft) & 0xFF) else NOBODY


def _fighters_080bfab8(state: GameState, officers: list[int]) -> list[str]:
    """The rows of ``0x080BFAB8`` while ``0x0200F03A`` is set: the name and the strength."""
    return [form_text('%s %d') % (commands._gba_visit_officer_name(state, officer), commands._gba_shown_field_08008c3c(state, officer, 1))
            for officer in officers]


def _duel_0802afbc(state: GameState, challenger: int, target: int, attacks: int) -> int:
    """Who challenges, who answers, the fight and the fate of the loser; 0 when nobody challenged.

    When nobody in the unit has strength left, the player's list is empty but its first line can be chosen. The ROM then
    reads the word ``0x03007CD0`` of its stack, where ``0x080C8D24`` left the width of the menu ``0x080BF360`` (2 and 3
    for each of the ``attacks``), and the officer with this number fights.
    """
    ready = [member for member in crew_of(state, challenger) if stamina_0805b0b4(state, member)]
    if commanded(state, challenger):
        state.write(0x0200F03A, b'\x01\x00')
        row = commands._gba_player_menu_080c6478(
            battle_text_0807f5b0(rom_tables.u32(0x081E3594)), _fighters_080bfab8(state, ready) or [''], 0x0802B0E6)
        state.write(0x0200F03A, bytes(2))
        if row != NOBODY and not ready and not attacks:
            raise ValueError('0x0802AFBC: an empty list without the menu 0x080BF360 in front of it')
        first = NOBODY if row == NOBODY else ready[row] if ready else 3 * attacks + 2
    else:
        first = _fighter_0802ab38(state, target, challenger)
    if first == NOBODY:
        return 0
    spend_all_0805c194(state, challenger)
    volunteer = NOBODY
    if commanded(state, target):
        second = volunteer = _volunteer_0802aec8(state, first, target)
        if volunteer == NOBODY:
            battle_box_080b1444(state, battle_text_0807f5b0(0x081E359C, commands._gba_visit_officer_name(state, first), commands._gba_visit_officer_name(state, target)))
            if commands._gba_player_agrees_080b00d8(battle_text_0807f5b0(0x081E35C4, commands._gba_visit_officer_name(state, first)), 0x0802B204):
                members = crew_of(state, target)
                second = target
                if len(members) > 1:
                    commands._gba_keep_lines(state, (battle_text_0807f5b0(rom_tables.u32(0x081E3598)),))
                    state.write(0x0200F03A, b'\x01\x00')
                    second = members[commands._gba_player_picks(_fighters_080bfab8(state, members), 0x0802B232)]
                    state.write(0x0200F03A, bytes(2))
    else:
        second = _fighter_0802ab38(state, first, target)
    if second == NOBODY:
        battle_say(state, 0x233C, first, target, speaker=target)
        return 1
    if volunteer == NOBODY:
        battle_box_080b1444(state, battle_text_0807f5b0(0x080DA610, commands._gba_visit_officer_name(state, second), battle_text_0807f5b0(0x081E1B04)))
    else:
        battle_box_080b1444(state, commands._gba_visit_officer_name(state, second) + battle_text_0807f5b0(0x081E35E4))
    winner = battle_contact.gba_battle_duel_resolve_08046c14(state, first, second)
    if winner == NOBODY:
        return 1
    loser = second if winner == first else first
    if commands._gba_role_080071e0(state, loser) == 7:
        commands._gba_hand_over_items_0805fb58(state, loser, winner)
        killed_0805f198(state, loser, winner)
    else:
        taken_0805e788(state, loser, commands._gba_unit_mode_0805bc24(state, winner), 1, 1)
    return 1


def duel_0802b3b8(state: GameState, challenger: int, target: int, attacks: int = 0) -> int:
    """``0x0802B3B8``: the challenge ``0x0802AFBC``, then the marks of the units that can still act.

    ``attacks`` is the number of entries of the menu the player came from.
    """
    fought = _duel_0802afbc(state, challenger, target, attacks)
    if fought:
        for unit in commands._gba_battle_ring(state, battle_work(state)[2]):
            if not delegated_0805be20(state, unit) and readiness_0805b044(state, unit):
                battle_init.light_080bb660(state, unit)
        battle_init.sum_lights_080bb7c8(state)
    return fought


# ---- 消火, 寝返, 修復, 罵声 -------------------------------------------------------------------------------------------------
def put_out_fire_080311a4(state: GameState) -> int:
    """``0x080311A4``: the unit fights the fire on its own cell."""
    officer = state.battle.current_selected_officer_id
    leadership = commands.gba_officer_chain_max_effective_leadership_0805b670(state, officer)
    order = training_0805aee8(state, officer) + morale_0805af48(state, officer)
    if rng.chance((leadership + best_wits_0805bf44(state, officer) + order) // 4 & 0xFF):
        burn_0803e968(state, *cell_0805a780(state, officer), False)
    spend_all_0805c194(state, officer)
    return 0


def free_directions_0804d790(state: GameState, x: int, y: int, kind: int) -> list[int]:
    """The neighbour cells a new unit of ``kind`` can stand on."""
    free = []
    for direction in range(1, 7):
        x2, y2, ground = step_0803f7b8(state, x, y, direction)
        if not ground or fire_0803e8ec(state, x2, y2) or occupant_0803df98(state, x2, y2) != NOBODY:
            continue
        if ground == 0x0F and (kind == HORSE or kind >= RAM) or ground == 5 and kind == HORSE:
            continue
        free.append(direction)
    return free


def no_persuasion_08031f3c(state: GameState, target: int) -> int:
    """Why nobody of the unit can be persuaded: 1..4, or 0."""
    alone = len(crew_of(state, target)) == 1
    if commands._gba_unit_mode_0805bc24(state, target) not in (0, 3) or siege_0805bb6c(state, target):
        return 1
    if commands._gba_is_ruler_08009040(state, target) and alone:
        return 2
    if ground_0805c470(state, target) == 0x0F:
        return 3
    walled_in = not alone and not free_directions_0804d790(state, *cell_0805a780(state, target), kind_0805ba08(state, target))
    return 4 if walled_in or confused_0805c290(state, target) else 0


def _persuaded_08031268(state: GameState, officer: int) -> int:
    """1 a planted officer, 2 one who keeps his promise, 3 one who is talked round, 0 a loyal one."""
    lord = commands.gba_officer_force_valid_word_08009000(state, officer)
    me = cached_08040184(state, battle_work(state)[2])
    mine = commands._gba_mole_force_08007110(state, officer) == commands._gba_officer_owner_force_08006f48(state, me)
    mole, promised = (commands._gba_unit_bit_08007ab4(state, officer, bit) for bit in (MOLE, PROMISED))
    loyalty = commands._gba_loyalty_08006fc8(state, officer)
    if mole and mine:
        return 1
    if promised and mine and rng.chance(0x4B):
        return 2
    if mole or promised or loyalty > 0x59:
        return 0
    ambition = commands.gba_profile_table_value_080082f4(state, officer)
    if loyalty > 0x54 and (commands.gba_officer_profile_distance_080090ac(state, lord, officer) <= 3 or ambition > 0xA):
        return 0
    if loyalty > 0x4F and commands._gba_same_family_08009120(state, lord, officer):
        return 0
    apart = 0x4B - commands.gba_officer_profile_distance_080090ac(state, me, officer)
    charm = commands.gba_officer_metric_08006c64(state, me)  # an army without a force has nobody here
    chance = charm // 3 + 0x50 + (apart // 3 if apart >= 0 else -(-apart // 3))
    return 3 if rng.chance(commands._gba_floor_byte_08071238(chance, 7 * ambition + loyalty)) else 0


def _own_unit_08031424(state: GameState, officer: int, kind: int, arrows: int, men: int, training: int, morale: int) -> None:
    """The officer leads a unit of the mode whose turn it is; siege engines stay where they are, his men go on foot."""
    put(state, officer, 0x10, officer)
    commands._gba_put_unit_mode_0805bc70(state, officer, battle_work(state)[2])
    commands._gba_relink_class_0805a924(state, officer)
    commands._gba_mark_unit_0805bbac(state, officer, 0 if kind >= RAM else kind)
    put(state, officer, 0x18, arrows, 1)
    put(state, officer, 0x12, men)
    put(state, officer, 0x14, training, 1)
    put(state, officer, 0x15, morale, 1)


def _lets_the_bridge_down(state: GameState, officer: int) -> None:
    """``0x0802EE18`` and ``0x0802EE9C``: soldiers on foot below a raised drawbridge let it down."""
    if stands_before_bridge_0802ee18(state, officer):
        x, y = cell_0805a780(state, officer)
        lower_bridge_0802ee9c(state, x, y - 1)


def _stands_beside_080314e8(state: GameState, officer: int, x: int, y: int) -> None:
    ways = free_directions_0804d790(state, x, y, kind_0805ba08(state, officer))
    x, y, _ground = step_0803f7b8(state, x, y, ways[rng.rand(len(ways))])
    put_unit_08047770(state, x, y, officer)
    battle_init.draw_unit_08035e90(state, officer)
    _lets_the_bridge_down(state, officer)


def _food_goes_along(state: GameState, side: int, *carriers: int) -> None:
    """The enemy's food changes hands with the unit that carries it."""
    for officer in carriers:
        mark(state, officer, SUPPLY, False)
    food_changes_hands(state, side ^ 1)


def _changes_side_08031944(state: GameState, officer: int, old: int) -> None:
    """The unit, or the officer with his share of the men, fights for the mode whose turn it is.

    ``old`` is the force he comes from: ``0x0805DAC4`` and ``0x0805DBFC`` ask whether a player gives its orders.
    """
    mode, new, count = battle_work(state)[2], commands._gba_officer_owner_force_08006f48(state, officer), len(crew_of(state, officer))
    side = commands._gba_battle_side_0803ff80(mode)
    if count == 1:
        commands._gba_unlink_mode_0805aa40(state, officer)
        commands._gba_set_owner_08006f7c(state, officer, old)
        new_chief_0805dbfc(state, officer, 0)
        chief_0805bf08(state, officer, False)
        commands._gba_set_owner_08006f7c(state, officer, new)
        commands._gba_put_unit_mode_0805bc70(state, officer, mode)
        commands._gba_relink_class_0805a924(state, officer)
        if supplies_0805c0dc(state, officer):
            _food_goes_along(state, side, officer)
        battle_init.draw_unit_08035e90(state, officer)
        _lets_the_bridge_down(state, officer)
    else:
        leads = commands._gba_leads_unit_0805a708(state, officer)
        if leads:
            commands._gba_set_owner_08006f7c(state, officer, old)
            rest = heir_0805dac4(state, officer)
            lead_unit_0805dd80(state, officer, rest, 0)
            commands._gba_set_owner_08006f7c(state, officer, new)
        else:
            rest = root_0805a6b8(state, officer)
        x, y = cell_0805a780(state, rest)
        men = men_0805acf8(state, rest) * ((0x3C if count == 2 else 0x28) if leads else (0x28 if count == 2 else 0x1E)) // 100
        kind, arrows = kind_0805ba08(state, rest), fire_arrows_0805b820(state, rest)
        training, morale = training_0805aee8(state, rest), morale_0805af48(state, rest)
        lose_men_0805ad9c(state, rest, men)
        if not leads:
            commands._gba_detach_member_0805ac1c(state, officer)
        _own_unit_08031424(state, officer, kind, arrows, men, training, morale)
        _stands_beside_080314e8(state, officer, x, y)
        if leads and supplies_0805c0dc(state, rest):
            _food_goes_along(state, side, officer, rest)
        delegated = delegated_0805be20(state, primary_08040110(state, side_0805bd18(state, officer)))
        if leads or delegated:
            mark(state, officer, DELEGATED, delegated)
    mark(state, officer, ENDED, True)
    put(state, root_0805a6b8(state, officer), 0x16, 0, 1)


def _defects_08031b1c(state: GameState, officer: int) -> None:
    """The officer enters the service of the force whose turn it is."""
    mode, old = battle_work(state)[2], commands._gba_officer_owner_force_08006f48(state, officer)
    commands._gba_set_role_08007210(state, officer, 4)
    commands._gba_set_owner_08006f7c(state, officer, commands._gba_mode_force_080402a0(state, mode))
    commands._gba_set_mole_force_08007144(state, officer, 0xFF)
    chief = primary_08040110(state, commands._gba_battle_side_0803ff80(mode))
    commands._gba_set_officer_city_08006dfc(state, officer, commands._gba_officer_city_byte_08006dc8(state, chief))
    if commands._gba_unit_bit_08007ab4(state, officer, MOLE):
        commands._gba_set_service_080070d4(state, officer, commands._gba_mole_months_08007180(state, officer))
        commands._gba_set_mole_months_080071a4(state, officer, 0xFF)
        _promise_ends(state, officer, MOLE)
        loyalty = 100
    else:
        promised = commands._gba_unit_bit_08007ab4(state, officer, PROMISED)
        commands._gba_set_service_080070d4(state, officer, 1)
        if promised:
            _promise_ends(state, officer, PROMISED)
        loyalty = rng.rand(10 if promised else 5) + 0x5A
    commands._gba_set_loyalty_08006fec(state, officer, loyalty)
    _changes_side_08031944(state, officer, old)


def _promise_ends(state: GameState, officer: int, flag: int) -> None:
    commands._gba_clear_unit_bits_08007b58(state, officer, flag)
    commands._gba_set_waiting_months_08007d24(state, officer, 0)
    commands._gba_set_mole_force_08007144(state, officer, 0xFF)


def _talks_to_08031d80(state: GameState, selected: int, target: int) -> None:
    """The player names the officer; what he answers uses the action."""
    members = crew_of(state, target)
    if commands._gba_is_ruler_08009040(state, target):
        members = members[1:]
    row = commands._gba_player_menu_080c6478(
        battle_text_0807f5b0(rom_tables.u32(0x081E36BC)), [commands._gba_visit_officer_name(state, member) for member in members], 0x08031DFA)
    if row == NOBODY:
        return
    officer = members[row]
    won = _persuaded_08031268(state, officer)
    if won:
        text = battle_text_0807f5b0(rom_tables.u32(0x081E36B0 + 4 * (won - 1)), commands._gba_visit_officer_name(state, officer), battle_text_0807f5b0(0x081E3694))
        tire_0805b88c(state, selected, 3)
    else:
        if commands._gba_unit_bit_08007ab4(state, officer, PROMISED):
            text = battle_text_0807f5b0(rom_tables.u32(0x081E36C0), commands._gba_visit_officer_name(state, officer))
            _promise_ends(state, officer, PROMISED)
        else:
            text = battle_text_0807f5b0(rom_tables.u32(0x081E36C4 + 4 * rng.rand(2)), commands._gba_visit_officer_name(state, officer))
        tire_0805b88c(state, selected, 1)
    battle_box_080b1444(state, text)
    spend_all_0805c194(state, selected)
    if won:
        _defects_08031b1c(state, officer)


def win_over_08032238(state: GameState) -> int:
    """``0x08032238``: the player points at a unit whose officer shall change sides."""
    selected = state.battle.current_selected_officer_id
    while True:
        cells = battle_player.cells_of(state.battle, _enemies(state, selected))
        cell = battle_player.ask_cell_080bc7cc(state, battle_text_0807f5b0(0x081E3678), cells, 0x08032262)
        if cell == NOBODY:
            return 0
        target = occupant_0803df98(state, cell % 20, cell // 20)
        refused = no_persuasion_08031f3c(state, target)
        if not refused or not commanded(state, selected):
            break
        battle_box_080b1444(state, battle_text_0807f5b0(rom_tables.u32(0x081E36CC + 4 * (refused - 1)), battle_text_0807f5b0(0x081E1AA0)))
    _talks_to_08031d80(state, selected, target)
    return 0


def persuade_08031ca8(state: GameState, selected: int, officer: int) -> int:
    """``0x08031CA8``: the computer's unit talks to the officer; 1 when he comes over."""
    won = _persuaded_08031268(state, officer)
    if won:
        tire_0805b88c(state, selected, 3)
        battle_box_080b1444(state, battle_text_0807f5b0(0x081E36A4, commands._gba_visit_officer_name(state, officer), battle_text_0807f5b0(0x081E3694)))
    else:
        if commands._gba_unit_bit_08007ab4(state, officer, PROMISED):
            _promise_ends(state, officer, PROMISED)
        tire_0805b88c(state, selected, 1)
    spend_all_0805c194(state, selected)
    if won:
        _defects_08031b1c(state, officer)
    return 1 if won else 0


def _whole_gate_081e3938(state: GameState) -> int:
    """The points of the gate of this city when it is whole."""
    return rom_tables.u8(0x081E3938 + city_0200f457(state))


def mends_gate_08032334(state: GameState, officer: int) -> bool:
    """``0x08032334``: foot soldiers of the city's own army on the wall over a gate that is not whole, with a master builder."""
    return (castle_0803f000(state) and commands._gba_unit_mode_0805bc24(state, officer) == 0 and kind_0805ba08(state, officer) == 0
            and gate_0803eea8(state) < _whole_gate_081e3938(state)
            and ground_0805c470(state, officer) == 0x0A and bool(capable_0804d9ec(state, officer, MEND)))


def repair_gate_080323c4(state: GameState) -> int:
    """``0x080323C4``: the selected unit mends the gate."""
    officer = state.battle.current_selected_officer_id
    if commanded(state, officer) and not commands._gba_player_agrees_080b00d8(
            battle_text_0807f5b0(0x081E36DC, battle_text_0807f5b0(0x081E1A64)), 0x080323FC):
        return 0
    if rng.chance(best_wits_0805bf44(state, officer) >> 1):
        points = rng.rand(3) + 1
        gate = min(_whole_gate_081e3938(state), gate_0803eea8(state) + points)
        put_city(state, 0x11, bytes((gate,)))
        tire_0805b88c(state, officer, points + 2)
        battle_box_080b1444(state, battle_text_0807f5b0(0x081E36F0, gate, battle_text_0807f5b0(0x081E1AE0)), 1)
        nearest_gate_0802d350(state, *cell_0805a780(state, officer))
        battle_numbers_080375e4(state, (gate,), left=True, gate=True)  # 0x08032526
        _consume_presenter_wait_0807f5f0()
    else:
        tire_0805b88c(state, officer, 1)
        battle_box_080b1444(state, battle_text_0807f5b0(0x081E3704, battle_text_0807f5b0(0x081E1B04)))
    spend_all_0805c194(state, officer)
    return 0


def taunt_08032a94(state: GameState) -> int:
    """``0x08032A94``: the player points at the enemy whom his unit insults."""
    selected = state.battle.current_selected_officer_id
    cells = battle_player.cells_of(state.battle, _enemies(state, selected))
    cell = battle_player.ask_cell_080bc7cc(state, battle_text_0807f5b0(0x081E3678), cells, 0x08032ABE)
    if cell != NOBODY:
        insult_08032a54(state, selected, occupant_0803df98(state, cell % 20, cell // 20))
    return 0


def _calm(state: GameState, target: int) -> int:
    """How little words move the unit: its best intelligence and its softest officer."""
    return best_wits_0805bf44(state, target) // 3 + 10 * softest_0805bfe8(state, target)


def insult_08032a54(state: GameState, selected: int, target: int) -> int:
    """``0x08032A54``: the insult ``0x08032588`` and its cost."""
    battle_say(state, 0x1F72, selected, target)
    speakers = capable_0804d9ec(state, selected, TAUNT)
    speaker = speakers[rng.rand(len(speakers))]
    chance = commands._gba_floor_byte_08071238(wits_08006bac(state, speaker), _calm(state, target))
    mole, promised = (commands._gba_unit_bit_08007ab4(state, target, bit) for bit in (MOLE, PROMISED))
    if (promised or mole) and commands._gba_mole_force_08007110(state, target) == commands._gba_officer_owner_force_08006f48(state, selected):
        _promise_ends(state, target, PROMISED if promised else MOLE)
        battle_say(state, 0x1F77 if promised else 0x1F78, target)
        tire_0805b88c(state, selected, 1)
    elif not rng.chance(chance):
        battle_say(state, 0x1F74, target)
        tire_0805b88c(state, selected, 1)
    else:
        battle_say(state, 0x1F73, target)
        works = rng.chance(0x3C)
        tire_0805b88c(state, selected, 5 if works else 2)
        if works:
            dishearten_0805afa8(state, target, rng.rand(3) + 3)
        else:
            cheer_0805afec(state, target, rng.rand(4) + 4)
        rng.rand(100)  # 0x08071468(0x32): on which side the portrait stands
        row = 0 if works else 1
        battle_say(state, rom_tables.u16(0x081E3716 + 2 * row), selected, target, wait=3, speaker=_soldier())
        battle_box_080b1444(state, battle_text_0807f5b0(rom_tables.u32(0x081E371C + 4 * row), commands._gba_visit_officer_name(state, target)))
    spend_all_0805c194(state, selected)
    return 0


# ---- stratagems ---------------------------------------------------------------------------------------------------------
STRATAGEMS = ('火計', '落石', '同討', '天変', '風変', '混乱', '連環', '落雷', '虚報')


def stratagem_08056e5c(state: GameState) -> int:
    """``0x08056E5C``: the stratagems open to the selected unit (``0x08056C84``, which already draws) and the player's choice."""
    officer = state.battle.current_selected_officer_id
    fire, stones, strife = fire_cells_08054b10(state, officer), stone_cells_08053e04(state, officer), strife_targets_08053454(state, officer)
    weather, wind = (rested_0804dc50(state, officer, skill) for skill in (WEATHER, WIND))
    confused, chained = confusion_targets_08052d90(state, officer), chain_targets_080558fc(state, officer)
    open_ = (fire, stones, strife, weather, wind, confused, chained, thunder_08055cbc(state, officer), false_report_08056388(state, officer))
    slots = [slot for slot in range(9) if open_[slot]]
    if not slots:
        battle_box_080b1444(state, battle_text_0807f5b0(0x080E1980, battle_text_0807f5b0(0x081E1A94)))
        return 0
    row = commands._gba_player_menu_080c6478(commands._gba_visit_officer_name(state, officer), [STRATAGEMS[slot] for slot in slots], 0x08056EE8)
    if row == NOBODY:
        return 0

    def ask_cell(question: str, cells: list[int], addr: int) -> int:
        return battle_player.ask_cell_080bc7cc(state, question, cells, addr)

    slot = slots[row]
    if slot == 0:
        cell = ask_cell(battle_text_0807f5b0(0x081E4968), fire, 0x080550A4)
        if cell != NOBODY:
            set_fire_08054f10(state, officer, cell % 20, cell // 20)
    elif slot == 1:
        cell = ask_cell(battle_text_0807f5b0(0x081E4958, battle_text_0807f5b0(0x081E1A88)), list(stones), 0x08054A70)
        if cell != NOBODY:
            rockfall_080549a0(state, officer, *stones[cell])
    elif slot in (3, 4):
        title, names, count = ((0x081E4994, 0x081E4980, 5) if slot == 3 else (0x081E49B4, 0x081E4998, 7))
        kind = commands._gba_player_menu_080c6478(
            battle_text_0807f5b0(rom_tables.u32(title), battle_text_0807f5b0(0x081E1A88)),
            [battle_text_0807f5b0(rom_tables.u32(names + 4 * at)) for at in range(count)], 0x080552E4)
        if kind != NOBODY:
            (change_weather_08055464 if slot == 3 else change_wind_08055798)(state, officer, kind)
    elif slot == 7:
        if commands._gba_player_agrees_080b00d8(battle_text_0807f5b0(0x080E1944, battle_text_0807f5b0(0x081E1A64)), 0x08056358):
            thunder_080562d4(state, officer)
    else:
        targets, addr, order = {
            2: (strife, 0x080538DA, friendly_fire_08053610), 5: (confused, 0x0805318A, confuse_08053094),
            6: (chained, 0x08055C4A, chain_08055b3c), 8: (_lie_targets(state, officer), 0x08056C04, false_report_08056858),
        }[slot]
        cells = battle_player.cells_of(state.battle, targets)
        cell = ask_cell(battle_text_0807f5b0(0x081E4934), cells, addr)
        while cell != NOBODY and slot == 6 and commanded(state, officer) and chained_0805c3f0(state, occupant_0803df98(state, cell % 20, cell // 20)):
            battle_box_080b1444(state, battle_text_0807f5b0(0x080E18B8))
            cell = ask_cell(battle_text_0807f5b0(0x081E4934), cells, addr)
        if cell != NOBODY:
            order(state, officer, occupant_0803df98(state, cell % 20, cell // 20))
    return 0


def fire_cells_08054b10(state: GameState, officer: int) -> list[int]:
    if city_work(state)[0x0D] in (3, 4) or not capable_0804d9ec(state, officer, FIRE):
        return []
    cells = []
    for direction in range(1, 7):
        x, y, ground = step_0803f7b8(state, *cell_0805a780(state, officer), direction)
        who = occupant_0803df98(state, x, y)
        enemy = who != NOBODY and apart_0805c68c(state, who, officer)
        if ground == 9 and lake_0803ef78(state) and enemy or 1 <= ground <= 6 and (who == NOBODY or enemy):
            cells.append(x + 20 * y)
    return cells


def _lower(state: GameState, x: int, y: int, direction: int) -> tuple[int, int] | None:
    """The neighbour on open ground up to three steps lower."""
    x2, y2, ground = step_0803f7b8(state, x, y, direction)
    return (x2, y2) if 1 <= ground <= 7 and 0 < height_0803eda0(state, x, y) - height_0803eda0(state, x2, y2) <= 3 else None


def stone_cells_08053e04(state: GameState, officer: int) -> dict[int, tuple[int, int]]:
    """The cells a stone can be pushed to: ``cell -> (direction, 1 castle wall | 2 slope)``."""
    if men_0805acf8(state, officer) <= 0x3E7 or not rested_0804dc50(state, officer, ROCK):
        return {}
    x, y = cell_0805a780(state, officer)
    own, cells = ground_0805c470(state, officer), {}
    if castle_0803f000(state):
        for direction in (3, 4, 5) if own == 0x0A else ():
            x2, y2, ground = look_0803f7f0(state, x, y, direction)
            if ground in (0x0C, 0x0D, 0x0F) and occupant_0803df98(state, x2, y2) == NOBODY:
                cells[x2 + 20 * y2] = direction, 1
    elif 3 <= own <= 5:
        for direction in range(1, 7):
            x2, y2, ground = step_0803f7b8(state, x, y, direction)
            if occupant_0803df98(state, x2, y2) == NOBODY and 3 <= ground <= 5 and 0 < height_0803eda0(state, x, y) - height_0803eda0(state, x2, y2) <= 3:
                if any(_lower(state, x2, y2, way) for way in range(1, 7)):
                    cells[x2 + 20 * y2] = direction, 2
    return cells


def ways_down_0804dec8(state: GameState, x: int, y: int) -> list[tuple[int, int]]:
    """``0x0804DEC8``: the cells a stone can roll on to, in a shuffled order of directions."""
    return [cell for way in gba_battle_route_direction_order(rng) if (cell := _lower(state, x, y, way))]


def _quarrel_targets_08053224(state: GameState, officer: int) -> list[int]:
    """Enemies beside the unit, not burning, who have a comrade beside them; no siege engines."""
    targets = []
    for enemy in enemies_0804d658(state, officer, True):
        if not siege_0805bb6c(state, enemy) and not burning_0805c614(state, enemy):
            if not all(siege_0805bb6c(state, friend) for friend in friends_0804d5a8(state, enemy, True)):
                targets.append(enemy)
    return targets


def strife_targets_08053454(state: GameState, officer: int) -> list[int]:
    return _quarrel_targets_08053224(state, officer) if not siege_0805bb6c(state, officer) and capable_0804d9ec(state, officer, STRIFE) else []


def chain_targets_080558fc(state: GameState, officer: int) -> list[int]:
    return _quarrel_targets_08053224(state, officer) if lake_0803ef78(state) and capable_0804d9ec(state, officer, CHAIN) else []


def confusion_targets_08052d90(state: GameState, officer: int) -> list[int]:
    if castle_0803f000(state) or lake_0803ef78(state) or not capable_0804d9ec(state, officer, CONFUSION):
        return []
    return [enemy for enemy in enemies_0804d658(state, officer, True) if not burning_0805c614(state, enemy)]


def thunder_08055cbc(state: GameState, officer: int) -> bool:
    if castle_0803f000(state):
        return False
    return forced_0200fd60(state) or city_work(state)[0x0D] == 4 and bool(rested_0804dc50(state, officer, THUNDER))


def false_report_08056388(state: GameState, officer: int) -> bool:
    """In a siege with helpers on the other side whose home city still stands."""
    mode = commands._gba_unit_mode_0805bc24(state, officer)
    if not castle_0803f000(state) or mode not in (0, 3) or not capable_0804d9ec(state, officer, LIE):
        return False
    helpers = [commands._gba_battle_head_0803fe9c(state, (mode + more) % 6) for more in (4, 5)]
    if all(head == NOBODY or not commands._gba_on_map_0805bd98(state, head) for head in helpers):
        return False
    return any(at_home_0805cb4c(state, head) for head in helpers)


def _lie_targets(state: GameState, officer: int) -> list[int]:
    """``0x080564B0``."""
    return [enemy for enemy in _enemies(state, officer) if commands._gba_unit_mode_0805bc24(state, enemy) not in (0, 3) and at_home_0805cb4c(state, enemy)]


def set_fire_08054f10(state: GameState, officer: int, x: int, y: int) -> int:
    """``0x08054F10``: 火計 on a neighbour cell."""
    spend_all_0805c194(state, officer)
    who = occupant_0803df98(state, x, y)
    ground = 9 if lake_0803ef78(state) else rom_tables.u8(0x081E3AE2 + low_codes(state)[x + 20 * y])
    chance = 0
    if ground and who == NOBODY:
        wits = max(wits_08006bac(state, member) for member in capable_0804d9ec(state, officer, FIRE))
        chance = commands._gba_floor_byte_08071238(10 * ground + wits, 0x64)
    elif ground:
        spirit = best_wits_0805bf44(state, who) + training_0805aee8(state, who) + morale_0805af48(state, who)
        chance = commands._gba_floor_byte_08071238(10 * ground, spirit // 3)
    tire_0805b88c(state, officer, 1)
    burns = brushwood_0803e518(state, x, y)
    if burns:
        battle_contact._battle_fire_arrow_marker_spread_0802a6d0(state)
    elif rng.chance(chance):
        burns = True
        battle_contact.gba_battle_ordinary_fire_ignite_0802a674(state, x, y)
    if burns:
        battle_say(state, 0x1F4A, officer)
        if who != NOBODY and apart_0805c68c(state, who, officer):
            cheer_0805afec(state, officer, 3)
        tire_0805b88c(state, officer, 1)
        battle_loop._battle_everyturn_fire_spread_0803369c(state, x, y, True)
    else:
        battle_say(state, 0x1F4B, officer)
    return 0


def rockfall_080549a0(state: GameState, officer: int, direction: int, way: int) -> int:
    """``0x080549A0``: 落石 down the wall (``way`` 1, ``0x080544E0``) or the slope (2, ``0x080546C0``)."""
    casters = rested_0804dc50(state, officer, ROCK)
    exhaust_0805b298(state, casters[rng.rand(len(casters))], 0x32)
    if way == 1:
        x, y, _ground = look_0803f7f0(state, *cell_0805a780(state, officer), direction)
        _down_the_wall_08054278(state, x, y, officer)
        tire_0805b88c(state, officer, 3)
    else:
        _down_the_slope_080546c0(state, officer, direction)
    spend_all_0805c194(state, officer)
    return 0


def _struck(state: GameState, who: int, men: int, morale: int) -> None:
    """``0x080378D4`` with the number, ``0x0805AD9C`` and ``0x0805AFA8``."""
    battle_loss_080378d4(state, who, min(men, men_0805acf8(state, who)), '落石')
    lose_men_0805ad9c(state, who, men)
    dishearten_0805afa8(state, who, morale)


def _stone_hits(state: GameState, officer: int, who: int, reward: int) -> None:
    battle_numbers_080375e4(state, ((who, men_0805acf8(state, who)),), left=True)
    _consume_presenter_wait_0807f5f0()  # 0x08037880
    if apart_0805c68c(state, who, officer):
        cheer_0805afec(state, officer, reward)
        if not men_0805acf8(state, who):
            taken_0805e788(state, who, commands._gba_unit_mode_0805bc24(state, officer), 1, 0)
            return
    _hurt_08053e98(state, who)


def _down_the_wall_08054278(state: GameState, x: int, y: int, officer: int) -> None:
    while True:
        battle_init.draw_cell_08035e50(state, x, y)
        x, y, ground = look_0803f7f0(state, x, y, 4)
        who = occupant_0803df98(state, x, y)
        if ground not in (0x0C, 0x0D, 0x0F) or who != NOBODY:
            break
    if who == NOBODY:
        return
    on_bridge = ground_0805c470(state, who) == 0x0F
    _struck(state, who, men_0805acf8(state, who) * (20 if on_bridge else 15) // 100 + 100, 5)
    x, y, _ground = look_0803f7f0(state, x, y, 4)
    if occupant_0803df98(state, x, y) == NOBODY and on_bridge:
        occupy_0803e078(state, who, False)
        place_0805a7c4(state, who, x, y)
        occupy_0803e078(state, who, True)
    _stone_hits(state, officer, who, 3)


def _down_the_slope_080546c0(state: GameState, officer: int, direction: int) -> None:
    x, y, _ground = step_0803f7b8(state, *cell_0805a780(state, officer), direction)
    who = NOBODY
    while who == NOBODY:
        ways = ways_down_0804dec8(state, x, y)
        if not ways:
            break
        battle_init.draw_cell_08035e50(state, x, y)
        x, y = ways[0]
        who = occupant_0803df98(state, x, y)
    tire_0805b88c(state, officer, 1)
    if who == NOBODY:
        return
    tire_0805b88c(state, officer, 4)
    _struck(state, who, men_0805acf8(state, who) * 12 * distance_0802cb60(state, officer, who) // 100 + 100, 10)
    _stone_hits(state, officer, who, 5)


def _hurt_08053e98(state: GameState, unit: int) -> None:
    """One officer of the unit in twenty is hurt by the stone."""
    if rng.chance(0x5F):
        return
    officers = [NOBODY if commands._gba_wound_08007d5c(state, member) else member for member in crew_of(state, unit)]
    if all(officer == NOBODY for officer in officers):
        return
    officers += [NOBODY] * (3 - len(officers))
    for _ in range(50):
        one, two = rng.rand(3), rng.rand(3)
        officers[one], officers[two] = officers[two], officers[one]
    officer = next(officer for officer in officers if officer != NOBODY)
    roll = rng.rand(100)
    hurt = 1 if roll <= 0x3B else 2 if roll <= 0x5E else 3 if roll <= 0x62 else 4
    exhaust_0805b298(state, officer, 7 * hurt)
    commands._gba_set_wound_08007d8c(state, officer, 2 * hurt - 1)
    battle_box_080b1444(state, battle_text_0807f5b0(
        rom_tables.u32(0x081E4950 + 4 * (hurt > 2)), commands._gba_visit_officer_name(state, officer), battle_text_0807f5b0(0x081E1B04)))


def friendly_fire_08053610(state: GameState, officer: int, target: int) -> int:
    """``0x08053610``: 同討, the enemy attacks a comrade beside him."""
    spend_all_0805c194(state, officer)
    caster = _wisest(state, capable_0804d9ec(state, officer, STRIFE))
    level = commands._gba_global_climate_08070ce4(state) + human_0805c5dc(state, officer)
    spirit = (training_0805aee8(state, target) + morale_0805af48(state, target)) // (5 - level)
    if not rng.chance(commands._gba_floor_byte_08071238(wits_08006bac(state, caster) + 0x32, best_wits_0805bf44(state, target) + spirit)):
        tire_0805b88c(state, officer, 1)
        battle_say(state, 0x1F4F, caster)
        return 0
    tire_0805b88c(state, officer, 3)
    victim = next((unit for unit in friends_0804d5a8(state, target, True) if not siege_0805bb6c(state, unit)), NOBODY)
    if victim == NOBODY:
        return 0
    before = men_0805acf8(state, target), men_0805acf8(state, victim)
    for _ in range(rng.rand(5) + 3):
        battle_contact.gba_battle_mutual_damage_resolver(state, target, victim, battle_contact.GBA_BATTLE_ATTACK_MODE_REPEAT_INJURY)
        if not men_0805acf8(state, target) or not men_0805acf8(state, victim):
            break
    battle_numbers_080375e4(
        state, ((target, before[0] - men_0805acf8(state, target)), (victim, before[1] - men_0805acf8(state, victim))), attack=(target, victim))
    _consume_presenter_wait_0807f5f0()  # 0x080375E4
    battle_numbers_080375e4(state, ((target, men_0805acf8(state, target)), (victim, men_0805acf8(state, victim))), left=True)
    _consume_presenter_wait_0807f5f0()  # 0x080377D8
    battle_say(state, 0x1F4C, caster)
    battle_say(state, 0x1F4D, target)
    cheer_0805afec(state, officer, 3)
    dishearten_0805afa8(state, target, 5)
    dishearten_0805afa8(state, victim, 5)
    if not men_0805acf8(state, target):
        taken_0805e788(state, target, commands._gba_unit_mode_0805bc24(state, officer), 1, 0)
    return 0


def confuse_08053094(state: GameState, officer: int, target: int) -> int:
    """``0x08053094``: 混乱."""
    spend_all_0805c194(state, officer)
    caster = _wisest(state, capable_0804d9ec(state, officer, CONFUSION))
    wits = best_wits_0805bf44(state, target) // (2 if human_0805c5dc(state, target) and commands._gba_global_climate_08070ce4(state) == 2 else 1)
    spirit = (training_0805aee8(state, target) + morale_0805af48(state, target)) // 5
    if rng.chance(commands._gba_floor_byte_08071238(wits_08006bac(state, caster) * 3 // 2, wits + spirit)):
        battle_say(state, 0x1F4E, caster)
        cheer_0805afec(state, officer, 3)
        dishearten_0805afa8(state, target, 2)
        battle_init.put_status_0805c21c(state, target, CONFUSED, True)
        tire_0805b88c(state, officer, 3)
        battle_init.draw_unit_08035e90(state, target)
    else:
        battle_say(state, 0x1F4F, caster)
        tire_0805b88c(state, officer, 1)
    return 0


def chain_08055b3c(state: GameState, officer: int, target: int) -> int:
    """``0x08055B3C``: 連環, the ship and those beside it are chained."""
    spend_all_0805c194(state, officer)
    caster = _wisest(state, capable_0804d9ec(state, officer, CHAIN))
    own = 2 * wits_08006bac(state, caster) + training_0805aee8(state, officer) + morale_0805af48(state, officer)
    if rng.chance(max(0, own - 2 * best_wits_0805bf44(state, target) - training_0805aee8(state, target) - morale_0805af48(state, target))):
        tire_0805b88c(state, officer, 3)
        battle_say(state, 0x1F52, caster)
        battle_say(state, 0x1F54, target)
        cheer_0805afec(state, officer, 4)
        dishearten_0805afa8(state, target, 3)
        battle_init.put_status_0805c21c(state, target, CHAIN_HEAD, True)
        battle_init.put_status_0805c21c(state, target, CHAINED, True)
        battle_init.draw_unit_08035e90(state, target)
        for friend in friends_0804d5a8(state, target, True):
            battle_init.put_status_0805c21c(state, friend, CHAINED, True)
            battle_init.draw_unit_08035e90(state, friend)
    else:
        tire_0805b88c(state, officer, 1)
        battle_say(state, 0x1F53, caster)
    return 0


def false_report_08056858(state: GameState, officer: int, target: int) -> int:
    """``0x08056858``: 虚報, a helper hears that his home is attacked and leaves."""
    rng.rand(2)  # on which side the portrait stands
    battle_say(state, 0x1F79, target, wait=3, speaker=_soldier())
    caster = _wisest(state, capable_0804d9ec(state, officer, LIE), later=True)
    doubt = _calm(state, target) + (8 * commands._gba_global_climate_08070ce4(state) if human_0805c5dc(state, officer) else 0)
    if rng.chance(commands._gba_floor_byte_08071238(wits_08006bac(state, caster), doubt)):
        mode = commands._gba_unit_mode_0805bc24(state, target)
        fooled = cached_human_080401f4(state, mode)
        everybody = rng.chance(0x0A)
        battle_say(state, 0x1F7A, target, primary_08040110(state, side_0805bd18(state, target)))
        for unit in commands._gba_battle_ring(state, mode) if everybody else [target]:
            officers = crew(state, unit)
            battle_ending._arrive_080572a0(state, officers, [True] * len(officers), commands._gba_officer_city_byte_08006dc8(state, unit), True)
        battle_say(state, 0x1F7C, caster)
        tire_0805b88c(state, officer, 0x0A if everybody else 5)
        if fooled:
            battle_box_080b1444(state, battle_text_0807f5b0(0x081E49E4))
    else:
        battle_say(state, 0x1F7B, target)
        battle_say(state, 0x1F7D, caster, target)
        tire_0805b88c(state, officer, 1)
    spend_all_0805c194(state, officer)
    return 0


def _changes_sky_080550f4(state: GameState, officer: int, skill: int) -> tuple[int, bool]:
    """The caster loses his stamina down to 50; ``(caster, success)``."""
    spend_all_0805c194(state, officer)
    caster = _wisest(state, rested_0804dc50(state, officer, skill), later=True)
    chance = 100 if forced_0200fd60(state) else commands._gba_floor_byte_08071238(wits_08006bac(state, caster), 0x0A)
    put(state, caster, 0x17, 0x32, 1)
    return caster, rng.chance(chance)


def _sky_changed(state: GameState, message: int, caster: int, flag: int, counter: int) -> None:
    """The fire answers at once; the new weather or wind (``0x0803FDCC``, ``0x0803FE0C``) stays for a while."""
    battle_loop.gba_battle_everyturn_fire_step_080338fc(state)
    battle_say(state, message, caster)
    put_city(state, 0x12, bytes((city_work(state)[0x12] | flag,)))
    put_city(state, counter, b'\0')


def change_weather_08055464(state: GameState, officer: int, weather: int) -> int:
    """``0x08055464``: 天候; 1 when it worked."""
    caster, works = _changes_sky_080550f4(state, officer, WEATHER)
    if works:
        tire_0805b88c(state, officer, 3)
        put_city(state, 0x0D, bytes((weather,)))
        commands._gba_keep_lines(state, (panel_text('battle_weather', f'天候 {commands.GBA_BATTLE_WEATHER_NAMES[weather]}'),))  # 0x0805541A
        _sky_changed(state, 0x1F6A, caster, 0x40, 0x0E)
    else:
        tire_0805b88c(state, officer, 1)
        battle_say(state, 0x1F6B, caster)
    return int(works)


def change_wind_08055798(state: GameState, officer: int, wind: int) -> int:
    """``0x08055798``: 風; ``wind`` 6 is a calm.  1 when it worked."""
    caster, works = _changes_sky_080550f4(state, officer, WIND)
    if works:
        tire_0805b88c(state, officer, 3)
        for sides in (4,) + (3,) * 28 + (4, 3) * 100:  # the trembling picture 0x08039F60
            rng.rand(sides)
        if wind == 6:
            commands._gba_battle_put_0200f450(state, 4, b'\x02')
        else:
            commands._gba_battle_put_0200f450(state, 3, bytes((wind, 1)))
        commands._gba_keep_lines(state, (panel_text('battle_wind', f'風向き {battle_contact.battle_wind_0803d2a4(state)}'),))  # 0x0805574C
        _sky_changed(state, 0x1F6D, caster, 0x80, 0x0F)
    else:
        tire_0805b88c(state, officer, 1)
        battle_say(state, 0x1F6E, caster)
    return int(works)


def thunder_080562d4(state: GameState, officer: int) -> None:
    """``0x080562D4``: 落雷 on an enemy, a comrade or the unit itself."""
    spend_all_0805c194(state, officer)
    put(state, _wisest(state, rested_0804dc50(state, officer, THUNDER), later=True), 0x17, 0x32, 1)
    roll = rng.rand(100)
    who = officer
    if roll > 9:
        side = side_0805bd18(state, officer) if roll <= 0x1D else side_0805bd18(state, officer) ^ 1
        stands = [unit for x, y in GBA_BATTLE_MAP_CELLS if (unit := occupant_0803df98(state, x, y)) != NOBODY and side_0805bd18(state, unit) == side]
        for place, unit in enumerate(stands):  # 0x08055D24 lists them without an end
            commands._gba_write_candidate_half_020106a8(state, place, unit)
        # 0x08055EA0, 0x08055ED2: with nobody on that side it is the number that an earlier list left there
        who = commands._gba_read_candidate_half_020106a8(state, rng.rand(len(stands)))
    men = men_0805acf8(state, who)
    battle_loss_080378d4(state, who, men * 0x5A // 100, '落雷')
    put(state, who, 0x12, men * 10 // 100)
    battle_numbers_080375e4(state, ((who, men * 10 // 100),), left=True)
    _consume_presenter_wait_0807f5f0()
    names = ''
    for count, member in enumerate(crew_of(state, who), 1):
        put(state, member, 0x17, commands._gba_floor_byte_08071238(stamina_0805b0b4(state, member), 0x23) + 1, 1)
        commands._gba_set_wound_08007d8c(state, member, 7)
        if not commands._gba_leads_unit_0805a708(state, member):
            names += battle_text_0807f5b0(0x080E1908) + (battle_text_0807f5b0(0x080E190C) if count == 3 else '')
        names += commands._gba_visit_officer_name(state, member)
    battle_box_080b1444(state, battle_text_0807f5b0(0x081E49C8, names, battle_text_0807f5b0(0x081E1B04)))
    side = side_0805bd18(state, who)
    food = commands._gba_battle_supply(state, side, 0x2E)
    if supplies_0805c0dc(state, who) and food:
        commands._gba_battle_supply_put_0803d800(state, side, 0x2E, food >> 1)
        battle_box_080b1444(state, battle_text_0807f5b0(
            rom_tables.u32(0x081E49E0), cached_name_080406f0(state, 3 if side else 0), battle_text_0807f5b0(0x081E1AC4)))
    dishearten_0805afa8(state, who, 10)
    if side == side_0805bd18(state, officer):
        dishearten_0805afa8(state, officer, 5)
        tire_0805b88c(state, officer, 5)
    else:
        cheer_0805afec(state, officer, 5)
        tire_0805b88c(state, officer, 0x0A)
