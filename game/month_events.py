"""The special events at the end of a month, ``0x0807EFDC``: their conditions, scenes, questions and results.

A scene is a tuple of steps. A person is a profile key, a name of the cast, or the ROM address of a name.

* ``(slot, person, message[, person])`` shows a face through ``0x0807ABA8`` and says the message,
* ``('+', side, message[, person])`` is one more sentence of the face on that side, ``0x0807ACE4``,
* ``('=', message, people, wait, sound)`` is a sentence of ``0x080B1540``,
* ``('*', count)`` only waits, ``0x0807F768``.
"""

from __future__ import annotations

from ..data import expansion_data, rom_tables
from ..data.rom_text import join_texts, panel_text
from . import commands as c
from .commands import GameState

NONE = 0xFFFF
_PROGRESS_02013A82 = 0x582
_VISITS, _DIAO_CHAN, _LU_BU_FOLLOWS = 1, 2, 4

_LU_BU, _YUAN_SHAO, _HUA_XIONG, _LIU_BEI, _XU_SHU, _ZHUGE, _CAO_CAO, _DONG_ZHUO = 0x02, 0x04, 0x07, 0x23, 0x26, 0x2C, 0x3B, 0x43
_ZHANG_FEI, _GUAN_YU, _CHENG_YU, _LI_RU, _SUN_QIAN, _WANG_YUN, _DONG_MIN, _LI_SU = 0x00, 0x01, 0x69, 0x76, 0x9E, 0xAA, 0xF905, 0xFDDA
_SOLDIER, _SPY, _BOY, _SAGE, _SLEEPING_DRAGON = 0x080ED4B4, 0x080ED4E4, 0x080ED5BC, 0x080ED558, 0x080ED5C4
_GIRL, _LI_JUE_NAME, _JIA_XU_NAME, _XIAN_DI = 0x080ED644, 0x080ED6E0, 0x080ED6E8, 0x080ED760

# Xu Shu's mother
_CAO_PLANS_0807B0E4 = (
    (4, _SPY, 0x3E9B, _CAO_CAO), (1, _CAO_CAO, 0x3E9C, _LIU_BEI), (6, _CHENG_YU, 0x3E9D), ('+', 1, 0x3E9E), ('+', 0, 0x3E9F),
    ('+', 0, 0x3EA0, _LIU_BEI),
)
_CAO_AGREES_0807B1E0 = ((1, _CAO_CAO, 0x3EA1), (5, _CHENG_YU, 0x3E80))
_CAO_REFUSES_0807B250 = ((1, _CAO_CAO, 0x3EA4), (5, _CHENG_YU, 0x3EA5), ('+', 1, 0x3EA6), ('+', 0, 0x3E80))
_XU_ARRIVES_0807B2DC = (
    (5, _CHENG_YU, 0x3EA7, _XU_SHU), (1, _CAO_CAO, 0x3EA8), (6, _XU_SHU, 0x3EA9, _CAO_CAO), ('=', 0x3E8B, (_XU_SHU,), 4, 0x15),
    (5, _XU_SHU, 0x3EAA), ('+', 0, 0x3EAB, _CAO_CAO), ('=', 0x3E83, (_XU_SHU,), 4, 0x15),
)
_XU_STAYS_0807B3F8 = ((5, _CHENG_YU, 0x3EA2), (1, _CAO_CAO, 0x3EA3))
_LETTER_0807ADD0 = ((4, _SOLDIER, 0x3EAC, _LIU_BEI), (1, _LIU_BEI, 0x3EAD), (6, _XU_SHU, 0x3EAE, _CAO_CAO), ('+', 0, 0x3EAF))
_FAREWELL_0807AEA4 = (
    (5, _SUN_QIAN, 0x3EB0, _XU_SHU), (1, _LIU_BEI, 0x3EB1), (6, _XU_SHU, 0x3EB2, _CAO_CAO), ('=', 0x3E88, (_XU_SHU,), 4, 0x15),
    ('=', 0x3E89, (_XU_SHU,), 4, 0), (1, _LIU_BEI, 0x3EB3), (5, _XU_SHU, 0x3EB4), ('+', 0, 0x3EB5), ('+', 1, 0x3EB6), ('+', 0, 0x3EB7),
    ('=', 0x3E88, (_XU_SHU,), 4, 0x15),
)
_XU_IS_KEPT_0807B018 = (
    (1, _LIU_BEI, 0x3EB8), (5, _XU_SHU, 0x3EB9), ('+', 1, 0x3EBA), ('+', 0, 0x3EBB), ('+', 0, 0x3EBC), ('=', 0x3E83, (_XU_SHU,), 4, 0x15),
)

