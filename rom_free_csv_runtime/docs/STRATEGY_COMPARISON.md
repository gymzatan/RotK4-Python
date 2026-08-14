# Strategy Comparison

`strategy_comparison.py` compares two reproducible strategies across real CSV
runtime scenarios and initial rulers.

## ROM Baseline

The recovered GBA COM path is checked against `Sangokushi (Japan).gba` with
SHA256 `6CBBB79A51D6B886C353DA0A6562BE9B5BACB05D4D212C1F3325A0DC35959AF7`.
The strategy and battle audits pin recovered function anchors and launch packet
surfaces to this ROM. Gameplay-relevant strategic and battle routines are
implemented through those recovered surfaces; byte-perfect UI, OAM, presenter,
and timing behavior remains outside the strategy comparison contract unless a
dedicated audit covers it.

`0x0808937C` is the scenario random setup routine controlled by `0x02013500`
bit `0x10`; it is not a COM war candidate-table routine. COM war planning uses
the audited `0x0800FF0C` target planner and the `0x080130DC(mode=3)` planning
candidate-count/table path.

## Strategies

`player_fast_unify` is an external automated player strategy. It is not the GBA
COM AI. It issues normal runtime commands for the selected ruler, then lets the
other forces advance through `TurnManager`.

The strategy keeps the interaction log clean: report logs only use
`[模拟输入]`, `[输出]`, and player-visible/public-visible `[事件]` lines.
Internal score diagnostics such as `[策略评分]`, `attacker_power`,
`defender_power`, or raw score terms are not written to the player log.

Reports save player-visible and public-visible game events as `[事件]` lines.
These include war launches, diplomacy events such as alliance expiry, annual
disasters and annual special events, rebellions, desertion/defection, and force
collapse. `D0:52B4` city natural decay is internal monthly attrition: it is
recorded on `gba_last_monthly_decay_events` and `gba_monthly_decay_history`, but
it is not emitted as a visible `[事件]` line. The runner reads month-end event
histories after each `TurnManager.process_turn()` call, so visible events are
attached to the month in which the runtime produced them.

The information boundary is `visible_map`. The strategy reads map ownership,
adjacency, owned officers and troops, same-city free-officer recruit candidates,
target city visible total troops, and target city resources. War scoring does
not use enemy officer leadership, martial, intelligence, or hidden battle state.

War score:

```text
score =
  (own_available_troops - required_troops) * 10
  + own_visible_officer_quality / 1000
  + target_resource_bonus
  + force_elimination_bonus
  + frontier_expansion_bonus
```

Regular safety gate:

```text
required_troops = max(1000, enemy_visible_troops + 500, ceil(enemy_visible_troops * 6 / 5))
```

When the target force has only one city left, the cleanup gate is lower:

```text
required_troops = max(500, enemy_visible_troops + 100, ceil(enemy_visible_troops * 21 / 20))
```

If no safe target is available for a long time, the external strategy enters a
pressure mode. From `pressure_start_month` (12 on normal, 6 on advanced), the
required troop gate is reduced by 5% every 6 months, up to a 40% reduction. The
pressure gate still cannot drop below `enemy_visible_troops + 100`, so the
automated player does not knowingly launch attacks with fewer visible troops
than the target city. Safe candidates still win priority whenever they exist.

CITY policy score:

```text
policy_score =
  normalized_shortage_percent * 100
  + flood_risk_bonus
  + secure_city_bonus
  + gold_reserve_bonus

normalized_shortage_percent = floor((cap - current) * 100 / cap)
flood_risk_bonus = max(0, 50 - flood_control) * 6, only for flood control
secure_city_bonus = max(0, 3 - adjacent_enemy_count) * 40
gold_reserve_bonus = city_gold / 100
```

The caps are commerce 200, development 200, flood control 100, and tech 200.
The strategy only tops up a policy when the city's remaining policy investment
is below `develop_refill_floor`, so it does not dump every reserve into CITY
investment at once.

From `breakthrough_start_month` (36 on normal, 24 on advanced) the strategy
enters late-game mode: the minimum troop count for considering an officer as an
attacker drops from 300 to 100, cross-city rally and front reinforcement unlock,
and conscription rises from 8 to 20 hundred soldiers. On advanced difficulty,
where the player economy is handicapped and rival forces are buffed, both
windows open earlier so the snowball starts sooner.

If an attack on the same source-target edge fails repeatedly, that edge is
temporarily downgraded and then cooled down (after three consecutive failures,
cooldown capped at 12 months). This is based only on visible battle output and
keeps pressing weakened fronts rather than abandoning a city long enough for it
to be reinforced.

Monthly planning order:

```text
1. safe war, at most four wars per month
2. claim adjacent neutral cities
3. recruit same-city free officers
4. develop up to three secure cities: top up one CITY policy task per city with
   investment and eligible high-politics officers; the task is chosen by
   normalized shortage among commerce, development, flood control, and tech, and
   flood control gets extra weight when below 50
5. redeploy officers only toward cities closer to enemies; a one-officer rear
   city may move that officer if the source city has no adjacent enemy; the
   external player strategy's front-line redeploy/neutral-claim keeps at least
   two officers in a city with adjacent enemies when that city has troops or can
   conscript, matching the `0x080130DC(mode=3)` war-planning requirement that
   one resident remains
6. in late-game mode, rally adjacent owned-city officers toward the smallest
   visible breakthrough gap
7. in late-game mode, reinforce adjacent front-line cities that have no eligible
   attacker
8. transport rear gold and food to resource-starved front-line cities
9. conscript on front-line cities, using 8 hundred soldiers before late-game
   mode and 20 hundred soldiers afterward
10. train in safe rear cities
```

