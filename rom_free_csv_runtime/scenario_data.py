"""GBA-backed scenario loader for the playable CLI entrypoint.

The original CLI expected a package-level ``scenario_data`` module.  This file
builds that surface from the decompiled GBA runtime tables already verified by
the post-boundary fixtures: scenario city/force records, static city records,
and profile records.  Officer placement is reconstructed deterministically from
the hydrated force/city runtime heads so the resulting state is immediately
playable without a running emulator.
"""

from __future__ import annotations

try:  # package layout
    from .structures import City, Force, GameState, Officer
    from . import assets as _assets
    from .battle_init import gba_battle_initialize_init_work_from_power_on_0800020c
    from . import force_runtime as _force_runtime
    from . import officer_runtime as _officer_runtime
    from . import profile_runtime as _profile
    from . import rom_rng as _rom_rng
    from . import runtime as _runtime
    from . import runtime_codec as _runtime_codec
    from .normalize import normalize_state
except Exception:  # standalone source layout
    from structures import City, Force, GameState, Officer  # type: ignore
    import assets as _assets  # type: ignore
    from battle_init import gba_battle_initialize_init_work_from_power_on_0800020c  # type: ignore
    import force_runtime as _force_runtime  # type: ignore
    import officer_runtime as _officer_runtime  # type: ignore
    import profile_runtime as _profile  # type: ignore
    import rom_rng as _rom_rng  # type: ignore
    import runtime as _runtime  # type: ignore
    import runtime_codec as _runtime_codec  # type: ignore
    from normalize import normalize_state  # type: ignore


GBA_ROM_BASE = 0x08000000
GBA_SCENARIO_HEADER_TABLE_OFFSET = 0x21C34C
GBA_SCENARIO_HEADER_COUNT = 6
GBA_SCENARIO_HEADER_SIZE = 0xA4
GBA_SCENARIO_RANDOM_SETUP_0808937C_ADDR = 0x0808937C
GBA_SCENARIO_RANDOM_SETUP_FLAG_ADDR = 0x02013500
GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK = 0x10
GBA_SCENARIO_RANDOM_SETUP_OFFICER_COUNT = 0x190
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_ADDR = 0x0201BA70
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_ADDR = 0x0201BB07
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_ADDR = 0x0201BB17
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_SIZE = 0x97
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_SIZE = 0x10
GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_SIZE = 0x08
GBA_STRATEGIC_WORK_CITY_COUNT = 43
GBA_SAVED_CITY_WORK_TABLE_0201A9A4_ADDR = 0x0201A9A4
GBA_SAVED_CITY_WORK_TABLE_0201A9A4_STRIDE = 0x64
GBA_SAVED_CITY_WORK_TABLE_0201A9A4_SIZE = GBA_STRATEGIC_WORK_CITY_COUNT * GBA_SAVED_CITY_WORK_TABLE_0201A9A4_STRIDE
GBA_CITY_FLAG_TABLE_0201C44C_ADDR = 0x0201C44C
GBA_CITY_FLAG_TABLE_0201C44C_STRIDE = 0x10
GBA_CITY_FLAG_TABLE_0201C44C_SIZE = GBA_STRATEGIC_WORK_CITY_COUNT * GBA_CITY_FLAG_TABLE_0201C44C_STRIDE
GBA_CITY_CONTACT_MATRIX_080AAB0C_SIZE = GBA_STRATEGIC_WORK_CITY_COUNT * GBA_STRATEGIC_WORK_CITY_COUNT
GBA_FORCE_SUMMARY_TABLE_0200FE8C_SIZE = 25 * 0x10
GBA_OFFICER_RUNTIME_A_RECORD_POINTER_080067C4_ADDR = 0x080067C4
GBA_OFFICER_RUNTIME_A_NEXT_GETTER_08006880_ADDR = 0x08006880
GBA_OFFICER_RUNTIME_A_NEXT_CLEAR_08006854_ADDR = 0x08006854
GBA_OFFICER_RUNTIME_A_NEXT_SETTER_080068A4_ADDR = 0x080068A4
GBA_OFFICER_RUNTIME_A_LANE_GETTER_08006DC8_ADDR = 0x08006DC8
GBA_OFFICER_RUNTIME_A_LANE_SETTER_08006DFC_ADDR = 0x08006DFC
GBA_OFFICER_RUNTIME_A_MASK_TEST_080079CC_ADDR = 0x080079CC
GBA_OFFICER_RUNTIME_A_0100_TEST_08007B9C_ADDR = 0x08007B9C
GBA_OFFICER_RUNTIME_B_RECORD_POINTER_0800680C_ADDR = 0x0800680C
GBA_OFFICER_RUNTIME_B_FLAGS_GETTER_08007B34_ADDR = 0x08007B34
GBA_OFFICER_RUNTIME_B_FLAGS_SETTER_08007AF4_ADDR = 0x08007AF4
GBA_OFFICER_RUNTIME_B_FLAGS_CLEAR_08007B58_ADDR = 0x08007B58
GBA_CITY_RUNTIME_RECORD_POINTER_080A8188_ADDR = 0x080A8188
GBA_CITY_SLOT5_CHAIN_POINTER_080A82E8_ADDR = 0x080A82E8
GBA_CITY_SLOT6_CHAIN_POINTER_080A8378_ADDR = 0x080A8378
GBA_OFFICER_RUNTIME_A_WORD10_CLEAR_08007A70_ADDR = 0x08007A70
GBA_OFFICER_RUNTIME_A_TYPE_SETTER_08007210_ADDR = 0x08007210
GBA_OFFICER_RUNTIME_A_OWNER_BYTE_SETTER_08006F7C_ADDR = 0x08006F7C
GBA_OFFICER_FORCE_HEAD_TEST_08009040_ADDR = 0x08009040
GBA_OFFICER_CITY_CHAIN_INSERT_080092FC_ADDR = 0x080092FC
GBA_OFFICER_CITY_CHAIN_REMOVE_080093C8_ADDR = 0x080093C8
GBA_OFFICER_CITY_SLOT5_INSERT_WRAPPER_08009B28_ADDR = 0x08009B28
GBA_OFFICER_CITY_SLOT6_INSERT_WRAPPER_08009BBC_ADDR = 0x08009BBC
GBA_OFFICER_CITY_SLOT5_REMOVE_WRAPPER_08009AF8_ADDR = 0x08009AF8
GBA_OFFICER_CITY_SLOT6_REMOVE_WRAPPER_08009B8C_ADDR = 0x08009B8C
GBA_SCENARIO_RANDOM_SETUP_BL_TARGETS_0808937C: tuple[tuple[int, int], ...] = (
    (0x0808947C, 0x080071E0),
    (0x080894A0, 0x08071500),
    (0x080894B0, 0x08006DC8),
    (0x080894C0, 0x08009AF8),
    (0x080894D2, 0x08009B28),
    (0x080894DE, 0x08071500),
    (0x080894EE, 0x08006DC8),
    (0x080894FE, 0x08009B8C),
    (0x08089510, 0x08009BBC),
    (0x08089522, 0x08006DFC),
    (0x08089530, 0x08071500),
    (0x0808953E, 0x08007FFC),
    (0x0808954A, 0x08071500),
    (0x08089554, 0x0800822C),
    (0x08089560, 0x08071500),
    (0x0808956A, 0x080083B8),
    (0x08089576, 0x08071500),
    (0x08089580, 0x08008330),
    (0x0808958C, 0x08071500),
    (0x08089596, 0x08008464),
    (0x080895A2, 0x08071500),
    (0x080895AC, 0x080084EC),
    (0x080895B8, 0x08071500),
    (0x080895C2, 0x08008574),
    (0x080895F8, 0x08071500),
    (0x0808967C, 0x08071500),
    (0x08089700, 0x08071500),
    (0x080897AE, 0x08071500),
    (0x080897C0, 0x08060BFC),
    (0x080897DC, 0x08071500),
    (0x080897FA, 0x08060AFC),
)
GBA_GLOBAL_RUNTIME_TEMPLATE_08219238_ADDR = 0x08219238
GBA_GLOBAL_RUNTIME_02013500_SIZE = 0x588
GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10_ADDR = 0x081F7F10
GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10 = bytes.fromhex(
    "ffff00000000000000ffff00000000000700ffff"
)
GBA_SCENARIO_OFFICER_RUNTIME_B_INIT_08008B34_ADDR = 0x08008B34
GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84_ADDR = 0x080D2F84
GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84 = bytes.fromhex(
    "01ffffff00ff00000000ffffffffffffffff00000000000000000000"
)
GBA_CITY_CONTACT_MATRIX_080AAB0C_ADDR = 0x081F8876
GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT = 43
GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT = 21

SCENARIO_HEADER_YEARS: tuple[int, ...] = (189, 194, 201, 208, 221, 235)
SCENARIO_HEADER_MONTHS: tuple[int, ...] = (11, 10, 9, 8, 3, 1)


def _advance_year_month(year: int, month: int) -> tuple[int, int]:
    month_i = int(month) + 1
    year_i = int(year)
    if month_i > 12:
        month_i = 1
        year_i += 1
    return year_i, month_i


SCENARIO_DATES: tuple[tuple[int, int], ...] = tuple(
    _advance_year_month(year, month)
    for year, month in zip(SCENARIO_HEADER_YEARS, SCENARIO_HEADER_MONTHS)
)
SCENARIO_YEARS: tuple[int, ...] = tuple(year for year, _month in SCENARIO_DATES)
SCENARIO_MONTHS: tuple[int, ...] = tuple(month for _year, month in SCENARIO_DATES)
SCENARIO_TITLES: tuple[str, ...] = (
    "董卓、都洛陽を制す",
    "飛将軍、中原に舞う",
    "劉備、新野に雌伏す",
    "臥龍、赤壁に飛翔す",
    "漢朝滅び三國鼎立す",
    "巨星、五丈原に墜つ",
)
SCENARIO_TITLES_CHS: tuple[str, ...] = (
    "董卓控制洛阳",
    "飞将军驰骋中原",
    "刘备蛰伏新野",
    "卧龙飞翔赤壁",
    "汉朝灭亡三国鼎立",
    "巨星陨落五丈原",
)
SCENARIO_TITLES_CHT: tuple[str, ...] = (
    "董卓控制洛陽",
    "飛將軍馳騁中原",
    "劉備蟄伏新野",
    "臥龍飛翔赤壁",
    "漢朝滅亡三國鼎立",
    "巨星隕落五丈原",
)
SCENARIO_TITLES_EN: tuple[str, ...] = (
    "Dong Zhuo Triumphs in Luo Yang",
    "Turmoil Spreads in China",
    "Cao Cao Expands His Domain",
    "Battle of Red Wall",
    "Birth of the Three Kingdoms",
    "Clash of Wei, Wu, and Shu",
)