# the three visits
_SAGE_TELLS_0807B984 = (
    (5, _GUAN_YU, 0x3EBD), (1, _LIU_BEI, 0x3EBE), (6, _SAGE, 0x3EBF), ('+', 1, 0x3EC0), ('+', 0, 0x3EC1), ('+', 1, 0x3EC2), ('+', 0, 0x3EC3),
    ('+', 0, 0x3EC4), (2, _GUAN_YU, 0x3EC5), ('+', 0, 0x3EC6), ('+', 0, 0x3EC7), ('+', 1, 0x3EC8), (6, _ZHANG_FEI, 0x3EC9),
    (2, _LIU_BEI, 0x3ECA), (6, _SAGE, 0x3ECB), ('+', 1, 0x3ECC),
)
_BROTHERS_URGE_0807BB48 = ((1, _ZHANG_FEI, 0x3ED1), (5, _GUAN_YU, 0x3ED2))
_NO_VISIT_0807BBD4 = ((1, _LIU_BEI, 0x3ED3), (5, _GUAN_YU, 0x3E80))
_FIRST_VISIT_0807BC3C = (
    ('=', 0x3E8D, (_LIU_BEI,), 4, 0x16), (1, _LIU_BEI, 0x3ECD, _LIU_BEI), ('=', 0x3E8E, (), 4, 0x15), (1, _LIU_BEI, 0x3ECE),
    (5, _ZHANG_FEI, 0x3ECF), (2, _GUAN_YU, 0x3ED0), ('=', 0x3E8F, (_LIU_BEI,), 4, 0x15),
)
_WINTER_0807BD48 = (('=', 0x3E90, (_LIU_BEI,), 4, 0x16), (1, _GUAN_YU, 0x3ED4), (5, _ZHANG_FEI, 0x3ED5))
_SECOND_VISIT_0807BE04 = (
    ('=', 0x3E8D, (_LIU_BEI,), 4, 0x16), (1, _LIU_BEI, 0x3ED6), ('=', 0x3E91, (), 4, 0x15), (1, _GUAN_YU, 0x3ED7), (5, _ZHANG_FEI, 0x3ED8),
    (2, _LIU_BEI, 0x3ED9), ('=', 0x3E8F, (_LIU_BEI,), 4, 0x15),
)
_GIVES_UP_0807BF10 = ((1, _LIU_BEI, 0x3EDA), (5, _ZHANG_FEI, 0x3EDB), (6, _GUAN_YU, 0x3EDC, _ZHANG_FEI))
_SPRING_0807BFA4 = (('=', 0x3E90, (_LIU_BEI,), 4, 0x16), (1, _GUAN_YU, 0x3EDD), (5, _ZHANG_FEI, 0x3EDE))
_THIRD_VISIT_0807C060 = (
    (1, _LIU_BEI, 0x3EDF), ('+', 1, 0x3EE0), (5, _GUAN_YU, 0x3EE1), (6, _ZHANG_FEI, 0x3EE2), ('=', 0x3E8D, (_LIU_BEI,), 4, 0x16),
    (1, _LIU_BEI, 0x3EE3, _LIU_BEI), (4, _BOY, 0x3EE4), ('+', 1, 0x3EE5), (2, _SLEEPING_DRAGON, 0x3EE6), ('+', 0, 0x3EE7), ('+', 1, 0x3EE8),
)
_ZHUGE_JOINS_0807C1B0 = (
    ('*', 3), (5, _ZHUGE, 0x3EE9), (1, _LIU_BEI, 0x3EEA), ('+', 0, 0x3EEB), ('+', 0, 0x3EEC), ('+', 1, 0x3EED), ('+', 0, 0x3EEE),
    ('+', 1, 0x3EEF), ('+', 0, 0x3EF0), ('+', 0, 0x3EF1), ('*', 2), ('=', 0x3E92, (_ZHUGE, _LIU_BEI), 0xC, NONE),
)
_NEVER_MIND_0807C2BC = (
    (1, _LIU_BEI, 0x3EF2), (5, _GUAN_YU, 0x3EF3), (2, _ZHANG_FEI, 0x3EF4), ('+', 0, 0x3E81), (2, _LIU_BEI, 0x3EF5),
)

