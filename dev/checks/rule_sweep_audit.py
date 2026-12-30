"""Single rules beside the ROM, each on many countries and battlefields whose numbers are drawn by lot.

``world(number)`` makes a country: a new game of one of the six scenarios, moves that captives, wanderers, offices and
tasks need, and then numbers drawn by the word ``number`` into the records of cities, officers and forces.  Half of the
numbers are the round ones at which the rules of the game change their answer, and their neighbours.  From ``FIELDS`` on the
number makes a battlefield in the same way: the units of a war stand on drawn cells with drawn men, arms, morale and marks.
From ``HELPED`` on reinforcements and allies stand among them, from ``SIEGED`` on also 衝車 and 発石車, from ``LANDS`` on they
stand on any map of the ROM.  The last countries (``MARKED``) and battlefields (``MARKED_FIELDS``) also draw the marks of the records,
and from ``STRANGERS`` on the officers in the field have drawn skills and profiles.

``rule_sweep.csv`` holds what the ROM did: its own function ran in an emulated ARM7 (Unicorn) on the memory of the same country
with the same registers.  A row names the rule (module and function; the function's name holds its address in the ROM; behind ``/``
the part of the answer that is the number of the ROM: a key, a place, ``len``, ``first``, ``some`` whether there is an answer, ``any`` whether
something stands in it), the country, the
random word, the registers (``c`` city, ``o`` officer, ``f`` force, ``n`` a number; ``C`` the rule is handed the city itself; ``p`` the
chosen officer, whom the ROM reads at ``0x0200FA3C``; ``@place=bytes`` is no register but writes into the country before
the call, where a rule has to stand exactly on its limit; the place is written as in the changes: ``c12.56``), the number the ROM returns (empty: no caller reads one), how many
draws with which bounds (CRC-32), and the memory it changed: the bytes by address, or their number and CRC-32 where they are
many.  The questions of the player are answered by lot (``answers``) and stand among the draws.  Many functions of the ROM read
the acting force, its ruler and the city at work from memory, where the rule is handed them: there ``@1069C=``, ``@1069E=`` and
``@101B8=`` put the same force, ruler and city into the memory.  The block ``0x0200EA94`` of a talk between two rulers is empty in
every country; ``@EA94=`` fills it, and what a rule leaves in it is not compared.
No ROM code runs here: neither the cartridge file nor Unicorn is needed.

``python rule_sweep_audit.py [WORD ...]`` runs the rules whose names contain one of the words, all without words.
"""
from __future__ import annotations

import contextlib
import csv
import importlib
import inspect
import linecache
import pickle
import re
import sys
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, NamedTuple

import game_data_ready  # the folder of the game on the path, and its data there
import battle_rom_cases_audit as battles
import console_memory
import life_cases_audit as life
import audit_result
import run_game
from rotk_game.data import battle_init, battle_loop, battle_opening, battle_orders, battle_records, cartridge_save, csv_game_data, scenario_data
from rotk_game.data.rom_rng import rng
from rotk_game.game import commands

ROWS = Path(__file__).resolve().parent / "rule_sweep.csv"
NONE = 0xFFFF
YES_NO = {0x080B00D8, 0x080B0138}
# The opening of a battle draws its camps, pits and starts on the map of the ways 0x0200F03C.  The rows of these rules do not tell what the ROM left
# in the cells; ROM_RESTS of battle_rom_cases_audit.py does it for the same functions.
OWN_MAP = {"battle_opening:castle_0804a894", "battle_opening:deploy_side_0804822c",
           "battle_opening:dig_by_rule_080485b0", "battle_opening:enter_0804aa38", "battle_opening:pits_08048898",
           "battle_opening:late_units_08049100", "battle_loop:unit_acts_08023354"}
