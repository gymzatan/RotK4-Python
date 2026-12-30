"""A force without a city: the player's menu ``0x0801A508``, the computer's month ``0x08052618`` and the road ``0x08051AB0``."""

from __future__ import annotations

from collections.abc import Callable

from ..data import rom_tables
from . import commands as c
from . import registered_officers, system_menu
from .system_menu import _text
from .commands import GameState

NONE = 0xFFFF
_GOLD, _FOOD, _SOLDIERS, _TRAINING, _ORDER = 0x2C, 0x2E, 0x30, 0x32, 0x34


def _force(state: GameState) -> int:
    return state.gba_strategic_com_current_force_byte_0201069c


def _is_human(state: GameState, force: int) -> bool:
    return c.gba_force_human_by_id_080615d0(state, force) != 0


def _city(state: GameState) -> int:
    return c._gba_wandering_city_08061110(state, _force(state))


def _unowned(state: GameState, city: int) -> bool:
    return c.gba_city_owner_force_080a8960(state, city) == 0xFF


def _is_mole(state: GameState, officer: int) -> bool:
    return c._gba_unit_bit_08007ab4(state, officer, 8) != 0


def _say(state: GameState, text: str, sound: int = 0x15, wait: int = 3) -> None:
    c._gba_month_show_080b1540(state, text, sound, wait)


def _speak(state: GameState, officer: int, message: int, people: list[int]) -> str:
    text = c._gba_visit_say_0807732c(state, message, people)
    return c._gba_officer_cli_name_08008034(state, officer) + '：' + text


def _stock(state: GameState, offset: int) -> int:
    return c._gba_force_half(state, _force(state), offset)


def _put_stock(state: GameState, offset: int, value: int) -> None:
    c._gba_force_put(state, _force(state), offset, value, 2)


def _add_stock(state: GameState, offset: int, amount: int) -> None:
    cap = rom_tables.u16(0x080E4ECC + offset)
    _put_stock(state, offset, c.gba_u16_capped_add_to_ptr_08071148(_stock(state, offset), amount, cap))


# ---- the road --------------------------------------------------------------------------------------------------------
def at_war_08050764(state: GameState, shown: bool) -> bool:
    """``0x08050764``: nothing can be done in a city that is fought for."""
    city = _city(state)
    if not c._gba_city_blocked_080aa790(state, city):
        return False
    if shown:
        _say(state, _text(0x080E0850, c._gba_city_name_shift_jis_080aa960(city)), NONE)
    return True


def losses_080507c8(state: GameState, percent: int) -> None:
    """``0x080507C8`` keeps ``percent`` of the stores; training and order lose as much. The first draw is not used."""
    c._gba_rng_advance_08071500(state, 15)
    for offset in (_GOLD, _FOOD, _SOLDIERS):
        _put_stock(state, offset, c.gba_ratio100_080710a0(_stock(state, offset), percent))
    for offset in (_TRAINING, _ORDER):
        value = _stock(state, offset)
        _put_stock(state, offset, max(0, value - c.gba_ratio100_080710a0(value, percent)))


def followers_080508b0(state: GameState) -> None:
    """``0x080508B0``: 2000 to 2900 men join, trained and ordered to 50."""
    joined = c._gba_rng_advance_08071500(state, 10) + 20
    _add_stock(state, _SOLDIERS, joined)
    for offset in (_TRAINING, _ORDER):
        _put_stock(state, offset, c._gba_interp_080710d8(50, joined, _stock(state, offset), _stock(state, _SOLDIERS)))


def gains_08050950(state: GameState, gold: int, food: int, more_gold: int, more_food: int, drill: bool) -> None:
    """``0x08050950`` adds gold and food, and either a tenth to training and order or new soldiers."""
    _add_stock(state, _GOLD, c._gba_rng_advance_08071500(state, more_gold) + gold)
    _add_stock(state, _FOOD, c._gba_rng_advance_08071500(state, more_food) + food)
    if drill:
        for offset in (_TRAINING, _ORDER):
            _add_stock(state, offset, c.gba_ratio100_080710a0(_stock(state, offset), 10))
    else:
        followers_080508b0(state)


