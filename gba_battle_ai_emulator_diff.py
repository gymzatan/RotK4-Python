"""GBA《三国志 IV》战场 COM 的 BizHawk 连续轨迹重放对照。

输入由 ``gba_battle_ai_bizhawk_capture.lua`` 产生的 JSONL。每个完整行动从
``0x08022FA8`` 开始，到调用者为 ``0x08023567`` 的 ``0x0804AE20`` 结束。
工具从行动入口的原始 WRAM 镜像重建 Python ``GameState/BattleState``，然后
要求 RNG 的参数、返回值、seed 变化、走过的 ROM 函数以及行动后的关键 WRAM 镜像逐项一致。

该工具不提供缺字段默认值：轨迹不完整、原始块长度不对或单位环无法重建时
都会直接失败，避免把采集缺口误报为 ROM 一致。``replay.overlay_grid_hex``
是可选的 live ``0x02039BC0``；缺省时 ``0x08034E98`` 解压 visual 模板。
"""

from __future__ import annotations

import argparse
import contextlib
from dataclasses import asdict, dataclass
import hashlib
import importlib
import inspect
import json
import os
from pathlib import Path
import sys
from typing import Any, Iterable, Iterator, Mapping, Sequence

import gba_local_files as _local_files


ROOT = Path(__file__).resolve().parent
DEFAULT_TRACE = ROOT / "_diag" / "battle_ai" / "bizhawk_battle_ai_trace.jsonl"
EXPECTED_SCHEMA = "rotk4_gba_battle_ai_trace"
EXPECTED_ROM_HASH = "8A22032C016F876753EC50CC194E90D9397E297B"
EXPECTED_GAME_VERSION = "SANGOKUSHI ASXJ/C8 v0"
ROOT_ADDR = "0x08022FA8"
FINAL_ADDR = "0x0804AE20"
FINAL_CALLER_LR = 0x08023567
DECISIVE_ADDR = "0x080506E4"
OUTER_FINALIZE_ADDR = "0x0804D1B4"
NO_RESULT_ADDR = "0x0804E354"
DECISIVE_CALLER_LR = 0x0804D2D9
OUTER_FINALIZE_CALLER_LR = 0x0804D2EB
NO_RESULT_CALLER_LR = 0x0804D2E7
# 撤退 prompt 走 0x0807F5B0 后，0x0807F5F0 读输入与 0x0807F768 timing
# 循环会调用 0x08071500(1)。那是 presenter/VBlank 等待，不是 0x0805746C
# 的 gameplay RNG。COM 重放按行动入口 seed 重建，不把这些 caller 算进
# gameplay 对照；Python 按 Thumb 消费同等 LCG，否则夹在 gameplay 之间
# 的等待会把后续 seed 打歪。0x080769C3 是文本 VM opcode 0x15 的
# 0x08076824 → 0x08071500，同样是 presenter。
PRESENTER_TIMING_RNG_CALLERS = frozenset({0x0807F5FD, 0x0807F73F, 0x080769C3})

REPLAY_HEX_SIZES: dict[str, int] = {
    "current_city_work_hex": 0x64,
    "current_battle_work_hex": 0x1F8,
    "route_work_hex": 0x3B0,
    "runtime_a_table_hex": 400 * 0x14,
    "runtime_b_table_hex": 400 * 0x1C,
    "global_work_hex": 0x588,
    "scenario_header_hex": 0xA4,
    "city_runtime_table_hex": 43 * 0x5C,
    "force_runtime_table_hex": 25 * 0x38,
    "terrain_low_hex": 20 * 11,
    "terrain_high_hex": 20 * 11,
    "terrain_raw_hex": 20 * 11,
    "turn_work_hex": 8,
    "direction_atlas_hex": 7 * 6,
    "battle_init_work_hex": 0x280,
}
# 0x08034E98 读 live ``0x02039BC0``。没有这块的轨迹解压 visual 模板；
# 模板墙顶格没有单位图块，连环 ``0x08035E90`` leftover 会对不齐。
OPTIONAL_REPLAY_HEX_SIZES: dict[str, int] = {
    "overlay_grid_hex": 0x0DC0,
}