`com_builtin` runs through `StrategicAI` and `TurnManager`, but only the
documented ROM-backed surfaces should be read as GBA COM parity. The active
war/alliance selector is tied to the ROM chain, and the adjacent upper-turn call
window `0x0801A3A2..0x0801A4B8` is audited as:
`0x0806DB40`, `0x08019FA8`, `0x0806DC00`, `0x08019FA8`, `0x080623BC`,
`0x08018EE8`, `0x08019B4C`, `0x08018F74`, `0x080AC4E4`, and `0x080C152C`.
Of these, the runtime currently executes the modeled `0x08019FA8`
profile/auto-diplomacy prefix plus its `0x0800FC0C -> 0x0800FF0C ->
0x08012968 -> 0x08012B74` city-buffer passes, the explicit-buffer
`0x0801A084..0x0801A108` inline city-command loop, the `0x08019B4C ->
0x0808F630` war/alliance selector surface, and the `0x0801A470`
post-unification tail. That tail runs
`0x080AC4E4`; on unification it sets `0x02013500` bit `0x00040000` and clears
the current COM globals, otherwise it writes `0x02013500+0x584 = 0xFF`,
conditionally calls `0x080C152C(current_force, 1)` from `0x0801A4B4`, and
increments `0x02013500+0x06`.
`0x0806DB40` is executable as the ROM UI random asset setup helper: when
`0x02010DAA` is nonzero it returns immediately; when zero it calls
`0x08071500(6)`, indexes the `0x081F74C4` tile table, loads from
`*(0x0823F320) + table[random] << 9`, runs `0x080013C8`,
`0x08001368`, `0x08001630`, `0x08001B44`, and `0x08001BA4`, then sets
`0x02010DAA` to one.
`0x0806DC00` is executable as the ROM `0x02010DAA` UI flag-clear helper:
when the flag is zero it returns immediately; when nonzero it calls
`0x080015B0(0x1B, 1)`, calls `0x08001BA4(2, 1)`, and clears the flag.
`0x080623BC` is executable as the ROM current-city selector: it prefers
`0x08062344(force)` when that city is not blocked, otherwise walks
`0x08060A40(force)` through `0x080A821C(city)` until `0x080AA790(city)` is
zero or the chain reaches `0xFF`. `0x080AC4E4` is executable as the ROM
all-cities same-owner check: it scans city bytes `0..0x2A`, rejects any
`0x080AA7C8` invalid city or `0x080AA790` blocked city, and returns one only
when every `0x080A8960(city)` owner matches the first valid owner. `0x08018F74`
is decoded as the ROM special-force selector branch: it requires
`0x08070B9C` to find a valid special force by calling `0x080615D0` against
`0x0201351D + candidate_force`, gates on `0x0807F5F0() & 0x08`,
builds a force list through `0x08062234 -> 0x0806212C`, opens the
`0x080AFB44` selector with work area `0x0201059C`, and when the selector does
not return `0xFF`, writes `1` to `0x0201351D + selected_force`, rebuilds force
summary through `0x08061B4C`, executes `0x080C1648`, and returns through
`0x0806E2F0(0)`. `0x080C1648` is executable as the ROM selector-refresh
wrapper: it loops over indices `0..0x14` and calls `0x080C152C(index, 1)`;
`0x080C152C` executes the ROM row/city scan. Row values above `0x14` return;
city values `0..0x2A` are scanned; rows whose `0x02013500+0x1D+row` byte is
nonzero write grid byte `5` at `0x020136F7 + row*0x2B + city` when
`0x080A8960(city) == row`; wandering rows write `5` for `0x08061110(row)` and
`0` elsewhere; ordinary rows record the decoded `0x080C126C(row, city, mode)`
scorer when runtime state is available.
`0x080ACC44(city)` is executable as the ROM city-to-area table scan
over eight rows at `0x081F6D4D + row*0x14`, comparing the first seven bytes in
each row and returning `0xFF` when no row matches. `0x0801B220(row, area, mode)`
is executable as the current-assignment resolver: it starts from
`0x08060A40(row)`, builds same-owner cities through `0x080AC238`, scans
`0x0800A9A0(..., 0x0200, 6/7, 0, dst)` candidates, and accepts the first
`0x0801B194` predicate hit. That predicate rejects linked-root officers, gates
on runtime-A flag1/flag2 by mode, and compares `0x08006EBC(officer)` assigned
area. `0x080C126C` computes the current-assignment bucket from the assigned
officer, task-month delta, politics, trait gate, and route penalty, merges it
with the candidate-list maximum from decoded `0x0800C004(city, row, out)`.
`0x0800C004` appends the `0x0800A9E4(0x10, city, dst)` and
`0x0800A9E4(0x40, city, dst+count*2)` spans, filters candidates through
`0x0800BFB4(officer, row)` when row is not `0xFF` or `0x08008F24(officer)`
when row is `0xFF`, writes the `0xFFFF` sentinel, and sorts with
`0x0800BE30(out, 2, 0)`, whose `0x08008B60` mode `2` dispatches to
`0x08006BAC` effective intelligence. Each `0x08007CF4(officer)` reads
runtime-B halfword `+0x08` through `0x0800680C`, computes
`0x080713A8(value, 0x70)`, and subtracts one before the candidate maximum. The
scorer preserves the larger existing grid byte when `mode == 0`, and writes
`0x020136F7 + row*0x2B + city`. The task-month helpers are executable:
`0x0800744C` reads runtime-B byte `+0x04` through `0x0800680C`,
`0x0801C6A4` returns its low nibble after `0x080073D8(officer, kind)` passes,
and `0x0801C6F8` returns its high nibble.
The `0x08018EE8` callee now has a decoded call-plan surface for its
mode/control branches:
mode zero shows message `0x16` through `0x080B60D0(0x02013400, 0x16)` and
refreshes the city byte through `0x0806DD78`; nonzero mode reads signed
`0x02010DA4`, either refreshing directly when nonzero or forwarding computed
`0x080AAB60` x/y output to executable `0x0806D46C`, which writes the low
halfwords to `0x020110FA` and `0x020110FC`, then calling `0x0806E2F0(0)` and
`0x08070DA0(0x0201069C)`. The `0x080AAB60` coordinate helper is now executable:
city bytes `0..0x2A` read `0x081F6EE4 + city*4`, write `raw_x - 0x10` and
`raw_y + 0x18`, and out-of-range city bytes write zeroes. The `0x0806DD78`
refresh helper is decoded through its nested `0x080AAB60(city,&x,&y)` call and
signed x/y forwarding to executable `0x0806D4A0`. The `0x080710D8`
weighted-average dependency used by `0x0806D4A0` is executable through the
`0x080CBB6C` signed quotient helper, which is audited across 194 direct callers:
ordinary division truncates toward zero, while denominator zero calls the
`0x080CBC00` return stub from its wrapper and returns zero. The companion
`0x080CBEE0` signed remainder helper is audited across 63 direct callers, uses
the same trunc-toward-zero quotient convention for its ordinary path, and also
returns zero through the same divide-by-zero wrapper. The `0x0806D2F0`
coordinate-step dependency is executable for direction indices `0..8`,
including decoded `0x080CC028` unsigned remainder for `direction % 3`, the
`0x020110FA/FC` edge gates, `0x081F7490/0x081F74A2` step tables, eight update
iterations, and lower `0x08001214`/`0x080012EC` calls. `0x080CC028` is audited
as a 90-caller ROM helper with an executable divide-by-zero tail through
`0x080CBC00`, a four-caller no-register-write return stub; the caller then
returns zero. The
companion `0x080CBFB0` unsigned quotient helper is executable and audited across
239 direct callers; its zero-denominator branch returns the numerator register
unchanged rather than zero.
`0x0806D4A0` scroll helper is executable for no-op, diagonal interpolation,
vertical, and horizontal paths when current `0x020110FA/FC` is supplied. The
`0x0806E2F0` mode-apply helper is executable for the ROM no-op branch used by
this path (`0x02010DA4 == 0` and mode `0`), and its active UI refresh branch is
recorded as a call-plan with lower helper boundaries. `0x08070DA0` is executable
through `0x08070B9C` special-force scan over the
`0x0201351D + candidate_force` raw flags, scan/direct force-summary selection,
`0x08061630` force runtime `+0x04` bit-6 gate, score-to-message thresholds
`0/1/1001/5001/10001 -> 0x26..0x2A`, and the `0x080B6004(0x020133FC,
message_id, 1)` text-packet wrapper. `0x08000C60(state_byte, 0)`, called by
`0x080B6004`, is executable for out-of-range reset, unchanged current state,
and changed current-state branches around `0x0200D851`; its lower
`0x08000B6C` reset helper is executable through the `0x08107D54` handler-index
table and `0x08107C88` handler-record table. The nested `0x080C9AA4`
activate, `0x080C9B70` reset, and `0x080C9C3C` prepare table wrappers are
executable; `0x080C9A00` prepare apply is executable when explicit handler raw
is supplied. `0x080CA2BC` reset apply is executable through its signature gate,
handler flag update, and item loop; `0x080C9678` reset-item apply is executable
for inactive, empty-list, and linked-list no-callback paths, and its dynamic
`0x080C9668` `BX r3` trampoline records callback target, Thumb entry, and
argument. Dynamic callback target bodies remain explicit. `0x080CA1D8` activate
apply is executable through its signature gate, guard, handler writes, item
activation loop, and `0x080C9678` no-callback paths; its optional
`0x080C9FBC(row_flags)` tail helper is executable through its signature gate
and work/IO flag writes. Its nested `0x080CA0A8` helper is executable through
the signature-window gate, work word/DMA control setup, and BIOS `CpuSet`
wrapper `0x080CAF14`; `0x080C9F18` is executable through its table lookup,
signed-quotient timer setup, `0x080CA124` restore helper, and explicit VCOUNT
wait sequence. `0x0806E2F0` is executable for the ROM no-op branch and now
executes decoded active-branch helpers for `0x0806CC2C` signed-delta handling
when `0x02010DA6` is supplied, `0x0806B198` and `0x0806B1C4` profile palette
copies through `0x08001398`/`0x08001368`, `0x08001214`/`0x080012EC`
coordinate work writes, `0x0806D2A0` profile view scene/tile/tilemap setup
through `0x080B1ED4`, `0x08002698`, and `0x080014C4`, `0x0806CC84` menu
tilemap refresh through `0x0800117C`, `0x08000EAC -> 0x08001F74`,
`0x08001440`, and `0x080015B0`, the fixed five-copy `0x0806E1C0` profile
palette batch, `0x0806B6FC` profile tile load control flow, fixed
`0x0806B838` tile load through `0x080013C8`, `0x080B29A8` text-object
tile-span writes when `0x0201CE48` and `0x0201CE6E` are supplied, and the
`0x0806CC1C -> 0x0806CBB8` refresh path.
`0x0806CBB8` reads explicit
`0x02010DA6`; nonzero returns immediately, while zero runs the ROM 17-step
`0x0800117C(16-i)` / `0x08001950(2)` loop and writes `1` back to
`0x02010DA6`. Remaining active-branch boundaries are the still undecoded UI
helpers, palette and tile DMA materialization when explicit raw buffers are
not supplied. The `0x08001950 -> 0x080CAF18` display-wait lower call is
decoded through the BIOS `swi #4` trace. The direct
`0x0801A3A2..0x0801A4B8`
upper-turn callee list no longer has an undecoded entry; the runtime executes
the post-unification tail through `0x080AC4E4` and conditional
`0x080C152C(current_force, 1)`, while lower UI/native subcalls and the broader
non-war policy choices remain explicit boundaries. The
`0x08019FA8..0x0801A120` direct-callee surface is audited and appears in
runtime traces; the live `0x08019FA8` executor runs `0x08011BE8` after
`0x08012B74` and before the `0x0801A084` city-command loop.
`0x08011BE8..0x08011C54` is executable as the ROM resource-balance dispatch
shell: it reads current force byte `0x0201069C`, uses `0x080615D0` to read
`0x02013500+0x1D+current_force` before and after two repeated `0x0801A930` prechecks,
dispatches non-special forces to child bodies `0x08011838` and `0x08011568`,
and dispatches zero precheck results to child bodies `0x080109B0` and
`0x080106BC`. Child-C `0x080106BC` is executable: it computes the ROM
`90/50/10` threshold from `0x08061704`, `0x0806180C`, and `0x0806AC84`, walks
the current force city chain through `0x08060A40`/`0x080A821C`, filters `0xFF`,
selected-special, and blocked cities, gates on resident count,
`0x08071468(threshold)`, and `0x0200E2D8 + city*0x22 + 0x12`, then calls
executable `0x0801055C(city)`. `0x0801055C` selects a candidate through
`0x0800DC88(city, 3, 0x1000-or-0x10, 0x14, 2, 0x020106A8)`, finds empty areas
through `0x0801B220(current_force, area, 0)`, chooses an area and task month
through `0x08071500`, marks the officer through `0x08008EB0` and
`0x0801C87C(officer, 7, month)`, and writes assigned area through executable
`0x08006EFC(officer, area)`. The child-B local random officer selector
`0x08010814(city, alternate_city, selector_flag)` is executable: nonzero
selector flag builds `0x0800A9E4(0x0F, alternate_city, 0x020106A8)`, zero
selector flag appends `0x0800A9E4(0x40, city)` and `0x0800A9E4(0x80, city)`,
selects `0x020106A8[0x08071500(count)]`, and rejects the owner force's raw
`+0x00` head officer through `0x08009040`. The child-B local neighbor target helper
`0x08010B08(city)` is executable: it scans six `0x080AAACC(city, slot)`
neighbor slots, skips `0xFF`, invalid `0x080AA7C8` cities, same-owner
`0x080A8960` cities, and neighbors whose `0x080ACA08` resident count is at
most one, then returns the first accepted neighboring city or `0xFF`.
Child-B `0x080109B0` is executable as a ROM scan shell: it computes the
`90/50/10` threshold with the first branch using `min(city_count, 5) * 2`,
walks the current-force city chain through `0x08060A40`/`0x080A821C`, gates on
selected-special, blocked city, resident count, two `0x08071468(threshold)`
calls, and `0x0200E2D8 + city*0x22 + 0x12 > 0x2000`, then calls decoded
`0x080108DC(city)` unconditionally when the branch is reached; there is no
production execution switch. `0x080108DC` executes actor selection through
`0x08010814` and target building through
`0x0800DC88(city, 3, 0x10, 0x14, 1, 0x020106A8)`. Recruit resolve
`0x0809A560(target, actor, 0, 0, 0)` is executable through the mole flag,
nested `0x0800C244(target)` mole chance helper, candidate-filter, hard-fail,
persuasion-score, bonus, capped-add, and random chance branches. The
recruit-used relocation wrapper `0x0800A2AC -> 0x0800A0BC` executes modes `1`
and `3`: mode `1` removes the actor from city slot5 through `0x08009AF8`,
mode `3` removes the actor from the captive chain through `0x08009C04`, and
both run owner/loyalty/runtime-B cleanup plus `0x08009924` city insertion,
including the force-head setup through `0x08007C00`, `0x08007BC8`,
`0x080AA5A4`, and `0x080092FC(force_head=True)`, plus the invalid-city
owner-transfer path through `0x08006F48 -> 0x080AC004 -> 0x08007BC8`.
`0x080AC004` now executes the data path through `0x080ABFA4`,
`0x080ABFD4`, `0x080A8990`, and `0x080AA5A4`; its two `0x080C0F04`
force/city refresh calls execute the single-grid-cell refresh path, including
the `0x02013500+0x1D+force` flag gate, owner-match branch, wandering-city
branch, and inlined selector-score body. Other
`0x0800A2AC` callers/modes remain outside this recruit surface.
Child-D `0x08011568` is decoded as a shell: it reads
`0x0201069E`, gates through `0x080085C0(head, 0x32)` and `0x08071468`,
scans officer ids `1..400` through `0x08006F48`, `0x080071E0`,
`0x08007CBC`, and decoded `0x08007C38` status `0x0200` gate, executes
`0x080103B4(officer)` and ORs returned bitmasks, then calls decoded
`0x0801115C` and ORs
current-force city-chain `0x080113C0(city)` bitmasks while walking
`0x08060A40`/`0x080A821C`.
`0x08010D40` is executable: it reads the head officer from `0x0201069E`, skips
item slots whose `0x0201345C+0x0E+slot*4` byte is `1`, tests possession through
`0x0805F9A8`, reads records from `0x082197C0`, keeps one representative for
item types `0/1/2`, `4`, and `5`, appends only same-category duplicate items to
the candidate list, returns `0xFFFF` when no duplicate exists, otherwise returns
`candidates[0x08071500(count)]`. `0x08010ED8` is executable as the
target-officer selector: it rejects invalid item slots, scans same-force
officers through owner/summary/status gates, filters existing item groups with
the ROM masks for item types `0/1/2`, `4`, and `5`, sorts by intelligence,
martial, or leadership+martial as the item type requires, and returns `0xFFFF`
when the ROM threshold fails. `0x0801115C` executes that item picker and target
selector when state/RNG inputs are supplied, or accepts explicit selector
results: `0xFFFF` returns `0`, otherwise it transfers the item through
`0x0805FAF8`, adds `0x0805FE94(item, 5)` loyalty through `0x08007028`, sets
runtime-A `0x8000` through `0x08007A0C`, and returns `1`. Its local bitmask
helper `0x080103B4` is executable: it evaluates the
`0x0800C158`/`0x0800C1AC`/`0x0800C1F0` predicates, applies `0x08071500`
thresholds, sets runtime-A type `2`/`3`/`1` through `0x08007210`,
conditionally fills city runtime `+0x0C`/`+0x0E`, and adds loyalty through
`0x08007028`. `0x080113C0` is executable: it calls
`0x080111E8(city, 0x020106A8)`, whose local `0x0809B6D0` materializes
`0x0800A9E4(0x10, city)` candidates, rejects sentinels, owner-force raw
`+0x00` head officers through `0x08009040`, and runtime-A `0x4000`, then sorts by mode `5` and
applies the `0x08071500` limit plus `0x080085FC`/`0x08006FC8` loyalty
thresholding. `0x080113C0` computes per-candidate spend from `0x0800F244`,
`0x080CBFB0`, `0x0806AC84`, and `0x08071500`, uses `0x080ABCD4`/`0x080ABD14`
charm and profile-distance inputs to derive loyalty deltas, applies only
entries marked in `0x02010A10` through `0x08007028` and
`0x08007A0C(0x4000)`, subtracts city gold through `0x080A8608`, and records a
pending native trace only when the required `0x02010A10` marker mirror is
absent. The live `0x08019FA8` executor materializes that work-RAM mirror as
zeroed `0x02010A10` bytes and writes back every global
`0x0806AF04(0x02010A10, count, value)` fill before `0x080113C0` reads it.
Child-A `0x08011838` is executable as the ROM prisoner-return/exchange
packet: it builds the envoy candidate through `0x0800DBC8`, selects the target
force through `0x080117E4`, resets `0x0200EA94` through
`0x08095880`/`0x0809FE40`, selects the target-held current-force prisoner
through `0x080116A4`, selects the current-held exchange prisoner through
`0x08011744`, stages the packet fields, runs `0x080A0C98(5)`, resolves
non-special targets through `0x0809C488(0) == 0`, routes special-force
negotiation through the modeled `0x0809DCCC(1)` packet, and applies the
success/failure `0x08060BB4`/`0x08060B68` relation tails.
Prisoner-force random selector helper `0x080117E4` is executable:
`0x0809EC70(current_force, 0x020109F6)` materializes candidate forces, zero
candidates return `0xFF`, and nonzero candidates return
`0x020109F6[0x08071500(count)]`.
`0x08011C54..0x08011ECC` is executable as the ROM resource-balance score
helper: it reads soldiers, gold, food, and `0x0200E890` row `+0x08`, scores
positive/negative resource gaps, maps both scores through the `0x081E4E2A`
limit and `0x081E4E2C` halfword table, and returns the ROM halfword difference.
`0x08012B74..0x08012EA4` is executable as the second city-buffer resource
transfer pass: it gates on city count/random/precheck/`0x0800DCEC`, scans all
43 city slots, scores accepted cities through `0x08011C54`, sorts through
`0x080AC954`, selects a source through `0x080ABC34` and `0x08011ECC`, optionally
flags one actor through `0x0800DC88` and `0x08008EB0`, then applies the direct
`0x08095664/0x08095734/0x08095880` subtract/add/clear sequence and recomputes
source/target scores. `0x08018798` now has a composite surface that runs the
decoded planner prefix, food-loyalty/conscript stage, food-loyalty/sanzoku
stage, manufacture/weapon stage or jump, and final delegate stage through the
`0x08018E96` epilogue. The inline `0x0801A084..0x0801A108` city-command loop
inside `0x08019FA8` is executable when the caller-provided `r7` byte buffer is
supplied: it scans to the `0xFF` sentinel, gates each city through
`0x080ABC34`, `0x080AA790`, and `0x080AA7C8`, writes `0x020101B8`, records the
`0x0806D138(3)` arg-3 early-return view helper trace, calls `0x08018798`, and clears
`0x020101B8` on exit. The same helper's non-3 branch has decoded control-flow
and call-plan coverage, including the optional head-officer name path and the
eight-copy `0x02030000 -> 0x02030400` tile repack when explicit raw buffers
are supplied; lower VRAM/render side effects remain explicit. The upper caller
buffer build `0x0801A2B2..0x0801A2C8`
is executable: it reads current force `0x0201069C`, calls `0x08060A40`, then
calls `0x080AC238(1, head_city, r7)` to write city bytes plus the `0xFF`
sentinel. The live executor now feeds this built buffer into the decoded
`0x0801A084` loop, so public non-war COM turns use the decoded
`0x08019FA8` city-command body rather than legacy Python policy choices. The
decoded `0x0800FF4A` writer supplies the `0x0200E2D8` policy/resource work
window consumed by that city-command body.
`0x08018798..0x08018EE8` is identified as the large COM city-command planner and directly calls command
apply targets `0x08098B84`, `0x080942D4`, `0x08098CD0`, `0x08098D68`, and
`0x080947F4`. Its resource target helpers `0x080164D8` and `0x08016694` are
executable. The planner prefix is executable through the `0x0801A8D0`
ready-officer gate: it reads `0x0201069C`, calls `0x0800DCEC(force, 3)`, and
returns through the `0x08018E96` epilogue when that gate returns zero. Otherwise
it reads current city `0x020101B8`, people loyalty `0x080A8FE8(city)`, and head
officer `0x0201069E` profile `0x0800837C`; loyalty at least `80-profile` allows
one resource candidate through `0x0800DC88(city, FF, 10, FF, 1, 0x020106A8)`,
then `0x08016AD0`, and `0x08016DF4` only if the food-resource branch returns
zero. It then executes `0x080180D8(city)` and calls `0x0801A8D0(city)`;
nonzero returns through `0x08018E96`, while zero enters the following executable
stages. The audit locks the prefix BL order, literals
`0x0201069C`/`0x020101B8`/`0x0201069E`/`0x020106A8`, a gate-zero return sample,
and a city-policy-then-continue sample. The `0x0801886C..0x08018C5C`
food-loyalty/conscript stage is executable: it calls
`0x0800DC88(city, 4, 0x10, 0xFF, 400, 0x020106A8)`, calls
`0x08017D30(city, count, 0x020106A8)`, then executes the decoded
`0x08018896..0x08018A60` initial amount path and
`0x08018A70..0x08018C5C` conscript branch. The audit locks its BL window,
`0x020106A8`/`0x0201069E`/`0x0200E890` literals, a nonzero initial-amount
sample entering `0x08018A70`, and a zero initial-amount sample continuing at
`0x08018C5C`. The `0x08018C5C..0x08018D5C` food-loyalty/sanzoku stage is
executable: it repeats `0x0800DC88(city, 4, 0x10, 0xFF, 400, 0x020106A8)` and
`0x08017D30(city, count, 0x020106A8)`, reads resident count through
`0x080ACA08`, shared gate core `0x0800DEB0`, and sanzoku through
`0x080A9218`, computes the sanzoku candidate limit through `0x08071590`,
`0x0806ACB8`, and `0x0806AC84`, then follows the ROM gates: nonzero
`0x08071468(sanzoku)` continues at `0x08018D5C`; zero runs `0x08098CD0`,
selects candidates with `0x0800DC88(city, 1, 0x1000, 0xFF, limit,
0x020106A8)`, compares the count with `0x08071500(3)`, and can enter
`0x08017AC4` before jumping to `0x08018E2A`. The audit locks its BL window,
both `0x020106A8` literals, a probability-skip sample, and a sample entering
`0x08017AC4`. The `0x08018D5C..0x08018E2A` manufacture/weapon stage is
executable and consumes the sanzoku local staged by `0x08018C5C` instead of
rereading the city. The manufacture branch gates through `0x0800DFA4(city)`,
`0x08071468(sanzoku >> 1)`, `0x08098D68(city)`, and
`0x0800DC88(city, 3, 0x1000, 0x15, 1, 0x020106A8)`; a nonzero candidate count
selects `0x020106A8[0]`, calls `0x08017670(city, actor)`, and jumps to
`0x08018E2A`. If manufacture does not enter, the weapon branch gates through
`0x0800DFA4(city)`, `0x08071468(sanzoku >> 1)`, and
`0x0800DC88(city, 0xFF, 0x10, 0xFF, 1, 0x020106A8)`; a nonzero candidate count
selects `0x020106A8[0]`, calls `0x08017308(city, actor)`, and continues at
`0x08018E2A`. The audit locks the BL window, both `0x020106A8` literals, a
manufacture-branch sample, a weapon-branch sample, and the `0x08008B60(mode=0x15)`
candidate-sort dependency. The `0x08018E2A..0x08018E96` final delegate stage is
executable: `0x08098CD0(city)` can return directly through the epilogue, otherwise
the stage reads `0x080A9218(city)` and returns when sanzoku is greater than `99`.
For sanzoku at most `99`, it calls
`0x0800DC88(city, 1, 0x10, 0xFF, 10, 0x020106A8)`; a zero candidate count returns,
while a nonzero count fills `0x02010A10` markers through
`0x0806AF04(0x02010A10, count, 1)`, calls
`0x080947F4(city, 0x020106A8, 0x02010A10, 1)`, and returns through `0x08018E96`.
The audit locks the BL window, `0x020106A8`/`0x02010A10` literals, a validator
skip sample, and a delegate-apply sample. `0x080164D8` builds the gold target from metric C/A delta,
scenario-month span, city report weight sum, `0x0200E890` row `+0x08`, input
delta, city-valid-head profile scaling, and `0x080AAD4C(0x10)`. `0x08016694`
builds the food target from metric D/B delta, `0x080CBEE0(18-month, 12)`,
people loyalty deficit, input delta, city-valid-head profile scaling,
`0x0200E890` row `+0x08`, and `0x080AAD4C(0x11)`. Its resource-delta wrapper
helpers are executable using those decoded target helpers. `0x08016890` returns
`max(0x080164D8(city,arg1,arg2) - city_gold, 0)`, `0x080168E0` reads city
soldiers and forwards to `0x08016890`, `0x08016920` returns
`max(0x08016694(city,arg1,arg2) - city_food, 0)`, `0x08016970` reads city
soldiers and forwards to `0x08016920`, `0x080169B0` returns
`max(city_gold - 0x080164D8(city,arg1,arg2), 0)`, `0x08016A00` reads city
soldiers and forwards to `0x080169B0`, `0x08016A40` returns
`max(city_food - 0x08016694(city,arg1,arg2), 0)`, and `0x08016A90` reads city
soldiers and forwards to `0x08016A40`. The wrapper BL windows and delta
directions are audited. Its `0x08016AD0` food-resource branch and
`0x08016DF4` gold-resource branch are executable: they select the ROM weight
from `0x08070CE4` or city runtime bytes `+0x2D/+0x2C`, combine decoded
resource deltas with metric C/A and D/B deltas through `0x0806ACB8` and
`0x0806AC84`, gate on city `+0x56` flags and static-unlimited/runtime
`+0x4E/+0x4C` quota getters, apply `0x0800DE48`/`0x0800DDF8` threshold rules,
then execute the ROM add/subtract tail and `0x08008EB0` actor action flag when
the branch applies. Its weapon-supply amount helpers are executable for
`0x08017100` horses, `0x080171A0` crossbows, and `0x08017254` strong crossbows:
they apply the ROM `0x080AA7F4` mode skip where present, city `+0x56`
availability flags, static city `+0x1C` unlimited flags, runtime quota
halfwords `+0x50/+0x52/+0x54`, runtime price bytes `+0x30/+0x2E/+0x2F`,
`0x0800F244` gold availability, `0x080CBFB0` quotient, `0x0806AC84` caps, and
the ROM horse/crossbow/strong-crossbow need helpers
`0x0800F014`/`0x0800F050`/`0x0800F08C`. The enclosing `0x08017308`
weapon-supply branch is also executable: it scores the three helper amounts
with ROM table `0x081E1A54 = (2, 1, 3)`, sorts indices with the ROM `<=` swap
rule, recovers the final amount via `0x080CBFB0(score, weight)`, gates it
through `0x0806AC84(amount, 0x14)`, and executes the ROM apply case. Case 0
adds city `+0x26` through `0x080A9820`, subtracts `+0x50` through
`0x080AA358`, and charges `0x080A9D48`; case 1 adds `+0x24` through
`0x080A9470`, subtracts `+0x54` through `0x080AA4D8`, and charges
`0x080A9AF8`; case 2 adds `+0x22` through `0x080A9390`, subtracts `+0x52`
through `0x080AA418`, and charges `0x080A9C20`. Each apply case subtracts gold
through `0x080A8608` and sets the actor action flag through `0x08008EB0`. Its
`0x08017670` manufacture branch is executable: it reads city tech through
`0x080A8DA0`, enables choices at tech `20/40/60/80/100`, evaluates
crossbow/strong-crossbow/repeating-crossbow/ram/catapult needs through
`0x0800F050`/`0x0800F08C`/`0x0800F0C8`/`0x0800F140`/`0x0800F104`, scores them
with ROM table `0x081E1A5A = (1, 2, 20, 500, 1000)`, sorts enabled indices
with the ROM `<=` swap rule, computes the selected amount from need, capacity,
unit cost, and `0x0800F244` gold availability, then writes manufacture choice
to city `+0x58` bits `0x0700` through `0x080AA828`, amount to city `+0x4A`
through `0x080AA890`, stamps the actor timed manufacture task through
`0x0801C87C(actor, 5, months)`, and subtracts gold through `0x080A8608`. The
shared `0x0800AD5C(count, attr_index, officer_list)` officer-attribute sum
helper is executable: it consumes exactly `count` halfword officer IDs, scores
each through `0x08008B60`, supports the complete ROM dispatcher `0x00..0x31`,
and returns the low halfword of the accumulated score. The implementation locks
the low table `0x081E179C`, high table `0x081E17E0`, and direct modes
`0x2F/0x30/0x31`; out-of-range modes return zero. Modes
`0x22` and `0x23` execute the ROM bit-or-item rule: runtime-A capability bit
19/20, or `0x0805FF2C(officer, 0x22/0x23)` returning nonzero. The item-effect
scan path is executable through `0x080074AC`, `0x0805F9A8`, and `0x0805FE94`.
The `0x08017AC4` sanzoku timed-task
branch is executable: it reads city soldiers and sanzoku, applies the
`0x08070CE4`/`0x080ABC04` climate-special weight, with `0x080ABC04`
resolving the city owner and reading `0x080615D0` `0x0201351D + owner`, computes
`0x08070FB0(soldiers)`, uses `0x0800AD5C` mode `1` and mode `0` sums to reduce
the active officer count until the weighted score is at most `17`, simulates
monthly sanzoku gain up to the `0x0800DFA4`-selected cap of `12` or `3` months,
applies the slow-gain `mode=1` adjustment, fills `0x02010A10` markers through
`0x0806AF04`, writes the `0xFFFF` sentinel, and delegates task stamping to
`0x080947F4`. The `0x08017D30` food-loyalty branch is executable: it reads the
head officer from `0x0201069E`, derives the loyalty threshold through
`0x0800837C`, chooses either the low-loyalty metric-D/B food path or the
soldier/report-value path, applies the ROM `>2000 -> 1000` amount cap or
`amount//10 + 0x08071500(amount>>2)` jitter, then computes final amount and
people-loyalty gain from actor charm, head charm, `isqrt(population)`,
climate/special-force divisor, loyalty deficit, `0x0807104C`, and
`0x080710A0`. When the gain is greater than one, it executes the ROM apply tail:
`0x08071148` capped loyalty add, `0x08008EB0` actor action flag, `0x080A86E8`
food subtraction, and `0x080A900C` city people-loyalty setter. The setter writes
city runtime byte `+0x1E` and clears report/cache flags through
`0x080AB080(city, 0x0011)`. If the gain is insufficient, the decoded branch can
delegate to the tail candidate's `0x08016AD0` food-resource branch. The
`0x080180D8` city-policy branch is executable. It reads the `0x0200E2D8`
policy work table, clears existing policy slots, adjusts domain priorities from
resource gates, sorts domains by score, builds and sorts `0x020106A8`
candidates through `0x0800BEF4` with callback pointer `0x0800B3D5`, computes
investment from `0x0801D934`, gold surplus, and `0x08071500`, then applies the
policy through `0x080A9EA8` plus `0x080A8608` or clears staged slots through
`0x080AA070`. `0x0800B3D4` scores policy candidates as politics plus runtime-B
progress, reduced by one quarter when `0x08008E84` is nonzero. `0x080A9E70`
reads city runtime halfword
`+0x32 + domain * 2`; `0x080A9F98` reads city runtime halfword
`+0x3A + domain * 4 + slot * 2`. The `0x080A9FDC` officer-slot setter writes
the same slot halfword, clears an old non-`0xFFFF` officer through
`0x0800727C(old, 0xF0)`, then assigns the new officer task kind through
`0x0800727C(officer, domain)`. The `0x080AA070` clear/refund helper clears an
old officer task kind, compacts slot 1 into slot 0 when clearing slot 0, and
when both slots become `0xFFFF`, refunds the policy halfword to city gold
through `0x080A85C4` before clearing the policy field through
`0x080A9EA8(city, domain, 0)`. The `0x080A9EA8` field setter writes city
runtime halfword `+0x32 + domain * 2`. The `0x0801D934` city-policy monthly
cost helper is executable: it dispatches through the `0x081E2374` getter table
for development, flood control, commerce, and tech, scans candidates until
`0xFFFF`, sums officer runtime-B byte `+0x06` progress through `0x08007E4C`,
uses `0x080090AC` for the first-pair compatibility metric or `75` for
single/empty lists, computes politics through `0x0800AD5C(count, 3,
officer_list)`, and returns `u16(count * 90 + 70 - politics_sum -
0x080CBB6C(75 - pair_metric, 3) + (current_policy >> 2))`. Its
conscription child path now has
executable surfaces for the
decoded `0x08018896..0x08018A60` initial amount sequence, the `0x08098B84`
validator, and the `0x08018A70..0x08018C5C` amount-cap/apply sequence. The
initial amount surface
applies the ROM resource gates, disorder/loyalty random gates,
`0x0200E890` row `+0x08` need selector, soldier-need or soldier-floor branch,
profile jitter, and `0x080086B0 -> 0x080710A0` profile scaling. The
`0x08018A70` surface then applies the population, garrison, population-floor,
people-loyalty, climate/special-force divisor, and `0x0800F1F4`/`0x0800F278`
report-value quotient caps in ROM order. When `execute_apply=True` and the
final amount is greater than 19, it executes `0x080942D4` instead of only
recording an apply call. `0x080942D4` consumes two `0x08071500(10) + 6` seeds,
applies the people-loyalty penalty through `0x080CBB6C` and `0x080A90B4`,
recomputes sanzoku and toboku through `0x080710D8`, subtracts gold, food, and
population with floor-at-zero helpers, adds city soldiers with static-city cap
and force-summary sync, then sets the actor `0x4000` action flag and city runtime
`+0x56 |= 0x0400`. Its selected-special completion branch executes
`0x080AA960 -> 0x080A8724 -> 0x0807F5B0 -> 0x080B1540`, formats reference
texts `865/1311` through work buffer `0x0201059C`, and emits the matching
`strategic_conscript_completed` player-visible event. This closes only that
exact completion path. The `0x08098B84` validator executes the ROM gates for the
monthly city flag `0x0400`, gold and food minimums, garrison versus population,
and population floor; failure UI calls through `0x0807F5B0`/`0x08018EC4` and
the selected-special tail `0x080B15D0` are recorded as native call-plan
boundaries. The shared `0x08098CD0` city soldier/selector validator is also
executable: it checks `0x080A8724` soldiers, calls `0x080ABC34` for
selected-special messages, and executes `0x080D0F70(0x210, city, 4)` through
`0x0800AA24`; its message presenters `0x080B1590` and `0x080B1540` remain
native call-plan boundaries. The shared `0x08098D68` city selector/detail
validator is executable as `0x080D0F70(0x210, city, 5)` plus
`0x080ABC34`; its selected-special message path executes `0x080AA7F4` city
`+0x58` masked index and `0x080AA864` city `+0x4A`, while
`0x0807F5B0`, `0x0807F574`, `0x08018EC4`, and `0x080B1540` remain native
call-plan boundaries. `0x08018798`'s `0x08018E96` target is the planner
epilogue return label, not the text-copy wrapper. The shared text-work wrappers
`0x08018EA0` and `0x08018EC4` are executable when explicit source c-strings are
supplied: `0x08018EA0` runs `0x0806AB70(0x0201059C, src)` as a NUL-terminated copy, and
`0x08018EC4` runs `0x0806ABB0(0x0201059C, src)` as a NUL-terminated append.
Their upstream text generation and presenter calls remain explicit UI/data
boundaries. The `0x080947F4` apply shell is executable: it walks the
`0x020106A8` halfword candidate table until `0xFFFF`, uses the parallel
`0x02010A10` marker bytes, stamps each marked officer through
`0x0801C87C(officer, 4, mode)` with exact `0x08008EB0`, `0x0800727C`,
`0x08007470`, and `0x08007A0C` runtime-A/B writes, and then applies
`0x080AA638(city, 2)` to OR city runtime `+0x58`. The lower resource setters
used by the resource trade branches are executable for `0x080A85C4` capped
gold add, `0x080A8608` gold floor-subtract, `0x080A86A4` capped food add,
`0x080A86E8` food floor-subtract, and
`0x080AA1D8`/`0x080AA298` city runtime halfword floor-subtract writes. The
`0x08018798` planner body is executable through the `0x08018E96` epilogue,
including the composite stage-sequence surface.
`build_scenario()` initializes the RAM work mirrors needed by the COM upper-turn
tail: `0x0201A9A4`, `0x0201C44C`, `0x080AAB0C`, and `0x0200FE8C`. The
`0x080AAB0C` city contact matrix is materialized from the static
`0x080AAACC` neighbor slots and drives `0x0806270C` force-contact bit0 rebuild.
The broader
upper COM turn also executes the decoded `0x08012968` city-buffer dispatch
surface from the modeled `0x08019FA8` tail: it rebuilds force summary through
`0x08061B4C`, materializes `0x0800FC0C -> 0x0200E890`, runs `0x0800FF0C`, then
enters `0x08012968`. That dispatch gates on `0x080615D0`
`0x02013500+0x1D+current_force`, `0x0806180C` city count,
`0x08071500(5)`, decoded `0x0801A930`, and `0x0800DCEC(force, 3)` whose
special-force gate also reads `0x0201351D + force`. The
`0x0801A930` precheck walks the force city chain through
`0x08060A40`/`0x080A821C` and calls decoded `0x0801A8D0(city)`, which walks
`0x080A827C`/`0x08006880` officer chains and returns zero when any officer
fails `0x08008E84`. After those gates, `0x08012968` requires the exact
caller-materialized `0x0200E890`, scans city bytes `0..0x2A` through
`0x080A8960` and `0x080AA790`, executes all 43 `0x080AC5C4` score writes, and
builds the local city buffer. Missing work is rejected instead of replaced with
zeros. `0x080AC954` consumes the generated `0x0201C708` halfword table, writes
`0x0201059A = 0xFFFF`, calls the
`0x080AC604` callback through `0x080CBB38`, stages scores in `0x020101BA`, and
uses `0x080AC62C` for mode `0` descending order or `0x080AC7C0` for nonzero
ascending order. Accepted cities write
`(((row+0x0A) << 8) + 4 - (row+0x08)) & 0xFFFF` into `0x0201C708[city]`,
and rejected cities write zero. The old sorted-buffer and prebuilt-score-table
injection routes have been removed; the live dispatcher sorts and calls
`0x0801256C` for every sorted city. `0x0801256C` is decoded as the per-city COM
transfer planning surface: it gates on `0x080D058C(0x20, city)`, the
`0x08071500(4)` random check, scans same-owner unblocked neighbor slots through
`0x080AAACC`, `0x080A8960`, `0x080AA790`, and decoded `0x080ABC34`
selected-special-force gate results,
selects the best neighbor by the ROM metric/row/pressure/tie-random order,
calls the decoded `0x0800DC88` candidate wrapper through `0x0801AA80` and its
`0x0800DB3C` selector: the `0xFF` selector branch sorts through `0x0800BEF4`
with callback `0x0800B1E5`, writes the ROM sentinel when the limit cuts the
list, and returns `0x0806AC84(limit, count)`. `0x0801256C` then sorts the
resulting candidate buffer through `0x0800BEF4` with callback `0x0800B291`,
truncates with `0x0806AC84`, fills `0x02010A10` markers through `0x0806AF04`,
executes `0x08011ECC(city, selected, 0)` packet setup, and then executes
`0x08092564(target, 0x020106A8, 0x02010A10, 0, 0)`. The modeled
`0x08011ECC` body clears `0x0200EA94`, rejects `0xFF` or same-city input,
uses `0x0200E890` row `+0x08` to choose the ROM branch, writes packet fields
at `+0x0A/+0x0C/+0x0E/+0x12/+0x14/+0x16/+0x18/+0x1A/+0x1B`, and returns one
only when gold `>100`, food `>200`, or soldiers `>20`. The subsequent
`0x08092564` apply performs marker-gated officer movement, `0x4000` action
flag/task-byte clears, prisoner marker tail, and
`0x08095664/0x08095734/0x08095880` packet subtract/add/clear.
`execute_strategic_com_turn()` now runs the decoded `0x08019FA8/0x0801A084`
city-command body for non-war COM work whenever a ROM RNG is supplied,
independent of the `allow_war` flag. With `allow_war=True`, it then invokes
`StrategicAI` only for the ROM-backed
`0x08019B4C -> 0x0808F630` active-war/alliance selector. It does not run the
older neutral-city claim or same-force empty-city redeploy fallback in this
public COM path. The older reward, redeploy, neutral-city claim, build, conscription, training, and CITY-policy
chooser methods remain only as direct-call compatibility surfaces, not exact
GBA COM branches. When those legacy methods are invoked directly, their
available-officer pools still require both the local acted mirror and ROM
`0x08008E84` runtime-A `0x4000` gate to be clear.
When a ROM RNG is available, `execute_strategic_com_turn()` first applies the
`0x08019FA8` caller gate for
`0x08015E20`: non-special forces run the confirmed prefix while
`0x02013500 bit 0x20` is clear. The implemented prefix writes the
`0x0200E26C/0x0200E26E..0x0200E276` profile coefficient work fields, scans the
modeled `0x0200E278` special-force request records for the relation-decay loop,
applies the `0x0809FAF4` low-level break-alliance side effect when
`force+0x09` points at an active ally, and runs the `0x0809F850`
post-break-alliance aftermath path for the confirmed `(source, target, 0, 0)`
call shape. That aftermath walks the source force's GBA owned-city chain and
subtracts `floor((60-relation)/5)` from city people loyalty plus
`floor((60-relation)/4)` from city `+0x1F` and non-head-officer loyalty.
`0x0800D130` automatic-alliance now runs its confirmed front gate before scratch
staging: current head-officer city must pass `0x08062344`; if target->current relation
is `<=59` it enters the alliance packet path; otherwise the target summary must
be at least half the current summary and one or two `0x08071468(current->target
relation)` gates must miss before the wrapper delegates to `0x0800CF40`.
`0x0800D130`/`0x0800CF40` then stage the confirmed initial `0x0200EA94` scratch
writes: command marker at `+0x28`, target force at `+0x01`, target head-officer city
from `0x08062344` at `+0x00`. The `0x0800DBC8` candidate-builder record uses
`0x08060A40` and `0x080A821C` to walk the current force owned-city chain, calls
the modeled `0x0801AA80(city, 0x10, 0x12, dst)` surface per city, and records
the halfword candidates staged for `0x020106A8`. That `0x0801AA80` surface
adds the force valid head officer when its valid city matches, scans the city row
through `0x0800A7D0` with selector `0x1030`, selector_arg `0xFF`, and runtime-A
capability bit `0x0001`, then sorts that city row through
`0x0800BE30(list, mode=0x12, flag=0)`. For mode `0x12`,
`0x08008B60` dispatches to `0x08007548`, so the city-row score is runtime-A
capability bit 0. `0x0800DB3C` then runs the confirmed global
`0x0800BE30(list, mode=3, flag=0)` path for this wrapper because
`0x0800DBC8` forwards `r0=3` as the `0x0800DB3C` sort selector and `r3=1` as
the selector limit. Scores come from
`0x08008B60(mode=3) -> 0x08006D3C` effective politics, `0x0800BAD0` sorts
descending, and the buffer is capped with `min(1, count)`. With ROM RNG supplied,
nonempty normal-target auto packets write the chosen `0x0800DB3C` candidate into
`0x0200EA94+0x08`, materialize the `0x0200E890` category/report work area through
the `0x0800FC0C` row helper, then execute the ordinary wrapper path:
`0x080A0C98`, `0x080A140C` when the ROM branch reaches it, `0x0809C488(0)`,
and the relation/alliance tail. With explicit `0x0809CB98` choice results or
scripted selector-runner inputs, special-force targets execute the
`0x0809DCCC(1)` branch and then continue through the same relation/alliance
tail. The wrapper propagates nested `0x0809DCCC` UI pending state: explicit
`0x0809CB98` inputs close only that special-result subpath, while full aggregate
closure also requires explicit shared-core presenter/tail inputs. Packets
without an explicit `rng_obj` use the module ROM RNG path shared by lower
`0x08071500` helpers; special-force targets without explicit special-result
inputs or packets without required nested shared-core UI inputs are reported as
explicit UI/native input pending state, not remaining boundary rows. Their
selector/result negotiation path now has executable `0x080A0C98` result setup for mode
`0/1/2/6/default`: it reads `0x0200EA94+0x01/+0x08/+0x1D`, applies the ROM
relation/politics/random formulas, then runs the `0x08062D18` priority-target
and `0x080615D0` special-force tail. The surface still audits scratch fields,
mode cases, BL targets, the `0x0200EA94` literal, and branch halfwords against
the ROM. `0x080A140C` is executable as the ROM payload selector: it mutates
`0x0200EA94`, uses the `0x081F8528/0x081F8532` candidate tables, preserves the
weighted duplicate entries, runs the `arg1==1` early-write branch, and filters
candidates through executable `0x0809FCF0`. Its internal `0x080A13C4` helper is
executable as the ROM scratch read into `0x080A0F84`. The
`0x0809C488(0)` result check is executable: it reads
`0x0200EA94+0x1D/+0x20/+0x26/+0x28`, `0x0200EA94+0x08`, and `0x0201069C`,
returns only `0`, `5`, or `0xFF`, and has closed precheck dependencies through
`0x080A095C`. `0x0809C860(mode)` is executable as the ordinary-force result-code
generator used by `0x0809CE94`: it reads `0x0201069C/+1` and
`0x0200EA94+0x28`, applies the `0x08062BE8` relation / `0x080CBFB0` quotient /
`0x08071468` opening chance, runs the `0x0809BEE8`/`0x0809BB38`/`0x0809C08C`
precheck chain, preserves the optional `0x0809C770` message path and its
`0x081E1DF4` 8x6 text-id table, and keeps the `0x080A140C(mode+1, 1)` result-2
retry gate in ROM order. Actual optional-message packets clear the selector
pending marker and attach a decoded `0x080B5BAC` text-presenter call plan with
ROM BL targets and literals audited. The shared text-object tile-span helper
`0x080B29A8 -> 0x080B3C2C` is executable with explicit text-object raw state
and `0x0201CE6E`: it writes current/wrap/end tile halfwords at `+0/+2/+4` as
`dest + start*4`, `dest + start*4`, and `dest + end*4 + 1`. Wider presenter
frame/UI side effects remain explicitly native pending. The shared
text-presenter surface now closes
`0x080B510C` as the `0x020220B0 -> 0x080C8CDC` choice-refresh wrapper, executing
the lower presenter when explicit packet raw state and `0x02022640` are
supplied. With explicit BG mode/control, VRAM raw, and the two source-buffer
raw windows, `0x080C8CDC` executes both lower `0x08001528` VRAM-to-source
tilemap transfers and returns the materialized `0x02022648` and `0x02022E48`
source-buffer mirrors. It also closes `0x080B54D8` as the
`u16(0x53 + 15*u32(2-index))` scene-copy selector into
`0x080015B0(arg0, 0x0F)`, with `0x080015B0` decoded as low-u16 staging into
executable `0x08002BAC` descriptor scratch clear; the fixed `0x08004944`
wrapper is also executable as `0x08002BAC(0, 0x80)` for the full 128-record
scratch reset, and `0x0800495C` now executes the surrounding display reset
chain through VRAM/palette fixed-source DMA fills plus
`0x0800474C`/`0x080048CC` display cache clears. It closes display-prep helper
`0x08070A30`: slots `0..3` read through `0x08002234`, set bit `0x0080` when
`mode == 1` or clear that bit otherwise, then write through `0x080021C8`;
slots above `3` return immediately. It closes the shared diplomacy asset
refresh `0x080B5130` control flow: the entry executes `0x08070A30(2, 1)` when
explicit work-slot state is supplied, branches on `mode_u16 == 2`, reads
pointer table `0x08281F98`, computes `unit_count` from the selected
tile/tilemap source span, then calls `0x08002698`, `0x080014C4`, and two
`0x08001368` palette copies.
The default branch uses `0x082B4DBC/0x082BA6FC` with palettes
`0x08281B98/0x08281BD8`; mode 2 uses `0x082BABAC/0x082C04EC` with palettes
`0x08281C98/0x08281CD8`. Both spans produce `unit_count=0x0165`; with explicit
BG, VRAM, and palette raw state, the helper clears its DMA and aggregate asset
refresh pending flags. It also closes the shared
text BG-frame helper `0x080B52C8`: the helper reads the explicit
`0x020220A8 + selector*2` enable table, returns immediately on `0xFFFF`, and
otherwise computes the ROM local halfwords before calling
`0x080013C8(4, 0x340, 0x40, 0x0827EC38)` plus one initial `0x08001630` and a
six-iteration loop with two `0x08001630` materialize calls per iteration.
Presenters `0x080B59DC` and `0x080B5BAC` attach this trace for selector `1`
and `2`; lower DMA materialization closes when explicit tile-source, BG, and
VRAM raw state is supplied. The related profile triplet loader `0x080B521C` is executable with
an explicit halfword list and either game state or explicit `0x080082AC`
profile values: it scans up to three entries until `0xFFFF`, routes each
profile through `0x0806FA08`, then calls `0x080013C8` for tile data and
`0x08001368` for palette data using the ROM formulas `loop_index*30` and
`0x130 + loop_index*16`. `0x0806FA08` now models the `0x0201059A` cache hit/miss
branch and executes `0x0806F9A4` on cache miss. `0x0806F9A4` runs the ROM
`0x0806F8EC` binary search over `0x08219DDC`, reads the face resource pointer
from `0x08280CC8`, and copies `0x3E0` bytes into `0x020101BA` through
`0x08000ECC`; materializing the copied block requires explicit face raw data or
an explicit asset root. The adjacent refresh wrappers are also decoded:
`0x0806CC2C` consumes
explicit signed `0x02010DA6`, looping 17 times through `0x0800117C(delta)` and
`0x08001950(2)` before clearing it; `0x0806B6FC` consumes explicit signed
`0x02010DA4`, chooses tile dest `0` or `0x180`, and calls
`0x080013C8(1, dest, 0x19, 0x0827E5F8)`; `0x080B58B4` runs those two helpers
around `0x080B54D8(0)`, `(1)`, and `(2)` in ROM order. `0x080B5738` is now
decoded as the special-result packet stage: with explicit packet raw,
`0x0200EA94`, and the stack byte read by the ROM, it writes packet `+0/+2/+4/+6`,
materializes the three-entry `0x020220A8` table, executes `0x080B521C`, and
can attach the decoded `0x080B550C(packet)` text-presenter call plan when
explicit presenter helper results are supplied. That plan refreshes diplomacy
assets through `0x080B5130(packet+6)`, reads packet owner forces through
`0x08006F48`, selects ROM text formats from `0x080FCB9C..0x080FCBF4` and
table `0x081F9198`, runs the `0x080B52C8(1/0)` BG-frame helper calls, and
routes the first message through `0x080B3B64` before building the force/actor
text tail through `0x08061CCC`, `0x08009040`, `0x08008034`, and `0x080B3B38`.
`0x08061CCC(force)` is executable as the ROM
chain `force == 0xFF ? 0xFFFF : 0x080609B0(force)`, then
`0x08008034(valid officer)`, using state or explicit valid-word/runtime-A raw
inputs. `0x080AA960(city)` is executable as the ROM city-id range check plus
`0x080A81C0(city)`, returning `0x0821C724 + city*0x20` for ids `0..0x2A` and
`0x081E1B10` otherwise. `0x08009040(officer)` is executable as
`0x08009000(officer) == officer`, returning 1 or 0 when state or an explicit
`0x08009000` result is supplied. The text-object tile-span/config/cursor/clear/flush
subcalls `0x080B29A8`, `0x080B25F0`, `0x080B2568`, `0x080B2A60`, and
`0x080B2AC0` execute inside this presenter when explicit `0x0201CE48`
text-object raw and `0x02022078` transfer-flag inputs are supplied. First-message
`0x080B3B64` cursor setup and argument forwarding also execute with explicit
text-object raw. Force/actor `0x080B3B38` rows record the ROM-proven r1 tail
prefix from the call-site instructions and reject explicit tails that conflict
with it; r2/r3 tail words remain explicit per call-site. The
`0x080B3B38`/`0x080B3B64`/`0x080B3ACC`/`0x080B3AF4` wrappers can enter decoded
`0x080B3578` format-core dispatch when explicit format c-string raw is supplied,
and still accept explicit core results. Callback/render materialization without
writer descriptor/control/text raw, transfer materialization without raw buffers,
lower frame/raw graphics side effects, and helper results not explicitly supplied
remain explicit materialization inputs.
Its small dependencies `0x080A83E4` and `0x08061604` are executable as the city
runtime `+0x0E` getter and force status gate. The shared text-presenter call
plans also materialize their `0x080B29A8` tile-span calls when explicit
`0x0201CE48` text-object raw state and `0x0201CE6E` transfer-dest halfword are
supplied: `0x080B58DC` calls spans `(0x42,0x57)` and `(0x1E,0x41)`,
`0x080B59DC` calls `(0x6C,0x75)` and `(0x42,0x57)`, and `0x080B5BAC` calls
`(0x6C,0x75)`, `(0x42,0x57)`, `(0x6C,0x75)`, and `(0x1E,0x41)`. With the same
explicit text-object raw state, `0x080B59DC` also executes its
`0x080B2A60` clear, `0x080B25F0(7,0,4)` config, `0x080B2568(1,1)` cursor,
`0x080B2AC0` flush, and final `0x080B25F0(7,0,4)` config call plan; `0x080B5BAC`
executes its two clear/cursor/flush blocks. These text-object subcalls are
materialized in ROM `call_sequence` order. The shared presenters also execute
their leading `0x08009000(packet+0)` and `0x08009000(packet+2)` force-valid-word
lookups when explicit presenter packet raw state and either state-backed or
explicit `0x08009000` results are supplied. The same ordered path executes
`0x080B50C4` window setup and `0x080B510C` choice refresh with ROM selector
indices `0/1/2`; when explicit `0x020220B0`, `0x02022640`, and `0x02022648`
packet state is supplied, the window packet/active-word output feeds the later
choice refresh while raw tilemap transfer remains pending until BG/VRAM/source
raw buffers are supplied. `0x080B5BAC` also executes its `0x080B54D8(2)`
scene-copy selector. The shared presenters also materialize their
`0x0807732C(local[0], local+4, local+0x10)` text-render wrapper calls, then
attach the ROM-proven `0x0806F454(0,8,text-render-result)` or
`0x0806F2CC(6,2,text-render-result)` frame-apply call plan. The frame path
executes the full decoded `0x0806F2CC/0x0806F454` BL sequence as side-effect
traces: config-slot read, scene-word read, state save, `0x0806ACEC` status scan,
clear, local frame draw, `0x080C6994` tail config, state/scene/config restore,
message scene prep, flush, and `0x08070F34` post-apply. `0x0806ACEC(out,text)`
is executable from explicit NUL-terminated text raw: it writes the line count and
returns the maximum rendered width, including newline, escape, and double-byte
lead handling. `0x0806F1D4/0x0806F24C -> 0x0806EDD4` draw the ROM frame tiles
into `0x0201D572` when tile-source raw state is supplied. The wrapper's fixed
`0x080771F0(..., 0)` core result remains explicit; the frame-apply helper itself
has no business return value because its epilogue restores the saved return
address into `r0` and branches through it. The same ordered path executes
`0x080B3B64` scene-argpair wrappers for the static `0x080FCC2C` text blocks, and
it can execute the dynamic `0x080B59DC` force-name format pointer and
`0x080B5BAC` officer-name vararg blocks when their explicit format/vararg words
plus either explicit format c-string raw or explicit `0x080B3578` core results
are supplied. It also executes the shared `0x080B3B38` scene-prep wrappers that
use static format `0x080FCBF0` when explicit three-word register tails plus
either format raw or explicit core results are supplied; the tail sources remain
the preceding `0x08008034` officer-name pointer or
`0x08061CCC` force-name pointer calls. Clear/flush wrappers consume explicit
`0x02022078` transfer-active state and still require BG/VRAM/source raw buffers
to close their lower transfer materialization. They attach executable
`0x0807F768 -> 0x0807F6FC` timing traces for their `arg=3` waits when explicit
`0x02013500` scale byte, `0x080010CC` input results or input-cache states, and
`0x08071500(1)` results are supplied. Presenter traces expose separate aggregate
flags for decoded control flow, text-object materialization, and frame side
effects; `native_text_presenter_pending` is computed from those aggregate flags.
With explicit packet, selector BG/VRAM/source raw buffers, render/status text,
tile-source, text-object, scene-word, transfer flag/dest/buffers, text BG/VRAM,
frame scene-core, and timing inputs, `0x080B58DC` closes its control-flow,
text-object materialization, frame-side-effect, and aggregate presenter pending
flags. Missing raw/UI state remains an explicit pending boundary.
The shared officer display-name
pointer helper `0x08008034` is executable: id `0` or `>400` returns
`0x081E1B10`; valid ids call `0x08006728`, which reads runtime-A `+0x12` and
selects static name table `0x082095C0 + id*0x24`, runtime name table
`0x0201597C + id*0x24`, or static table base `0x082095C0` for selector values
above `0x023A`. The startup-area
`0x08000360` VCOUNT helper is also executable as a direct u16 read of
`0x04000006`, and `0x080004AC`/`0x080004C8` now execute the fixed callback-slot
writes of Thumb pointer `0x080001D1` to `0x02000840/0x02000844`; the generic
`0x0800046C`/`0x0800048C` word-store wrappers for the same two slots are also
executable. It also closes
`0x080B5084` as the selector-index window-pair helper, choosing `(0, 9)` for
index `0` and `(6, 3)` otherwise through `0x080D0E68`, and `0x080B50C4` as the
`0x020220B0 -> 0x080C8B64(packet, pair, 0x18, stack 0x06)` window-setup wrapper;
it executes the lower `0x080C8B64` when explicit `0x020220B0`, `0x02022640`,
and `0x02022648` state is supplied, otherwise it keeps that lower call as an
explicit state boundary. The lower `0x080C7850` two-pair packet initializer is executable through
`0x080D0888/0x080D0E68`, and `0x080C8B64` now executes the ROM zero-area,
capacity, packet-write, `0x02022640/0x02022648`, and `0x08001528` tilemap-copy
staging paths when explicit global state is supplied. `0x080C8CA8` is also
executable as the four-u16 extent-packet wrapper over `0x080C8B64`, preserving
the ROM s16 return normalization; raw BG/VRAM transfer
materialization remains bounded by the existing tilemap-copy raw inputs. The `0x080A12B4`
special-force helper control flow is
now audited: it preserves the mode-2 `0x0809FCF0` gate, `0x080B0138` confirm
return, `0x080B00D8` primary prompt, `0x080A128C` prompt wrapper, and
`0x080A02C0` selector-check loop. Its execution result packets clear the
selector-check, UI-state-machine, and native-helper pending markers when the
required explicit native/UI returns or decoded `0x080A02C0` selector-check
inputs are supplied. `0x080A02C0` now executes the
ROM-visible control flow, closed `0x080ABCD4/0x0809FCF0` helpers, and
`0x0200EA94+0x1D/+0x20` scratch writes. Its actual execution packets clear the
choice/value-helper, UI-state-machine, and native-selector-check pending markers
for the supplied native returns; its static surface still keeps the full
value-helper/UI/native boundary pending. Its `0x080A01A0` choice wrapper now
executes the ROM menu setup, gets the final row choice through the decoded
`0x080C6478` selector wrapper, and can run the decoded `0x080C8CDC`
presenter/tilemap-copy wrapper for the selected packet, including materialized
`0x08001528` VRAM-to-source transfers when the raw buffers are supplied; the
selector-check loop still requires explicit native returns for `0x080B00D8`.
`0x0809FE84` now executes its
choice switch, city gold/food reads, the choice-1 `min(food, 0xC350)` selector
cap, direct city-report callbacks for choices 2..7, choice-8 owner/valid-head
reads, and sentinel mapping. Its actual execution packets clear the numeric/item
selector and native value-helper pending markers for supplied lower UI returns.
The numeric selector wrappers
`0x0801AD30`..`0x0801B000` execute their text/presenter setup and
`0x080B1064` numeric-input call surface, and `0x0809FE84`/`0x080A02C0` now
pass decoded numeric-input state through that wrapper instead of requiring only
pre-supplied numeric results; the `0x080B0FDC` accept/cancel loop
inside `0x080B1064` is executable for scripted `0x080010CC` input and the
decoded `0x080B0768` five-byte decimal parser, decoded `0x080B07D4` decimal
digit writer, decoded `0x080B087C`/`0x080B09AC` up/down digit editing, and
decoded `0x080B0EA4` directional key-update branches. `0x080B1ED4` is executable
as the scene-mode source that writes `0x0201CE70` through its ROM jump table and
default clear branch, while `0x080B3BD8` reads that word as the scene gate.
`0x08005234` is executable as the controller sampler that reads `KEYINPUT`
`0x04000130`, writes current input to `0x0200DCE0`, and writes new edges to
`0x0200DCE2`. `0x080051F0` is executable as the DMA0 restore helper used by
`0x080052B8`: it reads source/destination/control words from
`0x0200DCA4/+0x04/+0x08` and writes `0x040000B0/B4/B8` only when the saved
control word has bit 31 set. `0x080049E8` is executable as the display-IO sync
helper used by `0x080052B8`: it writes the cached display fields from
`0x0200DC54..0x0200DCA2`, applies the `0x0200DF28/+2` scroll bias to BG
offset registers, and optionally materializes the writes into explicit
`0x04000000` IO raw bytes. `0x080051C0` and `0x080051D8` are executable as the
fixed display sync call-sequence wrappers used by `0x080052B8`: `0x080051C0`
calls `0x08004EE4` then `0x08005058`, while `0x080051D8` calls `0x08004C04`
then `0x08004D90`. Those four lower display materializers are executable with
explicit raw state: `0x08004C04`/`0x08004D90` service list/transfer DMA rows,
and `0x08004EE4`/`0x08005058` update descriptor scratch and active counters.
The `0x080B1064` packet setup path now executes the decoded
`0x080D1340` packet layout writes and `0x080B0DB0` numeric packet initializer,
including the direct min-return branch when the initial value is not below the
maximum. `0x08001630` BG materialize wrapper is executable down to its
`0x08002E18` core call, and `0x08002E18` now writes the packed
`0x0200D854 + slot * 8` descriptor scratch record. `0x08001758` is executable
as the low-u16 wrapper over `0x0800339C`, which reads the same descriptor record
and writes x low 9 bits plus y low 8 bits to the supplied destination pointers.
`0x08001780` is executable as the low-u16/s16 wrapper over `0x080033EC`, which
translates consecutive descriptor records by signed x/y deltas until the count
is exhausted or the ROM sentinel `(x=0x180, y=0xD8)` is reached.
The adjacent local helpers are also executable: `0x080017C8` returns zero,
`0x080017DC`/`0x08001844` stage local packet fields and return zero, and
`0x08001814`/`0x0800182C` stage the low halfword of `r0` while returning `r0`
unchanged; all five have no global writes.
`0x0800187C`/`0x08003658` and `0x080018D0`/`0x08003734` execute the work-slot0
bit clears for masks `0xDFFF` and `0xBFFF`; `0x08001970`/`0x08003880` and
`0x08001998`/`0x080038B8` execute the two `0x0200DCD4` timer-word accessors with
explicit raw memory. `0x08001950`/`0x0800383C` is closed as the wait-loop wrapper
over `0x08004734`, and `0x08004734` executes the fixed
`0x080CAF18(1, 1)` helper, which is decoded as `mov r2,#0; swi #4; bx lr`.
`0x080018EC`, `0x0800190C`, `0x0800192C`, `0x080019C0`, `0x080019EC`,
`0x08001A10`, and `0x08001A30` are executable as no-global-write local
staging helpers, covering two-, three-, mixed word/halfword-, and six-halfword
packet shapes with ROM-preserved return registers.
`0x08001A6C` executes the startup callback-slot0 branch wrapper: mode `1`
calls `0x0800046C(value)`, while other modes call the fixed `0x080004AC`
setter. `0x08001A9C`, `0x08001ACC`, `0x08001AF0`, and `0x08001B20` are also
closed as no-global-write local staging helpers.
`0x08001B44`/`0x08003944` execute the `0x0200DD6C + index * 0x10` display
record writer with explicit raw materialization, and `0x08001BA4`/`0x08003A54`
execute the `0x0200DF1E` flag bitfield update for set, clear, and no-write
mode branches.
`0x08001BD8`/`0x08003ADC` execute the `0x0200DDEC` primary display-packet
writer and `0x0200DF20` active flag, `0x08001C24`/`0x08003B90` execute the
`0x0200DCEC + index * 0x10` list-record writer, and
`0x08001C74`/`0x08003C84` execute the `0x0200DF1C` flag set/clear branches
plus the mode `3` `0x0200DCEC + index * 0x10 + 0x0C` read when explicit raw
memory is supplied.
`0x08001CA8`/`0x08003D28` execute the `0x0200DE7C + index * 0x14`
transfer-record writer, including the `0x08003FD8` BG tile-address path when
`bgcnt_0200dc58` is supplied and the `0x06010000 + (tile << 5)` selector path.
`0x08001D10`/`0x08003EB4` execute the `0x0200DF24` flag set/clear branches
plus the mode `3` `0x0200DE7C + index * 0x14 + 0x0E` read when explicit raw
memory is supplied.
`0x08004944` executes the matching full-table descriptor scratch reset through
`0x08002BAC(0, 0x80)`.
The enclosing `0x0800495C` display-memory reset is executable for its DMA3
register writes, full VRAM zero fill, palette zero fill plus palette[0]
`0x7FFF`, and its calls to `0x0800474C`, `0x080048CC`, and `0x08004944`.
`0x08000360` is executable as the startup-area VCOUNT getter over hardware
register `0x04000006`; `0x08000380` is executable as the startup mode switch
that writes `0x0200084C` while preserving its fixed lower-call plan. `0x080004AC`
and `0x080004C8` are executable as the
startup callback-slot setters for `0x02000840` and `0x02000844`, while
`0x0800046C` and `0x0800048C` execute the generic r0 word stores to those slots.
`0x080004E4` and `0x08000564` are executable as startup work-pointer helpers using
`base + (u16(index) << 12) + u16(offset)` for bases `0x02000850` and `0x0200B850`;
their fixed wrappers `0x0800051C`/`0x08000540` and `0x0800059C`/`0x080005C0`
are closed. Startup signature/checksum wrappers are also decoded:
`0x080005E4` stages the lower `0x080CB280` block-read call, `0x08000660` and
`0x080006D8` compare the first seven bytes of the `0x081E1718` `SAN_AGB`
signature, `0x08000750` and `0x080007C8` sum the A/B byte ranges, and
`0x08000794`/`0x0800080C` store the checksum plus copy the eight signature bytes
through the decoded `0x08000ECC` byte/DMA3 copy helper when explicit raw target
memory is supplied; the write traces now include the actual `signature_copy_trace`.
`0x08000ECC` runs a byte loop when count/source/dest is odd, otherwise stages
`0x08001FA0`, which writes DMA3 source/dest/control registers with halfword
count `(count >> 1) & 0xffff`. `0x08000610`
is decoded as the two-call storage-status wrapper over `0x080CBB3C` and
`0x080CB32C` with explicit lower returns. `0x080CBB3C` is modeled as the
ROM-wide `BX r3` indirect-call thunk, not a storage-only helper: it has entry
halfword `0x4718`, NOP `0x46C0`, no lower BL calls, and 22 direct BL callers.
`0x08000840` stages the fixed
`0x080005E4(0, 0, dest, 0x10)` header read. `0x0800085C` and `0x08000904`
execute the A/B startup block verification wrappers over explicit signature
bytes, checksum-region raw bytes, and stored checksum words; their return codes
are `1` for signature failure, `2` for checksum mismatch, and `0` for success.
`0x080009B4` and `0x08000A68` execute the A/B startup block writeback wrappers:
they run checksum/signature writeback first, then call `0x08000610` for each
page with a five-attempt retry budget; all pages written returns `1`, and retry
exhaustion returns `0`. The startup state byte helpers are decoded as well:
`0x08000B38` initializes `0x0200D850/D851/D852`, `0x08000CB8` returns
`0x0200D851`, `0x08000CD4` returns fixed `1`, and `0x08000B20` is the low-u16
argument staging helper. The adjacent transition helpers are closed:
`0x08000DB0` flushes an in-range pending `0x0200D852` byte through
`0x080C9B70(index)` and writes `0xFF`, `0x08000DDC` directly stages
`0x080C9B70(index)`, and `0x08000DFC` activates an in-range index through
`0x080C9AA4(index)` before storing it to `0x0200D852`; those paths record the
same executable handler-table wrapper details. The prepare apply helper
`0x080C9A00` executes when explicit handler raw is supplied; the reset apply
helper `0x080CA2BC` executes through `0x080C9678` reset-item no-callback paths;
the activate apply helper `0x080CA1D8` executes through those same reset-item
no-callback paths, and `0x080C9FBC` executes its work/IO flag writes. Its
nested `0x080CA0A8` helper executes the signature-window gate, work word/DMA
control setup, then executes BIOS `CpuSet` wrapper `0x080CAF14` from the
stack-zero source into the `work+0x350` range using control word `0x05000318`
when explicit destination raw is supplied. `0x080C9F18` executes the ROM
halfword table at `0x081076EC`, four `0x080CBB6C` signed-quotient calls, timer
register writes, `0x080CA124`, and the two VCOUNT wait loops when an explicit
VCOUNT sequence is supplied. The dynamic callback trampoline is executable
through `0x080C9668`; dynamic callback target bodies remain explicit
boundaries.
`0x080B3D18` and
`0x080B3D2C` are executable for the `0x0201CE48+0x0C/+0x10` state
pointer/restore pair. `0x080B2568` is executable for cursor writes to
`text_object+0x08/+0x0A`, and `0x080B25F0` is executable for the
`0x081F9172[arg1 & 7]` config write to `text_object+0x16`. `0x080B3E4C`
is executable as the signed config-slot halfword getter at
`text_object+0x16+(s16(index)*2)`, with its six direct ROM BL callers audited.
`0x080B2648` is executable for the `0x0201DD72` text-object char-write control gate in
modes 1 and 2: mode 1 toggles the control word for `0x42..0x43`, and mode 2
parses digit/upper-hex config selectors through `0x080B25F0` before clearing
the control word. The mode-0 entry now executes `0x080B2084` cursor wrapping:
signed `cursor_x > text_object+0x10` resets x to `+0x0C` and advances y by
`+0x14`; signed `cursor_y > text_object+0x12` resets y to `+0x0E` and returns
1. Mode-0 control-code dispatch is executable for backspace `0x08`, tab
`0x09`, newline `0x0A`, carriage return `0x0D`, and escape/control introducer
`0x1B`. `0x080B2504` is executable for the half-width glyph-id writer itself,
mapping `0xA5..0xDF` to `0x80..0xBA` and writing zero otherwise. `0x080B2440`
is executable for the ASCII glyph-pair writer: `0x0806C07C` scans the 20-byte
`0x081F71E0` table (`0-9`, `-/:()^_[]`, `0x5C`), uses `floor(config / 3)`, returns
zero for space or a table miss, then `0x080B2440` writes `(base, base + 1)`
with `+0x1000` applied to `base` when `s16(text_object+0x16) > 2`; range
misses write `(0, 0)`. `0x080D0E68` pair-store calls now carry executable
traces for double-byte `(2,2)`, half-width `(1,1)`, and ASCII `(1,2)` extents.
`0x080B4654` is executable as the render-update wrapper: it reads cursor/extent
pairs, calls `0x080D1460` to build the `(x,y,width,height)` rect, then
`0x080B1F7C` either copies output halfwords into the `0x0201D572` shadow
tile-source with a 32-halfword row pitch when `0x02022078 != 0`, or plans the
direct `0x080014C4` tilemap-copy call when the flag is zero; with explicit
output, BG cache, and VRAM raw buffers, that direct path executes through
`0x08002978` and `0x0800437C` and writes the copied halfwords into the supplied
VRAM buffer. The post-render cursor advance is also executable: the double-byte
path at `0x080B2786` adds 2 to `text_object+0x08`, while the half-width/ASCII
path at `0x080B2986` adds 1. The double-byte writer handoff now executes to
`0x080B219C` -> render -> post-cursor when explicit glyph/code/scene/transfer
raw state is supplied, and the ASCII/half-width handoff executes to
`0x080B2440`/`0x080B2504` -> render -> post-cursor when explicit transfer raw
state is supplied. Missing raw state and full native frame integration remain
explicit boundaries.
`0x080B3B38` is executable as the global text-object formatter wrapper:
original `r0` is the format pointer, and original `r1/r2/r3...` are the
varargs forwarded to `0x080B3578`. The related wrappers
`0x080B3ACC`, `0x080B3AF4`, and `0x080B3B64` expose the same core-call
forwarding, with the cursor-setting wrappers executing `0x080B2568` before
the core call. `0x080B3BAC` clears `0x0201CE68`, `0x080B3BF4/0x080B3C10`
read/write `0x0201CE6C`, and `0x080B3C5C` writes `0x0201CE6E`. The
`0x080B1C80` origin-clear tail is executable for its packed literal write,
pair-zeroing through `0x080D0B8C`, config call, and `0x0201CE6C/0x0201CE6E`
global updates; `0x080D0888` and `0x080D0E48` are closed as pointer-forwarding
helpers. `0x080B20EC` is executable as the main text glyph code-table binary
search over `0x081F584C`, including the `0xFFFF` sentinel entry after the
`0x07CD` real glyph codes. `0x080B219C` now executes its main glyph writer
core: it calls the decoded lookup, resolves `glyph_id * 0x20 + 0x081E5EAC`,
expands the 32 glyph bytes into the `0x02021E78` scratch words, and executes
the `0x02022078` transfer branches when explicit raw state is supplied. The
zero-flag branch runs the decoded `0x080013C8 -> 0x08002698` tile-load path and
materializes the expanded glyph raw into VRAM; the nonzero branch materializes
the decoded `0x08000ECC -> 0x08001FA0` byte/DMA3 copy path into
`0x0201DD74 + ((tile - dest) << 1)` and carries the nested `direct_copy_trace`.
Missing transfer raw state remains an explicit boundary. Its final writer tail
is also executable: config values above 2 add `0x1000` to the base tile
attribute, the callback writes four consecutive halfwords to the output pointer,
and `0x080B2A14(text_object, 4)` advances `text_object+0` with the ROM wrap
check against `text_object+4`. `0x080B2B84` is executable for
its SJIS-aware capped chunk parser: ASCII, half-width bytes, double-byte lead
ranges `0x80..0x9F` and `0xE0..0xFC`, tab count adjustment, cap-blocked
double-byte exit, invalid `0xFD..0xFF` lead exit, and the `0x080CBB38`
`bx r2` writer-callback call plan are audited. `0x080CBB38` itself is an
executable no-lower-BL indirect-call thunk with 28 audited direct callers:
the thunk records `BX r2`, clears native-thunk pending, and leaves callback
execution pending unless an explicit callback trace is supplied. When the writer
descriptor callback is `0x080B2648` and explicit text-object plus `0x0201DD72`
raw state is supplied, the callback trace is executed through the thunk and
writes back text-object/control side effects. If the caller also supplies the
glyph/code/scene/transfer/BG/VRAM raw state needed by mode0, the callback
continues through the outer `0x080B2648` gate into the decoded writer/render
path; unsupported callback targets and full native frame/UI integration remain
explicit. The `0x080B3578` format-loop parser helpers are executable for the
decoded control flow: `0x080B2DC4` consumes `-`, `+`, `0`, space, and `#`
flags; `0x080B2F24` parses width digits or `*` as `-1`; `0x080B2FA8`
handles optional `.precision` through the width parser; and `0x080B2FF0`
consumes one `h` or `l` length modifier. The `0x080B3578` core format loop now
also has an executable dispatch plan for literal chunk buffering through
`0x02021D78`, pre-percent and final `0x080B2B84` flushes, `%%` literal
handling, parser-helper call order, vararg consumption for `*` width /
precision, and conversion dispatch for `%X/%c/%d/%i/%o/%s/%u/%x`. With
explicit text-object/writer-descriptor/control raw state, literal flushes
materialize through `0x080B2B84`; `%c` materializes through `0x080CBB38 ->
0x080B2648`; integer `%X/%d/%i/%o/%u/%x` materializes through `0x080B3220`.
`%s` materializes through `0x080B3498` when the caller also supplies the raw
string bytes for the vararg address. Missing `%s` string raw, unsupported
callback targets, and unsupported conversions remain explicit boundaries.
`0x080B4FEC` is
executable as the format-to-buffer wrapper over `0x080B3578`: it writes the
output buffer pointer to `text_object+0x20`, clears `outbuf[0]` when the buffer
is nonzero, calls `0x080B3578` with the saved original `r2` format pointer and
`r7+0x18` vararg pointer to the saved original `r3`, then clears
`text_object+0x20`. When explicit text-object/writer-descriptor/control raw
state is supplied, the staged text object is forwarded into `0x080B3578` and the
wrapper clears `text_object+0x20` from the core-returned raw state. The wrapper
only materializes the ROM-visible `outbuf[0]` clear; full output-buffer content
writer behavior remains part of wider text-object/frame integration. The
whole-ROM direct BL caller set is audited at 21 sites.
`0x080B303C` is
executable as the recursive radix digit builder over signed `0x080CBB6C` quotient and
`0x080CBEE0` remainder calls, including
uppercase/lowercase hex adjustment via the stack-provided offset, pointer
return semantics, terminator write, and optional explicit output-buffer
materialization. `0x080B3220` is executable as the shared integer formatter:
it applies ROM sign/prefix flags, calls the decoded radix builder, uses the
ROM strlen helper, computes precision zeroes and width padding, and emits the
same phase order through decoded `0x080B315C`, `0x080B3104`, and `0x080B31D4`
helpers. Those helpers now expose the ROM callback-loop plans: sign/hex-prefix
direct callback calls, zero-repeat raw handoff into `0x080B2B84(context, chunk,
0x7FFF)`, and repeated pad-character callback calls. When their writer
descriptor callback is `0x080B2648` and explicit text-object plus `0x0201DD72`
raw state is supplied, these helpers execute the callback trace and write back
text-object/control side effects; in `0x080B3104`, the zero-repeat writeback is
the explicit raw input for the following `0x080B2B84` chunk emit. With the same optional
glyph/code/scene/transfer/BG/VRAM raw state, their direct callback loops can
also continue through the outer `0x080B2648` mode0 writer/render path;
unsupported callback targets remain explicit. `0x080B3498` is executable as
the shared string formatter: it mirrors the ROM `strlen`/precision branch,
visible-length cap, left/right alignment, zero/space padding, and the
`0x080B2B84` chunk plus decoded `0x080B31D4` padding helper phase order;
writer-callback side effects remain explicit except for the same raw-state
`0x080B2648` callback surfaces in the lower helpers. `0x080B2A60`
and `0x080B2AC0` are executable as wrappers over the `0x02022078` transfer
flag: clear skips when the flag is set, otherwise calls
`0x08001528`/`0x08001404` and writes flag `1`; flush skips when the flag is
clear, otherwise calls `0x080013C8`/`0x080014C4` and writes flag `0`, using
`0x0201CE6E`, `0x0201DD74`, `0x0201D572`, and size `0x400`. With explicit
scratch and VRAM raw buffers, clear materializes the ROM reads from VRAM into
`0x0201D572` and `0x0201DD74`; flush materializes the sequential writes from
`0x0201DD74` and then `0x0201D572` back into the supplied VRAM buffer. The lower
`0x080013C8`, `0x08001404`, `0x080014C4`, and `0x08001528` wrappers are
executable for their ROM halfword staging and core call/stack argument
forwarding to `0x08002698`, `0x0800275C`, `0x08002978`, and `0x08002A80`.
`0x08003FAC` and `0x08003FD8` are executable for the BG-control cache read and
tile VRAM address formula, and `0x08002698`/`0x0800275C` are executable through
their `0x040000D4/D8/DC` DMA3 register writes plus explicit-raw DMA halfword
copy materialization. `0x08003F5C` is executable for the BG screen-layout gate,
`0x08004058` is executable for nonregular BG row stride selection, and
`0x080040B8` is executable for the packed descriptor dimension-pair lookup
through the ROM tables at `0x081E1720` and `0x081E1728`.
`0x080041C0` is executable as the tilemap rectangle-fill helper: regular
layouts write `fill_value` at `screen_base + start_x * 2 + y * 0x40`, while
nonregular layouts call `0x08004058(layout_mode)`, write
`fill_value | ((fill_value << 8) & 0xffff)`, and use
`screen_base + ((start_x >> 1) * 2) + y * stride` with one halfword per two
tiles. With explicit VRAM raw input, the helper materializes the writes back
into the supplied buffer.
`0x08002978`/`0x08002A80` are executable through screen-base calculation
and dispatch to `0x0800437C`/`0x08004558`. The
`0x0800437C`/`0x08004558` tilemap-copy loops are executable as row/entry
halfword-copy plans for regular and nonregular BG layouts, with optional raw
value materialization and raw destination-buffer writeback for both
source-to-VRAM and VRAM-to-source directions. Wider `0x0201CE48` text-object
effects and native frame/UI memory integration remain pending;
`0x080B0BC4` itself is executable as the wrapper that
selects display digits and dispatches the draw/config/flush calls, and
`0x080B0AA4` is executable as the per-digit wrapper when the `0x080B3BD8`
scene-active result, its `0x0201CE70` source word, or the `0x080B1ED4` scene mode is supplied. The choice-8 selector wrapper `0x0801C5A4` now builds
the item-slot candidate list through `0x0805FBB8`, maps display pointers through
`0x0805F87C`, and delegates final row choice through the executable
`0x0801C518` UI wrapper. The lower `0x0801C450` row-choice wrapper now executes
the ROM call order and return formula: `0x080C6478` cancel returns `0xFFFF`,
otherwise the row is `selector_result + 6 * 0x080D07F4(work)`;
`0x080D07D0/0x080D07F4/0x080D0808` are decoded and audited as the item-selector
work page setter, page getter, and total-count getter, and `0x080D0830` is
decoded and audited as the item-selector work `+0x0C/+0x10` word writer;
`0x080D081C` is decoded and audited as the shared list setup/redraw extent copy
from work `+0x0C/+0x10` into the local packet. The shared
`0x080C609C` scripted-input runner can now dispatch the decoded `0x0801BED9`
selector callback directly; that callback executes the ROM work-count/page
reads, page writes, row clamp/wrap mutations, and redraw call trace over the
`0x080C609C` local-state packet, and `0x0801C450` can read the resulting page
offset from the callback-mutated work bytes. The same runner can dispatch the
decoded special-choice callback `0x0809CA04` / pointer `0x0809CA05`: it stages
the local `0x0146` marker, runs `0x080D0850(local+0x24)`, returns immediately
for A, and otherwise executes `0x0806C86C` from selector-state coordinates down
to the decoded `0x08001630 -> 0x08002E18` BG descriptor materialize path using
ROM tile attr `0x081F7230 = 0x25D0` and flags `0x80004000`. The generic
selector redraw callback `0x0806C8B8` / pointer `0x0806C8B9` is decoded for the
same runner; it is callback-pointer-only in the ROM and executes the same
`0x0806C86C` redraw path for non-A events. When a
`0x0801C450` runner trace is
supplied or executed, `0x0801C5A4` now propagates that state and does not mark
the item UI runner as pending. Actual `0x080C609C` packets built from explicit
`0x080010CC` input results or input-cache states now clear
`native_input_state_pending`; the static UI surfaces still mark native input
pending until those explicit inputs are supplied.
The `0x080C609C` setup dependency `0x080C5FD0` is executable as the ROM
six-halfword selector callback-packet initializer; its only direct BL caller is
`0x080C6110`, and it has no lower BL calls.
The table entry `0x080CBB30` is modeled as the ROM-wide `BX r0`
indirect-call thunk with entry halfword `0x4700`, NOP `0x46C0`, no lower BL
calls, and 16 direct BL callers. The callback dispatch target `0x080CBB34` is modeled as the ROM-wide `BX r1`
indirect-call thunk, not a selector-only helper: it has entry halfword `0x4708`,
NOP `0x46C0`, no lower BL calls, and 29 direct BL callers. The selector runner
uses three of those callers (`0x080C611A`, `0x080C62C6`, `0x080C6426`), and its
trace now records a `thunk_trace_080cbb34` for decoded callbacks and for
explicit callback-result paths whose callback bodies remain pending.
The adjacent `0x080CBB40` helper is modeled as the ROM-wide `BX r4`
indirect-call thunk with entry halfword `0x4720`, NOP `0x46C0`, no lower BL
calls, and 20 direct BL callers. Its callback target remains explicit per call
site.
The next adjacent thunks are modeled the same way: `0x080CBB44` is `BX r5`
with six direct callers, `0x080CBB48` is `BX r6` with one direct caller, and
`0x080CBB4C` is `BX r7` with one direct caller. All three have NOP `0x46C0`,
no lower BL calls, and explicit callback-target boundaries.
The table tail `0x080CBB50..0x080CBB68` is also surfaced as the ROM `BX r8`
through `BX r14` thunks. These entries have no direct BL callers in this ROM,
but their halfwords and no-lower-BL shape are audited so the whole thunk table
is represented.
The `0x0809CE94` result-code dispatcher is executable for the ordinary branch
and can route the special-force branch through the decoded `0x0809CB98`
control-flow helper. `0x0809CB98` now calls the decoded `0x0809CA70` menu
wrapper, which prepares the ROM menu surface through executable `0x080C5E80`
packet setup when explicit packet raw is supplied, decoded `0x080D078C` and
`0x080D0F4C` low-u16 stores to packet `+0x08/+0x12`, enters the decoded
`0x080C6478` selector wrapper, and can either consume an explicit `0x080C609C`
runner return or execute the decoded `0x080C609C` scripted-input runner with
decoded `0x0809CA05` callback dispatch. `0x080CFD14` is executable as the ROM
local byte-copy helper: when explicit local stack raw is supplied,
`0x080C6478` materializes its `r7+0x24 -> r7+0x04` 0x14-byte packet copy while
preserving the ROM 16-byte, 4-byte, then byte-tail copy order. The executed
scripted-runner path propagates closed input state through `0x080C6478`,
`0x080C3834`, and `0x0809CA70`; only unsupplied native frame/input, menu packet
raw, or local raw surfaces remain pending. The fixed scene-copy wrapper
`0x0806C8A4` is decoded as
`0x080015B0(0x0F, 0x01)` and attached to both `0x0809CA70` and `0x080A01A0`
menu setup traces; `0x080015B0` itself is decoded as low-u16 argument staging
into executable `0x08002BAC` descriptor scratch clear, and `0x08004944` is
decoded as the fixed `0x08002BAC(0, 0x80)` full scratch reset. The lower
`0x0806B1E0` halfword sequence helper is executable as the ROM
decrement-before-write loop and audits its ten direct callers; the lower
`0x0806B244` halfword rectangle stream-copy helper is also executable with no
lower BL calls and four audited direct callers. The fixed tile-source rectangle
stream-copy helper `0x0806B320` is executable as the no-BL copy into
`0x0201D572 + y * 0x40 + x * 2` and audits its two direct callers. These are
closed UI/tilemap dependencies. The reverse byte-copy helper `0x08000F6C` and
the memmove wrapper `0x0806AF2C` are executable as the ROM branch pair:
`0x08000F6C` uses the reverse byte loop for odd/alignment cases and delegates
aligned copies through `0x08001FFC`, while `0x0806AF2C` selects `0x08000ECC`
for `source > dest` and `0x08000F6C` otherwise. These close a lower copy
dependency used by `0x0806B3FC`. The tile/font transfer entry `0x0806B3FC`
is executable when explicit raw state is supplied: it decodes the
`0x0806B3FC..0x0806B6FC` triplet loop, reads `0x08246C98` and `0x02011120`,
executes the `0x08000ECC -> 0x0806B1E0 -> 0x0806B320` loop body, and covers the
low tile-load, `0x0100..0x02FF` transfer-buffer copy, and remaining tile-load
tail branches. The static surface still marks raw data-table materialization
pending when those explicit buffers are not supplied. Upper menu/tilemap setup
entry `0x0806C908` has a ROM boundary surface for `0x0806C908..0x0806CB34`,
including the six lower BL targets, the `0x02010DA8`/`0x02010DA4`/
`0x081F7234`/`0x08246C08`/`0x0201CE72` literals, and the direct caller set;
with explicit tile-attr table, pointer table, tile asset bytes, `0x0201CE72`
shadow buffer, BG control/mode, and VRAM raw state, it executes the sentinel
branch, tile load, initial VRAM-to-source tilemap copy, `floor(entry[4]/3)`
3x2 patch loop, and final source-to-VRAM tilemap copy. The static surface
still marks raw VRAM/menu-state pending when those raw buffers are not supplied.
The surrounding
`0x0800495C` display reset chain is also executable through
`0x0800474C`/`0x080048CC` cache clears and fixed-source DMA3 VRAM/palette
fills. `0x08000ECC` and `0x08001FA0` are closed as the direct byte-copy helper
and its aligned DMA3 halfword-copy lower helper; `0x08001FFC` is closed as the
low-u16 wrapper over `0x08001FA0`, and `0x08005A20` is closed as the fixed
0x4000-byte `dest, source` copy wrapper. `0x08001024` is closed as the
direct byte-fill helper that byte-loops until count/dest alignment permits
`0x08002028`, and `0x08002028` is closed as the DMA3 halfword-fill setup helper.
`0x080010A0` is closed as the low-u16 wrapper over `0x080020A8`, which performs
DMA3 fixed-source halfword-pattern fill with count measured in halfwords.
The palette-specialized DMA helpers are also closed: `0x08001334` is the
low-u16 wrapper over `0x08002570(index, count, value)` for fixed-source palette
halfword fill, and `0x08001368` is the low-u16 wrapper over
`0x080025D8(index, count, source)` for palette halfword copy with a full
32-bit source address. `0x08001398` is the alternate low-u16 wrapper over
`0x08002638(index, count, source)`, whose DMA register write order matches the
ROM alternate copy core. Profile palette helpers `0x0806B198` and
`0x0806B1C4` execute those palette copies when explicit work/source/palette raw
buffers are supplied. The fixed profile palette batch `0x0806E1C0` executes
five `0x08001368` copies from `0x081F78D0`, `0x082723D4`, `0x082723F4`,
`0x082723B4`, and `0x0827DCE8` into palette indices `0x0000`, `0x0020`,
`0x0080`, `0x0100`, and `0x0110` when explicit source and palette raw buffers
are supplied. Profile view setup `0x0806D2A0` sets scene mode `3`, reads
tilemap/tile source pointers `0x08272434` and `0x08276434` from table
`0x0827A034`, then executes `0x08002698` and `0x080014C4` when explicit BG
cache, source raw, and VRAM raw buffers are supplied. The fixed tile-load
helper `0x0806B838` reads pointer slot `0x08246C08` to `0x0823F348`, then calls
`0x080013C8(4, 0x01D0, 0x10, 0x0823F348)` when explicit tile-source raw bytes
and VRAM raw state are supplied. Menu tilemap refresh
`0x0806CC84` reads explicit `0x02010DA6` and `0x02010DA4`, applies the work
delta wrapper when required, fills the ROM-selected BG tilemap strips through
`0x08001440`, runs `0x080015B0(0, 0x80)` on the zero-control branch, and writes
the display IO cache flag through `0x08000EAC -> 0x08001F74`.
`0x08001758` is closed as the low-u16 wrapper over `0x0800339C`, which reads
`0x0200D854 + slot * 8` descriptor scratch and writes x low 9 bits plus y low
8 bits to caller-supplied destination pointers.
`0x08001780` is closed as the low-u16/s16 wrapper over `0x080033EC`, which
translates consecutive descriptor records by signed x/y deltas and stops on
the `(x=0x180, y=0xD8)` sentinel.
`0x080017C8`, `0x080017DC`, `0x08001814`, `0x0800182C`, and `0x08001844`
are closed as local return/staging helpers with fixed ROM halfword sequences
and no global writes.
`0x0800187C`/`0x08003658`, `0x080018D0`/`0x08003734`, `0x08001950`/`0x0800383C`,
`0x08001970`/`0x08003880`, `0x08001998`/`0x080038B8`, and `0x08004734` are closed
for slot0 bit-clears, display wait-loop execution down to the `0x080CAF18`
BIOS `swi #4` trace, and `0x0200DCD4` timer-word access with explicit raw state.
`0x080018EC`, `0x0800190C`, `0x0800192C`, `0x080019C0`, `0x080019EC`,
`0x08001A10`, and `0x08001A30` are closed as local staging helpers with fixed
ROM halfword sequences and direct caller sets.
`0x08001A6C`, `0x08001A9C`, `0x08001ACC`, `0x08001AF0`, and `0x08001B20`
are closed for startup callback-slot0 branching and local staging.
`0x08001B44`/`0x08003944` and `0x08001BA4`/`0x08003A54` are closed for display
record writes and `0x0200DF1E` flag updates.
`0x08001BD8`/`0x08003ADC`, `0x08001C24`/`0x08003B90`, and
`0x08001C74`/`0x08003C84` are closed for primary display-packet writes,
`0x0200DCEC` list-record writes, and `0x0200DF1C` flag/query behavior with
mode `3` raw-backed record reads.
`0x08001CA8`/`0x08003D28` and `0x08001D10`/`0x08003EB4` are closed for
`0x0200DE7C` transfer-record writes and `0x0200DF24` flag/query behavior with
mode `3` raw-backed record reads.
`0x080040B8` is closed as the ROM-table packed descriptor dimension-pair
helper over `0x081E1720` and `0x081E1728`.
`0x080041C0` is closed as the regular/nonregular tilemap rectangle-fill helper
with explicit raw VRAM write materialization.
`0x08000360` is closed as the VCOUNT u16 getter, and
`0x08000380` is closed as the `0x0200084C` startup mode switch.
`0x0800046C`/`0x0800048C` plus `0x080004AC`/`0x080004C8` are closed as the
generic and fixed startup callback-slot setters. `0x080004E4`/`0x08000564` are
closed as startup work-pointer helpers using `base + (u16(index) << 12) +
u16(offset)`, with fixed wrappers `0x0800051C`/`0x08000540` and
`0x0800059C`/`0x080005C0`. `0x080005E4` is closed as the lower block-read
staging wrapper, `0x08000660`/`0x080006D8` are closed as signature checks over
the `0x081E1718` `SAN_AGB` table, and `0x08000750`/`0x080007C8` plus
`0x08000794`/`0x0800080C` execute the checksum/signature write surfaces with
explicit raw memory. `0x08000610` is closed as the storage-status wrapper when
explicit lower returns are supplied, and `0x08000840` is closed as the fixed
16-byte startup header read wrapper. `0x0800085C`/`0x08000904` are closed as
the A/B block verification wrappers with explicit raw checksum inputs, and
`0x080009B4`/`0x08000A68` are closed as the A/B block writeback wrappers with
explicit storage-status returns. `0x08000B20`/`0x08000B38`/`0x08000CB8`/
`0x08000CD4` are closed as small startup state helpers around
`0x0200D850/D851/D852`, and `0x08000DB0`/`0x08000DDC`/`0x08000DFC` are closed
as the next-state flush/reset/set transition helpers around `0x0200D852`. The
selector-packet writer/accessor surface now includes `0x080D0850/0x080D0868`
for packet/pair pointer touches through `0x080D0888`, `0x080D17C8` for the
`+0x0C/+0x10` word writes used by `0x080C4C14`, and
`0x080D17F0/0x080D1804/0x080D1818/0x080D182C/0x080D1840` read the ROM
halfword/copy fields directly. `0x080010CC -> 0x08002104` now executes
the input-cache repeat gate over `0x0200DCE0/DCE4/DCE8/DCDC`, and `0x08005234`
populates the `0x0200DCE0/DCE2` current/new-edge input cache from `KEYINPUT`.
`0x080051F0` is closed as the explicit-shadow DMA0 restore helper over
`0x0200DCA4/+0x04/+0x08` and `0x040000B0/B4/B8`. `0x080049E8` is closed as
the display-IO register sync helper over `0x0200DC54..0x0200DCA2`,
`0x0200DF28/+2`, and `0x04000000..0x04000054`. `0x080051C0` and
`0x080051D8` are closed as fixed `0x080052B8` display sync wrappers over the
executable lower calls `0x08004EE4`/`0x08005058` and
`0x08004C04`/`0x08004D90`; the lower calls materialize descriptor-scratch
XOR updates, active counter/bit updates, and DMA0/DMA3 register writes when
the required raw state is supplied.
The adjacent work halfword slot accessors are also closed: `0x08001128` stages
low-u16 slot/value into `0x080021C8`, and `0x08001154` stages low-u16 slot into
`0x08002234`; slot 0 maps to `0x0200DC56`, while slots 1..4 map to
`0x0200DC58 + 2 * (slot - 1)`. `0x0800117C` is closed as the fixed-base
`0x08002288(0x3F, delta)` wrapper; `0x08002288` writes `0x0200DC9E` and
`0x0200DCA2` as zero, positive, or negative signed-delta work fields. `0x080011EC`
stages low-u16 value and an ignored second argument before calling `0x08002344`;
`0x08002344` updates slot 0 as `(slot0 & 0xE0FF) | ((value << 8) & 0xFFFF)`.
`0x08001214` stages index plus two signed halfwords into `0x08002388`, and
`0x08002388` writes a pair at `0x0200DC60 + index * 4`. `0x0800124C` stages
index plus two destination pointers into `0x080023F4`, which reads that pair
table entry and writes the two halfwords to the destination pointers. `0x08001274`
stages five low-u16 arguments into a local stack packet and has no global writes.
`0x080012A4` stages four low-u16 values plus an ignored fifth argument before
calling `0x08002484(2, ...)`; `0x08002484` packs two 32-bit words and writes them
at `0x0200DC70 + (index - 2) * 0x10`. `0x080012EC` is the fixed-index wrapper
over `0x080024F8(2, a, b)`, and `0x080024F8` writes signed halfwords shifted
left by 8 to the same record at offsets `+8` and `+12`.
It executes the command-7 gold/food check, result-2 `0x080A02C0`
selector-check, result-3 `0x0809C770` message path, and result-4 report loop.
The command-7 result-4 loop attaches the decoded `0x080B5D5C` text-setup
BL/literal call plan at the `0x0809CDA4` call site. With explicit text-object,
`0x0200EA94`, transfer flag/buffers, BG state, VRAM, and scene-core results,
the command-7 marker-zero path executes config save/restore, clear/flush
transfers, and the first formatted text setup; the nonzero-marker branch
executes `0x08001440 -> 0x08002850` through the native BG tilemap-fill
wrapper/core when BG/VRAM raw state is supplied, and executes
`0x0807F768 -> 0x0807F6FC` when explicit `0x02013500` scale byte,
`0x080010CC` input results or input-cache states, and `0x08071500(1)` results
are supplied. Its actual
execution packets clear native choice/UI and special-result-code pending markers
when the required explicit choice results or scripted `0x080C609C` selector-runner
inputs are supplied, and `0x0809CE94` propagates that state for the
helper-executed special branch. Its result-code
message trace reads the exact `0x081E1D44` 8x4 halfword text-id table; actual
packets clear the message-selector pending marker, attach the decoded
`0x080B5D5C` text-setup trace for the command-7 non-special marker path, and
attach a decoded `0x080B59DC` text-presenter call plan. `0x0809CE94`, and the
enclosing `0x0809D490` / `0x0809DCCC` result path, can propagate explicit
result-code `0x080B59DC` presenter inputs down to text render, `0x0806ACEC`,
and frame-apply helper traces. The shared
`0x08009000(officer)` helper is executable as the
ROM owner-force lookup `0x08006F48` followed by force valid-word lookup
`0x080609B0`. The `0x0809D490` result setup dependency
now executes selected-officer scratch staging, target-head-city staging,
`0x0809CE94` result-code selection, the command-0/1 `0x0809D138` retry loop,
and final `0x0809CFB4` message selection. `0x0809D138(result)` is executable as
the ROM low-u16 result-code test that returns `1` only for result code `5`.
The `0x0809CFB4` diplomacy-result message
selector is executable: it selects a variant from result code, mode flag, and
`0x0200EA94+0x1C`, then reads the exact `0x081E1D84` 8x3 halfword text-id table
before the native text presenter call. Its actual packets clear the message
selector pending marker and attach a decoded `0x080B58DC` text-presenter call
plan while keeping frame/text-object side effects pending. `0x0809CFB4`,
`0x0809D490`, and `0x0809DCCC` can now propagate explicit `0x080B58DC`
presenter inputs down to text render, `0x0806ACEC`, and frame-apply helper
traces; wider UI/frame side effects remain pending until those state machines
are materialized. `0x0809D050(result, mode_arg)` is
executable for the ordinary branch: it reads the command marker at
`0x0200EA94+0x28`, checks the result-force byte at `0x0201069C`, calls
`0x0809C488(1)` only for result code `2`, falls through to
`0x080A140C((mode_arg + 1) & 0xffff, 0)` when the local result remains `0xff`,
and maps payload-selector success to result `2` or failure to result `1`. Its
retry-message table is the exact `0x081E1D14` 8x3 halfword table; actual retry
message packets clear the table-selector pending marker and attach decoded
`0x080B5E14` text-setup plus `0x080B58DC` text-presenter BL/literal call plans
when result `2` is emitted. `0x0809D050`, and the enclosing `0x0809D490` /
`0x0809DCCC` retry loop, can propagate explicit retry-message `0x080B58DC`
presenter inputs down to text render, `0x0806ACEC`, and frame-apply helper
traces. `0x080B5E14` exposes executable name-pointer
helpers for both `0x08008034(officer)` and `0x0805F87C(item)`, with
`0x0805F87C` modeled as `0x0805F850(slot) + 4` over the fixed
`0x082197C0` item record table. The special
force branch can execute through the `0x080A12B4` control-flow helper when
explicit native/UI returns or decoded selector-check inputs are supplied, and
actual `0x0809D050` result packets propagate that helper state so the special
branch is not marked pending for that execution. The static surface documents
which explicit UI/frame/text-object inputs are required; full explicit packet
samples are audited closed. The
`0x0809DCCC` shared wrapper is executable for the result path: it reads the
selected officer from `0x0200EA94+0x08`, initializes the local packet through
`0x080D0850(local+0x18)`, records the `0x08009000(selected)`,
`0x080609B0(target force)`, scratch `+0x0E/+0x10`, and pre-result
`0x08009040(selected)` halfword mirrors, delegates to `0x0809D490`, and returns
the same boolean success value. Its post-result tail now follows the ROM gates:
`0x08009070(selected)` false or command marker `7` returns immediately; otherwise
the explicit `0x02010DA4` halfword selects the nonzero label-draw tail or the zero
profile-text tail. Both tails use the audited `0x081E1DB4` command/result table
and `0x0807732C` text-render wrapper. The nonzero tail now carries that
text-render trace in the lower call row, can close its `0x0807F768(3)` timing
row when explicit scale/input/RNG state is supplied, and can close the
intervening `0x08021D08` label-draw row when explicit local-frame, label-work,
tile-work, render-core, tile-load, and per-line label-helper raw state are
supplied. The label-draw row remains pending when those raw inputs are absent. The nonzero tail
executes `0x080C8A68` against the explicit `0x0202261C` packet: packet `+0` zero returns immediately,
while nonzero packet `+0` runs `0x0806DB24`, `0x080015B0(0x1B, 0x14)`,
`0x080C83C4`, and `0x08070140(0)` in ROM order. `0x0806DB24` is the fixed
`0x080015B0(0x2F, 0x04)` plus `0x08001BA4(2, 1)` scene/display-flag wrapper,
and `0x080C83C4` reads explicit `0x0202263C`, returning on zero or calling
`0x080015B0(0x17, 0x04)` before clearing the halfword. The nonzero tail executes
`0x0806EB64` as the text/frame wrapper: it stages local halfwords from
`(0, 2, 0x1E, 0x0B, selected, text_ptr, tail_arg2)`, calls
`0x080082AC(selected)` in both branches, calls `0x08008070(selected)` only when
`text_ptr` is zero, and then forwards `(0, 2, 0x1E, 0x0B)` plus stack arguments
`(profile, centered-name-buffer-or-text-ptr, tail_arg2)` to the lower
`0x0806E8A0` frame helper. `0x0806E8A0` is decoded as a wrapper over
`0x0806FA9C` and conditional `0x0806E76C`: it calls `0x0806FA9C` with
`(arg0+1, arg1+1, profile, tail_arg2)` and stack `1`, then, when the text
pointer is nonzero, calls `0x0806E76C` with pixel coordinates
`((arg0+1)<<3, ((arg1+7)<<3)+4)`, the text pointer, and `tail_arg2`.
`0x0806FA9C` now executes the ROM preview painter wrapper: it refreshes the
profile asset cache through `0x0806FA08`, branches on explicit `0x02010DA4`,
and materializes either the nonzero-control BG/OAM descriptor sequence
(`0x080013C8`, `0x08001368`, repeated `0x08001630`) or the zero-control
text-object/tilemap sequence (`0x080B3BD8`, `0x080013C8`, `0x0806B1E0`,
`0x08001368`, `0x080014C4`). `0x0806E76C` now executes the short-text tile
strip wrapper: it seeds `0x02030000` from `0x0827FB48`, computes text length
through `0x0806AC00`, stores render mode `2`, forwards the text tile call-plan
to `0x08021C84`, then calls `0x080013C8` and `0x080015DC`. Raw
DMA/VRAM/render materialization still requires explicit buffers. The
same nonzero tail also executes the no-BL `0x0806E6DC`/`0x0806E720`
display-flag staging pair when explicit
`0x020110F8` is supplied: the first helper sets the flag from zero to one, and
the second clears a nonzero flag after the label-draw sequence. The same
nonzero tail executes `0x0806ED88` as the cleanup wrapper: it calls
`0x08070140(0)`, calls `0x0802225C(0)`, and, when explicit `0x02010DA4` is
nonzero, calls `0x080015B0(0x30, 0x08)`. The nested `0x08070140` gate reads
the same `0x02010DA4` control halfword and either returns on zero or calls
`0x080015B0(0, 0x0F)` for selector argument zero and `0x080015B0(0x1B, 0x0F)`
for nonzero selector arguments. The zero tail executes `0x0806EC30` as the
profile-text wrapper: it configures and cursors text object `0x0201CE48`, calls
`0x080082AC(selected)`, forwards `(local+0x18, 0, 2, 0x1E)` plus stack
`(0x0B, selected, fallback_text, 0)` to lower `0x0806E940`, then clears the
text object, resolves the selected officer name through `0x08008034`, emits that
name through capped SJIS chunk helper `0x080B2B84` with cap `0x7FFF`, and
flushes the text object. `0x0806E940` configures the same text object, stages the
selector window through `0x080C8B64`, draws the ROM message window through
`0x0806CD60`, calls `0x0806FA9C(arg0+1, arg1+1, profile, tail_arg2; stack 0)`,
and, when `fallback_text` is nonzero, runs clear, decoded `0x080B2C84`, and
flush. `0x080B2C84` sets the text-object cursor, applies config `(arg3, 0, 4)`,
then emits the supplied text pointer through `0x080B2B84` with cap `0x7FFF`;
writer callback side effects materialize when explicit text-object, writer
descriptor, text, control-word, and transfer raw state are supplied. The
enclosing zero tail propagates explicit profile-text inputs, so `0x0806EC30`
no longer keeps `native_profile_text_wrapper_pending` when text-object,
lower-frame, name-pointer/name-chunk, and clear/flush transfer traces are
supplied. The zero tail also carries executable traces for `0x0806CC84`, `0x0806CC1C`,
`0x0806F2CC`, and `0x0807F768`: explicit `0x02010DA6`/`0x02010DA4`,
BG/VRAM/display-cache, and work-state inputs close the menu tilemap refresh;
explicit signed `0x02010DA6` closes the refresh wrapper; explicit
frame/text-object/raw state closes frame-apply side effects; and explicit
`0x02013500` scale plus input/RNG traces close the timing wait. It exposes
`0x0806EDB8` as the one-call wrapper over `0x080C8CDC(packet)`; when an explicit
selector packet and presenter state are supplied it delegates to the already
decoded choice-presenter path, and active choices clear the nested tilemap
transfer pending flag when explicit BG, source-A/source-B, and VRAM raw state
are supplied. For both zero-control and nonzero-control tails, the tail
aggregate pending flag follows the lower-call pending state; when the result
presenter and all tail lower rows have explicit materialization inputs,
enclosing `0x0809DCCC` clears `native_ui_tail_pending` and
`native_ui_state_pending`. Remaining UI drawing and DMA side effects remain
explicit materialization inputs rather than remaining boundary rows. The manual diplomacy handler table at
`0x081F84B4` is audited as the seven Thumb handlers for alliance, joint
operation, present, recommend surrender, break alliance, prisoner return, and
request in marker order `0..6`; this fixes the command marker source used by
`0x0200EA94+0x28` (`recommend=3`, `prisoner=5`, `request=6`). The manual
dispatcher calls `0x08095880` and `0x0809FE40` before writing that marker; the
modeled reset sets `0x0200EA94+0x04/+0x06/+0x08` to `0xFFFF`, clears the
payload/cap fields, and leaves `+0x1D/+0x1E` as `0xFF`. The present command exposes
`gba_present_native_negotiation_packet_0809dccc`, an audited native packet that
stages command marker `2`, target force/head-city, selected officer, and the
selected item through the four-record `0x0200E278` shared present table slot,
then runs decoded `0x080A0C98`, `0x080A140C`, and `0x0809DCCC`.
The present apply core `0x0809E63C` is now executable for explicit scratch: it
runs the same decoded prep/result sequence and, on success, applies the
ROM relation tail as `payload=0x080A0F84(branch, threshold, 0)`,
`delta=(0x08070FB0(payload)>>2)+0x08071500(4)+2`, then `0x08060BB4`.
Failure executes the `0x0809B820` relation tail, which reads current force
`0x0201069C` and target force `0x0200EA94+1`, then calls
`0x08060B68(current, target, 5)`.
`cmd_gba_present` uses that packet for its default success/failure decision;
the full manual `0x0809E6D4` target-force selector UI remains separate. Prisoner return now exposes
`gba_prisoner_native_negotiation_packet_0809dccc`, staging command marker `5`,
`0x0200EA94+0x04/+0x06/+0x0A` and the matching `0x0201069C` bytes before
running decoded `0x080A0C98`, `0x080A140C`, and `0x0809DCCC`; the ROM audit
checks that `0x0809EDC0` calls `0x0809DA84` at `0x0809F14A` and `0x0809DCCC`
at `0x0809F17A`. `cmd_gba_prisoner_return` uses that packet for its default
success/failure decision. Recommend surrender now exposes
`gba_recommend_native_negotiation_packet_0809dccc`: it records the explicit
`0x080A0C08` envoy-selector result, writes it to `0x0200EA94+0x08`, runs the
decoded `0x0809C488(0)` prompt-result check, then runs `0x0809DCCC(1)`.
`cmd_gba_recommend_surrender` uses that packet for its default success/failure
decision; the `0x0801EFE4` presenter and full target/envoy UI staging remain
explicit UI boundaries. Request now exposes
`gba_request_native_negotiation_packet_0809dccc`: it stages command marker `6`,
the special-force slot, target city, target owner, selected officer, and the
matching `0x0201069C` force bytes before running decoded `0x080A0C98`,
`0x080A140C`, and `0x0809DCCC`. Because request targets special force slots, the
result path enters `0x0809CB98`; `cmd_gba_request_tribe_invasion` therefore
requires explicit native `0x0809CA70/0x080A02C0` UI returns, scripted
selector-runner inputs, or an explicit test override, and it no longer falls
back to the legacy high-level score model.
The legacy score helpers now expose only compatibility preview packets: their
returned packets are marked `compatibility_preview_not_rom_formula=True` and
`native_0809dccc_executable_path=False`; native command execution uses the
command-specific packet helpers above instead.
Direct command calls also reject target cities that are not present in the
`0x0200E278 record+0x0C` 要請 candidate table. `cmd_gba_present`,
`cmd_gba_prisoner_return`, `cmd_gba_recommend_surrender`, and
`cmd_gba_request_tribe_invasion` accept an explicit `rng_obj` for the ROM RNG
path; when it is omitted they use the module ROM RNG without adding a
compatibility random fallback. Request wrapper staging now
exposes `gba_request_manual_wrapper_staging_0809f590`: it scans the four
`0x0200E278` records, runs the `0x080AFB44 -> 0x080C4FB4` tribe selector wrapper
through the decoded `0x080C4C14` list/index core, executes the `0x080C3834`
list-runner wrapper through `0x080C6478` and the scripted `0x080C609C`
input runner, runs the `0x0809F36C` target-city buffer build, and either
consumes a final `0x0801BBBC` target-city selector result or executes the
decoded `0x0801BBBC -> 0x080C6478` selector wrapper. Selector results are
translated through `0x081E1EF0`, decremented to city ids, and checked against
the `0x020109CA` city buffer. Empty selector table cells loop back through
`0x0801BEC6 -> 0x0801BCF4`; cities outside the target buffer now execute the
decoded `0x0801BE88` invalid-target message path (`0x0806CD60`,
`0x080B2A60(0x0201CE48)`, `0x080B3AF4(0x0201CE48,1,0x12,0x080D72DC)`,
`0x080B2AC0(0x0201CE48)`, and `0x0807F768(5)`) before returning to the
selector loop. `0x0806CD60` is decoded as the message-window tilemap helper:
it applies the ROM style adjustments, reads tile tables `0x081F7474` and
`0x081F747E`, calls `0x08001440`, `0x08001528`, and `0x080014C4` with the ROM
arguments, and materializes the manual `0x0201CE72` source-patch loops when
explicit source raw plus `0x02010DA4` control state is supplied. The selector
loop also attaches this decoded helper to the conditional `0x0801BD10`
setup-window call, gated by local `+0x0E` and using arguments
`(0, 0x12, 0x1E, 2)` with stack arguments `(1, 0)`. When explicit
follow-up selector results are supplied, the Python runtime consumes them
exactly as the ROM loop would; when input is exhausted it returns a
`selector_retry_loop_pending` trace rather than fabricating a city.
`0x0801BBBC` also carries the decoded `0x0801BC78 -> 0x0806CC1C` refresh
wrapper trace; when an explicit nonzero `0x02010DA6` value is supplied, that
helper returns through its ROM nonzero branch without leaving the refresh-zero
subcall pending. The selector setup also executes the fixed
`0x0801BD60 -> 0x0802179C(1)` mode-halfword store, and both result branches
attach the ROM cleanup helpers: cancel uses
`0x0801BDAE -> 0x080015B0(0,4)` and `0x0801BDBC -> 0x0802225C(0)`, while a
valid target uses `0x0801BE3E -> 0x080015B0(0,4)` and
`0x0801BE4C -> 0x0802225C(0)`. The `0x0801B394`
city-byte-to-selector-index table
lookup and `0x0801B415` selector-runner callback control flow are materialized
from the ROM; redraw executes the `0x080015DC -> 0x08002C3C` render-rect wrapper,
with explicit render-core raw inputs propagated through both direct callback
calls and the `0x080C609C` callback dispatch. The empty-cell branch can therefore
materialize the render rectangle and clear its render side-effect pending flag.
Explicit city-label draw raw inputs are also propagated through direct
`0x0801B415` calls and the `0x080C609C` callback dispatch, so the label-draw
front segment can materialize its local frame, label work, and tile-work buffers
from the full selector path; explicit render-core target/source raw passed to
`0x08021D08` also closes the final `0x080015DC -> 0x08002C3C` render-rect
pending flag for that label draw. Per-line explicit `0x08021C84` inputs
materialize the label-tile helper calls, update the shared `0x02031800`
label-work raw, and can combine with explicit `0x080013C8` VRAM/source raw to
clear `0x08021D08`'s aggregate side-effect pending flag. City-label redraw
executes `0x080AA960(city)` before the
`0x08021D08` label-draw call-plan. That call-plan exposes the full
`0x08021D08..0x08022250` BL sequence and executes the decoded label
layout path when explicit local-frame/text/tile-work raw inputs are supplied:
`0x0802179C(1)` writes the mode halfword to `0x0200EFAA`,
`0x0806AB70(frame+0x14, text)` copies the NUL-terminated label text,
`0x0806ACEC(frame+0x7C, text)` computes the line count and maximum width,
`0x0806AC84(width, 0x16)` writes the capped width to `frame+0x7A`, and
`0x08001024(0x02030000, 0, 0x3000)` clears the tile work buffer. It then
computes `frame+0x0C = 0x02031800 + (((3 - line_count) * 3) << 8)`, executes
the first `0x08000ECC(0x0827F7E8, frame+0x0C, 0x20)` frame-tile copy when
explicit source/destination raw is supplied, advances `frame+0x0C` by `0x20`,
clears `frame+0x7E`, runs the `0x08021DCA` width loop by copying
`0x0827F808` to each top-repeat tile slot `min(max_width, 0x16)` times,
copies the top-right tile from `0x0827F828` at `0x08021DF6`, advances
`frame+0x0C` by `(0x16 - min(max_width, 0x16)) << 5`, and clears
`frame+0x80`. It then draws `line_count * 2` middle rows using
`0x0827F848/0x0827F868/0x0827F888`, draws the bottom row using
`0x0827F8A8/0x0827F8C8/0x0827F8E8`, places the `arg3`-controlled marker from
`0x0827F908` or `0x0827F928`, slices the copied text into per-line
NUL-terminated buffers at `frame+0x14`, and calls `0x08021C84` with descriptor
`0x081E2E28`, `x=1`, and
`y=((line_index * 2) - (line_count - 3) + 1) & 0xffff`; the descriptor points
to `0x02031800` with stride `24`, so explicit per-line helper inputs write
their bitblit result back into the label-work buffer before final staging. The final tile staging
copies two `6 x 4` groups of `0x80` bytes from striped rows in `0x02031800`
into `0x02030000`, calls `0x080013C8(4, stack_arg0 == 0 ? 0 : 0x280, 0xC0,
0x02030000)`, conditionally rewrites `frame+0`, and enters
`0x080015DC(stack_arg0*12+0x38, x*8, y*8, 6, 2,
0x081F76C4+stack_arg0*24, 0x80000000)`. The ROM literals for this path anchor
the label work pointer at `0x02031800`, tile work pointer at `0x02030000`, the
tile sources at `0x0827F7E8..0x0827F928`, the text descriptor at `0x081E2E28`,
and the render table at `0x081F76C4`. Its nested
`0x08021C84` label-tile helper call-plan exposes the
`0x080B4FB8 -> 0x080B3578` output-buffer formatting wrapper, which can execute
the text-object `+0x20` buffer-pointer lifecycle when explicit frame/output
state is supplied, then passes the local formatted string at `frame+0x08` into
`0x080219E0`. The `0x080219E0` buffer-width helper call-plan executes the two
`0x0806AFDC` overlap-safe halfword memmoves from the label buffers when the
`0x0200EFA8` count and shared raw memory are supplied. The sibling
`0x08021910` path used by the `0x08021B7C/0x08021C00` label-tile wrappers
is also executable: it runs setup/parse on `frame+0x08`, then loops
`count << 3` bytes and expands each source byte as
`dest[i] |= source[i] >> 4; dest[i+8] = source[i] << 4`. Tile row offsets for
these wrappers use `((arg2 * *(u16 *)(arg0+4)) + arg1) << 5`. The `0x0802175C`
  text setup helper executes `0x0806AC00(text_ptr)`, writes the resulting length
  to `0x0200EFA8`, and clears `0x0200ED98` then `0x0200EEA0` through
  `0x080010A0(..., 0, 0x84)` when explicit raw buffers are supplied. The
