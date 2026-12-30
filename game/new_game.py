"""The first row of the title, ``0x08089820``: the scenario, the rulers with up to three new ones, the options, the start.

The work bytes ``0x0201C150..0x0201C18C`` belong to this page alone, ``_Setup`` is a view of them; the chosen options
``0x0201C190`` stay for the next game. The page of a menu and the city cursor are one question each.
"""

from __future__ import annotations

from ..data import cartridge_save, expansion_data, rom_tables, scenario_data
from ..data.rom_text import join_texts
from ..data.structures import EWRAM
from . import commands as c
from . import expansion_people as outlaws
from . import registered_officers as people
from .commands import GameState

NONE = 0xFFFF


class _Setup:
    """The rulers and officers the player has put together so far, in the memory."""

    def __init__(self, state: GameState) -> None:
        self.state = state
        self.base = state.gba_scenario_header_raw[4]
        self.rulers = state.halves[0x0201C152 - EWRAM >> 1:0x0201C158 - EWRAM >> 1]  # the number 1..8 of a new ruler
        self.cities = state.view[0x0201C16E - EWRAM:0x0201C171 - EWRAM]  # his city + 1
        self.officers = [state.view[at:at + 5] for at in range(0x0201C178 - EWRAM, 0x0201C187 - EWRAM, 5)]  # the numbers 1..100 of his officers
        self.new = self.taken = 0
        self.water_margin = False  # the new people are those of 水滸傳

    @property
    def candidates(self) -> range:
        """The officers of whom a new ruler is chosen; his number counts from the first of them."""
        return outlaws.WATER_MARGIN if self.water_margin else people.RULERS

    @property
    def followers(self) -> range:
        """The officers of whom his own are chosen, numbered in the same way."""
        return outlaws.WATER_MARGIN if self.water_margin else people.OFFICERS

    def ruler(self, place: int) -> int:
        return self.candidates.start - 1 + self.rulers[place]

    def follower(self, number: int) -> int:
        return self.followers.start - 1 + number

    @property
    def busy(self) -> set[int]:
        """Everybody who has a place already."""
        return {self.ruler(place) for place in range(3) if self.rulers[place]} | {self.follower(number) for officers in self.officers for number in officers if number}

    @property
    def new(self) -> int:
        """New rulers."""
        return self.state.gba_byte_0201c188

    @new.setter
    def new(self, count: int) -> None:
        self.state.gba_byte_0201c188 = count & 0xFF

    @property
    def taken(self) -> int:
        """Officers they have."""
        return self.state.gba_byte_0201c18a

    @taken.setter
    def taken(self, count: int) -> None:
        self.state.gba_byte_0201c18a = count & 0xFF

    @property
    def registered(self) -> int:
        return self.state.gba_byte_0201c189

    def is_human(self, force: int) -> bool:
        return c._gba_human_byte_0201351d(self.state, force) == 1

    def set_human(self, force: int, value: int) -> None:
        c._gba_write_human_byte_0201351d(self.state, force, value)

    def let_go_0808713c(self, place: int) -> None:
        """The officers of one new ruler are free again."""
        self.taken -= sum(1 for number in self.officers[place] if number)
        self.officers[place][:] = bytes(5)


# ---- the scenario ----------------------------------------------------------------------------------------------------
def _choose_scenario_08086f20(expansion: bool) -> int:
    """``0x08089F28``: 0..5, or ``0xFFFF`` for the cancel key; the expansion has three more."""
    titles = [people._pointed(0x081F7F24 + 4 * at).replace('[', '年').replace('\\', '月') for at in range(6)]  # as the small font draws them
    if expansion:
        for scenario in expansion_data.NEW_SCENARIOS:
            year, month = scenario_data.expansion_date(scenario)
            titles.append(f'{year}年{month:2}月 {scenario_data.expansion_title(scenario)}')
    return c._gba_ask_anything({
        'branch': 'player_scenario_08089f28', 'stop_addr': 0x0808A050, 'next_native': 0x080C6478,
        'title_08089f28': people._text(0x080F0B40), 'scenarios_08089f28': tuple(titles),
    })


def _forget_08089144(state: GameState) -> None:
    """The three places of new rulers are empty before the scenario is asked for."""
    state.write(0x0201C152, bytes(6))
    state.write(0x0201C16E, bytes(3))
    state.write(0x0201C178, bytes(15))


def new_game_08089820(state: GameState, expansion: bool = False) -> bool:
    """True when the game can start, False for the way back to the title.  Every chosen scenario is loaded into the memory that is there."""
    while True:
        _forget_08089144(state)
        scenario = _choose_scenario_08086f20(expansion)
        if scenario == NONE:
            return False
        cartridge_save.forget_progress(state)
        scenario_data.load_scenario_08086d6c(state, scenario, expansion)
        if set_up_080898a2(state):
            return True


