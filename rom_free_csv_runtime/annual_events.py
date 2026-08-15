"""GBA year-start chain rooted at ``0x0806AA30``.

This module contains only the six ROM-evidenced calls made by the live January
path.  Scheduled officer records and year bytes are read from the tracked CSV
game-data pack; the ROM is never needed by the runtime.
"""

from __future__ import annotations

from typing import Any

try:
    from . import commands
    from . import csv_game_data
    from . import profile_runtime
    from . import quarterly_events as quarterly
    from . import scenario_data
    from . import strategic_ai as sai
except ImportError:
    import commands  # type: ignore
    import csv_game_data  # type: ignore
    import profile_runtime  # type: ignore
    import quarterly_events as quarterly  # type: ignore
    import scenario_data  # type: ignore
    import strategic_ai as sai  # type: ignore


GBA_ANNUAL_ROOT_0806AA30_ADDR = 0x0806AA30
GBA_ANNUAL_PAYROLL_08069AF4_ADDR = 0x08069AF4
GBA_ANNUAL_POPULATION_08069E2C_ADDR = 0x08069E2C
GBA_ANNUAL_SERVICE_COUNTER_08069E94_ADDR = 0x08069E94
GBA_ANNUAL_APPEARANCE_0806A790_ADDR = 0x0806A790
GBA_ANNUAL_LOYALTY_0806A920_ADDR = 0x0806A920
GBA_ANNUAL_PEOPLE_LOYALTY_0806A9D4_ADDR = 0x0806A9D4
GBA_ANNUAL_CALL_ORDER = (
    GBA_ANNUAL_PAYROLL_08069AF4_ADDR,
    GBA_ANNUAL_POPULATION_08069E2C_ADDR,
    GBA_ANNUAL_SERVICE_COUNTER_08069E94_ADDR,
    GBA_ANNUAL_APPEARANCE_0806A790_ADDR,
    GBA_ANNUAL_LOYALTY_0806A920_ADDR,
    GBA_ANNUAL_PEOPLE_LOYALTY_0806A9D4_ADDR,
)
GBA_ANNUAL_RUNTIME_B_TEMPLATE_080D2F84 = (
    scenario_data.GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84
)
GBA_ANNUAL_APPEARANCE_INDEX_OFFSET_02013A80 = 0x580
GBA_ANNUAL_POPULATION_CAP_TABLE_080FA2BC_ADDR = 0x080FA2BC
GBA_ANNUAL_POPULATION_CAP_080FA2CC = 30000


def _require_rng(rng: Any) -> Any:
    if rng is None or not hasattr(rng, "rand"):
        raise ValueError("0x0806AA30 year-start chain requires ROM RNG")
    return rng


def _rand(rng: Any, modulus: int) -> int:
    return int(sai._rng_rand_08071500(_require_rng(rng), int(modulus)))


def _global_raw(state: Any) -> bytearray:
    raw = getattr(state, "gba_global_02013500_raw", b"")
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 0x588:
        raise ValueError("0x0806AA30 requires the full 0x02013500 global runtime mirror")
    return bytearray(raw)


def _global_flags(state: Any) -> int:
    return int.from_bytes(_global_raw(state)[:4], "little")


def _scenario_id(state: Any) -> int:
    value = int(_global_raw(state)[5]) - 1
    if not 0 <= value < 6:
        raise ValueError(f"0x0806A790 invalid scenario selector: {value}")
    return value


def _appearance_index(state: Any) -> int:
    raw = _global_raw(state)
    return int.from_bytes(raw[GBA_ANNUAL_APPEARANCE_INDEX_OFFSET_02013A80:GBA_ANNUAL_APPEARANCE_INDEX_OFFSET_02013A80 + 2], "little")


def _set_appearance_index(state: Any, value: int) -> int:
    raw = _global_raw(state)
    value_u16 = int(value) & 0xFFFF
    raw[GBA_ANNUAL_APPEARANCE_INDEX_OFFSET_02013A80:GBA_ANNUAL_APPEARANCE_INDEX_OFFSET_02013A80 + 2] = value_u16.to_bytes(2, "little")
    state.gba_global_02013500_raw = bytes(raw)
    return value_u16


def _officer(state: Any, officer_id: int) -> Any:
    oid = int(officer_id) & 0xFFFF
    row = state.get_officer(oid)
    if row is None:
        raise ValueError(f"annual officer helper requires materialized officer {oid}")
    return row


def _runtime_a_status(state: Any, officer_id: int) -> int:
    raw = bytes(getattr(_officer(state, officer_id), "gba_runtime_a_raw_record", b""))
    if len(raw) < 0x14:
        raise ValueError(f"annual officer {int(officer_id)} lacks runtime-A record")
    return int.from_bytes(raw[0x10:0x12], "little")