`0x080217BC` parse helper executes the ROM label glyph expansion: ASCII/control
bytes use the `0x081E2A28` 16-byte glyph table with out-of-range bytes mapped to
space, first bytes `0x80..0x9F` combine with the next byte and resolve through
  `0x080B20EC` into the `0x081E5EAC` 32-byte main glyph table, and the two glyph
  halves are copied into `0x0200EB98` and `0x0200EC98` through `0x08000ECC`.
  The `0x080217BC` high-byte trap at `0x080217F6` is preserved for invalid
  `0xA0..0xFF` inputs. The `0x08021A38` label-tile bitblit helper is executable
  when the tile descriptor, label buffers, `0x0200EFA8/0x0200EFAA`, and tile raw
  destination are supplied: it loops `(count + 1) << 3` bytes from
  `0x0200ED98/0x0200EEA0`, tests bits from `0x80` downward, clears with the
  shifted `0x0F` mask, ORs the shifted `0x0200EFAA` pattern, and writes the two
  destination tile-row words. The lower `0x08002C3C` render core is executable
  when explicit `0x0200D854` target raw and source halfword raw are supplied;
  otherwise that raw materialization remains an explicit boundary. Lower frame
  side effects stay explicit.
Empty-cell redraw executes
`0x0802225C -> 0x080015B0(scene, 0x0C)` to clear the label strip. It then executes the adjacent
`0x0801BBA8 -> 0x080015B0(0x54, 0x2B)` target-selector close wrapper, and
stages `0x0200EA94+0x01/+0x02/+0x03` in the same order as
`0x0809F590 -> 0x0809F488`. The `0x080C3978` list-runner callback is decoded for
event `0` setup-return and event `1` accept/no-op dispatch through `0x080C609C`;
its movement/page branches also update the ROM-shaped pending row and page-offset
fields. Its `0x080C33C8` redraw helper now has a ROM-backed surface for the BL
target sequence, literals, and page metric formula; remaining lower VRAM,
presenter, and full frame side effects stay explicit UI boundaries.
Those prechecks have ROM-hashed BL/literal surfaces in the audit; `0x0809BB38`
is executable over modes `0`, `1`, and `5`, with its `0x0809B844` stat blend
and `0x0809B9FC` mode-5 helper modeled. Shared subhelpers `0x08060A88`,
`0x08061170`, `0x08061250`, `0x08061A08`, `0x0806252C`, `0x08071468`, and
`0x0809BDE4` are executable.
`0x0809BEE8` is executable as the three-byte-argument precheck over modes `0`,
`1`, `2`, and `6`; it uses `0x08060EFC`, `0x08060AD8`, `0x08061DA0`,
`0x08061D44`, `0x08060C44`, `0x080A8434`, `0x08060B34/0x08062BE8`, and
`0x080A0F84` including case 8's `0x0805FE94` item-effect path.
`0x0809C08C` is executable over modes `0`, `1`, `2`, `4`, `5`, `6`, and `7`,
including the `0x08070FB0` integer-square-root helper, `0x08071194` capped
halfword subtract helper, `0x080CBB6C` signed quotient helper, and the mode-7
scratch marker write to `0x0200EA94+0x1C`; mode `3` delegates to the executable
`0x080A095C` helper. The
`0x080A095C` main control-flow surface is decoded: it reads the selected envoy
from `0x0200EA94+0x08`, gates source/target through force head cities,
`0x080AC2FC(1, city)`, `0x080AC458(4, city)`, contact bit0, force summaries,
relation, selected-envoy politics, and profile distance. Its remaining open
subhelpers `0x080082AC`, `0x080A0888`, `0x080AC2FC`, and `0x080AC458` are now
executable.
The shared present payload surface for `0x0809E6D4` now stages the raw
`0x0200E278` table as four `0x18`-byte records from modeled item custody and
then reads each record's `+0x06` item code; `0` remains the empty-record
sentinel, matching the native scan. The non-UI `0x0809E6D4` scan now also
materializes the `0x020109F6` selector buffer by appending local values
`0x15..0x18` for non-empty records, writing the `0xFF` terminator, and running
the `0x0809FCF0(code, 1, current_city)` availability scan over codes `0..8`
until the first available code. The ROM audit also locks the `0x0809E6D4`
force selector, target-force list selector, record-local target values `0x15..0x18`, and its
tail call into executable `0x0809E63C`. The present target-force selector call
is now decoded as `0x080AFB44(0x020109F6, 0, 0x0201059C)`, passes through
`0x080C4FB4 -> 0x080C4C14 -> 0x080C3834 -> 0x080C6478 -> 0x080C609C`, and can
consume scripted `0x080010CC` input results while preserving the larger
render/frame UI boundary. The post-selector `0x0809E82C` path is executable
for explicit `0x080AFB44` returns or decoded lower selector inputs: cancel
returns `0`, non-candidates are rejected, and selected target-force values
write `0x0200EA94+1`, materialize `0x08062344(target)` into `+0`, and enter
`0x0809E63C` when the required special-result choice or selector inputs are
supplied.
The manual request target-city builder
`0x0809F36C` is audited as the same record-table family: it scans only the nine
city-id bytes at `record+0x0C`, stops on `0xFF`, and returns an empty list when
that record contains no eligible city instead of scanning the world map.
`0x080A10DC` is executable as the ROM switch over cases `0..5`: cases `0/1`
cap requested gold/food against direct city resources or report-value helpers,
cases `2/3/5` use ratio tables `0x081F8514=(15,25,35,20,2500,3500)` and
`0x081F8520=(20,21,255,19,0,0)`, and case `4` plus values above `5` enter the
ROM sentinel path and are rejected by the Python helper. Its
`0x080A8564/0x080A8644/0x080A8724` city gold/food/soldier helpers are closed as
strict raw city-record halfword reads, and `0x080A8FE8` people-loyalty is closed
as raw city-record byte `+0x1E`. The report-value gate dependencies
`0x080AA6D4` and `0x080ABC90` are executable as raw city-record `+0x58` bits
14..15 and `0x080ABC04(city) && (city+0x56 & 0x0800)`, where
`0x080ABC04` reads the owner `0x080615D0` `0x0201351D + owner` raw flag.
`0x0800F1F4/0x0800F278` are fixed as
ROM-audited outer formulas using `0x08071590(a,b)=max(0,a-b)`, and
`0x080AAC68` is executable as a ROM-audited selector/table helper. Its
`0x081F8758` direct callback branch, `0x080A9E70` runtime-halfword branch, and
`0x080AA710` flag-param branch are closed as strict raw city-record reads; the
`0x080AB7BC` weighted city-report byte helper is closed as
`raw+0x19 + 2*raw+0x1A + raw+0x1B + raw+0x1C + 2*raw+0x1E`, gated by
`0x080AA7C8 -> 0x080A8960` on city raw `+0x18`. The shared helpers used inside
these calculator families are closed as `0x0806AC84` unsigned-halfword min,
`0x0806ACB8` unsigned-halfword max, and `0x08071590(a,b)=max(0,a-b)` over
unsigned halfwords. `0x080AB080` clears report-cache valid bits for the same
`0x0201C44C + city*0x10` rows used by the cached getter family. `0x080AB3D4`
is executable as the cached wrapper for mask `0x0001` and row `+0x02`;
`0x080AB27C` is executable for the blocked-city and ordinary nonblocked-city
branches, using raw `+0x1B`, `+0x1D`, `+0x1E`, `0x080AA790(city)`,
`0x080ABD14`, `0x08006C64`, `0x0807104C`, `0x080710A0`, and the
`0x08070CE4/0x080ABC04` climate branch; `0x080ABC04` is the owner raw
`0x0201351D + owner` special-force flag. `0x080ABD14` resolves the raw city-head
officer through `0x080A827C`, returns it immediately for `0x08007B9C` or
`0x08009040`, returns the blocked-city row head from the `0x0200F72C` summary
cache, and otherwise calls `0x08007BC8` to clear runtime-A `0x0100` plus the
metric-A report-cache bit before returning the head. Its immediate-battle branch
checks `0x02013500 bit 0x00020000` and `0x0200F450+7`, fills the selected
city's `0x0200F72C` row through the `0x08041268` current city-work row builder,
then returns row head `+0x00`. `0x08006C64` now mirrors effective charm by
calling `0x0805FF2C(officer, 4)`: that scan requires runtime-A item bitfield
`+0x04`, tests slots `0..31` through `0x0805F9A8`, reads the embedded
`0x082197C0` item record table through `0x0805F850`, computes per-slot bonuses
through `0x0805FE94`, and returns hard `100` when the additive is `100`.
`0x080AB540` is also executable as the cached wrapper for
the report-cache row at `0x0201C44C + city*0x10`: it tests mask `0x0002`,
computes `0x080AB43C` on a miss, stores the result at row `+0x06`, and returns
the cached halfword. `0x080AB43C` reads city raw `+0x19/+0x1A/+0x1D`, applies
the `0x0807104C/0x080710A0` halfword scaling and the `0x08070CE4` climate branch
with `0x080ABC04` owner raw `0x0201351D + owner` special-force handling.
`0x080AB754` is executable as the
same cache wrapper family for mask `0x0008` and row `+0x08`: it computes
`0x080AB6A8` on a miss, where `0x080D058C(selector, city)` wraps
`0x0800AA24(selector, city, 0xFF, 0)`, then combines selector counts `0x0E`
and `0x01` with the city soldier halfword through the ROM capped-add helper
`0x08071148(..., cap=50000)`. The paired `0x080AB5A8/0x080AB640`
report-cache metric for mask `0x0004` is executable too: it combines selector
counts `0x0E` and `0x01` as `150*count + 100*count`, then capped-adds
`3*city_soldiers` with the same `50000` cap. `0x080AB880/0x080ABA80` is
executable as the cached neighbor-pressure report metric for mask `0x0020` and
row `+0x0C`: the direct calculator reads the city owner through `0x080A8960`,
the owner's valid head through `0x080609B0`, the owner's COM attack target
through `0x08060AD8`, the profile coefficient through `0x08008674`, and the six
static neighbor slots through `0x080AAACC`. A blocked foreign neighbor
contributes 300; an unblocked foreign neighbor contributes
`0x080ACAEC(neighbor, min(0x080ACA08(neighbor), 5))`; a neighbor that is not the
current attack target is halved when it is neither special (`0x080615D0`) nor
already hostile through `0x080627F8`. The calculator applies the profile percent
through `0x080710A0` and returns `min(((best * 3) + second) // 2, 3000)`.
`0x080AAD4C` is executable as the ROM `0x080FA2BC` default-value selector table used by report-value internals.
The `0x0800F1F4/0x0800F278` report-value chain is executable: the outer helpers
return `max(0, city_gold - 0x0800E828(...))` and
`max(0, city_food - 0x0800EA60(...))`, while `0x0800E828/0x0800EA60` and shared
`0x0800E4F4/0x0800E340` execute against the ROM `0x0200E890` work rows,
`0x0201345C` scenario month, report-cache metrics, profile coefficient helpers,
and the default-value table. The caller must still materialize `0x0200E890`
through the ROM selector/result path before invoking these internals.
`0x0800EA2C` and `0x0800ECA0` are separate executable wrappers: both read
`0x080A8724(city)` current soldiers, then call `0x0800E828(city, soldiers, 0)`
or `0x0800EA60(city, soldiers, 0)`.
The shared `0x0800E4F4` dependency is split into audited surfaces for
`0x0800E4F4`, `0x0800E340`, `0x0800DFA4`, and `0x0800DEB0`.
`0x0800DEB0` is executable as the shared report gate core: it increments the
`0x0200E268` halfword counter, requires the two resource gates and people
loyalty above 59, rejects weight sum above `0x031F`, compares
`0x080ACBC0(city)` against `0x080ABA80(city) >> 2`, and then follows the
special-city `0x080ABC90/0x080AA6D4` branch or the owner-byte `0x0800DE98`
stub branch. `0x0800DFA4` is executable as the inverse boolean wrapper around
`0x0800DEB0`. `0x080ABCD4` is executable as the city-owner valid-word helper
(`0x080A8960(city) -> 0x080609B0(owner)`, or `0xFFFF` for unowned cities), and
`0x0806180C` is executable as the force-summary city-count getter from
`0x0200FE8C + force*0x10 + 0x02`, returning zero for force ids above `0x18`.
`0x0800DDF8` and `0x0800DE48` are executable resource/metric gates
(`metric C < gold + metric A` and `metric D < food + metric B`), and the
terminal `0x0800DE98` stub is executable as hard return value `0`.
The recorded auto-wrapper
surface also fixes the confirmed ordinary-target call shape:
present uses `0x080A0C98(2)`, requires `0x080A140C(0, 0)` to return nonzero,
then runs `0x0809C488(0)`. On success it computes
`(isqrt(0x080A0F84(...)) >> 2) + 0x08071500(4) + 2` and applies
`0x08060BB4(target, current, delta)`; on failure it applies
`0x08060B68(target, current, 5)`. Automatic alliance uses `0x080A0C98(0)`,
`0x08071500(2)`, conditionally `0x080A140C(0, 0)`, then `0x0809C488(0)`;
success calls `0x0809FC68(..., arg3=1)`, failure applies
`0x08060B68(target, current, 5)`. The successful
alliance apply surface at `0x0809FC68` is modeled by a shared helper: it writes
the symmetric `12 * years | 0x80` alliance-term byte, improves both directed
relations through the `0x08060BB4` 20-point relation helper, then calls
`0x0809FC28` in both directions to clear any stale `force+0x09` active attack
target slot pointing at the new ally. The special-force failure tail still has
the extra conditional `0x08060B68(..., arg2=20)` branch and remains tied to the
UI-dependent special result path. Both wrappers clear `0x0201069C` to `0xFF`
before returning from the executed ordinary result path.
The turn then runs the traced attack-target
portion of the ROM force target planner `0x0800FF0C`, then applies the caller
gate at `0x08019BDE`: `0x08071468(0x1E)` must hit before `0x0808F630` consumes
the force runtime COM alliance proposal slot at `+0x08` and active attack
target slot at `+0x09`. Direct Thumb `BL` scanning shows `0x0808F630` has one
caller (`0x08019BF0` inside `0x08019B4C`), and `0x08019B4C` has one caller
(`0x0801A426`) in the upper COM turn path, so Python attempts this selector at
most once per `execute_strategic_com_turn()` call instead of once per local
action-loop iteration. The ROM write wrappers are `0x08060AAC(force, value)` for
`+0x08` and `0x08060AFC(force, value)` for `+0x09`. Direct Thumb `BL` call-site
audit finds the `+0x08` setter only at `0x08010120` and `0x080103A2`, and the
`+0x09` setter at `0x0801012E`, `0x080659D4`, `0x080897FA`, and `0x0809FC5A`.
The `0x0801012E` call is inside `0x0800FF0C`, which is called from
`0x0801A06E/0x0801A2AE`. The planner body is anchored by direct ROM audit of
the full `0x0800FF0C..0x080103A8` BL sequence, key `0x0201069C` scratch
literals, the `0x08070F40` global/header/table literals, and the early-gate
and scan-gate halfwords. Python mirrors the attack-target branch: it applies
the `0x08061D6C`, `0x08061604`, and `0x0800DCEC` gates, with
`0x0800DCEC` reading the `0x080615D0` `0x0201351D + force` raw flag. It consumes the same
`0x08071500(3)` and `0x08071500(3)` RNG rolls when the gate reaches them, first
consults `0x08062D18`, then passes the `0x080D0658` relation-scan gate.
The gate is represented through the audited `0x0800DE98` inner stub, which
loads return value `0`; that return enables the relation scan over normal candidate forces
through the `0x0806252C` matrix gate, `0x08062BE8` relation scoring, and
candidate `0x080615D0` `0x0201351D + force` weighting before writing
`+0x09`; if the chosen attack target equals `+0x08`, it clears `+0x08` through
`0x08060AAC`. Python now mirrors the `0x02010BD8` 21x21 raw matrix and the
`0x0806252C/0x0806258C/0x0806264C/0x0806270C` bit0 contact path. It also mirrors
the bit1 matrix family reads and writes: `0x080627F8` target/row scan,
`0x080628BC/0x080629BC` paired set/clear while preserving bit0, and the
`0x080AB1AC(force, 0x20)` dirty-mark side calls. Python mirrors the
`0x0804140C` city-summary cache rebuild: it reads the raw `0x0201A9A4`
saved city-work table, fills blocked-city rows through `0x08041268`, clears
unblocked rows through `0x0804139C`, writes `0x0200F72C`, then calls
`0x08062ABC` to rebuild bit1 contact flags. Scenario build materializes the
live `0x080AAB0C` city contact matrix from static `0x080AAACC` neighbor slots,
so `0x0806270C` can rebuild bit0 contacts used by the `0x0800FF0C`
relation-scan gate. Python mirrors `0x08061B4C` as the
force summary rebuild helper: it runs the bit0 and city-summary cache rebuilds,
clears `0x0200FE8C`, scans the raw `0x02013A88` runtime-A table while excluding
`0x08007CBC` statuses 7/8, clears city flag table `0x0201C44C` mask `0x003F`,
then accumulates officers x20, city count x100, and city soldiers into force
runtime `+0x0C`. During scenario build, all-zero officer runtime-A padding
records are materialized with owner byte `+0x0A = 0xFF` before the table is
exposed as live `0x02013A88`; nonzero records remain byte-for-byte, so
`0x08006F48` does not treat ROM padding rows as force 0 officers. Python also
mirrors `0x08061A08` as the force `+0x0C`
composite-summary getter and `0x08062D18` as the priority-target selector: it
ranks normal forces by highest and second-highest composite summary, rejects
self as target, then requires the top-vs-second gap to meet the ROM
relation/hidden-trait threshold. The `0x0800FF0C` alliance
subplanner after the attack-target write is implemented as a strict branch:
`0x08070F40` reads `0x02013500+5`, `0x0201345C`, and ROM table `0x081F7538`;
the early `0x08071590/0x08071468` gate can write `force+0x08=0xFF`, otherwise
the branch scans normal forces through `0x08061D6C`, `0x08061604`,
`0x08062344`, `0x080627F8`, `0x08060AD8`, `0x08062BE8`, `0x0806252C`,
`0x080615D0`, `0x08061A08`, and `0x08061DA0` before writing `force+0x08`
through `0x08060AAC`. Ordinary scenario construction mirrors `0x08086D6C` for
the `0x02013500` work area: it reads the materialized template from
`game_data/runtime/global_02013500_template.csv` (sourced from ROM `0x08219238`),
restores the modeled flags word and byte `+0x04`, writes the 1-based scenario
index to `+0x05`, keeps the known flags word synchronized when the modeled
runtime flags change, and keeps `0x0201345C` year/month aligned with
`GameState.current_year/current_month`.
The `0x080659D4` call is inside `0x080658D4`, which clears
stale active-attack target slots that point at a force being retired. Runtime
retirement cleanup also synchronizes matching `force+0x08/+0x09` COM target
bytes in the raw force mirror, so the later selector cannot read a retired
force from either COM target slot. The `0x080897FA` call
is inside `0x0808937C`, but that routine is gated by `*(0x02013500) & 0x10`
and belongs to scenario random setup: it initializes/shuffles runtime mapping
tables at `0x0201BA70`, `0x0201BB07`, and `0x0201BB17`, follows the audited
`0x0808937C..0x08089820` BL target sequence, assigns random relations/attack
slots for that setup path, and preserves the ROM branch where officer kind `7`
skips the profile/runtime random-field writes. It is not the COM war-planning
candidate table; that table is the later `0x080130DC(mode=3)` path used by
`0x08015C50`. The
`0x0809FC5A` call is inside `0x0809FC28`;
that helper clears `force+0x09` to `0xFF` only when it already points at the
new alliance partner.