def set_up_080898a2(state: GameState) -> bool:
    """``0x080898A2..0x08089AB2`` with a loaded scenario; False goes back to the choice of the scenario."""
    c.gba_bind_custom_profile_indices_080898ac(state)
    c.gba_count_registered_officers_080891e8(state)
    setup = _Setup(state)
    if not _choose_rulers_08088b0c(setup) or not _choose_options_08088c70(setup):
        setup.new = setup.taken = 0
        outlaws.take_people_o1_061c(setup, False)
        return False
    _start_080899b4(setup)
    return True


# ---- the rulers ------------------------------------------------------------------------------------------------------
def _choose_rulers_08088b0c(setup: _Setup) -> bool:
    """``0x08088698``: up to eight forces and up to three new rulers behind them; False for the cancel key."""
    state, base = setup.state, setup.base
    for force in range(base + 3):
        setup.set_human(force, 0)
    chosen = 0  # 0x0201C15D
    c._gba_store_current_city_020101b8(state, 0x0A)
    while True:
        rows = tuple({'force': force, 'name': _row_name_08088444(setup, force), 'chosen': setup.is_human(force)} for force in range(base + 3))
        answer = c._gba_ask_anything({
            'branch': 'player_rulers_08088698', 'stop_addr': 0x0808877E, 'next_native': 0x080C6478, 'rulers_08088698': rows,
        })
        if answer == NONE or answer == len(rows):  # the cancel key, or the ninth cell, 決定
            c._gba_store_current_city_020101b8(state, 0xFF)
            return answer != NONE
        force, place = answer, answer - base
        if setup.is_human(force):
            setup.set_human(force, 0)
            chosen -= 1
            if place >= 0:
                setup.new -= 1
                setup.rulers[place] = setup.cities[place] = 0
                setup.let_go_0808713c(place)
                if setup.new == 0:
                    outlaws.take_people_o1_061c(setup, False)
        elif chosen > 7 or chosen >= base + 3:
            people._say(state, c._gba_visit_render_0807738c(state, 0x1774))
        elif outlaws.cannot_be_chosen(state, place):
            people._say(state, 'このシナリオでは %sは選べません' % c._gba_force_name_08061ccc(state, force))
        elif _new_ruler_08087e3c(setup, place) if place >= 0 else _agrees_0808a560(state, force):
            setup.set_human(force, 1)
            chosen += 1


def _row_name_08088444(setup: _Setup, force: int) -> str:
    place = force - setup.base
    if place < 0:
        return c._gba_force_name_08061ccc(setup.state, force)
    if not setup.is_human(force):
        return people._pointed(0x081F7F8C + 4 * place)
    return c._gba_officer_cli_name_08008034(setup.state, setup.ruler(place))


def _agrees_0808a560(state: GameState, force: int) -> bool:
    """The ruler, his cities on the map and the one he lives in, よろしいですか？"""
    count = c._gba_selector_list_080ac238(state, 1, c._gba_first_city_08060a40(state, force))
    city = c._gba_force_city_08062344(state, force)
    return c._gba_ask_anything({
        'branch': 'player_agrees_080b00d8', 'stop_addr': 0x0808A74C, 'next_native': 0x080B0098, 'cli_080b00d8': people._text(0x080F0D84),
        'page_lines': (c._gba_force_name_08061ccc(state, force), people._text(0x080F0D80, c._gba_city_name_shift_jis_080aa960(city))),
        'cities_0801b9f8': tuple(state.gba_sortie_target_list_020109ca_raw[:count]),
    }) != 0


# ---- a new ruler -----------------------------------------------------------------------------------------------------
def _new_ruler_08087e3c(setup: _Setup, place: int) -> bool:
    """Who, where, and with whom; False when nobody can be or is chosen. The list holds none of the rulers who are chosen already (``0x08087F0C``)."""
    state = setup.state
    if state.expansion and setup.new == 0 and not outlaws.choose_people_o1_0988(setup):
        return False
    count = sum(1 for officer in setup.candidates if people._is_person(state, officer))
    if not _can_take_08087d94(setup, count):
        return False
    while True:
        number = outlaws.pick_ruler(setup) if setup.water_margin else people.pick_ruler_08087398(state, count, tuple(setup.rulers))
        if not 1 <= number <= count:
            return False
        if people._agrees_080b0138('', 1, 0x08087358, _page_080871c8(state, setup.candidates.start - 1 + number)):
            break
    setup.rulers[place] = number
    setup.cities[place] = _city_08087fda(setup) + 1
    if c._gba_player_agrees_080b00d8(c._gba_visit_render_0807738c(state, 0x177D), 0x080880E8):
        _officers_080880fe(setup, place)
    people._tick(state)
    setup.new += 1
    return True


