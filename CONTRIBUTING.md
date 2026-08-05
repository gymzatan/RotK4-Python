# Contributing

Contributions are welcome for address tracing, runtime reconstruction, tests,
documentation, clean logging, and reproducible GBA comparison.

## Evidence standard

A behavior change must identify its evidence level:

- **ROM exact**: exact address range, branch behavior, fields, sentinels,
  call targets, and RNG use are known.
- **Runtime observed**: emulator or snapshot behavior is reproducible, but the
  complete instruction path is not yet decoded.
- **Project policy**: behavior belongs to the external automated player or
  runtime presentation and is not claimed as original GBA logic.
- **Compatibility model**: temporary non-exact behavior. Compatibility models
  must remain explicitly marked and must not enter a faithful path as fallback
  behavior without maintainer approval.

Only the first category may be described as exact ROM reconstruction. A local
helper may be closed while its parent planner remains open.

## Pull request scope

Prefer one reconstruction boundary per pull request. A good boundary is small
enough to describe with:

- ROM entry and end addresses.
- Direct callers and lower calls.
- Runtime inputs and outputs.
- Raw structure fields and sentinel values.
- Branch and tie-breaking behavior.
- RNG call count and order.
- Focused tests.
- Updated current documentation.

Do not combine unrelated cleanup, formatting, generated reports, and behavior
changes.

## Required pull request content

Describe:

1. The previously open boundary.
2. ROM or runtime evidence.
3. Exact Python behavior added or corrected.
4. Explicit exclusions that remain open.
5. Tests run and their actual output.
6. Documentation updated.
7. Any RNG call-count impact.

Do not claim a full subsystem is complete when only a local chain was changed.

## Documentation discipline

Every accepted implementation must update the relevant documentation.

At minimum:

- Update `TASKS.md` every iteration.
- Update `PROJECT_STATUS.md` when a boundary changes state.
- Update a technical document when addresses, fields, formulas, event schemas,
  test commands, or strategy behavior change.

Documentation represents current state only. Remove obsolete statements. Do
not append a change history. Do not introduce version labels or numbered
priority shorthand.

## Fidelity rules

- Do not add fallback behavior unless maintainers explicitly designed it.
- Do not invent constants or probability formulas.
- Do not reorder or add RNG calls without ROM evidence.
- Use structured parsers and raw-record helpers instead of ad hoc byte/string
  manipulation when a project helper exists.
- Preserve sentinels and integer width/wrap behavior.
- Keep raw mirrors and high-level state synchronized.
- Keep the external automated player separate from GBA COM.
- Mark omniscient external policy explicitly if it reads hidden enemy state.

## Test expectations

Run focused tests for the changed boundary, then a broader test proportional to
the blast radius. See `docs/TESTING.md`.

Typical minimums:

- Strategic COM change: strategic smoke, fixed diagnostic, turn regression.
- Battle AI change: tactical regression plus relevant battle smoke.
- Command change: command smoke and command-surface regression.
- Save or raw-state change: save/schema, snapshot, RNG, and source-entrypoint
  regressions.
- Data change: regenerate the manifest and run `csv_game_data_audit.py`.
- Logging change: event fixtures plus one-year clean-log audit.

Never report an intended or partially started test as passed.

## Data manifest rule

When a file under `rom_free_csv_runtime/game_data/` changes:

1. Regenerate `game_data/manifest.json` using the project format.
2. Include per-entry size and SHA-256.
3. Recompute `manifest_sha256` over the canonical JSON payload without its own
   `manifest_sha256` field.
4. Run `python -S csv_game_data_audit.py`.
5. Commit the data, manifest, and documentation together.

## Repository hygiene

Do not commit:

- ROM, SFC, save, state, or emulator movie files.
- Extracted graphics, audio, or binary ROM tables.
- `__pycache__`, editor files, virtual environments, or local caches.
- Full strategy matrices, play logs, ad hoc `_diag` directories, or one-off
  result dumps.
- Private absolute paths or personal data.

Promote a useful one-off diagnostic into a maintained audit or regression with
deterministic input before committing it.

## ROM use

Contributors must obtain their own lawful copy. The expected local Japanese ROM
name used by some audit scripts is `Sangokushi (Japan).gba`, placed outside Git
tracking. The repository `.gitignore` excludes it.

Do not publish ROM bytes, large disassembly dumps, extracted copyrighted assets,
or patches that contain the original game data beyond the project's documented
text/CSV research boundary.

## Commit hygiene

- Stage only files related to the boundary.
- Review `git diff --cached` before committing.
- Verify `git status --short` contains no generated or forbidden files.
- Use a concise commit message describing the reconstructed boundary.
- Do not rewrite or discard another contributor's uncommitted work.

## Collaboration ownership

Before starting a long task, claim one open boundary in the issue or pull
request discussion. State dependencies and expected fixtures so multiple people
do not decode the same chain with incompatible assumptions.

Parallel work is appropriate only when the tasks do not modify the same state
model, RNG path, fixture, or documentation section.
