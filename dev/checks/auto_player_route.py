"""The way to one country: what the player remembers, what each city must hold back, and which city is taken next.

Every other part serves the aims that ``choose_aims`` names, one for each army: the city to take, the own city the army
gathers in, and the men that are needed there.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .auto_player_army import UNIT_MEN, UNITS, compose, garrison_worth, stocks
from .auto_player_values import NO_FORCE, City, Officer, World, known

PLENTY = 1.5  # how many times the men that are asked for make a quiet city stop drafting
STALE = 6  # months after which a report no longer decides an attack
EDGE = 1.1  # how much stronger than the garrison an army has to be
RELIEF = 0.25  # the part of a neighbour's garrison that is counted as help
PATIENCE = 4  # months after which an aim that has not been reached loses its preference
ARMY = 12  # officers beyond one for each city that make up one more army
ROAD = 0.25  # what every road costs that the officers of the army still have to go


@dataclass
class Memory:
    """What the player has seen and done in earlier months."""

    month: int = 0
    seen: dict[int, tuple[int, City]] = field(default_factory=dict)
    quiet: dict[int, City] = field(default_factory=dict)  # how a city looked when it was last not fought for
    beaten: dict[int, tuple[int, int]] = field(default_factory=dict)  # city: lost attacks, month of the last
    refused: dict[tuple[str, int], int] = field(default_factory=dict)  # part and city or officer: month of a refusal
    declined: dict[int, int] = field(default_factory=dict)  # officer: how often he would not serve
    drafted: dict[int, int] = field(default_factory=dict)
    aimed: dict[int, tuple[int, int]] = field(default_factory=dict)  # city: months as the aim, the last of them

    def look_at(self, world: World) -> None:
        for city in world.cities:
            if not city.fighting:
                self.quiet[city.id] = city
            if city.force_id != world.force_id and known(city.soldiers):
                self.seen[city.id] = (self.month, city)

    def report(self, city: City) -> tuple[City | None, int]:
        """The last page with numbers and its age; a page from before a change of ruler is worth nothing."""
        month, page = self.seen.get(city.id, (0, None))
        if page is None or page.force_id != city.force_id:
            return None, 99
        return page, self.month - month

    def lately(self, part: str, subject: int, months: int) -> bool:
        return self.month - self.refused.get((part, subject), -99) < months


@dataclass(frozen=True)
class Aim:
    source_id: int
    target_id: int
    need: float  # worth of the army that has to leave
    ready: float  # worth of the army that could leave now
    men: int  # hundreds of men the gathering city wants
    score: float


@dataclass
class Brief:
    """One month's view of the war, renewed after every order."""

    world: World
    memory: Memory
    threat: dict[int, float] = field(default_factory=dict)
    unseen: dict[int, bool] = field(default_factory=dict)
    guard: dict[int, int] = field(default_factory=dict)
    steps: dict[int, int] = field(default_factory=dict)
    enough: bool = False  # more men than the armies and the guards ask for
    aims: tuple[Aim, ...] = ()
    before: tuple[Aim, ...] = ()  # the aims of the month before

    def gathering(self, city: City) -> Aim | None:
        """The aim of the army that gathers in this city."""
        return next((aim for aim in self.aims if aim.source_id == city.id), None)


def hostile(world: World, city: City) -> list[City]:
    """The neighbours whose ruler has no treaty with the player."""
    near = [world.city(neighbour) for neighbour in city.neighbours]
    return [other for other in near if other.force_id not in (NO_FORCE, world.force_id) and not _pact(world, other.force_id)]


def _pact(world: World, force_id: int) -> bool:
    force = world.force(force_id)
    return force is not None and force.pact_months > 0


def fronts(world: World) -> list[City]:
    return [city for city in world.own() if hostile(world, city)]


def attack_worth(memory: Memory, city: City) -> tuple[float, bool]:
    """What may come out of a foreign city: nine tenths of its men, five units at the most.  True when it is only supposed."""
    page, _age = memory.report(city)
    return 0.9 * garrison_worth(memory.quiet[city.id] if page is None else page), page is None


def drill(city: City) -> float:
    """The worth of one hundred men of an own city behind walls."""
    if city.soldiers <= 0 or not city.officers:
        return 0.5
    return max(0.35, garrison_worth(city, stocks(city)) / min(city.soldiers, led_by(city)))