SCENARIOS: dict[int, dict[str, object]] = {
    sid: {
        "name_ch": str(SCENARIO_TITLES_CHS[sid]),
        "title_chs": str(SCENARIO_TITLES_CHS[sid]),
        "title_cht": str(SCENARIO_TITLES_CHT[sid]),
        "title_ja": str(SCENARIO_TITLES[sid]),
        "title_en": str(SCENARIO_TITLES_EN[sid]),
        "year": int(year),
        "month": int(SCENARIO_MONTHS[sid]),
        "description": str(SCENARIO_TITLES_CHS[sid]),
    }
    for sid, year in enumerate(SCENARIO_YEARS)
}


def _u(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _read_u16(raw: bytes | bytearray | memoryview, off: int) -> int:
    return int(raw[int(off)]) | (int(raw[int(off) + 1]) << 8)


def _extract_scenario_header(rom: bytes, scenario_id: int) -> bytes:
    sid = int(scenario_id)
    if not 0 <= sid < GBA_SCENARIO_HEADER_COUNT:
        raise ValueError(f"scenario_id must be 0..{GBA_SCENARIO_HEADER_COUNT - 1}, got {sid}")
    start = GBA_SCENARIO_HEADER_TABLE_OFFSET + sid * GBA_SCENARIO_HEADER_SIZE
    end = start + GBA_SCENARIO_HEADER_SIZE
    if end > len(rom):
        raise ValueError("ROM image is too small for requested scenario header")
    return bytes(rom[start:end])


def _extract_global_runtime_template_02013500(rom: bytes) -> bytes:
    start = int(GBA_GLOBAL_RUNTIME_TEMPLATE_08219238_ADDR) - int(GBA_ROM_BASE)
    end = start + int(GBA_GLOBAL_RUNTIME_02013500_SIZE)
    if start < 0 or end > len(rom):
        raise ValueError("0x08219238 global runtime template is outside the GBA ROM image")
    return bytes(rom[start:end])


# ROM 0x081E1B2C, copied to work table 0x0200E278 as four 0x18-byte records.
GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C = bytes.fromhex(
    "93ec94d800000000d000ffff1a1b1e2728292affff000000"
    "e3b3000000000100bd00ffff0b0c0d0e0f2526ffff000000"
    "89478adb00000100bd00cf00000102030405ffffff000000"
    "8e52897a00000100bd00ffff191c1d1f2021222324000000"
)


def refresh_gba_special_force_record_table_0806357c(state: GameState) -> bytes:
    """Refresh each 0x0200E278 record +0x06 active flag for the current year."""
    raw = getattr(state, "gba_present_shared_record_table_0200e278_raw", b"")
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    if not isinstance(raw, bytes) or len(raw) != len(GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C):
        raw = GBA_SPECIAL_FORCE_RECORD_TABLE_081E1B2C
    table = bytearray(raw)
    year = int(getattr(state, "current_year", 0)) & 0xFFFF
    for slot in range(4):
        base = slot * 0x18
        start_year = int(table[base + 0x08]) | (int(table[base + 0x09]) << 8)
        end_year = int(table[base + 0x0A]) | (int(table[base + 0x0B]) << 8)
        table[base + 0x06] = 1 if start_year <= year <= end_year else 0
        table[base + 0x07] = 0
    state.gba_present_shared_record_table_0200e278_raw = bytes(table)
    return bytes(table)


def _initialize_global_runtime_02013500_08086d6c(state: GameState, scenario_id: int, rom: bytes) -> None:
    _initialize_global_runtime_template_02013500_08086d6c(
        state,
        scenario_id,
        _extract_global_runtime_template_02013500(rom),
    )


def _initialize_global_runtime_template_02013500_08086d6c(
    state: GameState,
    scenario_id: int,
    template: bytes | bytearray | memoryview,
) -> None:
    raw_old = getattr(state, "gba_global_02013500_raw", b"")
    if isinstance(raw_old, str):
        try:
            raw_old = bytes.fromhex(raw_old)
        except ValueError:
            raw_old = b""
    elif isinstance(raw_old, bytearray):
        raw_old = bytes(raw_old)
    elif isinstance(raw_old, memoryview):
        raw_old = raw_old.tobytes()
    if not isinstance(raw_old, bytes):
        raw_old = b""
    raw_template = bytes(template)
    if len(raw_template) != GBA_GLOBAL_RUNTIME_02013500_SIZE:
        raise ValueError("0x08219238 global runtime template mirror has the wrong size")
    old_flags = int(getattr(state, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
    old_byte4 = int(raw_old[4]) & 0xFF if len(raw_old) > 4 else 0
    raw = bytearray(raw_template)
    raw[0:4] = old_flags.to_bytes(4, "little")
    raw[4] = old_byte4
    raw[5] = (int(scenario_id) + 1) & 0xFF
    state.gba_global_02013500_raw = bytes(raw)
    if hasattr(state, "sync_runtime_flags_02013500_raw"):
        state.sync_runtime_flags_02013500_raw()


def _scenario_header_date(header: bytes | bytearray | memoryview) -> tuple[int, int]:
    raw = bytes(header)
    if len(raw) < 3:
        raise ValueError("scenario header must include year and month bytes")
    year = _read_u16(raw, 0x00)
    month = int(raw[0x02]) & 0xFF
    if not 1 <= month <= 12:
        raise ValueError(f"scenario header month out of range: {month}")
    return int(year), int(month)


def _decode_static_city_table(raw_table: bytes) -> tuple[dict[str, object], ...]:
    raw = bytes(raw_table)
    stride = int(_runtime_codec.GBA_STATIC_CITY_RECORD_STRIDE)
    count = int(_runtime_codec.GBA_STATIC_CITY_COUNT)
    if len(raw) < stride * count:
        raise ValueError(f"static city table must be at least 0x{stride * count:X} bytes")
    out: list[dict[str, object]] = []
    for cid in range(count):
        rec = raw[cid * stride:(cid + 1) * stride]
        name_window = rec[:0x0C]
        name = _profile.decode_gba_cp932_text(name_window)
        if not name:
            raise ValueError(f"static city {cid} has an empty GBA name")
        out.append({
            "city_id": cid,
            "name": name,
            "neighbor_slots": tuple(int(v) for v in rec[0x0C:0x12]),
            "neighbors": tuple(int(v) for v in rec[0x0C:0x1A] if int(v) != 0xFF),
            "x": int(rec[0x1A]) & 0xFF,
            "y": int(rec[0x1B]) & 0xFF,
            "trade_flags": int(rec[0x1C]) & 0xFF,
        })
    return tuple(out)


def _force_city_ids(state: GameState, force_id: int) -> list[int]:
    return sorted(
        int(c.id)
        for c in list(getattr(state, "cities", []) or [])
        if int(getattr(c, "force_id", -1)) == int(force_id)
    )


def _decode_runtime_u16(value: object) -> int:
    raw = _u(value, 0xFFFF) & 0xFFFF
    return -1 if raw == 0xFFFF else raw


def _raw_bytes(value: object, size: int) -> bytes:
    if isinstance(value, str):
        raw = bytes.fromhex(value) if value else b""
    elif isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
    elif value is None:
        raw = b""
    else:
        raw = bytes(value)  # type: ignore[arg-type]
    size_i = max(0, int(size))
    if len(raw) >= size_i:
        return raw[:size_i]
    return raw + bytes(size_i - len(raw))


def _mask_shift(mask: int) -> int:
    mask_i = int(mask) & 0xFFFF
    shift = 0
    while mask_i and (mask_i & 1) == 0:
        shift += 1
        mask_i >>= 1
    return shift


def _set_masked_u16_word(current: int, mask: int, value: int) -> int:
    mask_i = int(mask) & 0xFFFF
    shift = _mask_shift(mask_i)
    return ((int(current) & ~mask_i) | ((int(value) << shift) & mask_i)) & 0xFFFF


def _write_u16_to_raw(raw: bytearray, offset: int, value: int) -> None:
    off = int(offset)
    value_i = int(value) & 0xFFFF
    raw[off] = value_i & 0xFF
    raw[off + 1] = (value_i >> 8) & 0xFF


def _runtime_a_table_officer_type_080071e0(runtime_a_table: bytes | bytearray, officer_id: int) -> int:
    rec = _runtime_a_record(runtime_a_table, int(officer_id))
    return (int(rec[0x10]) | (int(rec[0x11]) << 8)) & 0x0F


def _runtime_a_table_offset(officer_id: int) -> int:
    oid = int(officer_id)
    if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= oid <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
        raise ValueError(f"officer runtime id out of range: {oid}")
    return (oid - int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN)) * int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE)


def _runtime_b_table_offset(officer_id: int) -> int:
    oid = int(officer_id)
    if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= oid <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
        raise ValueError(f"officer runtime id out of range: {oid}")
    return (oid - int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN)) * int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE)


def _city_runtime_table_offset_080a8188(city_id: int) -> int:
    cid = int(city_id) & 0xFF
    if cid > 0x2A:
        cid = 0
    return cid * int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE)


def _set_runtime_a_table_u8(raw_table: bytearray, officer_id: int, offset: int, value: int) -> None:
    raw_table[_runtime_a_table_offset(officer_id) + int(offset)] = int(value) & 0xFF


def _runtime_a_table_next_08006880(raw_table: bytes | bytearray, officer_id: int) -> int:
    start = _runtime_a_table_offset(officer_id)
    raw = bytes(raw_table)
    return int(raw[start]) | (int(raw[start + 1]) << 8)


def _runtime_a_table_city_lane_08006dc8(raw_table: bytes | bytearray, officer_id: int) -> int:
    raw = bytes(raw_table)
    return int(raw[_runtime_a_table_offset(officer_id) + 0x09]) & 0xFF


def _set_runtime_a_table_next_080068a4(raw_table: bytearray, officer_id: int, next_officer_id: int) -> None:
    _write_u16_to_raw(raw_table, _runtime_a_table_offset(officer_id), int(next_officer_id) & 0xFFFF)


def _clear_runtime_a_table_next_08006854(raw_table: bytearray, officer_id: int) -> None:
    _set_runtime_a_table_next_080068a4(raw_table, officer_id, 0xFFFF)


def _set_runtime_a_table_city_lane_08006dfc(raw_table: bytearray, officer_id: int, lane: int) -> None:
    _set_runtime_a_table_u8(raw_table, officer_id, 0x09, int(lane) & 0xFF)


def _runtime_a_table_word10_mask_test_080079cc(raw_table: bytes | bytearray, officer_id: int, mask: int) -> int:
    start = _runtime_a_table_offset(officer_id) + 0x10
    raw = bytes(raw_table)
    value = int(raw[start]) | (int(raw[start + 1]) << 8)
    return 1 if (value & (int(mask) & 0xFFFF)) != 0 else 0


def _runtime_a_table_flag_0100_test_08007b9c(raw_table: bytes | bytearray, officer_id: int) -> int:
    return _runtime_a_table_word10_mask_test_080079cc(raw_table, officer_id, 0x0100)


def _runtime_b_table_flags_08007b34(raw_table: bytes | bytearray, officer_id: int) -> int:
    start = _runtime_b_table_offset(officer_id) + 0x08
    raw = bytes(raw_table)
    return int(raw[start]) | (int(raw[start + 1]) << 8)


