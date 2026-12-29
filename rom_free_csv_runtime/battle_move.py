"""The walks of a battle: what a unit can reach, where it steps, and the bridges it leaves and lets down.

``0x0802E7E4`` writes the grid ``0x0200F03C``.  A walk of a player, ``0x0803090C`` in ``battle_player``, goes
back along the grid (``0x0802F9A4``); the walk of the engine, ``0x08030218``, asks ``0x0802FC28`` for every step.  Both take
their steps with ``step_to``.  Every function takes the state and the registers of its ROM function; a unit is a number.
"""
from __future__ import annotations

from .battle_terrain import gba_battle_low_code_at, gba_battle_terrain_cost_for_code
from .battle_route import gba_battle_project_neighbor, gba_battle_route_direction_order, gba_battle_route_relation_direction
from . import battle_init, rom_tables
from .battle_records import (
    apart_0805c68c, burn_0803e968, castle_0803f000, cell_0805a780, enemies_0804d658, enemies_beside_0804d6bc, engine_way,
    fire_0803e8ec, gate_0803eea8, ground_0805c470, height_0803eda0, horsemen_0805ba64, lake_0803ef78, look_0803f7f0, low_codes,
    men_0805acf8, mirrored_0803f050, NOBODY, occupant_0803df98, occupy_0803e078, opens_gates_0805c6d0, pace_0805b6f8,
    pass_0803efbc, pit_0803e398, place_0805a7c4, readiness_0805b044, second_cell, side_0805bd18,
    siege_0805bb6c, spend_all_0805c194, step_0803f7b8, suspect_0803e770, suspected_0803e728, steady_enemies_0804d724,
)
from .rom_rng import rng
from .structures import EWRAM, GameState


NOWHERE = 0xFF
BRIDGE, RAISED = 0x0F, 0x0C


def step_cost_0802e2a4(state: GameState, x: int, y: int) -> int:
    """The readiness a step onto the cell takes, ``0x081E3648``; 0xFF on ground nobody enters."""
    return gba_battle_terrain_cost_for_code(gba_battle_low_code_at(low_codes(state), x, y))


# ---- the grid of a walk ------------------------------------------------------------------------------------------------
# The block 0x0200F03C has the grid, 220 halfwords, behind it these words of the unit 0x0200FA3C that walks, and the cells the way has reached.
WALK = 0x0200F03C
ENGINE, FROM_THE_AIM, GROUND, PACE, HORSEMEN, SIDE, ENEMY_AT_THE_AIM, SPENT, AIM_X, AIM_Y, REACHED = range(0x0200F1F6, 0x0200F20C, 2)
UNSEEN, NO_WAY, DEAREST, WAY_ENDS = 0xFFFE, 0xFFFF, 0xFFFD, 0xFFFA


def walk_word(state: GameState, address: int) -> int:
    return state.halves[address - EWRAM >> 1]


def put_walk_words(state: GameState, address: int, *values: int) -> None:
    """The halfwords from ``address`` on; what stood behind them stays."""
    for at, value in enumerate(values, address - EWRAM >> 1):
        state.halves[at] = value


def way_0200f03c(state: GameState) -> memoryview:
    """The halfwords from ``0x0200F03C`` on, in their place: the grid, the words with the cells reached, and the blocks behind them.

    The ROM looks at no place before it reads or writes there.
    """
    return state.halves[WALK - EWRAM >> 1:]


def engine_step_0802e19c(state: GameState, x: int, y: int, direction: int) -> tuple[int, int] | None:
    """The cell a siege engine comes to; its second cell must be able to go the same way."""
    first = step_0803f7b8(state, x, y, direction)
    return first[:2] if first[2] and step_0803f7b8(state, *second_cell(state, x, y)[:2], direction)[2] else None