CONFUSED, CHIEF, SUPPLY, DELEGATED, ENDED = 0x0800, 0x20, 0x40, 0x10, 0x80  # marks at +0x1A of a unit
KEYS = {"_consume_presenter_timing_rand", "_gba_key_poll_0807f5f0", "_gba_key_ticks_0807f726", "_gba_key_press_0807f7a0"}
SEED, REALM = 0x020111BC, 0x02013500
FIELDS = 1000  # the first number of a battlefield
HELPED = 2000  # the first number of a battlefield with units of all six rings
SIEGED = 3000  # the first number of a battlefield with siege engines
OWN = 4000  # the first number of a battlefield whose officers have their own profiles; odd: units of all rings, the second bit: engines
LANDS = 5000  # the same on any map of the ROM: the castles of the 43 cities, the 45 fields; the battlefields before stand on one castle and one field
LAST = 6000  # the same, and one unit is led by officer 400, the last number
_LAST_OFFICER = 400
MARKED = 900  # the first number of a country, and
MARKED_FIELDS = 7000  # the first number of a battlefield (one like those from LAST on), whose records have drawn marks: every bit of ``MARKS`` may be 1
STRANGERS = 8000  # the same, and every officer in the field has the skills and the profile of a drawn one; before, the same eight stand on every field
HIGH = 9000  # the first number of a country once more, its officers n and n + 200 having changed numbers: before, nobody above 216 has a city or a ruler
TALK = 0x0200EA94
RECORDS = {"c": (0x02018588, 0x5C, 0, 43), "f": (0x020194FC, 0x38, 0, 25), "a": (0x02013A88, 0x14, 1, 400), "b": (0x020159C8, 0x1C, 1, 400)}
# work memory outside the saved sections: address, size
WORK: tuple[tuple[int, int], ...] = (
    (SEED, 4), (0x020101B8, 1), (0x0201069C, 1), (0x0201069E, 2), (0x020106A0, 1), (0x020106A4, 4), (0x0200E26C, 1),
    *((address, 2) for address in range(0x0200E26E, 0x0200E278, 2)),
    (0x0200E278, 0x60), (0x0200E2D8, 0x5B6), (0x0200E890, 0x204), (0x0200EAD4, 4), (0x0200EB7C, 4), (0x0200F200, 2), (0x0200F72C, 0x158), (0x0200FE8C, 0x190),
    (0x02010A10, 0x191), (0x02010BD8, 0x1B9), (0x0201BB20, 0x1B0), (0x0201BCD0, 0xD8), (0x0201C44C, 0x2B0), (0x020221FA, 2), (0x0202261C, 8),
)
# work memory of a battle: the heights, the marks of the cells, the unit whose turn it is, the ways 0x0802E7E4 (the numbers of the cells, and the
# work 0x0200F1F6..0x0200F209 with the side 0x0200F200)
IN_BATTLE: tuple[tuple[int, int], ...] = ((0x0200F884, 0xDC), (0x0200F960, 0xDC), (0x0200FA3C, 2), (0x0200F03C, 0x1B8), (0x0200F1F6, 0x14))


# commands that end at once in the countries of their rows (no city to go to, nobody idle, nothing to pay with): the ROM draws, asks and
# changes nothing, and nobody reads the number it returns; the function here has to do nothing as well
NOTHING = {"commands:" + name for name in (
    "_gba_city_policy_invest_08077c38", "_gba_city_policy_officer_08077d5c", "_gba_conscript_command_08094618", "_gba_diplomacy_empty_0809df28",
    "_gba_manufacture_command_08094e50", "_gba_move_command_0809280c", "_gba_move_open_0809280c", "_gba_personnel_dispatch_08099ed8",
    "_gba_recruit_command_08098fc0", "_gba_recruit_empty_08098f94", "_gba_recruit_open_08098fc0", "_gba_search_month_result_0801d70c",
    "_gba_train_command_08094968", "_gba_transport_command_08092d8c", "_gba_transport_open_08092d8c",
)} | {"battle_init:move_map_080be790"}


class Dice:
    """The generator of the ROM on a word of its own."""

    def __init__(self, word: int) -> None:
        self.word = word * 0x9E3779B1 + 0x1234567 & 0xFFFFFFFF

    def below(self, count: int) -> int:
        self.word = self.word * 0x41C64E6D + 0x3039 & 0xFFFFFFFF
        return (self.word >> 16 & 0x7FFF) * count >> 15

    def of(self, rows: Any) -> Any:
        return rows[self.below(len(rows))]

    def number(self, high: int, low: int = 0) -> int:
        """low..high: a round number or its neighbour, or any."""
        kind = self.below(4)
        if kind == 3:
            return low + (self.below(0x8000) * 0x8000 + self.below(0x8000)) % (high - low + 1)
        value = self.of([one for one in ROUND if low <= one <= high])
        return max(low, min(high, value + (self.of((-1, 1)) if kind == 2 else 0)))


ROUND = (0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 35, 40, 45, 50, 60, 64, 65, 70, 75, 80, 85, 90, 95, 99, 100, 120, 150, 200, 250, 300, 400, 500, 600, 700, 800, 900,
         1000, 1200, 1500, 2000, 2500, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 9999, 10000, 12000, 15000, 20000, 25000, 30000)
# offset, bytes, lowest and highest number that a record can hold
CITY = ((0x10, 2, 1, 30000), (0x12, 2, 0, 30000), (0x14, 2, 0, 30000), (0x16, 2, 0, 10000), (0x19, 1, 0, 100), (0x1A, 1, 0, 100), (0x1B, 1, 0, 100), (0x1C, 1, 0, 100),
        (0x1E, 1, 0, 100), (0x1F, 1, 0, 100), (0x20, 1, 0, 100), (0x22, 2, 0, 10000), (0x24, 2, 0, 10000), (0x26, 2, 0, 10000), (0x28, 2, 0, 10000),
        (0x2A, 1, 0, 100), (0x2B, 1, 0, 100), (0x2C, 1, 1, 100), (0x2D, 1, 1, 100), (0x2E, 1, 1, 100), (0x2F, 1, 1, 100), (0x30, 1, 1, 100),
        (0x32, 2, 0, 2000), (0x34, 2, 0, 2000), (0x36, 2, 0, 2000), (0x38, 2, 0, 2000), (0x4C, 2, 0, 10000), (0x4E, 2, 0, 10000), (0x50, 2, 0, 1000), (0x52, 2, 0, 1000),
        (0x54, 2, 0, 1000))