# Diao Chan
_BANQUET_0807C8A0 = (
    ('=', 0x3E85, (_DONG_ZHUO, _WANG_YUN), 4, NONE), (5, _WANG_YUN, 0x3EF6, _DONG_ZHUO), (1, _DONG_ZHUO, 0x3EF7, _WANG_YUN),
    ('=', 0x3E93, (_DONG_ZHUO, _WANG_YUN), 4, NONE), (5, _WANG_YUN, 0x3EF8), (1, _DONG_ZHUO, 0x3EF9), ('+', 0, 0x3EFA), ('*', 3),
    (1, _DONG_ZHUO, 0x3EFB), (5, _WANG_YUN, 0x3EFC), ('+', 1, 0x3EFD), (6, _GIRL, 0x3EFE), (6, _WANG_YUN, 0x3EFF, _DONG_ZHUO),
    ('+', 1, 0x3F00, _WANG_YUN), (6, _GIRL, 0x3E81), ('*', 2),
)
_LU_BU_ASKS_0807CAA4 = (
    ('=', 0x3E94, (_WANG_YUN,), 4, 0x16), (1, _LU_BU, 0x3F01), (5, _WANG_YUN, 0x3F02, _LU_BU), ('+', 1, 0x3F03), ('+', 1, 0x3F04),
    ('+', 0, 0x3F05), ('+', 0, 0x3F06), ('+', 1, 0x3F07), ('+', 0, 0x3F08),
)
_GARDEN_0807CBB4 = (
    ('=', 0x3E95, (), 4, NONE), (5, _LU_BU, 0x3F09), (0, _GIRL, 0x3F0A), ('*', 3), (0, _GIRL, 0x3F0B), (5, _LU_BU, 0x3F0C), ('+', 1, 0x3F0D),
    ('+', 0, 0x3F0E), ('+', 1, 0x3E81), (2, _DONG_ZHUO, 0x3F0F, _LU_BU), ('+', 0, 0x3F10), ('+', 1, 0x3F11), ('+', 0, 0x3E81), ('+', 1, 0x3F12),
    ('*', 2),
)
_LI_RU_ADVISES_0807CD44 = ((5, _LI_RU, 0x3F13, _LU_BU), (0, _DONG_ZHUO, 0x3E81), ('+', 0, 0x3F14, _LU_BU))
_GIRL_REFUSES_0807CE18 = (
    (1, _DONG_ZHUO, 0x3F15), ('+', 1, 0x3F16, _LU_BU), (4, _GIRL, 0x3F17), ('+', 0, 0x3F18), ('+', 1, 0x3F19, _LU_BU), ('+', 0, 0x3F1A),
    ('+', 0, 0x3F1B), ('+', 1, 0x3F1C),
)
_GIRL_IS_KEPT_0807CEE0 = ((1, _DONG_ZHUO, 0x3F1D, _LU_BU), (5, _LI_RU, 0x3F1E), ('+', 0, 0x3F1F, _LU_BU), ('+', 1, 0x3F20, _LU_BU))
_LI_RU_SIGHS_0807CF84 = ((1, _LI_RU, 0x3F21),)
_DEATH_OF_DONG_0807D6E8 = (
    ('=', 0x3E86, (_DONG_ZHUO,), 4, NONE), (5, _LI_SU, 0x3F22), (1, _DONG_ZHUO, 0x3F23), ('+', 0, 0x3F24, _WANG_YUN), ('+', 1, 0x3F25), (6, _GIRL, 0x3E82),
    ('=', 0x3E97, (_DONG_ZHUO,), 4, NONE), (1, _DONG_ZHUO, 0x3F26, _WANG_YUN), (5, _WANG_YUN, 0x3F27), ('+', 1, 0x3F28, _LU_BU),
    (6, _LU_BU, 0x3F29), ('+', 1, 0x3F2A, _LU_BU), ('+', 0, 0x3F2B, _DONG_ZHUO),
    (1, _LI_RU, 0x3F2C), ('=', 0x3E98, (_LI_RU,), 6, 3), (1, _LU_BU, 0x3F2D), (4, _GIRL, 0x3E82), ('=', 0x3E99, (_LU_BU,), 6, 0),
    (0, _LI_JUE_NAME, 0x3F2E), (4, _JIA_XU_NAME, 0x3F2F), ('=', 0x3E9A, (), 6, 0x15),
)

# the emperor in Luoyang
_EMPEROR_COMES_0807D71C = (
    ('=', 0x3E85, ('ruler', 'emperor'), 4, 0x16), (5, 'emperor', 0x4268), ('+', 0, 0x4269), ('+', 0, 0x426A, 'ruler'),
)
_EMPEROR_STAYS_0807D824 = (
    (1, 'ruler', 0x4271), (5, 'emperor', 0x4272), ('+', 0, 0x4273), ('*', 3), ('=', 0x4274, ('ruler',), 0xC, 2), ('*', 2),
)
_EMPEROR_LEAVES_0807D900 = (
    (1, 'ruler', 0x426C), ('+', 1, 0x426D), (5, 'emperor', 0x426E), ('+', 0, 0x426F, 'ruler'), (2, _XIAN_DI, 0x4270, 'ruler'),
)

# the league against Dong Zhuo
_CAO_CALLS_0807DF68 = ((1, _CAO_CAO, 0x4275, _DONG_ZHUO), (4, _SOLDIER, 0x4276, 'reader'), (2, 'reader', 0x4277))
_YUAN_SHAO_LEADS_0807E5E8 = ((1, _CAO_CAO, 0x427D), (4, _YUAN_SHAO, 0x427E), ('=', 0x427F, (_YUAN_SHAO,), 5, 0))
_CAO_LEADS_0807E694 = ((1, _CAO_CAO, 0x4280), ('=', 0x427F, (_CAO_CAO,), 4, 0), ('=', 0x4281, (), 4, 0x16))


def _status(state: GameState, officer: int, mask: int) -> bool:
    return c._gba_officer_bit_080079cc(state, officer, mask) != 0


def _human(state: GameState, force: int) -> bool:
    return c.gba_force_human_by_id_080615d0(state, force) != 0


def _landless(state: GameState, force: int) -> bool:
    return c.gba_force_status_gate_08061604(state, force) != 0


