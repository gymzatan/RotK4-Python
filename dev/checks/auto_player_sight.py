"""The one gate through which the automatic player looks at the running game.

``Sight.look`` gives the map, the pages of 情報 and the lists of the selected ruler as plain values, ``Sight.question``
what stands on the screen when the game asks something.  A foreign city shows its numbers by its report grade, the
byte ``0x02013500 + 0x1F7 + force * 0x2B + city``: grade 0 none, grade 1 all but training, morale, soldiers, horses, bows
and strong bows (``0x080C16E0``), from grade 2 all.  An officer in it shows his abilities from grade 3, his loyalty from grade 4
and his skills from grade 5 (``0x080C215C``, ``0x080C26A0``).  While a city is fought for, its page is the one of the battle
(``0x080C1FC8``, an own one ``0x080C87F0``): no number of it is shown, and nobody of a foreign one, for ``0x080AC090`` and
``0x080AA790`` keep it out of every list of officers.  Looking writes nothing and draws nothing.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ..game import commands
from .auto_player_values import NO_FORCE, NONE, UNKNOWN, City, Force, Officer, Question, World
from .localization import rom_line

_REPORT_GRID = 0x1F7
_CITIES, _FORCES = 43, 0x15
# The numbers of the two pages of 0x080C1AC8 by the field that 0x080C16E0 and 0x080AAC68 ask for.
_CITY_FIELDS = {
    "development": 0, "flood": 1, "commerce": 2, "tech": 3, "loyalty": 5, "morale": 6, "training": 7, "catapults": 8, "rams": 9,
    "population": 15, "gold": 16, "food": 17, "soldiers": 18, "horses": 19, "bows": 20, "strong_bows": 21, "repeaters": 22,
}
_ABILITIES = ("leadership", "martial", "intelligence", "politics", "charm")
_TASKS = {1: "search", 2: "spy", 3: "make", 4: "train"}
_CHIEF = 0x20  # 大将 in runtime-B +0x1A
_ENVOY_WAITS = 0x0809CB5E


def officer_name(state: Any, officer: int) -> str:
    return rom_line(commands._gba_officer_cli_name_08008034(state, officer))


def force_name(state: Any, force_id: int) -> str:
    if not 0 <= force_id < 0xFF:
        return "空城/中立"
    return rom_line(commands._gba_force_name_08061ccc(state, force_id))


def city_name(city_id: int) -> str:
    return rom_line(commands._gba_city_name_shift_jis_080aa960(city_id))


def owners(state: Any) -> tuple[int, ...]:
    """The colours of the map: the ruler of each city, -1 for none."""
    colours = (commands.gba_city_owner_force_080a8960(state, city) for city in range(_CITIES))
    return tuple(NO_FORCE if owner == 0xFF else owner for owner in colours)


def human_ruler(state: Any) -> int:
    return next(force for force in range(_FORCES) if commands.gba_force_human_by_id_080615d0(state, force))


def _listed(state: Any, city: int, mask: int) -> tuple[int, ...]:
    """``0x0800A9E4``: 0x10 the officers of a city, 0x30 those without a task, 0x40 the free ones, 0x80 the prisoners."""
    return tuple(commands._gba_city_selector_ids_0800a9e4(state, city, mask))


class Sight:
    """What one ruler sees.  The game stays inside the functions; the object holds nothing but them."""

    __slots__ = ("look", "question")

    def __init__(self, state: Any, force_id: int) -> None:
        names: dict[int, str] = {}
        towns = tuple(city_name(city) for city in range(_CITIES))
        roads = tuple(tuple(state.get_city(city).connected_cities) for city in range(_CITIES))
        areas = tuple(commands._gba_city_area_080acc44(city) for city in range(_CITIES))

        def written(officer: int) -> str:
            if officer not in names:
                names[officer] = officer_name(state, officer)
            return names[officer]

        def person(officer: int, city: int, grade: int, own: bool, idle: bool) -> Officer:
            """``0x080C26A0(officer, grade)``."""
            post = commands._gba_officer_class_0800b6e8(state, officer)
            wound = commands._gba_wound_08007d5c(state, officer)
            shown: dict[str, Any] = {}
            if grade >= 3:
                shown = {name: commands._gba_shown_field_08008c3c(state, officer, at) for at, name in enumerate(_ABILITIES)}
                if not commands._gba_info_hidden_stat(state, officer, 5, grade):
                    shown["loyalty"] = commands._gba_loyalty_08006fc8(state, officer)
            if grade >= 5:
                shown["skills"] = frozenset(
                    skill for skill in range(24) if commands._gba_shown_field_08008c3c(state, officer, skill + 0x12))
            task = ""
            if own and not idle:
                busy = commands._gba_info_field8_080c2c70(state, officer)
                task = _TASKS.get(busy >> 4, "done")
            return Officer(
                officer, written(officer), post, city, commands._gba_age_08008a30(state, officer),
                0 if wound == 0 else 1 if wound <= 4 else 2, idle=idle, task=task, **shown,
            )

        def town(city: int) -> City:
            owner = commands.gba_city_owner_force_080a8960(state, city)
            own = owner == force_id
            grade = 5 if own else state.gba_global_02013500_raw[_REPORT_GRID + force_id * 0x2B + city]
            fighting = commands._gba_city_blocked_080aa790(state, city) != 0
            page = 0 if fighting else grade
            numbers: dict[str, Any] = {
                name: commands.gba_city_report_level_080aac68(state, city, at)
                for name, at in _CITY_FIELDS.items() if commands._gba_info_city_field_visible_080c16e0(page, at)
            }
            idle = _listed(state, city, 0x30) if own else ()
            if own and not fighting:
                raw = state.get_city(city).gba_runtime_raw_record
                numbers["rank"] = raw[0x1D]
                numbers["prices"] = tuple(commands.gba_city_report_level_080aac68(state, city, at) for at in range(10, 15))
                numbers["investments"] = tuple(int.from_bytes(raw[at:at + 2], "little") for at in range(0x32, 0x3A, 2))
                pairs = [tuple(int.from_bytes(raw[at:at + 2], "little") for at in (start, start + 2)) for start in range(0x3A, 0x4A, 4)]
                numbers["policy_officers"] = tuple(tuple(officer for officer in pair if officer != NONE) for pair in pairs)
                numbers["free"] = tuple(person(officer, city, grade, False, False) for officer in _listed(state, city, 0x40))
                numbers["prisoners"] = tuple(person(officer, city, grade, False, False) for officer in _listed(state, city, 0x80))
            governor, officers = NONE, ()
            if fighting and not own:
                officers = UNKNOWN
            elif owner != 0xFF:
                governor = commands.gba_city_representative_officer_080abd14(state, city)
                officers = tuple(person(officer, city, grade, own, officer in idle) for officer in _listed(state, city, 0x10))
            return City(
                city, towns[city], NO_FORCE if owner == 0xFF else owner, grade, fighting, roads[city], areas[city], governor, officers=officers, **numbers,
            )

        def ruler(force: int) -> Force | None:
            """One line of ``0x080C2D74``."""
            head = commands.gba_force_valid_word_080609b0(state, force)
            if head == NONE:
                return None
            own = force == force_id
            wandering = commands.gba_force_status_gate_08061604(state, force) != 0
            return Force(
                force, written(head), UNKNOWN if own else commands.gba_force_relation_raw_08060b34(state, force, force_id),
                0 if own or wandering else commands.gba_force_alliance_term_08061da0(state, force_id, force),
                commands._gba_officer_city_byte_08006dc8(state, head),
            )

        def look(before: World | None = None, changed: Iterable[int] = ()) -> World:
            """The whole map; with ``before`` only the ``changed`` cities are read again."""
            date = bytes(state.gba_scenario_header_raw)  # 0x0201345C
            again = set(range(_CITIES)) if before is None else set(changed)
            cities = tuple(town(city) if city in again else before.cities[city] for city in range(_CITIES))
            forces = tuple(row for row in map(ruler, range(_FORCES)) if row is not None) if before is None else before.forces
            return World(int.from_bytes(date[:2], "little"), date[2], force_id, commands._gba_global_climate_08070ce4(state) != 0, cities, forces)

        def chief_cell() -> int:
            """The place of the own unit that the list of units calls 大将."""
            for unit in commands._gba_battle_ring(state, commands._gba_battle_byte_0200f450(state, 2)):
                if commands._gba_unit_half(state, unit, 0x1A) & _CHIEF:
                    place = commands._gba_unit_half(state, unit, 0x0A)
                    return (place & 0xFF) + (place >> 8) * 20
            return -1

        def envoy() -> tuple[int, int]:
            """His first two sentences name his ruler and what he wants."""
            talk = bytes(state.gba_diplomacy_scratch_0200ea94_raw)
            return talk[0x28], commands._gba_officer_owner_force_08006f48(state, int.from_bytes(talk[8:10], "little"))

        def question(detail: dict[str, Any], place: int = -1, defending: bool = False, again: bool = False) -> Question:
            """The sentence, the lines, the limits and the pictures of a question; nothing else of it.

            ``place``, ``defending`` and ``again`` are what the sentences before the question have told.
            """
            rows = next((detail[key] for key in detail if str(key).startswith("picker_rows_")), ())
            texts = (detail[key] for key in detail if str(key).startswith(("cli_", "title_")) and isinstance(detail[key], str))
            return Question(
                address=detail["stop_addr"], text=next(texts, ""),
                rows=tuple((row["id"] if "id" in row else row["city"], str(row.get("name", ""))) for row in rows),
                menu=tuple(str(line) for line in detail.get("menu_080c6478", ())),
                closed=tuple(detail.get("closed_080c6478", ())),
                cells=tuple(detail.get("cells", ())),
                marks=tuple((str(mark), cell) for mark, cell in dict(detail.get("mark_cells", {})).items()),
                low=detail.get("low_080b1064", 0), high=detail.get("high_080b1064", detail.get("limit_080af768", 0)),
                can_leave=bool(detail.get("can_leave", True)),
                map_lines=tuple(detail.get("map_lines", ())), unit_lines=tuple(detail.get("unit_lines", ())),
                offer_lines=tuple(detail.get("offer_lines", ())), place=place, defending=defending, again=again,
                chief_cell=chief_cell() if "unit_lines" in detail else -1, talk=envoy() if detail["stop_addr"] == _ENVOY_WAITS else None,
            )

        self.look = look
        self.question = question
