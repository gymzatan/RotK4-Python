"""The events of history that only the Power-Up Kit has.  They happen while the expansion is on, ``GameState.expansion``.

The rules are those of the program ``MAIN.EXE``: ``o2_`` with an offset names a function of its second overlay.  The scenes have the shape
that ``month_events`` tells: a slot below 4 is the side of the advisers, 4 and above that of the ruler.  The sentences stand in
``game_data/expansion/messages.csv`` from 35000 on, those of the heirs from 38000 on.
"""

from __future__ import annotations

from . import commands as c
from .commands import GameState
from .month_events import (
    _CAO_CAO, _LIU_BEI, _SOLDIER, _XIAN_DI, _ZHUGE, NONE, _agreed, _date, _emperor_stays_0807d9c4, _human, _landless, _play, _present_0807b46c,
    _progress, _realm, _set_progress,
)

TOWER = 8  # the progress bit of the Bronze Sparrow Tower, which the Power-Up Kit keeps beside the three of the cartridge
_FICTION, _IMPERIAL, _EMPEROR_SKILL, _SEAL = 0x10, 0x0040, 0x10000000, 0x00800000
_NO_OFFICE = 0x0400  # who has this bit waits for his chance to leave
_PEOPLE, _GOLD, _FOOD, _TRADE, _CRAFT, _TRUST, _MORALE, _DRILL, _HORSES = 0x10, 0x12, 0x14, 0x1B, 0x1C, 0x1E, 0x1F, 0x20, 0x26
_ENVOY = 0x080F4DCC

_CAO_ZHANG, _YUAN_SHU, _YUAN_SHANG, _YUAN_TAN, _CAO_ZHI, _SIMA_YI, _WANG_LANG, _CAO_RUI, _CAO_PI, _SUN_QUAN = 20, 31, 33, 34, 47, 48, 50, 58, 60, 63
_LIU_SHAN, _GUO_TU, _CAI_MAO, _SHEN_PEI, _ZHANG_ZHAO, _FENG_JI, _LU_XUN, _LIU_QI, _JI_LING, _XUN_YOU = 71, 78, 86, 95, 101, 111, 116, 119, 154, 156
_XU_JING, _GU_YONG, _LIU_CONG, _HUA_XIN, _ZHONG_YAO = 175, 180, 192, 194, 197
_QIAO_ZHOU, _ZHANG_XUN, _LEI_BO, _CAO_XIONG, _ZHANG_YUN, _XIN_PING = 57402, 61680, 64516, 64806, 64833, 64860


def _seat(person: int | str) -> tuple[object, ...]:
    return ('=', 35000, (person,), 4, NONE)


def _told(message: int, *people: int | str, wait: int = 4) -> tuple[object, ...]:
    return ('=', message, people, wait, NONE)


# four rulers take the throne
_CAO_PI_O2_7128 = (
    _seat(_CAO_PI), (4, _HUA_XIN, 35001), (0, _WANG_LANG, 35002), (4, _SIMA_YI, 35003, _CAO_PI),
    _told(35007), (4, _XIAN_DI, 35008), (0, _HUA_XIN, 35009), (0, _WANG_LANG, 35010, _CAO_PI), ('+', 0, 35011), (0, _HUA_XIN, 35012), ('+', 0, 35013),
    _seat(_CAO_PI), (4, _CAO_PI, 35014), (0, _SIMA_YI, 35015), _told(35016, _CAO_PI), _told(35006, _CAO_PI, wait=0xC),
)
_LIU_BEI_O2_73A6 = (
    _seat(_LIU_BEI), (4, _XU_JING, 35017), (0, _ZHUGE, 35018), (0, _QIAO_ZHOU, 35003, _LIU_BEI), (4, _LIU_BEI, 35019), (4, _LIU_BEI, 35020),
    (0, _ZHUGE, 35021), ('+', 1, 35022), ('+', 0, 35023), ('+', 1, 35004), _told(35005, _ZHUGE), _told(35006, _LIU_BEI, wait=0xC),
)
_SUN_QUAN_O2_75D0 = (
    _seat(_SUN_QUAN), (4, _ZHANG_ZHAO, 35001), (0, _GU_YONG, 35002), (0, _LU_XUN, 35003, _SUN_QUAN), (4, _SUN_QUAN, 35024), (0, _ZHANG_ZHAO, 35025),
    (0, _GU_YONG, 35026), ('+', 0, 35027), (0, _LU_XUN, 35004), _told(35005, _LU_XUN), _told(35006, _SUN_QUAN, wait=0xC),
)
_YUAN_SHU_O2_77FA = (
    _seat(_YUAN_SHU), (4, _YUAN_SHU, 35028), (0, _JI_LING, 35029), ('+', 0, 35030), (0, _ZHANG_XUN, 35031), ('+', 0, 35032), (0, _LEI_BO, 35033),
    (0, _JI_LING, 35034), ('+', 0, 35035), _told(35036, _YUAN_SHU), _told(35006, _YUAN_SHU, wait=0xC),
)

