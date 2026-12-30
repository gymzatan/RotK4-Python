"""``0x0804C3FC``: the turn of a mode whose head belongs to a player, with its menus and the walk of a unit.

Every question goes to ``commands.gba_player_console``.  A question about a cell carries the map as ``map_lines``, the
units as ``unit_lines``, the offered cells in groups as ``offer_lines`` and the cells of the unit marks as ``mark_cells``.  Open menus and cursors draw no random number; other waits run without a key.
"""
from __future__ import annotations

import unicodedata
from typing import Any, Iterable

from ..game import commands
from . import battle_contact, battle_init, battle_loop, battle_move, battle_records, battle_units, rom_tables
from .battle_records import (
    apart_0805c68c, burning_0805c614, castle_0803f000, cell_0805a780, commander_0805bea8, delegated_0805be20, ended_0805c15c, enemies_0804d658, lake_0803ef78,
    marks, occupant_0803df98, occupy_0803e078, readiness_0805b044, side_0805bd18, siege_0805bb6c, spend_all_0805c194, steady_enemies_0804d724, units_08040834)
from .battle_route import gba_battle_project_neighbor, gba_battle_route_valid_cell
from .battle_terrain import GBA_BATTLE_TERRAIN_COST_TABLE
from .localization import rom_line, t
from .rom_text import form_text, join_texts, panel_text

NONE = 0xFFFF
START = 0xFFFE  # the START key on the map cursor
CONFUSED, CHAINED, SUPPLY, CHIEF, DELEGATED = 0x0800, 0x2000, 0x40, 0x20, 0x10
OWN_ORDERS = ('計略', '退却', '停戦', '消火', '寝返', '修復', '罵声', '情報', '委任', '罠', '出陣')
MODE_NAMES = ('正規部隊', '応援部隊', '応援部隊', '正規部隊', '共同部隊', '共同部隊')
TERRAIN_MARKS = '#.,-=^+;~_@%#|#H'


# ---- small readers ----------------------------------------------------------------------------------------------------
_name, _text = commands._gba_officer_cli_name_08008034, commands._gba_visit_text


def _half(raw: bytes, at: int) -> int:
    return int.from_bytes(raw[at:at + 2], 'little')


def _mode(battle: Any) -> int:
    """The byte ``0x0200F452``: the mode whose turn it is."""
    return battle.gba_current_battle_work_raw[2]


def cells_of(battle: Any, wanted: Iterable[int]) -> list[int]:
    """The cells ``x + 20 * y`` on which one of the units stands (a siege engine stands on two)."""
    ids = set(wanted)
    work = battle.gba_current_battle_work_raw
    return [cell for cell in range(220) if _half(work, 0x16 + 2 * cell) in ids]


def ruler_name_0805c8f0(state: Any, officer_id: int) -> str:
    """``0x0805C8F0``: the name of the ruler of his force."""
    return _name(state, commands.gba_officer_force_valid_word_08009000(state, officer_id))


# ---- what the player sees ---------------------------------------------------------------------------------------------
def _side_shown(battle: Any, side: int | None) -> int:
    return (1 if _mode(battle) > 2 else 0) if side is None else side


def _wide(text: str, width: int) -> str:
    """``text`` with blanks up to ``width`` columns of the terminal."""
    return text + ' ' * (width - sum(2 if unicodedata.east_asian_width(char) in 'WF' else 1 for char in text))


