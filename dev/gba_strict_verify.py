"""One run over the game, its data and the tools of this folder.

New games are played through the ROM's own loops, a war is launched, fought and
settled, a game is saved and loaded; then the asset extraction and every
regression of this folder follow.  ``GROUPS`` names the parts; every part is in
one group, and the run without a group is all groups one after the other.

Run from this directory with:
    python3 -S gba_strict_verify.py                 the whole run
    python3 -S gba_strict_verify.py --list          the groups and their parts
    python3 -S gba_strict_verify.py --group NAME    one group, again for another
"""

from __future__ import annotations

import argparse
import copy
import importlib
import json
import os
import pickle
import re
import sys
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, NamedTuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import gba_local_files as _local_files
import game_data_ready  # the folder of the game on the path, and its data there
import run_game as _run_game

CHECKS = ROOT / "checks"
from gba_post_boundary_audit import current_remaining_boundary_count
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def _token(parts: Iterable[str]) -> str:
    return "".join(parts)


FORBIDDEN_DIRECT_TOKENS = (
    _token(("runtime_", "1e")),
    _token(("runtime_", "1f")),
    _token(("gba_", "head_")),
    _token(("gba_", "force_runtime_raw_record")),
    _token(("gba_", "directed_relations")),
    _token(("gba_", "city_soldiers_summary")),
    _token(("force_runtime_", "36")),
    _token(("joint_operation_field_", "36")),
    _token(("hostility", "_map")),
    _token(("city.", "turn_days_used")),
    _token(("back-", "compat")),
    _token(("legacy", " saves")),
    _token(("older", " saves")),
    _token(("older", " callers")),
    _token(("compatibility", " alias")),
    _token(("Backward", " compat")),
    _token(("旧", "schema")),
    _token(("wandering_pending_", "sanzoku")),
    _token(("wandering_pending_", "toboku")),
    _token(("joint_or_", "diplomacy")),
)

REQUIRED_CITY_FIELDS = {
    "toboku",
    "sanzoku",
    "gba_runtime_raw_record",
}
REQUIRED_FORCE_FIELDS = {
    "head_officer_id",
    "head_city_id",
    "com_alliance_target_force_slot",
    "com_attack_target_force_slot",
    "force_composite_summary",
    "gba_runtime_raw_record",
}
REQUIRED_GAMESTATE_FIELDS = {
    "gba_global_02013500_raw",
    "gba_scenario_header_raw",
}

REQUIRED_OFFICER_FIELDS = {
    "gba_runtime_a_next_officer_id",
    "gba_runtime_a_capability_flags",
    "gba_profile_index",
    "gba_runtime_a_raw_record",
    "assigned_area_id",
    "battle_side_cost_byte",
    "gba_runtime_b_raw_record",
    "gba_profile_raw_record",
}


def _game_module(name: str) -> Any:
    """``rotk_game.data.<name>``, loaded the way run_game.py loads the game."""
    importlib.import_module("gba_scenario_regression")  # installs the package
    return importlib.import_module("rotk_game.data." + name)


def scan_for_forbidden_tokens(root: Path = ROOT) -> list[str]:
    out: list[str] = []
    self_path = Path(__file__).resolve()
    for path in sorted(root.glob("[!_]*.py")):
        if path.resolve() == self_path:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(errors="ignore")
        for token in FORBIDDEN_DIRECT_TOKENS:
            if token in text:
                out.append(f"{path.name}: forbidden token {token!r}")
    return out


def record_field_check() -> list[str]:
    """The fields of the records are properties on the one memory, and the classes keep nothing beside it."""
    structures = _game_module("structures")
    problems: list[str] = []
    for class_name, required, forbidden in (
        (
            "City",
            REQUIRED_CITY_FIELDS,
            {_token(("runtime_", "1e")), _token(("runtime_", "1f")), "turn_days_used"},
        ),
        (
            "Force",
            REQUIRED_FORCE_FIELDS,
            {_token(("hostility", "_map")), _token(("gba_", "head_officer_id")), _token(("gba_", "head_city_id"))},
        ),
        ("Officer", REQUIRED_OFFICER_FIELDS, set()),
        ("GameState", REQUIRED_GAMESTATE_FIELDS, set()),
    ):
        cls = getattr(structures, class_name)
        names = {name for name in dir(cls) if isinstance(getattr(cls, name), property)}
        missing = sorted(required - names)
        stale = sorted(name for name in forbidden if hasattr(cls, name))
        if missing:
            problems.append(f"{class_name} missing canonical fields: {missing}")
        if stale:
            problems.append(f"{class_name} still has forbidden fields: {stale}")
    state = structures.GameState()
    for row in (state.get_city(0), state.get_force(0), state.get_officer(1)):
        if hasattr(row, "__dict__"):
            problems.append(f"{type(row).__name__} can keep a value outside the memory")
    return problems


def state_table_rows() -> list[str]:
    """The rows "class, field, address, width, empty value" of docs/ARCHITECTURE.md, from the tables of structures.py."""
    structures = _game_module("structures")
    rows: list[str] = []
    for kind, first, fields in (
        ("Officer", structures.OFFICERS_A_02013A88, structures.OFFICER_A_FIELDS),
        ("Officer", structures.OFFICERS_B_020159C8, structures.OFFICER_B_FIELDS),
        ("City", structures.CITIES_02018588, structures.CITY_FIELDS),
        ("Force", structures.FORCES_020194FC, structures.FORCE_FIELDS),
    ):
        for name, offset, width, empty in fields:
            none = "" if empty is None else f"`{empty:X}`"
            rows.append(f"| `{kind}` | `{name}` | `0x{first:08X} +0x{offset:02X}` | {width} | {none} |")
    for kind, fields in (("GameState", (*structures.WORK_FIELDS, *structures.ESTIMATE_FIELDS)), ("BattleState", structures.BATTLE_FIELDS)):
        for name, address, width in fields:
            if isinstance(width, tuple):
                size = f"{width[1]} × 2" if width[0] == "halves" else f"`0x{width[1]:X}`，从头写入"
            else:
                size = {"u8": "1", "u16": "2", "u32": "4"}[width] if isinstance(width, str) else f"`0x{width:X}`"
            rows.append(f"| `{kind}` | `{name}` | `0x{address:08X}` | {size} |  |")
    return rows


def state_table_document_smoke() -> list[str]:
    """docs/ARCHITECTURE.md shows every field of the state with its address and its width, and what each name without an address keeps, and no other."""
    lines = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8").splitlines()
    at = lines.index("| 类 | 字段 | 地址 | 宽度 | 空值 |") + 2
    shown = lines[at:lines.index("", at)]
    rows = state_table_rows()
    problems = [f"docs/ARCHITECTURE.md lacks the row {row}" for row in rows if row not in shown]
    problems += [f"docs/ARCHITECTURE.md has a row that structures.py does not have: {row}" for row in shown if row not in rows]
    structures = _game_module("structures")
    at = lines.index("| 类 | 属性 | 来自 |") + 2
    computed = {}
    for line in lines[at:lines.index("", at)]:
        kind, names, _source = line.strip("| ").split(" | ")
        computed.setdefault(kind.strip("`"), set()).update(name.strip("`").split("(")[0] for name in names.split("、"))
    for kind, tables in (
        ("Officer", (structures.OFFICER_A_FIELDS, structures.OFFICER_B_FIELDS)), ("City", (structures.CITY_FIELDS,)),
        ("Force", (structures.FORCE_FIELDS,)), ("BattleState", (structures.BATTLE_FIELDS,)),
        ("GameState", (structures.WORK_FIELDS, structures.ESTIMATE_FIELDS)),
    ):
        cls = getattr(structures, kind)
        problems += [f"docs/ARCHITECTURE.md names {kind}.{name}, which does not exist" for name in sorted(computed[kind]) if not hasattr(cls, name)]
        named = {row[0] for table in tables for row in table}
        found = {name for name in dir(cls) if isinstance(getattr(cls, name), property) and not name.startswith("_")}
        problems += [f"docs/ARCHITECTURE.md does not say where {kind}.{name} comes from" for name in sorted(found - named - computed[kind])]
    at = lines.index("| 命令 | 名字 | 记住什么 |") + 2
    kept = [line.strip("| ").split(" | ")[1].strip("`") for line in lines[at:lines.index("", at)]]
    problems += [f"docs/ARCHITECTURE.md does not say what {name} keeps" for name in structures.PROGRESS if name not in kept]
    problems += [f"docs/ARCHITECTURE.md explains {name}, which structures.PROGRESS does not list" for name in kept if name not in structures.PROGRESS]
    if len(set(kept)) != len(kept) or len(set(structures.PROGRESS)) != len(structures.PROGRESS):
        problems.append("a name of structures.PROGRESS stands twice")
    problems += [f"structures.PROGRESS holds {name}, which does not end with an address of the code" for name in structures.PROGRESS
                 if not re.search(r"_08[0-9a-f]{6}$", name)]
    return problems


def state_copy_smoke() -> list[str]:
    """copy, deepcopy and pickle give a state its own memory, its own rows and its own battle."""
    problems: list[str] = []
    state = _game_module("scenario_data").build_scenario(2)
    work = bytearray(state.gba_current_battle_work_raw)
    work[7] = 5
    state.gba_current_battle_work_raw = work
    _game_module("battle_scene").open_battle(state)
    leader = state.get_officer(state.get_city(5).stationed_officers[0])
    leader.battle_runtime_mode_next_officer_id = -1
    state.write(0x0200F3EC, leader.id.to_bytes(2, "little") + b"\xff" * 10)
    before = bytes(state.memory)
    for how, copied in (
        ("copy", copy.copy(state)), ("deepcopy", copy.deepcopy(state)), ("pickle", pickle.loads(pickle.dumps(state))),
    ):
        if bytes(copied.memory) != before:
            problems.append(f"{how}: the memory of the copied state is another one")
        rows = (*copied.officers, *copied.cities, *copied.forces, copied.battle, copied.battle.estimate_0200efb0)
        if any(row.memory is not copied.memory for row in rows):
            problems.append(f"{how}: a row of the copied state shows another memory")
        if [unit for side in (0, 1) for unit in _game_module("battle_records").side_units_080408f4(copied, side, True)] != [leader.id]:
            problems.append(f"{how}: the battle of the copied state has other units")
        copied.get_city(5).gold, copied.battle.weather = 1, 3
        if bytes(state.memory) != before:
            problems.append(f"{how}: writing to the copied state changed the first one")
    return problems


def record_offset_smoke() -> list[str]:
    """Single bytes of the records of a city, a ruler and a person, by offset, and what the game's own functions read there."""
    problems: list[str] = []
    structures, commands = _game_module("structures"), importlib.import_module("rotk_game.game.commands")
    state = structures.GameState()

    city = state.get_city(0)
    city.toboku, city.sanzoku = 12, 34
    city_record = state.read(0x02018588, 0x5C)
    if city.gba_runtime_raw_record != city_record:
        problems.append("the raw record of city 0 is not the memory from 0x02018588")
    if city_record[0x1F] != 12 or city_record[0x20] != 34 or sum(city_record) != 46:
        problems.append(f"city toboku/sanzoku write mismatch: +1F={city_record[0x1F]}, +20={city_record[0x20]}")

    record = bytearray(0x38)
    for offset, value in ((0x00, 123), (0x02, 5), (0x08, 2), (0x09, 3), (0x0A, 36), (0x0F, 77), (0x32, 11), (0x34, 22), (0x36, 33)):
        record[offset] = value
    state.write(0x020194FC, record)
    force = state.get_force(0)
    for name, value in {
        "head_officer_id": 123,
        "head_city_id": 5,
        "com_alliance_target_force_slot": 2,
        "com_attack_target_force_slot": 3,
    }.items():
        if getattr(force, name) != value:
            problems.append(f"ruler record {name}: {getattr(force, name)}, expected {value}")
    if force.relation(1) != 77:
        problems.append(f"ruler record +0x0F is the relation to ruler 1: {force.relation(1)}")

    state.write(0x02018588 + 0x18, bytes((0,)))
    state.write(0x02018588 + 0x1D, bytes((2,)))
    state.write(0x02018588 + 0x57, bytes((0x08,)))
    state.write(0x0201351D, bytes((1,)))
    state.write(0x02013536 + 1, bytes((0x85,)))
    saved = bytes(range(0x64))
    state.write(0x0201A9A4, saved)
    state.write(0x020159C8 + 0x06, bytes((44,)))
    profile = bytearray(0x24)
    profile[0x1A:0x1E] = bytes((55, 0x6A)) + (3 << 3 | 5 << 6).to_bytes(2, "little")
    state.write(0x02019A74, profile)
    state.get_officer(1).gba_profile_index = structures.FIRST_CUSTOM_PROFILE
    state.write(0x0201BB07, bytes(range(16)))
    state.write(0x0201BB17, bytes(range(8)))
    roving = importlib.import_module("rotk_game.game.roving")
    state.gba_strategic_com_current_force_byte_0201069c = 0
    for what, found, expected in (
        ("a rule reads the class of a city at +0x1D", commands._gba_city_byte(state, city.id, 0x1D), 2),
        ("0x080ABC90 finds the governor in bit 0x0800 of +0x56", commands._gba_city_delegated_080abc90(state, city.id), 1),
        ("0x080414EC reads the work of a battle that goes on at 0x0201A9A4", bytes(commands._gba_saved_city_work(state, 0)), saved),
        ("0x08060EFC reads a ruler at +0x0A", commands.gba_force_runtime_marker_08060efc(state, 0), 36),
        ("a ruler without a city has his training at +0x32", roving._stock(state, 0x32), 11),
        ("a ruler without a city has his order at +0x34", roving._stock(state, 0x34), 22),
        ("0x0808D6B8 reads the source city of a promise at +0x36", commands._gba_force_byte(state, 0, 0x36), 33),
        ("0x08061DA0 reads the months of an alliance at 0x02013536", commands.gba_force_alliance_term_08061da0(state, 0, 1), 5),
        ("0x08061E00 reads the bit of a formal alliance at 0x02013536", commands.gba_force_alliance_formal_08061e00(state, 0, 1), 0x80),
        ("0x08007E4C reads a person at runtime-B +0x06", commands._gba_merit_08007e4c(state, 1), 44),
        ("0x0800827C reads the family at +0x1A of a profile", commands._gba_family_0800827c(state, 1), 55),
        ("0x080082F4 reads bits 0x0F00 of +0x1A of a profile", commands.gba_profile_table_value_080082f4(state, 1), 0x0A),
        ("0x0800837C reads bits 0xF000 of +0x1A of a profile", commands.gba_profile_table_value_0800837c(state, 1), 0x06),
        ("0x0800842C reads bits 0x0038 of +0x1C of a profile", commands.gba_profile_table_value_0800842c(state, 1), 3),
        ("0x080084B0 reads bits 0x01C0 of +0x1C of a profile", commands.gba_profile_table_value_080084b0(state, 1), 5),
    ):
        if found != expected:
            problems.append(f"{what}: {found}, expected {expected}")
    return problems



_LAST_CITY_WAR_CHILD = r'''
import json
import gba_battle_ai_regression as b

war = (0, 9, 8, 0xBA3008)
state = b._scene_loop_state(war)


def look():
    table_a = bytes(state.gba_officer_runtime_a_table_raw)
    return {
        "battle": state.battle is not None,
        "flag_word": int.from_bytes(bytes(state.gba_global_02013500_raw)[:4], "little"),
        "owner": bytes(state.get_city(8).gba_runtime_raw_record)[0x18],
        "army_cities": [table_a[(officer - 1) * 0x14 + 9] for officer in (20, 22, 24, 84, 85)],
        "loser": [
            int.from_bytes(bytes(state.get_force(10).gba_runtime_raw_record)[:2], "little"),
            bytes(state.get_force(10).gba_runtime_raw_record)[2], table_a[(37 - 1) * 0x14 + 9],
        ],
    }


launched = look()
b._scene.battle_0807f1a4(state, 0x5000)
work = bytes(state.gba_current_battle_work_raw)
print(json.dumps({
    "launched": launched, "fought": look(), "day": int.from_bytes(work[:2], "little"), "winner_side": work[5], "result": work[6],
    "records": f"{b.crc32(b._records(state)):08X}",
}))
'''


