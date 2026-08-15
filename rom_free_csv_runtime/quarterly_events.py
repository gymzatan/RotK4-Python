"""GBA quarterly event chain rooted at 0x08069A9C.

Only ROM-evidenced integer formulas and call order live here.  All callers must
provide the ROM RNG object because the number and order of calls are state.
"""

from __future__ import annotations

from typing import Any, Iterable

try:
    from . import commands
    from . import localization
    from . import scenario_data
    from . import strategic_ai as sai
    from .battle_loop import _battle_lightning_wound_setter_08007d8c
except ImportError:
    import commands  # type: ignore
    import localization  # type: ignore
    import scenario_data  # type: ignore
    import strategic_ai as sai  # type: ignore
    from battle_loop import _battle_lightning_wound_setter_08007d8c  # type: ignore


GBA_QUARTERLY_EVENT_ROOT_ADDR = 0x08069A9C
GBA_EPIDEMIC_CHANCE_TABLE_081F6A22 = (10, 15, 15, 25)
GBA_LOCUST_RESOURCE_FACTOR_TABLE_081F6A2A = (85, 80, 75)
GBA_LOCUST_CHANCE_TABLE_081F6B0C = (15, 20, 30, 0)
GBA_FLOOD_REGION_TABLE_081F6B4C = (
    (3, 10, 11, 12, 13, 14, 15),
    (2, 4, 5, 6, 7, 8, 9),
    (24, 37, 38, 39, 40, 41, 42),
    (21, 22, 23, 25, 26),
    (32, 33, 34, 35, 36),
    (16, 17, 18, 19, 20, 31),
    (27, 28, 29, 30),
    (0, 1),
)
GBA_FLOOD_REGION_NAME_TEXT_IDS = (469, 470, 471, 472, 473, 474, None, 475)
GBA_FLOOD_REGION_SIX_NAME = {
    "ja": "湘・渴水",
    "chs": "湘水·渴水",
    "cht": "湘水·渴水",
    "en": "Xiang & Ke Rivers",
}


def _require_rng(rng: Any) -> Any:
    if rng is None or not hasattr(rng, "rand"):
        raise ValueError("0x08069A9C quarterly event chain requires ROM RNG")
    return rng


def _cities(state: Any) -> tuple[Any, ...]:
    rows = tuple(sorted(tuple(getattr(state, "cities", ()) or ()), key=lambda city: int(getattr(city, "id", -1))))
    if len(rows) < 43 or any(int(getattr(city, "id", -1)) != index for index, city in enumerate(rows[:43])):
        raise ValueError("0x08069A9C requires materialized city ids 0..42")
    return rows[:43]


def _raw(city: Any) -> bytearray:
    data = getattr(city, "gba_runtime_raw_record", b"")
    if isinstance(data, memoryview):
        data = data.tobytes()
    if not isinstance(data, (bytes, bytearray)) or len(data) < 0x5A:
        raise ValueError(f"city {getattr(city, 'id', '?')} lacks full GBA runtime record")
    return bytearray(data)


def _commit_city(state: Any, city: Any, raw: bytearray) -> None:
    sai._store_city_runtime_raw_080a8188(state, city, raw)
    sai._sync_city_runtime_object_to_table_080a8188(state, int(getattr(city, "id")))


def _u8(city: Any, offset: int) -> int:
    return int(_raw(city)[int(offset)]) & 0xFF


def _u16(city: Any, offset: int) -> int:
    raw = _raw(city)
    return (int(raw[int(offset)]) | (int(raw[int(offset) + 1]) << 8)) & 0xFFFF


def _set_u8(state: Any, city: Any, offset: int, value: int) -> int:
    raw = _raw(city)
    raw[int(offset)] = int(value) & 0xFF
    _commit_city(state, city, raw)
    return int(raw[int(offset)])


def _set_u16(state: Any, city: Any, offset: int, value: int) -> int:
    raw = _raw(city)
    value_u16 = max(0, min(0xFFFF, int(value)))
    raw[int(offset)] = value_u16 & 0xFF
    raw[int(offset) + 1] = (value_u16 >> 8) & 0xFF
    _commit_city(state, city, raw)
    return value_u16


def _flags(city: Any) -> int:
    return _u16(city, 0x56)


def _set_flag(state: Any, city: Any, mask: int) -> None:
    sai.gba_city_flags56_or_surface_080aa558(state, int(getattr(city, "id")), int(mask))


def _clear_flag(state: Any, city: Any, mask: int) -> None:
    sai.gba_city_flags56_clear_surface_080aa5a4(state, int(getattr(city, "id")), int(mask))


def _owned(city: Any) -> bool:
    return _u8(city, 0x18) != 0xFF


def _blocked(city: Any) -> bool:
    return bool(sai._city_blocked_080aa790(city))


def _human_owner(state: Any, city: Any) -> bool:
    owner = _u8(city, 0x18)
    return owner != 0xFF and bool(commands.gba_force_human_by_id_080615d0(state, owner))


def _format_reference_text(string_id: int, *args: Any) -> str:
    template = str(localization.referenced_text(int(string_id))).replace("\\n", "\n")
    if not args:
        return template
    try:
        return template % args
    except (TypeError, ValueError) as exc:
        raise ValueError(f"reference text {int(string_id)} format signature changed") from exc


def _native_completion_suffix(string_id: int) -> str:
    if str(localization.get_language()) != "ja":
        return ""
    return _format_reference_text(int(string_id))


def _officer_desertion_message(officer_name: str) -> str:
    language = str(localization.get_language())
    templates = {
        "ja": "配下の%sが野に下ってしまいました",
        "chs": "麾下的%s已经下野",
        "cht": "麾下的%s已經下野",
        "en": "Your officer %s has left service.",
    }
    if language not in templates:
        raise ValueError(f"unsupported quarterly desertion language {language!r}")
    return templates[language] % str(officer_name)


def _localized_name(obj: Any, *, label: str) -> str:
    if obj is None:
        raise ValueError(f"quarterly event message requires {label}")
    name = str(localization.localized_name(obj))
    if not name:
        raise ValueError(f"quarterly event message requires localized {label}")
    return name


def _officer_name(state: Any, officer_id: int) -> str:
    return _localized_name(state.get_officer(int(officer_id) & 0xFFFF), label=f"officer {int(officer_id) & 0xFFFF}")


def _city_name(city: Any) -> str:
    return _localized_name(city, label=f"city {int(getattr(city, 'id', -1))}")


def _force_name(state: Any, force_id: int) -> str:
    force = state.get_force(int(force_id) & 0xFF)
    if force is None:
        raise ValueError(f"quarterly event message requires force {int(force_id) & 0xFF}")
    head_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
    return _officer_name(state, head_id)


def _force_name_rom_byte_length_0806ac00(state: Any, force_id: int) -> int:
    force = state.get_force(int(force_id) & 0xFF)
    if force is None:
        raise ValueError(f"0x0806AC00 force-name length requires force {int(force_id) & 0xFF}")
    head_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
    officer = state.get_officer(head_id)
    raw = sai._raw_profile_record(officer)
    nul_offset = raw.find(b"\x00")
    if nul_offset < 0:
        raise ValueError(f"0x0806AC00 force-name bytes for officer {head_id} lack NUL terminator")
    return int(nul_offset)


def _flood_region_name(region_index: int) -> tuple[str, int | None]:
    index = int(region_index)
    if not 0 <= index < len(GBA_FLOOD_REGION_NAME_TEXT_IDS):
        raise ValueError(f"0x081F6B8C flood region index outside table: {index}")
    text_id = GBA_FLOOD_REGION_NAME_TEXT_IDS[index]
    if text_id is not None:
        return _format_reference_text(text_id), text_id
    language = str(localization.get_language())
    if language not in GBA_FLOOD_REGION_SIX_NAME:
        raise ValueError(f"unsupported quarterly flood language {language!r}")
    return GBA_FLOOD_REGION_SIX_NAME[language], None


def _visible(
    state: Any,
    kind: str,
    source_addr: int,
    *,
    message: str,
    text_ids: Iterable[int],
    city: Any | None = None,
    force_id: int | None = None,
    **fields: Any,
) -> dict[str, Any]:
    clean_message = str(message)
    if not clean_message.strip():
        raise ValueError(f"{kind} visible event requires rendered reference text")
    event: dict[str, Any] = {
        "event_kind": str(kind),
        "event_type": str(kind),
        "source_addr": int(source_addr),
        "message": clean_message,
        "format_text_ids": tuple(int(value) for value in text_ids),
        **fields,
    }
    if city is not None:
        event["city_id"] = int(getattr(city, "id"))
        event["city_name"] = str(getattr(city, "name", ""))
        event.setdefault("force_id", _u8(city, 0x18))
    if force_id is not None:
        event["force_id"] = int(force_id) & 0xFF
    recorded = sai._record_gba_visible_event(state, event)
    notify_sink = getattr(state, "gba_visible_event_notify_sink", None)
    if callable(notify_sink):
        notify_sink(clean_message)
    return recorded


def _chance(rng: Any, percent: int) -> bool:
    return bool(sai._rand_chance_08071468(rng, int(percent)))


def _shuffle_fixed(values: list[int], rng: Any, *, swaps: int = 100) -> list[int]:
    if not values:
        return values
    count = len(values)
    for _ in range(int(swaps)):
        left = sai._rng_rand_08071500(rng, count)
        right = sai._rng_rand_08071500(rng, count)
        values[left], values[right] = values[right], values[left]
    return values


def _city_work_shuffle(candidate_ids: Iterable[int], rng: Any) -> list[int]:
    accepted = {int(value) & 0xFF for value in candidate_ids}
    work = [city_id if city_id in accepted else 0xFF for city_id in range(43)]
    return _shuffle_fixed(work, rng)


