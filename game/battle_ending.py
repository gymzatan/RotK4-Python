"""How a map battle ends: retreat, negotiation, the castle stage, the last fight, and a battle without a result.

Everything works on the raw records: the officer tables, the city records, ``0x0200F3EC`` and ``0x0200F450``.
``refresh`` then brings the units of the battle engine up to them.  Questions go through the player console of commands.py.
"""
from __future__ import annotations

from typing import Iterable

from ..game import commands
from . import battle_contact, battle_init, battle_move, battle_records, battle_units, rom_tables
from .battle_records import (
    cached_human_080401f4, cached_name_080406f0, castle_0803f000, cell_0805a780, commanded, commander_0805bea8, crew, delegated_0805be20,
    distance_0802cb60, eat_0803dab0, enemies_0804d658, gain_food_0803da58, gain_gold_0803d8a8, half, human_0805c5dc,
    hundreds_0802dfd4, kind_0805ba08, low_codes,
    men_0805acf8, officers_08040ac0, pay_0803d900, primary_08040110, root_0805a6b8,
    side_0805bd18, side_hundreds_0802e094, spend_all_0805c194, supplies_0805c0dc, units_08040834)
from .rom_text import form_text, join_texts, panel_text, spoken_text
from .structures import GameState

NONE = 0xFFFF
NO_CITY = 0xFF
WINNER, REASON = 5, 6
GOLD, FOOD = 0x2A, 0x2E


# ---- records --------------------------------------------------------------------------------------------------------
_name, _text = commands._gba_officer_cli_name_08008034, commands._gba_ruler_text


def _city(state: GameState) -> int:
    return commands._gba_battle_byte_0200f450(state, 7)


def _end(state: GameState, winner: int, reason: int) -> None:
    commands._gba_battle_put_0200f450(state, WINNER, bytes((winner, reason)))


def _neighbours(state: GameState, selector: int) -> tuple[int, ...]:
    return commands._gba_chosen_neighbors_080ac36c(state, selector, _city(state))


def _listed_neighbours_020109ca(state: GameState, selector: int) -> tuple[int, ...]:
    """The same list, left at ``0x020109CA``: the calls ``0x08059A3A``, ``0x0805A04A`` and ``0x0805A47A``; the others have it on their stack."""
    return commands._gba_listed_neighbors_020109ca(state, selector, _city(state))


def _in_the_city(state: GameState, selector: int) -> list[int]:
    """0x10: officers who can act; 0x80: prisoners. The list stays at ``0x020106A8``."""
    return commands._gba_listed_020106a8(state, commands._gba_city_selector_ids_0800a9e4(state, _city(state), selector))


# ---- sentences and questions ------------------------------------------------------------------------------------------
def _text_behind(at: int) -> str:
    return _text(rom_tables.u32(at))


def _speech_080b01c0(state: GameState, text: str, officer: int = NONE) -> None:
    """The box names the officer who speaks (``0x080BC1FC``)."""
    commands._gba_keep_lines(state, (text if officer == NONE else spoken_text(_name(state, officer), text),))
    commands._gba_result_delay_0807f768(state, 2)


def _pick_line_080bff08(state: GameState, title: str, names: Iterable[str], at: int) -> int:
    """``0x080BFF08`` in the styles that cannot be left."""
    commands._gba_keep_lines(state, (title,))
    return commands._gba_player_picks(names, at)


def _pick_city_080bf7d8(state: GameState, cities: list[int], title: str, at: int, can_leave: bool) -> int:
    """``0x080BF7D8``: the city, or 0xFF for the cancel key. An empty list asks nothing."""
    if not cities:
        return NO_CITY
    names = [commands._gba_city_name_shift_jis_080aa960(city) for city in cities]
    if not can_leave:
        return cities[_pick_line_080bff08(state, title, names, at)]
    row = commands._gba_player_menu_080c6478(title, names, at)
    return NO_CITY if row == NONE else cities[row]


# ---- the map ----------------------------------------------------------------------------------------------------------
def _nearest_enemy_0802ced4(state: GameState, officer: int) -> int:
    side = side_0805bd18(state, officer)
    best, least = NONE, 0xFF
    for mode in range(6):
        for root in units_08040834(state, mode, False):
            if side_0805bd18(state, root) != side and root != officer:
                distance = distance_0802cb60(state, officer, root) & 0xFF
                if distance < least:
                    best, least = root, distance
    return best


def cursor_to_unit_080bf110(state: GameState, officer: int, only_marked: bool) -> None:
    """``0x080BF110``: a shown cursor goes to the cell of a unit on the map; ``only_marked`` asks ``0x080BBE48`` as well."""
    x, y = cell_0805a780(state, officer)
    if x != 0xFF and battle_init.map_shown_080d0b78(state) and (not only_marked or battle_init.drawn_080bbe48(state, officer) != 0):
        battle_init.cursor_follows_080bf110(state, x, y)


def map_sweep_08041028(state: GameState) -> None:
    """``0x08041028``: bridges nobody stands on fall back to 0x0C (``0x0802F318``)."""
    marks = rom_tables.read(0x081E3780, 20 * 11 * 2)
    at = 0
    for x in range(20):
        for y in range(11):
            mark = int.from_bytes(marks[at:at + 2], 'little')
            at += 2
            if mark == 0 and low_codes(state)[y * 20 + x] == 0x0F:
                if battle_move.bridge_free_0802f06c(state, x, y):
                    battle_move.raise_bridge_0802f1a4(state, x, y)
                break


# ---- a unit leaves the battle -------------------------------------------------------------------------------------------
def _open_to(state: GameState, force: int, cities: Iterable[int]) -> list[int]:
    """The cities of that force and those without an owner."""
    return [city for city in cities if commands.gba_city_owner_force_080a8960(state, city) in (force, NO_CITY)]


def can_leave_0805caa8(state: GameState, officer: int) -> bool:
    """``0x0805CAA8``: a neighbour city has no owner or belongs to the force of the officer."""
    return bool(_open_to(state, commands._gba_officer_owner_force_08006f48(state, officer), _neighbours(state, 0x80)))


def _best_city_08057944(state: GameState, cities: list[int], officer: int = NONE) -> int:
    """``0x08057944``: the only city, the officer's own, or the one with most soldiers, the later of equals."""
    if len(cities) == 1:
        return cities[0]
    if officer != NONE:
        home = commands._gba_officer_city_byte_08006dc8(state, officer)
        if home in cities and commands.gba_city_owner_force_080a8960(state, home) == commands._gba_officer_owner_force_08006f48(state, officer):
            return home
    best, most = NO_CITY, 0
    for city in cities:
        soldiers = commands.gba_city_soldiers_080a8724(state, city)
        if most <= soldiers:
            best, most = city, soldiers
    return best


def _surrounded_08057a20(state: GameState, root: int) -> None:
    """``0x08057A20``: nowhere to go, the whole unit is captured."""
    captor = 0 if side_0805bd18(state, root) == 1 else 3
    for member in commands._gba_members(state, root):
        battle_units.taken_0805e788(state, member, captor, 0, 0)
    battle_units.taken_0805e788(state, root, captor, 0, 0)