OFFICER = (("a", 0x08, 1, 0, 100),)
FORCE = tuple((0x0E + other, 1, 0, 100) for other in range(21)) + ((0x2C, 2, 0, 30000), (0x2E, 2, 0, 30000), (0x30, 2, 0, 10000))
# the halfwords of the records whose bits are marks: record, place, the bits that are drawn (0x0300: a battle is kept in the city)
MARKS = (("c", 0x56, 0xFCFF), ("c", 0x58, 0xFFFF), ("f", 0x04, 0xFFFF), ("a", 0x10, 0xFF80), ("b", 0x08, 0xFFFF))


# ---- the memory -----------------------------------------------------------------------------------------------------
def held(state: Any) -> dict[int, bytes]:
    """The memory that is compared, by address."""
    places = [(address, size) for _offset, address, size in cartridge_save.SECTIONS] + list(WORK)
    if state.battle is not None:
        places = [place for place in places if place[0] != 0x0200F200] + list(IN_BATTLE)
    return {address: state.read(address, size) for address, size in places}


def compared(rule: str, memory: dict[int, bytes]) -> dict[int, bytes]:
    """The memory without the cells 0x0200F03C for the rules of ``OWN_MAP``."""
    return {address: block for address, block in memory.items() if address != 0x0200F03C} if rule in OWN_MAP else memory


def word_of(address: int) -> tuple[str, int]:
    """``c12.56`` city 12 +0x56, ``f3.2A`` force 3, ``a301.10`` and ``b301.10`` the records of officer 301, else the address; the bytes to the end of the record."""
    for letter, (start, size, first, count) in RECORDS.items():
        number, at = divmod(address - start, size)
        if 0 <= number < count:
            return f"{letter}{number + first}.{at:X}", size - at
    return f"{address - 0x02000000:X}", 1 << 20


def changes(before: dict[int, bytes], after: dict[int, bytes]) -> str:
    """What is different behind the rule; a long text is given as the number of bytes and CRC-32."""
    runs: list[tuple[int, bytearray]] = []
    for start in sorted(before):
        old, new = before[start], after[start]
        if start == SEED or old == new:
            continue
        for at in range(len(old)):
            if old[at] != new[at]:
                if runs and runs[-1][0] + len(runs[-1][1]) == start + at:
                    runs[-1][1].append(new[at])
                else:
                    runs.append((start + at, bytearray(new[at:at + 1])))
    words, crc = [], 0
    for address, data in runs:
        crc = zlib.crc32(address.to_bytes(4, "little") + data, crc)
        while data:
            word, size = word_of(address)
            words.append(f"{word}:{data[:size].hex()}")
            address, data = address + len(data[:size]), data[size:]
    text = " ".join(words)
    return text if len(text) <= 120 else f"{sum(len(data) for _address, data in runs)}#{crc:08X}"


# ---- the countries ---------------------------------------------------------------------------------------------------
_WORLDS: dict[int, bytes] = {}


def _step(state: Any, dice: Dice) -> None:
    """One of the moves of life_cases_audit, with drawn names that the game allows for it."""
    rulers = life.rulers(state)
    seated = [force for force in rulers if life.cities(state, force)]
    force = dice.of(seated)
    other = dice.of([one for one in rulers if one != force])
    city = dice.of(life.cities(state, force))
    foreign = dice.of([one for one in range(43) if life.owner(state, one) not in (NONE & 0xFF, force)])
    men = [man for man in life.chain(state, city) if man not in rulers.values()]
    many: list[tuple[Any, ...]] = [
        ("pact", force, other, 1 + dice.below(30), dice.below(2)),
        ("foe", force, other),
        ("joint", force, other, 1 + dice.below(6)),
        ("makes", city, dice.below(5), 1 + dice.below(300)),
        ("charge", city, dice.below(4)),
    ]
    if len(seated) > 6 and len(men) > 1:
        many.append(("roves", force))
    if men:
        man = dice.of(men)
        many += [
            ("office", man, 2 + dice.below(2)), ("leave", man), ("captive", man, foreign), ("mole", man, foreign), ("task", man, 4 + dice.below(2), 1 + dice.below(3)),
            ("task", man, 6 + dice.below(2), 1 + dice.below(3), dice.below(8)), ("bits", man, 1 + dice.below(7)), ("plots", man), ("promise", man, other),
            ("invests", city, dice.below(4), 100 * dice.below(20), *men[:1 + dice.below(2)]), ("item", dice.below(0x18), man),
        ]
    verb, *words = dice.of(many)
    life.STEPS[verb](state, *map(str, words))


def _marks(dice: Dice, name: str, block: bytearray, at: int) -> None:
    """One record gets its marks: half of the records keep what they have, in the others one bit of four is turned."""
    for own, place, bits in MARKS:
        if own == name and dice.below(2):
            turned = (dice.below(0x100) & dice.below(0x100) | (dice.below(0x100) & dice.below(0x100)) << 8) & bits
            block[at + place:at + place + 2] = (int.from_bytes(block[at + place:at + place + 2], "little") ^ turned).to_bytes(2, "little")