def battle_map_lines(state: Any, side: int | None = None, cells: Iterable[int] = ()) -> list[str]:
    """The 20 x 11 field for one side, without ``side`` the one whose turn it is; ``cells`` stand in brackets.

    The odd columns lie half a cell lower, on their own line.
    """
    battle = state.battle
    city_work, battle_work = battle.gba_current_city_work_raw, battle.gba_current_battle_work_raw
    low, offered = battle.terrain_low_layer, set(cells)
    marks = battle_units.unit_marks(state)
    side = _side_shown(battle, side)
    at, sign = (0x3C, '?') if side == 1 else (0x32, 'w' if _half(city_work, 0x12) & 0x100 else 'o')
    traps = {(city_work[place], city_work[place + 1]) for place in range(at, at + 10, 2) if city_work[place] != 0xFF}

    def cell_text(x: int, y: int) -> str:
        if not gba_battle_route_valid_cell(x, y):
            return ' ' * 5
        cell = x + 20 * y
        burning = city_work[0x46 + (cell >> 3)] & (0x80 >> (cell & 7))
        occupant = _half(battle_work, 0x16 + 2 * cell)
        text = '*' if burning else TERRAIN_MARKS[low[cell] & 0x0F]
        text += marks[occupant] if occupant != NONE else sign if (x, y) in traps else ''
        return (f'[{text}]' if cell in offered else f' {text} ').ljust(5)

    lines = [rom_line(line) for line in (battle_contact.battle_date_0803d138(state), *battle_contact.battle_armies_080b62bc(state))]
    lines += [' x  ' + ''.join(f' {x:<9}' for x in range(0, 20, 2)), 'y        ' + ''.join(f' {x:<9}' for x in range(1, 20, 2))]
    for y in range(11):
        lines.append(f'{y:<4}' + '     '.join(cell_text(x, y) for x in range(0, 20, 2)))
        lines.append(' ' * 9 + '     '.join(cell_text(x, y) for x in range(1, 20, 2)))
    shown = sorted({value & 0x0F for value in low if GBA_BATTLE_TERRAIN_COST_TABLE[value & 0x0F] < 0xFF})
    costs = '  '.join(f'{TERRAIN_MARKS[code]} {GBA_BATTLE_TERRAIN_COST_TABLE[code]}' for code in shown)
    lines.append(t('fieldmap.costs', costs=costs))
    lines.append(t('fieldmap.signs', trap=t({'?': 'fieldmap.suspected', 'w': 'fieldmap.brushwood', 'o': 'fieldmap.pits'}[sign])))
    lines.append(t('fieldmap.reading'))
    return [line.rstrip() for line in lines]


def _known_unit_line(state: Any, officer_id: int) -> str:
    """The numbers of the viewer ``0x080BCEB4`` and the officers of the unit."""
    record = state.get_officer(officer_id).gba_runtime_b_raw_record
    members = [_name(state, member) for member in commands._gba_members(state, officer_id)]
    kind = battle_loop.GBA_BATTLE_UNIT_NAMES[record[0x1A] & 7]
    line = f'{kind} 兵{_half(record, 0x12)} 訓練{record[0x14]} 士気{record[0x15]}'
    return line + (' 配下 ' + join_texts(' ', members) if members else '')


def unit_lines(state: Any, side: int | None = None) -> list[str]:
    """A table with one line for each unit.

    The map of the ROM shows of a unit of the other side its kind and its colour (``0x080BA194``); the modes 1 and 4 have
    the colour of the main army (``0x081F9260``), so only an ally's unit is told apart.  On terrain 0x0F there is one
    picture for every kind (``0x080BA6AA``, ``0x080BA394``); its officers and numbers come only after the fee of
    ``0x0804B01C``, and no cursor reaches it while it waits outside.  A confused or chained unit of either side has one
    and the same other picture (``0x080355B4``, ``0x080BB040`` -> ``0x080BA2F4``), so the two states share a note there.
    """
    battle = state.battle
    side = _side_shown(battle, side)
    paid = _half(battle.gba_current_battle_work_raw, 0x1CE) != 0
    rows = [tuple(map(t, (
        'fieldmap.column.mark', 'fieldmap.column.chief', 'fieldmap.column.army', 'fieldmap.column.place', 'fieldmap.column.kind',
        'fieldmap.column.men', 'fieldmap.column.training', 'fieldmap.column.morale', 'fieldmap.column.points', 'fieldmap.column.notes',
        'fieldmap.column.officers',
    )))]
    for officer_id, mark in battle_units.unit_marks(state).items():
        x, y = cell_0805a780(state, officer_id)
        own = side_0805bd18(state, officer_id) == side
        waiting = not gba_battle_route_valid_cell(x, y)
        if not own and waiting:
            continue
        same_picture = not waiting and battle.terrain_low_layer[x + 20 * y] & 0x0F == 0x0F
        flags = marks(state, officer_id)
        mode = commands._gba_unit_mode_0805bc24(state, officer_id)
        record = state.get_officer(officer_id).gba_runtime_b_raw_record
        army = [form_text('%s軍') % ruler_name_0805c8f0(state, officer_id), *((MODE_NAMES[mode],) if own or paid or mode in (2, 5) else ())]
        notes = [rom_line(word) for bit, word in (
            (CHIEF, '大将'), (CONFUSED, '混乱'), (CHAINED, '連環'), (SUPPLY, '兵糧部隊'), (DELEGATED, '委任中'), (0x80, '行動済'),
        ) if own and flags & bit]
        if not own and flags & (CONFUSED | CHAINED):
            notes.append('/'.join(map(rom_line, ('混乱', '連環'))))
        officers = [rom_line(_name(state, member)) for member in commands._gba_members(state, officer_id)] if own or paid else []
        rows.append((
            mark, rom_line(_name(state, officer_id)) if own or paid else '?',
            ' '.join(map(rom_line, army)),
            t('fieldmap.waiting') if waiting else f'{x},{y}',
            '?' if same_picture and not own and not paid else rom_line(battle_loop.GBA_BATTLE_UNIT_NAMES[record[0x1A] & 7]),
            *((str(_half(record, 0x12)), str(record[0x14]), str(record[0x15])) if own or paid else ('?', '?', '?')),
            str(readiness_0805b044(state, officer_id)) if own else '', t('list.separator').join(notes), t('list.separator').join(officers),
        ))
    widths = [max(len(_wide(row[at], 0)) + sum(unicodedata.east_asian_width(char) in 'WF' for char in row[at]) for row in rows)
              for at in range(len(rows[0]))]
    return ['  '.join(_wide(text, width) for text, width in zip(row, widths)).rstrip() for row in rows]