When an existing `+0x09` attack slot is selected, the active path first resolves
a target city through `0x0808E2AC -> 0x08015DEC/0x08015C50`. That resolver walks
the current force's owned-city chain, requires a nonzero
`0x080130DC(mode=3)` planning candidate count for a source city, and scores
neighboring target-force cities through `0x08015694`. For this call site,
`0x08015C50` passes list `0x020106A8`, mode `3`, cap `10`, and the threshold
from `0x08013080(*(u16*)0x0201069E)`. The mode-3 candidate count starts from
selector `0x20`, switches to `0x1020` only when the representative officer from
`0x080ABD14` is the owner force's raw `+0x00` head officer through `0x08009040` and the
`0x08071468(threshold)` gate misses, then builds through
`0x0800A9E4 -> 0x0800A7D0`. The core builder chooses the initial chain head by
selector bits before calling `0x0800A5CC`: default city `+0x02`, `0x40` city
`+0x04`, `0x80` city `+0x08`, `0x100` city `+0x06`, and `0x400` city `+0x0A`;
the non-default starts also OR selector `0x10`. `0x0800A7D0` skips officers
rejected by `0x08007CBC` and writes the `0xFFFF` list terminator. The paired
count helper `0x0800AA24` uses the same chain-head selection and
`0x0800A5CC` predicate but does not call `0x08007CBC` and does not write a
buffer. The wrapper `0x0800A9A0` passes both `selector_arg` and the independent
capability mask through to `0x0800A7D0`; `0x0800A9E4` is the fixed wrapper that
passes selector_arg `0xFF` and capability mask `0`. In this path `0x0800A5CC`
reads selector `0x1020` as `0x20` plus the
runtime-A `0x0100` exclusion at `0x1000`. It then caps through `0x0806AC84`, applies the
non-mode-0 resident reserve
`min(count, max(0, 0x080ACA08(city)-1))` through `0x08071590`, and only sorts
the emitted list through `0x0800BEF4(0x020106A8, 0x0800B8D9, 0)` when the count
is nonzero. The Python surface records the `0x0800A9E4` pre-sort candidate
buffer at `0x020106A8`, the cap/resident-reserve returned count, the
`0x0800BEF4` callback-sort call shape, the `0x0200DF44` score work table, and
the final sentinel index used by `0x080130DC`. The callback score
`0x0800B8D9` is modeled through its category helper `0x0800B6E8`, the
`0x08009000/0x08009120` same-family multiplier, and the low-score helper
`0x0800B290`, whose score is
`2*max(effective leadership, effective martial, effective intelligence) +
leadership + martial + intelligence + runtime-A flag score`. The resulting
`0x0800BEF4` descending stable sort writes the sorted candidate order, then
`0x080130DC` truncates it to the returned count and writes the `0xFFFF`
sentinel. The core resolver
`0x08015C50` initializes best score to zero and only replaces it when the new
score is strictly higher, so a zero-score neighbor is not selected and equal
scores keep the first scanned target. Its scratch writes mirror the ROM: entry
clears `0x020101B8` and `0x0200E26C` to `0xFF`, each strict best-score update
writes the best source city to `0x020101B8` and the best target city to
`0x0200E26C`, and the `0x0808E2AC` wrapper restores the saved `0x020101B8`
byte after `0x08015DEC` returns while preserving the selected target byte. The
runtime records the same scan surface in
`gba_last_strategic_com_target_resolver_08015c50` and the bounded
`gba_strategic_com_target_resolver_history_08015c50`: source-city rows include
the `0x080130DC` returned count, neighbor rows include target-force match,
`0x08015694` score, and strict-best updates, and the top-level reason separates
missing source cities, no adjacent target-force city after source gates, all
adjacent target cities scoring zero, and selected positive-score target. The selected target then
enters `0x0808F528`: the attack target must pass `0x0806202C(mask=0x30)`, be
alive, not allied, and have no raw `0x02010BD8` bit1 war/contact flag through
`0x080627F8`; `0x0808F100` then requires nonzero
soldiers from `0x080A8724`, an unblocked source city, and a nonempty
owned-officer chain before the relation gate `0x08062BE8 > 0x31`. After
relation passes, `0x0808F528` scans the source-city list and requires the
maximum `0x080A8724(source_city)` value to be greater than `0x31`. Alliance slots follow the separate
gate: relation `<= 0x32` and an `0x0801AA80` envoy candidate from the current
head city. Relation reads mirror `0x08060B34` / `0x08062BE8`: Python checks the
materialized mapping first and falls back to force raw bytes `+0x0E..+0x22`;
`0x08060B68` and `0x08060BB4` write both surfaces.
Direct BL scanning confirms the active-war and alliance-proposal gate and launch
ranges do not call `0x0808E2F0`. The runtime keeps `0x0808E2F0` as a separately
modeled COM helper: it uses the current COM force's `0x08062344` valid
head-officer city, requires `0x080D058C(0x10, city)>6`, selects a current-city
officer through `0x0808DD44/0x0808DC90`, builds a related-officer set through
`0x0808DF64/0x0808DE88/0x0808DE0C`, optionally selects a third force via
`0x0808E14C`, and writes the `0x0201C23A/0x0201C244` scratch packet. It is not
attached as a precondition for entering `0x0808F064` or `0x0808F1D8`.
Monthly command reset clears ordinary runtime-A `0x4000` action residue through
the decoded `0x08007A70` clear helper, keeping `Officer.item_flags`, the
officer runtime-A raw record, and the live `0x02013A88` table synchronized so
the `0x08008E84` selector gate does not carry one-month actions into later
months; records with assignment/timed-task state (`0x8000`, `0x1000`,
`0x0100`, or a nonzero `status_b04`) keep their busy state.
Personnel movement and ownership-transfer applies keep the GBA resident chain
mirrors synchronized: city `+0x02` points at the first owned resident officer,
runtime-A `+0x00` links the same-city owned chain, and runtime-A `+0x09` stores
the officer city lane used by `0x08006DC8`.