def _realm(state: GameState, city: int) -> tuple[int, ...]:
    """``0x080AC238(1, city)`` lists the cities of the city's owner in ``0x020109CA``."""
    return c._gba_listed_cities(state, 1, city)


def _date(state: GameState) -> tuple[int, int]:
    raw = bytes(state.gba_scenario_header_raw)
    return int.from_bytes(raw[:2], 'little'), raw[2]


def _progress(state: GameState) -> int:
    return int.from_bytes(bytes(state.gba_global_02013500_raw)[_PROGRESS_02013A82:_PROGRESS_02013A82 + 2], 'little')


def _set_progress(state: GameState, bit: int, on: bool) -> None:
    raw = bytearray(state.gba_global_02013500_raw)
    value = _progress(state)
    raw[_PROGRESS_02013A82:_PROGRESS_02013A82 + 2] = (value | bit if on else value & ~bit).to_bytes(2, 'little')
    state.gba_global_02013500_raw = bytes(raw)


def _keys_at(address: int, count: int) -> tuple[int, ...]:
    return tuple(rom_tables.u16(address + 2 * index) for index in range(count))


# ---- the scenes ------------------------------------------------------------------------------------------------------
def _message(state: GameState, message: int, people: tuple[int | str, ...], cast: dict[str, int]) -> str:
    officers = [cast[person] if isinstance(person, str) else c._gba_find_profile_key_0800a500(state, person) for person in people]
    return c._gba_visit_say_0807732c(state, message, officers)


def _play(state: GameState, scene: tuple[tuple[object, ...], ...], cast: dict[str, int] | None = None) -> None:
    """The sentences of one scene; each face keeps its side until another one takes it."""
    cast = cast or {}
    speakers: dict[int, str] = {}
    for step in scene:
        if step[0] == '*':
            c._gba_result_delay_0807f768(state, step[1])
        elif step[0] == '=':
            _mark, message, people, wait, sound = step
            c._gba_month_show_080b1540(state, _message(state, message, people, cast), sound, wait)
        else:
            slot, person, message = step[:3]
            if slot == '+':
                side = person
            else:
                side = int(slot < 4)
                if isinstance(person, int) and person > NONE:
                    speakers[side] = c._gba_visit_text(person)
                else:
                    speakers[side] = c._gba_officer_cli_name_08008034(state, cast[person] if isinstance(person, str) else c._gba_find_profile_key_0800a500(state, person))
            c._gba_keep_lines(state, (speakers[side] + '：' + _message(state, message, step[3:], cast),))
            c._gba_result_delay_0807f768(state, 4)


def _agreed(state: GameState, message: int, people: tuple[int | str, ...]) -> bool:
    return c._gba_month_ask(_message(state, message, people, {})) != 0


# ---- Xu Shu and the three visits: 0x0807DC68 ------------------------------------------------------------------------
def _present_0807b46c(state: GameState, key: int, city: int) -> int:
    """``0x0807B46C`` finds an officer who serves in the city, or ``0xFFFF``."""
    officer = c._gba_find_profile_key_0800a500(state, key)
    if officer == NONE or c._gba_officer_city_byte_08006dc8(state, officer) != city:
        return NONE
    if c._gba_unit_bit_08007ab4(state, officer, 8) != 0:
        return NONE
    if _status(state, officer, 0x0200) or _status(state, officer, 0x0800) or not 1 <= c._gba_role_080071e0(state, officer) <= 4:
        return NONE
    return officer


def _mother_0807b618(state: GameState, cao: int, liu: int) -> bool:
    """``0x0807B618`` and ``0x0807B538``: Cao Cao in city 18, Liu Bei with Xu Shu in his only city 22."""
    lord, host = c._gba_officer_owner_force_08006f48(state, cao), c._gba_officer_owner_force_08006f48(state, liu)
    if 0xFF in (lord, host) or c._gba_role_080071e0(state, cao) != 0 or c._gba_role_080071e0(state, liu) != 0 or _landless(state, lord) or _landless(state, host):
        return False
    if (c._gba_officer_city_byte_08006dc8(state, cao), c._gba_officer_city_byte_08006dc8(state, liu)) != (0x12, 0x16):
        return False
    if any(c.gba_city_owner_force_080a8960(state, city) == 0xFF or c._gba_city_blocked_080aa790(state, city) for city in (0x12, 0x16)):
        return False
    if len(_realm(state, 0x16)) != 1:
        return False
    if _human(state, lord) and _present_0807b46c(state, _CHENG_YU, 0x12) == NONE:
        return False
    if _human(state, host) and _present_0807b46c(state, _SUN_QIAN, 0x16) == NONE:
        return False
    if NONE in (_present_0807b46c(state, _GUAN_YU, 0x16), _present_0807b46c(state, _ZHANG_FEI, 0x16)):
        return False
    xu = _present_0807b46c(state, _XU_SHU, 0x16)
    return xu != NONE and c._gba_role_080071e0(state, xu) == 2