# the emperor's secret letter, his death
_LETTER_O2_7AAA = (
    _seat('friend'), (0, _SOLDIER, 35037), (0, _XIAN_DI, 35038, 'lord'), ('+', 1, 35039, 'lord'), _told(35040),
)
_LAST_OF_HAN_O2_7CF6 = ((4, _XIAN_DI, 35066), _told(35067), _told(35068))

# the Bronze Sparrow Tower
_SPARROW_O2_7D8C = (
    _seat(_CAO_CAO), (0, _SOLDIER, 35069, _CAO_CAO), (4, _CAO_CAO, 35070), (0, _XUN_YOU, 35071), ('+', 0, 35072), (0, _CAO_ZHI, 35073), (0, _XUN_YOU, 35074),
)
_TOWER_BEGINS_O2_7D8C = ((4, _CAO_CAO, 35076), (0, _CAO_ZHI, 35077))
_NO_TOWER_O2_7D8C = ((4, _CAO_CAO, 35081), (0, _CAO_ZHI, 35082))
_TOWER_STANDS_O2_7FCA = (_told(35078, wait=6), (4, _CAO_CAO, 35079))
_TOWN_GROWS_O2_7FCA = ((0, _CAO_ZHI, 35080),)

# Zhuge Liang's memorial
_MEMORIAL_O2_815C = ((4, _LIU_SHAN, 35085), (0, _ZHUGE, 35086), ('+', 1, 35087), ('+', 1, 35088), ('+', 1, 35089), ('+', 1, 35090))
_ZHUGE_GOES_O2_815C = ((4, _LIU_SHAN, 35092), (0, _ZHUGE, 35093), _told(35094), _told(35095))
_ZHUGE_STAYS_O2_815C = ((4, _LIU_SHAN, 35096), ('+', 0, 35097), (0, _ZHUGE, 35098))

# envoys from outside, the island, the King of Wei
_WA_O2_871C = ((0, 'chamberlain', 35052), (0, 'adviser', 35053), (4, 'ruler', 35054), (0, 'chamberlain', 35055), ('+', 0, 35056), _told(35057))
_ISLAND_O2_88A4 = (_seat('ruler'), (0, 'chamberlain', 35058), ('+', 1, 35059), ('+', 1, 35060))
_ISLANDERS_COME_O2_88A4 = ((0, 'chamberlain', 35062), (4, 'ruler', 35063))
_NO_SEARCH_O2_88A4 = ((0, 'ruler', 35065),)
_KING_O2_8A7E = (_seat(_CAO_CAO), (0, _ZHONG_YAO, 35105), ('+', 1, 35106))
_IS_KING_O2_8A7E = ((4, _XIAN_DI, 35107), (4, _CAO_CAO, 35108), (0, _ZHONG_YAO, 35103))
_NO_KING_O2_8A7E = ((4, _CAO_CAO, 35109), (0, _ZHONG_YAO, 35104))