def way_step_0802e250(state: GameState, x: int, y: int, direction: int) -> tuple[int, int] | None:
    """The cell beside this one as the unit walks, None where there is none."""
    if walk_word(state, ENGINE):
        return engine_step_0802e19c(state, x, y, direction)
    near = step_0803f7b8(state, x, y, direction)
    return near[:2] if near[2] else None


def way_ends_0802e2e4(state: GameState, x: int, y: int) -> bool:
    """Beside a steady enemy a walk goes no further, unless one of the own side stands on the cell."""
    if not enemies_beside_0804d6bc(state, x, y):
        return False
    unit = occupant_0803df98(state, x, y)
    return unit == NOBODY or side_0805bd18(state, unit) != walk_word(state, SIDE)


def past_a_friend_0802e35c(state: GameState, officer: int, unit: int) -> int:
    """What a unit of the own side adds to the price of its cell; 0xFFFF when nobody gets past it."""
    if unit == officer:
        return 0
    if walk_word(state, ENGINE):
        return NO_WAY
    if not walk_word(state, FROM_THE_AIM) or ground_0805c470(state, unit) != BRIDGE:
        return 1
    return men_0805acf8(state, unit) // 500 if walk_word(state, GROUND) in (BRIDGE, 0x0A) else NO_WAY


def price_0802e420(state: GameState, officer: int, x: int, y: int) -> int:
    """What it takes the unit to come to the cell, 0xFFFF when it cannot, 0xFFFA when it can but goes no further beside an enemy.

    From the aim every unit on the way makes it longer, an enemy by his soldiers; a walk of the unit itself goes past no enemy.
    """
    code, price = gba_battle_low_code_at(low_codes(state), x, y), step_cost_0802e2a4(state, x, y)
    if price == 0xFF or price > walk_word(state, PACE):
        return NO_WAY
    if code in (0x05, 0x0A, 0x0F) and (walk_word(state, HORSEMEN) or walk_word(state, ENGINE)) or fire_0803e8ec(state, x, y):
        return NO_WAY
    from_the_aim, unit = walk_word(state, FROM_THE_AIM), occupant_0803df98(state, x, y)
    friend = unit != NOBODY and side_0805bd18(state, unit) == walk_word(state, SIDE)
    if friend:
        more = past_a_friend_0802e35c(state, officer, unit)
        if more == NO_WAY:
            return NO_WAY
        price += more
    elif unit != NOBODY:
        if not from_the_aim:
            return NO_WAY
        price += men_0805acf8(state, unit) // 500
    if not enemies_beside_0804d6bc(state, x, y):
        return price
    if from_the_aim:
        beside_the_aim = friend and walk_word(state, ENEMY_AT_THE_AIM) and gba_battle_route_relation_direction(
            low_codes(state), walk_word(state, AIM_X), walk_word(state, AIM_Y), x, y) != 0xFF
        return price + (0x13 if beside_the_aim else 2)
    return WAY_ENDS if unit == NOBODY and price + walk_word(state, SPENT) <= readiness_0805b044(state, officer) else price


def second_price_0802e6d0(state: GameState, officer: int, x: int, y: int) -> int:
    """The price of the second cell of a siege engine on this one."""
    return price_0802e420(state, officer, *second_cell(state, x, y)[:2])


def whole_price_0802e730(state: GameState, officer: int, x: int, y: int) -> int:
    """The price of the cell; for a siege engine that comes from the aim, of both its cells."""
    if not walk_word(state, ENGINE):
        return price_0802e420(state, officer, x, y)
    second = second_price_0802e6d0(state, officer, x, y)
    first = NO_WAY if second == NO_WAY else price_0802e420(state, officer, x, y)
    return first if first == NO_WAY or not walk_word(state, FROM_THE_AIM) else min(first + second, DEAREST)