def _letter_0807b74c(state: GameState) -> bool:
    """``0x0807B74C``: Liu Bei lets Xu Shu go, or keeps him against his will."""
    _play(state, _LETTER_0807ADD0)
    if _agreed(state, 0x3E87, (_CAO_CAO,)):
        _play(state, _FAREWELL_0807AEA4)
        return True
    _play(state, _XU_IS_KEPT_0807B018)
    c._gba_sub_loyalty_08007070(state, c._gba_find_profile_key_0800a500(state, _XU_SHU), 5)
    return False


def _xu_leaves_0807b774(state: GameState) -> None:
    """``0x0807B774``: Xu Shu serves in city 18 without his heart."""
    xu, city = c._gba_find_profile_key_0800a500(state, _XU_SHU), 0x12
    c._gba_officer_goes_free_08009e44(state, xu, city)
    c._gba_leave_free_list_08009af8(state, c._gba_officer_city_byte_08006dc8(state, xu), xu)
    c._gba_set_role_08007210(state, xu, 4)
    c._gba_set_owner_08006f7c(state, xu, c.gba_city_owner_force_080a8960(state, city))
    c._gba_enter_city_08009924(state, city, xu)
    c._gba_set_service_080070d4(state, xu, 1)
    c._gba_sub_loyalty_08007070(state, xu, 0x32)


def _xu_shu_0807b7bc(state: GameState) -> None:
    """``0x0807B7BC``: Cheng Yu's plan is put to a human Cao Cao, the forged letter to a human Liu Bei."""
    cao, liu = c._gba_find_profile_key_0800a500(state, _CAO_CAO), c._gba_find_profile_key_0800a500(state, _LIU_BEI)
    if NONE in (cao, liu) or not _mother_0807b618(state, cao, liu):
        return
    leaves = False
    if _human(state, c._gba_officer_owner_force_08006f48(state, cao)):
        _play(state, _CAO_PLANS_0807B0E4)
        if _agreed(state, 0x3E8A, (_CHENG_YU,)):
            _play(state, _CAO_AGREES_0807B1E0)
            leaves = not _human(state, c._gba_officer_owner_force_08006f48(state, liu)) or _letter_0807b74c(state)
            _play(state, _XU_ARRIVES_0807B2DC if leaves else _XU_STAYS_0807B3F8)
        else:
            _play(state, _CAO_REFUSES_0807B250)
    elif _human(state, c._gba_officer_owner_force_08006f48(state, liu)):
        leaves = _letter_0807b74c(state)
    _set_progress(state, _VISITS, leaves)
    if leaves:
        _xu_leaves_0807b774(state)


def _zhuge_joins_0807c380(state: GameState) -> None:
    """``0x0807C380``: Zhuge Liang leaves his hut and becomes the strategist of city 22.

    He waits in city 16 in the first scenario, and so he does in the first two of the expansion.  The Power-Up Kit looks for him in city 23
    there and tears the list of city 16.
    """
    zhuge = c._gba_find_profile_key_0800a500(state, _ZHUGE)
    if zhuge == NONE:
        return
    home = expansion_data.of_scenario(state, expansion_data.ZHUGE_LIANG_WAITS, 0x10 if bytes(state.gba_global_02013500_raw)[5] == 1 else 0x17)
    c._gba_leave_hidden_list_08009b8c(state, home, zhuge)
    c._gba_enter_free_list_08009b28(state, 0x16, zhuge)
    c._gba_serve_in_city_0800a2ac(state, zhuge, 0x16, 1)
    c._gba_set_role_08007210(state, zhuge, 2)
    c._gba_set_city_field(state, 0x16, 0x0C, zhuge)


def _visits_open_0807c3f8(state: GameState) -> bool:
    """``0x0807C3F8``: a human Liu Bei may visit; for a computer Liu Bei Zhuge Liang joins at once."""
    if c._gba_city_blocked_080aa790(state, 0x16):
        return False
    liu, zhuge = c._gba_find_profile_key_0800a500(state, _LIU_BEI), c._gba_find_profile_key_0800a500(state, _ZHUGE)
    if NONE in (liu, zhuge) or NONE in (_present_0807b46c(state, _ZHANG_FEI, 0x16), _present_0807b46c(state, _GUAN_YU, 0x16)):
        return False
    force = c._gba_officer_owner_force_08006f48(state, liu)
    if not _progress(state) & _VISITS or force == 0xFF or _landless(state, force):
        return False
    if c._gba_role_080071e0(state, liu) != 0 or c._gba_officer_city_byte_08006dc8(state, liu) != 0x16 or c._gba_role_080071e0(state, zhuge) != 6:
        return False
    if _human(state, force):
        return True
    _zhuge_joins_0807c380(state)
    _set_progress(state, _VISITS, False)
    return False


def _first_visit_0807c5a0(state: GameState) -> None:
    """``0x0807C5A0``, January 208: the brothers ask once more after a refusal."""
    if not _visits_open_0807c3f8(state):
        return
    _play(state, _SAGE_TELLS_0807B984)
    goes = _agreed(state, 0x3E8C, ())
    if not goes:
        _play(state, _BROTHERS_URGE_0807BB48)
        goes = _agreed(state, 0x3E8C, ())
        if not goes:
            _play(state, _NO_VISIT_0807BBD4)
    if goes:
        _play(state, _FIRST_VISIT_0807BC3C)
    _set_progress(state, _VISITS, goes)