def _offer_lines(state: Any, side: int, cells: tuple[int, ...], orders: bool) -> list[str]:
    """The offered cells by what stands on them; ``orders`` for the cursor that gives a unit its order."""
    battle = state.battle
    work, marks = battle.gba_current_battle_work_raw, battle_units.unit_marks(state)
    groups: dict[str, list[str]] = {}
    for cell in cells:
        occupant = _half(work, 0x16 + 2 * cell)
        if occupant == NONE:
            gate = orders and battle.terrain_low_layer[cell] & 0x0F == 0x0D
            kind, text = 'fieldmap.offer.gate' if gate else 'fieldmap.offer.way' if orders else 'fieldmap.offer.cell', ''
        else:
            own = side_0805bd18(state, occupant) == side
            kind = 'fieldmap.offer.own' if own else 'fieldmap.offer.enemy'
            if orders:
                chosen = occupant == battle.current_selected_officer_id
                kind = 'fieldmap.offer.attack' if not own else 'fieldmap.offer.menu' if chosen else 'fieldmap.offer.change'
            text = marks[occupant] + '='
        groups.setdefault(kind, []).append(f'{text}{cell % 20},{cell // 20}')
    return [t(kind, cells='  '.join(groups[kind])) for kind in (
        'fieldmap.offer.menu', 'fieldmap.offer.attack', 'fieldmap.offer.gate', 'fieldmap.offer.own', 'fieldmap.offer.enemy',
        'fieldmap.offer.change', 'fieldmap.offer.way', 'fieldmap.offer.cell') if kind in groups]


def ask_cell_080bc7cc(
    state: Any, question: str, cells: Iterable[int], addr: int, *, can_leave: bool = True, can_start: bool = False,
    side: int | None = None, also: Iterable[int] = (),
) -> int:
    """The map cursor with the map and the units beside it: ``x + 20 * y``, ``0xFFFF`` for the cancel key, ``START``.

    The cells of ``also`` are taken as well, but neither marked on the map nor listed (``listed_cells``).
    """
    battle = state.battle
    cells = tuple(cells)
    marks = battle_units.unit_marks(state)
    work = battle.gba_current_battle_work_raw
    return commands._gba_player_cell(
        question, (*cells, *also), addr, can_leave=can_leave, can_start=can_start, listed_cells=cells,
        map_lines=battle_map_lines(state, side, cells), unit_lines=unit_lines(state, side),
        offer_lines=_offer_lines(state, _side_shown(battle, side), cells, addr == 0x0804BE5C),
        mark_cells={marks[_half(work, 0x16 + 2 * cell)]: cell for cell in cells if _half(work, 0x16 + 2 * cell) != NONE},
    )


# ---- the turn ---------------------------------------------------------------------------------------------------------
def _take_back_0804c594(state: Any, officer_id: int) -> bool:
    """``0x0804C594``: when A is let go, 300 ticks in which B alone takes the command back and A alone ends the window.

    A command line without frames asks at once.  "No" is a player who lets the window run out, "yes" is B on the first tick.
    """
    draw = battle_contact._consume_presenter_timing_rand
    keys = commands._gba_keys_held_080010cc(None, 0x0804C6D4)
    if keys is None:
        taken = commands._gba_player_agrees_080b00d8(_text(0x080DF444) % (_name(state, officer_id), 5), 0x0804C8F2)
        for _tick in range(2 if taken else 1 + 300):
            battle_contact._consume_presenter_wait_0807f5f0(0x0804C71C)
        return taken
    draw(1)
    while keys & 1:
        keys = commands._gba_key_poll_0807f5f0(None, 0x0804C6D4, draw) or 0
    for _tick in range(300):
        keys = commands._gba_key_poll_0807f5f0(None, 0x0804C71C, draw)
        if keys in (1, 2):
            return keys == 2
    return False