# who follows a ruler
_YUAN_O2_692A = (
    _seat(_YUAN_SHANG), (0, _SHEN_PEI, 38005), (4, _YUAN_SHANG, 38006), (0, _FENG_JI, 38007),
    _seat(_YUAN_TAN), (0, _XIN_PING, 38008), (4, _YUAN_TAN, 38004), (0, _GUO_TU, 38009),
)
_LIU_O2_6A6A = (
    _seat(_LIU_CONG), (4, _CAI_MAO, 38010), (0, _ZHANG_YUN, 38011), (4, _LIU_CONG, 38012), (0, _LIU_QI, 38013), (4, _ZHANG_YUN, 38014), (4, _CAI_MAO, 38015),
    ('+', 1, 38016),
)
_CAO_BEGINS = (_seat('heir'), (0, 'adviser', 38017, 'heir'))
_CAO_ZHI_O2_6BAE = (
    *_CAO_BEGINS, (0, _CAO_ZHANG, 38021), (4, 'heir', 38022), ('+', 0, 38023), (4, _CAO_PI, 38004), (0, _CAO_XIONG, 38018), ('+', 0, 38019),
)
_CAO_ZHANG_O2_6CDA = (
    *_CAO_BEGINS, (4, 'heir', 38024), (0, _CAO_ZHI, 38020), ('+', 0, 38025), (4, _CAO_PI, 38004), (0, _CAO_XIONG, 38018), ('+', 0, 38019),
)
_CAO_XIONG_O2_6E06 = (*_CAO_BEGINS, (4, 'heir', 38026), (0, _CAO_ZHI, 38020), (0, _CAO_ZHANG, 38027), (4, _CAO_PI, 38004))
_DOUBTS_O2_6F1A = ((4, 'heir', 38000, 'heir'), (0, _SOLDIER, 38001, 'heir'), (0, _SOLDIER, 38002, 'son'), (0, 'son', 38003, 'heir'))


# ---- what the conditions ask ---------------------------------------------------------------------------------------------------
def _scenario(state: GameState) -> int:
    """The number of the scenario from 1 on."""
    return bytes(state.gba_global_02013500_raw)[5]


def _who(state: GameState, key: int) -> int:
    return c._gba_find_profile_key_0800a500(state, key)


def _city_of(state: GameState, officer: int) -> int:
    return c._gba_officer_city_byte_08006dc8(state, officer)


def _force_of(state: GameState, officer: int) -> int:
    return c._gba_officer_owner_force_08006f48(state, officer)


def _closed(state: GameState, city: int) -> bool:
    return c._gba_city_blocked_080aa790(state, city) != 0


def _rulers(state: GameState) -> list[tuple[int, int]]:
    """Every force with a ruler, and the ruler."""
    rulers = ((force, c.gba_force_valid_word_080609b0(state, force)) for force in range(0x15))
    return [(force, ruler) for force, ruler in rulers if ruler != NONE]


def _imperial(state: GameState, force: int) -> bool:
    """The force has an emperor."""
    return force != 0xFF and c._gba_force_half(state, force, 0x04) & _IMPERIAL != 0


def _is_emperor(state: GameState, officer: int) -> bool:
    return c._gba_has_skill_08007518(state, officer, _EMPEROR_SKILL) != 0


def _holds(state: GameState, city: int, wanted: tuple[int, ...]) -> bool:
    """The owner of the city has all these cities."""
    return set(wanted) <= set(_realm(state, city))


def _council_o2_70b6(state: GameState, ruler: int, keys: tuple[int, ...]) -> bool:
    """``o2_70B6``: these people serve the ruler, and no army stands before their cities."""
    for key in keys:
        officer = _who(state, key)
        if officer == NONE or _force_of(state, officer) != _force_of(state, ruler):
            return False
        if c._gba_role_080071e0(state, officer) > 4 or _closed(state, _city_of(state, officer)):
            return False
    return True


