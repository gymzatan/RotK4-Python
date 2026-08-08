"""GBA battle selected-unit movement shell for Sangokushi IV.

This module follows the confirmed local-war movement chain around
``0x0803090C`` and the modeled post-step gameplay tails.  It builds on the
route-score work layer:

- ``0x080300E0`` selected-unit clicked-cell reachability predicate.
- ``0x0802FFD0`` direct-move accept predicate over the current battle gate.
- ``0x0803090C`` selected-unit route build + reverse-dir walk.
- ``0x0802E2A4`` per-step terrain-cost fetch over the GBA low terrain layer.
- ``0x0805A7C4`` runtime-B coordinate writeback.

Cell-bit carry/hidden marker transfer, optional attack prompt, and the
init-entry tween runner are modeled around the documented
0x0803E8EC/0x0803E968, 0x0804D724/0x0802F7B4, and 0x080BB390 presenter
surfaces.  Post-step engineering-hazard auto-integration is delegated to the
contact module, and the special-terrain 0x0C/0x0F rewrite tails are modeled
around ``0x0802EE18`` / ``0x0802EE9C`` / ``0x0802F1A4``.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Mapping, Sequence

try:
    from .rom_rng import rng
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from rom_rng import rng  # type: ignore

try:
    from .localization import t
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from localization import t  # type: ignore

try:  # package layout
    from .battle_terrain import (
        GBA_BATTLE_CELL_COUNT,
        GBA_BATTLE_WIDTH,
        GBA_BATTLE_HEIGHT,
        GBA_BATTLE_BLOCKED_COST,
        gba_battle_cell_index,
        gba_battle_low_code_at,
        gba_battle_terrain_cost_for_code,
    )
    from .battle_route import (
        GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL,
        GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL,
        GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL,
        GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
        GBA_BATTLE_ROUTE_BUILDER_ADDR,
        GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR,
        GbaBattleRouteOccupant,
        gba_battle_route_valid_cell,
        gba_battle_route_cell_index,
        gba_battle_project_neighbor,
        gba_battle_build_route_work_from_officer,
        gba_battle_build_route_score_grid,
        gba_battle_reverse_path_dirs,
        gba_battle_route_occupants_from_officers,
    )
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from battle_terrain import (  # type: ignore
        GBA_BATTLE_CELL_COUNT,
        GBA_BATTLE_WIDTH,
        GBA_BATTLE_HEIGHT,
        GBA_BATTLE_BLOCKED_COST,
        gba_battle_cell_index,
        gba_battle_low_code_at,
        gba_battle_terrain_cost_for_code,
    )
    from battle_route import (  # type: ignore
        GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL,
        GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL,
        GBA_BATTLE_ROUTE_SCORE_ACCEPT_SENTINEL,
        GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
        GBA_BATTLE_ROUTE_BUILDER_ADDR,
        GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR,
        GbaBattleRouteOccupant,
        gba_battle_route_valid_cell,
        gba_battle_route_cell_index,
        gba_battle_project_neighbor,
        gba_battle_build_route_work_from_officer,
        gba_battle_build_route_score_grid,
        gba_battle_reverse_path_dirs,
        gba_battle_route_occupants_from_officers,
    )


# ---------------------------------------------------------------------------
# Confirmed movement-chain anchors
# ---------------------------------------------------------------------------

GBA_BATTLE_SELECTED_MOVE_ADDR = 0x0803090C
GBA_BATTLE_DIRECT_MOVE_ADDR = 0x08030194
GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR = 0x0802FFD0
GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR = 0x080300E0
GBA_BATTLE_STEP_COST_ADDR = 0x0802E2A4
GBA_BATTLE_POST_STEP_CONTACT_ADDR = 0x0802F754
GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR = 0x0804D724
GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR = 0x0802F7B4
GBA_BATTLE_RUNTIME_XY_WRITE_ADDR = 0x0805A7C4
GBA_BATTLE_INIT_TWEEN_ADDR = 0x080BB390
GBA_BATTLE_READINESS_GET_ADDR = 0x0805B044
GBA_BATTLE_READINESS_SET_ADDR = 0x0805C194
GBA_BATTLE_SIDE_COMPARE_ADDR = 0x0805C68C
GBA_BATTLE_SPECIAL_TERRAIN_GATE_ADDR = 0x0802EE18
GBA_BATTLE_SPECIAL_TERRAIN_CLEAR_ADDR = 0x0802EE9C
GBA_BATTLE_SPECIAL_TERRAIN_ANCHOR_PICKER_ADDR = 0x0802EF64
GBA_BATTLE_SPECIAL_TERRAIN_TRIGGER_WRAPPER_ADDR = 0x0802F318
GBA_BATTLE_SPECIAL_TERRAIN_CHAIN_PREDICATE_ADDR = 0x0802F06C
GBA_BATTLE_SPECIAL_TERRAIN_REWRITE_0F_TO_0C_ADDR = 0x0802F1A4
GBA_BATTLE_SPECIAL_TERRAIN_TRIGGER_EFFECT_ADDR = 0x0802F358
GBA_BATTLE_SPECIAL_TERRAIN_OCCUPANT_GATE_ADDR = 0x0805C6D0
GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR = 0x0803F000
GBA_BATTLE_SPECIAL_TERRAIN_BUSY_GATE_ADDR = 0x0805BB6C
GBA_BATTLE_ENGINEERING_HAZARD_CONTACT_ADDR = 0x0802F690
GBA_BATTLE_DIRECT_MOVE_PREDICATE_BLOCKED_CELL_ADDR = 0x0803E8EC
GBA_BATTLE_CELL_BIT_GETTER_ADDR = 0x0803E8EC
GBA_BATTLE_CELL_BIT_SETTER_ADDR = 0x0803E968
GBA_BATTLE_CELL_BIT_GLOBAL_GATE_ADDR = 0x0803EF78
GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR = 0x0803E028
GBA_BATTLE_OCCUPANT_CLEAR_ADDR = 0x0803E078
GBA_BATTLE_CELL_REDRAW_ADDR = 0x08035E50
GBA_BATTLE_HIDDEN_MARKER_GLOBAL_GATE_ADDR = 0x0803E7A8
GBA_BATTLE_HIDDEN_MARKER_QUERY_ADDR = 0x0803E728
GBA_BATTLE_HIDDEN_MARKER_CLEAR_ADDR = 0x0803E770
GBA_BATTLE_OPTIONAL_ATTACK_PROMPT_TEXT_ADDR = 0x081E368C
GBA_BATTLE_OPTIONAL_ATTACK_MOVE_CTX_ADDR = 0x0804D658
GBA_BATTLE_DIRECT_MOVE_CURRENT_GATE_ADDR = 0x0803EFBC
GBA_BATTLE_DIRECT_MOVE_TARGET_GATE_ADDR = 0x0804D92C
GBA_BATTLE_DIRECT_MOVE_SELECTED_GATE_ADDR = 0x0804D9A0
GBA_BATTLE_DIRECT_MOVE_SELECTED_TAG_ADDR = 0x0805C4A4
GBA_BATTLE_DIRECT_MOVE_NAVAL_SPECIAL_GATE_ADDR = 0x0803EEA8
GBA_BATTLE_DIRECT_MOVE_BUSY_GATE_ADDR = 0x0805BD6C

GBA_BATTLE_MOVE_PENDING_NATIVE_FLAGS: tuple[str, ...] = (
    'native_cell_bit_carry_pending',
    'native_init_entry_tween_pending',
    'native_post_step_contact_pending',
    'native_optional_attack_prompt_pending',
    'native_engineering_hazard_pending',
    'native_special_terrain_rewrite_pending',
)


@dataclass(frozen=True)
class GbaBattleMoveStep:
    """One accepted step of ``0x0803090C`` after reverse-dir expansion."""

    index: int
    dir_code: int
    from_x: int
    from_y: int
    to_x: int
    to_y: int
    terrain_lo: int
    base_cost: int
    occupant_id: int = -1
    occupant_side: int = -1
    occupant_relation: str = 'empty'
    occupant_penalty: int = 0
    step_cost: int = 0
    readiness_before: int = 0
    readiness_after: int = 0
    runtime_xy_write_addr: int = GBA_BATTLE_RUNTIME_XY_WRITE_ADDR
    init_tween_addr: int = GBA_BATTLE_INIT_TWEEN_ADDR

    def as_dict(self) -> dict[str, Any]:
        return {
            'index': int(self.index),
            'dir_code': int(self.dir_code),
            'from_x': int(self.from_x),
            'from_y': int(self.from_y),
            'to_x': int(self.to_x),
            'to_y': int(self.to_y),
            'terrain_lo': int(self.terrain_lo),
            'base_cost': int(self.base_cost),
            'occupant_id': int(self.occupant_id),
            'occupant_side': int(self.occupant_side),
            'occupant_relation': str(self.occupant_relation),
            'occupant_penalty': int(self.occupant_penalty),
            'step_cost': int(self.step_cost),
            'readiness_before': int(self.readiness_before),
            'readiness_after': int(self.readiness_after),
            'runtime_xy_write_addr': int(self.runtime_xy_write_addr),
            'init_tween_addr': int(self.init_tween_addr),
        }


@dataclass(frozen=True)
class GbaBattleMoveResult:
    ok: bool
    selected_officer_id: int
    selected_name: str
    start_x: int
    start_y: int
    target_x: int
    target_y: int
    final_x: int
    final_y: int
    initial_readiness: int
    remaining_readiness: int
    consumed_readiness: int
    path_remaining_readiness: int = 0
    path_consumed_readiness: int = 0
    action_end_tail: dict[str, Any] = field(default_factory=dict)
    runtime_xy_write: dict[str, Any] = field(default_factory=dict)
    direct_move: bool = False
    reachable: bool = False
    blocked_reason: str = ''
    steps: tuple[GbaBattleMoveStep, ...] = field(default_factory=tuple)
    route_build: dict[str, Any] = field(default_factory=dict)
    reverse_path: dict[str, Any] = field(default_factory=dict)
    route_state_write: dict[str, Any] = field(default_factory=dict)
    post_step_contact: dict[str, Any] = field(default_factory=dict)
    post_step_contact_triggered: bool = False
    engineering_hazard_auto_triggered: bool = False
    auto_contact_executed: bool = False
    special_terrain_rewrite: dict[str, Any] = field(default_factory=dict)
    cell_bit_carry: dict[str, Any] = field(default_factory=dict)
    hidden_marker_transfer: dict[str, Any] = field(default_factory=dict)
    optional_attack_prompt: dict[str, Any] = field(default_factory=dict)
    direct_move_gate: dict[str, Any] = field(default_factory=dict)
    init_entry_tween: dict[str, Any] = field(default_factory=dict)
    selected_move_addr: int = GBA_BATTLE_SELECTED_MOVE_ADDR
    direct_move_addr: int = GBA_BATTLE_DIRECT_MOVE_ADDR
    direct_predicate_addr: int = GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR
    reachability_predicate_addr: int = GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR
    step_cost_addr: int = GBA_BATTLE_STEP_COST_ADDR
    route_builder_addr: int = GBA_BATTLE_ROUTE_BUILDER_ADDR
    reverse_path_addr: int = GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR
    runtime_xy_write_addr: int = GBA_BATTLE_RUNTIME_XY_WRITE_ADDR
    readiness_get_addr: int = GBA_BATTLE_READINESS_GET_ADDR
    readiness_set_addr: int = GBA_BATTLE_READINESS_SET_ADDR
    native_cell_bit_carry_pending: bool = False
    native_init_entry_tween_pending: bool = False
    native_post_step_contact_pending: bool = False
    native_optional_attack_prompt_pending: bool = False
    native_engineering_hazard_pending: bool = False
    native_special_terrain_rewrite_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            'ok': bool(self.ok),
            'selected_officer_id': int(self.selected_officer_id),
            'selected_name': str(self.selected_name),
            'start_x': int(self.start_x),
            'start_y': int(self.start_y),
            'target_x': int(self.target_x),
            'target_y': int(self.target_y),
            'final_x': int(self.final_x),
            'final_y': int(self.final_y),
            'initial_readiness': int(self.initial_readiness),
            'remaining_readiness': int(self.remaining_readiness),
            'consumed_readiness': int(self.consumed_readiness),
            'path_remaining_readiness': int(self.path_remaining_readiness),
            'path_consumed_readiness': int(self.path_consumed_readiness),
            'action_end_tail': dict(self.action_end_tail),
            'runtime_xy_write': dict(self.runtime_xy_write),
            'direct_move': bool(self.direct_move),
            'reachable': bool(self.reachable),
            'blocked_reason': str(self.blocked_reason),
            'steps': tuple(step.as_dict() for step in self.steps),
            'route_build': dict(self.route_build),
            'reverse_path': dict(self.reverse_path),
            'route_state_write': dict(self.route_state_write),
            'post_step_contact': dict(self.post_step_contact),
            'post_step_contact_triggered': bool(self.post_step_contact_triggered),
            'engineering_hazard_auto_triggered': bool(self.engineering_hazard_auto_triggered),
            'auto_contact_executed': bool(self.auto_contact_executed),
            'special_terrain_rewrite': dict(self.special_terrain_rewrite),
            'cell_bit_carry': dict(self.cell_bit_carry),
            'hidden_marker_transfer': dict(self.hidden_marker_transfer),
            'optional_attack_prompt': dict(self.optional_attack_prompt),
            'direct_move_gate': dict(self.direct_move_gate),
            'init_entry_tween': dict(self.init_entry_tween),
            'selected_move_addr': int(self.selected_move_addr),
            'direct_move_addr': int(self.direct_move_addr),
            'direct_predicate_addr': int(self.direct_predicate_addr),
            'reachability_predicate_addr': int(self.reachability_predicate_addr),
            'step_cost_addr': int(self.step_cost_addr),
            'route_builder_addr': int(self.route_builder_addr),
            'reverse_path_addr': int(self.reverse_path_addr),
            'runtime_xy_write_addr': int(self.runtime_xy_write_addr),
            'readiness_get_addr': int(self.readiness_get_addr),
            'readiness_set_addr': int(self.readiness_set_addr),
            'native_cell_bit_carry_pending': bool(self.native_cell_bit_carry_pending),
            'native_init_entry_tween_pending': bool(self.native_init_entry_tween_pending),
            'native_post_step_contact_pending': bool(self.native_post_step_contact_pending),
            'native_optional_attack_prompt_pending': bool(self.native_optional_attack_prompt_pending),
            'native_engineering_hazard_pending': bool(self.native_engineering_hazard_pending),
            'native_special_terrain_rewrite_pending': bool(self.native_special_terrain_rewrite_pending),
        }


# ---------------------------------------------------------------------------
# Generic helpers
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


def _find_officer(state: Any, officer_id: int) -> Any | None:
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        found = getter(int(officer_id))
        if found is not None:
            return found
    for off in list(getattr(state, 'officers', []) or []):
        if int(getattr(off, 'id', -1)) == int(officer_id):
            return off
    return None


def _find_battle_unit(battle: Any, officer_id: int) -> Any | None:
    if battle is None:
        return None
    for unit in list(getattr(battle, 'units', []) or []):
        if int(getattr(unit, 'officer_id', -1)) == int(officer_id):
            return unit
    return None


def _selected_xy(selected: Any, battle: Any = None) -> tuple[int, int]:
    x = int(getattr(selected, 'battle_runtime_x', getattr(selected, 'battle_x', -1)))
    y = int(getattr(selected, 'battle_runtime_y', getattr(selected, 'battle_y', -1)))
    if gba_battle_route_valid_cell(x, y):
        return x, y
    unit = _find_battle_unit(battle, int(getattr(selected, 'id', -1))) if battle is not None else None
    if unit is not None:
        ux = int(getattr(unit, 'x', -1))
        uy = int(getattr(unit, 'y', -1))
        if gba_battle_route_valid_cell(ux, uy):
            return ux, uy
    return x, y


def _selected_readiness(selected: Any, battle_unit: Any = None, explicit: int | None = None) -> int:
    if explicit is not None:
        return max(0, min(0xFF, int(explicit)))
    for obj in (selected, battle_unit):
        if obj is None:
            continue
        for attr in ('battle_runtime_b16', 'runtime_readiness_byte', 'readiness'):
            try:
                val = int(getattr(obj, attr))
            except Exception:
                continue
            return max(0, min(0xFF, val))
    for obj in (selected, battle_unit):
        if obj is None:
            continue
        for attr in ('movement', 'mobility'):
            try:
                val = int(getattr(obj, attr))
            except Exception:
                continue
            return max(0, min(0xFF, val))
    return 6


def _direct_move_gate_args(battle: Any, selected: Any) -> dict[str, Any]:
    gate_state = max(
        0,
        int(getattr(battle, 'gate_state_0200f3ec11', getattr(battle, 'gate_state_0803eea8', 0)) or 0),
    ) & 0xFF if battle is not None else 0
    busy = any(bool(getattr(selected, attr, False)) for attr in (
        'battle_busy_gate_0805bd6c',
        'battle_runtime_busy_gate',
        'direct_move_busy_gate',
        'battle_special_busy',
    ))
    return {
        'gate_state_0803eea8': int(gate_state),
        'gate_state_getter_addr': GBA_BATTLE_DIRECT_MOVE_NAVAL_SPECIAL_GATE_ADDR,
        'busy_gate_addr': GBA_BATTLE_DIRECT_MOVE_BUSY_GATE_ADDR,
        'naval_special_ok': gate_state != 0,
        'selected_has_busy_gate': bool(busy),
    }


def _set_selected_readiness(selected: Any, unit: Any, value: int) -> None:
    val = max(0, min(0xFF, int(value)))
    for obj in (selected, unit):
        if obj is None:
            continue
        for attr in ('battle_runtime_b16', 'runtime_readiness_byte'):
            if hasattr(obj, attr):
                try:
                    setattr(obj, attr, val)
                except Exception:
                    pass


def _apply_selected_move_action_end_0805c194(
    state: Any,
    selected: Any,
    unit: Any,
) -> dict[str, Any]:
    """Apply the successful-move ``0x0805C194(selected, current)`` tail."""
    root_ids: list[int] = []
    for obj in (unit, selected):
        if obj is None or not hasattr(obj, 'linked_root_officer_id'):
            continue
        root_id = int(getattr(obj, 'linked_root_officer_id'))
        if root_id >= 0:
            root_ids.append(root_id)
    if not root_ids:
        raise ValueError('0x0805C194 move tail requires a materialized linked-root id')
    if len(set(root_ids)) != 1:
        raise ValueError(f'0x0805C194 move tail linked-root mirrors diverged: {tuple(root_ids)}')
    root_id = int(root_ids[0])
    root = _find_officer(state, root_id)
    battle = getattr(state, 'battle', None) if state is not None else None
    root_unit = _find_battle_unit(battle, root_id)
    if root is None:
        raise ValueError(f'0x0805C194 move tail requires linked-root officer {root_id}')

    before_readiness = _selected_readiness(root, root_unit)
    before_flags = int(getattr(root, 'battle_runtime_flags1a', -1))
    if not 0 <= before_flags <= 0xFFFF:
        raise ValueError(f'0x0805C194 move tail requires root +0x1A for officer {root_id}')
    after_flags = (before_flags | 0x80) & 0xFFFF
    root.battle_runtime_b16 = 0
    root.battle_runtime_flags1a = int(after_flags)
    if root_unit is not None:
        root_unit.runtime_readiness_byte = 0
        root_unit.battle_runtime_flags1a = int(after_flags)

    record_before_readiness: int | None = None
    record_before_flags: int | None = None
    record_patched = False
    record_raw = getattr(root, 'gba_runtime_b_raw_record', b'')
    if isinstance(record_raw, memoryview):
        record_raw = record_raw.tobytes()
    elif isinstance(record_raw, bytearray):
        record_raw = bytes(record_raw)
    if record_raw:
        if not isinstance(record_raw, bytes) or len(record_raw) < 0x1C:
            raise ValueError('0x0805C194 move tail root runtime-B raw record is truncated')
        record = bytearray(record_raw)
        record_before_readiness = int(record[0x16])
        record_before_flags = int.from_bytes(record[0x1A:0x1C], 'little')
        record[0x16] = 0
        record[0x1A:0x1C] = int(after_flags).to_bytes(2, 'little')
        root.gba_runtime_b_raw_record = bytes(record)
        record_patched = True

    table_before_readiness: int | None = None
    table_before_flags: int | None = None
    table_patched = False
    table_write_offset: int | None = None
    table_raw = getattr(state, 'gba_officer_runtime_b_table_raw', b'') if state is not None else b''
    if isinstance(table_raw, memoryview):
        table_raw = table_raw.tobytes()
    elif isinstance(table_raw, bytearray):
        table_raw = bytes(table_raw)
    if table_raw:
        if not isinstance(table_raw, bytes) or not 1 <= root_id <= 400:
            raise ValueError('0x0805C194 move tail runtime-B table mirror is invalid')
        table_write_offset = (root_id - 1) * 0x1C
        if len(table_raw) < table_write_offset + 0x1C:
            raise ValueError('0x0805C194 move tail runtime-B table mirror is truncated')
        table = bytearray(table_raw)
        table_before_readiness = int(table[table_write_offset + 0x16])
        table_before_flags = int.from_bytes(
            table[table_write_offset + 0x1A:table_write_offset + 0x1C],
            'little',
        )
        table[table_write_offset + 0x16] = 0
        table[table_write_offset + 0x1A:table_write_offset + 0x1C] = int(after_flags).to_bytes(2, 'little')
        state.gba_officer_runtime_b_table_raw = bytes(table)
        table_patched = True

    return {
        'apply_addr': GBA_BATTLE_READINESS_SET_ADDR,
        'readiness_get_addr': GBA_BATTLE_READINESS_GET_ADDR,
        'linked_root_getter_addr': 0x0805A6B8,
        'action_ended_setter_addr': 0x0805C10C,
        'root_officer_id': int(root_id),
        'before_readiness': int(before_readiness),
        'amount_u16': int(before_readiness),
        'after_readiness': 0,
        'before_flags1a': int(before_flags),
        'after_flags1a': int(after_flags),
        'record_before_readiness': record_before_readiness,
        'record_before_flags1a': record_before_flags,
        'record_patched': bool(record_patched),
        'table_before_readiness': table_before_readiness,
        'table_before_flags1a': table_before_flags,
        'table_write_offset': table_write_offset,
        'table_patched': bool(table_patched),
    }


def _set_selected_xy(state: Any, selected: Any, unit: Any, x: int, y: int) -> dict[str, Any]:
    xi, yi = int(x), int(y)
    if not gba_battle_route_valid_cell(xi, yi):
        raise ValueError(f'0x0805A7C4 target cell is invalid: ({xi}, {yi})')
    selected_id = int(getattr(selected, 'id', -1))
    if not 1 <= selected_id <= 400:
        raise ValueError(f'0x0805A7C4 requires a 1..400 officer id, got {selected_id}')
    before_xy = _selected_xy(selected, getattr(state, 'battle', None) if state is not None else None)
    for attr in ('battle_runtime_x', 'battle_x', 'x'):
        if hasattr(selected, attr):
            setattr(selected, attr, xi)
    for attr in ('battle_runtime_y', 'battle_y', 'y'):
        if hasattr(selected, attr):
            setattr(selected, attr, yi)
    if unit is not None:
        unit.x = xi
        unit.y = yi

    record_before_xy: tuple[int, int] | None = None
    record_patched = False
    record_raw = getattr(selected, 'gba_runtime_b_raw_record', b'')
    if isinstance(record_raw, memoryview):
        record_raw = record_raw.tobytes()
    elif isinstance(record_raw, bytearray):
        record_raw = bytes(record_raw)
    if record_raw:
        if not isinstance(record_raw, bytes) or len(record_raw) < 0x1C:
            raise ValueError('0x0805A7C4 selected runtime-B raw record is truncated')
        record = bytearray(record_raw)
        record_before_xy = (int(record[0x0A]), int(record[0x0B]))
        record[0x0A] = xi & 0xFF
        record[0x0B] = yi & 0xFF
        selected.gba_runtime_b_raw_record = bytes(record)
        record_patched = True

    table_before_xy: tuple[int, int] | None = None
    table_patched = False
    table_write_offset: int | None = None
    table_raw = getattr(state, 'gba_officer_runtime_b_table_raw', b'') if state is not None else b''
    if isinstance(table_raw, memoryview):
        table_raw = table_raw.tobytes()
    elif isinstance(table_raw, bytearray):
        table_raw = bytes(table_raw)
    if table_raw:
        if not isinstance(table_raw, bytes):
            raise ValueError('0x0805A7C4 runtime-B table mirror must be bytes')
        table_write_offset = (selected_id - 1) * 0x1C
        if len(table_raw) < table_write_offset + 0x1C:
            raise ValueError('0x0805A7C4 runtime-B table mirror is truncated')
        table = bytearray(table_raw)
        table_before_xy = (int(table[table_write_offset + 0x0A]), int(table[table_write_offset + 0x0B]))
        table[table_write_offset + 0x0A] = xi & 0xFF
        table[table_write_offset + 0x0B] = yi & 0xFF
        state.gba_officer_runtime_b_table_raw = bytes(table)
        table_patched = True
    return {
        'setter_addr': GBA_BATTLE_RUNTIME_XY_WRITE_ADDR,
        'officer_id': int(selected_id),
        'before_xy': tuple(int(v) for v in before_xy),
        'after_xy': (int(xi), int(yi)),
        'record_before_xy': record_before_xy,
        'record_patched': bool(record_patched),
        'table_before_xy': table_before_xy,
        'table_write_offset': table_write_offset,
        'table_patched': bool(table_patched),
    }


def _battle_side_for_unit(battle: Any, unit: Any) -> int:
    if unit is None:
        return -1
    try:
        force_id = int(getattr(unit, 'force_id', -1))
    except Exception:
        force_id = -1
    if battle is not None and force_id >= 0:
        try:
            if force_id == int(getattr(battle, 'attacker_force_id', -1)):
                return 0
            if force_id == int(getattr(battle, 'defender_force_id', -2)):
                return 1
        except Exception:
            pass
    for attr in ('entry_battle_class', 'battle_entry_battle_class', 'battle_class'):
        try:
            battle_class = int(getattr(unit, attr))
        except Exception:
            continue
        if battle_class >= 0:
            return 0 if battle_class <= 2 else 1
    try:
        flags1a = int(getattr(unit, 'battle_runtime_flags1a'))
    except Exception:
        flags1a = -1
    if flags1a < 0:
        try:
            snapshot = getattr(unit, 'runtime_shell_snapshot', {}) or {}
            flags1a = int(snapshot.get('flags1a', -1)) if isinstance(snapshot, Mapping) else -1
        except Exception:
            flags1a = -1
    if flags1a >= 0:
        battle_class = ((flags1a >> 8) & 0x07) - 1
        if battle_class >= 0:
            return 0 if battle_class <= 2 else 1
    for attr in ('battle_side', 'side'):
        try:
            return int(getattr(unit, attr))
        except Exception:
            pass
    try:
        snapshot = getattr(unit, 'runtime_shell_snapshot', {}) or {}
        if isinstance(snapshot, Mapping):
            side = int(snapshot.get('side', -1))
            if side >= 0:
                return side
    except Exception:
        pass
    return -1


def _occupants_from_state(state: Any, selected_officer_id: int | None = None) -> dict[tuple[int, int], GbaBattleRouteOccupant]:
    battle = getattr(state, 'battle', None) if state is not None else None
    occupants = gba_battle_route_occupants_from_officers(list(getattr(state, 'officers', []) or []))
    if battle is not None:
        for unit in list(getattr(battle, 'units', []) or []):
            x = int(getattr(unit, 'x', -1))
            y = int(getattr(unit, 'y', -1))
            if not gba_battle_route_valid_cell(x, y):
                continue
            oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
            side = _battle_side_for_unit(battle, unit)
            occupants[(x, y)] = GbaBattleRouteOccupant(
                officer_id=oid,
                side=side,
                tag=int(getattr(unit, 'unit_type', 0)),
                troops=int(getattr(unit, 'soldiers', getattr(unit, 'troop_count', 0))),
                x=x,
                y=y,
            )
    return occupants


def gba_battle_step_cost(
    low_layer: bytes | bytearray | memoryview | Sequence[int] | None,
    x: int,
    y: int,
) -> dict[str, int | bool]:
    """``0x0802E2A4`` terrain step-cost lookup over the GBA low layer."""
    if not gba_battle_route_valid_cell(int(x), int(y)):
        return {'ok': False, 'x': int(x), 'y': int(y), 'terrain_lo': 0, 'cost': 0xFFFF, 'step_cost_addr': GBA_BATTLE_STEP_COST_ADDR}
    layer = _layer_bytes(low_layer)
    terrain_lo = int(gba_battle_low_code_at(layer, int(x), int(y))) & 0x0F
    cost = int(gba_battle_terrain_cost_for_code(terrain_lo))
    return {
        'ok': cost != GBA_BATTLE_BLOCKED_COST,
        'x': int(x),
        'y': int(y),
        'terrain_lo': terrain_lo,
        'cost': 0xFFFF if cost == GBA_BATTLE_BLOCKED_COST else cost,
        'step_cost_addr': GBA_BATTLE_STEP_COST_ADDR,
    }


def _fire_or_cell_blocked(blocked_cells: Any, x: int, y: int) -> bool:
    if blocked_cells is None:
        return False
    idx = gba_battle_cell_index(x, y)
    if isinstance(blocked_cells, (bytes, bytearray, memoryview)):
        raw = bytes(blocked_cells)
        return idx // 8 < len(raw) and bool(raw[idx // 8] & (1 << (idx % 8)))
    try:
        return (int(x), int(y)) in blocked_cells or idx in blocked_cells  # type: ignore[operator]
    except Exception:
        return False


def gba_battle_direct_move_accept_shell(
    low_layer: bytes | bytearray | memoryview | Sequence[int] | None,
    x: int,
    y: int,
    *,
    selected_tag: int = 0,
    high_layer: bytes | bytearray | memoryview | Sequence[int] | None = None,
    blocked_cells: Any = None,
    occupied_cells: Any = None,
    direct_gate_open: bool = False,
    naval_special_ok: bool = False,
    selected_has_busy_gate: bool = False,
    current_battle_gate_active: bool | None = None,
    target_gate_ok: bool = True,
    selected_gate_ok: bool = True,
) -> dict[str, Any]:
    """Modeled ``0x0802FFD0(x, y)`` direct-move predicate."""
    xi, yi = int(x), int(y)
    if not gba_battle_route_valid_cell(xi, yi):
        return {'ok': False, 'reason': 'invalid_cell', 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR}
    layer = _layer_bytes(low_layer)
    lo = int(gba_battle_low_code_at(layer, xi, yi)) & 0x0F
    step = gba_battle_step_cost(layer, xi, yi)
    if not bool(step.get('ok', False)):
        return {'ok': False, 'reason': 'blocked_terrain', 'terrain_lo': lo, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR}
    if _fire_or_cell_blocked(blocked_cells, xi, yi):
        return {'ok': False, 'reason': '0x0803E8EC_cell_blocked', 'terrain_lo': lo, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR}
    if _fire_or_cell_blocked(occupied_cells, xi, yi):
        return {'ok': False, 'reason': '0x0803E028_occupied', 'terrain_lo': lo, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR}

    # Native 0x0802FFD0 current-battle gate:
    #   if 0x0803EFBC() == 0: return 1
    #   otherwise require target/selected special gates before the hi/tag cases.
    # ``direct_gate_open`` is retained as the old call-site alias for the
    # gate-inactive branch.
    gate_active = bool(current_battle_gate_active) if current_battle_gate_active is not None else (not bool(direct_gate_open))
    if not gate_active:
        return {
            'ok': True,
            'reason': '0x0803EFBC_current_battle_gate_inactive',
            'terrain_lo': lo,
            'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR,
            'current_battle_gate_addr': GBA_BATTLE_DIRECT_MOVE_CURRENT_GATE_ADDR,
            'native_current_battle_gate_pending': False,
        }
    if not bool(target_gate_ok):
        return {'ok': False, 'reason': '0x0804D92C_target_gate_rejected', 'terrain_lo': lo, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR, 'native_current_battle_gate_pending': False}
    if not bool(selected_gate_ok):
        return {'ok': False, 'reason': '0x0804D9A0_selected_gate_rejected', 'terrain_lo': lo, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR, 'native_current_battle_gate_pending': False}

    hi = 0
    if high_layer is not None:
        hraw = _layer_bytes(high_layer, fill=0)
        hi = int(hraw[gba_battle_cell_index(xi, yi)]) & 0x0F
    tag = int(selected_tag) & 0xFF
    if tag == 5 and hi == 1:
        return {'ok': True, 'reason': 'tag5_hi1_native_special_case', 'terrain_lo': lo, 'terrain_hi': hi, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR, 'native_current_battle_gate_pending': False}
    if tag == 1 and hi == 5 and bool(naval_special_ok) and not bool(selected_has_busy_gate):
        return {
            'ok': True,
            'reason': 'tag1_hi5_gate_state_special_case',
            'terrain_lo': lo,
            'terrain_hi': hi,
            'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR,
            'gate_state_getter_addr': GBA_BATTLE_DIRECT_MOVE_NAVAL_SPECIAL_GATE_ADDR,
            'busy_gate_addr': GBA_BATTLE_DIRECT_MOVE_BUSY_GATE_ADDR,
            'native_current_battle_gate_pending': False,
        }
    return {'ok': False, 'reason': 'current_battle_gate_special_case_rejected', 'terrain_lo': lo, 'terrain_hi': hi, 'direct_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR, 'native_current_battle_gate_pending': False}


def gba_battle_move_reachability(
    low_layer: bytes | bytearray | memoryview | Sequence[int] | None,
    route_score_grid: Sequence[int] | None,
    current_x: int,
    current_y: int,
    target_x: int,
    target_y: int,
    readiness: int,
    *,
    direct_info: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Selected-unit clicked-cell predicate ``0x080300E0``."""
    cx, cy, tx, ty = int(current_x), int(current_y), int(target_x), int(target_y)
    if (tx, ty) == (cx, cy):
        return {'ok': False, 'reason': 'same_cell', 'reachability_predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR}
    if not gba_battle_route_valid_cell(tx, ty):
        return {'ok': False, 'reason': 'invalid_target_cell', 'reachability_predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR}
    if direct_info and bool(direct_info.get('ok', False)):
        step = gba_battle_step_cost(low_layer, tx, ty)
        return {
            'ok': bool(step.get('ok', False)),
            'reason': 'direct_move_predicate' if bool(step.get('ok', False)) else 'direct_move_target_blocked',
            'route_score': 0 if bool(step.get('ok', False)) else GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL,
            'readiness': int(readiness),
            'reachability_predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR,
        }
    grid = tuple(int(v) & 0xFFFF for v in (route_score_grid or ()))
    if len(grid) < GBA_BATTLE_CELL_COUNT:
        return {'ok': False, 'reason': 'route_score_grid_missing', 'route_score': GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL, 'readiness': int(readiness), 'reachability_predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR}
    score = int(grid[gba_battle_route_cell_index(tx, ty)]) & 0xFFFF
    ok = score not in (GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL, GBA_BATTLE_ROUTE_SCORE_BLOCKED_SENTINEL) and score <= max(0, int(readiness))
    return {'ok': bool(ok), 'reason': 'route_score_le_readiness' if ok else 'route_score_unreachable_or_too_expensive', 'route_score': score, 'readiness': int(readiness), 'reachability_predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR}


def _persist_route_work_0802e7e4(
    battle: Any,
    route_build: Mapping[str, Any],
    *,
    source: str,
) -> dict[str, Any]:
    """Persist the native ``0x0200F03C``/``0x0200F1F6`` route-build outputs."""
    if battle is None:
        raise ValueError(f'{source} -> 0x0802E7E4 requires a materialized BattleState')
    score_after = tuple(int(value) & 0xFFFF for value in tuple(route_build.get('score_grid', ()) or ()))
    if len(score_after) != GBA_BATTLE_CELL_COUNT:
        raise ValueError(
            f'{source} -> 0x0802E7E4 route-score grid must contain '
            f'{GBA_BATTLE_CELL_COUNT} u16 entries, got {len(score_after)}'
        )
    work_after = dict(route_build.get('work', {}) or {})
    if not work_after:
        raise ValueError(f'{source} -> 0x0802E7E4 route-work snapshot is missing')
    score_before = tuple(int(value) & 0xFFFF for value in tuple(getattr(battle, 'route_score_grid', ()) or ()))
    work_before = dict(getattr(battle, 'route_work_snapshot', {}) or {})
    changed = tuple(
        index
        for index in range(GBA_BATTLE_CELL_COUNT)
        if len(score_before) != GBA_BATTLE_CELL_COUNT or score_before[index] != score_after[index]
    )
    battle.route_score_grid = score_after
    battle.route_work_snapshot = work_after
    battle.last_route_build = dict(route_build)
    return {
        'route_builder_addr': GBA_BATTLE_ROUTE_BUILDER_ADDR,
        'route_score_grid_base': 0x0200F03C,
        'route_score_grid_count': GBA_BATTLE_CELL_COUNT,
        'route_work_base': 0x0200F1F6,
        'source': str(source),
        'score_grid_materialized_before': len(score_before) == GBA_BATTLE_CELL_COUNT,
        'score_grid_changed_indices': changed,
        'route_work_before': work_before,
        'route_work_after': work_after,
        'route_work_cleanup_calls': (),
        'route_work_cleanup_executed': False,
    }


def _persist_reverse_dir_work_0802f9a4(
    battle: Any,
    reverse_path: Mapping[str, Any],
    *,
    source: str,
) -> dict[str, Any]:
    """Persist the native ``0x0200F3C4[0x14]`` reverse-direction output."""
    if battle is None:
        raise ValueError(f'{source} -> 0x0802F9A4 requires a materialized BattleState')
    dirs_after = tuple(int(value) & 0xFF for value in tuple(reverse_path.get('reverse_dir_buffer', ()) or ()))
    if len(dirs_after) != GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE:
        raise ValueError(
            f'{source} -> 0x0802F9A4 reverse-dir buffer must contain '
            f'{GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE} bytes, got {len(dirs_after)}'
        )
    dirs_before = tuple(int(value) & 0xFF for value in tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()))
    changed = tuple(
        index
        for index in range(GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE)
        if len(dirs_before) != GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE
        or dirs_before[index] != dirs_after[index]
    )
    battle.route_reverse_dir_buffer = dirs_after
    battle.last_reverse_path = dict(reverse_path)
    return {
        'reverse_path_addr': GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR,
        'reverse_dir_buffer_base': 0x0200F3C4,
        'reverse_dir_buffer_size': GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
        'source': str(source),
        'reverse_dir_materialized_before': len(dirs_before) == GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
        'reverse_dir_changed_indices': changed,
        'route_work_cleanup_calls': (),
        'route_work_cleanup_executed': False,
    }


def gba_battle_move_target_candidates(
    state: Any,
    selected_officer_id: int,
    *,
    move_budget: int | None = None,
    mode: int = 2,
    rng_like: Any | None = None,
    persist_route_work: bool = False,
) -> dict[str, Any]:
    """Build the CLI-visible list of cells the selected unit can move to."""
    selected = _find_officer(state, int(selected_officer_id))
    if selected is None:
        return {'ok': False, 'reason': 'selected officer not found', 'candidates': ()}
    battle = getattr(state, 'battle', None) if state is not None else None
    unit = _find_battle_unit(battle, int(selected_officer_id))
    low = _layer_bytes(getattr(battle, 'terrain_low_layer', b'') if battle is not None else b'')
    high = getattr(battle, 'terrain_high_layer', None) if battle is not None else None
    fire = getattr(battle, 'fire_bitmap', getattr(battle, 'fire_cells', None)) if battle is not None else None
    sx, sy = _selected_xy(selected, battle)
    readiness = _selected_readiness(selected, unit, move_budget)
    if not gba_battle_route_valid_cell(sx, sy):
        return {
            'ok': False,
            'reason': 'selected officer has invalid battle xy',
            'selected_officer_id': int(selected_officer_id),
            'start_x': int(sx),
            'start_y': int(sy),
            'readiness': int(readiness),
            'candidates': (),
        }

    selected_tag = int(getattr(selected, 'battle_runtime_unit_type_code', getattr(unit, 'unit_type', 0)))
    occupants = _occupants_from_state(state, int(selected_officer_id))
    work = gba_battle_build_route_work_from_officer(selected, mode=mode, move_budget=readiness)
    route_rng_before = int(rng_like.get_seed32()) if rng_like is not None and hasattr(rng_like, 'get_seed32') else None
    route = gba_battle_build_route_score_grid(
        low,
        sx,
        sy,
        work,
        mode=mode,
        move_budget=readiness,
        occupants=occupants,
        fire_cells=fire,
        rng=rng_like,
    )
    route_rng_after = int(rng_like.get_seed32()) if rng_like is not None and hasattr(rng_like, 'get_seed32') else None
    route_state_write = (
        _persist_route_work_0802e7e4(battle, route.as_dict(), source='0x0804BBF0')
        if bool(persist_route_work)
        else {}
    )
    grid = tuple(int(v) & 0xFFFF for v in tuple(route.score_grid or ()))
    candidates: list[dict[str, Any]] = []
    for y in range(GBA_BATTLE_HEIGHT):
        for x in range(GBA_BATTLE_WIDTH):
            if (x, y) == (sx, sy) or not gba_battle_route_valid_cell(x, y):
                continue
            idx = gba_battle_route_cell_index(x, y)
            route_score = int(grid[idx]) if idx < len(grid) else GBA_BATTLE_ROUTE_SCORE_INIT_SENTINEL
            gate_args = _direct_move_gate_args(battle, selected)
            direct = gba_battle_direct_move_accept_shell(
                low,
                x,
                y,
                selected_tag=selected_tag,
                high_layer=high,
                blocked_cells=fire,
                occupied_cells=occupants,
                direct_gate_open=False,
                current_battle_gate_active=bool(getattr(battle, 'current_battle_gate_active', getattr(battle, 'direct_move_current_gate_active', False))) if battle is not None else True,
                target_gate_ok=not bool(getattr(battle, 'direct_move_target_gate_blocked', False)) if battle is not None else True,
                selected_gate_ok=not bool(getattr(battle, 'direct_move_selected_gate_blocked', False)) if battle is not None else True,
                naval_special_ok=bool(gate_args.get('naval_special_ok', False)),
                selected_has_busy_gate=bool(gate_args.get('selected_has_busy_gate', False)),
            )
            if bool(direct.get('ok', False)):
                direct = {**dict(direct), **dict(gate_args)}
            direct_for_reach = direct if bool(direct.get('ok', False)) else None
            reach = gba_battle_move_reachability(low, grid, sx, sy, x, y, readiness, direct_info=direct_for_reach)
            if not bool(reach.get('ok', False)):
                continue
            reverse = gba_battle_reverse_path_dirs(grid, x, y, sx, sy, low_layer=low)
            if not direct_for_reach and (bool(reverse.unreachable) or int(reverse.step_index) == 0xFFFF):
                continue
            step = gba_battle_step_cost(low, x, y)
            if not bool(step.get('ok', False)):
                continue
            occ = occupants.get((x, y))
            occ_id = int(getattr(occ, 'officer_id', -1)) if occ is not None else -1
            occ_name = ''
            if occ_id >= 0 and occ_id != int(selected_officer_id):
                off = _find_officer(state, occ_id)
                occ_name = str(getattr(off, 'name', occ_id)) if off is not None else str(occ_id)
            cost = int(reach.get('route_score', route_score) or route_score)
            if direct_for_reach:
                cost = 0
            candidates.append({
                'x': int(x),
                'y': int(y),
                'cost': max(0, int(cost)),
                'terrain_lo': int(step.get('terrain_lo', 0)),
                'occupant_id': occ_id,
                'target_name': occ_name,
                'route_score': int(route_score),
                'direct_move': bool(direct_for_reach),
                'step_count': 1 if direct_for_reach else max(0, int(reverse.step_index) + 1),
            })
    candidates.sort(key=lambda cand: (int(cand.get('cost', 0)), int(cand.get('y', 0)), int(cand.get('x', 0))))
    return {
        'ok': True,
        'reason': 'ok',
        'selected_officer_id': int(selected_officer_id),
        'selected_name': str(getattr(selected, 'name', selected_officer_id)),
        'start_x': int(sx),
        'start_y': int(sy),
        'readiness': int(readiness),
        'candidates': tuple(candidates),
        'route_build': route.as_dict(),
        'route_state_write': dict(route_state_write),
        'route_rng_trace': {
            'seed_before': route_rng_before,
            'seed_after': route_rng_after,
            'rand6_calls': 20 if rng_like is not None else 0,
            'direction_shuffle_addr': 0x0802E0D4,
        },
    }




# ---------------------------------------------------------------------------
# Cell-bit carry / hidden-marker / optional attack prompt tails
# ---------------------------------------------------------------------------


def _bitmap_get(bitmap: Any, x: int, y: int) -> bool:
    if not gba_battle_route_valid_cell(int(x), int(y)):
        return False
    idx = gba_battle_cell_index(int(x), int(y))
    if isinstance(bitmap, (bytes, bytearray, memoryview)):
        raw = bytes(bitmap)
        return idx // 8 < len(raw) and bool(raw[idx // 8] & (1 << (idx % 8)))
    try:
        return (int(x), int(y)) in bitmap or idx in bitmap  # type: ignore[operator]
    except Exception:
        return False


def _bitmap_set(bitmap: Any, x: int, y: int, onoff: bool) -> Any:
    idx = gba_battle_cell_index(int(x), int(y))
    if isinstance(bitmap, bytearray):
        raw = bitmap
        if idx // 8 >= len(raw):
            raw.extend(bytes(idx // 8 + 1 - len(raw)))
        if bool(onoff):
            raw[idx // 8] |= (1 << (idx % 8))
        else:
            raw[idx // 8] &= ~(1 << (idx % 8)) & 0xFF
        return raw
    if isinstance(bitmap, (bytes, memoryview)):
        raw = bytearray(bytes(bitmap))
        if idx // 8 >= len(raw):
            raw.extend(bytes(idx // 8 + 1 - len(raw)))
        if bool(onoff):
            raw[idx // 8] |= (1 << (idx % 8))
        else:
            raw[idx // 8] &= ~(1 << (idx % 8)) & 0xFF
        return bytes(raw)
    try:
        cells = set(bitmap or [])
    except Exception:
        cells = set()
    key = (int(x), int(y))
    if bool(onoff):
        cells.add(key)
    else:
        cells.discard(key)
        cells.discard(idx)
    return tuple(sorted(cells))


def _battle_cell_bitmap(battle: Any) -> Any:
    if battle is None:
        return None
    primary = getattr(battle, 'battle_cell_bitmap', None)
    if isinstance(primary, (bytes, bytearray, memoryview)) and any(bytes(primary)):
        return primary
    if primary not in (None, (), [], set()) and not isinstance(primary, (bytes, bytearray, memoryview)):
        return primary
    return getattr(battle, 'fire_bitmap', getattr(battle, 'fire_cells', primary))


def _store_battle_cell_bitmap(battle: Any, bitmap: Any) -> None:
    if battle is None:
        return
    if hasattr(battle, 'battle_cell_bitmap'):
        try:
            battle.battle_cell_bitmap = bitmap
        except Exception:
            pass
    if hasattr(battle, 'fire_bitmap') and isinstance(bitmap, (bytes, bytearray, memoryview)):
        try:
            battle.fire_bitmap = bytearray(bytes(bitmap))
        except Exception:
            pass
    if hasattr(battle, 'fire_cells'):
        try:
            if isinstance(bitmap, (bytes, bytearray, memoryview)):
                raw = bytes(bitmap)
                cells = []
                for idx in range(GBA_BATTLE_CELL_COUNT):
                    if idx // 8 < len(raw) and (raw[idx // 8] & (1 << (idx % 8))):
                        cells.append((idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH))
                battle.fire_cells = tuple(cells)
            else:
                battle.fire_cells = tuple(bitmap or ())
        except Exception:
            pass


def _battle_hidden_marker_cells(battle: Any) -> set[tuple[int, int]]:
    if battle is None:
        return set()
    raw = getattr(battle, 'hidden_marker_cells', getattr(battle, 'hidden_block_cells', ()))
    out: set[tuple[int, int]] = set()
    try:
        for cell in raw or ():
            if isinstance(cell, (tuple, list)) and len(cell) >= 2:
                out.add((int(cell[0]), int(cell[1])))
            else:
                idx = int(cell)
                out.add((idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH))
    except Exception:
        pass
    return {xy for xy in out if gba_battle_route_valid_cell(xy[0], xy[1])}


def _store_hidden_marker_cells(battle: Any, cells: set[tuple[int, int]]) -> None:
    if battle is None:
        return
    payload = tuple(sorted((int(x), int(y)) for x, y in cells if gba_battle_route_valid_cell(x, y)))
    for attr in ('hidden_marker_cells', 'hidden_block_cells'):
        if hasattr(battle, attr):
            try:
                setattr(battle, attr, payload)
            except Exception:
                pass


def _battle_side_truthy(state: Any, selected_officer_id: int) -> bool:
    try:
        try:
            from battle_contact import _find_officer as _c_find, _find_battle_unit as _c_unit, _battle_side as _c_side  # type: ignore
        except Exception:
            from .battle_contact import _find_officer as _c_find, _find_battle_unit as _c_unit, _battle_side as _c_side  # type: ignore
        off = _c_find(state, int(selected_officer_id))
        unit = _c_unit(state, int(selected_officer_id))
        return int(_c_side(state, off, unit)) != 0
    except Exception:
        off = _find_officer(state, int(selected_officer_id))
        return int(getattr(off, 'force_id', 0)) != 0 if off is not None else False


def _apply_cell_bit_and_hidden_marker_tail(
    state: Any,
    selected_officer_id: int,
    from_x: int,
    from_y: int,
    to_x: int,
    to_y: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Model the in-step 0x0803E8EC/0x0803E968 and hidden-marker tails.

    Native flow carries a cell bit from the old cell to the new cell only when
    the current-cell bit is set and the 0x0803EF78 global gate is enabled.  It
    also clears a family-1 hidden marker at the destination when the selected
    unit is on the side accepted by 0x0805BD48.
    """
    battle = getattr(state, 'battle', None) if state is not None else None
    gate = bool(getattr(battle, 'cell_bit_carry_gate', getattr(battle, 'battle_cell_bit_carry_gate', True))) if battle is not None else False
    bitmap = _battle_cell_bitmap(battle)
    had_bit = _bitmap_get(bitmap, int(from_x), int(from_y)) if bitmap is not None else False
    carried = False
    if bitmap is not None and gate and had_bit:
        bitmap = _bitmap_set(bitmap, int(from_x), int(from_y), False)
        bitmap = _bitmap_set(bitmap, int(to_x), int(to_y), True)
        _store_battle_cell_bitmap(battle, bitmap)
        carried = True
    cell_rec = {
        'cell_bit_getter_addr': GBA_BATTLE_CELL_BIT_GETTER_ADDR,
        'cell_bit_setter_addr': GBA_BATTLE_CELL_BIT_SETTER_ADDR,
        'cell_bit_global_gate_addr': GBA_BATTLE_CELL_BIT_GLOBAL_GATE_ADDR,
        'from_x': int(from_x), 'from_y': int(from_y), 'to_x': int(to_x), 'to_y': int(to_y),
        'gate_enabled': bool(gate),
        'source_bit_before': bool(had_bit),
        'carried': bool(carried),
        'native_cell_bit_carry_pending': False,
    }

    hidden_cells = _battle_hidden_marker_cells(battle)
    hidden_gate = bool(getattr(battle, 'hidden_marker_gate', getattr(battle, 'battle_hidden_marker_gate', True))) if battle is not None else False
    dest_has_hidden = (int(to_x), int(to_y)) in hidden_cells
    side_ok = _battle_side_truthy(state, int(selected_officer_id))
    cleared = False
    if hidden_gate and dest_has_hidden and side_ok:
        hidden_cells.discard((int(to_x), int(to_y)))
        _store_hidden_marker_cells(battle, hidden_cells)
        cleared = True
    hidden_rec = {
        'hidden_marker_global_gate_addr': GBA_BATTLE_HIDDEN_MARKER_GLOBAL_GATE_ADDR,
        'hidden_marker_query_addr': GBA_BATTLE_HIDDEN_MARKER_QUERY_ADDR,
        'hidden_marker_clear_addr': GBA_BATTLE_HIDDEN_MARKER_CLEAR_ADDR,
        'x': int(to_x), 'y': int(to_y),
        'gate_enabled': bool(hidden_gate),
        'destination_marker_before': bool(dest_has_hidden),
        'selected_side_gate': bool(side_ok),
        'cleared': bool(cleared),
        'remaining_markers': tuple(sorted(hidden_cells)),
        'native_hidden_marker_transfer_pending': False,
    }
    return cell_rec, hidden_rec


def _combine_tail_records(a: dict[str, Any], b: dict[str, Any], *, key: str) -> dict[str, Any]:
    if not a:
        return dict(b)
    if not b:
        return dict(a)
    out = dict(b)
    hist = list(a.get(key, ()))
    if not hist and a:
        hist.append({k: v for k, v in a.items() if k != key})
    hist.append({k: v for k, v in b.items() if k != key})
    out[key] = tuple(hist)
    return out


def _optional_attack_prompt_from_contact(contact: Mapping[str, Any]) -> dict[str, Any]:
    attack = contact.get('attack', {}) if isinstance(contact.get('attack', {}), Mapping) else {}
    local_count = int(contact.get('local_enemy_count', attack.get('candidate_count', 0)) or 0)
    shown = local_count > 0
    accepted = bool(attack.get('ok', False))
    return {
        'prompt_text_addr': GBA_BATTLE_OPTIONAL_ATTACK_PROMPT_TEXT_ADDR,
        'move_ctx_addr': GBA_BATTLE_OPTIONAL_ATTACK_MOVE_CTX_ADDR,
        'target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
        'local_enemy_list_addr': GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR,
        'shown': bool(shown),
        'accepted': bool(accepted),
        'local_enemy_count': local_count,
        'target_id': int(attack.get('target_officer_id', -1) or -1),
        'result_family': str(contact.get('triggered_family', '')),
        'native_optional_attack_prompt_pending': False,
    }

# ---------------------------------------------------------------------------
# Post-step contact / hazard tail integration
# ---------------------------------------------------------------------------


def _auto_post_step_contact(state: Any, selected_officer_id: int, *, move_ok: bool) -> dict[str, Any]:
    """Invoke the modeled ``0x0802F754`` tail after ``0x0803090C`` movement.

    Earlier builds left this as a pending boundary even though the contact module
    already models the state-mutating local attack and engineering-hazard tails.
    The import is local so the move/route helpers remain usable in isolation.
    """
    if not bool(move_ok) or state is None:
        return {
            'ok': False,
            'auto_invoked': False,
            'reason': 'move_not_completed' if not bool(move_ok) else 'state_missing',
            'post_step_contact_addr': GBA_BATTLE_POST_STEP_CONTACT_ADDR,
            'local_target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
            'engineering_hazard_apply_addr': GBA_BATTLE_ENGINEERING_HAZARD_CONTACT_ADDR,
        }
    try:
        try:
            from battle_contact import gba_battle_post_step_contact_shell  # type: ignore
        except Exception:
            from .battle_contact import gba_battle_post_step_contact_shell  # type: ignore
        record = dict(gba_battle_post_step_contact_shell(state, int(selected_officer_id)))
    except Exception as exc:
        return {
            'ok': False,
            'auto_invoked': False,
            'reason': f'post_step_contact_import_or_execute_failed:{exc}',
            'post_step_contact_addr': GBA_BATTLE_POST_STEP_CONTACT_ADDR,
            'local_target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
            'engineering_hazard_apply_addr': GBA_BATTLE_ENGINEERING_HAZARD_CONTACT_ADDR,
        }
    record['auto_invoked'] = True
    record.setdefault('post_step_contact_addr', GBA_BATTLE_POST_STEP_CONTACT_ADDR)
    record.setdefault('local_target_chooser_addr', GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR)
    record.setdefault('engineering_hazard_apply_addr', GBA_BATTLE_ENGINEERING_HAZARD_CONTACT_ADDR)
    return record




def gba_battle_build_init_entry_tween_trace(result: GbaBattleMoveResult) -> dict[str, Any]:
    """Modeled presenter trace for `0x080BB390` init-entry movement tween.

    The native routine is visual, not a gameplay mutator.  The reconstructed
    packet records the same frame source: the accepted move steps after reverse
    direction expansion, plus start/final coordinates for direct moves.
    """
    frames: list[dict[str, Any]] = []
    for step in result.steps:
        frames.append({
            'frame': int(step.index),
            'from_x': int(step.from_x),
            'from_y': int(step.from_y),
            'to_x': int(step.to_x),
            'to_y': int(step.to_y),
            'dir_code': int(step.dir_code),
            'readiness_before': int(step.readiness_before),
            'readiness_after': int(step.readiness_after),
            'init_tween_addr': GBA_BATTLE_INIT_TWEEN_ADDR,
        })
    if not frames and bool(result.ok):
        frames.append({
            'frame': 0,
            'from_x': int(result.start_x),
            'from_y': int(result.start_y),
            'to_x': int(result.final_x),
            'to_y': int(result.final_y),
            'dir_code': 0,
            'readiness_before': int(result.initial_readiness),
            'readiness_after': int(result.remaining_readiness),
            'init_tween_addr': GBA_BATTLE_INIT_TWEEN_ADDR,
        })
    return {
        'surface_kind': 'battle_init_entry_tween_trace',
        'selected_officer_id': int(result.selected_officer_id),
        'selected_name': str(result.selected_name),
        'tween_addr': GBA_BATTLE_INIT_TWEEN_ADDR,
        'frame_count': len(frames),
        'frames': tuple(frames),
        'start_xy': (int(result.start_x), int(result.start_y)),
        'final_xy': (int(result.final_x), int(result.final_y)),
        'direct_move': bool(result.direct_move),
        'native_init_entry_tween_pending': False,
        'native_init_entry_tween_modeled': True,
    }


def _move_result_with_init_entry_tween(result: GbaBattleMoveResult) -> GbaBattleMoveResult:
    if not bool(result.ok):
        return result
    return replace(result, init_entry_tween=gba_battle_build_init_entry_tween_trace(result), native_init_entry_tween_pending=False)

def _move_result_with_auto_contact(result: GbaBattleMoveResult, state: Any) -> GbaBattleMoveResult:
    if not bool(result.ok):
        return result
    contact = _auto_post_step_contact(state, int(result.selected_officer_id), move_ok=True)
    triggered = str(contact.get('triggered_family', '') or '')
    hazard = contact.get('hazard', {}) if isinstance(contact.get('hazard', {}), dict) else {}
    optional_prompt = _optional_attack_prompt_from_contact(contact)
    return GbaBattleMoveResult(
        ok=result.ok,
        selected_officer_id=result.selected_officer_id,
        selected_name=result.selected_name,
        start_x=result.start_x,
        start_y=result.start_y,
        target_x=result.target_x,
        target_y=result.target_y,
        final_x=result.final_x,
        final_y=result.final_y,
        initial_readiness=result.initial_readiness,
        remaining_readiness=result.remaining_readiness,
        consumed_readiness=result.consumed_readiness,
        path_remaining_readiness=result.path_remaining_readiness,
        path_consumed_readiness=result.path_consumed_readiness,
        action_end_tail=dict(result.action_end_tail),
        runtime_xy_write=dict(result.runtime_xy_write),
        direct_move=result.direct_move,
        reachable=result.reachable,
        blocked_reason=result.blocked_reason,
        steps=result.steps,
        route_build=result.route_build,
        reverse_path=result.reverse_path,
        route_state_write=dict(result.route_state_write),
        post_step_contact=contact,
        post_step_contact_triggered=bool(triggered),
        engineering_hazard_auto_triggered=bool(hazard.get('triggered', False)) or triggered.startswith('engineering_hazard'),
        auto_contact_executed=True,
        special_terrain_rewrite=dict(result.special_terrain_rewrite),
        cell_bit_carry=dict(result.cell_bit_carry),
        hidden_marker_transfer=dict(result.hidden_marker_transfer),
        optional_attack_prompt=optional_prompt,
        direct_move_gate=dict(result.direct_move_gate),
        init_entry_tween=dict(result.init_entry_tween),
        selected_move_addr=result.selected_move_addr,
        direct_move_addr=result.direct_move_addr,
        direct_predicate_addr=result.direct_predicate_addr,
        reachability_predicate_addr=result.reachability_predicate_addr,
        step_cost_addr=result.step_cost_addr,
        route_builder_addr=result.route_builder_addr,
        reverse_path_addr=result.reverse_path_addr,
        runtime_xy_write_addr=result.runtime_xy_write_addr,
        readiness_get_addr=result.readiness_get_addr,
        readiness_set_addr=result.readiness_set_addr,
        native_cell_bit_carry_pending=result.native_cell_bit_carry_pending,
        native_init_entry_tween_pending=result.native_init_entry_tween_pending,
        native_post_step_contact_pending=False,
        native_optional_attack_prompt_pending=False,
        native_engineering_hazard_pending=False,
        native_special_terrain_rewrite_pending=result.native_special_terrain_rewrite_pending,
    )


def _special_terrain_hidden_blockers(battle: Any) -> set[tuple[int, int]]:
    raw = getattr(battle, 'hidden_block_cells', getattr(battle, 'special_terrain_hidden_blockers', ())) if battle is not None else ()
    out: set[tuple[int, int]] = set()
    for item in list(raw or ()):  # accepts [(x,y)] or flat indexes
        try:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                out.add((int(item[0]), int(item[1])))
            else:
                idx = int(item)
                out.add((idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH))
        except Exception:
            continue
    return out


def _special_terrain_occupants(state: Any, selected_officer_id: int) -> Mapping[tuple[int, int], GbaBattleRouteOccupant]:
    try:
        return _occupants_from_state(state, int(selected_officer_id))
    except Exception:
        return {}


def _special_terrain_write_low(battle: Any, low: bytes, changes: list[tuple[int, int, int, int]], x: int, y: int, value: int) -> bytes:
    if not gba_battle_route_valid_cell(x, y):
        return low
    idx = gba_battle_cell_index(x, y)
    if not (0 <= idx < len(low)):
        return low
    old = int(low[idx]) & 0xFF
    value_i = int(value) & 0xFF
    if old == value_i:
        return low
    buf = bytearray(low)
    buf[idx] = value_i
    changes.append((int(x), int(y), old, value_i))
    return bytes(buf)


def _special_terrain_chain_predicate_0f(
    low: bytes,
    anchor_x: int,
    anchor_y: int,
    *,
    hidden_blockers: set[tuple[int, int]] | None = None,
    occupants: Mapping[tuple[int, int], GbaBattleRouteOccupant] | None = None,
    selected_tag: int = 0,
) -> dict[str, Any]:
    """Model the safe data part of ``0x0802F06C(anchor_x, anchor_y)``."""
    hidden_blockers = hidden_blockers or set()
    occupants = occupants or {}
    if not gba_battle_route_valid_cell(anchor_x, anchor_y):
        return {'ok': False, 'reason': 'anchor_invalid'}
    if gba_battle_low_code_at(low, anchor_x, anchor_y) != 0x0F:
        return {'ok': False, 'reason': 'anchor_not_0x0F'}
    # Forward scan over raw dir 1.  Native also observes hidden marker family;
    # expose any such blockers without fabricating the missing UI overlay.
    x, y = int(anchor_x), int(anchor_y)
    forward_trace: list[tuple[int, int]] = []
    while True:
        if (x, y) in hidden_blockers:
            return {'ok': False, 'reason': 'hidden_blocker_forward', 'forward_trace': tuple(forward_trace)}
        proj = gba_battle_project_neighbor(low, x, y, 1, mode=1)
        if not bool(proj.get('ok', False)) or int(proj.get('terrain_lo', -1)) != 0x0F:
            break
        x, y = int(proj['x']), int(proj['y'])
        forward_trace.append((x, y))
    # Backward scan over raw dir 4, ending on the first non-0x0F cell.  If an
    # occupant sits there and the unit is not eligible for this special terrain,
    # native declines the trigger.  Cavalry is already screened by the caller.
    x, y = int(anchor_x), int(anchor_y)
    backward_trace: list[tuple[int, int]] = []
    while True:
        proj = gba_battle_project_neighbor(low, x, y, 4, mode=1)
        if not bool(proj.get('ok', False)) or int(proj.get('terrain_lo', -1)) != 0x0F:
            break
        x, y = int(proj['x']), int(proj['y'])
        backward_trace.append((x, y))
        if (x, y) in hidden_blockers:
            return {'ok': False, 'reason': 'hidden_blocker_backward', 'backward_trace': tuple(backward_trace)}
    occ = occupants.get((x, y))
    if occ is not None and int(selected_tag) == 1:
        return {'ok': False, 'reason': 'occupant_gate_cavalry', 'terminal_occupant_id': int(occ.officer_id)}
    return {
        'ok': True,
        'reason': '',
        'forward_trace': tuple(forward_trace),
        'backward_trace': tuple(backward_trace),
        'terminal_x': int(x),
        'terminal_y': int(y),
        'terminal_occupant_id': int(occ.officer_id) if occ is not None else -1,
        'predicate_addr': GBA_BATTLE_SPECIAL_TERRAIN_CHAIN_PREDICATE_ADDR,
        'occupant_gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_OCCUPANT_GATE_ADDR,
    }


def _special_terrain_anchor_picker_0802ef64(low: bytes, cur_x: int, cur_y: int, next_x: int, next_y: int) -> dict[str, Any]:
    """Model ``0x0802EF64`` special terrain 0x0C<->0x0F trigger-anchor picker."""
    if not (gba_battle_route_valid_cell(cur_x, cur_y) and gba_battle_route_valid_cell(next_x, next_y)):
        return {'ok': False, 'reason': 'cur_or_next_invalid', 'anchor_x': -1, 'anchor_y': -1}
    cur_lo = gba_battle_low_code_at(low, cur_x, cur_y)
    next_lo = gba_battle_low_code_at(low, next_x, next_y)
    if cur_lo == 0x0F:
        if next_lo == 0x0F:
            ok = int(cur_x) != int(next_x)
        else:
            ok = not (int(cur_x) == int(next_x) and int(cur_y) + 1 == int(next_y))
        return {
            'ok': bool(ok), 'reason': '' if ok else 'vertical_down_from_0x0F_rejected',
            'anchor_x': int(cur_x), 'anchor_y': int(cur_y), 'cur_lo': int(cur_lo), 'next_lo': int(next_lo),
            'anchor_picker_addr': GBA_BATTLE_SPECIAL_TERRAIN_ANCHOR_PICKER_ADDR,
        }
    if int(cur_y) == 0:
        return {'ok': False, 'reason': 'cur_y_zero_no_upper_anchor', 'anchor_x': -1, 'anchor_y': -1, 'cur_lo': int(cur_lo), 'next_lo': int(next_lo)}
    upper_y = int(cur_y) - 1
    if gba_battle_low_code_at(low, cur_x, upper_y) != 0x0F:
        return {'ok': False, 'reason': 'upper_cell_not_0x0F', 'anchor_x': -1, 'anchor_y': -1, 'cur_lo': int(cur_lo), 'next_lo': int(next_lo)}
    if next_lo == 0x0F:
        ok = not (int(cur_x) == int(next_x) and int(next_y) + 1 == int(cur_y))
    else:
        ok = True
    return {
        'ok': bool(ok), 'reason': '' if ok else 'vertical_up_to_0x0F_rejected',
        'anchor_x': int(cur_x), 'anchor_y': int(upper_y), 'cur_lo': int(cur_lo), 'next_lo': int(next_lo),
        'anchor_picker_addr': GBA_BATTLE_SPECIAL_TERRAIN_ANCHOR_PICKER_ADDR,
    }


def _special_terrain_rewrite_0f_to_0c(low: bytes, anchor_x: int, anchor_y: int) -> tuple[bytes, list[tuple[int, int, int, int]]]:
    """Model the mutating low-layer portion of ``0x0802F1A4``."""
    changes: list[tuple[int, int, int, int]] = []
    if not gba_battle_route_valid_cell(anchor_x, anchor_y):
        return low, changes
    x, y = int(anchor_x), int(anchor_y)
    # Native do/while over raw dir 1.
    while True:
        low = _special_terrain_write_low(None, low, changes, x, y, 0x0C)
        proj = gba_battle_project_neighbor(low, x, y, 1, mode=1)
        if not bool(proj.get('ok', False)) or int(proj.get('terrain_lo', -1)) != 0x0F:
            break
        x, y = int(proj['x']), int(proj['y'])
    # Then native scans raw dir 4 while it remains 0x0F.
    x, y = int(anchor_x), int(anchor_y)
    while True:
        proj = gba_battle_project_neighbor(low, x, y, 4, mode=1)
        if not bool(proj.get('ok', False)) or int(proj.get('terrain_lo', -1)) != 0x0F:
            break
        x, y = int(proj['x']), int(proj['y'])
        low = _special_terrain_write_low(None, low, changes, x, y, 0x0C)
    return low, changes


def _special_terrain_clear_0c_chain(low: bytes, x: int, y: int) -> tuple[bytes, list[tuple[int, int, int, int]]]:
    """Model the mutating low-layer portion of ``0x0802EE9C``."""
    changes: list[tuple[int, int, int, int]] = []
    if not gba_battle_route_valid_cell(x, y):
        return low, changes
    cx, cy = int(x), int(y)
    while True:
        low = _special_terrain_write_low(None, low, changes, cx, cy, 0x0F)
        proj = gba_battle_project_neighbor(low, cx, cy, 1, mode=1)
        if not bool(proj.get('ok', False)) or int(proj.get('terrain_lo', -1)) != 0x0C:
            break
        cx, cy = int(proj['x']), int(proj['y'])
    return low, changes


def gba_battle_special_terrain_rewrite_tail(
    state: Any,
    selected_officer_id: int,
    start_x: int,
    start_y: int,
    final_x: int,
    final_y: int,
    *,
    selected_tag: int = 0,
) -> dict[str, Any]:
    """Apply the modeled low-layer rewrite tail for special terrain ``0x0C/0x0F``.

    This is the data mutation side of ``0x0802EE18`` / ``0x0802EE9C`` and the
    complementary ``0x0802EF64 -> 0x0802F318 -> 0x0802F1A4`` chain.  Presenter
    redraw and overlay halfword clearing are reported as addresses but not
    emulated as animation.
    """
    battle = getattr(state, 'battle', None) if state is not None else None
    low = _layer_bytes(getattr(battle, 'terrain_low_layer', b'') if battle is not None else b'')
    result: dict[str, Any] = {
        'modeled': True,
        'mode': 'none',
        'selected_officer_id': int(selected_officer_id),
        'start_x': int(start_x), 'start_y': int(start_y),
        'final_x': int(final_x), 'final_y': int(final_y),
        'changed_cells': tuple(),
        'changed_count': 0,
        'gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GATE_ADDR,
        'clear_addr': GBA_BATTLE_SPECIAL_TERRAIN_CLEAR_ADDR,
        'anchor_picker_addr': GBA_BATTLE_SPECIAL_TERRAIN_ANCHOR_PICKER_ADDR,
        'trigger_wrapper_addr': GBA_BATTLE_SPECIAL_TERRAIN_TRIGGER_WRAPPER_ADDR,
        'chain_predicate_addr': GBA_BATTLE_SPECIAL_TERRAIN_CHAIN_PREDICATE_ADDR,
        'rewrite_0f_to_0c_addr': GBA_BATTLE_SPECIAL_TERRAIN_REWRITE_0F_TO_0C_ADDR,
        'trigger_effect_addr': GBA_BATTLE_SPECIAL_TERRAIN_TRIGGER_EFFECT_ADDR,
        'global_gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR,
        'busy_gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_BUSY_GATE_ADDR,
        'native_special_terrain_rewrite_pending': False,
        'native_special_terrain_presenter_pending': False,
    }
    if battle is None:
        result['reason'] = 'battle_missing'
        return result
    if not (gba_battle_route_valid_cell(final_x, final_y) and gba_battle_route_valid_cell(start_x, start_y)):
        result['reason'] = 'invalid_start_or_final_cell'
        return result
    if int(selected_tag) == 1:
        result['reason'] = 'selected_is_cavalry_0802ee18_gate'
        return result
    if bool(getattr(battle, 'special_terrain_busy', getattr(battle, 'battle_special_busy', False))):
        result['reason'] = 'busy_gate_0805bb6c'
        return result

    occupants = _special_terrain_occupants(state, int(selected_officer_id))
    hidden_blockers = _special_terrain_hidden_blockers(battle)

    # First handle the late post-step 0x0C chain clear gate.
    gate_proj = gba_battle_project_neighbor(low, int(final_x), int(final_y), 1, mode=1)
    result['gate_projection'] = dict(gate_proj)
    if bool(gate_proj.get('ok', False)) and int(gate_proj.get('terrain_lo', -1)) == 0x0C:
        new_low, changes = _special_terrain_clear_0c_chain(low, int(final_x), int(final_y))
        if changes:
            battle.terrain_low_layer = bytes(new_low)
        result.update({
            'mode': '0x0C_to_0x0F_clear',
            'reason': '',
            'changed_cells': tuple({'x': x, 'y': y, 'old': old, 'new': new} for x, y, old, new in changes),
            'changed_count': len(changes),
        })
        return result

    # Otherwise test the complementary anchor picker for 0x0F -> 0x0C trigger.
    anchor = _special_terrain_anchor_picker_0802ef64(low, int(start_x), int(start_y), int(final_x), int(final_y))
    result['anchor_picker'] = dict(anchor)
    if not bool(anchor.get('ok', False)):
        result['reason'] = str(anchor.get('reason', 'anchor_picker_rejected'))
        return result
    pred = _special_terrain_chain_predicate_0f(
        low, int(anchor['anchor_x']), int(anchor['anchor_y']),
        hidden_blockers=hidden_blockers, occupants=occupants, selected_tag=int(selected_tag),
    )
    result['chain_predicate'] = dict(pred)
    if not bool(pred.get('ok', False)):
        result['reason'] = str(pred.get('reason', 'chain_predicate_rejected'))
        return result
    new_low, changes = _special_terrain_rewrite_0f_to_0c(low, int(anchor['anchor_x']), int(anchor['anchor_y']))
    if changes:
        battle.terrain_low_layer = bytes(new_low)
    result.update({
        'mode': '0x0F_to_0x0C_trigger',
        'reason': '',
        'changed_cells': tuple({'x': x, 'y': y, 'old': old, 'new': new} for x, y, old, new in changes),
        'changed_count': len(changes),
    })
    return result


def _move_result_with_special_terrain_rewrite(
    result: GbaBattleMoveResult,
    state: Any,
    selected: Any,
    unit: Any,
) -> GbaBattleMoveResult:
    if not bool(result.ok):
        return result
    selected_tag = int(getattr(selected, 'battle_runtime_unit_type_code', getattr(unit, 'unit_type', 0)))
    rewrite = gba_battle_special_terrain_rewrite_tail(
        state,
        int(result.selected_officer_id),
        int(result.start_x), int(result.start_y),
        int(result.final_x), int(result.final_y),
        selected_tag=selected_tag,
    )
    return replace(result, special_terrain_rewrite=dict(rewrite), native_special_terrain_rewrite_pending=False)

# ---------------------------------------------------------------------------
# Movement execution shell
# ---------------------------------------------------------------------------


def _is_neighbor_cell(low_layer: bytes, sx: int, sy: int, tx: int, ty: int) -> bool:
    for direction in range(6):
        projected = gba_battle_project_neighbor(low_layer, int(sx), int(sy), direction, mode=0)
        if not bool(projected.get('ok', False)):
            continue
        if int(projected.get('x', -1)) == int(tx) and int(projected.get('y', -1)) == int(ty):
            return True
    return False


def gba_battle_execute_selected_move(
    state: Any,
    selected_officer_id: int,
    target_x: int,
    target_y: int,
    *,
    move_budget: int | None = None,
    mode: int = 2,
    allow_direct_move: bool = False,
) -> dict[str, Any]:
    """Execute the safe subset of selected-unit move ``0x0803090C``.

    The function updates the selected officer/runtime mirror and matching
    ``BattleUnit`` coordinates.  It delegates post-step contact/hazard tails to
    the contact module and applies the modeled special-terrain 0x0C/0x0F
    rewrite data path.  UI animation/presenter details remain explicit shell
    fields in the result.
    """
    selected = _find_officer(state, int(selected_officer_id))
    if selected is None:
        result = GbaBattleMoveResult(False, int(selected_officer_id), '', -1, -1, int(target_x), int(target_y), -1, -1, 0, 0, 0, blocked_reason='selected officer not found')
        return result.as_dict()
    battle = getattr(state, 'battle', None) if state is not None else None
    unit = _find_battle_unit(battle, int(selected_officer_id))
    low = _layer_bytes(getattr(battle, 'terrain_low_layer', b'') if battle is not None else b'')
    high = getattr(battle, 'terrain_high_layer', None) if battle is not None else None
    fire = getattr(battle, 'fire_bitmap', getattr(battle, 'fire_cells', None)) if battle is not None else None
    sx, sy = _selected_xy(selected, battle)
    tx, ty = int(target_x), int(target_y)
    name = str(getattr(selected, 'name', selected_officer_id))
    readiness = _selected_readiness(selected, unit, move_budget)
    route_score_entry = tuple(int(value) & 0xFFFF for value in tuple(getattr(battle, 'route_score_grid', ()) or ()))
    route_work_entry = dict(getattr(battle, 'route_work_snapshot', {}) or {})
    reverse_dir_entry = tuple(int(value) & 0xFF for value in tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()))
    rng_seed_entry = int(rng.get_seed32())
    if not gba_battle_route_valid_cell(sx, sy):
        result = GbaBattleMoveResult(False, int(selected_officer_id), name, sx, sy, tx, ty, sx, sy, readiness, readiness, 0, blocked_reason='selected officer has invalid battle xy')
        return result.as_dict()
    if not gba_battle_route_valid_cell(tx, ty):
        result = GbaBattleMoveResult(False, int(selected_officer_id), name, sx, sy, tx, ty, sx, sy, readiness, readiness, 0, blocked_reason='target cell invalid')
        return result.as_dict()

    selected_tag = int(getattr(selected, 'battle_runtime_unit_type_code', getattr(unit, 'unit_type', 0)))
    occupants = _occupants_from_state(state, int(selected_officer_id))
    gate_args = _direct_move_gate_args(battle, selected)
    direct = gba_battle_direct_move_accept_shell(
        low, tx, ty,
        selected_tag=selected_tag,
        high_layer=high,
        blocked_cells=fire,
        occupied_cells=occupants,
        direct_gate_open=bool(allow_direct_move),
        current_battle_gate_active=bool(getattr(battle, 'current_battle_gate_active', getattr(battle, 'direct_move_current_gate_active', False))) if battle is not None else (not bool(allow_direct_move)),
        target_gate_ok=not bool(getattr(battle, 'direct_move_target_gate_blocked', False)) if battle is not None else True,
        selected_gate_ok=not bool(getattr(battle, 'direct_move_selected_gate_blocked', False)) if battle is not None else True,
        naval_special_ok=bool(gate_args.get('naval_special_ok', False)),
        selected_has_busy_gate=bool(gate_args.get('selected_has_busy_gate', False)),
    )
    if bool(direct.get('ok', False)):
        direct = {**dict(direct), **dict(gate_args)}
        step_info = gba_battle_step_cost(low, tx, ty)
        terrain_lo = int(step_info.get('terrain_lo', 0))
        xy_write = _set_selected_xy(state, selected, unit, tx, ty)
        _set_selected_readiness(selected, unit, readiness)
        step = GbaBattleMoveStep(0, 0, sx, sy, tx, ty, terrain_lo, 0, step_cost=0, readiness_before=readiness, readiness_after=readiness)
        action_end = _apply_selected_move_action_end_0805c194(state, selected, unit)
        route_state_write = {
            'route_builder_called': False,
            'reverse_path_called': False,
            'rng_seed_before': int(rng_seed_entry),
            'rng_seed_after': int(rng.get_seed32()),
            'rand6_calls': 0,
            'route_score_grid_unchanged': tuple(getattr(battle, 'route_score_grid', ()) or ()) == route_score_entry,
            'route_work_unchanged': dict(getattr(battle, 'route_work_snapshot', {}) or {}) == route_work_entry,
            'reverse_dir_buffer_unchanged': tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()) == reverse_dir_entry,
            'route_work_cleanup_calls': (),
            'route_work_cleanup_executed': False,
        }
        result = GbaBattleMoveResult(
            True, int(selected_officer_id), name, sx, sy, tx, ty, tx, ty,
            readiness, 0, readiness,
            path_remaining_readiness=readiness,
            path_consumed_readiness=0,
            action_end_tail=dict(action_end),
            runtime_xy_write=dict(xy_write),
            route_state_write=route_state_write,
            direct_move=True, reachable=True,
            steps=(step,), direct_move_gate=dict(direct),
            native_cell_bit_carry_pending=False,
            native_init_entry_tween_pending=False,
            native_post_step_contact_pending=False,
            native_optional_attack_prompt_pending=False,
            native_engineering_hazard_pending=False,
            native_special_terrain_rewrite_pending=False,
        )
        result_dict = result.as_dict()
        _persist_battle_move_result(state, battle, result_dict)
        return result_dict

    work = gba_battle_build_route_work_from_officer(selected, mode=mode, move_budget=readiness)
    route_rng_before = int(rng.get_seed32())
    route = gba_battle_build_route_score_grid(
        low,
        sx,
        sy,
        work,
        mode=mode,
        move_budget=readiness,
        occupants=occupants,
        fire_cells=fire,
        rng=rng,
    )
    route_rng_after = int(rng.get_seed32())
    reach = gba_battle_move_reachability(low, route.score_grid, sx, sy, tx, ty, readiness, direct_info=direct)
    reverse = gba_battle_reverse_path_dirs(route.score_grid, tx, ty, sx, sy, low_layer=low)
    route_dict = route.as_dict()
    reverse_dict = reverse.as_dict()
    route_write = _persist_route_work_0802e7e4(battle, route_dict, source='0x0803090C')
    reverse_write = _persist_reverse_dir_work_0802f9a4(battle, reverse_dict, source='0x0803090C')
    route_state_write = {
        'route_builder_called': True,
        'reverse_path_called': True,
        'rng_seed_before': int(route_rng_before),
        'rng_seed_after': int(route_rng_after),
        'rand6_calls': 20,
        'route_build_write': dict(route_write),
        'reverse_dir_write': dict(reverse_write),
        'route_work_cleanup_calls': (),
        'route_work_cleanup_executed': False,
    }

    if not bool(reach.get('ok', False)) or bool(reverse.unreachable) or int(reverse.step_index) == 0xFFFF:
        result = GbaBattleMoveResult(
            False, int(selected_officer_id), name, sx, sy, tx, ty, sx, sy,
            readiness, readiness, 0, direct_move=False, reachable=bool(reach.get('ok', False)),
            blocked_reason=str(reach.get('reason', 'reverse_path_unreachable')) if not bool(reverse.unreachable) else 'reverse_path_unreachable',
            route_build=route_dict, reverse_path=reverse_dict,
            route_state_write=route_state_write,
        )
        _persist_battle_move_result(state, battle, result.as_dict())
        return result.as_dict()

    cur_x, cur_y = sx, sy
    remaining = readiness
    steps: list[GbaBattleMoveStep] = []
    dir_buffer = tuple(int(v) & 0xFF for v in reverse.reverse_dir_buffer)
    step_index = int(reverse.step_index)
    blocked_reason = ''
    cell_carry_summary: dict[str, Any] = {}
    hidden_marker_summary: dict[str, Any] = {}
    while remaining > 0 and step_index != 0xFFFF and step_index >= 0:
        if step_index >= len(dir_buffer):
            blocked_reason = 'reverse_dir_index_out_of_range'
            break
        dir_code = int(dir_buffer[step_index]) & 0xFF
        if dir_code == 0xFF:
            blocked_reason = 'reverse_dir_buffer_ff'
            break
        proj = gba_battle_project_neighbor(low, cur_x, cur_y, dir_code, mode=0)
        if not bool(proj.get('ok', False)):
            blocked_reason = f"project_failed:{proj.get('reason','')}"
            break
        nx, ny = int(proj['x']), int(proj['y'])
        step_cost_info = gba_battle_step_cost(low, nx, ny)
        base_cost = int(step_cost_info.get('cost', 0xFFFF))
        if base_cost == 0xFFFF:
            blocked_reason = 'step_blocked_cost_0xFFFF'
            break
        occ = occupants.get((nx, ny))
        occ_id = int(occ.officer_id) if occ is not None else -1
        occ_side = int(occ.side) if occ is not None else -1
        occ_rel = 'empty'
        penalty = 0
        if occ is not None:
            if int(occ.officer_id) == int(selected_officer_id):
                occ_rel = 'self'
            else:
                selected_side = int(work.battle_side)
                if int(occ.side) != selected_side:
                    occ_rel = 'opposite_side'
                    blocked_reason = 'opposite_side_occupant_0805c68c'
                    break
                occ_rel = 'same_side'
                penalty = 1
        step_cost = base_cost + penalty
        if remaining < step_cost:
            blocked_reason = 'readiness_less_than_step_cost'
            break
        after = remaining - step_cost
        steps.append(GbaBattleMoveStep(
            index=len(steps), dir_code=dir_code,
            from_x=cur_x, from_y=cur_y, to_x=nx, to_y=ny,
            terrain_lo=int(step_cost_info.get('terrain_lo', 0)), base_cost=base_cost,
            occupant_id=occ_id, occupant_side=occ_side, occupant_relation=occ_rel,
            occupant_penalty=penalty, step_cost=step_cost,
            readiness_before=remaining, readiness_after=after,
        ))
        cur_x, cur_y = nx, ny
        remaining = after
        # Rebuild the moving unit's occupant entry so a later step does not see
        # the old position as occupied by self.
        occupants.pop((steps[-1].from_x, steps[-1].from_y), None)
        occupants[(cur_x, cur_y)] = GbaBattleRouteOccupant(
            officer_id=int(selected_officer_id), side=int(work.battle_side),
            tag=int(work.selected_unit_tag), troops=int(getattr(selected, 'battle_runtime_b12', getattr(unit, 'soldiers', 0))),
            x=cur_x, y=cur_y,
        )
        if (cur_x, cur_y) == (tx, ty):
            break
        step_index -= 1

    ok = bool(steps) and (cur_x, cur_y) == (tx, ty)
    if ok:
        for step in steps:
            cell_rec, hidden_rec = _apply_cell_bit_and_hidden_marker_tail(
                state,
                int(selected_officer_id),
                int(step.from_x),
                int(step.from_y),
                int(step.to_x),
                int(step.to_y),
            )
            cell_carry_summary = _combine_tail_records(cell_carry_summary, cell_rec, key='events')
            hidden_marker_summary = _combine_tail_records(hidden_marker_summary, hidden_rec, key='events')
        xy_write = _set_selected_xy(state, selected, unit, cur_x, cur_y)
        _set_selected_readiness(selected, unit, remaining)
    else:
        cur_x, cur_y = sx, sy
        remaining = readiness
        cell_carry_summary = {}
        hidden_marker_summary = {}
        xy_write = {}
    consumed = max(0, readiness - remaining)
    result = GbaBattleMoveResult(
        ok=ok,
        selected_officer_id=int(selected_officer_id),
        selected_name=name,
        start_x=sx,
        start_y=sy,
        target_x=tx,
        target_y=ty,
        final_x=cur_x,
        final_y=cur_y,
        initial_readiness=readiness,
        remaining_readiness=remaining,
        consumed_readiness=consumed,
        path_remaining_readiness=remaining,
        path_consumed_readiness=consumed,
        runtime_xy_write=dict(xy_write),
        direct_move=False,
        reachable=bool(reach.get('ok', False)),
        blocked_reason=blocked_reason,
        steps=tuple(steps),
        route_build=route_dict,
        reverse_path=reverse_dict,
        route_state_write=route_state_write,
        cell_bit_carry=cell_carry_summary,
        hidden_marker_transfer=hidden_marker_summary,
        direct_move_gate=dict(direct),
        native_cell_bit_carry_pending=False,
        native_optional_attack_prompt_pending=False,
    )
    result = _move_result_with_init_entry_tween(result)
    result = _move_result_with_auto_contact(result, state)
    if bool(result.ok):
        action_end = _apply_selected_move_action_end_0805c194(state, selected, unit)
        result = replace(
            result,
            remaining_readiness=0,
            consumed_readiness=int(result.initial_readiness),
            action_end_tail=dict(action_end),
        )
    result = _move_result_with_special_terrain_rewrite(result, state, selected, unit)
    result_dict = result.as_dict()
    _persist_battle_move_result(state, battle, result_dict)
    return result_dict


def _persist_battle_move_result(state: Any, battle: Any, result: dict[str, Any]) -> None:
    if battle is not None:
        try:
            battle.last_battle_move = dict(result)
            history = list(getattr(battle, 'battle_move_history', []) or [])
            history.append(dict(result))
            battle.battle_move_history = history[-32:]
            rev = result.get('reverse_path', {}) if isinstance(result.get('reverse_path', {}), dict) else {}
            if 'reverse_dir_buffer' in rev:
                battle.route_reverse_dir_buffer = tuple(int(v) & 0xFF for v in tuple(rev.get('reverse_dir_buffer', ())))
            if rev:
                battle.last_reverse_path = dict(rev)
            cell = result.get('cell_bit_carry', {}) if isinstance(result.get('cell_bit_carry', {}), dict) else {}
            if cell:
                battle.last_battle_cell_bit_carry = dict(cell)
                hist = list(getattr(battle, 'battle_cell_bit_carry_history', []) or [])
                hist.append(dict(cell))
                battle.battle_cell_bit_carry_history = hist[-32:]
            prompt = result.get('optional_attack_prompt', {}) if isinstance(result.get('optional_attack_prompt', {}), dict) else {}
            if prompt:
                battle.last_optional_attack_prompt = dict(prompt)
                phist = list(getattr(battle, 'optional_attack_prompt_history', []) or [])
                phist.append(dict(prompt))
                battle.optional_attack_prompt_history = phist[-32:]
        except Exception:
            pass
    if state is not None:
        try:
            state.gba_last_battle_move = dict(result)
            history = list(getattr(state, 'battle_move_history', []) or [])
            history.append(dict(result))
            state.battle_move_history = history[-32:]
        except Exception:
            pass


def format_gba_battle_move_result(result: Mapping[str, Any]) -> str:
    ok = bool(result.get('ok', False))
    raw_name = result.get('selected_name')
    if raw_name in ("", None, -1, "?") or isinstance(raw_name, int) or (isinstance(raw_name, str) and raw_name.strip().isdigit()):
        name = t("label.unknown_officer")
    else:
        name = str(raw_name)
    sx, sy = int(result.get('start_x', -1)), int(result.get('start_y', -1))
    tx, ty = int(result.get('target_x', -1)), int(result.get('target_y', -1))
    fx, fy = int(result.get('final_x', -1)), int(result.get('final_y', -1))
    steps = tuple(result.get('steps', ()) or ())
    if ok:
        lines = [
            t("battle.move.success", name=name, start_x=sx, start_y=sy, final_x=fx, final_y=fy),
            t(
                "battle.move.action_change",
                before=int(result.get('initial_readiness', 0)),
                after=int(result.get('remaining_readiness', 0)),
                cost=int(result.get('consumed_readiness', 0)),
                steps=len(steps),
            ),
        ]
        contact = result.get('post_step_contact', {}) if isinstance(result.get('post_step_contact', {}), Mapping) else {}
        if bool(result.get('post_step_contact_triggered', False)) and contact:
            from battle_contact import format_gba_battle_contact_result
            lines.append(format_gba_battle_contact_result(contact))
    else:
        reason = _battle_move_blocked_reason_label(str(result.get('blocked_reason', '')))
        lines = [
            t("battle.move.failed", name=name, target_x=tx, target_y=ty),
            t("battle.move.blocked_reason", reason=reason),
        ]
    return "\n".join(lines)


def _battle_move_blocked_reason_label(reason: str) -> str:
    key = str(reason or '').strip()
    mapping = {
        'selected officer not found': 'battle.move.reason.no_officer',
        'selected officer has invalid battle xy': 'battle.move.reason.invalid_position',
        'target cell invalid': 'battle.move.reason.invalid_target',
        'direct target blocked or exceeds readiness': 'battle.move.reason.exceeds_action',
        'route_score_grid_missing': 'battle.move.reason.no_route',
        'route_score_unreachable_or_too_expensive': 'battle.move.reason.unreachable',
        'reverse_path_unreachable': 'battle.move.reason.unreachable',
        'reverse_dir_index_out_of_range': 'battle.move.reason.no_route',
        'reverse_dir_buffer_ff': 'battle.move.reason.no_route',
        'step_blocked_cost_0xFFFF': 'battle.move.reason.blocked',
        'readiness_less_than_step_cost': 'battle.move.reason.exceeds_action',
    }
    if key.startswith('project_failed:'):
        return t('battle.move.reason.no_route')
    return t(mapping.get(key, 'battle.move.reason.blocked'))


def gba_battle_move_runtime_surface() -> dict[str, Any]:
    return {
        'selected_move_addr': GBA_BATTLE_SELECTED_MOVE_ADDR,
        'direct_move_addr': GBA_BATTLE_DIRECT_MOVE_ADDR,
        'direct_move_predicate_addr': GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR,
        'reachability_predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR,
        'step_cost_addr': GBA_BATTLE_STEP_COST_ADDR,
        'route_builder_addr': GBA_BATTLE_ROUTE_BUILDER_ADDR,
        'reverse_path_addr': GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR,
        'reverse_dir_buffer_size': GBA_BATTLE_ROUTE_REVERSE_DIR_BUFFER_SIZE,
        'post_step_contact_addr': GBA_BATTLE_POST_STEP_CONTACT_ADDR,
        'local_enemy_list_addr': GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR,
        'local_target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
        'runtime_xy_write_addr': GBA_BATTLE_RUNTIME_XY_WRITE_ADDR,
        'init_tween_addr': GBA_BATTLE_INIT_TWEEN_ADDR,
        'readiness_get_addr': GBA_BATTLE_READINESS_GET_ADDR,
        'readiness_set_addr': GBA_BATTLE_READINESS_SET_ADDR,
        'special_terrain_gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GATE_ADDR,
        'special_terrain_clear_addr': GBA_BATTLE_SPECIAL_TERRAIN_CLEAR_ADDR,
        'engineering_hazard_contact_addr': GBA_BATTLE_ENGINEERING_HAZARD_CONTACT_ADDR,
        'battle_move_surfaces_modeled': True,
        'native_post_step_contact_pending': False,
        'post_step_contact_auto_integrated': True,
        'native_engineering_hazard_pending': False,
        'engineering_hazard_auto_integrated': True,
        'native_optional_attack_prompt_pending': False,
        'optional_attack_prompt_modeled': True,
        'optional_attack_prompt_text_addr': GBA_BATTLE_OPTIONAL_ATTACK_PROMPT_TEXT_ADDR,
        'native_cell_bit_carry_pending': False,
        'cell_bit_carry_modeled': True,
        'cell_bit_setter_addr': GBA_BATTLE_CELL_BIT_SETTER_ADDR,
        'native_init_entry_tween_pending': False,
        'init_entry_tween_modeled': True,
        'native_current_battle_gate_pending': False,
        'direct_move_current_gate_modeled': True,
        'direct_move_current_gate_addr': GBA_BATTLE_DIRECT_MOVE_CURRENT_GATE_ADDR,
        'hidden_marker_transfer_modeled': True,
        'hidden_marker_clear_addr': GBA_BATTLE_HIDDEN_MARKER_CLEAR_ADDR,
        'native_special_terrain_rewrite_pending': False,
        'special_terrain_rewrite_modeled': True,
        'special_terrain_anchor_picker_addr': GBA_BATTLE_SPECIAL_TERRAIN_ANCHOR_PICKER_ADDR,
        'special_terrain_chain_predicate_addr': GBA_BATTLE_SPECIAL_TERRAIN_CHAIN_PREDICATE_ADDR,
        'special_terrain_rewrite_0f_to_0c_addr': GBA_BATTLE_SPECIAL_TERRAIN_REWRITE_0F_TO_0C_ADDR,
    }


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_') or name.startswith('format_gba_battle_')]
