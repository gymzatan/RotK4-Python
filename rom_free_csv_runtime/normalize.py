"""Strict ROM-width normalization and state-link repair for byte alignment."""

from __future__ import annotations

try:
    from .cpu_math import clamp, u8, u16
    from .rom_caps import (
        CITY_DEV_MAX, CITY_COMMERCE_MAX, CITY_TECH_MAX, CITY_DEFENSE_MAX,
        CITY_DEFENSE_NO_WALL, CITY_FLOOD_MAX, CITY_LOYALTY_MAX, CITY_POP_MAX,
        CITY_DRAFT_MAX, CITY_GOLD_MAX, CITY_FOOD_MAX, CITY_HORSES_MAX,
        CITY_CROSSBOWS_MAX, CITY_STRONG_CROSSBOWS_MAX, CITY_AUTO_CROSSBOWS_MAX,
        CITY_RAM_MAX, CITY_CATAPULT_MAX, OFFICER_LOYALTY_MAX, OFFICER_MORALE_MAX,
        OFFICER_TRAINING_MAX, OFFICER_SOLDIERS_MAX, FORCE_TURN_DAYS_MAX,
    )
    from .structures import (
        City, Officer, Force, GameState, CityTask, CityPolicyTask,
        CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH,
        CITY_POLICY_INVESTMENT_MAX,
    )
except Exception:  # standalone uploaded-file layout
    def clamp(value: int, lo: int, hi: int) -> int:  # type: ignore
        return max(int(lo), min(int(hi), int(value)))
    def u8(value: int) -> int:  # type: ignore
        return max(0, int(value)) & 0xFF
    def u16(value: int) -> int:  # type: ignore
        return max(0, int(value)) & 0xFFFF

    CITY_DEV_MAX = 200
    CITY_COMMERCE_MAX = 200
    CITY_TECH_MAX = 200
    CITY_DEFENSE_MAX = 200
    CITY_DEFENSE_NO_WALL = 0xFF
    CITY_FLOOD_MAX = 100
    CITY_LOYALTY_MAX = 100
    CITY_POP_MAX = 30000
    CITY_DRAFT_MAX = 9999
    CITY_GOLD_MAX = 50000
    CITY_FOOD_MAX = 50000
    CITY_HORSES_MAX = 9999
    CITY_CROSSBOWS_MAX = 9999
    CITY_STRONG_CROSSBOWS_MAX = 9999
    CITY_AUTO_CROSSBOWS_MAX = 9999
    CITY_RAM_MAX = 100
    CITY_CATAPULT_MAX = 100
    OFFICER_LOYALTY_MAX = 255
    OFFICER_MORALE_MAX = 100
    OFFICER_TRAINING_MAX = 100
    OFFICER_SOLDIERS_MAX = 9999 * 100
    FORCE_TURN_DAYS_MAX = 30

    from structures import (  # type: ignore
        City, Officer, Force, GameState, CityTask, CityPolicyTask,
        CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH,
        CITY_POLICY_INVESTMENT_MAX,
    )



# GBA strategy 埋伏 / 内应 marker (`0x08008F24` flag test).
# Foreign-force officers carrying this flag may be stationed in an enemy city
# as hidden moles and must not be removed by link repair.
GBA_AMBUSH_MOLE_FLAG = 0x0008
GBA_CITY_RUNTIME_RECORD_SIZE = 0x5C
GBA_CITY_SOLDIERS_OFFSET = 0x16


def _is_gba_ambush_mole(officer) -> bool:
    return bool(int(getattr(officer, "item_flags", 0)) & GBA_AMBUSH_MOLE_FLAG)


def _raw_bytes(value, size: int) -> bytes:
    if isinstance(value, str):
        try:
            value = bytes.fromhex(value)
        except ValueError:
            value = b""
    elif isinstance(value, bytearray):
        value = bytes(value)
    elif isinstance(value, memoryview):
        value = value.tobytes()
    elif not isinstance(value, bytes):
        value = b""
    raw = bytes(value[:size])
    return raw + bytes(max(0, int(size) - len(raw)))


def _exact_raw_or_empty(value, size: int, label: str) -> bytes:
    if value in (b'', '', None):
        return b''
    if isinstance(value, str):
        try:
            raw = bytes.fromhex(value)
        except ValueError as exc:
            raise ValueError(f'{label} must be hexadecimal text or bytes-like') from exc
    elif isinstance(value, bytearray):
        raw = bytes(value)
    elif isinstance(value, memoryview):
        raw = value.tobytes()
    elif isinstance(value, bytes):
        raw = value
    else:
        raise TypeError(f'{label} must be bytes-like or hexadecimal text')
    if len(raw) != int(size):
        raise ValueError(
            f'{label} must be empty or exactly 0x{int(size):X} bytes, got 0x{len(raw):X}'
        )
    return raw


def _slot_i(value: int, bits: int) -> int:
    value = int(value)
    if value < 0:
        return -1
    mask = (1 << int(bits)) - 1
    return value & mask


def _sync_city_soldiers_raw_080a8724(city: City, soldiers_100: int) -> None:
    value = clamp(int(soldiers_100), 0, CITY_DRAFT_MAX)
    city.draft_pool = int(value)
    raw = bytearray(_raw_bytes(getattr(city, "gba_runtime_raw_record", b""), GBA_CITY_RUNTIME_RECORD_SIZE))
    raw[GBA_CITY_SOLDIERS_OFFSET] = value & 0xFF
    raw[GBA_CITY_SOLDIERS_OFFSET + 1] = (value >> 8) & 0xFF
    city.gba_runtime_raw_record = bytes(raw[:GBA_CITY_RUNTIME_RECORD_SIZE])


def _ensure_policy_tasks(city: City) -> list[CityPolicyTask]:
    by_kind: dict[int, CityPolicyTask] = {}
    for task in list(getattr(city, "policy_tasks", []) or []):
        if isinstance(task, CityPolicyTask) and int(task.kind) in (CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH):
            by_kind[int(task.kind)] = task
    out: list[CityPolicyTask] = []
    for kind in (CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH):
        task = by_kind.get(kind) or CityPolicyTask(kind=kind)
        task.kind = int(kind)
        task.investment = clamp(int(getattr(task, "investment", 0)), 0, CITY_POLICY_INVESTMENT_MAX)
        task.officer1_id = int(getattr(task, "officer1_id", -1))
        task.officer2_id = int(getattr(task, "officer2_id", -1))
        out.append(task)
    city.policy_tasks = out
    return out