def led_by(city: City) -> int:
    """The most men that the officers of a city can lead behind its walls."""
    return UNIT_MEN * min(UNITS, len(city.officers))


def survey(world: World, memory: Memory, before: tuple[Aim, ...]) -> Brief:
    """Threat, guard and distance to the front for every own city, then the aims of the month."""
    brief = Brief(world, memory, before=before)
    for city in world.own():
        near = [attack_worth(memory, other) for other in hostile(world, city)]
        brief.threat[city.id] = max((worth for worth, _supposed in near), default=0.0)
        brief.unseen[city.id] = any(supposed for _worth, supposed in near)
        if city.fighting:  # nothing goes in or out, and nobody knows how many are left
            brief.guard[city.id] = 0
            continue
        # Behind walls three quarters of the attacker's worth are enough to be left alone.
        guard = int(0.75 * brief.threat[city.id] / drill(city)) if near else 0
        # What cannot be held anyway is not held: the men go to the army.
        brief.guard[city.id] = min(guard, led_by(city)) if 2 * min(city.soldiers, led_by(city)) >= guard else 0
    brief.steps = _steps(world, [city.id for city in fronts(world)])
    brief.aims = choose_aims(brief)
    wanted = sum(max(brief.guard[city.id] + 30, aim.men if (aim := brief.gathering(city)) is not None else 0) for city in fronts(world) if not city.fighting)
    brief.enough = sum(city.soldiers for city in world.own() if not city.fighting) > PLENTY * wanted
    return brief


def _steps(world: World, starts: list[int]) -> dict[int, int]:
    """The number of own roads to the nearest of the cities."""
    steps = {city: 0 for city in starts}
    line = deque(starts)
    while line:
        at = line.popleft()
        for near in world.city(at).neighbours:
            if near not in steps and world.city(near).force_id == world.force_id:
                steps[near] = steps[at] + 1
                line.append(near)
    return steps


def road(world: World, start: int, goal: int) -> list[int]:
    """The shortest way over own cities without a battle, without the start; empty when there is none."""
    came: dict[int, int] = {start: start}
    line = deque([start])
    while line:
        at = line.popleft()
        if at == goal:
            way = []
            while at != start:
                way.append(at)
                at = came[at]
            return way[::-1]
        for near in world.city(at).neighbours:
            if near not in came and world.city(near).force_id == world.force_id and not world.city(near).fighting:
                came[near] = at
                line.append(near)
    return []


def fighters(city: City) -> list[Officer]:
    """Who may leave with an army while the ruler and the governor stay."""
    return [officer for officer in city.officers if officer.idle and not officer.ruler and not officer.governor and officer.health < 2]


def army_ready(city: City, men: int) -> list[tuple[Any, float]]:
    """The best army of a city.  The governor leads it where that adds a quarter, the ruler where it adds a half; somebody stays."""
    if men <= 0:
        return []
    pool, store = fighters(city), stocks(city)
    army = compose(pool, men, store, city.training, city.morale)
    for chief in city.officers:
        if not (chief.ruler or chief.id == city.governor_id) or not chief.idle or chief.health or len(city.officers) < 2:
            continue
        others = sorted(pool, key=lambda officer: (-officer.leadership, officer.id))
        if len(others) == len(city.officers) - 1:
            others.pop()
        led = compose([chief, *others], men, store, city.training, city.morale, first=chief)
        if _worth(led) > _worth(army) * (1.5 if chief.ruler else 1.25):
            army = led
    return army


def _worth(army: list[tuple[Any, float]]) -> float:
    return sum(worth for _unit, worth in army)


def defence_worth(world: World, memory: Memory, target: City) -> tuple[float, bool, int]:
    """The garrison and what its ruler's strongest neighbouring city can send; supposed; age of the report."""
    page, age = memory.report(target)
    garrison, supposed = garrison_worth(target if page is None else page), page is None
    help_near = [
        attack_worth(memory, world.city(near))[0] for near in target.neighbours if world.city(near).force_id == target.force_id
    ]
    return garrison + RELIEF * max(help_near, default=0.0), supposed, age