def _last_city_war_problems() -> list[str]:
    """A war of the first scenario for the only city of ruler 37, launched, fought and settled as the game does it.

    ``0x08093388`` launches it and leaves bit 0x20000 of ``0x02013500`` (``0x080932CC``) for ``0x08019EDC``; nothing is
    fought or built before ``0x0807F1A4``, which plays the battle and settles it in ``0x0808DB50``.  The numbers after the
    battle are those of the ROM's own ``0x0807F1A4`` on the same memory.
    """
    problems: list[str] = []
    proc = _local_files.run_child([sys.executable, "-S", "-c", _LAST_CITY_WAR_CHILD], 120, cwd=str(ROOT))
    if proc.returncode != 0:
        return [f"war for a ruler's last city failed: {proc.stderr.strip()[-600:]}"]
    war = json.loads(proc.stdout.splitlines()[-1])
    launched, fought = war["launched"], war["fought"]
    if launched["battle"] or not launched["flag_word"] & 0x00020000:
        problems.append(f"GBA war launch should only leave flag 0x20000 of 0x02013500: {launched}")
    if launched["owner"] != 10 or launched["army_cities"] != [9] * 5 or launched["loser"] != [37, 8, 8]:
        problems.append(f"GBA war launch settled the war before its battle: {launched}")
    if fought["battle"]:
        problems.append("0x0807F1A4 left a BattleState behind")
    if (war["day"], war["winner_side"], war["result"]) != (4, 1, 0):
        problems.append(f"0x0200F450 after the battle differs from the ROM: {war}")
    if fought["owner"] != 6 or fought["army_cities"] != [8] * 5:
        problems.append(f"the attackers should hold the city they took: {fought}")
    # The force without a city stays in the game under its ruler (record +0 = 37, +2 = 0xFF); no cleanup removes it.
    if fought["loser"] != [37, 0xFF, 6]:
        problems.append(f"the ruler of the lost city should wander off to city 6: {fought}")
    if war["records"] != "298AB5F6":
        problems.append(f"officer, city and force records after the battle differ from the ROM: {war['records']}")
    return problems


def last_city_war_smoke() -> list[str]:
    try:
        return _last_city_war_problems()
    except Exception as exc:
        return [f"war for a ruler's last city failed: {type(exc).__name__}: {exc}"]


_PLAYED_GAME_CHILD = r'''
import json
import sys
import strategy_comparison as tool

scenario, force, months = (int(word) for word in sys.argv[1:])
state = tool._prepare_state(scenario, 0x1A2B3C4D)
play = tool.run_builtin_com_strategy if force < 0 else tool.run_external_player_strategy
result = play(
    state, max(force, 0), scenario_id=scenario, difficulty="normal", history_mode="shijitsu", seed=0x1A2B3C4D, max_months=months,
)
flags = bytes(state.gba_global_02013500_raw)
print(json.dumps({
    "scenario": state.scenario_id,
    "cities": len(state.cities),
    "forces": sum(bool(row.is_alive) for row in state.forces),
    "roads": sum(len(city.connected_cities) for city in state.cities),
    "date": [int.from_bytes(bytes(state.gba_scenario_header_raw)[:2], "little"), bytes(state.gba_scenario_header_raw)[2]],
    "humans": [slot for slot in range(0x19) if flags[0x1D + slot]],
    "battle": state.battle is not None,
    "months": result.months_run,
    "actions": result.action_count,
    "wars": [[war.month_index, war.force_id, war.source_city_id, war.target_city_id] for war in result.wars],
    "battles": [
        [b.month_index, b.kind, b.city_id, list(b.attackers), list(b.defenders), b.decided, b.owner_before, b.owner_after]
        for b in result.battles
    ],
    "owners": [bytes(city.gba_runtime_raw_record)[0x18] for city in state.cities],
}))
'''


def _played_game(scenario: int, force: int, months: int) -> dict[str, Any]:
    """A new game of run_game.py from the start menus on: the player's keys come from auto_player_strategy, force -1 has none."""
    proc = _local_files.run_child([sys.executable, "-S", "-c", _PLAYED_GAME_CHILD, str(scenario), str(force), str(months)], 300, cwd=str(CHECKS))
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-600:])
    return json.loads(proc.stdout.splitlines()[-1])


def _played_war_problems(game: dict[str, Any]) -> list[str]:
    """Every battle belongs to a war, and the city goes to one of its attackers or stays."""
    problems: list[str] = []
    if game["battle"]:
        problems.append("a BattleState is left after the month")
    for month, kind, city, attackers, _defenders, decided, before, after in game["battles"]:
        if kind != "raid" and not any(war[0] <= month and war[3] == city for war in game["wars"]):
            problems.append(f"a battle for city {city} in month {month} without a war")
        if after not in (before, *attackers) or (not decided and after != before):
            problems.append(f"the battle for city {city} in month {month} left the owner {after}")
    return problems


def game_loop_autorun_smoke() -> list[str]:
    """Four months without a player: the ruler menu 0x08088698 accepts nobody and the computer plays every ruler."""
    problems: list[str] = []
    try:
        game = _played_game(0, -1, 4)
        problems.extend(_played_war_problems(game))
        if game["humans"]:
            problems.append(f"a game without a player has the human rulers {game['humans']}")
        if game["months"] != 4 or not game["wars"]:
            problems.append(f"the computer's rulers did not play four months with a war: {game['months']} {game['wars']}")
        if game["date"] != [190, 4]:
            problems.append(f"0x08062EA0 makes 189/12 the first month of scenario 0, after four months it is {game['date']}")
        if any(row[1] == "map" for row in game["battles"]):
            problems.append("a war nobody watches is computed by 0x080726BC, not fought on the map")
    except Exception as exc:
        problems.append(f'GameLoop COM autorun smoke failed: {exc}')
    return problems


def game_loop_player_selection_smoke() -> list[str]:
    """The ruler chosen in the menu 0x08088698 is the only one with a human byte at 0x0201351D."""
    problems: list[str] = []
    try:
        for force in (0, 3):
            game = _played_game(1, force, 1)
            if game["humans"] != [force]:
                problems.append(f"force {force} was chosen, the human rulers are {game['humans']}")
    except Exception as exc:
        problems.append(f'GameLoop player selection smoke failed: {exc}')
    return problems


def scenario_data_surface_smoke() -> list[str]:
    """The six scenarios as a new game builds them, with the Japanese names of the ROM."""
    problems: list[str] = []
    localization = _game_module("localization")
    language = localization.get_language()
    localization.set_language("ja")
    try:
        scenario_data = _game_module("scenario_data")
        profile = _game_module("profile_runtime")

        scenarios = scenario_data.SCENARIOS
        months = tuple(int(scenarios[sid]["month"]) for sid in sorted(scenarios))
        if months != (12, 11, 10, 9, 4, 2):
            problems.append(f'scenario_data surface month tuple mismatch: {months}')
        if profile.decode_gba_cp932_text(bytes.fromhex("8b96ebbc")) != "許褚":
            problems.append('GBA profile gaiji decoder did not decode 許褚')
        if profile.decode_gba_cp932_text(bytes.fromhex("ebcc")) != "鄴":
            problems.append('GBA profile gaiji decoder did not decode static city 鄴')

        state = scenario_data.build_scenario(0)
        if (state.current_year, state.current_month) != (189, 12):
            problems.append(f'scenario_data build_scenario(0) date mismatch: {state.current_year}/{state.current_month}')
        if bytes(state.gba_scenario_header_raw)[:4] != bytes.fromhex('bd000c03'):
            problems.append('scenario_data build_scenario(0) did not preserve raw GBA scenario header')
        for kind, find, expected in (
            ("city", state.get_city, {6: "鄴", 16: "下邳", 19: "譙"}),
            ("officer", state.get_officer, {60: "孔融", 87: "曹操"}),
            ("ruler", state.get_force, {1: "袁術", 2: "袁紹"}),
        ):
            for number, name in expected.items():
                if find(number).name != name:
                    problems.append(f'scenario_data {kind} {number} name mismatch: {find(number).name}')
        technical_names = [officer.name for officer in state.officers if officer.name.startswith("GBA_")]
        if technical_names:
            problems.append(f'scenario_data should hydrate profile names for playable officers, got technical labels: {technical_names[:5]}')
    except Exception as exc:
        problems.append(f'scenario_data surface smoke failed: {type(exc).__name__}: {exc}')
    finally:
        localization.set_language(language)
    return problems


