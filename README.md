# RotK GBA Decompilation

This repository is a work-in-progress Python reconstruction of the Japanese
Game Boy Advance release of *Romance of the Three Kingdoms IV*.

The project has a playable CSV-only runtime and a large body of address-backed
reverse-engineering work. It is not yet a complete decompilation. In
particular, strategic COM planning, battlefield COM parity, complete
player-visible event logging, and difficulty comparison still have open
boundaries.

## Start here

- [PROJECT_STATUS.md](PROJECT_STATUS.md): authoritative current progress,
  closed boundaries, partial boundaries, and known gaps.
- [TASKS.md](TASKS.md): current closure checklist. Every implementation
  iteration must update this file.
- [HANDOFF.md](HANDOFF.md): prompt and startup procedure for a new Codex or
  human work session.
- [CONTRIBUTING.md](CONTRIBUTING.md): evidence, testing, documentation, and
  legal rules for contributors.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): code and data map.
- [docs/STRATEGY_AND_BATTLE_STATUS.md](docs/STRATEGY_AND_BATTLE_STATUS.md):
  detailed strategic COM and battlefield status.
- [docs/TESTING.md](docs/TESTING.md): verification commands and interpretation.
- [docs/ROM_RESEARCH_GUIDE.md](docs/ROM_RESEARCH_GUIDE.md): address-level
  reconstruction workflow without distributing a ROM.
- [docs/LOGGING_REQUIREMENTS.md](docs/LOGGING_REQUIREMENTS.md): clean-log and
  player-visible event requirements.

## Run the CSV-only runtime

```powershell
Set-Location .\rom_free_csv_runtime
python -S run_game.py
```

The standalone runtime reads `rom_free_csv_runtime/game_data/`. It does not
need a ROM, emulator, extracted graphics, or audio files.

Run its data audit:

```powershell
Set-Location .\rom_free_csv_runtime
python -S csv_game_data_audit.py
```

See [rom_free_csv_runtime/docs/RUNNING.md](rom_free_csv_runtime/docs/RUNNING.md)
for the complete runtime command surface.

## Repository boundaries

This repository must not contain ROM images, cartridge dumps, emulator save
files, extracted graphics/audio, caches, generated playthrough matrices, or
private diagnostic output. Contributors must provide their own legally
obtained ROM when running ROM-address audits.

The CSV gameplay data is derived from the original game and remains the
property of its rights holder. See
[rom_free_csv_runtime/DISCLAIMER.md](rom_free_csv_runtime/DISCLAIMER.md).

## Current result in one sentence

The runtime and many address-level helpers are executable and regression
covered, but the project cannot yet claim complete GBA strategic AI,
battlefield AI, event presentation, UI parity, or whole-ROM reconstruction.