def _second_visit_0807c6ac(state: GameState) -> None:
    """``0x0807C6AC``, February 208."""
    if not _visits_open_0807c3f8(state):
        return
    _play(state, _WINTER_0807BD48)
    goes = _agreed(state, 0x3E8C, ())
    _play(state, _SECOND_VISIT_0807BE04 if goes else _GIVES_UP_0807BF10)
    _set_progress(state, _VISITS, goes)


def _third_visit_0807c7ac(state: GameState) -> None:
    """``0x0807C7AC``, March 208."""
    if not _visits_open_0807c3f8(state):
        return
    _play(state, _SPRING_0807BFA4)
    if _agreed(state, 0x3E8C, ()):
        _play(state, _THIRD_VISIT_0807C060 + _ZHUGE_JOINS_0807C1B0)
        _zhuge_joins_0807c380(state)
    else:
        _play(state, _NEVER_MIND_0807C2BC)


def _liu_bei_0807dc68(state: GameState) -> None:
    """``0x0807DC68`` runs from December 207 to March 208."""
    event = {
        (0xCF, 12): _xu_shu_0807b7bc,
        (0xD0, 1): _first_visit_0807c5a0,
        (0xD0, 2): _second_visit_0807c6ac,
        (0xD0, 3): _third_visit_0807c7ac,
    }.get(_date(state))
    if event is not None:
        event(state)
        if event is _third_visit_0807c7ac:
            _set_progress(state, _VISITS, False)


# ---- Diao Chan: 0x0807DCF8 ------------------------------------------------------------------------------------------
def _court_0807d4d8(state: GameState, dong: int) -> bool:
    """``0x0807D4D8``: a human Dong Zhuo in city 12 with all ten people of ``0x081F7B2E``."""
    force = c._gba_officer_owner_force_08006f48(state, dong)
    if not _human(state, force) or force == 0xFF or _landless(state, force) or c._gba_officer_city_byte_08006dc8(state, dong) != 0x0C or _status(state, dong, 0x0800):
        return False
    return NONE not in [_present_0807b46c(state, key, 0x0C) for key in _keys_at(0x081F7B2E, 10)]


def _dong_dies_0807d34c(state: GameState, dong: int) -> None:
    """``0x0807D34C``: Lu Bu takes the realm over, five of the others go to city 15."""
    for key in (_LI_RU, _DONG_MIN):
        c._gba_remove_officer_0800a2f0(state, c._gba_find_profile_key_0800a500(state, key))
    _set_progress(state, _LU_BU_FOLLOWS, True)
    c._gba_remove_officer_0800a2f0(state, dong)
    _set_progress(state, _LU_BU_FOLLOWS, False)
    for key in _keys_at(0x081F7B24, 5):
        c._gba_officer_goes_free_08009e44(state, c._gba_find_profile_key_0800a500(state, key), 0x0F)
    _set_progress(state, _DIAO_CHAN, False)


def _diao_chan_0807dcf8(state: GameState) -> None:
    """``0x0807DCF8`` runs in January, March, April and May 192."""
    year, month = _date(state)
    if year != 0xC0 or month not in (1, 3, 4, 5):
        return
    if month == 5:
        if _progress(state) & _DIAO_CHAN:
            for key in (_LU_BU, _WANG_YUN):
                officer = c._gba_find_profile_key_0800a500(state, key)
                if officer != NONE:
                    c._gba_set_officer_bits_08007a0c(state, officer, 0x0400)
        _set_progress(state, _DIAO_CHAN, False)
        return
    dong = c._gba_find_profile_key_0800a500(state, _DONG_ZHUO)
    if dong == NONE or not _court_0807d4d8(state, dong):
        return
    if month == 1:
        if c.gba_city_people_loyalty_080a8fe8(state, 0x0C) > 10:
            return
        _play(state, _BANQUET_0807C8A0 + _LU_BU_ASKS_0807CAA4)
        _set_progress(state, _DIAO_CHAN, True)
    elif month == 3:
        _play(state, _GARDEN_0807CBB4)
        _play(state, _LI_RU_ADVISES_0807CD44)
        _play(state, _GIRL_REFUSES_0807CE18 if _agreed(state, 0x3E96, ()) else _GIRL_IS_KEPT_0807CEE0)
        _play(state, _LI_RU_SIGHS_0807CF84)
    else:
        _play(state, _DEATH_OF_DONG_0807D6E8)
        _dong_dies_0807d34c(state, dong)


