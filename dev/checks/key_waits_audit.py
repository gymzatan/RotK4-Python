"""Keys that go down while the game waits, beside the ROM.

``0x080010CC(0, 0, 0)`` tells every wait which keys are held.  Here a made-up player holds them, through ``keys(state, place)`` of
``commands.gba_player_console``: in ``WAITS`` by a written list of samples, in ``FIGHTS`` (the cases of ``battle_rom_cases_audit``)
by ``Hand``, whose keys follow from the name of the case.  The rows were recorded: the ROM's own function ran in an emulated ARM7
(Unicorn) on the same memory and seed, and its sampler got the same keys.  A row holds how often the game looked for a key, the
CRC-32 of the places that looked, and what the function did.  Neither Unicorn nor another file is needed to run the checks.
``LISTS`` are units with more officers than the ROM has places for on its stack, recorded in the same way without keys.
The questions and the sentences of ``FIGHTS`` are shown in the other languages too.
"""
from __future__ import annotations

import contextlib
import io
import re
import zlib
from typing import Any, Callable, NamedTuple

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import battle_gameplay_audit as fixture
import battle_rom_cases_audit as cases
import panel_text_audit as panels
from rotk_game.data import battle_contact, battle_ending, battle_player, battle_records, battle_units, scenario_data
from rotk_game.data.localization import t
from rotk_game.data.rom_rng import rng
from rotk_game.game import commands, game_loop, roving, system_menu

NONE = 0xFFFF
KEYS = ("A", "B", "SELECT", "START", "right", "left", "up", "down", "R", "L")


class Script:
    """Samples as text: ``-*5 A*3 A+B``; ``-`` is no key, and no key is held behind the last one."""

    def __init__(self, text: str):
        self.samples: list[int] = []
        for word in text.split():
            names, _, count = word.partition("*")
            held = 0 if names == "-" else sum(1 << KEYS.index(name) for name in names.split("+"))
            self.samples += [held] * int(count or 1)
        self.places: list[int] = []

    def __call__(self, _state: Any, place: int) -> int:
        self.places.append(place)
        return self.samples[len(self.places) - 1] if len(self.places) <= len(self.samples) else 0


class Hand:
    """Now and then a key goes down, sometimes two, and stays down for some samples."""

    def __init__(self, name: str):
        self.word, self.held, self.left = zlib.crc32(name.encode()), 0, 0
        self.places: list[int] = []

    def number(self, limit: int) -> int:
        self.word = self.word * 1103515245 + 12345 & 0xFFFFFFFF
        return (self.word >> 16) % limit

    def __call__(self, _state: Any, place: int) -> int:
        self.places.append(place)
        if self.left:
            self.left -= 1
        elif self.number(6):
            self.held = 0
        else:
            self.held = 1 << self.number(10) | (0 if self.number(4) else 1 << self.number(10))
            self.left = self.number(6)
        return self.held


def trail(places: list[int]) -> int:
    return zlib.crc32(" ".join(f"{place:08X}" for place in places).encode())


# ---- one wait -------------------------------------------------------------------------------------------------------
class Wait(NamedTuple):
    address: int
    given: tuple[int, ...]
    run: Callable[[Any], Any]
    keys: str


def _picture(number: int) -> Callable[[Any], Any]:
    return lambda state: commands._gba_season_summary_080215ec(state, number, "")


def _delegated(state: Any) -> int:
    return int(battle_player._take_back_0804c594(state, 30))


def _page_of_a_war(state: Any) -> None:
    commands._gba_key_wait_0807f5f0(state, 0x080C1A04)
    commands._gba_war_page_key_080c1a36(state)


def _frames(count: int) -> Callable[[Any], Any]:
    return lambda state: commands._gba_delay_0807f6fc(state, count)


SENTENCE = 0x080E3450
WAITS: dict[str, Wait] = {
    "ticks_without_a_key": Wait(0x0807F6FC, (3,), _frames(3), ""),
    "ticks_key_held_before": Wait(0x0807F6FC, (3,), _frames(3), "A*4 -*9 up*3"),
    "ticks_any_key_at_the_first_look": Wait(0x0807F6FC, (3,), _frames(3), "-*7 L*5"),
    "ticks_a_at_the_second_look": Wait(0x0807F6FC, (3,), _frames(3), "-*6 A*5"),
    "ticks_b_for_one_sample": Wait(0x0807F6FC, (3,), _frames(3), "-*8 B"),
    "ticks_start_at_the_second_look": Wait(0x0807F6FC, (3,), _frames(3), "-*8 START -*4 START+R*2"),
    "ticks_start_and_then_let_go": Wait(0x0807F6FC, (3,), _frames(3), "-*8 START*3"),
    "ticks_no_count": Wait(0x0807F6FC, (0,), _frames(0), "down*2"),
    "sentence_without_a_key": Wait(0x0807F768, (1,), lambda state: commands._gba_result_delay_0807f768(state, 1), ""),
    "sentence_skipped": Wait(0x0807F768, (3,), lambda state: commands._gba_result_delay_0807f768(state, 3), "SELECT -*40 right*7"),
    "battle_sentence_without_a_key": Wait(0x0807F768, (1,), lambda state: commands._gba_result_delay_0807f768(state, 1), ""),
    "battle_sentence_skipped": Wait(0x0807F768, (3,), lambda state: commands._gba_result_delay_0807f768(state, 3), "SELECT -*40 right*7"),
    "page_of_a_war": Wait(0x080C1A04, (), lambda state: _page_of_a_war(state), "A*2 -*6 up*3 SELECT+L -*2 B+R B"),
    "until_a_key": Wait(0x0807F7A0, (), lambda state: commands._gba_key_press_0807f7a0(state), "START*2 -*11 left*6"),
    "until_a_key_at_once": Wait(0x0807F7A0, (), lambda state: commands._gba_key_press_0807f7a0(state), "- B"),
    "until_no_key": Wait(0x0807F6E0, (), lambda state: commands._gba_key_wait_0807f5f0(state), "A+R*6 START - B"),
    **{f"picture_{number}": Wait(0x080215EC, (number, SENTENCE), _picture(number), "") for number in range(10)},
    **{f"picture_{number}_ended": Wait(0x080215EC, (number, SENTENCE), _picture(number), f"-*{place} SELECT*3")
       for number, place in enumerate((371, 3, 45, 0, 200, 9, 61, 150, 59, 100))},
    "delegation_runs_out": Wait(0x0804C594, (30,), _delegated, ""),
    "delegation_b": Wait(0x0804C594, (30,), _delegated, "A*3 -*20 B"),
    "delegation_b_in_the_last_tick": Wait(0x0804C594, (30,), _delegated, "-*300 B"),
    "delegation_b_too_late": Wait(0x0804C594, (30,), _delegated, "-*301 B"),
    "delegation_a": Wait(0x0804C594, (30,), _delegated, "-*7 A B"),
    "delegation_a_with_b_and_others": Wait(0x0804C594, (30,), _delegated, "- A+B*5 B+up*2 START*3 L+A B"),
}