def _set_runtime_b_table_flags_08007af4(raw_table: bytearray, officer_id: int, mask: int) -> None:
    start = _runtime_b_table_offset(officer_id) + 0x08
    current = int(raw_table[start]) | (int(raw_table[start + 1]) << 8)
    _write_u16_to_raw(raw_table, start, current | (int(mask) & 0xFFFF))


def _clear_runtime_b_table_flags_08007b58(raw_table: bytearray, officer_id: int, mask: int) -> None:
    start = _runtime_b_table_offset(officer_id) + 0x08
    current = int(raw_table[start]) | (int(raw_table[start + 1]) << 8)
    _write_u16_to_raw(raw_table, start, current & (~int(mask) & 0xFFFF))


def _clear_runtime_a_table_word10_mask_08007a70(raw_table: bytearray, officer_id: int, mask: int) -> None:
    start = _runtime_a_table_offset(officer_id) + 0x10
    current = int(raw_table[start]) | (int(raw_table[start + 1]) << 8)
    _write_u16_to_raw(raw_table, start, current & (~int(mask) & 0xFFFF))


def _set_runtime_a_table_type_low_nibble_08007210(raw_table: bytearray, officer_id: int, value: int) -> None:
    start = _runtime_a_table_offset(officer_id) + 0x10
    current = int(raw_table[start]) | (int(raw_table[start + 1]) << 8)
    _write_u16_to_raw(raw_table, start, (current & 0xFFF0) | (int(value) & 0x000F))


def _set_runtime_a_table_owner_byte_08006f7c(raw_table: bytearray, officer_id: int, value: int) -> None:
    _set_runtime_a_table_u8(raw_table, officer_id, 0x0A, int(value) & 0xFF)


def _city_runtime_slot5_chain_head_offset_080a82e8(city_id: int) -> int:
    return _city_runtime_table_offset_080a8188(city_id) + int(_runtime_codec.CITY_RT_HEAD_SLOT5_FF_OFFICER)


def _city_runtime_slot6_chain_head_offset_080a8378(city_id: int) -> int:
    return _city_runtime_table_offset_080a8188(city_id) + int(_runtime_codec.CITY_RT_HEAD_SLOT6_FF_OFFICER)


def _remove_officer_from_city_chain_080093c8(
    city_runtime_table: bytearray,
    runtime_a_table: bytearray,
    runtime_b_table: bytearray,
    head_offset: int,
    officer_id: int,
) -> dict[str, object]:
    head_pos = int(head_offset)
    if head_pos < 0 or head_pos + 2 > len(city_runtime_table):
        raise ValueError("0x080093C8 city chain head pointer is outside the city runtime table")
    target = int(officer_id) & 0xFFFF
    head_before = int(city_runtime_table[head_pos]) | (int(city_runtime_table[head_pos + 1]) << 8)
    removed = False
    previous = 0xFFFF
    trace: list[tuple[int, int]] = []
    if head_before == target:
        target_next = _runtime_a_table_next_08006880(runtime_a_table, target)
        _write_u16_to_raw(city_runtime_table, head_pos, target_next)
        _clear_runtime_a_table_next_08006854(runtime_a_table, target)
        removed = True
    else:
        current = head_before
        seen: set[int] = set()
        while current != 0xFFFF:
            if current in seen:
                raise ValueError(f"0x080093C8 encountered a loop at officer {current}")
            seen.add(current)
            next_id = _runtime_a_table_next_08006880(runtime_a_table, current)
            trace.append((int(current), int(next_id)))
            if next_id == target:
                target_next = _runtime_a_table_next_08006880(runtime_a_table, target)
                _set_runtime_a_table_next_080068a4(runtime_a_table, current, target_next)
                _clear_runtime_a_table_next_08006854(runtime_a_table, target)
                previous = int(current)
                removed = True
                break
            current = int(next_id)
    _set_runtime_b_table_flags_08007af4(runtime_b_table, target, 0x0400)
    head_after = int(city_runtime_table[head_pos]) | (int(city_runtime_table[head_pos + 1]) << 8)
    return {
        "addr": GBA_OFFICER_CITY_CHAIN_REMOVE_080093C8_ADDR,
        "head_offset": int(head_pos),
        "target_officer_id": int(target),
        "head_before": int(head_before),
        "head_after": int(head_after),
        "removed": bool(removed),
        "previous_officer_id": int(previous),
        "next_trace": tuple(trace),
        "target_next_after": _runtime_a_table_next_08006880(runtime_a_table, target),
        "runtime_b_flags_after": _runtime_b_table_flags_08007b34(runtime_b_table, target),
        "set_runtime_b_flag_mask": 0x0400,
    }


def _insert_officer_into_city_chain_080092fc(
    city_runtime_table: bytearray,
    runtime_a_table: bytearray,
    runtime_b_table: bytearray,
    head_offset: int,
    officer_id: int,
    *,
    force_head_08009040: bool,
) -> dict[str, object]:
    head_pos = int(head_offset)
    if head_pos < 0 or head_pos + 2 > len(city_runtime_table):
        raise ValueError("0x080092FC city chain head pointer is outside the city runtime table")
    target = int(officer_id) & 0xFFFF
    head_before = int(city_runtime_table[head_pos]) | (int(city_runtime_table[head_pos + 1]) << 8)
    tail_before = 0xFFFF
    trace: list[tuple[int, int]] = []
    if bool(force_head_08009040):
        _write_u16_to_raw(city_runtime_table, head_pos, target)
        _set_runtime_a_table_next_080068a4(runtime_a_table, target, head_before)
        insert_mode = "head_08009040"
    elif head_before == 0xFFFF:
        _write_u16_to_raw(city_runtime_table, head_pos, target)
        _clear_runtime_a_table_next_08006854(runtime_a_table, target)
        insert_mode = "empty_head"
    else:
        current = head_before
        seen: set[int] = set()
        while current != 0xFFFF:
            if current in seen:
                raise ValueError(f"0x080092FC encountered a loop at officer {current}")
            seen.add(current)
            next_id = _runtime_a_table_next_08006880(runtime_a_table, current)
            trace.append((int(current), int(next_id)))
            if next_id == 0xFFFF:
                tail_before = int(current)
                _set_runtime_a_table_next_080068a4(runtime_a_table, current, target)
                _clear_runtime_a_table_next_08006854(runtime_a_table, target)
                break
            current = int(next_id)
        insert_mode = "tail"
    _clear_runtime_b_table_flags_08007b58(runtime_b_table, target, 0x0400)
    head_after = int(city_runtime_table[head_pos]) | (int(city_runtime_table[head_pos + 1]) << 8)
    return {
        "addr": GBA_OFFICER_CITY_CHAIN_INSERT_080092FC_ADDR,
        "head_offset": int(head_pos),
        "target_officer_id": int(target),
        "force_head_08009040": bool(force_head_08009040),
        "insert_mode": insert_mode,
        "head_before": int(head_before),
        "head_after": int(head_after),
        "tail_before": int(tail_before),
        "next_trace": tuple(trace),
        "target_next_after": _runtime_a_table_next_08006880(runtime_a_table, target),
        "runtime_b_flags_after": _runtime_b_table_flags_08007b34(runtime_b_table, target),
        "clear_runtime_b_flag_mask": 0x0400,
    }


def _remove_officer_from_city_slot5_chain_08009af8(
    city_runtime_table: bytearray,
    runtime_a_table: bytearray,
    runtime_b_table: bytearray,
    city_id: int,
    officer_id: int,
) -> dict[str, object]:
    detail = _remove_officer_from_city_chain_080093c8(
        city_runtime_table,
        runtime_a_table,
        runtime_b_table,
        _city_runtime_slot5_chain_head_offset_080a82e8(city_id),
        officer_id,
    )
    detail.update({
        "addr": GBA_OFFICER_CITY_SLOT5_REMOVE_WRAPPER_08009AF8_ADDR,
        "remove_addr": GBA_OFFICER_CITY_CHAIN_REMOVE_080093C8_ADDR,
        "city_id": int(city_id) & 0xFF,
        "city_chain_head_pointer_addr": GBA_CITY_SLOT5_CHAIN_POINTER_080A82E8_ADDR,
    })
    return detail


def _insert_officer_into_city_slot5_chain_08009b28(
    city_runtime_table: bytearray,
    runtime_a_table: bytearray,
    runtime_b_table: bytearray,
    city_id: int,
    officer_id: int,
    *,
    force_head_08009040: bool,
) -> dict[str, object]:
    detail = _insert_officer_into_city_chain_080092fc(
        city_runtime_table,
        runtime_a_table,
        runtime_b_table,
        _city_runtime_slot5_chain_head_offset_080a82e8(city_id),
        officer_id,
        force_head_08009040=force_head_08009040,
    )
    target = int(officer_id) & 0xFFFF
    _clear_runtime_a_table_word10_mask_08007a70(runtime_a_table, target, 0x0800)
    _set_runtime_a_table_city_lane_08006dfc(runtime_a_table, target, int(city_id) & 0xFF)
    _set_runtime_a_table_type_low_nibble_08007210(runtime_a_table, target, 5)
    _set_runtime_a_table_owner_byte_08006f7c(runtime_a_table, target, 0xFF)
    detail.update({
        "addr": GBA_OFFICER_CITY_SLOT5_INSERT_WRAPPER_08009B28_ADDR,
        "insert_addr": GBA_OFFICER_CITY_CHAIN_INSERT_080092FC_ADDR,
        "city_id": int(city_id) & 0xFF,
        "city_chain_head_pointer_addr": GBA_CITY_SLOT5_CHAIN_POINTER_080A82E8_ADDR,
        "word10_clear_mask_08007a70": 0x0800,
        "type_low_nibble_08007210": 5,
        "owner_byte_08006f7c": 0xFF,
        "lane_byte_08006dfc": int(city_id) & 0xFF,
        "runtime_a_word10_after": int(runtime_a_table[_runtime_a_table_offset(target) + 0x10]) | (int(runtime_a_table[_runtime_a_table_offset(target) + 0x11]) << 8),
        "runtime_a_owner_byte_after": int(runtime_a_table[_runtime_a_table_offset(target) + 0x0A]) & 0xFF,
        "runtime_a_lane_byte_after": int(runtime_a_table[_runtime_a_table_offset(target) + 0x09]) & 0xFF,
    })
    return detail


def _remove_officer_from_city_slot6_chain_08009b8c(
    city_runtime_table: bytearray,
    runtime_a_table: bytearray,
    runtime_b_table: bytearray,
    city_id: int,
    officer_id: int,
) -> dict[str, object]:
    detail = _remove_officer_from_city_chain_080093c8(
        city_runtime_table,
        runtime_a_table,
        runtime_b_table,
        _city_runtime_slot6_chain_head_offset_080a8378(city_id),
        officer_id,
    )
    detail.update({
        "addr": GBA_OFFICER_CITY_SLOT6_REMOVE_WRAPPER_08009B8C_ADDR,
        "remove_addr": GBA_OFFICER_CITY_CHAIN_REMOVE_080093C8_ADDR,
        "city_id": int(city_id) & 0xFF,
        "city_chain_head_pointer_addr": GBA_CITY_SLOT6_CHAIN_POINTER_080A8378_ADDR,
    })
    return detail