def _can_take_08087d94(setup: _Setup, count: int) -> bool:
    text = 0x1775 if count == 0 else 0x1776 if count == setup.new else 0x1777 if setup.new == 3 else 0
    if text or count == 1:
        people._say(setup.state, c._gba_visit_render_0807738c(setup.state, text or 0x1778))
    return not text


def _page_080871c8(state: GameState, officer: int) -> tuple[str, ...]:
    profile = c._gba_profile_08006728(state, officer)
    woman = c._gba_is_woman_08008944(state, officer) != 0
    ability = profile[people._ABILITY:people._ABILITY + 5]
    return (
        join_texts(' ', (_reading(profile), c._gba_officer_cli_name_08008034(state, officer))).strip(),
        f'{people._text(0x080F0270, 0x59 - profile[people._BIRTH]).strip()} {people._pointed(0x081F7BF4 + 4 * woman)}',
        '  '.join(f'{word} {value}' for word, value in zip(people.ABILITIES_081F7B8C, ability, strict=True)),
    )


def _reading(profile: bytes) -> str:
    return bytes(profile[people._READING:people._FACE]).split(b'\0', 1)[0].decode('shift_jis', errors=c.GBA_TEXT_ERRORS).strip()


def _city_08087fda(setup: _Setup) -> int:
    """A city out of the list, which holds the ones without an owner that no other new ruler has."""
    state = setup.state
    while True:
        people._tick(state)
        city = _pick_city_08086f64(setup)
        if people._agrees_080b0138(people._text(0x080F03A8, c._gba_city_name_shift_jis_080aa960(city)), 0, 0x0808809E):
            return city


def _pick_city_08086f64(setup: _Setup) -> int:
    state = setup.state
    count = c._gba_selector_list_080ac238(state, 4, 0)
    work = state.view[0x020109CA - EWRAM:0x020109F6 - EWRAM]
    if setup.new:
        for taken in setup.cities:
            at = next((at for at in range(count) if work[at] + 1 == taken), None)
            if at is not None:
                work[at:count] = bytes(work[at + 1:count + 1])
                count -= 1
    city = 0xFF
    while city == 0xFF:  # the cancel key does nothing
        city = c._gba_ask_player({
            'branch': 'player_city_0801bbbc', 'stop_addr': 0x08087108, 'next_native': 0x0801BBBC,
            'cli_0801bbbc': c._gba_visit_render_0807738c(state, 0x1770), 'picker_rows_0801bbbc': c._gba_city_rows_0801bbbc(tuple(work[:count])),
        }) & 0xFF
    return city


def _officers_080880fe(setup: _Setup, place: int) -> None:
    """The officers of a new ruler, until the player is content or gives up."""
    state = setup.state
    while True:
        if setup.registered == 0 or setup.registered == setup.taken:
            people._say(state, c._gba_visit_render_0807738c(state, 0x177E if setup.registered == 0 else 0x177F))
            return
        chosen = _pick_officers_080875b0(setup, setup.ruler(place))
        if chosen:
            setup.officers[place][:len(chosen)] = bytes(chosen)  # 0x080874DC
            setup.taken += sum(1 for number in chosen if number)
        if _is_content_08087b6c(setup, place):
            return
        setup.let_go_0808713c(place)
        if not c._gba_player_agrees_080b00d8(c._gba_visit_render_0807738c(state, 0x1782), 0x080881EA):
            people._say(state, c._gba_visit_render_0807738c(state, 0x1783))
            return


def _pick_officers_080875b0(setup: _Setup, ruler: int) -> list[int]:
    """Up to five numbers: grown children come by themselves, others are picked; a refused minor leaves a 0 at the end."""
    state = setup.state
    key = c.gba_profile_value_080082ac(state, ruler)
    taken, first = setup.busy, setup.followers.start - 1
    children, others = [], []
    for officer in setup.followers[:setup.registered]:
        if officer in taken:
            continue
        child = c._gba_parent_key_080082d0(state, officer) == key and c._gba_age_08008a30(state, officer) > 14
        (children if child else others).append(officer)
    for officer in children:
        people._say(state, people._text(0x080F02D8, c._gba_officer_cli_name_08008034(state, officer)))
    rows: tuple[int, ...] = ()
    chosen: list[int] = []
    if len(children) < 5 and others:
        limit = min(5 - len(children), len(others))
        question = people._text(0x080F02F4, people._pointed(0x081F6E10 + 4 * limit))
        rows = c._gba_player_officers_080af768(state, question, others, limit, 0x0808796A) or ()
        for row in rows:
            if c._gba_age_08008a30(state, others[row]) > 14:
                chosen.append(others[row] - first)
            else:
                people._say(state, people._text(0x080F030C, c._gba_officer_cli_name_08008034(state, others[row])))
    chosen += [officer - first for officer in children]
    return chosen + [0] * (len(rows) + len(children) - len(chosen))