def _age_08008a30(state: Any, officer: Any) -> int:
    officer_id = int(getattr(officer, "id", -1))
    profile = sai._raw_profile_record(officer)
    if len(profile) < 0x1A:
        raise ValueError(f"0x08008A30 requires profile record for officer {officer_id}")
    if officer_id > 0x124:
        special = int.from_bytes(profile[0x14:0x16], "little")
        if special in (0xE42F, 0xE31E, 0xE28E, 0xFC0F, 0xE1BF):
            return 35
        header = bytes(getattr(state, "gba_global_02013500_raw", b""))
        if len(header) <= 5:
            raise ValueError("0x08008A30 requires 0x02013500 scenario index")
        scenario_index = int(header[5]) - 1
        base_years = (189, 194, 201, 208, 221, 235)
        if not 0 <= scenario_index < len(base_years):
            raise ValueError(f"0x08008A30 invalid scenario index {scenario_index}")
        return (int(getattr(state, "current_year")) - base_years[scenario_index] - int(profile[0x19]) + 89) & 0xFFFF
    return (int(getattr(state, "current_year")) - int(profile[0x19]) - 100) & 0xFFFF


def _owned_chain_after_head(state: Any, city: Any) -> tuple[int, ...]:
    chain = sai._strict_city_owned_officer_ids_080a827c(state, int(getattr(city, "id")))
    return chain[1:] if chain else ()


