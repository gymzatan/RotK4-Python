# New Session Handoff

Use this document to start a new Codex or human reconstruction session.

## Repository

- Private repository:
  `https://github.com/gymzatan/RotK-GBA-Decompilation`
- Working branch: `main`
- Accept the GitHub collaborator invitation before cloning.
- Work only inside a clone of this repository. Do not continue development in
  an older source workspace and do not bulk-copy an older tree into the clean
  clone.

Initial checkout:

```powershell
git clone https://github.com/gymzatan/RotK-GBA-Decompilation.git
Set-Location .\RotK-GBA-Decompilation
git switch main
git pull --ff-only
git status --short --branch
```

## Objective

Continue the address-backed Python reconstruction until the selected boundary
is genuinely closed. Do not treat playable behavior, a passing smoke test, or a
compatible model as proof of complete GBA parity.

Maintain this long-running goal:

> Close the current strategic COM, battlefield COM, player-visible event log,
> difficulty differences, and strategy-comparison stage completely. Update the
> task ledger, implementation documentation, and actual verification results
> during every iteration while keeping the GitHub collaboration repository
> clean and reproducible.

## Mandatory first reads

Read these files in order:

1. `AGENTS.md`
2. `README.md`
3. `PROJECT_STATUS.md`
4. `TASKS.md`
5. `HANDOFF.md`
6. `CONTRIBUTING.md`
7. `docs/ARCHITECTURE.md`
8. `docs/STRATEGY_AND_BATTLE_STATUS.md`
9. `docs/TESTING.md`
10. `docs/ROM_RESEARCH_GUIDE.md`
11. `docs/LOGGING_REQUIREMENTS.md`

Do not start implementation before completing this reading sequence.

## Non-negotiable rules

- Do not implement fallback behavior unless the user or maintainer explicitly
  designed it.
- Do not invent balance constants, target scores, RNG calls, or tie-breakers.
- Do not start concurrent jobs until their mutual independence is confirmed.
- Do not use `nul` in commands.
- Do not add ROMs, emulator saves, extracted binary assets, generated reports,
  caches, or private traces to Git.
- Preserve existing work. Do not reset or revert changes you did not create.
- Use `apply_patch` for manual edits.
- Update documentation after approved implementation changes.
- Keep current documentation current; remove obsolete statements and do not
  append a change history.
- Do not use version labels or numbered priority shorthand in code or docs.

## Required iteration loop

Before implementation:

1. Select one primary open boundary from `TASKS.md`.
2. Update `TASKS.md` “Current iteration” with the boundary, evidence target,
   expected files, and verification commands.
3. Locate the relevant Python entry points and existing tests.
4. Locate ROM evidence using the contributor's own ROM without copying the ROM
   into this repository.

During implementation:

1. Record exact addresses, callers, callees, raw fields, sentinels, branch
   conditions, and RNG calls.
2. Implement only the evidenced boundary.
3. Add deterministic tests for success, failure, ties, sentinels, and raw-state
   synchronization where applicable.
4. Keep player output separate from diagnostic traces.

Before finishing:

1. Run focused tests.
2. Run the broader regression appropriate to the blast radius.
3. Update `PROJECT_STATUS.md` if status changed.
4. Update `TASKS.md` with actual results and the next open boundary.
5. Update the relevant technical document.
6. Verify no forbidden files are staged.
7. Report what is closed, what remains open, and the exact test evidence.

## Recommended next boundary

Start with COM neutral or empty-city behavior unless new evidence makes another
task a dependency.

Known starting evidence:

- Direct callers of `0x08092564`: `0x08012946`, `0x08015338`, `0x08092C3A`.
- `0x08012946` is associated with the COM same-owner transfer chain.
- `0x08015338` and `0x08092C3A` are associated with player/command/UI movement.
- No proven global COM neutral-city receive path has been found.
- The faithful `allow_war=True` COM path intentionally does not call the old
  `_decide_neutral_expansion` compatibility shell.

Expected next-session output:

- Bounded xref evidence around city-owner writes and force city-chain changes.
- Runtime transition instrumentation for neutral ownership changes.
- Either the original COM path and a focused implementation, or a defensible
  proof that the path is absent in the relevant dispatcher.
- Updated `TASKS.md`, `PROJECT_STATUS.md`, and technical notes.

## Important module identity

The runtime package shell loads strategic AI as:

```text
rotk_game.data.strategic_ai
```

Instrumentation must patch that module object. Patching
`rotk_game.game.strategic_ai` creates a separate module object and will not
observe the turn-manager path.

## Common commands

Run the standalone runtime:

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py
```

Run CSV data audit:

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

Run focused strategic COM instrumentation with a locally supplied ROM:

```powershell
Set-Location .\rom_free_csv_runtime
python -S _diag_com_war_current_codex.py
```

The diagnostic helper is not part of the clean repository unless deliberately
promoted into a maintained test. Prefer a maintained audit module over adding
new one-off `_diag` files.

Run strict verification:

```powershell
Set-Location ..
python -S .\gba_strict_verify.py
```

Run the turn regression:

```powershell
Set-Location ..
python -S .\gba_turn_regression.py
```

Run a short COM strategy case:

```powershell
Set-Location .\rom_free_csv_runtime
python -S strategy_comparison.py --out-dir _local_diag --scenario 0 --force 11 --strategy com_builtin --difficulty advanced --history-mode shijitsu --max-months 36 --progress-months 0
```

The `_local_diag` directory is ignored and must not be committed.

## Current truth that must survive context loss

- The playable external strategy is not the GBA COM.
- The modeled GBA COM is not fully reconstructed.
- Target city and source city local chains are substantially closed, but target
  planning is not.
- Battlefield mechanics are playable and regression covered, but battlefield
  COM parity is not closed.
- Some events are implemented, but player-visible event logging is not complete.
- Difficulty affects some paths, but its full ROM behavior is not inventoried.
- The current strategy matrix does not demonstrate successful unification.
