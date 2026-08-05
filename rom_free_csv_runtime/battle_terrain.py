"""GBA battle terrain and environment helpers for Sangokushi IV.

This file is a strict, narrow companion to the GBA `戦争` prebattle shell.  It
models confirmed local-war data surfaces without claiming that the whole battle
engine is already byte-perfect.

Confirmed anchors implemented here:
- terrain-grid loader family: `0x08047140 -> 0x08046F24`
- terrain layers: raw `0x0200F960`, low `0x0200F648`, high `0x0200F884`
- low-layer accessor: `terrain_lo[y*20+x] & 0x0F`
- terrain cost table at `0x081E3648`, where cost `0x00FF` means blocked
- raw layer marker probes for `0x0A` / `0x0B`
- natural weather/wind drift threshold tables used by `0x08033100` and
  `0x080331C0`
- shared weather/wind lock-expiry helper `0x08033038(kind)`
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

GBA_BATTLE_TERRAIN_LOADER_ADDR = 0x08047140
GBA_BATTLE_TERRAIN_UNPACKER_ADDR = 0x08046F24
GBA_BATTLE_TERRAIN_RESOURCE_DECOMPRESS_ADDR = 0x080059F8
GBA_BATTLE_TERRAIN_RESOURCE_DECOMPRESS_CORE_ADDR = 0x080054C8
GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR = 0x0827E1D8
GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR = 0x084A2442
GBA_BATTLE_TERRAIN_LO_GETTER_ADDR = 0x0803EC88
GBA_BATTLE_TERRAIN_LO_LINEAR_GETTER_ADDR = 0x0803ECDE
GBA_BATTLE_TERRAIN_LO_SETTER_ADDR = 0x0803ED4C
GBA_BATTLE_TERRAIN_HI_GETTER_ADDR = 0x0803EDA0
GBA_BATTLE_RAW_MARKER_0A_PROBE_ADDR = 0x0803DEC0
GBA_BATTLE_RAW_MARKER_0B_PROBE_ADDR = 0x0803DF60
GBA_BATTLE_TERRAIN_COST_TABLE_ADDR = 0x081E3648
GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE_ADDR = 0x081E3780

GBA_BATTLE_TERRAIN_RAW_BASE = 0x0200F960
GBA_BATTLE_TERRAIN_LOW_BASE = 0x0200F648
GBA_BATTLE_TERRAIN_HIGH_BASE = 0x0200F884
GBA_BATTLE_WIDTH = 20
GBA_BATTLE_HEIGHT = 11
GBA_BATTLE_CELL_COUNT = GBA_BATTLE_WIDTH * GBA_BATTLE_HEIGHT
GBA_BATTLE_BLOCKED_COST = 0x00FF
GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT = GBA_BATTLE_CELL_COUNT
GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT = GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT * 2

GBA_BATTLE_TERRAIN_COST_TABLE: tuple[int, ...] = (
    0x00FF, 3, 4, 4, 5, 5, 3, 5,
    7, 3, 3, 5, 0x00FF, 0x00FF, 0x00FF, 4,
)
GBA_BATTLE_BLOCKED_TERRAIN_CODES: tuple[int, ...] = tuple(
    idx for idx, cost in enumerate(GBA_BATTLE_TERRAIN_COST_TABLE) if cost == GBA_BATTLE_BLOCKED_COST
)
GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE: bytes = b''.join(
    (1 if (idx // GBA_BATTLE_WIDTH == GBA_BATTLE_HEIGHT - 1 and (idx % GBA_BATTLE_WIDTH) & 1) else 0).to_bytes(2, 'little')
    for idx in range(GBA_BATTLE_DEPLOYMENT_TEMPLATE_HALFWORD_COUNT)
)

GBA_BATTLE_WEATHER_DRIFT_RUNNER_ADDR = 0x08033100
GBA_BATTLE_WIND_DRIFT_RUNNER_ADDR = 0x080331C0
GBA_BATTLE_LOCK_EXPIRY_HELPER_ADDR = 0x08033038
GBA_BATTLE_WEATHER_THRESHOLDS_ADDR = 0x081E3AF8
GBA_BATTLE_WIND_DIR_THRESHOLDS_ADDR = 0x081E3B11
GBA_BATTLE_WIND_STATE_THRESHOLDS_ADDR = 0x081E3B35
GBA_BATTLE_WEATHER_LOCK_BIT = 0x0040
GBA_BATTLE_WIND_LOCK_BIT = 0x0080

GBA_BATTLE_WEATHER_THRESHOLDS: tuple[tuple[int, ...], ...] = (
    (7, 9, 10, 0, 0),
    (4, 8, 9, 10, 0),
    (0, 3, 6, 9, 10),
    (0, 1, 3, 7, 10),
    (0, 0, 2, 7, 10),
)
GBA_BATTLE_WIND_DIR_THRESHOLDS: tuple[tuple[int, ...], ...] = (
    (4, 7, 0, 0, 0, 10),
    (3, 7, 10, 0, 0, 0),
    (0, 3, 7, 10, 0, 0),
    (0, 0, 3, 7, 10, 0),
    (0, 0, 0, 3, 7, 10),
    (3, 0, 0, 0, 6, 10),
)
GBA_BATTLE_WIND_STATE_THRESHOLDS: tuple[tuple[int, ...], ...] = (
    (5, 8, 10),
    (5, 10, 0),
    (6, 8, 10),
)

GBA_BATTLE_WEATHER_NAMES: tuple[str, ...] = ('晴', '曇', '雨雲', '雨', '豪雨')
GBA_BATTLE_WIND_DIR_NAMES: tuple[str, ...] = ('上', '右上', '右下', '下', '左下', '左上')
GBA_BATTLE_WIND_STATE_NAMES: tuple[str, ...] = ('弱', '強', '無風')


@dataclass(frozen=True)
class GbaBattleTerrainSummary:
    low_palette: tuple[int, ...]
    high_palette: tuple[int, ...]
    raw_palette: tuple[int, ...]
    blocked_count: int
    marker_0a_count: int
    marker_0b_count: int
    width: int = GBA_BATTLE_WIDTH
    height: int = GBA_BATTLE_HEIGHT
    cell_count: int = GBA_BATTLE_CELL_COUNT
    cost_table_addr: int = GBA_BATTLE_TERRAIN_COST_TABLE_ADDR


@dataclass(frozen=True)
class GbaBattleEnvironmentDrift:
    kind: str
    old_value: int | tuple[int, int]
    new_value: int | tuple[int, int]
    roll: int | tuple[int, int]
    changed: bool
    locked: bool = False
    lock_expiry_pending: bool = False
    runner_addr: int = 0
    threshold_table_addr: int = 0
    lock_expired: bool = False
    expiry_chance: int = 0
    expiry_roll: int = -1
    lock_expiry: dict[str, Any] | None = None


def _layer_bytes(layer: bytes | bytearray | memoryview | Sequence[int] | None, fill: int = 0) -> bytes:
    if layer is None:
        return bytes([fill & 0xFF]) * GBA_BATTLE_CELL_COUNT
    if isinstance(layer, (bytes, bytearray, memoryview)):
        raw = bytes(layer)
    else:
        raw = bytes((int(v) & 0xFF) for v in layer)
    if len(raw) < GBA_BATTLE_CELL_COUNT:
        raw += bytes([fill & 0xFF]) * (GBA_BATTLE_CELL_COUNT - len(raw))
    return raw[:GBA_BATTLE_CELL_COUNT]


def gba_battle_cell_index(x: int, y: int) -> int:
    x_i, y_i = int(x), int(y)
    if not (0 <= x_i < GBA_BATTLE_WIDTH and 0 <= y_i < GBA_BATTLE_HEIGHT):
        raise ValueError(f'GBA battle cell out of range: ({x_i}, {y_i})')
    return y_i * GBA_BATTLE_WIDTH + x_i


def gba_battle_low_code_at(low_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> int:
    """Exact `0x0803EC88(x, y)` surface: low-layer nibble lookup."""
    raw = _layer_bytes(low_layer)
    return int(raw[gba_battle_cell_index(x, y)]) & 0x0F


def gba_battle_low_code_by_index(low_layer: bytes | bytearray | memoryview | Sequence[int], index: int) -> int:
    """Exact `0x0803ECDE(index)` surface."""
    idx = int(index)
    if not 0 <= idx < GBA_BATTLE_CELL_COUNT:
        raise ValueError(f'GBA battle cell index out of range: {idx}')
    raw = _layer_bytes(low_layer)
    return int(raw[idx]) & 0x0F


def gba_battle_set_low_code(low_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int, value: int) -> bytes:
    """Full-byte write shell for `0x0803ED4C(x, y, value)`."""
    raw = bytearray(_layer_bytes(low_layer))
    raw[gba_battle_cell_index(x, y)] = int(value) & 0xFF
    return bytes(raw)


def gba_battle_high_code_at(high_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> int:
    """Exact `0x0803EDA0(x, y)` surface."""
    raw = _layer_bytes(high_layer)
    return int(raw[gba_battle_cell_index(x, y)]) & 0xFF


def gba_battle_raw_code_at(raw_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> int:
    raw = _layer_bytes(raw_layer)
    return int(raw[gba_battle_cell_index(x, y)]) & 0xFF


def gba_battle_raw_marker_0a(raw_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> bool:
    return gba_battle_raw_code_at(raw_layer, x, y) == 0x0A


def gba_battle_raw_marker_0b(raw_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> bool:
    return gba_battle_raw_code_at(raw_layer, x, y) == 0x0B


def gba_battle_terrain_cost_for_code(code: int) -> int:
    return GBA_BATTLE_TERRAIN_COST_TABLE[int(code) & 0x0F]


def gba_battle_cell_cost(low_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> int:
    return gba_battle_terrain_cost_for_code(gba_battle_low_code_at(low_layer, x, y))


def gba_battle_cell_blocked(low_layer: bytes | bytearray | memoryview | Sequence[int], x: int, y: int) -> bool:
    return gba_battle_cell_cost(low_layer, x, y) == GBA_BATTLE_BLOCKED_COST


def gba_battle_route_score_core(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    *,
    mobility_ceiling: int | None = None,
    infantry_or_siege_ok: bool = True,
    fire_bitmap_blocked: bool = False,
) -> dict[str, Any]:
    """Terrain/fire subset of `0x0802E420(x, y)`.

    This helper only scores terrain and fire-blocking.  Occupant checks and
    battle-route expansion are handled by the movement layer before a unit is
    moved.
    """
    code = gba_battle_low_code_at(low_layer, x, y)
    base_cost = gba_battle_terrain_cost_for_code(code)
    rejected = False
    reasons: list[str] = []
    if base_cost == GBA_BATTLE_BLOCKED_COST:
        rejected = True
        reasons.append('blocked_cost_0x00FF')
    if mobility_ceiling is not None and base_cost > int(mobility_ceiling):
        rejected = True
        reasons.append('base_cost_gt_mobility_ceiling')
    if not bool(infantry_or_siege_ok) and code in (0x05, 0x0A, 0x0F):
        rejected = True
        reasons.append('non_cavalry_non_siege_forbidden_terrain_05_0A_0F')
    if bool(fire_bitmap_blocked):
        rejected = True
        reasons.append('battle_cell_bitmap_blocked')
    return {
        'helper_addr': 0x0802E420,
        'cost_table_addr': GBA_BATTLE_TERRAIN_COST_TABLE_ADDR,
        'x': int(x),
        'y': int(y),
        'index': gba_battle_cell_index(x, y),
        'terrain_lo': code,
        'base_cost': base_cost,
        'rejected': rejected,
        'reject_reasons': tuple(reasons),
        'occupancy_penalty_pending': False,
        'siege_projection_pending': False,
    }


def gba_battle_hex_distance(ax: int, ay: int, bx: int, by: int) -> int:
    """Exact distance formula shape from `0x0802CA2C`."""
    ax_i, ay_i, bx_i, by_i = int(ax), int(ay), int(bx), int(by)
    dx = abs(ax_i - bx_i)
    dy = abs(ay_i - by_i)
    if ((ax_i & 1) != 0 and ay_i < by_i) or ((ax_i & 1) == 0 and ay_i > by_i):
        diag = (dx + 1) // 2
    else:
        diag = dx // 2
    return dx + max(0, dy - diag)


def gba_battle_terrain_summary(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    *,
    raw_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
    high_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
) -> GbaBattleTerrainSummary:
    low = _layer_bytes(low_layer)
    raw = _layer_bytes(raw_layer)
    high = _layer_bytes(high_layer)
    low_codes = tuple(int(b) & 0x0F for b in low)
    return GbaBattleTerrainSummary(
        low_palette=tuple(sorted(set(low_codes))),
        high_palette=tuple(sorted(set(int(b) & 0xFF for b in high))),
        raw_palette=tuple(sorted(set(int(b) & 0xFF for b in raw))),
        blocked_count=sum(1 for code in low_codes if gba_battle_terrain_cost_for_code(code) == GBA_BATTLE_BLOCKED_COST),
        marker_0a_count=sum(1 for b in raw if (int(b) & 0xFF) == 0x0A),
        marker_0b_count=sum(1 for b in raw if (int(b) & 0xFF) == 0x0B),
    )


def gba_battle_cost_grid(low_layer: bytes | bytearray | memoryview | Sequence[int]) -> tuple[tuple[int, ...], ...]:
    low = _layer_bytes(low_layer)
    rows: list[tuple[int, ...]] = []
    for y in range(GBA_BATTLE_HEIGHT):
        row = []
        for x in range(GBA_BATTLE_WIDTH):
            row.append(gba_battle_terrain_cost_for_code(int(low[y * GBA_BATTLE_WIDTH + x]) & 0x0F))
        rows.append(tuple(row))
    return tuple(rows)


def gba_battle_render_cost_map(low_layer: bytes | bytearray | memoryview | Sequence[int]) -> list[str]:
    lines: list[str] = []
    for row in gba_battle_cost_grid(low_layer):
        lines.append(' '.join('##' if cost == GBA_BATTLE_BLOCKED_COST else f'{cost:02d}' for cost in row))
    return lines


def gba_battle_apply_layers_to_state(
    battle_state: Any,
    *,
    raw_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
    low_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
    high_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
    map_class: int = 0,
    mode_flag: int = 0,
) -> Any:
    raw = _layer_bytes(raw_layer)
    low = _layer_bytes(low_layer)
    high = _layer_bytes(high_layer)
    setattr(battle_state, 'terrain_raw_layer', raw)
    setattr(battle_state, 'terrain_low_layer', low)
    setattr(battle_state, 'terrain_high_layer', high)
    setattr(battle_state, 'terrain_map_class', int(map_class))
    setattr(battle_state, 'terrain_mode_flag', int(mode_flag))
    setattr(battle_state, 'fixed_deployment_template', GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE)
    setattr(battle_state, 'terrain', [[int(low[y * GBA_BATTLE_WIDTH + x]) & 0x0F for x in range(GBA_BATTLE_WIDTH)] for y in range(GBA_BATTLE_HEIGHT)])
    return battle_state


def _rand_n(rng: Any, n: int) -> int:
    if rng is None:
        raise ValueError('rng is required for battle weather/wind drift')
    n_i = max(1, int(n))
    if hasattr(rng, 'rand'):
        return int(rng.rand(n_i)) % n_i
    if hasattr(rng, 'randrange'):
        return int(rng.randrange(n_i)) % n_i
    if hasattr(rng, 'randint'):
        return int(rng.randint(0, n_i - 1)) % n_i
    raise TypeError('rng must expose rand(n), randrange(n), or randint(a,b)')


def _threshold_pick(roll: int, thresholds: Sequence[int], default: int) -> int:
    for idx, value in enumerate(thresholds):
        if int(roll) < int(value):
            return idx
    return int(default)


def _percent_gate(rng: Any, chance: int) -> tuple[bool, int]:
    """Exact `0x08071468(chance)` shape: rand100() < chance.

    The native lock-expiry helper passes `min(100, counter)` into this gate.
    We keep the roll visible so verifier/emulator-diff tests can check the
    consumed random value when a deterministic RNG stub is supplied.
    """
    chance_i = max(0, min(100, int(chance)))
    if hasattr(rng, 'prob'):
        return bool(rng.prob(chance_i)), -1
    roll = _rand_n(rng, 100)
    return roll < chance_i, int(roll)


def gba_battle_sync_lock_flags(battle_state: Any) -> int:
    """Synchronize `current_city_work[0x12]` lock bits from high-level booleans."""
    flags = int(getattr(battle_state, 'battle_environment_flags_0200f3ec_12', getattr(battle_state, 'gba_battle_status_flags_0200f3ec12', 0))) & 0xFFFF
    flags &= ~(GBA_BATTLE_WEATHER_LOCK_BIT | GBA_BATTLE_WIND_LOCK_BIT)
    if bool(getattr(battle_state, 'weather_locked', False)):
        flags |= GBA_BATTLE_WEATHER_LOCK_BIT
    if bool(getattr(battle_state, 'wind_locked', False)):
        flags |= GBA_BATTLE_WIND_LOCK_BIT
    setattr(battle_state, 'battle_environment_flags_0200f3ec_12', flags)
    setattr(battle_state, 'gba_battle_status_flags_0200f3ec12', flags)
    return flags


def _set_lock_counter(battle_state: Any, *, wind: bool, value: int) -> None:
    value_i = int(value) & 0xFF
    if wind:
        setattr(battle_state, 'wind_lock_counter_0200f3fb', value_i)
        setattr(battle_state, 'gba_wind_lock_counter_0200f3ec0f', value_i)
        setattr(battle_state, 'wind_lock_turns', value_i)
    else:
        setattr(battle_state, 'weather_lock_counter_0200f3fa', value_i)
        setattr(battle_state, 'gba_weather_lock_counter_0200f3ec0e', value_i)
        setattr(battle_state, 'weather_lock_turns', value_i)


def _get_lock_counter(battle_state: Any, *, wind: bool) -> int:
    if wind:
        return int(getattr(battle_state, 'wind_lock_counter_0200f3fb', getattr(battle_state, 'gba_wind_lock_counter_0200f3ec0f', getattr(battle_state, 'wind_lock_turns', 0)))) & 0xFF
    return int(getattr(battle_state, 'weather_lock_counter_0200f3fa', getattr(battle_state, 'gba_weather_lock_counter_0200f3ec0e', getattr(battle_state, 'weather_lock_turns', 0)))) & 0xFF


def gba_battle_lock_expiry_helper(battle_state: Any, kind: int, rng: Any) -> dict[str, Any]:
    """Exact shared `0x08033038(kind)` weather/wind lock-expiry helper.

    Native flow:
    - `kind == 0` uses `0x0200F3FA` and bit `0x0040` (weather lock).
    - `kind != 0` uses `0x0200F3FB` and bit `0x0080` (wind lock).
    - Increment the selected counter as a byte.
    - `chance = min(100, counter)` through `0x0806AC84`.
    - Expire when `0x08071468(chance)` succeeds.
    - On expiry clear the selected lock bit and reset that counter to zero.
    """
    wind = int(kind) != 0
    locked_attr = 'wind_locked' if wind else 'weather_locked'
    bit = GBA_BATTLE_WIND_LOCK_BIT if wind else GBA_BATTLE_WEATHER_LOCK_BIT
    counter_addr = 0x0200F3FB if wind else 0x0200F3FA
    if battle_state is None:
        return {'success': False, 'kind': int(kind), 'reason': 'battle_state_missing', 'helper_addr': GBA_BATTLE_LOCK_EXPIRY_HELPER_ADDR}
    if not bool(getattr(battle_state, locked_attr, False)):
        gba_battle_sync_lock_flags(battle_state)
        return {
            'success': True,
            'kind': int(kind),
            'family': 'wind' if wind else 'weather',
            'helper_addr': GBA_BATTLE_LOCK_EXPIRY_HELPER_ADDR,
            'counter_addr': counter_addr,
            'lock_bit': bit,
            'locked_before': False,
            'counter_before': _get_lock_counter(battle_state, wind=wind),
            'counter_after': _get_lock_counter(battle_state, wind=wind),
            'chance': 0,
            'roll': -1,
            'expired': False,
            'return_value': 1,
            'flags_0200f3ec_12': gba_battle_sync_lock_flags(battle_state),
            'native_lock_expiry_formula_pending': False,
        }
    before = _get_lock_counter(battle_state, wind=wind)
    counter = (before + 1) & 0xFF
    _set_lock_counter(battle_state, wind=wind, value=counter)
    chance = min(100, counter)
    expired, roll = _percent_gate(rng, chance)
    if expired:
        setattr(battle_state, locked_attr, False)
        _set_lock_counter(battle_state, wind=wind, value=0)
    flags = gba_battle_sync_lock_flags(battle_state)
    return {
        'success': True,
        'kind': int(kind),
        'family': 'wind' if wind else 'weather',
        'helper_addr': GBA_BATTLE_LOCK_EXPIRY_HELPER_ADDR,
        'counter_addr': counter_addr,
        'lock_bit': bit,
        'locked_before': True,
        'locked_after': bool(getattr(battle_state, locked_attr, False)),
        'counter_before': before,
        'counter_incremented': counter,
        'counter_after': _get_lock_counter(battle_state, wind=wind),
        'chance': chance,
        'roll': roll,
        'expired': bool(expired),
        'return_value': 1 if expired else 0,
        'flags_0200f3ec_12': flags,
        'native_lock_expiry_formula_pending': False,
    }


def gba_battle_lock_expiry(battle_state: Any, kind: int, rng: Any) -> dict[str, int | bool | str]:
    """Exact `0x08033038(kind)` weather/wind lock-expiry probability surface.

    The selected counter is incremented, clamped to a 0..100 percent chance,
    and tested with `rand(100)`.  On success the corresponding lock is cleared
    and the counter is reset to zero; the caller then proceeds into natural
    weather or wind drift.
    """
    kind_i = 1 if int(kind) else 0
    if kind_i == 0:
        before = int(getattr(battle_state, 'weather_lock_turns', 0)) & 0xFF
        after = (before + 1) & 0xFF
        setattr(battle_state, 'weather_lock_turns', after)
        setattr(battle_state, 'weather_lock_counter_0200f3fa', after)
        setattr(battle_state, 'gba_weather_lock_counter_0200f3ec0e', after)
    else:
        before = int(getattr(battle_state, 'wind_lock_turns', 0)) & 0xFF
        after = (before + 1) & 0xFF
        setattr(battle_state, 'wind_lock_turns', after)
        setattr(battle_state, 'wind_lock_counter_0200f3fb', after)
        setattr(battle_state, 'gba_wind_lock_counter_0200f3ec0f', after)
    chance = min(after, 100)
    roll = _rand_n(rng, 100)
    expired = bool(roll < chance)
    if expired:
        if kind_i == 0:
            setattr(battle_state, 'weather_locked', False)
            setattr(battle_state, 'weather_lock_turns', 0)
            setattr(battle_state, 'weather_lock_counter_0200f3fa', 0)
            setattr(battle_state, 'gba_weather_lock_counter_0200f3ec0e', 0)
        else:
            setattr(battle_state, 'wind_locked', False)
            setattr(battle_state, 'wind_lock_turns', 0)
            setattr(battle_state, 'wind_lock_counter_0200f3fb', 0)
            setattr(battle_state, 'gba_wind_lock_counter_0200f3ec0f', 0)
    return {
        'kind': kind_i,
        'counter_before': before,
        'counter_after': 0 if expired else after,
        'chance': chance,
        'roll': roll,
        'expired': expired,
        'lock_expiry_addr': GBA_BATTLE_LOCK_EXPIRY_HELPER_ADDR,
    }


def gba_battle_weather_drift(battle_state: Any, rng: Any) -> GbaBattleEnvironmentDrift:
    old = max(0, min(4, int(getattr(battle_state, 'weather', 0))))
    expiry: dict[str, Any] | None = None
    if bool(getattr(battle_state, 'weather_locked', False)):
        expiry = gba_battle_lock_expiry_helper(battle_state, 0, rng)
        if not bool(expiry.get('expired', False)):
            return GbaBattleEnvironmentDrift(
                'weather', old, old, -1, False, True, False,
                GBA_BATTLE_WEATHER_DRIFT_RUNNER_ADDR, GBA_BATTLE_WEATHER_THRESHOLDS_ADDR,
                False, int(expiry.get('chance', 0)), int(expiry.get('roll', -1)), expiry,
            )
    roll = _rand_n(rng, 10)
    new = _threshold_pick(roll, GBA_BATTLE_WEATHER_THRESHOLDS[old], old)
    setattr(battle_state, 'weather', new)
    gba_battle_sync_lock_flags(battle_state)
    return GbaBattleEnvironmentDrift(
        'weather', old, new, roll, old != new, False, False,
        GBA_BATTLE_WEATHER_DRIFT_RUNNER_ADDR, GBA_BATTLE_WEATHER_THRESHOLDS_ADDR,
        bool(expiry and expiry.get('expired', False)),
        int(expiry.get('chance', 0)) if expiry else 0,
        int(expiry.get('roll', -1)) if expiry else -1,
        expiry,
    )


def gba_battle_wind_drift(battle_state: Any, rng: Any) -> GbaBattleEnvironmentDrift:
    old_state = max(0, min(2, int(getattr(battle_state, 'wind_state', 2))))
    old_dir = max(0, min(5, int(getattr(battle_state, 'wind_direction', 0))))
    expiry: dict[str, Any] | None = None
    if bool(getattr(battle_state, 'wind_locked', False)):
        expiry = gba_battle_lock_expiry_helper(battle_state, 1, rng)
        if not bool(expiry.get('expired', False)):
            return GbaBattleEnvironmentDrift(
                'wind', (old_state, old_dir), (old_state, old_dir), (-1, -1), False, True, False,
                GBA_BATTLE_WIND_DRIFT_RUNNER_ADDR, GBA_BATTLE_WIND_STATE_THRESHOLDS_ADDR,
                False, int(expiry.get('chance', 0)), int(expiry.get('roll', -1)), expiry,
            )
    state_roll = _rand_n(rng, 10)
    new_state = _threshold_pick(state_roll, GBA_BATTLE_WIND_STATE_THRESHOLDS[old_state], old_state)
    if new_state == 2:
        dir_roll = _rand_n(rng, 6)
        new_dir = dir_roll
    else:
        dir_roll = _rand_n(rng, 10)
        new_dir = _threshold_pick(dir_roll, GBA_BATTLE_WIND_DIR_THRESHOLDS[old_dir], old_dir)
    setattr(battle_state, 'wind_state', new_state)
    setattr(battle_state, 'wind_direction', new_dir)
    gba_battle_sync_lock_flags(battle_state)
    return GbaBattleEnvironmentDrift(
        'wind', (old_state, old_dir), (new_state, new_dir), (state_roll, dir_roll), old_state != new_state or old_dir != new_dir, False, False,
        GBA_BATTLE_WIND_DRIFT_RUNNER_ADDR, GBA_BATTLE_WIND_STATE_THRESHOLDS_ADDR,
        bool(expiry and expiry.get('expired', False)),
        int(expiry.get('chance', 0)) if expiry else 0,
        int(expiry.get('roll', -1)) if expiry else -1,
        expiry,
    )


def gba_battle_terrain_runtime_surface() -> dict[str, Any]:
    return {
        'terrain_loader_addr': GBA_BATTLE_TERRAIN_LOADER_ADDR,
        'terrain_unpacker_addr': GBA_BATTLE_TERRAIN_UNPACKER_ADDR,
        'terrain_resource_decompress_addr': GBA_BATTLE_TERRAIN_RESOURCE_DECOMPRESS_ADDR,
        'terrain_resource_decompress_core_addr': GBA_BATTLE_TERRAIN_RESOURCE_DECOMPRESS_CORE_ADDR,
        'terrain_resource_table_addr': GBA_BATTLE_TERRAIN_RESOURCE_TABLE_ADDR,
        'terrain_resource_blob_addr': GBA_BATTLE_TERRAIN_RESOURCE_BLOB_ADDR,
        'raw_layer_base': GBA_BATTLE_TERRAIN_RAW_BASE,
        'low_layer_base': GBA_BATTLE_TERRAIN_LOW_BASE,
        'high_layer_base': GBA_BATTLE_TERRAIN_HIGH_BASE,
        'terrain_cost_table_addr': GBA_BATTLE_TERRAIN_COST_TABLE_ADDR,
        'terrain_cost_table': GBA_BATTLE_TERRAIN_COST_TABLE,
        'blocked_codes': GBA_BATTLE_BLOCKED_TERRAIN_CODES,
        'fixed_deployment_template_addr': GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE_ADDR,
        'fixed_deployment_template_len': len(GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE),
        'weather_drift_runner_addr': GBA_BATTLE_WEATHER_DRIFT_RUNNER_ADDR,
        'wind_drift_runner_addr': GBA_BATTLE_WIND_DRIFT_RUNNER_ADDR,
        'weather_thresholds_addr': GBA_BATTLE_WEATHER_THRESHOLDS_ADDR,
        'wind_state_thresholds_addr': GBA_BATTLE_WIND_STATE_THRESHOLDS_ADDR,
        'wind_dir_thresholds_addr': GBA_BATTLE_WIND_DIR_THRESHOLDS_ADDR,
        'route_score_grid_base': 0x0200F03C,
        'route_builder_addr': 0x0802E7E4,
        'route_core_addr': 0x0802E420,
        'reverse_path_addr': 0x0802F9A4,
        'lock_expiry_helper_addr': GBA_BATTLE_LOCK_EXPIRY_HELPER_ADDR,
        'weather_lock_bit': GBA_BATTLE_WEATHER_LOCK_BIT,
        'wind_lock_bit': GBA_BATTLE_WIND_LOCK_BIT,
        'native_lock_expiry_formula_pending': False,
        'native_route_expansion_pending': False,
        'native_route_contact_execution_pending': False,
        'route_contact_execution_integrated_by_move_chain': True,
        'native_terrain_decompressor_pending': False,
    }


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('gba_battle_') or name.startswith('GbaBattle')]
