"""Source-only focused regression for the GBA monthly fixed tail ``0x0807EFDC``."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable


@dataclass(frozen=True)
class MonthlySpecialRegressionReport:
    ok: bool
    check_count: int
    checks: tuple[dict[str, Any], ...]
    failures: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class ScriptedRng:
    def __init__(self, values: list[int] | tuple[int, ...] = (), *, default: int = 0) -> None:
        self.values = list(int(value) for value in values)
        self.default = int(default)
        self.calls: list[tuple[int, int]] = []

    def rand(self, modulus: int) -> int:
        n = int(modulus) & 0xFFFF
        raw = self.values.pop(0) if self.values else self.default
        value = 0 if n == 0 else raw % n
        self.calls.append((n, value))
        return value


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
        "scenario": importlib.import_module(f"{package}.data.scenario_data"),
        "strategic": importlib.import_module(f"{package}.data.strategic_ai"),
    }


def _profile(modules: dict[str, Any], state: Any, profile_key: int) -> int:
    officer_id = int(modules["annual"]._find_profile_key_0800a500(state, int(profile_key))) & 0xFFFF
    if officer_id == 0xFFFF:
        raise AssertionError(f"fixture lacks profile key {int(profile_key):#06x}")
    return officer_id


def _set_human_forces(state: Any, force_ids: tuple[int, ...] | list[int]) -> None:
    raw = bytearray(state.gba_global_02013500_raw)
    for force_id in range(25):
        raw[0x1D + force_id] = 0
    for force_id in force_ids:
        raw[0x1D + (int(force_id) & 0xFF)] = 1
    state.gba_global_02013500_raw = bytes(raw)


def _set_date(state: Any, year: int, month: int) -> None:
    state.current_year = int(year)
    state.current_month = int(month)


def _choice_provider(values: dict[str, bool]) -> Callable[[Any, str, str, dict[str, Any]], bool]:
    def choose(_state: Any, _event_kind: str, prompt_key: str, _context: dict[str, Any]) -> bool:
        if prompt_key not in values:
            raise AssertionError(f"unexpected player prompt: {prompt_key}")
        return bool(values[prompt_key])

    return choose


def _message_checks(state: Any) -> None:
    for event in list(getattr(state, "gba_last_visible_events", ()) or ()):
        message = str(event.get("message", ""))
        if not message.strip():
            raise AssertionError(f"visible event has no message: {event}")
        if "0x080" in message or "referenced_text:" in message:
            raise AssertionError(f"internal implementation text leaked: {message!r}")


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


def _prepare_xu_shu_december(
    modules: dict[str, Any],
    *,
    both_human: bool = False,
) -> tuple[Any, int, int, int]:
    state = modules["scenario"].build_scenario(2)
    strategic = modules["strategic"]
    liu_id = _profile(modules, state, 35)
    cao_id = _profile(modules, state, 59)
    xu_shu_id = _profile(modules, state, 38)
    liu_force = int(strategic._officer_owner_force_08006f48(state, liu_id)) & 0xFF
    strategic.gba_strategic_com_resource_balance_recruit_relocate_wrapper_surface_0800a2ac(
        state, xu_shu_id, 22, 1
    )
    strategic._set_officer_type_low_nibble_08007210(state, xu_shu_id, 2)
    modules["annual"]._sync_force_officer_membership(state, xu_shu_id)
    cao_force = int(strategic._officer_owner_force_08006f48(state, cao_id)) & 0xFF
    if both_human:
        cao_cast_id = _profile(modules, state, 105)
        if int(strategic._officer_city_lane_08006dc8(state.get_officer(cao_cast_id))) != 18:
            strategic._officer_relocate_owned_surface_08009d94(state, cao_cast_id, 18)
    _set_human_forces(state, (liu_force, cao_force) if both_human else (liu_force,))
    _set_date(state, 207, 12)
    return state, cao_id, liu_id, xu_shu_id


def _prepare_three_visits(modules: dict[str, Any], *, human: bool) -> tuple[Any, int, int]:
    state = modules["scenario"].build_scenario(2)
    annual = modules["annual"]
    for year in range(202, 209):
        _set_date(state, year, 1)
        annual.gba_annual_root_0806aa30(state, ScriptedRng())
    liu_id = _profile(modules, state, 35)
    zhuge_id = _profile(modules, state, 44)
    liu_force = int(modules["strategic"]._officer_owner_force_08006f48(state, liu_id)) & 0xFF
    _set_human_forces(state, (liu_force,) if human else ())
    monthly = modules["monthly"]
    monthly._write_special_flag(state, monthly.GBA_THREE_VISITS_PROGRESS_MASK, True)
    _set_date(state, 208, 1)
    return state, liu_force, zhuge_id


def _prepare_diao_chan(modules: dict[str, Any], *, people_loyalty: int) -> tuple[Any, int, int]:
    state = modules["scenario"].build_scenario(0)
    monthly = modules["monthly"]
    strategic = modules["strategic"]
    dong_id = _profile(modules, state, 67)
    dong_force = int(strategic._officer_owner_force_08006f48(state, dong_id)) & 0xFF
    officer_ids = {dong_id}
    officer_ids.update(_profile(modules, state, key) for key in monthly.GBA_DIAO_CHAN_CAST_PROFILE_KEYS_081F7B2E)
    for officer_id in sorted(officer_ids):
        if int(strategic._officer_city_lane_08006dc8(state.get_officer(officer_id))) != 12:
            strategic._officer_relocate_owned_surface_08009d94(state, officer_id, 12)
    city12 = state.get_city(12)
    modules["quarterly"]._set_u8(state, city12, 0x1E, int(people_loyalty))
    _set_human_forces(state, (dong_force,))
    return state, dong_force, dong_id


def _prepare_emperor(modules: dict[str, Any], *, with_seal: bool) -> tuple[Any, int, int]:
    state = modules["scenario"].build_scenario(0)
    strategic = modules["strategic"]
    commands = modules["commands"]
    head_id = _profile(modules, state, 67)
    force_id = int(strategic._officer_owner_force_08006f48(state, head_id)) & 0xFF
    for city in state.cities:
        strategic.gba_city_owner_byte_setter_surface_080a8990(state, int(city.id), force_id)
    city10 = state.get_city(10)
    city10_raw = bytes(city10.gba_runtime_raw_record)
    if int.from_bytes(city10_raw[0x0E:0x10], "little") == 0xFFFF:
        strategic._city_runtime_halfword_set_surface_080a8408_080a8458(
            state, 10, head_id, offset=0x0E, addr=0x080A83E4, call_site=0x0807DDE4
        )
    modules["monthly"]._set_runtime_a_flags_or(state, head_id, 0x00800000, 0x080074AC)
    _set_human_forces(state, (force_id,))
    _set_date(state, 200, 1)
    current = state.get_force(force_id)
    for other_id in range(21):
        other = state.get_force(other_id)
        if other is not None and other is not current:
            commands._clear_gba_alliance_terms(current, other)
    if with_seal:
        officer, pointer_id, raw = strategic._officer_runtime_a_raw_buffer_for_write_080067c4(state, head_id)
        mask = int(commands.gba_item_slot_mask_0805f804(23)) & 0xFFFFFFFF
        flags = int.from_bytes(raw[0x04:0x08], "little") | mask
        raw[0x04:0x08] = flags.to_bytes(4, "little")
        strategic._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
        commands._set_gba_item_owner(state, 23, head_id)
        officer.item_id = 23
    return state, force_id, head_id


def _prepare_anti_dong(modules: dict[str, Any]) -> tuple[Any, int]:
    state = modules["scenario"].build_scenario(0)
    strategic = modules["strategic"]
    cao_id = _profile(modules, state, 59)
    cao_force = int(strategic._officer_owner_force_08006f48(state, cao_id)) & 0xFF
    strategic.gba_city_owner_byte_setter_surface_080a8990(state, 18, cao_force)
    _set_human_forces(state, (cao_force,))
    _set_date(state, 190, 2)
    return state, cao_force


def _check_fixed_root_no_event(modules: dict[str, Any]) -> dict[str, Any]:
    state = modules["scenario"].build_scenario(0)
    _set_human_forces(state, ())
    _set_date(state, 189, 12)
    rng = ScriptedRng()
    result = modules["monthly"].gba_monthly_special_event_root_0807efdc(state, rng)
    if tuple(result["call_order"]) != modules["monthly"].GBA_MONTHLY_SPECIAL_CALL_ORDER:
        raise AssertionError("0x0807EFDC call order changed")
    if rng.calls or result["native_call_pending"] or not result["control_flow_executable"]:
        raise AssertionError("no-event fixed tail consumed RNG or remained pending")
    if any(bool(call.get("triggered", False)) for call in result["calls"]):
        raise AssertionError("no-event date unexpectedly triggered an event")
    return {"name": "fixed_root_no_event", "rng_calls": 0, "call_order": result["call_order"]}


def _check_xu_shu_transfer(modules: dict[str, Any]) -> dict[str, Any]:
    monthly = modules["monthly"]
    strategic = modules["strategic"]
    accepted, cao_id, _liu_id, xu_shu_id = _prepare_xu_shu_december(modules)
    loyalty_before = int(strategic._officer_runtime_a_loyalty_08006fc8_state(accepted, xu_shu_id)) & 0xFF
    result = monthly.gba_xu_shu_three_visits_root_0807dc68(
        accepted,
        choice=_choice_provider({"liu_release_0807b74c": True}),
    )
    call = result["call"]
    if not call["accepted"] or call["apply"]["officer_id"] != xu_shu_id:
        raise AssertionError("Xu Shu accepted transfer did not apply")
    cao_force = int(strategic._officer_owner_force_08006f48(accepted, cao_id)) & 0xFF
    if (
        int(strategic._officer_owner_force_08006f48(accepted, xu_shu_id)) != cao_force
        or int(strategic._officer_city_lane_08006dc8(accepted.get_officer(xu_shu_id))) != 18
        or int(strategic._officer_status_low_nibble_080071e0(accepted, xu_shu_id)) != 4
        or int(strategic._officer_runtime_a_loyalty_08006fc8_state(accepted, xu_shu_id)) != max(0, loyalty_before - 50)
        or not (monthly._special_flags(accepted) & monthly.GBA_THREE_VISITS_PROGRESS_MASK)
    ):
        raise AssertionError("Xu Shu accepted transfer runtime writeback changed")
    _assert_raw_mirrors(accepted)
    _message_checks(accepted)

    declined, _cao_id, _liu_id, declined_xu = _prepare_xu_shu_december(modules)
    owner_before = int(strategic._officer_owner_force_08006f48(declined, declined_xu))
    declined_result = monthly.gba_xu_shu_three_visits_root_0807dc68(
        declined,
        choice=_choice_provider({"liu_release_0807b74c": False}),
    )["call"]
    if declined_result["accepted"] or declined_result["apply"] is not None:
        raise AssertionError("Xu Shu decline branch unexpectedly applied")
    if int(strategic._officer_owner_force_08006f48(declined, declined_xu)) != owner_before:
        raise AssertionError("Xu Shu decline branch changed owner")
    if monthly._special_flags(declined) & monthly.GBA_THREE_VISITS_PROGRESS_MASK:
        raise AssertionError("Xu Shu decline branch left progress bit set")

    cao_decline, _cao_id, _liu_id, _xu_id = _prepare_xu_shu_december(modules, both_human=True)
    cao_call = monthly.gba_xu_shu_three_visits_root_0807dc68(
        cao_decline,
        choice=_choice_provider({"cao_plan_0807b0e4": False}),
    )["call"]
    if cao_call["accepted"] or tuple(row["prompt_key"] for row in cao_call["choices"]) != ("cao_plan_0807b0e4",):
        raise AssertionError("Xu Shu Cao-plan decline branch changed")

    liu_decline, _cao_id, _liu_id, _xu_id = _prepare_xu_shu_december(modules, both_human=True)
    liu_call = monthly.gba_xu_shu_three_visits_root_0807dc68(
        liu_decline,
        choice=_choice_provider({"cao_plan_0807b0e4": True, "liu_release_0807b74c": False}),
    )["call"]
    if liu_call["accepted"] or tuple(row["value"] for row in liu_call["choices"]) != (True, False):
        raise AssertionError("Xu Shu two-player choice order changed")
    return {"name": "xu_shu_transfer_accept_decline", "accepted_officer_id": xu_shu_id, "choice_paths": 4}


def _check_three_visits(modules: dict[str, Any]) -> dict[str, Any]:
    monthly = modules["monthly"]
    strategic = modules["strategic"]

    com_state, liu_force, zhuge_id = _prepare_three_visits(modules, human=False)
    com_result = monthly.gba_xu_shu_three_visits_root_0807dc68(com_state)
    if com_result["call"]["branch"] != "com_auto_recruit_0807c380":
        raise AssertionError("COM Three Visits did not auto-recruit at the first matching month")
    if (
        int(strategic._officer_owner_force_08006f48(com_state, zhuge_id)) != liu_force
        or int(strategic._officer_city_lane_08006dc8(com_state.get_officer(zhuge_id))) != 22
        or int(strategic._officer_status_low_nibble_080071e0(com_state, zhuge_id)) != 2
        or monthly._special_flags(com_state) & monthly.GBA_THREE_VISITS_PROGRESS_MASK
    ):
        raise AssertionError("COM Three Visits writeback changed")
    _assert_raw_mirrors(com_state)

    jan_state, _liu_force, _zhuge_id = _prepare_three_visits(modules, human=True)
    jan = monthly.gba_xu_shu_three_visits_root_0807dc68(
        jan_state,
        choice=_choice_provider({"first_visit_0807b984": False, "first_visit_retry_0807bb48": True}),
    )["call"]
    if tuple(row["value"] for row in jan["choices"]) != (False, True):
        raise AssertionError("January Three Visits retry choice order changed")
    _set_date(jan_state, 208, 2)
    feb = monthly.gba_xu_shu_three_visits_root_0807dc68(
        jan_state,
        choice=_choice_provider({"second_visit_0807bd48": False}),
    )["call"]
    if feb["accepted"] or monthly._special_flags(jan_state) & monthly.GBA_THREE_VISITS_PROGRESS_MASK:
        raise AssertionError("February Three Visits decline did not clear progress")

    mar_state, mar_force, mar_zhuge = _prepare_three_visits(modules, human=True)
    _set_date(mar_state, 208, 3)
    mar = monthly.gba_xu_shu_three_visits_root_0807dc68(
        mar_state,
        choice=_choice_provider({"third_visit_0807bfa4": True}),
    )["call"]
    if not mar["accepted"] or mar["apply"] is None:
        raise AssertionError("March Three Visits acceptance did not recruit")
    if (
        int(strategic._officer_owner_force_08006f48(mar_state, mar_zhuge)) != mar_force
        or monthly._special_flags(mar_state) & monthly.GBA_THREE_VISITS_PROGRESS_MASK
    ):
        raise AssertionError("March Three Visits apply/root-clear order changed")
    _assert_raw_mirrors(mar_state)
    _message_checks(mar_state)

    mar_decline, _force_id, _zhuge_id = _prepare_three_visits(modules, human=True)
    _set_date(mar_decline, 208, 3)
    declined = monthly.gba_xu_shu_three_visits_root_0807dc68(
        mar_decline,
        choice=_choice_provider({"third_visit_0807bfa4": False}),
    )["call"]
    if declined["accepted"] or declined["apply"] is not None:
        raise AssertionError("March Three Visits decline unexpectedly recruited")
    if monthly._special_flags(mar_decline) & monthly.GBA_THREE_VISITS_PROGRESS_MASK:
        raise AssertionError("March Three Visits root did not clear progress after decline")
    return {"name": "three_visits_com_and_human", "zhuge_officer_id": zhuge_id, "stages": 5}


def _check_diao_chan(modules: dict[str, Any]) -> dict[str, Any]:
    monthly = modules["monthly"]
    strategic = modules["strategic"]
    blocked, _blocked_force, _blocked_dong = _prepare_diao_chan(modules, people_loyalty=11)
    _set_date(blocked, 192, 1)
    blocked_call = monthly.gba_diao_chan_root_0807dcf8(blocked, ScriptedRng())["call"]
    if blocked_call["triggered"] or monthly._special_flags(blocked) & monthly.GBA_DIAO_CHAN_PROGRESS_MASK:
        raise AssertionError("Diao Chan January people-loyalty failure branch changed")

    state, _dong_force, dong_id = _prepare_diao_chan(modules, people_loyalty=10)
    _set_date(state, 192, 1)
    jan = monthly.gba_diao_chan_root_0807dcf8(state, ScriptedRng())["call"]
    if not jan["triggered"] or not (monthly._special_flags(state) & monthly.GBA_DIAO_CHAN_PROGRESS_MASK):
        raise AssertionError("Diao Chan January gate did not set progress")
    modules["quarterly"]._set_u8(state, state.get_city(12), 0x1E, 100)
    _set_date(state, 192, 3)
    march = monthly.gba_diao_chan_root_0807dcf8(
        state,
        ScriptedRng(),
        choice=_choice_provider({"march_choice_0807cd44": True}),
    )["call"]
    if not march["triggered"] or not march["choice"]["value"]:
        raise AssertionError("Diao Chan March branch incorrectly reused the January loyalty gate")
    _set_date(state, 192, 4)
    april_rng = ScriptedRng()
    april = monthly.gba_diao_chan_root_0807dcf8(
        state,
        april_rng,
        successor_choice=lambda _state, _force_id, candidates: candidates[0],
    )["call"]
    if not april["triggered"] or tuple(april["apply"]["death_officer_ids"])[-1] != dong_id:
        raise AssertionError("Diao Chan April death/escape apply did not run")
    if monthly._special_flags(state) & (monthly.GBA_DIAO_CHAN_PROGRESS_MASK | monthly.GBA_DIAO_CHAN_DEATH_APPLY_MASK):
        raise AssertionError("Diao Chan April apply left temporary/progress bits set")
    if april_rng.calls:
        raise AssertionError(f"Diao Chan April death/escape apply unexpectedly consumed RNG: {april_rng.calls}")
    for row in april["apply"]["escapes_08009e44"]:
        officer_id = int(row["officer_id"])
        if int(strategic._officer_city_lane_08006dc8(state.get_officer(officer_id))) != 15:
            raise AssertionError("Diao Chan escape target changed")
    _assert_raw_mirrors(state)
    _message_checks(state)

    timeout, _force_id, _dong_id = _prepare_diao_chan(modules, people_loyalty=10)
    monthly._write_special_flag(timeout, monthly.GBA_DIAO_CHAN_PROGRESS_MASK, True)
    timeout_ids = tuple(_profile(modules, timeout, key) for key in (2, 170))
    _set_date(timeout, 192, 5)
    may = monthly.gba_diao_chan_root_0807dcf8(timeout, ScriptedRng())["call"]
    if len(may["marked_08007a0c"]) != 2:
        raise AssertionError("Diao Chan May timeout did not mark both profiles")
    if any(not (monthly._runtime_a_word10(timeout, officer_id) & 0x0400) for officer_id in timeout_ids):
        raise AssertionError("Diao Chan May timeout status write changed")
    if monthly._special_flags(timeout) & monthly.GBA_DIAO_CHAN_PROGRESS_MASK:
        raise AssertionError("Diao Chan May timeout did not clear progress")
    return {"name": "diao_chan_jan_march_april_may", "escaped": 5, "timeout_marked": 2, "rng_calls": 0}


def _check_luoyang_emperor(modules: dict[str, Any]) -> dict[str, Any]:
    monthly = modules["monthly"]
    strategic = modules["strategic"]
    commands = modules["commands"]

    accepted, force_id, head_id = _prepare_emperor(modules, with_seal=False)
    valid_others = [
        other_id
        for other_id in range(21)
        if other_id != force_id and not strategic._force_missing_valid_word_08061d6c(accepted, other_id)
    ]
    if len(valid_others) < 2:
        raise AssertionError("Luoyang fixture lacks two other valid forces")
    chance_force_id, flag6_force_id = valid_others[:2]
    chance_force = accepted.get_force(chance_force_id)
    flag6_force = accepted.get_force(flag6_force_id)
    chance_raw = strategic._force_runtime_raw_buffer(chance_force)
    chance_word = int.from_bytes(chance_raw[0x04:0x06], "little") & 0xFFBF
    chance_raw[0x04:0x06] = chance_word.to_bytes(2, "little")
    strategic._store_force_runtime_raw(chance_force, chance_raw)
    flag6_raw = strategic._force_runtime_raw_buffer(flag6_force)
    flag6_word = int.from_bytes(flag6_raw[0x04:0x06], "little") | 0x0040
    flag6_raw[0x04:0x06] = flag6_word.to_bytes(2, "little")
    strategic._store_force_runtime_raw(flag6_force, flag6_raw)
    commands._set_gba_alliance_terms(accepted.get_force(force_id), chance_force, 0x80 | 12)
    commands._set_gba_alliance_terms(accepted.get_force(force_id), flag6_force, 0x80 | 12)
    loyalty_before = {
        int(officer.id): int(strategic._officer_runtime_a_loyalty_08006fc8_state(accepted, int(officer.id)))
        for officer in accepted.officers
        if int(strategic._officer_owner_force_08006f48(accepted, int(officer.id))) == force_id
        and int(strategic._officer_status_low_nibble_080071e0(accepted, int(officer.id))) in (1, 2, 3, 4)
        and not strategic._officer_summary_excluded_08007cbc(accepted, int(officer.id))
    }
    rng = ScriptedRng([99])
    result = monthly.gba_luoyang_emperor_scan_0807de8c(
        accepted,
        rng,
        choice=_choice_provider({"claim_emperor_0807d71c": True}),
    )
    if len(result["events"]) != 1 or result["events"][0]["apply"]["addr"] != 0x0807D9C4:
        raise AssertionError("Luoyang emperor accept branch did not apply exactly once")
    if rng.calls != [(100, 99)]:
        raise AssertionError(f"Luoyang accept alliance RNG order changed: {rng.calls}")
    if commands.gba_force_alliance_term_08061da0(accepted, force_id, chance_force_id) != 12:
        raise AssertionError("Luoyang 50% miss branch unexpectedly cleared alliance")
    if commands.gba_force_alliance_term_08061da0(accepted, force_id, flag6_force_id) != 0:
        raise AssertionError("Luoyang other-flag6 branch did not clear alliance unconditionally")
    if not (int(result["events"][0]["apply"]["force_flag6_08061660"]["after"]) & 0x40):
        raise AssertionError("Luoyang accept did not set force flag 0x40")
    if not (monthly._runtime_a_flags(accepted, head_id) & 0x10000000):
        raise AssertionError("Luoyang accept did not set ruler flag 0x10000000")
    for officer_id, before in loyalty_before.items():
        after = int(strategic._officer_runtime_a_loyalty_08006fc8_state(accepted, officer_id))
        if after != min(100, before + 20):
            raise AssertionError("Luoyang accept loyalty add changed")
    _assert_raw_mirrors(accepted)

    declined, declined_force, declined_head = _prepare_emperor(modules, with_seal=True)
    base_charm_before = int(getattr(declined.get_officer(declined_head), "charm"))
    decline = monthly.gba_luoyang_emperor_scan_0807de8c(
        declined,
        ScriptedRng(),
        choice=_choice_provider({"claim_emperor_0807d71c": False}),
    )["events"]
    if len(decline) != 1 or decline[0]["force_id"] != declined_force:
        raise AssertionError("Luoyang emperor decline branch did not apply exactly once")
    apply = decline[0]["apply"]
    if (
        not apply["setter_08006cf4_is_noop"]
        or int(getattr(declined.get_officer(declined_head), "charm")) != base_charm_before
    ):
        raise AssertionError("0x08006CF4 no-op semantics changed")
    if apply["item_remove_0805fa44"]["after"] & apply["item_remove_0805fa44"]["mask"]:
        raise AssertionError("Luoyang decline did not remove item slot 23")
    _assert_raw_mirrors(declined)
    _message_checks(declined)
    chance_hit, hit_force, _hit_head = _prepare_emperor(modules, with_seal=False)
    hit_other = next(
        other_id
        for other_id in range(21)
        if other_id != hit_force and not strategic._force_missing_valid_word_08061d6c(chance_hit, other_id)
    )
    hit_other_force = chance_hit.get_force(hit_other)
    hit_other_raw = strategic._force_runtime_raw_buffer(hit_other_force)
    hit_other_word = int.from_bytes(hit_other_raw[0x04:0x06], "little") & 0xFFBF
    hit_other_raw[0x04:0x06] = hit_other_word.to_bytes(2, "little")
    strategic._store_force_runtime_raw(hit_other_force, hit_other_raw)
    commands._set_gba_alliance_terms(chance_hit.get_force(hit_force), hit_other_force, 0x80 | 12)
    hit_rng = ScriptedRng([0])
    monthly.gba_luoyang_emperor_scan_0807de8c(
        chance_hit,
        hit_rng,
        choice=_choice_provider({"claim_emperor_0807d71c": True}),
    )
    if hit_rng.calls != [(100, 0)] or commands.gba_force_alliance_term_08061da0(chance_hit, hit_force, hit_other) != 0:
        raise AssertionError("Luoyang 50% hit branch did not clear alliance")
    return {"name": "luoyang_emperor_accept_decline", "loyalty_rows": len(loyalty_before), "rng_branches": 2}


def _check_anti_dong(modules: dict[str, Any]) -> dict[str, Any]:
    monthly = modules["monthly"]
    commands = modules["commands"]

    yuan_state, _cao_force = _prepare_anti_dong(modules)
    yuan_rng = ScriptedRng()
    yuan = monthly.gba_anti_dong_zhuo_root_0807ef60(yuan_state, yuan_rng)
    if not yuan["triggered"] or not yuan["apply"]["yuan_shao_participates"]:
        raise AssertionError("anti-Dong Yuan Shao participant branch did not apply")
    eligible_rolls = len(yuan["predicate"]["chance_rounds"][0]["rolls"])
    if yuan_rng.calls != [(100, 0)] * eligible_rolls + [(10, 0)]:
        raise AssertionError(f"anti-Dong accepted RNG sequence changed: {yuan_rng.calls}")
    if yuan["apply"]["alliance_months"] != 36 or yuan["apply"]["relation_target_value"] != 100:
        raise AssertionError("anti-Dong Yuan Shao branch constants changed")
    for row in yuan["apply"]["alliance_rows"]:
        if row["written"]:
            term = int(commands.gba_force_alliance_term_08061da0(yuan_state, row["left_force_id"], row["right_force_id"]))
            if term != 36:
                raise AssertionError("anti-Dong 36-month alliance write changed")

    no_yuan_state, _cao_force = _prepare_anti_dong(modules)
    no_yuan_rng = ScriptedRng([99], default=0)
    no_yuan = monthly.gba_anti_dong_zhuo_root_0807ef60(no_yuan_state, no_yuan_rng)
    if not no_yuan["triggered"] or no_yuan["apply"]["yuan_shao_participates"]:
        raise AssertionError("anti-Dong no-Yuan branch did not apply")
    if no_yuan["apply"]["alliance_months"] != 12 or no_yuan["apply"]["relation_target_value"] != 60:
        raise AssertionError("anti-Dong no-Yuan branch constants changed")

    retry_state, _cao_force = _prepare_anti_dong(modules)
    ineligible_id = _profile(modules, retry_state, monthly.GBA_ANTI_DONG_COALITION_PROFILE_KEYS_081F7B42[1])
    modules["strategic"]._set_officer_type_low_nibble_08007210(retry_state, ineligible_id, 1)
    retry_values = [0] + [99] * 8 + [0] * 9 + [1, 0]
    retry_rng = ScriptedRng(retry_values)
    retry = monthly.gba_anti_dong_zhuo_root_0807ef60(retry_state, retry_rng)
    if len(retry["predicate"]["chance_rounds"]) != 2 or len(retry["predicate"]["leader_draws"]) != 2:
        raise AssertionError("anti-Dong whole-round/leader redraw semantics changed")
    if [n for n, _value in retry_rng.calls] != [100] * 18 + [10, 10]:
        raise AssertionError(f"anti-Dong retry RNG modulus order changed: {retry_rng.calls}")
    _message_checks(yuan_state)
    _message_checks(no_yuan_state)
    return {
        "name": "anti_dong_yuan_and_no_yuan",
        "eligible_rolls": eligible_rolls,
        "yuan_rng_calls": len(yuan_rng.calls),
        "no_yuan_rng_calls": len(no_yuan_rng.calls),
        "retry_rng_calls": len(retry_rng.calls),
    }


def _check_explicit_choice_boundary(modules: dict[str, Any]) -> dict[str, Any]:
    state, _cao_id, _liu_id, _xu_shu_id = _prepare_xu_shu_december(modules)
    try:
        modules["monthly"].gba_xu_shu_three_visits_root_0807dc68(state)
    except ValueError as exc:
        if "explicit player choice provider" not in str(exc):
            raise
    else:
        raise AssertionError("human monthly event invented a default choice")
    return {"name": "explicit_choice_no_fallback", "raised": True}


def run_regression() -> MonthlySpecialRegressionReport:
    modules = _load_runtime()
    checks: list[dict[str, Any]] = []
    failures: list[str] = []
    for check in (
        _check_fixed_root_no_event,
        _check_xu_shu_transfer,
        _check_three_visits,
        _check_diao_chan,
        _check_luoyang_emperor,
        _check_anti_dong,
        _check_explicit_choice_boundary,
    ):
        try:
            checks.append(check(modules))
        except Exception as exc:
            failures.append(f"{check.__name__}: {type(exc).__name__}: {exc}")
    return MonthlySpecialRegressionReport(not failures, len(checks), tuple(checks), tuple(failures))


def main() -> int:
    report = run_regression()
    print(json.dumps(report.as_dict(), ensure_ascii=False, sort_keys=True))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
