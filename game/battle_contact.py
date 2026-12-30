"""The blows of a battle and what they do: attacks, assault, cooperation, bow and catapult, fire arrows, the gate, pits, repair and the duel.

``0x08028CF0`` is the ordinary attack, ``0x0802F7B4`` the one after a walk, ``0x08046C14`` the duel.  Tricks, orders to a unit
and talks of a player's turn stand in ``battle_orders``.
"""

from __future__ import annotations

from typing import Any, Sequence

from .rom_rng import rng
from .rom_text import form_text, join_texts, numbers_text, panel_text, spoken_text
from .structures import EWRAM
from .battle_terrain import gba_battle_hex_distance, gba_battle_low_code_at
from ..game import commands, expansion_combat
from . import battle_init, battle_records, rom_tables
from .battle_records import cell_0805a780, men_0805acf8

GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR = 0x081E3678
# The third register of 0x08028990.
GBA_BATTLE_ATTACK_MODE_NORMAL = 1
GBA_BATTLE_ATTACK_MODE_ASSAULT = 2
GBA_BATTLE_ATTACK_MODE_REPEAT_INJURY = 3
GBA_BATTLE_RANGED_AFTER_HIT_SKIP_CHANCE = 0x61
GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS = (3, 4)
GBA_BATTLE_GATE_CAP_TABLE = bytes.fromhex(
    '825a6e64785a645046508246965a788c463c82643c5a467850506e46643c3c46'
    '8c6e4650468c5064783c5a'
)
GBA_BATTLE_GATE_OPEN_MESSAGE_ADDR = 0x080DA668
GBA_BATTLE_CONFUSION_STATUS_BIT = 0x0800
GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE: tuple[int, ...] = (0, 8, 10, 6, 5, 3, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0)
# 一騎討ち.
GBA_BATTLE_DUEL_NATIVE_COST_DELTA = 5
GBA_BATTLE_DUEL_DRAW_STATUS_CODE = 3
GBA_BATTLE_DUEL_WIN_STATUS_CODE = 8
GBA_BATTLE_DUEL_ROUND_COUNT = 20
GBA_BATTLE_DUEL_DIST2_MAX = 0x3D
GBA_BATTLE_DUEL_SCORE_MIN = 0x1194
GBA_BATTLE_DUEL_SCORE_HIGH_RATIO_MIN = 0x0FA0
GBA_BATTLE_DUEL_SCORE_LOW_RATIO_MAX = 0x16A8
GBA_BATTLE_DUEL_SCORE_MAX = 0x1964
GBA_BATTLE_UNIT_TYPE_INFANTRY = 0
GBA_BATTLE_UNIT_TYPE_CAVALRY = 1
GBA_BATTLE_UNIT_TYPE_XBOW = 2
GBA_BATTLE_UNIT_TYPE_STRONG_XBOW = 3
GBA_BATTLE_UNIT_TYPE_AUTO_XBOW = 4
GBA_BATTLE_UNIT_TYPE_RAM = 5
GBA_BATTLE_UNIT_TYPE_CATAPULT = 6
GBA_BATTLE_CELL_POSITION_BASE_TABLE: tuple[int, ...] = (
    0xFF, 6, 5, 9, 11, 13, 6, 5, 4, 6, 6, 6, 0xFF, 0xFF, 0xFF, 5,
)


# ---------------------------------------------------------------------------
# Basic state helpers
# ---------------------------------------------------------------------------


def _consume_presenter_wait_0807f5f0(place: int = 0x080372C2) -> int:
    """A loop over ``0x0807F5F0`` at ``place`` that ends when no key is held; one ``rand(1)`` for each sample.

    Behind the numbers over the units (``0x080372C2`` in ``0x08036E74``, ``0x08036E02`` in ``0x08036A4C``, both
    heard as ``0x080372C2``) a held key is followed by a second sample for bit ``0x2000``, which no key has.
    ``0x08028CF0``'s later ``rand(3)+1`` depends on these steps.
    """
    while commands._gba_key_poll_0807f5f0(None, place, _consume_presenter_timing_rand):
        if place == 0x080372C2:
            commands._gba_key_poll_0807f5f0(None, 0x080372D0, _consume_presenter_timing_rand)
    return 0


def _present_ranged_damage_popup_0802a4e0() -> None:
    """Advance LCG for ``0x0802A4E0 -> 0x080375E4(..., 1, 0)``.

    Thumb ``0x0802A4E0`` packs ``(target, damage)`` and calls
    ``0x080375E4`` with count=1 mode=0, which is ``0x08036E74`` then one
    ``0x0807F5F0``. COM / ``戦争=观看`` keys stay 0, so only that one
    ``rand(1)`` runs. The popup itself is presenter-only.
    """
    _consume_presenter_wait_0807f5f0()


def _ready_mark_off_080bbd8c(state: Any, officer: int) -> None:
    """``0x080BBD8C``: the picture of the unit loses its ready mark, and the words of the lit pictures are made anew."""
    if battle_init.darken_080bb714(state, officer):
        battle_init.sum_lights_080bb7c8(state)


def _present_impact_cell_0802b464(state: Any, actor_id: int) -> None:
    """Advance LCG for ``0x0802B464 -> 0x0803B4AC`` pixel-scatter RNG.

    Thumb ``0x0803B55A`` / ``0x0803B578`` each pass ``r0=0x10`` into
    ``0x08071500``. The remaining sprite/copy helpers in that body do not
    call ``0x08071500``. COM still needs both rolls so later
    ``0x0802A2D0`` / cost stay on the same LCG. Live Action 2 callers are
    ``0x0803B55F`` and ``0x0803B57D``. Before the shot ``0x080BBD8C`` takes the ready mark off the catapult's entry.
    """
    _ready_mark_off_080bbd8c(state, actor_id)
    rng.rand(16)
    rng.rand(16)


def _wait_for_the_numbers_08037880() -> None:
    """``0x080378D4`` / ``0x08037880``: the numbers over the units stay until one ``0x0807F5F0`` is done."""
    _consume_presenter_wait_0807f5f0()


def _consume_presenter_timing_rand(upper: int) -> int:
    return rng.rand(upper)


def battle_say(state: Any, message_id: int, *officers: int, wait: int = 2, speaker: int | str | None = None) -> str:
    """``0x080773B4`` / ``0x080773FC``: one officer's line, then ``0x0807F768(wait)``; ``0x080B01F0`` waits 2.

    The text itself may draw random numbers (codes 0x14 and 0x15), so it takes them from the battle's generator.
    The box ``0x080BC1FC`` shows the officer's name over the words; ``speaker`` is he, where the message does not name
    him first, or the word that ``0x080BC004`` gets in his place.
    """
    text = commands._gba_visit_say_0807732c(state, message_id, list(officers))
    who = officers[0] if speaker is None else speaker
    name = who if isinstance(who, str) else commands._gba_visit_officer_name(state, who)
    commands._gba_keep_lines(state, (spoken_text(name, text) if name else text,))
    commands._gba_result_delay_0807f768(state, wait)
    return text


def battle_text_0807f5b0(text_address: int, *words: Any) -> str:
    """``0x0807F5B0(text, words...)``: a sentence of the ROM; a word from 0x08000000 on is the address of a text."""
    text = commands._gba_visit_text(text_address)
    return text % tuple(commands._gba_visit_text(word) if isinstance(word, int) and word >= 0x08000000 else word for word in words)


def battle_box_080b1444(state: Any, text: str, wait: int = 3) -> None:
    """``0x080B1444(text, wait, sound)``: one sentence box of the battle, called through ``0x080B1540``, ``0x080B156C``,
    ``0x080B1590``, ``0x080B15B0`` and ``0x080B15D0``; it waits ``0x0807F768(wait)``.
    """
    commands._gba_keep_lines(state, (text,))
    commands._gba_result_delay_0807f768(state, wait)


