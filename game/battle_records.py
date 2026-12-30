"""What the ROM reads and writes of the units and of the map of a battle.

Every function has the address of its ROM function in its name and takes the state and the registers of the call.  A unit is
the number of an officer; its record of 0x1C bytes is ``0x0805A68C(number)`` in runtime-B ``0x020159C8``, and the marks of a
unit stand in the record of its leader, ``+0x10``.  The block of the city is ``0x0200F3EC``, the block of the battle ``0x0200F450``.
"""
from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

from . import rom_tables
from .battle_route import gba_battle_project_neighbor, gba_battle_route_direction_order, gba_battle_route_relation_direction
from .battle_terrain import GBA_BATTLE_MAP_CELLS, gba_battle_hex_distance, gba_battle_low_code_at
from .rom_rng import rng
from .structures import EWRAM, GameState

FOOT, HORSE, CROSSBOW, STRONG_BOW, AUTO_BOW, RAM, CATAPULT = range(7)
NOBODY = 0xFFFF
# The marks +0x1A of a unit; the lowest three bits are its arms and 0x700 its mode.
ON_MAP, DELEGATED, CHIEF, SUPPLY, ENDED = 0x08, 0x10, 0x20, 0x40, 0x80
CONFUSED, CHAIN_HEAD, CHAINED = 0x800, 0x1000, 0x2000


@lru_cache(maxsize=1)
def _commands_module():
    """commands.py imports the battle modules, so it is looked up at the first call."""
    from ..game import commands
    return commands


def unit_place(officer: int, at: int) -> int:
    """Where ``0x0805A68C(officer) + at`` stands: ``0x020159AC + officer * 0x1C`` for every number.

    Numbers 1 to 400 are the unit records. 0 and ``0xFFFF`` lie in the runtime-A table, because the memory repeats every
    ``0x40000`` bytes; any other number lies somewhere behind the unit table.
    """
    place = 0x020159AC - EWRAM + officer * 0x1C + at
    return place if 1 <= officer <= 400 else GameState.known(EWRAM + place)


def half(state: GameState, officer: int, at: int) -> int:
    """A halfword of the record ``0x0805A68C(officer)``."""
    return state.halves[unit_place(officer, at) >> 1]


def byte(state: GameState, officer: int, at: int) -> int:
    return state.memory[unit_place(officer, at)]


# ---- the officer's own record ----
def cell_0805a780(state: GameState, officer: int) -> tuple[int, int]:
    """``0x0805A780``: ``(x, y)``, both 0xFF for a unit beside the map."""
    place = half(state, officer, 0x0A)
    return place & 0xFF, place >> 8


def kind_0805ba08(state: GameState, officer: int) -> int:
    return half(state, officer, 0x1A) & 7


def siege_0805bb6c(state: GameState, officer: int) -> bool:
    return kind_0805ba08(state, officer) in (RAM, CATAPULT)


def horsemen_0805ba64(state: GameState, officer: int) -> bool:
    return kind_0805ba08(state, officer) == HORSE


def side_0805bd18(state: GameState, officer: int) -> int:
    """``0x0803FF80(0x0805BC24(officer))``: 0 the side of the city, 1 the attackers and any record without a mode."""
    commands = _commands_module()
    return commands._gba_battle_side_0803ff80(commands._gba_unit_mode_0805bc24(state, officer))


def side_on_turn(state: GameState) -> int:
    """The side (``0x0803FF80``) of the mode ``0x0200F452`` whose turn it is."""
    return _commands_module()._gba_battle_side_0803ff80(battle_work(state)[2])


def commander_0805bea8(state: GameState, officer: int) -> bool:
    return half(state, officer, 0x1A) & CHIEF != 0


def supplies_0805c0dc(state: GameState, officer: int) -> bool:
    return half(state, officer, 0x1A) & SUPPLY != 0


def men_0805acf8(state: GameState, officer: int) -> int:
    return half(state, officer, 0x12)


def training_0805aee8(state: GameState, officer: int) -> int:
    """訓練, ``+0x14``."""
    return byte(state, officer, 0x14)


def morale_0805af48(state: GameState, officer: int) -> int:
    """士気, ``+0x15``."""
    return byte(state, officer, 0x15)