def _insert_officer_into_city_slot6_chain_08009bbc(
    city_runtime_table: bytearray,
    runtime_a_table: bytearray,
    runtime_b_table: bytearray,
    city_id: int,
    officer_id: int,
    *,
    force_head_08009040: bool,
) -> dict[str, object]:
    detail = _insert_officer_into_city_chain_080092fc(
        city_runtime_table,
        runtime_a_table,
        runtime_b_table,
        _city_runtime_slot6_chain_head_offset_080a8378(city_id),
        officer_id,
        force_head_08009040=force_head_08009040,
    )
    target = int(officer_id) & 0xFFFF
    _set_runtime_a_table_type_low_nibble_08007210(runtime_a_table, target, 6)
    _set_runtime_a_table_owner_byte_08006f7c(runtime_a_table, target, 0xFF)
    detail.update({
        "addr": GBA_OFFICER_CITY_SLOT6_INSERT_WRAPPER_08009BBC_ADDR,
        "insert_addr": GBA_OFFICER_CITY_CHAIN_INSERT_080092FC_ADDR,
        "city_id": int(city_id) & 0xFF,
        "city_chain_head_pointer_addr": GBA_CITY_SLOT6_CHAIN_POINTER_080A8378_ADDR,
        "type_low_nibble_08007210": 6,
        "owner_byte_08006f7c": 0xFF,
        "runtime_a_word10_after": int(runtime_a_table[_runtime_a_table_offset(target) + 0x10]) | (int(runtime_a_table[_runtime_a_table_offset(target) + 0x11]) << 8),
        "runtime_a_owner_byte_after": int(runtime_a_table[_runtime_a_table_offset(target) + 0x0A]) & 0xFF,
    })
    return detail


def _set_runtime_a_table_word_mask(raw_table: bytearray, officer_id: int, offset: int, mask: int, value: int) -> None:
    start = _runtime_a_table_offset(officer_id) + int(offset)
    old = int(raw_table[start]) | (int(raw_table[start + 1]) << 8)
    _write_u16_to_raw(raw_table, start, _set_masked_u16_word(old, mask, value))


def _runtime_a_table_profile_index(raw_table: bytes | bytearray, officer_id: int) -> int:
    start = _runtime_a_table_offset(officer_id) + 0x12
    raw = bytes(raw_table)
    value = int(raw[start]) | (int(raw[start + 1]) << 8)
    return _decode_runtime_u16(value)


def _profile_table_offset(profile_index: int) -> tuple[str, int]:
    idx = int(profile_index)
    if 0 <= idx < int(_profile.GBA_PROFILE_ROM_COUNT):
        return "rom", idx * int(_profile.GBA_PROFILE_STRIDE)
    custom_slot = idx - int(_profile.GBA_CUSTOM_PROFILE_INDEX_BASE)
    if 0 <= custom_slot < int(_profile.GBA_CUSTOM_PROFILE_COUNT):
        return "custom", custom_slot * int(_profile.GBA_PROFILE_STRIDE)
    raise ValueError(f"profile index out of range for GBA profile tables: {idx}")


def _profile_table_record(
    profile_table: bytes | bytearray,
    custom_table: bytes | bytearray,
    profile_index: int,
) -> bytes:
    space, start = _profile_table_offset(profile_index)
    raw = bytes(custom_table if space == "custom" else profile_table)
    end = start + int(_profile.GBA_PROFILE_STRIDE)
    if len(raw) < end:
        raise ValueError(f"{space} profile table is too short for profile {profile_index}")
    return raw[start:end]


def _set_profile_table_u8(
    profile_table: bytearray,
    custom_table: bytearray,
    profile_index: int,
    offset: int,
    value: int,
) -> None:
    space, start = _profile_table_offset(profile_index)
    target = custom_table if space == "custom" else profile_table
    target[start + int(offset)] = int(value) & 0xFF


def _set_profile_table_word_mask(
    profile_table: bytearray,
    custom_table: bytearray,
    profile_index: int,
    offset: int,
    mask: int,
    value: int,
) -> None:
    space, start = _profile_table_offset(profile_index)
    target = custom_table if space == "custom" else profile_table
    pos = start + int(offset)
    old = int(target[pos]) | (int(target[pos + 1]) << 8)
    _write_u16_to_raw(target, pos, _set_masked_u16_word(old, mask, value))


def _materialize_city_runtime_table_from_state(state: GameState) -> bytes:
    base = bytearray(int(_runtime_codec.GBA_CITY_RUNTIME_TABLE_SIZE))
    has_base = False
    for city in list(getattr(state, "cities", []) or []):
        cid = int(getattr(city, "id", -1))
        if not 0 <= cid < int(_runtime_codec.GBA_CITY_RUNTIME_COUNT):
            continue
        raw = bytes(getattr(city, "gba_runtime_raw_record", b"") or b"")
        if len(raw) < int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE):
            continue
        start = cid * int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE)
        base[start:start + int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE)] = raw[:int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE)]
        has_base = True
    return _runtime_codec.encode_gba_city_runtime_table(state, base_table=bytes(base) if has_base else None)


def _materialize_officer_runtime_b_table_from_state(state: GameState) -> bytes:
    base = bytearray(int(_officer_runtime.GBA_OFFICER_RUNTIME_B_TABLE_SIZE))
    has_base = False
    for officer in list(getattr(state, "officers", []) or []):
        officer_id = int(getattr(officer, "id", -1))
        if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= officer_id <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
            continue
        raw = bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or b"")
        if len(raw) < int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE):
            continue
        start = _runtime_b_table_offset(officer_id)
        base[start:start + int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE)] = raw[:int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE)]
        has_base = True
    table = _officer_runtime.pack_gba_officer_runtime_b_table(state, base_table=bytes(base) if has_base else None)
    _sync_officer_runtime_b_raw_records_from_table(state, table)
    return table


def _sync_officer_runtime_b_raw_records_from_table(state: GameState, table: bytes | bytearray) -> None:
    """Mirror the authoritative runtime-B table into each officer's raw record.

    ``pack_gba_officer_runtime_b_record`` writes officer attributes over the
    base bytes (status/area/``status_b09`` and the ``mode-next``/``linked-next``
    ``0xFFFF`` sentinels), so the packed ``0x020159C8`` table is the ROM-faithful
    record.  Each officer's ``gba_runtime_b_raw_record`` cache is otherwise the
    CSV-hydrated bytes and never re-packed, so it stays stale (zeros) at those
    offsets.  The battle runtime-B preflights (``0x0805AD1C`` and the other
    ``record/table mirrors diverged`` checks) reject any object/table mismatch,
    so the cache must equal its table slice.
    """
    stride = int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE)
    raw = bytes(table)
    for officer in list(getattr(state, "officers", []) or []):
        officer_id = int(getattr(officer, "id", -1))
        if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= officer_id <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
            continue
        start = _runtime_b_table_offset(officer_id)
        if start + stride > len(raw):
            continue
        officer.gba_runtime_b_raw_record = raw[start:start + stride]


def _sync_materialized_officers_from_setup_tables(
    state: GameState,
    runtime_a_table: bytes | bytearray,
    profile_table: bytes | bytearray,
    custom_table: bytes | bytearray,
    runtime_b_table: bytes | bytearray | None = None,
) -> None:
    for officer in list(getattr(state, "officers", []) or []):
        officer_id = int(getattr(officer, "id", -1))
        if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= officer_id <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
            continue
        if runtime_b_table is not None:
            b_start = _runtime_b_table_offset(officer_id)
            b_rec = bytes(runtime_b_table[b_start:b_start + int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE)])
            if len(b_rec) >= int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE):
                _officer_runtime.hydrate_officer_from_gba_runtime_b_record(officer, b_rec)
        start = _runtime_a_table_offset(officer_id)
        rec = bytes(runtime_a_table[start:start + int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE)])
        if len(rec) < int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE):
            continue
        _officer_runtime.hydrate_officer_from_gba_runtime_a_record(officer, rec)
        officer.status_b09 = int(rec[0x09]) & 0xFF
        profile_index = _runtime_a_table_profile_index(runtime_a_table, officer_id)
        if profile_index < 0:
            continue
        profile_rec = _profile_table_record(profile_table, custom_table, profile_index)
        _profile.hydrate_officer_from_gba_profile_record(officer, profile_rec, profile_index=profile_index)
        setattr(officer, "gba_profile_byte_18", int(profile_rec[0x18]) & 0xFF)


def _sync_materialized_cities_from_runtime_table(
    state: GameState,
    city_runtime_table: bytes | bytearray,
) -> None:
    by_id = {int(getattr(city, "id", -1)): city for city in list(getattr(state, "cities", []) or [])}
    for city_id in range(int(_runtime_codec.GBA_CITY_RUNTIME_COUNT)):
        city = by_id.get(int(city_id))
        if city is None:
            continue
        start = city_id * int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE)
        rec = bytes(city_runtime_table[start:start + int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE)])
        if len(rec) < int(_runtime_codec.GBA_CITY_RUNTIME_STRIDE):
            continue
        _runtime_codec.apply_gba_city_runtime_record(city, rec)


def _scenario_force_head_08009040(
    state: GameState,
    runtime_a_table: bytes | bytearray,
    officer_id: int,
) -> bool:
    owner = int(bytes(runtime_a_table)[_runtime_a_table_offset(officer_id) + 0x0A]) & 0xFF
    if owner == 0xFF:
        return False
    force = state.get_force(owner) if hasattr(state, "get_force") else None
    if force is None:
        raise ValueError(f"0x08009040 owner force {owner} missing for officer {officer_id}")
    raw = bytes(getattr(force, "gba_runtime_raw_record", b"") or b"")
    if len(raw) < int(_force_runtime.GBA_FORCE_RUNTIME_STRIDE):
        raise ValueError(f"0x08009040 force {owner} runtime raw record is missing")
    head = int(raw[0x00]) | (int(raw[0x01]) << 8)
    return int(head) == (int(officer_id) & 0xFFFF)


def _rand_08071500(rng: object, n: int) -> int:
    return int(getattr(rng, "rand")(max(1, int(n))))


def _shuffle_work_table_0808937c(table: bytearray, rng: object, width: int) -> None:
    width_i = int(width)
    for idx in range(width_i):
        other = _rand_08071500(rng, width_i)
        tmp = int(table[idx])
        table[idx] = int(table[other])
        table[other] = tmp


def _state_required_raw_table(state: GameState, attr: str, size: int, label: str) -> bytearray:
    raw = getattr(state, attr, b"")
    if not raw:
        raise ValueError(f"{label} raw mirror is required")
    data = _raw_bytes(raw, int(size))
    if len(data) != int(size):
        raise ValueError(f"{label} raw mirror size mismatch")
    return bytearray(data)