def _runtime_b(state: Any, officer_id: int) -> bytes:
    raw = bytes(getattr(_officer(state, officer_id), "gba_runtime_b_raw_record", b""))
    if len(raw) < 0x1C:
        raise ValueError(f"annual officer {int(officer_id)} lacks runtime-B record")
    return raw[:0x1C]


def _runtime_b_byte0(state: Any, officer_id: int) -> int:
    return int(_runtime_b(state, officer_id)[0]) & 0xFF


def _runtime_b_byte2_set_080071a4(state: Any, officer_id: int, value: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    officer, raw = sai._officer_runtime_b_raw_buffer_for_write_0800680c(state, oid)
    before = int(raw[0x02]) & 0xFF
    raw[0x02] = int(value) & 0xFF
    data = sai._store_officer_runtime_b_raw_0800680c(officer, raw)
    sai._store_officer_runtime_b_table_slice_020159c8(state, oid, data)
    return {"addr": 0x080071A4, "officer_id": oid, "before": before, "after": int(raw[0x02])}


def _set_type_08007210(state: Any, officer_id: int, value: int) -> dict[str, Any]:
    return sai._set_officer_type_low_nibble_08007210(state, int(officer_id), int(value))


def _set_runtime_a_mask(state: Any, officer_id: int, mask: int, value: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    officer, pointer_id, raw = sai._officer_runtime_a_raw_buffer_for_write_080067c4(state, oid)
    before = int.from_bytes(raw[0x10:0x12], "little")
    shift = (int(mask) & -int(mask)).bit_length() - 1
    after = (before & (~int(mask) & 0xFFFF)) | ((int(value) << shift) & int(mask))
    raw[0x10:0x12] = int(after).to_bytes(2, "little")
    sai._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
    return {"officer_id": oid, "mask": int(mask) & 0xFFFF, "before": before, "after": after}


def _profile_record(state: Any, officer_id: int) -> bytes:
    raw = bytes(sai._raw_profile_record(_officer(state, officer_id)))
    if len(raw) < 0x24:
        raise ValueError(f"annual officer {int(officer_id)} lacks profile record")
    return raw[:0x24]


def _profile_key(state: Any, officer_id: int) -> int:
    return int.from_bytes(_profile_record(state, officer_id)[0x14:0x16], "little")


def _profile_link(state: Any, officer_id: int) -> int:
    return int.from_bytes(_profile_record(state, officer_id)[0x16:0x18], "little")


def _find_profile_key_0800a500(state: Any, value: int) -> int:
    wanted = int(value) & 0xFFFF
    for officer_id in range(1, 401):
        if sai._officer_summary_excluded_08007cbc(state, officer_id):
            continue
        if _profile_key(state, officer_id) == wanted:
            return officer_id
    return 0xFFFF


def _first_dead_slot_0800a574(state: Any) -> int:
    for officer_id in range(1, 401):
        if sai._officer_status_low_nibble_080071e0(state, officer_id) == 7:
            return officer_id
    return 0xFFFF


def _force_head_id(state: Any, force_id: int) -> int:
    force = state.get_force(int(force_id) & 0xFF)
    if force is None:
        return 0xFFFF
    return int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF


def _officer_owner(state: Any, officer_id: int) -> int:
    return int(sai._officer_owner_force_08006f48(state, int(officer_id))) & 0xFF


def _officer_city(state: Any, officer_id: int) -> int:
    return int(sai._officer_city_lane_08006dc8(_officer(state, officer_id))) & 0xFF


def _officer_human_08009070(state: Any, officer_id: int) -> bool:
    owner = _officer_owner(state, officer_id)
    return owner != 0xFF and bool(commands.gba_force_human_by_id_080615d0(state, owner))


def _sync_force_officer_membership(state: Any, officer_id: int) -> None:
    oid = int(officer_id) & 0xFFFF
    owner = _officer_owner(state, oid)
    category = sai._officer_status_low_nibble_080071e0(state, oid)
    for force in tuple(getattr(state, "forces", ()) or ()):
        members = [int(value) for value in list(getattr(force, "officers", []) or []) if int(value) != oid]
        if int(getattr(force, "id", -1)) == owner and 0 <= category <= 4:
            members.append(oid)
        force.officers = list(dict.fromkeys(members))


def _insert_generic_chain(
    state: Any,
    officer_id: int,
    head_storage: bytearray,
    head_offset: int,
    *,
    city_ids: tuple[int, ...],
) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
    runtime_b = sai._officer_runtime_b_table_raw_for_write_020159c8(state)
    trace = scenario_data._insert_officer_into_city_chain_080092fc(
        head_storage,
        runtime_a,
        runtime_b,
        int(head_offset),
        oid,
        force_head_08009040=bool(sai._force_head_officer_08009040(state, _officer(state, oid))),
    )
    changed = [oid]
    tail = int(trace.get("tail_before", 0xFFFF)) & 0xFFFF
    if tail != 0xFFFF:
        changed.append(tail)
    city_table = head_storage if len(head_storage) == sai.GBA_CITY_RUNTIME_TABLE_SIZE else sai._city_runtime_table_raw_for_write_02018588(state)
    sai._commit_relocate_tables_0800a0bc(
        state,
        city_table,
        runtime_a,
        runtime_b,
        city_ids=city_ids,
        officer_ids=tuple(changed),
    )
    return trace


def _insert_frontier_chain_08009cd0(state: Any, officer_id: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    city_id = _officer_city(state, oid)
    city_table = sai._city_runtime_table_raw_for_write_02018588(state)
    head_offset = sai._city_runtime_table_offset_080a8188(city_id) + 0x0A
    trace = _insert_generic_chain(state, oid, city_table, head_offset, city_ids=(city_id,))
    clear = _set_runtime_a_mask(state, oid, 0x0800, 0)
    return {"addr": 0x08009CD0, "city_id": city_id, "insert_080092fc": trace, "clear_08007a70": clear}


def _insert_force_chain_08009d14(state: Any, force_id: int, officer_id: int) -> dict[str, Any]:
    fid = int(force_id) & 0xFF
    oid = int(officer_id) & 0xFFFF
    force = state.get_force(fid)
    if force is None:
        raise ValueError(f"0x08009D14 requires force {fid}")
    force_raw = bytearray(bytes(getattr(force, "gba_runtime_raw_record", b"")))
    if len(force_raw) < 0x38:
        raise ValueError(f"0x08009D14 force {fid} lacks runtime record")
    head = bytearray(force_raw[:2])
    trace = _insert_generic_chain(state, oid, head, 0, city_ids=())
    head_after = int.from_bytes(head, "little")
    if head_after != int.from_bytes(force_raw[:2], "little"):
        sai._set_force_head_officer_080609e4(force, head_after)
    target_head = _force_head_id(state, fid)
    target_city = _officer_city(state, target_head)
    lane = sai.gba_officer_city_lane_set_surface_08006dfc(state, oid, target_city)
    return {"addr": 0x08009D14, "force_id": fid, "insert_080092fc": trace, "lane_08006dfc": lane}


def _insert_slot6_08009bbc(state: Any, city_id: int, officer_id: int) -> dict[str, Any]:
    cid = int(city_id) & 0xFF
    table_city_id = cid if cid <= 0x2A else 0
    oid = int(officer_id) & 0xFFFF
    city_table = sai._city_runtime_table_raw_for_write_02018588(state)
    head_offset = sai._city_runtime_table_offset_080a8188(cid) + 0x06
    insert = _insert_generic_chain(state, oid, city_table, head_offset, city_ids=(table_city_id,))
    type_trace = _set_type_08007210(state, oid, 6)
    owner_trace = sai.gba_officer_owner_force_set_surface_08006f7c(state, oid, 0xFF)
    _sync_force_officer_membership(state, oid)
    return {
        "addr": 0x08009BBC,
        "city_id": cid,
        "table_city_id_080a8188": table_city_id,
        "insert_080092fc": insert,
        "type_08007210": type_trace,
        "owner_08006f7c": owner_trace,
    }


def _random_free_officer_08069f28(state: Any, rng: Any, officer_id: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    city_id = _rand(rng, 43)
    type_trace = _set_type_08007210(state, oid, 6)
    lane_trace = None
    if _global_flags(state) & 0x10:
        lane_trace = sai.gba_officer_city_lane_set_surface_08006dfc(state, oid, city_id)
    effective_city = _officer_city(state, oid)
    insert = _insert_slot6_08009bbc(state, effective_city, oid)
    return {
        "addr": 0x08069F28,
        "officer_id": oid,
        "random_city_id": city_id,
        "random_setup_flag_0x10": bool(_global_flags(state) & 0x10),
        "type_08007210": type_trace,
        "lane_08006dfc": lane_trace,
        "effective_city_id": effective_city,
        "insert_08009bbc": insert,
    }


def _insert_activated_officer_08069f8c(state: Any, rng: Any, source_id: int, target_id: int) -> dict[str, Any]:
    source = int(source_id) & 0xFFFF
    target = int(target_id) & 0xFFFF
    target_city = _officer_city(state, target)
    target_owner = _officer_owner(state, target)
    type_trace = _set_type_08007210(state, source, 4)
    lane_trace = sai.gba_officer_city_lane_set_surface_08006dfc(state, source, target_city)
    status = _runtime_a_status(state, source)
    if status & 0x0080:
        insertion = _insert_frontier_chain_08009cd0(state, source)
        insertion_branch = "frontier_08009cd0"
    else:
        force = state.get_force(target_owner)
        if force is not None and sai._force_status_gate_08061604(force):
            insertion = _insert_force_chain_08009d14(state, target_owner, source)
            insertion_branch = "wandering_force_08009d14"
        else:
            insertion = sai.gba_recruit_relocate_city_insert_surface_08009924(state, target_city, source)
            insertion_branch = "owned_city_08009924"
    byte0 = sai.gba_officer_runtime_b_byte0_set_surface_080070d4(state, source, 1)
    loyalty_value = _rand(rng, 6) + 95
    loyalty = sai.gba_officer_loyalty_set_surface_08006fec(state, source, loyalty_value)
    owner = sai.gba_officer_owner_force_set_surface_08006f7c(state, source, target_owner)
    _sync_force_officer_membership(state, source)
    visible: list[dict[str, Any]] = []
    if _officer_human_08009070(state, target):
        parent_name = quarterly._format_reference_text(478) if _profile_key(state, source) == 0x003F else quarterly._officer_name(state, _find_profile_key_0800a500(state, _profile_link(state, source)))
        first = quarterly._format_reference_text(
            1396,
            quarterly._force_name(state, target_owner),
            parent_name,
            quarterly._officer_name(state, source),
        )
        visible.append(quarterly._visible(
            state,
            "annual_officer_adulthood",
            0x0806A0F4,
            message=first,
            text_ids=(1396,),
            force_id=target_owner,
            officer_id=source,
            parent_name=parent_name,
        ))
        second = quarterly._format_reference_text(1397, quarterly._officer_name(state, source), quarterly._city_name(state.get_city(_officer_city(state, source))))
        visible.append(quarterly._visible(
            state,
            "annual_officer_joined",
            0x0806A12C,
            message=second,
            text_ids=(1397,),
            force_id=target_owner,
            city=state.get_city(_officer_city(state, source)),
            officer_id=source,
        ))
    return {
        "addr": 0x08069F8C,
        "source_officer_id": source,
        "target_officer_id": target,
        "target_city_id": target_city,
        "target_force_id": target_owner,
        "type_08007210": type_trace,
        "lane_08006dfc": lane_trace,
        "insertion_branch": insertion_branch,
        "insertion": insertion,
        "byte0_080070d4": byte0,
        "loyalty_roll": loyalty_value,
        "loyalty_08006fec": loyalty,
        "owner_08006f7c": owner,
        "visible_events": tuple(visible),
    }


def _randomize_officer_fields_0806a144(state: Any, rng: Any, officer_id: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    values = {
        "runtime_10_0070": _rand(rng, 5) + 3,
        "profile_18": _rand(rng, 150),
        "profile_1a_f000": _rand(rng, 16),
        "profile_1a_0f00": _rand(rng, 16),
        "profile_1c_0038": _rand(rng, 8),
        "profile_1c_01c0": _rand(rng, 8),
        "profile_1c_0e00": _rand(rng, 8),
    }
    runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
    scenario_data._set_runtime_a_table_word_mask(runtime_a, oid, 0x10, 0x0070, values["runtime_10_0070"])
    state.gba_officer_runtime_a_table_raw = bytes(runtime_a)
    sai._sync_officer_runtime_a_record_from_table_080067c4(state, oid, runtime_a)
    profile_index = scenario_data._runtime_a_table_profile_index(runtime_a, oid)
    profile_written = profile_index > 0x01CD
    if profile_written:
        profile_table = bytearray(bytes(getattr(state, "gba_profile_table_raw", b"")))
        custom_table = bytearray(bytes(getattr(state, "gba_custom_profile_table_raw", b"")))
        if len(profile_table) != profile_runtime.GBA_PROFILE_ROM_COUNT * profile_runtime.GBA_PROFILE_STRIDE:
            raise ValueError("0x0806A144 requires the ROM profile-table mirror")
        if len(custom_table) != profile_runtime.GBA_CUSTOM_PROFILE_TABLE_SIZE:
            raise ValueError("0x0806A144 requires the custom profile-table mirror")
        scenario_data._set_profile_table_u8(profile_table, custom_table, profile_index, 0x18, values["profile_18"])
        scenario_data._set_profile_table_word_mask(profile_table, custom_table, profile_index, 0x1A, 0xF000, values["profile_1a_f000"])
        scenario_data._set_profile_table_word_mask(profile_table, custom_table, profile_index, 0x1A, 0x0F00, values["profile_1a_0f00"])
        scenario_data._set_profile_table_word_mask(profile_table, custom_table, profile_index, 0x1C, 0x0038, values["profile_1c_0038"])
        scenario_data._set_profile_table_word_mask(profile_table, custom_table, profile_index, 0x1C, 0x01C0, values["profile_1c_01c0"])
        scenario_data._set_profile_table_word_mask(profile_table, custom_table, profile_index, 0x1C, 0x0E00, values["profile_1c_0e00"])
        state.gba_profile_table_raw = bytes(profile_table)
        state.gba_custom_profile_table_raw = bytes(custom_table)
        scenario_data._sync_materialized_officers_from_setup_tables(state, runtime_a, profile_table, custom_table)
    return {"addr": 0x0806A144, "officer_id": oid, "profile_index": profile_index, "profile_written": profile_written, **values}


def _related_target_or_free(state: Any, related_id: int) -> tuple[str, int]:
    related = int(related_id) & 0xFFFF
    if related == 0xFFFF:
        return "missing", 0xFFFF
    if _runtime_b(state, related)[0x08] & 0x08:
        force_id = int(_runtime_b(state, related)[0x01]) & 0xFF
        return "strategy_force", _force_head_id(state, force_id)
    category = sai._officer_status_low_nibble_080071e0(state, related)
    if category in (5, 6):
        return "free", 0xFFFF
    if _runtime_a_status(state, related) & 0x0200:
        owner = _officer_owner(state, related)
        return ("free", 0xFFFF) if owner == 0xFF else ("captured_owner", _force_head_id(state, owner))
    owner = _officer_owner(state, related)
    force = state.get_force(owner) if owner != 0xFF else None
    if force is not None and sai._force_status_gate_08061604(force):
        return "wandering_owner", _force_head_id(state, owner)
    return "related", related


def _target_is_rejected_0800(state: Any, target_id: int) -> bool:
    return int(target_id) == 0xFFFF or bool(_runtime_a_status(state, target_id) & 0x0800)


def _activate_hidden_officer_0806a1e8(state: Any, rng: Any, officer_id: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    if sai._officer_status_low_nibble_080071e0(state, oid) != 8:
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "category_skip", "return_value": 0}
    age = quarterly._age_08008a30(state, _officer(state, oid))
    if age <= 14:
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "age_skip", "age": age, "return_value": 0}
    if _first_dead_slot_0800a574(state) == 0xFFFF:
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "no_dead_slot", "age": age, "return_value": 0}
    link = _profile_link(state, oid)
    if _global_flags(state) & 0x10:
        free = _random_free_officer_08069f28(state, rng, oid)
        randomize = _randomize_officer_fields_0806a144(state, rng, oid)
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "random_setup_free", "free": free, "randomize": randomize, "return_value": 1}
    if link == 0xFFFF:
        free = _random_free_officer_08069f28(state, rng, oid)
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "no_link_free", "free": free, "return_value": 1}
    related = _find_profile_key_0800a500(state, link)
    if related == 0xFFFF or sai._officer_status_low_nibble_080071e0(state, related) == 7:
        free = _random_free_officer_08069f28(state, rng, oid)
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "missing_or_dead_related_free", "related_id": related, "free": free, "return_value": 1}
    branch, target = _related_target_or_free(state, related)
    if branch == "free":
        free = _random_free_officer_08069f28(state, rng, oid)
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "related_free", "related_id": related, "free": free, "return_value": 1}
    if branch in ("strategy_force", "captured_owner") and _target_is_rejected_0800(state, target):
        return {"addr": 0x0806A1E8, "officer_id": oid, "branch": f"{branch}_target_0800", "related_id": related, "target_id": target, "return_value": 0}
    if branch == "related":
        city = state.get_city(_officer_city(state, related))
        if (_runtime_a_status(state, related) & 0x0800) or city is None or commands.gba_city_blocked_test_080aa790(city):
            return {"addr": 0x0806A1E8, "officer_id": oid, "branch": "related_unavailable", "related_id": related, "return_value": 0}
    insert = _insert_activated_officer_08069f8c(state, rng, oid, target)
    return {"addr": 0x0806A1E8, "officer_id": oid, "branch": branch, "related_id": related, "target_id": target, "insert": insert, "return_value": 1}