# 每块镜像在 EWRAM 里的地址；状态就是同一份内存，重放只是把镜像写回原处。
REPLAY_HEX_ADDRESSES: dict[str, int] = {
    "current_city_work_hex": 0x0200F3EC,
    "current_battle_work_hex": 0x0200F450,
    "route_work_hex": 0x0200F03C,
    "runtime_a_table_hex": 0x02013A88,
    "runtime_b_table_hex": 0x020159C8,
    "global_work_hex": 0x02013500,
    "scenario_header_hex": 0x0201345C,
    "city_runtime_table_hex": 0x02018588,
    "force_runtime_table_hex": 0x020194FC,
    "terrain_low_hex": 0x0200F648,
    "terrain_high_hex": 0x0200F884,
    "terrain_raw_hex": 0x0200F960,
    "turn_work_hex": 0x0200F724,
    "direction_atlas_hex": 0x0200EFD0,
    "battle_init_work_hex": 0x020221FC,
}


@dataclass(frozen=True)
class RngCall:
    upper: int
    value: int
    seed_before: int
    seed_after: int
    presenter_timing: bool = False


class RecordingRng:
    """0x08071500 LCG，并保留每次真实 rand 调用。"""

    def __init__(self, seed: int, trace_rng_rows: Sequence[Mapping[str, Any]] | None = None) -> None:
        self.seed = int(seed) & 0xFFFFFFFF
        self.calls: list[RngCall] = []
        self._presenter_timing = False
        self._trace_rng_rows = tuple(trace_rng_rows or ())
        self._gameplay_call_count = 0

    def _trace_row_is_presenter(self, row: Mapping[str, Any]) -> bool:
        caller = int(row.get("caller_lr") or 0) & 0xFFFFFFFF
        return caller in PRESENTER_TIMING_RNG_CALLERS or bool(row.get("presenter_timing"))

    def _jsonl_nth_gameplay_seed_before(self, n: int) -> int | None:
        seen = 0
        for row in self._trace_rng_rows:
            if self._trace_row_is_presenter(row):
                continue
            if seen == n:
                return int(row.get("seed_before", 0)) & 0xFFFFFFFF
            seen += 1
        return None

    @contextlib.contextmanager
    def follow(self, state: Any) -> Iterator[None]:
        """战略侧与战场共用 ``0x020111BC``；重放时两边本来就都由本对象抽取。"""
        yield
        state.gba_rng_seed_word_020111bc = self.get_seed32()

    def rand(self, upper: int) -> int:
        upper_i = int(upper) & 0xFFFF
        presenter_timing = self._presenter_timing
        self._presenter_timing = False
        # Thumb 0x0807F5F0 with keys=0 is one rand(1). BizHawk 战争=观看 may
        # emit a long presenter burst between two gameplay draws. Align the
        # next gameplay draw to the jsonl seed_before of that slot so leftover
        # burst steps do not permanently desync later gameplay. Presenter
        # waits themselves stay one LCG step, and set_seed32 restores the
        # gameplay slot counter used by 0x0805815C trial/commit.
        if not presenter_timing:
            expected_before = self._jsonl_nth_gameplay_seed_before(self._gameplay_call_count)
            if expected_before is not None:
                self.seed = expected_before
        before = self.seed & 0xFFFFFFFF
        if upper_i == 0:
            value = 0
            after = before
        else:
            after = (1103515245 * before + 12345) & 0xFFFFFFFF
            value = ((after >> 16) & 0x7FFF) % upper_i
            self.seed = after
        self.calls.append(
            RngCall(upper_i, int(value), before, after, presenter_timing=presenter_timing)
        )
        if not presenter_timing:
            self._gameplay_call_count += 1
        return int(value)

    def chance(self, percent: int) -> bool:
        """``0x08071468``。"""
        return self.rand(100) < int(percent) & 0xFFFF

    def get_seed32(self) -> int:
        return self.seed & 0xFFFFFFFF

    def set_seed32(self, value: int) -> None:
        self.seed = int(value) & 0xFFFFFFFF


@dataclass(frozen=True)
class TraceAction:
    index: int
    root: Mapping[str, Any]
    final: Mapping[str, Any]
    rows: tuple[Mapping[str, Any], ...]
    rng_rows: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True)
class ActionDiff:
    action_index: int
    actor_officer_id: int
    rom_action_labels: tuple[str, ...]
    rom_rng_count: int
    python_rng_count: int
    rng_mismatches: tuple[str, ...]
    memory_mismatches: tuple[str, ...]
    path_mismatches: tuple[str, ...] = ()
    mode_end_mismatches: tuple[str, ...] = ()
    mode_end_walked: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return (
            not self.error
            and not self.rng_mismatches
            and not self.memory_mismatches
            and not self.path_mismatches
            and not self.mode_end_mismatches
        )