def normalize_city(city: City) -> None:
    city.force_id = int(getattr(city, "force_id", -1))
    city.governor_id = int(getattr(city, "governor_id", -1))
    if hasattr(city, "delegate_type"):
        city.delegate_type = 1 if int(getattr(city, "delegate_type", 0)) else 0
    if hasattr(city, "gba_delegate_mode"):
        city.gba_delegate_mode = u8(getattr(city, "gba_delegate_mode", 0)) & 0x03
    city.population = clamp(int(getattr(city, "population", 0)), 0, CITY_POP_MAX)
    city.gold = clamp(int(getattr(city, "gold", 0)), 0, CITY_GOLD_MAX)
    city.food = clamp(int(getattr(city, "food", 0)), 0, CITY_FOOD_MAX)
    city.loyalty_people = clamp(int(getattr(city, "loyalty_people", 0)), 0, CITY_LOYALTY_MAX)
    city.development = clamp(int(getattr(city, "development", 0)), 0, CITY_DEV_MAX)
    city.commerce = clamp(int(getattr(city, "commerce", 0)), 0, CITY_COMMERCE_MAX)
    city.tech = clamp(int(getattr(city, "tech", 0)), 0, CITY_TECH_MAX)
    d = int(getattr(city, "defense_level", 0))
    city.set_defense_level(CITY_DEFENSE_NO_WALL if d == CITY_DEFENSE_NO_WALL else clamp(d, 0, CITY_DEFENSE_MAX))
    city.flood_control = clamp(int(getattr(city, "flood_control", 0)), 0, CITY_FLOOD_MAX)
    city.horses = clamp(int(getattr(city, "horses", 0)), 0, CITY_HORSES_MAX)
    city.crossbows = clamp(int(getattr(city, "crossbows", 0)), 0, CITY_CROSSBOWS_MAX)
    city.strong_crossbows = clamp(int(getattr(city, "strong_crossbows", 0)), 0, CITY_STRONG_CROSSBOWS_MAX)
    city.auto_crossbows = clamp(int(getattr(city, "auto_crossbows", 0)), 0, CITY_AUTO_CROSSBOWS_MAX)
    city.battering_rams = clamp(int(getattr(city, "battering_rams", 0)), 0, CITY_RAM_MAX)
    city.catapults = clamp(int(getattr(city, "catapults", 0)), 0, CITY_CATAPULT_MAX)
    _sync_city_soldiers_raw_080a8724(city, int(getattr(city, "draft_pool", 0)))
    slots = [u8(v) for v in list(getattr(city, "static_neighbor_slots", []) or [])[:6]]
    while len(slots) < 6:
        slots.append(0xFF)
    city.static_neighbor_slots = slots
    for attr in ("merchant_static_flags", "rice_sell_rate", "rice_buy_rate", "xbow_price", "strong_xbow_price", "horse_price", "map_flags", "yearly_dev_rate", "yearly_aux_rate", "land_rating", "pop_rating", "food_rating", "runtime_15", "toboku", "sanzoku", "city_class", "delegate_type", "gba_delegate_mode"):
        if hasattr(city, attr):
            setattr(city, attr, u8(getattr(city, attr, 0)))
    for attr in ("rice_sell_quota", "rice_buy_quota", "horse_quota", "xbow_quota", "strong_xbow_quota", "merchant_bits", "runtime_flags_58", "manufacture_count", "food_produced", "harvest_flags", "flags_55", "runtime_0b", "runtime_0d", "gba_runtime_tail_5a", "gba_city_command_dirty_flags"):
        if hasattr(city, attr):
            setattr(city, attr, u16(getattr(city, attr, 0)))
    city.wall_flag = 1 if int(getattr(city, "wall_flag", 0)) else 0
    city.fortified_flag = 1 if int(getattr(city, "fortified_flag", 0)) else 0
    for attr in ("next_owned_city_id", "frontier_tribe_slot_link_id"):
        if hasattr(city, attr):
            setattr(city, attr, _slot_i(getattr(city, attr, -1), 8))
    for attr in ("head_owned_officer_id", "head_slot5_ff_officer_id", "head_slot6_ff_officer_id", "head_captive_officer_id", "city_military_advisor_cache_id", "city_civil_officer_cache_id"):
        if hasattr(city, attr):
            setattr(city, attr, _slot_i(getattr(city, attr, -1), 16))
    city.gba_runtime_raw_record = _raw_bytes(getattr(city, "gba_runtime_raw_record", b""), 0x5C)
    if hasattr(city, "gba_saved_city_work_raw"):
        city.gba_saved_city_work_raw = _raw_bytes(getattr(city, "gba_saved_city_work_raw", b""), 0x64)
    for attr in (
        "gba_saved_city_work_flags",
        "gba_saved_city_work_weather",
        "gba_saved_city_work_weather_lock_counter",
        "gba_saved_city_work_wind_lock_counter",
        "gba_saved_city_work_mode_flag",
    ):
        if hasattr(city, attr):
            setattr(city, attr, u8(getattr(city, attr, 0)))
    if hasattr(city, "gba_saved_city_work_map_class"):
        city.gba_saved_city_work_map_class = int(getattr(city, "gba_saved_city_work_map_class", -1))
        if city.gba_saved_city_work_map_class >= 0:
            city.gba_saved_city_work_map_class &= 0xFF
    if hasattr(city, "gba_saved_city_work_env_flags"):
        city.gba_saved_city_work_env_flags = u16(getattr(city, "gba_saved_city_work_env_flags", 0))
    city.tasks = [t for t in list(getattr(city, "tasks", []) or []) if isinstance(t, CityTask)]
    if hasattr(city, "domestic_param_cache"):
        cache = int(getattr(city, "domestic_param_cache", 20))
        city.domestic_param_cache = u8(cache if cache > 0 else 20)
    _ensure_policy_tasks(city)