class Seen(NamedTuple):
    """How often the ROM looked for a key, from where (``trail``), its ``r0`` (None: nobody reads it) and the changed bytes."""

    samples: int
    places: int
    value: Any
    changes: str


def fresh(fx: Any) -> Any:
    """The random numbers of this state from the seed 1, and nothing said yet."""
    rng._state = fx.state
    rng.set_seed32(1)
    fx.state.gba_month_lines_08062ea0 = ()
    return fx


def waiting() -> Any:
    """A battle; the wait of the messages 0x02013504 is 2."""
    fx = fresh(cases.field(human=(0,)))
    fx.state.write(0x02013504, b"\x02")
    return fx


def check_wait(name: str) -> None:
    wait, row, fx = WAITS[name], WAIT_ROWS[name], waiting()
    before, keys = cases.memory(fx), Script(wait.keys)
    with commands.gba_player_console(None, keys):
        value = wait.run(fx.state)
    mine = Seen(len(keys.places), trail(keys.places), None if row.value is None else value, fixture._memory_changes(before, cases.memory(fx)))
    if mine != row:
        raise AssertionError(f"0x{wait.address:08X} with the keys {wait.keys!r}: {mine}, the ROM {row}")


# ---- the cases of battle_rom_cases_audit with a hand on the keys ------------------------------------------------------
class Fight(NamedTuple):
    """The fields of ``battle_rom_cases_audit.Run`` and ``Seen``; the changed bytes as a CRC-32."""

    asked: tuple[tuple[int, int], ...]
    value: Any
    told: int
    samples: int
    places: int
    changes: int


def check_fight(name: str) -> None:
    address, build, only = cases.CASES[name]
    row = FIGHTS[name]
    fx, function, args = build()
    replies, keys, unshown = list(row.asked), Hand(name), []

    def ask(detail: dict[str, Any]) -> int:
        unshown.extend(panels.unshown(fx.state, detail))
        where = detail["stop_addr"]
        if not replies or replies[0][0] != where:
            raise AssertionError(f"{name}: asks at 0x{where:08X}, the ROM {[hex(at) for at, _ in replies[:1]]}")
        return replies.pop(0)[1]

    rng.set_seed32(cases.ROM_RUNS[name].seed)
    fx.state.gba_month_lines_08062ea0 = ()
    before = cases.memory(fx)
    with commands.gba_player_console(ask, keys):
        value = cases.call(function, fx.state, args)
    changes = cases.part(fixture._memory_changes(before, cases.memory(fx)), only)
    mine = Fight(row.asked[:len(row.asked) - len(replies)], None if row.value is None else value, zlib.crc32(cases.words(fx.state).encode()),
                 len(keys.places), trail(keys.places), zlib.crc32(changes.encode()))
    if mine != row:
        raise AssertionError(f"0x{address:08X} {name}: {mine}, the ROM {row}; Python writes {changes}")
    if unshown := (*dict.fromkeys(unshown), *panels.untold(fx.state.gba_month_lines_08062ea0)):
        raise AssertionError(f"0x{address:08X} {name}: the command line cannot show it: {unshown}")


# ---- the keys that open a choice --------------------------------------------------------------------------------------
def nobody_plays() -> Any:
    """0x08018F74 after a computer's turn; no human byte 0x0201351D is set."""
    fx = fresh(cases.field())
    fx.state.write(0x0201351D, bytes(25))
    return fx


def check_takeover(name: str) -> None:
    """START, alone or with others, opens the list of rulers; other keys do nothing."""
    (text, answer), row, fx = TAKEOVERS[name], TAKEOVER_ROWS[name], nobody_plays()
    keys, asked = Script(text), []

    def ask(detail: dict[str, Any]) -> int:
        asked.append(detail["stop_addr"])
        return answer

    before = bytes(fx.state.gba_global_02013500_raw)
    with commands.gba_player_console(ask, keys):
        system_menu.takeover_08018f74(fx.state)
    after = bytes(fx.state.gba_global_02013500_raw)
    if asked not in ([], [0x08018FE0]):
        raise AssertionError(f"0x08018F74 asks at {asked}")
    mine = (len(asked), len(keys.places), trail(keys.places), [at - 0x1D for at in range(0x1D, 0x36) if after[at] != before[at]], rng.seed)
    if mine != row:
        raise AssertionError(f"0x08018F74 with the keys {text!r}: {mine}, the ROM {row}")


TAKEOVERS = {
    "no_key": ("", NONE), "a_and_select": ("A+SELECT*4", NONE), "start": ("START*3", 1), "start_with_others": ("START+B+up B*2 up", 0), "start_and_no_ruler": ("START", NONE),
}


# ---- the keys of the command board --------------------------------------------------------------------------------------
# The ROM's callback 0x08019528 on a board whose cursor stands on cell 3: the cell that START and SELECT answer (None: the board stays
# open), and the page of the city window (0x0202261C) behind R and behind L.
BOARD_ROWS = {"city": {"START": 10, "SELECT": 11}, "wandering": {"START": 7, "SELECT": None}}
PAGE_ROWS = {1: (2, 4), 2: (3, 1), 3: (4, 2), 4: (1, 3)}


class Asked(Exception):
    pass