# ---- the events of a month ---------------------------------------------------------------------------------------------------------
def _throne_o2_79fe(state: GameState) -> None:
    """``o2_79FE``: Cao Pi in October 220, Liu Bei in April 221, Sun Quan in April 229 and Yuan Shu in January 197 become emperors."""
    thrones = {
        _CAO_PI: ((0xDC, 10), 5, (10, 12, 18), (_HUA_XIN, _WANG_LANG, _SIMA_YI), _CAO_PI_O2_7128),
        _LIU_BEI: ((0xDD, 4), 5, (40, 37), (_ZHUGE, _XU_JING, _QIAO_ZHOU), _LIU_BEI_O2_73A6),
        _SUN_QUAN: ((0xE5, 4), 6, (32, 35), (_ZHANG_ZHAO, _GU_YONG, _LU_XUN), _SUN_QUAN_O2_75D0),
        _YUAN_SHU: ((0xC5, 1), 3, (31, 20, 21), (_ZHANG_XUN, _LEI_BO, _JI_LING), _YUAN_SHU_O2_77FA),
    }
    for force, ruler in _rulers(state):
        key = c.gba_profile_value_080082ac(state, ruler)
        if _imperial(state, force) or key not in thrones:
            continue
        date, before, cities, council, scene = thrones[key]
        home = _city_of(state, ruler)
        if _date(state) != date or _scenario(state) >= before or not _holds(state, home, cities) or not _council_o2_70b6(state, ruler, council) or _closed(state, home):
            continue
        if key == _LIU_BEI:
            cao = _who(state, _CAO_PI)
            allowed = cao != NONE and _imperial(state, _force_of(state, cao))
        elif key == _SUN_QUAN:
            allowed = any(_imperial(state, other) for other, _ruler in _rulers(state))
        else:
            allowed = key != _YUAN_SHU or c.gba_officer_item_bitfield_080074ac(state, ruler) & _SEAL != 0
        if allowed:
            _play(state, scene)
            _emperor_stays_0807d9c4(state, force, ruler)


def _letter_o2_7bf8(state: GameState) -> None:
    """``o2_7BF8``: in a January before 235 the emperor asks a lord for help against the ambitious master of both capitals."""
    year, month = _date(state)
    if month != 1 or year >= 0xEB or _scenario(state) >= 5:
        return
    master = c.gba_city_owner_force_080a8960(state, 10)
    if master == 0xFF or c.gba_city_owner_force_080a8960(state, 12) != master or c._gba_chance_08071468(state, 80) != 0:
        return
    lord = c.gba_force_valid_word_080609b0(state, master)
    if c.gba_profile_table_value_0800837c(state, lord) <= 12:
        return
    friends = [
        force for force, ruler in _rulers(state)
        if force != master and c.gba_profile_table_value_080082f4(state, ruler) > 7 and not _landless(state, force)
        and not _closed(state, _city_of(state, ruler)) and not _is_emperor(state, ruler)
    ]
    if not friends:
        return
    force = friends[c._gba_rng_advance_08071500(state, len(friends))]
    friend = c.gba_force_valid_word_080609b0(state, force)
    home, cast = _city_of(state, friend), {'friend': friend, 'lord': lord}
    if _human(state, force):
        _play(state, _LETTER_O2_7AAA, cast)
        if c._gba_chance_08071468(state, 25) != 0:
            _play(state, (_told(35041),))
            c._gba_add_city_soldiers_080a87c4(state, home, c._gba_rng_advance_08071500(state, 11) + 40)
    else:
        _play(state, (_told(35042, 'friend'),), cast)
    c._gba_add_city_field(state, home, _GOLD, 1000)
    c._gba_add_relation_08060b68(state, master, force, 15)


def _last_of_han_o2_7d70(state: GameState) -> None:
    """``o2_7D70``, March 234: the emperor dies."""
    if _date(state) == (0xEA, 3) and _scenario(state) < 6:
        _play(state, _LAST_OF_HAN_O2_7CF6)