def _is_content_08087b6c(setup: _Setup, place: int) -> bool:
    state, ruler = setup.state, setup.ruler(place)
    names = [c._gba_officer_cli_name_08008034(state, setup.follower(number)) for number in setup.officers[place] if number]
    return c._gba_ask_anything({
        'branch': 'player_agrees_080b00d8', 'stop_addr': 0x08087D48, 'next_native': 0x080B00D8, 'cli_080b00d8': c._gba_visit_render_0807738c(state, 0x1772),
        'page_lines': (
            join_texts(' ', (_reading(c._gba_profile_08006728(state, ruler)), c._gba_officer_cli_name_08008034(state, ruler))).strip(),
            people._text(0x080F0370).strip(), join_texts('  ', names) or people._text(0x080F0380).strip(),
        ),
    }) != 0


# ---- the options -----------------------------------------------------------------------------------------------------
def _choose_options_08088c70(setup: _Setup) -> bool:
    """``0x0808A37C``: four questions, each of which leads back to the one before it, then all of it once more."""
    state = setup.state
    _apply_options_08088b7c(state)
    at = 0
    while at < 4:
        cell = people.choose_0808a8a0(
            people._pointed(0x080F0CD8 + 4 * at), people._pointed(0x080F0D0C + 4 * at), people._pointed(0x080F0D4C + 4 * at),
            True, rom_tables.u16(0x080F0D5C + 2 * at), 0x0808A9B4,
        )
        if at < 3:
            state.memory[0x0201C191 - EWRAM + at] = cell & 0xFF
        elif cell != NONE:  # 0x08070D0C, the two bits by 0x08070C64
            state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~0x600000 | cell * 2 << 21 & 0x600000
            c._gba_rebuild_force_summary_08061b4c(state)
        if cell == NONE and at == 0:
            return False
        at += -1 if cell == NONE else 1
    state.gba_byte_0201c150 = int(state.gba_option_bytes_0201c190[3] == 0)
    _apply_options_08088b7c(state)
    return _agrees_0808a084(setup)


def _apply_options_08088b7c(state: GameState) -> None:
    """The options as bits of ``0x02013500``: seen wars 8, the free mode 0x10, registered officers 0x80000."""
    flags = state.runtime_flags_02013500
    for at in range(1, 4):
        mask, second = rom_tables.u32(0x081F7F98 + 4 * at), state.gba_option_bytes_0201c190[at] != 0
        flags = flags | mask if second == (at == 2) else flags & ~mask
    state.runtime_flags_02013500 = flags


def scenario_title(state: GameState) -> str:
    """The title of the scenario without its date."""
    if state.scenario_id in expansion_data.NEW_SCENARIOS:
        return scenario_data.expansion_title(state.scenario_id)
    return people._text(rom_tables.u32(0x081F7F24 + 4 * state.scenario_id) + 8)


def _agrees_0808a084(setup: _Setup) -> bool:
    state, options = setup.state, setup.state.gba_option_bytes_0201c190
    title = scenario_title(state)
    names = [_row_name_08088444(setup, force) for force in range(setup.base + 3) if setup.is_human(force)]
    advanced = state.runtime_flags_02013500 & 0x600000 != 0
    words = ((0x080F0B88, 0x080F0B94, 0x080F0B9C, options[1]), (0x080F0BA4, 0x080F0BB0, 0x080F0BB8, options[2]),
             (0x080F0BC0, 0x080F0BCC, 0x080F0BD8, options[3]), (0x080F0BE4, 0x080F0BF0, 0x080F0BB8, advanced))
    return c._gba_ask_anything({
        'branch': 'player_agrees_080b00d8', 'stop_addr': 0x0808A33C, 'next_native': 0x080B0098, 'cli_080b00d8': people._text(0x080F0BF8),
        'page_lines': (
            people._text(0x080F0B70, title), join_texts(' ', (people._text(0x080F0B7C), join_texts('  ', names))).strip(),
            *(people._text(text, people._text(second if on else first)) for text, second, first, on in words),
        ),
    }) != 0