def city_value(world: World, target: City) -> float:
    """What a city is worth: its people and stores where they are known, the end of a ruler, a shorter front."""
    people = target.population if known(target.population) else 800
    stores = (target.gold + target.food) / 40 if known(target.gold, target.food) else 60
    last = sum(city.force_id == target.force_id for city in world.cities) == 1
    outside = sum(world.city(near).force_id not in (world.force_id, NO_FORCE) for near in target.neighbours)
    return 200 + people / 5 + stores + (300 if last else 0) - 60 * outside


def choose_aims(brief: Brief) -> tuple[Aim, ...]:
    """One border pair for every army that the officers of the realm make up, the best value for the men it asks first."""
    own = brief.world.own()
    spare = sum(len(city.officers) for city in own) - len(own)
    aims: list[Aim] = []
    called: set[int] = set()  # cities whose officers an earlier army takes
    for _army in range(max(1, spare // ARMY)):
        aim = _best_aim(brief, aims, called)
        if aim is None:
            break
        aims.append(aim)
        called.update(muster(brief.world, aim.source_id, called)[1])
    return tuple(aims)


def muster(world: World, start: int, called: set[int]) -> tuple[int, list[int]]:
    """How many roads the officers of an army have to come from, and the cities they come from; one stays in each."""
    steps, line, officers, cities = {start: 0}, deque([start]), 0, []
    far = 0
    while line and officers < ARMY - 2:
        at = line.popleft()
        spare = len(world.city(at).officers) - 1
        if at not in called and spare > 0:
            officers += spare
            cities.append(at)
            far = steps[at]
        for near in world.city(at).neighbours:
            if near not in steps and world.city(near).force_id == world.force_id and not world.city(near).fighting:
                steps[near] = steps[at] + 1
                line.append(near)
    return far, cities


def _best_aim(brief: Brief, aims: list[Aim], called: set[int]) -> Aim | None:
    world, memory = brief.world, brief.memory
    reserve = sum(max(0, city.soldiers - brief.guard[city.id]) for city in world.own() if not city.fighting)
    sources, targets = {aim.source_id for aim in aims}, {aim.target_id for aim in aims}
    old_sources, old_targets = {aim.source_id for aim in brief.before}, {aim.target_id for aim in brief.before}
    best: Aim | None = None
    for source in fronts(world):
        if source.fighting or source.id in sources:
            continue
        far = muster(world, source.id, called)[0]
        for target in hostile(world, source):
            if target.fighting or target.id in targets:
                continue
            supposed = memory.report(target)[0] is None
            need, guard = need_against(brief, source, target)
            army = army_ready(source, source.soldiers - guard)
            ready = sum(worth for _unit, worth in army)
            each = drill(source) * 1.2
            if ready > 0 and len(fighters(source)) >= ARMY // 2:  # the army stands there and shows what it is worth
                each = min(each, 1.2 * ready / (source.soldiers - guard))
            men = int(need / each) + guard
            missing = max(0.0, men - source.soldiers)
            score = city_value(world, target) / (100 + need + 1.5 * missing + (200 if supposed else 0)) / (1 + ROAD * far)
            if missing > reserve:
                score /= 2
            score *= 0.5 + min(1.0, ready / need)  # where the army stands already
            waited, last = memory.aimed.get(target.id, (0, -99))
            if waited > PATIENCE and memory.month - last < 12:
                score *= max(0.3, 1 - 0.1 * (waited - PATIENCE))
            else:  # and a plan once made is kept
                score *= (1.3 if target.id in old_targets else 1) * (1.3 if source.id in old_sources else 1)
            if best is None or score > best.score:
                best = Aim(source.id, target.id, need, ready, men, score)
    return best


def need_against(brief: Brief, source: City, target: City) -> tuple[float, int]:
    """The worth an army has to have against a city, more after every lost attack of the last year; and the guard at home."""
    strength, _supposed, _age = defence_worth(brief.world, brief.memory, target)
    lost, when = brief.memory.beaten.get(target.id, (0, 0))
    need = strength * EDGE * (1 + 0.25 * lost if brief.memory.month - when < 12 else 1) + 20
    return need, _guard_without(brief, source, target)


def _guard_without(brief: Brief, source: City, target: City) -> int:
    """The guard of a city whose army is out: never more than a quarter, the army is the best guard while it wins."""
    near = [attack_worth(brief.memory, other)[0] for other in hostile(brief.world, source) if other.id != target.id]
    return int(min(source.soldiers / 4, 0.3 * max(near, default=0.0) / drill(source)))
