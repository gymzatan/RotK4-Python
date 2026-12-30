"""The expansion, which only the Power-Up Kit has: its events, the quarrels about an heir, its three scenarios, the people of 水滸傳, the stories
of people and treasures, the files that the player changes, the single combats of the title.

An event is tried on a board of its own: a scenario without people and forces, on which stand only the forces and the people that the event asks
for.  ``draws`` are the chances and the random numbers that the event may ask for, in their order, with the answers; a scene may only tell the
messages that are named.  Each event is tried again with one condition missing, and has to stay away.  Every sentence has to be there in all
languages, and the log has to know what it tells.  What the numbers and the conditions are is known from ``MAIN.EXE``, not from this file.
"""
from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, NamedTuple
from unittest import mock

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import game_data_ready  # the folder of the game on the path, and its data there
import audit_result
import run_game

run_game._install_package_shell()

from rotk_game.data import battle_contact, battle_records, cartridge_save, csv_game_data, expansion_data, localization, scenario_data  # noqa: E402
from rotk_game.data.rom_rng import rng  # noqa: E402
from rotk_game.data.rom_text import Piece, pieces_of  # noqa: E402
from rotk_game.game import commands as c, expansion_combat, expansion_duels, expansion_editing, expansion_events, new_game, play_log, system_menu  # noqa: E402

NONE = 0xFFFF
FREE, NOBODY = -1, -2  # a city whose people serve no force; a place for nobody


# ---- a board ---------------------------------------------------------------------------------------------------------------------
class Board:
    """A scenario of which only the numbers of the cities are left."""

    def __init__(self, number: int, date: tuple[int, int]) -> None:
        rng.seed = 1
        self.state = state = scenario_data.build_scenario(number - 1, True)
        self.used = 0
        for city in range(0x2B):
            c._gba_neutralize_city_080abf24(state, city)
            for list_head in range(0x02, 0x10, 2):
                c._gba_city_put(state, city, list_head, NONE, 2)
            c._gba_set_next_city_080a8240(state, city, 0xFF)
            c._gba_city_put(state, city, 0x56, 0, 2)
        for officer in range(1, 0x191):
            for at, byte in enumerate(scenario_data.GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10):
                c._gba_a_put(state, officer, at, byte)
        for force in range(0x15):
            c._gba_force_put(state, force, 0x00, NONE, 2)
            c._gba_force_put(state, force, 0x02, 0xFF)
            c._gba_force_put(state, force, 0x04, 0, 2)
            state.memory[0x0201351D - c.EWRAM + force] = 0
        state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~0x10
        self.date(*date)

    def date(self, year: int, month: int) -> None:
        self.state.halves[0x0201345C - c.EWRAM >> 1] = year
        self.state.memory[0x0201345E - c.EWRAM] = month

    def person(self, key: int | None, force: int, city: int, role: int = 4) -> int:
        """A new officer with this key; the first one of a force has to be its ruler."""
        state = self.state
        self.used += 1
        officer = self.used
        c._gba_a_put(state, officer, 0x12, _profiles()[key] if key is not None else 460 - officer, 2)
        c._gba_a_put(state, officer, 0x08, 50)
        if role == 0:
            c._gba_store_ruler_080609e4(state, force, officer)
        c._gba_a_put(state, officer, 0x0A, force)
        c._gba_a_put(state, officer, 0x10, role, 2)
        c._gba_enter_city_08009924(state, city, officer)
        c._gba_a_put(state, officer, 0x10, role, 2)
        return officer

    def ruler(self, key: int | None, force: int, city: int, cities: Iterable[int] = (), human: bool = True, emperor: bool = False) -> int:
        officer = self.person(key, force, city, 0)
        for other in cities:
            if other != city:
                self.person(None, force, other)
        self.state.memory[0x0201351D - c.EWRAM + force] = int(human)
        if emperor:
            c._gba_force_flags_08060fc8(self.state, force, 0x40)
            c._gba_add_skills_080079a4(self.state, officer, 0x10000000)
        return officer

    def who(self, key: int) -> int:
        return c._gba_find_profile_key_0800a500(self.state, key)

    def field(self, city: int, offset: int, value: int | None = None) -> int:
        if value is not None:
            c._gba_set_city_field(self.state, city, offset, value)
        return c._gba_city_field(self.state, city, offset)

    def loyalty(self, key: int) -> int:
        return c._gba_loyalty_08006fc8(self.state, self.who(key))

    def waits(self, key: int) -> bool:
        return c._gba_officer_bit_080079cc(self.state, self.who(key), 0x0400) != 0