def _change_numbers(table: dict[str, bytearray], header: bytearray) -> None:
    """Officer ``n`` and officer ``n + 200`` change numbers: their records and every place that names one."""
    for name in "ab":
        half = 200 * RECORDS[name][1]
        table[name][:] = table[name][half:] + table[name][:half]
    places = [(table["a"], row * 0x14) for row in range(400)] + [(table["b"], row * 0x1C + at) for row in range(400) for at in (0x0C, 0x0E, 0x10)]
    places += [(table["f"], row * 0x38) for row in range(25)] + [(header, 0x0C + 4 * item) for item in range(32)]
    places += [(table["c"], row * 0x5C + at) for row in range(43) for at in (0x02, 0x04, 0x06, 0x08, 0x0C, 0x0E, *range(0x3A, 0x4A, 2))]
    for block, at in places:
        officer = int.from_bytes(block[at:at + 2], "little")
        if 0 < officer <= 400:
            block[at:at + 2] = ((officer + 199) % 400 + 1).to_bytes(2, "little")


def _world(number: int) -> Any:
    """Six scenarios, 史実 and 仮想, both levels, any month; every third country has a player, every second one stands in a computer's turn."""
    renumbered, number = number >= HIGH, number % HIGH
    dice = Dice(number)
    state = life.new_game(number % 6, (), number // 6 % 2, 1)
    life.STEPS["level"](state, str(2 * (number // 12 % 2)))
    life.STEPS["month"](state, str(190 + dice.below(60)), str(1 + dice.below(12)))
    if dice.below(3):
        life.STEPS["settled"](state)
    for _ in range(dice.below(12)):
        _step(state, dice)
    if number % 3 == 2:
        life.STEPS["player"](state, str(dice.of(list(life.rulers(state)))))
    memory = held(state)
    table = {name: bytearray(memory[start]) for name, (start, _size, _first, _count) in RECORDS.items()}

    def put(name: str, row: int, at: int, size: int, value: int) -> None:
        at += row * RECORDS[name][1]
        table[name][at:at + size] = value.to_bytes(size, "little")

    for city in range(43):
        for at, size, low, high in CITY:
            if dice.below(3):
                put("c", city, at, size, dice.number(high, low))
    for officer in range(400):
        for name, at, size, low, high in OFFICER:
            if table["a"][officer * 0x14 + 0x0A] < 21 and dice.below(2):
                put(name, officer, at, size, dice.number(high, low))
    for force in range(21):
        for at, size, low, high in FORCE:
            if dice.below(2):
                put("f", force, at, size, dice.number(high, low))
    if number >= MARKED:
        for name in "cfab":
            for row in range(RECORDS[name][3]):
                _marks(dice, name, table[name], row * RECORDS[name][1])
    if renumbered:
        header = bytearray(memory[0x0201345C])
        _change_numbers(table, header)
        memory[0x0201345C] = bytes(header)
    work = bytearray(cartridge_save.MAIN_BUFFER_SIZE)
    for offset, address, size in cartridge_save.SECTIONS:
        name = next((name for name, row in RECORDS.items() if row[0] == address), None)
        work[offset:offset + size] = memory[address] if name is None else table[name]
    state.gba_save_work_02000850_raw = bytes(work)
    cartridge_save.restore_080755cc(state)  # the country is read as a saved game is
    city = dice.of([city.id for city in state.cities if 0 <= city.force_id < 21])
    force = state.get_city(city).force_id
    state.gba_strategic_com_current_force_byte_0201069c, state.gba_global_0201069e = force, life.ruler(state, force)
    if number % 2:
        commands._gba_store_current_city_020101b8(state, 0xFF)
        commands._gba_planner_0800ff0c(state)  # the tables that a computer's turn makes first
    commands._gba_store_current_city_020101b8(state, city)
    state.gba_byte_020106a0 = dice.below(20)
    state.gba_half_0200e26e, state.gba_half_0200e270 = dice.number(100), dice.number(100)
    commands._gba_store_city_list_020109ca(state, ())  # 0xFF: no city is called to an attack
    state.gba_city_policy_gold_020133aa, state.gba_city_policy_officers_020133b0, state.gba_city_policy_invest_020133c0 = 0, (0,) * 8, (0,) * 4  # no page is open
    return state


def _down(state: Any, x: int, y: int) -> None:
    """The ditch 0x0C of one column is a drawbridge that is down, 0x0F."""
    low = battle_records.low_codes(state)
    cells = [(x, y)]
    for way in (1, 4):
        at_x, at_y, ground = battle_records.look_0803f7f0(state, x, y, way)
        while ground == 0x0C:
            cells.append((at_x, at_y))
            at_x, at_y, ground = battle_records.look_0803f7f0(state, at_x, at_y, way)
    for x, y in cells:
        low[x + 20 * y] = 0x0F


RAW = ("gba_runtime_a_raw_record", "gba_runtime_b_raw_record")


def _last_officer(state: Any, unit: int) -> None:
    """Officer ``unit`` and officer 400 change numbers: their records, the links of the others, the rings, the cells and the pictures."""
    for name in RAW:
        own, last = (bytes(getattr(state.get_officer(officer), name)) for officer in (unit, _LAST_OFFICER))
        setattr(state.get_officer(unit), name, last)
        setattr(state.get_officer(_LAST_OFFICER), name, own)
    for officer in range(1, _LAST_OFFICER + 1):
        for at in (0x0C, 0x0E, 0x10):  # the next of the ring, the next member, the leader
            if battle_records.half(state, officer, at) == unit:
                battle_records.put(state, officer, at, _LAST_OFFICER)
    city, work, pictures = bytearray(battle_records.city_work(state)), bytearray(battle_records.battle_work(state)), battle_init.pictures(state)
    for block, start, step, count in ((city, 0, 2, 6), (work, 0x16, 2, 220), (pictures, battle_init.FIRST_ENTRY + battle_init.OFFICER, battle_init.ENTRY_SIZE, 22)):
        for at in range(start, start + step * count, step):
            if block[at:at + 2] == unit.to_bytes(2, "little"):
                block[at:at + 2] = _LAST_OFFICER.to_bytes(2, "little")
    battle_records.put_city(state, 0, bytes(city))
    commands._gba_battle_put_0200f450(state, 0, bytes(work))


def _battlefield(number: int) -> Any:
    dice = Dice(number)
    human = ((), (0,), (1,), (0, 1))[dice.below(4)]
    fx = battles.field(1 + dice.below(4), 1 + dice.below(4), castle=dice.below(2) == 1, human=human, men=dice.of((8, 20, 60, 100)))
    state = fx.state
    state.write(0x0200F03C, bytes(0x3B0))  # the ROM began its rows with an empty map of the ways
    half, put, cell, side = battle_records.half, battle_records.put, battle_records.cell_0805a780, battle_records.side_0805bd18
    if number >= LANDS:
        castle = battle_records.castle_0803f000(state)
        battles.city_byte(fx, 0x0C, dice.below(43 if castle else 45))
        commands._gba_store_terrain_layers_08047140(state)
        for _ in range(dice.below(3) if castle else 0):  # a drawbridge is down: the ditch 0x0C of one column is 0x0F
            _down(state, *dice.of([(x, y) for y in range(11) for x in range(20) if battle_records.low_codes(state)[x + 20 * y] == 0x0C]))
    units = [unit for mode in range(6) for unit in commands._gba_battle_ring(state, mode)]
    if len(units) > 3 and dice.below(2):  # one side has a member behind a leader
        root, member = (own := [unit for unit in units if side(state, unit) == dice.below(2)] or units)[0], own[-1]
        if member != root and not half(state, member, 0x1A) & (CHIEF | SUPPLY):
            battles.join_units(fx, root, member)
            commands._gba_store_terrain_layers_08047140(state)  # and no drawbridge is down
            units.remove(member)
    low = battle_records.low_codes(state)
    free = [(x, y) for y in range(11) for x in range(20)
            if not (y == 10 and x & 1) and low[x + 20 * y] not in (0, 0x0C, 0x0D) and battle_records.occupant_0803df98(state, x, y) == NONE]
    for unit in units:
        if number >= LANDS or dice.below(3):
            others = [cell(state, one) for one in units if one != unit and cell(state, one)[0] < 20]
            near = [one for one in free if others and any(one == battle_records.step_0803f7b8(state, *other, way)[:2] for other in others for way in range(1, 7))]
            x, y = dice.of(near if near and dice.below(3) else free)
            battles.stand_at(fx, (unit, x, y))
            free.remove((x, y))
        if dice.below(3):
            put(state, unit, 0x12, max(1, dice.number(200)))
        for at, high in ((0x14, 100), (0x15, 100), (0x16, 20), (0x17, 20)):
            if dice.below(2):
                put(state, unit, at, dice.number(high), 1)
        marks = half(state, unit, 0x1A)
        if marks & 7 < 5 and dice.below(2):
            marks = marks & ~7 | dice.below(5)
        for bit in (CONFUSED, DELEGATED, ENDED):
            if not dice.below(4):
                marks ^= bit
        put(state, unit, 0x1A, marks)
    if number >= HELPED if number < OWN else number & 1:  # reinforcements and allies: the rings 1 and 2, 4 and 5; and no two units on one cell
        for unit in units:
            if battle_records.occupant_0803df98(state, *cell(state, unit)) != unit:
                x, y = dice.of(free)
                put(state, unit, 0x0A, x | y << 8)
                battle_records.occupy_0803e078(state, unit, True)
                free.remove((x, y))
            if not half(state, unit, 0x1A) & CHIEF and dice.below(4):
                commands._gba_unlink_mode_0805aa40(state, unit)
                put(state, unit, 0x1A, half(state, unit, 0x1A) & ~0x0700 | 3 * side(state, unit) + 1 + dice.below(3) << 8)
                commands._gba_relink_class_0805a924(state, unit)
    if number >= SIEGED if number < OWN else number & 2:  # an engine covers a second cell
        for unit in units:
            x, y = cell(state, unit)
            if side(state, unit) or half(state, unit, 0x1A) & CHIEF or x > 19 or battle_records.second_cell(state, x, y)[:2] not in free or not dice.below(5):
                continue
            battle_records.occupy_0803e078(state, unit, False)
            put(state, unit, 0x1A, half(state, unit, 0x1A) & ~7 | 5 + dice.below(2))
            battle_records.occupy_0803e078(state, unit, True)
            free.remove(battle_records.second_cell(state, x, y)[:2])
    for at, high in ((0x0D, 4), (0x0E, 3), (0x0F, 3)):
        if dice.below(2):
            battles.city_byte(fx, at, dice.below(high + 1))
    if battle_records.castle_0803f000(state) and dice.below(2):
        battles.city_byte(fx, 0x11, 1 + dice.below(120))
    for one in (0, 1):
        if dice.below(2):
            battle_records.put_city(state, 0x2E + 2 * one, dice.number(3000).to_bytes(2, "little"))
    battles.battle_byte(fx, 0, 1 + dice.below(30))
    battles.battle_byte(fx, 3, dice.below(6))
    battles.battle_byte(fx, 4, dice.below(3))
    turn = commands._gba_unit_mode_0805bc24(state, dice.of(units))
    battles.battle_byte(fx, 2, turn)
    for _ in range(dice.below(4)):
        x, y = dice.of(free)
        at = 0x46 + (x + 20 * y >> 3)
        battles.city_byte(fx, at, battle_records.city_work(state)[at] | 0x80 >> (x + 20 * y & 7))
    if number >= OWN:  # the profiles of the scenario, not those that the fixture gave its officers
        begun = battles.fixture.build_scenario(2)
        for officer in state.officers:
            officer.gba_profile_index = begun.get_officer(officer.id).gba_profile_index
    if number >= LAST:
        unit = dice.of(units)
        _last_officer(state, unit)
        units[units.index(unit)] = _LAST_OFFICER
    people = [officer for officer in range(1, _LAST_OFFICER + 1) if commands._gba_a_half(state, officer, 0x12) < 0x1CE]  # who has a profile in the ROM
    if number >= MARKED_FIELDS:
        for unit in units:
            for name, kind in zip("ab", RAW):
                record = bytearray(getattr(state.get_officer(unit), kind))
                _marks(dice, name, record, 0)
                setattr(state.get_officer(unit), kind, bytes(record))
            if number >= STRANGERS:
                like = state.get_officer(dice.of(people)).gba_runtime_a_raw_record
                commands._gba_a_put(state, unit, 0x0C, int.from_bytes(like[0x0C:0x10], "little"), 4)
                commands._gba_a_put(state, unit, 0x12, int.from_bytes(like[0x12:0x14], "little"), 2)
    state.battle.current_selected_officer_id = dice.of([unit for unit in units if commands._gba_unit_mode_0805bc24(state, unit) == turn])
    return state


def world(number: int) -> Any:
    """A fresh copy of country or battlefield ``number``."""
    if number not in _WORLDS:
        _WORLDS[number] = pickle.dumps(_battlefield(number) if FIELDS <= number < HIGH else _world(number), protocol=pickle.HIGHEST_PROTOCOL)
    return pickle.loads(_WORLDS[number])


# ---- one rule --------------------------------------------------------------------------------------------------------
def stone_way(state: Any, officer: int, direction: int, way: int) -> bool:
    """``0x08053D1C`` (way 1, a castle wall) and ``0x08053B04`` (2, a slope) for one direction: both are a part of ``0x08053E04`` here."""
    return (direction, way) in battle_orders.stone_cells_08053e04(state, officer).values()


def add_half_08071148(state: Any, city: int, place: int, amount: int, limit: int) -> None:
    """``0x08071148`` adds to a halfword where it stands, here in the record of a city; the callers of the Python function store the sum."""
    commands._gba_city_put(state, city, place, commands.gba_u16_capped_add_to_ptr_08071148(commands._gba_city_half(state, city, place), amount, limit), 2)


def less_half_08071194(state: Any, city: int, place: int, amount: int) -> None:
    """``0x08071194``: the same with a subtraction."""
    commands._gba_city_put(state, city, place, commands.gba_u16_capped_subtract_08071194(commands._gba_city_half(state, city, place), amount), 2)


def add_byte_080711d4(state: Any, city: int, place: int, amount: int, limit: int) -> None:
    """``0x080711D4``: the same with a byte."""
    commands._gba_city_put(state, city, place, commands._gba_capped_byte_080711d4(commands._gba_city_byte(state, city, place), amount, limit), 1)


def side_0804c818(state: Any) -> int:
    """``0x0804C818``.  The mark of the song 0x0200F626 stays: the ROM makes it anew while a song plays, and none plays here."""
    song = battle_records.battle_work(state)[0x1D6]
    got = battle_loop.mode_acts_0804c818(state)
    commands._gba_battle_put_0200f450(state, 0x1D6, bytes((song,)))
    return got


def title_08089ad8(state: Any) -> None:
    """``0x08089AD8``: the ROM takes the template ``0x08219238`` itself."""
    scenario_data.title_global_08089ad8(state, csv_game_data.read_global_runtime_template_02013500())


def _sort(state: Any, places: tuple[int, int], count: int, ascending: bool) -> None:
    """The first ``count`` halfwords of two blocks, a list and its scores, change places together."""
    listed, scores = ([state.read(place + at, 2) for at in range(0, 2 * count, 2)] for place in places)
    order = commands.gba_comb_order_0800bad0([int.from_bytes(score, "little") for score in scores], ascending)
    for place, halves in zip(places, (listed, scores)):
        state.write(place, b"".join(halves[at] for at in order))


def sort_0800bad0(state: Any, listed: int, scores: int, count: int) -> None:
    """``0x0800BAD0``: the highest score first."""
    _sort(state, (listed, scores), count, False)


def sort_0800bc80(state: Any, listed: int, scores: int, count: int) -> None:
    """``0x0800BC80``: the lowest score first."""
    _sort(state, (listed, scores), count, True)


def captive_let_go_080093c8(state: Any, city: int, officer: int) -> None:
    """``0x080093C8`` with the list of the prisoners of a city, ``+0x08`` of its record."""
    commands._gba_unlink_080093c8(state, commands._gba_prison_place_080a8330(city), officer)


def ruler_answers_0809c860(state: Any, turn: int) -> int:
    """``0x0809C860`` with the talk that stands in the block ``0x0200EA94``."""
    return commands.gba_diplomacy_ordinary_result_code_0809c860(state, turn, commands._GbaDiplomacyTalk0809d490(state, []))


class Row(NamedTuple):
    rule: str
    world: int
    seed: int
    args: str
    result: str
    mask: str
    draws: str
    changes: str


class Stop(Exception):
    """The rule does not come to its end by itself."""


def _address(place: str) -> int:
    """What ``word_of`` names."""
    if place[0] in RECORDS:
        start, size, first, _count = RECORDS[place[0]]
        number, _, at = place[1:].partition(".")
        if at:
            return start + (int(number) - first) * size + int(at, 16)
    return 0x02000000 + int(place, 16)


def placed(number: int, args: str) -> Any:
    """The country ``number`` with the bytes that the words ``@place=bytes`` of the arguments put into its memory."""
    state = world(number)
    for place, _, data in (word[1:].partition("=") for word in args.split() if word[0] == "@"):
        state.write(_address(place), bytes.fromhex(data))
    return state


def _argument(state: Any, word: str) -> Any:
    kind, number = word[0], int(word[1:])
    if kind == "p" and number != state.battle.current_selected_officer_id:
        raise ValueError(f"0x0200FA3C does not hold officer {number}")
    return state.get_city(number) if kind == "C" else number


def _call(function: Callable[..., Any], state: Any, words: tuple[Any, ...]) -> Any:
    """Hand the rule the state where it asks for it, and its registers."""
    return function(*([state] if "state" in tuple(inspect.signature(function).parameters)[:1] else []), *words)


def part_of(got: Any, part: str) -> int | None:
    """The number at the end of the way ``part`` into an answer; nobody is 0xFFFF, as in the ROM."""
    for step in part.split("."):
        if step == "some":
            got = int(got is not None)
        elif step == "any":
            got = int(bool(got))
        if isinstance(got, int):
            break
        if step == "len":
            got = len(got)
        elif step == "first":
            got = next(iter(got), NONE)
        elif isinstance(got, dict):
            got = got[step]
        else:
            got = got[int(step)] if step.isdigit() else getattr(got, step)
    return None if got is None else got


def number_of(got: Any) -> int | None:
    """The number in the usual results: n, (n, detail), {'result..': n}."""
    if isinstance(got, dict):
        if got.get("stop_addr", 0) or 0:
            raise Stop(f"0x{int(got['stop_addr']):08X}")
        got = next((value for key, value in got.items() if str(key).startswith("result") and isinstance(value, int)), None)
    elif isinstance(got, tuple) and got:
        if len(got) == 2 and isinstance(got[1], dict):
            number_of(got[1])
        elif len(got) == 2 and isinstance(got[1], int) and got[1] >= 0x08000000:
            raise Stop(f"0x{got[1]:08X}")
        got = got[0]
    return int(got) if isinstance(got, int) else None


def answer_of(got: Any, part: str) -> int | None:
    plain = number_of(got)  # a stop inside the answer counts first
    return part_of(got, part) if part else plain


def _looks_at_keys() -> bool:
    """Is this draw of one written as a one (``movs r0, #1`` before ``0x08071500``)?  A picture that waits for a key asks so, once in
    every frame.  Any other one is the length of a list with one entry: the ROM draws there as for a longer list."""
    frame = sys._getframe(2)
    if "(state, 1)" in linecache.getline(frame.f_code.co_filename, frame.f_lineno):
        return True
    for _ in range(4):
        if frame is None:
            return False
        if frame.f_code.co_name in KEYS:
            return True
        frame = frame.f_back
    return False


@contextlib.contextmanager
def drawn(bounds: list[int]) -> Iterator[None]:
    """Every draw puts its bound into the list.  Only a look at the keys (``_looks_at_keys``) is left out and leaves the word."""
    kind = type(rng)
    plain_rand, plain_advance = kind.rand, commands._gba_rng_advance_08071500

    def note(count: int) -> None:
        if count & NONE:  # 0x08071500 draws nothing for 0
            bounds.append(count & NONE)
            if len(bounds) > 20000:
                raise Stop("more than 20000 draws")

    def rand(generator: Any, count: int) -> int:
        if count & NONE == 1 and _looks_at_keys():
            return 0
        note(count)
        return plain_rand(generator, count)

    def advance(state: Any, count: int) -> int:
        if count & NONE == 1 and _looks_at_keys():
            return 0
        note(count)
        return plain_advance(state, count)

    kind.rand, commands._gba_rng_advance_08071500 = rand, advance
    try:
        yield
    finally:
        kind.rand, commands._gba_rng_advance_08071500 = plain_rand, plain_advance


def answers(seed: int) -> Iterator[int]:
    """What the player says to one question after the other: a line of the list, or 0xFFFF for the key B."""
    dice = Dice(seed ^ 0xA5)
    for _ in range(60):
        yield dice.of((0, 1, 2, NONE))
    raise Stop("more than 60 questions")


def player(seed: int, bounds: list[int], state: Any) -> Callable[[dict[str, Any]], int]:
    """Answers every question; it stands among the draws as a draw of 0.  Yes and no is the lowest bit; a talk reads its answers from the state."""
    said = answers(seed)

    def answer(detail: dict[str, Any]) -> int:
        bounds.append(0)
        given = next(said)
        if YES_NO & {detail.get("stop_addr"), detail.get("next_native")}:
            given &= 1
        if detail.get("branch") in life.BY_FIELD:
            setattr(state, life.ANSWERS[detail["branch"]], given)
        return given
    return answer


def function_of(rule: str) -> Callable[..., Any]:
    module, name = rule.partition("/")[0].split(":")
    if module == ROWS.stem + "_audit":
        return globals()[name]
    return getattr(importlib.import_module(run_game.module_name(module)), name)


def run(rule: str, number: int, seed: int, args: str) -> tuple[int | None, str, str]:
    """The rule of the runtime on the country: its number, the draws, the changed memory."""
    state = placed(number, args)
    state.gba_rng_seed_word_020111bc = seed
    before, bounds = compared(rule, held(state)), []
    with drawn(bounds), rng.follow(state), commands.gba_player_console(player(seed, bounds, state)):
        got = _call(function_of(rule), state, tuple(_argument(state, word) for word in args.split() if word[0] != "@"))
    return answer_of(got, rule.partition("/")[2]), f"{len(bounds)}:{life.bounds(bounds):08X}", changes(before, held(state))


def rows() -> list[Row]:
    with ROWS.open(encoding="utf-8", newline="") as handle:
        table = [Row(line["rule"], int(line["world"]), int(line["seed"], 16), line["args"], line["result"], line["mask"], line["draws"], line["changes"]) for line in csv.DictReader(handle)]
    if not table:
        raise ValueError(f"{ROWS.name} holds no call")
    return table


def check(row: Row) -> None:
    result, draws, changed = run(row.rule, row.world, row.seed, row.args)
    here = f"{row.rule}({row.args}) in country {row.world}"
    if row.result and (result is None or result & int(row.mask, 16) != int(row.result, 16)):
        raise AssertionError(f"{here}: returns {result}, the ROM 0x{row.result} under 0x{row.mask}")
    if draws != row.draws:
        raise AssertionError(f"{here}: draws (number : bounds) {draws}, the ROM {row.draws}")
    if changed != row.changes:
        raise AssertionError(f"{here}: changes {changed or 'nothing'}, the ROM {row.changes or 'nothing'}")


def checks(name: str, own: Iterable[Row]) -> Callable[[], None]:
    def every() -> None:
        if any(row.result or row.changes or not row.draws.startswith("0:") for row in own) == (name in NOTHING):
            raise AssertionError(f"{name}: no row holds a number, a draw or a change, or one does against NOTHING")
        for row in own:
            check(row)
    return every


def by_rule() -> dict[str, list[Row]]:
    table: dict[str, list[Row]] = {}
    for row in rows():
        table.setdefault(row.rule, []).append(row)
    return table


# The memory when the title starts, behind 0x0800020C, 0x080CBB18, 0x0807F35C and 0x08089AD8 of the ROM: the CRC-32 of every place that is not zero.
START = {
    0x0200EB10: 0xFFFFFFFF, 0x0200FDD4: 0xA07B355C, 0x020101AD: 0x9C50BBF0, 0x0201069C: 0xDD49BD47, 0x02010BCE: 0xBF2C28E5,
    0x020133F4: 0x2A216157, 0x0201345C: 0x8970DE17, 0x0201BDBC: 0x24CB18C9, 0x0201C16E: 0xD0F7FC7A, 0x0201C220: 0xB260226E,
    0x020220E8: 0x557C3242, 0x0202261C: 0x3AAC2285,
}


def start_of_the_machine() -> None:
    """Every block that the game keeps (``console_memory.KEPT``)."""
    state = cartridge_save.boot_state()
    found = {address: zlib.crc32(block) for address, size in console_memory.KEPT if any(block := state.read(address, size))}
    faults = [f"0x{address:08X}" for address in sorted(START.keys() | found.keys()) if START.get(address) != found.get(address)]
    if faults:
        raise AssertionError(f"0x08089AD8: the title finds other bytes in the blocks {', '.join(faults)}")


AUDITS = (("start of the machine", start_of_the_machine), *((rule, checks(rule, own)) for rule, own in by_rule().items()))


def main(words: Iterable[str] = ()) -> int:
    words = tuple(words)
    chosen = [(name, call) for name, call in AUDITS if not words or any(word in name for word in words)]
    if not chosen:
        return audit_result.finish("rule_sweep_audit", "", (), (f"no rule has {words} in its name",))
    return audit_result.parts("rule_sweep_audit", chosen, "rules")


if __name__ == "__main__":
    raise SystemExit(main(tuple(sys.argv[1:])))