def hurt_08050a18(state: GameState, dies: bool) -> bool:
    """``0x08050A18``: a weak and unhurt officer of the force is wounded, or dies."""
    limit = 0x32 if dies else 0x3C
    weak = [
        officer for officer in c._gba_officers_from(state, c.gba_force_valid_word_080609b0(state, _force(state)))
        if c.gba_officer_effective_martial_08006af4(state, officer) < limit
        and c._gba_wound_08007d5c(state, officer) == 0
    ]
    c._gba_write_candidate_ids_020106a8(state, weak)
    if not weak:
        return False
    officer = weak[c._gba_rng_advance_08071500(state, len(weak))]
    if _is_human(state, _force(state)):
        _say(state, c._gba_force_name_08061ccc(state, c._gba_officer_owner_force_08006f48(state, officer)) + _text(0x080E8A18) + _text(
            0x080E0898, c._gba_officer_cli_name_08008034(state, officer), _text(0x080E08A8 if dies else 0x080E08B0), _text(0x081E1AC4),
        ))
    if dies:
        c._gba_remove_officer_0800a2f0(state, officer)
    else:
        c._gba_set_wound_08007d8c(state, officer, c._gba_rng_advance_08071500(state, 7) + 1)
    return True


def bandit_chief_08050be4(state: GameState) -> None:
    """``0x08050BE4``: the leader of the beaten bandits is caught; the player may take him in."""
    ruler = c.gba_force_valid_word_080609b0(state, _force(state))
    bandits = [officer for officer in range(1, 401) if c._gba_role_080071e0(state, officer) == 6]
    c._gba_write_candidate_ids_020106a8(state, bandits)
    chiefs = [
        officer for officer in bandits
        if c.gba_officer_profile_distance_080090ac(state, ruler, officer) <= 5
        and c.gba_officer_effective_martial_08006af4(state, officer) > 0x45
        and c.gba_officer_effective_intelligence_08006bac(state, officer) <= 0x32
        and c._gba_family_0800827c(state, officer) != 0
        and c._gba_parent_key_080082d0(state, officer) != NONE
    ]
    if not chiefs:
        return
    officer = chiefs[c._gba_rng_advance_08071500(state, len(chiefs))]
    city = c._gba_officer_city_byte_08006dc8(state, officer)
    c._gba_leave_hidden_list_08009b8c(state, city, officer)
    c._gba_enter_free_list_08009b28(state, city, officer)
    c._gba_keep_lines(state, (_speak(state, officer, 0x2AF8, [officer]),))
    c._gba_result_delay_0807f768(state, 2)
    _say(state, _text(0x080E08D4, c._gba_officer_cli_name_08008034(state, officer)), NONE)
    if c._gba_player_agrees_080b00d8(_text(0x080E08FC, _text(0x081E1A88)), 0x08050F02):
        c._gba_change_master_0800a0bc(state, officer, _force(state), 0xFF, 2)


def road_event_08050f84(state: GameState) -> bool:
    """``0x08050F84``: bandits on the way; yes when they drive the force back."""
    force = _force(state)
    human = _is_human(state, force)
    if c._gba_chance_08071468(state, 0x41) != 0:
        return False
    year = int.from_bytes(bytes(state.gba_scenario_header_raw)[:2], 'little')
    kind = 0 if c._gba_chance_08071468(state, max(0, 0xCF - year) * 5 & 0xFF) != 0 else 1
    if human:
        _say(state, _text(
            rom_tables.u32(0x081E48F0 + kind * 4), c._gba_officer_cli_name_08008034(state, c.gba_force_valid_word_080609b0(state, force)), _text((0x080E0978, 0x080E0988)[kind]),
        ), 0x15, 2)
    fought = _text(rom_tables.u32(0x081E48E8))
    roll = c._gba_rng_advance_08071500(state, 100)
    if roll <= 0x13:
        if human:
            _say(state, _text(0x080E0990, _text(0x081E1AA0)), 0x15, 2)
        losses_080507c8(state, 0x41)
        hurt = c._gba_chance_08071468(state, 10) != 0 and hurt_08050a18(state, False)
        if not hurt and c._gba_chance_08071468(state, 5) != 0:
            hurt_08050a18(state, True)
        return True
    if roll <= 0x2C:
        if human:
            _say(state, _text(0x080E09B8, fought, _text(0x081E1B04)), 0x15, 2)
        losses_080507c8(state, 0x4B)
        return False
    won = roll > 0x4A
    if human:
        _say(state, _text(
            0x080E0A08 if won else 0x080E09E0, fought, _text(0x081E1B04), _text(rom_tables.u32(0x081E48EC)),
        ), 0, 2)
    if not won:
        gains_08050950(state, 200, 1000, 100, 1000, True)
        return False
    gains_08050950(state, 300, 2000, 200, 2000, False)
    if human and kind == 1 and c._gba_chance_08071468(state, 0x23) != 0:
        bandit_chief_08050be4(state)
    return False


