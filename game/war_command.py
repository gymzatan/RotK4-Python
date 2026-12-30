"""The player's 戦争 command ``0x08093C08``, the adviser's scheme in front of it ``0x080934EC`` and the launch ``0x08093388``."""

from __future__ import annotations

from ..data import battle_records, rom_tables

from ..data.rom_text import name_text
from . import commands as c
from .commands import GameState

NONE = 0xFFFF


def _half(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 2], 'little')


def _say(state: GameState, address: int, *words: str) -> None:
    c._gba_month_show_080b1540(state, c._gba_visit_text(address) % words, 0x15)


def _target_08093cb8(state: GameState, force: int, src: int, rows: tuple[int, ...]) -> tuple[int, int, int, int, int] | None:
    """The city, whether its battle already runs, the side, and how many officers and units that side still takes."""
    text = c._gba_visit_text
    while True:
        target = c._gba_ask_player({
            'branch': 'player_city_0801bbbc', 'stop_addr': 0x08093CC4, 'next_native': 0x0801BBBC,
            'cli_0801bbbc': text(0x080F4084), 'picker_rows_0801bbbc': c._gba_city_rows_0801bbbc(rows),
        }) & 0xFF
        if target == 0xFF:
            return None
        if c._gba_city_blocked_080aa790(state, target) == 0:
            return target, 0, 3, 10, 5
        relief = c.gba_war_reinforcement_half_080976c4(state, force, state.get_city(target))
        if not relief:
            _say(state, 0x080F40A0)
            continue
        if not c.gba_war_com_active_candidate_officers_08096738(state, state.get_city(src)):
            _say(state, 0x080F40B4)
            continue
        if not c._gba_player_agrees_080b00d8(text(0x080F40DC), 0x08093D78):
            continue
        c._gba_restore_city_work_080414ec(state, target)
        mode = 0 if c.gba_city_owner_force_080a8960(state, target) == force else 3
        officers = max(0, 10 - (len(battle_records.officers_08040ac0(state, mode, True)) & 0xFF))
        units = max(0, 5 - (len(battle_records.units_08040834(state, mode, True)) & 0xFF))
        if officers and units:
            return target, relief, mode, officers, units
        _say(state, 0x080F40F4, c._gba_city_name_shift_jis_080aa960(target), text(0x080F4118 if officers == 0 else 0x080F4128))
        _say(state, 0x080F4130, text(0x081E1AA0))


def _taken_along(item: int, low: int, high: int, stop_addr: int) -> int:
    """How much to take along; the cancel key takes the least."""
    amount = c._gba_player_carries_0801ace4(item, low, high, stop_addr)
    return low if amount == NONE else amount


def _room_08094052(state: GameState, stock: int, relief: int, mode: int, base_offset: int) -> int:
    """What the source can send of ``stock``: a side of a running battle holds at most 50000."""
    if not relief:
        return stock
    held = c._gba_battle_supply(state, 1 if mode == 3 else 0, base_offset)
    return min(stock, 0xC350 - held) & 0xFFFF