def _sparrow_o2_7f66(state: GameState) -> None:
    """``o2_7F66`` asks a human Cao Cao in 207 every month whether he builds the tower."""
    if _scenario(state) >= 4 or _progress(state) & TOWER or _date(state)[0] != 0xCF:
        return
    cao = _who(state, _CAO_CAO)
    if cao == NONE or not _human(state, _force_of(state, cao)) or NONE in (_who(state, _XUN_YOU), _who(state, _CAO_ZHI)):
        return
    home = _city_of(state, cao)
    if c._gba_role_080071e0(state, cao) != 0 or _landless(state, _force_of(state, cao)) or not _holds(state, home, (4, 5, 6)):
        return
    if c.gba_city_gold_080a8564(state, home) < 3000 or _closed(state, home):
        return
    _play(state, _SPARROW_O2_7D8C)
    builds = _agreed(state, 35075, ())
    _play(state, _TOWER_BEGINS_O2_7D8C if builds else _NO_TOWER_O2_7D8C)
    _set_progress(state, TOWER, builds)
    if builds:
        c._gba_sub_city_field(state, home, _GOLD, 3000)


def _tower_o2_80c2(state: GameState) -> None:
    """``o2_80C2``: the tower stands in April 210, if Cao Cao lives and has the city until then."""
    if not _progress(state) & TOWER:
        return
    cao = _who(state, _CAO_CAO)
    if cao == NONE or 6 not in _realm(state, _city_of(state, cao)):
        _play(state, (_told(35084 if cao == NONE else 35083),))
        _set_progress(state, TOWER, False)
        return
    if _date(state) != (0xD2, 4):
        return
    _play(state, _TOWER_STANDS_O2_7FCA)
    zhi = _who(state, _CAO_ZHI)
    if zhi != NONE and _force_of(state, zhi) == _force_of(state, cao):
        _play(state, _TOWN_GROWS_O2_7FCA)
    for field, more in ((_TRADE, 50), (_CRAFT, 50), (_TRUST, 20), (_PEOPLE, 500)):
        c._gba_add_city_field(state, 6, field, more)
    _set_progress(state, TOWER, False)


def _may_march_o2_82a8(state: GameState, shan: int, zhuge: int) -> bool:
    """``o2_82A8``: a human Liu Shan with the four cities of Shu against Wei, the third realm being left."""
    force = _force_of(state, shan)
    if force == 0xFF or c._gba_role_080071e0(state, shan) != 0 or _landless(state, force) or not _human(state, force) or not _imperial(state, force):
        return False
    if not _holds(state, _city_of(state, shan), (37, 38, 39, 40)) or c.gba_city_soldiers_080a8724(state, 38) <= 100:
        return False
    if (_city_of(state, shan), _city_of(state, zhuge)) != (40, 40) or any(_closed(state, city) for city in (40, 38, 14)):
        return False
    if 100 in (c._gba_city_field(state, 38, _DRILL), c._gba_city_field(state, 38, _MORALE)):
        return False
    rulers = _rulers(state)
    wei = [force for force, ruler in rulers if ruler in (_who(state, _CAO_PI), _who(state, _CAO_RUI))]
    return len(rulers) == 3 and bool(wei) and all(c.gba_city_owner_force_080a8960(state, city) == wei[-1] for city in (14, 12))


def _memorial_o2_8446(state: GameState) -> None:
    """``o2_8446``, March 227: Zhuge Liang asks leave to go to the northern border."""
    if _scenario(state) >= 6 or _date(state) != (0xE3, 3):
        return
    shan, zhuge = _who(state, _LIU_SHAN), _who(state, _ZHUGE)
    if NONE in (shan, zhuge) or _who(state, _LIU_BEI) != NONE or not _may_march_o2_82a8(state, shan, zhuge):
        return
    _play(state, _MEMORIAL_O2_815C)
    if not _agreed(state, 35091, ()):
        _play(state, _ZHUGE_STAYS_O2_815C)
        return
    _play(state, _ZHUGE_GOES_O2_815C)
    c._gba_move_officer_08009d94(state, zhuge, 38)
    c._gba_set_city_field(state, 38, 0x0C, zhuge)
    c._gba_add_city_field(state, 38, _MORALE, 50)
    c._gba_add_city_field(state, 38, _DRILL, 50)


