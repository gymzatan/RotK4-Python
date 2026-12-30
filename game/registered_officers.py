"""登録, the third row of the title: ``0x0808458C`` makes and changes the 8 new rulers ``0x125..0x12C`` and 100 new officers ``0x12D..0x190``.

The keyboard ``0x08086128``, the five ability numbers and the face strip ``0x0808FE3C`` are one question each; what their
cursors draw while they wait is not counted.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from ..data import cartridge_save, rom_tables
from ..data.rom_text import form_text, join_texts, panel_text, typed_text
from ..data.structures import EWRAM
from . import commands as c
from .commands import GameState

NONE = 0xFFFF
RULERS, OFFICERS = range(0x125, 0x12D), range(0x12D, 0x191)
PEOPLE = range(0x125, 0x191)
CLEAR_KEYS = 0x300  # L and R held together

# The words of the form are pictures (0x081F7B8C).
_FORM_081F7B8C = ('名前', '年齢', '性別', '能力', '顔', '血縁')
ABILITIES_081F7B8C = ('統率', '武力', '知力', '政治', '魅力')

# Offsets in the profile 0x0201BDD0 and the runtime record 0x0201BDBC.
_READING, _FACE, _PARENT, _HOBBY, _BIRTH, _FAMILY, _HIDDEN, _ABILITY = 9, 0x14, 0x16, 0x18, 0x19, 0x1A, 0x1C, 0x1E
_SKILLS, _ROLE, _PROFILE = 0x0C, 0x10, 0x12


def _text(address: int, *words: object) -> str:
    """A text of the ROM without the signs that change its colour."""
    text = c._gba_ruler_text(address)
    for sign in re.findall('\x1bC[0-9]', text):
        text = text.replace(sign, '')
    return text % words if words else text


def _pointed(address: int) -> str:
    return _text(rom_tables.u32(address))


def _say(state: GameState, text: str) -> None:
    """``0x080B156C`` and ``0x080B1590``: a sentence and its wait."""
    c._gba_keep_lines(state, (text,))
    c._gba_result_delay_0807f768(state, 3)


def _tick(state: GameState) -> None:
    """The one draw of ``0x0807F5F0``, ``0x0807F6E0`` and ``0x0807F67C``."""
    c._gba_rng_advance_08071500(state, 1)


def _agrees_080b0138(text: str, flag: int, stop: int, page: tuple[str, ...] = ()) -> bool:
    """``0x080B0138`` adds よろしいですか？, behind the text with ``flag`` and below it without. ``page`` is what stands beside it."""
    question = text + ('' if flag else '\n') + _text(0x081E1A64)
    return c._gba_ask_anything({
        'branch': 'player_agrees_080b00d8', 'stop_addr': stop, 'next_native': 0x080B00D8,
        'cli_080b00d8': question, 'page_lines': page,
    }) != 0


def choose_0808a8a0(text: str, first: str, second: str, can_leave: bool, start: int, stop: int) -> int:
    """``0x0808A8A0``: 0 or 1, or ``0xFFFF`` for the cancel key; without ``can_leave`` that key means the other cell than ``start``."""
    cell = c._gba_player_menu_080c6478(text, (first.strip(), second.strip()), stop)
    return cell if cell != NONE or can_leave else 1 - start


# ---- the keyboard ----------------------------------------------------------------------------------------------------
def _codes(address: int, count: int) -> tuple[bytes, ...]:
    raw = rom_tables.read(address, count * 2)
    return tuple(bytes((raw[at + 1], raw[at])) for at in range(0, count * 2, 2))


def _signs(code: bytes) -> set[str]:
    return {code.decode(codec, errors=c.GBA_TEXT_ERRORS) for codec in ('shift_jis', 'cp932')}


_LETTERS: dict[str, bytes] = {}


def name_letters_08086128() -> dict[str, bytes]:
    """Every sign of the name keyboard and its two bytes: what its pages, ``0x081F7D94`` to ``0x081F7D30``, take from the table ``0x081F584C``.

    No key opens page ``0x2E``, digits and Latin letters; ``0xEBF9``, the last of the table, lies behind the last page.
    """
    if not _LETTERS:
        pages = [page for number, page in enumerate(zip(_codes(0x081F7D94, 0x32), _codes(0x081F7D30, 0x32), strict=True)) if number != 0x2E]
        for code in _codes(0x081F584C, 0x7CA):
            if any(first <= code <= last for first, last in pages):
                _LETTERS.update(dict.fromkeys(_signs(code), code))
    return _LETTERS


def name_bytes_08086480(text: str) -> bytes | None:
    """The name as the keyboard writes it, one to four signs; None when it cannot be entered."""
    letters = name_letters_08086128()
    if not 1 <= len(text) <= 4 or any(sign not in letters for sign in text):
        return None
    return b''.join(letters[sign] for sign in text)


def reading_letters_08086898() -> dict[str, str]:
    """The signs on the keys (``0x081F7E5C``), the same in katakana, and the narrow ones (``0x081F7ED4``) the ROM writes for them."""
    narrow = rom_tables.read(0x081F7ED4, 60).decode('shift_jis')
    letters = dict(zip(narrow, narrow, strict=True))
    for code, sign in zip(_codes(0x081F7E5C, 60), narrow, strict=True):
        letters.update(dict.fromkeys(_signs(code) | {unicodedata.normalize('NFKC', sign)}, sign))
    letters.update({'\u3000': ' ', ' ': ' ', '\u3099': '\uff9e', '\u309a': '\uff9f'})
    return letters


def reading_bytes_08086898(text: str) -> bytes | None:
    """The reading as narrow katakana, at most ten signs (a voicing mark is one); nothing becomes a blank."""
    letters = reading_letters_08086898()
    signs = ''.join(unicodedata.normalize('NFD', sign) if sign not in letters else sign for sign in text)
    if len(signs) > 10 or any(sign not in letters for sign in signs):
        return None
    return ''.join(letters[sign] for sign in signs).encode('shift_jis') or b' '


def _enter_name_08086480(state: GameState) -> bytes | None:
    """``0x08086480``; None for the cancel key on an empty name."""
    for _ in range(3):
        _tick(state)
    while True:
        answer = c._gba_ask_anything({
            'branch': 'player_name_08086480', 'stop_addr': 0x08086480, 'next_native': 0x08086128,
            'cli_08086480': _text(0x080EFBDC, _text(0x081E1AD4)), 'can_leave': True,
        })
        name = None if answer == '' else name_bytes_08086480(str(answer))
        if answer != '' and name is None:
            raise ValueError(f'0x08086480 cannot write the name {answer!r}')
        if name is None or _agrees_080b0138(_text(0x080EFBEC), 1, 0x080866AA):
            break
    for _ in range(3):
        _tick(state)
    return name


def _enter_reading_08086898(state: GameState) -> bytes:
    for _ in range(3):
        _tick(state)
    while True:
        answer = c._gba_ask_anything({
            'branch': 'player_reading_08086898', 'stop_addr': 0x08086898, 'next_native': 0x08086128,
            'cli_08086898': _text(0x080EFC3C, _text(0x081E1AD4)), 'can_leave': False,
        })
        reading = reading_bytes_08086898(str(answer))
        if reading is None:
            raise ValueError(f'0x08086898 cannot write the reading {answer!r}')
        if _agrees_080b0138(_text(0x080EFBEC), 1, 0x08086AAC):
            break
    for _ in range(3):
        _tick(state)
    return reading


def _record_08008d58(state: GameState, officer: int) -> bytearray:
    return bytearray(state.read(0x02013A88 + (officer - 1) * 0x14, 0x14))


def _store_record_08008d28(state: GameState, officer: int, record: bytes) -> None:
    state.write(0x02013A88 + (officer - 1) * 0x14, record)


def _bind_08008e3c(state: GameState, officer: int, profile: int) -> None:
    c._gba_a_put(state, officer, _PROFILE, profile, 2)


def set_roles(state: GameState, officers: Iterable[int], role: int) -> None:
    """``0x08007210`` for one officer after the other."""
    for officer in officers:
        c._gba_set_role_08007210(state, officer, role)


def _profile_08008db4(state: GameState, officer: int) -> bytearray:
    at = (officer - 0x125) * 0x24
    return bytearray(state.gba_custom_profile_table_raw[at:at + 0x24])


def store_profile_08008d80(state: GameState, officer: int, profile: bytes) -> None:
    """``0x08008D80``: the custom profile of an officer ``0x125..0x190``, by his number and not by his profile index."""
    state.write(0x02019A74 + (officer - 0x125) * 0x24, profile)


def _is_person(state: GameState, officer: int) -> bool:
    return c._gba_profile_08006728(state, officer)[0x22] != 0


# ---- the form --------------------------------------------------------------------------------------------------------
def _cell(at: int, half: bool = False) -> property:
    """One number of the editor, a byte or a halfword of the memory."""
    if half:
        return property(
            lambda form: form.state.halves[at - EWRAM >> 1], lambda form, value: form.state.halves.__setitem__(at - EWRAM >> 1, value))
    return property(lambda form: form.state.view[at - EWRAM], lambda form, value: form.state.view.__setitem__(at - EWRAM, value))


class _Form:
    """The work of the editor ``0x0201BDBC..0x0201BE45`` in the memory. A record keeps the bytes behind a shorter name from the one before."""

    rulers, officers, changed = _cell(0x0201BE2C), _cell(0x0201BE2D), _cell(0x0201BE2E)
    officer, age, male = _cell(0x0201BE3C, True), _cell(0x0201BE40), _cell(0x0201BE44, True)

    def __init__(self, state: GameState) -> None:
        self.state = state
        self.record = state.view[0x0201BDBC - EWRAM:0x0201BDD0 - EWRAM]
        self.profile = state.view[0x0201BDD0 - EWRAM:0x0201BDF4 - EWRAM]

    def clear(self) -> None:
        """The start of ``0x0808458C``; the bytes +2, +3 and +0x0B of the record stay."""
        self.record[0:2] = self.record[_PROFILE:_PROFILE + 2] = b'\xff\xff'
        self.record[4:0x0B] = b'\0\0\0\0\x64\0\xff'
        self.record[_SKILLS:_SKILLS + 6] = bytes(6)
        self.profile[0] = self.profile[_READING] = 0
        self.profile[_FACE:_FACE + 0x0F] = b'\xff\xff\xff\xff' + bytes(0x0B)

    def half(self, at: int, value: int | None = None) -> int:
        if value is not None:
            self.profile[at:at + 2] = (value & NONE).to_bytes(2, 'little')
        return int.from_bytes(self.profile[at:at + 2], 'little')

    def write(self, at: int, text: bytes) -> None:
        """``0x0806AB70`` copies the text and its end, no more."""
        self.profile[at:at + len(text) + 1] = text + b'\0'

    @property
    def name(self) -> bytes:
        return bytes(self.profile[:_READING]).split(b'\0', 1)[0]

    def load(self, officer: int) -> None:
        self.profile[:], self.record[:] = _profile_08008db4(self.state, officer), _record_08008d58(self.state, officer)

    def store(self, officer: int, fresh: bool = False) -> None:
        _store_record_08008d28(self.state, officer, bytes(self.record))
        if fresh:
            _bind_08008e3c(self.state, officer, officer + 0xA9)
        store_profile_08008d80(self.state, officer, bytes(self.profile))

    def lines_08080434(self) -> tuple[str, ...]:
        """What the page shows of the person: name, age, sex, abilities and relatives."""
        reading = bytes(self.profile[_READING:_FACE]).split(b'\0', 1)[0]
        written = typed_text(self.name.decode('cp932', errors=c.GBA_TEXT_ERRORS))
        return (
            join_texts(' ', (reading.decode('shift_jis').strip(), written)).strip(),
            f'{_text(0x080EED94, self.age).strip()} {_pointed(0x081F7BF4 + (0 if self.male else 4))}',
            '  '.join(f'{word} {value}' for word, value in zip(ABILITIES_081F7B8C, self.profile[_ABILITY:_ABILITY + 5], strict=True)),
            form_text('%s %s') % (_FORM_081F7B8C[5], _relatives_0808007c(self)),
        )


def _relatives_0808007c(form: _Form) -> str:
    """``0x0808007C`` for an officer and ``0x08080170`` for a ruler: the parent, or the first child and whether there are more."""
    state, key, parent = form.state, form.half(_FACE), form.half(_PARENT)
    if form.officer in RULERS:
        key, parent = c.gba_profile_value_080082ac(state, form.officer), NONE
        among = range(0x12C, 0x12D + form.officers) if form.officers and key != NONE else ()
    else:
        among = [other for other in OFFICERS[:form.officers] if other != form.officer] if form.officers > 1 else ()
    if parent != NONE:
        found = c._gba_find_profile_key_0800a500(state, parent)
        return _text(0x080EED30) if found == NONE else _text(0x080EED28, c._gba_officer_cli_name_08008034(state, found))
    children = [other for other in among if c._gba_parent_key_080082d0(state, other) == key]
    if not children:
        return _text(0x080EED30)
    return _text(0x080EED48, c._gba_officer_cli_name_08008034(state, children[0])) + (f' {_text(0x080EED50)}' if len(children) > 1 else '')


def _set_name_08080d30(form: _Form) -> bool:
    name = _enter_name_08086480(form.state)
    if name is not None:
        form.write(0, name)
    return name is not None


def _set_reading_08080ce4(form: _Form) -> None:
    form.write(_READING, _enter_reading_08086898(form.state))


def _set_age(form: _Form, text: int, low: int) -> int:
    question, age = _text(text, _text(0x081E1AD4)), NONE
    while age == NONE:
        age = c._gba_player_amount_080b1064(question, low, 49, 0x080B1064)
    form.age, form.profile[_BIRTH] = age, 0x59 - age
    return age


def _ruler_age_08081f98(form: _Form) -> int:
    """The band of the age, which decides the abilities: up to 29, 39 or 49."""
    age = _set_age(form, 0x080EEFA0, 20)
    return 0 if age <= 29 else 1 if age <= 39 else 2


def _officer_age_0808397c(form: _Form) -> int:
    _set_age(form, 0x080EF260, 1)
    return 0


def _band_08080738(form: _Form) -> int:
    birth = form.profile[_BIRTH]
    form.age = (0x59 - birth) & 0xFF
    return 0 if 0x3C <= birth <= 0x58 else 1 if 0x32 <= birth <= 0x3B else 2


def _allowed(form: _Form, ruler: bool, apart: int) -> bool:
    """``0x08080950``: six rulers of one sex; ``0x08080A64``: 70 men and 30 women. ``apart`` is not counted, so there are never 100 others."""
    state = form.state
    women = [
        c._gba_is_woman_08008944(state, officer) != 0
        for officer in (RULERS if ruler else OFFICERS) if officer != apart and _is_person(state, officer)
    ]
    if (women.count(not form.male) <= 5 if ruler else women.count(False) <= 0x45 if form.male else women.count(True) <= 0x1D):
        return True
    _say(state, _text(0x081F7C04, _pointed(0x081F7BF4 + (0 if form.male else 4)), _pointed(0x081F7BFC if ruler else 0x081F7C00)))
    return False


def _sex_08080b98(form: _Form, ruler: bool, old: int, apart: int) -> int:
    """0 man, 1 woman. A sex that is full gives the other one to a new person and leaves an old one as he was."""
    cell = NONE
    while cell == NONE:
        cell = choose_0808a8a0(_text(0x080EEE88), _pointed(0x081F7BF4), _pointed(0x081F7BF8), True, 0, 0x08080BDC)
    form.male = 1 - cell
    if not _allowed(form, ruler, apart):
        form.male = 1 - form.male if old == 0xFF else 1 - old
    return 1 - form.male


# ---- abilities -------------------------------------------------------------------------------------------------------
def _ask_abilities(form: _Form, base: tuple[int, ...], points: int, most: int, stop: int) -> None:
    """The points spread over the five abilities; the ROM ends when none is left and the player agrees."""
    now = base
    while True:
        answer = tuple(c._gba_ask_anything({
            'branch': 'player_abilities', 'stop_addr': stop, 'next_native': 0x080010CC,
            'cli_080eef38': _text(0x080EEF38, _text(0x081E1AD4)), 'names': ABILITIES_081F7B8C,
            'base': base, 'now': now, 'points': points, 'most': most,
        }))
        if len(answer) != 5 or any(not low <= value <= most for low, value in zip(base, answer)) or sum(answer) != sum(base) + points:
            raise ValueError(f'0x{stop:08X} cannot spread {points} points over {base} as {answer}')
        now = answer
        if _agrees_080b0138(_text(0x080EEF58), 1, stop):
            break
    form.profile[_ABILITY:_ABILITY + 5] = bytes(now)


def _ruler_abilities_08081534(form: _Form, sex: int, band: int) -> None:
    base = rom_tables.read(0x081F7C38, 6)
    _ask_abilities(form, (base[band] - 5 * sex,) * 5, base[3 + band] + 0x14 * sex, 100, 0x08081534)


def _is_hero_0806ab30(form: _Form) -> bool:
    """The name is 主人公 or its beginning."""
    return c._gba_ruler_text(0x080EEED4).encode('shift_jis').startswith(form.name)


def _officer_abilities_08082e94(form: _Form) -> None:
    state, points = form.state, 0x46 + (0x1D if _is_hero_0806ab30(form) else 0)
    while True:
        rolled = tuple(c._gba_rng_advance_08071500(state, 0x3D) + 10 for _ in range(5))
        if not 250 <= sum(rolled) <= 300:
            continue
        if c._gba_ask_anything({
            'branch': 'player_agrees_080b00d8', 'stop_addr': 0x0808305C, 'next_native': 0x080B00D8,
            'cli_080b00d8': _text(0x080EEF58) + _text(0x081E1A64),
            'page_lines': ('  '.join(f'{word} {value}' for word, value in zip(ABILITIES_081F7B8C, rolled)) + f'  {_text(0x080EEF48).strip()}{points}',),
        }) != 0:
            break
    _ask_abilities(form, rolled, points, 99, 0x08082E94)


# ---- hidden traits ---------------------------------------------------------------------------------------------------
def _skill_bit_08080d7c(skill: int) -> int:
    return 1 << (skill if skill <= 8 else skill + 3)


def _held_08080de8(skills: int, mask: int) -> int:
    return sum(1 for skill in range(0x18) if skills & mask & _skill_bit_08080d7c(skill))


def _some_skill(state: GameState, skills: int, mask: int, first: int, count: int, most: int) -> int | None:
    """``0x08080E4C``, ``0x08080EE0`` and ``0x08080F74``: one more draw than skills held, the first new one counts."""
    held = _held_08080de8(skills, mask)
    if held >= most:
        return None
    for _ in range(held + 1):
        skill = c._gba_rng_advance_08071500(state, count) + first
        if not skills & _skill_bit_08080d7c(skill):
            return skill
    return None


def _high_skill_08081008(state: GameState, ruler: bool, skills: int) -> int | None:
    tries, open_ = _held_08080de8(skills, 0x7FF0000) + 1, True
    if tries > 0x0B:
        return None
    while tries:
        skill = c._gba_rng_advance_08071500(state, 0x0B) + 0x0D
        if skill == 0x14 and (ruler or open_ and c._gba_chance_08071468(state, 0x5F) != 0):
            open_ = False
            continue
        if not skills & _skill_bit_08080d7c(skill):
            return skill
        tries -= 1
    return None


def _skills_080810e0(form: _Form, ruler: bool) -> int:
    """The skills of a new person, taken in turn from five groups; a ruler has none of the first group and no skill ``0x14``."""
    state = form.state
    if ruler:
        left = c._gba_rng_advance_08071500(state, 3) + 3
    else:
        left = c._gba_rng_advance_08071500(state, 5) + 4
        if c._gba_chance_08071468(state, 1) != 0:  # a sound tells of it
            if c._gba_chance_08071468(state, 0x0A) != 0:
                left = 0x0C
            _tick(state)
    if _is_hero_0806ab30(form) and not ruler:
        left += 3
    skills = turn = 0
    while left:
        group, turn = turn % 5, (turn + 1) & 0xFF
        if group == 0:
            skill = None if ruler else _some_skill(state, skills, 0x0F, 0, 4, 4)
        elif group == 2:
            skill = _some_skill(state, skills, 0xF000, 9, 4, 4)
        elif group == 3:
            skill = _some_skill(state, skills, 0x1F0, 4, 5, 5)
        else:
            skill = _high_skill_08081008(state, ruler, skills)
        if skill is not None:
            left -= 1
            skills |= _skill_bit_08080d7c(skill)
    return skills


def _set_hobby(form: _Form) -> None:
    form.profile[_HOBBY] = (form.profile[_ABILITY + 1] + form.profile[_ABILITY + 2]) % 0x96 + 1


def _ruler_traits_08081280(form: _Form, sex: int) -> None:
    state = form.state
    high, low, role = c._gba_rng_advance_08071500(state, 0x10), c._gba_rng_advance_08071500(state, 0x10), c._gba_rng_advance_08071500(state, 3) + 5
    hidden = [c._gba_rng_advance_08071500(state, 8) for _ in range(3)]
    _set_hobby(form)
    form.half(_FAMILY, form.rulers + 0x5B + (low << 8) + (high << 12))
    form.half(_HIDDEN, (hidden[0] << 3) + (hidden[1] << 6) + (hidden[2] << 9) + (sex << 12))
    form.record[_SKILLS:_SKILLS + 4] = _skills_080810e0(form, True).to_bytes(4, 'little')
    form.record[_ROLE:_ROLE + 2] = (role << 4).to_bytes(2, 'little')


def _officer_traits_080826f8(form: _Form, sex: int) -> None:
    state = form.state
    role = c._gba_rng_advance_08071500(state, 3) + 5
    hidden = [c._gba_rng_advance_08071500(state, 8) for _ in range(3)]
    _set_hobby(form)
    form.half(_HIDDEN, (hidden[0] << 3) + (hidden[1] << 6) + (hidden[2] << 9) + (sex << 12))
    form.record[_SKILLS:_SKILLS + 4] = _skills_080810e0(form, False).to_bytes(4, 'little')
    form.record[_ROLE:_ROLE + 2] = (role << 4 | 4).to_bytes(2, 'little')


def _family_word(state: GameState, officer: int, family: int) -> int:
    """The two nibbles behind the family change places here: ``0x0800837C`` reads the upper one and it is written to the lower."""
    return (family + (c.gba_profile_table_value_0800837c(state, officer) << 8)
            + (c.gba_profile_table_value_080082f4(state, officer) << 12)) & NONE


def _traits_again_080807ac(form: _Form, sex: int, officer: int) -> None:
    """After a change of the sex: the traits of the stored record, not those of the form."""
    state = form.state
    _set_hobby(form)
    form.half(_FAMILY, _family_word(state, officer, c._gba_family_0800827c(state, officer)))
    form.half(_HIDDEN, (c.gba_profile_table_value_0800842c(state, officer) << 3) + (c.gba_profile_table_value_080084b0(state, officer) << 6)
              + (c._gba_trait_08008538(state, officer) << 9) + (sex << 12))
    form.record[_ROLE:_ROLE + 2] = (c._gba_speech_08007fcc(state, officer) << 4).to_bytes(2, 'little')


# ---- the face --------------------------------------------------------------------------------------------------------
def _face_0808fe3c(form: _Form, ruler: bool, officer: int) -> None:
    """Six faces for a ruler, 70 for a man and 30 for a woman; one that another person has is refused. There is no way back."""
    state, group = form.state, (0 if ruler else 2) + (0 if form.male else 1)
    first, last = (int.from_bytes(rom_tables.read(table + group * 2, 2), 'little') for table in (0x081F8090, 0x081F8098))
    extra = rom_tables.read(0x081F8040, 80)
    keys = {
        number: int.from_bytes(extra[(number - 0x11E) * 2:(number - 0x11E) * 2 + 2], 'little') if group == 2 and number > 0x11D else number
        for number in range(first, last + 1)
    }
    held = {c.gba_profile_value_080082ac(state, other) for other in PEOPLE if other != officer} - {NONE}
    taken = tuple(number - first + 1 for number, key in keys.items() if key in held)
    while True:
        answer = c._gba_ask_anything({
            'branch': 'player_face_0808fe3c', 'stop_addr': 0x0808FE3C, 'next_native': 0x080C6478,
            'cli_0808fe3c': _text(0x080F2470), 'count': last - first + 1, 'taken': taken,
        })
        if not 1 <= answer <= last - first + 1:
            raise ValueError(f'0x0808FE3C has no face {answer}')
        if answer not in taken:
            break
        c._gba_keep_lines(state, (_text(0x080F2490),))
    form.half(_FACE, keys[first + answer - 1])


# ---- relatives -------------------------------------------------------------------------------------------------------
def _is_clear_080813f4(form: _Form, officer: int) -> bool:
    """A change of the age, the sex or the face cuts the ties of the person first."""
    if not _agrees_080b0138(_text(0x080EEEFC), 0, 0x08081410):
        return False
    _cut_ties_0807fb74(form, officer)
    return True


def _cut_ties_0807fb74(form: _Form, officer: int) -> None:
    """The person has no parent, his children have none, and every officer gets the family of his parent, or his own, anew."""
    state = form.state

    def write(person: int, family: int, alone: bool) -> int:
        profile = _profile_08008db4(state, person)
        word = _family_word(state, person, family)
        profile[_FAMILY:_FAMILY + 2] = word.to_bytes(2, 'little')
        if alone:
            profile[_PARENT:_PARENT + 2] = b'\xff\xff'
        store_profile_08008d80(state, person, bytes(profile))
        return word

    key = c.gba_profile_value_080082ac(state, officer)
    own = c._gba_family_0800827c(state, officer) if officer <= 0x12C else (officer + 0x38) & 0xFF
    form.half(_FAMILY, write(officer, own, True))
    form.half(_PARENT, NONE)
    for child in OFFICERS:
        if c._gba_parent_key_080082d0(state, child) == key:
            write(child, (child + 0x38) & 0xFF, True)
    for person in OFFICERS:
        parent = c._gba_parent_key_080082d0(state, person)
        family = (person + 0x38) & 0xFF
        if parent != NONE:
            family = c._gba_family_0800827c(state, c._gba_find_profile_key_0800a500(state, parent))
        write(person, family, False)


def pick_ruler_08087398(state: GameState, count: int, hidden: tuple[int, ...] = ()) -> int:
    """``0x08087398``: the number 1..8 of a new ruler and the half ``0x0201C18C``; the cancel key gives ``0xDB``."""
    officers = [0x124 + number for number in range(1, count + 1) if number not in hidden]
    row = c._gba_player_officer_080af800(state, _text(0x080F02A4), officers, 0x08087494, can_leave=True)
    state.gba_half_0201c18c = NONE if row == NONE else officers[row]
    return (state.gba_half_0201c18c - 0x24) & 0xFF


def _pick_officer_080805f0(state: GameState, count: int, apart: int) -> int:
    """0 when there is nobody, ``0xFF`` for the cancel key, otherwise the number of the new officer."""
    officers = [officer for officer in OFFICERS[:count] if officer != apart]
    c._gba_write_candidate_ids_020106a8(state, officers)
    if not officers:
        return 0
    row = c._gba_player_officer_080af800(state, _text(0x080EEDF0), officers, 0x080806F2, can_leave=True)
    return 0xFF if row == NONE else officers[row] - 0x12C


def _can_be_parent_08082928(form: _Form, parent: int, child: int) -> bool:
    """16 to 40 years older, and not more than four other children ``0x08082814``; the list does not hold the child himself."""
    state = form.state
    age = (0x59 - _profile_08008db4(state, parent)[_BIRTH]) & 0xFF
    if not 16 <= age - form.age <= 40:
        _say(state, _text(0x080EF128, _text(0x081E1AB8)))
        return False
    key = c.gba_profile_value_080082ac(state, parent)
    if key != NONE and sum(c._gba_parent_key_080082d0(state, other) == key for other in OFFICERS if other != child) > 4:
        _say(state, _text(0x080EF0D0, _text(0x081E1AB8)))
        return False
    return True


def _pick_parent(form: _Form, child: int, ruler: bool) -> int | None:
    """The parent, or None when the player went back out of the list or there is nobody."""
    state = form.state
    while True:
        if ruler:
            number = pick_ruler_08087398(state, form.rulers)
            parent = number + 0x124 if 1 <= number <= form.rulers else None
        else:
            number = _pick_officer_080805f0(state, form.officers, child)
            if number == 0:
                _say(state, _text(0x080EF170, _pointed(0x081F7BF0), _text(0x081E1AB8)))
            parent = number + 0x12C if number not in (0, 0xFF) else None
        if parent is None or _can_be_parent_08082928(form, parent, child):
            return parent


def _set_parent_08082a80(form: _Form, slot: int) -> None:
    """``0x08082A80``: the parent of an officer, and with him his family."""
    state, family, key = form.state, 0, NONE
    while c._gba_player_agrees_080b00d8(_text(0x080EF1A4), 0x08082AC4):
        kind = choose_0808a8a0(_text(0x080EF1BC), _pointed(0x081F7BEC), _pointed(0x081F7BF0), True, 0, 0x08082AEC)
        if kind == NONE:
            break
        if (form.officers if kind else form.rulers) == 0:
            text = (0x080EF170, _pointed(0x081F7BF0)) if kind else (0x080EF1D8, _pointed(0x081F7BEC))
            _say(state, _text(*text, _text(0x081E1AB8)))
            _tick(state)
            continue
        parent = _pick_parent(form, slot + 0x12D, kind == 0)
        if parent is not None:
            family = (parent - 0x124 + 0x5A) if kind == 0 else c._gba_family_0800827c(state, parent)
            key = c.gba_profile_value_080082ac(state, parent)
            break
    low, high = c._gba_rng_advance_08071500(state, 0x10), c._gba_rng_advance_08071500(state, 0x10)
    form.half(_FAMILY, (family or slot + 0x65) + (low << 8) + (high << 12))
    form.half(_PARENT, key)


# ---- making and changing a person ------------------------------------------------------------------------------------
def _everything_is_right(form: _Form, stop: int) -> bool:
    return _agrees_080b0138(_text(0x080EF000), 1, stop, form.lines_08080434())


def _row(form: _Form, stop: int) -> int:
    """The six fields of the form, or ``0xFFFF``. Its cases 6 (0x08082360, 0x08082660, 0x08083D2C, 0x08084044) have no cell."""
    return c._gba_ask_anything({
        'branch': 'player_menu_080c6478', 'stop_addr': stop, 'next_native': 0x080C6478, 'title_080c6478': _text(0x080EF000),
        'menu_080c6478': _FORM_081F7B8C, 'closed_080c6478': (), 'page_lines': form.lines_08080434(),
    })


def _name_and_reading(form: _Form) -> bool:
    if not _set_name_08080d30(form):
        return False
    _set_reading_08080ce4(form)
    return True


def _new_ruler_0808206c(form: _Form) -> None:
    state, slot = form.state, form.rulers
    officer = form.officer = 0x125 + slot
    c._gba_keep_lines(state, (_text(0x080EEFEC),))
    if not _name_and_reading(form):
        return
    band = _ruler_age_08081f98(form)
    sex = _sex_08080b98(form, True, 0xFF, NONE)
    _ruler_abilities_08081534(form, sex, band)
    _face_0808fe3c(form, True, officer)
    _ruler_traits_08081280(form, sex)
    while not _everything_is_right(form, 0x08082164):
        row = _row(form, 0x08082228)
        if row == 0:
            _name_and_reading(form)
        elif row == 1:
            band = _ruler_age_08081f98(form)
        elif row == 2:
            sex = _sex_08080b98(form, True, sex, NONE)
            _traits_again_080807ac(form, sex, officer)
        elif row == 5:
            _say(state, _text(rom_tables.u32(0x081F7C40), _text(0x081E1AB8)))
        if row in (1, 2, 3):
            _ruler_abilities_08081534(form, sex, band)
        if row in (1, 2, 4):
            _face_0808fe3c(form, True, officer)
    form.store(officer, fresh=True)
    form.changed, form.rulers = 1, form.rulers + 1  # 0x080843BC asks for a save after any number but 0


def _change_ruler_08082388(form: _Form) -> None:
    state, number = form.state, 1
    if form.rulers > 1:
        number = pick_ruler_08087398(state, form.rulers)
        if not 1 <= number <= form.rulers:
            return
    officer = form.officer = 0x124 + number
    form.load(officer)
    band, sex = _band_08080738(form), c._gba_is_woman_08008944(state, officer)
    form.male = 1 - sex
    while True:
        row = _row(form, 0x08082498)
        if row == 0 and _name_and_reading(form):
            form.changed = 2
            _ruler_traits_08081280(form, sex)
        elif row in (1, 2, 4, 5) and _is_clear_080813f4(form, officer):
            if row == 1:
                band = _ruler_age_08081f98(form)
            elif row == 2:
                sex = _sex_08080b98(form, True, sex, officer)
                _traits_again_080807ac(form, sex, officer)
            if row in (1, 2):
                _ruler_abilities_08081534(form, sex, band)
            if row != 5:
                _face_0808fe3c(form, True, officer)
            form.changed = {1: 4, 2: 5, 4: 7, 5: 7}[row]
        elif row == 3:
            _ruler_abilities_08081534(form, sex, band)
            form.changed = 6
        if _everything_is_right(form, 0x0808267E):
            form.store(officer)
            return


def _new_officer_08083a28(form: _Form) -> None:
    state, slot = form.state, form.officers
    officer = form.officer = 0x12D + slot
    c._gba_keep_lines(state, (_text(0x080EF290),))
    if not _name_and_reading(form):
        return
    _officer_age_0808397c(form)
    sex = _sex_08080b98(form, False, 0xFF, NONE)
    _officer_abilities_08082e94(form)
    _face_0808fe3c(form, False, officer)
    _set_parent_08082a80(form, slot)
    _officer_traits_080826f8(form, sex)
    while not _everything_is_right(form, 0x08083B38):
        row = _row(form, 0x08083BFC)
        if row == 0:
            _name_and_reading(form)
        elif row == 3:
            _officer_abilities_08082e94(form)
        elif row == 5 or row in (1, 2, 4) and _is_clear_080813f4(form, officer):
            if row == 1:
                _officer_age_0808397c(form)
            elif row == 2:
                sex = _sex_08080b98(form, False, sex, NONE)
                _traits_again_080807ac(form, sex, officer)
            if row in (2, 4):
                _face_0808fe3c(form, False, officer)
            if row in (1, 2, 5):
                _set_parent_08082a80(form, slot)
    form.store(officer, fresh=True)
    form.changed, form.officers = 0x0B, form.officers + 1


def _change_officer_08083d4c(form: _Form) -> None:
    state, number = form.state, 1
    if form.officers > 1:
        number = _pick_officer_080805f0(state, form.officers, NONE)
        if not 1 <= number <= form.officers:
            return
    officer, slot = 0x12C + number, number - 1
    form.officer = officer
    form.load(officer)
    _band_08080738(form)
    sex = c._gba_is_woman_08008944(state, officer)
    form.male = 1 - sex
    while True:
        row = _row(form, 0x08083E82)
        if row == 0 and _name_and_reading(form):
            form.changed = 0x0C
            _officer_traits_080826f8(form, sex)
        elif row == 3:
            _officer_abilities_08082e94(form)
            form.changed = 0x10
        elif row in (1, 2, 4, 5) and _is_clear_080813f4(form, officer):
            if row == 1:
                _officer_age_0808397c(form)
            elif row == 2:
                sex = _sex_08080b98(form, False, sex, officer)
                _traits_again_080807ac(form, sex, officer)
            if row in (2, 4):
                _face_0808fe3c(form, False, officer)
            if row in (1, 2, 5):
                _set_parent_08082a80(form, slot)
            form.changed = {1: 0x0E, 2: 0x0F, 4: 0x11, 5: 0x12}[row]
        if _everything_is_right(form, 0x08084062):
            form.store(officer)
            return


# ---- the root --------------------------------------------------------------------------------------------------------
def _keep_records_080840d8(state: GameState) -> None:
    """The skills and the status of the people go behind their profiles; an empty place keeps nothing."""
    words, halves = bytearray(), bytearray()
    for officer in PEOPLE:
        record = _record_08008d58(state, officer)
        used = _profile_08008db4(state, officer)[_FACE:_FACE + 2] != b'\xff\xff'
        words += record[_SKILLS:_SKILLS + 4] if used else bytes(4)
        halves += record[_ROLE:_ROLE + 2] if used else bytes(2)
    state.gba_registered_words_0201bb20_raw, state.gba_registered_halves_0201bcd0_raw = bytes(words), bytes(halves)


def _unwritten_people(state: GameState) -> str | None:
    """Writes the people; what the system says when the file of the cartridge cannot be written.  The ROM does not look at the result."""
    error = cartridge_save.write_people_080751ac(state)
    return None if error is None else panel_text('cartridge_error', typed_text(str(error)))


def _save_08084318(state: GameState) -> None:
    set_roles(state, PEOPLE, 7)
    failed = _unwritten_people(state)
    set_roles(state, PEOPLE, 4)
    _say(state, failed or _text(0x080EF394))


def _ask_to_save_080843bc(state: GameState) -> None:
    _say(state, _text(0x080EF3C0))
    _tick(state)
    if _agrees_080b0138(_text(0x080EF3E4), 0, 0x080843D2):
        _save_08084318(state)


def _choice_080906f0() -> tuple[int, int] | None:
    """A new ruler or a common officer, then a new one or a change; the way back out of the first menu ends the editor."""
    while True:
        rows = []
        for title, table, stop in ((0x080F2A8C, 0x081F80A0, 0x080905A4), (0x080F2AD4, 0x081F80A8, 0x080906CC)):
            words = _text(title).strip(), tuple(_pointed(table + 4 * row).strip() for row in range(2))
            rows.append(c._gba_player_menu_080c6478(*words, stop))
            if rows[-1] == NONE:
                break
        if rows[0] == NONE:
            return None
        if rows[1] != NONE:
            return rows[0], rows[1]


def _clear_everybody(form: _Form) -> None:
    """``0x08084872``: 108 empty people. The records take their own number as profile here, which the next binding puts right."""
    for officer in PEOPLE:
        form.record[_PROFILE:_PROFILE + 2] = officer.to_bytes(2, 'little')
        form.store(officer)


def registered_officers_0808458c(state: GameState, keys: int = 0) -> None:
    """``0x0808458C``. ``keys`` is what the player holds down when the editor opens; L with R offers to clear everything."""
    form = _Form(state)
    form.clear()
    c._gba_load_registered_people_0808428c(state)
    if keys & 0x3FF == CLEAR_KEYS and choose_0808a8a0(
        _text(0x080EF408), _text(0x080EF420), _text(0x080EF428), False, 0, 0x08084862,
    ) == 0:
        _clear_everybody(form)
        failed = _unwritten_people(state)
        if failed:
            c._gba_keep_lines(state, (failed,))
        return
    # The ages 0x08008A30 are counted from the first year of the first scenario.
    state.write(0x0201345C, (0xBD).to_bytes(2, 'little'))
    state.write(0x02013505, b'\1')
    form.changed = 0
    while True:
        form.rulers, form.officers = (
            sum(1 <= c._gba_profile_08006728(state, officer)[0x22] <= 100 for officer in people) for people in (RULERS, OFFICERS))
        choice = _choice_080906f0()
        if choice is None:
            break
        common, change = choice
        if common:
            if change:
                if form.officers:
                    _change_officer_08083d4c(form)
                else:
                    _say(state, _text(0x080EF47C, _text(0x081E1AB8)))
            elif form.officers == 100:
                _say(state, _text(0x080EF464, 100))
            else:
                _new_officer_08083a28(form)
        elif change:
            if form.rulers:
                _change_ruler_08082388(form)
            else:
                _say(state, _text(0x080EF448, _text(0x081E1AB8)))
        elif form.rulers == 8:
            _say(state, _text(0x080EF430))
        else:
            _new_ruler_0808206c(form)
    _keep_records_080840d8(state)
    if form.changed:
        _ask_to_save_080843bc(state)
    set_roles(state, PEOPLE, 7)