def stamina_0805b0b4(state: GameState, officer: int) -> int:
    return byte(state, officer, 0x17)


def human_0805c5dc(state: GameState, officer: int) -> bool:
    """The force of the officer is played by a human; nobody is not."""
    if officer == NOBODY:
        return False
    commands = _commands_module()
    owner = commands._gba_officer_owner_force_08006f48(state, officer)
    return owner != 0xFF and commands.gba_force_human_by_id_080615d0(state, owner) != 0


def commanded(state: GameState, officer: int) -> bool:
    """A player gives the orders: the force is his (``0x0805C5DC``) and the unit is not handed over (``0x0805BE20``)."""
    return human_0805c5dc(state, officer) and not delegated_0805be20(state, officer)


# ---- the record of the leader ----
def root_0805a6b8(state: GameState, officer: int) -> int:
    return half(state, officer, 0x10)


def marks(state: GameState, officer: int) -> int:
    """The marks ``+0x1A`` of the unit, which stand in the record of its leader."""
    return half(state, root_0805a6b8(state, officer), 0x1A)


def delegated_0805be20(state: GameState, officer: int) -> bool:
    return marks(state, officer) & DELEGATED != 0


def ended_0805c15c(state: GameState, officer: int) -> bool:
    return marks(state, officer) & ENDED != 0


def confused_0805c290(state: GameState, officer: int) -> bool:
    return marks(state, officer) & CONFUSED != 0


def chained_0805c3f0(state: GameState, officer: int) -> bool:
    return marks(state, officer) & CHAINED != 0


def readiness_0805b044(state: GameState, officer: int) -> int:
    return byte(state, root_0805a6b8(state, officer), 0x16)


def crew(state: GameState, leader: int) -> list[int]:
    """``0x08040BC0`` lists them: the leader and his officers along ``0x0805AB40``; a unit without a leader has none."""
    return [] if leader == NOBODY else [leader, *_commands_module()._gba_members(state, leader)]


def crew_of(state: GameState, officer: int) -> list[int]:
    """All officers of the unit in which the officer serves, the leader ``0x0805A6B8`` first."""
    return crew(state, root_0805a6b8(state, officer))


# ---- the map ----
def city_work(state: GameState) -> memoryview:
    """The block ``0x0200F3EC`` in its place, 0x64 bytes."""
    return state.view[0x0200F3EC - EWRAM:0x0200F450 - EWRAM]


def battle_work(state: GameState) -> memoryview:
    """The block ``0x0200F450`` in its place, 0x1F8 bytes."""
    return state.view[0x0200F450 - EWRAM:0x0200F648 - EWRAM]


def round_0200f450(state: GameState) -> int:
    """The number of the round, the first halfword of ``0x0200F450``."""
    return state.halves[0x0200F450 - EWRAM >> 1]


def gate_0803eea8(state: GameState) -> int:
    """What is left of the gate, ``0x0200F3EC+0x11``."""
    return city_work(state)[0x11]


def city_0200f457(state: GameState) -> int:
    """The number of the city that is fought over, ``0x0200F450+7``."""
    return battle_work(state)[7]


def castle_0803f000(state: GameState) -> bool:
    """The battle is fought in the castle, not in the field before it."""
    return city_work(state)[0x10] == 0


def lake_0803ef78(state: GameState) -> bool:
    """A field with the maps 0x13..0x15, where the units stand on ships."""
    work = city_work(state)
    return work[0x10] != 0 and 0x13 <= work[0x0C] <= 0x15


def pass_0803efbc(state: GameState) -> bool:
    """A field with the maps 0x16..0x1C, which a wall with a gate closes."""
    work = city_work(state)
    return work[0x10] != 0 and 0x16 <= work[0x0C] <= 0x1C


def mirrored_0803f050(state: GameState) -> bool:
    """The castle of the bit list ``0x081E3E9C``: its siege engines take the cell in direction 2, elsewhere 6."""
    work = city_work(state)
    return work[0x10] == 0 and rom_tables.u16(0x081E3E9C + 2 * (work[0x0C] >> 3)) & 0x80 >> (work[0x0C] & 7) != 0


def occupant_0803df98(state: GameState, x: int, y: int) -> int:
    """Who stands on the cell; 0xFFFF for nobody and beside the map."""
    if not (0 <= x < 20 and 0 <= y < 11):
        return NOBODY
    return state.halves[(0x0200F466 - EWRAM >> 1) + x + 20 * y]