def _court(state: GameState, force: int, ruler: int, emperor: bool = True) -> int | None:
    """The city in which a human ruler, or only an emperor, holds court in peace."""
    if not _human(state, force) or _landless(state, force) or _closed(state, _city_of(state, ruler)) or emperor and not _is_emperor(state, ruler):
        return None
    return _city_of(state, ruler)


def _tribute_o2_8676(state: GameState) -> None:
    """``o2_8676``: in July a tribe that has nothing against the emperor of 15 cities may send him gifts."""
    if _date(state)[1] != 7 or _scenario(state) >= 7:
        return
    for force, ruler in _rulers(state):
        city = _court(state, force, ruler)
        if city is None or len(_realm(state, city)) <= 14 or c._gba_chance_08071468(state, 80) != 0:
            continue
        tribes = [tribe for tribe in range(0x15, 0x19) if c.gba_force_relation_raw_08060b34(state, tribe, force) == 0]
        if tribes:
            _gifts_o2_84a2(state, city, ruler, c.gba_force_valid_word_080609b0(state, tribes[-1]))
        return


def _gifts_o2_84a2(state: GameState, city: int, ruler: int, king: int) -> None:
    """``o2_84A2``: gold, food or horses, the more the better the emperor's charm is."""
    adviser, chamberlain = c._gba_advisor_080a8434(state, city), c._gba_general_080a83e4(state, city)
    cast = {'ruler': ruler, 'king': king, 'adviser': adviser, 'chamberlain': chamberlain}
    scene = [(0, _SOLDIER, 35043, 'ruler'), (4, _ENVOY, 35044, 'king')]
    if adviser != NONE:
        scene.append((4, 'adviser', 35045))
    if chamberlain != NONE:
        scene.append((0, 'chamberlain', 35046))
    _play(state, (*scene, (4, 'ruler', 35047), (0, _ENVOY, 35048, 'king')), cast)
    gift = c._gba_rng_advance_08071500(state, 3)
    _play(state, (_told(35049 + gift),))
    field, times = ((_GOLD, 20), (_FOOD, 40), (_HORSES, 1))[gift]
    c._gba_add_city_field(state, city, field, (c.gba_officer_metric_08006c64(state, ruler) + 50) * times)


def _wa_o2_87ca(state: GameState) -> None:
    """``o2_87CA``, January 239: the queen of Wa sends gold to the emperor who has city 10 or city 0."""
    if _date(state) != (0xEF, 1) or _scenario(state) >= 7:
        return
    for force, ruler in _rulers(state):
        if force not in (c.gba_city_owner_force_080a8960(state, 10), c.gba_city_owner_force_080a8960(state, 0)):
            continue
        city = _court(state, force, ruler)
        if city is None:
            continue
        adviser, chamberlain = c._gba_advisor_080a8434(state, city), c._gba_general_080a83e4(state, city)
        if NONE in (adviser, chamberlain):
            continue
        _play(state, _WA_O2_871C, {'ruler': ruler, 'adviser': adviser, 'chamberlain': chamberlain})
        c._gba_add_city_field(state, city, _GOLD, 1000)
        c._gba_add_city_field(state, city, _TRUST, 10)
        return


