"""Officers, men and stores on the way to the front, and the wounded on the way back."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from .auto_player_army import FOOT_SKILL
from .auto_player_home import food_need, gold_need, pantry
from .auto_player_route import ARMY, hostile, road
from .auto_player_values import NO_FORCE, City, Decision, Officer, Order

if TYPE_CHECKING:
    from .auto_player_plan import Planner

Steps = Iterator[tuple[Decision, Order]]
HOLDING = 3  # officers in a front city where no army gathers, at the most


def fighting_value(officer: Officer) -> int:
    return officer.leadership * 2 + officer.martial + 60 * (FOOT_SKILL in officer.skills) - 60 * officer.health


def home_value(officer: Officer) -> int:
    """Who stays in a quiet city: politics carries goods over the roads, charm brings gold and quiet, a general is missed at the front."""
    return min(officer.politics, 60) * 2 + officer.politics // 2 + officer.charm // 2 - officer.leadership - officer.martial // 2


def _wanted(plan: Planner, city: City) -> int:
    armies, cities = len(plan.brief.aims), len(plan.world.own())
    officers = sum(len(own.officers) for own in plan.world.own())
    if plan.brief.gathering(city) is not None:
        return ARMY
    # One more beside an empty city, who will walk in, as long as the armies are complete.
    land = 2 if officers > cities + ARMY * armies and any(plan.world.city(near).force_id == NO_FORCE for near in city.neighbours) else 1
    if not hostile(plan.world, city):
        return land
    return max(land, min(HOLDING, (officers - ARMY * armies) // max(1, cities - armies)))


def _goal(plan: Planner, city: City) -> int:
    """The front city that lacks officers most, the gathering cities before all others."""
    world = plan.world
    best, best_score = -1, 0.0
    for other in world.own():
        lack = _wanted(plan, other) - len(other.officers)
        if other.id == city.id or lack <= 0 or other.fighting:
            continue
        way = road(world, city.id, other.id)
        if not way:
            continue
        score = (lack + (8 if plan.brief.gathering(other) is not None else 0)) / (1 + len(way))
        if score > best_score:
            best, best_score = other.id, score
    return best


def rotation(plan: Planner) -> Steps:
    """移動: whoever a city can spare goes one city nearer to the front with its spare men; the wounded stay behind."""
    for start in sorted(plan.world.own(), key=lambda city: -plan.brief.steps.get(city.id, 0)):
        city = plan.world.city(start.id)
        spare = len(city.officers) - _wanted(plan, city)
        stays = max(city.officers, key=lambda officer: (home_value(officer), officer.id), default=None)
        idle = [officer for officer in city.officers if officer.idle and officer is not stays and officer.health == 0]
        if city.fighting or spare <= 0 or not idle:
            continue
        goal = _goal(plan, city)
        if goal < 0:
            continue
        way = road(plan.world, city.id, goal)
        idle.sort(key=lambda officer: (officer.ruler, -fighting_value(officer), officer.id))
        goes = tuple(officer.id for officer in idle if not officer.ruler)[:spare]
        if not goes:
            continue
        men, gold, food = (max(0, spare) for spare in _spares(plan, city))
        yield Decision(
            "rotation", "move", {
                "officers here": len(city.officers), "wanted here": _wanted(plan, city), "goal": goal, "roads": len(way),
                "wounded left": sum(officer.health > 0 for officer in city.officers), "men": men, "gold": gold, "food": food,
            }, float(spare),
        ), Order("rotation", "move", city.id, way[0], goes, goods=(
            ("soldiers", men), ("gold", gold), ("food", food), ("horses", city.horses), ("bows", city.bows), ("strong_bows", city.strong_bows),
            ("repeaters", city.repeaters),
        ))


def _needs(plan: Planner, city: City) -> tuple[int, int, int]:
    """Men, gold and rice that a city lacks: the gathering city most, a quiet one only for its next draft."""
    aim = plan.brief.gathering(city)
    gathers = aim is not None
    front = bool(hostile(plan.world, city))
    men = (max(aim.men if gathers else 0, plan.brief.guard.get(city.id, 0) + 30) if front else 0) - city.soldiers
    gold = gold_need(plan.world, city) + (2000 if gathers else 800 if front else 600) - city.gold
    food = (pantry(plan, city) if gathers else food_need(plan.world, city) + 1500) - city.food
    return men, gold, food


def _spares(plan: Planner, city: City) -> tuple[int, int, int]:
    """What a city gives away without missing it: a quiet one keeps the price of two drafts with their alms."""
    front = bool(hostile(plan.world, city))
    return (
        city.soldiers - plan.brief.guard.get(city.id, 0) - (30 if front else 0),
        city.gold - gold_need(plan.world, city) - (1600 if front else 1200),
        city.food - food_need(plan.world, city) - 2500 - (city.soldiers * 6 if front else 0),
    )


def urgent(plan: Planner) -> Steps:
    """The great loads go before the only officer of a quiet city turns to its people."""
    return supply(plan, 1000)


def supply(plan: Planner, least: int = 250) -> Steps:
    """輸送: at most one load a month and city, to the city that lacks most; it arrives in the same turn (``0x08092C6C``)."""
    for start in sorted(plan.world.own(), key=lambda city: -plan.brief.steps.get(city.id, 0)):
        city = plan.world.city(start.id)
        carriers = [officer for officer in city.officers if officer.idle]
        if city.fighting or not carriers or plan.brief.gathering(city) is not None or plan.memory.lately("supply", city.id, 1):
            continue
        carrier = max(carriers, key=lambda officer: (min(officer.politics, 60) - officer.leadership / 4, -officer.id))
        have = _spares(plan, city)
        rows = []
        for other in plan.world.own():
            if other.id == city.id or other.fighting:
                continue
            way = road(plan.world, city.id, other.id)
            if not way:
                continue
            lack = _needs(plan, other)
            load = tuple(max(0, min(mine, theirs)) for mine, theirs in zip(have, lack, strict=True))
            percent = 2 * carrier.politics - 10 * len(way)
            arrives = 100 if percent > 89 else max(0, percent)
            worth = (load[0] * 18 + load[1] + load[2] / 6) * arrives / 100
            rows.append((worth * (1.5 if plan.brief.gathering(other) is not None else 1), other, load, arrives, lack))
        rows = [row for row in rows if row[0] >= least]
        if not rows:
            continue
        rows.sort(key=lambda row: (-row[0], row[1].id))
        score, other, load, arrives, lack = rows[0]
        plan.memory.refused["supply", city.id] = plan.memory.month
        if arrives < 60:
            plan.note(
                "supply", "wait", {"carrier politics": carrier.politics, "arrives": arrives}, [], "too much is lost on the road", city=city.id, target=other.id)
            continue
        yield Decision(
            "supply", "transport", {"lacks": list(lack), "spare": list(have), "arrives": arrives}, score,
            [{"target": row[1].id, "score": round(row[0]), "why": "lower score"} for row in rows[1:4]],
        ), Order("supply", "transport", city.id, other.id, (carrier.id,), goods=(("soldiers", load[0]), ("gold", load[1]), ("food", load[2])))