def _fire_bit_0803e800(x: int, y: int) -> tuple[int, int]:
    """The byte of the memory and the bit of the cell in ``0x0200F3EC+0x46``.  It does not look whether the cell is on the map."""
    cell = x + 20 * y
    return 0x0200F432 - EWRAM + (cell >> 3), 0x80 >> (cell & 7)


def fire_0803e8ec(state: GameState, x: int, y: int) -> bool:
    """The fire bit of the cell.  For a cell beside the map it lies in the block of the battle or in the low codes behind it."""
    at, bit = _fire_bit_0803e800(x, y)
    return state.memory[at] & bit != 0


def forced_0200fd60(state: GameState) -> bool:
    """The word ``0x0200FD60`` lets every stratagem succeed; the ROM clears it at power on and never sets it."""
    return state.gba_half_0200fd60 != 0


def low_codes(state: GameState) -> memoryview:
    """The low codes of the cells, ``0x0200F648``, in their place."""
    return state.view[0x0200F648 - EWRAM:0x0200F724 - EWRAM]


def _map_byte(state: GameState, layer: int, x: int, y: int) -> int:
    """The byte ``x + 20 * y`` behind the beginning of a layer; for a cell beside the map the ROM reads it all the same."""
    at = layer + x + 20 * y
    return state.memory[at - EWRAM if x < 20 and y < 11 else state.known(at)]


def raw_code(state: GameState, x: int, y: int) -> int:
    """What the raw layer ``0x0200F960`` holds for the cell."""
    return _map_byte(state, 0x0200F960, x, y)


def cells(state: GameState, officer: int) -> list[tuple[int, int]]:
    """The cell of the unit; a siege engine has a second one next to it, unless the map ends there."""
    x, y = cell_0805a780(state, officer)
    if not siege_0805bb6c(state, officer):
        return [(x, y)]
    second = second_cell(state, x, y)[:2]
    return [(x, y), second] if second != (x, y) else [(x, y)]


def occupy_0803e078(state: GameState, officer: int, on: bool) -> None:
    """The number of the officer, or 0xFFFF, on his cells of the grid ``0x0200F450+0x16``; nothing for a unit beside the map."""
    x, y = cell_0805a780(state, officer)
    if x > 19 or y > 10:
        return
    for x, y in cells(state, officer):
        state.halves[(0x0200F466 - EWRAM >> 1) + x + 20 * y] = officer if on else NOBODY


# ---- where the unit stands ----
def ground_0803ec88(state: GameState, x: int, y: int) -> int:
    """The low code of the cell."""
    return _map_byte(state, 0x0200F648, x, y) & 0x0F


def ground_0805c470(state: GameState, officer: int) -> int:
    """``0x0803EC88`` of the unit's cell."""
    return ground_0803ec88(state, *cell_0805a780(state, officer))


def way_out_0803df44(state: GameState, x: int, y: int) -> bool:
    """``0x0803DF44``: a castle, and the raw layer holds 0x0B: where the garrison comes out."""
    return castle_0803f000(state) and raw_code(state, x, y) == 0x0B


def burning_0805c614(state: GameState, officer: int) -> bool:
    return fire_0803e8ec(state, *cell_0805a780(state, officer))


def opens_gates_0805c6d0(state: GameState, officer: int) -> bool:
    """In the castle, neither a siege engine nor horsemen."""
    return castle_0803f000(state) and kind_0805ba08(state, officer) not in (HORSE, RAM, CATAPULT)


def at_home_0805cb4c(state: GameState, officer: int) -> bool:
    """The city the officer belongs to is still his force's."""
    if officer == NOBODY:
        return False
    commands = _commands_module()
    city = commands._gba_officer_city_byte_08006dc8(state, officer)
    return commands.gba_city_owner_force_080a8960(state, city) == commands._gba_officer_owner_force_08006f48(state, officer)


