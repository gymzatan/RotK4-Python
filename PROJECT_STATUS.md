# Reconstruction Progress

This document is the authoritative current progress statement for the public
collaboration repository. Detailed reverse-engineering notes may contain more
addresses, but they do not override the status classifications here.

## Scope and completion language

The project has two distinct objectives:

1. Reconstruct a playable, ROM-free Python runtime whose behavior is backed by
   GBA code and data.
2. Reconstruct all internally observable GBA logic, including strategic COM,
   battlefield COM, commands, events, save/load, UI state machines, and runtime
   data structures.

The first objective is substantially implemented. The second is not complete.

Status terms in this repository have strict meanings:

- **Closed**: the stated boundary has an identified source or address chain, an
  executable Python path, focused verification, and no currently known gap
  inside the explicitly stated scope.
- **Locally closed**: a helper or sub-chain is closed, but an upstream planner,
  downstream consumer, presenter, or integration path remains open.
- **Implemented and covered**: Python behavior exists and has tests, but exact
  ROM parity has not been proved for the whole behavior.
- **Open**: evidence, implementation, integration, or verification is missing.

“Closed” never propagates automatically to a parent subsystem. A closed target
resolver does not make the strategic AI complete; a passing battle scenario
does not make the battlefield COM exact.

## Current project snapshot

The repository contains:

- A standalone CSV-only runtime in `rom_free_csv_runtime/`.
- Six scenario data sets and 43-city runtime data in readable CSV form.
- Python models for city, officer, force, scenario, annual, command, diplomacy,
  military, battle, save/load, localization, and presentation state.
- ROM-address audit helpers and regression programs.
- A strategy-comparison driver for the external automated player and modeled
  GBA COM.
- Large address-oriented research notes under `docs/`.

The repository does not contain and must not receive:

- The original ROM or other cartridge dumps.
- Emulator saves or save states.
- Extracted graphics, audio, or binary asset packages.
- Generated strategy matrices, play logs, diagnostic directories, caches, or
  local one-off traces.

## Status matrix

| Area | Status | What is usable now | Main remaining boundary |
|---|---|---|---|
| CSV runtime and scenario loading | Implemented and covered | Standalone launch, six scenarios, readable game data | Whole-ROM fidelity is broader than runtime loading |
| Runtime structures and raw mirrors | Implemented and covered | City/officer/force/profile fields and many raw helpers | Full structure ownership and every transient work area |
| City and personnel commands | Implemented and covered | Playable command surface and many address-backed formulas | Full UI/presenter parity and unresolved command-specific edges |
| CITY four-domain policy editor | Closed within stated editor scope | Agriculture, flood control, commerce, technology investment/officer editing | COM and external-policy choice of domains |
| Annual economy and timed work | Implemented and covered | Annual processors and task completion paths | Complete event presentation and difficulty audit |
| Diplomacy and strategy commands | Locally closed in many command paths | Native-address packets and executable command surfaces | Full COM planner and all presentation state machines |
| Strategic COM turn entry | Closed as an orchestration boundary | Shared COM world invokes faithful COM entry | Internal planner remains incomplete |
| Strategic COM war launch chain | Locally closed | Target slots, gates, target city, source city, formation staging | Candidate-table and target-slot planning |
| Neutral or empty-city COM behavior | Open | Legacy guessed fallback is disabled | Find or disprove the original COM receive/claim path |
| Battle terrain/init/route/move | Implemented and regression covered | Playable tactical map and movement | Emulator parity for every transient/UI state |
| Battle commands and resolution | Implemented and regression covered | Attacks, tactics, engineering, retreat, settlement | Complete address-level coverage for every branch |
| Battlefield COM | Open at subsystem level | Tactical scenario model and regression fixtures exist | Exact action ordering, scoring, targets, retreat, and RNG parity |
| Save/load and RNG continuation | Implemented and regression covered | Runtime save/load and RNG seed restoration | Full cartridge storage/UI parity |
| Text/localization/UI presenters | Implemented with many local closures | Multilingual runtime and many decoded presenter helpers | Complete frame/input/DMA/VRAM equivalence |
| Player-visible event log | Open at subsystem level | Some annual and strategic events are recorded | Every visible event, clean schema, no diagnostics |
| Difficulty behavior | Partially implemented | Difficulty byte affects some economy/training paths | Complete normal/advanced behavioral inventory and comparison |
| Automated strategy comparison | Implemented as a tool | Per-force Markdown/JSON and summary generation | Full scenario matrix after AI and logging closure |
| Whole-ROM reconstruction | Open | Large address-backed coverage exists | Many planners, presenters, UI, battle AI, and transient state paths |

