"""The last row of 機能 in the expansion: the player changes the officers and the cities, ``o1_A3DC`` of the Power-Up Kit.

Nothing asks whose officer or city it is.  An officer says what he thinks of his new abilities (the messages 37000 to 37014), and loses an
office for which they do not suffice any more.  A number that the free mode shuffles (compatibility, ambition, courage) is stored so that the
game reads what the player has chosen; the Power-Up Kit stores it without the table of the shuffle, which only matters in that mode.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..data import expansion_data
from ..data.rom_text import form_text, panel_text, spoken_text
from ..data.structures import EWRAM
from . import commands as c
from .commands import GameState

NONE = 0xFFFF
_MENU = 0x080760F8  # 機能 itself: the cartridge has no place for these questions

_LEADERSHIP, _MARTIAL, _INTELLIGENCE, _POLITICS, _CHARM = _ABILITIES = range(5)
_LOYALTY, _COMPATIBILITY, _LONGEVITY, _AMBITION, _COURAGE = 0x05, 0x09, 0x0C, 0x0B, 0x0E
# The rows of the page: the number of the field at 0x08008B60, its name, its limits.
_PERSON = (
    (_LEADERSHIP, '統率', 1, 100), (_MARTIAL, '武力', 1, 100), (_POLITICS, '政治', 1, 100), (_INTELLIGENCE, '知力', 1, 100), (_CHARM, '魅力', 1, 100),
    (_LOYALTY, '忠誠', 0, 100), (_COMPATIBILITY, '相性', 1, 150), (_AMBITION, '野心', 0, 15), (_COURAGE, '勇猛', 0, 7), (_LONGEVITY, '寿命', 0, 7),
)
_PEOPLE, _SOLDIERS, _TRAINING, _MORALE = 0x10, 0x16, 0x20, 0x1F
_CITY = (
    (_PEOPLE, '人口'), (0x12, '金'), (0x14, '兵糧'), (0x1E, '民忠'), (_SOLDIERS, '兵士'), (0x19, '開発'), (0x1A, '治水'), (0x1B, '商業'), (0x1C, '技術'),
    (_TRAINING, '訓練'), (_MORALE, '士気'), (0x22, '弩'), (0x24, '強弩'), (0x28, '連弩'), (0x26, '軍馬'), (0x2B, '衝車'), (0x2A, '発石'),
)
_FEWEST_PEOPLE = 500


def edit_o1_a3dc(state: GameState) -> int:
    """One officer or one city after the other, until the player goes back; the turn goes on."""
    which = c._gba_player_menu_080c6478(panel_text('editing', 'どのファイルですか？'), ('武将ファイル', '都市ファイル'), _MENU)
    if which == 0:
        officers = [
            officer for officer in range(1, 0x191)
            if c._gba_role_080071e0(state, officer) not in (6, 7, 8) and c._gba_officer_bit_080079cc(state, officer, 0x0080) == 0
        ]
        while (row := c._gba_player_officer_080af800(state, panel_text('editing', 'どの武将ですか？'), officers, _MENU, can_leave=True)) != NONE:
            _person_o1_99ae(state, officers[row])
    elif which == 1:
        while (city := c._gba_ask_player({
            'branch': 'player_city_0801bbbc', 'stop_addr': _MENU, 'next_native': 0x0801BBBC,
            'cli_0801bbbc': panel_text('editing', 'どの都市ですか？'), 'picker_rows_0801bbbc': c._gba_city_rows_0801bbbc(tuple(range(0x2B))),
        }) & 0xFF) != 0xFF:
            _city_o1_a2f0(state, city)
    return 0


def _choose(title: str, rows: Sequence[str], closed: Sequence[int] = ()) -> int:
    """A row of the page; its last one is 決定."""
    return c._gba_player_menu_080c6478(title, (*rows, '決定'), _MENU, closed)


def _enter(name: str, low: int, high: int) -> int:
    return c._gba_player_amount_080b1064(panel_text('editing', form_text('%sを入力してください') % name), low, high, _MENU)


# ---- an officer -------------------------------------------------------------------------------------------------------
def _person_o1_99ae(state: GameState, officer: int) -> None:
    name = c._gba_officer_cli_name_08008034(state, officer)
    ability = state.officer_at(officer).gba_profile_raw_record[0x1E:0x23]  # without what his treasures add
    old = {field: ability[field] if field in _ABILITIES else c._gba_officer_field_08008b60(state, officer, field) for field, *_rest in _PERSON}
    values, skills = dict(old), c._gba_skills_080074f4(state, officer)
    ruler = c._gba_is_ruler_08009040(state, officer) != 0
    closed = [row for row, (field, *_rest) in enumerate(_PERSON) if ruler and field == _LOYALTY]
    while True:
        rows = [form_text('%s %s') % (word, '---' if at in closed else values[field]) for at, (field, word, _low, _high) in enumerate(_PERSON)]
        row = _choose(name, [*rows, '特技'], closed)
        if row == NONE:
            return
        if row == len(_PERSON) + 1:
            break
        if row == len(_PERSON):
            skills = _skills_o1_98fc(state, officer, skills)
            continue
        field, word, low, high = _PERSON[row]
        if (value := _enter(word, low, high)) != NONE:
            values[field] = value
    _store_r10de_942a(state, officer, old, values)
    c._gba_a_put(state, officer, 0x0C, skills, 4)
    words = _offices_and_words(state, officer, old, values)
    if words is not None:
        said = c._gba_visit_say_0807732c(state, expansion_data.EDITING + words, [officer])
        c._gba_keep_lines(state, (spoken_text(name, said),))
        c._gba_key_press_0807f7a0(state)


def _skills_o1_98fc(state: GameState, officer: int, skills: int) -> int:
    """The 24 skills, each of them there or not."""
    names = [one['name'] for one in c._gba_info_dossier_payload_080c26a0(state, officer, 1)['skills_080c24d8']]
    while True:
        row = _choose(panel_text('editing', '特技'), [form_text('%s %s') % (name, '有' if skills >> bit & 1 else '無') for name, bit in zip(names, c._GBA_SKILL_BITS_081E17E4, strict=True)])
        if row in (NONE, len(names)):
            return skills
        skills ^= 1 << c._GBA_SKILL_BITS_081E17E4[row]


def _store_r10de_942a(state: GameState, officer: int, old: dict[int, int], values: dict[int, int]) -> None:
    changed = {field: value for field, value in values.items() if value != old[field]}
    if _LOYALTY in changed:
        c._gba_set_loyalty_08006fec(state, officer, changed.pop(_LOYALTY))
    if _LONGEVITY in changed:
        c._gba_set_speech_08007ffc(state, officer, changed.pop(_LONGEVITY))
    if not changed:
        return
    at = state.officer_at(officer).changeable_profile_at()
    for field, value in changed.items():
        if field in _ABILITIES:
            state.memory[at + 0x1E + field] = value
        elif field == _COMPATIBILITY:
            state.memory[at + 0x18] = _place(state, 0x0201BA70, 0x97, value)
        else:
            offset, mask, table, size = (0x1A, 0xF000, 0x0201BB07, 0x10) if field == _AMBITION else (0x1C, 0x01C0, 0x0201BB17, 8)
            half = at + offset >> 1
            state.halves[half] = c._gba_insert_masked_half_08071414(state.halves[half], _place(state, table, size, value), mask)
    if c._gba_is_ruler_08009040(state, officer) != 0:  # as 0x0806A144
        c._gba_clear_force_flags_080ab1ac(state, c._gba_officer_owner_force_08006f48(state, officer), 0x20)


def _place(state: GameState, table: int, size: int, value: int) -> int:
    """The number for which the table, a shuffled row, gives the value."""
    return bytes(state.view[table - EWRAM:table - EWRAM + size]).index(value)


def _can_advise_o1_9938(ability: dict[int, int]) -> bool:
    return ability[_INTELLIGENCE] >= 90 and ability[_POLITICS] >= 80


def _can_command_o1_997c(ability: dict[int, int]) -> bool:
    return ability[_LEADERSHIP] + ability[_MARTIAL] >= 150


def _can_administer_o1_9962(ability: dict[int, int]) -> bool:
    return ability[_POLITICS] >= 85


def _offices_and_words(state: GameState, officer: int, old: dict[int, int], new: dict[int, int]) -> int | None:
    """What he says, 0 to 14, or None. The office goes also when only other numbers have changed; then he says nothing."""
    words = [
        all(new[field] >= 95 for field in _ABILITIES),
        _can_advise_o1_9938(new) and not _can_advise_o1_9938(old),
        _can_command_o1_997c(new) and not _can_command_o1_997c(old),
        _can_administer_o1_9962(new) and not _can_administer_o1_9962(old),
        *(old[field] <= 69 and new[field] >= 90 for field in (_LEADERSHIP, _MARTIAL, _INTELLIGENCE, _CHARM)),
    ]
    said = words.index(True) if True in words else None
    if all(new[field] < 50 for field in _ABILITIES):
        said = 8
    role, city = c._gba_role_080071e0(state, officer), c._gba_officer_city_byte_08006dc8(state, officer)
    for office, suffices, place, words_of_it in ((2, _can_advise_o1_9938, 0x0C, 9), (1, _can_command_o1_997c, None, 10), (3, _can_administer_o1_9962, 0x0E, 11)):
        if role != office or suffices(new):
            continue
        c._gba_set_role_08007210(state, officer, 4)
        if place is not None and city <= 0x2A and c._gba_city_field(state, city, place) == officer:
            c._gba_set_city_field(state, city, place, c._gba_best_office_08072fb8(state, city, office))
        said = words_of_it
    if said is None:
        fallen = [old[field] >= 90 and new[field] <= 69 for field in (_LEADERSHIP, _MARTIAL, _CHARM)]
        said = 12 + fallen.index(True) if True in fallen else None
    return said if any(old[field] != new[field] for field in _ABILITIES) else None


# ---- a city -----------------------------------------------------------------------------------------------------------
def _city_o1_a2f0(state: GameState, city: int) -> None:
    old = {field: c._gba_city_field(state, city, field) for field, _word in _CITY}
    values = dict(old)
    while True:
        row = _choose(c._gba_city_name_shift_jis_080aa960(city), [
            form_text('%s %d00' if field == _PEOPLE else '%s %d') % (word, values[field]) for field, word in _CITY])
        if row == NONE:
            return
        if row == len(_CITY):
            break
        field, word = _CITY[row]
        if field in (_TRAINING, _MORALE) and values[_SOLDIERS] == 0:
            c._gba_month_show_080b1540(state, panel_text('editing', '兵士がいません'), 0x15)
            continue
        value = _enter('人口（百人）' if field == _PEOPLE else word, _FEWEST_PEOPLE if field == _PEOPLE else 0, c._gba_city_limit_080fa2bc(field))
        if value == NONE:
            continue
        values[field] = value
        if values[_SOLDIERS] == 0:
            values[_TRAINING] = values[_MORALE] = 0
    for field, value in values.items():
        if value == old[field]:
            continue
        if field == _SOLDIERS:
            c._gba_set_city_soldiers_080a8748(state, city, value)
        else:
            c._gba_set_city_field(state, city, field, value)