def _island_o2_89bc(state: GameState) -> None:
    """``o2_89BC``, January 230: a human ruler in city 32 with few people may look for the island in the east."""
    if _date(state) != (0xE6, 1) or _scenario(state) >= 6:
        return
    for force, ruler in _rulers(state):
        city = _court(state, force, ruler, emperor=False)
        if city != 32 or c.gba_city_owner_force_080a8960(state, 32) != force:
            continue
        chamberlain = c._gba_general_080a83e4(state, city)
        if chamberlain == NONE or c._gba_city_field(state, city, _PEOPLE) >= 3000:
            continue
        cast = {'ruler': ruler, 'chamberlain': chamberlain}
        _play(state, _ISLAND_O2_88A4, cast)
        if _agreed(state, 35061, ()):
            _play(state, _ISLANDERS_COME_O2_88A4, cast)
            c._gba_add_city_field(state, city, _PEOPLE, 200)
            c._gba_add_city_soldiers_080a87c4(state, city, 100)
            c._gba_sub_city_field(state, city, _TRUST, 3)
            _play(state, (_told(35064),))
        else:
            _play(state, _NO_SEARCH_O2_88A4, cast)
            c._gba_add_city_field(state, city, _TRUST, 3)
        return


def _king_o2_8bec(state: GameState) -> None:
    """``o2_8BEC``, May 216: a human Cao Cao with 22 cities may become King of Wei."""
    if _date(state) != (0xD8, 5) or _scenario(state) >= 5:
        return
    for force, ruler in _rulers(state):
        if not _human(state, force) or ruler != _who(state, _CAO_CAO):
            continue
        home = _city_of(state, ruler)
        realm, zhong = _realm(state, home), _who(state, _ZHONG_YAO)
        if len(realm) <= 21 or not {10, 12, 18} <= set(realm) or _landless(state, force) or _closed(state, home):
            continue
        if zhong == NONE or _force_of(state, zhong) != force:
            continue
        _play(state, _KING_O2_8A7E)
        accepts = _agreed(state, 35102, ())
        _play(state, _IS_KING_O2_8A7E if accepts else _NO_KING_O2_8A7E)
        for officer in c._gba_force_officer_ids_0800abb0(state, 0x0F, force):
            c._gba_add_loyalty_08007028(state, officer, 10 if accepts else 5)
        if accepts:
            for city in _realm(state, 22):  # the program asks for the realm of city 22, not for that of the king
                c._gba_add_city_field(state, city, _TRUST, 5)
        return


def month_events_o2_6812(state: GameState) -> None:
    """``o2_6812`` runs these events after the four of the cartridge."""
    for event in (
        _throne_o2_79fe, _letter_o2_7bf8, _last_of_han_o2_7d70, _sparrow_o2_7f66, _tower_o2_80c2, _memorial_o2_8446, _tribute_o2_8676,
        _wa_o2_87ca, _island_o2_89bc, _king_o2_8bec,
    ):
        event(state)


# ---- a new ruler: o2_705C ------------------------------------------------------------------------------------------------------------
def new_ruler_o2_705c(state: GameState, force: int, old: int, heir: int) -> None:
    """``o2_705C`` follows the words about the new ruler of a human force, outside the fictional mode."""
    if state.runtime_flags_02013500 & _FICTION or not _human(state, force):
        return
    _lessons_o2_6856(state, old, heir)
    _quarrel_o2_6f8c(state, force, old, heir)


def _lessons_o2_6856(state: GameState, old: int, heir: int) -> None:
    """``o2_6856``: one time in five an heir of a like mind learns from the old ruler: every skill that he lacks, one time in two."""
    if c._gba_chance_08071468(state, 80) != 0 or c.gba_officer_profile_distance_080090ac(state, old, heir) >= 26:
        return
    learned = 0
    for bit in range(24):
        mask = 1 << bit
        if c._gba_has_skill_08007518(state, old, mask) and not c._gba_has_skill_08007518(state, heir, mask) and c._gba_chance_08071468(state, 50) != 0:
            c._gba_add_skills_080079a4(state, heir, mask)
            learned += 1
    if learned:
        _play(state, ((0, 'old', 35099, 'heir'), _told(35100, 'heir', 'old'), (0, 'old', 35101, 'heir')), {'old': old, 'heir': heir})