def war_command_08093c08(state: GameState) -> int:
    """``0x08093C08``: choose the city, form the army, load it and march; 1 when it has left."""
    from . import army_editor

    text = c._gba_visit_text
    force = state.gba_strategic_com_current_force_byte_0201069c
    src = state.gba_strategic_com_current_city_byte_020101b8
    source = state.get_city(src)
    listed = c._gba_war_targets_08096624(state, src)
    if listed['count_08096624'] == 0:
        _say(state, 0x080F4068, text(0x081E1A94))
        return 0
    if c.gba_city_soldiers_080a8724(state, source.id) == 0:
        _say(state, 0x080F407C, text(0x081E1AAC))
        return 0
    chosen = _target_08093cb8(state, force, src, tuple(bytes.fromhex(listed['list_020109ca'])[:-1]))
    if chosen is None:
        return 0
    target, relief, mode, officers, units = chosen
    if not relief and c.gba_city_selector_count_wrapper_080d058c(state, 0x20, src) > 1:
        if advice_gate_080934ec(state, src, target):
            return 0
    c._gba_work_clear_080c8afc_month(state)
    built = c.gba_war_packet_build_080971f4(state, src, mode, officers, units, relief)
    c.gba_editor_advice_lock_store_080b66a8(state, 0)
    leader = army_editor.edit_army_080b8e10(state, built)
    if leader == NONE:
        return 0
    packet = state.gba_war_packet_020220e8_raw
    used = sum(any(_half(packet, 4 + row * 6 + place * 2) != NONE for place in range(3)) for row in range(5))
    record = source.gba_runtime_raw_record
    rams = catapults = 0
    c._gba_army_panel_080b9418(state, src, mode == 3)
    if record[0x2B]:
        rams = _taken_along(0x081E1BD0, 0, min(record[0x2B], used), 0x08093FCE)
    if record[0x2A] and used != rams:
        catapults = _taken_along(0x081E1BCC, 0, min(record[0x2A], used - rams), 0x08094032)
    gold = _taken_along(0x081E1BD4, 0, _room_08094052(state, _half(record, 0x12), relief, mode, 0x2A), 0x080940CC)
    food = _taken_along(0x081E1BB4, 1, _room_08094052(state, _half(record, 0x14), relief, mode, 0x2E), 0x08094164)
    marching = (_half(record, 0x16) - _half(packet, 0x32)) & NONE
    state.gba_half_02010bd6 = marching
    ruler, foe = (c.gba_force_valid_word_080609b0(state, side) for side in (force, c.gba_city_owner_force_080a8960(state, target)))
    if not c._gba_counsel_0801efe4(
        state, 0x36B5 if food >= (marching // 3 + 1) * 30 else 0x36C4, target, (ruler, foe, NONE),
        text(0x080F40DC if relief else 0x080F4154),
    ):
        return 0
    launch_08093388(state, src, target, packet, leader, gold, food, catapults, rams, relief)
    return 1


def launch_08093388(
    state: GameState, src: int, dst: int, packet: bytes, leader: int, gold: int, food: int, catapults: int, rams: int, relief: int,
) -> None:
    """``0x08093388``: the army of ``packet`` leaves ``src`` and attacks ``dst`` or joins the battle there."""
    force = c.gba_city_owner_force_080a8960(state, src)
    c._gba_break_by_attack_08096678(state, force, c.gba_city_owner_force_080a8960(state, dst))
    c._gba_march_080969f0(state, src, dst, packet, leader, gold, food, catapults, rams, relief)
    if relief:
        c._gba_relief_notice_080932f0(state, force, dst)
    else:
        c._gba_war_attack_080930c0(state, force, src, dst)


def advice_gate_080934ec(state: GameState, src: int, dst: int) -> int:
    """``0x080934EC(src, dst)``: the adviser may offer a scheme before an attack on ``dst``; 1 gives the attack up for this time."""
    text, name, town = c._gba_visit_text, c._gba_officer_cli_name_08008034, c._gba_city_name_shift_jis_080aa960
    officers, targets = c._gba_scheme_slots_0800d430(state, src, dst, False)
    index = c._gba_pick_scheme_0800d9ac(state, officers)
    if index > 7:
        return 0
    officer = officers[index]
    if c._gba_chance_08071468(state, c.gba_profile_coefficient_08008674(state, officer, 0x50)) == 0:
        return 0
    partner = c._gba_officer_owner_force_08006f48(state, targets[index]) if index <= 1 else 0xFF
    other = ''
    if index == 1:
        tribe = state.gba_present_shared_record_table_0200e278_raw[(partner - 0x15) * 0x18:]
        other = name_text('force', partner, tribe.split(b'\x00', 1)[0].decode('shift_jis', errors=c.GBA_TEXT_ERRORS))
    elif index <= 3:
        other = name(state, targets[index])
    ruler = name(state, state.gba_global_0201069e)
    speaks = name(state, officer) + '：'  # 0x0809362C, 0x08093842: the window 0x0806EC30 with his name
    c._gba_keep_lines(state, (speaks + text(0x080F3EC0) % ruler,))
    c._gba_result_delay_0807f768(state, 2)
    if not c._gba_player_agrees_080b00d8(text(0x080F3EE8) % (ruler, name(state, officer)), 0x0809366A):
        return 0
    scheme = text(rom_tables.u32(0x081F82DC + index * 4))
    store = 0
    if index <= 1:
        line = text(0x080F3F10) % (name(state, officer), other, town(dst), scheme)
    elif index <= 3:
        line = text(0x080F3F38) % (town(dst), other, scheme)
    elif index == 4:
        line = text(0x080F3F60) % (town(dst), scheme)
    elif index == 5:
        store = c._gba_rng_advance_08071500(state, 2)
        line = text(0x080F3F84) % (town(dst), text(rom_tables.u32(0x081F82D4 + store * 4)), scheme)
    elif index == 6:
        line = text(0x080F3FA0) % (town(dst), scheme)
    else:
        line = text(0x080F3FC4) % (name(state, officer), scheme, town(dst))
    c._gba_keep_lines(state, (speaks + line,))
    c._gba_result_delay_0807f768(state, 1)
    if not c._gba_player_agrees_080b00d8(text(0x080F3FE8) % name(state, officer), 0x08093872):
        c._gba_sub_loyalty_08007070(state, officer, 1)
        return 0
    c._gba_add_loyalty_08007028(state, officer, 1)
    done = 0
    if index <= 1:
        done = _alliance_scheme_08093900(state, index, officer, partner, src, dst)
    elif index == 2:
        c._gba_betray_080a396c(state, dst, officer, targets[2])
    elif index == 3:
        c._gba_estrange_080a3594(state, dst, officer, targets[3])
        done = c._gba_officer_bit_080079cc(state, targets[3], 0x0400)
    elif index == 4:
        c._gba_spread_rumor_080a3e64(state, dst, officer, 1)
    elif index == 5:
        c._gba_arson_080a49c0(state, dst, officer, store + 1)
    elif index == 6:
        months = c._gba_player_amount_080b1064(text(rom_tables.u32(0x081F826C)), 1, 6, 0x08093B54)
        if months != NONE:
            c._gba_busy_08008eb0(state, officer)
            c._gba_timed_task_0801c87c(state, officer, 6, months)
            c._gba_set_search_area_08006efc(state, officer, c._gba_city_area_080acc44(dst))
            c._gba_month_show_080b1540(state, text(rom_tables.u32(0x081F8270)), 0)
            done = 1
    else:
        done = c._gba_plant_mole_080a3068(state, dst, officer)
    return int(bool(done) and c._gba_player_agrees_080b00d8(text(0x080F4000), 0x08093BE2))


def _alliance_scheme_08093900(state: GameState, index: int, officer: int, partner: int, src: int, dst: int) -> int:
    """``0x08093900``: an ally promises to attack ``dst`` as well (0), or a tribe to raid it (1); 1 when a tribe does."""
    scratch = c.gba_manual_diplomacy_reset_scratch_08095880_0809fe40(state)
    scratch[0x28] = 6 if index else 1
    scratch[1], scratch[2] = partner, dst
    scratch[8:10] = officer.to_bytes(2, 'little')
    if index:
        scratch[3] = c.gba_city_owner_force_080a8960(state, dst)
    else:
        scratch[0] = c._gba_force_city_08062344(state, partner)
    state.gba_diplomacy_scratch_0200ea94_raw = bytes(scratch)
    agreed = _envoy_talk_080939da(state, scratch[0x28], officer)
    current = state.gba_strategic_com_current_force_byte_0201069c
    pair = (partner, current) if index else (current, partner)
    if not agreed:
        c._gba_add_relation_08060b68(state, *pair, 5)
        return 0
    if not index:
        c._gba_force_put(state, current, 0x36, src)
    c._gba_joint_apply_descriptor_080a0798(state, *pair, dst, 0 if index else 1)
    c._gba_sub_relation_08060bb4(state, *pair, 3 if index else 5)
    return index


def _envoy_talk_080939da(state: GameState, command: int, officer: int) -> bool:
    """``0x0809DA84(2)`` takes the conditions of the envoy already named, ``0x0809DCCC(0)`` holds the talk."""
    c._gba_diplomacy_clear_state(state)
    state.gba_diplomacy_envoy_080a0c08 = officer
    while True:
        arranged = c._gba_diplomacy_envoy_0809da84(state, {}, command, agreed=True)
        if arranged.get('stop_addr', 0) == 0:
            break
        if arranged['branch'] == 'diplomacy_condition_080b00d8':
            state.gba_diplomacy_confirm_080b00d8 = int(c._gba_player_agrees_080b00d8(arranged['cli_080b00d8'], 0x0809DB26))
        else:
            c._gba_ask_player(arranged)
    while True:
        talked = c._gba_diplomacy_core_0809dccc(state, {})
        if talked.get('stop_addr', 0) == 0:
            break
        c._gba_ask_player(talked)
    c._gba_keep_lines(state, talked['cli_0809d490'])
    c._gba_diplomacy_clear_state(state)
    return talked['result_0809d490'] != 0