# ---- the start -------------------------------------------------------------------------------------------------------
def _start_080899b4(setup: _Setup) -> None:
    state = setup.state
    if setup.new:
        _found_new_rulers_08088e60(setup)
    else:
        people.set_roles(state, people.RULERS, 7)
    if setup.taken:
        _place_officers_08089014(setup)
        setup.taken = 0
    if setup.new:
        state.memory[0x02013460 - EWRAM] = (state.memory[0x02013460 - EWRAM] + setup.new) & 0xFF
    setup.new = 0
    if state.gba_byte_0201c150 == 1:
        (outlaws.appear_o1_2160 if setup.water_margin else c.gba_registered_officers_appear_0808924c)(state)
    else:
        waiting = [officer for officer in people.OFFICERS if c._gba_role_080071e0(state, officer) != 4]
        people.set_roles(state, waiting, 7)
    c.gba_status_clear_08089328(state)
    scenario_data.apply_gba_scenario_random_setup_0808937c(state)
    c._gba_rebuild_force_summary_08061b4c(state)
    c.gba_selector_refresh_080c1648(state)


def _found_new_rulers_08088e60(setup: _Setup) -> None:
    """A force, a city and good relations for every new ruler; the new rulers nobody took leave the game."""
    state = setup.state
    for place, number in enumerate(setup.rulers):
        if number == 0:
            continue
        ruler, city, force = setup.ruler(place), setup.cities[place] - 1, setup.base + place
        c._gba_set_owner_08006f7c(state, ruler, force)
        c._gba_found_force_0800a468(state, force, ruler)
        c._gba_enter_city_08009924(state, city, ruler)
        for other in range(setup.base + 3):
            c._gba_store_relation_08060bfc(state, force, other, 0x1E)
            c._gba_store_relation_08060bfc(state, other, force, 0x1E)
        setup.set_human(force, 1)
        _furnish_city_08088ca8(state, city, ruler)
        _begin_08008b34(state, ruler, setup.water_margin)
    unused = [ruler for ruler in people.RULERS if c._gba_role_080071e0(state, ruler) != 0]
    people.set_roles(state, unused, 7)


def _begin_08008b34(state: GameState, officer: int, water_margin: bool) -> None:
    """The runtime-B record, treasures, item and profile of an officer who enters the game; those of 水滸傳 have their profile already."""
    c._gba_fresh_unit_record_08008b34(state, officer)
    c._gba_set_items_080074d0(state, officer, 0)
    c._gba_clear_emperor_08007978(state, officer)
    if not water_margin:
        people._bind_08008e3c(state, officer, officer + 0xA9)


def _furnish_city_08088ca8(state: GameState, city: int, ruler: int) -> None:
    """The city of a new ruler begins with what his abilities give and with some luck."""
    mind, politics, charm = (get(state, ruler) for get in (
        c.gba_officer_effective_intelligence_08006bac, c.gba_officer_effective_politics_08006d3c, c.gba_officer_metric_08006c64,
    ))
    lead, martial = c.gba_officer_effective_leadership_080069d8(state, ruler), c.gba_officer_effective_martial_08006af4(state, ruler)
    for offset, amount in ((0x12, 0x32 * mind + 0x7D0), (0x14, 0x32 * politics + 0xFA0)):
        c._gba_add_city_field(state, city, offset, amount)
    c._gba_add_city_soldiers_080a87c4(state, city, lead + 0x32)
    for offset, value in ((0x1E, charm // 2 + 0x14), (0x20, martial // 2 + 0x14), (0x1F, 0x1E)):
        c._gba_set_city_field(state, city, offset, value)
    for offset in range(0x19, 0x1D):
        c._gba_add_city_field(state, city, offset, c._gba_rng_advance_08071500(state, 6) + 5)
    for offset, least in ((0x26, 0x1E), (0x22, 0x14), (0x24, 0x0A)):
        c._gba_set_city_field(state, city, offset, c._gba_rng_advance_08071500(state, 5) * 5 + least)


def _place_officers_08089014(setup: _Setup) -> None:
    state = setup.state
    for place, numbers in enumerate(setup.officers):
        for number in numbers:
            if number == 0:
                continue
            officer = setup.follower(number)
            c._gba_set_next_080068a4(state, officer, NONE)
            c._gba_clear_emperor_08007978(state, officer)
            c._gba_set_role_08007210(state, officer, 4)
            c._gba_enter_city_08009924(state, setup.cities[place] - 1, officer)
            c._gba_set_owner_08006f7c(state, officer, setup.base + place)
            c._gba_set_loyalty_08006fec(state, officer, 0x64)
            _begin_08008b34(state, officer, setup.water_margin)