The `0x08019BDE` caller gate uses `0x08071468(0x1E)` once per COM force turn;
when that random gate misses, the COM path returns before reading the target
slots. The upper selector
`0x0808F630` then reads the existing `+0x08` and `+0x09` slots; if both are
present, `0x08071500(2)` chooses between them, with roll `0` using `+0x09` and
roll `1` using `+0x08`. Mode `0` (`+0x09`) follows
`0x0808F630 -> 0x0808E2AC -> 0x0808F528 -> 0x0808F1D8`: the selector resolves a
target city first through `0x08015DEC/0x08015C50`; if no target city is found,
the active branch returns before `0x0808F528`. The active-war gate then applies
`0x08062260(current_force, 0x30) > 1`, whose `0x0806202C` filter requires a
valid, non-allied, non-wandering candidate force; it then checks alliance,
raw `0x02010BD8` bit1 war-flag state through `0x080627F8`, `0x0808F100`
source candidates, and finally relation `0x08062BE8 > 0x31`. Mode
`1` (`+0x08`) follows the separate `0x0808F480 -> 0x0808F064` COM alliance
proposal branch: it shares the `0x08062260(..., 0x30) > 1`, alliance, existence
and war-flag gates, requires relation `0x08062BE8 <= 0x32`, and requires
`0x0801AA80(target_city=0x0201C248, selector=0x10, kind=0x12)` to produce at
least one envoy candidate from the current force head city. The branch enters
the shared diplomacy path `0x0809DF74 -> 0x0809DA84 -> 0x0809DCCC`, applying
successful alliances through `0x0809FC68`; it is not a `0x08093388` war launch
packet. `0x0809FC68` writes the same symmetric alliance-term byte used by manual
alliance, applies the 20-point bidirectional relation improvement through
`0x08060BB4`, and calls `0x0809FC28` in both directions to clear stale COM active
attack target slots that point at the new ally. The CSV runtime
loader restores each city's six `0x080AAACC` neighbor slots from the static
city table, padding the ordered neighbor list with `0xFF` sentinels.

