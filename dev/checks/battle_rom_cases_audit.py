"""The functions of the player's battles beside the ROM.

Every case builds a battle with the fixture of ``battle_gameplay_audit``, runs one function and compares its result,
the questions it puts to the player, the sentences it tells and every byte of the battle's memory it changes, the seed of
the random numbers included, with ``ROM_RUNS``.  ``ROM_RESTS`` holds the check sum of all bytes of the work memory that the run changes
outside of ``console_memory.LEFT_OUT``.  Those rows were recorded: the ROM's own function at the address of the case ran in an
emulated ARM7 (Unicorn) on the same memory, with the same seed and the same answers.  Neither Unicorn nor another
file is needed to run the checks.  The questions and the sentences are shown in the other languages too.

The city's side is mode 0 (officers 30, 37, 38, ..), the army that marched is mode 3 (187, 16, 179, ..).
The cases of ``army_editor`` and ``war_command`` run before a battle, on the map of the country (``campaign``).
"""
from __future__ import annotations

import functools
import itertools
import random
import re
import zlib
from types import SimpleNamespace
from typing import Any, Callable, NamedTuple

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import battle_gameplay_audit as fixture
import panel_text_audit as panels
import console_memory
from rotk_game.data import battle_contact, battle_ending, battle_init, battle_loop, battle_move, battle_opening, battle_orders, battle_player, battle_records, battle_scene, battle_units
from rotk_game.data.rom_rng import rng
from rotk_game.game import army_editor, commands, roving, war_command

NONE = 0xFFFF
SEED = 0x020111BC
PICTURED = re.compile(r"(\S+：)?((\S+ )?\S+ が( (\S+ )?\S+ |城門)を攻撃  )?(兵の損失|残りの兵（百人）|城門の損傷|城門の耐久) "
                      r"|\d+年\d+月\d+日  |(風向き|天候) \S+$|[攻守] \S+軍  大将 |(武力|体力) \S+ \d+|\S+軍 ＶＳ \S+軍$|[１３５]番勝負$|(\S+ \d+ \S+\n)*(残り 衝車|金) \d|第1部隊 大将 ")


class Run(NamedTuple):
    """One recorded run: the seed before it, ``(address of the question, answer)`` in order, ``r0`` (None for a function
    without a result), the changed bytes, and the CRC-32 of the sentences told beside it (0 without any), in which every
    sentence of the ROM's boxes was found; the headings 0x08023354 of the units that act by themselves stand among them, in the
    ROM's order.  What the ROM draws without a sentence stands in ``ROM_PICTURES``."""

    seed: int
    asked: tuple[tuple[int, int], ...]
    value: Any
    told: int
    changes: str


CASES: dict[str, tuple[int, Callable[[], tuple[Any, Callable[..., Any], tuple[Any, ...]]], str]] = {}


def case(address: int, only: str = "") -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """The function below the mark builds the battle and names what runs: ``(fixture, function, arguments)``.

    ``only`` names the block of a function that does one part of the ROM's.
    """
    def keep(build: Callable[..., Any]) -> Callable[..., Any]:
        CASES[build.__name__] = address, build, only
        return build
    return keep


def words(state: Any) -> str:
    """What the player has read since the case began, without blanks and line breaks.

    The numbers over the units and the gate, the duel, weather and wind and the units before a siege are pictures in the ROM: ``pictures``
    reads them.  Both armies (0x080B62BC), the date and the place, the army that is ready (0x080B9418) and who sits in it (0x080B7660), the armies and the ranks of the
    score board (0x0804F60A, 0x0804F6D4) are left out here; panel_text_audit.py holds them. The name of a speaker is drawn over his words by 0x080BC004, the adviser's by 0x0806ECF2; the title 侍中 is a part of the ROM's text (0x0801EFE4).
    """
    names = {commands._gba_visit_officer_name(state, officer) for officer in range(1, 401)} | {"兵士"}
    lines = [re.sub("^侍中 .+?：", "侍中", str(line)) for line in state.gba_month_lines_08062ea0]
    lines = [re.sub("^(先鋒|次鋒|中堅|副将|大将)：", "", line) for line in lines]
    lines = [line.partition("：")[2] if "：" in line and line.partition("：")[0] in names else line for line in lines]
    return re.sub(r"\s", "", "".join(line for line in lines if not PICTURED.match(line)))


NUMBERS = re.compile(r"(?:\S+：)?(?:.+を攻撃  )?(兵の損失|残りの兵（百人）|城門の損傷|城門の耐久) (.+)")
KINDS = {"兵の損失": "lost", "残りの兵（百人）": "left", "城門の損傷": "gate lost", "城門の耐久": "gate left"}


def marked(fx: Any) -> dict[str, int]:
    """The officers behind the marks of the units, and behind their own names; nothing without a battle."""
    if not fx.battle:
        return {}
    names = {str(commands._gba_visit_officer_name(fx.state, officer)): officer for officer in range(1, 401)}
    nobody = "({},{})".format(*battle_records.cell_0805a780(fx.state, NONE))  # a number over the cell of the record 0xFFFF
    return names | {nobody: NONE} | {mark: officer for officer, mark in battle_units.unit_marks(fx.state).items()}


def pictures(lines: Any, known: dict[str, int], wind: str) -> list[str]:
    """What the lines say of the ROM's pictures, one word group for what stands on the screen at the same time.

    ``lost`` and ``left`` are the numbers of 0x080375E4 and 0x08037330 by officer, the men in hundreds; ``gate`` is the gate;
    ``life`` is the panel of the duel 0x08041F74, the fighter on the left first, in the 64 points of the ROM's bars (his war comes from
    the profile table, not from the abilities of the fixture: panel_text_audit.py holds it); ``sky`` is the frame of the map 0x080BDAF0,
    ``weather`` and ``wind`` are the new pictures 0x0803D228 and 0x0803D2E8; ``units`` and ``engines`` are 0x080B9118.  ``wind`` is the
    wind before.
    """
    groups: list[tuple[str, list[str]]] = []

    def officer(unit: str) -> int:
        """Who leads ``曹仁(A2)`` or ``袁紹軍(D1)``; a name or a cell stands alone where there is no mark."""
        found = re.search(r"\(([AD]\d+)\)$", unit)
        return known[found[1] if found else unit]

    def add(kind: str, *shown: str) -> None:
        if groups and groups[-1][0] == kind and kind != "sky":
            groups[-1][1].extend(shown)
        else:
            groups.append((kind, list(shown)))

    for line in map(str, lines):
        if found := NUMBERS.fullmatch(line):
            kind = KINDS[found[1]]
            words = [item.split() for item in found[2].split("  ")]
            add(kind, *((item[-1] for item in words) if "gate" in kind else (f"{officer(item[0])}:{item[-1].lstrip('-')}" for item in words)))
        elif found := re.fullmatch(r"体力 \S+ (\d+)/220  \S+ (\d+)/220", line):
            add("life", "-".join(str(int(life) * 64 // 220) for life in found.groups()))
        elif found := re.fullmatch(r"天候 (\S+)", line):
            add("weather", found[1])
        elif found := re.fullmatch(r"\d+年\d+月\d+日  .+  天候 (\S+)  風 (\S+)", line):
            wind = found[2]
            add("sky", found[1], wind)
        elif (found := re.fullmatch(r"風向き (\S+)", line)) and found[1] != wind:
            wind = found[1]
            add("wind", wind)
        elif found := re.fullmatch(r"((?:\S+ \d+ \S+\n)*)残り 衝車 (\d+)  発石車 (\d+)", line):
            for unit in found[1].splitlines():
                name, men, kind = unit.split()
                add("units", f"{known[name]}:{men}{kind}")
            add("engines", found[2], found[3])
    return [" ".join((kind, *(sorted(shown, key=lambda word: int(word.split(":")[0])) if kind in ("lost", "left") else shown))) for kind, shown in groups]


def same_pictures(rom: list[str], mine: list[str]) -> bool:
    """The ROM draws the life bars at every point of the way down, of which its corners are written here: the command line shows the first,
    the last and those between two blows."""
    def fits(left: str, right: str) -> bool:
        if not left.startswith("life ") or not right.startswith("life "):
            return left == right
        way, seen = ["life"], [bar for bar, _same in itertools.groupby(right.split())]
        for corner in left.split()[1:]:
            mine, his = map(int, corner.split("-"))
            old = tuple(map(int, way[-1].split("-"))) if len(way) > 1 else (mine, his)
            if his == old[1]:
                way += [f"{point}-{his}" for point in range(old[0] - 1, mine, -1)]
            elif mine == old[0]:
                way += [f"{mine}-{point}" for point in range(old[1] - 1, his, -1)]
            way.append(corner)
        rest = iter(way)
        return (way[1], way[-1]) == (seen[1], seen[-1]) and all(any(one == bar for one in rest) for bar in seen)

    return len(rom) == len(mine) and all(map(fits, rom, mine))


def part(changes: str, only: str) -> str:
    return " ".join(row for row in changes.split() if row.startswith(only + "+")) if only else changes


def field(
    city: int = 2, army: int = 2, *, castle: bool = False, human: tuple[int, ...] = (), chosen: int | None = None, men: int = 60,
) -> Any:
    """A battle with ``city`` and ``army`` units; the sides in ``human`` belong to players, ``chosen`` is ``0x0200FA3C``."""
    fx = fixture._new_fixture(
        attacker_count=city, defender_count=army, troops_100=men, target_defender_soldiers=men * 100, castle=castle)
    players(fx, human)
    fx.battle.current_selected_officer_id = NONE if chosen is None else chosen
    return fx


def unopened(city: int = 2, army: int = 2, *, castle: bool = False, human: tuple[int, ...] = (), men: int = 60) -> Any:
    """The same war in front of its opening ``0x0804AA38``: nobody stands on the map."""
    state, garrison, attackers = fixture._launched_battle(
        city, army, sortie=not castle, garrison_troops_100=men, army_troops_100=men, city_soldiers_100=max(80, men * max(city, army)), opened=False)
    fx = fixture.BattleFixture(state, *([(state.get_officer(oid), fixture.Unit(state, oid)) for oid in side] for side in (garrison, attackers)))
    players(fx, human)
    fixture._reset_rng()
    return fx


def campaign(city: int = 23, force: int = 7) -> Any:
    """The month of ``force``, led by a player, with orders for ``city``; there is no battle yet."""
    fixture.set_language("chs")
    state = fixture.build_scenario(2)
    state.write(0x0201351D + force, b"\x01")
    state.gba_strategic_com_current_force_byte_0201069c = force
    state.gba_global_0201069e = commands.gba_force_valid_word_080609b0(state, force) & NONE
    commands._gba_store_current_city_020101b8(state, city)
    commands._gba_set_city_field(state, city, 0x16, 200)
    commands.gba_editor_advice_lock_store_080b66a8(state, 0)
    rng._state = state
    return SimpleNamespace(state=state, battle=None)


def army_packet(state: Any, city: int = 23) -> bytes:
    """``0x080971F4``: what the editor gets for an army of mode 3 out of ``city``."""
    return commands.gba_war_packet_build_080971f4(state, city, 3, 10, 5)


def campaign_memory(state: Any) -> dict[str, bytes]:
    """The records of the country, the packet ``0x020220E8`` and the city works ``0x0200F3EC`` and ``0x0201A9A4``."""
    return {name: state.read(address, size) for name, address, size in (
        ("a", 0x02013A88, 400 * 0x14), ("b", 0x020159C8, 400 * 0x1C), ("city", 0x02018588, 43 * 0x5C), ("force", 0x020194FC, 25 * 0x38),
        ("city_work", 0x0200F3EC, 0x64), ("saved", 0x0201A9A4, 43 * 0x64), ("summary", 0x0200F72C, 0x158), ("packet", 0x020220E8, 0x48),
        ("global", 0x02013500, 0x588), ("seed", 0x020111BC, 4))}


def memory(fx: Any) -> dict[str, bytes]:
    return campaign_memory(fx.state) if fx.battle is None else fixture._raw_memory(fx.state)


def call(function: Callable[..., Any], state: Any, args: tuple[Any, ...]) -> Any:
    """Run the function of a case; play_log_audit.py looks at the state here."""
    return function(state, *args)


def city_byte(fx: Any, at: int, value: int) -> None:
    """One byte of the city work ``0x0200F3EC``."""
    battle_records.put_city(fx.state, at, bytes((value,)))


def lift(fx: Any, *officers: int) -> Any:
    """The units leave the map and wait for a place on it, as before their first one."""
    state = fx.state
    for officer in officers:
        battle_records.occupy_0803e078(state, officer, False)
        battle_records.put(state, officer, 0x0A, NONE)
        battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) & ~8)
    return fx


def stand(state: Any, officer: int, x: int, y: int) -> None:
    """The unit goes from its cell to another one, a siege engine with both."""
    battle_records.occupy_0803e078(state, officer, False)
    battle_records.place_0805a7c4(state, officer, x, y)
    battle_records.occupy_0803e078(state, officer, True)


def stand_at(fx: Any, *places: tuple[int, int, int]) -> Any:
    """Units go to other cells: officer, column, row."""
    state = fx.state
    for officer, _x, _y in places:
        battle_records.occupy_0803e078(state, officer, False)
    for officer, x, y in places:
        battle_records.put(state, officer, 0x0A, x | y << 8)
        battle_records.occupy_0803e078(state, officer, True)
    return fx


def can(fx: Any, word: int, *officers: int) -> None:
    """The abilities of officers, runtime-A +0x0C."""
    for officer in officers:
        skills(fx.state, officer, word)


def players(fx: Any, human: tuple[int, ...]) -> None:
    """The forces of the sides in ``human`` are played by people, ``0x02013500`` +0x1D + force."""
    for side, force in enumerate((fx.attackers[0][0].force_id, fx.defenders[0][0].force_id)):
        fx.state.write(0x0201351D + force, bytes((side in human,)))


def join_units(fx: Any, root: int, *members: int) -> None:
    """The officers of other units step into the unit of ``root``: runtime-B +0x0E and +0x10, no cell and no men of their own."""
    state, last = fx.state, root
    for officer in members:
        battle_records.occupy_0803e078(state, officer, False)
        commands._gba_unlink_mode_0805aa40(state, officer)
        battle_records.put(state, officer, 0x0A, NONE)
        battle_records.put(state, last, 0x0E, officer)
        for at, value in ((0x0E, NONE), (0x10, root), (0x12, 0), (0x1A, battle_records.half(state, officer, 0x1A) & 0x0700)):
            battle_records.put(state, officer, at, value)
        last = officer


def strength(fx: Any, officer: int, men: int, training: int = 80, morale: int = 80, ready: int = 10) -> None:
    """Men, training, morale and readiness of a unit (runtime-B +0x12, +0x14, +0x15, +0x16)."""
    state = fx.state
    battle_records.put(state, officer, 0x12, men)
    for at, value in ((0x14, training), (0x15, morale), (0x16, ready)):
        battle_records.put(state, officer, at, value, 1)


def stores(fx: Any, soldiers: int, crossbows: int = 0) -> Any:
    """Hundreds of soldiers and of crossbows that are left in city 22 (+0x16, +0x22)."""
    for at, amount in ((0x16, soldiers), (0x22, crossbows)):
        commands._gba_set_city_field(fx.state, 22, at, amount)
    return fx


def ability(fx: Any, officer: int, **values: int) -> None:
    """Other abilities of an officer: he gets a profile of his own in ``0x02019A74``."""
    fixture._set_ability(fx.state.get_officer(officer), **values)


def change_mode(fx: Any, officer: int, mode: int) -> None:
    """A unit goes to the ring of another mode (runtime-B +0x1B), as a helper for example."""
    state = fx.state
    commands._gba_unlink_mode_0805aa40(state, officer)
    battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) & ~0x0700 | mode + 1 << 8)
    commands._gba_relink_class_0805a924(state, officer)


def battle_byte(fx: Any, at: int, value: int) -> None:
    """One byte of the battle work ``0x0200F450``."""
    commands._gba_battle_put_0200f450(fx.state, at, bytes((value,)))


def low_cell(fx: Any, x: int, y: int, code: int) -> None:
    """The ground of a cell in the low layer ``0x0200F648``."""
    fx.state.write(0x0200F648 + 20 * y + x, bytes((code,)))


def kind(fx: Any, officer: int, value: int) -> None:
    """The arms of a unit, ``0x0805BBAC``: 0 foot, 1 horse, 2..4 crossbows, 5 ram, 6 catapult."""
    state = fx.state
    battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) & ~7 | value)


class Lots:
    """Lots that fall the same way for the same number; ``random`` promises that only for ``Random.random``."""

    def __init__(self, number: int):
        self.next = random.Random(number).random

    def below(self, end: int) -> int:
        return int(self.next() * end)

    def one(self, *things: Any) -> Any:
        return things[self.below(len(things))]

    def percent(self, share: int) -> bool:
        return self.below(100) < share


def drawn(number: int, *, led: bool = False, castle: bool | None = None) -> Any:
    """A battle by lot: the map, who fights in which unit, what the officers can do, the men, places and marks of the units, the weather, fires and the gate.

    ``fx.lots`` goes on drawing for the case; the chosen unit stands on the map and may act.  With ``led`` a player leads its side.
    """
    lots = Lots(number)
    in_castle = lots.percent(45)
    castle = in_castle if castle is None else castle
    fx = field(1 + lots.below(5), 1 + lots.below(4), castle=castle, human=lots.one((), (), (0,), (1,)))
    fx.lots = lots
    sides = [[officer.id for officer, _unit in side] for side in (fx.attackers, fx.defenders)]
    everybody = sides[0] + sides[1]
    if lots.percent(60):
        city_byte(fx, 0x0C, lots.below(0x2B) if castle else lots.one(lots.below(0x13), 0x13 + lots.below(3), 0x16 + lots.below(7)))
        commands._gba_store_terrain_layers_08047140(fx.state)
    for officer in everybody:
        if lots.percent(60):
            ability(fx, officer, **{name: 1 + lots.below(lots.one(20, 60, 100)) for name in ("leadership", "martial", "intelligence")})
    state = fx.state
    for officer in everybody:
        battle_records.occupy_0803e078(state, officer, False)
        known = commands._gba_a_word(fx.state, officer, 0x0C)
        for bit in range(12, 32):
            known |= lots.percent(40) << bit
        skills(fx.state, officer, known)
        commands._gba_a_put(fx.state, officer, 8, 40 + lots.below(61))
        battle_records.put(state, officer, 8, battle_records.half(state, officer, 8) & ~7 | (lots.below(8) if lots.percent(15) else 0) | lots.one(0, 0, 0, 0, 0, 0, 0, 0x08, 0x100))
        battle_records.put(state, officer, 1, fx.state.get_officer(lots.one(*everybody)).force_id, 1)
        battle_records.put(state, officer, 7, lots.below(251), 1)
        battle_records.put(state, officer, 0x17, lots.one(1 + lots.below(100), 80 + lots.below(21)), 1)
    for side in sides:
        for officer in side[1:]:
            crews = [root for root in side if battle_records.root_0805a6b8(state, root) == root and root != officer]
            root = lots.one(*crews) if crews and lots.percent(35) else officer
            if root != officer and battle_records.root_0805a6b8(state, officer) == officer and len(battle_records.crew(state, officer)) == 1 and len(battle_records.crew(state, root)) < 3:
                join_units(fx, root, *battle_records.crew(state, root)[1:], officer)
        for officer in [root for root in side if battle_records.root_0805a6b8(state, root) == root][1:]:
            if lots.percent(20):
                change_mode(fx, officer, commands._gba_unit_mode_0805bc24(state, officer) + 1 + lots.below(2))
    roots = [root for root in everybody if battle_records.root_0805a6b8(state, root) == root]
    free = [cell for cell in range(220) if battle_records.low_codes(state)[cell] not in (0, 0x0C, 0x0D) and (cell < 200 or not cell & 1)]
    for root in roots:
        word = battle_records.half(state, root, 0x1A) & ~(7 | 8 | 0x10 | 0x80 | 0x800 | 0x3000)
        battle_records.put(state, root, 0x1A, word | lots.one(0, 0, 1, 1, 2, 3, 4, 5, 6) | 0x10 * lots.percent(10) | 0x80 * lots.percent(15)
                   | 0x800 * lots.percent(10) | (lots.one(0x2000, 0x3000) if lots.percent(10) else 0))
        battle_records.put(state, root, 0x12, 1 + lots.below(lots.one(60, 400, 1500, 6000, 15000, 28000)))
        battle_records.put(state, root, 0x14, lots.below(101), 1)
        battle_records.put(state, root, 0x15, 1 + lots.below(100), 1)
        battle_records.put(state, root, 0x16, lots.one(1, 3, 5, 8, 12), 1)
        battle_records.put(state, root, 0x18, lots.below(4), 1)
        stands = [battle_records.cell_0805a780(state, other) for other in roots if battle_records.half(state, other, 0x1A) & 8 and battle_records.cell_0805a780(state, other) != (0xFF, 0xFF)]
        for _ in range(12):
            cell = lots.one(*free)
            if stands and lots.percent(65):  # beside another unit
                x, y = lots.one(*stands)
                x, y, _layer = battle_records.step_0803f7b8(state, x, y, 1 + lots.below(6))
                cell = x + 20 * y
            x, y = cell % 20, cell // 20
            taken = [(x, y)] + ([battle_records.second_cell(state, x, y)[:2]] if battle_records.siege_0805bb6c(state, root) else [])
            if cell in free and len(set(taken)) == len(taken) and all(battle_records.occupant_0803df98(state, *one) == NONE and battle_records.low_codes(state)[one[0] + 20 * one[1]] for one in taken):
                battle_records.place_0805a7c4(fx.state, root, x, y)
                battle_records.put(state, root, 0x1A, battle_records.half(state, root, 0x1A) | 8)
                battle_records.occupy_0803e078(state, root, True)
                break
        else:
            battle_records.put(state, root, 0x0A, NONE)
    for cell in range(220):
        if lots.percent(4) and battle_records.low_codes(state)[cell]:
            battle_records.burn_0803e968(fx.state, cell % 20, cell // 20, True)
    battle_records.put_city(state, 0x0D, bytes((lots.below(5),)))
    if castle:
        battle_records.put_city(state, 0x11, bytes((lots.one(0, 1 + lots.below(0x13), 0x14 + lots.below(0x50)),)))
    commands._gba_battle_put_0200f450(state, 0, bytes((1 + lots.below(29),)))
    commands._gba_battle_put_0200f450(state, 3, bytes((lots.below(6),)))
    commands._gba_battle_put_0200f450(state, 4, bytes((lots.below(3),)))
    ready = [root for root in roots if battle_records.half(state, root, 0x1A) & 8 and not battle_records.half(state, root, 0x1A) & 0x880]
    chosen = lots.one(*ready) if ready else roots[0]
    commands._gba_battle_put_0200f450(state, 2, bytes((commands._gba_unit_mode_0805bc24(state, chosen),)))
    fx.battle.current_selected_officer_id = chosen
    if led:
        players(fx, (battle_records.side_0805bd18(state, chosen),) if lots.percent(80) else (0, 1))
    return fx


def lot_enemy(fx: Any, chosen: int) -> int:
    """An enemy unit of the chosen one, on the map if there is one."""
    state = fx.state
    foes = [root for mode in range(6) for root in commands._gba_battle_ring(state, mode) if (mode > 2) != battle_records.side_0805bd18(state, chosen)]
    return fx.lots.one(*[root for root in foes if battle_records.half(state, root, 0x1A) & 8] or foes)


def one_unit_acts(state: Any) -> int:
    """``0x08023354``: the computer moves the unit of ``0x0200FA3C``."""
    return battle_loop.unit_acts_08023354(state, state.battle.current_selected_officer_id)


# ---- battle_orders

@case(0x080311A4)
def put_out_fire() -> Any:
    fx = field(chosen=30)
    battle_records.burn_0803e968(fx.state, fx.actor_unit.x, fx.actor_unit.y, True)
    return fx, battle_orders.put_out_fire_080311a4, ()


@case(0x0802B3B8)
def duel_loser_taken() -> Any:
    fx = field(city=2, army=3, human=(0, 1))
    ability(fx, 30, martial=98)
    ability(fx, 16, martial=40)
    return fx, battle_orders.duel_0802b3b8, (30, 16)


@case(0x0802B3B8)
def duel_challenger_loses() -> Any:
    fx = field(city=3, army=2, human=(0, 1))
    join_units(fx, 30, 38)
    ability(fx, 38, martial=20)
    ability(fx, 187, martial=99)
    return fx, battle_orders.duel_0802b3b8, (30, 187)


@case(0x0802B3B8)
def duel_refused() -> Any:
    fx = field(city=2, army=3, human=(0, 1))
    return fx, battle_orders.duel_0802b3b8, (30, 187)


@case(0x0802B3B8)
def duel_nobody_dares() -> Any:
    fx = field(city=2, army=3)
    ability(fx, 30, martial=20)
    ability(fx, 187, martial=99)
    return fx, battle_orders.duel_0802b3b8, (30, 187)


def duellists(martial: int) -> Any:
    """30 against 187, both as strong as ``martial``."""
    fx = field()
    for officer in (30, 187):
        ability(fx, officer, martial=martial)
    return fx


@case(0x08046C14)
def duel_won_at_once() -> Any:
    return field(), battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


@case(0x08046C14)
def duel_with_long_rests() -> Any:
    return field(), battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


@case(0x08046C14)
def duel_with_a_great_blow() -> Any:
    return field(), battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


@case(0x08046C14)
def duel_of_equals() -> Any:
    return duellists(80), battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


@case(0x08046C14)
def duel_of_equals_lost() -> Any:
    return duellists(80), battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


@case(0x08046C14)
def duel_without_a_winner() -> Any:
    return duellists(80), battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


@case(0x08046C5C)
def duel_of_the_tournament() -> Any:
    return field(castle=True), battle_contact.gba_battle_duel_resolve_08046c5c, (187, 186, 0)


@case(0x08046C5C)
def duel_of_the_tournament_until_decided() -> Any:
    return field(castle=True), battle_contact.gba_battle_duel_resolve_08046c5c, (187, 186, 1)


@case(0x0802BF6C)
def gate_attack() -> Any:
    fx = field(castle=True, chosen=187)
    gate = [cell for cell, code in enumerate(bytes(fx.battle.terrain_low_layer)) if code & 0x0F == 0x0D][0]
    fixture._place_unit(fx.state, fx.target, gate % 20 + 1, gate // 20, troops=6000, unit_type=0)
    return fx, battle_contact.gba_battle_gate_cell_assault_0802bf6c, (gate % 20, gate // 20)


@case(0x0802BF6C)
def gate_opened() -> Any:
    """The gate has one point left: ``0x0802B800`` and ``0x0802B858`` change the morale of both sides."""
    fx, function, cell = gate_attack()
    state = fx.state
    battle_records.put_city(state, 0x11, bytes((1,)))
    return fx, function, cell


@case(0x0802BF6C)
def gate_opened_one_waits() -> Any:
    """The same while a unit of each main army stands beside the map: ``0x0802B800`` and ``0x0802B858`` pass over it."""
    fx, function, cell = gate_opened()
    state = fx.state
    for mode in (0, 3):
        waiting = commands._gba_battle_ring(state, mode)[-1]
        battle_records.put(state, waiting, 0x1A, battle_records.half(state, waiting, 0x1A) & ~8)
    return fx, function, cell


def mending(clever: int) -> Any:
    fx = field(castle=True, chosen=30)
    ability(fx, 30, intelligence=clever)
    state = fx.state
    battle_records.put_city(state, 0x11, bytes((3,)))
    return fx, battle_orders.repair_gate_080323c4, ()


@case(0x080323C4)
def gate_mended() -> Any:
    return mending(100)


@case(0x080323C4)
def gate_not_mended() -> Any:
    return mending(1)


@case(0x0802C85C)
def enemy_menu_attack() -> Any:
    return field(chosen=30, human=(0,)), battle_orders.enemy_menu_0802c85c, (187,)


@case(0x0802C85C)
def enemy_menu_left() -> Any:
    return field(chosen=30, human=(0,)), battle_orders.enemy_menu_0802c85c, (187,)


def weary(fx: Any, officer: int) -> Any:
    """Nobody in the unit has strength left."""
    state = fx.state
    for row in battle_records.crew(state, officer):
        battle_records.put(state, row, 0x17, 0, 1)
    return fx


@case(0x0802C85C)
def duel_of_a_weary_unit() -> Any:
    """The list of the challengers is empty; its first line is the officer whose number is the width of the menu before it."""
    fx = weary(field(chosen=30, human=(0, 1)), 30)
    ability(fx, 20, martial=99)
    ability(fx, 187, martial=40)
    return fx, battle_orders.enemy_menu_0802c85c, (187,)


@case(0x0802C85C)
def lost_duel_of_a_weary_unit() -> Any:
    fx = weary(field(chosen=30, human=(0, 1)), 30)
    ability(fx, 20, martial=30)
    ability(fx, 187, martial=99)
    return fx, battle_orders.enemy_menu_0802c85c, (187,)


@case(0x0802C85C)
def weary_unit_does_not_challenge() -> Any:
    return weary(field(chosen=30, human=(0,)), 30), battle_orders.enemy_menu_0802c85c, (187,)


@case(0x08032238)
def win_over() -> Any:
    return field(chosen=30, human=(0,)), battle_orders.win_over_08032238, ()


@case(0x08032A94)
def taunt() -> Any:
    return field(chosen=30, human=(0,)), battle_orders.taunt_08032a94, ()


@case(0x08056E5C)
def stratagem_confuse() -> Any:
    fx = field(chosen=30, human=(0,))
    ability(fx, 30, intelligence=99)
    return fx, battle_orders.stratagem_08056e5c, ()


def wits(own: int, others: int, army: int = 2) -> Any:
    """30 with the wits ``own`` against an army whose officers all have ``others``."""
    fx = field(army=army)
    ability(fx, 30, intelligence=own)
    for officer in (187, 16, 179)[:army]:
        ability(fx, officer, intelligence=others)
    return fx


@case(0x08053094)
def confuse() -> Any:
    return wits(99, 1), battle_orders.confuse_08053094, (30, 187)


@case(0x08053094)
def confuse_seen_through() -> Any:
    return wits(1, 99), battle_orders.confuse_08053094, (30, 187)


def side_by_side() -> Any:
    """16 stands beside 187, and neither sees through 30."""
    fx = wits(99, 1, army=3)
    x, y = battle_records.cell_0805a780(fx.state, 187)
    fixture._place_unit(fx.state, fx.state.get_officer(16), x + 1, y, troops=6000, unit_type=0)
    return fx


@case(0x08053610)
def strife_between_two_units() -> Any:
    return side_by_side(), battle_orders.friendly_fire_08053610, (30, 187)


@case(0x08053610)
def strife_seen_through() -> Any:
    return wits(1, 99), battle_orders.friendly_fire_08053610, (30, 187)


@case(0x08055B3C)
def chain_two_units() -> Any:
    return side_by_side(), battle_orders.chain_08055b3c, (30, 187)


@case(0x08055B3C)
def chain_seen_through() -> Any:
    return wits(1, 99), battle_orders.chain_08055b3c, (30, 187)


@case(0x08056858)
def false_report_sends_a_helper_home() -> Any:
    fx = wits(99, 1, army=3)
    change_mode(fx, 16, 4)
    return fx, battle_orders.false_report_08056858, (30, 16)


@case(0x08056858)
def false_report_sends_all_helpers_home() -> Any:
    fx = wits(99, 1, army=3)
    change_mode(fx, 16, 4)
    change_mode(fx, 179, 4)
    return fx, battle_orders.false_report_08056858, (30, 16)


@case(0x08056858)
def false_report_seen_through() -> Any:
    fx = wits(1, 99, army=3)
    change_mode(fx, 16, 4)
    return fx, battle_orders.false_report_08056858, (30, 16)


@case(0x08055464)
def weather_changed() -> Any:
    return wits(99, 1), battle_orders.change_weather_08055464, (30, 2)


@case(0x08055464)
def weather_stays() -> Any:
    return wits(1, 1), battle_orders.change_weather_08055464, (30, 2)


@case(0x08055798)
def wind_changed() -> Any:
    return wits(99, 1), battle_orders.change_wind_08055798, (30, 4)


@case(0x08055798)
def wind_calmed() -> Any:
    return wits(99, 1), battle_orders.change_wind_08055798, (30, 6)


@case(0x08055798)
def wind_stays() -> Any:
    return wits(1, 1), battle_orders.change_wind_08055798, (30, 4)


# ---- battle_units

@case(0x0805D36C)
def give_troops() -> Any:
    fx = field(city=3)
    strength(fx, 30, 2550, 70, 91)
    strength(fx, 37, 28000, 33, 45)
    return fx, battle_units.give_troops_0805d36c, (30, 37)


@case(0x0805D36C)
def give_troops_below_a_hundred() -> Any:
    fx = field(city=3)
    strength(fx, 30, 50, 99, 88)
    strength(fx, 37, 50, 77, 66)
    return fx, battle_units.give_troops_0805d36c, (30, 37)


@case(0x0805D5C8)
def share_troops_by_kind() -> Any:
    fx = field(city=4)
    kind(fx, 30, 1)
    kind(fx, 38, 1)
    strength(fx, 30, 9000, 50, 60)
    strength(fx, 37, 27000)
    strength(fx, 38, 28000)
    strength(fx, 70, 500)
    return fx, battle_units.share_troops_0805d5c8, (30,)


@case(0x0805D5C8)
def share_troops_by_kind_then_to_foot() -> Any:
    fx = field(city=3)
    for officer, arms, men, training, morale in ((30, 2, 1000, 80, 70), (37, 2, 29500, 20, 30), (38, 0, 29000, 40, 50)):
        kind(fx, officer, arms)
        strength(fx, officer, men, training, morale)
    return fx, battle_units.share_troops_0805d5c8, (30,)


@case(0x0805D5C8)
def share_troops_of_a_ram() -> Any:
    fx = field(army=3, castle=True)
    kind(fx, 16, 2)
    kind(fx, 179, 0)
    strength(fx, 187, 1000, 80, 70)
    strength(fx, 16, 1000, 20, 30)
    strength(fx, 179, 29500, 40, 50)
    kind(fx, 187, 5)
    state = fx.state
    battle_records.occupy_0803e078(state, 187, True)  # it stands on two cells
    return fx, battle_units.share_troops_0805d5c8, (187,)


@case(0x0805DAC4)
def heir_by_leadership() -> Any:
    fx = field(city=4)
    join_units(fx, 30, 38, 70)
    return fx, battle_units.heir_0805dac4, (30,)


@case(0x0805DAC4)
def heir_named_by_player() -> Any:
    fx = field(city=4, human=(0,))
    join_units(fx, 30, 38, 70)
    return fx, battle_units.heir_0805dac4, (30,)


@case(0x0805DBFC)
def new_chief() -> Any:
    return field(army=3), battle_units.new_chief_0805dbfc, (187, 1)


@case(0x0805DBFC)
def new_chief_named_by_player() -> Any:
    return field(army=3, human=(1,)), battle_units.new_chief_0805dbfc, (187, 0)


def rain(castle: bool) -> Any:
    """Heavy rain (city work +0x0D = 4) on a burning cell of the ground 2, whose value is 5."""
    fx = field(castle=castle)
    low_cell(fx, 10, 5, 2)
    battle_records.burn_0803e968(fx.state, 10, 5, True)
    city_byte(fx, 0x0D, 4)
    return fx, battle_contact.gba_battle_cell_position_base, (10, 5)


@case(0x0802876C)
def heavy_rain_on_a_fire() -> Any:
    """2 less for the fire, 4 for the rain, and never below 0."""
    return rain(False)


@case(0x0802876C)
def heavy_rain_on_a_fire_at_a_castle() -> Any:
    """2 less for the fire, 2 for the rain."""
    return rain(True)


def bridge(waiting: int) -> Any:
    """Two cells of a bridge of a castle, and a unit of the kind ``waiting`` on the ground 2 below them."""
    fx = field(castle=True)
    for y, ground in ((4, 0x0C), (5, 0x0F), (6, 0x0F), (7, 2)):
        low_cell(fx, 10, y, ground)
    stand_at(fx, (187, 10, 7))
    kind(fx, 187, waiting)
    return fx, battle_move.bridge_free_0802f06c, (10, 5)


@case(0x0802F06C)
def foot_waits_at_a_bridge() -> Any:
    return bridge(0)


@case(0x0802F06C)
def kind_1_waits_at_a_bridge() -> Any:
    return bridge(1)


def trick_worth(state: Any, actor: int, target: int) -> int:
    return battle_contact.trick_score_08024550(state, battle_records.best_wits_0805bf44(state, actor), target)


def tricked(clever: int, target: int) -> Any:
    fx = field()
    ability(fx, 187, intelligence=clever)
    ability(fx, 30, intelligence=target)
    return fx, trick_worth, (187, 30)


@case(0x08024550)
def trick_against_a_clever_enemy() -> Any:
    """80 x (101 - isqrt(9500)) / 25 = 12."""
    return tricked(80, 95)


@case(0x08024550)
def trick_against_the_cleverest() -> Any:
    """40 x (101 - 100) / 25 = 1, and never below 2."""
    return tricked(40, 100)


def uneven_ring(kind: int) -> Any:
    """300 men with 100 and 255 men with 10: the mean goes by the men, not by their hundreds."""
    fx = field()
    strength(fx, 30, 300, training=100, morale=90)
    strength(fx, 37, 255, training=10, morale=20)
    return fx, commands._gba_weight_080405b4, (0, kind)


@case(0x080405B4)
def mean_morale_of_a_ring() -> Any:
    return uneven_ring(0)


@case(0x080405B4)
def mean_training_of_a_ring() -> Any:
    return uneven_ring(1)


@case(0x08032B44)
def no_city_to_retreat_to() -> Any:
    """Every city belongs to the other side: the attacker of a player is told that he cannot leave."""
    fx = field(human=(1,), chosen=187)
    for city in range(43):
        commands._gba_city_put(fx.state, city, 0x18, fx.attackers[0][0].force_id, 1)
    return fx, battle_player._may_give_order_08032b44, (1,)


@case(0x080247B8)
def taunt_a_clever_enemy() -> Any:
    fx = field()
    ability(fx, 187, intelligence=95)
    return fx, battle_loop._simple_mind, (187,)


@case(0x080247B8)
def taunt_a_unit_of_three() -> Any:
    fx = field(city=5)
    join_units(fx, 37, 38, 70)
    return fx, battle_loop._simple_mind, (37,)


def heirs(loyalty: int) -> Any:
    """Officer 37 has 367 points.  Officer 0x130 is a registered person, record 11 of ``0x02019A74``: born in the year 30 of a count
    that begins 89 years before the first year of the scenario ``0x02013500``+5, so he is 59 years old."""
    fx = field(army=3)
    fx.state.write(0x02019A74 + 11 * 0x24, bytes((*bytes(0x14), 1, 0, 0, 0, 0, 30, 0, 0, 0, 0, 95, 60, 50, 40, 30, 0)))
    commands._gba_a_put(fx.state, 0x130, 0x08, loyalty)
    commands._gba_a_put(fx.state, 0x130, 0x12, 0x1CE + 11, 2)
    return fx, battle_loop._battle_ordinary_successor_auto_select_0805d8b4, ((37, 0x130),)


@case(0x0805D8B4)
def heir_who_was_registered() -> Any:
    return heirs(92)


@case(0x0805D8B4)
def heir_before_an_equal() -> Any:
    return heirs(91)


@case(0x0805D8B4)
def heirs_without_a_year() -> Any:
    """The half +0x14 of five profiles makes them 35 years old, whatever their year of birth: with 59 years each would have 376 points, more than officer 37."""
    fx = field(army=3)
    people = bytearray(fx.state.gba_custom_profile_table_raw)
    marks = 0xE42F, 0xE31E, 0xE28E, 0xFC0F, 0xE1BF
    officers = tuple(range(0x130, 0x135))
    for record, mark in enumerate(marks, 11):
        people[record * 0x24:(record + 1) * 0x24] = bytes((*bytes(0x14), *mark.to_bytes(2, "little"), 0, 0, 0, 30, 0, 0, 0, 0, 95, 60, 50, 40, 30, 0))
    fx.state.gba_custom_profile_table_raw = bytes(people)
    for record, officer in enumerate(officers, 11):
        commands._gba_a_put(fx.state, officer, 0x08, 100)
        commands._gba_a_put(fx.state, officer, 0x12, 0x1CE + record, 2)
    return fx, battle_loop._battle_ordinary_successor_auto_select_0805d8b4, ((37, *officers),)


@case(0x0805DD80)
def lead_unit() -> Any:
    fx = field(city=5)
    join_units(fx, 37, 38, 70)
    return fx, battle_units.lead_unit_0805dd80, (37, 70, 1)


@case(0x0805E2E0)
def lose_food() -> Any:
    return field(army=3), battle_units.lose_food_0805e2e0, (16, 0, 1)


@case(0x0805E080)
def into_hands() -> Any:
    return field(army=3), battle_units.into_hands_0805e080, (179, 0)


@case(0x0805E0B4)
def members_taken() -> Any:
    fx = field(city=5)
    join_units(fx, 37, 38, 70)
    return fx, battle_units.members_taken_0805e0b4, (37, 3)


@case(0x08022EE4)
def nobody_to_talk_to_in_a_unit() -> Any:
    """The unit 187 has 0xFFFF for its leader: 0x080243C8 finds nobody in it, and its worth is 0."""
    fx = field(army=1, chosen=30)
    commands._gba_battle_supply_put_0803d800(fx.state, 0, 0x2A, 200)
    battle_records.put(fx.state, 187, 0x10, NONE)
    return fx, battle_loop.persuades_08022ee4, (30,)


@case(0x0802A674)
def fire_in_the_lowest_odd_cell() -> Any:
    """The lower half of the cell (5, 10) lies behind the tile map ``0x02039BC0``."""
    return field(), battle_contact.gba_battle_ordinary_fire_ignite_0802a674, (5, 10)


@case(0x0805E3FC)
def ruler_taken() -> Any:
    return field(army=3), battle_units.ruler_taken_0805e3fc, (187, 0, 1, 1)


@case(0x0805E6D0)
def officer_taken_with_unit() -> Any:
    fx = field(city=5)
    join_units(fx, 37, 38, 70)
    strength(fx, 37, 0)
    return fx, battle_units.officer_taken_0805e6d0, (37, 3, 1, 0)


@case(0x0805E788)
def taken_heir_goes_on() -> Any:
    fx = field(city=5)
    join_units(fx, 37, 38, 70)
    return fx, battle_units.taken_0805e788, (37, 3, 1, 1)


@case(0x0805EED8)
def officer_dies() -> Any:
    return field(), battle_units.officer_dies_0805eed8, (37, 187)


@case(0x0805F198)
def killed_officer() -> Any:
    fx = field(city=4)
    join_units(fx, 37, 38)
    return fx, battle_units.killed_0805f198, (37, 187)


@case(0x0805F198)
def killed_ruler() -> Any:
    return field(army=3), battle_units.killed_0805f198, (187, 30)


# ---- battle_ending

@case(0x0805C194)
def spend() -> Any:
    return field(), battle_records.spend_all_0805c194, (30,)


@case(0x0805C194)
def spend_who_never_stood_in_a_battle() -> Any:
    """The head of his unit is 0xFFFF: the readiness and the mark 0x80 go into the record 0xFFFF, which is officer 399."""
    fx = field()
    battle_records.put(fx.state, 77, 0x10, NONE)
    return record_0xffff(fx, 9, 5), battle_records.spend_all_0805c194, (77,)


@case(0x0803E078)
def occupy_two_cells() -> Any:
    fx = field(castle=True)
    kind(fx, 187, 6)
    return fx, battle_records.occupy_0803e078, (187, True)


@case(0x0805CF0C)
def off_the_map() -> Any:
    return field(), battle_units.off_the_map_0805cf0c, (30,)


@case(0x08041028)
def map_sweep() -> Any:
    fx = field()
    low_cell(fx, 9, 4, 0x0F)
    low_cell(fx, 9, 5, 0x0F)
    return fx, battle_ending.map_sweep_08041028, ()


@case(0x08035E50)
def draw_cell_on_a_lake() -> Any:
    fx = field()
    state = fx.state
    battle_records.put_city(state, 0x0C, bytes((0x13,)))
    battle_records.burn_0803e968(fx.state, 9, 4, True)
    return fx, battle_init.draw_cell_08035e50, (9, 4)


@case(0x0805815C)
def order_to_leave_chief() -> Any:
    return field(army=3), battle_ending.order_to_leave_0805815c, (187,)


@case(0x0805815C)
def order_to_leave_unit() -> Any:
    return field(army=3), battle_ending.order_to_leave_0805815c, (16,)


def helpers(units: int) -> Any:
    """Behind the walls a player's helpers of mode 1, ``units`` of them on the map."""
    fx = field(city=5, castle=True, human=(0,))
    for officer, _unit in fx.attackers[5 - units:]:
        change_mode(fx, officer.id, 1)
    return fx, battle_ending._helpers_decide_0804fe00, (1,)


@case(0x0804FE00)
def three_helpers_leave() -> Any:
    return helpers(3)


@case(0x0804FE00)
def four_helpers_stay() -> Any:
    """The end of the list of four units stands in the variable of the loop: nobody is sent home."""
    return helpers(4)


@case(0x0804FE00)
def fifth_helper_leaves() -> Any:
    """The fifth unit of the list stands in the variable of the loop: the others stay."""
    return helpers(5)


@case(0x08058BAC)
def city_given_up() -> Any:
    return field(), battle_ending.city_given_up_08058bac, (30,)


def flight(x: int, y: int, martial: int, intelligence: int) -> Any:
    """Officer 16 leaves his cell for city 23; the first roll is 38 of 100."""
    fx = stand_at(field(), (16, x, y))
    ability(fx, 16, martial=martial, intelligence=intelligence)
    return fx, battle_ending._flee_0805746c, (16, 23, False)


@case(0x0805746C)
def flight_from_two_cells() -> Any:
    """60 less for an enemy two cells away: 38 of 100, he is taken."""
    return flight(9, 4, 40, 36)


@case(0x0805746C)
def flight_from_three_cells() -> Any:
    """40 less for an enemy three cells away: 38 of 100, he is taken."""
    return flight(10, 4, 32, 28)


@case(0x0805746C)
def flight_from_afar() -> Any:
    """20 less from four cells on: 39 of 100, he gets away."""
    return flight(12, 4, 24, 22)


@case(0x0805746C)
def flight_after_the_fight() -> Any:
    """The reason 6 at 0x0200F450+6: everybody gets away, nothing is drawn."""
    fx, function, args = flight(8, 4, 1, 1)
    battle_byte(fx, 6, 6)
    return fx, function, args


@case(0x08058E88)
def side_leaves() -> Any:
    return field(army=3), battle_ending.side_leaves_08058e88, (3,)


@case(0x0804E304)
def no_result_line() -> Any:
    return field(), battle_ending.no_result_line_0804e304, ()


@case(0x0805ECA4)
def back_to_the_castle() -> Any:
    return field(), battle_ending.back_to_the_castle_0805eca4, (37, False)


@case(0x0805ECA4)
def back_to_the_castle_named_by_a_member() -> Any:
    """The leader is looked for again when the members are at home, and 38 leads nobody then: 30 stays."""
    fx = field()
    join_units(fx, 30, 38)
    return fx, battle_ending.back_to_the_castle_0805eca4, (38, True)


@case(0x0803F8D0)
def direction_between_two_units_beside_the_map() -> Any:
    """Both stand at (0xFF, 0xFF), and the same cell has the direction 0."""
    return lift(field(), 30, 187), battle_records.direction_0803f8d0, (30, 187)


@case(0x0802F06C)
def no_bridge_on_another_ground() -> Any:
    return field(), battle_move.bridge_free_0802f06c, (0, 0)


@case(0x08057008)
def into_the_city() -> Any:
    return field(), battle_ending.into_the_city_08057008, (30,)


@case(0x08058EE8)
def retreat_agreed() -> Any:
    return field(army=3, chosen=16, human=(1,)), battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def retreat_refused() -> Any:
    return field(army=3, chosen=16, human=(1,)), battle_ending.retreat_08058ee8, ()


@case(0x0805A528)
def negotiate() -> Any:
    return field(chosen=30, human=(0,)), battle_ending.negotiate_0805a528, ()


@case(0x0804D124)
def fights_on() -> Any:
    return field(), battle_ending.fights_on_0804d124, ()


@case(0x0804D124)
def fights_on_by_player() -> Any:
    return field(human=(0,)), battle_ending.fights_on_0804d124, ()


@case(0x0804D124)
def gives_the_city_up_by_player() -> Any:
    return field(human=(0,)), battle_ending.fights_on_0804d124, ()


@case(0x0804D124)
def fights_on_without_a_way_out() -> Any:
    fx = field()
    for city in (21, 24):
        commands._gba_transfer_city_080ac004(fx.state, city, 7)
    return fx, battle_ending.fights_on_0804d124, ()


def beaten_garrison() -> Any:
    """300 men behind the walls of city 22 against 18000."""
    fx = stores(field(), 0)
    strength(fx, 30, 200)
    strength(fx, 37, 100)
    strength(fx, 187, 9000)
    strength(fx, 16, 9000)
    return fx


@case(0x0804D124)
def beaten_garrison_gives_the_city_up() -> Any:
    return beaten_garrison(), battle_ending.fights_on_0804d124, ()


@case(0x0804D124)
def beaten_garrison_fights_on() -> Any:
    return beaten_garrison(), battle_ending.fights_on_0804d124, ()


@case(0x080506E4)
def gate_broken_city_given_up() -> Any:
    fx = field(castle=True, human=(0,))
    battle_byte(fx, 6, 4)
    return fx, battle_ending.gate_broken_080506e4, ()


@case(0x080506E4)
def gate_broken_last_fight() -> Any:
    fx = field(city=3, army=3, castle=True)
    battle_byte(fx, 6, 4)
    return fx, battle_ending.gate_broken_080506e4, ()


def broken_gate(*human: int) -> Any:
    """The gate of city 22 is broken (``0x0200F450`` +6 = 4), a strong garrison of five units against a ram, a catapult and two more."""
    fx = field(city=5, army=4, castle=True, human=human)
    for officer in (30, 37, 38, 70, 102):
        strength(fx, officer, 6000)
    for officer, engine in ((16, 5), (179, 6)):
        kind(fx, officer, engine)
        state = fx.state
        battle_records.occupy_0803e078(state, officer, True)  # it stands on two cells
    battle_byte(fx, 6, 4)
    return fx


@case(0x080506E4)
def last_fight_of_the_soldiers() -> Any:
    return broken_gate(1), battle_ending.gate_broken_080506e4, ()


@case(0x080506E4)
def last_fight_of_the_officers() -> Any:
    return broken_gate(1), battle_ending.gate_broken_080506e4, ()


@case(0x080506E4)
def last_fight_of_two_players() -> Any:
    return broken_gate(0, 1), battle_ending.gate_broken_080506e4, ()


@case(0x080506E4)
def last_fight_between_computers() -> Any:
    return broken_gate(), battle_ending.gate_broken_080506e4, ()


@case(0x080506B4)
def garrison_fights_once_more() -> Any:
    return broken_gate(), battle_ending._last_fight_080506b4, ()


@case(0x080506B4)
def weak_garrison_fights_once_more() -> Any:
    fx = field(castle=True)
    return fx, battle_ending._last_fight_080506b4, ()


def dull_garrison() -> Any:
    """Two weak units against 20000 men, led by an officer without wit: a quarter of the cases fight on."""
    fx = field(castle=True)
    ability(fx, 30, intelligence=1, martial=40)
    ability(fx, 37, martial=40)
    strength(fx, 30, 200)
    strength(fx, 37, 200)
    strength(fx, 187, 10000)
    strength(fx, 16, 10000)
    return fx


@case(0x080506B4)
def dull_garrison_fights_once_more() -> Any:
    return dull_garrison(), battle_ending._last_fight_080506b4, ()


@case(0x080506B4)
def dull_garrison_gives_the_city_up() -> Any:
    return dull_garrison(), battle_ending._last_fight_080506b4, ()


@case(0x080506B4)
def player_fights_once_more() -> Any:
    return field(castle=True, human=(0,)), battle_ending._last_fight_080506b4, ()


@case(0x080506B4)
def player_gives_the_city_up() -> Any:
    return field(castle=True, human=(0,)), battle_ending._last_fight_080506b4, ()


@case(0x0804EAB8)
def soldiers_decide() -> Any:
    return field(army=4, castle=True), battle_ending._soldiers_decide_0804eab8, ()


@case(0x0804EC48)
def five_fights_wanted() -> Any:
    return broken_gate(), battle_ending._fights_0804ec48, (5, 5)


@case(0x0804EC48)
def three_fights_wanted() -> Any:
    fx = broken_gate()
    ability(fx, 187, martial=70)
    ability(fx, 16, martial=100)
    return fx, battle_ending._fights_0804ec48, (4, 9)


@case(0x0804F52C)
def fighters_of_a_clever_commander() -> Any:
    return broken_gate(), battle_ending._fighters_0804f52c, (3, 3)


@case(0x0804F52C)
def fighters_of_a_dull_commander() -> Any:
    fx = broken_gate()
    ability(fx, 187, intelligence=40, leadership=50)
    return fx, battle_ending._fighters_0804f52c, (3, 3)


def garrison_inside() -> Any:
    """Ten officers of a player wait in the castle, on two pages of the list."""
    fx = field(city=5, castle=True, human=(0,))
    battle_ending._garrison_goes_inside_0804eb38(fx.state)
    return fx


@case(0x0804F52C)
def fighters_from_the_second_page() -> Any:
    """The list opens at the page 1 that is in ``0x0201C7E4``, and 0x0804EFCC empties the cell behind it: nobody turns a page."""
    fx = garrison_inside()
    fx.state.gba_half_0201c7e4 = 1
    return fx, battle_ending._fighters_0804f52c, (0, 3)


@case(0x0804F52C)
def fighters_named_twice() -> Any:
    """The player turns to page 1 and takes his choice back: the list still stands there, and the cell stays empty."""
    return garrison_inside(), battle_ending._fighters_0804f52c, (0, 3)


@case(0x0804EB38)
def garrison_goes_inside() -> Any:
    fx = field(city=3, castle=True)
    state = fx.state
    battle_records.put(state, 30, 0x1A, battle_records.half(state, 30, 0x1A) | 0x20)
    return fx, battle_ending._garrison_goes_inside_0804eb38, ()


@case(0x0804CE8C)
def loser_helpers_leave() -> Any:
    fx = field(army=3)
    change_mode(fx, 179, 4)
    battle_byte(fx, 5, 0)
    return fx, battle_ending.loser_helpers_leave_0804ce8c, ()


@case(0x0804CE8C)
def loser_helpers_of_the_city_leave() -> Any:
    fx = field(city=3)
    change_mode(fx, 38, 1)
    battle_byte(fx, 5, 1)
    return fx, battle_ending.loser_helpers_leave_0804ce8c, ()


@case(0x0804CE8C)
def helpers_stay_without_a_winner() -> Any:
    fx = field(city=3, army=3)
    change_mode(fx, 38, 1)
    change_mode(fx, 179, 4)
    battle_byte(fx, 5, 0xFF)
    return fx, battle_ending.loser_helpers_leave_0804ce8c, ()


@case(0x0804CEB4)
def result_line() -> Any:
    fx = field(human=(1,))
    battle_byte(fx, 5, 1)
    battle_byte(fx, 6, 3)
    return fx, battle_ending.result_line_0804ceb4, ()


def ended(winner: int, reason: int, *human: int) -> Any:
    fx = field(human=human)
    battle_byte(fx, 5, winner)
    battle_byte(fx, 6, reason)
    return fx, battle_ending.result_line_0804ceb4, ()


@case(0x0804CEB4)
def result_line_ruler_beaten() -> Any:
    return ended(0, 0, 0)


@case(0x0804CEB4)
def result_line_of_the_computer() -> Any:
    return ended(1, 0)


@case(0x0804CEB4)
def result_line_commander_beaten() -> Any:
    return ended(0, 1, 0)


@case(0x0804CEB4)
def result_line_commander_lost() -> Any:
    return ended(1, 1, 0)


@case(0x0804CEB4)
def result_line_retreat() -> Any:
    return ended(0, 2, 0)


@case(0x0804CEB4)
def result_line_gate() -> Any:
    return ended(1, 4, 1)


@case(0x0804CEB4)
def result_line_last_fight() -> Any:
    return ended(1, 5, 1)


@case(0x0804CEB4)
def result_line_last_fight_without_a_winner() -> Any:
    return ended(0xFF, 5, 1)


@case(0x08035E50)
def draw_cell_while_the_map_is_hidden() -> Any:
    fx, function, args = draw_cell_on_a_lake()
    battle_init.show_map(fx.state, 0)
    return fx, function, args


@case(0x08058E88)
def mode_retreats() -> Any:
    return field(army=3), battle_ending.side_leaves_08058e88, (3,)


@case(0x08057008)
def into_the_city_refused() -> Any:
    return field(chosen=37, human=(0,)), battle_ending.into_the_city_08057008, (37,)


@case(0x08057008)
def into_the_city_with_everybody() -> Any:
    fx = field(city=4, human=(0,), chosen=30)
    join_units(fx, 37, 38)
    return fx, battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def besieged_unit_goes_inside() -> Any:
    return field(castle=True, chosen=37, human=(0,)), battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def besieged_unit_goes_away() -> Any:
    return field(castle=True, chosen=37, human=(0,)), battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def besieged_unit_stays() -> Any:
    return field(castle=True, chosen=37, human=(0,)), battle_ending.retreat_08058ee8, ()


def prisoner_in_the_city(fx: Any, officer: int) -> Any:
    """An officer of the other force is held in city 22, runtime-A +0x11 bit 0x40 (``0x0800A9E4`` selector 0x80)."""
    state = fx.state
    commands._gba_move_officer_08009d94(state, officer, 22)
    commands._gba_a_put(state, officer, 0x11, commands._gba_a_byte(state, officer, 0x11) & ~0x80 | 0x40)
    return fx


@case(0x08058EE8)
def besieged_city_given_up() -> Any:
    fx = prisoner_in_the_city(field(castle=True, chosen=30, human=(0,)), 180)
    return fx, battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def besieged_city_kept() -> Any:
    return field(castle=True, chosen=30, human=(0,)), battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def residents_sent_away() -> Any:
    return field(castle=True, chosen=30, human=(0,)), battle_ending.retreat_08058ee8, ()


@case(0x08058EE8)
def residents_stay() -> Any:
    return field(castle=True, chosen=30, human=(0,)), battle_ending.retreat_08058ee8, ()


@case(0x08058BAC)
def city_without_an_army_given_up() -> Any:
    return prisoner_in_the_city(field(castle=True), 180), battle_ending.city_given_up_08058bac, (NONE,)


def cities_of(fx: Any, **owners: int) -> Any:
    """Who owns some cities, ``city21=7``: the byte +0x18 of their records."""
    for city, force in owners.items():
        commands._gba_set_city_field(fx.state, int(city[4:]), 0x18, force)
    return fx


def weak_garrison(human: int, chosen: int) -> Any:
    """200 men in the castle of city 22 against 18000; their ruler 186 is in city 5, no neighbour city is open."""
    fx = cities_of(field(army=3, castle=True, human=(human,), chosen=chosen), city5=1, city21=7, city24=7)
    commands._gba_move_officer_08009d94(fx.state, 186, 5)
    for officer, men in ((30, 100), (37, 100), (187, 6000), (16, 6000), (179, 6000)):
        strength(fx, officer, men)
    return fx


@case(0x0805A528)
def surrender_no_envoy() -> Any:
    return weak_garrison(1, 187), battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def surrender_refused() -> Any:
    return weak_garrison(1, 187), battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def surrender_agreed() -> Any:
    return weak_garrison(1, 187), battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def city_opened_for_the_army() -> Any:
    fx = prisoner_in_the_city(cities_of(weak_garrison(1, 187), city21=1), 180)
    return fx, battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def city_offered_to_the_army() -> Any:
    fx = cities_of(field(castle=True, chosen=30, human=(0,)), city21=1, city24=1)
    return fx, battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def peace_without_a_price() -> Any:
    return field(castle=True, chosen=30, human=(0,)), battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def peace_bought() -> Any:
    return field(castle=True, chosen=30, human=(0,)), battle_ending.negotiate_0805a528, ()


@case(0x0805A528)
def peace_refused() -> Any:
    return field(castle=True, chosen=30, human=(0,)), battle_ending.negotiate_0805a528, ()


# ---- battle_opening

@case(0x0804AA38)
def enter() -> Any:
    return unopened(3, 3), battle_opening.enter_0804aa38, ()


@case(0x0804AA38)
def enter_castle() -> Any:
    return unopened(3, 3, castle=True), battle_opening.enter_0804aa38, ()


@case(0x0804AA38)
def enter_with_a_player() -> Any:
    return unopened(1, 2, human=(1,)), battle_opening.enter_0804aa38, ()


@case(0x0804AA38)
def enter_on_an_old_grid() -> Any:
    """Until ``0x08047578`` empties it, the grid names the units of the battle before; they do not belong to this one."""
    fx = unopened(3, 3)
    state = fx.state
    battle_records.put(state, 10, 0x1A, 0x0108)
    battle_scene.close_battle(fx.state)
    fx.state.write(0x0200F466 + 2 * 24, (10).to_bytes(2, "little"))
    fx.battle = battle_scene.open_battle(fx.state)
    return fx, battle_opening.enter_0804aa38, ()


def of_last_month(fx: Any) -> Any:
    """The battle of ``fx`` waits in its city (``0x080414B0``, the bit 0x0100 of the halfword +0x56) and is opened again; two units were led
    by the computer."""
    state = fx.state
    city = battle_records.city_0200f457(state)
    commands._gba_save_city_work_080414b0(state, city)
    commands._gba_city_put(state, city, 0x56, 0x0100, 2)
    for officer in (30, 187):
        battle_records.mark(state, officer, 0x10, True)
    return fx, battle_opening.enter_0804aa38, ()


@case(0x0804AA38)
def enter_a_battle_of_last_month() -> Any:
    """``0x0805CEFC``: every unit waits for its own player again."""
    return of_last_month(field(3, 3, human=(0, 1)))


@case(0x0804AA38)
def enter_a_siege_of_last_month() -> Any:
    """The besieged side has what the city has now, and the bridges are down."""
    fx, function, args = of_last_month(field(3, 3, castle=True, human=(0,)))
    commands._gba_set_city_field(fx.state, battle_records.city_0200f457(fx.state), 0x12, 1234)
    commands._gba_set_city_field(fx.state, battle_records.city_0200f457(fx.state), 0x14, 23456)
    return fx, function, args


@case(0x08040AC0)
def members_everyone() -> Any:
    fx = unopened(3)
    join_units(fx, 37, 38)
    return fx, battle_records.officers_08040ac0, (0, True)


@case(0x08040AC0)
def members_on_the_map() -> Any:
    fx = field(3)
    join_units(fx, 37, 38)
    return fx, battle_records.officers_08040ac0, (0, False)


@case(0x0803DD7C)
def start_cells_army() -> Any:
    return lift(field(), 187), battle_opening.start_cells_0803dd7c, (187,)


@case(0x0803DD7C)
def start_cells_garrison() -> Any:
    return lift(field(3), 30, 37), battle_opening.start_cells_0803dd7c, (30,)


@case(0x0803DD7C)
def start_cells_in_the_castle() -> Any:
    return lift(field(3, castle=True), 30, 37), battle_opening.start_cells_0803dd7c, (30,)


@case(0x0804787C)
def place_unit() -> Any:
    return lift(field(human=(1,)), 187), battle_opening.place_unit_0804787c, (187, 1)


@case(0x0804822C)
def deploy_side() -> Any:
    return lift(field(3), 30, 37, 38), battle_opening.deploy_side_0804822c, (0,)


@case(0x0804822C)
def deploy_side_by_player() -> Any:
    return lift(field(army=2, human=(1,)), 187, 16), battle_opening.deploy_side_0804822c, (1,)


@case(0x0804802C)
def food_keeper() -> Any:
    return field(army=3, human=(1,)), battle_opening.food_keeper_0804802c, (1,)


@case(0x08049100)
def late_units() -> Any:
    return lift(field(army=3), 179), battle_opening.late_units_08049100, (1,)


def strategist(fx: Any, officer: int) -> Any:
    """He is his force's strategist, role 2, and never fails: intelligence 100."""
    ability(fx, officer, intelligence=100)
    commands._gba_a_put(fx.state, officer, 0x10, commands._gba_a_byte(fx.state, officer, 0x10) & 0xF0 | 2)
    return fx


@case(0x08048C60)
def traps_pits() -> Any:
    return strategist(field(), 37), battle_opening.traps_08048c60, (0,)


@case(0x08048C60)
def traps_brushwood() -> Any:
    return strategist(field(), 37), battle_opening.traps_08048c60, (1,)


@case(0x08048898)
def pits() -> Any:
    return field(human=(0,)), battle_opening.pits_08048898, (30,)


@case(0x08048BC4)
def brushwood() -> Any:
    return field(human=(0,)), battle_opening.brushwood_08048bc4, (30,)


@case(0x0804900C)
def search() -> Any:
    fx = strategist(field(human=(1,)), 187)
    battle_opening.dig_by_rule_080485b0(fx.state, 5)
    return fx, battle_opening.search_0804900c, ()


@case(0x080485B0)
def dig_by_rule() -> Any:
    return field(), battle_opening.dig_by_rule_080485b0, (3,)


@case(0x0804A894)
def castle() -> Any:
    return stores(field(3, 3), 200, 90), battle_opening.castle_0804a894, ()


@case(0x0804A894)
def castle_with_players() -> Any:
    return stores(field(human=(0, 1)), 90, 40), battle_opening.castle_0804a894, ()


@case(0x08049778)
def garrison() -> Any:
    return stores(unopened(castle=True), 200, 90), battle_opening.garrison_08049778, ()


@case(0x0804A0C4)
def regroup() -> Any:
    fx = field(army=3)
    strength(fx, 16, 900)
    return fx, battle_opening.regroup_0804a0c4, ()


@case(0x0804A720)
def engines() -> Any:
    fx = field(army=3)
    battle_records.put_city(fx.state, 0x3C, b"\x02\x01\x01\x01")
    return fx, battle_opening.engines_0804a720, ()


@case(0x08049394)
def garrison_by_player() -> Any:
    return stores(unopened(castle=True, human=(0,)), 90, 40), battle_opening.garrison_by_player_08049394, ()


@case(0x08049394)
def garrison_of_an_empty_city() -> Any:
    """Nobody is left in the city: the list shows what stood in ``0x020106A8`` before, here a unit of the enemy, which then stands in two rings."""
    fx = stores(unopened(castle=True, human=(0,)), 90, 40)
    city = bytes(fx.battle.gba_current_battle_work_raw)[7]
    for officer in commands._gba_city_selector_ids_0800a9e4(fx.state, city, 0x10):
        commands._gba_leave_posts_080097ac(fx.state, city, officer)
    commands._gba_write_candidate_ids_020106a8(fx.state, [NONE, fx.defenders[0][0].id])
    return fx, battle_opening.garrison_by_player_08049394, ()


@case(0x08049CB4)
def regroup_by_player() -> Any:
    return field(human=(1,)), battle_opening.regroup_by_player_08049cb4, ()


@case(0x0805ED5C)
def prisoner_without_a_side() -> Any:
    """His ring is the one of the mode 0xFF, the officer on the cell (14, 9) here; his mark goes into the record of the officer 399."""
    fx = field()
    state = fx.state
    commands._gba_battle_put_0200f450(fx.state, 0x19A, (187).to_bytes(2, "little"))
    commands._gba_relist_0805c71c(state, 179, 3)
    battle_records.put(state, 179, 0x10, NONE)
    battle_records.put(state, 179, 0x1A, 0)
    commands._gba_a_put(fx.state, 399, 0x0A, 1)
    return fx, commands._gba_rejoin_0805ed5c, (3, 179)


@case(0x0804BAC4)
def sortie() -> Any:
    return stores(field(chosen=30, human=(0,)), 90, 40), battle_opening.sortie_0804bac4, ()


def whole_side(state: Any, mode: int) -> int:
    """``0x0804C818`` for a side led by a player: his orders, then the units handed over."""
    commands._gba_battle_put_0200f450(state, 2, bytes((mode,)))
    return battle_loop.mode_acts_0804c818(state)


def by_lot(function: Callable[..., Any], *args: Any, led: bool = False, castle: bool | None = None) -> Callable[[int], Any]:
    """A maker of cases: the function on the battle of a number; an argument that is a function takes ``(fx, chosen officer)``."""
    def make(number: int) -> Any:
        fx = drawn(number, led=led, castle=castle)
        chosen = fx.battle.current_selected_officer_id
        return fx, function, tuple(arg(fx, chosen) if callable(arg) else arg for arg in args)
    return make


def itself(_fx: Any, chosen: int) -> int:
    return chosen


def its_mode(fx: Any, chosen: int) -> int:
    return commands._gba_unit_mode_0805bc24(fx.state, chosen)


def other_mode(fx: Any, chosen: int) -> int:
    return 0 if its_mode(fx, chosen) > 2 else 3


def of_side(side: int) -> Callable[[Any, int], int]:
    """Any officer of a side."""
    return lambda fx, _chosen: fx.lots.one(*[officer for mode in range(3 * side, 3 * side + 3) for root in commands._gba_battle_ring(fx.state, mode)
                                             for officer in battle_records.crew(fx.state, root)])


def by_other_lot(maker: Callable[[int], Any], change: Callable[[Any], None]) -> Callable[[int], Any]:
    """The cases of a maker after one more change of the battle."""
    def make(number: int) -> Any:
        fx, function, args = maker(number)
        change(fx)
        return fx, function, args
    return make


def some_are_taken(fx: Any) -> None:
    """Some units have lost and their officers are prisoners; each side keeps one unit."""
    for side in (0, 1):
        roots = [root for mode in range(3 * side, 3 * side + 3) for root in commands._gba_battle_ring(fx.state, mode)]
        for root in roots[1:]:
            if fx.lots.percent(40):
                battle_units.taken_0805e788(fx.state, root, 3 - 3 * side, 0, 0)


def other_minds(fx: Any) -> None:
    """The two commanders have any character (profile +0x1A..+0x1D), their forces any relation; a ruler may fight on a side (``0x0803FD2C``)."""
    leaders = [battle_records.primary_08040110(fx.state, side) for side in (0, 1)]
    for leader in leaders:
        person = fx.state.get_officer(leader)
        raw = bytearray(person.gba_profile_raw_record)
        raw[0x1A:0x1E] = bytes(fx.lots.below(256) for _ in range(4))
        fixture._store_profile(person, bytes(raw))
    forces = [fx.state.get_officer(leader).force_id for leader in leaders]
    commands._gba_sub_relation_08060bb4(fx.state, *forces, 100)
    commands._gba_add_relation_08060b68(fx.state, *forces, fx.lots.below(101))
    marks = battle_records.city_work(fx.state)[0x12] & ~0x30 | 0x10 * fx.lots.percent(15) | 0x20 * fx.lots.percent(15)
    battle_records.put_city(fx.state, 0x12, bytes((marks,)))
    if fx.lots.percent(40):
        with commands.gba_player_console(lambda _detail: 0):
            some_are_taken(fx)


def traps(fx: Any) -> None:
    """The garrison has laid brushwood or up to five pits (``0x0803E63C``: in a field without a lake), the army suspects some of them."""
    cells = [cell for cell in range(220) if battle_opening._trap_cell_0803e63c(fx.state, cell)]
    if not cells:
        return
    if fx.lots.percent(50):
        cell = fx.lots.one(*cells)
        battle_records.lay_brushwood_0803e5d0(fx.state, cell % 20, cell // 20, True)
        return
    for _ in range(1 + fx.lots.below(5)):
        cell = fx.lots.one(*cells)
        battle_records.put_pit_0803e3fc(fx.state, cell % 20, cell // 20, True)
        if fx.lots.percent(40):
            battle_records.suspect_0803e770(fx.state, cell % 20, cell // 20, True)


def a_fire(number: int) -> Any:
    """The chosen unit sets fire to a cell of the map, one time in two to the brushwood."""
    fx = drawn(number)
    traps(fx)
    x, y = battle_records.brushwood_cell_0803e4c4(fx.state)
    if x == 0xFF or fx.lots.percent(50):
        x, y = fx.lots.one(*[(cell % 20, cell // 20) for cell in range(200) if battle_records.low_codes(fx.state)[cell] not in (0, 0x0C, 0x0D)])
    return fx, battle_orders.set_fire_08054f10, (fx.battle.current_selected_officer_id, x, y)


def carries_the_food(fx: Any) -> None:
    """The commander of the garrison also has the supplies, runtime-B +0x1A bit 0x40."""
    for mode in range(3):
        for root in commands._gba_battle_ring(fx.state, mode):
            battle_records.mark(fx.state, root, 0x40, battle_records.primary_08040110(fx.state, 0) == root)


def empty_city(fx: Any) -> None:
    """Nobody without a unit is in the city of the battle (``0x0800A9E4`` selector 0x10)."""
    for officer in battle_ending._in_the_city(fx.state, 0x10):
        commands._gba_move_officer_08009d94(fx.state, officer, 5)


def able(fx: Any) -> None:
    """All officers fight well: a martial of 80 to 100."""
    for officer, _unit in (*fx.attackers, *fx.defenders):
        ability(fx, officer.id, martial=80 + fx.lots.below(21))


def duels(number: int) -> Any:
    """``0x0804EC48`` for up to ten officers on a side, with any martial."""
    fx = field(city=2 + number % 4, army=3 + number % 2, castle=True)
    fx.lots = Lots(number)
    if number % 4 > 1:
        for officer, _unit in fx.attackers[1:]:
            change_mode(fx, officer.id, 3)
    people = battle_records.officers_08040ac0(fx.state, 3, False), battle_ending._in_the_city(fx.state, 0x10)
    low = [30 + fx.lots.below(60) for _side in people]
    for officers, least in zip(people, low):
        for officer in officers:
            ability(fx, officer, martial=min(100, least + fx.lots.below(fx.lots.one(10, 40))))
    return fx, battle_ending._fights_0804ec48, tuple(len(officers) for officers in people)


def skilled(fx: Any) -> None:
    """Everybody knows every skill, runtime-A +0x0C bits 12 to 31."""
    for officer, _unit in (*fx.attackers, *fx.defenders):
        commands._gba_add_skills_080079a4(fx.state, officer.id, 0xFFFFF000)


def dull(fx: Any) -> None:
    """Everybody knows every skill and has no wit."""
    for officer, _unit in (*fx.attackers, *fx.defenders):
        ability(fx, officer.id, intelligence=1)
    skilled(fx)


def moved(fx: Any, cells: list[int], percent: int) -> None:
    """Some units of the map stand on other cells, those of ``cells``."""
    state = fx.state
    for root in [root for mode in range(6) for root in commands._gba_battle_ring(state, mode)]:
        free = [cell for cell in cells if battle_records.occupant_0803df98(state, cell % 20, cell // 20) == NONE]
        if battle_records.half(state, root, 0x1A) & 8 and free and fx.lots.percent(percent) and not battle_records.siege_0805bb6c(state, root):
            cell = fx.lots.one(*free)
            stand(fx.state, root, cell % 20, cell // 20)


def on_a_pass(fx: Any) -> None:
    """A field map 0x16 to 0x1C with units on both sides of its wall, the cells of height 1 and 5."""
    battle_records.put_city(fx.state, 0x0C, bytes((0x16 + fx.lots.below(7),)))
    commands._gba_store_terrain_layers_08047140(fx.state)
    low, high = battle_records.low_codes(fx.state), fx.battle.terrain_high_layer
    state = fx.state
    for root in [root for mode in range(6) for root in commands._gba_battle_ring(state, mode)]:  # their old cells belong to another map
        if battle_records.half(state, root, 0x1A) & 8:
            battle_records.occupy_0803e078(state, root, False)
            battle_records.put(state, root, 0x0A, NONE)
    ground = [cell for cell in range(200) if low[cell] not in (0, 0x0C, 0x0D)]
    moved(fx, [cell for cell in ground if high[cell] in (1, 5)], 60)
    for root in [root for mode in range(6) for root in commands._gba_battle_ring(state, mode) if battle_records.half(state, root, 0x1A) & 8 and battle_records.cell_0805a780(state, root) == (0xFF, 0xFF)]:
        cell = fx.lots.one(*[cell for cell in ground if battle_records.occupant_0803df98(state, cell % 20, cell // 20) == NONE and battle_records.occupant_0803df98(state, *battle_records.second_cell(state, cell % 20, cell // 20)[:2]) == NONE])
        battle_records.put(state, root, 0x0A, cell % 20, 1)
        battle_records.put(state, root, 0x0B, cell // 20, 1)
        battle_records.occupy_0803e078(state, root, True)


def bridges(fx: Any) -> None:
    """Some drawbridges of a castle are down (low code 0x0F) and units stand on them."""
    low = battle_records.low_codes(fx.state)
    for x in range(20):
        if fx.lots.percent(60):
            for cell in range(x, 220, 20):
                if low[cell] == 0x0C:
                    low[cell] = 0x0F
    moved(fx, [cell for cell in range(200) if low[cell] == 0x0F], 40)


def on_a_wall(fx: Any) -> None:
    """A pass map with many units on its wall, the low code 10."""
    on_a_pass(fx)
    low = battle_records.low_codes(fx.state)
    moved(fx, [cell for cell in range(200) if low[cell] == 0x0A], 80)


def in_the_fire(fx: Any) -> None:
    """The chosen unit has a few men left and stands in the fire, with fires around."""
    state = fx.state
    chosen = fx.battle.current_selected_officer_id
    battle_records.put(state, chosen, 0x12, 1 + fx.lots.below(3))
    x, y = battle_records.cell_0805a780(fx.state, chosen)
    if x != 0xFF:
        battle_records.burn_0803e968(fx.state, x, y, True)
        for direction in range(1, 7):
            near_x, near_y, _layer = battle_records.step_0803f7b8(state, x, y, direction)
            if fx.lots.percent(70):
                battle_records.burn_0803e968(fx.state, near_x, near_y, True)


def no_main_army(fx: Any) -> None:
    """All units of the enemy's main army fight as helpers: its ring, mode 0 or 3, is empty."""
    state = fx.state
    mode = 0 if battle_records.side_0805bd18(state, fx.battle.current_selected_officer_id) else 3
    for root in commands._gba_battle_ring(state, mode):
        change_mode(fx, root, mode + 1 + fx.lots.below(2))


def a_fall(number: int) -> Any:
    """The chosen unit steps from a cell beside it into a pit."""
    fx = drawn(number, led=True, castle=False)
    chosen = fx.battle.current_selected_officer_id
    pits = [cell for cell in range(220) if battle_opening._trap_cell_0803e63c(fx.state, cell)]
    state = fx.state
    ways = [(cell, near_x, near_y) for cell in pits for direction in range(1, 7) for near_x, near_y, layer in (battle_records.step_0803f7b8(state, cell % 20, cell // 20, direction),)
            if battle_records.occupant_0803df98(state, cell % 20, cell // 20) == NONE and layer not in (0, 0x0C, 0x0D) and battle_records.occupant_0803df98(state, near_x, near_y) == NONE and cell != near_x + 20 * near_y]
    if not ways or battle_records.siege_0805bb6c(state, chosen):
        return None
    pit, x, y = fx.lots.one(*ways)
    battle_records.occupy_0803e078(state, chosen, False)
    battle_records.put(state, chosen, 0x0A, x, 1)
    battle_records.put(state, chosen, 0x0B, y, 1)
    battle_records.put(state, chosen, 0x16, 12, 1)
    battle_records.occupy_0803e078(state, chosen, True)
    battle_records.put_pit_0803e3fc(fx.state, pit % 20, pit // 20, True)
    return fx, battle_player.move_0803090c, (pit % 20, pit // 20)


def a_duel(number: int) -> Any:
    """``0x08046C14`` for two good fighters, some of them wounded, with the profile keys that count in a duel."""
    fx = field(chosen=30)
    fx.lots = Lots(number)
    least = 40 + fx.lots.below(50)
    for officer in (30, 187):
        ability(fx, officer, martial=min(100, least + fx.lots.below(20)))
        person = fx.state.get_officer(officer)
        raw = bytearray(person.gba_profile_raw_record)
        raw[0x14:0x16] = fx.lots.one(int.from_bytes(raw[0x14:0x16], "little"), 8, 22, fx.lots.below(200)).to_bytes(2, "little")
        raw[0x1A:0x1E] = bytes(fx.lots.below(256) for _ in range(4))
        fixture._store_profile(person, bytes(raw))
        battle_records.put(fx.state, officer, 0x17, 1 + fx.lots.below(100), 1)
        if fx.lots.percent(40):
            battle_records.put(fx.state, officer, 8, battle_records.half(fx.state, officer, 8) & ~7 | 1 + fx.lots.below(7))
    return fx, battle_contact.gba_battle_duel_resolve_08046c14, (30, 187)


def a_lesson(number: int) -> Any:
    """``0x0803486C`` for an officer of a player whose effort has reached a step of five."""
    fx = drawn(number, led=True)
    chosen = fx.battle.current_selected_officer_id
    battle_records.put(fx.state, chosen, 7, 200 + 5 * fx.lots.below(11), 1)
    return fx, battle_loop._battle_everyturn_learning_unit_0803486c, (chosen,)


def an_attack(function: Callable[..., bool], *, castle: bool = True) -> Callable[[int], Any]:
    """A question of the enemy menu for the chosen unit and an enemy, with the distance as ``0x0802C658`` hands it in."""
    def make(number: int) -> Any:
        fx = drawn(number, castle=castle)
        (bridges if castle else on_a_wall)(fx)
        chosen = fx.battle.current_selected_officer_id
        target = lot_enemy(fx, chosen)
        return fx, function, (chosen, target, battle_records.distance_0802cb60(fx.state, chosen, target))
    return make


def wise(fx: Any) -> None:
    """Everybody knows every skill and is clever, some beyond 100."""
    for officer, _unit in (*fx.attackers, *fx.defenders):
        ability(fx, officer.id, intelligence=80 + fx.lots.below(41))
    skilled(fx)


def windy(fx: Any, close: bool = False) -> None:
    """The wind blows from the chosen unit over a free cell to an enemy; its officers are clever and know fire alone (bit 16 of runtime-A +0x0C).

    ``close``: the enemy stands on the next cell, and the wits are between the bounds of ``0x0802709C(0)`` and ``0x0802709C(1)``.
    """
    state = fx.state
    chosen, wind = fx.battle.current_selected_officer_id, fx.lots.below(6)
    commands._gba_battle_put_0200f450(state, 3, bytes((wind,)))
    commands._gba_battle_put_0200f450(state, 4, bytes((fx.lots.below(2),)))
    battle_records.put_city(state, 0x0D, bytes((fx.lots.below(3),)))
    crew = battle_records.crew(state, chosen)
    for officer in crew:
        skills(fx.state, officer, 1 << 16)
    for root in [root for mode in range(6) for root in commands._gba_battle_ring(state, mode)]:
        battle_records.put(state, root, 0x12, 100 + fx.lots.below(2500) if battle_records.side_0805bd18(state, root) == battle_records.side_0805bd18(state, chosen) else 5000 + fx.lots.below(9000))
    foes = [root for mode in range(6) for root in commands._gba_battle_ring(state, mode) if battle_records.half(state, root, 0x1A) & 8 and battle_records.side_0805bd18(state, root) != battle_records.side_0805bd18(state, chosen) and not battle_records.siege_0805bb6c(state, root)]
    ways = []
    for cell in range(220):
        x, y = cell % 20, cell // 20
        x1, y1, first = battle_records.step_0803f7b8(state, x, y, wind + 1)
        x2, y2, second = (x1, y1, first) if close or not first else battle_records.step_0803f7b8(state, x1, y1, wind + 1)
        if second and battle_records.low_codes(state)[cell] not in (0, 0x0C, 0x0D) and all(battle_records.occupant_0803df98(state, *place) == NONE for place in ((x, y), (x1, y1), (x2, y2))):
            ways.append((first, (x, y), (x2, y2)))
    ways = [way for way in ways if way[0] > 6] or ways if fx.lots.percent(60) else ways
    if foes and ways and not battle_records.siege_0805bb6c(state, chosen):
        for root, (x, y) in zip((chosen, fx.lots.one(*foes)), fx.lots.one(*ways)[1:]):
            stand(fx.state, root, x, y)
    for officer in crew:
        ability(fx, officer, intelligence=75 if close else 100)


def engine_beside_an_enemy(fx: Any) -> None:
    """The computer moves a ram or a catapult on a field; the wind blows to an enemy on the next cell, and its officers know fire alone."""
    state = fx.state
    ways = []
    for root in commands._gba_battle_ring(state, 3):
        x, y = battle_records.cell_0805a780(state, root)
        if battle_records.half(state, root, 0x1A) & 0x28 != 8 or battle_records.siege_0805bb6c(state, root) or battle_records.occupant_0803df98(state, *battle_records.second_cell(state, x, y)[:2]) != NONE:
            continue
        for way in range(1, 7):
            to_x, to_y, layer = battle_records.step_0803f7b8(state, x, y, way)
            who = battle_records.occupant_0803df98(state, to_x, to_y) if layer else NONE
            if who != NONE and battle_records.side_0805bd18(state, who) != battle_records.side_0805bd18(state, root):
                ways.append((root, way))
    if ways:
        chosen, way = fx.lots.one(*ways)
        fx.battle.current_selected_officer_id = chosen
        commands._gba_battle_put_0200f450(fx.state, 2, bytes((3, way - 1, 0)))
        battle_records.put_city(state, 0x0D, bytes((0,)))
        battle_records.occupy_0803e078(state, chosen, False)
        battle_records.put(state, chosen, 0x1A, battle_records.half(state, chosen, 0x1A) & ~0x887 | fx.lots.one(5, 5, 6))
        battle_records.occupy_0803e078(state, chosen, True)
        battle_records.put(state, chosen, 0x12, 4000 + fx.lots.below(7000))
        crew = battle_records.crew(state, chosen)
        for officer in crew:
            skills(fx.state, officer, 1 << 16)
        for officer in crew:
            ability(fx, officer, leadership=60, intelligence=75)
        for side in (0, 1):
            commands._gba_battle_supply_put_0803d800(fx.state, side, 0x2E, 30000)


def fire_by_rule(state: Any, sure: int) -> bool:
    """``0x0802709C`` for the chosen unit; the estimate ``0x0200EFB0`` is there."""
    return battle_loop.sets_fire_0802709c(state, state.battle.current_selected_officer_id, sure)


def looked_around(fx: Any) -> None:
    """``0x08023050`` has written the estimate for the chosen unit."""
    battle_loop.look_at_the_battle_08023050(fx.state, fx.battle.current_selected_officer_id)


def commands_on(state: Any, count: int, _list: int) -> int:
    """``0x0805D8B4`` for the first ``count`` officers of the list at ``0x020106A8``."""
    listed = bytes(state.gba_candidate_list_020106a8_raw)
    return battle_loop._battle_ordinary_successor_auto_select_0805d8b4(state, [int.from_bytes(listed[2 * at:2 * at + 2], "little") for at in range(count)])


def an_heir(number: int) -> Any:
    """``0x0805D8B4`` for a few officers of the whole land; some have a key without age (``0x080089CC``), a house, a rank or a loyalty by lot."""
    fx = field()
    fx.lots = Lots(number)
    rows = []
    for _ in range(1 + fx.lots.below(8)):
        officer = 1 + fx.lots.below(400 if fx.lots.percent(50) else 200)
        person = fx.state.get_officer(officer)
        if person is None or officer in rows:
            continue
        rows.append(officer)
        raw = bytearray(person.gba_profile_raw_record)
        raw[0x14:0x16] = fx.lots.one(int.from_bytes(raw[0x14:0x16], "little"), *commands._GBA_AGELESS_KEYS_081E1784).to_bytes(2, "little")
        raw[0x19], raw[0x1A] = fx.lots.below(100), fx.lots.below(30)
        fixture._store_profile(person, bytes(raw))
        commands._gba_a_put(fx.state, officer, 8, fx.lots.below(101))
        commands._gba_a_put(fx.state, officer, 0x10, commands._gba_a_byte(fx.state, officer, 0x10) & 0xF0 | fx.lots.below(8))
        ability(fx, officer, **{name: 1 + fx.lots.below(100) for name in ("leadership", "martial", "intelligence")})
    commands._gba_write_candidate_ids_020106a8(fx.state, rows)
    return fx, commands_on, (len(rows), 0x020106A8)


def rested(fx: Any) -> None:
    """Everybody knows every skill and has all his stamina."""
    for officer, _unit in (*fx.attackers, *fx.defenders):
        battle_records.put(fx.state, officer.id, 0x17, 100, 1)
    skilled(fx)


def ways_of_the_unit(state: Any, build: int) -> int:
    """``0x0804BBF0(1)``; the answer is the low half of the crc32 of the 220 halfwords at ``0x0200F03C`` and of the unit's words ``0x0200F1F6..0x0200F209`` behind them."""
    battle_loop.gba_battle_rebuild_selected_unit_overlay_0804bbf0(state, build)
    grid = b"".join(score.to_bytes(2, "little") for score in state.battle.route_score_grid)
    return zlib.crc32(grid + bytes(state.battle.gba_route_work_raw)[0x1BA:0x1CE]) & NONE


def reaches(state: Any, x: int, y: int) -> int:
    return battle_move.reachable_080300e0(state, state.battle.current_selected_officer_id, x, y)


def a_question(function: Callable[..., int], change: Callable[[Any], None] = lambda _fx: None) -> Callable[[int], Any]:
    """The function for the chosen unit and one of the cells around it, or its own."""
    def make(number: int) -> Any:
        fx = drawn(number, castle=True)
        change(fx)
        chosen = fx.battle.current_selected_officer_id
        state = fx.state
        x, y = battle_records.cell_0805a780(state, chosen)
        if x == 0xFF:
            return None
        gates = [cell for cell in range(220) if battle_records.low_codes(state)[cell] == 0x0D]
        cells = [(x, y)] + [battle_records.look_0803f7f0(state, x, y, direction)[:2] for direction in range(1, 7)] + [(gate % 20, gate // 20) for gate in gates[:2]]
        cell = fx.lots.one(*cells)
        return fx, function, cell if function is reaches else (chosen, *cell)
    return make


def over_the_wall(number: int) -> Any:
    """``0x080300E0`` on a pass after ``0x0802E7E4(…, 2, …)`` for a unit beside the wall; the aim is mostly another cell beside it."""
    fx = drawn(number, castle=False)
    on_a_pass(fx)
    state = fx.state
    chosen, high = fx.battle.current_selected_officer_id, fx.battle.terrain_high_layer
    free = [cell for cell in range(200) if battle_records.low_codes(state)[cell] not in (0, 0x0C, 0x0D) and battle_records.occupant_0803df98(state, cell % 20, cell // 20) == NONE]
    near = [cell for cell in free if high[cell] in (1, 5) and battle_move.beside_the_wall_0804d92c(fx.state, cell % 20, cell // 20)] or free
    start, aim = fx.lots.one(*near), fx.lots.one(*(near if fx.lots.percent(70) else free))
    battle_records.occupy_0803e078(state, chosen, False)
    battle_records.put(state, chosen, 0x1A, battle_records.half(state, chosen, 0x1A) & ~7 | fx.lots.below(5))
    battle_records.put(state, chosen, 0x0A, start % 20, 1)
    battle_records.put(state, chosen, 0x0B, start // 20, 1)
    battle_records.occupy_0803e078(state, chosen, True)
    battle_records.put_city(state, 0x11, bytes((fx.lots.one(0, 40),)))
    battle_move.build_route_0802e7e4(fx.state, chosen, start % 20, start // 20, 2, battle_records.readiness_0805b044(fx.state, chosen))
    return fx, reaches, (aim % 20, aim // 20)


def beside_the_gate(fx: Any) -> None:
    """The chosen unit is a ram, a catapult or foot and stands near the gate, a ram also where its second cell is not on the map."""
    state = fx.state
    chosen = fx.battle.current_selected_officer_id
    cells = [cell for cell in range(200) if battle_records.low_codes(state)[cell] not in (0, 0x0C, 0x0D) and battle_records.occupant_0803df98(state, cell % 20, cell // 20) == NONE]
    battle_records.occupy_0803e078(state, chosen, False)
    battle_records.put(state, chosen, 0x1A, battle_records.half(state, chosen, 0x1A) & ~7 | fx.lots.one(0, 5, 5, 6))
    cell = fx.lots.one(*cells)
    battle_records.put(state, chosen, 0x0A, cell % 20, 1)
    battle_records.put(state, chosen, 0x0B, cell // 20, 1)
    battle_records.occupy_0803e078(state, chosen, True)


def a_walk(number: int) -> Any:
    """The chosen unit goes to a free cell that ``0x080300E0`` allows, as in the orders of a player."""
    fx = drawn(number, led=True)
    chosen = fx.battle.current_selected_officer_id
    battle_move.build_route_0802e7e4(
        fx.state, chosen, *battle_records.cell_0805a780(fx.state, chosen), 2, battle_records.readiness_0805b044(fx.state, chosen))
    cells = [(x, y) for y in range(11) for x in range(20)
             if battle_records.occupant_0803df98(fx.state, x, y) == NONE and battle_move.reachable_080300e0(fx.state, chosen, x, y)]
    return (fx, battle_player.move_0803090c, fx.lots.one(*cells)) if cells else None


MAKERS: dict[str, tuple[int, Callable[[int], Any]]] = {
    "acts": (0x08023354, by_lot(one_unit_acts)),
    "round": (0x08034CF8, by_lot(battle_loop.gba_battle_everyturn_08034cf8)),
    "round_led": (0x08034CF8, by_lot(battle_loop.gba_battle_everyturn_08034cf8, led=True)),
    "side": (0x0804C818, by_lot(whole_side, its_mode, led=True)),
    "enemy": (0x0802C85C, by_lot(battle_orders.enemy_menu_0802c85c, lot_enemy, led=True)),
    "trick": (0x08056E5C, by_lot(battle_orders.stratagem_08056e5c, led=True)),
    "mends": (0x080323C4, by_lot(battle_orders.repair_gate_080323c4, led=True, castle=True)),
    "leaves": (0x08058EE8, by_lot(battle_ending.retreat_08058ee8, led=True)),
    "talks": (0x0805A528, by_lot(battle_ending.negotiate_0805a528, led=True)),
    "sorts": (0x0804BAC4, by_lot(battle_opening.sortie_0804bac4, led=True, castle=True)),
    "menu": (0x08032EF0, by_lot(battle_player.own_menu_08032ef0, led=True)),
    "unit": (0x0804BD8C, by_lot(battle_player.unit_orders_0804bd8c, led=True)),
    "looks": (0x0804B338, by_lot(battle_player.information_0804b338, led=True)),
    "hands": (0x0804B554, by_lot(battle_player.delegate_0804b554, led=True)),
    "traps": (0x0804B614, by_lot(battle_player.show_traps_0804b614, led=True)),
    "taken": (0x0805E788, by_lot(battle_units.taken_0805e788, itself, other_mode, 1, 1)),
    "taken_whole": (0x0805E788, by_lot(battle_units.taken_0805e788, itself, other_mode, 0, 0)),
    "given_up": (0x08058E88, by_lot(battle_ending.side_leaves_08058e88, its_mode)),
    "inside": (0x0804EB38, by_lot(battle_ending._garrison_goes_inside_0804eb38, castle=True)),
    "talks_late": (0x0805A528, by_other_lot(by_lot(battle_ending.negotiate_0805a528, led=True, castle=True), other_minds)),
    "fires": (0x08054F10, a_fire),
    "sees_traps": (0x0804B614, by_other_lot(by_lot(battle_player.show_traps_0804b614, led=True), traps)),
    "among_traps": (0x0804C818, by_other_lot(by_lot(whole_side, its_mode, led=True), traps)),
    "leaves_fed": (0x08058EE8, by_other_lot(by_lot(battle_ending.retreat_08058ee8, led=True, castle=True), carries_the_food)),
    "leaves_empty": (0x08058EE8, by_other_lot(by_lot(battle_ending.retreat_08058ee8, led=True, castle=True), empty_city)),
    "last_stand": (0x080506B4, by_other_lot(by_lot(battle_ending._last_fight_080506b4, castle=True), able)),
    "acts_skilled": (0x08023354, by_other_lot(by_lot(one_unit_acts), skilled)),
    "acts_dull": (0x08023354, by_other_lot(by_lot(one_unit_acts, castle=True), dull)),
    "acts_burning": (0x08023354, by_other_lot(by_lot(one_unit_acts), in_the_fire)),
    "acts_on_a_pass": (0x08023354, by_other_lot(by_lot(one_unit_acts, castle=False), on_a_pass)),
    "acts_on_bridges": (0x08023354, by_other_lot(by_lot(one_unit_acts, castle=True), bridges)),
    "acts_alone": (0x08023354, by_other_lot(by_lot(one_unit_acts), no_main_army)),
    "acts_in_the_wind": (0x08023354, by_other_lot(by_lot(one_unit_acts), lambda fx: windy(fx, True))),
    "commands_on": (0x0805D8B4, an_heir),
    "ways": (0x0804BBF0, by_lot(ways_of_the_unit, 1, led=True)),
    "acts_as_an_engine": (0x08023354, by_other_lot(by_lot(one_unit_acts, castle=False), engine_beside_an_enemy)),
    "fires_by_rule": (0x0802709C, by_other_lot(by_lot(fire_by_rule, lambda fx, _chosen: fx.lots.below(2)), lambda fx: (windy(fx), looked_around(fx)))),
    "unit_alone": (0x0804BD8C, by_other_lot(by_lot(battle_player.unit_orders_0804bd8c, led=True), no_main_army)),
    "trick_on_bridges": (0x08056E5C, by_other_lot(by_lot(battle_orders.stratagem_08056e5c, led=True, castle=True), lambda fx: (skilled(fx), bridges(fx)))),
    "thunder_fed": (0x080562D4, by_other_lot(by_lot(battle_orders.thunder_080562d4, itself, castle=True), lambda fx: (rested(fx), carries_the_food(fx)))),
    "taken_fed": (0x0805E788, by_other_lot(by_lot(battle_units.taken_0805e788, of_side(0), other_mode, 1, 1, castle=True), carries_the_food)),
    "wins_fed": (0x08032238, by_other_lot(by_lot(battle_orders.win_over_08032238, led=True, castle=True), carries_the_food)),
    "falls": (0x0803090C, a_fall),
    "fight": (0x08046C14, a_duel),
    "lesson": (0x0803486C, a_lesson),
    "gate_may": (0x0802BDB4, a_question(battle_contact.may_strike_gate_0802bdb4, beside_the_gate)),
    "shoots": (0x0802C1E4, an_attack(battle_contact.may_shoot_0802c1e4)),
    "challenges": (0x0802C500, an_attack(battle_contact.may_duel_0802c500)),
    "challenges_on_a_wall": (0x0802C500, an_attack(battle_contact.may_duel_0802c500, castle=False)),
    "bombards": (0x0802C560, an_attack(battle_contact.may_bombard_0802c560)),
    "acts_wise": (0x08023354, by_other_lot(by_lot(one_unit_acts), wise)),
    "reaches": (0x080300E0, a_question(reaches)),
    "reaches_on_a_pass": (0x080300E0, over_the_wall),
    "wins": (0x08032238, by_lot(battle_orders.win_over_08032238, led=True)),
    "taunts": (0x08032A94, by_lot(battle_orders.taunt_08032a94, led=True)),
    "insults": (0x08032A54, by_lot(battle_orders.insult_08032a54, itself, lot_enemy)),
    "duel": (0x0802B3B8, by_lot(battle_orders.duel_0802b3b8, itself, lot_enemy, led=True)),
    "friendly": (0x08053610, by_lot(battle_orders.friendly_fire_08053610, itself, lot_enemy)),
    "lies": (0x08056858, by_lot(battle_orders.false_report_08056858, itself, lot_enemy)),
    "together": (0x08029BD4, by_lot(battle_contact.gba_battle_cooperative_handler_08029bd4, itself, lot_enemy)),
    "arrows": (0x0802A8F0, by_lot(battle_contact.gba_battle_apply_fire_arrow, itself, lot_enemy)),
    "pit": (0x0802F544, by_lot(battle_contact._pit_wound_0802f544, itself, led=True)),
    "walks": (0x0803090C, a_walk),
    "once_more": (0x080506B4, by_lot(battle_ending._last_fight_080506b4, castle=True)),
    "fights": (0x0804EC48, duels),
    "tournament": (0x0804FBF4, by_lot(battle_ending._tournament_0804fbf4, castle=True)),
    "gives_all": (0x08058BAC, by_lot(battle_ending.city_given_up_08058bac, lambda fx, chosen: fx.lots.one(chosen, NONE), led=True, castle=True)),
    "gives_up": (0x080594F0, by_other_lot(by_lot(battle_ending._surrenders_080594f0, of_side(1), castle=True), other_minds)),
    "opens": (0x08059860, by_other_lot(by_lot(battle_ending._opens_the_gate_08059860, of_side(1), castle=True), other_minds)),
    "takes": (0x08059960, by_other_lot(by_lot(battle_ending._takes_the_city_08059960, of_side(0), castle=True), other_minds)),
}


# ---- battle_player

def moved_to(state: Any, x: int, y: int) -> int:
    return battle_loop.walks_08030f44(state, state.battle.current_selected_officer_id, x, y)


@case(0x08030F44)
def move_to_a_unit_without_a_cell() -> Any:
    """Its record holds 0xFF, 0xFF: no way leads there, and nothing is drawn."""
    return field(chosen=30), moved_to, (0xFF, 0xFF)


@case(0x0804C818)
def side_with_an_officer_without_a_unit() -> Any:
    """The last of the ring has neither a unit nor a cell. The mark of his root 0xFFFF is a bit in the record of the officer 399."""
    fx = field()
    state = fx.state
    battle_records.put(state, commands._gba_battle_ring(state, 0)[-1], 0x0C, 38)
    battle_records.put(state, 38, 0x0A, NONE)
    battle_records.put(state, 38, 0x0C, NONE)
    battle_records.put(state, 38, 0x10, NONE)
    battle_records.put(state, 38, 0x1A, 0x100)
    commands._gba_a_put(fx.state, 399, 0x0A, 8)
    return fx, whole_side, (0,)


@case(0x0804C818)
def side_with_men_whom_nobody_leads() -> Any:
    """The same officer has 900 men: the strength of a unit without officers grows with the root of all of them (``0x0802851A``)."""
    fx, function, args = side_with_an_officer_without_a_unit()
    battle_records.put(fx.state, 38, 0x12, 900)
    return fx, function, args


@case(0x0804C818)
def ring_that_runs_into_the_enemies() -> Any:
    """The record of a unit names its side (``0x0805BD18``), the ring it was reached through does not.

    The ROM ran with a song playing, as in every battle: ``0x0802ECD4`` then writes the mark ``0x0200F450+0x1D6``.
    """
    fx = field()
    state = fx.state
    battle_records.put(state, commands._gba_battle_ring(state, 0)[-1], 0x0C, commands._gba_battle_ring(state, 3)[0])
    return fx, whole_side, (0,)


def stone_cell(state: Any, _officer: int, enemy: int) -> list[int]:
    return [*battle_loop.cell_to_shoot_from_0802dab4(state, enemy)]


@case(0x0802DAB4)
def stones_at_a_unit() -> Any:
    fx = field(chosen=30)
    kind(fx, 30, 6)
    return fx, stone_cell, (30, 187)


@case(0x0802DAB4)
def stones_at_a_unit_without_a_cell() -> Any:
    """Every cell is too far from (0xFF, 0xFF): no cell is taken and nothing is drawn."""
    fx, function, args = stones_at_a_unit()
    return lift(fx, 187), function, args


@case(0x0802DAB4)
def stones_at_a_unit_on_a_bridge() -> Any:
    """Over the ground 0x0F, as over 0x0A, the stones fly 4 to 9 cells far, and the height counts."""
    fx, function, args = stones_at_a_unit()
    low_cell(fx, *battle_records.cell_0805a780(fx.state, 187), 0x0F)
    return fx, function, args


@case(0x0804C818)
def whole_side_ends_its_turn() -> Any:
    return field(human=(0,)), whole_side, (0,)


@case(0x0804C818)
def whole_side_taken_back() -> Any:
    fx = field(human=(0,))
    state = fx.state
    for officer in (30, 37):
        battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) | 0x10)
    return fx, whole_side, (0,)


def handed_over(*officers: int) -> Any:
    fx = field(human=(0,))
    state = fx.state
    for officer in officers:
        battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) | 0x10)
    return fx


@case(0x0804C818)
def whole_side_not_taken_back() -> Any:
    return handed_over(30, 37), whole_side, (0,)


@case(0x0804C818)
def whole_side_left_alone() -> Any:
    return handed_over(30, 37), whole_side, (0,)


@case(0x0804C818)
def half_the_side_handed_over() -> Any:
    return handed_over(37), whole_side, (0,)


@case(0x0804C818)
def whole_side_that_goes_on() -> Any:
    fx = handed_over(30, 37)
    fx.state.runtime_flags_02013500 |= 0x20
    return fx, whole_side, (0,)


@case(0x0804C3FC)
def side_turn() -> Any:
    return field(human=(0,)), battle_player.side_turn_0804c3fc, (0,)


@case(0x0804C200)
def choose_unit() -> Any:
    return field(human=(0,)), battle_player.choose_unit_0804c200, ()


@case(0x0804C200)
def choose_unit_after_a_no() -> Any:
    return field(human=(0,)), battle_player.choose_unit_0804c200, ()


@case(0x0804C200)
def choose_unit_ends_the_turn() -> Any:
    return field(human=(0,)), battle_player.choose_unit_0804c200, ()


@case(0x0804C200)
def choose_unit_confused_first() -> Any:
    return flags(field(human=(0,)), 37, 0x0800), battle_player.choose_unit_0804c200, ()


def flags(fx: Any, officer: int, value: int) -> Any:
    """More bits of runtime-B +0x1A."""
    state = fx.state
    battle_records.put(state, officer, 0x1A, battle_records.half(state, officer, 0x1A) | value)
    return fx


@case(0x0804C088)
def confused_unit_not_chosen() -> Any:
    return flags(field(human=(0,)), 37, 0x0800), battle_player._activate_0804c088, (37,)


@case(0x0804C088)
def trapped_unit_not_chosen() -> Any:
    return flags(field(human=(0,)), 37, 0x2000), battle_player._activate_0804c088, (37,)


@case(0x0804C088)
def unit_in_the_fire_chosen() -> Any:
    fx = field(human=(0,))
    battle_records.burn_0803e968(fx.state, *battle_records.cell_0805a780(fx.state, 37), True)
    return fx, battle_player._activate_0804c088, (37,)


@case(0x0804C088)
def tired_unit_not_chosen() -> Any:
    fx = field(human=(0,))
    strength(fx, 37, 3000, ready=0)
    return fx, battle_player._activate_0804c088, (37,)


@case(0x0804AF68)
def end_turn_beside_the_computer() -> Any:
    return flags(field(human=(0,), chosen=30), 37, 0x10), battle_player.end_turn_0804af68, ()


@case(0x0804AF68)
def end_turn_refused() -> Any:
    return field(human=(0,), chosen=30), battle_player.end_turn_0804af68, ()


@case(0x0804AF68)
def end_turn() -> Any:
    return field(human=(0,), chosen=30), battle_player.end_turn_0804af68, ()


@case(0x0804BD8C)
def unit_orders_move() -> Any:
    return field(human=(0,), chosen=37), battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_left() -> Any:
    return field(human=(0,), chosen=37), battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_other_unit() -> Any:
    """The cell of another own unit chooses that one; its own cell opens the menu."""
    return field(human=(0,), chosen=37), battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_gate() -> Any:
    fx, _function, _cell = gate_attack()
    players(fx, (1,))
    return fx, battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_after_its_turn() -> Any:
    return flags(field(human=(0,), chosen=37), 37, 0x80), battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_of_the_computers_unit() -> Any:
    return flags(field(human=(0,), chosen=37), 37, 0x10), battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_second_cell_of_a_catapult() -> Any:
    fx, _function, _args = occupy_two_cells()
    state = fx.state
    battle_records.occupy_0803e078(state, 187, True)
    players(fx, (1,))
    fx.battle.current_selected_officer_id = 187
    return fx, battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_end_a_battle_without_a_garrison() -> Any:
    """No unit of the city's main army stands on the map: the look at the result 0x0804BFDC finds that behind any empty cell."""
    return lift(field(human=(1,), chosen=187), 30, 37), battle_player.unit_orders_0804bd8c, ()


@case(0x0804BD8C)
def unit_orders_end_a_battle_with_a_beaten_ruler() -> Any:
    """``0x0200F450`` +8 names the side whose ruler is beaten."""
    fx = field(human=(1,), chosen=187)
    battle_byte(fx, 8, battle_records.battle_work(fx.state)[8] | 1)
    return fx, battle_player.unit_orders_0804bd8c, ()


@case(0x0804C3FC)
def side_turn_without_a_ready_unit() -> Any:
    fx = field(human=(0,))
    for officer in (30, 37):
        strength(fx, officer, 3000, ready=0)
    return fx, battle_player.side_turn_0804c3fc, (0,)


@case(0x0804C3FC)
def side_turn_of_the_computers_units() -> Any:
    fx = field(human=(0,))
    for officer in (30, 37):
        flags(fx, officer, 0x10)
    return fx, battle_player.side_turn_0804c3fc, (0,)


@case(0x0804BC54)
def occupied_cell_handed_over() -> Any:
    return flags(field(human=(0,), chosen=30), 37, 0x10), battle_player.occupied_cell_0804bc54, (37,)


@case(0x0804BC54)
def occupied_cell_tired() -> Any:
    fx = field(human=(0,), chosen=30)
    strength(fx, 37, 3000, ready=0)
    return fx, battle_player.occupied_cell_0804bc54, (37,)


@case(0x0804BC54)
def occupied_cell_other_enemy() -> Any:
    return field(human=(0,), chosen=37), battle_player.occupied_cell_0804bc54, (16,)


@case(0x0804BC54)
def occupied_cell_enemy() -> Any:
    return field(human=(0,), chosen=30), battle_player.occupied_cell_0804bc54, (187,)


@case(0x0804BC54)
def occupied_cell_own() -> Any:
    return field(human=(0,), chosen=30), battle_player.occupied_cell_0804bc54, (37,)


@case(0x08032C24)
def own_orders() -> Any:
    return field(human=(0,), chosen=30), battle_player.own_orders_08032c24, (30,)


@case(0x08032C24)
def own_orders_in_the_castle() -> Any:
    fx = field(human=(0,), chosen=30, castle=True)
    battle_byte(fx, 2, 0)
    return fx, battle_player.own_orders_08032c24, (30,)


@case(0x08032EF0)
def own_menu_left() -> Any:
    return field(human=(0,), chosen=30), battle_player.own_menu_08032ef0, ()


@case(0x08032EF0)
def own_menu_delegates() -> Any:
    return field(human=(0,), chosen=37), battle_player.own_menu_08032ef0, ()


@case(0x0804B338)
def information() -> Any:
    fx = field(human=(0,), chosen=30)
    battle_records.put_city(fx.state, 0x2A, (500).to_bytes(2, "little"))
    return fx, battle_player.information_0804b338, ()


@case(0x0804B338)
def information_empty_cell() -> Any:
    """The cursor beside the sheet of a unit confirms a cell without a unit: the first question comes again."""
    return information()


@case(0x0804B554)
def delegate() -> Any:
    return field(human=(0,), chosen=30), battle_player.delegate_0804b554, ()


@case(0x0804B614)
def show_traps() -> Any:
    fx = field(human=(0,), chosen=30)
    battle_opening.dig_by_rule_080485b0(fx.state, 2)
    return fx, battle_player.show_traps_0804b614, ()


@case(0x0803090C)
def move() -> Any:
    return field(human=(0,), chosen=37), battle_player.move_0803090c, (9, 4)


@case(0x0803090C)
def move_over_an_own_unit() -> Any:
    """A cell with a friend costs one point more: 3 + 1 and 3 are all that is left; mountains stand beside it."""
    fx = stand_at(field(human=(0,), chosen=37), (30, 12, 4), (37, 13, 4))
    for cell in ((12, 3), (13, 3), (12, 5), (13, 5)):
        low_cell(fx, *cell, 8)
    strength(fx, 37, 700, ready=7)
    return fx, battle_player.move_0803090c, (11, 4)


# ---- army_editor and war_command

@case(0x080B8E10)
def army_of_two_units() -> Any:
    fx = campaign()
    return fx, army_editor.edit_army_080b8e10, (army_packet(fx.state),)


@case(0x080B8E10)
def army_given_up() -> Any:
    fx = campaign()
    return fx, army_editor.edit_army_080b8e10, (army_packet(fx.state),)


def marching(state: Any) -> tuple[bytes, int]:
    """The packet ``0x020220E8`` as the editor leaves it for two units of 6000 men, and the commander."""
    packet = bytearray(army_packet(state))
    leaders = [o.id for o in state.officers if o.id in (187, 16)]
    packet[4:0x22] = b"\xff" * 0x1E
    for row, leader in enumerate(sorted(leaders, reverse=True)):
        packet[4 + row * 6:6 + row * 6] = leader.to_bytes(2, "little")
        packet[0x28 + row * 2:0x2A + row * 2] = (60).to_bytes(2, "little")
    packet[0x32:0x34] = (int.from_bytes(packet[0x32:0x34], "little") - 120).to_bytes(2, "little")
    state.gba_war_packet_020220e8_raw = bytes(packet)
    return bytes(packet), 187


@case(0x08093388)
def launch() -> Any:
    fx = campaign()
    packet, leader = marching(fx.state)
    return fx, war_command.launch_08093388, (23, 22, packet, leader, 1000, 2000, 0, 0, 0)


@case(0x08093388)
def launch_on_a_small_garrison() -> Any:
    """Seven officers stand in city 22: the packet ``0x020220E8`` +0x40 says how many the computer took, not how many it may."""
    fx = campaign()
    for officer in (70, 153, 154):
        commands._gba_leave_posts_080097ac(fx.state, 22, officer)
    packet, leader = marching(fx.state)
    return fx, war_command.launch_08093388, (23, 22, packet, leader, 1000, 2000, 0, 0, 0)


@case(0x08093388)
def launch_relief() -> Any:
    fx, attack, args = launch()
    state = fx.state
    with commands.gba_player_console(lambda detail: 1):  # the governor who stays
        attack(state, *args)
    state.memory[state.get_city(22).at + 0x57] |= 1  # the battle for city 22 goes on in the next month
    commands._gba_save_city_work_080414b0(state, 22)
    packet = bytearray(army_packet(state))
    packet[4:0x22] = (179).to_bytes(2, "little") + b"\xff" * 0x1C
    packet[0x28:0x2A] = (20).to_bytes(2, "little")
    packet[0x32:0x34] = (int.from_bytes(packet[0x32:0x34], "little") - 20).to_bytes(2, "little")
    state.gba_war_packet_020220e8_raw = bytes(packet)
    return fx, war_command.launch_08093388, (23, 22, bytes(packet), 179, 100, 200, 0, 0, 1)


def marched(city: int = 31, target: int = 16) -> Any:
    """Scenario 0: 0x08093388 sent one unit out of ``city``; the computer leads both sides and nothing is fought yet."""
    fixture.set_language("chs")
    state = fixture.build_scenario(0)
    rng._state = state
    rng.set_seed32(1)
    source = state.get_city(city)
    state.gba_strategic_com_current_force_byte_0201069c = source.force_id
    state.gba_global_0201069e = commands.gba_force_valid_word_080609b0(state, source.force_id) & NONE
    commands._gba_store_current_city_020101b8(state, city)
    leader = commands.gba_war_com_active_candidate_officers_08096738(state, source)[0].id
    packet = bytearray(army_packet(state, city))
    packet[4:0x22] = leader.to_bytes(2, "little") + b"\xff" * 0x1C
    packet[0x28:0x2A] = (20).to_bytes(2, "little")
    packet[0x32:0x34] = (int.from_bytes(packet[0x32:0x34], "little") - 20).to_bytes(2, "little")
    state.gba_war_packet_020220e8_raw = bytes(packet)
    war_command.launch_08093388(state, city, target, bytes(packet), leader, 100, 200, 0, 0, 0)
    return SimpleNamespace(state=state, battle=None)


@case(0x0807F1A4)
def war_fought_and_settled() -> Any:
    return marched(), battle_scene.battle_0807f1a4, (0x5000,)


@case(0x0807F1A4)
def war_with_a_joint_army() -> Any:
    return marched(10, 21), battle_scene.battle_0807f1a4, (0x5000,)


@case(0x0807F1A4)
def war_with_stratagems() -> Any:
    return marched(21, 10), battle_scene.battle_0807f1a4, (0x5000,)


@case(0x0807F1A4)
def war_of_many_rounds() -> Any:
    return marched(16, 31), battle_scene.battle_0807f1a4, (0x5000,)


def calculated_battle(state: Any, _way: int) -> None:
    commands._gba_auto_battle_080726bc(state)


@case(0x080726BC)
def supplies_are_lost_without_a_map() -> Any:
    """One leader still has the mark 0x40 of the supplies from a battle on the map; he is taken with food left."""
    fx = marched(31, 16)
    commands._gba_unit_flags_0805b95c(fx.state, 163, 0x40, True)
    return fx, calculated_battle, (0,)


def on_the_road(city: int, *at_war: int, human: bool = True) -> Any:
    """The force 7 has no city any more and stands in ``city`` (+0x2A of its record); ``at_war`` are fought for, +0x56 bit 0x0200."""
    fx = campaign()
    state = fx.state
    force = state.get_force(7)
    raw = bytearray(force.gba_runtime_raw_record)
    raw[0x2A] = city
    force.gba_runtime_raw_record = bytes(raw)
    for number in at_war:
        commands._gba_set_city_field(state, number, 0x56, 0x0200)
    if not human:
        state.write(0x0201351D + 7, b"\0")
    return fx


@case(0x08051B80)
def road_out_of_a_city_at_war() -> Any:
    return on_the_road(23, 23), roving.march_08051b80, ()


@case(0x08051B80)
def road_to_a_city_at_war() -> Any:
    return on_the_road(23, 22), roving.march_08051b80, ()


@case(0x08051CC0)
def talk_in_a_city_at_war() -> Any:
    return on_the_road(23, 23), roving.recruits_08051cc0, ()


@case(0x08051CC0)
def nobody_asked_to_join() -> Any:
    return on_the_road(22), roving.recruits_08051cc0, ()


@case(0x08052618)
def free_officers_are_moles() -> Any:
    """The ruler has no follower; every free officer of the city serves somebody in secret, runtime-B +0x08 bit 8."""
    fx = on_the_road(22, human=False)
    state = fx.state
    commands._gba_a_put(state, commands.gba_force_valid_word_080609b0(state, 7) & NONE, 0, NONE, 2)
    for officer in commands._gba_city_selector_ids_0800a9e4(state, 22, 0x40):
        commands._gba_set_unit_bits_08007af4(state, officer, 8)
    return fx, roving.month_08052618, ()


def schemer(fx: Any, officer: int, skill: int, spied: int = 0) -> Any:
    """He has one skill more (runtime-A +0x0C); ``spied`` are the months for which city 22 is known (``0x020136F7``)."""
    commands._gba_add_skills_080079a4(fx.state, officer, 1 << skill)
    fx.state.write(0x020136F7 + 7 * 0x2B + 22, bytes((spied,)))
    return fx


@case(0x080934EC)
def advice_to_spy() -> Any:
    return schemer(campaign(), 179, 0x13), war_command.advice_gate_080934ec, (23, 22)


@case(0x080934EC)
def advice_of_a_known_city() -> Any:
    return schemer(campaign(), 179, 0x18, 9), war_command.advice_gate_080934ec, (23, 22)


@case(0x080934EC)
def advice_refused() -> Any:
    return schemer(campaign(), 179, 0x13), war_command.advice_gate_080934ec, (23, 22)


@case(0x08093C08)
def war_command_marches() -> Any:
    return campaign(), war_command.war_command_08093c08, ()


@case(0x08093C08)
def war_command_takes_catapults() -> Any:
    """City +0x2A holds catapults and +0x2B no rams: only the first are asked for."""
    fx = campaign()
    commands._gba_city_put(fx.state, 23, 0x2A, 3, 2)
    return fx, war_command.war_command_08093c08, ()


@case(0x08093C08)
def war_command_out_of_a_full_store() -> Any:
    """More than 255 of every arm: the city keeps what the units do not take."""
    fx = campaign()
    for offset, number in ((0x22, 0x0301), (0x24, 0x0502), (0x26, 0x0703), (0x28, 0x0904)):
        commands._gba_city_put(fx.state, 23, offset, number, 2)
    return fx, war_command.war_command_08093c08, ()


def crowded(followers: int) -> Any:
    """The army of officer 187 fights for city 22; ``followers`` stand behind him in the list of his unit (``0x0805AB90``)."""
    fx, _launch, _args = launch_relief()
    for follower in (17, 36, 159, 65, 66, 22, 33, 157)[:followers]:
        commands._gba_member_joins_0805ab90(fx.state, 187, follower)
    return fx, war_command.war_command_08093c08, ()


@case(0x08093C08)
def war_command_has_room_for_one() -> Any:
    """Officer 187 with seven others and officer 16: one more may come, and the editor opens."""
    return crowded(7)


@case(0x08093C08)
def war_command_has_no_room() -> Any:
    """Ten officers fight already: the command says so and asks for the city again."""
    return crowded(8)


@case(0x08093C08)
def war_command_left() -> Any:
    return campaign(), war_command.war_command_08093c08, ()


# ---- the record of nobody, 0xFFFF

def fight_nobody(state: Any, actor: int) -> None:
    """``0x08028CF0(actor, 0xFFFF)`` up to the capture ``0x0805E788`` of the record 0xFFFF, which the ROM does not leave here."""
    taken, captured = battle_units.taken_0805e788, []
    battle_units.taken_0805e788 = lambda _state, *args: captured.append(args)
    try:
        battle_contact.gba_battle_attack_apply_normal(state, actor, NONE)
    finally:
        battle_units.taken_0805e788 = taken
    if captured != [(NONE, 0, 1, 0)]:
        raise AssertionError(f"0x08028D8A captures {captured}")


@case(0x08028CF0)
def attack_nobody() -> Any:
    return field(chosen=30), fight_nobody, (30,)


@case(0x08028CF0)
def attack_nobody_with_followers() -> Any:
    """The list of the record 0xFFFF goes on with 0x0237 and 0xFF00, whose records lie in the forces and in the officers' table; both are captured."""
    fx = field(chosen=30)
    for officer, following in ((398, 0x0237), (41, 0x0036)):
        commands._gba_a_put(fx.state, officer, 0x12, following, 2)
    battle_records.put(fx.state, 0x0237, 0x0E, 0xFF00)
    battle_records.put(fx.state, 0x0036, 0x0E, NONE)
    return fx, battle_contact.gba_battle_attack_apply_normal, (30, NONE)


# The rows below come from the ROM, see the text at the top.
# Drawn battles that show what no built case shows: {entry of MAKERS: {number: what happens in it}}.
@case(0x0802CB60)
def distance_beside_the_map() -> Any:
    """Who has left the map stands at (0xFF, 0xFF) for the ROM."""
    fx = field()
    army = battle_records.primary_08040110(fx.state, 3)
    battle_records.occupy_0803e078(fx.state, army, False)
    battle_records.put(fx.state, army, 0x0A, 0xFFFF)
    return fx, battle_records.distance_0802cb60, (battle_records.primary_08040110(fx.state, 0), army)


def bits(fx: Any, officer: int, at: int, value: int) -> None:
    """Bits of an officer's record: runtime-A up to +0x13, runtime-B from 0x100 on."""
    if at >= 0x100:
        battle_records.put(fx.state, officer, at - 0x100, battle_records.byte(fx.state, officer, at - 0x100) | value, 1)
    else:
        commands._gba_a_put(fx.state, officer, at, commands._gba_a_byte(fx.state, officer, at) | value)


def profile(fx: Any, officer: int, number: int) -> None:
    """He has the profile of somebody else: runtime-A +0x12."""
    commands._gba_a_put(fx.state, officer, 0x12, number, 2)


@case(0x08058B30)
def prisoners_moved_by_player() -> Any:
    fx = cities_of(prisoner_in_the_city(field(castle=True, human=(0,)), 180), city21=1)
    return fx, battle_ending._move_prisoners_08058b30, (30,)


def errand(human: tuple[int, ...]) -> Any:
    """Two officers of the garrison want an errand, runtime-A +0x0C bit 0; the garrison's commander is 30."""
    fx = field(city=3, human=human)
    bits(fx, 37, 0x0C, 1)
    bits(fx, 38, 0x0C, 1)
    return fx


@case(0x08059108)
def volunteer_goes() -> Any:
    return errand((0,)), battle_ending._envoy_08059108, (0, 1)


@case(0x08059108)
def volunteer_refused() -> Any:
    return errand((0,)), battle_ending._envoy_08059108, (0, 1)


@case(0x08059108)
def volunteer_is_the_commander() -> Any:
    fx = field(city=2, human=(0,))
    bits(fx, 30, 0x0C, 1)
    bits(fx, 30, 0x11A, 0x20)
    return fx, battle_ending._envoy_08059108, (0, 1)


@case(0x080592B0)
def volunteer_is_chosen() -> Any:
    return errand((0,)), battle_ending._choose_envoy_080592b0, (0, 2)


@case(0x08059654)
def player_surrenders() -> Any:
    """Both sides are played; every neighbour city belongs to the attacker."""
    fx = weak_garrison(1, 187)
    players(fx, (0, 1))
    return fx, battle_ending._surrender_08059654, (187,)


@case(0x08059654)
def player_could_still_leave() -> Any:
    fx = field(army=3, castle=True, human=(0, 1), chosen=187)
    return fx, battle_ending._surrender_08059654, (187,)


@case(0x08059A28)
def city_opened_by_player() -> Any:
    """Somebody sits in the prison of the city, so the player hears where the garrison goes."""
    fx = field(castle=True, human=(0,), chosen=30)
    commands._gba_leave_city_08009640(fx.state, commands._gba_officer_city_byte_08006dc8(fx.state, 180), 180)
    commands._gba_enter_prison_08009c44(fx.state, 22, 180)
    return cities_of(fx, city21=1, city24=1), battle_ending._city_opened_08059a28, ()


@case(0x0804EB38)
def garrison_goes_inside_without_a_commander() -> Any:
    """Nobody has the mark 0x20 and the city has no governor; *0x020106A4 names the caller."""
    fx = field(city=2, castle=True)
    fx.state.gba_word_020106a4 = 0x5000
    city = bytes(fx.battle.gba_current_battle_work_raw)[7]
    for officer in commands._gba_city_selector_ids_0800a9e4(fx.state, city, 0x10):
        commands._gba_leave_posts_080097ac(fx.state, city, officer)
    state = fx.state
    for root in commands._gba_battle_ring(state, 0):
        battle_records.put(state, root, 0x1A, battle_records.half(state, root, 0x1A) & ~0x20)
    return fx, battle_ending._garrison_goes_inside_0804eb38, ()


def record_0xffff(fx: Any, x: int, y: int, men: int = 0, *, mode: int | None = None, kind: int = 0, root: int = NONE, behind: int = NONE) -> Any:
    """The record 0xFFFF, ``0x02015990``: its cell, men, kind and list; without a ``mode`` ``0x0805BC24`` gives 0xFF.

    The list of ``0x0805B580`` goes on behind the head 0xFFFF with the record's own next officer ``behind``.
    """
    for at, value in ((0x0A, x | y << 8), (0x0C, NONE), (0x0E, behind), (0x10, root), (0x12, men), (0x14, 70 | 65 << 8), (0x16, 9 | 12 << 8), (0x18, 3),
                      (0x1A, kind | (0 if mode is None else mode + 1 << 8))):
        battle_records.put(fx.state, NONE, at, value)
    return fx


def beside(fx: Any, officer: int, x: int, y: int) -> None:
    """A unit steps on another cell of flat ground."""
    stand_at(fx, (officer, x, y))
    low_cell(fx, x, y, 1)


def skills(state: Any, officer: int, bits: int) -> None:
    """What an officer can do, runtime-A +0x0C."""
    commands._gba_a_put(state, officer, 0x0C, bits, 4)


@case(0x08028CF0)
def attack_nobody_with_soldiers() -> Any:
    fx = field(chosen=30)
    strength(fx, 30, 5000)
    return record_0xffff(fx, 9, 5, 4000), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_who_is_taken() -> Any:
    fx = field(chosen=30)
    strength(fx, 30, 9000)
    return record_0xffff(fx, 9, 5, 40), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_and_be_taken() -> Any:
    """The own unit falls into the hands of the mode of the record."""
    fx = field(city=3, chosen=38)
    strength(fx, 38, 30)
    return record_0xffff(fx, 9, 5, 20000, mode=3), battle_contact.gba_battle_attack_apply_normal, (38, NONE)


@case(0x08028CF0)
def attack_nobody_and_lose_a_unit() -> Any:
    """The followers of the beaten unit are captured with it."""
    fx = field(city=3, chosen=38)
    join_units(fx, 38, 37)
    strength(fx, 38, 30)
    return record_0xffff(fx, 9, 5, 20000, mode=3), battle_contact.gba_battle_attack_apply_normal, (38, NONE)


@case(0x08028CF0)
def attack_nobody_with_a_head() -> Any:
    """The head of the record is a unit of three officers: their number, abilities and stamina count."""
    fx = field(army=4, chosen=30)
    join_units(fx, 16, 179, 181)
    strength(fx, 30, 7000)
    return record_0xffff(fx, 9, 5, 6000, kind=1, root=16), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_with_a_crowd() -> Any:
    """More than 10000 men for each officer: a quarter of what is over is taken from the third."""
    fx = field(chosen=30)
    strength(fx, 30, 12000)
    return record_0xffff(fx, 9, 5, 42000, root=16), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_with_engines() -> Any:
    """A kind over 4 is an engine: it loses half."""
    fx = field(chosen=30)
    strength(fx, 30, 9000)
    return record_0xffff(fx, 9, 5, 5000, kind=6), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_on_a_lake() -> Any:
    """On the maps 0x13..0x15 the ability on water counts double."""
    fx = field(chosen=30)
    strength(fx, 30, 9000)
    city_byte(fx, 0x0C, 0x14)
    can(fx, 1 << 15, 16, 30)
    return record_0xffff(fx, 9, 5, 5000, root=16), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_in_the_last_corner() -> Any:
    fx = field(chosen=30)
    strength(fx, 30, 9000)
    return record_0xffff(fx, 19, 10, 5000), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_under_the_map() -> Any:
    """(3, 11) has the ground of ``0x0200F727`` and the height of the raw map's cell (3, 0)."""
    fx = field(chosen=30)
    strength(fx, 30, 9000)
    return record_0xffff(fx, 3, 11, 5000), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_outside_the_map() -> Any:
    """(20, 3) is (0, 4) in the maps: a burning wood on a hill; the number over it is not on the screen."""
    fx = field(chosen=30)
    strength(fx, 30, 9000)
    low_cell(fx, 0, 4, 6)
    battle_records.burn_0803e968(fx.state, 0, 4, True)
    high = bytearray(fx.battle.terrain_high_layer)
    high[80] = 4
    fx.battle.terrain_high_layer = bytes(high)
    return record_0xffff(fx, 20, 3, 5000), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


def crew(men: int, arms: int, word: int, head: int, *members: int, ground: int = 0, castle: bool = False) -> Any:
    """The head of the record 0xFFFF is ``head`` with ``members``; all have the abilities ``word`` and are tired."""
    fx = field(army=4, chosen=30, castle=castle)
    city_byte(fx, 0x0C, ground)
    for place, officer in enumerate((head, *members)):
        battle_records.put(fx.state, officer, 0x0E, (*members, NONE)[place])
        commands._gba_b_put(fx.state, officer, 7, 40 + 15 * place)
    can(fx, 0, 1)
    can(fx, word, 2, *(officer for officer in (head, *members) if officer <= 400))
    return record_0xffff(fx, 9, 5, men, kind=arms, root=head), battle_contact.gba_battle_combat_power_core, (NONE, 0)


@case(0x080284DC)
def power_of_nobody_on_foot() -> Any:
    """More than 10000 men for each of three; the map 0x16 is a common field."""
    return crew(42000, 0, 1 << 12, 16, 179, 181, ground=0x16)


@case(0x080284DC)
def power_of_nobody_on_horses() -> Any:
    """The officer 400 is the last with a record of his own."""
    return crew(36960, 1, 1 << 13, 16, 400)


@case(0x080284DC)
def power_of_nobody_with_a_city() -> Any:
    """The officer 401 is a city; his abilities (none) and his tiredness are those of the officer 1."""
    return crew(9000, 0, 1 << 12, 400, 401)


@case(0x080284DC)
def power_of_nobody_on_the_first_lake() -> Any:
    return crew(9000, 0, 1 << 15, 16, 179, 181, ground=0x13)


@case(0x080284DC)
def power_of_nobody_on_the_last_lake() -> Any:
    return crew(9000, 0, 1 << 15, 16, 179, 181, ground=0x15)


@case(0x080284DC)
def power_of_nobody_in_a_castle() -> Any:
    """Water counts on a field only."""
    return crew(9000, 0, 1 << 12, 16, 179, 181, ground=0x14, castle=True)


@case(0x080284DC)
def power_of_nobody_with_crossbows() -> Any:
    """The arms 2 to 4 have no ability of their own."""
    return crew(9000, 2, 0xFFFFFFFF, 16, 179, 181)


def weather_outside(weather: int, x: int, ground: int, *, castle: bool = False) -> Any:
    """(x, 4) is a cell of the row 5 in the maps; it burns."""
    fx = field(chosen=30, castle=castle)
    cell = x - 20, 5
    city_byte(fx, 0x0D, weather)
    battle_records.burn_0803e968(fx.state, *cell, True)
    low_cell(fx, *cell, ground)
    return fx, battle_contact.gba_battle_cell_position_base, (x, 4)


@case(0x0802876C)
def place_outside_in_rain() -> Any:
    return weather_outside(3, 31, 5)


@case(0x0802876C)
def place_outside_in_snow() -> Any:
    """Fire and snow leave nothing of the worth 4."""
    return weather_outside(4, 24, 8)


@case(0x0802876C)
def place_outside_in_rain_at_a_castle() -> Any:
    return weather_outside(3, 24, 5, castle=True)


@case(0x0802876C)
def place_outside_in_snow_at_a_castle() -> Any:
    return weather_outside(4, 25, 5, castle=True)


def gate_at(x: int, y: int, actor: int = 30, place: int = 0) -> Any:
    fx = field(chosen=actor, castle=True)
    raw = bytearray(fx.battle.terrain_raw_layer)
    raw[place] = 0x0A
    fx.battle.terrain_raw_layer = bytes(raw)
    return fx, battle_loop.beside_the_gate_0803dea8, (x, y)


@case(0x0803DEA8)
def gate_cell_beside_the_map() -> Any:
    """(33, 5) is (13, 6) in the raw map."""
    return gate_at(33, 5, place=133)


@case(0x0803DEA8)
def gate_beside_the_map() -> Any:
    return field(castle=True), battle_loop.beside_the_gate_0803dea8, (0xFF, 0xFF)


@case(0x0803F560)
def spark_beside_the_map() -> Any:
    return field(), battle_loop._spark_0803f560, (0xFF, 0xFF)


@case(0x0804BBF0)
def ways_are_shown_already() -> Any:
    fx = field(human=(1,), chosen=187)
    fx.battle.selected_unit_overlay_latch_0200fb0c = fx.battle.selected_unit_overlay_latch_0200fb0e = 1
    return fx, battle_loop.gba_battle_rebuild_selected_unit_overlay_0804bbf0, (1,)


@case(0x0804CD3C)
def gate_is_down_after_a_turn() -> Any:
    """A saved battle goes on (0x20 of 0x02013500) with the helpers of the army, whose ring is empty; then the city is lost."""
    fx = field(castle=True)
    fx.state.runtime_flags_02013500 |= 0x20
    battle_records.put_city(fx.state, 0x11, b"\0")
    fx.state.write(0x0200F724, bytes((4, 3, 0, 0xFF, 0xFF, 0xFF, 0xFF, 0)))
    battle_byte(fx, 2, 4)
    return fx, battle_loop.gba_battle_hcom_turn_order_loop_0804cd3c, ()


@case(0x080480E4)
def nobody_carries_the_food() -> Any:
    """The garrison has no unit: the bit 0x40 goes to the leader named by the record 0xFFFF, which is the officer behind 399."""
    fx = field()
    battle_records.put_city(fx.state, 0, b"\xFF\xFF")
    commands._gba_a_put(fx.state, 399, 0, 154, 2)
    return fx, battle_loop._battle_auto_food_carrier_080480e4, (0,)


@case(0x080480E4)
def nobody_carries_the_food_and_nobody_leads_him() -> Any:
    """Officer 399 is the last of his list: the bit lies in the byte of his force."""
    fx = field()
    battle_records.put_city(fx.state, 0, b"\xFF\xFF")
    commands._gba_a_put(fx.state, 399, 0, NONE, 2)
    commands._gba_a_put(fx.state, 399, 0x0A, 5)
    return fx, battle_loop._battle_auto_food_carrier_080480e4, (0,)


@case(0x08049100)
def late_units_without_a_cell() -> Any:
    """Somebody stands on every cell of the map."""
    fx = lift(field(army=3), 179)
    for cell in range(220):
        if battle_records.occupant_0803df98(fx.state, cell % 20, cell // 20) == NONE:
            commands._gba_battle_put_0200f450(fx.state, 0x16 + 2 * cell, (187).to_bytes(2, "little"))
    return fx, battle_opening.late_units_08049100, (1,)


@case(0x0801E1E0)
def barred_from_traps() -> Any:
    """The officer with the key 0x26 serves the ruler with the key 0x69; the scenario allows it, 0x02013A82 bit 0."""
    fx = field()
    fx.state.memory[0x13A82] |= 1
    profile(fx, 16, 38)
    profile(fx, commands.gba_officer_force_valid_word_08009000(fx.state, 16), 104)
    return fx, battle_opening._barred_from_traps_0801e1e0, (16,)


@case(0x0801E1E0)
def traps_for_another_ruler() -> Any:
    """The officer with the key 0x26 serves a ruler of another family who has not the key 0x69."""
    fx = field()
    profile(fx, 16, 38)
    return fx, battle_opening._barred_from_traps_0801e1e0, (16,)


@case(0x08048BC4)
def brushwood_refused() -> Any:
    return field(human=(0,)), battle_opening.brushwood_08048bc4, (30,)


@case(0x0804900C)
def search_beside_the_pits() -> Any:
    """The strategist has little wit: he names a neighbour cell of a pit."""
    fx = strategist(field(human=(1,)), 187)
    battle_opening.dig_by_rule_080485b0(fx.state, 5)
    ability(fx, 187, intelligence=30)
    return fx, battle_opening.search_0804900c, ()


@case(0x08049778)
def garrison_of_nobody() -> Any:
    """The city has no officer: the packet names none, and the mark of the commander goes to the owner byte of officer 399."""
    fx = stores(unopened(castle=True), 90, 40)
    city = bytes(fx.battle.gba_current_battle_work_raw)[7]
    for officer in commands._gba_city_selector_ids_0800a9e4(fx.state, city, 0x10):
        commands._gba_leave_posts_080097ac(fx.state, city, officer)
    return fx, battle_opening.garrison_08049778, ()


@case(0x08049394)
def garrison_asked_for_again() -> Any:
    """The way back is closed in the editor, 0x080B88FA."""
    return stores(unopened(castle=True, human=(0,)), 90, 40), battle_opening.garrison_by_player_08049394, ()


@case(0x08049CB4)
def regroup_asked_for_again() -> Any:
    """The way back is closed in the editor, 0x080B8D1A."""
    return field(human=(1,)), battle_opening.regroup_by_player_08049cb4, ()


@case(0x08053E98)
def stone_among_the_wounded() -> Any:
    """Everybody of the unit is wounded already, runtime-B +0x08."""
    fx = field(army=3)
    join_units(fx, 187, 16)
    for officer in (187, 16):
        bits(fx, officer, 0x108, 2)
    return fx, battle_orders._hurt_08053e98, (187,)


@case(0x0804B410)
def unit_of_somebody_else() -> Any:
    fx = field(human=(1,))
    battle_byte(fx, 2, 3)
    return fx, battle_player._delegate_unit_0804b410, (30,)


def nobody_stands_at(x: int, y: int) -> Any:
    """The cell of the number 0xFFFF lies in the runtime-A record of officer 398, +0x0E and +0x0F; the map is a lake."""
    fx, _function, _args = draw_cell_on_a_lake()
    commands._gba_a_put(fx.state, 398, 0x0E, x | y << 8, 2)
    battle_records.burn_0803e968(fx.state, 10, 6, True)
    return fx


@case(0x0805CF0C)
def nobody_beside_a_lake() -> Any:
    return nobody_stands_at(30, 5), battle_units.off_the_map_0805cf0c, (NONE,)


@case(0x0805CF0C)
def nobody_far_from_a_lake() -> Any:
    return nobody_stands_at(5, 40), battle_units.off_the_map_0805cf0c, (NONE,)


def a_way(state: Any, x: int, y: int, mode: int, budget: int) -> int:
    return battle_move.build_route_0802e7e4(state, state.battle.current_selected_officer_id, x, y, mode, budget)


@case(0x0802E7E4)
def engine_stands_on_its_target() -> Any:
    """The second cell of the ram 187 is the target of its way already."""
    fx = field(human=(1,), chosen=187)
    kind(fx, 187, 5)
    return fx, a_way, (5, 4, 1, 9)


@case(0x0802E7E4)
def way_from_a_free_cell_beside_an_enemy() -> Any:
    return field(human=(1,), chosen=187), a_way, (6, 6, 2, 9)


@case(0x0803090C)
def walk_against_a_cliff() -> Any:
    """0x0803F7B8 finds no ground on the cell (5, 3)."""
    return drawn(1, castle=True), battle_player.move_0803090c, (5, 3)


@case(0x0803090C)
def walk_onto_an_enemy() -> Any:
    """Nobody of the garrison has any morale, so none of them stops the walk (``0x0804D724``) before the last step."""
    fx = field(human=(1,), chosen=187)
    for officer in (30, 37):
        strength(fx, officer, 6000, 0, 0)
    return fx, battle_player.move_0803090c, (6, 4)


@case(0x0803090C)
def walk_and_blow_before_a_bridge() -> Any:
    """Whoever strikes at the end of his walk lets the bridge before him down as well (``0x08030EE4``)."""
    fx = field(castle=True, human=(0,), chosen=37)
    for x, y, ground in ((10, 4, 0x0C), (10, 5, 0x0C), (10, 6, 0x0C), (10, 7, 2), (10, 8, 2), (11, 7, 2)):
        low_cell(fx, x, y, ground)
    kind(fx, 37, 0)
    strength(fx, 187, 6000, 0, 0)
    return stand_at(fx, (37, 10, 8), (187, 11, 7)), battle_player.move_0803090c, (10, 7)


@case(0x08022E78)
def unit_without_men_flees_from_the_fire() -> Any:
    """Fire all around: 0x080260CC answers with the readiness, and only 0xFF goes on to 0x08022EC4."""
    fx = field(city=3, chosen=37)
    strength(fx, 37, 0, ready=0xFF)
    x, y = battle_records.cell_0805a780(fx.state, 37)
    battle_records.burn_0803e968(fx.state, x, y, True)
    for direction in range(1, 7):
        near = battle_opening.gba_battle_project_neighbor(fx.battle.terrain_low_layer, x, y, direction)
        if near:
            battle_records.burn_0803e968(fx.state, *near, True)
    battle_loop.look_at_the_battle_08023050(fx.state, 37)
    return fx, battle_loop.out_of_the_fire_08022e78, (37,)


def a_number_below(_state: Any, count: int) -> int:
    return rng.rand(count)


@case(0x08071500)
def nothing_to_draw() -> Any:
    return field(), a_number_below, (0,)


LOTS: dict[str, dict[int, str]] = {
    "acts": {
        26: "two units are told where they go when the castle takes them in",
        33: "a unit flees from the fire",
        71: "a stone wounds an officer",
        163: "an officer who changes sides takes food along",
        228: "a unit goes back to its commander",
        276: "a stone of a catapult falls where nobody stands",
        329: "thunder strikes three units",
        399: "bridges go down for a unit that stands before them",
        411: "the unit called into the castle is led by the computer like its commander",
        632: "a confused unit is drawn anew",
        702: "one of those who strike together is beaten",
        1677: "a wall cell that burns is no way up",
        1808: "the friend to follow has left the map",
        2280: "a unit of the castle attacks and stays",
        2874: "a unit that only helps waits",
        3092: "no way leads to the cell chosen before a contact",
        3414: "a unit of the army sets fire to a cell and waits",
        3537: "stones hit a gate",
        3719: "the hunter of a duel shoots",
        4598: "a side with a small share leaves the battle",
        6367: "a unit without a target waits",
        8162: "a strong enemy is sought first",
        8939: "an officer of the castle changes sides",
    },
    "acts_as_an_engine": {23: "an engine on a field has no approach (0x08026E56), so it sets fire (0x080229B0)"},
    "acts_in_the_wind": {545: "a weak enemy gets fire when nothing else can be done"},
    "ways": {0: "the table of a unit on a lake", 4: "the same in a castle"},
    "commands_on": {0: "officers without age and a number above 0x0124", 2: "eight for the command"},
    "fires_by_rule": {17: "fire between the two units", 29: "the cell between them does not burn"},
    "acts_dull": {15: "a gate that nobody can strike", 100062: "the wit of the last target is taken for a side"},
    "acts_alone": {59: "no way to a cell beside the enemy", 146: "helpers wait"},
    "acts_on_a_pass": {4: "a wall cell of a pass is left out", 339: "a step onto a wall of a pass", 403: "no cell to climb from"},
    "acts_on_bridges": {614: "the bridge behind a drawbridge has more than one cell"},
    "unit": {1: "a bridge is let down on the way", 94: "the player leaves the choice of a cell", 449: "the player chooses who takes up a duel", 936: "a blow that ends a duel at once"},
    "unit_alone": {0: "a unit without an order it could get"},
    "menu": {
        40: "the player looks at a unit",
        55: "a unit that acts for itself is taken back",
        182: "the orders of a unit beside its helpers",
        183: "the sortie puts the terrain back",
        604: "no cell is free for a sortie",
    },
    "enemy": {1: "no order against this enemy"},
    "trick": {518: "thunder of a player", 852: "a unit that is confused already"},
    "trick_on_bridges": {64: "the player rolls a stone from a wall"},
    "friendly": {0: "nobody falls for it", 3: "a friend beats the unit"},
    "fires": {15: "the fire spreads at once"},
    "together": {0: "nobody helps"},
    "duel": {62: "somebody takes up the duel unasked", 438: "an officer takes it up without leave"},
    "taken": {3: "a ruler is taken and his heir leads on"},
    "fight": {299: "who flees from a duel is caught, and what life he has runs out", 30221: "the last blow of a duel wounds"},
    "fights": {133: "a side without fighters"},
    "taunts": {50: "the mole answers"},
    "wins": {47: "one who cannot be won", 81: "a loyal officer"},
    "leaves": {25: "the player gives no way to leave"},
    "leaves_empty": {6: "nobody waits in the city"},
    "talks_late": {
        8: "the offer of peace is refused",
        47: "the enemy does not listen",
        109: "peace, and the prisoners go home",
        386: "nobody can go as an envoy",
    },
    "gives_up": {11: "the city does not give up"},
    "opens": {0: "the two rulers are good friends", 27: "the gate stays closed"},
    "takes": {19: "the city is taken"},
    "round_led": {163: "the player hears who promised to change sides"},
    "lies": {51: "the lie of the tribes"},
    "last_stand": {368: "the last fight"},
    "shoots": {0: "nobody shoots from the wall of a pass"},
    "reaches": {0: "the own cell is no aim"},
    "reaches_on_a_pass": {0: "up the wall", 4: "down the wall", 14: "nobody climbs up while the gate stands"},
    "lesson": {80000: "a player's officer learns to lead better"},
}
for _entry, _numbers in LOTS.items():
    for _number in _numbers:
        CASES[f"lot_{_entry}_{_number}"] = MAKERS[_entry][0], functools.partial(MAKERS[_entry][1], _number), ""


def ring_that_goes_round(city: int = 4) -> tuple[Any, list[int]]:
    """The last unit of the ring 0 names the one before it as the next; the units in the order of the ring. Nobody can count such units for their marks."""
    state = field(city=city).state
    ring = commands._gba_battle_ring(state, 0)
    battle_records.put(state, ring[-1], 0x0C, ring[-2])
    return SimpleNamespace(state=state, battle=None), ring


@case(0x08040110)
def commander_before_a_ring_goes_round() -> Any:
    """The ROM is done with the first commander and never sees the end that is missing."""
    fx, _ring = ring_that_goes_round()
    return fx, battle_records.primary_08040110, (0,)


@case(0x0805AA40)
def leaves_a_ring_that_goes_round() -> Any:
    """The second unit goes: the ROM reads the ring no further than to the unit before it."""
    fx, ring = ring_that_goes_round()
    return fx, commands._gba_unlink_mode_0805aa40, (ring[1],)


@case(0x0805A924)
def commander_enters_a_ring_that_goes_round() -> Any:
    """A commander stands before the first unit; only another unit is hung behind the last one."""
    fx, ring = ring_that_goes_round()
    commands._gba_unlink_mode_0805aa40(fx.state, ring[1])
    battle_records.mark(fx.state, ring[1], 0x20, True)
    return fx, commands._gba_relink_class_0805a924, (ring[1],)


def builder_on_the_wall(gate: int, city: int = 22) -> Any:
    """The second unit of the garrison can mend and stands on the wall over the gate, which has ``gate`` points."""
    fx = field(castle=True)
    skilled(fx)
    state, builder = fx.state, commands._gba_battle_ring(fx.state, 0)[1]
    wall = next(cell for cell in range(220) if battle_records.ground_0803ec88(state, cell % 20, cell // 20) == 0x0A
                and battle_records.occupant_0803df98(state, cell % 20, cell // 20) == NONE)
    stand(state, builder, wall % 20, wall // 20)
    kind(fx, builder, 0)
    battle_byte(fx, 7, city)
    city_byte(fx, 0x11, gate)
    fx.battle.current_selected_officer_id = builder
    return fx


@case(0x0802542C)
def gate_of_more_than_a_hundred_points() -> Any:
    """City 0 has a gate of 130 points: above 100 nobody mends it, and no lot is drawn."""
    fx = builder_on_the_wall(101, city=0)
    return fx, battle_loop.mends_the_gate_0802542c, (fx.battle.current_selected_officer_id,)


@case(0x08022570)
def another_defender_mends_the_gate() -> Any:
    """At 20 points and below the gate comes first in every second turn."""
    fx = builder_on_the_wall(10)
    looked_around(fx)
    return fx, battle_loop.defends_08022570, (fx.battle.current_selected_officer_id,)


@case(0x08048D28)
def pit_among_cells_for_nobody() -> Any:
    """The leader of the defenders could start on none of the six cells around: the pit itself is named."""
    fx = field()
    state, head = fx.state, commands._gba_battle_ring(fx.state, 0)[0]
    starts = [cell for cell in range(220) if battle_opening.may_stand_0803dafc(state, cell % 20, cell // 20, head)]
    pit = next(pit for pit in range(41, 180) if all(battle_opening.gba_battle_hex_distance(pit % 20, pit // 20, cell % 20, cell // 20) > 1 for cell in starts))
    return fx, battle_opening._suspects_a_cell_08048d28, (pit % 20, pit // 20, 10)


@case(0x08028CF0)
def attack_on_who_is_in_no_ring() -> Any:
    """The enemy stands on the map, and no ring names him: his name stands beside the numbers."""
    fx = field(army=3, chosen=30)
    alone = commands._gba_battle_ring(fx.state, 3)[1]
    commands._gba_unlink_mode_0805aa40(fx.state, alone)
    return fx, battle_contact.gba_battle_attack_apply_normal, (30, alone)


@case(0x080B7068)
def army_stays_with_the_prisoner() -> Any:
    """Every officer of the city marches, and somebody is imprisoned there: the player thinks better of it."""
    fx = campaign()
    state = fx.state
    packet = bytearray(army_packet(state))
    packet[0] |= 4
    for place, officer in enumerate(commands._gba_city_selector_ids_0800a9e4(state, 23, 0x10)):
        packet[4 + 2 * place:6 + 2 * place] = officer.to_bytes(2, "little")
    state.gba_war_packet_020220e8_raw = bytes(packet)
    commands._gba_city_put(state, 23, 8, 180, 2)
    return fx, army_editor._is_ready_080b7068, ()


@case(0x080934EC)
def advice_to_burn_the_stores() -> Any:
    fx = campaign()
    ability(fx, 16, intelligence=100)
    return schemer(fx, 16, 7, 9), war_command.advice_gate_080934ec, (23, 22)


@case(0x08047F40)
def commander_starts_far_from_the_army() -> Any:
    """On a pass the commander of the garrison takes the cell with the highest score of ``0x08047CD4``; the scores stay in ``0x0200F03C``."""
    fx = field()
    city_byte(fx, 0x0C, 0x16)
    commands._gba_store_terrain_layers_08047140(fx.state)
    chief = battle_records.primary_08040110(fx.state, 0)
    lift(fx, chief)
    return fx, battle_opening._by_rule_08047f40, (chief, 0)


@case(0x0803DEA8)
def gate_where_none_is() -> Any:
    return gate_at(33, 5, place=134)


@case(0x0803DEA8)
def gate_at_the_last_cell() -> Any:
    return gate_at(79, 7, place=219)


@case(0x0803DEA8)
def gate_that_is_the_acting_unit() -> Any:
    """(120, 5) is the word ``0x0200FA3C`` behind the raw map, and the officer 266 is 0x010A."""
    return gate_at(120, 5, actor=266)


@case(0x0803DEA8)
def gate_that_is_another_unit() -> Any:
    return gate_at(120, 5, actor=267)


@case(0x0803DEA8)
def gate_behind_the_maps() -> Any:
    return gate_at(127, 7)


def heights(own: int, other: int) -> Any:
    fx = record_0xffff(field(chosen=30), 25, 4)
    x, y = battle_records.cell_0805a780(fx.state, 30)
    high = bytearray(fx.battle.terrain_high_layer)
    high[105], high[20 * y + x] = own, other
    fx.battle.terrain_high_layer = bytes(high)
    return fx, battle_contact.gba_battle_position_adjusted_power, (NONE, 30, 12345)


@case(0x080288D4)
def nobody_stands_higher() -> Any:
    return heights(9, 2)


@case(0x080288D4)
def nobody_stands_lower() -> Any:
    return heights(1, 3)


@case(0x080288D4)
def nobody_stands_far_below() -> Any:
    """The place is worth nothing any more, never less."""
    return heights(0, 40)


def drawn_outside(x: int, y: int, ground: int = 0x13, *, castle: bool = False) -> Any:
    """All bits are set in the byte that ``0x0803E800`` finds for the cell."""
    fx = field(castle=castle)
    city_byte(fx, 0x0C, ground)
    at = 0x46 + (20 * y + x >> 3)
    if at < 0x64:
        city_byte(fx, at, 0xFF)
    elif at < 0x25C:
        battle_byte(fx, at - 0x64, 0xFF)
    else:
        low_cell(fx, (at - 0x25C) % 20, (at - 0x25C) // 20, 0xFF)
    return fx, battle_init.draw_cell_08035e50, (x, y)


@case(0x08035E50)
def draw_the_cell_of_who_is_gone() -> Any:
    """(255, 255) is a bit of the ground."""
    return drawn_outside(255, 255, 0x15)


@case(0x08035E50)
def draw_a_cell_behind_the_fires() -> Any:
    """(63, 9) is the first byte of the battle work."""
    return drawn_outside(63, 9)


@case(0x08035E50)
def draw_a_cell_before_the_ground() -> Any:
    return drawn_outside(67, 210)


@case(0x08035E50)
def draw_a_cell_on_the_ground() -> Any:
    """(75, 210) is the first byte of the ground."""
    return drawn_outside(75, 210)


@case(0x08035E50)
def draw_a_cell_under_the_map() -> Any:
    return drawn_outside(13, 11)


@case(0x08035E50)
def draw_a_cell_beside_the_map() -> Any:
    return drawn_outside(32, 10)


@case(0x08035E50)
def draw_a_cell_outside_on_a_field() -> Any:
    """Water puts no fire out on another map."""
    return drawn_outside(38, 10, 0x16)


@case(0x08035E50)
def draw_a_cell_outside_at_a_castle() -> Any:
    return drawn_outside(38, 10, 0x14, castle=True)


def taken_with(*numbers: int) -> Any:
    """The record 0xFFFF is taken, the head of ``numbers``, whatever memory their records are."""
    fx = record_0xffff(field(chosen=30), 9, 5, 20, behind=numbers[0])
    strength(fx, 30, 9000)
    for number, behind in zip(numbers, (*numbers[1:], NONE)):
        battle_records.put(fx.state, number, 0x0E, behind)
        battle_records.put(fx.state, number, 0x10, NONE)
    return fx, take_and_look, (30,)


def take_and_look(state: Any, actor: int) -> int:
    """The attack and the CRC-32 of the work of all cities ``0x0201A9A4`` behind it."""
    battle_contact.gba_battle_attack_apply_normal(state, actor, NONE)
    return zlib.crc32(bytes(state.gba_last_per_city_work_table_raw))


@case(0x08028CF0)
def attack_nobody_and_take_a_force() -> Any:
    """The record 567 is the relations and the target of force 12."""
    return taken_with(567)


@case(0x08028CF0)
def attack_nobody_in_front_of_a_unit() -> Any:
    """The head of the ring 0xFF is whoever stands on (14, 9): the record goes behind him."""
    fx, function, args = taken_with(567)
    beside(fx, 187, 14, 9)
    return fx, function, args


@case(0x08028CF0)
def attack_nobody_and_take_a_city() -> Any:
    return taken_with(567, 512)


@case(0x08028CF0)
def attack_nobody_and_take_the_work_of_a_city() -> Any:
    return taken_with(567, 768)


@case(0x08028CF0)
def attack_nobody_and_take_the_last_officer() -> Any:
    """400 is an officer, 401 a city; ``0x0800680C`` takes the first record for its first bytes."""
    return taken_with(400, 401)


def way_and_its_memory(state: Any, actor: int, x: int, y: int) -> tuple[int, int]:
    """``0x0802E7E4(x, y, 1, 8)`` and the CRC-32 of the grid, the words and the queue ``0x0200F03C..0x0200F3EB`` behind it."""
    battle, found = state.battle, battle_move.build_route_0802e7e4(state, actor, x, y, 1, 8)
    grid = b"".join(value.to_bytes(2, "little") for value in battle.route_score_grid)
    return found, zlib.crc32(grid + bytes(battle.gba_route_work_raw)[440:])


def way_outside(officer: int, x: int, y: int) -> Any:
    """The memory of the way is empty before."""
    fx = field(city=3, army=3, chosen=officer)
    fx.battle.gba_route_work_raw, fx.battle.route_score_grid = bytes(0x3B0), (0,) * 220
    return fx, way_and_its_memory, (officer, x, y)


@case(0x0802E7E4)
def way_outside_the_map() -> Any:
    """(25, 4) is the cell (5, 5) of the grid: the search begins there."""
    return way_outside(30, 25, 4)


@case(0x0802E7E4)
def way_into_the_word_of_its_mode() -> Any:
    """(102, 6) is the word 222, the mode: 0 ends the search at the first cell beside an enemy."""
    return way_outside(30, 102, 6)


@case(0x0802E7E4)
def way_into_the_word_of_the_side() -> Any:
    """(86, 7) is the word 226, the side: the enemies of side 1 become friends."""
    return way_outside(187, 86, 7)


@case(0x0802E7E4)
def way_into_its_queue() -> Any:
    """(127, 7) is a word of the queue behind the beginning."""
    return way_outside(30, 127, 7)


@case(0x0802E7E4)
def way_of_an_engine_outside_the_map() -> Any:
    """A ram on a field: the cell beside (20, 3) is outside too, and the enemy on (0, 4) does not stand there."""
    fx, function, args = way_outside(30, 20, 3)
    kind(fx, 30, 5)
    beside(fx, 187, 0, 4)
    return fx, function, args


def way_of_a_ram(*there: int) -> Any:
    """Before the castle on the map 0x11 (``0x0803F050``) the search for (20, 3) begins at (19, 3), where ``there`` stands."""
    fx = field(city=3, army=3, chosen=30, castle=True)
    fx.battle.gba_route_work_raw, fx.battle.route_score_grid = bytes(0x3B0), (0,) * 220
    city_byte(fx, 0x0C, 0x11)
    kind(fx, 30, 5)
    for officer in there:
        beside(fx, officer, 19, 3)
    return fx, way_and_its_memory, (30, 20, 3)


@case(0x0802E7E4)
def way_of_an_engine_to_the_edge() -> Any:
    return way_of_a_ram()


@case(0x0802E7E4)
def way_of_an_engine_to_an_enemy_at_the_edge() -> Any:
    """The words 227, 229 and 230 keep that an enemy stands at the beginning."""
    return way_of_a_ram(187)


@case(0x0802E7E4)
def way_of_an_engine_to_a_friend_at_the_edge() -> Any:
    return way_of_a_ram(37)


@case(0x0802E7E4)
def way_of_an_engine_that_has_arrived() -> Any:
    return way_of_a_ram(30)


def way_under_the_map(officer: int, other: int, y: int, turn: int) -> Any:
    """(102, 6) is the word 222, its cell (2, 11); ``other`` stands above it.  The readiness ``+0x16`` counts, not the stamina behind it."""
    fx, function, args = way_outside(officer, 102, 6)
    beside(fx, other, 2, y)
    low_cell(fx, 2, 10, 1)
    battle_records.put(fx.state, officer, 0x16, 10)
    battle_byte(fx, 2, turn)
    return fx, function, args


@case(0x0802E7E4)
def way_that_ends_beside_an_enemy() -> Any:
    """The unit can reach the cell (2, 10) beside the enemy: it costs 0xFFFA and counts as the readiness."""
    return way_under_the_map(30, 187, 9, 0)


@case(0x0802E7E4)
def way_that_begins_beside_an_enemy() -> Any:
    """The search does not go on from a cell beside an enemy of the side to move."""
    return way_under_the_map(187, 30, 10, 3)


@case(0x0802E7E4)
def way_in_the_turn_of_the_other_side() -> Any:
    """Side 0 moves and the unit belongs to side 1: 30 is no enemy of the side to move, and the search goes on."""
    return way_under_the_map(187, 30, 10, 0)


@case(0x0802E7E4)
def way_that_begins_beside_a_friend() -> Any:
    """The army 2 to move, a helper, belongs to side 0 too."""
    return way_under_the_map(30, 37, 10, 2)


@case(0x0802E7E4)
def way_that_passes_a_friend_beside_an_enemy() -> Any:
    """The only cell beside (2, 11) is (2, 10): a friend on it lets the unit pass, though an enemy stands at (2, 9)."""
    fx, function, args = way_under_the_map(30, 187, 9, 0)
    beside(fx, 37, 2, 10)
    return fx, function, args


@case(0x0802E7E4)
def way_from_under_the_map() -> Any:
    """(2, 11) itself: nobody is looked for behind the last row."""
    return way_outside(30, 2, 11)


@case(0x0802E7E4)
def way_of_horses_over_wild_ground() -> Any:
    """Every kind of ground; no way leads over some of them."""
    fx, function, args = way_outside(30, 25, 4)
    kind(fx, 30, 1)
    for at in range(0, 220, 3):
        low_cell(fx, at % 20, at // 20, at // 3 % 16)
    return fx, function, args


@case(0x0802E7E4)
def way_outside_a_castle() -> Any:
    fx = field(city=3, army=3, chosen=187, castle=True)
    fx.battle.gba_route_work_raw, fx.battle.route_score_grid = bytes(0x3B0), (0,) * 220
    kind(fx, 187, 1)
    return fx, way_and_its_memory, (187, 20, 5)


@case(0x0802E7E4)
def way_into_the_word_of_its_mode_for_the_attackers() -> Any:
    """The readiness ``+0x16`` counts, not the stamina behind it; the side to move is the other one."""
    fx, function, args = way_outside(187, 102, 6)
    battle_records.put(fx.state, 187, 0x17, 0, 1)
    battle_byte(fx, 2, 3)
    return fx, function, args


def together(men: int, own: int, mode: int | None = None) -> Any:
    """Three units of a side around the cell (9, 5) of the record; 0x08029784 takes those of side 0, or of side 1 when the record has a mode of side 0."""
    fx = field(city=4, army=4, chosen=30)
    three = (30, 37, 38) if mode is None or mode > 2 else (187, 16, 179)
    for place, officer in enumerate((30, 37, 38, 187, 16, 179)):  # the others stand far away
        beside(fx, officer, 2 * place, 9)
    for officer, (x, y) in zip(three, ((9, 4), (9, 6), (8, 5))):
        beside(fx, officer, x, y)
        strength(fx, officer, own)
    return record_0xffff(fx, 9, 5, men, mode=mode), battle_contact.gba_battle_cooperative_handler_08029bd4, (three[0], NONE)


@case(0x08029BD4)
def attack_nobody_together() -> Any:
    return together(9000, 5000)


@case(0x08029BD4)
def attack_nobody_together_outside_the_map() -> Any:
    """Two of the units at the edge stand beside (20, 3); its ground and height are those of (0, 4)."""
    fx, function, _args = together(9000, 5000)
    for officer, y in ((30, 2), (37, 3), (38, 4)):
        beside(fx, officer, 19, y)
    high = bytearray(fx.battle.terrain_high_layer)
    high[80] = 3
    fx.battle.terrain_high_layer = bytes(high)
    return record_0xffff(fx, 20, 3, 9000), function, (37, NONE)


@case(0x08029BD4)
def attack_nobody_together_who_is_strong() -> Any:
    return together(30000, 6000)


@case(0x08029BD4)
def attack_nobody_together_with_few_men() -> Any:
    """One man more in the sum of the helpers makes another block."""
    return together(109, 40)


@case(0x08029BD4)
def attack_nobody_together_with_too_many() -> Any:
    """50000 times 50000 is a negative word."""
    return together(50000, 50000)


@case(0x08029BD4)
def attack_nobody_together_who_is_taken() -> Any:
    return together(300, 5000)


@case(0x08029BD4)
def attack_nobody_together_and_be_taken() -> Any:
    return together(60000, 60, 0)


@case(0x08029BD4)
def attack_nobody_together_and_lose_a_unit() -> Any:
    """The first helper without men and his follower are captured."""
    fx, function, args = together(60000, 60, 0)
    join_units(fx, 16, 181)
    return fx, function, args


def six_together(men: int, own: int) -> Any:
    """Units on all six cells beside (9, 5): the five of the city and one of a helper army, mode 1."""
    fx = field(city=5, army=4, chosen=30)
    battle_records.put(fx.state, 187, 0x1A, battle_records.half(fx.state, 187, 0x1A) & ~0x0700 | 0x0200)
    everyone = [officer.id for side in (fx.attackers, fx.defenders) for officer, _unit in side]
    for place, officer in enumerate(everyone):  # the others stand far away
        beside(fx, officer, 2 * place, 8)
    for officer, (x, y) in zip([officer for officer in everyone if battle_records.side_0805bd18(fx.state, officer) == 0],
                               ((9, 4), (9, 6), (8, 5), (10, 5), (8, 6), (10, 6))):
        beside(fx, officer, x, y)
        strength(fx, officer, own)
    return record_0xffff(fx, 9, 5, men), battle_contact.gba_battle_cooperative_handler_08029bd4, (30, NONE)


@case(0x08029BD4)
def attack_nobody_together_from_all_sides() -> Any:
    return six_together(30000, 5000)


@case(0x08029BD4)
def attack_nobody_together_from_all_sides_who_is_taken() -> Any:
    """He has no men behind the third blow; three units of the six do not strike."""
    return six_together(900, 3000)


@case(0x08029BD4)
def attack_nobody_together_with_a_helper_army() -> Any:
    """Who strikes last takes the record for his own mode, here the helper army of the city, and not for the mode of the acting unit."""
    fx, function, _args = together(300, 5000)
    battle_records.put(fx.state, 30, 0x1A, battle_records.half(fx.state, 30, 0x1A) & ~0x0700 | 0x0200)
    return fx, function, (37, NONE)


@case(0x08029BD4)
def attack_nobody_together_beside_who_has_acted() -> Any:
    """0x08029784 leaves out 37, who has acted already (0x80), and 38, who is confused (0x0800)."""
    fx, function, args = together(9000, 5000)
    battle_records.put(fx.state, 37, 0x1A, battle_records.half(fx.state, 37, 0x1A) | 0x80)
    battle_records.put(fx.state, 38, 0x1A, battle_records.half(fx.state, 38, 0x1A) | 0x0800)
    beside(fx, 70, 10, 5)
    strength(fx, 70, 5000)
    return fx, function, args


@case(0x08029BD4)
def attack_nobody_together_with_other_luck() -> Any:
    return together(9000, 5000)


@case(0x08028CF0)
def attack_nobody_with_other_luck() -> Any:
    return attack_nobody_with_soldiers()


@case(0x08028CF0)
def attack_nobody_with_one_soldier() -> Any:
    """The record without men is taken; the unit that lost its last soldier too stays where it is."""
    fx = field(chosen=30)
    strength(fx, 30, 1)
    return record_0xffff(fx, 9, 5), battle_contact.gba_battle_attack_apply_normal, (30, NONE)


@case(0x08028CF0)
def attack_nobody_and_be_taken_by_a_helper_army() -> Any:
    fx = field(city=3, chosen=38)
    strength(fx, 38, 30)
    return record_0xffff(fx, 9, 5, 20000, mode=4), battle_contact.gba_battle_attack_apply_normal, (38, NONE)


def choice_against_nobody(state: Any, actor: int) -> int:
    """``0x08026BA0(0xFFFF)`` of the acting unit."""
    return int(battle_loop._goes_for_the_chief(state, actor))


def looked(fx: Any, actor: int) -> Any:
    """``0x08023050`` looks for the commanders before a unit chooses: the ring of the other side has none."""
    battle_records.put(fx.state, 187, 0x1A, battle_records.half(fx.state, 187, 0x1A) & ~0x20)
    battle_loop.look_at_the_battle_08023050(fx.state, actor)
    if fx.battle.estimate_0200efb0.enemy_chief != NONE:
        raise AssertionError(f"0x0200EFBE is not 0xFFFF: {fx.battle.estimate_0200efb0}")
    return fx


def two_beside(leadership: int, men: int = 0) -> Any:
    """30 and 37 stand beside the record, 38 far away."""
    fx, _function, args = together(men, 5000)
    beside(fx, 38, 3, 1)
    kind(fx, 30, 0)
    ability(fx, 30, leadership=leadership)
    return looked(fx, 30), choice_against_nobody, args[:1]


@case(0x08026BA0)
def two_attack_nobody_together() -> Any:
    """0x08026DE4 wants more than 0x45, 0x08026DFC more than one unit."""
    return two_beside(0x46)


@case(0x08026BA0)
def two_do_not_attack_nobody_together() -> Any:
    return two_beside(0x45)


def stone(cell: tuple[int, int], ground: int, height: int, *, own: tuple[int, int] = (9, 5)) -> Any:
    """A catapult looks for a cell from which it reaches the record; ``ground`` and ``height`` are what the maps hold for its cell."""
    fx = field(city=2, chosen=30)
    for place, officer in enumerate((37, 187, 16)):
        beside(fx, officer, 2 * place, 1)
    kind(fx, 30, 6)
    beside(fx, 30, *own)
    x, y = cell
    fx.state.write(0x0200F648 + x + 20 * y, bytes((ground,)))
    fx.state.write(0x0200F884 + x + 20 * y, bytes((height,)))
    return looked(record_0xffff(fx, x, y), 30), choice_against_nobody, (30,)


@case(0x08026BA0)
def catapult_goes_to_nobody_beside_the_map() -> Any:
    """(22, 5) is (2, 6) in the maps: a gate that stands three steps higher."""
    return stone((22, 5), 0x0F, 3)


@case(0x08026BA0)
def catapult_goes_to_nobody_far_away() -> Any:
    """The height of (56, 9) is the byte 0xFF of the raw map: the squares of 40 and of 253 are 73 in the half that 0x0802D9BC keeps."""
    return stone((56, 9), 0x0F, 0xFF)


def way_and_the_city(state: Any, actor: int, x: int, y: int) -> tuple[int, int, int, int]:
    """The way, its memory, the city of the battle ``0x0200F457`` and the strength ``0x081E3938`` of its gate."""
    return *way_and_its_memory(state, actor, x, y), battle_records.city_0200f457(state), battle_orders._whole_gate_081e3938(state)


@case(0x0802E7E4)
def way_into_the_city_of_the_battle() -> Any:
    """The place 525 is ``0x0200F456``: the battle is at the city 0 from now on."""
    fx, _function, args = way_outside(30, 205, 16)
    return fx, way_and_the_city, args


@case(0x0802E7E4)
def way_into_the_mode_of_the_turn() -> Any:
    """The place 523 is ``0x0200F452``: the mode 0 has the turn already, the wind behind it goes down."""
    fx, function, args = way_outside(30, 203, 16)
    battle_byte(fx, 3, 2)
    return fx, function, args


@case(0x0802E7E4)
def way_into_the_first_ring() -> Any:
    """The place 472 is ``0x0200F3EC``: the ring of side 0 begins with the officer 0."""
    return way_outside(30, 152, 16)


@case(0x0802E7E4)
def way_into_the_first_list_of_captives() -> Any:
    """The place 487 is ``0x0200F40A``: the first captive is the officer 0."""
    return way_outside(30, 167, 16)


@case(0x0802E7E4)
def way_into_the_mode_of_a_turn_that_is_not_0() -> Any:
    """The place 523 is ``0x0200F452``: the mode 3 has the turn, and the mode 0 gets it."""
    fx, function, args = way_outside(187, 203, 16)
    battle_byte(fx, 2, 3)
    return fx, function, args


@case(0x0802E7E4)
def way_into_the_first_cell() -> Any:
    """The place 533 is ``0x0200F466``: the officer 0 stands on the cell (0, 0)."""
    return way_outside(30, 213, 16)


@case(0x0805DBFC)
def new_chief_is_nobody() -> Any:
    """No unit of the ring stands on the map: ``0x0805D8B4`` gives ``0xFFFF``, and that record gets the mark of the commander."""
    fx = field(army=3)
    for officer in commands._gba_battle_ring(fx.state, 3):
        battle_records.mark(fx.state, officer, battle_records.ON_MAP, False)
    fx.state.get_officer(399).force_id = 5  # the byte behind which the word +0x1A of the record 0xFFFF begins
    return fx, battle_units.new_chief_0805dbfc, (187, 1)


def thunder_without_an_enemy(left: int) -> Any:
    """Nobody of the other side stands on the map: ``0x08071500(0)`` is 0 without a draw, and ``0x08055ED2`` takes the first halfword of
    ``0x020106A8``, which an earlier list has left there."""
    fx = lift(field(human=(0,)), 187, 16)
    rested(fx)
    fx.state.write(0x020106A8, left.to_bytes(2, "little"))
    return fx, battle_orders.thunder_080562d4, (30,)


@case(0x080562D4)
def thunder_strikes_who_waits() -> Any:
    return thunder_without_an_enemy(187)


@case(0x080562D4)
def thunder_strikes_a_comrade() -> Any:
    return thunder_without_an_enemy(37)


@case(0x080562D4)
def thunder_strikes_nobody() -> Any:
    """The list was empty: ``0xFFFF`` stood in its first place."""
    return thunder_without_an_enemy(NONE)


@case(0x0804787C)
def place_unit_that_comes_out() -> Any:
    """``*0x0200FD22`` is 1 while the garrison comes out of its city: the turn of the unit is over at once."""
    fx = lift(field(human=(1,)), 187)
    fx.state.write(0x0200FD22, b"\x01\x00")
    return fx, battle_opening.place_unit_0804787c, (187, 1)


@case(0x080273A8)
def sortie_of_nobody() -> Any:
    """``0x0800A9E4`` lists nobody: the men of the city go into the record of the officer 0xFFFF."""
    fx = stores(field(castle=True), 200, 90)
    city = bytes(fx.battle.gba_current_battle_work_raw)[7]
    for officer in commands._gba_city_selector_ids_0800a9e4(fx.state, city, 0x10):
        commands._gba_leave_posts_080097ac(fx.state, city, officer)
    return fx, battle_loop.officers_join_080273a8, (0,)


@case(0x08049778)
def garrison_of_nobody_marks_the_owner() -> Any:
    """The packet has no commander, and ``0x080B7FAC`` marks the officer 0xFFFF: ``0x020159AA`` is officer 399 ``+0x0A``."""
    fx, function, args = garrison_of_nobody()
    stores(fx, 200, 90)
    fx.state.write(0x020159AA, b"\x01")
    return fx, function, args


@case(0x08007D8C)
def wound_of_nobody() -> Any:
    """``0x0800680C`` gives the first record for 0xFFFF."""
    return field(chosen=30), commands._gba_set_wound_08007d8c, (NONE, 3)


@case(0x08006F48)
def force_of_the_last_officer() -> Any:
    """400 is an officer: his own record, not the first."""
    fx = field(chosen=30)
    fx.state.get_officer(1).force_id, fx.state.get_officer(400).force_id = 3, 7
    return fx, commands._gba_officer_owner_force_08006f48, (400,)


def army_under_another() -> Any:
    """The ruler 187 is no commander here; the commander has one officer more, and two of the three are weak."""
    fx = field(army=4)
    ruler, commander, behind, last = commands._gba_battle_ring(fx.state, 3)
    battle_records.chief_0805bf08(fx.state, ruler, False)
    battle_records.chief_0805bf08(fx.state, commander, True)
    join_units(fx, commander, behind)
    for officer in (commander, last):
        ability(fx, officer, martial=30, intelligence=30)
    return fx


@case(0x0805E3FC)
def ruler_taken_and_his_commander_too() -> Any:
    return army_under_another(), battle_units.ruler_taken_0805e3fc, (187, 0, 1, 1)


@case(0x0805F198)
def ruler_killed_and_his_commander_taken() -> Any:
    return army_under_another(), battle_units.killed_0805f198, (187, 30)


@case(0x0805F198)
def killed_ruler_with_a_unit() -> Any:
    """The next of his unit leads it; while ``0x0200FDD8`` is 1 nobody becomes the commander."""
    fx = field(army=4)
    join_units(fx, *commands._gba_battle_ring(fx.state, 3)[:3])
    return fx, battle_units.killed_0805f198, (187, 30)


@case(0x0805F198)
def killed_ruler_in_the_unit_of_another() -> Any:
    """``0x0805EF18`` does not ask who leads the unit."""
    fx = field(army=4)
    ruler, commander, *_others = commands._gba_battle_ring(fx.state, 3)
    join_units(fx, commander, ruler)
    return fx, battle_units.killed_0805f198, (187, 30)


@case(0x0805F198)
def killed_ruler_between_two_of_a_unit() -> Any:
    fx = field(army=4)
    ruler, commander, behind, _last = commands._gba_battle_ring(fx.state, 3)
    join_units(fx, commander, ruler, behind)
    return fx, battle_units.killed_0805f198, (187, 30)


def small_units(state: Any, source: int, target: int, mode: int, officers: tuple[int, ...], men_100: int, gold: int = 0, food: int = 0, relief: int = 0) -> None:
    """``0x080969F0``: an army of ``source`` with a unit for each of ``officers``; with ``relief`` it joins a war that waits for its next month."""
    packet = bytearray(commands.gba_war_packet_build_080971f4(state, source, mode, 10, 5, relief))
    packet[4:0x22] = b"".join(officer.to_bytes(2, "little") + b"\xff" * 4 for officer in officers).ljust(0x1E, b"\xff")
    packet[0x28:0x28 + 2 * len(officers)] = men_100.to_bytes(2, "little") * len(officers)
    packet[0x32:0x34] = (int.from_bytes(packet[0x32:0x34], "little") - men_100 * len(officers)).to_bytes(2, "little")
    commands._gba_march_080969f0(state, source, target, bytes(packet), officers[0], gold, food, 0, 0, relief)
    state.gba_war_packet_020220e8_raw = bytes(packet)


@case(0x0804D1D4)
def war_that_fills_its_road() -> Any:
    """Scenario 0: four units of 南皮, whose ruler is a player, against three of 平原 that come out.  The player gives no order for 30 rounds.

    The war goes on in the next month, and somebody stands on every one of the five start cells of his road.
    """
    fixture.set_language("chs")
    state = fixture.build_scenario(0)
    rng._state = state
    for city, soldiers in ((4, 2400), (5, 2000)):
        commands._gba_set_city_field(state, city, 0x16, soldiers)
        commands._gba_set_city_field(state, city, 0x14, 30000)
    state.write(0x0201351D, bytes(force == 2 for force in range(25)))
    commands._gba_break_by_attack_08096678(state, 2, 7)
    small_units(state, 4, 5, 3, (4, 6, 8, 21), 300, 1000, 20000)
    battle_records.put_city(state, 0x10, b"\1")
    small_units(state, 5, 5, 0, (26, 33, 104), 300)
    commands.gba_war_city_work_lane_0803fb38(state, 5, 4)
    commands._gba_defence_opens_08093288(state, 7)
    return SimpleNamespace(state=state, battle=None), battle_scene.battle_scene_0804d1d4, ()


@functools.lru_cache(maxsize=None)
def road_is_full() -> bytes:
    """The work memory after ``war_that_fills_its_road``."""
    fx, function, args = war_that_fills_its_road()
    run = ROM_RUNS["war_that_fills_its_road"]
    answers = iter(run.asked)
    rng.set_seed32(run.seed)
    with commands.gba_player_console(lambda _detail: next(answers)[1]):
        function(fx.state, *args)
    return bytes(fx.state.view)


def second_month(relief: bool = True) -> Any:
    """The next month of that war; the ``relief`` of 34 finds no start cell, ``0x08049100``, and waits beside the map."""
    fixture.set_language("chs")
    state = fixture.build_scenario(0)
    state.view[:] = road_is_full()
    rng._state = state
    if relief:
        small_units(state, 4, 5, 3, (34,), 50, relief=1)
    return SimpleNamespace(state=state, battle=None), battle_scene.battle_month_0807f038, (5,)


@case(0x0807F038)
def last_commander_flees_without_a_heir() -> Any:
    """The commander 6 falls, 21 and at last the new commander 8 retreat, and 8 is caught: the list ``0x0805DCBA`` has six blank lines.

    ``0x020106A8`` begins with ``0xFFFF``, the end mark of the empty list: nobody gets the mark of the commander.
    """
    return second_month()


@case(0x0807F038)
def last_commander_flees_and_one_who_left_follows() -> Any:
    """The second blank line still holds 21, who had retreated: he keeps the mark ``0x20`` in his city."""
    return second_month()


@case(0x0807F038)
def last_commander_flees_and_one_at_home_follows() -> Any:
    """The fifth blank line still holds 98, who is in no battle."""
    return second_month()


@case(0x0807F038)
def last_commander_flees_and_a_prisoner_follows() -> Any:
    """21 is caught before 8 is, and the second blank line still holds him: the prisoner stands in the ring and in the list of the prisoners.

    The two chains are one after that: 21 and 8 are asked for a city like units and get home.  At the end 21 is in the list of 南皮 and among the
    prisoners of 平原, which his own byte names; 34, 8 and 6, who came home behind him, are in the list of no city.
    """
    return second_month()


@case(0x0807F038)
def last_commander_loses_a_duel() -> Any:
    """``0x0802AFBC`` -> ``0x0805E788``: the loser is taken while only 34 is left, beside the map."""
    return second_month()


@case(0x0807F038)
def last_commander_dies_in_a_duel() -> Any:
    """``0x0802AFBC`` -> ``0x0805F198``."""
    return second_month()


@case(0x0807F038)
def last_commander_flees_before_a_unit_on_the_map() -> Any:
    """One round later a start cell is free: 34 stands on the map, ``0x08040834`` counts one unit, and nobody is asked."""
    return second_month()


@case(0x0807F038)
def last_commander_flees_alone() -> Any:
    """Without a relief the ring is empty: ``0x0805DC46`` ends the function."""
    return second_month(relief=False)


def nobody_on_the_map() -> Any:
    """The units of the ring 3 (187, 16, 179) wait beside the map; ``0x020106A8`` holds what an older list left."""
    fx = lift(field(army=3, human=(1,)), 187, 16, 179)
    fx.state.write(0x020106A8, b"".join(officer.to_bytes(2, "little") for officer in (30, 37, 16, 187, 179, 38)))
    return fx, battle_units.new_chief_0805dbfc, (187, 1)


@case(0x0805DBFC)
def new_chief_from_the_first_blank_line() -> Any:
    return nobody_on_the_map()


@case(0x0805DBFC)
def new_chief_is_an_enemy() -> Any:
    """The unit 37 of the city goes to the front of its own ring 0 and has the mark ``0x20`` beside its real commander."""
    return nobody_on_the_map()


@case(0x0805DBFC)
def new_chief_waits_beside_the_map() -> Any:
    return nobody_on_the_map()


@case(0x0805DBFC)
def new_chief_is_the_old_one() -> Any:
    """``0x0805DCEE`` gives the mark first and takes it from the old commander after that: nobody has it."""
    return nobody_on_the_map()


@case(0x0805DBFC)
def new_chief_is_in_no_battle() -> Any:
    return nobody_on_the_map()


@case(0x08031CA8)
def last_commander_is_persuaded() -> Any:
    """The commander 16 has a unit for himself, the ruler 187 and 179 wait beside the map: ``0x080319C2`` asks for a new one."""
    fx = lift(field(army=3, human=(1,), chosen=30), 187, 179)
    battle_records.chief_0805bf08(fx.state, 187, False)
    battle_records.chief_0805bf08(fx.state, 16, True)
    fx.state.get_officer(16).loyalty = 30
    commands._gba_b_put(fx.state, 16, 0x01, 0xFF)
    fx.state.get_officer(16).runtime_flags = 0
    fx.state.write(0x020106A8, b"".join(officer.to_bytes(2, "little") for officer in (30, 37, 179, 187)))
    return fx, battle_orders.persuade_08031ca8, (30, 16)


@case(0x0805A528)
def envoy_from_a_blank_line() -> Any:
    """No unit of the garrison stands on the map: the list ``0x0805927C`` is empty, and its third line holds 187 of the enemy."""
    fx, function, args = MAKERS["talks_late"][1](386)
    fx.state.write(0x020106A8, b"".join(officer.to_bytes(2, "little") for officer in (30, 37, 187)))
    return fx, function, args


ROM_RUNS: dict[str, Run] = {
    "envoy_from_a_blank_line": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 1990), (0x08059ED0, 1435), (0x0805927C, 2)), 0, 0x6357214A,
        "seed+00=7EBC54BF",
    ),
    "war_that_fills_its_road": Run(
        0x3030FD00, (
            (0x080478D0, 78), (0x080478D0, 79), (0x080478D0, 98), (0x080478D0, 99), (0x0804807C, 78), (0x0804C264, NONE), (0x0804AF7C, 1),
            (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE),
            (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1),
            (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0805DCBA, 0),
            (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE),
            (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1),
            (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE),
            (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1),
            (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1), (0x0804C264, NONE),
            (0x0804AF7C, 1), (0x0804C264, NONE), (0x0804AF7C, 1),
        ), None, 0x137332C0,
        "b4+08=80 b4+0C=FFFF b4+12=00000000 b4+17=64 b4+1A=80 b6+08=80 b6+0A=1303 b6+12=0202 b6+15=00 "
        "b6+17=64 b6+1A=28 b8+08=80 b8+0A=1204 b8+12=F70C b8+15=00 b8+17=64 b8+1A=08 b21+08=80 b21+0A=1304 "
        "b21+12=886D b21+15=00 b21+17=64 b21+1A=08 b26+07=0E80 b26+0A=1203 b26+12=9C6D b26+15=28 b26+17=64 "
        "b26+1A=E8 b33+07=2180 b33+0A=1102 b33+12=8B04 b33+15=28 b33+17=64 b33+1A=88 b104+07=3080 "
        "b104+0A=1302 b104+12=D60E b104+15=28 b104+17=64 b104+1A=88 city5+57=01 city_work+06=06 "
        "city_work+0D=02 city_work+1E=0400 city_work+2E=75350000 saved+1F4=1A saved+1F6=FFFFFFFF06 "
        "saved+1FC=FFFFFFFF1D02 saved+204=01 saved+212=04 saved+214=FFFFFFFFFFFFFFFFFFFF saved+220=E8037535 "
        "saved+226=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF summary+28=1A summary+2A=06 summary+2C=07FF02FF "
        "seed+00=7393B12F",
    ),
    "last_commander_flees_without_a_heir": Run(
        0x4BAF2E89, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 98), (0x08032F54, 1),
            (0x08057F26, 1), (0x08057D02, 0), (0x0805DCBA, 0), (0x08057D02, 0),
        ), None, 0x93378194,
        "a4+00=0800 a4+09=05 a4+11=42 a6+11=40 a8+09=05 a8+11=42 a21+00=2200 a21+11=40 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a34+00=0600 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 "
        "b6+0A=FFFFFFFF b6+12=000000 b6+1A=0000 b8+0A=FFFFFFFF b8+12=000000 b8+1A=0000 b21+0A=FFFFFFFF "
        "b21+12=000000 b21+1A=8000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=22 b33+0A=FFFFFFFF "
        "b33+12=00000000 b33+1A=8000 b34+12=00000000 b34+1A=8000 b104+07=32 b104+0A=FFFF b104+12=00000000 "
        "b104+1A=8000 city4+16=6E05 city4+1F=1E city5+08=0400 city5+12=F811A5AA9305 city5+1F=3E city5+57=00 "
        "force2+0C=6E05 force2+15=17 force7+0C=9305 city_work+00=FFFF city_work+06=FFFF city_work+0D=01 "
        "city_work+1E=FFFF city_work+2C=00000000 summary+28=FFFFFFFFFF summary+2E=FF seed+00=3F968CA5",
    ),
    "last_commander_flees_and_one_who_left_follows": Run(
        0x4BAF2E89, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 98), (0x08032F54, 1),
            (0x08057F26, 1), (0x08057D02, 0), (0x0805DCBA, 1), (0x08057D02, 0),
        ), None, 0x93378194,
        "a4+00=0800 a4+09=05 a4+11=42 a6+11=40 a8+09=05 a8+11=42 a21+00=2200 a21+11=40 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a34+00=0600 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 "
        "b6+0A=FFFFFFFF b6+12=000000 b6+1A=0000 b8+0A=FFFFFFFF b8+12=000000 b8+1A=0000 b21+0A=FFFFFFFF "
        "b21+12=000000 b21+1A=A000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=22 b33+0A=FFFFFFFF "
        "b33+12=00000000 b33+1A=8000 b34+12=00000000 b34+1A=8000 b104+07=32 b104+0A=FFFF b104+12=00000000 "
        "b104+1A=8000 city4+16=6E05 city4+1F=1E city5+08=0400 city5+12=F811A5AA9305 city5+1F=3E city5+57=00 "
        "force2+0C=6E05 force2+15=17 force7+0C=9305 city_work+00=FFFF city_work+06=FFFF city_work+0D=01 "
        "city_work+1E=FFFF city_work+2C=00000000 summary+28=FFFFFFFFFF summary+2E=FF seed+00=3F968CA5",
    ),
    "last_commander_flees_and_one_at_home_follows": Run(
        0x4BAF2E89, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 98), (0x08032F54, 1),
            (0x08057F26, 1), (0x08057D02, 0), (0x0805DCBA, 4), (0x08057D02, 0),
        ), None, 0x93378194,
        "a4+00=0800 a4+09=05 a4+11=42 a6+11=40 a8+09=05 a8+11=42 a21+00=2200 a21+11=40 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a34+00=0600 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 "
        "b6+0A=FFFFFFFF b6+12=000000 b6+1A=0000 b8+0A=FFFFFFFF b8+12=000000 b8+1A=0000 b21+0A=FFFFFFFF "
        "b21+12=000000 b21+1A=8000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=22 b33+0A=FFFFFFFF "
        "b33+12=00000000 b33+1A=8000 b34+12=00000000 b34+1A=8000 b98+1A=20 b104+07=32 b104+0A=FFFF "
        "b104+12=00000000 b104+1A=8000 city4+16=6E05 city4+1F=1E city5+08=0400 city5+12=F811A5AA9305 "
        "city5+1F=3E city5+57=00 force2+0C=6E05 force2+15=17 force7+0C=9305 city_work+00=FFFF "
        "city_work+06=FFFF city_work+0D=01 city_work+1E=FFFF city_work+2C=00000000 summary+28=FFFFFFFFFF "
        "summary+2E=FF seed+00=3F968CA5",
    ),
    "last_commander_flees_and_a_prisoner_follows": Run(
        0x3030FD00, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 98), (0x08032F54, 1),
            (0x08057F26, 1), (0x08057D02, 0), (0x0805DCBA, 1), (0x08057D02, 0), (0x08057D02, 0), (0x08057D02, 0),
        ), None, 0xC78C4999,
        "a4+00=1500 a4+09=05 a4+11=42 a6+11=40 a8+00=0600 a8+11=40 a21+09=05 a21+11=42 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a34+00=0800 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 "
        "b6+0A=FFFFFFFF b6+12=000000 b6+1A=0000 b8+0A=FFFFFFFF b8+12=000000 b8+1A=8000 b21+0A=FFFFFFFF "
        "b21+12=000000 b21+1A=0000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=24 b33+0A=FFFFFFFF "
        "b33+12=00000000 b33+1A=8000 b34+12=00000000 b34+1A=8000 b104+07=31 b104+0A=FFFF b104+12=00000000 "
        "b104+1A=8000 city4+12=C012 city4+16=B0 city5+08=0400 city5+14=A5AA9305 city5+1F=3E city5+57=00 "
        "force2+0C=B0 force2+15=17 force7+0C=9305 city_work+00=FFFF city_work+06=FFFF city_work+1E=FFFF "
        "city_work+2C=00000000 summary+28=FFFFFFFFFF summary+2E=FF seed+00=23DA49D0",
    ),
    "last_commander_loses_a_duel": Run(
        0x266939F8, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 79), (0x0802C908, 2),
            (0x0802B0E6, 0), (0x0805DCBA, 0),
        ), None, 0x8EBA9869,
        "a4+00=2200 a4+11=40 a6+00=0800 a6+09=05 a6+11=42 a8+09=05 a8+11=42 a21+00=0400 a21+11=40 a26+00=2100 "
        "a26+11=40 a33+00=6800 a33+11=40 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 "
        "b6+0A=FFFFFFFF b6+12=000000 b6+1A=0000 b8+07=05 b8+0A=FFFFFFFF b8+12=000000 b8+17=01 b8+1A=0000 "
        "b21+0A=FFFFFFFF b21+12=000000 b21+1A=8000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=24 "
        "b33+0A=FFFFFFFF b33+12=00000000 b33+1A=8000 b34+12=00000000 b34+1A=8000 b104+07=37 b104+0A=FFFF "
        "b104+12=00000000 b104+17=61 b104+1A=8000 city4+16=6E05 city4+1F=1E city5+08=0600 "
        "city5+12=F811A5AA9205 city5+1F=3E city5+57=00 force2+0C=6E05 force2+15=17 force7+0C=9205 "
        "city_work+00=FFFF city_work+06=FFFF city_work+1E=FFFF city_work+2C=00000000 summary+28=FFFFFFFFFF "
        "summary+2E=FF seed+00=DE8916A1",
    ),
    "last_commander_dies_in_a_duel": Run(
        0x208B742F, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 79), (0x0802C908, 2),
            (0x0802B0E6, 0), (0x0805DCBA, 0),
        ), None, 0xF9D0EA4F,
        "a4+00=0600 a4+09=05 a4+11=42 a6+09=05 a6+11=42 a8+10=47 a21+00=2200 a21+11=40 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 b6+0A=FFFFFFFF "
        "b6+12=000000 b6+1A=0000 b8+07=05 b8+09=04FFFFFFFF b8+12=000000 b8+17=01 b8+1A=80 b21+0A=FFFFFFFF "
        "b21+12=000000 b21+1A=0000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=24 b33+0A=FFFFFFFF "
        "b33+12=00000000 b33+1A=8000 b34+12=00000000 b34+1A=8000 b104+07=36 b104+0A=FFFF b104+12=00000000 "
        "b104+1A=8000 city4+16=B0 city5+08=0400 city5+12=F811A5AA9305 city5+1F=3E city5+57=00 force2+0C=B0 "
        "force2+15=17 force7+0C=9305 city_work+00=FFFF city_work+06=FFFF city_work+0D=01 city_work+1E=FFFF "
        "city_work+2C=00000000 summary+28=FFFFFFFFFF summary+2E=FF seed+00=E18EA3E6",
    ),
    "last_commander_flees_before_a_unit_on_the_map": Run(
        0x4BAF2E89, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, NONE), (0x0804AF7C, 1), (0x080478D0, 59),
            (0x0804C264, 98), (0x0804BE5C, 98), (0x08032F54, 1), (0x08057F26, 1), (0x08057D02, 0), (0x08057D02, 0),
        ), None, 0xB3878AAD,
        "a4+09=05 a4+11=42 a6+11=40 a8+00=2200 a8+11=40 a21+00=0800 a21+11=40 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a34+00=0600 a34+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 "
        "b6+0A=FFFFFFFF b6+12=000000 b6+1A=0000 b8+0A=FFFFFFFF b8+12=000000 b8+1A=8000 b21+0A=FFFFFFFF "
        "b21+12=000000 b21+1A=8000 b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=22 b33+0A=FFFFFFFF "
        "b33+12=00000000 b33+1A=8000 b34+08=80 b34+12=00000000 b34+17=64 b34+1A=8000 b104+07=34 b104+0A=FFFF "
        "b104+12=00000000 b104+1A=8000 city4+12=C012 city4+16=7905 city4+1F=1D city5+08=0400 "
        "city5+14=37AA8D05 city5+1F=3E city5+57=00 force2+0C=7905 force2+15=13 force7+0C=8D05 "
        "city_work+00=FFFF city_work+06=FFFF city_work+0D=03 city_work+1E=FFFF city_work+2C=00000000 "
        "summary+28=FFFFFFFFFF summary+2E=FF seed+00=549E552B",
    ),
    "last_commander_flees_alone": Run(
        0x4BAF2E89, (
            (0x0805DCBA, 0), (0x0804C264, 99), (0x0804BE5C, 99), (0x08032F54, 1), (0x08057D02, 0), (0x0804C264, 98), (0x0804BE5C, 98), (0x08032F54, 1),
            (0x08057F26, 1), (0x08057D02, 0),
        ), None, 0x711E3C9D,
        "a4+00=0600 a4+11=40 a6+11=40 a8+09=05 a8+11=42 a21+00=0400 a21+11=40 a26+00=2100 a26+11=40 "
        "a33+00=6800 a33+11=40 a104+11=40 a152+00=1A00 a162+00=1500 b4+1A=0000 b6+0A=FFFFFFFF b6+12=000000 "
        "b6+1A=0000 b8+0A=FFFFFFFF b8+12=000000 b8+1A=0000 b21+0A=FFFF b21+12=000000 b21+1A=8000 "
        "b26+0A=FFFFFFFF b26+12=00000000 b26+1A=8000 b33+07=22 b33+0A=FFFFFFFF b33+12=00000000 b33+1A=8000 "
        "b104+07=32 b104+0A=FFFF b104+12=00000000 b104+1A=8000 city4+16=6E05 city4+1F=1F city5+08=0800 "
        "city5+12=F811A5AA9305 city5+1F=3E city5+57=00 force2+0C=6E05 force2+15=13 force7+0C=9305 "
        "city_work+00=FFFF city_work+06=FFFF city_work+0D=01 city_work+1E=FFFF city_work+2C=00000000 "
        "summary+28=FFFFFFFFFF summary+2E=FF seed+00=999F633A",
    ),
    "new_chief_from_the_first_blank_line": Run(
        1, ((0x0805DCBA, 0),), None, 0,
        "b187+1A=01",
    ),
    "new_chief_is_an_enemy": Run(
        1, ((0x0805DCBA, 1),), None, 0,
        "b30+0C=FFFF b37+0C=1E00 b37+1A=2A b187+1A=01 city_work+00=25",
    ),
    "new_chief_waits_beside_the_map": Run(
        1, ((0x0805DCBA, 2),), None, 0,
        "b16+0C=BB b16+1A=21 b187+0C=B3 b187+1A=01 city_work+06=10",
    ),
    "new_chief_is_the_old_one": Run(
        1, ((0x0805DCBA, 3),), None, 0,
        "b187+1A=01",
    ),
    "new_chief_is_in_no_battle": Run(
        1, ((0x0805DCBA, 5),), None, 0,
        "b38+1A=20 b187+1A=01 battle_work+19A=2600",
    ),
    "last_commander_is_persuaded": Run(
        0, ((0x0805DCBA, 2),), 1, 0x8D89EDF2,
        "a16+08=5D1601 a16+10=44 b16+0C=FFFF b16+16=00 b16+1A=8901 b30+07=03 b30+16=00 b30+1A=EA b37+0C=1000 "
        "b179+0C=BB00 b179+1A=61 b187+0C=FFFF force1+0C=50 city_work+06=B3 seed+00=DF2704A7",
    ),
    "killed_ruler_with_a_unit": Run(
        1, (), None, 0x12AA15D2,
        "a16+09=18 a16+11=40 a179+00=1000 a179+09=18 a179+11=40 a182+00=B300 a182+09=18 a182+11=41 a187+10=67 "
        "b16+09=00 b16+0E=FFFF10 b16+14=000000 b16+18=00 b16+1A=8000 b179+09=00 b179+10=B3 b179+14=000000 "
        "b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 b182+18=00 b182+1A=8000 "
        "b187+09=04FFFFFFFFFFFF b187+12=0000000000 b187+1A=80 city24+02=B600 city24+0E=1000 city24+16=0E "
        "city24+18=07 city24+1F=5764 city24+26=0A city27+00=18 force7+04=80 force7+0C=72 city_work+06=FFFF "
        "battle_work+05=0002 battle_work+08=02 battle_work+EA=FFFF battle_work+F0=FFFF global+33C=05 "
        "seed+00=00B6E2D9",
    ),
    "killed_ruler_in_the_unit_of_another": Run(
        1, (), None, 0xC6D10361,
        "a16+00=B300 a16+09=18 a16+11=40 a179+00=B600 a179+09=18 a179+11=40 a182+09=18 a182+11=40 "
        "a187+00=1000 a187+09=18 a187+10=6741 b16+0A=FFFFFFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 "
        "b179+0A=FFFFFFFF b179+12=0000000000 b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 "
        "b182+18=00 b182+1A=8000 b187+09=00 b187+10=BB b187+14=000000 b187+18=00 b187+1A=8000 city24+02=BB00 "
        "city24+0E=1000 city24+14=140515 city24+18=07 city24+1F=5764 city24+26=18 city27+00=18 force7+04=80 "
        "force7+0C=79 city_work+06=FFFF city_work+30=0000 battle_work+05=0002 battle_work+08=02 "
        "battle_work+EC=FFFFFFFFFFFF global+33C=05 seed+00=7EBC54BF",
    ),
    "killed_ruler_between_two_of_a_unit": Run(
        1, (), None, 0xDE75487F,
        "a16+00=B600 a16+09=18 a16+11=40 a179+09=18 a179+11=40 a182+00=B300 a182+09=18 a182+11=40 "
        "a187+00=1000 a187+09=18 a187+10=6741 b16+0A=FFFFFFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 "
        "b179+09=00 b179+10=B3 b179+14=000000 b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 "
        "b182+18=00 b182+1A=8000 b187+09=00 b187+0E=FFFFBB b187+14=000000 b187+18=00 b187+1A=8000 "
        "city24+02=BB00 city24+0E=1000 city24+16=0E city24+18=07 city24+1F=5764 city24+26=11 city27+00=18 "
        "force7+04=80 force7+0C=72 city_work+06=FFFF battle_work+05=0002 battle_work+08=02 "
        "battle_work+EC=FFFF battle_work+F0=FFFF global+33C=05 seed+00=7EBC54BF",
    ),
    "gate_of_more_than_a_hundred_points": Run(
        1, (), False, 0,
        "",
    ),
    "another_defender_mends_the_gate": Run(
        1, (), True, 0x6008933E,
        "b37+07=04 b37+16=00 b37+1A=88 city_work+11=0C seed+00=8374FB95",
    ),
    "pit_among_cells_for_nobody": Run(
        1, (), None, 0,
        "city_work+3C=0102 seed+00=E27856E9",
    ),
    "attack_on_who_is_in_no_ring": Run(
        1, (), None, 0,
        "b16+12=93 b30+07=01 b30+12=A1 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "army_stays_with_the_prisoner": Run(
        1, ((0x080B70D2, 0),), False, 0,
        "",
    ),
    "advice_to_burn_the_stores": Run(
        3, ((0x0809366A, 1), (0x08093872, 1), (0x0801F278, 1)), 0, 0xDBF3CEBE,
        "a16+08=55 a16+11=40 force1+15=0D seed+00=D62E6DC0",
    ),
    "commander_starts_far_from_the_army": Run(
        1, (), None, 0,
        "b30+0A=0904 b30+1A=6A battle_work+C8=1E00 seed+00=D8C96D0C",
    ),
    "lot_opens_0": Run(
        1, (), False, 0,
        "",
    ),
    "commander_before_a_ring_goes_round": Run(
        1, (), 30, 0,
        "",
    ),
    "leaves_a_ring_that_goes_round": Run(
        1, (), None, 0,
        "b30+0C=26 b37+09=04 b37+0C=FFFF",
    ),
    "commander_enters_a_ring_that_goes_round": Run(
        1, (), None, 0,
        "b37+09=00 b37+0C=1E00 city_work+00=25",
    ),
    "put_out_fire": Run(
        1, (), 0, 0x00000000,
        "b30+16=00 b30+1A=EA city_work+50=00 seed+00=A67EC641",
    ),
    "duel_loser_taken": Run(
        1, ((0x0802B0E6, 0), (0x0802B204, 1),), None, 0x615492D7,
        "a16+10=47 b16+07=05 b16+09=04FFFFFFFF b16+12=000000000001 b16+1A=80 b30+07=05 b30+16=00 b30+1A=EA "
        "b179+15=61 b187+0C=B3 b187+12=7805 b187+15=61 battle_work+EC=FFFF seed+00=CD1C47E6",
    ),
    "duel_challenger_loses": Run(
        1, ((0x0802B0E6, 1), (0x0802B204, 1),), None, 0x1DA34371,
        "a38+10=67 b30+0E=FFFF b30+15=6100 b30+1A=EA b37+15=61 b38+07=05 b38+10=26 b38+14=0000 b38+17=01 "
        "b38+1A=80 b187+07=05 seed+00=933814A2",
    ),
    "duel_refused": Run(
        1, ((0x0802B0E6, 0), (0x0802B204, 0),), None, 0x0DAE23EA,
        "b30+16=00 b30+1A=EA seed+00=94E48127",
    ),
    "duel_nobody_dares": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "duel_won_at_once": Run(
        1, (), 30, 0x52A75925,
        "b30+07=05 b187+07=05 b187+17=01 seed+00=A441F996",
    ),
    "duel_with_long_rests": Run(
        3, (), 30, 0xE393CB8B,
        "b30+07=05 b30+17=3C b187+07=05 b187+17=01 seed+00=72A0 seed+03=09",
    ),
    "duel_with_a_great_blow": Run(
        50, (), 30, 0x6E06C90C,
        "b30+07=05 b30+17=50 b187+07=0584 b187+17=01 seed+00=CA4F8236",
    ),
    "duel_of_equals": Run(
        4, (), 30, 0x424790FB,
        "b30+07=05 b30+17=0D b187+07=05 b187+17=01 seed+00=24DC6230",
    ),
    "duel_of_equals_lost": Run(
        33, (), 187, 0x04990D9D,
        "b30+07=0582 b30+17=01 b187+07=05 b187+17=28 seed+00=DEF0B15F",
    ),
    "duel_without_a_winner": Run(
        51, (), NONE, 0xBF4D638D,
        "b30+07=05 b30+17=16 b187+07=05 b187+17=5C seed+00=8E3C4BC3",
    ),
    "duel_of_the_tournament": Run(
        27, (), 186, 0x8F2E43F4,
        "b186+07=05 b186+17=2C b187+07=05 b187+17=01 seed+00=D42DE773",
    ),
    "duel_of_the_tournament_until_decided": Run(
        5, (), 186, 0x0AC1AD84,
        "b186+07=05 b186+17=20 b187+07=05 b187+17=01 seed+00=D25925B2",
    ),
    "gate_attack": Run(
        1, (), 1, 0x00000000,
        "b187+07=02 b187+16=00 b187+1A=A8 city_work+11=43 seed+00=3D9B6BC4",
    ),
    "gate_opened": Run(
        1, (), 1, 0xD9B9ACAE,
        "b30+15=32 b37+15=32 b187+07=02 b187+16=00 b187+1A=A8 city_work+11=00 seed+00=32DF4BF9",
    ),
    "gate_opened_one_waits": Run(
        1, (), 1, 0xD9B9ACAE,
        "b30+15=32 b187+07=02 b187+16=00 b187+1A=A8 city_work+11=00 seed+00=32DF4BF9",
    ),
    "gate_mended": Run(
        1, (), 0, 0x38E5E60E,
        "b30+07=04 b30+16=00 b30+1A=AA city_work+11=05 seed+00=32DF4BF9",
    ),
    "gate_not_mended": Run(
        1, (), 0, 0xD9775021,
        "b30+07=01 b30+16=00 b30+1A=AA seed+00=E7B07E96",
    ),
    "enemy_menu_attack": Run(
        1, ((0x0802C908, 0),), None, 0x00000000,
        "b30+07=01 b30+12=A1 b30+16=00 b30+1A=EA b187+12=93 seed+00=7EBC54BF",
    ),
    "enemy_menu_left": Run(
        1, ((0x0802C908, NONE),), None, 0x00000000,
        "",
    ),
    "duel_of_a_weary_unit": Run(
        1, ((0x0802C908, 5), (0x0802B0E6, 0), (0x0802B204, 1), (0x08057D02, 0),), None, 0x34554502,
        "a16+09=15 a16+11=41 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b20+07=05 b20+17=01 "
        "b30+16=00 b30+1A=EA b187+07=05 b187+0A=FFFFFFFF b187+12=000000000001 b187+1A=80 city21+02=1000 "
        "city21+14=14050E city21+18=07 city21+1F=5764 city21+26=11 city27+00=15 force7+0C=72 "
        "city_work+06=FFFF city_work+30=0000 battle_work+05=0002 battle_work+08=02 battle_work+EA=FFFFFFFF "
        "battle_work+1B8=BB00 global+339=05 seed+00=834D3866",
    ),
    "lost_duel_of_a_weary_unit": Run(
        1, ((0x0802C908, 5), (0x0802B0E6, 0), (0x0802B204, 1),), None, 0x3047FD49,
        "a20+10=77 b20+07=05 b20+09=04 b20+10=1400 b20+17=01 b20+1A=8E08 b30+16=00 b30+1A=EA b187+07=05 "
        "seed+00=933814A2",
    ),
    "weary_unit_does_not_challenge": Run(
        1, ((0x0802C908, 5), (0x0802B0E6, NONE),), None, 0x00000000,
        "",
    ),
    "win_over": Run(
        1, ((0x08032262, 106), (0x08032262, NONE),), 0, 0x70DF1763,
        "seed+00=A67EC641",
    ),
    "taunt": Run(
        1, ((0x08032ABE, 106),), 0, 0x1E7D4872,
        "b30+07=05 b30+16=00 b30+1A=EA b187+15=61 seed+00=2C32BD0A",
    ),
    "stratagem_confuse": Run(
        1, ((0x08056EE8, 0), (0x080550A4, 106),), 0, 0x67566757,
        "b30+07=01 b30+16=00 b30+1A=EA seed+00=CB5E1F75",
    ),
    "confuse": Run(
        1, (), None, 0xB94E58C7,
        "b30+07=03 b30+16=00 b30+1A=EA b187+15=62 b187+1B=0C seed+00=E7B07E96",
    ),
    "confuse_seen_through": Run(
        1, (), None, 0x0BDCD794,
        "b30+07=01 b30+16=00 b30+1A=EA seed+00=E7B07E96",
    ),
    "strife_between_two_units": Run(
        1, (), None, 0xABD42B86,
        "a16+11=40 a182+00=1000 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=03 b30+16=00 "
        "b30+1A=EA b179+0A=FFFF b179+12=0000000000 b179+1A=80 b187+0A=FFFFB3 b187+12=0000000000 b187+1A=80 "
        "city23+0E=1000 city23+16=39 city23+1F=5264 force7+0C=39 city_work+06=FFFF city_work+1E=BB00 "
        "city_work+2E=E8030000 battle_work+05=0002 battle_work+08=02 battle_work+EA=FFFFFFFFFFFF "
        "seed+00=AF065FFA",
    ),
    "strife_seen_through": Run(
        1, (), None, 0x0BDCD794,
        "b30+07=01 b30+16=00 b30+1A=EA seed+00=E7B07E96",
    ),
    "chain_two_units": Run(
        1, (), None, 0xE79B5C74,
        "b16+1B=24 b30+07=03 b30+16=00 b30+1A=EA b187+15=61 b187+1B=34 seed+00=2E41672C",
    ),
    "chain_seen_through": Run(
        1, (), None, 0xA2EA708C,
        "b30+07=01 b30+16=00 b30+1A=EA seed+00=E7B07E96",
    ),
    "false_report_sends_a_helper_home": Run(
        1, (), None, 0x6ABC2164,
        "a16+11=40 a182+00=1000 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=05 b30+16=00 "
        "b30+1A=EA city23+0E=1000 city23+16=07 city23+1F=6464 city23+26=6B force7+0C=07 city_work+08=FFFF "
        "battle_work+EC=FFFF seed+00=00B6E2D9",
    ),
    "false_report_sends_all_helpers_home": Run(
        36, (), None, 0x80D2AC16,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 "
        "b16+1A=8000 b30+07=0A b30+16=00 b30+1A=EA b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 "
        "city23+0E=1000 city23+14=F82A0E city23+1F=6464 city23+26=72 force7+0C=0E city_work+08=FFFF "
        "city_work+30=0000 battle_work+EC=FFFFFFFF seed+00=BC2F5108",
    ),
    "false_report_seen_through": Run(
        1, (), None, 0x97F7AF50,
        "b30+07=01 b30+16=00 b30+1A=EA seed+00=32DF4BF9",
    ),
    "weather_changed": Run(
        1, (), None, 0x61D26671,
        "b30+07=03 b30+16=0032 b30+1A=EA city_work+0D=02 city_work+12=40 seed+00=94E48127",
    ),
    "weather_stays": Run(
        1, (), None, 0x4FE4B0A2,
        "b30+07=01 b30+16=0032 b30+1A=EA seed+00=94E48127",
    ),
    "wind_changed": Run(
        1, (), None, 0xD5EFAB42,
        "b30+07=03 b30+16=0032 b30+1A=EA city_work+12=80 battle_work+03=0401 seed+00=59C672D2",
    ),
    "wind_calmed": Run(
        1, (), None, 0xD5EFAB42,
        "b30+07=03 b30+16=0032 b30+1A=EA city_work+12=80 battle_work+04=02 seed+00=59C672D2",
    ),
    "wind_stays": Run(
        1, (), None, 0x4FE4B0A2,
        "b30+07=01 b30+16=0032 b30+1A=EA seed+00=94E48127",
    ),
    "give_troops": Run(
        1, (), 550, 0x00000000,
        "b30+12=2602 b37+12=30752330 seed+00=A67EC641",
    ),
    "give_troops_below_a_hundred": Run(
        1, (), 0, 0x00000000,
        "b30+12=00 b37+12=64 b37+14=0000 seed+00=A67EC641",
    ),
    "share_troops_by_kind": Run(
        1, (), None, 0x00000000,
        "b30+12=581B b38+12=30754E4E seed+00=A67EC641",
    ),
    "share_troops_by_kind_then_to_foot": Run(
        1, (), None, 0x00000000,
        "b30+12=0000 b37+12=307515 b38+12=3C73 seed+00=E7B07E96",
    ),
    "share_troops_of_a_ram": Run(
        1, (), None, 0x00000000,
        "b179+12=3075 b187+12=F401 seed+00=A67EC641",
    ),
    "heir_by_leadership": Run(
        1, (), 38, 0x00000000,
        "",
    ),
    "heir_named_by_player": Run(
        1, ((0x080BFEE6, 1),), 70, 0x6FD051F3,
        "",
    ),
    "new_chief": Run(
        1, (), None, 0x00000000,
        "b16+15=5A b179+15=5A b187+15=5A b187+1A=09",
    ),
    "new_chief_named_by_player": Run(
        1, ((0x0805DCBA, 1),), None, 0x00000000,
        "b16+0C=BB b16+1A=29 b187+0C=B3 b187+1A=09 city_work+06=10",
    ),
    "heir_who_was_registered": Run(
        1, (), 304, 0x00000000,
        "",
    ),
    "heir_before_an_equal": Run(
        1, (), 37, 0x00000000,
        "",
    ),
    "heavy_rain_on_a_fire": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "heavy_rain_on_a_fire_at_a_castle": Run(
        1, (), 1, 0x00000000,
        "",
    ),
    "trick_against_a_clever_enemy": Run(
        1, (), 12, 0x00000000,
        "",
    ),
    "trick_against_the_cleverest": Run(
        1, (), 2, 0x00000000,
        "",
    ),
    "foot_waits_at_a_bridge": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "kind_1_waits_at_a_bridge": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "mean_morale_of_a_ring": Run(
        1, (), 57, 0x00000000,
        "",
    ),
    "mean_training_of_a_ring": Run(
        1, (), 58, 0x00000000,
        "",
    ),
    "no_city_to_retreat_to": Run(
        1, (), False, 0x2F97D3E6,
        "seed+00=A67EC641",
    ),
    "taunt_a_clever_enemy": Run(
        1, (), 29, 0x00000000,
        "",
    ),
    "taunt_a_unit_of_three": Run(
        1, (), 19, 0x00000000,
        "",
    ),
    "heirs_without_a_year": Run(
        1, (), 37, 0x00000000,
        "",
    ),
    "lead_unit": Run(
        1, (), None, 0x00000000,
        "b30+0C=66 b37+09=04 b37+0C=FFFFFFFF b37+12=00000000 b38+09=00 b38+0E=FFFF46 b70+09=000704 "
        "b70+0E=260046 b70+12=BC02 b70+1A=08 b102+0C=4600 battle_work+C4=46",
    ),
    "lose_food": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "into_hands": Run(
        1, (), None, 0x00000000,
        "b179+0A=FFFF b179+12=0000000000 b179+1A=80 city_work+1E=B300 battle_work+EE=FFFF",
    ),
    "members_taken": Run(
        1, (), None, 0x00000000,
        "b37+0E=FFFF b38+09=00 b38+0E=FFFF26 b38+14=0000 b38+1A=80 b70+09=00 b70+0C=2600 b70+10=46 "
        "b70+14=0000 b70+1A=80 city_work+24=4600",
    ),
    "nobody_to_talk_to_in_a_unit": Run(
        9, (), False, 0,
        "seed+00=0EF2F84F",
    ),
    "fire_in_the_lowest_odd_cell": Run(
        1, (), None, 0,
        "city_work+5F=04",
    ),
    "ruler_taken": Run(
        1, (), None, 0x31648D26,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 "
        "b16+1A=8000 b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 b187+0A=FFFFFFFF "
        "b187+12=0000000000 b187+1A=80 city23+0E=1000 city23+14=F82A15 city23+1F=5A64 city23+26=79 "
        "force7+0C=15 city_work+06=FFFF city_work+1E=BB00 city_work+30=0000 battle_work+05=0002 "
        "battle_work+08=02 battle_work+EA=FFFFFFFFFFFF seed+00=8374FB95",
    ),
    "officer_taken_with_unit": Run(
        1, (), None, 0xC47E7CE3,
        "b30+0C=66 b37+0A=FFFFFFFFFFFF b37+14=000000 b37+1A=80 b38+09=00 b38+0C=2500FFFF26 b38+14=0000 "
        "b38+1A=80 b70+09=00 b70+0C=2600 b70+10=46 b70+14=0000 b70+1A=80 city_work+24=4600 "
        "battle_work+C4=FFFF seed+00=A67EC641",
    ),
    "taken_heir_goes_on": Run(
        1, (), None, 0x32E18731,
        "b30+0C=66 b30+15=61 b37+0A=FFFFFFFFFFFF b37+12=0000000000 b37+1A=80 b38+09=000704 b38+10=26 "
        "b38+12=BC02 b38+15=61 b38+1A=08 b70+09=00 b70+10=26 b102+0C=2600 b102+15=61 city_work+24=2500 "
        "battle_work+C4=26 seed+00=A67EC641",
    ),
    "officer_dies": Run(
        1, (), None, 0x00000000,
        "a37+10=37 b37+0A=FFFF b37+12=0000000000 b37+1A=80 battle_work+C4=FFFF",
    ),
    "killed_officer": Run(
        1, (), None, 0x2B8270D1,
        "a37+10=37 b30+0C=46 b30+15=61 b37+09=04FFFFFFFFFFFF b37+12=0000000000 b37+1A=80 b38+09=000704 "
        "b38+10=26 b38+12=BC02 b38+15=61 b38+1A=08 b70+0C=2600 b70+15=61 battle_work+C4=26 seed+00=A67EC641",
    ),
    "killed_ruler": Run(
        1, (), None, 0x07C6E6AB,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 a187+10=67 b16+0A=FFFFFFFF b16+12=0000000000 "
        "b16+18=00 b16+1A=8000 b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 b187+09=04FFFFFFFF "
        "b187+12=0000000000 b187+1A=80 city23+0E=1000 city23+14=F82A15 city23+1F=5764 city23+26=79 "
        "force7+04=80 force7+0C=15 city_work+06=FFFF city_work+30=0000 battle_work+05=0002 battle_work+08=02 "
        "battle_work+EA=FFFFFFFFFFFF seed+00=8374FB95",
    ),
    "spend": Run(
        1, (), None, 0x00000000,
        "b30+16=00 b30+1A=EA",
    ),
    "spend_who_never_stood_in_a_battle": Run(
        1, (), None, 0x00000000,
        "a399+06=00 a399+0A=80",
    ),
    "occupy_two_cells": Run(
        1, (), None, 0x00000000,
        "battle_work+C0=BB00",
    ),
    "off_the_map": Run(
        1, (), None, 0x00000000,
        "b30+0A=FFFF b30+12=0000000000 b30+1A=80 battle_work+C2=FFFF",
    ),
    "map_sweep": Run(
        1, (), None, 0x00000000,
        "low+59=0C low+6D=0C",
    ),
    "draw_cell_on_a_lake": Run(
        1, (), None, 0x00000000,
        "city_work+51=00",
    ),
    "order_to_leave_chief": Run(
        1, (), None, 0x1F18086D,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 a182+11=00 a187+00=B600 a187+11=41 b16+0A=FFFFFFFF "
        "b16+12=0000000000 b16+18=00 b16+1A=8000 b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 "
        "b187+0A=FFFFFFFF b187+12=0000000000 b187+18=00 b187+1A=8000 city23+02=BB city23+0E=1000 "
        "city23+12=781EF82A15 city23+1F=6464 city23+26=79 force7+0C=15 city_work+06=FFFF city_work+2C=0000 "
        "city_work+30=0000 battle_work+05=0002 battle_work+EA=FFFFFFFFFFFF seed+00=8374FB95",
    ),
    "order_to_leave_unit": Run(
        1, (), None, 0x43669E0F,
        "a16+11=40 a182+00=1000 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b187+0C=B3 "
        "city23+0E=1000 city23+16=07 city23+1F=6464 city23+26=6B force7+0C=07 battle_work+EC=FFFF "
        "seed+00=E7B07E96",
    ),
    "three_helpers_leave": Run(
        1, ((0x08057D02, 1), (0x08057D02, 0), (0x08057D02, 1),), None, 0xC294D2E3,
        "a38+00=6600 a38+09=18 a38+11=41 a70+09=15 a70+11=41 a102+09=18 a102+11=40 b38+0A=FFFFFFFF "
        "b38+12=0000000000 b38+18=00 b38+1A=8000 b70+0A=FFFFFFFF b70+12=0000000000 b70+18=00 b70+1A=8000 "
        "b102+0A=FFFF b102+12=0000000000 b102+18=00 b102+1A=8000 city21+02=4600 city21+16=07 city21+18=01 "
        "city21+1F=6464 city21+22=07 city22+00=18 city24+00=15 city24+02=2600 city24+16=0E city24+18=01 "
        "city24+1F=6464 city24+22=0E force1+0C=DD city_work+02=FFFF battle_work+E8=FFFF battle_work+EC=FFFF "
        "battle_work+112=FFFF global+237=05 global+23A=05 seed+00=39AEFB9C",
    ),
    "four_helpers_stay": Run(
        1, (), None, 0xA74BBF8E,
        "seed+00=E7B07E96",
    ),
    "fifth_helper_leaves": Run(
        1, ((0x08057D02, 1),), None, 0x57C2D1CA,
        "a102+09=18 a102+11=41 b70+0C=FFFF b102+0A=FFFF b102+12=0000000000 b102+18=00 b102+1A=8000 "
        "city22+00=18 city24+02=6600 city24+16=07 city24+18=01 city24+1F=6464 city24+22=07 force1+0C=6B "
        "battle_work+E8=FFFF global+23A=05 seed+00=3D9B6BC4",
    ),
    "city_given_up": Run(
        1, (), None, 0x0D639770,
        "a30+00=2500 a30+09=18 a30+11=40 a37+09=18 a37+11=40 a38+00=66 a38+09=18 a70+00=FFFF a102+09=18 "
        "a111+09=18 a123+00=1E a123+09=18 a153+00=FFFF a186+09=18 b30+0A=FFFFFFFF b30+12=0000000000 "
        "b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 b38+10=2600 b38+1A=80 "
        "b70+0C=9900 b70+10=4600 b70+1A=8001 b102+10=6600 b102+1A=80 b111+10=6F00 b111+1A=80 b123+10=7B00 "
        "b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 b154+10=9A00 b154+1A=8001 b186+10=BA00 b186+1A=80 "
        "city22+00=18 city22+02=FFFF city24+02=BA00 city24+16=0E city24+18=01 city24+1F=6464 city24+22=0E "
        "force1+0C=72 city_work+00=FFFF city_work+24=4600 battle_work+05=0102 battle_work+C2=FFFFFFFF "
        "global+23A=05 seed+00=C49A31E2",
    ),
    "flight_from_two_cells": Run(
        1, (), None, 0x90A29AD1,
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 b187+0C=FFFF city_work+1E=1000 city_work+2E=E8030000 "
        "battle_work+C8=FFFF seed+00=94E48127",
    ),
    "flight_from_three_cells": Run(
        1, (), None, 0x90A29AD1,
        "b16+0A=FFFF b16+12=0000000000 b16+1A=80 b187+0C=FFFF city_work+1E=1000 city_work+2E=E8030000 "
        "battle_work+CA=FFFF seed+00=94E48127",
    ),
    "flight_from_afar": Run(
        1, (), None, 0x43669E0F,
        "a16+11=40 a182+00=1000 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b187+0C=FFFF "
        "city23+0E=1000 city23+14=F82A07 city23+1F=6464 city23+26=6B force7+0C=07 city_work+30=0000 "
        "battle_work+CE=FFFF seed+00=E7B07E96",
    ),
    "flight_after_the_fight": Run(
        1, (), None, 0x43669E0F,
        "a16+11=40 a182+00=1000 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b187+0C=FFFF "
        "city23+0E=1000 city23+14=F82A07 city23+1F=6464 city23+26=6B force7+0C=07 city_work+30=0000 "
        "battle_work+C6=FFFF seed+00=A67EC641",
    ),
    "side_leaves": Run(
        1, (), None, 0x1F18086D,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 a182+11=00 a187+00=B600 a187+11=41 b16+0A=FFFFFFFF "
        "b16+12=0000000000 b16+18=00 b16+1A=8000 b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 "
        "b187+0A=FFFFFFFF b187+12=0000000000 b187+18=00 b187+1A=8000 city23+02=BB city23+0E=1000 "
        "city23+12=781EF82A15 city23+1F=6464 city23+26=79 force7+0C=15 city_work+06=FFFF city_work+2C=0000 "
        "city_work+30=0000 battle_work+05=0002 battle_work+EA=FFFFFFFFFFFF seed+00=8374FB95",
    ),
    "no_result_line": Run(
        1, (), None, 0xD4D39AAA,
        "seed+00=A67EC641",
    ),
    "back_to_the_castle": Run(
        1, (), None, 0xFC044B8C,
        "a37+11=40 a154+00=2500 b30+0C=FFFF b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+16=07 "
        "city22+1F=6464 city22+22=2F force1+0C=07 battle_work+C4=FFFF seed+00=A67EC641",
    ),
    "back_to_the_castle_named_by_a_member": Run(
        1, (), None, 0x00000000,
        "a38+00=FFFF a154+00=2600 b30+0E=FFFF b38+09=00 b38+10=26 b38+1A=80",
    ),
    "direction_between_two_units_beside_the_map": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "no_bridge_on_another_ground": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "into_the_city": Run(
        1, (), None, 0xCFE77BB3,
        "a30+00=2500 a30+11=40 a37+11=40 a154+00=1E00 b30+0A=FFFFFFFF b30+12=0000000000 b30+18=00 "
        "b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+16=0E city22+1F=6464 "
        "city22+22=36 force1+0C=0E city_work+00=FFFF battle_work+C2=FFFFFFFF seed+00=E7B07E96",
    ),
    "retreat_agreed": Run(
        1, ((0x08057D02, 0),), 0, 0x43669E0F,
        "a16+09=15 a16+11=41 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b187+0C=B3 "
        "city21+02=1000 city21+16=07 city21+18=07 city21+1F=6464 city21+26=0A city27+00=15 force7+0C=6B "
        "battle_work+EC=FFFF global+339=05 seed+00=E7B07E96",
    ),
    "retreat_refused": Run(
        1, ((0x08057D02, NONE),), 0, 0x00000000,
        "",
    ),
    "negotiate": Run(
        1, ((0x0805A5B4, 0), (0x0805927C, 0),), 0, 0x68214CCD,
        "b30+16=00 b30+1A=EA seed+00=DFD5F60F",
    ),
    "fights_on": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "fights_on_by_player": Run(
        1, ((0x0804D080, 0),), True, 0x840A1377,
        "",
    ),
    "gives_the_city_up_by_player": Run(
        1, ((0x0804D080, 1),), False, 0x840A1377,
        "",
    ),
    "fights_on_without_a_way_out": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "beaten_garrison_gives_the_city_up": Run(
        1, (), False, 0x00000000,
        "seed+00=A67EC641",
    ),
    "beaten_garrison_fights_on": Run(
        15, (), True, 0x00000000,
        "seed+00=9CC89EDA",
    ),
    "gate_broken_city_given_up": Run(
        1, ((0x08050594, 1), (0x08058582, 0), (0x08057D02, 0), (0x08057D02, 0),), None, 0x658F9A93,
        "a30+00=2500 a30+09=15 a30+11=40 a37+09=15 a37+11=40 a38+00=66 a38+09=15 a70+00=FFFF a102+09=15 "
        "a111+09=15 a123+00=1E a123+09=15 a153+00=FFFF a186+09=15 b30+0A=FFFFFFFF b30+12=0000000000 "
        "b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 b38+10=2600 b38+1A=80 "
        "b70+0C=9900 b70+10=4600 b70+1A=8001 b102+10=6600 b102+1A=80 b111+10=6F00 b111+1A=80 b123+10=7B00 "
        "b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 b154+10=9A00 b154+1A=8001 b186+10=BA00 b186+1A=80 "
        "city21+02=BA00 city21+12=AC0D30110E city21+18=01 city21+1F=6464 city21+22=0E city22+00=15 "
        "city22+02=FFFF city22+12=00000000 force1+0C=72 city_work+00=FFFF city_work+24=4600 "
        "city_work+2A=0000 city_work+2E=0000 battle_work+05=0102 battle_work+C2=FFFFFFFF global+237=05 "
        "seed+00=C49A31E2",
    ),
    "gate_broken_last_fight": Run(
        1, (), None, 0xDB5CCACC,
        "a30+00=2500 a30+09=18 a30+11=40 a37+00=2600 a37+09=18 a37+11=40 a38+09=18 a38+11=40 a70+09=18 "
        "a102+09=18 a111+09=18 a123+00=1E a123+09=18 a153+00=FFFF a186+09=18 b30+0A=FFFFFFFF "
        "b30+12=0000000000 b30+18=00 b30+1A=8000 b37+0A=FFFFFFFF b37+12=0000000000 b37+18=00 b37+1A=8000 "
        "b38+0A=FFFF b38+12=0000000000 b38+18=00 b38+1A=8000 b70+10=4600 b70+1A=80 b102+10=6600 b102+1A=80 "
        "b111+10=6F00 b111+1A=80 b123+10=7B00 b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 b154+10=9A00 "
        "b154+1A=8001 b186+10=BA00 b186+1A=80 city22+00=18 city22+02=FFFF city22+12=00000000 city24+02=BA00 "
        "city24+12=AC0D301115 city24+18=01 city24+1F=6464 city24+22=15 force1+0C=79 city_work+00=FFFF "
        "city_work+24=9900 city_work+2A=0000 city_work+2E=0000 battle_work+05=0102 battle_work+C2=FFFFFFFF "
        "battle_work+EC=FFFF global+23A=05 seed+00=ADCDDEE3",
    ),
    "last_fight_of_the_soldiers": Run(
        1, ((0x0804EA96, 1),), None, 0x626412FE,
        "a16+09=18 a16+11=40 a179+00=1000 a179+09=18 a179+11=40 a182+00=B300 a182+09=18 a182+11=40 "
        "a187+00=B600 a187+09=18 a187+11=41 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 "
        "b30+12=F916 b37+12=DB16 b38+12=D016 b70+12=B316 b102+12=CA16 b179+0A=FFFFFFFF b179+12=0000000000 "
        "b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 b182+18=00 b182+1A=8000 b187+0A=FFFFFFFF "
        "b187+12=0000000000 b187+18=00 b187+1A=8000 city24+02=BB00 city24+0E=1000 city24+12=4C041405 "
        "city24+18=07 city27+00=18 force7+0C=64 city_work+06=FFFF city_work+14=0101 city_work+2C=0000 "
        "city_work+30=0000 battle_work+05=0005 battle_work+EA=FFFFFFFFFFFFFFFF global+33C=05 seed+00=DE513CB5",
    ),
    "last_fight_of_the_officers": Run(
        1, ((0x0804EA96, 0), (0x0804E52E, 1), (0x0804F0AE, 1), (0x0804F0AE, 0), (0x0804F0AE, 2), (0x0804EEAA, 1), (0x08057D02, 1), (0x08057D02, 0), (0x08057D02, 0), (0x08057D02, 0),), None, 0xF2686A4F,
        "a16+00=B300 a16+09=15 a16+11=41 a30+00=2500 a30+11=40 a37+00=2600 a37+11=40 a38+00=4600 a38+11=40 "
        "a70+00=6600 a70+11=40 a102+11=40 a154+00=1E00 a179+00=B600 a179+09=15 a179+11=40 a182+09=15 "
        "a182+11=40 a187+11=41 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=05 "
        "b30+0A=FFFFFFFF b30+12=00000000005F00 b30+1A=8000 b37+0A=FFFFFFFF b37+12=0000000000 b37+18=00 "
        "b37+1A=8000 b38+0A=FFFFFFFF b38+12=0000000000 b38+18=00 b38+1A=8000 b70+0A=FFFFFFFF "
        "b70+12=0000000000 b70+18=00 b70+1A=8000 b102+0A=FFFF b102+12=0000000000 b102+18=00 b102+1A=8000 "
        "b111+07=05 b111+17=64 b123+07=05 b123+17=5A b179+07=05 b179+0A=FFFFFFFF b179+12=00000000000100 "
        "b179+1A=8000 b182+07=05 b182+0A=FFFF b182+12=00000000001E00 b182+1A=8000 b187+07=05 "
        "b187+0A=FFFFFFFF b187+12=00000000000100 b187+1A=8000 city21+02=1000 city21+16=15 city21+18=07 "
        "city21+1F=6464 city21+26=0A city21+2A=0101 city22+16=2C01 city22+1F=5050 city22+22=5401 "
        "city23+00=15 city23+02=BB00 city23+12=781EF82A43 city23+18=07 city23+1F=2A2D city23+26=6B "
        "city27+00=17 force1+0C=2C01 force7+0C=2001 city_work+00=FFFF city_work+06=FFFF "
        "city_work+2A=0000000000000000 battle_work+05=0002 battle_work+C2=FFFFFFFF "
        "battle_work+E8=FFFFFFFFFFFFFFFFFFFF battle_work+112=FFFF global+339=05 seed+00=F63C9E2F",
    ),
    "last_fight_of_two_players": Run(
        1, ((0x08050594, 0), (0x0804EA96, 0), (0x0804E52E, 0), (0x0804F0AE, 0), (0x0804EEAA, 1), (0x0804F0AE, 3), (0x0804EEAA, 1), (0x08057D02, 1), (0x08057D02, 0), (0x08057D02, 0), (0x08057D02, 0),), None, 0x43890593,
        "a16+00=B300 a16+09=15 a16+11=41 a30+00=2500 a30+11=40 a37+00=2600 a37+11=40 a38+00=4600 a38+11=40 "
        "a70+00=6600 a70+11=40 a102+11=40 a154+00=1E00 a179+00=B600 a179+09=15 a179+11=40 a182+09=15 "
        "a182+11=40 a187+11=41 b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+0A=FFFFFFFF "
        "b30+12=0000000000 b30+18=00 b30+1A=8000 b37+0A=FFFFFFFF b37+12=0000000000 b37+18=00 b37+1A=8000 "
        "b38+0A=FFFFFFFF b38+12=0000000000 b38+18=00 b38+1A=8000 b70+0A=FFFFFFFF b70+12=0000000000 b70+18=00 "
        "b70+1A=8000 b102+0A=FFFF b102+12=0000000000 b102+18=00 b102+1A=8000 b123+07=05 b123+17=64 "
        "b179+0A=FFFFFFFF b179+12=0000000000 b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 "
        "b182+18=00 b182+1A=8000 b187+07=05 b187+0A=FFFFFFFF b187+12=00000000000100 b187+1A=8000 "
        "city21+02=1000 city21+16=15 city21+18=07 city21+1F=6464 city21+26=0A city21+2A=0101 city22+16=2C01 "
        "city22+1F=5050 city22+22=5401 city23+00=15 city23+02=BB00 city23+12=781EF82A43 city23+18=07 "
        "city23+1F=2A2D city23+26=6B city27+00=17 force1+0C=2C01 force7+0C=2001 city_work+00=FFFF "
        "city_work+06=FFFF city_work+2A=0000000000000000 battle_work+05=0002 battle_work+C2=FFFFFFFF "
        "battle_work+E8=FFFFFFFFFFFFFFFFFFFF battle_work+112=FFFF global+339=05 seed+00=BB8C01DF",
    ),
    "last_fight_between_computers": Run(
        1, (), None, 0x82038865,
        "a16+00=B300 a16+11=40 a30+00=2500 a30+11=40 a37+00=2600 a37+11=40 a38+00=4600 a38+11=40 a70+00=6600 "
        "a70+11=40 a102+11=40 a154+00=1E00 a179+00=B600 a179+11=40 a182+11=40 a187+00=1000 a187+11=41 "
        "b16+0A=FFFFFFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=05 b30+0A=FFFFFFFF b30+12=0000000000 "
        "b30+18=00 b30+1A=8000 b37+0A=FFFFFFFF b37+12=0000000000 b37+18=00 b37+1A=8000 b38+0A=FFFFFFFF "
        "b38+12=0000000000 b38+18=00 b38+1A=8000 b70+0A=FFFFFFFF b70+12=0000000000 b70+18=00 b70+1A=8000 "
        "b102+0A=FFFF b102+12=0000000000 b102+18=00 b102+1A=8000 b179+0A=FFFFFFFF b179+12=0000000000 "
        "b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 b182+18=00 b182+1A=8000 b187+07=05 "
        "b187+0A=FFFFFFFF b187+12=00000000000100 b187+1A=8000 city22+16=2C01 city22+1F=5050 city22+22=5401 "
        "city23+02=BB00 city23+0E=1000 city23+12=781EF82A58 city23+18=07 city23+1F=3639 city23+26=72 "
        "city23+2A=0101 city27+00=17 force1+0C=2C01 force7+0C=BC city_work+00=FFFF city_work+06=FFFF "
        "city_work+2A=0000000000000000 battle_work+05=0002 battle_work+C2=FFFFFFFF "
        "battle_work+E8=FFFFFFFFFFFFFFFFFFFF battle_work+112=FFFF seed+00=EC76B899",
    ),
    "garrison_fights_once_more": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "weak_garrison_fights_once_more": Run(
        1, (), False, 0x00000000,
        "seed+00=A67EC641",
    ),
    "dull_garrison_fights_once_more": Run(
        2, (), True, 0x00000000,
        "seed+00=13CD8C83",
    ),
    "dull_garrison_gives_the_city_up": Run(
        1, (), False, 0x00000000,
        "seed+00=A67EC641",
    ),
    "player_fights_once_more": Run(
        1, ((0x08050594, 0),), True, 0xBF6CFB63,
        "",
    ),
    "player_gives_the_city_up": Run(
        1, ((0x08050594, 1),), False, 0xBF6CFB63,
        "",
    ),
    "soldiers_decide": Run(
        1, (), True, 0x00000000,
        "seed+00=A67EC641",
    ),
    "five_fights_wanted": Run(
        1, (), 1, 0x00000000,
        "seed+00=A67EC641",
    ),
    "three_fights_wanted": Run(
        1, (), 3, 0x00000000,
        "seed+00=A67EC641",
    ),
    "fighters_of_a_clever_commander": Run(
        1, (), [187, 182, 16], 0x00000000,
        "seed+00=E7B07E96",
    ),
    "fighters_of_a_dull_commander": Run(
        1, (), [16, 187, 182], 0x00000000,
        "seed+00=7917A88D",
    ),
    "fighters_from_the_second_page": Run(
        1, ((0x0804F0AE, 7), (0x0804F0AE, 6), (0x0804F0AE, 8), (0x0804EEAA, 1)), [38, 102, 154], 0xD5CF684A,
        "seed+00=8374FB95",
    ),
    "fighters_named_twice": Run(
        1, ((0x0804F0AE, 1), (0x0804F0AE, 7), (0x0804F0AE, 6), (0x0804EEAA, 0),
            (0x0804F0AE, 6), (0x0804F0AE, 7), (0x0804F0AE, 9), (0x0804EEAA, 1)), [102, 38, 153], 0x5B9D36D1,
        "seed+00=F5F4DF31",
    ),
    "garrison_goes_inside": Run(
        1, (), None, 0x00000000,
        "a30+00=2500 a30+11=40 a37+00=2600 a37+11=40 a38+11=40 a154+00=1E00 b30+0A=FFFFFFFF "
        "b30+12=0000000000 b30+18=00 b30+1A=8000 b37+0A=FFFFFFFF b37+12=0000000000 b37+18=00 b37+1A=8000 "
        "b38+0A=FFFF b38+12=0000000000 b38+18=00 b38+1A=8000 city22+16=15 city22+1F=6464 city22+22=3D "
        "force1+0C=15 city_work+00=FFFF city_work+2A=0000 city_work+2E=0000 battle_work+C2=FFFFFFFF "
        "battle_work+EC=FFFF",
    ),
    "loser_helpers_leave": Run(
        1, (), None, 0xCBE03ED7,
        "a179+11=40 a182+00=B300 b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 city23+14=F82A07 "
        "city23+1F=6464 city23+26=6B force7+0C=07 city_work+08=FFFF city_work+30=0000 battle_work+EE=FFFF "
        "seed+00=E7B07E96",
    ),
    "loser_helpers_of_the_city_leave": Run(
        1, (), None, 0xF3F15552,
        "a38+09=18 a38+11=41 b38+0A=FFFF b38+12=0000000000 b38+18=00 b38+1A=8000 city22+00=18 city24+02=2600 "
        "city24+16=07 city24+18=01 city24+1F=6464 city24+22=07 force1+0C=6B city_work+02=FFFF "
        "battle_work+EC=FFFF global+23A=05 seed+00=E7B07E96",
    ),
    "helpers_stay_without_a_winner": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "result_line": Run(
        1, (), None, 0x05BBD353,
        "seed+00=A67EC641",
    ),
    "result_line_ruler_beaten": Run(
        1, (), None, 0x632A1854,
        "seed+00=A67EC641",
    ),
    "result_line_of_the_computer": Run(
        1, (), None, 0x8598027D,
        "seed+00=A67EC641",
    ),
    "result_line_commander_beaten": Run(
        1, (), None, 0x1A47A12A,
        "seed+00=A67EC641",
    ),
    "result_line_commander_lost": Run(
        1, (), None, 0x84AB70D4,
        "seed+00=A67EC641",
    ),
    "result_line_retreat": Run(
        1, (), None, 0xE8FBA277,
        "seed+00=A67EC641",
    ),
    "result_line_gate": Run(
        1, (), None, 0xCC7E07B3,
        "seed+00=A67EC641",
    ),
    "result_line_last_fight": Run(
        1, (), None, 0x7ADE0717,
        "seed+00=A67EC641",
    ),
    "result_line_last_fight_without_a_winner": Run(
        1, (), None, 0x7F04FCCE,
        "seed+00=A67EC641",
    ),
    "draw_cell_while_the_map_is_hidden": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "mode_retreats": Run(
        1, (), None, 0x1F18086D,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 a182+11=00 a187+00=B600 a187+11=41 b16+0A=FFFFFFFF "
        "b16+12=0000000000 b16+18=00 b16+1A=8000 b179+0A=FFFF b179+12=0000000000 b179+18=00 b179+1A=8000 "
        "b187+0A=FFFFFFFF b187+12=0000000000 b187+18=00 b187+1A=8000 city23+02=BB city23+0E=1000 "
        "city23+12=781EF82A15 city23+1F=6464 city23+26=79 force7+0C=15 city_work+06=FFFF city_work+2C=0000 "
        "city_work+30=0000 battle_work+05=0002 battle_work+EA=FFFFFFFFFFFF seed+00=8374FB95",
    ),
    "into_the_city_refused": Run(
        1, ((0x08057076, 0),), None, 0x00000000,
        "",
    ),
    "into_the_city_with_everybody": Run(
        1, ((0x08057076, 1),), None, 0x04949388,
        "a30+00=2600 a30+11=40 a37+00=4600 a37+11=40 a38+00=2500 a38+11=40 a70+11=40 a154+00=1E00 "
        "b30+0A=FFFFFFFF b30+12=0000000000 b30+18=00 b30+1A=8000 b37+0A=FFFFFFFFFFFF b37+12=0000000000 "
        "b37+18=00 b37+1A=8000 b38+09=00 b38+10=26 b38+14=000000 b38+18=00 b38+1A=8000 b70+0A=FFFF "
        "b70+12=0000000000 b70+18=00 b70+1A=8000 city22+16=15 city22+1F=6464 city22+22=3D force1+0C=15 "
        "city_work+00=FFFF battle_work+C2=FFFFFFFF battle_work+112=FFFF seed+00=94E48127",
    ),
    "besieged_unit_goes_inside": Run(
        1, ((0x080582FC, 0),), 0, 0xFC044B8C,
        "a37+11=40 a154+00=2500 b30+0C=FFFF b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+16=07 "
        "city22+1F=6464 city22+22=2F force1+0C=07 battle_work+C4=FFFF seed+00=A67EC641",
    ),
    "besieged_unit_goes_away": Run(
        1, ((0x080582FC, 1), (0x08057D02, 1),), 0, 0xB66EDCDE,
        "a37+09=18 a37+11=41 b30+0C=FFFF b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+00=18 "
        "city24+02=2500 city24+16=07 city24+18=01 city24+1F=6464 city24+22=07 force1+0C=6B "
        "battle_work+C4=FFFF global+23A=05 seed+00=E7B07E96",
    ),
    "besieged_unit_stays": Run(
        1, ((0x080582FC, NONE),), 0, 0x00000000,
        "",
    ),
    "besieged_city_given_up": Run(
        1, ((0x080582FC, 0), (0x08058730, 1), (0x08058582, 1), (0x08057D02, 0), (0x08057D02, 1),), 0, 0xFC183931,
        "a30+09=15 a30+11=41 a37+09=18 a37+11=40 a38+00=66 a38+09=18 a70+00=FFFF a102+09=18 a111+09=18 "
        "a123+00=25 a123+09=18 a153+00=FFFF a154+00=FFFF a186+09=18 b30+0A=FFFFFFFF b30+12=0000000000 "
        "b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 b38+10=2600 b38+1A=80 "
        "b70+0C=9900 b70+10=4600 b70+1A=8001 b102+10=6600 b102+1A=80 b111+10=6F00 b111+1A=80 b123+10=7B00 "
        "b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 b154+0C=B400 b154+10=9A00 b154+1A=8001 "
        "b180+10=B400 b180+1A=8001 b186+10=BA00 b186+1A=80 city21+02=1E00 city21+12=AC0D301107 city21+18=01 "
        "city21+1F=6464 city21+22=07 city22+00=18 city22+02=FFFF city22+12=00000000 city24+00=15 "
        "city24+02=BA00 city24+16=07 city24+18=01 city24+1F=6464 city24+22=07 force1+0C=D6 city_work+00=FFFF "
        "city_work+24=4600 city_work+2A=0000 city_work+2E=0000 battle_work+05=0102 battle_work+C2=FFFFFFFF "
        "global+237=05 global+23A=05 seed+00=E27856E9",
    ),
    "besieged_city_kept": Run(
        1, ((0x080582FC, 0), (0x08058730, 0),), 0, 0xFA3AB311,
        "",
    ),
    "residents_sent_away": Run(
        1, ((0x080582FC, 1), (0x08058582, 0), (0x08058A98, (2, 4)),), 0, 0x13381080,
        "a38+00=66 a70+00=6F a70+09=15 a70+11=01 a102+00=7B a111+00=FFFF a111+09=15 b70+10=4600 b70+1A=80 "
        "b111+10=6F00 b111+1A=80 city21+02=4600 city21+18=01 city22+00=15 force1+0C=64 global+237=05 "
        "seed+00=3D9B6BC4",
    ),
    "residents_stay": Run(
        1, ((0x080582FC, 1), (0x08058582, NONE),), 0, 0x00000000,
        "",
    ),
    "city_without_an_army_given_up": Run(
        1, (), None, 0x5ED26D80,
        "a38+00=66 a38+09=18 a70+00=FFFF a102+09=18 a111+09=18 a123+00=FFFF a123+09=18 a153+00=FFFF "
        "a154+00=FFFF a186+09=18 b38+10=2600 b38+1A=80 b70+0C=9900 b70+10=4600 b70+1A=8001 b102+10=6600 "
        "b102+1A=80 b111+10=6F00 b111+1A=80 b123+10=7B00 b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 "
        "b154+0C=B400 b154+10=9A00 b154+1A=8001 b180+10=B400 b180+1A=8001 b186+10=BA00 b186+1A=80 "
        "city22+00=18 city22+02=FFFF city22+12=00000000 city24+02=BA00 city24+12=AC0D3011 city24+18=01 "
        "force1+0C=64 city_work+24=4600 global+23A=05 seed+00=D7A1BFD2",
    ),
    "surrender_no_envoy": Run(
        1, ((0x0805A5B4, 0), (0x0805927C, NONE),), 0, 0x00000000,
        "seed+00=A67EC641",
    ),
    "surrender_refused": Run(
        1, ((0x0805A5B4, 0), (0x0805927C, 0),), 0, 0x069F9F6B,
        "b187+16=00 b187+1A=A9 seed+00=DFD5F60F",
    ),
    "surrender_agreed": Run(
        6, ((0x0805A5B4, 0), (0x0805927C, 0),), 0, 0x4F527620,
        "a30+00=2500 a30+11=40 a37+11=40 a154+00=1E00 b30+0A=FFFFFFFF b30+12=00 b30+14=000000 b30+18=00 "
        "b30+1A=8000 b37+0A=FFFF b37+12=00 b37+14=000000 b37+18=00 b37+1A=8000 b187+16=00 b187+1A=A9 "
        "city22+16=3E city22+22=2A force1+0C=3E city_work+00=FFFF city_work+2A=0000 city_work+2E=0000 "
        "battle_work+05=0103 battle_work+C2=FFFFFFFF seed+00=D529F5D0",
    ),
    "city_opened_for_the_army": Run(
        1, ((0x0805A5B4, 1), (0x0805927C, 0),), 0, 0x7618A818,
        "a30+00=2500 a30+09=15 a30+11=41 a37+00=2600 a37+09=15 a37+11=40 a38+09=15 a38+11=00 a70+09=15 "
        "a102+09=15 a111+09=15 a123+09=15 a153+09=15 a154+09=15 a180+09=15 b30+0A=FFFFFFFF b30+12=00 "
        "b30+14=000000 b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=00 b37+14=000000 b37+18=00 b37+1A=8000 "
        "b187+16=00 b187+1A=A9 city21+02=1E00 city21+16=02 city21+1F=5050 city21+22=02 city22+02=FFFF "
        "city22+12=00000000 city22+18=FF force1+02=FF force1+0C=02 city_work+00=FFFF "
        "city_work+2A=000030110000EC13 battle_work+05=0102 battle_work+C2=FFFFFFFF global+238=05 "
        "seed+00=DFD5F60F",
    ),
    "city_offered_to_the_army": Run(
        1, ((0x0805A5B4, 0), (0x0805927C, 1), (0x08059BA2, 1),), 0, 0xA590B453,
        "a30+00=2500 a30+09=18 a30+11=40 a37+00=2600 a37+09=18 a37+11=40 a38+09=18 a70+09=18 a102+09=18 "
        "a111+09=18 a123+09=18 a153+09=18 a154+09=18 a186+00=1E a186+09=18 b30+0A=FFFFFFFF b30+12=0000000000 "
        "b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+02=FFFF "
        "city22+12=00000000 city22+18=FF city24+02=BA00 city24+16=0E city24+1F=6464 city24+22=0E "
        "force1+02=FF force1+0C=0E city_work+00=FFFF city_work+2A=000030110000EC13 battle_work+05=0102 "
        "battle_work+C2=FFFFFFFF seed+00=DFD5F60F",
    ),
    "peace_without_a_price": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 500), (0x08059ED0, NONE),), 0, 0x00000000,
        "",
    ),
    "peace_bought": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 3000), (0x08059ED0, 4000), (0x0805927C, 1),), 0, 0x1ED62002,
        "a16+11=40 a179+11=00 a182+00=1000 a187+00=B300 a187+11=41 b16+0A=FFFF b16+12=0000000000 b16+18=00 "
        "b16+1A=8000 b30+16=00 b30+1A=AA b187+0A=FFFFFFFF b187+12=0000000000 b187+18=00 b187+1A=8000 "
        "city22+12=90016400 city23+02=BB city23+0E=1000 city23+12=302A983A0E city23+1F=6464 city23+26=72 "
        "force7+0C=0E city_work+06=FFFF city_work+2A=9001000064000000 battle_work+05=0006 "
        "battle_work+EA=FFFFFFFF seed+00=DFD5F60F",
    ),
    "peace_refused": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 100), (0x08059ED0, 200), (0x0805927C, 1),), 0, 0x68214CCD,
        "b30+16=00 b30+1A=AA seed+00=DFD5F60F",
    ),
    "enter": Run(
        1, (), None, 0x00000000,
        "b16+08=80 b16+0A=1009 b16+17=64 b16+1A=08 b30+08=80 b30+0A=0704 b30+17=64 b30+1A=68 b37+08=80 "
        "b37+0A=0605 b37+17=64 b37+1A=08 b38+08=80 b38+0A=0606 b38+17=64 b38+1A=08 b179+08=80 "
        "b179+0A=100A b179+17=64 b179+1A=48 b187+08=80 b187+0A=0E0A b187+17=64 b187+1A=28 "
        "city_work+0D=03 battle_work+00=01 battle_work+03=04 battle_work+05=FFFF battle_work+0A=BA "
        "battle_work+0C=FFFFFFFFBB battle_work+12=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFF1E "
        "battle_work+C6=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF25 "
        "battle_work+EC=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF26 ba"
        "ttle_work+114=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FF10 battle_work+1A0=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFBB "
        "battle_work+1C4=FFFFB3 battle_work+1C8=FFFFFFFFFFFF battle_work+1D6=35 battle_work+1D8=FFFF low+"
        "00=020206060606010101010101010101010105050502020206060606010101010101010101010505050202020206060"
        "101010101010101010105050505020202060606060101010101010101010505050502020202060606010101010101010"
        "101010505050202020202060606010101010101010101050505020202020202060606010101010101010101050502060"
        "202020606060601010101010101010105050202020202020202010601010101010101010105020202020202020206060"
        "601010101010105050502 low+CA=02 low+CC=02 low+CE=02 low+D0=02 low+D2=06 low+D4=01 low+D6=01 "
        "low+D8=01 low+DA=05 high+00=03030202020202020202020202020202020304060303030202020202020202020202"
        "020202030506030303030202020202020202020202020304050603030302020202020202020202020202030405060303"
        "030302020202020202020202020202030406030303030302020202020202020202020203040503030303030302020202"
        "020202020202020204040302030303020202020202020202020202020304030303030303030302020202020202020202"
        "0204030303030303030302020202020202020203040503 high+CA=03 high+CC=03 high+CE=03 high+D0=03 "
        "high+D2=02 high+D4=02 high+D6=02 high+D8=02 high+DA=04 raw+00=FFFF04040404 raw+0B=FF05050505FFFF"
        "FFFFFFFFFFFF04FFFFFFFFFFFFFFFFFF05FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF07FFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF0607FF0706FF07FF06FFFF070606FFFFFFFF060606FF060606FF06060607FF"
        "060606FFFFFFFFFF0607FFFF06FF07FF06FFFFFF07FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF03FF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFF01FFFF0303FFFFFFFFFFFFFF02FF02FF02FF0101FFFFFF03FF03FFFFFFFFFFFFFF"
        "02FF02FF01FF01FFFFFF selected+00=FFFF seed+00=7AE6A666",
    ),
    "enter_castle": Run(
        1, (), None, 0x00000000,
        "b16+08=80 b16+0A=1207 b16+17=64 b16+1A=08 b30+08=80 b30+0A=0B02 b30+17=64 b30+1A=28 b37+08=80 "
        "b37+0A=0A03 b37+17=64 b37+1A=08 b38+08=80 b38+0A=0903 b38+17=64 b38+1A=08 b179+08=80 "
        "b179+0A=1008 b179+17=64 b179+1A=08 b187+08=80 b187+0A=1107 b187+17=64 b187+1A=28 "
        "city_work+0D=03 city_work+11=46 battle_work+00=01 battle_work+03=04 battle_work+05=FFFF "
        "battle_work+0A=BA battle_work+0C=FFFFFFFFBB battle_work+12=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF1E "
        "battle_work+7E=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF26 "
        "battle_work+A2=25 battle_work+A4=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFBB "
        "battle_work+152=10 "
        "battle_work+154=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFB3 battle_wo"
        "rk+178=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF "
        "battle_work+1D6=37 battle_work+1D8=FFFF low+0C=0A0A0A0A0A low+20=0A0A low+23=0C0C low+2B=0A "
        "low+33=0A0A0C low+37=0C0C low+3B=02 low+3E=0A0A low+45=0A0A0C0C0C low+4B=0C0C060602 "
        "low+52=0A0A0A0A low+57=0A0A0C0C0D0C0C low+5F=06060206060A0A0A low+6A=0A0C0C0C0D0D0C0C "
        "low+73=02060602020A0A0A0A0A low+7F=0C0C0C0D010C060202020602020A0A0A low+90=0C "
        "low+93=0C0C0C010101010606020606020A low+A4=0C low+A7=0C0C0101010101010102060202 low+B8=0C01 "
        "low+BB=01010101060606010101010606 low+CC=01 low+CE=01 low+D0=01 low+D2=06 low+D4=02 low+D6=02 "
        "low+D8=01 low+DA=01 high+0C=0606060606 high+20=0606 high+23=0505 high+2B=06 high+33=060605 "
        "high+37=0404 high+3B=02 high+3E=0606 high+45=0606050504 high+4B=0303020202 high+52=06060606 "
        "high+57=06060505050404 high+5F=0202020202060606 high+6A=0605050405050403 "
        "high+73=02020202020606060606 high+7F=04040405020302020202020202060606 high+90=05 "
        "high+93=0404030202020202020202020206 high+A4=04 high+A7=03030202020202020202020202 high+B8=0302 "
        "high+BB=02020202020202020202020202 high+CC=02 high+CE=02 high+D0=02 high+D2=02 high+D4=02 "
        "high+D6=02 high+D8=02 high+DA=02 raw+00=FFFFFFFFFFFFFFFFFFFFFFFF "
        "raw+11=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFF raw+22=FFFFFFFFFFFFFFFFFF raw+2C=FFFFFFFFFFFFFF0B "
        "raw+35=FFFFFFFFFFFFFFFFFF raw+40=FFFFFFFFFF0B0BFFFFFFFFFFFFFFFF01FFFF raw+56=FF "
        "raw+59=FFFFFFFFFFFFFFFF010101 raw+67=FFFFFF raw+6B=FFFFFFFFFFFFFFFFFFFFFF0101 "
        "raw+7D=FFFFFFFFFFFF0AFFFFFF raw+88=FFFFFFFF raw+8F=FFFFFFFFFFFFFF0AFFFF raw+9B=FFFF020202 raw+A1"
        "=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFF020202FFFFFFFFFFFFFFFFFFFF030303FFFFFF020202FFFFFFFFFFFFFFFFFFFF0"
        "3FF03FF03FFFFFF02FFFFFF selected+00=FFFF seed+00=81C214BE",
    ),
    "enter_with_a_player": Run(
        1, ((0x080478D0, 196), (0x080478D0, 214), (0x0804807C, 214),), None, 0x00000000,
        "b16+08=80 b16+0A=0E0A b16+17=64 b16+1A=48 b30+08=80 b30+0A=0704 b30+17=64 b30+1A=68 b187+08=80 "
        "b187+0A=1009 b187+17=64 b187+1A=28 city_work+0D=03 battle_work+00=01 battle_work+02=0304 "
        "battle_work+05=FFFF battle_work+0A=BA battle_work+0C=FFFFFFFFBB battle_work+12=FFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF1E battle_work+C6=FFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFBB "
        "battle_work+1A0=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF10 "
        "battle_work+1C4=FFFFFFFFFFFFFFFFFFFF battle_work+1D6=35 battle_work+1D8=FFFF low+00=020206060606"
        "010101010101010101010105050502020206060606010101010101010101010505050202020206060101010101010101"
        "010105050505020202060606060101010101010101010505050502020202060606010101010101010101010505050202"
        "020202060606010101010101010101050505020202020202060606010101010101010101050502060202020606060601"
        "010101010101010105050202020202020202010601010101010101010105020202020202020206060601010101010105"
        "050502 low+CA=02 low+CC=02 low+CE=02 low+D0=02 low+D2=06 low+D4=01 low+D6=01 low+D8=01 "
        "low+DA=05 high+00=030302020202020202020202020202020203040603030302020202020202020202020202020305"
        "060303030302020202020202020202020203040506030303020202020202020202020202020304050603030303020202"
        "020202020202020202020304060303030303020202020202020202020202030405030303030303020202020202020202"
        "020202040403020303030202020202020202020202020203040303030303030303020202020202020202020204030303"
        "030303030302020202020202020203040503 high+CA=03 high+CC=03 high+CE=03 high+D0=03 high+D2=02 "
        "high+D4=02 high+D6=02 high+D8=02 high+DA=04 raw+00=FFFF04040404 raw+0B=FF05050505FFFFFFFFFFFFFFF"
        "F04FFFFFFFFFFFFFFFFFF05FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF07FFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFF0607FF0706FF07FF06FFFF070606FFFFFFFF060606FF060606FF06060607FF060606FFFFF"
        "FFFFF0607FFFF06FF07FF06FFFFFF07FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF03FFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFF01FFFF0303FFFFFFFFFFFFFF02FF02FF02FF0101FFFFFF03FF03FFFFFFFFFFFFFF02FF02FF01F"
        "F01FFFFFF selected+00=FFFF seed+00=8A227C23",
    ),
    "enter_on_an_old_grid": Run(
        1, (), None, 0x00000000,
        "b16+08=80 b16+0A=1009 b16+17=64 b16+1A=08 b30+08=80 b30+0A=0704 b30+17=64 b30+1A=68 b37+08=80 "
        "b37+0A=0605 b37+17=64 b37+1A=08 b38+08=80 b38+0A=0606 b38+17=64 b38+1A=08 b179+08=80 "
        "b179+0A=100A b179+17=64 b179+1A=48 b187+08=80 b187+0A=0E0A b187+17=64 b187+1A=28 "
        "city_work+0D=03 battle_work+00=01 battle_work+03=04 battle_work+05=FFFF battle_work+0A=BA "
        "battle_work+0C=FFFFFFFFBB battle_work+12=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFF1E "
        "battle_work+C6=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF25 "
        "battle_work+EC=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF26 ba"
        "ttle_work+114=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        "FF10 battle_work+1A0=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFBB "
        "battle_work+1C4=FFFFB3 battle_work+1C8=FFFFFFFFFFFF battle_work+1D6=35 battle_work+1D8=FFFF low+"
        "00=020206060606010101010101010101010105050502020206060606010101010101010101010505050202020206060"
        "101010101010101010105050505020202060606060101010101010101010505050502020202060606010101010101010"
        "101010505050202020202060606010101010101010101050505020202020202060606010101010101010101050502060"
        "202020606060601010101010101010105050202020202020202010601010101010101010105020202020202020206060"
        "601010101010105050502 low+CA=02 low+CC=02 low+CE=02 low+D0=02 low+D2=06 low+D4=01 low+D6=01 "
        "low+D8=01 low+DA=05 high+00=03030202020202020202020202020202020304060303030202020202020202020202"
        "020202030506030303030202020202020202020202020304050603030302020202020202020202020202030405060303"
        "030302020202020202020202020202030406030303030302020202020202020202020203040503030303030302020202"
        "020202020202020204040302030303020202020202020202020202020304030303030303030302020202020202020202"
        "0204030303030303030302020202020202020203040503 high+CA=03 high+CC=03 high+CE=03 high+D0=03 "
        "high+D2=02 high+D4=02 high+D6=02 high+D8=02 high+DA=04 raw+00=FFFF04040404 raw+0B=FF05050505FFFF"
        "FFFFFFFFFFFF04FFFFFFFFFFFFFFFFFF05FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF07FFFFFFFF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF0607FF0706FF07FF06FFFF070606FFFFFFFF060606FF060606FF06060607FF"
        "060606FFFFFFFFFF0607FFFF06FF07FF06FFFFFF07FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF03FF"
        "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFF01FFFF0303FFFFFFFFFFFFFF02FF02FF02FF0101FFFFFF03FF03FFFFFFFFFFFFFF"
        "02FF02FF01FF01FFFFFF selected+00=FFFF seed+00=7AE6A666",
    ),
    "members_everyone": Run(
        1, (), [30, 37, 38], 0x00000000,
        "",
    ),
    "members_on_the_map": Run(
        1, (), [30, 37, 38], 0x00000000,
        "",
    ),
    "start_cells_army": Run(
        1, (), (177, 195, 196, 214, 216), 0x00000000,
        "",
    ),
    "start_cells_garrison": Run(
        1, (), (83, 87, 91, 95, 96, 101, 102, 103, 105, 109, 110, 111, 114, 115, 116, 122, 126, 130), 0x00000000,
        "",
    ),
    "start_cells_in_the_castle": Run(
        1, (), (12, 13, 14, 15, 16, 32, 33, 43, 51, 52, 62, 63, 69, 70, 82, 83, 84, 85, 87, 88, 100, 101, 102, 120, 121, 122, 123, 124, 135, 140, 141, 142, 153, 154, 160), 0x00000000,
        "",
    ),
    "place_unit": Run(
        1, ((0x080478D0, 196),), None, 0x00000000,
        "b187+0A=1009 b187+1A=29 battle_work+19E=BB00",
    ),
    "deploy_side": Run(
        1, (), None, 0x00000000,
        "b30+0A=0A05 b30+1A=6A b37+0A=0606 b37+1A=0A b38+0A=0704 b38+1A=0A battle_work+C4=2600 "
        "battle_work+F2=1E00 battle_work+112=2500 seed+00=CFF46675",
    ),
    "deploy_side_by_player": Run(
        1, ((0x080478D0, 196), (0x080478D0, 214), (0x0804807C, 214),), None, 0x00000000,
        "b16+0A=0E0A b16+1A=49 b187+0A=1009 b187+1A=29 battle_work+02=03 battle_work+19E=BB00 "
        "battle_work+1C2=1000",
    ),
    "food_keeper": Run(
        1, ((0x0804807C, 107),), None, 0x00000000,
        "b16+1A=49 battle_work+02=03",
    ),
    "late_units": Run(
        1, (), None, 0x00000000,
        "b179+0A=1009 b179+1A=49 battle_work+19E=B300 seed+00=F9723895",
    ),
    "traps_pits": Run(
        1, (), None, 0x00000000,
        "city_work+32=0C05080609040E060404 seed+00=F5F4DF31",
    ),
    "traps_brushwood": Run(
        1, (), None, 0x00000000,
        "city_work+13=01 city_work+32=0604 seed+00=E19259EF",
    ),
    "pits": Run(
        1, ((0x080488E6, 1), (0x08048544, 94), (0x08048544, 112), (0x08048544, 89),), None, 0xAD49E38D,
        "city_work+32=0E040C050904 seed+00=E7B07E96",
    ),
    "brushwood": Run(
        1, ((0x08048C10, 1), (0x08048A56, 94),), None, 0x3C0BD14F,
        "city_work+13=01 city_work+32=0E04 seed+00=3D9B6BC4",
    ),
    "search": Run(
        1, (), None, 0xE5BDD60B,
        "city_work+3C=080609040E060C050404 seed+00=8A227C23",
    ),
    "dig_by_rule": Run(
        1, (), None, 0x00000000,
        "city_work+32=0E0608060E04 seed+00=2C32BD0A",
    ),
    "castle": Run(
        1, (), None, 0x4C09FB7D,
        "a70+00=FFFF a70+11=48 a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 "
        "a153+00=FFFF a153+11=48 a154+11=48 a186+00=FFFF a186+11=48 b16+0A=1107 b16+16=00 b16+18=00 "
        "b16+1A=08 b30+0A=0E07 b30+1A=2A b37+0A=0D07 b38+0A=09036F00 b70+08=80 b70+0A=0C029A00 "
        "b70+10=4600A00F b70+17=64 b70+1A=0801 b102+08=80 b102+10=BA00 b102+17=64 b102+1A=0201 b111+08=80 "
        "b111+0A=0B027B0099006F00A00F b111+17=64 b111+1A=0A01 b123+08=80 b123+0A=0A034600 b123+10=7B00A00F "
        "b123+17=64 b123+1A=0801 b153+08=80 b153+10=6F00 b153+17=64 b153+1A=0201 b154+08=80 b154+0A=1000 "
        "b154+10=9A00A00F b154+17=64 b154+1A=0801 b179+0A=1008 b179+16=00 b179+18=00 b179+1A=08 b186+08=80 "
        "b186+0A=0F061E006600BA00A00F b186+17=64 b186+1A=2A01 b187+0A=1207 b187+16=00 b187+18=00 b187+1A=28 "
        "city22+02=FFFF city22+16=00 city22+22=0A city_work+00=BA city_work+0C=16 city_work+10=0046 "
        "city_work+1C=15 city_work+2A=480D city_work+2E=0410 battle_work+36=9A00 battle_work+7C=6F004600 "
        "battle_work+A0=26007B00 battle_work+C2=FFFFFFFF battle_work+EA=FFFFFFFFFFFF battle_work+124=BA00 "
        "battle_work+148=25001E00 battle_work+150=1000BB00 battle_work+176=B300 battle_work+1D6=33 low+00=000"
        "0000000000000000000000A0A0A0A0A0000000000000000000000000000000A0A000C0C0000000000000A000000000000000"
        "A0A0C000C0C00000200000A0A00000000000A0A0C0C0C000C0C06060200000A0A0A0A000A0A0C0C0D0C0C0006060206060A0"
        "A0A0000000A0C0C0C0D0D0C0C0002060602020A0A0A0A0A00000C0C0C0D "
        "low+84=0C060202020602020A0A0A000C00000C0C0C low+9A=0606020606020A0000000C00000C0C01 "
        "low+B0=02060202000000000C010001010101060606 low+C5=01060600 low+CA=00 low+CC=01 low+CE=01 low+D0=01 "
        "low+D4=02 low+D6=02 low+DA=01 high+00=00000000000000000000000006060606060000000000000000000000000000"
        "000606000505000000000000060000000000000006060500040400000200000606000000000006060505040003 "
        "high+4D=020202000006060606000606050505040400 high+61=020202060606000000060505040505040300 "
        "high+75=0202020606060606000004040405 high+84=03 high+8A=020206060600050000040403 "
        "high+9E=020206000000040000 high+A8=03 high+B3=0200000000 high+B9=020002 high+C5=02020200 high+CA=00 "
        "high+CC=02 high+CE=02 high+D0=02 high+DA=02 raw+02=FFFFFFFFFFFFFFFFFF raw+0C=0000000000 raw+18=FF "
        "raw+20=0000FF raw+2B=00 raw+33=0B00 raw+3D=FF0000 raw+45=0B0B raw+4F=01 raw+52=00000000FF0000FF "
        "raw+5B=FF raw+5E=FFFFFF010101000000FF raw+69=FF00FF raw+6D=FFFFFFFF raw+72=FFFFFF "
        "raw+76=01010000000000 raw+7E=FF raw+80=FF raw+82=FF0A raw+86=FF00 raw+8C=000000 raw+96=0A "
        "raw+99=0000 raw+9D=02020200 raw+B0=020202 raw+B4=FFFF raw+BD=030303 raw+C1=FF raw+C3=020202 "
        "raw+C8=FF raw+CA=FF raw+D0=03 raw+D2=03 raw+D4=03 raw+D6=FF raw+D8=02 seed+00=8E44F33B",
    ),
    "castle_with_players": Run(
        1, ((0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 30), (0x080B8C98, 2), (0x080B8DE8, 1), (0x08049CEE, 0), (0x080478D0, 87), (0x080478D0, 85), (0x080478D0, 88), (0x080478D0, 178), (0x080478D0, 177),), None, 0x4C09FB7D,
        "a186+00=FFFF a186+11=48 b16+0A=1108 b16+1A=09 b30+0A=05 b30+1A=2A b37+0A=08 b186+08=80 "
        "b186+0A=07041E00 b186+10=BA00B80B b186+17=64 b186+1A=2801 b187+0A=1208 city22+02=26 city22+16=3C "
        "force1+0C=3C city_work+00=BA city_work+0C=16 city_work+10=0046 city_work+2A=480D city_work+2E=0410 "
        "battle_work+C0=1E00FFFFBA battle_work+C6=2500 battle_work+EA=FFFFFFFF battle_work+178=1000BB00 "
        "battle_work+1D6=33 low+00=0000000000000000000000000A0A0A0A0A0000000000000000000000000000000A0A000C0C"
        "0000000000000A000000000000000A0A0C000C0C00000200000A0A00000000000A0A0C0C0C000C0C06060200000A0A0A0A00"
        "0A0A0C0C0D0C0C0006060206060A0A0A0000000A0C0C0C0D0D0C0C0002060602020A0A0A0A0A00000C0C0C0D "
        "low+84=0C060202020602020A0A0A000C00000C0C0C low+9A=0606020606020A0000000C00000C0C01 "
        "low+B0=02060202000000000C010001010101060606 low+C5=01060600 low+CA=00 low+CC=01 low+CE=01 low+D0=01 "
        "low+D4=02 low+D6=02 low+DA=01 high+00=00000000000000000000000006060606060000000000000000000000000000"
        "000606000505000000000000060000000000000006060500040400000200000606000000000006060505040003 "
        "high+4D=020202000006060606000606050505040400 high+61=020202060606000000060505040505040300 "
        "high+75=0202020606060606000004040405 high+84=03 high+8A=020206060600050000040403 "
        "high+9E=020206000000040000 high+A8=03 high+B3=0200000000 high+B9=020002 high+C5=02020200 high+CA=00 "
        "high+CC=02 high+CE=02 high+D0=02 high+DA=02 raw+02=FFFFFFFFFFFFFFFFFF raw+0C=0000000000 raw+18=FF "
        "raw+20=0000FF raw+2B=00 raw+33=0B00 raw+3D=FF0000 raw+45=0B0B raw+4F=01 raw+52=00000000FF0000FF "
        "raw+5B=FF raw+5E=FFFFFF010101000000FF raw+69=FF00FF raw+6D=FFFFFFFF raw+72=FFFFFF "
        "raw+76=01010000000000 raw+7E=FF raw+80=FF raw+82=FF0A raw+86=FF00 raw+8C=000000 raw+96=0A "
        "raw+99=0000 raw+9D=02020200 raw+B0=020202 raw+B4=FFFF raw+BD=030303 raw+C1=FF raw+C3=020202 "
        "raw+C8=FF raw+CA=FF raw+D0=03 raw+D2=03 raw+D4=03 raw+D6=FF raw+D8=02 seed+00=A67EC641",
    ),
    "garrison": Run(
        1, (), None, 0x00000000,
        "a38+00=FFFF a38+11=48 a70+00=FFFF a70+11=48 a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 "
        "a123+00=FFFF a123+11=48 a153+00=FFFF a153+11=48 a154+11=48 a186+00=FFFF a186+11=48 b37+0C=6F00 "
        "b38+10=BA00 b38+1A=0201 b70+0C=9A00 b70+10=4600A00F b70+1B=01 b102+10=6F00 b102+1A=0201 "
        "b111+0C=7B0066006F00A00F b111+1A=0201 b123+0C=460099007B00A00F b123+1B=01 b153+10=7B00 b153+1B=01 "
        "b154+10=9A00A00F b154+1B=01 b186+0C=1E002600BA00A00F b186+1A=2201 city22+02=FFFF city22+16=00 "
        "city22+22=0A city_work+00=BA",
    ),
    "regroup": Run(
        1, (), None, 0x00000000,
        "b16+0A=FFFF b16+12=BC025C5C00 b16+18=00 b16+1A=00 b179+0A=FFFF b179+14=5C5C00 b179+18=00 b179+1A=00 "
        "b187+0A=FFFF b187+12=84035C5C00 b187+18=00 b187+1A=20 city_work+1C=17",
    ),
    "engines": Run(
        1, (), None, 0x00000000,
        "b16+0A=FFFF b16+16=00 b16+18=00 b16+1A=00 b179+0A=FFFF b179+16=00 b179+18=00 b179+1A=00 "
        "b187+0A=FFFF b187+16=00 b187+18=00 b187+1A=20 city_work+1C=15",
    ),
    "garrison_by_player": Run(
        1, ((0x080B8874, 1), (0x080B8640, 1), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 30), (0x080B8C98, 1), (0x080B8C98, 2), (0x080B8DE8, 1),), None, 0x00000000,
        "a111+00=99 a123+00=FFFF a123+11=48 a186+00=FFFF a186+11=48 b123+10=BA00 b123+1A=0201 "
        "b186+0C=1E007B00BA00B80B b186+1A=2201 city22+02=26 city22+16=3C city22+22=0A force1+0C=3C "
        "city_work+00=BA",
    ),
    "garrison_of_an_empty_city": Run(
        1, ((0x080B8874, 3), (0x080B8640, 0), (0x080B8874, 15), (0x080B8C98, 2), (0x080B8DE8, 1),), None, 0x00000000,
        "b187+0C=1E b187+12=00000000 b187+1B=01 force1+0C=5A city_work+00=BB",
    ),
    "regroup_by_player": Run(
        1, ((0x08049CEE, 1), (0x080B8C98, 0), (0x080B7326, 10), (0x080B8C98, 3), (0x080B7326, 4), (0x080B8C98, 2), (0x080B8DE8, 1),), None, 0x00000000,
        "b16+0A=FFFF b16+12=9001 b16+16=00 b16+18=00 b16+1A=00 b187+0A=FFFF b187+12=E803 b187+16=00 "
        "b187+18=00 b187+1A=20 city_work+1C=0E",
    ),
    "prisoner_without_a_side": Run(
        1, (), None, 0x00000000,
        "a399+0A=09 b16+0C=B300 city_work+24=FFFF",
    ),
    "sortie": Run(
        1, ((0x080B8874, 0), (0x080B8640, 0), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 30), (0x080B8C98, 2), (0x080B8DE8, 1), (0x080478D0, 96),), 0, 0x00000000,
        "a186+00=FFFF a186+11=48 b30+1A=4A b186+08=80 b186+0A=10041E00 b186+10=BA00B80B b186+17=64 "
        "b186+1A=A801 city22+02=26 city22+16=3C force1+0C=3C city_work+00=BA battle_work+D6=BA00",
    ),
    "move_to_a_unit_without_a_cell": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "side_with_an_officer_without_a_unit": Run(
        1, (), 0, 0xF670DCD4,
        "b30+07=03 b30+12=8C b30+16=00 b30+1A=EA b37+07=02 b37+12=96 b37+16=00 b37+1A=8A b187+12=30 "
        "selected+00=2500 seed+00=1F817E98",
    ),
    "side_with_men_whom_nobody_leads": Run(
        1, (), 0, 0xF670DCD4,
        "b30+07=03 b30+12=8C b30+16=00 b30+1A=EA b37+07=02 b37+12=96 b37+16=00 b37+1A=8A b187+12=30 "
        "battle_work+1D6=33 selected+00=2500 seed+00=1F817E98",
    ),
    "ring_that_runs_into_the_enemies": Run(
        1, (), 0, 0xA19561B3,
        "b16+07=03 b16+12=7D b16+16=00 b16+1A=C9 b30+07=01 b30+12=87 b30+16=00 b30+1A=EA b37+07=02 b37+12=83 "
        "b37+16=00 b37+1A=8A b187+12=EF01 b187+16=00 battle_work+1D6=33 selected+00=1000 seed+00=AF55078C",
    ),
    "stones_at_a_unit": Run(
        1, (), [3, 0], 0x00000000,
        "seed+00=251FC5DD",
    ),
    "stones_at_a_unit_without_a_cell": Run(
        1, (), [255, 255], 0x00000000,
        "",
    ),
    "stones_at_a_unit_on_a_bridge": Run(
        1, (), [15, 1], 0x00000000,
        "seed+00=13F0326E",
    ),
    "whole_side_ends_its_turn": Run(
        1, ((0x0804C264, NONE), (0x0804AF7C, 1),), 0, 0x00000000,
        "b30+16=00 b37+16=00 seed+00=19BDD869",
    ),
    "whole_side_taken_back": Run(
        1, ((0x0804C8F2, 1), (0x0804C91A, 1), (0x0804C264, NONE), (0x0804AF7C, 1),), 0, 0x00000000,
        "b30+16=00 b30+1A=6A b37+16=00 b37+1A=0A seed+00=BFAF543B",
    ),
    "whole_side_not_taken_back": Run(
        1, ((0x0804C8F2, 1), (0x0804C91A, 0),), 0, 0xF81294B3,
        "b16+12=AC b30+07=02 b30+16=00 b30+18=02 b30+1A=FA b37+07=02 b37+16=00 b37+18=02 b37+1A=9A "
        "b187+12=A9 battle_work+1DD=70 battle_work+1DF=1FC001FC battle_work+1E4=1FC001FC "
        "battle_work+1E9=0F80 battle_work+1EC=20 selected+00=1E00 seed+00=0A70415F",
    ),
    "whole_side_left_alone": Run(
        1, ((0x0804C8F2, 0),), 0, 0xF81294B3,
        "b16+12=AB b30+07=03 b30+16=00 b30+18=02 b30+1A=FA b37+07=01 b37+16=00 b37+18=02 b37+1A=9A "
        "b187+12=AB battle_work+1DD=70 battle_work+1DF=1FC001FC battle_work+1E4=1FC001FC "
        "battle_work+1E9=0F80 battle_work+1EC=20 selected+00=1E00 seed+00=93FE01F3",
    ),
    "half_the_side_handed_over": Run(
        1, ((0x0804C264, NONE), (0x0804AF7C, 1),), 0, 0xF670DCD4,
        "b30+07=03 b30+12=99 b30+16=00 b30+1A=EA b37+07=02 b37+12=87 b37+16=00 b37+1A=9A b187+12=1C "
        "selected+00=2500 seed+00=10AF60C8",
    ),
    "whole_side_that_goes_on": Run(
        1, (), 0, 0xF670DCD4,
        "b30+07=03 b30+12=99 b30+16=00 b30+1A=FA b37+07=02 b37+12=87 b37+16=00 b37+1A=9A b187+12=1C "
        "selected+00=2500 global+00=40 seed+00=10AF60C8",
    ),
    "side_turn": Run(
        1, ((0x0804C264, 87), (0x0804BE5C, 89), (0x0804C264, NONE), (0x0804AF7C, 1),), 0, 0x00000000,
        "b30+16=00 b37+0A=09 b37+16=00 b37+1A=8A battle_work+C4=FFFF battle_work+C8=2500 selected+00=2500 "
        "seed+00=DD0D99E7",
    ),
    "choose_unit": Run(
        1, ((0x0804C264, 87),), 1, 0x00000000,
        "selected+00=2500",
    ),
    "choose_unit_after_a_no": Run(
        1, ((0x0804C264, NONE), (0x0804AF7C, 0), (0x0804C264, 87),), 1, 0x00000000,
        "selected+00=2500",
    ),
    "choose_unit_ends_the_turn": Run(
        1, ((0x0804C264, NONE), (0x0804AF7C, 1),), 0, 0x00000000,
        "b30+16=00 b37+16=00",
    ),
    "choose_unit_confused_first": Run(
        1, ((0x0804C264, 87), (0x0804C264, 86),), 1, 0x08874DDE,
        "b37+16=00 b37+1A=8A selected+00=1E00 seed+00=E7B07E96",
    ),
    "confused_unit_not_chosen": Run(
        1, (), 0, 0x08874DDE,
        "b37+16=00 b37+1A=8A seed+00=E7B07E96",
    ),
    "trapped_unit_not_chosen": Run(
        1, (), 0, 0x5FEAA740,
        "b37+16=00 b37+1A=8A seed+00=E7B07E96",
    ),
    "unit_in_the_fire_chosen": Run(
        1, (), 1, 0x5653D784,
        "selected+00=2500 seed+00=A67EC641",
    ),
    "tired_unit_not_chosen": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "end_turn_beside_the_computer": Run(
        1, ((0x0804AF7C, 1),), 1, 0x00000000,
        "b30+16=00",
    ),
    "end_turn_refused": Run(
        1, ((0x0804AF7C, 0),), 0, 0x00000000,
        "",
    ),
    "end_turn": Run(
        1, ((0x0804AF7C, 0),), 0, 0x00000000,
        "",
    ),
    "unit_orders_move": Run(
        1, ((0x0804BE5C, 89),), 0, 0x00000000,
        "b37+0A=09 b37+16=00 b37+1A=8A battle_work+C4=FFFF battle_work+C8=2500 seed+00=DD0D99E7",
    ),
    "unit_orders_left": Run(
        1, ((0x0804BE5C, NONE),), 0, 0x00000000,
        "",
    ),
    "unit_orders_other_unit": Run(
        1, ((0x0804BE5C, 86), (0x0804BE5C, 86), (0x08032F54, NONE), (0x0804BE5C, NONE),), 0, 0x00000000,
        "selected+00=1E",
    ),
    "unit_orders_gate": Run(
        1, ((0x0804BE5C, 91),), 0, 0x00000000,
        "b187+07=02 b187+16=00 b187+1A=A8 city_work+11=43 seed+00=3D9B6BC4",
    ),
    "unit_orders_after_its_turn": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "unit_orders_of_the_computers_unit": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "unit_orders_second_cell_of_a_catapult": Run(
        1, ((0x0804BE5C, 85), (0x08032F54, NONE), (0x0804BE5C, NONE),), 0, 0x00000000,
        "",
    ),
    "unit_orders_end_a_battle_without_a_garrison": Run(
        1, ((0x0804BE5C, 0),), 1, 0x00000000,
        "battle_work+05=0101",
    ),
    "unit_orders_end_a_battle_with_a_beaten_ruler": Run(
        1, ((0x0804BE5C, 0),), 1, 0x00000000,
        "battle_work+05=0100",
    ),
    "side_turn_without_a_ready_unit": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "side_turn_of_the_computers_units": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "occupied_cell_handed_over": Run(
        1, (), 1, 0x00000000,
        "",
    ),
    "occupied_cell_tired": Run(
        1, (), 2, 0x00000000,
        "selected+00=25",
    ),
    "occupied_cell_other_enemy": Run(
        1, ((0x0802C908, NONE),), 1, 0x00000000,
        "",
    ),
    "occupied_cell_enemy": Run(
        1, ((0x0802C908, NONE),), 1, 0x00000000,
        "",
    ),
    "occupied_cell_own": Run(
        1, (), 2, 0x00000000,
        "selected+00=25",
    ),
    "own_orders": Run(
        1, (), (0, 1, 4, 7, 8), 0x00000000,
        "",
    ),
    "own_orders_in_the_castle": Run(
        1, (), (0, 1, 2, 4, 6, 7, 8, 10), 0x00000000,
        "",
    ),
    "own_menu_left": Run(
        1, ((0x08032F54, NONE),), None, 0x00000000,
        "",
    ),
    "own_menu_delegates": Run(
        1, ((0x08032F54, 4), (0x0804B586, 86), (0x0804B4BC, 1),), None, 0x00000000,
        "b30+1A=7A b37+1A=1A",
    ),
    "information": Run(
        1, ((0x0804B35A, 86), (0x080BD67A, NONE), (0x0804B1D0, 106), (0x0804B09A, 1), (0x080BD67A, NONE), (0x0804B1D0, NONE),), 0, 0xE2E33E61,
        "city_work+2A=90 battle_work+1CE=01",
    ),
    "information_empty_cell": Run(
        1, ((0x0804B35A, 86), (0x080BD67A, NONE), (0x0804B1D0, 105), (0x0804B35A, 86), (0x080BD67A, NONE), (0x0804B1D0, NONE),), 0, 0x847C9DB1,
        "",
    ),
    "delegate": Run(
        1, ((0x0804B586, 87), (0x0804B50A, 1), (0x0804B586, NONE),), 0, 0x00000000,
        "b37+1A=1A",
    ),
    "show_traps": Run(
        1, (), 0, 0xA36D7A44,
        "",
    ),
    "move": Run(
        1, (), None, 0x00000000,
        "b37+0A=09 b37+16=00 b37+1A=8A battle_work+C4=FFFF battle_work+C8=2500 seed+00=DD0D99E7",
    ),
    "move_over_an_own_unit": Run(
        1, (), None, 0x00000000,
        "b37+0A=0B b37+16=00 b37+1A=8A battle_work+CC=2500 battle_work+D0=FFFF seed+00=DD0D99E7",
    ),
    "army_of_two_units": Run(
        1, ((0x080B8874, 0), (0x080B8640, 0), (0x080B8874, 3), (0x080B8640, 1), (0x080B8874, 4), (0x080B8640, 2), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 60), (0x080B8C98, 3), (0x080B7326, 40), (0x080B8C98, 4), (0x080B8C98, 2), (0x080B8DE8, 1),), 187, 0x00000000,
        "packet+00=451703 packet+04=BB packet+06=FFFFFFFFB3 packet+0C=B6 "
        "packet+0E=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF packet+23=01 packet+28=3C packet+2A=28 "
        "packet+32=64 packet+34=3C packet+36=32 packet+38=32 packet+3E=24270A0504 packet+44=A8060102",
    ),
    "army_given_up": Run(
        1, ((0x080B8874, 0), (0x080B8640, 0), (0x080B8874, NONE), (0x080B8902, 0), (0x080B8874, NONE), (0x080B8902, 1),), NONE, 0x00000000,
        "packet+00=451703 packet+04=BB packet+06=FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF "
        "packet+32=C8 packet+34=64 packet+36=32 packet+38=32 packet+3E=24270A0504 packet+44=A8060102",
    ),
    "launch": Run(
        1, ((0x080965B4, 1),), None, 0x51DC006B,
        "a16+00=FFFF a16+11=48 a30+00=FFFF a30+11=48 a37+00=FFFF a37+11=48 a38+00=FFFF a38+11=48 a70+00=FFFF "
        "a70+11=48 a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 a153+00=FFFF "
        "a153+11=48 a154+11=48 a179+00=FFFF a182+00=B300 a182+11=01 a186+00=FFFF a186+11=48 a187+00=FFFF "
        "a187+11=48 b16+10=100070172724 b16+1B=04 b30+0C=6F0046001E00B0043848 b30+18=04 b30+1A=0201 "
        "b37+0E=6600BA00 b37+1A=0101 b38+10=7B00 b38+1A=0201 b70+0E=99001E00 b70+1A=0201 b102+10=BA00 "
        "b102+1A=0101 b111+0C=7B009A006F00B0043848 b111+18=04 b111+1A=0201 b123+0E=26007B0058023848 "
        "b123+18=04 b123+1A=0201 b153+10=1E00 b153+1A=0201 b154+10=6F00 b154+1A=0201 "
        "b186+0C=1E002500BA008C0A3848 b186+1A=2101 b187+0C=1000 b187+10=BB0070172724 b187+1A=2004 "
        "city22+02=FFFF city22+14=CA0D0F city22+22=0A city22+26=17 city23+02=B6 city23+0E=FFFF "
        "city23+12=901A282350 force1+0C=0F force7+0C=50 city_work+00=BA city_work+02=FFFFFFFFBB "
        "city_work+08=FFFFFFFF26 city_work+10=01 city_work+1E=FFFFFFFFFFFFFFFFFFFFFFFF "
        "city_work+2C=E8033A02D007FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF packet+00=011600 packet+04=BA "
        "packet+06=250066001E packet+0C=460099006F009A00 packet+16=7B002600 packet+22=01020202 packet+28=1B "
        "packet+2A=0C packet+2C=0C packet+2E=06 packet+32=0F packet+34=17 packet+36=0A packet+38=00 "
        "packet+3E=4838 packet+41=040A global+02=02 seed+00=E7B07E96",
    ),
    "launch_on_a_small_garrison": Run(
        1, ((0x080965B4, 1),), None, 0x51DC006B,
        "a16+00=FFFF a16+11=48 a30+00=FFFF a30+11=48 a37+00=FFFF a37+11=48 a38+00=FFFF a38+11=48 "
        "a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 a123+11=48 a179+00=FFFF a182+00=B300 a182+11=01 "
        "a186+00=FFFF a186+11=48 a187+00=FFFF a187+11=48 b16+10=100070172724 b16+1B=04 "
        "b30+0C=6F0025001E0078053848 b30+1B=01 b37+10=1E00 b37+1B=01 b38+10=6F00 b38+1B=01 b102+10=BA00 "
        "b102+1A=0201 b111+0E=26006F0078053848 b111+1B=01 b123+0E=6600BA00 b123+1A=0201 "
        "b186+0C=1E007B00BA00540B3848 b186+18=04 b186+1A=2201 b187+0C=1000 b187+10=BB0070172724 "
        "b187+1A=2004 city22+02=FFFF city22+14=CA0D0F city22+22=0B city23+02=B6 city23+0E=FFFF "
        "city23+12=901A282350 force1+0C=0F force7+0C=50 city_work+00=BA city_work+02=FFFFFFFFBB "
        "city_work+08=FFFFFFFF26 city_work+10=01 city_work+1E=FFFFFFFFFFFFFFFFFFFFFFFF "
        "city_work+2C=E8033A02D007FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF packet+00=011600 packet+04=BA "
        "packet+06=7B0066001E packet+0C=2500 packet+10=6F002600 packet+22=02 packet+28=1D packet+2A=0E "
        "packet+2C=0E packet+32=0F packet+34=32 packet+36=0B packet+38=00 packet+3E=4838070307 global+02=02 "
        "seed+00=E7B07E96",
    ),
    "launch_relief": Run(
        1, (), None, 0x842B9DAC,
        "a179+11=48 a182+00=FFFF b179+0C=BB00 b179+10=B300D0072724 b179+1A=2004 city23+12=2C "
        "city23+14=60223C force7+0C=3C city_work+06=B3 city_work+2C=4C04 city_work+30=9808 saved+89E=B3 "
        "saved+8C4=4C04 saved+8C8=9808 summary+B2=B3 seed+00=A67EC641",
    ),
    "war_fought_and_settled": Run(
        1, (), None, 0x9EC3E52B,
        "a91+11=40 a130+00=5B00 a130+11=41 a154+00=A300 a163+11=40 b91+07=0B80 b91+10=5B b91+17=64 "
        "b91+1A=8000 b130+07=0B80 b130+0E=FFFF b130+12=00000000 b130+17=64 b130+1A=8000 b163+07=0680 "
        "b163+12=00000000 b163+17=64 b163+1A=8000 city16+02=8200 city16+12=1C0CF3144E city31+12=100E311452 "
        "force0+0C=52 force17+0C=4E city_work+00=FFFF city_work+06=FFFF city_work+0D=02 city_work+2A=000000 "
        "city_work+2E=000000 summary+80=FFFFFFFFFFFFFFFF seed+00=928540C9",
    ),
    "war_with_a_joint_army": Run(
        1, (), None, 0x7C024352,
        "a3+11=40 a5+00=2800 a5+11=41 a10+09=15 a10+11=42 a16+00=4500 a16+11=40 a17+11=40 a38+00=1100 "
        "a38+11=40 a40+00=8D00 a40+11=40 a69+00=2600 a69+11=40 a76+00=7900 a97+00=0300 a97+11=40 "
        "a121+00=1000 a121+11=40 a141+00=6100 a141+11=40 b3+07=0380 b3+0E=FFFF b3+12=00000000 b3+17=64 "
        "b3+1A=8000 b5+07=0280 b5+0C=FFFFFFFF b5+12=00000000 b5+17=64 b5+1A=8000 b10+08=80 b10+12=00000000 "
        "b10+17=64 b10+1A=0000 b16+10=10 b16+1A=8000 b17+0E=FFFF b17+12=00000000 b17+1A=8000 b38+10=26 "
        "b38+1A=8000 b40+07=0280 b40+0E=FFFF28 b40+17=64 b40+1A=8000 b69+0C=FFFFFFFF b69+12=00000000 "
        "b69+18=00 b69+1A=8000 b97+07=0380 b97+10=61 b97+17=64 b97+1A=8000 b121+0E=FFFF79 b121+1A=8000 "
        "b141+07=0280 b141+10=8D b141+17=64 b141+1A=8000 city12+0C=1100 city12+16=CC city12+22=50 "
        "city21+02=0500 city21+08=0A00 city21+12=88132F16F6 force1+0C=F6 force3+0C=1E01 force3+0F=22 "
        "city_work+00=FFFF city_work+06=FFFFFFFF city_work+2A=000000 city_work+2E=000000 "
        "summary+A8=FFFFFFFFFFFFFFFF seed+00=964DE8B7",
    ),
    "war_with_stratagems": Run(
        1, (), None, 0x47574078,
        "a3+11=40 a10+00=7B00 a10+11=40 a18+11=00 a25+00=4D00 a59+11=40 a64+00=6300 a64+11=40 a77+00=3B00 "
        "a77+11=40 a99+00=0A00 a99+11=40 a100+00=9000 a100+11=40 a122+00=1200 a122+11=41 a123+00=6400 "
        "a123+11=40 a127+00=A000 a127+11=40 a141+00=0300 a144+00=7F00 a144+11=40 a145+00=A100 a160+11=40 "
        "a161+00=4000 a161+11=40 b3+08=80 b3+12=00000000 b3+17=64 b3+1A=8000 b10+07=0380 b10+10=0A b10+17=64 "
        "b10+1A=8000 b59+0E=FFFF b59+12=00000000 b59+1A=8000 b64+07=0380 b64+10=40 b64+17=64 b64+1A=8000 "
        "b77+10=4D b77+1A=8000 b99+07=0380 b99+0E=FFFF63 b99+17=64 b99+1A=8000 b100+07=0580 b100+10=64 "
        "b100+17=64 b100+1A=8000 b122+07=0380 b122+0C=FFFFFFFF b122+12=00000000 b122+17=6400 b122+1A=8000 "
        "b123+07=0380 b123+0C=FFFFFFFF b123+12=00000000 b123+17=64 b123+1A=8000 b127+07=0580 b127+10=7F "
        "b127+17=64 b127+1A=8000 b144+07=0580 b144+0C=FFFFFFFF b144+12=00000000 b144+17=6400 b144+1A=8000 "
        "b160+07=0580 b160+0E=FFFF b160+12=00000000 b160+17=6400 b160+1A=8000 b161+07=0380 b161+0E=FFFFA1 "
        "b161+17=64 b161+1A=8000 city10+02=7A city10+0C=9000 city10+12=E01569253101 city10+22=50 "
        "city10+24=32 city11+16=96 city21+12=24133216ED force1+0C=ED force3+0C=B801 city_work+00=FFFFFFFF "
        "city_work+06=FFFF city_work+0D=02 city_work+11=A0 city_work+2A=000000 city_work+2E=000000 "
        "city_work+34=0908 summary+50=FFFFFFFFFFFFFFFF seed+00=4B3501C5",
    ),
    "war_of_many_rounds": Run(
        1, (), None, 0x08F3F7B5,
        "a91+11=40 a130+00=5B00 a154+00=A300 a154+11=41 a163+11=40 b91+07=0780 b91+12=00000000 b91+17=64 "
        "b91+1A=8000 b154+07=0780 b154+0E=FFFF b154+12=00000000 b154+17=64 b154+1A=8000 b163+07=0780 "
        "b163+10=A3 b163+17=64 b163+1A=8000 city16+12=1C0C49154F city31+02=9A00 city31+12=100E64135D "
        "force0+0C=5D force17+0C=4F city_work+00=FFFF city_work+06=FFFF city_work+0D=04 city_work+2A=000000 "
        "city_work+2E=000000 summary+F8=FFFFFFFFFFFFFFFF seed+00=588AF5BD",
    ),
    "supplies_are_lost_without_a_map": Run(
        1, (), None, 0x509809E5,
        "b130+12=DB1B b130+1A=28 b163+08=03 b163+12=00000000 b163+1A=80 city_work+06=FFFF city_work+1E=A300 "
        "city_work+2E=B60300 seed+00=DB88AE7A",
    ),
    "road_out_of_a_city_at_war": Run(
        1, (), 0, 0x64D5EF62,
        "seed+00=A67EC641",
    ),
    "road_to_a_city_at_war": Run(
        1, ((0x08051BF0, 22), (0x08051BF0, 255),), 0, 0x7D49589E,
        "seed+00=A67EC641",
    ),
    "talk_in_a_city_at_war": Run(
        1, (), 0, 0x64D5EF62,
        "seed+00=A67EC641",
    ),
    "nobody_asked_to_join": Run(
        1, ((0x08051D66, NONE),), 0, 0x00000000,
        "",
    ),
    "free_officers_are_moles": Run(
        1, (), None, 0x00000000,
        "a187+09=18 force7+2A=18 seed+00=32DF4BF9",
    ),
    "advice_to_spy": Run(
        2, ((0x0809366A, 1), (0x08093872, 1), (0x08093B54, 3), (0x08093BE2, 1),), 1, 0xE5A01060,
        "a16+08=55 a16+11=D0 b16+03=F23305 seed+00=6F27EDE4",
    ),
    "advice_of_a_known_city": Run(
        2, ((0x0809366A, 1), (0x08093872, 1), (0x0801F278, 1),), 0, 0x173558FC,
        "a16+08=55 a16+11=40 b154+01=07 b154+09=01 seed+00=683413FF",
    ),
    "advice_refused": Run(
        2, ((0x0809366A, 1), (0x08093872, 0),), 0, 0xE11D267F,
        "a16+08=53 seed+00=4E1A72B2",
    ),
    "war_command_marches": Run(
        1, ((0x08093CC4, 22), (0x080B8874, 0), (0x080B8640, 0), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 60), (0x080B8C98, 2), (0x080B8DE8, 1), (0x080940CC, 500), (0x08094164, 900), (0x0801F278, 1), (0x080965B4, 0),), 1, 0xCD143F57,
        "a16+11=01 a30+00=FFFF a30+11=48 a37+00=FFFF a37+11=48 a38+00=FFFF a38+11=48 a70+00=FFFF a70+11=48 "
        "a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 a153+00=FFFF a153+11=48 "
        "a154+11=48 a186+00=FFFF a186+11=48 a187+00=FFFF a187+11=48 b30+0C=6F0046001E00B0043848 b30+18=04 "
        "b30+1A=0201 b37+0E=6600BA00 b37+1A=0101 b38+10=7B00 b38+1A=0201 b70+0E=99001E00 b70+1A=0201 "
        "b102+10=BA00 b102+1A=0101 b111+0C=7B009A006F00B0043848 b111+18=04 b111+1A=0201 "
        "b123+0E=26007B0058023848 b123+18=04 b123+1A=0201 b153+10=1E00 b153+1A=0201 b154+10=6F00 "
        "b154+1A=0201 b186+0C=1E002500BA008C0A3848 b186+1A=2101 b187+10=BB0070172724 b187+1A=2004 "
        "city22+02=FFFF city22+14=CA0D0F city22+22=0A city22+26=17 city23+02=10 city23+0E=FFFF "
        "city23+12=841C74278C force1+0C=0F force7+0C=8C city_work+00=BA city_work+02=FFFFFFFFBB "
        "city_work+08=FFFFFFFF26 city_work+10=01 city_work+1E=FFFFFFFFFFFFFFFFFFFFFFFF "
        "city_work+2C=F4013A028403FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF packet+00=0116 packet+04=BA "
        "packet+06=25 packet+08=66 packet+0A=1E packet+0C=46 packet+0E=99 packet+10=6F packet+12=9A "
        "packet+14=FFFF7B packet+18=26 packet+1A=FFFFFFFFFFFFFFFF01020202 packet+28=1B packet+2A=0C "
        "packet+2C=0C packet+2E=06 packet+32=0F packet+34=17 packet+36=0A packet+3E=48380A040A "
        "packet+44=A8060102 global+02=02 seed+00=8374FB95",
    ),
    "war_command_out_of_a_full_store": Run(
        1, ((0x08093CC4, 22), (0x080B8874, 0), (0x080B8640, 0), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 60), (0x080B8C98, 2), (0x080B8DE8, 1), (0x080940CC, 500), (0x08094164, 900), (0x0801F278, 1), (0x080965B4, 0),), 1, 0xCD143F57,
        "a16+11=01 a30+00=FFFF a30+11=48 a37+00=FFFF a37+11=48 a38+00=FFFF a38+11=48 a70+00=FFFF a70+11=48 "
        "a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 a153+00=FFFF a153+11=48 "
        "a154+11=48 a186+00=FFFF a186+11=48 a187+00=FFFF a187+11=48 b30+0C=6F0046001E00B0043848 b30+18=04 "
        "b30+1A=0201 b37+0E=6600BA00 b37+1A=0101 b38+10=7B00 b38+1A=0201 b70+0E=99001E00 b70+1A=0201 "
        "b102+10=BA00 b102+1A=0101 b111+0C=7B009A006F00B0043848 b111+18=04 b111+1A=0201 "
        "b123+0E=26007B0058023848 b123+18=04 b123+1A=0201 b153+10=1E00 b153+1A=0201 b154+10=6F00 "
        "b154+1A=0201 b186+0C=1E002500BA008C0A3848 b186+1A=2101 b187+10=BB0070172724 b187+1A=2004 "
        "city22+02=FFFF city22+14=CA0D0F city22+22=0A city22+26=17 city23+02=10 city23+0E=FFFF "
        "city23+12=841C74278C force1+0C=0F force7+0C=8C city_work+00=BA city_work+02=FFFFFFFFBB "
        "city_work+08=FFFFFFFF26 city_work+10=01 city_work+1E=FFFFFFFFFFFFFFFFFFFFFFFF "
        "city_work+2C=F4013A028403FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF packet+00=0116 packet+04=BA "
        "packet+06=25 packet+08=66 packet+0A=1E packet+0C=46 packet+0E=99 packet+10=6F packet+12=9A "
        "packet+14=FFFF7B packet+18=26 packet+1A=FFFFFFFFFFFFFFFF01020202 packet+28=1B packet+2A=0C "
        "packet+2C=0C packet+2E=06 packet+32=0F packet+34=17 packet+36=0A packet+3E=48380A040A "
        "packet+44=A8060102 global+02=02 seed+00=8374FB95",
    ),
    "war_command_takes_catapults": Run(
        1, ((0x08093CC4, 22), (0x080B8874, 0), (0x080B8640, 0), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 60), (0x080B8C98, 2), (0x080B8DE8, 1), (0x08094032, 1), (0x080940CC, 500), (0x08094164, 900), (0x0801F278, 1), (0x080965B4, 0),), 1, 0xCD143F57,
        "a16+11=01 a30+00=FFFF a30+11=48 a37+00=FFFF a37+11=48 a38+00=FFFF a38+11=48 a70+00=FFFF a70+11=48 "
        "a102+00=FFFF a102+11=48 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 a153+00=FFFF a153+11=48 "
        "a154+11=48 a186+00=FFFF a186+11=48 a187+00=FFFF a187+11=48 b30+0C=6F0046001E00B0043848 b30+18=04 "
        "b30+1A=0201 b37+0E=6600BA00 b37+1A=0101 b38+10=7B00 b38+1A=0201 b70+0E=99001E00 b70+1A=0201 "
        "b102+10=BA00 b102+1A=0101 b111+0C=7B009A006F00B0043848 b111+18=04 b111+1A=0201 "
        "b123+0E=26007B0058023848 b123+18=04 b123+1A=0201 b153+10=1E00 b153+1A=0201 b154+10=6F00 "
        "b154+1A=0201 b186+0C=1E002500BA008C0A3848 b186+1A=2101 b187+10=BB0070172724 b187+1A=2004 "
        "city22+02=FFFF city22+14=CA0D0F city22+22=0A city22+26=17 city23+02=10 city23+0E=FFFF "
        "city23+12=841C74278C city23+2A=02 force1+0C=0F force7+0C=8C city_work+00=BA "
        "city_work+02=FFFFFFFFBB city_work+08=FFFFFFFF26 city_work+10=01 city_work+15=01 "
        "city_work+1E=FFFFFFFFFFFFFFFFFFFFFFFF "
        "city_work+2C=F4013A028403FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF packet+00=0116 packet+04=BA "
        "packet+06=25 packet+08=66 packet+0A=1E packet+0C=46 packet+0E=99 packet+10=6F packet+12=9A "
        "packet+14=FFFF7B packet+18=26 packet+1A=FFFFFFFFFFFFFFFF01020202 packet+28=1B packet+2A=0C "
        "packet+2C=0C packet+2E=06 packet+32=0F packet+34=17 packet+36=0A packet+3E=48380A040A "
        "packet+44=A8060102 global+02=02 seed+00=8374FB95",
    ),
    "war_command_has_room_for_one": Run(
        1, ((0x08093CC4, 22), (0x08093D78, 1), (0x080B8874, NONE), (0x080B8902, 1),), 0, 0x00000000,
        "packet+00=43 packet+04=FFFF packet+28=00 packet+32=50 packet+40=010301",
    ),
    "war_command_has_no_room": Run(
        1, ((0x08093CC4, 22), (0x08093D78, 1), (0x08093CC4, 255),), 0, 0xAF5A2980,
        "seed+00=E7B07E96",
    ),
    "war_command_left": Run(
        1, ((0x08093CC4, 255),), 0, 0x00000000,
        "",
    ),
    "enter_a_battle_of_last_month": Run(
        1, (), None, 0,
        "b30+1A=6A b187+1A=29 battle_work+03=0201 seed+00=E7B07E96",
    ),
    "enter_a_siege_of_last_month": Run(
        1, (), None, 0,
        "b30+1A=2A b187+1A=29 city_work+2A=D204 city_work+2E=A05B battle_work+03=0201 low+6B=0F0F low+7F=0F0F "
        "low+93=0F0F low+A7=0F0F seed+00=E7B07E96",
    ),
    "attack_nobody": Run(
        1, (), None, 0x00000000,
        "b30+07=01 b30+12=BA b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_with_soldiers": Run(
        1, (), None, 0x00000000,
        "a399+02=27 b30+07=01 b30+12=D712 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_who_is_taken": Run(
        1, (), None, 0xB662487C,
        "a398+0E=FFFF a399+02=00 a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=23 b30+15=5200 b30+1A=EA "
        "battle_work+08=02 seed+00=DFD5F60F",
    ),
    "attack_nobody_and_be_taken": Run(
        1, (), None, 0x777E0EBD,
        "a399+02=16 b30+15=61 b37+0C=FFFF b37+15=61 b38+07=01 b38+0A=FFFF b38+12=00 b38+14=000000 b38+1A=80 "
        "city_work+24=2600 seed+00=DFD5F60F",
    ),
    "attack_nobody_and_lose_a_unit": Run(
        1, (), None, 0xA8094509,
        "a399+02=16 b30+0C=FFFF b30+15=61 b37+07=01 b37+09=00 b37+0C=2600 b37+10=25 b37+14=0000 b37+1A=80 "
        "b38+07=01 b38+0A=FFFF b38+0E=FFFF b38+12=00 b38+14=000000 b38+1A=80 city_work+24=2500 "
        "seed+00=DFD5F60F",
    ),
    "attack_nobody_with_a_head": Run(
        1, (), None, 0x00000000,
        "a399+02=9C16 b30+07=01 b30+12=881A b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_with_a_crowd": Run(
        1, (), None, 0x00000000,
        "a399+02=259F b30+07=01 b30+12=552D b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_with_engines": Run(
        1, (), None, 0x00000000,
        "a399+02=2C b30+07=01 b30+12=2222 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_on_a_lake": Run(
        1, (), None, 0x00000000,
        "a399+02=8E12 b30+07=01 b30+12=8222 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_in_the_last_corner": Run(
        1, (), None, 0x00000000,
        "a399+02=5E b30+07=01 b30+12=5221 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_under_the_map": Run(
        1, (), None, 0x00000000,
        "a399+02=5012 b30+07=01 b30+12=DD22 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "attack_nobody_outside_the_map": Run(
        1, (), None, 0x00000000,
        "a399+02=03 b30+07=01 b30+12=D621 b30+16=00 b30+1A=EA seed+00=7EBC54BF",
    ),
    "power_of_nobody_on_foot": Run(
        1, (), 10693, 0x00000000,
        "",
    ),
    "power_of_nobody_on_horses": Run(
        1, (), 11680, 0x00000000,
        "",
    ),
    "power_of_nobody_with_a_city": Run(
        1, (), 3704, 0x00000000,
        "",
    ),
    "power_of_nobody_on_the_first_lake": Run(
        1, (), 6685, 0x00000000,
        "",
    ),
    "power_of_nobody_on_the_last_lake": Run(
        1, (), 6685, 0x00000000,
        "",
    ),
    "power_of_nobody_in_a_castle": Run(
        1, (), 5065, 0x00000000,
        "",
    ),
    "power_of_nobody_with_crossbows": Run(
        1, (), 3445, 0x00000000,
        "",
    ),
    "place_outside_in_rain": Run(
        1, (), 9, 0x00000000,
        "",
    ),
    "place_outside_in_snow": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "place_outside_in_rain_at_a_castle": Run(
        1, (), 10, 0x00000000,
        "",
    ),
    "place_outside_in_snow_at_a_castle": Run(
        1, (), 9, 0x00000000,
        "",
    ),
    "gate_cell_beside_the_map": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "gate_where_none_is": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "gate_at_the_last_cell": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "gate_that_is_the_acting_unit": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "gate_that_is_another_unit": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "gate_behind_the_maps": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "nobody_stands_higher": Run(
        1, (), 17284, 0x00000000,
        "",
    ),
    "nobody_stands_lower": Run(
        1, (), 6173, 0x00000000,
        "",
    ),
    "nobody_stands_far_below": Run(
        1, (), 1235, 0x00000000,
        "",
    ),
    "draw_the_cell_of_who_is_gone": Run(
        1, (), None, 0x00000000,
        "low+87=EF",
    ),
    "draw_a_cell_behind_the_fires": Run(
        1, (), None, 0x00000000,
        "battle_work+00=EF",
    ),
    "draw_a_cell_before_the_ground": Run(
        1, (), None, 0x00000000,
        "battle_work+1F7=EF",
    ),
    "draw_a_cell_on_the_ground": Run(
        1, (), None, 0x00000000,
        "low+00=EF",
    ),
    "draw_a_cell_under_the_map": Run(
        1, (), None, 0x00000000,
        "city_work+63=BF",
    ),
    "draw_a_cell_beside_the_map": Run(
        1, (), None, 0x00000000,
        "city_work+63=7F",
    ),
    "draw_a_cell_outside_on_a_field": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "draw_a_cell_outside_at_a_castle": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "attack_nobody_and_take_a_force": Run(
        1, (), 2999413915, 0xB662487C,
        "a398+0E=FFFF3702 a399+02=00 a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=24 b30+15=5200 b30+1A=EA "
        "force12+1E=FFFFFFFF force12+24=3702 force12+2E=8E08 battle_work+08=02 seed+00=DFD5F60F",
    ),
    "attack_nobody_in_front_of_a_unit": Run(
        1, (), 2999413915, 0x00A89DCE,
        "a16+09=15 a16+11=40 a38+00=FFFF a70+00=6F a70+09=18 a102+00=FFFF a111+09=18 a123+00=FFFF a123+09=18 "
        "a153+00=FFFF a186+00=46 a186+09=18 a187+00=1000 a187+09=15 a187+11=41 a398+0E=FFFF3702 a399+02=00 "
        "a399+04=000000 a399+0A=8E08 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=01 b30+12=24 "
        "b30+15=5200 b30+1A=EA b38+0C=6600 b38+10=2600 b38+1A=8001 b70+10=4600 b70+1A=80 b102+0C=9900 "
        "b102+10=6600 b102+1A=8001 b111+10=6F00 b111+1A=80 b123+10=7B00 b123+1A=80 b153+0C=9A00 b153+10=9900 "
        "b153+1A=8001 b154+10=9A00 b154+1A=8001 b186+10=BA00 b186+1A=80 b187+0A=FFFFFFFF b187+12=0000000000 "
        "b187+18=00 b187+1A=8000 city21+02=BB00 city21+0E=1000 city21+12=4C0414050E city21+18=07 "
        "city21+1F=5764 city21+26=11 city22+00=18 city22+02=FFFF city24+02=BA00 city24+18=01 city27+00=15 "
        "force1+0C=64 force7+0C=72 force12+1E=FFFFFFFF force12+24=3702 force12+2E=8E08 city_work+06=FFFF "
        "city_work+24=2600 city_work+2C=0000 city_work+30=0000 battle_work+05=0002 battle_work+08=02 "
        "battle_work+EC=FFFF battle_work+19A=FFFF global+23A=05 global+339=05 seed+00=EB0E88E4",
    ),
    "attack_nobody_and_take_a_city": Run(
        1, (), 2999413915, 0xB662487C,
        "a398+0E=FFFF0002 a399+02=00 a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=24 b30+15=5200 b30+1A=EA "
        "city33+52=FFFF3702 city33+58=00 city34+00=00 city34+06=924E force12+1E=FFFFFFFF force12+24=3702 "
        "force12+2E=8E08 battle_work+08=02 seed+00=DFD5F60F",
    ),
    "attack_nobody_and_take_the_work_of_a_city": Run(
        1, (), 2618058692, 0xB662487C,
        "a398+0E=FFFF0003 a399+02=00 a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=24 b30+15=5200 b30+1A=EA "
        "force12+1E=FFFFFFFF force12+24=3702 force12+2E=8E08 battle_work+08=02 seed+00=DFD5F60F",
    ),
    "attack_nobody_and_take_the_last_officer": Run(
        1, (), 2999413915, 0xB662487C,
        "a398+0E=FFFF9101 a399+02=00 a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=24 b30+15=5200 b30+1A=EA "
        "b400+0A=FFFFFFFF b400+10=9001 b400+1A=8E08 city0+0A=FFFF9001 city0+10=910100000000 city0+1A=8E08 "
        "battle_work+08=02 seed+00=DFD5F60F",
    ),
    "way_outside_the_map": Run(
        1, (), (1, 2514831134), 0x00000000,
        "",
    ),
    "way_into_the_word_of_its_mode": Run(
        1, (), (1, 2014083308), 0x00000000,
        "",
    ),
    "way_into_the_word_of_the_side": Run(
        1, (), (1, 4246592626), 0x00000000,
        "",
    ),
    "way_into_its_queue": Run(
        1, (), (0, 890178677), 0x00000000,
        "",
    ),
    "way_of_an_engine_outside_the_map": Run(
        1, (), (1, 1226680906), 0x00000000,
        "",
    ),
    "way_of_an_engine_to_the_edge": Run(
        1, (), (0, 4079950045), 0x00000000,
        "",
    ),
    "way_of_an_engine_to_an_enemy_at_the_edge": Run(
        1, (), (0, 580160538), 0x00000000,
        "",
    ),
    "way_of_an_engine_to_a_friend_at_the_edge": Run(
        1, (), (0, 2587531353), 0x00000000,
        "",
    ),
    "way_of_an_engine_that_has_arrived": Run(
        1, (), (1, 113211232), 0x00000000,
        "",
    ),
    "way_that_ends_beside_an_enemy": Run(
        1, (), (1, 2544573924), 0x00000000,
        "",
    ),
    "way_that_begins_beside_an_enemy": Run(
        1, (), (0, 3649308318), 0x00000000,
        "",
    ),
    "way_in_the_turn_of_the_other_side": Run(
        1, (), (0, 1566770783), 0x00000000,
        "",
    ),
    "way_that_begins_beside_a_friend": Run(
        1, (), (1, 2014083308), 0x00000000,
        "",
    ),
    "way_that_passes_a_friend_beside_an_enemy": Run(
        1, (), (1, 3171183592), 0x00000000,
        "",
    ),
    "way_from_under_the_map": Run(
        1, (), (1, 2014083308), 0x00000000,
        "",
    ),
    "way_of_horses_over_wild_ground": Run(
        1, (), (1, 2136532858), 0x00000000,
        "",
    ),
    "way_outside_a_castle": Run(
        1, (), (0, 448969545), 0x00000000,
        "",
    ),
    "way_into_the_word_of_its_mode_for_the_attackers": Run(
        1, (), (1, 939884697), 0x00000000,
        "",
    ),
    "attack_nobody_together": Run(
        1, (), None, 0x00000000,
        "a399+02=BB20 b30+07=03 b30+12=EF12 b30+16=00 b30+1A=EA b37+07=02 b37+12=0E b37+16=00 b37+1A=8A "
        "b38+07=03 b38+12=00 b38+16=00 b38+1A=8A seed+00=D5112F10",
    ),
    "attack_nobody_together_outside_the_map": Run(
        1, (), None, 0x00000000,
        "a399+02=BE1F b30+07=02 b30+12=3A b30+16=00 b30+1A=EA b37+07=03 b37+12=4B b37+16=00 b37+1A=8A "
        "seed+00=92DED231",
    ),
    "attack_nobody_together_who_is_strong": Run(
        1, (), None, 0x00000000,
        "a399+02=7E70 b30+07=03 b30+12=5516 b30+16=00 b30+1A=EA b37+07=02 b37+12=5E16 b37+16=00 b37+1A=8A "
        "b38+07=03 b38+12=7516 b38+16=00 b38+1A=8A seed+00=D5112F10",
    ),
    "attack_nobody_together_with_few_men": Run(
        1, (), None, 0xB662487C,
        "a398+0E=FFFF a399+02=00 a399+04=000000 a399+0A=8E08 b30+07=03 b30+12=00 b30+14=000000 b30+1A=EA "
        "b37+07=02 b37+12=19 b37+15=5200 b37+1A=8A b38+07=03 b38+12=00 b38+14=000000 b38+1A=8A "
        "battle_work+08=02 seed+00=EAAD371B",
    ),
    "attack_nobody_together_with_too_many": Run(
        1, (), None, 0x00000000,
        "a399+02=05A2 b30+07=03 b30+12=46BE b30+16=00 b30+1A=EA b37+07=02 b37+12=1CBE b37+16=00 b37+1A=8A "
        "b38+07=03 b38+12=3CBF b38+16=00 b38+1A=8A seed+00=D5112F10",
    ),
    "attack_nobody_together_who_is_taken": Run(
        1, (), None, 0xB662487C,
        "a398+0E=FFFF a399+02=0000000000 a399+0A=8E08 b30+07=03 b30+12=5B b30+15=5200 b30+1A=EA b37+07=02 "
        "b37+15=5200 b37+1A=8A b38+07=03 b38+15=5200 b38+1A=8A battle_work+08=02 seed+00=0648EAEE",
    ),
    "attack_nobody_together_and_be_taken": Run(
        1, (), None, 0x4850BDF6,
        "a16+00=B300 a16+09=18 a16+11=41 a179+00=B600 a179+09=18 a179+11=40 a182+09=18 a182+11=40 a399+02=1E "
        "b16+07=02 b16+0A=FFFFFFFF b16+12=00 b16+14=000000 b16+18=00 b16+1A=8000 b179+07=03 b179+0A=FFFFFFFF "
        "b179+12=00 b179+14=000000 b179+18=00 b179+1A=8000 b182+0A=FFFF b182+12=0000000000 b182+18=00 "
        "b182+1A=8000 b187+07=03 b187+0A=FFFFFFFF b187+12=00 b187+14=000000 b187+1A=80 city24+02=1000 "
        "city24+14=140507 city24+18=07 city24+1F=5764 city24+26=0A city27+00=18 force7+0C=6B "
        "city_work+06=FFFF city_work+1E=BB00 city_work+30=0000 battle_work+05=0002 battle_work+08=02 "
        "battle_work+C8=FFFF battle_work+EE=FFFFFFFF battle_work+118=FFFF global+33C=05 seed+00=24CB797A",
    ),
    "attack_nobody_together_and_lose_a_unit": Run(
        1, (), None, 0xF6AC7ABE,
        "a16+09=18 a16+11=40 a179+00=B600 a179+11=41 a181+00=10 a181+09=18 a182+11=40 a399+02=1B b16+07=02 "
        "b16+0A=FFFFFFFFFFFF b16+12=00 b16+14=000000 b16+18=00 b16+1A=8000 b179+07=03 b179+0A=FFFFFFFF "
        "b179+12=00 b179+14=000000 b179+18=00 b179+1A=8000 b181+07=02 b181+09=00 b181+10=B5 b181+1A=80 "
        "b182+0A=FFFF b182+12=0000000000 b182+18=00 b182+1A=8000 b187+07=03 b187+0A=FFFFFFFF b187+12=00 "
        "b187+14=000000 b187+1A=80 city23+02=B300 city23+14=F82A07 city23+18=07 city23+1F=5764 city23+26=6B "
        "city24+02=B500 city24+0E=1000 city24+18=04 city27+00=17 city42+00=18 force4+0C=64 force7+0C=6B "
        "city_work+06=FFFF city_work+1E=BB00 city_work+30=0000 battle_work+05=0002 battle_work+08=02 "
        "battle_work+C8=FFFF battle_work+EE=FFFFFFFF battle_work+118=FFFF global+2BB=05 seed+00=4210CC28",
    ),
    "attack_nobody_together_from_all_sides": Run(
        1, (), None, 0x00000000,
        "a399+02=066D b30+07=03 b30+12=16 b30+16=00 b30+1A=EA b37+07=02 b37+12=36 b37+16=00 b37+1A=8A "
        "b38+07=01 b38+12=1C b38+16=00 b38+1A=8A b70+07=01 b70+12=17 b70+16=00 b70+1A=8A b102+07=03 "
        "b102+12=19 b102+16=00 b102+1A=8A b187+07=01 b187+12=12 b187+16=00 b187+1A=A9 seed+00=6641EE48",
    ),
    "attack_nobody_together_from_all_sides_who_is_taken": Run(
        1, (), None, 0xB662487C,
        "a398+0E=FFFF a399+02=0000000000 a399+0A=8E08 b30+07=03 b30+12=A2 b30+15=5200 b30+1A=EA b37+07=02 "
        "b37+12=B3 b37+15=5200 b37+1A=8A b38+07=01 b38+15=5200 b38+1A=8A b70+07=01 b70+15=5200 b70+1A=8A "
        "b102+07=03 b102+12=9C b102+15=5200 b102+1A=8A b187+07=01 b187+16=00 b187+1A=A9 battle_work+08=02 "
        "seed+00=51F65BB4",
    ),
    "attack_nobody_together_with_a_helper_army": Run(
        1, (), None, 0xB662487C,
        "a398+0E=FFFF a399+02=0000000000 a399+0A=8E08 b30+07=03 b30+12=5B b30+16=00 b30+1A=EA b37+07=02 "
        "b37+16=00 b37+1A=8A b38+07=03 b38+16=00 b38+1A=8A battle_work+08=02 seed+00=0648EAEE",
    ),
    "attack_nobody_together_beside_who_has_acted": Run(
        1, (), None, 0x00000000,
        "a399+02=1521 b30+07=03 b30+12=C912 b30+16=00 b30+1A=EA b70+07=02 b70+12=A812 b70+16=00 b70+1A=8A "
        "seed+00=92DED231",
    ),
    "attack_nobody_together_with_other_luck": Run(
        5, (), None, 0x00000000,
        "a399+02=C620 b30+07=01 b30+12=FA12 b30+16=00 b30+1A=EA b37+07=01 b37+12=DF12 b37+16=00 b37+1A=8A "
        "b38+07=03 b38+12=1E b38+16=00 b38+1A=8A seed+00=9984A3A5",
    ),
    "attack_nobody_with_other_luck": Run(
        5, (), None, 0x00000000,
        "a399+02=3F b30+07=01 b30+12=8C12 b30+16=00 b30+1A=EA seed+00=B2F83CFF",
    ),
    "attack_nobody_with_one_soldier": Run(
        1, (), None, 0xB662487C,
        "a398+0E=FFFF a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=00 b30+14=000000 b30+1A=EA "
        "battle_work+08=02 seed+00=DFD5F60F",
    ),
    "attack_nobody_and_be_taken_by_a_helper_army": Run(
        1, (), None, 0x777E0EBD,
        "a399+02=16 b30+15=61 b37+0C=FFFF b37+15=61 b38+07=01 b38+0A=FFFF b38+12=00 b38+14=000000 b38+1A=80 "
        "city_work+26=2600 seed+00=DFD5F60F",
    ),
    "two_attack_nobody_together": Run(
        1, (), 1, 0xB662487C,
        "a398+0E=FFFF a399+04=000000 a399+0A=8E08 b30+07=03 b30+15=5200 b30+1A=E8 b37+07=03 b37+12=78 "
        "b37+15=5200 b37+1A=8A b38+15=52 battle_work+08=02 seed+00=8DA69883",
    ),
    "two_do_not_attack_nobody_together": Run(
        1, (), 1, 0xB662487C,
        "a398+0E=FFFF a399+04=000000 a399+0A=8E08 b30+07=01 b30+12=86 b30+15=5200 b30+1A=E8 b37+15=52 "
        "b38+15=52 battle_work+08=02 seed+00=DFD5F60F",
    ),
    "catapult_goes_to_nobody_beside_the_map": Run(
        1, (), 1, 0x00000000,
        "b30+0A=0B04 b30+16=00 b30+1A=EE battle_work+CA=1E001E00 battle_work+EE=FFFFFFFF "
        "battle_work+1DA=01F0 battle_work+1DD=7FC01FFF01FBF01E0F01E0F03E0F01F1F01FFF "
        "battle_work+1F1=FFE002A8 seed+00=3F77743E",
    ),
    "catapult_goes_to_nobody_far_away": Run(
        1, (), 1, 0x00000000,
        "b30+0A=0B04 b30+16=00 b30+1A=EE battle_work+CA=1E001E00 battle_work+EE=FFFFFFFF "
        "battle_work+1DA=01F0 battle_work+1DD=7FC01FFF01FBF01E0F01E0F01E0F01F1F01FFF "
        "battle_work+1F1=FFE002A8 seed+00=951BB5A5",
    ),
    "way_into_the_city_of_the_battle": Run(
        1, (), (0, 2585716873, 0, 130), 0x00000000,
        "battle_work+06=0000",
    ),
    "way_into_the_mode_of_the_turn": Run(
        1, (), (0, 2604823157), 0x00000000,
        "battle_work+03=00",
    ),
    "way_into_the_first_ring": Run(
        1, (), (0, 2931731988), 0x00000000,
        "city_work+00=00",
    ),
    "way_into_the_first_list_of_captives": Run(
        1, (), (0, 2790064498), 0x00000000,
        "city_work+1E=0000",
    ),
    "way_into_the_mode_of_a_turn_that_is_not_0": Run(
        1, (), (0, 3679160832), 0x00000000,
        "battle_work+02=00",
    ),
    "way_into_the_first_cell": Run(
        1, (), (0, 2674688889), 0x00000000,
        "battle_work+16=0000",
    ),
    "new_chief_is_nobody": Run(
        1, (), None, 0x00000000,
        "a399+0A=25 b187+1A=01",
    ),
    "place_unit_that_comes_out": Run(
        1, ((0x080478D0, 196),), None, 0x00000000,
        "b187+0A=1009 b187+1A=A9 battle_work+19E=BB00",
    ),
    "sortie_of_nobody": Run(
        1, (), None, 0x00000000,
        "a398+10=FFFF a399+02=204E city22+16=00",
    ),
    "garrison_of_nobody_marks_the_owner": Run(
        1, (), None, 0x00000000,
        "a399+0A=21 force1+0C=C8",
    ),
    "wound_of_nobody": Run(
        1, (), None, 0x00000000,
        "b1+08=03",
    ),
    "force_of_the_last_officer": Run(
        1, (), 7, 0x00000000,
        "",
    ),
    "ruler_taken_and_his_commander_too": Run(
        1, (), None, 0x9F93FAE2,
        "a179+00=B600 a179+09=18 a179+11=41 a182+09=18 a182+11=40 b16+0A=FFFFFFFFFFFF b16+12=0000000000 "
        "b16+1A=80 b179+09=00 b179+10=B3 b179+14=000000 b179+18=00 b179+1A=8000 b182+0A=FFFF "
        "b182+12=0000000000 b182+18=00 b182+1A=8000 b187+0A=FFFF b187+12=0000000000 b187+1A=80 "
        "city24+02=B300 city24+12=4C04 city24+16=15 city24+18=07 city24+1F=5A64 city24+26=18 city27+00=18 "
        "force7+0C=79 city_work+06=FFFF city_work+1E=BB00 city_work+2C=0000 battle_work+05=0002 "
        "battle_work+08=02 battle_work+EA=FFFFFFFF battle_work+F0=FFFF global+33C=05 seed+00=39AEFB9C",
    ),
    "ruler_killed_and_his_commander_taken": Run(
        1, (), None, 0x9C7991F4,
        "a179+00=B600 a179+09=18 a179+11=41 a182+09=18 a182+11=40 a187+10=67 b16+0A=FFFFFFFFFFFF "
        "b16+12=0000000000 b16+1A=80 b179+09=00 b179+10=B3 b179+14=000000 b179+18=00 b179+1A=8000 "
        "b182+0A=FFFF b182+12=0000000000 b182+18=00 b182+1A=8000 b187+09=04FFFFFFFF b187+12=0000000000 "
        "b187+1A=80 city24+02=B300 city24+12=4C04 city24+16=15 city24+18=07 city24+1F=5764 city24+26=18 "
        "city27+00=18 force7+04=80 force7+0C=79 city_work+06=FFFF city_work+1E=1000 city_work+2C=0000 "
        "battle_work+05=0002 battle_work+08=02 battle_work+EA=FFFFFFFF battle_work+F0=FFFF global+33C=05 "
        "seed+00=39AEFB9C",
    ),
    "attack_nobody_with_followers": Run(
        1, (), None, 0x13A6E56F,
        "a7+00=FFFF a7+09=15 a38+00=FFFF a41+0E=FFFF3702 a42+00=00 a42+0A=8E08 a70+00=6F a70+09=18 "
        "a102+00=FFFF a111+09=18 a123+09=18 a153+00=FFFF a153+09=18 a186+00=46 a186+09=18 a398+0E=FFFF00FF "
        "a399+0A=8E08 b7+10=0700 b7+1A=80 b30+07=01 b30+12=BA b30+16=00 b30+1A=EA b38+0C=6600 b38+10=2600 "
        "b38+1A=8001 b70+10=4600 b70+1A=80 b102+0C=9A00 b102+10=6600 b102+1A=8001 b111+10=6F00 b111+1A=80 "
        "b123+10=7B00 b123+1A=80 b153+10=9900 b153+1A=80 b154+10=9A00 b154+1A=8001 b186+10=BA00 b186+1A=80 "
        "city7+00=15 city21+02=0700 city21+18=03 city22+00=18 city22+02=FFFF city24+02=BA00 city24+18=01 "
        "force1+0C=64 force3+0C=64 force12+1E=FFFFFFFF force12+24=3702 force12+2E=8E08 city_work+24=2600 "
        "city_work+2E=E8030000 battle_work+05=0002 battle_work+08=02 global+23A=05 global+28D=05 "
        "seed+00=48243CF7",
    ),
    "distance_beside_the_map": Run(
        1, (), 376, 0x00000000,
        "",
    ),
    "prisoners_moved_by_player": Run(
        1, ((0x080588AE, 0),), None, 0xA00D8AC5,
        "seed+00=A67EC641",
    ),
    "volunteer_goes": Run(
        2, ((0x080591E4, 1),), 38, 0x829D1299,
        "seed+00=49A1FFA7",
    ),
    "volunteer_refused": Run(
        2, ((0x080591E4, 0),), NONE, 0x829D1299,
        "seed+00=49A1FFA7",
    ),
    "volunteer_is_the_commander": Run(
        1, (), NONE, 0x00000000,
        "seed+00=A67EC641",
    ),
    "volunteer_is_chosen": Run(
        2, ((0x080591E4, 1),), 38, 0x38E01F1E,
        "seed+00=49A1FFA7",
    ),
    "player_surrenders": Run(
        1, ((0x0805927C, 0), (0x08059734, 1),), None, 0xFFFCE733,
        "a30+00=2500 a30+11=40 a37+11=40 a154+00=1E00 b30+0A=FFFFFFFF b30+12=00 b30+14=000000 b30+18=00 "
        "b30+1A=8000 b37+0A=FFFF b37+12=00 b37+14=000000 b37+18=00 b37+1A=8000 b187+16=00 b187+1A=A9 "
        "city22+16=3E city22+22=2A force1+0C=3E city_work+00=FFFF city_work+2A=0000 city_work+2E=0000 "
        "battle_work+05=0103 battle_work+C2=FFFFFFFF seed+00=7EBC54BF",
    ),
    "player_could_still_leave": Run(
        1, ((0x0805927C, 0), (0x08059734, 1),), None, 0xC9024431,
        "b187+16=00 b187+1A=A9 seed+00=DFD5F60F",
    ),
    "city_opened_by_player": Run(
        1, ((0x08059BA2, 0),), None, 0x204DAD91,
        "a30+00=2500 a30+09=15 a30+11=40 a37+00=2600 a37+09=15 a37+11=40 a38+09=15 a70+09=15 a102+09=15 "
        "a111+09=15 a123+09=15 a153+09=15 a154+09=15 a180+09=15 a186+00=1E a186+09=15 b30+0A=FFFFFFFF "
        "b30+12=0000000000 b30+18=00 b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 "
        "city21+02=BA00 city21+08=B400 city21+16=0E city21+1F=6464 city21+22=0E city22+02=FFFF "
        "city22+08=FFFF city22+12=00000000 city22+18=FF force1+02=FF force1+0C=0E city_work+00=FFFF "
        "city_work+2A=000030110000EC13 battle_work+C2=FFFFFFFF seed+00=A67EC641",
    ),
    "garrison_goes_inside_without_a_commander": Run(
        1, (), None, 0x00000000,
        "a1+00=1E a1+11=01 a30+00=2500 a30+11=40 a37+11=40 b30+0A=FFFFFFFF b30+12=0000000000 b30+18=00 "
        "b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+02=607D city22+16=0E "
        "city22+1F=6464 city22+22=36 force1+0C=0E city_work+00=FFFF battle_work+C2=FFFFFFFF",
    ),
    "gate_beside_the_map": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "spark_beside_the_map": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "ways_are_shown_already": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "gate_is_down_after_a_turn": Run(
        1, (), 1, 0x00000000,
        "battle_work+05=0104",
    ),
    "nobody_carries_the_food": Run(
        1, (), None, 0x00000000,
        "b154+1A=40",
    ),
    "nobody_carries_the_food_and_nobody_leads_him": Run(
        1, (), None, 0x00000000,
        "a399+0A=45",
    ),
    "late_units_without_a_cell": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "barred_from_traps": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "traps_for_another_ruler": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "brushwood_refused": Run(
        1, ((0x08048C10, 0),), None, 0x3C0BD14F,
        "seed+00=E7B07E96",
    ),
    "search_beside_the_pits": Run(
        2, (), None, 0x257D93C0,
        "city_work+3C=090509040E050304 seed+00=1A24093D",
    ),
    "garrison_of_nobody": Run(
        1, (), None, 0x00000000,
        "force1+0C=5A",
    ),
    "garrison_asked_for_again": Run(
        1, ((0x080B8874, NONE), (0x080B8874, 1), (0x080B8640, 1), (0x080B8874, 1), (0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 30), (0x080B8C98, 1), (0x080B8C98, 2), (0x080B8DE8, 1),), None, 0x00000000,
        "a186+00=FFFF a186+11=48 b186+0C=1E00 b186+10=BA00B80B b186+1A=2201 city22+02=26 city22+16=3C "
        "city22+22=0A force1+0C=3C city_work+00=BA",
    ),
    "regroup_asked_for_again": Run(
        1, ((0x08049CEE, 1), (0x080B8C98, NONE), (0x080B8C98, 1), (0x080B8C98, 0), (0x080B7326, 10), (0x080B8C98, 3), (0x080B7326, 4), (0x080B8C98, 2), (0x080B8DE8, 1),), None, 0x00000000,
        "b16+0A=FFFF b16+12=9001 b16+16=00 b16+18=00 b16+1A=00 b187+0A=FFFF b187+12=E803 b187+16=00 "
        "b187+18=00 b187+1A=20 city_work+1C=0E",
    ),
    "stone_among_the_wounded": Run(
        15, (), None, 0x00000000,
        "seed+00=9CC89EDA",
    ),
    "unit_of_somebody_else": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "nobody_beside_a_lake": Run(
        1, (), None, 0x00000000,
        "a398+0E=FFFF a399+0A=8E08 city_work+56=00",
    ),
    "nobody_far_from_a_lake": Run(
        1, (), None, 0x00000000,
        "a398+0E=FFFF a399+0A=8E08 battle_work+46=FB",
    ),
    "engine_stands_on_its_target": Run(
        1, (), 1, 0x00000000,
        "",
    ),
    "way_from_a_free_cell_beside_an_enemy": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "walk_against_a_cliff": Run(
        1, (), None, 0x00000000,
        "b179+0A=0504 b179+16=00 b179+1A=89 battle_work+C0=B300 battle_work+114=FFFF low+31=0F low+45=0F "
        "low+59=0F low+6D=0F seed+00=613E0D18",
    ),
    "walk_onto_an_enemy": Run(
        1, ((0x08030EA0, 0),), None, 0x00000000,
        "b187+16=00 b187+1A=A9 seed+00=19BDD869",
    ),
    "walk_and_blow_before_a_bridge": Run(
        1, ((0x08030EA0, 1),), None, 0x00000000,
        "b37+07=03 b37+0B=07 b37+12=19 b37+16=00 b37+1A=88 b187+12=A016 battle_work+142=2500 "
        "battle_work+16A=FFFF low+5A=0F low+6B=0F low+6E=0F low+7F=0F low+82=0F low+93=0F low+A7=0F "
        "seed+00=F20D0D3D",
    ),
    "unit_without_men_flees_from_the_fire": Run(
        1, (), True, 0xFC044B8C,
        "a37+11=40 a154+00=2500 b30+0C=26 b37+0A=FFFFFFFF b37+14=000000 b37+18=00 b37+1A=8000 "
        "battle_work+C4=FFFF seed+00=A67EC641",
    ),
    "nothing_to_draw": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "lot_acts_26": Run(
        1, ((0x08057076, 1),), 1, 0xDD59A7BE,
        "a30+00=2500 a30+11=40 a37+11=40 a154+00=1E00 b30+0A=FFFFFFFF b30+12=0000000000 b30+18=00 "
        "b30+1A=8000 b37+0A=FFFF b37+12=0000000000 b37+18=00 b37+1A=8000 city22+16=6D city22+1F=4234 "
        "city22+26=9A city22+28=05 force1+0C=6D city_work+00=FFFF battle_work+05=0101 battle_work+28=FFFF "
        "battle_work+1B2=FFFF battle_work+1D6=34 seed+00=E7B07E96",
    ),
    "lot_acts_33": Run(
        1, (), 0, 0x68CF09B2,
        "b182+0B=08 b182+16=00 b182+1A=8B battle_work+15C=B600 battle_work+184=FFFF seed+00=451A9987",
    ),
    "lot_acts_71": Run(
        1, (), 0, 0x2DB9677B,
        "b30+07=37 b30+16=00 b30+1A=AC b187+12=3D battle_work+1D6=37 battle_work+1DA=FFC00FFE "
        "battle_work+1DF=FFE00FF980FF7807FF803FF001FF battle_work+1EE=7FE003F8 battle_work+1F3=0A "
        "seed+00=90751A9F",
    ),
    "lot_acts_163": Run(
        1, (), 0, 0x72B7316A,
        "a30+08=5D1707 a30+10=64 b16+0C=1E00 b30+01=FF b30+09=0005 b30+0C=FFFFFFFF b30+12=3105 b30+16=00 "
        "b30+1A=8804 b37+09=0006042600 b37+10=25 b37+12=7703346001 b37+18=02 b37+1A=28 b179+07=6B b187+07=2F "
        "b187+16=00 b187+1A=A9 force7+0C=14 city_work+00=25 battle_work+C0=1E0025 seed+00=3D9B6BC4",
    ),
    "lot_acts_228": Run(
        1, (), 0, 0x3EAF521D,
        "b38+16=00 seed+00=84ABE1AB",
    ),
    "lot_acts_276": Run(
        1, (), 0, 0x68CF09B2,
        "b16+07=74 b179+07=61 b182+07=4C b182+16=00 b182+1A=8E city_work+11=07 seed+00=39AEFB9C",
    ),
    "lot_acts_329": Run(
        1, (), 0, 0x790834CD,
        "b16+08=87 b16+17=0E b30+07=EB b30+15=430032 b30+1A=E8 b187+08=87 b187+12=0002 b187+15=2B b187+17=01 "
        "battle_work+1D6=34 seed+00=8374FB95",
    ),
    "lot_acts_399": Run(
        1, (), 0, 0x2DB9677B,
        "b30+16=00 battle_work+1DA=07FFC1FFFC3FFFC3E3FC3C1EC3C1E03C1E03F7E03FFE battle_work+1F1=FF8002A0 "
        "low+33=0F low+47=0F low+5B=0F low+6F=0F seed+00=451A9987",
    ),
    "lot_acts_411": Run(
        1, (), 1, 0x2DB9677B,
        "a38+00=66 a70+00=FFFF a70+11=48 a102+00=99 a111+00=FFFF a111+11=48 a123+00=FFFF a123+11=48 "
        "b30+16=00 b37+0C=6F00 b70+08=8004 b70+10=6F00 b70+17=64 b70+1B=01 b111+08=80 b111+0A=0903 "
        "b111+0E=7B006F0070173848 b111+17=64 b111+1A=9801 b123+08=8004 b123+0E=46006F00 b123+17=64 "
        "b123+1B=01 city22+16=00 city22+1F=0000 force1+0C=00 battle_work+05=0104 battle_work+A0=6F00 "
        "battle_work+1D6=34 seed+00=8EEE8E85",
    ),
    "lot_acts_632": Run(
        1, (), 1, 0xC3212BBE,
        "b70+07=06 b70+0B=06 b70+12=62 b70+15=5D00 b70+1A=88 b187+0A=FFFF b187+12=00 b187+14=000000 "
        "b187+1A=80 city_work+06=FFFF city_work+22=BB00 battle_work+05=0000 battle_work+08=02 "
        "battle_work+112=FFFF4600 battle_work+13C=FFFF seed+00=C062BEEF",
    ),
    "lot_acts_702": Run(
        1, (), 0, 0x544DA11F,
        "b30+07=75 b30+0C=FFFF b30+12=AB40 b30+15=4100 b30+1A=EC b37+07=79 b70+07=55 b70+0A=FFFF b70+12=00 "
        "b70+14=000000 b70+1A=80 b187+12=D912 b187+15=63 city_work+24=4600 battle_work+112=FFFF "
        "seed+00=4ED99CB2",
    ),
    "lot_acts_1677": Run(
        1, (), 0, 0x7B184946,
        "b179+0A=0C b179+16=00 b179+1A=C8 battle_work+CE=B300FFFF battle_work+1D6=34 seed+00=CB5E1F75",
    ),
    "lot_acts_1808": Run(
        1, (), 0, 0x3EAF521D,
        "b38+16=00 seed+00=3D9B6BC4",
    ),
    "lot_acts_2280": Run(
        1, (), 0, 0xF670DCD4,
        "b37+16=00 battle_work+1D6=34 seed+00=F1B671C3",
    ),
    "lot_acts_2874": Run(
        1, (), 0, 0x88BAB483,
        "b16+16=00 battle_work+1D6=33 seed+00=73847293",
    ),
    "lot_acts_3092": Run(
        1, (), 1, 0x2DB9677B,
        "b30+16=00 battle_work+05=0104 battle_work+1D6=33 "
        "battle_work+1DA=1FCF07FFC0FFF80E8B80E0780F0780E0780FDF80FFF803FE battle_work+1F3=0A80 "
        "seed+00=3D9B6BC4",
    ),
    "lot_acts_3414": Run(
        1, (), 0, 0x88BAB483,
        "b16+16=00 battle_work+1D6=36 seed+00=BFAF543B",
    ),
    "lot_acts_3537": Run(
        1, (), 0, 0x88BAB483,
        "b16+07=F4 b16+12=CC47 b16+16=00 b16+1A=CE b30+12=962E battle_work+1DA=01 battle_work+1DD=7C "
        "battle_work+1DF=1FF007FFC07EFC0783C0783C0783C07C7C07FFC02AA8 seed+00=13F0326E",
    ),
    "lot_acts_3719": Run(
        1, (), 0, 0xF670DCD4,
        "b37+16=00 battle_work+1D6=34 seed+00=A67EC641",
    ),
    "lot_acts_4598": Run(
        1, (), 1, 0x53E41ACC,
        "a16+00=B600 a16+11=40 a179+11=40 a182+00=B300 a182+11=40 a187+00=1000 a187+11=41 b16+0A=FFFFFFFF "
        "b16+12=0000000000 b16+1A=8000 b179+0A=FFFF b179+12=00 b179+14=000000 b179+18=00 b179+1A=8000 "
        "b182+0A=FFFF b182+12=0000000000 b182+18=00 b182+1A=8000 b187+0A=FFFFFFFF b187+12=0000000000 "
        "b187+18=00 b187+1A=8000 city23+02=BB00 city23+0E=1000 city23+12=781EF82A7E city23+18=07 "
        "city23+1F=392E city23+22=35 city23+26=89 city23+2B=01 city27+00=17 force7+0C=E2 "
        "city_work+06=FFFFFFFF city_work+2C=0000 city_work+30=0000 battle_work+05=0002 battle_work+5E=FFFF "
        "battle_work+11A=FFFFFFFF battle_work+18E=FFFF battle_work+1B6=FFFF battle_work+1D6=33 "
        "seed+00=891E764B",
    ),
    "lot_acts_6367": Run(
        1, (), 0, 0xF670DCD4,
        "b37+16=00 battle_work+1D6=37 battle_work+1DF=1018031E "
        "battle_work+1E4=3FF00FFFC0FFFE0FE3E0BC1E03C1E0280A seed+00=73847293",
    ),
    "lot_acts_8162": Run(
        1, (), 0, 0x3EAF521D,
        "b38+16=00 battle_work+1D6=34 seed+00=EAAD371B",
    ),
    "lot_acts_8939": Run(
        1, ((0x080323FC, 0),), 0, 0xBEA5C75E,
        "b102+16=00 battle_work+1D6=34 seed+00=EAAD371B",
    ),
    "lot_acts_as_an_engine_23": Run(
        1, (), 0, 0x0872567C,
        "b182+07=E8 b182+16=00 b182+1A=8D battle_work+1D6=33 seed+00=3D9B6BC4",
    ),
    "lot_acts_in_the_wind_545": Run(
        1, (), 0, 0x898E4447,
        "b16+07=8D b16+15=0E00 b16+1A=8D b30+12=C02A b30+15=0B city_work+58=01 battle_work+1D6=34 "
        "seed+00=3A42AA4D",
    ),
    "lot_ways_0": Run(
        1, (), 27412, 0x00000000,
        "",
    ),
    "lot_ways_4": Run(
        1, (), 32974, 0x00000000,
        "",
    ),
    "lot_commands_on_0": Run(
        1, (), 57, 0x00000000,
        "",
    ),
    "lot_commands_on_2": Run(
        1, (), 205, 0x00000000,
        "",
    ),
    "lot_fires_by_rule_17": Run(
        1, (), True, 0x6E8F7C20,
        "b70+12=D812 b70+15=5D b179+07=CF b179+16=00 b179+1A=C8 city_work+4C=E1 city_work+4E=08 "
        "seed+00=8374FB95",
    ),
    "lot_fires_by_rule_29": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "lot_acts_dull_15": Run(
        1, (), 0, 0x88BAB483,
        "b16+16=00 battle_work+1D6=37 seed+00=3D9B6BC4",
    ),
    "lot_acts_dull_100062": Run(
        11, ((0x08058582, NONE),), 0, 0x2DB9677B,
        "b30+16=00 battle_work+1D6=33 battle_work+1ED=07 battle_work+1EF=01F0 battle_work+1F2=1F "
        "battle_work+1F5=A0 seed+00=516F45AB",
    ),
    "lot_acts_alone_59": Run(
        1, (), 1, 0xBEA5C75E,
        "b102+16=00 battle_work+05=0001 battle_work+1D6=33 battle_work+1DB=0FF0 battle_work+1DE=FE "
        "battle_work+1E0=1F800278 battle_work+1E5=0780 battle_work+1E8=7C battle_work+1EA=07F0 "
        "battle_work+1ED=3F battle_work+1F0=F0 battle_work+1F2=03 seed+00=A67EC641",
    ),
    "lot_acts_alone_146": Run(
        1, (), 1, 0xF670DCD4,
        "b37+16=00 battle_work+05=0001 battle_work+1D6=33 seed+00=A67EC641",
    ),
    "lot_acts_on_a_pass_4": Run(
        1, (), 0, 0x88BAB483,
        "b16+0B=01 b16+16=00 b16+1A=C8 battle_work+52=1000 battle_work+F2=FFFF battle_work+1D6=34 "
        "seed+00=E7B07E96",
    ),
    "lot_acts_on_a_pass_339": Run(
        1, (), 0, 0xBEA5C75E,
        "b102+16=00 battle_work+1D6=35 seed+00=BFAF543B",
    ),
    "lot_acts_on_a_pass_403": Run(
        1, (), 0, 0x7B184946,
        "b179+16=00 battle_work+1DA=01F0 battle_work+1DD=3F8003F8 battle_work+1E2=3F8003F8 "
        "battle_work+1E7=0E seed+00=94E48127",
    ),
    "lot_acts_on_bridges_614": Run(
        1, ((0x08058582, 0),), 1, 0x97B9880D,
        "a102+09=15 a111+09=15 a123+00=FFFF a123+09=15 a153+00=FFFF a186+09=15 b30+16=00 b102+10=6600 "
        "b102+1A=80 b111+10=6F00 b111+1A=80 b123+10=7B00 b123+1A=80 b153+0C=9A00 b153+10=9900 b153+1A=8001 "
        "b154+10=9A00 b154+1A=8001 b186+10=BA00 b186+1A=80 city21+02=BA00 city21+18=01 city22+00=15 "
        "city22+02=FFFF force1+0C=64 city_work+24=9900 battle_work+05=0104 low+1E=0C low+34=0C low+48=0C "
        "low+4A=0C low+5C=0C low+5E=0C low+60=0C low+70=0C low+72=0C low+74=0C low+86=0C low+88=0C low+9C=0C "
        "global+237=05 seed+00=8A227C23",
    ),
    "lot_unit_1": Run(
        1, ((0x0804BE5C, 171),), 1, 0x00000000,
        "b179+0A=0B08 b179+16=00 b179+1A=89 battle_work+05=0104 battle_work+114=FFFF battle_work+16C=B300 "
        "low+31=0F low+45=0F low+59=0F low+6D=0F seed+00=0D6ADB2C",
    ),
    "lot_unit_94": Run(
        1, ((0x0804BE5C, 106),), 0, 0x00000000,
        "b16+0A=0605 b16+16=00 b16+1A=CC battle_work+4C=FFFF battle_work+EA=1000",
    ),
    "lot_unit_449": Run(
        1, ((0x0804BE5C, 105), (0x0802C908, 1), (0x0802B0E6, 0), (0x0802B204, 1), (0x0802B232, 0), (0x08057D02, 2),), 1, 0xEC27D1ED,
        "b16+09=00 b16+10=10 b16+14=000000 b16+18=01 b16+1A=80 b30+07=BF b30+15=100058 b30+1A=A9 b187+07=0C "
        "b187+0A=FFFF1000FFFF b187+12=00 b187+14=00000001 b187+1A=80 city_work+06=FFFF city_work+1E=BB00 "
        "battle_work+05=0000 battle_work+08=02 battle_work+E8=FFFF seed+00=C02EAFC7",
    ),
    "lot_unit_936": Run(
        1, ((0x0804BE5C, 124), (0x0802C908, 0), (0x0802B0E6, 0),), 0, 0x69001E7D,
        "b37+07=83 b37+15=31 b37+17=01 b179+07=A6 b179+15=5E0001 b179+1A=8E low+1A=0F low+2E=0F low+42=0F "
        "low+46=0F low+56=0F low+5A=0F low+6E=0F low+82=0F seed+00=35C3E2B3",
    ),
    "lot_unit_alone_0": Run(
        1, ((0x0804BE5C, 180),), 1, 0x00000000,
        "battle_work+05=0001",
    ),
    "lot_menu_40": Run(
        1, ((0x08032F54, 2), (0x0804B35A, 126), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 126), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 148), (0x0804B35A, 149), (0x0804B35A, 126), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 150), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 107), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 105), (0x080BD67A, NONE), (0x0804B1D0, 148), (0x0804B35A, 107), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 105), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 126), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 148), (0x0804B35A, 105), (0x080BD67A, NONE), (0x0804B1D0, 107), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 105), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 126), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 105), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 107), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, 107), (0x080BD67A, NONE), (0x0804B1D0, 107), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, 0), (0x080BD67A, NONE), (0x0804B1D0, NONE),), None, 0x1772B0F0,
        "seed+00=5FDD7C7E",
    ),
    "lot_menu_55": Run(
        1, ((0x08032F54, 5), (0x0804B586, 118), (0x0804B50A, 1), (0x0804B586, 118), (0x0804B474, 1), (0x0804B586, 118), (0x0804B50A, 1), (0x0804B586, 85), (0x0804B4BC, 1),), None, 0x00000000,
        "b30+1A=3E b37+1A=1C b70+1A=1E b102+1A=1C",
    ),
    "lot_menu_182": Run(
        1, ((0x08032F54, 4), (0x0804B586, 32), (0x0804B50A, 1), (0x0804B586, 89), (0x0804B50A, 0), (0x0804B586, 107), (0x0804B50A, 1), (0x0804B586, 89), (0x0804B50A, 1), (0x0804B586, 89), (0x0804B474, 1), (0x0804B586, 146), (0x0804B4BC, 0), (0x0804B586, 128), (0x0804B474, 0), (0x0804B586, 107), (0x0804B474, 0), (0x0804B586, 107), (0x0804B474, 0), (0x0804B586, 107), (0x0804B474, 1), (0x0804B586, 146), (0x0804B4BC, 1),), None, 0x00000000,
        "b16+1A=19 b179+1A=5E b182+1A=19 b187+1A=39",
    ),
    "lot_menu_183": Run(
        1, ((0x08032F54, 8), (0x080B8874, NONE), (0x080B8902, 1),), None, 0x00000000,
        "",
    ),
    "lot_menu_604": Run(
        1, ((0x08032F54, 7),), None, 0x4D25D726,
        "seed+00=A67EC641",
    ),
    "lot_enemy_1": Run(
        1, (), None, 0x00000000,
        "",
    ),
    "lot_trick_518": Run(
        1, ((0x08056EE8, 4), (0x08056358, 1),), 0, 0x13F7BE69,
        "b16+07=79 b30+08=87 b30+12=3701 b30+15=01 b30+17=3E b38+08=87 b38+17=2F b70+08=87 b70+17=42 "
        "b179+07=99 b179+17=32 b187+07=A8 b187+15=3F00 b187+1A=A8 seed+00=6641EE48",
    ),
    "lot_trick_852": Run(
        1, ((0x08056EE8, 3), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, 128), (0x08055C4A, NONE),), 0, 0x78E67EEF,
        "seed+00=16D0FF62",
    ),
    "lot_trick_on_bridges_64": Run(
        1, ((0x08056EE8, 0), (0x08054A70, 51),), 0, 0x00000000,
        "b38+07=F8 b38+16=0031 b38+1A=98 seed+00=E27856E9",
    ),
    "lot_friendly_0": Run(
        1, (), None, 0x00000000,
        "b37+07=D6 b37+16=00 b37+1A=8E seed+00=E27856E9",
    ),
    "lot_friendly_3": Run(
        1, (), None, 0x26C68D98,
        "b16+07=32 b30+0A=FFFFFFFF b30+12=0000000000 b30+1A=80 b38+12=05 b38+15=0B b38+1A=29 b187+07=98 "
        "b187+15=5000 b187+1A=A8 city_work+00=26 city_work+24=1E00 battle_work+19E=FFFF seed+00=DE513CB5",
    ),
    "lot_fires_15": Run(
        1, (), None, 0x6E8F7C20,
        "b16+12=8500 b16+15=43 b179+07=22 b179+16=00 b179+1A=CB city_work+13=00 city_work+32=FFFF "
        "city_work+53=1C city_work+55=01C0 city_work+58=08 seed+00=3D9B6BC4",
    ),
    "lot_together_0": Run(
        1, (), None, 0x00000000,
        "seed+00=ADCDDEE3",
    ),
    "lot_duel_62": Run(
        1, ((0x0802B0E6, 0), (0x0802B204, 1), (0x0802B232, 1),), None, 0x4C53DC69,
        "a179+10=07 b16+0E=FFFF b16+15=3E b30+07=1D b30+15=0B0001 b30+1A=E9 b179+07=C3 b179+10=B3 "
        "b179+14=0000 b179+17=01 b179+1A=80 b182+15=1C b187+15=22 seed+00=933814A2",
    ),
    "lot_duel_438": Run(
        1, ((0x0802B0E6, 0), (0x0805DCBA, 0),), None, 0x697A1D67,
        "b16+15=39 b30+07=DB b30+0A=FFFFFFFF b30+12=00 b30+14=00000001 b30+1A=80 b37+15=3B b37+1A=2B "
        "b38+12=73 b38+15=03 b179+07=55 b179+17=04 b187+15=2B city_work+00=25 city_work+24=1E00 "
        "battle_work+E8=FFFF seed+00=64EF8B36",
    ),
    "lot_taken_3": Run(
        1, (), None, 0x311A19CD,
        "b16+09=00 b16+10=10 b16+14=000000 b16+18=01 b16+1A=80 b30+15=12 b38+15=1F b187+0A=FFFF1000FFFF "
        "b187+12=0000000000 b187+1A=80 city_work+06=FFFF city_work+1E=BB00 battle_work+05=0002 "
        "battle_work+08=02 battle_work+174=FFFF seed+00=94E48127",
    ),
    "lot_fight_299": Run(
        1, (), 30, 0x837D653B,
        "b30+07=05 b187+07=05 b187+17=01 seed+00=EBC520C9",
    ),
    "lot_fight_30221": Run(
        4, (), 30, 0x18AC0CA6,
        "b30+07=05 b30+17=4B b187+07=05 b187+17=01 seed+00=0AF8E3F1",
    ),
    "lot_fights_133": Run(
        1, (), 3, 0x00000000,
        "",
    ),
    "lot_taunts_50": Run(
        1, ((0x08032ABE, 85),), 0, 0x6DDF697B,
        "b30+01=FF b30+08=80 b187+07=3D b187+16=00 b187+1A=AE seed+00=3D9B6BC4",
    ),
    "lot_wins_47": Run(
        1, ((0x08032262, 85), (0x08032262, 85), (0x08032262, 85), (0x08032262, 187), (0x08031DFA, 0),), 0, 0xA70CA17C,
        "b16+01=FF b16+09=00 b30+07=C4 b30+16=00 b30+1A=AA seed+00=3D9B6BC4",
    ),
    "lot_wins_81": Run(
        1, ((0x08032262, 81), (0x08031DFA, 0),), 0, 0xA50B35A5,
        "b30+07=04 b30+16=00 b30+1A=E9 seed+00=E7B07E96",
    ),
    "lot_leaves_25": Run(
        1, ((0x080582FC, NONE),), 0, 0x00000000,
        "",
    ),
    "lot_leaves_empty_6": Run(
        1, ((0x080582FC, 1),), 0, 0x961B4CA3,
        "seed+00=A67EC641",
    ),
    "lot_talks_late_8": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 2476), (0x08059ED0, 604), (0x0805927C, 1),), 0, 0x6357214A,
        "b38+16=00 b38+1A=89 seed+00=7EBC54BF",
    ),
    "lot_talks_late_47": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 2388), (0x08059ED0, 979), (0x0805927C, 0),), 0, 0x6357214A,
        "b30+16=00 b30+1A=AA seed+00=7EBC54BF",
    ),
    "lot_talks_late_109": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 2169), (0x08059ED0, 3322), (0x0805927C, 0), (0x0805A310, 1), (0x0805A1FE, 1),), 0, 0x0CC6519D,
        "a16+00=B300 a16+11=40 a179+11=40 a182+00=1000 a182+11=00 a187+00=B600 a187+11=41 b16+0A=FFFFFFFF "
        "b16+12=0000000000 b16+1A=8000 b30+16=00 b30+1A=A9 b37+0C=2600 b38+1A=88 b179+0A=FFFF "
        "b179+12=0000000000 b179+18=00 b179+1A=8000 b187+0A=FFFFFFFF b187+12=00 b187+14=000000 b187+1A=8000 "
        "city22+12=CF040A03 city23+02=BB city23+0E=1000 city23+12=F126F2370E city23+1F=4235 city23+22=39 "
        "city23+26=6A force7+0C=0E city_work+06=FFFF city_work+24=FFFF city_work+2A=CF0400000A030000 "
        "battle_work+05=0006 battle_work+6A=FFFF battle_work+72=FFFF battle_work+1A2=FFFF seed+00=7EBC54BF",
    ),
    "lot_talks_late_386": Run(
        1, ((0x0805A5B4, 0), (0x08059E7E, 1990), (0x08059ED0, 1435), (0x0805927C, NONE),), 0, 0x00000000,
        "seed+00=A67EC641",
    ),
    "lot_gives_up_11": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "lot_opens_27": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "lot_takes_19": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "lot_round_led_163": Run(
        1, (), None, 0x2D036687,
        "b16+12=FD0B b16+15=16 b16+17=58 b30+17=44 b37+17=55 b38+17=27 b38+1A=09 b179+17=56 b187+17=10 "
        "city_work+48=00000004180563 city_work+50=D8200C city_work+54=08 city_work+56=0180 city_work+59=38 "
        "city_work+5B=02 battle_work+04=01 seed+00=B51E8E14",
    ),
    "lot_lies_51": Run(
        1, (), None, 0xFD85764D,
        "a179+11=00 a187+00=B300 a187+11=41 b30+07=F6 b30+16=00 b30+1A=A8 b187+0A=FFFF b187+12=0000000000 "
        "b187+18=00 b187+1A=8000 city23+02=BB city23+12=781EF82A82 city23+1F=2224 city23+28=0A force7+0C=82 "
        "city_work+06=FFFF city_work+2C=0000 city_work+30=0000 battle_work+90=FFFF seed+00=39AEFB9C",
    ),
    "lot_last_stand_368": Run(
        1, (), True, 0x00000000,
        "",
    ),
    "lot_shoots_0": Run(
        1, (), False, 0x00000000,
        "",
    ),
    "lot_reaches_0": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "lot_reaches_on_a_pass_0": Run(
        1, (), 1, 0x00000000,
        "",
    ),
    "lot_reaches_on_a_pass_4": Run(
        1, (), 1, 0x00000000,
        "",
    ),
    "lot_reaches_on_a_pass_14": Run(
        1, (), 0, 0x00000000,
        "",
    ),
    "lot_lesson_80000": Run(
        9, (), None, 0x720D08BA,
        "a30+0D=B0 b30+07=00 seed+00=0768B7DD",
    ),
    "thunder_strikes_who_waits": Run(
        1, (), None, 0xADA08EBA,
        "b30+07=0A b30+16=0032 b30+1A=EA b187+08=87 b187+12=4600 b187+15=5A b187+17=42 seed+00=3D9B6BC4",
    ),
    "thunder_strikes_a_comrade": Run(
        1, (), None, 0x3F7C6833,
        "b30+07=05 b30+15=5F0032 b30+1A=EA b37+08=87 b37+12=4600 b37+15=5A b37+17=42 seed+00=3D9B6BC4",
    ),
    "thunder_strikes_nobody": Run(
        1, (), None, 0x6424535A,
        "b30+07=0A b30+16=0032 b30+1A=EA city_work+30=F401 seed+00=32DF4BF9",
    ),
}


# The bytes of the whole work memory that the ROM changed in the same runs, ``console_memory.change_sum`` without the random word.
ROM_RESTS: dict[str, int] = {
    "heirs_without_a_year": 0x00000000,
    "walk_and_blow_before_a_bridge": 0x0C8257FB,
    "put_out_fire": 0xF87C0B63,
    "duel_loser_taken": 0xD7CD57A7,
    "duel_challenger_loses": 0x8DCA259A,
    "duel_refused": 0xD9FC25E4,
    "duel_nobody_dares": 0x00000000,
    "duel_won_at_once": 0xFD7BC3AF,
    "duel_with_long_rests": 0xD08F3A04,
    "duel_with_a_great_blow": 0x4DD50D7E,
    "duel_of_equals": 0x396BAED8,
    "duel_of_equals_lost": 0x004FB159,
    "duel_without_a_winner": 0xA166C01E,
    "duel_of_the_tournament": 0x87AE9B75,
    "duel_of_the_tournament_until_decided": 0x8DB409B2,
    "gate_attack": 0xC31F0444,
    "gate_opened": 0x199A822E,
    "gate_opened_one_waits": 0x69FA293A,
    "gate_mended": 0xA454DAE9,
    "gate_not_mended": 0xF08B4166,
    "enemy_menu_attack": 0x18530B50,
    "enemy_menu_left": 0x00000000,
    "duel_of_a_weary_unit": 0x6634AEB5,
    "lost_duel_of_a_weary_unit": 0xC866D8D5,
    "weary_unit_does_not_challenge": 0x00000000,
    "win_over": 0x00000000,
    "taunt": 0x6A34F722,
    "stratagem_confuse": 0x865700F6,
    "confuse": 0x9D015157,
    "confuse_seen_through": 0x865700F6,
    "strife_between_two_units": 0x50984B4E,
    "strife_seen_through": 0x865700F6,
    "chain_two_units": 0xDCBC1E1B,
    "chain_seen_through": 0x865700F6,
    "false_report_sends_a_helper_home": 0xF0D99E3E,
    "false_report_sends_all_helpers_home": 0xF2659056,
    "false_report_seen_through": 0x865700F6,
    "weather_changed": 0xAB6D12C2,
    "weather_stays": 0xE8446AD3,
    "wind_changed": 0x617AF0F0,
    "wind_calmed": 0xD99489EC,
    "wind_stays": 0xE8446AD3,
    "give_troops": 0xABF425F4,
    "give_troops_below_a_hundred": 0xDA6622CC,
    "share_troops_by_kind": 0x63608138,
    "share_troops_by_kind_then_to_foot": 0x2BBB52A8,
    "share_troops_of_a_ram": 0x4F84A5BF,
    "heir_by_leadership": 0x00000000,
    "heir_named_by_player": 0x00000000,
    "new_chief": 0xCE95FC8B,
    "new_chief_named_by_player": 0x6D1E680B,
    "heir_who_was_registered": 0x00000000,
    "heir_before_an_equal": 0x00000000,
    "heavy_rain_on_a_fire": 0x00000000,
    "heavy_rain_on_a_fire_at_a_castle": 0x00000000,
    "trick_against_a_clever_enemy": 0x00000000,
    "trick_against_the_cleverest": 0x00000000,
    "foot_waits_at_a_bridge": 0x00000000,
    "kind_1_waits_at_a_bridge": 0x00000000,
    "mean_morale_of_a_ring": 0x00000000,
    "mean_training_of_a_ring": 0x00000000,
    "no_city_to_retreat_to": 0x00000000,
    "taunt_a_clever_enemy": 0x00000000,
    "taunt_a_unit_of_three": 0x00000000,
    "lead_unit": 0xCB8817A9,
    "lose_food": 0x00000000,
    "into_hands": 0x182A3113,
    "members_taken": 0xDF6FA401,
    "ruler_taken": 0x17B1B837,
    "officer_taken_with_unit": 0x40CE591E,
    "taken_heir_goes_on": 0x5368834D,
    "officer_dies": 0x17D72949,
    "killed_officer": 0x5921AC14,
    "killed_ruler": 0x5DF3DDE6,
    "spend": 0xD9FC25E4,
    "spend_who_never_stood_in_a_battle": 0x90D6B8F0,
    "occupy_two_cells": 0x21D9A7F1,
    "off_the_map": 0x3BAA917A,
    "map_sweep": 0xE00B826D,
    "draw_cell_on_a_lake": 0xA4A16858,
    "order_to_leave_chief": 0x6905E5D3,
    "order_to_leave_unit": 0xE49EA722,
    "three_helpers_leave": 0x7C1A0118,
    "four_helpers_stay": 0x00000000,
    "fifth_helper_leaves": 0x232B234F,
    "city_given_up": 0xC90C407D,
    "flight_from_two_cells": 0xE56C9037,
    "flight_from_three_cells": 0xEFBDED48,
    "flight_from_afar": 0x3430CD88,
    "flight_after_the_fight": 0x20A3C3F6,
    "side_leaves": 0x6905E5D3,
    "no_result_line": 0x0D23117C,
    "back_to_the_castle": 0x0EB4055D,
    "back_to_the_castle_named_by_a_member": 0xC2BBAA10,
    "direction_between_two_units_beside_the_map": 0x00000000,
    "no_bridge_on_another_ground": 0x00000000,
    "into_the_city": 0x7C9CDB35,
    "retreat_agreed": 0xB7DEB69A,
    "retreat_refused": 0x00000000,
    "negotiate": 0x811618FF,
    "fights_on": 0x00000000,
    "fights_on_by_player": 0x00000000,
    "gives_the_city_up_by_player": 0x00000000,
    "fights_on_without_a_way_out": 0x00000000,
    "beaten_garrison_gives_the_city_up": 0x00000000,
    "beaten_garrison_fights_on": 0x00000000,
    "gate_broken_city_given_up": 0xAE0C58FA,
    "gate_broken_last_fight": 0xDDC47143,
    "last_fight_of_the_soldiers": 0x1D33D730,
    "last_fight_of_the_officers": 0x485EC566,
    "last_fight_of_two_players": 0x352F9774,
    "last_fight_between_computers": 0x853D4FEB,
    "garrison_fights_once_more": 0x00000000,
    "weak_garrison_fights_once_more": 0xD058EE7F,
    "dull_garrison_fights_once_more": 0xD058EE7F,
    "dull_garrison_gives_the_city_up": 0xD058EE7F,
    "player_fights_once_more": 0x00000000,
    "player_gives_the_city_up": 0x00000000,
    "soldiers_decide": 0x00000000,
    "five_fights_wanted": 0xA12687E6,
    "three_fights_wanted": 0xA12687E6,
    "fighters_of_a_clever_commander": 0x5BB275EF,
    "fighters_of_a_dull_commander": 0x915EBC23,
    "garrison_goes_inside": 0xE0A09A53,
    "loser_helpers_leave": 0x178C2274,
    "loser_helpers_of_the_city_leave": 0xB3EC4BB8,
    "helpers_stay_without_a_winner": 0x00000000,
    "result_line": 0x00000000,
    "result_line_ruler_beaten": 0x00000000,
    "result_line_of_the_computer": 0x00000000,
    "result_line_commander_beaten": 0x00000000,
    "result_line_commander_lost": 0x00000000,
    "result_line_retreat": 0x00000000,
    "result_line_gate": 0x00000000,
    "result_line_last_fight": 0x00000000,
    "result_line_last_fight_without_a_winner": 0x00000000,
    "draw_cell_while_the_map_is_hidden": 0x00000000,
    "mode_retreats": 0x6905E5D3,
    "into_the_city_refused": 0x00000000,
    "into_the_city_with_everybody": 0x9A3E9E83,
    "besieged_unit_goes_inside": 0x0EB4055D,
    "besieged_unit_goes_away": 0x46F4AAF6,
    "besieged_unit_stays": 0x00000000,
    "besieged_city_given_up": 0xA00842AA,
    "besieged_city_kept": 0x00000000,
    "residents_sent_away": 0x15A5D9BF,
    "residents_stay": 0xEF2A2658,
    "city_without_an_army_given_up": 0x8CEDB73D,
    "surrender_no_envoy": 0xDF8FA5E6,
    "surrender_refused": 0x3B3B52E1,
    "surrender_agreed": 0x471D9722,
    "city_opened_for_the_army": 0x6C465096,
    "city_offered_to_the_army": 0xD44F5E90,
    "peace_without_a_price": 0x6ADAC7E0,
    "peace_bought": 0x5A9E1264,
    "peace_refused": 0xE8BBDD44,
    "enter": 0x71748316,
    "enter_castle": 0x078ED55E,
    "enter_with_a_player": 0x7DD1F05E,
    "enter_on_an_old_grid": 0x71748316,
    "members_everyone": 0x00000000,
    "members_on_the_map": 0x00000000,
    "start_cells_army": 0x00000000,
    "start_cells_garrison": 0x00000000,
    "start_cells_in_the_castle": 0x00000000,
    "place_unit": 0x8D326431,
    "deploy_side": 0x00FD5CC3,
    "deploy_side_by_player": 0x6FCBB87E,
    "food_keeper": 0x9A24F302,
    "late_units": 0xB8C08C31,
    "traps_pits": 0x0578A3E2,
    "traps_brushwood": 0x9E1C248F,
    "pits": 0xDB36A5D0,
    "brushwood": 0x724FA6E2,
    "search": 0x6F873D2C,
    "dig_by_rule": 0x80A55E1E,
    "castle": 0x22D53E07,
    "castle_with_players": 0x0E052831,
    "garrison": 0x1B9B64F1,
    "regroup": 0x84ED6303,
    "engines": 0x8F6754F4,
    "garrison_by_player": 0x1E27E3B9,
    "garrison_of_an_empty_city": 0x96399B5B,
    "regroup_by_player": 0x804394E8,
    "prisoner_without_a_side": 0x765E436B,
    "sortie": 0x1D6420E3,
    "move_to_a_unit_without_a_cell": 0xAAFBAF5A,
    "side_with_an_officer_without_a_unit": 0x4DB37971,
    "side_with_men_whom_nobody_leads": 0x758E4C9C,
    "ring_that_runs_into_the_enemies": 0xDBC832CF,
    "stones_at_a_unit": 0xF4915DEB,
    "stones_at_a_unit_without_a_cell": 0x00000000,
    "stones_at_a_unit_on_a_bridge": 0xA1BB6ED2,
    "whole_side_ends_its_turn": 0x7036C659,
    "whole_side_taken_back": 0x53B6E3F4,
    "whole_side_not_taken_back": 0x1C04F70D,
    "whole_side_left_alone": 0x02FA24E6,
    "half_the_side_handed_over": 0xC69FB412,
    "whole_side_that_goes_on": 0x6CC77996,
    "side_turn": 0xF354539C,
    "choose_unit": 0xD03F2E1E,
    "choose_unit_after_a_no": 0xD03F2E1E,
    "choose_unit_ends_the_turn": 0x7036C659,
    "choose_unit_confused_first": 0x86A6BC9F,
    "confused_unit_not_chosen": 0xA91F783F,
    "trapped_unit_not_chosen": 0xA91F783F,
    "unit_in_the_fire_chosen": 0xD03F2E1E,
    "tired_unit_not_chosen": 0x00000000,
    "end_turn_beside_the_computer": 0x86013076,
    "end_turn_refused": 0x00000000,
    "end_turn": 0x00000000,
    "unit_orders_move": 0x6EB01A06,
    "unit_orders_left": 0xA099D06B,
    "unit_orders_other_unit": 0x348D2232,
    "unit_orders_gate": 0xB71CF021,
    "unit_orders_after_its_turn": 0x00000000,
    "unit_orders_of_the_computers_unit": 0x00000000,
    "unit_orders_second_cell_of_a_catapult": 0x36055D50,
    "unit_orders_end_a_battle_without_a_garrison": 0x62580AF5,
    "unit_orders_end_a_battle_with_a_beaten_ruler": 0xB4809822,
    "side_turn_without_a_ready_unit": 0x00000000,
    "side_turn_of_the_computers_units": 0x00000000,
    "occupied_cell_handed_over": 0x00000000,
    "occupied_cell_tired": 0x321AE29C,
    "occupied_cell_other_enemy": 0x00000000,
    "occupied_cell_enemy": 0x00000000,
    "occupied_cell_own": 0x321AE29C,
    "own_orders": 0x00000000,
    "own_orders_in_the_castle": 0x00000000,
    "own_menu_left": 0x00000000,
    "own_menu_delegates": 0x8B16CB7D,
    "information": 0xB1353EA9,
    "information_empty_cell": 0x00000000,
    "delegate": 0xC2E6FD94,
    "show_traps": 0x00000000,
    "move": 0x6EB01A06,
    "move_over_an_own_unit": 0x042EF341,
    "army_of_two_units": 0x5FD69A1D,
    "army_given_up": 0x99BB7A67,
    "launch": 0xCD8C8BF8,
    "launch_on_a_small_garrison": 0x5177C92A,
    "launch_relief": 0xE39468B3,
    "war_fought_and_settled": 0xE2CA300A,
    "war_with_a_joint_army": 0x8749C986,
    "war_with_stratagems": 0xF8F53D10,
    "war_of_many_rounds": 0x11BC83FF,
    "supplies_are_lost_without_a_map": 0x53DA0BDC,
    "road_out_of_a_city_at_war": 0x00000000,
    "road_to_a_city_at_war": 0x629D809E,
    "talk_in_a_city_at_war": 0x00000000,
    "nobody_asked_to_join": 0x832D1E0B,
    "free_officers_are_moles": 0xCE7B0CD9,
    "advice_to_spy": 0x2598DF79,
    "advice_of_a_known_city": 0x147F28EE,
    "advice_refused": 0x285B73F8,
    "war_command_marches": 0xCD10DC67,
    "war_command_out_of_a_full_store": 0xCD10DC67,
    "war_command_takes_catapults": 0x763B8F4B,
    "war_command_has_room_for_one": 0x4754E5CF,
    "war_command_has_no_room": 0x5335C10C,
    "war_command_left": 0x5335C10C,
    "attack_nobody": 0xB6E528A8,
    "attack_nobody_with_soldiers": 0x78DA4085,
    "attack_nobody_who_is_taken": 0x75A7CF30,
    "attack_nobody_and_be_taken": 0xBB22399E,
    "attack_nobody_and_lose_a_unit": 0xC738B3B2,
    "attack_nobody_with_a_head": 0x600265C0,
    "attack_nobody_with_a_crowd": 0x92565116,
    "attack_nobody_with_engines": 0x0E0C4826,
    "attack_nobody_on_a_lake": 0xDF3DBFD9,
    "attack_nobody_in_the_last_corner": 0xBC9F5ABB,
    "attack_nobody_under_the_map": 0x37B7E0BF,
    "attack_nobody_outside_the_map": 0xC27BDA66,
    "power_of_nobody_on_foot": 0x00000000,
    "power_of_nobody_on_horses": 0x00000000,
    "power_of_nobody_with_a_city": 0x00000000,
    "power_of_nobody_on_the_first_lake": 0x00000000,
    "power_of_nobody_on_the_last_lake": 0x00000000,
    "power_of_nobody_in_a_castle": 0x00000000,
    "power_of_nobody_with_crossbows": 0x00000000,
    "place_outside_in_rain": 0x00000000,
    "place_outside_in_snow": 0x00000000,
    "place_outside_in_rain_at_a_castle": 0x00000000,
    "place_outside_in_snow_at_a_castle": 0x00000000,
    "gate_cell_beside_the_map": 0x00000000,
    "gate_where_none_is": 0x00000000,
    "gate_at_the_last_cell": 0x00000000,
    "gate_that_is_the_acting_unit": 0x00000000,
    "gate_that_is_another_unit": 0x00000000,
    "gate_behind_the_maps": 0x00000000,
    "nobody_stands_higher": 0x00000000,
    "nobody_stands_lower": 0x00000000,
    "nobody_stands_far_below": 0x00000000,
    "draw_the_cell_of_who_is_gone": 0x0CE95C07,
    "draw_a_cell_behind_the_fires": 0xF5B6244D,
    "draw_a_cell_before_the_ground": 0x8D7FA754,
    "draw_a_cell_on_the_ground": 0x0F2F3085,
    "draw_a_cell_under_the_map": 0x7C6D75EA,
    "draw_a_cell_beside_the_map": 0xE709B75A,
    "draw_a_cell_outside_on_a_field": 0x00000000,
    "draw_a_cell_outside_at_a_castle": 0x00000000,
    "attack_nobody_and_take_a_force": 0x6AC2CC4E,
    "attack_nobody_in_front_of_a_unit": 0xFF0F2F7B,
    "attack_nobody_and_take_a_city": 0xEBE94072,
    "attack_nobody_and_take_the_work_of_a_city": 0x68548BF6,
    "attack_nobody_and_take_the_last_officer": 0x5A21F957,
    "way_outside_the_map": 0xA9321606,
    "way_into_the_word_of_its_mode": 0x574237D8,
    "way_into_the_word_of_the_side": 0xA25BFD50,
    "way_into_its_queue": 0xD1625033,
    "way_of_an_engine_outside_the_map": 0xBAA192F7,
    "way_of_an_engine_to_the_edge": 0xF751D31A,
    "way_of_an_engine_to_an_enemy_at_the_edge": 0x55F5F3AF,
    "way_of_an_engine_to_a_friend_at_the_edge": 0x2C0F6899,
    "way_of_an_engine_that_has_arrived": 0x06AC7CAC,
    "way_that_ends_beside_an_enemy": 0xAECA20FB,
    "way_that_begins_beside_an_enemy": 0x8F1CCAF1,
    "way_in_the_turn_of_the_other_side": 0x519B3158,
    "way_that_begins_beside_a_friend": 0x574237D8,
    "way_that_passes_a_friend_beside_an_enemy": 0xC00C1B38,
    "way_from_under_the_map": 0x574237D8,
    "way_of_horses_over_wild_ground": 0x4D7F5D23,
    "way_outside_a_castle": 0x3E2635B2,
    "way_into_the_word_of_its_mode_for_the_attackers": 0xCE3363CE,
    "attack_nobody_together": 0xBA4D15C3,
    "attack_nobody_together_outside_the_map": 0x7C3A2AD4,
    "attack_nobody_together_who_is_strong": 0x6793E70E,
    "attack_nobody_together_with_few_men": 0x4AC0454A,
    "attack_nobody_together_with_too_many": 0x8AD734C3,
    "attack_nobody_together_who_is_taken": 0x5C115173,
    "attack_nobody_together_and_be_taken": 0x5B7FAE82,
    "attack_nobody_together_and_lose_a_unit": 0x88B9F4A4,
    "attack_nobody_together_from_all_sides": 0x5AED04B3,
    "attack_nobody_together_from_all_sides_who_is_taken": 0xBCBECE97,
    "attack_nobody_together_with_a_helper_army": 0xB1070C69,
    "attack_nobody_together_beside_who_has_acted": 0xCB0EAE39,
    "attack_nobody_together_with_other_luck": 0x3A3EE1D4,
    "attack_nobody_with_other_luck": 0x1523D598,
    "attack_nobody_with_one_soldier": 0xFAA6EF13,
    "attack_nobody_and_be_taken_by_a_helper_army": 0x2A22C033,
    "two_attack_nobody_together": 0x9EBA53D3,
    "two_do_not_attack_nobody_together": 0xB889BC51,
    "catapult_goes_to_nobody_beside_the_map": 0x1B9E7DAE,
    "catapult_goes_to_nobody_far_away": 0x9CDDDB89,
    "way_into_the_city_of_the_battle": 0x1E9B35F0,
    "way_into_the_mode_of_the_turn": 0xFACBF53E,
    "way_into_the_first_ring": 0xE5A2AE56,
    "way_into_the_first_list_of_captives": 0x48BDCDA2,
    "way_into_the_mode_of_a_turn_that_is_not_0": 0x1B0B6833,
    "way_into_the_first_cell": 0x427DAE9F,
    "new_chief_is_nobody": 0x33E0FF85,
    "place_unit_that_comes_out": 0x608AE711,
    "sortie_of_nobody": 0x6B8F35AC,
    "garrison_of_nobody_marks_the_owner": 0xFF9CDD80,
    "wound_of_nobody": 0x532F9163,
    "force_of_the_last_officer": 0x00000000,
    "ruler_taken_and_his_commander_too": 0x048FE4D1,
    "ruler_killed_and_his_commander_taken": 0xA3188C9D,
    "attack_nobody_with_followers": 0x25839F08,
    "distance_beside_the_map": 0x00000000,
    "prisoners_moved_by_player": 0xD344A4A1,
    "volunteer_goes": 0x00000000,
    "volunteer_refused": 0x00000000,
    "volunteer_is_the_commander": 0x00000000,
    "volunteer_is_chosen": 0x00000000,
    "player_surrenders": 0x471D9722,
    "player_could_still_leave": 0x3B3B52E1,
    "city_opened_by_player": 0x04B18637,
    "garrison_goes_inside_without_a_commander": 0xB9635107,
    "gate_beside_the_map": 0x00000000,
    "spark_beside_the_map": 0x00000000,
    "ways_are_shown_already": 0x00000000,
    "gate_is_down_after_a_turn": 0xA0626860,
    "nobody_carries_the_food": 0xB9A7302E,
    "nobody_carries_the_food_and_nobody_leads_him": 0x7FF28DA8,
    "late_units_without_a_cell": 0x00000000,
    "barred_from_traps": 0x00000000,
    "traps_for_another_ruler": 0x00000000,
    "brushwood_refused": 0x00000000,
    "search_beside_the_pits": 0xB75FC4DB,
    "garrison_of_nobody": 0x8457E91B,
    "garrison_asked_for_again": 0xA80A9A08,
    "regroup_asked_for_again": 0x804394E8,
    "stone_among_the_wounded": 0x00000000,
    "unit_of_somebody_else": 0x00000000,
    "nobody_beside_a_lake": 0xE03D3A30,
    "nobody_far_from_a_lake": 0x1102911C,
    "engine_stands_on_its_target": 0x55B736FC,
    "way_from_a_free_cell_beside_an_enemy": 0x667274E6,
    "walk_against_a_cliff": 0x00A5789A,
    "walk_onto_an_enemy": 0xB31EC483,
    "unit_without_men_flees_from_the_fire": 0xC4CA1152,
    "nothing_to_draw": 0x00000000,
    "lot_acts_26": 0x67E8E068,
    "lot_acts_33": 0xF8C4AE05,
    "lot_acts_71": 0x3C32E603,
    "lot_acts_163": 0x0A9074BC,
    "lot_acts_228": 0x2F71F102,
    "lot_acts_276": 0x9481307B,
    "lot_acts_329": 0x419EE32F,
    "lot_acts_399": 0x52F9C8F6,
    "lot_acts_411": 0x34BB6722,
    "lot_acts_632": 0x02849370,
    "lot_acts_702": 0x4C121C7A,
    "lot_acts_1677": 0xD6EA4CC2,
    "lot_acts_1808": 0xE36BBA8E,
    "lot_acts_2280": 0x5C024232,
    "lot_acts_2874": 0xC454B926,
    "lot_acts_3092": 0x3D976C7C,
    "lot_acts_3414": 0xCC9656C8,
    "lot_acts_3537": 0x3630B535,
    "lot_acts_3719": 0xCC97ABE0,
    "lot_acts_4598": 0x02393177,
    "lot_acts_6367": 0x8EAFBADC,
    "lot_acts_8162": 0xAE3C973F,
    "lot_acts_8939": 0xC553329E,
    "lot_acts_as_an_engine_23": 0xCF86F96D,
    "lot_acts_in_the_wind_545": 0x1E94F6CB,
    "lot_ways_0": 0xC4A711EC,
    "lot_ways_4": 0xA891C736,
    "lot_commands_on_0": 0x00000000,
    "lot_commands_on_2": 0x00000000,
    "lot_fires_by_rule_17": 0x14BE09AD,
    "lot_fires_by_rule_29": 0xA1D4770D,
    "lot_acts_dull_15": 0x02BC01B3,
    "lot_acts_dull_100062": 0xAD8FFC4A,
    "lot_acts_alone_59": 0x37E22FF6,
    "lot_acts_alone_146": 0xFF6CDD7A,
    "lot_acts_on_a_pass_4": 0xA23D7E1B,
    "lot_acts_on_a_pass_339": 0x5FEE424C,
    "lot_acts_on_a_pass_403": 0x4EF587D9,
    "lot_acts_on_bridges_614": 0x04B3764E,
    "lot_unit_1": 0x7582D044,
    "lot_unit_94": 0xB6C74777,
    "lot_unit_449": 0xF90F58F9,
    "lot_unit_936": 0x606B23F0,
    "lot_unit_alone_0": 0xC3FEF9FB,
    "lot_menu_40": 0x00000000,
    "lot_menu_55": 0x1A1A9339,
    "lot_menu_182": 0xE49475AD,
    "lot_menu_183": 0x956D393E,
    "lot_menu_604": 0x00000000,
    "lot_enemy_1": 0x00000000,
    "lot_trick_518": 0xF898CB87,
    "lot_trick_852": 0x00000000,
    "lot_trick_on_bridges_64": 0x50AAF7FB,
    "lot_friendly_0": 0x0A359B64,
    "lot_friendly_3": 0xA451EADA,
    "lot_fires_15": 0x34922773,
    "lot_together_0": 0x00000000,
    "lot_duel_62": 0xB06E568F,
    "lot_duel_438": 0x97AAC7F3,
    "lot_taken_3": 0xEAF01B48,
    "lot_fight_299": 0xFD7BC3AF,
    "lot_fight_30221": 0x07967D74,
    "lot_fights_133": 0x98318BF1,
    "lot_taunts_50": 0xF87CE400,
    "lot_wins_47": 0x7C20EA56,
    "lot_wins_81": 0x6E09FD0E,
    "lot_leaves_25": 0x00000000,
    "lot_leaves_empty_6": 0xD344A4A1,
    "lot_talks_late_8": 0x9BA070C4,
    "lot_talks_late_47": 0xCEB063D2,
    "lot_talks_late_109": 0x680E5437,
    "lot_talks_late_386": 0x1B1889DB,
    "lot_gives_up_11": 0x00000000,
    "lot_opens_27": 0x00000000,
    "lot_takes_19": 0x00000000,
    "lot_round_led_163": 0xD278C8FE,
    "lot_lies_51": 0x6E3E7938,
    "lot_last_stand_368": 0x3E58D181,
    "lot_shoots_0": 0x00000000,
    "lot_reaches_0": 0x00000000,
    "lot_reaches_on_a_pass_0": 0x00000000,
    "lot_reaches_on_a_pass_4": 0x00000000,
    "lot_reaches_on_a_pass_14": 0x00000000,
    "lot_lesson_80000": 0x44BF2412,
    "fighters_from_the_second_page": 0xACF1C1C0,
    "fighters_named_twice": 0xC1CE1A1B,
    "fire_in_the_lowest_odd_cell": 0xD55EB92E,
    "nobody_to_talk_to_in_a_unit": 0x72BD1258,
    "gate_of_more_than_a_hundred_points": 0x00000000,
    "another_defender_mends_the_gate": 0x4C965638,
    "pit_among_cells_for_nobody": 0x3134B463,
    "attack_on_who_is_in_no_ring": 0xAD22CD99,
    "army_stays_with_the_prisoner": 0x00000000,
    "advice_to_burn_the_stores": 0xE703BCE3,
    "commander_starts_far_from_the_army": 0x6CA9AA81,
    "lot_opens_0": 0x00000000,
    "commander_before_a_ring_goes_round": 0x00000000,
    "leaves_a_ring_that_goes_round": 0x7EAAD232,
    "commander_enters_a_ring_that_goes_round": 0x47D8B101,
    "killed_ruler_with_a_unit": 0xE7740B6C,
    "killed_ruler_in_the_unit_of_another": 0xE706AE55,
    "killed_ruler_between_two_of_a_unit": 0x19ADD0BD,
    "war_that_fills_its_road": 0x54AFF8D9,
    "thunder_strikes_who_waits": 0x5B8E004D,
    "thunder_strikes_a_comrade": 0xA5C45B35,
    "thunder_strikes_nobody": 0xC4A82AD7,
    "last_commander_flees_without_a_heir": 0xF9319821,
    "last_commander_flees_and_one_who_left_follows": 0x643358C0,
    "last_commander_flees_and_one_at_home_follows": 0xDF55DCA7,
    "last_commander_loses_a_duel": 0xAF127A66,
    "last_commander_dies_in_a_duel": 0x622D851A,
    "last_commander_flees_before_a_unit_on_the_map": 0x49AB688D,
    "last_commander_flees_alone": 0xB13FD195,
    "new_chief_from_the_first_blank_line": 0xE071649D,
    "new_chief_is_an_enemy": 0x6EB4CA59,
    "new_chief_waits_beside_the_map": 0xBBF9E6EB,
    "new_chief_is_the_old_one": 0x097E86CD,
    "new_chief_is_in_no_battle": 0x94F07184,
    "last_commander_is_persuaded": 0x72D79C31,
    "envoy_from_a_blank_line": 0x3D914A8E,
    "last_commander_flees_and_a_prisoner_follows": 0xDC7C8361,
    "enter_a_battle_of_last_month": 0x5A291431,
    "enter_a_siege_of_last_month": 0x46C6DDDC,
}


# What the ROM drew in the same runs; the other cases that begin in a battle draw nothing of this kind.
ROM_PICTURES: dict[str, str] = {
    "ruler_taken_and_his_commander_too": "left 16:14",
    "ruler_killed_and_his_commander_taken": "left 16:14",
    "duel_loser_taken": "life 64-64 0-64, left 187:14",
    "duel_challenger_loses": "life 64-64 64-0",
    "duel_won_at_once": "life 64-64 0-64",
    "duel_with_long_rests":
        "life 64-64 64-57 51-57 51-56 50-56 50-54 48-54 48-53 47-53 47-52 45-52 45-51 44-51 44-50 43-50 43-49 42-49 42-"
        "48 41-48 41-47 40-47 40-46 38-46 38-39 37-39 37-38 0-38",
    "duel_with_a_great_blow":
        "life 64-64 63-64 63-63 62-63 62-62 61-62 61-61 57-61 57-60 56-60 56-59 52-59 52-53 41-53 41-52 39-52 39-51 0-5"
        "1",
    "duel_of_equals":
        "life 64-64 64-24 63-24 63-23 62-23 62-22 61-22 61-21 60-21 60-20 40-20 40-19 39-19 39-18 36-18 36-17 35-17 35-"
        "16 34-16 34-15 21-15 21-14 20-14 20-13 7-13 7-12 6-12 6-11 3-11 3-10 2-10 2-9 1-9 1-8 0-8",
    "duel_of_equals_lost":
        "life 64-64 54-64 54-63 53-63 53-62 52-62 52-51 42-51 42-50 41-50 41-49 38-49 38-24 37-24 37-23 36-23 36-22 34-"
        "22 34-5 33-5 33-4 32-4 32-3 29-3 29-2 28-2 28-1 27-1 27-0 25-0",
    "duel_without_a_winner": "life 64-64 64-16 62-16 62-15 61-15 61-14 59-14",
    "duel_of_the_tournament": "life 64-64 48-64 48-54 40-54 40-36 32-36 32-9 31-9 31-8 30-8 30-7 29-7 29-6 28-6 28-0",
    "duel_of_the_tournament_until_decided":
        "life 64-64 48-64 48-54 46-54 46-53 45-53 45-52 44-52 44-43 43-43 43-41 41-41 41-38 33-38 33-29 32-29 32-27 31-"
        "27 31-25 30-25 30-24 29-24 29-23 28-23 28-3 20-3 20-0",
    "gate_attack": "gate lost 300, gate left 67",
    "gate_opened": "gate lost 100, gate left 0",
    "gate_opened_one_waits": "gate lost 100, gate left 0",
    "gate_mended": "gate left 5",
    "enemy_menu_attack": "lost 30:27 187:41, left 30:6 187:6",
    "strife_between_two_units": "lost 16:214 187:700, left 16:57 187:0",
    "duel_of_a_weary_unit": "life 64-0 0-0, left 16:14",
    "lost_duel_of_a_weary_unit": "life 64-0",
    "weather_changed": "weather 雨雲",
    "wind_changed": "wind 左下",
    "wind_calmed": "wind 無風",
    "give_troops": "left 37:300",
    "give_troops_below_a_hundred": "left 37:1",
    "share_troops_by_kind": "left 38:300",
    "share_troops_by_kind_then_to_foot": "left 37:300 38:295",
    "share_troops_of_a_ram": "left 179:300",
    "ruler_taken": "left 16:14",
    "killed_ruler": "left 16:14",
    "last_fight_of_the_officers":
        "life 64-64 63-64 63-63 62-63 62-62 61-62 61-35 60-35 60-34 59-34 59-33 58-33 58-32 57-32 57-19 64-64 64-52 62-"
        "52 62-51 61-51 61-0 64-64 64-0",
    "last_fight_of_two_players": "life 64-64 64-0",
    "last_fight_between_computers": "life 64-64 64-0",
    "enter": "sky 雨 左下",
    "enter_castle": "sky 雨 左下",
    "enter_with_a_player": "sky 雨 左下",
    "enter_on_an_old_grid": "sky 雨 左下",
    "castle_with_players": "units 187:7騎兵 16:7騎兵, engines 0 0",
    "regroup_by_player": "engines 0 0",
    "side_with_an_officer_without_a_unit": "lost 30:48 37:38 187:140, left 30:6 37:6 187:5",
    "side_with_men_whom_nobody_leads": "lost 30:48 37:38 187:140, left 30:6 37:6 187:5",
    "ring_that_runs_into_the_enemies": "lost 30:53 37:57 187:134, left 30:6 37:6 187:5, lost 16:63 187:71, left 16:6 187:4",
    "whole_side_not_taken_back": "lost 187:19, left 187:6, lost 16:16, left 16:6",
    "whole_side_left_alone": "lost 187:17, left 187:6, lost 16:17, left 16:6",
    "half_the_side_handed_over": "lost 30:35 37:53 187:160, left 30:6 37:6 187:5",
    "whole_side_that_goes_on": "lost 30:35 37:53 187:160, left 30:6 37:6 187:5",
    "unit_orders_gate": "gate lost 300, gate left 67",
    "attack_nobody": "lost 30:2 65535:0, left 30:6 65535:0",
    "attack_nobody_with_soldiers": "lost 30:177 65535:121, left 30:48 65535:38",
    "attack_nobody_who_is_taken": "lost 30:5 65535:40, left 30:89 65535:0",
    "attack_nobody_and_be_taken": "lost 38:30 65535:10, left 38:0 65535:199",
    "attack_nobody_and_lose_a_unit": "lost 38:30 65535:10, left 38:0 65535:199",
    "attack_nobody_with_a_head": "lost 30:208 65535:212, left 30:67 65535:57",
    "attack_nobody_with_a_crowd": "lost 30:395 65535:1259, left 30:116 65535:407",
    "attack_nobody_with_engines": "lost 30:262 65535:92, left 30:87 65535:49",
    "attack_nobody_on_a_lake": "lost 30:166 65535:250, left 30:88 65535:47",
    "attack_nobody_in_the_last_corner": "lost 30:470 65535:42, left 30:85 65535:49",
    "attack_nobody_under_the_map": "lost 30:75, left 30:89",
    "attack_nobody_outside_the_map": "lost 30:338, left 30:86",
    "attack_nobody_and_take_a_force": "lost 30:4 65535:20, left 30:89 65535:0",
    "attack_nobody_in_front_of_a_unit": "lost 30:4 65535:20, left 30:89 65535:0",
    "attack_nobody_and_take_a_city": "lost 30:4 65535:20, left 30:89 65535:0",
    "walk_and_blow_before_a_bridge": "lost 37:163 187:208, left 37:5 187:57",
    "attack_nobody_and_take_the_work_of_a_city": "lost 30:4 65535:20, left 30:89 65535:0",
    "attack_nobody_and_take_the_last_officer": "lost 30:4 65535:20, left 30:89 65535:0",
    "attack_nobody_together": "lost 30:153 37:122 38:136 65535:621, left 30:48 37:48 38:48 65535:83",
    "attack_nobody_together_outside_the_map": "lost 30:78 37:61, left 30:49 37:49",
    "attack_nobody_together_who_is_strong": "lost 30:283 37:274 38:251 65535:1202, left 30:57 37:57 38:57 65535:287",
    "attack_nobody_together_with_few_men": "lost 30:40 37:15 38:40 65535:109, left 30:0 37:0 38:0 65535:0",
    "attack_nobody_together_with_too_many": "lost 30:1290 37:1332 38:1044 65535:8523, left 30:487 37:486 38:489 65535:414",
    "attack_nobody_together_who_is_taken": "lost 30:45 37:0 38:0 65535:300, left 30:49 37:50 38:50 65535:0",
    "attack_nobody_together_and_be_taken": "lost 16:60 179:60 187:60 65535:66, left 16:0 179:0 187:0 65535:599",
    "attack_nobody_together_and_lose_a_unit": "lost 16:60 179:60 187:60 65535:69, left 16:0 179:0 187:0 65535:599",
    "attack_nobody_together_with_a_helper_army": "lost 30:45 37:0 38:0 65535:300, left 30:49 37:50 38:50 65535:0",
    "attack_nobody_together_beside_who_has_acted": "lost 30:191 70:224 65535:531, left 30:48 70:47 65535:84",
    "attack_nobody_together_with_other_luck": "lost 30:142 37:169 38:106 65535:610, left 30:48 37:48 38:48 65535:83",
    "attack_nobody_with_other_luck": "lost 30:252 65535:97, left 30:47 65535:39",
    "attack_nobody_with_one_soldier": "lost 30:1 65535:0, left 30:0 65535:0",
    "attack_nobody_and_be_taken_by_a_helper_army": "lost 38:30 65535:10, left 38:0 65535:199",
    "two_attack_nobody_together": "lost 30:0 37:16 65535:0, left 30:50 37:49 65535:0",
    "two_do_not_attack_nobody_together": "lost 30:2 65535:0, left 30:49 65535:0",
    "attack_nobody_together_from_all_sides": "lost 30:114 37:82 38:108 70:113 102:111 187:118 65535:2090, left 30:48 37:49 38:48 70:48 102:48 187:48 65535:279",
    "attack_nobody_together_from_all_sides_who_is_taken": "lost 30:22 37:5 38:0 70:0 102:28 187:0 65535:900, left 30:29 37:29 38:30 70:30 102:29 187:30 65535:0",
    "attack_nobody_with_followers": "lost 30:2 65535:0, left 30:6 65535:0",
    "regroup_asked_for_again": "engines 0 0",
    "lot_acts_71": "lost 187:154, left 187:225",
    "lot_acts_276": "gate lost 400, gate left 7",
    "lot_acts_329": "lost 187:4614, left 187:5",
    "lot_acts_632": "lost 70:23 187:38, left 70:57 187:0",
    "lot_acts_702": "lost 30:319 70:11 187:423, left 30:165 70:0 187:48",
    "lot_acts_3537": "lost 16:4749 30:2474, left 16:183 30:119",
    "lot_unit_449": "life 37-56 0-56",
    "lot_unit_936": "life 9-55 9-33 8-33 8-32 7-32 7-31 6-31 6-30 5-30 5-29 4-29 4-25 3-25 3-24 2-24 2-22 1-22 1-0 0-0",
    "lot_trick_518": "lost 30:2803, left 30:3",
    "lot_friendly_3": "lost 30:615 38:127, left 30:0 38:184",
    "lot_duel_62": "life 52-1 0-1",
    "lot_duel_438":
        "life 63-38 62-38 62-37 61-37 61-36 60-36 60-35 58-35 58-27 40-27 40-26 39-26 39-25 38-25 38-24 36-24 36-16 35-"
        "16 35-15 34-15 34-13 33-13 33-12 16-12 16-4 15-4 15-3 14-3 14-2 13-2 13-1 2-1 2-0, left 38:8",
    "lot_fight_299": "life 42-38 0-38",
    "lot_fight_30221": "life 64-63 64-48 0-48",
    "lot_round_led_163": "sky 雨 左上",
    "another_defender_mends_the_gate": "gate left 12",
    "attack_on_who_is_in_no_ring": "lost 16:41 30:27, left 16:6 30:6",
    "thunder_strikes_who_waits": "lost 187:630, left 187:0",
    "thunder_strikes_a_comrade": "lost 37:630, left 37:0",
    "thunder_strikes_nobody": "lost 65535:0, left 65535:0",
    "enter_a_battle_of_last_month": "sky 曇 右下",
    "enter_a_siege_of_last_month": "sky 曇 右下",
}


def check(name: str) -> None:
    """Run one case and compare it with the ROM's run."""
    address, build, only = CASES[name]
    run = ROM_RUNS[name]
    fx, function, args = build()
    replies, unshown = list(run.asked), []

    def ask(detail: dict[str, Any]) -> int:
        unshown.extend(panels.unshown(fx.state, detail))
        where = detail["stop_addr"]
        if not replies or replies[0][0] != where:
            raise AssertionError(f"0x{address:08X}: asks at 0x{where:08X}, the ROM {[hex(at) for at, _ in replies[:1]]}")
        return replies.pop(0)[1]

    rng.set_seed32(run.seed)
    fx.state.gba_month_lines_08062ea0 = []
    before, start = memory(fx), bytes(fx.state.view)
    known, wind = marked(fx), battle_contact.battle_wind_0803d2a4(fx.state) if fx.battle else ""
    with commands.gba_player_console(ask):
        value = call(function, fx.state, args)
    if replies:
        raise AssertionError(f"0x{address:08X}: the ROM asks more, at {[hex(at) for at, _ in replies]}")
    if run.value is not None and value != run.value:
        raise AssertionError(f"0x{address:08X} returns {value!r}, the ROM {run.value!r}")
    text = words(fx.state)
    if zlib.crc32(text.encode()) != run.told:
        raise AssertionError(f"0x{address:08X} tells the player something else than the ROM: {text}")
    if unshown := (*dict.fromkeys(unshown), *panels.untold(fx.state.gba_month_lines_08062ea0)):
        raise AssertionError(f"0x{address:08X}: the command line cannot show it: {unshown}")
    if known:  # no pictures were recorded where the case begins before a battle
        drawn, wanted = pictures(fx.state.gba_month_lines_08062ea0, known, wind), list(filter(None, ROM_PICTURES.get(name, "").split(", ")))
        if not same_pictures(wanted, drawn):
            raise AssertionError(f"0x{address:08X} draws something else than the ROM: ROM {wanted}, command line {drawn}")
    changes = part(fixture._memory_changes(before, memory(fx)), only)
    if changes != run.changes:
        left, right = set(run.changes.split()), set(changes.split())
        raise AssertionError(f"0x{address:08X}: only the ROM writes {sorted(left - right)}, only Python {sorted(right - left)}")
    if not only and console_memory.change_sum(start, fx.state.view, (SEED, SEED + 4)) != ROM_RESTS[name]:
        written = console_memory.changed(console_memory.blocks(start), console_memory.blocks(fx.state.view))
        raise AssertionError(f"0x{address:08X}: the ROM leaves another work memory; Python writes {[(hex(at), data.hex()) for at, data in written]}")


class Enough(Exception):
    """The player has seen enough."""


def army_formed_for_ever() -> None:
    """``0x0804A028``: nobody in front of the attackers' units has the mark 0x20, so the editor opens again and again.

    The ROM was cut after the same eight questions.
    """
    fx, asked = field(human=(1,)), []
    state = fx.state
    for root in commands._gba_battle_ring(state, 3):
        battle_records.put(state, root, 0x1A, battle_records.half(state, root, 0x1A) & ~0x20)

    def ask(detail: dict[str, Any]) -> int:
        asked.append(detail["stop_addr"])
        if len(asked) == 8:
            raise Enough
        return 2 if asked[-1] == 0x080B8C98 else 1  # the row that ends the editor; yes
    try:
        with commands.gba_player_console(ask):
            battle_opening.regroup_by_player_08049cb4(fx.state)
    except Enough:
        pass
    if asked != [0x08049CEE, *(0x080B8C98, 0x080B8DE8) * 3, 0x080B8C98]:
        raise AssertionError(f"0x08049CB4 without a commander asks at {[hex(at) for at in asked]}")


def map_goes_before_the_result() -> None:
    """``0x0808B864`` hides the map of the battle (``0x020223D8+0x18``) when the halfword ``0x0201C1F8`` is 0, and before the sentence.

    The rows are the ROM's own function on these two halfwords: ``0x0201C1F8``, the map before, the map beside the sentence, the map behind.
    """
    for less, before, beside, behind in ((0, 0, 0, 0), (0, 1, 0, 0), (1, 0, 0, 0), (1, 1, 1, 1)):
        fx, seen = field(human=(1,)), []
        state = fx.state
        state.gba_half_0201c1f8, state.gba_byte_0201c1fc, state.gba_byte_0201c200 = less, 0, 0
        battle_init.show_map(state, before)
        shown = commands._gba_month_show_080b1540
        commands._gba_month_show_080b1540 = lambda state, *_args: seen.append(int(battle_init.map_shown_080d0b78(state)))
        try:
            commands._gba_result_line_0808b864(state)
        finally:
            commands._gba_month_show_080b1540 = shown
        got = (*seen, int(battle_init.map_shown_080d0b78(state)))
        if got != (beside, behind):
            raise AssertionError(f"0x0808B864 with 0x0201C1F8 = {less} and the map {before}: beside the sentence and behind it {got}, the ROM {(beside, behind)}")


def way_back_under_the_ninth_officer() -> None:
    """``0x0805746C`` keeps the officers of a unit at ``sp+0x2C``: the ninth and the tenth lie over the two halves of the way back.

    In the ROM's own runs with nobody away the last instruction ``0x0805793E`` took a word whose low half was the ninth officer, and with
    ten officers its high half was the tenth; with nine it is the half ``0x0805`` of the caller.  When the eighth gets away his mark 1 lies
    over the next officer, so officer 1 is the ninth.
    """
    for members, reason, way in (((2, 3, 4, 5, 6, 7, 8, 10), 0, 0x0805000A), ((2, 3, 4, 5, 6, 7, 8, 10, 11), 0, 0x000B000A), ((2, 3, 4, 5, 6, 7, 8), 6, 0x08050000)):
        fx, function, args = flight(8, 4, 1, 1)
        battle_byte(fx, 6, reason)
        state, root, last = fx.state, args[0], args[0]
        mode = battle_records.half(state, root, 0x1A) & 0x0700
        for officer in members:
            ability(fx, officer, martial=1, intelligence=1)
        for officer in members:
            battle_records.put(state, last, 0x0E, officer)
            for at, value in ((0x0E, NONE), (0x10, root), (0x12, 0), (0x1A, mode)):
                battle_records.put(state, officer, at, value)
            last = officer
        rng.set_seed32(1)
        state.gba_month_lines_08062ea0 = []
        try:
            call(function, state, args)
        except ValueError as stop:
            if not str(stop).endswith(f"the ROM goes on at 0x{way:08X}"):
                raise AssertionError(f"0x0805746C with {len(members) + 1} officers: {stop}, the ROM goes on at 0x{way:08X}") from None
        else:
            raise AssertionError(f"0x0805746C comes back with {len(members) + 1} officers, the ROM goes on at 0x{way:08X}")


AUDITS = (*((name, lambda name=name: check(name)) for name in CASES), ("army_formed_for_ever", army_formed_for_ever),
          ("map_goes_before_the_result", map_goes_before_the_result), ("way_back_under_the_ninth_officer", way_back_under_the_ninth_officer))


def every_case_is_recorded() -> None:
    if set(CASES) != set(ROM_RUNS):
        raise AssertionError(f"cases and recorded runs do not match: {sorted(set(CASES) ^ set(ROM_RUNS))}")
    if whole := {name for name, (_address, _build, only) in CASES.items() if not only} ^ set(ROM_RESTS):
        raise AssertionError(f"cases and recorded sums of the memory do not match: {sorted(whole)}")


def main() -> int:
    return audit_result.parts("battle_rom_cases_audit", (("every_case_is_recorded", every_case_is_recorded), *AUDITS))


if __name__ == "__main__":
    raise SystemExit(main())
