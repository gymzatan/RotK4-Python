# Current Closure Tasks

This file is the live task ledger. It describes current state only; it is not a
change log. Every implementation iteration must update it before the final
report for that iteration.

## Required iteration workflow

At the start of each iteration:

1. Read `PROJECT_STATUS.md`, this file, and the relevant technical document.
2. Select exactly one primary closure boundary.
3. Replace the “Current iteration” section with that boundary, expected
   evidence, intended files, and verification commands.
4. Confirm that any concurrently started jobs are mutually independent.

During the iteration:

1. Collect ROM-address or runtime-state evidence before changing behavior.
2. Do not add guessed fallback logic.
3. Preserve RNG call count and order unless ROM evidence proves a change.
4. Add focused fixtures for every newly closed branch.
5. Update the relevant documentation when implementation changes.

Before ending the iteration:

1. Record actual pass/fail output, not an intended result.
2. Move a task to “Closed boundaries” only if its explicit acceptance criteria
   are met.
3. Remove obsolete statements instead of appending history.
4. Ensure no stale “in progress” state remains.
5. Update `PROJECT_STATUS.md` if a subsystem status changed.

## Current iteration

- Boundary: publish the clean collaboration repository to GitHub.
- State: complete. The private collaboration repository is published at
  `https://github.com/gymzatan/RotK-GBA-Decompilation`; local `main` and
  `origin/main` both point to `0e9c97a`. Collaborator access for `madeye`
  remains pending until the GitHub invitation is sent.
- Expected artifacts: public README, progress document, task ledger, handoff,
  collaboration guide, architecture, testing, logging, and ROM-research docs;
  selected source, tests, and CSV runtime data; no ROM or generated output.
- Current content audit: 164 files, approximately 14.6 MiB, 68 root Python
  files, 42 runtime Python files, and 33 runtime data files; forbidden-file
  count 0 and generated/junk-directory count 0.
- Direct passes: CSV game-data audit; player-text audit; war-flow UI audit;
  war-launch matrix audit with 210 cases; battle UI audit; battle interactive
  flow audit; battle save/load audit.
- Local prerequisite result: `battle_gameplay_audit.py` was not run because the
  clean repository intentionally has no `Sangokushi (Japan).gba`.
- Regression state: source-only py_compile and package import are 68/68; only
  12/19 entrypoints currently pass. The failing entrypoints are
  `gba_save_schema_regression.py`, `gba_quality_corpus.py`,
  `gba_playthrough_regression.py`, `gba_rng_fixture_regression.py`,
  `gba_wram_snapshot_corpus.py`, `gba_save_payload_corpus.py`, and
  `gba_manual_parity_regression.py`; they expose missing local fixtures and an
  expected source-entrypoint matrix size/hash drift that must be reviewed
  before any rebaseline.
- Focused strategic result: not run in the clean repository because local
  extracted `range_039_src_081E192C_u16le.tsv` is absent; no fallback or
  extracted asset was added.
- Git state: `main` tracks `origin/main`, the published tree contains the full
  selected reconstruction source, and the worktree is clean before this ledger
  update.
- Remaining collaboration action: invite `madeye` to the private repository and
  record the resulting GitHub invitation state.
- Next primary closure boundary after collaboration setup: prove COM neutral or
  empty-city behavior without restoring `_decide_neutral_expansion`.

## Open tasks

### Prove COM neutral or empty-city behavior

State: open.

Known evidence:

- Direct callers of `0x08092564`: `0x08012946`, `0x08015338`, `0x08092C3A`.
- The first belongs to a COM same-owner transfer path.
- The latter two belong to player/command/UI movement paths.
- No proven global COM neutral-city receive path has been identified.

Work required:

- Trace owner writes, force city-chain append/remove calls, and callers around
  the COM city-buffer tail.
- Instrument long runs to classify every owned-to-neutral and
  neutral-to-owned transition by caller and event.
- Produce either an executable original COM path or a bounded proof that no
  such path exists in the relevant strategic dispatcher.

Forbidden solution:

- Do not re-enable `_decide_neutral_expansion` in the faithful
  `allow_war=True` COM path without ROM evidence.

Acceptance:

- Address-level documentation.
- Deterministic focused fixture.
- Strategic smoke passes.
- Long-run transition report has no unexplained neutral claims.

### Reconstruct `0x0808937C` candidate table

State: open.

Work required:

- Identify row width, field types, sentinels, owner, and lifetime.
- Identify all producers and consumers.
- Explain mask interaction with `0x08062260` and `0x0806202C`.
- Identify exactly how `force+0x08/+0x09` are selected and written.
- Preserve tie-breaking and RNG order.

Acceptance:

- Field-by-field table model.
- ROM xref evidence for every field and write.
- Fixtures for empty, one-candidate, multi-candidate, alliance, active-war,
  wandering, and force-collapse cases.
- Runtime diagnostics can explain every target-slot change.

### Close strategic target planning

State: open; depends on the candidate table.

Work required:

- Connect candidate generation, target scoring, target modes, diplomacy state,
  contact/war flags, relations, alliances, geography, and slot writes.
- Determine update cadence and all early-return gates.
- Verify that stale scenario-load targets are replaced under changing borders.

Acceptance:

- `slot_first`, `slot_last`, `slot_uniques`, `target_modes`, and
  `selected_targets` are fully explainable in fixed-seed diagnostics.
- No invented repointing heuristic exists in `com_builtin`.
- Multi-year runs show behavior driven by the reconstructed planner.

### Close battlefield COM decisions

State: open at subsystem level.

Work required:

