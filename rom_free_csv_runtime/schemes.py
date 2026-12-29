"""The player's 策略 commands ``0x080A59C0``: 埋伏, 作敵, 駆虎, 流言, 焼討 and 諜報.

The schemes themselves are shared with the computer and with the adviser before a war; they stand in ``commands.py``.
諜報 against a city (``0x080A5204``) is the player's alone.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from ..data import rom_tables
from . import commands as c
from .commands import GameState

NONE = 0xFFFF


def _current_city(state: GameState) -> int:
    return state.gba_strategic_com_current_city_byte_020101b8


def _message(state: GameState, message: int, *officers: int) -> str:
    return c._gba_visit_say_0807732c(state, message, list(officers))


def _refuses(state: GameState, text: str) -> None:
    c._gba_month_show_080b1540(state, text, 0x15)


def _asks_city_080a2a5c(state: GameState, message: int, *, beside: bool = False) -> int:
    """``0x080A2A5C`` offers every foreign city at peace, ``0x080A2AB4`` only the neighbours; ``0xFF`` without one."""
    here = _current_city(state)
    if beside:
        c._gba_store_city_list_020109ca(state, c._gba_chosen_neighbors_080ac36c(state, 0x22, here))
    else:
        c._gba_selector_list_080ac238(state, 0x22, here)
    cities = c._gba_city_list_020109ca(state)
    if not cities:
        _refuses(state, c._gba_visit_text(0x080F8A24) % c._gba_visit_text(0x081E1A94))
        return 0xFF
    return c._gba_ask_player({
        'branch': 'player_city_0801bbbc', 'stop_addr': 0x080A2AFA if beside else 0x080A2A9A, 'next_native': 0x0801BBBC,
        'cli_0801bbbc': _message(state, message), 'picker_rows_0801bbbc': c._gba_city_rows_0801bbbc(cities),
    }) & 0xFF


def _asks_officer(state: GameState, message: int, officers: Iterable[int], stop_addr: int, *, again: bool = False) -> int:
    """The officer chosen from the list ``0x080AF800``, or ``0xFFFF``; ``again`` when the player comes back to the list."""
    listed = tuple(officers)
    row = c._gba_player_officer_080af800(state, _message(state, message), listed, stop_addr, can_leave=True, again=again)
    return NONE if row == NONE else listed[row]


def _able_0801abc0(state: GameState, kind: int) -> tuple[int, ...]:
    """The officers of the current city who can carry out the scheme; without one it says so."""
    checked = c._gba_personnel_precheck_0801abc0(state, _current_city(state), kind)
    if 'cli_080b1540' in checked:
        c._gba_keep_lines(state, (checked['cli_080b1540'],))
    return checked['candidate_ids_020106a8']


def _trusted_080a30d0(state: GameState) -> list[int]:
    """The idle officers of the current city, its governor left out, whose loyalty is above 94."""
    trusted = [
        officer for officer in c._gba_officers_from(state, c._gba_governor_080a827c(state, _current_city(state)))
        if c._gba_has_acted_08008e84(state, officer) == 0
        and c._gba_is_governor_08007b9c(state, officer) == 0
        and c._gba_loyalty_08006fc8(state, officer) > 0x5E
    ]
    c._gba_write_candidate_ids_020106a8(state, trusted)
    return trusted


def plant_mole_080a30d0(state: GameState, _able: tuple[int, ...]) -> int:
    """``0x080A30D0``: 埋伏."""
    trusted = _trusted_080a30d0(state)
    if not trusted:
        _refuses(state, c._gba_visit_text(0x080F8AC8))
        return 0
    c.gba_formation_cursor_reset_080ad4b0(state, 0)  # 0x080A319E
    again = False
    while True:
        city = _asks_city_080a2a5c(state, 0x138F)
        if city == 0xFF:
            return 0
        officer = _asks_officer(state, 0x1390, trusted, 0x080A3208, again=again)
        if officer != NONE:
            break
        again = True
    c._gba_month_show_080b1540(
        state, c._gba_visit_text(0x080F8AFC) % (c._gba_officer_cli_name_08008034(state, officer), c._gba_city_name_shift_jis_080aa960(city)), 0xFFFF,
    )
    head = c.gba_city_valid_word_080abcd4(state, city)
    if not c._gba_adviser_asks_080a2b14(state, 9, 0, city, officer, head):
        return 0
    return c._gba_plant_mole_080a3068(state, city, officer)


def betray_080a3b0c(state: GameState, _able: tuple[int, ...]) -> int:
    """``0x080A3B0C``: 作敵."""
    while True:
        city = _asks_city_080a2a5c(state, 0x138A, beside=True)
        if city == 0xFF:
            return 0
        if c._gba_city_selector_candidates_0800a7d0(state, 0x10, city, 0xFF, 0, 0) > 1:
            break
        _refuses(state, _message(state, 0x1398))
    garrison = c._gba_candidates_020106a8(state)
    again = False
    while True:
        target = _asks_officer(state, 0x138B, garrison, 0x080A3BB2, again=again)
        if target == NONE:
            return 0
        if target != c.gba_city_representative_officer_080abd14(state, city):
            break
        _refuses(state, _message(state, 0x1399))
        again = True
    officer = _asks_officer(state, 0x1395, _able_0801abc0(state, 0x16), 0x080A3C52)
    return 0 if officer == NONE else c._gba_betray_080a396c(state, city, officer, target)


def estrange_080a3718(state: GameState, able: tuple[int, ...]) -> int:
    """``0x080A3718``: 駆虎, which only a governor who is not the ruler can be talked into."""
    c.gba_formation_cursor_reset_080ad4b0(state, 0)  # 0x080A3720
    again = False
    while True:
        city = _asks_city_080a2a5c(state, 0x1393)
        if city == 0xFF:
            return 0
        governor = c.gba_city_representative_officer_080abd14(state, city)
        if governor == c.gba_city_valid_word_080abcd4(state, city):
            _refuses(state, _message(state, 0x1394))
            continue
        officer = _asks_officer(state, 0x1395, able, 0x080A37C6, again=again)
        if officer != NONE:
            return c._gba_estrange_080a3594(state, city, officer, governor)
        again = True


def rumor_080a4620(state: GameState, able: tuple[int, ...]) -> int:
    """``0x080A4620``: 流言 among the officers or the people."""
    city = _asks_city_080a2a5c(state, 0x138A)
    if city == 0xFF:
        return 0
    while True:
        row = c._gba_player_menu_080c6478('流言', c.GBA_MENU_WORDS_081F7234[0x1B], 0x080A4712)
        if row == NONE:
            return 0
        garrison = c._gba_city_selector_ids_0800a9e4(state, city, 0x10) if row == 0 else ()
        if len(garrison) != 1 or c._gba_is_ruler_08009040(state, garrison[0]) == 0:
            break
        _refuses(state, _message(state, 0x139B))
    officer = _asks_officer(state, 0x1389, able, 0x080A47F8)
    return 0 if officer == NONE else c._gba_spread_rumor_080a3e64(state, city, officer, row + 1, 0x0201CB12)


def _asks_city_and_row(state: GameState, message: int, title: str, rows: tuple[str, ...], stop_addr: int) -> tuple[int, int]:
    """A city and what to do there; the cancel key of the menu leads back to the city."""
    while True:
        city = _asks_city_080a2a5c(state, message)
        if city == 0xFF:
            return city, NONE
        row = c._gba_player_menu_080c6478(title, rows, stop_addr)
        if row != NONE:
            return city, row


def arson_080a4e4c(state: GameState, able: tuple[int, ...]) -> int:
    """``0x080A4E4C``: 焼討."""
    city, row = _asks_city_and_row(state, 0x138A, '焼討', c.GBA_MENU_WORDS_081F7234[0x1F], 0x080A4EF4)
    if row == NONE:
        return 0
    officer = _asks_officer(state, 0x1389, able, 0x080A4F5E)
    return 0 if officer == NONE else c._gba_arson_080a49c0(state, city, officer, row + 1)


def spy_080a5868(state: GameState, able: tuple[int, ...]) -> int:
    """``0x080A5868``: 諜報."""
    city, row = _asks_city_and_row(state, 0x139F, '諜報', c.GBA_MENU_WORDS_081F7234[0x18], 0x080A5910)
    if row == NONE:
        return 0
    officer = _asks_officer(state, 0x1389, able, 0x080A597A)
    return 0 if officer == NONE else steals_knowledge_080a5204(state, city, officer, row + 1)


def spy_chance_080a5048(state: GameState, city: int, officer: int) -> int:
    """``0x080A5048``: percent chance to bring the knowledge of ``city`` home."""
    head = c.gba_city_valid_word_080abcd4(state, city)
    governor = c.gba_city_representative_officer_080abd14(state, city)
    adviser = c._gba_advisor_080a8434(state, city)
    steward = c._gba_general_080a83e4(state, city)
    slot = c._gba_officer_slot(officer)
    gifted = c._gba_strategy_trait_08007578(state, slot)
    if adviser != NONE:
        guard = (c._gba_intel_0800b569(state, adviser) - 0x4B) * 2
    else:
        guard = (c._gba_intel_0800b569(state, head) + c._gba_politics_0800b591(state, governor)) // 4
    return c._gba_scheme_margin_080a29c8(
        (c._gba_intel_0800b569(state, officer) >> 2) + c._gba_politics_0800b591(state, officer) // 5 + (5 if gifted else 0),
        guard + c._gba_politics_0800b591(state, governor if steward == NONE else steward) // 5,
        c._gba_scheme_support_080a32fc(state, city),
    )


def steals_knowledge_080a5204(state: GameState, city: int, officer: int, kind: int) -> int:
    """``0x080A5204``: development (1), flood control (2), commerce (3) or technology (4) of ``city`` for the officer's own.

    0 when the player calls it off.
    """
    text = c._gba_visit_text

    def shows(address: int, *words: str | int, half: int = 0) -> None:
        c._gba_month_show_080b1540(state, text(address) % words, half)

    owner = c._gba_scheme_city_0201c448(state, city)
    chance = spy_chance_080a5048(state, city, officer)
    home = c._gba_officer_city_byte_08006dc8(state, officer)
    human = c._gba_human_officer_08009070(state, officer) != 0
    subject = text(rom_tables.u32(0x081F85F4 + (kind - 1) * 4))
    done = text(0x081E1B04)
    if human:
        head = c.gba_city_valid_word_080abcd4(state, city)
        title = text(0x080F8D78) % (c._gba_city_name_shift_jis_080aa960(city), subject) + '\n'
        if not c._gba_adviser_asks_080a2b14(state, 4, chance, city, officer, head, title=title):
            return 0
        c._gba_month_show_080b1540(state, _message(state, 0x13A1), 0xFFFF)
    learned = 0
    if c._gba_chance_08071468(state, chance) != 0:
        learned = 1
        if c._gba_chance_08071468(state, c.gba_officer_metric_08006c64(state, officer) >> 2) != 0:
            learned = 2
    if learned:
        ours, theirs = (c._gba_city_byte(state, place, 0x18 + kind) for place in (home, city))
        if ours > (0x31 if kind == 2 else 0x63):
            refused = 0x080F8DA4, (c._gba_city_name_shift_jis_080aa960(home),)
        elif ours >= theirs:
            refused = 0x080F8DC0, (c._gba_city_name_shift_jis_080aa960(home), done)
        else:
            refused = None
        if refused is None:
            if learned == 2:
                gain = c._gba_rng_advance_08071500(state, 5) + c.gba_profile_table_value_0800842c(state, officer) + 4
            else:
                gain = c._gba_rng_advance_08071500(state, 5) + 2
            if kind == 2:
                gain >>= 1
            if human and learned == 2:
                pair = 0x081F85D4 + (kind - 1) * 8
                shows(rom_tables.u32(pair), c._gba_city_name_shift_jis_080aa960(city), done, half=0xFFFF)
                shows(rom_tables.u32(pair + 4), c._gba_city_name_shift_jis_080aa960(home), gain, done)
            elif human:
                field = text(rom_tables.u32(0x081F8630 + (kind - 1) * 4))
                shows(0x081F8604, c._gba_city_name_shift_jis_080aa960(city), c._gba_city_name_shift_jis_080aa960(home), field, gain, done)
            c._gba_add_city_field(state, home, 0x18 + kind, gain)
        elif human:
            # 0x080A5540 breaks the line after at most 13 bytes; the sentence alone is longer without its names.
            _refuses(state, text(0x080F8D8C) % (c._gba_city_name_shift_jis_080aa960(city), subject) + text(refused[0]) % refused[1])
    else:
        ruler = c.gba_city_owner_force_080a8960(state, home)
        c._gba_add_relation_08060b68(state, owner, ruler, c._gba_rng_advance_08071500(state, 5) + 4)
        if human:
            _refuses(state, _message(state, 0x13A2, c.gba_city_valid_word_080abcd4(state, city)))
    c._gba_busy_08008eb0(state, officer)
    return 1


COMMANDS_081F8648: tuple[Callable[[GameState, tuple[int, ...]], int], ...] = (
    plant_mole_080a30d0, betray_080a3b0c, estrange_080a3718, rumor_080a4620, arson_080a4e4c, spy_080a5868,
)


def scheme_command_080a59c0(state: GameState, command: int) -> int:
    """``0x080A59C0``: one 策略 command; 1 when it uses up the officer it was given to."""
    if command > 5:
        return 0
    able = _able_0801abc0(state, rom_tables.read(0x081F8640, 6)[command])
    if not able:
        return 0
    result = COMMANDS_081F8648[command](state, able)
    return result
