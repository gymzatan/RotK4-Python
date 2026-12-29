"""Battle-AI tactical scenario corpus.

The corpus covers:
- the player's walk, on a small battle in memory like the commands that follow;
- local attack / target chooser;
- ranged, catapult, cooperative assault, direct assault and duel command paths;
- fire-arrow / fire-stratagem / taunt / confusion command paths; and
- two whole wars of a scenario, launched and fought as the game does it.

Every case is held against what the ROM's own functions leave in memory from the
same state (``BATTLE_AI_ROM_RUNS``, ``BATTLE_AI_ROM_SCENES``).  The battle reads
its sentences from the ROM and the wars their scenario from ``game_data``.
"""

from __future__ import annotations

import gba_local_files as _local_files
from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
from zlib import crc32
import json
import os
import sys

# The runtime's battle modules import each other through the package of run_game.py.
_RUNTIME = Path(__file__).resolve().parent / "rom_free_csv_runtime"
sys.path.insert(0, str(_RUNTIME))
import run_game as _run_game

os.environ[_run_game._assets.GBA_ASSET_DIR_ENV] = str(_run_game._resolve_asset_dir(None))
_run_game._install_package_shell()
from rotk_game.data import structures
from rotk_game.data.structures import GameState, BattleState
from rotk_game.game import commands as _commands
from rotk_game.game import army_editor as _army_editor
from rotk_game.data import battle_contact as _contact
from rotk_game.data import battle_init as _init
from rotk_game.data import battle_loop as _loop
from rotk_game.data import battle_orders as _orders
from rotk_game.data import battle_player as _player
from rotk_game.data import battle_scene as _scene
from rotk_game.data.battle_records import NOBODY, cell_0805a780, men_0805acf8, steady_enemies_0804d724
from rotk_game.data import scenario_data as _scenario_data
from rotk_game.data.rom_rng import rng as _rng
from rotk_game.game import war_command as _war_command
import battle_gameplay_audit as _audit

BATTLE_AI_REGRESSION_VERSION = 1
BATTLE_AI_STAGE_NAME = "post_boundary_battle_ai_tactical_scenario_corpus_v1"
BATTLE_AI_QUALITY_PLAN_ITEM = "Q09"
# What the ROM's own function changes in the memory of each command case (battle_gameplay_audit._memory_changes): its address
# and the bytes.  They were written down from an emulated machine that started from the same memory.  The ground that
# 0x08046C14 draws over the three layers of the map is left out.
BATTLE_AI_ROM_RUNS: dict[str, tuple[int, str]] = {
    "movement_selected_step": (0x0803090C, "b1+0A=03 b1+16=00 b1+1A=A9 battle_work+6A=FFFF0100 seed+00=78C9E295"),
    "local_attack_adjacent": (0x0802F7B4, "b1+07=02 b1+12=00 b1+16=00 b1+1A=A8 b2+12=9A09 seed+00=3A12FE60"),
    "ranged_xbow_distance": (0x0802A538, "b1+07=03 b1+16=00 b1+1A=AA b2+12=15 seed+00=6FF7C275"),
    "catapult_bombard": (0x0802B620, "b1+07=03 b1+16=00 b1+1A=AE b2+12=3409 seed+00=0AAC1FB7"),
    "cooperative_issei": (
        0x08029BD4,
        "b1+07=01 b1+12=5A b1+16=00 b1+1A=A8 b2+12=8508 b3+07=03 b3+12=3E b3+16=00 b3+1A=88 b4+07=03 b4+12=F306 b4+16=00 b4+1A=88 "
        "seed+00=C4608142",
    ),
    "direct_assault": (0x0802975C, "b1+07=01 b1+12=4F0A b1+16=00 b1+1A=A9 b2+12=5708 seed+00=86595101"),
    "duel_resolver": (0x08046C14, "b1+07=05 b1+15=57 b1+17=01 b2+07=05 b2+15=57 b2+17=01 seed+00=587AF78E"),
    "fire_arrow_naval": (0x0802A8F0, "b1+07=01 b1+16=00 b1+18=04 b1+1A=AA b2+12=F409 seed+00=59148F3D"),
    "fire_stratagem_cell": (0x08054F10, "b1+07=01 b1+16=00 b1+1A=A8 seed+00=C679E142"),
    "taunt_morale": (0x08032A54, "b1+07=01 b1+16=00 b1+1A=A8 b2+01=FF b2+09=FE seed+00=C5A3EAEE"),
    "confusion_status": (0x08053094, "b1+07=01 b1+16=00 b1+1A=A8 seed+00=98AE26C8"),
}

