"""New officers, the temper of the old ones, and who governs."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from .auto_player_home import gold_need
from .auto_player_route import hostile, road
from .auto_player_supply import fighting_value
from .auto_player_values import Decision, Officer, Order

if TYPE_CHECKING:
    from .auto_player_plan import Planner

Steps = Iterator[tuple[Decision, Order]]
RECRUITER = 2  # the ability 人材
PATIENCE = 3  # who has refused so often is not worth a journey
FAR = 3


def usefulness(officer: Officer) -> int:
    return officer.leadership * 2 + officer.martial + officer.intelligence + officer.politics + officer.charm


def recruiting(plan: Planner) -> Steps:
    """登用: free officers and prisoners in the own cities."""
    for start in plan.world.own():
        city = plan.world.city(start.id)
        if city.fighting:
            continue
        targets = sorted((*city.free, *city.prisoners), key=lambda officer: (-usefulness(officer), officer.id))
        for target in targets:
            city = plan.world.city(start.id)
            actors = [officer for officer in city.officers if officer.idle and RECRUITER in officer.skills]
            if not actors:
                if targets:
                    plan.note("recruiting", "wait", {"target": target.id, "worth": usefulness(target)}, [], "nobody free has the ability 人材", city=city.id)
                break
            actor = max(actors, key=lambda officer: (officer.politics - officer.leadership // 4, -officer.id))
            numbers = {"worth": usefulness(target), "loyalty": target.loyalty, "politics": actor.politics, "prisoner": target.post == 10}
            yield Decision("recruiting", "recruit", numbers, float(usefulness(target))), Order(
                "recruiting", "recruit", city.id, city.id, (actor.id,), subject=target.id)
            if not plan.last_ok:
                plan.memory.declined[target.id] = plan.memory.declined.get(target.id, 0) + 1


def hunting(plan: Planner) -> Steps:
    """移動: a recruiter with nobody to talk to goes where free officers or prisoners wait and nobody has the ability."""
    going: set[int] = set()
    for start in plan.world.own():
        city = plan.world.city(start.id)
        if city.fighting or any(RECRUITER in officer.skills for officer in city.officers):
            continue
        waiting = [officer for officer in (*city.free, *city.prisoners) if plan.memory.declined.get(officer.id, 0) < PATIENCE]
        if not waiting:
            continue
        rows = []
        for other in plan.world.own():
            if other.fighting or len(other.officers) < 2 or other.id in going:
                continue
            idle = [officer for officer in other.officers if officer.idle and not officer.ruler and officer.health == 0 and RECRUITER in officer.skills]
            if not idle or other.free or other.prisoners:
                continue
            way = road(plan.world, other.id, city.id)
            if 0 < len(way) <= FAR:
                actor = max(idle, key=lambda officer: (officer.politics - officer.leadership // 4, -officer.id))
                rows.append((len(way), fighting_value(actor), actor.id, other, way, actor))
        if not rows:
            plan.note("hunting", "wait", {"waiting": len(waiting), "worth": max(map(usefulness, waiting))}, [], "no recruiter near", city=city.id)
            continue
        roads, _value, _id, other, way, actor = min(rows, key=lambda row: row[:3])
        going.add(city.id)
        yield Decision(
            "hunting", "move", {"waiting": len(waiting), "worth": max(map(usefulness, waiting)), "goal": city.id, "roads": roads, "politics": actor.politics},
            float(sum(map(usefulness, waiting))) / roads,
        ), Order("hunting", "move", other.id, way[0], (actor.id,))


def searching(plan: Planner) -> Steps:
    """捜索: officers with nothing else to do behind the front look for free ones, one in each area."""
    world = plan.world
    own = world.own()
    if sum(len(city.officers) for city in own) >= 9 * len(own):
        return
    areas = sorted({city.area for city in own})
    for area in areas:
        if plan.memory.lately("search", area, 4):
            continue
        rows = []
        for city in plan.world.own():
            if city.fighting or len(city.officers) < 2:
                continue
            rows += [(officer.politics - officer.leadership // 2, -officer.id, officer, city) for officer in city.officers if officer.idle and not officer.ruler and RECRUITER in officer.skills]
        if not rows:
            return
        score, _id, officer, city = max(rows, key=lambda row: row[:2])
        place = next(other for other in plan.world.cities if other.area == area)
        plan.memory.refused["search", area] = plan.memory.month
        yield Decision("searching", "search", {"area": area, "politics": officer.politics, "officers": sum(len(c.officers) for c in own)}, float(score)), Order(
            "searching", "search", city.id, place.id, (officer.id,))


def rewards(plan: Planner) -> Steps:
    """褒美: gold for those who might listen to another ruler."""
    for start in plan.world.own():
        city = plan.world.city(start.id)
        bitter = [officer for officer in city.officers if not officer.ruler and officer.loyalty < 78 and not plan.memory.lately("reward", officer.id, 2)][:10]
        if city.fighting or not bitter:
            continue
        gold = city.gold - gold_need(plan.world, city) - 300
        each = min(100, gold // len(bitter))
        numbers = {"officers": len(bitter), "lowest loyalty": min(officer.loyalty for officer in bitter), "gold": city.gold, "gold each": each}
        if each < 40:
            plan.note("rewards", "wait", numbers, [], "not enough gold", city=city.id)
            continue
        for officer in bitter:
            plan.memory.refused["reward", officer.id] = plan.memory.month
        yield Decision("rewards", "reward", numbers, float(each)), Order("rewards", "reward", city.id, city.id, tuple(officer.id for officer in bitter), each)


def governors(plan: Planner) -> Steps:
    """任命: in a front city the governor should be somebody the army does not need."""
    ruler_city = next((city for city in plan.world.own() if any(officer.ruler for officer in city.officers)), None)
    if ruler_city is None or ruler_city.fighting:
        return
    for start in plan.world.own():
        city = plan.world.city(start.id)
        now = next((officer for officer in city.officers if officer.governor), None)
        if city.fighting or now is None or len(city.officers) < 4 or not hostile(plan.world, city) or plan.memory.lately("govern", city.id, 6):
            continue
        others = sorted(
            (officer for officer in city.officers if not officer.ruler and officer is not now and fighting_value(officer) < fighting_value(now) - 20),
            key=lambda officer: (fighting_value(officer) - officer.charm, officer.id),
        )
        if not others:
            continue
        plan.memory.refused["govern", city.id] = plan.memory.month
        yield Decision(
            "governors", "appoint", {"for the army now": fighting_value(now), "then": fighting_value(others[0]), "charm then": others[0].charm},
            float(fighting_value(now) - fighting_value(others[0])),
        ), Order("governors", "govern", ruler_city.id, city.id, tuple(officer.id for officer in others[:5]))