def _place_scheduled_officer_0806a47c(state: Any, rng: Any, officer_id: int) -> dict[str, Any]:
    oid = int(officer_id) & 0xFFFF
    link = _profile_link(state, oid)
    if _runtime_a_status(state, oid) & 0x0080:
        owner = _officer_owner(state, oid)
        target = _force_head_id(state, owner)
        insert = _insert_activated_officer_08069f8c(state, rng, oid, target)
        return {"addr": 0x0806A47C, "officer_id": oid, "branch": "status_0080", "insert": insert, "return_value": 1}
    if link == 0xFFFF:
        free = _random_free_officer_08069f28(state, rng, oid)
        return {"addr": 0x0806A47C, "officer_id": oid, "branch": "no_link_free", "free": free, "return_value": 1}
    if (_global_flags(state) & 0x10) and sai._officer_status_low_nibble_080071e0(state, oid) != 8:
        free = _random_free_officer_08069f28(state, rng, oid)
        randomize = _randomize_officer_fields_0806a144(state, rng, oid)
        return {"addr": 0x0806A47C, "officer_id": oid, "branch": "random_setup_free", "free": free, "randomize": randomize, "return_value": 1}
    related = _find_profile_key_0800a500(state, link)
    if related == 0xFFFF and _profile_key(state, oid) == 0x003F:
        related = _find_profile_key_0800a500(state, 0x003E)
    if related == 0xFFFF:
        free = _random_free_officer_08069f28(state, rng, oid)
        return {"addr": 0x0806A47C, "officer_id": oid, "branch": "missing_related_free", "free": free, "return_value": 1}
    branch, target = _related_target_or_free(state, related)
    if branch == "free":
        free = _random_free_officer_08069f28(state, rng, oid)
        return {"addr": 0x0806A47C, "officer_id": oid, "branch": "related_free", "related_id": related, "free": free, "return_value": 1}
    if branch in ("strategy_force", "captured_owner") and _target_is_rejected_0800(state, target):
        return {"addr": 0x0806A47C, "officer_id": oid, "branch": f"{branch}_target_0800", "related_id": related, "target_id": target, "return_value": 0}
    if branch == "related":
        city = state.get_city(_officer_city(state, related))
        if (_runtime_a_status(state, related) & 0x0800) or city is None or commands.gba_city_blocked_test_080aa790(city):
            return {"addr": 0x0806A47C, "officer_id": oid, "branch": "related_unavailable", "related_id": related, "return_value": 0}
    insert = _insert_activated_officer_08069f8c(state, rng, oid, target)
    return {"addr": 0x0806A47C, "officer_id": oid, "branch": branch, "related_id": related, "target_id": target, "insert": insert, "return_value": 1}


