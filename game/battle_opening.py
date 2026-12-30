"""The opening of a battle on the map: ``0x0804AA38``, the move into the castle ``0x0804A894`` and the sortie ``0x0804BAC4``.

Both sides take their start cells, the defenders of a field battle set their traps and the attackers look for them.
A side led by a player is asked for every cell through the console of ``commands.gba_player_console``; units that
the player has handed over, and every other side, follow the rules of the computer.
"""
from __future__ import annotations

import itertools
from typing import Any

from ..game import commands
from . import battle_contact, battle_init, battle_loop, battle_move, battle_records, rom_tables
from .battle_records import (
    cached_human_080401f4, castle_0803f000, commanded, hundreds_0802dfd4, lake_0803ef78, officers_08040ac0, primary_08040110,
    side_hundreds_0802e094, units_08040834)

from .battle_route import gba_battle_project_neighbor, gba_battle_route_direction_order
from .battle_terrain import GBA_BATTLE_MAP_CELLS, gba_battle_hex_distance
from .rom_rng import rng
from .rom_text import form_text, join_texts, panel_text
from .structures import EWRAM

NONE = 0xFFFF
GOLD, FOOD = (0x2A, 0x12), (0x2E, 0x14)  # offsets in 0x0200F3EC (side 0) and in the city record
HORSES, CROSSBOWS, STRONG_BOWS, AUTO_BOWS = 1, 2, 3, 4
STORE_OF_ARMS = {HORSES: 0x1C, CROSSBOWS: 0x16, STRONG_BOWS: 0x18, AUTO_BOWS: 0x1A}
CELLS = tuple(x + 20 * y for x, y in GBA_BATTLE_MAP_CELLS)

_text, _name = commands._gba_visit_text, commands._gba_visit_officer_name
_ring = commands._gba_battle_ring


def _half(raw: bytes, at: int) -> int:
    return raw[at] | raw[at + 1] << 8


def _text_at(pointer: int) -> str:
    return _text(rom_tables.u32(pointer))


def _ask_cell(state: Any, question: str, cells: tuple[int, ...], addr: int, side: int) -> int:
    """The map cursor of one side; nothing in the opening can be left."""
    from . import battle_player
    return battle_player.ask_cell_080bc7cc(state, question, cells, addr, can_leave=False, side=side)


def _strategists_08040748(state: Any, mode: int) -> list[int]:
    """``0x08040748``: the officers of the main army whose role is strategist (2)."""
    return [
        officer for officer in officers_08040ac0(state, mode, True)
        if commands._gba_role_080071e0(state, officer) == 2
    ]


# ---- start cells

def _road_0803fad0(city: int, neighbour: int) -> int:
    """``0x0803FAD0``: which of the six roads of the city leads to the neighbour, or 0xFF."""
    return next((slot for slot in range(6) if commands._gba_neighbor_byte_080aaacc(city, slot) == neighbour), 0xFF)


def may_stand_0803dafc(state: Any, x: int, y: int, officer: int) -> bool:
    """``0x0803DAFC``: nothing burns, nobody stands there, no horsemen on the low code 0x0A, and the ground belongs to the mode of the unit."""
    if battle_records.fire_0803e8ec(state, x, y) or battle_records.occupant_0803df98(state, x, y) != NONE:
        return False
    if battle_records.ground_0803ec88(state, x, y) == 0x0A and battle_records.horsemen_0805ba64(state, officer):
        return False
    ground, mode = battle_records.raw_code(state, x, y), commands._gba_unit_mode_0805bc24(state, officer)
    if battle_records.castle_0803f000(state):
        return mode < 6 and ground in ((0, 0x0B), (1,), (1,), (2,), (3,), (3,))[mode]
    if mode == 0:
        return ground == 6
    return ground == _road_0803fad0(battle_records.city_0200f457(state), commands._gba_officer_city_byte_08006dc8(state, officer))


def may_start_0803dcb4(state: Any, x: int, y: int, officer: int) -> bool:
    """``0x0803DCB4``: ``0x0803DAFC`` for the cell, and for a siege engine also for its second one."""
    if battle_records.siege_0805bb6c(state, officer):
        x2, y2, ground = battle_records.step_0803f7b8(state, x, y, battle_records.engine_way(state))
        if ground == 0 or not may_stand_0803dafc(state, x2, y2, officer):
            return False
    return may_stand_0803dafc(state, x, y, officer)