def normalize_officer(officer: Officer) -> None:
    officer.force_id = int(getattr(officer, "force_id", -1))
    officer.city_id = int(getattr(officer, "city_id", -1))
    officer.loyalty = clamp(int(getattr(officer, "loyalty", 0)), 0, OFFICER_LOYALTY_MAX)
    officer.morale = clamp(int(getattr(officer, "morale", 0)), 0, OFFICER_MORALE_MAX)
    officer.training = clamp(int(getattr(officer, "training", 0)), 0, OFFICER_TRAINING_MAX)
    officer.unit_soldiers = clamp(int(getattr(officer, "unit_soldiers", 0)), 0, OFFICER_SOLDIERS_MAX)
    officer.runtime_flags = u16(getattr(officer, "runtime_flags", 0))
    officer.item_flags = u16(getattr(officer, "item_flags", 0))
    if hasattr(officer, "battle_status_flags"):
        officer.battle_status_flags = u16(getattr(officer, "battle_status_flags", 0))
    if hasattr(officer, "battle_duel_status_code"):
        officer.battle_duel_status_code = u8(getattr(officer, "battle_duel_status_code", 0))
    officer.compatibility = clamp(int(getattr(officer, "compatibility", 75)), 0, 149)
    officer.civil_experience = u16(getattr(officer, "civil_experience", 0))
    officer.status_b03 = u8(getattr(officer, "status_b03", 0xFF))
    officer.status_b04 = u8(getattr(officer, "status_b04", 0))
    officer.status_b09 = u8(getattr(officer, "status_b09", 0xFF))
    for attr in ("training_initial_months_cache", "manufacture_initial_months_cache", "battle_runtime_b16", "battle_runtime_b17", "battle_runtime_b18", "city4_monthly_gain_side_effect", "battle_side_cost_byte", "gba_assignment_result_code", "profile_family_id", "profile_personality_byte"):
        if hasattr(officer, attr):
            setattr(officer, attr, u8(getattr(officer, attr, 0)))
    for attr in ("battle_runtime_b14", "battle_runtime_b15", "assigned_area_id", "gba_assignment_result_kind", "gba_assignment_result_area", "battle_entry_battle_class", "battle_entry_lane_value", "battle_runtime_x", "battle_runtime_y"):
        if hasattr(officer, attr):
            value = int(getattr(officer, attr, -1))
            setattr(officer, attr, -1 if value < 0 else u8(value))
    for attr in ("linked_root_officer_id", "linked_next_officer_id", "battle_runtime_mode_next_officer_id", "battle_runtime_b12", "battle_runtime_flags1a", "gba_runtime_a_next_officer_id", "gba_profile_index"):
        if hasattr(officer, attr):
            setattr(officer, attr, _slot_i(getattr(officer, attr, -1), 16))
    officer.gba_runtime_a_capability_flags = int(getattr(officer, "gba_runtime_a_capability_flags", 0)) & 0xFFFFFFFF
    officer.profile_hidden_traits_word = u16(getattr(officer, "profile_hidden_traits_word", 0))
    officer.gba_runtime_a_raw_record = _raw_bytes(getattr(officer, "gba_runtime_a_raw_record", b""), 0x14)
    for attr in ("gba_mole_owner_force_id", "gba_mole_cover_force_id", "gba_mole_origin_city_id", "gba_mole_target_city_id"):
        if hasattr(officer, attr):
            setattr(officer, attr, _slot_i(getattr(officer, attr, -1), 16))
    officer.gba_runtime_b_raw_record = _raw_bytes(getattr(officer, "gba_runtime_b_raw_record", b""), 0x1C)
    officer.gba_profile_raw_record = _raw_bytes(getattr(officer, "gba_profile_raw_record", b""), 0x24)
    officer.citydev_action_flag = bool(getattr(officer, "citydev_action_flag", False))
    officer.has_acted = bool(getattr(officer, "has_acted", False))


def normalize_force(force: Force) -> None:
    force.id = int(getattr(force, "id", -1))
    force.ruler_id = int(getattr(force, "ruler_id", -1))
    force.capital_city_id = int(getattr(force, "capital_city_id", -1))
    force.cities = [int(v) for v in list(getattr(force, "cities", []) or []) if int(v) >= 0]
    force.officers = [int(v) for v in list(getattr(force, "officers", []) or []) if int(v) >= 0]
    force.turn_days_used = clamp(int(getattr(force, "turn_days_used", 0)), 0, FORCE_TURN_DAYS_MAX)
    force.head_officer_id = _slot_i(getattr(force, "head_officer_id", -1), 16)
    force.head_city_id = _slot_i(getattr(force, "head_city_id", -1), 8)
    fsum = int(getattr(force, "force_soldiers_100_total", 0))
    force.force_soldiers_100_total = u16(fsum)
    force.com_alliance_target_force_slot = _slot_i(getattr(force, "com_alliance_target_force_slot", -1), 8)
    force.com_attack_target_force_slot = _slot_i(getattr(force, "com_attack_target_force_slot", -1), 8)
    force.force_composite_summary = u16(getattr(force, "force_composite_summary", 0))
    if hasattr(force, "break_alliance_marker_0a"):
        force.break_alliance_marker_0a = u8(getattr(force, "break_alliance_marker_0a", 0))
    force.target_force_slot = _slot_i(getattr(force, "target_force_slot", -1), 8)
    force.target_city_id = _slot_i(getattr(force, "target_city_id", -1), 8)
    force.wandering_pending_city_id = _slot_i(getattr(force, "wandering_pending_city_id", -1), 8)
    for attr in ("wandering_pending_city_gold", "wandering_pending_city_food", "wandering_pending_city_metric", "wandering_pending_city_sanzoku", "wandering_pending_city_toboku", "diplomacy_descriptor_field"):
        setattr(force, attr, u16(getattr(force, attr, 0)))
    rel_in = getattr(force, "directed_relations", {}) or {}
    clean: dict[int, int] = {}
    if isinstance(rel_in, dict):
        for k, v in rel_in.items():
            key = int(k)
            if 0 <= key < 21:
                clean[key] = u8(v)
    force.directed_relations = clean
    terms_in = getattr(force, "alliance_terms", {}) or {}
    terms: dict[int, int] = {}
    if isinstance(terms_in, dict):
        for k, v in terms_in.items():
            key = int(k)
            raw = u8(v)
            if 0 <= key < 21 and (raw & 0x3F):
                terms[key] = raw
    force.alliance_terms = terms
    reports_in = getattr(force, "city_report_levels", {}) or {}
    reports: dict[int, int] = {}
    if isinstance(reports_in, dict):
        for k, v in reports_in.items():
            key = int(k)
            if 0 <= key < 43:
                reports[key] = u8(v)
    force.city_report_levels = reports
    # Keep the high-level allied list synchronized with nonzero GBA term bytes.
    allies = {int(v) for v in list(getattr(force, "allied_with", []) or []) if int(v) >= 0}
    allies.update(terms.keys())
    force.allied_with = sorted(allies)
    force.at_war_with = sorted({int(v) for v in list(getattr(force, "at_war_with", []) or []) if int(v) >= 0})
    force.gba_runtime_raw_record = _raw_bytes(getattr(force, "gba_runtime_raw_record", b""), 0x38)


