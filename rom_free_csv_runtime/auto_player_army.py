"""Armies of the automatic player: what they are worth, how they are made up, and the answers on the pages of a war.

``worth`` counts in hundreds of ordinary soldiers.  Losses in the melee ``0x080284DC`` go with the square of
``(leadership + drill + spirit + arms) * sqrt(men)``, so one hundred men of twice the quality are worth four hundred.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from .auto_player_values import NONE, City, Officer, Question, Unit, World, known

UNIT_MEN, UNITS, HEADS = 300, 5, 10  # 0x080B7288, packet +0x41 and +0x40
FOOT, HORSE, BOW, STRONG_BOW, REPEATER = range(5)
# No army of the player rides: the walls (terrain 5) are closed to cavalry, and 0x0805BA64 refuses it the cell.
FOOT_SKILL, FOOT_ARMS = 9, 150
SHOT = 50  # what bows of any kind add, with the ability or without
ORDINARY = 265  # the quality of an average unit of a computer ruler
UNSEEN_DRILL = 60  # taken for training and morale of a garrison whose page hides them
UNSEEN_ARMS = 50  # a third of the officers can fight on foot


def quality(officers: Sequence[Officer], kind: int, training: int, morale: int) -> int:
    lead = officers[0].leadership + sum(officer.leadership for officer in officers[1:]) // 2
    skilled = sum(FOOT_SKILL in officer.skills for officer in officers)
    arms = FOOT_ARMS * skilled // len(officers) if kind == FOOT else SHOT
    return lead + arms + training + morale


def _commanded(men: int, heads: int) -> float:
    """The men who count under the root: more than ten thousand to an officer count less."""
    troops = men * 100
    return (troops / 3 - max(0, troops // heads - 10000) / 4) / 100 * 3


def unit_worth(officers: Sequence[Officer], kind: int, men: int, training: int, morale: int) -> float:
    return _commanded(men, len(officers)) * (quality(officers, kind, training, morale) / ORDINARY) ** 2


def stocks(city: City) -> dict[int, int]:
    """The bows in the store of an own city."""
    return {BOW: city.bows, STRONG_BOW: city.strong_bows, REPEATER: city.repeaters}


def garrison_worth(city: City, store: dict[int, int] | None = None) -> float:
    """What stands behind the walls: ten officers and five units at the most, with whatever of them the pages show.

    The two estimates are fitted to the garrisons of the computer: the more officers a city has, the better its best are.
    """
    count = len(city.officers)
    if not known(city.soldiers):
        return 40.0 + 48 * min(count, 12)
    training = city.training if known(city.training) else UNSEEN_DRILL
    morale = city.morale if known(city.morale) else UNSEEN_DRILL
    if count and all(known(officer.leadership) for officer in city.officers):
        if all(known(officer.skills) for officer in city.officers):
            army = compose(city.officers, city.soldiers, store or {}, training, morale)
        else:
            plain = [replace(officer, skills=frozenset()) for officer in city.officers]
            army = compose(plain, city.soldiers, {}, training + UNSEEN_ARMS // 2, morale + UNSEEN_ARMS // 2)
        return sum(worth for _unit, worth in army)
    heads = max(1, min(HEADS, count))
    men = min(city.soldiers, UNIT_MEN * min(UNITS, heads))
    return _commanded(men, heads) * ((training + morale + 145) / ORDINARY) ** 2 * min(2.4, 0.3 + 0.24 * count)


def compose(
    officers: Iterable[Officer], men: int, store: dict[int, int], training: int, morale: int, *, units: int = UNITS, heads: int = HEADS,
    first: Officer | None = None,
) -> list[tuple[Unit, float]]:
    """The strongest army of these officers and men: every number of units and of archers among them is tried.

    ``store`` holds the bows of the city by the kind of troops; ``first`` is the chief whom the page has already named.
    """
    pool = sorted(officers, key=lambda o: (-o.leadership - 40 * (FOOT_SKILL in o.skills), o.id))
    if first is not None:
        pool = [first, *(officer for officer in pool if officer.id != first.id)]
    pool = pool[:heads]
    best: list[tuple[Unit, float]] = []
    best_worth = 0.0
    for count in range(1, min(units, len(pool)) + 1):
        share = min(UNIT_MEN, men // count)
        if share <= 0:
            break
        archers = [kind for kind in (REPEATER, STRONG_BOW, BOW) for _unit in range(min(count, store.get(kind, 0) // share))]
        for shooting in range(0, min(count, len(archers)) + 1):
            army = _arranged(pool, count, archers[:shooting], share, training, morale, first)
            worth = sum(value for _unit, value in army)
            if worth > best_worth:
                best, best_worth = army, worth
    return best


def _arranged(
    pool: list[Officer], count: int, archers: list[int], share: int, training: int, morale: int, first: Officer | None,
) -> list[tuple[Unit, float]]:
    kinds = [FOOT] * (count - len(archers)) + archers
    groups: list[list[Officer]] = []
    left = list(pool)
    for number, kind in enumerate(kinds):
        chief = left[0] if number == 0 and first is not None else max(
            left, key=lambda o: (o.leadership + (FOOT_ARMS // 2 if kind == FOOT and FOOT_SKILL in o.skills else 0), -o.id))
        left.remove(chief)
        groups.append([chief])
    for officer in left:  # each deputy goes where he adds most
        gains = []
        for number, (group, kind) in enumerate(zip(groups, kinds, strict=True)):
            if len(group) < 3 and not officer.ruler and not officer.governor:
                gain = unit_worth([*group, officer], kind, share, training, morale) - unit_worth(group, kind, share, training, morale)
                gains.append((gain, -number))
        if gains and max(gains)[0] > 0:
            groups[-max(gains)[1]].append(officer)
    return [
        (Unit(tuple(officer.id for officer in group), share, kind), unit_worth(group, kind, share, training, morale))
        for group, kind in zip(groups, kinds, strict=True)
    ]


# ---- the pages of a war ---------------------------------------------------------------------------------------------
@dataclass
class March:
    """An army on its way: what the pages of 戦争 are answered with."""

    source_id: int
    target_id: int
    units: tuple[Unit, ...]
    gold: int
    food: int


# Answers that never depend on the situation: a yes-or-no question (1 or 0), a row, NONE for the cancel key.
FIXED: dict[int, int] = {
    0x0801F278: 1,  # the order of the 戦争 command goes out
    0x080B00D8: 1,  # an event of the month asks for an order
    0x0809366A: 0,  # no scheme of the adviser in front of an attack
    0x08097B7E: 0, 0x08097B90: 1,  # a promised attack is not made
    0x0809893E: 0,  # an attacked city waits behind its walls
    0x0809850E: 1, 0x080982D2: 1, 0x08098308: 0, 0x0809824C: 1,  # an attacked city calls its ally
    0x08097E38: 1, 0x08097DFE: 1, 0x080986FC: 1, 0x080986C2: 1, 0x080985DA: 1,  # a second army that is formed goes out
    0x08098050: 0, 0x08098064: 1,  # an ally's call is refused
    0x0808EF3E: 0,  # the council's proposal is not discussed
    0x08005A7A: 1,  # a raid is resisted
    0x080B8DE8: 1, 0x080B70D2: 1,  # the army is formed; prisoners may escape without guards
    0x080B9B7E: NONE, 0x080B9BA6: 1,  # rams and catapults stay with the units that have them
    0x08049CEE: 0,  # the army stays as it is before a siege
    0x080488E6: 0, 0x08048C10: 0,  # no pits, no brushwood
    0x0804B4BC: 1, 0x0804B50A: 1,  # 委任: yes
    0x0804C8F2: 0,  # and nothing is taken back
    0x0804AF7C: 1,  # nobody left to order: the turn ends
    0x0804D080: 0, 0x08050594: 0,  # the castle is defended, and once more behind the broken gate
    0x0804EA96: 1, 0x0804E52E: 0, 0x0804EEAA: 1,  # the soldiers decide
    0x0802B0E6: NONE, 0x0802B204: 0, 0x0802B232: 0,  # no duels
    0x08030D9A: 1, 0x08030EA0: 1,  # who meets an enemy on the way attacks
    0x08059734: 0, 0x0805A310: 0,  # no surrender, no peace for money
    0x08057D02: 0, 0x08058582: 0, 0x080588AE: 0, 0x08059BA2: 0, 0x0805A1FE: 0,  # a retreat goes to the first city
    0x080BFEE6: 0, 0x0805DCBA: 0, 0x080B837C: 0,  # who leads after a loss, who commands the army
}


class Pages:
    """The army page ``0x080B8E10`` step by step: officers cell by cell, then men and kind row by row."""

    def __init__(self) -> None:
        self.seats: list[tuple[int, int]] | None = None
        self.rows: list[tuple[int, int]] = []
        self.officer = NONE
        self.men = 0
        self.turned = False

    def fill(self, units: Sequence[Unit], *, named: int = NONE) -> None:
        self.seats = [
            (row * 3 + place, officer) for row, unit in enumerate(units) for place, officer in enumerate(unit.officers) if officer != named
        ]
        self.rows, self.turned = [], False
        for row, unit in enumerate(units):
            self.rows.append((row * 3, unit.men))
            if unit.kind != FOOT:
                self.rows.append((row * 3 + 1, unit.kind))

    def seat(self, _question: Question) -> int:
        if not self.seats:
            return 15
        cell, self.officer = self.seats.pop(0)
        return cell

    def seated(self, question: Question) -> int:
        return [officer for officer, _name in question.rows].index(self.officer)

    def row(self, question: Question) -> int:
        """The kind steps on from foot to horse, bow, strong bow and repeater, past those the city has too few of, and back to foot."""
        while self.rows:
            cell, wanted = self.rows[0]
            if cell % 3 == 0:
                self.rows.pop(0)
                self.men = wanted
                return cell
            kinds = [word.rstrip("0123456789") for word in question.text.split()[-5:]]
            shown = question.menu[cell].split()[-1]
            kind = kinds.index(shown) if shown in kinds else FOOT
            if kind < wanted and not (kind == FOOT and self.turned):
                self.turned = True
                return cell
            self.rows.pop(0)
            self.turned = False
        self.seats = None
        return 2

    def count(self, question: Question) -> int:
        return max(question.low, min(question.high, self.men))


class Commander:
    """Answers every question that comes up in the middle of a turn, from the question and the map alone.

    ``help_from`` is the planner's word: which of the listed cities may send a second army, and with how many men.
    """

    def __init__(self, look: Callable[[], World], help_from: Callable[[World, int, Sequence[int], bool], tuple[int, int] | None]) -> None:
        self.look = look
        self.help_from = help_from
        self.march: March | None = None
        self.pages = Pages()
        self.helper: tuple[int, int] | None = None
        self.unit_cell = NONE
        self.handed: set[int] = set()  # cells of units that already obey the computer in this turn
        self.pointed = NONE  # the cell named last in the choice of the unit to hand over
        self.obeying: set[int] = set()  # cells of which that choice has said that the unit obeys already
        self.answers: dict[int, Callable[[Question], int]] = {
            0x08093CC4: lambda _q: self.march.target_id,
            0x080B8874: self._seat, 0x080B8640: self.pages.seated, 0x080B8C98: self.pages.row, 0x080B7326: self.pages.count,
            0x08093FCE: self._all_of_it, 0x08094032: self._all_of_it,
            0x080940CC: lambda q: min(q.high, self.march.gold), 0x08094164: lambda q: min(q.high, max(1, self.march.food)),
            0x08097CE0: self._second_army, 0x08098822: self._relief,
            0x08097D20: self._from_there, 0x080985BA: self._from_there,
            0x0809822E: lambda q: q.rows[0][0],
            0x080478D0: self._first_cell, 0x0804807C: self._first_cell,
            0x0804C264: self._unit_to_order, 0x0804BE5C: self._own_cell,
            0x08032F54: self._hand_over, 0x0804B586: self._cell_to_hand_over, 0x0804B474: self._stays_handed_over,
            0x08059D90: lambda q: int(not q.defending),  # a garrison may march off; the own city stays closed
            0x0808C234: self._prisoner, 0x0805169A: self._prisoner, 0x0808CBE2: self._captured_ruler,
            0x080965B4: self._best_row, 0x080AF800: self._best_row, 0x0804F0AE: self._next_fighter,
        }

    def answer(self, question: Question) -> int:
        if question.address in FIXED:
            return FIXED[question.address]
        reply = self.answers.get(question.address)
        if reply is None:
            raise LookupError(f"the player has no answer at 0x{question.address:08X}: {question.text} {question.menu}")
        return reply(question)

    def start(self, march: March) -> None:
        self.march, self.helper = march, None
        self.pages.fill(march.units)

    def finish(self) -> None:
        self.march = None
        self.pages.seats = None

    @staticmethod
    def _all_of_it(question: Question) -> int:
        return question.high

    # ---- the army page
    def _seat(self, question: Question) -> int:
        """An army nobody has planned yet: the relief of a city, a second army, or an attacked city that forms up."""
        if self.pages.seats is None:
            world = self.look()
            named = question.menu[0].split()[-1] != "－－－"
            if self.helper is not None:
                city, men = world.city(self.helper[0]), self.helper[1]
                officers = [officer for officer in city.officers if officer.idle and not officer.ruler and not officer.governor]
                army = compose(officers, men, stocks(city), city.training, city.morale, units=3, heads=5)
                self.pages.fill([unit for unit, _worth in army])
                self.helper = None
            else:
                city = world.city(question.place)
                first = next((officer for officer in city.officers if named and officer.id == city.governor_id), None)
                army = compose(city.officers, city.soldiers, stocks(city), city.training, city.morale, first=first)
                self.pages.fill([unit for unit, _worth in army], named=first.id if first is not None else NONE)
        return self.pages.seat(question)

    def _second_army(self, question: Question) -> int:
        return self._helped(question, True)

    def _relief(self, question: Question) -> int:
        return self._helped(question, False)

    def _helped(self, question: Question, attack: bool) -> int:
        world = self.look()
        place = question.place
        near = [city for city in world.city(place).neighbours if world.city(city).force_id == world.force_id]
        if attack and self.march is not None:
            near = [city for city in near if city != self.march.source_id]
        self.helper = self.help_from(world, place, near, attack)
        return int(self.helper is not None)

    def _from_there(self, _question: Question) -> int:
        self.pages.seats = None
        return self.helper[0]

    # ---- the battle: the army stands up, then its commander hands it over to the computer
    @staticmethod
    def _first_cell(question: Question) -> int:
        return question.cells[0]

    def _next_unit(self, question: Question) -> int:
        cell = next((cell for cell in question.cells if cell not in self.handed), NONE)
        if cell == NONE:
            self.handed = {NONE}
        return cell

    def _unit_to_order(self, question: Question) -> int:
        self.handed.add(self.unit_cell)  # asked again without the unit's own question: it refused
        self.unit_cell = self._next_unit(question)
        return self.unit_cell

    def _own_cell(self, _question: Question) -> int:
        """The unit's own cell opens its menu, once; the cancel key goes back to the choice of units."""
        cell, self.unit_cell = self.unit_cell, NONE
        return cell

    def _hand_over(self, question: Question) -> int:
        self.obeying = set()
        return question.menu.index("委任")

    def _cell_to_hand_over(self, question: Question) -> int:
        """The cell of the commander in chief hands over the whole army; without him the units follow one by one.

        When a unit has joined an army that obeys already, only that unit is left: the others say so.
        """
        left = [cell for cell in question.cells if cell not in self.obeying]
        if question.chief_cell in left:
            self.pointed = question.chief_cell
            return self.pointed
        self.pointed = next((cell for cell in left if self.obeying or cell not in self.handed), NONE)
        self.handed.add(self.pointed)
        return self.pointed

    def _stays_handed_over(self, _question: Question) -> int:
        """``0x0804B474`` offers to take the command back."""
        self.obeying.add(self.pointed)
        return 0

    # ---- after the battle
    @staticmethod
    def _prisoner(question: Question) -> int:
        """登用; who refuses is jailed (捕虜)."""
        return 2 if question.again else 0

    @staticmethod
    def _captured_ruler(question: Question) -> int:
        """登用 where it is offered, otherwise or after a refusal 処断."""
        last = len(question.menu) - 1
        return 0 if last == 2 and not question.again else last

    def _best_row(self, question: Question) -> int:
        """Governors and heirs: the officer who makes the best governor."""
        world = self.look()
        officers = [world.officer(officer) for officer, _name in question.rows]
        return max(range(len(officers)), key=lambda row: (governing(officers[row]) if officers[row] is not None else 0, -row))

    @staticmethod
    def _next_fighter(question: Question) -> int:
        """The first officer who has no place yet: ``0x080AEB52`` keeps the named ones in the list and takes nobody twice."""
        return next(row for row, (_officer, name) in enumerate(question.rows) if not name.endswith("配置済"))


def governing(officer: Officer) -> int:
    return officer.charm * 2 + officer.leadership + officer.politics