## Closed boundaries

### Strategic COM execution entry

Scope:

- `com_builtin` means all non-player forces run in one shared world.
- The turn path invokes
  `execute_strategic_com_turn(state, force, rng, allow_war=True)`.
- The runtime imports the strategic module through
  `rotk_game.data.strategic_ai`; instrumentation must patch that exact module
  object.

Evidence:

- `turn_manager.py` and `game_loop.py` contain the shared entry.
- `gba_strict_verify.strategic_com_smoke()` checks the active-war entry path.

Exclusion:

- This closes only the orchestration boundary. It does not close the internal
  COM planner.

### Force target fields and collapse cleanup

Scope:

- `force+0x08`: COM alliance target.
- `force+0x09`: COM attack target.
- `force+0x02`: head city.
- Helpers:
  `_force_com_alliance_target_08060a88`,
  `_force_com_attack_target_08060ad8`, and
  `_force_head_city_08060a40`.
- When a force loses all cities or collapses, references to it in other
  forces' `+0x08/+0x09` slots are cleared and raw bytes are synchronized.

Evidence:

- Focused strategic smoke coverage.
- The latest recorded all-scenario turn regression passed for six scenarios
  and 72 months with the expected five manifest entries.

Exclusion:

- The routine that fully plans and periodically rewrites these fields remains
  open.

### Strategic COM target-city resolver

Scope:

- Wrapper `0x0808E2AC` and resolver `0x08015DEC`.
- Iterates the current force's ordered cities.
- Reads neighbor slots through `0x080AAACC`.
- Filters for the selected target force.
- Records source rows, candidate counts, positive scores, best score,
  `0x020101B8`, and `0x0200E26C` selection state.

Python entry points:

- `_resolve_gba_com_attack_target_city_0808e2ac`
- `_resolve_gba_com_attack_target_city_08015dec`

Exclusion:

- The resolver does not repair an unsuitable upstream target-force slot.

### Strategic COM source-city filter

Scope:

- `0x0808F100` source candidates are adjacent to the target city.
- A source must belong to the current force.
- It must pass the `0x080AA790` blocked-state check.
- It must have valid `0x080A8724` soldiers.
- It must satisfy the `0x080D058C(0x20)` selector gate.

Python entry point:

- `_source_candidates_0808f100`

Exclusion:

- This does not close later battlefield decisions.

### Legacy neutral expansion is excluded from faithful COM

Scope:

- The `allow_war=True` COM path does not use the old
  `_decide_neutral_expansion` compatibility shell.
- It does not fabricate a neutral-city officer move or silently claim a city.

Evidence:

- `gba_strict_verify.strategic_com_smoke()` asserts that the neutral target is
  unchanged and no legacy `move_officer` action is recorded.

Exclusion:

- This is not proof that the original game has no other neutral-city path.
  Locating or disproving that path is still an open task.

### Wandering flag-raise target selector `0x0808ACD4`

Scope and order:

1. Use the original pending city if it is unowned.
2. Otherwise choose an adjacent same-force city with the most food.
3. Otherwise choose an adjacent unowned city.
4. Otherwise fail.

Python entry points:

- `commands.gba_wander_select_flag_raise_city`
- `commands.cmd_gba_wander_flag_raise_apply`

The obsolete global-neutral fallback is excluded and must not be restored.

### Wandering landing selector `0x0808AE54`

Scope:

- Scans the base city and `0x080AAACC` neighbor slots.
- First random pool: owner differs from the subject force.
- Second random pool: all scanned cities.
- Final ROM branch: `0x08071500(0x2B)`.

Python entry point:

- `commands.gba_wander_random_fallback_select_city_0808ae54`

Exclusion:

- Upper callers `0x0808B064` and `0x0808C812` still have side effects outside
  this selector's boundary.

### CITY four-domain editor

Scope:

- Agriculture, flood control, commerce, and technology domains.
- Investment editing.
- Zero to two assigned officers per domain.
- Duplicate and city-membership checks.
- Staging, dirty check, confirmation, cancellation, and commit.

Python entry points:

- `commands.gba_city_policy_editor_state_machine`
- `commands.cmd_city_policy_set_officers`
- `commands.cmd_city_policy_set_investment`

Exclusion:

- This does not prove that either automated strategy chooses flood control at
  the same times as the original COM.

## Locally closed or implemented strategic paths

### Active-war and alliance entry chain

The executable local chain covers parts of:

```text
0x08019BDE -> 0x08071468(0x1E)
             -> 0x0808F630
             -> 0x0808F528
             -> 0x0808F1D8
```

Covered gates include:

