# Strategic and Battlefield Reconstruction Status

This document answers two separate questions:

1. How the project-authored external automated player operates.
2. How much of the original GBA COM strategic and battlefield behavior is
   reconstructed.

They must never be conflated.

## Strategy identities

### `player_fast_unify`

Ownership: project-authored external automation.

Purpose: play the same strategic runtime toward unification and provide a
comparison baseline.

It is not reverse-engineered GBA COM. Its choices may include project policy for
neutral reception, development, conscription, supply, redeployment, front-line
reinforcement, breakthrough, training, and war scoring.

Open requirement: declare whether it is omniscient or restricted to
player-visible information. Direct access to global enemy troops or hidden
officer ability must be labeled and tested.

### `com_builtin`

Ownership: Python reconstruction of GBA COM paths.

Purpose: execute non-player force turns through address-backed city-command,
diplomacy, target, alliance, and war-launch logic.

It is not yet a complete reconstruction. The strategic target planner and
battlefield COM remain open at subsystem level.

## Strategic COM call flow

The shared COM world runs:

```text
TurnManager.process_turn
  -> execute_strategic_com_turn(state, force, rng, allow_war=True)
```

The executor stages current-force globals, runs upper city-buffer and diplomacy
surfaces, executes the decoded city-buffer tail, and attempts the active
war/alliance selector once in the current modeled turn path.

The exact imported module identity is:

```text
rotk_game.data.strategic_ai
```

Diagnostics must patch that object.

## Closed strategic sub-boundaries

### Force target fields

| Field | Meaning in current reconstruction | Helper |
|---|---|---|
| `force+0x02` | head city | `_force_head_city_08060a40` |
| `force+0x08` | alliance target | `_force_com_alliance_target_08060a88` |
| `force+0x09` | attack target | `_force_com_attack_target_08060ad8` |

References to a collapsed/cityless force are cleared from other forces' target
slots, including raw-byte synchronization.

The planner that writes valid targets over time remains open.

### Active-war entry gates

Current local path:

```text
0x08019BDE
  -> 0x08071468(0x1E)
  -> 0x0808F630
  -> 0x0808F528
  -> 0x0808F1D8
```

Mode selection reads the alliance and attack slots. The current model then
checks force validity, head city, alliance term, war/contact state, candidate
count, target city, source city, relation threshold, soldier threshold, and
formation availability.

This is locally closed only. A valid target slot is an upstream dependency.

### Target-city resolution

Addresses:

- Wrapper: `0x0808E2AC`.
- Resolver: `0x08015DEC`.
- Neighbor slots: `0x080AAACC`.

The resolver walks ordered owned source cities, applies source gates, scans
neighbors owned by the target force, computes `0x08015694` target score, and
stores the best source/target work bytes.

Python:

- `_resolve_gba_com_attack_target_city_0808e2ac`
- `_resolve_gba_com_attack_target_city_08015dec`

### Source-city candidates

Address: `0x0808F100`.

Requirements:

- Adjacent to selected target city.
- Owned by current force.
- Not blocked by `0x080AA790`.
- Positive `0x080A8724` soldiers.
- Pass `0x080D058C(0x20)`.

Python:

- `_source_candidates_0808f100`

### Formation and carried resources

Locally implemented:

- `0x080AFA4C -> 0x080C50D8`: COM auto-confirm source selection.
- `0x080B8E10`: COM unit-row formation surface.
- `0x0808F1D8`: carried-resource initialization.

Current decoded resource values are gold 0, food 1 when source food exists,
ram 0, and catapult 0. The resource block does not consume ROM RNG.

## Open strategic COM boundaries

### Neutral or empty-city reception

The old compatibility `_decide_neutral_expansion` logic is intentionally not
used in the faithful `allow_war=True` path.

Known `0x08092564` direct callers:

- `0x08012946`: associated with COM same-owner transfer.
- `0x08015338`: player/command/UI movement family.
- `0x08092C3A`: player/command/UI movement family.

No proven global COM neutral-city receive path is currently identified.

Required outcome: implement the original path or prove absence within the
relevant dispatcher. Do not add a best-neighbor claim heuristic.

### `0x0808937C` candidate table

The exact candidate-table implementation is open. Needed information includes:

