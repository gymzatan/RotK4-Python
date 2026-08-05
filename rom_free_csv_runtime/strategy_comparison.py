"""Run strategy comparisons for every scenario and initial ruler."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_game

run_game._install_package_shell()

rom_rng = importlib.import_module(f"{run_game.PKG}.data.rom_rng")
scenario_data = importlib.import_module(f"{run_game.PKG}.data.scenario_data")
auto_player_strategy = importlib.import_module(f"{run_game.PKG}.data.auto_player_strategy")

StrategyConfig = auto_player_strategy.StrategyConfig
result_to_markdown = auto_player_strategy.result_to_markdown
run_builtin_com_strategy = auto_player_strategy.run_builtin_com_strategy
run_external_player_strategy = auto_player_strategy.run_external_player_strategy


STRATEGIES = ("player_fast_unify", "com_builtin")
DIFFICULTY_VALUES = {"normal": 0, "advanced": 2}
DIFFICULTY_CHOICES = ("normal", "advanced", "both")
HISTORY_MODE_VALUES = {"shijitsu": 0, "kasou": 1}
HISTORY_MODE_CHOICES = ("shijitsu", "kasou", "both")
HISTORY_MODE_LABELS = {"shijitsu": "史实", "kasou": "假想"}


def _sanitize_filename(value: str) -> str:
    text = re.sub(r'[\\/:*?"<>|]+', "_", str(value))
    text = re.sub(r"\s+", "_", text.strip())
    return text or "unknown"


def _scenario_title(scenario_id: int) -> str:
    meta = scenario_data.SCENARIOS[int(scenario_id)]
    return str(meta.get("title_chs", meta.get("name_ch", f"scenario_{scenario_id}")))


def _active_forces(state: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for force in list(getattr(state, "forces", []) or []):
        fid = int(getattr(force, "id", -1))
        cities = [c for c in list(getattr(state, "cities", []) or []) if int(getattr(c, "force_id", -1)) == fid]
        if cities:
            rows.append({
                "force_id": fid,
                "force_name": str(getattr(force, "name", "") or f"势力{fid}"),
                "ruler_id": int(getattr(force, "ruler_id", -1)),
                "initial_city_count": len(cities),
            })
    return rows


def enumerate_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for sid in sorted(scenario_data.SCENARIOS):
        state = scenario_data.build_scenario(int(sid))
        for force in _active_forces(state):
            case = {
                "scenario_id": int(sid),
                "scenario_title": _scenario_title(int(sid)),
                **force,
            }
            cases.append(case)
    return cases


def _seed_for(scenario_id: int, force_id: int, strategy: str, difficulty: str, history_mode: str) -> int:
    payload = f"{scenario_id}:{force_id}:{strategy}:{difficulty}:{history_mode}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:4], "little") & 0x7FFFFFFF


def _com_seed_for(scenario_id: int, difficulty: str, history_mode: str) -> int:
    return _seed_for(int(scenario_id), -1, "com_builtin", str(difficulty), str(history_mode))


def _prepare_state(scenario_id: int, difficulty: str, seed: int, history_mode: str) -> Any:
    state = scenario_data.build_scenario(int(scenario_id))
    state.gba_snapshot_summary_difficulty = int(DIFFICULTY_VALUES[str(difficulty)])
    state.rng_seed = int(seed)
    rom_rng.rng.set_seed32(int(seed))
    scenario_data.configure_gba_scenario_history_mode_0808937c(
        state,
        int(HISTORY_MODE_VALUES[str(history_mode)]),
        rng=rom_rng.rng,
    )
    return state


def run_case(
    *,
    scenario_id: int,
    force_id: int,
    strategy: str,
    difficulty: str,
    history_mode: str,
    max_months: int,
    progress_interval: int,
):
    seed = _seed_for(int(scenario_id), int(force_id), str(strategy), str(difficulty), str(history_mode))
    state = _prepare_state(int(scenario_id), str(difficulty), seed, str(history_mode))
    if strategy == "player_fast_unify":
        config = StrategyConfig(difficulty=str(difficulty))
        return run_external_player_strategy(
            state,
            int(force_id),
            scenario_id=int(scenario_id),
            difficulty=str(difficulty),
            seed=seed,
            max_months=int(max_months),
            config=config,
            progress_label=f"scenario={scenario_id} force={force_id} strategy={strategy}",
            progress_interval=int(progress_interval),
        )
    if strategy == "com_builtin":
        return run_builtin_com_strategy(
            state,
            int(force_id),
            scenario_id=int(scenario_id),
            difficulty=str(difficulty),
            seed=seed,
            max_months=int(max_months),
            progress_label=f"scenario={scenario_id} force={force_id} strategy={strategy}",
            progress_interval=int(progress_interval),
        )
    raise ValueError(f"unknown strategy: {strategy}")


def run_com_scenario(
    *,
    scenario_id: int,
    difficulty: str,
    history_mode: str,
    max_months: int,
):
    seed = _com_seed_for(int(scenario_id), str(difficulty), str(history_mode))
    state = _prepare_state(int(scenario_id), str(difficulty), seed, str(history_mode))
    return run_builtin_com_strategy(
        state,
        -1,
        scenario_id=int(scenario_id),
        difficulty=str(difficulty),
        seed=seed,
        max_months=int(max_months),
    )


def retarget_com_result(base: Any, case: dict[str, Any]) -> Any:
    return replace(
        base,
        selected_force_id=int(case["force_id"]),
        selected_force_name=str(case["force_name"]),
        selected_won=(int(base.winner_force_id) == int(case["force_id"])),
    )


def _doc_path(out_dir: Path, case: dict[str, Any], strategy: str, difficulty: str, history_mode: str) -> Path:
    sid = int(case["scenario_id"])
    title = _sanitize_filename(str(case["scenario_title"]))
    force_name = _sanitize_filename(str(case["force_name"]))
    return out_dir / f"scenario_{sid:02d}_{title}_force_{int(case['force_id']):02d}_{force_name}_{strategy}_{difficulty}_{history_mode}.md"


def _json_path(out_dir: Path, case: dict[str, Any], strategy: str, difficulty: str, history_mode: str) -> Path:
    return _doc_path(out_dir, case, strategy, difficulty, history_mode).with_suffix(".json")


def write_case_outputs(out_dir: Path, case: dict[str, Any], result: Any, history_mode: str, *, max_months_in_doc: int) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md = result_to_markdown(result, scenario_title=str(case["scenario_title"]), max_months_in_doc=int(max_months_in_doc))
    doc_path = _doc_path(out_dir, case, str(result.strategy), str(result.difficulty), str(history_mode))
    json_path = _json_path(out_dir, case, str(result.strategy), str(result.difficulty), str(history_mode))
    doc_path.write_text(md, encoding="utf-8")
    summary = result.as_summary_dict()
    summary.update({
        "scenario_title": case["scenario_title"],
        "initial_city_count": case["initial_city_count"],
        "ruler_id": case["ruler_id"],
        "history_mode": str(history_mode),
        "doc_path": str(doc_path),
        "json_path": str(json_path),
    })
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def read_case_summary(out_dir: Path, case: dict[str, Any], strategy: str, difficulty: str, history_mode: str) -> dict[str, Any] | None:
    json_path = _json_path(out_dir, case, strategy, difficulty, history_mode)
    if not json_path.is_file():
        return None
    data = json.loads(json_path.read_text(encoding="utf-8"))
    required = {
        "scenario_id",
        "selected_force_id",
        "strategy",
        "difficulty",
        "history_mode",
        "doc_path",
        "json_path",
        "selected_won",
        "months_run",
    }
    missing = sorted(required - set(data))
    if missing:
        raise ValueError(f"resume summary missing keys {missing}: {json_path}")
    return dict(data)


def _final_self_city_count(row: dict[str, Any]) -> int:
    force_id = int(row.get("selected_force_id", -1))
    summary = str(row.get("final_force_summary", "") or "")
    match = re.search(rf"(?:^|, ){force_id}:[^,]*? ([0-9]+)城", summary)
    if not match:
        return 0
    return int(match.group(1))


def aggregate_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_strategy: dict[str, dict[str, Any]] = {}
    for row in rows:
        strategy = f"{row['strategy']} [{row.get('difficulty', 'normal')}/{row.get('history_mode', 'shijitsu')}]"
        bucket = by_strategy.setdefault(strategy, {
            "runs": 0,
            "selected_wins": 0,
            "timeouts": 0,
            "avg_months": 0.0,
            "avg_battles": 0.0,
            "avg_actions": 0.0,
        })
        bucket["runs"] += 1
        bucket["selected_wins"] += 1 if bool(row.get("selected_won")) else 0
        bucket["timeouts"] += 1 if bool(row.get("timeout")) else 0
        bucket["avg_months"] += int(row.get("months_run", 0))
        bucket["avg_battles"] += int(row.get("battle_count", 0))
        bucket["avg_actions"] += int(row.get("action_count", 0))
    for bucket in by_strategy.values():
        runs = max(1, int(bucket["runs"]))
        bucket["win_rate"] = bucket["selected_wins"] / runs
        bucket["timeout_rate"] = bucket["timeouts"] / runs
        bucket["avg_months"] = bucket["avg_months"] / runs
        bucket["avg_battles"] = bucket["avg_battles"] / runs
        bucket["avg_actions"] = bucket["avg_actions"] / runs
    paired: list[dict[str, Any]] = []
    key_map: dict[tuple[int, int, str, str], dict[str, dict[str, Any]]] = {}
    for row in rows:
        key = (int(row["scenario_id"]), int(row["selected_force_id"]), str(row["difficulty"]), str(row.get("history_mode", "shijitsu")))
        key_map.setdefault(key, {})[str(row["strategy"])] = row
    for (sid, fid, difficulty, history_mode), pair in sorted(key_map.items()):
        fast = pair.get("player_fast_unify")
        com = pair.get("com_builtin")
        if fast is None or com is None:
            continue
        paired.append({
            "scenario_id": sid,
            "force_id": fid,
            "difficulty": difficulty,
            "history_mode": history_mode,
            "force_name": fast.get("selected_force_name", com.get("selected_force_name", "")),
            "fast_won": bool(fast.get("selected_won")),
            "com_won": bool(com.get("selected_won")),
            "fast_months": int(fast.get("months_run", 0)),
            "com_months": int(com.get("months_run", 0)),
            "fast_battles": int(fast.get("battle_count", 0)),
            "com_battles": int(com.get("battle_count", 0)),
            "fast_final_cities": _final_self_city_count(fast),
            "com_final_cities": _final_self_city_count(com),
            "month_delta_fast_minus_com": int(fast.get("months_run", 0)) - int(com.get("months_run", 0)),
        })
    return {
        "run_count": len(rows),
        "case_count": len(key_map),
        "strategies": by_strategy,
        "paired": paired,
    }


def summary_markdown(summary: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    lines = [
        "# 策略矩阵比较汇总",
        "",
        "## 总览",
        "",
        f"- 组合数: {summary['case_count']}",
        f"- 运行数: {summary['run_count']}",
        "- 两种策略: player_fast_unify, com_builtin",
        "- 难度字段: normal=0, advanced=2；当前 runtime 将难度字节接入年度经济与训练结算，COM 战略目标选择本身按已复刻的 ROM 入口运行。",
        "",
        "## 策略统计",
        "",
        "| 策略 | 运行数 | 主角统一数 | 主角胜率 | 超时数 | 平均月数 | 平均战斗数 | 平均动作数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for strategy, bucket in sorted(summary["strategies"].items()):
        lines.append(
            f"| {strategy} | {bucket['runs']} | {bucket['selected_wins']} | {bucket['win_rate']:.2%} | "
            f"{bucket['timeouts']} | {bucket['avg_months']:.1f} | {bucket['avg_battles']:.1f} | {bucket['avg_actions']:.1f} |"
        )
    lines.extend([
        "",
        "## 逐主角结果",
        "",
        "| 剧本 | 主角 | 难度 | 史实/假想 | 外部策略 | COM策略 | 外部月数 | COM月数 | 外部战斗 | COM战斗 | 外部城数 | COM城数 |",
        "|---:|---|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for row in summary["paired"]:
        mode_label = HISTORY_MODE_LABELS.get(str(row.get("history_mode", "shijitsu")), str(row.get("history_mode", "")))
        lines.append(
            f"| {row['scenario_id']} | {row['force_id']}:{row['force_name']} | {row['difficulty']} | {mode_label} | "
            f"{'胜' if row['fast_won'] else '负'} | {'胜' if row['com_won'] else '负'} | "
            f"{row['fast_months']} | {row['com_months']} | {row['fast_battles']} | {row['com_battles']} | "
            f"{row['fast_final_cities']} | {row['com_final_cities']} |"
        )
    lines.extend([
        "",
        "## 输出文件",
        "",
    ])
    for row in rows:
        lines.append(f"- {row['scenario_id']} {row['selected_force_name']} {row['strategy']}: {row['doc_path']}")
    lines.append("")
    return "\n".join(lines)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare external player and builtin COM strategies.")
    parser.add_argument("--out-dir", default="strategy_reports", help="Report output directory.")
    parser.add_argument("--scenario", type=int, action="append", help="Scenario id to run. Repeatable.")
    parser.add_argument("--force", type=int, action="append", help="Force id to run. Repeatable.")
    parser.add_argument("--strategy", choices=STRATEGIES, action="append", help="Strategy to run. Repeatable.")
    parser.add_argument("--difficulty", choices=DIFFICULTY_CHOICES, default="normal")
    parser.add_argument("--history-mode", choices=HISTORY_MODE_CHOICES, default="shijitsu", help="史实(shijitsu)/假想(kasou)/both: toggle 0x0808937C scenario random setup and the scheduled-death gate for explicit lifespan data.")
    parser.add_argument("--max-months", type=int, default=420)
    parser.add_argument("--max-months-in-doc", type=int, default=9999)
    parser.add_argument("--progress-months", type=int, default=12, help="Print in-case progress every N months; 0 disables it.")
    parser.add_argument("--list-cases", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Reuse existing per-case JSON reports in the output directory.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    cases = enumerate_cases()
    if args.scenario is not None:
        allowed = {int(x) for x in args.scenario}
        cases = [c for c in cases if int(c["scenario_id"]) in allowed]
    if args.force is not None:
        allowed = {int(x) for x in args.force}
        cases = [c for c in cases if int(c["force_id"]) in allowed]
    if args.list_cases:
        print(json.dumps(cases, ensure_ascii=False, indent=2))
        return 0
    strategies = tuple(args.strategy or STRATEGIES)
    difficulties = ("normal", "advanced") if args.difficulty == "both" else (str(args.difficulty),)
    history_modes = ("shijitsu", "kasou") if args.history_mode == "both" else (str(args.history_mode),)
    out_dir = Path(args.out_dir)
    rows: list[dict[str, Any]] = []
    total = len(cases) * len(strategies) * len(difficulties) * len(history_modes)
    done = 0
    com_cache: dict[tuple[int, str, str], Any] = {}
    for case in cases:
        for difficulty in difficulties:
            for history_mode in history_modes:
                for strategy in strategies:
                    done += 1
                    if args.resume:
                        existing = read_case_summary(out_dir, case, str(strategy), str(difficulty), str(history_mode))
                        if existing is not None:
                            print(
                                f"[{done}/{total}] resume scenario={case['scenario_id']} {case['scenario_title']} "
                                f"force={case['force_id']} {case['force_name']} strategy={strategy} difficulty={difficulty} history={history_mode}",
                                flush=True,
                            )
                            rows.append(existing)
                            continue
                    print(
                        f"[{done}/{total}] scenario={case['scenario_id']} {case['scenario_title']} "
                        f"force={case['force_id']} {case['force_name']} strategy={strategy} difficulty={difficulty} history={history_mode}",
                        flush=True,
                    )
                    if str(strategy) == "com_builtin":
                        cache_key = (int(case["scenario_id"]), str(difficulty), str(history_mode))
                        if cache_key not in com_cache:
                            print(
                                f"  running shared COM world scenario={case['scenario_id']} difficulty={difficulty} history={history_mode}",
                                flush=True,
                            )
                            com_cache[cache_key] = run_com_scenario(
                                scenario_id=int(case["scenario_id"]),
                                difficulty=str(difficulty),
                                history_mode=str(history_mode),
                                max_months=int(args.max_months),
                            )
                        result = retarget_com_result(com_cache[cache_key], case)
                    else:
                        result = run_case(
                            scenario_id=int(case["scenario_id"]),
                            force_id=int(case["force_id"]),
                            strategy=str(strategy),
                            difficulty=str(difficulty),
                            history_mode=str(history_mode),
                            max_months=int(args.max_months),
                            progress_interval=int(args.progress_months),
                        )
                    rows.append(write_case_outputs(out_dir, case, result, str(history_mode), max_months_in_doc=int(args.max_months_in_doc)))
    summary = aggregate_summary(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps({"summary": summary, "runs": rows}, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    (out_dir / "summary.md").write_text(summary_markdown(summary, rows), encoding="utf-8")
    print(f"SUMMARY={out_dir / 'summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