def _standard_midi_info(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if len(raw) < 14 or not raw.startswith(b"MThd"):
        raise ValueError("missing MThd header")
    header_size = int.from_bytes(raw[4:8], "big")
    if header_size != 6:
        raise ValueError(f"unexpected MThd size {header_size}")
    header_end = 8 + header_size
    if len(raw) < header_end:
        raise ValueError("truncated MThd payload")
    midi_format = int.from_bytes(raw[8:10], "big")
    declared_tracks = int.from_bytes(raw[10:12], "big")
    division = int.from_bytes(raw[12:14], "big")
    offset = header_end
    chunk_kinds: list[bytes] = []
    while offset < len(raw):
        if offset + 8 > len(raw):
            raise ValueError("truncated chunk header")
        kind = raw[offset:offset + 4]
        size = int.from_bytes(raw[offset + 4:offset + 8], "big")
        data_start = offset + 8
        data_end = data_start + size
        if data_end > len(raw):
            raise ValueError(f"truncated {kind.decode('ascii', 'replace')} chunk")
        chunk_kinds.append(kind)
        offset = data_end
    actual_tracks = sum(1 for kind in chunk_kinds if kind == b"MTrk")
    if actual_tracks != declared_tracks:
        raise ValueError(f"declared {declared_tracks} tracks but found {actual_tracks} MTrk chunks")
    return {
        "format": midi_format,
        "track_count": declared_tracks,
        "division": division,
        "chunk_count": len(chunk_kinds),
    }


EXPECTED_ASSET_FAMILIES = {
    "data": (1392, "196e6a40565181df0d9a2160528c49d1d8c9aad82dc53061e432c7e5e226de40"),
    "text": (3079, "debab0c8af02c1e1d2e59f19bb136183abc6474f940ee5401c697556fe78d46f"),
    "font": (13996, "760fb9940bf44367ae63ca519d2d815afed0b0e5adb9f72c81995f9387469888"),
    "audio": (1022, "ca41dd82154312fd0259859f9e70f5bd4a3bbe36d1db82c7603f5df91bfd9f97"),
    "faces": (7701, "1a1888a442490ed9671ec1cc768e19090c5652ceb141baa9e5de29c1937129ff"),
    "city_info": (362, "e11053b7879975df1724d4cbb6f2bc661bf218e911f65ce59be8dcb6a0ee9aa3"),
    "embedded_4bpp": (301, "e10c05560d160c66735f66da505912349807891835fa40c4b20eef03ef1b6275"),
    "native_display": (2907, "73b4f7ed78377d0e7e2b01351bf4fe7e5b7dced9168cfe4def48871499f548e9"),
    "tilemap_copies": (161, "198c84702328d38ef0627dd4593e971ae272c62e1f479d8fd58f52544f33ea01"),
    "direct_loads": (1038, "696c1a486c21d7130dc6251491cb0721d726e09e642dd27963758b1e9087761c"),
    "pointer_table_4bpp": (1077, "76bdfd999e920b25b5988d992623dc90c82030dd9be29d0f8cfe2d8ef3e9c340"),
    "battle_table_4bpp": (152, "b36b07162ad3ac7559b52f0d56bffdc8db41f61f7b84e7190e8c5486f360d4be"),
    "palettes": (206, "e2bfa840d20b401cf6344589b1e979236f57e78ddc2b5c1e5e1d593af41b068d"),
    "palette_containers": (88, "4007e194121b16247097eb62c97edf7f2f9abe4e09741b4b99356ffb0e2df44c"),
    "palette_tables": (28, "90f17cd0f8861bbb5b26d91d1903692bf75244f64489b4571780d48c90ab8f04"),
    "variable_palette_tables": (390, "1b4e93c995a1794d37f8b57be127e71c81fef3723c2694f7d8923dc6d14abffd"),
    "battle_numbers": (155, "64176f09d6e7a7dc4e598f2e3736a8006126d12f5792a43773f4c1878e856a06"),
    "battle_resources": (538, "ed927e7a3274f3afbd9e0ecc5032e1ad7c5399fd06f7101792cda9740edcdc81"),
    "battle_terrain": (2185, "58c896457f2f350b9e9068f3153f1ca3f8c066bbd2044a3084b06dc7a33e068b"),
    "battle_backgrounds": (4290, "09cfcc7c83a30a982c6a47c1460198a4cda5489e764155f23b63111ba8624e10"),
}


class AssetPart(NamedTuple):
    """Families of the asset pack that one part of the run extracts and checks."""

    families: tuple[str, ...]
    checks: tuple[Callable[[str], list[str]], ...]
    beside: tuple[str, ...] = ()  # extracted too because the readers want it; another part checks it


@contextmanager
def _rom_closed() -> Iterator[None]:
    """Every ROM loader of the readers is closed: what they give comes from the extracted files."""
    def _no_asset_rom(*_args, **_kwargs):
        raise AssertionError("asset-backed helper attempted ROM load despite extracted assets")

    patched_loaders = [
        (module, attr, getattr(module, attr))
        for module, attr in (
            (importlib.import_module("gba_runtime"), "load_gba_rom_bytes"),
            (importlib.import_module("gba_profile_runtime"), "load_gba_rom_bytes"),
            (importlib.import_module("gba_force_runtime"), "load_gba_rom_bytes"),
            (importlib.import_module("gba_runtime_codec"), "load_gba_rom"),
            (importlib.import_module("gba_assignment_reports"), "load_gba_rom_bytes"),
            (importlib.import_module("gba_battle_rom"), "load_gba_rom_bytes"),
            (importlib.import_module("gba_text_message_regression")._rom_integrity, "load_gba_rom_bytes"),
        )
    ]
    for module, attr, _loader in patched_loaders:
        setattr(module, attr, _no_asset_rom)
    try:
        yield
    finally:
        for module, attr, old_value in reversed(patched_loaders):
            setattr(module, attr, old_value)


def _asset_part(name: str) -> list[str]:
    """Extract the families of the part ``name`` from the ROM, then read them with every ROM loader closed."""
    assets = importlib.import_module("gba_assets")
    extractor = importlib.import_module("gba_extract_assets")
    part = ASSET_PARTS[name]
    problems: list[str] = []
    old_env_value = os.environ.get(assets.GBA_ASSET_DIR_ENV)
    with tempfile.TemporaryDirectory(prefix="rotk4_assets_smoke_") as tmp:
        try:
            families = tuple(family for family in extractor.ASSET_FAMILIES if family in part.families + part.beside)
            entries = extractor.extract_gba_assets(tmp, export_common_formats=True, families=families)["entries"]
            if not (Path(tmp) / "manifest.json").is_file():
                problems.append('asset extractor did not write manifest.json')
            for family in families:
                count, digest = EXPECTED_ASSET_FAMILIES[family]
                own, entries = entries[:count], entries[count:]
                if sha256(extractor._stable_json_bytes(own)).hexdigest() != digest:
                    problems.append(f'the {count} files of the asset family {family} are not those of the ROM')
            if entries:
                problems.append(f'{len(entries)} files more than those of the asset families {families}')
            os.environ[assets.GBA_ASSET_DIR_ENV] = tmp
            for check in part.checks:
                problems.extend(check(tmp))
        except _local_files.LocalFileMissing as missing:
            problems.append(_local_files.left_out(f"the asset families {', '.join(part.families)}", missing))
        except Exception as exc:
            problems.append(f'GBA asset extraction smoke failed: {_local_files.fault_of(exc)}')
        finally:
            if old_env_value is None:
                os.environ.pop(assets.GBA_ASSET_DIR_ENV, None)
            else:
                os.environ[assets.GBA_ASSET_DIR_ENV] = old_env_value
    return problems


def _data_checks(tmp: str) -> list[str]:
    """Profile, city, force and search tables, and the tables written as TSV."""
    problems: list[str] = []
    with _rom_closed():
        profile_mod = importlib.import_module("gba_profile_runtime")
        profile_record = profile_mod.extract_gba_rom_profile_record(59)
        profile_table = profile_mod.extract_gba_rom_profile_table()
        city_table = importlib.import_module("gba_runtime").extract_gba_scenario_city_init_table(0)
        force_table = importlib.import_module("gba_force_runtime").extract_gba_scenario_force_init_table(0)
        static_table = importlib.import_module("gba_runtime_codec").extract_static_city_table()
        search_rows = importlib.import_module("gba_assignment_reports").read_gba_search_area_city_choices()
    if len(profile_record) != 0x24 or len(profile_table) < 462 * 0x24:
        problems.append('asset-backed profile helpers returned truncated data')
    if len(city_table) != 43 * 0x5C or len(force_table) != 25 * 0x38:
        problems.append('asset-backed scenario runtime helper table sizes mismatch')
    if len(static_table) != 43 * 0x20:
        problems.append('asset-backed static city helper table size mismatch')
    data_tsv_checks = {
        "data/profile_names.tsv": ("profile_index\tname\treading", 462),
        "data/static_city_table.tsv": ("city_id\tname\tneighbors", 43),
        "data/scenario_headers.tsv": ("scenario_id\tyear", 6),
        "data/battle_fixed_deployment_template.tsv": ("cell_index\tx\ty\tvalue", 220),
        "data/search_area_city_table.tsv": ("area_id\tslot_0_city_id", 8),
        "data/scenarios/scenario_0_cities.tsv": ("city_id\tcity_name", 43),
        "data/scenarios/scenario_0_forces.tsv": ("force_slot\tactive", 25),
        "data/scenarios/scenario_0_officers.tsv": ("officer_id\tprofile_index_decoded", 400),
    }
    for rel_path, (expected_head, expected_rows) in data_tsv_checks.items():
        tsv_path = Path(tmp) / rel_path
        if not tsv_path.is_file():
            problems.append(f'asset extractor did not write decoded data TSV {rel_path}')
            continue
        lines = [line for line in tsv_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not lines or not lines[0].startswith(expected_head) or len(lines) - 1 != expected_rows:
            problems.append(f'asset extractor wrote malformed decoded data TSV {rel_path}')
    if len(search_rows) != 8 or any(len(row) != 7 for row in search_rows):
        problems.append('asset-backed assignment search-area table shape mismatch')
    referenced_rom_pointer_tables = Path(tmp) / "data" / "referenced_pointer_tables.json"
    if not referenced_rom_pointer_tables.is_file():
        problems.append('asset extractor did not write referenced ROM pointer-table index')
    else:
        import json as _json
        referenced_rom_pointer_index = _json.loads(referenced_rom_pointer_tables.read_text(encoding="utf-8"))
        referenced_rom_pointer_count = sum(
            int(item.get("pointer_count", 0))
            for item in referenced_rom_pointer_index
            if isinstance(item, dict)
        )
        referenced_rom_by_addr = {
            str(item.get("source_addr", "")): int(item.get("pointer_count", -1))
            for item in referenced_rom_pointer_index
            if isinstance(item, dict)
        }
        if (
            len(referenced_rom_pointer_index) != 17
            or referenced_rom_pointer_count != 417
            or referenced_rom_by_addr.get("0x084C6440") != 256
            or referenced_rom_by_addr.get("0x081F77D8") != 50
        ):
            problems.append('asset extractor wrote wrong referenced ROM pointer-table index')
    return problems


def _text_checks(tmp: str) -> list[str]:
    """Text windows and the strings and tables that the code refers to."""
    problems: list[str] = []
    with _rom_closed():
        text_mod = importlib.import_module("gba_text_message_regression")
        text_raw = text_mod.read_gba_text_window_bytes("confirm_yes_no_prompt")
        text_decoded = text_mod.decode_gba_text_window("confirm_yes_no_prompt")
        text_entries, _left = text_mod.build_gba_text_message_regression_entries()
    if len(text_raw) != 0x12 or str(text_decoded.get("text", "")) != "よろしいですか？" or len(text_entries) != 60:
        problems.append('asset-backed text/message window helpers failed')
    text_window_txt = Path(tmp) / "text" / "windows" / "confirm_yes_no_prompt.txt"
    if not text_window_txt.is_file() or text_window_txt.read_text(encoding="utf-8") != "よろしいですか？":
        problems.append('asset extractor did not write decoded text-window TXT assets')
    text_window_tsv = Path(tmp) / "text" / "windows" / "advice_message_id_table.tsv"
    if not text_window_tsv.is_file() or "0\t10009\t0x2719" not in text_window_tsv.read_text(encoding="utf-8"):
        problems.append('asset extractor did not write decoded text-window TSV assets')
    text_code_tsv = Path(tmp) / "text" / "windows" / "format_print_integer_code.tsv"
    if (
        not text_code_tsv.is_file()
        or "index\taddr\toffset\thalfword_dec\thalfword_hex" not in text_code_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(text_code_tsv.read_text(encoding="utf-8").splitlines()) != 65
    ):
        problems.append('asset extractor did not write readable text-window code TSV assets')
    text_raw_tsv = Path(tmp) / "text" / "windows" / "format_pair_pointer_window.tsv"
    if (
        not text_raw_tsv.is_file()
        or "offset\taddr\tbyte_dec\tbyte_hex" not in text_raw_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(text_raw_tsv.read_text(encoding="utf-8").splitlines()) != 33
    ):
        problems.append('asset extractor did not write readable text-window raw byte TSV assets')
    text_window_index = Path(tmp) / "text" / "text_windows.json"
    if (
        not text_window_index.is_file()
        or b"confirm_yes_no_prompt.txt" not in text_window_index.read_bytes()
        or b"advice_message_id_table.tsv" not in text_window_index.read_bytes()
        or b"format_print_integer_code.tsv" not in text_window_index.read_bytes()
        or b"format_pair_pointer_window.tsv" not in text_window_index.read_bytes()
    ):
        problems.append('asset extractor did not index decoded text-window common-format assets')
    referenced_text_index = Path(tmp) / "text" / "referenced_strings.json"
    if not referenced_text_index.is_file():
        problems.append('asset extractor did not write referenced text index')
    else:
        import json as _json
        referenced_strings = _json.loads(referenced_text_index.read_text(encoding="utf-8"))
        if len(referenced_strings) != 1415:
            problems.append(f'asset extractor wrote wrong referenced text count: {len(referenced_strings)}')
        text_by_addr = {
            str(item.get("addr", "")): str(item.get("text", ""))
            for item in referenced_strings
            if isinstance(item, dict)
        }
        if (
            text_by_addr.get("0x080D6180") != "金"
            or text_by_addr.get("0x080D6184") != "弩"
            or text_by_addr.get("0x080DCE6C") != "%2d"
            or text_by_addr.get("0x080DF474") != "%d"
            or text_by_addr.get("0x080E01E8") != "○"
            or text_by_addr.get("0x080E01EC") != "×"
            or text_by_addr.get("0x080E17F4") != "晴"
            or text_by_addr.get("0x080E7CA4") != "０"
            or text_by_addr.get("0x080FAF1C") != "---"
            or text_by_addr.get("0x080FF40C") != "未"
            or text_by_addr.get("0x080D6138") != "兵糧"
            or text_by_addr.get("0x080D6148") != "強弩"
            or text_by_addr.get("0x080D62D0") != "虚報"
            or text_by_addr.get("0x080D73CC") != "物資輸送"
            or text_by_addr.get("0x081E1A78") != "させますか？"
        ):
            problems.append('asset extractor did not decode referenced CP932 text strings')
    referenced_text_tsv = Path(tmp) / "text" / "referenced_strings.tsv"
    if not referenced_text_tsv.is_file() or b"0x081F6C38" not in referenced_text_tsv.read_bytes():
        problems.append('asset extractor did not write referenced text TSV index')
    referenced_text_tables = Path(tmp) / "text" / "referenced_string_tables.json"
    if not referenced_text_tables.is_file():
        problems.append('asset extractor did not write referenced text pointer-table index')
    else:
        import json as _json
        referenced_table_index = _json.loads(referenced_text_tables.read_text(encoding="utf-8"))
        referenced_pointer_count = sum(
            int(item.get("pointer_count", 0))
            for item in referenced_table_index
            if isinstance(item, dict)
        )
        if len(referenced_table_index) != 92 or referenced_pointer_count != 674:
            problems.append('asset extractor wrote wrong referenced text pointer-table index')
    return problems


def _font_checks(tmp: str) -> list[str]:
    """The font windows and the glyphs of the main text."""
    problems: list[str] = []
    with _rom_closed():
        assets = importlib.import_module("gba_assets")
        font_raw = assets.read_font_window("numeric_glyph_materializer_code")
        main_glyph_table = assets.read_main_text_glyph_table()
        main_glyph_code_table = assets.read_main_text_glyph_code_table()
        main_glyph_index = assets.read_main_text_glyph_index()
    font_code_tsv = Path(tmp) / "font" / "windows" / "numeric_glyph_materializer_code.tsv"
    if (
        not font_code_tsv.is_file()
        or "index\taddr\toffset\thalfword_dec\thalfword_hex" not in font_code_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(font_code_tsv.read_text(encoding="utf-8").splitlines()) != 119
    ):
        problems.append('asset extractor did not write readable font-window code TSV assets')
    if font_raw is None or len(font_raw) != 0xEC:
        problems.append('asset-backed font-glyph asset helper failed')
    font_index_file = Path(tmp) / "font" / "font_windows.json"
    if not font_index_file.is_file() or b"numeric_glyph_materializer_code" not in font_index_file.read_bytes():
        problems.append('asset extractor did not write font-glyph asset index')
    if (
        main_glyph_table is None
        or len(main_glyph_table) != 0xF9A0
        or main_glyph_code_table is None
        or len(main_glyph_code_table) != 1997 * 2
        or not isinstance(main_glyph_index, dict)
        or int(main_glyph_index.get("glyph_count", -1)) != 1997
        or str(main_glyph_index.get("glyph_table_addr", "")) != "0x081E5EAC"
        or str(main_glyph_index.get("code_table_addr", "")) != "0x081F584C"
    ):
        problems.append('asset-backed main text glyph table helper failed')
    main_glyph_resource_index = Path(tmp) / "font" / "main_text_glyphs" / "resources.json"
    if not main_glyph_resource_index.is_file():
        problems.append('asset extractor did not write main text glyph index')
    else:
        import json as _json
        glyph_index = _json.loads(main_glyph_resource_index.read_text(encoding="utf-8"))
        glyphs = list(glyph_index.get("glyphs", []) or [])
        by_id = {
            int(item.get("glyph_id", -1)): item
            for item in glyphs
            if isinstance(item, dict)
        }
        if (
            len(glyphs) != 1997
            or str((by_id.get(0) or {}).get("glyph_code", "")) != "0x8140"
            or str((by_id.get(1000) or {}).get("glyph_code", "")) != "0x9041"
            or str((by_id.get(1996) or {}).get("decode_status", "")) != "cp932_gaiji"
            or str((by_id.get(1996) or {}).get("decoded_text", "")) != "滁"
        ):
            problems.append('asset extractor wrote wrong main text glyph index')
        glyph_1000_x4 = dict((by_id.get(1000) or {}).get("readable_x4_paths", {}) or {})
        glyph_0000_x4 = dict((by_id.get(0) or {}).get("readable_x4_paths", {}) or {})
        if int(glyph_1000_x4.get("scale", -1)) != 4 or not str(glyph_1000_x4.get("png_path", "")).endswith("_x4.png") or glyph_0000_x4:
            problems.append('asset extractor wrote wrong main text glyph readable x4 paths')
    main_glyph_file = Path(tmp) / "font" / "main_text_glyphs" / "glyphs" / "glyph_1000_code_9041.png"
    main_glyph_bytes = main_glyph_file.read_bytes() if main_glyph_file.is_file() else b""
    if (
        not main_glyph_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(main_glyph_bytes[16:20], "big") != 8
        or int.from_bytes(main_glyph_bytes[20:24], "big") != 8
    ):
        problems.append('asset extractor did not write main text glyph PNG assets')
    main_glyph_x4_file = Path(tmp) / "font" / "main_text_glyphs" / "glyphs" / "glyph_1000_code_9041_x4.png"
    main_glyph_x4_bytes = main_glyph_x4_file.read_bytes() if main_glyph_x4_file.is_file() else b""
    if (
        not main_glyph_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(main_glyph_x4_bytes[16:20], "big") != 32
        or int.from_bytes(main_glyph_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 main text glyph PNG assets')
    main_glyph_contact = Path(tmp) / "font" / "main_text_glyphs" / "contact_sheet_x4.png"
    main_glyph_contact_bytes = main_glyph_contact.read_bytes() if main_glyph_contact.is_file() else b""
    if (
        not main_glyph_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(main_glyph_contact_bytes[16:20], "big") != 1024
        or int.from_bytes(main_glyph_contact_bytes[20:24], "big") != 2016
    ):
        problems.append('asset extractor did not write readable main text glyph contact PNG assets')
    return problems


def _battle_number_checks(tmp: str) -> list[str]:
    """The digits of the battlefield."""
    problems: list[str] = []
    numeric_glyph_file = Path(tmp) / "font" / "battle_numeric_glyphs" / "glyph_00_src_0827F7E8_palette_window_00.png"
    numeric_glyph_bytes = numeric_glyph_file.read_bytes() if numeric_glyph_file.is_file() else b""
    if (
        not numeric_glyph_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(numeric_glyph_bytes[16:20], "big") != 8
        or int.from_bytes(numeric_glyph_bytes[20:24], "big") != 8
    ):
        problems.append('asset extractor did not write battle numeric glyph PNG assets')
    numeric_glyph_x4_file = Path(tmp) / "font" / "battle_numeric_glyphs" / "glyph_00_src_0827F7E8_palette_window_00_x4.png"
    numeric_glyph_x4_bytes = numeric_glyph_x4_file.read_bytes() if numeric_glyph_x4_file.is_file() else b""
    if (
        not numeric_glyph_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(numeric_glyph_x4_bytes[16:20], "big") != 32
        or int.from_bytes(numeric_glyph_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 battle numeric glyph PNG assets')
    numeric_glyph_contact = Path(tmp) / "font" / "battle_numeric_glyphs" / "contact_palette_window_00.png"
    numeric_glyph_contact_bytes = numeric_glyph_contact.read_bytes() if numeric_glyph_contact.is_file() else b""
    if (
        not numeric_glyph_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(numeric_glyph_contact_bytes[16:20], "big") != 88
        or int.from_bytes(numeric_glyph_contact_bytes[20:24], "big") != 8
    ):
        problems.append('asset extractor did not write battle numeric glyph contact PNG assets')
    numeric_glyph_contact_x4 = Path(tmp) / "font" / "battle_numeric_glyphs" / "contact_palette_window_00_x4.png"
    numeric_glyph_contact_x4_bytes = numeric_glyph_contact_x4.read_bytes() if numeric_glyph_contact_x4.is_file() else b""
    if (
        not numeric_glyph_contact_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(numeric_glyph_contact_x4_bytes[16:20], "big") != 352
        or int.from_bytes(numeric_glyph_contact_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable scaled battle numeric glyph contact PNG assets')
    return problems


def _audio_checks(tmp: str) -> list[str]:
    """Songs, tracks, tone banks and samples."""
    problems: list[str] = []
    with _rom_closed():
        assets = importlib.import_module("gba_assets")
        audio_table = assets.read_audio_song_table()
        audio_header = assets.read_audio_song_header(0)
        audio_track = assets.read_audio_song_track(0, 0)
        audio_tone = assets.read_audio_tone_bank(0)
    if audio_table is None or len(audio_table) != 63 * 8:
        problems.append('asset-backed audio song table helper failed')
    if audio_header is None or not audio_header.startswith(b"\x01\x00\x40\x00"):
        problems.append('asset-backed audio song header helper failed')
    if audio_track is None or len(audio_track) <= 0 or audio_track[-1] != 0xB1:
        problems.append('asset-backed audio song track helper failed')
    if audio_tone is None or len(audio_tone) != 0x1C8:
        problems.append('asset-backed audio tone bank helper failed')
    audio_index_file = Path(tmp) / "audio" / "song_table.json"
    if not audio_index_file.is_file() or b"song_id" not in audio_index_file.read_bytes():
        problems.append('asset extractor did not write audio song index')
    audio_song_tsv = Path(tmp) / "audio" / "song_table.tsv"
    if (
        not audio_song_tsv.is_file()
        or "song_id\theader_addr" not in audio_song_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(audio_song_tsv.read_text(encoding="utf-8").splitlines()) != 64
    ):
        problems.append('asset extractor did not write readable audio song TSV index')
    midi_dir = Path(tmp) / "audio" / "midi"
    midi_files = sorted(midi_dir.glob("song_*.mid")) if midi_dir.is_dir() else []
    if len(midi_files) != 63:
        problems.append(f'asset extractor wrote wrong MIDI count: {len(midi_files)}')
    bad_midi: list[str] = []
    bad_midi_summary: list[str] = []
    for song_id in range(63):
        midi_path = midi_dir / f"song_{song_id:02d}.mid"
        summary_path = midi_dir / f"song_{song_id:02d}.json"
        if not midi_path.is_file():
            bad_midi.append(f"song_{song_id:02d}: missing MIDI")
            continue
        try:
            midi_info = _standard_midi_info(midi_path)
        except Exception as exc:
            bad_midi.append(f"song_{song_id:02d}: {exc}")
            continue
        if int(midi_info["format"]) != 1 or int(midi_info["division"]) != 96:
            bad_midi.append(f"song_{song_id:02d}: format={midi_info['format']} division={midi_info['division']}")
        if not summary_path.is_file():
            bad_midi_summary.append(f"song_{song_id:02d}: missing summary")
            continue
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception as exc:
            bad_midi_summary.append(f"song_{song_id:02d}: unreadable summary: {exc}")
            continue
        expected_tracks = int(summary.get("track_count", -1)) + 1
        if int(midi_info["track_count"]) != expected_tracks:
            bad_midi_summary.append(f"song_{song_id:02d}: MIDI tracks={midi_info['track_count']} summary tracks={summary.get('track_count')}")
        if int(summary.get("ticks_per_quarter", -1)) != 96 or int(summary.get("midi_format", -1)) != 1:
            bad_midi_summary.append(f"song_{song_id:02d}: summary format/division mismatch")
    if bad_midi:
        problems.append(f'asset extractor wrote invalid Standard MIDI files: {bad_midi[:3]}')
    if bad_midi_summary:
        problems.append(f'asset extractor wrote invalid MIDI summaries: {bad_midi_summary[:3]}')
    sample_wavs = sorted((Path(tmp) / "audio" / "samples").glob("sample_*.wav"))
    if len(sample_wavs) != 72:
        problems.append(f'asset extractor wrote wrong WAV sample count: {len(sample_wavs)}')
    sample_index_file = Path(tmp) / "audio" / "samples.json"
    if not sample_index_file.is_file() or b"08107F50" not in sample_index_file.read_bytes():
        problems.append('asset extractor did not write audio sample index')
    audio_sample_tsv = Path(tmp) / "audio" / "samples.tsv"
    if (
        not audio_sample_tsv.is_file()
        or "sample_id\tsample_addr" not in audio_sample_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(audio_sample_tsv.read_text(encoding="utf-8").splitlines()) != 73
    ):
        problems.append('asset extractor did not write readable audio sample TSV index')
    audio_tone_tsv = Path(tmp) / "audio" / "tone_banks.tsv"
    if (
        not audio_tone_tsv.is_file()
        or "tone_bank_id\ttone_bank_addr" not in audio_tone_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(audio_tone_tsv.read_text(encoding="utf-8").splitlines()) != 3
    ):
        problems.append('asset extractor did not write readable audio tone-bank TSV index')
    audio_voice_tsv = Path(tmp) / "audio" / "tone_bank_voices.tsv"
    if (
        not audio_voice_tsv.is_file()
        or "tone_bank_id\tvoice_id" not in audio_voice_tsv.read_text(encoding="utf-8").splitlines()[0]
        or len(audio_voice_tsv.read_text(encoding="utf-8").splitlines()) != 108
    ):
        problems.append('asset extractor did not write readable audio tone-bank voice TSV index')
    first_sample_wav = Path(tmp) / "audio" / "samples" / "sample_00_08107F50.wav"
    first_sample_bytes = first_sample_wav.read_bytes() if first_sample_wav.is_file() else b""
    if (
        len(first_sample_bytes) < 44
        or not first_sample_bytes.startswith(b"RIFF")
        or first_sample_bytes[8:12] != b"WAVE"
        or int.from_bytes(first_sample_bytes[22:24], "little") != 1
        or int.from_bytes(first_sample_bytes[24:28], "little") != 44100
        or int.from_bytes(first_sample_bytes[34:36], "little") != 8
        or first_sample_bytes[36:40] != b"data"
        or int.from_bytes(first_sample_bytes[40:44], "little") != 674
    ):
        problems.append('asset extractor did not write valid DirectSound WAV sample assets')
    return problems


def _face_checks(tmp: str) -> list[str]:
    """The faces of the officers."""
    problems: list[str] = []
    with _rom_closed():
        assets = importlib.import_module("gba_assets")
        face_codes = assets.read_face_code_table()
        face_pointers = assets.read_face_resource_pointers()
        face_resource = assets.read_face_portrait_resource(243)
    if face_codes is None or len(face_codes) != 0x250 * 2:
        problems.append('asset-backed face code table helper failed')
    if face_pointers is None or len(face_pointers) != 0x250 * 4:
        problems.append('asset-backed face pointer table helper failed')
    if face_resource is None or len(face_resource) != 0x3E0:
        problems.append('asset-backed face portrait resource helper failed')
    face_image_file = Path(tmp) / "graphics" / "face_portraits" / "images" / "face_243.pgm"
    if not face_image_file.is_file() or not face_image_file.read_bytes().startswith(b"P2\n40 48\n15\n"):
        problems.append('asset extractor did not write face portrait image assets')
    face_image_x4_file = Path(tmp) / "graphics" / "face_portraits" / "images" / "face_243_x4.png"
    face_image_x4_bytes = face_image_x4_file.read_bytes() if face_image_x4_file.is_file() else b""
    if (
        not face_image_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(face_image_x4_bytes[16:20], "big") != 160
        or int.from_bytes(face_image_x4_bytes[20:24], "big") != 192
    ):
        problems.append('asset extractor did not write readable x4 face portrait PNG assets')
    face_index_file = Path(tmp) / "graphics" / "face_portraits" / "resources.json"
    if not face_index_file.is_file() or b"face_resource_load_function" not in face_index_file.read_bytes():
        problems.append('asset extractor did not write face portrait asset index')
    face_index_bytes = face_index_file.read_bytes() if face_index_file.is_file() else b""
    if b"contact_sheet_x2.png" not in face_index_bytes or b"face_columns" not in face_index_bytes or b"face_243_x4.png" not in face_index_bytes:
        problems.append('asset extractor did not index face portrait contact sheet assets')
    face_contact_file = Path(tmp) / "graphics" / "face_portraits" / "contact_sheet_x2.png"
    face_contact_bytes = face_contact_file.read_bytes() if face_contact_file.is_file() else b""
    if (
        not face_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(face_contact_bytes[16:20], "big") != 2560
        or int.from_bytes(face_contact_bytes[20:24], "big") != 1824
    ):
        problems.append('asset extractor did not write readable face portrait contact sheet PNG assets')
    return problems


def _city_info_checks(tmp: str) -> list[str]:
    """The pictures of the city pages."""
    problems: list[str] = []
    city_info_file = Path(tmp) / "graphics" / "city_info" / "tile_sheets" / "resource_00_page_00.pgm"
    if not city_info_file.is_file() or not city_info_file.read_bytes().startswith(b"P2\n256 32\n15\n"):
        problems.append('asset extractor did not write city-info native-layout image assets')
    city_info_page_x4 = Path(tmp) / "graphics" / "city_info" / "tile_sheets" / "resource_00_page_00_palette_00_x4.png"
    city_info_page_x4_bytes = city_info_page_x4.read_bytes() if city_info_page_x4.is_file() else b""
    if (
        not city_info_page_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(city_info_page_x4_bytes[16:20], "big") != 1024
        or int.from_bytes(city_info_page_x4_bytes[20:24], "big") != 128
    ):
        problems.append('asset extractor did not write readable x4 city-info game-page PNG assets')
    city_info_small_x4 = Path(tmp) / "graphics" / "city_info" / "tile_sheets" / "resource_09_palette_00_x4.png"
    city_info_small_x4_bytes = city_info_small_x4.read_bytes() if city_info_small_x4.is_file() else b""
    if (
        not city_info_small_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(city_info_small_x4_bytes[16:20], "big") != 512
        or int.from_bytes(city_info_small_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 city-info small-strip PNG assets')
    city_info_index = Path(tmp) / "graphics" / "city_info" / "resources.json"
    city_info_index_bytes = city_info_index.read_bytes() if city_info_index.is_file() else b""
    if b"contact_sheet_x2.png" not in city_info_index_bytes or b"display_page_slots" not in city_info_index_bytes or b"resource_09_palette_00_x4.png" not in city_info_index_bytes:
        problems.append('asset extractor did not index city-info contact sheet assets')
    city_info_contact = Path(tmp) / "graphics" / "city_info" / "contact_sheet_x2.png"
    city_info_contact_bytes = city_info_contact.read_bytes() if city_info_contact.is_file() else b""
    if (
        not city_info_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(city_info_contact_bytes[16:20], "big") != 9728
        or int.from_bytes(city_info_contact_bytes[20:24], "big") != 256
    ):
        problems.append('asset extractor did not write readable city-info contact sheet PNG assets')
    return problems


def _native_display_checks(tmp: str) -> list[str]:
    """Screens, tiles and maps of the display tables."""
    problems: list[str] = []
    embedded_native_file = Path(tmp) / "graphics" / "native_display" / "embedded_4bpp_08281608" / "resources" / "resource_00.pgm"
    if not embedded_native_file.is_file() or not embedded_native_file.read_bytes().startswith(b"P2\n40 40\n15\n"):
        problems.append('asset extractor did not write native embedded-palette 4bpp image assets')
    embedded_native_x4 = Path(tmp) / "graphics" / "native_display" / "embedded_4bpp_08281608" / "resources" / "resource_00_x4.png"
    embedded_native_x4_bytes = embedded_native_x4.read_bytes() if embedded_native_x4.is_file() else b""
    if (
        not embedded_native_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(embedded_native_x4_bytes[16:20], "big") != 160
        or int.from_bytes(embedded_native_x4_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not write readable x4 native embedded-palette 4bpp PNG assets')
    embedded_native_contact = Path(tmp) / "graphics" / "native_display" / "embedded_4bpp_08281608" / "contact_sheet.png"
    embedded_native_contact_bytes = embedded_native_contact.read_bytes() if embedded_native_contact.is_file() else b""
    if (
        not embedded_native_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(embedded_native_contact_bytes[16:20], "big") != 200
        or int.from_bytes(embedded_native_contact_bytes[20:24], "big") != 200
    ):
        problems.append('asset extractor did not write native embedded 4bpp contact sheet PNG assets')
    native_screen_file = Path(tmp) / "graphics" / "native_display" / "native_bg_table_082829bc" / "screens" / "pair_00_palette_08281fbc_slot_00.pgm"
    if not native_screen_file.is_file() or not native_screen_file.read_bytes().startswith(b"P2\n240 160\n255\n"):
        problems.append('asset extractor did not write native 240x160 tilemap screen assets')
    native_screen_map_png = Path(tmp) / "graphics" / "native_display" / "native_bg_table_0823bb00" / "tilemaps" / "resource_01_tile_indices.png"
    native_screen_map_png_bytes = native_screen_map_png.read_bytes() if native_screen_map_png.is_file() else b""
    if (
        not native_screen_map_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_screen_map_png_bytes[16:20], "big") != 240
        or int.from_bytes(native_screen_map_png_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not write native pointer-table BG screen-map tile-index PNG assets')
    native_screen_map_index = Path(tmp) / "graphics" / "native_display" / "native_bg_table_0823bb00" / "resources.json"
    native_screen_map_index_bytes = native_screen_map_index.read_bytes() if native_screen_map_index.is_file() else b""
    if (
        not native_screen_map_index.is_file()
        or b"native_pointer_table_30x20_bg_screen_map" not in native_screen_map_index_bytes
        or b"tile_index_png_path" not in native_screen_map_index_bytes
    ):
        problems.append('asset extractor did not index native pointer-table BG screen-map common assets')
    if (
        b"pair_06_map_07_4bpp_30x20" not in native_screen_map_index_bytes
        or b"palette_0823bb20" not in native_screen_map_index_bytes
        or b"native_bg_table_0823bb00_explicit_tilemap_screen" not in native_screen_map_index_bytes
    ):
        problems.append('asset extractor did not index native 0x0823BB00 explicit palette_0823BB20 tilemap assets')
    native_0823bb00_explicit = Path(tmp) / "graphics" / "native_display" / "native_bg_table_0823bb00" / "screens_explicit" / "pair_06_map_07_4bpp_30x20_palette_0823bb20.png"
    native_0823bb00_explicit_bytes = native_0823bb00_explicit.read_bytes() if native_0823bb00_explicit.is_file() else b""
    if (
        not native_0823bb00_explicit_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_0823bb00_explicit_bytes[16:20], "big") != 240
        or int.from_bytes(native_0823bb00_explicit_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not render native 0x0823BB00 explicit palette_0823BB20 screen at game dimensions')
    native_85430_index = Path(tmp) / "graphics" / "native_display" / "native_bg_table_08285430" / "resources.json"
    native_85430_index_bytes = native_85430_index.read_bytes() if native_85430_index.is_file() else b""
    if (
        b"explicit_tilemap_images" not in native_85430_index_bytes
        or b"pair_06_map_07_8bpp_30x35" not in native_85430_index_bytes
        or b"pair_34_map_35_4bpp_15x6" not in native_85430_index_bytes
        or b"native_bg_table_08285430_explicit_bg_screen_map" not in native_85430_index_bytes
    ):
        problems.append('asset extractor did not index native 0x08285430 explicit tilemap assets')
    native_85430_30x35 = Path(tmp) / "graphics" / "native_display" / "native_bg_table_08285430" / "screens_explicit" / "pair_06_map_07_8bpp_30x35_palette_0828555c.png"
    native_85430_30x35_bytes = native_85430_30x35.read_bytes() if native_85430_30x35.is_file() else b""
    if (
        not native_85430_30x35_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_85430_30x35_bytes[16:20], "big") != 240
        or int.from_bytes(native_85430_30x35_bytes[20:24], "big") != 280
    ):
        problems.append('asset extractor did not render native 0x08285430 30x35 tilemap at game dimensions')
    native_85430_15x6 = Path(tmp) / "graphics" / "native_display" / "native_bg_table_08285430" / "screens_explicit" / "pair_34_map_35_4bpp_15x6_palette_0828555c.png"
    native_85430_15x6_bytes = native_85430_15x6.read_bytes() if native_85430_15x6.is_file() else b""
    if (
        not native_85430_15x6_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_85430_15x6_bytes[16:20], "big") != 120
        or int.from_bytes(native_85430_15x6_bytes[20:24], "big") != 48
    ):
        problems.append('asset extractor did not render native 0x08285430 15x6 tilemap at game dimensions')
    native_85430_15x6_x4 = Path(tmp) / "graphics" / "native_display" / "native_bg_table_08285430" / "screens_explicit" / "pair_34_map_35_4bpp_15x6_palette_0828555c_x4.png"
    native_85430_15x6_x4_bytes = native_85430_15x6_x4.read_bytes() if native_85430_15x6_x4.is_file() else b""
    if (
        not native_85430_15x6_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_85430_15x6_x4_bytes[16:20], "big") != 480
        or int.from_bytes(native_85430_15x6_x4_bytes[20:24], "big") != 192
    ):
        problems.append('asset extractor did not write readable x4 native 0x08285430 15x6 tilemap PNG assets')
    native_85430_9x5 = Path(tmp) / "graphics" / "native_display" / "native_bg_table_08285430" / "screens_explicit" / "pair_66_map_67_4bpp_9x5_palette_0828555c.png"
    native_85430_9x5_bytes = native_85430_9x5.read_bytes() if native_85430_9x5.is_file() else b""
    if (
        not native_85430_9x5_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_85430_9x5_bytes[16:20], "big") != 72
        or int.from_bytes(native_85430_9x5_bytes[20:24], "big") != 40
    ):
        problems.append('asset extractor did not render native 0x08285430 9x5 tilemap at game dimensions')
    native_85430_9x5_x4 = Path(tmp) / "graphics" / "native_display" / "native_bg_table_08285430" / "screens_explicit" / "pair_66_map_67_4bpp_9x5_palette_0828555c_x4.png"
    native_85430_9x5_x4_bytes = native_85430_9x5_x4.read_bytes() if native_85430_9x5_x4.is_file() else b""
    if (
        not native_85430_9x5_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_85430_9x5_x4_bytes[16:20], "big") != 288
        or int.from_bytes(native_85430_9x5_x4_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not write readable x4 native 0x08285430 9x5 tilemap PNG assets')
    native_tile_file = Path(tmp) / "graphics" / "native_display" / "native_tile_table_08263714" / "tile_sheets" / "resource_08.pgm"
    if not native_tile_file.is_file() or not native_tile_file.read_bytes().startswith(b"P2\n256 32\n15\n"):
        problems.append('asset extractor did not write native pointer-table tile sheet assets')
    native_tile_png_file = Path(tmp) / "graphics" / "native_display" / "native_tile_table_08263714" / "tile_sheets" / "resource_08.png"
    native_tile_png_bytes = native_tile_png_file.read_bytes() if native_tile_png_file.is_file() else b""
    if (
        not native_tile_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_tile_png_bytes[16:20], "big") != 256
        or int.from_bytes(native_tile_png_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write native pointer-table tile sheet PNG assets')
    native_tile_x4_png_file = Path(tmp) / "graphics" / "native_display" / "native_tile_table_08263714" / "tile_sheets" / "resource_08_x4.png"
    native_tile_x4_png_bytes = native_tile_x4_png_file.read_bytes() if native_tile_x4_png_file.is_file() else b""
    if (
        not native_tile_x4_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_tile_x4_png_bytes[16:20], "big") != 1024
        or int.from_bytes(native_tile_x4_png_bytes[20:24], "big") != 128
    ):
        problems.append('asset extractor did not write readable x4 native pointer-table tile sheet PNG assets')
    native_tile_palette_x4_png_file = Path(tmp) / "graphics" / "native_display" / "native_tile_table_08263714" / "tile_sheets" / "resource_08_palette_082637b4_x4.png"
    native_tile_palette_x4_png_bytes = native_tile_palette_x4_png_file.read_bytes() if native_tile_palette_x4_png_file.is_file() else b""
    if (
        not native_tile_palette_x4_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_tile_palette_x4_png_bytes[16:20], "big") != 1024
        or int.from_bytes(native_tile_palette_x4_png_bytes[20:24], "big") != 128
    ):
        problems.append('asset extractor did not write readable x4 native pointer-table palette tile sheet PNG assets')
    native_small_tilemap_png = Path(tmp) / "graphics" / "native_display" / "native_tile_table_08263714" / "tilemaps" / "resource_11_tile_indices.png"
    native_small_tilemap_png_bytes = native_small_tilemap_png.read_bytes() if native_small_tilemap_png.is_file() else b""
    if (
        not native_small_tilemap_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_small_tilemap_png_bytes[16:20], "big") != 80
        or int.from_bytes(native_small_tilemap_png_bytes[20:24], "big") != 56
    ):
        problems.append('asset extractor did not write native 0x08263714 small tilemap visualization')
    native_partial_tilemap_index = Path(tmp) / "graphics" / "native_display" / "native_tile_table_0826524c" / "resources.json"
    if (
        not native_partial_tilemap_index.is_file()
        or b"partial_tilemap_images" not in native_partial_tilemap_index.read_bytes()
        or b"native_partial_tilemap_from_080014c4" not in native_partial_tilemap_index.read_bytes()
    ):
        problems.append('asset extractor did not write native partial tilemap display index')
    native_partial_tilemap_png = Path(tmp) / "graphics" / "native_display" / "native_tile_table_0826524c" / "display_maps" / "resource_02_map_03_palette_08265260.png"
    native_partial_tilemap_png_bytes = native_partial_tilemap_png.read_bytes() if native_partial_tilemap_png.is_file() else b""
    if (
        not native_partial_tilemap_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_partial_tilemap_png_bytes[16:20], "big") != 240
        or int.from_bytes(native_partial_tilemap_png_bytes[20:24], "big") != 48
    ):
        problems.append('asset extractor did not render native 0x0826524C display map at game tilemap dimensions')
    native_partial_tilemap_x4_png = Path(tmp) / "graphics" / "native_display" / "native_tile_table_0826524c" / "display_maps" / "resource_02_map_03_palette_08265260_x4.png"
    native_partial_tilemap_x4_png_bytes = native_partial_tilemap_x4_png.read_bytes() if native_partial_tilemap_x4_png.is_file() else b""
    if (
        not native_partial_tilemap_x4_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_partial_tilemap_x4_png_bytes[16:20], "big") != 960
        or int.from_bytes(native_partial_tilemap_x4_png_bytes[20:24], "big") != 192
    ):
        problems.append('asset extractor did not write readable x4 native 0x0826524C display-map PNG assets')
    native_partial_raw_map_png = Path(tmp) / "graphics" / "native_display" / "native_tile_table_0826524c" / "tilemaps" / "resource_03_tile_indices.png"
    native_partial_raw_map_png_bytes = native_partial_raw_map_png.read_bytes() if native_partial_raw_map_png.is_file() else b""
    if (
        not native_partial_raw_map_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_partial_raw_map_png_bytes[16:20], "big") != 240
        or int.from_bytes(native_partial_raw_map_png_bytes[20:24], "big") != 48
    ):
        problems.append('asset extractor did not write native 0x0826524C raw partial tilemap visualization')
    native_8bpp_tile_png_file = Path(tmp) / "graphics" / "native_display" / "native_bg_table_082829bc" / "tile_sheets" / "resource_00.png"
    native_8bpp_tile_png_bytes = native_8bpp_tile_png_file.read_bytes() if native_8bpp_tile_png_file.is_file() else b""
    if (
        not native_8bpp_tile_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_8bpp_tile_png_bytes[16:20], "big") != 128
        or int.from_bytes(native_8bpp_tile_png_bytes[20:24], "big") != 256
    ):
        problems.append('asset extractor did not keep native 8bpp tile sheets in 16-wide VRAM rows')
    native_display_index = Path(tmp) / "graphics" / "native_display" / "resources.json"
    if (
        not native_display_index.is_file()
        or b"native_bg_table_082829bc" not in native_display_index.read_bytes()
        or b"native_tile_table_08263714" not in native_display_index.read_bytes()
    ):
        problems.append('asset extractor did not write native display pointer-table index')
    return problems


def _pointer_table_checks(tmp: str) -> list[str]:
    """Copied maps, pictures and palettes behind pointer tables."""
    problems: list[str] = []
    native_tilemap_copy_index = Path(tmp) / "graphics" / "native_tilemap_copies" / "resources.json"
    if (
        not native_tilemap_copy_index.is_file()
        or b"0x08272434" not in native_tilemap_copy_index.read_bytes()
        or b"native_080014c4_bg_tilemap_copy" not in native_tilemap_copy_index.read_bytes()
    ):
        problems.append('asset extractor did not write native 0x080014C4 tilemap-copy index')
    native_tilemap_copy_png = Path(tmp) / "graphics" / "native_tilemap_copies" / "rendered" / "src_0822B940_chr_0822A680.png"
    native_tilemap_copy_png_bytes = native_tilemap_copy_png.read_bytes() if native_tilemap_copy_png.is_file() else b""
    if (
        not native_tilemap_copy_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_tilemap_copy_png_bytes[16:20], "big") != 240
        or int.from_bytes(native_tilemap_copy_png_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not render native 0x080014C4 tilemap copy at game screen dimensions')
    native_tilemap_copy_0823bb00 = Path(tmp) / "graphics" / "native_tilemap_copies" / "rendered" / "src_0823B650_chr_0823AD70.png"
    native_tilemap_copy_0823bb00_bytes = native_tilemap_copy_0823bb00.read_bytes() if native_tilemap_copy_0823bb00.is_file() else b""
    if (
        not native_tilemap_copy_0823bb00_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(native_tilemap_copy_0823bb00_bytes[16:20], "big") != 240
        or int.from_bytes(native_tilemap_copy_0823bb00_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not render native 0x0823B650 tilemap copy with exact palette at game screen dimensions')
    referenced_4bpp_index_file = Path(tmp) / "graphics" / "referenced_4bpp_pointer_table_08246c08" / "resources.json"
    if (
        not referenced_4bpp_index_file.is_file()
        or b"0x0823F348" not in referenced_4bpp_index_file.read_bytes()
        or b"0x083BAF5C" not in referenced_4bpp_index_file.read_bytes()
        or b"referenced_pointer_table_linear_16_tile_vram_rows" not in referenced_4bpp_index_file.read_bytes()
    ):
        problems.append('asset extractor did not write referenced 4bpp pointer-table index')
    referenced_4bpp_strip_file = Path(tmp) / "graphics" / "referenced_4bpp_pointer_table_08246c08" / "resources" / "resource_036_src_083BAF5C.png"
    referenced_4bpp_strip_bytes = referenced_4bpp_strip_file.read_bytes() if referenced_4bpp_strip_file.is_file() else b""
    if (
        not referenced_4bpp_strip_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_4bpp_strip_bytes[16:20], "big") != 128
        or int.from_bytes(referenced_4bpp_strip_bytes[20:24], "big") != 8
    ):
        problems.append('asset extractor did not render referenced 4bpp strips as 16x1 tile rows')
    referenced_4bpp_strip_x4_file = Path(tmp) / "graphics" / "referenced_4bpp_pointer_table_08246c08" / "resources" / "resource_036_src_083BAF5C_x4.png"
    referenced_4bpp_strip_x4_bytes = referenced_4bpp_strip_x4_file.read_bytes() if referenced_4bpp_strip_x4_file.is_file() else b""
    if (
        not referenced_4bpp_strip_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_4bpp_strip_x4_bytes[16:20], "big") != 512
        or int.from_bytes(referenced_4bpp_strip_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 referenced 4bpp strip PNG assets')
    referenced_4bpp_contact = Path(tmp) / "graphics" / "referenced_4bpp_pointer_table_08246c08" / "contact_sheet.png"
    referenced_4bpp_contact_bytes = referenced_4bpp_contact.read_bytes() if referenced_4bpp_contact.is_file() else b""
    if (
        not referenced_4bpp_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_4bpp_contact_bytes[16:20], "big") != 2048
        or int.from_bytes(referenced_4bpp_contact_bytes[20:24], "big") != 1280
    ):
        problems.append('asset extractor did not write referenced 4bpp contact sheet PNG assets')
    referenced_battle_index_file = Path(tmp) / "graphics" / "referenced_battle_4bpp_table_0827dd28" / "resources.json"
    referenced_battle_index_bytes = referenced_battle_index_file.read_bytes() if referenced_battle_index_file.is_file() else b""
    if (
        b"0x083C3D5C" not in referenced_battle_index_bytes
        or b"0x083CBADC" not in referenced_battle_index_bytes
        or b"covered_by_native_pointer_table" not in referenced_battle_index_bytes
    ):
        problems.append('asset extractor did not write referenced battle 0x0827DD28 4bpp table index')
    referenced_battle_png = Path(tmp) / "graphics" / "referenced_battle_4bpp_table_0827dd28" / "resources" / "resource_00_src_083C1D5C_palette_window_00.png"
    referenced_battle_png_bytes = referenced_battle_png.read_bytes() if referenced_battle_png.is_file() else b""
    if (
        not referenced_battle_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_battle_png_bytes[16:20], "big") != 128
        or int.from_bytes(referenced_battle_png_bytes[20:24], "big") != 128
    ):
        problems.append('asset extractor did not render referenced battle 0x0827DD28 4bpp resources with native palette')
    referenced_battle_x4_png = Path(tmp) / "graphics" / "referenced_battle_4bpp_table_0827dd28" / "resources" / "resource_05_src_083C775C_palette_window_00_x4.png"
    referenced_battle_x4_png_bytes = referenced_battle_x4_png.read_bytes() if referenced_battle_x4_png.is_file() else b""
    if (
        not referenced_battle_x4_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_battle_x4_png_bytes[16:20], "big") != 512
        or int.from_bytes(referenced_battle_x4_png_bytes[20:24], "big") != 96
    ):
        problems.append('asset extractor did not write readable x4 referenced battle 0x0827DD28 4bpp PNG assets')
    referenced_battle_contact = Path(tmp) / "graphics" / "referenced_battle_4bpp_table_0827dd28" / "contact_sheet.png"
    referenced_battle_contact_bytes = referenced_battle_contact.read_bytes() if referenced_battle_contact.is_file() else b""
    if (
        not referenced_battle_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_battle_contact_bytes[16:20], "big") != 1280
        or int.from_bytes(referenced_battle_contact_bytes[20:24], "big") != 256
    ):
        problems.append('asset extractor did not write referenced battle 4bpp contact sheet PNG assets')
    referenced_palette_index_file = Path(tmp) / "graphics" / "referenced_bgr555_palettes" / "resources.json"
    if (
        not referenced_palette_index_file.is_file()
        or b"0x08280B48" not in referenced_palette_index_file.read_bytes()
    ):
        problems.append('asset extractor did not write referenced BGR555 palette index')
    referenced_palette_resource = {}
    if referenced_palette_index_file.is_file():
        referenced_palette_resources = json.loads(referenced_palette_index_file.read_text(encoding="utf-8")).get("resources", [])
        for resource in referenced_palette_resources:
            if isinstance(resource, dict) and resource.get("swatch_png_path") and int(resource.get("color_count", 0) or 0) > 0:
                referenced_palette_resource = dict(resource)
                break
    referenced_palette_swatch = Path(tmp) / str(referenced_palette_resource.get("swatch_png_path", "graphics/referenced_bgr555_palettes/missing.swatch.png"))
    referenced_palette_swatch_bytes = referenced_palette_swatch.read_bytes() if referenced_palette_swatch.is_file() else b""
    referenced_palette_color_count = max(1, int(referenced_palette_resource.get("color_count", 0) or 0))
    referenced_palette_columns = min(16, referenced_palette_color_count)
    referenced_palette_rows = (referenced_palette_color_count + referenced_palette_columns - 1) // referenced_palette_columns
    if (
        not referenced_palette_resource
        or not referenced_palette_swatch_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_palette_swatch_bytes[16:20], "big") != referenced_palette_columns * 16
        or int.from_bytes(referenced_palette_swatch_bytes[20:24], "big") != referenced_palette_rows * 16
    ):
        problems.append('asset extractor did not write referenced BGR555 palette swatch PNG assets')
    referenced_palette_table_index = Path(tmp) / "graphics" / "referenced_bgr555_pointer_tables" / "referenced_palette_table_081f7b10" / "resources.json"
    referenced_palette_table_index_bytes = referenced_palette_table_index.read_bytes() if referenced_palette_table_index.is_file() else b""
    if (
        b"0x0828166C" not in referenced_palette_table_index_bytes
        or b"0x08281A6C" not in referenced_palette_table_index_bytes
    ):
        problems.append('asset extractor did not write referenced 0x081F7B10 BGR555 pointer-table index')
    referenced_palette_table_swatch = Path(tmp) / "graphics" / "referenced_bgr555_pointer_tables" / "referenced_palette_table_081f7b10" / "palette_00_src_0828166C.swatch.png"
    referenced_palette_table_swatch_bytes = referenced_palette_table_swatch.read_bytes() if referenced_palette_table_swatch.is_file() else b""
    if (
        not referenced_palette_table_swatch_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(referenced_palette_table_swatch_bytes[16:20], "big") != 256
        or int.from_bytes(referenced_palette_table_swatch_bytes[20:24], "big") != 128
    ):
        problems.append('asset extractor did not write referenced 0x081F7B10 BGR555 swatch PNG assets')
    variable_palette_specs = {
        "referenced_palette_table_081e24a4": (27, 27, {"16": 21, "240": 6}),
        "referenced_palette_table_081f77d8": (50, 41, {"16": 20, "240": 28, "256": 2}),
    }
    for table_name, (expected_pointers, expected_unique, expected_histogram) in variable_palette_specs.items():
        index_path = Path(tmp) / "graphics" / "referenced_bgr555_variable_pointer_tables" / table_name / "resources.json"
        if not index_path.is_file():
            problems.append(f'asset extractor did not write variable BGR555 pointer-table index {table_name}')
            continue
        import json as _json
        table_index = _json.loads(index_path.read_text(encoding="utf-8"))
        resources = list(table_index.get("resources", []) or [])
        if (
            len(resources) != expected_pointers
            or int(table_index.get("unique_target_count", -1)) != expected_unique
            or dict(table_index.get("color_count_histogram", {}) or {}) != expected_histogram
        ):
            problems.append(f'asset extractor wrote wrong variable BGR555 pointer-table metadata {table_name}')
    variable_palette_swatch = Path(tmp) / "graphics" / "referenced_bgr555_variable_pointer_tables" / "referenced_palette_table_081f77d8" / "palette_00_src_08282A10_colors_256.swatch.png"
    variable_palette_swatch_bytes = variable_palette_swatch.read_bytes() if variable_palette_swatch.is_file() else b""
    if (
        not variable_palette_swatch_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(variable_palette_swatch_bytes[16:20], "big") != 256
        or int.from_bytes(variable_palette_swatch_bytes[20:24], "big") != 256
    ):
        problems.append('asset extractor did not write variable BGR555 256-color swatch PNG assets')
    variable_palette_large_swatch = Path(tmp) / "graphics" / "referenced_bgr555_variable_pointer_tables" / "referenced_palette_table_081e24a4" / "palette_00_src_082857FC_colors_240.swatch.png"
    variable_palette_large_swatch_bytes = variable_palette_large_swatch.read_bytes() if variable_palette_large_swatch.is_file() else b""
    if (
        not variable_palette_large_swatch_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(variable_palette_large_swatch_bytes[16:20], "big") != 256
        or int.from_bytes(variable_palette_large_swatch_bytes[20:24], "big") != 240
    ):
        problems.append('asset extractor did not write variable BGR555 240-color swatch PNG assets')
    return problems


def _direct_load_checks(tmp: str) -> list[str]:
    """What the code loads straight from the ROM."""
    problems: list[str] = []
    direct_load_file = Path(tmp) / "graphics" / "native_direct_loads" / "resources.json"
    if not direct_load_file.is_file() or b"0x080013C8" not in direct_load_file.read_bytes():
        problems.append('asset extractor did not write native direct-load resource index')
    direct_data_index_bytes = direct_load_file.read_bytes() if direct_load_file.is_file() else b""
    if (
        b"battle_direction_priority_atlas" not in direct_data_index_bytes
        or b"sram_footer_signature" not in direct_data_index_bytes
        or b"native_direct_memcpy_080b7764_u16_table" not in direct_data_index_bytes
    ):
        problems.append('asset extractor did not index structured native direct memcpy data')
    direct_signature_txt = Path(tmp) / "graphics" / "native_direct_loads" / "memcpy" / "src_081E1718_count_008.txt"
    if not direct_signature_txt.is_file() or direct_signature_txt.read_text(encoding="utf-8").strip() != "SAN_AGB":
        problems.append('asset extractor did not write native direct memcpy signature text')
    direct_direction_tsv = Path(tmp) / "graphics" / "native_direct_loads" / "memcpy" / "src_081E2E40_count_042.tsv"
    if not direct_direction_tsv.is_file() or "row\tcol_00\tcol_01\tcol_02\tcol_03\tcol_04\tcol_05" not in direct_direction_tsv.read_text(encoding="utf-8"):
        problems.append('asset extractor did not write native direct memcpy direction atlas TSV')
    direct_direction_png = Path(tmp) / "graphics" / "native_direct_loads" / "memcpy" / "src_081E2E40_count_042.png"
    direct_direction_png_bytes = direct_direction_png.read_bytes() if direct_direction_png.is_file() else b""
    if (
        not direct_direction_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_direction_png_bytes[16:20], "big") != 96
        or int.from_bytes(direct_direction_png_bytes[20:24], "big") != 112
    ):
        problems.append('asset extractor did not render native direct memcpy direction atlas as a readable matrix image')
    direct_memcpy_tile_x4 = Path(tmp) / "graphics" / "native_direct_loads" / "memcpy" / "src_0827F7E8_count_032_x4.png"
    direct_memcpy_tile_x4_bytes = direct_memcpy_tile_x4.read_bytes() if direct_memcpy_tile_x4.is_file() else b""
    if (
        not direct_memcpy_tile_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_memcpy_tile_x4_bytes[16:20], "big") != 512
        or int.from_bytes(direct_memcpy_tile_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 native direct memcpy tile PNG assets')
    direct_tile_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0827F948_count_004.pgm"
    if not direct_tile_file.is_file() or not direct_tile_file.read_bytes().startswith(b"P2\n128 8\n15\n"):
        problems.append('asset extractor did not write native direct tile-load image assets')
    direct_tile_strip_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0823F348_count_016.pgm"
    if not direct_tile_strip_file.is_file() or not direct_tile_strip_file.read_bytes().startswith(b"P2\n128 8\n15\n"):
        problems.append('asset extractor did not keep 16-tile native direct sheets in one VRAM row')
    direct_tile_strip_x4 = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0823F348_count_016_x4.png"
    direct_tile_strip_x4_bytes = direct_tile_strip_x4.read_bytes() if direct_tile_strip_x4.is_file() else b""
    if (
        not direct_tile_strip_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_tile_strip_x4_bytes[16:20], "big") != 512
        or int.from_bytes(direct_tile_strip_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 native direct tile-load PNG assets')
    direct_tile_block_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0827EC38_count_064.pgm"
    if not direct_tile_block_file.is_file() or not direct_tile_block_file.read_bytes().startswith(b"P2\n128 32\n15\n"):
        problems.append('asset extractor did not keep 64-tile native direct sheets in 16-wide VRAM rows')
    direct_tile_block_x4 = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0827EC38_count_064_x4.png"
    direct_tile_block_x4_bytes = direct_tile_block_x4.read_bytes() if direct_tile_block_x4.is_file() else b""
    if (
        not direct_tile_block_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_tile_block_x4_bytes[16:20], "big") != 512
        or int.from_bytes(direct_tile_block_x4_bytes[20:24], "big") != 128
    ):
        problems.append('asset extractor did not write readable x4 native direct 64-tile PNG assets')
    direct_exact_palette_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0826512C_count_009_native_tile_table_0826524c_palette_08265260.png"
    direct_exact_palette_bytes = direct_exact_palette_file.read_bytes() if direct_exact_palette_file.is_file() else b""
    if (
        not direct_exact_palette_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_exact_palette_bytes[16:20], "big") != 128
        or int.from_bytes(direct_exact_palette_bytes[20:24], "big") != 8
    ):
        problems.append('asset extractor did not write exact-palette native direct tile PNG assets')
    direct_exact_palette_x4_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0826512C_count_009_native_tile_table_0826524c_palette_08265260_x4.png"
    direct_exact_palette_x4_bytes = direct_exact_palette_x4_file.read_bytes() if direct_exact_palette_x4_file.is_file() else b""
    if (
        not direct_exact_palette_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_exact_palette_x4_bytes[16:20], "big") != 512
        or int.from_bytes(direct_exact_palette_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 exact-palette native direct tile PNG assets')
    direct_tilemap_palette_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0823AD70_count_072_tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00.png"
    direct_tilemap_palette_bytes = direct_tilemap_palette_file.read_bytes() if direct_tilemap_palette_file.is_file() else b""
    if (
        not direct_tilemap_palette_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_tilemap_palette_bytes[16:20], "big") != 128
        or int.from_bytes(direct_tilemap_palette_bytes[20:24], "big") != 40
    ):
        problems.append('asset extractor did not write exact-palette native direct tile PNG for 0x0823AD70')
    direct_tilemap_palette_x4_file = Path(tmp) / "graphics" / "native_direct_loads" / "tile" / "src_0823AD70_count_072_tilemap_copy_render_src_0823B650_chr_0823AD70_palette_00_x4.png"
    direct_tilemap_palette_x4_bytes = direct_tilemap_palette_x4_file.read_bytes() if direct_tilemap_palette_x4_file.is_file() else b""
    if (
        not direct_tilemap_palette_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_tilemap_palette_x4_bytes[16:20], "big") != 512
        or int.from_bytes(direct_tilemap_palette_x4_bytes[20:24], "big") != 160
    ):
        problems.append('asset extractor did not write readable x4 exact-palette native direct tile PNG for 0x0823AD70')
    direct_exact_memcpy_palette_file = Path(tmp) / "graphics" / "native_direct_loads" / "memcpy" / "src_0826D2C0_count_128_city_info_palette_00.png"
    direct_exact_memcpy_palette_bytes = direct_exact_memcpy_palette_file.read_bytes() if direct_exact_memcpy_palette_file.is_file() else b""
    if (
        not direct_exact_memcpy_palette_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_exact_memcpy_palette_bytes[16:20], "big") != 128
        or int.from_bytes(direct_exact_memcpy_palette_bytes[20:24], "big") != 8
    ):
        problems.append('asset extractor did not write exact-palette native direct memcpy PNG assets')
    direct_exact_memcpy_palette_x4_file = Path(tmp) / "graphics" / "native_direct_loads" / "memcpy" / "src_0826D2C0_count_128_city_info_palette_00_x4.png"
    direct_exact_memcpy_palette_x4_bytes = direct_exact_memcpy_palette_x4_file.read_bytes() if direct_exact_memcpy_palette_x4_file.is_file() else b""
    if (
        not direct_exact_memcpy_palette_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_exact_memcpy_palette_x4_bytes[16:20], "big") != 512
        or int.from_bytes(direct_exact_memcpy_palette_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 exact-palette native direct memcpy PNG assets')
    direct_palette_file = Path(tmp) / "graphics" / "native_direct_loads" / "palette" / "src_0827DCE8_count_032.bgr555.bin"
    if not direct_palette_file.is_file() or len(direct_palette_file.read_bytes()) != 64:
        problems.append('asset extractor did not write native direct palette-load assets')
    direct_palette_swatch = Path(tmp) / "graphics" / "native_direct_loads" / "palette" / "src_0827DCE8_count_032.swatch.png"
    direct_palette_swatch_bytes = direct_palette_swatch.read_bytes() if direct_palette_swatch.is_file() else b""
    if (
        not direct_palette_swatch_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(direct_palette_swatch_bytes[16:20], "big") != 256
        or int.from_bytes(direct_palette_swatch_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write native direct palette swatch PNG assets')
    return problems


def _battle_background_checks(tmp: str) -> list[str]:
    """Backgrounds and terrain layers of the battle maps."""
    problems: list[str] = []
    battle_background_index = Path(tmp) / "graphics" / "battle_backgrounds.json"
    if (
        not battle_background_index.is_file()
        or b"visual_layer_paths" not in battle_background_index.read_bytes()
        or b"bg_m2B_mode0_visual_layer.png" not in battle_background_index.read_bytes()
    ):
        problems.append('asset extractor did not index small battle visual-layer common images')
    battle_visual_layer_png = Path(tmp) / "graphics" / "battle_backgrounds" / "compact" / "bg_m2B_mode0_visual_layer.png"
    battle_visual_layer_png_bytes = battle_visual_layer_png.read_bytes() if battle_visual_layer_png.is_file() else b""
    if (
        not battle_visual_layer_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_visual_layer_png_bytes[16:20], "big") != 160
        or int.from_bytes(battle_visual_layer_png_bytes[20:24], "big") != 88
    ):
        problems.append('asset extractor did not write readable small battle visual-layer PNG assets')
    battle_background_contact = Path(tmp) / "graphics" / "battle_backgrounds" / "contact_sheet_full_backgrounds.png"
    battle_background_contact_bytes = battle_background_contact.read_bytes() if battle_background_contact.is_file() else b""
    if (
        not battle_background_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_background_contact_bytes[16:20], "big") != 960
        or int.from_bytes(battle_background_contact_bytes[20:24], "big") != 968
    ):
        problems.append('asset extractor did not write battle background contact sheet PNG assets')
    battle_visual_contact = Path(tmp) / "graphics" / "battle_backgrounds" / "contact_sheet_visual_layers.png"
    battle_visual_contact_bytes = battle_visual_contact.read_bytes() if battle_visual_contact.is_file() else b""
    if (
        not battle_visual_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_visual_contact_bytes[16:20], "big") != 640
        or int.from_bytes(battle_visual_contact_bytes[20:24], "big") != 352
    ):
        problems.append('asset extractor did not write battle visual-layer contact sheet PNG assets')
    battle_terrain_layer_pgm = Path(tmp) / "graphics" / "battle_terrain_layers" / "compact" / "m00_mode0_raw.pgm"
    if not battle_terrain_layer_pgm.is_file() or not battle_terrain_layer_pgm.read_bytes().startswith(b"P2\n160 88\n255\n"):
        problems.append('asset extractor did not upscale battle terrain layer images to battle tile dimensions')
    battle_terrain_layer_contact = Path(tmp) / "graphics" / "battle_terrain_layers" / "direct" / "contact_sheet_raw.png"
    battle_terrain_layer_contact_bytes = battle_terrain_layer_contact.read_bytes() if battle_terrain_layer_contact.is_file() else b""
    if (
        not battle_terrain_layer_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_terrain_layer_contact_bytes[16:20], "big") != 1280
        or int.from_bytes(battle_terrain_layer_contact_bytes[20:24], "big") != 1056
    ):
        problems.append('asset extractor did not write battle terrain layer contact sheet PNG assets')
    return problems


