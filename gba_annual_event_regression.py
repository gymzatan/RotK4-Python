"""Source-only regression for the GBA January root ``0x0806AA30``."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any


ANNUAL_CALL_ORDER = (
    0x08069AF4,
    0x08069E2C,
    0x08069E94,
    0x0806A790,
    0x0806A920,
    0x0806A9D4,
)
EXPECTED_INITIAL_ROOTS = (
    (69, 26, 105, 0, (), (), 26, 0),
    (68, 25, 139, 0, (), (), 25, 0),
    (79, 34, 159, 2, (223, 224), ("no_link_free", "missing_related_free"), 34, 2),
    (81, 35, 184, 3, (236, 237, 238), ("status_0080", "related", "related"), 35, 3),
    (84, 40, 195, 1, (209,), ("no_link_free",), 40, 1),
    (84, 40, 170, 1, (182,), ("missing_related_free",), 40, 1),
)
EXPECTED_THIRTY_YEAR_INDEXES = (164, 137, 128, 106, 90, 57)
EXPECTED_THIRTY_YEAR_RNG_CALLS = (3460, 3744, 4275, 4556, 4749, 4332)


@dataclass(frozen=True)
class AnnualRegressionReport:
    ok: bool
    check_count: int
    checks: tuple[dict[str, Any], ...]
    failures: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class RecordingRng:
    def __init__(self, seed: int) -> None:
        self.seed = int(seed) & 0xFFFFFFFF
        self.calls: list[tuple[int, int]] = []

    def rand(self, modulus: int) -> int:
        n = int(modulus) & 0xFFFF
        if n == 0:
            value = 0
        else:
            self.seed = (1103515245 * self.seed + 12345) & 0xFFFFFFFF
            value = ((self.seed >> 16) & 0x7FFF) % n
        self.calls.append((n, value))
        return value

    def prob(self, percent: int) -> bool:
        return self.rand(100) < max(0, min(100, int(percent)))

    def get_seed32(self) -> int:
        return self.seed

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


class ZeroRng:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def rand(self, modulus: int) -> int:
        self.calls.append(int(modulus) & 0xFFFF)
        return 0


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
        "annual": importlib.import_module(f"{package}.data.annual_events"),
        "commands": importlib.import_module(f"{package}.data.commands"),
        "monthly": importlib.import_module(f"{package}.data.monthly_special_events"),
        "quarterly": importlib.import_module(f"{package}.data.quarterly_events"),
        "rom_rng": importlib.import_module(f"{package}.data.rom_rng"),
        "scenario": importlib.import_module(f"{package}.data.scenario_data"),
        "strategic": importlib.import_module(f"{package}.data.strategic_ai"),
        "turn_manager": importlib.import_module(f"{package}.game.turn_manager"),
    }


def _message_checks(events: list[dict[str, Any]]) -> None:
    for event in events:
        message = str(event.get("message", ""))
        if not message.strip():
            raise AssertionError(f"visible event has no message: {event}")
        if "0x080" in message or "referenced_text:" in message:
            raise AssertionError(f"internal implementation text leaked: {message!r}")


def _check_scenario_templates(modules: dict[str, Any]) -> dict[str, Any]:
    scenario = modules["scenario"]
    rows: list[dict[str, Any]] = []
    for sid in range(6):
        state = scenario.build_scenario(sid)
        count = int.from_bytes(bytes(state.gba_scenario_header_raw)[0x06:0x08], "little")
        runtime_a = bytes(state.gba_officer_runtime_a_table_raw)
        runtime_b = bytes(state.gba_officer_runtime_b_table_raw)
        if len(state.officers) != 400:
            raise AssertionError(f"scenario {sid} did not materialize all 400 runtime slots")
        blank = scenario.GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10
        template_b = scenario.GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84
        for officer_id in range(count + 1, 401):
            start_a = (officer_id - 1) * 0x14
            if runtime_a[start_a:start_a + 0x14] != blank:
                raise AssertionError(f"scenario {sid} slot {officer_id} blank template mismatch")
        if runtime_b[:0x1C] != template_b or runtime_b[(count - 1) * 0x1C:count * 0x1C] != template_b:
            raise AssertionError(f"scenario {sid} initialized runtime-B template mismatch")
        if any(runtime_b[count * 0x1C:]):
            raise AssertionError(f"scenario {sid} runtime-B tail should remain zero")
        rows.append({"scenario_id": sid, "initial_count": count, "blank_slots": 400 - count})
    return {"name": "scenario_runtime_templates", "cases": len(rows), "rows": tuple(rows)}


def _check_initial_roots(modules: dict[str, Any]) -> dict[str, Any]:
    annual = modules["annual"]
    scenario = modules["scenario"]
    rows: list[dict[str, Any]] = []
    for sid, expected in enumerate(EXPECTED_INITIAL_ROOTS):
        state = scenario.build_scenario(sid)
        state.current_month = 1
        rng = RecordingRng(0x12345678 + sid)
        result = annual.gba_annual_root_0806aa30(state, rng)
        if tuple(result["call_order"]) != ANNUAL_CALL_ORDER:
            raise AssertionError(f"scenario {sid} annual call order changed")
        payroll, population, service, appearance, loyalty, people = result["calls"]
        actual = (
            len(rng.calls),
            len(payroll["cities"]),
            len(service["officers"]),
            len(appearance["scheduled_rows"]),
            tuple(row["slot"] for row in appearance["scheduled_rows"]),
            tuple(row["placement"]["branch"] for row in appearance["scheduled_rows"]),
            len(people["cities"]),
            int(appearance["appearance_index_after"]),
        )
        if actual != expected:
            raise AssertionError(f"scenario {sid} initial annual root changed: {actual!r}")
        if len(population["cities"]) != 43 or loyalty["officers"]:
            raise AssertionError(f"scenario {sid} population/first loyalty pass mismatch")
        for row in appearance["scheduled_rows"]:
            officer = state.get_officer(int(row["slot"]))
            if officer is None or not bool(getattr(officer, "is_alive", False)):
                raise AssertionError(f"scenario {sid} scheduled slot was not activated")
        events = list(getattr(state, "gba_last_visible_events", ()) or ())
        _message_checks(events)
        rows.append({"scenario_id": sid, "rng_calls": len(rng.calls), "scheduled": len(appearance["scheduled_rows"])})
    return {"name": "six_initial_january_roots", "cases": len(rows), "rows": tuple(rows)}


def _check_service_and_loyalty(modules: dict[str, Any]) -> dict[str, Any]:
    annual = modules["annual"]
    state = modules["scenario"].build_scenario(0)
    first = annual.gba_annual_service_counter_08069e94(state)
    second = annual.gba_annual_service_counter_08069e94(state)
    rng = ZeroRng()
    loyalty = annual.gba_annual_loyalty_0806a920(state, rng)
    if not first["officers"] or len(first["officers"]) != len(second["officers"]):
        raise AssertionError("annual service-counter eligible set changed")
    if len(loyalty["officers"]) != len(second["officers"]):
        raise AssertionError("third service year did not reach every eligible loyalty row")
    if rng.calls != [2] * len(loyalty["officers"]):
        raise AssertionError("annual loyalty RNG modulus/order changed")
    return {"name": "service_counter_then_loyalty", "officers": len(loyalty["officers"]), "rng_calls": len(rng.calls)}


def _check_payroll_shortage_and_logs(modules: dict[str, Any]) -> dict[str, Any]:
    annual = modules["annual"]
    commands = modules["commands"]
    quarterly = modules["quarterly"]
    strategic = modules["strategic"]
    state = modules["scenario"].build_scenario(0)
    state.current_month = 1
    city = state.get_city(4)
    if city is None:
        raise AssertionError("scenario 0 city 4 is missing")
    owner = int(city.force_id)
    global_raw = bytearray(state.gba_global_02013500_raw)
    global_raw[0x1D + owner] = 1
    state.gba_global_02013500_raw = bytes(global_raw)
    quarterly._set_u16(state, city, 0x12, 0)
    names = (
        "gba_city_invalid_test_080aa7c8",
        "gba_city_blocked_test_080aa790",
        "gba_city_report_metric_a_080ab3d4",
        "gba_city_report_metric_c_080ab640",
    )
    original = {name: getattr(commands, name) for name in names}
    commands.gba_city_invalid_test_080aa7c8 = lambda row: int(row.id) != 4
    commands.gba_city_blocked_test_080aa790 = lambda _row: False
    commands.gba_city_report_metric_a_080ab3d4 = lambda _state, _city_id: 0
    commands.gba_city_report_metric_c_080ab640 = lambda _state, _city_id: 50000
    rng = ZeroRng()
    try:
        result = annual.gba_annual_payroll_08069af4(state, rng)
    finally:
        for name, value in original.items():
            setattr(commands, name, value)
    if len(result["cities"]) != 1 or result["cities"][0]["branch"] != "shortage":
        raise AssertionError("payroll shortage fixture did not enter the shortage branch")
    row = result["cities"][0]
    deserted = tuple(item["officer_id"] for item in row["officers"] if item["desert"])
    if int(row["deficit"]) != 50000 or len(deserted) != 14 or rng.calls != [100] * 14:
        raise AssertionError("payroll loyalty/desertion branch changed")
    chain = tuple(strategic._strict_city_owned_officer_ids_080a827c(state, 4))
    if tuple(city.stationed_officers) != chain or len(chain) != 1:
        raise AssertionError("payroll desertion did not synchronize the owned-officer chain")
    events = list(getattr(state, "gba_last_visible_events", ()) or ())
    _message_checks(events)
    kinds = tuple(str(event["event_kind"]) for event in events)
    if kinds.count("annual_payroll_shortage") != 1 or kinds.count("annual_officer_desertion") != 14:
        raise AssertionError(f"payroll visible-event sequence changed: {kinds}")
    return {"name": "payroll_shortage_desertion_and_logs", "deserted": len(deserted), "visible_events": len(events)}


def _check_appearance_stops(modules: dict[str, Any]) -> dict[str, Any]:
    annual = modules["annual"]
    scenario = modules["scenario"]
    complete = scenario.build_scenario(2)
    complete.current_month = 1
    annual._set_appearance_index(complete, annual.csv_game_data.ANNUAL_APPEARANCE_COUNTS[2])
    complete_result = annual.gba_annual_appearance_0806a790(complete, ZeroRng())
    if complete_result["stop_branch"] != "table_complete":
        raise AssertionError("appearance table-complete branch changed")

    no_slot = scenario.build_scenario(2)
    no_slot.current_month = 1
    runtime_a = bytearray(no_slot.gba_officer_runtime_a_table_raw)
    for officer_id in range(223, 401):
        offset = (officer_id - 1) * 0x14 + 0x10
        runtime_a[offset] = (runtime_a[offset] & 0xF0) | 6
    no_slot.gba_officer_runtime_a_table_raw = bytes(runtime_a)
    no_slot_result = annual.gba_annual_appearance_0806a790(no_slot, ZeroRng())
    if no_slot_result["stop_branch"] != "no_dead_slot" or no_slot_result["appearance_index_after"] != 0:
        raise AssertionError("appearance no-dead-slot branch changed")
    return {"name": "appearance_terminal_branches", "branches": ("table_complete", "no_dead_slot")}


def _assert_raw_mirrors(state: Any) -> None:
    runtime_a = bytes(state.gba_officer_runtime_a_table_raw)
    runtime_b = bytes(state.gba_officer_runtime_b_table_raw)
    city_table = bytes(state.gba_city_runtime_table_raw)
    for officer in state.officers:
        start_a = (int(officer.id) - 1) * 0x14
        start_b = (int(officer.id) - 1) * 0x1C
        if bytes(officer.gba_runtime_a_raw_record) != runtime_a[start_a:start_a + 0x14]:
            raise AssertionError(f"runtime-A object/table mismatch at officer {officer.id}")
        if bytes(officer.gba_runtime_b_raw_record) != runtime_b[start_b:start_b + 0x1C]:
            raise AssertionError(f"runtime-B object/table mismatch at officer {officer.id}")
    for city in state.cities:
        start = int(city.id) * 0x5C
        if bytes(city.gba_runtime_raw_record) != city_table[start:start + 0x5C]:
            raise AssertionError(f"city object/table mismatch at city {city.id}")


def _check_thirty_year_lifecycle(modules: dict[str, Any]) -> dict[str, Any]:
    annual = modules["annual"]
    scenario = modules["scenario"]
    rows: list[dict[str, Any]] = []
    for sid in range(6):
        state = scenario.build_scenario(sid)
        state.current_month = 1
        rng = RecordingRng(0xA1100000 + sid)
        previous_index = 0
        for delta_year in range(30):
            state.current_year = int(scenario.SCENARIO_YEARS[sid]) + delta_year
            result = annual.gba_annual_root_0806aa30(state, rng)
            appearance = result["calls"][3]
            current_index = int(appearance["appearance_index_after"])
            if current_index < previous_index:
                raise AssertionError(f"scenario {sid} appearance index moved backward")
            previous_index = current_index
            _assert_raw_mirrors(state)
        if previous_index != EXPECTED_THIRTY_YEAR_INDEXES[sid] or len(rng.calls) != EXPECTED_THIRTY_YEAR_RNG_CALLS[sid]:
            raise AssertionError(
                f"scenario {sid} thirty-year lifecycle changed: index={previous_index}, rng={len(rng.calls)}"
            )
        rows.append({"scenario_id": sid, "years": 30, "appearance_index": previous_index, "rng_calls": len(rng.calls)})
    return {"name": "six_scenario_thirty_year_lifecycle", "cases": 180, "rows": tuple(rows)}


def _check_live_turn_order(modules: dict[str, Any]) -> dict[str, Any]:
    annual = modules["annual"]
    monthly = modules["monthly"]
    quarterly = modules["quarterly"]
    scenario = modules["scenario"]
    turn_manager = modules["turn_manager"]
    rom_rng = modules["rom_rng"]
    seed = 0x6AA30001

    direct = scenario.build_scenario(0)
    direct.current_year += 1
    direct.current_month = 1
    turn_manager.TurnManager(direct, player_force_ids=[])
    direct_rng = RecordingRng(seed)
    quarterly.gba_quarterly_event_root_08069a9c(
        direct,
        direct_rng,
        successor_choice=lambda _state, _force_id, candidates: candidates[0],
        governor_choice=lambda _state, _city_id, candidates: candidates[0],
    )
    annual.gba_annual_root_0806aa30(direct, direct_rng)
    monthly.gba_monthly_special_event_root_0807efdc(direct, direct_rng)

    live = scenario.build_scenario(0)
    live.current_year += 1
    live.current_month = 1
    shown: list[str] = []
    manager = turn_manager.TurnManager(
        live,
        player_force_ids=[],
        notify_fn=shown.append,
        successor_choice_provider=lambda _state, _force_id, candidates: candidates[0],
        governor_choice_provider=lambda _state, _city_id, candidates: candidates[0],
    )
    rom_rng.rng.set_seed32(seed)
    manager.everyturn()
    manager.everyturn2()
    settlement = live.gba_last_month_settlement
    boundaries = live.gba_last_native_month_tail_boundaries
    if (
        settlement["quarterly_root"]["addr"] != 0x08069A9C
        or settlement["annual_root"]["addr"] != 0x0806AA30
        or settlement["monthly_special_root"]["addr"] != 0x0807EFDC
    ):
        raise AssertionError("live month root did not execute quarterly, annual, then monthly fixed tail")
    if rom_rng.rng.get_seed32() != direct_rng.get_seed32():
        raise AssertionError("live quarterly/annual RNG order differs from direct ROM order")
    if bytes(live.gba_officer_runtime_a_table_raw) != bytes(direct.gba_officer_runtime_a_table_raw):
        raise AssertionError("live quarterly/annual runtime-A result differs from direct order")
    if bytes(live.gba_city_runtime_table_raw) != bytes(direct.gba_city_runtime_table_raw):
        raise AssertionError("live quarterly/annual city result differs from direct order")
    if boundaries["annual_native_call_pending"] or boundaries["always_tail_native_call_pending"]:
        raise AssertionError("month-tail pending-boundary flags changed")
    _message_checks(list(getattr(live, "gba_last_visible_events", ()) or ()))
    return {"name": "live_quarterly_annual_monthly_order", "rng_calls": len(direct_rng.calls), "visible_messages": len(shown)}


def run_regression() -> AnnualRegressionReport:
    modules = _load_runtime()
    checks: list[dict[str, Any]] = []
    failures: list[str] = []
    for check in (
        _check_scenario_templates,
        _check_initial_roots,
        _check_service_and_loyalty,
        _check_payroll_shortage_and_logs,
        _check_appearance_stops,
        _check_thirty_year_lifecycle,
        _check_live_turn_order,
    ):
        try:
            checks.append(check(modules))
        except Exception as exc:
            failures.append(f"{check.__name__}: {type(exc).__name__}: {exc}")
    return AnnualRegressionReport(not failures, len(checks), tuple(checks), tuple(failures))


def main() -> int:
    report = run_regression()
    print(json.dumps(report.as_dict(), ensure_ascii=False, sort_keys=True))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