# Scenario, city that attacks, city attacked, seed 0x020111BC: the day of the end, the winner, the result byte 0x0200F456 and
# the CRC-32 of _records after 0x0807F1A4, all from the ROM.
BATTLE_AI_ROM_SCENES: dict[tuple[int, int, int, int], tuple[int, int, int, str]] = {
    (5, 41, 27, 0xBA2007): (17, 1, 2, "898364EB"),
    (1, 8, 17, 0xBA2002): (16, 0, 2, "DCAC004E"),
}
BATTLE_AI_SCENE_WARS = tuple(BATTLE_AI_ROM_SCENES)

# Size and SHA-256 of the lists below, so that the callers of this corpus see a change without the whole lists.
EXPECTED_BATTLE_AI_HASHES: dict[str, tuple[int, str]] = {
    "battle_ai_scenario_matrix_json": (314, "70e0dcbe9aeadd335cf1234132900a652b2e3988afcb75f7746cf738bd951b1a"),
    "battle_ai_scene_loop_json": (14966, "4288ec1e9d0b19dd865f9fdc78111d06a3d5ac9d1a1e30e34ce31a2bd7df104a"),
    "battle_ai_tactical_trace_json": (1650, "11ef76bcb8e0f3aa1ee091031c27717c4d97e692b966710367532baae2c7202b"),
}


@dataclass(frozen=True)
class GbaBattleAiRegressionReport:
    ok: bool
    version: int
    stage_name: str
    scenario_count: int
    command_case_count: int
    ok_command_case_count: int
    scene_action_count: int
    scene_attack_count: int
    entry_count: int
    matched_expected_count: int
    expected_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    manifest_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# JSON / hash helpers
# ---------------------------------------------------------------------------