def _battle_resource_checks(tmp: str) -> list[str]:
    """Battle resources, terrain resources, command labels, and the readers of the battle maps."""
    problems: list[str] = []
    with _rom_closed():
        battle_rom = importlib.import_module("gba_battle_rom")
        battle_reg = importlib.import_module("gba_battle_resource_regression")
        fixed = battle_rom.read_gba_battle_fixed_deployment_template()
        labels = battle_rom.read_gba_battle_command_label_images()
        layers = battle_rom.load_gba_battle_terrain_layers(map_class=0x1A, mode_flag=1)
        visual = battle_rom.decompress_gba_battle_visual_resource(map_class=0, mode_flag=0)
        surface = battle_rom.build_gba_battle_resource_surface(map_class=0, mode_flag=0)
        background = importlib.import_module("gba_battle_display").gba_battle_background_visual_image(map_class=0, mode_flag=0)
        asset_battle_reg_report = battle_reg.verify_gba_battle_resource_regression(battle_reg.build_gba_battle_resource_regression_manifest(include_rom=False))
    battle_resource_index = Path(tmp) / "graphics" / "battle_resources.json"
    battle_resource_index_bytes = battle_resource_index.read_bytes() if battle_resource_index.is_file() else b""
    if (
        b"battle_resource_bg_tilemap_10x6" not in battle_resource_index_bytes
        or b"tile_index_png_path" not in battle_resource_index_bytes
        or b"palette_bank_png_path" not in battle_resource_index_bytes
    ):
        problems.append('asset extractor did not index battle resource 0x25 at game tilemap dimensions')
    battle_resource_tilemap_png = Path(tmp) / "graphics" / "battle_resources" / "tilemaps" / "resource_25_tile_indices.png"
    battle_resource_tilemap_png_bytes = battle_resource_tilemap_png.read_bytes() if battle_resource_tilemap_png.is_file() else b""
    if (
        not battle_resource_tilemap_png_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_resource_tilemap_png_bytes[16:20], "big") != 80
        or int.from_bytes(battle_resource_tilemap_png_bytes[20:24], "big") != 48
    ):
        problems.append('asset extractor did not render battle resource 0x25 tilemap at 10x6 tile dimensions')
    battle_resource_contact = Path(tmp) / "graphics" / "battle_resources" / "tile_sheets_contact.png"
    battle_resource_contact_bytes = battle_resource_contact.read_bytes() if battle_resource_contact.is_file() else b""
    if (
        not battle_resource_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_resource_contact_bytes[16:20], "big") != 1024
        or int.from_bytes(battle_resource_contact_bytes[20:24], "big") != 1360
    ):
        problems.append('asset extractor did not write battle resource tile-sheet contact PNG assets')
    battle_resource_tile_x4 = Path(tmp) / "graphics" / "battle_resources" / "tile_sheets" / "resource_07_x4.png"
    battle_resource_tile_x4_bytes = battle_resource_tile_x4.read_bytes() if battle_resource_tile_x4.is_file() else b""
    if (
        not battle_resource_tile_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_resource_tile_x4_bytes[16:20], "big") != 512
        or int.from_bytes(battle_resource_tile_x4_bytes[20:24], "big") != 32
    ):
        problems.append('asset extractor did not write readable x4 battle resource tile-sheet PNG assets')
    battle_terrain_resource_index = Path(tmp) / "graphics" / "battle_terrain_resources.json"
    battle_terrain_resource_index_bytes = battle_terrain_resource_index.read_bytes() if battle_terrain_resource_index.is_file() else b""
    if (
        b"battle_terrain_resource_20x11_byte_grid" not in battle_terrain_resource_index_bytes
        or b"battle_terrain_resource_10x11_4bpp_background" not in battle_terrain_resource_index_bytes
        or b"resource_000_grid.png" not in battle_terrain_resource_index_bytes
        or b"resource_0B0_background.png" not in battle_terrain_resource_index_bytes
    ):
        problems.append('asset extractor did not index battle terrain resource common images')
    battle_terrain_resource_grid = Path(tmp) / "graphics" / "battle_terrain_resources" / "resource_000_grid.png"
    battle_terrain_resource_grid_bytes = battle_terrain_resource_grid.read_bytes() if battle_terrain_resource_grid.is_file() else b""
    if (
        not battle_terrain_resource_grid_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_terrain_resource_grid_bytes[16:20], "big") != 160
        or int.from_bytes(battle_terrain_resource_grid_bytes[20:24], "big") != 88
    ):
        problems.append('asset extractor did not render battle terrain 20x11 byte resources as readable PNG assets')
    battle_terrain_resource_bg = Path(tmp) / "graphics" / "battle_terrain_resources" / "resource_0B0_background.png"
    battle_terrain_resource_bg_bytes = battle_terrain_resource_bg.read_bytes() if battle_terrain_resource_bg.is_file() else b""
    if (
        not battle_terrain_resource_bg_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_terrain_resource_bg_bytes[16:20], "big") != 80
        or int.from_bytes(battle_terrain_resource_bg_bytes[20:24], "big") != 88
    ):
        problems.append('asset extractor did not render battle terrain 4bpp background resources as readable PNG assets')
    battle_terrain_resource_grid_contact = Path(tmp) / "graphics" / "battle_terrain_resources" / "contact_sheet_grids.png"
    battle_terrain_resource_grid_contact_bytes = battle_terrain_resource_grid_contact.read_bytes() if battle_terrain_resource_grid_contact.is_file() else b""
    if (
        not battle_terrain_resource_grid_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_terrain_resource_grid_contact_bytes[16:20], "big") != 1280
        or int.from_bytes(battle_terrain_resource_grid_contact_bytes[20:24], "big") != 2024
    ):
        problems.append('asset extractor did not write battle terrain grid-resource contact sheet PNG assets')
    battle_terrain_resource_bg_contact = Path(tmp) / "graphics" / "battle_terrain_resources" / "contact_sheet_backgrounds.png"
    battle_terrain_resource_bg_contact_bytes = battle_terrain_resource_bg_contact.read_bytes() if battle_terrain_resource_bg_contact.is_file() else b""
    if (
        not battle_terrain_resource_bg_contact_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(battle_terrain_resource_bg_contact_bytes[16:20], "big") != 880
        or int.from_bytes(battle_terrain_resource_bg_contact_bytes[20:24], "big") != 704
    ):
        problems.append('asset extractor did not write battle terrain background-resource contact sheet PNG assets')
    label_file = Path(tmp) / "graphics" / "battle_command_labels" / "label_00.pgm"
    if not label_file.is_file() or not label_file.read_bytes().startswith(b"P2\n24 24\n15\n"):
        problems.append('asset extractor did not write battle command label PGM assets')
    label_x4_file = Path(tmp) / "graphics" / "battle_command_labels" / "label_00_x4.png"
    label_x4_bytes = label_x4_file.read_bytes() if label_x4_file.is_file() else b""
    if (
        not label_x4_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(label_x4_bytes[16:20], "big") != 96
        or int.from_bytes(label_x4_bytes[20:24], "big") != 96
    ):
        problems.append('asset extractor did not write readable x4 battle command label PNG assets')
    label_sheet_file = Path(tmp) / "graphics" / "battle_command_labels" / "atlas_contact.png"
    label_sheet_bytes = label_sheet_file.read_bytes() if label_sheet_file.is_file() else b""
    if (
        not label_sheet_bytes.startswith(b"\x89PNG\r\n\x1A\n")
        or int.from_bytes(label_sheet_bytes[16:20], "big") != 120
        or int.from_bytes(label_sheet_bytes[20:24], "big") != 144
    ):
        problems.append('asset extractor did not write battle command label contact sheet PNG assets')
    if len(fixed) != 440:
        problems.append('asset-backed battle deployment template size mismatch')
    if len(labels) != 30:
        problems.append('asset-backed battle command label count mismatch')
    if len(layers.raw_layer) != 220 or len(layers.low_layer) != 220 or len(layers.high_layer) != 220:
        problems.append('asset-backed battle terrain layer size mismatch')
    if len(visual) != 0xDC0:
        problems.append('asset-backed battle visual resource size mismatch')
    if not surface.terrain_layers_modeled or not surface.background_visual_resource_modeled:
        problems.append('asset-backed battle resource surface did not model terrain and visual resources')
    if len(background) != 88 or any(len(row) != 80 for row in background):
        problems.append('asset-backed battle background image shape mismatch')
    if asset_battle_reg_report is None:
        problems.append('asset-backed all-battle-map resource regression did not run')
    else:
        if not asset_battle_reg_report.ok:
            problems.append(f'asset-backed all-battle-map resource regression failed: {asset_battle_reg_report.mismatches[:3]}')
        if not asset_battle_reg_report.asset_available or asset_battle_reg_report.rom_available:
            problems.append('asset-backed all-battle-map resource regression did not stay in asset-only mode')
        if asset_battle_reg_report.entry_count != 147:
            problems.append('asset-backed all-battle-map resource regression entry count mismatch')
        if asset_battle_reg_report.matched_aggregate_count != asset_battle_reg_report.expected_aggregate_count:
            problems.append('asset-backed all-battle-map resource regression hashes did not all match')
    return problems