def _scenario_normal_force_count_0808937c(state: GameState) -> int:
    header = _raw_bytes(getattr(state, "gba_scenario_header_raw", b""), GBA_SCENARIO_HEADER_SIZE)
    count = int(header[0x04]) & 0xFF
    if count <= 0:
        raise ValueError("scenario header normal-force count is zero")
    return count


def _extract_city_contact_matrix_080aab0c_raw(rom: bytes | bytearray | memoryview) -> bytes:
    raw = bytes(rom)
    start = GBA_CITY_CONTACT_MATRIX_080AAB0C_ADDR - GBA_ROM_BASE
    size = GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT * GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT
    if start < 0 or start + size > len(raw):
        raise ValueError("GBA city contact matrix 0x080AAB0C is outside ROM bytes")
    return raw[start:start + size]


def _city_contact_matrix_from_static_neighbor_slots_080aab0c(state: GameState) -> bytes:
    size = GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT * GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT
    matrix = bytearray(size)
    cities_by_id = {int(getattr(city, "id", -1)): city for city in list(getattr(state, "cities", []) or [])}
    for source_city_id in range(GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT):
        city = cities_by_id.get(source_city_id)
        if city is None:
            raise ValueError(f"city {source_city_id} missing for 0x080AAB0C contact matrix")
        slots = list(getattr(city, "static_neighbor_slots", []) or [])
        if not slots:
            slots = list(getattr(city, "connected_cities", []) or [])
        for target_city_id in slots:
            target = int(target_city_id)
            if target == 0xFF:
                continue
            if not (0 <= target < GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT):
                raise ValueError(f"city {source_city_id} has invalid static neighbor slot {target}")
            matrix[source_city_id * GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT + target] = 1
    return bytes(matrix)


def _city_contact_080aab0c(raw_matrix: bytes | bytearray, source_city_id: int, target_city_id: int) -> bool:
    source = int(source_city_id)
    target = int(target_city_id)
    if not (0 <= source < GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT and 0 <= target < GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT):
        return False
    raw = bytes(raw_matrix)
    index = source * GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT + target
    return len(raw) > index and int(raw[index]) == 1


def rebuild_gba_force_contact_matrix_0806270c(state: GameState, rom: bytes | bytearray | memoryview | None = None) -> dict[str, object]:
    """Mirror GBA `0x0806270C`: rebuild `0x02010BD8` force contact bit0."""
    if rom is not None:
        city_matrix = _extract_city_contact_matrix_080aab0c_raw(bytes(rom))
    else:
        existing_raw = getattr(state, "gba_city_contact_matrix_080aab0c_raw", b"")
        if existing_raw:
            city_matrix = bytes(_raw_bytes(
                existing_raw,
                GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT * GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT,
            ))
        else:
            city_matrix = _city_contact_matrix_from_static_neighbor_slots_080aab0c(state)
    state.gba_city_contact_matrix_080aab0c_raw = bytes(city_matrix)

    force_size = GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT * GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT
    force_matrix = bytearray(_raw_bytes(getattr(state, "gba_force_contact_matrix_02010bd8_raw", b""), force_size))
    for index in range(len(force_matrix)):
        force_matrix[index] &= 0xFE

    cities_by_id = {int(getattr(city, "id", -1)): city for city in list(getattr(state, "cities", []) or [])}
    set_count = 0
    for source_city_id in range(GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT):
        source_city = cities_by_id.get(source_city_id)
        if source_city is None:
            continue
        source_force_id = int(getattr(source_city, "force_id", -1))
        if not (0 <= source_force_id < GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT):
            continue
        for target_city_id in range(GBA_CITY_CONTACT_MATRIX_080AAB0C_COUNT):
            if not _city_contact_080aab0c(city_matrix, source_city_id, target_city_id):
                continue
            target_city = cities_by_id.get(target_city_id)
            if target_city is None:
                continue
            target_force_id = int(getattr(target_city, "force_id", -1))
            if not (0 <= target_force_id < GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT):
                continue
            a = source_force_id * GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT + target_force_id
            b = target_force_id * GBA_FORCE_CONTACT_MATRIX_02010BD8_COUNT + source_force_id
            before_a = int(force_matrix[a]) & 1
            before_b = int(force_matrix[b]) & 1
            force_matrix[a] |= 1
            force_matrix[b] |= 1
            set_count += (1 if before_a == 0 else 0) + (1 if before_b == 0 and b != a else 0)

    state.gba_force_contact_matrix_02010bd8_raw = bytes(force_matrix)
    record = {
        "addr": 0x0806270C,
        "city_contact_addr": GBA_CITY_CONTACT_MATRIX_080AAB0C_ADDR,
        "city_contact_size": len(city_matrix),
        "force_contact_size": len(force_matrix),
        "bit0_set_entries": int(sum(1 for value in force_matrix if int(value) & 1)),
        "new_bit0_set_writes": int(set_count),
    }
    state.gba_last_force_contact_matrix_rebuild_0806270c = dict(record)
    return record