- Row structure and sentinel.
- Producer and update cadence.
- Candidate ordering.
- Field meanings and masks.
- Relationship to `0x08062260` and `0x0806202C`.
- Consumers and writes to `force+0x08/+0x09`.
- Tie-breaking and RNG use.

### Long-term target planner

The current runtime can observe target slots change, but the complete planning
chain is not yet explained. Until it is, apparent activity does not prove exact
target selection.

The diagnostic should record at minimum:

- `_decide_war` call count.
- Action and reason counters.
- First, last, and unique target slots by force.
- Selected slot, target force, and target mode.
- Candidate counts and source-soldier gates.
- Resolver score calls and selected city.
- Relation and alliance gates.

## Battlefield architecture

Strategic war launch produces a battle packet and enters:

```text
resource/terrain load
  -> initial deployment
  -> scene/round loop
  -> unit selection
  -> movement or command
  -> action resolution
  -> status and battle-end checks
  -> strategic settlement
```

The runtime provides a playable battlefield with terrain, movement, attacks,
strategies, siege/engineering commands, retreat, capture, ownership settlement,
and save/resume.

## Implemented battlefield areas

Implemented and regression-covered areas include:

- Terrain layer loading and 20-by-11 map representation.
- Initial attacker/defender placement and unit construction.
- Route generation and movement validation.
- Contact behavior and movement-triggered effects.
- Action/move availability state.
- Ordinary and special attack commands.
- Strategy and engineering command surfaces.
- Weather and wind state.
- Persistent battle status.
- Round progression and immediate battle-end checks.
- Strategic settlement, capture, and city ownership.
- Battle display text and unit labels.
- Tactical regression fixtures for modeled battle AI.

These facts establish a useful runtime and safety net. They do not establish
complete GBA battlefield COM parity.

## Open battlefield COM boundaries

### Dispatch and unit order

Need exact proof for:

- Side initialization.
- Candidate unit scan order.
- Skipped, dead, acted, moved, confused, or chained units.
- Re-entry after failed actions.

### Action-class selection

Need exact priority and gates among:

- Move.
- Ordinary attack.
- Group attack.
- Charge.
- Fire arrow, crossbow, catapult, and siege actions.
- Fire, rockfall, confusion, chain, misinformation, provocation, and other
  strategies.
- Firefighting, gate repair, traps, weather, and wind.
- Duel.
- Wait.
- Retreat or final battle.

### Movement and route scoring

Need exact reconstruction of:

- Reachable-cell candidate construction.
- Terrain and occupancy gates.
- Objective/target distance.
- Direction-priority atlas and tie-breaking.
- Contact preference.
- Fire, trap, gate, and wall handling.
- Destination selection RNG.

### Target selection

Need exact reconstruction of:

- Eligible target list.
- Officer/unit ability filters.
- Soldier, morale, training, status, range, and terrain inputs.
- Score arithmetic and integer widths.
- Ties and RNG consumption.

### Retreat and action failure

Need exact reconstruction of:

- Retreat eligibility and trigger.
- Whether failed movement/strategy consumes action.
- Fallback among action classes, if the ROM explicitly has one.
- Wait behavior when no legal action exists.
- Battle-end timing after an action.

No project-authored fallback may be inserted to make COM appear active.

## Current strategy matrix

Current source-workspace evidence for scenario 0, advanced, historical mode:

| Strategy | Runs | Player-ruler wins | Timeouts | Average months | Average battles |
|---|---:|---:|---:|---:|---:|
| `com_builtin` | 18 | 0 | 18 | 420.0 | 48.0 |
| `player_fast_unify` | 18 | 0 | 16 | 411.4 | 40.6 |

The shared COM world can launch wars, but this result is not acceptable as a
completed strategic model. The external policy also fails many starts.

## Closure order

Recommended dependency order:

1. Neutral/empty-city COM boundary.
2. `0x0808937C` candidate table.
3. Target-slot planning.
4. Battlefield COM dispatch and action priority.
5. Battlefield move and target scoring.
6. Clean visible-event logging.
7. Difficulty inventory.
8. External policy finalization.
9. Complete matrices.

Update `TASKS.md` after every iteration; do not wait until all items finish.