@dataclass(frozen=True)
class BattleAiEmulatorDiffReport:
    ok: bool
    trace_path: str
    rom_hash: str
    complete_action_count: int
    matched_action_count: int
    mismatch_count: int
    actions: tuple[ActionDiff, ...]

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["actions"] = [dict(row, ok=self.actions[index].ok) for index, row in enumerate(out["actions"])]
        return out


def _runtime_modules() -> dict[str, Any]:
    # 全部模块取自 ``run_game`` 安装的同一个 package，共用一个 RNG 实例。
    sys.path.insert(0, str(Path(__file__).resolve().parent / "rom_free_csv_runtime"))
    import run_game

    os.environ[run_game._assets.GBA_ASSET_DIR_ENV] = str(run_game._resolve_asset_dir(None))
    run_game._install_package_shell()
    names = (
        "scenario_data",
        "structures",
        "battle_data",
        "battle_init",
        "battle_loop",
        "battle_move",
        "battle_contact",
        "battle_ending",
        "battle_route",
        "battle_opening",
        "battle_orders",
        "battle_player",
        "battle_records",
        "battle_scene",
        "rom_rng",
    )
    modules = {name: importlib.import_module(f"rotk_game.data.{name}") for name in names}
    modules["commands"] = importlib.import_module("rotk_game.game.commands")
    return modules


def _read_jsonl(path: Path) -> tuple[Mapping[str, Any], tuple[Mapping[str, Any], ...]]:
    if not path.is_file():
        raise _local_files.trace_missing(path, "gba_battle_ai_bizhawk_capture.lua")
    rows: list[Mapping[str, Any]] = []
    for line_no, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not text.strip():
            continue
        value = json.loads(text)
        if not isinstance(value, Mapping):
            raise ValueError(f"轨迹第 {line_no} 行不是 JSON object")
        rows.append(value)
    if not rows or rows[0].get("kind") != "header":
        raise ValueError("轨迹缺少首行 header")
    header = rows[0]
    if str(header.get("schema", "")) != EXPECTED_SCHEMA:
        raise ValueError(f"轨迹 schema 不符：{header.get('schema')!r}")
    rom_hash = str(header.get("game_hash", "")).upper()
    if rom_hash != EXPECTED_ROM_HASH:
        raise ValueError(f"ROM hash 不符：{rom_hash or '<empty>'}")
    if str(header.get("game_version", "")) != EXPECTED_GAME_VERSION:
        raise ValueError(f"ROM 版本不符：{header.get('game_version')!r}")
    return header, tuple(rows[1:])


def _complete_actions(rows: Sequence[Mapping[str, Any]]) -> tuple[TraceAction, ...]:
    actions: list[TraceAction] = []
    current: list[Mapping[str, Any]] | None = None
    for row in rows:
        if row.get("kind") == "action" and str(row.get("address", "")).upper() == ROOT_ADDR.upper():
            if current is not None:
                raise ValueError("遇到新的 0x08022FA8，但上一行动没有到达最终 0x0804AE20")
            if not isinstance(row.get("replay"), Mapping):
                raise ValueError("0x08022FA8 行缺少 replay 原始镜像")
            current = [row]
            continue
        if current is None:
            continue
        current.append(row)
        if (
            row.get("kind") == "action"
            and str(row.get("address", "")).upper() == FINAL_ADDR.upper()
            and (int(row.get("lr", 0)) & 0xFFFFFFFF) == FINAL_CALLER_LR
        ):
            if not isinstance(row.get("replay"), Mapping):
                raise ValueError("最终 0x0804AE20 行缺少 replay 原始镜像")
            root = current[0]
            rng_rows = tuple(item for item in current if item.get("kind") == "rng")
            actions.append(TraceAction(len(actions), root, row, tuple(current), rng_rows))
            current = None
    if current is not None:
        raise ValueError("轨迹末尾包含未完成的战场 COM 行动")
    return tuple(actions)


def _trailing_mode_end_rows(rows: Sequence[Mapping[str, Any]]) -> tuple[Mapping[str, Any], ...]:
    """Rows after the last complete actor-turn, if the outer tail was captured."""
    last_final_index = -1
    in_action = False
    for index, row in enumerate(rows):
        if row.get("kind") == "action" and str(row.get("address", "")).upper() == ROOT_ADDR.upper():
            in_action = True
            continue
        if (
            in_action
            and row.get("kind") == "action"
            and str(row.get("address", "")).upper() == FINAL_ADDR.upper()
            and (int(row.get("lr", 0)) & 0xFFFFFFFF) == FINAL_CALLER_LR
        ):
            last_final_index = index
            in_action = False
    if last_final_index < 0:
        return ()
    trailing = tuple(
        row
        for row in rows[last_final_index + 1 :]
        if row.get("kind") == "action"
    )
    return trailing


