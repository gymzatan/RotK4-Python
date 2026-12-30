"""Envoys: which offers are taken."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .auto_player_route import hostile
from .auto_player_values import Question

if TYPE_CHECKING:
    from .auto_player_plan import Planner

ENVOY = 0x0809CB5E
ALLIANCE, JOINT_ATTACK, GIFT, SURRENDER, BREACH, EXCHANGE, CALL, MONEY = range(8)
YES, NO = 0, 1


def envoy(plan: Planner, question: Question) -> int:
    """Gifts are taken.  A treaty is worth signing with everybody but the rulers of the cities that are to fall next."""
    kind, force_id = question.talk
    world = plan.world
    near = [city for city in world.own() if any(other.force_id == force_id for other in map(world.city, city.neighbours))]
    targets = {world.city(aim.target_id).force_id for aim in plan.brief.aims}
    others = {other.force_id for city in world.own() for other in hostile(world, city)} - {force_id}
    yes = kind == GIFT or kind == ALLIANCE and force_id not in targets and bool(others)
    plan.note(
        "talks", "accept" if yes else "refuse", {"kind": kind, "from": force_id, "borders": len(near), "next targets of": sorted(targets), "other neighbours": len(others)},
        [], "" if yes else "he is the next target" if kind == ALLIANCE else "nothing to gain",
    )
    return YES if yes else NO