def check_board() -> None:
    """The command line offers the keys as lines: 機能 is START, 次の都市 is SELECT, and the next page is R; three times R is L."""
    lines = dict(commands._gba_command_menu_08019658(waiting().state)["cli_08019658"])
    mine = {"START": [cell for cell, name in lines.items() if name == "機能"], "SELECT": [cell for cell, name in lines.items() if name == "次の都市"]}
    if mine != {key: [cell] for key, cell in BOARD_ROWS["city"].items()}:
        raise AssertionError(f"0x08019658 offers the keys as {mine}, the ROM {BOARD_ROWS['city']}")

    fx = waiting()
    force = fx.state.forces[0]
    record = bytearray(force.gba_runtime_raw_record)
    record[0x2A] = 5  # wanders in the city 5
    force.gba_runtime_raw_record = bytes(record)
    fx.state.gba_strategic_com_current_force_byte_0201069c = force.id

    def ask(detail: dict[str, Any]) -> int:
        raise Asked(detail)

    try:
        with commands.gba_player_console(ask):
            roving.menu_0801a508(fx.state)
    except Asked as question:
        names = question.args[0]["menu_080c6478"]
    else:
        raise AssertionError("0x0801A508 asks nothing")
    if "次の都市" in names or [cell for cell, name in enumerate(names) if name == "機能"] != [BOARD_ROWS["wandering"]["START"]]:
        raise AssertionError(f"0x0801A508 offers {names}, the ROM's keys answer {BOARD_ROWS['wandering']}")

    for page, (after_r, after_l) in PAGE_ROWS.items():
        state, pages = waiting().state, []
        state.gba_work_object_0202261c_raw = page.to_bytes(2, "little") + bytes(state.gba_work_object_0202261c_raw)[2:]
        for _ in range(3):
            commands._gba_turn_city_page_080d0730(state, 0)
            pages.append(int.from_bytes(state.gba_work_object_0202261c_raw[:2], "little"))
        if (pages[0], pages[2]) != (after_r, after_l):
            raise AssertionError(f"0x080D0730 goes from the page {page} to {pages}, the ROM with R to {after_r} and with L to {after_l}")


def check_console() -> None:
    """A console without frames: every wait counts as no key, and the two keys that open a choice are questions."""
    for keys in (None, lambda _state, _place: None):
        for name in ("ticks_without_a_key", "sentence_without_a_key", *(f"picture_{number}" for number in range(10))):
            fx = waiting()
            before = cases.memory(fx)
            with commands.gba_player_console(None, keys):
                WAITS[name].run(fx.state)
            changes = fixture._memory_changes(before, cases.memory(fx))
            if changes != WAIT_ROWS[name].changes:
                raise AssertionError(f"{name} without frames: {changes}, the ROM without a key {WAIT_ROWS[name].changes}")
        for answer, twin in ((0, "delegation_runs_out"), (1, None)):
            fx, asked = waiting(), []

            def ask(detail: dict[str, Any], answer: int = answer, asked: list[int] = asked) -> int:
                asked.append(detail["stop_addr"])
                return answer

            with commands.gba_player_console(ask, keys):
                taken = _delegated(fx.state)
            if (taken, asked) != (answer, [0x0804C8F2]):
                raise AssertionError(f"0x0804C594 without frames gives {taken} and asks at {asked}")
            seed = re.search(r"seed\+00=(\w+)", WAIT_ROWS[twin].changes)[1] if twin else None
            if twin and rng.seed.to_bytes(4, "little").hex().upper() != seed:
                raise AssertionError(f"0x0804C594 without frames leaves the seed {int(rng.seed):08X}, the ROM {seed}")


# ---- an attack on nobody: the lists the ROM never leaves ---------------------------------------------------------------
def check_nobody() -> None:
    """0x0805B580 goes on behind the head 0xFFFF, 0x08057A20 behind the officer 0: the next member 0x0805AB40 is one who was there before."""
    fx = fresh(cases.field(chosen=30))
    put = battle_records.put
    put(fx.state, NONE, 0x10, NONE)
    put(fx.state, NONE, 0x0E, 0)
    put(fx.state, 0, 0x0E, 0)
    stops("0x0805AB40", 0, lambda: battle_contact.gba_battle_attack_apply_normal(fx.state, 30, NONE))
    fx = fresh(cases.field(chosen=30))
    put = battle_records.put
    put(fx.state, 0, 0x0E, 0)
    put(fx.state, 0, 0x10, 0)
    put(fx.state, 0, 0x12, 0)
    fx.state.gba_save_work_02000850_raw = bytes(0xB000)
    stops("0x0805AB40", SURROUNDED_DRAWS, lambda: battle_ending._surrounded_08057a20(fx.state, 0x4007))


# ---- lists that are longer than their places on the stack ---------------------------------------------------------------
CREW = (311, 33, 77, 140, 5, 200, 61, 250, 9, 118)


def named(count: int, head: int = 0) -> tuple[Any, Callable[[], Any], int, tuple[int, ...]]:
    """The record 0xFFFF is taken, and the list behind its root holds ``count`` officers; ``0x0805E1A4`` has places for four."""
    fx = fresh(cases.field(chosen=30))
    put = battle_records.put
    put(fx.state, NONE, 0x10, CREW[0] if count else NONE)
    put(fx.state, NONE, 0x0E, head or NONE)
    for place, officer in enumerate(CREW[:count]):
        put(fx.state, officer, 0x0E, CREW[place + 1] if place + 1 < count else NONE)

    def run() -> None:
        battle_units.taken_0805e788(fx.state, NONE, 3, 0, 0)

    return fx, run, 0x0805E788, (NONE, 3, 0, 0)


def captured(count: int, *, cornered: bool = False) -> tuple[Any, Callable[[], Any], int, tuple[int, ...]]:
    """A unit of ``count`` officers without soldiers is taken, by ``0x08057A20`` one after the other when it is ``cornered``."""
    fx = fresh(cases.field(chosen=30))
    cases.join_units(fx, 30, *CREW[:count - 1])
    put = battle_records.put
    put(fx.state, 30, 0x12, 0)

    def run() -> None:
        if cornered:
            battle_ending._surrounded_08057a20(fx.state, 30)
        else:
            battle_units.taken_0805e788(fx.state, 30, 3, 0, 0)

    return fx, run, *((0x08057A20, (30,)) if cornered else (0x0805E788, (30, 3, 0, 0)))