- Current force has a head city.
- Current force does not already have the active-war flag.
- The 30-percent upper random gate succeeds.
- `force+0x08/+0x09` produces a target.
- Target force exists and differs from the current force.
- Target force has a head city.
- Alliance term and contact/war flags permit the selected mode.
- Target city resolver produces a city.
- Source candidate filter produces a source.
- Directed relation and source-soldier gates pass.

The chain also has local implementation for:

- `0x080AFA4C -> 0x080C50D8` COM auto-confirm source selection.
- `0x080B8E10` COM unit-row formation surface.
- `0x0808F1D8` carried-resource initialization currently decoded as gold 0,
  food 1 when available, ram 0, and catapult 0, without an RNG call in that
  resource block.

This chain remains locally closed because target-slot planning and battlefield
COM behavior are open.

### Force candidate count and filter

`_force_candidate_count_08062260` and
`_force_candidate_filter_0806202c` are executable and used by the active-war
gate. Their local mask behavior is modeled. The broader `0x0808937C`
candidate-table producer/consumer relationship is not fully reconstructed, so
the subsystem remains open.

### Annual and strategic events

Implemented and smoke-covered local processors include:

- Rebellion with the D0 native anchor.
- Desertion/wandering with the D0 native anchor.
- The `CE:8505/D3:8E7C` annual special-event processor surface.
- Storage of annual event records on game state.

These do not close presentation or logging for every event visible in the GBA
game.

## Implemented and regression-covered runtime areas

The following areas have executable behavior and focused tests. They are not
declared whole-ROM exact unless a narrower closed boundary above says so.

### Data and structures

- CSV scenario loading for six scenarios.
- City, force, officer, profile, and battle records.
- Raw runtime mirrors and encode/decode helpers.
- Runtime game-data manifest checks.
- Scenario normalization and ownership chains.

### Commands

- City policy editing and timed-task assignment.
- Recruitment, conscription, training, manufacturing, rewards, and food grants.
- Military move, transport, formation, and war launch surfaces.
- Diplomacy, intelligence, visit, request, information, and ruler commands.
- Merchant/market branch and assignment reports.

### Battle

- Terrain layers and battle resource loading.
- Initial deployment and unit construction.
- Route generation and movement acceptance.
- Contact handling, persistent status, weather, and wind state.
- Battle scene loop, player commands, settlement, and save/resume.
- Tactical scenario regression fixtures for battle AI.
- Display labels, OAM-oriented surfaces, and text message regression.

### Save, replay, and integrity

- Runtime save/load schema.
- RNG seed persistence and sequence-alignment fixtures.
- Save-payload and WRAM snapshot corpora.
- Source-only entrypoint and command playthrough regressions.
- Package manifest and ROM-integrity fixture checks.

### UI and text

- Multilingual runtime text.
- Command and battle text-source audits.
- Many decoded selector, formatter, tilemap, text-object, and presenter helpers.
- Player-facing runtime suppresses internal addresses and diagnostic reason
  fields in normal command output.

## Open reconstruction boundaries

### COM neutral or empty-city behavior

Known evidence:

- Direct callers of `0x08092564` were found at `0x08012946`, `0x08015338`,
  and `0x08092C3A`.
- `0x08012946` is associated with a COM same-owner transfer chain.
- `0x08015338` and `0x08092C3A` are associated with player/command/UI movement.
- No proven global COM neutral-city receive path has been identified.

Required closure:

- Find the original COM path and implement it, or produce a bounded xref and
  behavior proof that the original COM does not have such a path.
- Do not substitute a guessed fallback.

### `0x0808937C` candidate table and target planner

Open questions:

- Exact row structure and field meanings.
- Producer and update cadence.
- Mask/filter relationship.
- Consumers that write `force+0x08/+0x09`.
- Relationship to diplomacy, alliances, wars, force collapse, and geography.

Required closure:

- Field-by-field executable model.
- Address-backed documentation.
- Deterministic fixtures for table construction and slot writes.
- Runtime diagnostics showing explainable slot changes.

### Battlefield COM

Open subsystem behavior includes:

- Unit ordering and per-unit turn state.
- Move-versus-attack-versus-strategy priority.
- Route and destination scoring.
- Ordinary attack, group attack, charge, ranged, and siege selection.
- Fire, rockfall, confusion, chain, misinformation, provocation, and other
  strategy choice.
- Target selection and tie-breaking.
- Retreat, final battle, waiting, and failed-action behavior.
- Exact RNG consumption and ordering.
- Day/round termination and interaction with battle settlement.

The existing tactical scenario regression is a safety net, not proof of full
GBA parity.

### Player-visible event logging

The final clean log must record every event the player could see in the GBA
game, including at minimum:

- Disasters and annual special events.
- Alliances, peace, war declarations, and other-force diplomacy messages.
- Force collapse, ruler death, officer death, and succession.
- Captures, releases, recruitment, surrender, and officer movement.
- City ownership and governor changes.
- Battle launch, tactical actions, retreats, settlement, and prisoner results.
- Timed-task completion and visible monthly/annual reports.

Internal scoring, raw state dumps, Python field names, and diagnostic addresses
must not appear in the player log.

### Difficulty behavior

Known implementation:

- Runtime difficulty values include normal `0` and advanced `2`.
- The difficulty byte is connected to some annual economy and training paths.

Open work:

- Inventory every ROM read of the difficulty field.
- Classify economic, training, command, strategic COM, and battlefield effects.
- Add deterministic normal-versus-advanced fixtures.
- Run and publish equivalent strategy matrices for both difficulties.

### External automated player

`player_fast_unify` is a project-authored automated player, not GBA COM.

Open work:

- State whether it is omniscient or restrict it to player-visible information.
- Document its war score and all policy modules.
- Cover front-line supply, neutral reception, rotation, training,
  manufacturing, flood control, and planned unification routes.
- Do not tune it as a substitute for reconstructing GBA COM.

### UI, presenter, and hardware-facing state

Many local helpers are decoded, but full parity still requires:

- Complete input state machines and retry/cancel loops.
- Text-object, tilemap, OAM, palette, DMA, VRAM, and frame timing side effects.
- Registration and correction screens as complete interactive flows.
- Startup/menu state, storage presentation, and all transition effects.
- Emulator differential fixtures for visually observable state.

## Current strategy-comparison evidence

The current authoritative generated matrix in the source workspace covers
scenario 0, advanced difficulty, historical mode, 18 initial rulers, and two
strategies, for 36 runs total.

| Strategy | Runs | Player-ruler unifications | Timeouts | Average months | Average battles |
|---|---:|---:|---:|---:|---:|
| `com_builtin` | 18 | 0 | 18 | 420.0 | 48.0 |
| `player_fast_unify` | 18 | 0 | 16 | 411.4 | 40.6 |

This is failure evidence, not an acceptance result. Generated matrices are not
committed to this clean collaboration repository. Reproduce them locally with
`strategy_comparison.py` after relevant behavior changes.

## Verification baseline

Known recent focused results from the source workspace:

- Strategic and ruler-command focused smoke: `problem_count 0`.
- All-scenario turn regression: six scenarios, 72 months, expected five of five
  entries, RNG call count 161116.
- CSV runtime documentation records passing data, player-text, war-flow,
  launch-matrix, battle-UI, battle-interactive-flow, gameplay, and save/load
  audits.

The full `gba_strict_verify.py` suite is not claimed as a completed baseline for
this clean export until it is run to completion here. Contributors must record
the actual result in `TASKS.md`; a focused pass does not imply the complete
suite passed.

The clean collaboration directory itself currently verifies as follows:

- No ROM/save/state/movie extensions and no generated diagnostic directories.
- CSV data audit passes for 32 manifest entries and all six scenarios.
- Player-text, war-flow UI, 210-case war launch, battle UI, battle interactive
  flow, and battle save/load audits pass.
- Root source py_compile and package import pass for 68 of 68 scripts.
- Seven source-only entrypoints remain red because local extracted/static
  fixtures are intentionally absent and several expected hashes no longer match
  current state.
- ROM-anchored battle gameplay and one strategic focused path require the
  contributor's local ROM/extracted fixture and are not claimed as clean-clone
  passes.

These red prerequisites and stale baselines are collaboration tasks, not a
reason to distribute copyrighted binary fixtures.

## Stage acceptance criteria

The current strategic/war/logging stage is closed only when all of the
following are true:

- Neutral/empty-city COM behavior is proved and implemented or proved absent.
- `0x0808937C` and target-slot planning are field-by-field executable.
- Strategic COM can progress across all scenarios without unexplained target
  freezes caused by missing planner behavior.
- Battlefield COM decisions are address-backed and deterministic under fixed
  RNG fixtures.
- Every player-visible event is represented in clean logs.
- Normal and advanced difficulty behavior is documented and compared.
- Both automated strategies are rerun for every scenario and initial ruler.
- Focused tests, full strict verification, and long-run matrices pass their
  stated acceptance checks.
- `PROJECT_STATUS.md`, `TASKS.md`, and relevant technical docs describe the
  final implementation without obsolete claims.

Even after this stage closes, whole-ROM completion must be assessed separately
against UI, presenter, startup, save hardware, registration, and all remaining
runtime boundaries.
