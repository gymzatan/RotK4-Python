"""GBA battle route-score work helpers for Sangokushi IV.

This module models the confirmed local-war route-score work surface around
``0x0200F03C`` without pretending that the whole GBA battle state machine has
been ported.  The implemented parts are deliberately byte-shaped:

- ``0x0803F660`` / ``0x0803F7B8`` parity-aware 20x11 hex projection.
- ``0x0802E420`` per-cell route score core, including terrain rejects,
  mobility ceiling, fire/cell bitmap, same-side and opposite-side occupant
  penalties, and the documented ``0xFFFA`` / ``0xFFFF`` sentinels.
- ``0x0802E7E4`` scored flood-fill shell over ``0x0200F03C``.
- ``0x0802F9A4`` reverse-path direction-buffer shell over ``0x0200F3C4``.

v77 promotes the remaining route-work geometry surfaces that were still only
reported as pending in older builds: siege projected-neighbor geometry,
current-turn enemy-neighbor counting, and the special route target/gate maps are
now computed by explicit helpers.  Contact execution remains integrated by the
selected-move chain, while animation/presenter runners remain separate UI
surfaces.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Sequence

try:  # package layout
    from .gba_battle_terrain import (
        GBA_BATTLE_WIDTH,
        GBA_BATTLE_HEIGHT,
        GBA_BATTLE_CELL_COUNT,
        GBA_BATTLE_TERRAIN_COST_TABLE,
        GBA_BATTLE_TERRAIN_COST_TABLE_ADDR,
        GBA_BATTLE_BLOCKED_COST,
        gba_battle_cell_index,
        gba_battle_low_code_at,
        gba_battle_terrain_cost_for_code,
    )
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from gba_battle_terrain import (  # type: ignore
        GBA_BATTLE_WIDTH,
        GBA_BATTLE_HEIGHT,
        GBA_BATTLE_CELL_COUNT,
        GBA_BATTLE_TERRAIN_COST_TABLE,
        GBA_BATTLE_TERRAIN_COST_TABLE_ADDR,
        GBA_BATTLE_BLOCKED_COST,
        gba_battle_cell_index,
        gba_battle_low_code_at,
        gba_battle_terrain_cost_for_code,
    )


# ---------------------------------------------------------------------------
# Confirmed route-work anchors
# ---------------------------------------------------------------------------

GBA_BATTLE_ROUTE_SCORE_GRID_BASE = 0x0200F03C
GBA_BATTLE_ROUTE_SCORE_GRID_COUNT = GBA_BATTLE_CELL_COUNT
GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL = 0xFFFE
GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL = 0xFFFF
GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL = 0xFFFA
GBA_BATTLE_ROUTE_SCORE_PROJECTED_SENTINEL = 0xFFFD

GBA_BATTLE_ROUTE_WORK_BASE = 0x0200F1F6
GBA_BATTLE_ROUTE_WORK_SIEGE_FLAG = 0x0200F1F6
GBA_BATTLE_ROUTE_WORK_MODE_BIT = 0x0200F1F8
GBA_BATTLE_ROUTE_WORK_SELECTED_TAG = 0x0200F1FA
GBA_BATTLE_ROUTE_WORK_MOBILITY_CEILING = 0x0200F1FC
GBA_BATTLE_ROUTE_WORK_CAVALRY_FLAG = 0x0200F1FE
GBA_BATTLE_ROUTE_WORK_BATTLE_SIDE = 0x0200F200
GBA_BATTLE_ROUTE_WORK_PROJECTED_CONTACT_FLAG = 0x0200F202
GBA_BATTLE_ROUTE_WORK_ROUTE_SCORE_BASE = 0x0200F204
GBA_BATTLE_ROUTE_WORK_PROJECTED_CONTACT_X = 0x0200F206
GBA_BATTLE_ROUTE_WORK_PROJECTED_CONTACT_Y = 0x0200F208
GBA_BATTLE_ROUTE_WORK_FRONTIER_QUEUE_0 = 0x0200F20A
GBA_BATTLE_ROUTE_WORK_FRONTIER_QUEUE_1 = 0x0200F20C
GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_BASE = 0x0200F3C4
GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE = 0x14

GBA_BATTLE_ROUTE_BUILDER_ADDR = 0x0802E7E4
GBA_BATTLE_ROUTE_CORE_ADDR = 0x0802E420
GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR = 0x0802F9A4
GBA_BATTLE_ROUTE_DIR_SHUFFLE_ADDR = 0x0802E0D4
GBA_BATTLE_ROUTE_STEP_PROJECT_ADDR = 0x0802E250
GBA_BATTLE_ROUTE_RAW_PROJECT_ADDR = 0x0803F7F0
GBA_BATTLE_ROUTE_ORDINARY_PROJECT_ADDR = 0x0803F7B8
GBA_BATTLE_ROUTE_PROJECT_CORE_ADDR = 0x0803F660
GBA_BATTLE_ROUTE_MODE1_SCORE_WRAPPER_ADDR = 0x0802E730
GBA_BATTLE_ROUTE_TARGET_ACCEPT_ADDR = 0x0802E2E4
GBA_BATTLE_ROUTE_SIEGE_PROJECTED_SCORE_ADDR = 0x0802E6D0
GBA_BATTLE_ROUTE_TARGET_NEIGHBOR_COUNT_ADDR = 0x0804D6BC
GBA_BATTLE_ROUTE_LOCAL_NEIGHBOR_SCAN_ADDR = 0x0804D368
GBA_BATTLE_ROUTE_SIDE_FROM_CLASS_ADDR = 0x0803FF80
GBA_BATTLE_ROUTE_SIEGE_SIDE_GATE_ADDR = 0x0803F050
GBA_BATTLE_ROUTE_CELL_BITMAP_PROBE_ADDR = 0x0803E930
GBA_BATTLE_ROUTE_CAPPED_PROJECTED_ADD_ADDR = 0x08071148

GBA_BATTLE_ROUTE_X_DELTA_TABLE_ADDR = 0x081E3EA8
GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE_ADDR = 0x081E3EF2
GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE_ADDR = 0x081E3F3C
GBA_BATTLE_ROUTE_X_DELTA_TABLE: tuple[int, ...] = (0, 0, 1, 1, 0, -1, -1, 0)
GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE: tuple[int, ...] = (0, -1, -1, 0, 1, 0, -1, -2)
GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE: tuple[int, ...] = (0, -1, 0, 1, 1, 1, 0, -2)
GBA_BATTLE_ROUTE_DIR_NAMES: tuple[str, ...] = ('self', '上', '右上', '右下', '下', '左下', '左上')
GBA_BATTLE_ROUTE_ORDINARY_REJECT_TERRAIN: tuple[int, ...] = (0x00, 0x0C, 0x0D)
GBA_BATTLE_ROUTE_NON_CAVALRY_FORBIDDEN_TERRAIN: tuple[int, ...] = (0x05, 0x0A, 0x0F)


@dataclass(frozen=True)
class GbaBattleRouteOccupant:
    """Minimal occupant record consumed by the route-score core."""

    officer_id: int
    side: int
    tag: int = 0
    troops: int = 0
    x: int = -1
    y: int = -1

    def as_dict(self) -> dict[str, int]:
        return {k: int(v) for k, v in asdict(self).items()}


@dataclass
class GbaBattleRouteWork:
    """High-level mirror of the confirmed ``0x0200F1F6`` route-work bytes."""

    current_selected_id: int = -1
    selected_x: int = -1
    selected_y: int = -1
    siege_projection_flag: int = 0       # 0x0200F1F6
    mode_bit: int = 0                    # 0x0200F1F8 == mode & 1
    selected_unit_tag: int = 0           # 0x0200F1FA
    mobility_ceiling: int = 0xFF         # 0x0200F1FC
    cavalry_flag: int = 1                # 0x0200F1FE
    battle_side: int = 0                 # 0x0200F200
    projected_contact_flag: int = 0      # 0x0200F202
    route_score_base: int = 0            # 0x0200F204
    projected_contact_x: int = -1        # 0x0200F206
    projected_contact_y: int = -1        # 0x0200F208
    move_budget: int = 0
    native_siege_projection_pending: bool = False
    native_enemy_neighbor_count_pending: bool = False
    native_special_gate_map_pending: bool = False

    def clone_with(self, **updates: int | bool) -> 'GbaBattleRouteWork':
        data = asdict(self)
        data.update(updates)
        return GbaBattleRouteWork(**data)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.update({
            'work_base': GBA_BATTLE_ROUTE_WORK_BASE,
            'score_grid_base': GBA_BATTLE_ROUTE_SCORE_GRID_BASE,
            'reverse_dir_buffer_base': GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_BASE,
            'route_builder_addr': GBA_BATTLE_ROUTE_BUILDER_ADDR,
            'route_core_addr': GBA_BATTLE_ROUTE_CORE_ADDR,
        })
        return data


@dataclass(frozen=True)
class GbaBattleRouteCellScore:
    x: int
    y: int
    index: int
    terrain_lo: int
    base_cost: int
    score: int
    rejected: bool
    reject_reasons: tuple[str, ...] = field(default_factory=tuple)
    occupant_id: int = -1
    occupant_side: int = -1
    occupant_relation: str = 'empty'
    occupant_penalty: int = 0
    late_tail_bonus: int = 0
    accepted_reachable_sentinel: bool = False
    route_core_addr: int = GBA_BATTLE_ROUTE_CORE_ADDR
    cost_table_addr: int = GBA_BATTLE_TERRAIN_COST_TABLE_ADDR

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['reject_reasons'] = tuple(self.reject_reasons)
        return data


@dataclass(frozen=True)
class GbaBattleRouteBuildResult:
    seed_x: int
    seed_y: int
    mode: int
    move_budget: int
    score_grid: tuple[int, ...]
    reached_count: int
    blocked_count: int
    frontier_history: tuple[tuple[int, int, int], ...]
    work: dict[str, Any]
    builder_addr: int = GBA_BATTLE_ROUTE_BUILDER_ADDR
    score_grid_base: int = GBA_BATTLE_ROUTE_SCORE_GRID_BASE
    native_contact_execution_pending: bool = False
    native_special_gate_map_pending: bool = False
    native_siege_projection_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            'seed_x': self.seed_x,
            'seed_y': self.seed_y,
            'mode': self.mode,
            'move_budget': self.move_budget,
            'score_grid': tuple(int(v) for v in self.score_grid),
            'reached_count': self.reached_count,
            'blocked_count': self.blocked_count,
            'frontier_history': tuple(tuple(int(x) for x in row) for row in self.frontier_history),
            'work': dict(self.work),
            'builder_addr': self.builder_addr,
            'score_grid_base': self.score_grid_base,
            'native_contact_execution_pending': self.native_contact_execution_pending,
            'native_special_gate_map_pending': self.native_special_gate_map_pending,
            'native_siege_projection_pending': self.native_siege_projection_pending,
        }


@dataclass(frozen=True)
class GbaBattleReversePathResult:
    target_x: int
    target_y: int
    current_x: int
    current_y: int
    step_index: int
    reverse_dir_buffer: tuple[int, ...]
    path_cells: tuple[tuple[int, int], ...]
    reverse_path_addr: int = GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR
    reverse_dir_buffer_base: int = GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_BASE
    unreachable: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            'target_x': self.target_x,
            'target_y': self.target_y,
            'current_x': self.current_x,
            'current_y': self.current_y,
            'step_index': self.step_index,
            'reverse_dir_buffer': tuple(int(v) for v in self.reverse_dir_buffer),
            'path_cells': tuple(tuple(int(v) for v in xy) for xy in self.path_cells),
            'reverse_path_addr': self.reverse_path_addr,
            'reverse_dir_buffer_base': self.reverse_dir_buffer_base,
            'unreachable': self.unreachable,
        }


# ---------------------------------------------------------------------------
# Generic fixed-width / grid helpers
# ---------------------------------------------------------------------------


def _layer_bytes(layer: bytes | bytearray | memoryview | Sequence[int] | None, fill: int = 1) -> bytes:
    if layer is None:
        return bytes([fill & 0xFF]) * GBA_BATTLE_CELL_COUNT
    if isinstance(layer, (bytes, bytearray, memoryview)):
        raw = bytes(layer)
    else:
        raw = bytes((int(v) & 0xFF) for v in layer)
    if len(raw) < GBA_BATTLE_CELL_COUNT:
        raw += bytes([fill & 0xFF]) * (GBA_BATTLE_CELL_COUNT - len(raw))
    return raw[:GBA_BATTLE_CELL_COUNT]


def _score_u16(value: int) -> int:
    return max(0, int(value)) & 0xFFFF


def gba_battle_route_valid_cell(x: int, y: int) -> bool:
    x_i, y_i = int(x), int(y)
    if not (0 <= x_i < GBA_BATTLE_WIDTH and 0 <= y_i < GBA_BATTLE_HEIGHT):
        return False
    if y_i == GBA_BATTLE_HEIGHT - 1 and (x_i & 1):
        return False
    return True


def gba_battle_route_cell_index(x: int, y: int) -> int:
    if not gba_battle_route_valid_cell(x, y):
        raise ValueError(f'GBA battle route cell out of range/invalid: ({int(x)}, {int(y)})')
    return gba_battle_cell_index(x, y)


def gba_battle_route_score_grid_init(seed_x: int, seed_y: int) -> list[int]:
    grid = [GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL] * GBA_BATTLE_CELL_COUNT
    grid[gba_battle_route_cell_index(seed_x, seed_y)] = 0
    return grid


def _fire_blocked(fire_cells: set[tuple[int, int]] | set[int] | Sequence[int] | bytes | bytearray | memoryview | None, x: int, y: int) -> bool:
    if fire_cells is None:
        return False
    idx = gba_battle_cell_index(x, y)
    if isinstance(fire_cells, (bytes, bytearray, memoryview)):
        raw = bytes(fire_cells)
        byte_i = idx // 8
        bit_i = idx % 8
        return byte_i < len(raw) and bool(raw[byte_i] & (1 << bit_i))
    try:
        return (int(x), int(y)) in fire_cells or idx in fire_cells  # type: ignore[operator]
    except Exception:
        return False


def _occupant_key_variants(x: int, y: int) -> tuple[Any, ...]:
    idx = gba_battle_cell_index(x, y)
    return ((int(x), int(y)), idx, f'{int(x)},{int(y)}', str(idx))


def _coerce_occupant(raw: Any, x: int, y: int) -> GbaBattleRouteOccupant | None:
    if raw is None:
        return None
    if isinstance(raw, GbaBattleRouteOccupant):
        return raw
    if isinstance(raw, Mapping):
        return GbaBattleRouteOccupant(
            officer_id=int(raw.get('officer_id', raw.get('id', -1))),
            side=int(raw.get('side', raw.get('battle_side', -1))),
            tag=int(raw.get('tag', raw.get('unit_tag', raw.get('unit_type', 0)))),
            troops=int(raw.get('troops', raw.get('soldiers', 0))),
            x=int(raw.get('x', x)),
            y=int(raw.get('y', y)),
        )
    return GbaBattleRouteOccupant(
        officer_id=int(getattr(raw, 'id', getattr(raw, 'officer_id', -1))),
        side=int(getattr(raw, 'side', getattr(raw, 'battle_side', -1))),
        tag=int(getattr(raw, 'tag', getattr(raw, 'unit_tag', getattr(raw, 'unit_type', 0)))),
        troops=int(getattr(raw, 'troops', getattr(raw, 'soldiers', getattr(raw, 'unit_soldiers', 0)))),
        x=int(getattr(raw, 'x', getattr(raw, 'battle_runtime_x', x))),
        y=int(getattr(raw, 'y', getattr(raw, 'battle_runtime_y', y))),
    )


def gba_battle_route_occupant_at(occupants: Mapping[Any, Any] | None, x: int, y: int) -> GbaBattleRouteOccupant | None:
    if not occupants:
        return None
    for key in _occupant_key_variants(x, y):
        if key in occupants:
            return _coerce_occupant(occupants[key], x, y)
    return None


def gba_battle_route_occupants_from_officers(officers: Sequence[Any]) -> dict[tuple[int, int], GbaBattleRouteOccupant]:
    out: dict[tuple[int, int], GbaBattleRouteOccupant] = {}
    for obj in list(officers or []):
        x = int(getattr(obj, 'battle_runtime_x', getattr(obj, 'battle_x', getattr(obj, 'x', -1))))
        y = int(getattr(obj, 'battle_runtime_y', getattr(obj, 'battle_y', getattr(obj, 'y', -1))))
        if not gba_battle_route_valid_cell(x, y):
            continue
        flags = int(getattr(obj, 'battle_runtime_flags1a', -1))
        if flags >= 0:
            tag = flags & 0x07
            battle_class = ((flags >> 8) & 0x07) - 1
            side = 0 if battle_class <= 2 else 1
        else:
            tag = int(getattr(obj, 'battle_runtime_unit_type_code', getattr(obj, 'unit_type', 0)))
            side = int(getattr(obj, 'battle_side', getattr(obj, 'side', 0)))
        troops = int(getattr(obj, 'battle_runtime_b12', getattr(obj, 'unit_soldiers', getattr(obj, 'soldiers', 0))))
        out[(x, y)] = GbaBattleRouteOccupant(
            officer_id=int(getattr(obj, 'id', getattr(obj, 'officer_id', -1))),
            side=side,
            tag=tag,
            troops=troops,
            x=x,
            y=y,
        )
    return out


# ---------------------------------------------------------------------------
# Projection / score core
# ---------------------------------------------------------------------------


def gba_battle_project_neighbor(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    dir_code: int,
    *,
    mode: int = 0,
) -> dict[str, Any]:
    """Parity-aware ``0x0803F660`` projection shell.

    ``mode=0`` matches ordinary move projection and rejects terrain ``0/0x0C/0x0D``.
    ``mode=1`` is the raw wrapper and only checks bounds plus ``terrain <= 0x0F``.
    """
    d = int(dir_code)
    if d < 0 or d >= len(GBA_BATTLE_ROUTE_X_DELTA_TABLE):
        return {'ok': False, 'x': int(x), 'y': int(y), 'dir': d, 'terrain_lo': 0, 'reason': 'invalid_dir'}
    nx = int(x) + int(GBA_BATTLE_ROUTE_X_DELTA_TABLE[d])
    y_table = GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE if (int(x) & 1) else GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE
    ny = int(y) + int(y_table[d])
    if not gba_battle_route_valid_cell(nx, ny):
        return {'ok': False, 'x': nx, 'y': ny, 'dir': d, 'terrain_lo': 0, 'reason': 'out_of_range_or_bottom_odd'}
    terrain_lo = gba_battle_low_code_at(low_layer, nx, ny)
    if terrain_lo > 0x0F:
        return {'ok': False, 'x': nx, 'y': ny, 'dir': d, 'terrain_lo': terrain_lo, 'reason': 'terrain_gt_0x0F'}
    if int(mode) == 0 and terrain_lo in GBA_BATTLE_ROUTE_ORDINARY_REJECT_TERRAIN:
        return {'ok': False, 'x': nx, 'y': ny, 'dir': d, 'terrain_lo': terrain_lo, 'reason': 'ordinary_projection_reject_terrain_00_0C_0D'}
    return {'ok': True, 'x': nx, 'y': ny, 'dir': d, 'terrain_lo': terrain_lo, 'reason': ''}


def gba_battle_route_direction_order(rng: Any | None = None) -> tuple[int, ...]:
    """``0x0802E0D4`` direction worklist: 1..6, then 10 random swaps when rng is supplied."""
    order = [1, 2, 3, 4, 5, 6]
    if rng is None:
        return tuple(order)
    for _ in range(10):
        if hasattr(rng, 'rand'):
            a = int(rng.rand(6)) % 6
            b = int(rng.rand(6)) % 6
        elif hasattr(rng, 'randrange'):
            a = int(rng.randrange(6)) % 6
            b = int(rng.randrange(6)) % 6
        else:
            break
        order[a], order[b] = order[b], order[a]
    return tuple(order)


def gba_battle_route_relation_direction(
    low_layer: bytes | bytearray | memoryview | Sequence[int] | None,
    from_x: int,
    from_y: int,
    to_x: int,
    to_y: int,
    *,
    mode: int = 1,
) -> int:
    """Geometry surface for relation-direction helpers such as ``0x0803F828``.

    Returns a direction code 1..6 when ``to`` is an adjacent projected cell and
    ``0xFF`` otherwise.  ``mode=1`` uses the raw projection wrapper so this can
    also serve route late-tail checks that only need neighbor geometry.
    """
    layer = _layer_bytes(low_layer) if low_layer is not None else bytes([1]) * GBA_BATTLE_CELL_COUNT
    for d in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(layer, from_x, from_y, d, mode=mode)
        if bool(proj.get('ok', False)) and int(proj.get('x', -1)) == int(to_x) and int(proj.get('y', -1)) == int(to_y):
            return int(d)
    return 0xFF


def gba_battle_route_local_enemy_neighbor_count(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
    mode: int = 1,
) -> dict[str, Any]:
    """Model ``0x0804D6BC(x, y, 0)`` / ``0x0804D368`` enemy-neighbor count.

    The native caller derives the current side from the current battle work and
    counts mode-1-filtered opposite-side local neighbors.  The route work mirror
    already carries the current battle side, so this helper exposes the same
    result as a deterministic dictionary for build and audit surfaces.
    """
    work = work or GbaBattleRouteWork()
    layer = _layer_bytes(low_layer)
    current_side = int(work.battle_side) & 1
    enemy_side = current_side ^ 1
    entries: list[dict[str, int]] = []
    for d in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(layer, x, y, d, mode=mode)
        if not bool(proj.get('ok', False)):
            continue
        nx, ny = int(proj['x']), int(proj['y'])
        occ = gba_battle_route_occupant_at(occupants, nx, ny)
        if occ is None:
            continue
        if int(occ.side) == enemy_side and max(0, int(occ.troops)) > 0:
            entries.append({
                'dir': int(d),
                'x': nx,
                'y': ny,
                'cell_index': gba_battle_cell_index(nx, ny),
                'officer_id': int(occ.officer_id),
                'side': int(occ.side),
                'troops': max(0, int(occ.troops)),
            })
    return {
        'count': len(entries),
        'entries': tuple(entries),
        'current_side': current_side,
        'enemy_side': enemy_side,
        'target_neighbor_count_addr': GBA_BATTLE_ROUTE_TARGET_NEIGHBOR_COUNT_ADDR,
        'local_neighbor_scan_addr': GBA_BATTLE_ROUTE_LOCAL_NEIGHBOR_SCAN_ADDR,
        'side_from_class_addr': GBA_BATTLE_ROUTE_SIDE_FROM_CLASS_ADDR,
        'mode_filter': int(mode),
        'native_enemy_neighbor_count_pending': False,
    }


def gba_battle_route_target_accept(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
) -> dict[str, Any]:
    """Model route target accept predicate ``0x0802E2E4(x, y)``.

    It rejects same-side occupants and otherwise requires at least one current-
    turn opposite-side local neighbor from ``0x0804D6BC(x, y, 0)``.
    """
    work = work or GbaBattleRouteWork()
    occ = gba_battle_route_occupant_at(occupants, x, y)
    same_side = occ is not None and int(occ.side) == (int(work.battle_side) & 1)
    neigh = gba_battle_route_local_enemy_neighbor_count(low_layer, x, y, work, occupants=occupants, mode=1)
    ok = (not same_side) and int(neigh.get('count', 0)) > 0
    reason = ''
    if same_side:
        reason = 'same_side_occupant_reject'
    elif int(neigh.get('count', 0)) <= 0:
        reason = 'no_current_turn_opposite_side_neighbor'
    return {
        'ok': bool(ok),
        'x': int(x),
        'y': int(y),
        'cell_index': gba_battle_cell_index(x, y),
        'reason': reason,
        'same_side_occupant': bool(same_side),
        'enemy_neighbor_count': int(neigh.get('count', 0)),
        'enemy_neighbors': tuple(neigh.get('entries', ())),
        'target_accept_addr': GBA_BATTLE_ROUTE_TARGET_ACCEPT_ADDR,
        'target_neighbor_count_addr': GBA_BATTLE_ROUTE_TARGET_NEIGHBOR_COUNT_ADDR,
        'native_enemy_neighbor_count_pending': False,
    }


def gba_battle_route_siege_projection_dir(side_gate: int | bool = False, *, contact_probe: bool = False) -> int:
    """Direction choice used by the two documented ``0x0803F050`` projections."""
    gate = bool(side_gate)
    if contact_probe:
        return 5 if gate else 3
    return 2 if gate else 6


def gba_battle_route_siege_projected_score(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
    fire_cells: set[tuple[int, int]] | set[int] | Sequence[int] | bytes | bytearray | memoryview | None = None,
    side_gate: int | bool | None = None,
) -> dict[str, Any]:
    """Model ``0x0802E6D0``: project one siege-neighbor then score it."""
    work = work or GbaBattleRouteWork()
    gate = bool(work.battle_side if side_gate is None else side_gate)
    d = gba_battle_route_siege_projection_dir(gate, contact_probe=False)
    proj = gba_battle_project_neighbor(low_layer, x, y, d, mode=1)
    if not bool(proj.get('ok', False)):
        return {
            'ok': False,
            'score': GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL,
            'project_dir': int(d),
            'projected_x': int(proj.get('x', x)),
            'projected_y': int(proj.get('y', y)),
            'reason': str(proj.get('reason', 'projection_failed')),
            'siege_projected_score_addr': GBA_BATTLE_ROUTE_SIEGE_PROJECTED_SCORE_ADDR,
            'siege_side_gate_addr': GBA_BATTLE_ROUTE_SIEGE_SIDE_GATE_ADDR,
            'native_siege_projection_pending': False,
        }
    px, py = int(proj['x']), int(proj['y'])
    neigh = gba_battle_route_local_enemy_neighbor_count(low_layer, px, py, work, occupants=occupants, mode=1)
    relation = False
    if int(work.projected_contact_x) >= 0 and int(work.projected_contact_y) >= 0:
        relation = gba_battle_route_relation_direction(low_layer, work.projected_contact_x, work.projected_contact_y, px, py, mode=1) != 0xFF
    cell = gba_battle_route_score_core_exact(
        low_layer, px, py, work,
        occupants=occupants,
        fire_cells=fire_cells,
        enemy_neighbor_count=int(neigh.get('count', 0)),
        projected_contact_relation=relation,
    )
    return {
        'ok': not bool(cell.rejected),
        'score': int(cell.score),
        'project_dir': int(d),
        'projected_x': px,
        'projected_y': py,
        'cell_score': cell.as_dict(),
        'enemy_neighbor_count': int(neigh.get('count', 0)),
        'siege_projected_score_addr': GBA_BATTLE_ROUTE_SIEGE_PROJECTED_SCORE_ADDR,
        'siege_side_gate_addr': GBA_BATTLE_ROUTE_SIEGE_SIDE_GATE_ADDR,
        'native_siege_projection_pending': False,
    }


def gba_battle_route_siege_contact_probe(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    seed_x: int,
    seed_y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
    side_gate: int | bool | None = None,
) -> dict[str, Any]:
    """Model the mode-1 siege projected-contact probe in ``0x0802E7E4``."""
    work = work or GbaBattleRouteWork()
    gate = bool(work.battle_side if side_gate is None else side_gate)
    d = gba_battle_route_siege_projection_dir(gate, contact_probe=True)
    proj = gba_battle_project_neighbor(low_layer, seed_x, seed_y, d, mode=1)
    hit = False
    occ = None
    if bool(proj.get('ok', False)):
        occ = gba_battle_route_occupant_at(occupants, int(proj['x']), int(proj['y']))
        hit = occ is not None and int(occ.side) != (int(work.battle_side) & 1)
    return {
        'hit': bool(hit),
        'project_dir': int(d),
        'projected_x': int(proj.get('x', seed_x)),
        'projected_y': int(proj.get('y', seed_y)),
        'projected_officer_id': int(occ.officer_id) if occ is not None else -1,
        'projected_side': int(occ.side) if occ is not None else -1,
        'seed_is_selected_xy': int(seed_x) == int(work.selected_x) and int(seed_y) == int(work.selected_y),
        'siege_side_gate_addr': GBA_BATTLE_ROUTE_SIEGE_SIDE_GATE_ADDR,
        'native_siege_projection_pending': False,
    }


def gba_battle_route_mode1_score_wrapper_exact(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
    fire_cells: set[tuple[int, int]] | set[int] | Sequence[int] | bytes | bytearray | memoryview | None = None,
    enemy_neighbor_count: int | None = None,
) -> dict[str, Any]:
    """Model ``0x0802E730`` over the already modeled ``0x0802E420`` core."""
    work = work or GbaBattleRouteWork()
    projected = None
    projected_cost = 0
    if bool(work.siege_projection_flag):
        projected = gba_battle_route_siege_projected_score(
            low_layer, x, y, work, occupants=occupants, fire_cells=fire_cells
        )
        if int(projected.get('score', GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL)) == GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL:
            return {
                'score': GBA_BATTLE_ROUTE_SCORE_PROJECTED_SENTINEL,
                'base_cell': {},
                'projected': projected,
                'mode1_score_wrapper_addr': GBA_BATTLE_ROUTE_MODE1_SCORE_WRAPPER_ADDR,
                'capped_projected_add_addr': GBA_BATTLE_ROUTE_CAPPED_PROJECTED_ADD_ADDR,
                'native_siege_projection_pending': False,
            }
        projected_cost = int(projected.get('score', 0)) & 0xFFFF
    if enemy_neighbor_count is None:
        neigh = gba_battle_route_local_enemy_neighbor_count(low_layer, x, y, work, occupants=occupants, mode=1)
        enemy_neighbor_count = int(neigh.get('count', 0))
    relation = False
    if int(work.projected_contact_x) >= 0 and int(work.projected_contact_y) >= 0:
        relation = gba_battle_route_relation_direction(low_layer, work.projected_contact_x, work.projected_contact_y, x, y, mode=1) != 0xFF
    base_cell = gba_battle_route_score_core_exact(
        low_layer, x, y, work,
        occupants=occupants,
        fire_cells=fire_cells,
        enemy_neighbor_count=int(enemy_neighbor_count),
        projected_contact_relation=relation,
    )
    if int(base_cell.score) == GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL:
        score = GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL
    elif int(base_cell.score) == GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL:
        score = GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL
    elif bool(work.mode_bit):
        score = min(GBA_BATTLE_ROUTE_SCORE_PROJECTED_SENTINEL, projected_cost + int(base_cell.score))
    else:
        score = int(base_cell.score)
    return {
        'score': int(score) & 0xFFFF,
        'base_cell': base_cell.as_dict(),
        'projected': projected or {},
        'enemy_neighbor_count': int(enemy_neighbor_count),
        'mode1_score_wrapper_addr': GBA_BATTLE_ROUTE_MODE1_SCORE_WRAPPER_ADDR,
        'capped_projected_add_addr': GBA_BATTLE_ROUTE_CAPPED_PROJECTED_ADD_ADDR,
        'native_siege_projection_pending': False,
        'native_enemy_neighbor_count_pending': False,
    }


def gba_battle_route_special_gate_map(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
    fire_cells: set[tuple[int, int]] | set[int] | Sequence[int] | bytes | bytearray | memoryview | None = None,
) -> dict[str, Any]:
    """Build modeled route gate maps for target accept, blocked, and neighbors."""
    work = work or GbaBattleRouteWork()
    layer = _layer_bytes(low_layer)
    target_accept_cells: list[int] = []
    blocked_cells: list[int] = []
    same_side_cells: list[int] = []
    opposite_side_cells: list[int] = []
    enemy_neighbor_counts: dict[int, int] = {}
    for y_i in range(GBA_BATTLE_HEIGHT):
        for x_i in range(GBA_BATTLE_WIDTH):
            if not gba_battle_route_valid_cell(x_i, y_i):
                continue
            idx = gba_battle_cell_index(x_i, y_i)
            occ = gba_battle_route_occupant_at(occupants, x_i, y_i)
            if occ is not None:
                if int(occ.side) == (int(work.battle_side) & 1):
                    same_side_cells.append(idx)
                else:
                    opposite_side_cells.append(idx)
            neigh = gba_battle_route_local_enemy_neighbor_count(layer, x_i, y_i, work, occupants=occupants, mode=1)
            enemy_neighbor_counts[idx] = int(neigh.get('count', 0))
            target = gba_battle_route_target_accept(layer, x_i, y_i, work, occupants=occupants)
            if bool(target.get('ok', False)):
                target_accept_cells.append(idx)
            cell = gba_battle_route_score_core_exact(
                layer, x_i, y_i, work,
                occupants=occupants,
                fire_cells=fire_cells,
                enemy_neighbor_count=int(neigh.get('count', 0)),
            )
            if bool(cell.rejected):
                blocked_cells.append(idx)
    return {
        'target_accept_cells': tuple(target_accept_cells),
        'blocked_cells': tuple(blocked_cells),
        'same_side_cells': tuple(same_side_cells),
        'opposite_side_cells': tuple(opposite_side_cells),
        'enemy_neighbor_counts': dict(enemy_neighbor_counts),
        'target_accept_count': len(target_accept_cells),
        'blocked_count': len(blocked_cells),
        'target_accept_addr': GBA_BATTLE_ROUTE_TARGET_ACCEPT_ADDR,
        'target_neighbor_count_addr': GBA_BATTLE_ROUTE_TARGET_NEIGHBOR_COUNT_ADDR,
        'local_neighbor_scan_addr': GBA_BATTLE_ROUTE_LOCAL_NEIGHBOR_SCAN_ADDR,
        'cell_bitmap_probe_addr': GBA_BATTLE_ROUTE_CELL_BITMAP_PROBE_ADDR,
        'native_special_gate_map_pending': False,
        'native_enemy_neighbor_count_pending': False,
    }


def gba_battle_route_score_core_exact(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    x: int,
    y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    occupants: Mapping[Any, Any] | None = None,
    fire_cells: set[tuple[int, int]] | set[int] | Sequence[int] | bytes | bytearray | memoryview | None = None,
    enemy_neighbor_count: int = 0,
    projected_contact_relation: bool = False,
) -> GbaBattleRouteCellScore:
    """Exact safe subset of ``0x0802E420(x, y)`` with occupant penalties.

    The caller may provide ``enemy_neighbor_count`` and
    ``projected_contact_relation`` when those native helpers are known.  When
    omitted they default to zero/false, matching the no-late-tail branch.
    """
    work = work or GbaBattleRouteWork()
    idx = gba_battle_cell_index(x, y)
    terrain_lo = gba_battle_low_code_at(low_layer, x, y)
    base_cost = gba_battle_terrain_cost_for_code(terrain_lo)
    rejected = False
    reasons: list[str] = []

    if base_cost == GBA_BATTLE_BLOCKED_COST:
        rejected = True
        reasons.append('blocked_cost_0x00FF')
    if base_cost > int(work.mobility_ceiling):
        rejected = True
        reasons.append('base_cost_gt_0x0200F1FC_mobility_ceiling')
    if not bool(work.cavalry_flag) and not bool(work.siege_projection_flag) and terrain_lo in GBA_BATTLE_ROUTE_NON_CAVALRY_FORBIDDEN_TERRAIN:
        rejected = True
        reasons.append('non_cavalry_non_siege_forbidden_terrain_05_0A_0F')
    if _fire_blocked(fire_cells, x, y):
        rejected = True
        reasons.append('battle_cell_bitmap_blocked_0x0803E930')

    occupant = gba_battle_route_occupant_at(occupants, x, y)
    occupant_relation = 'empty'
    occupant_penalty = 0
    late_tail_bonus = 0

    if not rejected and occupant is not None:
        if int(occupant.side) == int(work.battle_side):
            occupant_relation = 'same_side'
            if int(occupant.officer_id) == int(work.current_selected_id):
                occupant_penalty = 0
            elif bool(work.siege_projection_flag):
                rejected = True
                reasons.append('same_side_occupant_reject_for_siege_projection')
            else:
                tag = int(occupant.tag) & 0xFF
                if not bool(work.mode_bit) or tag != 0x0F:
                    occupant_penalty = 1
                else:
                    selected_tag = int(work.selected_unit_tag) & 0xFF
                    if selected_tag not in (0x0F, 0x0A):
                        rejected = True
                        reasons.append('same_side_tag0F_reject_selected_tag_not_0F_or_0A')
                    else:
                        occupant_penalty = max(0, int(occupant.troops)) // 500
        else:
            occupant_relation = 'opposite_side'
            if not bool(work.mode_bit):
                rejected = True
                reasons.append('opposite_side_occupant_reject_when_mode_bit_zero')
            else:
                occupant_penalty = max(0, int(occupant.troops)) // 500

    if rejected:
        return GbaBattleRouteCellScore(
            x=int(x), y=int(y), index=idx, terrain_lo=terrain_lo, base_cost=base_cost,
            score=GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL, rejected=True,
            reject_reasons=tuple(reasons),
            occupant_id=int(occupant.officer_id) if occupant is not None else -1,
            occupant_side=int(occupant.side) if occupant is not None else -1,
            occupant_relation=occupant_relation,
            occupant_penalty=occupant_penalty,
            late_tail_bonus=0,
            accepted_reachable_sentinel=False,
        )

    route_score = int(base_cost) + int(occupant_penalty)
    if int(enemy_neighbor_count) == 0:
        score = route_score
        accepted = False
    else:
        if bool(work.mode_bit):
            route_score += 2
            late_tail_bonus += 2
        if bool(work.projected_contact_flag) and occupant_relation == 'same_side' and bool(projected_contact_relation):
            route_score += 0x11
            late_tail_bonus += 0x11
        accepted = False
        if (not bool(work.mode_bit)) and occupant is None and (route_score + int(work.route_score_base) <= int(work.move_budget)):
            score = GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL
            accepted = True
        else:
            score = route_score

    return GbaBattleRouteCellScore(
        x=int(x), y=int(y), index=idx, terrain_lo=terrain_lo, base_cost=base_cost,
        score=_score_u16(score), rejected=False, reject_reasons=tuple(reasons),
        occupant_id=int(occupant.officer_id) if occupant is not None else -1,
        occupant_side=int(occupant.side) if occupant is not None else -1,
        occupant_relation=occupant_relation,
        occupant_penalty=occupant_penalty,
        late_tail_bonus=late_tail_bonus,
        accepted_reachable_sentinel=accepted,
    )


# ---------------------------------------------------------------------------
# Route build / reverse path
# ---------------------------------------------------------------------------


def _queue_insert_sorted(queue: list[int], cell_idx: int, score_grid: Sequence[int]) -> None:
    score = int(score_grid[cell_idx])
    pos = len(queue)
    for i, existing in enumerate(queue):
        if score < int(score_grid[existing]):
            pos = i
            break
    queue.insert(pos, int(cell_idx))


def gba_battle_build_route_score_grid(
    low_layer: bytes | bytearray | memoryview | Sequence[int],
    seed_x: int,
    seed_y: int,
    work: GbaBattleRouteWork | None = None,
    *,
    mode: int | None = None,
    move_budget: int | None = None,
    occupants: Mapping[Any, Any] | None = None,
    fire_cells: set[tuple[int, int]] | set[int] | Sequence[int] | bytes | bytearray | memoryview | None = None,
    direction_order: Sequence[int] | None = None,
    rng: Any | None = None,
    enemy_neighbor_counts: Mapping[Any, int] | None = None,
) -> GbaBattleRouteBuildResult:
    """Build the shared route-score grid used by ``0x0802E7E4``.

    This mirrors the confirmed queue/score-map behavior and now computes the
    modeled siege projection, target-neighbor counting, and special gate maps.
    It still does not execute animation or UI presenters.
    """
    work = work or GbaBattleRouteWork()
    mode_i = int(mode if mode is not None else work.mode_bit)
    budget_i = int(move_budget if move_budget is not None else work.move_budget)
    work = work.clone_with(
        mode_bit=mode_i & 1,
        move_budget=budget_i,
        selected_x=int(seed_x),
        selected_y=int(seed_y),
        native_siege_projection_pending=False,
        native_enemy_neighbor_count_pending=False,
        native_special_gate_map_pending=False,
    )
    layer = _layer_bytes(low_layer)
    special_gate_map = gba_battle_route_special_gate_map(layer, work, occupants=occupants, fire_cells=fire_cells)
    computed_enemy_counts = dict(special_gate_map.get('enemy_neighbor_counts', {}))
    if enemy_neighbor_counts:
        for k, v in dict(enemy_neighbor_counts).items():
            computed_enemy_counts[k] = int(v)
    siege_probe: dict[str, Any] = {}
    if bool(work.mode_bit) and bool(work.siege_projection_flag):
        siege_probe = gba_battle_route_siege_contact_probe(layer, seed_x, seed_y, work, occupants=occupants)
        if bool(siege_probe.get('hit', False)):
            work = work.clone_with(
                projected_contact_flag=1,
                projected_contact_x=int(siege_probe.get('projected_x', -1)),
                projected_contact_y=int(siege_probe.get('projected_y', -1)),
                native_siege_projection_pending=False,
            )
    grid = gba_battle_route_score_grid_init(seed_x, seed_y)
    queue: list[int] = [gba_battle_route_cell_index(seed_x, seed_y)]
    frontier_history: list[tuple[int, int, int]] = []
    directions = tuple(int(d) for d in (direction_order if direction_order is not None else gba_battle_route_direction_order(rng)))

    while queue:
        cur_idx = queue.pop(0)
        cur_score = int(grid[cur_idx])
        if cur_score in (GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL, GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL):
            continue
        cx = cur_idx % GBA_BATTLE_WIDTH
        cy = cur_idx // GBA_BATTLE_WIDTH
        frontier_history.append((cx, cy, cur_score))
        work_here = work.clone_with(route_score_base=cur_score)
        if (not bool(work_here.mode_bit)) and int(work_here.route_score_base) >= int(work_here.move_budget):
            continue
        for d in directions:
            proj = gba_battle_project_neighbor(low_layer, cx, cy, d, mode=0)
            if not bool(proj.get('ok', False)):
                continue
            nx, ny = int(proj['x']), int(proj['y'])
            next_idx = gba_battle_cell_index(nx, ny)
            if int(grid[next_idx]) != GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL:
                continue
            ecount = 0
            for key in _occupant_key_variants(nx, ny):
                if key in computed_enemy_counts:
                    ecount = int(computed_enemy_counts[key])
                    break
            wrapper = gba_battle_route_mode1_score_wrapper_exact(
                layer, nx, ny, work_here,
                occupants=occupants, fire_cells=fire_cells,
                enemy_neighbor_count=ecount,
            )
            score = int(wrapper.get('score', GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL)) & 0xFFFF
            if score == GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL:
                grid[next_idx] = GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL
                continue
            if score == GBA_BATTLE_ROUTE_SCORE_PROJECTED_SENTINEL:
                grid[next_idx] = GBA_BATTLE_ROUTE_SCORE_PROJECTED_SENTINEL
                continue
            if score == GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL:
                grid[next_idx] = max(0, int(work_here.move_budget)) & 0xFFFF
            else:
                grid[next_idx] = min(0xFFFD, score + int(work_here.route_score_base))
            _queue_insert_sorted(queue, next_idx, grid)

    reached = sum(1 for v in grid if v not in (GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL, GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL))
    blocked = sum(1 for v in grid if v == GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL)
    work_dict = work.as_dict()
    work_dict.update({
        'special_gate_map_modeled': True,
        'special_gate_target_accept_count': int(special_gate_map.get('target_accept_count', 0)),
        'special_gate_blocked_count': int(special_gate_map.get('blocked_count', 0)),
        'enemy_neighbor_count_modeled': True,
        'siege_projection_modeled': True,
        'siege_contact_probe': dict(siege_probe),
        'native_siege_projection_pending': False,
        'native_enemy_neighbor_count_pending': False,
        'native_special_gate_map_pending': False,
    })
    return GbaBattleRouteBuildResult(
        seed_x=int(seed_x), seed_y=int(seed_y), mode=mode_i, move_budget=budget_i,
        score_grid=tuple(int(v) & 0xFFFF for v in grid),
        reached_count=reached, blocked_count=blocked,
        frontier_history=tuple(frontier_history),
        work=work_dict,
        native_contact_execution_pending=False,
        native_special_gate_map_pending=False,
        native_siege_projection_pending=False,
    )


def _neighbor_score(score_grid: Sequence[int], x: int, y: int) -> int:
    if not gba_battle_route_valid_cell(x, y):
        return GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL
    return int(score_grid[gba_battle_cell_index(x, y)]) & 0xFFFF


def _tie_break_has_marker(tie_break_cells: set[tuple[int, int]] | set[int] | Sequence[int] | None, x: int, y: int) -> bool:
    if tie_break_cells is None:
        return False
    idx = gba_battle_cell_index(x, y)
    try:
        return (int(x), int(y)) in tie_break_cells or idx in tie_break_cells  # type: ignore[operator]
    except Exception:
        return False


def gba_battle_reverse_path_dirs(
    score_grid: Sequence[int],
    target_x: int,
    target_y: int,
    current_x: int,
    current_y: int,
    *,
    low_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
    tie_break_cells: set[tuple[int, int]] | set[int] | Sequence[int] | None = None,
    max_steps: int = GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
) -> GbaBattleReversePathResult:
    """Reverse-walk ``0x0200F03C`` and build the ``0x0200F3C4`` dir buffer."""
    dirs = [0xFF] * GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE
    tx, ty, cx, cy = int(target_x), int(target_y), int(current_x), int(current_y)
    if (tx, ty) == (cx, cy):
        return GbaBattleReversePathResult(tx, ty, cx, cy, 0xFFFF, tuple(dirs), tuple(), unreachable=False)
    if not gba_battle_route_valid_cell(tx, ty) or not gba_battle_route_valid_cell(cx, cy):
        return GbaBattleReversePathResult(tx, ty, cx, cy, 0xFFFF, tuple(dirs), tuple(), unreachable=True)
    if _neighbor_score(score_grid, tx, ty) in (GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL, GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL):
        return GbaBattleReversePathResult(tx, ty, cx, cy, 0xFFFF, tuple(dirs), tuple(), unreachable=True)

    layer = _layer_bytes(low_layer) if low_layer is not None else bytes([1]) * GBA_BATTLE_CELL_COUNT
    rx, ry = tx, ty
    path_cells: list[tuple[int, int]] = [(rx, ry)]
    visited = {(rx, ry)}
    stored = 0
    while stored < int(max_steps):
        best: tuple[int, int, int, int] | None = None  # (score, marker, dir, idx)
        best_xy: tuple[int, int] | None = None
        for d in (1, 2, 3, 4, 5, 6):
            proj = gba_battle_project_neighbor(layer, rx, ry, d, mode=1)
            if not bool(proj.get('ok', False)):
                continue
            nx, ny = int(proj['x']), int(proj['y'])
            score = _neighbor_score(score_grid, nx, ny)
            if score in (GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL, GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL):
                continue
            # Lower score wins.  On ties, prefer marker cells when supplied.
            marker_rank = 0 if _tie_break_has_marker(tie_break_cells, nx, ny) else 1
            candidate = (score, marker_rank, d, gba_battle_cell_index(nx, ny))
            if best is None or candidate < best:
                best = candidate
                best_xy = (nx, ny)
        if best is None or best_xy is None:
            return GbaBattleReversePathResult(tx, ty, cx, cy, 0xFFFF, tuple(dirs), tuple(path_cells), unreachable=True)
        best_dir = int(best[2])
        forward_dir = ((best_dir + 2) % 6) + 1
        dirs[stored] = forward_dir
        nx, ny = best_xy
        stored += 1
        if (nx, ny) == (cx, cy):
            return GbaBattleReversePathResult(tx, ty, cx, cy, stored - 1, tuple(dirs), tuple(path_cells), unreachable=False)
        if (nx, ny) in visited:
            return GbaBattleReversePathResult(tx, ty, cx, cy, 0xFFFF, tuple(dirs), tuple(path_cells), unreachable=True)
        rx, ry = nx, ny
        path_cells.append((rx, ry))
        visited.add((rx, ry))
    return GbaBattleReversePathResult(tx, ty, cx, cy, 0xFFFF, tuple(dirs), tuple(path_cells), unreachable=True)


# ---------------------------------------------------------------------------
# Convenience state wrappers
# ---------------------------------------------------------------------------


def gba_battle_build_route_work_from_officer(officer: Any, *, mode: int = 2, move_budget: int | None = None, battle_side: int | None = None) -> GbaBattleRouteWork:
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1))
    if flags >= 0:
        unit_tag = flags & 0x07
        battle_class = ((flags >> 8) & 0x07) - 1
        side = 0 if battle_class <= 2 else 1
    else:
        unit_tag = int(getattr(officer, 'battle_runtime_unit_type_code', 0))
        side = int(getattr(officer, 'battle_side', 0))
    if battle_side is not None:
        side = int(battle_side)
    if move_budget is None:
        move_budget = int(getattr(officer, 'battle_runtime_b16', 0)) or 6
    mobility = int(getattr(officer, 'battle_runtime_b16', 0)) or int(move_budget)
    return GbaBattleRouteWork(
        current_selected_id=int(getattr(officer, 'id', getattr(officer, 'officer_id', -1))),
        selected_x=int(getattr(officer, 'battle_runtime_x', getattr(officer, 'battle_x', -1))),
        selected_y=int(getattr(officer, 'battle_runtime_y', getattr(officer, 'battle_y', -1))),
        siege_projection_flag=1 if unit_tag in (5, 6) else 0,
        mode_bit=int(mode) & 1,
        selected_unit_tag=unit_tag,
        mobility_ceiling=max(0, min(0xFF, mobility)),
        cavalry_flag=1 if unit_tag == 1 else 0,
        battle_side=side,
        move_budget=max(0, int(move_budget)),
    )


def gba_battle_route_snapshot_from_state(state: Any, selected_officer_id: int, *, mode: int = 2, move_budget: int | None = None) -> dict[str, Any]:
    """Build and persist a route-score snapshot for the selected officer."""
    if state is None:
        return {'ok': False, 'error': 'state is None'}
    getter = getattr(state, 'get_officer', None)
    selected = getter(int(selected_officer_id)) if callable(getter) else None
    if selected is None:
        for off in list(getattr(state, 'officers', []) or []):
            if int(getattr(off, 'id', -1)) == int(selected_officer_id):
                selected = off
                break
    if selected is None:
        return {'ok': False, 'error': 'selected officer not found'}
    battle = getattr(state, 'battle', None)
    low = getattr(battle, 'terrain_low_layer', b'') if battle is not None else b''
    if not low:
        low = bytes([1]) * GBA_BATTLE_CELL_COUNT
    x = int(getattr(selected, 'battle_runtime_x', -1))
    y = int(getattr(selected, 'battle_runtime_y', -1))
    if not gba_battle_route_valid_cell(x, y):
        return {'ok': False, 'error': f'selected officer has invalid battle xy {x},{y}'}
    work = gba_battle_build_route_work_from_officer(selected, mode=mode, move_budget=move_budget)
    occupants = gba_battle_route_occupants_from_officers(list(getattr(state, 'officers', []) or []))
    fire_cells = getattr(battle, 'fire_cells', None) if battle is not None else None
    result = gba_battle_build_route_score_grid(low, x, y, work, mode=mode, move_budget=work.move_budget, occupants=occupants, fire_cells=fire_cells)
    snapshot = result.as_dict()
    snapshot['ok'] = True
    snapshot['selected_officer_id'] = int(selected_officer_id)
    if battle is not None:
        setattr(battle, 'route_score_grid', tuple(result.score_grid))
        setattr(battle, 'route_work_snapshot', dict(result.work))
        setattr(battle, 'last_route_build', snapshot)
    return snapshot


def gba_battle_route_runtime_surface() -> dict[str, Any]:
    return {
        'route_score_grid_base': GBA_BATTLE_ROUTE_SCORE_GRID_BASE,
        'route_score_grid_count': GBA_BATTLE_ROUTE_SCORE_GRID_COUNT,
        'route_work_base': GBA_BATTLE_ROUTE_WORK_BASE,
        'reverse_dir_buffer_base': GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_BASE,
        'reverse_dir_buffer_size': GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
        'route_builder_addr': GBA_BATTLE_ROUTE_BUILDER_ADDR,
        'route_core_addr': GBA_BATTLE_ROUTE_CORE_ADDR,
        'reverse_path_addr': GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR,
        'project_core_addr': GBA_BATTLE_ROUTE_PROJECT_CORE_ADDR,
        'ordinary_project_addr': GBA_BATTLE_ROUTE_ORDINARY_PROJECT_ADDR,
        'raw_project_addr': GBA_BATTLE_ROUTE_RAW_PROJECT_ADDR,
        'mode1_score_wrapper_addr': GBA_BATTLE_ROUTE_MODE1_SCORE_WRAPPER_ADDR,
        'target_accept_addr': GBA_BATTLE_ROUTE_TARGET_ACCEPT_ADDR,
        'target_neighbor_count_addr': GBA_BATTLE_ROUTE_TARGET_NEIGHBOR_COUNT_ADDR,
        'local_neighbor_scan_addr': GBA_BATTLE_ROUTE_LOCAL_NEIGHBOR_SCAN_ADDR,
        'siege_projected_score_addr': GBA_BATTLE_ROUTE_SIEGE_PROJECTED_SCORE_ADDR,
        'siege_side_gate_addr': GBA_BATTLE_ROUTE_SIEGE_SIDE_GATE_ADDR,
        'cell_bitmap_probe_addr': GBA_BATTLE_ROUTE_CELL_BITMAP_PROBE_ADDR,
        'capped_projected_add_addr': GBA_BATTLE_ROUTE_CAPPED_PROJECTED_ADD_ADDR,
        'score_init_sentinel': GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL,
        'score_blocked_sentinel': GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL,
        'score_accept_sentinel': GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL,
        'score_projected_sentinel': GBA_BATTLE_ROUTE_SCORE_PROJECTED_SENTINEL,
        'x_delta_table_addr': GBA_BATTLE_ROUTE_X_DELTA_TABLE_ADDR,
        'y_delta_even_table_addr': GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE_ADDR,
        'y_delta_odd_table_addr': GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE_ADDR,
        'x_delta_table': GBA_BATTLE_ROUTE_X_DELTA_TABLE,
        'y_delta_even_table': GBA_BATTLE_ROUTE_Y_DELTA_EVEN_TABLE,
        'y_delta_odd_table': GBA_BATTLE_ROUTE_Y_DELTA_ODD_TABLE,
        'native_contact_execution_pending': False,
        'contact_execution_integrated_by_move_chain': True,
        'native_siege_projection_tail_pending': False,
        'native_target_neighbor_count_pending': False,
        'native_special_gate_map_pending': False,
        'siege_projection_geometry_modeled': True,
        'target_neighbor_count_modeled': True,
        'special_gate_maps_modeled': True,
    }


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_')]