def pace_0805b6f8(state: GameState, officer: int) -> int:
    """The readiness of a new turn: 12 on ships, 15 for horsemen, 6 for siege engines, else by the leader's morale and training."""
    leader = root_0805a6b8(state, officer)
    if lake_0803ef78(state):
        return 0x0C
    if horsemen_0805ba64(state, leader):
        return 0x0F
    if siege_0805bb6c(state, leader):
        return 6
    training, morale = training_0805aee8(state, leader), morale_0805af48(state, leader)
    pace = 6 if training <= 0x1E else 7 + (training - 0x1F) // 0x14
    return pace - 1 if morale <= 0x1E else pace + (morale - 0x1F) // 0x1E


# ---- what the orders write ----
def put(state: GameState, officer: int, at: int, value: int, size: int = 2) -> None:
    """The lowest ``size`` bytes of a number into the record ``0x0805A68C(officer)``."""
    place = unit_place(officer, at)
    state.view[place:place + size] = (value & (1 << 8 * size) - 1).to_bytes(size, 'little')


def mark(state: GameState, officer: int, bits: int, on: bool) -> None:
    """The marks ``+0x1A`` in the record of the leader (``0x0805A6B8``, then ``0x0805B95C`` / ``0x0805B99C``).

    ``0x0805BDD0`` 8 on the map, ``0x0805BE58`` 0x10 handed over, ``0x0805C08C`` 0x40 carries the supplies, ``0x0805C10C`` 0x80 has acted.
    """
    leader = root_0805a6b8(state, officer)
    marked = half(state, leader, 0x1A)
    put(state, leader, 0x1A, marked | bits if on else marked & ~bits)


def place_0805a7c4(state: GameState, officer: int, x: int, y: int) -> None:
    put(state, officer, 0x0A, x & 0xFF | (y & 0xFF) << 8)


def lose_men_0805ad9c(state: GameState, officer: int, men: int) -> int:
    """How many are left; without men the morale and the training are gone too."""
    left = max(0, men_0805acf8(state, officer) - men)
    put(state, officer, 0x12, left)
    if left == 0:
        put(state, officer, 0x14, 0)  # +0x14 and +0x15
    return left


def spend_0805c194(state: GameState, officer: int, points: int) -> int:
    """The readiness ``+0x16`` of the leader falls (``0x0805B070``) and the unit has acted, mark 0x80 (``0x0805C10C``)."""
    leader = root_0805a6b8(state, officer)
    left = max(0, readiness_0805b044(state, officer) - points)
    put(state, leader, 0x16, left, 1)
    mark(state, officer, ENDED, True)
    return left


def spend_all_0805c194(state: GameState, officer: int) -> int:
    """``0x0805C194(officer, 0x0805B044(officer))``, the usual call."""
    return spend_0805c194(state, officer, readiness_0805b044(state, officer))


def fire_arrows_0805b820(state: GameState, officer: int) -> int:
    """How often the unit can still shoot fire arrows, ``+0x18`` of the leader."""
    return byte(state, root_0805a6b8(state, officer), 0x18)


def fill_fire_arrows_0805cc94(state: GameState, officer: int) -> None:
    """Bowmen get one more arrow for every 15 points of training, 8 at most; other units have none.  The leader keeps them (``0x0805B7DC``)."""
    arrows = 0
    if kind_0805ba08(state, officer) in (CROSSBOW, STRONG_BOW, AUTO_BOW):
        training = training_0805aee8(state, officer)
        arrows = 8 if training == 100 else (training - 1) // 15 + 1 if training else 0
    put(state, root_0805a6b8(state, officer), 0x18, arrows, 1)


def use_fire_arrow_0805b84c(state: GameState, officer: int) -> None:
    put(state, root_0805a6b8(state, officer), 0x18, max(0, fire_arrows_0805b820(state, officer) - 1), 1)


# ---- the officer alone ----
def tire_08007f54(state: GameState, officer: int, amount: int) -> None:
    """The effort ``+0x07`` grows, up to 250."""
    commands = _commands_module()
    commands._gba_b_put(state, officer, 0x07, min(0xFA, commands._gba_b_byte(state, officer, 0x07) + (amount & 0xFF)))


def exhaust_0805b298(state: GameState, officer: int, amount: int) -> None:
    """The stamina ``+0x17`` falls."""
    put(state, officer, 0x17, max(0, byte(state, officer, 0x17) - (amount & 0xFF)), 1)


