"""The single combats of the Power-Up Kit ``o6_5D18``: two people, a tournament of sixteen, or one of eight teams of five.

They have a memory of their own, in which four hundred people of all times live in the year 237, so that the title and a game know nothing
of them. The combats are those of the cartridge (``0x08046AD8``); who takes part, who meets whom and who goes on are rules of the Power-Up Kit.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from struct import Struct

from ..data import battle_contact, battle_records, csv_game_data, expansion_data, scenario_data
from ..data.battle_ending import _text_behind
from ..data.rom_rng import rng
from ..data.rom_text import form_text, join_texts, panel_text
from ..data.structures import FIRST_CUSTOM_PROFILE, WATER_MARGIN_PROFILES
from . import commands as c
from . import expansion_combat
from . import registered_officers as people
from .commands import GameState

NONE = 0xFFFF
NOBODY = '－－－－'
_TITLE = 0x08089C3C  # the title: the cartridge has no place for these questions
_EVERYBODY = range(1, 0x191)
_YEAR, _SCENARIO = 237, 1  # with the year 189 of the first scenario everybody's age is the year less +0x19 less 100
_PLACES, _VERSUS, _SIGNS = 0x081E4854, 0x081E48B0, 0x081E48B4  # 先鋒 to 大将, ＶＳ, ○ × ▲
_FIRST, _DRAW = 0, 2  # the last member of a team leads it
_LEADER = 4
_RECORD = Struct('<H2xIBBBxIHH')  # runtime-A: next, treasures, loyalty, city, force, abilities, office, profile
_SIXTEEN = ('予選', '準々決勝', '準決勝', '決勝')
_TEAMS = ('予選', '準決勝戦', '決勝')


# ---- the people -------------------------------------------------------------------------------------------------------
def hall_o1_0512(title: GameState) -> GameState:
    """A memory with the people of the tenth part of ``SNDATA.S4``: all in the first city, under the first of them."""
    state = scenario_data.power_on_0800020c()
    state.gba_rng_seed_word_020111bc = title.gba_rng_seed_word_020111bc
    state.gba_global_02013500_raw = csv_game_data.read_global_runtime_template_02013500()
    state.expansion = True
    state.write(0x02013505, bytes((_SCENARIO,)))
    state.halves[0x0201345C - 0x02000000 >> 1] = _YEAR
    for force in range(25):
        c._gba_force_put(state, force, 0x00, 1 if force == 0 else NONE, 2)
        c._gba_force_put(state, force, 0x02, 0 if force == 0 else 0xFF)
    for city in range(43):
        for offset in (0x02, 0x04, 0x06, 0x08, 0x0C, 0x0E):
            c._gba_city_put(state, city, offset, 1 if city == 0 and offset == 0x02 else NONE, 2)
        c._gba_city_put(state, city, 0x18, 0 if city == 0 else 0xFF, 1)
    scenario_data.apply_gba_scenario_random_setup_0808937c(state)  # not the invented game: nothing is drawn
    for officer, one in zip(_EVERYBODY, expansion_data.data().duelists(), strict=True):
        after = officer + 1 if officer < _EVERYBODY[-1] else NONE
        people._store_record_08008d28(state, officer, _RECORD.pack(after, one.items, 100, 0, 0, one.abilities, one.office, one.profile))
        profile = state.officer_at(officer).gba_profile_raw_record
        if (one.birth, one.traits) != (profile[0x19], int.from_bytes(profile[0x1C:0x1E], 'little')):
            at = state.officer_at(officer).changeable_profile_at()
            state.view[at + 0x19] = one.birth
            state.halves[at + 0x1C >> 1] = one.traits
        c._gba_fresh_unit_record_08008b34(state, officer)
    return state


def _newcomers_o6_5a90(state: GameState, title: GameState, water_margin: bool) -> None:
    """The people of 水滸傳, or those whom the player has registered, take the places of the last ones, the first of them the very last."""
    if water_margin:
        new = [(person.officer, WATER_MARGIN_PROFILES + number) for number, person in enumerate(expansion_data.data().water_margin())]
    else:
        state.gba_custom_profile_table_raw = title.gba_custom_profile_table_raw
        new = [(bytes(people._record_08008d58(title, officer)), FIRST_CUSTOM_PROFILE + number)
               for number, officer in enumerate(people.PEOPLE) if people._is_person(title, officer)]
    for officer, (record, profile) in zip(reversed(_EVERYBODY), new):
        people._store_record_08008d28(state, officer, people._record_08008d58(state, officer)[:4] + record[4:people._PROFILE] + profile.to_bytes(2, 'little'))
        for offset, value in ((0x08, 100), (0x09, 0), (0x0A, 0)):  # in the first city, under its ruler
            c._gba_a_put(state, officer, offset, value, 1)
        c._gba_set_items_080074d0(state, officer, 0)
        c._gba_a_put(state, officer, 0x10, c._gba_a_half(state, officer, 0x10) & 0xF0 | 4, 2)
        at = state.officer_at(officer).changeable_profile_at()
        state.view[at + 0x19] = state.view[at + 0x19] + _YEAR - 189 & 0xFF  # until now counted from the first year of a game


def _martial_r10de_85c8(state: GameState, officer: int) -> int:
    return c.gba_officer_effective_martial_08006af4(state, officer)


def _like_them(state: GameState, chosen: Sequence[int]) -> list[int]:
    """Everybody else: first those whose martial is nearest to the best of the chosen ones, or to a number drawn when there are none."""
    best = max(_martial_r10de_85c8(state, officer) for officer in chosen) if chosen else c._gba_rng_advance_08071500(state, 107)
    others = [officer for officer in _EVERYBODY if officer not in chosen]
    return sorted(others, key=lambda officer: abs(_martial_r10de_85c8(state, officer) - best))


def _mixed(state: GameState, row: list, times: int) -> list:
    for _ in range(times):
        one, two = (c._gba_rng_advance_08071500(state, len(row)) for _ in range(2))
        row[one], row[two] = row[two], row[one]
    return row


# ---- the words --------------------------------------------------------------------------------------------------------
def _name(state: GameState, officer: int) -> str:
    return NOBODY if officer == NONE else c._gba_officer_cli_name_08008034(state, officer)


def _place(place: int) -> str:
    return _text_behind(_PLACES + 4 * place)


def _show(state: GameState, lines: Iterable[str]) -> None:
    c._gba_keep_lines(state, [panel_text('duel_score', line) for line in lines])


def _pair(state: GameState, first: int, second: int, signs: tuple[int, int] | None = None) -> str:
    """The two of a combat; behind it with their signs."""
    row = [_name(state, first), _text_behind(_VERSUS), _name(state, second)]
    return join_texts(' ', row if signs is None else (_text_behind(_SIGNS + 4 * signs[0]), *row, _text_behind(_SIGNS + 4 * signs[1])))


def _signs(first: int, winner: int) -> tuple[int, int]:
    return (_DRAW, _DRAW) if winner == NONE else (0, 1) if winner == first else (1, 0)


def _choose(title: str, rows: Sequence[str]) -> int:
    return c._gba_player_menu_080c6478(panel_text('duel_question', title), rows, _TITLE)


def _goes_on_o6_489e() -> int:
    """0 the next combat, 1 all of them without a question, ``0xFFFF`` when the player breaks the tournament off."""
    while (row := _choose('次の試合', ('開始', '自動'))) == NONE:
        if c._gba_player_agrees_080b00d8(panel_text('duel_question', '勝ち抜き戦を中止しますか？'), _TITLE):
            break
    return row


# ---- a combat ---------------------------------------------------------------------------------------------------------
def _fight_o6_36c8(state: GameState, first: int, second: int, rested: bool) -> int:
    """The winner, or ``0xFFFF``. Two who are rested have all the stamina that their wounds allow, and take their sides by chance."""
    with rng.follow(state):
        if rested:
            _rest_o6_54e0(state, (second, first))
        return combat_o6_36c8(state, first, second, rng.chance(50) if rested else True)


def combat_o6_36c8(state: GameState, first: int, second: int, left: bool) -> int:
    """The combat itself; ``left`` is the side of the first one. Nobody dies or grows weary; the life that is left becomes the stamina, 0 only
    for the loser."""
    one, two = battle_contact._duel_build_fighters_08045cec(state, first, second, context_mode_0200fccc=expansion_combat.TITLE)
    if left:
        one, two = ({**fighter, 'direction': other['direction'], 'position': other['position']} for fighter, other in ((one, two), (two, one)))
    rng.rand(4)  # o6_3560: which picture stands behind them
    scene = battle_contact._DuelScene(state, one, two, expansion_combat.TITLE, 0)
    winner = battle_contact._duel_from_the_pictures_on(scene)
    for fighter in scene.fighters:  # o6_3152
        battle_records.put(state, fighter['officer_id'], 0x17, max(int(fighter['hp'] > 0), fighter['hp'] * 100 // 0xDC), 1)
    return NONE if winner == 0xFF else scene.fighters[winner]['officer_id']


def _rest_o6_54e0(state: GameState, officers: Iterable[int]) -> None:
    for officer in officers:
        battle_records.put(state, officer, 0x17, battle_records.fitness_08007e10(state, officer), 1)


def _two_people_o6_4826(state: GameState) -> None:
    """The player names up to two; whoever is missing is drawn."""
    rows = c._gba_player_officers_080af768(state, panel_text('duel_question', '誰が一騎討ちをしますか？'), _EVERYBODY, 2, _TITLE, can_be_none=True)
    if rows is None:
        return
    pair = [_EVERYBODY[row] for row in rows] or [_EVERYBODY[c._gba_rng_advance_08071500(state, len(_EVERYBODY))]]
    while len(pair) < 2:
        if (other := _EVERYBODY[c._gba_rng_advance_08071500(state, len(_EVERYBODY))]) != pair[0]:
            pair.append(other)
    first, second = pair
    _show(state, (_pair(state, first, second),))
    _show(state, (_pair(state, first, second, _signs(first, _fight_o6_36c8(state, first, second, True))),))


# ---- sixteen people ---------------------------------------------------------------------------------------------------
def _sixteen_o6_4ea8(state: GameState) -> None:
    rows = c._gba_player_officers_080af768(state, panel_text('duel_question', '誰を出場させますか？'), _EVERYBODY, 16, _TITLE, can_be_none=True)
    if rows is None:
        return
    chosen = [_EVERYBODY[row] for row in rows]
    left = _mixed(state, chosen + _like_them(state, chosen)[:16 - len(chosen)] if len(chosen) < 16 else chosen, 160)
    alone = False
    for title in _SIXTEEN:
        _show(state, (title, *(_pair(state, *left[at:at + 2]) for at in range(0, len(left), 2))))
        winners = []
        for at in range(0, len(left), 2):
            if not alone:
                if (row := _goes_on_o6_489e()) == NONE:
                    return
                alone = row == 1
            first, second = left[at:at + 2]
            _show(state, (join_texts(' ', (title, _pair(state, first, second))),))
            while (winner := _fight_o6_36c8(state, first, second, True)) == NONE:
                pass
            _show(state, (_pair(state, first, second, _signs(first, winner)),))
            winners.append(winner)
        left = winners
    _show(state, (form_text('優勝 %s') % _name(state, left[0]),))


# ---- eight teams ------------------------------------------------------------------------------------------------------
def _team_name(state: GameState, team: Sequence[int]) -> str:
    return form_text('%s軍団') % _name(state, team[_LEADER])


def _members(state: GameState, team: Sequence[int]) -> str:
    return join_texts(' ', [word for place, officer in enumerate(team) for word in (_place(place), _name(state, officer))])


def _enter_teams_r30be_646a(state: GameState, teams: list[list[int]]) -> bool:
    """The player puts whom he likes on the forty places; False for the cancel key."""
    while (row := _choose('団体戦登録表', [
            *(_members(state, team) for team in teams), '決定'])) != len(teams):
        if row == NONE:
            return False
        team = teams[row]
        while (place := _choose('団体戦登録表', [join_texts(' ', (_place(at), _name(state, officer))) for at, officer in enumerate(team)])) != NONE:
            free = [officer for officer in _EVERYBODY if not any(officer in others for others in teams)]
            if (picked := c._gba_player_officer_080af800(state, panel_text('duel_question', '誰を出場させますか？'), free, _TITLE, can_leave=True)) != NONE:
                team[place] = free[picked]
    return True


def _teams_o6_5468(state: GameState) -> list[list[int]] | None:
    teams = [[NONE] * 5 for _ in range(8)]
    if not _enter_teams_r30be_646a(state, teams):
        return None
    chosen = [officer for team in teams for officer in team if officer != NONE]
    if len(chosen) < 40:
        others = iter(_mixed(state, _like_them(state, chosen)[:40 - len(chosen)], 200))
        teams = [[next(others) if officer == NONE else officer for officer in team] for team in teams]
    return _mixed(state, teams, 80)


def _match_o6_555c(state: GameState, title: str, one: list[int], two: list[int]) -> list[int]:
    """The first of each team who can still stand fight, with the stamina they have left, until one team has nobody."""
    _rest_o6_54e0(state, (*one, *two))
    while True:
        ready = [next((officer for officer in team if battle_records.stamina_0805b0b4(state, officer)), NONE) for team in (one, two)]
        if ready == [NONE, NONE]:  # the leaders once more
            ready = [one[_LEADER], two[_LEADER]]
            _rest_o6_54e0(state, ready)
        if NONE in ready:
            return one if ready[1] == NONE else two
        first, second = ready
        _show(state, (join_texts(' ', (title, _team_name(state, one), _text_behind(_VERSUS), _team_name(state, two))), *(
            join_texts(' ', (_place(place), *(word for officer in pair for word in (_name(state, officer), str(battle_records.stamina_0805b0b4(state, officer))))))
            for place, pair in enumerate(zip(one, two)))))
        _show(state, (_pair(state, first, second),))
        while (winner := _fight_o6_36c8(state, first, second, False)) == NONE and battle_records.stamina_0805b0b4(state, first):
            pass
        _show(state, (_pair(state, first, second, _signs(first, winner)),))


def _eight_teams_o6_59de(state: GameState) -> None:
    left = _teams_o6_5468(state)
    if left is None:
        return
    alone = False
    for title in _TEAMS:
        _show(state, (title, *(join_texts(' ', (_team_name(state, team), _members(state, team))) for team in left)))
        winners = []
        for at in range(0, len(left), 2):
            if not alone:
                if (row := _goes_on_o6_489e()) == NONE:
                    return
                alone = row == 1
            winners.append(_match_o6_555c(state, title, *left[at:at + 2]))
            _show(state, (join_texts(' ', (_text_behind(_SIGNS), _team_name(state, winners[-1]))),))
        left = winners
    _show(state, (form_text('優勝 %s') % _team_name(state, left[0]), _members(state, left[0])))


# ---- the menu ---------------------------------------------------------------------------------------------------------
def single_combats_o6_5d18(state: GameState, title: GameState) -> None:
    """The menu, until the player goes back to the title. ``state`` is that of ``hall_o1_0512``.

    The Power-Up Kit asks for the people of 水滸傳 only when a key is held down on the way in.
    """
    _newcomers_o6_5a90(state, title, c._gba_player_agrees_080b00d8(panel_text('duel_question', '水滸伝の武将を使いますか？'), _TITLE) != 0)
    while (row := _choose('どれにしますか？', ('個人戦', '勝ち抜き戦'))) != NONE:
        for officer in _EVERYBODY:
            c._gba_set_wound_08007d8c(state, officer, 0)
        if row == 0:
            _two_people_o6_4826(state)
        elif (kind := _choose('どれにしますか？', ('個人戦', '団体戦'))) == 0:
            _sixteen_o6_4ea8(state)
        elif kind == 1:
            _eight_teams_o6_59de(state)