# ---- the emperor in Luoyang: 0x0807DE8C ------------------------------------------------------------------------------
def _emperor_near_0807dde4(state: GameState, ruler: int, count: int) -> bool:
    """``0x0807DDE4``: 22 cities, the ruler with the seal in city 10, a governor's seat there, before May 234."""
    if ruler == NONE or count & 0xFF <= 0x15 or c._gba_officer_city_byte_08006dc8(state, ruler) != 10:
        return False
    if c._gba_general_080a83e4(state, 10) == NONE:
        return False
    return _date(state) <= (0xEA, 4) and bool(c.gba_officer_item_bitfield_080074ac(state, ruler) & 0x00800000)


def _emperor_stays_0807d9c4(state: GameState, force: int, ruler: int) -> None:
    """``0x0807D9C4``: the ruler becomes the emperor's hand; loyalty and the other forces' regard rise, pacts may end."""
    c._gba_force_flags_08060fc8(state, force, 0x0040)
    c._gba_add_skills_080079a4(state, ruler, 0x10000000)
    officers = c._gba_force_officer_ids_0800abb0(state, 0x0F, force)
    c._gba_write_candidate_ids_020106a8(state, officers)
    for officer in officers:
        c._gba_add_loyalty_08007028(state, officer, 20)
    for other in range(0x15):
        if c.gba_force_valid_word_080609b0(state, other) == NONE or other == force:
            continue
        if int.from_bytes(bytes(state.get_force(other).gba_runtime_raw_record)[4:6], 'little') & 0x0040:
            c._gba_store_relation_08060bfc(state, force, other, 100)
            ends = c.gba_force_alliance_term_08061da0(state, force, other) != 0
        else:
            c._gba_add_relation_08060b68(state, force, other, 20)
            ends = c.gba_force_alliance_term_08061da0(state, force, other) != 0 and c._gba_chance_08071468(state, 0x32) != 0
        if ends:
            c._gba_set_alliance_08061f64(state, force, other, 0, 0)


def _seal_is_given_0807dbb4(state: GameState) -> None:
    """``0x0807DBB4``: the ruler, who holds the seal, gives it away. The charm it computes is not stored (``0x08006CF4``)."""
    c._gba_item_transfer_0805faf8(state, 0x17, NONE)


def _emperor_0807de8c(state: GameState) -> None:
    """``0x0807DE8C`` asks every human ruler who meets the conditions."""
    for force in range(0x15):
        ruler = c.gba_force_valid_word_080609b0(state, force)
        if ruler == NONE or int.from_bytes(bytes(state.get_force(force).gba_runtime_raw_record)[4:6], 'little') & 0x0040:
            continue
        if not _human(state, force) or not _emperor_near_0807dde4(state, ruler, len(_realm(state, c._gba_officer_city_byte_08006dc8(state, ruler)))):
            continue
        cast = {'ruler': ruler, 'emperor': c._gba_general_080a83e4(state, 10)}
        _play(state, _EMPEROR_COMES_0807D71C, cast)
        if _agreed(state, 0x426B, ()):
            _play(state, _EMPEROR_STAYS_0807D824, cast)
            _emperor_stays_0807d9c4(state, force, ruler)
        else:
            _play(state, _EMPEROR_LEAVES_0807D900, cast)
            _seal_is_given_0807dbb4(state)


# ---- the league against Dong Zhuo: 0x0807EF60 ------------------------------------------------------------------------
def _leads_a_realm(state: GameState, officer: int) -> bool:
    if officer == NONE:
        return False
    force = c._gba_officer_owner_force_08006f48(state, officer)
    return force != 0xFF and c._gba_role_080071e0(state, officer) == 0 and not _landless(state, force)


def _league_0807ec20(state: GameState) -> tuple[list[bool], list[bool], int] | None:
    """``0x0807EC20``: who has the letter, who joins (75 of 100, until two do), and who reads it first."""
    dong, cao, last = (c._gba_find_profile_key_0800a500(state, key) for key in _keys_at(0x081F7B72, 3))
    if not (_leads_a_realm(state, dong) and _leads_a_realm(state, cao) and _leads_a_realm(state, last)):
        return None
    if len(_realm(state, 10)) <= 2 or c._gba_officer_city_byte_08006dc8(state, dong) != 10:
        return None
    for key in _keys_at(0x081F7B6C, 3):
        officer = c._gba_find_profile_key_0800a500(state, key)
        if officer == NONE or c._gba_officer_owner_force_08006f48(state, officer) != c._gba_officer_owner_force_08006f48(state, dong) or c._gba_role_080071e0(state, officer) > 4:
            return None
    realm = _realm(state, 9)
    if len(realm) <= 1 or c._gba_officer_city_byte_08006dc8(state, cao) != 9 or not _human(state, c._gba_officer_owner_force_08006f48(state, cao)) or 0x12 not in realm:
        return None
    lords = _keys_at(0x081F7B78, 10)
    while True:
        asked, joins = [True] + [False] * 10, [True] + [False] * 10
        for index, key in enumerate(lords, 1):
            if _leads_a_realm(state, c._gba_find_profile_key_0800a500(state, key)):
                asked[index] = True
                joins[index] = c._gba_chance_08071468(state, 0x4B) != 0
        if sum(asked) <= 2:
            return None
        if sum(joins) > 2:
            break
    while True:
        index = c._gba_rng_advance_08071500(state, 10) + 1
        if asked[index]:
            return asked, joins, c._gba_find_profile_key_0800a500(state, lords[index - 1])


