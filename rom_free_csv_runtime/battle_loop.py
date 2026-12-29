"""The rounds of a battle ``0x0804CD3C``: whose turn it is, the start of a round ``0x08034D8C``, weather, wind and fire, and the
decisions of the computer's units, ``0x08023780`` for a mode and ``0x08023354`` for one unit.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
import math
from typing import Any

from .officer_runtime import gba_comb_order_0800bad0
from .structures import BattleEstimate
from .battle_route import gba_battle_project_neighbor, gba_battle_route_direction_order, gba_battle_route_relation_direction
from .battle_terrain import (
    GBA_BATTLE_MAP_CELLS, gba_battle_hex_distance, gba_battle_low_code_at,
    gba_battle_terrain_cost_for_code,
)

from .battle_init import (
    GBA_BATTLE_UNIT_INFANTRY,
    GBA_BATTLE_UNIT_CAVALRY,
    GBA_BATTLE_UNIT_XBOW,
    GBA_BATTLE_UNIT_STRONG_XBOW,
    GBA_BATTLE_UNIT_AUTO_XBOW,
    GBA_BATTLE_UNIT_RAM,
    GBA_BATTLE_UNIT_CATAPULT,
)
from ..game import commands
from . import battle_contact, battle_init, battle_move, battle_records, rom_tables

from .battle_contact import (
    battle_armies_080b62bc,
    battle_date_0803d138,
    battle_wind_0803d2a4,
    _wait_for_the_numbers_08037880,
    battle_numbers_080375e4,
    battle_box_080b1444,
    battle_say,
    battle_text_0807f5b0,
    charge_score_08023d2c,
    trick_score_08024550,
    gba_battle_cooperative_handler_08029bd4,
    gba_battle_cooperative_helper_list,
    gba_battle_apply_direct_assault,
    may_charge_0802c028,
    may_duel_0802c500,
    duel_score_08023ec4,
    gba_battle_apply_fire_arrow,
    may_use_fire_0802c31c,
    may_strike_gate_0802bdb4,
    gba_battle_gate_assault_apply_0802bb14,
    gba_battle_attack_apply_normal,
    gba_battle_combat_power_core,
    gba_battle_apply_ranged_attack,
    gba_battle_apply_catapult_bombard,
    may_bombard_0802c560,
    may_shoot_0802c1e4,
)
from .rom_rng import rng
from .rom_text import panel_text

GBA_BATTLE_ENEMY_TARGET_COMMAND_IDS: tuple[int, ...] = tuple(range(20, 27))
GBA_BATTLE_ENEMY_TARGET_DISPATCH: tuple[int, ...] = (
    0x08028CF1,
    0x08029BD5,
    0x0802A539,
    0x0802A8F1,
    0x0802975D,
    0x0802B3B9,
    0x0802B621,
)
GBA_BATTLE_PRIMARY_COMMAND_IDS: tuple[int, ...] = tuple(range(11))
GBA_BATTLE_PRIMARY_COMMAND_DISPATCH: tuple[int, ...] = (
    0x08056E5D,
    0x08058EE9,
    0x0805A529,
    0x080311A5,
    0x08032239,
    0x080323C5,
    0x08032A95,
    0x0804B339,
    0x0804B5FD,
    0x0804B615,
    0x0804BAC5,
)
GBA_BATTLE_STRATAGEM_COMMAND_IDS: tuple[int, ...] = tuple(range(11, 20))
GBA_BATTLE_STRATAGEM_DISPATCH: tuple[int, ...] = (
    0x08055085,
    0x08054A49,
    0x080538C1,
    0x080554F9,
    0x0805582D,
    0x08053171,
    0x08055C31,
    0x08056341,
    0x08056BE5,
)
GBA_BATTLE_CEASEFIRE_COMMAND_IDS: tuple[int, ...] = (27, 28, 29)
GBA_BATTLE_CEASEFIRE_DISPATCH: tuple[int, ...] = (
    0x08059655,
    0x08059C65,
    0x0805A245,
)
GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET = 0x05
GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET = 0x06
GBA_BATTLE_CURRENT_WORK_RULER_DEFEAT_OFFSET = 0x08
GBA_BATTLE_CURRENT_CITY_WORK_MODE_OFFSET = 0x10
GBA_BATTLE_TURN_TABLE_SOURCE: tuple[int, ...] = (
    0, 1, 2, 3, 4, 5,
    3, 4, 5, 0, 1, 2,
)
# 0x0805A68C resolves an officer's 0x1C-byte runtime-B record as
# ``0x020159AC + officer_id * 0x1C`` with no sentinel/bounds check, and every
# 0x0805DBFC apply-tail helper (0x0805BF08 -> 0x0805B95C/0x0805B99C,
# 0x0805AA40, 0x0805A924, 0x0805BC24) resolves its officer through it.  When
# 0x08040834 reports zero 0x0805BD98-active candidates the automatic selector
# 0x0805D8B4 returns 0xFFFF and the unguarded 0x0805DCEE tail feeds that
# sentinel straight in, so the record resolves to bus address 0x021D5990
# (flags +0x1A at 0x021D59AA).  GBA EWRAM mirroring aliases that to physical
# 0x020159AA, i.e. runtime-B table base minus 2 -- a wild write that corrupts
# memory next to the table and addresses no valid officer record.  The
# count==0 downstream is therefore a native error state, not a defined branch,
# and the strict path refuses before any gameplay write.
GBA_BATTLE_RUNTIME_B_RECORD_STRIDE = 0x1C
GBA_BATTLE_EWRAM_PHYSICAL_SIZE = 0x40000
GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT = 17
GBA_BATTLE_CURRENT_WORK_MODE_OFFSET = 0x02
GBA_BATTLE_RANGED_BITSET_WORK_OFFSET = 0x1DA
GBA_BATTLE_RANGED_BITSET_BYTE_COUNT = 28
GBA_BATTLE_DEFECTION_MOLE_FLAG = 0x0008
GBA_BATTLE_DEFECTION_BROKEN_FLAG = 0x0100
# 0x080AAD4C(0x10) and 0x080AAD4C(0x11).
GBA_BATTLE_OUTER_ROUND_LIMIT = 0x1E

GBA_BATTLE_EVERYTURN_COMMON_SKILL_BITS: tuple[int, ...] = (
    0x00001000,
    0x00004000,
    0x00002000,
    0x00008000,
)
GBA_BATTLE_EVERYTURN_RARE_SKILL_BITS: tuple[int, ...] = (
    0x00020000,
    0x00040000,
    0x00080000,
    0x00100000,
    0x00200000,
    0x00400000,
    0x00010000,
    0x00800000,
    0x01000000,
    0x02000000,
    0x04000000,
)
GBA_BATTLE_EVERYTURN_FIRE_TERRAIN_CLASS: tuple[int, ...] = (
    0xFF, 0, 1, 3, 4, 5, 2, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
)
GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE0: tuple[int, ...] = (30, 40, 40, 25, 20, 5, 0)
GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE1: tuple[int, ...] = (50, 60, 65, 45, 40, 10, 10)
GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE1_DISTANCE2: tuple[int, ...] = (25, 35, 35, 20, 15, 5, 0)
GBA_BATTLE_EVERYTURN_FIRE_DIRECTIONS: tuple[tuple[int, ...], ...] = (
    (6, 1, 2, 7, 8, 9, 17, 18),
    (1, 2, 3, 7, 8, 9, 10, 0xFF),
    (2, 3, 4, 10, 11, 12, 13, 0xFF),
    (3, 4, 5, 11, 12, 13, 14, 15),
    (4, 5, 6, 13, 14, 15, 16, 0xFF),
    (5, 6, 1, 16, 17, 18, 7, 0xFF),
)
GBA_BATTLE_GROUND_WORTH_081E2E30: tuple[int, ...] = (1, 4, 3, 7, 9, 11, 4, 3, 2, 3, 4, 4, 1, 1, 1, 3)
GBA_BATTLE_ARRIVAL_MODES: tuple[int, ...] = (1, 2, 4, 5)
GBA_BATTLE_ARRIVAL_MODE_MASKS: tuple[int, ...] = (0xFFFF, 0x0001, 0x0002, 0xFFFF, 0x0004, 0x0008)


GBA_BATTLE_UNIT_NAMES: dict[int, str] = {
    GBA_BATTLE_UNIT_INFANTRY: '歩兵',
    GBA_BATTLE_UNIT_CAVALRY: '騎兵',
    GBA_BATTLE_UNIT_XBOW: '弩兵',
    GBA_BATTLE_UNIT_STRONG_XBOW: '強弩',
    GBA_BATTLE_UNIT_AUTO_XBOW: '連弩',
    GBA_BATTLE_UNIT_RAM: '衝車',
    GBA_BATTLE_UNIT_CATAPULT: '発石車',
}


# ---------------------------------------------------------------------------
# Generic state helpers
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Current-battle city / side-local supply helpers (`EVERYTURN2` tail)
# ---------------------------------------------------------------------------

def gba_battle_side_local_supply_round_refresh_08033aec(state: Any) -> None:
    """``0x08033AEC``: a third of its hundreds of men, and one more, is what a side eats in a round; in the castle the soldiers of the city eat too."""
    for side in (0, 1):
        eaters = battle_records.side_hundreds_0802e094(state, side, False)
        if side == 0 and battle_records.castle_0803f000(state):
            eaters = eaters + commands.gba_city_soldiers_080a8724(state, battle_records.city_0200f457(state)) & 0xFFFF
        battle_records.eat_0803dab0(state, side, eaters // 3 + 1)


def gba_battle_current_city_field_tick_08033f44(state: Any) -> None:
    """``0x08033F44``: every round in the castle wears the city down."""
    if not battle_records.castle_0803f000(state):
        return
    city = battle_records.city_0200f457(state)
    less = partial(commands._gba_sub_city_field, state, city)
    people = commands._gba_city_field(state, city, 0x10)
    if rng.chance(30) and people > 500:
        less(0x10, math.isqrt(people) // 5)  # 0x080A8528
    if rng.chance(20):
        less(0x1E, 1)  # 0x080A90B4
    if rng.chance(30):
        less(0x19, 1)  # 0x080A8B00
    if rng.chance(20):
        less(0x1A, 1)  # 0x080A8C24
    less(0x1B, 1)  # 0x080A8D48
    if rng.chance(25):
        less(0x1C, 1)  # 0x080A8E6C


def recovers_08034028(state: Any, officer: int) -> bool:
    """``0x08034028``: the unit gets over its confusion or shakes off its chains."""
    # a higher level (0x08070CE4) makes it harder for the units of a player
    divisor = 4 + (commands._gba_global_climate_08070ce4(state) if battle_records.human_0805c5dc(state, officer) else 0)
    order = battle_records.training_0805aee8(state, officer) + battle_records.morale_0805af48(state, officer)
    return rng.chance(order // 15 + battle_records.best_wits_0805bf44(state, officer) // divisor)


def _chain_beside_08034120(state: Any, officer: int) -> bool:
    """``0x08034120``: a unit of the same side next to this one holds a chain, mark 0x1000."""
    return any(battle_records.marks(state, near) & battle_records.CHAIN_HEAD for near in battle_records.friends_0804d5a8(state, officer, True))


def _chained_beside_08034178(state: Any, officer: int) -> None:
    """``0x08034178``: the chained units next to this one lose morale, or come loose when no holder stands beside them."""
    for near in battle_records.friends_0804d5a8(state, officer, True):
        if battle_records.chained_0805c3f0(state, near):
            if _chain_beside_08034120(state, near):
                battle_records.dishearten_0805afa8(state, near, 2)
            else:
                battle_init.put_status_0805c21c(state, near, battle_records.CHAINED, False)


def gba_battle_persistent_status_decay_runner_08034270(state: Any) -> None:
    """``0x08034270``: at the end of a round the confused (``0x080340C4``) and the holders of chains (``0x080341F4``)."""
    for mode in range(6):
        for officer in battle_records.units_08040834(state, mode, True):
            if battle_records.confused_0805c290(state, officer):
                if recovers_08034028(state, officer):
                    battle_init.put_status_0805c21c(state, officer, battle_records.CONFUSED, False)
                    battle_say(state, 0x1F51, officer)
                else:
                    battle_records.dishearten_0805afa8(state, officer, 1)
            elif battle_records.marks(state, officer) & battle_records.CHAIN_HEAD:
                loose = recovers_08034028(state, officer)
                if loose:
                    battle_init.put_status_0805c21c(state, officer, battle_records.CHAIN_HEAD, False)
                    battle_init.put_status_0805c21c(state, officer, battle_records.CHAINED, False)
                else:
                    battle_records.dishearten_0805afa8(state, officer, 2)
                _chained_beside_08034178(state, officer)
                if loose:
                    battle_say(state, 0x1F55, officer)


def gba_battle_everyturn2_round_tail_08034d8c(state: Any) -> None:
    """``0x08034D8C``: the end of a round."""
    gba_battle_side_local_supply_round_refresh_08033aec(state)
    gba_battle_current_city_field_tick_08033f44(state)
    gba_battle_persistent_status_decay_runner_08034270(state)


def _stone_from_wall_hits_enemy_08054530(state: Any, officer: int, direction: int) -> bool:
    """``0x08054530``: the stone falls from the neighbour cell straight down, and the first unit it meets is an enemy."""
    x, y, _ground = battle_records.look_0803f7f0(state, *battle_records.cell_0805a780(state, officer), direction)
    while True:
        x, y, ground = battle_records.look_0803f7f0(state, x, y, 4)
        who = battle_records.occupant_0803df98(state, x, y)
        if who != 0xFFFF or ground not in (0x0C, 0x0D, 0x0F):
            return who != 0xFFFF and battle_records.apart_0805c68c(state, who, officer)


def _stone_on_slope_hits_enemy_08054614(state: Any, officer: int, direction: int) -> bool:
    """``0x08054614``: the stone rolls downhill, over comrades too, until it meets an enemy or lies in a hollow."""
    from . import battle_orders

    x, y, _ground = battle_records.step_0803f7b8(state, *battle_records.cell_0805a780(state, officer), direction)
    while True:
        ways = battle_orders.ways_down_0804dec8(state, x, y)
        if not ways:
            return False
        x, y = ways[0]
        who = battle_records.occupant_0803df98(state, x, y)
        if who != 0xFFFF and battle_records.apart_0805c68c(state, who, officer):
            return True


def where_a_rock_falls_08025340(state: Any, officer: int) -> tuple[int, int] | None:
    """``0x08025340``: the first direction, in shuffled order, in which a stone would hit an enemy, and its way (1 wall, 2 slope).

    ``None`` stands for the 0 of the ROM; without any direction in ``0x08053E04`` nothing is drawn.
    """
    from . import battle_orders

    ways = dict(battle_orders.stone_cells_08053e04(state, officer).values())
    if not ways:
        return None
    hits = _stone_from_wall_hits_enemy_08054530 if battle_records.castle_0803f000(state) else _stone_on_slope_hits_enemy_08054614
    for direction in gba_battle_route_direction_order(rng):
        if direction in ways and hits(state, officer, direction):
            return direction, ways[direction]
    return None


def _battle_ordinary_successor_auto_select_0805d8b4(state: Any, officers: Sequence[int]) -> int:
    """``0x0805D8B4``: who commands on, the first of the best; 0xFFFF for an empty list."""
    best, chosen = 0, 0xFFFF
    for officer in officers:
        score = (
            commands._gba_age_08008a30(state, officer)
            + {1: 100, 2: 50, 3: 25}.get(commands._gba_role_080071e0(state, officer), 75)
            + commands._gba_loyalty_08006fc8(state, officer) + commands.gba_officer_effective_leadership_080069d8(state, officer)
            + (commands.gba_officer_metric_08006c64(state, officer) >> 1) + commands.gba_officer_effective_martial_08006af4(state, officer) // 3
            + (commands.gba_officer_effective_intelligence_08006bac(state, officer) >> 2))
        if commands._gba_same_family_08009120(state, officer, commands.gba_officer_force_valid_word_08009000(state, officer)):
            score += 75
        if score & 0xFFFF > best:
            best, chosen = score & 0xFFFF, officer
    return chosen


def _in_range_0804e00c(state: Any, officer: int, x: int, y: int, apart: int) -> bool:
    """``0x0804E00C(officer, x, y, distance)``: a catapult reaches 3 to 6 cells, a wall or bridge by the heights; crossbows as ``0x0802C1E4``."""
    own, there = battle_records.ground_0805c470(state, officer), gba_battle_low_code_at(battle_records.low_codes(state), x, y)
    mix = abs(battle_records.height_0803eda0(state, *battle_records.cell_0805a780(state, officer)) - battle_records.height_0803eda0(state, x, y))
    if battle_records.kind_0805ba08(state, officer) == GBA_BATTLE_UNIT_CATAPULT:
        return 2 < apart <= 6 if there not in (0x0A, 0x0F) else 9 < apart * apart + mix * mix <= 0x62
    if not battle_records.castle_0803f000(state) or battle_contact._same_band(own, there):
        return battle_contact.in_range_0802c0c4(state, officer, apart)
    return battle_contact.in_range_0802c138(state, officer, apart, mix)


def _cells_in_range_0804e200(state: Any, officer: int) -> int:
    """``0x0804E200``: the cells the unit can shoot at, kept in the bits ``0x0200F450+0x1DA``; how many they are."""
    bits, count = bytearray(GBA_BATTLE_RANGED_BITSET_BYTE_COUNT), 0
    here = battle_records.cell_0805a780(state, officer)
    for x, y in GBA_BATTLE_MAP_CELLS:
        if _in_range_0804e00c(state, officer, x, y, gba_battle_hex_distance(*here, x, y)):
            bits[x + 20 * y >> 3] |= 0x80 >> (x + 20 * y & 7)
            count += 1
    commands._gba_battle_put_0200f450(state, GBA_BATTLE_RANGED_BITSET_WORK_OFFSET, bytes(bits))
    return count & 0xFF


def gba_battle_taiki_kaifuku_0804c990(state: Any) -> None:
    """``0x0804C990``: the units of the mode that keep their turn rest, 5 for each of their officers."""
    for unit in battle_records.units_08040834(state, battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET], True):
        for _officer in battle_records.crew(state, unit):
            if not battle_records.ended_0805c15c(state, unit):
                battle_records.rest_0805b23c(state, unit, 5)


def _food_burns_0804ca38(state: Any, side: int) -> None:
    """``0x0804CA38``: thirty of a hundred."""
    battle_records.eat_0803dab0(state, side, commands.gba_mul_div_floor_0807104c(commands._gba_battle_supply(state, side, 0x2E), 30, 100))


def _burnt_unit_0804ca7c(state: Any, officer: int) -> None:
    """``0x0804CA7C``: 500 men and 35 of a hundred; a unit left with less than a hundred is gone, and the food it carries burns."""
    men = battle_records.men_0805acf8(state, officer)
    left = battle_records.lose_men_0805ad9c(state, officer, 500 + commands.gba_mul_div_floor_0807104c(men, 35, 100))
    carries, side = battle_records.supplies_0805c0dc(state, officer), battle_records.side_0805bd18(state, officer)
    if left <= 99:
        battle_records.put(state, officer, 0x12, 0)
        battle_records.put(state, officer, 0x14, 0)  # +0x14 and +0x15
        if carries:
            commands._gba_battle_supply_put_0803d800(state, side, 0x2E, 0)
    elif carries:
        _food_burns_0804ca38(state, side)


def gba_battle_taiki_fire_0804cb40(state: Any) -> None:
    """``0x0804CB40``: the units of the mode that keep their turn on a burning cell."""
    for unit in battle_records.units_08040834(state, battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET], True):
        if battle_records.burning_0805c614(state, unit) and not battle_records.ended_0805c15c(state, unit):
            _burnt_unit_0804ca7c(state, unit)


def _learns_one_of(state: Any, officer: int, bits: Sequence[int], code: int) -> int:
    """A skill of the table by chance, again until the officer has it not; the effort starts anew (``0x08007F18``).  ``code`` and the place in the table."""
    owned = commands._gba_skills_080074f4(state, officer)
    place = rng.rand(len(bits))
    while owned & bits[place]:
        place = rng.rand(len(bits))
    commands._gba_add_skills_080079a4(state, officer, bits[place])
    battle_records.put(state, officer, 0x07, 0, 1)
    return code + place


def _learns_common_08034714(state: Any, officer: int) -> int:
    """``0x08034714``: a skill of the bits 12 to 15; 0xFF (``0x080346FC``) for an officer who has them all."""
    if ~commands._gba_skills_080074f4(state, officer) & 0xF000 == 0:
        return 0xFF
    return _learns_one_of(state, officer, GBA_BATTLE_EVERYTURN_COMMON_SKILL_BITS, 3)


def _learns_rare_080347c0(state: Any, officer: int) -> int:
    """``0x080347C0``: a skill of the bits 16 to 26, or one of the common ones for an officer who has them all."""
    if ~commands._gba_skills_080074f4(state, officer) & 0x07FF0000 == 0:
        return _learns_common_08034714(state, officer)
    return _learns_one_of(state, officer, GBA_BATTLE_EVERYTURN_RARE_SKILL_BITS, 7)


def _battle_everyturn_learning_unit_0803486c(state: Any, officer: int) -> None:
    """``0x0803486C``: who took part often, 200 times and every fifth time from there on, may learn a skill."""
    effort = battle_records.byte(state, officer, 0x07)
    if effort <= 0xC7 or effort % 5 or rng.chance(0x46):
        return
    learned = 0xFF
    if effort <= 0xEB and rng.chance(0x1E):
        learned = _learns_common_08034714(state, officer)
    elif effort <= 0xF9 and rng.chance(0x1E) or effort == 0xFA:
        learned = _learns_rare_080347c0(state, officer)
    if learned != 0xFF and battle_records.human_0805c5dc(state, officer):
        commands._gba_delay_0807f6fc(state, 3)
        battle_box_080b1444(state, battle_text_0807f5b0(
            0x080DC174 if learned <= 2 else 0x080DC18C, commands._gba_visit_officer_name(state, officer), rom_tables.u32(0x081E3C0C + learned * 4)))


def gba_battle_everyturn_learning_runner_0803499c(state: Any) -> None:
    """``0x0803499C``: every officer of every unit."""
    for mode in range(6):
        for unit in battle_records.units_08040834(state, mode, True):
            for officer in battle_records.crew(state, unit):
                _battle_everyturn_learning_unit_0803486c(state, officer)


def _battle_everyturn_starvation_mode_08033b78(state: Any, mode: int) -> bool:
    """``0x08033B78``: the units on the map lose 3 of their morale; whether one had any left."""
    hungry = [unit for unit in battle_records.units_08040834(state, mode, True)
              if battle_records.men_0805acf8(state, unit) and commands._gba_on_map_0805bd98(state, unit)
              and battle_records.morale_0805af48(state, unit)]
    for unit in hungry:
        battle_records.dishearten_0805afa8(state, unit, 3)
    return bool(hungry)


def gba_battle_everyturn_starvation_runner_08033ca8(state: Any) -> None:
    """``0x08033CA8``: a side without food (``0x08033C10``)."""
    for side in (0, 1):
        if commands._gba_battle_supply(state, side, 0x2E):
            continue
        hungry = [_battle_everyturn_starvation_mode_08033b78(state, mode) for mode in range(6) if commands._gba_battle_side_0803ff80(mode) == side]
        if any(hungry):
            battle_box_080b1444(state, battle_text_0807f5b0(0x080DC02C, (0x080DC04C, 0x080DC054)[side], 0x081E1AEC))


def _battle_everyturn_zero_morale_unit_08033cf4(state: Any, officer: int) -> bool:
    """``0x08033CF4``: 100 to 499 men run away from a unit without morale that has more than 999; whether they did."""
    if not commands._gba_on_map_0805bd98(state, officer) or battle_records.morale_0805af48(state, officer):
        return False
    men = battle_records.men_0805acf8(state, officer)
    if men <= 0x3E7 or rng.chance(0x32):
        return False
    gone = rng.rand(0x190) + 100
    battle_numbers_080375e4(state, ((officer, min(gone, men)),))
    _wait_for_the_numbers_08037880()
    left = battle_records.lose_men_0805ad9c(state, officer, gone)
    battle_numbers_080375e4(state, ((officer, left),), left=True)
    _wait_for_the_numbers_08037880()
    return True


def gba_battle_everyturn_zero_morale_runner_08033d98(state: Any) -> None:
    """``0x08033D98``."""
    for mode in range(6):
        if any([_battle_everyturn_zero_morale_unit_08033cf4(state, unit) for unit in battle_records.units_08040834(state, mode, True)]):
            battle_box_080b1444(state, battle_text_0807f5b0(0x080DC068, battle_records.cached_name_080406f0(state, mode), 0x081E1AEC))


def gba_battle_everyturn_root_refresh_08033e50(state: Any) -> None:
    """``0x08033E50``: every unit may act again, and the officers on the map without a wound rest."""
    for mode in range(6):
        for unit in battle_records.units_08040834(state, mode, True):
            if battle_records.ended_0805c15c(state, unit):
                battle_records.mark(state, unit, 0x80, False)
            for member in battle_records.crew(state, unit):
                if commands._gba_on_map_0805bd98(state, member) and commands._gba_wound_08007d5c(state, member) == 0:
                    battle_records.rest_0805b23c(state, member, 5)


# ---- the sky: bit 0x40 of 0x0200F3EC+0x12 holds the weather and +0x0E counts, bit 0x80 holds the wind and +0x0F counts ----
def lock_expiry_08033038(state: Any, kind: int) -> bool:
    """``0x08033038``: the weather (0) or the wind (1) that an officer called may turn free; the chance grows by one each time."""
    at = 0x0E + kind
    count = battle_records.city_work(state)[at] + 1 & 0xFF
    battle_records.put_city(state, at, bytes((count,)))
    if not rng.chance(min(count, 100)):
        return False
    flags = int.from_bytes(battle_records.city_work(state)[0x12:0x14], 'little')
    flags &= ~(commands.GBA_BATTLE_LOCK_WEATHER_BIT, commands.GBA_BATTLE_LOCK_WIND_BIT)[kind]
    battle_records.put_city(state, 0x12, flags.to_bytes(2, 'little'))
    battle_say(state, (0x1F6C, 0x1F6F)[kind], battle_records.primary_08040110(state, rng.rand(2)))
    battle_records.put_city(state, at, b'\0')
    return True


def change_of_weather_08033100(state: Any) -> None:
    """``0x08033100``: the weather ``0x0200F3EC+0x0D`` goes on by the table ``0x081E3AF8``."""
    held = int.from_bytes(battle_records.city_work(state)[0x12:0x14], 'little') & commands.GBA_BATTLE_LOCK_WEATHER_BIT
    if held and not lock_expiry_08033038(state, 0):
        return
    row, roll = commands.GBA_BATTLE_WEATHER_THRESHOLD_TABLE[battle_records.city_work(state)[0x0D]], rng.rand(10)
    battle_records.put_city(state, 0x0D, bytes((next(kind for kind, limit in enumerate(row) if roll < limit),)))


def change_of_wind_080331c0(state: Any) -> None:
    """``0x080331C0``: the strength ``0x0200F450+4`` goes on by the table ``0x081E3B35``, the direction ``+3`` by ``0x081E3B11``; a calm turns anywhere."""
    held = int.from_bytes(battle_records.city_work(state)[0x12:0x14], 'little') & commands.GBA_BATTLE_LOCK_WIND_BIT
    if held and not lock_expiry_08033038(state, 1):
        return
    way, strength = battle_records.battle_work(state)[3:5]
    row, roll = commands.GBA_BATTLE_WIND_STATE_THRESHOLD_TABLE[strength], rng.rand(10)
    strength = next(kind for kind, limit in enumerate(row) if roll < limit)
    if strength == 2:
        way = rng.rand(6)
    else:
        row, roll = commands.GBA_BATTLE_WIND_DIR_THRESHOLD_TABLE[way], rng.rand(10)
        way = max(turn for turn, limit in enumerate(row) if roll < limit)
    commands._gba_battle_put_0200f450(state, 3, bytes((way, strength)))


# ---- fire ----
def _battle_everyturn_fire_chance_0803332c(state: Any, x: int, y: int, distance: int) -> int:
    """``0x0803332C``: the chance in 100 that the fire reaches the cell, by its ground and the wind.

    Its row for a calm, ``0x081E3B63``, is never read: ``0x0803369C``, the only caller, returns at once in a calm.
    """
    ground, wind = GBA_BATTLE_EVERYTURN_FIRE_TERRAIN_CLASS[gba_battle_low_code_at(battle_records.low_codes(state), x, y)], battle_records.battle_work(state)[4]
    if ground == 0xFF:
        return 0
    if distance == 1:
        return (GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE0, GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE1)[wind][ground]
    return GBA_BATTLE_EVERYTURN_FIRE_CHANCE_STATE1_DISTANCE2[ground] if distance == 2 and wind == 1 else 0


def _battle_everyturn_fire_damage_0803353c(state: Any, x: int, y: int) -> bool:
    """``0x0803353C``: the fire takes men, morale and, from the unit with the supplies, food; False without a unit on the cell."""
    officer = battle_records.occupant_0803df98(state, x, y)
    if officer == battle_records.NOBODY:
        return False
    brushwood, men = battle_records.brushwood_0803e518(state, x, y), battle_records.men_0805acf8(state, officer)
    battle_records.lose_men_0805ad9c(state, officer, men * (30 if brushwood else rng.rand(3) + 4) // 100)
    battle_records.dishearten_0805afa8(state, officer, 3)
    if battle_records.supplies_0805c0dc(state, officer):
        side = battle_records.side_0805bd18(state, officer)
        food = commands._gba_battle_supply(state, side, 0x2E)
        battle_records.eat_0803dab0(state, side, food * (30 if brushwood else rng.rand(6) + 1) // 100)
    return True


def _spark_0803f560(state: Any, x: int, y: int) -> bool:
    """``0x0803F560``: the bit of the cell in ``0x0200F450+0x1DA``: it burns at the end of the step, or a unit can shoot at it.

    For a unit beside the map, (0xFF, 0xFF), it is a bit of the heights, 0x10 at ``0x0200F8C7``, that is never set.
    """
    if (x, y) == (0xFF, 0xFF):
        return False
    cell = x + 20 * y
    return battle_records.battle_work(state)[0x1DA + (cell >> 3)] & 0x80 >> (cell & 7) != 0


def _put_spark_0803f5a4(state: Any, x: int, y: int, on: bool) -> None:
    """``0x0803F5A4``."""
    at, bit = 0x1DA + (x + 20 * y >> 3), 0x80 >> (x + 20 * y & 7)
    byte = battle_records.battle_work(state)[at]
    commands._gba_battle_put_0200f450(state, at, bytes((byte | bit if on else byte & ~bit,)))


def _battle_everyturn_fire_spread_0803369c(state: Any, x: int, y: int, halved: bool) -> bool:
    """``0x0803369C``: the fire of the cell goes with the wind; ``halved``, for the fire of an order, it burns at once with half the chance."""
    way, wind = battle_records.battle_work(state)[3:5]
    if wind == 2:
        return False
    spread = False
    for place in range(3 if wind else 8):
        direction = GBA_BATTLE_EVERYTURN_FIRE_DIRECTIONS[way][place]
        if direction == 0xFF:
            break
        near = gba_battle_project_neighbor(battle_records.low_codes(state), x, y, direction, mode=0)
        if near is None:
            continue
        to_x, to_y = near
        chance = _battle_everyturn_fire_chance_0803332c(state, to_x, to_y, 1 if place <= 2 else 2)
        if not rng.chance(chance >> 1 if halved else chance):
            continue
        spread = True
        if not halved:
            _put_spark_0803f5a4(state, to_x, to_y, True)
        elif battle_records.brushwood_0803e518(state, to_x, to_y):
            battle_contact._battle_fire_arrow_marker_spread_0802a6d0(state)
        else:
            battle_contact.gba_battle_ordinary_fire_ignite_0802a674(state, to_x, to_y)
    return spread


def _battle_everyturn_fire_extinguish_080333f8(state: Any) -> bool:
    """``0x080333F8``: rain, snow and a calm put fires out, by the table ``0x081E3B6A``; whether one went out."""
    row = {4: (100, 100, 100), 3: (60, 30, 100)}.get(battle_records.city_work(state)[0x0D], (30, 10, 60))
    chance, out = row[battle_records.battle_work(state)[4]], False
    for x, y in GBA_BATTLE_MAP_CELLS:
        if battle_records.fire_0803e8ec(state, x, y) and rng.chance(chance):
            battle_records.burn_0803e968(state, x, y, False)
            out = True
    return out


def _battle_everyturn_fire_marker_burst_08033848(state: Any) -> None:
    """``0x08033848``: the brushwood goes up, with its cell and the six around it."""
    marked = battle_records.brushwood_cell_0803e4c4(state)
    for direction in range(7):
        near = gba_battle_project_neighbor(battle_records.low_codes(state), *marked, direction, mode=0)
        if near:
            battle_records.burn_0803e968(state, *near, True)
            _put_spark_0803f5a4(state, *near, False)
            _battle_everyturn_fire_damage_0803353c(state, *near)
    battle_records.lay_brushwood_0803e5d0(state, *marked, False)


def gba_battle_everyturn_fire_step_080338fc(state: Any) -> None:
    """``0x080338FC``: some fires go out, the others spread, and who stands in the fire is hurt."""
    commands._gba_battle_put_0200f450(state, 0x1DA, bytes(0x1C))  # 0x0803F428
    _battle_everyturn_fire_extinguish_080333f8(state)
    for x, y in GBA_BATTLE_MAP_CELLS:
        if battle_records.fire_0803e8ec(state, x, y):
            battle_records.burn_0803e968(state, x, y, False)
            _put_spark_0803f5a4(state, x, y, True)
            _battle_everyturn_fire_spread_0803369c(state, x, y, False)
    for x, y in GBA_BATTLE_MAP_CELLS:
        if not _spark_0803f560(state, x, y):
            continue
        if battle_records.brushwood_0803e518(state, x, y):
            _battle_everyturn_fire_marker_burst_08033848(state)
        else:
            battle_records.burn_0803e968(state, x, y, True)
            _put_spark_0803f5a4(state, x, y, False)
            _battle_everyturn_fire_damage_0803353c(state, x, y)


def arrived_0803fc94(state: Any, mode: int) -> bool:
    """``0x0803FC94``: the two main armies are always there, an army that comes to help since its bit of the city block ``+0x12`` is set."""
    return mode in (0, 3) or int.from_bytes(battle_records.city_work(state)[0x12:0x14], 'little') & GBA_BATTLE_ARRIVAL_MODE_MASKS[mode] != 0


def arrive_0803fce4(state: Any, mode: int) -> None:
    """``0x0803FCE4(mode, 1)``."""
    if mode not in (0, 3):
        flags = int.from_bytes(battle_records.city_work(state)[0x12:0x14], 'little') | GBA_BATTLE_ARRIVAL_MODE_MASKS[mode]
        battle_records.put_city(state, 0x12, flags.to_bytes(2, 'little'))


def gba_battle_everyturn_arrival_activate_080344f4(state: Any) -> int:
    """``0x080344F4``: from the third round on the armies that help may arrive, 20 in 100 and 5 more each round; how many of them are there."""
    round_number, there = battle_records.round_0200f450(state), 0
    for mode in GBA_BATTLE_ARRIVAL_MODES:
        if commands._gba_battle_head_0803fe9c(state, mode) == battle_records.NOBODY or round_number <= 2:
            continue
        if not arrived_0803fc94(state, mode):
            if not rng.chance(5 * (round_number - 3) + 20):
                continue
            arrive_0803fce4(state, mode)
        there += 1
    return there


def gba_battle_everyturn_arrival_place_0803441c(state: Any, mode: int) -> bool:
    """``0x0803441C``: every unit of the army that is not on the map takes one of its start cells by chance (``0x08034320``)."""
    from .battle_opening import put_unit_08047770, start_cells_0803dd7c

    placed = False
    for officer in commands._gba_battle_ring(state, mode):
        cells = () if commands._gba_on_map_0805bd98(state, officer) else start_cells_0803dd7c(state, officer)
        if cells:
            cell = cells[rng.rand(len(cells))]
            put_unit_08047770(state, cell % 20, cell // 20, officer)
            placed = True
    return placed


def gba_battle_everyturn_arrival_runner_08034604(state: Any, show_message: bool) -> None:
    """``0x08034604``: the armies that help come onto the map."""
    if gba_battle_everyturn_arrival_activate_080344f4(state) == 0:
        return
    for mode in GBA_BATTLE_ARRIVAL_MODES:
        if arrived_0803fc94(state, mode) and gba_battle_everyturn_arrival_place_0803441c(state, mode) and show_message:
            battle_box_080b1444(state, battle_text_0807f5b0(
                0x080DC0A4, battle_records.cached_name_080406f0(state, mode), 0x080DC0B8 if mode <= 2 else 0x080DC0C0, 0x081E1B04))


def gba_battle_everyturn_inactive_deploy_08049370(state: Any) -> None:
    """``0x080346EC -> 0x08049370``: units of the two main armies that still wait outside take their places."""
    from .battle_opening import late_units_08049100
    for side in (0, 1):
        late_units_08049100(state, side)


def _battle_auto_food_carrier_080480e4(state: Any, mode: int) -> None:
    """``0x080480E4``: the unit with the best power and wits carries the food; a single unit always does.

    A city with an owner and without officers has no unit: ``0x080481C2`` marks the leader in the record of ``0xFFFF``.
    """
    units = battle_records.units_08040834(state, mode, True)
    keeper = units[0] if units else battle_records.NOBODY
    if len(units) > 1:
        best = 0
        for unit in units:
            score = gba_battle_combat_power_core(state, unit, 0) // 0x9C + 7 * (battle_records.best_wits_0805bf44(state, unit) // 10) & 0xFFFF
            if score > best:
                best, keeper = score, unit
    battle_records.mark(state, keeper, 0x40, True)


def gba_battle_everyturn_first_round_notice_08034b60(state: Any) -> None:
    """``0x08034B60``: the player's attackers hear which officers of the defenders are on their side."""
    if not battle_records.cached_human_080401f4(state, 3):
        return
    listed = battle_records.officers_08040ac0(state, 3, False)
    commands._gba_write_candidate_ids_020106a8(state, listed)
    leader = battle_records.primary_08040110(state, 1)
    force = commands._gba_officer_owner_force_08006f48(state, leader)
    for officer in battle_records.officers_08040ac0(state, 0, False):
        if commands._gba_mole_force_08007110(state, officer) != force:
            continue
        mole = mole_08008f24(state, officer)
        if mole or promised_08008f4c(state, officer):  # 0x08034A2C
            battle_say(state, 0x1F46 if mole else 0x1F47, listed[rng.rand(len(listed))], officer, leader)