ASSET_PARTS = {
    "assets-data": AssetPart(("data", "text", "font", "audio", "city_info"), (_data_checks, _text_checks, _font_checks, _audio_checks, _city_info_checks)),
    "assets-faces": AssetPart(("faces",), (_face_checks,)),
    "assets-tables": AssetPart(
        ("embedded_4bpp", "native_display", "tilemap_copies", "direct_loads", "pointer_table_4bpp", "battle_table_4bpp", "palettes", "palette_containers",
         "palette_tables", "variable_palette_tables", "battle_numbers"),
        (_native_display_checks, _pointer_table_checks, _direct_load_checks, _battle_number_checks)),
    "assets-battle": AssetPart(("battle_resources", "battle_terrain"), (_battle_resource_checks,), beside=("data",)),
    "assets-backgrounds": AssetPart(("battle_backgrounds",), (_battle_background_checks,)),
}


def asset_data_smoke() -> list[str]:
    return _asset_part("assets-data")


def asset_faces_smoke() -> list[str]:
    return _asset_part("assets-faces")


def asset_tables_smoke() -> list[str]:
    return _asset_part("assets-tables")


def asset_battle_smoke() -> list[str]:
    return _asset_part("assets-battle")


def asset_backgrounds_smoke() -> list[str]:
    return _asset_part("assets-backgrounds")