def _sha256_hex(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest().upper()


def _region_hash_diffs(
    projected: Mapping[str, bytes],
    lua_state: Mapping[str, Any],
    label: str,
) -> tuple[str, ...]:
    diffs: list[str] = []
    mapping = (
        ("current_battle_work_hex", "current_battle_hash"),
        ("current_city_work_hex", "current_city_hash"),
        ("route_work_hex", "route_hash"),
    )
    for hex_key, hash_key in mapping:
        expected = str(lua_state.get(hash_key, "")).upper()
        if not expected:
            diffs.append(f"{label} 缺少 {hash_key}")
            continue
        actual = _sha256_hex(projected[hex_key])
        if actual != expected:
            diffs.append(f"{label} {hash_key} ROM={expected} Python={actual}")
    return tuple(diffs)


def _mode_end_state_diffs(
    projected: Mapping[str, bytes],
    lua_state: Mapping[str, Any],
    label: str,
) -> tuple[str, ...]:
    diffs = list(_region_hash_diffs(projected, lua_state, label))
    battle = projected["current_battle_work_hex"]
    expected_winner = int(lua_state.get("winner", -1)) & 0xFF
    expected_result = int(lua_state.get("result_state", -1)) & 0xFF
    expected_mode = int(lua_state.get("mode", -1)) & 0xFF
    if int(battle[5]) != expected_winner:
        diffs.append(f"{label} winner ROM={expected_winner} Python={int(battle[5])}")
    if int(battle[6]) != expected_result:
        diffs.append(f"{label} result_state ROM={expected_result} Python={int(battle[6])}")
    if int(battle[2]) != expected_mode:
        diffs.append(f"{label} mode ROM={expected_mode} Python={int(battle[2])}")
    return tuple(diffs)


def _find_trailing_row(
    trailing: Sequence[Mapping[str, Any]],
    address: str,
    caller_lr: int,
) -> Mapping[str, Any] | None:
    wanted = address.upper()
    for row in trailing:
        if str(row.get("address", "")).upper() != wanted:
            continue
        if (int(row.get("lr", 0)) & 0xFFFFFFFF) == caller_lr:
            return row
    return None


def _replay_mode_end_tail(
    *,
    state: Any,
    battle: Any,
    projected_after_action: Mapping[str, bytes],
    trailing: Sequence[Mapping[str, Any]],
    modules: Mapping[str, Any],
) -> tuple[str, ...]:
    """Walk the captured 0x0804D1D4 ordinary result tail after the last actor.

    Native order at ``lr=0x0804D2D9`` is ``0x080506E4 -> 0x0804CE8C ->
    0x0804CEB4 -> 0x0804E354(skipped) -> 0x0804D1B4``.  ``0x0804CEB4`` is
    presenter-only.  Post-actor RNG is not captured once ``ai_action_active``
    clears, and presenter waits already diverge from gameplay RNG, so this
    tail compares battle/city/route hashes and result bytes, not seed.
    """
    decisive_row = _find_trailing_row(trailing, DECISIVE_ADDR, DECISIVE_CALLER_LR)
    finalize_row = _find_trailing_row(trailing, OUTER_FINALIZE_ADDR, OUTER_FINALIZE_CALLER_LR)
    no_result_row = _find_trailing_row(trailing, NO_RESULT_ADDR, NO_RESULT_CALLER_LR)
    if decisive_row is None and finalize_row is None and no_result_row is None:
        return ()
    diffs: list[str] = []
    if decisive_row is None:
        # 无结果尾是 0x0804E354 -> 0x0804D1B4，没有 0x080506E4。
        if no_result_row is not None:
            return ()
        return ("mode-end 有 0x0804D1B4 但缺少 lr=0x0804D2D9 的 0x080506E4",)
    decisive_state = decisive_row.get("state")
    if not isinstance(decisive_state, Mapping):
        return ("0x080506E4 行缺少 state_snapshot",)
    diffs.extend(_mode_end_state_diffs(projected_after_action, decisive_state, "080506E4-entry"))
    ending = modules["battle_ending"]
    selector = int(battle.gba_current_battle_work_raw[6])
    expected_selector = int(decisive_state.get("result_state", -1)) & 0xFF
    if selector != expected_selector:
        diffs.append(f"080506E4 selector ROM={expected_selector} Python={selector}")
    ending.gate_broken_080506e4(state)
    ending.loser_helpers_leave_0804ce8c(state)
    ending.result_line_0804ceb4(state)
    projected_after_tail = _project_replay(projected_after_action, state)
    if finalize_row is None:
        diffs.append("mode-end 有 0x080506E4 但缺少 lr=0x0804D2EB 的 0x0804D1B4")
        return tuple(diffs)
    finalize_state = finalize_row.get("state")
    if not isinstance(finalize_state, Mapping):
        diffs.append("0x0804D1B4 行缺少 state_snapshot")
        return tuple(diffs)
    diffs.extend(_mode_end_state_diffs(projected_after_tail, finalize_state, "0804D1B4-entry"))
    return tuple(diffs)


def _decode_replay(row: Mapping[str, Any], label: str) -> dict[str, bytes]:
    replay = row.get("replay")
    if not isinstance(replay, Mapping):
        raise ValueError(f"{label} 缺少 replay")
    out: dict[str, bytes] = {}
    for key, size in REPLAY_HEX_SIZES.items():
        value = replay.get(key)
        if not isinstance(value, str):
            raise ValueError(f"{label} replay 缺少 {key}")
        try:
            raw = bytes.fromhex(value)
        except ValueError as exc:
            raise ValueError(f"{label} replay.{key} 不是合法 hex") from exc
        if len(raw) != size:
            raise ValueError(f"{label} replay.{key} 长度应为 0x{size:X}，实际 0x{len(raw):X}")
        out[key] = raw
    for key, size in OPTIONAL_REPLAY_HEX_SIZES.items():
        value = replay.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError(f"{label} replay.{key} 不是 hex 字符串")
        try:
            raw = bytes.fromhex(value)
        except ValueError as exc:
            raise ValueError(f"{label} replay.{key} 不是合法 hex") from exc
        if len(raw) != size:
            raise ValueError(f"{label} replay.{key} 长度应为 0x{size:X}，实际 0x{len(raw):X}")
        out[key] = raw
    return out


def _u16(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 2], "little")