def build_route_0802e7e4(state: GameState, officer: int, x: int, y: int, mode: int, budget: int) -> int:
    """``0x0802E7E4(x, y, mode, budget)`` for the chosen unit ``0x0200FA3C``: the grid ``0x0200F03C`` and its words ``0x0200F1F6``.

    Mode 2 spreads from the unit as far as the budget goes.  Mode 1 spreads from an aim until it meets the unit, and answers 1 then.
    An aim beside the map, the cell of the record 0xFFFF, begins in another cell, in the words or in the blocks behind them; the cell
    (0xFF, 0xFF) begins at ``0x02011A12`` and has no cell around.
    """
    place, way = cell_0805a780(state, officer), way_0200f03c(state)
    put_walk_words(state, ENGINE, int(siege_0805bb6c(state, officer)), mode & 1)
    put_walk_words(state, ENEMY_AT_THE_AIM, 0)
    put_walk_words(state, WALK, *(UNSEEN,) * 220)
    if mode & 1:
        if walk_word(state, ENGINE):
            x, y, _code = look_0803f7f0(state, x, y, 5 if mirrored_0803f050(state) else 3)
        unit = occupant_0803df98(state, x, y)
        if unit != NOBODY and side_0805bd18(state, unit) != walk_word(state, SIDE):  # still the side of the unit that walked before
            put_walk_words(state, ENEMY_AT_THE_AIM, 1)
            put_walk_words(state, AIM_X, x, y)
        if (x, y) == place:
            return 1
    put_walk_words(
        state, GROUND, ground_0805c470(state, officer), pace_0805b6f8(state, officer), int(horsemen_0805ba64(state, officer)),
        side_0805bd18(state, officer))
    put_walk_words(state, REACHED, x + 20 * y)
    way[x + 20 * y] = 0  # 0x0802E98A
    return _spread(state, officer, place, budget, way)


def _spread(state: GameState, officer: int, place: tuple[int, int], budget: int, way: memoryview) -> int:
    """The loop of ``0x0802E7E4``: from the cheapest cell reached so far to those around it, until the budget is spent or the unit met."""
    look, end = REACHED - WALK >> 1, (REACHED - WALK >> 1) + 1
    while look != end:
        y, x = divmod(way[look], 20)
        put_walk_words(state, SPENT, way[way[look]])
        look += 1
        if not walk_word(state, FROM_THE_AIM):
            if walk_word(state, SPENT) >= budget:
                return 1
            if way_ends_0802e2e4(state, x, y):
                continue
        for direction in range(1, 7):
            step = way_step_0802e250(state, x, y, direction)
            if step is None:
                continue
            if walk_word(state, FROM_THE_AIM) and step == place:
                return 1
            near = step[0] + 20 * step[1]
            if way[near] != UNSEEN:
                continue
            price = whole_price_0802e730(state, officer, *step)
            if price == NO_WAY:
                way[near] = NO_WAY
                continue
            way[near] = budget if price == WAY_ENDS else price + walk_word(state, SPENT) & 0xFFFF
            at = end  # the dearer cells move up
            way[at] = way[at - 1]
            while way[near] < way[way[at]]:
                at -= 1
                way[at] = way[at - 1]
            way[at] = near
            end += 1
    return 0


def walk_back_0802f9a4(state: GameState, officer: int, x: int, y: int) -> list[int]:
    """The steps ``0x0200F3C4`` from the target back to the unit; the last entry is walked first.

    Each cell shuffles the six directions. The start cell is taken at once; else the lowest score wins, the first one
    in the shuffled order, but a tie replaces a cell where side 1 suspects a trap (``0x0803E728``).
    """
    start, low, grid = cell_0805a780(state, officer), low_codes(state), way_0200f03c(state)
    target, at, steps = (x, y), (x, y), []
    state.write(0x0200F3C4, b'\xFF\x00' * 0x14)
    while at != start:
        best, best_direction, best_cell = 0xFFFF, NOWHERE, (NOWHERE, NOWHERE)
        for direction in gba_battle_route_direction_order(rng):
            cell = gba_battle_project_neighbor(low, *at, direction)
            if cell is None:
                continue
            if cell == start:
                best_direction, best_cell = direction, cell
                break
            score = grid[cell[0] + 20 * cell[1]]
            if score < best or (score == best and suspected_0803e728(state, *best_cell)):
                best, best_direction, best_cell = score, direction, cell
        if best_direction == NOWHERE or len(steps) == 0x14:
            raise ValueError(f'0x0802F9A4 finds no way back from {target}')
        steps.append((best_direction + 2) % 6 + 1)
        state.halves[(0x0200F3C2 - EWRAM >> 1) + len(steps)] = steps[-1]
        at = best_cell
    return steps


