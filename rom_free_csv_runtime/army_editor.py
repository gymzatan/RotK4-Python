"""The player's formation editor ``0x080B8E10``: its two grids are menus of the same cells.

The packet stays at ``0x020220E8`` while the player works on it. Every question goes through the
console of ``commands.gba_player_console``, so the editor also runs in the middle of another force's turn.
"""

from __future__ import annotations

from ..data import battle_records, rom_tables
from ..data.rom_text import form_text, join_texts, panel_text
from . import commands

NONE = CANCEL = 0xFFFF
_text = commands._gba_visit_text


def edit_army_080b8e10(state, packet: bytes) -> int:
    """``0x080B8E10(packet)``: the supreme commander, ``0xFFFE`` when nobody is asked for one, ``0xFFFF`` for a cancel."""
    _copy_packet_080b64ec(state, packet)
    _begin_080b7c6c(state)
    if not commands.gba_formation_candidates_020220e8(state):  # nobody can be chosen: the window only shows who sits where
        commands._gba_keep_lines(state, (panel_text('army_seats', join_texts('\n', _seats_080b7660(state))),))
    while True:
        if commands.gba_formation_candidates_020220e8(state) and not _commander_stage_080b87dc(state):
            result = CANCEL
            break
        if not _troop_stage_080b8bd4(state):
            result = CANCEL
            break
        question = _text(0x080FDFF4) + _text(0x081E1A64)
        if commands._gba_player_agrees_080b00d8(question, 0x080B8DE8):
            result = _return_value_080b8fb0(state)
            break
        state.gba_half_020221f8 = NONE  # 0x080B8F40
    return result


def _copy_packet_080b64ec(state, source: bytes) -> None:
    """``0x080B64EC(0x020220E8, source)`` copies the packet, all but its bytes ``+0x03`` and ``+0x27``."""
    packet = bytearray(source[:0x48])
    for offset in (0x03, 0x27):
        packet[offset] = state.gba_war_packet_020220e8_raw[offset]
    state.gba_war_packet_020220e8_raw = bytes(packet)