- Identify the battlefield COM dispatch root and per-unit iteration order.
- Reconstruct action class selection and priority.
- Reconstruct movement destination and route scoring.
- Reconstruct attack and strategy target selection and tie-breaking.
- Reconstruct retreat, wait, failure, and battle-end branches.
- Verify RNG consumption for each branch.

Acceptance:

- Every emitted COM action carries an address-backed decision trace.
- Fixed snapshots produce deterministic action sequences.
- Tactical regression covers contact, ranged, siege, strategy, retreat, and
  no-action states.
- Emulator comparison has no unexplained action-class or target mismatch for
  the covered fixtures.

### Complete player-visible event logging

State: open at subsystem level.

Work required:

- Use the schema in `docs/LOGGING_REQUIREMENTS.md`.
- Route visible events from annual, strategic, diplomacy, city, officer,
  battle, capture, and force-lifecycle code.
- Keep simulation input and game-visible output in the clean log.
- Keep diagnostics in a separate debug artifact.

Required event families:

- Disasters and annual events.
- Other-force alliances, peace, declarations, and diplomacy.
- Force collapse, succession, ruler/officer death.
- Capture, release, recruitment, surrender, movement.
- City ownership and governor changes.
- War launch, tactical actions, retreat, result, and prisoners.
- Timed-task completion and visible reports.

Acceptance:

- Event-family fixtures include text and structured records.
- No truncated actor or target names.
- No internal scores, raw state, Python field names, or ROM addresses in the
  player log.
- A one-year and a complete-run log pass the log audit.

### Complete normal and advanced difficulty reconstruction

State: open.

Work required:

- Find every read of the difficulty byte.
- Classify all effects on economy, training, commands, strategic COM,
  battlefield COM, events, and presentation.
- Add fixed-state paired fixtures.

Acceptance:

- Every known difficulty-dependent branch is documented by address.
- Paired tests show the expected difference and unchanged unrelated state.
- Equivalent strategy matrices are produced for both difficulties.

### Finish the external automated player policy

State: open; do after GBA COM boundaries above are stable.

Work required:

- Declare and enforce either player-visible or omniscient information access.
- Document the war score and every policy module.
- Cover supply, neutral reception, city rotation, training, manufacturing,
  flood control, defense, and route planning.
- Keep external decisions visibly separate from GBA COM traces.

Acceptance:

- Information boundary is tested.
- Scoring inputs appear in a debug artifact, not the player log.
- All scenarios and initial rulers finish under the defined policy or produce
  a classified, reproducible failure.

### Run the final strategy comparison matrix

State: waiting on COM, logging, difficulty, and external-policy closure.

Required matrix:

- Every scenario.
- Every initial ruler.
- `com_builtin` and `player_fast_unify`.
- Normal and advanced difficulty.
- Historical and hypothetical modes when the scenario supports both.

Required output:

- One Markdown and one structured report per run.
- File name contains scenario, ruler, strategy, difficulty, and history mode.
- Aggregate win rate, timeout rate, months, battles, actions, cities, and event
  counts.
- Explicit statement that the external strategy is not GBA COM.

Generated reports remain release artifacts or local output; do not commit the
entire matrix to the source repository unless maintainers explicitly choose a
small canonical fixture set.

### Close remaining UI and hardware-facing boundaries

State: open beyond the current strategic/war stage.

Work required:

- Input callbacks and retry/cancel state machines.
- Tilemap, text-object, OAM, palette, DMA, VRAM, and frame timing effects.
- Registration, startup, storage, and transition flows.
- Emulator differential fixtures.

Acceptance:

- Each boundary is closed separately with explicit raw-state inputs.
- No generic presenter fallback substitutes for undecoded state.

## Closed boundaries

The authoritative detailed list and exclusions are in `PROJECT_STATUS.md`.
Current closed or locally closed items include:

- Shared strategic COM turn entry.
- Force target-field reading and force-collapse target cleanup.
- `0x0808E2AC -> 0x08015DEC` target-city resolution.
- `0x0808F100` source-city filtering.
- Exclusion of the legacy neutral expansion shell from faithful COM.
- `0x0808ACD4` wandering flag-raise target selection.
- `0x0808AE54` wandering landing selection.
- CITY four-domain editor behavior within its stated scope.
- Local active-war launch gates, formation staging, and carried-resource
  initialization within their stated scopes.

Do not shorten this list to “strategic AI complete” or “battle complete.”

## Verification record

Known focused source-workspace results, where local extracted fixtures exist:

```text
strategic and ruler-command focused smoke: problem_count 0
all-scenario turn regression: ok=True, scenarios=6, months=72,
entries=5, expected=5/5, rng_call_count=161116
```

Clean-repository direct results:

```text
forbidden files: 0
generated/junk directories: 0
CSV game data audit: OK, entries=32, six scenarios
player text source audit: OK
war flow UI audit: OK
war launch matrix audit: OK, checked=210
battle UI audit: OK
battle interactive flow audit: OK
battle save/load audit: OK
source-only py_compile: 68/68
source-only package import: 68/68
source-only entrypoints: 12/19
```

Tests requiring a local ROM or extracted fixtures are not claimed as passing in
the clean repository. Hash-regression mismatches are current open baseline work;
do not update expected hashes until the corresponding state change is reviewed.

## Claims that are currently prohibited

- Strategic COM is fully reconstructed.
- Battlefield COM is fully reconstructed.
- All player-visible events are logged.
- Normal and advanced difficulty are fully explained.
- Current strategy matrices satisfy unification acceptance.
- A locally closed helper means its full subsystem is complete.
- The project is a complete reconstruction of the entire GBA ROM.
