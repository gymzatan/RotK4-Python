# Player-Visible Logging Requirements

## Goal

Generated play logs must contain the simulated inputs and all information the
GBA player could see. Internal diagnostics must be separate.

The user previously observed truncated lines and internal strategy diagnostics
inside play logs. Both are acceptance failures.

## Two output channels

### Player log

Contains:

- Scenario, ruler, difficulty, history mode, and turn date.
- Player or COM choices that would be visible in the game.
- Game messages, reports, events, and battle narration.
- Complete actor, target, city, force, amount, and result text.

Must not contain:

- Python field names.
- Raw object dumps.
- ROM addresses.
- Internal gate reasons.
- Hidden enemy state not presented by the game.
- Strategy scores such as `[策略评分]`.
- Debug snapshots such as `[出征前源城]` and `[出征前目标]`.

### Diagnostic trace

May contain:

- ROM addresses and branch identifiers.
- Candidate lists and scores.
- Raw field values.
- RNG bounds and return values.
- Hidden state used by an explicitly omniscient external policy.
- State snapshots before and after mutation.

The diagnostic trace must be a separate file or structured artifact and must be
clearly labeled as non-player-visible.

## Structured event schema

Every visible event should have a structured record before text rendering.

Required common fields:

| Field | Meaning |
|---|---|
| `event_type` | Stable event family identifier |
| `year` / `month` | Strategic date |
| `turn` | Battle or strategic turn when applicable |
| `visibility` | Player-visible scope |
| `actor_force_id` | Acting force when applicable |
| `actor_officer_id` | Acting officer when applicable |
| `target_force_id` | Target force when applicable |
| `target_officer_id` | Target officer when applicable |
| `city_id` | Primary city when applicable |
| `target_city_id` | Target city when applicable |
| `amounts` | Structured resource/troop changes |
| `result` | Stable result code |
| `text_key` | Localization key or source message identity |
| `text` | Fully rendered player-facing message |

Optional fields must be omitted or explicitly null according to one consistent
schema; do not emit partially formatted fragments.

## Required event families

### Turn and calendar

- Month/year transition.
- Beginning and end of the controlled force's turn when visible.
- Annual report boundaries.

### Economy and timed tasks

- Agriculture, flood control, commerce, and technology completion.
- Training and manufacturing completion.
- Gold, food, population, loyalty, development, or technology reports that the
  original UI exposes.
- Merchant and market messages.

### Disasters and annual events

- Flood, drought, locust, epidemic, poor harvest, good harvest, or every other
  reconstructed disaster/special-event family.
- Affected city/force.
- Complete visible outcome.

Do not log only the numeric mutation if the GBA would display a named event.

### Diplomacy and other-force news

- Alliance proposal, acceptance, rejection, duration, expiry, and break.
- Peace, threat, gift, trade, prisoner return, surrender recommendation, and
  tribe-invasion request where visible.
- War declaration or outbreak.
- Other-force alliances and diplomatic events visible to the player.

This explicitly includes alliances between forces not controlled by the
player when the original game presents that news.

### Force lifecycle

- Force creation or flag raising.
- Force collapse or elimination.
- Ruler death, successor, and succession failure.
- Wandering or re-emergence.
- Unification and game end.

### Officer lifecycle

- Discovery, recommendation, recruitment, failure, and movement.
- Capture, imprisonment, recruitment from captivity, release, exchange, and
  escape.
- Desertion, rebellion, surrender, death, and disappearance.
- Governor change where visible.

### City lifecycle

- Ownership change.
- Neutralization.
- Reception/claim of an empty city.
- Governor or head-city change.
- Resource transport and troop movement messages where visible.

### War launch

- Source city, target city, forces, commanders, and participating officers.
- Carried gold, food, and siege equipment when visible.
- Declaration and departure messages.

### Battlefield actions

- Round/day and acting side.
- Movement and contact events.
- Ordinary attack, group attack, charge, ranged and siege attacks.
- Every strategy and engineering action.
- Success, failure, target, and complete effect text.
- Recovery, persistent-status change, fire/weather/wind effects when visible.
- Retreat, duel, defeat, victory, and battle end.

No output may end with fragments such as an unmatched `(` or omit the target
name after “对”.

### Battle settlement

- Winner and loser.
- Remaining troops.
- City ownership change.
- Captured, recruited, released, escaped, or dead officers.
- Force collapse caused by the result.

## Rendering requirements

- Resolve complete localized names before formatting.
- Render one complete event atomically; do not concatenate optional fragments
  across unrelated writes.
- Use structured IDs internally and localized names in player text.
- Validate that every placeholder is filled.
- Preserve intended line breaks but do not split one logical sentence in the
  middle of an actor/target expression.
- Keep encoding UTF-8 in generated text files.

## Information boundary

The player log may expose only information available through the original
message or UI state. The external automated player may use a diagnostic trace
for policy inputs, but hidden information must not leak into the player log.

## Audit requirements

The log audit should verify:

- Every structured visible event has non-empty complete text.
- Every actor/target ID referenced by a template resolves.
- No forbidden diagnostic prefixes or ROM-address patterns occur.
- No unmatched brackets or incomplete format placeholders remain.
- Required event families appear in targeted fixtures.
- Player-log and diagnostic files are distinct.
- One-year and full-run logs can be parsed without truncation.

Recommended forbidden patterns include:

```text
[策略评分]
[出征前源城]
[出征前目标]
native_call_pending
0x080
gba_runtime_raw
```

The exact forbidden list belongs in a maintained audit, not only in prose.

## Closure criteria

Logging is closed only when:

- All player-visible event families have producers.
- Structured records and localized text agree.
- Other-force diplomacy is present where the GBA displays it.
- Disaster and lifecycle fixtures pass.
- Battle narration is complete and untruncated.
- Clean logs contain no internal diagnostics.
- A one-year run and a complete unification/elimination run pass the log audit.