def game_loop_real_scenario_run_smoke() -> list[str]:
    """The first scenario with a player: its header 0x0821C34C holds 189/11, 0x08062EA0 makes December 189 the player's first month."""
    problems: list[str] = []
    try:
        game = _played_game(0, 0, 1)
        problems.extend(_played_war_problems(game))
        if game["scenario"] != 0 or game["cities"] != 43 or game["roads"] != 156 or game["forces"] < 2:
            problems.append(f"the first scenario is not the one of the ROM: {game}")
        if game["months"] != 1 or game["date"] != [190, 1]:
            problems.append(f"after December 189 the date is {game['date']}")
    except Exception as exc:
        problems.append(f'GameLoop real-scenario run smoke failed: {exc}')
    return problems


def game_loop_real_scenario_manual_war_smoke() -> list[str]:
    """A player's own wars: launched with the 戦争 command, fought on the map under 委任, a city taken and entered."""
    problems: list[str] = []
    try:
        game = _played_game(2, 2, 2)
        problems.extend(_played_war_problems(game))
        if game["humans"] != [2]:
            problems.append(f"the human rulers are {game['humans']}")
        own_wars = [war for war in game["wars"] if war[1] == 2]
        own_battles = [row for row in game["battles"] if 2 in row[3]]
        if len(own_wars) < 2 or len(own_battles) != len(own_wars) or any(row[1] != "map" for row in own_battles):
            problems.append(f"the player's wars {own_wars} and battles {own_battles} do not match")
        taken = [row[2] for row in own_battles if row[7] == 2 and row[6] != 2]
        if not taken or any(game["owners"][city] != 2 for city in taken):
            problems.append(f"the player took {taken}, the records name the owners {[game['owners'][city] for city in taken]}")
    except Exception as exc:
        problems.append(f'GameLoop real-scenario manual war smoke failed: {type(exc).__name__}: {exc!r}')
    return problems