def human_side_0804c8cc(state: Any, mode: int) -> int:
    """``0x0804C8CC..0x0804C96E``: a side that is delegated as a whole may be taken back, then ``0x0804C3FC``."""
    units = commands._gba_battle_ring(state, mode)
    resumed = state.runtime_flags_02013500 & 0x20
    if not resumed and all(delegated_0805be20(state, unit) for unit in units) and _take_back_0804c594(state, units[0]):
        if commands._gba_player_agrees_080b00d8(_text(0x080DF494) % (_name(state, units[0]), _text(0x081E1A88)), 0x0804C91A):
            for unit in units:
                battle_records.mark(state, unit, 0x10, False)
    return side_turn_0804c3fc(state, mode)


def side_turn_0804c3fc(state: Any, mode: int) -> int:
    """``0x0804C3FC``: units are chosen and ordered until none is left.  1 leaves the battle loop, 0 ends the turn."""
    battle = state.battle
    if mode != _mode(battle):
        raise ValueError(f'0x0804C3FC runs mode {_mode(battle)} of 0x0200F452, not {mode}')
    flags = state.runtime_flags_02013500
    if flags & 0x20:
        state.runtime_flags_02013500 = flags & 0xFFFF8FDF
    while not battle_loop.gba_battle_current_mode_no_eligible_08040340(state, mode, 0):
        if choose_unit_0804c200(state) == 0:
            return 1 if state.runtime_flags_02013500 & 4 else 0
        if unit_orders_0804bd8c(state) != 0:
            return 1
    return 0


