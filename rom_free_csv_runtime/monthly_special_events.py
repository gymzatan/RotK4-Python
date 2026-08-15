"""GBA 每月固定尾 ``0x0807EFDC`` 的四组特殊事件。

本模块只实现 live 月度根实际调用的 ``0x0807DC68``、``0x0807DCF8``、
``0x0807DE8C`` 与 ``0x0807EF60``。演出函数不在无界面 runtime 中逐帧重放，
但所有日期门、玩家选择、RNG、runtime 写回和玩家可见结果均保持 ROM 顺序。
"""

from __future__ import annotations

from typing import Any, Mapping

try:
    from . import annual_events as annual
    from . import commands
    from . import quarterly_events as quarterly
    from . import scenario_data
    from . import strategic_ai as sai
except ImportError:
    import annual_events as annual  # type: ignore
    import commands  # type: ignore
    import quarterly_events as quarterly  # type: ignore
    import scenario_data  # type: ignore
    import strategic_ai as sai  # type: ignore


GBA_MONTHLY_SPECIAL_ROOT_0807EFDC_ADDR = 0x0807EFDC
GBA_XU_SHU_THREE_VISITS_ROOT_0807DC68_ADDR = 0x0807DC68
GBA_DIAO_CHAN_ROOT_0807DCF8_ADDR = 0x0807DCF8
GBA_LUOYANG_EMPEROR_SCAN_0807DE8C_ADDR = 0x0807DE8C
GBA_ANTI_DONG_ZHUO_ROOT_0807EF60_ADDR = 0x0807EF60
GBA_NONWAR_REFRESH_0806E2F0_ADDR = 0x0806E2F0
GBA_MONTHLY_SPECIAL_CALL_ORDER = (
    GBA_XU_SHU_THREE_VISITS_ROOT_0807DC68_ADDR,
    GBA_DIAO_CHAN_ROOT_0807DCF8_ADDR,
    GBA_LUOYANG_EMPEROR_SCAN_0807DE8C_ADDR,
    GBA_ANTI_DONG_ZHUO_ROOT_0807EF60_ADDR,
    GBA_NONWAR_REFRESH_0806E2F0_ADDR,
)

GBA_SPECIAL_EVENT_FLAGS_OFFSET_02013A82 = 0x582
GBA_THREE_VISITS_PROGRESS_MASK = 0x0001
GBA_DIAO_CHAN_PROGRESS_MASK = 0x0002
GBA_DIAO_CHAN_DEATH_APPLY_MASK = 0x0004

GBA_DIAO_CHAN_ESCAPE_PROFILE_KEYS_081F7B24 = (0x0044, 0x00EB, 0xF8CD, 0xE107, 0x0029)
GBA_DIAO_CHAN_CAST_PROFILE_KEYS_081F7B2E = (
    0x0076, 0x00AA, 0x0002, 0xFDDA, 0x0044,
    0x00EB, 0xF8CD, 0xE107, 0x0029, 0xF905,
)
GBA_ANTI_DONG_COALITION_PROFILE_KEYS_081F7B42 = (
    0x0004, 0x001F, 0x0038, 0x0035, 0x0039,
    0x0042, 0x001A, 0x003D, 0x0023, 0x0025,
)
GBA_ANTI_DONG_PARTICIPANT_PROFILE_KEYS_081F7B56 = (0x003B,) + GBA_ANTI_DONG_COALITION_PROFILE_KEYS_081F7B42
GBA_ANTI_DONG_REQUIRED_PROFILE_KEYS_081F7B6C = (0x0076, 0x0002, 0x0007)
GBA_ANTI_DONG_ROOT_PROFILE_KEYS_081F7B72 = (0x0043, 0x003B, 0x0004)


def _require_rng(rng: Any) -> Any:
    if rng is None or not hasattr(rng, "rand"):
        raise ValueError("0x0807EFDC monthly special root requires ROM RNG")
    return rng


def _global_raw(state: Any) -> bytearray:
    raw = getattr(state, "gba_global_02013500_raw", b"")
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < GBA_SPECIAL_EVENT_FLAGS_OFFSET_02013A82 + 2:
        raise ValueError("0x0807EFDC requires the full 0x02013500 global runtime mirror")
    return bytearray(raw)


def _special_flags(state: Any) -> int:
    raw = _global_raw(state)
    off = GBA_SPECIAL_EVENT_FLAGS_OFFSET_02013A82
    return int.from_bytes(raw[off:off + 2], "little")


def _set_special_flags(state: Any, value: int) -> int:
    raw = _global_raw(state)
    off = GBA_SPECIAL_EVENT_FLAGS_OFFSET_02013A82
    value_u16 = int(value) & 0xFFFF
    raw[off:off + 2] = value_u16.to_bytes(2, "little")
    state.gba_global_02013500_raw = bytes(raw)
    return value_u16


def _write_special_flag(state: Any, mask: int, enabled: bool) -> dict[str, int]:
    before = _special_flags(state)
    after = (before | int(mask)) if enabled else (before & (~int(mask) & 0xFFFF))
    _set_special_flags(state, after)
    return {"mask": int(mask) & 0xFFFF, "before": before, "after": after}


def _scenario_selector_1based(state: Any) -> int:
    return int(_global_raw(state)[5]) & 0xFF


def _find_profile(state: Any, profile_key: int) -> int:
    return int(annual._find_profile_key_0800a500(state, int(profile_key))) & 0xFFFF


def _officer(state: Any, officer_id: int) -> Any:
    oid = int(officer_id) & 0xFFFF
    row = state.get_officer(oid)
    if row is None:
        raise ValueError(f"monthly special event requires materialized officer {oid}")
    return row


def _force(state: Any, force_id: int) -> Any:
    fid = int(force_id) & 0xFF
    row = state.get_force(fid)
    if row is None:
        raise ValueError(f"monthly special event requires materialized force {fid}")
    return row


def _owner(state: Any, officer_id: int) -> int:
    return int(sai._officer_owner_force_08006f48(state, int(officer_id))) & 0xFF


def _city(state: Any, officer_id: int) -> int:
    return int(sai._officer_city_lane_08006dc8(_officer(state, officer_id))) & 0xFF


def _category(state: Any, officer_id: int) -> int:
    return int(sai._officer_status_low_nibble_080071e0(state, int(officer_id))) & 0xFFFF


def _human(state: Any, force_id: int) -> bool:
    return int(force_id) != 0xFF and bool(commands.gba_force_human_by_id_080615d0(state, int(force_id)))


def _wandering(state: Any, force_id: int) -> bool:
    force = state.get_force(int(force_id) & 0xFF)
    return force is None or bool(sai._force_status_gate_08061604(force))


def _same_owner_city_ids(state: Any, base_city_id: int) -> tuple[int, ...]:
    detail = sai.gba_city_selector_list_surface_080ac238(1, int(base_city_id), state=state, dst_label="0x020109CA")
    return tuple(int(value) & 0xFF for value in detail["candidate_city_ids"])