# ---- caught on the way -----------------------------------------------------------------------------------------------
def hired_08051240(state: GameState, officer: int, city: int) -> None:
    """``0x08051240``: the officer enters the service of the city's owner."""
    c._gba_set_role_08007210(state, officer, 4)
    c._gba_leave_wanderers_08009d64(state, c._gba_officer_owner_force_08006f48(state, officer), officer)
    c._gba_enter_free_list_08009b28(state, city, officer)
    c._gba_serve_in_city_0800a2ac(state, officer, city, 1)


def jailed_080512ac(state: GameState, officer: int, city: int) -> None:
    """``0x080512AC``: the officer is a prisoner of the city."""
    c._gba_leave_wanderers_08009d64(state, c._gba_officer_owner_force_08006f48(state, officer), officer)
    c._gba_enter_prison_08009c44(state, city, officer)
    c._gba_set_waiting_months_08007d24(state, officer, 0)


def changes_side_080512f8(state: GameState, officer: int) -> bool:
    """``0x080512F8``: would the caught officer serve the city's owner?"""
    loyalty = c._gba_loyalty_08006fc8(state, officer)
    owner = c._gba_officer_owner_force_08006f48(state, officer)
    ruler = NONE if owner == 0xFF else c.gba_force_valid_word_080609b0(state, owner)
    percent = 0x64
    if loyalty > 0x4F:
        # 0x0805135A asks for the same family only with the bit 0x10 of 0x02013500, and with that bit 0x08009120 answers 0
        if c.gba_officer_profile_distance_080090ac(state, ruler, officer) <= 5:
            faith = c.gba_profile_table_value_080082f4(state, officer)
            if faith > 7:
                percent = c.gba_u16_capped_subtract_08071194(loyalty + 6 * faith & 0xFF, 0x46) & 0xFF
    return c._gba_chance_08071468(state, percent) == 0


def judged_by_player_0805158c(state: GameState, ruler: int, officer: int) -> int:
    """``0x0805158C``: a human ruler hires (0), frees (1) or jails (2) a wandering officer."""
    _say(state, _text(0x080E0A7C, c._gba_officer_cli_name_08008034(state, ruler), c._gba_officer_cli_name_08008034(state, officer)), 0)
    agrees = changes_side_080512f8(state, officer)
    text = c._gba_visit_say_0807732c(state, 0x1B58, [officer, ruler])
    _say(state, text, NONE)  # 0x08051628: a box without a speaker
    while True:
        choice = c._gba_player_picks(c.GBA_MENU_WORDS_081F7234[0x1C][:3], 0x0805169A)
        c._gba_prisoner_line_0808beec(state, officer, ruler, choice, agrees)
        if choice != 0 or agrees:
            return choice