def cheer_0805afec(state: GameState, officer: int, amount: int) -> None:
    """The morale ``+0x15`` grows, up to 100, if he has men."""
    if men_0805acf8(state, officer):
        put(state, officer, 0x15, min(100, byte(state, officer, 0x15) + (amount & 0xFF)), 1)


def dishearten_0805afa8(state: GameState, officer: int, amount: int) -> None:
    put(state, officer, 0x15, max(0, byte(state, officer, 0x15) - (amount & 0xFF)), 1)


def put_city(state: GameState, at: int, data: bytes) -> None:
    """Bytes of the block ``0x0200F3EC``."""
    state.write(0x0200F3EC + at, data)


def burn_0803e968(state: GameState, x: int, y: int, on: bool) -> None:
    """The same bit is written, that of the cell (255, 255) at ``0x0200F6CF``."""
    at, bit = _fire_bit_0803e800(x, y)
    burning = state.memory[at]
    state.memory[at] = burning | bit if on else burning & ~bit


# ---- pits and suspected pits ----
def pairs_0803e1f4(state: GameState, x: int, y: int, action: int, on: int, suspected: int) -> int:
    """One list of five cells of the city block, the pits ``+0x32`` or the suspected cells ``+0x3C``.

    ``action`` 0 asks for the cell, 1 strikes it out (``on`` 0) or enters it, 2 counts the cells, 3 and 4 ask for any cell.
    """
    work, seen = city_work(state), 0
    for place in range(0x3C if suspected else 0x32, 0x46 if suspected else 0x3C, 2):
        if work[place] != 0xFF:
            seen += 1
            if action in (3, 4) or action == 0 and (work[place], work[place + 1]) == (x, y):
                return 1
            if action == 1 and not on and (work[place], work[place + 1]) == (x, y):
                work[place], work[place + 1] = 0xFF, 0xFF
                break
        elif action == 1 and on:
            work[place], work[place + 1] = x & 0xFF, y & 0xFF
            break
    return seen if action in (1, 2) else 0


def pit_0803e398(state: GameState, x: int, y: int) -> bool:
    """A pit ``0x0200F3EC+0x32``; none in a castle, on the lake maps or while bit 0x100 of ``+0x12`` says brushwood."""
    return (not castle_0803f000(state) and not lake_0803ef78(state) and city_work(state)[0x13] & 1 == 0
            and pairs_0803e1f4(state, x, y, 0, 0, 0) != 0)


def put_pit_0803e3fc(state: GameState, x: int, y: int, on: bool) -> None:
    pairs_0803e1f4(state, x, y, 1, on, 0)


def suspected_0803e728(state: GameState, x: int, y: int) -> bool:
    """A cell of the list ``0x0200F3EC+0x3C``, where side 1 suspects a pit."""
    return x != 0xFF and pairs_0803e1f4(state, x, y, 0, 0, 1) != 0


def suspect_0803e770(state: GameState, x: int, y: int, on: bool) -> None:
    pairs_0803e1f4(state, x, y, 1, on, 1)


# ---- the best of a unit; the loops begin with 0, which stays when nobody leads it ----
def best_wits_0805bf44(state: GameState, officer: int) -> int:
    """The highest intelligence ``0x08006BAC`` in the unit."""
    intelligence = _commands_module().gba_officer_effective_intelligence_08006bac
    return max((intelligence(state, member) for member in crew_of(state, officer)), default=0) & 0xFF


def hardest_0805b4a4(state: GameState, officer: int) -> int:
    """The highest value ``0x080084B0`` in the unit."""
    return max((_commands_module().gba_profile_table_value_080084b0(state, member) for member in crew_of(state, officer)), default=0)


def softest_0805bfe8(state: GameState, officer: int) -> int:
    """The highest value ``0x0800842C`` in the unit."""
    return max((_commands_module().gba_profile_table_value_0800842c(state, member) for member in crew_of(state, officer)), default=0)


def freshest_0805b180(state: GameState, officer: int) -> int:
    """The highest stamina ``+0x17`` in the unit."""
    return max((stamina_0805b0b4(state, member) for member in crew_of(state, officer)), default=0)


# ---- stamina ----
def fitness_08007e10(state: GameState, officer: int) -> int:
    """The most stamina an officer can have: every degree of a wound takes 5 from 100."""
    return max(0, 100 - 5 * _commands_module()._gba_wound_08007d5c(state, officer))