def _runtime_a_word10(state: Any, officer_id: int) -> int:
    raw = bytes(getattr(_officer(state, officer_id), "gba_runtime_a_raw_record", b""))
    if len(raw) < 0x14:
        raise ValueError(f"officer {int(officer_id)} lacks runtime-A record")
    return int.from_bytes(raw[0x10:0x12], "little")


def _runtime_a_flags(state: Any, officer_id: int) -> int:
    raw = bytes(getattr(_officer(state, officer_id), "gba_runtime_a_raw_record", b""))
    if len(raw) < 0x10:
        raise ValueError(f"officer {int(officer_id)} lacks runtime-A record")
    return int.from_bytes(raw[0x0C:0x10], "little")


def _set_runtime_a_flags_or(state: Any, officer_id: int, mask: int, addr: int) -> dict[str, int]:
    oid = int(officer_id) & 0xFFFF
    officer, pointer_id, raw = sai._officer_runtime_a_raw_buffer_for_write_080067c4(state, oid)
    before = int.from_bytes(raw[0x0C:0x10], "little")
    after = (before | (int(mask) & 0xFFFFFFFF)) & 0xFFFFFFFF
    raw[0x0C:0x10] = after.to_bytes(4, "little")
    sai._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
    return {"addr": int(addr), "officer_id": oid, "mask": int(mask) & 0xFFFFFFFF, "before": before, "after": after}


def _choice(choice: Any, state: Any, event_kind: str, prompt_key: str, context: Mapping[str, Any]) -> bool:
    if not callable(choice):
        raise ValueError(f"{event_kind}/{prompt_key} requires an explicit player choice provider")
    return bool(choice(state, event_kind, prompt_key, dict(context)))


def _visible(state: Any, event_kind: str, addr: int, message: str, **fields: Any) -> dict[str, Any]:
    text_ids = tuple(int(value) for value in fields.pop("text_ids", ()))
    return quarterly._visible(
        state,
        event_kind,
        int(addr),
        message=str(message),
        text_ids=text_ids,
        **fields,
    )


def _officer_name(state: Any, officer_id: int) -> str:
    return quarterly._officer_name(state, int(officer_id) & 0xFFFF)


def _force_name(state: Any, force_id: int) -> str:
    return quarterly._force_name(state, int(force_id) & 0xFF)


def _b46c_profile_in_city(state: Any, profile_key: int, city_id: int) -> int:
    """Exact eligibility helper ``0x0807B46C(profile_key, city)``."""
    officer_id = _find_profile(state, profile_key)
    if officer_id == 0xFFFF or _city(state, officer_id) != (int(city_id) & 0xFF):
        return 0xFFFF
    if sai._officer_strategy_flag_08008f24_mirror(state, officer_id):
        return 0xFFFF
    if int(sai.gba_officer_status_0200_test_surface_08007c38(state, officer_id)["return_value"]):
        return 0xFFFF
    if _runtime_a_word10(state, officer_id) & 0x0800:
        return 0xFFFF
    if not 1 <= _category(state, officer_id) <= 4:
        return 0xFFFF
    return officer_id


def _xu_shu_december_predicate_0807b618(state: Any, cao_id: int, liu_id: int) -> dict[str, Any]:
    cao_force = _owner(state, cao_id)
    liu_force = _owner(state, liu_id)
    accepted = True
    reason = "accepted"
    if cao_force == 0xFF or liu_force == 0xFF:
        accepted, reason = False, "missing_owner"
    elif _category(state, cao_id) != 0 or _category(state, liu_id) != 0:
        accepted, reason = False, "root_profile_category"
    elif _wandering(state, cao_force) or _wandering(state, liu_force):
        accepted, reason = False, "wandering_force"
    elif _city(state, cao_id) != 18 or _city(state, liu_id) != 22:
        accepted, reason = False, "root_profile_city"
    else:
        for city_id in (18, 22):
            city = state.get_city(city_id)
            if city is None or commands.gba_city_invalid_test_080aa7c8(city) or commands.gba_city_blocked_test_080aa790(city):
                accepted, reason = False, "city_invalid_or_blocked"
                break
    if accepted and len(_same_owner_city_ids(state, 22)) != 1:
        accepted, reason = False, "liu_force_city_count"
    cast: dict[int, int] = {}
    if accepted:
        if _human(state, cao_force) and _b46c_profile_in_city(state, 105, 18) == 0xFFFF:
            accepted, reason = False, "cao_human_missing_profile_105"
        elif _human(state, liu_force) and _b46c_profile_in_city(state, 158, 22) == 0xFFFF:
            accepted, reason = False, "liu_human_missing_profile_158"
        else:
            for key in (1, 0, 38):
                cast[key] = _b46c_profile_in_city(state, key, 22)
            if any(value == 0xFFFF for value in cast.values()) or _category(state, cast[38]) != 2:
                accepted, reason = False, "required_cast"
    return {
        "addr": 0x0807B618,
        "cao_officer_id": cao_id,
        "liu_officer_id": liu_id,
        "cao_force_id": cao_force,
        "liu_force_id": liu_force,
        "cast": cast,
        "reason": reason,
        "return_value": 1 if accepted else 0,
    }


def _xu_shu_apply_0807b774(state: Any) -> dict[str, Any]:
    xu_shu_id = _find_profile(state, 38)
    if xu_shu_id == 0xFFFF:
        raise ValueError("0x0807B774 requires profile key 38")
    escape = sai._officer_escape_surface_08009e44(state, xu_shu_id, 18)
    city_table = sai._city_runtime_table_raw_for_write_02018588(state)
    runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
    runtime_b = sai._officer_runtime_b_table_raw_for_write_020159c8(state)
    remove = scenario_data._remove_officer_from_city_slot5_chain_08009af8(city_table, runtime_a, runtime_b, 18, xu_shu_id)
    previous = int(remove.get("previous_officer_id", 0xFFFF)) & 0xFFFF
    changed = (xu_shu_id,) if previous == 0xFFFF else (xu_shu_id, previous)
    sai._commit_relocate_tables_0800a0bc(state, city_table, runtime_a, runtime_b, city_ids=(18,), officer_ids=changed)
    type_trace = sai._set_officer_type_low_nibble_08007210(state, xu_shu_id, 4)
    target_force = int(commands.gba_city_owner_force_080a8960(state, 18)) & 0xFF
    owner_trace = sai.gba_officer_owner_force_set_surface_08006f7c(state, xu_shu_id, target_force)
    insert = sai.gba_recruit_relocate_city_insert_surface_08009924(state, 18, xu_shu_id)
    byte0 = sai.gba_officer_runtime_b_byte0_set_surface_080070d4(state, xu_shu_id, 1)
    loyalty_before = int(sai._officer_runtime_a_loyalty_08006fc8_state(state, xu_shu_id)) & 0xFF
    loyalty_after = max(0, loyalty_before - 50)
    loyalty = sai.gba_officer_loyalty_set_surface_08006fec(state, xu_shu_id, loyalty_after)
    annual._sync_force_officer_membership(state, xu_shu_id)
    return {
        "addr": 0x0807B774,
        "officer_id": xu_shu_id,
        "target_city_id": 18,
        "target_force_id": target_force,
        "escape_08009e44": escape,
        "remove_slot5_08009af8": remove,
        "type_08007210": type_trace,
        "owner_08006f7c": owner_trace,
        "insert_08009924": insert,
        "byte0_080070d4": byte0,
        "loyalty_before": loyalty_before,
        "loyalty_after_08007070": loyalty_after,
        "loyalty_trace": loyalty,
    }


