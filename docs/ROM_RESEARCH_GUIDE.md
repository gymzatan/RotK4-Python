# ROM Reconstruction Guide

## Purpose

This guide defines how to turn a suspected GBA behavior into a reviewable
Python reconstruction without distributing the original ROM.

## Local ROM boundary

Contributors supply their own lawful ROM. Keep it outside Git tracking. Some
existing audits expect the local name:

```text
Sangokushi (Japan).gba
```

Never commit ROM bytes, emulator saves, bulk disassembly, extracted images,
audio, or binary table dumps.

## Evidence packet for one boundary

Every reconstructed boundary should record:

- Entry address and end address.
- Thumb/ARM mode.
- Direct callers.
- Direct lower calls and call sites.
- Literal pools and referenced global addresses.
- Input registers and stack arguments.
- Return value and output fields.
- Raw record offsets, widths, signedness, and sentinels.
- Branch conditions and early returns.
- Loop order and termination.
- Candidate order and tie-breaking.
- RNG entry, argument, number of calls, and call order.
- Persistent versus transient side effects.
- Python function that owns the reconstruction.
- Focused fixture that proves each branch.
- Explicit upper/lower boundaries that remain open.

## Address workflow

1. Identify the visible or runtime behavior to explain.
2. Locate the nearest known address or string xref.
3. Decode a bounded call window.
4. Enumerate direct callers and lower calls.
5. Trace raw fields to stable structure helpers.
6. Establish candidate order, sentinels, and RNG behavior.
7. Compare against a controlled emulator state when available.
8. Implement a narrowly named Python helper.
9. Add a deterministic fixture.
10. Update current status and technical documentation.

## Whole-ROM xref discipline

When claiming no caller or no behavior exists:

- Search normalized Thumb pointers and direct BL targets.
- Consider jump tables and indirect callback thunks.
- Consider data pointers to Thumb addresses with bit zero set.
- Search all relevant owner-write and chain-mutation helpers, not only one
  high-level command.
- Bound the claim to a subsystem or dispatcher. “No direct caller in the ROM”
  is stronger than “not found in the current strategic dispatcher,” and must
  be supported accordingly.

Absence of a located caller is not permission to invent fallback behavior.

## Raw-state rules

- Use fixed-width arithmetic matching the instruction sequence.
- Preserve byte/halfword/word truncation and wrapping.
- Preserve `0xFF` and `0xFFFF` sentinels.
- Distinguish signed comparisons from unsigned comparisons.
- Preserve table iteration order.
- Synchronize Python attributes and raw record mirrors.
- Do not normalize malformed values unless the ROM does so at that boundary.

## RNG rules

For every RNG call record:

- ROM address.
- Input bound or chance.
- Whether the bound may be zero.
- Exact branch where it occurs.
- Whether candidate count affects the call.
- Whether failed branches consume RNG.

Tests should use a recording/fixed RNG that asserts both returned values and
the sequence of requested bounds.

## Naming conventions

Prefer names that include the behavior and address:

```text
gba_wander_random_fallback_select_city_0808ae54
_source_candidates_0808f100
_resolve_gba_com_attack_target_city_08015dec
```

Avoid names that claim a broader subsystem than the decoded function owns.

## Documentation classification

Use one of these labels in technical prose:

- Closed within stated scope.
- Locally closed; upper boundary open.
- Implemented and regression covered; ROM parity unproved.
- Static surface only; side effects require explicit state.
- Open.

State exclusions immediately next to the closure claim.

## Strategic COM research checklist

- Force runtime target slots and head fields.
- Candidate table producer/consumer.
- Relations, alliances, contact/war matrix.
- Border and neighbor topology.
- City blocked/task state.
- Officer and soldier candidate lists.
- Random gates and tie-breaking.
- Target city and source city.
- Formation and carried resources.
- War flag and force lifecycle cleanup.

## Battlefield COM research checklist

- Scene root and side/round loop.
- Unit candidate order.
- Action-state bytes.
- Move/attack/strategy dispatch.
- Route and destination scoring.
- Target and ability filters.
- Strategy success gates.
- Retreat and end conditions.
- Failure behavior and whether action is consumed.
- RNG sequence.

## Review standard

A reviewer should be able to answer these questions from the contribution:

- What exact GBA boundary is reconstructed?
- What inputs reproduce each branch?
- What state changes?
- How many RNG calls occur?
- What remains outside the boundary?
- Which test fails if the implementation drifts?

If those answers are missing, the work is research notes or a compatibility
model, not a closed reconstruction boundary.