def _profiles() -> dict[int, int]:
    """The number of the profile that has a key."""
    if not _PROFILE_OF:
        table = csv_game_data.read_profile_table_082095c0()
        for number in range(len(table) // 36):
            _PROFILE_OF.setdefault(int.from_bytes(table[number * 36 + 0x14:number * 36 + 0x16], "little"), number)
    return _PROFILE_OF


_PROFILE_OF: dict[int, int] = {}


# ---- one try -------------------------------------------------------------------------------------------------------------------------
class Told(NamedTuple):
    messages: tuple[int, ...]
    asked: tuple[int, ...]


def _numbers(line: Any) -> list[int]:
    return [piece.key for piece in pieces_of(line) if isinstance(piece, Piece) and piece.kind == "message"]


def tell(board: Board, act: Callable[[Any], None], draws: Iterable[tuple[str, int, int]] = (), answers: Iterable[int] = ()) -> Told:
    """The messages of ``act``; it has to use up the draws and the answers. ``draws``: ``chance`` or ``number``, its bound, what comes."""
    state, left, given, asked = board.state, list(draws), list(answers), []

    def drawn(kind: str, bound: int) -> int:
        if not left or left[0][:2] != (kind, bound):
            raise AssertionError(f"the program asks for {kind}({bound}), the draws left are {left}")
        return left.pop(0)[2]

    def ask(detail: dict[str, Any]) -> int:
        asked.append(detail["cli_080b00d8"])
        return given.pop(0)

    state.gba_month_lines_08062ea0 = ()
    with (
        mock.patch.object(c, "_gba_chance_08071468", lambda _state, bound: drawn("chance", bound)),
        mock.patch.object(c, "_gba_rng_advance_08071500", lambda _state, bound: drawn("number", bound)),
        mock.patch.object(c, "_gba_result_delay_0807f768", lambda _state, _count: None),
        mock.patch.object(c, "_gba_show_080b1540", lambda *_args: None),
        c.gba_player_console(ask),
    ):
        act(state)
    _good(not left and not given, f"draws {left} and answers {given} are left")
    lines = state.gba_month_lines_08062ea0
    for line in lines:
        play_log.record_of(line, line.stamp)
    for question in asked:
        play_log.record_of(question, c._gba_line_stamp(state), True)
    _in_all_languages([*lines, *asked])
    return Told(tuple(number for line in lines for number in _numbers(line)), tuple(number for question in asked for number in _numbers(question)))


def _in_all_languages(lines: Iterable[Any]) -> None:
    before = localization.get_language()
    try:
        for language in localization.SUPPORTED_LANGUAGES:
            localization.set_language(language)
            for line in lines:
                _good(localization.rom_text(line).strip(), f"{str.__str__(line)!r} is empty in {language}")
    finally:
        localization.set_language(before)


def _good(right: object, words: str) -> None:
    if not right:
        raise AssertionError(words)


def _same(have: object, want: object, what: str) -> None:
    _good(have == want, f"{what}: {have}, not {want}")


MONTH = expansion_events.month_events_o2_6812


def _story(board: Board, messages: Iterable[int], draws: Iterable[tuple[str, int, int]] = (), answers: Iterable[int] = (), asked: Iterable[int] = ()) -> None:
    told = tell(board, MONTH, draws, answers)
    _same(told.messages, tuple(messages), "the sentences")
    _same(told.asked, tuple(asked), "the questions")


def _silent(boards: Iterable[tuple[str, Board]], draws: Iterable[tuple[str, int, int]] = ()) -> None:
    for why, board in boards:
        told = tell(board, MONTH, draws)
        _good(told == ((), ()), f"{why}: {told}")


# ---- the events of a month --------------------------------------------------------------------------------------------------------------
def _throne(key: int, number: int, date: tuple[int, int], cities: tuple[int, ...], council: tuple[int, ...], more: Callable[[Board], None]) -> Board:
    board = Board(number, date)
    board.ruler(key, 3, cities[0], cities)
    for one in council:
        board.person(one, 3, cities[0])
    more(board)
    return board


def _throne_case(key: int, number: int, date: tuple[int, int], cities: tuple[int, ...], council: tuple[int, ...], messages: tuple[int, ...],
                 more: Callable[[Board], None] = lambda board: None) -> None:
    def board(**changes: Any) -> Board:
        return _throne(**{"key": key, "number": number, "date": date, "cities": cities, "council": council, "more": more, **changes})

    one = board()
    ruler, other = one.who(key), one.who(council[0])
    _story(one, messages)
    _good(expansion_events._imperial(one.state, 3) and expansion_events._is_emperor(one.state, ruler), "he is no emperor")
    _same(c._gba_loyalty_08006fc8(one.state, other), 70, "the loyalty of his people")
    _silent([("he is emperor already", one)])
    _silent([("the wrong month", board(date=(date[0], date[1] + 1))), ("the scenario is too late", board(number=number + 1)),
             ("a city is missing", board(cities=cities[:-1])), ("an adviser is missing", board(council=council[1:]))])


def cao_pi() -> None:
    _throne_case(60, 4, (220, 10), (10, 12, 18), (194, 50, 48),
                 (35000, 35001, 35002, 35003, 35007, 35008, 35009, 35010, 35011, 35012, 35013, 35000, 35014, 35015, 35016, 35006))


def liu_bei() -> None:
    messages = (35000, 35017, 35018, 35003, 35019, 35020, 35021, 35022, 35023, 35004, 35005, 35006)
    _throne_case(35, 4, (221, 4), (40, 37), (44, 175, 57402), messages, lambda board: board.ruler(60, 4, 10, emperor=True) and None)
    _silent([("Cao Pi is no emperor", _throne(35, 4, (221, 4), (40, 37), (44, 175, 57402), lambda board: board.ruler(60, 4, 10) and None))])


def sun_quan() -> None:
    messages = (35000, 35001, 35002, 35003, 35024, 35025, 35026, 35027, 35004, 35005, 35006)
    _throne_case(63, 5, (229, 4), (32, 35), (101, 180, 116), messages, lambda board: board.ruler(None, 7, 1, emperor=True) and None)
    _silent([("nobody is emperor", _throne(63, 5, (229, 4), (32, 35), (101, 180, 116), lambda board: None))])


def yuan_shu() -> None:
    def seal(board: Board) -> None:
        c._gba_item_transfer_0805faf8(board.state, 23, board.who(31))

    messages = (35000, *range(35028, 35037), 35006)
    _throne_case(31, 2, (197, 1), (31, 20, 21), (61680, 64516, 154), messages, seal)
    _silent([("somebody else has the seal", _throne(31, 2, (197, 1), (31, 20, 21), (61680, 64516, 154), lambda board: None))])


def secret_letter() -> None:
    def board(date: tuple[int, int] = (200, 1), number: int = 3, human: bool = True, second: int = 12) -> Board:
        one = Board(number, date)
        lord = one.ruler(59, 2, 10, (10, second), human=False)
        friend = one.ruler(35, 5, 23, human=human)
        for officer, offset in ((lord, 0xF000), (friend, 0x0F00)):  # as ambitious, and as loyal to the house of Han, as can be
            wanted = bytes(one.state.gba_work_0201bb07_raw).index(15)
            profile = c._gba_a_half(one.state, officer, 0x12)
            _TRAITS[profile] = _TRAITS.get(profile, {}) | {offset: wanted}
        one.field(10, 0x12, 100)
        one.field(23, 0x12, 100)
        one.field(23, 0x16, 100)
        c._gba_store_relation_08060bfc(one.state, 2, 5, 10)
        return one

    plain = c._gba_trait_byte
    _TRAITS.clear()

    def trait(state: Any, officer: int, offset: int, mask: int, table: int) -> int:
        chosen = _TRAITS.get(c._gba_a_half(state, officer, 0x12), {}).get(mask) if offset == 0x1A else None
        return plain(state, officer, offset, mask, table) if chosen is None else state.memory[table - c.EWRAM + chosen]

    with mock.patch.object(c, "_gba_trait_byte", trait):
        one = board()
        _story(one, (35000, 35037, 35038, 35039, 35040, 35041), (("chance", 80, 0), ("number", 1, 0), ("chance", 25, 1), ("number", 11, 7)))
        _same((one.field(23, 0x12), one.field(23, 0x16)), (1100, 147), "gold and soldiers")
        _same(c.gba_force_relation_raw_08060b34(one.state, 2, 5), 25, "what the lord thinks")
        one = board()
        _story(one, (35000, 35037, 35038, 35039, 35040), (("chance", 80, 0), ("number", 1, 0), ("chance", 25, 0)))
        _same(one.field(23, 0x16), 100, "soldiers")
        one = board(human=False)
        _story(one, (35042,), (("chance", 80, 0), ("number", 1, 0)))
        _same(one.field(23, 0x12), 1100, "gold")
        _silent([("the chance", board())], (("chance", 80, 1),))
        _silent([("the month", board((200, 2))), ("the year", board((235, 1))), ("the scenario", board(number=5)), ("one capital only", board(second=13))])


_TRAITS: dict[int, dict[int, int]] = {}


def last_of_han() -> None:
    _story(Board(5, (234, 3)), (35066, 35067, 35068))
    _silent([("the month", Board(5, (234, 4))), ("the scenario", Board(6, (234, 3)))])


def bronze_sparrow() -> None:
    def board(date: tuple[int, int] = (207, 5), number: int = 3, human: bool = True, gold: int = 3000, zhi: bool = True, cities: tuple[int, ...] = (4, 5, 6)) -> Board:
        one = Board(number, date)
        one.ruler(59, 2, 6, cities, human=human)
        one.person(156, 2, 6)
        if zhi:
            one.person(47, 2, 6)
        one.field(6, 0x12, gold)
        return one

    begins = (35000, 35069, 35070, 35071, 35072, 35073, 35074)
    one = board()
    _story(one, (*begins, 35076, 35077), answers=(1,), asked=(35075,))
    _same(one.field(6, 0x12), 0, "gold")
    _silent([("he builds already", one)])
    before = [one.field(6, offset) for offset in (0x1B, 0x1C, 0x1E, 0x10)]
    one.date(210, 4)
    _story(one, (35078, 35079, 35080))
    after = [one.field(6, offset) for offset in (0x1B, 0x1C, 0x1E, 0x10)]
    _good(all(new > old for new, old in zip(after, before)), f"the city: {before}, then {after}")
    _silent([("the tower stands", one)])
    refused = board()
    _story(refused, (*begins, 35081, 35082), answers=(0,), asked=(35075,))
    _same((refused.field(6, 0x12), expansion_events._progress(refused.state) & 8), (3000, 0), "gold and the tower")
    for why, cao, message in (("he is dead", False, 35084), ("he has lost the city", True, 35083)):
        lost = Board(3, (208, 1))
        if cao:
            lost.ruler(59, 2, 5)
        expansion_events._set_progress(lost.state, 8, True)
        _story(lost, (message,))
        _good(not expansion_events._progress(lost.state) & 8, f"{why}: he still builds")
    _silent([("the year", board((206, 5))), ("the scenario", board(number=4)), ("a computer", board(human=False)), ("the gold", board(gold=2999)),
             ("Cao Zhi", board(zhi=False)), ("a city", board(cities=(5, 6)))])


def memorial() -> None:
    def board(date: tuple[int, int] = (227, 3), number: int = 5, wei: tuple[int, ...] = (12, 14), third: bool = True, father: bool = False, drill: int = 30, emperor: bool = True) -> Board:
        one = Board(number, date)
        one.ruler(71, 1, 40, (37, 38, 39, 40), emperor=emperor)
        one.person(44, 1, 40, 2)
        one.ruler(60, 2, 12, wei, human=False)
        if third:
            one.ruler(63, 3, 32, human=False)
        if father:
            one.person(35, 1, 40)
        one.field(38, 0x16, 101)
        one.field(38, 0x1F, 40)
        one.field(38, 0x20, drill)
        return one

    speech = (35085, 35086, 35087, 35088, 35089, 35090)
    one = board()
    _story(one, (*speech, 35092, 35093, 35094, 35095), answers=(1,), asked=(35091,))
    zhuge = one.who(44)
    _same((c._gba_officer_city_byte_08006dc8(one.state, zhuge), c._gba_advisor_080a8434(one.state, 38)), (38, zhuge), "Zhuge Liang")
    _same((one.field(38, 0x1F), one.field(38, 0x20)), (90, 80), "morale and drill")
    _story(board(), (*speech, 35096, 35097, 35098), answers=(0,), asked=(35091,))
    _silent([("the month", board((227, 4))), ("the scenario", board(number=6)), ("the cities of Wei", board(wei=(12,))), ("two forces", board(third=False)),
             ("Liu Bei lives", board(father=True)), ("the drill", board(drill=100)), ("he is no emperor", board(emperor=False))])


def tribute() -> None:
    def board(date: tuple[int, int] = (215, 7), number: int = 4, cities: int = 15, emperor: bool = True, liked: bool = False, posts: bool = True) -> Board:
        one = Board(number, date)
        one.ruler(59, 2, 12, (city for city in range(5, 5 + cities)), emperor=emperor)
        if posts:
            c._gba_set_advisor_080a8458(one.state, 12, one.person(156, 2, 12, 2))
            c._gba_set_general_080a8408(one.state, 12, one.person(197, 2, 12, 3))
        for tribe in range(0x15, 0x19):
            c._gba_store_relation_08060bfc(one.state, tribe, 2, 30 if liked or tribe == 0x18 else 0)
        for offset in (0x12, 0x14, 0x26):
            one.field(12, offset, 100)
        return one

    for gift, offset, times in ((0, 0x12, 20), (1, 0x14, 40), (2, 0x26, 1)):
        one = board()
        charm = c.gba_officer_metric_08006c64(one.state, one.who(59))
        _story(one, (35043, 35044, 35045, 35046, 35047, 35048, 35049 + gift), (("chance", 80, 0), ("number", 3, gift)))
        _same(one.field(12, offset), 100 + (charm + 50) * times, "the gift")
    _story(board(posts=False), (35043, 35044, 35047, 35048, 35049), (("chance", 80, 0), ("number", 3, 0)))
    _silent([("the chance", board())], (("chance", 80, 1),))
    _silent([("nobody comes", board(liked=True))], (("chance", 80, 0),))
    _silent([("the month", board((215, 8))), ("the scenario", board(number=7)), ("the cities", board(cities=14)), ("no emperor", board(emperor=False))])


def queen_of_wa() -> None:
    def board(date: tuple[int, int] = (239, 1), number: int = 6, city: int = 10, chamberlain: bool = True, emperor: bool = True) -> Board:
        one = Board(number, date)
        one.ruler(58, 2, city, emperor=emperor)
        c._gba_set_advisor_080a8458(one.state, city, one.person(48, 2, city, 2))
        if chamberlain:
            c._gba_set_general_080a8408(one.state, city, one.person(194, 2, city, 3))
        one.field(city, 0x12, 100)
        one.field(city, 0x1E, 40)
        return one

    for city in (10, 0):
        one = board(city=city)
        _story(one, range(35052, 35058))
        _same((one.field(city, 0x12), one.field(city, 0x1E)), (1100, 50), "gold and trust")
    _silent([("the month", board((239, 2))), ("the scenario", board(number=7)), ("the city", board(city=11)), ("no chamberlain", board(chamberlain=False)),
             ("no emperor", board(emperor=False))])


def island() -> None:
    def board(date: tuple[int, int] = (230, 1), number: int = 5, city: int = 32, people: int = 2999, chamberlain: bool = True) -> Board:
        one = Board(number, date)
        one.ruler(63, 3, city)
        if chamberlain:
            c._gba_set_general_080a8408(one.state, city, one.person(180, 3, city, 3))
        for offset, value in ((0x10, people), (0x16, 100), (0x1E, 40)):
            one.field(city, offset, value)
        return one

    begins = (35000, 35058, 35059, 35060)
    one = board()
    _story(one, (*begins, 35062, 35063, 35064), answers=(1,), asked=(35061,))
    _same((one.field(32, 0x10), one.field(32, 0x16), one.field(32, 0x1E)), (3199, 200, 37), "people, soldiers and trust")
    one = board()
    _story(one, (*begins, 35065), answers=(0,), asked=(35061,))
    _same((one.field(32, 0x10), one.field(32, 0x1E)), (2999, 43), "people and trust")
    _silent([("the month", board((230, 2))), ("the scenario", board(number=6)), ("the city", board(city=33)), ("many people", board(people=3000)),
             ("no chamberlain", board(chamberlain=False))])


def king_of_wei() -> None:
    def board(date: tuple[int, int] = (216, 5), number: int = 4, cities: int = 22, zhong: bool = True) -> Board:
        one = Board(number, date)
        one.ruler(59, 2, 12, range(3, 3 + cities))
        if zhong:
            one.person(197, 2, 12)
        for city in range(43):
            one.field(city, 0x1E, 40)
        return one

    begins = (35000, 35105, 35106)
    one = board()
    _story(one, (*begins, 35107, 35108, 35103), answers=(1,), asked=(35102,))
    _same((one.loyalty(197), one.field(3, 0x1E), one.field(24, 0x1E), one.field(30, 0x1E)), (60, 45, 45, 40), "loyalty and trust")
    one = board()
    _story(one, (*begins, 35109, 35104), answers=(0,), asked=(35102,))
    _same((one.loyalty(197), one.field(3, 0x1E)), (55, 40), "loyalty and trust")
    _silent([("the month", board((216, 6))), ("the scenario", board(number=5)), ("the cities", board(cities=21)), ("Zhong Yao", board(zhong=False))])


# ---- a new ruler -----------------------------------------------------------------------------------------------------------------------------
def _follows(board: Board, old: int, heir: int, draws: Iterable[tuple[str, int, int]] = (), lesson: int = 1) -> tuple[int, ...]:
    """The sentences when the heir follows; the first draw is the one of the lessons."""
    return tell(board, lambda state: expansion_events.new_ruler_o2_705c(state, 2, board.who(old), board.who(heir)), (("chance", 80, lesson), *draws)).messages


def _family(old: int, city: int, people: Iterable[tuple[int, int]], number: int = 3, human: bool = True, adviser: bool = False) -> Board:
    board = Board(number, (202, 5))
    board.ruler(old, 2, city, human=human)
    for key, home in people:
        board.person(key, 2, home)
    if adviser:
        c._gba_set_advisor_080a8458(board.state, city, board.person(156, 2, city, 2))
    return board


def lessons() -> None:
    board = _family(59, 6, ((60, 6),))
    old, heir = board.who(59), board.who(60)
    c._gba_a_put(board.state, old, 0x0C, 0x1000001F | 1 << 12 | 1 << 25, 4)
    c._gba_a_put(board.state, heir, 0x0C, 0x02, 4)
    near = c.gba_officer_profile_distance_080090ac(board.state, old, heir) < 26
    _good(near, "father and son are not of a like mind")
    draws = (("chance", 50, 1), ("chance", 50, 0), ("chance", 50, 1), ("chance", 50, 0), ("chance", 50, 1))
    _same(_follows(board, 59, 60, draws, lesson=0), (35099, 35100, 35101), "the sentences")
    _same(c._gba_a_word(board.state, heir, 0x0C), 0x02 | 0x01 | 0x08 | 1 << 12, "the skills")
    _same(_follows(board, 59, 60, (("chance", 50, 0),) * 2, lesson=0), (), "nothing learned")


def yuan() -> None:
    people = tuple((key, 5) for key in (33, 34, 95, 111, 78, 64860))
    board = _family(4, 5, people)
    _same(_follows(board, 4, 33), (35000, 38005, 38006, 38007, 35000, 38008, 38004, 38009), "the sentences")
    _same((board.waits(34), board.loyalty(64860), board.loyalty(78), board.loyalty(95)), (True, 0, 0, 50), "Yuan Tan and his friends")
    _same(_follows(_family(4, 5, people[:-1]), 4, 33), (), "without Xin Ping")
    _same(_follows(_family(4, 5, people, number=7), 4, 33), (), "in an imagined scenario")


def liu() -> None:
    people = ((192, 23), (86, 23), (64833, 23), (119, 25))
    board = _family(73, 23, people)
    _same(_follows(board, 73, 192), (35000, *range(38010, 38017)), "the sentences")
    _good(board.waits(119), "Liu Qi does not turn away")
    _same(_follows(_family(73, 23, (*people[:-1], (119, 23))), 73, 192), (), "Liu Qi in the same city")


def cao() -> None:
    sons = ((60, 6), (47, 6), (20, 6), (64806, 6))
    for heir, messages in (
        (47, (38021, 38022, 38023, 38004, 38018, 38019)), (20, (38024, 38020, 38025, 38004, 38018, 38019)), (64806, (38026, 38020, 38027, 38004)),
    ):
        for turns in (0, 1):
            board = _family(59, 6, sons, adviser=True)
            _same(_follows(board, 59, heir, (("chance", 50, turns),)), (35000, 38017, *messages), "the sentences")
            _same((board.loyalty(60), board.waits(60)), (25, bool(turns)), "Cao Pi")
        _same(_follows(_family(59, 6, sons), 59, heir), (), "without an adviser")
    _same(_follows(_family(59, 6, sons, adviser=True), 59, 60), (), "the eldest follows")


def doubts() -> None:
    people = ((60, 6), (156, 6))
    board = _family(59, 6, people)
    _same(_follows(board, 59, 156, (("chance", 75, 0),)), (38000, 38001, 38002, 38003), "the sentences")
    _good(board.waits(60), "the son does not turn away")
    _same(_follows(_family(59, 6, people), 59, 156, (("chance", 75, 1),)), (), "the chance")
    _same(_follows(_family(59, 6, ((156, 6), (197, 6))), 59, 156), (), "without a son")
    computer, fiction = _family(59, 6, people, human=False), _family(59, 6, people)
    fiction.state.runtime_flags_02013500 = fiction.state.runtime_flags_02013500 | 0x10
    for why, one in (("a computer", computer), ("the fictional mode", fiction)):
        told = tell(one, lambda state, one=one: expansion_events.new_ruler_o2_705c(state, 2, one.who(59), one.who(156)))
        _same(told, ((), ()), why)


# ---- what the player is asked ----------------------------------------------------------------------------------------------------------
MENU, ONE, MANY, AGREES = "player_menu_080c6478", "player_officer_080af800", "player_officers_080af768", "player_agrees_080b00d8"
AMOUNT, CITY, RULERS, SCENARIO = "player_amount_080b1064", "player_city_0801bbbc", "player_rulers_08088698", "player_scenario_08089f28"


class Answers:
    """The answers of the player in their order, each behind the kind of its question; ``asked`` keeps the questions."""

    def __init__(self, *answers: tuple[str, Any]) -> None:
        self.left, self.asked = list(answers), []

    def __call__(self, detail: dict[str, Any]) -> Any:
        _good(bool(self.left) and self.left[0][0] == detail["branch"], f"the program asks {detail['branch']}, the answers left are {self.left}")
        self.asked.append(detail)
        return self.left.pop(0)[1]


def _asked(state: Any, act: Callable[[], object], *answers: tuple[str, Any]) -> tuple[object, list[Any], list[dict[str, Any]]]:
    """What ``act`` returns, the lines it tells and the questions it asks; every answer has to be used."""
    ask, state.gba_month_lines_08062ea0 = Answers(*answers), ()
    with c.gba_player_console(ask):
        result = act()
    _good(not ask.left, f"the answers {ask.left} are left")
    lines = list(state.gba_month_lines_08062ea0)
    words = [word for detail in ask.asked for key, value in detail.items() if key.startswith(("cli", "title", "menu"))
             for word in (value if isinstance(value, (tuple, list)) else (value,)) if isinstance(word, str) and word.strip()]
    _in_all_languages([*lines, *words])
    return result, lines, ask.asked


def _in(line: Any, language: str) -> str:
    before = localization.get_language()
    try:
        localization.set_language(language)
        return localization.rom_text(line)
    finally:
        localization.set_language(before)


def _names(state: Any, officer: int) -> dict[str, str]:
    line = c._gba_officer_cli_name_08008034(state, officer)
    return {language: _in(line, language).strip() for language in expansion_data.LANGUAGES}


# ---- the people of 水滸傳 ----------------------------------------------------------------------------------------------------------------
_OUTLAWS = range(0x191 - 117, 0x191)


def _outlaws_begin(fiction: bool, all_of_them: bool) -> tuple[Any, list[Any]]:
    """The first scenario with 盧俊義 as a new ruler in the first free city, 宋江 and the next two under him."""
    state = cartridge_save.boot_state()
    start = (
        (SCENARIO, 0), (RULERS, 18), (MENU, 1), (ONE, 1), (AGREES, 1), (CITY, 0), (AGREES, 1), (AGREES, 1), (MANY, (0, 1, 2)), (AGREES, 1), (RULERS, 21),
        (MENU, 0), (MENU, int(fiction)), (MENU, int(not all_of_them)), (MENU, 0), (AGREES, 1))
    good, _lines, asked = _asked(state, lambda: new_game.new_game_08089820(state, True), *start)
    _same(good, True, "the game")
    _same(len(asked[0]["scenarios_08089f28"]), 9, "the scenarios")
    return state, asked


def outlaws() -> None:
    """They take the place of the registered people: who serves, who waits, who leaves; a save keeps them."""
    people = expansion_data.data().water_margin()
    serving = {_OUTLAWS[number]: 0 if number == 1 else 4 for number in range(4)}
    for fiction, all_of_them in ((False, True), (False, False), (True, True)):
        state, asked = _outlaws_begin(fiction, all_of_them)
        city = asked[5]["picker_rows_0801bbbc"][0]["city"]
        for officer, person in zip(_OUTLAWS, people, strict=True):
            role = serving.get(officer, 8 if all_of_them else 7)
            _same(c._gba_role_080071e0(state, officer), role, f"the office of {officer}")
            if officer in serving:
                _same((c._gba_officer_city_byte_08006dc8(state, officer), c._gba_officer_owner_force_08006f48(state, officer)), (city, 18), f"the place of {officer}")
            if role == 4:
                _same(c._gba_loyalty_08006fc8(state, officer), 100, f"the loyalty of {officer}")
            if role == 8:
                _good(c._gba_officer_city_byte_08006dc8(state, officer) < 0x2B, f"{officer} waits nowhere")
            profile = state.officer_at(officer).gba_profile_raw_record
            _same(profile[:0x18], person.profile[:0x18], f"who {officer} is")
            if not fiction:
                _same((profile, c._gba_age_08008a30(state, officer)), (person.profile, 0x59 - person.profile[0x19]), f"the abilities and the age of {officer}")
        for officer in (_OUTLAWS[0], _OUTLAWS[8], _OUTLAWS[-1]):
            _same(_names(state, officer), people[officer - _OUTLAWS[0]].names, f"the name of {officer}")
        if fiction:
            _good(any(state.officer_at(officer).gba_profile_raw_record != person.profile for officer, person in zip(_OUTLAWS, people)), "the invented game changes nobody")
        with tempfile.TemporaryDirectory() as folder:
            cartridge_save.insert(cartridge_save.Cartridge(Path(folder) / "one.sav"))
            try:
                state.gba_strategic_com_current_force_byte_0201069c = 18
                state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~0x7000 | 0x4000
                state.gba_word_020106a4 = 0x4000
                _same(cartridge_save.collect_08075214(state), None, "the save")
                other = cartridge_save.boot_state()
                _same(cartridge_save.read_main_0800085c(other), 0, "the load")
                cartridge_save.restore_080755cc(other)
            finally:
                cartridge_save.insert(None)
        _same(other.expansion, True, "the mode of the loaded game")
        for officer in _OUTLAWS:
            _same(other.officer_at(officer).gba_profile_raw_record, state.officer_at(officer).gba_profile_raw_record, f"{officer} in the loaded game")
        free = sum(c._gba_role_080071e0(state, officer) == 7 for officer in range(1, 0x191))
        state.halves[0x0201345C - c.EWRAM >> 1], state.memory[0x0201345E - c.EWRAM] = 190, 1
        state.halves[0x02013464 - c.EWRAM >> 1] = state.gba_half_02013a80  # nobody of the scenario comes
        c._gba_january_gate_0806a790(state)
        waiting = [officer for officer in _OUTLAWS if c._gba_role_080071e0(state, officer) == 8]
        _good(free > 0 and not waiting, f"{waiting} still wait in January")


def outlaws_leave() -> None:
    """When the only new ruler is taken back, the registered people come back; the cancel key leads out."""
    state = cartridge_save.boot_state()
    before = [bytes(state.officer_at(officer).gba_profile_raw_record) for officer in range(0x125, 0x191)]
    good, _lines, _questions = _asked(
        state, lambda: new_game.new_game_08089820(state, True),
        (SCENARIO, 0), (RULERS, 18), (MENU, 1), (ONE, 0), (AGREES, 1), (CITY, 0), (AGREES, 1), (AGREES, 0), (RULERS, 18), (RULERS, 19), (MENU, 0),
        (RULERS, 19), (MENU, NONE), (RULERS, NONE), (SCENARIO, NONE))
    _same(good, False, "the game")
    _same([bytes(state.officer_at(officer).gba_profile_raw_record) for officer in range(0x125, 0x191)], before, "the registered people")
    _same({c._gba_role_080071e0(state, officer) for officer in range(_OUTLAWS[0], 0x125)}, {7}, "the records before them")


# ---- the lives and the treasures ---------------------------------------------------------------------------------------------------------
def stories() -> None:
    """Whoever has a life shows it on his page, a treasure its story; without the expansion nothing changes."""
    on, off = (scenario_data.build_scenario(0, expansion) for expansion in (True, False))
    lives, seen = expansion_data.data().biographies(), 0
    for officer in range(1, 0x191):
        page, plain = (c._gba_info_dossier_payload_080c26a0(state, officer, 0)["cli_080c2b40"] for state in (on, off))
        life = lives.get(on.officer_at(officer).profile_number)
        seen += life is not None
        _same(str(page), str(plain) + ("" if life is None else "\n" + life["cht"]), f"the page of {officer}")
    _good(seen > 150, f"only {seen} people have a life")
    told = expansion_data.data()
    for slot in range(0x20):
        page, plain = (c._gba_treasure_window(state, slot) for state in (on, off))
        if slot == 31:
            _same(str(page), str(plain), "the last record")
            continue
        for language in expansion_data.LANGUAGES:
            _good(_in(page, language).endswith(told.message(expansion_data.TREASURES + slot, language)), f"the story of treasure {slot} in {language}")
        _good("\n" not in str(page)[len(str(plain)) + 1:len(str(plain)) + 2] and str(page).startswith(str(plain)), f"the window of treasure {slot}")


# ---- the files are changed -----------------------------------------------------------------------------------------------------------------
_FILE_ROWS = {0: 0, 1: 1, 3: 2, 2: 3, 4: 4, 5: 5, 9: 6, 0x0B: 7, 0x0E: 8, 0x0C: 9}  # a field at 0x08008B60, its row
_SKILLS, _DONE = 10, 11


def _one_officer(role: int, ability: Iterable[int], loyalty: int = 50) -> tuple[Board, int]:
    board = Board(3, (200, 1))
    board.ruler(59, 2, 6)
    for value in (60, 91):
        other = board.person(None, 2, 6)
        at = board.state.officer_at(other).changeable_profile_at()
        board.state.view[at + 0x1E:at + 0x23] = bytes((value,)) * 5
        if role in (2, 3):  # the best of these has the office in the city when he loses it
            c._gba_set_role_08007210(board.state, other, role)
    officer = board.person(None, 2, 6)
    at = board.state.officer_at(officer).changeable_profile_at()
    board.state.view[at + 0x1E:at + 0x23] = bytes(ability)
    c._gba_set_role_08007210(board.state, officer, role)
    c._gba_set_loyalty_08006fec(board.state, officer, loyalty)
    if role in (2, 3):
        board.field(6, 0x0C if role == 2 else 0x0E, officer)
    return board, officer


def _change(board: Board, officer: int, fields: dict[int, int], *more: tuple[str, Any]) -> tuple[int, ...]:
    """The messages that he says."""
    answers = [one for field, value in fields.items() for one in ((MENU, _FILE_ROWS[field]), (AMOUNT, value))]
    _result, lines, _questions = _asked(board.state, lambda: expansion_editing._person_o1_99ae(board.state, officer), *answers, *more, (MENU, _DONE))
    return tuple(number for line in lines for number in _numbers(line))


def changed_officers() -> None:
    """``o1_99AE``: which sentence, which office. The abilities stand in the order leadership, martial, intelligence, politics, charm."""
    cases: tuple[tuple[int, tuple[int, ...], tuple[int, ...], tuple[int, ...], int], ...] = (
        (4, (60,) * 5, (95,) * 5, (37000,), 4), (4, (60,) * 5, (95, 95, 95, 95, 94), (37001,), 4),
        (4, (60,) * 5, (60, 60, 90, 80, 60), (37001,), 4), (4, (60,) * 5, (60, 60, 90, 79, 60), (37006,), 4), (4, (60,) * 5, (60, 60, 89, 84, 60), (), 4),
        (4, (60,) * 5, (75, 75, 60, 60, 60), (37002,), 4), (4, (60,) * 5, (75, 74, 60, 60, 60), (), 4), (4, (60,) * 5, (60, 60, 60, 85, 60), (37003,), 4),
        (4, (69, 50, 60, 60, 60), (90, 50, 60, 60, 60), (37004,), 4), (4, (70, 50, 60, 60, 60), (90, 50, 60, 60, 60), (), 4),
        (4, (50, 69, 60, 60, 60), (50, 90, 60, 60, 60), (37005,), 4), (4, (60,) * 5, (60, 60, 60, 60, 90), (37007,), 4), (4, (60,) * 5, (60, 60, 60, 60, 89), (), 4),
        (4, (60,) * 5, (49,) * 5, (37008,), 4), (4, (60,) * 5, (49, 49, 49, 49, 50), (), 4),
        (2, (60, 60, 90, 80, 60), (60, 60, 89, 80, 60), (37009,), 4), (2, (60, 60, 90, 80, 60), (60, 60, 91, 80, 60), (), 2),
        (1, (75, 75, 60, 60, 60), (75, 74, 60, 60, 60), (37010,), 4), (3, (60, 60, 60, 85, 60), (60, 60, 60, 84, 60), (37011,), 4),
        (4, (90, 50, 60, 60, 60), (69, 50, 60, 60, 60), (37012,), 4), (4, (90, 50, 60, 60, 60), (70, 50, 60, 60, 60), (), 4),
        (4, (50, 90, 60, 60, 60), (50, 69, 60, 60, 60), (37013,), 4), (4, (60, 60, 60, 60, 90), (60, 60, 60, 60, 69), (37014,), 4),
    )
    for role, before, after, said, later in cases:
        board, officer = _one_officer(role, before)
        have = _change(board, officer, {field: value for field, (old, value) in enumerate(zip(before, after)) if old != value})
        what = f"office {role}, {before} becomes {after}"
        _same((have, c._gba_role_080071e0(board.state, officer)), (said, later), what)
        _same(tuple(board.state.officer_at(officer).gba_profile_raw_record[0x1E:0x23]), after, what)
        if role in (2, 3):
            _same(board.field(6, 0x0C if role == 2 else 0x0E), officer if later == role else officer - 1, f"{what}: who has the office in the city")
    board, officer = _one_officer(2, (60,) * 5)  # an adviser who never could: he goes without a word
    _same((_change(board, officer, {5: 70}), c._gba_role_080071e0(board.state, officer)), ((), 4), "the office goes")
    _same(c._gba_loyalty_08006fc8(board.state, officer), 70, "the loyalty")


def changed_characters() -> None:
    """Whatever the free mode shuffles, the game reads what the player has chosen; the skills; what a ruler has not; the cancel key."""
    for shuffled in (False, True):
        board, officer = _one_officer(4, (60,) * 5)
        if shuffled:
            for at, size in ((0x0201BA70, 0x97), (0x0201BB07, 0x10), (0x0201BB17, 8)):
                board.state.write(at, bytes((*range(1, size), 0)))
        chosen = {9: 149, 0x0B: 13, 0x0E: 6, 0x0C: 5}
        _same(_change(board, officer, chosen), (), "he says nothing")
        for field, value in chosen.items():
            _same(c._gba_officer_field_08008b60(board.state, officer, field), value, f"field {field:#x}")
        skills = [c._gba_officer_field_08008b60(board.state, officer, 0x12 + at) for at in range(24)]
        for at in range(24):
            _change(board, officer, {}, (MENU, _SKILLS), (MENU, at), (MENU, 24))
            skills[at] ^= 1
            _same([c._gba_officer_field_08008b60(board.state, officer, 0x12 + one) for one in range(24)], skills, f"skill {at}")
    before = bytes(board.state.memory)
    _asked(board.state, lambda: expansion_editing._person_o1_99ae(board.state, officer), (MENU, 0), (AMOUNT, 99), (MENU, NONE))
    _same(bytes(board.state.memory), before, "the cancel key")
    _result, _lines, asked = _asked(board.state, lambda: expansion_editing._person_o1_99ae(board.state, 1), (MENU, NONE))
    _same(asked[0]["closed_080c6478"], (_FILE_ROWS[5],), "what a ruler cannot change")


def changed_cities() -> None:
    """Every number up to its limit; a city without soldiers has neither training nor morale; the menu 機能."""
    board = Board(3, (200, 1))
    board.ruler(59, 2, 6)
    state = board.state
    fields = (0x10, 0x12, 0x14, 0x1E, 0x16, 0x19, 0x1A, 0x1B, 0x1C, 0x20, 0x1F, 0x22, 0x24, 0x28, 0x26, 0x2B, 0x2A)
    answers = [one for row in range(17) for one in ((MENU, row), (AMOUNT, 501 + row if row == 0 else 60 + row))]
    _result, _lines, asked = _asked(state, lambda: expansion_editing._city_o1_a2f0(state, 6), *answers, (MENU, 17))
    _same([board.field(6, field) for field in fields], [501, *range(61, 77)], "the numbers")
    limits = [(one["low_080b1064"], one["high_080b1064"]) for one in asked if one["branch"] == AMOUNT]
    _same(limits, [(500 if field == 0x10 else 0, c._gba_city_limit_080fa2bc(field)) for field in fields], "the limits")
    _result, lines, _questions = _asked(state, lambda: expansion_editing._city_o1_a2f0(state, 6), (MENU, 4), (AMOUNT, 0), (MENU, 9), (MENU, 10), (MENU, 17))
    _same(([board.field(6, field) for field in (0x16, 0x20, 0x1F)], [str(line) for line in lines]), ([0, 0, 0], ["兵士がいません"] * 2), "a city without soldiers")
    before = bytes(state.memory)
    _result, _lines, asked = _asked(state, lambda: expansion_editing.edit_o1_a3dc(state), (MENU, 1), (CITY, 6), (MENU, 0), (AMOUNT, 9000), (MENU, NONE), (CITY, 0xFF))
    _same((_result, bytes(state.memory), len(asked[1]["picker_rows_0801bbbc"])), (0, before, 0x2B), "the cancel key, and any city")
    rows = [system_menu.rows_080eae20(scenario_data.build_scenario(0, on)) for on in (False, True)]
    _same((len(rows[0]), rows[1][:-1]), (5, rows[0]), "the menu 機能")


# ---- the single combats of the title -------------------------------------------------------------------------------------------------------
def _hall(title: Any = None) -> Any:
    return expansion_duels.hall_o1_0512(title or cartridge_save.boot_state())


def hall() -> None:
    """The four hundred, and who takes the last places; the title keeps its memory."""
    title = cartridge_save.boot_state()
    for number in (0, 2):  # two registered people
        title.write(0x02019A74 + number * 0x24, expansion_data.data().water_margin()[number].profile)
    before = bytes(title.memory)
    for outlaw in (False, True):
        state = _hall(title)
        for officer, one in enumerate(expansion_data.data().duelists(), 1):
            profile = state.officer_at(officer).gba_profile_raw_record
            plain = csv_game_data.read_profile_table_082095c0()[one.profile * 0x24:(one.profile + 1) * 0x24]
            _same(profile, plain[:0x19] + bytes((one.birth,)) + plain[0x1A:0x1C] + one.traits.to_bytes(2, "little") + plain[0x1E:], f"the profile of {officer}")
            _same((c._gba_items_08007488(state, officer) if hasattr(c, "_gba_items_08007488") else one.items, c._gba_skills_080074f4(state, officer)),
                  (one.items, one.abilities), f"what {officer} has")
            _same(c._gba_age_08008a30(state, officer), 137 - one.birth, f"the age of {officer}")
        _result, _lines, asked = _asked(state, lambda: expansion_duels.single_combats_o6_5d18(state, title), (AGREES, int(outlaw)), (MENU, NONE))
        new = expansion_data.data().water_margin() if outlaw else tuple(expansion_data.data().water_margin()[at] for at in (0, 2))
        for officer, person in zip(range(400, 0, -1), new):
            _same((_names(state, officer)["ja"], c._gba_role_080071e0(state, officer), state.officer_at(officer).gba_profile_raw_record[0x1E:0x23]),
                  (person.names["ja"], 4, person.profile[0x1E:0x23]), f"the newcomer {officer}")
            _same((c._gba_age_08008a30(state, officer), c.gba_officer_any_item_0805f900(state, officer)), (0x59 - person.profile[0x19], 0), f"the newcomer {officer}")
        after = 400 - len(new)
        _same(state.officer_at(after).profile_number, expansion_data.data().duelists()[after - 1].profile, "who stays")
        _same(len(asked[1]["menu_080c6478"]), 2, "the menu")
    _same(bytes(title.memory), before, "the memory of the title")


def strengths() -> None:
    """``o6_2EE4``: 黃忠 gains by his age, 李逵 without a weapon; the cartridge knows only 呂布 and 趙雲."""
    state = _hall()
    expansion_duels._newcomers_o6_5a90(state, state, True)
    core = battle_contact._duel_fighter_core_08045c3c
    table = {c.gba_profile_value_080082ac(state, officer): officer for officer in range(1, 0x191)}
    for key, more in ((2, 0x10), (8, 7), (22, (137 - 48 - 60) // 5 + 1), (361, 0x0F), (0, 0)):
        officer = table[key]
        weapon = 0 if key in (2, 361) else c.gba_officer_effective_martial_08006af4(state, officer) - state.officer_at(officer).martial
        _same(core(state, officer)["base_combat"], state.officer_at(officer).martial + weapon + more, f"the strength of the one with the key {key}")
    board = Board(3, (237, 1))
    old = board.person(22, 2, 6)
    for on, more in ((True, 6), (False, 0)):
        board.state.expansion = on
        _same(core(board.state, old)["base_combat"], c.gba_officer_effective_martial_08006af4(board.state, old) + more, f"黃忠 in a game, {on}")


def combat() -> None:
    """``o6_36C8``: the stamina that is left, 0 for the loser alone; nobody dies, nobody is more than wounded; the winner's words."""
    state = _hall()
    fields = [at for at in range(0x1C) if at not in (0x08, 0x17)]
    results = set()
    for seed in range(40):
        state.gba_rng_seed_word_020111bc = seed
        first, second = 1 + seed * 7, 390 - seed * 5
        before = [[c._gba_b_byte(state, officer, at) for at in fields] for officer in (first, second)]
        with mock.patch.object(c, "_gba_result_delay_0807f768", lambda _state, _count: None):
            winner, lines, _questions = _asked(state, lambda: expansion_duels._fight_o6_36c8(state, first, second, True))
        left = [battle_records.stamina_0805b0b4(state, officer) for officer in (first, second)]
        results.add(winner in (first, second))
        _good(winner in (first, second, NONE), f"{winner} wins between {first} and {second}")
        beaten = [officer for officer, stamina in zip((first, second), left) if stamina == 0]
        _good(winner not in beaten, f"{winner} wins without stamina")
        _same([[c._gba_b_byte(state, officer, at) for at in fields] for officer in (first, second)], before, "whatever else is known of them")
        _good(all(c._gba_role_080071e0(state, officer) != 7 for officer in (first, second)), "somebody dies")
        said = [number for line in lines for number in _numbers(line) if number >= expansion_data.WINNERS]
        _good(set(said) <= {40000, 40001, 40002} and len(said) == (winner != NONE and bool(beaten)), f"the winner says {said}")
    _good(True in results, "nobody ever wins")
    table = {c.gba_profile_value_080082ac(state, officer): officer for officer in range(1, 0x191)}
    father, son = table[35], table[71]
    for winner, loser, chances, words in ((father, son, {30: True}, 40001), (father, son, {30: False}, 40000), (son, father, {20: True}, 40002),
                                          (son, father, {20: False}, 40000), (father, table[0], {}, 40000)):
        with mock.patch.object(expansion_combat.rng, "chance", lambda percent, chances=chances: chances[percent]):
            _same(expansion_combat.winner_o6_2e22(state, winner, loser), words, f"the words of {winner} to {loser}")


def _fights(state: Any, winner: Callable[[int, int], int], met: list[tuple[int, int]]) -> Any:
    def fight(_state: Any, first: int, second: int, rested: bool) -> int:
        met.append((first, second))
        return winner(first, second)

    return mock.patch.object(expansion_duels, "_fight_o6_36c8", fight)


def _no_swaps(numbers: Iterable[int] = ()) -> Any:
    """The named numbers first, then nothing but 0."""
    left = iter(numbers)
    return mock.patch.object(c, "_gba_rng_advance_08071500", lambda _state, _bound: next(left, 0))


def _listed(question: dict[str, Any], rows: Iterable[int]) -> list[int]:
    """The officers of the marked rows, in the order of the list on the screen."""
    return [row + 1 for row in question["order_080af594"] if row in rows]


def two_people() -> None:
    """The order of the list says who is the first; whoever is missing is drawn until he is somebody else."""
    state = _hall()
    for rows, draws, pair in (((9, 3), (), None), ((3, 9), (), None), ((3,), (3, 3, 8), (4, 9)), ((), (5, 5, 6), (6, 7))):
        met: list[tuple[int, int]] = []
        with _fights(state, lambda first, second: second, met), _no_swaps(draws):
            _result, _lines, asked = _asked(state, lambda: expansion_duels._two_people_o6_4826(state), (MANY, rows))
        _same(met, [pair or tuple(_listed(asked[0], rows))], f"the rows {rows}")


def _by_likeness(state: Any, chosen: list[int], best: int) -> list[int]:
    far = {officer: abs(c.gba_officer_effective_martial_08006af4(state, officer) - best) for officer in range(1, 0x191) if officer not in chosen}
    return sorted(far, key=lambda officer: (far[officer], officer))


def sixteen() -> None:
    """The four rounds; a draw is fought again; who fills the places; the three answers between the combats."""
    state, met = _hall(), []
    again = [NONE]
    with _fights(state, lambda first, second: again.pop() if again else first, met), _no_swaps():
        _result, _lines, asked = _asked(state, lambda: expansion_duels._sixteen_o6_4ea8(state), (MANY, tuple(range(16))), (MENU, 0), (MENU, 0), (MENU, 1))
    people = _listed(asked[0], range(16))
    want = [(people[0], people[1])] + [pair for step in (1, 2, 4, 8) for pair in zip(people[::2 * step], people[step::2 * step])]
    _same(met, want, "the combats")
    met.clear()
    with _fights(state, lambda first, second: first, met), _no_swaps():
        _asked(state, lambda: expansion_duels._sixteen_o6_4ea8(state), (MANY, tuple(range(16))), *([(MENU, 0)] * 15))
        _asked(state, lambda: expansion_duels._sixteen_o6_4ea8(state), (MANY, tuple(range(16))), (MENU, 0), (MENU, NONE), (AGREES, 0), (MENU, NONE), (AGREES, 1))
    _same(len(met), 16, "fifteen combats, and one before the end")
    met.clear()
    for rows, best in (((19, 4), None), ((), 90)):
        most = max((c.gba_officer_effective_martial_08006af4(state, row + 1) for row in rows), default=best)
        with _fights(state, lambda first, second: first, met), _no_swaps(() if rows else (best,)):
            _result, _lines, asked = _asked(state, lambda: expansion_duels._sixteen_o6_4ea8(state), (MANY, rows), (MENU, 1))
        chosen = _listed(asked[0], rows)
        _same([officer for pair in met[:8] for officer in pair], chosen + _by_likeness(state, chosen, most)[:16 - len(chosen)], f"the sixteen with {chosen}")
        met.clear()


def eight_teams() -> None:
    """Who stands where; the stamina that a combat leaves; the leaders once more when nobody can stand."""
    state = _hall()
    entered = ((MENU, 1), (MENU, 4), (ONE, 0), (MENU, 0), (ONE, 0), (MENU, NONE), (MENU, 8))  # the leader and the first one of the second team
    with _no_swaps():
        teams, _lines, _questions = _asked(state, lambda: expansion_duels._teams_o6_5468(state), *entered)
    chosen = [1, 2]
    best = max(c.gba_officer_effective_martial_08006af4(state, officer) for officer in chosen)
    others = iter(_by_likeness(state, chosen, best))
    _same(teams, [[2 if at == 5 else 1 if at == 9 else next(others) for at in range(team * 5, team * 5 + 5)] for team in range(8)], "the teams")
    _same(_asked(state, lambda: expansion_duels._teams_o6_5468(state), (MENU, NONE))[0], None, "the cancel key")
    met: list[tuple[int, int]] = []

    def match(ends: list[tuple[int, int]], one: list[int], two: list[int]) -> list[int]:
        """``ends``: the stamina of the two after each combat."""
        def fight(_state: Any, first: int, second: int, rested: bool) -> int:
            _same(rested, False, "they are rested")
            met.append((first, second))
            left = ends.pop(0)
            for officer, stamina in zip((first, second), left):
                battle_records.put(state, officer, 0x17, stamina, 1)
            return NONE if left[0] and left[1] or not any(left) else first if left[0] else second

        with mock.patch.object(expansion_duels, "_fight_o6_36c8", fight):
            won = _asked(state, lambda: expansion_duels._match_o6_555c(state, "決勝", one, two))[0]
        _same(ends, [], "the combats")
        return won

    one, two = [1, 2, 3, 4, 5], [6, 7, 8, 9, 10]
    _same(match([(40, 0), (0, 80), (90, 60), (70, 0), (50, 0), (30, 0), (10, 0)], one, two), one, "the first team wins")
    _same(met, [(1, 6), (1, 7), (2, 7), (2, 7), (2, 8), (2, 9), (2, 10)], "who fights whom")
    met.clear()
    _same(match([(0, 0)] * 5 + [(0, 20)], one, two), two, "the second leader wins")
    _same(met, [*zip(one, two), (5, 10)], "the leaders once more")
    met.clear()
    with mock.patch.object(expansion_duels, "_match_o6_555c", lambda _state, _title, first, second: met.append((first[4], second[4])) or second), _no_swaps():
        _asked(state, lambda: expansion_duels._eight_teams_o6_59de(state), (MENU, 8), *([(MENU, 0)] * 7))
    _same((len(met), met[4:]), (7, [(met[0][1], met[1][1]), (met[2][1], met[3][1]), (met[1][1], met[3][1])]), "the three rounds")


# ---- the messages, the switch ------------------------------------------------------------------------------------------------------------------
def every_message() -> None:
    """Every message of the new banks can be put together, in all languages, and the log knows it."""
    board = Board(3, (200, 1))
    board.ruler(59, 2, 6)
    lines = []
    for number in sorted({int(row["message"]) for row in expansion_data.data().messages()}):
        parts = sum(int(row["message"]) == number for row in expansion_data.data().messages())
        for part in range(parts):
            with mock.patch.object(c, "_gba_rng_advance_08071500", lambda _state, bound, part=part: min(part, bound - 1)):
                line = c._gba_visit_say_0807732c(board.state, number, [1, 1], 6)
            _same(_numbers(line), [number], "the message")
            lines.append(line)
            if number < expansion_data.TITLES:
                play_log._event(next(piece for piece in pieces_of(line) if isinstance(piece, Piece)))
    _in_all_languages(lines)


def scenarios() -> None:
    """The scenarios 7 to 9: their first month, their rulers with the number of their cities, who is emperor, and what the rules ask by the number."""
    for scenario, date, rulers, emperors, months in (
        (6, (189, 7), {"曹操": 40}, ["曹操"], 1), (7, (190, 6), {"曹操": 1, "劉備": 1, "孫堅": 1}, [], 1),
        (8, (225, 1), {"曹丕": 22, "劉禅": 4, "孫権": 10, "孟獲": 2, "徹里吉": 2}, ["曹丕"], 0),
    ):
        state = scenario_data.build_scenario(scenario, True)
        words = f"scenario {scenario + 1}"
        _same((state.current_year, state.current_month), date, f"{words}: the first month")
        heads = {force.id: c.gba_force_valid_word_080609b0(state, force.id) for force in state.forces if force.id < 21}
        named = {force: c._gba_officer_cli_name_08008034(state, head) for force, head in heads.items() if head != NONE}
        _same({name: len(state.get_force(force).cities) for force, name in named.items()}, rulers, f"{words}: the rulers")
        crowned = [officer for officer in range(1, 0x191) if c._gba_has_skill_08007518(state, officer, 0x10000000)]
        _same([c._gba_officer_cli_name_08008034(state, officer) for officer in crowned], emperors, f"{words}: the emperors")
        _same([named[force] for force in named if c._gba_force_half(state, force, 0x04) & 0x40], emperors, f"{words}: the empires")
        _same(c._gba_level_half_08070f40(state), months, f"{words}: the months since the beginning")
        # somebody of the last places stores the year of his birth from the first year of the scenario
        c._gba_a_put(state, 0x12D, 0x12, 0x400, 2)
        birth = state.officer_at(0x12D).gba_profile_raw_record[0x19]
        header = scenario_data.expansion_data.data().scenario(scenario).header
        _same(c._gba_age_08008a30(state, 0x12D), date[0] - int.from_bytes(header[:2], "little") + 0x59 - birth, f"{words}: an age")
        state.expansion = False
        _same(c._gba_level_half_08070f40(state), 0xFF, f"{words}: the cartridge does not know the number")


def switched_off() -> None:
    """Without the expansion the phases of a month and the succession do not come here."""
    for on in (False, True):
        state = scenario_data.build_scenario(2, on)
        calls: list[str] = []
        with mock.patch.object(expansion_events, "month_events_o2_6812", lambda _state: calls.append("month")), c.gba_player_console(lambda _detail: 0):
            c._gba_month_run_08062f38(state)
        _same(calls, ["month"] if on else [], "the events of the month")


PARTS = (
    ("Cao Pi becomes emperor", cao_pi), ("Liu Bei becomes emperor", liu_bei), ("Sun Quan becomes emperor", sun_quan), ("Yuan Shu becomes emperor", yuan_shu),
    ("the secret letter", secret_letter), ("the last emperor of Han", last_of_han), ("the Bronze Sparrow Tower", bronze_sparrow), ("the memorial", memorial),
    ("tribute", tribute), ("the queen of Wa", queen_of_wa), ("the island in the east", island), ("the King of Wei", king_of_wei),
    ("lessons for the heir", lessons), ("the sons of Yuan Shao", yuan), ("the sons of Liu Biao", liu), ("the sons of Cao Cao", cao), ("doubts about an heir", doubts),
    ("the people of the Water Margin", outlaws), ("they leave again", outlaws_leave), ("lives and treasures", stories),
    ("changed officers", changed_officers), ("changed characters", changed_characters), ("changed cities", changed_cities),
    ("the four hundred", hall), ("the strength of a fighter", strengths), ("a combat of the title", combat), ("two people", two_people),
    ("sixteen people", sixteen), ("eight teams", eight_teams),
    ("the three scenarios", scenarios), ("every message", every_message), ("the switch", switched_off),
)


if __name__ == "__main__":
    raise SystemExit(audit_result.parts("expansion_audit", PARTS))