def next_step_0802fc28(state: GameState, officer: int, x: int, y: int) -> int:
    """The direction from the cell to the neighbour with the lowest score of the grid, 0xFF on the target and without one.

    The six directions are shuffled.  With equal scores the cheaper step wins, and a unit of the own side makes a step
    dearer by 1; with equal costs a free cell replaces one with a unit or one where a trap is suspected.
    """
    low, grid = low_codes(state), way_0200f03c(state)
    if grid[x + 20 * y] == 0:
        return NOWHERE
    best, lowest, least, holder, place = NOWHERE, 0xFFFF, 0xFFFF, NOBODY, (NOWHERE, NOWHERE)
    for direction in gba_battle_route_direction_order(rng):
        cell = gba_battle_project_neighbor(low, x, y, direction)
        if cell is None:
            continue
        score = grid[cell[0] + 20 * cell[1]]
        if score > lowest or score == 0xFFFF:
            continue
        unit = occupant_0803df98(state, *cell)
        cost = step_cost_0802e2a4(state, *cell)
        if unit not in (NOBODY, officer) and not apart_0805c68c(state, officer, unit):
            cost += 1
        if score == lowest and not cost < least and not (
                cost == least and unit == NOBODY and (holder != NOBODY or suspected_0803e728(state, *place))):
            continue
        best, lowest, least, holder, place = direction, score, cost, unit, cell
    return best


# ---- the wall of a pass ------------------------------------------------------------------------------------------------
def beside_the_wall_0804d92c(state: GameState, x: int, y: int) -> bool:
    return any(look_0803f7f0(state, x, y, direction)[2] == 0x0D for direction in range(1, 7))


def wall_step_allowed_0802ffd0(state: GameState, officer: int, x: int, y: int) -> bool:
    """``0x0802FFD0(x, y)``: a free cell that does not burn, on the other side of the wall that both cells touch.

    From the wall (high layer 5) down to the field (1) always; up again only with the gate at 0 or for side 0.
    """
    at_x, at_y = cell_0805a780(state, officer)
    if fire_0803e8ec(state, x, y) or occupant_0803df98(state, x, y) != NOBODY or not pass_0803efbc(state) or at_x == 0xFF:
        return False
    if not beside_the_wall_0804d92c(state, x, y) or not beside_the_wall_0804d92c(state, at_x, at_y):
        return False
    here, there = height_0803eda0(state, at_x, at_y), height_0803eda0(state, x, y)
    return (here, there) == (5, 1) or (here, there) == (1, 5) and (gate_0803eea8(state) == 0 or side_0805bd18(state, officer) == 0)


def wall_step_08030194(state: GameState, officer: int, x: int, y: int) -> bool:
    """``0x08030194`` behind ``0x0802FFD0``: the unit crosses the wall and has acted."""
    if not wall_step_allowed_0802ffd0(state, officer, x, y):
        return False
    occupy_0803e078(state, officer, False)
    place_0805a7c4(state, officer, x, y)
    occupy_0803e078(state, officer, True)
    spend_all_0805c194(state, officer)
    return True


def reachable_080300e0(state: GameState, officer: int, x: int, y: int) -> bool:
    """``0x080300E0(x, y)``: the wall is crossed there, or the grid ``0x0200F03C`` names no more than the readiness."""
    if (x, y) == cell_0805a780(state, officer):
        return False
    return wall_step_allowed_0802ffd0(state, officer, x, y) or (
        way_0200f03c(state)[x + 20 * y] <= readiness_0805b044(state, officer))


