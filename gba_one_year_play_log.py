"""One year of a new game, played by the automatic player, and the player's log of it.

The game is the one ``run_game.py`` plays: ``NativeGame`` starts it through the start menus, ``FastUnifyPlayer`` presses the keys.
Three files are written: ``<name>.jsonl``, what the game showed, asked and was answered; ``<name>.md``, the same to read;
``<name>.diagnostic.jsonl``, the random word, the orders of the automatic player and the forces of every month.
The log then goes through the checks of ``play_log_audit``.  No ROM is opened.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

import gba_local_files

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "rom_free_csv_runtime"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=ROOT / "play_logs")
    parser.add_argument("--scenario", type=int, default=1, choices=range(6), metavar="0..5")
    parser.add_argument("--force", type=int, default=2, help="the number of the ruler the automatic player takes")
    parser.add_argument("--difficulty", choices=("normal", "advanced"), default="normal")
    parser.add_argument("--history-mode", choices=("shijitsu", "kasou"), default="shijitsu")
    parser.add_argument("--seed", type=int, default=1, help="the random word at 0x020111BC before the start menus")
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--language", choices=("chs", "cht", "ja", "en"), default="chs")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    sys.path.insert(0, str(RUNTIME))
    os.environ["ROTK4_LANG"] = args.language
    import play_log_audit as audit
    import run_game

    run_game._install_rom_forbid_hooks()
    strategy, play_log = audit.auto_player_strategy, audit.play_log
    args.out_dir.mkdir(parents=True, exist_ok=True)
    page = args.out_dir.resolve() / f"scenario_{args.scenario}_force_{args.force:02d}_{args.difficulty}_{args.history_mode}_{args.seed}.md"
    path = page.with_suffix(".jsonl")
    path.unlink(missing_ok=True)
    state = audit.cartridge_save.boot_state()
    audit.scenario_data.load_scenario_08086d6c(state, args.scenario)
    state.gba_rng_seed_word_020111bc = args.seed
    log = play_log.PlayLog(path)
    with audit.speaking(args.language):
        result = strategy.run_external_player_strategy(
            state, args.force, scenario_id=args.scenario, difficulty=args.difficulty, history_mode=args.history_mode, seed=args.seed, max_months=args.months, play_log=log,
        )
        log.close()
        records = play_log.read_records(path)
        page.write_bytes(play_log.report(records).encode("utf-8"))
        page.with_suffix(".diagnostic.jsonl").write_bytes(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in strategy.diagnostic_records(result)).encode("utf-8"))
        faults = audit.faults_of(path)
    families = Counter(record["event_type"] for record in records)
    print(f"{result.months_run} months, {len(records)} records, {sum(record['kind'] == 'ask' for record in records)} answers, {path.stat().st_size} bytes: {path}")
    print("  " + ", ".join(f"{name} {count}" for name, count in sorted(families.items())))
    return gba_local_files.finish("gba_one_year_play_log", f"the log of {result.months_run} months", (), faults)


if __name__ == "__main__":
    raise SystemExit(gba_local_files.ended("gba_one_year_play_log", main))
