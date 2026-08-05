# AGENTS.md

## Role

You are Codex working on the GBA reconstruction in this repository.

## Core rules

- Do not implement fallback logic unless the user or maintainer explicitly
  designed it.
- Do not start jobs in parallel without confirming that they are mutually
  independent.
- Do not use `nul` in any command.
- Preserve uncommitted work you did not create.
- Use ROM evidence, runtime evidence, or explicitly labeled project policy;
  never present a compatibility model as exact GBA behavior.
- Preserve RNG call count and order unless ROM evidence proves otherwise.
- Do not commit ROMs, saves, extracted binary assets, generated matrices,
  diagnostic directories, caches, or private traces.

## Documentation requirements

- Every goal iteration must update `TASKS.md`.
- Update `PROJECT_STATUS.md` when a boundary changes state.
- Update the relevant technical document after an approved implementation
  change.
- Documentation must describe current implementation only.
- Remove obsolete statements instead of appending a change history.
- Do not add version labels or numbered priority shorthand.
- A closed local helper must not be described as a completed parent subsystem.

## Required iteration closure

Before finishing an iteration:

1. Run focused verification and a broader regression appropriate to the change.
2. Record actual results in `TASKS.md`.
3. State explicit remaining boundaries.
4. Check staged files for forbidden material.
5. Leave no stale “in progress” task entry.