def gba_citizen_revolt_080678e8(state: Any, rng: Any) -> dict[str, Any]:
    """Execute the 0x080678E8 citizen-revolt city selection and apply loop."""
    _require_rng(rng)
    candidate_ids: list[int] = []
    checks: list[dict[str, Any]] = []
    for city in _cities(state):
        loyalty = _u8(city, 0x1E)
        eligible = _owned(city) and not _blocked(city) and loyalty <= 59
        chance = (100 - loyalty) // 2 if eligible else 0
        hit = _chance(rng, chance) if eligible else False
        if hit:
            candidate_ids.append(int(getattr(city, "id")))
        checks.append({"city_id": int(getattr(city, "id")), "eligible": eligible, "loyalty": loyalty, "chance": chance, "hit": hit})
    work = _city_work_shuffle(candidate_ids, rng)
    selected = tuple(value for value in work if value != 0xFF)[:5]
    applied: list[dict[str, Any]] = []
    for city_id in selected:
        city = state.get_city(city_id)
        before = {
            "loyalty": _u8(city, 0x1E), "soldiers": _u16(city, 0x16), "population": _u16(city, 0x10),
            "development": _u8(city, 0x19), "commerce": _u8(city, 0x1B),
        }
        if _human_owner(state, city):
            owner = _u8(city, 0x18)
            suffix = _native_completion_suffix(1314)
            _visible(
                state,
                "quarterly_citizen_revolt",
                0x08067714,
                message=_format_reference_text(1376, _force_name(state, owner), _city_name(city), suffix),
                text_ids=(1376, 1314),
                city=city,
            )
        _set_u8(state, city, 0x1E, before["loyalty"] // 2)
        _set_u16(state, city, 0x16, before["soldiers"] - before["soldiers"] // 10)
        if before["population"] > 499:
            _set_u16(state, city, 0x10, before["population"] * 95 // 100 + 1)
        development_roll = sai._rng_rand_08071500(rng, 10)
        commerce_roll = sai._rng_rand_08071500(rng, 10)
        _set_u8(state, city, 0x19, before["development"] * (80 + development_roll) // 100)
        _set_u8(state, city, 0x1B, before["commerce"] * (80 + commerce_roll) // 100)
        applied.append({"city_id": city_id, "before": before, "development_roll": development_roll, "commerce_roll": commerce_roll})
    if applied:
        summary_text_id = 465 if len(applied) == 1 else 466
        _visible(
            state,
            "quarterly_citizen_revolt_summary",
            0x080678A8,
            message=_format_reference_text(summary_text_id),
            text_ids=(summary_text_id,),
            city=state.get_city(applied[0]["city_id"]) if len(applied) == 1 else None,
            city_ids=tuple(row["city_id"] for row in applied),
        )
    return {"addr": 0x080678E8, "checks": tuple(checks), "work_after_shuffle": tuple(work), "selected_city_ids": selected, "applied": tuple(applied)}


def _illness_candidates_08067d28(state: Any, rng: Any, city: Any) -> list[int]:
    result: list[int] = []
    for officer_id in _owned_chain_after_head(state, city):
        officer = state.get_officer(officer_id)
        owner = sai._officer_owner_force_08006f48(state, officer_id)
        force = state.get_force(owner) if owner != 0xFF else None
        runtime_b = sai._officer_runtime_b_raw_020159c8(state, officer_id)
        wound = (int(runtime_b[0x08]) | (int(runtime_b[0x09]) << 8)) & 0x0007
        eligible = (
            sai._officer_status_low_nibble_080071e0(state, officer_id) <= 4
            and not bool(sai.gba_officer_status_0200_test_surface_08007c38(state, officer_id)["return_value"])
            and _age_08008a30(state, officer) > 44
            and wound == 0
            and force is not None
            and not sai._force_status_gate_08061604(force)
        )
        if eligible and _chance(rng, 1):
            result.append(officer_id)
    return result


def gba_illness_08067d28(state: Any, rng: Any, *, city_ids: Iterable[int] | None = None) -> dict[str, Any]:
    """Execute 0x08067D28 illness candidate collection, shuffle, and wound writes."""
    _require_rng(rng)
    selected_cities = _cities(state) if city_ids is None else tuple(state.get_city(int(value)) for value in city_ids)
    candidates: list[int] = []
    for city in selected_cities:
        if city is not None and _owned(city) and not _blocked(city):
            candidates.extend(_illness_candidates_08067d28(state, rng, city))
    work = list(candidates)
    if work:
        _shuffle_fixed(work, rng)
    selected = tuple(work[:10])
    writes: list[dict[str, Any]] = []
    for officer_id in selected:
        wound = sai._rng_rand_08071500(rng, 7) + 1
        writes.append(_battle_lightning_wound_setter_08007d8c(state, state.get_officer(officer_id), wound))
        owner = sai._officer_owner_force_08006f48(state, officer_id)
        officer = state.get_officer(officer_id)
        if sai._force_head_officer_08009040(state, officer):
            text_id = 1378
            message = _format_reference_text(text_id, _officer_name(state, officer_id))
        else:
            text_id = 1377
            message = _format_reference_text(text_id, _force_name(state, owner), _officer_name(state, officer_id))
        _visible(
            state,
            "quarterly_officer_illness",
            0x08067C40,
            message=message,
            text_ids=(text_id,),
            force_id=owner,
            officer_id=officer_id,
            wound=wound,
        )
    return {"addr": 0x08067D28, "candidate_ids": tuple(candidates), "work_after_shuffle": tuple(work), "selected_officer_ids": selected, "writes": tuple(writes)}


def gba_epidemic_quarter_zero_reset_08067d98(state: Any) -> dict[str, Any]:
    cleared: list[int] = []
    if ((int(getattr(state, "current_month")) - 1) // 3) == 0:
        for city in _cities(state):
            if _flags(city) & 0x0001:
                _clear_flag(state, city, 0x0001)
                cleared.append(int(getattr(city, "id")))
    return {"addr": 0x08067D98, "cleared_city_ids": tuple(cleared)}


def _epidemic_officer_chain(state: Any, rng: Any, city: Any) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    chain = sai._strict_city_owned_officer_ids_080a827c(state, int(getattr(city, "id")))
    for officer_id in chain:
        wound_before = int(getattr(state.get_officer(officer_id), "runtime_flags", 0)) & 7
        hit = _chance(rng, 80)
        wound = None
        if not hit and wound_before == 0:
            wound = sai._rng_rand_08071500(rng, 7) + 1
            _battle_lightning_wound_setter_08007d8c(state, state.get_officer(officer_id), wound)
        rows.append({"officer_id": officer_id, "chance80_hit": hit, "wound_before": wound_before, "wound_after": wound})
    return tuple(rows)


def _visible_epidemic_08068048(state: Any, city: Any) -> dict[str, Any] | None:
    if not _human_owner(state, city):
        return None
    owner = _u8(city, 0x18)
    suffix = _native_completion_suffix(1312)
    message = "\n".join((
        _format_reference_text(1379, _force_name(state, owner), _city_name(city), suffix),
        _format_reference_text(1380, suffix),
    ))
    return _visible(
        state,
        "quarterly_epidemic",
        0x08068048,
        message=message,
        text_ids=(1379, 1312, 1380),
        city=city,
    )


def _apply_epidemic_08067ef8(state: Any, rng: Any, city: Any, *, emit_visible: bool = True) -> dict[str, Any]:
    before = {"population": _u16(city, 0x10), "soldiers": _u16(city, 0x16), "commerce": _u8(city, 0x1B), "loyalty": _u8(city, 0x1E)}
    blocked = _blocked(city)
    population_roll = soldier_roll = None
    illness: tuple[dict[str, Any], ...] = ()
    if not blocked:
        if before["population"] > 499:
            population_roll = sai._rng_rand_08071500(rng, 10)
            _set_u16(state, city, 0x10, before["population"] * (90 + population_roll) // 100 + 1)
        soldier_roll = sai._rng_rand_08071500(rng, 5)
        _set_u16(state, city, 0x16, before["soldiers"] - before["soldiers"] * (10 - soldier_roll) // 100)
        if _owned(city):
            illness = _epidemic_officer_chain(state, rng, city)
    commerce_roll = sai._rng_rand_08071500(rng, 10)
    loyalty_roll = sai._rng_rand_08071500(rng, 5)
    _set_u8(state, city, 0x1B, before["commerce"] * (85 + commerce_roll) // 100)
    _set_u8(state, city, 0x1E, before["loyalty"] * (90 + loyalty_roll) // 100)
    _set_flag(state, city, 0x0001)
    visible = _visible_epidemic_08068048(state, city) if emit_visible else None
    return {"city_id": int(getattr(city, "id")), "blocked": blocked, "before": before, "population_roll": population_roll, "soldier_roll": soldier_roll, "commerce_roll": commerce_roll, "loyalty_roll": loyalty_roll, "illness": illness, "visible": visible}


def _initial_city_outbreaks(state: Any, rng: Any, chance: int, apply: Any) -> tuple[dict[str, Any], ...]:
    work = _city_work_shuffle(range(43), rng)
    rows: list[dict[str, Any]] = []
    while not rows:
        for city_id in work:
            if city_id != 0xFF and _chance(rng, chance):
                rows.append(apply(state, rng, state.get_city(city_id)))
                if len(rows) >= 3:
                    break
    return tuple(rows)


def gba_epidemic_08068370(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    originals = tuple(int(getattr(city, "id")) for city in _cities(state) if _flags(city) & 0x0001)
    applied: list[dict[str, Any]] = []
    branch = "spread" if originals else "chance_miss"
    if originals:
        for city_id in originals:
            source = state.get_city(city_id)
            for target_id in sai._city_neighbor_list_080ac36c(state, city_id, 0x80):
                if _chance(rng, 50):
                    target = state.get_city(target_id)
                    if not (_flags(target) & 0x0001):
                        applied.append(_apply_epidemic_08067ef8(state, rng, target))
            _clear_flag(state, source, 0x0001)
        if applied:
            _visible(
                state,
                "quarterly_epidemic_spread_summary",
                0x080680C8,
                message=_format_reference_text(1381),
                text_ids=(1381,),
                city_ids=tuple(row["city_id"] for row in applied),
            )
    else:
        quarter = (int(getattr(state, "current_month")) - 1) // 3
        chance = GBA_EPIDEMIC_CHANCE_TABLE_081F6A22[quarter]
        if _chance(rng, chance):
            branch = "initial"
            applied.extend(_initial_city_outbreaks(state, rng, 10, lambda s, r, c: _apply_epidemic_08067ef8(s, r, c, emit_visible=False)))
            if len(applied) == 1 and not _human_owner(state, state.get_city(applied[0]["city_id"])):
                city = state.get_city(applied[0]["city_id"])
                _visible(
                    state,
                    "quarterly_epidemic_initial_summary",
                    0x080681C8,
                    message=_format_reference_text(1383, _city_name(city)),
                    text_ids=(1383,),
                    city=city,
                )
            elif len(applied) != 1:
                _visible(
                    state,
                    "quarterly_epidemic_initial_summary",
                    0x080681C8,
                    message=_format_reference_text(1382),
                    text_ids=(1382,),
                    city_ids=tuple(row["city_id"] for row in applied),
                )
            for row in applied:
                _visible_epidemic_08068048(state, state.get_city(row["city_id"]))
    return {"addr": 0x08068370, "branch": branch, "original_city_ids": originals, "applied": tuple(applied)}


def _visible_locust_0806851c(state: Any, city: Any) -> dict[str, Any] | None:
    if not _human_owner(state, city):
        return None
    owner = _u8(city, 0x18)
    suffix = _native_completion_suffix(1314)
    message = "\n".join((
        _format_reference_text(1384, _force_name(state, owner), _city_name(city), suffix),
        _format_reference_text(1385),
    ))
    return _visible(
        state,
        "quarterly_locust",
        0x0806851C,
        message=message,
        text_ids=(1384, 1314, 1385),
        city=city,
    )


def _apply_locust_08068504(state: Any, rng: Any, city: Any, quarter: int, *, emit_visible: bool = True) -> dict[str, Any]:
    factor = GBA_LOCUST_RESOURCE_FACTOR_TABLE_081F6A2A[quarter]
    before = {"development": _u8(city, 0x19), "loyalty": _u8(city, 0x1E), "food": _u16(city, 0x14)}
    development_roll = sai._rng_rand_08071500(rng, 5)
    loyalty_roll = sai._rng_rand_08071500(rng, 5)
    _set_u8(state, city, 0x19, before["development"] * (factor + development_roll) // 100)
    _set_u8(state, city, 0x1E, before["loyalty"] * (90 + loyalty_roll) // 100)
    _set_flag(state, city, 0x0002)
    if not _blocked(city):
        _set_u16(state, city, 0x14, before["food"] * factor // 100)
    visible = _visible_locust_0806851c(state, city) if emit_visible else None
    return {"city_id": int(getattr(city, "id")), "factor": factor, "development_roll": development_roll, "loyalty_roll": loyalty_roll, "before": before, "visible": visible}


def gba_locust_080687fc(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    quarter = (int(getattr(state, "current_month")) - 1) // 3
    if quarter == 3:
        return {"addr": 0x080687FC, "branch": "quarter_three_skip", "applied": ()}
    originals = tuple(int(getattr(city, "id")) for city in _cities(state) if _flags(city) & 0x0002)
    applied: list[dict[str, Any]] = []
    branch = "spread" if originals else "chance_miss"
    if originals:
        for city_id in originals:
            source = state.get_city(city_id)
            neighbors = tuple(sai._city_neighbor_list_080ac36c(state, city_id, 0x80))
            if neighbors:
                target_id = neighbors[sai._rng_rand_08071500(rng, len(neighbors))]
                target = state.get_city(target_id)
                if not (_flags(target) & 0x0002):
                    applied.append(_apply_locust_08068504(state, rng, target, quarter))
            _clear_flag(state, source, 0x0002)
        if applied:
            _visible(
                state,
                "quarterly_locust_spread_summary",
                0x08068588,
                message=_format_reference_text(1386),
                text_ids=(1386,),
                city_ids=tuple(row["city_id"] for row in applied),
            )
    elif _chance(rng, GBA_LOCUST_CHANCE_TABLE_081F6B0C[quarter]):
        branch = "initial"
        applied.extend(_initial_city_outbreaks(state, rng, 10, lambda s, r, c: _apply_locust_08068504(s, r, c, quarter, emit_visible=False)))
        if len(applied) == 1 and not _human_owner(state, state.get_city(applied[0]["city_id"])):
            city = state.get_city(applied[0]["city_id"])
            _visible(
                state,
                "quarterly_locust_initial_summary",
                0x08068658,
                message=_format_reference_text(1387, _city_name(city)),
                text_ids=(1387,),
                city=city,
            )
        elif len(applied) != 1:
            _visible(
                state,
                "quarterly_locust_initial_summary",
                0x08068658,
                message=_format_reference_text(1388),
                text_ids=(1388,),
                city_ids=tuple(row["city_id"] for row in applied),
            )
        for row in applied:
            _visible_locust_0806851c(state, state.get_city(row["city_id"]))
    return {"addr": 0x080687FC, "branch": branch, "quarter": quarter, "original_city_ids": originals, "applied": tuple(applied)}


def _apply_typhoon_080688dc(state: Any, city: Any) -> dict[str, Any]:
    flood_control = _u8(city, 0x1A)
    before = {
        "flood_control": flood_control, "development": _u8(city, 0x19), "commerce": _u8(city, 0x1B),
        "tech": _u8(city, 0x1C), "population": _u16(city, 0x10), "soldiers": _u16(city, 0x16),
    }
    _set_flag(state, city, 0x0008)
    _set_u8(state, city, 0x1A, flood_control * 80 // 100)
    _set_u8(state, city, 0x19, before["development"] * (75 + flood_control // 5) // 100)
    _set_u8(state, city, 0x1B, before["commerce"] * (70 + flood_control // 5) // 100)
    _set_u8(state, city, 0x1C, before["tech"] * (75 + flood_control // 5) // 100)
    if before["population"] > 499:
        _set_u16(state, city, 0x10, before["population"] * (89 + flood_control // 10) // 100 + 1)
    if not _blocked(city):
        loss_percent = 15 - flood_control // 10
        _set_u16(state, city, 0x16, before["soldiers"] - before["soldiers"] * loss_percent // 100)
    return {"city_id": int(getattr(city, "id")), "before": before}


def gba_typhoon_08068b30(state: Any, rng: Any) -> dict[str, Any]:
    """Execute quarter-two typhoon route 0x08068A10/0x08068B30."""
    _require_rng(rng)
    quarter = (int(getattr(state, "current_month")) - 1) // 3
    if quarter != 1:
        return {"addr": 0x08068B30, "branch": "quarter_skip", "applied": ()}
    if _chance(rng, 75):
        return {"addr": 0x08068B30, "branch": "chance75_hit_skip", "applied": ()}
    current_id = sai._rng_rand_08071500(rng, 43)
    applied: list[dict[str, Any]] = []
    affected_human_forces: list[int] = []
    route_rows: list[dict[str, Any]] = []
    for index in range(10):
        city = state.get_city(current_id)
        if not (_flags(city) & 0x0008):
            applied.append(_apply_typhoon_080688dc(state, city))
            owner = _u8(city, 0x18)
            if owner != 0xFF and commands.gba_force_human_by_id_080615d0(state, owner) and owner not in affected_human_forces:
                affected_human_forces.append(owner)
        neighbors = tuple(sai._city_neighbor_list_080ac36c(state, current_id, 0x80))
        available = tuple(
            city_id for city_id in neighbors
            if not (_flags(state.get_city(city_id)) & 0x0008)
        )
        if not available:
            route_rows.append({
                "step": index,
                "city_id": current_id,
                "neighbor_ids": neighbors,
                "available_neighbor_ids": available,
                "selection_rolls": (),
                "branch": "zero_available_neighbors",
            })
            break
        selection_rolls: list[int] = []
        while True:
            selected_index = sai._rng_rand_08071500(rng, len(neighbors))
            selection_rolls.append(selected_index)
            next_id = neighbors[selected_index]
            if next_id in available:
                break
        chance50_hit = index > 4 and _chance(rng, 50)
        route_rows.append({
            "step": index,
            "city_id": current_id,
            "neighbor_ids": neighbors,
            "available_neighbor_ids": available,
            "selection_rolls": tuple(selection_rolls),
            "selected_next_city_id": next_id,
            "chance50_called": index > 4,
            "chance50_hit": chance50_hit,
            "branch": "chance50_hit" if chance50_hit else "continue",
        })
        if chance50_hit:
            break
        current_id = next_id
    _visible(
        state,
        "quarterly_typhoon_summary",
        0x08068B30,
        message=_format_reference_text(1389),
        text_ids=(1389,),
        city_ids=tuple(row["city_id"] for row in applied),
    )
    for force_id in affected_human_forces:
        force_name = _force_name(state, force_id)
        force_name_rom_bytes = _force_name_rom_byte_length_0806ac00(state, force_id)
        text_id = 467 if force_name_rom_bytes <= 7 else 468
        _visible(
            state,
            "quarterly_typhoon",
            0x08068C88,
            message=_format_reference_text(text_id, force_name),
            text_ids=(text_id,),
            force_id=force_id,
            force_name_rom_byte_length_0806ac00=force_name_rom_bytes,
            city_ids=tuple(row["city_id"] for row in applied),
        )
    return {
        "addr": 0x08068B30,
        "route_helper_addr": 0x08068A10,
        "branch": "applied",
        "route": tuple(route_rows),
        "applied": tuple(applied),
        "notified_force_ids": tuple(affected_human_forces),
    }


def _apply_flood_08068bdc(state: Any, rng: Any, city: Any) -> dict[str, Any]:
    flood_control = _u8(city, 0x1A)
    before = {
        "flood_control": flood_control, "development": _u8(city, 0x19), "commerce": _u8(city, 0x1B),
        "tech": _u8(city, 0x1C), "population": _u16(city, 0x10), "soldiers": _u16(city, 0x16),
    }
    _set_u8(state, city, 0x19, before["development"] * (70 + flood_control // 4) // 100)
    _set_u8(state, city, 0x1B, before["commerce"] * (70 + flood_control // 4) // 100)
    _set_u8(state, city, 0x1C, before["tech"] * (70 + flood_control // 4) // 100)
    _set_flag(state, city, 0x0004)
    if not _blocked(city):
        if before["population"] > 499:
            _set_u16(state, city, 0x10, before["population"] * (89 + flood_control // 10) // 100 + 1)
        loss_percent = 30 - flood_control // 4
        _set_u16(state, city, 0x16, before["soldiers"] - before["soldiers"] * loss_percent // 100)
    flood_roll = sai._rng_rand_08071500(rng, 5)
    _set_u8(state, city, 0x1A, flood_control * (85 + flood_roll) // 100)
    return {"city_id": int(getattr(city, "id")), "before": before, "flood_control_roll": flood_roll, "blocked": _blocked(city)}


def gba_flood_08068f6c(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    quarter = (int(getattr(state, "current_month")) - 1) // 3
    if quarter != 1:
        return {"addr": 0x08068F6C, "branch": "quarter_skip", "applied": ()}
    threshold = 20 if any(_flags(city) & 0x0008 for city in _cities(state)) else 40
    if not _chance(rng, threshold):
        return {"addr": 0x08068F6C, "branch": "chance_miss", "threshold": threshold, "applied": ()}
    region_index = sai._rng_rand_08071500(rng, 8)
    region_name, region_name_text_id = _flood_region_name(region_index)
    flood_text_ids = (1390,) if region_name_text_id is None else (1390, region_name_text_id)
    _visible(
        state,
        "quarterly_flood",
        0x08068ED0,
        message=_format_reference_text(1390, region_name),
        text_ids=flood_text_ids,
        region_index=region_index,
        region_name=region_name,
        region_name_rom_table_addr=0x081F6B8C,
        city_ids=GBA_FLOOD_REGION_TABLE_081F6B4C[region_index],
    )
    applied = tuple(_apply_flood_08068bdc(state, rng, state.get_city(city_id)) for city_id in GBA_FLOOD_REGION_TABLE_081F6B4C[region_index])
    return {"addr": 0x08068F6C, "branch": "applied", "threshold": threshold, "region_index": region_index, "region_name": region_name, "applied": applied}


def gba_bumper_harvest_08069000(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    setattr(state, "gba_harvest_event_latch_020101b0", 0)
    if int(getattr(state, "current_month")) != 7:
        return {"addr": 0x08069000, "branch": "month_skip", "selected_city_ids": ()}
    if _chance(rng, 65):
        return {"addr": 0x08069000, "branch": "chance65_hit_skip", "selected_city_ids": ()}
    eligible = tuple(int(getattr(city, "id")) for city in _cities(state) if (_flags(city) & 0x000E) == 0)
    if not eligible:
        return {"addr": 0x08069000, "branch": "zero_eligible", "selected_city_ids": ()}
    setattr(state, "gba_harvest_event_latch_020101b0", 1)
    work = _city_work_shuffle(eligible, rng)
    _visible(
        state,
        "quarterly_bumper_harvest",
        0x08069000,
        message=_format_reference_text(1391),
        text_ids=(1391,),
    )
    rows: list[dict[str, Any]] = []
    passes: list[tuple[dict[str, Any], ...]] = []
    while True:
        pass_rows: list[dict[str, Any]] = []
        for city_id in work:
            if city_id == 0xFF:
                continue
            if _chance(rng, 20):
                city = state.get_city(city_id)
                _set_flag(state, city, 0x0040)
                sell_roll = sai._rng_rand_08071500(rng, 3)
                _set_u8(state, city, 0x2C, 15 + sell_roll)
                buy_roll = sai._rng_rand_08071500(rng, 3)
                _set_u8(state, city, 0x2D, 7 + buy_roll)
                row = {"city_id": city_id, "sell_roll": sell_roll, "buy_roll": buy_roll}
                pass_rows.append(row)
                rows.append(row)
                if len(pass_rows) >= 10:
                    break
        passes.append(tuple(pass_rows))
        if len(pass_rows) > 4:
            break
    return {
        "addr": 0x08069000,
        "branch": "applied",
        "eligible_city_ids": eligible,
        "work_after_shuffle": tuple(work),
        "passes": tuple(passes),
        "final_pass_city_ids": tuple(row["city_id"] for row in passes[-1]),
        "applied": tuple(rows),
    }


def gba_poor_harvest_080691b0(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    if int(getattr(state, "current_month")) != 7:
        return {"addr": 0x080691B0, "branch": "month_skip", "selected_city_ids": ()}
    if int(getattr(state, "gba_harvest_event_latch_020101b0", 0)) != 0:
        return {"addr": 0x080691B0, "branch": "bumper_latch_skip", "selected_city_ids": ()}
    if _chance(rng, 80):
        return {"addr": 0x080691B0, "branch": "chance80_hit_skip", "selected_city_ids": ()}
    work = _city_work_shuffle(range(43), rng)
    _visible(
        state,
        "quarterly_poor_harvest",
        0x080691B0,
        message=_format_reference_text(1392),
        text_ids=(1392,),
    )
    rows: list[dict[str, Any]] = []
    attempts = 0
    while not rows:
        attempts += 1
        for city_id in work:
            if _chance(rng, 20):
                city = state.get_city(city_id)
                _set_flag(state, city, 0x0080)
                sell_roll = sai._rng_rand_08071500(rng, 3)
                _set_u8(state, city, 0x2C, 11 - sell_roll)
                buy_roll = sai._rng_rand_08071500(rng, 3)
                _set_u8(state, city, 0x2D, 3 - buy_roll)
                rows.append({"city_id": city_id, "sell_roll": sell_roll, "buy_roll": buy_roll})
                if len(rows) >= 10:
                    break
    return {
        "addr": 0x080691B0,
        "branch": "applied",
        "work_after_shuffle": tuple(work),
        "attempts": attempts,
        "selected_city_ids": tuple(row["city_id"] for row in rows),
        "applied": tuple(rows),
    }


def gba_quarter_two_cleanup_080692fc(state: Any) -> dict[str, Any]:
    cleared: list[int] = []
    if ((int(getattr(state, "current_month")) - 1) // 3) == 2:
        for city in _cities(state):
            if _flags(city) & 0x000C:
                _clear_flag(state, city, 0x000C)
                cleared.append(int(getattr(city, "id")))
    return {"addr": 0x080692FC, "cleared_city_ids": tuple(cleared)}


def gba_quarter_three_cleanup_08069344(state: Any) -> dict[str, Any]:
    cleared: list[int] = []
    if ((int(getattr(state, "current_month")) - 1) // 3) == 3:
        for city in _cities(state):
            if _flags(city) & 0x00C2:
                _clear_flag(state, city, 0x00C2)
                cleared.append(int(getattr(city, "id")))
    return {"addr": 0x08069344, "cleared_city_ids": tuple(cleared)}


def gba_volunteer_080695c8(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    candidates: list[int] = []
    for city in _cities(state):
        if not _owned(city) or _blocked(city):
            continue
        chain = sai._strict_city_owned_officer_ids_080a827c(state, int(getattr(city, "id")))
        if not chain:
            continue
        head = state.get_officer(chain[0])
        force = state.get_force(_u8(city, 0x18))
        force_head_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) if force is not None else -1
        if int(getattr(head, "id", -1)) == force_head_id:
            continue
        if sai._officer_effective_charm_08006c64(head) > 84 and _u8(city, 0x1E) > 80:
            candidates.append(int(getattr(city, "id")))
    work = _city_work_shuffle(candidates, rng)
    selected = None
    for city_id in work:
        if city_id != 0xFF and _chance(rng, 12):
            selected = city_id
            break
    if selected is None:
        return {"addr": 0x080695C8, "branch": "no_selection", "candidate_city_ids": tuple(candidates), "work_after_shuffle": tuple(work)}
    city = state.get_city(selected)
    soldiers = sai._rng_rand_08071500(rng, 6) + 5
    toboku = sai._rng_rand_08071500(rng, 5) + 5
    sanzoku = sai._rng_rand_08071500(rng, 4) + 3
    sai.gba_city_soldiers_add_surface_080a87c4(state, selected, soldiers)
    sai.gba_city_food_add_surface_080a86a4(state, selected, soldiers * 2)
    sai.gba_city_gold_add_surface_080a85c4(state, selected, soldiers * 2)
    sai.gba_city_toboku_setter_surface_080a9130(state, selected, toboku)
    sai.gba_city_sanzoku_setter_surface_080a9244(state, selected, sanzoku)
    chain = sai._strict_city_owned_officer_ids_080a827c(state, selected)
    if not chain:
        raise ValueError(f"0x080694B4 volunteer message requires city head for city {selected}")
    governor_name = _officer_name(state, chain[0])
    if _human_owner(state, city):
        text_id = 1393
        message = _format_reference_text(text_id, governor_name, _city_name(city), soldiers)
    else:
        text_id = 1394
        message = _format_reference_text(text_id, governor_name, _city_name(city))
    _visible(
        state,
        "quarterly_volunteer",
        0x080694B4,
        message=message,
        text_ids=(text_id,),
        city=city,
        soldiers=soldiers,
        food=soldiers * 2,
        gold=soldiers * 2,
    )
    return {"addr": 0x080695C8, "branch": "applied", "candidate_city_ids": tuple(candidates), "work_after_shuffle": tuple(work), "city_id": selected, "soldiers": soldiers, "food": soldiers * 2, "gold": soldiers * 2, "toboku": toboku, "sanzoku": sanzoku}


def _officer_loyalty_sub_08007070(state: Any, officer_id: int, amount: int) -> dict[str, int]:
    officer, pointer_id, raw = sai._officer_runtime_a_raw_buffer_for_write_080067c4(state, int(officer_id) & 0xFFFF)
    before = int(raw[0x08]) & 0xFF
    after = max(0, before - (int(amount) & 0xFF))
    raw[0x08] = after
    sai._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
    return {"addr": 0x08007070, "officer_id": int(officer_id) & 0xFFFF, "amount": int(amount) & 0xFF, "before": before, "after": after}


def gba_resource_shortage_08069644(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    quarter = (int(getattr(state, "current_month")) - 1) // 3
    if quarter != 2:
        return {"addr": 0x08069644, "branch": "quarter_skip", "cities": ()}
    rows: list[dict[str, Any]] = []
    for city in _cities(state):
        if not _owned(city):
            continue
        city_id = int(getattr(city, "id"))
        metric = commands.gba_city_report_metric_b_080ab540(state, city_id)
        if _flags(city) & 0x0040:
            metric += metric // 2
        elif _flags(city) & 0x0080:
            metric //= 2
        food_before = _u16(city, 0x14)
        if _blocked(city):
            sai.gba_city_food_add_surface_080a86a4(state, city_id, metric)
            rows.append({"city_id": city_id, "branch": "blocked_income_only", "metric": metric, "food_before": food_before, "food_after": _u16(city, 0x14)})
            continue
        required = commands.gba_city_report_metric_d_080ab754(state, city_id)
        available = food_before + metric
        if available >= required:
            remaining = available - required
            cap = commands.gba_city_report_default_value_080aad4c(0x11)
            _set_u16(state, city, 0x14, min(remaining, cap))
            rows.append({"city_id": city_id, "branch": "sufficient", "metric": metric, "required": required, "available": available, "food_after": _u16(city, 0x14), "cap": cap})
            continue
        deficit = required - available
        _set_u16(state, city, 0x14, 0)
        soldiers_before = _u16(city, 0x16)
        owner = _u8(city, 0x18)
        if commands.gba_force_human_by_id_080615d0(state, owner):
            message = "\n".join((
                _format_reference_text(476, _force_name(state, owner), _city_name(city)),
                _format_reference_text(477),
            ))
            _visible(
                state,
                "quarterly_resource_shortage",
                0x08069790,
                message=message,
                text_ids=(476, 477),
                city=city,
                deficit=deficit,
            )
        sai.gba_city_soldiers_sub_surface_080a8850(state, city_id, deficit // 10)
        force = state.get_force(owner)
        ruler_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
        ruler = state.get_officer(ruler_id)
        officer_rows: list[dict[str, Any]] = []
        force_head_seen = 0
        chain = sai._strict_city_owned_officer_ids_080a827c(state, city_id)
        for chain_index, officer_id in enumerate(chain):
            officer = state.get_officer(officer_id)
            is_force_head = bool(sai._force_head_officer_08009040(state, officer))
            loyalty_trace = None
            if is_force_head:
                force_head_seen += 1
            else:
                distance = sai._officer_profile_distance_080090ac(state, ruler, officer)
                quotient = deficit // 150
                threshold = 10 - distance // 8
                raw_delta = quotient - 10 + distance // 8 if quotient > threshold else 1
                delta = max(raw_delta - 10, 0)
                loyalty_trace = _officer_loyalty_sub_08007070(state, officer_id, delta)
            loyalty_after = sai._officer_runtime_a_loyalty_08006fc8_state(state, officer_id)
            desert = not is_force_head and force_head_seen != 0 and loyalty_after <= 30 and _chance(rng, 20)
            escape = None
            if desert:
                if commands.gba_force_human_by_id_080615d0(state, owner):
                    _visible(
                        state,
                        "quarterly_officer_desertion",
                        0x08069984,
                        message=_officer_desertion_message(_officer_name(state, officer_id)),
                        text_ids=(1315, 1309),
                        city=city,
                        officer_id=officer_id,
                    )
                escape = sai._officer_escape_surface_08009e44(state, officer_id, city_id)
            officer_rows.append({
                "officer_id": officer_id,
                "chain_index": chain_index,
                "force_head_08009040": is_force_head,
                "force_head_seen_count": force_head_seen,
                "loyalty": loyalty_trace,
                "loyalty_after": loyalty_after,
                "desert": desert,
                "escape": escape,
            })
        rows.append({"city_id": city_id, "branch": "shortage", "metric": metric, "required": required, "available": available, "deficit": deficit, "soldiers_before": soldiers_before, "soldiers_after": _u16(city, 0x16), "officers": tuple(officer_rows)})
    return {"addr": 0x08069644, "branch": "processed", "cities": tuple(rows)}


def gba_special_force_relation_refresh_080699f8(state: Any, rng: Any) -> dict[str, Any]:
    _require_rng(rng)
    table = scenario_data.refresh_gba_special_force_record_table_0806357c(state)
    global_delta = sai._global_08070ce4(state)
    rows: list[dict[str, Any]] = []
    for slot in range(4):
        base = slot * 0x18
        if int(table[base + 0x06]) == 0:
            continue
        special_force_id = 21 + slot
        special_force = state.get_force(special_force_id)
        if special_force is None:
            raise ValueError(f"0x080699F8 requires special force {special_force_id}")
        for normal_force_id in range(21):
            if sai._force_missing_valid_word_08061d6c(state, normal_force_id):
                continue
            before = int(dict(getattr(special_force, "directed_relations", {}) or {}).get(normal_force_id, 0)) & 0xFF
            roll = sai._rng_rand_08071500(rng, 4)
            delta = roll + global_delta
            after = min(100, before + delta)
            sai._set_force_relation_08062c24(special_force, normal_force_id, after)
            rows.append({"special_force_id": special_force_id, "normal_force_id": normal_force_id, "before": before, "roll": roll, "global_delta": global_delta, "after": after})
    return {"addr": 0x080699F8, "record_table_addr": 0x0200E278, "global_delta_08070ce4": global_delta, "rows": tuple(rows)}


def _officer_death_due_08065c78(state: Any, rng: Any, officer_id: int) -> dict[str, Any]:
    officer = state.get_officer(int(officer_id))
    if officer is None:
        raise ValueError(f"0x08065C78 requires officer {officer_id}")
    owner = sai._officer_owner_force_08006f48(state, officer_id)
    if sai._force_head_officer_08009040(state, officer) and sai._force_contact_matrix_bit1_080627f8(state, owner, 0xFF):
        return {"addr": 0x08065C78, "officer_id": officer_id, "branch": "protected_force_head", "return_value": False}
    runtime_a = bytes(getattr(officer, "gba_runtime_a_raw_record", b""))
    if len(runtime_a) < 0x12:
        raise ValueError(f"0x08065C78 requires runtime-A record for officer {officer_id}")
    coefficient = ((int(runtime_a[0x10]) | (int(runtime_a[0x11]) << 8)) & 0x0070) >> 4
    threshold = 5 * coefficient + 35
    age = _age_08008a30(state, officer)
    if age < threshold:
        return {"addr": 0x08065C78, "officer_id": officer_id, "branch": "below_threshold", "coefficient": coefficient, "threshold": threshold, "age": age, "return_value": False}
    chance = 5 * (age - threshold) + 5
    if chance > 100:
        hit = True
        roll_consumed = False
    else:
        hit = _chance(rng, chance)
        roll_consumed = 0 < chance <= 100
    return {"addr": 0x08065C78, "officer_id": officer_id, "branch": "chance", "coefficient": coefficient, "threshold": threshold, "age": age, "chance": chance, "roll_consumed": roll_consumed, "return_value": hit}


def _remove_from_city_chain(state: Any, city_id: int, officer_id: int, head_offset_in_city: int) -> dict[str, Any]:
    city_table = sai._city_runtime_table_raw_for_write_02018588(state)
    runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
    runtime_b = sai._officer_runtime_b_table_raw_for_write_020159c8(state)
    head_offset = sai._city_runtime_table_offset_080a8188(int(city_id)) + int(head_offset_in_city)
    trace = scenario_data._remove_officer_from_city_chain_080093c8(city_table, runtime_a, runtime_b, head_offset, int(officer_id))
    previous = int(trace.get("previous_officer_id", 0xFFFF)) & 0xFFFF
    changed = (int(officer_id),) if previous == 0xFFFF else (int(officer_id), previous)
    sai._commit_relocate_tables_0800a0bc(state, city_table, runtime_a, runtime_b, city_ids=(int(city_id),), officer_ids=changed)
    return trace


def _clear_officer_items_0805faa0(state: Any, officer_id: int) -> dict[str, Any]:
    officer, pointer_id, raw = sai._officer_runtime_a_raw_buffer_for_write_080067c4(state, officer_id)
    before = int.from_bytes(raw[0x04:0x08], "little")
    raw[0x04:0x08] = bytes(4)
    sai._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
    owner_table = dict(getattr(state, "gba_item_owner_table", {}) or {})
    for slot in tuple(owner_table):
        if int(owner_table[slot]) == int(officer_id):
            del owner_table[slot]
    state.gba_item_owner_table = owner_table
    officer.item_id = -1
    return {"addr": 0x0805FAA0, "officer_id": int(officer_id), "item_mask_before": before, "item_mask_after": 0}


def _force_chain_remove_08009d64(state: Any, force: Any, officer_id: int) -> dict[str, Any]:
    head = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
    table = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
    current = head
    previous = 0xFFFF
    seen: set[int] = set()
    while current != 0xFFFF and current not in seen:
        seen.add(current)
        next_id = scenario_data._runtime_a_table_next_08006880(table, current)
        if current == (int(officer_id) & 0xFFFF):
            if previous == 0xFFFF:
                sai._set_force_head_officer_080609e4(force, next_id)
            else:
                scenario_data._set_runtime_a_table_next_080068a4(table, previous, next_id)
            scenario_data._set_runtime_a_table_next_080068a4(table, current, 0xFFFF)
            changed = tuple(value for value in (previous, current) if value != 0xFFFF)
            sai._commit_relocate_tables_0800a0bc(state, sai._city_runtime_table_raw_for_write_02018588(state), table, sai._officer_runtime_b_table_raw_for_write_020159c8(state), city_ids=(), officer_ids=changed)
            return {"addr": 0x08009D64, "force_id": int(getattr(force, "id")), "officer_id": int(officer_id), "previous": previous, "next": next_id}
        previous, current = current, next_id
    raise ValueError(f"0x08009D64 officer {officer_id} is absent from force {getattr(force, 'id', '?')} chain")


def _neutralize_city_080abf24(state: Any, city: Any) -> dict[str, Any]:
    city_id = int(getattr(city, "id"))
    raw = _raw(city)
    owner_before = int(raw[0x18]) & 0xFF
    raw[0x02:0x04] = b"\xff\xff"
    raw[0x0C:0x10] = b"\xff\xff\xff\xff"
    _commit_city(state, city, raw)
    owner_trace = sai.gba_city_owner_byte_setter_surface_080a8990(state, city_id, 0xFF)
    _clear_flag(state, city, 0x0800)
    return {"addr": 0x080ABF24, "city_id": city_id, "owner_before": owner_before, "owner_after": 0xFF, "owner_trace": owner_trace}


def _successor_same_parent_child_08009288(state: Any, candidate: Any, ruler: Any) -> tuple[bool, int]:
    candidate_age = _age_08008a30(state, candidate)
    ruler_age = _age_08008a30(state, ruler)
    older, younger = (candidate, ruler) if candidate_age >= ruler_age else (ruler, candidate)
    older_raw = sai._raw_profile_record(older)
    younger_raw = sai._raw_profile_record(younger)
    if len(older_raw) < 0x18 or len(younger_raw) < 0x18:
        raise ValueError("0x08009288 requires full profile records")
    older_parent_key = int.from_bytes(older_raw[0x14:0x16], "little")
    younger_parent = int.from_bytes(younger_raw[0x16:0x18], "little")
    return younger_parent != 0xFFFF and younger_parent == older_parent_key, int(getattr(older, "id"))


def _successor_score_080650c0(state: Any, candidate: Any, ruler: Any) -> int:
    candidate_raw = sai._raw_profile_record(candidate)
    ruler_raw = sai._raw_profile_record(ruler)
    family_candidate = int.from_bytes(candidate_raw[0x1A:0x1C], "little") & 0xFF if len(candidate_raw) >= 0x1C else 0
    family_ruler = int.from_bytes(ruler_raw[0x1A:0x1C], "little") & 0xFF if len(ruler_raw) >= 0x1C else 0
    same_family = family_candidate != 0 and family_candidate == family_ruler
    parent_child, older_id = _successor_same_parent_child_08009288(state, candidate, ruler)
    if same_family and parent_child:
        if older_id == int(getattr(ruler, "id")):
            return _age_08008a30(state, candidate) + 201
        return sai._profile_0800837c(state, candidate) + 101
    leadership = sai._officer_effective_leadership_080069d8(candidate)
    charm = sai._officer_effective_charm_08006c64(candidate)
    intelligence = sai._officer_effective_intelligence_08006bac(candidate)
    politics = sai._officer_effective_politics_08006d3c(candidate)
    martial = sai._officer_effective_martial_08006af4(candidate)
    return ((leadership + charm) + ((intelligence + politics + martial) // 3)) // 3


def _successor_candidates_0806565c(state: Any, force: Any, old_ruler_id: int) -> tuple[int, ...]:
    force_id = int(getattr(force, "id")) & 0xFF
    candidates: list[int] = []
    if sai._force_status_gate_08061604(force):
        table = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
        current = scenario_data._runtime_a_table_next_08006880(table, old_ruler_id)
        seen: set[int] = set()
        while current != 0xFFFF:
            if current in seen:
                raise ValueError("0x0806565C wandering candidate chain cycle")
            seen.add(current)
            candidates.append(current)
            current = scenario_data._runtime_a_table_next_08006880(table, current)
        return tuple(candidates)
    for city in _cities(state):
        if _u8(city, 0x18) != force_id:
            continue
        for officer_id in sai._strict_city_owned_officer_ids_080a827c(state, int(getattr(city, "id"))):
            officer = state.get_officer(officer_id)
            if not sai._force_head_officer_08009040(state, officer):
                candidates.append(officer_id)
        if _blocked(city):
            battle = getattr(state, "battle", None)
            current_work = bytes(getattr(battle, "gba_current_city_work_raw", b"")) if battle is not None else b""
            if len(current_work) >= 0x0C:
                for mode in (0, 3):
                    current = int.from_bytes(current_work[mode * 2:mode * 2 + 2], "little")
                    seen: set[int] = set()
                    while current != 0xFFFF:
                        if current in seen:
                            raise ValueError("0x0806565C battle mode-ring cycle")
                        seen.add(current)
                        officer = state.get_officer(current)
                        if sai._officer_owner_force_08006f48(state, current) == force_id and not sai._force_head_officer_08009040(state, officer):
                            candidates.append(current)
                        runtime_b = sai._officer_runtime_b_raw_020159c8(state, current)
                        current = int.from_bytes(runtime_b[0x10:0x12], "little")
    return tuple(dict.fromkeys(candidates))


def _set_runtime_a_flags(state: Any, officer_id: int, *, set_mask: int = 0, clear_mask: int = 0) -> dict[str, int]:
    officer, pointer_id, raw = sai._officer_runtime_a_raw_buffer_for_write_080067c4(state, officer_id)
    before = int.from_bytes(raw[0x0C:0x10], "little")
    after = (before | int(set_mask)) & (~int(clear_mask) & 0xFFFFFFFF)
    raw[0x0C:0x10] = after.to_bytes(4, "little")
    sai._store_officer_runtime_a_raw_080067c4(state, officer, pointer_id, raw)
    return {"officer_id": officer_id, "before": before, "after": after}


def _relocate_successor_to_city_08009d94(state: Any, successor_id: int, target_city_id: int) -> dict[str, Any]:
    successor = state.get_officer(successor_id)
    old_city_id = sai._officer_city_lane_08006dc8(successor)
    if old_city_id == (target_city_id & 0xFF):
        return {"addr": 0x08009D94, "branch": "same_city", "officer_id": successor_id, "city_id": target_city_id}
    status = sai._officer_status_low_nibble_080071e0(state, successor_id)
    if status == 5:
        remove = _remove_from_city_chain(state, old_city_id, successor_id, 0x04)
        city_table = sai._city_runtime_table_raw_for_write_02018588(state)
        runtime_a = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
        runtime_b = sai._officer_runtime_b_table_raw_for_write_020159c8(state)
        insert = scenario_data._insert_officer_into_city_slot5_chain_08009b28(
            city_table,
            runtime_a,
            runtime_b,
            target_city_id,
            successor_id,
            force_head_08009040=False,
        )
        sai._commit_relocate_tables_0800a0bc(
            state,
            city_table,
            runtime_a,
            runtime_b,
            city_ids=(target_city_id,),
            officer_ids=(successor_id,),
        )
        return {"addr": 0x08009D94, "branch": "slot5", "remove": remove, "insert": insert}
    remove = sai.gba_recruit_relocate_owned_remove_surface_08009640(state, old_city_id, successor_id)
    insert = sai.gba_recruit_relocate_city_insert_surface_08009924(state, target_city_id, successor_id)
    old_city = state.get_city(old_city_id)
    old_chain = sai._strict_city_owned_officer_ids_080a827c(state, old_city_id)
    finalize = sai.gba_city_first_officer_finalize_surface_0800947c(state, old_city_id, old_chain[0]) if old_chain else None
    return {"addr": 0x08009D94, "branch": "owned", "remove": remove, "insert": insert, "old_city_finalize": finalize}


def _apply_ruler_succession_08065a9c(state: Any, rng: Any, old_ruler_id: int, settled: bool, successor_choice: Any | None) -> dict[str, Any]:
    old_ruler = state.get_officer(old_ruler_id)
    force_id = sai._officer_owner_force_08006f48(state, old_ruler_id)
    force = state.get_force(force_id)
    city_id = sai._officer_city_lane_08006dc8(old_ruler)
    candidates = _successor_candidates_0806565c(state, force, old_ruler_id)
    scored = tuple(sorted(((candidate_id, _successor_score_080650c0(state, state.get_officer(candidate_id), old_ruler)) for candidate_id in candidates), key=lambda row: -row[1]))
    if not scored:
        neutralize = _neutralize_city_080abf24(state, state.get_city(city_id)) if settled and city_id != 0xFF else None
        retire = sai._force_retire_surface_080658d4(state, force_id)
        _visible(
            state,
            "quarterly_ruler_death_force_extinct",
            0x08065B96,
            message=_format_reference_text(458, _officer_name(state, old_ruler_id)),
            text_ids=(458,),
            force_id=force_id,
            officer_id=old_ruler_id,
        )
        return {"addr": 0x08065A9C, "branch": "no_successor", "force_id": force_id, "candidate_ids": candidates, "neutralize": neutralize, "retire": retire}
    if commands.gba_force_human_by_id_080615d0(state, force_id):
        if not callable(successor_choice):
            raise ValueError("0x08065A9C human successor selection requires an explicit player choice provider")
        selected = int(successor_choice(state, force_id, tuple(row[0] for row in scored))) & 0xFFFF
        if selected not in {row[0] for row in scored}:
            raise ValueError(f"0x08065A9C invalid human successor {selected}")
        choice_branch = "human"
    else:
        selected = scored[0][0]
        choice_branch = "com_first_sorted"
    transfer = sai._duel_item_transfer_surface_0805fb58(state, old_ruler_id, selected)
    flag_clear = sai.gba_officer_runtime_b_flag_clear_surface_08007b58(state, selected, 0x0108)
    word_clear = sai.gba_officer_runtime_b_word08_mask_set_surface_08007d24(state, selected, 0)
    force_flag6 = int(sai._force_flag6_gate_detail_08061630(state, force_id)["return_value"] or 0)
    runtime_flags = _set_runtime_a_flags(state, selected, set_mask=0x01000000 if force_flag6 else 0)
    relocation = None
    if settled:
        sai._set_officer_type_low_nibble_08007210(state, selected, 0)
        sai._set_force_head_officer_080609e4(force, selected)
        relocation = _relocate_successor_to_city_08009d94(state, selected, city_id)
    else:
        _force_chain_remove_08009d64(state, force, old_ruler_id)
        sai._set_officer_type_low_nibble_08007210(state, selected, 0)
        _force_chain_remove_08009d64(state, force, selected)
        table = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
        current_head = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
        scenario_data._set_runtime_a_table_next_080068a4(table, selected, current_head)
        sai._set_force_head_officer_080609e4(force, selected)
        sai._commit_relocate_tables_0800a0bc(state, sai._city_runtime_table_raw_for_write_02018588(state), table, sai._officer_runtime_b_table_raw_for_write_020159c8(state), city_ids=(), officer_ids=(selected,))
        sai.gba_officer_runtime_b_flag_clear_surface_08007b58(state, selected, 0x0400)
    force_raw = bytearray(getattr(force, "gba_runtime_raw_record", b""))
    if len(force_raw) >= 6:
        flags = int.from_bytes(force_raw[0x04:0x06], "little") | 0x0080
        force_raw[0x04:0x06] = flags.to_bytes(2, "little")
        sai._store_force_runtime_raw(force, force_raw)
    return {"addr": 0x08065A9C, "branch": "successor", "choice_branch": choice_branch, "force_id": force_id, "candidate_ids": candidates, "scored_candidates": scored, "selected_successor_id": selected, "item_transfer": transfer, "runtime_b_flag_clear": flag_clear, "runtime_b_word_clear": word_clear, "runtime_a_flags": runtime_flags, "relocation": relocation}


def _automatic_governor_08065e54(state: Any, city_id: int, candidate_ids: tuple[int, ...]) -> dict[str, Any]:
    first = candidate_ids[0]
    if sai._officer_status_low_nibble_080071e0(state, first) == 0:
        trace = sai.gba_officer_runtime_a_0100_set_surface_08007bc8(state, first)
        return {"addr": 0x08065E54, "branch": "first_category_zero", "selected_officer_id": first, "trace": trace}
    best_id = first
    best_score = 0
    priority = 0
    rows: list[dict[str, int]] = []
    for officer_id in candidate_ids:
        officer = state.get_officer(officer_id)
        loyalty = sai._officer_runtime_a_loyalty_08006fc8_state(state, officer_id)
        max5 = sai._candidate_max5_score_0800b004(officer, 0)
        category = sai._officer_status_low_nibble_080071e0(state, officer_id)
        candidate_priority = priority
        candidate_score = loyalty + max5
        if category == 2:
            candidate_priority = 3
        elif category == 1 and priority <= 2:
            candidate_priority = 2
        elif category == 3 and priority <= 1:
            candidate_priority = 1
        elif priority != 0:
            candidate_score = 0
        if candidate_priority != priority:
            priority = candidate_priority
            best_score = candidate_score
            best_id = officer_id
        elif candidate_score >= best_score:
            best_score = candidate_score
            best_id = officer_id
        rows.append({"officer_id": officer_id, "loyalty": loyalty, "max5": max5, "category": category, "priority_after": priority, "score": candidate_score})
    finalize = sai.gba_city_first_officer_finalize_surface_0800947c(state, city_id, best_id)
    return {"addr": 0x08065E54, "branch": "scored", "selected_officer_id": best_id, "rows": tuple(rows), "finalize": finalize}


def _player_governor_08065d48(state: Any, city_id: int, candidate_ids: tuple[int, ...], governor_choice: Any | None) -> dict[str, Any]:
    first = candidate_ids[0]
    if sai._officer_status_low_nibble_080071e0(state, first) == 0:
        trace = sai.gba_officer_runtime_a_0100_set_surface_08007bc8(state, first)
        return {"addr": 0x08065D48, "branch": "first_category_zero", "selected_officer_id": first, "trace": trace}
    if not callable(governor_choice):
        raise ValueError("0x08065D48 human governor selection requires an explicit player choice provider")
    selected = int(governor_choice(state, city_id, candidate_ids)) & 0xFFFF
    if selected not in set(candidate_ids):
        raise ValueError(f"0x08065D48 invalid human governor {selected}")
    finalize = sai.gba_city_first_officer_finalize_surface_0800947c(state, city_id, selected)
    return {"addr": 0x08065D48, "branch": "human_selected", "selected_officer_id": selected, "finalize": finalize}


def _officer_death_cleanup_0800a2f0(
    state: Any,
    officer_id: int,
    *,
    rng: Any | None = None,
    successor_choice: Any | None = None,
) -> dict[str, Any]:
    officer = state.get_officer(officer_id)
    city_id = sai._officer_city_lane_08006dc8(officer)
    owner = sai._officer_owner_force_08006f48(state, officer_id)
    force = state.get_force(owner) if owner != 0xFF else None
    status = sai._officer_status_low_nibble_080071e0(state, officer_id)
    succession = None
    if bool(sai.gba_officer_status_0200_test_surface_08007c38(state, officer_id)["return_value"]):
        remove = sai.gba_recruit_relocate_captive_remove_surface_08009c04(state, city_id, officer_id)
        extra = sai.gba_officer_runtime_b_word08_mask_set_surface_08007d24(state, officer_id, 0)
        branch = "captive"
    elif sai._officer_runtime_a_status_mask_test_080079cc_state(state, officer_id, 0x0080):
        remove = _remove_from_city_chain(state, city_id, officer_id, 0x0A)
        extra = None
        branch = "custom_chain"
    elif status == 6:
        remove = _remove_from_city_chain(state, city_id, officer_id, 0x06)
        extra = _clear_officer_items_0805faa0(state, officer_id)
        branch = "slot6"
    elif status == 5:
        remove = _remove_from_city_chain(state, city_id, officer_id, 0x04)
        extra = _clear_officer_items_0805faa0(state, officer_id)
        branch = "slot5"
    else:
        is_force_head = bool(force is not None and sai._force_head_officer_08009040(state, officer))
        wandering_force = bool(force is not None and sai._force_status_gate_08061604(force))
        if wandering_force:
            remove = None if is_force_head else _force_chain_remove_08009d64(state, force, officer_id)
        elif not sai._officer_runtime_a_status_mask_test_080079cc_state(state, officer_id, 0x0800):
            remove = sai.gba_recruit_relocate_owned_remove_surface_08009640(state, city_id, officer_id)
        else:
            remove = None
        if is_force_head:
            if rng is None:
                raise ValueError("0x0800A2F0 force-head cleanup requires ROM RNG for 0x08065A9C")
            succession = _apply_ruler_succession_08065a9c(
                state,
                rng,
                officer_id,
                not wandering_force,
                successor_choice,
            )
            extra = None
        else:
            head_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) if force is not None else -1
            extra = sai._duel_item_transfer_surface_0805fb58(state, officer_id, head_id) if 1 <= head_id <= 400 and head_id != officer_id else None
        branch = "owned_or_force_chain"
    type_trace = sai._set_officer_type_low_nibble_08007210(state, officer_id, 7)
    officer.is_alive = False
    return {
        "addr": 0x0800A2F0,
        "officer_id": officer_id,
        "branch": branch,
        "remove": remove,
        "extra": extra,
        "succession": succession,
        "type_trace": type_trace,
    }


def _handle_officer_death_08066010(state: Any, rng: Any, officer_id: int, successor_choice: Any | None, governor_choice: Any | None) -> dict[str, Any]:
    officer = state.get_officer(officer_id)
    city_id = sai._officer_city_lane_08006dc8(officer)
    owner = sai._officer_owner_force_08006f48(state, officer_id)
    force = state.get_force(owner) if owner != 0xFF else None
    human = owner != 0xFF and bool(commands.gba_force_human_by_id_080615d0(state, owner))
    category = sai._candidate_sort_category_0800b6e8(state, officer)
    if human and category not in (0, 11):
        suffix = _native_completion_suffix(1312)
        message = "\n".join((
            _format_reference_text(1368, _force_name(state, owner), suffix),
            _format_reference_text(
                1369,
                _force_name(state, owner),
                _format_reference_text(41 + category),
                _officer_name(state, officer_id),
            ),
        ))
        _visible(
            state,
            "quarterly_officer_death",
            0x08066010,
            message=message,
            text_ids=(1368, 1312, 1369, 41 + category),
            force_id=owner,
            officer_id=officer_id,
            city_id=city_id,
            category_0800b6e8=category,
        )
    is_force_head = bool(force is not None and sai._force_head_officer_08009040(state, officer))
    wandering_force_head = bool(is_force_head and sai._force_status_gate_08061604(force))
    if is_force_head:
        _visible(
            state,
            "quarterly_ruler_death",
            0x08065A9C,
            message=_format_reference_text(457, _officer_name(state, officer_id)),
            text_ids=(457,),
            force_id=owner,
            officer_id=officer_id,
            city_id=city_id,
        )
    was_governor = sai._officer_runtime_a_0100_test_08007b9c(officer)
    cleanup = _officer_death_cleanup_0800a2f0(
        state,
        officer_id,
        rng=rng,
        successor_choice=successor_choice,
    )
    succession = cleanup.get("succession")
    governor = None
    if was_governor and not wandering_force_head:
        candidates = sai._strict_city_owned_officer_ids_080a827c(state, city_id)
        if not candidates:
            governor = _neutralize_city_080abf24(state, state.get_city(city_id))
        elif len(candidates) == 1:
            governor = sai.gba_officer_runtime_a_0100_set_surface_08007bc8(state, candidates[0])
            if sai._officer_status_low_nibble_080071e0(state, candidates[0]) != 0:
                city = state.get_city(city_id)
                _visible(
                    state,
                    "quarterly_governor_succession",
                    0x080661B8,
                    message=_format_reference_text(1370, _city_name(city), _officer_name(state, candidates[0])),
                    text_ids=(1370,),
                    city=city,
                    officer_id=candidates[0],
                )
        else:
            sai.gba_officer_runtime_a_0100_clear_surface_08007c00(state, candidates[0])
            governor = _player_governor_08065d48(state, city_id, candidates, governor_choice) if human else _automatic_governor_08065e54(state, city_id, candidates)
    return {
        "addr": 0x08066010,
        "branch": "force_head" if is_force_head else "non_head",
        "officer_id": officer_id,
        "was_governor": was_governor,
        "cleanup": cleanup,
        "succession": succession,
        "governor": governor,
    }


def _process_death_chain_080662c8(state: Any, rng: Any, head_id: int, successor_choice: Any | None, governor_choice: Any | None) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    current = int(head_id) & 0xFFFF
    seen: set[int] = set()
    while current != 0xFFFF:
        if current in seen:
            raise ValueError("0x080662C8 officer chain cycle")
        seen.add(current)
        table = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
        next_id = scenario_data._runtime_a_table_next_08006880(table, current)
        check = _officer_death_due_08065c78(state, rng, current)
        death = _handle_officer_death_08066010(state, rng, current, successor_choice, governor_choice) if check["return_value"] else None
        rows.append({"officer_id": current, "saved_next_id": next_id, "check": check, "death": death})
        current = next_id
    return tuple(rows)


def gba_death_prepass_0806632c(state: Any, rng: Any, *, successor_choice: Any | None = None, governor_choice: Any | None = None) -> dict[str, Any]:
    """Execute the exact city/force chain traversal rooted at 0x0806632C."""
    _require_rng(rng)
    city_rows: list[dict[str, Any]] = []
    for city in _cities(state):
        city_id = int(getattr(city, "id"))
        row: dict[str, Any] = {"city_id": city_id}
        row["slot5"] = _process_death_chain_080662c8(state, rng, sai._city_head_slot5_ff_080a82c4(city), successor_choice, governor_choice)
        row["slot6"] = _process_death_chain_080662c8(state, rng, sai._city_head_slot6_ff_080a8354(city), successor_choice, governor_choice)
        if _owned(city):
            captive_head = sai._city_head_captive_080a830c(city)
            owned_head = sai._city_head_officer_080a827c(city)
            row["captive"] = _process_death_chain_080662c8(state, rng, 0xFFFF if captive_head < 0 else captive_head, successor_choice, governor_choice)
            row["owned"] = _process_death_chain_080662c8(state, rng, 0xFFFF if owned_head < 0 else owned_head, successor_choice, governor_choice)
        city_rows.append(row)
    force_rows: list[dict[str, Any]] = []
    for force_id in range(25):
        if sai._force_missing_valid_word_08061d6c(state, force_id):
            continue
        force = state.get_force(force_id)
        head_id = int(getattr(force, "head_officer_id", getattr(force, "ruler_id", -1))) & 0xFFFF
        row: dict[str, Any] = {"force_id": force_id, "head_officer_id": head_id}
        if sai._force_status_gate_08061604(force):
            row["wandering_head"] = _process_death_chain_080662c8(state, rng, head_id, successor_choice, governor_choice)
        if 21 <= force_id <= 24:
            table = sai._officer_runtime_a_table_raw_for_write_02013a88(state)
            next_id = scenario_data._runtime_a_table_next_08006880(table, head_id)
            row["special_force_tail"] = _process_death_chain_080662c8(state, rng, next_id, successor_choice, governor_choice)
        force_rows.append(row)
    detail = {"addr": 0x0806632C, "city_rows": tuple(city_rows), "force_rows": tuple(force_rows)}
    state.gba_last_death_prepass_0806632c = detail
    return detail


def gba_quarterly_event_root_08069a9c(
    state: Any,
    rng: Any,
    *,
    successor_choice: Any | None = None,
    governor_choice: Any | None = None,
) -> dict[str, Any]:
    """Execute every call in the native 0x08069A9C order."""
    _require_rng(rng)
    month = int(getattr(state, "current_month"))
    if month % 3 != 1:
        raise ValueError(f"0x08069A9C called outside month%3==1 gate: month={month}")
    death = gba_death_prepass_0806632c(
        state,
        rng,
        successor_choice=successor_choice,
        governor_choice=governor_choice,
    )
    rebellion = sai.gba_periodic_rebellion_event_dispatch_surface_08069aa4(state, rng)
    order = (
        death,
        rebellion,
        gba_citizen_revolt_080678e8(state, rng),
        gba_illness_08067d28(state, rng),
        gba_epidemic_quarter_zero_reset_08067d98(state),
        gba_epidemic_08068370(state, rng),
        gba_locust_080687fc(state, rng),
        gba_typhoon_08068b30(state, rng),
        gba_flood_08068f6c(state, rng),
        gba_bumper_harvest_08069000(state, rng),
        gba_poor_harvest_080691b0(state, rng),
        gba_quarter_two_cleanup_080692fc(state),
        gba_quarter_three_cleanup_08069344(state),
        gba_volunteer_080695c8(state, rng),
        gba_resource_shortage_08069644(state, rng),
        gba_special_force_relation_refresh_080699f8(state, rng),
    )
    detail = {
        "addr": GBA_QUARTERLY_EVENT_ROOT_ADDR,
        "monthly_gate_call_site": 0x08062F52,
        "year": int(getattr(state, "current_year")),
        "month": month,
        "quarter": (month - 1) // 3,
        "call_order": tuple(int(row["addr"]) for row in order),
        "calls": order,
        "control_flow_executable": True,
        "native_call_pending": False,
    }
    state.gba_last_quarterly_event_root_08069a9c = detail
    history = list(getattr(state, "gba_quarterly_event_history_08069a9c", []) or [])
    history.append(detail)
    state.gba_quarterly_event_history_08069a9c = history[-64:]
    return detail


__all__ = [
    "GBA_QUARTERLY_EVENT_ROOT_ADDR",
    "GBA_EPIDEMIC_CHANCE_TABLE_081F6A22",
    "GBA_LOCUST_RESOURCE_FACTOR_TABLE_081F6A2A",
    "GBA_LOCUST_CHANCE_TABLE_081F6B0C",
    "GBA_FLOOD_REGION_TABLE_081F6B4C",
    "gba_death_prepass_0806632c",
    "gba_citizen_revolt_080678e8",
    "gba_illness_08067d28",
    "gba_epidemic_quarter_zero_reset_08067d98",
    "gba_epidemic_08068370",
    "gba_locust_080687fc",
    "gba_typhoon_08068b30",
    "gba_flood_08068f6c",
    "gba_bumper_harvest_08069000",
    "gba_poor_harvest_080691b0",
    "gba_quarter_two_cleanup_080692fc",
    "gba_quarter_three_cleanup_08069344",
    "gba_volunteer_080695c8",
    "gba_resource_shortage_08069644",
    "gba_special_force_relation_refresh_080699f8",
    "gba_quarterly_event_root_08069a9c",
]