def gba_xu_shu_december_0807b7bc(state: Any, *, choice: Any | None = None) -> dict[str, Any]:
    cao_id = _find_profile(state, 59)
    liu_id = _find_profile(state, 35)
    if cao_id == 0xFFFF or liu_id == 0xFFFF:
        return {"addr": 0x0807B7BC, "triggered": False, "reason": "root_profile_missing"}
    predicate = _xu_shu_december_predicate_0807b618(state, cao_id, liu_id)
    if not predicate["return_value"]:
        return {"addr": 0x0807B7BC, "triggered": False, "predicate": predicate}
    cao_force = int(predicate["cao_force_id"])
    liu_force = int(predicate["liu_force_id"])
    accepted = False
    choices: list[dict[str, Any]] = []
    context = {"cao_officer_id": cao_id, "cao_force_id": cao_force, "liu_officer_id": liu_id, "liu_force_id": liu_force}
    if _human(state, cao_force):
        cao_accept = _choice(choice, state, "xu_shu_transfer", "cao_plan_0807b0e4", context)
        choices.append({"addr": 0x0807B0E4, "prompt_key": "cao_plan_0807b0e4", "value": cao_accept})
        if cao_accept:
            if _human(state, liu_force):
                accepted = _choice(choice, state, "xu_shu_transfer", "liu_release_0807b74c", context)
                choices.append({"addr": 0x0807B74C, "prompt_key": "liu_release_0807b74c", "value": accepted})
            else:
                accepted = True
    elif _human(state, liu_force):
        accepted = _choice(choice, state, "xu_shu_transfer", "liu_release_0807b74c", context)
        choices.append({"addr": 0x0807B74C, "prompt_key": "liu_release_0807b74c", "value": accepted})
    flag = _write_special_flag(state, GBA_THREE_VISITS_PROGRESS_MASK, accepted)
    apply = _xu_shu_apply_0807b774(state) if accepted else None
    visible = None
    if _human(state, cao_force) or _human(state, liu_force):
        if accepted:
            visible = _visible(
                state,
                "xu_shu_transfer",
                0x0807B774,
                f"{_officer_name(state, apply['officer_id'])}离开{_force_name(state, liu_force)}，转入{_force_name(state, cao_force)}。",
                officer_id=int(apply["officer_id"]),
                source_force_id=liu_force,
                target_force_id=cao_force,
                target_city_id=18,
            )
        else:
            visible = _visible(
                state,
                "xu_shu_transfer_declined",
                0x0807B3F8,
                "徐庶相关事件没有继续推进。",
                source_force_id=liu_force,
                target_force_id=cao_force,
            )
    return {
        "addr": 0x0807B7BC,
        "triggered": True,
        "predicate": predicate,
        "choices": tuple(choices),
        "accepted": accepted,
        "flag_write": flag,
        "apply": apply,
        "visible_event": visible,
    }


def _three_visits_predicate_0807c3f8(state: Any) -> dict[str, Any]:
    city22 = state.get_city(22)
    if city22 is None or commands.gba_city_blocked_test_080aa790(city22):
        return {"addr": 0x0807C3F8, "return_value": 0, "reason": "city22_blocked"}
    liu_id = _find_profile(state, 35)
    zhuge_id = _find_profile(state, 44)
    if liu_id == 0xFFFF or zhuge_id == 0xFFFF:
        return {"addr": 0x0807C3F8, "return_value": 0, "reason": "root_profile_missing"}
    guan_id = _b46c_profile_in_city(state, 0, 22)
    zhang_id = _b46c_profile_in_city(state, 1, 22)
    liu_force = _owner(state, liu_id)
    reason = "accepted"
    accepted = True
    if guan_id == 0xFFFF or zhang_id == 0xFFFF:
        accepted, reason = False, "companions_missing"
    elif (_special_flags(state) & GBA_THREE_VISITS_PROGRESS_MASK) == 0:
        accepted, reason = False, "progress_flag_clear"
    elif liu_force == 0xFF or _wandering(state, liu_force):
        accepted, reason = False, "liu_force_invalid"
    elif _category(state, liu_id) != 0 or _city(state, liu_id) != 22:
        accepted, reason = False, "liu_root_state"
    elif _category(state, zhuge_id) != 6:
        accepted, reason = False, "zhuge_category"
    return {
        "addr": 0x0807C3F8,
        "return_value": 1 if accepted else 0,
        "reason": reason,
        "liu_officer_id": liu_id,
        "liu_force_id": liu_force,
        "zhuge_officer_id": zhuge_id,
        "companion_officer_ids": (guan_id, zhang_id),
    }


def _remove_slot6_then_insert_slot5(state: Any, officer_id: int, source_city_id: int, target_city_id: int) -> dict[str, Any]:
    city_table = sai._city_runtime_table_raw_for_write_02018588(state)
    runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
    runtime_b = sai._officer_runtime_b_table_raw_for_write_020159c8(state)
    remove = scenario_data._remove_officer_from_city_slot6_chain_08009b8c(city_table, runtime_a, runtime_b, source_city_id, officer_id)
    insert = scenario_data._insert_officer_into_city_slot5_chain_08009b28(
        city_table,
        runtime_a,
        runtime_b,
        target_city_id,
        officer_id,
        force_head_08009040=False,
    )
    changed = {int(officer_id) & 0xFFFF}
    for row in (remove, insert):
        previous = int(row.get("previous_officer_id", 0xFFFF)) & 0xFFFF
        if previous != 0xFFFF:
            changed.add(previous)
    sai._commit_relocate_tables_0800a0bc(
        state,
        city_table,
        runtime_a,
        runtime_b,
        city_ids=(source_city_id, target_city_id),
        officer_ids=tuple(sorted(changed)),
    )
    return {"remove_08009b8c": remove, "insert_08009b28": insert}


def _zhuge_recruit_apply_0807c380(state: Any) -> dict[str, Any]:
    zhuge_id = _find_profile(state, 44)
    if zhuge_id == 0xFFFF:
        raise ValueError("0x0807C380 requires profile key 44")
    source_city = 16 if _scenario_selector_1based(state) == 1 else 23
    staging = _remove_slot6_then_insert_slot5(state, zhuge_id, source_city, 22)
    recruit = sai.gba_strategic_com_resource_balance_recruit_relocate_wrapper_surface_0800a2ac(state, zhuge_id, 22, 1)
    type_trace = sai._set_officer_type_low_nibble_08007210(state, zhuge_id, 2)
    counselor = sai._city_runtime_halfword_set_surface_080a8408_080a8458(
        state,
        22,
        zhuge_id,
        offset=0x0C,
        addr=0x080A8458,
        call_site=0x0807C3EC,
    )
    annual._sync_force_officer_membership(state, zhuge_id)
    return {
        "addr": 0x0807C380,
        "officer_id": zhuge_id,
        "source_city_id": source_city,
        "target_city_id": 22,
        "staging": staging,
        "recruit_0800a2ac": recruit,
        "type_08007210": type_trace,
        "counselor_080a8458": counselor,
    }