def _in_service(state: GameState, force: int, key: int, city: int | None = None) -> bool:
    officer = _who(state, key)
    if officer == NONE or _present_0807b46c(state, key, _city_of(state, officer) if city is None else city) == NONE:
        return False
    return _force_of(state, officer) == force


def _quarrel_o2_6f8c(state: GameState, force: int, old: int, heir: int) -> None:
    """``o2_6F8C``: a son of the old ruler who was passed over may turn away from the new one."""
    if _scenario(state) >= 7 or _landless(state, force):
        return
    family = c.gba_profile_value_080082ac(state, old)
    sons = [
        officer for officer in c._gba_force_officer_ids_0800abb0(state, 0x0F, force)
        if officer != old and c._gba_parent_key_080082d0(state, officer) == family != NONE
    ]
    if not sons:
        return
    key = c.gba_profile_value_080082ac(state, heir)
    if key == _YUAN_SHANG:
        _yuan_o2_692a(state, force)
    elif key == _LIU_CONG:
        _liu_o2_6a6a(state, force, heir)
    elif key in _CAO_SONS:
        _cao(state, force, heir, *_CAO_SONS[key])
    elif c._gba_parent_key_080082d0(state, heir) != family and c._gba_chance_08071468(state, 75) == 0:
        _play(state, _DOUBTS_O2_6F1A, {'heir': heir, 'son': sons[-1]})
        c._gba_set_officer_bits_08007a0c(state, sons[-1], _NO_OFFICE)


def _yuan_o2_692a(state: GameState, force: int) -> None:
    """``o2_692A``: Yuan Tan and his two friends do not accept Yuan Shang."""
    if not all([_in_service(state, force, key) for key in (_SHEN_PEI, _FENG_JI, _YUAN_TAN, _GUO_TU, _XIN_PING)]):
        return
    _play(state, _YUAN_O2_692A)
    c._gba_set_officer_bits_08007a0c(state, _who(state, _YUAN_TAN), _NO_OFFICE)
    for key in (_XIN_PING, _GUO_TU):
        c._gba_sub_loyalty_08007070(state, _who(state, key), 50)


def _liu_o2_6a6a(state: GameState, force: int, heir: int) -> None:
    """``o2_6A6A``: Cai Mao and Zhang Yun shut Liu Qi out of city 23."""
    if not all([_in_service(state, force, key, city) for key, city in ((_CAI_MAO, 23), (_ZHANG_YUN, 23), (_LIU_QI, 25))]) or _city_of(state, heir) != 23:
        return
    _play(state, _LIU_O2_6A6A)
    c._gba_set_officer_bits_08007a0c(state, _who(state, _LIU_QI), _NO_OFFICE)


_CAO_SONS = {
    _CAO_ZHI: ((_CAO_ZHANG, _CAO_XIONG, _CAO_PI), _CAO_ZHI_O2_6BAE),
    _CAO_ZHANG: ((_CAO_ZHI, _CAO_XIONG, _CAO_PI), _CAO_ZHANG_O2_6CDA),
    _CAO_XIONG: ((_CAO_ZHI, _CAO_ZHANG, _CAO_PI), _CAO_XIONG_O2_6E06),
}


def _cao(state: GameState, force: int, heir: int, brothers: tuple[int, ...], scene: tuple[tuple[object, ...], ...]) -> None:
    """``o2_6BAE``, ``o2_6CDA`` and ``o2_6E06``: Cao Pi sees a brother take his place."""
    adviser = c._gba_advisor_080a8434(state, _city_of(state, heir))
    if adviser == NONE or not all([_in_service(state, force, key) for key in brothers]):
        return
    _play(state, scene, {'heir': heir, 'adviser': adviser})
    pi = _who(state, _CAO_PI)
    c._gba_sub_loyalty_08007070(state, pi, 25)
    if c._gba_chance_08071468(state, 50) != 0:
        c._gba_set_officer_bits_08007a0c(state, pi, _NO_OFFICE)