def _cells_for(state: Any, officer: int) -> tuple[int, ...]:
    """The cells ``x + 20 * y`` of the map where ``0x0803DCB4`` lets the unit start; ``0x08047990`` marks them in a grid."""
    return tuple(cell for cell in CELLS if may_start_0803dcb4(state, cell % 20, cell // 20, officer))


def start_cells_0803dd7c(state: Any, officer: int) -> tuple[int, ...]:
    """``0x0803DD7C`` counts the start cells; nobody has none."""
    return () if officer == NONE else _cells_for(state, officer)


def _far_0802d028(x: int, y: int, cells: tuple[int, ...]) -> int:
    """``0x0802D028``: the distance to the nearest of the cells; an equal one asks ``0x08071468(50)``, whatever the answer."""
    nearest = 0xFF
    for cell in cells:
        distance = gba_battle_hex_distance(x, y, cell % 20, cell // 20)
        if distance < nearest:
            nearest = distance
        elif distance == nearest:
            rng.chance(50)
    return nearest


def _near_the_enemy_08047a58(state: Any, officer: int, bias: int) -> tuple[int, int]:
    """``0x08047A58``: in the castle the cell nearest to where the other main army could start; with ``bias`` the garrison keeps to the low code 0x0A."""
    others = _cells_for(state, commands._gba_battle_head_0803fe9c(state, 0 if battle_records.side_0805bd18(state, officer) else 3))
    garrison = commands._gba_unit_mode_0805bc24(state, officer) == 0
    best, place, grid = 0xFFFF, (0, 0), battle_move.way_0200f03c(state)
    for x, y in (cell[::-1] for cell in (divmod(cell, 20) for cell in CELLS)):
        if not may_start_0803dcb4(state, x, y, officer):
            grid[x + 20 * y] = NONE
            continue
        score = 2 * _far_0802d028(x, y, others) + rng.rand(5)
        if not (garrison and battle_records.raw_code(state, x, y) == 0x0B):  # 0x08047944
            score += 4
        if garrison and bias and battle_records.ground_0803ec88(state, x, y) != 0x0A:
            score = 0xFFFF
        grid[x + 20 * y] = score
        if score < best:
            best, place = score, (x, y)
    return place


def _away_from_the_leader_08047cd4(state: Any, officer: int) -> tuple[int, int]:
    """``0x08047CD4``: the cell farthest from where the first unit of the defenders could start."""
    others = _cells_for(state, commands._gba_battle_head_0803fe9c(state, 0))
    best, place, grid = 0, (0, 0), battle_move.way_0200f03c(state)
    for x, y in (cell[::-1] for cell in (divmod(cell, 20) for cell in CELLS)):
        if not may_start_0803dcb4(state, x, y, officer):
            grid[x + 20 * y] = 0
            continue
        score = 5 + 2 * _far_0802d028(x, y, others) + rng.rand(5)
        if battle_records.ground_0803ec88(state, x, y) != 0x0A:
            score -= rng.rand(5)
        grid[x + 20 * y] = score
        if score > best:
            best, place = score, (x, y)
    return place


def _anywhere_08047ea8(state: Any, officer: int) -> tuple[int, int]:
    """``0x08047EA8``: cells by chance until one will do."""
    while True:
        x = rng.rand(20)
        y = rng.rand(10 if x & 1 else 11)
        if may_start_0803dcb4(state, x, y, officer):
            return x, y


def _by_rule_08047f40(state: Any, officer: int, bias: int) -> None:
    """``0x08047F40``: the place that the computer takes."""
    if battle_records.castle_0803f000(state):
        x, y = _near_the_enemy_08047a58(state, officer, bias)
    elif (battle_records.pass_0803efbc(state) and commands._gba_unit_mode_0805bc24(state, officer) == 0
          and (battle_records.commander_0805bea8(state, officer) or rng.chance(0x5A))):
        x, y = _away_from_the_leader_08047cd4(state, officer)
    else:
        x, y = _anywhere_08047ea8(state, officer)
    put_unit_08047770(state, x, y, officer)


def _fights_above(state: Any, side: int) -> int:
    """The head of ``0x0804822C``, which ``0x08049100`` repeats: 1 unless the garrison of a castle would rather fight below.

    It does when it is much stronger, when the attackers bring a catapult, when it has neither bows nor anybody who knows
    how to throw rocks (``0x080481D0``), or when its food does not last for nine tenths of the rounds left.
    """
    if side or not battle_records.castle_0803f000(state):
        return 1
    bows = any(battle_records.arms_08040404(state, 0, which) for which in (1, 2, 3))
    if (side_hundreds_0802e094(state, 1, True) * 5 // 2 < hundreds_0802dfd4(state, 0, True)
            or battle_records.arms_08040404(state, 3, 5)
            or not (bows or any(battle_records.capable_0804d9ec(state, unit, 4) for unit in _ring(state, 0)))):
        return 0
    city = battle_records.city_0200f457(state)
    eaters = side_hundreds_0802e094(state, 0, True) + commands.gba_city_soldiers_080a8724(state, city) & 0xFFFF
    lasts = commands._gba_battle_supply(state, 0, FOOD[0]) // (eaters // 3 + 1) & 0xFF
    rounds = 0x1E - battle_records.round_0200f450(state)
    return int(lasts >= rounds * 9 // 10 & 0xFF)


def put_unit_08047770(state: Any, x: int, y: int, officer: int) -> None:
    """``0x08047770``: the unit stands on the cell; the turn of one that ``comes_out_08049100`` is over."""
    battle_records.place_0805a7c4(state, officer, x, y)
    if state.read(0x0200FD22, 2) != bytes(2):  # 0x08047796
        battle_records.mark(state, officer, 0x80, True)
    battle_records.mark(state, officer, 8, True)
    for member in battle_records.crew(state, officer):
        if not commands._gba_unit_bit_08007ab4(state, member, 0x80):
            battle_records.put(state, member, 0x17, battle_records.fitness_08007e10(state, member), 1)  # 0x0805B2E4
        commands._gba_set_unit_bits_08007af4(state, member, 0x80)
    if commands._gba_is_ruler_08009040(state, officer):
        commander = primary_08040110(state, battle_records.side_0805bd18(state, officer))
        if commander != officer:
            if commander != NONE:
                battle_records.chief_0805bf08(state, commander, False)
            battle_records.chief_0805bf08(state, officer, True)
    battle_records.occupy_0803e078(state, officer, True)


def place_unit_0804787c(state: Any, officer_id: int, first: int) -> None:
    """``0x0804787C``: the player puts one unit on a start cell; ``first`` only moves the cursor of the GBA."""
    question = _text_at(0x081E46B0) % (_name(state, officer_id), _text(0x081E1AD4))
    side = 1 if commands._gba_unit_mode_0805bc24(state, officer_id) > 2 else 0
    cell = _ask_cell(state, question, start_cells_0803dd7c(state, officer_id), 0x080478D0, side)
    put_unit_08047770(state, cell % 20, cell // 20, officer_id)


def _place_08047fcc(state: Any, root: int, bias: int, first: int) -> None:
    """``0x08047FCC``: the player's question, or the rule ``0x08047F40``."""
    if commanded(state, root):
        place_unit_0804787c(state, root, first)
    else:
        _by_rule_08047f40(state, root, bias)


def deploy_side_0804822c(state: Any, side: int) -> tuple[int, ...]:
    """``0x0804822C``: every unit of the main army takes its place; in the field one of them keeps the food."""
    mode = 3 if side else 0
    bias = _fights_above(state, side)
    ring = _ring(state, mode)
    for index, root in enumerate(ring):
        _place_08047fcc(state, root, bias, int(index == 0))
    if not castle_0803f000(state):
        if len(ring) == 1:
            battle_records.mark(state, ring[0], 0x40, True)  # 0x0805C08C
        elif cached_human_080401f4(state, mode) and not battle_records.delegated_0805be20(state, ring[0]):
            food_keeper_0804802c(state, side)
        else:
            battle_loop._battle_auto_food_carrier_080480e4(state, mode)
    return tuple(ring)


def food_keeper_0804802c(state: Any, side: int) -> None:
    """``0x0804802C``: the player names the unit that carries the food."""
    mode = 3 if side else 0
    commands._gba_battle_put_0200f450(state, 2, bytes((mode,)))
    keepers = {cell: root for cell in CELLS if (root := battle_records.occupant_0803df98(state, cell % 20, cell // 20)) != NONE
               and commands._gba_unit_mode_0805bc24(state, root) == mode}
    cell = _ask_cell(state, _text(0x081E46B4), tuple(keepers), 0x0804807C, side)
    battle_records.mark(state, keepers[cell], 0x40, True)  # 0x0805C08C


def late_units_08049100(state: Any, side: int) -> None:
    """``0x08049100``: the units of the main army that are not on the map yet, as long as there is room."""
    bias, first = _fights_above(state, side), 1
    for root in _ring(state, 3 if side else 0):
        if commands._gba_on_map_0805bd98(state, root):
            continue
        if not start_cells_0803dd7c(state, root):
            break
        _place_08047fcc(state, root, bias, first)
        first = 0


def comes_out_08049100(state: Any) -> None:
    """``0x080277C6`` and ``0x0804BAA6``: ``*0x0200FD22`` ends the turn of the defenders that come onto the map now."""
    state.write(0x0200FD22, b'\x01\x00')
    late_units_08049100(state, 0)
    state.write(0x0200FD22, bytes(2))


# ---- traps of a field battle

def _pits(state: Any, at: int = 0x32) -> list[int]:
    """The five slots of ``0x0803E1F4``: the pits at ``+0x32``, those the attackers have found at ``+0x3C``."""
    work = battle_records.city_work(state)
    return [work[slot] + 20 * work[slot + 1] for slot in range(at, at + 10, 2) if work[slot] != 0xFF]


def _trap_cell_0803e63c(state: Any, cell: int) -> bool:
    """``0x0803E63C``: the ground in front of the attackers, without a pit, on low terrain 1, 2, 3 or 6."""
    x, y = cell % 20, cell // 20
    return (battle_records.raw_code(state, x, y) == 7 and not battle_records.pit_0803e398(state, x, y)
            and battle_records.ground_0803ec88(state, x, y) in (1, 2, 3, 6))


def _barred_from_traps_0801e1e0(state: Any, officer: int) -> bool:
    """``0x0801E1E0``: the officer with profile key 0x26 while he serves the house of family 0x0E or key 0x69."""
    lord = commands.gba_officer_force_valid_word_08009000(state, officer)
    if commands.gba_profile_value_080082ac(state, officer) != 0x26 or lord == NONE:
        return False
    if (commands._gba_family_0800827c(state, lord) != 0x0E
            and commands.gba_profile_value_080082ac(state, lord) != 0x69):
        return False
    if state.memory[0x02013A82 - EWRAM] & 1 != 0:
        return True
    return state.scenario_id < rom_tables.SCENARIO_COUNT and rom_tables.u32(0x081E2440 + 4 * state.scenario_id) != 0


def traps_08048c60(state: Any, brushwood: int) -> None:
    """``0x08048C60``: the defenders dig pits (0) or lay brushwood (1), but only one of them in a battle."""
    if castle_0803f000(state) or lake_0803ef78(state) or _pits(state):
        return
    listed = _strategists_08040748(state, 0)
    scores = [commands._gba_officer_field_08008b60(state, officer, 2) for officer in listed]
    for officer in (listed[index] for index in commands.gba_comb_order_0800bad0(scores)):
        wits = commands.gba_officer_effective_intelligence_08006bac(state, officer)
        if rng.chance(wits >> 1) and not _barred_from_traps_0801e1e0(state, officer):
            (brushwood_08048bc4 if brushwood else pits_08048898)(state, officer)
            return


def _offered(state: Any, officer: int, message: int, question: int, addr: int) -> bool:
    """The officer's proposal, and the player's yes or no to it."""
    battle_contact.battle_say(state, message, officer, officer)
    return commands._gba_player_agrees_080b00d8(_text(question), addr)


def pits_08048898(state: Any, officer: int) -> None:
    """``0x08048898``: two to five pits, by the wits of the officer who proposes them."""
    asked = commanded(state, officer)
    if asked and not _offered(state, officer, 0x1F40, 0x081E46DC, 0x080488E6):
        return
    wits = commands.gba_officer_effective_intelligence_08006bac(state, officer)
    count = 5 if wits == 0x64 else 4 if wits > 0x61 else 3 if wits > 0x5D else 2
    if not asked:
        dig_by_rule_080485b0(state, count)
        return
    for left in range(count, 0, -1):  # 0x080484F8
        question = _text_at(0x081E46D8) % _text_at(0x081F6E10 + 4 * left)
        cells = tuple(cell for cell in CELLS if _trap_cell_0803e63c(state, cell))
        cell = _ask_cell(state, question, cells, 0x08048544, 0)
        battle_records.put_pit_0803e3fc(state, cell % 20, cell // 20, True)


def brushwood_08048bc4(state: Any, officer: int) -> None:
    """``0x08048BC4``: brushwood soaked in oil on one cell."""
    if not commanded(state, officer):
        cell = _brushwood_cell_08048b24(state)
    elif _offered(state, officer, 0x1F41, 0x081E46F8, 0x08048C10):
        cells = tuple(cell for cell in CELLS if _trap_cell_0803e63c(state, cell))
        cell = _ask_cell(state, _text_at(0x081E46F4), cells, 0x08048A56, 0)
        battle_contact._consume_presenter_wait_0807f5f0(0x0807F6E4)  # 0x08048AFA
    else:
        return
    battle_records.lay_brushwood_0803e5d0(state, cell % 20, cell // 20, True)
    if commanded(state, officer):
        commands._gba_result_delay_0807f768(state, 2)


def search_0804900c(state: Any) -> None:
    """``0x0804900C``: one strategist of the player's attacking army looks for the pits."""
    ring = _ring(state, 3)
    if not ring or not commanded(state, ring[0]) or not _pits(state):
        return
    if battle_records.city_work(state)[0x13] & 1:
        return
    for officer in _strategists_08040748(state, 3):
        wits = commands.gba_officer_effective_intelligence_08006bac(state, officer)
        if rng.chance(wits - 0x14) and not _barred_from_traps_0801e1e0(state, officer):
            _report_pits_08048fe4(state, officer, wits)
            return


def _report_pits_08048fe4(state: Any, officer: int, wits: int) -> None:
    """``0x08048E44`` finds nine pits in ten, some of them one cell off; ``0x08048F0C`` shows what he found."""
    for pit in _pits(state):
        if rng.chance(0x5A):
            _suspects_a_cell_08048d28(state, pit % 20, pit // 20, wits)
    found = _pits(state, 0x3C)
    if not found:
        battle_contact.battle_say(state, 0x1F43, officer, officer)
        return
    battle_contact.battle_say(state, 0x1F42, officer, officer)
    commands._gba_keep_lines(
        state, (_text(0x080DEADC) + ' ' + panel_text('pits', ' '.join(f'({cell % 20},{cell // 20})' for cell in found)),))


def _suspects_a_cell_08048d28(state: Any, x: int, y: int, wits: int) -> None:
    """``0x08048D28``: the pit itself is marked, or a neighbour where the leader of the defenders could have started."""
    suspected = x, y
    if not rng.chance(wits - 10):
        low, head = battle_records.low_codes(state), commands._gba_battle_head_0803fe9c(state, 0)
        beside = (gba_battle_project_neighbor(low, x, y, direction, mode=1) or (x, y) for direction in gba_battle_route_direction_order(rng))
        suspected = next((cell for cell in beside if may_stand_0803dafc(state, *cell, head)), suspected)
    battle_records.suspect_0803e770(state, *suspected, True)


# ---- 0x0804AA38

def _back_to_the_map_0804b774(state: Any) -> None:
    """``0x0804B774``: behind the screen of the sortie the map is read again; only bridges somebody needs are down."""
    battle_init.show_map(state, 0)
    commands._gba_store_terrain_layers_08047140(state)
    battle_move.lower_bridges_08040f20(state, False)
    battle_init.show_map(state, 1)
    battle_init.sum_lights_080bb7c8(state)


def _strength_mark_0802ebcc(state: Any, attackers: int, defenders: int) -> None:
    """``0x0802EBCC``, then ``0x0802EC30``: how the two armies compare, a byte of ``0x081E3668`` at ``0x0200F450+0x1D6``."""
    grade = 0 if attackers >> 1 > defenders else 2 if attackers // 5 < defenders // 7 else 1
    if not cached_human_080401f4(state, 3) and cached_human_080401f4(state, 0):
        grade = 2 - grade
    grade += 3 if castle_0803f000(state) else 6 if lake_0803ef78(state) else 0
    commands._gba_battle_put_0200f450(state, 0x1D6, bytes((rom_tables.u8(0x081E3668 + grade),)))


def music_mark_0802ecd4(state: Any) -> None:
    """``0x0802ECD4`` while a song plays: the songs of a battle never end, so only the calls right after ``0x080B6044`` keep the mark."""
    _strength_mark_0802ebcc(state, *(
        side_hundreds_0802e094(state, side, False) for side in (1, 0)))


def new_work_08047578(state: Any) -> None:
    """``0x08047578``: ``0x0200F450`` when a battle begins: the round 1, the wind, no result, the chiefs of the modes and the grid of the units.

    Units are on the map already only when the battle is carried over from last month (``0x08040C7C``).
    """
    put = commands._gba_battle_put_0200f450
    put(state, 0, bytes((1, 0, 0)))
    direction = rng.rand(6)
    put(state, 3, bytes((direction, rng.rand(3), 0xFF, 0xFF)))
    put(state, 8, bytes(1))
    for mode in range(6):  # 0x080410C0
        head = commands._gba_battle_head_0803fe9c(state, mode)
        chief = NONE if head == NONE else commands.gba_officer_force_valid_word_08009000(state, head)
        put(state, 0x0A + mode * 2, chief.to_bytes(2, 'little'))
    put(state, 0x16, b'\xff' * 440)
    if commands._gba_city_blocked_080aa790(state, battle_records.city_0200f457(state)):
        for mode in range(6):
            for unit in units_08040834(state, mode, True):
                if 0xFF not in battle_records.cell_0805a780(state, unit):
                    battle_records.occupy_0803e078(state, unit, True)
    put(state, 0x1CE, bytes(8))
    put(state, 0x1D8, b'\xff\xff' + bytes(0x1C))


def _weather_and_gate_0804aa94(state: Any, city: int) -> None:
    """``0x0804AAA6``: the weather, the whole gate of the castle or of the pass, and no fire."""
    battle_records.put_city(state, 0x0D, bytes((rng.rand(5),)))
    gate = 0
    if battle_records.castle_0803f000(state):
        gate = commands.GBA_BATTLE_GATE_CAP_TABLE[city]
    elif battle_records.pass_0803efbc(state):
        gate = commands.GBA_BATTLE_GATE_CLASS_CAP_TABLE[battle_records.city_work(state)[0x0C] - 0x16]
    battle_records.put_city(state, 0x11, bytes((gate,)))
    battle_records.put_city(state, 0x46, bytes(0x1C))


def enter_0804aa38(state: Any) -> None:
    """``0x0804AA38``: a new battle, one carried over from last month (``0x080AA790``) or a saved one (flag 0x20)."""
    city = battle_records.city_0200f457(state)
    saved = bool(state.runtime_flags_02013500 & 0x20)
    carried = not saved and commands._gba_city_blocked_080aa790(state, city) != 0
    state.battle_action_gate_0200fd20 = 0
    if carried:
        commands._gba_restore_city_work_080414ec(state, city)
    elif not saved:
        _weather_and_gate_0804aa94(state, city)
    commands._gba_store_terrain_layers_08047140(state)
    if not saved:
        new_work_08047578(state)
    if not saved:
        commands._gba_keep_lines(state, (battle_contact.battle_date_0803d138(state),))  # 0x0804AC00, before the units are placed
        for officer in tuple(commands._gba_season_chain(state, city)):  # 0x08047674
            commands._gba_clear_unit_bits_08007b58(state, officer, 0x80)
    if carried:
        battle_move.lower_bridges_08040f20(state, False)
        if castle_0803f000(state):
            for block, field in (GOLD, FOOD):
                commands._gba_battle_supply_put_0803d800(state, 0, block, commands._gba_city_field(state, city, field))
        for mode in range(6):  # 0x0805CEFC
            for root in _ring(state, mode):
                battle_records.mark(state, root, 0x10, False)  # 0x0805BE58
        music_mark_0802ecd4(state)
        for side in (0, 1):  # 0x08049370
            late_units_08049100(state, side)
        return
    _strength_mark_0802ebcc(state, *(
        hundreds_0802dfd4(state, mode, True) for mode in (3, 0)))
    if saved:
        return
    state.battle.current_selected_officer_id = NONE
    deploy_side_0804822c(state, 0)
    traps_08048c60(state, 0)
    traps_08048c60(state, 1)
    deploy_side_0804822c(state, 1)
    search_0804900c(state)


# ---- packets for the formation editor and 0x080B7FAC

def _packet(
    flags: int, city: int, mode: int, rows: list[list[int]], *, soldiers: int, arms: list[int], engines: tuple[int, int],
    order: int, training: int, officers: int, units: int, listed: int,
) -> bytearray:
    """The 0x48 bytes of ``0x020220E8``; ``arms`` are horses, crossbows, strong and automatic crossbows."""
    packet = bytearray(0x48)
    packet[0:3] = bytes((flags, city, mode))
    packet[4:0x22] = b'\xff' * 0x1E
    for row, officers_of_unit in enumerate(rows):
        for place, officer in enumerate(officers_of_unit):
            packet[4 + row * 6 + place * 2:6 + row * 6 + place * 2] = officer.to_bytes(2, 'little')
    for at, value in zip(range(0x32, 0x3C, 2), (soldiers, *arms)):
        packet[at:at + 2] = (value & NONE).to_bytes(2, 'little')
    packet[0x3C:0x42] = bytes((*engines, order, training, officers, units))
    packet[0x44:0x48] = listed.to_bytes(4, 'little')
    return packet


def _edit_080b8e10(state: Any, packet: bytes) -> int:
    """``0x080B8E10`` in a battle; its callers restore the scene mode ``0x0201CE70`` (``0x08049668``, ``0x0804A0A4``, ``0x0804B77E``)."""
    from ..game import army_editor
    mode = state.gba_battle_scene_mode_0201ce70
    commander = army_editor.edit_army_080b8e10(state, packet)
    state.gba_battle_scene_mode_0201ce70 = mode
    return commander


def _edited(state: Any) -> bytes:
    return state.gba_war_packet_020220e8_raw


def _form_up_080b7fac(state: Any, city: int, mode: int, commander: int, from_city: int, packet: bytes) -> None:
    """``0x080B7FAC`` puts the packet's officers on a mode ring."""
    commands._gba_war_packet_materialize_080b7fac(state, city, mode, commander, from_city, bytes(packet))


def _list_residents(state: Any, city: int, keep: Any) -> list[int]:
    """The officers of a city go into the list ``0x020106A8``, which is then closed up to those who are wanted."""
    listed = commands._gba_city_selector_ids_0800a9e4(state, city, 0x10)
    commands._gba_write_candidate_ids_020106a8(state, listed)
    listed = [officer for officer in listed if keep(officer)]
    commands._gba_write_candidate_ids_020106a8(state, listed)
    return listed


def _city_stocks(state: Any, city: int) -> dict[str, Any]:
    raw = state.get_city(city).gba_runtime_raw_record
    return {
        'soldiers': _half(raw, 0x16), 'arms': [0, *(_half(raw, at) for at in (0x22, 0x24, 0x28))],
        'order': raw[0x1F], 'training': raw[0x20],
    }


def _city_keeps(state: Any, city: int, packet: bytes) -> None:
    """The city keeps the soldiers and crossbows that are left in the packet."""
    raw = state.get_city(city).gba_runtime_raw_record
    commands._gba_sub_city_soldiers_080a8850(state, city, _half(raw, 0x16) - _half(packet, 0x32) & NONE)
    for field, at in ((0x22, 0x36), (0x24, 0x38), (0x28, 0x3A)):
        commands._gba_sub_city_field(state, city, field, _half(raw, field) - _half(packet, at) & NONE)


# ---- 0x0804A894: the defenders go on fighting in the castle

def castle_0804a894(state: Any) -> None:
    """``0x0804A894``: everything starts anew on the map of the castle, with the garrison of the city."""
    city, leader = battle_records.city_0200f457(state), battle_records.cached_08040184(state, 0)
    commands._gba_month_show_080b1540(state, _text_at(0x081E4728) % _name(state, leader), 0x15)
    battle_loop._battle_stage_root_reset_0805ceec(state)
    merged = []
    for block, field in (GOLD, FOOD):
        merged.append((block, commands._gba_add_city_field(state, city, field, commands._gba_battle_supply(state, 0, block))))
    for block, _amount in merged:
        commands._gba_battle_supply_put_0803d800(state, 0, block, 0)
    work = battle_records.city_work(state)
    work[0x10], work[0x11] = 0, commands.GBA_BATTLE_GATE_CAP_TABLE[city]
    for block, amount in merged:
        commands._gba_battle_supply_put_0803d800(state, 0, block, amount)
    commands._gba_battle_put_0200f450(state, 0x16, b'\xff' * 440)
    commands._gba_battle_put_0200f450(state, 5, b'\xff\xff')
    work[0x46:0x62], work[0x32:0x46], work[0x0C] = bytes(0x1C), b'\xff' * 0x14, city
    battle_init.show_map(state, 0)  # 0x0804A97E
    if commands._gba_city_human_080abc04(state, city):  # 0x08049C88
        garrison_by_player_08049394(state)
    else:
        garrison_08049778(state)
    if commanded(state, commands._gba_battle_head_0803fe9c(state, 3)):  # 0x0804A844
        regroup_by_player_08049cb4(state)
        commands._gba_war_siege_engines_080b9ec8(state)
    else:
        engines_0804a720(state)
    commands._gba_store_terrain_layers_08047140(state)
    battle_init.show_map(state, 1)  # 0x0804A992
    _strength_mark_0802ebcc(state, *(
        side_hundreds_0802e094(state, side, True) for side in (1, 0)))
    state.battle.current_selected_officer_id = NONE
    for side in (0, 1):
        deploy_side_0804822c(state, side)
    battle_loop.gba_battle_everyturn_arrival_runner_08034604(state, False)


def garrison_by_player_08049394(state: Any) -> None:
    """``0x08049394``: the player forms the garrison; the governor leads its first unit."""
    city = battle_records.city_0200f457(state)
    record = state.get_city(city)
    _list_residents(state, city, lambda officer: True)
    raw = record.gba_runtime_raw_record
    packet = _packet(
        0x81, city, 0, [[commands._gba_governor_080a827c(state, record.id)]], **_city_stocks(state, city),
        engines=(raw[0x2A], raw[0x2B]), officers=10, units=5, listed=0x020106AA)
    commander = _edit_080b8e10(state, packet)  # 0x0804959E: never 0xFFFF, 0x080B7068 lets nobody go without a commander
    _form_up_080b7fac(state, city, 0, commander, 1, _edited(state))
    _city_keeps(state, city, _edited(state))


def _army_panel_080b9118(state: Any) -> str:
    """``0x080B9118(3, 1)``: the attacker's units outside the map and the engines that are left."""
    lines, units = [], []
    for root in [root for root in _ring(state, 3) if not commands._gba_on_map_0805bd98(state, root)][:5]:
        kind = _text(rom_tables.u32(0x081E1C28 + battle_records.kind_0805ba08(state, root) * 4))
        hundreds = battle_records.men_0805acf8(state, root) // 100
        lines.append(form_text('%s %d %s') % (_name(state, root), hundreds, kind))
        units.append({'officer_id': root, 'men': hundreds * 100})
    work = battle_records.city_work(state)
    return panel_text(
        'army', join_texts('\n', (*lines, commands._gba_engines_left_080b9118(work[0x14], work[0x15]))),
        units=units, amounts={'rams': work[0x14], 'catapults': work[0x15]})


def regroup_by_player_08049cb4(state: Any) -> None:
    """``0x08049CB4``: the player may form his attacking army anew before the siege."""
    leader = battle_records.cached_08040184(state, 3)
    question = _text(0x080DEB44) % (_name(state, leader), _text(0x081E1A88))
    commands._gba_keep_lines(state, (_army_panel_080b9118(state),))
    if not commands._gba_player_agrees_080b00d8(question, 0x08049CEE):
        return
    work = battle_records.city_work(state)
    packet = _packet(
        0x80, 0xFF, 3, [battle_records.crew(state, root) for root in _ring(state, 3)],
        soldiers=hundreds_0802dfd4(state, 3, True), arms=_arms_080404c4(state, 3), engines=(work[0x15], work[0x14]),
        order=commands._gba_weight_080405b4(state, 3, 0), training=commands._gba_weight_080405b4(state, 3, 1),
        officers=10, units=5, listed=0x03000000)
    while (commander := _edit_080b8e10(state, packet)) == NONE:
        continue  # 0x0804A028: nobody in front of a unit has the mark 0x20, it stands with a ruler who helps; the editor opens for ever
    packet = _edited(state)
    for kind, at in ((HORSES, 0x34), (AUTO_BOWS, 0x3A), (STRONG_BOWS, 0x38), (CROSSBOWS, 0x36)):
        work[STORE_OF_ARMS[kind]:STORE_OF_ARMS[kind] + 2] = packet[at:at + 2]
    commands._gba_write_mode_head_0803fed0(state, 3, NONE)
    _form_up_080b7fac(state, battle_records.city_0200f457(state), 3, commander, 0, packet)


def _arms_080404c4(state: Any, mode: int) -> list[int]:
    """``0x080404C4``, ``0x080404EC``, ``0x08040514``, ``0x0804053C``: horses and crossbows that a ring carries."""
    return [
        sum(battle_records.men_0805acf8(state, root) // 100 for root in _ring(state, mode) if battle_records.kind_0805ba08(state, root) == kind) & NONE
        for kind in (HORSES, CROSSBOWS, STRONG_BOWS, AUTO_BOWS)
    ]


# ---- 0x0804BAC4: the garrison comes out

def sortie_0804bac4(state: Any) -> int:
    """``0x0804BAC4`` 出陣: officers of the city join the defenders on the map."""
    city = battle_records.city_0200f457(state)
    officers = len(officers_08040ac0(state, 0, False))
    units = len(units_08040834(state, 0, False))
    refusal = None
    if officers > 9 or units > 4:
        refusal = 0x080DF2F8, 0x081E1AA0
    elif not start_cells_0803dd7c(state, commands._gba_battle_head_0803fe9c(state, 0)):
        refusal = 0x080DF308, 0x081E1A94
    else:
        if not _list_residents(state, city, lambda officer: not commands._gba_unit_bit_08007ab4(state, officer, 0x80)):
            refusal = 0x080DF31C, 0x081E1AB8
    if refusal is not None:
        commands._gba_month_show_080b1540(state, _text(refusal[0]) % _text(refusal[1]), 0xFFFF)
        return 0
    packet = _packet(
        0xE0, city, 0, [], **_city_stocks(state, city), engines=(0, 0), officers=10 - officers, units=5 - units,
        listed=0x020106A8)
    if _edit_080b8e10(state, packet) == NONE:
        _back_to_the_map_0804b774(state)
        return 0
    leader = primary_08040110(state, 0)
    _form_up_080b7fac(state, city, 0, leader, 1, _edited(state))
    _city_keeps(state, city, _edited(state))
    _back_to_the_map_0804b774(state)
    comes_out_08049100(state)
    return 0


# ---- the computer's garrison, army and engines

def _garrison_rate_0804967c(state: Any, officer: int) -> int:
    """``0x0804967D``: leadership, force and half the wits, with a bonus for five skills."""
    lead, force, wits = (commands._gba_officer_field_08008b60(state, officer, kind) for kind in range(3))
    skills = commands._gba_a_word(state, officer, 0x0C)
    return lead + force + (wits >> 1) + sum(
        bonus for bit, bonus in ((0x11, 30), (0x18, 20), (0x12, 20), (0x1A, 10), (0x0E, 15)) if skills >> bit & 1)


def garrison_08049778(state: Any) -> None:
    """``0x08049778``: the computer forms the garrison from the reliable officers of the city."""
    city = battle_records.city_0200f457(state)
    listed = _list_residents(state, city, lambda officer: (
        commands._gba_is_governor_08007b9c(state, officer)
        or commands._gba_is_ruler_08009040(state, officer)
        or commands._gba_loyalty_08006fc8(state, officer) > 0x45))
    stocks = _city_stocks(state, city)
    soldiers, bows = stocks['soldiers'], stocks['arms'][1:]
    units = min(len(listed), soldiers // 50 + 1, 5)
    if len(listed) > 2:
        listed = listed[:1] + commands._gba_sort_by_0800bef4(state, _garrison_rate_0804967c, 1)
    rows = [listed[row:3 * units:units] for row in range(units)]
    packet, used = bytearray(_edited(state)), 0
    packet[4:0x22] = b'\xff' * 0x1E
    for row, officers in enumerate(rows):
        for place, officer in enumerate(officers):
            packet[4 + row * 6 + place * 2:6 + row * 6 + place * 2] = officer.to_bytes(2, 'little')
        share = rom_tables.read(0x081E470D + units + row * 5 - 1, 1)[0]
        troops = min(300, commands.gba_ratio100_080710a0(soldiers - used & NONE, share))
        packet[0x28 + row * 2:0x2A + row * 2] = troops.to_bytes(2, 'little')
        packet[0x22 + row] = _arm_from_stock(bows, troops, (0x22, 0x24, 0x28), state, city) if troops else 0
        used += troops
    packet[0x32:0x34] = (soldiers - used & NONE).to_bytes(2, 'little')
    packet[0x3E], packet[0x3F], packet[0], packet[2] = stocks['order'], stocks['training'], 0, 0
    state.gba_war_packet_020220e8_raw = bytes(packet)
    _form_up_080b7fac(state, city, 0, _half(packet, 4), 1, packet)
    left = _half(state.get_city(city).gba_runtime_raw_record, 0x16) - _half(packet, 0x32)
    commands._gba_sub_city_soldiers_080a8850(state, city, left & NONE)


def _arm_from_stock(bows: list[int], troops: int, takers: tuple = (), state: Any = None, city: int = 0) -> int:
    """The best crossbows that are enough for the whole unit: automatic, strong, plain, or none (0)."""
    for index in (2, 1, 0):
        if bows[index] >= troops:
            bows[index] -= troops
            if takers:
                commands._gba_sub_city_field(state, city, takers[index], troops)
            return CROSSBOWS + index
    return 0


def regroup_0804a0c4(state: Any) -> None:
    """``0x0804A0C4``: the computer spreads the soldiers of its attacking army evenly over the units."""
    ring = _ring(state, 3)
    count, soldiers = len(ring), hundreds_0802dfd4(state, 3, True)
    share = min(soldiers // count, 300)
    first_share = min(share + soldiers - count * share & NONE, 300)
    horses, *bows = _arms_080404c4(state, 3)
    packet, used = bytearray(_edited(state)), 0
    packet[2] = 3
    packet[4:0x22] = b'\xff' * 0x1E
    for row, root in enumerate(ring):
        for place, officer in enumerate(battle_records.crew(state, root)):
            packet[4 + row * 6 + place * 2:6 + row * 6 + place * 2] = officer.to_bytes(2, 'little')
    work = battle_records.city_work(state)
    for row in range(count):
        troops = share if row else first_share
        packet[0x28 + row * 2:0x2A + row * 2] = troops.to_bytes(2, 'little')
        if work[0x15]:
            work[0x15] -= 1  # a catapult is used up here, but the choice below replaces the unit type
        if work[0x14] and count > 1:
            work[0x14] -= 1
            packet[0x22 + row] = 5
        else:
            packet[0x22 + row] = _arm_from_stock(bows, troops)
        used += troops
    for kind, left in ((HORSES, horses), (AUTO_BOWS, bows[2]), (STRONG_BOWS, bows[1]), (CROSSBOWS, bows[0])):
        at = STORE_OF_ARMS[kind]
        work[at:at + 2] = (_half(work, at) + left & NONE).to_bytes(2, 'little')
    packet[0x32:0x34] = (soldiers - used & NONE).to_bytes(2, 'little')
    packet[0x3F] = commands._gba_weight_080405b4(state, 3, 1)
    packet[0x3E] = commands._gba_weight_080405b4(state, 3, 0)
    packet[0] = 0
    state.gba_war_packet_020220e8_raw = bytes(packet)
    commands._gba_write_mode_head_0803fed0(state, 3, NONE)
    home = commands._gba_officer_city_byte_08006dc8(state, ring[0])
    _form_up_080b7fac(state, home, 3, ring[0], 0, packet)


def engines_0804a720(state: Any) -> None:
    """``0x0804A720``: the computer hands out its catapults and rams, or forms a weakened army anew."""
    ring = _ring(state, 3)
    leader = primary_08040110(state, 1)
    if battle_records.men_0805acf8(state, leader) <= 1999 and len(ring) > 1:
        regroup_0804a0c4(state)
        return
    work = battle_records.city_work(state)
    if not work[0x14] and not work[0x15]:
        return
    scores = [{HORSES: 100, 0: 50}.get(battle_records.kind_0805ba08(state, root), 0) for root in ring]
    for place, index in enumerate(commands.gba_comb_order_0800bad0(scores, ascending=False)):
        kind, at = (6, 0x15) if work[0x15] else (5, 0x14)
        if not work[at] or kind == 5 and place <= 2:
            continue
        held = STORE_OF_ARMS.get(battle_records.kind_0805ba08(state, ring[index]))  # 0x0804A630 takes the old arms back
        if held is not None:
            total = _half(work, held) + battle_records.men_0805acf8(state, ring[index]) // 100
            work[held:held + 2] = (total & NONE).to_bytes(2, 'little')
        commands._gba_mark_unit_0805bbac(state, ring[index], kind)
        work[at] -= 1


def dig_by_rule_080485b0(state: Any, count: int) -> None:
    """``0x080485B0``: the computer digs between its commander and the start cells of the attackers."""
    place = battle_records.cell_0805a780(state, primary_08040110(state, 0))
    target = _nearest_start_0802d12c(state, 3, *place)
    scores = battle_move.way_0200f03c(state)
    for cell in CELLS:
        if not _trap_cell_0803e63c(state, cell):
            scores[cell] = NONE
            continue
        x, y = cell % 20, cell // 20
        distance = 2 * gba_battle_hex_distance(x, y, *target) + gba_battle_hex_distance(x, y, *place)
        scores[cell] = commands.gba_mul_div_floor_0807104c(distance & NONE, rng.rand(6) + 10, 10)
    while count:
        cell = min(CELLS, key=scores.__getitem__)
        if scores[cell] == NONE or not _trap_cell_0803e63c(state, cell):
            raise ValueError('0x080485B0 has no cell left for a pit')
        battle_records.put_pit_0803e3fc(state, cell % 20, cell // 20, True)
        scores[cell] = NONE
        count -= 1


def _nearest_start_0802d12c(state: Any, mode: int, x: int, y: int) -> tuple[int, int]:
    """``0x0802D12C``: the start cell of a mode that is nearest to a cell; equal distances are drawn for."""
    best, found = 0xFF, (0xFF, 0xFF)
    head = _ring(state, mode)
    for cell in start_cells_0803dd7c(state, head[0]) if head else ():
        distance = gba_battle_hex_distance(cell % 20, cell // 20, x, y) & 0xFF
        if distance < best or distance == best and rng.chance(0x32):
            best, found = distance, (cell % 20, cell // 20)
    return found


def _brushwood_cell_08048b24(state: Any) -> int:
    """``0x08048B24``: each possible cell is taken with chance 10.

    The table of the map's cells is read on past its end when a whole round has taken none.
    """
    for turn in itertools.count():
        for cell in rom_tables.brushwood_cells(turn):
            if _trap_cell_0803e63c(state, cell) and rng.chance(10):
                return cell
