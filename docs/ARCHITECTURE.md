# 架构说明

## 文档层级

- `GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md` 是 ROM 地址、字段、
  公式、调用链和状态机的唯一技术事实源。
- `PROJECT_STATUS.md` 记录各子系统的当前完成范围。
- `TASKS.md` 记录当前迭代和开放任务。
- 本文件只说明仓库布局和模块责任，不覆盖上述文档。

## Repository layout

```text
.
|-- README.md
|-- PROJECT_STATUS.md
|-- TASKS.md
|-- HANDOFF.md
|-- CONTRIBUTING.md
|-- docs/
|   |-- ARCHITECTURE.md
|   |-- TESTING.md
|   |-- STRATEGY_AND_BATTLE_STATUS.md
|   |-- ROM_RESEARCH_GUIDE.md
|   |-- LOGGING_REQUIREMENTS.md
|   |-- TRACED_FORMULAS.md
|   `-- GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md
|-- rom_free_csv_runtime/
|   |-- run_game.py
|   |-- game_loop.py
|   |-- turn_manager.py
|   |-- commands.py
|   |-- strategic_ai.py
|   |-- battle_loop.py
|   |-- game_data/
|   `-- docs/
`-- gba_*_regression.py and audit helpers
```

The root regression/audit scripts assume `rom_free_csv_runtime/` is a sibling
directory. Preserve this layout unless all import and path fixtures are updated
together.

## Runtime boot flow

```text
rom_free_csv_runtime/run_game.py
  -> validates game_data/ manifest and required CSV files
  -> installs the rotk_game package shell
  -> imports runtime modules as rotk_game.data.*
  -> creates SangokushiGame
  -> title/scenario/force selection
  -> GameState + TurnManager
  -> strategic turns and battles
```

The runtime is deliberately ROM-free. Audit scripts may use a locally supplied
ROM to verify addresses, but normal gameplay must not read it.

## Main module ownership

### `rom_free_csv_runtime/run_game.py`

- CLI entrypoint.
- CSV data-pack validation.
- Dynamic package shell installation.
- Language and asset-directory selection.

### `rom_free_csv_runtime/scenario_data.py`

- Scenario metadata and loading.
- Converts CSV records into runtime state.
- Applies historical/hypothetical setup through normalized runtime structures.

### `rom_free_csv_runtime/structures.py`

- High-level city, officer, force, battle, and game-state objects.
- Must stay synchronized with raw record mirrors used by exact helpers.

### `rom_free_csv_runtime/runtime_codec.py`

- Raw runtime encode/decode behavior.
- Width, endianness, sentinel, and schema boundaries.

### `rom_free_csv_runtime/turn_manager.py`

- Strategic turn sequencing.
- Player and COM force dispatch.
- Monthly/annual/timed-task integration.
- Force lifecycle and victory checks.

### `rom_free_csv_runtime/commands.py`

- Player strategic commands and many decoded low-level helper surfaces.
- City policy, personnel, military, diplomacy, information, request, visit,
  registration, selector, formatter, and presenter-related behavior.
- This file is large; contributions should name the address family and avoid
  broad refactors.

### `rom_free_csv_runtime/strategic_ai.py`

- GBA COM city-command, diplomacy, target, alliance, and war-launch surfaces.
- Faithful `allow_war=True` path and compatibility-only direct AI surface.
- Target planning remains a major open boundary.

### `rom_free_csv_runtime/auto_player_strategy.py`

- Project-authored external automated player.
- Not GBA COM.
- Its policy and information boundary must remain explicit.

### `rom_free_csv_runtime/annual.py`

- Annual economy, timed work, and annual event processing.

### `rom_free_csv_runtime/strategic_events.py`

- Strategic event processors such as rebellion and desertion.

### Battle modules

- `battle_data.py`: battle records and constants.
- `battle_terrain.py`: map layers and terrain semantics.
- `battle_init.py`: unit/deployment initialization.
- `battle_route.py`: route and candidate generation.
- `battle_move.py`: move validation and application.
- `battle_contact.py`: contact and movement-triggered effects.
- `battle_loop.py`: tactical commands, COM actions, rounds, and settlement.
- `battle_display.py`: player-facing tactical presentation.

### Save and RNG

- `save_load.py`: standalone runtime persistence.
- `rom_rng.py`: ROM-style RNG provider used by runtime logic.
- Save state must preserve RNG continuation.

### Text and localization

- `localization.py`: runtime language selection and player text.
- `reference_text.py` and CSV text: source/reference mapping.
- Internal diagnostic addresses and Python field names must not leak into normal
  player output.

## Data layout

`rom_free_csv_runtime/game_data/` is the only normal runtime data root.

Important entries include:

- `scenarios.csv`: scenario list.
- `static_cities.csv`: city topology and static metadata.
- `game_text.csv`: runtime source and translated text.
- `ui_text.csv`: project-authored interface text.
- `battle_terrain_layers.csv`: tactical map layers.
- `scenarios/`: per-scenario city, force, officer, and runtime records.
- `runtime/`: raw templates and runtime tables serialized as readable CSV.
- `manifest.json`: canonical entry size/hash inventory.

Do not add binary runtime tables as a shortcut.

## State synchronization rule

Many exact helpers operate on raw bytes while the playable runtime uses Python
attributes and collections. A mutation is complete only when all owned views
are synchronized:

- High-level object attribute.
- Raw city/officer/force record.
- Force city and officer chains.
- Global work bytes or contact matrices.
- Cached selector or current-city state.
- Save payload, when persistent.

Tests should assert both views after mutation.

## Strategic COM data flow

```text
TurnManager
  -> execute_strategic_com_turn
  -> upper city-buffer and diplomacy surfaces
  -> city command tail
  -> StrategicAI._decide_war
  -> upper random gate
  -> force target slots
  -> candidate count/filter
  -> target-city resolver
  -> source-city filter
  -> formation/resource staging
  -> war launch
  -> battle scene
```

The missing target planner is upstream of the locally closed target-city and
source-city helpers.

## Battle data flow

```text
war launch packet
  -> battle terrain/resource loader
  -> deployment/unit construction
  -> side turn and unit selection
  -> route/move or command selection
  -> action resolution and status mutation
  -> battle-end checks
  -> strategic settlement, capture, and city ownership
```

Battle mechanics and battlefield COM share state. Preserve action/route/RNG
order when changing either side.

## Test layers

- Static source checks: expected entry points, addresses, and documentation.
- Focused smoke: small synthetic state for one boundary.
- Regression fixture: deterministic scenario or snapshot.
- Playthrough: command flow from startup through strategic/battle behavior.
- Long-run matrix: multi-month emergent strategic behavior.
- Emulator differential: compare GBA raw or visible output for a fixed fixture.

Passing a lower layer does not replace a higher-layer acceptance check.