def _three_visits_month(state: Any, month: int, *, choice: Any | None) -> dict[str, Any]:
    entry = {1: 0x0807C5A0, 2: 0x0807C6AC, 3: 0x0807C7AC}[int(month)]
    predicate = _three_visits_predicate_0807c3f8(state)
    if not predicate["return_value"]:
        return {"addr": entry, "triggered": False, "predicate": predicate}
    liu_force = int(predicate["liu_force_id"])
    if not _human(state, liu_force):
        apply = _zhuge_recruit_apply_0807c380(state)
        flag = _write_special_flag(state, GBA_THREE_VISITS_PROGRESS_MASK, False)
        return {
            "addr": entry,
            "triggered": True,
            "branch": "com_auto_recruit_0807c380",
            "predicate": predicate,
            "apply": apply,
            "flag_write": flag,
        }
    context = {
        "liu_force_id": liu_force,
        "liu_officer_id": int(predicate["liu_officer_id"]),
        "zhuge_officer_id": int(predicate["zhuge_officer_id"]),
        "month": int(month),
    }
    choices: list[dict[str, Any]] = []
    accepted = False
    if month == 1:
        accepted = _choice(choice, state, "three_visits", "first_visit_0807b984", context)
        choices.append({"addr": 0x0807B984, "prompt_key": "first_visit_0807b984", "value": accepted})
        if not accepted:
            accepted = _choice(choice, state, "three_visits", "first_visit_retry_0807bb48", context)
            choices.append({"addr": 0x0807BB48, "prompt_key": "first_visit_retry_0807bb48", "value": accepted})
    elif month == 2:
        accepted = _choice(choice, state, "three_visits", "second_visit_0807bd48", context)
        choices.append({"addr": 0x0807BD48, "prompt_key": "second_visit_0807bd48", "value": accepted})
    else:
        accepted = _choice(choice, state, "three_visits", "third_visit_0807bfa4", context)
        choices.append({"addr": 0x0807BFA4, "prompt_key": "third_visit_0807bfa4", "value": accepted})
    apply = _zhuge_recruit_apply_0807c380(state) if month == 3 and accepted else None
    flag = None if month == 3 else _write_special_flag(state, GBA_THREE_VISITS_PROGRESS_MASK, accepted)
    if month == 3 and accepted:
        message = f"{_officer_name(state, int(predicate['zhuge_officer_id']))}加入{_force_name(state, liu_force)}。"
        event_kind = "zhuge_liang_recruited"
        event_addr = 0x0807C380
    elif accepted:
        message = "三顾茅庐事件继续推进。"
        event_kind = "three_visits_progress"
        event_addr = entry
    else:
        message = "三顾茅庐事件在本阶段中止。"
        event_kind = "three_visits_declined"
        event_addr = entry
    visible = _visible(
        state,
        event_kind,
        event_addr,
        message,
        force_id=liu_force,
        officer_id=int(predicate["zhuge_officer_id"]),
        stage_month=int(month),
    )
    return {
        "addr": entry,
        "triggered": True,
        "branch": "human",
        "predicate": predicate,
        "choices": tuple(choices),
        "accepted": accepted,
        "apply": apply,
        "flag_write": flag,
        "visible_event": visible,
    }


def gba_xu_shu_three_visits_root_0807dc68(state: Any, *, choice: Any | None = None) -> dict[str, Any]:
    year = int(getattr(state, "current_year"))
    month = int(getattr(state, "current_month"))
    call = None
    if (year, month) == (207, 12):
        call = gba_xu_shu_december_0807b7bc(state, choice=choice)
    elif year == 208 and month in (1, 2, 3):
        call = _three_visits_month(state, month, choice=choice)
        if month == 3:
            call = dict(call)
            call["root_progress_clear"] = _write_special_flag(state, GBA_THREE_VISITS_PROGRESS_MASK, False)
    detail = {
        "addr": GBA_XU_SHU_THREE_VISITS_ROOT_0807DC68_ADDR,
        "year": year,
        "month": month,
        "call": call,
        "triggered": call is not None,
    }
    state.gba_last_xu_shu_three_visits_root_0807dc68 = detail
    return detail


def _diao_chan_predicate_0807d4d8(state: Any, dong_id: int) -> dict[str, Any]:
    dong_force = _owner(state, dong_id)
    cast: dict[int, int] = {}
    accepted = True
    reason = "accepted"
    if not _human(state, dong_force):
        accepted, reason = False, "dong_force_not_human"
    elif dong_force == 0xFF or _wandering(state, dong_force):
        accepted, reason = False, "dong_force_invalid"
    elif _city(state, dong_id) != 12:
        accepted, reason = False, "dong_not_city12"
    elif _runtime_a_word10(state, dong_id) & 0x0800:
        accepted, reason = False, "dong_runtime_0800"
    if accepted:
        cast = {key: _b46c_profile_in_city(state, key, 12) for key in GBA_DIAO_CHAN_CAST_PROFILE_KEYS_081F7B2E}
        if any(value == 0xFFFF for value in cast.values()):
            accepted, reason = False, "required_cast"
    return {
        "addr": 0x0807D4D8,
        "dong_officer_id": int(dong_id),
        "dong_force_id": dong_force,
        "cast": cast,
        "reason": reason,
        "return_value": 1 if accepted else 0,
    }


def _diao_chan_death_apply_0807d34c(
    state: Any,
    rng: Any,
    *,
    successor_choice: Any | None,
) -> dict[str, Any]:
    dong_id = _find_profile(state, 67)
    li_ru_id = _find_profile(state, 118)
    wang_yun_key_id = _find_profile(state, 0xF905)
    if 0xFFFF in (dong_id, li_ru_id, wang_yun_key_id):
        raise ValueError("0x0807D34C requires profile keys 67, 118 and 0xF905")
    deaths = []
    deaths.append(quarterly._officer_death_cleanup_0800a2f0(state, li_ru_id, rng=rng, successor_choice=successor_choice))
    deaths.append(quarterly._officer_death_cleanup_0800a2f0(state, wang_yun_key_id, rng=rng, successor_choice=successor_choice))
    temp_set = _write_special_flag(state, GBA_DIAO_CHAN_DEATH_APPLY_MASK, True)
    deaths.append(quarterly._officer_death_cleanup_0800a2f0(state, dong_id, rng=rng, successor_choice=successor_choice))
    temp_clear = _write_special_flag(state, GBA_DIAO_CHAN_DEATH_APPLY_MASK, False)
    escapes: list[dict[str, Any]] = []
    for profile_key in GBA_DIAO_CHAN_ESCAPE_PROFILE_KEYS_081F7B24:
        officer_id = _find_profile(state, profile_key)
        if officer_id == 0xFFFF:
            raise ValueError(f"0x0807D34C requires escape profile key {profile_key:#06x}")
        escapes.append(sai._officer_escape_surface_08009e44(state, officer_id, 15))
    progress_clear = _write_special_flag(state, GBA_DIAO_CHAN_PROGRESS_MASK, False)
    return {
        "addr": 0x0807D34C,
        "dong_officer_id": dong_id,
        "death_officer_ids": (li_ru_id, wang_yun_key_id, dong_id),
        "deaths_0800a2f0": tuple(deaths),
        "temporary_bit_set": temp_set,
        "temporary_bit_clear": temp_clear,
        "escape_profile_keys_081f7b24": GBA_DIAO_CHAN_ESCAPE_PROFILE_KEYS_081F7B24,
        "escapes_08009e44": tuple(escapes),
        "progress_clear": progress_clear,
    }


