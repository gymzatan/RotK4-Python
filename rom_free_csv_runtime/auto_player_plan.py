"""The planner of the automatic player: one month after another, part after part, one order at a time.

It gets the gate ``auto_player_sight.Sight`` and the questions of the game, nothing else.  Every decision goes into
``record``: the part, the choice, the numbers behind it, what was passed over, and what the game answered.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from . import auto_player_home as home
from . import auto_player_people as people
from . import auto_player_route as route
from . import auto_player_supply as supply
from . import auto_player_talks as talks
from . import auto_player_war as war
from .auto_player_army import Commander, March
from .auto_player_values import City, Decision, Order, Question, World

PARTS = (
    war.spying, war.attack, people.recruiting, war.empty_cities, people.hunting, people.rewards, supply.rotation, supply.urgent, home.trade, home.alms, home.draft,
    supply.supply, home.arms, war.attack, home.works, people.governors, people.searching, home.drill,
)


class Planner:
    def __init__(self, sight: Any) -> None:
        self._look = sight.look
        self.world: World = self._look()
        self.memory = route.Memory()
        self.brief = route.Brief(self.world, self.memory)
        self.commander = Commander(self._look, self._second_army)
        self.commander.answers[talks.ENVOY] = lambda question: talks.envoy(self, question)
        self.record: list[dict[str, Any]] = []
        self.steps: Iterator[tuple[Decision, Order]] = iter(())
        self.asked: tuple[Decision, Order] | None = None
        self.wars: dict[int, dict[str, Any]] = {}
        self.last_ok = True
        self.open = True

    # ---- one month
    def month_begins(self, month: int) -> None:
        self.memory.month = month
        before = self.brief
        self._see(None)
        self._close_wars()
        self._survey(before)
        self.steps = (step for part in PARTS for step in part(self))
        if not self.brief.aims:
            self.note("route", "none", {}, [], "no neighbour to attack")
        for aim in self.brief.aims:
            waited, last = self.memory.aimed.get(aim.target_id, (0, -99))
            self.memory.aimed[aim.target_id] = (waited + 1 if month - last < 12 else 1, month)
            self.note("route", "aim", {
                "source": aim.source_id, "target": aim.target_id, "need": round(aim.need), "ready": round(aim.ready), "men": aim.men,
                "months waited": waited + 1, "worth": round(aim.score, 2), "men enough": self.brief.enough,
            }, [], "")

    def _survey(self, before: route.Brief) -> None:
        """The state of every own city, and what stood in the cities that are gone."""
        for city in before.world.own():
            now = self.world.city(city.id)
            if now.force_id != self.world.force_id:
                self.note("defence", "lost", {
                    "soldiers": city.soldiers, "officers": len(city.officers), "guard": before.guard.get(city.id, 0),
                    "threat": round(before.threat.get(city.id, 0)), "supposed": before.unseen.get(city.id, False), "loyalty": city.loyalty,
                }, [], f"the city belongs to ruler {now.force_id}", city=city.id)
        for city in self.world.own():
            self.note("survey", "city", {
                "soldiers": city.soldiers, "officers": len(city.officers), "training": city.training, "loyalty": city.loyalty, "gold": city.gold,
                "food": city.food, "bows": city.bows, "morale": city.morale, "guard": self.brief.guard.get(city.id, 0),
                "threat": round(self.brief.threat.get(city.id, 0)), "steps": self.brief.steps.get(city.id, 0), "fighting": city.fighting,
            }, [], "", city=city.id)

    def _see(self, changed: Sequence[int] | None) -> None:
        self.world = self._look() if changed is None else self._look(self.world, changed)
        self.memory.look_at(self.world)
        self.brief = route.survey(self.world, self.memory, self.brief.aims)

    def next_order(self) -> Order | None:
        step = next(self.steps, None)
        self.asked = step
        if step is None:
            return None
        order = step[1]
        if order.kind == "war":
            goods = dict(order.goods)
            self.commander.start(March(order.city_id, order.target_id, order.units, goods["gold"], goods["food"]))
        return order

    def told(self, ok: bool, said: Sequence[str]) -> bool:
        """What came of the order: the game's own words are the reason of a failure."""
        decision, order = self.asked
        before = self.world.city(order.target_id)
        if order.kind == "war":
            self.commander.finish()
            self._see(None)
        elif order.kind in ("move", "transport"):
            self._see((order.city_id, order.target_id))
        else:
            self.world = self.brief.world = self._look(self.world, {order.city_id, order.target_id})
        after = self.world.city(order.target_id)
        if order.kind == "policy":  # these three keep nobody busy
            ok = (before.investments, before.policy_officers) != (after.investments, after.policy_officers)
        elif order.kind == "reward":
            ok = after.gold < before.gold
        elif order.kind == "alms":
            ok = after.loyalty > before.loyalty
        elif order.kind == "recruit":
            ok = any(officer.id == order.subject for officer in after.officers)
        elif order.kind == "govern":
            ok = after.governor_id in order.officers
        decision.ok, decision.reason = ok, "" if ok else " / ".join(said[-3:]) or "the game asked for nothing more"
        self.last_ok = ok
        self._keep(decision, order.city_id, order.target_id)
        return ok

    def note(
        self, part: str, chosen: str, inputs: dict[str, Any], rejected: list[dict[str, Any]], reason: str, *, city: int = -1, target: int = -1,
    ) -> None:
        self._keep(Decision(part, chosen, inputs, None, rejected, ok=not reason, reason=reason), city, target)

    def _keep(self, decision: Decision, city: int, target: int) -> None:
        decision.month_index, decision.city_id, decision.target_id = self.memory.month, city, target
        self.record.append(decision.as_dict())

    # ---- wars
    def need(self, source: City, target: City) -> tuple[float, int]:
        return route.need_against(self.brief, source, target)

    def value(self, target: City) -> float:
        return route.city_value(self.world, target)

    def war_ran(self, city_id: int, decided: bool, taken: bool) -> None:
        """A battle may go on for months; the map tells later how it ended."""
        self.wars[city_id] = {"row": len(self.record), "month": self.memory.month}
        if decided:
            self._war_over(city_id, taken)

    def _close_wars(self) -> None:
        for city_id in list(self.wars):
            city = self.world.city(city_id)
            if not city.fighting:
                self._war_over(city_id, city.force_id == self.world.force_id)

    def _war_over(self, city_id: int, taken: bool) -> None:
        begun = self.wars.pop(city_id)
        if taken:
            self.memory.beaten.pop(city_id, None)
            self.memory.aimed.pop(city_id, None)
        else:
            self.memory.beaten[city_id] = (self.memory.beaten.get(city_id, (0, 0))[0] + 1, self.memory.month)
        self.note("attack", "taken" if taken else "beaten off", {"begun in month": begun["month"]}, [], "" if taken else "attack lost", target=city_id)

    def _second_army(self, world: World, place: int, near: Sequence[int], attacking: bool) -> tuple[int, int] | None:
        return war.second_army(self, world, place, near, attacking)

    def answer(self, question: Question) -> int:
        return self.commander.answer(question)