def _begin_080b7c6c(state) -> None:
    """``0x080B7C6C``: no marks, no soldiers in the rows, and the officers of the list by their rank."""
    commands._gba_marker_fill_0806af04(state, 0x191, 0)
    packet = bytearray(state.gba_war_packet_020220e8_raw)
    packet[0x22:0x27] = bytes(5)
    packet[0x28:0x32] = bytes(10)
    state.gba_war_packet_020220e8_raw = bytes(packet)
    start = commands._gba_formation_list_offset_020220e8(packet)
    if start is not None:
        commands._gba_sort_by_0800bef4(state, commands._gba_officer_rank_score_0800b8d8, start // 2)
    commands.gba_formation_cursor_reset_080ad4b0(state, 0)
    state.write(0x020221B8, bytes(4) + bytes((packet[0] & 0x40, 0)))  # the work 0x02022130 +0x88, +0x8A and +0x8C
    state.write(0x020221C0, (0x0201C770).to_bytes(4, 'little'))  # +0x90, the officer list
    state.gba_half_020221f8 = NONE


def _return_value_080b8fb0(state) -> int:
    """The value behind the last yes: the supreme commander when the packet's flag 1 asks for one."""
    flags = state.gba_war_packet_020220e8_raw[0]
    if flags & 0x20 or flags & 0x01 and flags & 0x1A:
        return 0xFFFE
    if flags & 0x01:
        return subject_080b822c(state)
    for leader in _leaders(state):
        if battle_records.commander_0805bea8(state, leader):
            return leader
    return CANCEL


def subject_080b822c(state) -> int:
    """``0x080B822C``: the only commander, else the first who is a ruler or a governor, else the one the player names."""
    leaders = _leaders(state)
    if len(leaders) == 1:
        return leaders[0]
    for leader in leaders:
        if commands._gba_is_ruler_08009040(state, leader) or commands._gba_is_governor_08007b9c(state, leader):
            return leader
    return leaders[commands._gba_player_officer_080af800(
        state, _text(0x081F9224) % _text(0x081E1A88), leaders, 0x080B837C, can_leave=False,
    )]


def _officer_rows(state) -> list[list[int]]:
    packet = state.gba_war_packet_020220e8_raw
    return [[int.from_bytes(packet[4 + row * 6 + col * 2:6 + row * 6 + col * 2], 'little') for col in range(3)] for row in range(5)]


def _leaders(state) -> list[int]:
    return [row[0] for row in _officer_rows(state) if row[0] != NONE]


def _placed_080b6e88(state) -> int:
    """``0x080B6E88``: the officers in the packet."""
    return sum(officer != NONE for officers in _officer_rows(state) for officer in officers)


def _name(state, officer: int) -> str:
    return '－－－' if officer == NONE else commands._gba_officer_cli_name_08008034(state, officer)


def _stock_080b6964(packet: bytes, kind: int) -> int:
    """``0x080B6964(kind)``: what the packet has left of the soldiers (kind 0) or of one weapon."""
    return int.from_bytes(packet[0x32 + kind * 2:0x34 + kind * 2], 'little')


def _give_back_080b6a04(packet: bytearray, kind: int, amount: int) -> None:
    """``0x080B6A04(kind, amount)``: the stock grows to 9999 at most."""
    left = commands.gba_u16_capped_add_to_ptr_08071148(_stock_080b6964(packet, kind), amount, 0x270F)
    packet[0x32 + kind * 2:0x34 + kind * 2] = left.to_bytes(2, 'little')


def _take_080b6adc(packet: bytearray, kind: int, amount: int) -> None:
    """``0x080B6ADC(kind, amount)``."""
    left = commands.gba_u16_capped_subtract_08071194(_stock_080b6964(packet, kind), amount)
    packet[0x32 + kind * 2:0x34 + kind * 2] = left.to_bytes(2, 'little')


def _troops(packet: bytes, row: int) -> int:
    return int.from_bytes(packet[0x28 + row * 2:0x2A + row * 2], 'little')


def _fits_080b6fe0(packet: bytes, row: int, kind: int) -> bool:
    """``0x080B6FE0(row, kind)``: foot soldiers always fit, others need a weapon for each soldier of the row."""
    return kind == 0 or 0 < _troops(packet, row) <= _stock_080b6964(packet, kind)


def _is_siege(state) -> bool:
    """The attacked city defends itself behind its walls: packet mode 0 and ``*0x0200F3FC == 0``."""
    return state.gba_war_packet_020220e8_raw[2] == 0 and battle_records.city_work(state)[0x10] == 0


def _stocks(state) -> str:
    """What is left of the city's soldiers and weapons, as ``0x080B6BA0`` shows it beside the second grid."""
    packet = state.gba_war_packet_020220e8_raw
    names = ['兵士'] + [_unit_name(kind) for kind in range(1, 5)]
    return panel_text('army_stocks', _text(0x080FDD98)[3:] + ' ' + ' '.join(
        '%s%d' % (name, _stock_080b6964(packet, kind)) for kind, name in enumerate(names)
    ))


def _unit_name(kind: int) -> str:
    return _text(rom_tables.u32(0x081E1C0C + kind * 4))


def _say(state, text: str, wait: int) -> None:
    """``0x080B6C74`` and the wait ``0x0807F768(wait)``."""
    commands._gba_result_delay_0807f768(state, wait)
    commands._gba_keep_lines(state, (text,))


def _leaves(state, call: int) -> bool:
    """The cancel key in one of the grids: adopted advice cannot be dropped, and only the packet's flag 0x40 lets the player go."""
    if state.gba_work_half_020221fa:
        _say(state, _text(rom_tables.u32(0x081F91FC)), 3)
        return False
    return bool(state.gba_war_packet_020220e8_raw[0] & 0x40) and commands._gba_player_agrees_080b00d8(_text(0x080FDF64), call)


def _commander_stage_080b87dc(state) -> bool:
    """``0x080B87DC``: the grid of officers, a commander and two deputies a row; no for a confirmed cancel."""
    commands._gba_menu_window_080c5e80(state, 0x020221C8, 0x020221DC, (2, 3, 4, 2, 3, 5, 9, 3, 0xF3, 0))
    while True:
        cell = _pick_commander_cell(state)
        if cell == CANCEL:
            if _leaves(state, 0x080B8902):
                return False
            continue
        if cell == 0x0F:  # 決定
            if _leaders(state):
                return True
            continue
        row, col = divmod(cell, 3)
        officers = _officer_rows(state)[row]
        if col and officers[col - 1] == NONE:
            continue
        if officers[col] == NONE:
            _write_officer_080b8424(state, cell, 1)
        else:
            _remove_officer_080b8a28(state, cell, officers[col])


def _seats_080b7660(state) -> list[str]:
    """``0x080B7660`` for the fifteen seats: a commander and two deputies in each unit."""
    return [
        form_text('第%d部隊 %s %s') % (row + 1, _text(0x080FDF00 if col else 0x080FDF08), _name(state, officer))
        for row, officers in enumerate(_officer_rows(state)) for col, officer in enumerate(officers)
    ]


def _pick_commander_cell(state) -> int:
    packet = state.gba_war_packet_020220e8_raw
    closed = [
        row * 3 + col for row, officers in enumerate(_officer_rows(state)) for col, officer in enumerate(officers)
        if col and officers[col - 1] == NONE or not col and officer == NONE and row >= packet[0x41]
    ]
    title = _text(0x080FDF50).strip() % _text(0x081E1AD4) + '  ' + panel_text('army_seats', '%d/%d人' % (_placed_080b6e88(state), packet[0x40]))
    return commands._gba_player_menu_080c6478(title, (*_seats_080b7660(state), '決定'), 0x080B8874, closed)


def _write_officer_080b8424(state, cell: int, assign: int) -> None:
    """``0x080B8424(cell, assign)``: the officer list for one place; without ``assign`` it has no way back.

    An officer who already stands in the packet is marked in ``0x02010A10``, and choosing him leaves the list open. The ruler
    and the governor lose the mark again when they are refused as deputies.
    """
    row, col = divmod(cell, 3)
    packet = bytearray(state.gba_war_packet_020220e8_raw)
    if col == 0 and row >= packet[0x41]:
        return
    if _placed_080b6e88(state) >= packet[0x40] and _officer_rows(state)[row][col] == NONE:
        return _say(state, _text(0x080FDEBC) % packet[0x40], 1)
    if cell == 0 and _is_siege(state) and not packet[0] & 0x22:
        return _say(state, _text(0x080FDED4), 1)
    while True:
        officers = commands.gba_formation_candidates_020220e8(state)
        marks = commands._gba_marker_bytes_02010a10(state)
        chosen = commands._gba_player_officer_080af800(
            state, _text(0x080FDEEC) % _text(0x080FDF00 if col else 0x080FDF08), officers, 0x080B8640,
            can_leave=bool(assign), notes=tuple('配置済' if marks[index] & 1 else '' for index in range(len(officers))),
        )
        if chosen == CANCEL:
            return
        place = commands._gba_list_place_0201c770(state, chosen)
        officer = commands.gba_formation_candidates_020220e8(state)[place]
        marks = commands._gba_marker_bytes_02010a10(state)
        if marks[place] & 1 == 0:
            break
    if col and (commands._gba_is_ruler_08009040(state, officer) or commands._gba_is_governor_08007b9c(state, officer)):
        marks[place] = 0
        commands._gba_store_formation_marks_02010a10(state, marks)
        return _say(state, _text(0x080FDF10) % _text(0x081E1AA0), 1)
    if marks[place] & 0x10 == 0:
        marks[place] |= 1
        commands._gba_store_formation_marks_02010a10(state, marks)
    packet[4 + cell * 2:6 + cell * 2] = officer.to_bytes(2, 'little')
    state.gba_war_packet_020220e8_raw = bytes(packet)


def _remove_officer_080b8a28(state, cell: int, officer: int) -> None:
    """``0x080B8A28``: the officer of a place goes, and another must come when a deputy stands behind it.

    The governor of a besieged city is not in the list, so he stays (``0x080B8A40``). A commander without a deputy gives the
    soldiers and the weapons of his row back.
    """
    row, col = divmod(cell, 3)
    behind = NONE if col == 2 else _officer_rows(state)[row][col + 1]
    listed = commands.gba_formation_candidates_020220e8(state)
    if officer in listed:  # 0x080B83A8
        marks = commands._gba_marker_bytes_02010a10(state)
        marks[listed.index(officer)] &= 0x10
        commands._gba_store_formation_marks_02010a10(state, marks)
        packet = bytearray(state.gba_war_packet_020220e8_raw)
        packet[4 + cell * 2:6 + cell * 2] = b'\xFF\xFF'
        if col == 0 and behind == NONE:
            troops, kind = _troops(packet, row), packet[0x22 + row]
            _give_back_080b6a04(packet, 0, troops)
            if kind:
                _give_back_080b6a04(packet, kind, troops)
            packet[0x28 + row * 2:0x2A + row * 2] = bytes(2)
            packet[0x22 + row] = 0
        state.gba_war_packet_020220e8_raw = bytes(packet)
    if behind != NONE:
        _write_officer_080b8424(state, cell, 0)


def _troop_stage_080b8bd4(state) -> bool:
    """``0x080B8BD4``: soldiers and weapons of each row; no for a confirmed cancel."""
    commands._gba_menu_window_080c5e80(state, 0x020221E0, 0x020221F4, (0x0B, 3, 3, 2, 3, 5, 4, 3, 0xF3, 0))
    while True:
        cell = _pick_troop_cell(state)
        if cell == CANCEL:
            if _leaves(state, 0x080B8D22):
                return False
            continue
        row, col = divmod(cell, 3)
        if col == 0:
            _set_troops_080b7288(state, row)
        elif col == 1:
            _next_kind_080b74b4(state, row)
        elif _is_ready_080b7068(state):
            return True


def _pick_troop_cell(state) -> int:
    packet = state.gba_war_packet_020220e8_raw
    names, closed = [], []
    for row, officers in enumerate(_officer_rows(state)):
        who = form_text('第%d部隊 %s') % (row + 1, _name(state, officers[0]))
        names += [form_text('%s 兵数 %d') % (who, _troops(packet, row)), form_text('%s 兵科 %s') % (who, _unit_name(packet[0x22 + row])), '決定']
        if officers[0] == NONE:
            closed += [row * 3, row * 3 + 1]
        if row:
            closed.append(row * 3 + 2)
    title = _text(0x080FDFB0) + '  ' + _stocks(state)
    return commands._gba_player_menu_080c6478(title, names, 0x080B8C98, closed)


def _set_troops_080b7288(state, row: int) -> None:
    """``0x080B7288(row)``: 300 (30000 men) at most, and foot soldiers again when the weapons do not reach."""
    if _officer_rows(state)[row][0] == NONE:
        return
    packet = bytearray(state.gba_war_packet_020220e8_raw)
    kind, before = packet[0x22 + row], _troops(packet, row)
    pool = (before + _stock_080b6964(packet, 0)) & 0xFFFF
    most = min(0x12C, pool)
    chosen = commands._gba_player_amount_080b1064(_text(0x080FDDF0) % _text(0x081E1AD4), 0, most, 0x080B7326)
    if chosen == CANCEL:
        return
    packet[0x28 + row * 2:0x2A + row * 2] = chosen.to_bytes(2, 'little')
    packet[0x32:0x34] = (pool - chosen).to_bytes(2, 'little')
    if kind:
        _give_back_080b6a04(packet, kind, before)
        if _fits_080b6fe0(packet, row, kind):
            _take_080b6adc(packet, kind, chosen)
        else:
            packet[0x22 + row] = 0
    state.gba_war_packet_020220e8_raw = bytes(packet)


def _next_kind_080b74b4(state, row: int) -> None:
    """``0x080B74B4(row)``: the next weapon that reaches for the row; horses are left out behind the walls."""
    packet = bytearray(state.gba_war_packet_020220e8_raw)
    troops = _troops(packet, row)
    if _officer_rows(state)[row][0] == NONE or troops == 0:
        return
    kind = packet[0x22 + row]
    if kind:
        _give_back_080b6a04(packet, kind, troops)
    while True:
        if kind > 3:
            kind = 0
        elif kind == 0 and _is_siege(state):
            kind = 2
        else:
            kind += 1
        if _fits_080b6fe0(packet, row, kind):
            break
    packet[0x22 + row] = kind
    if kind:
        _take_080b6adc(packet, kind, troops)
    state.gba_war_packet_020220e8_raw = bytes(packet)


def _is_ready_080b7068(state) -> bool:
    """``0x080B7068``: whether the army may go as it stands."""
    packet = state.gba_war_packet_020220e8_raw
    flags, city, mode = packet[0], packet[1], packet[2]
    if (
        flags & 0x04
        and _placed_080b6e88(state) == commands.gba_city_selector_count_wrapper_080d058c(state, 0x10, city)
        and commands._gba_first_captive_080a830c(state, city) != NONE
        and not commands._gba_player_agrees_080b00d8(_text(0x080FDDC4), 0x080B70D2)
    ):
        return False
    led = False
    for row, (leader, *deputies) in enumerate(_officer_rows(state)):
        if leader == NONE:
            if deputies != [NONE, NONE]:
                return False
            continue
        led = led or bool(flags & 0x20) or bool(
            commands._gba_is_governor_08007b9c(state, leader) or commands._gba_is_ruler_08009040(state, leader)
        )
        if mode > 2 and not flags & 0x80 and _troops(packet, row) == 0:
            return False
    if not flags & 0x02 and _is_siege(state):
        return led
    return bool(_leaders(state))