# ---- one step ----------------------------------------------------------------------------------------------------------
def show_landing_08035fcc(state: GameState, officer: int) -> None:
    """``0x08035FCC``: the unit stands on its cells while ``0x08035E50`` draws them; who stood there before stands there again.

    The second cell of a siege engine is read while the engine holds it, so the engine itself comes back.
    """
    x, y = cell_0805a780(state, officer)
    first, second = occupant_0803df98(state, x, y), NOBODY
    occupy_0803e078(state, officer, True)
    if siege_0805bb6c(state, officer):
        second = occupant_0803df98(state, *second_cell(state, x, y)[:2])
    battle_init.draw_cell_08035e50(state, x, y)
    occupy_0803e078(state, officer, False)
    for unit in (first, second):
        if unit != NOBODY:
            occupy_0803e078(state, unit, True)


def step_to(state: GameState, officer: int, x: int, y: int, *, scrolls: bool) -> None:
    """The step both walks take, ``0x08030AF0..0x08030CEE`` and ``0x080304EE..0x080306FC``.

    A fire on the ships of the lake maps goes along.  The bridge behind the unit goes up, and side 1 finds the trap it
    suspected on the cell.  The walk of the engine lets the map follow (``0x080BF204``).
    """
    at = cell_0805a780(state, officer)
    if fire_0803e8ec(state, *at) and lake_0803ef78(state):
        burn_0803e968(state, *at, False)
        burn_0803e968(state, x, y, True)
    if occupant_0803df98(state, *at) == officer:
        occupy_0803e078(state, officer, False)
    place_0805a7c4(state, officer, x, y)
    if scrolls:
        battle_init.close_helper_080bf204(state)
    show_landing_08035fcc(state, officer)
    leave_bridge_0802f318(state, *at, x, y)
    if suspected_0803e728(state, x, y) and side_0805bd18(state, officer) == 1:
        suspect_0803e770(state, x, y, False)


def trapped_0802f754(state: GameState, x: int, y: int, officer: int) -> bool:
    """``0x0802F754``: a unit of side 1 on a pit falls into it (``0x0802F690``)."""
    from .battle_contact import fall_into_pit_0802f690

    if not pit_0803e398(state, x, y) or side_0805bd18(state, officer) != 1:
        return False
    fall_into_pit_0802f690(state, officer, x, y)
    return True


def _way_on(state: GameState, officer: int, x: int, y: int, left: int) -> bool:
    """``0x080303B6..0x08030456``: behind a cell of the own side there is a free one, and the readiness takes the unit there."""
    direction = next_step_0802fc28(state, officer, x, y)
    if direction == NOWHERE:
        return False
    near = gba_battle_project_neighbor(low_codes(state), x, y, direction)
    if near is None or occupant_0803df98(state, *near) != NOBODY:
        return False
    return step_cost_0802e2a4(state, x, y) + step_cost_0802e2a4(state, *near) + 1 <= left