def apply_gba_scenario_random_setup_0808937c(state: GameState, rng: object | None = None) -> dict[str, object]:
    """Mirror GBA scenario random setup rooted at ``0x0808937C``.

    The native routine always initializes the three work tables, then returns
    unless ``0x02013500 bit 0x10`` is set.
    """
    rng_obj = _rom_rng.rng if rng is None else rng
    table_ba70 = bytearray(range(GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_SIZE))
    table_bb07 = bytearray(range(GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_SIZE))
    table_bb17 = bytearray(range(GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_SIZE))
    state.gba_work_0201ba70_raw = bytes(table_ba70)
    state.gba_work_0201bb07_raw = bytes(table_bb07)
    state.gba_work_0201bb17_raw = bytes(table_bb17)

    flags = int(getattr(state, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
    record: dict[str, object] = {
        "addr": GBA_SCENARIO_RANDOM_SETUP_0808937C_ADDR,
        "routine_kind": "scenario_random_setup",
        "flag_addr": GBA_SCENARIO_RANDOM_SETUP_FLAG_ADDR,
        "flag_mask": GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK,
        "controlled_by_flag": "0x02013500 bit 0x10",
        "flag_set": bool(flags & GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK),
        "work_table_addrs": {
            "0201BA70": GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_ADDR,
            "0201BB07": GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_ADDR,
            "0201BB17": GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_ADDR,
        },
        "rom_bl_targets_0808937c": GBA_SCENARIO_RANDOM_SETUP_BL_TARGETS_0808937C,
        "tables_initialized": True,
        "randomized": False,
        "modeled_officers": 0,
        "runtime_a_table_written_officers": 0,
        "profile_table_written_officers": 0,
        "lane_setter_08006dfc_calls": 0,
        "type7_skipped_officers": 0,
        "missing_officer_ids": (),
        "force_relation_count": 0,
        "attack_slot_count": 0,
        "runtime_a_table_size": len(getattr(state, "gba_officer_runtime_a_table_raw", b"") or b""),
        "runtime_b_table_size": len(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b""),
        "city_runtime_table_size": len(getattr(state, "gba_city_runtime_table_raw", b"") or b""),
        "profile_table_size": len(getattr(state, "gba_profile_table_raw", b"") or b""),
        "custom_profile_table_size": len(getattr(state, "gba_custom_profile_table_raw", b"") or b""),
        "slot5_remove_08009af8_calls": 0,
        "slot5_insert_08009b28_calls": 0,
        "slot6_remove_08009b8c_calls": 0,
        "slot6_insert_08009bbc_calls": 0,
        "direct_lane_setter_08006dfc_calls": 0,
    }
    if not bool(flags & GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK):
        state.gba_last_scenario_random_setup_0808937c = dict(record)
        return record

    runtime_a_table = _state_required_raw_table(
        state,
        "gba_officer_runtime_a_table_raw",
        int(_officer_runtime.GBA_OFFICER_RUNTIME_A_TABLE_SIZE),
        "scenario officer runtime-A table",
    )
    runtime_b_table = _state_required_raw_table(
        state,
        "gba_officer_runtime_b_table_raw",
        int(_officer_runtime.GBA_OFFICER_RUNTIME_B_TABLE_SIZE),
        "scenario officer runtime-B table",
    )
    city_runtime_table = _state_required_raw_table(
        state,
        "gba_city_runtime_table_raw",
        int(_runtime_codec.GBA_CITY_RUNTIME_TABLE_SIZE),
        "city runtime table",
    )
    profile_table = _state_required_raw_table(
        state,
        "gba_profile_table_raw",
        int(_profile.GBA_PROFILE_ROM_COUNT) * int(_profile.GBA_PROFILE_STRIDE),
        "profile table",
    )
    custom_table = _state_required_raw_table(
        state,
        "gba_custom_profile_table_raw",
        int(_profile.GBA_CUSTOM_PROFILE_TABLE_SIZE),
        "custom profile table",
    )
    record["runtime_a_table_size"] = len(runtime_a_table)
    record["runtime_b_table_size"] = len(runtime_b_table)
    record["city_runtime_table_size"] = len(city_runtime_table)
    record["profile_table_size"] = len(profile_table)
    record["custom_profile_table_size"] = len(custom_table)

    by_id = {int(getattr(o, "id", -1)): o for o in list(getattr(state, "officers", []) or [])}
    missing: list[int] = []
    modeled = 0
    runtime_written = 0
    profile_written = 0
    lane_setter_calls = 0
    direct_lane_setter_calls = 0
    slot5_remove_calls = 0
    slot5_insert_calls = 0
    slot6_remove_calls = 0
    slot6_insert_calls = 0
    type7_skipped = 0
    for officer_id in range(1, GBA_SCENARIO_RANDOM_SETUP_OFFICER_COUNT + 1):
        officer = by_id.get(officer_id)
        kind = _runtime_a_table_officer_type_080071e0(runtime_a_table, officer_id)
        special_lane = -1
        if kind == 5:
            special_lane = _rand_08071500(rng_obj, 0x2B)
            old_lane = _runtime_a_table_city_lane_08006dc8(runtime_a_table, officer_id)
            _remove_officer_from_city_slot5_chain_08009af8(
                city_runtime_table,
                runtime_a_table,
                runtime_b_table,
                old_lane,
                officer_id,
            )
            slot5_remove_calls += 1
            _insert_officer_into_city_slot5_chain_08009b28(
                city_runtime_table,
                runtime_a_table,
                runtime_b_table,
                special_lane,
                officer_id,
                force_head_08009040=_scenario_force_head_08009040(state, runtime_a_table, officer_id),
            )
            slot5_insert_calls += 1
            lane_setter_calls += 1
        elif kind == 6:
            special_lane = _rand_08071500(rng_obj, 0x2B)
            old_lane = _runtime_a_table_city_lane_08006dc8(runtime_a_table, officer_id)
            _remove_officer_from_city_slot6_chain_08009b8c(
                city_runtime_table,
                runtime_a_table,
                runtime_b_table,
                old_lane,
                officer_id,
            )
            slot6_remove_calls += 1
            _insert_officer_into_city_slot6_chain_08009bbc(
                city_runtime_table,
                runtime_a_table,
                runtime_b_table,
                special_lane,
                officer_id,
                force_head_08009040=_scenario_force_head_08009040(state, runtime_a_table, officer_id),
            )
            slot6_insert_calls += 1
            _set_runtime_a_table_city_lane_08006dfc(runtime_a_table, officer_id, special_lane)
            direct_lane_setter_calls += 1
            lane_setter_calls += 1
        elif kind == 7:
            type7_skipped += 1
            if officer is None:
                missing.append(officer_id)
                continue
            setattr(officer, "gba_scenario_random_setup_special_lane", int(special_lane))
            modeled += 1
            continue
        runtime_10_70 = _rand_08071500(rng_obj, 5) + 3
        profile_18 = _rand_08071500(rng_obj, 0x96)
        profile_1a_f000 = _rand_08071500(rng_obj, 0x10)
        profile_1a_0f00 = _rand_08071500(rng_obj, 0x10)
        hidden_0038 = _rand_08071500(rng_obj, 8)
        hidden_01c0 = _rand_08071500(rng_obj, 8)
        hidden_0e00 = _rand_08071500(rng_obj, 8)
        _set_runtime_a_table_word_mask(runtime_a_table, officer_id, 0x10, 0x0070, runtime_10_70)
        runtime_written += 1
        profile_index = _runtime_a_table_profile_index(runtime_a_table, officer_id)
        if profile_index >= 0:
            _set_profile_table_u8(profile_table, custom_table, profile_index, 0x18, profile_18)
            _set_profile_table_word_mask(profile_table, custom_table, profile_index, _profile.PROFILE_FAMILY_PERSONALITY, 0xF000, profile_1a_f000)
            _set_profile_table_word_mask(profile_table, custom_table, profile_index, _profile.PROFILE_FAMILY_PERSONALITY, 0x0F00, profile_1a_0f00)
            _set_profile_table_word_mask(profile_table, custom_table, profile_index, _profile.PROFILE_HIDDEN_TRAITS, 0x0038, hidden_0038)
            _set_profile_table_word_mask(profile_table, custom_table, profile_index, _profile.PROFILE_HIDDEN_TRAITS, 0x01C0, hidden_01c0)
            _set_profile_table_word_mask(profile_table, custom_table, profile_index, _profile.PROFILE_HIDDEN_TRAITS, 0x0E00, hidden_0e00)
            profile_written += 1
        if officer is None:
            missing.append(officer_id)
            continue
        setattr(officer, "gba_scenario_random_setup_special_lane", int(special_lane))
        modeled += 1
    state.gba_officer_runtime_a_table_raw = bytes(runtime_a_table)
    state.gba_officer_runtime_b_table_raw = bytes(runtime_b_table)
    _sync_officer_runtime_b_raw_records_from_table(state, runtime_b_table)
    state.gba_city_runtime_table_raw = bytes(city_runtime_table)
    state.gba_profile_table_raw = bytes(profile_table)
    state.gba_custom_profile_table_raw = bytes(custom_table)
    _sync_materialized_officers_from_setup_tables(state, runtime_a_table, profile_table, custom_table, runtime_b_table)
    _sync_materialized_cities_from_runtime_table(state, city_runtime_table)

    _shuffle_work_table_0808937c(table_ba70, rng_obj, GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_SIZE)
    _shuffle_work_table_0808937c(table_bb07, rng_obj, GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_SIZE)
    _shuffle_work_table_0808937c(table_bb17, rng_obj, GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_SIZE)
    state.gba_work_0201ba70_raw = bytes(table_ba70)
    state.gba_work_0201bb07_raw = bytes(table_bb07)
    state.gba_work_0201bb17_raw = bytes(table_bb17)

    force_count = _scenario_normal_force_count_0808937c(state)
    relation_count = 0
    for source_id in range(force_count):
        source = state.get_force(source_id) if hasattr(state, "get_force") else None
        if source is None:
            raise ValueError(f"scenario force {source_id} is missing")
        rels = getattr(source, "directed_relations", None)
        if not isinstance(rels, dict):
            rels = {}
            source.directed_relations = rels
        for target_id in range(force_count):
            if source_id == target_id:
                continue
            rels[int(target_id)] = _rand_08071500(rng_obj, 0x29) + 0x0A
            relation_count += 1
        if hasattr(source, "sync_directed_relations_raw_record"):
            source.sync_directed_relations_raw_record()

    attack_slot_count = 0
    if force_count <= 1:
        raise ValueError("scenario random setup requires at least two normal forces")
    for source_id in range(force_count):
        source = state.get_force(source_id) if hasattr(state, "get_force") else None
        if source is None:
            raise ValueError(f"scenario force {source_id} is missing")
        while True:
            target_id = _rand_08071500(rng_obj, force_count)
            if target_id != source_id:
                break
        source.com_attack_target_force_slot = int(target_id)
        if hasattr(source, "sync_com_target_slots_raw_record"):
            source.sync_com_target_slots_raw_record()
        attack_slot_count += 1

    record.update({
        "randomized": True,
        "modeled_officers": int(modeled),
        "runtime_a_table_written_officers": int(runtime_written),
        "profile_table_written_officers": int(profile_written),
        "lane_setter_08006dfc_calls": int(lane_setter_calls),
        "direct_lane_setter_08006dfc_calls": int(direct_lane_setter_calls),
        "slot5_remove_08009af8_calls": int(slot5_remove_calls),
        "slot5_insert_08009b28_calls": int(slot5_insert_calls),
        "slot6_remove_08009b8c_calls": int(slot6_remove_calls),
        "slot6_insert_08009bbc_calls": int(slot6_insert_calls),
        "runtime_b_table_size": len(runtime_b_table),
        "city_runtime_table_size": len(city_runtime_table),
        "type7_skipped_officers": int(type7_skipped),
        "missing_officer_ids": tuple(missing),
        "force_count": int(force_count),
        "force_relation_count": int(relation_count),
        "attack_slot_count": int(attack_slot_count),
    })
    state.gba_last_scenario_random_setup_0808937c = dict(record)
    return record


def configure_gba_scenario_history_mode_0808937c(
    state: GameState,
    history_mode: int,
    rng: object | None = None,
) -> dict[str, object]:
    mode = int(history_mode)
    state.gba_scenario_history_mode = int(mode)
    flags = int(getattr(state, "runtime_flags_02013500", 0)) & 0xFFFFFFFF
    if mode == 1:
        flags |= GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK
    else:
        flags &= ~GBA_SCENARIO_RANDOM_SETUP_FLAG_MASK
    state.runtime_flags_02013500 = flags & 0xFFFFFFFF
    state.sync_gba_runtime_work_headers(initialize_global=True)
    record = apply_gba_scenario_random_setup_0808937c(state, rng=rng)
    normalize_state(state)
    return record


def _runtime_a_record(runtime_a_table: bytes | bytearray, officer_id: int) -> bytes:
    oid = int(officer_id)
    if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= oid <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
        raise ValueError(f"officer runtime id out of range: {oid}")
    start = (oid - int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN)) * int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE)
    end = start + int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE)
    raw = bytes(runtime_a_table)
    if len(raw) < end:
        raise ValueError("scenario officer runtime-A table is truncated")
    return raw[start:end]


def _runtime_a_profile_index(runtime_a_table: bytes | bytearray, officer_id: int) -> int:
    data = _officer_runtime.decode_gba_officer_runtime_a_record(_runtime_a_record(runtime_a_table, officer_id))
    return _decode_runtime_u16(data.get("gba_profile_index", 0xFFFF))


def _runtime_a_next_officer_id(runtime_a_table: bytes | bytearray, officer_id: int) -> int:
    data = _officer_runtime.decode_gba_officer_runtime_a_record(_runtime_a_record(runtime_a_table, officer_id))
    return _decode_runtime_u16(data.get("next_officer_id", 0xFFFF))


def _city_owned_officer_chain(city: City, runtime_a_table: bytes | bytearray) -> list[int]:
    head = _u(getattr(city, "head_owned_officer_id", -1), -1)
    if head < 0:
        return []
    out: list[int] = []
    seen: set[int] = set()
    oid = int(head)
    while int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= oid <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
        if oid in seen:
            raise ValueError(f"loop in scenario city officer chain at officer {oid}")
        profile_index = _runtime_a_profile_index(runtime_a_table, oid)
        if profile_index < 0:
            break
        seen.add(oid)
        out.append(oid)
        nxt = _runtime_a_next_officer_id(runtime_a_table, oid)
        if nxt < 0:
            break
        oid = int(nxt)
    return out


def _new_officer(
    officer_id: int,
    force_id: int,
    city_id: int,
    scenario_id: int,
    *,
    runtime_a_record: bytes | bytearray,
    rom: bytes | None,
    profile_table: bytes | None,
) -> Officer:
    runtime_a = _officer_runtime.decode_gba_officer_runtime_a_record(runtime_a_record)
    profile_index = _decode_runtime_u16(runtime_a.get("gba_profile_index", 0xFFFF))
    if not 0 <= profile_index < int(_profile.GBA_PROFILE_ROM_COUNT):
        raise ValueError(f"active officer {officer_id} has invalid profile index {profile_index}")
    base = (int(scenario_id) * 17 + int(officer_id) + int(profile_index)) % 37
    officer = Officer(
        id=int(officer_id),
        name=f"未命名_{int(officer_id):03d}",
        name_ch=f"未命名_{int(officer_id):03d}",
        leadership=52 + (base % 35),
        martial=45 + (base % 45),
        intelligence=60 + ((base * 3) % 35),
        politics=62 + ((base * 5) % 30),
        charm=58 + ((base * 7) % 35),
        infantry=65,
        archers=55,
        cavalry=50,
        naval=35,
        ambition=base % 15,
        loyalty_base=5 + (base % 7),
        force_id=int(force_id),
        city_id=int(city_id),
        loyalty=76 + (base % 20),
        age=30 + (base % 20),
        birth_year=0,
        death_year=0,
        unit_soldiers=0,
        morale=70 + (base % 25),
        training=68 + (base % 25),
        compatibility=(75 + base) % 150,
        civil_experience=20 + base,
        profile_family_id=base & 0xFF,
        profile_personality_byte=(base << 1) & 0xFF,
        profile_hidden_traits_word=(base * 0x111) & 0xFFFF,
        gba_profile_index=int(profile_index),
    )
    _officer_runtime.hydrate_officer_from_gba_runtime_a_record(officer, runtime_a_record)
    pidx = int(getattr(officer, "gba_profile_index", -1))
    if 0 <= pidx < int(_profile.GBA_PROFILE_ROM_COUNT):
        if profile_table is not None:
            start = pidx * int(_profile.GBA_PROFILE_STRIDE)
            end = start + int(_profile.GBA_PROFILE_STRIDE)
            if len(profile_table) < end:
                raise ValueError("extracted profile table is truncated")
            raw = bytes(profile_table[start:end])
        else:
            if rom is None:
                raise FileNotFoundError("GBA ROM/profile table not available")
            raw = _profile.extract_gba_rom_profile_record(pidx, rom=rom)
        _profile.hydrate_officer_from_gba_profile_record(officer, raw, profile_index=pidx)
    return officer