def _answers_0807e174(state: GameState, asked: list[bool], joins: list[bool], reader: int) -> None:
    """``0x0807E174``: one who joins and one who does not answer, then the names of the league."""
    lords = _keys_at(0x081F7B42, 10)
    absent = [index for index in range(1, 11) if asked[index] and not joins[index]]
    willing, refusing = reader, None
    if absent:
        reader_refuses = any(c._gba_find_profile_key_0800a500(state, lords[index - 1]) == reader for index in absent)
        while True:
            index = c._gba_rng_advance_08071500(state, 10) + 1
            officer = c._gba_find_profile_key_0800a500(state, lords[index - 1])
            if asked[index] and c._gba_role_080071e0(state, officer) == 0 and officer != reader and joins[index] == reader_refuses:
                break
        willing, refusing = (officer, reader) if reader_refuses else (reader, officer)
    scene = (('=', 0x4279, (), 4, 0), (0, 'willing', 0x427A))
    if refusing is not None:
        scene += ((4, 'refusing', 0x427B),)
    _play(state, scene, {'willing': willing, 'refusing': refusing})
    names = [c._gba_officer_cli_name_08008034(state, c._gba_find_profile_key_0800a500(state, lords[index - 1])) for index in range(1, 11) if asked[index] and joins[index]]
    c._gba_keep_lines(state, (_message(state, 0x427C, (), {}), panel_text('league', join_texts('　', names))))
    c._gba_result_delay_0807f768(state, 6)
    c._gba_result_delay_0807f768(state, 3)


def _dong_answers_0807e714(state: GameState, yuan_joins: bool) -> None:
    """``0x0807E714``: Dong Zhuo's camp; Hua Xiong speaks only when Yuan Shao stays away."""
    c._gba_result_delay_0807f768(state, 2)
    yuan = c._gba_find_profile_key_0800a500(state, _YUAN_SHAO) if yuan_joins else NONE
    cast = {'leader': c._gba_find_profile_key_0800a500(state, _CAO_CAO) if yuan == NONE else yuan}
    scene = (
        (5, _LI_RU, 0x4282, 'leader'), (1, _DONG_ZHUO, rom_tables.u16(0x080ED7F0 + (2 if yuan == NONE else 0))),
        (6, _LU_BU, 0x4285), ('+', 1, 0x4286, _LU_BU),
    )
    if not yuan_joins:
        scene += ((6, _HUA_XIONG, 0x4287, 'leader'), ('+', 1, 0x4288))
    _play(state, scene, cast)


def _pacts_0807e8c8(state: GameState, joins: list[bool], yuan_joins: bool) -> None:
    """``0x0807E8C8``: the members hate Dong Zhuo and are allied, for 36 months under Yuan Shao, else for 12."""
    months, hate = (0x24, 0x64) if yuan_joins else (0x0C, 0x3C)
    lords = _keys_at(0x081F7B56, 11)
    enemy = c._gba_officer_owner_force_08006f48(state, c._gba_find_profile_key_0800a500(state, _DONG_ZHUO))
    for index, key in enumerate(lords):
        if not joins[index]:
            continue
        force = c._gba_officer_owner_force_08006f48(state, c._gba_find_profile_key_0800a500(state, key))
        if yuan_joins or c.gba_force_relation_raw_08060b34(state, force, enemy) <= 0x3B:
            c._gba_store_relation_08060bfc(state, force, enemy, hate)
        for other, other_key in enumerate(lords):
            if other == index or not joins[other]:
                continue
            ally = c._gba_officer_owner_force_08006f48(state, c._gba_find_profile_key_0800a500(state, other_key))
            if c.gba_force_alliance_term_08061da0(state, force, ally) == 0:
                c._gba_set_alliance_08061f64(state, force, ally, months, 1)


def _coalition_0807ef60(state: GameState) -> None:
    """``0x0807EF60``, February 190: a human Cao Cao calls the lords against Dong Zhuo."""
    if _date(state) != (0xBE, 2):
        return
    league = _league_0807ec20(state)
    if league is None:
        return
    asked, joins, reader = league
    _play(state, _CAO_CALLS_0807DF68, {'reader': reader})
    c._gba_keep_lines(state, (_message(state, 0x4278, (), {}),))
    c._gba_result_delay_0807f768(state, 6)
    _answers_0807e174(state, asked, joins, reader)
    _play(state, _YUAN_SHAO_LEADS_0807E5E8 if joins[1] else _CAO_LEADS_0807E694)
    _dong_answers_0807e714(state, joins[1])
    _pacts_0807e8c8(state, joins, joins[1])


def special_events(state: GameState) -> None:
    """``0x0807EFDC`` runs the four events in turn."""
    for event in (_liu_bei_0807dc68, _diao_chan_0807dcf8, _emperor_0807de8c, _coalition_0807ef60):
        event(state)