def walk_08030218(state: GameState, officer: int) -> int:
    """``0x08030218``: the unit follows the grid of ``0x0802E7E4`` until somebody or its readiness stops it; 0 without a step."""
    from .battle_contact import local_attack_0802f7b4

    siege = siege_0805bb6c(state, officer)
    left = readiness_0805b044(state, officer)
    while left:
        low, at = low_codes(state), cell_0805a780(state, officer)
        direction = next_step_0802fc28(state, officer, *at)
        if direction == NOWHERE:
            break
        near = gba_battle_project_neighbor(low, *at, direction)
        if near is None or siege and step_0803f7b8(state, *near, engine_way(state))[2] == 0:
            break
        x, y = near
        cost, unit = step_cost_0802e2a4(state, x, y), occupant_0803df98(state, x, y)
        if unit != NOBODY:
            if apart_0805c68c(state, officer, unit):
                break
            if unit != officer:
                if not _way_on(state, officer, x, y, left):
                    break
                cost += 1
        if siege and occupant_0803df98(state, *second_cell(state, x, y)[:2]) != NOBODY or left < cost:
            break
        left -= cost
        step_to(state, officer, x, y, scrolls=True)
        if trapped_0802f754(state, x, y, officer):
            spend_all_0805c194(state, officer)
            break
        if steady_enemies_0804d724(state, officer, True) and occupant_0803df98(state, x, y) == NOBODY:
            if left and not siege:
                local_attack_0802f7b4(state, officer, enemies_0804d658(state, officer, True))
            spend_all_0805c194(state, officer)
            break
    occupy_0803e078(state, officer, True)
    lower_bridges_08040f20(state, True)
    ready = readiness_0805b044(state, officer)
    if ready and left == ready:
        return 0
    if ready and not siege:
        around = enemies_0804d658(state, officer, True)
        if around:
            local_attack_0802f7b4(state, officer, around)
    end_walk(state, officer)
    return 1


def end_walk(state: GameState, officer: int) -> None:
    """The end of both walks: the unit has acted (``0x0805C194``) and lets the bridge before it down (``0x0802EE18``)."""
    spend_all_0805c194(state, officer)
    if stands_before_bridge_0802ee18(state, officer):
        x, y = cell_0805a780(state, officer)
        lower_bridge_0802ee9c(state, x, y - 1)


# ---- the bridges of a castle: low code 0x0F is down, 0x0C up ----------------------------------------------------------------
def _ground_0803ed4c(state: GameState, x: int, y: int, code: int) -> None:
    low_codes(state)[x + 20 * y] = code


def bridge_free_0802f06c(state: GameState, x: int, y: int) -> bool:
    """(x, y) is 0x0F, the row of such cells through it is empty, and nobody who opens gates waits at its lower end."""
    if gba_battle_low_code_at(low_codes(state), x, y) != BRIDGE:
        return False
    at_x, at_y, ground = x, y, BRIDGE
    while ground == BRIDGE:
        if occupant_0803df98(state, at_x, at_y) != NOBODY:
            return False
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 1)
    at_x, at_y, ground = look_0803f7f0(state, x, y, 4)
    while ground == BRIDGE:
        if occupant_0803df98(state, at_x, at_y) != NOBODY:
            return False
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 4)
    unit = occupant_0803df98(state, at_x, at_y)
    return unit == NOBODY or not opens_gates_0805c6d0(state, unit) or cell_0805a780(state, unit) != (at_x, at_y)


def raise_bridge_0802f1a4(state: GameState, x: int, y: int) -> None:
    """``0x0802F1A4``: the row of cells 0x0F through (x, y) becomes 0x0C; the picture of its end is redrawn, unless the battle was only worked out."""
    shown = state.battle is not None
    if shown:
        battle_init.hold_map_080bdebc(state)
    at_x, at_y, ground = x, y, BRIDGE
    while ground == BRIDGE:
        _ground_0803ed4c(state, at_x, at_y, RAISED)
        if shown:
            battle_init.draw_cell_08035e50(state, at_x, at_y)
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 1)
    at_x, at_y, ground = look_0803f7f0(state, x, y, 4)
    while ground == BRIDGE:
        _ground_0803ed4c(state, at_x, at_y, RAISED)
        if shown:
            battle_init.draw_cell_08035e50(state, at_x, at_y)
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 4)
    if not shown:
        return
    if ground:
        tiles = battle_init.tile_map_02039bc0(state)
        at = battle_init.tile_08034ddc(0, *battle_init.screen_cell_08036444(at_x, at_y)) + 2 * mirrored_0803f050(state)
        tiles[at:at + 2] = bytes(2)
        battle_init.draw_cell_08035e50(state, at_x, at_y)
    battle_init.free_map_080bded0(state)
    battle_init.move_map_080be790(state, x * 2, y * 2)