def battle_numbers_080375e4(
    state: Any, numbers: Any, *, left: bool = False, attack: tuple[int, int] | None = None, gate: bool = False, picture: str = '',
) -> None:
    """The numbers that ``0x080375E4`` and ``0x08037330`` draw over the units or the gate, as one line; the wait is the caller's.

    ``numbers`` holds (officer, men): the lost men (mode 0), with ``left`` the men left, shown in hundreds (mode 1).
    A unit is named by its mark on the map; ``picture`` is the word for the picture before the number: a pitfall, or the kind of an
    attack (``0x0803BC54`` 一斉, ``0x0803C3C8`` 弓矢 and with a third argument of 1 火矢, ``0x0803BE38`` 突撃, ``0x0802B464`` 発石);
    an attack without one is the usual blow ``0x0803BA50``.
    The command line prints the map only with an order of a player, so in a battle without one the kind of the unit
    stands behind its mark. The ROM shows such a battle on the map when ``戦争`` is set to ``見る`` (``0x0801903C``).
    """
    from . import battle_units

    if not gate and any(who == 0xFFFF for who, _men in numbers):
        x, y = cell_0805a780(state, 0xFFFF)
        if x > 19 or y > 10:  # a number over a cell beside the map is not on the screen
            numbers, attack = tuple(row for row in numbers if row[0] != 0xFFFF), None
    watched = not any(battle_records.cached_human_080401f4(state, mode) for mode in range(6))
    marks = battle_units.unit_marks(state)

    def named(officer_id: int) -> str:
        if officer_id == 0xFFFF:  # nobody stands there: the number is over the cell of the record 0xFFFF
            return '({},{})'.format(*cell_0805a780(state, officer_id))
        if officer_id not in marks:  # he stands on a cell and in no ring
            return commands._gba_visit_officer_name(state, officer_id)
        kind = battle_init.GBA_BATTLE_UNIT_NAMES[battle_records.kind_0805ba08(state, officer_id)]
        return f'{marks[officer_id]} {kind}' if watched else marks[officer_id]

    def row(form: str) -> str:
        return join_texts('  ', (form_text(form) % (named(who), men // 100 if left else men) for who, men in numbers))

    if gate:
        shown = ' '.join(str(number) for number in numbers)
        line = f'城門の耐久 {shown}' if left else f'城門の損傷 {shown}'
    elif left:
        line = '残りの兵（百人） ' + row('%s %d')
    else:
        line = '兵の損失 ' + row('%s -%d')
    if attack is not None:
        line = (form_text('%s が城門を攻撃  ') % named(attack[0]) if gate else form_text('%s が %s を攻撃  ') % (named(attack[0]), named(attack[1]))) + line
    if picture:
        line = f'{picture}：' + line
    kind = ('gate_left' if left else 'gate_damage') if gate else 'men_left' if left else 'men_lost'
    unit = 100 if left and not gate else 1  # what is left of a unit is shown in hundreds of men
    facts = {'amounts': {kind: list(numbers) if gate else [{'officer_id': who, 'men': men // unit * unit} for who, men in numbers]}}
    if attack is not None:
        facts.update({'actor_officer_id': attack[0]} if gate else {'actor_officer_id': attack[0], 'target_officer_id': attack[1]})
    commands._gba_keep_lines(state, (numbers_text(kind, line, **facts),))


def battle_date_0803d138(state: Any) -> str:
    """The frame ``0x080BDAF0`` of the map: year, month, day, the place ``0x0803FBA0`` and the pictures of weather and wind."""
    city_work, battle_work = battle_records.city_work(state), battle_records.battle_work(state)
    if city_work[0x10] != 0 and city_work[0x0C] <= 0x1C:
        place = commands._gba_visit_text(rom_tables.u32(0x081E396C + 4 * city_work[0x0C]))
    else:
        place = commands._gba_city_name_shift_jis_080aa960(battle_work[7])
        if city_work[0x10] != 0:
            place += commands._gba_visit_text(0x080DD558)
    day = f'{state.current_year}年{state.current_month}月{battle_records.round_0200f450(state)}日'
    return panel_text(
        'battle_day', f'{day}  {place}  天候 {commands.GBA_BATTLE_WEATHER_NAMES[city_work[0x0D]]}  風 {battle_wind_0803d2a4(state)}',
    )


def battle_wind_0803d2a4(state: Any) -> str:
    """The picture of the wind: a calm (battle work ``+4`` is 2) or one of the six directions ``+3``."""
    work = battle_records.battle_work(state)
    return '無風' if work[4] == 2 else commands.GBA_BATTLE_WIND_NAMES[work[3]]


def battle_armies_080b62bc(state: Any) -> tuple[str, str]:
    """``0x080B62BC``: army, commander, men, food and gold of the attacker (above) and of the city's side."""

    def army(name: str, side: int, word: str, commander: str) -> str:
        chief = battle_records.primary_08040110(state, side)
        men = battle_records.side_soldiers_0802e014(state, side, False)
        food, gold = (commands._gba_battle_supply(state, side, at) for at in (0x2E, 0x2A))
        line = form_text('%s %s軍  大将 %s  兵士 %d  兵糧 %d  金 %d') % (
            word, battle_records.cached_name_080406f0(state, 3 * side), commands._gba_visit_officer_name(state, chief), men, food, gold)
        return panel_text(name, line, **{commander: chief}, amounts={'men': men, 'food': food, 'gold': gold})

    return army('battle_attacker', 1, '攻', 'actor_officer_id'), army('battle_defender', 0, '守', 'target_officer_id')


def battle_loss_080378d4(state: Any, officer_id: int, men: int, picture: str) -> None:
    """``0x080378D4(officer, men, 0)``: the number of lost men over the unit; it looks for a key once."""
    battle_numbers_080375e4(state, ((officer_id, men),), picture=picture)
    _wait_for_the_numbers_08037880()


def _effective_leadership_u8_0805b528(state: Any, officer: int) -> int:
    """``0x0805B528``: ``u8(0x080069D8(officer))``."""
    return commands.gba_officer_effective_leadership_080069d8(state, officer) & 0xFF


def _linked_root_leadership_0805b550(state: Any, officer: int) -> int:
    """``0x0805B550``: ``0x0805B528(0x0805A6B8(unit))``."""
    return _effective_leadership_u8_0805b528(state, battle_records.root_0805a6b8(state, officer))


def _nonroot_leadership_sum_u8_0805b580(state: Any, officer: int) -> int:
    """``0x0805B580``: the byte sum of ``0x0805B528`` of the officers behind the leader, also behind the head 0xFFFF."""
    members = commands._gba_members(state, battle_records.root_0805a6b8(state, officer))
    return sum(_effective_leadership_u8_0805b528(state, member) for member in members) & 0xFF


def _leadership_term(state: Any, officer: int) -> int:
    """``0x0805B550(unit) + floor(0x0805B580(unit) / 2)``."""
    return _linked_root_leadership_0805b550(state, officer) + (_nonroot_leadership_sum_u8_0805b580(state, officer) >> 1)


def _unit_officer_count(state: Any, officer: int) -> int:
    return len(battle_records.crew_of(state, officer))


def _effort_0805b8ec(state: Any, officer: int) -> int:
    """``0x0805B8EC``: the halfword sum of the efforts ``+0x07`` of the unit; ``0x08007EF4`` takes the first record for a wrong number."""
    return sum(commands._gba_b_byte(state, member, 0x07) for member in battle_records.crew_of(state, officer)) & 0xFFFF


def _capable(state: Any, officer: int, category: int) -> int:
    """How many officers of the unit know how to fight on foot (0), on horseback (1), with bows (2) or on ships (3)."""
    return len(battle_records.capable_0804d9ec(state, officer, category))


def _spirit(state: Any, officer: int) -> int:
    """Morale and training together."""
    return battle_records.training_0805aee8(state, officer) + battle_records.morale_0805af48(state, officer)


def gba_battle_combat_power_core(state: Any, officer: int, mode: int) -> int:
    """``0x080284DC(unit, mode)``: the fighting strength; the skills count only with the mode 0."""
    men, count = men_0805acf8(state, officer), _unit_officer_count(state, officer)
    quotient = commands._gba_unsigned_floor_quotient  # 0 when it divides by no officers
    share = men // 3 if count else men  # 0x0802851A
    average = quotient(men, count)
    if average > 10000:
        share = max(0, share - (average - 10000) // 4)
    kind, skill = battle_records.kind_0805ba08(state, officer), 0
    if mode == 0:
        if battle_records.lake_0803ef78(state):
            skill = 300 * _capable(state, officer, 3)
        elif kind == GBA_BATTLE_UNIT_TYPE_INFANTRY:  # 0x0805BA38
            skill = 150 * _capable(state, officer, 0)
        elif kind == GBA_BATTLE_UNIT_TYPE_CAVALRY:  # 0x0805BA64
            skill = 300 * _capable(state, officer, 1)
    effort = quotient(_effort_0805b8ec(state, officer), count) // 3
    worth = _leadership_term(state, officer) + effort + quotient(skill, count) + _spirit(state, officer)
    return worth * commands.gba_isqrt_08070fb0(share) // 5


def gba_battle_ordinary_fire_ignite_0802a674(state: Any, x: int, y: int) -> None:
    """``0x0802A674(x, y)``: the cell burns, it is drawn (``0x08035E50``), and who stands there loses men (``0x0803353C``)."""
    from .battle_loop import _battle_everyturn_fire_damage_0803353c

    battle_records.burn_0803e968(state, x, y, True)
    battle_init.draw_cell_08035e50(state, x, y)
    _battle_everyturn_fire_damage_0803353c(state, x, y)


def gba_battle_cell_position_base(state: Any, x: int, y: int) -> int:
    """``0x0802876C(x, y)``: what the ground, a fire and the weather give the defender."""
    worth = GBA_BATTLE_CELL_POSITION_BASE_TABLE[battle_records.ground_0803ec88(state, x, y)]
    if battle_records.fire_0803e8ec(state, x, y):
        worth = max(0, worth - 2)
    weather, castle = battle_records.city_work(state)[0x0D], battle_records.castle_0803f000(state)
    return max(0, worth - {3: 1 if castle else 2, 4: 2 if castle else 4}.get(weather, 0))


def gba_battle_matchup_modifier(state: Any, officer: int, other: int) -> int:
    """``0x08028820(officer, other)``: the ground of the first and how much higher or lower the second stands."""
    cell, height = cell_0805a780(state, officer), battle_records.height_0803eda0
    worth = gba_battle_cell_position_base(state, *cell)
    above = height(state, *cell) - height(state, *cell_0805a780(state, other))
    return worth + above & 0xFF if above > 0 else max(0, worth + above)


def gba_battle_position_adjusted_power(state: Any, officer: int, other: int, power: int) -> int:
    """``0x080288D4(officer, other, power)``: the strength on the ground of the unit against the other one."""
    return commands.gba_mul_div_floor_0807104c(power, gba_battle_matchup_modifier(state, officer, other) + 1, 10) + 1 & 0xFFFF


def gba_battle_damage_random_block(men: int, part: int, whole: int) -> int:
    """``0x0802892C(men, part, whole)``: 80 to 120 hundredths of the part and up to 50 more."""
    hundredths, more = rng.rand(0x29) + 0x50, rng.rand(0x32) + 1
    return men * hundredths // 100 * part // whole + more


def gba_battle_mutual_damage_resolver(state: Any, officer: int, target: int, mode: int) -> tuple[int, int]:
    """``0x08028990(officer, target, mode)``: one blow and the answer to it, how many men the target and the attacker lose.

    The mode 1 shows the losses before the attacker's are taken; a charge, 2, hits less hard; 3 is a fight between friends.
    """
    target_men, men = men_0805acf8(state, target), men_0805acf8(state, officer)
    target_power = gba_battle_position_adjusted_power(state, target, officer, gba_battle_combat_power_core(state, target, 0))
    power = gba_battle_position_adjusted_power(state, officer, target, gba_battle_combat_power_core(state, officer, 0))
    ratio = commands._gba_banner_ratio_08071278(target_power, power)
    against, own = ratio * ratio, (100 - ratio) * (100 - ratio)
    target_block, block = target_men // (28 if mode == GBA_BATTLE_ATTACK_MODE_ASSAULT else 16) + 1, men // 16 + 1
    blow = gba_battle_damage_random_block(target_block, own, against + own) + block * (rng.rand(10) + 5) // target_block & 0xFFFF
    if battle_records.siege_0805bb6c(state, target):
        blow >>= 1
    battle_records.lose_men_0805ad9c(state, target, blow)
    answer = gba_battle_damage_random_block(block, against, against + own) + target_block * (rng.rand(15) + 5) // block & 0xFFFF
    losses = min(target_men, blow), min(men, answer)
    if mode == GBA_BATTLE_ATTACK_MODE_NORMAL:
        battle_numbers_080375e4(state, tuple(zip((target, officer), losses)), attack=(officer, target))
        _consume_presenter_wait_0807f5f0()
    battle_records.lose_men_0805ad9c(state, officer, answer)
    return losses


def tire_0805b88c(state: Any, officer: int, amount: int) -> None:
    """``0x0805B88C``: the effort ``+0x07`` of every officer of the unit grows (``0x08007F54``), up to 250."""
    for member in battle_records.crew_of(state, officer):
        battle_records.tire_08007f54(state, member, amount)


def _beaten(state: Any, officer: int, victor: int) -> None:
    """``0x0805E788(officer, 0x0805BC24(victor), 1, 0)``: nobody is left of the unit."""
    from . import battle_units

    battle_units.taken_0805e788(state, officer, commands._gba_unit_mode_0805bc24(state, victor), 1, 0)


def _acted(state: Any, officer: int) -> None:
    """The end of every attack: ``0x0805C194`` takes the readiness that is left, ``0x0805B88C`` makes the unit weary by 1 to 3."""
    battle_records.spend_all_0805c194(state, officer)
    tire_0805b88c(state, officer, rng.rand(3) + 1)


# ---------------------------------------------------------------------------
# Top-level battle commands: 消火 / 門の修復
# ---------------------------------------------------------------------------


def may_strike_gate_0802bdb4(state: Any, officer: int, x: int, y: int) -> bool:
    """``0x0802BDB4``: can the unit of side 1 strike the closed gate of the cell?"""
    here = battle_records.cell_0805a780(state, officer)
    if battle_records.side_0805bd18(state, officer) == 0 or battle_records.ground_0803ec88(state, x, y) != 0x0D:  # nor where there is no gate
        return False
    if battle_records.gate_0803eea8(state) == 0 or battle_records.ground_0805c470(state, officer) == 0x0F:
        return False
    kind = battle_records.kind_0805ba08(state, officer)
    if kind == GBA_BATTLE_UNIT_TYPE_CATAPULT:
        apart, mix = gba_battle_hex_distance(*here, x, y), battle_records.height_0803eda0(state, *here) - battle_records.height_0803eda0(state, x, y)
        return 0x18 < apart * apart + mix * mix <= 0x34
    if kind == GBA_BATTLE_UNIT_TYPE_RAM:  # its second cell counts
        here = battle_records.second_cell(state, *here)[:2]
    return gba_battle_hex_distance(*here, x, y) == 1


def _gate_open_tail(state: Any) -> None:
    """``0x0802B800``: the attackers' main ring gains 15 of morale; ``0x0802B858``: the city's loses half of its own.

    Both pass over a unit that is not on the map (``0x0805BD98``).
    """
    for unit in battle_records.units_08040834(state, 3, False):
        battle_records.cheer_0805afec(state, unit, 0x0F)
    for unit in battle_records.units_08040834(state, 0, False):
        battle_records.dishearten_0805afa8(state, unit, battle_records.morale_0805af48(state, unit) >> 1)


def gba_battle_gate_assault_apply_0802bb14(state: Any, officer: int) -> None:
    """``0x0802BB14(officer, x, y)``: the unit strikes the gate ``0x0200F3EC+0x11``; the cell only says where the pictures are drawn."""
    gate, kind = battle_records.gate_0803eea8(state), battle_records.kind_0805ba08(state, officer)
    power = gba_battle_combat_power_core(state, officer, 1) & 0xFFFF
    if battle_records.siege_0805bb6c(state, officer):
        share = commands.gba_mul_div_floor_0807104c(power, 100, power + (gate * 200 & 0xFFFF) & 0xFFFF)
        damage = 2 * (share // (4 if kind == GBA_BATTLE_UNIT_TYPE_RAM else 8) + rng.rand(2) + 1) & 0xFFFF
    else:
        drawn = rng.rand(3)
        if battle_records.pass_0803efbc(state):
            damage = power // 2000 + rng.rand(3) + 2 & 0xFFFF  # 0x0802BC3E draws anew
        else:
            damage = power // 3000 + drawn + 1 & 0xFFFF
    if kind == GBA_BATTLE_UNIT_TYPE_CATAPULT:
        _present_impact_cell_0802b464(state, officer)
    elif kind == GBA_BATTLE_UNIT_TYPE_RAM:
        _ready_mark_off_080bbd8c(state, officer)  # 0x0802B73E in 0x0802B750
    # 0x08037330 shows the damage (0x08036E74) and then what is left (0x08036A4C), each with one 0x0807F5F0.
    battle_numbers_080375e4(state, (min(damage, gate) * 100,), attack=(officer, officer), gate=True)
    _consume_presenter_wait_0807f5f0()
    gate = max(0, gate - damage)
    battle_records.put_city(state, 0x11, bytes((gate,)))  # 0x0803EEF8
    battle_numbers_080375e4(state, (gate,), left=True, gate=True)
    _consume_presenter_wait_0807f5f0()
    _acted(state, officer)
    if gate == 0:
        battle_box_080b1444(state, battle_text_0807f5b0(GBA_BATTLE_GATE_OPEN_MESSAGE_ADDR))
        _gate_open_tail(state)


def gba_battle_gate_cell_assault_0802bf6c(state: Any, gate_x: int, gate_y: int) -> int:
    """``0x0802BF6C(x, y)``: the chosen unit ``0x0200FA3C`` strikes the gate if it can."""
    selected = state.battle.current_selected_officer_id
    if not may_strike_gate_0802bdb4(state, selected, gate_x, gate_y):
        return 0
    gba_battle_gate_assault_apply_0802bb14(state, selected)
    return 1


# ---------------------------------------------------------------------------
# Ranged / catapult enemy-target helpers
# ---------------------------------------------------------------------------


def _terrain_mix_between_units(state: Any, actor: int, target: int) -> int:
    """``0x0803F3A0``: the difference of the heights on which the two stand."""
    cell = battle_records.cell_0805a780
    return abs(battle_records.height_0803eda0(state, *cell(state, actor)) - battle_records.height_0803eda0(state, *cell(state, target)))


def _same_band(actor_tag: int, target_tag: int) -> bool:
    """Both on a wall (10), or neither on a wall nor in a gate (15)."""
    return actor_tag == target_tag == 10 or actor_tag not in (10, 15) and target_tag not in (10, 15)


def in_range_0802c0c4(state: Any, officer: int, apart: int) -> bool:
    """``0x0802C0C4``: how far the crossbows shoot over a field: 3, the strong ones 4 cells."""
    return apart <= {GBA_BATTLE_UNIT_TYPE_XBOW: 3, GBA_BATTLE_UNIT_TYPE_STRONG_XBOW: 4, GBA_BATTLE_UNIT_TYPE_AUTO_XBOW: 3}.get(
        battle_records.kind_0805ba08(state, officer), -1)


def in_range_0802c138(state: Any, officer: int, apart: int, mix: int) -> bool:
    """``0x0802C138``: the same in a castle, with the difference of the heights."""
    return apart * apart + mix * mix <= {GBA_BATTLE_UNIT_TYPE_XBOW: 0x3D, GBA_BATTLE_UNIT_TYPE_STRONG_XBOW: 0x55, GBA_BATTLE_UNIT_TYPE_AUTO_XBOW: 0x48}.get(
        battle_records.kind_0805ba08(state, officer), -1)


def may_shoot_0802c1e4(state: Any, officer: int, target: int, apart: int) -> bool:
    """``0x0802C1E4``, order 2 of the enemy menu, 弩射: in a field ``0x0802C0C4``, in a castle ``0x0802C138`` by the heights."""
    own, there = battle_records.ground_0805c470(state, officer), battle_records.ground_0805c470(state, target)
    if own == 15:
        return False
    if not battle_records.castle_0803f000(state) or _same_band(own, there):
        return in_range_0802c0c4(state, officer, apart)
    return in_range_0802c138(state, officer, apart, _terrain_mix_between_units(state, officer, target))


def may_bombard_0802c560(state: Any, officer: int, target: int, apart: int) -> bool:
    """``0x0802C560``, order 6 of the enemy menu, 発石: a catapult in a castle, 3 to 6 cells away, on walls and bridges by the heights."""
    if not battle_records.castle_0803f000(state) or battle_records.kind_0805ba08(state, officer) != GBA_BATTLE_UNIT_TYPE_CATAPULT:
        return False
    if battle_records.ground_0805c470(state, target) not in (10, 15):
        return 3 <= apart <= 6
    mix = _terrain_mix_between_units(state, officer, target)
    return 9 < apart * apart + mix * mix <= 0x62


def gba_battle_ranged_score_core(state: Any, officer: int, mode: int) -> int:
    """``0x08029F04(unit, mode)``: the strength at shooting; the skill counts only with the mode 0."""
    skill = 225 * _capable(state, officer, 2) if mode == 0 else 0
    effort = commands._gba_unsigned_floor_quotient(_effort_0805b8ec(state, officer), _unit_officer_count(state, officer)) // 3
    worth = (_leadership_term(state, officer) + skill + effort + _spirit(state, officer)) // 2
    return worth * men_0805acf8(state, officer) // 1600 + 1


def _shot_share(state: Any, officer: int, target: int, mode: int, guard: int, least: int) -> int:
    """The part arrows and stones have alike: the strength against the men the other does not cover, over his ``guard`` and his ground."""
    muldiv = commands.gba_mul_div_floor_0807104c
    strength, cover = gba_battle_ranged_score_core(state, officer, mode), gba_battle_ranged_score_core(state, target, mode)
    share = muldiv(strength, commands.gba_isqrt_08070fb0(men_0805acf8(state, target) - cover & 0xFFFF), guard)
    return muldiv(share, 6, gba_battle_matchup_modifier(state, target, officer) + least)


def gba_battle_ranged_damage_core(state: Any, officer: int, target: int) -> int:
    """``0x0802A06C(officer, target)``: the men a volley costs."""
    apart, muldiv = battle_records.distance_0802cb60(state, officer, target), commands.gba_mul_div_floor_0807104c
    if battle_records.castle_0803f000(state) and not _same_band(
            battle_records.ground_0805c470(state, officer), battle_records.ground_0805c470(state, target)):
        apart = (apart * apart + _terrain_mix_between_units(state, officer, target) ** 2) // 11
    share = _shot_share(state, officer, target, 0, 225 * (apart + 1), 2)
    kind = battle_records.kind_0805ba08(state, officer)
    if kind == GBA_BATTLE_UNIT_TYPE_STRONG_XBOW:
        share = muldiv(share, 3, 2)
    elif kind == GBA_BATTLE_UNIT_TYPE_AUTO_XBOW:
        share = share * 2 & 0xFFFF
    return muldiv(share, rng.rand(40) + 80, 100) + 10 & 0xFFFF


def gba_battle_catapult_damage_core(state: Any, officer: int, target: int) -> int:
    """``0x0802B4F8(officer, target)``: the men a stone costs, without the 200 of ``0x0802B620``."""
    guard = {10: 350, 15: 250}.get(battle_records.ground_0805c470(state, target), 300)
    share = _shot_share(state, officer, target, 1, guard, 1)
    return commands.gba_mul_div_floor_0807104c(share, rng.rand(40) + 80, 100) + 10 & 0xFFFF


def _shot(state: Any, officer: int, target: int, damage: int, stone: bool) -> None:
    """What ``0x0802A538`` and ``0x0802B620`` do with the damage: the losses, the wounded, and the end of the turn of the unit."""
    men = men_0805acf8(state, target)
    battle_numbers_080375e4(
        state, ((target, min(damage, men) if stone else damage),), attack=(officer, target), picture='発石' if stone else '弓矢')
    if stone:
        _wait_for_the_numbers_08037880()
    else:
        _present_ranged_damage_popup_0802a4e0()
    left = battle_records.lose_men_0805ad9c(state, target, damage)
    battle_numbers_080375e4(state, ((target, left),), left=True)
    _wait_for_the_numbers_08037880()
    if left == 0:
        _beaten(state, target, officer)
    else:
        gba_battle_ranged_after_hit_tail_0802a2d0(state, officer, target, stone, stone)
    _acted(state, officer)


def gba_battle_apply_ranged_attack(state: Any, officer: int, target: int) -> None:
    """``0x0802A538(officer, target)``: 弓矢."""
    _shot(state, officer, target, gba_battle_ranged_damage_core(state, officer, target), False)


def gba_battle_apply_catapult_bombard(state: Any, officer: int, target: int) -> None:
    """``0x0802B620(officer, target)``: 投石, always 200 men more than ``0x0802B4F8`` says."""
    damage = gba_battle_catapult_damage_core(state, officer, target) + 200 & 0xFFFF
    _present_impact_cell_0802b464(state, officer)
    _shot(state, officer, target, damage, True)


# ---------------------------------------------------------------------------
# Direct assault helpers (v50, 突撃)
# ---------------------------------------------------------------------------


def _martial_sum_0805b310(state: Any, officer: int) -> int:
    """``0x0805B310``: the halfword sum of the martial ``0x08006AF4`` of the unit."""
    martial = commands.gba_officer_effective_martial_08006af4
    return sum(martial(state, member) for member in battle_records.crew_of(state, officer)) & 0xFFFF


def may_charge_0802c028(state: Any, officer: int, target: int) -> bool:
    """``0x0802C028``, order 4 of the enemy menu, 突撃: always in a field but not on a lake; in a castle no engine, fire or bridge."""
    if not battle_records.castle_0803f000(state):
        return not battle_records.lake_0803ef78(state)
    if battle_records.siege_0805bb6c(state, officer) or battle_records.siege_0805bb6c(state, target) or battle_records.burning_0805c614(state, target):
        return False
    return 15 not in (battle_records.ground_0805c470(state, officer), battle_records.ground_0805c470(state, target))


def charge_score_08023d2c(state: Any, officer: int, enemy: int) -> int:
    """``0x08023D2C``: how good a charge is, the power of the two in per cent, half as much again against a commander; 0 up to 0x31.

    The unit must stand beside the enemy, as the byte ``0x0200EFFE`` of its only caller ``0x08024934`` asks.
    """
    if battle_records.distance_0802cb60(state, officer, enemy) > 1 or not may_charge_0802c028(state, officer, enemy):
        return 0

    def power(one: int, other: int) -> int:
        return gba_battle_position_adjusted_power(state, one, other, gba_battle_combat_power_core(state, one, 0))

    score = commands._gba_banner_ratio_08071278(power(officer, enemy), power(enemy, officer))
    if battle_records.commander_0805bea8(state, enemy):
        score = score * 3 >> 1
    return score if score > 0x31 else 0


def gba_battle_assault_followup_chance(state: Any, officer: int, target: int) -> bool:
    """``0x08028F08(officer, target)``: does the charge drive the other back?"""
    own = _martial_sum_0805b310(state, officer) // 3 + _spirit(state, officer)
    against = _martial_sum_0805b310(state, target) // 2 + _spirit(state, target)
    chance = max(0, own - against) + rng.rand(10)
    return rng.rand(100) < chance


def gba_battle_assault_followup_placement_gate(state: Any, officer: int, target: int) -> tuple[int, int] | None:
    """``0x08028FF0(officer, target)``: the cell behind the target that the charge reaches, if the chance came and the cell is free."""
    if not gba_battle_assault_followup_chance(state, officer, target):
        return None
    direction = battle_records.direction_0803f8d0(state, officer, target)
    x, y, ground = battle_records.step_0803f7b8(state, *cell_0805a780(state, target), direction)
    if ground in (0, 0x0F) or battle_records.occupant_0803df98(state, x, y) != battle_records.NOBODY or battle_records.fire_0803e8ec(state, x, y):
        return None
    return None if ground == 5 and battle_records.horsemen_0805ba64(state, officer) else (x, y)


def gba_battle_assault_wound_side_chooser(state: Any, actor_id: int, target_id: int) -> int:
    """``0x080290C8(actor, target)``: seldom one of the two units gets a wounded officer; 0xFFFF for neither."""
    if rng.rand(100) < 98:
        return battle_records.NOBODY
    a15, t15 = battle_records.morale_0805af48(state, actor_id), battle_records.morale_0805af48(state, target_id)
    a_men, t_men = battle_records.men_0805acf8(state, actor_id), battle_records.men_0805acf8(state, target_id)
    if abs(a15 - t15) > 0x13:
        return actor_id if a15 < t15 else target_id
    if abs(a_men - t_men) >= 2 * min(a_men, t_men):
        return actor_id if a_men < t_men else target_id
    return actor_id if rng.rand(100) < 0x46 else target_id


def _whom_it_wounds_08028dc8(state: Any, unit: int) -> int:
    """``0x08028DC8(unit)``: the weakest officer without a wound, nobody above martial 100; 0xFFFF without one."""
    best, best_m = battle_records.NOBODY, 0x64
    for member in battle_records.crew_of(state, unit):
        if commands._gba_wound_08007d5c(state, member):
            continue
        martial = commands.gba_officer_effective_martial_08006af4(state, member)
        if martial < best_m or (martial == best_m and (best == battle_records.NOBODY or rng.rand(100) >= 0x32)):
            best, best_m = member, martial
    return best


def _charges(state: Any, actor: int) -> int:
    """How often ``0x08029354`` strikes after the first blow: ``rand(5)``, the average of ``0x080084B0`` over the unit and one."""
    crew = battle_records.crew_of(state, actor)
    trait = sum(commands.gba_profile_table_value_080084b0(state, officer) for officer in crew) & 0xFFFF
    return rng.rand(5) + commands._gba_unsigned_floor_quotient(trait, len(crew)) + 1 & 0xFFFF


def gba_battle_assault_wound_apply_shell(state: Any, actor_id: int, target_id: int, unit: int) -> None:
    """``0x080291E0``: an officer of the unit that ``0x080290C8`` chose is wounded, and one sentence tells it."""
    wounded = _whom_it_wounds_08028dc8(state, unit)
    if wounded == battle_records.NOBODY:
        return
    roll = rng.rand(100)
    wound = (1 if roll <= 0x3B else 2 if roll <= 0x59 else 3) // 3 + 1
    commands._gba_set_wound_08007d8c(state, wounded, wound)
    battle_records.exhaust_0805b298(state, wounded, wound * 5)
    human = [battle_records.human_0805c5dc(state, row) for row in (wounded, actor_id, target_id)]
    kind = 0 if human[0] or not any(human) else 2 if human[1] else 1
    battle_box_080b1444(state, battle_text_0807f5b0(rom_tables.u32(0x081E356C + kind * 4),
                                  commands._gba_visit_officer_name(state, wounded), battle_text_0807f5b0(0x081E3558 if kind else 0x081E1B04)))


def _assault_cell_entered(state: Any, officer_id: int, *, sweep: bool) -> None:
    """After the charge took a cell: the pit ``0x0802F754``, empty drawbridges ``0x08041028``, ``0x08040F20(1)``."""
    from . import battle_ending, battle_move

    battle_move.trapped_0802f754(state, *battle_records.cell_0805a780(state, officer_id), officer_id)
    if sweep:
        battle_ending.map_sweep_08041028(state)
    battle_move.lower_bridges_08040f20(state, True)


def gba_battle_apply_direct_assault(state: Any, officer: int, target: int) -> None:
    """``0x08029354(officer, target)``: 突撃, blow after blow until one side is beaten or the blows are used up."""
    charges = _charges(state, officer)
    wounded_unit = gba_battle_assault_wound_side_chooser(state, officer, target)
    battle_init.hide_picture_080bb540(state, officer)
    battle_records.occupy_0803e078(state, officer, False)
    battle_init.draw_unit_08035e90(state, officer)
    lost, left, target_left = [0, 0], 1, 1
    for _blow in range(charges + 1):
        losses = gba_battle_mutual_damage_resolver(state, officer, target, GBA_BATTLE_ATTACK_MODE_ASSAULT)
        lost = [so_far + more for so_far, more in zip(lost, losses)]
        left, target_left = men_0805acf8(state, officer), men_0805acf8(state, target)
        if left == 0 or target_left == 0:
            break

    def shows_the_losses() -> None:
        battle_numbers_080375e4(state, tuple(zip((target, officer), lost)), attack=(officer, target), picture='突撃')
        _consume_presenter_wait_0807f5f0()

    if left == 0 or target_left == 0:
        shows_the_losses()
    _acted(state, officer)
    # 0x08029354 looks at the attacker first: when both are beaten only he is taken, and he stays off the grid.
    if left == 0:
        _beaten(state, officer, target)
        battle_numbers_080375e4(state, ((target, target_left),), left=True)
        _wait_for_the_numbers_08037880()
        return
    if target_left == 0:
        cell = cell_0805a780(state, target)
        _beaten(state, target, officer)
        _enters_after_charge(state, officer, cell)
        battle_numbers_080375e4(state, ((officer, left),), left=True)
        _wait_for_the_numbers_08037880()
        _assault_cell_entered(state, officer, sweep=False)
        return
    behind = gba_battle_assault_followup_placement_gate(state, officer, target)
    _enters_after_charge(state, officer, behind)
    if behind is None:
        battle_init.draw_unit_08035e90(state, target)
    shows_the_losses()
    battle_numbers_080375e4(state, ((target, target_left), (officer, left)), left=True)
    _consume_presenter_wait_0807f5f0()
    if behind is not None:
        _assault_cell_entered(state, officer, sweep=True)
    if wounded_unit != battle_records.NOBODY:
        gba_battle_assault_wound_apply_shell(state, officer, target, wounded_unit)


def _enters_after_charge(state: Any, officer: int, cell: tuple[int, int] | None) -> None:
    """The unit stands on the map again, on the cell the charge has won or where it was."""
    if cell is not None:
        battle_records.place_0805a7c4(state, officer, *cell)
    battle_records.occupy_0803e078(state, officer, True)
    battle_init.draw_unit_08035e90(state, officer)


# ---------------------------------------------------------------------------
# Fire-arrow / incendiary helpers (v51, 火矢)
# ---------------------------------------------------------------------------


def may_use_fire_0802c31c(state: Any, officer: int) -> bool:
    """``0x0802C31C``, order 3 of the enemy menu, 火矢: arrows left (``0x0805B820``), a field, neither rain nor snow."""
    return (battle_records.fire_arrows_0805b820(state, officer) != 0 and not battle_records.castle_0803f000(state)
            and battle_records.city_work(state)[0x0D] not in GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS)


def _battle_fire_arrow_unit_score_0802a60c(state: Any, officer: int, divisor: int) -> int:
    """``0x0802A60C(unit, divisor)``: the root of the men and a part of morale and training."""
    return commands.gba_isqrt_08070fb0(men_0805acf8(state, officer)) + _spirit(state, officer) // divisor & 0xFFFF


def _battle_fire_arrow_marker_spread_0802a6d0(state: Any) -> None:
    """``0x0802A6D0``: the brushwood and the six cells around it burn, and then there is none any more."""
    marker = battle_records.brushwood_cell_0803e4c4(state)
    for direction in range(7):
        x, y, ground = battle_records.step_0803f7b8(state, *marker, direction)
        if ground:
            gba_battle_ordinary_fire_ignite_0802a674(state, x, y)
    battle_records.lay_brushwood_0803e5d0(state, *marker, False)


def _battle_fire_arrow_success_tail_0802a764(state: Any, officer: int, target: int) -> None:
    """``0x0802A764(officer, target)``: do the arrows set the cell of the target on fire?  Never in rain or snow."""
    if battle_records.city_work(state)[0x0D] in GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS:
        return
    (x, y), score = cell_0805a780(state, target), _battle_fire_arrow_unit_score_0802a60c
    if battle_records.lake_0803ef78(state):
        chance = max(0, score(state, officer, 2) + 0x10 - score(state, target, 2))
    elif battle_records.brushwood_0803e518(state, x, y):
        chance = 100
    else:
        burns = GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE[gba_battle_low_code_at(battle_records.low_codes(state), x, y)]
        chance = max(0, score(state, officer, 8) + burns * 8 - ((score(state, target, 8) >> 1) + 90))
    if not rng.chance(min(chance, 100)):
        return
    if battle_records.brushwood_0803e518(state, x, y):
        _battle_fire_arrow_marker_spread_0802a6d0(state)
    else:
        gba_battle_ordinary_fire_ignite_0802a674(state, x, y)


def gba_battle_apply_fire_arrow(state: Any, officer: int, target: int) -> None:
    """``0x0802A8F0(officer, target)``: 火矢, eight fifths of the damage of arrows and perhaps a fire."""
    battle_records.use_fire_arrow_0805b84c(state, officer)
    damage = commands.gba_mul_div_floor_0807104c(gba_battle_ranged_damage_core(state, officer, target), 8, 5)
    battle_numbers_080375e4(state, ((target, damage),), attack=(officer, target), picture='火矢')
    _present_ranged_damage_popup_0802a4e0()
    battle_numbers_080375e4(state, ((target, battle_records.lose_men_0805ad9c(state, target, damage)),), left=True)
    _wait_for_the_numbers_08037880()
    _battle_fire_arrow_success_tail_0802a764(state, officer, target)
    if men_0805acf8(state, target) == 0:  # the fire may have taken the rest
        _beaten(state, target, officer)
    else:
        gba_battle_ranged_after_hit_tail_0802a2d0(state, officer, target, 0, 0)
    _acted(state, officer)


# ---------------------------------------------------------------------------
# After a shot, and how good a trick is
# ---------------------------------------------------------------------------


def gba_battle_ranged_after_hit_tail_0802a2d0(state: Any, officer: int, target: int, stone: int, word: int) -> None:
    """``0x0802A2D0(officer, target, stone, word)``: three times in a hundred a shot wounds an officer of the target.

    Arrows hand in ``(0, 0)`` and stones ``(1, 1)``; ``stone`` makes the wound worse, ``word`` chooses the word for the shot.
    """
    if rng.chance(GBA_BATTLE_RANGED_AFTER_HIT_SKIP_CHANCE):
        return
    wounded = _whom_it_wounds_08028dc8(state, target)
    if wounded == battle_records.NOBODY:
        return
    roll = rng.rand(100)
    kind = 1 if roll <= 0x3B else 2 if roll <= 0x5E else 3 if roll <= 0x62 else 4
    wound = 2 * kind - 1 if stone == 0 else 7 if kind == 4 else 2 * kind
    battle_records.exhaust_0805b298(state, wounded, wound * 5)
    commands._gba_set_wound_08007d8c(state, wounded, wound)
    rom = rom_tables.u32
    battle_box_080b1444(state, battle_text_0807f5b0(0x081E3578, commands._gba_visit_officer_name(state, wounded), battle_text_0807f5b0(rom(0x081E3584 + word * 4)),
                                  battle_text_0807f5b0(rom(0x081E358C + kind // 3 * 4)), battle_text_0807f5b0(0x081E1B04)))
    battle_records.cheer_0805afec(state, officer, 3)
    battle_records.dishearten_0805afa8(state, target, 3)


def trick_score_08024550(state: Any, wits: int, target: int) -> int:
    """``0x08024550(target)``: how good a trick is for the intelligence in ``0x0200EFFC``; 2 to 30, and 0 against more than 100 of intelligence."""
    against = battle_records.best_wits_0805bf44(state, target)
    if against > 100:
        return 0
    return max(2, min(30, wits * (101 - commands.gba_isqrt_08070fb0(against * 100)) // 25))


# ---------------------------------------------------------------------------
# Duel / 一騎討ち helpers
# ---------------------------------------------------------------------------

def may_duel_0802c500(state: Any, officer: int, target: int, apart: int) -> bool:
    """``0x0802C500``, order 5 of the enemy menu, 一騎: in a field ``0x0802C370``, in a castle ``0x0802C3F0``."""
    grounds = battle_records.ground_0805c470(state, officer), battle_records.ground_0805c470(state, target)
    if battle_records.confused_0805c290(state, target) or grounds == (10, 10):
        return False
    if not battle_records.castle_0803f000(state):
        return not battle_records.lake_0803ef78(state) and apart == 1
    if 15 in grounds:
        return False
    if 10 not in grounds:
        return apart == 1
    mix = _terrain_mix_between_units(state, officer, target)
    return apart * apart + mix * mix <= GBA_BATTLE_DUEL_DIST2_MAX


def _duel_linked_runtime_b17_average_0805b0d8(state: Any, officer: int) -> int:
    """``0x0805B0D8``: the average stamina ``+0x17`` of the unit."""
    crew = battle_records.crew_of(state, officer)
    return commands._gba_unsigned_floor_quotient(sum(battle_records.stamina_0805b0b4(state, member) for member in crew), len(crew))


def _duel_linked_martial_average_0805b380(state: Any, officer: int) -> int:
    return commands._gba_unsigned_floor_quotient(_martial_sum_0805b310(state, officer), _unit_officer_count(state, officer))


def _duel_linked_martial_max_0805b420(state: Any, officer: int) -> int:
    martial = commands.gba_officer_effective_martial_08006af4
    return max((martial(state, member) for member in battle_records.crew_of(state, officer)), default=0)


def _duel_score_helper_0802aa98(state: Any, actor: int, target: int) -> int:
    """``0x0802AA98``: the square of the target's share of stamina and 160 times its share of martial."""
    average = _duel_linked_runtime_b17_average_0805b0d8
    wait_ratio = commands._gba_banner_ratio_08071278(average(state, target), average(state, actor))
    martial_ratio = commands._gba_banner_ratio_08071278(
        _duel_linked_martial_average_0805b380(state, target), _duel_linked_martial_average_0805b380(state, actor))
    return wait_ratio * wait_ratio + martial_ratio * 160 & 0xFFFF


def duel_score_08023ec4(state: Any, officer: int, enemy: int, strength: int, men: int) -> int:
    """``0x08023EC4``: how good a duel is; ``strength`` and ``men`` are the words ``0x0200EFB0`` and ``0x0200EFB8`` of the choice.

    An officer who serves alone is left out as commander or with the supplies, and seven times in ten otherwise.
    """
    if not may_duel_0802c500(state, officer, enemy, battle_records.distance_0802cb60(state, officer, enemy)):
        return 0
    leader = battle_records.root_0805a6b8(state, enemy)
    if _unit_officer_count(state, enemy) == 1:
        if battle_records.commander_0805bea8(state, enemy) or battle_records.supplies_0805c0dc(state, leader) or rng.chance(0x46):
            return 0
    if battle_records.men_0805acf8(state, leader) < men:
        return 0
    if _duel_linked_martial_average_0805b380(state, enemy) > _duel_linked_martial_max_0805b420(state, officer) + rng.rand(10):
        return 0
    score = _duel_score_helper_0802aa98(state, officer, enemy)
    least = GBA_BATTLE_DUEL_SCORE_MIN if strength <= 0x95 else GBA_BATTLE_DUEL_SCORE_HIGH_RATIO_MIN
    most = GBA_BATTLE_DUEL_SCORE_LOW_RATIO_MAX if strength <= 0x77 else GBA_BATTLE_DUEL_SCORE_MAX
    return score if least <= score <= most else 0


def _duel_wounded_martial_08006aa8(state: Any, officer: int) -> int:
    """``0x08006AA8``: the profile's martial without four points for each step of the wound, at least 1."""
    martial = commands._gba_profile_08006728(state, commands._gba_officer_slot(officer))[0x1F]
    return max(1, martial - 4 * commands._gba_wound_08007d5c(state, officer))


def _duel_fighter_core_08045c3c(state: Any, officer: int) -> dict[str, Any]:
    """``0x08045C3C``: martial and what the profile ``0x080082AC`` makes of it."""
    effective = commands.gba_officer_effective_martial_08006af4(state, officer)
    profile = commands.gba_profile_value_080082ac(state, officer)
    base = _duel_wounded_martial_08006aa8(state, officer) + 0x10 if profile == 2 else effective + 7 if profile == 8 else effective
    if state.expansion:
        base = expansion_combat.strength_o6_2ee4(state, officer, base, _duel_wounded_martial_08006aa8(state, officer))
    return {'officer_id': officer, 'effective_martial': effective, 'profile_value': profile, 'base_combat': base}


def _duel_build_fighters_08045cec(state: Any, first_officer_id: int, second_officer_id: int, *, context_mode_0200fccc: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """``0x08045CEC``: the challenger, slot 1 (``0x0200FCF0``), and the other one, slot 0 (``0x0200FD08``).

    On the map (mode 0) and in the combats of the title the life comes from the stamina, else from the wound.  The two strengths are pushed together,
    so that their sum fits the stronger one.
    """
    rested = context_mode_0200fccc != 0 and context_mode_0200fccc != expansion_combat.TITLE
    source = battle_records.fitness_08007e10 if rested else battle_records.stamina_0805b0b4
    fighters = []
    for direction, position, officer in ((0, 0x021F, first_officer_id), (1, 0xFFB1, second_officer_id)):
        life = commands.gba_ratio100_080710a0(source(state, officer), 0xDC)
        fighters.append({
            **_duel_fighter_core_08045c3c(state, officer),
            'direction': direction, 'position': position, 'hp': life, 'cooldown': 0,
        })
    first, second = fighters
    one, two = first['base_combat'], second['base_combat']
    threshold = 2 * (100 - min(0x63, max(one, two)) // 3)
    if one + two >= threshold:
        delta = (one + two - threshold) // 2
        one, two = max(0, one - delta) + 1, max(0, two - delta) + 1
    else:
        delta = (threshold - one - two) // 2
        one, two = one + delta, two + delta
    first['score'], second['score'] = one, two
    first['score_capped'], second['score_capped'] = min(100, one), min(100, two)
    return first, second


def _duel_tired_08046034(state: Any, fighter: dict[str, Any]) -> None:
    """``0x08046034``: the stamina ``+0x17`` left after a duel, through ``0x0805A68C``, which does not bound the number.

    For a number above 400 the byte lands in the buffer at ``0x02030000`` where pictures are unpacked; no record changes.
    """
    if 1 <= fighter['officer_id'] <= 400:
        battle_records.put(state, fighter['officer_id'], 0x17, max(1, fighter['hp'] * 100 // 0xDC), 1)


class _DuelScene:
    """The duel screen: slot 0 is ``0x0200FD08``, slot 1 the challenger ``0x0200FCF0``; their steps, lines and waits.

    A step sequence holds a move and a picture for each step; ``0xFE`` is a step without either, ``0xFF`` the end.
    On the wide field (``0x0200FCCE`` 2) every shift of the ground draws once (``0x08042D66``).
    ``mode`` is ``0x0200FCCC``, 0 on the map; ``until_decided`` is ``0x0200FCD0``.
    """

    def __init__(self, state: Any, first: dict[str, Any], second: dict[str, Any], mode: int, until_decided: int) -> None:
        self.state = state
        self.fighters = second, first
        self.mode, self.until_decided = mode, until_decided
        self.at = [0, 0]
        self.wide = False
        if mode == 0:
            work = battle_records.city_work(state)
            self.wide = work[0x10] != 0 and work[0x0C] > 3 and not 0x16 <= work[0x0C] <= 0x1C

    def shift_08042bec(self, times: int = 1) -> None:
        for _ in range(times if self.wide else 0):
            _consume_presenter_timing_rand(1)

    def move(self, slot: int, steps: int) -> None:
        """Towards the other one (``0x08042DAC``); negative steps lead away from him."""
        fighter = self.fighters[slot]
        fighter['position'] = fighter['position'] + (steps if fighter['direction'] else -steps) & 0xFFFF

    def back_08042ed4(self, slot: int, steps: int) -> None:
        self.move(slot, -steps)
        self.shift_08042bec()

    def apart_0802c9e0(self) -> int:
        return abs(self.fighters[0]['position'] - self.fighters[1]['position'])

    def code(self, slot: int) -> int:
        return rom_tables.u8(self.at[slot])

    def ride_in_080433ac(self, slot: int, sequence: int) -> None:
        self.at[slot] = sequence
        while self.code(slot) != 0xFF:
            steps = self.code(slot)
            self.at[slot] += 1
            if steps != 0xFE:
                self.move(slot, steps)
                self.shift_08042bec()
                self.at[slot] += 1

    def step_08043464(self) -> bool:
        """One step of both; true at the end of the sequence of slot 0."""
        for slot in (0, 1):
            steps = self.code(slot)
            self.at[slot] += 1
            if steps != 0xFE:
                if steps & 0x80:
                    self.back_08042ed4(slot, steps & 0x7F)
                else:
                    self.move(slot, steps)
                self.at[slot] += 1
        return self.code(0) == 0xFF

    def play_080434c0(self, first: int, second: int) -> None:
        self.at = [second, first]
        while not self.step_08043464():
            pass

    def play_08043520(self, own: int, other: int, slot: int) -> None:
        """``own`` is the sequence of the fighter in ``slot``."""
        if slot == 1:
            self.play_080434c0(own, other)
        else:
            self.play_080434c0(other, own)

    def say_08041af4(self, slot: int, message: int, wait: int) -> None:
        """A fighter's line; a page break waits 15 (``0x0806F78A``)."""
        commands._gba_message_arg_store_0807720c(self.state, [self.fighters[one]['officer_id'] for one in (slot, slot ^ 1)])
        printed: list[tuple[int, int, Any]] = []
        raw = commands._gba_message_bytes_080771f0(self.state, message, printed)
        text = commands._gba_message_text_080771f0(message, raw, printed)
        name = commands._gba_visit_officer_name(self.state, self.fighters[slot]['officer_id'])
        commands._gba_keep_lines(self.state, (spoken_text(name, text),))
        for _ in range(raw.count(0x0D)):
            commands._gba_delay_0807f6fc(self.state, 0x0F)
        if wait:
            commands._gba_delay_0807f6fc(self.state, wait)


def _duel_panel_08041f74(scene: _DuelScene, *, life: bool) -> None:
    """The panel under the duel: the war of both (``0x08006B2C``), or with ``life`` their bars of 64 points (``0x08041DC0``).

    A fighter comes into the duel with the life he has left, so the bars need not be full at the start.
    """
    shown = []
    for fighter in sorted(scene.fighters, key=lambda row: not row['direction']):  # he who looks to the right stands left
        officer = fighter['officer_id']
        if life:
            value = f"{commands.gba_mul_div_floor_0807104c(fighter['hp'], 0x40, 0xDC)}/64"
        else:
            value = str(commands._gba_shown_field_08008c3c(scene.state, officer, 1))
        shown.append(form_text('%s %s') % (commands._gba_visit_officer_name(scene.state, officer), value))
    commands._gba_keep_lines(
        scene.state, (panel_text('duel_life' if life else 'duel_war', ('体力 ' if life else '武力 ') + join_texts('  ', shown)),),
    )


def _duel_pictures_08046724(scene: _DuelScene) -> None:
    """Which picture each fighter gets; the owner of a famous weapon or horse has his own (``0x080466F4``)."""
    for slot in (1, 0):
        if not commands.gba_officer_item_bitfield_080074ac(scene.state, scene.fighters[slot]['officer_id']) & 0x10100000:
            rng.rand(4)


def _duel_intro_08043634(scene: _DuelScene) -> None:
    """The ground rolls to each fighter, who rides in and speaks."""
    for slot, message, rolls in ((1, 0x3A98, 200), (0, 0x3A99, 244)):
        scene.shift_08042bec(rolls)
        for _ in range(3):
            scene.ride_in_080433ac(slot, 0x081E43D3)
        scene.say_08041af4(slot, message, 0x1E)
    scene.shift_08042bec(44)


def _duel_combat_scores_08043e20(state: Any, fighter: dict[str, Any], round_index: int) -> tuple[int, int]:
    """``0x08043E20``: how well he strikes and how well he guards himself in this round."""
    soft = commands.gba_profile_table_value_0800842c(state, fighter['officer_id'])
    aggressive = commands.gba_profile_table_value_080084b0(state, fighter['officer_id'])
    soft = 0x0F if soft == 7 else soft * 2 & 0xFFFF
    aggressive = 0x0F if aggressive == 7 else aggressive * 2 & 0xFFFF
    lost = 0xDC - fighter['hp'] & 0xFFFF
    attack, defence = fighter['score'], fighter['score_capped']
    attack = attack + commands.gba_mul_div_floor_0807104c(attack * lost, aggressive, 10000) & 0xFFFF
    calm = 0x0F - soft & 0xFFFF
    if round_index <= 7 and calm > 9:
        attack = attack + commands.gba_ratio100_080710a0(attack, calm * 5 - 45) & 0xFFFF
    return attack, defence + commands.gba_mul_div_floor_0807104c(defence * lost, soft, 10000) & 0xFFFF


def _duel_damage_08043f74(attack: int, defence: int) -> int:
    return commands.gba_ratio100_080710a0(commands._gba_banner_ratio_08071278(attack, defence), 0x3C)


def _duel_select_attacker_08043fbc(scene: _DuelScene, second_attack: int, first_attack: int) -> int:
    """``0x08043FBC``: the slot of him who strikes; one who has to rest leaves the other no choice but costs him the turn."""
    for slot in (0, 1):
        if scene.fighters[slot]['cooldown']:
            scene.fighters[slot]['cooldown'] -= 1
            return slot
    share = commands._gba_banner_ratio_08071278(second_attack, first_attack)
    return 0 if rng.chance(commands._gba_banner_ratio_08071278(share * share, (100 - share) * (100 - share))) else 1


def _duel_block_080440b0(defence: int, attack: int, event: int) -> bool:
    """``0x080440B0``: nobody wards off a blow that ``0x0804483C`` has announced."""
    return event == 0 and rng.chance(commands._gba_banner_ratio_08071278(defence // 3, attack >> 1))


def _duel_apply_hp_08043194(scene: _DuelScene, damage_to_second: int, damage_to_first: int) -> None:
    """Both bars run down together; at every fourth point the one who is hit gives way and the other follows."""
    left = [min(0xDC, damage_to_second), min(0xDC, damage_to_first)]
    count = 0
    while any(left):
        for slot in (0, 1):
            if left[slot]:
                left[slot] -= 1
                if scene.fighters[slot]['hp']:
                    scene.fighters[slot]['hp'] -= 1
                    if not count & 3:
                        scene.back_08042ed4(slot, 1)
                        scene.move(slot ^ 1, 1)
        count += 1
    if count:
        _duel_panel_08041f74(scene, life=True)


def _duel_wound_080441b8(scene: _DuelScene, slot: int, level: int) -> None:
    """``0x080441B8``: he is wounded, if he is not yet, and what he loses of his martial he loses in the duel too."""
    state, fighter = scene.state, scene.fighters[slot]
    officer, martial = fighter['officer_id'], commands.gba_officer_effective_martial_08006af4
    if commands._gba_wound_08007d5c(state, officer):
        return
    before = martial(state, officer)
    commands._gba_set_wound_08007d8c(state, officer, level)
    fighter['effective_martial'] = martial(state, officer)
    lost = before - fighter['effective_martial']
    fighter['base_combat'] = fighter['base_combat'] - lost & 0xFFFF
    for key in ('score', 'score_capped'):
        fighter[key] = max(0, fighter[key] - lost)
    scene.say_08041af4(slot, 0x2339, 0x14)
    _duel_panel_08041f74(scene, life=False)


def _duel_death_check_08044118(scene: _DuelScene, slot: int, chance: int) -> bool:
    """``0x08044118``: does he die?  Only on the map, no ruler, and the stronger the less."""
    state = scene.state
    officer = scene.fighters[slot]['officer_id']
    if scene.mode or commands._gba_is_ruler_08009040(state, officer):
        return False
    if not rng.chance(max(0, chance - scene.fighters[slot]['base_combat'])):
        return False
    scene.say_08041af4(slot, 0x233A, 0x14)
    commands._gba_set_role_08007210(state, officer, 7)
    return True


def _duel_advantage_08043d48(scene: _DuelScene) -> int:
    """``0x08043D48``: the slot of him who has the upper hand this time, else 0xFF."""
    second, first = (min(0x6E, fighter['base_combat']) for fighter in scene.fighters)
    if first > second + 10:
        return 1 if rng.chance(first - second - 10) else 0xFF
    if second > first + 10:
        return 0 if rng.chance(second - first - 10) else 0xFF
    return rng.rand(2) if rng.chance(1) else 0xFF


def _duel_before_the_blow_0804483c(scene: _DuelScene, round_index: int) -> int:
    """``0x0804483C``: 2 a deadly blow is coming, 1 a hard one, else 0; and how often the two ride past each other before it."""
    fighters, passes = scene.fighters, 1
    event = 0
    if round_index == 0:
        return 0
    if not fighters[0]['cooldown'] and not fighters[1]['cooldown']:
        slot = _duel_advantage_08043d48(scene)
        if slot != 0xFF and rng.chance(4):
            event = 2
            fighters[slot]['cooldown'] = 1
            scene.say_08041af4(slot, 0x233E, 0)
        elif rng.chance(2):
            event = 1
            slot = rng.rand(2)
            fighters[slot]['cooldown'] = 1
            scene.say_08041af4(slot, 0x233D, 0)
        elif rng.chance(2):
            slot = rng.rand(2)
            fighters[slot]['cooldown'] = rng.rand(4) + 4
            scene.say_08041af4(slot, 0x2338, 0x14)
        else:
            passes = rng.rand(2) + 2
    for _ in range(passes):
        sequences = [0x081E43DE if rng.chance(40) else 0x081E43E3 if rng.chance(66) else 0x081E43E8 for _ in range(2)]
        scene.play_080434c0(*sequences)
    return event


def _duel_chatter_08043b24(scene: _DuelScene, selected: int, round_index: int) -> None:
    """``0x08043B24``: one of the two says how it stands; not in the first and the last round."""
    if round_index in (0, 19) or scene.fighters[0]['cooldown'] or scene.fighters[1]['cooldown']:
        return
    slot = rng.rand(2)
    ratio = commands._gba_banner_ratio_08071278(scene.fighters[slot]['hp'], scene.fighters[slot ^ 1]['hp'])
    if selected == 0xFF and 45 <= ratio <= 55:
        chance, message = 30, 0x2328
    elif selected == slot and ratio > 55:
        chance, message = 50, 0x232B
    elif selected == slot ^ 1 and ratio <= 44:
        chance, message = 50, 0x232D
    else:
        return
    if rng.chance(chance):
        scene.say_08041af4(slot, message, 0x14)


def _duel_escape_selector_08043c60(scene: _DuelScene) -> int:
    """``0x08043C60``: the slot of him who flees, else 0xFF: the weaker one, by his trait ``0x080084B0``, with 40 of life left."""
    table = (47, 40, 36, 32, 28, 24, 20, 20) if scene.mode != 2 or not scene.until_decided else (24, 20, 18, 16, 14, 12, 10, 10)
    share = commands._gba_banner_ratio_08071278(scene.fighters[0]['hp'], scene.fighters[1]['hp'])
    slot = 1 if share > 49 else 0
    trait = commands.gba_profile_table_value_080084b0(scene.state, scene.fighters[slot]['officer_id'])
    return slot if scene.fighters[slot]['hp'] > 39 and min(share, 100 - share) <= table[trait] else 0xFF


def _duel_combat_turn_08044354(scene: _DuelScene, round_index: int, event: int) -> tuple[int, int]:
    """``0x08044354``: one blow.  Returns the next state ``0x0200FCDE`` and a slot: 1 the duel goes on, 2 both are done, 3 the winner, 5 who flees."""
    state, (second, first) = scene.state, scene.fighters
    second_attack, second_defence = _duel_combat_scores_08043e20(state, second, round_index)
    first_attack, first_defence = _duel_combat_scores_08043e20(state, first, round_index)
    damage = [_duel_damage_08043f74(first_attack, second_defence), _duel_damage_08043f74(second_attack, first_defence)]
    striker = _duel_select_attacker_08043fbc(scene, second_attack, first_attack)
    victim = striker ^ 1
    damage[victim] = damage[victim] * {0: 1, 1: 3, 2: 6}[event] & 0xFFFF
    if striker == 0:
        blocked = _duel_block_080440b0(first_defence, second_attack, event)
    else:
        blocked = _duel_block_080440b0(second_defence, first_attack, event)
    if blocked and striker == 0:
        damage = [damage[0] // 3, damage[1] >> 1]
    elif blocked:
        damage = [damage[0] >> 1, damage[1] // 3]
        rng.rand(3)  # the pictures of the two
        rng.rand(3)
    else:
        damage[striker] = 0
        rng.rand(3)  # the picture of the blow
    _duel_apply_hp_08043194(scene, *damage)
    if event == 2 and scene.fighters[victim]['hp'] == 0:
        if not _duel_death_check_08044118(scene, victim, 80):
            _duel_wound_080441b8(scene, victim, 4)
    elif event == 2:
        _duel_wound_080441b8(scene, victim, 4)
    elif event == 1 and rng.chance(30):
        _duel_wound_080441b8(scene, victim, 2)
    if first['hp'] == 0 and second['hp'] == 0:
        scene.play_080434c0(0x081E442A, 0x081E442A)
        return 2, 0xFF
    if second['hp'] == 0:
        scene.play_08043520(0x081E444D, 0x081E4436, 1)
        return 3, 1
    if first['hp'] == 0:
        scene.play_08043520(0x081E4436, 0x081E444D, 1)
        return 3, 0
    fugitive = _duel_escape_selector_08043c60(scene)
    if fugitive != 0xFF:
        scene.say_08041af4(fugitive, 0x2334, 0x14)
        scene.play_08043520(0x081E4479, 0x081E4484, fugitive)
        return 5, fugitive
    _duel_chatter_08043b24(scene, 0xFF if blocked else striker, round_index)
    return 1, 0xFF


def _duel_archer_08007708(state: Any, officer: int) -> bool:
    """``0x08007708``: the skill bit ``0x4000`` of runtime-A ``+0x0C``."""
    return commands._gba_skills_080074f4(state, officer) & 0x4000 != 0


def _duel_horse_0805c9a8(state: Any, officer: int) -> bool:
    """``0x0805C9A8``: one of the three famous horses."""
    return commands.gba_officer_item_bitfield_080074ac(state, officer) & 0x00700000 != 0


def _duel_approach_08043a94(scene: _DuelScene) -> None:
    while True:
        scene.play_080434c0(0x081E43C8, 0x081E43C8)
        if scene.apart_0802c9e0() <= 0x3F:
            return


def _duel_pursuit_rounds_08045158(scene: _DuelScene, fugitive: int) -> int:
    """``0x08045158``: how long the hunt goes on before anything happens; short with a famous horse."""
    flee, hunter = scene.fighters[fugitive], scene.fighters[fugitive ^ 1]
    if _duel_horse_0805c9a8(scene.state, hunter['officer_id']):
        return 1
    return rng.rand(2) + (1 if abs(hunter['base_combat'] - flee['base_combat']) > 20 else 2)


def _duel_pursuit_sequence_08045020(scene: _DuelScene, chase: int, run: int, flee_slot: int) -> bool:
    """``0x08045020``: true when the fugitive leaves the ground, false when he is caught; every fifth round he tries something else.

    The hunter starts 76 or more behind (46 when ``0x08045708`` begins and at least 30 more for each of its rounds) and gains at
    most 14 in a round, so the fugitive is caught or gone before the hunter himself leaves 0x11..0x1EF; ``0x08045104``, which
    would stop the hunter then, never runs.
    """
    flee = scene.fighters[flee_slot]
    rounds = 0
    while True:
        running = run
        if rounds > 3:
            rounds, running = 0, 0x081E44AA
        scene.at[flee_slot], scene.at[flee_slot ^ 1] = running, chase
        over = False
        while not over:
            over = scene.step_08043464()
            if not 0x10 < flee['position'] <= 0x19F:
                return True
        if scene.apart_0802c9e0() <= 0x40 and 0x30 < flee['position'] <= 0x19F:
            return False
        rounds += 1


def _duel_shot_from_behind_08045378(scene: _DuelScene, hunter: int) -> None:
    """``0x08045378``: the hunter's arrow hits the fugitive."""
    straight = rng.chance(70)
    scene.say_08041af4(hunter, 0x2341, 0x14)
    scene.play_08043520(0x081E4514, 0x081E449F, hunter)
    scene.play_08043520(0x081E43C8, 0x081E451F if straight else 0x081E4526, hunter)
    scene.play_08043520(0x081E44C0, 0x081E452D, hunter)


def _duel_shot_backwards_08045484(scene: _DuelScene, fugitive: int) -> bool:
    """``0x08045484``: the fugitive turns round and shoots; true when he hits, else he gets away."""
    flee, pursuer = scene.fighters[fugitive], scene.fighters[fugitive ^ 1]
    chance = max(0, flee['base_combat'] - pursuer['base_combat'])
    if flee['profile_value'] == 22:
        chance += 10
    if pursuer['profile_value'] == 8:
        chance = 1
    straight = rng.chance(70)
    scene.say_08041af4(fugitive, 0x2340, 0x14)
    scene.play_08043520(0x081E44F1, 0x081E43C8, fugitive)
    if rng.chance(chance):
        scene.play_08043520(0x081E449F, 0x081E44FC if straight else 0x081E4503, fugitive)
        scene.play_08043520(0x081E44C0, 0x081E450A, fugitive)
        scene.play_08043520(0x081E448A, 0x081E44C0, fugitive)
        return True
    scene.say_08041af4(fugitive ^ 1, 0x2342, 0)
    _duel_pursuit_sequence_08045020(scene, 0x081E44C0, 0x081E449F, fugitive)
    scene.say_08041af4(fugitive, 0x2335, 0x14)
    scene.say_08041af4(fugitive ^ 1, 0x2337, 0x14)
    commands._gba_result_delay_0807f768(scene.state, 1)
    return False


def _duel_escape_state5_08045708(scene: _DuelScene, fugitive: int) -> int:
    """``0x08045708``: one flees and the other rides after him; returns the slot of the winner, 0xFF when the fugitive got away."""
    state, hunter = scene.state, fugitive ^ 1
    flee, pursuer = scene.fighters[fugitive], scene.fighters[hunter]
    rounds = _duel_pursuit_rounds_08045158(scene, fugitive)
    hunter_shoots = fugitive_shoots = False
    if _duel_archer_08007708(state, pursuer['officer_id']):
        hunter_shoots = rng.chance({22: 55, 8: 0}.get(pursuer['profile_value'], 1 if flee['profile_value'] == 8 else 40))
    if not hunter_shoots and _duel_archer_08007708(state, flee['officer_id']):
        fugitive_shoots = rng.chance({22: 45, 8: 0}.get(flee['profile_value'], 30))
    horse = _duel_horse_0805c9a8(state, flee['officer_id'])
    for _ in range(rounds + 2 * (hunter_shoots or fugitive_shoots)):
        scene.play_08043520(0x081E4494 if horse else 0x081E44B5, 0x081E44C0, fugitive)
    rng.rand(4)
    scene.say_08041af4(hunter, 0x2336, 0x14)
    if hunter_shoots or fugitive_shoots:
        for _ in range(2):
            scene.play_08043520(0x081E449F, 0x081E43C8, fugitive)
    if hunter_shoots:
        _duel_shot_from_behind_08045378(scene, hunter)
        return hunter
    if fugitive_shoots:
        return fugitive if _duel_shot_backwards_08045484(scene, fugitive) else 0xFF
    if not _duel_pursuit_sequence_08045020(scene, 0x081E43C8, 0x081E449F if horse else 0x081E4494, fugitive):
        scene.play_08043520(0x081E44C6, 0x081E44DA, hunter)
        _duel_death_check_08044118(scene, fugitive, 70)
        return hunter
    for _ in range(2):
        scene.play_08043520(0x081E449F, 0x081E44C0, fugitive)
    scene.say_08041af4(fugitive, 0x2335, 0x14)
    scene.say_08041af4(hunter, 0x2337, 0x14)
    return 0xFF


def _duel_states_08045c08(scene: _DuelScene) -> int:
    """``0x08045C08``: the states of ``0x0200FCDE``; returns the slot of the winner, 0xFF for none."""
    second, first = scene.fighters
    _duel_approach_08043a94(scene)
    after, slot = 2, 0xFF
    winner = _duel_advantage_08043d48(scene)
    if winner != 0xFF:  # 0x080449B4 -> 0x08044B04: over with the first blow
        after, slot = 3, winner
        scene.play_080434c0(0x081E446E, 0x081E446E)
        for _ in range(2):
            scene.play_080434c0(0x081E43C8, 0x081E43C8)
        _duel_death_check_08044118(scene, winner ^ 1, 80)
        scene.play_08043520(0x081E4464, 0x081E4419, winner)
    else:
        for round_index in range(GBA_BATTLE_DUEL_ROUND_COUNT):
            state_after, slot = _duel_combat_turn_08044354(scene, round_index, _duel_before_the_blow_0804483c(scene, round_index))
            if state_after != 1:
                after = state_after
                break
    if after == 5:
        slot = _duel_escape_state5_08045708(scene, slot)
        after = 3 if slot != 0xFF else 5
    if after == 3:  # 0x08045B2C
        loser = scene.fighters[slot ^ 1]
        bar, loser['hp'] = commands.gba_mul_div_floor_0807104c(loser['hp'], 0x40, 0xDC), 0
        if bar:  # 0x08045B88: his bar runs down to nothing
            _duel_panel_08041f74(scene, life=True)
        if not commands._gba_same_family_08009120(
                scene.state, second['officer_id'], first['officer_id']):
            scene.play_08043520(0x081E43ED, 0x081E440A, slot)
        others = scene.mode == expansion_combat.TITLE
        scene.say_08041af4(slot, expansion_combat.winner_o6_2e22(scene.state, scene.fighters[slot]['officer_id'], loser['officer_id']) if others else 0x233B, 0x1E)
    elif after == 2:  # 0x08045AF8
        scene.say_08041af4(1, 0x2330, 0x1E)
        scene.say_08041af4(0, 0x2333, 0x1E)
    return slot


def _duel_result_08046080(scene: _DuelScene, winner: int) -> int:
    """``0x08046080(0)``: both are weary; on the map their units learn from it.  Returns the winner, 0xFFFF for none."""
    state, (second, first) = scene.state, scene.fighters
    _duel_tired_08046034(state, second)
    _duel_tired_08046034(state, first)
    battle_records.tire_08007f54(state, first['officer_id'], GBA_BATTLE_DUEL_NATIVE_COST_DELTA)
    battle_records.tire_08007f54(state, second['officer_id'], GBA_BATTLE_DUEL_NATIVE_COST_DELTA)
    if winner == 0xFF:
        if scene.mode == 0:
            battle_records.cheer_0805afec(state, second['officer_id'], GBA_BATTLE_DUEL_DRAW_STATUS_CODE)
            battle_records.cheer_0805afec(state, first['officer_id'], GBA_BATTLE_DUEL_DRAW_STATUS_CODE)
        return 0xFFFF
    officer = scene.fighters[winner]['officer_id']
    if scene.mode == 0:
        battle_records.cheer_0805afec(state, officer, GBA_BATTLE_DUEL_WIN_STATUS_CODE)
    return officer


def _duel_from_the_pictures_on(scene: _DuelScene) -> int:
    _duel_pictures_08046724(scene)
    _duel_panel_08041f74(scene, life=False)
    _duel_panel_08041f74(scene, life=True)
    _duel_intro_08043634(scene)
    return _duel_states_08045c08(scene)


def _duel_08046ad8(state: Any, first: int, second: int, mode: int, until_decided: int) -> int:
    """``0x08046AD8(first, second)`` with ``0x0200FCCC`` and ``0x0200FCD0``: the whole duel; the winner or 0xFFFF."""
    state.battle.duel_first_officer_0200fa3e, state.battle.duel_second_officer_0200fa40 = first, second
    scene = _DuelScene(state, *_duel_build_fighters_08045cec(state, first, second, context_mode_0200fccc=mode), mode, until_decided)
    winner = _duel_from_the_pictures_on(scene)
    if mode == 0:  # 0x080469E4 draws the battlefield again
        from .battle_move import lower_bridges_08040f20

        commands._gba_store_terrain_layers_08047140(state)
        lower_bridges_08040f20(state, False)
    return _duel_result_08046080(scene, winner)


def gba_battle_duel_resolve_08046c14(state: Any, first: int, second: int) -> int:
    """``0x08046C14(challenger, other)``: a duel on the map; the winner, or 0xFFFF for none."""
    return _duel_08046ad8(state, first, second, 0, 0)


def gba_battle_duel_resolve_08046c5c(state: Any, first: int, second: int, until_decided: int) -> int:
    """``0x08046C5C(attacker, defender, until_decided)``: a duel of the tournament ``0x0804F958``; the winner, or 0xFFFF for none."""
    return _duel_08046ad8(state, first, second, 2, until_decided)


# ---------------------------------------------------------------------------
# Cooperative / surrounding assault helpers (v49, 一斉)
# ---------------------------------------------------------------------------


def _cannot_help_08029784(state: Any, helper: int, selected: int) -> bool:
    """A unit beside the target stays out of the common attack when it has acted, is confused, chained, or stands in fire as another than the chosen one."""
    return (battle_records.ended_0805c15c(state, helper) or battle_records.confused_0805c290(state, helper)
            or battle_records.chained_0805c3f0(state, helper) or helper != selected and battle_records.burning_0805c614(state, helper))


def gba_battle_cooperative_helper_list(state: Any, actor_id: int, target_id: int) -> list[int]:
    """``0x08029784(actor, target)``: the units around the target who strike together.

    ``0x0804D658(target, list)`` always gets a list, so the directions are shuffled.  The sides of the two are not compared:
    a unit that a ring of the other side leads to may even pick itself.
    """
    return [helper for helper in battle_records.enemies_0804d658(state, target_id, True) if not _cannot_help_08029784(state, helper, actor_id)]


def gba_battle_cooperative_helper_damage_core(state: Any, helper: int, target: int, men_together: int, count: int) -> tuple[int, int]:
    """``0x08029880(helper, target, men, count)``: the blow of one of the units that strike together, and the losses of the target and of him."""
    lose = battle_records.lose_men_0805ad9c
    men, target_men, pool = men_0805acf8(state, helper), men_0805acf8(state, target), men_together + 1

    def part(whole: int) -> int:  # 0x080CBB6C takes the product as a signed word
        return commands.gba_signed_quotient_080cbb6c(commands._gba_s32(whole * men), pool) & 0xFFFF

    against = gba_battle_position_adjusted_power(state, target, helper, part(gba_battle_combat_power_core(state, target, 0)))
    ratio = commands._gba_banner_ratio_08071278(
        against, gba_battle_position_adjusted_power(state, helper, target, gba_battle_combat_power_core(state, helper, 0)))
    against, own = ratio * ratio, (100 - ratio) * (100 - ratio)
    target_block, block = part(target_men) // 12 + 1, men // 12 + 1
    blow = gba_battle_damage_random_block(target_block, own, against + own) + block * (rng.rand(10) + 10) // target_block & 0xFFFF
    target_lost = target_men - lose(state, target, blow)
    answer = gba_battle_damage_random_block(block, against, against + own) + target_block * (rng.rand(15) + 5) // block & 0xFFFF
    return target_lost, men - lose(state, helper, answer - answer * (count - 1) // 20)


def gba_battle_apply_cooperative_assault(state: Any, officer: int, target: int, helpers: Sequence[int]) -> None:
    """The part of ``0x08029BD4`` for two and more helpers: all of them have acted, then they strike one after the other."""
    together = sum(men_0805acf8(state, helper) for helper in helpers)
    for helper in helpers:
        battle_records.spend_all_0805c194(state, helper)
        battle_init.darken_080bb714(state, helper)
        tire_0805b88c(state, helper, rng.rand(3) + 1)
    # 0x08029D6E writes a loss of 0 for the helpers who had no blow left to strike, and all of them stand in both lists.
    lost, last, target_lost = [0] * len(helpers), battle_records.NOBODY, state.halves[0x0200F038 - EWRAM >> 1:]
    target_lost[0] = 0
    for at, last in enumerate(helpers):
        from_the_target, lost[at] = gba_battle_cooperative_helper_damage_core(state, last, target, together, len(helpers))
        target_lost[0] = target_lost[0] + from_the_target & 0xFFFF
        if men_0805acf8(state, target) == 0:  # 0x08029D5E looks after the blow
            break
    # 0x080375E4, 0x080378D4 and 0x080375E4 show the losses before anybody is taken.
    battle_numbers_080375e4(state, ((target, target_lost[0]), *zip(helpers, lost)), attack=(officer, target), picture='一斉')
    battle_numbers_080375e4(state, tuple((who, men_0805acf8(state, who)) for who in (target, *helpers)), left=True)
    for _ in range(3):
        _consume_presenter_wait_0807f5f0()
    if men_0805acf8(state, target) == 0:
        _beaten(state, target, last)
        return
    beaten = next((helper for helper in helpers if men_0805acf8(state, helper) == 0), battle_records.NOBODY)
    if beaten != battle_records.NOBODY:
        _beaten(state, beaten, target)


def gba_battle_cooperative_handler_08029bd4(state: Any, officer: int, target: int) -> None:
    """``0x08029BD4(officer, target)``: 一斉. One helper alone fights an ordinary fight; without any nothing happens."""
    helpers = gba_battle_cooperative_helper_list(state, officer, target)
    if len(helpers) == 1:
        gba_battle_attack_apply_normal(state, officer, target)
    elif helpers:
        gba_battle_apply_cooperative_assault(state, officer, target, helpers)


# ---------------------------------------------------------------------------
# Local enemy list / target chooser / attack shell
# ---------------------------------------------------------------------------


def local_attack_0802f7b4(state: Any, officer: int, enemies: Sequence[int]) -> None:
    """``0x0802F7B4(officer, count, list)``: the unit strikes one of the enemies around it.

    The only one at once; else a player points at one, and the computer takes the weakest, the last of equals, if its own
    unit has more than 1500 men.
    """
    if len(enemies) == 1:
        target = enemies[0]
    elif battle_records.commanded(state, officer):
        from . import battle_player

        battle_records.enemies_0804d658(state, officer, True)  # 0x0803CAF0 marks them on the map
        cells = [cell for cell in range(220) if battle_records.occupant_0803df98(state, cell % 20, cell // 20) in enemies]
        text = commands._gba_visit_text(GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR)
        cell = battle_player.ask_cell_080bc7cc(state, text, cells, 0x0802F81E)
        if cell == 0xFFFF:
            return
        target = battle_records.occupant_0803df98(state, cell % 20, cell // 20)
    elif men_0805acf8(state, officer) <= 0x5DC:
        return
    else:
        target = min(reversed(enemies), key=lambda enemy: men_0805acf8(state, enemy))
    gba_battle_attack_apply_normal(state, officer, target)


def gba_battle_attack_apply_normal(state: Any, officer: int, target: int) -> None:
    """``0x08028CF0(officer, target)``: 通常, one blow and the answer; when both are beaten only the target is taken."""
    gba_battle_mutual_damage_resolver(state, officer, target, GBA_BATTLE_ATTACK_MODE_NORMAL)
    _acted(state, officer)
    # 0x080377D8 -> 0x080375E4(..., 2, 1) -> 0x08036A4C always calls 0x0807F5F0 once.
    left, target_left = men_0805acf8(state, officer), men_0805acf8(state, target)
    battle_numbers_080375e4(state, ((officer, left), (target, target_left)), left=True)
    _consume_presenter_wait_0807f5f0()
    if target_left == 0:
        _beaten(state, target, officer)
    elif left == 0:
        _beaten(state, officer, target)


# ---------------------------------------------------------------------------
# Engineering hazard / post-step contact shell
# ---------------------------------------------------------------------------


def _unwounded_0802f41c(state: Any, officer: int) -> int:
    """``0x0802F41C``: 100 swaps of two random members (also in a unit of one), then the first without a wound; 0xFFFF without one."""
    members = battle_records.crew(state, battle_records.root_0805a6b8(state, officer))
    for _ in range(100):
        i, j = rng.rand(len(members)), rng.rand(len(members))
        members[i], members[j] = members[j], members[i]
    return next((member for member in members if commands._gba_wound_08007d5c(state, member) == 0), 0xFFFF)


def _present_pit_0802f358(state: Any) -> None:
    """``0x0802F358``: the unit sinks into the pit; the picture ends with ``0x0807F6FC(3)``."""
    commands._gba_delay_0807f6fc(state, 3)


def _pit_loss_0802f5f8(state: Any, officer: int) -> None:
    """``0x0802F5F8``: the loss in a pit, shown by ``0x080378D4`` before and ``0x08037880`` after it."""
    men = men_0805acf8(state, officer)
    share = 50 - (battle_records.morale_0805af48(state, officer) + battle_records.training_0805aee8(state, officer)) // 7
    loss = men * share // 100 + rng.rand(100)
    battle_numbers_080375e4(state, ((officer, min(loss, men)),), picture='落し穴')
    _wait_for_the_numbers_08037880()
    battle_numbers_080375e4(state, ((officer, battle_records.lose_men_0805ad9c(state, officer, loss)),), left=True)
    _wait_for_the_numbers_08037880()


def _pit_wound_0802f544(state: Any, officer: int) -> None:
    """``0x0802F544``: 3 in 100 that one member without a wound gets one of 1..4; a player reads who it is."""
    chosen = _unwounded_0802f41c(state, officer)
    if not rng.chance(3) or chosen == 0xFFFF:
        return
    if battle_records.human_0805c5dc(state, chosen):
        ruler = commands.gba_officer_force_valid_word_08009000(state, chosen)
        battle_box_080b1444(state, commands._gba_visit_text(rom_tables.u32(0x081E3674)) % (
            commands._gba_officer_cli_name_08008034(state, ruler),
            commands._gba_officer_cli_name_08008034(state, chosen),
            commands._gba_visit_text(0x081E1B04),
        ))
    level = rng.rand(4) + 1
    battle_records.exhaust_0805b298(state, chosen, level * 7)
    commands._gba_set_wound_08007d8c(state, chosen, level)


def fall_into_pit_0802f690(state: Any, officer: int, x: int, y: int) -> None:
    """``0x0802F690``: the unit loses men and perhaps the health of an officer, and the pit is used up."""
    battle_records.occupy_0803e078(state, officer, True)
    _present_pit_0802f358(state)
    _pit_loss_0802f5f8(state, officer)
    speaker = commands._gba_battle_head_0803fe9c(state, 0 if battle_records.side_0805bd18(state, officer) == 1 else 3)
    battle_say(state, 0x1F48, officer)
    if speaker != 0xFFFF:
        battle_say(state, 0x1F49, speaker, officer)
    _pit_wound_0802f544(state, officer)
    battle_records.put_pit_0803e3fc(state, x, y, False)


# ---------------------------------------------------------------------------
# Formatting / surfaces
# ---------------------------------------------------------------------------


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_') or name.startswith('format_gba_battle_')]