def _assign_city_unit_soldiers(state: GameState, city: City) -> None:
    ids = [int(v) for v in list(getattr(city, "stationed_officers", []) or [])]
    if not ids:
        return
    total = max(0, int(getattr(city, "draft_pool", 0))) * 100
    base = total // len(ids)
    remainder = total - base * len(ids)
    for index, oid in enumerate(ids):
        officer = state.get_officer(int(oid))
        if officer is None:
            continue
        share = base + (1 if index < remainder else 0)
        officer.unit_soldiers = max(0, int(share))


def _populate_playable_officers(
    state: GameState,
    scenario_id: int,
    *,
    rom: bytes | None,
    profile_table: bytes | None,
    officer_runtime_a_table: bytes | bytearray,
) -> None:
    officers_by_id: dict[int, Officer] = {}
    city_for_officer: dict[int, int] = {}

    for force in list(getattr(state, "forces", []) or []):
        fid = int(getattr(force, "id", -1))
        force.cities = _force_city_ids(state, fid)
        force.officers = []
        force.ruler_id = -1
        if force.cities:
            if int(getattr(force, "head_city_id", -1)) not in force.cities:
                force.head_city_id = int(force.cities[0])
            force.capital_city_id = int(force.cities[0])
        else:
            force.capital_city_id = -1
        force.name = f"F{fid:02d}"

    for city in list(getattr(state, "cities", []) or []):
        cid = int(getattr(city, "id", -1))
        fid = int(getattr(city, "force_id", -1))
        city.stationed_officers = []
        city.governor_id = -1
        if fid < 0:
            continue
        chain = _city_owned_officer_chain(city, officer_runtime_a_table)
        city.stationed_officers = list(chain)
        if chain:
            city.governor_id = int(chain[0])
        for oid in chain:
            previous_city = city_for_officer.get(int(oid))
            if previous_city is not None and int(previous_city) != cid:
                raise ValueError(f"officer {oid} appears in both city {previous_city} and city {cid}")
            city_for_officer[int(oid)] = cid
            if int(oid) not in officers_by_id:
                record = _runtime_a_record(officer_runtime_a_table, int(oid))
                officers_by_id[int(oid)] = _new_officer(
                    int(oid),
                    fid,
                    cid,
                    scenario_id,
                    runtime_a_record=record,
                    rom=rom,
                    profile_table=profile_table,
                )
                officers_by_id[int(oid)].status_b09 = cid & 0xFF
            else:
                officers_by_id[int(oid)].force_id = fid
                officers_by_id[int(oid)].city_id = cid
                officers_by_id[int(oid)].status_b09 = cid & 0xFF

    state.officers = [officers_by_id[oid] for oid in sorted(officers_by_id)]
    for force in list(getattr(state, "forces", []) or []):
        if not list(getattr(force, "cities", []) or []):
            continue
        fid = int(force.id)
        ruler_id = _u(getattr(force, "head_officer_id", -1), -1)
        if not int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= ruler_id <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
            raise ValueError(f"force {fid} has invalid ruler runtime id {ruler_id}")
        if int(ruler_id) not in officers_by_id:
            raise ValueError(f"force {fid} ruler runtime id {ruler_id} is not present in any owned city chain")
        ruler_city = _u(getattr(force, "head_city_id", -1), -1)
        if ruler_city not in force.cities:
            ruler_city = int(force.cities[0])
        ruler = officers_by_id[int(ruler_id)]
        force.ruler_id = int(ruler_id)
        force.head_officer_id = int(ruler_id)
        force.name = str(getattr(ruler, "name", "") or force.name)
        force.officers = sorted(
            int(getattr(officer, "id", -1))
            for officer in officers_by_id.values()
            if int(getattr(officer, "force_id", -1)) == fid
        )

    for city in list(getattr(state, "cities", []) or []):
        _assign_city_unit_soldiers(state, city)


def _runtime_a_record_is_materialized_padding(record: bytes | bytearray) -> bool:
    """Recognize the exact category-7 template copied by ``0x08086E04``."""
    raw = bytes(record)
    if len(raw) != int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE):
        raise ValueError("scenario officer runtime-A record has invalid size")
    return raw == GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10


def _runtime_a_chain_ids(
    runtime_a_table: bytes | bytearray,
    head_id: int,
    *,
    label: str,
) -> tuple[int, ...]:
    current = int(head_id)
    if current < 0:
        return ()
    out: list[int] = []
    seen: set[int] = set()
    while int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN) <= current <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
        if current in seen:
            raise ValueError(f"loop in {label} at officer {current}")
        record = _runtime_a_record(runtime_a_table, current)
        if _runtime_a_record_is_materialized_padding(record):
            raise ValueError(f"{label} references inactive officer {current}")
        seen.add(current)
        out.append(current)
        current = _runtime_a_next_officer_id(runtime_a_table, current)
        if current < 0:
            break
    return tuple(out)


def _materialize_complete_scenario_officer_table(
    state: GameState,
    scenario_id: int,
    *,
    profile_table: bytes,
    officer_runtime_a_table: bytes | bytearray,
) -> None:
    """Materialize all 400 runtime slots after the ``0x08086E04`` template fill.

    The clean CSV officer rows intentionally contain the initially owned city
    chains, while the authoritative scenario runtime-A table also contains the
    slot-5, slot-6, captive and special-force chains used by monthly events.
    Category-7 slots must remain addressable objects because ``0x0806A790``
    later copies scheduled appearance records into the first such slot.
    """
    by_id = {
        int(getattr(officer, "id", -1)): officer
        for officer in list(getattr(state, "officers", []) or [])
    }
    captive_ids: set[int] = set()
    for city in list(getattr(state, "cities", []) or []):
        city_id = int(getattr(city, "id", -1))
        for attr, label in (
            ("head_slot5_ff_officer_id", "city slot-5 chain"),
            ("head_slot6_ff_officer_id", "city slot-6 chain"),
            ("head_captive_officer_id", "city captive chain"),
        ):
            chain = _runtime_a_chain_ids(
                officer_runtime_a_table,
                int(getattr(city, attr, -1)),
                label=f"{label} {city_id}",
            )
            if attr == "head_captive_officer_id":
                captive_ids.update(chain)

    for officer_id in range(
        int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MIN),
        int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX) + 1,
    ):
        record = _runtime_a_record(officer_runtime_a_table, officer_id)
        is_blank = _runtime_a_record_is_materialized_padding(record)
        owner_raw = int(record[0x0A]) & 0xFF
        city_raw = int(record[0x09]) & 0xFF
        force_id = -1 if owner_raw == 0xFF else owner_raw
        city_id = -1 if city_raw == 0xFF else city_raw
        officer = by_id.get(officer_id)
        if officer is None:
            if is_blank:
                officer = Officer(
                    id=officer_id,
                    name=f"未登场_{officer_id:03d}",
                    name_ch=f"未登场_{officer_id:03d}",
                    force_id=-1,
                    city_id=-1,
                    is_alive=False,
                    gba_profile_index=-1,
                )
                _officer_runtime.hydrate_officer_from_gba_runtime_a_record(officer, record)
            else:
                officer = _new_officer(
                    officer_id,
                    force_id,
                    city_id,
                    scenario_id,
                    runtime_a_record=record,
                    rom=None,
                    profile_table=profile_table,
                )
            by_id[officer_id] = officer
        else:
            _officer_runtime.hydrate_officer_from_gba_runtime_a_record(officer, record)
        officer.force_id = force_id
        officer.city_id = city_id
        officer.status_b09 = city_raw
        officer.is_captured = officer_id in captive_ids

    state.officers = [by_id[officer_id] for officer_id in sorted(by_id)]


def _raw_len(value: object) -> int:
    if isinstance(value, str):
        try:
            return len(bytes.fromhex(value))
        except ValueError:
            return 0
    if isinstance(value, memoryview):
        return len(value.tobytes())
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    return 0


def _ensure_zero_work_mirror(state: GameState, attr: str, size: int) -> None:
    if _raw_len(getattr(state, attr, b"")) < int(size):
        setattr(state, attr, bytes(int(size)))


def _initialize_strategic_runtime_work_mirrors(state: GameState) -> None:
    _ensure_zero_work_mirror(state, "gba_last_per_city_work_table_raw", GBA_SAVED_CITY_WORK_TABLE_0201A9A4_SIZE)
    _ensure_zero_work_mirror(state, "gba_city_flag_table_0201c44c_raw", GBA_CITY_FLAG_TABLE_0201C44C_SIZE)
    state.gba_city_contact_matrix_080aab0c_raw = _city_contact_matrix_from_static_neighbor_slots_080aab0c(state)
    _ensure_zero_work_mirror(state, "gba_force_summary_table_0200fe8c_raw", GBA_FORCE_SUMMARY_TABLE_0200FE8C_SIZE)


def _materialize_scenario_officer_runtime_a_padding(raw_table: bytes | bytearray) -> bytes:
    raw = bytearray(_raw_bytes(raw_table, int(_officer_runtime.GBA_OFFICER_RUNTIME_A_TABLE_SIZE)))
    stride = int(_officer_runtime.GBA_OFFICER_RUNTIME_A_STRIDE)
    for start in range(0, len(raw), stride):
        record = raw[start:start + stride]
        if len(record) == stride and not any(record):
            raw[start:start + stride] = GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10
    return bytes(raw)


def _initialize_scenario_officer_runtime_b_table_08008b34(state: GameState) -> bytes:
    """Reproduce ``0x08086E94 -> 0x08008B34`` over ids ``1..header+0x06``.

    RAM is zero before the loop.  Only the scenario's declared initial officer
    count receives the fixed 0x1C-byte template; later annual appearances call
    ``0x08008B34`` for their reused slot individually.
    """
    header = _raw_bytes(getattr(state, "gba_scenario_header_raw", b""), GBA_SCENARIO_HEADER_SIZE)
    count = int.from_bytes(header[0x06:0x08], "little")
    if not 0 <= count <= int(_officer_runtime.GBA_OFFICER_RUNTIME_ID_MAX):
        raise ValueError(f"scenario header +0x06 officer count is invalid: {count}")
    table = bytearray(int(_officer_runtime.GBA_OFFICER_RUNTIME_B_TABLE_SIZE))
    stride = int(_officer_runtime.GBA_OFFICER_RUNTIME_B_STRIDE)
    for officer_id in range(1, count + 1):
        start = (officer_id - 1) * stride
        table[start:start + stride] = GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84
    data = bytes(table)
    _sync_officer_runtime_b_raw_records_from_table(state, data)
    state.gba_last_scenario_runtime_b_init_08008b34 = {
        "addr": GBA_SCENARIO_OFFICER_RUNTIME_B_INIT_08008B34_ADDR,
        "template_addr": GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84_ADDR,
        "officer_count": count,
    }
    return data


