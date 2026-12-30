"""Plain values of the automatic player: what the gate ``auto_player_sight`` hands out and what the planner gives back.

Nothing here knows the running game.  A number the ROM does not show is ``UNKNOWN``; it cannot be compared or
calculated with, so a planner that forgets to ask stops at once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

NONE = 0xFFFF
NO_FORCE = -1


class _Unknown:
    __slots__ = ()

    def __repr__(self) -> str:
        return "unknown"

    def __reduce__(self) -> str:
        return "UNKNOWN"  # the one object of this module, also in a game that is loaded

    def __bool__(self) -> bool:
        raise TypeError("an unknown number has no truth value; ask with known()")


UNKNOWN = _Unknown()


def known(*values: Any) -> bool:
    return all(value is not UNKNOWN for value in values)


@dataclass(frozen=True)
class Officer:
    """One officer as the dossier ``0x080C26A0`` shows him: abilities from grade 3, loyalty from 4, skills from 5."""

    id: int
    name: str
    post: int  # 0 or 11 ruler, 9 governor, 2 軍師, 3 侍中, 1 将軍, 4 none, 5 free, 10 prisoner
    city_id: int
    age: int
    health: int  # 0 健康, 1 or 2 wounded
    leadership: Any = UNKNOWN
    martial: Any = UNKNOWN
    intelligence: Any = UNKNOWN
    politics: Any = UNKNOWN
    charm: Any = UNKNOWN
    loyalty: Any = UNKNOWN
    skills: Any = UNKNOWN  # frozenset of the 24 numbers of the second page
    idle: bool = False  # 行動 未; only for officers of the selected ruler
    task: str = ""

    @property
    def ruler(self) -> bool:
        return self.post in (0, 11)

    @property
    def governor(self) -> bool:
        return self.post == 9


@dataclass(frozen=True)
class City:
    """One city as the pages ``0x080C1AC8`` show it; soldiers, people and arms count in hundreds."""

    id: int
    name: str
    force_id: int
    grade: int
    fighting: bool
    neighbours: tuple[int, ...]
    area: int  # 方面
    governor_id: int
    population: Any = UNKNOWN
    gold: Any = UNKNOWN
    food: Any = UNKNOWN
    development: Any = UNKNOWN
    flood: Any = UNKNOWN
    commerce: Any = UNKNOWN
    tech: Any = UNKNOWN
    loyalty: Any = UNKNOWN
    soldiers: Any = UNKNOWN
    training: Any = UNKNOWN
    morale: Any = UNKNOWN
    horses: Any = UNKNOWN
    bows: Any = UNKNOWN
    strong_bows: Any = UNKNOWN
    repeaters: Any = UNKNOWN
    rams: Any = UNKNOWN
    catapults: Any = UNKNOWN
    officers: Any = ()  # a tuple; UNKNOWN for a foreign city that is fought for
    # From here on own cities only, and none that is fought for.
    free: Any = UNKNOWN  # 在野, a tuple of officers like the next
    prisoners: Any = UNKNOWN
    rank: Any = UNKNOWN  # +0x1D, the size that the harvests go by
    prices: tuple[int, ...] = ()  # 相場: rice sold for a coin, rice bought for a coin, bows, strong bows, horses
    investments: tuple[int, ...] = ()
    policy_officers: tuple[tuple[int, ...], ...] = ()

    @property
    def levels(self) -> tuple[Any, Any, Any, Any]:
        """The four investments in the order of the page ``0x0807812C``."""
        return self.development, self.flood, self.commerce, self.tech


@dataclass(frozen=True)
class Force:
    """One line of the list of rulers ``0x080C33C8``."""

    id: int
    name: str
    hostility: Any  # 敵対 toward the selected ruler, UNKNOWN for himself
    pact_months: int
    city_id: int


@dataclass(frozen=True)
class World:
    year: int
    month: int
    force_id: int
    advanced: bool  # 上級
    cities: tuple[City, ...]
    forces: tuple[Force, ...]

    def city(self, city_id: int) -> City:
        return self.cities[city_id]

    def own(self) -> list[City]:
        return [city for city in self.cities if city.force_id == self.force_id]

    def force(self, force_id: int) -> Force | None:
        return next((force for force in self.forces if force.id == force_id), None)

    def officer(self, officer_id: int) -> Officer | None:
        for city in self.cities:
            if city.force_id == self.force_id:
                others = () if city.fighting else (*city.free, *city.prisoners)
                for officer in (*city.officers, *others):
                    if officer.id == officer_id:
                        return officer
        return None


@dataclass(frozen=True)
class Question:
    """What the game asks in the middle of a turn, with the lists, limits and pictures that stand beside it."""

    address: int
    text: str
    rows: tuple[tuple[int, str], ...] = ()  # number and written name of each line of a list
    menu: tuple[str, ...] = ()
    closed: tuple[int, ...] = ()
    cells: tuple[int, ...] = ()
    marks: tuple[tuple[str, int], ...] = ()
    low: int = 0
    high: int = 0
    can_leave: bool = True
    map_lines: tuple[str, ...] = ()
    unit_lines: tuple[str, ...] = ()
    offer_lines: tuple[str, ...] = ()
    defending: bool = False  # the battle is for a city of the selected ruler
    chief_cell: int = -1  # the cell of the own commander in chief
    place: int = -1  # the city that is attacked or fought for
    talk: tuple[int, int] | None = None  # what an envoy has just asked for, 0x081E1CF4, and his ruler
    again: bool = False  # the same prisoner is asked about once more


@dataclass(frozen=True)
class Unit:
    """One unit of an army: up to three officers, men in hundreds, and the kind of troops of ``0x081E1C0C``."""

    officers: tuple[int, ...]
    men: int
    kind: int  # 0 歩兵, 1 騎兵, 2 弩, 3 強弩, 4 連弩


@dataclass(frozen=True)
class Order:
    """One command of the city menu, with everything the program answers to its questions."""

    part: str
    kind: str
    city_id: int
    target_id: int = -1
    officers: tuple[int, ...] = ()
    amount: int = 0
    choice: int = 0
    goods: tuple[tuple[str, int], ...] = ()
    units: tuple[Unit, ...] = ()
    subject: int = NONE


@dataclass
class Decision:
    """One entry of the diagnostic record: what a part chose, from which numbers, against what, and what came of it."""

    part: str
    chosen: str
    inputs: dict[str, Any] = field(default_factory=dict)
    score: float | None = None
    rejected: list[dict[str, Any]] = field(default_factory=list)
    month_index: int = 0
    city_id: int = -1
    target_id: int = -1
    ok: bool | None = None
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "month_index": self.month_index, "part": self.part, "chosen": self.chosen, "city": self.city_id, "target": self.target_id,
            "score": self.score, "inputs": {name: "unknown" if value is UNKNOWN else value for name, value in self.inputs.items()},
            "rejected": [{name: "unknown" if value is UNKNOWN else value for name, value in row.items()} for row in self.rejected],
            "ok": self.ok, "reason": self.reason,
        }