_SAVED_GAME_CHILD = r'''
import json
import pathlib
import tempfile
import zlib
import strategy_comparison as tool
from rotk_game.data import cartridge_save as save

state = tool._prepare_state(0, 0x1A2B3C4D)
tool.run_external_player_strategy(
    state, 6, scenario_id=0, difficulty="normal", history_mode="shijitsu", seed=0x1A2B3C4D, max_months=1,
)


def memory(row):
    # the word of 0x02013500 is compared by itself
    return {f"{address:08X}": f"{zlib.crc32(row.read(address, size)[4 * (address == 0x02013500):]):08X}" for _offset, address, size in save.SECTIONS}


with tempfile.TemporaryDirectory(prefix="rotk4_strict_save_") as folder:
    path = pathlib.Path(folder) / "chip.sav"
    save.insert(save.Cartridge(path))
    empty = save.has_main_08000660()
    failed = save.collect_08075214(state)
    save.insert(save.Cartridge(path))  # the chip of the next start holds what the file holds
    loaded = save.boot_state()
    found, code = save.has_main_08000660(), save.read_main_0800085c(loaded)
    save.restore_080755cc(loaded)
    save.insert(None)
print(json.dumps({
    "empty": empty, "failed": str(failed or ""), "found": found, "code": code,
    "date": [loaded.current_year, loaded.current_month], "human": [slot for slot in range(0x19) if loaded.gba_global_02013500_raw[0x1D + slot]],
    "saved": memory(state), "loaded": memory(loaded),
    "words": [int.from_bytes(row.gba_global_02013500_raw[:4], "little") for row in (state, loaded)],
}))
'''


def game_loop_save_resume_smoke() -> list[str]:
    """0x08075214 writes the running game on the cartridge, 0x0800085C and 0x080755CC give every table of it back to a new machine."""
    proc = _local_files.run_child([sys.executable, "-S", "-c", _SAVED_GAME_CHILD], 300, cwd=str(CHECKS))
    if proc.returncode != 0:
        return [f"save and load failed: {proc.stderr.strip()[-600:]}"]
    game = json.loads(proc.stdout.splitlines()[-1])
    problems: list[str] = []
    if game["empty"] or not game["found"] or game["failed"] or game["code"]:
        problems.append(f"the cartridge did not take the game: {game}")
    if game["date"] != [190, 1] or game["human"] != [6]:
        problems.append(f"the loaded game has the date {game['date']} and the players {game['human']}")
    other = sorted(address for address, crc in game["saved"].items() if game["loaded"][address] != crc)
    if other or len(game["saved"]) < 12:
        problems.append(f"tables that differ after the load: {other}")
    if game["words"][1] != game["words"][0] | 0x4020:
        problems.append(f"0x080755CC sets 0x20 and 0x4000 in the word of 0x02013500: {game['words']}")
    return problems