def _get_officer(state: GameState, oid: int):
    getter = getattr(state, "get_officer", None)
    if callable(getter):
        return getter(int(oid))
    for off in list(getattr(state, "officers", []) or []):
        if int(getattr(off, "id", -1)) == int(oid):
            return off
    return None


def _sync_city_garrison_summary(state: GameState, city: City) -> None:
    total = 0
    for oid in list(getattr(city, "stationed_officers", []) or []):
        off = _get_officer(state, int(oid))
        if (
            off is not None
            and bool(getattr(off, "is_alive", True))
            and not bool(getattr(off, "is_captured", False))
            and int(getattr(off, "city_id", -1)) == int(city.id)
            and (int(getattr(city, "force_id", -1)) < 0 or int(getattr(off, "force_id", -2)) == int(getattr(city, "force_id", -1)))
        ):
            total += max(0, int(getattr(off, "unit_soldiers", 0)))
    _sync_city_soldiers_raw_080a8724(city, total // 100)


def _mirror_city_records_to_table(state: GameState) -> None:
    """Mirror every city object's full runtime record into the central city
    runtime table so ``city.gba_runtime_raw_record`` and
    ``state.gba_city_runtime_table_raw`` stay byte-identical.

    The ROM keeps a single city runtime table.  The Python model splits it into
    the per-city object record (the live authoritative state that gameplay
    mutates -- soldiers +0x16, gold +0x12, food +0x14, population +0x10, office
    slots +0x0C/+0x0E, ...) and the central ``gba_city_runtime_table_raw`` table,
    which is materialized once at scenario load and then only selectively
    patched, so its live columns drift.  The battle retreat-city selector
    (``0x080A8724`` via ``0x08057AA8``) reads the central table and requires it
    to match the object mirror, so refresh the whole record here.  Structural
    columns (next-city +0x00, owned-officer head +0x02/+0x03, owner +0x18) are
    already kept equal to the object by their own table-committing paths, so
    copying the full record leaves them unchanged and only re-syncs the drifting
    live columns.
    """
    table = getattr(state, "gba_city_runtime_table_raw", b"")
    if not isinstance(table, (bytes, bytearray)) or not table:
        return
    tbl = bytearray(table)
    changed = False
    for city in list(getattr(state, "cities", []) or []):
        cid = int(getattr(city, "id", -1))
        if cid < 0:
            continue
        off = cid * GBA_CITY_RUNTIME_RECORD_SIZE
        if off + GBA_CITY_RUNTIME_RECORD_SIZE > len(tbl):
            continue
        raw = _raw_bytes(getattr(city, "gba_runtime_raw_record", b""), GBA_CITY_RUNTIME_RECORD_SIZE)
        if tbl[off:off + GBA_CITY_RUNTIME_RECORD_SIZE] != raw:
            tbl[off:off + GBA_CITY_RUNTIME_RECORD_SIZE] = raw
            changed = True
    if changed:
        state.gba_city_runtime_table_raw = bytes(tbl)


def _mirror_officer_runtime_b_to_table(state: GameState) -> None:
    """Sync the strategic officer runtime-B task fields into the central table and
    the per-officer raw-record cache so the two mirrors match before a battle.

    High-level Python commands (in ``commands.py`` and ``annual.py``) assign
    strategic task state by modifying attributes such as ``status_b03``,
    ``status_b04``, and ``assigned_area_id`` directly on the ``Officer`` object;
    they do not pack the ``0x020159C8`` table or the object ``gba_runtime_b_raw_record``.
    The battle runtime-B preflights (``0x0805AD1C`` and the other
    ``record/table mirrors diverged`` checks) reject any object/table mismatch.

    Only the strategic task columns (``+0x03``/``+0x04``/``+0x05``) are re-derived
    from attributes here; the battle-transient columns (mode-next ``+0x0C``,
    linked-next ``+0x0E``, troops ``+0x12``, readiness/wait/flags ``+0x14``..``+0x1A``)
    are owned by the battle materialize/apply paths and must not be repacked, or
    a stale ``battle_runtime_b12`` would clobber the live troop count.  After the
    table columns are refreshed, each officer's raw record is re-synced from its
    table slice so both mirrors match byte-for-byte across every column.
    """
    try:
        from .officer_runtime import (
            pack_gba_officer_runtime_b_record,
            GBA_OFFICER_RUNTIME_B_STRIDE,
            GBA_OFFICER_RUNTIME_B_TABLE_SIZE,
            GBA_OFFICER_RUNTIME_ID_MIN,
            GBA_OFFICER_RUNTIME_ID_MAX,
        )
    except Exception:
        return
    base = bytes(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b"")
    if len(base) != int(GBA_OFFICER_RUNTIME_B_TABLE_SIZE):
        return
    stride = int(GBA_OFFICER_RUNTIME_B_STRIDE)
    id_min = int(GBA_OFFICER_RUNTIME_ID_MIN)
    id_max = int(GBA_OFFICER_RUNTIME_ID_MAX)
    strategic_task_offsets = (0x03, 0x04, 0x05)
    tbl = bytearray(base)
    present = []
    for officer in list(getattr(state, "officers", []) or []):
        oid = int(getattr(officer, "id", -1))
        if not id_min <= oid <= id_max:
            continue
        start = (oid - id_min) * stride
        if start + stride > len(tbl):
            continue
        slc = bytes(tbl[start:start + stride])
        packed = pack_gba_officer_runtime_b_record(officer, state, base_record=slc)
        for off in strategic_task_offsets:
            tbl[start + off] = packed[off]
        present.append((officer, start))
    state.gba_officer_runtime_b_table_raw = bytes(tbl)
    for officer, start in present:
        officer.gba_runtime_b_raw_record = bytes(tbl[start:start + stride])


def repair_state_links(state: GameState) -> dict[str, int]:
    counts = {"force_cities": 0, "force_officers": 0, "city_officers": 0, "policy_slots": 0, "governors": 0, "draft_pool": 0, "officer_status_b09": 0}
    cities = {int(c.id): c for c in list(getattr(state, "cities", []) or [])}
    forces = {int(f.id): f for f in list(getattr(state, "forces", []) or [])}
    officers = {int(o.id): o for o in list(getattr(state, "officers", []) or [])}
    for force in forces.values():
        wanted_cities = sorted(cid for cid, city in cities.items() if int(getattr(city, "force_id", -1)) == int(force.id))
        if list(getattr(force, "cities", [])) != wanted_cities:
            force.cities = wanted_cities; counts["force_cities"] += 1
        wanted_officers = sorted(
            oid for oid, off in officers.items()
            if int(getattr(off, "force_id", -1)) == int(force.id)
            and bool(getattr(off, "is_alive", True))
            and not bool(getattr(off, "is_captured", False))
        )
        if list(getattr(force, "officers", [])) != wanted_officers:
            force.officers = wanted_officers; counts["force_officers"] += 1
    for city in cities.values():
        valid: list[int] = []
        for oid in list(getattr(city, "stationed_officers", []) or []):
            off = officers.get(int(oid))
            if off is None or not bool(getattr(off, "is_alive", True)) or bool(getattr(off, "is_captured", False)):
                continue
            if int(getattr(off, "city_id", -1)) != int(city.id):
                continue
            if int(city.force_id) >= 0 and int(getattr(off, "force_id", -1)) != int(city.force_id) and not _is_gba_ambush_mole(off):
                continue
            if int(getattr(off, "status_b09", 0xFF)) != (int(city.id) & 0xFF):
                off.status_b09 = int(city.id) & 0xFF
                counts["officer_status_b09"] += 1
            if int(oid) not in valid:
                valid.append(int(oid))
        if list(getattr(city, "stationed_officers", [])) != valid:
            city.stationed_officers = valid; counts["city_officers"] += 1
        owner_valid = [
            oid for oid in valid
            if int(getattr(officers.get(int(oid)), "force_id", -1)) == int(getattr(city, "force_id", -2))
        ]
        if int(getattr(city, "governor_id", -1)) not in owner_valid:
            city.governor_id = owner_valid[0] if owner_valid else -1; counts["governors"] += 1
        for task in _ensure_policy_tasks(city):
            for attr in ("officer1_id", "officer2_id"):
                oid = int(getattr(task, attr, -1))
                if oid >= 0 and oid not in owner_valid:
                    setattr(task, attr, -1); counts["policy_slots"] += 1
        before = int(getattr(city, "draft_pool", 0))
        _sync_city_garrison_summary(state, city)
        if int(city.draft_pool) != before:
            counts["draft_pool"] += 1
    _mirror_city_records_to_table(state)
    return counts


def audit_state_links(state: GameState) -> dict[str, int]:
    return repair_state_links(state)


def describe_state_link_repair(changes: dict[str, int]) -> list[str]:
    return [f"{k}: {v}" for k, v in sorted((changes or {}).items()) if int(v) != 0]



def normalize_battle_state(battle) -> None:
    """Clamp and sync modeled GBA local-war weather/wind raw mirrors."""
    if battle is None:
        return
    battle.map_width = 20
    battle.map_height = 11
    for _attr, _size in (
        ('terrain_raw_layer', 20 * 11),
        ('terrain_low_layer', 20 * 11),
        ('terrain_high_layer', 20 * 11),
        ('gba_current_city_work_raw', 0x64),
    ):
        if hasattr(battle, _attr):
            _raw = getattr(battle, _attr, b'')
            setattr(battle, _attr, _raw_bytes(_raw, _size) if _raw else b'')
    if hasattr(battle, 'gba_current_battle_work_raw'):
        battle.gba_current_battle_work_raw = _exact_raw_or_empty(
            getattr(battle, 'gba_current_battle_work_raw', b''),
            0x1F8,
            'BattleState gba_current_battle_work_raw',
        )
    for _attr in ('gba_current_city_work_summary', 'gba_current_battle_work_summary', 'gba_battle_terrain_snapshot_summary'):
        if hasattr(battle, _attr) and not isinstance(getattr(battle, _attr, {}), dict):
            setattr(battle, _attr, {})
    battle.weather = clamp(int(getattr(battle, "weather", 0)), 0, 4)
    battle.wind_direction = clamp(int(getattr(battle, "wind_direction", 0)), 0, 5)
    ws = int(getattr(battle, "wind_state", 2))
    battle.wind_state = ws if ws in (0, 1, 2) else 2
    battle.weather_locked = bool(getattr(battle, "weather_locked", False))
    battle.wind_locked = bool(getattr(battle, "wind_locked", False))
    weather_counter = u8(getattr(
        battle,
        "weather_lock_counter_0200f3fa",
        getattr(battle, "gba_weather_lock_counter_0200f3ec0e", getattr(battle, "weather_lock_turns", 0)),
    ))
    wind_counter = u8(getattr(
        battle,
        "wind_lock_counter_0200f3fb",
        getattr(battle, "gba_wind_lock_counter_0200f3ec0f", getattr(battle, "wind_lock_turns", 0)),
    ))
    battle.weather_lock_turns = weather_counter
    battle.wind_lock_turns = wind_counter
    battle.weather_lock_counter_0200f3fa = weather_counter
    battle.wind_lock_counter_0200f3fb = wind_counter
    battle.gba_weather_lock_counter_0200f3ec0e = weather_counter
    battle.gba_wind_lock_counter_0200f3ec0f = wind_counter
    flags = u16(getattr(
        battle,
        "battle_environment_flags_0200f3ec_12",
        getattr(battle, "gba_battle_status_flags_0200f3ec12", 0),
    ))
    flags &= ~(0x0040 | 0x0080)
    if battle.weather_locked:
        flags |= 0x0040
    if battle.wind_locked:
        flags |= 0x0080
    battle.battle_environment_flags_0200f3ec_12 = flags
    battle.gba_battle_status_flags_0200f3ec12 = flags

    # GBA route-score work over 0x0200F03C / 0x0200F3C4.
    route_grid = tuple(int(v) & 0xFFFF for v in list(getattr(battle, 'route_score_grid', ()) or ()))
    if len(route_grid) > 220:
        route_grid = route_grid[:220]
    battle.route_score_grid = route_grid
    rev = tuple(int(v) & 0xFF for v in list(getattr(battle, 'route_reverse_dir_buffer', ()) or ()))
    if len(rev) > 0x14:
        rev = rev[:0x14]
    battle.route_reverse_dir_buffer = rev
    if not isinstance(getattr(battle, 'route_work_snapshot', {}), dict):
        battle.route_work_snapshot = {}
    if not isinstance(getattr(battle, 'last_route_build', {}), dict):
        battle.last_route_build = {}
    if not isinstance(getattr(battle, 'last_reverse_path', {}), dict):
        battle.last_reverse_path = {}
    if not isinstance(getattr(battle, 'last_battle_move', {}), dict):
        battle.last_battle_move = {}
    if not isinstance(getattr(battle, 'battle_move_history', []), list):
        battle.battle_move_history = []
    else:
        battle.battle_move_history = list(getattr(battle, 'battle_move_history', []) or [])[-32:]
    for attr in ('last_battle_contact', 'last_battle_attack', 'last_weather_change', 'last_wind_change', 'last_status_decay', 'last_fire_clear', 'last_gate_repair'):
        if not isinstance(getattr(battle, attr, {}), dict):
            setattr(battle, attr, {})
    for attr in ('battle_contact_history', 'battle_attack_history', 'weather_change_history', 'wind_change_history', 'status_decay_history', 'fire_clear_history', 'gate_repair_history'):
        if not isinstance(getattr(battle, attr, []), list):
            setattr(battle, attr, [])
        else:
            setattr(battle, attr, list(getattr(battle, attr, []) or [])[-32:])
    for unit in list(getattr(battle, 'units', []) or []):
        if hasattr(unit, 'battle_status_flags'):
            unit.battle_status_flags = u16(getattr(unit, 'battle_status_flags', 0))
    cells = []
    for item in list(getattr(battle, 'engineering_hazard_cells', ()) or ()):
        try:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                x, y = int(item[0]), int(item[1])
            else:
                idx = int(item)
                x, y = idx % 20, idx // 20
            if 0 <= x < 20 and 0 <= y < 11 and not (y == 10 and (x & 1)):
                cells.append((x, y))
        except Exception:
            continue
    battle.engineering_hazard_cells = tuple(sorted(set(cells)))
    if hasattr(battle, 'gate_state_0200f3ec11'):
        battle.gate_state_0200f3ec11 = u8(getattr(battle, 'gate_state_0200f3ec11', 0))
    if hasattr(battle, 'gate_cap_081e3938'):
        cap = u8(getattr(battle, 'gate_cap_081e3938', 100))
        battle.gate_cap_081e3938 = cap if cap > 0 else 100

    # Shared fire-bit map: keep bitmap byte-addressable while making fire_cells
    # strict-save friendly (tuple, not set).
    raw = getattr(battle, 'fire_bitmap', b'')
    if isinstance(raw, bytearray):
        bm = raw
    elif isinstance(raw, (bytes, memoryview)):
        bm = bytearray(bytes(raw))
    else:
        try:
            bm = bytearray(int(v) & 0xFF for v in raw)
        except Exception:
            bm = bytearray()
    need = (20 * 11 + 7) // 8
    if len(bm) < need:
        bm.extend(bytes(need - len(bm)))
    elif len(bm) > need:
        bm = bm[:need]
    fire_cells = set()
    try:
        for item in list(getattr(battle, 'fire_cells', ()) or ()):
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                x, y = int(item[0]), int(item[1])
            else:
                idx = int(item)
                x, y = idx % 20, idx // 20
            if 0 <= x < 20 and 0 <= y < 11 and not (y == 10 and (x & 1)):
                fire_cells.add((x, y))
    except Exception:
        pass
    for idx in range(20 * 11):
        if bm[idx // 8] & (1 << (idx % 8)):
            x, y = idx % 20, idx // 20
            if 0 <= x < 20 and 0 <= y < 11 and not (y == 10 and (x & 1)):
                fire_cells.add((x, y))
    battle.fire_bitmap = bm
    battle.fire_cells = tuple(sorted(fire_cells))


def normalize_state(state: GameState) -> None:
    state.runtime_flags_02013500 = int(getattr(state, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
    if hasattr(state, "gba_global_02013500_raw"):
        raw_global = getattr(state, "gba_global_02013500_raw", b"")
        state.gba_global_02013500_raw = _raw_bytes(raw_global, 0x588) if raw_global else b""
        if state.gba_global_02013500_raw and hasattr(state, "sync_runtime_flags_02013500_raw"):
            state.sync_runtime_flags_02013500_raw()
    if hasattr(state, "gba_snapshot_summary_packet_raw"):
        state.gba_snapshot_summary_packet_raw = _raw_bytes(getattr(state, "gba_snapshot_summary_packet_raw", b""), 0x10)
    if hasattr(state, "gba_snapshot_summary_context_flags"):
        state.gba_snapshot_summary_context_flags = u8(getattr(state, "gba_snapshot_summary_context_flags", 0))
    if hasattr(state, "gba_snapshot_summary_battle_city_id"):
        state.gba_snapshot_summary_battle_city_id = _slot_i(getattr(state, "gba_snapshot_summary_battle_city_id", -1), 8)
    if hasattr(state, "gba_snapshot_summary_difficulty"):
        state.gba_snapshot_summary_difficulty = u8(getattr(state, "gba_snapshot_summary_difficulty", 0))
    if hasattr(state, "gba_scenario_header_raw"):
        state.gba_scenario_header_raw = _raw_bytes(getattr(state, "gba_scenario_header_raw", b""), 0xA4)
    # GBA 戦争 packet shell mirrors 0x020220E8 as a fixed 0x48-byte payload.
    if not isinstance(getattr(state, "gba_last_war_prebattle_packet", {}), dict):
        state.gba_last_war_prebattle_packet = {}
    if not isinstance(getattr(state, "gba_last_battle_init_work", {}), dict):
        state.gba_last_battle_init_work = {}
    if not isinstance(getattr(state, "gba_last_battle_init_entries", []), list):
        state.gba_last_battle_init_entries = []
    raw_battle_init = getattr(state, "gba_last_battle_init_block_raw", b"")
    if isinstance(raw_battle_init, str):
        try:
            raw_battle_init = bytes.fromhex(raw_battle_init)
        except ValueError as exc:
            raise ValueError("gba_last_battle_init_block_raw is not valid hexadecimal") from exc
    elif isinstance(raw_battle_init, bytearray):
        raw_battle_init = bytes(raw_battle_init)
    elif isinstance(raw_battle_init, memoryview):
        raw_battle_init = raw_battle_init.tobytes()
    elif not isinstance(raw_battle_init, bytes):
        raise TypeError("gba_last_battle_init_block_raw must be bytes-like or hexadecimal text")
    if raw_battle_init and len(raw_battle_init) != 0x280:
        raise ValueError(
            f"gba_last_battle_init_block_raw must be empty or exactly 0x280 bytes, got 0x{len(raw_battle_init):X}"
        )
    state.gba_last_battle_init_block_raw = bytes(raw_battle_init)
    if hasattr(state, "gba_last_per_city_work_table_raw"):
        raw_pcw = getattr(state, "gba_last_per_city_work_table_raw", b"")
        state.gba_last_per_city_work_table_raw = _raw_bytes(raw_pcw, 43 * 0x64) if raw_pcw else b""
    if hasattr(state, "gba_last_battle_current_city_work"):
        raw_ccw = getattr(state, "gba_last_battle_current_city_work", b"")
        state.gba_last_battle_current_city_work = _raw_bytes(raw_ccw, 0x64) if raw_ccw else b""
    if hasattr(state, "gba_last_battle_current_city_work_summary") and not isinstance(getattr(state, "gba_last_battle_current_city_work_summary", {}), dict):
        state.gba_last_battle_current_city_work_summary = {}
    if hasattr(state, "gba_last_battle_current_battle_work"):
        raw_cbw = getattr(state, "gba_last_battle_current_battle_work", b"")
        state.gba_last_battle_current_battle_work = _exact_raw_or_empty(
            raw_cbw,
            0x1F8,
            "GameState gba_last_battle_current_battle_work",
        )
    if hasattr(state, "gba_last_battle_current_battle_work_summary") and not isinstance(getattr(state, "gba_last_battle_current_battle_work_summary", {}), dict):
        state.gba_last_battle_current_battle_work_summary = {}
    if hasattr(state, "gba_last_battle_terrain_layers_summary") and not isinstance(getattr(state, "gba_last_battle_terrain_layers_summary", {}), dict):
        state.gba_last_battle_terrain_layers_summary = {}
    for attr, size in (
        ("gba_snapshot_summary_packet_raw", 0x10),
        ("gba_scenario_header_raw", 0xA4),
        ("gba_officer_runtime_a_table_raw", 400 * 0x14),
        ("gba_profile_table_raw", 462 * 0x24),
        ("gba_custom_profile_table_raw", 108 * 0x24),
        ("gba_city_contact_matrix_080aab0c_raw", 43 * 43),
        ("gba_force_contact_matrix_02010bd8_raw", 21 * 21),
        ("gba_city_summary_cache_0200f72c_raw", 43 * 8),
        ("gba_work_0201ba70_raw", 0x97),
        ("gba_work_0201bb07_raw", 0x10),
        ("gba_work_0201bb17_raw", 0x08),
        ("gba_work_0200f724_raw", 0x07),
        ("gba_work_0200f72b_raw", 0x01),
    ):
        if hasattr(state, attr):
            raw_section = getattr(state, attr, b"")
            setattr(state, attr, _raw_bytes(raw_section, size) if raw_section else b"")
    if not isinstance(getattr(state, "gba_last_force_contact_matrix_bit1_dirty_calls", []), list):
        state.gba_last_force_contact_matrix_bit1_dirty_calls = []
    if not isinstance(getattr(state, "gba_last_force_contact_matrix_rebuild_08062abc", {}), dict):
        state.gba_last_force_contact_matrix_rebuild_08062abc = {}
    if hasattr(state, "gba_force_candidate_count_020106a0"):
        state.gba_force_candidate_count_020106a0 = u8(getattr(state, "gba_force_candidate_count_020106a0", 0))
    if not isinstance(getattr(state, "gba_last_force_target_planner_0800ff0c", {}), dict):
        state.gba_last_force_target_planner_0800ff0c = {}
    if not isinstance(getattr(state, "gba_force_target_planner_history", []), list):
        state.gba_force_target_planner_history = []
    else:
        state.gba_force_target_planner_history = list(getattr(state, "gba_force_target_planner_history", []) or [])[-96:]
    if not isinstance(getattr(state, "gba_last_war_launch", {}), dict):
        state.gba_last_war_launch = {}
    raw = getattr(state, "gba_last_war_packet_raw", b"")
    state.gba_last_war_packet_raw = _raw_bytes(raw, 0x48) if raw else b""
    for attr in ("gba_last_war_src_city_id", "gba_last_war_target_city_id", "gba_last_war_src_force_id", "gba_last_war_target_force_id"):
        if hasattr(state, attr):
            setattr(state, attr, _slot_i(getattr(state, attr, -1), 16))
    for attr in ("gba_last_war_carried_gold", "gba_last_war_carried_food", "gba_last_war_remaining_catapult", "gba_last_war_remaining_ram"):
        if hasattr(state, attr):
            setattr(state, attr, u16(getattr(state, attr, 0)))
    if hasattr(state, "gba_last_war_reinforcement_flag"):
        state.gba_last_war_reinforcement_flag = 1 if int(getattr(state, "gba_last_war_reinforcement_flag", 0)) else 0
    if hasattr(state, "gba_last_war_handoff_kind"):
        state.gba_last_war_handoff_kind = str(getattr(state, "gba_last_war_handoff_kind", ""))[:64]
    if not isinstance(getattr(state, "gba_last_battle_environment", {}), dict):
        state.gba_last_battle_environment = {}
    if not isinstance(getattr(state, "gba_battle_environment_history", []), list):
        state.gba_battle_environment_history = []
    else:
        state.gba_battle_environment_history = list(getattr(state, "gba_battle_environment_history", []) or [])[-32:]
    for attr in ("gba_last_battle_weather_change", "gba_last_battle_wind_change", "gba_last_battle_status_decay", "gba_last_battle_fire_clear", "gba_last_battle_gate_repair"):
        if not isinstance(getattr(state, attr, {}), dict):
            setattr(state, attr, {})
    for attr in ("gba_battle_weather_change_history", "gba_battle_wind_change_history", "gba_battle_status_decay_history", "gba_battle_fire_clear_history", "gba_battle_gate_repair_history"):
        if not isinstance(getattr(state, attr, []), list):
            setattr(state, attr, [])
        else:
            setattr(state, attr, list(getattr(state, attr, []) or [])[-32:])
    if not isinstance(getattr(state, "gba_last_battle_move", {}), dict):
        state.gba_last_battle_move = {}
    if not isinstance(getattr(state, "gba_battle_move_history", []), list):
        state.gba_battle_move_history = []
    else:
        state.gba_battle_move_history = list(getattr(state, "gba_battle_move_history", []) or [])[-32:]
    for attr in ("gba_last_battle_contact", "gba_last_battle_attack", "gba_last_battle_fire_clear", "gba_last_battle_gate_repair"):
        if not isinstance(getattr(state, attr, {}), dict):
            setattr(state, attr, {})
    for attr in ("gba_battle_contact_history", "gba_battle_attack_history", "gba_battle_fire_clear_history", "gba_battle_gate_repair_history"):
        if not isinstance(getattr(state, attr, []), list):
            setattr(state, attr, [])
        else:
            setattr(state, attr, list(getattr(state, attr, []) or [])[-32:])
    for attr in ("last_strategic_rebellion", "last_strategic_desertion"):
        if not isinstance(getattr(state, attr, {}), dict):
            setattr(state, attr, {})
    for attr in (
        "gba_last_annual_ce7620_reports",
        "gba_annual_ce7620_report_history",
        "gba_last_annual_officer_processing",
        "gba_annual_officer_processing_history",
        "gba_last_annual_special_events",
        "gba_annual_special_event_history",
        "gba_annual_processing_history",
    ):
        if not isinstance(getattr(state, attr, []), list):
            setattr(state, attr, [])
        else:
            setattr(state, attr, list(getattr(state, attr, []) or [])[-96:])
    if not isinstance(getattr(state, "gba_last_annual_processing_summary", {}), dict):
        state.gba_last_annual_processing_summary = {}

    if hasattr(state, "gba_item_owner_table"):
        table = getattr(state, "gba_item_owner_table", {}) or {}
        if not isinstance(table, dict):
            table = {}
        norm_table = {}
        for key, value in list(table.items()):
            try:
                item = int(key)
                owner = int(value)
            except Exception:
                continue
            if item >= 0:
                norm_table[item & 0xFFFF] = owner
        state.gba_item_owner_table = norm_table
    if hasattr(state, "gba_last_ruler_command") and not isinstance(getattr(state, "gba_last_ruler_command", {}), dict):
        state.gba_last_ruler_command = {}
    if hasattr(state, "gba_ruler_command_history"):
        if not isinstance(getattr(state, "gba_ruler_command_history", []), list):
            state.gba_ruler_command_history = []
        else:
            state.gba_ruler_command_history = list(getattr(state, "gba_ruler_command_history", []) or [])[-64:]

    for attr in ("gba_last_info_event_overlay", "gba_last_info_report", "gba_last_advice", "gba_last_visit_result", "gba_last_negotiation_packet", "gba_last_force_target_descriptor_event"):
        if hasattr(state, attr) and not isinstance(getattr(state, attr, {}), dict):
            setattr(state, attr, {})
    for attr in ("gba_info_event_overlay_history", "gba_info_report_history", "gba_advice_history", "gba_visit_result_history", "gba_negotiation_history", "gba_force_target_descriptor_event_history"):
        if hasattr(state, attr):
            if not isinstance(getattr(state, attr, []), list):
                setattr(state, attr, [])
            else:
                setattr(state, attr, list(getattr(state, attr, []) or [])[-96:])

    for attr in (
        "strategic_rebellion_history",
        "strategic_rebellion_check_history",
        "strategic_desertion_history",
        "strategic_desertion_check_history",
        "gba_last_d0_rebellion_events",
        "gba_d0_rebellion_history",
        "gba_last_d0_desertion_events",
        "gba_last_d0_desertion_checks",
        "gba_d0_desertion_history",
    ):
        if not isinstance(getattr(state, attr, []), list):
            setattr(state, attr, [])
        else:
            setattr(state, attr, list(getattr(state, attr, []) or [])[-64:])
    state.merchant_seed_year = int(getattr(state, "merchant_seed_year", 0))
    state.merchant_seed_month = int(getattr(state, "merchant_seed_month", 0))
    for city in list(getattr(state, "cities", []) or []):
        normalize_city(city)
    for officer in list(getattr(state, "officers", []) or []):
        normalize_officer(officer)
    for force in list(getattr(state, "forces", []) or []):
        normalize_force(force)
    normalize_battle_state(getattr(state, "battle", None))
    repair_state_links(state)


__all__ = [
    "normalize_city", "normalize_officer", "normalize_force", "normalize_battle_state", "normalize_state",
    "repair_state_links", "audit_state_links", "describe_state_link_repair",
]
