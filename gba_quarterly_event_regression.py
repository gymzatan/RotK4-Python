"""Source-only focused regression for the GBA quarterly event root."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable


EXPECTED_CALL_ORDER = (
    0x0806632C,
    0x08069AA4,
    0x080678E8,
    0x08067D28,
    0x08067D98,
    0x08068370,
    0x080687FC,
    0x08068B30,
    0x08068F6C,
    0x08069000,
    0x080691B0,
    0x080692FC,
    0x08069344,
    0x080695C8,
    0x08069644,
    0x080699F8,
)


@dataclass(frozen=True)
class QuarterlyEventRegressionReport:
    ok: bool
    check_count: int
    checks: tuple[dict[str, Any], ...]
    failures: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class RecordingRng:
    def __init__(self, seed: int) -> None:
        self.seed = int(seed) & 0xFFFFFFFF
        self.calls: list[dict[str, int]] = []

    def rand(self, modulus: int) -> int:
        n = int(modulus) & 0xFFFF
        if n <= 0:
            value = 0
        else:
            self.seed = (1103515245 * self.seed + 12345) & 0xFFFFFFFF
            value = ((self.seed >> 16) & 0x7FFF) % n
        self.calls.append({"n": n, "value": value})
        return value

    def randint(self, lower: int, upper: int) -> int:
        lo, hi = int(lower), int(upper)
        if hi < lo:
            lo, hi = hi, lo
        return lo + self.rand(hi - lo + 1)

    def prob(self, percent: int) -> bool:
        return self.rand(100) < max(0, min(100, int(percent)))

    def get_seed32(self) -> int:
        return self.seed

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


class ScriptedRng:
    def __init__(
        self,
        expected: list[tuple[int, int]],
        *,
        default: Callable[[int], int] | None = None,
    ) -> None:
        self.expected = list(expected)
        self.default = default
        self.calls: list[dict[str, int]] = []

    def rand(self, modulus: int) -> int:
        n = int(modulus) & 0xFFFF
        if self.expected:
            expected_n, value = self.expected.pop(0)
            if n != int(expected_n):
                raise AssertionError(f"RNG modulus changed: expected {expected_n}, got {n}")
        elif self.default is not None:
            value = int(self.default(n))
        else:
            raise AssertionError(f"unexpected RNG call rand({n})")
        result = 0 if n == 0 else int(value) % n
        self.calls.append({"n": n, "value": result})
        return result

    def randint(self, lower: int, upper: int) -> int:
        lo, hi = int(lower), int(upper)
        if hi < lo:
            lo, hi = hi, lo
        return lo + self.rand(hi - lo + 1)

    def prob(self, percent: int) -> bool:
        return self.rand(100) < max(0, min(100, int(percent)))


def _load_runtime() -> dict[str, Any]:
    root = Path(__file__).resolve().parent
    runtime_root = root / "rom_free_csv_runtime"
    sys.path.insert(0, str(runtime_root))
    import run_game

    asset_dir = run_game._resolve_asset_dir(None)
    os.environ[run_game._assets.GBA_ASSET_DIR_ENV] = str(asset_dir)
    run_game._validate_game_data_pack(asset_dir)
    run_game._install_package_shell()
    run_game._install_rom_forbid_hooks()
    package = run_game.PKG
    return {
        "localization": importlib.import_module(f"{package}.data.localization"),
        "quarterly": importlib.import_module(f"{package}.data.quarterly_events"),
        "scenario": importlib.import_module(f"{package}.data.scenario_data"),
        "strategic": importlib.import_module(f"{package}.data.strategic_ai"),
        "turn_manager": importlib.import_module(f"{package}.game.turn_manager"),
    }


def _human_flag(state: Any, force_id: int, value: bool) -> None:
    raw = bytearray(getattr(state, "gba_global_02013500_raw"))
    raw[0x1D + (int(force_id) & 0xFF)] = 1 if value else 0
    state.gba_global_02013500_raw = bytes(raw)


def _message_checks(events: list[dict[str, Any]]) -> None:
    for event in events:
        message = str(event.get("message", ""))
        if not message.strip():
            raise AssertionError(f"empty visible event: {event}")
        if "0x080" in message or "referenced_text:" in message:
            raise AssertionError(f"internal implementation text leaked to player message: {message!r}")


def _check_root_all_scenarios(modules: dict[str, Any]) -> dict[str, Any]:
    localization = modules["localization"]
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    localization.set_language("chs")
    rows: list[dict[str, Any]] = []
    for scenario_id in range(6):
        for month in (1, 4, 7, 10):
            state = scenario.build_scenario(scenario_id)
            state.current_month = month
            shown: list[str] = []
            state.gba_visible_event_notify_sink = shown.append
            rng = RecordingRng(0x4A170000 + scenario_id * 0x100 + month)
            result = quarterly.gba_quarterly_event_root_08069a9c(
                state,
                rng,
                successor_choice=lambda _state, _force_id, candidate_ids: candidate_ids[0],
                governor_choice=lambda _state, _city_id, candidate_ids: candidate_ids[0],
            )
            if tuple(result["call_order"]) != EXPECTED_CALL_ORDER:
                raise AssertionError(f"scenario {scenario_id} month {month} call order changed")
            events = list(getattr(state, "gba_last_visible_events", ()) or ())
            _message_checks(events)
            if shown != [str(event["message"]) for event in events]:
                raise AssertionError(f"scenario {scenario_id} month {month} notify order differs from event order")
            rows.append(
                {
                    "scenario_id": scenario_id,
                    "month": month,
                    "rng_calls": len(rng.calls),
                    "visible_events": len(events),
                }
            )
    return {"name": "all_scenario_quarter_roots", "cases": len(rows), "rows": tuple(rows)}


def _check_harvest_rng_order(modules: dict[str, Any]) -> dict[str, Any]:
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    state = scenario.build_scenario(0)
    state.current_month = 7
    eligible = tuple(
        int(city.id)
        for city in state.cities
        if (int.from_bytes(bytes(city.gba_runtime_raw_record)[0x56:0x58], "little") & 0x000E) == 0
    )
    if len(eligible) < 7:
        raise AssertionError("harvest fixture requires at least seven eligible cities")
    script: list[tuple[int, int]] = [(100, 99)] + [(43, 0)] * 200
    script += [(100, 0), (3, 1), (3, 2)] * 2
    script += [(100, 99)] * (len(eligible) - 2)
    script += [(100, 0), (3, 1), (3, 2)] * 5
    script += [(100, 99)] * (len(eligible) - 5)
    rng = ScriptedRng(script)
    result = quarterly.gba_bumper_harvest_08069000(state, rng)
    if rng.expected:
        raise AssertionError(f"harvest left {len(rng.expected)} scripted RNG calls unused")
    if tuple(len(rows) for rows in result["passes"]) != (2, 5):
        raise AssertionError(f"harvest repeat semantics changed: {result['passes']}")
    if len(result["applied"]) != 7:
        raise AssertionError("harvest did not retain first-pass mutations")
    first_hit_calls = rng.calls[201:204]
    if [row["n"] for row in first_hit_calls] != [100, 3, 3]:
        raise AssertionError(f"harvest price RNG is no longer interleaved with hit RNG: {first_hit_calls}")
    first_city = state.get_city(result["passes"][0][0]["city_id"])
    raw = bytes(first_city.gba_runtime_raw_record)
    if not (int.from_bytes(raw[0x56:0x58], "little") & 0x0040):
        raise AssertionError("first-pass bumper-harvest flag was discarded")
    return {
        "name": "bumper_harvest_rng_and_repeat",
        "eligible": len(eligible),
        "rng_calls": len(rng.calls),
        "pass_sizes": (2, 5),
    }


def _check_typhoon_rejection_sampling(modules: dict[str, Any]) -> dict[str, Any]:
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    strategic = modules["strategic"]
    state = scenario.build_scenario(0)
    state.current_month = 4
    initial = next(
        city
        for city in state.cities
        if len(strategic._city_neighbor_list_080ac36c(state, int(city.id), 0x80)) >= 2
    )
    neighbors = tuple(strategic._city_neighbor_list_080ac36c(state, int(initial.id), 0x80))
    blocked_id, next_id = neighbors[0], neighbors[1]
    quarterly._set_flag(state, state.get_city(blocked_id), 0x0008)
    for neighbor_id in strategic._city_neighbor_list_080ac36c(state, next_id, 0x80):
        if int(neighbor_id) != int(next_id):
            quarterly._set_flag(state, state.get_city(neighbor_id), 0x0008)
    quarterly._clear_flag(state, initial, 0x0008)
    quarterly._clear_flag(state, state.get_city(next_id), 0x0008)
    blocked_index = neighbors.index(blocked_id)
    next_index = neighbors.index(next_id)
    rng = ScriptedRng(
        [
            (100, 99),
            (43, int(initial.id)),
            (len(neighbors), blocked_index),
            (len(neighbors), next_index),
        ]
    )
    result = quarterly.gba_typhoon_08068b30(state, rng)
    if rng.expected:
        raise AssertionError("typhoon did not consume both rejection-sampling rolls")
    first = result["route"][0]
    if tuple(first["selection_rolls"]) != (blocked_index, next_index):
        raise AssertionError(f"typhoon rejection sampling changed: {first}")
    if first["chance50_called"]:
        raise AssertionError("typhoon called chance50 before route index 5")
    if [row["n"] for row in rng.calls[-2:]] != [len(neighbors), len(neighbors)]:
        raise AssertionError("typhoon shrank the neighbor modulus during rejection sampling")
    return {
        "name": "typhoon_original_neighbor_modulus",
        "initial_city_id": int(initial.id),
        "neighbor_count": len(neighbors),
        "selection_rolls": tuple(first["selection_rolls"]),
    }


def _check_resource_chain(modules: dict[str, Any]) -> dict[str, Any]:
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    strategic = modules["strategic"]
    state = scenario.build_scenario(0)
    state.current_month = 7
    target = None
    target_chain: tuple[int, ...] = ()
    for city in state.cities:
        if int(city.force_id) < 0 or strategic._city_blocked_080aa790(city):
            continue
        chain = strategic._strict_city_owned_officer_ids_080a827c(state, int(city.id))
        if len(chain) >= 2 and strategic._force_head_officer_08009040(state, state.get_officer(chain[0])):
            target, target_chain = city, chain
            break
    if target is None:
        raise AssertionError("resource-shortage fixture requires a force-head city with two officers")
    commands = quarterly.commands
    original_b = commands.gba_city_report_metric_b_080ab540
    original_d = commands.gba_city_report_metric_d_080ab754
    commands.gba_city_report_metric_b_080ab540 = lambda _state, _city_id: 0
    commands.gba_city_report_metric_d_080ab754 = (
        lambda _state, city_id: 0xFFFF if int(city_id) == int(target.id) else 0
    )
    try:
        rng = RecordingRng(0x55AA7733)
        result = quarterly.gba_resource_shortage_08069644(state, rng)
    finally:
        commands.gba_city_report_metric_b_080ab540 = original_b
        commands.gba_city_report_metric_d_080ab754 = original_d
    row = next(item for item in result["cities"] if int(item["city_id"]) == int(target.id))
    officers = tuple(row["officers"])
    if tuple(item["officer_id"] for item in officers) != target_chain:
        raise AssertionError("resource-shortage traversal no longer starts at full city head")
    if not officers[0]["force_head_08009040"] or officers[0]["loyalty"] is not None:
        raise AssertionError("resource-shortage force head must only set the seen marker")
    if any(int(item["force_head_seen_count"]) < 1 for item in officers[1:]):
        raise AssertionError("resource-shortage tail lost the force-head-seen marker")
    return {
        "name": "resource_shortage_full_city_chain",
        "city_id": int(target.id),
        "officer_count": len(officers),
    }


def _check_rebellion_messages_and_timing(modules: dict[str, Any]) -> dict[str, Any]:
    scenario = modules["scenario"]
    strategic = modules["strategic"]
    immediate_rows: list[dict[str, Any]] = []
    for human in (False, True):
        state = scenario.build_scenario(0)
        city = next(item for item in state.cities if int(item.force_id) >= 0)
        chain = strategic._strict_city_owned_officer_ids_080a827c(state, int(city.id))
        rebel_id = chain[0]
        old_owner = int(city.force_id)
        _human_flag(state, old_owner, human)
        free_force_id = next(
            int(value)
            for value in strategic.gba_force_candidate_list_wrapper_08062234(state, 1)["candidate_buffer"]
            if int(value) != 0xFF
        )
        notify_owner_snapshots: list[int] = []
        state.gba_visible_event_notify_sink = (
            lambda _message, city=city, rows=notify_owner_snapshots: rows.append(int(city.force_id))
        )
        result = strategic.gba_rebellion_immediate_apply_surface_08066680(
            state,
            int(city.id),
            rebel_id,
            free_force_id,
            RecordingRng(0x1000 + int(human)),
        )
        expected_text_id = 463 if human else 464
        if tuple(result["visible_event"]["text_ids"]) != (expected_text_id, 1314):
            raise AssertionError(f"immediate rebellion human/COM text branch changed: {result['visible_event']}")
        if notify_owner_snapshots != [old_owner]:
            raise AssertionError("immediate rebellion message no longer precedes city-owner mutation")
        immediate_rows.append({"human": human, "text_id": expected_text_id})

    battle_rows: list[dict[str, Any]] = []
    for victory_fixture in (False, True):
        for human in (False, True):
            state = scenario.build_scenario(0)
            selected: tuple[Any, tuple[int, ...]] | None = None
            for city in state.cities:
                if int(city.force_id) < 0:
                    continue
                chain = strategic._strict_city_owned_officer_ids_080a827c(state, int(city.id))
                force = state.get_force(int(city.force_id))
                if len(chain) >= 3 and int(chain[0]) != int(force.head_officer_id):
                    selected = (city, chain)
                    break
            if selected is None:
                raise AssertionError("rebellion battle fixture requires a non-capital city with three officers")
            city, chain = selected
            marked_ids = chain[1:] if victory_fixture else chain[1:2]
            for officer_id in marked_ids:
                strategic.gba_officer_runtime_a_status_or_surface_08007a0c(state, officer_id, 0x0400)
            old_owner = int(city.force_id)
            _human_flag(state, old_owner, human)
            notify_owner_snapshots: list[int] = []
            state.gba_visible_event_notify_sink = (
                lambda _message, city=city, rows=notify_owner_snapshots: rows.append(int(city.force_id))
            )
            result = strategic.gba_rebellion_battle_dispatch_surface_080675ac(
                state,
                RecordingRng(2),
            )
            preface = result["pre_message_event_08066cec"]
            expected_preface = (1371, 1314) if human else (1372,)
            if tuple(preface["text_ids"]) != expected_preface:
                raise AssertionError(f"rebellion preface human/COM branch changed: {preface}")
            apply = result["apply_08066d8c"]
            expected_branch = "rebel_victory" if victory_fixture else "rebel_failure"
            if apply["branch"] != expected_branch:
                raise AssertionError(f"rebellion battle fixture branch changed: {apply['branch']}")
            result_event = apply["visible_result_event"]
            if victory_fixture:
                expected_result = (1374, 1314) if human else (1375, 1314)
                if result_event is None or tuple(result_event["text_ids"]) != expected_result:
                    raise AssertionError(f"rebellion victory message branch changed: {result_event}")
                expected_notify_count = 2
            elif human:
                if result_event is None or tuple(result_event["text_ids"]) != (1373, 1314):
                    raise AssertionError(f"human rebellion failure message changed: {result_event}")
                expected_notify_count = 2
            else:
                if result_event is not None:
                    raise AssertionError("COM rebellion failure unexpectedly produced a result message")
                expected_notify_count = 1
            if notify_owner_snapshots != [old_owner] * expected_notify_count:
                raise AssertionError("rebellion battle message moved after city-owner mutation")
            battle_rows.append(
                {
                    "human": human,
                    "branch": expected_branch,
                    "visible_messages": expected_notify_count,
                }
            )
    return {
        "name": "rebellion_reference_messages_and_pre_apply_timing",
        "immediate_cases": tuple(immediate_rows),
        "battle_cases": tuple(battle_rows),
    }


def _check_death_chance_boundary(modules: dict[str, Any]) -> dict[str, Any]:
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    strategic = modules["strategic"]
    state = scenario.build_scenario(0)
    officer = next(
        item
        for item in state.officers
        if 1 <= int(item.id) <= 0x124
        and int(item.force_id) >= 0
        and not strategic._force_head_officer_08009040(state, item)
    )
    runtime_a = bytes(officer.gba_runtime_a_raw_record)
    coefficient = (int.from_bytes(runtime_a[0x10:0x12], "little") & 0x0070) >> 4
    threshold = 5 * coefficient + 35
    profile = bytes(officer.gba_profile_raw_record)
    birth_lane = int(profile[0x19])
    state.current_year = birth_lane + 100 + threshold + 19
    rng100 = ScriptedRng([(100, 99)])
    exact = quarterly._officer_death_due_08065c78(state, rng100, int(officer.id))
    if exact["chance"] != 100 or exact["roll_consumed"] is not True or rng100.expected:
        raise AssertionError(f"death chance100 RNG boundary changed: {exact}")
    state.current_year += 1
    rng105 = ScriptedRng([])
    over = quarterly._officer_death_due_08065c78(state, rng105, int(officer.id))
    if over["chance"] != 105 or over["roll_consumed"] is not False or rng105.calls:
        raise AssertionError(f"death chance>100 RNG boundary changed: {over}")
    return {
        "name": "death_chance_100_rng_boundary",
        "officer_id": int(officer.id),
        "threshold": threshold,
    }


def _check_settled_ruler_death_chain_cleanup(modules: dict[str, Any]) -> dict[str, Any]:
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    strategic = modules["strategic"]
    state = scenario.build_scenario(2)
    selected: tuple[Any, int, tuple[int, ...]] | None = None
    for force in state.forces:
        if force is None or not bool(getattr(force, "is_alive", False)):
            continue
        if strategic._force_status_gate_08061604(force):
            continue
        ruler_id = int(getattr(force, "head_officer_id", -1))
        ruler = state.get_officer(ruler_id)
        if ruler is None:
            continue
        city_id = int(getattr(ruler, "city_id", -1))
        chain = strategic._strict_city_owned_officer_ids_080a827c(state, city_id)
        if len(chain) >= 2 and ruler_id in chain:
            selected = (force, city_id, chain)
            break
    if selected is None:
        raise AssertionError("settled ruler-death fixture requires an owned chain with a successor")
    force, city_id, chain_before = selected
    ruler_id = int(getattr(force, "head_officer_id"))
    _human_flag(state, int(force.id), False)
    result = quarterly._handle_officer_death_08066010(
        state,
        RecordingRng(0x66010),
        ruler_id,
        None,
        None,
    )
    cleanup = dict(result.get("cleanup") or {})
    removal = dict(cleanup.get("remove") or {})
    remove_trace = dict(removal.get("remove_trace_080093c8") or {})
    chain_after = strategic._strict_city_owned_officer_ids_080a827c(state, city_id)
    if int(removal.get("addr", 0)) != 0x08009640 or not bool(remove_trace.get("removed", False)):
        raise AssertionError(f"settled ruler death skipped 0x08009640: {cleanup}")
    if ruler_id in chain_after:
        raise AssertionError(f"dead ruler remained in owned chain: {chain_before} -> {chain_after}")
    if strategic._officer_status_low_nibble_080071e0(state, ruler_id) != 7:
        raise AssertionError("dead ruler slot was not released as category 7")
    successor_id = int(getattr(force, "head_officer_id", -1))
    if successor_id == ruler_id or successor_id not in chain_after:
        raise AssertionError(f"settled successor was not materialized in the old city: {successor_id}, {chain_after}")
    return {
        "name": "settled_ruler_death_owned_chain_cleanup",
        "force_id": int(force.id),
        "city_id": city_id,
        "ruler_id": ruler_id,
        "successor_id": successor_id,
        "chain_before": chain_before,
        "chain_after": chain_after,
    }


def _check_live_month_gate_and_cityless_forces(modules: dict[str, Any]) -> dict[str, Any]:
    scenario = modules["scenario"]
    turn_manager = modules["turn_manager"]
    state = scenario.build_scenario(0)
    manager = turn_manager.TurnManager(
        state,
        player_force_ids=[],
        successor_choice_provider=lambda _state, _force_id, ids: ids[0],
        governor_choice_provider=lambda _state, _city_id, ids: ids[0],
    )
    tracked = {
        int(force.id): (
            int(force.head_officer_id),
            int(force.ruler_id),
            int(getattr(force, "wandering_pending_city_id", -1)),
        )
        for force in state.forces
        if force is not None and not list(getattr(force, "cities", ()) or ()) and int(force.head_officer_id) >= 0
    }
    turn_manager.rng = RecordingRng(0x10293847)
    state.current_month = 2
    manager.everyturn2()
    if state.gba_last_month_settlement["quarterly_root"] is not None:
        raise AssertionError("quarterly root ran outside month%3==1")
    for force_id, expected in tracked.items():
        force = state.get_force(force_id)
        actual = (
            int(force.head_officer_id),
            int(force.ruler_id),
            int(getattr(force, "wandering_pending_city_id", -1)),
        )
        if actual != expected:
            raise AssertionError(f"cityless force {force_id} was destructively collapsed: {expected} -> {actual}")
    state.current_month = 1
    manager.everyturn2()
    root = state.gba_last_month_settlement["quarterly_root"]
    if root is None or tuple(root["call_order"]) != EXPECTED_CALL_ORDER:
        raise AssertionError("live TurnManager did not execute the full quarterly root")
    return {
        "name": "live_month_gate_and_cityless_force_preservation",
        "tracked_cityless_forces": len(tracked),
        "quarterly_rng_calls": len(turn_manager.rng.calls),
    }


def run_regression() -> QuarterlyEventRegressionReport:
    modules = _load_runtime()
    checks: list[dict[str, Any]] = []
    failures: list[str] = []
    for check in (
        _check_root_all_scenarios,
        _check_harvest_rng_order,
        _check_typhoon_rejection_sampling,
        _check_resource_chain,
        _check_rebellion_messages_and_timing,
        _check_death_chance_boundary,
        _check_settled_ruler_death_chain_cleanup,
        _check_live_month_gate_and_cityless_forces,
    ):
        try:
            checks.append(check(modules))
        except Exception as exc:
            failures.append(f"{check.__name__}: {type(exc).__name__}: {exc}")
    return QuarterlyEventRegressionReport(
        ok=not failures,
        check_count=len(checks),
        checks=tuple(checks),
        failures=tuple(failures),
    )


def main() -> int:
    report = run_regression()
    print(json.dumps(report.as_dict(), ensure_ascii=False, sort_keys=True))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