def gba_diao_chan_root_0807dcf8(
    state: Any,
    rng: Any,
    *,
    choice: Any | None = None,
    successor_choice: Any | None = None,
) -> dict[str, Any]:
    year = int(getattr(state, "current_year"))
    month = int(getattr(state, "current_month"))
    call: dict[str, Any] | None = None
    if year == 192 and month in (1, 3, 4):
        dong_id = _find_profile(state, 67)
        if dong_id == 0xFFFF:
            call = {"triggered": False, "reason": "dong_profile_missing"}
        else:
            predicate = _diao_chan_predicate_0807d4d8(state, dong_id)
            if not predicate["return_value"]:
                call = {"triggered": False, "predicate": predicate}
            elif month == 1:
                city12 = state.get_city(12)
                if city12 is None:
                    raise ValueError("0x0807D574 requires city 12")
                people_loyalty = int(commands.gba_city_people_loyalty_080a8fe8(city12)) & 0xFF
                if people_loyalty > 10:
                    call = {
                        "triggered": False,
                        "predicate": predicate,
                        "jan_people_loyalty_080a8fe8": people_loyalty,
                        "reason": "city12_people_loyalty",
                    }
                else:
                    flag = _write_special_flag(state, GBA_DIAO_CHAN_PROGRESS_MASK, True)
                    visible = _visible(
                        state,
                        "diao_chan_plot_started",
                        0x0807D574,
                        "貂蝉连环计事件开始。",
                        force_id=int(predicate["dong_force_id"]),
                        officer_id=dong_id,
                    )
                    call = {
                        "triggered": True,
                        "predicate": predicate,
                        "jan_people_loyalty_080a8fe8": people_loyalty,
                        "flag_write": flag,
                        "visible_event": visible,
                    }
            elif month == 3:
                context = {"dong_officer_id": dong_id, "dong_force_id": int(predicate["dong_force_id"])}
                selected = _choice(choice, state, "diao_chan_plot", "march_choice_0807cd44", context)
                visible = _visible(
                    state,
                    "diao_chan_plot_march_scene",
                    0x0807CD44,
                    "貂蝉连环计进入三月阶段。",
                    force_id=int(predicate["dong_force_id"]),
                    officer_id=dong_id,
                    selected=selected,
                )
                call = {
                    "triggered": True,
                    "predicate": predicate,
                    "choice": {"addr": 0x0807CD44, "prompt_key": "march_choice_0807cd44", "value": selected},
                    "visible_event": visible,
                }
            else:
                apply = _diao_chan_death_apply_0807d34c(state, _require_rng(rng), successor_choice=successor_choice)
                visible = _visible(
                    state,
                    "diao_chan_plot_resolved",
                    0x0807D34C,
                    f"连环计完成，{_officer_name(state, dong_id)}死亡，相关武将转移。",
                    force_id=int(predicate["dong_force_id"]),
                    officer_id=dong_id,
                    escaped_officer_ids=tuple(int(row["officer_id"]) for row in apply["escapes_08009e44"]),
                )
                call = {"triggered": True, "predicate": predicate, "apply": apply, "visible_event": visible}
    elif year == 192 and month == 5:
        marked: list[dict[str, Any]] = []
        if _special_flags(state) & GBA_DIAO_CHAN_PROGRESS_MASK:
            for profile_key in (2, 170):
                officer_id = _find_profile(state, profile_key)
                if officer_id != 0xFFFF:
                    marked.append(sai.gba_officer_runtime_a_status_or_surface_08007a0c(state, officer_id, 0x0400))
        flag = _write_special_flag(state, GBA_DIAO_CHAN_PROGRESS_MASK, False)
        visible = None
        if marked:
            visible = _visible(
                state,
                "diao_chan_plot_timed_out",
                0x0807DCF8,
                "貂蝉连环计未能在四月完成，相关武将状态已改变。",
                officer_ids=tuple(int(row["officer_id"]) for row in marked),
            )
        call = {"triggered": bool(marked), "marked_08007a0c": tuple(marked), "flag_clear": flag, "visible_event": visible}
    detail = {
        "addr": GBA_DIAO_CHAN_ROOT_0807DCF8_ADDR,
        "year": year,
        "month": month,
        "call": call,
        "date_matched": year == 192 and month in (1, 3, 4, 5),
    }
    state.gba_last_diao_chan_root_0807dcf8 = detail
    return detail


def _set_force_flag6_08061660(state: Any, force_id: int) -> dict[str, int]:
    force = _force(state, force_id)
    raw = sai._force_runtime_raw_buffer(force)
    if len(raw) < 6:
        raise ValueError(f"0x08061660 force {int(force_id)} raw record is truncated")
    before = int.from_bytes(raw[0x04:0x06], "little")
    after = before | 0x0040
    raw[0x04:0x06] = after.to_bytes(2, "little")
    sai._store_force_runtime_raw(force, raw)
    return {"addr": 0x08061660, "force_id": int(force_id) & 0xFF, "before": before, "after": after}


def _remove_item_0805fa44(state: Any, officer_id: int, item_slot: int) -> dict[str, int]:
    oid = int(officer_id) & 0xFFFF
    slot = int(item_slot) & 0xFF
    officer, pointer_id, raw = sai._officer_runtime_a_raw_buffer_for_write_080067c4(state, oid)
    before = int.from_bytes(raw[0x04:0x08], "little")
    mask = int(commands.gba_item_slot_mask_0805f804(slot)) & 0xFFFFFFFF
    after = before & (~mask & 0xFFFFFFFF)
    raw[0x04:0x08] = after.to_bytes(4, "little")
    sai._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
    commands._set_gba_item_owner(state, slot, 0xFFFF)
    if int(getattr(officer, "item_id", -1)) == slot:
        officer.item_id = -1
    return {"addr": 0x0805FA44, "officer_id": oid, "item_slot": slot, "mask": mask, "before": before, "after": after}