def gba_battle_everyturn_08034cf8(state: Any) -> None:
    """``0x08034CF8``: the start of a round."""
    if battle_records.round_0200f450(state) != 1:
        gba_battle_everyturn_learning_runner_0803499c(state)
        gba_battle_everyturn_zero_morale_runner_08033d98(state)
        gba_battle_everyturn_starvation_runner_08033ca8(state)
    elif not commands._gba_city_blocked_080aa790(state, battle_records.city_0200f457(state)):
        gba_battle_everyturn_first_round_notice_08034b60(state)
    change_of_weather_08033100(state)
    commands._gba_keep_lines(state, (battle_date_0803d138(state),))  # 0x08034310
    wind_shown = battle_wind_0803d2a4(state)
    for _index in range(2):
        change_of_wind_080331c0(state)
        if battle_wind_0803d2a4(state) != wind_shown:
            wind_shown = battle_wind_0803d2a4(state)
            commands._gba_keep_lines(state, (panel_text('battle_wind', f'風向き {wind_shown}'),))
        gba_battle_everyturn_fire_step_080338fc(state)
    gba_battle_everyturn_root_refresh_08033e50(state)
    gba_battle_everyturn_inactive_deploy_08049370(state)
    gba_battle_everyturn_arrival_runner_08034604(state, True)