def rest_0805b23c(state: GameState, officer: int, amount: int) -> None:
    """The stamina ``+0x17`` grows, up to ``0x08007E10``."""
    put(state, officer, 0x17, min(fitness_08007e10(state, officer), stamina_0805b0b4(state, officer) + (amount & 0xFF)), 1)


# ---- marks with something more ----
def chief_0805bf08(state: GameState, officer: int, on: bool) -> None:
    """The mark 0x20 of a commander stands in his own record."""
    marked = half(state, officer, 0x1A)
    put(state, officer, 0x1A, marked | CHIEF if on else marked & ~CHIEF)


# ---- heights and brushwood ----
def height_0803eda0(state: GameState, x: int, y: int) -> int:
    """The height of the cell in the high layer ``0x0200F884``."""
    return _map_byte(state, 0x0200F884, x, y)


def look_0803f7f0(state: GameState, x: int, y: int, direction: int) -> tuple[int, int, int]:
    """The neighbour and its low code; beside the map the cell itself and 0."""
    low = low_codes(state)
    near = gba_battle_project_neighbor(low, x, y, direction, mode=1)
    return (*near, gba_battle_low_code_at(low, *near)) if near else (x, y, 0)


def step_0803f7b8(state: GameState, x: int, y: int, direction: int) -> tuple[int, int, int]:
    """The same, but the cells nobody enters, 0, 0x0C and 0x0D, count like the end of the map."""
    low = low_codes(state)
    near = gba_battle_project_neighbor(low, x, y, direction)
    return (*near, gba_battle_low_code_at(low, *near)) if near else (x, y, 0)


def engine_way(state: GameState) -> int:
    """The way from the cell of a siege engine to its second one: 2 where ``0x0803F050`` holds, else 6."""
    return 2 if mirrored_0803f050(state) else 6


def second_cell(state: GameState, x: int, y: int) -> tuple[int, int, int]:
    """The other cell of a siege engine that stands on the cell, as ``0x0803F7F0`` gives it."""
    return look_0803f7f0(state, x, y, engine_way(state))


def nearest_cell_0802cefc(state: GameState, x: int, y: int, wanted: Callable[[int, int], bool]) -> tuple[int, int]:
    """The wanted cell with the smallest distance ``0x0802CA2C``; of equals the later one wins by chance 50.  (0xFF, 0xFF) without one."""
    best, least = (0xFF, 0xFF), 0xFF
    for cell in GBA_BATTLE_MAP_CELLS:
        if wanted(*cell):
            distance = gba_battle_hex_distance(x, y, *cell)
            if distance < least or distance == least and rng.chance(0x32):
                best, least = cell, distance
    return best


def nearest_gate_0802d350(state: GameState, x: int, y: int) -> tuple[int, int]:
    """The nearest cell 0x0D."""
    low = low_codes(state)
    return nearest_cell_0802cefc(state, x, y, lambda to_x, to_y: gba_battle_low_code_at(low, to_x, to_y) == 0x0D)


def brushwood_cell_0803e4c4(state: GameState) -> tuple[int, int]:
    """Where the brushwood lies, the first pair of ``0x0200F3EC+0x32``; (0xFF, 0xFF) without the bit 0x100 of ``+0x12`` (``0x0803FE48``)."""
    work = city_work(state)
    return (work[0x32], work[0x33]) if work[0x13] & 1 else (0xFF, 0xFF)


def lay_brushwood_0803e5d0(state: GameState, x: int, y: int, on: bool) -> None:
    """The brushwood lies on this cell, or nowhere any more."""
    work = city_work(state)
    work[0x32], work[0x33] = (x & 0xFF, y & 0xFF) if on else (0xFF, 0xFF)
    work[0x13] = work[0x13] | 1 if on else work[0x13] & 0xFE


def brushwood_0803e518(state: GameState, x: int, y: int) -> bool:
    """The brushwood lies on this cell or beside it; never in a castle or on the lake maps."""
    if castle_0803f000(state) or lake_0803ef78(state) or city_work(state)[0x13] & 1 == 0:
        return False
    place = brushwood_cell_0803e4c4(state)
    return any(gba_battle_project_neighbor(low_codes(state), x, y, direction) == place for direction in range(7))


