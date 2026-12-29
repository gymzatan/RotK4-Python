"""Reports, attacks, help and empty cities."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

from .auto_player_army import UNIT_MEN
from .auto_player_route import STALE, army_ready, defence_worth, fighters, fronts, hostile
from .auto_player_values import NO_FORCE, City, Decision, Officer, Order, World, known

if TYPE_CHECKING:
    from .auto_player_plan import Planner

Steps = Iterator[tuple[Decision, Order]]
SPY = 1  # the ability 情報
FOOD_A_HUNDRED = 22  # rice for a hundred men for a siege of two months
CLAIMS_LEAVE = 1  # officers beyond one for each city, below which no empty city is taken in


def spying(plan: Planner) -> Steps:
    """密偵 into every area with a hostile neighbour whose numbers are missing or old."""
    world, memory = plan.world, plan.memory
    wanted: dict[int, float] = {}
    targets = {aim.target_id for aim in plan.brief.aims}
    for city in fronts(world):
        for other in hostile(world, city):
            _page, age = memory.report(other)
            if other.grade < 2 and age >= 2:
                wanted[other.area] = wanted.get(other.area, 0) + min(age, 12) + (30 if other.id in targets else 0)
    for area, weight in sorted(wanted.items(), key=lambda row: (-row[1], row[0])):
        if memory.lately("spy", area, 3):
            continue
        best: tuple[float, City, Officer, City] | None = None
        rejected = []
        for city in plan.world.own():
            aim = plan.brief.gathering(city)
            if city.fighting or aim is not None and aim.ready >= aim.need and memory.report(world.city(aim.target_id))[1] <= STALE:
                continue  # an army that is ready leaves as it is
            place = next((other for other in map(plan.world.city, city.neighbours) if other.area == area), None)
            for officer in city.officers:
                if not officer.idle or SPY not in officer.skills or officer.ruler or len(city.officers) < 2:
                    continue
                score = officer.politics - officer.leadership / 2 - (0 if place is not None else 25)
                row = (score, city, officer, place or next(other for other in plan.world.cities if other.area == area))
                if officer.politics < 35:
                    rejected.append({"officer": officer.id, "politics": officer.politics, "why": "learns too little"})
                elif best is None or score > best[0]:
                    best = row
        if best is None:
            plan.note("spying", "nobody goes", {"area": area, "weight": weight}, rejected, "nobody has the ability 情報")
            continue
        score, city, officer, place = best
        yield Decision(
            "spying", "spy", {"area": area, "weight": weight, "politics": officer.politics, "city grade": place.grade}, score, rejected[:4],
        ), Order("spying", "spy", city.id, place.id, (officer.id,), 3)
        if not plan.last_ok:
            memory.refused["spy", area] = memory.month


def attack(plan: Planner) -> Steps:
    """戦争 wherever an army is strong enough for a garrison that is known; the best value for the men first."""
    tried: set[tuple[int, int]] = set()
    while plan.open:
        world, memory = plan.world, plan.memory
        rows = []
        for source in fronts(world):
            if source.fighting:
                continue
            for target in hostile(world, source):
                if target.fighting or (source.id, target.id) in tried:
                    continue
                rows.append(_weighed(plan, source, target))
        ready = [row for row in rows if not row["why"]]
        if not ready:
            for row in sorted(rows, key=lambda row: -row["score"])[:6]:
                plan.note("attack", "wait", {name: value for name, value in row.items() if name not in ("army", "why")}, [], row["why"],
                          city=row["source"], target=row["target"])
            return
        ready.sort(key=lambda row: -row["score"])
        row = ready[0]
        tried.add((row["source"], row["target"]))
        source = world.city(row["source"])
        units = tuple(unit for unit, _worth in row["army"])
        men = sum(unit.men for unit in units)
        yield Decision(
            "attack", "war", {name: value for name, value in row.items() if name not in ("army", "why")}, row["score"],
            [{"source": other["source"], "target": other["target"], "score": other["score"], "why": other["why"] or "less value"} for other in rows if other is not row][:6],
        ), Order(
            "attack", "war", row["source"], row["target"], tuple(officer for unit in units for officer in unit.officers), men,
            goods=(("gold", min(source.gold // 5, 300)), ("food", min(source.food * 9 // 10, men * FOOD_A_HUNDRED))), units=units,
        )


def _weighed(plan: Planner, source: City, target: City) -> dict:
    world, memory, brief = plan.world, plan.memory, plan.brief
    page, age = memory.report(target)
    strength, supposed, _age = defence_worth(world, memory, target)
    need, guard = plan.need(source, target)
    men = min(source.soldiers - guard, source.food * 9 // 10 // 11)
    army = army_ready(source, men)
    ready = sum(worth for _unit, worth in army)
    why = ""
    if not army:
        why = "no food" if source.food < 100 else "no men" if men <= 0 else "no officers"
    elif ready < need * (1.1 if supposed or age > STALE else 1):
        why = "no report" if supposed or age > STALE else "too weak"
    return {
        "source": source.id, "target": target.id, "army": army, "why": why, "score": round(plan.value(target) / (100 + need), 3),
        "garrison": page.soldiers if page is not None else target.soldiers, "training": page.training if page is not None else target.training,
        "morale": page.morale if page is not None else target.morale, "report age": age if page is not None else target.soldiers,
        "strength": round(strength), "need": round(need), "ready": round(ready), "men": men, "guard": guard, "food": source.food,
        "threat": round(brief.threat.get(source.id, 0)),
    }


def second_army(plan: Planner, world: World, place: int, near: Sequence[int], attacking: bool) -> tuple[int, int] | None:
    """Which neighbouring own city sends up to three units more, and with how many men."""
    best: tuple[int, int, int] | None = None
    for city in map(world.city, near):
        if city.fighting or not fighters(city):
            continue
        guard = plan.brief.guard.get(city.id, 0)
        spare = city.soldiers - (guard if attacking else guard // 2)
        men = min(spare, UNIT_MEN * min(3, len(fighters(city))))
        if men >= 60 and (best is None or men > best[0]):
            best = (men, -city.id, city.id)
    plan.note(
        "help", "second army" if best else "none", {"place": place, "attacking": attacking, "near": list(near), "men": best[0] if best else 0},
        [], "" if best else "no neighbour has men to spare",
    )
    return (best[2], best[0]) if best else None


def empty_cities(plan: Planner) -> Steps:
    """A city without a ruler belongs to whoever walks in first; every one of them brings people to draft."""
    while plan.open:
        world = plan.world
        spare = sum(len(city.officers) for city in world.own()) - len(world.own())  # beyond one for each city
        rows = []
        for source in world.own():
            idle = [officer for officer in source.officers if officer.idle and not officer.ruler]
            if source.fighting or not idle or len(source.officers) < 2:
                continue
            for target in map(world.city, source.neighbours):
                if target.force_id != NO_FORCE or target.fighting or plan.memory.lately("claim", target.id, 2):
                    continue
                enemies = len([near for near in map(world.city, target.neighbours) if near.force_id not in (NO_FORCE, world.force_id)])
                if enemies and spare < 3:
                    continue
                people = target.population if known(target.population) else 0
                score = 100 - 30 * enemies + people / 50 + 5 * len(source.officers)
                rows.append((score, source, target, enemies, idle))
        if not rows or spare < CLAIMS_LEAVE:
            return
        rows.sort(key=lambda row: (-row[0], row[1].id, row[2].id))
        score, source, target, enemies, idle = rows[0]
        # The weakest general goes first: he governs, the others fight.
        goes = min(idle, key=lambda officer: (officer.leadership + officer.martial + 200 * officer.governor, officer.id))
        guard = plan.brief.guard.get(source.id, 0)
        men = max(0, min(source.soldiers - guard, 60)) if enemies else 0
        yield Decision(
            "empty cities", "claim", {"enemies near": enemies, "people": target.population, "officers to spare": spare, "men": men}, score,
            [{"source": row[1].id, "target": row[2].id, "score": row[0], "why": "lower score"} for row in rows[1:5]],
        ), Order("empty cities", "move", source.id, target.id, (goes.id,), goods=(
            ("soldiers", men), ("gold", min(800, source.gold // 4)), ("food", min(1500, source.food // 4)),
        ))
        plan.memory.refused["claim", target.id] = plan.memory.month