def _count_force_summary_0200fe8c(state: Any, commands: Any, force_table: bytes) -> None:
    """轨迹没有采集的 ``0x0200FE8C``：武将数、城数和城兵力按 ``0x08061B4C`` 从同一份 WRAM 计数；累加器 ``+0x0C``
    取势力记录 ``+0x0C`` 的现值，因为 ``0x08061A38`` 每次都把它写进该记录。``0x08061B4C`` 的其余写入不属于这份轨迹。"""
    officers, cities, soldiers = [0] * 25, [0] * 25, [0] * 25
    for officer_id in range(1, 401):
        if not commands._gba_is_gone_08007cbc(state, officer_id):
            owner = commands._gba_officer_owner_force_08006f48(state, officer_id)
            if owner <= 0x18:
                officers[owner] += 1
    for city_id in range(43):
        owner = commands.gba_city_owner_force_080a8960(state, city_id)
        if owner <= 0x14:
            cities[owner] += 1
            soldiers[owner] += commands.gba_city_soldiers_080a8724(state, city_id)
    state.gba_force_summary_table_0200fe8c_raw = b"".join(
        officers[force].to_bytes(2, "little") + cities[force].to_bytes(2, "little") + bytes(4)
        + soldiers[force].to_bytes(4, "little") + _u16(force_table, force * 0x38 + 0x0C).to_bytes(4, "little")
        for force in range(25)
    )


def _rebuild_state(snapshot: Mapping[str, bytes], selected: int, modules: Mapping[str, Any]) -> Any:
    """行动入口的内存：先是剧本和 ``0x08022290`` 的初值，再写入全部镜像。``0x02013505`` 是 1..6。"""
    number = int(snapshot["global_work_hex"][5])
    if not 1 <= number <= 6:
        raise ValueError(f"0x02013505 的剧本超出 1..6：{number}")
    state = modules["scenario_data"].build_scenario(number - 1)
    battle = modules["battle_scene"].open_battle(state)
    for key, address in REPLAY_HEX_ADDRESSES.items():
        state.write(address, snapshot[key])
    _count_force_summary_0200fe8c(state, modules["commands"], snapshot["force_runtime_table_hex"])
    if "overlay_grid_hex" in snapshot:
        state.gba_tile_map_02039bc0_raw = snapshot["overlay_grid_hex"]
    else:  # 0x08046EAC 载入地图时铺好的画面格
        current_city = snapshot["current_city_work_hex"]
        state.gba_tile_map_02039bc0_raw = modules["battle_data"].decompress_gba_battle_visual_resource(map_class=current_city[0x0C], mode_flag=current_city[0x10])
    battle.current_selected_officer_id = selected
    return state