def choose_unit_0804c200(state: Any) -> int:
    """``0x0804C200``: 1 = ``0x0200FA3C`` holds the chosen unit, 0 = the turn of the side is over or a saved game was loaded.

    A delegated unit can be pointed at too: ``0x0804C0D2`` refuses it with a sentence and the question comes again.
    The cursor never gives the codes 0x7D0..0x7D4, so ``0x0804C00C`` is never reached; its orders are in the menu of a unit.
    """
    battle = state.battle
    mode = _mode(battle)
    commander = _half(battle.gba_current_battle_work_raw, 0x0A + 2 * mode)
    kind = _text(rom_tables.u32(0x081E47BC + 4 * mode))
    question = _text(0x081E4798) % (_name(state, commander), kind, _text(0x081E1A88))
    while True:
        units = [unit for unit in commands._gba_battle_ring(state, mode) if readiness_0805b044(state, unit) != 0]
        if battle_records.city_work(state)[0x10] and battle_records.cached_human_080401f4(state, mode):
            state.write(0x0200F620, b'\x01' + bytes(5))  # 0x0804113C: the cells of the side blink
        picked = ask_cell_080bc7cc(state, question, cells_of(battle, units), 0x0804C264, can_start=True)
        state.write(0x0200F620, bytes(6))  # 0x080411AC
        if picked == NONE:
            if end_turn_0804af68(state) != 0:
                return 0
        elif picked == START:
            if start_menu_0804c316(state) != 0:
                return 0
        elif _activate_0804c088(state, occupant_0803df98(state, picked % 20, picked // 20)) != 0:
            return 1


def start_menu_0804c316(state: Any) -> int:
    """``0x0804C2EA..0x0804C368``: the entries セーブ and ロード, which are pictures.  1 = a saved game waits in ``0x02000850`` (flag 4)."""
    from ..game import system_menu
    row = commands._gba_player_menu_080c6478('機能', ('セーブ', 'ロード'), 0x0804C316)
    if row == 1:
        return system_menu.load_080760b4(state)
    if row == 0:
        system_menu.save_08075dd8(state)
    return 0


def _activate_0804c088(state: Any, officer: int) -> int:
    """``0x0804C088``: ``0x0200FA3C`` takes the unit; one of another mode, one that has acted and a delegated one are refused.

    A confused or chained unit answers and loses its turn (``0x081E4790``), one in the fire answers and is taken (``0x081E4794``).
    """
    battle = state.battle
    if commands._gba_unit_mode_0805bc24(state, officer) != _mode(battle) or readiness_0805b044(state, officer) == 0:
        return 0
    if delegated_0805be20(state, officer):
        battle_contact.battle_box_080b1444(state, _text(0x080DF3AC), 0x14)
        return 0
    held = marks(state, officer) & (CONFUSED | CHAINED)
    if held:
        battle_contact.battle_say(state, 0x1F50 if held & CONFUSED else 0x1F54, speaker=officer)
        spend_all_0805c194(state, officer)
        return 0
    if burning_0805c614(state, officer):
        battle_contact.battle_say(state, 0x1F44 if commander_0805bea8(state, officer) else 0x1F45, officer, speaker=officer)
    battle.current_selected_officer_id = officer
    return 1


def end_turn_0804af68(state: Any) -> int:
    """``0x0804AF68``: after a yes every unit of the mode that is not delegated loses its readiness (``0x0805B070``) and its light."""
    if not commands._gba_player_agrees_080b00d8(_text(0x080DF18C) % _text(0x081E1A64), 0x0804AF7C):
        return 0
    for unit in units_08040834(state, _mode(state.battle), True):
        if not delegated_0805be20(state, unit):
            battle_records.put(state, battle_records.root_0805a6b8(state, unit), 0x16, 0, 1)
            battle_init.darken_080bb714(state, unit)
    battle_init.sum_lights_080bb7c8(state)
    return 1


# ---- the orders of one unit -------------------------------------------------------------------------------------------
def _order_cells(state: Any) -> list[int]:
    """The cells that lead to something: the unit itself, targets, units to change to, ways, the gate.

    A click on an empty cell out of reach ends in the look at the result ``0x0804BFDC``: when it finds one,
    as with a main army that has no unit on the map, every empty cell ends the battle.
    """
    battle = state.battle
    selected = battle.current_selected_officer_id
    side = side_0805bd18(state, selected)
    work = battle.gba_current_battle_work_raw
    over = battle_loop.ending_0804ae20(state) is not None
    cells, answers = [], {selected: True, NONE: False}
    for cell in range(220):
        x, y = cell % 20, cell // 20
        if not gba_battle_route_valid_cell(x, y):
            continue
        occupant = _half(work, 0x16 + 2 * cell)
        if occupant == NONE:
            good = over or battle_move.reachable_080300e0(state, battle.current_selected_officer_id, x, y) or (
                battle.terrain_low_layer[cell] & 0x0F == 0x0D
                and battle_contact.may_strike_gate_0802bdb4(state, selected, x, y))
        elif occupant in answers:
            good = answers[occupant]
        elif side_0805bd18(state, occupant) != side:
            good = answers[occupant] = any(battle_loop.enemy_orders_0802c658(state, selected, occupant))
        else:
            good = answers[occupant] = _can_change_to(state, occupant)
        if good:
            cells.append(cell)
    return cells


def _can_change_to(state: Any, officer_id: int) -> bool:
    """``0x0804BCF0..0x0804BD42``: a unit of the same mode that can still take orders."""
    return (commands._gba_unit_mode_0805bc24(state, officer_id) == _mode(state.battle) and not ended_0805c15c(state, officer_id)
            and not delegated_0805be20(state, officer_id)
            and not marks(state, officer_id) & (CONFUSED | CHAINED))


def unit_orders_0804bd8c(state: Any) -> int:
    """``0x0804BD8C``: orders for the unit in ``0x0200FA3C`` until one is carried out.  1 = the battle is decided."""
    battle = state.battle
    rebuild = 1
    while True:
        selected = battle.current_selected_officer_id
        if ended_0805c15c(state, selected) or delegated_0805be20(state, selected):
            break
        ruler = commands.gba_officer_force_valid_word_08009000(state, selected)
        if ruler == selected:
            question = _text(0x080DF364) % (_name(state, selected), _text(0x080DF378))
        else:
            question = _text(0x080DF36C) % (_name(state, ruler), _name(state, selected), _text(0x080DF378))
        battle_loop.gba_battle_rebuild_selected_unit_overlay_0804bbf0(state, rebuild)
        rebuild = 0
        picked = ask_cell_080bc7cc(state, question, _order_cells(state), 0x0804BE5C)
        if picked == NONE:
            break
        x, y = picked % 20, picked // 20
        occupant = occupant_0803df98(state, x, y)
        refused = False
        if occupant == NONE:
            if battle_move.reachable_080300e0(state, battle.current_selected_officer_id, x, y):
                battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                move_0803090c(state, x, y)
            elif battle.terrain_low_layer[picked] & 0x0F == 0x0D:
                battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                refused = battle_contact.gba_battle_gate_cell_assault_0802bf6c(state, x, y) == 0
            else:
                refused = True
        elif (occupant == selected and cell_0805a780(state, selected)[0] != x
              and siege_0805bb6c(state, selected) and battle_move.reachable_080300e0(state, battle.current_selected_officer_id, x, y)):
            battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
            move_0803090c(state, x, y)
        else:
            outcome = occupied_cell_0804bc54(state, occupant)
            if outcome != 0:
                if outcome == 2:
                    battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                    rebuild = 1
                continue
        if not refused:
            battle_init.darken_080bb714(state, battle.current_selected_officer_id)
            battle_init.sum_lights_080bb7c8(state)
        if battle_loop.gba_battle_result_conversion_0804ae20(state):
            return 1
        break
    battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
    return 0


def occupied_cell_0804bc54(state: Any, officer_id: int) -> int:
    """``0x0804BC54``: own menu, enemy menu or another own unit.  0 = done, 1 = ask again, 2 = the unit changed."""
    battle = state.battle
    selected = battle.current_selected_officer_id
    if officer_id == selected:
        battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
        own_menu_08032ef0(state)
        if battle_loop.gba_battle_result_conversion_0804ae20(state):
            return 0
    elif apart_0805c68c(state, officer_id, selected):
        if any(battle_loop.enemy_orders_0802c658(state, selected, officer_id)):
            from . import battle_orders
            battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
            battle_orders.enemy_menu_0802c85c(state, officer_id)
            if battle_loop.gba_battle_result_conversion_0804ae20(state):
                return 0
    elif _can_change_to(state, officer_id):
        battle_loop.gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
        battle.current_selected_officer_id = officer_id
        return 2
    return 0 if ended_0805c15c(state, battle.current_selected_officer_id) else 1


# ---- the own menu -----------------------------------------------------------------------------------------------------
def own_orders_08032c24(state: Any, officer_id: int) -> tuple[int, ...]:
    """``0x08032C24``: the numbers of the shown entries of ``0x08032EF0``, in their order."""
    battle = state.battle
    work = battle.gba_current_city_work_raw
    castle, naval = castle_0803f000(state), lake_0803ef78(state)
    mode, current = commands._gba_unit_mode_0805bc24(state, officer_id), _mode(battle)
    shown = {0, 1, 7, 8}
    from . import battle_orders

    if castle and commander_0805bea8(state, officer_id):
        shown.add(2)
    if naval and burning_0805c614(state, officer_id):
        shown.add(3)
    if not naval and mode in (0, 3) and (
            castle or len(units_08040834(state, mode, False)) != 5):
        shown.add(4)
    if battle_orders.mends_gate_08032334(state, officer_id):
        shown.add(5)
    if castle and battle_records.capable_0804d9ec(state, officer_id, battle_orders.TAUNT):  # 0x0804DE70
        shown.add(6)
    if not naval and work[0x10] != 0:
        # Side 1 looks at its suspicions 0x0200F428, side 0 at its own traps 0x0200F41E.
        table = 0x3C if current > 2 else 0x32
        if any(work[at] != 0xFF for at in range(table, table + 10, 2)):
            shown.add(9)
    elif not naval and castle and current == 0:
        shown.add(10)
    return tuple(sorted(shown))


def _may_give_order_08032b44(state: Any, command: int) -> bool:
    """``0x08032B44``: helpers and attackers may only retreat (1) when a city takes them in."""
    from .battle_ending import can_leave_0805caa8

    officer = state.battle.current_selected_officer_id
    if command != 1 or can_leave_0805caa8(state, officer) or commands._gba_unit_mode_0805bc24(state, officer) == 0:
        return True
    battle_contact.battle_box_080b1444(state, _text(0x081E3724) % (ruler_name_0805c8f0(state, officer), _text(0x081E1A94)))
    return False


def own_menu_08032ef0(state: Any) -> int:
    """``0x08032EF0``: the orders a unit can give without a target; returns what the order returned, 0 after cancel."""
    selected = state.battle.current_selected_officer_id
    shown = own_orders_08032c24(state, selected)
    while True:
        place = commands._gba_player_menu_080c6478(
            _name(state, selected), [OWN_ORDERS[command] for command in shown], 0x08032F54)
        if place == NONE:
            return 0
        command = shown[place]
        if _may_give_order_08032b44(state, command):
            break
    if command in (1, 2):
        from . import battle_ending
        return (battle_ending.retreat_08058ee8 if command == 1 else battle_ending.negotiate_0805a528)(state)
    if command == 7:
        return information_0804b338(state)
    if command == 8:
        return delegate_0804b554(state)
    if command == 9:
        return show_traps_0804b614(state)
    if command == 10:
        from . import battle_opening
        return battle_opening.sortie_0804bac4(state)
    from . import battle_orders
    return {
        0: battle_orders.stratagem_08056e5c, 3: battle_orders.put_out_fire_080311a4, 4: battle_orders.win_over_08032238,
        5: battle_orders.repair_gate_080323c4, 6: battle_orders.taunt_08032a94,
    }[command](state)


# ---- information ------------------------------------------------------------------------------------------------------
def information_0804b338(state: Any) -> int:
    """``0x0804B338``: choose units to look at until the viewer or the cursor is cancelled."""
    while True:
        cells = cells_of(state.battle, battle_units.unit_marks(state))
        picked = ask_cell_080bc7cc(state, _text(0x080DF20C), cells, 0x0804B35A)
        if picked == NONE:
            return 0
        officer_id = occupant_0803df98(state, picked % 20, picked // 20)
        if _may_look_0804b01c(state, officer_id) and _viewer_0804b0f4(state, officer_id):
            return 0


def _may_look_0804b01c(state: Any, officer_id: int) -> bool:
    """``0x0804B01C``: a unit of the other side costs 100 gold, once until the next mode 0, 2, 3 or 5 begins."""
    battle = state.battle
    side = 1 if _mode(battle) > 2 else 0
    work = battle.gba_current_battle_work_raw
    if side_0805bd18(state, officer_id) == side or _half(work, 0x1CE) != 0:
        return True
    if commands._gba_battle_supply(state, side, 0x2A) <= 0x63:
        battle_contact.battle_box_080b1444(state, _text(0x080DF1D4))
        return False
    if not commands._gba_player_agrees_080b00d8(_text(0x080DF1BC) % _text(0x081E1A64), 0x0804B09A):
        return False
    battle_records.pay_0803d900(state, side, 100)
    commands._gba_battle_put_0200f450(state, 0x1CE, b'\x01\x00')
    return True


def _show_unit_080bd250(state: Any, officer_id: int) -> None:
    """``0x080BD250``: the sheet of one unit; an officer picked from it shows his page (one key wait)."""
    members = battle_records.crew(state, officer_id)
    mode = commands._gba_unit_mode_0805bc24(state, officer_id)
    supply = marks(state, officer_id) & SUPPLY and side_0805bd18(state, officer_id) == (1 if _mode(state.battle) > 2 else 0)
    title = panel_text(
        'battle_unit', form_text('%s軍 %s') % (ruler_name_0805c8f0(state, officer_id), _text(0x080FEB74) if supply else MODE_NAMES[mode]),
        actor_officer_id=officer_id,
    )
    commands._gba_keep_lines(state, (panel_text('battle_unit', join_texts(' ', (title, _name(state, officer_id), _known_unit_line(state, officer_id)))),))
    while True:
        place = commands._gba_player_menu_080c6478(title, [_name(state, member) for member in members], 0x080BD67A)
        if place == NONE:
            return
        commands._gba_dossier_lines_080c26a0(state, members[place], 1)  # 0x080BD732
        battle_contact._consume_presenter_wait_0807f5f0(0x080C2BCA)


def _viewer_0804b0f4(state: Any, officer_id: int) -> bool:
    """``0x0804B0F4``: sheet after sheet.  True = cancelled, False = an empty cell, or the fee for the next unit was refused."""
    _show_unit_080bd250(state, officer_id)
    while True:
        cells = cells_of(state.battle, battle_units.unit_marks(state))
        empty = [cell for cell in range(220) if gba_battle_route_valid_cell(cell % 20, cell // 20)
                 and occupant_0803df98(state, cell % 20, cell // 20) == NONE]
        picked = ask_cell_080bc7cc(state, _text(0x080DF20C), cells, 0x0804B1D0, also=empty)
        if picked == NONE:
            return True
        officer_id = occupant_0803df98(state, picked % 20, picked // 20)
        if officer_id == NONE or not _may_look_0804b01c(state, officer_id):  # 0x0804B26E, 0x0804B2A0
            return False
        _show_unit_080bd250(state, officer_id)


# ---- delegation, traps ------------------------------------------------------------------------------------------------
def delegate_0804b554(state: Any) -> int:
    """``0x0804B554``: choose the unit to hand over or to take back; 1 = everything is handed over."""
    battle = state.battle
    while True:
        cells = cells_of(battle, commands._gba_battle_ring(state, _mode(battle)))
        picked = ask_cell_080bc7cc(state, _text(0x080DF24C) % _text(0x081E1A88), cells, 0x0804B586)
        if picked == NONE:
            return 0
        if _delegate_unit_0804b410(state, occupant_0803df98(state, picked % 20, picked // 20)):
            return 1


def _delegate_unit_0804b410(state: Any, officer_id: int) -> bool:
    """``0x0804B410``: the chief hands over the whole mode, any other unit only itself."""
    battle = state.battle
    if commands._gba_unit_mode_0805bc24(state, officer_id) != _mode(battle):
        return False
    name = _name(state, officer_id)
    if delegated_0805be20(state, officer_id):
        if commands._gba_player_agrees_080b00d8(_text(0x081E4730) % (name, _text(0x081E1A88)), 0x0804B474):
            battle_records.mark(state, officer_id, 0x10, False)
        return False
    if commander_0805bea8(state, officer_id):
        if not commands._gba_player_agrees_080b00d8(_text(0x081E476C) % _text(0x081E1A64), 0x0804B4BC):
            return False
        battle_loop.hand_over_all_0804b3c4(state, _mode(battle))
        return True
    if commands._gba_player_agrees_080b00d8(_text(0x081E4754) % (name, _text(0x081E1A64)), 0x0804B50A):
        battle_records.mark(state, officer_id, 0x10, True)
    return bool(battle_loop.gba_battle_current_mode_no_eligible_08040340(state, _mode(battle), 0))


def show_traps_0804b614(state: Any) -> int:
    """``0x0804B614``: side 1 sees where it suspects pits, side 0 its brushwood or its own pits.

    Nothing changes: the marks are wiped with ``0x08035E50``, but on the maps where water puts a fire out ``0x0803E63C`` takes no trap.
    """
    battle = state.battle
    work = battle.gba_current_city_work_raw
    if _mode(battle) > 2:
        table, text = range(0x3C, 0x46, 2), 0x080DF270
    elif _half(work, 0x12) & 0x100:
        table, text = range(0x32, 0x34, 2), 0x080DF290
    else:
        table, text = range(0x32, 0x3C, 2), 0x080DF2A8
    places = ' '.join(f'({work[at]},{work[at + 1]})' for at in table if work[at] != 0xFF)
    if places or text == 0x080DF2A8:
        commands._gba_keep_lines(state, (_text(text) + '\n' + panel_text('pits', places),))
    return 0


# ---- the walk ---------------------------------------------------------------------------------------------------------
def move_0803090c(state: Any, x: int, y: int) -> None:
    """``0x0803090C``: the chosen unit walks to a cell; the walk ends early at enemies, traps and lack of readiness."""
    battle = state.battle
    selected = battle.current_selected_officer_id
    if battle_move.wall_step_08030194(state, selected, x, y):
        return
    left = readiness_0805b044(state, selected)
    battle_move.build_route_0802e7e4(state, selected, *cell_0805a780(state, selected), 2, left)
    steps = battle_move.walk_back_0802f9a4(state, selected, x, y)
    siege, attack = siege_0805bb6c(state, selected), _text(0x081E368C) % _text(0x081E1A88)
    while left != 0 and steps:
        cell = gba_battle_project_neighbor(battle.terrain_low_layer, *cell_0805a780(state, selected), steps.pop(), mode=0)
        if cell is None:
            break
        to_x, to_y = cell
        cost, occupant = battle_move.step_cost_0802e2a4(state, to_x, to_y), occupant_0803df98(state, to_x, to_y)
        if occupant != NONE:
            if apart_0805c68c(state, selected, occupant):
                break
            cost += 1 if occupant != selected else 0
        if left < cost:
            break
        left -= cost
        battle_move.step_to(state, selected, to_x, to_y, scrolls=False)
        if battle_move.trapped_0802f754(state, to_x, to_y, selected):
            spend_all_0805c194(state, selected)
            break
        met = steady_enemies_0804d724(state, selected, True)
        if met and occupant_0803df98(state, to_x, to_y) == NONE:
            if left != 0 and not siege and commands._gba_player_agrees_080b00d8(attack, 0x08030D9A):
                around = enemies_0804d658(state, selected, True)
                occupy_0803e078(state, selected, True)
                battle_contact.local_attack_0802f7b4(state, selected, around)
            spend_all_0805c194(state, selected)
            break
    occupy_0803e078(state, selected, True)
    battle_move.lower_bridges_08040f20(state, True)
    if readiness_0805b044(state, selected) != 0 and not siege:
        around = enemies_0804d658(state, selected, True)
        if around and commands._gba_player_agrees_080b00d8(attack, 0x08030EA0):
            battle_contact.local_attack_0802f7b4(state, selected, around)
    battle_move.end_walk(state, selected)