# ---- two units ----
def distance_0802cb60(state: GameState, one: int, two: int) -> int:
    """The smallest ``0x0802CA2C`` between the cells of the two; a unit beside the map counts as standing on (0xFF, 0xFF)."""
    return min(gba_battle_hex_distance(*a, *b) for a in cells(state, one) for b in cells(state, two))


def apart_0805c68c(state: GameState, one: int, two: int) -> bool:
    """The two stand on different sides."""
    return side_0805bd18(state, one) != side_0805bd18(state, two)


def direction_0803f8d0(state: GameState, officer: int, other: int) -> int:
    """``0x0803F828`` for the places of two units: 0 also when both stand beside the map."""
    return gba_battle_route_relation_direction(low_codes(state), *cell_0805a780(state, officer), *cell_0805a780(state, other))


def around_0804d368(state: GameState, x: int, y: int, side: int, steady: bool, listed: bool) -> list[int]:
    """The units of ``side`` on the six cells around.

    ``steady`` leaves out those with a morale up to 30.  With ``listed`` the caller hands in a list, and the directions
    are shuffled (``0x0802E0D4``, twenty ``rand(6)``); without one they go from 1 to 6.
    """
    found: list[int] = []
    for direction in gba_battle_route_direction_order(rng) if listed else (1, 2, 3, 4, 5, 6):
        near = gba_battle_project_neighbor(low_codes(state), x, y, direction)
        unit = occupant_0803df98(state, *near) if near else NOBODY
        if unit == NOBODY or (steady and byte(state, unit, 0x15) <= 0x1E) or unit in found:
            continue
        if side_0805bd18(state, unit) == side:
            found.append(unit)
    return found


def friends_0804d5a8(state: GameState, officer: int, listed: bool) -> list[int]:
    return around_0804d368(state, *cell_0805a780(state, officer), side_0805bd18(state, officer), False, listed)


def enemies_0804d658(state: GameState, officer: int, listed: bool) -> list[int]:
    return around_0804d368(state, *cell_0805a780(state, officer), side_0805bd18(state, officer) ^ 1, False, listed)


def steady_enemies_0804d724(state: GameState, officer: int, listed: bool) -> list[int]:
    return around_0804d368(state, *cell_0805a780(state, officer), side_0805bd18(state, officer) ^ 1, True, listed)


def enemies_beside_0804d6bc(state: GameState, x: int, y: int) -> list[int]:
    """The steady enemies of the mode ``0x0200F452`` whose turn it is, on the six cells around."""
    return around_0804d368(state, x, y, side_on_turn(state) ^ 1, True, False)


# ---- the rings of the modes ----
def units_08040834(state: GameState, mode: int, every: bool) -> list[int]:
    """The leaders on the ring of the mode who are on the map, or ``every`` one; the ROM returns how many and fills a list on demand."""
    commands = _commands_module()
    return [unit for unit in commands._gba_battle_ring(state, mode) if every or commands._gba_on_map_0805bd98(state, unit)]


def side_units_080408f4(state: GameState, side: int, every: bool) -> list[int]:
    """``0x08040834`` over the three rings of the side."""
    return [unit for mode in range(3 * side, 3 * side + 3) for unit in units_08040834(state, mode, every)]


def officers_08040ac0(state: GameState, mode: int, every: bool) -> list[int]:
    """The officers of the units of ``0x08040834``, unit by unit."""
    return [officer for unit in units_08040834(state, mode, every) for officer in crew(state, unit)]


def mode_down_0805dba4(state: GameState, mode: int, amount: int) -> None:
    """The morale of every unit of the mode on the map falls."""
    for unit in units_08040834(state, mode, False):
        dishearten_0805afa8(state, unit, amount)


def mode_up_0805dbd0(state: GameState, mode: int, amount: int) -> None:
    for unit in units_08040834(state, mode, False):
        cheer_0805afec(state, unit, amount)


def soldiers_0802df38(state: GameState, mode: int, every: bool) -> int:
    return sum(men_0805acf8(state, unit) for unit in units_08040834(state, mode, every))


def hundreds_0802dfd4(state: GameState, mode: int, every: bool) -> int:
    return soldiers_0802df38(state, mode, every) // 100 & 0xFFFF