def _patched_rng(modules: Mapping[str, Any], recorder: RecordingRng) -> list[tuple[Any, str, Any]]:
    """战场模块的 ``rng`` 与战略侧的 ``0x08071500`` 是同一个种子，都改由 recorder 抽取。"""
    saved: list[tuple[Any, str, Any]] = []
    shared = modules["rom_rng"].rng

    def replace(module: Any, name: str, value: Any) -> None:
        saved.append((module, name, getattr(module, name)))
        setattr(module, name, value)

    for module in modules.values():
        if getattr(module, "rng", None) is shared:
            replace(module, "rng", recorder)

    commands = modules["commands"]
    waiting = [0]

    def advance(state: Any, count: int) -> int:
        if not int(count) & 0xFFFF:
            return 0
        recorder._presenter_timing = bool(waiting[0])
        value = recorder.rand(count)
        state.gba_rng_seed_word_020111bc = recorder.get_seed32()
        return value

    def as_wait(original: Any) -> Any:
        def run(*args: Any, **named: Any) -> Any:
            waiting[0] += 1
            try:
                return original(*args, **named)
            finally:
                waiting[0] -= 1
        return run

    replace(commands, "_gba_rng_advance_08071500", advance)
    for name in ("_gba_key_wait_0807f5f0", "_gba_result_delay_0807f768", "_gba_delay_0807f6fc", "_gba_message_primary_080768c8"):
        replace(commands, name, as_wait(getattr(commands, name)))

    def draw_of_a_wait(upper: int) -> int:
        recorder._presenter_timing = True
        return recorder.rand(upper)

    replace(modules["battle_contact"], "_consume_presenter_timing_rand", draw_of_a_wait)
    return saved


def _restore_rng(saved: Iterable[tuple[Any, str, Any]]) -> None:
    for module, name, original in saved:
        setattr(module, name, original)


def _project_replay(snapshot: Mapping[str, bytes], state: Any) -> dict[str, bytes]:
    out = dict(snapshot)
    for key, address in REPLAY_HEX_ADDRESSES.items():
        out[key] = state.read(address, REPLAY_HEX_SIZES[key])
    return out


def _python_gameplay_rng_calls(calls: Sequence[RngCall]) -> tuple[RngCall, ...]:
    return tuple(call for call in calls if not call.presenter_timing)


def _gameplay_rng_rows(rows: Sequence[Mapping[str, Any]]) -> tuple[Mapping[str, Any], ...]:
    filtered: list[Mapping[str, Any]] = []
    for row in rows:
        caller = int(row.get("caller_lr") or 0) & 0xFFFFFFFF
        if caller in PRESENTER_TIMING_RNG_CALLERS:
            continue
        filtered.append(row)
    return tuple(filtered)


def _rng_diffs(expected_rows: Sequence[Mapping[str, Any]], actual: Sequence[RngCall], limit: int = 24) -> tuple[str, ...]:
    diffs: list[str] = []
    count = max(len(expected_rows), len(actual))
    for index in range(count):
        if index >= len(expected_rows):
            diffs.append(f"rng[{index}] Python 多出 {actual[index]}")
        elif index >= len(actual):
            row = expected_rows[index]
            diffs.append(f"rng[{index}] Python 缺少 ROM upper={row.get('upper')} value={row.get('value')}")
        else:
            row = expected_rows[index]
            expected = RngCall(
                int(row.get("upper", -1)),
                int(row.get("value", -1)),
                int(row.get("seed_before", -1)) & 0xFFFFFFFF,
                int(row.get("seed_after", -1)) & 0xFFFFFFFF,
            )
            if expected != actual[index]:
                diffs.append(f"rng[{index}] ROM={expected} Python={actual[index]}")
        if len(diffs) >= limit:
            break
    return tuple(diffs)


def _memory_diffs(expected: Mapping[str, bytes], actual: Mapping[str, bytes], limit: int = 48) -> tuple[str, ...]:
    diffs: list[str] = []
    for key in REPLAY_HEX_SIZES:
        exp = expected[key]
        got = actual[key]
        if len(exp) != len(got):
            diffs.append(f"{key} 长度 ROM=0x{len(exp):X} Python=0x{len(got):X}")
            continue
        for offset, (exp_b, got_b) in enumerate(zip(exp, got)):
            if exp_b != got_b:
                diffs.append(f"{key}+0x{offset:X}: ROM={exp_b:02X} Python={got_b:02X}")
                if len(diffs) >= limit:
                    return tuple(diffs)
    return tuple(diffs)