Target scoring uses the recovered `0x08015694` formula rather than an external
attack/defense ratio. The source and target base values come from
`0x080ACAEC`, including the `cap_units * 300` troop cap, `0x080ACAAC` public
order divisor, special-force weather multiplier, and final 3000 cap. The
`cap_units * 300` product is narrowed to low 16 bits before `0x0806AC84` clamps
it against the city soldier halfword, and the special-force weather branch
treats `0x08070CE4` as a signed halfword before testing `>0`.
The wrapper `0x080ACBC0` is executable as
`0x080ACAEC(city, min(0x080ACA08(city), 10))`.
`0x080ACAAC` reads the city runtime raw `+0x20` and `+0x1F` bytes through
`0x080A9218` and `0x080A910C`, then computes `(byte20 + byte1F + 100) >> 2`;
COM scoring does not read the normalized `sanzoku` and `toboku` attributes for
this factor. The `0x080A8724` soldier input is the city runtime `+0x16`
halfword; command, rebellion, and normalization write paths keep that raw mirror
synchronized with the high-level `draft_pool` field instead of letting COM
scoring read a stale Python-only value. Attack
coefficients use the confirmed `0x08015E20` prefix from the global officer
profile getters `0x080085C0/0x08008674/0x08008728/0x080087DC/0x08008890`, using
the `0x0201BB07` and `0x0201BB17` runtime mapping tables. The COM turn context
stages `0x0201069C` with the current force id and `0x0201069E` with
`0x080609B0(current_force)` through the `0x0801A11C` outer helper before
`0x08015E20` runs, so the prefix uses the current force valid head officer
rather than an unset global. `0x08015E20` writes
those halfword coefficients to `0x0200E26E/0x0200E270/0x0200E272` and
`0x0200E274/0x0200E276`, and `0x08015694` reads those work fields rather than recomputing
them from `0x0201069E`. Percent scaling in this score uses `0x080710A0`, which
wraps `0x0807104C(value, percent, 100)` and returns the low 16 bits. Adjacent friendly
support uses `0x0800DFD0`, which calls the COM active-war candidate builder
`0x08096738` and caps each support city at three units. Adjacent hostile pressure
uses `0x0800E0C8`, keeping the two strongest neighboring values. An unblocked
neighbor uses `0x080ACAEC` with `min(0x080ACA08(city), 5)` units, a blocked
neighbor contributes 300, allied enemy pressure is scaled through `0x080710A0`,
and the helper returns `min(((best1 * 3) + best2) >> 1, 3000)`. The defense-side
combined hostile pressure then adds `0x080710A0(combined, 100 /
max(0x0806180C(source_force_id), 1))`; `0x0806180C` reads the city-count
halfword from `0x0200FE8C + force_id * 0x10 + 0x02`. The final score applies the
ROM relation, alliance,
active-attack-target, source-shape, and target-shape modifiers: source shape
uses `0x080AB3D4/0x080AB640 -> 0x0800DAE8 -> 0x0800DAAC`: `0x0800DAE8`
clamps against the `0x081E4E2A` table count and reads `0x081E4E2C`, while
`0x0800DAAC` multiplies two halfwords, keeps the low 32-bit product, divides it
through signed quotient helper `0x080CBB6C(..., 0xFFFF)`, and returns the low
16 bits. Source shape then applies
`0x08071544` as a low-u16 saturating add against `0xFFFF`. Target shape starts
with `0x0800FC0C`, which builds the category byte at `0x0200E890` for each city
using the current COM force byte at `0x0201069C`: category `0` is owned by the
current force, `1` is allied through `0x08061DA0(owner,current)`, `3` is the
current `force+0x09` attack target, a force with contact-matrix bit1 toward the
current force, or a special force, and `2` is unowned or otherwise neutral. It
then walks each city's static record through `0x080AC604` and counts the six
`0x080AAACC` neighbor slots into the target city row. The `0x08015B52` block
divides `candidate_count * row0 * 10` by the row sum through `0x080CBB6C`, caps
the weight at 100 through `0x0806AC84`, reads city class through `0x080A8EC4`,
and returns `(weight + city_class * 25 + 25) >> 1`. The target resolver keeps
only positive scores that exceed the current best score. Source-city candidates are
then filtered through `0x0808F100`, and the selected war launches through the
GBA war packet surface only if the strongest source city has `0x080A8724 > 49`.
An `0x0808E2AC` no-result therefore means the selected `force+0x09` target has
no directly adjacent target-force city, every adjacent source city failed
`0x080130DC(mode=3)` after keeping one resident behind, or every adjacent
target-force city scored zero after the relation/source-shape/target-shape
integer modifiers. It is not treated as permission to fall back to a looser
non-ROM target search.
When more than one source city survives, the source-city
selector follows `0x080AFA4C -> 0x080C50D8`: `0x080C3C20(0)` clears the selector
cursor, the COM auto-confirm path keeps index `0`, and `0x080C50D8` returns
`list[0]`. For the active-war formation packet, `0x08096CC0(mode=3)` sets
`flags=0x49`, `officer_cap=10`, and `unit_cap=5`, then builds candidates through
`0x08096738`: start from `0x0800A9E4(0x20, city, list)`, skip owner-force raw
`+0x00` head officers through `0x08009040`, skip runtime `0x0100` entries through
`0x08007B9C`, and terminate with `0xFFFF`. The shared `0x0800A5CC` predicate has
two inputs: an independent capability mask first walks bits `0x0001..0x400000`
through `0x08007518(officer, bit)` against runtime-A `+0x0C`, then the selector
mask applies `0x20 -> 0x08008E84`, `0x0400 -> 0x080073D8(selector_arg)`,
`0x0800 -> 0x08009040`, `0x1000 -> 0x08007B9C`, `0x10`, and low-nibble category
gates. `0x08008E84` is the ROM `0x080079CC(officer, 0x4000)` status-word test:
when a live runtime-A raw record exists it is authoritative, while `item_flags`
is only the mirror for synthetic no-raw objects. There is no `0x2000` gate in
this predicate. The COM alliance gate calls
`0x0801AA80(city, selector=0x10, kind=0x12, dst=0x020106A8)`, whose city-chain
scan appends through `0x0800A7D0` with selector `0x1030`, selector_arg `0xFF`,
and capability bit `0x0001`, then sorts the row through
`0x0800BE30(kind=0x12, flag=0)`, where `0x08008B60` dispatches to
`0x08007548` runtime-A flag 0. The runtime records that effective selector and
capability mask on the `0x0801AA80` candidate-builder detail; it does not add a
separate force-head-officer candidate outside the city-chain scan. `0x0800A7D0` chooses the chain start from city
`+0x04`, `+0x08`, `+0x06`, or `+0x0A` when selector bits
`0x40`, `0x80`, `0x100`, or `0x400` are set; otherwise it starts from city
`+0x02`. Non-default starts OR `0x10` into the selector before applying
`0x0800A5CC`. The mode 3 formation editor uses the
`0x080B8E10` COM auto-row surface: commander cells `0,3,6,9,12` are filled from
candidate-list order, each troop row takes the numeric maximum, and the editor
rejects any mode 3 row set that does not match those auto rows. Each selector
step records `0x080C609C -> 0x080C6478`, the `0x080010CC(0, 0x0F, input_mode)`
input wrapper, the executable `0x08002104` repeat gate, and the
`0x0200DCE0/DCE2/DCE4/DCE8/DCDC` input-cache fields consumed by the ROM selector.
The commander stage uses
`0x080B87DC` with callback `0x080B673C`, officer write helper `0x080B8424`,
commander grid cells `0,3,6,9,12`, and confirm cell `0x0F`. The troop stage uses
`0x080B8BD4` with callback `0x080B6888`, confirms each row's troop cell, runs
troop numeric input `0x080B7288 -> 0x080B1064` selecting the row maximum, then
confirms the row `col=2` done gate `0x080B7068`. The launch packet records these
raw-key selector inputs and row inputs. The carried-resource block after `0x080B8E10`
initializes to gold 0, food 1, catapults 0, and rams 0; this block does not call
the ROM RNG. A successful mode 3 editor return is `0xFFFE`. For active mode,
the strategic choice, target scoring, source filtering, formation packet, and
launch resources follow the recovered GBA routines; `StrategicAI` requires the
runtime `commands` module and has no alternate command implementation. The runtime executes the
mode 3 editor state machine through the recovered selector/input-cache surface;
`strategic_ai_audit.py` covers the force+0x09 active-war decision output
(target city, source city, score, `0x0808F100` source count, carried resources,
and `0x080B8E10` rows), plus the editor states, `0xFFFE` return, 0x48-byte
prebattle packet, ROM anchors for the target score/resolve/source-selection and
formation-editor functions, and the executor handoff into the modeled battle
scene main loop. If the COM handoff reaches a non-`unresolved` battle resolution, strategic
settlement is applied immediately and the runtime clears the active
`state.battle` plus `0x02013500 bit 0x00020000` in the raw mirror;
`battle_scene_ready` is reserved for launch results that still have an
unresolved battlefield available for manual/resumed commands.
Deferred reinforcement returns keep the launch init-work and current-city-work
surfaces without entering the immediate battle loop. Battle-scene COM actions
use the traced `%sの戦略` root prechecks
`0x08022B60/0x08022E78/0x08022EE4`, the five `_LAST_WAIT_CHANCE` ladder labels
`0x0802231C/0x08022570/0x080227EC/0x080228F8/0x08022A7C`, and the modeled
command wrappers for tricks, ranged attacks, fire placement, duel, charge,
cooperative attack, defection, repair, `0x08026BA0` move-and-contact, and the
`0x08027B3C` wait tail. Auto ranged target selection uses the recovered
`0x0802484C` `SHOOT_ENEMY` and `0x08024898` `TOUSEKI_ENEMY` callbacks after the
shared `0x0804E200` prepass: 弩兵 targets require `0x0803F560(x,y) != 0` and
`runtime_b12 >= 500`, then use target troops as the argmax score; 発石車 targets
use `target_runtime_b12 + 10` as the argmax score. 火矢 uses the same
`SHOOT_ENEMY` candidate picker before the command availability branch selects
the incendiary shell.
Auto 突撃 target selection uses `0x08024934 -> 0x08023D2C`: relation must be
`<= 1`, `0x0802C028` direct-assault availability must pass, the score is the
shared `0x08071278(lhs,rhs)` assault ratio, `0x0805BEA8(target)` applies the
`(score * 3) >> 1` boost, and scores `<= 0x31` are rejected before argmax.
Auto enemy trick target selection keeps execution chance separate from the
native COM target score. `虚報` uses `0x080251FC -> 0x08024728`: after
`0x080564B0(actor,target)` passes, score is
`100 - (max_target_int // 3 + 10 * max_target_soft_trait)`, rejected when that
core exceeds `100`. `同士討ち` uses `0x08025028 -> 0x080246A0`: after
`0x0805342C(target)` passes, it uses shared score core `0x08024550` and keeps
only scores meeting the native threshold (`0x0F` for selected primary,
`0x14` otherwise, halved when `0x0200EFB0 > 0x78`). `混乱` and `連環` use
`0x080250C4 -> 0x080245E0` and `0x08025160 -> 0x08024640`; both use
`0x08024550` and keep only scores `> 0x13`, with the corresponding status bit
guard applied before argmax. Candidate records expose both `chance` and
`auto_target_score` so logs do not conflate execution probability with COM
target choice.
The `0x08027960` enemy-trick selector also applies the recovered entry gates:
`0x08024F50` reads the `0x0200EFB0` strategy scratch ratio, linked-unit maximum
effective INT, linked maximum soft trait `0x0805BFE8 -> 0x0800842C`, and linked
maximum aggressive trait `0x0805B4A4 -> 0x080084B0`. `虚報` uses ratio limit
`0xC8` and the `(battle_work[0] + 5)` step gate; `同士討ち` uses soft gate
`7 * soft + 5` then ratio limit `0x5A`; `混乱` and `連環` use the same soft
gate then ratio limit `0x78`; `罵声` uses ratio limit `0x96` and
`battle_work[0] >> 1`. In the Python runtime the existing command wrapper still
builds the candidate list before this entry gate, so candidate target callback
RNG order remains a separately tracked battle-loop boundary.
`battle_gameplay_audit.py` covers ROM anchors for the
battle scene main loop, root/precheck/ladder entries, self-preservation,
relocation, targeted defection, deployment special probe, retreat writeback
functions, and the shared tactical command wrappers for ranged fire, catapult,
cooperative attack, assault, fire arrow, gate repair, taunt, defection, false
report, friendly fire, confusion, chain, fire stratagem, rockfall, and duel,
selected/direct movement, route scoring, reverse-path expansion, runtime XY
writeback, cell-bit and hidden-marker carry, direct-move gates, and
special-terrain rewrite/effect functions. Initial deployment is also pinned to
the recovered dispatch, attacker/side loops, fixed/weighted/random selectors,
grid builder, passability predicates, XY write, battle-init work materializers,
placement descriptor builder, and runtime-B linked/root/troop/class helpers.
Weather and wind are pinned to the launch seed `0x0804D1D4`, natural drift
`0x08033100/0x080331C0`, shared lock-expiry helper `0x08033038`, visual
refresh/redraw tails, weather/wind selector and success/apply wrappers, member
collectors, wait setter, and direction-priority atlas reload/randomize helpers.
The same audit includes live behavior assertions for those branches. The
`罵声`/taunt availability check uses the recovered
`0x0803F000` current-city-work gate before capability collection, so nonzero
terrain mode no longer passes merely because an active `BattleState` exists.
Battle settlement and retreat writeback are pinned to the recovered victory
settlement shell, city/officer owner getters, same-owner and neutral retreat
city filters, waiting/prisoner transfer helpers, pursuit writeback, city
gold/food add/subtract helpers, officer-list builders, and mode-ring/runtime-B
state helpers. The live settlement audits assert city ownership transfer,
captured-officer placement, retreat placement, last-city force collapse, and
diplomacy-reference cleanup.
Launch/materialization side `0` is the attacking force
and side `1` is the defending force; movement and contact modules recover this
side from force id first, then runtime battle class/flags when force id is not
available. If neither source is materialized, battle contact target gates and
target lists report the command as unavailable instead of treating the unit as
side `0`. The separate COM mode-ladder side derived from
`battle_side_of_mode(0x0200F450[2])` maps mode side `0` to
`DEF_TOP/DEF_ZAKO` and mode side `1` to `OFF_TOP/OFF_ZAKO`; if the
current-work mode byte is not materialized, target pickers expose that state
instead of falling back to the actor's launch side.
The `一斉` cooperative attack helper gate requires more than one same-side
helper around the target; with only the acting unit in the helper list the
command is unavailable and the runtime does not auto-convert it into a normal
attack. Its automatic target picker uses the recovered
`0x080248E4 -> 0x08023E34` score: relation must be `<= 1`, the base score is
`0x080CBB6C(0x7724 - target_runtime_b12, 500)`, and
`0x0805BEA8(target)` multiplies the score by five before the argmax selection.
The `修理` gate repair predicate requires materialized battle class and unit
type data. Only class `0`, unit type `0` infantry may pass; unmaterialized class
or unit type data is reported as unavailable instead of being treated as
infantry.
Battle settlement also rebuilds the affected force runtime records after city
ownership changes. Capturing a force's last city clears that force's city/head
runtime fields and removes stale war/alliance/trade references from other
forces. After settlement writes final unit troop counts back to officers, it
also rebuilds the affected cities' `0x080A8724` city `+0x16` soldier payload
from stationed, live, non-captive officers so later COM source-city gates read
the same garrison total as the officer roster.
The defensive top ladder also includes `0x080277E4`
`APPEAR_BUSHOU` reinforcement over the current-city resident chain and
`0x08026590` `MAKE_AWAY` current-city resident move-away. The recovered
conditional ladder pseudocode is modeled explicitly for all five
`_LAST_WAIT_CHANCE` entries, including the `0x08071468` random gates,
`0x08040674` weighted mode average, `0x0805B4A4` linked hidden-trait threshold,
`0x080248E4` weak adjacent picker, and `0x08024A5C` strong-target picker.
The `落石` map-target command follows the recovered `0x08053E04` availability
helper: it clears the six-entry direction scratch, requires runtime-B `+0x12`
to be greater than `0x03E7`, requires the `0x0804DD94` capable-member helper,
then lets `0x08053B04` write branch-value `2` slots and `0x08053D1C` write
branch-value `1` slots. Branch `2` only accepts `0x0803F000()==0`, actor tag
`3..5`, an empty first cell from `0x0803F7B8`, terrain `3..5`, and a second
downhill continuation with `0x0805C4A4/0x0803EDA0` height delta `1..3`. Branch
`1` only accepts `0x0803F000()!=0`, actor tag `0x0A`, directions `3..5`, raw
projection `0x0803F7F0`, rolling terrain `{0x0C,0x0D,0x0F}`, and an empty first
cell. `0x08054A1C` reads the cached `0x0200FD90[dir-1]`; `0x08053954` is kept
as the prompt marker builder, not the availability gate.
Unit-target candidates are limited to live `BattleUnit` entries, so
global off-map officer records are not eligible battle targets. The current
selected-unit movement path follows `0x0803090C`: `0x080300E0` accepts any
`0x0802FFD0` direct-move target before consulting route score or readiness, and
the `0x08030194` direct apply writes the selected unit's coordinates while
leaving readiness unchanged. The direct predicate covers the `0x0803E8EC`
cell-bit block, `0x0803E028` occupied-cell predicate, `0x0803EFBC` current-map
gate, `0x0804D92C/0x0804D9A0` target/selected gates, `0x0803EEA8` gate-state
check, and `0x0805BD6C` selected busy gate. The route-walk branch applies
`0x0805C68C` so opposite-side occupants stop movement while same-side non-self
occupants only add the documented `+1` step cost.
Initial live deployment uses the `0x08047FCC -> 0x08047F40` selector family;
fixed and weighted selectors record the first accepted candidate before applying
score comparisons, so a valid `0xFFFF` fixed score is materialized instead of
leaking an unselected default coordinate.
root precheck coverage includes `0x08022E78 -> 0x080311A4` current-cell fire
clear, `0x08022E78 -> 0x080260CC -> 0x08030F44` current-cell relocation,
`0x08022E78 -> 0x0802646C` current-cell `RUN_AWAY`,
`0x08022EE4 -> 0x08024B18/0x08024C40/0x08024D68 -> 0x08031CA8` targeted
`寝返り`, and the low-strength
`0x08022B60 -> 0x08024ACC -> 0x08025F30` self-preservation move-to-escape
branch. The same low-strength pressure path also consumes `0x0802646C` `RUN_AWAY`
when no escape cell is available, marking the unit as tactically retreated while
preserving troops for settlement. `0x0802646C` now follows the native tail order:
naval immediate retreat, `0x0805CAA8` retreat-destination scan, shared retreat
city selection through `0x08057AA8 -> 0x08057944 -> 0x0805746C`, including the
`0x0805746C -> 0x08057130/0x080571C8 -> 0x081E4A60` pursuit supply-transfer,
casualty, and post-message tail, the
`0x08058BAC` shared retreat-result apply tail for waiting-officer movement,
prisoner-city transfer, resource transfer, and mode `0/1/2` current-officer
retreat, `0x08057F54` same-side non-primary ring retreat follow-up, and final
effective-martial random self-retreat. The
live battle path records the `0x08023050` scratch fields
(`0x0200EFB0..0x0200EFC4`) from runtime-B `0x0805A890` mode-next rings,
including the ratio used by the third targeted `寝返り` picker. The COM
world simulation does not
depend on which ruler is being tagged as the
comparison subject, so the runner executes one COM world per scenario and
difficulty, then writes one report per initial ruler with that ruler's win or
loss status.