def fled(count: int, lost: int = 0, horse: bool = False) -> tuple[Any, Callable[[], Any], int, tuple[int, ...]]:
    """A unit of ``count`` officers flees; ``0x0805746C`` rolls for each, ``0x080572A0`` brings three into the city.

    ``lost`` counts the members with the root 0, as an officer has who never stood in a battle.  A ``horse`` of the last one saves him the roll.
    """
    fx = fresh(cases.field(chosen=30))
    cases.join_units(fx, 30, *CREW[:count - 1])
    put = battle_records.put
    put(fx.state, 0, 0x0E, NONE)
    put(fx.state, 1, 0x10, 1)  # 0x08057808 looks at officer 1 in the place of the seventh: he is not on the map
    put(fx.state, 30, 0x14, 0x1414)  # low spirit: a pursuit costs soldiers
    for officer in CREW[:lost]:
        put(fx.state, officer, 0x10, 0)
        put(fx.state, 0, 0x0E, officer)
    if horse:
        commands._gba_set_items_080074d0(fx.state, CREW[count - 2], 0x00100000)

    def run() -> None:
        battle_ending._flee_0805746c(fx.state, 30, 24, False)

    return fx, run, 0x0805746C, (30, 24, 0)


LISTS: dict[str, Callable[[], tuple[Any, Callable[[], Any], int, tuple[int, ...]]]] = {
    **{f"names_of_{count}": lambda count=count: named(count) for count in range(10)},
    **{f"flight_of_{count}": lambda count=count: fled(count) for count in range(1, 8)},
    "flight_of_a_member_without_a_unit": lambda: fled(3, 1),
    "capture_of_2": lambda: captured(2),
    "capture_of_5": lambda: captured(5),
    "cornered_3": lambda: captured(3, cornered=True),
}


class Listed(NamedTuple):
    """The sentences and the changed bytes as CRC-32."""

    told: int
    changes: int


def check_list(name: str) -> None:
    fx, run, address, _given = LISTS[name]()
    before = fixture._raw_memory(fx.state)
    run()
    changes, told = fixture._memory_changes(before, fixture._raw_memory(fx.state)), "|".join(map(str, fx.state.gba_month_lines_08062ea0))
    mine = Listed(zlib.crc32(told.encode()), zlib.crc32(changes.encode()))
    if mine != LIST_ROWS[name]:
        raise AssertionError(f"0x{address:08X} {name}: {mine}, the ROM {LIST_ROWS[name]}; Python says {told!r} and writes {changes}")


def check_far_records() -> None:
    """``0x0805AB40``, the next member of numbers above 400: their records lie in the save buffer ``0x02000850`` or in the tables again."""
    fx = fresh(cases.field())
    fx.state.gba_save_work_02000850_raw = bytes(at * 7 + (at >> 8) & 0xFF for at in range(0xB000))
    for number, link in FAR_LINKS.items():
        mine = commands._gba_unit_half(fx.state, number, 0x0E)
        if mine != link:
            raise AssertionError(f"0x0805AB40({number}) reads 0x{mine:04X}, the ROM 0x{link:04X}")


def check_lost() -> None:
    """Ten names reach the saved r7; a walk that does not find its officer goes round for ever.  The mark of the eighth who flees makes officer 1 the ninth."""
    stops("0x0805E1C4", LOST_DRAWS, named(10)[1])
    stops("0x0805793C", FLED_DRAWS, fled(8)[1])
    stops("0x0805793C", RIDDEN_DRAWS, fled(8, horse=True)[1])
    fx, run, _address, _given = named(1, 33)
    put = battle_records.put
    put(fx.state, 33, 0x0E, NONE)
    put(fx.state, 33, 0x10, 0)
    put(fx.state, 0, 0x0E, 0)
    stops("0x0805AB40", LOST_DRAWS, run)


def stranger() -> tuple[Any, Callable[[], Any], int, tuple[int, ...]]:
    """The record 0xFFFF is taken; his next unit is 77, who comes on (14, 9), the head of the ring 0xFF, and leaves the battle for him.

    The list of 77 leads to himself: he is no unit, and he flees nine times.
    """
    fx, take, args = cases.taken_with(567)
    fx = fresh(fx)
    battle_records.put(fx.state, NONE, 0x0C, 77)
    battle_records.put(fx.state, 77, 0x0E, 77)
    return fx, lambda: take(fx.state, *args), 0x08028CF0, args


def check_stranger() -> None:
    stops("0x0805793C", STRANGER_DRAWS, stranger()[1])


def check_same_unit_again() -> None:
    """0x08058064 takes the first unit of the mode; an officer of another mode in this place goes home and stays there."""
    fx = fresh(cases.field(chosen=30))
    put = battle_records.put
    put(fx.state, commands._gba_battle_head_0803fe9c(fx.state, 3), 0x0C, 7)
    put(fx.state, 7, 0x0C, NONE)
    stops("0x080580A4", AGAIN_DRAWS, lambda: battle_ending.side_leaves_08058e88(fx.state, 3))


def check_window_memory() -> None:
    """``0x080A3E64`` in a city without officers reads an officer behind the empty list.

    Nobody writes at ``0x02023B80`` and above: there the rule goes on.  Below it lie the windows: the turn comes back with
    ``0x080A40FC``, and the game says one sentence and ends.
    """
    for seed, (draws, place, struck) in RUMOUR_ROWS.items():
        state = scenario_data.build_scenario(0)
        commands._gba_city_put(state, 8, 0x02, NONE, 2)
        state.gba_rng_seed_word_020111bc = seed
        for _ in range(draws):
            seed = seed * 1103515245 + 12345 & 0xFFFFFFFF
        try:
            commands._gba_spread_rumor_080a3e64(state, 8, 7, 1)
        except commands._GbaMonthStop08062ea0 as stop:
            detail = stop.detail
        else:
            detail = {}
        mine = detail.get("next_native", 0), tuple(at for at in range(0x02023B80, 0x02040000, 2) if state.read(at, 2) == b"\xFF\xFF")
        if mine != (place, tuple(sorted(struck))) or state.gba_rng_seed_word_020111bc != seed:
            raise AssertionError(f"0x080A3E64 stops at {mine[0]:08X} behind {['%08X' % at for at in mine[1]]}, not at {place:08X} after {draws} draws")
        if place:
            game, said = object.__new__(game_loop.SangokushiGame), io.StringIO()
            game.state, game._log = state, None
            with contextlib.redirect_stdout(said):
                game._run_command_loop_08019b4c(detail)
            if t("message.window_memory", code="080A40FC") not in said.getvalue():
                raise AssertionError(f"the game ends with {said.getvalue()!r}")


def stops(address: str, draws: int, run: Callable[[], Any]) -> None:
    seed = rng.seed
    for _ in range(draws):
        seed = seed * 1103515245 + 12345 & 0xFFFFFFFF
    try:
        run()
    except ValueError as stop:
        if address not in str(stop):
            raise AssertionError(f"stops with {stop}, not at {address}") from stop
    else:
        raise AssertionError(f"Python goes on behind {address}, the ROM never does")
    if rng.seed != seed:
        raise AssertionError(f"{address}: the ROM draws {draws} numbers before it, Python leaves the seed {int(rng.seed):08X}")