def _food_into_the_city_08057130(state: GameState, root: int, city: int) -> None:
    """``0x08057130``: a besieged commander who carries the food saves it for the city he flees to."""
    if not (commander_0805bea8(state, root) and supplies_0805c0dc(state, root) and castle_0803f000(state)):
        return
    side = side_0805bd18(state, root)
    food = commands._gba_battle_supply(state, side, FOOD)
    commands._gba_battle_supply_put_0803d800(state, side, FOOD, 0)
    commands._gba_add_city_field(state, city, 0x14, food)
    commands._gba_unit_flags_0805b95c(state, root_0805a6b8(state, root), 0x40, False)


def _pursued_080571c8(state: GameState, root: int, city: int, pressure: int) -> int:
    """``0x080571C8``: soldiers lost on the way; the others reach the city."""
    soldiers = men_0805acf8(state, root)
    if soldiers == 0:
        return 0
    spirit = half(state, root, 0x14)
    order = max(0, ((spirit & 0xFF) + (spirit >> 8) + 0x32 & 0xFF) - (pressure >> 1))
    lost = soldiers * max(0, 100 - order) // 100 & 0xFFFF
    commands._gba_unit_put(state, root, 0x12, soldiers - lost, 2)
    commands._gba_troops_home_0805e820(state, root, city)
    return lost


def _arrive_080572a0(state: GameState, officers: list[int], escaped: list[bool], city: int, told: bool) -> None:
    """``0x080572A0``: the last member first; a commander who reaches a city without an owner governs it.

    It has three places and no more (``0x08057358``).
    """
    captor = 0 if side_0805bd18(state, officers[0]) == 1 else 3
    wild = commands.gba_city_owner_force_080a8960(state, city) == NO_CITY
    cursor_to_unit_080bf110(state, officers[0], False)
    for place in reversed(range(len(officers[:3]))):
        officer = officers[place]
        if not escaped[place]:
            battle_units.taken_0805e788(state, officer, captor, 0, 0)
            continue
        commander = commander_0805bea8(state, officer)
        commands._gba_unit_home_0805ea54(state, officer, city)
        if told:
            battle_contact.battle_box_080b1444(state, _text(0x081E4A54) % (_name(state, officer), _text(0x081E1B04)))
        if place == 0 and wild and commander:
            commands._gba_new_governor_0800947c(state, city, officer)