## Current Verification

For scenario 0, 上级(advanced), 史实(shijitsu), the current COM diagnostic is:

```powershell
python -S _diag_com_war_current_codex.py
```

Run from `rom_free_csv_runtime`, this 36-month shared COM world records
`_decide_war` calls `648`, actions `alliance=6`, `pass=638`, and
`war_launch=4`. It also records resolver results `4:11`, `5:5`, `6:11`,
`8:4`, `12:4`, `21:9`, `26:7`, `28:7`, `32:6`, `33:4`, and `255:35`,
plus first/last/unique values for `force+0x09` and
`force+0x08`; multiple forces change one or both slots during runtime, matching
the modeled `0x0800FF0C` target-planning layer rather than a scenario-load-only
slot.

The current full comparison command is:

```powershell
python -S strategy_comparison.py --out-dir strategy_reports_focus --scenario 0 --difficulty advanced --history-mode shijitsu --max-months 420 --progress-months 0
```

`strategy_reports_focus/summary.md` currently contains 36 runs across the 18
scenario-0 rulers. In that matrix, `com_builtin` runs one shared COM world and
writes 18 ruler reports; every tagged ruler times out at 420 months, with
average battle count `48.0` and average action count `21051.0`. The external
`player_fast_unify` strategy also has no player-ruler unifications in this
advanced/shijitsu matrix; it records 16 timeouts, average month `411.4`,
average battle count `40.6`, and average action count `756.1`.