def _emperor_accept_apply_0807d9c4(state: Any, rng: Any, force_id: int, head_id: int) -> dict[str, Any]:
    flag6 = _set_force_flag6_08061660(state, force_id)
    head_flag = _set_runtime_a_flags_or(state, head_id, 0x10000000, 0x080079A4)
    loyalty_rows: list[dict[str, Any]] = []
    for officer_id in range(1, 401):
        if sai._officer_summary_excluded_08007cbc(state, officer_id):
            continue
        if _owner(state, officer_id) == (int(force_id) & 0xFF) and _category(state, officer_id) in (1, 2, 3, 4):
            loyalty_rows.append(sai.gba_officer_loyalty_add_surface_08007028(state, officer_id, 20))
    relation_rows: list[dict[str, Any]] = []
    for other_id in range(21):
        if sai._force_missing_valid_word_08061d6c(state, other_id) or other_id == (int(force_id) & 0xFF):
            continue
        other = _force(state, other_id)
        current = _force(state, force_id)
        other_flag6 = int(sai._force_flag6_gate_detail_08061630(state, other_id)["return_value"] or 0)
        alliance_before = int(commands.gba_force_alliance_term_08061da0(state, force_id, other_id)) & 0xFF
        chance50 = None
        alliance_cleared = False
        if other_flag6:
            relation_before = int(commands._force_relation_get(current, other_id))
            relation_after = sai._set_force_relation_08062c24(current, other_id, 100)
            if alliance_before:
                commands._clear_gba_alliance_terms(current, other)
                alliance_cleared = True
            branch = "other_flag6_set"
        else:
            relation_before = int(commands._force_relation_get(current, other_id))
            relation_after = commands._force_relation_add_clamped(current, other_id, 20)
            if alliance_before:
                chance50 = bool(sai._rand_chance_08071468(_require_rng(rng), 50))
                if chance50:
                    commands._clear_gba_alliance_terms(current, other)
                    alliance_cleared = True
            branch = "other_flag6_clear"
        relation_rows.append({
            "other_force_id": other_id,
            "other_flag6_08061630": other_flag6,
            "branch": branch,
            "relation_before": relation_before,
            "relation_after": relation_after,
            "alliance_months_before": alliance_before,
            "chance50_08071468": chance50,
            "alliance_cleared": alliance_cleared,
        })
    return {
        "addr": 0x0807D9C4,
        "force_id": int(force_id) & 0xFF,
        "head_officer_id": int(head_id) & 0xFFFF,
        "force_flag6_08061660": flag6,
        "head_flag_080079a4": head_flag,
        "loyalty_rows_08007028": tuple(loyalty_rows),
        "relation_rows": tuple(relation_rows),
    }


def _emperor_decline_apply_0807dbb4(state: Any, head_id: int) -> dict[str, Any]:
    charm = int(commands.gba_officer_metric_08006c64(state, head_id)) & 0xFFFF
    computed = min(100, charm + 15)
    item = _remove_item_0805fa44(state, head_id, 23)
    return {
        "addr": 0x0807DBB4,
        "head_officer_id": int(head_id) & 0xFFFF,
        "effective_charm_08006c64": charm,
        "computed_charm_argument": computed,
        "setter_08006cf4_is_noop": True,
        "item_remove_0805fa44": item,
    }


def _luoyang_emperor_predicate_0807dde4(state: Any, head_id: int, same_owner_count: int) -> dict[str, Any]:
    year = int(getattr(state, "current_year"))
    month = int(getattr(state, "current_month"))
    city10 = state.get_city(10)
    emperor_id = 0xFFFF
    if city10 is not None:
        raw = bytes(getattr(city10, "gba_runtime_raw_record", b""))
        if len(raw) >= 0x10:
            emperor_id = int.from_bytes(raw[0x0E:0x10], "little")
    accepted = (
        int(head_id) != 0xFFFF
        and int(same_owner_count) > 21
        and _city(state, head_id) == 10
        and emperor_id != 0xFFFF
        and bool(_runtime_a_flags(state, head_id) & 0x00800000)
        and ((year < 234) or (year == 234 and month <= 4))
    )
    return {
        "addr": 0x0807DDE4,
        "head_officer_id": int(head_id) & 0xFFFF,
        "same_owner_city_count": int(same_owner_count),
        "emperor_officer_id_080a83e4": emperor_id,
        "head_flags_080074ac": _runtime_a_flags(state, head_id),
        "year": year,
        "month": month,
        "return_value": 1 if accepted else 0,
    }