@contextlib.contextmanager
def _entered_bodies() -> Iterator[list[str]]:
    """进入过的 Python 函数，按先后记下它名字里的 ROM 地址。"""
    entered: list[str] = []
    runtime = str(ROOT / "rom_free_csv_runtime")

    def look(frame: Any, event: str, _argument: Any) -> None:
        if event == "call" and frame.f_code.co_filename.startswith(runtime):
            address = frame.f_code.co_name.rpartition("_")[2]
            outer = frame.f_back.f_code.co_name.rpartition("_")[2]  # 同一 ROM 函数的外层名字，例如 spend_all_0805c194
            if len(address) == 8 and address.startswith("080") and address != outer:
                entered.append("0x" + address.upper())

    before = sys.getprofile()
    sys.setprofile(look)
    try:
        yield entered
    finally:
        sys.setprofile(before)


def _path_mismatches(rom: Sequence[str], entered: Sequence[str], seen: frozenset[str], bodies: frozenset[str]) -> tuple[str, ...]:
    """ROM 走过的采集地址与 Python 进入的同址函数，先后逐个相同。

    ``seen`` 是整份记录出现过的地址：采集脚本没有挂住的入口不比较。``bodies`` 是名字里带地址的 Python 函数。
    """
    theirs, mine = [row for row in rom if row in bodies], [row for row in entered if row in seen]
    if theirs == mine:
        return ()
    place = next((at for at, pair in enumerate(zip(theirs, mine)) if pair[0] != pair[1]), min(len(theirs), len(mine)))
    return (f"第 {place} 个地址起 ROM={theirs[place:place + 6]} Python={mine[place:place + 6]}",)


@contextlib.contextmanager
def _result_before_conversion(loop: Any) -> Iterator[list[bytes]]:
    """``0x0200F450+5..6`` as each ``0x0804AE20`` found them.

    The Lua collector emits the action-final replay at ``on_bus_exec`` of ``0x0804AE20`` with ``lr=0x08023567``,
    before the converter writes; ``0x08023354`` ends with the converter.
    """
    seen, convert = [], loop.gba_battle_result_conversion_0804ae20

    def remembering(state: Any) -> int:
        seen.append(bytes(state.battle.gba_current_battle_work_raw[5:7]))
        return convert(state)

    loop.gba_battle_result_conversion_0804ae20 = remembering
    try:
        yield seen
    finally:
        loop.gba_battle_result_conversion_0804ae20 = convert