def side_soldiers_0802e014(state: GameState, side: int, every: bool) -> int:
    return sum(soldiers_0802df38(state, mode, every) for mode in range(3 * side, 3 * side + 3))


def side_hundreds_0802e094(state: GameState, side: int, every: bool) -> int:
    return side_soldiers_0802e014(state, side, every) // 100 & 0xFFFF


def primary_08040110(state: GameState, side: int) -> int:
    """The first commander on the main ring of the side, 0 or 3, on the map or not; 0xFFFF without one."""
    commands = _commands_module()
    return commands._gba_first_active_unit(state, commands._gba_battle_head_0803fe9c(state, 3 if side else 0))


def cached_08040184(state: GameState, mode: int) -> int:
    """The commander of the mode at the start of the battle, ``0x0200F450+0x0A+2*mode``."""
    return state.halves[(0x0200F45A - EWRAM >> 1) + mode]


def cached_human_080401f4(state: GameState, mode: int) -> bool:
    return human_0805c5dc(state, cached_08040184(state, mode))


def cached_name_080406f0(state: GameState, mode: int) -> str:

    return _commands_module()._gba_visit_officer_name(state, cached_08040184(state, mode))


# ---- what a side has ----
def arms_08040404(state: GameState, mode: int, which: int) -> int:
    """The table ``0x081E3F94``: the hundreds of men with horses, crossbows, strong bows or automatic bows (0 to 3), or how many rams (4) or catapults (5)."""
    units = [unit for unit in units_08040834(state, mode, True) if kind_0805ba08(state, unit) == which + 1]
    return sum(men_0805acf8(state, unit) // 100 for unit in units) & 0xFFFF if which < 4 else len(units)


def skilled_081e47f8(state: GameState, officer: int, which: int) -> bool:
    """The functions of the table ``0x081E47F8``: a skill bit of runtime-A ``+0x0C``; for the weather (6) and the wind (7) an item will do too."""
    commands = _commands_module()
    if commands._gba_skills_080074f4(state, officer) >> (12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 16, 23, 24, 25, 26)[which] & 1:
        return True
    return which in (6, 7) and commands.gba_officer_item_effect_scan_0805ff2c(state, officer, 0x1C + which) != 0


def capable_0804d9ec(state: GameState, officer: int, which: int) -> list[int]:
    """Who in the unit has the skill; the word ``0x0200FD60`` lends it to all."""
    forced = forced_0200fd60(state)
    return [member for member in crew_of(state, officer) if forced or skilled_081e47f8(state, member, which)]


def rested_0804dc50(state: GameState, officer: int, which: int) -> list[int]:
    """Those of ``0x0804D9EC`` whose stamina is above 0x4F, or all by the word ``0x0200FD60``.  Its table ``0x081E4834`` has the rows 6, 7, 11 and 4."""
    forced = forced_0200fd60(state)
    return [member for member in capable_0804d9ec(state, officer, which) if forced or stamina_0805b0b4(state, member) > 0x4F]


def _give_up(state: GameState, side: int, at: int, amount: int) -> int:
    commands = _commands_module()
    left = max(0, commands._gba_battle_supply(state, side, at) - (amount & 0xFFFF))
    commands._gba_battle_supply_put_0803d800(state, side, at, left)
    return left


def pay_0803d900(state: GameState, side: int, amount: int) -> int:
    """The gold of the side shrinks; how much is left."""
    return _give_up(state, side, 0x2A, amount)


def eat_0803dab0(state: GameState, side: int, amount: int) -> int:
    """The food of the side shrinks; how much is left."""
    return _give_up(state, side, 0x2E, amount)


def _gain(state: GameState, side: int, at: int, field: int, amount: int) -> None:
    commands = _commands_module()
    total = commands.gba_u16_capped_add_to_ptr_08071148(commands._gba_battle_supply(state, side, at), amount, commands._gba_city_limit_080fa2bc(field))
    commands._gba_battle_supply_put_0803d800(state, side, at, total)


def gain_gold_0803d8a8(state: GameState, side: int, amount: int) -> None:
    """The gold of the side grows, up to the limit of a city."""
    _gain(state, side, 0x2A, 0x12, amount)


def gain_food_0803da58(state: GameState, side: int, amount: int) -> None:
    _gain(state, side, 0x2E, 0x14, amount)