def gba_luoyang_emperor_scan_0807de8c(
    state: Any,
    rng: Any,
    *,
    choice: Any | None = None,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    applied: list[dict[str, Any]] = []
    for force_id in range(21):
        row: dict[str, Any] = {"force_id": force_id}
        if sai._force_missing_valid_word_08061d6c(state, force_id):
            row["reject"] = "missing_force"
            rows.append(row)
            continue
        force = _force(state, force_id)
        head_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
        if head_id == 0xFFFF or sai._force_status_gate_08061604(force) or not _human(state, force_id):
            row["reject"] = "head_wandering_or_not_human"
            rows.append(row)
            continue
        same_owner_count = len(_same_owner_city_ids(state, _city(state, head_id)))
        predicate = _luoyang_emperor_predicate_0807dde4(state, head_id, same_owner_count)
        row["predicate"] = predicate
        if not predicate["return_value"]:
            row["reject"] = "predicate"
            rows.append(row)
            continue
        context = {
            "force_id": force_id,
            "head_officer_id": head_id,
            "emperor_officer_id": int(predicate["emperor_officer_id_080a83e4"]),
            "city_count": same_owner_count,
        }
        accepted = _choice(choice, state, "luoyang_emperor", "claim_emperor_0807d71c", context)
        if accepted:
            apply = _emperor_accept_apply_0807d9c4(state, _require_rng(rng), force_id, head_id)
            message = f"{_force_name(state, force_id)}的{_officer_name(state, head_id)}称帝。"
            kind = "luoyang_emperor_claimed"
            addr = 0x0807D9C4
        else:
            apply = _emperor_decline_apply_0807dbb4(state, head_id)
            message = f"{_officer_name(state, head_id)}拒绝称帝，并失去玉玺。"
            kind = "luoyang_emperor_declined"
            addr = 0x0807DBB4
        visible = _visible(
            state,
            kind,
            addr,
            message,
            force_id=force_id,
            officer_id=head_id,
            emperor_officer_id=int(predicate["emperor_officer_id_080a83e4"]),
        )
        event = {
            "force_id": force_id,
            "head_officer_id": head_id,
            "predicate": predicate,
            "choice": {"addr": 0x0807D71C, "prompt_key": "claim_emperor_0807d71c", "value": accepted},
            "apply": apply,
            "visible_event": visible,
        }
        row["event"] = event
        applied.append(event)
        rows.append(row)
    detail = {
        "addr": GBA_LUOYANG_EMPEROR_SCAN_0807DE8C_ADDR,
        "rows": tuple(rows),
        "events": tuple(applied),
        "triggered": bool(applied),
    }
    state.gba_last_luoyang_emperor_scan_0807de8c = detail
    return detail


def _anti_dong_required_cast_0807ea6c(state: Any, dong_id: int) -> dict[str, Any]:
    dong_owner = _owner(state, dong_id)
    rows: list[dict[str, Any]] = []
    accepted = True
    for profile_key in GBA_ANTI_DONG_REQUIRED_PROFILE_KEYS_081F7B6C:
        officer_id = _find_profile(state, profile_key)
        owner = 0xFF if officer_id == 0xFFFF else _owner(state, officer_id)
        category = 0xFFFF if officer_id == 0xFFFF else _category(state, officer_id)
        row_ok = officer_id != 0xFFFF and owner == dong_owner and category <= 4
        rows.append({
            "profile_key": profile_key,
            "officer_id": officer_id,
            "owner_force_id": owner,
            "category": category,
            "accepted": row_ok,
        })
        accepted = accepted and row_ok
    return {"addr": 0x0807EA6C, "rows": tuple(rows), "return_value": 1 if accepted else 0}


def _anti_dong_predicate_0807ec20(state: Any, rng: Any) -> dict[str, Any]:
    roots = [_find_profile(state, key) for key in GBA_ANTI_DONG_ROOT_PROFILE_KEYS_081F7B72]
    if any(officer_id == 0xFFFF for officer_id in roots):
        return {"addr": 0x0807EC20, "return_value": 0, "reason": "root_profile_missing", "root_officer_ids": tuple(roots)}
    owners = [_owner(state, officer_id) for officer_id in roots]
    for index, officer_id in enumerate(roots):
        if owners[index] == 0xFF or _category(state, officer_id) != 0 or _wandering(state, owners[index]):
            return {
                "addr": 0x0807EC20,
                "return_value": 0,
                "reason": "root_profile_state",
                "root_officer_ids": tuple(roots),
                "root_force_ids": tuple(owners),
            }
    dong_id, cao_id, yuan_shao_id = roots
    dong_cities = _same_owner_city_ids(state, 10)
    dong_cast = _anti_dong_required_cast_0807ea6c(state, dong_id)
    if len(dong_cities) <= 2 or _city(state, dong_id) != 10 or not dong_cast["return_value"]:
        return {
            "addr": 0x0807EC20,
            "return_value": 0,
            "reason": "dong_gate_0807eb0c",
            "root_officer_ids": tuple(roots),
            "root_force_ids": tuple(owners),
            "dong_city_ids": dong_cities,
            "dong_cast": dong_cast,
        }
    cao_cities = _same_owner_city_ids(state, 9)
    if len(cao_cities) <= 1 or _city(state, cao_id) != 9 or not _human(state, owners[1]) or 18 not in cao_cities:
        return {
            "addr": 0x0807EC20,
            "return_value": 0,
            "reason": "cao_gate_0807eb70",
            "root_officer_ids": tuple(roots),
            "root_force_ids": tuple(owners),
            "dong_city_ids": dong_cities,
            "dong_cast": dong_cast,
            "cao_city_ids": cao_cities,
        }
    eligible = [True] + [False] * 10
    eligible_rows: list[dict[str, Any]] = []
    for index, profile_key in enumerate(GBA_ANTI_DONG_COALITION_PROFILE_KEYS_081F7B42, start=1):
        officer_id = _find_profile(state, profile_key)
        owner = 0xFF if officer_id == 0xFFFF else _owner(state, officer_id)
        category = 0xFFFF if officer_id == 0xFFFF else _category(state, officer_id)
        accepted = officer_id != 0xFFFF and owner != 0xFF and category == 0 and not _wandering(state, owner)
        eligible[index] = accepted
        eligible_rows.append({
            "index": index,
            "profile_key": profile_key,
            "officer_id": officer_id,
            "force_id": owner,
            "category": category,
            "eligible": accepted,
        })
    eligible_total = 1 + sum(1 for value in eligible[1:] if value)
    if eligible_total <= 2:
        return {
            "addr": 0x0807EC20,
            "return_value": 0,
            "reason": "eligible_total_le_2",
            "root_officer_ids": tuple(roots),
            "root_force_ids": tuple(owners),
            "eligible": tuple(eligible),
            "eligible_rows": tuple(eligible_rows),
            "eligible_total_including_cao": eligible_total,
        }
    rounds: list[dict[str, Any]] = []
    while True:
        participants = [True] + [False] * 10
        rolls: list[dict[str, Any]] = []
        success_total = 1
        for index in range(1, 11):
            if not eligible[index]:
                continue
            hit = bool(sai._rand_chance_08071468(_require_rng(rng), 75))
            participants[index] = hit
            if hit:
                success_total += 1
            rolls.append({"index": index, "chance": 75, "hit": hit})
        rounds.append({"rolls": tuple(rolls), "participants": tuple(participants), "success_total_including_cao": success_total})
        if success_total > 2:
            break
    leader_draws: list[dict[str, int | bool]] = []
    while True:
        selected_index = int(sai._rng_rand_08071500(_require_rng(rng), 10)) + 1
        accepted = bool(eligible[selected_index])
        leader_draws.append({"modulus": 10, "selected_index": selected_index, "eligible": accepted})
        if accepted:
            break
    leader_id = _find_profile(state, GBA_ANTI_DONG_COALITION_PROFILE_KEYS_081F7B42[selected_index - 1])
    return {
        "addr": 0x0807EC20,
        "return_value": 1,
        "reason": "accepted",
        "root_officer_ids": tuple(roots),
        "root_force_ids": tuple(owners),
        "dong_city_ids": dong_cities,
        "dong_cast": dong_cast,
        "cao_city_ids": cao_cities,
        "eligible": tuple(eligible),
        "eligible_rows": tuple(eligible_rows),
        "eligible_total_including_cao": eligible_total,
        "chance_rounds": tuple(rounds),
        "participants": tuple(participants),
        "leader_draws": tuple(leader_draws),
        "leader_index": selected_index,
        "leader_officer_id": leader_id,
    }


def _anti_dong_apply_0807e8c8(state: Any, predicate: Mapping[str, Any]) -> dict[str, Any]:
    participants = tuple(bool(value) for value in predicate["participants"])
    yuan_shao_participates = bool(participants[1])
    alliance_months = 36 if yuan_shao_participates else 12
    relation_value = 100 if yuan_shao_participates else 60
    dong_force_id = int(tuple(predicate["root_force_ids"])[0]) & 0xFF
    participant_rows: list[dict[str, Any]] = []
    force_ids: list[int | None] = []
    officer_ids: list[int | None] = []
    for profile_key in GBA_ANTI_DONG_PARTICIPANT_PROFILE_KEYS_081F7B56:
        officer_id = _find_profile(state, profile_key)
        officer_ids.append(None if officer_id == 0xFFFF else officer_id)
        force_ids.append(None if officer_id == 0xFFFF else _owner(state, officer_id))
    for index, participates in enumerate(participants):
        if not participates:
            continue
        force_id = force_ids[index]
        if force_id is None or force_id == 0xFF:
            raise ValueError(f"0x0807E8C8 participant {index} lacks force")
        force = _force(state, force_id)
        relation_before = int(commands._force_relation_get(force, dong_force_id))
        if yuan_shao_participates or relation_before <= 59:
            relation_after = sai._set_force_relation_08062c24(force, dong_force_id, relation_value)
            relation_written = True
        else:
            relation_after = relation_before
            relation_written = False
        participant_rows.append({
            "index": index,
            "officer_id": int(officer_ids[index]),
            "force_id": force_id,
            "relation_before": relation_before,
            "relation_after": relation_after,
            "relation_written": relation_written,
        })
    alliance_rows: list[dict[str, Any]] = []
    for left in range(11):
        if not participants[left]:
            continue
        for right in range(11):
            if left == right or not participants[right]:
                continue
            left_force_id = int(force_ids[left])
            right_force_id = int(force_ids[right])
            term_before = int(commands.gba_force_alliance_term_08061da0(state, left_force_id, right_force_id)) & 0xFF
            written = False
            if term_before == 0:
                commands._set_gba_alliance_terms(_force(state, left_force_id), _force(state, right_force_id), alliance_months | 0x80)
                written = True
            alliance_rows.append({
                "left_index": left,
                "right_index": right,
                "left_force_id": left_force_id,
                "right_force_id": right_force_id,
                "term_before": term_before,
                "written": written,
                "raw_after": (alliance_months | 0x80) if written else None,
            })
    return {
        "addr": 0x0807E8C8,
        "yuan_shao_participates": yuan_shao_participates,
        "alliance_months": alliance_months,
        "relation_target_value": relation_value,
        "dong_force_id": dong_force_id,
        "participant_officer_ids": tuple(officer_ids),
        "participant_force_ids": tuple(force_ids),
        "participant_rows": tuple(participant_rows),
        "alliance_rows": tuple(alliance_rows),
    }


def gba_anti_dong_zhuo_root_0807ef60(state: Any, rng: Any) -> dict[str, Any]:
    year = int(getattr(state, "current_year"))
    month = int(getattr(state, "current_month"))
    if (year, month) != (190, 2):
        detail = {
            "addr": GBA_ANTI_DONG_ZHUO_ROOT_0807EF60_ADDR,
            "year": year,
            "month": month,
            "date_matched": False,
            "triggered": False,
        }
        state.gba_last_anti_dong_zhuo_root_0807ef60 = detail
        return detail
    predicate = _anti_dong_predicate_0807ec20(state, _require_rng(rng))
    if not predicate["return_value"]:
        detail = {
            "addr": GBA_ANTI_DONG_ZHUO_ROOT_0807EF60_ADDR,
            "year": year,
            "month": month,
            "date_matched": True,
            "triggered": False,
            "predicate": predicate,
        }
        state.gba_last_anti_dong_zhuo_root_0807ef60 = detail
        return detail
    apply = _anti_dong_apply_0807e8c8(state, predicate)
    active_rows = [row for row in apply["participant_rows"]]
    names = "、".join(_force_name(state, int(row["force_id"])) for row in active_rows)
    leader_id = int(predicate["leader_officer_id"])
    visible = _visible(
        state,
        "anti_dong_zhuo_coalition_formed",
        0x0807E8C8,
        f"反董卓联合成立。盟主为{_officer_name(state, leader_id)}；参加势力：{names}。",
        leader_officer_id=leader_id,
        participant_force_ids=tuple(int(row["force_id"]) for row in active_rows),
        dong_force_id=int(apply["dong_force_id"]),
        alliance_months=int(apply["alliance_months"]),
    )
    detail = {
        "addr": GBA_ANTI_DONG_ZHUO_ROOT_0807EF60_ADDR,
        "year": year,
        "month": month,
        "date_matched": True,
        "triggered": True,
        "predicate": predicate,
        "apply": apply,
        "visible_event": visible,
    }
    state.gba_last_anti_dong_zhuo_root_0807ef60 = detail
    return detail


def gba_monthly_special_event_root_0807efdc(
    state: Any,
    rng: Any,
    *,
    choice: Any | None = None,
    successor_choice: Any | None = None,
) -> dict[str, Any]:
    """Execute the fixed monthly tail in exact native call order."""
    _require_rng(rng)
    xu_shu = gba_xu_shu_three_visits_root_0807dc68(state, choice=choice)
    diao_chan = gba_diao_chan_root_0807dcf8(
        state,
        rng,
        choice=choice,
        successor_choice=successor_choice,
    )
    emperor = gba_luoyang_emperor_scan_0807de8c(state, rng, choice=choice)
    coalition = gba_anti_dong_zhuo_root_0807ef60(state, rng)
    detail = {
        "addr": GBA_MONTHLY_SPECIAL_ROOT_0807EFDC_ADDR,
        "year": int(getattr(state, "current_year")),
        "month": int(getattr(state, "current_month")),
        "call_order": GBA_MONTHLY_SPECIAL_CALL_ORDER,
        "calls": (xu_shu, diao_chan, emperor, coalition),
        "refresh": {"addr": GBA_NONWAR_REFRESH_0806E2F0_ADDR, "arg0": 0, "presentation_only": True},
        "control_flow_executable": True,
        "native_call_pending": False,
    }
    state.gba_last_monthly_special_event_root_0807efdc = detail
    history = list(getattr(state, "gba_monthly_special_event_history_0807efdc", []) or [])
    history.append(detail)
    state.gba_monthly_special_event_history_0807efdc = history[-64:]
    return detail


__all__ = [
    "GBA_MONTHLY_SPECIAL_ROOT_0807EFDC_ADDR",
    "GBA_XU_SHU_THREE_VISITS_ROOT_0807DC68_ADDR",
    "GBA_DIAO_CHAN_ROOT_0807DCF8_ADDR",
    "GBA_LUOYANG_EMPEROR_SCAN_0807DE8C_ADDR",
    "GBA_ANTI_DONG_ZHUO_ROOT_0807EF60_ADDR",
    "GBA_MONTHLY_SPECIAL_CALL_ORDER",
    "GBA_DIAO_CHAN_ESCAPE_PROFILE_KEYS_081F7B24",
    "GBA_DIAO_CHAN_CAST_PROFILE_KEYS_081F7B2E",
    "GBA_ANTI_DONG_COALITION_PROFILE_KEYS_081F7B42",
    "GBA_ANTI_DONG_PARTICIPANT_PROFILE_KEYS_081F7B56",
    "GBA_ANTI_DONG_REQUIRED_PROFILE_KEYS_081F7B6C",
    "GBA_ANTI_DONG_ROOT_PROFILE_KEYS_081F7B72",
    "gba_xu_shu_december_0807b7bc",
    "gba_xu_shu_three_visits_root_0807dc68",
    "gba_diao_chan_root_0807dcf8",
    "gba_luoyang_emperor_scan_0807de8c",
    "gba_anti_dong_zhuo_root_0807ef60",
    "gba_monthly_special_event_root_0807efdc",
]