# The rows below come from the ROM, see the text at the top.
LIST_ROWS: dict[str, Listed] = {
    "names_of_0": Listed(0xFE202B5E, 0x0A415131),
    "names_of_1": Listed(0xFE202B5E, 0x9B6FCC8C),
    "names_of_2": Listed(0x04B4FD32, 0x9B6FCC8C),
    "names_of_3": Listed(0x15D63E0A, 0x9B6FCC8C),
    "names_of_4": Listed(0x9F3FF97C, 0x9B6FCC8C),
    "names_of_5": Listed(0xB3124F5B, 0x9B6FCC8C),
    "names_of_6": Listed(0xA0990728, 0x9B6FCC8C),
    "names_of_7": Listed(0x3701239E, 0x9B6FCC8C),
    "names_of_8": Listed(0x5D9EEED3, 0x9B6FCC8C),
    "names_of_9": Listed(0x58331E04, 0x9B6FCC8C),
    "flight_of_1": Listed(0xD25EF4FF, 0xE62B52BB),
    "flight_of_2": Listed(0x392C8E43, 0x4AA0DF93),
    "flight_of_3": Listed(0x017824B9, 0x404A7C39),
    "flight_of_4": Listed(0x017824B9, 0xA3AAAF8A),
    "flight_of_5": Listed(0x017824B9, 0xEC5E5D2C),
    "flight_of_6": Listed(0x017824B9, 0xDF5F21A5),
    "flight_of_7": Listed(0xF34E9CF2, 0x0FB10885),
    "flight_of_a_member_without_a_unit": Listed(0x017824B9, 0x98C64881),
    "capture_of_2": Listed(0x3AAE027E, 0x1759B8E8),
    "capture_of_5": Listed(0xA6270825, 0xF8269669),
    "cornered_3": Listed(0x6D5FCF26, 0x3C130505),
}
# seed: how many numbers 0x080A3E64(8, 7, 1) draws, the place below 0x02023B80 that it reads (0: none), the places that it has struck out
RUMOUR_ROWS: dict[int, tuple[int, int, tuple[int, ...]]] = {
    0x2: (3, 0x020217F0, ()),
    0xE: (10, 0x020230C0, (0x02027D72, 0x02023F20,)),
    0x29: (4, 0, ()),
    0x6: (12, 0, (0x02029D0A, 0x02028BCC, 0x02023EFA,)),
}
FAR_LINKS: dict[int, int] = {
    0x1886: 0x857E, 0x1B42: 0xC1BA, 0x47D5: 0xFF00, 0x2377: 0x0201, 0x4935: 0x0449, 0x2624: 0x0028, 0x26B2: 0x00FF, 0xFA3B: 0xC8C1,
}
LOST_DRAWS = 1
FLED_DRAWS = 11
RIDDEN_DRAWS = 10
STRANGER_DRAWS = 38
AGAIN_DRAWS = 6
WAIT_ROWS: dict[str, Seen] = {
    "ticks_without_a_key": Seen(37, 0x3115E965, None, "seed+00=92DED231"),
    "ticks_key_held_before": Seen(17, 0xD4CD8FE8, None, "seed+00=56DD01E2"),
    "ticks_any_key_at_the_first_look": Seen(13, 0x921BF803, None, "seed+00=8A227C23"),
    "ticks_a_at_the_second_look": Seen(12, 0x79A63BF7, None, "seed+00=F5F4DF31"),
    "ticks_b_for_one_sample": Seen(10, 0x390F79C5, None, "seed+00=DFD5F60F"),
    "ticks_start_at_the_second_look": Seen(16, 0x9A37B042, None, "seed+00=71EB87C4"),
    "ticks_start_and_then_let_go": Seen(12, 0x95A35039, None, "seed+00=F5F4DF31"),
    "ticks_no_count": Seen(3, 0x35AFE9A5, None, "seed+00=94E48127"),
    "sentence_without_a_key": Seen(97, 0xC220E4EC, None, "seed+00=C66AAAE3"),
    "sentence_skipped": Seen(49, 0x21C0DCF3, None, "seed+00=B6BEDAE3"),
    "battle_sentence_without_a_key": Seen(97, 0xC220E4EC, None, "seed+00=C66AAAE3"),
    "battle_sentence_skipped": Seen(49, 0x21C0DCF3, None, "seed+00=B6BEDAE3"),
    "page_of_a_war": Seen(15, 0x4B6454F3, None, "seed+00=1845E17D"),
    "until_a_key": Seen(14, 0xAE0C3EE7, None, "seed+00=1845E17D"),
    "until_a_key_at_once": Seen(2, 0x4652FA17, None, "seed+00=94E48127"),
    "until_no_key": Seen(8, 0x91521121, None, "seed+00=39AEFB9C"),
    "picture_0": Seen(600, 0x6EEEA2E5, None, "seed+00=05E22B09"),
    "picture_1": Seen(112, 0xC7A5088E, None, "seed+00=11DC98DB"),
    "picture_2": Seen(200, 0x46D76AB8, None, "seed+00=7917A88D"),
    "picture_3": Seen(200, 0x46D76AB8, None, "seed+00=7917A88D"),
    "picture_4": Seen(384, 0xC824318B, None, "seed+00=5D1B3A49"),
    "picture_5": Seen(252, 0x0C60DCB9, None, "seed+00=39657E5E"),
    "picture_6": Seen(360, 0xC6386A44, None, "seed+00=D9E156DA"),
    "picture_7": Seen(390, 0xF1377C88, None, "seed+00=0323462C"),
    "picture_8": Seen(240, 0xF1BC2756, None, "seed+00=91E7851A"),
    "picture_9": Seen(288, 0x3D961E6D, None, "seed+00=4FAB2081"),
    "picture_0_ended": Seen(372, 0x68A17130, None, "seed+00=6FC96151"),
    "picture_1_ended": Seen(4, 0xC6C957CD, None, "seed+00=3D9B6BC4"),
    "picture_2_ended": Seen(46, 0x15E80506, None, "seed+00=DB88AE7A"),
    "picture_3_ended": Seen(1, 0xDB3B9FC1, None, "seed+00=A67EC641"),
    "picture_4_ended": Seen(201, 0xDF13DCE9, None, "seed+00=22C6FC2E"),
    "picture_5_ended": Seen(10, 0x59877CF0, None, "seed+00=73847293"),
    "picture_6_ended": Seen(62, 0x34CCCD80, None, "seed+00=CB5E1F75"),
    "picture_7_ended": Seen(151, 0xCFD8A921, None, "seed+00=B0181BB9"),
    "picture_8_ended": Seen(60, 0xF4D49733, None, "seed+00=451A9987"),
    "picture_9_ended": Seen(101, 0x433C1FF0, None, "seed+00=447C702C"),
    "delegation_runs_out": Seen(301, 0xAAF7A741, 0, "seed+00=EAC8BE8A"),
    "delegation_b": Seen(24, 0x3D83E5DC, 1, "seed+00=A9974728"),
    "delegation_b_in_the_last_tick": Seen(301, 0xAAF7A741, 1, "seed+00=EAC8BE8A"),
    "delegation_b_too_late": Seen(301, 0xAAF7A741, 0, "seed+00=EAC8BE8A"),
    "delegation_a": Seen(8, 0x51FBB517, 0, "seed+00=39AEFB9C"),
    "delegation_a_with_b_and_others": Seen(13, 0xC0E71E8F, 1, "seed+00=8A227C23"),
}
TAKEOVER_ROWS: dict[str, tuple[int, int, int, list[int], int]] = {
    "no_key": (0, 1, 0x9D4DD4E3, [], 0x41C67EA6),
    "a_and_select": (0, 1, 0x9D4DD4E3, [], 0x41C67EA6),
    "start": (1, 4, 0x10BF9510, [1], 0xC46B9B3D),
    "start_with_others": (1, 5, 0xAEC21192, [0], 0xF94BDF32),
    "start_and_no_ruler": (1, 2, 0xB5410048, [], 0x967EB0E7),
}
SURROUNDED_DRAWS = 0
FIGHTS: dict[str, Fight] = {
    "duel_loser_taken": Fight(
        ((0x0802B0E6, 0), (0x0802B204, 1),), None, 0xE6B7FCAB, 67, 0x75481B70, 0x1260997C),
    "duel_challenger_loses": Fight(
        ((0x0802B0E6, 1), (0x0802B204, 1),), None, 0xE3119ADD, 85, 0xE0474C91, 0xEBA42375),
    "duel_refused": Fight(
        ((0x0802B0E6, 0), (0x0802B204, 0),), None, 0x06EEB2B0, 7, 0x119FA4FD, 0xF1B18D37),
    "duel_won_at_once": Fight(
        (), 30, 0x95CB6187, 67, 0x39A957C7, 0xB946F3FE),
    "duel_with_long_rests": Fight(
        (), 30, 0xEA365793, 30, 0x1E5317E8, 0xBE561B6E),
    "duel_with_a_great_blow": Fight(
        (), 30, 0x2D95487E, 69, 0xF9763BC1, 0x96BBA9E0),
    "duel_of_equals": Fight(
        (), 30, 0xCC1F50B1, 95, 0xD712718E, 0xE2D9414D),
    "duel_of_equals_lost": Fight(
        (), 30, 0xDD765B02, 77, 0x6B9C786D, 0x7E4E7AA7),
    "duel_without_a_winner": Fight(
        (), 30, 0x20965CB8, 100, 0xF02CB8CC, 0x1A5A1FD2),
    "duel_of_the_tournament": Fight(
        (), 186, 0x9B44E1DB, 66, 0x244749A0, 0x67225A25),
    "duel_of_the_tournament_until_decided": Fight(
        (), 186, 0x5DA65BE4, 98, 0x1E0A4F82, 0x8FAE80DD),
    "gate_attack": Fight(
        (), 1, 0x00000000, 2, 0xEF696D9F, 0x5551DB49),
    "gate_opened": Fight(
        (), 1, 0xD9B9ACAE, 3, 0x459B8204, 0x8568AD5D),
    "enemy_menu_attack": Fight(
        ((0x0802C908, 0),), None, 0x00000000, 2, 0xEF696D9F, 0x9C09DD86),
    "win_over": Fight(
        ((0x08032262, 106), (0x08032262, NONE),), 0, 0x70DF1763, 1, 0xE3BF5384, 0xBF875806),
    "taunt": Fight(
        ((0x08032ABE, 106),), 0, 0x1E7D4872, 4, 0x359DD690, 0x38D863FB),
    "stratagem_confuse": Fight(
        ((0x08056EE8, 0), (0x080550A4, 106),), 0, 0x67566757, 1, 0xE3BF5384, 0xAA36FDAB),
    "confuse": Fight(
        (), None, 0xB94E58C7, 1, 0xE3BF5384, 0x19B7308D),
    "confuse_seen_through": Fight(
        (), None, 0x0BDCD794, 1, 0xE3BF5384, 0xD5BBC4D7),
    "chain_two_units": Fight(
        (), None, 0xE79B5C74, 13, 0xCA2C61E1, 0xAB91BB33),
    "chain_seen_through": Fight(
        (), None, 0xA2EA708C, 5, 0x322AA6A7, 0xF70BDEF1),
    "false_report_sends_a_helper_home": Fight(
        (), None, 0x6ABC2164, 9, 0x0D0CFC2B, 0x82721E95),
    "false_report_sends_all_helpers_home": Fight(
        (), None, 0x80D2AC16, 5, 0x322AA6A7, 0x2C92A611),
    "false_report_seen_through": Fight(
        (), None, 0x97F7AF50, 3, 0x35AFE9A5, 0x629544D6),
    "weather_changed": Fight(
        (), None, 0x61D26671, 1, 0xE3BF5384, 0x35989274),
    "weather_stays": Fight(
        (), None, 0x4FE4B0A2, 1, 0xE3BF5384, 0xBD7D7E87),
    "wind_changed": Fight(
        (), None, 0xD5EFAB42, 1, 0xE3BF5384, 0x55134303),
    "wind_calmed": Fight(
        (), None, 0xD5EFAB42, 1, 0xE3BF5384, 0x3478083C),
    "wind_stays": Fight(
        (), None, 0x4FE4B0A2, 1, 0xE3BF5384, 0xBD7D7E87),
    "give_troops": Fight(
        (), 550, 0x00000000, 1, 0xC0081E7A, 0xC0F3C6AD),
    "give_troops_below_a_hundred": Fight(
        (), 0, 0x00000000, 7, 0x10B0BEC4, 0x7C0E3A8C),
    "share_troops_by_kind": Fight(
        (), None, 0x00000000, 1, 0xC0081E7A, 0x2D19B8F7),
    "share_troops_by_kind_then_to_foot": Fight(
        (), None, 0x00000000, 2, 0xEF696D9F, 0x21A4CC63),
    "share_troops_of_a_ram": Fight(
        (), None, 0x00000000, 1, 0xC0081E7A, 0x666EDF15),
    "ruler_taken": Fight(
        (), None, 0x31648D26, 4, 0xE4BFD271, 0x180B41D4),
    "officer_taken_with_unit": Fight(
        (), None, 0xC47E7CE3, 1, 0xE3BF5384, 0x3157FEE0),
    "taken_heir_goes_on": Fight(
        (), None, 0x32E18731, 1, 0xE3BF5384, 0xA1004EB4),
    "killed_officer": Fight(
        (), None, 0x2B8270D1, 1, 0xE3BF5384, 0xE16F4934),
    "killed_ruler": Fight(
        (), None, 0x07C6E6AB, 4, 0xCDEF74B3, 0x380AFAEA),
    "order_to_leave_chief": Fight(
        (), None, 0x1F18086D, 3, 0x35AFE9A5, 0xC41B59EA),
    "order_to_leave_unit": Fight(
        (), None, 0x43669E0F, 1, 0xE3BF5384, 0xA88E606A),
    "three_helpers_leave": Fight(
        ((0x08057D02, NONE), (0x08057D02, NONE), (0x08057D02, NONE),), None, 0xA74BBF8E, 1, 0xE3BF5384, 0x6E47A4A9),
    "four_helpers_stay": Fight(
        (), None, 0xA74BBF8E, 1, 0xE3BF5384, 0x6E47A4A9),
    "fifth_helper_leaves": Fight(
        ((0x08057D02, NONE),), None, 0xA74BBF8E, 2, 0x4498E9E3, 0xD3BD9514),
    "city_given_up": Fight(
        (), None, 0x0D639770, 27, 0xEB451A52, 0x2CF7891D),
    "side_leaves": Fight(
        (), None, 0x1F18086D, 4, 0x359DD690, 0xD25A1BFE),
    "no_result_line": Fight(
        (), None, 0xD4D39AAA, 1, 0xE3BF5384, 0xBF875806),
    "back_to_the_castle": Fight(
        (), None, 0xFC044B8C, 1, 0xE3BF5384, 0x2A1C9C2A),
    "into_the_city": Fight(
        (), None, 0xCFE77BB3, 2, 0x4498E9E3, 0x2BC755D1),
    "retreat_agreed": Fight(
        ((0x08057D02, 0),), 0, 0x43669E0F, 1, 0xE3BF5384, 0x710C2170),
    "negotiate": Fight(
        ((0x0805A5B4, 0), (0x0805927C, 0),), 0, 0x49A95165, 12, 0x44670B81, 0x10501243),
    "gate_broken_city_given_up": Fight(
        ((0x08050594, 1), (0x08058582, 0), (0x08057D02, 0), (0x08057D02, 0),), None, 0x40618805, 21, 0x1AE77B3C, 0xF26D26D6),
    "gate_broken_last_fight": Fight(
        (), None, 0xDB5CCACC, 10, 0x313B7E31, 0x19F596F1),
    "last_fight_of_the_soldiers": Fight(
        ((0x0804EA96, 1),), None, 0x626412FE, 8, 0x7AD100B0, 0xD92E9AD6),
    "last_fight_of_the_officers": Fight(
        ((0x0804EA96, 0), (0x0804E52E, 1), (0x0804F0AE, 1), (0x0804F0AE, 0), (0x0804F0AE, 2), (0x0804EEAA, 1), (0x08057D02, 1), (0x08057D02, 0), (0x08057D02, 0), (0x08057D02, 0),), None, 0x88F87558, 247, 0xE435C583, 0x0CA60BD8),
    "last_fight_of_two_players": Fight(
        ((0x08050594, 0), (0x0804EA96, 0), (0x0804E52E, 0), (0x0804F0AE, 0), (0x0804EEAA, 1), (0x0804F0AE, 3), (0x0804EEAA, 1), (0x08057D02, 1), (0x08057D02, 0), (0x08057D02, 0), (0x08057D02, 0),), None, 0xB490A435, 141, 0x590B1B94, 0xA4F01690),
    "last_fight_between_computers": Fight(
        (), None, 0xFF3878AD, 93, 0x56F4F974, 0x3863845A),
    "loser_helpers_leave": Fight(
        (), None, 0xCBE03ED7, 1, 0xE3BF5384, 0x5C7663EB),
    "loser_helpers_of_the_city_leave": Fight(
        (), None, 0xF3F15552, 1, 0xE3BF5384, 0xF09C87AB),
    "result_line": Fight(
        (), None, 0x05BBD353, 6, 0x2CFDDBBA, 0x4CF7BE8F),
    "result_line_ruler_beaten": Fight(
        (), None, 0x632A1854, 1, 0xE3BF5384, 0xBF875806),
    "result_line_of_the_computer": Fight(
        (), None, 0x8598027D, 1, 0xE3BF5384, 0xBF875806),
    "result_line_commander_beaten": Fight(
        (), None, 0x1A47A12A, 1, 0xE3BF5384, 0xBF875806),
    "result_line_commander_lost": Fight(
        (), None, 0x84AB70D4, 1, 0xE3BF5384, 0xBF875806),
    "result_line_retreat": Fight(
        (), None, 0xE8FBA277, 1, 0xE3BF5384, 0xBF875806),
    "result_line_gate": Fight(
        (), None, 0xCC7E07B3, 1, 0xE3BF5384, 0xBF875806),
    "result_line_last_fight": Fight(
        (), None, 0x7ADE0717, 5, 0x322AA6A7, 0xD96924A8),
    "result_line_last_fight_without_a_winner": Fight(
        (), None, 0x7F04FCCE, 1, 0xE3BF5384, 0xBF875806),
    "mode_retreats": Fight(
        (), None, 0x1F18086D, 3, 0x35AFE9A5, 0xC41B59EA),
    "into_the_city_with_everybody": Fight(
        ((0x08057076, 1),), None, 0x04949388, 9, 0x0D0CFC2B, 0x7036A019),
    "besieged_unit_goes_inside": Fight(
        ((0x080582FC, 0),), 0, 0xFC044B8C, 1, 0xE3BF5384, 0x2A1C9C2A),
    "besieged_unit_goes_away": Fight(
        ((0x080582FC, 1), (0x08057D02, 1),), 0, 0xB66EDCDE, 1, 0xE3BF5384, 0x3E135CBE),
    "besieged_city_given_up": Fight(
        ((0x080582FC, 0), (0x08058730, 1), (0x08058582, 1), (0x08057D02, 0), (0x08057D02, 1),), 0, 0xFC183931, 23, 0xB2205237, 0x3DBEC1FA),
    "city_without_an_army_given_up": Fight(
        (), None, 0x6CC199DE, 18, 0x9B64B1C8, 0xB2A09FA4),
    "surrender_refused": Fight(
        ((0x0805A5B4, 0), (0x0805927C, 0),), 0, 0x069F9F6B, 5, 0x5698CEF8, 0x738B82C7),
    "surrender_agreed": Fight(
        ((0x0805A5B4, 0), (0x0805927C, 0),), 0, 0xA4C65245, 8, 0x1E6368EF, 0x0D5F483D),
    "city_opened_for_the_army": Fight(
        ((0x0805A5B4, 1), (0x0805927C, 0),), 0, 0xBD6F4139, 17, 0x6ABC2BF8, 0x8BA35EED),
    "city_offered_to_the_army": Fight(
        ((0x0805A5B4, 0), (0x0805927C, 1), (0x08059BA2, 1),), 0, 0xA590B453, 5, 0x5698CEF8, 0xBD27DD12),
    "peace_bought": Fight(
        ((0x0805A5B4, 0), (0x08059E7E, 3000), (0x08059ED0, 4000), (0x0805927C, 1),), 0, 0x1ED62002, 10, 0xAD9778AA, 0xD7D8B2C3),
    "peace_refused": Fight(
        ((0x0805A5B4, 0), (0x08059E7E, 100), (0x08059ED0, 200), (0x0805927C, 1),), 0, 0x68214CCD, 8, 0xC58480C1, 0x3DC04446),
    "pits": Fight(
        ((0x080488E6, 1), (0x08048544, 94), (0x08048544, 112), (0x08048544, 89),), None, 0xAD49E38D, 1, 0xE3BF5384, 0xA9B365C8),
    "brushwood": Fight(
        ((0x08048C10, 1), (0x08048A56, 94),), None, 0x3C0BD14F, 3, 0x258A8B46, 0x5F2A44A4),
    "search": Fight(
        (), None, 0xE5BDD60B, 1, 0xE3BF5384, 0xF887E620),
    "castle": Fight(
        (), None, 0x4C09FB7D, 1, 0xE3BF5384, 0xFEE72260),
    "castle_with_players": Fight(
        ((0x080B8874, 15), (0x080B8C98, 0), (0x080B7326, 30), (0x080B8C98, 2), (0x080B8DE8, 1), (0x08049CEE, 0), (0x080478D0, 87), (0x080478D0, 85), (0x080478D0, 88), (0x080478D0, 178), (0x080478D0, 177),), None, 0x4C09FB7D, 1, 0xE3BF5384, 0x8D36A402),
    "side_with_an_officer_without_a_unit": Fight(
        (), 0, 0xF670DCD4, 5, 0x0D3C5816, 0x8129AE9C),
    "whole_side_left_alone": Fight(
        (), 0, 0xF670DCD4, 32, 0x5B525898, 0x4B717A82),
    "half_the_side_handed_over": Fight(
        ((0x0804C264, NONE), (0x0804AF7C, 1),), 0, 0xF670DCD4, 3, 0x662CCFFA, 0xC709F0D2),
    "whole_side_that_goes_on": Fight(
        (), 0, 0xF670DCD4, 3, 0x662CCFFA, 0x8D2D752A),
    "choose_unit_confused_first": Fight(
        ((0x0804C264, 87), (0x0804C264, 86),), 1, 0x08874DDE, 1, 0xE3BF5384, 0x72C35784),
    "confused_unit_not_chosen": Fight(
        (), 0, 0x08874DDE, 1, 0xE3BF5384, 0x0BC6965F),
    "trapped_unit_not_chosen": Fight(
        (), 0, 0x5FEAA740, 1, 0xE3BF5384, 0x0BC6965F),
    "unit_in_the_fire_chosen": Fight(
        (), 1, 0x5653D784, 5, 0x322AA6A7, 0x8187165A),
    "unit_orders_gate": Fight(
        ((0x0804BE5C, 91),), 0, 0x00000000, 2, 0xEF696D9F, 0x5551DB49),
    "attack_nobody": Fight(
        (), None, 0x00000000, 4, 0x22CC544C, 0x85EC87EB),
}