def gba_battle_set_turn_table_0804cbd4(state: Any) -> None:
    """``0x0804CBD4``: the modes whose first unit is on the map into ``0x0200F724``, those of side 0 first; their units get the steps of a new round."""
    modes = []
    for place, mode in enumerate(GBA_BATTLE_TURN_TABLE_SOURCE):
        head = commands._gba_battle_head_0803fe9c(state, mode)
        if head == battle_records.NOBODY or not commands._gba_on_map_0805bd98(state, head) or battle_records.side_0805bd18(state, head) != place // 6:
            continue
        for unit in battle_records.units_08040834(state, mode, True):
            battle_records.put(state, battle_records.root_0805a6b8(state, unit), 0x16, battle_records.pace_0805b6f8(state, unit), 1)
        modes.append(mode)
    state.write(0x0200F724, bytes((*modes, 0xFF)))


def _mode_lights_up_0804c818(state: Any) -> None:
    """``0x0804C818`` up to ``0x0804C884``: the pictures of the units that can still act."""
    for unit in battle_records.units_08040834(state, battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET], True):
        if battle_records.readiness_0805b044(state, unit):
            battle_init.light_080bb660(state, unit)
    battle_init.sum_lights_080bb7c8(state)


def mode_acts_0804c818(state: Any) -> int:
    """``0x0804C818``: the mode whose turn it is acts, ordered by its player or by the computer; 1 leaves the rounds.

    The way to take over a side of the computer at ``0x0804C8B2`` needs ``0x0200FD28``, which no code of the ROM sets.
    """
    from . import battle_player

    _mode_lights_up_0804c818(state)
    mode = battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET]
    if battle_records.human_0805c5dc(state, commands._gba_battle_head_0803fe9c(state, mode)):
        if battle_player.human_side_0804c8cc(state, mode):
            return 1
    return computer_moves_08023780(state)


def ending_0804ae20(state: Any) -> tuple[int, int] | None:
    """Winner and reason that ``0x0804AE20`` finds, or those that stand already; None while the battle goes on."""
    work = battle_records.battle_work(state)
    if work[GBA_BATTLE_CURRENT_WORK_RULER_DEFEAT_OFFSET] & 2:  # 0x0804ADB4: a ruler is beaten
        return 0, 0
    if work[GBA_BATTLE_CURRENT_WORK_RULER_DEFEAT_OFFSET] & 1:
        return 1, 0
    if work[GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET] != 0xFF:
        at = GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET
        return work[at], work[at + 1]
    if not battle_records.units_08040834(state, 3, False):  # 0x0804ADD8: the main army has no unit on the map
        return 0, 1
    if not battle_records.units_08040834(state, 0, False):
        return 1, 1
    if battle_records.castle_0803f000(state) and battle_records.gate_0803eea8(state) == 0:
        return 1, 4
    return None


def gba_battle_result_conversion_0804ae20(state: Any) -> int:
    """``0x0804AE20``: 1 when the battle is over; the winner goes to ``0x0200F450+5`` and the reason to +6."""
    ending = ending_0804ae20(state)
    if ending is None:
        return 0
    commands._gba_battle_put_0200f450(state, GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET, bytes(ending))
    return 1


def gba_battle_current_mode_no_eligible_08040340(state: Any, mode: int, delegated_too: int) -> int:
    """``0x08040340``: 1 when no unit of the mode can act; those handed over (``0x0805BE20``) count for ``delegated_too``."""
    return int(not any(
        _may_act(state, unit, False) and (delegated_too == 1 or not battle_records.delegated_0805be20(state, unit))
        for unit in battle_records.units_08040834(state, mode, True)))


def gba_battle_clear_selected_unit_overlay_0804bc0c(battle: Any) -> None:
    """``0x0804BC0C``: the marks ``0x0200FB0C``/``0x0200FB0E`` of the coloured cells go."""
    battle.selected_unit_overlay_latch_0200fb0c = battle.selected_unit_overlay_latch_0200fb0e = 0


def enemy_orders_0802c658(state: Any, officer: int, target: int) -> list[int]:
    """``0x0802C658(officer, target, ...)``: which of the seven attacks of the enemy menu the unit can make on the other."""
    apart = battle_records.distance_0802cb60(state, officer, target)
    if battle_records.ground_0805c470(state, officer) == 0x0F:  # on a bridge only 通常
        return [int(apart == 1), 0, 0, 0, 0, 0, 0]
    beside = apart == 1
    shoots = may_shoot_0802c1e4(state, officer, target, apart)
    return [int(allowed) for allowed in (
        beside and not battle_records.siege_0805bb6c(state, officer),
        beside and not battle_records.castle_0803f000(state)  # 0x0802BFF0
        and commands.gba_officer_chain_max_effective_leadership_0805b670(state, battle_records.root_0805a6b8(state, officer)) > 0x45,
        shoots, shoots and may_use_fire_0802c31c(state, officer), beside and may_charge_0802c028(state, officer, target),
        may_duel_0802c500(state, officer, target, apart), may_bombard_0802c560(state, officer, target, apart))]


def _colours_the_cells_0803c5cc(state: Any, officer: int) -> None:
    """The end of ``0x0803C5CC``: a cell in reach where another unit stands is closed unless the unit can strike there; the own cell is 0."""
    grid, left = battle_move.way_0200f03c(state), battle_records.readiness_0805b044(state, officer)
    side = battle_records.side_0805bd18(state, officer)
    x, y = battle_records.cell_0805a780(state, officer)
    grid[x + 20 * y] = 0xFFFE
    for x, y in GBA_BATTLE_MAP_CELLS:
        other, score = battle_records.occupant_0803df98(state, x, y), grid[x + 20 * y]
        if other in (battle_records.NOBODY, officer) or score == 0xFFFE:
            continue
        if battle_records.side_0805bd18(state, other) != side and any(enemy_orders_0802c658(state, officer, other)):  # 0x0803C514
            continue
        if score <= left or battle_move.wall_step_allowed_0802ffd0(state, officer, x, y):
            grid[x + 20 * y] = 0xFFFE
    x, y = battle_records.cell_0805a780(state, officer)
    grid[x + 20 * y] = 0


