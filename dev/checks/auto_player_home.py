"""The work inside a city: soldiers, drill, bows, bread for the people, trade and the four investments."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from math import isqrt
from typing import TYPE_CHECKING

from .auto_player_army import BOW, UNIT_MEN, UNITS
from .auto_player_route import army_ready, hostile
from .auto_player_values import City, Decision, Officer, Order, World

if TYPE_CHECKING:
    from .auto_player_plan import Planner

Steps = Iterator[tuple[Decision, Order]]
CALM = 60  # from this loyalty on nobody rises in the first month of a quarter
ANGRY = 45  # below this a city without men drafts all the same: a revolt takes less than an enemy
FULL_DRAFT = 12  # the loyalty that a draft of everybody the page offers costs
DEVELOPMENT, FLOOD, COMMERCE, TECH = range(4)
RICE_SELL, RICE_BUY, BOW_PRICE, STRONG_PRICE, HORSE_PRICE = range(5)
RICE_FOR_GOLD = 6  # the middle price of the market
MAKER = 3  # the ability 製造
OFFICER_MONTH = 100  # gold: what the month of an officer is worth who could drill instead


# ---- the two harvests -----------------------------------------------------------------------------------------------
def _governor_charm(city: City) -> int:
    return next((officer.charm for officer in city.officers if officer.id == city.governor_id), 50)


def gold_income(city: City, advanced: bool) -> int:
    """``0x080AB27C``: the gold of January."""
    base = city.commerce * 70 // 100 + 60
    value = (base + (base >> 1) * (city.rank + 1)) * ((_governor_charm(city) >> 1) + city.loyalty * 70 // 100 + 30) // 7
    return value * (80 if advanced else 120) // 100


def food_income(city: City, advanced: bool) -> int:
    """``0x080AB43C``: the rice of July."""
    value = 20 * (city.flood + 50) // 100 * (city.development + (city.development >> 1) * (city.rank + 1))
    return value * (80 if advanced else 120) // 100


def gold_need(world: World, city: City) -> int:
    """What January takes beyond what it brings: 150 for an officer, 100 more for the ruler, 3 for a hundred men."""
    pay = 150 * len(city.officers) + 100 * any(officer.ruler for officer in city.officers) + 3 * city.soldiers
    return max(0, pay - gold_income(city, world.advanced))


def food_need(world: World, city: City) -> int:
    """What July takes beyond what it brings: 250 for an officer, 150 more for the ruler, 4 for a hundred men."""
    bread = 250 * len(city.officers) + 150 * any(officer.ruler for officer in city.officers) + 4 * city.soldiers
    return max(0, bread - food_income(city, world.advanced))


MARCH = 15  # rice for a hundred men: with three they starve on the way, with ten most sieges end in time


def march_food(plan: Planner, city: City) -> int:
    """The rice that the army of a gathering city must find in the barn."""
    aim = plan.brief.gathering(city)
    return MARCH * min(city.soldiers, aim.men) if aim is not None else 0


def pantry(plan: Planner, city: City) -> int:
    """The rice a city should have: the next July, two drafts with their alms, and the march of an army that gathers."""
    return food_need(plan.world, city) + 2500 + march_food(plan, city)


def _hands(city: City) -> list[Officer]:
    """Idle officers, the least useful in a war first."""
    return sorted((officer for officer in city.officers if officer.idle), key=lambda o: (o.leadership * 2 + o.martial, o.id))


# ---- soldiers -------------------------------------------------------------------------------------------------------
def draft(plan: Planner) -> Steps:
    """徴兵 in every city, as many as money, rice and the temper of the people bear."""
    for start in sorted(plan.world.own(), key=lambda city: (plan.brief.steps.get(city.id, 9), city.id)):
        city = plan.world.city(start.id)
        hands = _hands(city)
        gathers = plan.brief.gathering(city) is not None
        enough = UNIT_MEN * min(UNITS, max(1, len(city.officers) - 1)) * (2 if gathers else 1)
        if city.fighting or plan.memory.drafted.get(city.id) == plan.memory.month or city.soldiers >= enough:
            continue
        if plan.brief.enough and not gathers and city.soldiers >= plan.brief.guard.get(city.id, 0):
            plan.note("draft", "wait", {"soldiers": city.soldiers, "guard": plan.brief.guard.get(city.id, 0)}, [], "the realm has men enough", city=city.id)
            continue
        most = min(
            isqrt(min(city.population, 30000)), (city.population - city.soldiers) // 2, city.population - 500, city.gold // 10, city.food // 10,
        )
        gold = city.gold - gold_need(plan.world, city)
        food = city.food - food_need(plan.world, city)
        bears = most if city.loyalty < ANGRY and city.soldiers < 100 else (city.loyalty - CALM + 1) * (most + 1) // FULL_DRAFT
        amount = min(most, bears, gold // 10, food // 10)
        numbers = {
            "people": city.population, "soldiers": city.soldiers, "loyalty": city.loyalty, "gold": city.gold, "food": city.food, "most": most,
            "loyalty bears": bears, "gold bears": gold // 10, "food bears": food // 10,
        }
        if not hands:
            plan.note("draft", "wait", numbers, [], "nobody is free", city=city.id)
            continue
        if amount < 8:
            why = min((bears, "loyalty"), (gold // 10, "gold"), (food // 10, "food"), (most, "people"))[1]
            plan.note("draft", "wait", numbers, [], f"not enough {why}", city=city.id)
            continue
        plan.memory.drafted[city.id] = plan.memory.month
        yield Decision("draft", "conscript", numbers, float(amount)), Order("draft", "conscript", city.id, city.id, (hands[0].id,), amount)


def drill(plan: Planner) -> Steps:
    """訓練 for one month at a time, so that everybody is free again when the army leaves."""
    for start in plan.world.own():
        city = plan.world.city(start.id)
        front = bool(hostile(plan.world, city))
        idle = sorted((o for o in city.officers if o.idle), key=lambda o: (-o.leadership - o.martial, o.id))[:10]
        if city.fighting or not idle or city.soldiers < 20 or city.training >= 100:
            continue
        gain = (1 + sum(o.leadership + o.martial for o in idle) // 10 + len(idle)) // max(1, isqrt(city.soldiers))
        numbers = {"soldiers": city.soldiers, "training": city.training, "morale": city.morale, "officers": len(idle), "gain": gain, "front": front}
        if gain <= 0:
            plan.note("drill", "wait", numbers, [], "too few officers for so many men", city=city.id)
            continue
        yield Decision("drill", "train", numbers, float(gain)), Order("drill", "train", city.id, city.id, tuple(o.id for o in idle), 1)


def _made(city: City, hands: list[Officer], wanted: int, gold: int) -> list[tuple[float, int, int, Officer]]:
    """製造: the price of a bow with the months of its maker (``0x0801CCF8``, ``0x0801CC20``), the months, the number, the maker."""
    makers = [officer for officer in hands if MAKER in officer.skills and not officer.ruler]
    if not makers or city.tech < 20 or len(hands) < 3:
        return []
    maker = max(makers, key=lambda officer: (officer.politics - officer.leadership, -officer.id))
    each, monthly = max(1, 35 - isqrt(maker.politics) - city.tech // 10), city.tech // 5
    amount = min(wanted, gold // each, 11 * monthly)
    months = max(0, amount) // monthly + 1
    return [(each + OFFICER_MONTH * months / max(1, amount), months, amount, maker)]


def arms(plan: Planner) -> Steps:
    """弩 for the units whose officers do not fight on foot: what the best army of the city would shoot with, if the store held enough."""
    for start in plan.world.own():
        city = plan.world.city(start.id)
        hands = _hands(city)
        gathers = plan.brief.gathering(city) is not None
        if city.fighting or not hands or city.soldiers < 40 or not (gathers or hostile(plan.world, city)) or plan.memory.lately("arms", city.id, 1):
            continue
        ready = replace(city, officers=tuple(replace(officer, idle=True) for officer in city.officers))
        now = sum(worth for _unit, worth in army_ready(ready, city.soldiers))
        best = army_ready(replace(ready, bows=UNIT_MEN * UNITS), city.soldiers)
        then = sum(worth for _unit, worth in best)
        wanted = sum(unit.men for unit, _worth in best if unit.kind == BOW) - city.bows
        gold = city.gold - gold_need(plan.world, city) - (1500 if gathers else 3000)
        price = max(1, city.prices[BOW_PRICE])
        numbers = {
            "bows": city.bows, "wanted": wanted, "price": price, "gold": city.gold, "gold to spend": gold, "worth now": round(now), "worth then": round(then),
            "technique": city.tech,
        }
        if wanted < 20 or then - now < 25:
            continue
        ways = [(float(price), 0, min(wanted, gold // price), hands[0]), *_made(city, hands, wanted, gold)]
        ways = sorted((way for way in ways if way[2] >= 20), key=lambda way: way[:2])
        if not ways:
            plan.note("arms", "wait", numbers, [], "not enough gold", city=city.id)
            continue
        plan.memory.refused["arms", city.id] = plan.memory.month + ways[0][1]
        cost, months, amount, hand = ways[0]
        others = [{"way": "make" if way[1] else "buy", "months": way[1], "score": -round(way[0], 1), "why": "costs more"} for way in ways[1:]]
        order = Order("arms", "make", city.id, city.id, (hand.id,), amount) if months else Order("arms", "trade", city.id, city.id, (hand.id,), amount, 2)
        yield Decision("arms", "make" if months else "buy", {**numbers, "months": months, "a bow costs": round(cost, 1)}, then - now, others), order


# ---- the people -----------------------------------------------------------------------------------------------------
def _alms_gain(plan: Planner, city: City, giver: Officer, food: int) -> int:
    """``0x08099B8C``: the loyalty that this much rice brings."""
    head = max((officer.charm for own in plan.world.own() for officer in own.officers if officer.ruler), default=0)
    charm = giver.charm + (head >> 2) + (20 if giver.ruler else 0)
    return food * 2 * charm // 100 // (6 * isqrt(city.population) + 1)


def alms(plan: Planner) -> Steps:
    """施し until the people bear a full draft, with the hands that the draft leaves free."""
    for start in plan.world.own():
        wanted = CALM + FULL_DRAFT - 1
        while True:
            city = plan.world.city(start.id)
            hands = [officer for officer in city.officers if officer.idle]
            if city.fighting or not hands or city.loyalty >= wanted or len(hands) == 1 and city.loyalty >= CALM + 6:
                break
            aim = plan.brief.gathering(city)
            near_enough = aim is not None and city.soldiers * 2 > aim.men
            spare = city.food - food_need(plan.world, city) - (500 if len(hands) > 1 else 0) - (march_food(plan, city) if near_enough else 0)
            giver = max(hands, key=lambda officer: (officer.charm * 2 - officer.leadership, -officer.id))
            thousand = max(1, _alms_gain(plan, city, giver, 1000))
            amount = min(1000, spare, 1000 * (wanted + 2 - city.loyalty) // thousand)
            numbers = {
                "loyalty": city.loyalty, "wanted": wanted, "food": city.food, "food to spare": spare, "people": city.population, "charm": giver.charm,
                "points for a thousand": thousand,
            }
            if spare < 150:
                plan.note("alms", "wait", numbers, [], "not enough food", city=city.id)
                break
            if thousand < 3:  # an officer has better work than this
                plan.note("alms", "wait", numbers, [], "it changes too little", city=city.id)
                break
            yield Decision("alms", "alms", numbers, float(wanted - city.loyalty)), Order("alms", "alms", city.id, city.id, (giver.id,), amount)
            if not plan.last_ok:
                break


def trade(plan: Planner) -> Steps:
    """米買 wherever the barns do not reach, 米売 where they overflow and the chest is empty; the market is not open every month."""
    for start in plan.world.own():
        city = plan.world.city(start.id)
        hands = _hands(city)
        if city.fighting or not hands or plan.memory.lately("trade", city.id, 1):
            continue
        wanted = pantry(plan, city)
        rate = city.prices[RICE_BUY]
        hungry = city.food < wanted // 3
        gold = city.gold - gold_need(plan.world, city) // (3 if hungry else 1) - 100
        numbers = {"gold": city.gold, "gold to spend": gold, "food": city.food, "food wanted": wanted, "rice for a coin": rate, "coins for rice": city.prices[RICE_SELL]}
        if city.food < wanted and gold > 100 and (rate >= RICE_FOR_GOLD - 1 or hungry and rate >= 3):
            order = Order("trade", "trade", city.id, city.id, (hands[0].id,), min(2 * wanted - city.food, gold * rate * 2 // 3), 1)
        elif city.food > 3 * wanted and city.gold < 1000:
            order = Order("trade", "trade", city.id, city.id, (hands[0].id,), city.food - 2 * wanted, 0)
        else:
            continue
        plan.memory.refused["trade", city.id] = plan.memory.month
        yield Decision("trade", "buy rice" if order.choice == 1 else "sell rice", numbers, float(order.amount)), order


# ---- investments ----------------------------------------------------------------------------------------------------
_CAPS = (200, 100, 200, 200)
_WORKS = ("development", "flood works", "commerce", "technique")


def _use_of_a_point(city: City, kind: int, advanced: bool) -> float:
    """Gold a year for one point more; rice counts by its price, a weak dam as a danger."""
    if kind == COMMERCE:
        return gold_income(city, advanced) * 0.7 / (city.commerce * 0.7 + 60)
    if kind == DEVELOPMENT:
        return food_income(city, advanced) / max(1, city.development) / RICE_FOR_GOLD
    if kind == FLOOD:
        return food_income(city, advanced) / (city.flood + 50) / RICE_FOR_GOLD + (12 if city.flood < 40 else 0)
    return 1.0


def _gains(city: City, advanced: bool) -> dict[int, tuple[float, list[Officer], int, int]]:
    """For every investment that can still grow: its score, its officers, the money of a month and the points of a month."""
    people = sorted(city.officers, key=lambda officer: (-officer.politics, officer.id))
    gains = {}
    for kind, level in enumerate(city.levels):
        taken = {officer for other, pair in enumerate(city.policy_officers) if other != kind for officer in pair}
        heads = [officer for officer in people if officer.id in city.policy_officers[kind]]
        heads = heads or [officer for officer in people if officer.id not in taken][:2 if len(people) >= 4 else 1]
        if level >= _CAPS[kind] or not heads:
            continue
        points = min(12, sum(officer.politics for officer in heads) // ((level if kind == FLOOD else level // 2) + 1))
        cost = max(20, len(heads) * 90 + 70 - sum(officer.politics for officer in heads) + level // 4)
        gains[kind] = (points * _use_of_a_point(city, kind, advanced) * 2 / cost, heads, cost, points)
    return gains


def works(plan: Planner) -> Steps:
    """内政: money and the best heads for the investment that pays soonest."""
    for start in sorted(plan.world.own(), key=lambda city: (-plan.brief.steps.get(city.id, 0), city.id)):
        done: set[int] = set()
        while True:
            city = plan.world.city(start.id)
            if city.fighting or not city.officers:
                break
            front = bool(hostile(plan.world, city))
            gold = city.gold - gold_need(plan.world, city) - (500 if front else 200)
            gains = _gains(city, plan.world.advanced)
            open_ones = [
                (score, -kind) for kind, (score, _heads, cost, _points) in gains.items()
                if kind not in done and score >= 0.5 and city.investments[kind] < cost
            ]
            if not open_ones:
                break
            kind = -max(open_ones)[1]
            score, heads, cost, points = gains[kind]
            done.add(kind)
            numbers = {
                "level": city.levels[kind], "points a month": points, "cost a month": cost, "paid in": city.investments[kind],
                "gold to spend": gold, "front": front,
            }
            if gold < cost:
                plan.note("works", "wait", {"kind": kind, **numbers}, [], "not enough gold", city=city.id)
                break
            yield Decision(
                "works", _WORKS[kind], numbers, score,
                [{"kind": _WORKS[other], "score": round(row[0], 2)} for other, row in gains.items() if other != kind],
            ), Order(
                "works", "policy", city.id, city.id, tuple(officer.id for officer in heads if officer.id not in city.policy_officers[kind]),
                city.investments[kind] + max(cost, min(cost * 4, gold // 3)), kind,
            )