def _flee_0805746c(state: GameState, root: int, city: int, resident: bool) -> None:
    """``0x0805746C``: one roll for each officer of a unit; a unit that gets away may be pursued.

    The marks and the list have three places each.  The mark of the seventh officer lies over his own number, that of the eighth over the
    number of the next one; the ninth officer lies over the way back.
    """
    officers: list[int] = []
    escaped: list[bool] = []
    officer, pursued, near, crowd = root, False, 0, 0
    while officer != NONE:
        if len(officers) == 10:
            raise ValueError(f'0x08057842: the list of unit {root} goes on over the stack, the ROM does not come back')
        behind, place = commands._gba_next_member_0805ab40(state, officer), len(officers)
        horse = commands.gba_officer_item_bitfield_080074ac(state, officer) & 0x00700000
        if horse or commands._gba_battle_byte_0200f450(state, REASON) in (5, 6):
            escaped.append(True)
            pursued = False
            officers.append(1 if place == 6 else officer)
            officer = 1 if place == 7 else behind
            continue
        near = crowd = chance = 0
        armed = commands._gba_on_map_0805bd98(state, officer)
        if armed:
            leader = root_0805a6b8(state, root)
            enemies = len(enemies_0804d658(state, leader, False))
            if enemies:
                near, crowd = 0x50, (enemies - 1) * 30
            else:
                distance = distance_0802cb60(state, leader, _nearest_enemy_0802ced4(state, leader))
                near = 100 - 20 * distance if distance <= 3 else 0x14
        war = commands.gba_officer_effective_martial_08006af4(state, officer)
        wit = commands.gba_officer_effective_intelligence_08006bac(state, officer)
        if resident:
            chance = min(max(0, (war + wit) * 3 // 2 - 0x78), 100)
        elif armed:
            chance = min(max(0, (4 * max(war, wit) + min(war, wit)) // 2 - (near + crowd)), 100)
        away = commands._gba_chance_08071468(state, chance) != 0 or not armed and not resident
        if away:
            officer, behind = 1 if place == 6 else officer, 1 if place == 7 else behind
            pursued = bool(resident or commands._gba_on_map_0805bd98(state, officer))
        escaped.append(away)
        officers.append(officer)
        officer = behind
    if len(officers) > 8 and not all(0 < officer <= 400 for officer in officers[:3]):
        raise ValueError(f'0x0805793C: the ninth officer of unit {root} lies over the way back; before that 0x0805EA54 brings {officers[:3]} into city {city}, they are not all officers')
    lost = 0
    if pursued:
        _food_into_the_city_08057130(state, root, city)
        lost = _pursued_080571c8(state, root, city, near + crowd & 0xFF)
    _arrive_080572a0(state, officers, escaped, city, True)
    if lost:
        battle_contact.battle_box_080b1444(state, _text_behind(0x081E4A60 if human_0805c5dc(state, root) else 0x081E4A64) % (_name(state, root), lost))
    if len(officers) > 8:
        back = (officers[9] if len(officers) == 10 else 0x0805) << 16 | officers[8] & 0xFFFE
        raise ValueError(f'0x0805793C: the ninth officer of unit {root} lies over the way back, the ROM goes on at 0x{back:08X}')


def _where_to(state: GameState, officer: int) -> str:
    return _text_behind(0x081E4A68) % (_name(state, officer), _text(0x081E1A78))


def _unit_leaves_08057aa8(state: GameState, root: int, cities: Iterable[int], forced: bool) -> bool:
    """``0x08057AA8``: one unit goes to a neighbour city; False when the player went back."""
    kept = _open_to(state, commands._gba_officer_owner_force_08006f48(state, root), cities)
    if kept and commanded(state, root):
        city = _pick_city_080bf7d8(state, kept, _where_to(state, root), 0x08057D02, not forced)
        if city == NO_CITY:
            return False
    else:
        city = _best_city_08057944(state, kept, root)
        if city == NO_CITY:
            _surrounded_08057a20(state, root)
            return True
    spend_all_0805c194(state, root)
    _flee_0805746c(state, root, city, False)
    return True


def _helpers_leave_08057f54(state: GameState, side: int) -> None:
    """``0x08057F54``: the reinforcements and allies of one side go home."""
    cities = _neighbours(state, 0x80)
    for mode in {0: (1, 2), 1: (4, 5)}.get(side, ()):  # a battle without a winner asks for side 0xFE
        for root in commands._gba_battle_ring(state, mode):
            if commands._gba_on_map_0805bd98(state, root):
                _unit_leaves_08057aa8(state, root, cities, True)


def _army_leaves_08058064(state: GameState, officer: int, cities: Iterable[int], can_leave: bool) -> None:
    """``0x08058064``: every unit of the officer's army, then its helpers; the other side has won."""
    side, mode = side_0805bd18(state, officer), commands._gba_unit_mode_0805bc24(state, officer)
    last = None
    while (root := commands._gba_battle_head_0803fe9c(state, mode)) != NONE:
        now = root, *(half(state, root, at) for at in range(0x0A, 0x1C, 2))
        if now == last:
            raise ValueError(f'0x080580A4: officer {root} left and is still the first unit of mode {mode}, the ROM never leaves the loop')
        if not _unit_leaves_08057aa8(state, root, cities, not can_leave):
            return
        can_leave, last = False, now
    _helpers_leave_08057f54(state, side)
    _end(state, 0 if side == 1 else 1, 2)


def _whole_army_question(state: GameState, officer: int, cities: list[int], at: int) -> bool:
    """``0x080BF948``: the cities within reach are shown with one yes-or-no question."""
    if not cities:
        return False
    names = '　'.join(commands._gba_city_name_shift_jis_080aa960(city) for city in cities)
    commands._gba_keep_lines(state, (_text(0x080E1FC4), panel_text('cities_in_reach', names)))
    return commands._gba_player_agrees_080b00d8(_text(0x080E1FB0) % (_name(state, officer), _text(0x081E1A78)), at)


def order_to_leave_0805815c(state: GameState, officer: int) -> None:
    """``0x0805815C``: one unit leaves for a neighbour city; the commander takes his whole army along."""
    cities = _neighbours(state, 0x80)
    if not commander_0805bea8(state, officer):
        _unit_leaves_08057aa8(state, officer, cities, False)
        return
    asked = commanded(state, officer)
    if asked:
        head = commands._gba_battle_head_0803fe9c(state, commands._gba_unit_mode_0805bc24(state, officer))
        kept = _open_to(state, commands._gba_officer_owner_force_08006f48(state, head), cities)
        if not _whole_army_question(state, head, kept, 0x08057F26):
            return
    _army_leaves_08058064(state, officer, cities, asked)


# ---- the garrison gives the city up ---------------------------------------------------------------------------------------
def _resident_flees_080588ec(state: GameState, officer: int, city: int) -> None:
    """``0x080588EC``: an officer of the city becomes a unit of the garrison and flees like one."""
    commands._gba_leave_posts_080097ac(state, _city(state), officer)
    commands._gba_reset_runtime_b_0805cd38(state, officer)
    commands._gba_put_unit_mode_0805bc70(state, officer, 0)
    commands._gba_relink_class_0805a924(state, officer)
    _flee_0805746c(state, officer, city, True)


def _city_for_residents_080583d0(state: GameState, officer: int, forced: bool) -> int:
    """``0x080583D0``: where the officers without a unit go. Without an army on the map the computer decides."""
    kept = _open_to(state, commands.gba_city_owner_force_080a8960(state, _city(state)), _neighbours(state, 5))
    if commanded(state, officer):
        return _pick_city_080bf7d8(state, kept, _text_behind(0x081E4A7C) % _text(0x081E1A78), 0x08058582, not forced)
    return _best_city_08057944(state, kept)


def _move_prisoners_08058b30(state: GameState, officer: int) -> None:
    """``0x08058B30``: the prisoners go to a city of the same owner; without one they stay."""
    owner = commands.gba_city_owner_force_080a8960(state, _city(state))
    kept = [city for city in _neighbours(state, 5) if commands.gba_city_owner_force_080a8960(state, city) == owner]
    if officer == NONE:
        asked = commands._gba_player_orders_city_080abc34(state, _city(state)) != 0
    else:
        asked = commanded(state, officer)
    if asked:
        city = _pick_city_080bf7d8(state, kept, _text_behind(0x081E4A80) % _text(0x081E1A78), 0x080588AE, False)
    else:
        city = _best_city_08057944(state, kept)
    if city == NO_CITY:
        return
    if commands._gba_city_human_080abc04(state, _city(state)):
        battle_contact.battle_box_080b1444(state, _text_behind(0x081E4A88) % commands._gba_city_name_shift_jis_080aa960(city))
    _take_prisoners_080411fc(state, city)


def _take_prisoners_080411fc(state: GameState, city: int) -> None:
    for officer in _in_the_city(state, 0x80):
        commands._gba_move_officer_08009d94(state, officer, city)


def city_given_up_08058bac(state: GameState, officer: int) -> None:
    """``0x08058BAC``: residents, prisoners and the army leave the battle city; ``officer`` is 0xFFFF without an army."""
    city = NO_CITY
    residents = _in_the_city(state, 0x10)
    if residents:
        city = _city_for_residents_080583d0(state, officer, True)
        if city != NO_CITY:
            for resident in residents:
                _resident_flees_080588ec(state, resident, city)
    if _in_the_city(state, 0x80) and commands._gba_first_captive_080a830c(state, _city(state)) != NONE:
        _move_prisoners_08058b30(state, officer)
    if officer != NONE:
        _army_leaves_08058064(state, officer, _neighbours(state, 5), False)
        return
    stores = [(field, commands._gba_city_half(state, _city(state), field)) for field in (0x12, 0x14)]
    for field, _amount in stores:
        commands._gba_set_city_field(state, _city(state), field, 0)
    for field, amount in stores:
        commands._gba_add_city_field(state, _city(state) if city == NO_CITY else city, field, amount)


def side_leaves_08058e88(state: GameState, mode: int) -> None:
    """``0x08058E88``: the main army of one side gives the battle up."""
    head = commands._gba_battle_head_0803fe9c(state, mode)
    if mode == 3:
        _army_leaves_08058064(state, head, _neighbours(state, 0x80), False)
    else:
        city_given_up_08058bac(state, head)


def _show_the_map_080bdb2c(state: GameState) -> None:
    """``0x0804754C`` reads the terrain again, ``0x080BDB2C`` shows the map."""

    commands._gba_store_terrain_layers_08047140(state)
    battle_init.show_map(state, 1)


def no_result_line_0804e304(state: GameState) -> None:
    """``0x0804E304``: the battle is not decided this month; map and pictures of the units go."""
    battle_init.show_map(state, 0)
    battle_init.clear_pictures_080bae44(state)
    _speech_080b01c0(state, _text(0x080DFBE0).replace('\x1bC7', ''))


# ---- the player's 退却 -----------------------------------------------------------------------------------------------------
def back_to_the_castle_0805eca4(state: GameState, officer: int, quiet: bool) -> None:
    """``0x0805ECA4``: a unit of the garrison goes back into the battle city."""
    for member in commands._gba_members(state, root_0805a6b8(state, officer)):
        commands._gba_unit_home_0805ea54(state, member, _city(state))
    commands._gba_unit_home_0805ea54(state, root_0805a6b8(state, officer), _city(state))
    if not quiet:
        battle_contact.battle_box_080b1444(state, _text_behind(0x081E4BA0) % (_name(state, officer), _text(0x081E1B04)))


def into_the_city_08057008(state: GameState, officer: int) -> None:
    """``0x08057008``: in the field the city's own army goes back behind the walls; the commander takes all along."""
    commander = commander_0805bea8(state, officer)
    if commanded(state, officer):
        text = _text_behind(0x081E4A50 if commander else 0x081E4A4C) % (_name(state, officer), _text(0x081E1A78))
        if not commands._gba_player_agrees_080b00d8(text, 0x08057076):
            return
    mode = commands._gba_battle_byte_0200f450(state, 2)
    for root in commands._gba_battle_ring(state, mode) if commander else [officer]:
        spend_all_0805c194(state, root)
        back_to_the_castle_0805eca4(state, root, False)


def _which_way_08058294(names_at: int) -> int:
    names = [_text_behind(names_at), _text_behind(names_at + 4)]
    return commands._gba_player_menu_080c6478(_text_behind(0x081E4A70) % _text(0x081E1AF8), names, 0x080582FC)


def _no_city_to_go_to(state: GameState) -> bool:
    if _neighbours(state, 5):
        return False
    battle_contact.battle_box_080b1444(state, _text_behind(0x081E4A6C) % _text(0x081E1A94))
    return True


def _garrison_unit_08058330(state: GameState, officer: int) -> None:
    """``0x08058330``: a unit of the besieged garrison goes back into the castle or to a neighbour city."""
    way = _which_way_08058294(0x081E4A74)
    if way == 0:
        spend_all_0805c194(state, officer)
        back_to_the_castle_0805eca4(state, officer, False)
    elif way != NONE and not _no_city_to_go_to(state):
        order_to_leave_0805815c(state, officer)


def _some_residents_0805899c(state: GameState, officer: int) -> None:
    """``0x0805899C``: the player sends chosen officers of the besieged city away."""
    residents = _in_the_city(state, 0x10)
    if not residents:
        battle_contact.battle_box_080b1444(state, _text(0x080E2110) % _text(0x081E1AB8))
        return
    if _no_city_to_go_to(state):  # 0x080589FA
        return
    city = _city_for_residents_080583d0(state, officer, False)
    if city == NO_CITY:
        return
    commands._gba_marker_fill_0806af04(state, 0x191, 0)
    chosen = commands._gba_player_officers_080af768(
        state, _text_behind(0x081E4A84) % _text(0x081E1A78), residents, len(residents), 0x08058A98)
    if chosen:
        commands.gba_formation_cursor_reset_080ad4b0(state, 0)  # 0x08058AB8
    for row in chosen or ():
        _resident_flees_080588ec(state, residents[row], city)


def _besieged_commander_08058d70(state: GameState, officer: int) -> None:
    """``0x08058D70``: give the city up with everybody, or send only officers without a unit away."""
    if _no_city_to_go_to(state):
        return
    way = _which_way_08058294(0x081E4A8C)
    if way == NONE:
        return
    if way != 0:
        _some_residents_0805899c(state, officer)
        return
    kept = _open_to(state, commands.gba_city_owner_force_080a8960(state, _city(state)), _neighbours(state, 5))
    if _whole_army_question(state, officer, kept, 0x08058730):
        city_given_up_08058bac(state, officer)


def retreat_08058ee8(state: GameState) -> int:
    """``0x08058EE8``: the player's 退却 for the selected unit."""
    officer = state.battle.current_selected_officer_id
    garrison = commands._gba_unit_mode_0805bc24(state, officer) == 0
    if not garrison:
        order_to_leave_0805815c(state, officer)
    elif not castle_0803f000(state):
        into_the_city_08057008(state, officer)
    elif commander_0805bea8(state, officer):
        _besieged_commander_08058d70(state, officer)
    else:
        _garrison_unit_08058330(state, officer)
    return 0


# ---- negotiation ----------------------------------------------------------------------------------------------------------
SURRENDER, OPEN_THE_CITY, PEACE = 0, 1, 2
ANSWERS_081E4AF6 = {(0, 0): 0x1F57, (0, 1): 0x1F58, (1, 0): 0x1F5D, (1, 1): 0x1F5F, (2, 0): 0x1F66, (2, 1): 0x1F67}
ANSWERS_081E4B02 = (0x1F5E, 0x1F60)
THANKS_081E4B06 = {(0, 0): 0x1F59, (0, 1): 0x1F5A, (1, 0): 0x1F62, (1, 1): 0x1F64, (2, 0): 0x1F68, (2, 1): 0x1F69}
THANKS_081E4B12 = (0x1F61, 0x1F63)


def _envoy_08059108(state: GameState, mode: int, kind: int) -> int:
    """``0x08059108``: one time in ten an officer who wants the errand steps forward."""
    ready = [officer for officer in officers_08040ac0(state, mode, False) if state.get_officer(officer).gba_runtime_a_raw_record[0x0C] & 1]
    if commands._gba_chance_08071468(state, 10) == 0 or not ready:
        return NONE
    officer = ready[commands._gba_rng_advance_08071500(state, len(ready))]
    if commander_0805bea8(state, officer):
        return NONE
    commands._gba_keep_lines(state, (spoken_text(_name(state, officer), _text(0x081E4AAC) % _text_behind(0x081E4AA0 + 4 * kind)),))
    commands._gba_result_delay_0807f768(state, 3)
    if commands._gba_player_agrees_080b00d8(_text(0x081E4AD4) % (_name(state, officer), _text(0x081E1A88)), 0x080591E4):
        return officer
    return NONE


def _choose_envoy_080592b0(state: GameState, mode: int, kind: int) -> int:
    """``0x080592B0``: that volunteer, or anybody of the army (``0x08059238``); 0xFFFF for the cancel key."""
    envoy = _envoy_08059108(state, mode, kind)
    if envoy != NONE:
        return envoy
    officers = commands._gba_listed_020106a8(state, officers_08040ac0(state, mode, False))
    row = commands._gba_player_officer_080af800(
        state, _text(0x081E4AE8) % _text(0x081E1A88), officers, 0x0805927C, can_leave=True)
    return commands._gba_row_officer(state, officers, row)


def _answer_08059300(state: GameState, message: int, speaker: int, listener: int) -> None:
    """``0x08059300``: a speech that stays for ``0x0807F768(3)`` and until A and B are let go (``0x0807F6A8``)."""
    battle_contact.battle_say(state, message, speaker, listener, wait=3)
    commands._gba_key_wait_0807f5f0(state, 0x0807F6AC, 3)


def _both_answer(state: GameState, kind: int, agreed: bool, side: int, envoy: int) -> None:
    """``0x08059354`` for the side that was asked, then ``0x0805940C`` for the envoy."""
    asked = primary_08040110(state, side)
    other = primary_08040110(state, side ^ 1)
    message = ANSWERS_081E4B02[agreed] if kind == OPEN_THE_CITY and side == 1 else ANSWERS_081E4AF6[kind, agreed]
    _answer_08059300(state, message, asked, other)
    own = side_0805bd18(state, envoy)
    message = THANKS_081E4B12[agreed] if kind == OPEN_THE_CITY and own == 0 else THANKS_081E4B06[kind, agreed]
    _answer_08059300(state, message, envoy, primary_08040110(state, own ^ 1))


def _traits(state: GameState, officer: int) -> tuple[int, int]:
    return (
        commands.gba_profile_table_value_0800837c(state, officer),
        commands.gba_profile_table_value_080084b0(state, officer),
    )


def _relation(state: GameState, mode: int, envoy: int) -> int:
    force = commands._gba_mode_force_080402a0(state, mode)
    return commands.gba_force_relation_raw_08060b34(state, force, commands._gba_officer_owner_force_08006f48(state, envoy))


def _ruler_fights_0803fd2c(state: GameState, side: int) -> bool:
    return battle_records.city_work(state)[0x12] & (0x20 if side else 0x10) != 0


def _surrenders_080594f0(state: GameState, envoy: int) -> bool:
    """``0x080594F0``: a computer garrison without any city to flee to may give up."""
    if _ruler_fights_0803fd2c(state, 0):
        return False
    trait, hard = _traits(state, primary_08040110(state, 0))
    if 5 * trait + 3 * hard > 0x3C or _relation(state, 0, envoy) > 0x3B:
        return False
    own, foe = side_hundreds_0802e094(state, 0, False), side_hundreds_0802e094(state, 1, False)
    if foe == 0 if own == 0 else foe // own <= 0x14:
        return False
    if _neighbours(state, 5) or commands._gba_chance_08071468(state, min(8 * trait + 6 * hard, 100)):
        return False
    return commands._gba_chance_08071468(state, 100 if own == 0 else min(foe // own, 100)) != 0


def _opens_the_gate_08059860(state: GameState, envoy: int) -> bool:
    """``0x08059860``: a computer garrison is asked to leave the city."""
    if _relation(state, 0, envoy) > 0x45:
        return False
    own, foe = side_hundreds_0802e094(state, 0, False), side_hundreds_0802e094(state, 1, False)
    if own != 0 and foe // own <= 0x0A:
        return False
    trait, hard = _traits(state, primary_08040110(state, 0))
    if 6 * trait + 4 * hard > 0x3C:
        return False
    return commands._gba_chance_08071468(state, 100 - min(7 * trait + 5 * hard, 100)) != 0


def _takes_the_city_08059960(state: GameState, envoy: int) -> bool:
    """``0x08059960``: a computer attacker is offered the city."""
    if _ruler_fights_0803fd2c(state, 1):
        return True
    if _relation(state, 3, envoy) > 0x4F:
        return False
    hard = _traits(state, primary_08040110(state, 1))[1]
    return commands._gba_chance_08071468(state, 0x50 - 6 * hard) != 0


def _makes_peace_08059f30(state: GameState, envoy: int, gold: int, food: int) -> bool:
    """``0x08059F30``: a computer attacker is offered gold and food for his retreat."""
    if _ruler_fights_0803fd2c(state, 1) or _relation(state, 3, envoy) > 0x3B:
        return False
    trait, hard = _traits(state, primary_08040110(state, 1))
    if 6 * trait + 4 * hard > 0x3C:
        return False
    return commands._gba_chance_08071468(state, min((5 * gold + food) // 0x1C2, 100)) != 0


def _message_to_the_other_side(state: GameState, message: int, envoy: int, side: int) -> None:
    battle_contact.battle_say(state, message, envoy, primary_08040110(state, side), wait=3)


def _surrender_08059654(state: GameState, officer: int) -> None:
    """``0x08059654``: 降伏勧告, the attacker asks the garrison to give up."""
    envoy = _choose_envoy_080592b0(state, commands._gba_unit_mode_0805bc24(state, officer), SURRENDER)
    if envoy == NONE:
        return
    spend_all_0805c194(state, officer)
    _message_to_the_other_side(state, 0x1F56, envoy, side_0805bd18(state, officer) ^ 1)
    if cached_human_080401f4(state, 0) and not delegated_0805be20(state, primary_08040110(state, 0)):
        agreed = commands._gba_player_agrees_080b00d8(_text(0x080E27B4) % _text(0x081E1A88), 0x08059734)
        if agreed and _neighbours(state, 5):
            battle_contact.battle_box_080b1444(state, _text_behind(0x081E4B18) % _text(0x081E1AA0))
            agreed = False
    else:
        agreed = _surrenders_080594f0(state, envoy)
    _both_answer(state, SURRENDER, agreed, 0, envoy)
    if agreed:
        _end(state, 1, 3)
        for root in commands._gba_battle_ring(state, 0):
            spend_all_0805c194(state, root)
            back_to_the_castle_0805eca4(state, root, True)


def _city_for_the_army(state: GameState, officer: int, cities: list[int], home_of: int, at: int) -> int:
    if commanded(state, officer):
        return _pick_city_080bf7d8(state, cities, _text_behind(0x081E4A94) % (_name(state, officer), _text(0x081E1A78)), at, False)
    return _best_city_08057944(state, cities, home_of)


def _free_the_prisoners_08058f38(state: GameState) -> None:
    """``0x08058F38``: the prisoners of the battle are free."""
    for captor in range(6):
        for officer in commands._gba_battle_ring(state, captor + 0x0F):
            commands._gba_rejoin_0805ed5c(state, captor, officer)


def _everybody_goes_08058fb0(state: GameState, mode: int, city: int) -> None:
    """``0x08058FB0``: one army walks to a city unharmed; with the garrison go the officers of the city."""
    for root in commands._gba_battle_ring(state, mode):
        officers = crew(state, root)
        _arrive_080572a0(state, officers, [True] * len(officers), city, False)
    if mode == 0:
        for officer in _in_the_city(state, 0x10):
            commands._gba_move_officer_08009d94(state, officer, city)


def _city_opened_08059a28(state: GameState) -> None:
    """``0x08059A28``: the garrison goes to a city of its force with officers and prisoners; the stores stay."""
    officer = primary_08040110(state, 0)
    city = _city_for_the_army(state, officer, list(_listed_neighbours_020109ca(state, 1)), NONE, 0x08059BA2)
    if commanded(state, officer) and commands._gba_first_captive_080a830c(state, _city(state)) != NONE:
        battle_contact.battle_box_080b1444(state, _text(0x081E4B1C) % commands._gba_city_name_shift_jis_080aa960(city))
    _take_prisoners_080411fc(state, city)
    gain_gold_0803d8a8(state, 1, commands._gba_battle_supply(state, 0, GOLD))
    commands._gba_battle_supply_put_0803d800(state, 0, GOLD, 0)
    battle_units.food_changes_hands(state, 0)
    _free_the_prisoners_08058f38(state)
    _everybody_goes_08058fb0(state, 0, city)


def _open_the_city_08059c64(state: GameState, officer: int) -> None:
    """``0x08059C64``: 開城, asked for by the attacker or offered by the garrison."""
    side = side_0805bd18(state, officer)
    envoy = _choose_envoy_080592b0(state, commands._gba_unit_mode_0805bc24(state, officer), OPEN_THE_CITY)
    if envoy == NONE:
        return
    _message_to_the_other_side(state, 0x1F5C if side else 0x1F5B, envoy, side ^ 1)
    if cached_human_080401f4(state, 0 if side == 1 else 3) and not delegated_0805be20(state, primary_08040110(state, side ^ 1)):
        text = _text_behind(0x081E4B40) if side else _text_behind(0x081E4B3C) % _text(0x081E1A88)
        agreed = commands._gba_player_agrees_080b00d8(text, 0x08059D90)
    else:
        agreed = (_opens_the_gate_08059860 if side == 1 else _takes_the_city_08059960)(state, envoy)
    _both_answer(state, OPEN_THE_CITY, agreed, side ^ 1, envoy)
    if agreed:
        _city_opened_08059a28(state)
        _end(state, 1, 2)
    spend_all_0805c194(state, officer)


def _peace_made_0805a010(state: GameState, gold: int, food: int) -> None:
    """``0x0805A010``: the attacker takes the price and goes to a city of his force or one without an owner."""
    pay_0803d900(state, 0, gold)
    gain_gold_0803d8a8(state, 1, gold)
    eat_0803dab0(state, 0, food)
    gain_food_0803da58(state, 1, food)
    officer = primary_08040110(state, 1)
    force = commands._gba_mode_force_080402a0(state, 3)
    cities = _open_to(state, force, _listed_neighbours_020109ca(state, 6))
    city = _city_for_the_army(state, officer, cities, officer, 0x0805A1FE)
    _free_the_prisoners_08058f38(state)
    _everybody_goes_08058fb0(state, 3, city)


def _peace_0805a244(state: GameState, officer: int) -> None:
    """``0x0805A244``: 和議, the city's side pays for the attacker's retreat."""
    commands._gba_keep_lines(state, battle_contact.battle_armies_080b62bc(state))  # 0x08059E62
    price = []
    for block, text, at in ((GOLD, 0x080E2838, 0x08059E7E), (FOOD, 0x080E2854, 0x08059ED0)):
        amount = commands._gba_player_amount_080b1064(_text(text), 0, commands._gba_battle_supply(state, 0, block), at)
        state.write(0x0200FDD6 if block == GOLD else 0x0200FDD4, (amount & NONE).to_bytes(2, 'little'))
        if amount == NONE:
            return
        price.append(amount)
    envoy = _choose_envoy_080592b0(state, commands._gba_unit_mode_0805bc24(state, officer), PEACE)
    if envoy == NONE:
        return
    _message_to_the_other_side(state, 0x1F65, envoy, side_0805bd18(state, envoy) ^ 1)
    if cached_human_080401f4(state, 3) and not delegated_0805be20(state, primary_08040110(state, 1)):
        agreed = commands._gba_player_agrees_080b00d8(_text_behind(0x081E4B44), 0x0805A310)
    else:
        agreed = _makes_peace_08059f30(state, envoy, *price)
    _both_answer(state, PEACE, agreed, 1, envoy)
    if agreed:
        _end(state, 0, 6)
        _peace_made_0805a010(state, *price)
    spend_all_0805c194(state, officer)


def _offers_0805a3b8(state: GameState, officer: int) -> list[int]:
    """``0x0805A3B8``: what the selected unit's side can propose."""
    city, side, offers = _city(state), side_0805bd18(state, officer), []
    ruler = commands.gba_city_valid_word_080abcd4(state, city)
    if side != 0 and commands._gba_officer_city_byte_08006dc8(state, ruler) != city:
        offers.append(SURRENDER)
    if _neighbours(state, 1):
        offers.append(OPEN_THE_CITY)
    if side == 0:
        head = commands._gba_battle_head_0803fe9c(state, 3)
        if commands._gba_officer_owner_force_08006f48(state, head) in [commands.gba_city_owner_force_080a8960(state, other) for other in _listed_neighbours_020109ca(state, 6)]:
            offers.append(PEACE)
    return offers


def negotiate_0805a528(state: GameState) -> int:
    """``0x0805A528``: the player's 停戦 for the selected unit."""
    officer = state.battle.current_selected_officer_id
    offers = _offers_0805a3b8(state, officer)
    if not offers:
        battle_contact.battle_box_080b1444(state, _text(0x080E28DC) % _text(0x081E1AA0))
        return 0
    row = commands._gba_player_menu_080c6478('停戦', [_text_behind(0x081E4AA0 + 4 * kind) for kind in offers], 0x0805A5B4)
    if row == NONE:
        return 0
    (_surrender_08059654, _open_the_city_08059c64, _peace_0805a244)[offers[row]](state, officer)
    return 0


# ---- the field is lost, the gate is broken ----------------------------------------------------------------------------------
def fights_on_0804d124(state: GameState) -> bool:
    """``0x0804D124``: after a lost field battle the garrison defends the castle or gives the city up."""
    if not _neighbours(state, 5):
        return True
    city = _city(state)
    if commands._gba_city_human_080abc04(state, city):
        names = [_text_behind(0x081E47E4), _text_behind(0x081E47E8)]
        return _pick_line_080bff08(state, _text_behind(0x081E47E0) % cached_name_080406f0(state, 0), names, 0x0804D080) == 0
    defenders = side_hundreds_0802e094(state, 0, True) + commands.gba_city_soldiers_080a8724(state, city) & NONE
    share = commands._gba_banner_ratio_08071278(side_hundreds_0802e094(state, 1, True), defenders)
    return not (share > 0x50 and commands._gba_chance_08071468(state, 0x5F))


def _last_fight_080506b4(state: GameState) -> bool:
    """``0x080506B4``: behind the broken gate the garrison fights once more or gives the city up."""
    if cached_human_080401f4(state, 0):
        names = [_text_behind(0x081E48E0), _text_behind(0x081E48E4)]
        return _pick_line_080bff08(state, _text_behind(0x081E48DC) % cached_name_080406f0(state, 0), names, 0x08050594) == 0
    if commands._gba_banner_ratio_08071278(hundreds_0802dfd4(state, 0, False), hundreds_0802dfd4(state, 3, False)) > 0x46:
        return True
    best = commands._gba_listed_020106a8(state, _by_war(state, officers_08040ac0(state, 0, True)))
    if len(best) > 2:
        place, needed = (4, 0x59) if len(best) > 4 else (2, 0x5E)
        if commands.gba_officer_effective_martial_08006af4(state, best[place]) > needed:
            return True
    wit = commands.gba_officer_effective_intelligence_08006bac(state, primary_08040110(state, 0))
    return commands._gba_chance_08071468(state, max(0, 100 - wit) >> 2) != 0


def _by_war(state: GameState, officers: Iterable[int]) -> list[int]:
    return commands._gba_sort_ids_0800be30(state, list(officers), 1, 0)


def _soldiers_decide_0804eab8(state: GameState) -> bool:
    """``0x0804EAB8``: a computer attacker chooses 兵力 (True) or 武力 for the last fight."""
    attackers = hundreds_0802dfd4(state, 3, True)
    share = commands._gba_banner_ratio_08071278(attackers, hundreds_0802dfd4(state, 0, True))
    if share > 0x3B and commands._gba_chance_08071468(state, 0x5A):
        return attackers > 1
    return share > 0x27 and commands._gba_chance_08071468(state, 0x55) != 0


def _helpers_decide_0804fe00(state: GameState, mode: int) -> None:
    """``0x0804FE00``: before the last fight a helper leaves if there is a city for him, otherwise he stays.

    A human's units are listed for the one who speaks, in a buffer of four halfwords; the fifth is the loop variable that holds
    the commander. With four units on the map the end mark lands there and nobody leaves; with five (a packet has no more) the
    fifth unit does, and only he and those behind him are asked.
    """
    ring = commands._gba_battle_ring(state, mode)
    if not ring or not commands._gba_on_map_0805bd98(state, ring[0]):
        return
    way_out = _open_to(state, commands._gba_officer_owner_force_08006f48(state, ring[0]), _neighbours(state, 0x80))
    root = ring[0]
    if human_0805c5dc(state, root):
        units = units_08040834(state, mode, False)
        _speech_080b01c0(state, _text_behind(0x081E48C0 if way_out else 0x081E48C4), units[commands._gba_rng_advance_08071500(state, len(units))])
        if len(units) >= 4:
            root = (*units, NONE)[4]
    if way_out:
        for unit in commands._gba_units_from(state, root, ahead=True):  # when the commander takes all along, only one more is asked
            order_to_leave_0805815c(state, unit)


def _storm_08050424(state: GameState) -> None:
    """``0x08050424``: 兵力, the armies fight it out as in a battle nobody watches."""
    battle_init.show_map(state, 0)
    for root in commands._gba_battle_ring(state, 3):
        kind = kind_0805ba08(state, root)
        if kind in (5, 6):
            commands._gba_mark_unit_0805bbac(state, root, 0)
            work = battle_records.city_work(state)
            at = 0x14 if kind == 5 else 0x15
            work[at] = work[at] + 1 & 0xFF
    for mode in (1, 2):
        _helpers_decide_0804fe00(state, mode)
    _speech_080b01c0(state, _text(0x080E02D4), primary_08040110(state, 1))
    commands._gba_auto_battle_080726bc(state, last_fight=True)
    commands._gba_battle_put_0200f450(state, REASON, b'\x05')
    _show_the_map_080bdb2c(state)


# ---- 武力, a tournament -------------------------------------------------------------------------------------------------------
# What the stack slot of the commander holds while nobody wrote it: r7 as 0x0806CBB8 saved it, so it depends on the caller.
# The phase word *0x020106A4 names the caller: 0x08019EF2, 0x08019FF6 or 0x0807F0AC. Every number above 400 has the records of officer 1.
_UNWRITTEN_CHIEF_0804EB38 = {0x5000: 0x7D60, 0x6000: 0x7D74, 0x7000: 0x7DBC}


def _garrison_goes_inside_0804eb38(state: GameState) -> None:
    """``0x0804EB38``: every unit of the garrison enters the city; its commander governs a city without a governor.

    Without a commander among them the city's head becomes a number that is no officer.
    """
    city = _city(state)
    head = commands._gba_governor_080a827c(state, city)
    governed = head != NONE and commands._gba_is_governor_08007b9c(state, head) != 0
    chief = None
    for root in commands._gba_battle_ring(state, 0):
        if not governed and commander_0805bea8(state, root):
            chief = root
        for officer in (*commands._gba_members(state, root), root):
            commands._gba_unit_home_0805ea54(state, officer, city)
    if not governed:
        if chief is None:
            chief = _UNWRITTEN_CHIEF_0804EB38[state.gba_word_020106a4]
        commands._gba_new_governor_0800947c(state, city, chief)


def _fights_0804ec48(state: GameState, attackers: int, defenders: int) -> int:
    """``0x0804EC48``: one, three or five duels, as many as both sides can fill; the attacker decides."""
    most = 5 if attackers > 4 and defenders > 4 else 3 if attackers > 2 and defenders > 2 else 1
    if most == 1:
        return 1
    if cached_human_080401f4(state, 3):
        title = _text(0x081E4868) % (cached_name_080406f0(state, 3), _text(0x081E1AF8))
        names = [_text_behind(0x081E4848 + 4 * row) for row in range((most >> 1) + 1)]
        return _pick_line_080bff08(state, title, names, 0x0804E52E) * 2 + 1
    ours = [commands.gba_officer_effective_martial_08006af4(state, officer) for officer in _by_war(state, officers_08040ac0(state, 3, True))[:most]]
    theirs = [commands.gba_officer_effective_martial_08006af4(state, officer) for officer in commands._gba_listed_020106a8(state, _by_war(state, _in_the_city(state, 0x10)))[:most]]
    chance = commands._gba_chance_08071468
    if ours[0] >= theirs[0] + 5:
        return 1
    if ours[1] >= theirs[1] + 5:
        return 3
    behind = max(0, sum(theirs) - sum(ours))
    if most == 3:
        if ours[2] >= theirs[2] + 5 and ours[0] >= theirs[1] + 5:
            return 3
        return 3 if chance(state, max(0, 100 - behind)) else 1
    if ours[2] >= theirs[2] + 5:
        return 3 if ours[0] >= theirs[1] + 5 else 5
    order, percent = ((5, 3, 1), 100 - behind) if behind <= 0x18 else ((3, 5, 1), 100 - behind) if behind <= 0x31 else ((1, 3, 5), behind)
    return order[0] if chance(state, percent) else order[1] if chance(state, percent) else order[2]


def _posts(fights: int) -> list[str]:
    """代表, or the names of the places 先鋒 .. 大将."""
    if fights == 1:
        return [_text(0x080E019C)]
    return [_text_behind(0x081E4854 + 4 * (place * 2 if fights == 3 else place)) for place in range(fights)]


def _player_fighters_0804eed8(state: GameState, mode: int, fights: int) -> list[int]:
    """``0x0804EED8``: a player names a fighter for every place and confirms the list."""
    officers = officers_08040ac0(state, 3, False) if mode == 3 else _in_the_city(state, 0x10)
    commands._gba_write_candidate_ids_020106a8(state, officers)
    officers = commands._gba_sort_by_0800bef4(state, commands._gba_officer_rank_score_0800b8d8)
    posts = _posts(fights)
    again = False  # the list stays open for all the places, and as the player sorted it even after a no
    while True:
        commands._gba_marker_fill_0806af04(state, len(officers), 0)
        chosen: list[int] = []
        for post in posts:
            while True:  # 0x080AEB52: who is named already stays in the list, marked, and the list takes nobody twice
                row = commands._gba_player_officer_080af800(
                    state, _text(0x080E0190) % (post, _text(0x081E1A88)), officers, 0x0804F0AE, can_leave=False,
                    notes=['配置済' if officer in chosen else '' for officer in officers], again=again)
                again = True
                if officers[row] not in chosen:
                    break
            chosen.append(officers[row])
            marks = commands._gba_marker_bytes_02010a10(state)
            marks[commands._gba_list_place_0201c770(state, row)] = 1
            commands._gba_store_formation_marks_02010a10(state, marks)
            battle_contact.battle_say(state, 0x1F70, officers[row])
        commands._gba_keep_lines(state, [panel_text('duel_order', post + '　' + _name(state, officer)) for post, officer in zip(posts, chosen)])
        if commands._gba_player_agrees_080b00d8(_text(0x081E1A64), 0x0804EEAA):
            return chosen
        commands.gba_formation_cursor_reset_080ad4b0(state, 0)  # 0x0804EFCC


def _fighters_0804f52c(state: GameState, mode: int, fights: int) -> list[int]:
    """``0x0804F52C``: who fights on which place; a clever computer commander puts his best officers in front."""
    if cached_human_080401f4(state, mode):
        return _player_fighters_0804eed8(state, mode, fights)
    if mode == 3:
        officers = officers_08040ac0(state, 3, False)
        leader = primary_08040110(state, side_0805bd18(state, officers[0]))
    else:
        officers = _in_the_city(state, 0x10)
        leader = commands.gba_city_representative_officer_080abd14(state, _city(state))
    best = commands._gba_listed_020106a8(state, _by_war(state, officers))
    if fights == 1:
        return best[:1]
    draw = commands._gba_rng_advance_08071500
    wit = commands.gba_officer_effective_intelligence_08006bac(state, leader)
    if wit <= 0x46 and commands.gba_officer_effective_leadership_080069d8(state, leader) <= 0x5A:
        for _swap in range(100):
            one, two = draw(state, fights), draw(state, fights)
            best[one], best[two] = best[two], best[one]
        return commands._gba_listed_020106a8(state, best)[:fights]
    places = [NONE] * fights
    places[draw(state, 2 if fights == 3 else 3)] = best[0]
    for officer in best[1:fights]:
        if places.count(NONE) == 1 and fights == 3:
            places[places.index(NONE)] = officer
            continue
        while places[place := draw(state, fights - 1 if fights == 5 and officer == best[1] else fights)] != NONE:
            pass
        places[place] = officer
    return places


def _score_board_0804f57c(state: GameState, attackers: list[int], defenders: list[int], marks: list[tuple[int, int]]) -> None:
    """``0x0804F57C``: the pairs and who has won so far (○, ×, ▲)."""
    from .battle_player import ruler_name_0805c8f0

    signs = [''] + [_text_behind(0x081E48B4 + 4 * mark) for mark in range(3)]
    fights, versus = len(attackers), _text_behind(0x081E48B0)
    lines = [form_text('%s軍 %s %s軍') % (  # 0x080E01F4
        ruler_name_0805c8f0(state, attackers[0]), versus, ruler_name_0805c8f0(state, defenders[0]))]
    lines.append(_text_behind(0x081E4848 + 4 * (fights // 2)))
    for place in range(fights):
        rank = '' if fights == 1 else _text_behind(0x081E4854 + 4 * (2 * place if fights == 3 else place)) + '：'
        lines.append(rank + join_texts(' ', filter(None, (
            signs[marks[place][0]], _name(state, attackers[place]), versus, _name(state, defenders[place]), signs[marks[place][1]]))))
    commands._gba_keep_lines(state, [panel_text('duel_score', line) for line in lines])
    commands._gba_result_delay_0807f768(state, 3)


def _marks_0804f814(attacker: int, winner: int) -> tuple[int, int]:
    return (3, 3) if winner == NONE else (1, 2) if winner == attacker else (2, 1)


def _duels_0804f958(state: GameState, attackers: list[int], defenders: list[int]) -> None:
    """``0x0804F958``: duels until one side has more than half; a tie is broken by the last pair."""
    fights = len(attackers)
    marks = [(0, 0)] * fights
    for place in range(fights):
        _score_board_0804f57c(state, attackers, defenders, marks)
        marks[place] = _marks_0804f814(attackers[place], battle_contact.gba_battle_duel_resolve_08046c5c(state, attackers[place], defenders[place], 0))
        score = [sum((0, 2, 0, 1)[mark[side]] for mark in marks) for side in (0, 1)]
        if max(score) > fights:
            commands._gba_battle_put_0200f450(state, WINNER, bytes((int(score[0] > fights),)))
            break
    _score_board_0804f57c(state, attackers, defenders, marks)
    if commands._gba_battle_byte_0200f450(state, WINNER) != 0xFF:
        return
    _speech_080b01c0(state, _text(0x080E0230))
    while (winner := battle_contact.gba_battle_duel_resolve_08046c5c(state, attackers[-1], defenders[-1], 1)) == NONE:
        pass
    at_home = commands._gba_officer_city_byte_08006dc8(state, winner) == _city(state)
    commands._gba_battle_put_0200f450(state, WINNER, bytes((int(not at_home),)))
    marks[-1] = _marks_0804f814(attackers[-1], winner)
    _score_board_0804f57c(state, attackers, defenders, marks)


def _tournament_0804fbf4(state: GameState) -> None:
    """``0x0804FBF4``: 武力, chosen officers of both sides decide the battle in duels."""
    battle_init.show_map(state, 0)
    _garrison_goes_inside_0804eb38(state)
    ours = len(officers_08040ac0(state, 3, False))
    if ours == 0:  # 0x0804AE9E: without a main army on the map the battle is lost before a broken gate counts
        raise ValueError('0x0804FBF4 without an attacker on the map')
    fights = _fights_0804ec48(state, ours, commands.gba_city_selector_count_wrapper_080d058c(state, 0x10, _city(state)))
    battle_contact.battle_box_080b1444(state, _text(0x080E0244) % (_text_behind(0x081E4848 + 4 * (fights >> 1)), _text(0x081E1AF8)))
    attackers = _fighters_0804f52c(state, 3, fights)
    defenders = _fighters_0804f52c(state, 0, fights)
    _duels_0804f958(state, attackers, defenders)
    _show_the_map_080bdb2c(state)
    commands._gba_battle_put_0200f450(state, REASON, b'\x05')
    if commands._gba_battle_byte_0200f450(state, WINNER) == 0:
        side_leaves_08058e88(state, 3)


def gate_broken_080506e4(state: GameState) -> None:
    """``0x080506E4``: behind the broken gate the garrison gives the city up or the last fight decides (``0x080504BC``)."""
    if commands._gba_battle_byte_0200f450(state, REASON) != 4:
        return
    if _neighbours(state, 5) and not _last_fight_080506b4(state):
        city_given_up_08058bac(state, commands._gba_battle_head_0803fe9c(state, 0))
        return
    _end(state, 0xFF, 0xFF)
    battle_contact.battle_box_080b1444(state, _text(0x081E48C8) % _text(0x081E1AF8))
    if cached_human_080401f4(state, 3):
        names = [_text_behind(0x081E48A4), _text_behind(0x081E48A8)]
        soldiers = _pick_line_080bff08(state, _text(0x081E4880) % cached_name_080406f0(state, 3), names, 0x0804EA96) == 1
    else:
        soldiers = _soldiers_decide_0804eab8(state)
    (_storm_08050424 if soldiers else _tournament_0804fbf4)(state)


# ---- the result ---------------------------------------------------------------------------------------------------------------
def loser_helpers_leave_0804ce8c(state: GameState) -> None:
    """``0x0804CE8C``: the helpers of the beaten side go home."""
    _helpers_leave_08057f54(state, commands._gba_battle_byte_0200f450(state, WINNER) ^ 1)


def result_line_0804ceb4(state: GameState) -> None:
    """``0x0804CEB4``: how the battle ended, in the words of the winner's or the loser's side."""
    winner, reason = (commands._gba_battle_byte_0200f450(state, at) for at in (WINNER, REASON))
    won = cached_human_080401f4(state, 3 if winner else 0)
    text = cached_name_080406f0(state, 3 if winner ^ 1 else 0) + _text(0x080DF52C)
    if reason == 0:
        text += _text(0x080DF530) + _text(0x080DF538 if won else 0x080DF540)
    elif reason == 1:
        text += _text(0x080DF54C if won else 0x080DF558)
    elif reason <= 6:
        text += _text({2: 0x080DF564, 3: 0x080DF584, 4: 0x080DF570, 5: 0x080DF590, 6: 0x080DF564}[reason])
    battle_contact.battle_box_080b1444(state, text + _text(0x080DF5A8))