def gba_battle_rebuild_selected_unit_overlay_0804bbf0(state: Any, build: int) -> None:
    """``0x0804BBF0(build)`` -> ``0x0803C5CC``: with ``build`` the ways of the chosen unit are worked out before the cells get their colours."""
    battle = state.battle
    if battle.selected_unit_overlay_latch_0200fb0c and battle.selected_unit_overlay_latch_0200fb0e:
        return
    if build:
        officer = battle.current_selected_officer_id
        battle_move.build_route_0802e7e4(
            state, officer, *battle_records.cell_0805a780(state, officer), 2, battle_records.readiness_0805b044(state, officer))
        _colours_the_cells_0803c5cc(state, officer)
    battle.selected_unit_overlay_latch_0200fb0c = battle.selected_unit_overlay_latch_0200fb0e = 1


def hand_over_all_0804b3c4(state: Any, mode: int) -> None:
    """``0x0804B3C4``: the computer moves every unit of the mode."""
    for unit in battle_records.units_08040834(state, mode, True):
        battle_records.mark(state, unit, 0x10, True)  # 0x0805BE58


# ---------------------------------------------------------------------------
# The computer's orders: how it sees the battle
# ---------------------------------------------------------------------------
def rounds_of_food_08023ab8(state: Any, side: int) -> int:
    """``0x08023AB8``: how many rounds the food of the side lasts, at most 30; in the castle the soldiers of the city eat too."""
    hundreds = battle_records.side_hundreds_0802e094(state, side, False)
    if side == 0 and battle_records.castle_0803f000(state):
        hundreds += commands.gba_city_soldiers_080a8724(state, battle_records.city_0200f457(state))
    return min(30, commands._gba_battle_supply(state, side, 0x2E) // (hundreds // 3 + 1))


def look_at_the_battle_08023050(state: Any, officer: int) -> None:
    """``0x08023050``: the estimate ``0x0200EFB0`` for the unit that acts next, and the enemy units on the map as the list ``0x020106A8``."""
    side = battle_records.side_on_turn(state)
    own_men = battle_records.side_soldiers_0802e014(state, side, False) + 1
    enemy_men = battle_records.side_soldiers_0802e014(state, side ^ 1, False)
    strength = 10000 if own_men < enemy_men // 100 else enemy_men * 100 // own_men
    on_a_pass = battle_records.pass_0803efbc(state)
    if side == 0 and (battle_records.castle_0803f000(state) or on_a_pass):
        strength >>= 1
    food, enemy_food = rounds_of_food_08023ab8(state, side), rounds_of_food_08023ab8(state, side ^ 1)
    rounds_left = 30 - battle_records.battle_work(state)[0]
    if food < enemy_food:
        hungry = side if food < rounds_left * 9 // 10 else 0xFFFF
    else:
        hungry = side ^ 1 if enemy_food < rounds_left * 4 // 5 else 0xFFFF
    besieged = hungry == 0xFFFF and on_a_pass and battle_records.gate_0803eea8(state) <= 0x3B
    enemies = battle_records.side_units_080408f4(state, side ^ 1, False)
    commands._gba_write_candidate_ids_020106a8(state, enemies)
    seen = _estimate(state)
    seen.strength, seen.units, seen.enemies = strength, len(battle_records.side_units_080408f4(state, side, False)), len(enemies)
    seen.food, seen.enemy_food = food, enemy_food
    seen.men = battle_records.men_0805acf8(state, officer) + 1
    seen.share = min(100, seen.men * 100 // own_men)
    seen.chief, seen.enemy_chief = battle_records.primary_08040110(state, side), battle_records.primary_08040110(state, side ^ 1)
    seen.chief_rules = commands._gba_is_ruler_08009040(state, seen.chief)
    seen.besieged, seen.hungry = besieged, 0 if besieged else hungry


def _estimate(state: Any) -> BattleEstimate:
    return state.battle.estimate_0200efb0


def _list_the_enemies(state: Any) -> None:
    """``0x080408F4`` for the other side: the units on the map into the list ``0x020106A8``."""
    commands._gba_write_candidate_ids_020106a8(
        state, battle_records.side_units_080408f4(state, battle_records.side_on_turn(state) ^ 1, False))


def _who_looks(state: Any, officer: int, measure: int | None = None, kind: int | None = None) -> None:
    """The unit, its number and its kind of the look at the enemies: ``0x0200EFFA``, ``0x0200EFFC`` and ``0x0200EFFE``."""
    battle = state.battle
    battle.ai_word_0200effa = officer
    if measure is not None:
        battle.ai_word_0200effc = measure
    if kind is not None:
        battle.ai_byte_0200effe = kind


def best_enemy_08023b54(state: Any, worth: Callable[[int], int]) -> tuple[int, int, int]:
    """``0x08023B54(worth)``: of the enemies in the list ``0x020106A8`` the first who is worth most.

    With it his worth (``0x0200EFC8``) and the sum of all (``0x0200FA42``, at most 60000).  Without one who is worth anything it
    is nobody.
    """
    best, most, total = battle_records.NOBODY, 0, 0
    for enemy in commands._gba_candidates_020106a8(state):
        value = worth(enemy) & 0xFFFF
        total = min(60000, total + value)
        if value > most:
            best, most = enemy, value
    state.battle.ai_best_score_0200efc8, state.battle.ai_total_score_0200fa42 = most, total
    return best, most, total


# ---- whom to attack ----
def weakest_beside_080248e4(state: Any, officer: int) -> int:
    """``0x080248E4``: the enemy beside the unit with the fewest men; a commander counts five times (``0x08023E34``)."""
    def worth(enemy: int) -> int:
        if battle_records.distance_0802cb60(state, officer, enemy) > 1:
            return 0
        value = commands.gba_signed_quotient_080cbb6c(0x7724 - battle_records.men_0805acf8(state, enemy), 500)
        return value * 5 if battle_records.commander_0805bea8(state, enemy) else value

    _who_looks(state, officer, battle_records.men_0805acf8(state, officer), 1)
    return best_enemy_08023b54(state, worth)[0]


def strongest_near_08024a5c(state: Any, officer: int) -> int:
    """``0x08024A5C``: the strongest enemy up to 4 cells away, for the side of the city 3, with three times the men of ``0x0200EFB8`` (``0x08024054``)."""
    reach, least = 4 if battle_records.side_on_turn(state) == 1 else 3, 3 * _estimate(state).men & 0xFFFF

    def worth(enemy: int) -> int:
        men = battle_records.men_0805acf8(state, enemy)
        return men if men >= least and battle_records.distance_0802cb60(state, officer, enemy) <= reach else 0

    _who_looks(state, officer, least, reach)
    return best_enemy_08023b54(state, worth)[0]


def enemies_near_08024acc(state: Any, officer: int) -> tuple[int, int]:
    """``0x08024ACC``: the enemy up to 4 cells away who presses hardest, and how hard all of them press (``0x080240C4``)."""
    def worth(enemy: int) -> int:
        apart, men = battle_records.distance_0802cb60(state, officer, enemy), battle_records.men_0805acf8(state, enemy)
        return 0 if apart > 4 else 100 + (men >> 3 if apart <= 1 else men >> 6)

    _who_looks(state, officer, _estimate(state).men, 4)
    nearest, _most, pressure = best_enemy_08023b54(state, worth)
    return nearest, pressure


# ---- shooting ----
def whom_to_shoot_0802484c(state: Any, officer: int) -> int:
    """``0x0802484C``: the strongest enemy within range who has 500 men or more (``0x08023C54``)."""
    _who_looks(state, officer, 500)
    _cells_in_range_0804e200(state, officer)

    def worth(enemy: int) -> int:
        men = battle_records.men_0805acf8(state, enemy)
        return men if men >= 500 and _spark_0803f560(state, *battle_records.cell_0805a780(state, enemy)) else 0

    return best_enemy_08023b54(state, worth)[0]


def whom_to_bombard_08024898(state: Any, officer: int) -> int:
    """``0x08024898``: the strongest enemy within range of the catapult (``0x08023CC4``)."""
    _who_looks(state, officer, 500)
    _cells_in_range_0804e200(state, officer)

    def worth(enemy: int) -> int:
        in_range = _spark_0803f560(state, *battle_records.cell_0805a780(state, enemy))
        return battle_records.men_0805acf8(state, enemy) + 10 if in_range else 0

    return best_enemy_08023b54(state, worth)[0]


def catapult_shoots_08026638(state: Any, officer: int) -> bool:
    """``0x08026638``: a catapult strikes a gate of at most 30 first, then an enemy."""
    if battle_records.gate_0803eea8(state) <= 0x1E and strikes_the_gate_08026294(state, officer):
        return True
    enemy = whom_to_bombard_08024898(state, officer)
    if enemy == battle_records.NOBODY or not may_bombard_0802c560(state, officer, enemy, battle_records.distance_0802cb60(state, officer, enemy)):
        return False
    gba_battle_apply_catapult_bombard(state, officer, enemy)
    return True


def shoots_080266e8(state: Any, officer: int) -> bool:
    """``0x080266E8``: the unit shoots, with fire when it may; crossbows wait three times in ten and always on a bridge."""
    kind = battle_records.kind_0805ba08(state, officer)
    if kind == battle_records.CATAPULT:
        return catapult_shoots_08026638(state, officer)
    if kind not in (battle_records.CROSSBOW, battle_records.STRONG_BOW, battle_records.AUTO_BOW):
        return False
    if battle_records.ground_0805c470(state, officer) == 0x0F or rng.chance(0x1E):
        return False
    enemy = whom_to_shoot_0802484c(state, officer)
    if enemy == battle_records.NOBODY:
        return False
    if may_use_fire_0802c31c(state, officer):
        gba_battle_apply_fire_arrow(state, officer, enemy)
    else:
        gba_battle_apply_ranged_attack(state, officer, enemy)
    return True


# ---- fire and stratagems ----
def whom_to_burn_08024ec8(state: Any, officer: int) -> int:
    """``0x08024EC8``: the enemy beside the unit whom fire hurts most (``0x08024454``), with at least half the men of ``0x0200EFB8``."""
    least = _estimate(state).men >> 1

    def worth(enemy: int) -> int:
        men = battle_records.men_0805acf8(state, enemy)
        if men < least or battle_records.distance_0802cb60(state, officer, enemy) > 1:
            return 0
        skill = battle_records.best_wits_0805bf44(state, enemy) + battle_records.morale_0805af48(state, battle_records.root_0805a6b8(state, enemy))
        tied = battle_records.confused_0805c290(state, enemy) or battle_records.chained_0805c3f0(state, enemy)
        return 20 - skill // 20 + (10 if tied else 0) + (men >> 10)

    _who_looks(state, officer, least, 1)
    return best_enemy_08023b54(state, worth)[0]


def sets_fire_0802709c(state: Any, officer: int, sure: int) -> bool:
    """``0x0802709C(sure)``: fire before the wind, on an enemy beside the unit or on the free cell between the two.

    With ``sure`` the unit needs an intelligence of 90, otherwise one that falls with the rounds; the free cell is taken only
    without it, and against twice its own strength.
    """
    from . import battle_orders

    cells, seen, work = battle_orders.fire_cells_08054b10(state, officer), _estimate(state), battle_records.battle_work(state)
    if not cells or seen.men > (0x57E3 if sure else 0x2BF1):
        return False
    if battle_records.best_wits_0805bf44(state, officer) < (0x5A if sure else 0x46 - work[0] & 0xFF):
        return False
    if work[4] == 2:  # the wind turns: any order of the six directions
        _shuffle_directions_08023a4c(state.battle)
        wind = 0
    else:
        wind = work[3] + 1
    enemy = whom_to_burn_08024ec8(state, officer)
    if enemy != battle_records.NOBODY:
        before_the_wind = state.battle.direction_priority_atlas[wind][:6 if battle_records.men_0805acf8(state, enemy) >> 1 > seen.men else 3]
        x, y = battle_records.cell_0805a780(state, enemy)
        if battle_records.direction_0803f8d0(state, officer, enemy) in before_the_wind and x + 20 * y in cells:
            battle_orders.set_fire_08054f10(state, officer, x, y)
            return True
    if sure or seen.strength <= 200:
        return False
    x, y, ground = battle_records.step_0803f7b8(state, *battle_records.cell_0805a780(state, officer), wind)
    if not ground or battle_records.occupant_0803df98(state, x, y) != battle_records.NOBODY:
        return False
    behind_x, behind_y, ground = battle_records.step_0803f7b8(state, x, y, wind)
    behind = battle_records.occupant_0803df98(state, behind_x, behind_y) if ground else battle_records.NOBODY
    if behind == battle_records.NOBODY or not battle_records.apart_0805c68c(state, officer, behind) or x + 20 * y not in cells:
        return False
    battle_orders.set_fire_08054f10(state, officer, x, y)
    return True


def may_try_a_trick_08024f50(state: Any, officer: int, least: int) -> bool:
    """``0x08024F50``: the wits suffice, the enemy has at least ``least`` per cent of the own strength, and the temper allows a trick."""
    wits, soft = battle_records.best_wits_0805bf44(state, officer), battle_records.softest_0805bfe8(state, officer)
    state.battle.ai_word_0200effc = wits
    if wits <= 0x45 and rng.chance(100 - (wits + 4 * soft)):
        return False
    return _estimate(state).strength >= least and not rng.chance(7 * (battle_records.hardest_0805b4a4(state, officer) - soft + 7) // 2)


def _in_the_mood_for_tricks(state: Any, officer: int) -> bool:
    return rng.chance(7 * battle_records.softest_0805bfe8(state, officer) + 5)


def _simple_mind(state: Any, enemy: int) -> int:
    """The end of ``0x08024728`` and of ``0x080247B8``: 100 less a third of the wits and ten times the softness."""
    return max(0, 100 - (battle_records.best_wits_0805bf44(state, enemy) // 3 + 10 * battle_records.softest_0805bfe8(state, enemy)))


def believes_a_report_080564b0(state: Any, officer: int, enemy: int) -> bool:
    """``0x080564B0``: a helper from another city of the other side whose city is still his force's."""
    return (commands._gba_unit_mode_0805bc24(state, enemy) not in (0, 3) and battle_records.apart_0805c68c(state, officer, enemy)
            and battle_records.at_home_0805cb4c(state, enemy))


def whom_to_send_home_080251fc(state: Any, officer: int) -> int:
    """``0x080251FC``: who believes a false report (``0x08024728``)."""
    from . import battle_orders

    if not battle_orders.false_report_08056388(state, officer):
        return battle_records.NOBODY
    _who_looks(state, officer)
    if not may_try_a_trick_08024f50(state, officer, 0xC8) or not rng.chance(battle_records.round_0200f450(state) + 5):
        return battle_records.NOBODY
    return best_enemy_08023b54(state, lambda enemy: _simple_mind(state, enemy) if believes_a_report_080564b0(state, officer, enemy) else 0)[0]


def whom_to_set_at_odds_08025028(state: Any, officer: int) -> int:
    """``0x08025028``: whose officers turn against each other (``0x080246A0``); the commander is content with less than the others."""
    from . import battle_orders

    targets = battle_orders.strife_targets_08053454(state, officer)
    if not targets:
        return battle_records.NOBODY
    _who_looks(state, officer)
    if not _in_the_mood_for_tricks(state, officer) or not may_try_a_trick_08024f50(state, officer, 0x5A):
        return battle_records.NOBODY
    seen, wits = _estimate(state), battle_records.best_wits_0805bf44(state, officer)
    least = (15 if officer == seen.chief else 20) >> (seen.strength > 0x78)

    def worth(enemy: int) -> int:
        value = trick_score_08024550(state, wits, enemy) if enemy in targets else 0
        return value if value >= least else 0

    return best_enemy_08023b54(state, worth)[0]


def whom_to_confuse_080250c4(state: Any, officer: int) -> int:
    """``0x080250C4``: whom to confuse who is not confused yet (``0x080245E0``)."""
    from . import battle_orders

    return _whom_to_trick(state, officer, battle_orders.confusion_targets_08052d90, battle_records.confused_0805c290)


def whom_to_chain_08025160(state: Any, officer: int) -> int:
    """``0x08025160``: whom to chain who is not in chains yet (``0x08024640``)."""
    from . import battle_orders

    return _whom_to_trick(state, officer, battle_orders.chain_targets_080558fc, battle_records.chained_0805c3f0)


def _whom_to_trick(state: Any, officer: int, targets_of: Callable[[Any, int], Sequence[int]], done: Callable[[Any, int], bool]) -> int:
    targets = targets_of(state, officer)
    if not targets:
        return battle_records.NOBODY
    _who_looks(state, officer)
    if not _in_the_mood_for_tricks(state, officer) or not may_try_a_trick_08024f50(state, officer, 0x78):
        return battle_records.NOBODY
    wits = battle_records.best_wits_0805bf44(state, officer)

    def worth(enemy: int) -> int:
        value = trick_score_08024550(state, wits, enemy) if enemy in targets and not done(state, enemy) else 0
        return value if value >= 20 else 0

    return best_enemy_08023b54(state, worth)[0]


def whom_to_insult_0802528c(state: Any, officer: int) -> int:
    """``0x0802528C``: whom to insult from the castle (``0x080247B8``).

    The ROM keeps the side of the unit in ``0x0200EFFC`` to leave out its own side, but ``0x08024F50`` has written the wits over it.
    """
    from . import battle_orders

    if not battle_records.castle_0803f000(state) or not battle_records.capable_0804d9ec(state, officer, battle_orders.TAUNT):
        return battle_records.NOBODY
    _who_looks(state, officer, battle_records.side_0805bd18(state, officer))
    if not may_try_a_trick_08024f50(state, officer, 0x96) or not rng.chance(battle_records.round_0200f450(state) >> 1):
        return battle_records.NOBODY
    wits = state.battle.ai_word_0200effc
    return best_enemy_08023b54(state, lambda enemy: _simple_mind(state, enemy) if battle_records.side_0805bd18(state, enemy) != wits else 0)[0]


def tries_a_trick_08027960(state: Any, officer: int) -> bool:
    """``0x08027960``: thunder, a false report, strife, a rock, confusion, chains or an insult, the first for which there is an enemy."""
    from . import battle_orders

    seen = _estimate(state)
    if rng.chance(5) or seen.strength <= 0x63 and seen.men > 0x4650:
        return False
    if battle_orders.thunder_08055cbc(state, officer) and seen.strength > 0x46:  # 0x08024F18
        battle_orders.thunder_080562d4(state, officer)
        return True

    def tried(whom: Callable[[Any, int], int], order: Callable[[Any, int, int], int]) -> bool:
        enemy = whom(state, officer)
        if enemy == battle_records.NOBODY:
            return False
        order(state, officer, enemy)
        return True

    if tried(whom_to_send_home_080251fc, battle_orders.false_report_08056858) or tried(whom_to_set_at_odds_08025028, battle_orders.friendly_fire_08053610):
        return True
    rock = where_a_rock_falls_08025340(state, officer)
    if rock is not None:
        battle_orders.rockfall_080549a0(state, officer, *rock)
        return True
    return (tried(whom_to_confuse_080250c4, battle_orders.confuse_08053094) or tried(whom_to_chain_08025160, battle_orders.chain_08055b3c)
            or tried(whom_to_insult_0802528c, battle_orders.insult_08032a54))


# ---- duel and charge ----
def whom_to_challenge_08024984(state: Any, officer: int) -> int:
    """``0x08024984``: the leader of the unit a duel with whom promises most; a bold unit needs less martial, a tired one never fights."""
    seen, martial = _estimate(state), commands.gba_officer_effective_martial_08006af4(state, officer)
    _who_looks(state, officer, martial)
    if seen.strength <= 0x77 and martial <= 0x4F or martial < 0x50 - 8 * battle_records.hardest_0805b4a4(state, officer):
        return battle_records.NOBODY
    freshest = state.battle.ai_byte_0200effe = battle_records.freshest_0805b180(state, officer)
    if freshest <= 0x55:
        return battle_records.NOBODY
    enemy = best_enemy_08023b54(state, lambda enemy: duel_score_08023ec4(state, officer, enemy, seen.strength, seen.men))[0]
    return enemy if enemy == battle_records.NOBODY else battle_records.root_0805a6b8(state, enemy)


def duels_08026a84(state: Any, officer: int) -> bool:
    """``0x08026A84``: a small unit without planted or promised officers asks for a duel; from afar the attackers hesitate."""
    from . import battle_orders

    seen = _estimate(state)
    if seen.men > 0x1D4C or promised_08008f4c(state, officer) or mole_08008f24(state, officer) or seen.strength <= 0x63 or seen.share > 0x32:
        return False
    enemy = whom_to_challenge_08024984(state, officer)
    if enemy == battle_records.NOBODY:
        return False
    apart = battle_records.distance_0802cb60(state, officer, enemy)
    if not may_duel_0802c500(state, officer, enemy, apart):
        return False
    if apart != 1 and rng.chance(0x41) and battle_records.side_0805bd18(state, officer) != 0:
        return False
    battle_orders.duel_0802b3b8(state, officer, enemy)
    return True


def charges_080267ec(state: Any, officer: int) -> bool:
    """``0x080267EC``: a unit of 2047 men or more charges when it is surrounded, sure of itself, in the fire, or short of food."""
    seen = _estimate(state)
    if seen.men <= 0x7FF:
        return False
    _who_looks(state, officer, battle_records.men_0805acf8(state, officer), 1)  # 0x08024934
    enemy, worth, _total = best_enemy_08023b54(state, lambda enemy: charge_score_08023d2c(state, officer, enemy))
    if enemy == battle_records.NOBODY:
        return False
    around = len(battle_records.enemies_0804d658(state, officer, False))
    rounds_left = 30 - battle_records.round_0200f450(state)
    if not (around > 4 or around > 2 and rng.chance(12 * battle_records.hardest_0805b4a4(state, officer)) or worth > 0x45
            or battle_records.burning_0805c614(state, officer)
            or seen.food < seen.enemy_food and seen.food < commands.gba_signed_quotient_080cbb6c(2 * rounds_left, 3) & 0xFF):
        return False
    gba_battle_apply_direct_assault(state, officer, enemy)
    return True


# ---- the common attack and the plain one ----
def _strike_together(state: Any, officer: int, enemy: int) -> bool:
    """Outside a castle a unit with a leadership above 69 calls the others around the enemy to a common attack ``0x08029BD4``."""
    if battle_records.castle_0803f000(state) or commands.gba_officer_chain_max_effective_leadership_0805b670(state, officer) <= 0x45:
        return False
    helpers = gba_battle_cooperative_helper_list(state, officer, enemy)
    if len(helpers) <= 1:
        _list_the_enemies(state)
        return False
    gba_battle_cooperative_handler_08029bd4(state, officer, enemy)
    return True


def strikes_beside_08026944(state: Any, officer: int, moves: int) -> bool:
    """``0x08026944(moves)``: the weakest enemy beside the unit; with ``moves`` in a common attack, or from a better cell first."""
    enemy = weakest_beside_080248e4(state, officer)
    if enemy == battle_records.NOBODY:
        return False
    engine = battle_records.siege_0805bb6c(state, officer)
    if moves:
        if _strike_together(state, officer, enemy):
            return True
        if not engine and takes_a_better_cell_08025bc0(state, officer, enemy, len(battle_records.enemies_0804d658(state, officer, False))):
            return True
    if engine:
        return False
    gba_battle_attack_apply_normal(state, officer, enemy)
    return True


def strikes_the_gate_08026294(state: Any, officer: int) -> bool:
    """``0x08026294``: the unit strikes the nearest cell of the gate, an engine from afar, another one from beside it."""
    gate = battle_records.gate_0803eea8(state)
    if battle_records.side_on_turn(state) != 1 or gate == 0:
        return False
    x, y = battle_records.cell_0805a780(state, officer)
    engine = battle_records.siege_0805bb6c(state, officer)
    if engine:
        x, y, _ground = battle_records.second_cell(state, x, y)
    gate_x, gate_y = battle_records.nearest_gate_0802d350(state, x, y)
    if not engine:
        if not beside_the_gate_0803dea8(state, x, y):
            return False
        if not battle_records.horsemen_0805ba64(state, officer) and gate > 0x13 and battle_records.castle_0803f000(state):
            return False
    if not may_strike_gate_0802bdb4(state, officer, gate_x, gate_y):
        return False
    gba_battle_gate_assault_apply_0802bb14(state, officer)
    return True


# ---- moving ----
def _may_enter(state: Any, officer: int, x: int, y: int, ground: int) -> bool:
    """The test of ``0x080259EC``, ``0x08025BC0`` and ``0x080260CC``: no fire, no brushwood for horsemen, no bridge for those who cannot open gates."""
    return (not battle_records.fire_0803e8ec(state, x, y) and not (ground == 5 and battle_records.horsemen_0805ba64(state, officer))
            and not (ground == 0x0F and not battle_records.opens_gates_0805c6d0(state, officer)))


def wall_cells_0802d6d8(state: Any, below: int) -> list[tuple[int, int]]:
    """``0x0802D6D8(below)``: the free cells of a pass where the way over the wall begins, of height 5 on the wall and 1 below it."""
    height = 1 if below else 5
    return [(x, y) for x, y in GBA_BATTLE_MAP_CELLS
            if battle_records.height_0803eda0(state, x, y) == height and not battle_records.fire_0803e8ec(state, x, y)
            and battle_records.occupant_0803df98(state, x, y) == battle_records.NOBODY]


def walks_08030f44(state: Any, officer: int, x: int, y: int) -> int:
    """``0x08030F44(officer, x, y)``: as far towards the cell as the readiness lasts; 0 when the unit stays.

    To a unit on the other side of the wall of a pass (``0x0805CC10``) it goes to one of the cells where the way over begins, and
    from such a cell (``0x0803DE50``) over the wall.
    """
    there = battle_records.occupant_0803df98(state, x, y)
    if there != battle_records.NOBODY:
        here = battle_records.cell_0805a780(state, officer)
        if gba_battle_route_relation_direction(battle_records.low_codes(state), x, y, *here) != 0xFF:
            return 0
        height = battle_records.height_0803eda0(state, *here)
        other_height = battle_records.height_0803eda0(state, *battle_records.cell_0805a780(state, there))
        if battle_records.pass_0803efbc(state) and (height > 4) != (other_height > 4):
            at_the_wall = height in (1, 5)
            cells = wall_cells_0802d6d8(state, (height > 4) == at_the_wall)
            if cells:
                x, y = cells[rng.rand(len(cells))]
                if at_the_wall:
                    return battle_move.wall_step_08030194(state, officer, x, y)
            elif not at_the_wall:
                return 0
    if battle_move.build_route_0802e7e4(state, officer, x, y, 1, battle_records.readiness_0805b044(state, officer)) == 0:
        return 0
    return battle_move.walk_08030218(state, officer)


def takes_a_better_cell_08025bc0(state: Any, officer: int, enemy: int, around: int) -> bool:
    """``0x08025BC0(officer, enemy, around)``: before a blow the unit takes one of the two cells beside the way to the enemy.

    Fewer enemies around count first, then the ground and its height, then fewer comrades.
    """
    towards = battle_records.direction_0803f8d0(state, officer, enemy)
    if towards == 0xFF:  # the ROM reads 0x0200EFD0 + 1 + 6 * 0xFF, which lies in the block 0x0200F450
        ways = tuple(battle_records.battle_work(state)[0x17B:0x17D])
    else:
        ways = tuple(value for row in state.battle.direction_priority_atlas for value in row)[1 + 6 * towards:3 + 6 * towards]
    here, side = battle_records.cell_0805a780(state, officer), battle_records.side_on_turn(state)
    readiness = battle_records.readiness_0805b044(state, officer)
    comrades = len(battle_records.friends_0804d5a8(state, officer, False))
    firmness = GBA_BATTLE_GROUND_WORTH_081E2E30[battle_records.ground_0805c470(state, officer)] + battle_records.height_0803eda0(state, *here)
    chosen = None
    for way in ways:
        x, y, ground = battle_records.step_0803f7b8(state, *here, way)
        cost = gba_battle_terrain_cost_for_code(ground)
        if (not ground or not _may_enter(state, officer, x, y, ground) or cost > readiness
                or battle_records.occupant_0803df98(state, x, y) != battle_records.NOBODY):
            continue
        enemies = len(battle_records.around_0804d368(state, x, y, side ^ 1, False, False))
        worth = GBA_BATTLE_GROUND_WORTH_081E2E30[ground] + battle_records.height_0803eda0(state, x, y)
        if enemies < around:
            better, around = True, enemies
        elif enemies > around or readiness == cost:
            better = False
        elif worth != firmness:
            better, firmness = worth > firmness, max(worth, firmness)
        else:
            beside = len(battle_records.around_0804d368(state, x, y, side, False, False))
            better = beside < comrades or beside == comrades and rng.chance(0x19)
        if better:
            chosen = x, y
    return chosen is not None and walks_08030f44(state, officer, *chosen) != 0


def _shuffle_directions_08023a4c(battle: Any) -> None:
    """``0x08023A4C``: the numbers 1 to 6 in the drawn order into the first row of the directions ``0x0200EFD0``."""
    row = [0xFF] * 6
    value = 1
    while value <= 6:
        slot = rng.rand(6)
        if row[slot] == 0xFF:
            row[slot] = value
            value += 1
    battle.direction_priority_atlas = (tuple(row), *battle.direction_priority_atlas[1:])


def step_away_080259ec(state: Any, officer: int, x: int, y: int, way: int, steps: int) -> int:
    """``0x080259EC``: what the step from the cell costs, one more past a comrade; 0xFF for one the unit cannot take or that ends beside an enemy."""
    to_x, to_y, ground = battle_records.step_0803f7b8(state, x, y, way)
    if not ground or (to_x, to_y) == battle_records.cell_0805a780(state, officer) or not _may_enter(state, officer, to_x, to_y, ground):
        return 0xFF
    there = battle_records.occupant_0803df98(state, to_x, to_y)
    if there != battle_records.NOBODY and battle_records.apart_0805c68c(state, officer, there):
        return 0xFF
    cost = gba_battle_terrain_cost_for_code(ground)
    if cost == 0xFF or cost + (there != battle_records.NOBODY) > steps:
        return 0xFF
    if battle_records.around_0804d368(state, to_x, to_y, battle_records.side_on_turn(state) ^ 1, False, False):
        return 0xFF
    return cost + (there != battle_records.NOBODY)


def moves_away_08025f30(state: Any, officer: int) -> bool:
    """``0x08025F30``: the unit goes, step by step in the direction of the first one, where no enemy stands beside it."""
    if battle_records.lake_0803ef78(state) and battle_records.burning_0805c614(state, officer):
        return False
    _shuffle_directions_08023a4c(state.battle)
    start = x, y = battle_records.cell_0805a780(state, officer)
    steps, row = battle_records.readiness_0805b044(state, officer), 0
    while True:
        for way in state.battle.direction_priority_atlas[row]:
            cost = step_away_080259ec(state, officer, x, y, way, steps)
            if cost != 0xFF:
                break
        else:
            break
        x, y, _ground = battle_records.step_0803f7b8(state, x, y, way)
        steps, row = max(0, steps - cost), row or way
        if steps <= 1:
            break
    return (x, y) != start and walks_08030f44(state, officer, x, y) != 0


def leaves_the_fire_080260cc(state: Any, officer: int) -> int:
    """``0x080260CC``: before the wind out of the fire, or a blow when the unit cannot walk; without a free cell it answers the readiness."""
    work = battle_records.battle_work(state)
    if work[4] == 2:
        _shuffle_directions_08023a4c(state.battle)
        ways = state.battle.direction_priority_atlas[0]
    else:
        ways = state.battle.direction_priority_atlas[work[3] + 1]
    readiness = battle_records.readiness_0805b044(state, officer)
    for way in ways:
        x, y, ground = battle_records.step_0803f7b8(state, *battle_records.cell_0805a780(state, officer), way)
        if (ground and _may_enter(state, officer, x, y, ground) and gba_battle_terrain_cost_for_code(ground) <= readiness
                and battle_records.occupant_0803df98(state, x, y) == battle_records.NOBODY):
            if walks_08030f44(state, officer, x, y) == 0:
                strikes_beside_08026944(state, officer, 0)
            return 0
    return readiness


# ---- towards the enemy ----
def cell_under_the_wall_0802d488(state: Any, officer: int) -> tuple[int, int]:
    """``0x0802D488``: the nearest cell below a wall 0x0C, farther by a hundredth of the men of the first enemy above it; (0xFF, 0xFF) without one."""
    low, here = battle_records.low_codes(state), battle_records.cell_0805a780(state, officer)
    best, least = (0xFF, 0xFF), 0xFF
    for x, y in GBA_BATTLE_MAP_CELLS:
        if gba_battle_low_code_at(low, x, y) in (0, 0x0C, 0x0D) or battle_records.look_0803f7f0(state, x, y, 1)[2] != 0x0C:
            continue
        far = gba_battle_hex_distance(*here, x, y)
        for above in range(y, 0, -1):
            there = battle_records.occupant_0803df98(state, x, above)
            if there != battle_records.NOBODY and battle_records.apart_0805c68c(state, officer, there):
                far += battle_records.men_0805acf8(state, there) // 100
                break
        if far < least or far == least and rng.chance(0x32):
            best, least = (x, y), far
    return best


def cell_over_a_bridge_0802d6a0(state: Any, officer: int) -> tuple[int, int]:
    """``0x0802D6A0``: the nearest cell above a bridge 0x0F (``0x0802D604``); on the upper edge of the map a bridge cell will do too."""
    low = battle_records.low_codes(state)

    def wanted(x: int, y: int) -> bool:
        bridge = gba_battle_low_code_at(low, x, y) == 0x0F
        below = battle_records.look_0803f7f0(state, x, y, 4)[2] == 0x0F
        return bridge or below if y == 0 else below and not bridge

    return battle_records.nearest_cell_0802cefc(state, *battle_records.cell_0805a780(state, officer), wanted)


def cell_at_the_gate_0802d2e4(state: Any, officer: int) -> tuple[int, int]:
    """``0x0802D2E4``: the nearest cell beside the gate (``0x0803DEA8``) that is free and does not burn (``0x0802D280``)."""
    def wanted(x: int, y: int) -> bool:
        return (battle_records.occupant_0803df98(state, x, y) == battle_records.NOBODY and not battle_records.fire_0803e8ec(state, x, y)
                and beside_the_gate_0803dea8(state, x, y))

    return battle_records.nearest_cell_0802cefc(state, *battle_records.cell_0805a780(state, officer), wanted)


def cell_to_shoot_from_0802dab4(state: Any, enemy: int) -> tuple[int, int]:
    """``0x0802DAB4``: the farthest free cell from which a catapult reaches the enemy; (0xFF, 0xFF) without one.

    The worth of every cell, twice the distance (``0x0802D9BC``) and ``rand(3)``, stands in the field ``0x0200F03C``.
    """
    closed, low = (0, 0x0A, 0x0C, 0x0D), battle_records.low_codes(state)
    there, raised = battle_records.cell_0805a780(state, enemy), battle_records.ground_0805c470(state, enemy) in (0x0A, 0x0F)
    nearest, farthest = (9, 99) if raised else (2, 7)

    def worth(x: int, y: int) -> int:
        if (gba_battle_low_code_at(low, x, y) in closed or battle_records.occupant_0803df98(state, x, y) != battle_records.NOBODY
                or battle_records.fire_0803e8ec(state, x, y)):
            return 0
        far = gba_battle_hex_distance(*there, x, y)
        if raised:
            drop = battle_records.height_0803eda0(state, *there) - battle_records.height_0803eda0(state, x, y)
            far = far * far + drop * drop & 0xFFFF
        if not nearest < far < farthest or battle_records.second_cell(state, x, y)[2] in closed:
            return 0
        return 2 * far + rng.rand(3)

    field = battle_move.way_0200f03c(state)
    for x, y in GBA_BATTLE_MAP_CELLS:
        field[x + 20 * y] = worth(x, y)
    x, y = max(GBA_BATTLE_MAP_CELLS, key=lambda cell: field[cell[0] + 20 * cell[1]])
    return (x, y) if field[x + 20 * y] else (0xFF, 0xFF)


def goes_under_the_wall_080254c4(state: Any, officer: int) -> bool:
    """``0x080254C4``: in a castle one who can climb goes below the wall, unless he stands on it or beside a bridge."""
    here, side_way = battle_records.cell_0805a780(state, officer), 6 if battle_records.mirrored_0803f050(state) else 2
    if (not battle_records.opens_gates_0805c6d0(state, officer) or battle_records.ground_0805c470(state, officer) in (0x0A, 0x0F)
            or battle_records.look_0803f7f0(state, *here, 1)[2] == 0x0F or battle_records.look_0803f7f0(state, *here, side_way)[2] == 0x0F):
        return False
    x, y = cell_under_the_wall_0802d488(state, officer)
    return x != 0xFF and walks_08030f44(state, officer, x, y) != 0


def goes_to_a_bridge_080255e8(state: Any, officer: int) -> bool:
    """``0x080255E8``: on the wall one of the garrison goes above a bridge, unless he stands at one."""
    here, side_way = battle_records.cell_0805a780(state, officer), 5 if battle_records.mirrored_0803f050(state) else 3
    if (not battle_records.castle_0803f000(state) or battle_records.side_0805bd18(state, officer) != 0
            or battle_records.ground_0805c470(state, officer) != 0x0A
            or battle_records.look_0803f7f0(state, *here, 4)[2] == 0x0F or battle_records.look_0803f7f0(state, *here, side_way)[2] == 0x0F):
        return False
    x, y = cell_over_a_bridge_0802d6a0(state, officer)
    return x != 0xFF and walks_08030f44(state, officer, x, y) != 0


def goes_to_the_rocks_08025738(state: Any, officer: int) -> bool:
    """``0x08025738``: on the wall one of the garrison who knows how to throw rocks goes to a free cell 0x0B (``0x0803DF44``)."""
    from . import battle_orders

    if (not battle_records.castle_0803f000(state) or battle_records.side_0805bd18(state, officer) != 0
            or battle_records.way_out_0803df44(state, *battle_records.cell_0805a780(state, officer))
            or battle_records.ground_0805c470(state, officer) != 0x0A or not battle_records.capable_0804d9ec(state, officer, battle_orders.ROCK)):
        return False
    cells = [cell for cell in GBA_BATTLE_MAP_CELLS
             if battle_records.way_out_0803df44(state, *cell) and battle_records.occupant_0803df98(state, *cell) == battle_records.NOBODY]
    return bool(cells) and walks_08030f44(state, officer, *cells[rng.rand(len(cells))]) != 0


def goes_to_the_gate_0802583c(state: Any, officer: int) -> bool:
    """``0x0802583C``: an attacker goes beside the gate while it stands, in a castle only horsemen and rams."""
    kind = battle_records.kind_0805ba08(state, officer)
    if (battle_records.gate_0803eea8(state) == 0 or battle_records.side_0805bd18(state, officer) == 0
            or battle_records.castle_0803f000(state) and kind not in (battle_records.HORSE, battle_records.RAM)):
        return False
    to_x, to_y = cell_at_the_gate_0802d2e4(state, officer)
    if to_x == 0xFF:
        return False
    x, y = battle_records.cell_0805a780(state, officer)
    if kind == battle_records.RAM:
        x, y, _ground = battle_records.second_cell(state, x, y)
    return not beside_the_gate_0803dea8(state, x, y) and walks_08030f44(state, officer, to_x, to_y) != 0


def goes_to_shoot_08025968(state: Any, officer: int, enemy: int) -> bool:
    """``0x08025968``: the catapult goes where it reaches the enemy."""
    x, y = cell_to_shoot_from_0802dab4(state, enemy)
    if x == 0xFF:
        return False
    x, y, _ground = battle_records.step_0803f7b8(state, x, y, battle_records.engine_way(state))
    return walks_08030f44(state, officer, x, y) != 0


def _goes_straight(state: Any, officer: int, enemy: int) -> bool:
    """The test at ``0x08026C04``: no engine; from the wall of the castle the garrison comes down only for a commander on the wall or a weak enemy."""
    if battle_records.siege_0805bb6c(state, officer):
        return False
    if not battle_records.castle_0803f000(state) or commands._gba_unit_mode_0805bc24(state, officer) != 0:
        return True
    return (battle_records.commander_0805bea8(state, enemy) and battle_records.ground_0805c470(state, enemy) == 0x0A
            or battle_records.ground_0805c470(state, officer) != 0x0A or _estimate(state).strength <= 0x19)


def goes_for_08026ba0(state: Any, officer: int, enemy: int, x: int, y: int) -> bool:
    """``0x08026BA0(officer, enemy, x, y)``: towards the enemy, and a blow at him or at the weakest beside the unit; only an engine may do nothing."""
    if shoots_080266e8(state, officer):
        return True
    engine = battle_records.siege_0805bb6c(state, officer)
    if battle_records.kind_0805ba08(state, officer) == battle_records.CATAPULT and goes_to_shoot_08025968(state, officer, enemy):
        return True
    apart = battle_records.distance_0802cb60(state, officer, enemy)
    if _goes_straight(state, officer, enemy) and walks_08030f44(state, officer, x, y):
        return True
    if engine or apart > 1:
        if (goes_to_a_bridge_080255e8(state, officer) or goes_to_the_rocks_08025738(state, officer) or goes_under_the_wall_080254c4(state, officer)
                or goes_to_the_gate_0802583c(state, officer) or strikes_the_gate_08026294(state, officer) or shoots_080266e8(state, officer)):
            return True
        enemy = weakest_beside_080248e4(state, officer)
        if enemy == battle_records.NOBODY:
            return waits_08027b3c(state, officer)
    if officer != _estimate(state).chief and charges_080267ec(state, officer):
        return True
    return _strikes(state, officer, enemy)


def _strikes(state: Any, officer: int, enemy: int) -> bool:
    """The end of ``0x08026BA0`` and of ``0x08026EC4``: the common attack, a better cell or the plain blow."""
    if _strike_together(state, officer, enemy):
        return True
    _list_the_enemies(state)
    if battle_records.siege_0805bb6c(state, officer):
        return False
    if takes_a_better_cell_08025bc0(state, officer, enemy, len(battle_records.enemies_0804d658(state, officer, False))):
        return True
    gba_battle_attack_apply_normal(state, officer, enemy)
    return True


def _goes_for_the_chief(state: Any, officer: int) -> bool:
    """``0x08026BA0`` for the first commander of the enemy, ``0x0200EFBE``."""
    enemy = _estimate(state).enemy_chief
    return goes_for_08026ba0(state, officer, enemy, *battle_records.cell_0805a780(state, enemy))


def helps_08026ec4(state: Any, officer: int) -> bool:
    """``0x08026EC4``: against the enemy who presses the first commander of its own side, else to his side, else a blow at whoever stands beside the unit.

    Its six callers hand over ``0x0200EFBC``, the commander, whom ``0x08026ECE`` reads there once more.
    """
    friend = _estimate(state).chief
    enemy, _pressure = enemies_near_08024acc(state, friend)
    if enemy != battle_records.NOBODY:
        return goes_for_08026ba0(state, officer, enemy, *battle_records.cell_0805a780(state, enemy))
    if (walks_08030f44(state, officer, *battle_records.cell_0805a780(state, friend)) or strikes_the_gate_08026294(state, officer)
            or shoots_080266e8(state, officer)):
        return True
    enemy = weakest_beside_080248e4(state, officer)
    if enemy == battle_records.NOBODY:
        return waits_08027b3c(state, officer)
    return charges_080267ec(state, officer) or _strikes(state, officer, enemy)


# ---- the gate, the officers of the city, waiting ----
def _gate_mark_0200f960(state: Any, x: int, y: int) -> int:
    """The byte that ``0x0803DEA8`` compares with 0x0A; the cell of the record 0xFFFF may lie behind the map.

    There ``0x0200FA44`` .. ``0x0200FAEF`` hold the clouds of ``0x08039E00``, which the display alone writes, and none of its bytes is 0x0A:
    0, 0x20, 0x50 or 0x70, and where a cloud stands after the 99 steps of its caller: 0, 3 or -3, or 0x20 beside it.
    """
    at = 0x0200F960 + x + 20 * y
    if 0x0200FA44 <= at < 0x0200FAF0:
        return 0
    return battle_records.raw_code(state, x, y)


def beside_the_gate_0803dea8(state: Any, x: int, y: int) -> bool:
    """``0x0803DEA8``: the raw layer ``0x0200F960`` holds the gate (0x0A); on a pass a cell of height 1 beside the wall."""
    if battle_records.castle_0803f000(state):
        return _gate_mark_0200f960(state, x, y) == 0x0A
    return battle_records.pass_0803efbc(state) and battle_move.beside_the_wall_0804d92c(state, x, y) and battle_records.height_0803eda0(state, x, y) == 1


def mends_the_gate_0802542c(state: Any, officer: int) -> bool:
    """``0x0802542C``: chance 100 - gate; never while the last enemy unit on the map stands away from the gate."""
    from . import battle_orders

    if not battle_orders.mends_gate_08032334(state, officer):
        return False
    gate, seen = battle_records.gate_0803eea8(state), _estimate(state)
    if gate > 100:
        return False
    if seen.enemies == 1 and not beside_the_gate_0803dea8(state, *battle_records.cell_0805a780(state, seen.enemy_chief)):
        return False
    return rng.chance(100 - gate)


def waits_08027b3c(state: Any, officer: int) -> bool:
    """``0x08027B3C``: nothing else to do; the unit mends the gate, or only its turn is over."""
    from . import battle_orders

    if mends_the_gate_0802542c(state, officer):
        battle_orders.repair_gate_080323c4(state)
    battle_records.put(state, battle_records.root_0805a6b8(state, officer), 0x16, 0, 1)
    return True


def officers_join_080273a8(state: Any, loyalty: int) -> None:
    """``0x080273A8(loyalty)``: up to three officers of the castle's city join its main ring as one unit and take their place."""
    from . import battle_opening

    city = battle_records.city_0200f457(state)
    listed = [
        officer for officer in commands._gba_listed_020106a8(state, commands._gba_city_selector_ids_0800a9e4(state, city, 0x10))
        if not commands._gba_unit_bit_08007ab4(state, officer, 0x80) and commands._gba_loyalty_08006fc8(state, officer) >= loyalty
        and not commands._gba_is_ruler_08009040(state, officer)
    ]
    if len(listed) > 1:
        worth = [commands._gba_officer_field_08008b60(state, officer, 0) for officer in listed]
        listed = [listed[at] for at in commands.gba_comb_order_0800bad0(worth)]
    commands._gba_write_candidate_ids_020106a8(state, listed)
    room = 10 - len(battle_records.officers_08040ac0(state, 0, False))
    officers = listed[:min(3, room)]
    share = min(commands.gba_city_soldiers_080a8724(state, city), 300)
    kind = 0
    for wanted, at in ((4, 0x28), (3, 0x24), (2, 0x22)):
        stock = commands._gba_city_field(state, city, at)
        if stock >= share:
            kind = wanted
            commands._gba_set_city_field(state, city, at, stock - share)
            break
    # 0x080277E4 accepts a resident with the role 7 or 8, and 0x0800A9E4 leaves him out: then nobody, 0xFFFF, gets the men.
    root = officers[0] if officers else battle_records.NOBODY
    for officer in officers:
        commands._gba_reset_runtime_b_0805cd38(state, officer)
        battle_records.put(state, officer, 0x10, root)  # 0x0805A6DC
        commands._gba_put_unit_mode_0805bc70(state, officer, 0)
        if officer != root:
            commands._gba_member_joins_0805ab90(state, root, officer)
        commands._gba_busy_08008eb0(state, officer)
        commands._gba_set_officer_bits_08007a0c(state, officer, 0x0800)
        commands._gba_leave_posts_080097ac(state, city, officer)
    battle_records.put(state, root, 0x12, share * 100)  # 0x0805AD1C
    commands._gba_mark_unit_0805bbac(state, root, kind)
    battle_records.fill_fire_arrows_0805cc94(state, root)  # before the unit gets its training: an officer of the city has no arrows
    battle_records.put(state, root, 0x14, commands._gba_city_byte(state, city, 0x20), 1)  # 0x0805AF0C
    battle_records.put(state, root, 0x15, commands._gba_city_byte(state, city, 0x1F), 1)  # 0x0805AF6C
    commands._gba_relink_class_0805a924(state, root)
    commands._gba_sub_city_soldiers_080a8850(state, city, share)
    if battle_records.delegated_0805be20(state, battle_records.primary_08040110(state, 0)):
        battle_records.mark(state, root, battle_records.DELEGATED, True)
    battle_opening.comes_out_08049100(state)


def calls_officers_080277e4(state: Any, officer: int) -> bool:
    """``0x080277E4``: the commander of a castle calls officers of the city into the battle."""
    from .battle_opening import start_cells_0803dd7c

    city = battle_records.city_0200f457(state)
    if not battle_records.castle_0803f000(state) or battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET] != 0:
        return False
    if len(battle_records.officers_08040ac0(state, 0, False)) > 9 or len(battle_records.units_08040834(state, 0, False)) > 4:
        return False
    if not start_cells_0803dd7c(state, officer) or commands.gba_city_soldiers_080a8724(state, city) <= 9:
        return False
    seen = _estimate(state)
    if seen.strength > 0x63:
        loyalty = 5000 // seen.strength + 0x2D
    elif seen.food > 5:
        return False
    else:
        loyalty = 0
    if not any(not commands._gba_is_ruler_08009040(state, other) and commands._gba_wound_08007d5c(state, other) == 0
               and not commands._gba_unit_bit_08007ab4(state, other, 0x80) and commands._gba_loyalty_08006fc8(state, other) >= loyalty
               for other in commands._gba_season_chain(state, city)):
        return False
    officers_join_080273a8(state, loyalty)
    return True


def city_to_flee_to_08058948(state: Any, officer: int) -> int:
    """``0x08058948``: a city for the officers left behind; 0xFF without one."""
    from . import battle_ending

    return battle_ending._city_for_residents_080583d0(state, officer, False) if battle_ending._neighbours(state, 5) else 0xFF


def sends_officers_away_08026590(state: Any, officer: int) -> bool:
    """``0x08026590``: the commander of a castle sends all the officers left in the city to another one."""
    from . import battle_ending

    if battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET] != 0 or not battle_records.castle_0803f000(state):
        return False
    city = battle_records.city_0200f457(state)
    if not any(True for _resident in commands._gba_season_chain(state, city)):
        return False
    refuge = city_to_flee_to_08058948(state, officer)
    if refuge == 0xFF:
        return False
    while waiting := tuple(commands._gba_season_chain(state, city)):
        battle_ending._resident_flees_080588ec(state, waiting[0], refuge)
    return True


# ---- before anything else ----
def runs_away_0802646c(state: Any, officer: int) -> bool:
    """``0x0802646C``: the unit leaves the battle.

    In the field the defenders go back into the castle at once. Without a city to go to only a strong officer
    of the garrison (martial above 0x5A) who is not the first of his side leaves, and only by chance.
    """
    from . import battle_ending

    mode = battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET]
    if mode == 0 and not battle_records.castle_0803f000(state):
        battle_ending.into_the_city_08057008(state, officer)
        return True
    first = officer == _estimate(state).chief
    if battle_ending.can_leave_0805caa8(state, officer):
        if first:
            battle_ending.side_leaves_08058e88(state, mode)
        else:
            battle_ending.order_to_leave_0805815c(state, officer)
        return True
    if first or mode != 0 or not rng.chance(max(0, commands.gba_officer_effective_martial_08006af4(state, officer) - 0x5A)):
        return False
    battle_records.spend_all_0805c194(state, officer)
    battle_ending.back_to_the_castle_0805eca4(state, officer, False)
    return True


def saves_itself_08022b60(state: Any, officer: int) -> bool:
    """``0x08022B60``: after the first rounds a unit that is hungry or too weak goes out of the way or leaves the battle."""
    side = battle_records.side_on_turn(state)
    castle, on_a_pass, seen = battle_records.castle_0803f000(state), battle_records.pass_0803efbc(state), _estimate(state)
    if commands._gba_city_blocked_080aa790(state, battle_records.city_0200f457(state)):
        first_rounds = 1
    else:
        first_rounds = 5 if side == 0 and (castle or on_a_pass) else 3
    if battle_records.round_0200f450(state) <= first_rounds:
        return False
    if on_a_pass and side == 0 and officer == battle_records.primary_08040110(state, 0) and battle_records.gate_0803eea8(state) <= 0x13:
        return runs_away_0802646c(state, officer)
    if commands._gba_battle_supply(state, side, 0x2E) == 0 and battle_records.morale_0805af48(state, officer) <= 0x1D:
        return runs_away_0802646c(state, officer)
    if battle_records.side_soldiers_0802e014(state, side ^ 1, False) < seen.men:
        return False
    if seen.hungry != side ^ 1 and seen.share > 0x5F and seen.strength > 800:
        return runs_away_0802646c(state, officer)
    if seen.men > 4000:
        return False
    enemy, pressure = enemies_near_08024acc(state, officer)
    if enemy == battle_records.NOBODY:
        return False
    if commands._gba_is_ruler_08009040(state, officer):
        pressure = state.battle.ai_total_score_0200fa42 = min(0xFFFF, 2 * pressure)  # 0x08022CF6
    if seen.men < max(pressure, 500):
        hard_pressed = battle_records.enemies_0804d658(state, officer, False) and seen.men > pressure >> 3
        if hard_pressed and (side == 0 or officer == seen.chief) and moves_away_08025f30(state, officer):
            return True
        return runs_away_0802646c(state, officer) or seen.strength <= 199 and moves_away_08025f30(state, officer)
    if not battle_records.supplies_0805c0dc(state, officer) and officer != seen.chief:
        return side != 0 and seen.strength > 150 and runs_away_0802646c(state, officer)
    if side == 0:
        return seen.share <= 80 and moves_away_08025f30(state, officer)
    return seen.share <= 50 and (moves_away_08025f30(state, officer) or _goes_for_the_chief(state, officer) or runs_away_0802646c(state, officer))


def out_of_the_fire_08022e78(state: Any, officer: int) -> bool:
    """``0x08022E78``: a unit in the fire puts it out on a lake, elsewhere it goes; only a unit without men then runs away."""
    from . import battle_orders

    if not battle_records.burning_0805c614(state, officer):
        return False
    if battle_records.lake_0803ef78(state):
        battle_orders.put_out_fire_080311a4(state)
        return True
    return leaves_the_fire_080260cc(state, officer) != 0xFF or _estimate(state).men <= 1 and runs_away_0802646c(state, officer)


def mole_08008f24(state: Any, officer: int) -> bool:
    """A planted officer, bit 8 of runtime-B ``+0x08``."""
    return commands._gba_unit_bit_08007ab4(state, officer, GBA_BATTLE_DEFECTION_MOLE_FLAG) != 0


def promised_08008f4c(state: Any, officer: int) -> bool:
    """An officer who has promised to change sides."""
    return commands._gba_unit_bit_08007ab4(state, officer, GBA_BATTLE_DEFECTION_BROKEN_FLAG) != 0


def of_the_main_army_0805c598(state: Any, officer: int) -> bool:
    """``0x0805C598``: the unit stands on one of the two main rings, 0 or 3."""
    return commands._gba_unit_mode_0805bc24(state, officer) in (0, 3)


def _may_persuade(state: Any, officer: int) -> bool:
    """The head of the three choices of ``0x08022EE4``: not on a lake, a unit of the main army, and outside a castle room for one more on its ring."""
    if battle_records.lake_0803ef78(state) or not of_the_main_army_0805c598(state, officer):
        return False
    return battle_records.castle_0803f000(state) or len(
        battle_records.units_08040834(state, commands._gba_unit_mode_0805bc24(state, officer), False)) != 5


def open_to_persuasion_08032020(state: Any, officer: int) -> bool:
    """``0x08032020``: ``0x08031F3C`` has nothing against the unit of the officer."""
    from . import battle_orders

    return battle_orders.no_persuasion_08031f3c(state, battle_records.root_0805a6b8(state, officer)) == 0


def _our_man(state: Any, officer: int, marked: Callable[[Any, int], bool]) -> int:
    """``0x08024B18`` and ``0x08024C40``: the first officer in an enemy unit who has the mark and serves the force of the unit (``0x0802414C``, ``0x080241D8``)."""
    nobody = battle_records.NOBODY
    _who_looks(state, officer, 0, 0)
    if not _may_persuade(state, officer):
        return nobody
    force = commands._gba_officer_owner_force_08006f48(state, officer)

    def ours(enemy: int) -> int:
        return next((member for member in battle_records.crew_of(state, enemy) if marked(state, member)
                     and commands._gba_mole_force_08007110(state, member) == force and open_to_persuasion_08032020(state, member)), nobody)

    enemy = best_enemy_08023b54(state, lambda enemy: ours(enemy) != nobody)[0]
    return enemy if enemy == nobody else ours(enemy)


def persuasion_score_08024264(state: Any, officer: int, target: int, least: int) -> int:
    """``0x08024264``: how open the officer of the enemy is to the ruler of the unit; 0 for ``least`` and below it (``0x0200EFFC``)."""
    if not of_the_main_army_0805c598(state, target) or commands._gba_is_ruler_08009040(state, target) or mole_08008f24(state, target):
        return 0
    loyalty = commands._gba_loyalty_08006fc8(state, target)
    if loyalty > 0x59:
        return 0
    lord, own_lord = (commands.gba_officer_force_valid_word_08009000(state, one) for one in (officer, target))
    distance = commands.gba_officer_profile_distance_080090ac(state, target, lord)
    if distance > commands.gba_officer_profile_distance_080090ac(state, target, own_lord):
        return 0
    bond = loyalty + 7 * commands.gba_profile_table_value_080082f4(state, target)
    appeal = commands.gba_officer_metric_08006c64(state, lord) // 3 + 80
    if appeal < bond:
        return 0
    score = commands.gba_u16_capped_subtract_08071194(appeal + commands.gba_signed_quotient_080cbb6c(75 - distance, 3) & 0xFFFF, bond)
    return score if score > least else 0


def whom_to_persuade_08024d68(state: Any, officer: int) -> int:
    """``0x08024D68``: the officer of the enemy who is most open to the unit's ruler."""
    if not _may_persuade(state, officer):
        return battle_records.NOBODY
    least = 0x28 if _estimate(state).strength > 0x96 else 0x32
    _who_looks(state, officer, least, 1)

    def score(member: int) -> int:
        return persuasion_score_08024264(state, officer, member, least) if open_to_persuasion_08032020(state, member) else 0

    enemy = best_enemy_08023b54(state, lambda enemy: max(map(score, battle_records.crew_of(state, enemy)), default=0))[0]  # 0x080243C8
    return enemy if enemy == battle_records.NOBODY else max(battle_records.crew_of(state, enemy), key=score)


def persuades_08022ee4(state: Any, officer: int) -> bool:
    """``0x08022EE4``: the unit talks to a planted officer, to one who has promised, or with money to the most open one."""
    from . import battle_orders

    target = _our_man(state, officer, mole_08008f24)
    if target == battle_records.NOBODY:
        target = _our_man(state, officer, promised_08008f4c)
    if (target == battle_records.NOBODY and commands._gba_battle_supply(state, battle_records.side_on_turn(state), 0x2A) > 100
            and not rng.chance(0x42)):
        target = whom_to_persuade_08024d68(state, officer)
    if target == battle_records.NOBODY:
        return False
    battle_orders.persuade_08031ca8(state, officer, target)
    return True


# ---- one unit ----
def commander_defends_0802231c(state: Any, officer: int) -> bool:
    """``0x0802231C``: the first commander of the defenders."""
    from . import battle_orders

    seen = _estimate(state)
    side, hard = battle_records.side_on_turn(state), battle_records.hardest_0805b4a4(state, officer)
    if not battle_records.castle_0803f000(state) and not battle_records.pass_0803efbc(state):
        if seen.hungry == side ^ 1:
            return moves_away_08025f30(state, officer) or waits_08027b3c(state, officer)
        if tries_a_trick_08027960(state, officer):
            return True
        if seen.strength > 8 * hard + 200:
            if rng.chance(25) and moves_away_08025f30(state, officer):
                return True
        elif _goes_for_the_chief(state, officer):
            return True
        return sets_fire_0802709c(state, officer, 1) or strikes_beside_08026944(state, officer, 1) or waits_08027b3c(state, officer)
    if calls_officers_080277e4(state, officer) or seen.strength > 0x78 and sends_officers_away_08026590(state, officer):
        return True
    if (seen.hungry == side and seen.enemies == 1 and battle_records.distance_0802cb60(state, officer, seen.enemy_chief) <= 2
            and _goes_for_the_chief(state, officer)):
        return True
    if battle_records.gate_0803eea8(state) <= 20 and rng.chance(50) and mends_the_gate_0802542c(state, officer):
        battle_orders.repair_gate_080323c4(state)
        return True
    if tries_a_trick_08027960(state, officer) or sets_fire_0802709c(state, officer, 0) or shoots_080266e8(state, officer):
        return True
    if seen.strength > 8 * hard + 150:
        if rng.chance(75) and moves_away_08025f30(state, officer):
            return True
    elif _goes_for_the_chief(state, officer):
        return True
    return strikes_beside_08026944(state, officer, 1) or waits_08027b3c(state, officer)


def defends_08022570(state: Any, officer: int) -> bool:
    """``0x08022570``: another unit of the defenders."""
    from . import battle_orders

    seen, side = _estimate(state), battle_records.side_on_turn(state)
    if battle_records.gate_0803eea8(state) <= 20 and rng.chance(50) and mends_the_gate_0802542c(state, officer):
        battle_orders.repair_gate_080323c4(state)
        return True
    if seen.hungry == side ^ 1:
        return helps_08026ec4(state, officer) or waits_08027b3c(state, officer)
    if tries_a_trick_08027960(state, officer):
        return True
    enemy = weakest_beside_080248e4(state, officer)
    if enemy != battle_records.NOBODY:
        weak = battle_records.men_0805acf8(state, enemy) < seen.men >> 2
        if ((weak or seen.hungry == side) and charges_080267ec(state, officer) or duels_08026a84(state, officer) or shoots_080266e8(state, officer)
                or strikes_beside_08026944(state, officer, 1)):
            return True
    if seen.hungry == side and _goes_for_the_chief(state, officer):
        return True
    hard = battle_records.hardest_0805b4a4(state, officer)
    if seen.strength <= 80:
        return charges_080267ec(state, officer) or _goes_for_the_chief(state, officer) or waits_08027b3c(state, officer)
    if seen.strength > 150:
        if seen.chief_rules and helps_08026ec4(state, officer):
            return True
        return (_goes_for_the_chief if hard > 5 else helps_08026ec4)(state, officer) or waits_08027b3c(state, officer)
    if hard > 4:
        return _goes_for_the_chief(state, officer) or waits_08027b3c(state, officer)
    if battle_records.castle_0803f000(state) and rng.chance(80) and helps_08026ec4(state, officer):
        return True
    return waits_08027b3c(state, officer)


def morale_of_the_mode_08040674(state: Any, mode: int) -> int:
    """``0x08040674``: the morale of the units of the mode, on the map or not, weighted by their men."""
    units = battle_records.units_08040834(state, mode, True)
    men = [battle_records.men_0805acf8(state, unit) for unit in units]
    return sum(many * battle_records.morale_0805af48(state, unit) for many, unit in zip(men, units)) // sum(men) & 0xFF if sum(men) else 0


def commander_attacks_080227ec(state: Any, officer: int) -> bool:
    """``0x080227EC``: the first commander of the attackers."""
    seen = _estimate(state)
    if seen.hungry == battle_records.side_on_turn(state) ^ 1 and not seen.besieged and morale_of_the_mode_08040674(state, 0) > 20:
        return moves_away_08025f30(state, officer) or waits_08027b3c(state, officer)
    if sets_fire_0802709c(state, officer, 1) or tries_a_trick_08027960(state, officer):
        return True
    if seen.share > (60 // seen.units if seen.units else 60) and _goes_for_the_chief(state, officer):
        return True
    return (shoots_080266e8(state, officer) or duels_08026a84(state, officer) or sets_fire_0802709c(state, officer, 0)
            or waits_08027b3c(state, officer))


def attacks_080228f8(state: Any, officer: int) -> bool:
    """``0x080228F8``: another unit of the attackers; before a castle a calm one turns to an enemy who threatens its commander."""
    seen = _estimate(state)
    if seen.hungry == battle_records.side_on_turn(state) ^ 1 and not seen.besieged:
        return helps_08026ec4(state, officer) or waits_08027b3c(state, officer)
    if (tries_a_trick_08027960(state, officer) or shoots_080266e8(state, officer) or sets_fire_0802709c(state, officer, 1)
            or duels_08026a84(state, officer) or charges_080267ec(state, officer)):
        return True
    if battle_records.castle_0803f000(state) and battle_records.hardest_0805b4a4(state, officer) <= 4:
        enemy = strongest_near_08024a5c(state, seen.chief)
        if (enemy != battle_records.NOBODY and seen.food > 5
                and battle_records.distance_0802cb60(state, officer, seen.enemy_chief) > battle_records.distance_0802cb60(state, officer, enemy)
                and goes_for_08026ba0(state, officer, enemy, *battle_records.cell_0805a780(state, enemy))):
            return True
    return _goes_for_the_chief(state, officer) or sets_fire_0802709c(state, officer, 0) or waits_08027b3c(state, officer)


def helper_acts_08022a7c(state: Any, officer: int) -> bool:
    """``0x08022A7C``: a unit from another city on either side."""
    seen = _estimate(state)
    if seen.hungry == battle_records.side_on_turn(state) ^ 1 and not seen.besieged and helps_08026ec4(state, officer):
        return True
    return (shoots_080266e8(state, officer) or sets_fire_0802709c(state, officer, 1) or duels_08026a84(state, officer) or charges_080267ec(state, officer)
            or strikes_beside_08026944(state, officer, 1) or _goes_for_the_chief(state, officer) or sets_fire_0802709c(state, officer, 0)
            or waits_08027b3c(state, officer))


def decides_08022fa8(state: Any, officer: int) -> bool:
    """``0x08022FA8``: what the unit does; the first commander of a side (``0x0200EFBC``) thinks otherwise than the rest."""
    if saves_itself_08022b60(state, officer) or out_of_the_fire_08022e78(state, officer) or persuades_08022ee4(state, officer):
        return True
    if not of_the_main_army_0805c598(state, officer):
        return helper_acts_08022a7c(state, officer)
    first = officer == _estimate(state).chief
    if battle_records.side_on_turn(state) == 0:
        return commander_defends_0802231c(state, officer) if first else defends_08022570(state, officer)
    return commander_attacks_080227ec(state, officer) if first else attacks_080228f8(state, officer)


def unit_acts_08023354(state: Any, officer: int) -> int:
    """``0x08023354``: the unit of ``0x0200FA3C`` acts; 1 when the battle is over."""
    from .battle_opening import music_mark_0802ecd4

    state.battle.current_selected_officer_id = officer
    look_at_the_battle_08023050(state, officer)
    _strategy_heading(state, officer)
    music_mark_0802ecd4(state)
    decides_08022fa8(state, officer)
    battle_records.put(state, battle_records.root_0805a6b8(state, officer), 0x16, 0, 1)
    battle_init.close_helper_080bf204(state)
    _picture_rests(state, officer)
    return gba_battle_result_conversion_0804ae20(state)


def _picture_rests(state: Any, unit: int) -> None:
    """``0x080BB714`` and ``0x080BB7C8``: the unit has acted."""
    battle_init.darken_080bb714(state, unit)
    battle_init.sum_lights_080bb7c8(state)


# ---- one mode ----
def order_score_08023594(state: Any, unit: int) -> int:
    """``0x08023594``: the power of the enemies beside the unit less its own and 50 times its best intelligence; its own power with no enemy there."""
    own = gba_battle_combat_power_core(state, unit, 0) // 10 & 0xFFFF
    beside = battle_records.enemies_0804d658(state, unit, True)
    if not beside:
        return own
    enemies = sum(gba_battle_combat_power_core(state, enemy, 0) // 10 for enemy in beside) & 0xFFFF
    return max(0, enemies - own) + battle_records.best_wits_0805bf44(state, unit) * 50 & 0xFFFF


def _units_in_order(state: Any, mode: int) -> list[int]:
    """The units of the mode on the map as ``0x0800BEF4`` sorts them by ``0x08023594``."""
    units = battle_records.units_08040834(state, mode, False)
    return [units[place] for place in gba_comb_order_0800bad0([order_score_08023594(state, unit) for unit in units])]


def _may_act(state: Any, unit: int, by_player: bool) -> bool:
    """The test of ``0x08023780`` before a unit acts; of the units of a player only those he has handed over (``0x0805BE20``)."""
    return (battle_records.readiness_0805b044(state, unit) != 0 and commands._gba_on_map_0805bd98(state, unit) != 0
            and not battle_records.marks(state, unit) & (battle_records.CONFUSED | battle_records.CHAINED)
            and (not by_player or battle_records.delegated_0805be20(state, unit)))


def caught_in_fire_08023690(state: Any, unit: int) -> bool:
    """``0x08023690``: the cell of the unit burns, and there is no way out, or the unit is confused or in chains."""
    from . import battle_orders

    x, y = battle_records.cell_0805a780(state, unit)
    return battle_records.fire_0803e8ec(state, x, y) and (
        not battle_orders.free_directions_0804d790(state, x, y, battle_records.kind_0805ba08(state, unit))
        or battle_records.marks(state, unit) & (battle_records.CONFUSED | battle_records.CHAINED) != 0)


def fire_holds_a_unit_08023708(state: Any, mode: int) -> bool:
    """``0x08023708``: does fire hold a unit of the mode?"""
    return any(caught_in_fire_08023690(state, unit) for unit in battle_records.units_08040834(state, mode, False))


def computer_moves_08023780(state: Any) -> int:
    """``0x08023780``: the computer moves the units of the mode whose turn it is until none is left; 1 when the battle is over."""
    from . import battle_orders

    mode = battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET]
    by_player = battle_records.cached_human_080401f4(state, mode)
    if fire_holds_a_unit_08023708(state, mode):  # rain
        for unit in _units_in_order(state, mode):
            if _may_act(state, unit, by_player) and battle_records.rested_0804dc50(state, unit, battle_orders.WEATHER):
                state.battle.current_selected_officer_id = unit
                battle_orders.change_weather_08055464(state, unit, 4)
                _picture_rests(state, unit)
                if battle_records.city_work(state)[0x0D] == 4:
                    break
    while True:
        for unit in _units_in_order(state, mode):
            if _may_act(state, unit, by_player) and unit_acts_08023354(state, unit):
                return 1
        if gba_battle_current_mode_no_eligible_08040340(state, mode, 1):
            return 0


def _strategy_heading(state: Any, officer_id: int) -> None:
    """``0x0802335E..0x08023508``: the heading over a unit that acts by itself, a computer's or a delegated one."""
    commands._gba_keep_lines(state, (battle_text_0807f5b0(0x080D8F6C, commands._gba_visit_officer_name(state, officer_id)),))


def gba_battle_hcom_turn_order_loop_0804cd3c(state: Any) -> int:
    """``0x0804CD3C``: the rounds; 1 when the battle is over or the player loads another game, 0 after the last round without a winner."""
    battle = state.battle
    while battle_records.round_0200f450(state) <= GBA_BATTLE_OUTER_ROUND_LIMIT:
        if not state.runtime_flags_02013500 & 0x20:
            gba_battle_everyturn_08034cf8(state)
            gba_battle_set_turn_table_0804cbd4(state)
            battle.current_mode_order_index = 0
        while (mode := battle.gba_work_0200f724_raw[battle.current_mode_order_index]) != 0xFF:
            if not state.runtime_flags_02013500 & 0x20:
                battle_records.battle_work(state)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET] = mode
                if mode not in (1, 4):
                    commands._gba_battle_put_0200f450(state, 0x1CE, bytes(2))
            battle.current_selected_officer_id = battle_records.NOBODY
            if mode_acts_0804c818(state):
                return 1
            gba_battle_taiki_kaifuku_0804c990(state)
            gba_battle_taiki_fire_0804cb40(state)
            if gba_battle_result_conversion_0804ae20(state):
                return 1
            battle.current_mode_order_index += 1
        gba_battle_everyturn2_round_tail_08034d8c(state)
        commands._gba_battle_put_0200f450(state, 0, (battle_records.round_0200f450(state) + 1).to_bytes(2, 'little'))
    commands._gba_keep_lines(state, battle_armies_080b62bc(state))  # 0x08034C1C
    return 0


def _battle_stage_root_reset_0805ceec(state: Any) -> None:
    """``0x0805CEEC -> 0x0805CE64(0) -> 0x0805CDDC``: all units leave the map and lose the marks of the field."""
    state.battle_action_gate_0200fd20 = 1
    for mode in range(6):
        for unit in battle_records.units_08040834(state, mode, True):
            battle_records.place_0805a7c4(state, unit, 0xFF, 0xFF)
            battle_records.mark(state, unit, 0x3858, False)  # 0x0805BDD0, C21C, C2CC, C37C, BE58, C08C
    state.battle_action_gate_0200fd20 = 0


# ---------------------------------------------------------------------------
# Public main loop
# ---------------------------------------------------------------------------


def _battle_scene_no_result_finalize_0804e354(state: Any) -> None:
    """``0x0804E354``: nobody has won; the battle waits for the next month."""
    from . import battle_ending

    city = battle_records.city_0200f457(state)
    commands._gba_battle_put_0200f450(state, GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET, bytes((0xFF,)))
    commands._gba_save_city_work_080414b0(state, city)
    if commands._gba_city_flag56_080aa514(state, city, 0x0200) == 0:
        commands._gba_set_city_flags56_080aa558(state, city, 0x0100)
    battle_ending.no_result_line_0804e304(state)
    commands._gba_rebuild_wars_08062abc(state)
    commands._gba_clear_city_flags_080ab080(state, city, 0x0021)
    commands._gba_clear_neighbor_flags_080ab0dc(state, city, 0x0020)


def _fought_out_0804d2c0(state: Any) -> None:
    """The three calls at ``0x0804D2C0`` and at ``0x0804D2D4``."""
    from . import battle_ending

    battle_ending.gate_broken_080506e4(state)
    battle_ending.loser_helpers_leave_0804ce8c(state)
    battle_ending.result_line_0804ceb4(state)


def _scene_words_0804d1b4(state: Any, first: int, second: int) -> None:
    """The words ``0x02010BD2`` and ``0x02010BD4``: 1 and 8 in a battle (``0x0804D17C``), 5 and 9 after it (``0x0804D1B4``)."""
    state.gba_scene_word_02010bd2, state.gba_scene_word_02010bd4 = first, second


def gba_battle_scene_outer_dispatch_0804d1d4(state: Any) -> None:
    """``0x0804D1D4`` after the opening ``0x0804AA38``: the rounds, those on the map of the castle when the defenders go back there, and the end.

    A player who loads another game (flag 4) leaves at once.
    """
    from . import battle_ending
    from .battle_opening import castle_0804a894

    _scene_words_0804d1b4(state, 1, 8)
    if not gba_battle_hcom_turn_order_loop_0804cd3c(state):
        _battle_scene_no_result_finalize_0804e354(state)
    elif state.runtime_flags_02013500 & 4:
        return
    else:
        work = battle_records.battle_work(state)
        back_to_the_castle = (
            battle_records.city_work(state)[GBA_BATTLE_CURRENT_CITY_WORK_MODE_OFFSET] != 0
            and work[GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET] == 1 and work[GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET] != 0
            and (commands._gba_battle_head_0803fe9c(state, 0) != battle_records.NOBODY
                 or commands.gba_city_selector_count_wrapper_080d058c(state, 0x10, battle_records.city_0200f457(state)) != 0))
        if not back_to_the_castle:
            _fought_out_0804d2c0(state)
        elif not battle_ending.fights_on_0804d124(state):
            battle_ending.city_given_up_08058bac(state, commands._gba_battle_head_0803fe9c(state, 0))
            battle_ending.loser_helpers_leave_0804ce8c(state)
            battle_ending.result_line_0804ceb4(state)
        else:
            castle_0804a894(state)
            if not gba_battle_hcom_turn_order_loop_0804cd3c(state):
                _battle_scene_no_result_finalize_0804e354(state)
            elif state.runtime_flags_02013500 & 4:
                return
            else:
                _fought_out_0804d2c0(state)
    _scene_words_0804d1b4(state, 5, 9)


__all__ = [
    name for name in globals()
    if name.startswith('GBA_BATTLE_SCENE_')
    or name.startswith('GbaBattleScene')
    or name.startswith('gba_battle_')
    or name.startswith('format_gba_battle_scene')
]