def _json_safe(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"__bytes__": value.hex()}
    if isinstance(value, bytearray):
        return {"__bytes__": bytes(value).hex()}
    if isinstance(value, memoryview):
        return {"__bytes__": value.tobytes().hex()}
    if hasattr(value, "as_dict") and callable(getattr(value, "as_dict")):
        return _json_safe(value.as_dict())
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _stable_json_bytes(value: Any) -> bytes:
    return json.dumps(_json_safe(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _entry(name: str, kind: str, payload: bytes | bytearray | memoryview | Mapping[str, Any] | Sequence[Any], **metadata: Any) -> dict[str, Any]:
    raw = bytes(payload) if isinstance(payload, (bytes, bytearray, memoryview)) else _stable_json_bytes(payload)
    return {
        "name": str(name),
        "kind": str(kind),
        "size": len(raw),
        "sha256_hex": sha256(raw).hexdigest(),
        "metadata": _json_safe(dict(metadata)),
    }


# ---------------------------------------------------------------------------
# A small battle in memory
# ---------------------------------------------------------------------------

# The skill bits of runtime-A +0x0C that 0x0804D9EC reads.
FIRE, CONFUSION, TAUNT = 1 << 16, 1 << 21, 1 << 25


@dataclass(frozen=True)
class _Unit:
    """One officer who leads a unit alone; side 0 stands in mode 0, side 1 in mode 3."""

    number: int
    side: int
    x: int
    y: int
    kind: int
    men: int
    name: str
    leadership: int
    martial: int
    intelligence: int = 76
    charm: int = 70
    skills: int = 0

    @property
    def mode(self) -> int:
        return 3 * self.side

    @property
    def fire_arrows(self) -> int:
        return 5 if self.kind in (2, 3, 4) or self.skills & FIRE else 0


def _half(value: int) -> bytes:
    return (value & 0xFFFF).to_bytes(2, "little")


def _record_a(unit: _Unit) -> bytes:
    """``0x02013A88``: +8 loyalty, +9 the city, +0x0A the force, +0x0C skills, +0x12 the person of his own in ``0x02019A74``."""
    raw = bytearray(0x14)
    raw[0:2], raw[0x08], raw[0x09], raw[0x0A] = _half(NOBODY), 100, unit.side, unit.side
    raw[0x0C:0x10] = unit.skills.to_bytes(4, "little")
    raw[0x12:0x14] = _half(structures.FIRST_CUSTOM_PROFILE + unit.number - 1)
    return bytes(raw)


def _record_b(unit: _Unit, after: int, first: bool) -> bytes:
    """``0x020159C8``: the place, the ring, the men, morale 82, training 84, readiness 9, the kind, the mode and the mark of a commander."""
    raw = bytearray(0x1C)
    raw[0x03] = raw[0x05] = raw[0x09] = 0xFF
    raw[0x0A:0x0C] = bytes((unit.x, unit.y))
    raw[0x0C:0x14] = _half(after) + _half(NOBODY) + _half(unit.number) + _half(unit.men)
    raw[0x14:0x19] = bytes((82, 84, 9, 0, unit.fire_arrows))
    raw[0x1A:0x1C] = _half(unit.kind | 8 | (0x20 if first else 0) | unit.mode + 1 << 8)
    return bytes(raw)


def _profile(unit: _Unit) -> bytes:
    """The row ``0x24`` of an officer; the five abilities stand from +0x1E on."""
    return bytes(0x1E) + bytes((unit.leadership, unit.martial, unit.intelligence, 55, unit.charm)) + bytes(1)


def _small_battle(*units: _Unit, castle: int = 0) -> GameState:
    """A battle in the memory after power on: two cities, two forces that nobody plays, and the units; the first one is selected (``0x0200FA3C``)."""
    state = _scenario_data.power_on_0800020c()
    sides = [[unit for unit in units if unit.side == side] for side in (0, 1)]
    empty_a, empty_b = bytearray(0x14), bytearray(0x1C)
    empty_a[0:2] = empty_a[0x12:0x14] = _half(NOBODY)
    empty_b[0x03] = empty_b[0x05] = empty_b[0x09] = 0xFF
    for at in (0x0C, 0x0E, 0x12, 0x1A):
        empty_b[at:at + 2] = _half(NOBODY)
    state.gba_officer_runtime_a_table_raw, state.gba_officer_runtime_b_table_raw = empty_a * 400, empty_b * 400
    for side in sides:
        for unit, after in zip(side, (*(unit.number for unit in side[1:]), NOBODY)):
            state.write(structures.OFFICERS_A_02013A88 + (unit.number - 1) * 0x14, _record_a(unit))
            state.write(structures.OFFICERS_B_020159C8 + (unit.number - 1) * 0x1C, _record_b(unit, after, unit is side[0]))
            state.write(structures.CUSTOM_PROFILES_02019A74 + (unit.number - 1) * 0x24, _profile(unit))
    for number in range(25):
        state.get_force(number).gba_runtime_raw_record = _half(sides[number][0].number if number < 2 else NOBODY) + bytes(0x36)
    for number in range(2):
        city = state.get_city(number)
        city.force_id, city.toboku, city.sanzoku = number, 84, 82
    state.gba_work_0201bb07_raw, state.gba_work_0201bb17_raw = bytes(range(16)), bytes(range(8))  # 0x0808937C, a historical game
    state.write(0x0201345C, _half(189))  # the year from which 0x08008A30 counts the ages

    battle = state.battle = BattleState(state)
    battle.terrain_low_layer = battle.terrain_raw_layer = bytes([1]) * 220
    city_work = bytearray(0x64)
    city_work[0:12] = b"".join(_half(next((unit.number for unit in units if unit.mode == mode), NOBODY)) for mode in range(6))
    city_work[0x10] = castle
    city_work[0x1E:0x2A] = b"\xff" * 12
    city_work[0x32:0x34] = b"\xff\xff"
    battle.gba_current_city_work_raw = bytes(city_work)
    battle_work = bytearray(0x1F8)
    battle_work[0:8] = _half(1) + bytes((0, 0, 2, 0xFF, 0xFF, 1))  # day 1, mode 0, wind 0 of strength 2, no result, city 1
    battle_work[0x0A:0x16] = b"".join(_half(sides[mode // 3][0].number if mode % 3 == 0 else NOBODY) for mode in range(6))
    battle_work[0x16:0x1CE] = b"\xff" * 440
    for unit in units:
        at = 0x16 + 2 * (20 * unit.y + unit.x)
        battle_work[at:at + 2] = _half(unit.number)
    battle_work[0x1D8:0x1DA] = _half(NOBODY)
    battle.gba_current_battle_work_raw = bytes(battle_work)
    battle.current_selected_officer_id = units[0].number
    for unit in units:
        _init.enter_picture_080bb178(state, unit.number)
        _init.light_080bb660(state, unit.number)
    _init.sum_lights_080bb7c8(state)
    return state


def _adjacent_state(*, kind: int = 0, skills: int = 0) -> GameState:
    return _small_battle(
        _Unit(1, 0, 2, 2, kind, 3200, "攻将", 92, 86, 82, skills=skills),
        _Unit(2, 1, 3, 2, 0, 2600, "守将", 76, 74, 66),
    )


def _ranged_state(*, kind: int, target_x: int, skills: int = 0, castle: int = 0) -> GameState:
    return _small_battle(
        _Unit(1, 0, 2, 2, kind, 3200, "射手", 88, 80, 74, skills=skills),
        _Unit(2, 1, target_x, 2, 0, 2600, "目標", 76, 74, 66),
        castle=castle,
    )


def _cooperative_state() -> GameState:
    return _small_battle(
        _Unit(1, 0, 2, 2, 0, 3200, "主攻", 94, 86),
        _Unit(3, 0, 3, 1, 0, 1900, "副攻一", 82, 77),
        _Unit(4, 0, 4, 2, 0, 1800, "副攻二", 80, 76),
        _Unit(2, 1, 3, 2, 0, 2600, "被囲", 74, 70),
        castle=1,
    )


def _fire_state() -> GameState:
    return _small_battle(
        _Unit(1, 0, 2, 2, 0, 3200, "火計", 88, 72, 92, skills=FIRE),
        _Unit(2, 1, 3, 2, 0, 2600, "火目標", 74, 70, 62),
    )


def _movement_state() -> GameState:
    return _small_battle(
        _Unit(1, 0, 2, 2, 1, 3200, "移動騎", 90, 84, 70),
        _Unit(2, 1, 4, 2, 0, 2600, "接触守", 74, 70, 62),
    )


def _walk_beside_the_enemy(state: GameState) -> None:
    """The player walks with ``0x0803090C``; ``攻撃しますか？`` at ``0x08030D9A`` or ``0x08030EA0`` is answered with no."""
    def no(detail: Mapping[str, Any]) -> int:
        if int(detail["stop_addr"]) not in (0x08030D9A, 0x08030EA0):
            raise ValueError(f"0x{int(detail['stop_addr']):08X} asks as well: {dict(detail)}")
        return 0

    with _commands.gba_player_console(no):
        _player.move_0803090c(state, 3, 2)


def _strike_the_neighbour(state: GameState) -> None:
    """``0x0802F7B4`` gets the list of ``0x0804D724``, which is shuffled."""
    _contact.local_attack_0802f7b4(state, 1, steady_enemies_0804d724(state, 1, True))


def _attack_together(state: GameState) -> None:
    """``0x08026944`` counts the helpers with ``0x08029784``, a shuffle, before ``0x08029BD4`` counts them again."""
    _contact.gba_battle_cooperative_helper_list(state, 1, 2)
    _contact.gba_battle_cooperative_handler_08029bd4(state, 1, 2)


def _build_scenario(scenario_id: int) -> GameState:
    """The memory the battles of the ROM were recorded with: message speed 0x02013504 = 0 (the wait 0x0807F768 draws with it), no emperor of 0x08086C8C."""
    crown, _commands.gba_crown_emperors_08086c8c = _commands.gba_crown_emperors_08086c8c, lambda state: None
    try:
        state = _scenario_data.build_scenario(scenario_id)
    finally:
        _commands.gba_crown_emperors_08086c8c = crown
    state.write(0x02013504, b"\0")
    return state


def _scene_loop_state(war: tuple[int, int, int, int]) -> GameState:
    """A war of the first month at ``0x0807F1A4``: ``0x08093388`` has launched it and nobody is played by a human."""
    scenario_id, source_id, target_id, seed = war
    state = _build_scenario(scenario_id)
    state.gba_rng_seed_word_020111bc = seed
    source = state.get_city(source_id)
    # 0x0201069C and 0x0201069E: the force whose turn it is and its ruler.
    state.gba_strategic_com_current_force_byte_0201069c = source.force_id
    state.gba_global_0201069e = _commands.gba_force_valid_word_080609b0(state, source.force_id)
    officers = [state.get_officer(number) for number in sorted(source.stationed_officers)[:5]]
    share = min(120, source.draft_pool // len(officers))  # hundreds of soldiers
    packet = bytearray(_commands.gba_war_packet_build_080971f4(state, source_id, 3, 10, 5))  # its rows as 0x080B8E10 leaves them: one officer with foot soldiers each
    for row, officer in enumerate(officers):
        packet[0x04 + row * 6:0x06 + row * 6] = officer.id.to_bytes(2, "little")
        packet[0x28 + row * 2:0x2A + row * 2] = share.to_bytes(2, "little")
    packet[0x32:0x34] = (int.from_bytes(packet[0x32:0x34], "little") - share * len(officers)).to_bytes(2, "little")
    state.gba_war_packet_020220e8_raw = bytes(packet)
    with _commands.gba_player_console(lambda detail: 0):
        leader = _army_editor.subject_080b822c(state)
    with _rng.follow(state):
        _war_command.launch_08093388(state, source_id, target_id, bytes(packet), leader, 0, 300, 0, 0, 0)
    return state


# ---------------------------------------------------------------------------
# Scenario runners
# ---------------------------------------------------------------------------


def _run_command_cases() -> list[dict[str, Any]]:
    """Every command by the function of ``BATTLE_AI_ROM_RUNS``: the commander of side 0 against officer 2 beside or before him."""
    cases: list[tuple[str, str, GameState, Any]] = [
        ("movement_selected_step", "movement", _movement_state(), _walk_beside_the_enemy),
        ("local_attack_adjacent", "normal_attack", _adjacent_state(), _strike_the_neighbour),
        ("ranged_xbow_distance", "ranged", _ranged_state(kind=2, target_x=5), lambda s: _contact.gba_battle_apply_ranged_attack(s, 1, 2)),
        ("catapult_bombard", "catapult", _ranged_state(kind=6, target_x=6), lambda s: _contact.gba_battle_apply_catapult_bombard(s, 1, 2)),
        ("cooperative_issei", "cooperative", _cooperative_state(), _attack_together),
        ("direct_assault", "assault", _adjacent_state(kind=1), lambda s: _contact.gba_battle_apply_direct_assault(s, 1, 2)),
        ("duel_resolver", "duel", _adjacent_state(kind=1), lambda s: _contact.gba_battle_duel_resolve_08046c14(s, 1, 2)),
        ("fire_arrow_naval", "fire_arrow", _ranged_state(kind=2, target_x=3, skills=FIRE, castle=1), lambda s: _contact.gba_battle_apply_fire_arrow(s, 1, 2)),
        ("fire_stratagem_cell", "fire_stratagem", _fire_state(), lambda s: _orders.set_fire_08054f10(s, 1, 3, 2)),
        ("taunt_morale", "taunt", _adjacent_state(skills=TAUNT), lambda s: _orders.insult_08032a54(s, 1, 2)),
        ("confusion_status", "confusion", _adjacent_state(skills=CONFUSION), lambda s: _orders.confuse_08053094(s, 1, 2)),
    ]
    trace: list[dict[str, Any]] = []
    for idx, (name, family, state, runner) in enumerate(cases):
        state.gba_rng_seed_word_020111bc = 0xBA1000 + idx
        with _rng.follow(state):
            before = _audit._raw_memory(state)
            runner(state)
            after = _audit._raw_memory(state)
        changes = " ".join(row for row in _audit._memory_changes(before, after).split(" ") if not row.startswith(("low+", "high+", "raw+")))
        trace.append({"case_index": idx, "name": name, "family": family, "memory_changes": changes})
    return trace


def _records(state: GameState) -> bytes:
    """The officer, city and force tables and the seed; city ``+0x59`` belongs to the picture of the map."""
    cities = bytearray(state.gba_city_runtime_table_raw)
    for at in range(0x59, len(cities), 0x5C):
        cities[at] = 0
    return b"".join((
        state.gba_officer_runtime_a_table_raw, state.gba_officer_runtime_b_table_raw, bytes(cities), state.gba_force_runtime_table_raw[:25 * 0x38],
        state.gba_rng_seed_word_020111bc.to_bytes(4, "little"),
    ))


def _units_now(state: GameState) -> dict[int, tuple[tuple[int, int], int]]:
    """The cell and the men of every unit."""
    leaders = [number for mode in range(6) for number in _commands._gba_battle_ring(state, mode)]
    return {number: (cell_0805a780(state, number), men_0805acf8(state, number)) for number in leaders}


def _run_scene_loop_case(war: tuple[int, int, int, int]) -> dict[str, Any]:
    """``0x0807F1A4``: the battle of the war and its settlement, as the game runs them; a turn is what ``0x08023354`` has changed."""
    state = _scene_loop_state(war)
    owner_before = state.get_city(war[2]).force_id
    turns: list[dict[str, Any]] = []
    act = _loop.unit_acts_08023354

    def watched(state: GameState, officer: int) -> int:
        before, day = _units_now(state), int.from_bytes(bytes(state.battle.gba_current_battle_work_raw)[:2], "little")
        over = act(state, officer)
        after = _units_now(state)
        lost = {number: men - after[number][1] for number, (_cell, men) in before.items() if number in after and men > after[number][1]}
        turns.append({
            "day": day, "officer": officer, "from": before[officer][0], "to": after[officer][0] if officer in after else None, "lost": lost,
            "gone": sorted(set(before) - set(after)),
        })
        return over

    with _audit._instead(_loop, unit_acts_08023354=watched):
        _scene.battle_0807f1a4(state, 0x5000)
    work = bytes(state.gba_current_battle_work_raw)
    pictures = bytes(state.read(0x020221FC, 0x280))
    return {
        "war": war,
        "days": int.from_bytes(work[:2], "little"),
        "winner_side": work[5],
        "result_state": work[6],
        "owner_before": owner_before,
        "owner_after": state.get_city(war[2]).force_id,
        "turn_count": len(turns),
        "move_count": sum(1 for turn in turns if turn["to"] not in (None, turn["from"])),
        "attack_count": sum(1 for turn in turns if set(turn["lost"]) - {turn["officer"]}),
        "pictures_officer_ids_after": tuple(int.from_bytes(pictures[0x18 + slot * 0x10:0x1A + slot * 0x10], "little") for slot in range(22)),
        "records_crc32": f"{crc32(_records(state)):08X}",
        "turns": tuple(turns),
    }


def build_gba_battle_ai_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    trace = _run_command_cases()
    scene_loops = tuple(_run_scene_loop_case(war) for war in BATTLE_AI_SCENE_WARS)
    ok_cases = sum(1 for row in trace if row["memory_changes"] == BATTLE_AI_ROM_RUNS[row["name"]][1])
    scenario_matrix = {
        "quality_plan_item": BATTLE_AI_QUALITY_PLAN_ITEM,
        "command_case_count": len(trace),
        "ok_command_case_count": ok_cases,
        "families": tuple(str(row["family"]) for row in trace),
        "scene_action_count": sum(scene["turn_count"] for scene in scene_loops),
        "scene_attack_count": sum(scene["attack_count"] for scene in scene_loops),
        "scene_move_count": sum(scene["move_count"] for scene in scene_loops),
        "root": "source_bundle",
    }
    payloads: dict[str, tuple[str, Any]] = {
        "battle_ai_tactical_trace_json": ("battle_ai_tactical_trace", trace),
        "battle_ai_scene_loop_json": ("battle_ai_scene_loop", scene_loops),
        "battle_ai_scenario_matrix_json": ("battle_ai_scenario_matrix", scenario_matrix),
    }
    entries = [
        _entry(name, kind, payload, version=BATTLE_AI_REGRESSION_VERSION, stage_name=BATTLE_AI_STAGE_NAME)
        for name, (kind, payload) in sorted(payloads.items())
    ]
    body: dict[str, Any] = {
        "version": BATTLE_AI_REGRESSION_VERSION,
        "stage_name": BATTLE_AI_STAGE_NAME,
        "quality_plan_item": BATTLE_AI_QUALITY_PLAN_ITEM,
        "scenario_count": 1 + len(scene_loops),
        "command_case_count": len(trace),
        "ok_command_case_count": scenario_matrix["ok_command_case_count"],
        "scene_action_count": scenario_matrix["scene_action_count"],
        "scene_attack_count": scenario_matrix["scene_attack_count"],
        "trace": trace,
        "scene_loops": scene_loops,
        "scenario_matrix": scenario_matrix,
        "entries": entries,
    }
    body["manifest_sha256"] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != "manifest_sha256"})).hexdigest()
    return body


def verify_gba_battle_ai_regression(manifest: Mapping[str, Any] | None = None) -> GbaBattleAiRegressionReport:
    data = build_gba_battle_ai_regression_manifest() if manifest is None else dict(manifest)
    entries = {str(entry.get("name")): dict(entry) for entry in tuple(data.get("entries", ()) or ()) if isinstance(entry, Mapping)}
    mismatches: list[str] = []
    matched = 0
    for name, (expected_size, expected_hash) in EXPECTED_BATTLE_AI_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f"{name}: missing")
            continue
        if int(entry.get("size", -1)) != int(expected_size):
            mismatches.append(f"{name}: size expected={expected_size} actual={entry.get('size')}")
        if str(entry.get("sha256_hex", "")) != str(expected_hash):
            mismatches.append(f"{name}: sha256 expected={expected_hash} actual={entry.get('sha256_hex')}")
        else:
            matched += 1
    if int(data.get("scene_action_count", 0)) < 20:
        mismatches.append("scene_action_count: expected battle scene loop to produce actions")
    if int(data.get("scene_attack_count", 0)) < 1:
        mismatches.append("scene_attack_count: expected battle scene loop to produce attacks")
    runs = {str(row["name"]): str(row["memory_changes"]) for row in data["trace"]}
    if set(runs) != set(BATTLE_AI_ROM_RUNS):
        mismatches.append(f"command cases without a run of the ROM: {sorted(set(runs) ^ set(BATTLE_AI_ROM_RUNS))}")
    for name, (address, changes) in BATTLE_AI_ROM_RUNS.items():
        if runs.get(name) != changes:
            mismatches.append(f"{name}: 0x{address:08X} leaves {changes!r}, Python {runs.get(name)!r}")
    scenes = {tuple(scene["war"]): scene for scene in data["scene_loops"]}
    for war, native in BATTLE_AI_ROM_SCENES.items():
        scene = scenes.get(war, {})
        mine = tuple(scene.get(key) for key in ("days", "winner_side", "result_state", "records_crc32"))
        if mine != native:
            mismatches.append(f"war {war}: 0x0807F1A4 leaves {native}, Python {mine}")
        if not scene.get("move_count") or not scene.get("attack_count"):
            mismatches.append(f"war {war}: expected movement and attacks, got {scene.get('move_count')} and {scene.get('attack_count')}")
        # 0x0808B948 -> 0x080BAE44 clears the 22 pictures of the units after the battle.
        if tuple(scene.get("pictures_officer_ids_after", ())) != (0,) * 22:
            mismatches.append(f"war {war}: pictures of units are left {scene.get('pictures_officer_ids_after')}")
    if len({scene["owner_before"] == scene["owner_after"] for scene in scenes.values()}) != 2:
        mismatches.append("scene wars: expected one city taken and one held")
    return GbaBattleAiRegressionReport(
        ok=not mismatches,
        version=int(data.get("version", BATTLE_AI_REGRESSION_VERSION)),
        stage_name=str(data.get("stage_name", BATTLE_AI_STAGE_NAME)),
        scenario_count=int(data.get("scenario_count", 0)),
        command_case_count=int(data.get("command_case_count", 0)),
        ok_command_case_count=int(data.get("ok_command_case_count", 0)),
        scene_action_count=int(data.get("scene_action_count", 0)),
        scene_attack_count=int(data.get("scene_attack_count", 0)),
        entry_count=len(entries),
        matched_expected_count=matched,
        expected_count=len(EXPECTED_BATTLE_AI_HASHES),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        manifest_sha256=str(data.get("manifest_sha256", "")),
    )


def describe_gba_battle_ai_regression(report_or_manifest: GbaBattleAiRegressionReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_battle_ai_regression_manifest()
        report = verify_gba_battle_ai_regression(manifest)
    elif isinstance(report_or_manifest, GbaBattleAiRegressionReport):
        report = report_or_manifest
        manifest = build_gba_battle_ai_regression_manifest()
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_battle_ai_regression(manifest)
    lines = [
        f"GBA battle AI tactical scenario regression v{report.version}: ok={bool(report.ok)} "
        f"cases={report.command_case_count} ok_cases={report.ok_command_case_count} "
        f"scene_actions={report.scene_action_count} scene_attacks={report.scene_attack_count} "
        f"entries={report.entry_count} expected={report.matched_expected_count}/{report.expected_count}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def battle_ai_regression_surface() -> dict[str, Any]:
    return {
        "version": BATTLE_AI_REGRESSION_VERSION,
        "stage_name": BATTLE_AI_STAGE_NAME,
        "quality_plan_item": BATTLE_AI_QUALITY_PLAN_ITEM,
        "battle_ai_tactical_scenario_corpus_modeled": True,
        "expected_entry_count": len(EXPECTED_BATTLE_AI_HASHES),
        "source_only": False,
        "native_battle_ai_tactical_corpus_pending": False,
        "boundary_count": current_remaining_boundary_count(),
    }


def main() -> int:
    manifest = build_gba_battle_ai_regression_manifest()
    report = verify_gba_battle_ai_regression(manifest)
    for line in describe_gba_battle_ai_regression(report):
        print(line)
    return _local_files.finish("gba_battle_ai_regression", f"{report.matched_expected_count} of {report.expected_count} tables of the battle AI", (), report.mismatches)


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_battle_ai_regression", main))


__all__ = [
    "BATTLE_AI_REGRESSION_VERSION",
    "BATTLE_AI_STAGE_NAME",
    "BATTLE_AI_QUALITY_PLAN_ITEM",
    "EXPECTED_BATTLE_AI_HASHES",
    "GbaBattleAiRegressionReport",
    "build_gba_battle_ai_regression_manifest",
    "verify_gba_battle_ai_regression",
    "describe_gba_battle_ai_regression",
    "battle_ai_regression_surface",
]