def gba_annual_payroll_08069af4(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    rows: list[dict[str, Any]] = []
    for city in quarterly._cities(state):
        if commands.gba_city_invalid_test_080aa7c8(city):
            continue
        city_id = int(getattr(city, "id"))
        metric = int(commands.gba_city_report_metric_a_080ab3d4(state, city_id)) & 0xFFFF
        if commands.gba_city_blocked_test_080aa790(city):
            add = sai.gba_city_gold_add_surface_080a85c4(state, city_id, metric)
            rows.append({"city_id": city_id, "branch": "blocked_income_only", "metric": metric, "gold_add_080a85c4": add})
            continue
        gold_before = int(commands.gba_city_gold_080a8564(city)) & 0xFFFF
        available = gold_before + metric
        required = int(commands.gba_city_report_metric_c_080ab640(state, city_id)) & 0xFFFF
        if required <= available:
            remaining = available - required
            cap = int(commands.gba_city_report_default_value_080aad4c(0x10)) & 0xFFFF
            after = quarterly._set_u16(state, city, 0x12, min(remaining, cap))
            rows.append({"city_id": city_id, "branch": "sufficient", "metric": metric, "required": required, "available": available, "cap": cap, "gold_before": gold_before, "gold_after": after})
            continue
        deficit = required - available
        quarterly._set_u16(state, city, 0x12, 0)
        owner = int(commands.gba_city_owner_force_080a8960(state, city_id)) & 0xFF
        visible: list[dict[str, Any]] = []
        if commands.gba_city_human_080abc04(state, city):
            message = quarterly._format_reference_text(1395, quarterly._force_name(state, owner), quarterly._city_name(city), quarterly._format_reference_text(1306))
            visible.append(quarterly._visible(state, "annual_payroll_shortage", 0x08069C38, message=message, text_ids=(1395, 1306), city=city, deficit=deficit))
        soldiers_before = int(commands.gba_city_soldiers_080a8724(city)) & 0xFFFF
        soldiers = sai.gba_city_soldiers_sub_surface_080a8850(state, city_id, deficit // 10)
        ruler_id = _force_head_id(state, owner)
        ruler = _officer(state, ruler_id)
        force_head_seen = 0
        officer_rows: list[dict[str, Any]] = []
        for officer_id in sai._strict_city_owned_officer_ids_080a827c(state, city_id):
            current = _officer(state, officer_id)
            is_head = bool(sai._force_head_officer_08009040(state, current))
            loyalty_trace = None
            desert = False
            escape = None
            distance = None
            raw_delta = None
            delta = None
            if is_head:
                force_head_seen += 1
            else:
                distance = int(sai._officer_profile_distance_080090ac(state, ruler, current)) & 0xFF
                quotient = deficit // 100
                threshold = 10 - (distance >> 3)
                raw_delta = quotient - 10 + (distance >> 3) if quotient > threshold else 1
                delta = max(raw_delta - 10, 0)
                loyalty_trace = quarterly._officer_loyalty_sub_08007070(state, officer_id, delta)
                loyalty_after = sai._officer_runtime_a_loyalty_08006fc8_state(state, officer_id)
                desert = force_head_seen != 0 and loyalty_after <= 30 and bool(sai._rand_chance_08071468(rng, 20))
                if desert:
                    if _officer_human_08009070(state, officer_id):
                        visible.append(quarterly._visible(state, "annual_officer_desertion", 0x08069DD8, message=quarterly._officer_desertion_message(quarterly._officer_name(state, officer_id)), text_ids=(1315, 1309), city=city, officer_id=officer_id))
                    escape = sai._officer_escape_surface_08009e44(state, officer_id, city_id)
                    _sync_force_officer_membership(state, officer_id)
            officer_rows.append({
                "officer_id": officer_id,
                "force_head_08009040": is_head,
                "force_head_seen": force_head_seen,
                "distance_080090ac": distance,
                "raw_delta": raw_delta,
                "delta_08071194": delta,
                "loyalty_08007070": loyalty_trace,
                "desert": desert,
                "escape_08009e44": escape,
            })
        rows.append({"city_id": city_id, "branch": "shortage", "metric": metric, "required": required, "available": available, "deficit": deficit, "gold_before": gold_before, "soldiers_before": soldiers_before, "soldiers_080a8850": soldiers, "officers": tuple(officer_rows), "visible_events": tuple(visible)})
    return {"addr": GBA_ANNUAL_PAYROLL_08069AF4_ADDR, "cities": tuple(rows)}


def gba_annual_population_08069e2c(state: Any, rng: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    cap = GBA_ANNUAL_POPULATION_CAP_080FA2CC
    for city in quarterly._cities(state):
        before = quarterly._u16(city, 0x10)
        rate = _rand(rng, 3) + 2
        delta = (before * rate) // 100
        after = quarterly._set_u16(state, city, 0x10, min(before + delta, cap))
        rows.append({"city_id": int(getattr(city, "id")), "population_before": before, "rate": rate, "delta_0807104c": delta, "cap": cap, "population_after": after})
    return {"addr": GBA_ANNUAL_POPULATION_08069E2C_ADDR, "cities": tuple(rows)}


def gba_annual_service_counter_08069e94(state: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for officer_id in range(1, 401):
        category = sai._officer_status_low_nibble_080071e0(state, officer_id)
        status = _runtime_a_status(state, officer_id)
        if category in (7, 8) or (status & 0x0200) or not 1 <= category <= 4:
            continue
        before = _runtime_b_byte0(state, officer_id)
        if before > 99:
            continue
        byte0 = sai.gba_officer_runtime_b_byte0_set_surface_080070d4(state, officer_id, before + 1)
        byte2 = None
        if int.from_bytes(_runtime_b(state, officer_id)[0x08:0x0A], "little") & 0x0008:
            before2 = int(_runtime_b(state, officer_id)[0x02]) & 0xFF
            byte2 = _runtime_b_byte2_set_080071a4(state, officer_id, before2 + 1)
        rows.append({"officer_id": officer_id, "category": category, "byte0_080070d4": byte0, "byte2_080071a4": byte2})
    return {"addr": GBA_ANNUAL_SERVICE_COUNTER_08069E94_ADDR, "officers": tuple(rows)}


def gba_annual_appearance_0806a790(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    state.gba_work_020101b4 = 0
    hidden_rows: list[dict[str, Any]] = []
    if _global_flags(state) & 0x00080000:
        for officer_id in range(1, 401):
            row = _activate_hidden_officer_0806a1e8(state, rng, officer_id)
            if int(row.get("return_value", 0)) or str(row.get("branch", "")) != "category_skip":
                hidden_rows.append(row)
    scenario_id = _scenario_id(state)
    records, years = csv_game_data.read_annual_appearance_tables(scenario_id)
    count = int(csv_game_data.ANNUAL_APPEARANCE_COUNTS[scenario_id])
    scheduled_rows: list[dict[str, Any]] = []
    while True:
        index = _appearance_index(state)
        if index == count:
            stop = "table_complete"
            break
        if index > count:
            raise ValueError(f"0x0806A790 appearance index {index} exceeds scenario count {count}")
        due_year = int(years[index]) + 100
        if due_year > int(getattr(state, "current_year")):
            stop = "future_year"
            break
        slot = _first_dead_slot_0800a574(state)
        if slot == 0xFFFF:
            stop = "no_dead_slot"
            break
        start = index * 0x14
        record = records[start:start + 0x14]
        runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
        runtime_a[(slot - 1) * 0x14:slot * 0x14] = record
        runtime_b = sai._officer_runtime_b_table_raw_for_write_020159c8(state)
        runtime_b[(slot - 1) * 0x1C:slot * 0x1C] = GBA_ANNUAL_RUNTIME_B_TEMPLATE_080D2F84
        city_table = sai._city_runtime_table_raw_for_write_02018588(state)
        sai._commit_relocate_tables_0800a0bc(state, city_table, runtime_a, runtime_b, city_ids=(), officer_ids=(slot,))
        _officer(state, slot).is_alive = True
        profile_table = bytes(getattr(state, "gba_profile_table_raw", b""))
        custom_table = bytes(getattr(state, "gba_custom_profile_table_raw", b""))
        scenario_data._sync_materialized_officers_from_setup_tables(state, runtime_a, profile_table, custom_table, runtime_b)
        owner = _officer_owner(state, slot)
        summary_add = None
        if owner != 0xFF:
            summary_add = sai._force_summary_add_officer_count_08061738(state, owner, 1)
        placement = _place_scheduled_officer_0806a47c(state, rng, slot)
        if int(placement.get("return_value", 0)) == 0:
            reset = _set_type_08007210(state, slot, 7)
            _officer(state, slot).is_alive = False
            scheduled_rows.append({"index": index, "due_year": due_year, "slot": slot, "owner": owner, "summary_add_08061738": summary_add, "placement": placement, "reset_type_7": reset, "index_after": index})
            stop = "placement_failed"
            break
        new_index = _set_appearance_index(state, index + 1)
        _sync_force_officer_membership(state, slot)
        scheduled_rows.append({"index": index, "due_year": due_year, "slot": slot, "owner": owner, "summary_add_08061738": summary_add, "placement": placement, "index_after": new_index})
    return {
        "addr": GBA_ANNUAL_APPEARANCE_0806A790_ADDR,
        "scenario_id": scenario_id,
        "count": count,
        "hidden_activation_enabled": bool(_global_flags(state) & 0x00080000),
        "hidden_rows": tuple(hidden_rows),
        "scheduled_rows": tuple(scheduled_rows),
        "appearance_index_after": _appearance_index(state),
        "stop_branch": stop,
    }


def gba_annual_loyalty_0806a920(state: Any, rng: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for officer_id in range(1, 401):
        category = sai._officer_status_low_nibble_080071e0(state, officer_id)
        status = _runtime_a_status(state, officer_id)
        if category in (7, 8) or (status & 0x0200) or not 1 <= category <= 4:
            continue
        counter = _runtime_b_byte0(state, officer_id)
        if counter % 3 != 0:
            continue
        amount = _rand(rng, 2) + 1
        loyalty = sai.gba_officer_loyalty_add_surface_08007028(state, officer_id, amount)
        rows.append({"officer_id": officer_id, "counter": counter, "amount": amount, "loyalty_08007028": loyalty})
    return {"addr": GBA_ANNUAL_LOYALTY_0806A920_ADDR, "officers": tuple(rows)}


def gba_annual_people_loyalty_0806a9d4(state: Any, rng: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for city in quarterly._cities(state):
        if commands.gba_city_invalid_test_080aa7c8(city):
            continue
        city_id = int(getattr(city, "id"))
        before = quarterly._u8(city, 0x1E)
        amount = _rand(rng, 2) + 1
        after = quarterly._set_u8(state, city, 0x1E, min(before + amount, 100))
        flags_before = bytes(getattr(state, "gba_city_flag_table_0201c44c_raw", b""))
        sai._clear_city_flags_080ab080(state, city_id, 0x0011)
        flags_after = bytes(getattr(state, "gba_city_flag_table_0201c44c_raw", b""))
        rows.append({"city_id": city_id, "before": before, "amount": amount, "after": after, "report_flag_clear_080ab080": 0x0011, "flag_table_changed": flags_before != flags_after})
    return {"addr": GBA_ANNUAL_PEOPLE_LOYALTY_0806A9D4_ADDR, "cities": tuple(rows)}


def gba_annual_root_0806aa30(state: Any, rng: Any) -> dict[str, Any]:
    """Execute the native January order without any SFC annual fallback."""
    _require_rng(rng)
    if int(getattr(state, "current_month")) != 1:
        raise ValueError(f"0x0806AA30 called outside January: month={getattr(state, 'current_month', '?')}")
    calls = (
        gba_annual_payroll_08069af4(state, rng),
        gba_annual_population_08069e2c(state, rng),
        gba_annual_service_counter_08069e94(state),
        gba_annual_appearance_0806a790(state, rng),
        gba_annual_loyalty_0806a920(state, rng),
        gba_annual_people_loyalty_0806a9d4(state, rng),
    )
    detail = {
        "addr": GBA_ANNUAL_ROOT_0806AA30_ADDR,
        "year": int(getattr(state, "current_year")),
        "month": 1,
        "call_order": tuple(int(row["addr"]) for row in calls),
        "calls": calls,
        "control_flow_executable": True,
        "native_call_pending": False,
    }
    state.gba_last_annual_root_0806aa30 = detail
    history = list(getattr(state, "gba_annual_root_history_0806aa30", []) or [])
    history.append(detail)
    state.gba_annual_root_history_0806aa30 = history[-32:]
    return detail


__all__ = [
    "GBA_ANNUAL_ROOT_0806AA30_ADDR",
    "GBA_ANNUAL_CALL_ORDER",
    "GBA_ANNUAL_RUNTIME_B_TEMPLATE_080D2F84",
    "GBA_ANNUAL_POPULATION_CAP_TABLE_080FA2BC_ADDR",
    "GBA_ANNUAL_POPULATION_CAP_080FA2CC",
    "gba_annual_payroll_08069af4",
    "gba_annual_population_08069e2c",
    "gba_annual_service_counter_08069e94",
    "gba_annual_appearance_0806a790",
    "gba_annual_loyalty_0806a920",
    "gba_annual_people_loyalty_0806a9d4",
    "gba_annual_root_0806aa30",
]
