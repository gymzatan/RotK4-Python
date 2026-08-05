"""External player strategy used for reproducible playthrough comparisons.

This module is intentionally separate from ``strategic_ai.py``.  The COM AI
models non-player force turns; this file models an automated human player that
issues normal runtime commands for one selected force.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from . import commands
from ..game.turn_manager import TurnManager


MONTH_DAYS = 30
TOTAL_CITY_COUNT = 43


@dataclass(frozen=True)
class StrategyConfig:
    name: str = "player_fast_unify"
    information_scope: str = "visible_map"
    max_actions_per_month: int = 8
    max_wars_per_month: int = 4
    safe_ratio_num: int = 6
    safe_ratio_den: int = 5
    min_troop_advantage: int = 500
    min_attack_troops: int = 1000
    pressure_start_month: int = 12
    pressure_step_months: int = 6
    pressure_max_reduction_pct: int = 40
    breakthrough_start_month: int = 36
    develops_per_month: int = 3
    develop_secure_garrison: int = 1500
    develop_refill_floor: int = 600
    difficulty: str = "normal"


@dataclass
class StrategyAction:
    kind: str
    ok: bool
    simulated_input: str
    output: str
    source_city_id: int = -1
    target_city_id: int = -1
    battle_result: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class StrategyMonth:
    month_index: int
    year: int
    month: int
    force_snapshot: str
    actions: list[StrategyAction] = field(default_factory=list)
    com_summary: str = ""
    events: list[str] = field(default_factory=list)


@dataclass
class StrategyRunResult:
    strategy: str
    scenario_id: int
    selected_force_id: int
    selected_force_name: str
    difficulty: str
    seed: int
    months_run: int
    winner_force_id: int
    winner_force_name: str
    selected_won: bool
    unified_world: bool
    timeout: bool
    battle_count: int
    action_count: int
    neutral_city_count: int
    final_force_summary: str
    month_records: list[StrategyMonth]

    def as_summary_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "scenario_id": self.scenario_id,
            "selected_force_id": self.selected_force_id,
            "selected_force_name": self.selected_force_name,
            "difficulty": self.difficulty,
            "seed": self.seed,
            "months_run": self.months_run,
            "winner_force_id": self.winner_force_id,
            "winner_force_name": self.winner_force_name,
            "selected_won": self.selected_won,
            "unified_world": self.unified_world,
            "timeout": self.timeout,
            "battle_count": self.battle_count,
            "action_count": self.action_count,
            "neutral_city_count": self.neutral_city_count,
            "final_force_summary": self.final_force_summary,
        }


def force_name(state: Any, force_id: int) -> str:
    force = state.get_force(int(force_id))
    if force is None:
        return f"势力{int(force_id)}"
    return str(getattr(force, "name", "") or f"势力{int(force_id)}")


def city_name(state: Any, city_id: int) -> str:
    city = state.get_city(int(city_id))
    if city is None:
        return f"城市{int(city_id)}"
    return str(getattr(city, "name", "") or f"城市{int(city_id)}")


def owned_cities(state: Any, force_id: int) -> list[Any]:
    return [
        c for c in list(getattr(state, "cities", []) or [])
        if int(getattr(c, "force_id", -1)) == int(force_id)
    ]


def alive_force_ids(state: Any) -> list[int]:
    out: list[int] = []
    for force in list(getattr(state, "forces", []) or []):
        fid = int(getattr(force, "id", -1))
        if fid >= 0 and owned_cities(state, fid):
            out.append(fid)
    return sorted(out)


def neutral_cities(state: Any) -> list[Any]:
    return [c for c in list(getattr(state, "cities", []) or []) if int(getattr(c, "force_id", -1)) < 0]


def refresh_force_city_lists(state: Any) -> None:
    for force in list(getattr(state, "forces", []) or []):
        fid = int(getattr(force, "id", -1))
        force.cities = [int(c.id) for c in owned_cities(state, fid)]


def force_summary(state: Any) -> str:
    parts: list[str] = []
    for fid in alive_force_ids(state):
        parts.append(f"{fid}:{force_name(state, fid)} {len(owned_cities(state, fid))}城")
    if neutral_cities(state):
        parts.append(f"空城 {len(neutral_cities(state))}城")
    return ", ".join(parts) if parts else "无存活势力"


def city_officers(state: Any, city: Any, force_id: int | None = None) -> list[Any]:
    out: list[Any] = []
    for off in list(getattr(state, "officers", []) or []):
        if not bool(getattr(off, "is_alive", True)):
            continue
        if int(getattr(off, "city_id", -1)) != int(getattr(city, "id", -1)):
            continue
        if force_id is not None and int(getattr(off, "force_id", -1)) != int(force_id):
            continue
        out.append(off)
    return out


def available_city_officers(state: Any, city: Any, force_id: int) -> list[Any]:
    return [
        o for o in city_officers(state, city, force_id)
        if not bool(getattr(o, "has_acted", False))
        and not bool(getattr(o, "is_captured", False))
        and int(getattr(o, "unit_soldiers", 0)) >= 0
    ]


def city_troops(state: Any, city: Any, force_id: int | None = None) -> int:
    return sum(max(0, int(getattr(o, "unit_soldiers", 0))) for o in city_officers(state, city, force_id))


def officer_quality(officer: Any) -> int:
    return (
        int(getattr(officer, "leadership", 0)) * 3
        + int(getattr(officer, "martial", 0)) * 2
        + int(getattr(officer, "intelligence", 0))
    )


def frontline_enemy_count(state: Any, city: Any, force_id: int) -> int:
    count = 0
    for nid in list(getattr(city, "connected_cities", []) or []):
        other = state.get_city(int(nid))
        if other is None:
            continue
        owner = int(getattr(other, "force_id", -1))
        if owner >= 0 and owner != int(force_id):
            count += 1
    return count


def enemy_distance(state: Any, start_city: Any, force_id: int) -> int:
    seen = {int(getattr(start_city, "id", -1))}
    queue: list[tuple[Any, int]] = [(start_city, 0)]
    while queue:
        city, dist = queue.pop(0)
        owner = int(getattr(city, "force_id", -1))
        if owner >= 0 and owner != int(force_id):
            return dist
        for nid in list(getattr(city, "connected_cities", []) or []):
            if int(nid) in seen:
                continue
            nxt = state.get_city(int(nid))
            if nxt is None:
                continue
            nxt_owner = int(getattr(nxt, "force_id", -1))
            if nxt_owner == int(force_id) or nxt_owner < 0:
                seen.add(int(nid))
                queue.append((nxt, dist + 1))
            elif nxt_owner != int(force_id):
                return dist + 1
    return 99


def owned_path(state: Any, start_city: Any, goal_city: Any, force_id: int) -> list[Any]:
    start_id = int(getattr(start_city, "id", -1))
    goal_id = int(getattr(goal_city, "id", -1))
    if start_id == goal_id:
        return [start_city]
    seen = {start_id}
    queue: list[tuple[Any, list[Any]]] = [(start_city, [start_city])]
    while queue:
        city, path = queue.pop(0)
        for nid in list(getattr(city, "connected_cities", []) or []):
            nid_i = int(nid)
            if nid_i in seen:
                continue
            nxt = state.get_city(nid_i)
            if nxt is None or int(getattr(nxt, "force_id", -1)) != int(force_id):
                continue
            next_path = [*path, nxt]
            if nid_i == goal_id:
                return next_path
            seen.add(nid_i)
            queue.append((nxt, next_path))
    return []


def selected_attackers(state: Any, city: Any, force_id: int, *, min_soldiers: int = 300) -> list[Any]:
    # Never send the ruler on attacks: a lost siege captures the defeated
    # attackers, and a captured ruler collapses the whole force instantly.
    force = state.get_force(int(force_id))
    ruler_id = int(getattr(force, "ruler_id", -1)) if force is not None else -1
    candidates = [
        o for o in available_city_officers(state, city, force_id)
        if int(getattr(o, "unit_soldiers", 0)) >= int(min_soldiers)
        and int(getattr(o, "id", -1)) != ruler_id
    ]
    candidates.sort(
        key=lambda o: (
            int(getattr(o, "unit_soldiers", 0)),
            officer_quality(o),
            -int(getattr(o, "id", 0)),
        ),
        reverse=True,
    )
    return candidates[:5]


def visible_war_score(
    state: Any,
    source: Any,
    target: Any,
    force_id: int,
    config: StrategyConfig,
    *,
    min_soldiers: int = 300,
) -> tuple[int, dict[str, Any]]:
    attackers = selected_attackers(state, source, force_id, min_soldiers=int(min_soldiers))
    own_troops = sum(max(0, int(getattr(o, "unit_soldiers", 0))) for o in attackers)
    enemy_force_id = int(getattr(target, "force_id", -1))
    enemy_troops = city_troops(state, target, enemy_force_id)
    quality = sum(max(0, int(getattr(o, "unit_soldiers", 0))) * max(1, officer_quality(o)) for o in attackers)
    target_force = state.get_force(enemy_force_id) if enemy_force_id >= 0 else None
    target_force_city_count = len(owned_cities(state, enemy_force_id)) if target_force is not None else 0
    if target_force_city_count == 1:
        required = max(
            500,
            enemy_troops + 100,
            (enemy_troops * 21 + 19) // 20,
        )
    else:
        required = max(
            int(config.min_attack_troops),
            enemy_troops + int(config.min_troop_advantage),
            (enemy_troops * int(config.safe_ratio_num) + int(config.safe_ratio_den) - 1) // int(config.safe_ratio_den),
        )
    target_resources = min(3000, int(getattr(target, "gold", 0)) + int(getattr(target, "food", 0))) // 10
    elimination_bonus = 3000 if target_force_city_count == 1 else max(0, 6 - target_force_city_count) * 250
    frontier_bonus = len([
        nid for nid in list(getattr(target, "connected_cities", []) or [])
        if (state.get_city(int(nid)) is not None and int(getattr(state.get_city(int(nid)), "force_id", -1)) != int(force_id))
    ]) * 60
    score = (own_troops - required) * 10 + (quality // 1000) + target_resources + elimination_bonus + frontier_bonus
    meta = {
        "source_city_id": int(getattr(source, "id", -1)),
        "target_city_id": int(getattr(target, "id", -1)),
        "attacker_ids": [int(getattr(o, "id", -1)) for o in attackers],
        "own_troops": own_troops,
        "enemy_visible_troops": enemy_troops,
        "required_troops": required,
        "score": score,
        "target_force_city_count": target_force_city_count,
        "information_scope": config.information_scope,
    }
    return score, meta


class FastUnifyPlayer:
    """A deterministic external player that uses normal runtime commands."""

    formula_description = (
        "战争分数 = (我方可出阵兵力 - 安全兵力门槛) * 10 + 我方公开武将质量/1000 "
        "+ 目标资源奖励 + 灭国奖励 + 前线展开奖励；"
        "常规安全兵力门槛 = max(1000, 敌城可见兵力 + 500, ceil(敌城可见兵力 * 6/5))；"
        "目标势力只剩一城时，收尾门槛降为 max(500, 敌城可见兵力 + 100, ceil(敌城可见兵力 * 21/20))；"
        "压力窗口起每 6 个月降低 5% 门槛，最多降低 40%，但仍不得低于敌城可见兵力+100；"
        "内政项目分数 = 百分比缺口 * 100 + 治水低于50时的风险加权 + 安全城市加权 + 金储备加权。"
    )

    def __init__(self, config: StrategyConfig | None = None) -> None:
        config = config or StrategyConfig()
        if str(config.difficulty) == "advanced":
            # 上级难度下玩家经济被削、对手被强化：把雪球窗口整体提前。
            config = replace(
                config,
                pressure_start_month=min(int(config.pressure_start_month), 6),
                breakthrough_start_month=min(int(config.breakthrough_start_month), 24),
            )
        self.config = config
        self.month_index = 0
        self.failed_war_edges: dict[tuple[int, int], tuple[int, int]] = {}
        self.last_rally_moves: dict[tuple[int, int], int] = {}

    def _late_game(self) -> bool:
        return self.month_index >= int(self.config.breakthrough_start_month)

    def play_month(self, state: Any, force_id: int, month_index: int) -> StrategyMonth:
        self.month_index = int(month_index)
        refresh_force_city_lists(state)
        record = StrategyMonth(
            month_index=int(month_index),
            year=int(getattr(state, "current_year", 0)),
            month=int(getattr(state, "current_month", 0)),
            force_snapshot=force_summary(state),
        )
        force = state.get_force(int(force_id))
        if force is None or not owned_cities(state, force_id):
            return record
        wars = 0
        redeploys = 0
        rallies = 0
        develops = 0
        for _ in range(max(1, int(self.config.max_actions_per_month))):
            if not owned_cities(state, force_id):
                break
            action: StrategyAction | None = None
            if wars < int(self.config.max_wars_per_month):
                action = self._try_war(state, force_id)
                if action is not None:
                    wars += 1
            if action is None:
                action = self._try_claim_neutral(state, force_id)
            if action is None:
                action = self._try_recruit_local(state, force_id)
            if action is None and develops < int(self.config.develops_per_month):
                action = self._try_develop_city(state, force_id)
                if action is not None:
                    develops += 1
            if action is None and redeploys < 1:
                action = self._try_redeploy(state, force_id)
                if action is not None:
                    redeploys += 1
            if action is None and rallies < 1:
                action = self._try_rally_breakthrough(state, force_id)
                if action is not None:
                    rallies += 1
            if action is None:
                action = self._try_reinforce_front(state, force_id)
            if action is None:
                action = self._try_transport(state, force_id)
            if action is None:
                action = self._try_conscript(state, force_id)
            if action is None:
                action = self._try_train(state, force_id)
            if action is None:
                break
            record.actions.append(action)
            refresh_force_city_lists(state)
        return record

    def _try_war(self, state: Any, force_id: int) -> StrategyAction | None:
        best: tuple[int, dict[str, Any], Any, Any] | None = None
        for source in owned_cities(state, force_id):
            min_soldiers = 100 if self._late_game() else 300
            attackers = selected_attackers(state, source, force_id, min_soldiers=min_soldiers)
            if not attackers:
                continue
            for nid in list(getattr(source, "connected_cities", []) or []):
                target = state.get_city(int(nid))
                if target is None:
                    continue
                owner = int(getattr(target, "force_id", -1))
                if owner < 0 or owner == int(force_id):
                    continue
                edge = (int(getattr(source, "id", -1)), int(getattr(target, "id", -1)))
                failed_count, last_failed_month = self.failed_war_edges.get(edge, (0, -9999))
                cooldown_months = min(12, failed_count * 3)
                if failed_count >= 3 and self.month_index - last_failed_month < cooldown_months:
                    continue
                score, meta = visible_war_score(state, source, target, force_id, self.config, min_soldiers=min_soldiers)
                pressure_required = self._pressure_required(int(meta["required_troops"]))
                pressure_required = max(pressure_required, int(meta["enemy_visible_troops"]) + 100)
                meta["pressure_required_troops"] = pressure_required
                meta["failed_edge_count"] = failed_count
                if int(meta["own_troops"]) < pressure_required:
                    continue
                score -= failed_count * 2500
                row = (score, meta, source, target)
                if best is None or (score, -int(getattr(source, "id", 99)), -int(getattr(target, "id", 99))) > (
                    best[0], -int(getattr(best[2], "id", 99)), -int(getattr(best[3], "id", 99))
                ):
                    best = row
        if best is None:
            return None
        _score, meta, source, target = best
        force = state.get_force(int(force_id))
        attacker_ids = list(meta["attacker_ids"])
        attacker_names = [str(getattr(state.get_officer(int(oid)), "name", oid)) for oid in attacker_ids]
        launch = commands.gba_war_launch_apply(state, force, source, target, attacker_ids)
        launch_text = commands.format_gba_war_launch_result(launch, state)
        battle_text = ""
        ok = bool(launch.get("ok", False))
        if ok and bool(launch.get("battle_scene_ready", False)):
            battle_text = commands.cmd_gba_battle_resolve(state, include_round_maps=True)
        captured = ok and int(getattr(target, "force_id", -1)) == int(force_id)
        self._record_war_outcome(
            int(getattr(source, "id", -1)),
            int(getattr(target, "id", -1)),
            captured=captured,
        )
        meta["captured_target"] = captured
        return StrategyAction(
            kind="war",
            ok=ok,
            simulated_input=(
                f"城市菜单: {city_name(state, int(getattr(source, 'id', -1)))} / 军事 / 战争 / "
                f"目标 {city_name(state, int(getattr(target, 'id', -1)))}；出征武将: {attacker_names}"
            ),
            output=launch_text,
            source_city_id=int(getattr(source, "id", -1)),
            target_city_id=int(getattr(target, "id", -1)),
            battle_result=battle_text,
            metadata=meta,
        )

    def _pressure_required(self, required: int) -> int:
        start = int(self.config.pressure_start_month)
        if self.month_index <= start:
            return int(required)
        steps = max(0, (self.month_index - start) // max(1, int(self.config.pressure_step_months)))
        reduction = min(int(self.config.pressure_max_reduction_pct), steps * 5)
        return max(300, (int(required) * (100 - reduction)) // 100)

    def _record_war_outcome(self, source_id: int, target_id: int, *, captured: bool) -> None:
        edge = (int(source_id), int(target_id))
        if captured:
            stale_edges = [key for key in self.failed_war_edges if key[1] == int(target_id)]
            for stale_edge in stale_edges:
                del self.failed_war_edges[stale_edge]
            return
        failed_count, _last_month = self.failed_war_edges.get(edge, (0, -9999))
        self.failed_war_edges[edge] = (min(5, failed_count + 1), self.month_index)

    def _try_claim_neutral(self, state: Any, force_id: int) -> StrategyAction | None:
        candidates: list[tuple[int, Any, Any, Any]] = []
        for source in owned_cities(state, force_id):
            officers = available_city_officers(state, source, force_id)
            if len(city_officers(state, source, force_id)) <= 1 and frontline_enemy_count(state, source, force_id) > 0:
                continue
            actor = max(officers, key=lambda o: (officer_quality(o), int(getattr(o, "unit_soldiers", 0)), -int(getattr(o, "id", 0))), default=None)
            if actor is None:
                continue
            for nid in list(getattr(source, "connected_cities", []) or []):
                target = state.get_city(int(nid))
                if target is None or int(getattr(target, "force_id", -1)) >= 0:
                    continue
                score = frontline_enemy_count(state, target, force_id) * 200 + len(list(getattr(target, "connected_cities", []) or [])) * 20 + officer_quality(actor)
                candidates.append((score, source, target, actor))
        if not candidates:
            return None
        _score, source, target, actor = max(candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99)), -int(getattr(row[2], "id", 99))))
        output = commands.cmd_gba_move(state, source, target, [int(getattr(actor, "id", -1))], {})
        return StrategyAction(
            kind="claim_neutral",
            ok=True,
            simulated_input=f"城市菜单: {city_name(state, int(source.id))} / 军事 / 移动 / 目标空城 {city_name(state, int(target.id))}；移动武将: {getattr(actor, 'name', actor.id)}",
            output=output,
            source_city_id=int(source.id),
            target_city_id=int(target.id),
        )

    def _try_recruit_local(self, state: Any, force_id: int) -> StrategyAction | None:
        candidates: list[tuple[int, Any, Any, Any]] = []
        for city in owned_cities(state, force_id):
            targets = list(commands.gba_recruit_local_candidates(state, city))
            if not targets:
                continue
            actors = available_city_officers(state, city, force_id)
            if not actors:
                continue
            actor = max(
                actors,
                key=lambda o: (
                    int(getattr(o, "politics", 0)) + int(getattr(o, "charm", 0)),
                    int(getattr(o, "intelligence", 0)),
                    -int(getattr(o, "id", 0)),
                ),
            )
            target = max(
                targets,
                key=lambda o: (
                    officer_quality(o) + int(getattr(o, "politics", 0)) + int(getattr(o, "charm", 0)),
                    -int(getattr(o, "id", 0)),
                ),
            )
            score = 500 + officer_quality(target) + int(getattr(target, "politics", 0)) + int(getattr(target, "charm", 0))
            if frontline_enemy_count(state, city, force_id) > 0:
                score += 200
            candidates.append((score, city, actor, target))
        if not candidates:
            return None
        _score, city, actor, target = max(candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99)), -int(getattr(row[3], "id", 99))))
        output, recruited = commands.cmd_recruit(state, city, actor, target)
        return StrategyAction(
            kind="recruit",
            ok=recruited is not None,
            simulated_input=f"城市菜单: {city_name(state, int(city.id))} / 人事 / 登用；执行武将: {getattr(actor, 'name', actor.id)}；目标: {getattr(target, 'name', target.id)}",
            output=output,
            source_city_id=int(city.id),
            target_city_id=int(getattr(target, "city_id", -1)),
        )

    def _try_develop_city(self, state: Any, force_id: int) -> StrategyAction | None:
        # 经济自持：在安全后方城市为内政项目追加投资并指派高政武将，
        # 通过 runtime 月度 process_city_policy_tasks 转化为商业/开发/治水/技术增长。
        candidates: list[tuple[int, Any, int, int, list[Any]]] = []
        for city in owned_cities(state, force_id):
            gold = int(getattr(city, "gold", 0))
            if gold < 300:
                continue
            frontier = frontline_enemy_count(state, city, force_id)
            # Invest in safe rear cities, or front cities that are strongly held
            # enough not to be lost (so the investment is not wasted).
            if frontier > 0 and city_troops(state, city, force_id) < int(self.config.develop_secure_garrison):
                continue
            officers = city_officers(state, city, force_id)
            if not officers:
                continue
            plans = (
                (2, int(getattr(city, "commerce", 0)), 200),        # 商业 -> 年收金
                (0, int(getattr(city, "development", 0)), 200),     # 开发 -> 人口/征兵
                (1, int(getattr(city, "flood_control", 0)), 100),   # 治水 -> 降低灾害风险
                (3, int(getattr(city, "tech", 0)), 200),            # 技术 -> 兵器
            )
            scored_plans: list[tuple[int, int, int, int]] = []
            for plan_kind, plan_cur, plan_cap in plans:
                if plan_cur >= plan_cap:
                    continue
                shortage_pct = ((plan_cap - plan_cur) * 100) // max(1, plan_cap)
                plan_score = shortage_pct * 100
                if int(plan_kind) == 1:
                    plan_score += max(0, 50 - plan_cur) * 6
                scored_plans.append((plan_score, int(plan_kind), int(plan_cur), int(plan_cap)))
            if not scored_plans:
                continue
            policy_score, kind, cur, cap = max(scored_plans, key=lambda r: r[0])
            task = next(
                (t for t in list(getattr(city, "policy_tasks", []) or []) if int(getattr(t, "kind", -1)) == int(kind)),
                None,
            )
            cur_inv = int(getattr(task, "investment", 0)) if task is not None else 0
            old_oids: list[int] = []
            if task is not None:
                old_oids = [
                    oid for oid in (
                        int(getattr(task, "officer1_id", -1)),
                        int(getattr(task, "officer2_id", -1)),
                    )
                    if oid >= 0
                ]
            # Only refill once the pool has been drawn down, so we don't dump all
            # gold into investment and starve conscription.
            if cur_inv >= int(self.config.develop_refill_floor):
                continue
            target_inv = min(1500, max(400, gold // 3))
            if target_inv <= cur_inv:
                continue
            assigned_elsewhere: set[int] = set()
            for other_task in list(getattr(city, "policy_tasks", []) or []):
                if int(getattr(other_task, "kind", -1)) == int(kind):
                    continue
                for oid in (
                    int(getattr(other_task, "officer1_id", -1)),
                    int(getattr(other_task, "officer2_id", -1)),
                ):
                    if oid >= 0:
                        assigned_elsewhere.add(oid)
            existing_assignees = [
                o for o in (state.get_officer(oid) for oid in old_oids)
                if o is not None
                and int(getattr(o, "city_id", -1)) == int(getattr(city, "id", -2))
                and int(getattr(o, "force_id", -1)) == int(force_id)
                and bool(getattr(o, "is_alive", True))
            ]
            eligible = [
                o for o in officers
                if int(getattr(o, "id", -1)) not in assigned_elsewhere
            ]
            assignees = existing_assignees or sorted(
                eligible,
                key=lambda o: (int(getattr(o, "politics", 0)), int(getattr(o, "intelligence", 0)), -int(getattr(o, "id", 0))),
                reverse=True,
            )[:2]
            if not assignees:
                continue
            score = policy_score + max(0, 3 - frontier) * 40 + gold // 100
            candidates.append((score, city, int(kind), target_inv, assignees))
        if not candidates:
            return None
        _score, city, kind, target_inv, assignees = max(
            candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99)))
        )
        oid_list = [int(getattr(o, "id", -1)) for o in assignees]
        msg1 = commands.cmd_city_policy_set_officers(state, city, int(kind), oid_list)
        msg2 = commands.cmd_city_policy_set_investment(city, int(kind), int(target_inv))
        kind_name = {0: "开发", 1: "治水", 2: "商业", 3: "技术"}.get(int(kind), f"内政{kind}")
        return StrategyAction(
            kind="develop",
            ok="已更新投资金额" in str(msg2),
            simulated_input=(
                f"城市菜单: {city_name(state, int(city.id))} / 内政 / {kind_name}；"
                f"担当武将: {[getattr(o, 'name', o.id) for o in assignees]}；投资: {target_inv}"
            ),
            output=f"{msg1}; {msg2}",
            source_city_id=int(city.id),
        )

    def _try_redeploy(self, state: Any, force_id: int) -> StrategyAction | None:
        candidates: list[tuple[int, Any, Any, list[Any]]] = []
        for source in owned_cities(state, force_id):
            officers = available_city_officers(state, source, force_id)
            source_frontier = frontline_enemy_count(state, source, force_id)
            if len(city_officers(state, source, force_id)) <= 1 and source_frontier > 0:
                continue
            source_distance = enemy_distance(state, source, force_id)
            sorted_officers = sorted(
                officers,
                key=lambda o: (int(getattr(o, "unit_soldiers", 0)), officer_quality(o), -int(getattr(o, "id", 0))),
                reverse=True,
            )
            mover_limit = len(sorted_officers)
            if source_frontier > 0:
                mover_limit = max(0, mover_limit - 1)
            movers = sorted_officers[:min(5, mover_limit)]
            if not movers:
                continue
            for nid in list(getattr(source, "connected_cities", []) or []):
                target = state.get_city(int(nid))
                if target is None or int(getattr(target, "force_id", -1)) != int(force_id):
                    continue
                target_frontier = frontline_enemy_count(state, target, force_id)
                target_distance = enemy_distance(state, target, force_id)
                target_troops = city_troops(state, target, force_id)
                improves = target_distance < source_distance
                if source_frontier == 0 and target_frontier > 0:
                    improves = True
                if not improves:
                    continue
                mover_power = sum(int(getattr(o, "unit_soldiers", 0)) + officer_quality(o) for o in movers)
                score = (source_distance - target_distance) * 120 + target_frontier * 100 + max(0, 2500 - target_troops) // 10 + mover_power // 100
                candidates.append((score, source, target, movers))
        if not candidates:
            return None
        _score, source, target, movers = max(candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99)), -int(getattr(row[2], "id", 99))))
        mover_ids = [int(getattr(o, "id", -1)) for o in movers]
        output = commands.cmd_gba_move(state, source, target, mover_ids, {})
        return StrategyAction(
            kind="redeploy",
            ok=True,
            simulated_input=f"城市菜单: {city_name(state, int(source.id))} / 军事 / 移动 / 目标 {city_name(state, int(target.id))}；调防武将: {[getattr(o, 'name', o.id) for o in movers]}",
            output=output,
            source_city_id=int(source.id),
            target_city_id=int(target.id),
        )

    def _try_rally_breakthrough(self, state: Any, force_id: int) -> StrategyAction | None:
        if not self._late_game():
            return None
        min_soldiers = 100
        candidates: list[tuple[int, Any, Any, Any, Any, list[Any], dict[str, Any]]] = []
        for source in owned_cities(state, force_id):
            for nid in list(getattr(source, "connected_cities", []) or []):
                target = state.get_city(int(nid))
                if target is None:
                    continue
                owner = int(getattr(target, "force_id", -1))
                if owner < 0 or owner == int(force_id):
                    continue
                edge = (int(getattr(source, "id", -1)), int(getattr(target, "id", -1)))
                failed_count, last_failed_month = self.failed_war_edges.get(edge, (0, -9999))
                cooldown_months = min(12, failed_count * 3)
                if failed_count >= 3 and self.month_index - last_failed_month < cooldown_months:
                    continue
                score, meta = visible_war_score(state, source, target, force_id, self.config, min_soldiers=min_soldiers)
                pressure_required = self._pressure_required(int(meta["required_troops"]))
                pressure_required = max(pressure_required, int(meta["enemy_visible_troops"]) + 100)
                gap = int(pressure_required) - int(meta["own_troops"])
                if gap <= 0:
                    continue
                for donor in owned_cities(state, force_id):
                    if int(getattr(donor, "id", -1)) == int(getattr(source, "id", -1)):
                        continue
                    movers = [
                        o for o in available_city_officers(state, donor, force_id)
                        if int(getattr(o, "unit_soldiers", 0)) > 0
                    ]
                    if not movers:
                        continue
                    path = owned_path(state, donor, source, force_id)
                    if len(path) < 2:
                        continue
                    next_city = path[1]
                    move_edge = (int(getattr(donor, "id", -1)), int(getattr(next_city, "id", -1)))
                    reverse_edge = (move_edge[1], move_edge[0])
                    if self.month_index - int(self.last_rally_moves.get(move_edge, -9999)) < 2:
                        continue
                    if self.month_index - int(self.last_rally_moves.get(reverse_edge, -9999)) < 6:
                        continue
                    movers.sort(
                        key=lambda o: (int(getattr(o, "unit_soldiers", 0)), officer_quality(o), -int(getattr(o, "id", 0))),
                        reverse=True,
                    )
                    chosen = movers[:5]
                    moved_troops = sum(max(0, int(getattr(o, "unit_soldiers", 0))) for o in chosen)
                    if moved_troops <= 0:
                        continue
                    closes_now = int(getattr(next_city, "id", -1)) == int(getattr(source, "id", -1)) and int(meta["own_troops"]) + moved_troops >= pressure_required
                    rally_score = (50000 if closes_now else 0) + min(moved_troops, gap) * 10
                    rally_score -= (len(path) - 1) * 500
                    rally_score += int(score) // 10
                    rally_score -= failed_count * 3000
                    rally_meta = {
                        "source_city_id": int(getattr(source, "id", -1)),
                        "target_city_id": int(getattr(target, "id", -1)),
                        "target_name": city_name(state, int(getattr(target, "id", -1))),
                        "staging_city_id": int(getattr(next_city, "id", -1)),
                        "own_troops_before": int(meta["own_troops"]),
                        "moved_troops": moved_troops,
                        "pressure_required_troops": int(pressure_required),
                        "gap_before": gap,
                        "path_steps_remaining": len(path) - 1,
                        "information_scope": self.config.information_scope,
                    }
                    candidates.append((rally_score, donor, next_city, source, target, chosen, rally_meta))
        if not candidates:
            return None
        _score, donor, next_city, source, target, movers, meta = max(
            candidates,
            key=lambda row: (
                row[0],
                -int(getattr(row[1], "id", 99)),
                -int(getattr(row[2], "id", 99)),
                -int(getattr(row[3], "id", 99)),
                -int(getattr(row[4], "id", 99)),
            ),
        )
        move_edge = (int(getattr(donor, "id", -1)), int(getattr(next_city, "id", -1)))
        self.last_rally_moves[move_edge] = self.month_index
        mover_ids = [int(getattr(o, "id", -1)) for o in movers]
        output = commands.cmd_gba_move(state, donor, next_city, mover_ids, {})
        ok = "移动完成" in output or "移動" in output
        return StrategyAction(
            kind="rally_breakthrough",
            ok=ok,
            simulated_input=(
                f"城市菜单: {city_name(state, int(donor.id))} / 军事 / 移动 / "
                f"突破口集结 {city_name(state, int(next_city.id))}；目标出发城: {city_name(state, int(source.id))}；"
                f"目标敌城: {city_name(state, int(target.id))}；武将: {[getattr(o, 'name', o.id) for o in movers]}"
            ),
            output=output,
            source_city_id=int(donor.id),
            target_city_id=int(next_city.id),
            metadata=meta,
        )

    def _try_reinforce_front(self, state: Any, force_id: int) -> StrategyAction | None:
        if not self._late_game():
            return None
        min_soldiers = 100 if self._late_game() else 300
        weak_fronts = [
            city for city in owned_cities(state, force_id)
            if frontline_enemy_count(state, city, force_id) > 0
            and not selected_attackers(state, city, force_id, min_soldiers=min_soldiers)
        ]
        if not weak_fronts:
            return None
        candidates: list[tuple[int, Any, Any, list[Any]]] = []
        for target in weak_fronts:
            for nid in list(getattr(target, "connected_cities", []) or []):
                source = state.get_city(int(nid))
                if source is None or int(getattr(source, "force_id", -1)) != int(force_id):
                    continue
                source_officers = city_officers(state, source, force_id)
                source_frontier = frontline_enemy_count(state, source, force_id)
                if len(source_officers) <= 1 and source_frontier > 0:
                    continue
                movers = [
                    o for o in available_city_officers(state, source, force_id)
                    if int(getattr(o, "unit_soldiers", 0)) >= int(min_soldiers)
                ]
                movers.sort(
                    key=lambda o: (int(getattr(o, "unit_soldiers", 0)), officer_quality(o), -int(getattr(o, "id", 0))),
                    reverse=True,
                )
                if not movers:
                    continue
                mover_limit = len(movers)
                if source_frontier > 0:
                    mover_limit = min(mover_limit, max(0, len(source_officers) - 1))
                chosen = movers[:min(3, mover_limit)]
                if not chosen:
                    continue
                score = frontline_enemy_count(state, target, force_id) * 500
                score += sum(int(getattr(o, "unit_soldiers", 0)) + officer_quality(o) for o in chosen) // 10
                score += 200 if source_frontier == 0 else 0
                candidates.append((score, source, target, chosen))
        if not candidates:
            return None
        _score, source, target, movers = max(candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99)), -int(getattr(row[2], "id", 99))))
        mover_ids = [int(getattr(o, "id", -1)) for o in movers]
        output = commands.cmd_gba_move(state, source, target, mover_ids, {})
        return StrategyAction(
            kind="reinforce_front",
            ok=True,
            simulated_input=f"城市菜单: {city_name(state, int(source.id))} / 军事 / 移动 / 前线增援 {city_name(state, int(target.id))}；武将: {[getattr(o, 'name', o.id) for o in movers]}",
            output=output,
            source_city_id=int(source.id),
            target_city_id=int(target.id),
        )

    def _try_transport(self, state: Any, force_id: int) -> StrategyAction | None:
        front_targets = [
            city for city in owned_cities(state, force_id)
            if frontline_enemy_count(state, city, force_id) > 0
            and (int(getattr(city, "gold", 0)) < 500 or int(getattr(city, "food", 0)) < 800)
        ]
        if not front_targets:
            return None
        candidates: list[tuple[int, Any, Any, Any, dict[str, int]]] = []
        for target in front_targets:
            for source in owned_cities(state, force_id):
                if int(getattr(source, "id", -1)) == int(getattr(target, "id", -1)):
                    continue
                if frontline_enemy_count(state, source, force_id) > 0:
                    continue
                if int(getattr(source, "gold", 0)) < 800 and int(getattr(source, "food", 0)) < 1200:
                    continue
                actor = max(
                    available_city_officers(state, source, force_id),
                    key=lambda o: (int(getattr(o, "politics", 0)), officer_quality(o), -int(getattr(o, "id", 0))),
                    default=None,
                )
                if actor is None:
                    continue
                max_packet = commands.gba_transfer_packet_max(state, source, target)
                payload = {
                    "gold": min(1200, max(0, int(getattr(source, "gold", 0)) - 500), int(max_packet.get("gold", 0))),
                    "food": min(1800, max(0, int(getattr(source, "food", 0)) - 700), int(max_packet.get("food", 0))),
                }
                payload = {k: v for k, v in payload.items() if int(v) > 0}
                if not payload:
                    continue
                distance = enemy_distance(state, target, force_id)
                need = max(0, 500 - int(getattr(target, "gold", 0))) + max(0, 800 - int(getattr(target, "food", 0)))
                score = need * 2 + frontline_enemy_count(state, target, force_id) * 200 - distance * 10 + int(getattr(actor, "politics", 0))
                candidates.append((score, source, target, actor, payload))
        if not candidates:
            return None
        _score, source, target, actor, payload = max(candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99)), -int(getattr(row[2], "id", 99))))
        output = commands.cmd_gba_transport(state, source, target, actor, payload)
        ok = "完成" in output or "输送" in output or "輸送" in output
        return StrategyAction(
            kind="transport",
            ok=ok,
            simulated_input=f"城市菜单: {city_name(state, int(source.id))} / 军事 / 输送 / 目标 {city_name(state, int(target.id))}；执行武将: {getattr(actor, 'name', actor.id)}；资源: {payload}",
            output=output,
            source_city_id=int(source.id),
            target_city_id=int(target.id),
        )

    def _try_conscript(self, state: Any, force_id: int) -> StrategyAction | None:
        candidates: list[tuple[int, Any, Any, int]] = []
        for city in owned_cities(state, force_id):
            if frontline_enemy_count(state, city, force_id) <= 0:
                continue
            if int(getattr(city, "gold", 0)) < 50 or int(getattr(city, "food", 0)) < 50:
                continue
            actor = max(available_city_officers(state, city, force_id), key=lambda o: (officer_quality(o), -int(getattr(o, "id", 0))), default=None)
            if actor is None:
                continue
            desired = 20 if self._late_game() else 8
            score = frontline_enemy_count(state, city, force_id) * 300 + max(0, 2500 - city_troops(state, city, force_id)) // 10
            candidates.append((score, city, actor, desired))
        if not candidates:
            return None
        _score, city, actor, amount = max(candidates, key=lambda row: (row[0], -int(getattr(row[1], "id", 99))))
        output = commands.cmd_conscript(state, city, actor, amount)
        ok = not output.startswith("无法") and not output.startswith("不能") and not output.startswith("徴兵上限为0")
        return StrategyAction(
            kind="conscript",
            ok=ok,
            simulated_input=f"城市菜单: {city_name(state, int(city.id))} / 军事 / 征兵；执行武将: {getattr(actor, 'name', actor.id)}；数量: {amount}百人",
            output=output,
            source_city_id=int(city.id),
        )

    def _try_train(self, state: Any, force_id: int) -> StrategyAction | None:
        for city in sorted(owned_cities(state, force_id), key=lambda c: (-int(getattr(c, "gold", 0)), int(getattr(c, "id", 0)))):
            if frontline_enemy_count(state, city, force_id) > 0:
                continue
            officers = [
                o for o in available_city_officers(state, city, force_id)
                if int(getattr(o, "training", 100)) < 70 and int(getattr(o, "unit_soldiers", 0)) >= 300
            ]
            if len(officers) < 2:
                continue
            chosen = sorted(officers, key=lambda o: (officer_quality(o), int(getattr(o, "unit_soldiers", 0))), reverse=True)[:6]
            output = commands.cmd_train(state, city, chosen, 3)
            return StrategyAction(
                kind="train",
                ok=True,
                simulated_input=f"城市菜单: {city_name(state, int(city.id))} / 军事 / 训练；武将: {[getattr(o, 'name', o.id) for o in chosen]}；月数: 3",
                output=output,
                source_city_id=int(city.id),
            )
        return None


def ruler_fate(state: Any, force_id: int) -> str:
    force = state.get_force(int(force_id))
    if force is None:
        return "势力消失"
    ruler = state.get_officer(int(getattr(force, "ruler_id", -1)))
    if ruler is None:
        return "主君不存在"
    if bool(getattr(ruler, "is_captured", False)):
        return "主君被俘"
    if not bool(getattr(ruler, "is_alive", True)):
        return "主君阵亡"
    return "失去全部城池"


VISIBLE_EVENT_HISTORY_ATTRS = (
    "gba_visible_event_history",
    "gba_annual_special_event_history",
    "gba_d0_rebellion_history",
    "gba_d0_desertion_history",
    "gba_war_launch_records",
    "gba_force_collapse_history",
)


def visible_event_cursors(state: Any) -> dict[str, int]:
    return {
        attr: len(list(getattr(state, attr, []) or []))
        for attr in VISIBLE_EVENT_HISTORY_ATTRS
    }


def _history_added(state: Any, cursors: dict[str, int], attr: str) -> list[Any]:
    rows = list(getattr(state, attr, []) or [])
    return rows[max(0, int(cursors.get(attr, 0))):]


def _append_unique(lines: list[str], seen: set[str], text: str) -> None:
    clean = str(text).strip()
    if not clean or clean in seen:
        return
    seen.add(clean)
    lines.append(clean)


def _signed_delta(value: Any) -> str:
    try:
        v = int(value)
    except Exception:
        v = 0
    return f"+{v}" if v > 0 else str(v)


def _delta_summary(deltas: dict[str, Any]) -> str:
    names = {
        "food": "兵粮",
        "population": "人口",
        "flood_control": "治水",
        "development": "开发",
        "commerce": "商业",
        "tech": "技术",
        "loyalty_people": "民忠",
        "harvest_flags": "收获标记",
    }
    parts = []
    for key, value in deltas.items():
        if key == "harvest_flags":
            continue
        parts.append(f"{names.get(str(key), str(key))}{_signed_delta(value)}")
    return "、".join(parts)


def _format_annual_special_event(row: Any) -> str:
    rec = dict(row or {})
    name_map = {"いなご": "蝗灾", "疫病": "疫病", "洪水": "洪水", "台風": "台风", "豊作": "丰作", "凶作": "凶作"}
    event_name = name_map.get(str(rec.get("event_name", "")), str(rec.get("event_name", "年度事件")))
    city = str(rec.get("city_name", rec.get("city_id", "")))
    deltas = rec.get("deltas", {})
    delta_text = _delta_summary(dict(deltas)) if isinstance(deltas, dict) else ""
    affected = tuple(rec.get("affected_officer_ids", ()) or ())
    affected_text = f"；影响武将{len(affected)}人" if affected else ""
    suffix = f"：{delta_text}" if delta_text else ""
    return f"【年度事件】{event_name}：{city}{suffix}{affected_text}。"


def _format_rebellion_event(state: Any, row: Any) -> str:
    rec = dict(row or {})
    city = str(rec.get("city_name") or city_name(state, int(rec.get("city_id", -1))))
    old_force = force_name(state, int(rec.get("old_force_id", -1)))
    strength = int(rec.get("rebel_strength_100", rec.get("rebel_strength", 0)) or 0)
    drained = int(rec.get("soldiers_drained", 0) or 0)
    extra = f"；兵力-{drained}" if drained > 0 else ""
    return f"【反乱】{city}发生住民反乱，原属{old_force}，叛军兵力{strength}百，城市中立{extra}。"


def _format_desertion_event(state: Any, row: Any) -> str:
    rec = dict(row or {})
    move = rec.get("move", {}) if isinstance(rec.get("move", {}), dict) else {}
    officer = str(rec.get("officer_name", "#"))
    mode = str(move.get("mode", rec.get("mode", "desertion")))
    label = "寝返" if mode == "defection" else "出奔"
    old_force = force_name(state, int(move.get("old_force_id", rec.get("old_force_id", -1)) or -1))
    new_force_id = int(move.get("new_force_id", -1) or -1)
    new_force = force_name(state, new_force_id) if new_force_id >= 0 else "在野"
    return f"【{label}】{officer} {old_force}->{new_force}。"


def _format_war_launch_event(state: Any, row: Any) -> str:
    source_city_id = int(getattr(row, "source_city_id", -1))
    target_city_id = int(getattr(row, "target_city_id", -1))
    source_force_id = int(getattr(row, "source_force_id", -1))
    target_force_id = int(getattr(row, "target_force_id", -1))
    attacker_ids = tuple(getattr(row, "attacker_ids", ()) or ())
    names = [
        str(getattr(state.get_officer(int(oid)), "name", oid))
        for oid in attacker_ids
        if state.get_officer(int(oid)) is not None
    ]
    name_text = f"；出征武将: {names}" if names else ""
    return (
        f"【战争】{force_name(state, source_force_id)} 从 {city_name(state, source_city_id)} "
        f"进攻 {force_name(state, target_force_id)} 的 {city_name(state, target_city_id)}{name_text}。"
    )


def _format_force_collapse_event(state: Any, row: Any) -> str:
    rec = dict(row or {})
    fid = int(rec.get("force_id", -1) or -1)
    neutralized = tuple(rec.get("neutralized_city_ids", ()) or ())
    if not neutralized and force_name(state, fid).startswith("F"):
        return ""
    city_text = f"；城市转为空城: {[city_name(state, int(cid)) for cid in neutralized]}" if neutralized else ""
    return f"【灭亡】{force_name(state, fid)} 势力失去可用武将并解体{city_text}。"


def collect_visible_event_lines(state: Any, cursors: dict[str, int]) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    annual_rows = _history_added(state, cursors, "gba_annual_special_event_history")
    rebellion_rows = _history_added(state, cursors, "gba_d0_rebellion_history")
    desertion_rows = _history_added(state, cursors, "gba_d0_desertion_history")
    war_rows = _history_added(state, cursors, "gba_war_launch_records")
    collapse_rows = _history_added(state, cursors, "gba_force_collapse_history")
    annual_raw_messages = {
        str(dict(row or {}).get("message", "")).strip()
        for row in annual_rows
        if isinstance(row, dict)
    }
    for row in _history_added(state, cursors, "gba_visible_event_history"):
        if isinstance(row, dict):
            message = str(row.get("message", "")).strip()
            if message in annual_raw_messages:
                continue
            if rebellion_rows and message.startswith("【反乱】"):
                continue
            if desertion_rows and (message.startswith("【出走/寝返り】") or message.startswith("【出奔】") or message.startswith("【寝返】")):
                continue
            _append_unique(lines, seen, message)
    for row in annual_rows:
        _append_unique(lines, seen, _format_annual_special_event(row))
    for row in rebellion_rows:
        _append_unique(lines, seen, _format_rebellion_event(state, row))
    for row in desertion_rows:
        _append_unique(lines, seen, _format_desertion_event(state, row))
    for row in war_rows:
        _append_unique(lines, seen, _format_war_launch_event(state, row))
    for row in collapse_rows:
        _append_unique(lines, seen, _format_force_collapse_event(state, row))
    return lines


def run_external_player_strategy(
    state: Any,
    selected_force_id: int,
    *,
    scenario_id: int,
    difficulty: str,
    seed: int,
    max_months: int = 420,
    config: StrategyConfig | None = None,
    progress_label: str = "",
    progress_interval: int = 0,
) -> StrategyRunResult:
    cfg = config or StrategyConfig(difficulty=difficulty)
    player = FastUnifyPlayer(cfg)
    tm = TurnManager(state, player_force_ids=[int(selected_force_id)], notify_fn=lambda _msg: None)
    records: list[StrategyMonth] = []
    battle_count = 0
    action_count = 0
    timeout = True
    for idx in range(1, int(max_months) + 1):
        refresh_force_city_lists(state)
        before_cities = {int(getattr(c, "id", -1)) for c in owned_cities(state, selected_force_id)}
        rec = player.play_month(state, selected_force_id, idx)
        battle_count += sum(1 for a in rec.actions if a.kind == "war")
        action_count += len(rec.actions)
        event_cursors = visible_event_cursors(state)
        tm.process_turn()
        refresh_force_city_lists(state)
        rec.events.extend(collect_visible_event_lines(state, event_cursors))
        after_cities = {int(getattr(c, "id", -1)) for c in owned_cities(state, selected_force_id)}
        for cid in sorted(before_cities - after_cities):
            city = state.get_city(cid)
            new_owner = int(getattr(city, "force_id", -1)) if city is not None else -1
            owner_name = force_name(state, new_owner) if new_owner >= 0 else "空城/中立"
            rec.events.append(f"【失城】{city_name(state, cid)} 易主为 {owner_name}")
        rec.com_summary = force_summary(state)
        records.append(rec)
        if int(progress_interval) > 0 and idx % int(progress_interval) == 0:
            print(f"  progress {progress_label} month={idx} summary={rec.com_summary}", flush=True)
        if not owned_cities(state, selected_force_id):
            rec.events.append(f"【灭亡】{force_name(state, selected_force_id)} 势力灭亡（{ruler_fate(state, selected_force_id)}）")
            timeout = False
            break
        alive = alive_force_ids(state)
        if len(alive) <= 1 and not neutral_cities(state):
            timeout = False
            break
    return build_result(
        state,
        strategy=cfg.name,
        scenario_id=scenario_id,
        selected_force_id=selected_force_id,
        difficulty=difficulty,
        seed=seed,
        records=records,
        timeout=timeout,
        battle_count=battle_count,
        action_count=action_count,
    )


def run_builtin_com_strategy(
    state: Any,
    selected_force_id: int,
    *,
    scenario_id: int,
    difficulty: str,
    seed: int,
    max_months: int = 420,
    progress_label: str = "",
    progress_interval: int = 0,
) -> StrategyRunResult:
    tm = TurnManager(state, player_force_ids=[], notify_fn=lambda _msg: None)
    records: list[StrategyMonth] = []
    battle_count_before = len(tuple(getattr(state, "gba_war_launch_records", ()) or ()))
    action_count = 0
    timeout = True
    for idx in range(1, int(max_months) + 1):
        refresh_force_city_lists(state)
        before = force_summary(state)
        for force in list(getattr(state, "forces", []) or []):
            setattr(force, "gba_last_strategic_com_history", [])
        event_cursors = visible_event_cursors(state)
        tm.process_turn()
        refresh_force_city_lists(state)
        histories: list[Any] = []
        for force in list(getattr(state, "forces", []) or []):
            histories.extend(list(getattr(force, "gba_last_strategic_com_history", []) or []))
        action_count += len(histories)
        records.append(StrategyMonth(
            month_index=idx,
            year=int(getattr(state, "current_year", 0)),
            month=int(getattr(state, "current_month", 0)),
            force_snapshot=before,
            actions=[],
            com_summary=force_summary(state),
            events=collect_visible_event_lines(state, event_cursors),
        ))
        if int(progress_interval) > 0 and idx % int(progress_interval) == 0:
            print(f"  progress {progress_label} month={idx} summary={force_summary(state)}", flush=True)
        alive = alive_force_ids(state)
        if len(alive) <= 1 and not neutral_cities(state):
            timeout = False
            break
    return build_result(
        state,
        strategy="com_builtin",
        scenario_id=scenario_id,
        selected_force_id=selected_force_id,
        difficulty=difficulty,
        seed=seed,
        records=records,
        timeout=timeout,
        battle_count=max(0, len(tuple(getattr(state, "gba_war_launch_records", ()) or ())) - battle_count_before),
        action_count=action_count,
    )


def build_result(
    state: Any,
    *,
    strategy: str,
    scenario_id: int,
    selected_force_id: int,
    difficulty: str,
    seed: int,
    records: list[StrategyMonth],
    timeout: bool,
    battle_count: int,
    action_count: int,
) -> StrategyRunResult:
    refresh_force_city_lists(state)
    alive = alive_force_ids(state)
    winner = alive[0] if len(alive) == 1 else -1
    selected_won = int(winner) == int(selected_force_id)
    return StrategyRunResult(
        strategy=strategy,
        scenario_id=int(scenario_id),
        selected_force_id=int(selected_force_id),
        selected_force_name=force_name(state, selected_force_id),
        difficulty=difficulty,
        seed=int(seed),
        months_run=len(records),
        winner_force_id=int(winner),
        winner_force_name=force_name(state, winner) if winner >= 0 else "未决",
        selected_won=bool(selected_won),
        unified_world=bool(len(alive) == 1 and not neutral_cities(state)),
        timeout=bool(timeout),
        battle_count=int(battle_count),
        action_count=int(action_count),
        neutral_city_count=len(neutral_cities(state)),
        final_force_summary=force_summary(state),
        month_records=records,
    )


def clean_interaction_lines(result: StrategyRunResult, *, max_months_in_doc: int = 9999) -> list[str]:
    lines: list[str] = []
    for rec in result.month_records[:max(0, int(max_months_in_doc))]:
        lines.append(f"===== 回合 {rec.month_index} / {rec.year}年{rec.month}月 / {rec.force_snapshot} =====")
        for action in rec.actions:
            if action.simulated_input:
                lines.append(f"[模拟输入] {action.simulated_input}")
            if action.output:
                lines.append("[输出]")
                lines.extend(str(action.output).strip().splitlines())
            if action.battle_result:
                lines.append("[输出] 战斗结算")
                lines.extend(str(action.battle_result).strip().splitlines())
        for ev in rec.events:
            lines.append(f"[事件] {ev}")
        if result.strategy == "com_builtin":
            lines.append(f"[输出] COM月度处理后势力: {rec.com_summary}")
        elif rec.com_summary:
            lines.append(f"[输出] 月末处理后势力: {rec.com_summary}")
        lines.append("")
    return lines


def strategy_policy_lines(strategy_name: str) -> list[str]:
    if strategy_name == "player_fast_unify":
        return [
            "策略来源: 外部自动玩家策略，不是 GBA 内置 COM AI。",
            "日志边界: 交互日志只记录 [模拟输入] 和 [输出]，不写内部评分诊断行。",
            "事件边界: [事件] 记录月末新增的玩家可见/公共可见事件，包括战争、外交、年度灾害/年度事件、反乱、出奔/寝返、势力解体等；D0:52B4 城市自然衰减只进内部月度衰减记录。",
            "信息边界: visible_map；读取地图归属、邻接、己方武将/兵力、本城在野登用候选、目标城可见总兵力和资源；战争评分不读取敌方武将能力。",
            "节奏规则: 每月最多 8 个战略动作，最多 4 场战争；战争命令本身仍调用 runtime 的正常出征和战斗结算接口。",
            "时间窗: 第 12 月起逐步降低安全门槛（每 6 月 −5%，最多 −40%，不低于敌城可见兵力+100），第 36 月起启用跨城集结与前线补强；上级难度下分别提前到第 6、第 24 月。",
            "规划规则: 优先安全战争；末势力收尾降低安全门槛；失败出征边短期降权（连败 3 次后冷却，最多 12 月）；无安全战争时接收空城、登用本城在野武将、在安全后方城追加内政投资（商业→年收金、开发→人口征兵、治水→降低灾害风险、技术→兵器）、成组前线调防、后期跨城集结与补强无可出阵武将的前线、后方向前线输送金粮、前线征兵（前期 8 百人，后期 20 百人），最后才在安全后方训练。",
            f"评分公式: {FastUnifyPlayer.formula_description}",
        ]
    return [
        "策略来源: 游戏运行时建模 COM 策略，走 StrategicAI/TurnManager 的 COM 回合入口。",
        "日志边界: 文档只记录月度处理后的玩家可读势力摘要，不展开内部 COM score/reason 诊断。",
        "事件边界: [事件] 记录月末新增的玩家可见/公共可见事件，包括战争、外交、年度灾害/年度事件、反乱、出奔/寝返、势力解体等；D0:52B4 城市自然衰减只进内部月度衰减记录。",
        "信息边界: 由 StrategicAI 自身决定；本比较不额外注入外部目标选择。",
        "节奏规则: 由 execute_strategic_com_turn 的月度 COM 执行器控制。",
    ]


def action_summary_lines(result: StrategyRunResult) -> list[str]:
    counts: dict[str, int] = {}
    active_months = 0
    for rec in result.month_records:
        if rec.actions:
            active_months += 1
        for action in rec.actions:
            counts[action.kind] = counts.get(action.kind, 0) + 1
    if result.strategy == "com_builtin":
        return [
            f"- 月度记录数: {len(result.month_records)}",
            f"- COM战略动作数: {result.action_count}",
            f"- COM战争数: {result.battle_count}",
        ]
    ordered = ["war", "claim_neutral", "recruit", "develop", "redeploy", "rally_breakthrough", "reinforce_front", "transport", "conscript", "train"]
    lines = [
        f"- 有外部玩家动作的月份: {active_months}",
        f"- 动作分类: " + ", ".join(f"{key}={counts.get(key, 0)}" for key in ordered),
    ]
    last_with_action = next((rec for rec in reversed(result.month_records) if rec.actions), None)
    if last_with_action is not None:
        lines.append(f"- 最后一次外部动作: 回合 {last_with_action.month_index} / {last_with_action.year}年{last_with_action.month}月")
    return lines


def result_to_markdown(result: StrategyRunResult, *, scenario_title: str, max_months_in_doc: int = 9999) -> str:
    status = "成功统一" if result.selected_won and result.unified_world and not result.timeout else "未由该主角统一"
    lines = [
        f"# 剧本 {result.scenario_id} {scenario_title} - {result.selected_force_name} - {result.strategy}",
        "",
        "## 结果",
        "",
        f"- 主角: {result.selected_force_id}:{result.selected_force_name}",
        f"- 策略: {result.strategy}",
        f"- 难度记录: {result.difficulty}",
        f"- RNG seed: {result.seed}",
        f"- 状态: {status}",
        f"- 月数: {result.months_run}",
        f"- 战斗数: {result.battle_count}",
        f"- 战略动作数: {result.action_count}",
        f"- 胜者: {result.winner_force_id}:{result.winner_force_name}",
        f"- 空城剩余: {result.neutral_city_count}",
        f"- 最终势力: {result.final_force_summary}",
        f"- 超时: {result.timeout}",
        "",
        "## 策略说明",
        "",
    ]
    lines.extend(f"- {line}" for line in strategy_policy_lines(result.strategy))
    lines.extend([
        "",
        "## 动作摘要",
        "",
    ])
    lines.extend(action_summary_lines(result))
    lines.extend([
        "",
        "## 交互与输出",
        "",
        "```text",
    ])
    lines.extend(clean_interaction_lines(result, max_months_in_doc=max_months_in_doc))
    lines.extend([
        "```",
        "",
    ])
    return "\n".join(lines)