def _bridge_left_0802ef64(state: GameState, x: int, y: int, to_x: int, to_y: int) -> tuple[int, int] | None:
    """The bridge a step leaves: its cell under the unit, or the one above a unit at its foot."""
    low = low_codes(state)
    to_bridge = gba_battle_low_code_at(low, to_x, to_y) == BRIDGE
    if gba_battle_low_code_at(low, x, y) == BRIDGE:
        stays = x == to_x and (to_bridge or y + 1 == to_y)
        return None if stays else (x, y)
    if y == 0 or gba_battle_low_code_at(low, x, y - 1) != BRIDGE or to_bridge and x == to_x and to_y + 1 == y:
        return None
    return x, y - 1


def leave_bridge_0802f318(state: GameState, x: int, y: int, to_x: int, to_y: int) -> None:
    """``0x0802F318`` behind ``0x0802EF64``: a bridge a step has left goes up when nobody needs it."""
    bridge = _bridge_left_0802ef64(state, x, y, to_x, to_y)
    if bridge is not None and bridge_free_0802f06c(state, *bridge):
        raise_bridge_0802f1a4(state, *bridge)


def stands_before_bridge_0802ee18(state: GameState, officer: int) -> bool:
    """A unit on foot in a castle whose upper neighbour is a raised bridge."""
    return opens_gates_0805c6d0(state, officer) and look_0803f7f0(state, *cell_0805a780(state, officer), 1)[2] == RAISED


def lower_bridge_0802ee9c(state: GameState, x: int, y: int) -> None:
    """``0x0802EE9C``: the cells 0x0C from (x, y) upwards become 0x0F."""
    battle_init.hold_map_080bdebc(state)
    at_x, at_y, ground = x, y, RAISED
    while ground == RAISED:
        _ground_0803ed4c(state, at_x, at_y, BRIDGE)
        battle_init.draw_cell_08035e50(state, at_x, at_y)
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 1)
    at_x, at_y, ground = look_0803f7f0(state, x, y, 4)
    if ground:
        battle_init.draw_cell_08035e50(state, at_x, at_y)
    battle_init.free_map_080bded0(state)
    battle_init.move_map_080be790(state, x * 2, y * 2)


def _lower_row_08040e20(state: GameState, x: int, y: int, shown: bool) -> None:
    """``0x08040E20``: the whole row of cells 0x0C through (x, y) becomes 0x0F; ``shown`` draws it and the cell below."""
    at_x, at_y, ground = x, y, RAISED
    while ground == RAISED:
        _ground_0803ed4c(state, at_x, at_y, BRIDGE)
        if shown:
            battle_init.draw_cell_08035e50(state, at_x, at_y)
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 1)
    at_x, at_y, ground = look_0803f7f0(state, x, y, 4)
    while ground == RAISED:
        _ground_0803ed4c(state, at_x, at_y, BRIDGE)
        if shown:
            battle_init.draw_cell_08035e50(state, at_x, at_y)
        at_x, at_y, ground = look_0803f7f0(state, at_x, at_y, 4)
    if shown and look_0803f7f0(state, at_x, at_y, 0)[2]:
        battle_init.draw_cell_08035e50(state, at_x, at_y)


def lower_bridges_08040f20(state: GameState, shown: bool) -> None:
    """``0x08040F20``: in a castle every bridge a unit stands on or stands before (``0x0802EE18``) is down."""
    if not castle_0803f000(state):
        return
    for y in range(11):
        for x in range(20):
            unit = occupant_0803df98(state, x, y)
            if unit == NOBODY or rom_tables.u16(0x081E3780 + 2 * (x + 20 * y)) != 0:
                continue
            if gba_battle_low_code_at(low_codes(state), x, y) == RAISED:
                _lower_row_08040e20(state, x, y, shown)
            elif stands_before_bridge_0802ee18(state, unit):
                _lower_row_08040e20(state, x, y - 1, shown)