## Difficulty

The runner records `normal` and `advanced` through
`GameState.gba_snapshot_summary_difficulty` (0 for normal, 2 for advanced).

The difficulty byte biases the annual economic and training settlement in
`TurnManager._annual_economy`. Each year `_difficulty_settlement_factors`
returns an `(economy_percent, training_bonus)` pair per force: player forces
(those in `player_force_ids`) keep `100 - level * 12` percent of harvest gold
and population growth, while every other (COM) force gets `100 + level * 25`
percent plus a `+level` training increase. At `level = 0` (normal) the factors
are the identity `(100, 0)`, so normal settlement is byte-identical to the
ungraded path and the change adds no RNG draws. At `level = 2` (advanced) the
player keeps 76 percent of economic settlement while COM forces get 150 percent
and `+2` annual training. In `com_builtin` runs every force is COM, so the whole
world is buffed equally; in `player_fast_unify` runs only the selected ruler is
handicapped against a buffed COM world. The external player strategy responds by
opening its pressure and breakthrough windows earlier on advanced.

Use `--difficulty both` to emit reports for both recorded difficulty values.

## History mode (史实 / 假想)

`--history-mode {shijitsu,kasou,both}` toggles `GameState.gba_scenario_history_mode`
(0 for 史实/shijitsu, 1 for 假想/kasou; default shijitsu). The toggle also maps
to `0x02013500 bit 0x10` and runs the GBA `0x0808937C` scenario random setup.
`shijitsu` clears that bit and leaves `0x0201BA70/0x0201BB07/0x0201BB17` as
identity tables. `kasou` sets the bit, consumes ROM RNG through the traced setup
order, shuffles those three work tables, randomizes directed force relations,
assigns random COM attack slots, and applies the modeled profile/runtime bitfield
writes to the full runtime/profile raw banks, except for officer kind `7`, which
uses the ROM skip branch and leaves that officer's random-field records untouched.
The setup path now uses the decoded runtime-A helpers for the exact low-level raw
effects that are closed: `0x08006DFC` writes the officer lane byte at runtime-A
`+0x09`, and the `0x08006880/0x080068A4/0x08006854` family reads, writes, and
clears the runtime-A `+0x00` next-officer halfword. The decoded flag helpers also
cover `0x08007AF4/0x08007B34/0x08007B58` over runtime-B `+0x08`, plus the
`0x08007B9C -> 0x080079CC` test of runtime-A `+0x10 bit 0x0100`. The slot-chain
remove wrappers `0x08009AF8/0x08009B8C` execute through `0x080093C8`, splicing
the target officer out of city `+0x04/+0x06`, clearing target runtime-A `+0x00`,
and setting target runtime-B `+0x08 bit 0x0400`. The matching insert wrappers
`0x08009B28/0x08009BBC` execute through `0x080092FC`, using the explicit
`0x08009040` branch result to choose head or tail insertion, clearing target
runtime-B `+0x08 bit 0x0400`, and applying the wrapper-specific runtime-A
`+0x10`, lane, and owner-byte writes. The scenario-random setup path carries
city-runtime and officer runtime-B raw table mirrors before randomization. In
`kasou`, kind `5` officers execute the ROM `0x08006DC8 -> 0x08009AF8 ->
0x08009B28` branch, and kind `6` officers execute `0x08006DC8 -> 0x08009B8C ->
0x08009BBC -> 0x08006DFC`; `0x08009040` is evaluated from the runtime-A owner
byte and force raw `+0x00` head-officer word. Updated city/runtime-B raw mirrors
are committed back to `GameState`, and materialized cities/officers are hydrated
from the raw tables.
Officers currently materialized in Python are hydrated from those raw banks;
unmaterialized officer rows remain preserved as raw records.

The decoded GBA profile/runtime surfaces currently used by scenario loading do
not expose a ROM-backed lifespan field. Real scenario materialization therefore
leaves `birth_year` and `death_year` unset instead of synthesizing dates from the
scenario year. `TurnManager` still supports scheduled deaths when decoded data or
an explicit test fixture supplies a nonzero `death_year`; `kasou` disables that
scheduled-death gate and keeps only natural age and sickness mortality.

`kasou` changes the starting hidden tables, relation field, COM attack slots, and
the scheduled-death gate for explicit lifespan data, so report comparisons should
treat it as a distinct world setup. The external strategy is not separately tuned
per history mode; the toggle changes world mechanics and the strategy adapts
through its existing logic.

Use `--history-mode both` to emit reports for both recorded history modes. The
per-case report file names and the `summary.md` per-ruler table both carry the
history mode, and the summary's per-strategy table is grouped by
`[difficulty/history_mode]`.

## Commands

List all scenario/ruler cases:

```powershell
python -S strategy_comparison.py --list-cases
```

Run a single sample:

```powershell
python -S strategy_comparison.py --scenario 5 --force 0 --out-dir strategy_reports_sample --max-months 420
```

Run the full normal-difficulty matrix:

```powershell
python -S strategy_comparison.py --out-dir strategy_reports --max-months 420 --resume
```

Run both recorded difficulty values:

```powershell
python -S strategy_comparison.py --out-dir strategy_reports_both --difficulty both --max-months 420 --resume
```

Run the full difficulty x history-mode matrix:

```powershell
python -S strategy_comparison.py --out-dir strategy_reports_full --difficulty both --history-mode both --max-months 420 --resume
```

Each per-case Markdown and JSON file name includes the scenario id, scenario
name, force id, ruler name, strategy, and difficulty. `summary.md` and
`summary.json` aggregate win rate, timeout rate, average months, battles, and
actions by strategy, then list paired results per ruler with win/loss, months,
battle counts, and final self-city counts.

For the external player strategy, a selected ruler that loses all cities ends
that case immediately as a loss. It is not counted as a max-month timeout.