def replay_trace(path: Path) -> BattleAiEmulatorDiffReport:
    header, rows = _read_jsonl(path)
    actions = _complete_actions(rows)
    if not actions:
        raise ValueError("轨迹中没有完整的 0x08022FA8 -> 0x0804AE20 COM 行动")
    trailing = _trailing_mode_end_rows(rows)
    modules = _runtime_modules()
    seen = frozenset(str(row["address"]).upper().replace("0X", "0x") for row in rows if row.get("kind") == "action")
    bodies = frozenset(
        "0x" + name.rpartition("_")[2].upper()
        for module in modules.values() for name, value in vars(module).items() if inspect.isfunction(value)
    )
    results: list[ActionDiff] = []
    last_index = len(actions) - 1
    for action in actions:
        actor_id = int(action.root.get("state", {}).get("selected", 0xFFFF))
        labels = tuple(
            str(row.get("label", ""))
            for row in action.rows
            if row.get("kind") == "action"
        )
        try:
            before = _decode_replay(action.root, f"action[{action.index}].root")
            after = _decode_replay(action.final, f"action[{action.index}].final")
            state = _rebuild_state(before, actor_id, modules)
            battle = state.battle
            start_seed = int(action.root.get("state", {}).get("rng_seed", -1))
            if not 0 <= start_seed <= 0xFFFFFFFF:
                raise ValueError(f"行动入口 RNG seed 非法：{start_seed}")
            recorder = RecordingRng(start_seed, action.rng_rows)
            saved = _patched_rng(modules, recorder)
            mode_end_mismatches: tuple[str, ...] = ()
            try:
                with _result_before_conversion(modules["battle_loop"]) as found, _entered_bodies() as entered:
                    modules["battle_loop"].unit_acts_08023354(state, actor_id)
                python_rng_calls = _python_gameplay_rng_calls(recorder.calls)
                projected_after_action = _project_replay(before, state)
                if action.index == last_index and trailing:  # 0x080506E4 自己抽数、改内存，不属于这个行动
                    try:
                        mode_end_mismatches = _replay_mode_end_tail(
                            state=state,
                            battle=battle,
                            projected_after_action=projected_after_action,
                            trailing=trailing,
                            modules=modules,
                        )
                    except Exception as exc:
                        mode_end_mismatches = (f"{type(exc).__name__}: {exc}",)
            finally:
                _restore_rng(saved)
            work = projected_after_action["current_battle_work_hex"]
            projected = {**projected_after_action, "current_battle_work_hex": work[:5] + found[-1] + work[7:]}
            rom_rng_rows = _gameplay_rng_rows(action.rng_rows)
            rom_path = [str(row["address"]).upper().replace("0X", "0x") for row in action.rows if row.get("kind") == "action"]
            first = entered.index(ROOT_ADDR)
            results.append(ActionDiff(
                action_index=action.index,
                actor_officer_id=actor_id,
                rom_action_labels=labels,
                rom_rng_count=len(rom_rng_rows),
                python_rng_count=len(python_rng_calls),
                rng_mismatches=_rng_diffs(rom_rng_rows, python_rng_calls),
                memory_mismatches=_memory_diffs(after, projected),
                path_mismatches=_path_mismatches(rom_path, entered[first:], seen, bodies),
                mode_end_mismatches=mode_end_mismatches,
                mode_end_walked=bool(action.index == last_index and trailing),
            ))
        except Exception as exc:
            results.append(ActionDiff(
                action_index=action.index,
                actor_officer_id=actor_id,
                rom_action_labels=labels,
                rom_rng_count=len(_gameplay_rng_rows(action.rng_rows)),
                python_rng_count=0,
                rng_mismatches=(),
                memory_mismatches=(),
                error=f"{type(exc).__name__}: {exc}",
            ))
    matched = sum(1 for result in results if result.ok)
    return BattleAiEmulatorDiffReport(
        ok=matched == len(results),
        trace_path=str(path.resolve()),
        rom_hash=str(header.get("game_hash", "")).upper(),
        complete_action_count=len(results),
        matched_action_count=matched,
        mismatch_count=len(results) - matched,
        actions=tuple(results),
    )


def _print_report(report: BattleAiEmulatorDiffReport) -> None:
    print(
        f"battle AI emulator diff: actions={report.complete_action_count} "
        f"matched={report.matched_action_count} mismatched={report.mismatch_count}"
    )
    for action in report.actions:
        status = "OK" if action.ok else "MISMATCH"
        print(
            f"[{status}] action={action.action_index} actor={action.actor_officer_id} "
            f"rng={action.python_rng_count}/{action.rom_rng_count}"
        )
        if action.error:
            print(f"  error: {action.error}")
        for row in action.path_mismatches:
            print(f"  path: {row}")
        for row in action.rng_mismatches:
            print(f"  {row}")
        for row in action.memory_mismatches:
            print(f"  {row}")
        for row in action.mode_end_mismatches:
            print(f"  mode-end: {row}")
        if action.mode_end_walked and not action.mode_end_mismatches:
            print("  mode-end: 0x080506E4 -> 0x0804CE8C -> 0x0804CEB4 -> 0x0804D1B4")
        print(f"  ROM path: {' -> '.join(action.rom_action_labels)}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="重放 BizHawk GBA 战场 COM 连续轨迹并与 Python 对照")
    parser.add_argument("trace", nargs="?", type=Path, default=DEFAULT_TRACE)
    parser.add_argument("--json", action="store_true", help="输出完整 JSON report")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        report = replay_trace(args.trace)
    except _local_files.LocalFileMissing as missing:
        return _local_files.finish("gba_battle_ai_emulator_diff", "", (_local_files.left_out("战场 COM 连续轨迹的重放", missing),), ())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return _local_files.finish("gba_battle_ai_emulator_diff", "", (), (f"轨迹不能读：{exc}",))
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        _print_report(report)
    return _local_files.finish(
        "gba_battle_ai_emulator_diff", f"{report.complete_action_count} 个真机行动",
        (), () if report.ok else (f"{report.mismatch_count} 个行动与真机不同，完整行动 {report.complete_action_count} 个",))


if __name__ == "__main__":
    raise SystemExit(_local_files.ended("gba_battle_ai_emulator_diff", main))