def judged_by_computer_08051720(state: GameState, officer: int) -> int:
    """``0x08051720``: a computer ruler hires (0), frees (1) or jails (2) a wandering officer."""
    if changes_side_080512f8(state, officer):
        return 0
    worth = sum(c._gba_stats(
        state, officer, c.gba_officer_effective_martial_08006af4, c.gba_officer_effective_intelligence_08006bac, c.gba_officer_effective_politics_08006d3c,
    ))
    return 2 if c._gba_chance_08071468(state, worth // 3 & 0xFF) != 0 else 1


def caught_080517a0(state: GameState, officer: int, city: int) -> bool:
    """``0x080517A0``: the city's ruler decides over an officer his guards have caught; no when he is freed."""
    force = _force(state)
    human = _is_human(state, force)
    owner = c.gba_city_owner_force_080a8960(state, city)
    owner_human = c._gba_city_human_080abc04(state, city) != 0
    choice = judged_by_player_0805158c(state, c.gba_force_valid_word_080609b0(state, owner), officer) if owner_human else judged_by_computer_08051720(state, officer)
    if choice == 1:
        return False
    if choice == 0:
        hired_08051240(state, officer, city)
    else:
        jailed_080512ac(state, officer, city)
    if c.gba_officer_any_item_0805f900(state, officer) != 0 and owner_human:
        c._gba_treasures_seized_0808ba3c(state, officer)
        c._gba_hand_over_items_0805fb58(state, officer, c.gba_force_valid_word_080609b0(state, owner))
    if human:
        _say(state, _text(
            0x080E0ABC, c._gba_force_name_08061ccc(state, force), c._gba_officer_cli_name_08008034(state, officer), c._gba_force_name_08061ccc(state, owner),
        ))
    return True


def guards_080518f8(state: GameState, officer: int, city: int) -> bool:
    """``0x080518F8``: do the guards of the city the force leaves catch this officer?"""
    if _unowned(state, city) or c._gba_chance_08071468(state, 0x46) != 0:
        return False
    if c._gba_is_ruler_08009040(state, officer) != 0:
        return False
    ruler = c.gba_force_valid_word_080609b0(state, c._gba_officer_owner_force_08006f48(state, officer))
    if c._gba_same_family_08009120(state, officer, ruler) != 0 or _is_mole(state, officer):
        return False
    best = max(c._gba_stats(
        state, officer, c.gba_officer_effective_martial_08006af4, c.gba_officer_effective_intelligence_08006bac, c.gba_officer_effective_politics_08006d3c,
    ))
    if c._gba_chance_08071468(state, c.gba_signed_quotient_080cbb6c(0x78 - best, 3) & 0xFF) == 0:
        return False
    return caught_080517a0(state, officer, city)


def moves_08051ab0(state: GameState, origin: int, target: int) -> None:
    """``0x08051AB0``: the whole force goes from one city to another; one officer at most is caught."""
    if _unowned(state, target) and road_event_08050f84(state):
        return
    caught = False
    for officer in c._gba_officers_from(state, c.gba_force_valid_word_080609b0(state, _force(state)), ahead=True):
        if not caught and guards_080518f8(state, officer, origin):
            caught = True
        else:
            c._gba_set_officer_city_08006dfc(state, officer, target)
    c._gba_set_wandering_city_0806113c(state, _force(state), target)


# ---- aid and the flag ------------------------------------------------------------------------------------------------
def asks_aid_08051e00(state: GameState, city: int) -> None:
    """``0x08051E00``: the ruler asks the owner of the city for gold and food."""
    c.gba_manual_diplomacy_reset_scratch_08095880_0809fe40(state)
    c._gba_talk_put_0200ea94(state, 0x28, 7)
    c._gba_talk_put_0200ea94(state, 0x00, city)
    c._gba_talk_put_0200ea94(state, 0x01, c.gba_city_owner_force_080a8960(state, city))
    c._gba_talk_put_0200ea94(state, 0x08, c.gba_force_valid_word_080609b0(state, _force(state)), 2)
    c._gba_talk_put_0200ea94(state, 0x0A, c._gba_rng_advance_08071500(state, 200) + 300, 2)
    c._gba_talk_put_0200ea94(state, 0x0C, c._gba_rng_advance_08071500(state, 300) + 1200, 2)
    c._gba_talk_with_player_0809dccc(state)


def raises_flag_08051f80(state: GameState, city: int) -> None:
    """``0x08051F80``: the force settles in an unowned city with everything it carries."""
    force = _force(state)
    c._gba_season_summary_080215ec(state, 2, _text(
        0x080E0C08, c._gba_force_name_08061ccc(state, force), c._gba_city_name_shift_jis_080aa960(city), _text(0x081E1B04),
    ))
    c._gba_transfer_city_080ac004(state, city, force)
    for officer in c._gba_officers_from(state, c.gba_force_valid_word_080609b0(state, force), ahead=True):
        c._gba_enter_city_08009924(state, city, officer)
    c._gba_set_city_field(state, city, 0x0C, c._gba_find_role_08009590(state, city, 2))
    c._gba_set_city_field(state, city, 0x0E, c._gba_find_role_08009590(state, city, 3))
    c._gba_set_wandering_city_0806113c(state, force, 0xFF)
    for offset, stored in ((_GOLD, 0x12), (_FOOD, 0x14)):
        c._gba_add_city_field(state, city, stored, _stock(state, offset))
        _put_stock(state, offset, 0)
    c._gba_add_city_soldiers_080a87c4(state, city, _stock(state, _SOLDIERS))
    _put_stock(state, _SOLDIERS, 0)
    for offset, stored in ((_TRAINING, 0x20), (_ORDER, 0x1F)):
        c._gba_set_city_field(state, city, stored, _stock(state, offset))
        _put_stock(state, offset, 0)


def won_over_0809b494(state: GameState, force: int, officer: int) -> bool:
    """``0x0809B494``: the ruler himself asks a free officer to join; no when the player thinks better of it."""
    if not c._gba_player_agrees_080b00d8(_text(0x080F5FEC, _text(0x081E1AF8)), 0x0809B4B8):
        return False
    ruler = c.gba_force_valid_word_080609b0(state, force)
    joins = 0
    distance = c.gba_officer_profile_distance_080090ac(state, ruler, officer)
    if not _is_mole(state, officer) and distance <= 10:
        politics, charm = c._gba_stats(state, ruler, c.gba_officer_effective_politics_08006d3c, c.gba_officer_metric_08006c64)
        joins = c._gba_chance_08071468(state, min(100, (politics + charm) // 3 * (0x4C - distance) // 0x7D))
    if joins != 0:
        c._gba_change_master_0800a0bc(state, officer, force, 0xFF, 2)
    lines: list[str] = []
    c._gba_recruit_presenter_0809a878(state, ruler, officer, 2, joins, 0, lines)
    c._gba_keep_lines(state, lines)
    return True


# ---- the player's month ----------------------------------------------------------------------------------------------
def march_08051b80(state: GameState) -> bool:
    """``0x08051B80``: 移動."""
    if at_war_08050764(state, True):
        return False
    city = _city(state)
    cities = c._gba_chosen_neighbors_080ac36c(state, 0x80, city)  # 0x08051BB6: with 0x80 every neighbour counts, and every city has one
    c._gba_store_city_list_020109ca(state, cities)
    c._gba_work_clear_080c8afc_month(state)  # 0x08051BCC
    while True:
        target = c._gba_ask_player({
            'branch': 'player_city_0801bbbc', 'stop_addr': 0x08051BF0, 'next_native': 0x0801BBBC,
            'cli_0801bbbc': _text(0x080E0B04, _text(0x081E1A88)), 'picker_rows_0801bbbc': c._gba_city_rows_0801bbbc(cities),
        }) & 0xFF
        if target == 0xFF:
            return False
        if not c._gba_city_blocked_080aa790(state, target):
            break
        _say(state, _text(0x080E0B14, c._gba_city_name_shift_jis_080aa960(target), _text(0x081E1AA0)), 0x15, 2)
    if not registered_officers._agrees_080b0138(_text(0x080E0B3C, c._gba_city_name_shift_jis_080aa960(target)), 1, 0x08051C82):
        return False
    moves_08051ab0(state, city, target)
    return True


def recruits_08051cc0(state: GameState) -> bool:
    """``0x08051CC0``: 登用."""
    if at_war_08050764(state, True):
        return False
    ids = c._gba_city_selector_ids_0800a9e4(state, _city(state), 0x40)
    c._gba_write_candidate_ids_020106a8(state, ids)
    if not ids:
        _say(state, _text(0x080E0B68, _text(0x081E1AAC)), 0x15, 2)
        return False
    c._gba_work_clear_080c8afc_month(state)  # 0x08051D2C
    again = False
    while True:
        row = c._gba_player_officer_080af800(state, _text(0x080E0B7C, _text(0x081E1A88)), ids, 0x08051D66, can_leave=True, again=again)
        again = True
        if row == NONE:
            return False
        if registered_officers._agrees_080b0138(_text(0x080E0B3C, c._gba_officer_cli_name_08008034(state, ids[row])), 1, 0x08051DBA):
            return won_over_0809b494(state, _force(state), ids[row])


def begs_08051ed4(state: GameState) -> bool:
    """``0x08051ED4``: 援助."""
    if at_war_08050764(state, True):
        return False
    city = _city(state)
    if _unowned(state, city):
        _say(state, _text(0x080E0BB4, _text(0x081E1AAC)), NONE)
        return False
    host = c.gba_city_representative_officer_080abd14(state, city)
    if not c._gba_player_agrees_080b00d8(_text(0x080E0BD0, c._gba_officer_cli_name_08008034(state, host)), 0x08051F50):
        return False
    asks_aid_08051e00(state, city)
    return True


def settles_0805213c(state: GameState) -> bool:
    """``0x0805213C``: 旗揚げ."""
    if at_war_08050764(state, True):
        return False
    city = _city(state)
    if not _unowned(state, city):
        _say(state, _text(
            0x080E0C2C, c._gba_force_name_08061ccc(state, c.gba_city_owner_force_080a8960(state, city)), _text(0x081E1AA0),
        ), 0x15, 2)
        return False
    if not c._gba_player_agrees_080b00d8(_text(0x080E0C48, c._gba_city_name_shift_jis_080aa960(city), _text(0x081E1A88)), 0x080521D0):
        return False
    c._gba_work_clear_080c8afc_month(state)  # 0x08052200
    raises_flag_08051f80(state, city)
    return True


def hears_08052220(state: GameState) -> bool:
    """``0x08052220``: 噂, one of five townsfolk talks about the city."""
    if at_war_08050764(state, True):
        return False
    city = _city(state)
    c._gba_rng_advance_08071500(state, 5)
    people = [c.gba_force_valid_word_080609b0(state, _force(state)), c.gba_city_valid_word_080abcd4(state, city)]
    text = c._gba_visit_say_0807732c(state, 0x2B0A if _unowned(state, city) else 0x2B01, people, city)
    c._gba_keep_lines(state, (text,))
    c._gba_result_delay_0807f768(state, 4)
    return False


def _rests_080acd00(state: GameState) -> bool:
    asked = c._gba_rest_080acd00(state)
    state.gba_rest_confirm_080b0138 = int(c._gba_player_agrees_080b00d8(str(asked['cli_080b0138']), asked['stop_addr']))
    return c._gba_rest_080acd00(state)['result_080acd00'] != 0


COMMANDS_081F8FE4: tuple[Callable[[GameState], bool], ...] = (
    march_08051b80, recruits_08051cc0, begs_08051ed4, settles_0805213c, hears_08052220,
)


def menu_0801a508(state: GameState) -> dict[str, object]:
    """``0x0801A508``: the player's commands for a force without a city, until one of them uses up the month.

    The information screens and the map cursor are answered by the command loop; ``gba_roving_open_0801994c``
    keeps the cell they belong to. The argument of the ROM only says how the map gets to the city (``0x08018EE8``).
    """
    city = _city(state)
    cell = state.gba_roving_open_0801994c
    if cell is None:
        state.gba_half_0200eb08 = 0
        c._gba_mark_byte_02013a84(state)
        c._gba_pan_0806dd78(state, city)
    while True:
        if cell is None:
            panel = c._gba_mark_work_080c8a94(state, city)
            cell = c._gba_player_menu_080c6478(str(panel['cli_080c860c']), (*c.GBA_MENU_WORDS_081F7234[0x09], '機能'), 0x080199F8)
        if cell == NONE:
            used = _rests_080acd00(state)
        elif cell == 7:
            row = c._gba_player_menu_080c6478('機能', system_menu.rows_080eae20(state), 0x08019ADE)
            used = row != NONE and system_menu.menu_080760f8(state, row) != 0
        elif cell > 4:
            state.gba_half_0200eb08 = state.gba_roving_open_0801994c = cell
            shown = c._gba_info_command_08072784(state) if cell == 5 else c._gba_map_city_picker_080190dc(state)
            if shown.get('stop_addr', 0) != 0:
                return shown
            state.gba_roving_open_0801994c = None
            used = False
        else:
            state.gba_half_0200eb08 = cell
            used = c._gba_command_080ad060(state, cell * 10)['result_080ad060'] != 0
        cell = None
        if used:
            c._gba_work_clear_080c8afc_month(state)
            return {'stop_addr': 0}


# ---- the computer's month --------------------------------------------------------------------------------------------
def _worth_080523d0(state: GameState, city: int) -> int:
    """``0x080523D0``: 3 for an unowned city, 2 beside one, 1 otherwise and 0 for a city at war."""
    if c._gba_city_blocked_080aa790(state, city):
        return 0
    if _unowned(state, city):
        return 3
    return 2 if any(_unowned(state, other) for other in c._gba_neighbors(city)) else 1


def _next_city_08052470(state: GameState, city: int) -> int:
    """``0x08052470``: one of the best neighbouring cities, or ``0xFF``."""
    worth = [(other, _worth_080523d0(state, other)) for other in c._gba_neighbors(city)]
    best = max((value for _other, value in worth), default=0)
    if best == 0:
        return 0xFF
    cities = [other for other, value in worth if value == best]
    return cities[c._gba_rng_advance_08071500(state, len(cities))]


def _finds_officer_080526f4(state: GameState, city: int, ruler: int) -> bool:
    """``0x080526F4``: a small force asks a free officer of the city to join."""
    if len(list(c._gba_officers_from(state, ruler))) > 3:
        return False
    ids = c._gba_listed_020106a8(state, c._gba_city_selector_ids_0800a9e4(state, city, 0x40))
    if not ids:
        return False
    officer = ids[c._gba_rng_advance_08071500(state, len(ids))]
    if _is_mole(state, officer):
        return False
    distance = c.gba_officer_profile_distance_080090ac(state, ruler, officer)
    if distance > 10:
        return False
    politics, charm = c._gba_stats(state, ruler, c.gba_officer_effective_politics_08006d3c, c.gba_officer_metric_08006c64)
    if c._gba_chance_08071468(state, min(100, (politics + charm) // 3 * (0x4C - distance) // 0x64)) == 0:
        return False
    c._gba_change_master_0800a0bc(state, officer, _force(state), 0xFF, 2)
    return True


def month_08052618(state: GameState) -> None:
    """``0x08052618``: what a computer force without a city does in its month."""
    if at_war_08050764(state, False):
        return
    force, city = _force(state), _city(state)
    ruler = c.gba_force_valid_word_080609b0(state, force)
    if _stock(state, _SOLDIERS) <= 0x31 and c._gba_chance_08071468(state, 10) != 0:
        drill = c._gba_chance_08071468(state, 0x1E) != 0
        gains_08050950(state, 100, 500, 50, 1000, drill)
    if _unowned(state, city):
        soldiers = _stock(state, _SOLDIERS)
        if soldiers > 0x32 and c._gba_chance_08071468(state, soldiers // 3 & 0xFF) != 0:
            raises_flag_08051f80(state, city)
            return
    if _finds_officer_080526f4(state, city, ruler):
        return
    if not _unowned(state, city):
        owner = c.gba_city_owner_force_080a8960(state, city)
        if _is_human(state, owner):
            if c._gba_chance_08071468(state, 0x19) != 0:
                asks_aid_08051e00(state, city)
                return
        elif (
            c.gba_force_alliance_term_08061da0(state, force, owner)
            and c.gba_auto_diplomacy_resource_precheck_0809bde4(state, force, city) != 0
            and c._gba_chance_08071468(state, 0x19) != 0
        ):
            _add_stock(state, _GOLD, c._gba_rng_advance_08071500(state, 200) + 300)
            _add_stock(state, _FOOD, c._gba_rng_advance_08071500(state, 300) + 1200)
            return
    target = _next_city_08052470(state, city)
    if target != 0xFF:
        moves_08051ab0(state, city, target)