AUDITS = (
    *((f"wait {name}", lambda name=name: check_wait(name)) for name in WAITS),
    *((f"fight {name}", lambda name=name: check_fight(name)) for name in FIGHTS),
    *((f"0x08018F74 {name}", lambda name=name: check_takeover(name)) for name in TAKEOVERS),
    ("keys of the command board", check_board),
    ("console without frames", check_console),
    ("attack on nobody", check_nobody),
    *((f"list {name}", lambda name=name: check_list(name)) for name in LISTS),
    ("numbers above 400", check_far_records),
    ("lists that nobody comes back from", check_lost),
    ("a stranger behind the record 0xFFFF", check_stranger),
    ("a unit that leaves again and again", check_same_unit_again),
    ("a rumour in a city without officers", check_window_memory),
)


def every_case_is_recorded() -> None:
    if set(WAITS) != set(WAIT_ROWS) or set(TAKEOVERS) != set(TAKEOVER_ROWS) or set(LISTS) != set(LIST_ROWS):
        raise AssertionError("cases and recorded rows do not match")


def main() -> int:
    what = (f"parts, {len(WAITS)} waits, {len(FIGHTS)} battle cases with keys, {len(TAKEOVERS)} looks at START, {len(LISTS)} long lists, "
            f"{sum(row.samples for row in (*WAIT_ROWS.values(), *FIGHTS.values()))} samples")
    return audit_result.parts("key_waits_audit", (("every_case_is_recorded", every_case_is_recorded), *AUDITS), what)


if __name__ == "__main__":
    raise SystemExit(main())