def rom_integrity_fixture_smoke() -> list[str]:
    problems: list[str] = []
    try:
        integrity = importlib.import_module('gba_rom_integrity')
        fixtures = integrity.iter_gba_rom_section_fixtures()
        if len(fixtures) < 8:
            problems.append('ROM integrity fixture set is unexpectedly small')
        surface = integrity.post_boundary_quality_surface(rom_available=True)
        if int(surface.get('remaining_boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('post-boundary quality surface does not match the current whole-ROM boundary ledger')
        if not bool(surface.get('rom_integrity_fixture_modeled')):
            problems.append('post-boundary quality surface missing ROM integrity fixture modeled flag')
        report = integrity.verify_gba_rom_integrity(strict_full_hash=True)
        problems.extend(report.left_out)
        if not bool(report.ok):
            problems.append(f'GBA ROM integrity fixture mismatch: {report.mismatches[:3]}')
        if not report.left_out:
            if int(report.matched_sections) != int(report.section_count):
                problems.append('GBA ROM integrity fixture did not match all sections')
            ident = report.identity
            if ident.title != integrity.GBA_EXPECTED_TITLE or ident.game_code != integrity.GBA_EXPECTED_GAME_CODE:
                problems.append('GBA ROM identity header mismatch')
            if ident.sha256_hex != integrity.GBA_EXPECTED_FULL_SHA256:
                problems.append('GBA ROM full SHA-256 mismatch')
        formatted = integrity.format_gba_rom_integrity_report(report)
        if 'GBA ROM integrity:' not in formatted:
            problems.append('GBA ROM integrity formatter missing prefix')
    except Exception as exc:
        problems.append(f'ROM integrity fixture smoke failed: {exc}')
    return problems


def quality_corpus_smoke() -> list[str]:
    problems: list[str] = []
    try:
        corpus_mod = importlib.import_module('gba_quality_corpus')
        corpus = corpus_mod.build_gba_quality_corpus()
        report = corpus_mod.verify_gba_quality_corpus(corpus)
        if not bool(report.ok):
            problems.append(f'quality corpus verification failed: {report.mismatches[:3]}')
        problems.extend(report.left_out)
        if not report.left_out:
            if int(report.matched_expected_count) != int(report.expected_count):
                problems.append('quality corpus did not match all ROM-backed golden entries')
            if int(report.entry_count) < int(report.expected_count) + 2:
                problems.append('quality corpus entry count too small')
        surface = corpus_mod.quality_corpus_surface()
        if not bool(surface.get('quality_corpus_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('quality corpus surface does not match the current whole-ROM boundary ledger')
        lines = corpus_mod.describe_gba_quality_corpus(report)
        if not lines or 'quality corpus' not in lines[0]:
            problems.append('quality corpus description missing header')
    except Exception as exc:
        problems.append(f'quality corpus smoke failed: {exc}')
    return problems



def scenario_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        scenario = importlib.import_module('gba_scenario_regression')
        manifest = scenario.build_gba_scenario_regression_manifest()
        report = scenario.verify_gba_scenario_regression(manifest)
        if not bool(report.ok):
            problems.append(f'scenario regression failed: {report.mismatches[:3]}')
        if int(report.matched_expected_count) != int(report.expected_count):
            problems.append('scenario regression did not match all tables of the ROM')
        if int(report.entry_count) != 12:
            problems.append(f'scenario regression entry count expected 12, got {report.entry_count}')
        surface = scenario.scenario_regression_surface()
        if not bool(surface.get('scenario_regression_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('scenario regression surface does not match the current whole-ROM boundary ledger')
        lines = scenario.describe_gba_scenario_regression(report, manifest)
        if not lines or 'scenario runtime regression' not in lines[0]:
            problems.append('scenario regression description missing header')
    except Exception as exc:
        problems.append(f'scenario regression smoke failed: {exc}')
    return problems


def battle_resource_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        battle_reg = importlib.import_module('gba_battle_resource_regression')
        manifest = battle_reg.build_gba_battle_resource_regression_manifest()
        report = battle_reg.verify_gba_battle_resource_regression(manifest)
        if not bool(report.ok):
            problems.append(f'battle resource regression failed: {report.mismatches[:3]}')
        problems.extend(report.left_out)
        if not report.left_out:
            if int(report.entry_count) != int(report.expected_entry_count) or int(report.entry_count) != 147:
                problems.append(f'battle resource regression entry count expected 147, got {report.entry_count}')
            if int(report.matched_aggregate_count) != int(report.expected_aggregate_count):
                problems.append('battle resource regression aggregate hashes did not all match')
            if int(report.compact_entry_count) != 51 or int(report.direct_entry_count) != 96:
                problems.append('battle resource regression family counts mismatch')
            if int(report.full_visual_count) != 131:
                problems.append(f'battle resource regression visual-full count expected 131, got {report.full_visual_count}')
        surface = battle_reg.battle_resource_regression_surface()
        if not bool(surface.get('battle_resource_regression_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('battle resource regression surface does not match the current whole-ROM boundary ledger')
        lines = battle_reg.describe_gba_battle_resource_regression(report)
        if not lines or 'battle resource regression' not in lines[0]:
            problems.append('battle resource regression description missing header')
    except Exception as exc:
        problems.append(f'battle resource regression smoke failed: {exc}')
    return problems

def static_data_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        static_reg = importlib.import_module('gba_static_data_regression')
        manifest = static_reg.build_gba_static_data_regression_manifest()
        report = static_reg.verify_gba_static_data_regression(manifest)
        if not bool(report.ok):
            problems.append(f'static data regression failed: {report.mismatches[:3]}')
        problems.extend(report.left_out)
        if not report.left_out:
            if int(report.entry_count) != 6:
                problems.append(f'static data regression entry count expected 6, got {report.entry_count}')
            if int(report.matched_expected_count) != int(report.expected_count) or int(report.expected_count) != 6:
                problems.append('static data regression hashes did not all match')
            entries = {str(e.get('name')): dict(e) for e in manifest.get('entries', ()) if isinstance(e, dict)}
            city_meta = dict(entries.get('static_city_table_decoded_json', {}).get('metadata', {}) or {})
            if int(city_meta.get('city_count', 0)) != 43 or int(city_meta.get('directed_neighbor_edges', 0)) != 156:
                problems.append(f'static city decoded summary mismatch: {city_meta}')
            profile_meta = dict(entries.get('static_profile_rom_bank_decoded_json', {}).get('metadata', {}) or {})
            if int(profile_meta.get('profile_count', 0)) != 462:
                problems.append(f'profile decoded count mismatch: {profile_meta}')
            header_meta = dict(entries.get('scenario_header_table_decoded_json', {}).get('metadata', {}) or {})
            if tuple(header_meta.get('years', ()) or ()) != (189, 194, 201, 208, 221, 235):
                problems.append(f'scenario header years mismatch: {header_meta}')
        surface = static_reg.static_data_regression_surface()
        if not bool(surface.get('static_data_regression_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('static data regression surface does not match the current whole-ROM boundary ledger')
        lines = static_reg.describe_gba_static_data_regression(report)
        if not lines or 'static data regression' not in lines[0]:
            problems.append('static data regression description missing header')
    except Exception as exc:
        problems.append(f'static data regression smoke failed: {exc}')
    return problems

def command_surface_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        command_reg = importlib.import_module('gba_command_surface_regression')
        manifest = command_reg.build_gba_command_surface_regression_manifest()
        report = command_reg.verify_gba_command_surface_regression(manifest)
        if not bool(report.ok):
            problems.append(f'command surface regression failed: {report.mismatches[:3]}')
        problems.extend(report.left_out)
        if not report.left_out:
            if int(report.entry_count) != 28:
                problems.append(f'command surface regression entry count expected 28, got {report.entry_count}')
            if int(report.matched_expected_count) != int(report.expected_count) or int(report.expected_count) != 28:
                problems.append('command surface regression hashes did not all match')
            entries = {str(e.get('name')): dict(e) for e in manifest.get('entries', ()) if isinstance(e, dict)}
            military = dict(entries.get('command_surface_military_handler_table_decoded_json', {}).get('metadata', {}) or {}).get('decoded', {})
            if int(dict(military).get('target_count', 0)) != 7 or not bool(dict(military).get('expected_targets_match', False)):
                problems.append(f'military handler decoded summary mismatch: {military}')
            top = dict(entries.get('command_surface_battle_top_ptr_table_decoded_json', {}).get('metadata', {}) or {}).get('decoded', {})
            if int(dict(top).get('target_count', 0)) != 11 or not bool(dict(top).get('expected_targets_match', False)):
                problems.append(f'battle top command pointer summary mismatch: {top}')
            strat = dict(entries.get('command_surface_battle_stratagem_command_id_table_decoded_json', {}).get('metadata', {}) or {}).get('decoded', {})
            if tuple(dict(strat).get('values', ()) or ())[:9] != tuple(range(0x0B, 0x14)):
                problems.append(f'battle stratagem command-id table mismatch: {strat}')
        surface = command_reg.command_surface_regression_surface()
        if not bool(surface.get('command_surface_regression_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('command surface regression surface does not match the current whole-ROM boundary ledger')
        lines = command_reg.describe_gba_command_surface_regression(report)
        if not lines or 'command surface regression' not in lines[0]:
            problems.append('command surface regression description missing header')
    except Exception as exc:
        problems.append(f'command surface regression smoke failed: {exc}')
    return problems

def source_entrypoint_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        source_reg = importlib.import_module('gba_source_entrypoint_regression')
        surface = source_reg.source_entrypoint_regression_surface()
        if not bool(surface.get('source_only_import_entrypoint_matrix_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('source-only entrypoint regression surface does not match the current whole-ROM boundary ledger')
        if len(source_reg.EXPECTED_SOURCE_ENTRYPOINT_HASHES) != 5:
            problems.append('source-only entrypoint expected-hash matrix count drifted')
        manifest = source_reg.build_gba_source_entrypoint_regression_manifest(ROOT)
        report = source_reg.verify_gba_source_entrypoint_regression(manifest)
        if not bool(report.ok):
            problems.append(f'source-only entrypoint regression failed: {report.mismatches[:3]}')
        if int(report.script_count) != len(list(ROOT.glob('[!_]*.py'))):
            problems.append(f'source-only script count mismatch: {report.script_count}')
        if int(report.py_compile_ok_count) != int(report.script_count) + int(report.runtime_file_count):
            problems.append('source-only py_compile matrix has failures')
        if int(report.flat_import_ok_count) != int(report.script_count):
            problems.append('source-only flat import matrix has failures')
        if int(report.package_import_ok_count) != int(report.runtime_module_count):
            problems.append('source-only package import matrix has failures')
        if int(report.entrypoint_ok_count) != int(report.expected_entrypoint_count):
            problems.append('source-only entrypoint matrix has failures')
        entries = {str(e.get('name')): dict(e) for e in manifest.get('entries', ()) if isinstance(e, dict)}
        for expected_name in source_reg.EXPECTED_SOURCE_ENTRYPOINT_HASHES:
            if expected_name not in entries:
                problems.append(f'source-only regression missing matrix entry {expected_name}')
    except Exception as exc:
        problems.append(f'source-only entrypoint regression smoke failed: {exc}')
    return problems

def text_message_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        text_reg = importlib.import_module('gba_text_message_regression')
        manifest = text_reg.build_gba_text_message_regression_manifest()
        report = text_reg.verify_gba_text_message_regression(manifest)
        if not bool(report.ok):
            problems.append(f'text/message/font regression failed: {report.mismatches[:3]}')
        problems.extend(report.left_out)
        if not report.left_out:
            if int(report.entry_count) != len(text_reg.EXPECTED_TEXT_MESSAGE_HASHES):
                problems.append('text/message/font regression entry count does not match golden hash count')
            if int(report.matched_expected_count) != int(report.expected_count):
                problems.append('text/message/font regression hashes did not all match')
            entries = {str(e.get('name')): dict(e) for e in manifest.get('entries', ()) if isinstance(e, dict)}
            for expected_name in text_reg.EXPECTED_TEXT_MESSAGE_HASHES:
                if expected_name not in entries:
                    problems.append(f'text/message/font regression missing entry {expected_name}')
        surface = text_reg.text_message_regression_surface()
        if not bool(surface.get('text_message_font_regression_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('text/message/font regression surface does not match the current whole-ROM boundary ledger')
        if int(surface.get('text_string_window_count', 0)) < 10 or int(surface.get('code_window_count', 0)) < 4:
            problems.append('text/message/font regression surface has too few locked windows')
        lines = text_reg.describe_gba_text_message_regression(report)
        if not lines or 'text/message/font regression' not in lines[0]:
            problems.append('text/message/font regression description missing header')
    except Exception as exc:
        problems.append(f'text/message/font regression smoke failed: {exc}')
    return problems


def battle_ai_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        import json as _json
        code = (
            "import json, gba_battle_ai_regression as b; "
            "m=b.build_gba_battle_ai_regression_manifest(); "
            "r=b.verify_gba_battle_ai_regression(m); "
            "print(json.dumps({'report': r.as_dict(), 'entries': [e.get('name') for e in m.get('entries', ())], "
            "'surface': b.battle_ai_regression_surface(), 'lines': b.describe_gba_battle_ai_regression(r)}, sort_keys=True))"
        )
        proc = _local_files.run_child([sys.executable, "-S", "-c", code], 60, cwd=str(ROOT))
        if proc.returncode != 0:
            problems.append(f"battle AI tactical scenario regression subprocess failed: {proc.stderr.strip() or proc.stdout.strip()}")
            return problems
        payload_line = next((line for line in reversed(proc.stdout.splitlines()) if line.strip()), "")
        data = _json.loads(payload_line)
        report = dict(data.get("report", {}) or {})
        if not bool(report.get("ok", False)):
            problems.append(f"battle AI tactical scenario regression failed: {tuple(report.get('mismatches', ()) or ())[:3]}")
        if int(report.get("command_case_count", 0)) < 10:
            problems.append(f"battle AI tactical scenario case count too low: {report.get('command_case_count')}")
        if int(report.get("ok_command_case_count", 0)) < 9:
            problems.append(f"battle AI tactical scenario ok case count too low: {report.get('ok_command_case_count')}")
        if int(report.get("scene_action_count", 0)) < 20 or int(report.get("scene_attack_count", 0)) < 1:
            problems.append(f"battle AI scene loop too small: actions={report.get('scene_action_count')} attacks={report.get('scene_attack_count')}")
        if int(report.get("matched_expected_count", -1)) != int(report.get("expected_count", -2)):
            problems.append('battle AI tactical scenario hashes did not all match')
        entries = {str(v) for v in list(data.get("entries", []) or [])}
        if len(entries) != int(report.get("expected_count", 0)):
            problems.append(f"battle AI tactical scenario entry count mismatch: entries={len(entries)} expected={report.get('expected_count')}")
        surface = dict(data.get("surface", {}) or {})
        if not bool(surface.get('battle_ai_tactical_scenario_corpus_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('battle AI tactical scenario surface does not match the current whole-ROM boundary ledger')
        if bool(surface.get('native_battle_ai_tactical_corpus_pending', True)):
            problems.append('battle AI tactical scenario surface reports native_battle_ai_tactical_corpus_pending')
        lines = list(data.get("lines", []) or [])
        if not lines or 'battle AI tactical scenario regression' not in lines[0]:
            problems.append('battle AI tactical scenario description missing header')
    except Exception as exc:
        problems.append(f'battle AI tactical scenario regression smoke failed: {exc}')
    return problems


def _own_process(script: str) -> list[str]:
    """The faults of a script of this folder that runs in a process of its own, and the parts that it left out."""
    proc = _local_files.run_child([sys.executable, "-B", "-S", script], 600, cwd=str(ROOT))
    name, lines = script.removesuffix(".py"), proc.stdout.splitlines()
    problems = [line for line in lines if line.startswith(f"{name}: failed: ")]
    if proc.returncode not in (_local_files.EXIT_OK, _local_files.EXIT_LEFT_OUT) or not lines or not lines[-1].startswith(f"{name}: "):
        problems.append(f"{script} ended with {proc.returncode}: {(proc.stderr.strip().splitlines() or lines or ['no words'])[-1]}")
    return [*problems, *_local_files.left_out_by_child(proc.stdout)]


def performance_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        perf = importlib.import_module('gba_performance_regression')
        problems.extend(_own_process("gba_performance_regression.py"))  # the timed probes
        manifest = perf.build_gba_performance_regression_manifest(ROOT, run_probes=False)
        report = perf.verify_gba_performance_regression(manifest)
        if not bool(report.ok):
            problems.append(f'performance/timeout regression failed: {report.mismatches[:3]}')
        if int(report.entry_count) != len(perf.EXPECTED_PERFORMANCE_SOURCE_HASHES):
            problems.append(f'performance regression entry count mismatch: {report.entry_count}')
        if int(report.matched_expected_count) != int(report.expected_count):
            problems.append('performance regression source hashes did not all match')
        if int(report.probe_count) != len(perf.PERFORMANCE_PROBE_BUDGETS):
            problems.append(f'performance probe budget count mismatch: {report.probe_count}')
        if int(report.probe_ok_count) != int(report.probe_count):
            problems.append('performance schema-only probe rows did not all report ok')
        surface = perf.performance_regression_surface()
        if not bool(surface.get('performance_timeout_regression_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('performance regression surface does not match the current whole-ROM boundary ledger')
        if bool(surface.get('native_performance_timeout_pending', True)):
            problems.append('performance regression surface reports native_performance_timeout_pending')
        lines = perf.describe_gba_performance_regression(report)
        if not lines or 'performance/timeout regression' not in lines[0]:
            problems.append('performance regression description missing header')
    except Exception as exc:
        problems.append(f'performance regression smoke failed: {exc}')
    return problems


def package_manifest_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        pkg = importlib.import_module('gba_package_manifest_regression')
        manifest = pkg.build_gba_package_manifest_regression_manifest(ROOT)
        report = pkg.verify_gba_package_manifest_regression(manifest)
        if not bool(report.ok):
            problems.append(f'package reproducibility regression failed: {report.mismatches[:3]}')
        if int(report.script_count) < 38:
            problems.append(f'package script count unexpectedly small: {report.script_count}')
        if int(report.entry_count) < 7:
            problems.append(f'package manifest entry count unexpectedly small: {report.entry_count}')
        if int(report.matched_expected_count) != int(report.expected_count):
            problems.append('package manifest static hashes did not all match')
        if int(report.deterministic_zip_size) <= 0 or not str(report.deterministic_zip_sha256):
            problems.append('package deterministic scripts zip digest missing')
        surface = pkg.package_manifest_regression_surface()
        if not bool(surface.get('package_reproducibility_manifest_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('package manifest surface does not match the current whole-ROM boundary ledger')
        if bool(surface.get('native_package_manifest_pending', True)):
            problems.append('package manifest surface reports native_package_manifest_pending')
        lines = pkg.describe_gba_package_manifest_regression(report)
        if not lines or 'package reproducibility regression' not in lines[0]:
            problems.append('package manifest description missing header')
    except Exception as exc:
        problems.append(f'package manifest regression smoke failed: {exc}')
    return problems

def manual_parity_regression_smoke() -> list[str]:
    problems: list[str] = []
    try:
        manual = importlib.import_module('gba_manual_parity_regression')
        manifest = manual.build_gba_manual_parity_regression_manifest(ROOT)
        report = manual.verify_gba_manual_parity_regression(manifest)
        if not bool(report.ok):
            problems.append(f'manual parity matrix regression failed: {report.mismatches[:3]}')
        if int(report.row_count) < 30:
            problems.append(f'manual parity row count unexpectedly small: {report.row_count}')
        if int(report.manual_reference_count) < 4:
            problems.append(f'manual reference count unexpectedly small: {report.manual_reference_count}')
        if int(report.feature_group_count) < 10:
            problems.append(f'manual feature group count unexpectedly small: {report.feature_group_count}')
        if int(report.fixture_link_count) < 10:
            problems.append(f'manual fixture link count unexpectedly small: {report.fixture_link_count}')
        if int(report.missing_token_count) != 0:
            problems.append(f'manual parity source tokens missing: {report.missing_token_count}')
        if int(report.matched_expected_count) != int(report.expected_count):
            problems.append('manual parity matrix hashes did not all match')
        surface = manual.manual_parity_regression_surface()
        if not bool(surface.get('manual_parity_matrix_modeled', False)) or int(surface.get('boundary_count', -1)) != current_remaining_boundary_count():
            problems.append('manual parity surface does not match the current whole-ROM boundary ledger')
        if bool(surface.get('native_manual_parity_pending', True)):
            problems.append('manual parity surface reports native_manual_parity_pending')
        lines = manual.describe_gba_manual_parity_regression(report)
        if not lines or 'manual parity matrix regression' not in lines[0]:
            problems.append('manual parity description missing header')
    except Exception as exc:
        problems.append(f'manual parity regression smoke failed: {exc}')
    return problems


GROUPS: dict[str, tuple[tuple[Callable[[], list[str]], str], ...]] = {
    "game": (
        (scan_for_forbidden_tokens, "no forbidden old-schema tokens in the scripts of this folder"),
        (record_field_check, "canonical fields of City, Force, Officer and GameState on the one memory"),
        (record_offset_smoke, "records of a city, a ruler and a person by offset"),
        (state_table_document_smoke, "the table of the state in docs/ARCHITECTURE.md"),
        (state_copy_smoke, "copy, deepcopy and pickle of a state with a battle"),
        (last_city_war_smoke, "war for a ruler's last city: launch 0x08093388, battle and settlement 0x0807F1A4"),
        (game_loop_autorun_smoke, "new game without a player, four months of computer rulers and their wars"),
        (game_loop_player_selection_smoke, "new game ruler selection and human byte 0x0201351D"),
        (scenario_data_surface_smoke, "scenario, profile and city names of the ROM"),
        (game_loop_real_scenario_run_smoke, "new game of the first scenario, one month with a player"),
        (game_loop_real_scenario_manual_war_smoke, "new game with the player's own wars on the map"),
        (game_loop_save_resume_smoke, "save on the cartridge and load into a new machine"),
    ),
    "regressions": (
        (rom_integrity_fixture_smoke, "ROM integrity fixture"),
        (quality_corpus_smoke, "quality corpus golden hashes"),
        (scenario_regression_smoke, "tables of the six scenarios"),
        (battle_resource_regression_smoke, "all-battle-map resource regression fixtures"),
        (static_data_regression_smoke, "static profile, city and scenario-header regression fixtures"),
        (command_surface_regression_smoke, "command-surface dispatch table regression fixtures"),
        (text_message_regression_smoke, "text, message and font regression fixtures"),
        (battle_ai_regression_smoke, "battle AI tactical scenario corpus"),
        (package_manifest_regression_smoke, "package reproducibility manifest"),
        (manual_parity_regression_smoke, "manual parity matrix"),
    ),
    "sources": ((source_entrypoint_regression_smoke, "every script compiled, imported and started without ROM and asset pack"),),
    "performance": ((performance_regression_smoke, "performance and timeout budgets"),),
    "assets-data": ((asset_data_smoke, "asset extraction and readers: data, texts, font, audio, city pages"),),
    "assets-faces": ((asset_faces_smoke, "asset extraction and readers: faces"),),
    "assets-tables": ((asset_tables_smoke, "asset extraction: display tables, pointer tables, palettes, direct loads"),),
    "assets-battle": ((asset_battle_smoke, "asset extraction and readers: battle resources and terrain"),),
    "assets-backgrounds": ((asset_backgrounds_smoke, "asset extraction: battle backgrounds and terrain layers"),),
}


def group_faults() -> list[str]:
    """Every part of this file is in one group, every family of the asset pack in one part, every check of an asset part is used once."""
    own = {name: value for name, value in globals().items() if callable(value) and getattr(value, "__module__", "") == __name__}
    parts = {name for name in own if name.endswith(("_smoke", "_field_check")) or name.startswith("scan_for_")}
    rows = (
        ("the part", parts, [part.__name__ for group in GROUPS.values() for part, _words in group]),
        ("the asset part", set(ASSET_PARTS), [name for name in GROUPS if name.startswith("assets-")]),
        ("the asset family", set(EXPECTED_ASSET_FAMILIES), [family for part in ASSET_PARTS.values() for family in part.families]),
        ("the asset family", set(EXPECTED_ASSET_FAMILIES), list(importlib.import_module("gba_extract_assets").ASSET_FAMILIES)),
        ("the asset check", {name for name in own if name.endswith("_checks")}, [check.__name__ for part in ASSET_PARTS.values() for check in part.checks]),
    )
    return [
        f"{what} {name} stands {Counter(named)[name]} times in the groups"
        for what, wanted, named in rows for name in sorted(wanted | set(named)) if Counter(named)[name] != 1 or name not in wanted
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One run over the game, its data and the tools of this folder.")
    parser.add_argument("--list", action="store_true", help="name the groups and their parts, run nothing")
    parser.add_argument("--group", action="append", choices=tuple(GROUPS), help="run this group only; may be given again")
    args = parser.parse_args(argv)
    if args.list:
        for group, parts in GROUPS.items():
            for part, words in parts:
                print(f"{group}: {part.__name__}: {words}")
        return _local_files.finish("gba_strict_verify", f"{len(GROUPS)} groups named, no part was run", (), group_faults())
    names = [name for name in GROUPS if name in (args.group or GROUPS)]
    faults, left, good = group_faults(), [], 0
    for name in names:
        for part, words in GROUPS[name]:
            began = time.monotonic()
            try:
                problems = part()
            except Exception as error:
                problems = [f"{part.__name__}: {_local_files.fault_of(error)}"]
            missing = [line for line in problems if isinstance(line, _local_files.LeftOut)]
            failed = [line for line in problems if not isinstance(line, _local_files.LeftOut)]
            left += missing
            faults += failed
            good += not problems
            print(f"{name}: {words}: {'FAILED' if failed else 'LEFT OUT' if missing else 'OK'} ({time.monotonic() - began:.0f} s)", flush=True)
    return _local_files.finish("gba_strict_verify", f"{good} of {sum(len(GROUPS[name]) for name in names)} parts of the groups {', '.join(names)}", left, faults)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_strict_verify", main))