def build_scenario(scenario_id: int) -> GameState:
    """Build a playable state from GBA scenario runtime/static tables."""
    sid = int(scenario_id)
    if sid not in SCENARIOS:
        raise ValueError(f"scenario_id must be one of {sorted(SCENARIOS)}, got {scenario_id}")

    manifest = _assets.load_asset_manifest()
    if manifest is not None and str(manifest.get("asset_format", "")) == _assets.GBA_CSV_GAME_DATA_FORMAT_ID:
        try:
            from .csv_game_data import load_scenario_from_csv, read_global_runtime_template_02013500, read_runtime_raw_table
        except Exception:
            from csv_game_data import load_scenario_from_csv, read_global_runtime_template_02013500, read_runtime_raw_table  # type: ignore
        state = load_scenario_from_csv(sid)
        for force in list(getattr(state, "forces", []) or []):
            raw_record = getattr(force, "gba_runtime_raw_record", b"")
            if isinstance(raw_record, str):
                try:
                    raw_record = bytes.fromhex(raw_record)
                except ValueError:
                    raw_record = b""
            if isinstance(raw_record, (bytes, bytearray)) and len(raw_record) == int(_force_runtime.GBA_FORCE_RUNTIME_STRIDE):
                _force_runtime.hydrate_force_from_gba_force_runtime_record(force, raw_record)
        state.gba_officer_runtime_a_table_raw = _materialize_scenario_officer_runtime_a_padding(read_runtime_raw_table(
            f"scenario_{sid}_officer_runtime_a",
            int(_officer_runtime.GBA_OFFICER_RUNTIME_A_TABLE_SIZE),
        ))
        state.gba_profile_table_raw = read_runtime_raw_table(
            "profile_table",
            int(_profile.GBA_PROFILE_ROM_COUNT) * int(_profile.GBA_PROFILE_STRIDE),
        )
        state.gba_custom_profile_table_raw = read_runtime_raw_table(
            "custom_profile_table",
            int(_profile.GBA_CUSTOM_PROFILE_TABLE_SIZE),
        )
        _materialize_complete_scenario_officer_table(
            state,
            sid,
            profile_table=state.gba_profile_table_raw,
            officer_runtime_a_table=state.gba_officer_runtime_a_table_raw,
        )
        state.gba_city_runtime_table_raw = _materialize_city_runtime_table_from_state(state)
        state.gba_officer_runtime_b_table_raw = _initialize_scenario_officer_runtime_b_table_08008b34(state)
        _initialize_global_runtime_template_02013500_08086d6c(
            state,
            sid,
            read_global_runtime_template_02013500(),
        )
        refresh_gba_special_force_record_table_0806357c(state)
        if hasattr(state, "set_merchant_first_month_normal_latch"):
            state.set_merchant_first_month_normal_latch(True)
        else:
            state.runtime_flags_02013500 = int(getattr(state, "runtime_flags_02013500", 0)) | 0x40
            state.sync_gba_runtime_work_headers()
        _initialize_strategic_runtime_work_mirrors(state)
        gba_battle_initialize_init_work_from_power_on_0800020c(state)
        rebuild_gba_force_contact_matrix_0806270c(state)
        apply_gba_scenario_random_setup_0808937c(state)
        normalize_state(state)
        return state

    rom: bytes | None = None
    profile_table = _assets.read_profile_rom_bank()
    header = _assets.read_scenario_header_record(sid)
    static_raw = _assets.read_static_city_table()
    city_table = _assets.read_scenario_city_init_table(sid)
    force_table = _assets.read_scenario_force_init_table(sid)
    officer_runtime_a_table = _assets.read_scenario_officer_runtime_a_table(sid)
    global_runtime_template = _assets.read_global_runtime_template_02013500()
    if profile_table is None or header is None or static_raw is None or city_table is None or force_table is None or officer_runtime_a_table is None or global_runtime_template is None:
        raise FileNotFoundError(
            "CSV game data is missing; keep game_data/ next to the Python files"
        )
    header_year, header_month = _scenario_header_date(header)
    year, month = _advance_year_month(header_year, header_month)
    static_cities = _decode_static_city_table(static_raw)
    cities = [
        City(
            id=i,
            name=str(static_cities[i]["name"]),
            name_ch=str(static_cities[i]["name"]),
            static_neighbor_slots=list(static_cities[i]["neighbor_slots"]),
            connected_cities=list(static_cities[i]["neighbors"]),
            x=int(static_cities[i]["x"]),
            y=int(static_cities[i]["y"]),
            merchant_static_flags=int(static_cities[i]["trade_flags"]),
        )
        for i in range(int(_runtime.GBA_CITY_RUNTIME_COUNT))
    ]
    forces = [Force(id=i, name=f"F{i:02d}") for i in range(25)]
    state = GameState(
        cities=cities,
        forces=forces,
        current_year=int(year),
        current_month=int(month),
        scenario_id=sid,
    )
    state.gba_scenario_header_raw = bytes(header)
    for city in list(getattr(state, "cities", []) or []):
        cid = int(getattr(city, "id", -1))
        if 0 <= cid < int(_runtime.GBA_CITY_RUNTIME_COUNT):
            start = cid * int(_runtime.GBA_CITY_RUNTIME_STRIDE)
            _runtime.hydrate_city_from_gba_runtime_record(city, city_table[start:start + int(_runtime.GBA_CITY_RUNTIME_STRIDE)])
    state.gba_city_runtime_table_raw = bytes(city_table)
    _force_runtime.hydrate_state_forces_from_gba_force_runtime_table(state, force_table)
    for i, city in enumerate(state.cities):
        city.name = str(static_cities[i]["name"])
        city.name_ch = str(static_cities[i]["name"])
        city.static_neighbor_slots = list(static_cities[i]["neighbor_slots"])
        city.connected_cities = list(static_cities[i]["neighbors"])
        city.x = int(static_cities[i]["x"])
        city.y = int(static_cities[i]["y"])
        city.merchant_static_flags = int(static_cities[i]["trade_flags"])
    officer_runtime_a_table = _materialize_scenario_officer_runtime_a_padding(officer_runtime_a_table)
    _populate_playable_officers(state, sid, rom=rom, profile_table=profile_table, officer_runtime_a_table=officer_runtime_a_table)
    state.gba_officer_runtime_a_table_raw = bytes(officer_runtime_a_table)
    state.gba_officer_runtime_b_table_raw = _initialize_scenario_officer_runtime_b_table_08008b34(state)
    state.gba_profile_table_raw = bytes(profile_table)
    state.gba_custom_profile_table_raw = bytes(_raw_bytes(
        getattr(state, "gba_custom_profile_table_raw", b""),
        int(_profile.GBA_CUSTOM_PROFILE_TABLE_SIZE),
    ))
    _initialize_global_runtime_template_02013500_08086d6c(state, sid, global_runtime_template)
    refresh_gba_special_force_record_table_0806357c(state)
    if hasattr(state, "set_merchant_first_month_normal_latch"):
        state.set_merchant_first_month_normal_latch(True)
    else:
        state.runtime_flags_02013500 = int(getattr(state, "runtime_flags_02013500", 0)) | 0x40
    state.sync_gba_runtime_work_headers()
    _initialize_strategic_runtime_work_mirrors(state)
    gba_battle_initialize_init_work_from_power_on_0800020c(state)
    rebuild_gba_force_contact_matrix_0806270c(state)
    apply_gba_scenario_random_setup_0808937c(state)
    normalize_state(state)
    return state


__all__ = [
    "SCENARIOS",
    "SCENARIO_HEADER_YEARS",
    "SCENARIO_HEADER_MONTHS",
    "SCENARIO_YEARS",
    "SCENARIO_MONTHS",
    "GBA_CITY_RUNTIME_RECORD_POINTER_080A8188_ADDR",
    "GBA_CITY_SLOT5_CHAIN_POINTER_080A82E8_ADDR",
    "GBA_CITY_SLOT6_CHAIN_POINTER_080A8378_ADDR",
    "GBA_OFFICER_CITY_CHAIN_REMOVE_080093C8_ADDR",
    "GBA_OFFICER_CITY_CHAIN_INSERT_080092FC_ADDR",
    "GBA_OFFICER_CITY_SLOT5_INSERT_WRAPPER_08009B28_ADDR",
    "GBA_OFFICER_CITY_SLOT5_REMOVE_WRAPPER_08009AF8_ADDR",
    "GBA_OFFICER_CITY_SLOT6_INSERT_WRAPPER_08009BBC_ADDR",
    "GBA_OFFICER_CITY_SLOT6_REMOVE_WRAPPER_08009B8C_ADDR",
    "GBA_OFFICER_FORCE_HEAD_TEST_08009040_ADDR",
    "GBA_OFFICER_RUNTIME_A_0100_TEST_08007B9C_ADDR",
    "GBA_OFFICER_RUNTIME_A_LANE_GETTER_08006DC8_ADDR",
    "GBA_OFFICER_RUNTIME_A_LANE_SETTER_08006DFC_ADDR",
    "GBA_OFFICER_RUNTIME_A_MASK_TEST_080079CC_ADDR",
    "GBA_OFFICER_RUNTIME_A_NEXT_CLEAR_08006854_ADDR",
    "GBA_OFFICER_RUNTIME_A_NEXT_GETTER_08006880_ADDR",
    "GBA_OFFICER_RUNTIME_A_NEXT_SETTER_080068A4_ADDR",
    "GBA_OFFICER_RUNTIME_A_OWNER_BYTE_SETTER_08006F7C_ADDR",
    "GBA_OFFICER_RUNTIME_A_RECORD_POINTER_080067C4_ADDR",
    "GBA_OFFICER_RUNTIME_A_TYPE_SETTER_08007210_ADDR",
    "GBA_OFFICER_RUNTIME_A_WORD10_CLEAR_08007A70_ADDR",
    "GBA_OFFICER_RUNTIME_B_FLAGS_CLEAR_08007B58_ADDR",
    "GBA_OFFICER_RUNTIME_B_FLAGS_GETTER_08007B34_ADDR",
    "GBA_OFFICER_RUNTIME_B_FLAGS_SETTER_08007AF4_ADDR",
    "GBA_OFFICER_RUNTIME_B_RECORD_POINTER_0800680C_ADDR",
    "GBA_SCENARIO_RANDOM_SETUP_BL_TARGETS_0808937C",
    "GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BA70_ADDR",
    "GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB07_ADDR",
    "GBA_SCENARIO_RANDOM_SETUP_TABLE_0201BB17_ADDR",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10_ADDR",
    "GBA_SCENARIO_OFFICER_RUNTIME_A_BLANK_TEMPLATE_081F7F10",
    "GBA_SCENARIO_OFFICER_RUNTIME_B_INIT_08008B34_ADDR",
    "GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84_ADDR",
    "GBA_SCENARIO_OFFICER_RUNTIME_B_TEMPLATE_080D2F84",
    "build_scenario",
    "apply_gba_scenario_random_setup_0808937c",
    "configure_gba_scenario_history_mode_0808937c",
    "rebuild_gba_force_contact_matrix_0806270c",
]
