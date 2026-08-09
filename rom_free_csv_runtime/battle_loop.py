"""GBA local-war battle scene main loop for Sangokushi IV.

This module closes the previous `native_battle_body_pending` handoff boundary at
`0x080B9EC8`: after the GBA war-launch packet, the Python port can now
materialize a live `BattleState`, run tactical rounds through the traced local
battle helpers, determine victory/timeout, and apply a strategic city-settlement
tail.

The implemented gameplay path is built from the confirmed local battle helpers
already present in the project:

- runtime-B XY/troop/unit projection from `battle_init.py`
- hex projection / terrain gates from `battle_route.py` and
  `battle_move.py`
- local attack, ranged, assault, cooperative and battle-stratagem command
  surfaces from `battle_contact.py`
- GBA weather/wind and terrain state already attached to `BattleState`

UI/OAM/presenter byte-perfect details remain in the presenter audit items, but
the gameplay body is no longer a PASS/pending boundary.
"""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
import math
from typing import Any, Iterable, Mapping, Sequence

from .localization import t

try:  # package layout
    from .structures import (
        GameState, BattleState, BattleUnit, City, Force, Officer,
        GBA_RUNTIME_FLAG_BATTLE_SCENE_HANDOFF,
    )
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from structures import (  # type: ignore
        GameState, BattleState, BattleUnit, City, Force, Officer,
        GBA_RUNTIME_FLAG_BATTLE_SCENE_HANDOFF,
    )

try:
    from .battle_route import gba_battle_project_neighbor, gba_battle_route_valid_cell
    from .battle_terrain import GBA_BATTLE_WIDTH, GBA_BATTLE_HEIGHT, GBA_BATTLE_CELL_COUNT, GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT, GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE, gba_battle_cell_blocked, gba_battle_hex_distance, gba_battle_low_code_at, gba_battle_terrain_cost_for_code
except Exception:  # pragma: no cover
    from battle_route import gba_battle_project_neighbor, gba_battle_route_valid_cell  # type: ignore
    from battle_terrain import GBA_BATTLE_WIDTH, GBA_BATTLE_HEIGHT, GBA_BATTLE_CELL_COUNT, GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT, GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE, gba_battle_cell_blocked, gba_battle_hex_distance, gba_battle_low_code_at, gba_battle_terrain_cost_for_code  # type: ignore

try:
    from .battle_data import load_gba_battle_launch_terrain_layers, read_gba_battle_fixed_deployment_template
except Exception:  # pragma: no cover
    from battle_data import load_gba_battle_launch_terrain_layers, read_gba_battle_fixed_deployment_template  # type: ignore

try:
    from .battle_init import (
        GBA_BATTLE_UNIT_INFANTRY,
        GBA_BATTLE_UNIT_CAVALRY,
        GBA_BATTLE_UNIT_XBOW,
        GBA_BATTLE_UNIT_STRONG_XBOW,
        GBA_BATTLE_UNIT_AUTO_XBOW,
        GBA_BATTLE_UNIT_RAM,
        GBA_BATTLE_UNIT_CATAPULT,
        GBA_BATTLE_INIT_ACTIVE_SET_BY_OFFICER_ADDR,
        GBA_BATTLE_INIT_ACTIVE_CLEAR_BY_OFFICER_ADDR,
        GBA_BATTLE_INIT_ACTIVE_SUMMARY_REBUILD_ADDR,
        GBA_BATTLE_INIT_ENTRY_RESET_BY_OFFICER_ADDR,
        gba_battle_default_deploy_xy,
        gba_battle_initial_readiness_seed,
        gba_battle_project_runtime_b,
        gba_battle_apply_init_entry_active_write,
        gba_battle_apply_init_active_summary_rebuild,
        gba_battle_clear_init_work_080baea0,
        gba_battle_init_entry_active_read_by_officer_080bb5f4,
        gba_battle_init_entry_active_write_by_officer,
        gba_battle_init_entry_insert_by_officer_080bb178,
        gba_battle_init_entry_reset_by_officer_080bb1e4,
        gba_battle_sync_init_work_raw,
    )
except Exception:  # pragma: no cover
    from battle_init import (  # type: ignore
        GBA_BATTLE_UNIT_INFANTRY,
        GBA_BATTLE_UNIT_CAVALRY,
        GBA_BATTLE_UNIT_XBOW,
        GBA_BATTLE_UNIT_STRONG_XBOW,
        GBA_BATTLE_UNIT_AUTO_XBOW,
        GBA_BATTLE_UNIT_RAM,
        GBA_BATTLE_UNIT_CATAPULT,
        GBA_BATTLE_INIT_ACTIVE_SET_BY_OFFICER_ADDR,
        GBA_BATTLE_INIT_ACTIVE_CLEAR_BY_OFFICER_ADDR,
        GBA_BATTLE_INIT_ACTIVE_SUMMARY_REBUILD_ADDR,
        GBA_BATTLE_INIT_ENTRY_RESET_BY_OFFICER_ADDR,
        gba_battle_default_deploy_xy,
        gba_battle_initial_readiness_seed,
        gba_battle_project_runtime_b,
        gba_battle_apply_init_entry_active_write,
        gba_battle_apply_init_active_summary_rebuild,
        gba_battle_clear_init_work_080baea0,
        gba_battle_init_entry_active_read_by_officer_080bb5f4,
        gba_battle_init_entry_active_write_by_officer,
        gba_battle_init_entry_insert_by_officer_080bb178,
        gba_battle_init_entry_reset_by_officer_080bb1e4,
        gba_battle_sync_init_work_raw,
    )

try:
    from .battle_move import (
        gba_battle_execute_selected_move,
        gba_battle_move_target_candidates,
        _special_terrain_chain_predicate_0f,
        _special_terrain_hidden_blockers,
        _special_terrain_occupants,
        _special_terrain_rewrite_0f_to_0c,
    )
except Exception:  # pragma: no cover
    from battle_move import (  # type: ignore
        gba_battle_execute_selected_move,
        gba_battle_move_target_candidates,
        _special_terrain_chain_predicate_0f,
        _special_terrain_hidden_blockers,
        _special_terrain_occupants,
        _special_terrain_rewrite_0f_to_0c,
    )

try:
    from .battle_contact import (
        gba_battle_assault_targets,
        gba_battle_chain_shell,
        gba_battle_chain_targets,
        gba_battle_confusion_shell,
        gba_battle_confusion_targets,
        gba_battle_cooperative_attack_shell,
        gba_battle_cooperative_handler_08029bd4,
        gba_battle_cooperative_targets,
        gba_battle_defection_shell,
        gba_battle_defection_score,
        gba_battle_defection_targets,
        gba_battle_direct_assault_shell,
        gba_battle_apply_direct_assault,
        gba_battle_duel_challenge_shell,
        gba_battle_duel_targets,
        gba_battle_false_report_shell,
        gba_battle_false_report_targets,
        gba_battle_fire_arrow_shell,
        gba_battle_apply_fire_arrow,
        gba_battle_fire_arrow_targets,
        gba_battle_fire_clear_shell,
        gba_battle_fire_stratagem_shell,
        gba_battle_fire_stratagem_targets,
        gba_battle_friendly_fire_shell,
        gba_battle_friendly_fire_targets,
        gba_battle_gate_cell_assault_0802bf6c,
        gba_battle_gate_repair_shell,
        gba_battle_attack_apply_normal,
        gba_battle_combat_power_core,
        gba_battle_local_attack_shell,
        gba_battle_ranged_or_bombard_attack_shell,
        gba_battle_apply_ranged_attack,
        gba_battle_apply_catapult_bombard,
        gba_battle_ranged_targets,
        gba_battle_rockfall_shell,
        gba_battle_rockfall_targets,
        gba_battle_taunt_shell,
        gba_battle_taunt_targets,
    )
except Exception:  # pragma: no cover
    from battle_contact import (  # type: ignore
        gba_battle_assault_targets,
        gba_battle_chain_shell,
        gba_battle_chain_targets,
        gba_battle_confusion_shell,
        gba_battle_confusion_targets,
        gba_battle_cooperative_attack_shell,
        gba_battle_cooperative_handler_08029bd4,
        gba_battle_cooperative_targets,
        gba_battle_defection_shell,
        gba_battle_defection_score,
        gba_battle_defection_targets,
        gba_battle_direct_assault_shell,
        gba_battle_apply_direct_assault,
        gba_battle_duel_challenge_shell,
        gba_battle_duel_targets,
        gba_battle_false_report_shell,
        gba_battle_false_report_targets,
        gba_battle_fire_arrow_shell,
        gba_battle_apply_fire_arrow,
        gba_battle_fire_arrow_targets,
        gba_battle_fire_clear_shell,
        gba_battle_fire_stratagem_shell,
        gba_battle_fire_stratagem_targets,
        gba_battle_friendly_fire_shell,
        gba_battle_friendly_fire_targets,
        gba_battle_gate_cell_assault_0802bf6c,
        gba_battle_gate_repair_shell,
        gba_battle_attack_apply_normal,
        gba_battle_combat_power_core,
        gba_battle_local_attack_shell,
        gba_battle_ranged_or_bombard_attack_shell,
        gba_battle_apply_ranged_attack,
        gba_battle_apply_catapult_bombard,
        gba_battle_ranged_targets,
        gba_battle_rockfall_shell,
        gba_battle_rockfall_targets,
        gba_battle_taunt_shell,
        gba_battle_taunt_targets,
    )

try:
    from .battle_display import build_gba_battle_result_popup_surface
except Exception:  # pragma: no cover
    from battle_display import build_gba_battle_result_popup_surface  # type: ignore

try:
    from .rom_rng import rng
except Exception:  # pragma: no cover
    from rom_rng import rng  # type: ignore


GBA_BATTLE_SCENE_HANDOFF_HELPER_ADDR = 0x080B9EC8
GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR = 0x080B9EC8
GBA_BATTLE_SCENE_ROUND_RUNNER_SHELL_ADDR = 0x08034270
GBA_BATTLE_SCENE_TARGET_CHOOSER_ADDR = 0x0802F7B4
GBA_BATTLE_SCENE_NORMAL_ATTACK_ADDR = 0x08028CF0
GBA_BATTLE_SCENE_MOVE_EXEC_ADDR = 0x0803090C
GBA_BATTLE_ROOT_STRATEGY_LADDER_ADDR = 0x08022FA8
GBA_BATTLE_AUTO_ORDER_SCORE_ADDR = 0x08023594
GBA_BATTLE_MODE_PREVIEW_SCAN_ADDR = 0x08023708
GBA_BATTLE_CURRENT_MODE_AUTO_RUNNER_ADDR = 0x08023780
GBA_BATTLE_SCORE_SORT_ADDR = 0x0800BEF4
GBA_BATTLE_TURN_TABLE_BUILDER_ADDR = 0x0804CBD4
GBA_BATTLE_TURN_ORDER_LOOP_ADDR = 0x0804CD3C
GBA_BATTLE_EARLY_PER_STEP_COMMAND_GATE_ADDR = 0x0804C818
GBA_BATTLE_PLAYER_STEP_WRAPPER_ADDR = 0x0804C3FC
GBA_BATTLE_CURRENT_MODE_NO_ELIGIBLE_PREDICATE_ADDR = 0x08040340
GBA_BATTLE_SELECTED_UNIT_ACTIVATE_ADDR = 0x0804C088
GBA_BATTLE_END_ALL_COMMANDS_ADDR = 0x0804AF68
GBA_BATTLE_SELECTED_UNIT_STEP_ADDR = 0x0804C200
GBA_BATTLE_SECONDARY_COMMAND_DISPATCH_ADDR = 0x0804C00C
GBA_BATTLE_SECONDARY_WIDGET_PRESENTER_OPEN_ADDR = 0x0804AC8C
GBA_BATTLE_SECONDARY_WIDGET_PRESENTER_CLOSE_ADDR = 0x0804AD28
GBA_BATTLE_SECONDARY_WIDGET_CALLBACK_ADDR = 0x0804AD89
GBA_BATTLE_SECONDARY_WIDGET_DESCRIPTOR_ADDR = 0x0200FD48
GBA_BATTLE_SECONDARY_WIDGET_CREATED_ADDR = 0x0200FD5C
GBA_BATTLE_SECONDARY_WIDGET_SELECTOR_ADDR = 0x080C6478
GBA_BATTLE_SECONDARY_WIDGET_SETUP_ADDR = 0x080C5E80
GBA_BATTLE_SECONDARY_WIDGET_LOCAL_COPY_ADDR = 0x080CFD14
GBA_BATTLE_SECONDARY_SAVE_ADDR = 0x08075DD8
GBA_BATTLE_SECONDARY_LOAD_ADDR = 0x080760B4
GBA_BATTLE_SECONDARY_LOAD_SUCCESS_INIT_CLEAR_ADDR = 0x080BAEA0
GBA_BATTLE_SECONDARY_COMMAND_TARGETS: tuple[int, ...] = (
    0x0804AF68,
    0x0804B338,
    0x0804B5FC,
    0x0804B614,
    0x0804BAC4,
)
GBA_BATTLE_CONTEXT_TARGET_RESOLUTION_ADDR = 0x0804BD8C
GBA_BATTLE_SELECTED_OVERLAY_CLEAR_ADDR = 0x0804BC0C
GBA_BATTLE_OCCUPIED_TARGET_RESOLVER_ADDR = 0x0804BC54
GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_ADDR = 0x08032EF0
GBA_BATTLE_ENEMY_TARGET_MENU_DISPATCHER_ADDR = 0x0802C85C
GBA_BATTLE_ENEMY_TARGET_AVAILABILITY_ADDR = 0x0802C658
GBA_BATTLE_ENEMY_TARGET_COORD_X_ADDR = 0x0805A738
GBA_BATTLE_ENEMY_TARGET_COORD_Y_ADDR = 0x0805A75C
GBA_BATTLE_ENEMY_TARGET_INDIRECT_CALL_ADDR = 0x080CBB3C
GBA_BATTLE_NORMAL_HANDLER_MENU_RETURN_THUMB = 0x0802C9CF
GBA_BATTLE_ENEMY_TARGET_DISPATCHER_RETURN_THUMB = 0x0804BCD1
GBA_BATTLE_ENEMY_TARGET_COMMAND_ID_TABLE_ADDR = 0x081E361C
GBA_BATTLE_ENEMY_TARGET_DISPATCH_TABLE_ADDR = 0x081E362C
GBA_BATTLE_ENEMY_TARGET_COMMAND_IDS: tuple[int, ...] = tuple(range(20, 27))
GBA_BATTLE_ENEMY_TARGET_DISPATCH: tuple[int, ...] = (
    0x08028CF1,
    0x08029BD5,
    0x0802A539,
    0x0802A8F1,
    0x0802975D,
    0x0802B3B9,
    0x0802B621,
)
GBA_BATTLE_PRIMARY_COMMAND_PREDISPATCH_ADDR = 0x08032B44
GBA_BATTLE_PRIMARY_COMMAND_AVAILABILITY_ADDR = 0x08032C24
GBA_BATTLE_PRIMARY_COMMAND_MENU_ADDR = 0x080BF360
GBA_BATTLE_PRIMARY_COMMAND_MENU_CLOSE_ADDR = 0x080BC254
GBA_BATTLE_PRIMARY_COMMAND_LOCAL_XY_ADDR = 0x080363A8
GBA_BATTLE_PRIMARY_COMMAND_INDIRECT_CALL_ADDR = 0x080CBB40
GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_RETURN_THUMB = 0x0804BC7F
GBA_BATTLE_PRIMARY_COMMAND_MENU_OBJECT_ADDR = 0x020223A8
GBA_BATTLE_PRIMARY_COMMAND_ID_TABLE_ADDR = 0x081E373E
GBA_BATTLE_PRIMARY_COMMAND_DISPATCH_TABLE_ADDR = 0x081E3754
GBA_BATTLE_PRIMARY_COMMAND_IDS: tuple[int, ...] = tuple(range(11))
GBA_BATTLE_PRIMARY_COMMAND_DISPATCH: tuple[int, ...] = (
    0x08056E5D,
    0x08058EE9,
    0x0805A529,
    0x080311A5,
    0x08032239,
    0x080323C5,
    0x08032A95,
    0x0804B339,
    0x0804B5FD,
    0x0804B615,
    0x0804BAC5,
)
GBA_BATTLE_PRIMARY_COMMAND_CODE_ENTRIES: tuple[int, ...] = tuple(
    value & ~1 for value in GBA_BATTLE_PRIMARY_COMMAND_DISPATCH
)
GBA_BATTLE_PRIMARY_COMMAND_NAMES: tuple[str, ...] = (
    '計略', '退却', '停戦', '消火', '寝返', '修復', '罵声', '情報', '委任', '罠', '出陣',
)
GBA_BATTLE_STRATAGEM_AVAILABILITY_ADDR = 0x08056C84
GBA_BATTLE_STRATAGEM_COMMAND_ID_TABLE_ADDR = 0x081E4A14
GBA_BATTLE_STRATAGEM_DISPATCH_TABLE_ADDR = 0x081E4A28
GBA_BATTLE_STRATAGEM_COMMAND_IDS: tuple[int, ...] = tuple(range(11, 20))
GBA_BATTLE_STRATAGEM_DISPATCH: tuple[int, ...] = (
    0x08055085,
    0x08054A49,
    0x080538C1,
    0x080554F9,
    0x0805582D,
    0x08053171,
    0x08055C31,
    0x08056341,
    0x08056BE5,
)
GBA_BATTLE_CEASEFIRE_AVAILABILITY_ADDR = 0x0805A3B8
GBA_BATTLE_CEASEFIRE_COMMAND_ID_TABLE_ADDR = 0x081E4B48
GBA_BATTLE_CEASEFIRE_DISPATCH_TABLE_ADDR = 0x081E4B50
GBA_BATTLE_CEASEFIRE_COMMAND_IDS: tuple[int, ...] = (27, 28, 29)
GBA_BATTLE_CEASEFIRE_DISPATCH: tuple[int, ...] = (
    0x08059655,
    0x08059C65,
    0x0805A245,
)
GBA_BATTLE_ENVOY_AUTO_SELECTOR_ADDR = 0x08059108
GBA_BATTLE_ENVOY_MANUAL_SELECTOR_ADDR = 0x08059238
GBA_BATTLE_ENVOY_RESOLVER_ADDR = 0x080592B0
GBA_BATTLE_NEGOTIATION_PRESENTER_FRAME_ADDR = 0x08059300
GBA_BATTLE_NEGOTIATION_OUTCOME_PRESENTER_ADDR = 0x08059354
GBA_BATTLE_NEGOTIATION_ENVOY_PRESENTER_ADDR = 0x0805940C
GBA_BATTLE_SURRENDER_CITY_GATE_ADDR = 0x080594C4
GBA_BATTLE_SURRENDER_CHANCE_ADDR = 0x080594F0
GBA_BATTLE_SURRENDER_HANDLER_ADDR = 0x08059654
GBA_BATTLE_OPEN_CITY_SIDE1_CHANCE_ADDR = 0x08059860
GBA_BATTLE_OPEN_CITY_OTHER_CHANCE_ADDR = 0x08059960
GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR = 0x080599E4
GBA_BATTLE_SURRENDER_OPEN_CITY_APPLY_ADDR = 0x08059A28
GBA_BATTLE_OPEN_CITY_HANDLER_ADDR = 0x08059C64
GBA_BATTLE_PEACE_PAYMENT_CHOOSER_ADDR = 0x08059E58
GBA_BATTLE_PEACE_CHANCE_ADDR = 0x08059F30
GBA_BATTLE_PEACE_APPLY_ADDR = 0x0805A010
GBA_BATTLE_PEACE_HANDLER_ADDR = 0x0805A244
GBA_BATTLE_NEGOTIATION_SETTLE_MODES_ADDR = 0x08058F38
GBA_BATTLE_NEGOTIATION_SETTLE_MOVE_ADDR = 0x08058FB0
GBA_BATTLE_NEGOTIATION_MODE_RECLASSIFY_ADDR = 0x0805ED5C
GBA_BATTLE_NEGOTIATION_PAYMENT_FOOD_ADDR = 0x0200FDD4
GBA_BATTLE_NEGOTIATION_PAYMENT_GOLD_ADDR = 0x0200FDD6
GBA_BATTLE_NEGOTIATION_LINKED_GROUP_FLAGS_ADDR = 0x081E4A98
GBA_BATTLE_NEGOTIATION_LINKED_GROUP_FLAGS: tuple[int, ...] = (1, 1, 1)
GBA_BATTLE_NESTED_MENU_INDIRECT_CALL_ADDR = 0x080CBB34
GBA_BATTLE_LIGHTNING_AVAILABILITY_ADDR = 0x08055CBC
GBA_BATTLE_LIGHTNING_TARGET_LIST_ADDR = 0x08055D24
GBA_BATTLE_LIGHTNING_TARGET_CHOOSER_ADDR = 0x08055E4C
GBA_BATTLE_LIGHTNING_CASTER_SELECTOR_ADDR = 0x08055EE4
GBA_BATTLE_LIGHTNING_MEMBER_WOUND_ADDR = 0x08055F88
GBA_BATTLE_LIGHTNING_GAMEPLAY_APPLY_ADDR = 0x080560A0
GBA_BATTLE_LIGHTNING_PRESENTER_ADDR = 0x080561F0
GBA_BATTLE_LIGHTNING_SHARED_APPLY_ADDR = 0x080562D4
GBA_BATTLE_LIGHTNING_CONFIRM_WRAPPER_ADDR = 0x08056340
GBA_BATTLE_LIGHTNING_CAPABILITY_COLLECTOR_ADDR = 0x0804DD68
GBA_BATTLE_LIGHTNING_CAPABILITY_IDX = 11
GBA_BATTLE_LIGHTNING_CAPABILITY_BIT = 23
GBA_BATTLE_LIGHTNING_WAIT_THRESHOLD = 0x4F
GBA_BATTLE_LIGHTNING_TARGET_SCRATCH_ADDR = 0x020106A8
GBA_BATTLE_LIGHTNING_BEST_CASTER_ADDR = 0x0200FDC4
GBA_BATTLE_LIGHTNING_CONFIRM_BUFFER_ADDR = 0x0201059C
GBA_BATTLE_LIGHTNING_CONFIRM_TEXT_ADDR = 0x080E1944
GBA_BATTLE_LIGHTNING_CONFIRM_SUFFIX_ADDR = 0x081E1A64
GBA_BATTLE_LIGHTNING_AUTO_GATE_ADDR = 0x08024F18
GBA_BATTLE_LIGHTNING_RANDOM_ADDR = 0x08071500
GBA_BATTLE_LIGHTNING_WOUND_SETTER_ADDR = 0x08007D8C
GBA_BATTLE_LIGHTNING_SHARED_APPLY_DIRECT_CALLERS: tuple[int, int] = (
    0x080279BC,
    0x0805637A,
)
GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES: tuple[str, ...] = (
    'zero_at_0x08056fac',
    'zero_at_0x08058f2c',
    'zero_at_0x0805a678',
    'zero_at_0x08031258',
    'zero_at_0x08032326',
    'zero_at_0x08032570',
    'zero_at_0x08032b34_or_0x08032b36',
    'zero_at_0x0804b3b2',
    '0x0804b554_return_forwarded_by_0x0804b604',
    'zero_at_0x0804b764',
    'zero_at_0x0804bb04_0x0804bb38_0x0804bbba_or_0x0804bbde',
)
GBA_BATTLE_OCCUPIED_SIDE_PREDICATE_ADDR = 0x0805C68C
GBA_BATTLE_OCCUPIED_ENEMY_MENU_BUILDER_ADDR = GBA_BATTLE_ENEMY_TARGET_AVAILABILITY_ADDR
GBA_BATTLE_OCCUPIED_MODE_MATCH_ADDR = 0x0805C558
GBA_BATTLE_OCCUPIED_STATUS_0800_PREDICATE_ADDR = 0x0805C290
GBA_BATTLE_OCCUPIED_STATUS_2000_PREDICATE_ADDR = 0x0805C3F0
GBA_BATTLE_SELECTED_SHARED_TAIL_PREDICATE_ADDR = 0x0804BD64
GBA_BATTLE_SELECTED_OVERLAY_REBUILD_ADDR = 0x0804BBF0
GBA_BATTLE_SELECTED_OVERLAY_LATCH_A_ADDR = 0x0200FB0C
GBA_BATTLE_SELECTED_OVERLAY_LATCH_B_ADDR = 0x0200FB0E
GBA_BATTLE_ACTION_ENDED_PREDICATE_ADDR = 0x0805C15C
GBA_BATTLE_CELL_OCCUPANT_GETTER_ADDR = 0x0803DF98
GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR = 0x080300E0
GBA_BATTLE_GATE_CELL_ASSAULT_ADDR = 0x0802BF6C
GBA_BATTLE_LOW_TERRAIN_PREDICATE_ADDR = 0x0803ED08
GBA_BATTLE_RESULT_CONVERSION_ADDR = 0x0804AE20
GBA_BATTLE_RESULT_RULER_PREDICATE_ADDR = 0x0804ADB4
GBA_BATTLE_RESULT_RING_PREDICATE_ADDR = 0x0804ADD8
GBA_BATTLE_RULER_DEFEAT_BITS_GETTER_ADDR = 0x0803EE64
GBA_BATTLE_MODE_ROOT_COLLECTOR_ADDR = 0x08040834
GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET = 0x05
GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET = 0x06
GBA_BATTLE_CURRENT_WORK_RULER_DEFEAT_OFFSET = 0x08
GBA_BATTLE_CURRENT_WORK_SIZE = 0x1F8
GBA_BATTLE_CURRENT_CITY_WORK_BASE_ADDR = 0x0200F3EC
GBA_BATTLE_CURRENT_CITY_WORK_MODE_OFFSET = 0x10
GBA_BATTLE_CURRENT_CITY_WORK_GATE_OFFSET = 0x11
GBA_BATTLE_CURRENT_CITY_WORK_SIZE = 0x64
GBA_BATTLE_SELECTED_OFFICER_ADDR = 0x0200FA3C
GBA_BATTLE_END_ALL_CONFIRM_ADDR = 0x080B0108
GBA_BATTLE_CURSOR_SEED_ADDR = 0x0805F5B4
GBA_BATTLE_CURSOR_DRAW_ADDR = 0x080BF110
GBA_BATTLE_CURSOR_LAYER_ADDR = 0x02013400
GBA_BATTLE_CURSOR_OBJECT_ADDR = 0x020223D8
GBA_BATTLE_STATUS_REASON_TABLE_ADDR = 0x081E4790
GBA_BATTLE_CELL_EFFECT_REASON_TABLE_ADDR = 0x081E4794
GBA_BATTLE_STATUS_REASON_TABLE: tuple[int, int] = (0x1F50, 0x1F54)
GBA_BATTLE_CELL_EFFECT_REASON_TABLE: tuple[int, int] = (0x1F44, 0x1F45)
GBA_BATTLE_ALL_DELEGATED_PREDICATE_ADDR = 0x0804C534
GBA_BATTLE_DELEGATE_CANCEL_WINDOW_ADDR = 0x0804C594
GBA_BATTLE_DELEGATED_BIT_GETTER_ADDR = 0x0805BE20
GBA_BATTLE_DELEGATED_BIT_SETTER_ADDR = 0x0805BE58
GBA_BATTLE_OWNER_HUMAN_PREDICATE_ADDR = 0x08009070
GBA_BATTLE_FORCE_HUMAN_FLAG_GETTER_ADDR = 0x080615D0
GBA_BATTLE_RAW_INPUT_GETTER_ADDR = 0x0807F5F0
GBA_BATTLE_CONFIRM_PROMPT_ADDR = 0x080B00D8
GBA_BATTLE_EARLY_GATE_WORK_ADDR = 0x0200FD28
GBA_BATTLE_GLOBAL_FLAGS_ADDR = 0x02013500
GBA_BATTLE_HUMAN_FORCE_FLAGS_ADDR = 0x0201351D
GBA_BATTLE_DELEGATE_CONFIRM_BUFFER_ADDR = 0x0201059C
GBA_BATTLE_DELEGATE_CONFIRM_FORMAT_ADDR = 0x081E1A88
GBA_BATTLE_SECRET_MANUAL_CHORD = 0x030C
GBA_BATTLE_TURN_TABLE_SOURCE_ADDR = 0x081E47D4
GBA_BATTLE_TURN_TABLE_SOURCE: tuple[int, ...] = (
    0, 1, 2, 3, 4, 5,
    3, 4, 5, 0, 1, 2,
)
GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR = 0x08022B60
GBA_BATTLE_AUTO_NEARBY_PRESSURE_PICKER_ADDR = 0x08024ACC
GBA_BATTLE_AUTO_WEAK_ADJACENT_PICKER_ADDR = 0x080248E4
GBA_BATTLE_AUTO_WEAK_ADJACENT_CALLBACK_ADDR = 0x08023E34
GBA_BATTLE_AUTO_STRONG_TARGET_PICKER_ADDR = 0x08024A5C
GBA_BATTLE_AUTO_MOVE_TO_ESCAPE_ADDR = 0x08025F30
GBA_BATTLE_AUTO_RUN_AWAY_ADDR = 0x0802646C
GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR = 0x0805CAA8
GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR = 0x080AC36C
GBA_BATTLE_RETREAT_CITY_NEUTRAL_PREDICATE_ADDR = 0x080AA7C8
GBA_BATTLE_CONTACT_DISTANCE_ADDR = 0x0802CB60
GBA_BATTLE_NEAREST_ENEMY_SELECTOR_ADDR = 0x0802CED4
GBA_BATTLE_LOCAL_MOVE_CTX_ADDR = 0x0804D658
GBA_BATTLE_CITY_OWNER_FORCE_GETTER_ADDR = 0x080A8960
GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR = 0x08006F48
GBA_BATTLE_EFFECTIVE_MARTIAL_GETTER_ADDR = 0x08006AF4
GBA_BATTLE_EFFECTIVE_INTELLIGENCE_GETTER_ADDR = 0x08006BAC
GBA_BATTLE_CAPPED_SUBTRACT_HELPER_ADDR = 0x08071238
GBA_BATTLE_CAPPED_HALFWORD_SUBTRACT_HELPER_ADDR = 0x08071194
GBA_BATTLE_MUL_DIV_FLOOR_HELPER_ADDR = 0x0807104C
GBA_BATTLE_MIN_HELPER_ADDR = 0x0806AC84
GBA_BATTLE_MAX_HELPER_ADDR = 0x0806ACB8
GBA_BATTLE_RANDOM_CHANCE_ADDR = 0x08071468
GBA_BATTLE_LINKED_MAX_AGGRESSIVE_TRAIT_ADDR = 0x0805B4A4
GBA_BATTLE_HIDDEN_AGGRESSIVE_TRAIT_GETTER_ADDR = 0x080084B0
GBA_BATTLE_LINKED_MAX_SOFT_TRAIT_ADDR = 0x0805BFE8
GBA_BATTLE_HIDDEN_SOFT_TRAIT_GETTER_ADDR = 0x0800842C
GBA_BATTLE_AUTO_ENEMY_TRICK_PREFILTER_ADDR = 0x08024F50
GBA_BATTLE_RUN_AWAY_IMMEDIATE_NAVAL_TAIL_ADDR = 0x08057008
GBA_BATTLE_RUN_AWAY_SHARED_DISPATCH_TAIL_ADDR = 0x08058E88
GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR = 0x0805815C
GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR = 0x08058BAC
GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR = 0x08058D70
GBA_BATTLE_RETREAT_MODE_MENU_ADDR = 0x08058294
GBA_BATTLE_ALL_ARMY_RETREAT_TARGET_SELECTOR_ADDR = 0x080585C0
GBA_BATTLE_WAITING_OFFICER_SUBSET_RETREAT_ADDR = 0x0805899C
GBA_BATTLE_PLAYER_RETREAT_PRESELECTOR_ADDR = 0x08057D54
GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR = 0x08057F54
GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR = 0x08058064
GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR = 0x08057AA8
GBA_BATTLE_FORCE_HEAD_NO_CITY_GROUP_EXIT_ADDR = 0x08057A20
GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR = 0x0805E788
GBA_BATTLE_FORCE_HEAD_EXIT_APPLY_ADDR = 0x0805E3FC
GBA_BATTLE_ORDINARY_ROOT_ZERO_TROOP_EXIT_ADDR = 0x0805E5AC
GBA_BATTLE_ORDINARY_ROOT_POSITIVE_TROOP_EXIT_ADDR = 0x0805E618
GBA_BATTLE_LINKED_MEMBER_EXIT_APPLY_ADDR = 0x0805E6D0
GBA_BATTLE_EXIT_RUNTIME_CLEAR_ADDR = 0x0805CF0C
GBA_BATTLE_EXIT_RETIRED_LIST_INSERT_ADDR = 0x0805C71C
GBA_BATTLE_ACTIVE_MODE_REMOVE_ADDR = 0x0805AA40
GBA_BATTLE_LINKED_MEMBER_DETACH_ADDR = 0x0805AC1C
GBA_BATTLE_FORCE_HEAD_OFFICER_PREDICATE_ADDR = 0x08009040
GBA_BATTLE_FORCE_HEAD_OFFICER_RESOLVER_ADDR = 0x08009000
GBA_BATTLE_FORCE_HEAD_GETTER_ADDR = 0x080609B0
GBA_BATTLE_PLAYER_RETREAT_HANDLER_ADDR = 0x08058EE8
GBA_BATTLE_CLASS_EQUALS_TEST_ADDR = 0x0805C558
GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_ADDR = 0x0200FDC8
GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_READY_ADDR = 0x0200FDD0
GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_TABLE_ADDR = 0x081E4A68
GBA_BATTLE_PLAYER_UNIT_RETREAT_TEXT_BUFFER_ADDR = 0x0201059C
GBA_BATTLE_PLAYER_UNIT_RETREAT_FORMAT_ARG_ADDR = 0x081E1A78
GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR = 0x08057944
GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR = 0x0805746C
GBA_BATTLE_OFFICER_CITY_TROOP_SETTLEMENT_ADDR = 0x0805E820
GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR = 0x0805EA54
GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_CALL_SITE = 0x0805EC7C
GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_ADDR = 0x08009924
GBA_BATTLE_OFFICER_RUNTIME_RESET_ADDR = 0x0805CD38
GBA_BATTLE_OFFICER_SETTLEMENT_MAP_SWEEP_ADDR = 0x08041028
GBA_BATTLE_OFFICER_SETTLEMENT_TEMPLATE_ADDR = 0x081E3780
GBA_BATTLE_CAPTURE_CITY_OWNED_CHAIN_CLEAR_ADDR = 0x0808B7C4
GBA_BATTLE_CAPTURE_CITY_OWNED_CHAIN_CLEAR_CALL_SITE = 0x0808DC1C
GBA_BATTLE_CAPTURE_CITY_OFFICER_REMOVE_ADDR = 0x0805EE54
GBA_BATTLE_CAPTURE_CITY_OFFICER_REMOVE_CALL_SITE = 0x0808B802
GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR = 0x080097AC
GBA_BATTLE_RETREAT_WAITING_TARGET_SELECTOR_ADDR = 0x080583D0
GBA_BATTLE_RETREAT_WAITING_OFFICER_APPLY_ADDR = 0x080588EC
GBA_BATTLE_RETREAT_PRISONER_TARGET_SELECTOR_ADDR = 0x08058760
GBA_BATTLE_RETREAT_PRISONER_TARGET_APPLY_ADDR = 0x08058B30
GBA_BATTLE_RETREAT_PRISONER_CITY_TRANSFER_ADDR = 0x080411FC
GBA_BATTLE_RETREAT_PURSUIT_SUPPLY_TRANSFER_ADDR = 0x08057130
GBA_BATTLE_RETREAT_PURSUIT_DAMAGE_APPLY_ADDR = 0x080571C8
GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR = 0x080572A0
GBA_BATTLE_RETREAT_NEUTRAL_FIRST_OFFICER_FINALIZE_CALL_SITE = 0x08057424
GBA_BATTLE_RETREAT_NEUTRAL_FIRST_OFFICER_FINALIZE_ADDR = 0x0800947C
GBA_BATTLE_RETREAT_SPECIAL_ITEM_TEST_ADDR = 0x0805C9A8
GBA_BATTLE_OFFICER_ITEM_BITFIELD_GETTER_ADDR = 0x080074AC
GBA_BATTLE_RETREAT_STRING_TABLE_ADDR = 0x081E4A60
GBA_BATTLE_RETREAT_PURSUIT_RECEIVED_TEXT_PTR = 0x080E1F50
GBA_BATTLE_RETREAT_PURSUIT_INFLICTED_TEXT_PTR = 0x080E1F7C
GBA_BATTLE_OFFICER_LIST_BUILDER_ADDR = 0x0800A9E4
GBA_BATTLE_OFFICER_LIST_FILTER_ADDR = 0x0800A5CC
GBA_BATTLE_CITY_CANDIDATE_FILTER_ADDR = 0x080AC090
GBA_BATTLE_CITY_CANDIDATE_EXISTS_ADDR = 0x080AC458
GBA_BATTLE_RETREAT_CITY_LIST_CLEAR_ADDR = 0x08056FC0
GBA_BATTLE_CITY_GOLD_GETTER_ADDR = 0x080A8564
GBA_BATTLE_CITY_GOLD_ADD_ADDR = 0x080A85C4
GBA_BATTLE_CITY_GOLD_SUBTRACT_ADDR = 0x080A8608
GBA_BATTLE_CITY_FOOD_GETTER_ADDR = 0x080A8644
GBA_BATTLE_CITY_FOOD_ADD_ADDR = 0x080A86A4
GBA_BATTLE_CITY_FOOD_SUBTRACT_ADDR = 0x080A86E8
GBA_BATTLE_CITY_SOLDIERS_OFFSET = 0x16
GBA_BATTLE_CITY_SOLDIERS_CAP_100 = 9999
GBA_BATTLE_OFFICER_LANE_GETTER_ADDR = 0x08006DC8
GBA_BATTLE_CITY_METRIC_GETTER_ADDR = 0x080A8724
GBA_BATTLE_CITY_NEIGHBOR_SLOT_GETTER_ADDR = 0x080AAACC
GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR = 0x0803FE9C
GBA_BATTLE_MODE_SIDE_GETTER_ADDR = 0x0803FF80
GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR = 0x0805A890
GBA_BATTLE_MODE_RING_COLLECTOR_ADDR = 0x08040834
GBA_BATTLE_MODE_LINKED_ROOT_COLLECTOR_ADDR = 0x08040AC0
GBA_BATTLE_MODE_WEIGHTED_B15_AVERAGE_ADDR = 0x08040674
GBA_BATTLE_LINKED_NEXT_GETTER_ADDR = 0x0805AB40
GBA_BATTLE_OFFICER_BATTLE_CLASS_GETTER_ADDR = 0x0805BC24
GBA_BATTLE_OFFICER_SIDE_GETTER_ADDR = 0x0805BD18
GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR = 0x0805BD98
GBA_BATTLE_CURRENT_OFFICER_GATE_ADDR = 0x0805C5DC
GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR = 0x0805BEA8
GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_BIT_ADDR = 0x0805C0DC
GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_SETTER_ADDR = 0x0805C08C
GBA_BATTLE_RUNTIME_B_TROOP_GETTER_ADDR = 0x0805ACF8
GBA_BATTLE_RUNTIME_B_TROOP_SETTER_ADDR = 0x0805AD1C
GBA_BATTLE_RUNTIME_B_MORALE_GETTER_ADDR = 0x0805AEE8
GBA_BATTLE_RUNTIME_B_TRAINING_GETTER_ADDR = 0x0805AF48
GBA_BATTLE_RUN_AWAY_READINESS_CLEAR_TAIL_ADDR = 0x0805C194
GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR = 0x0805ECA4
GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR = 0x080260CC
GBA_BATTLE_AUTO_MOVE_EXECUTOR_ADDR = 0x08030F44
GBA_BATTLE_INITIAL_DEPLOY_DISPATCH_ADDR = 0x08047F40
GBA_BATTLE_INITIAL_DEPLOY_WRAPPER_ADDR = 0x08047FCC
GBA_BATTLE_INITIAL_DEPLOY_ATTACKER_LOOP_ADDR = 0x0804822C
GBA_BATTLE_INITIAL_DEPLOY_SIDE_LOOP_ADDR = 0x08049100
GBA_BATTLE_DEPLOY_PLACEMENT_BIAS_SPECIAL_PROBE_ADDR = 0x080481D0
GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_COLLECTOR_ADDR = 0x0804DB74
GBA_BATTLE_DEPLOY_SPECIAL_SHARED_CAPABILITY_COLLECTOR_ADDR = 0x0804D9EC
GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_IDX = 4
GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT = 17
GBA_BATTLE_DEPLOY_AVAILABLE_PREDICATE_ADDR = 0x0803DD7C
GBA_BATTLE_DEPLOY_MODE_UNIT_SCORE_ADDR = 0x08040404
GBA_BATTLE_DEPLOY_MODE_STRENGTH_HUNDREDS_ADDR = 0x0802DFD4
GBA_BATTLE_DEPLOY_XY_WRITE_ADDR = 0x08047770
GBA_BATTLE_DEPLOY_FIXED_SELECTOR_ADDR = 0x08047A58
GBA_BATTLE_DEPLOY_WEIGHTED_SELECTOR_ADDR = 0x08047CD4
GBA_BATTLE_DEPLOY_RANDOM_SELECTOR_ADDR = 0x08047EA8
GBA_BATTLE_DEPLOY_GRID_BUILDER_ADDR = 0x08047990
GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR = 0x0803DAFC
GBA_BATTLE_DEPLOY_CELL_AND_SIEGE_PREDICATE_ADDR = 0x0803DCB4
GBA_BATTLE_DEPLOY_SCORE_DISTANCE_ADDR = 0x0802D028
GBA_BATTLE_DEPLOY_CLASS0_TERRAIN_PROBE_ADDR = 0x08047944
GBA_BATTLE_DEPLOY_RAW_MARKER_0B_PROBE_ADDR = 0x0803DF44
GBA_BATTLE_SIEGE_SIDE_GATE_ADDR = 0x0803F050
GBA_BATTLE_SIEGE_SIDE_GATE_TABLE_ADDR = 0x081E3E9C
GBA_BATTLE_SIEGE_SIDE_GATE_TABLE: tuple[int, ...] = (
    0x00D7, 0x0040, 0x00D8, 0x0057, 0x002D, 0x0020, 0x0000, 0x0000,
    0x0001, 0x0001, 0x0000, 0xFFFF, 0xFFFF, 0x0000, 0x0001, 0x0002,
)
GBA_BATTLE_CURRENT_CELL_EFFECT_PREDICATE_ADDR = 0x0805C614
GBA_BATTLE_CURRENT_WORK_BASE_ADDR = 0x0200F450
GBA_BATTLE_CURRENT_WORK_MODE_OFFSET = 0x02
GBA_BATTLE_CURRENT_WORK_CITY_OFFSET = 0x07
GBA_BATTLE_FORCE_SUCCESS_SCRATCH_ADDR = 0x0200FD60
GBA_BATTLE_DIRECTION_ATLAS_BASE = 0x0200EFD0
GBA_BATTLE_DIRECTION_ATLAS_RANDOMIZE_ADDR = 0x08023A4C
GBA_BATTLE_TERRAIN_CAVALRY_GATE_ADDR = 0x0805BA64
GBA_BATTLE_SPECIAL_TERRAIN_OCCUPANT_GATE_ADDR = 0x0805C6D0
GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR = 0x08022E78
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PRECHECK_ADDR = 0x08022EE4
GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR = 0x0802231C
GBA_BATTLE_DEF_ZAKO_LAST_WAIT_CHANCE_ADDR = 0x08022570
GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR = 0x080227EC
GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR = 0x080228F8
GBA_BATTLE_SUP_OTHER_LAST_WAIT_CHANCE_ADDR = 0x08022A7C
GBA_BATTLE_AUTO_TRICK_SELECTOR_ADDR = 0x08027960
GBA_BATTLE_AUTO_RANGED_WRAPPER_ADDR = 0x080266E8
GBA_BATTLE_AUTO_APPEAR_BUSHOU_SELECTOR_ADDR = 0x080277E4
GBA_BATTLE_AUTO_APPEAR_BUSHOU_APPLY_ADDR = 0x080273A8
GBA_BATTLE_AUTO_APPEAR_BUSHOU_PRESENTER_ADDR = 0x080BF204
GBA_BATTLE_AUTO_MAKE_AWAY_WRAPPER_ADDR = 0x08026590
GBA_BATTLE_AUTO_MAKE_AWAY_TARGET_SELECTOR_ADDR = 0x08058948
GBA_BATTLE_AUTO_FIRE_PLACEMENT_WRAPPER_ADDR = 0x0802709C
GBA_BATTLE_AUTO_DUEL_WRAPPER_ADDR = 0x08026A84
GBA_BATTLE_AUTO_CHARGE_WRAPPER_ADDR = 0x080267EC
GBA_BATTLE_AUTO_COOP_ATTACK_WRAPPER_ADDR = 0x08026944
GBA_BATTLE_AUTO_MOVE_AND_CONTACT_WRAPPER_ADDR = 0x08026BA0
GBA_BATTLE_AUTO_FRIEND_MIRRORED_WRAPPER_ADDR = 0x08026EC4
GBA_BATTLE_AUTO_GATE_REPAIR_CHANCE_ADDR = 0x0802542C
GBA_BATTLE_STRATEGY_SCRATCH_REFRESH_ADDR = 0x08023050
GBA_BATTLE_SIDE_PRIMARY_ACTIVE_PICKER_ADDR = 0x08040110
GBA_BATTLE_SIDE_AGGREGATE_ADDR = 0x0802E014
GBA_BATTLE_SIDE_PRESSURE_SCORE_ADDR = 0x08023AB8
GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR = 0x0803F000
GBA_BATTLE_DIRECT_MOVE_CURRENT_GATE_ADDR = 0x0803EFBC
GBA_BATTLE_GATE_STATE_GETTER_ADDR = 0x0803EEA8
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_ADDR = 0x08024B18
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_B_ADDR = 0x08024C40
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_ADDR = 0x08024D68
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_CALLBACK_ADDR = 0x0802414C
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_B_CALLBACK_ADDR = 0x080241D8
GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_CALLBACK_ADDR = 0x080243C8
GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR = 0x08032020
GBA_BATTLE_DEFECTION_RESOLVE_ADDR = 0x08031CA8
GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR = 0x080311A4
GBA_BATTLE_WAIT_ACTION_ADDR = 0x08027B3C
GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR = 0x08093388
GBA_BATTLE_SCENE_DEFAULT_MAX_ROUNDS = 30
GBA_BATTLE_SCENE_ACTION_LOG_LIMIT = 512
# Per-turn movement budget the AI hands the selected-move executor.  Used both
# when picking the approach cell and when executing it so the two stay in sync.
GBA_BATTLE_AI_MOVE_BUDGET = 9
GBA_BATTLE_DEFECTION_MOLE_FLAG = 0x0008
GBA_BATTLE_DEFECTION_BROKEN_FLAG = 0x0100
GBA_BATTLE_STRATEGY_SCRATCH_EFB0_ADDR = 0x0200EFB0
GBA_BATTLE_STRATEGY_SCRATCH_EFB2_ADDR = 0x0200EFB2
GBA_BATTLE_STRATEGY_SCRATCH_EFB4_ADDR = 0x0200EFB4
GBA_BATTLE_STRATEGY_SCRATCH_EFB6_ADDR = 0x0200EFB6
GBA_BATTLE_STRATEGY_SCRATCH_EFB7_ADDR = 0x0200EFB7
GBA_BATTLE_STRATEGY_SCRATCH_EFB8_ADDR = 0x0200EFB8
GBA_BATTLE_STRATEGY_SCRATCH_EFBA_ADDR = 0x0200EFBA
GBA_BATTLE_STRATEGY_SCRATCH_EFBC_ADDR = 0x0200EFBC
GBA_BATTLE_STRATEGY_SCRATCH_EFBE_ADDR = 0x0200EFBE
GBA_BATTLE_STRATEGY_SCRATCH_EFC0_ADDR = 0x0200EFC0
GBA_BATTLE_STRATEGY_SCRATCH_EFC2_ADDR = 0x0200EFC2
GBA_BATTLE_STRATEGY_SCRATCH_EFC4_ADDR = 0x0200EFC4
GBA_BATTLE_CITY_RESIDENT_HEAD_GETTER_ADDR = 0x080A827C
GBA_BATTLE_CITY_RESIDENT_NEXT_GETTER_ADDR = 0x08006880
GBA_BATTLE_OFFICER_STATUS_BUCKET_ADDR = 0x08007D5C
GBA_BATTLE_OFFICER_FLAG_TEST_ADDR = 0x08007AB4
GBA_BATTLE_OFFICER_LOYALTY_GETTER_ADDR = 0x08006FC8
GBA_BATTLE_SIGNED_QUOTIENT_HELPER_ADDR = 0x080CBB6C
GBA_BATTLE_CURRENT_CITY_FIELD_TICK_ADDR = 0x08033F44
GBA_BATTLE_SIDE_LOCAL_SUPPLY_ROUND_REFRESH_ADDR = 0x08033AEC
GBA_BATTLE_SIDE_LOCAL_FOOD_GETTER_ADDR = 0x0803DA04
GBA_BATTLE_SIDE_LOCAL_FOOD_SUBTRACT_ADDR = 0x0803DAB0
GBA_BATTLE_SIDE_LOCAL_FOOD_SETTER_ADDR = 0x0803D9B0
GBA_BATTLE_SIDE_LOCAL_GOLD_GETTER_ADDR = 0x0803D854
GBA_BATTLE_SIDE_LOCAL_GOLD_SUBTRACT_ADDR = 0x0803D800
GBA_BATTLE_SIDE_LOCAL_GOLD_SETTER_ADDR = 0x0803D79C
GBA_BATTLE_TAIKI_KAIFUKU_ADDR = 0x0804C990
GBA_BATTLE_TAIKI_KAIFUKU_RETURN_THUMB = 0x0804CE2D
GBA_BATTLE_TAIKI_FIRE_SUPPLY_DECAY_ADDR = 0x0804CA38
GBA_BATTLE_TAIKI_FIRE_UNIT_APPLY_ADDR = 0x0804CA7C
GBA_BATTLE_TAIKI_FIRE_ADDR = 0x0804CB40
GBA_BATTLE_TAIKI_FIRE_RETURN_THUMB = 0x0804CE31
GBA_BATTLE_WAIT_RECOVERY_CAPPED_ADD_ADDR = 0x0805B23C
GBA_BATTLE_WAIT_RECOVERY_CAP_ADDR = 0x08007E10
GBA_BATTLE_RUNTIME_B_WAIT_GETTER_ADDR = 0x0805B0B4
GBA_BATTLE_RUNTIME_B_WAIT_SETTER_ADDR = 0x0805B200
GBA_BATTLE_RUNTIME_B_TROOP_SUBTRACT_ADDR = 0x0805AD9C
GBA_BATTLE_RUNTIME_B_MORALE_SETTER_ADDR = 0x0805AF0C
GBA_BATTLE_RUNTIME_B_TRAINING_SETTER_ADDR = 0x0805AF6C
GBA_BATTLE_CURRENT_CITY_WORK_SIDE_FOOD_OFFSET = 0x2E
GBA_BATTLE_CITY_RUNTIME_FOOD_OFFSET = 0x14
GBA_BATTLE_CURRENT_CITY_WORK_SIDE_GOLD_OFFSET = 0x2A
GBA_BATTLE_CITY_RUNTIME_GOLD_OFFSET = 0x12
GBA_BATTLE_LOCAL_GOLD_CAP = 9999
GBA_BATTLE_LOCAL_FOOD_CAP = 9999

def _clear_battle_scene_handoff_flag_02013500(state: Any) -> None:
    flags = int(getattr(state, 'runtime_flags_02013500', 0)) & 0xFFFFFFFF
    flags = (flags & ~GBA_RUNTIME_FLAG_BATTLE_SCENE_HANDOFF) & 0xFFFFFFFF
    setattr(state, 'runtime_flags_02013500', flags)
    raw = getattr(state, 'gba_global_02013500_raw', b'')
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b''
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    elif isinstance(raw, memoryview):
        raw = raw.tobytes()
    if isinstance(raw, bytes) and len(raw) >= 4:
        buf = bytearray(raw)
        buf[:4] = flags.to_bytes(4, 'little')
        setattr(state, 'gba_global_02013500_raw', bytes(buf))


GBA_BATTLE_UNIT_NAMES: dict[int, str] = {
    GBA_BATTLE_UNIT_INFANTRY: '歩兵',
    GBA_BATTLE_UNIT_CAVALRY: '騎兵',
    GBA_BATTLE_UNIT_XBOW: '弩兵',
    GBA_BATTLE_UNIT_STRONG_XBOW: '強弩',
    GBA_BATTLE_UNIT_AUTO_XBOW: '連弩',
    GBA_BATTLE_UNIT_RAM: '衝車',
    GBA_BATTLE_UNIT_CATAPULT: '発石車',
}


@dataclass(frozen=True)
class GbaBattleSceneAction:
    round_no: int
    actor_id: int
    actor_name: str
    side: int
    action: str
    target_id: int = -1
    target_name: str = ''
    from_x: int = -1
    from_y: int = -1
    to_x: int = -1
    to_y: int = -1
    target_loss: int = 0
    actor_loss: int = 0
    target_troops_after: int = 0
    actor_troops_after: int = 0
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['detail'] = dict(self.detail)
        return data


@dataclass(frozen=True)
class GbaBattleSceneResult:
    ok: bool
    winner_side: int
    loser_side: int
    resolution: str
    round_count: int
    action_count: int
    attacker_force_id: int
    defender_force_id: int
    source_city_id: int
    target_city_id: int
    attacker_alive_count: int
    defender_alive_count: int
    attacker_troops_after: int
    defender_troops_after: int
    actions: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    settlement: dict[str, Any] = field(default_factory=dict)
    handoff_helper_addr: int = GBA_BATTLE_SCENE_HANDOFF_HELPER_ADDR
    main_loop_addr: int = GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR
    move_exec_addr: int = GBA_BATTLE_SCENE_MOVE_EXEC_ADDR
    target_chooser_addr: int = GBA_BATTLE_SCENE_TARGET_CHOOSER_ADDR
    normal_attack_addr: int = GBA_BATTLE_SCENE_NORMAL_ATTACK_ADDR
    settlement_addr: int = GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR
    native_battle_body_pending: bool = False
    battle_scene_main_loop_modeled: bool = True
    battle_result_presenter: dict[str, Any] = field(default_factory=dict)
    retreat_prompt_packet: dict[str, Any] = field(default_factory=dict)
    native_battle_presenter_pending: bool = False
    native_retreat_prompt_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['actions'] = tuple(dict(a) for a in self.actions)
        data['settlement'] = dict(self.settlement)
        return data


# ---------------------------------------------------------------------------
# Generic state helpers
# ---------------------------------------------------------------------------


def _get_city(state: Any, city_id: int):
    getter = getattr(state, 'get_city', None)
    if callable(getter):
        try:
            return getter(int(city_id))
        except Exception:
            return None
    for city in list(getattr(state, 'cities', []) or []):
        if int(getattr(city, 'id', -1)) == int(city_id):
            return city
    return None


def _get_force(state: Any, force_id: int):
    getter = getattr(state, 'get_force', None)
    if callable(getter):
        try:
            return getter(int(force_id))
        except Exception:
            return None
    for force in list(getattr(state, 'forces', []) or []):
        if int(getattr(force, 'id', -1)) == int(force_id):
            return force
    return None


def _get_officer(state: Any, officer_id: int):
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        try:
            return getter(int(officer_id))
        except Exception:
            return None
    for off in list(getattr(state, 'officers', []) or []):
        if int(getattr(off, 'id', -1)) == int(officer_id):
            return off
    return None


def _battle(state: Any):
    return getattr(state, 'battle', None) if state is not None else None


def _find_unit(battle: Any, officer_id: int):
    if battle is None:
        return None
    for unit in list(getattr(battle, 'units', []) or []):
        if int(getattr(unit, 'officer_id', getattr(unit, 'id', -1))) == int(officer_id):
            return unit
    return None


def _officer_name(officer: Any, fallback: int) -> str:
    return str(getattr(officer, 'name', fallback)) if officer is not None else str(fallback)


def _unit_xy(officer: Any, unit: Any | None = None) -> tuple[int, int]:
    for obj in (unit, officer):
        if obj is None:
            continue
        x = int(getattr(obj, 'battle_runtime_x', getattr(obj, 'battle_x', getattr(obj, 'x', -1))))
        y = int(getattr(obj, 'battle_runtime_y', getattr(obj, 'battle_y', getattr(obj, 'y', -1))))
        if gba_battle_route_valid_cell(x, y):
            return x, y
    return (-1, -1)


def _set_unit_xy(officer: Any, unit: Any | None, x: int, y: int) -> None:
    xi, yi = int(x), int(y)
    for attr, value in (('battle_runtime_x', xi), ('battle_runtime_y', yi), ('battle_x', xi), ('battle_y', yi)):
        if hasattr(officer, attr):
            try:
                setattr(officer, attr, value)
            except Exception:
                pass
    if unit is not None:
        for attr, value in (('x', xi), ('y', yi), ('battle_runtime_x', xi), ('battle_runtime_y', yi)):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, value)
                except Exception:
                    pass


def _troops(officer: Any, unit: Any | None = None) -> int:
    for obj, attrs in (
        (unit, ('soldiers', 'troop_count', 'battle_runtime_b12')),
        (officer, ('battle_runtime_b12', 'unit_soldiers', 'soldiers', 'troop_count')),
    ):
        if obj is None:
            continue
        for attr in attrs:
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value >= 0:
                return max(0, value)
    return 0


def _set_troops(officer: Any, unit: Any | None, value: int) -> None:
    val = max(0, int(value))
    for attr in ('battle_runtime_b12', 'unit_soldiers'):
        if hasattr(officer, attr):
            try:
                setattr(officer, attr, val)
            except Exception:
                pass
    if unit is not None:
        for attr in ('soldiers', 'troop_count', 'battle_runtime_b12'):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, val)
                except Exception:
                    pass


def _side_for_unit(battle: Any, officer: Any, unit: Any | None) -> int:
    fid = -999
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            value = int(getattr(obj, 'force_id'))
        except Exception:
            continue
        if value >= 0:
            fid = value
            break
    if battle is not None:
        if fid == int(getattr(battle, 'attacker_force_id', -1)):
            return 0
        if fid == int(getattr(battle, 'defender_force_id', -2)):
            return 1
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('battle_entry_battle_class', 'battle_class', 'entry_battle_class'):
            try:
                battle_class = int(getattr(obj, attr))
            except Exception:
                continue
            if battle_class >= 0:
                return 0 if battle_class <= 2 else 1
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1))
    if flags >= 0:
        battle_class = ((flags >> 8) & 0x07) - 1
        return 0 if battle_class <= 2 else 1
    try:
        return int(getattr(unit, 'battle_side'))
    except Exception:
        return 0


def _unit_marked_run_away(officer: Any, unit: Any | None = None) -> bool:
    return bool(
        getattr(unit, 'battle_runtime_run_away_retreat', False)
        or getattr(unit, 'battle_runtime_retreated', False)
        or getattr(officer, 'battle_runtime_run_away_retreat', False)
        or getattr(officer, 'battle_runtime_retreated', False)
    )


def _low_layer_for_battle(battle: Any) -> bytes:
    raw = getattr(battle, 'terrain_low_layer', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)):
        data = bytes(raw)
    else:
        try:
            data = bytes((int(v) & 0xFF) for v in raw)
        except Exception:
            data = b''
    if len(data) < GBA_BATTLE_CELL_COUNT:
        data += bytes([1]) * (GBA_BATTLE_CELL_COUNT - len(data))
    return data[:GBA_BATTLE_CELL_COUNT]


def _battle_has_full_terrain_layers(battle: Any) -> bool:
    if battle is None:
        return False
    for attr in ('terrain_raw_layer', 'terrain_low_layer', 'terrain_high_layer'):
        raw = getattr(battle, attr, b'')
        if not isinstance(raw, (bytes, bytearray, memoryview)) or len(bytes(raw)) != GBA_BATTLE_CELL_COUNT:
            return False
    return True


def _ensure_battle_terrain_layers_for_materialize(state: Any, battle: Any, source_city: Any, target_city: Any, packet: Mapping[str, Any]) -> dict[str, Any]:
    if _battle_has_full_terrain_layers(battle):
        return {'ok': True, 'terrain_preloaded': True}
    reinforcement = bool(
        int(packet.get('reinforcement_flag', getattr(state, 'gba_last_war_reinforcement_flag', 0)) or 0)
        or int(packet.get('mode_flag', packet.get('current_city_work_mode_flag', 0)) or 0) != 0
    )
    try:
        layers = load_gba_battle_launch_terrain_layers(source_city, target_city, reinforcement=reinforcement)
        fixed_template = read_gba_battle_fixed_deployment_template()
    except Exception as exc:
        return {
            'ok': False,
            'error_key': 'battle.scene.reason.terrain_load_failed',
            'reason': str(exc),
            'native_battle_body_pending': False,
        }
    battle.terrain_raw_layer = bytes(layers.raw_layer)
    battle.terrain_low_layer = bytes(layers.low_layer)
    battle.terrain_high_layer = bytes(layers.high_layer)
    battle.terrain_map_class = int(getattr(layers, 'map_class', 0)) & 0xFF
    battle.terrain_mode_flag = int(getattr(layers, 'mode_flag', 0)) & 0xFF
    battle.fixed_deployment_template = bytes(fixed_template)
    return {
        'ok': True,
        'terrain_preloaded': False,
        'terrain_loaded_for_materialize': True,
        'map_class': int(getattr(layers, 'map_class', 0)) & 0xFF,
        'mode_flag': int(getattr(layers, 'mode_flag', 0)) & 0xFF,
        'source': str(getattr(layers, 'source', '')),
    }


def _deploy_band_cells(side: int) -> tuple[tuple[int, int], ...]:
    side_i = 0 if int(side) <= 0 else 1
    columns = range(0, 6) if side_i == 0 else range(GBA_BATTLE_WIDTH - 6, GBA_BATTLE_WIDTH)
    cells: list[tuple[int, int]] = []
    for y in range(GBA_BATTLE_HEIGHT):
        for x in columns:
            if gba_battle_route_valid_cell(x, y):
                cells.append((int(x), int(y)))
    return tuple(cells)


def _battle_passable_neighbors(low_layer: bytes, x: int, y: int) -> tuple[tuple[int, int], ...]:
    neighbors: list[tuple[int, int]] = []
    for direction in range(1, 7):
        projected = gba_battle_project_neighbor(low_layer, int(x), int(y), direction, mode=1)
        if not bool(projected.get('ok', False)):
            continue
        nx = int(projected.get('x', -1))
        ny = int(projected.get('y', -1))
        if gba_battle_route_valid_cell(nx, ny) and not gba_battle_cell_blocked(low_layer, nx, ny):
            neighbors.append((nx, ny))
    return tuple(neighbors)


def _battle_passable_components(low_layer: bytes) -> tuple[frozenset[tuple[int, int]], ...]:
    passable = {
        (x, y)
        for y in range(GBA_BATTLE_HEIGHT)
        for x in range(GBA_BATTLE_WIDTH)
        if gba_battle_route_valid_cell(x, y) and not gba_battle_cell_blocked(low_layer, x, y)
    }
    components: list[frozenset[tuple[int, int]]] = []
    seen: set[tuple[int, int]] = set()
    for start in sorted(passable, key=lambda cell: (cell[1], cell[0])):
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        cells: set[tuple[int, int]] = set()
        while stack:
            cell = stack.pop()
            cells.add(cell)
            for neighbor in _battle_passable_neighbors(low_layer, cell[0], cell[1]):
                if neighbor in passable and neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
        components.append(frozenset(cells))
    return tuple(components)


def _battle_component_for_cell(
    components: Sequence[frozenset[tuple[int, int]]],
    cell: tuple[int, int],
) -> frozenset[tuple[int, int]]:
    for component in components:
        if cell in component:
            return component
    return frozenset()


def _terrain_deploy_xy(
    low_layer: bytes,
    preferred_x: int,
    preferred_y: int,
    side: int,
    occupied: set[tuple[int, int]],
    allowed_cells: frozenset[tuple[int, int]] | None = None,
) -> tuple[int, int]:
    preferred = (int(preferred_x), int(preferred_y))
    if (
        gba_battle_route_valid_cell(*preferred)
        and preferred not in occupied
        and not gba_battle_cell_blocked(low_layer, preferred[0], preferred[1])
        and (allowed_cells is None or preferred in allowed_cells)
    ):
        return preferred

    side_i = 0 if int(side) <= 0 else 1
    candidates: list[tuple[int, int]] = []
    for x, y in _deploy_band_cells(side_i):
        if (x, y) in occupied or gba_battle_cell_blocked(low_layer, x, y):
            continue
        if allowed_cells is not None and (x, y) not in allowed_cells:
            continue
        candidates.append((x, y))
    if not candidates and allowed_cells is not None:
        for x, y in sorted(allowed_cells, key=lambda cell: (cell[1], cell[0])):
            if (x, y) in occupied or gba_battle_cell_blocked(low_layer, x, y):
                continue
            candidates.append((x, y))
    if not candidates:
        raise ValueError(f"battle deployment side {side_i} has no passable cells")

    def order_key(cell: tuple[int, int]) -> tuple[int, int, int, int, int]:
        x, y = cell
        side_order_x = x if side_i == 0 else -x
        return (
            gba_battle_hex_distance(preferred[0], preferred[1], x, y),
            abs(y - preferred[1]),
            abs(x - preferred[0]),
            y,
            side_order_x,
        )

    return min(candidates, key=order_key)


def _u16(value: int) -> int:
    return int(value) & 0xFFFF


def _battle_deploy_template_halfwords_081e3780(battle: Any) -> tuple[int, ...]:
    raw = getattr(battle, 'fixed_deployment_template', b'') if battle is not None else b''
    data = bytes(raw) if isinstance(raw, (bytes, bytearray, memoryview)) else b''
    if len(data) != GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT:
        data = bytes(GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE)
    return tuple(int(data[i * 2]) | (int(data[i * 2 + 1]) << 8) for i in range(GBA_BATTLE_CELL_COUNT))


def _battle_city_neighbor_slots_080aaacc(city: Any) -> tuple[int, ...]:
    slots = [int(v) & 0xFF for v in list(getattr(city, 'static_neighbor_slots', []) or [])[:6]]
    while len(slots) < 6:
        slots.append(0xFF)
    return tuple(slots)


def _battle_current_city_id_0200f450_7(battle: Any) -> int:
    cid = int(getattr(battle, 'current_battle_city_id', -1)) if battle is not None else -1
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x07 and int(bytes(raw)[0x07]) != 0xFF:
        cid = int(bytes(raw)[0x07]) & 0xFF
    return cid


def _battle_city_lane_terrain_0803fad0(state: Any, battle: Any, lane_value: int) -> int:
    city = _get_city(state, _battle_current_city_id_0200f450_7(battle))
    if city is None:
        return 0xFF
    lane = int(lane_value) & 0xFF
    for slot, value in enumerate(_battle_city_neighbor_slots_080aaacc(city)):
        if int(value) == lane:
            return int(slot)
    return 0xFF


def _battle_siege_side_gate_0803f050(battle: Any) -> int:
    if _battle_ai_special_terrain_global_gate_0803f000(battle) == 0:
        return 0
    raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
    gate_byte = 0
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x0C:
        gate_byte = int(bytes(raw)[0x0C]) & 0xFF
    table_index = (gate_byte >> 3) & 0x1F
    if table_index >= len(GBA_BATTLE_SIEGE_SIDE_GATE_TABLE):
        return 0
    mask = 0x80 >> (gate_byte & 0x07)
    return int(GBA_BATTLE_SIEGE_SIDE_GATE_TABLE[table_index]) & int(mask)


def _battle_deploy_cell_predicate_0803dafc(
    state: Any,
    battle: Any,
    officer: Any,
    plan: Mapping[str, Any],
    x: int,
    y: int,
    occupied: set[tuple[int, int]],
) -> dict[str, Any]:
    x_i, y_i = int(x), int(y)
    if not gba_battle_route_valid_cell(x_i, y_i):
        return {'ok': False, 'reason': 'invalid_cell', 'predicate_addr': GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR}
    low = _low_layer_for_battle(battle)
    if _battle_ai_cell_bitmap_probe_0803e8ec(battle, x_i, y_i):
        return {'ok': False, 'reason': 'battle_cell_bitmap_set_0803e8ec', 'predicate_addr': GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR}
    if (x_i, y_i) in occupied:
        return {'ok': False, 'reason': 'occupied_0803e028', 'predicate_addr': GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR}
    terrain_lo = int(gba_battle_low_code_at(low, x_i, y_i)) & 0x0F
    unit_type = int(plan.get('unit_type', getattr(officer, 'battle_runtime_unit_type_code', 0))) & 0x0F
    battle_class = int(plan.get('battle_class', _battle_ai_battle_class_0805bc24(officer, None)))
    if terrain_lo == 0x0A and unit_type != GBA_BATTLE_UNIT_CAVALRY:
        return {'ok': False, 'reason': 'terrain_0a_requires_0805ba64', 'terrain_lo': terrain_lo, 'unit_type': unit_type, 'predicate_addr': GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR}
    if _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
        if battle_class == 0:
            ok = terrain_lo in (0, 0x0B)
            expected: tuple[int, ...] = (0, 0x0B)
        elif battle_class in (1, 2):
            ok = terrain_lo == 1
            expected = (1,)
        elif battle_class == 3:
            ok = terrain_lo == 2
            expected = (2,)
        elif battle_class in (4, 5):
            ok = terrain_lo == 3
            expected = (3,)
        else:
            ok = False
            expected = ()
        return {
            'ok': bool(ok),
            'reason': 'special_terrain_class_match' if ok else 'special_terrain_class_mismatch',
            'terrain_lo': terrain_lo,
            'battle_class': battle_class,
            'expected_terrain': expected,
            'predicate_addr': GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR,
        }
    if battle_class == 0:
        ok = terrain_lo == 6
        expected_terrain = 6
    else:
        lane_value = int(plan.get('lane_value', _battle_ai_officer_lane_08006dc8(officer))) & 0xFF
        expected_terrain = _battle_city_lane_terrain_0803fad0(state, battle, lane_value)
        ok = terrain_lo == expected_terrain
    return {
        'ok': bool(ok),
        'reason': 'city_lane_terrain_match' if ok else 'city_lane_terrain_mismatch',
        'terrain_lo': terrain_lo,
        'battle_class': battle_class,
        'expected_terrain': int(expected_terrain),
        'predicate_addr': GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR,
    }


def _battle_deploy_cell_and_siege_predicate_0803dcb4(
    state: Any,
    battle: Any,
    officer: Any,
    plan: Mapping[str, Any],
    x: int,
    y: int,
    occupied: set[tuple[int, int]],
) -> dict[str, Any]:
    unit_type = int(plan.get('unit_type', getattr(officer, 'battle_runtime_unit_type_code', 0))) & 0x0F
    projection: dict[str, Any] = {'applied': False}
    if unit_type in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT):
        direction = 2 if _battle_siege_side_gate_0803f050(battle) != 0 else 6
        projected = gba_battle_project_neighbor(_low_layer_for_battle(battle), int(x), int(y), direction, mode=0)
        projection = {'applied': True, 'dir': int(direction), 'project': dict(projected)}
        if not bool(projected.get('ok', False)):
            return {'ok': False, 'reason': 'siege_projection_failed_0803f7b8', 'projection': projection, 'predicate_addr': GBA_BATTLE_DEPLOY_CELL_AND_SIEGE_PREDICATE_ADDR}
        projected_pred = _battle_deploy_cell_predicate_0803dafc(
            state, battle, officer, plan, int(projected.get('x', -1)), int(projected.get('y', -1)), occupied
        )
        projection['predicate'] = dict(projected_pred)
        if not bool(projected_pred.get('ok', False)):
            return {'ok': False, 'reason': 'siege_projected_cell_rejected_0803dafc', 'projection': projection, 'predicate_addr': GBA_BATTLE_DEPLOY_CELL_AND_SIEGE_PREDICATE_ADDR}
    current = _battle_deploy_cell_predicate_0803dafc(state, battle, officer, plan, int(x), int(y), occupied)
    return {
        'ok': bool(current.get('ok', False)),
        'reason': 'placement_clear' if bool(current.get('ok', False)) else str(current.get('reason', 'cell_rejected_0803dafc')),
        'current': dict(current),
        'projection': projection,
        'predicate_addr': GBA_BATTLE_DEPLOY_CELL_AND_SIEGE_PREDICATE_ADDR,
    }


def _battle_deploy_grid_08047990(
    state: Any,
    battle: Any,
    reference: tuple[Any, Mapping[str, Any]] | None,
    occupied: set[tuple[int, int]],
) -> tuple[int, ...]:
    if reference is None:
        return tuple(0 for _ in range(GBA_BATTLE_CELL_COUNT))
    ref_officer, ref_plan = reference
    grid: list[int] = []
    template = _battle_deploy_template_halfwords_081e3780(battle)
    for idx, marker in enumerate(template):
        x, y = idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH
        if int(marker) != 0:
            grid.append(0)
            continue
        pred = _battle_deploy_cell_and_siege_predicate_0803dcb4(state, battle, ref_officer, ref_plan, x, y, occupied)
        grid.append(0xFFFF if bool(pred.get('ok', False)) else 0)
    return tuple(grid)


def _battle_deploy_score_distance_0802d028(x: int, y: int, grid: Sequence[int]) -> int:
    best = 0xFF
    for idx, value in enumerate(list(grid)[:GBA_BATTLE_CELL_COUNT]):
        if int(value) == 0:
            continue
        gx, gy = idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH
        distance = int(gba_battle_hex_distance(int(x), int(y), gx, gy)) & 0xFFFF
        if distance < best or (distance == best and hasattr(rng, 'rand') and int(rng.rand(100)) < 0x32):
            best = distance
    return int(best) & 0xFFFF


def _battle_deploy_class0_probe_08047944(battle: Any, officer: Any, plan: Mapping[str, Any], x: int, y: int) -> int:
    battle_class = int(plan.get('battle_class', _battle_ai_battle_class_0805bc24(officer, None)))
    if battle_class != 0:
        return 0
    if _battle_ai_special_terrain_global_gate_0803f000(battle) == 0:
        return 0
    terrain_lo = int(gba_battle_low_code_at(_low_layer_for_battle(battle), int(x), int(y))) & 0x0F
    return 1 if terrain_lo == 0x0B else 0


def _battle_deploy_fixed_08047a58(
    state: Any,
    battle: Any,
    officer: Any,
    plan: Mapping[str, Any],
    mode_heads: Mapping[int, tuple[Any, Mapping[str, Any]]],
    occupied: set[tuple[int, int]],
) -> dict[str, Any]:
    battle_class = int(plan.get('battle_class', _battle_ai_battle_class_0805bc24(officer, None)))
    side = _battle_ai_side_from_mode_0803ff80(battle_class)
    reference_mode = 0 if int(side) == 1 else 3
    grid = _battle_deploy_grid_08047990(state, battle, mode_heads.get(reference_mode), occupied)
    best_score = 0xFFFF
    best_x = 0
    best_y = 0
    found = False
    bias_flag = int(plan.get('placement_bias_flag', 0)) & 0xFF
    candidates: list[dict[str, Any]] = []
    for y in range(GBA_BATTLE_HEIGHT):
        for x in range(GBA_BATTLE_WIDTH):
            idx = y * GBA_BATTLE_WIDTH + x
            if int(grid[idx]) != 0:
                continue
            pred = _battle_deploy_cell_and_siege_predicate_0803dcb4(state, battle, officer, plan, x, y, occupied)
            if not bool(pred.get('ok', False)):
                continue
            score = _u16(_battle_deploy_score_distance_0802d028(x, y, grid) * 2)
            score = _u16(score + (int(rng.rand(5)) if hasattr(rng, 'rand') else 0))
            if _battle_deploy_class0_probe_08047944(battle, officer, plan, x, y) == 0:
                score = _u16(score + 4)
            terrain_lo = int(gba_battle_low_code_at(_low_layer_for_battle(battle), x, y)) & 0x0F
            if battle_class == 0 and terrain_lo != 0x0A and bias_flag != 0:
                score = 0xFFFF
            candidates.append({'x': x, 'y': y, 'score': score, 'terrain_lo': terrain_lo})
            if not found or score < best_score:
                best_score = score
                best_x = x
                best_y = y
                found = True
    return {
        'x': int(best_x),
        'y': int(best_y),
        'score': int(best_score),
        'selector_addr': GBA_BATTLE_DEPLOY_FIXED_SELECTOR_ADDR,
        'grid_builder_addr': GBA_BATTLE_DEPLOY_GRID_BUILDER_ADDR,
        'reference_mode': int(reference_mode),
        'candidate_count': len(candidates),
        'candidates': tuple(candidates[:24]),
    }


def _battle_deploy_weighted_08047cd4(
    state: Any,
    battle: Any,
    officer: Any,
    plan: Mapping[str, Any],
    mode_heads: Mapping[int, tuple[Any, Mapping[str, Any]]],
    occupied: set[tuple[int, int]],
) -> dict[str, Any]:
    grid = _battle_deploy_grid_08047990(state, battle, mode_heads.get(0), occupied)
    best_score = 0
    best_x = 0
    best_y = 0
    found = False
    candidates: list[dict[str, Any]] = []
    for y in range(GBA_BATTLE_HEIGHT):
        for x in range(GBA_BATTLE_WIDTH):
            idx = y * GBA_BATTLE_WIDTH + x
            if int(grid[idx]) != 0:
                continue
            pred = _battle_deploy_cell_and_siege_predicate_0803dcb4(state, battle, officer, plan, x, y, occupied)
            if bool(pred.get('ok', False)):
                score = _u16(5 + _battle_deploy_score_distance_0802d028(x, y, grid) * 2)
                score = _u16(score + (int(rng.rand(5)) if hasattr(rng, 'rand') else 0))
                terrain_lo = int(gba_battle_low_code_at(_low_layer_for_battle(battle), x, y)) & 0x0F
                if terrain_lo != 0x0A:
                    score = _u16(score - (int(rng.rand(5)) if hasattr(rng, 'rand') else 0))
            else:
                terrain_lo = int(gba_battle_low_code_at(_low_layer_for_battle(battle), x, y)) & 0x0F if gba_battle_route_valid_cell(x, y) else -1
                score = 0
            candidates.append({'x': x, 'y': y, 'score': score, 'terrain_lo': terrain_lo, 'accepted': bool(pred.get('ok', False))})
            if bool(pred.get('ok', False)) and (not found or score > best_score):
                best_score = score
                best_x = x
                best_y = y
                found = True
    return {
        'x': int(best_x),
        'y': int(best_y),
        'score': int(best_score),
        'selector_addr': GBA_BATTLE_DEPLOY_WEIGHTED_SELECTOR_ADDR,
        'grid_builder_addr': GBA_BATTLE_DEPLOY_GRID_BUILDER_ADDR,
        'reference_mode': 0,
        'candidate_count': len(candidates),
        'candidates': tuple(candidates[:24]),
    }


def _battle_deploy_random_08047ea8(
    state: Any,
    battle: Any,
    officer: Any,
    plan: Mapping[str, Any],
    occupied: set[tuple[int, int]],
) -> dict[str, Any]:
    while True:
        x = int(rng.rand(0x14)) if hasattr(rng, 'rand') else 0
        y_mod = 0x0A if (x & 1) else 0x0B
        y = int(rng.rand(y_mod)) if hasattr(rng, 'rand') else 0
        pred = _battle_deploy_cell_and_siege_predicate_0803dcb4(state, battle, officer, plan, x, y, occupied)
        if bool(pred.get('ok', False)):
            return {
                'x': int(x),
                'y': int(y),
                'selector_addr': GBA_BATTLE_DEPLOY_RANDOM_SELECTOR_ADDR,
                'predicate': dict(pred),
            }


def _battle_deploy_dispatch_08047f40(
    state: Any,
    battle: Any,
    officer: Any,
    plan: Mapping[str, Any],
    mode_heads: Mapping[int, tuple[Any, Mapping[str, Any]]],
    occupied: set[tuple[int, int]],
) -> dict[str, Any]:
    if _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
        selected = _battle_deploy_fixed_08047a58(state, battle, officer, plan, mode_heads, occupied)
        branch = 'fixed_08047a58'
    elif _battle_ai_direct_move_current_gate_0803efbc(battle) != 0:
        battle_class = int(plan.get('battle_class', _battle_ai_battle_class_0805bc24(officer, None)))
        if battle_class != 0:
            selected = _battle_deploy_random_08047ea8(state, battle, officer, plan, occupied)
            branch = 'random_class_nonzero_08047ea8'
        elif _battle_ai_head_active_0805bea8(officer, None):
            selected = _battle_deploy_weighted_08047cd4(state, battle, officer, plan, mode_heads, occupied)
            branch = 'weighted_head_active_08047cd4'
        elif hasattr(rng, 'rand') and int(rng.rand(100)) < 0x5A:
            selected = _battle_deploy_weighted_08047cd4(state, battle, officer, plan, mode_heads, occupied)
            branch = 'weighted_rand90_08047cd4'
        else:
            selected = _battle_deploy_random_08047ea8(state, battle, officer, plan, occupied)
            branch = 'random_rand90_failed_08047ea8'
    else:
        selected = _battle_deploy_random_08047ea8(state, battle, officer, plan, occupied)
        branch = 'random_no_current_gate_08047ea8'
    return {
        **dict(selected),
        'dispatch_addr': GBA_BATTLE_INITIAL_DEPLOY_DISPATCH_ADDR,
        'xy_write_addr': GBA_BATTLE_DEPLOY_XY_WRITE_ADDR,
        'branch': branch,
    }


def _battle_deploy_runtime_strength_0805acf8_from_plan(officer: Any, plan: Mapping[str, Any]) -> int:
    try:
        value = int(plan.get('runtime_troops', 0))
    except Exception:
        value = 0
    if value <= 0:
        value = max(0, int(getattr(officer, 'unit_soldiers', 0) or 0))
    return max(0, value)


def _battle_deploy_mode_unit_score_08040404_from_plans(
    mode_rows: Mapping[int, Sequence[tuple[Any, Mapping[str, Any]]]],
    mode: int,
    selector: int,
) -> int:
    unit_by_selector = {
        0: GBA_BATTLE_UNIT_CAVALRY,
        1: GBA_BATTLE_UNIT_XBOW,
        2: GBA_BATTLE_UNIT_STRONG_XBOW,
        3: GBA_BATTLE_UNIT_AUTO_XBOW,
        4: GBA_BATTLE_UNIT_RAM,
        5: GBA_BATTLE_UNIT_CATAPULT,
    }
    target_unit = unit_by_selector.get(int(selector))
    if target_unit is None:
        return 0
    total = 0
    for officer, plan in tuple(mode_rows.get(int(mode), ())):
        try:
            unit_type = int(plan.get('unit_type', getattr(officer, 'battle_runtime_unit_type_code', 0))) & 0x0F
        except Exception:
            unit_type = 0
        if unit_type != int(target_unit):
            continue
        if int(selector) <= 3:
            total += _battle_deploy_runtime_strength_0805acf8_from_plan(officer, plan) // 100
        else:
            total += 1
    return max(0, int(total))


def _battle_deploy_mode_strength_hundreds_0802dfd4_from_plans(
    mode_rows: Mapping[int, Sequence[tuple[Any, Mapping[str, Any]]]],
    mode: int,
) -> int:
    total = 0
    for officer, plan in tuple(mode_rows.get(int(mode), ())):
        total += _battle_deploy_runtime_strength_0805acf8_from_plan(officer, plan)
    return max(0, int(total) // 100)


def _battle_deploy_side_strength_hundreds_0802e094_from_plans(
    mode_rows: Mapping[int, Sequence[tuple[Any, Mapping[str, Any]]]],
    side: int,
) -> int:
    side_i = int(side) & 1
    total = 0
    for mode, rows in dict(mode_rows).items():
        if _battle_ai_side_from_mode_0803ff80(int(mode)) != side_i:
            continue
        for officer, plan in tuple(rows):
            total += _battle_deploy_runtime_strength_0805acf8_from_plan(officer, plan)
    return max(0, int(total) // 100)


def _battle_force_success_gate_0200fd60(battle: Any) -> bool:
    if battle is None:
        return False
    for name in (
        'battle_strategy_force_success_gate_0200fd60',
        'strategy_force_success_gate_0200fd60',
        'gba_strategy_force_success_gate_0200fd60',
    ):
        try:
            if int(getattr(battle, name, 0)) != 0:
                return True
        except Exception:
            continue
    return False


def _battle_runtime_a_capability_flags_080067c4_0c(officer: Any) -> int:
    if officer is None:
        return 0
    try:
        return int(getattr(officer, 'gba_runtime_a_capability_flags')) & 0xFFFFFFFF
    except Exception:
        pass
    raw = getattr(officer, 'gba_runtime_a_raw_record', b'')
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) >= 0x10:
        data = bytes(raw)
        return int.from_bytes(data[0x0C:0x10], 'little') & 0xFFFFFFFF
    return 0


def _battle_deploy_special_capable_members_0804db74(
    state: Any,
    battle: Any,
    officer: Any,
) -> tuple[Any, ...]:
    if officer is None:
        return ()
    root, _root_unit, _root_id = _battle_ai_linked_root_0805a6b8(state, officer, None)
    if root is None:
        root = officer
    force_success = _battle_force_success_gate_0200fd60(battle)
    bit_mask = 1 << GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT
    out: list[Any] = []
    for member in _battle_ai_linked_member_officers(state, root):
        if force_success or (_battle_runtime_a_capability_flags_080067c4_0c(member) & bit_mask) != 0:
            out.append(member)
    return tuple(out)


def _battle_deploy_special_probe_080481d0_from_plans(
    state: Any,
    battle: Any,
    mode_rows: Mapping[int, Sequence[tuple[Any, Mapping[str, Any]]]],
    mode: int,
) -> dict[str, Any]:
    considered: list[dict[str, Any]] = []
    for officer, plan in tuple(mode_rows.get(int(mode), ())):
        members = _battle_deploy_special_capable_members_0804db74(state, battle, officer)
        row = {
            'officer_id': int(getattr(officer, 'id', -1)),
            'battle_class': int(plan.get('battle_class', -1)),
            'capable_member_ids': tuple(int(getattr(member, 'id', -1)) for member in members),
        }
        considered.append(row)
        if members:
            return {
                'ok': True,
                'value': True,
                'reason': 'capable_member_found',
                'mode': int(mode),
                'selected_officer_id': int(getattr(officer, 'id', -1)),
                'capable_member_ids': tuple(int(getattr(member, 'id', -1)) for member in members),
                'considered': tuple(considered),
                'probe_addr': GBA_BATTLE_DEPLOY_PLACEMENT_BIAS_SPECIAL_PROBE_ADDR,
                'collector_addr': GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_COLLECTOR_ADDR,
                'shared_collector_addr': GBA_BATTLE_DEPLOY_SPECIAL_SHARED_CAPABILITY_COLLECTOR_ADDR,
                'capability_idx': GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_IDX,
                'capability_bit': GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT,
                'force_success_scratch_addr': GBA_BATTLE_FORCE_SUCCESS_SCRATCH_ADDR,
                'force_success_gate_0200fd60': bool(_battle_force_success_gate_0200fd60(battle)),
            }
    return {
        'ok': True,
        'value': False,
        'reason': 'no_capable_member',
        'mode': int(mode),
        'considered': tuple(considered),
        'probe_addr': GBA_BATTLE_DEPLOY_PLACEMENT_BIAS_SPECIAL_PROBE_ADDR,
        'collector_addr': GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_COLLECTOR_ADDR,
        'shared_collector_addr': GBA_BATTLE_DEPLOY_SPECIAL_SHARED_CAPABILITY_COLLECTOR_ADDR,
        'capability_idx': GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_IDX,
        'capability_bit': GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT,
        'force_success_scratch_addr': GBA_BATTLE_FORCE_SUCCESS_SCRATCH_ADDR,
        'force_success_gate_0200fd60': bool(_battle_force_success_gate_0200fd60(battle)),
    }


def _battle_deploy_current_work_halfword0_0200f450(battle: Any) -> int:
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) >= 2:
        data = bytes(raw)
        return int(data[0]) | (int(data[1]) << 8)
    return 0


def _battle_deploy_placement_bias_0804822c_08049100(
    state: Any,
    battle: Any,
    side: int,
    mode_rows: Mapping[int, Sequence[tuple[Any, Mapping[str, Any]]]],
) -> dict[str, Any]:
    side_i = int(side) & 1
    mode = 3 if side_i == 1 else 0
    flag = 1
    detail: dict[str, Any] = {
        'side': side_i,
        'mode': int(mode),
        'placement_bias_flag': int(flag),
        'attacker_loop_addr': GBA_BATTLE_INITIAL_DEPLOY_ATTACKER_LOOP_ADDR,
        'side_loop_addr': GBA_BATTLE_INITIAL_DEPLOY_SIDE_LOOP_ADDR,
    }
    if mode == 0 and _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
        defender_catapult_count = _battle_deploy_mode_unit_score_08040404_from_plans(mode_rows, 3, 5)
        attacker_xbow_hundreds = _battle_deploy_mode_unit_score_08040404_from_plans(mode_rows, 0, 1)
        attacker_strong_xbow_hundreds = _battle_deploy_mode_unit_score_08040404_from_plans(mode_rows, 0, 2)
        attacker_auto_xbow_hundreds = _battle_deploy_mode_unit_score_08040404_from_plans(mode_rows, 0, 3)
        attacker_mode0_hundreds = _battle_deploy_mode_strength_hundreds_0802dfd4_from_plans(mode_rows, 0)
        attacker_side_hundreds = _battle_deploy_side_strength_hundreds_0802e094_from_plans(mode_rows, 0)
        defender_side_hundreds = _battle_deploy_side_strength_hundreds_0802e094_from_plans(mode_rows, 1)
        special_probe = _battle_deploy_special_probe_080481d0_from_plans(state, battle, mode_rows, 0)
        special_probe_value = bool(special_probe.get('value', False))
        has_attacker_ranged_or_special = bool(
            attacker_xbow_hundreds != 0
            or attacker_strong_xbow_hundreds != 0
            or attacker_auto_xbow_hundreds != 0
            or special_probe_value
        )
        first_gate_keeps_bias = bool(
            ((defender_side_hundreds * 5) // 2) >= attacker_mode0_hundreds
            and defender_catapult_count == 0
            and has_attacker_ranged_or_special
        )
        city = _current_battle_city(state, battle)
        city_metric = _battle_ai_city_metric_080a8724(city)
        food_value = int(gba_battle_side_local_food_getter(state, 0).get('value', 0))
        denominator = (max(0, attacker_side_hundreds + city_metric) // 3) + 1
        food_ratio = food_value // max(1, denominator)
        work_halfword0 = _battle_deploy_current_work_halfword0_0200f450(battle)
        threshold = ((0x1E - int(work_halfword0)) * 9) // 10
        if not first_gate_keeps_bias or food_ratio < threshold:
            flag = 0
        detail.update({
            'placement_bias_flag': int(flag),
            'special_gate_0803f000': 1,
            'defender_catapult_count_08040404_mode3_selector5': int(defender_catapult_count),
            'attacker_xbow_hundreds_08040404_mode0_selector1': int(attacker_xbow_hundreds),
            'attacker_strong_xbow_hundreds_08040404_mode0_selector2': int(attacker_strong_xbow_hundreds),
            'attacker_auto_xbow_hundreds_08040404_mode0_selector3': int(attacker_auto_xbow_hundreds),
            'attacker_mode0_hundreds_0802dfd4': int(attacker_mode0_hundreds),
            'attacker_side_hundreds_0802e094': int(attacker_side_hundreds),
            'defender_side_hundreds_0802e094': int(defender_side_hundreds),
            'special_probe_080481d0': bool(special_probe_value),
            'special_probe_detail_080481d0': dict(special_probe),
            'first_gate_keeps_bias': bool(first_gate_keeps_bias),
            'city_metric_080a8724': int(city_metric),
            'food_value_0803da04': int(food_value),
            'food_ratio_080cbb6c': int(food_ratio),
            'current_work_halfword0_0200f450': int(work_halfword0),
            'threshold': int(threshold),
        })
    return detail


def _refresh_readiness(officer: Any, unit: Any | None = None, minimum: int = 7) -> None:
    cur = int(getattr(officer, 'battle_runtime_b16', getattr(unit, 'runtime_readiness_byte', 0)) or 0)
    new = max(cur, int(minimum))
    if hasattr(officer, 'battle_runtime_b16'):
        try:
            officer.battle_runtime_b16 = new
        except Exception:
            pass
    if unit is not None:
        for attr in ('runtime_readiness_byte', 'movement'):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, max(int(getattr(unit, attr, 0) or 0), new))
                except Exception:
                    pass


def _alive_unit_rows(state: Any, battle: Any, side: int | None = None) -> list[tuple[Any, Any, int]]:
    rows: list[tuple[Any, Any, int]] = []
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        off = _get_officer(state, oid)
        if off is None or not bool(getattr(off, 'is_alive', True)):
            continue
        if _unit_marked_run_away(off, unit):
            continue
        troops = _troops(off, unit)
        if troops <= 0:
            _set_troops(off, unit, 0)
            continue
        row_side = _side_for_unit(battle, off, unit)
        if side is not None and row_side != int(side):
            continue
        rows.append((off, unit, row_side))
    rows.sort(key=lambda row: (int(row[2]), int(getattr(row[0], 'id', 0))))
    return rows


def _run_away_unit_rows(state: Any, battle: Any, side: int | None = None) -> list[tuple[Any, Any, int]]:
    rows: list[tuple[Any, Any, int]] = []
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        off = _get_officer(state, oid)
        if off is None or not bool(getattr(off, 'is_alive', True)):
            continue
        if not _unit_marked_run_away(off, unit):
            continue
        if _troops(off, unit) <= 0:
            continue
        row_side = _side_for_unit(battle, off, unit)
        if side is not None and row_side != int(side):
            continue
        rows.append((off, unit, row_side))
    rows.sort(key=lambda row: (int(row[2]), int(getattr(row[0], 'id', 0))))
    return rows


def _total_troops(state: Any, battle: Any, side: int) -> int:
    return sum(_troops(off, unit) for off, unit, _ in _alive_unit_rows(state, battle, side))


# ---------------------------------------------------------------------------
# Current-battle city / side-local supply helpers (`EVERYTURN2` tail)
# ---------------------------------------------------------------------------

def _battle_mode_flag(battle: Any) -> int:
    raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
    try:
        if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x10:
            return int(raw[0x10]) & 0xFF
    except Exception:
        pass
    return int(getattr(battle, 'terrain_mode_flag', 0)) & 0xFF


def _current_battle_city(state: Any, battle: Any):
    cid = int(getattr(battle, 'current_battle_city_id', -1)) if battle is not None else -1
    if cid < 0:
        raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
        try:
            if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x07 and int(raw[0x07]) != 0xFF:
                cid = int(raw[0x07]) & 0xFF
        except Exception:
            pass
    return _get_city(state, cid)


def _supply_dict(battle: Any, attr: str) -> dict[int, int]:
    raw = getattr(battle, attr, {}) if battle is not None else {}
    if isinstance(raw, dict):
        return {int(k): max(0, int(v)) for k, v in raw.items()}
    return {}


def _battle_sync_side_local_gold_raw_mirrors(
    state: Any,
    battle: Any,
    side: int,
    mode_flag: int,
    city: Any,
    value: int,
) -> dict[str, Any]:
    """Write the exact u16 gold lane into every already-materialized raw mirror."""
    side_i = int(side) & 1
    value_i = int(value) & 0xFFFF
    trace: dict[str, Any] = {
        'branch': 'current_battle_city_gold' if int(mode_flag) == 0 and side_i == 0 else 'current_city_work_side_gold',
        'value_u16': int(value_i),
        'current_city_work_present': False,
        'current_city_work_patched': False,
        'city_record_present': False,
        'city_record_patched': False,
        'city_table_present': False,
        'city_table_patched': False,
    }
    if int(mode_flag) != 0 or side_i != 0:
        raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
        if isinstance(raw, memoryview):
            raw = raw.tobytes()
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        if raw:
            if not isinstance(raw, bytes):
                raise ValueError('0x0803D79C current-city-work mirror must be bytes')
            offset = GBA_BATTLE_CURRENT_CITY_WORK_SIDE_GOLD_OFFSET + side_i * 2
            if len(raw) < offset + 2:
                raise ValueError(f'0x0803D79C current-city-work mirror is too short: {len(raw)}')
            buf = bytearray(raw)
            trace['current_city_work_present'] = True
            trace['current_city_work_offset'] = int(offset)
            trace['current_city_work_before_u16'] = int.from_bytes(buf[offset:offset + 2], 'little')
            buf[offset:offset + 2] = value_i.to_bytes(2, 'little')
            battle.gba_current_city_work_raw = bytes(buf)
            trace['current_city_work_patched'] = True
        return trace

    if city is None:
        raise ValueError('0x0803D79C mode 0 side 0 requires the current battle city')
    city_id = int(getattr(city, 'id', -1))
    trace['city_id'] = int(city_id)
    record = getattr(city, 'gba_runtime_raw_record', b'')
    if isinstance(record, memoryview):
        record = record.tobytes()
    elif isinstance(record, bytearray):
        record = bytes(record)
    if record:
        if not isinstance(record, bytes) or len(record) < 0x5C:
            raise ValueError(
                f'0x080A8608 city runtime record must be at least 0x5C bytes, got '
                f'{len(record) if hasattr(record, "__len__") else "non-bytes"}'
            )
        buf = bytearray(record)
        offset = GBA_BATTLE_CITY_RUNTIME_GOLD_OFFSET
        trace['city_record_present'] = True
        trace['city_record_offset'] = int(offset)
        trace['city_record_before_u16'] = int.from_bytes(buf[offset:offset + 2], 'little')
        buf[offset:offset + 2] = value_i.to_bytes(2, 'little')
        city.gba_runtime_raw_record = bytes(buf)
        trace['city_record_patched'] = True

    table = getattr(state, 'gba_city_runtime_table_raw', b'') if state is not None else b''
    if isinstance(table, memoryview):
        table = table.tobytes()
    elif isinstance(table, bytearray):
        table = bytes(table)
    if table:
        if not isinstance(table, bytes):
            raise ValueError('0x080A8608 city runtime table mirror must be bytes')
        if not 0 <= city_id < 43:
            raise ValueError(f'0x080A8608 cannot address city {city_id} in the 43-row runtime table')
        offset = city_id * 0x5C + GBA_BATTLE_CITY_RUNTIME_GOLD_OFFSET
        if len(table) < offset + 2:
            raise ValueError(f'0x080A8608 city runtime table is too short for city {city_id}: {len(table)}')
        buf = bytearray(table)
        trace['city_table_present'] = True
        trace['city_table_offset'] = int(offset)
        trace['city_table_before_u16'] = int.from_bytes(buf[offset:offset + 2], 'little')
        buf[offset:offset + 2] = value_i.to_bytes(2, 'little')
        state.gba_city_runtime_table_raw = bytes(buf)
        trace['city_table_patched'] = True
    return trace


def _battle_sync_side_local_food_raw_mirrors(
    state: Any,
    battle: Any,
    side: int,
    mode_flag: int,
    city: Any,
    value: int,
) -> dict[str, Any]:
    """Write the exact u16 food lane into every already-materialized raw mirror."""
    side_i = int(side) & 1
    value_i = int(value) & 0xFFFF
    trace: dict[str, Any] = {
        'branch': 'current_battle_city_food' if int(mode_flag) == 0 and side_i == 0 else 'current_city_work_side_food',
        'value_u16': int(value_i),
        'current_city_work_present': False,
        'current_city_work_patched': False,
        'city_record_present': False,
        'city_record_patched': False,
        'city_table_present': False,
        'city_table_patched': False,
    }
    if int(mode_flag) != 0 or side_i != 0:
        raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
        if isinstance(raw, memoryview):
            raw = raw.tobytes()
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        if raw:
            if not isinstance(raw, bytes):
                raise ValueError('0x0803D9B0 current-city-work mirror must be bytes')
            offset = GBA_BATTLE_CURRENT_CITY_WORK_SIDE_FOOD_OFFSET + side_i * 2
            if len(raw) < offset + 2:
                raise ValueError(f'0x0803D9B0 current-city-work mirror is too short: {len(raw)}')
            buf = bytearray(raw)
            trace['current_city_work_present'] = True
            trace['current_city_work_offset'] = int(offset)
            trace['current_city_work_before_u16'] = int.from_bytes(buf[offset:offset + 2], 'little')
            buf[offset:offset + 2] = value_i.to_bytes(2, 'little')
            battle.gba_current_city_work_raw = bytes(buf)
            trace['current_city_work_patched'] = True
        return trace

    if city is None:
        raise ValueError('0x0803D9B0 mode 0 side 0 requires the current battle city')
    city_id = int(getattr(city, 'id', -1))
    trace['city_id'] = int(city_id)
    record = getattr(city, 'gba_runtime_raw_record', b'')
    if isinstance(record, memoryview):
        record = record.tobytes()
    elif isinstance(record, bytearray):
        record = bytes(record)
    if record:
        if not isinstance(record, bytes) or len(record) < 0x5C:
            raise ValueError(
                f'0x080A86E8 city runtime record must be at least 0x5C bytes, got '
                f'{len(record) if hasattr(record, "__len__") else "non-bytes"}'
            )
        buf = bytearray(record)
        offset = GBA_BATTLE_CITY_RUNTIME_FOOD_OFFSET
        trace['city_record_present'] = True
        trace['city_record_offset'] = int(offset)
        trace['city_record_before_u16'] = int.from_bytes(buf[offset:offset + 2], 'little')
        buf[offset:offset + 2] = value_i.to_bytes(2, 'little')
        city.gba_runtime_raw_record = bytes(buf)
        trace['city_record_patched'] = True

    table = getattr(state, 'gba_city_runtime_table_raw', b'') if state is not None else b''
    if isinstance(table, memoryview):
        table = table.tobytes()
    elif isinstance(table, bytearray):
        table = bytes(table)
    if table:
        if not isinstance(table, bytes):
            raise ValueError('0x080A86E8 city runtime table mirror must be bytes')
        if not 0 <= city_id < 43:
            raise ValueError(f'0x080A86E8 cannot address city {city_id} in the 43-row runtime table')
        offset = city_id * 0x5C + GBA_BATTLE_CITY_RUNTIME_FOOD_OFFSET
        if len(table) < offset + 2:
            raise ValueError(f'0x080A86E8 city runtime table is too short for city {city_id}: {len(table)}')
        buf = bytearray(table)
        trace['city_table_present'] = True
        trace['city_table_offset'] = int(offset)
        trace['city_table_before_u16'] = int.from_bytes(buf[offset:offset + 2], 'little')
        buf[offset:offset + 2] = value_i.to_bytes(2, 'little')
        state.gba_city_runtime_table_raw = bytes(buf)
        trace['city_table_patched'] = True
    return trace


def gba_battle_side_local_food_getter(state: Any, side: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    if mode_flag == 0 and side_i == 0 and city is not None:
        value = max(0, int(getattr(city, 'food', 0))) & 0xFFFF
        source = 'current_battle_city_food_0x080A8644'
    else:
        supplies = _supply_dict(battle, 'side_local_food_by_side')
        value = max(0, int(supplies.get(side_i, 0))) & 0xFFFF
        source = 'current_city_work_plus_0x2E_side_local_food'
    return {'side': side_i, 'value': value, 'source': source, 'mode_flag': mode_flag, 'getter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_GETTER_ADDR}


def gba_battle_side_local_food_setter(state: Any, side: int, value: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    value_i = max(0, int(value)) & 0xFFFF
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    supplies = _supply_dict(battle, 'side_local_food_by_side')
    before = int(gba_battle_side_local_food_getter(state, side_i).get('value', 0))
    supplies[side_i] = value_i
    if battle is not None:
        try:
            battle.side_local_food_by_side = dict(supplies)
        except Exception:
            pass
    mirrored_city = False
    if mode_flag == 0 and side_i == 0 and city is not None:
        try:
            city.food = value_i
            mirrored_city = True
        except Exception:
            pass
    raw_sync = _battle_sync_side_local_food_raw_mirrors(
        state,
        battle,
        side_i,
        mode_flag,
        city,
        value_i,
    )
    return {
        'side': side_i,
        'before': before,
        'after': value_i,
        'mirrored_current_battle_city': mirrored_city,
        'setter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_SETTER_ADDR,
        'raw_mirror_write': dict(raw_sync),
    }


def gba_battle_side_local_food_subtract(state: Any, side: int, amount: int) -> dict[str, Any]:
    before = int(gba_battle_side_local_food_getter(state, side).get('value', 0))
    amount_i = max(0, int(amount))
    after = max(0, before - amount_i)
    rec = gba_battle_side_local_food_setter(state, side, after)
    rec.update({'amount': amount_i, 'subtract_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_SUBTRACT_ADDR})
    return rec


def gba_battle_side_local_gold_getter(state: Any, side: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    if mode_flag == 0 and side_i == 0 and city is not None:
        value = max(0, int(getattr(city, 'gold', 0)))
        source = 'current_battle_city_gold_0x080A8564'
    else:
        supplies = _supply_dict(battle, 'side_local_gold_by_side')
        value = max(0, int(supplies.get(side_i, 0)))
        source = 'current_city_work_side_local_gold'
    return {'side': side_i, 'value': value, 'source': source, 'mode_flag': mode_flag, 'getter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_GETTER_ADDR}


def gba_battle_side_local_gold_setter(state: Any, side: int, value: int) -> dict[str, Any]:
    battle = _battle(state)
    side_i = int(side) & 1
    value_i = max(0, int(value))
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    supplies = _supply_dict(battle, 'side_local_gold_by_side')
    before = int(gba_battle_side_local_gold_getter(state, side_i).get('value', 0))
    supplies[side_i] = value_i
    if battle is not None:
        try:
            battle.side_local_gold_by_side = dict(supplies)
        except Exception:
            pass
    mirrored_city = False
    if mode_flag == 0 and side_i == 0 and city is not None:
        try:
            city.gold = value_i
            mirrored_city = True
        except Exception:
            pass
    raw_sync = _battle_sync_side_local_gold_raw_mirrors(
        state,
        battle,
        side_i,
        mode_flag,
        city,
        value_i,
    )
    return {
        'side': side_i,
        'before': before,
        'after': value_i,
        'mirrored_current_battle_city': mirrored_city,
        'setter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_SETTER_ADDR,
        'raw_mirror_write': dict(raw_sync),
    }


def gba_battle_side_local_gold_subtract(state: Any, side: int, amount: int) -> dict[str, Any]:
    before = int(gba_battle_side_local_gold_getter(state, side).get('value', 0))
    amount_i = max(0, int(amount))
    after = max(0, before - amount_i)
    rec = gba_battle_side_local_gold_setter(state, side, after)
    rec.update({'amount': amount_i, 'subtract_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_SUBTRACT_ADDR})
    return rec


def gba_battle_seed_side_local_supply_from_packet(state: Any, battle: Any, source_city: Any, target_city: Any, packet: Mapping[str, Any]) -> dict[str, Any]:
    attacker_gold = max(0, int(packet.get('carried_gold', getattr(source_city, 'gold', 0))))
    attacker_food = max(0, int(packet.get('carried_food', getattr(source_city, 'food', 0))))
    defender_gold = max(0, int(getattr(target_city, 'gold', 0)))
    defender_food = max(0, int(getattr(target_city, 'food', 0)))
    try:
        battle.side_local_gold_by_side = {0: attacker_gold, 1: defender_gold}
        battle.side_local_food_by_side = {0: attacker_food, 1: defender_food}
    except Exception:
        pass
    return {
        'seeded': True,
        'gold_by_side': {0: attacker_gold, 1: defender_gold},
        'food_by_side': {0: attacker_food, 1: defender_food},
        'food_getter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_GETTER_ADDR,
        'food_setter_addr': GBA_BATTLE_SIDE_LOCAL_FOOD_SETTER_ADDR,
        'gold_getter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_GETTER_ADDR,
        'gold_setter_addr': GBA_BATTLE_SIDE_LOCAL_GOLD_SETTER_ADDR,
    }


def gba_battle_side_local_supply_round_refresh_08033aec(state: Any, battle: Any, round_no: int) -> dict[str, Any]:
    side_records: list[dict[str, Any]] = []
    for side in (0, 1):
        acc = sum(_troops(off, unit) // 100 for off, unit, _ in _alive_unit_rows(state, battle, side))
        if side == 0 and bool(getattr(battle, 'current_battle_gate_active', False)):
            city = _current_battle_city(state, battle)
            acc += max(0, int(getattr(city, 'draft_pool', 0))) if city is not None else 0
        amount = (acc // 3) + 1 if acc > 0 else 0
        food = gba_battle_side_local_food_subtract(state, side, amount)
        side_records.append({'side': side, 'acc_0x0802E094': acc, 'subtract_amount': amount, 'food_subtract': food})
    return {'ok': True, 'round_no': int(round_no), 'side_records': tuple(side_records), 'round_refresh_addr': GBA_BATTLE_SIDE_LOCAL_SUPPLY_ROUND_REFRESH_ADDR}


def gba_battle_current_city_field_tick_08033f44(state: Any, battle: Any, round_no: int) -> dict[str, Any]:
    mode_flag = _battle_mode_flag(battle)
    city = _current_battle_city(state, battle)
    if mode_flag != 0 or city is None:
        record = {'ok': True, 'applied': False, 'round_no': int(round_no), 'mode_flag': mode_flag, 'current_battle_city_id': int(getattr(city, 'id', -1)) if city is not None else -1, 'reason': 'mode_flag_nonzero_or_no_city', 'tick_addr': GBA_BATTLE_CURRENT_CITY_FIELD_TICK_ADDR}
    else:
        before = {
            'population': max(0, int(getattr(city, 'population', 0))),
            'loyalty_people': max(0, int(getattr(city, 'loyalty_people', 0))),
            'development': max(0, int(getattr(city, 'development', 0))),
            'flood_control': max(0, int(getattr(city, 'flood_control', 0))),
            'commerce': max(0, int(getattr(city, 'commerce', 0))),
            'tech': max(0, int(getattr(city, 'tech', 0))),
        }
        rolls: dict[str, int] = {}
        deltas: dict[str, int] = {'population': 0, 'loyalty_people': 0, 'development': 0, 'flood_control': 0, 'commerce': 1, 'tech': 0}
        rolls['population'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['population'] < 30 and before['population'] > 500:
            deltas['population'] = -(math.isqrt(before['population']) // 5)
            city.population = max(0, before['population'] + deltas['population'])
        rolls['loyalty_people'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['loyalty_people'] < 20:
            city.loyalty_people = min(100, before['loyalty_people'] + 1)
        rolls['development'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['development'] < 30:
            city.development = min(200, before['development'] + 1)
        rolls['flood_control'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['flood_control'] < 20:
            city.flood_control = min(100, before['flood_control'] + 1)
        city.commerce = min(200, before['commerce'] + 1)
        rolls['tech'] = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if rolls['tech'] < 25:
            city.tech = min(200, before['tech'] + 1)
        after = {
            'population': max(0, int(getattr(city, 'population', 0))),
            'loyalty_people': max(0, int(getattr(city, 'loyalty_people', 0))),
            'development': max(0, int(getattr(city, 'development', 0))),
            'flood_control': max(0, int(getattr(city, 'flood_control', 0))),
            'commerce': max(0, int(getattr(city, 'commerce', 0))),
            'tech': max(0, int(getattr(city, 'tech', 0))),
        }
        record = {'ok': True, 'applied': True, 'round_no': int(round_no), 'mode_flag': mode_flag, 'current_battle_city_id': int(getattr(city, 'id', -1)), 'before': before, 'after': after, 'rolls': rolls, 'deltas': deltas, 'tick_addr': GBA_BATTLE_CURRENT_CITY_FIELD_TICK_ADDR, 'population_isqrt_addr': 0x08070FB0}
    try:
        battle.last_current_battle_city_tick = dict(record)
        history = list(getattr(battle, 'current_battle_city_tick_history', []) or [])
        history.append(dict(record))
        battle.current_battle_city_tick_history = history[-64:]
        battle.current_battle_city_tick_modeled = True
    except Exception:
        pass
    if state is not None:
        try:
            state.gba_last_current_battle_city_tick = dict(record)
            history = list(getattr(state, 'gba_current_battle_city_tick_history', []) or [])
            history.append(dict(record))
            state.gba_current_battle_city_tick_history = history[-64:]
        except Exception:
            pass
    return record


def gba_battle_everyturn2_round_tail_08034d8c(state: Any, battle: Any, round_no: int) -> dict[str, Any]:
    supply = gba_battle_side_local_supply_round_refresh_08033aec(state, battle, round_no)
    city_tick = gba_battle_current_city_field_tick_08033f44(state, battle, round_no)
    return {'ok': True, 'round_no': int(round_no), 'mark_label_addr': 0x080DC1FC, 'runner_addr': 0x08034D8C, 'supply_refresh': supply, 'city_field_tick': city_tick, 'status_decay_runner_addr': GBA_BATTLE_SCENE_ROUND_RUNNER_SHELL_ADDR, 'native_current_battle_city_tick_pending': False, 'native_side_local_supply_pending': False}


# ---------------------------------------------------------------------------
# Materialization from the prebattle packet and city runtime
# ---------------------------------------------------------------------------


def _packet_attacker_rows(packet: Mapping[str, Any]) -> list[dict[str, int]]:
    triplets = list(packet.get('officer_triplets', ()) or ())
    unit_types = list(packet.get('unit_type', ()) or ())
    troop_counts = list(packet.get('troop_count', ()) or ())
    rows: list[dict[str, int]] = []
    for idx, raw_row in enumerate(triplets[:5]):
        ids = [int(v) for v in list(raw_row) if int(v) not in (0xFFFF, 0)]
        if not ids:
            continue
        rows.append({
            'officer_id': ids[0],
            'unit_type': int(unit_types[idx]) if idx < len(unit_types) else GBA_BATTLE_UNIT_INFANTRY,
            'troops': max(0, int(troop_counts[idx]) if idx < len(troop_counts) else 0),
            'row_index': idx,
        })
    return rows


def _city_defender_rows(state: Any, target_city: Any, *, cap: int = 5) -> list[dict[str, int]]:
    rows: list[dict[str, int]] = []
    seen: set[int] = set()
    for oid in list(getattr(target_city, 'stationed_officers', []) or []):
        oid_i = int(oid)
        if oid_i in seen:
            continue
        seen.add(oid_i)
        off = _get_officer(state, oid_i)
        if off is None or not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        if int(getattr(off, 'city_id', -1)) != int(getattr(target_city, 'id', -2)):
            continue
        if int(getattr(off, 'force_id', -1)) != int(getattr(target_city, 'force_id', -3)):
            continue
        troops = max(100, int(getattr(off, 'unit_soldiers', getattr(off, 'soldiers', 1000))) or 1000)
        unit_type = GBA_BATTLE_UNIT_CAVALRY if int(getattr(off, 'cavalry', 0)) >= 90 else GBA_BATTLE_UNIT_INFANTRY
        rows.append({'officer_id': oid_i, 'unit_type': unit_type, 'troops': min(0xFFFF, troops), 'row_index': len(rows)})
        if len(rows) >= int(cap):
            break
    return rows


def _sync_city_station_lists_after_materialize(state: Any, source_city: Any, target_city: Any, attacker_rows: Sequence[Mapping[str, int]]) -> None:
    # Keep pre-battle source lists intact.  Strategic settlement decides where
    # survivors end up.  This function only ensures selected ids are known.
    for row in attacker_rows:
        oid = int(row.get('officer_id', -1))
        if oid >= 0:
            off = _get_officer(state, oid)
            if off is not None:
                off.battle_scene_source_city_id = int(getattr(source_city, 'id', -1))
                off.battle_scene_target_city_id = int(getattr(target_city, 'id', -1))


def gba_battle_materialize_units_from_war_context(
    state: GameState,
    *,
    source_city_id: int | None = None,
    target_city_id: int | None = None,
    launch_packet: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a live `BattleState.units` table from the GBA war-launch context.

    This is the modeled counterpart to the handoff side of `0x080B9EC8`: the
    battle object now contains both attack and defense sides, not just terrain
    or init-work diagnostics.
    """
    if state is None:
        return {'ok': False, 'error_key': 'battle.scene.reason.missing_state', 'native_battle_body_pending': False}
    packet = dict(launch_packet or getattr(state, 'gba_last_war_prebattle_packet', {}) or {})
    if source_city_id is None:
        source_city_id = int(getattr(state, 'gba_last_war_src_city_id', packet.get('source_city', -1)))
    if target_city_id is None:
        target_city_id = int(getattr(state, 'gba_last_war_target_city_id', -1))
    source_city = _get_city(state, int(source_city_id))
    target_city = _get_city(state, int(target_city_id))
    if source_city is None or target_city is None:
        return {'ok': False, 'error_key': 'battle.scene.reason.missing_city', 'source_city_id': int(source_city_id), 'target_city_id': int(target_city_id), 'native_battle_body_pending': False}

    battle = getattr(state, 'battle', None)
    if battle is None:
        battle = BattleState()
        state.battle = battle
    attacker_force_id = int(getattr(source_city, 'force_id', getattr(state, 'gba_last_war_src_force_id', -1)))
    defender_force_id = int(getattr(target_city, 'force_id', getattr(state, 'gba_last_war_target_force_id', -1)))
    battle.attacker_force_id = attacker_force_id
    battle.defender_force_id = defender_force_id
    battle.current_battle_city_id = int(getattr(target_city, 'id', -1))
    battle.map_width = GBA_BATTLE_WIDTH
    battle.map_height = GBA_BATTLE_HEIGHT
    terrain_materialize = _ensure_battle_terrain_layers_for_materialize(state, battle, source_city, target_city, packet)
    if not bool(terrain_materialize.get('ok', False)):
        return dict(terrain_materialize)
    supply_seed = gba_battle_seed_side_local_supply_from_packet(state, battle, source_city, target_city, packet)

    attacker_rows = _packet_attacker_rows(packet)
    defender_rows = _city_defender_rows(state, target_city)
    _sync_city_station_lists_after_materialize(state, source_city, target_city, attacker_rows)

    init_entries = [dict(e) for e in list(getattr(battle, 'battle_template_init_entries', []) or getattr(state, 'gba_last_battle_init_entries', []) or []) if isinstance(e, Mapping)]
    init_by_officer = {int(e.get('officer_id', -1)): e for e in init_entries if int(e.get('officer_id', -1)) > 0 and int(e.get('active_or_materialized_flag', 0)) != 0}

    deployment_plan_by_oid: dict[int, dict[str, Any]] = {}
    deployment_mode_heads: dict[int, tuple[Any, Mapping[str, Any]]] = {}
    deployment_rows_by_mode: dict[int, list[tuple[Any, Mapping[str, Any]]]] = {}
    for side, rows in ((0, attacker_rows), (1, defender_rows)):
        side_battle_class = 0 if side == 0 else 3
        for idx, row in enumerate(rows):
            oid = int(row['officer_id'])
            off = _get_officer(state, oid)
            if off is None:
                continue
            entry = init_by_officer.get(oid, {})
            entry_battle_class = int(entry.get('battle_class', side_battle_class)) if entry else side_battle_class
            unit_type = int(entry.get('unit_type_code', row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY))) if entry else int(row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY))
            lane_value = int(getattr(target_city, 'id', -1)) if side == 0 else int(getattr(source_city, 'id', -1))
            troops = max(0, int(row.get('troops', 0)))
            if entry and int(entry.get('runtime_troops', 0)) > 0:
                troops = int(entry.get('runtime_troops', troops))
            if troops <= 0:
                troops = max(100, int(getattr(off, 'unit_soldiers', 1000)) or 1000)
            plan = {
                'officer_id': oid,
                'side': int(side),
                'side_ordinal': int(idx),
                'unit_type': int(unit_type) & 0x0F,
                'battle_class': int(entry_battle_class),
                'lane_value': int(lane_value) & 0xFF,
                'runtime_troops': int(troops),
                'placement_bias_flag': 1,
                'init_work_slot': int(entry.get('slot', -1)) if entry else -1,
            }
            deployment_plan_by_oid[oid] = plan
            deployment_rows_by_mode.setdefault(int(entry_battle_class), []).append((off, plan))

    deployment_bias_by_side = {
        side: _battle_deploy_placement_bias_0804822c_08049100(state, battle, side, deployment_rows_by_mode)
        for side in (0, 1)
    }
    for plan in deployment_plan_by_oid.values():
        side_i = int(plan.get('side', 0)) & 1
        plan['placement_bias_flag'] = int(deployment_bias_by_side[side_i].get('placement_bias_flag', 1)) & 0xFF
    try:
        battle.gba_deployment_placement_bias_by_side = dict(deployment_bias_by_side)
    except Exception:
        pass
    for off, plan in (row for rows in deployment_rows_by_mode.values() for row in rows):
        entry_battle_class = int(plan.get('battle_class', 0))
        if int(entry_battle_class) not in deployment_mode_heads:
            deployment_mode_heads[int(entry_battle_class)] = (off, plan)

    units: list[Any] = []
    side_counts = {0: 0, 1: 0}
    deploy_low_layer = _low_layer_for_battle(battle)
    deploy_components = _battle_passable_components(deploy_low_layer)
    shared_deploy_component: frozenset[tuple[int, int]] | None = None
    occupied_deploy_cells: set[tuple[int, int]] = set()
    deployment_traces: list[dict[str, Any]] = []
    for side, rows, force_id in ((0, attacker_rows, attacker_force_id), (1, defender_rows, defender_force_id)):
        side_battle_class = 0 if side == 0 else 3
        row_order_oids = [int(row['officer_id']) for row in rows]
        for row in rows:
            oid = int(row['officer_id'])
            off = _get_officer(state, oid)
            if off is None:
                continue
            idx = side_counts[side]
            entry = init_by_officer.get(oid, {})
            plan_raw = deployment_plan_by_oid.get(oid)
            if plan_raw is None:
                raise ValueError(f"GBA deployment plan missing for officer {oid}")
            plan = dict(plan_raw)
            entry_battle_class = int(plan.get('battle_class', side_battle_class))
            unit_type = int(plan.get('unit_type', row.get('unit_type', GBA_BATTLE_UNIT_INFANTRY))) & 0x0F
            lane_value = int(plan.get('lane_value', 0xFF)) & 0xFF
            try:
                off.status_b09 = lane_value
                off.battle_entry_lane_value = lane_value
            except Exception:
                pass
            deploy_result = _battle_deploy_dispatch_08047f40(
                state,
                battle,
                off,
                plan,
                deployment_mode_heads,
                occupied_deploy_cells,
            )
            x = int(deploy_result.get('x', 0))
            y = int(deploy_result.get('y', 0))
            if shared_deploy_component is None:
                shared_deploy_component = _battle_component_for_cell(deploy_components, (x, y))
            occupied_deploy_cells.add((x, y))
            deployment_traces.append({
                'officer_id': oid,
                'side': int(side),
                'x': int(x),
                'y': int(y),
                'lane_value': int(lane_value),
                'unit_type': int(unit_type),
                'battle_class': int(entry_battle_class),
                'deploy': {k: v for k, v in dict(deploy_result).items() if k != 'candidates'},
                'candidate_count': int(deploy_result.get('candidate_count', 0) or 0),
            })
            troops = max(0, int(row.get('troops', 0)))
            if entry and int(entry.get('runtime_troops', 0)) > 0:
                troops = int(entry.get('runtime_troops', troops))
            if troops <= 0:
                troops = max(100, int(getattr(off, 'unit_soldiers', 1000)) or 1000)
            native_next = row_order_oids[idx + 1] if idx + 1 < len(row_order_oids) else -1
            linked_root = int(entry.get('linked_root_officer_id', oid)) if entry else oid
            linked_next = int(entry.get('linked_next_officer_id', -1)) if entry else -1
            mode_next = int(entry.get('mode_next_officer_id', -1)) if entry else native_next
            root_officer = _get_officer(state, linked_root)
            linked_member_ids = []
            if root_officer is not None:
                for raw_mid in list(getattr(root_officer, 'linked_member_officer_ids', []) or []):
                    try:
                        mid = int(raw_mid)
                    except Exception:
                        continue
                    if mid >= 0 and mid not in linked_member_ids:
                        linked_member_ids.append(mid)
            flags1a = gba_battle_project_runtime_b(
                off,
                x=x,
                y=y,
                troop_gauge=min(0xFFFF, troops),
                unit_type_code=unit_type,
                battle_class=entry_battle_class,
                linked_root_officer_id=linked_root,
                linked_next_officer_id=linked_next,
                mode_next_officer_id=mode_next,
                deployed_active_head_08047770=True,
            )
            try:
                off.battle_runtime_unit_type_code = unit_type
            except Exception:
                pass
            off.battle_runtime_b18 = int(getattr(off, 'battle_runtime_b18', getattr(off, 'fire_arrow_uses_byte', 0))) & 0xFF
            try:
                unit = BattleUnit(
                    id=len(units),
                    officer_id=oid,
                    force_id=int(force_id),
                    x=x,
                    y=y,
                    soldiers=troops,
                    max_soldiers=max(troops, int(getattr(off, 'unit_soldiers', troops)) or troops),
                    morale=int(getattr(off, 'morale', 75)),
                    training=int(getattr(off, 'training', 75)),
                    movement=5 if unit_type == GBA_BATTLE_UNIT_CAVALRY else 3,
                    unit_type=unit_type,
                    wait_recovery=int(getattr(off, 'battle_runtime_b17', 0)) & 0xFF,
                    battle_runtime_flags1a=int(flags1a) & 0xFFFF,
                    battle_status_flags=int(getattr(off, 'battle_status_flags', 0)) & 0xFFFF,
                    runtime_capability_byte=int(getattr(off, 'runtime_capability_byte', 0)) & 0xFF,
                    runtime_readiness_byte=int(getattr(off, 'battle_runtime_b16', 0)) & 0xFF,
                    entry_battle_class=entry_battle_class,
                    linked_root_officer_id=linked_root,
                    linked_member_officer_ids=list(linked_member_ids),
                    mode_next_officer_id=mode_next,
                    runtime_shell_snapshot={
                        'flags1a': flags1a,
                        'unit_type': unit_type,
                        'side': side,
                        'lane_value': int(lane_value),
                        'deployment_selector': {k: v for k, v in dict(deploy_result).items() if k != 'candidates'},
                        'linked_member_officer_ids': tuple(linked_member_ids),
                        'init_work_slot': int(entry.get('slot', -1)) if entry else -1,
                        'packed_placement_descriptor': int(entry.get('packed_placement_descriptor', 0)) if entry else 0,
                        'materialized_from_init_work': bool(entry),
                    },
                )
            except TypeError:
                unit = BattleUnit()
                unit.id = len(units)
                unit.officer_id = oid
                unit.force_id = int(force_id)
                unit.x = x
                unit.y = y
                unit.soldiers = troops
                unit.max_soldiers = troops
                unit.unit_type = unit_type
                unit.wait_recovery = int(getattr(off, 'battle_runtime_b17', 0)) & 0xFF
                unit.battle_runtime_flags1a = int(flags1a) & 0xFFFF
                unit.mode_next_officer_id = mode_next
                unit.linked_root_officer_id = linked_root
                unit.linked_member_officer_ids = list(linked_member_ids)
                unit.runtime_shell_snapshot = {
                    'flags1a': flags1a,
                    'unit_type': unit_type,
                    'side': side,
                    'lane_value': int(lane_value),
                    'deployment_selector': {k: v for k, v in dict(deploy_result).items() if k != 'candidates'},
                    'linked_member_officer_ids': tuple(linked_member_ids),
                    'init_work_slot': int(entry.get('slot', -1)) if entry else -1,
                    'packed_placement_descriptor': int(entry.get('packed_placement_descriptor', 0)) if entry else 0,
                    'materialized_from_init_work': bool(entry),
                }
            units.append(unit)
            side_counts[side] += 1

    battle.units = units
    battle.turn_number = 0
    battle.current_unit_index = 0
    battle.turn_order = tuple(int(getattr(unit, 'officer_id', -1)) for unit in units)
    battle.mode_order = []
    battle.mode_order_terminated = ()
    battle.battle_scene_main_loop_modeled = True
    battle.native_battle_body_pending = False
    battle.battle_scene_materialize_summary = {
        'ok': True,
        'source_city_id': int(getattr(source_city, 'id', -1)),
        'target_city_id': int(getattr(target_city, 'id', -1)),
        'attacker_force_id': attacker_force_id,
        'defender_force_id': defender_force_id,
        'attacker_unit_count': side_counts[0],
        'defender_unit_count': side_counts[1],
        'unit_count': len(units),
        'materialized_from_init_work_count': sum(1 for unit in units if bool(getattr(unit, 'runtime_shell_snapshot', {}).get('materialized_from_init_work', False))),
        'init_work_entry_count': len(init_entries),
        'side_local_supply_seed': supply_seed,
        'deployment_traces': tuple(deployment_traces),
        'terrain_materialize': dict(terrain_materialize),
        'main_loop_addr': GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR,
        'handoff_helper_addr': GBA_BATTLE_SCENE_HANDOFF_HELPER_ADDR,
        'native_battle_body_pending': False,
    }
    return dict(battle.battle_scene_materialize_summary)


# ---------------------------------------------------------------------------
# Tactical round execution
# ---------------------------------------------------------------------------


def _nearest_enemy(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> tuple[Any, Any, int, int] | None:
    ax, ay = _unit_xy(actor, actor_unit)
    best: tuple[int, int, Any, Any] | None = None
    for enemy, enemy_unit, enemy_side in _alive_unit_rows(state, battle, 1 - int(side)):
        ex, ey = _unit_xy(enemy, enemy_unit)
        if not gba_battle_route_valid_cell(ex, ey):
            continue
        dist = int(gba_battle_hex_distance(ax, ay, ex, ey)) if gba_battle_route_valid_cell(ax, ay) else 999
        key = (dist, int(getattr(enemy, 'id', 0)))
        if best is None or key < (best[0], best[1]):
            best = (key[0], key[1], enemy, enemy_unit)
    if best is None:
        return None
    enemy = best[2]
    enemy_unit = best[3]
    return enemy, enemy_unit, _unit_xy(enemy, enemy_unit)[0], _unit_xy(enemy, enemy_unit)[1]


def _occupied_cells(state: Any, battle: Any, *, excluding: int = -1) -> set[tuple[int, int]]:
    occ: set[tuple[int, int]] = set()
    for off, unit, _side in _alive_unit_rows(state, battle):
        if int(getattr(off, 'id', -1)) == int(excluding):
            continue
        xy = _unit_xy(off, unit)
        if gba_battle_route_valid_cell(*xy):
            occ.add(xy)
    return occ


def _best_step_toward(state: Any, battle: Any, actor: Any, actor_unit: Any, target_x: int, target_y: int) -> tuple[int, int, int] | None:
    """Pick the executor-reachable cell that best closes on the target.

    The selected-move executor (``gba_battle_execute_selected_move``) accepts a
    destination only when its own route/reverse-path engine can reach it, and it
    rejects impassable terrain.  A bare neighbour scan ignored both, so it
    returned cells the executor then refused and the unit held position instead
    of advancing.  We now choose among the executor's own reachable candidates,
    taking the unoccupied cell that minimises hex distance to the target; this
    also lets a unit cross its full movement range in one turn rather than a
    single tile.
    """
    ax, ay = _unit_xy(actor, actor_unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return None
    tx, ty = int(target_x), int(target_y)
    cur_dist = int(gba_battle_hex_distance(ax, ay, tx, ty))
    if cur_dist <= 1:
        return None
    actor_id = int(getattr(actor, 'id', -1))
    plan = gba_battle_move_target_candidates(state, actor_id, move_budget=GBA_BATTLE_AI_MOVE_BUDGET)
    best: tuple[tuple[int, int, int, int], int, int] | None = None
    for cand in plan.get('candidates', ()) or ():
        if int(cand.get('occupant_id', -1)) >= 0:
            continue
        cx, cy = int(cand.get('x', -1)), int(cand.get('y', -1))
        if (cx, cy) == (tx, ty) or not gba_battle_route_valid_cell(cx, cy):
            continue
        dist = int(gba_battle_hex_distance(cx, cy, tx, ty))
        if dist >= cur_dist:
            continue
        key = (dist, int(cand.get('cost', 0)), cy, cx)
        if best is None or key < best[0]:
            best = (key, cx, cy)
    if best is None:
        return None
    _, bx, by = best
    low = _low_layer_for_battle(battle)
    dir_code = 0
    best_dir_dist: int | None = None
    for dc in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(low, ax, ay, dc, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        d = int(gba_battle_hex_distance(int(proj.get('x', -1)), int(proj.get('y', -1)), bx, by))
        if best_dir_dist is None or d < best_dir_dist:
            best_dir_dist = d
            dir_code = dc
    return bx, by, dir_code


def _best_step_away_from(state: Any, battle: Any, actor: Any, actor_unit: Any, target_x: int, target_y: int) -> tuple[int, int, int, int] | None:
    low = _low_layer_for_battle(battle)
    ax, ay = _unit_xy(actor, actor_unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return None
    cur_dist = int(gba_battle_hex_distance(ax, ay, int(target_x), int(target_y)))
    occupied = _occupied_cells(state, battle, excluding=int(getattr(actor, 'id', -1)))
    choices: list[tuple[int, int, int, int]] = []
    for dir_code in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(low, ax, ay, dir_code, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        nx, ny = int(proj.get('x', -1)), int(proj.get('y', -1))
        if (nx, ny) in occupied:
            continue
        if not gba_battle_route_valid_cell(nx, ny) or gba_battle_cell_blocked(low, nx, ny):
            continue
        dist = int(gba_battle_hex_distance(nx, ny, int(target_x), int(target_y)))
        if dist <= cur_dist:
            continue
        choices.append((-dist, dir_code, nx, ny))
    if not choices:
        return None
    choices.sort(key=lambda item: (item[0], item[1]))
    neg_dist, dir_code, nx, ny = choices[0]
    return nx, ny, dir_code, -int(neg_dist)


def _record_action(actions: list[dict[str, Any]], action: GbaBattleSceneAction) -> None:
    if len(actions) < GBA_BATTLE_SCENE_ACTION_LOG_LIMIT:
        actions.append(action.as_dict())


def _sync_defeated_flags(state: Any, battle: Any) -> None:
    for off, unit, _side in _alive_unit_rows(state, battle):
        troops = _troops(off, unit)
        if troops <= 0:
            try:
                off.is_alive = False
            except Exception:
                pass
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', -1))
        off = _get_officer(state, oid)
        if off is None:
            continue
        if _troops(off, unit) <= 0:
            _set_troops(off, unit, 0)


def _battle_resolution(state: Any, battle: Any, round_no: int, max_rounds: int) -> tuple[bool, int, str]:
    atk = _alive_unit_rows(state, battle, 0)
    dfn = _alive_unit_rows(state, battle, 1)
    if not atk and not dfn:
        return True, -1, 'mutual_elimination'
    if atk and not dfn:
        return True, 0, 'attacker_victory'
    if dfn and not atk:
        return True, 1, 'defender_victory'
    if int(round_no) >= int(max_rounds):
        # Day limit: the attacker failed to take the city within the limit and
        # withdraws; the defender holds.  Capturing a city requires eliminating
        # the defenders before the limit, not a remaining-troop tiebreak.
        return True, 1, 'attacker_withdraw_timeout'
    return False, -1, ''


def _candidate_count(packet: Mapping[str, Any]) -> int:
    try:
        return int(packet.get('candidate_count', len(tuple(packet.get('candidates', ()) or ()))) or 0)
    except Exception:
        return 0


def _record_ai_command_action(
    state: Any,
    battle: Any,
    actions: list[dict[str, Any]],
    *,
    round_no: int,
    actor: Any,
    actor_unit: Any,
    side: int,
    action_key: str,
    record: Mapping[str, Any],
) -> None:
    ax, ay = _unit_xy(actor, actor_unit)
    target_id = int(record.get('target_officer_id', record.get('target_id', -1)) or -1)
    target = _get_officer(state, target_id) if target_id >= 0 else None
    target_unit = _find_unit(battle, target_id) if target_id >= 0 else None
    target_name = str(record.get('target_name', ''))
    if not target_name and target is not None:
        target_name = _officer_name(target, -1)
    tx = int(record.get('target_x', record.get('x', -1)) or -1)
    ty = int(record.get('target_y', record.get('y', -1)) or -1)
    if (tx < 0 or ty < 0) and target is not None:
        tx, ty = _unit_xy(target, target_unit)
    target_after = _troops(target, target_unit) if target is not None else int(record.get('target_troops_after', 0) or 0)
    actor_after = _troops(actor, actor_unit)
    detail = dict(record)
    detail['battle_ai_action'] = action_key
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=int(getattr(actor, 'id', -1)),
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action=str(action_key),
        target_id=target_id,
        target_name=target_name,
        from_x=ax,
        from_y=ay,
        to_x=tx,
        to_y=ty,
        target_loss=int(record.get('target_loss', record.get('total_loss', 0)) or 0),
        actor_loss=int(record.get('actor_loss', 0) or 0),
        target_troops_after=int(target_after),
        actor_troops_after=int(actor_after),
        detail=detail,
    ))


def _try_battle_ai_target_command(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    action_key: str,
    target_builder,
    command_runner,
    target_kwargs: Mapping[str, Any] | None = None,
    command_kwargs: Mapping[str, Any] | None = None,
    ladder_addr: int = 0,
    ladder_name: str = '',
    function_addr: int = 0,
) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0:
        return False
    t_kwargs = dict(target_kwargs or {})
    try:
        listing = target_builder(state, actor_id, **t_kwargs)
    except Exception:
        return False
    if not isinstance(listing, Mapping) or _candidate_count(listing) <= 0:
        return False
    c_kwargs = dict(command_kwargs or t_kwargs)
    try:
        record = command_runner(state, actor_id, **c_kwargs)
    except Exception:
        return False
    if not isinstance(record, Mapping) or not bool(record.get('ok', False)):
        return False
    record = dict(record)
    if ladder_addr:
        record['gba_strategy_ladder_addr'] = int(ladder_addr)
    if ladder_name:
        record['gba_strategy_ladder_name'] = str(ladder_name)
    if function_addr:
        record['gba_strategy_function_addr'] = int(function_addr)
    _record_ai_command_action(
        state,
        battle,
        actions,
        round_no=round_no,
        actor=actor,
        actor_unit=actor_unit,
        side=side,
        action_key=action_key,
        record=record,
    )
    return True


def _try_battle_ai_enemy_trick_target_command(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    action_key: str,
    target_builder,
    command_runner,
    ladder_addr: int = 0,
    ladder_name: str = '',
    function_addr: int = 0,
) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0:
        return False
    try:
        listing = target_builder(state, actor_id)
    except Exception:
        return False
    if not isinstance(listing, Mapping) or _candidate_count(listing) <= 0:
        return False
    entry_gate = _battle_ai_auto_enemy_trick_entry_gate(state, battle, actor, actor_unit, action_key)
    try:
        history = list(getattr(battle, 'ai_enemy_trick_entry_gate_history', []) or []) if battle is not None else []
        history.append(dict(entry_gate))
        if battle is not None:
            battle.ai_enemy_trick_entry_gate_history = history[-64:]
            battle.last_ai_enemy_trick_entry_gate = dict(entry_gate)
    except Exception:
        pass
    if not bool(entry_gate.get('passed', False)):
        return False
    try:
        record = command_runner(state, actor_id)
    except Exception:
        return False
    if not isinstance(record, Mapping) or not bool(record.get('ok', False)):
        return False
    record = dict(record)
    record['gba_enemy_trick_entry_gate'] = dict(entry_gate)
    if ladder_addr:
        record['gba_strategy_ladder_addr'] = int(ladder_addr)
    if ladder_name:
        record['gba_strategy_ladder_name'] = str(ladder_name)
    if function_addr:
        record['gba_strategy_function_addr'] = int(function_addr)
    _record_ai_command_action(
        state,
        battle,
        actions,
        round_no=round_no,
        actor=actor,
        actor_unit=actor_unit,
        side=side,
        action_key=action_key,
        record=record,
    )
    return True


def _try_battle_ai_cell_command(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    action_key: str,
    target_builder,
    command_runner,
    ladder_addr: int = 0,
    ladder_name: str = '',
    function_addr: int = 0,
    command_kwargs: Mapping[str, Any] | None = None,
) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0:
        return False
    try:
        listing = target_builder(state, actor_id)
    except Exception:
        return False
    if not isinstance(listing, Mapping) or _candidate_count(listing) <= 0:
        return False
    try:
        record = command_runner(state, actor_id, **dict(command_kwargs or {}))
    except Exception:
        return False
    if not isinstance(record, Mapping) or not bool(record.get('ok', False)):
        return False
    record = dict(record)
    if ladder_addr:
        record['gba_strategy_ladder_addr'] = int(ladder_addr)
    if ladder_name:
        record['gba_strategy_ladder_name'] = str(ladder_name)
    if function_addr:
        record['gba_strategy_function_addr'] = int(function_addr)
    _record_ai_command_action(
        state,
        battle,
        actions,
        round_no=round_no,
        actor=actor,
        actor_unit=actor_unit,
        side=side,
        action_key=action_key,
        record=record,
    )
    return True


def _try_battle_ai_actor_command(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    action_key: str,
    command_runner,
    command_kwargs: Mapping[str, Any] | None = None,
    ladder_addr: int = 0,
    ladder_name: str = '',
    function_addr: int = 0,
) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0:
        return False
    try:
        record = command_runner(state, actor_id, **dict(command_kwargs or {}))
    except Exception:
        return False
    if not isinstance(record, Mapping) or not bool(record.get('ok', False)):
        return False
    record = dict(record)
    if ladder_addr:
        record['gba_strategy_ladder_addr'] = int(ladder_addr)
    if ladder_name:
        record['gba_strategy_ladder_name'] = str(ladder_name)
    if function_addr:
        record['gba_strategy_function_addr'] = int(function_addr)
    _record_ai_command_action(
        state,
        battle,
        actions,
        round_no=round_no,
        actor=actor,
        actor_unit=actor_unit,
        side=side,
        action_key=action_key,
        record=record,
    )
    return True


def _battle_ai_is_top_unit(actor: Any) -> bool:
    oid = int(getattr(actor, 'id', -1))
    root = int(getattr(actor, 'linked_root_officer_id', -1))
    return root < 0 or root == oid


def _battle_ai_ladder_for_actor(side: int, actor: Any) -> tuple[str, int]:
    top = _battle_ai_is_top_unit(actor)
    if int(side) == 0:
        return ('DEF_TOP_LAST_WAIT_CHANCE', GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR) if top else ('DEF_ZAKO_LAST_WAIT_CHANCE', GBA_BATTLE_DEF_ZAKO_LAST_WAIT_CHANCE_ADDR)
    if int(side) == 1:
        return ('OFF_TOP_LAST_WAIT_CHANCE', GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR) if top else ('OFF_ZAKO_LAST_WAIT_CHANCE', GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR)
    return 'SUP_OTHER_LAST_WAIT_CHANCE', GBA_BATTLE_SUP_OTHER_LAST_WAIT_CHANCE_ADDR


def _try_battle_ai_ranged_080266e8(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    for action_key, catapult in (('catapult', True), ('ranged', False)):
        if _try_battle_ai_target_command(
            state, battle, actor, actor_unit, side, round_no, actions,
            action_key=action_key,
            target_builder=gba_battle_ranged_targets,
            command_runner=gba_battle_ranged_or_bombard_attack_shell,
            target_kwargs={'catapult': bool(catapult)},
            command_kwargs={'catapult': bool(catapult)},
            ladder_addr=ladder_addr,
            ladder_name=ladder_name,
            function_addr=GBA_BATTLE_AUTO_RANGED_WRAPPER_ADDR,
        ):
            return True
    return False


def _try_battle_ai_fire_0802709c(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int, mode: int) -> bool:
    return _try_battle_ai_cell_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='fire_stratagem',
        target_builder=gba_battle_fire_stratagem_targets,
        command_runner=gba_battle_fire_stratagem_shell,
        ladder_addr=ladder_addr,
        ladder_name=ladder_name,
        function_addr=GBA_BATTLE_AUTO_FIRE_PLACEMENT_WRAPPER_ADDR,
    )


def _try_battle_ai_tricks_08027960(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0:
        return False
    if not hasattr(rng, 'rand'):
        raise ValueError('0x08027960 requires a materialized RNG')
    early_roll = int(rng.rand(100))
    if not 0 <= early_roll < 100:
        raise ValueError(f'0x08071468(5) returned invalid roll {early_roll}')
    root_gate = {
        'selector_addr': GBA_BATTLE_AUTO_TRICK_SELECTOR_ADDR,
        'random_chance_addr': GBA_BATTLE_RANDOM_CHANCE_ADDR,
        'early_reject_chance': 5,
        'early_reject_roll': int(early_roll),
        'early_rejected': bool(early_roll < 5),
    }
    if early_roll < 5:
        battle.last_ai_trick_root_gate_08027960 = {
            **root_gate,
            'branch': '0x08071468_5_nonzero_return_zero',
            'return_value': 0,
        }
        return False
    efb0 = _battle_ai_scratch_int(battle, 'efb0')
    efb8 = _battle_ai_scratch_int(
        battle,
        'efb8_selected_strength_plus1_0805acf8',
    )
    ratio_passed = bool(efb0 > 0x63 or efb8 <= 0x4650)
    root_gate = {
        **root_gate,
        'efb0_opposite_over_current_ratio': int(efb0),
        'efb8_selected_strength_plus1_0805acf8': int(efb8),
        'ratio_gate_passed': bool(ratio_passed),
        'branch': 'ratio_gate_passed' if ratio_passed else 'ratio_gate_rejected',
        'return_value': 1 if ratio_passed else 0,
    }
    battle.last_ai_trick_root_gate_08027960 = dict(root_gate)
    if not ratio_passed:
        return False
    lightning_gate = gba_battle_lightning_availability_08055cbc(
        state,
        int(actor_id),
    )
    lightning_gate = {
        **dict(lightning_gate),
        'auto_gate_addr': GBA_BATTLE_LIGHTNING_AUTO_GATE_ADDR,
        'efb0_opposite_over_current_ratio': int(efb0),
        'efb0_gt_0x46': bool(efb0 > 0x46),
        'return_value': 1
        if bool(lightning_gate.get('allowed', False)) and efb0 > 0x46
        else 0,
    }
    battle.last_ai_lightning_gate_08024f18 = dict(lightning_gate)
    if int(lightning_gate['return_value']) != 0:
        record = gba_battle_lightning_shared_apply_080562d4(
            state,
            int(actor_id),
        )
        record = {
            **dict(record),
            'gba_auto_trick_root_gate_08027960': dict(root_gate),
            'gba_auto_lightning_gate_08024f18': dict(lightning_gate),
            'gba_strategy_ladder_addr': int(ladder_addr),
            'gba_strategy_ladder_name': str(ladder_name),
            'gba_strategy_function_addr': GBA_BATTLE_AUTO_TRICK_SELECTOR_ADDR,
        }
        _record_ai_command_action(
            state,
            battle,
            actions,
            round_no=round_no,
            actor=actor,
            actor_unit=actor_unit,
            side=side,
            action_key='lightning',
            record=record,
        )
        return True
    for action_key, target_builder, command_runner in (
        ('false_report', gba_battle_false_report_targets, gba_battle_false_report_shell),
        ('friendly_fire', gba_battle_friendly_fire_targets, gba_battle_friendly_fire_shell),
        ('rockfall', gba_battle_rockfall_targets, gba_battle_rockfall_shell),
        ('confusion', gba_battle_confusion_targets, gba_battle_confusion_shell),
        ('chain', gba_battle_chain_targets, gba_battle_chain_shell),
        ('taunt', gba_battle_taunt_targets, gba_battle_taunt_shell),
    ):
        target_kind = 'cell' if action_key == 'rockfall' else 'target'
        if target_kind == 'cell':
            ok = _try_battle_ai_cell_command(
                state, battle, actor, actor_unit, side, round_no, actions,
                action_key=action_key,
                target_builder=target_builder,
                command_runner=command_runner,
                ladder_addr=ladder_addr,
                ladder_name=ladder_name,
                function_addr=GBA_BATTLE_AUTO_TRICK_SELECTOR_ADDR,
            )
        else:
            ok = _try_battle_ai_enemy_trick_target_command(
                state, battle, actor, actor_unit, side, round_no, actions,
                action_key=action_key,
                target_builder=target_builder,
                command_runner=command_runner,
                ladder_addr=ladder_addr,
                ladder_name=ladder_name,
                function_addr=GBA_BATTLE_AUTO_TRICK_SELECTOR_ADDR,
            )
        if ok:
            return True
    return False


def _try_battle_ai_duel_08026a84(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    return _try_battle_ai_target_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='duel',
        target_builder=gba_battle_duel_targets,
        command_runner=gba_battle_duel_challenge_shell,
        ladder_addr=ladder_addr,
        ladder_name=ladder_name,
        function_addr=GBA_BATTLE_AUTO_DUEL_WRAPPER_ADDR,
    )


def _try_battle_ai_charge_080267ec(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    return _try_battle_ai_target_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='assault',
        target_builder=gba_battle_assault_targets,
        command_runner=gba_battle_direct_assault_shell,
        ladder_addr=ladder_addr,
        ladder_name=ladder_name,
        function_addr=GBA_BATTLE_AUTO_CHARGE_WRAPPER_ADDR,
    )


def _try_battle_ai_coop_08026944(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    return _try_battle_ai_target_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='cooperative_attack',
        target_builder=gba_battle_cooperative_targets,
        command_runner=gba_battle_cooperative_attack_shell,
        ladder_addr=ladder_addr,
        ladder_name=ladder_name,
        function_addr=GBA_BATTLE_AUTO_COOP_ATTACK_WRAPPER_ADDR,
    )


def _try_battle_ai_defection_08026ec4(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    return _try_battle_ai_target_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='defection',
        target_builder=gba_battle_defection_targets,
        command_runner=gba_battle_defection_shell,
        ladder_addr=ladder_addr,
        ladder_name=ladder_name,
        function_addr=GBA_BATTLE_AUTO_FRIEND_MIRRORED_WRAPPER_ADDR,
    )


def _try_battle_ai_gate_repair_0802542c(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int) -> bool:
    return _try_battle_ai_actor_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='gate_repair',
        command_runner=gba_battle_gate_repair_shell,
        ladder_addr=ladder_addr,
        ladder_name=ladder_name,
        function_addr=GBA_BATTLE_AUTO_GATE_REPAIR_CHANCE_ADDR,
    )


def _battle_ai_is_force_head_officer_08009040(state: Any, actor: Any) -> bool:
    oid = int(getattr(actor, 'id', -1))
    if oid < 0:
        return False
    force_id = _battle_ai_officer_owner_force_08006f48(actor)
    force = _get_force(state, force_id)
    if force is None:
        return False
    raw = bytes(getattr(force, 'gba_runtime_raw_record', b'') or b'')
    raw_head = int.from_bytes(raw[:2], 'little') if len(raw) >= 2 else -1
    projected_head = int(getattr(force, 'head_officer_id', -1))
    if raw_head >= 0 and projected_head >= 0 and raw_head != (projected_head & 0xFFFF):
        raise ValueError(
            f'0x08009040 force {force_id} head mirror mismatch: '
            f'raw={raw_head} projected={projected_head}'
        )
    head = raw_head if raw_head >= 0 else projected_head
    return int(head) == int(oid)


def gba_battle_force_head_no_city_group_exit_08057a20(
    state: Any,
    battle: Any,
    root_officer_id: int,
    *,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Replay the closed force-head/no-city ``0x08057A20`` group exit.

    Scope is deliberately narrow: ``0x08057A20`` supplies ``r2=r3=0`` to
    ``0x0805E788``; the linked root must also be its owner force's exact head
    officer and have runtime-B ``+0x1A bit 0x40`` clear.  Both the nonzero-
    troop ``0x0805E480`` path and zero-troop ``0x0805E4E4`` path are covered.
    Every raw mirror and chain is validated before the first state write.
    """
    root_id = int(root_officer_id)
    if not 1 <= root_id <= 400:
        raise ValueError(f'0x08057A20 root officer must be in 1..400, got {root_id}')
    scene48 = int(scene_active_0201ce48)
    scene70 = int(scene_active_0201ce70)
    if scene48 not in (0, 1) or scene70 not in (0, 1):
        raise ValueError('0x08057A20 scene-active words 0x0201CE48/0x0201CE70 must be 0 or 1')
    if state is None or battle is None or getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x08057A20 requires the active GameState/BattleState pair')

    def exact_bytes(value: Any, size: int, label: str) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(f'{label} must be a bytes-like raw mirror')
        raw = bytes(value)
        if len(raw) != int(size):
            raise ValueError(f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}')
        return raw

    def read_u16(raw: bytes | bytearray, offset: int) -> int:
        return int.from_bytes(raw[int(offset):int(offset) + 2], 'little')

    def write_u16(raw: bytearray, offset: int, value: int) -> None:
        raw[int(offset):int(offset) + 2] = (int(value) & 0xFFFF).to_bytes(2, 'little')

    def norm_u16(value: Any) -> int:
        current = int(value)
        return 0xFFFF if current < 0 else (current & 0xFFFF)

    def record_offset(officer_id: int) -> int:
        oid = int(officer_id)
        if not 1 <= oid <= 400:
            raise ValueError(f'0x08057A20 runtime-B officer id out of range: {oid}')
        return (oid - 1) * 0x1C

    current_before = exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0200F3EC current-city work',
    )
    battle_before = exact_bytes(
        getattr(battle, 'gba_current_battle_work_raw', b''),
        0x1F8,
        '0x0200F450 battle work',
    )
    init_before = exact_bytes(
        getattr(battle, 'battle_template_init_block', b''),
        0x280,
        '0x020221FC battle init work',
    )
    state_current = bytes(getattr(state, 'gba_last_battle_current_city_work', b'') or b'')
    if state_current and state_current != current_before:
        raise ValueError('0x08057A20 GameState/BattleState current-city work mirrors diverged')
    state_battle = bytes(getattr(state, 'gba_last_battle_current_battle_work', b'') or b'')
    if state_battle and state_battle != battle_before:
        raise ValueError('0x08057A20 GameState/BattleState battle-work mirrors diverged')
    state_init = bytes(getattr(state, 'gba_last_battle_init_block_raw', b'') or b'')
    if state_init and state_init != init_before:
        raise ValueError('0x08057A20 GameState/BattleState init-work mirrors diverged')

    runtime_before = bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b'')
    if len(runtime_before) < 400 * 0x1C:
        raise ValueError(
            '0x08057A20 requires the full 400-record runtime-B table, got '
            f'0x{len(runtime_before):X} bytes'
        )

    record_cache: dict[int, tuple[Any, Any | None, bytes]] = {}

    def checked_record(officer_id: int) -> tuple[Any, Any | None, bytes]:
        oid = int(officer_id)
        cached = record_cache.get(oid)
        if cached is not None:
            return cached
        off = _get_officer(state, oid)
        if off is None:
            raise ValueError(f'0x08057A20 runtime-B chain references missing officer {oid}')
        start = record_offset(oid)
        raw = bytes(runtime_before[start:start + 0x1C])
        officer_raw = exact_bytes(
            getattr(off, 'gba_runtime_b_raw_record', b''),
            0x1C,
            f'officer {oid} runtime-B record',
        )
        if officer_raw != raw:
            raise ValueError(f'0x08057A20 officer {oid} runtime-B record/table mirrors diverged')
        expected = {
            'battle_runtime_x': int(raw[0x0A]),
            'battle_runtime_y': int(raw[0x0B]),
            'battle_runtime_mode_next_officer_id': read_u16(raw, 0x0C),
            'linked_next_officer_id': read_u16(raw, 0x0E),
            'linked_root_officer_id': read_u16(raw, 0x10),
            'battle_runtime_b12': read_u16(raw, 0x12),
            'battle_runtime_b14': int(raw[0x14]),
            'battle_runtime_b15': int(raw[0x15]),
            'battle_runtime_b16': int(raw[0x16]),
            'battle_runtime_b17': int(raw[0x17]),
            'battle_runtime_b18': int(raw[0x18]),
            'battle_runtime_flags1a': read_u16(raw, 0x1A),
        }
        for attr, raw_value in expected.items():
            projected = int(getattr(off, attr, -1))
            if attr in (
                'battle_runtime_mode_next_officer_id',
                'linked_next_officer_id',
                'linked_root_officer_id',
            ):
                projected = norm_u16(projected)
            if projected != int(raw_value):
                raise ValueError(
                    f'0x08057A20 officer {oid} {attr} mirror mismatch: '
                    f'raw={int(raw_value)} projected={projected}'
                )
        unit = _find_unit(battle, oid)
        if unit is not None:
            unit_checks = {
                'x': int(raw[0x0A]),
                'y': int(raw[0x0B]),
                'mode_next_officer_id': read_u16(raw, 0x0C),
                'linked_root_officer_id': read_u16(raw, 0x10),
                'soldiers': read_u16(raw, 0x12),
                'runtime_readiness_byte': int(raw[0x16]),
                'battle_runtime_flags1a': read_u16(raw, 0x1A),
            }
            for attr, raw_value in unit_checks.items():
                projected = int(getattr(unit, attr, -1))
                if attr in ('mode_next_officer_id', 'linked_root_officer_id'):
                    projected = norm_u16(projected)
                if projected != int(raw_value):
                    raise ValueError(
                        f'0x08057A20 unit {oid} {attr} mirror mismatch: '
                        f'raw={int(raw_value)} projected={projected}'
                    )
        result = (off, unit, raw)
        record_cache[oid] = result
        return result

    root, root_unit, root_raw = checked_record(root_id)
    if root_unit is None:
        raise ValueError(f'0x08057A20 requires visible linked-root BattleUnit {root_id}')
    owner_force_id = _battle_ai_officer_owner_force_08006f48(root)
    force = _get_force(state, owner_force_id)
    if force is None:
        raise ValueError(f'0x08009040 cannot resolve owner force {owner_force_id} for root {root_id}')
    force_raw = bytes(getattr(force, 'gba_runtime_raw_record', b'') or b'')
    if len(force_raw) < 2:
        raise ValueError(f'0x080609B0 requires force {owner_force_id} raw +0x00 head officer')
    raw_force_head = read_u16(force_raw, 0)
    projected_force_head = norm_u16(getattr(force, 'head_officer_id', -1))
    if raw_force_head != projected_force_head:
        raise ValueError(
            f'0x080609B0 force {owner_force_id} raw/projected head mismatch: '
            f'{raw_force_head} != {projected_force_head}'
        )
    if raw_force_head != root_id:
        raise ValueError(
            f'0x08057A20 closed branch requires owner-force head {root_id}, got {raw_force_head}'
        )
    if read_u16(root_raw, 0x10) != root_id:
        raise ValueError(f'0x08057A20 root {root_id} is not its linked-root head')
    root_troops_before = read_u16(root_raw, 0x12)
    root_flags = read_u16(root_raw, 0x1A)
    if root_flags & 0x0040:
        raise ValueError('0x0805E2E0 supply-carry bit 0x0040 branch is outside this boundary')
    source_mode = ((root_flags >> 8) & 0x07) - 1
    if source_mode not in (0, 3):
        raise ValueError(
            f'0x08057A20 closed force-head boundary requires primary mode 0 or 3, got {source_mode}'
        )
    side = 0 if source_mode == 0 else 1
    destination_mode = 3 if side == 0 else 0

    linked_ids: list[int] = []
    seen_linked: set[int] = {root_id}
    linked_next = read_u16(root_raw, 0x0E)
    while linked_next != 0xFFFF:
        if linked_next in seen_linked:
            raise ValueError(f'0x08057A20 linked-next cycle at officer {linked_next}')
        seen_linked.add(linked_next)
        member, member_unit, member_raw = checked_record(linked_next)
        if member_unit is not None:
            raise ValueError(
                f'0x08057A20 linked member {linked_next} must not be a separate visible BattleUnit'
            )
        if read_u16(member_raw, 0x10) != root_id:
            raise ValueError(
                f'0x08057A20 member {linked_next} points to linked root '
                f'{read_u16(member_raw, 0x10)}, expected {root_id}'
            )
        if _battle_ai_officer_owner_force_08006f48(member) != owner_force_id:
            raise ValueError(f'0x08057A20 member {linked_next} owner force differs from root')
        member_mode = ((read_u16(member_raw, 0x1A) >> 8) & 0x07) - 1
        if member_mode != source_mode:
            raise ValueError(
                f'0x08057A20 member {linked_next} mode {member_mode} differs from root mode {source_mode}'
            )
        linked_ids.append(int(linked_next))
        linked_next = read_u16(member_raw, 0x0E)
    unit_members = tuple(int(value) for value in list(getattr(root_unit, 'linked_member_officer_ids', ()) or ()))
    if unit_members != tuple(linked_ids):
        raise ValueError(
            f'0x08057A20 visible unit linked-member mirror mismatch: '
            f'{unit_members} != {tuple(linked_ids)}'
        )

    def collect_next_chain(head: int, *, label: str, require_source_root: bool) -> list[int]:
        rows: list[int] = []
        seen: set[int] = set()
        current = int(head) & 0xFFFF
        while current != 0xFFFF:
            if current in seen:
                raise ValueError(f'0x08057A20 {label} cycle at officer {current}')
            seen.add(current)
            _off, _unit, raw = checked_record(current)
            if require_source_root:
                if read_u16(raw, 0x10) != current:
                    raise ValueError(f'0x08057A20 active mode row {current} is not a linked root')
                mode = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1
                if mode != source_mode:
                    raise ValueError(
                        f'0x08057A20 active mode row {current} has mode {mode}, expected {source_mode}'
                    )
            rows.append(current)
            current = read_u16(raw, 0x0C)
        return rows

    active_head_before = read_u16(current_before, source_mode * 2)
    active_ids = collect_next_chain(
        active_head_before,
        label=f'active mode {source_mode}',
        require_source_root=True,
    )
    if root_id not in active_ids:
        raise ValueError(f'0x0805AA40 root {root_id} is absent from active mode {source_mode}')
    if any(member_id in active_ids for member_id in linked_ids):
        raise ValueError('0x08057A20 linked members must not appear in the active mode-root ring')
    retired_head_before = read_u16(current_before, 0x1E + destination_mode * 2)
    retired_ids = collect_next_chain(
        retired_head_before,
        label=f'retired mode {destination_mode}',
        require_source_root=False,
    )
    overlap = set(retired_ids) & ({root_id} | set(linked_ids) | set(active_ids))
    if overlap:
        raise ValueError(f'0x08057A20 active/group and retired chains overlap: {sorted(overlap)}')

    rng_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    route_before = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    )
    current_after = bytearray(current_before)
    battle_after = bytearray(battle_before)
    runtime_after = bytearray(runtime_before)

    def mutable_record(officer_id: int) -> memoryview:
        start = record_offset(officer_id)
        return memoryview(runtime_after)[start:start + 0x1C]

    b15_penalties: list[dict[str, int]] = []
    for officer_id in active_ids:
        rec = mutable_record(officer_id)
        if read_u16(rec, 0x1A) & 0x0008:
            before_b15 = int(rec[0x15])
            after_b15 = max(0, before_b15 - 10)
            rec[0x15] = int(after_b15)
            b15_penalties.append({
                'officer_id': int(officer_id),
                'before': int(before_b15),
                'after': int(after_b15),
            })

    occupancy_clears: list[dict[str, int]] = []

    def clear_actor_occupancy(officer_id: int, raw_before: bytes) -> None:
        x = int(raw_before[0x0A])
        y = int(raw_before[0x0B])
        if scene70 != 1 or not (0 <= x < 20 and 0 <= y < 11):
            return
        offset = 0x16 + (y * 20 + x) * 2
        occupant = read_u16(battle_after, offset)
        if occupant == int(officer_id):
            write_u16(battle_after, offset, 0xFFFF)
            occupancy_clears.append({
                'officer_id': int(officer_id),
                'x': int(x),
                'y': int(y),
                'battle_work_offset': int(offset),
            })

    def clear_runtime_record(officer_id: int, raw_before: bytes, *, clear_readiness: bool) -> None:
        rec = mutable_record(officer_id)
        rec[0x0A] = 0xFF
        rec[0x0B] = 0xFF
        write_u16(rec, 0x0E, 0xFFFF)
        write_u16(rec, 0x10, officer_id)
        write_u16(rec, 0x12, 0)
        rec[0x14] = 0
        rec[0x15] = 0
        if clear_readiness:
            rec[0x16] = 0
        write_u16(rec, 0x08, read_u16(rec, 0x08) & ~0x0400)
        write_u16(rec, 0x1A, ((source_mode + 1) << 8) | 0x0080)
        clear_actor_occupancy(officer_id, raw_before)

    retired_head = int(retired_head_before)
    retired_tail = int(retired_ids[-1]) if retired_ids else 0xFFFF
    member_rows: list[dict[str, Any]] = []
    for member_id in linked_ids:
        _member, _member_unit, member_before = checked_record(member_id)
        clear_runtime_record(member_id, member_before, clear_readiness=False)
        member_rec = mutable_record(member_id)
        write_u16(member_rec, 0x0C, 0xFFFF)
        if retired_tail == 0xFFFF:
            retired_head = int(member_id)
        else:
            write_u16(mutable_record(retired_tail), 0x0C, member_id)
        retired_tail = int(member_id)
        member_rows.append({
            'officer_id': int(member_id),
            'apply_addr': GBA_BATTLE_LINKED_MEMBER_EXIT_APPLY_ADDR,
            'e788_args': (int(member_id), int(destination_mode), 0, 0),
            'readiness_before': int(member_before[0x16]),
            'readiness_after': int(member_rec[0x16]),
        })

    root_index = active_ids.index(root_id)
    root_active_next = read_u16(mutable_record(root_id), 0x0C)
    if root_index == 0:
        active_head_after = int(root_active_next)
    else:
        predecessor_id = int(active_ids[root_index - 1])
        write_u16(mutable_record(predecessor_id), 0x0C, root_active_next)
        active_head_after = int(active_head_before)
    write_u16(current_after, source_mode * 2, active_head_after)
    write_u16(mutable_record(root_id), 0x0C, 0xFFFF)

    init_reset = gba_battle_init_entry_reset_by_officer_080bb1e4(
        init_before,
        root_id,
        scene_active_0201ce48=scene48,
    )
    init_after = bytes(init_reset['raw'])
    clear_runtime_record(root_id, root_raw, clear_readiness=True)
    write_u16(mutable_record(root_id), 0x0C, retired_head)
    write_u16(current_after, 0x1E + destination_mode * 2, root_id)
    battle_after[0x08] = int(battle_after[0x08]) | (1 << side)

    affected_ids = set(active_ids) | set(retired_ids) | {root_id} | set(linked_ids)
    changed_record_ids = tuple(
        officer_id
        for officer_id in sorted(affected_ids)
        if bytes(runtime_after[record_offset(officer_id):record_offset(officer_id) + 0x1C])
        != bytes(runtime_before[record_offset(officer_id):record_offset(officer_id) + 0x1C])
    )

    def record_view(raw: bytes) -> dict[str, Any]:
        return {
            'xy': (int(raw[0x0A]), int(raw[0x0B])),
            'mode_next_u16': read_u16(raw, 0x0C),
            'linked_next_u16': read_u16(raw, 0x0E),
            'linked_root_u16': read_u16(raw, 0x10),
            'troops_u16': read_u16(raw, 0x12),
            'b14': int(raw[0x14]),
            'b15': int(raw[0x15]),
            'readiness_b16': int(raw[0x16]),
            'b17': int(raw[0x17]),
            'b18': int(raw[0x18]),
            'flags1a_u16': read_u16(raw, 0x1A),
        }

    record_diffs = tuple(
        {
            'officer_id': int(officer_id),
            'before': record_view(bytes(runtime_before[record_offset(officer_id):record_offset(officer_id) + 0x1C])),
            'after': record_view(bytes(runtime_after[record_offset(officer_id):record_offset(officer_id) + 0x1C])),
        }
        for officer_id in changed_record_ids
    )
    current_changed = tuple(
        index for index, (before, after) in enumerate(zip(current_before, current_after))
        if before != after
    )
    battle_changed = tuple(
        index for index, (before, after) in enumerate(zip(battle_before, battle_after))
        if before != after
    )
    init_changed = tuple(
        index for index, (before, after) in enumerate(zip(init_before, init_after))
        if before != after
    )
    runtime_changed = tuple(
        index for index, (before, after) in enumerate(zip(runtime_before, runtime_after))
        if before != after
    )

    # Commit begins here.  All fallible validation and raw calculations above
    # completed without mutating state.
    gba_battle_sync_init_work_raw(state, battle, init_after)
    state.gba_officer_runtime_b_table_raw = bytes(runtime_after)
    battle.gba_current_city_work_raw = bytes(current_after)
    battle.gba_current_battle_work_raw = bytes(battle_after)
    state.gba_last_battle_current_city_work = bytes(current_after)
    state.gba_last_battle_current_battle_work = bytes(battle_after)

    for officer_id in changed_record_ids:
        off = _get_officer(state, officer_id)
        if off is None:
            raise RuntimeError(f'0x08057A20 validated officer disappeared during commit: {officer_id}')
        start = record_offset(officer_id)
        raw = bytes(runtime_after[start:start + 0x1C])
        off.gba_runtime_b_raw_record = raw
        off.battle_runtime_x = int(raw[0x0A])
        off.battle_runtime_y = int(raw[0x0B])
        off.battle_runtime_mode_next_officer_id = (
            -1 if read_u16(raw, 0x0C) == 0xFFFF else read_u16(raw, 0x0C)
        )
        off.linked_next_officer_id = (
            -1 if read_u16(raw, 0x0E) == 0xFFFF else read_u16(raw, 0x0E)
        )
        off.linked_root_officer_id = read_u16(raw, 0x10)
        off.battle_runtime_b12 = read_u16(raw, 0x12)
        off.unit_soldiers = read_u16(raw, 0x12)
        off.battle_runtime_b14 = int(raw[0x14])
        off.battle_runtime_b15 = int(raw[0x15])
        off.battle_runtime_b16 = int(raw[0x16])
        off.battle_runtime_b17 = int(raw[0x17])
        off.battle_runtime_b18 = int(raw[0x18])
        off.battle_runtime_flags1a = read_u16(raw, 0x1A)
        off.battle_entry_battle_class = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1
        unit = _find_unit(battle, officer_id)
        if unit is not None:
            unit.x = int(raw[0x0A])
            unit.y = int(raw[0x0B])
            unit.mode_next_officer_id = (
                -1 if read_u16(raw, 0x0C) == 0xFFFF else read_u16(raw, 0x0C)
            )
            unit.linked_root_officer_id = read_u16(raw, 0x10)
            unit.soldiers = read_u16(raw, 0x12)
            unit.runtime_readiness_byte = int(raw[0x16])
            unit.battle_runtime_flags1a = read_u16(raw, 0x1A)
            unit.entry_battle_class = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1
            if officer_id in ({root_id} | set(linked_ids)):
                unit.linked_member_officer_ids = []

    mode_heads = dict(getattr(battle, 'mode_first_officers', {}) or {})
    if active_head_after == 0xFFFF:
        mode_heads.pop(source_mode, None)
    else:
        mode_heads[source_mode] = int(active_head_after)
    battle.mode_first_officers = mode_heads
    mode_next = dict(getattr(battle, 'mode_next_by_officer', {}) or {})
    for officer_id in active_ids:
        mode_next.pop(officer_id, None)
    for officer_id in active_ids:
        if officer_id == root_id:
            continue
        raw = bytes(runtime_after[record_offset(officer_id):record_offset(officer_id) + 0x1C])
        nxt = read_u16(raw, 0x0C)
        mode_next[officer_id] = -1 if nxt == 0xFFFF else int(nxt)
    battle.mode_next_by_officer = mode_next
    linked_groups = dict(getattr(battle, 'linked_root_groups', {}) or {})
    linked_groups.pop(root_id, None)
    battle.linked_root_groups = linked_groups
    battle.battle_ruler_defeat_bits_0200f450_8 = int(battle_after[0x08])

    active_heads_after = tuple(read_u16(current_after, mode * 2) for mode in range(6))
    retired_heads_after = tuple(read_u16(current_after, 0x1E + mode * 2) for mode in range(6))
    city_summary = dict(getattr(battle, 'gba_current_city_work_summary', {}) or {})
    city_summary.update({
        'active_mode_heads_u16': active_heads_after,
        'retired_mode_heads_u16': retired_heads_after,
    })
    battle.gba_current_city_work_summary = city_summary
    state.gba_last_battle_current_city_work_summary = dict(city_summary)
    battle_summary = dict(getattr(battle, 'gba_current_battle_work_summary', {}) or {})
    battle_summary['ruler_defeat_bits'] = int(battle_after[0x08])
    battle.gba_current_battle_work_summary = battle_summary
    state.gba_last_battle_current_battle_work_summary = dict(battle_summary)

    rng_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    route_after = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    )
    trace = {
        'ok': True,
        'entry_addr': GBA_BATTLE_FORCE_HEAD_NO_CITY_GROUP_EXIT_ADDR,
        'defeated_officer_apply_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
        'force_head_apply_addr': GBA_BATTLE_FORCE_HEAD_EXIT_APPLY_ADDR,
        'linked_member_apply_addr': GBA_BATTLE_LINKED_MEMBER_EXIT_APPLY_ADDR,
        'runtime_clear_addr': GBA_BATTLE_EXIT_RUNTIME_CLEAR_ADDR,
        'retired_list_insert_addr': GBA_BATTLE_EXIT_RETIRED_LIST_INSERT_ADDR,
        'active_mode_remove_addr': GBA_BATTLE_ACTIVE_MODE_REMOVE_ADDR,
        'linked_member_detach_addr': GBA_BATTLE_LINKED_MEMBER_DETACH_ADDR,
        'init_entry_reset_addr': GBA_BATTLE_INIT_ENTRY_RESET_BY_OFFICER_ADDR,
        'root_officer_id': int(root_id),
        'root_troops_before': int(root_troops_before),
        'force_head_body_branch': (
            '0x0805E480_nonzero_troops_or_r3'
            if root_troops_before != 0
            else '0x0805E4E4_zero_troops_and_r3_zero'
        ),
        'linked_member_ids': tuple(linked_ids),
        'execution_order_member_first_root_last': tuple(linked_ids) + (int(root_id),),
        'owner_force_id': int(owner_force_id),
        'force_head_predicate_08009040': {
            'predicate_addr': GBA_BATTLE_FORCE_HEAD_OFFICER_PREDICATE_ADDR,
            'resolver_addr': GBA_BATTLE_FORCE_HEAD_OFFICER_RESOLVER_ADDR,
            'owner_force_getter_addr': GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR,
            'force_head_getter_addr': GBA_BATTLE_FORCE_HEAD_GETTER_ADDR,
            'raw_force_head_officer_id': int(raw_force_head),
            'return_value': 1,
        },
        'source_mode': int(source_mode),
        'destination_mode_from_0805bd18': int(destination_mode),
        'side': int(side),
        'e788_calls': tuple(row['e788_args'] for row in member_rows) + (
            (int(root_id), int(destination_mode), 0, 0),
        ),
        'member_rows': tuple(member_rows),
        'root_readiness_before': int(root_raw[0x16]),
        'root_readiness_after': int(mutable_record(root_id)[0x16]),
        'action_end_bit_0x0080_written_in_0805cf0c': True,
        'damage_hit_contact_target_writes': (),
        'terrain_effect_writes': (),
        'supply_transfer_0805e2e0': {
            'supply_carry_bit_0805c0dc': False,
            'resource_writes': (),
        },
        'b15_penalties_0805dba4_0805afa8': tuple(b15_penalties),
        'active_mode_chain_before': tuple(active_ids),
        'active_mode_head_before': int(active_head_before),
        'active_mode_head_after': int(active_head_after),
        'retired_chain_before': tuple(retired_ids),
        'retired_mode_head_before': int(retired_head_before),
        'retired_mode_head_after': int(root_id),
        'occupancy_scene_active_0201ce70': int(scene70),
        'occupancy_clears_0803e078': tuple(occupancy_clears),
        'battle_side_completion_bit': int(1 << side),
        'battle_work_plus_8_before': int(battle_before[0x08]),
        'battle_work_plus_8_after': int(battle_after[0x08]),
        'init_work_reset_080bb1e4': {
            key: value for key, value in init_reset.items() if key != 'raw'
        },
        'runtime_b_record_diffs': record_diffs,
        'runtime_a_changed_offsets': (),
        'runtime_b_changed_offsets': runtime_changed,
        'current_city_work_changed_offsets': current_changed,
        'current_battle_work_changed_offsets': battle_changed,
        'init_work_changed_offsets': init_changed,
        'battle_global_02013500_changed_offsets': (),
        'route_work_unchanged': route_before == route_after,
        'rng_seed_before': rng_before,
        'rng_seed_after': rng_after,
        'rng_changed': rng_before is not None and rng_after is not None and rng_before != rng_after,
        'saved_lr_return_no_semantic_value': True,
        'excluded_open_branches': (
            '0x0805E5AC', '0x0805E618', '0x0805E788_r2_r3_nonzero',
            '0x0805E2E0_supply_bit_0x0040',
            '0x0805815C_other_branches',
            '0x08058E28',
        ),
    }
    battle.last_force_head_no_city_group_exit = dict(trace)
    history = list(getattr(battle, 'force_head_no_city_group_exit_history', []) or [])
    history.append(dict(trace))
    battle.force_head_no_city_group_exit_history = history[-32:]
    return trace


def _battle_linked_member_exit_apply_0805e788_r2_r3_zero(
    state: Any,
    battle: Any,
    member_officer_id: int,
    destination_mode: int,
    *,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Apply the proved non-root ``0x0805E788 -> 0x0805E6D0`` branch."""
    oid = int(member_officer_id)
    dest = int(destination_mode)
    scene70 = int(scene_active_0201ce70)
    if not 1 <= oid <= 400:
        raise ValueError(f'0x0805E6D0 linked member must be in 1..400, got {oid}')
    if dest not in range(6):
        raise ValueError(f'0x0805E080 destination mode must be in 0..5, got {dest}')
    if scene70 not in (0, 1):
        raise ValueError('0x0805E6D0 0x0201CE70 scene-active word must be 0 or 1')
    if state is None or battle is None or getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x0805E6D0 requires the active GameState/BattleState pair')

    def exact_bytes(value: Any, size: int, label: str) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(f'{label} must be a bytes-like raw mirror')
        raw = bytes(value)
        if len(raw) != int(size):
            raise ValueError(f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}')
        return raw

    def record_offset(officer_id: int) -> int:
        current = int(officer_id)
        if not 1 <= current <= 400:
            raise ValueError(f'0x0805E6D0 runtime-B officer id out of range: {current}')
        return (current - 1) * 0x1C

    def read_u16(raw: bytes | bytearray | memoryview, offset: int) -> int:
        return int.from_bytes(raw[int(offset):int(offset) + 2], 'little')

    def write_u16(raw: bytearray | memoryview, offset: int, value: int) -> None:
        raw[int(offset):int(offset) + 2] = (int(value) & 0xFFFF).to_bytes(2, 'little')

    current_before = exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0200F3EC current-city work',
    )
    battle_before = exact_bytes(
        getattr(battle, 'gba_current_battle_work_raw', b''),
        0x1F8,
        '0x0200F450 battle work',
    )
    init_before = exact_bytes(
        getattr(battle, 'battle_template_init_block', b''),
        0x280,
        '0x020221FC battle init work',
    )
    runtime_before = exact_bytes(
        getattr(state, 'gba_officer_runtime_b_table_raw', b''),
        400 * 0x1C,
        '0x020159C8 runtime-B table',
    )
    if bytes(getattr(state, 'gba_last_battle_current_city_work', b'') or b'') not in (b'', current_before):
        raise ValueError('0x0805E6D0 GameState/BattleState current-city mirrors diverged')
    if bytes(getattr(state, 'gba_last_battle_current_battle_work', b'') or b'') not in (b'', battle_before):
        raise ValueError('0x0805E6D0 GameState/BattleState battle-work mirrors diverged')
    if bytes(getattr(state, 'gba_last_battle_init_block_raw', b'') or b'') not in (b'', init_before):
        raise ValueError('0x0805E6D0 GameState/BattleState init-work mirrors diverged')

    member = _get_officer(state, oid)
    if member is None:
        raise ValueError(f'0x0805E6D0 linked member {oid} is not materialized')
    if _find_unit(battle, oid) is not None:
        raise ValueError(f'0x0805E6D0 linked member {oid} must not be a separate visible BattleUnit')
    member_start = record_offset(oid)
    member_before = runtime_before[member_start:member_start + 0x1C]
    if bytes(getattr(member, 'gba_runtime_b_raw_record', b'') or b'') != member_before:
        raise ValueError(f'0x0805E6D0 member {oid} runtime-B record/table mirrors diverged')
    root_id = read_u16(member_before, 0x10)
    if root_id == oid or not 1 <= root_id <= 400:
        raise ValueError(f'0x0805A708 officer {oid} is not a valid non-root linked member')
    root = _get_officer(state, root_id)
    root_unit = _find_unit(battle, root_id)
    if root is None or root_unit is None:
        raise ValueError(f'0x0805E6D0 linked root {root_id} is not a visible materialized unit')
    root_start = record_offset(root_id)
    root_before = runtime_before[root_start:root_start + 0x1C]
    if bytes(getattr(root, 'gba_runtime_b_raw_record', b'') or b'') != root_before:
        raise ValueError(f'0x0805E6D0 root {root_id} runtime-B record/table mirrors diverged')
    if read_u16(root_before, 0x10) != root_id:
        raise ValueError(f'0x0805E6D0 linked root {root_id} is not self-rooted')
    source_mode = ((read_u16(root_before, 0x1A) >> 8) & 0x07) - 1
    member_mode = ((read_u16(member_before, 0x1A) >> 8) & 0x07) - 1
    if source_mode not in range(6) or member_mode != source_mode:
        raise ValueError(
            f'0x0805E6D0 member/root mode mismatch: member={member_mode}, root={source_mode}'
        )
    if dest == source_mode:
        raise ValueError('0x0805E080 destination mode must differ from the source mode')

    runtime_after = bytearray(runtime_before)
    current_after = bytearray(current_before)

    def mutable_record(officer_id: int) -> memoryview:
        start = record_offset(officer_id)
        return memoryview(runtime_after)[start:start + 0x1C]

    predecessor = root_id
    current = read_u16(root_before, 0x0E)
    linked_before: list[int] = []
    seen = {root_id}
    while current != 0xFFFF:
        if current in seen or not 1 <= current <= 400:
            raise ValueError(f'0x0805AC1C invalid linked chain at officer {current}')
        seen.add(current)
        linked_before.append(current)
        if current == oid:
            break
        predecessor = current
        current = read_u16(runtime_before[record_offset(current):record_offset(current) + 0x1C], 0x0E)
    if current != oid:
        raise ValueError(f'0x0805AC1C member {oid} is absent from root {root_id} linked chain')
    successor = read_u16(member_before, 0x0E)
    write_u16(mutable_record(predecessor), 0x0E, successor)

    retired_head_before = read_u16(current_before, 0x1E + dest * 2)
    retired_ids: list[int] = []
    retired_seen: set[int] = set()
    retired_current = retired_head_before
    while retired_current != 0xFFFF:
        if retired_current in retired_seen or not 1 <= retired_current <= 400:
            raise ValueError(f'0x0805C71C invalid retired mode-{dest} chain at {retired_current}')
        if retired_current in seen:
            raise ValueError(f'0x0805C71C linked/retired chain overlap at officer {retired_current}')
        retired_seen.add(retired_current)
        retired_ids.append(retired_current)
        retired_raw = runtime_before[
            record_offset(retired_current):record_offset(retired_current) + 0x1C
        ]
        retired_current = read_u16(retired_raw, 0x0C)

    member_after = mutable_record(oid)
    old_x, old_y = int(member_before[0x0A]), int(member_before[0x0B])
    member_after[0x0A] = 0xFF
    member_after[0x0B] = 0xFF
    write_u16(member_after, 0x0C, 0xFFFF)
    write_u16(member_after, 0x0E, 0xFFFF)
    write_u16(member_after, 0x10, oid)
    write_u16(member_after, 0x12, 0)
    member_after[0x14] = 0
    member_after[0x15] = 0
    write_u16(member_after, 0x08, read_u16(member_after, 0x08) & ~0x0400)
    write_u16(member_after, 0x1A, ((source_mode + 1) << 8) | 0x0080)

    if retired_ids:
        write_u16(mutable_record(retired_ids[-1]), 0x0C, oid)
        retired_head_after = retired_head_before
    else:
        write_u16(current_after, 0x1E + dest * 2, oid)
        retired_head_after = oid

    battle_after = bytearray(battle_before)
    occupancy_clears: list[dict[str, int]] = []
    if scene70 == 1 and 0 <= old_x < 20 and 0 <= old_y < 11:
        occupancy_offset = 0x16 + (old_y * 20 + old_x) * 2
        if read_u16(battle_after, occupancy_offset) == oid:
            write_u16(battle_after, occupancy_offset, 0xFFFF)
            occupancy_clears.append({
                'officer_id': oid,
                'x': old_x,
                'y': old_y,
                'battle_work_offset': occupancy_offset,
            })

    affected_ids = {oid, root_id, predecessor} | set(retired_ids)
    changed_ids = tuple(
        current_id
        for current_id in sorted(affected_ids)
        if runtime_before[record_offset(current_id):record_offset(current_id) + 0x1C]
        != bytes(runtime_after[record_offset(current_id):record_offset(current_id) + 0x1C])
    )
    rng_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    route_before = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    )

    low_before = _low_layer_for_battle(battle)
    if len(low_before) != GBA_BATTLE_CELL_COUNT:
        raise ValueError('0x08041028 requires the exact 220-byte low terrain layer')
    template = bytes(GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE)
    if len(template) != GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT:
        raise ValueError('0x08041028 fixed deployment template size mismatch')
    low_after = bytes(low_before)
    map_sweep_changes: list[tuple[int, int, int, int]] = []
    hidden_blockers = _special_terrain_hidden_blockers(battle)
    occupants = _special_terrain_occupants(state, oid)
    template_index = 0
    for x in range(20):
        for y in range(11):
            template_value = int.from_bytes(
                template[template_index * 2:template_index * 2 + 2],
                'little',
            )
            template_index += 1
            terrain_value = int(gba_battle_low_code_at(low_after, x, y)) & 0x0F
            if template_value != 0 or terrain_value == 0:
                continue
            predicate = _special_terrain_chain_predicate_0f(
                low_after,
                x,
                y,
                hidden_blockers=hidden_blockers,
                occupants=occupants,
                selected_tag=0,
            )
            if bool(predicate.get('ok', False)):
                low_after, changes = _special_terrain_rewrite_0f_to_0c(low_after, x, y)
                map_sweep_changes.extend(changes)

    state.gba_officer_runtime_b_table_raw = bytes(runtime_after)
    battle.gba_current_city_work_raw = bytes(current_after)
    battle.gba_current_battle_work_raw = bytes(battle_after)
    state.gba_last_battle_current_city_work = bytes(current_after)
    state.gba_last_battle_current_battle_work = bytes(battle_after)
    for current_id in changed_ids:
        current_officer = _get_officer(state, current_id)
        if current_officer is None:
            raise RuntimeError(f'0x0805E6D0 validated officer disappeared during commit: {current_id}')
        raw = bytes(runtime_after[record_offset(current_id):record_offset(current_id) + 0x1C])
        current_officer.gba_runtime_b_raw_record = raw
        current_officer.battle_runtime_x = int(raw[0x0A])
        current_officer.battle_runtime_y = int(raw[0x0B])
        current_officer.battle_runtime_mode_next_officer_id = -1 if read_u16(raw, 0x0C) == 0xFFFF else read_u16(raw, 0x0C)
        current_officer.linked_next_officer_id = -1 if read_u16(raw, 0x0E) == 0xFFFF else read_u16(raw, 0x0E)
        current_officer.linked_root_officer_id = read_u16(raw, 0x10)
        current_officer.battle_runtime_b12 = read_u16(raw, 0x12)
        current_officer.unit_soldiers = read_u16(raw, 0x12)
        current_officer.battle_runtime_b14 = int(raw[0x14])
        current_officer.battle_runtime_b15 = int(raw[0x15])
        current_officer.battle_runtime_b16 = int(raw[0x16])
        current_officer.battle_runtime_b17 = int(raw[0x17])
        current_officer.battle_runtime_b18 = int(raw[0x18])
        current_officer.battle_runtime_flags1a = read_u16(raw, 0x1A)
        current_officer.battle_entry_battle_class = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1

    linked_after: list[int] = []
    linked_current = read_u16(bytes(runtime_after[root_start:root_start + 0x1C]), 0x0E)
    linked_seen = {root_id}
    while linked_current != 0xFFFF:
        if linked_current in linked_seen:
            raise RuntimeError(f'0x0805E6D0 committed linked cycle at {linked_current}')
        linked_seen.add(linked_current)
        linked_after.append(linked_current)
        linked_current = read_u16(
            bytes(runtime_after[record_offset(linked_current):record_offset(linked_current) + 0x1C]),
            0x0E,
        )
    root_unit.linked_member_officer_ids = list(linked_after)
    linked_groups = dict(getattr(battle, 'linked_root_groups', {}) or {})
    linked_groups[root_id] = tuple(linked_after)
    battle.linked_root_groups = linked_groups

    retired_heads_after = tuple(read_u16(current_after, 0x1E + mode * 2) for mode in range(6))
    city_summary = dict(getattr(battle, 'gba_current_city_work_summary', {}) or {})
    city_summary['retired_mode_heads_u16'] = retired_heads_after
    battle.gba_current_city_work_summary = city_summary
    state.gba_last_battle_current_city_work_summary = dict(city_summary)

    battle.terrain_low_layer = bytes(low_after)

    route_after = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    )
    rng_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    return {
        'ok': True,
        'entry_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
        'branch_addr': GBA_BATTLE_LINKED_MEMBER_EXIT_APPLY_ADDR,
        'args': (oid, dest, 0, 0),
        'officer_id': oid,
        'linked_root_officer_id': root_id,
        'source_mode': source_mode,
        'destination_mode': dest,
        'saved_linked_next_before_apply': successor,
        'linked_chain_before': tuple(linked_before),
        'linked_chain_after': tuple(linked_after),
        'linked_predecessor': predecessor,
        'retired_chain_before': tuple(retired_ids),
        'retired_mode_head_before': retired_head_before,
        'retired_mode_head_after': retired_head_after,
        'readiness_before': int(member_before[0x16]),
        'readiness_after': int(member_after[0x16]),
        'occupancy_clears_0803e078': tuple(occupancy_clears),
        'runtime_a_changed_offsets': (),
        'runtime_b_changed_offsets': tuple(
            index for index, pair in enumerate(zip(runtime_before, runtime_after))
            if pair[0] != pair[1]
        ),
        'current_city_work_changed_offsets': tuple(
            index for index, pair in enumerate(zip(current_before, current_after))
            if pair[0] != pair[1]
        ),
        'current_battle_work_changed_offsets': tuple(
            index for index, pair in enumerate(zip(battle_before, battle_after))
            if pair[0] != pair[1]
        ),
        'init_work_changed_offsets': (),
        'battle_global_02013500_changed_offsets': (),
        'map_sweep_08041028_changes': tuple(map_sweep_changes),
        'route_work_unchanged': route_before == route_after,
        'rng_seed_before': rng_before,
        'rng_seed_after': rng_after,
        'rng_changed': rng_before is not None and rng_after is not None and rng_before != rng_after,
        'saved_lr_return_no_semantic_value': True,
    }


def _battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
    state: Any,
    battle: Any,
    root_officer_id: int,
    destination_mode: int,
    *,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Apply the proved ordinary-root branch below ``0x0805E788``.

    The retreat callers process linked members before the root.  This strict
    boundary accepts a self-rooted, non-force-head visible root with no linked
    member.  ``0x0805AA40`` always unlinks it from the mode ring.  If outgoing
    bit ``0x20`` is clear, ``0x0805DBFC`` returns immediately and the next ring
    node remains the fresh head without init reconstruction.  If that bit is
    set, exactly one remaining root is covered, including the init-entry active
    save/reset/first-empty rebuild/restore sequence.  The bit-``0x20``
    count-greater-than-one selector, resource-carry bit, linked replacement,
    and nonzero ``r2/r3`` branches remain explicit native boundaries.
    """
    root_id = int(root_officer_id)
    dest = int(destination_mode)
    scene48 = int(scene_active_0201ce48)
    scene70 = int(scene_active_0201ce70)
    if not 1 <= root_id <= 400:
        raise ValueError(f'0x0805E6D0 ordinary root must be in 1..400, got {root_id}')
    if dest not in range(6):
        raise ValueError(f'0x0805E080 destination mode must be in 0..5, got {dest}')
    if scene48 not in (0, 1) or scene70 not in (0, 1):
        raise ValueError('0x0805E6D0 scene-active words 0x0201CE48/0x0201CE70 must be 0 or 1')
    if state is None or battle is None or getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x0805E6D0 requires the active GameState/BattleState pair')

    def exact_bytes(value: Any, size: int, label: str) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(f'{label} must be a bytes-like raw mirror')
        raw = bytes(value)
        if len(raw) != int(size):
            raise ValueError(f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}')
        return raw

    def record_offset(officer_id: int) -> int:
        current = int(officer_id)
        if not 1 <= current <= 400:
            raise ValueError(f'0x0805E6D0 runtime-B officer id out of range: {current}')
        return (current - 1) * 0x1C

    def read_u16(raw: bytes | bytearray | memoryview, offset: int) -> int:
        return int.from_bytes(raw[int(offset):int(offset) + 2], 'little')

    def write_u16(raw: bytearray | memoryview, offset: int, value: int) -> None:
        raw[int(offset):int(offset) + 2] = (int(value) & 0xFFFF).to_bytes(2, 'little')

    current_before = exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0200F3EC current-city work',
    )
    battle_before = exact_bytes(
        getattr(battle, 'gba_current_battle_work_raw', b''),
        0x1F8,
        '0x0200F450 battle work',
    )
    init_before = exact_bytes(
        getattr(battle, 'battle_template_init_block', b''),
        0x280,
        '0x020221FC battle init work',
    )
    runtime_before = exact_bytes(
        getattr(state, 'gba_officer_runtime_b_table_raw', b''),
        400 * 0x1C,
        '0x020159C8 runtime-B table',
    )
    if bytes(getattr(state, 'gba_last_battle_current_city_work', b'') or b'') not in (b'', current_before):
        raise ValueError('0x0805E6D0 GameState/BattleState current-city mirrors diverged')
    if bytes(getattr(state, 'gba_last_battle_current_battle_work', b'') or b'') not in (b'', battle_before):
        raise ValueError('0x0805E6D0 GameState/BattleState battle-work mirrors diverged')
    if bytes(getattr(state, 'gba_last_battle_init_block_raw', b'') or b'') not in (b'', init_before):
        raise ValueError('0x0805E6D0 GameState/BattleState init-work mirrors diverged')

    root = _get_officer(state, root_id)
    root_unit = _find_unit(battle, root_id)
    if root is None or root_unit is None:
        raise ValueError(f'0x0805E6D0 ordinary root {root_id} is not a visible materialized unit')
    root_start = record_offset(root_id)
    root_before = runtime_before[root_start:root_start + 0x1C]
    if bytes(getattr(root, 'gba_runtime_b_raw_record', b'') or b'') != root_before:
        raise ValueError(f'0x0805E6D0 root {root_id} runtime-B record/table mirrors diverged')
    if read_u16(root_before, 0x10) != root_id:
        raise ValueError(f'0x0805A708 officer {root_id} is not a self-rooted ordinary root')
    if _battle_ai_is_force_head_officer_08009040(state, root):
        raise ValueError(f'0x0805E788 officer {root_id} routes to force-head 0x0805E3FC')
    if read_u16(root_before, 0x0E) != 0xFFFF:
        raise ValueError(
            '0x0805E6D0 terminal ordinary-root boundary requires linked members to be '
            'processed before the root'
        )
    if read_u16(root_before, 0x1A) & 0x0040:
        raise ValueError('0x0805E2E0 supply-carry bit 0x0040 branch remains outside this boundary')
    source_mode = ((read_u16(root_before, 0x1A) >> 8) & 0x07) - 1
    if source_mode not in range(6):
        raise ValueError(f'0x0805BC24 ordinary root {root_id} has invalid mode {source_mode}')
    if dest == source_mode:
        raise ValueError('0x0805E080 destination mode must differ from the source mode')
    if read_u16(current_before, source_mode * 2) != root_id:
        raise ValueError(
            f'0x0803FE9C mode {source_mode} head is not ordinary root {root_id}'
        )
    successor_id = read_u16(root_before, 0x0C)
    successor: Any | None = None
    successor_unit: Any | None = None
    successor_before = b''
    successor_start = -1
    same_mode_successor_present = successor_id != 0xFFFF
    outgoing_bit20 = bool(read_u16(root_before, 0x1A) & 0x0020)
    promotes_single_successor = bool(
        same_mode_successor_present and outgoing_bit20
    )
    if same_mode_successor_present:
        if not 1 <= successor_id <= 400 or successor_id == root_id:
            raise ValueError(
                f'0x0805DBFC invalid same-mode successor {successor_id} for root {root_id}'
            )
        successor = _get_officer(state, successor_id)
        successor_unit = _find_unit(battle, successor_id)
        if successor is None or successor_unit is None:
            raise ValueError(
                f'0x0805DBFC successor {successor_id} is not a visible materialized unit'
            )
        successor_start = record_offset(successor_id)
        successor_before = runtime_before[successor_start:successor_start + 0x1C]
        if bytes(getattr(successor, 'gba_runtime_b_raw_record', b'') or b'') != successor_before:
            raise ValueError(
                f'0x0805DBFC successor {successor_id} runtime-B record/table mirrors diverged'
            )
        if read_u16(successor_before, 0x10) != successor_id:
            raise ValueError(
                f'0x0805DBFC successor {successor_id} is not a self-rooted ordinary root'
            )
        successor_mode = ((read_u16(successor_before, 0x1A) >> 8) & 0x07) - 1
        if successor_mode != source_mode:
            raise ValueError(
                f'0x0805DBFC successor {successor_id} mode {successor_mode} '
                f'differs from outgoing mode {source_mode}'
            )
        if (
            promotes_single_successor
            and read_u16(successor_before, 0x0C) != 0xFFFF
        ):
            raise ValueError(
                '0x0805DBFC count-greater-than-one successor selection remains '
                'outside this boundary'
            )

    retired_head_before = read_u16(current_before, 0x1E + dest * 2)
    retired_ids: list[int] = []
    retired_seen: set[int] = set()
    retired_current = int(retired_head_before)
    while retired_current != 0xFFFF:
        if retired_current in retired_seen or not 1 <= retired_current <= 400:
            raise ValueError(f'0x0805C71C invalid retired mode-{dest} chain at {retired_current}')
        if retired_current == root_id:
            raise ValueError(f'0x0805C71C root {root_id} already appears in retired mode {dest}')
        retired_seen.add(retired_current)
        retired_ids.append(retired_current)
        retired_raw = runtime_before[
            record_offset(retired_current):record_offset(retired_current) + 0x1C
        ]
        retired_current = read_u16(retired_raw, 0x0C)

    runtime_after = bytearray(runtime_before)
    current_after = bytearray(current_before)
    battle_after = bytearray(battle_before)

    def mutable_record(officer_id: int) -> memoryview:
        start = record_offset(officer_id)
        return memoryview(runtime_after)[start:start + 0x1C]

    write_u16(
        current_after,
        source_mode * 2,
        successor_id if same_mode_successor_present else 0xFFFF,
    )
    root_after = mutable_record(root_id)
    write_u16(root_after, 0x0C, 0xFFFF)

    if retired_ids:
        write_u16(mutable_record(retired_ids[-1]), 0x0C, root_id)
        retired_head_after = int(retired_head_before)
    else:
        write_u16(current_after, 0x1E + dest * 2, root_id)
        retired_head_after = int(root_id)

    old_x, old_y = int(root_before[0x0A]), int(root_before[0x0B])
    root_after[0x0A] = 0xFF
    root_after[0x0B] = 0xFF
    write_u16(root_after, 0x0E, 0xFFFF)
    write_u16(root_after, 0x10, root_id)
    write_u16(root_after, 0x12, 0)
    root_after[0x14] = 0
    root_after[0x15] = 0
    root_after[0x16] = 0
    write_u16(root_after, 0x08, read_u16(root_after, 0x08) & ~0x0400)
    write_u16(root_after, 0x1A, ((source_mode + 1) << 8) | 0x0080)

    successor_after: memoryview | None = None
    if promotes_single_successor:
        successor_after = mutable_record(successor_id)
        write_u16(successor_after, 0x08, read_u16(successor_after, 0x08) & ~0x0400)
        write_u16(successor_after, 0x0C, 0xFFFF)
        write_u16(successor_after, 0x1A, read_u16(successor_after, 0x1A) | 0x0020)

    occupancy_clears: list[dict[str, int]] = []
    if scene70 == 1 and 0 <= old_x < 20 and 0 <= old_y < 11:
        occupancy_offset = 0x16 + (old_y * 20 + old_x) * 2
        if read_u16(battle_after, occupancy_offset) == root_id:
            write_u16(battle_after, occupancy_offset, 0xFFFF)
            occupancy_clears.append({
                'officer_id': int(root_id),
                'x': int(old_x),
                'y': int(old_y),
                'battle_work_offset': int(occupancy_offset),
            })

    init_reset = gba_battle_init_entry_reset_by_officer_080bb1e4(
        init_before,
        root_id,
        scene_active_0201ce48=scene48,
    )
    init_after = bytes(init_reset['raw'])
    successor_init_active_read: dict[str, Any] = {}
    successor_init_reset: dict[str, Any] = {}
    successor_init_insert: dict[str, Any] = {}
    successor_init_active_restore: dict[str, Any] = {}
    if promotes_single_successor:
        successor_init_active_read = (
            gba_battle_init_entry_active_read_by_officer_080bb5f4(
                init_after,
                successor_id,
            )
        )
        init_after = bytes(successor_init_active_read['raw'])
        saved_successor_active = int(successor_init_active_read['active_value'])
        successor_init_reset = gba_battle_init_entry_reset_by_officer_080bb1e4(
            init_after,
            successor_id,
            scene_active_0201ce48=scene48,
        )
        init_after = bytes(successor_init_reset['raw'])
        successor_init_insert = gba_battle_init_entry_insert_by_officer_080bb178(
            init_after,
            successor_id,
            unit_type_code=read_u16(successor_before, 0x1A) & 0x0007,
            battle_class=source_mode,
            current_city_work_mode_flag=int(current_after[0x10]),
            fd20_flag=0,
        )
        if not bool(successor_init_insert.get('real_entry', False)):
            raise ValueError(
                '0x080BB178 count-one successor promotion found no free real init entry'
            )
        init_after = bytes(successor_init_insert['raw'])
        successor_init_active_restore = (
            gba_battle_init_entry_active_write_by_officer(
                init_after,
                successor_id,
                active=bool(saved_successor_active),
                guard_0805c290=bool(
                    read_u16(successor_after, 0x1A) & 0x0800
                ),
                guard_0805c3f0=bool(
                    read_u16(successor_after, 0x1A) & 0x2000
                ),
            )
        )
        init_after = bytes(successor_init_active_restore['raw'])

    low_before = _low_layer_for_battle(battle)
    if len(low_before) != GBA_BATTLE_CELL_COUNT:
        raise ValueError('0x08041028 requires the exact 220-byte low terrain layer')
    template = bytes(GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE)
    if len(template) != GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT:
        raise ValueError('0x08041028 fixed deployment template size mismatch')
    low_after = bytes(low_before)
    map_sweep_changes: list[tuple[int, int, int, int]] = []
    hidden_blockers = _special_terrain_hidden_blockers(battle)
    occupants = _special_terrain_occupants(state, root_id)
    template_index = 0
    for x in range(20):
        for y in range(11):
            template_value = int.from_bytes(
                template[template_index * 2:template_index * 2 + 2],
                'little',
            )
            template_index += 1
            terrain_value = int(gba_battle_low_code_at(low_after, x, y)) & 0x0F
            if template_value != 0 or terrain_value == 0:
                continue
            predicate = _special_terrain_chain_predicate_0f(
                low_after,
                x,
                y,
                hidden_blockers=hidden_blockers,
                occupants=occupants,
                selected_tag=0,
            )
            if bool(predicate.get('ok', False)):
                low_after, changes = _special_terrain_rewrite_0f_to_0c(low_after, x, y)
                map_sweep_changes.extend(changes)

    affected_ids = {root_id} | set(retired_ids)
    if promotes_single_successor:
        affected_ids.add(successor_id)
    changed_ids = tuple(
        officer_id
        for officer_id in sorted(affected_ids)
        if runtime_before[record_offset(officer_id):record_offset(officer_id) + 0x1C]
        != bytes(runtime_after[record_offset(officer_id):record_offset(officer_id) + 0x1C])
    )
    rng_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    route_before = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    )

    gba_battle_sync_init_work_raw(state, battle, init_after)
    state.gba_officer_runtime_b_table_raw = bytes(runtime_after)
    battle.gba_current_city_work_raw = bytes(current_after)
    battle.gba_current_battle_work_raw = bytes(battle_after)
    state.gba_last_battle_current_city_work = bytes(current_after)
    state.gba_last_battle_current_battle_work = bytes(battle_after)
    for officer_id in changed_ids:
        current_officer = _get_officer(state, officer_id)
        if current_officer is None:
            raise RuntimeError(f'0x0805E6D0 validated officer disappeared during commit: {officer_id}')
        raw = bytes(runtime_after[record_offset(officer_id):record_offset(officer_id) + 0x1C])
        current_officer.gba_runtime_b_raw_record = raw
        current_officer.battle_runtime_x = int(raw[0x0A])
        current_officer.battle_runtime_y = int(raw[0x0B])
        current_officer.battle_runtime_mode_next_officer_id = -1 if read_u16(raw, 0x0C) == 0xFFFF else read_u16(raw, 0x0C)
        current_officer.linked_next_officer_id = -1 if read_u16(raw, 0x0E) == 0xFFFF else read_u16(raw, 0x0E)
        current_officer.linked_root_officer_id = read_u16(raw, 0x10)
        current_officer.battle_runtime_b12 = read_u16(raw, 0x12)
        current_officer.unit_soldiers = read_u16(raw, 0x12)
        current_officer.battle_runtime_b14 = int(raw[0x14])
        current_officer.battle_runtime_b15 = int(raw[0x15])
        current_officer.battle_runtime_b16 = int(raw[0x16])
        current_officer.battle_runtime_b17 = int(raw[0x17])
        current_officer.battle_runtime_b18 = int(raw[0x18])
        current_officer.battle_runtime_flags1a = read_u16(raw, 0x1A)
        current_officer.battle_entry_battle_class = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1
        current_unit = _find_unit(battle, officer_id)
        if current_unit is not None:
            current_unit.x = int(raw[0x0A])
            current_unit.y = int(raw[0x0B])
            current_unit.mode_next_officer_id = -1 if read_u16(raw, 0x0C) == 0xFFFF else read_u16(raw, 0x0C)
            current_unit.linked_root_officer_id = read_u16(raw, 0x10)
            current_unit.soldiers = read_u16(raw, 0x12)
            current_unit.runtime_readiness_byte = int(raw[0x16])
            current_unit.battle_runtime_flags1a = read_u16(raw, 0x1A)
            current_unit.entry_battle_class = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1

    root_unit.linked_member_officer_ids = []
    mode_heads = dict(getattr(battle, 'mode_first_officers', {}) or {})
    if same_mode_successor_present:
        mode_heads[source_mode] = int(successor_id)
    else:
        mode_heads.pop(source_mode, None)
    battle.mode_first_officers = mode_heads
    mode_next = dict(getattr(battle, 'mode_next_by_officer', {}) or {})
    mode_next.pop(root_id, None)
    if promotes_single_successor:
        mode_next[successor_id] = -1
    battle.mode_next_by_officer = mode_next
    linked_groups = dict(getattr(battle, 'linked_root_groups', {}) or {})
    linked_groups.pop(root_id, None)
    battle.linked_root_groups = linked_groups
    battle.terrain_low_layer = bytes(low_after)

    active_heads_after = tuple(read_u16(current_after, mode * 2) for mode in range(6))
    retired_heads_after = tuple(read_u16(current_after, 0x1E + mode * 2) for mode in range(6))
    city_summary = dict(getattr(battle, 'gba_current_city_work_summary', {}) or {})
    city_summary.update({
        'active_mode_heads_u16': active_heads_after,
        'retired_mode_heads_u16': retired_heads_after,
    })
    battle.gba_current_city_work_summary = city_summary
    state.gba_last_battle_current_city_work_summary = dict(city_summary)

    route_after = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    )
    rng_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    root_troops_before = read_u16(root_before, 0x12)
    branch_addr = (
        GBA_BATTLE_ORDINARY_ROOT_ZERO_TROOP_EXIT_ADDR
        if root_troops_before == 0
        else GBA_BATTLE_ORDINARY_ROOT_POSITIVE_TROOP_EXIT_ADDR
    )
    return {
        'ok': True,
        'entry_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
        'dispatch_addr': GBA_BATTLE_LINKED_MEMBER_EXIT_APPLY_ADDR,
        'branch_addr': int(branch_addr),
        'branch': (
            '0x0805E5AC_zero_troops_r3_zero'
            if root_troops_before == 0
            else '0x0805E618_positive_troops_no_linked_successor'
        ),
        'args': (root_id, dest, 0, 0),
        'source_mode': int(source_mode),
        'destination_mode': int(dest),
        'root_troops_before': int(root_troops_before),
        'linked_next_required_ffff': True,
        'same_mode_next_before_apply': int(successor_id),
        'same_mode_successor_count_after_root_remove_08040834': (
            1 if promotes_single_successor else None
        ),
        'dbfc_bit20_gate_nonzero_0805bea8': bool(outgoing_bit20),
        'dbfc_count_scan_08040834_called': bool(promotes_single_successor),
        'dbfc_early_return_bit20_zero': bool(
            same_mode_successor_present and not outgoing_bit20
        ),
        'same_mode_successor_promotion_0805dbfc': bool(promotes_single_successor),
        'promoted_successor_officer_id': (
            int(successor_id) if promotes_single_successor else 0xFFFF
        ),
        'retired_chain_before': tuple(retired_ids),
        'retired_mode_head_before': int(retired_head_before),
        'retired_mode_head_after': int(retired_head_after),
        'readiness_before': int(root_before[0x16]),
        'readiness_after': int(root_after[0x16]),
        'supply_transfer_0805e2e0': {
            'supply_carry_bit_0805c0dc': False,
            'resource_writes': (),
        },
        'occupancy_clears_0803e078': tuple(occupancy_clears),
        'init_work_reset_080bb1e4': {
            key: value for key, value in init_reset.items() if key != 'raw'
        },
        'successor_init_active_read_080bb5f4': {
            key: value
            for key, value in successor_init_active_read.items()
            if key != 'raw'
        },
        'successor_init_reset_080bb1e4': {
            key: value for key, value in successor_init_reset.items() if key != 'raw'
        },
        'successor_init_insert_080bb178_080ba194': {
            key: value for key, value in successor_init_insert.items() if key != 'raw'
        },
        'successor_init_active_restore_080bb660_080bb714': {
            key: value
            for key, value in successor_init_active_restore.items()
            if key != 'raw'
        },
        'runtime_a_changed_offsets': (),
        'runtime_b_changed_offsets': tuple(
            index for index, pair in enumerate(zip(runtime_before, runtime_after))
            if pair[0] != pair[1]
        ),
        'current_city_work_changed_offsets': tuple(
            index for index, pair in enumerate(zip(current_before, current_after))
            if pair[0] != pair[1]
        ),
        'current_battle_work_changed_offsets': tuple(
            index for index, pair in enumerate(zip(battle_before, battle_after))
            if pair[0] != pair[1]
        ),
        'init_work_changed_offsets': tuple(
            index for index, pair in enumerate(zip(init_before, init_after))
            if pair[0] != pair[1]
        ),
        'battle_side_completion_bit_written': False,
        'map_sweep_08041028_changes': tuple(map_sweep_changes),
        'route_work_unchanged': route_before == route_after,
        'rng_seed_before': rng_before,
        'rng_seed_after': rng_after,
        'rng_changed': rng_before is not None and rng_after is not None and rng_before != rng_after,
        'saved_lr_return_no_semantic_value': True,
        'excluded_open_branches': (
            '0x0805DBFC_count_greater_than_one_successor_selector',
            '0x0805DD80_linked_successor_promotion',
            '0x0805E2E0_supply_bit_0x0040',
            '0x0805E788_r2_r3_nonzero',
        ),
    }


def _battle_retreat_city_writeback_from_scan_0805746c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    battle_class: int,
    selected_city_id: int,
    selected_city_owner: int,
    pursuit_scan: Mapping[str, Any],
    scan_ids: Sequence[int],
    scan_marks: Sequence[int],
    rng_seed_before: int,
    rng_seed_after: int,
    *,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Apply one proved ``0x0805746C -> 0x080572A0`` city result.

    This shared tail is used after the first manual root and by later automatic
    ``0x08058064`` roots.  Root mark 0 is accepted for the proved ordinary-root
    boundary: zero same-mode successors, or exactly one successor promoted by
    ``0x0805DBFC`` after the root leaves; no supply-carry bit; and all linked
    members present in the reverse writeback table so they are detached before
    the root reaches ``0x0805E5AC/0x0805E618``.
    """
    actor_id = int(getattr(actor, 'id', -1))
    class_i = int(battle_class)
    city_id = int(selected_city_id)
    ids = tuple(int(value) for value in tuple(scan_ids))
    marks = tuple(int(value) for value in tuple(scan_marks))
    if len(ids) != 3 or len(marks) != 3:
        raise ValueError('0x080572A0 requires exact three-entry id/mark tables')
    if ids[0] != actor_id:
        raise ValueError('0x080572A0 id table must begin with the selected linked root')
    if any(mark not in (0, 1) for mark in marks):
        raise ValueError(f'0x080572A0 mark table contains a non-binary value: {marks}')
    if marks[0] == 0:
        runtime_b_table = bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b'')
        if len(runtime_b_table) != 400 * 0x1C:
            raise ValueError('0x0805E788 root mark-0 preflight requires the full runtime-B table')
        root_start = (actor_id - 1) * 0x1C
        root_raw = bytes(runtime_b_table[root_start:root_start + 0x1C])
        if bytes(getattr(actor, 'gba_runtime_b_raw_record', b'') or b'') != root_raw:
            raise ValueError('0x0805E788 root mark-0 runtime-B mirrors diverged')
        if int.from_bytes(root_raw[0x10:0x12], 'little') != actor_id:
            raise ValueError('0x0805E788 root mark-0 actor is not self-rooted')
        root_successor_id = int.from_bytes(root_raw[0x0C:0x0E], 'little')
        if root_successor_id != 0xFFFF:
            if not (int.from_bytes(root_raw[0x1A:0x1C], 'little') & 0x0020):
                raise ValueError(
                    '0x0805DBFC root mark-0 promotion requires outgoing bit 0x20'
                )
            if not 1 <= root_successor_id <= 400:
                raise ValueError(
                    f'0x0805DBFC root mark-0 successor is invalid: {root_successor_id}'
                )
            successor_start = (root_successor_id - 1) * 0x1C
            successor_raw = bytes(
                runtime_b_table[successor_start:successor_start + 0x1C]
            )
            successor = _get_officer(state, root_successor_id)
            if (
                successor is None
                or _find_unit(battle, root_successor_id) is None
                or bytes(getattr(successor, 'gba_runtime_b_raw_record', b'') or b'')
                != successor_raw
            ):
                raise ValueError(
                    f'0x0805DBFC root mark-0 successor {root_successor_id} '
                    'runtime-B mirrors diverged'
                )
            if int.from_bytes(successor_raw[0x10:0x12], 'little') != root_successor_id:
                raise ValueError(
                    f'0x0805DBFC root mark-0 successor {root_successor_id} is not self-rooted'
                )
            root_mode = (
                (int.from_bytes(root_raw[0x1A:0x1C], 'little') >> 8) & 0x07
            ) - 1
            successor_mode = (
                (int.from_bytes(successor_raw[0x1A:0x1C], 'little') >> 8) & 0x07
            ) - 1
            if successor_mode != root_mode:
                raise ValueError(
                    f'0x0805DBFC root mark-0 successor mode {successor_mode} '
                    f'differs from outgoing mode {root_mode}'
                )
            if int.from_bytes(successor_raw[0x0C:0x0E], 'little') != 0xFFFF:
                raise ValueError(
                    '0x0805DBFC count-greater-than-one root mark-0 selector remains open'
                )
        if int.from_bytes(root_raw[0x1A:0x1C], 'little') & 0x0040:
            raise ValueError('0x0805E2E0 root mark-0 supply-carry bit 0x0040 remains open')
        if _battle_ai_is_force_head_officer_08009040(state, actor):
            raise ValueError('0x0805E788 root mark-0 actor routes to force-head 0x0805E3FC')
        linked_expected: list[int] = []
        linked_current = int(actor_id)
        linked_seen: set[int] = set()
        while linked_current != 0xFFFF:
            if linked_current in linked_seen or not 1 <= linked_current <= 400:
                raise ValueError(f'0x0805746C root mark-0 linked chain invalid at {linked_current}')
            if len(linked_expected) >= 3:
                raise ValueError('0x0805746C root mark-0 linked chain exceeds three-entry table')
            linked_seen.add(linked_current)
            linked_expected.append(linked_current)
            start = (linked_current - 1) * 0x1C
            linked_raw = bytes(runtime_b_table[start:start + 0x1C])
            linked_current = int.from_bytes(linked_raw[0x0E:0x10], 'little')
        if tuple(linked_expected) + (0xFFFF,) * (3 - len(linked_expected)) != ids:
            raise ValueError(
                f'0x0805746C root mark-0 id table {ids} does not cover linked chain '
                f'{tuple(linked_expected)}'
            )
    selected_city = _get_city(state, city_id)
    if selected_city is None:
        raise ValueError(f'0x0805EA54 selected city {city_id} is not materialized')
    neutral_cached = int(selected_city_owner) == 0xFF

    readiness_before_apply = _battle_ai_linked_root_readiness_0805b044(
        state,
        battle,
        actor,
        actor_unit,
    )
    action_end_apply = _battle_ai_consume_linked_root_readiness_0805c194(
        state,
        battle,
        actor,
        actor_unit,
        readiness_before_apply,
    )
    rng.set_seed32(int(rng_seed_after))

    pursuit_supply: dict[str, Any] = {}
    pursuit_damage: dict[str, Any] = {}
    pursuit_message: dict[str, Any] = {}
    if bool(pursuit_scan.get('pursuit_marker', False)):
        pursuit_supply = _battle_ai_retreat_pursuit_supply_transfer_08057130(
            state,
            battle,
            actor,
            actor_unit,
            city_id,
        )
        pursuit_damage = _battle_ai_retreat_pursuit_damage_080571c8(
            state,
            battle,
            actor,
            actor_unit,
            city_id,
            int(pursuit_scan.get('pressure_for_damage', 0) or 0),
        )

    destination_mode = 0 if _battle_ai_side_from_mode_0803ff80(class_i) == 1 else 3
    settlement_rows: list[dict[str, Any]] = []
    member_exit_rows: list[dict[str, Any]] = []
    ordinary_root_exit_rows: list[dict[str, Any]] = []
    writeback_rows: list[dict[str, Any]] = []
    marked_settlement: dict[str, Any] = {}
    neutral_first_officer_finalize: dict[str, Any] = {}
    for reverse_index, source_index in enumerate((2, 1, 0)):
        current_id = ids[source_index]
        if current_id == 0xFFFF:
            continue
        current_officer = _get_officer(state, current_id)
        current_unit = _find_unit(battle, current_id)
        if current_officer is None:
            raise RuntimeError(
                f'0x080572A0 scan officer {current_id} disappeared before writeback'
            )
        mark = marks[source_index]
        row: dict[str, Any] = {
            'reverse_index': int(reverse_index),
            'source_index': int(source_index),
            'officer_id': int(current_id),
            'mark': int(mark),
        }
        if mark == 1:
            head_active_before = _battle_ai_head_active_0805bea8(
                current_officer,
                current_unit,
            )
            settlement = _battle_officer_strategic_settlement_0805ea54(
                state,
                battle,
                current_officer,
                selected_city,
                scene_active_0201ce48=int(scene_active_0201ce48),
                scene_active_0201ce70=int(scene_active_0201ce70),
            )
            settlement_rows.append(dict(settlement))
            row.update({
                'apply_addr': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR,
                'apply_args': (int(current_id), int(city_id)),
                'head_active_0805bea8_before_0805ea54': bool(head_active_before),
                'settlement_0805ea54': dict(settlement),
            })
            if current_id == actor_id:
                marked_settlement = dict(settlement)
            if source_index == 0 and neutral_cached and head_active_before:
                try:
                    from .strategic_ai import gba_city_first_officer_finalize_surface_0800947c
                except Exception:  # pragma: no cover - standalone uploaded-file layout
                    from strategic_ai import gba_city_first_officer_finalize_surface_0800947c  # type: ignore
                neutral_first_officer_finalize = dict(
                    gba_city_first_officer_finalize_surface_0800947c(
                        state,
                        city_id,
                        actor_id,
                    )
                )
                row['neutral_first_officer_finalize_0800947c'] = dict(
                    neutral_first_officer_finalize
                )
        else:
            if current_id == actor_id:
                root_exit = _battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                    state,
                    battle,
                    current_id,
                    destination_mode,
                    scene_active_0201ce48=int(scene_active_0201ce48),
                    scene_active_0201ce70=int(scene_active_0201ce70),
                )
                ordinary_root_exit_rows.append(dict(root_exit))
                row.update({
                    'apply_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
                    'apply_args': (int(current_id), int(destination_mode), 0, 0),
                    'state_apply_0805e5ac_0805e618': dict(root_exit),
                })
            else:
                member_exit = _battle_linked_member_exit_apply_0805e788_r2_r3_zero(
                    state,
                    battle,
                    current_id,
                    destination_mode,
                    scene_active_0201ce70=int(scene_active_0201ce70),
                )
                member_exit_rows.append(dict(member_exit))
                row.update({
                    'apply_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
                    'apply_args': (int(current_id), int(destination_mode), 0, 0),
                    'state_apply_0805e6d0': dict(member_exit),
                })
        writeback_rows.append(row)

    loss = int(pursuit_damage.get('loss', 0) or 0)
    if loss != 0:
        message_gate = _battle_ai_current_officer_gate_0805c5dc(
            state,
            battle,
            actor,
        )
        message_index = 0 if bool(message_gate.get('value', False)) else 1
        pursuit_message = {
            'string_table_addr': GBA_BATTLE_RETREAT_STRING_TABLE_ADDR,
            'message_index': int(message_index),
            'text_ptr': (
                GBA_BATTLE_RETREAT_PURSUIT_RECEIVED_TEXT_PTR
                if message_index == 0
                else GBA_BATTLE_RETREAT_PURSUIT_INFLICTED_TEXT_PTR
            ),
            'officer_name': _officer_name(actor, -1),
            'loss': int(loss),
            'current_officer_gate_0805c5dc': dict(message_gate),
        }

    scan_trace = tuple(pursuit_scan.get('scan_trace', ()) or ())
    rng_calls = tuple(
        (
            GBA_BATTLE_RANDOM_CHANCE_ADDR,
            int(dict(row).get('threshold_after_min100', 0) or 0),
        )
        for row in scan_trace
        if bool(dict(row).get('rng_called', False))
    )
    root_writeback = next(
        (
            dict(row)
            for row in writeback_rows
            if int(row.get('source_index', -1)) == 0
        ),
        {},
    )
    first_score = dict(scan_trace[0]) if scan_trace else {}
    return {
        'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
        'args': (int(actor_id), int(city_id), int(pursuit_scan.get('flag_arg', 0))),
        'selected_city_owner_080a8960': int(selected_city_owner),
        'selected_city_neutral_080aa7c8': bool(neutral_cached),
        'linked_scan_ids_max_3': tuple(ids),
        'linked_scan_marks': tuple(marks),
        'linked_next_saved_before_score_or_direct_mark': True,
        'pursuit_scan': dict(pursuit_scan),
        'pursuit_score': dict(first_score),
        'pursuit_marker': bool(pursuit_scan.get('pursuit_marker', False)),
        'pressure_for_damage': int(pursuit_scan.get('pressure_for_damage', 0) or 0),
        'pursuit_supply_08057130_called': bool(pursuit_supply),
        'pursuit_supply_08057130': dict(pursuit_supply),
        'pursuit_damage_080571c8_called': bool(pursuit_damage),
        'pursuit_damage_080571c8': dict(pursuit_damage),
        'pursuit_post_message': dict(pursuit_message),
        'writeback_080572a0': {
            'addr': GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR,
            'args': ('linked_ids[3]', 'marks[3]', int(city_id), 1),
            'destination_mode_from_0805bd18': int(destination_mode),
            'selected_city_neutral_080aa7c8': bool(neutral_cached),
            'reverse_execution_rows': tuple(writeback_rows),
            'reverse_source_index_order': tuple(
                int(row['source_index']) for row in writeback_rows
            ),
            'settlement_0805ea54_called': bool(settlement_rows),
            'settlement_0805ea54': dict(marked_settlement),
            'settlements_0805ea54': tuple(settlement_rows),
            'linked_member_exits_0805e788_0805e6d0': tuple(member_exit_rows),
            'ordinary_root_exits_0805e788_0805e5ac_0805e618': tuple(
                ordinary_root_exit_rows
            ),
            'neutral_first_officer_finalize_0800947c_called': bool(
                neutral_first_officer_finalize
            ),
            'neutral_first_officer_finalize_0800947c': dict(
                neutral_first_officer_finalize
            ),
            'neutral_first_officer_finalize_gate': {
                'reverse_writeback_index': 2,
                'selected_city_neutral_cached_080aa7c8': bool(neutral_cached),
                'mark_value': int(marks[0]),
                'current_officer_head_active_0805bea8_before_0805ea54': bool(
                    root_writeback.get(
                        'head_active_0805bea8_before_0805ea54',
                        False,
                    )
                ),
            },
        },
        'action_end_0805b044_0805c194': dict(action_end_apply),
        'rng_seed_before': int(rng_seed_before),
        'rng_seed_after': int(rng_seed_after),
        'rng_calls': tuple(rng_calls),
        'selected_city_write_applied': any(value == 1 for value in marks),
        'selected_city_reason': 'linked_mark_table_routes_mark1_to_0805ea54_and_mark0_to_0805e788',
    }


def gba_battle_player_unit_no_city_exit_0805815c(
    state: Any,
    battle: Any,
    actor_officer_id: int,
    *,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
    prompt_cache_initialized_0200fdd0: int,
    manual_preselector_result_080bf948: int | None = None,
    manual_city_selector_result_080bf7d8: int | None = None,
    _atomic_preflight_done: bool = False,
) -> dict[str, Any]:
    """Replay the closed player ``0x0805815C`` no-city force-head paths.

    The direct ``0x0805BEA8(actor)==0`` branch and the exact bit-``0x20``
    automatic/delegated single-primary-ring branch are covered.  Both require
    the native ``0x080AC36C(0x80, city)`` list to contain no same-owner or
    neutral city, so ``0x08057AA8`` reaches the already closed ``0x08057A20``
    group exit.  The bit-``0x20`` branch continues from the primary ring through
    the strict same-side non-primary ``0x08057F54`` runner before writing the
    result bytes.  A nonempty support ring causes the entire parent path to run
    once on a copied state before the first gameplay write, so an unsupported
    later branch cannot leave the primary ring partially applied.  Manual
    ``0x08057D54`` and selected-city cancel exits are accepted only with their
    explicit native UI returns.  The selected-city path covers the native
    one-to-three-officer linked scan,
    direct result/item marks, per-officer RNG marks, pursuit post-effects, and
    reverse ``0x080572A0`` settlement/exit writeback.  After a marked first
    root, the declared ``0x08058064`` boundary also covers same-mode successor
    roots whose automatic target is stable.  A marked successor uses the proved
    ``0x0805EA54`` path; the last, unlinked, non-force-head successor may instead
    use the proved terminal ordinary-root mark-0 path.  That terminal branch is
    replayed on a copied parent state before the first gameplay write.
    """
    actor_id = int(actor_officer_id)
    if not 1 <= actor_id <= 400:
        raise ValueError(f'0x0805815C actor officer must be in 1..400, got {actor_id}')
    prompt_ready = int(prompt_cache_initialized_0200fdd0)
    if prompt_ready not in (0, 1):
        raise ValueError('0x0805815C 0x0200FDD0 prompt-cache flag must be 0 or 1')
    if state is None or battle is None or getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x0805815C requires the active GameState/BattleState pair')

    def exact_bytes(value: Any, size: int, label: str) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(f'{label} must be a bytes-like raw mirror')
        raw = bytes(value)
        if len(raw) != int(size):
            raise ValueError(f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}')
        return raw

    current_city_work = exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0200F3EC current-city work',
    )
    current_battle_work = exact_bytes(
        getattr(battle, 'gba_current_battle_work_raw', b''),
        0x1F8,
        '0x0200F450 battle work',
    )
    state_current = bytes(getattr(state, 'gba_last_battle_current_city_work', b'') or b'')
    if state_current and state_current != current_city_work:
        raise ValueError('0x0805815C GameState/BattleState current-city work mirrors diverged')
    state_battle = bytes(getattr(state, 'gba_last_battle_current_battle_work', b'') or b'')
    if state_battle and state_battle != current_battle_work:
        raise ValueError('0x0805815C GameState/BattleState battle-work mirrors diverged')
    if int(current_city_work[0x10]) == 0:
        raise ValueError('0x08058EE8 current-city work +0x10 zero routes to 0x08058E28')

    actor = _get_officer(state, actor_id)
    actor_unit = _find_unit(battle, actor_id)
    if actor is None or actor_unit is None:
        raise ValueError(f'0x0805815C requires visible actor officer/unit {actor_id}')

    runtime_a_table = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
    if len(runtime_a_table) < 400 * 0x14:
        raise ValueError(
            '0x0805815C requires the full 400-record runtime-A table, got '
            f'0x{len(runtime_a_table):X} bytes'
        )
    runtime_a_start = (actor_id - 1) * 0x14
    actor_runtime_a = exact_bytes(
        getattr(actor, 'gba_runtime_a_raw_record', b''),
        0x14,
        f'officer {actor_id} runtime-A record',
    )
    if actor_runtime_a != runtime_a_table[runtime_a_start:runtime_a_start + 0x14]:
        raise ValueError(f'0x0805815C officer {actor_id} runtime-A record/table mirrors diverged')
    actor_owner = int(actor_runtime_a[0x0A]) & 0xFF
    projected_owner = int(getattr(actor, 'force_id', -1))
    projected_owner = 0xFF if projected_owner < 0 else (projected_owner & 0xFF)
    if actor_owner != projected_owner:
        raise ValueError(
            f'0x08006F48 officer {actor_id} owner mirror mismatch: '
            f'raw={actor_owner} projected={projected_owner}'
        )
    if actor_owner == 0xFF:
        raise ValueError('0x0805815C closed branch requires an owned actor')

    runtime_b_table = bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b'')
    if len(runtime_b_table) < 400 * 0x1C:
        raise ValueError(
            '0x0805815C requires the full 400-record runtime-B table, got '
            f'0x{len(runtime_b_table):X} bytes'
        )
    runtime_b_start = (actor_id - 1) * 0x1C
    actor_runtime_b = exact_bytes(
        getattr(actor, 'gba_runtime_b_raw_record', b''),
        0x1C,
        f'officer {actor_id} runtime-B record',
    )
    if actor_runtime_b != runtime_b_table[runtime_b_start:runtime_b_start + 0x1C]:
        raise ValueError(f'0x0805815C officer {actor_id} runtime-B record/table mirrors diverged')
    flags1a = int.from_bytes(actor_runtime_b[0x1A:0x1C], 'little')
    battle_class = ((flags1a >> 8) & 0x07) - 1
    object_class = _battle_ai_battle_class_0805bc24(actor, actor_unit)
    if object_class != battle_class:
        raise ValueError(
            f'0x0805BC24 officer {actor_id} class mirror mismatch: '
            f'raw={battle_class} projected={object_class}'
        )
    if battle_class == 0:
        raise ValueError('0x0805C558(actor,0) nonzero routes to 0x08057008')
    if battle_class != 3:
        raise ValueError(
            f'0x0805815C closed no-city force-head branch requires battle class 3, got {battle_class}'
        )
    bit20_nonzero = bool(flags1a & 0x0020)

    current_city_id = int(current_battle_work[0x07]) & 0xFF
    if current_city_id == 0xFF:
        raise ValueError('0x0805815C current battle city 0x0200F450+0x07 is 0xFF')
    projected_city_id = int(getattr(battle, 'current_battle_city_id', -1))
    if projected_city_id != current_city_id:
        raise ValueError(
            f'0x0805815C current battle city mirror mismatch: '
            f'raw={current_city_id} projected={projected_city_id}'
        )
    current_city = _get_city(state, current_city_id)
    if current_city is None:
        raise ValueError(f'0x0805815C current battle city {current_city_id} is missing')

    city_table = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    if len(city_table) < 0x5C or len(city_table) % 0x5C != 0:
        raise ValueError('0x0805815C requires a complete 0x5C-stride city runtime table')

    def checked_city_owner(city_id: int) -> tuple[Any, int]:
        cid = int(city_id)
        city_table_now = bytes(
            getattr(state, 'gba_city_runtime_table_raw', b'') or b''
        )
        if (
            len(city_table_now) < 0x5C
            or len(city_table_now) % 0x5C != 0
        ):
            raise ValueError(
                '0x0805815C live city runtime table is incomplete'
            )
        if cid < 0 or cid >= len(city_table_now) // 0x5C:
            raise ValueError(f'0x080AC36C city id out of runtime-table range: {cid}')
        city = _get_city(state, cid)
        if city is None:
            raise ValueError(f'0x080AC36C references missing city {cid}')
        start = cid * 0x5C
        raw = bytes(city_table_now[start:start + 0x5C])
        city_raw = exact_bytes(
            getattr(city, 'gba_runtime_raw_record', b''),
            0x5C,
            f'city {cid} runtime record',
        )
        if city_raw != raw:
            raise ValueError(f'0x0805815C city {cid} record/table mirrors diverged')
        owner = int(raw[0x18]) & 0xFF
        projected = int(getattr(city, 'force_id', -1))
        projected = 0xFF if projected < 0 else (projected & 0xFF)
        if owner != projected:
            raise ValueError(
                f'0x080A8960 city {cid} owner mirror mismatch: raw={owner} projected={projected}'
            )
        return city, owner

    def checked_city_metric(city_id: int) -> tuple[Any, int]:
        city, _owner = checked_city_owner(city_id)
        cid = int(city_id)
        city_table_now = bytes(
            getattr(state, 'gba_city_runtime_table_raw', b'') or b''
        )
        start = cid * 0x5C
        raw_metric = int.from_bytes(
            city_table_now[start + 0x16:start + 0x18],
            'little',
        )
        return city, int(raw_metric)

    def require_marked_strategic_removal(
        ids: Sequence[int],
        marks: Sequence[int],
        label: str,
    ) -> None:
        for source_index, raw_officer_id in enumerate(tuple(ids)):
            officer_id = int(raw_officer_id)
            if officer_id == 0xFFFF or int(tuple(marks)[source_index]) != 1:
                continue
            current_officer = _get_officer(state, officer_id)
            if current_officer is None:
                raise ValueError(f'{label} marked officer {officer_id} is missing')
            removed_marker = bool(
                getattr(
                    current_officer,
                    'battle_runtime_prelaunch_owned_chain_removed_08097734',
                    False,
                )
                or getattr(
                    current_officer,
                    'battle_runtime_strategic_chain_removed_pending_insert',
                    False,
                )
            )
            if not removed_marker:
                raise ValueError(
                    f'{label} marked officer {officer_id} lacks the proved '
                    'strategic-chain removal predecessor required by 0x0805EA54'
                )
            for raw_city_id in range(len(city_table) // 0x5C):
                current = int.from_bytes(
                    city_table[
                        raw_city_id * 0x5C + 0x02:
                        raw_city_id * 0x5C + 0x04
                    ],
                    'little',
                )
                seen: set[int] = set()
                while current != 0xFFFF:
                    if not 1 <= current <= 400 or current in seen:
                        raise ValueError(
                            f'{label} city {raw_city_id} owned chain is invalid at '
                            f'officer {current}'
                        )
                    if current == officer_id:
                        raise ValueError(
                            f'{label} marked officer {officer_id} remains in city '
                            f'{raw_city_id} before 0x0805EA54'
                        )
                    seen.add(current)
                    next_start = (current - 1) * 0x14
                    current = int.from_bytes(
                        runtime_a_table[next_start:next_start + 2],
                        'little',
                    )

    checked_city_owner(current_city_id)
    adjacent_ids: list[int] = []
    for raw_city_id in list(getattr(current_city, 'connected_cities', ()) or ()):
        cid = int(raw_city_id)
        if cid == 0xFF:
            continue
        if not 0 <= cid <= 0xFE:
            raise ValueError(f'0x080AC36C invalid adjacent city id: {cid}')
        if cid in adjacent_ids:
            raise ValueError(f'0x080AC36C duplicate adjacent city id: {cid}')
        adjacent_ids.append(cid)
    if len(adjacent_ids) > 6:
        raise ValueError(
            f'0x0805815C 7-byte city list permits at most six cities plus sentinel, got {len(adjacent_ids)}'
        )

    city_scan: list[dict[str, Any]] = []
    valid_retreat_rows: list[dict[str, Any]] = []
    for cid in adjacent_ids:
        _city, owner = checked_city_owner(cid)
        row = {
            'city_id': int(cid),
            'owner_force_080a8960': int(owner),
            'actor_owner_force_08006f48': int(actor_owner),
            'neutral_080aa7c8': bool(owner == 0xFF),
            'same_owner': bool(owner == actor_owner),
        }
        city_scan.append(row)
        if owner == 0xFF or owner == actor_owner:
            valid_retreat_rows.append(row)
    city_list_raw = bytes(adjacent_ids + [0xFF] * (7 - len(adjacent_ids)))

    special_gate = _battle_ai_current_officer_gate_0805c5dc(state, battle, actor)
    delegated_gate: dict[str, Any] = {}
    no_city_call_site = 0x08057CB8
    no_city_branch = 'generic_candidate_count_zero_08057cb8'
    if bool(special_gate.get('value', False)):
        delegated_gate = _battle_ai_linked_root_delegated_0805be20(
            state,
            battle,
            actor,
            actor_unit,
        )
        if not bool(delegated_gate.get('value', False)):
            no_city_call_site = 0x08057CD2
            no_city_branch = 'human_nondelegated_candidate_count_zero_08057cd2'

    bit20_loop: dict[str, Any] = {}
    manual_control: dict[str, Any] = {}
    manual_selected_city_id: int | None = None
    manual_selected_city_row: dict[str, Any] = {}
    manual_pursuit_score: dict[str, Any] = {}
    manual_pursuit_scan: dict[str, Any] = {}
    manual_scan_ids: tuple[int, int, int] = (0xFFFF, 0xFFFF, 0xFFFF)
    manual_scan_marks: tuple[int, int, int] = (0, 0, 0)
    manual_rng_seed_before: int | None = None
    manual_rng_seed_after: int | None = None
    manual_candidate_marked = False
    manual_root_promotes_successor_0805dbfc = False
    manual_next_root_preflights: list[dict[str, Any]] = []
    if bit20_nonzero:
        source_head = int.from_bytes(
            current_city_work[battle_class * 2:battle_class * 2 + 2],
            'little',
        )
        source_next = int.from_bytes(actor_runtime_b[0x0C:0x0E], 'little')
        manual_nondelegated = bool(special_gate.get('value', False)) and not bool(
            delegated_gate.get('value', False)
        )
        if source_head != actor_id:
            raise ValueError(
                '0x0805815C closed bit 0x20 branches require actor as the '
                f'mode-{battle_class} head: head={source_head}, actor={actor_id}'
            )
        if manual_nondelegated:
            lane_raw = int(actor_runtime_a[0x09])
            lane_projected = _battle_ai_officer_lane_08006dc8(actor)
            if lane_projected != lane_raw:
                raise ValueError(
                    f'0x08006DC8 officer {actor_id} lane mirror mismatch: '
                    f'raw={lane_raw} projected={lane_projected}'
                )
            candidate_rows = tuple(
                {
                    **row,
                    'tag': (
                        0x0A if int(row['same_owner']) and int(row['city_id']) == lane_raw
                        else 0x0D if int(row['same_owner'])
                        else 0x0F
                    ),
                }
                for row in valid_retreat_rows
            )
            if manual_preselector_result_080bf948 is None:
                raise ValueError(
                    '0x08057D54 manual branch requires explicit '
                    'manual_preselector_result_080bf948'
                )
            preselector_result = int(manual_preselector_result_080bf948)
            if not 0 <= preselector_result <= 0xFF:
                raise ValueError('0x080BF948 result must be an unsigned byte')
            manual_control = {
                'preselector_addr': GBA_BATTLE_PLAYER_RETREAT_PRESELECTOR_ADDR,
                'preselector_call_site': 0x08058240,
                'head_0803fe9c': int(source_head),
                'candidate_ids': tuple(int(row['city_id']) for row in candidate_rows),
                'candidate_tags': tuple(int(row['tag']) for row in candidate_rows),
                'menu_addr': 0x080BF948,
                'menu_stack_args': (4, 1),
                'menu_return_u8': int(preselector_result),
                'preselector_return_value': 0 if preselector_result == 0xFF else 1,
            }
            if preselector_result == 0xFF and manual_city_selector_result_080bf7d8 is not None:
                raise ValueError(
                    '0x08057D54 cancel branch cannot include a 0x080BF7D8 result'
                )
            if preselector_result != 0xFF:
                if not candidate_rows:
                    raise ValueError(
                        '0x08057AA8 manual candidate-count-zero group exit '
                        'is outside this cancellation boundary'
                    )
                if manual_city_selector_result_080bf7d8 is None:
                    raise ValueError(
                        '0x08057AA8 manual branch requires explicit '
                        'manual_city_selector_result_080bf7d8'
                    )
                city_selector_result = int(manual_city_selector_result_080bf7d8)
                if not 0 <= city_selector_result <= 0xFF:
                    raise ValueError('0x080BF7D8 result must be an unsigned byte')
                manual_control.update({
                    'unit_loop_addr': GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR,
                    'unit_loop_call_site': 0x08058274,
                    'unit_loop_initial_flag_u16': 1,
                    'selector_addr': GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR,
                    'selector_call_site': 0x080580EE,
                    'selector_r3': 0,
                    'selector_menu_addr': 0x080BF7D8,
                    'selector_menu_stack_args': (4, 0),
                    'selector_menu_return_u8': int(city_selector_result),
                    'selector_return_value': 0 if city_selector_result == 0xFF else 1,
                })
                if city_selector_result != 0xFF:
                    selected_rows = tuple(
                        row for row in candidate_rows
                        if int(row['city_id']) == int(city_selector_result)
                    )
                    if len(selected_rows) != 1:
                        raise ValueError(
                            f'0x080BF7D8 selected non-candidate city {city_selector_result}'
                        )
                    manual_selected_city_row = dict(selected_rows[0])
                    selected_same_owner = bool(
                        manual_selected_city_row.get('same_owner', False)
                    )
                    selected_neutral = bool(
                        manual_selected_city_row.get('neutral_080aa7c8', False)
                    )
                    if not selected_same_owner and not selected_neutral:
                        raise ValueError(
                            '0x08057AA8 selected city is neither same-owner nor neutral'
                    )
                    if selected_neutral:
                        selected_city_owner = int(
                            manual_selected_city_row['owner_force_080a8960']
                        )
                        selected_city_start = int(city_selector_result) * 0x5C
                        selected_city_head = int.from_bytes(
                            city_table[selected_city_start + 0x02:selected_city_start + 0x04],
                            'little',
                        )
                        if (
                            int(manual_selected_city_row.get('tag', -1)) != 0x0F
                            or selected_city_owner != 0xFF
                            or selected_city_head != 0xFFFF
                        ):
                            raise ValueError(
                                '0x08009924 neutral selected-city boundary requires '
                                'tag 0x0F, owner 0xFF and empty head 0xFFFF, got tag='
                                f'{int(manual_selected_city_row.get("tag", -1)):#04x}, '
                                f'owner={selected_city_owner:#04x}, '
                                f'head={selected_city_head:#06x}'
                            )
                    linked_ids: list[int] = []
                    linked_seen: set[int] = set()
                    linked_current = int(actor_id)
                    while linked_current != 0xFFFF:
                        if linked_current in linked_seen:
                            raise ValueError(
                                f'0x0805746C linked-next cycle at officer {linked_current}'
                            )
                        if len(linked_ids) >= 3:
                            raise ValueError(
                                '0x0805746C native id/mark arrays hold exactly three entries; '
                                f'linked chain continues with officer {linked_current}'
                            )
                        linked_seen.add(linked_current)
                        linked_officer = _get_officer(state, linked_current)
                        if linked_officer is None:
                            raise ValueError(
                                f'0x0805746C linked officer {linked_current} is not materialized'
                            )
                        linked_b_start = (linked_current - 1) * 0x1C
                        linked_b_raw = bytes(
                            runtime_b_table[linked_b_start:linked_b_start + 0x1C]
                        )
                        if bytes(
                            getattr(linked_officer, 'gba_runtime_b_raw_record', b'') or b''
                        ) != linked_b_raw:
                            raise ValueError(
                                f'0x0805746C officer {linked_current} runtime-B '
                                'record/table mirrors diverged'
                            )
                        linked_a_start = (linked_current - 1) * 0x14
                        linked_a_raw = bytes(
                            runtime_a_table[linked_a_start:linked_a_start + 0x14]
                        )
                        if bytes(
                            getattr(linked_officer, 'gba_runtime_a_raw_record', b'') or b''
                        ) != linked_a_raw:
                            raise ValueError(
                                f'0x0805746C officer {linked_current} runtime-A '
                                'record/table mirrors diverged'
                            )
                        linked_root = int.from_bytes(linked_b_raw[0x10:0x12], 'little')
                        if linked_root != actor_id:
                            raise ValueError(
                                f'0x0805746C officer {linked_current} linked root '
                                f'{linked_root}, expected {actor_id}'
                            )
                        if linked_current != actor_id and _find_unit(battle, linked_current) is not None:
                            raise ValueError(
                                f'0x0805746C linked member {linked_current} must not be a '
                                'separate visible BattleUnit'
                            )
                        if _battle_ai_officer_owner_force_08006f48(linked_officer) != actor_owner:
                            raise ValueError(
                                f'0x0805746C linked member {linked_current} owner differs from root'
                            )
                        linked_ids.append(linked_current)
                        linked_current = int.from_bytes(linked_b_raw[0x0E:0x10], 'little')
                    projected_members = tuple(
                        int(value)
                        for value in tuple(
                            getattr(actor_unit, 'linked_member_officer_ids', ()) or ()
                        )
                    )
                    if projected_members != tuple(linked_ids[1:]):
                        raise ValueError(
                            '0x0805746C visible linked-member mirror mismatch: '
                            f'{projected_members} != {tuple(linked_ids[1:])}'
                        )
                    side = _battle_ai_side_from_mode_0803ff80(battle_class)
                    support_modes = tuple(
                        mode for mode in range(6)
                        if mode not in (0, 3)
                        and _battle_ai_side_from_mode_0803ff80(mode) == side
                    )
                    support_heads = tuple(
                        (
                            int(mode),
                            int.from_bytes(
                                current_city_work[mode * 2:mode * 2 + 2],
                                'little',
                            ),
                        )
                        for mode in support_modes
                    )
                    manual_rng_seed_before = int(rng.get_seed32())
                    try:
                        manual_pursuit_scan = _battle_ai_retreat_pursuit_scan_0805746c(
                            state,
                            battle,
                            actor,
                            actor_unit,
                            int(city_selector_result),
                            0,
                            apply_post_effects=False,
                        )
                        manual_rng_seed_after = int(rng.get_seed32())
                    finally:
                        rng.set_seed32(int(manual_rng_seed_before))
                    manual_scan_ids = tuple(
                        int(value)
                        for value in tuple(
                            manual_pursuit_scan.get('linked_scan_ids_max_3', ()) or ()
                        )
                    )  # type: ignore[assignment]
                    manual_scan_marks = tuple(
                        int(value)
                        for value in tuple(
                            manual_pursuit_scan.get('linked_scan_marks', ()) or ()
                        )
                    )  # type: ignore[assignment]
                    if manual_scan_ids != tuple(linked_ids) + (0xFFFF,) * (3 - len(linked_ids)):
                        raise RuntimeError(
                            f'0x0805746C scan ids diverged from preflight chain: {manual_scan_ids}'
                        )
                    if len(manual_scan_marks) != 3 or any(value not in (0, 1) for value in manual_scan_marks):
                        raise RuntimeError(
                            f'0x0805746C produced invalid mark table {manual_scan_marks}'
                        )
                    require_marked_strategic_removal(
                        manual_scan_ids,
                        manual_scan_marks,
                        '0x0805746C first-root preflight',
                    )
                    scan_trace = tuple(manual_pursuit_scan.get('scan_trace', ()) or ())
                    manual_pursuit_score = dict(scan_trace[0]) if scan_trace else {}
                    manual_candidate_marked = bool(manual_scan_marks[0])
                    if source_next != 0xFFFF and not manual_candidate_marked:
                        successor_start = (source_next - 1) * 0x1C
                        successor_raw = bytes(
                            runtime_b_table[
                                successor_start:successor_start + 0x1C
                            ]
                        )
                        successor_next = int.from_bytes(
                            successor_raw[0x0C:0x0E],
                            'little',
                        )
                        manual_root_promotes_successor_0805dbfc = bool(
                            tuple(linked_ids) == (actor_id,)
                            and manual_scan_marks == (0, 0, 0)
                            and successor_next == 0xFFFF
                            and not _battle_ai_is_force_head_officer_08009040(
                                state,
                                actor,
                            )
                        )
                        if not manual_root_promotes_successor_0805dbfc:
                            raise ValueError(
                                '0x08058064 first-root mark-0 requires the proved '
                                '0x0805DBFC exactly-one-successor ordinary-root branch'
                            )

                    city_list_mapping = {
                        'builder_addr': GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR,
                        'selector': 0x80,
                        'current_city_id': int(current_city_id),
                        'scan_city_ids': tuple(adjacent_ids),
                        'raw_7_bytes': bytes(city_list_raw),
                    }
                    if source_next != 0xFFFF:
                        if manual_rng_seed_after is None or manual_rng_seed_before is None:
                            raise RuntimeError('0x08058064 successor preflight lacks initial RNG state')
                        mode_seen = {int(actor_id)}
                        mode_current = int(source_next)
                        seed_cursor = int(manual_rng_seed_after)
                        try:
                            while mode_current != 0xFFFF:
                                if not 1 <= mode_current <= 400:
                                    raise ValueError(
                                        f'0x08058064 mode-next officer is out of range: {mode_current}'
                                    )
                                if mode_current in mode_seen:
                                    raise ValueError(
                                        f'0x08058064 mode-next cycle at officer {mode_current}'
                                    )
                                mode_seen.add(mode_current)
                                next_actor = _get_officer(state, mode_current)
                                next_unit = _find_unit(battle, mode_current)
                                if next_actor is None or next_unit is None:
                                    raise ValueError(
                                        f'0x08058064 successor root {mode_current} is not a visible officer/unit'
                                    )
                                next_b_start = (mode_current - 1) * 0x1C
                                next_b_raw = bytes(
                                    runtime_b_table[next_b_start:next_b_start + 0x1C]
                                )
                                if bytes(
                                    getattr(next_actor, 'gba_runtime_b_raw_record', b'') or b''
                                ) != next_b_raw:
                                    raise ValueError(
                                        f'0x08058064 successor {mode_current} runtime-B '
                                        'record/table mirrors diverged'
                                    )
                                next_a_start = (mode_current - 1) * 0x14
                                next_a_raw = bytes(
                                    runtime_a_table[next_a_start:next_a_start + 0x14]
                                )
                                if bytes(
                                    getattr(next_actor, 'gba_runtime_a_raw_record', b'') or b''
                                ) != next_a_raw:
                                    raise ValueError(
                                        f'0x08058064 successor {mode_current} runtime-A '
                                        'record/table mirrors diverged'
                                    )
                                next_class = ((int.from_bytes(
                                    next_b_raw[0x1A:0x1C], 'little'
                                ) >> 8) & 0x07) - 1
                                if (
                                    next_class != battle_class
                                    or _battle_ai_battle_class_0805bc24(next_actor, next_unit)
                                    != battle_class
                                ):
                                    raise ValueError(
                                        f'0x08058064 successor {mode_current} class is not '
                                        f'mode {battle_class}'
                                    )
                                if int.from_bytes(next_b_raw[0x10:0x12], 'little') != mode_current:
                                    raise ValueError(
                                        f'0x08058064 successor {mode_current} is not self-rooted'
                                    )
                                next_owner = int(next_a_raw[0x0A]) & 0xFF
                                projected_next_owner = (
                                    _battle_ai_officer_owner_force_08006f48(next_actor)
                                )
                                if next_owner != projected_next_owner:
                                    raise ValueError(
                                        f'0x08006F48 successor {mode_current} owner mirror '
                                        f'mismatch: raw={next_owner}, '
                                        f'projected={projected_next_owner}'
                                    )
                                if next_owner == 0xFF:
                                    raise ValueError(
                                        f'0x08058064 successor {mode_current} is unowned'
                                    )
                                projected_mode_next = _battle_ai_mode_next_0805a890(
                                    next_actor,
                                    next_unit,
                                )
                                raw_mode_next = int.from_bytes(
                                    next_b_raw[0x0C:0x0E], 'little'
                                )
                                if projected_mode_next != raw_mode_next:
                                    raise ValueError(
                                        f'0x0805A890 successor {mode_current} mode-next mirror '
                                        f'mismatch: raw={raw_mode_next}, projected={projected_mode_next}'
                                    )

                                next_linked_ids: list[int] = []
                                next_linked_seen: set[int] = set()
                                next_linked_current = int(mode_current)
                                while next_linked_current != 0xFFFF:
                                    if next_linked_current in next_linked_seen:
                                        raise ValueError(
                                            '0x0805746C successor linked-next cycle at officer '
                                            f'{next_linked_current}'
                                        )
                                    if len(next_linked_ids) >= 3:
                                        raise ValueError(
                                            '0x0805746C native id/mark arrays hold exactly '
                                            'three entries for every successor root'
                                        )
                                    next_linked_seen.add(next_linked_current)
                                    linked_officer = _get_officer(state, next_linked_current)
                                    if linked_officer is None:
                                        raise ValueError(
                                            '0x0805746C successor linked officer is not '
                                            f'materialized: {next_linked_current}'
                                        )
                                    linked_b_start = (next_linked_current - 1) * 0x1C
                                    linked_b_raw = bytes(
                                        runtime_b_table[linked_b_start:linked_b_start + 0x1C]
                                    )
                                    if bytes(
                                        getattr(linked_officer, 'gba_runtime_b_raw_record', b'')
                                        or b''
                                    ) != linked_b_raw:
                                        raise ValueError(
                                            f'0x0805746C successor linked officer '
                                            f'{next_linked_current} runtime-B mirrors diverged'
                                        )
                                    linked_a_start = (next_linked_current - 1) * 0x14
                                    linked_a_raw = bytes(
                                        runtime_a_table[linked_a_start:linked_a_start + 0x14]
                                    )
                                    if bytes(
                                        getattr(linked_officer, 'gba_runtime_a_raw_record', b'')
                                        or b''
                                    ) != linked_a_raw:
                                        raise ValueError(
                                            f'0x0805746C successor linked officer '
                                            f'{next_linked_current} runtime-A mirrors diverged'
                                        )
                                    if int.from_bytes(
                                        linked_b_raw[0x10:0x12], 'little'
                                    ) != mode_current:
                                        raise ValueError(
                                            f'0x0805746C successor linked officer '
                                            f'{next_linked_current} root mismatch'
                                        )
                                    if (
                                        next_linked_current != mode_current
                                        and _find_unit(battle, next_linked_current) is not None
                                    ):
                                        raise ValueError(
                                            f'0x0805746C successor member {next_linked_current} '
                                            'must not be a separate visible BattleUnit'
                                        )
                                    if (
                                        int(linked_a_raw[0x0A]) & 0xFF
                                    ) != next_owner or _battle_ai_officer_owner_force_08006f48(
                                        linked_officer
                                    ) != next_owner:
                                        raise ValueError(
                                            f'0x0805746C successor member {next_linked_current} '
                                            'owner differs from root'
                                        )
                                    next_linked_ids.append(next_linked_current)
                                    next_linked_current = int.from_bytes(
                                        linked_b_raw[0x0E:0x10], 'little'
                                    )
                                projected_members = tuple(
                                    int(value)
                                    for value in tuple(
                                        getattr(next_unit, 'linked_member_officer_ids', ()) or ()
                                    )
                                )
                                if projected_members != tuple(next_linked_ids[1:]):
                                    raise ValueError(
                                        f'0x0805746C successor root {mode_current} linked-member '
                                        'mirror mismatch'
                                    )

                                selector = _battle_ai_retreat_city_candidates_08057aa8_from_list(
                                    state,
                                    battle,
                                    next_actor,
                                    city_list_mapping,
                                )
                                selected_id = int(selector.get('selected_city_id', 0xFF)) & 0xFF
                                if selected_id == 0xFF:
                                    next_force_head = (
                                        _battle_ai_is_force_head_officer_08009040(
                                            state,
                                            next_actor,
                                        )
                                    )
                                    nonterminal_no_city_unlink = False
                                    if raw_mode_next != 0xFFFF:
                                        later_start = (raw_mode_next - 1) * 0x1C
                                        later_raw = bytes(
                                            runtime_b_table[
                                                later_start:later_start + 0x1C
                                            ]
                                        )
                                        later_next = int.from_bytes(
                                            later_raw[0x0C:0x0E],
                                            'little',
                                        )
                                        nonterminal_no_city_unlink = bool(
                                            later_next == 0xFFFF
                                            and not next_force_head
                                        )
                                        if not nonterminal_no_city_unlink:
                                            raise ValueError(
                                                f'0x08058064 successor root {mode_current} '
                                                'no-city branch requires the proved ordinary '
                                                '0x0805AA40 exactly-one-later-root unlink '
                                                'boundary'
                                            )
                                    next_special_gate = (
                                        _battle_ai_current_officer_gate_0805c5dc(
                                            state,
                                            battle,
                                            next_actor,
                                        )
                                    )
                                    next_delegated_gate: dict[str, Any] = {}
                                    next_no_city_call_site = 0x08057CB8
                                    if bool(next_special_gate.get('value', False)):
                                        next_delegated_gate = (
                                            _battle_ai_linked_root_delegated_0805be20(
                                                state,
                                                battle,
                                                next_actor,
                                                next_unit,
                                            )
                                        )
                                        if not bool(
                                            next_delegated_gate.get('value', False)
                                        ):
                                            next_no_city_call_site = 0x08057CD2
                                    manual_next_root_preflights.append({
                                        'officer_id': int(mode_current),
                                        'unit': next_unit,
                                        'owner_force_08006f48': int(next_owner),
                                        'same_owner_as_first_root': bool(
                                            next_owner == actor_owner
                                        ),
                                        'selected_city_id': 0xFF,
                                        'selector_08057aa8': dict(selector),
                                        'selector_r3': 1,
                                        'no_city_call_site': int(
                                            next_no_city_call_site
                                        ),
                                        'current_officer_gate_0805c5dc': dict(
                                            next_special_gate
                                        ),
                                        'delegated_gate_0805be20': dict(
                                            next_delegated_gate
                                        ),
                                        'mode_next_raw_before_apply': int(
                                            raw_mode_next
                                        ),
                                        'linked_root_ids': tuple(next_linked_ids),
                                        'rng_seed_before': int(seed_cursor),
                                        'rng_seed_after': int(seed_cursor),
                                        'ordinary_no_city_08057a20': True,
                                        'terminal_no_city_08057a20': bool(
                                            raw_mode_next == 0xFFFF
                                        ),
                                        'nonterminal_no_city_ordinary_unlink_0805aa40': bool(
                                            nonterminal_no_city_unlink
                                        ),
                                        'force_head_08009040': bool(next_force_head),
                                    })
                                    mode_current = int(raw_mode_next)
                                    continue
                                if next_owner != actor_owner:
                                    raise ValueError(
                                        f'0x08058064 successor root {mode_current} with '
                                        'different owner selected a city; cross-owner city '
                                        'apply remains outside this boundary'
                                    )
                                selected_next_city, selected_next_owner = checked_city_owner(
                                    selected_id
                                )
                                if selected_next_owner != next_owner:
                                    raise ValueError(
                                        f'0x08058064 successor root {mode_current} selected '
                                        'a non-owned or neutral city; mutable ownership path '
                                        'remains outside this boundary'
                                    )
                                picker = dict(selector.get('auto_picker_08057944', {}) or {})
                                picker_reason = str(picker.get('reason', ''))
                                if picker_reason == 'max_080a8724_metric_last_tie':
                                    if raw_mode_next != 0xFFFF:
                                        raise ValueError(
                                            f'0x08058064 successor root {mode_current} uses '
                                            'live metric target choice before a later same-mode '
                                            'root; non-terminal dynamic metric planning remains open'
                                        )
                                    manual_next_root_preflights.append({
                                        'officer_id': int(mode_current),
                                        'unit': next_unit,
                                        'owner_force_08006f48': int(next_owner),
                                        'same_owner_as_first_root': True,
                                        'selected_city_id': int(selected_id),
                                        'selected_city_owner_080a8960': int(
                                            selected_next_owner
                                        ),
                                        'selector_08057aa8': dict(selector),
                                        'selector_r3': 1,
                                        'mode_next_raw_before_apply': int(
                                            raw_mode_next
                                        ),
                                        'linked_root_ids': tuple(next_linked_ids),
                                        'dynamic_metric_selector_08057944': True,
                                        'terminal_no_city_08057a20': False,
                                        'selected_city_object_preflight_only': int(
                                            getattr(
                                                selected_next_city,
                                                'id',
                                                selected_id,
                                            )
                                        ),
                                    })
                                    mode_current = int(raw_mode_next)
                                    continue
                                if picker_reason not in ('single_candidate', 'first_tag_0x0a'):
                                    raise ValueError(
                                        f'0x08058064 successor root {mode_current} uses mutable '
                                        f'metric target choice {picker_reason!r}'
                                    )

                                rng.set_seed32(seed_cursor)
                                scan = _battle_ai_retreat_pursuit_scan_0805746c(
                                    state,
                                    battle,
                                    next_actor,
                                    next_unit,
                                    selected_id,
                                    1,
                                    apply_post_effects=False,
                                )
                                seed_after = int(rng.get_seed32())
                                scan_ids = tuple(
                                    int(value)
                                    for value in tuple(
                                        scan.get('linked_scan_ids_max_3', ()) or ()
                                    )
                                )
                                scan_marks = tuple(
                                    int(value)
                                    for value in tuple(
                                        scan.get('linked_scan_marks', ()) or ()
                                    )
                                )
                                expected_ids = tuple(next_linked_ids) + (0xFFFF,) * (
                                    3 - len(next_linked_ids)
                                )
                                if scan_ids != expected_ids:
                                    raise RuntimeError(
                                        f'0x0805746C successor scan ids diverged: {scan_ids}'
                                    )
                                if (
                                    len(scan_marks) != 3
                                    or any(value not in (0, 1) for value in scan_marks)
                                ):
                                    raise RuntimeError(
                                        f'0x0805746C successor root {mode_current} produced '
                                        f'invalid mark table {scan_marks}'
                                    )
                                terminal_ordinary_mark0 = bool(
                                    scan_marks == (0, 0, 0)
                                    and raw_mode_next == 0xFFFF
                                    and tuple(next_linked_ids) == (mode_current,)
                                    and not _battle_ai_is_force_head_officer_08009040(
                                        state,
                                        next_actor,
                                    )
                                )
                                nonterminal_ordinary_mark0 = False
                                if (
                                    scan_marks == (0, 0, 0)
                                    and raw_mode_next != 0xFFFF
                                    and tuple(next_linked_ids) == (mode_current,)
                                    and not _battle_ai_is_force_head_officer_08009040(
                                        state,
                                        next_actor,
                                    )
                                ):
                                    later_start = (raw_mode_next - 1) * 0x1C
                                    later_raw = bytes(
                                        runtime_b_table[
                                            later_start:later_start + 0x1C
                                        ]
                                    )
                                    nonterminal_ordinary_mark0 = bool(
                                        int.from_bytes(
                                            later_raw[0x0C:0x0E],
                                            'little',
                                        ) == 0xFFFF
                                    )
                                if (
                                    scan_marks[0] != 1
                                    and not terminal_ordinary_mark0
                                    and not nonterminal_ordinary_mark0
                                ):
                                    raise ValueError(
                                        f'0x08058064 successor root {mode_current} mark table '
                                        f'{scan_marks} reaches an unclosed multi-successor '
                                        'or linked ordinary-root branch'
                                    )
                                require_marked_strategic_removal(
                                    scan_ids,
                                    scan_marks,
                                    f'0x0805746C successor root {mode_current} preflight',
                                )
                                manual_next_root_preflights.append({
                                    'officer_id': int(mode_current),
                                    'unit': next_unit,
                                    'owner_force_08006f48': int(next_owner),
                                    'same_owner_as_first_root': True,
                                    'selected_city_id': int(selected_id),
                                    'selected_city_owner_080a8960': int(selected_next_owner),
                                    'selector_08057aa8': dict(selector),
                                    'selector_r3': 1,
                                    'mode_next_raw_before_apply': int(raw_mode_next),
                                    'linked_scan_ids': tuple(scan_ids),
                                    'linked_scan_marks': tuple(scan_marks),
                                    'pursuit_scan': dict(scan),
                                    'rng_seed_before': int(seed_cursor),
                                    'rng_seed_after': int(seed_after),
                                    'terminal_ordinary_root_mark0': bool(
                                        terminal_ordinary_mark0
                                    ),
                                    'nonterminal_ordinary_root_mark0_0805aa40': bool(
                                        nonterminal_ordinary_mark0
                                    ),
                                    'terminal_no_city_08057a20': False,
                                    'selected_city_object_preflight_only': int(
                                        getattr(selected_next_city, 'id', selected_id)
                                    ),
                                })
                                seed_cursor = int(seed_after)
                                mode_current = int(raw_mode_next)
                        finally:
                            rng.set_seed32(int(manual_rng_seed_before))
                    manual_selected_city_id = int(city_selector_result)
                    manual_control.update({
                        'selected_city_id': int(manual_selected_city_id),
                        'selected_city_owner_080a8960': int(
                            manual_selected_city_row['owner_force_080a8960']
                        ),
                        'action_readiness_getter_addr': 0x0805B044,
                        'action_end_apply_addr': 0x0805C194,
                        'retreat_city_apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
                        'retreat_city_apply_args': (
                            int(actor_id),
                            int(manual_selected_city_id),
                            0,
                        ),
                    })
                    bit20_loop = {
                        'entry_addr': GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR,
                        'entry_call_site': 0x08058274,
                        'initial_flag_u16': 1,
                        'mode_0805bd18': int(side),
                        'battle_class_0805bc24': int(battle_class),
                        'initial_head_0803fe9c': int(source_head),
                        'initial_mode_next_0805a890': int(source_next),
                        'selector_r3_first': 0,
                        'same_side_support_runner_addr': GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR,
                        'support_mode_heads_before': tuple(support_heads),
                        'support_rings_empty': not any(
                            head != 0xFFFF for _mode, head in support_heads
                        ),
                        'successor_root_preflight_count': len(
                            manual_next_root_preflights
                        ),
                    }
        else:
            if (
                manual_preselector_result_080bf948 is not None
                or manual_city_selector_result_080bf7d8 is not None
            ):
                raise ValueError(
                    '0x0805815C automatic/delegated branch cannot include manual UI results'
                )
            if valid_retreat_rows:
                raise ValueError(
                    f'0x08057AA8 city {int(valid_retreat_rows[0]["city_id"])} is a '
                    'valid retreat candidate; selected-city apply is outside this boundary'
                )
            if source_next != 0xFFFF:
                raise ValueError(
                    '0x08058064 closed bit 0x20 branch requires actor as the only '
                    f'mode-{battle_class} root: next={source_next}'
                )
            side = _battle_ai_side_from_mode_0803ff80(battle_class)
            support_modes = tuple(
                mode for mode in range(6)
                if mode not in (0, 3) and _battle_ai_side_from_mode_0803ff80(mode) == side
            )
            support_heads = tuple(
                (
                    int(mode),
                    int.from_bytes(current_city_work[mode * 2:mode * 2 + 2], 'little'),
                )
                for mode in support_modes
            )
            bit20_loop = {
                'entry_addr': GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR,
                'entry_call_site': 0x08058274,
                'initial_flag_u16': 0,
                'mode_0805bd18': int(side),
                'battle_class_0805bc24': int(battle_class),
                'initial_head_0803fe9c': int(source_head),
                'initial_mode_next_0805a890': int(source_next),
                'selector_r3_first': 1,
                'same_side_support_runner_addr': GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR,
                'support_mode_heads_before': tuple(support_heads),
                'support_rings_empty': not any(
                    head != 0xFFFF for _mode, head in support_heads
                ),
            }
    else:
        if (
            manual_preselector_result_080bf948 is not None
            or manual_city_selector_result_080bf7d8 is not None
        ):
            raise ValueError('0x0805815C bit 0x20 clear branch cannot include manual UI results')
        if valid_retreat_rows:
            raise ValueError(
                f'0x08057AA8 city {int(valid_retreat_rows[0]["city_id"])} is a valid '
                'retreat candidate; selected-city apply is outside this boundary'
            )

    prompt_cache_writes = () if prompt_ready else (
        {
            'addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_ADDR,
            'width': 4,
            'value': 0x080E1FE0,
            'source': '*(u32*)0x081E4A68',
        },
        {
            'addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_ADDR + 4,
            'width': 4,
            'value': 0x080E1FB0,
            'source': 'literal@0x0805825C',
        },
        {
            'addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_READY_ADDR,
            'width': 4,
            'value': 1,
            'source': '0x0805817E..0x08058182',
        },
    )

    def record_player_retreat_trace(value: Mapping[str, Any]) -> dict[str, Any]:
        stored = dict(value)
        battle.last_player_unit_no_city_exit = dict(stored)
        history = list(getattr(battle, 'player_unit_no_city_exit_history', []) or [])
        history.append(dict(stored))
        battle.player_unit_no_city_exit_history = history[-32:]
        return stored

    if manual_control and manual_selected_city_id is None:
        preselector_cancel = int(manual_control['preselector_return_value']) == 0
        selector_trace: dict[str, Any] = {
            'addr': GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR,
            'called': not preselector_cancel,
        }
        if not preselector_cancel:
            selector_trace.update({
                'call_site': 0x080580EE,
                'args': (
                    int(actor_id),
                    'stack+0x04',
                    GBA_BATTLE_PLAYER_UNIT_RETREAT_TEXT_BUFFER_ADDR,
                    0,
                ),
                'city_list_raw': city_list_raw,
                'candidate_count': len(valid_retreat_rows),
                'candidate_ids': tuple(int(value) for value in manual_control['candidate_ids']),
                'candidate_tags': tuple(int(value) for value in manual_control['candidate_tags']),
                'special_gate_0805c5dc': dict(special_gate),
                'delegated_gate_0805be20': dict(delegated_gate),
                'menu_addr': 0x080BF7D8,
                'menu_stack_args': (4, 0),
                'menu_return_u8': 0xFF,
                'return_value': 0,
                'selected_city_id': 0xFF,
                'apply_0805b044_0805c194_0805746c_called': False,
            })
        manual_trace = {
            'ok': True,
            'applied': False,
            'player_retreat_handler_addr': GBA_BATTLE_PLAYER_RETREAT_HANDLER_ADDR,
            'player_retreat_call_site': 0x08058F1E,
            'entry_addr': GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR,
            'actor_officer_id': int(actor_id),
            'branch': (
                'bit20_manual_preselector_cancel_08058278'
                if preselector_cancel
                else 'bit20_manual_city_selector_cancel_080580fa'
            ),
            'outer_gate_08058ee8': {
                'current_city_work_plus_0x10': int(current_city_work[0x10]),
                'class_equals_test_addr': GBA_BATTLE_CLASS_EQUALS_TEST_ADDR,
                'class_equals_args': (int(actor_id), 0),
                'battle_class_0805bc24': int(battle_class),
                'class_equals_return': 0,
                'branch_call_site': 0x08058F1E,
            },
            'prompt_cache_0200fdc8': {
                'cache_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_ADDR,
                'ready_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_READY_ADDR,
                'initialized_before_0200fdd0': int(prompt_ready),
                'initialized_after_0200fdd0': 1,
                'prompt_table_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_TABLE_ADDR,
                'writes': tuple(prompt_cache_writes),
                'ui_scratch_writes_recorded_not_materialized': True,
            },
            'city_list_init_08056fc0': {
                'addr': GBA_BATTLE_RETREAT_CITY_LIST_CLEAR_ADDR,
                'args': ('stack+0x04', 7),
                'initial_fill': (0xFF,) * 7,
            },
            'city_list_builder_080ac36c': {
                'addr': GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR,
                'args': (0x80, int(current_city_id), 'stack+0x04'),
                'city_ids': tuple(adjacent_ids),
                'raw_7_bytes': city_list_raw,
            },
            'current_officer_bit20_0805bea8': {
                'addr': GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR,
                'flags1a_u16': int(flags1a),
                'mask': 0x20,
                'return_value': 1,
            },
            'manual_control_08057d54_08058064': dict(manual_control),
            'selector_08057aa8': dict(selector_trace),
            'native_0805815c_return': {
                'saved_lr_overwrites_r0': True,
                'semantic_return_value': None,
            },
            'native_08058ee8_return_value': 0,
            'gameplay_writes': {
                'runtime_a_changed_offsets': (),
                'runtime_b_changed_offsets': (),
                'current_city_work_changed_offsets': (),
                'current_battle_work_changed_offsets': (),
                'battle_global_02013500_changed_offsets': (),
                'route_work_changed': False,
                'rng_changed': False,
                'readiness_action_end_position_direction_target_hit_damage_contact_terrain': (),
            },
            'excluded_open_branches': (
                '0x08057AA8_selected_city_0805746C',
                '0x08058064_selector_return_1_loop',
                '0x08058064_nonempty_primary_or_support_ring',
                '0x0805815C_class_1_2_4_5',
                '0x08058E28',
            ),
        }
        return record_player_retreat_trace(manual_trace)

    parent_atomic_preflight: dict[str, Any] = {}
    parent_preflight_rng_seed_after: int | None = None
    if bit20_nonzero:
        parent_side = int(bit20_loop['mode_0805bd18'])
        parent_support_heads = tuple(
            (
                int(mode),
                int.from_bytes(
                    current_city_work[mode * 2:mode * 2 + 2],
                    'little',
                ),
            )
            for mode in range(6)
            if mode not in (0, 3)
            and _battle_ai_side_from_mode_0803ff80(mode) == parent_side
        )
        nonempty_parent_support = tuple(
            row for row in parent_support_heads if int(row[1]) != 0xFFFF
        )
        terminal_successor_mark0 = tuple(
            int(row.get('officer_id', -1))
            for row in manual_next_root_preflights
            if bool(row.get('terminal_ordinary_root_mark0', False))
        )
        nonterminal_successor_mark0 = tuple(
            int(row.get('officer_id', -1))
            for row in manual_next_root_preflights
            if bool(
                row.get(
                    'nonterminal_ordinary_root_mark0_0805aa40',
                    False,
                )
            )
        )
        terminal_successor_no_city = tuple(
            int(row.get('officer_id', -1))
            for row in manual_next_root_preflights
            if bool(row.get('terminal_no_city_08057a20', False))
        )
        nonterminal_successor_no_city = tuple(
            int(row.get('officer_id', -1))
            for row in manual_next_root_preflights
            if bool(
                row.get(
                    'nonterminal_no_city_ordinary_unlink_0805aa40',
                    False,
                )
            )
            and bool(row.get('ordinary_no_city_08057a20', False))
        )
        dynamic_successor_metric = tuple(
            int(row.get('officer_id', -1))
            for row in manual_next_root_preflights
            if bool(row.get('dynamic_metric_selector_08057944', False))
        )
        parent_preflight_reasons = tuple(
            reason
            for reason, present in (
                (
                    'first_root_mark0_promotes_single_successor_0805dbfc',
                    bool(manual_root_promotes_successor_0805dbfc),
                ),
                (
                    'nonempty_same_side_non_primary_support_ring',
                    bool(nonempty_parent_support),
                ),
                (
                    'terminal_same_mode_successor_mark0',
                    bool(terminal_successor_mark0),
                ),
                (
                    'nonterminal_mark0_ordinary_unlink_0805aa40',
                    bool(nonterminal_successor_mark0),
                ),
                (
                    'terminal_same_mode_successor_no_city',
                    bool(terminal_successor_no_city),
                ),
                (
                    'nonterminal_no_city_ordinary_unlink_0805aa40',
                    bool(nonterminal_successor_no_city),
                ),
                (
                    'terminal_same_mode_successor_dynamic_metric',
                    bool(dynamic_successor_metric),
                ),
            )
            if present
        )
        if parent_preflight_reasons and not bool(_atomic_preflight_done):
            parent_seed_before = int(rng.get_seed32())
            try:
                trial_state = copy.deepcopy(state)
                trial_battle = getattr(trial_state, 'battle', None)
                if trial_battle is None:
                    raise ValueError(
                        '0x08058064 copied GameState has no active BattleState'
                    )
                rng.set_seed32(parent_seed_before)
                trial_trace = gba_battle_player_unit_no_city_exit_0805815c(
                    trial_state,
                    trial_battle,
                    actor_id,
                    scene_active_0201ce48=int(scene_active_0201ce48),
                    scene_active_0201ce70=int(scene_active_0201ce70),
                    prompt_cache_initialized_0200fdd0=int(prompt_ready),
                    manual_preselector_result_080bf948=(
                        None
                        if manual_preselector_result_080bf948 is None
                        else int(manual_preselector_result_080bf948)
                    ),
                    manual_city_selector_result_080bf7d8=(
                        None
                        if manual_city_selector_result_080bf7d8 is None
                        else int(manual_city_selector_result_080bf7d8)
                    ),
                    _atomic_preflight_done=True,
                )
                parent_preflight_rng_seed_after = int(rng.get_seed32())
            finally:
                rng.set_seed32(parent_seed_before)
            parent_atomic_preflight = {
                'performed': True,
                'reasons': tuple(parent_preflight_reasons),
                'support_mode_heads_before': tuple(nonempty_parent_support),
                'terminal_successor_mark0_officer_ids': tuple(
                    terminal_successor_mark0
                ),
                'nonterminal_successor_mark0_officer_ids': tuple(
                    nonterminal_successor_mark0
                ),
                'first_root_mark0_promotes_single_successor_0805dbfc': bool(
                    manual_root_promotes_successor_0805dbfc
                ),
                'terminal_successor_no_city_officer_ids': tuple(
                    terminal_successor_no_city
                ),
                'nonterminal_successor_no_city_officer_ids': tuple(
                    nonterminal_successor_no_city
                ),
                'dynamic_successor_metric_officer_ids': tuple(
                    dynamic_successor_metric
                ),
                'rng_seed_before': int(parent_seed_before),
                'rng_seed_after_trial': int(parent_preflight_rng_seed_after),
                'trial_applied': bool(trial_trace.get('applied', False)),
                'trial_result_write_after': tuple(
                    dict(
                        trial_trace.get(
                            'result_state_write_0200f450_5_6',
                            {},
                        )
                        or {}
                    ).get('after', ())
                    or ()
                ),
            }

    child: dict[str, Any] = {}
    action_end_apply: dict[str, Any] = {}
    marked_settlement: dict[str, Any] = {}
    neutral_first_officer_finalize: dict[str, Any] = {}
    settlement_rows: list[dict[str, Any]] = []
    member_exit_rows: list[dict[str, Any]] = []
    ordinary_root_exit_rows: list[dict[str, Any]] = []
    writeback_rows: list[dict[str, Any]] = []
    pursuit_supply: dict[str, Any] = {}
    pursuit_damage: dict[str, Any] = {}
    pursuit_message: dict[str, Any] = {}
    next_root_applies: list[dict[str, Any]] = []
    fresh_head_reads: list[int] = []
    if manual_selected_city_id is not None:
        if manual_rng_seed_after is None or manual_rng_seed_before is None:
            raise RuntimeError('0x0805746C manual RNG replay was not materialized')
        readiness_before_apply = _battle_ai_linked_root_readiness_0805b044(
            state,
            battle,
            actor,
            actor_unit,
        )
        action_end_apply = _battle_ai_consume_linked_root_readiness_0805c194(
            state,
            battle,
            actor,
            actor_unit,
            readiness_before_apply,
        )
        rng.set_seed32(int(manual_rng_seed_after))
        if bool(manual_pursuit_scan.get('pursuit_marker', False)):
            pursuit_supply = _battle_ai_retreat_pursuit_supply_transfer_08057130(
                state,
                battle,
                actor,
                actor_unit,
                int(manual_selected_city_id),
            )
            pursuit_damage = _battle_ai_retreat_pursuit_damage_080571c8(
                state,
                battle,
                actor,
                actor_unit,
                int(manual_selected_city_id),
                int(manual_pursuit_scan.get('pressure_for_damage', 0) or 0),
            )
        selected_city = _get_city(state, int(manual_selected_city_id))
        if selected_city is None:
            raise ValueError(f'0x0805EA54 selected city {manual_selected_city_id} is not materialized')
        group_last_present = hasattr(battle, 'last_force_head_no_city_group_exit')
        group_last_before = getattr(battle, 'last_force_head_no_city_group_exit', None)
        group_history_before = list(
            getattr(battle, 'force_head_no_city_group_exit_history', []) or []
        )
        destination_mode = 0 if _battle_ai_side_from_mode_0803ff80(battle_class) == 1 else 3
        neutral_cached = bool(manual_selected_city_row.get('neutral_080aa7c8', False))
        for reverse_index, source_index in enumerate((2, 1, 0)):
            current_id = int(manual_scan_ids[source_index])
            if current_id == 0xFFFF:
                continue
            current_officer = _get_officer(state, current_id)
            current_unit = _find_unit(battle, current_id)
            if current_officer is None:
                raise RuntimeError(
                    f'0x080572A0 scan officer {current_id} disappeared before writeback'
                )
            mark = int(manual_scan_marks[source_index])
            row: dict[str, Any] = {
                'reverse_index': int(reverse_index),
                'source_index': int(source_index),
                'officer_id': int(current_id),
                'mark': int(mark),
            }
            if mark == 1:
                head_active_before = _battle_ai_head_active_0805bea8(
                    current_officer,
                    current_unit,
                )
                settlement = _battle_officer_strategic_settlement_0805ea54(
                    state,
                    battle,
                    current_officer,
                    selected_city,
                    scene_active_0201ce48=int(scene_active_0201ce48),
                    scene_active_0201ce70=int(scene_active_0201ce70),
                )
                settlement_rows.append(dict(settlement))
                row.update({
                    'apply_addr': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR,
                    'apply_args': (int(current_id), int(manual_selected_city_id)),
                    'head_active_0805bea8_before_0805ea54': bool(head_active_before),
                    'settlement_0805ea54': dict(settlement),
                })
                if current_id == actor_id:
                    marked_settlement = dict(settlement)
                if source_index == 0 and neutral_cached and head_active_before:
                    try:
                        from .strategic_ai import gba_city_first_officer_finalize_surface_0800947c
                    except Exception:  # pragma: no cover - standalone uploaded-file layout
                        from strategic_ai import gba_city_first_officer_finalize_surface_0800947c  # type: ignore
                    neutral_first_officer_finalize = dict(
                        gba_city_first_officer_finalize_surface_0800947c(
                            state,
                            int(manual_selected_city_id),
                            int(actor_id),
                        )
                    )
                    row['neutral_first_officer_finalize_0800947c'] = dict(
                        neutral_first_officer_finalize
                    )
            elif current_id == actor_id:
                if _battle_ai_is_force_head_officer_08009040(state, actor):
                    child = gba_battle_force_head_no_city_group_exit_08057a20(
                        state,
                        battle,
                        actor_id,
                        scene_active_0201ce48=int(scene_active_0201ce48),
                        scene_active_0201ce70=int(scene_active_0201ce70),
                    )
                    row.update({
                        'apply_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
                        'apply_args': (int(current_id), int(destination_mode), 0, 0),
                        'state_apply_08057a20': dict(child),
                    })
                else:
                    ordinary_root_exit = (
                        _battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                            state,
                            battle,
                            actor_id,
                            destination_mode,
                            scene_active_0201ce48=int(scene_active_0201ce48),
                            scene_active_0201ce70=int(scene_active_0201ce70),
                        )
                    )
                    ordinary_root_exit_rows.append(dict(ordinary_root_exit))
                    row.update({
                        'apply_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
                        'apply_args': (int(current_id), int(destination_mode), 0, 0),
                        'state_apply_0805e5ac_0805e618_0805dbfc': dict(
                            ordinary_root_exit
                        ),
                    })
            else:
                member_exit = _battle_linked_member_exit_apply_0805e788_r2_r3_zero(
                    state,
                    battle,
                    current_id,
                    destination_mode,
                    scene_active_0201ce70=int(scene_active_0201ce70),
                )
                member_exit_rows.append(dict(member_exit))
                row.update({
                    'apply_addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
                    'apply_args': (int(current_id), int(destination_mode), 0, 0),
                    'state_apply_0805e6d0': dict(member_exit),
                })
            writeback_rows.append(row)
        if group_last_present:
            battle.last_force_head_no_city_group_exit = group_last_before
        elif hasattr(battle, 'last_force_head_no_city_group_exit'):
            delattr(battle, 'last_force_head_no_city_group_exit')
        battle.force_head_no_city_group_exit_history = group_history_before
        loss = int(pursuit_damage.get('loss', 0) or 0)
        if loss != 0:
            message_gate = _battle_ai_current_officer_gate_0805c5dc(
                state,
                battle,
                actor,
            )
            message_index = 0 if bool(message_gate.get('value', False)) else 1
            pursuit_message = {
                'string_table_addr': GBA_BATTLE_RETREAT_STRING_TABLE_ADDR,
                'message_index': int(message_index),
                'text_ptr': (
                    GBA_BATTLE_RETREAT_PURSUIT_RECEIVED_TEXT_PTR
                    if message_index == 0
                    else GBA_BATTLE_RETREAT_PURSUIT_INFLICTED_TEXT_PTR
                ),
                'officer_name': _officer_name(actor, -1),
                'loss': int(loss),
                'current_officer_gate_0805c5dc': dict(message_gate),
            }
    else:
        child = gba_battle_force_head_no_city_group_exit_08057a20(
            state,
            battle,
            actor_id,
            scene_active_0201ce48=int(scene_active_0201ce48),
            scene_active_0201ce70=int(scene_active_0201ce70),
        )

    if manual_next_root_preflights:
        for loop_index, preflight in enumerate(manual_next_root_preflights, start=1):
            current_loop_raw = exact_bytes(
                getattr(battle, 'gba_current_city_work_raw', b''),
                0x64,
                '0x0200F3EC current-city work during 0x08058064 successor loop',
            )
            fresh_head = int.from_bytes(
                current_loop_raw[battle_class * 2:battle_class * 2 + 2],
                'little',
            )
            fresh_head_reads.append(int(fresh_head))
            expected_root_id = int(preflight['officer_id'])
            if fresh_head != expected_root_id:
                raise RuntimeError(
                    '0x08058064 fresh 0x0803FE9C head diverged after prior apply: '
                    f'expected {expected_root_id}, got {fresh_head}'
                )
            next_actor = _get_officer(state, expected_root_id)
            next_unit = _find_unit(battle, expected_root_id)
            if next_actor is None or next_unit is None:
                raise RuntimeError(
                    f'0x08058064 preflighted successor {expected_root_id} disappeared'
                )
            selector_now = _battle_ai_retreat_city_candidates_08057aa8_from_list(
                state,
                battle,
                next_actor,
                city_list_mapping,
            )
            selected_now = int(selector_now.get('selected_city_id', 0xFF)) & 0xFF
            expected_city_id = int(preflight['selected_city_id'])
            picker_now = dict(selector_now.get('auto_picker_08057944', {}) or {})
            picker_before = dict(
                dict(preflight.get('selector_08057aa8', {}) or {}).get(
                    'auto_picker_08057944',
                    {},
                )
                or {}
            )
            dynamic_metric_selector = bool(
                preflight.get('dynamic_metric_selector_08057944', False)
            )
            if not dynamic_metric_selector and (
                selected_now != expected_city_id
                or str(picker_now.get('reason', ''))
                != str(picker_before.get('reason', ''))
            ):
                raise RuntimeError(
                    f'0x08058064 successor {expected_root_id} automatic target changed '
                    f'after prior apply: expected {expected_city_id}, got {selected_now}'
                )
            if bool(preflight.get('ordinary_no_city_08057a20', False)):
                destination_mode = (
                    0
                    if _battle_ai_side_from_mode_0803ff80(battle_class) == 1
                    else 3
                )
                linked_root_ids = tuple(
                    int(value)
                    for value in tuple(preflight.get('linked_root_ids', ()) or ())
                )
                if not linked_root_ids or linked_root_ids[0] != expected_root_id:
                    raise RuntimeError(
                        f'0x08057A20 successor {expected_root_id} linked-root '
                        'preflight disappeared'
                    )
                no_city_rng_before = int(rng.get_seed32())
                force_head_exit: dict[str, Any] = {}
                linked_member_exits: list[dict[str, Any]] = []
                ordinary_root_exit: dict[str, Any] = {}
                if bool(preflight.get('force_head_08009040', False)):
                    force_head_exit = gba_battle_force_head_no_city_group_exit_08057a20(
                        state,
                        battle,
                        expected_root_id,
                        scene_active_0201ce48=int(scene_active_0201ce48),
                        scene_active_0201ce70=int(scene_active_0201ce70),
                    )
                else:
                    for member_id in linked_root_ids[1:]:
                        linked_member_exits.append(
                            _battle_linked_member_exit_apply_0805e788_r2_r3_zero(
                                state,
                                battle,
                                member_id,
                                destination_mode,
                                scene_active_0201ce70=int(scene_active_0201ce70),
                            )
                        )
                    ordinary_root_exit = (
                        _battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                            state,
                            battle,
                            expected_root_id,
                            destination_mode,
                            scene_active_0201ce48=int(scene_active_0201ce48),
                            scene_active_0201ce70=int(scene_active_0201ce70),
                        )
                    )
                no_city_rng_after = int(rng.get_seed32())
                if no_city_rng_after != no_city_rng_before:
                    raise RuntimeError(
                        f'0x08057A20 successor {expected_root_id} unexpectedly '
                        'advanced RNG'
                    )
                next_root_applies.append({
                    'loop_index_after_first': int(loop_index),
                    'fresh_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
                    'fresh_head_0803fe9c': int(fresh_head),
                    'selector_call_site': 0x080580EE,
                    'selector_r3': 1,
                    'selector_08057aa8_preflight': dict(
                        preflight.get('selector_08057aa8', {}) or {}
                    ),
                    'selector_08057aa8_rechecked': dict(selector_now),
                    'mode_next_preflight_only_not_native_loop_driver': int(
                        preflight['mode_next_raw_before_apply']
                    ),
                    'branch': 'no_city_08057a20',
                    'no_city_call_site': int(preflight['no_city_call_site']),
                    'owner_force_08006f48': int(
                        preflight['owner_force_08006f48']
                    ),
                    'same_owner_as_first_root': bool(
                        preflight.get('same_owner_as_first_root', False)
                    ),
                    'terminal_no_city_08057a20': bool(
                        preflight.get('terminal_no_city_08057a20', False)
                    ),
                    'nonterminal_no_city_ordinary_unlink_0805aa40': bool(
                        preflight.get(
                            'nonterminal_no_city_ordinary_unlink_0805aa40',
                            False,
                        )
                    ),
                    'force_head_08009040': bool(
                        preflight.get('force_head_08009040', False)
                    ),
                    'linked_root_ids': tuple(linked_root_ids),
                    'force_head_group_exit_08057a20': dict(force_head_exit),
                    'linked_member_exits_0805e788_0805e6d0': tuple(
                        linked_member_exits
                    ),
                    'ordinary_root_exit_0805e788_0805e5ac_0805e618': dict(
                        ordinary_root_exit
                    ),
                    'action_end_0805b044_0805c194_called': False,
                    'pursuit_scan_0805746c_called': False,
                    'rng_seed_before': int(no_city_rng_before),
                    'rng_seed_after': int(no_city_rng_after),
                    'rng_changed': False,
                })
                continue
            if dynamic_metric_selector:
                if selected_now == 0xFF:
                    raise ValueError(
                        f'0x08057944 successor {expected_root_id} live metric '
                        'selection has no city; dynamic no-city transition remains open'
                    )
                if str(picker_now.get('reason', '')) != (
                    'max_080a8724_metric_last_tie'
                ):
                    raise ValueError(
                        f'0x08057944 successor {expected_root_id} live selector '
                        f'left metric branch: {picker_now.get("reason")!r}'
                    )
                live_metric_rows: list[dict[str, int]] = []
                for metric_row in tuple(picker_now.get('candidates', ()) or ()):
                    metric_city_id = int(dict(metric_row).get('city_id', -1))
                    _metric_city, raw_metric = checked_city_metric(metric_city_id)
                    projected_row_metric = int(
                        dict(metric_row).get('metric_080a8724', -1)
                    )
                    if projected_row_metric != raw_metric:
                        raise ValueError(
                            f'0x08057944 city {metric_city_id} candidate metric '
                            f'{projected_row_metric} differs from live raw {raw_metric}'
                        )
                    live_metric_rows.append({
                        'city_id': int(metric_city_id),
                        'metric_080a8724_raw': int(raw_metric),
                    })
                _selected_city_now, selected_owner_now = checked_city_owner(
                    selected_now
                )
                successor_owner = int(preflight['owner_force_08006f48'])
                if selected_owner_now != successor_owner:
                    raise ValueError(
                        f'0x08057944 successor {expected_root_id} selected city '
                        f'{selected_now} owner {selected_owner_now}, expected '
                        f'{successor_owner}'
                    )
                dynamic_rng_before = int(rng.get_seed32())
                dynamic_scan = _battle_ai_retreat_pursuit_scan_0805746c(
                    state,
                    battle,
                    next_actor,
                    next_unit,
                    selected_now,
                    1,
                    apply_post_effects=False,
                )
                dynamic_rng_after = int(rng.get_seed32())
                dynamic_scan_ids = tuple(
                    int(value)
                    for value in tuple(
                        dynamic_scan.get('linked_scan_ids_max_3', ()) or ()
                    )
                )
                dynamic_scan_marks = tuple(
                    int(value)
                    for value in tuple(
                        dynamic_scan.get('linked_scan_marks', ()) or ()
                    )
                )
                linked_root_ids = tuple(
                    int(value)
                    for value in tuple(preflight.get('linked_root_ids', ()) or ())
                )
                expected_scan_ids = linked_root_ids + (0xFFFF,) * (
                    3 - len(linked_root_ids)
                )
                if dynamic_scan_ids != expected_scan_ids:
                    raise RuntimeError(
                        f'0x0805746C dynamic metric scan ids diverged: '
                        f'{dynamic_scan_ids} != {expected_scan_ids}'
                    )
                if (
                    len(dynamic_scan_marks) != 3
                    or any(value not in (0, 1) for value in dynamic_scan_marks)
                ):
                    raise RuntimeError(
                        f'0x0805746C successor {expected_root_id} dynamic metric '
                        f'mark table is invalid: {dynamic_scan_marks}'
                    )
                dynamic_terminal_mark0 = bool(
                    dynamic_scan_marks == (0, 0, 0)
                    and int(preflight['mode_next_raw_before_apply']) == 0xFFFF
                    and linked_root_ids == (expected_root_id,)
                    and not _battle_ai_is_force_head_officer_08009040(
                        state,
                        next_actor,
                    )
                )
                if dynamic_scan_marks[0] != 1 and not dynamic_terminal_mark0:
                    raise ValueError(
                        f'0x08058064 successor {expected_root_id} dynamic metric '
                        f'mark table {dynamic_scan_marks} reaches an open branch'
                    )
                require_marked_strategic_removal(
                    dynamic_scan_ids,
                    dynamic_scan_marks,
                    f'0x0805746C successor root {expected_root_id} live metric apply',
                )
                apply_trace = _battle_retreat_city_writeback_from_scan_0805746c(
                    state,
                    battle,
                    next_actor,
                    next_unit,
                    battle_class,
                    selected_now,
                    selected_owner_now,
                    dict(dynamic_scan),
                    dynamic_scan_ids,
                    dynamic_scan_marks,
                    dynamic_rng_before,
                    dynamic_rng_after,
                    scene_active_0201ce48=int(scene_active_0201ce48),
                    scene_active_0201ce70=int(scene_active_0201ce70),
                )
                next_root_applies.append({
                    'loop_index_after_first': int(loop_index),
                    'fresh_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
                    'fresh_head_0803fe9c': int(fresh_head),
                    'selector_call_site': 0x080580EE,
                    'selector_r3': 1,
                    'selector_08057aa8_preflight': dict(
                        preflight.get('selector_08057aa8', {}) or {}
                    ),
                    'selector_08057aa8_rechecked': dict(selector_now),
                    'mode_next_preflight_only_not_native_loop_driver': int(
                        preflight['mode_next_raw_before_apply']
                    ),
                    'branch': 'live_metric_08057944_city_apply_0805746c',
                    'dynamic_metric_selector_08057944': True,
                    'preflight_selected_city_id_not_reused': int(
                        expected_city_id
                    ),
                    'live_selected_city_id': int(selected_now),
                    'target_changed_after_prior_apply': bool(
                        selected_now != expected_city_id
                    ),
                    'live_metric_rows_080a8724': tuple(live_metric_rows),
                    'terminal_ordinary_root_mark0': bool(
                        dynamic_terminal_mark0
                    ),
                    'city_apply_0805746c': dict(apply_trace),
                })
                continue
            apply_trace = _battle_retreat_city_writeback_from_scan_0805746c(
                state,
                battle,
                next_actor,
                next_unit,
                battle_class,
                expected_city_id,
                int(preflight['selected_city_owner_080a8960']),
                dict(preflight['pursuit_scan']),
                tuple(preflight['linked_scan_ids']),
                tuple(preflight['linked_scan_marks']),
                int(preflight['rng_seed_before']),
                int(preflight['rng_seed_after']),
                scene_active_0201ce48=int(scene_active_0201ce48),
                scene_active_0201ce70=int(scene_active_0201ce70),
            )
            next_root_applies.append({
                'loop_index_after_first': int(loop_index),
                'fresh_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
                'fresh_head_0803fe9c': int(fresh_head),
                'selector_call_site': 0x080580EE,
                'selector_r3': 1,
                'selector_08057aa8_preflight': dict(
                    preflight.get('selector_08057aa8', {}) or {}
                ),
                'selector_08057aa8_rechecked': dict(selector_now),
                'mode_next_preflight_only_not_native_loop_driver': int(
                    preflight['mode_next_raw_before_apply']
                ),
                'terminal_ordinary_root_mark0': bool(
                    preflight.get('terminal_ordinary_root_mark0', False)
                ),
                'nonterminal_ordinary_root_mark0_0805aa40': bool(
                    preflight.get(
                        'nonterminal_ordinary_root_mark0_0805aa40',
                        False,
                    )
                ),
                'city_apply_0805746c': dict(apply_trace),
            })

    result_state_write: dict[str, Any] = {}
    if bit20_nonzero:
        current_after_child = bytes(getattr(battle, 'gba_current_city_work_raw', b'') or b'')
        final_head = int.from_bytes(
            current_after_child[battle_class * 2:battle_class * 2 + 2],
            'little',
        )
        fresh_head_reads.append(int(final_head))
        if final_head != 0xFFFF:
            raise RuntimeError(
                f'0x08058064 preflighted primary ring did not become empty: {final_head}'
            )
        final_support_heads = tuple(
            (
                int(mode),
                int.from_bytes(
                    current_after_child[mode * 2:mode * 2 + 2],
                    'little',
                ),
            )
            for mode in range(6)
            if mode not in (0, 3)
            and _battle_ai_side_from_mode_0803ff80(mode)
            == int(bit20_loop['mode_0805bd18'])
        )
        support_trace = gba_battle_same_side_non_primary_retreat_followup_08057f54(
            state,
            battle,
            int(bit20_loop['mode_0805bd18']),
            scene_active_0201ce48=int(scene_active_0201ce48),
            scene_active_0201ce70=int(scene_active_0201ce70),
        )
        winner_side = 0 if int(bit20_loop['mode_0805bd18']) == 1 else 1
        result_state_write = _battle_negotiation_write_result_bytes(
            battle,
            winner_side,
            2,
            '0x08058064 empty primary ring result writer',
        )
        state.gba_last_battle_current_battle_work = bytes(battle.gba_current_battle_work_raw)
        bit20_loop.update({
            'selector_08057aa8_return_value': 1,
            'flag_after_selector': 0,
            'next_head_0803fe9c': int(final_head),
            'fresh_head_reads_after_first_apply': tuple(fresh_head_reads),
            'successor_selector_r3_sequence': tuple(
                int(row['selector_r3']) for row in next_root_applies
            ),
            'successor_root_applies': tuple(next_root_applies),
            'same_side_support_heads_before_runner': tuple(final_support_heads),
            'same_side_support_runner_called': True,
            'same_side_support_runner_trace': dict(support_trace),
            'native_apply_order': (
                'primary_ring_08058064',
                'support_runner_08057f54',
                'result_writer_0805811a',
            ),
            'result_writer_call_site': 0x0805811A,
            'result_winner_rule': '0_if_mode_equals_1_else_1',
            'result_write': dict(result_state_write),
        })
        if parent_preflight_rng_seed_after is not None:
            parent_rng_seed_after = int(rng.get_seed32())
            if parent_rng_seed_after != int(parent_preflight_rng_seed_after):
                raise RuntimeError(
                    '0x08058064 parent preflight/commit RNG sequence diverged: '
                    f'{parent_preflight_rng_seed_after} != {parent_rng_seed_after}'
                )
            parent_atomic_preflight['rng_seed_after_commit'] = int(
                parent_rng_seed_after
            )
            parent_atomic_preflight['preflight_commit_rng_match'] = True
    selected_city_apply: dict[str, Any] = {}
    if manual_selected_city_id is not None:
        scan_trace = tuple(manual_pursuit_scan.get('scan_trace', ()) or ())
        rng_calls = tuple(
            (
                GBA_BATTLE_RANDOM_CHANCE_ADDR,
                int(dict(row).get('threshold_after_min100', 0) or 0),
            )
            for row in scan_trace
            if bool(dict(row).get('rng_called', False))
        )
        root_writeback = next(
            (
                dict(row)
                for row in writeback_rows
                if int(row.get('source_index', -1)) == 0
            ),
            {},
        )
        marked_any = any(value == 1 for value in manual_scan_marks)
        selected_city_apply = {
            'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
            'args': (int(actor_id), int(manual_selected_city_id), 0),
            'selected_city_owner_080a8960': int(
                manual_selected_city_row['owner_force_080a8960']
            ),
            'selected_city_neutral_080aa7c8': bool(
                manual_selected_city_row['neutral_080aa7c8']
            ),
            'special_result_state_0200f450_6': int(current_battle_work[0x06]),
            'special_item_test_0805c9a8': dict(
                manual_pursuit_score.get('special_item_test_0805c9a8', {}) or {}
            ),
            'linked_scan_ids_max_3': tuple(manual_scan_ids),
            'linked_scan_marks': tuple(manual_scan_marks),
            'first_root_mark0_promotes_single_successor_0805dbfc': bool(
                manual_root_promotes_successor_0805dbfc
            ),
            'linked_next_saved_before_score_or_direct_mark': True,
            'pursuit_scan': dict(manual_pursuit_scan),
            'pursuit_score': dict(manual_pursuit_score),
            'pursuit_marker': bool(manual_pursuit_scan.get('pursuit_marker', False)),
            'pressure_for_damage': int(
                manual_pursuit_scan.get('pressure_for_damage', 0) or 0
            ),
            'pursuit_supply_08057130_called': bool(pursuit_supply),
            'pursuit_supply_08057130': dict(pursuit_supply),
            'pursuit_damage_080571c8_called': bool(pursuit_damage),
            'pursuit_damage_080571c8': dict(pursuit_damage),
            'pursuit_post_message': dict(pursuit_message),
            'writeback_080572a0': {
                'addr': GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR,
                'args': ('linked_ids[3]', 'marks[3]', int(manual_selected_city_id), 1),
                'destination_mode_from_0805bd18': int(
                    0 if _battle_ai_side_from_mode_0803ff80(battle_class) == 1 else 3
                ),
                'selected_city_neutral_080aa7c8': bool(
                    manual_selected_city_row['neutral_080aa7c8']
                ),
                'reverse_execution_rows': tuple(writeback_rows),
                'reverse_source_index_order': tuple(
                    int(row['source_index']) for row in writeback_rows
                ),
                'settlement_0805ea54_called': bool(settlement_rows),
                'settlement_0805ea54': dict(marked_settlement),
                'settlements_0805ea54': tuple(settlement_rows),
                'linked_member_exits_0805e788_0805e6d0': tuple(member_exit_rows),
                'ordinary_root_exits_0805e788_0805e5ac_0805e618_0805dbfc': tuple(
                    ordinary_root_exit_rows
                ),
                'neutral_first_officer_finalize_0800947c_called': bool(
                    neutral_first_officer_finalize
                ),
                'neutral_first_officer_finalize_call_site': (
                    GBA_BATTLE_RETREAT_NEUTRAL_FIRST_OFFICER_FINALIZE_CALL_SITE
                    if neutral_first_officer_finalize
                    else None
                ),
                'neutral_first_officer_finalize_0800947c': dict(
                    neutral_first_officer_finalize
                ),
                'neutral_first_officer_finalize_gate': {
                    'reverse_writeback_index': 2,
                    'selected_city_neutral_cached_080aa7c8': bool(
                        manual_selected_city_row['neutral_080aa7c8']
                    ),
                    'mark_value': int(manual_scan_marks[0]),
                    'current_officer_head_active_0805bea8_before_0805ea54': bool(
                        root_writeback.get(
                            'head_active_0805bea8_before_0805ea54',
                            False,
                        )
                    ),
                },
                'defeated_apply_0805e788_args': (
                    ()
                    if manual_candidate_marked
                    else tuple(root_writeback.get('apply_args', ()) or ())
                ),
                'strict_state_apply_reused_from_08057a20': bool(
                    not manual_candidate_marked and child
                ),
                'strict_ordinary_root_apply_0805dbfc': bool(
                    ordinary_root_exit_rows
                ),
            },
            'action_end_0805b044_0805c194': dict(action_end_apply),
            'rng_seed_before': int(manual_rng_seed_before),
            'rng_seed_after': int(manual_rng_seed_after),
            'rng_calls': rng_calls,
            'selected_city_write_applied': bool(marked_any),
            'selected_city_reason': (
                'linked_mark_table_routes_mark1_to_0805ea54_and_mark0_to_0805e788'
            ),
        }
    if manual_selected_city_id is not None:
        selector_trace_final = {
            'addr': GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR,
            'args': (
                int(actor_id),
                'stack+0x04',
                GBA_BATTLE_PLAYER_UNIT_RETREAT_TEXT_BUFFER_ADDR,
                0,
            ),
            'city_list_raw': city_list_raw,
            'candidate_count': len(valid_retreat_rows),
            'candidate_ids': tuple(int(row['city_id']) for row in valid_retreat_rows),
            'candidate_tags': tuple(int(value) for value in manual_control['candidate_tags']),
            'scan_rows': tuple(city_scan),
            'special_gate_0805c5dc': dict(special_gate),
            'delegated_gate_0805be20': dict(delegated_gate),
            'menu_addr': 0x080BF7D8,
            'menu_stack_args': (4, 0),
            'menu_return_u8': int(manual_selected_city_id),
            'selected_city_id': int(manual_selected_city_id),
            'return_value': 1,
            'action_apply_call_sites': (
                (0x08057D20, 0x0805B044),
                (0x08057D2A, 0x0805C194),
                (0x08057D3C, GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR),
            ),
        }
    else:
        selector_trace_final = {
            'addr': GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR,
            'args': (
                int(actor_id),
                'stack+0x04',
                GBA_BATTLE_PLAYER_UNIT_RETREAT_TEXT_BUFFER_ADDR,
                1 if bit20_nonzero else 0,
            ),
            'city_list_raw': city_list_raw,
            'candidate_count': 0,
            'scan_rows': tuple(city_scan),
            'special_gate_0805c5dc': dict(special_gate),
            'delegated_gate_0805be20': dict(delegated_gate),
            'branch': str(no_city_branch),
            'group_exit_call_site': int(no_city_call_site),
            'return_value': 1,
        }
    trace = {
        'ok': True,
        'applied': True,
        'player_retreat_handler_addr': GBA_BATTLE_PLAYER_RETREAT_HANDLER_ADDR,
        'player_retreat_call_site': 0x08058F1E,
        'entry_addr': GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR,
        'actor_officer_id': int(actor_id),
        'branch': (
            (
                'bit20_manual_selected_city_successor_roots_08058064'
                if next_root_applies
                else 'bit20_manual_selected_city_linked_writeback_08057d3c_0805746c_080572a0'
                if sum(1 for value in manual_scan_ids if int(value) != 0xFFFF) > 1
                else (
                    'bit20_manual_selected_city_marked_08057d3c_0805746c_0805ea54'
                    if manual_candidate_marked
                    else 'bit20_manual_selected_city_pursuit_failure_08057d3c_0805746c'
                )
            )
            if manual_selected_city_id is not None
            else 'force_head_no_city_group_exit_08057a20'
        ),
        'outer_gate_08058ee8': {
            'current_city_work_plus_0x10': int(current_city_work[0x10]),
            'class_equals_test_addr': GBA_BATTLE_CLASS_EQUALS_TEST_ADDR,
            'class_equals_args': (int(actor_id), 0),
            'battle_class_0805bc24': int(battle_class),
            'class_equals_return': 0,
            'branch_call_site': 0x08058F1E,
        },
        'prompt_cache_0200fdc8': {
            'cache_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_ADDR,
            'ready_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_CACHE_READY_ADDR,
            'initialized_before_0200fdd0': int(prompt_ready),
            'initialized_after_0200fdd0': 1,
            'prompt_table_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_PROMPT_TABLE_ADDR,
            'writes': tuple(prompt_cache_writes),
            'ui_scratch_writes_recorded_not_materialized': True,
        },
        'city_list_init_08056fc0': {
            'addr': GBA_BATTLE_RETREAT_CITY_LIST_CLEAR_ADDR,
            'args': ('stack+0x04', 7),
            'initial_fill': (0xFF,) * 7,
        },
        'city_list_builder_080ac36c': {
            'addr': GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR,
            'args': (0x80, int(current_city_id), 'stack+0x04'),
            'city_ids': tuple(adjacent_ids),
            'raw_7_bytes': city_list_raw,
        },
        'current_officer_bit20_0805bea8': {
            'addr': GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR,
            'flags1a_u16': int(flags1a),
            'mask': 0x20,
            'return_value': 1 if bit20_nonzero else 0,
        },
        'retreat_prompt': {
            'officer_name_getter_addr': 0x08008034,
            'formatter_addr': 0x0807F5B0,
            'format_arg_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_FORMAT_ARG_ADDR,
            'text_buffer_addr': GBA_BATTLE_PLAYER_UNIT_RETREAT_TEXT_BUFFER_ADDR,
            'gameplay_writes': (),
        },
        'manual_control_08057d54_08058064': dict(manual_control),
        'selector_08057aa8': dict(selector_trace_final),
        'selected_city_apply_0805746c': dict(selected_city_apply),
        'successor_root_applies_08058064': tuple(next_root_applies),
        'group_exit_08057a20': dict(child) if manual_selected_city_id is None else {},
        'defeated_apply_0805e788': (
            {
                'addr': GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
                'args': (int(actor_id), 0, 0, 0),
                'state_apply': dict(child),
            }
            if manual_selected_city_id is not None and not manual_candidate_marked else {}
        ),
        'unit_loop_08058064': dict(bit20_loop),
        'atomic_parent_preflight_08058064': dict(parent_atomic_preflight),
        'result_state_write_0200f450_5_6': dict(result_state_write),
        'native_0805815c_return': {
            'saved_lr_overwrites_r0': True,
            'semantic_return_value': None,
        },
        'native_08058ee8_return_value': 0,
        'excluded_open_branches': (
            (
                '0x08057D54_human_nondelegated_other_results',
                '0x08058064_manual_support_or_linked_replacement_or_multi_successor_or_dynamic_metric_successor',
            ) if bit20_nonzero else ('0x0805815C_bit_0x20_nonzero_other_paths',)
        ) + (
            '0x08058E28',
        ),
    }
    return record_player_retreat_trace(trace)


def _battle_ai_nearby_enemy_pressure_08024acc(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> dict[str, Any] | None:
    ax, ay = _unit_xy(actor, actor_unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return None
    rows: list[dict[str, Any]] = []
    pressure = 0
    for enemy, enemy_unit, _enemy_side in _alive_unit_rows(state, battle, 1 - int(side)):
        ex, ey = _unit_xy(enemy, enemy_unit)
        if not gba_battle_route_valid_cell(ex, ey):
            continue
        relation = int(gba_battle_hex_distance(ax, ay, ex, ey))
        if relation > 4:
            continue
        troops = max(0, _troops(enemy, enemy_unit))
        score = 100 + (troops // 8 if relation <= 1 else (troops // 8) // 8)
        pressure = min(0xFFFF, pressure + int(score))
        rows.append({
            'officer_id': int(getattr(enemy, 'id', -1)),
            'officer_name': _officer_name(enemy, -1),
            'x': int(ex),
            'y': int(ey),
            'relation': int(relation),
            'troops': int(troops),
            'pressure_score': int(score),
        })
    if not rows:
        return None
    rows.sort(key=lambda row: (-int(row['pressure_score']), int(row['relation']), int(row['officer_id'])))
    doubled = _battle_ai_is_force_head_officer_08009040(state, actor)
    adjusted = min(0xFFFF, pressure * (2 if doubled else 1))
    return {
        'picker_addr': GBA_BATTLE_AUTO_NEARBY_PRESSURE_PICKER_ADDR,
        'candidate': dict(rows[0]),
        'candidates': tuple(dict(row) for row in rows),
        'candidate_count': len(rows),
        'pressure_sum': int(pressure),
        'adjusted_pressure_sum': int(adjusted),
        'force_head_pressure_doubled': bool(doubled),
    }


def _try_battle_ai_move_to_escape_08025f30(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    pressure: Mapping[str, Any],
    ladder_name: str | None = None,
    ladder_addr: int | None = None,
    branch: str | None = None,
) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    candidate = dict(pressure.get('candidate', {}) or {})
    target_id = int(candidate.get('officer_id', -1))
    tx = int(candidate.get('x', -1))
    ty = int(candidate.get('y', -1))
    if actor_id < 0 or not gba_battle_route_valid_cell(tx, ty):
        return False
    ax, ay = _unit_xy(actor, actor_unit)
    step = _best_step_away_from(state, battle, actor, actor_unit, tx, ty)
    if step is None:
        return False
    nx, ny, dir_code, escaped_distance = step
    troops_before = _troops(actor, actor_unit)
    _refresh_readiness(actor, actor_unit, minimum=9)
    move = gba_battle_execute_selected_move(
        state,
        actor_id,
        nx,
        ny,
        move_budget=9,
        allow_direct_move=True,
        post_step_contact_decision_0803090c={'confirm_result_080b0108': 1},
    )
    if not bool(move.get('ok', False)):
        return False
    detail = {
        'gba_strategy_ladder_addr': int(ladder_addr if ladder_addr is not None else GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR),
        'gba_strategy_ladder_name': str(ladder_name if ladder_name is not None else 'AUTO_SELF_PRESERVATION_PRECHECK'),
        'gba_strategy_picker_addr': GBA_BATTLE_AUTO_NEARBY_PRESSURE_PICKER_ADDR,
        'gba_strategy_function_addr': GBA_BATTLE_AUTO_MOVE_TO_ESCAPE_ADDR,
        'battle_ai_action': 'move_to_escape',
        'self_preservation_branch': str(branch if branch is not None else 'low_strength_move_to_escape'),
        'actor_troops_before': int(troops_before),
        'actor_troops_after': _troops(actor, actor_unit),
        'pressure': dict(pressure),
        'dir_code': int(dir_code),
        'distance_after': int(escaped_distance),
        'move_result': dict(move),
    }
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=actor_id,
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='move',
        target_id=target_id,
        target_name=str(candidate.get('officer_name', target_id)),
        from_x=ax,
        from_y=ay,
        to_x=nx,
        to_y=ny,
        actor_troops_after=_troops(actor, actor_unit),
        detail=detail,
    ))
    return True


def _battle_ai_officer_lane_08006dc8(officer: Any) -> int:
    try:
        value = int(getattr(officer, 'status_b09_lane_value'))
    except Exception:
        value = -1
    return value if 0 <= value <= 0xFE else -1


def _battle_ai_city_metric_080a8724(city: Any) -> int:
    if city is None:
        return 0
    return max(0, int(getattr(city, 'draft_pool', getattr(city, 'soldiers100', 0)) or 0))


def _battle_ai_retreat_city_auto_picker_08057944(candidates: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    rows = [dict(row) for row in list(candidates or [])]
    if not rows:
        return {
            'picker_addr': GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR,
            'selected_city_id': 0xFF,
            'reason': 'no_candidates',
            'candidates': (),
        }
    if len(rows) == 1:
        selected = int(rows[0].get('city_id', 0xFF)) & 0xFF
        return {
            'picker_addr': GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR,
            'selected_city_id': selected,
            'reason': 'single_candidate',
            'candidates': tuple(rows),
        }
    for row in rows:
        if int(row.get('tag', -1)) == 0x0A:
            selected = int(row.get('city_id', 0xFF)) & 0xFF
            return {
                'picker_addr': GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR,
                'selected_city_id': selected,
                'reason': 'first_tag_0x0a',
                'candidates': tuple(rows),
            }
    best_index = 0
    best_metric = -1
    for index, row in enumerate(rows):
        metric = int(row.get('metric_080a8724', 0) or 0)
        if metric >= best_metric:
            best_metric = metric
            best_index = index
    selected = int(rows[best_index].get('city_id', 0xFF)) & 0xFF
    return {
        'picker_addr': GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR,
        'selected_city_id': selected,
        'reason': 'max_080a8724_metric_last_tie',
        'selected_metric_080a8724': int(best_metric),
        'candidates': tuple(rows),
    }


def _battle_ai_retreat_city_candidates_08057aa8_from_list(
    state: Any,
    battle: Any,
    actor: Any,
    city_list: Mapping[str, Any],
) -> dict[str, Any]:
    actor_force = _battle_ai_officer_owner_force_08006f48(actor)
    lane = _battle_ai_officer_lane_08006dc8(actor)
    city_table = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    if len(city_table) < 0x5C or len(city_table) % 0x5C != 0:
        raise ValueError(
            '0x08057AA8 requires an integral live city runtime table'
        )

    def live_city_metric(city_id: int, city: Any) -> int:
        cid = int(city_id)
        if cid < 0 or cid >= len(city_table) // 0x5C:
            raise ValueError(f'0x080A8724 city id out of range: {cid}')
        start = cid * 0x5C
        raw = bytes(city_table[start:start + 0x5C])
        if bytes(getattr(city, 'gba_runtime_raw_record', b'') or b'') != raw:
            raise ValueError(
                f'0x080A8724 city {cid} record/table mirrors diverged'
            )
        return int.from_bytes(raw[0x16:0x18], 'little')

    candidates: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    for cid in tuple(city_list.get('scan_city_ids', ()) or ()):
        city = _get_city(state, int(cid))
        owner = _battle_ai_city_owner_force_080a8960(city)
        same_owner = owner == actor_force
        neutral = owner == 0xFF
        rec = {
            'city_id': int(cid),
            'city_owner_force_080a8960': int(owner),
            'officer_owner_force_08006f48': int(actor_force),
            'officer_lane_08006dc8': int(lane),
            'same_owner': bool(same_owner),
            'neutral_080aa7c8': bool(neutral),
            'accepted': False,
        }
        if same_owner:
            tag = 0x0A if lane == int(cid) else 0x0D
            row = {
                **rec,
                'accepted': True,
                'tag': int(tag),
                'tag_reason': 'same_owner_lane_match' if tag == 0x0A else 'same_owner_other_city',
                'metric_080a8724': live_city_metric(cid, city),
            }
            candidates.append(row)
            trace.append(row)
            continue
        if neutral:
            row = {
                **rec,
                'accepted': True,
                'tag': 0x0F,
                'tag_reason': 'neutral_owner_0xff',
                'metric_080a8724': live_city_metric(cid, city),
            }
            candidates.append(row)
            trace.append(row)
            continue
        trace.append(rec)
    picked = _battle_ai_retreat_city_auto_picker_08057944(candidates)
    return {
        'selector_addr': GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR,
        'city_list': dict(city_list),
        'candidate_count': len(candidates),
        'candidate_city_ids': tuple(int(row.get('city_id', -1)) for row in candidates),
        'tag_bytes': tuple(int(row.get('tag', 0xFF)) for row in candidates),
        'scan_trace': tuple(trace),
        'auto_picker_08057944': dict(picked),
        'selected_city_id': int(picked.get('selected_city_id', 0xFF)) & 0xFF,
        'officer_lane_getter_addr': GBA_BATTLE_OFFICER_LANE_GETTER_ADDR,
        'city_metric_getter_addr': GBA_BATTLE_CITY_METRIC_GETTER_ADDR,
    }


def _battle_ai_retreat_city_candidates_08057aa8(state: Any, battle: Any, actor: Any) -> dict[str, Any]:
    city_list = _battle_ai_retreat_city_candidates_080ac36c_0x80(state, battle)
    return _battle_ai_retreat_city_candidates_08057aa8_from_list(state, battle, actor, city_list)


def _battle_ai_mode_active_head_count_08040ac0(state: Any, battle: Any, mode: int, *, include_active_head_bit_clear: bool = False) -> dict[str, Any]:
    head, head_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, int(mode))
    rows: list[dict[str, Any]] = []
    seen: set[int] = set()
    current = head
    current_unit = head_unit
    while current is not None:
        oid = int(getattr(current, 'id', -1))
        if oid < 0 or oid in seen:
            break
        seen.add(oid)
        active_head = _battle_ai_linked_root_active_head_0805bd98(state, current, current_unit)
        accepted = bool(include_active_head_bit_clear or active_head)
        rows.append({
            'officer_id': int(oid),
            'linked_root_active_head_0805bd98': bool(active_head),
            'accepted': bool(accepted),
        })
        nxt = _battle_ai_linked_next_0805ab40(current, current_unit)
        rows[-1]['linked_next_0805ab40'] = int(nxt)
        if int(nxt) == 0xFFFF:
            break
        current = _get_officer(state, int(nxt))
        current_unit = _battle_ai_live_unit_by_officer_id(battle, int(nxt))
        if current is None or current_unit is None:
            break
    accepted_ids = tuple(int(row['officer_id']) for row in rows if bool(row.get('accepted', False)))
    return {
        'collector_addr': GBA_BATTLE_MODE_LINKED_ROOT_COLLECTOR_ADDR,
        'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
        'linked_next_getter_addr': GBA_BATTLE_LINKED_NEXT_GETTER_ADDR,
        'linked_root_active_head_test_addr': GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR,
        'mode': int(mode),
        'include_active_head_bit_clear': bool(include_active_head_bit_clear),
        'head_officer_id_0803fe9c': int(getattr(head, 'id', 0xFFFF)) if head is not None else 0xFFFF,
        'officer_ids': accepted_ids,
        'scan_rows': tuple(rows),
        'count': len(accepted_ids),
    }


def _battle_ai_city_resident_chain_080a827c_08006880(state: Any, battle: Any) -> dict[str, Any]:
    city = _current_battle_city(state, battle)
    city_id = int(getattr(city, 'id', -1)) if city is not None else -1
    active_ids = {int(getattr(unit, 'officer_id', -1)) for unit in list(getattr(battle, 'units', []) or [])}
    rows: list[dict[str, Any]] = []
    for raw_oid in list(getattr(city, 'stationed_officers', []) or []) if city is not None else []:
        oid = int(raw_oid)
        officer = _get_officer(state, oid)
        rec = {
            'officer_id': int(oid),
            'resident_head_getter_addr': GBA_BATTLE_CITY_RESIDENT_HEAD_GETTER_ADDR,
            'resident_next_getter_addr': GBA_BATTLE_CITY_RESIDENT_NEXT_GETTER_ADDR,
            'accepted': False,
        }
        if officer is None:
            rec['reason'] = 'officer_missing'
        elif int(getattr(officer, 'city_id', -1)) != city_id:
            rec['reason'] = 'city_id_mismatch'
        elif not bool(getattr(officer, 'is_alive', True)):
            rec['reason'] = 'officer_dead'
        elif bool(getattr(officer, 'is_captured', False)):
            rec['reason'] = 'officer_captured'
        elif oid in active_ids:
            rec['reason'] = 'already_active_battle_unit_08009040'
        else:
            rec['accepted'] = True
            rec['reason'] = 'resident_available'
        rows.append(rec)
    return {
        'ok': city is not None,
        'city_id': int(city_id),
        'resident_head_getter_addr': GBA_BATTLE_CITY_RESIDENT_HEAD_GETTER_ADDR,
        'resident_next_getter_addr': GBA_BATTLE_CITY_RESIDENT_NEXT_GETTER_ADDR,
        'active_battle_officer_ids': tuple(sorted(active_ids)),
        'officer_ids': tuple(int(row['officer_id']) for row in rows if bool(row.get('accepted', False))),
        'scan_rows': tuple(rows),
    }


def _battle_ai_officer_status_bucket_08007d5c(officer: Any) -> int:
    if officer is None:
        return 0
    return max(0, int(getattr(officer, 'battle_wait_recovery_wound_bucket', 0)) & 0x07)


def _battle_ai_officer_flag_08007ab4(officer: Any, mask: int) -> bool:
    if officer is None:
        return False
    return bool(int(getattr(officer, 'item_flags', 0)) & int(mask))


def _battle_ai_officer_loyalty_08006fc8(officer: Any) -> int:
    if officer is None:
        return 0
    return max(0, int(getattr(officer, 'loyalty', 0) or 0))


def _battle_ai_appear_plan(state: Any, battle: Any, officer: Any, city: Any, mode: int = 0) -> dict[str, Any]:
    unit_type = int(getattr(officer, 'battle_runtime_unit_type_code', -1))
    if unit_type < 0:
        unit_type = GBA_BATTLE_UNIT_INFANTRY
    troops = max(100, int(getattr(officer, 'unit_soldiers', 0) or 0))
    side = _battle_ai_side_from_mode_0803ff80(int(mode))
    return {
        'officer_id': int(getattr(officer, 'id', -1)),
        'side': int(side),
        'side_ordinal': 0,
        'unit_type': int(unit_type) & 0x0F,
        'battle_class': int(mode),
        'lane_value': int(getattr(city, 'id', 0xFF)) & 0xFF,
        'runtime_troops': int(troops),
        'placement_bias_flag': 1,
        'init_work_slot': -1,
    }


def _battle_ai_deploy_available_0803dd7c(state: Any, battle: Any, officer: Any, plan: Mapping[str, Any], occupied: set[tuple[int, int]]) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    template = _battle_deploy_template_halfwords_081e3780(battle)
    for idx, marker in enumerate(template):
        x, y = idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH
        if int(marker) != 0:
            continue
        pred = _battle_deploy_cell_and_siege_predicate_0803dcb4(state, battle, officer, plan, x, y, occupied)
        if bool(pred.get('ok', False)):
            candidates.append({'x': int(x), 'y': int(y), 'predicate': dict(pred)})
    return {
        'ok': bool(candidates),
        'available': bool(candidates),
        'predicate_addr': GBA_BATTLE_DEPLOY_AVAILABLE_PREDICATE_ADDR,
        'cell_predicate_addr': GBA_BATTLE_DEPLOY_CELL_AND_SIEGE_PREDICATE_ADDR,
        'candidate_count': len(candidates),
        'first_candidate': dict(candidates[0]) if candidates else {},
    }


def _battle_ai_materialize_appear_bushou_080273a8(state: Any, battle: Any, officer: Any, plan: Mapping[str, Any]) -> dict[str, Any]:
    oid = int(getattr(officer, 'id', -1))
    if battle is None or oid < 0:
        return {'ok': False, 'reason': 'missing_battle_or_officer', 'apply_addr': GBA_BATTLE_AUTO_APPEAR_BUSHOU_APPLY_ADDR}
    old_head, _old_head_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, int(plan.get('battle_class', 0)))
    old_head_id = int(getattr(old_head, 'id', -1)) if old_head is not None else -1
    occupied = _occupied_cells(state, battle, excluding=oid)
    deploy = _battle_deploy_dispatch_08047f40(
        state,
        battle,
        officer,
        plan,
        {int(plan.get('battle_class', 0)): (officer, plan)},
        occupied,
    )
    x, y = int(deploy.get('x', 0)), int(deploy.get('y', 0))
    unit_type = int(plan.get('unit_type', GBA_BATTLE_UNIT_INFANTRY)) & 0x0F
    battle_class = int(plan.get('battle_class', 0))
    troops = max(100, int(plan.get('runtime_troops', getattr(officer, 'unit_soldiers', 100)) or 100))
    mode_next = old_head_id if old_head_id >= 0 and old_head_id != oid else -1
    flags1a = gba_battle_project_runtime_b(
        officer,
        x=x,
        y=y,
        troop_gauge=min(0xFFFF, troops),
        unit_type_code=unit_type,
        battle_class=battle_class,
        linked_root_officer_id=oid,
        linked_next_officer_id=-1,
        mode_next_officer_id=mode_next,
        deployed_active_head_08047770=True,
    )
    officer.battle_runtime_mode_next_officer_id = mode_next
    officer.status_b09 = int(plan.get('lane_value', 0xFF)) & 0xFF
    officer.battle_entry_lane_value = int(plan.get('lane_value', 0xFF)) & 0xFF
    officer.battle_runtime_b18 = int(getattr(officer, 'battle_runtime_b18', getattr(officer, 'fire_arrow_uses_byte', 0))) & 0xFF
    unit = BattleUnit(
        id=len(list(getattr(battle, 'units', []) or [])),
        officer_id=oid,
        force_id=int(getattr(officer, 'force_id', -1)),
        x=x,
        y=y,
        soldiers=troops,
        max_soldiers=max(troops, int(getattr(officer, 'unit_soldiers', troops)) or troops),
        morale=int(getattr(officer, 'morale', 75)),
        training=int(getattr(officer, 'training', 75)),
        movement=5 if unit_type == GBA_BATTLE_UNIT_CAVALRY else 3,
        unit_type=unit_type,
        battle_status_flags=int(getattr(officer, 'battle_status_flags', 0)) & 0xFFFF,
        runtime_capability_byte=int(getattr(officer, 'runtime_capability_byte', 0)) & 0xFF,
        runtime_readiness_byte=int(getattr(officer, 'battle_runtime_b16', 0)) & 0xFF,
        entry_battle_class=battle_class,
        linked_root_officer_id=oid,
        linked_member_officer_ids=[],
        mode_next_officer_id=mode_next,
        runtime_shell_snapshot={
            'flags1a': int(flags1a),
            'unit_type': int(unit_type),
            'side': int(plan.get('side', 0)),
            'lane_value': int(plan.get('lane_value', 0xFF)) & 0xFF,
            'deployment_selector': {k: v for k, v in dict(deploy).items() if k != 'candidates'},
            'materialized_from_appear_bushou_080273a8': True,
        },
    )
    battle.units.append(unit)
    record = {
        'ok': True,
        'apply_addr': GBA_BATTLE_AUTO_APPEAR_BUSHOU_APPLY_ADDR,
        'presenter_addr': GBA_BATTLE_AUTO_APPEAR_BUSHOU_PRESENTER_ADDR,
        'officer_id': int(oid),
        'x': int(x),
        'y': int(y),
        'unit_type': int(unit_type),
        'battle_class': int(battle_class),
        'troops': int(troops),
        'old_mode_head_officer_id': int(old_head_id),
        'mode_next_officer_id': int(mode_next),
        'runtime_flags1a': int(flags1a),
        'deployment_selector': {k: v for k, v in dict(deploy).items() if k != 'candidates'},
    }
    battle.last_ai_appear_bushou = dict(record)
    history = list(getattr(battle, 'ai_appear_bushou_history', []) or [])
    history.append(dict(record))
    battle.ai_appear_bushou_history = history[-32:]
    return record


def _try_battle_ai_appear_bushou_080277e4(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
) -> bool:
    city = _current_battle_city(state, battle)
    current_mode = _battle_ai_current_mode_byte_0200f450_2(battle)
    active_count = _battle_ai_mode_active_head_count_08040ac0(state, battle, 0, include_active_head_bit_clear=False)
    mode0_count = _battle_ai_mode_ring_trace_08040834(state, battle, 0, include_active_head_bit_clear=False)
    scratch = dict(getattr(battle, 'last_ai_strategy_scratch', {}) or {})
    gate = {
        'selector_addr': GBA_BATTLE_AUTO_APPEAR_BUSHOU_SELECTOR_ADDR,
        'special_gate_0803f000': int(_battle_ai_special_terrain_global_gate_0803f000(battle)),
        'current_mode_0200f450_2': dict(current_mode),
        'active_count_08040ac0': dict(active_count),
        'mode0_count_08040834': dict(mode0_count),
        'current_city_soldiers_080a8724': int(_battle_ai_current_city_soldiers_080a8724(state, battle)),
        'scratch_08023050': dict(scratch),
    }
    if int(gate['special_gate_0803f000']) == 0:
        gate['reason'] = 'special_gate_closed'
        return False
    if int(current_mode.get('mode', -1)) != 0:
        gate['reason'] = 'current_mode_not_0'
        return False
    if int(active_count.get('count', 0) or 0) > 9:
        gate['reason'] = 'active_count_gt_9'
        return False
    if int(mode0_count.get('count', 0) or 0) > 4:
        gate['reason'] = 'mode0_count_gt_4'
        return False
    if city is None:
        gate['reason'] = 'current_city_missing'
        return False
    primary, primary_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, 0)
    primary_plan = _battle_ai_appear_plan(state, battle, primary, city, 0) if primary is not None else {}
    placement = _battle_ai_deploy_available_0803dd7c(state, battle, primary, primary_plan, _occupied_cells(state, battle)) if primary is not None else {'ok': False, 'reason': 'primary_missing'}
    gate['primary_officer_id_0803fe9c'] = int(getattr(primary, 'id', 0xFFFF)) if primary is not None else 0xFFFF
    gate['primary_placement_0803dd7c'] = dict(placement)
    if not bool(placement.get('ok', False)):
        gate['reason'] = 'primary_has_no_deploy_cell_0803dd7c'
        return False
    if int(gate['current_city_soldiers_080a8724']) <= 9:
        gate['reason'] = 'current_city_soldiers_le_9'
        return False
    efb0 = int(scratch.get('efb0', scratch.get('efb0_opposite_over_current_ratio', 0)) or 0)
    efb6 = int(scratch.get('efb6_current_pressure_08023ab8', 0) or 0)
    if efb0 <= 0x63:
        if efb6 > 5:
            gate['reason'] = 'efb0_le_0x63_and_efb6_gt_5'
            return False
        loyalty_floor = 0
    else:
        loyalty_floor = (efb0 // 0x1388) + 0x2D
    gate['loyalty_floor_080cbb6c_plus_0x2d'] = int(loyalty_floor)
    residents = _battle_ai_city_resident_chain_080a827c_08006880(state, battle)
    gate['resident_chain_080a827c'] = dict(residents)
    candidate = None
    candidate_rows: list[dict[str, Any]] = []
    for oid in tuple(residents.get('officer_ids', ()) or ()):
        off = _get_officer(state, int(oid))
        row = {
            'officer_id': int(oid),
            'active_predicate_08009040': 0 if _find_unit(battle, int(oid)) is None else 1,
            'status_bucket_08007d5c': _battle_ai_officer_status_bucket_08007d5c(off),
            'flag_0x80_08007ab4': bool(_battle_ai_officer_flag_08007ab4(off, 0x80)),
            'loyalty_08006fc8': _battle_ai_officer_loyalty_08006fc8(off),
            'accepted': False,
        }
        if int(row['active_predicate_08009040']) != 0:
            row['reason'] = 'already_active'
        elif int(row['status_bucket_08007d5c']) != 0:
            row['reason'] = 'status_bucket_nonzero'
        elif bool(row['flag_0x80_08007ab4']):
            row['reason'] = 'flag_0x80_set'
        elif int(row['loyalty_08006fc8']) < int(loyalty_floor):
            row['reason'] = 'loyalty_below_floor'
        else:
            row['accepted'] = True
            row['reason'] = 'accepted'
            candidate = off
            candidate_rows.append(row)
            break
        candidate_rows.append(row)
    gate['candidate_scan'] = tuple(candidate_rows)
    if candidate is None:
        gate['reason'] = 'no_resident_candidate'
        return False
    plan = _battle_ai_appear_plan(state, battle, candidate, city, 0)
    apply_record = _battle_ai_materialize_appear_bushou_080273a8(state, battle, candidate, plan)
    if not bool(apply_record.get('ok', False)):
        return False
    ax, ay = _unit_xy(actor, actor_unit)
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=int(getattr(actor, 'id', -1)),
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='appear_bushou',
        target_id=int(getattr(candidate, 'id', -1)),
        target_name=_officer_name(candidate, -1),
        from_x=ax,
        from_y=ay,
        to_x=int(apply_record.get('x', ax)),
        to_y=int(apply_record.get('y', ay)),
        target_troops_after=int(apply_record.get('troops', 0) or 0),
        actor_troops_after=_troops(actor, actor_unit),
        detail={
            'gba_strategy_ladder_addr': int(ladder_addr),
            'gba_strategy_ladder_name': str(ladder_name),
            'gba_strategy_function_addr': GBA_BATTLE_AUTO_APPEAR_BUSHOU_SELECTOR_ADDR,
            'battle_ai_action': 'appear_bushou_080277e4',
            'gate': gate,
            'appear_apply_080273a8': dict(apply_record),
        },
    ))
    return True


def _battle_ai_make_away_target_city_08058948(state: Any, battle: Any, actor: Any) -> dict[str, Any]:
    selector = _battle_ai_retreat_city_candidates_08057aa8(state, battle, actor)
    return {
        'selector_addr': GBA_BATTLE_AUTO_MAKE_AWAY_TARGET_SELECTOR_ADDR,
        'retreat_city_selector_08057aa8': dict(selector),
        'target_city_id': int(selector.get('selected_city_id', 0xFF)) & 0xFF,
    }


def _try_battle_ai_make_away_08026590(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
) -> bool:
    current_mode = _battle_ai_current_mode_byte_0200f450_2(battle)
    scratch = dict(getattr(battle, 'last_ai_strategy_scratch', {}) or {})
    gate: dict[str, Any] = {
        'wrapper_addr': GBA_BATTLE_AUTO_MAKE_AWAY_WRAPPER_ADDR,
        'current_mode_0200f450_2': dict(current_mode),
        'special_gate_0803f000': int(_battle_ai_special_terrain_global_gate_0803f000(battle)),
        'selected_officer_id': int(getattr(actor, 'id', -1)),
        'efbc_current_primary_08040110': int(scratch.get('efbc_current_primary_08040110', 0xFFFF) or 0xFFFF),
    }
    if int(current_mode.get('mode', -1)) != 0:
        gate['reason'] = 'current_mode_not_0'
        return False
    if int(gate['special_gate_0803f000']) == 0:
        gate['reason'] = 'special_gate_closed'
        return False
    if int(gate['selected_officer_id']) != int(gate['efbc_current_primary_08040110']):
        gate['reason'] = 'selected_not_current_primary'
        return False
    residents = _battle_ai_city_resident_chain_080a827c_08006880(state, battle)
    gate['resident_chain_080a827c'] = dict(residents)
    resident_ids = tuple(int(v) for v in tuple(residents.get('officer_ids', ()) or ()))
    if not resident_ids:
        gate['reason'] = 'no_current_city_resident'
        return False
    target = _battle_ai_make_away_target_city_08058948(state, battle, actor)
    gate['target_selector_08058948'] = dict(target)
    target_city_id = int(target.get('target_city_id', 0xFF)) & 0xFF
    if target_city_id == 0xFF:
        gate['reason'] = 'no_target_city'
        return False
    resident = _get_officer(state, resident_ids[0])
    if resident is None:
        gate['reason'] = 'resident_missing'
        return False
    move = _battle_ai_move_single_officer_to_city_0805746c(state, resident, target_city_id)
    if not bool(move.get('ok', False)):
        return False
    move = {**dict(move), 'apply_addr': GBA_BATTLE_RETREAT_WAITING_OFFICER_APPLY_ADDR}
    ax, ay = _unit_xy(actor, actor_unit)
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=int(getattr(actor, 'id', -1)),
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='make_away',
        target_id=int(getattr(resident, 'id', -1)),
        target_name=_officer_name(resident, -1),
        from_x=ax,
        from_y=ay,
        to_x=ax,
        to_y=ay,
        actor_troops_after=_troops(actor, actor_unit),
        detail={
            'gba_strategy_ladder_addr': int(ladder_addr),
            'gba_strategy_ladder_name': str(ladder_name),
            'gba_strategy_function_addr': GBA_BATTLE_AUTO_MAKE_AWAY_WRAPPER_ADDR,
            'battle_ai_action': 'make_away_08026590',
            'gate': gate,
            'waiting_officer_apply_080588ec': dict(move),
        },
    ))
    return True


def _battle_ai_local_enemy_count_0804d658(state: Any, battle: Any, actor: Any, unit: Any | None) -> dict[str, Any]:
    ax, ay = _unit_xy(actor, unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return {'move_ctx_addr': GBA_BATTLE_LOCAL_MOVE_CTX_ADDR, 'count': 0, 'candidate_officer_ids': (), 'reason': 'invalid_xy'}
    side = _side_for_unit(battle, actor, unit)
    low = _low_layer_for_battle(battle)
    seen: set[int] = set()
    candidates: list[int] = []
    cells: list[dict[str, Any]] = []
    for direction in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(low, ax, ay, direction, mode=1)
        if not proj.get('ok', False):
            cells.append({'direction': int(direction), 'ok': False})
            continue
        nx, ny = int(proj.get('x', -1)), int(proj.get('y', -1))
        found = 0xFFFF
        for enemy, enemy_unit, enemy_side in _alive_unit_rows(state, battle, 1 - int(side)):
            ex, ey = _unit_xy(enemy, enemy_unit)
            if ex == nx and ey == ny:
                found = int(getattr(enemy, 'id', 0xFFFF))
                if found not in seen:
                    seen.add(found)
                    candidates.append(found)
                break
        cells.append({'direction': int(direction), 'ok': True, 'x': nx, 'y': ny, 'officer_id': int(found)})
    return {
        'move_ctx_addr': GBA_BATTLE_LOCAL_MOVE_CTX_ADDR,
        'count': len(candidates),
        'candidate_officer_ids': tuple(candidates),
        'scan_cells': tuple(cells),
    }


def _battle_ai_nearest_enemy_0802ced4_0802cb60(state: Any, battle: Any, actor: Any, unit: Any | None) -> dict[str, Any]:
    ax, ay = _unit_xy(actor, unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return {
            'selector_addr': GBA_BATTLE_NEAREST_ENEMY_SELECTOR_ADDR,
            'distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR,
            'officer_id': 0xFFFF,
            'distance': 0xFFFF,
            'reason': 'invalid_xy',
        }
    side = _side_for_unit(battle, actor, unit)
    best: tuple[int, int] | None = None
    for enemy, enemy_unit, _enemy_side in _alive_unit_rows(state, battle, 1 - int(side)):
        ex, ey = _unit_xy(enemy, enemy_unit)
        if not gba_battle_route_valid_cell(ex, ey):
            continue
        dist = int(gba_battle_hex_distance(ax, ay, ex, ey))
        oid = int(getattr(enemy, 'id', 0xFFFF))
        key = (dist, oid)
        if best is None or key < best:
            best = key
    if best is None:
        return {
            'selector_addr': GBA_BATTLE_NEAREST_ENEMY_SELECTOR_ADDR,
            'distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR,
            'officer_id': 0xFFFF,
            'distance': 0xFFFF,
            'reason': 'no_enemy',
        }
    return {
        'selector_addr': GBA_BATTLE_NEAREST_ENEMY_SELECTOR_ADDR,
        'distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR,
        'officer_id': int(best[1]),
        'distance': int(best[0]),
        'reason': 'nearest_by_hex_distance',
    }


def _battle_ai_retreat_pursuit_score_0805746c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any | None,
    current: Any,
    current_unit: Any | None,
    flag: int,
) -> dict[str, Any]:
    flag_i = int(flag) & 0xFF
    active_head = _battle_ai_linked_root_active_head_0805bd98(state, current, current_unit)
    local_ctx: dict[str, Any] = {}
    nearest: dict[str, Any] = {}
    pressure_base = 0
    pressure_extra = 0
    if active_head:
        root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, actor, actor_unit)
        local_ctx = _battle_ai_local_enemy_count_0804d658(state, battle, root or actor, root_unit or actor_unit)
        local_count = int(local_ctx.get('count', 0) or 0)
        if local_count != 0:
            pressure_base = 0x50
            pressure_extra = max(0, local_count - 1) * 0x1E
            local_reason = 'local_enemy_count_nonzero'
        else:
            nearest = _battle_ai_nearest_enemy_0802ced4_0802cb60(state, battle, root or actor, root_unit or actor_unit)
            dist = int(nearest.get('distance', 0xFFFF) or 0xFFFF)
            pressure_extra = 0
            pressure_base = (0x64 - dist * 0x14) if 0 <= dist <= 3 else 0x14
            local_reason = 'nearest_enemy_distance_le_3' if 0 <= dist <= 3 else 'nearest_enemy_distance_default_20'
        local_ctx['linked_root_officer_id_0805a6b8'] = int(root_id)
    else:
        local_reason = 'linked_root_active_head_bit_clear'
    martial = _battle_ai_effective_martial_08006af4(current)
    intelligence = _battle_ai_effective_intelligence_08006bac(current)
    if flag_i == 1:
        stat_sum = _battle_u16(martial + intelligence)
        scaled = _battle_mul_div_floor_0807104c(stat_sum, 3, 2)
        after_sub = _battle_capped_halfword_subtract_08071194(scaled, 0x78)
        threshold = _battle_min_0806ac84(after_sub, 0x64)
        formula = 'flag1_min100_max0_floor((martial+intelligence)*3/2_minus_120)'
    elif active_head:
        max_stat = _battle_max_0806acb8(martial, intelligence)
        min_stat = _battle_min_0806ac84(martial, intelligence)
        weighted = _battle_u16(((max_stat << 2) + min_stat) // 2)
        pressure = _battle_u16(pressure_base + pressure_extra)
        after_sub = _battle_capped_halfword_subtract_08071194(weighted, pressure)
        threshold = _battle_min_0806ac84(after_sub, 0x64)
        scaled = weighted
        formula = 'flag0_active_head_min100_max0_floor((max*4+min)/2_minus_pressure)'
    else:
        scaled = 0
        after_sub = 0
        threshold = 0
        formula = 'flag0_active_head_bit_clear_threshold0_but_rng_called_then_forced_mark'
    roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
    random_success = bool(roll < int(threshold))
    marked = bool(random_success or (not active_head and flag_i == 0))
    pursuit_marker = bool(random_success)
    if marked and not active_head and flag_i == 0:
        pursuit_marker = False
    return {
        'score_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
        'officer_id': int(getattr(current, 'id', 0xFFFF)) if current is not None else 0xFFFF,
        'flag_arg': int(flag_i),
        'linked_root_active_head_0805bd98': bool(active_head),
        'linked_root_active_head_test_addr': GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR,
        'effective_martial_08006af4': int(martial),
        'effective_intelligence_08006bac': int(intelligence),
        'mul_div_floor_addr': GBA_BATTLE_MUL_DIV_FLOOR_HELPER_ADDR,
        'min_helper_addr': GBA_BATTLE_MIN_HELPER_ADDR,
        'max_helper_addr': GBA_BATTLE_MAX_HELPER_ADDR,
        'halfword_capped_subtract_addr': GBA_BATTLE_CAPPED_HALFWORD_SUBTRACT_HELPER_ADDR,
        'formula': formula,
        'scaled_or_weighted_score': int(scaled),
        'pressure_base': int(pressure_base),
        'pressure_extra': int(pressure_extra),
        'pressure_total': int(pressure_base + pressure_extra),
        'local_context_reason': local_reason,
        'local_enemy_context_0804d658': dict(local_ctx),
        'nearest_enemy_0802ced4_0802cb60': dict(nearest),
        'threshold_after_min100': int(threshold),
        'random_gate_addr': GBA_BATTLE_RANDOM_CHANCE_ADDR,
        'rng_roll_0_99': int(roll),
        'random_success': bool(random_success),
        'candidate_marked': bool(marked),
        'pursuit_marker': bool(pursuit_marker),
    }


def _battle_ai_runtime_b_record_preflight(
    state: Any,
    officer: Any,
    *,
    label: str,
) -> tuple[int, bytearray, bytearray, int]:
    if state is None or officer is None:
        raise ValueError(f'{label} requires materialized state and officer')
    oid = int(getattr(officer, 'id', -1))
    if not 1 <= oid <= 400:
        raise ValueError(f'{label} officer id must be in 1..400, got {oid}')
    table_value = getattr(state, 'gba_officer_runtime_b_table_raw', b'')
    if not isinstance(table_value, (bytes, bytearray, memoryview)):
        raise ValueError(f'{label} runtime-B table must be bytes-like')
    table = bytearray(bytes(table_value))
    if len(table) != 400 * 0x1C:
        raise ValueError(
            f'{label} runtime-B table must be exactly 0x{400 * 0x1C:X} bytes, '
            f'got 0x{len(table):X}'
        )
    start = (oid - 1) * 0x1C
    record = bytearray(table[start:start + 0x1C])
    officer_value = getattr(officer, 'gba_runtime_b_raw_record', b'')
    if not isinstance(officer_value, (bytes, bytearray, memoryview)):
        raise ValueError(f'{label} officer runtime-B record must be bytes-like')
    officer_record = bytes(officer_value)
    if len(officer_record) != 0x1C or officer_record != bytes(record):
        raise ValueError(f'{label} officer runtime-B record/table mirrors diverged')
    return oid, table, record, start


def _battle_ai_retreat_pursuit_damage_080571c8(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any | None,
    target_city_id: int,
    pressure: int,
) -> dict[str, Any]:
    oid, runtime_table, runtime_record, runtime_start = _battle_ai_runtime_b_record_preflight(
        state,
        actor,
        label='0x0805AD1C',
    )
    troops_before = int.from_bytes(runtime_record[0x12:0x14], 'little')
    projected_troops = _troops(actor, actor_unit)
    if projected_troops != troops_before:
        raise ValueError(
            f'0x0805ACF8 troop projection/raw mismatch for officer {oid}: '
            f'{projected_troops} != {troops_before}'
        )
    b14 = _battle_ai_runtime_b14_0805aee8(actor, actor_unit)
    b15 = _battle_ai_runtime_b15_0805af48(actor, actor_unit)
    guard_initial = _battle_u8(b15 + b14 + 0x32)
    pressure_half = _battle_u8(int(pressure) >> 1)
    guard_after_pressure = _battle_u8(guard_initial - min(guard_initial, pressure_half))
    loss_percent = _battle_u8(0x64 - min(0x64, guard_after_pressure))
    loss = _battle_mul_div_floor_0807104c(troops_before, loss_percent, 0x64)
    troops_after = max(0, int(troops_before) - int(loss))
    runtime_b_changed_offsets: tuple[int, ...] = ()
    if troops_before > 0:
        runtime_record[0x12:0x14] = (int(troops_after) & 0xFFFF).to_bytes(2, 'little')
        runtime_table[runtime_start:runtime_start + 0x1C] = runtime_record
        state.gba_officer_runtime_b_table_raw = bytes(runtime_table)
        actor.gba_runtime_b_raw_record = bytes(runtime_record)
        _set_troops(actor, actor_unit, troops_after)
        runtime_b_changed_offsets = tuple(
            runtime_start + offset
            for offset in (0x12, 0x13)
            if int(runtime_table[runtime_start + offset])
            != int((troops_before & 0xFFFF).to_bytes(2, 'little')[offset - 0x12])
        )
    return {
        'damage_addr': GBA_BATTLE_RETREAT_PURSUIT_DAMAGE_APPLY_ADDR,
        'troop_getter_addr': GBA_BATTLE_RUNTIME_B_TROOP_GETTER_ADDR,
        'troop_setter_addr': GBA_BATTLE_RUNTIME_B_TROOP_SETTER_ADDR,
        'morale_getter_addr': GBA_BATTLE_RUNTIME_B_MORALE_GETTER_ADDR,
        'training_getter_addr': GBA_BATTLE_RUNTIME_B_TRAINING_GETTER_ADDR,
        'capped_byte_subtract_addr': GBA_BATTLE_CAPPED_SUBTRACT_HELPER_ADDR,
        'mul_div_floor_addr': GBA_BATTLE_MUL_DIV_FLOOR_HELPER_ADDR,
        'officer_id': int(getattr(actor, 'id', 0xFFFF)) if actor is not None else 0xFFFF,
        'target_city_id': int(target_city_id),
        'troops_before': int(troops_before),
        'runtime_b14_0805aee8': int(b14),
        'runtime_b15_0805af48': int(b15),
        'guard_initial_u8': int(guard_initial),
        'pressure_arg': int(pressure),
        'pressure_half_u8': int(pressure_half),
        'guard_after_pressure_u8': int(guard_after_pressure),
        'loss_percent': int(loss_percent),
        'loss': int(loss),
        'troops_after': int(troops_after),
        'applied': bool(troops_before > 0),
        'runtime_b_changed_offsets': tuple(runtime_b_changed_offsets),
        'runtime_b_record_table_synced': True,
    }


def _battle_ai_retreat_pursuit_supply_transfer_08057130(state: Any, battle: Any, actor: Any, actor_unit: Any | None, target_city_id: int) -> dict[str, Any]:
    side = _side_for_unit(battle, actor, actor_unit)
    supply_carry = _battle_ai_supply_carry_0805c0dc(actor, actor_unit)
    special_gate = _battle_ai_special_terrain_global_gate_0803f000(battle)
    head_active = _battle_ai_head_active_0805bea8(actor, actor_unit)
    before = gba_battle_side_local_food_getter(state, side)
    transferred = 0
    target_city = _get_city(state, int(target_city_id))
    target_food_add: dict[str, Any] = {}
    supply_flag_write: dict[str, Any] = {}
    if supply_carry and special_gate != 0 and head_active:
        if target_city is None:
            raise ValueError(f'0x080A86A4 target city {int(target_city_id)} is not materialized')
        target_record_value = getattr(target_city, 'gba_runtime_raw_record', b'')
        if not isinstance(target_record_value, (bytes, bytearray, memoryview)):
            raise ValueError('0x080A86A4 target city runtime record must be bytes-like')
        target_record = bytes(target_record_value)
        if len(target_record) != 0x5C:
            raise ValueError(
                f'0x080A86A4 target city runtime record must be exactly 0x5C bytes, '
                f'got 0x{len(target_record):X}'
            )
        city_table_value = getattr(state, 'gba_city_runtime_table_raw', b'')
        if not isinstance(city_table_value, (bytes, bytearray, memoryview)):
            raise ValueError('0x080A86A4 city runtime table must be bytes-like')
        city_table = bytes(city_table_value)
        if len(city_table) != 43 * 0x5C:
            raise ValueError(
                f'0x080A86A4 city runtime table must be exactly 0x{43 * 0x5C:X} bytes, '
                f'got 0x{len(city_table):X}'
            )
        target_start = int(target_city_id) * 0x5C
        if not 0 <= int(target_city_id) < 43 or city_table[target_start:target_start + 0x5C] != target_record:
            raise ValueError('0x080A86A4 target city record/table mirrors diverged')
        runtime_preflight = _battle_ai_runtime_b_record_preflight(
            state,
            actor,
            label='0x0805C08C',
        )
        raw_flags = int.from_bytes(runtime_preflight[2][0x1A:0x1C], 'little')
        for obj in (actor, actor_unit):
            if obj is None or not hasattr(obj, 'battle_runtime_flags1a'):
                continue
            projected_flags = int(getattr(obj, 'battle_runtime_flags1a'))
            if projected_flags >= 0 and projected_flags != raw_flags:
                raise ValueError(
                    f'0x0805C08C flags projection/raw mismatch for officer '
                    f'{runtime_preflight[0]}: {projected_flags:#06x} != {raw_flags:#06x}'
                )
        mode_flag = _battle_mode_flag(battle)
        if mode_flag != 0 or int(side) != 0:
            current_raw = bytes(getattr(battle, 'gba_current_city_work_raw', b'') or b'')
            if len(current_raw) != 0x64:
                raise ValueError('0x0803D9B0 requires exact 0x64-byte current-city work')
        else:
            source_city = _current_battle_city(state, battle)
            if source_city is None:
                raise ValueError('0x0803D9B0 mode 0 side 0 current battle city is missing')
            source_record = bytes(getattr(source_city, 'gba_runtime_raw_record', b'') or b'')
            source_start = int(getattr(source_city, 'id', -1)) * 0x5C
            if (
                len(source_record) != 0x5C
                or not 0 <= int(getattr(source_city, 'id', -1)) < 43
                or city_table[source_start:source_start + 0x5C] != source_record
            ):
                raise ValueError('0x0803D9B0 current city record/table mirrors diverged')

        transferred = int(before.get('value', 0) or 0)
        gba_battle_side_local_food_setter(state, side, 0)
        if mode_flag != 0 or int(side) != 0:
            state.gba_last_battle_current_city_work = bytes(
                getattr(battle, 'gba_current_city_work_raw')
            )
        try:
            from .strategic_ai import gba_city_food_add_surface_080a86a4
        except Exception:  # pragma: no cover - standalone uploaded-file layout
            from strategic_ai import gba_city_food_add_surface_080a86a4  # type: ignore
        target_food_add = dict(
            gba_city_food_add_surface_080a86a4(
                state,
                int(target_city_id),
                int(transferred),
            )
        )
        fresh_city_table = bytearray(bytes(getattr(state, 'gba_city_runtime_table_raw')))
        fresh_target_record = bytes(getattr(target_city, 'gba_runtime_raw_record'))
        fresh_city_table[target_start:target_start + 0x5C] = fresh_target_record
        state.gba_city_runtime_table_raw = bytes(fresh_city_table)

        oid, runtime_table, runtime_record, runtime_start = runtime_preflight
        flags_before = int.from_bytes(runtime_record[0x1A:0x1C], 'little')
        flags_after = flags_before & ~0x0040
        runtime_record[0x1A:0x1C] = flags_after.to_bytes(2, 'little')
        runtime_table[runtime_start:runtime_start + 0x1C] = runtime_record
        state.gba_officer_runtime_b_table_raw = bytes(runtime_table)
        actor.gba_runtime_b_raw_record = bytes(runtime_record)
        for obj in (actor, actor_unit):
            if obj is not None and hasattr(obj, 'battle_runtime_flags1a'):
                setattr(obj, 'battle_runtime_flags1a', int(flags_after))
        supply_flag_write = {
            'addr': GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_SETTER_ADDR,
            'args': (int(oid), 0),
            'flags1a_before': int(flags_before),
            'flags1a_after': int(flags_after),
            'runtime_b_changed_offsets': tuple(
                runtime_start + offset
                for offset in (0x1A, 0x1B)
                if int(flags_before.to_bytes(2, 'little')[offset - 0x1A])
                != int(flags_after.to_bytes(2, 'little')[offset - 0x1A])
            ),
        }
    after = gba_battle_side_local_food_getter(state, side)
    return {
        'supply_transfer_addr': GBA_BATTLE_RETREAT_PURSUIT_SUPPLY_TRANSFER_ADDR,
        'side_getter_addr': GBA_BATTLE_OFFICER_SIDE_GETTER_ADDR,
        'supply_carry_bit_addr': GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_BIT_ADDR,
        'supply_carry_setter_addr': GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_SETTER_ADDR,
        'head_active_bit_addr': GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR,
        'special_terrain_global_gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR,
        'officer_id': int(getattr(actor, 'id', 0xFFFF)) if actor is not None else 0xFFFF,
        'target_city_id': int(target_city_id),
        'side': int(side),
        'conditions_met': bool(supply_carry and special_gate != 0 and head_active),
        'supply_carry_0805c0dc': bool(supply_carry),
        'special_terrain_0803f000': int(special_gate),
        'head_active_0805bea8': bool(head_active),
        'side_local_food_before_0803da04': dict(before),
        'side_local_food_after_0803da04': dict(after),
        'food_transferred': int(transferred),
        'target_city_food_add_080a86a4': dict(target_food_add),
        'supply_carry_write_0805c08c': dict(supply_flag_write),
    }


def _battle_ai_retreat_pursuit_scan_0805746c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any | None,
    target_city_id: int,
    flag: int,
    *,
    apply_post_effects: bool = True,
) -> dict[str, Any]:
    if actor is None:
        return {'ok': False, 'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR, 'reason': 'missing_actor'}
    flag_i = int(flag) & 0xFF
    current = actor
    current_unit = actor_unit
    trace: list[dict[str, Any]] = []
    scan_ids: list[int] = []
    scan_marks: list[int] = []
    marked_ids: list[int] = []
    pursuit_marker = False
    pressure_for_damage = 0
    seen: set[int] = set()
    work = dict(_battle_ai_current_work_result_state_0200f450_6(battle))
    while current is not None:
        oid = int(getattr(current, 'id', 0xFFFF))
        if oid in seen:
            raise ValueError(f'0x0805746C linked-next cycle at officer {oid}')
        if len(scan_ids) >= 3:
            raise ValueError(
                '0x0805746C native id/mark work arrays hold exactly three entries; '
                f'linked chain continues with officer {oid}'
            )
        seen.add(oid)
        next_id = _battle_ai_linked_next_0805ab40(current, current_unit)
        result_state_value = work.get('state_byte_6', work.get('value', 0xFF))
        result_state = int(0xFF if result_state_value is None else result_state_value)
        item_test_called = result_state != 5
        item_bits = 0
        special_item = False
        if item_test_called:
            runtime_a = bytes(getattr(current, 'gba_runtime_a_raw_record', b'') or b'')
            if len(runtime_a) != 0x14:
                raise ValueError(
                    f'0x0805C9A8 officer {oid} requires an exact 0x14-byte runtime-A record'
                )
            item_bits = int.from_bytes(runtime_a[0x04:0x08], 'little')
            special_item = bool(item_bits & 0x00700000)
        special_result = result_state == 5 or special_item or result_state == 6
        if special_result:
            reason = (
                'battle_work_result_state_5'
                if result_state == 5
                else 'special_item_bits_0805c9a8'
                if special_item
                else 'battle_work_result_state_6'
            )
            rec = {
                'officer_id': int(oid),
                'candidate_marked': True,
                'pursuit_marker': False,
                'reason': reason,
                'result_state_0200f450_6': int(result_state),
                'special_item_test_0805c9a8': {
                    'addr': GBA_BATTLE_RETREAT_SPECIAL_ITEM_TEST_ADDR,
                    'item_bitfield_getter_addr': GBA_BATTLE_OFFICER_ITEM_BITFIELD_GETTER_ADDR,
                    'called': bool(item_test_called),
                    'item_bits_080074ac': int(item_bits),
                    'mask': 0x00700000,
                    'return_value': 1 if special_item else 0,
                },
                'rng_called': False,
            }
            pursuit_marker = False
        else:
            rec = _battle_ai_retreat_pursuit_score_0805746c(state, battle, actor, actor_unit, current, current_unit, flag_i)
            rec['special_item_test_0805c9a8'] = {
                'addr': GBA_BATTLE_RETREAT_SPECIAL_ITEM_TEST_ADDR,
                'item_bitfield_getter_addr': GBA_BATTLE_OFFICER_ITEM_BITFIELD_GETTER_ADDR,
                'called': True,
                'item_bits_080074ac': int(item_bits),
                'mask': 0x00700000,
                'return_value': 0,
            }
            rec['rng_called'] = True
            pressure_for_damage = int(rec.get('pressure_total', 0) or 0)
            if bool(rec.get('random_success', False)):
                pursuit_marker = True
            if (
                not bool(rec.get('linked_root_active_head_0805bd98', False))
                and flag_i == 0
            ):
                pursuit_marker = False
        mark = 1 if bool(rec.get('candidate_marked', False)) else 0
        scan_ids.append(int(oid))
        scan_marks.append(int(mark))
        if mark and oid not in marked_ids:
            marked_ids.append(oid)
        rec['pursuit_marker_after_candidate'] = bool(pursuit_marker)
        rec['linked_next_0805ab40'] = int(next_id)
        rec['linked_next_saved_before_score_or_direct_mark'] = True
        rec['linked_next_getter_addr'] = GBA_BATTLE_LINKED_NEXT_GETTER_ADDR
        trace.append(rec)
        if next_id == 0xFFFF:
            break
        current = _get_officer(state, int(next_id))
        current_unit = _find_unit(battle, int(next_id)) if current is not None else None
        if current is None:
            raise ValueError(f'0x0805746C linked-next officer {int(next_id)} is not materialized')
    supply = {}
    damage = {}
    message = {}
    if pursuit_marker and bool(apply_post_effects):
        supply = _battle_ai_retreat_pursuit_supply_transfer_08057130(state, battle, actor, actor_unit, target_city_id)
        damage = _battle_ai_retreat_pursuit_damage_080571c8(state, battle, actor, actor_unit, target_city_id, pressure_for_damage)
        loss = int(damage.get('loss', 0) or 0)
        if loss != 0:
            gate = _battle_ai_current_officer_gate_0805c5dc(state, battle, actor)
            message_index = 0 if bool(gate.get('value', False)) else 1
            text_ptr = GBA_BATTLE_RETREAT_PURSUIT_RECEIVED_TEXT_PTR if message_index == 0 else GBA_BATTLE_RETREAT_PURSUIT_INFLICTED_TEXT_PTR
            message = {
                'string_table_addr': GBA_BATTLE_RETREAT_STRING_TABLE_ADDR,
                'message_index': int(message_index),
                'text_ptr': int(text_ptr),
                'officer_name': _officer_name(actor, -1),
                'loss': int(loss),
                'current_officer_gate_0805c5dc': dict(gate),
            }
    return {
        'ok': True,
        'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
        'flag_arg': int(flag_i),
        'target_city_id': int(target_city_id),
        'linked_scan_ids_max_3': tuple(scan_ids) + (0xFFFF,) * (3 - len(scan_ids)),
        'linked_scan_marks': tuple(scan_marks) + (0,) * (3 - len(scan_marks)),
        'scan_trace': tuple(trace),
        'marked_officer_ids': tuple(marked_ids),
        'pursuit_marker': bool(pursuit_marker),
        'pressure_for_damage': int(pressure_for_damage),
        'supply_transfer_08057130': dict(supply),
        'damage_080571c8': dict(damage),
        'post_message': dict(message),
        'post_effects_applied': bool(pursuit_marker and apply_post_effects),
        'writeback_addr': GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR,
    }


def _battle_ai_move_single_officer_to_city_0805746c(state: Any, actor: Any, target_city_id: int) -> dict[str, Any]:
    actor_id = int(getattr(actor, 'id', -1))
    target_city = _get_city(state, int(target_city_id))
    old_city = _get_city(state, int(getattr(actor, 'city_id', -1))) if actor is not None else None
    if actor is None or actor_id < 0 or target_city is None:
        return {
            'ok': False,
            'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
            'reason': 'actor_or_target_city_missing',
            'officer_id': int(actor_id),
            'target_city_id': int(target_city_id),
        }
    actor_force_id = _battle_ai_officer_owner_force_08006f48(actor)
    target_owner_before = _battle_ai_city_owner_force_080a8960(target_city)
    if old_city is not None:
        _remove_from_list_once(getattr(old_city, 'stationed_officers', []), actor_id)
    _append_unique(getattr(target_city, 'stationed_officers', []), actor_id)
    actor.city_id = int(getattr(target_city, 'id', target_city_id))
    actor.force_id = actor_force_id if actor_force_id != 0xFF else int(getattr(actor, 'force_id', -1))
    actor.is_captured = False
    # This helper is the broad playable projection used by still-open battle-AI
    # paths.  Native `0x0805746C` first builds a three-entry id/mark table and
    # delegates to `0x080572A0`; only marked entries reach
    # `0x0805EA54 -> 0x08009924`, while unmarked entries reach `0x0805E788`.
    # The strict player path above does not use this unconditional projection.
    neutral_claimed = False
    return {
        'ok': True,
        'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
        'officer_id': int(actor_id),
        'old_city_id': int(getattr(old_city, 'id', -1)) if old_city is not None else -1,
        'target_city_id': int(getattr(target_city, 'id', target_city_id)),
        'actor_force_id': int(actor_force_id),
        'target_owner_before_080a8960': int(target_owner_before),
        'target_owner_after': int(getattr(target_city, 'force_id', -1)),
        'neutral_city_claimed': bool(neutral_claimed),
        'strategic_city_insert_pending_0805ea54': True,
    }


def _battle_ai_move_officer_to_city_0805746c(
    state: Any,
    actor: Any,
    target_city_id: int,
    *,
    battle: Any | None = None,
    flag: int = 1,
) -> dict[str, Any]:
    if battle is None:
        battle = _battle(state)
    actor_unit = _find_unit(battle, int(getattr(actor, 'id', -1))) if actor is not None and battle is not None else None
    pursuit = _battle_ai_retreat_pursuit_scan_0805746c(state, battle, actor, actor_unit, target_city_id, flag)
    move_main = _battle_ai_move_single_officer_to_city_0805746c(state, actor, target_city_id)
    moved: list[dict[str, Any]] = [dict(move_main)]
    for oid in tuple(pursuit.get('marked_officer_ids', ()) or ()):
        if int(oid) == int(getattr(actor, 'id', -1)):
            continue
        member = _get_officer(state, int(oid))
        if member is None:
            moved.append({
                'ok': False,
                'apply_addr': GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
                'reason': 'marked_member_missing',
                'officer_id': int(oid),
                'target_city_id': int(target_city_id),
            })
            continue
        moved.append(_battle_ai_move_single_officer_to_city_0805746c(state, member, target_city_id))
    return {
        **move_main,
        'retreat_apply_flag': int(flag) & 0xFF,
        'pursuit_scan_0805746c': dict(pursuit),
        'writeback_080572a0': {
            'writeback_addr': GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR,
            'moved_officers': tuple(moved),
        },
        'native_pursuit_post_message_pending': False,
    }


def _battle_ai_mark_retreat_city_runtime(actor: Any, actor_unit: Any, selected_city_id: int, apply_addr: int) -> None:
    for obj in (actor, actor_unit):
        if obj is None:
            continue
        for attr, value in (
            ('battle_runtime_retreat_city_id', int(selected_city_id)),
            ('battle_runtime_retreat_city_apply_addr', int(apply_addr)),
        ):
            try:
                setattr(obj, attr, value)
            except Exception:
                pass


def _battle_ai_battle_class_0805bc24(officer: Any, unit: Any | None = None) -> int:
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('entry_battle_class', 'battle_entry_battle_class'):
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if 0 <= value <= 5:
                return value
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1)) if officer is not None else -1
    if flags >= 0:
        value = ((flags >> 8) & 0x07) - 1
        if 0 <= value <= 5:
            return value
    return -1


def _battle_ai_side_from_mode_0803ff80(mode: int) -> int:
    mode_i = int(mode)
    if mode_i < 0:
        return -1
    return 0 if mode_i <= 2 else 1


def _battle_ai_linked_root_active_head_0805bd98(
    state: Any,
    officer: Any,
    unit: Any | None = None,
) -> bool:
    """Test runtime-B ``+0x1A bit 0x08`` on ``0x0805A6B8(officer)``.

    Native ``0x0805BD98`` does not compare the input officer with its linked
    root.  That identity predicate is ``0x0805A708``.  Instead it resolves the
    linked root and tests bit ``0x08`` on the root record, so linked members
    inherit the root's active-head result.
    """
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(
        state,
        officer,
        unit,
    )
    if root is None or int(root_id) < 0:
        return False
    return _battle_ai_runtime_flag_bit_1a(root, root_unit, 0x0008)


def _battle_ai_live_unit_by_officer_id(battle: Any, officer_id: int):
    oid = int(officer_id)
    for unit in list(getattr(battle, 'units', []) or []):
        if int(getattr(unit, 'officer_id', getattr(unit, 'id', -1))) == oid:
            return unit
    return None


def _battle_ai_mode_next_0805a890(officer: Any, unit: Any | None = None) -> int:
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('mode_next_officer_id', 'battle_runtime_mode_next_officer_id'):
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            return value if value >= 0 else 0xFFFF
    return 0xFFFF


def _battle_ai_mode_ring_candidates(state: Any, battle: Any, mode: int) -> tuple[tuple[Any, Any], ...]:
    mode_i = int(mode)
    rows: list[tuple[Any, Any]] = []
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        off = _get_officer(state, oid)
        if off is None or not bool(getattr(off, 'is_alive', True)):
            continue
        if _unit_marked_run_away(off, unit) or _troops(off, unit) <= 0:
            continue
        if _battle_ai_battle_class_0805bc24(off, unit) != mode_i:
            continue
        rows.append((off, unit))
    return tuple(rows)


def _battle_ai_mode_ring_head_0803fe9c(state: Any, battle: Any, mode: int) -> tuple[Any, Any] | tuple[None, None]:
    rows = _battle_ai_mode_ring_candidates(state, battle, mode)
    if not rows:
        return (None, None)
    row_ids = {int(getattr(off, 'id', -1)) for off, _unit in rows}
    referenced: set[int] = set()
    for off, unit in rows:
        nxt = _battle_ai_mode_next_0805a890(off, unit)
        if int(nxt) in row_ids:
            referenced.add(int(nxt))
    for off, unit in rows:
        if int(getattr(off, 'id', -1)) not in referenced:
            return (off, unit)
    return rows[0]


def _battle_ai_mode_ring_rows_0803fe9c(state: Any, battle: Any, mode: int, *, include_active_head_bit_clear: bool = True) -> tuple[tuple[Any, Any], ...]:
    head, head_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, mode)
    if head is None:
        return ()
    out: list[tuple[Any, Any]] = []
    seen: set[int] = set()
    current = head
    current_unit = head_unit
    while current is not None:
        oid = int(getattr(current, 'id', -1))
        if oid < 0 or oid in seen:
            break
        seen.add(oid)
        if include_active_head_bit_clear or _battle_ai_linked_root_active_head_0805bd98(state, current, current_unit):
            out.append((current, current_unit))
        nxt = _battle_ai_mode_next_0805a890(current, current_unit)
        if int(nxt) == 0xFFFF:
            break
        current = _get_officer(state, int(nxt))
        current_unit = _battle_ai_live_unit_by_officer_id(battle, int(nxt))
        if current is None or current_unit is None:
            break
        if _battle_ai_battle_class_0805bc24(current, current_unit) != int(mode):
            break
        if _unit_marked_run_away(current, current_unit) or _troops(current, current_unit) <= 0:
            break
    return tuple(out)


def _battle_ai_mode_ring_trace_08040834(state: Any, battle: Any, mode: int, *, include_active_head_bit_clear: bool = False) -> dict[str, Any]:
    rows = _battle_ai_mode_ring_rows_0803fe9c(state, battle, mode, include_active_head_bit_clear=include_active_head_bit_clear)
    head, _head_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, mode)
    return {
        'collector_addr': GBA_BATTLE_MODE_RING_COLLECTOR_ADDR,
        'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
        'mode_next_getter_addr': GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR,
        'linked_root_active_head_test_addr': GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR,
        'mode': int(mode),
        'include_active_head_bit_clear': bool(include_active_head_bit_clear),
        'head_officer_id_0803fe9c': int(getattr(head, 'id', 0xFFFF)) if head is not None else 0xFFFF,
        'officer_ids': tuple(int(getattr(off, 'id', -1)) for off, _unit in rows),
        'count': len(rows),
        'mode_ring_source': 'runtime_b_mode_next_0805a890',
        'native_mode_ring_byte_materialized': True,
    }


def _battle_ai_mode_count_08040834_for_side(state: Any, battle: Any, side: int, *, include_active_head_bit_clear: bool = False) -> tuple[int, tuple[dict[str, Any], ...]]:
    side_i = int(side) & 1
    traces: list[dict[str, Any]] = []
    total = 0
    for mode in range(6):
        if _battle_ai_side_from_mode_0803ff80(mode) != side_i:
            continue
        rec = _battle_ai_mode_ring_trace_08040834(state, battle, mode, include_active_head_bit_clear=include_active_head_bit_clear)
        traces.append(rec)
        total += int(rec.get('count', 0))
    return total, tuple(traces)


def _battle_ai_current_city_map_class_0200f3ec_0c(battle: Any) -> tuple[int, str]:
    raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 0x0C:
        return int(bytes(raw)[0x0C]) & 0xFF, 'gba_current_city_work_raw+0x0c'
    return int(getattr(battle, 'terrain_map_class', 0) or 0) & 0xFF, 'BattleState.terrain_map_class'


def _battle_ai_readiness_seed_0805b6f8(state: Any, battle: Any, officer: Any, unit: Any | None) -> dict[str, Any]:
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'0x0805B6F8 requires a materialized linked-root officer: {int(root_id)}')
    map_class, map_class_source = _battle_ai_current_city_map_class_0200f3ec_0c(battle)
    naval_special = (
        _battle_ai_special_terrain_global_gate_0803f000(battle) == 0
        and 0x13 <= int(map_class) <= 0x15
    )
    unit_type = _battle_ai_unit_type(root, root_unit)
    if naval_special:
        seed = 0x0C
        reason = '0x0803ef78_special_map_class_0x13_0x15'
    elif unit_type == GBA_BATTLE_UNIT_CAVALRY:
        seed = 0x0F
        reason = '0x0805ba64_cavalry'
    elif unit_type in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT):
        seed = 0x06
        reason = '0x0805bb6c_siege_unit'
    else:
        seed = int(gba_battle_initial_readiness_seed(root)) & 0xFF
        reason = 'runtime_b14_b15_formula'
    return {
        'seed': int(seed),
        'root_officer_id': int(root_id),
        'unit_type': int(unit_type),
        'map_class_0200f3ec_0c': int(map_class),
        'map_class_source': str(map_class_source),
        'reason': str(reason),
        'seed_addr': 0x0805B6F8,
    }


def _battle_ai_linked_root_readiness_0805b044(state: Any, battle: Any, officer: Any, unit: Any | None) -> int:
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'0x0805B044 requires a materialized linked-root officer: {int(root_id)}')
    try:
        return int(getattr(root, 'battle_runtime_b16')) & 0xFF
    except Exception:
        return int(getattr(root_unit, 'runtime_readiness_byte', 0) if root_unit is not None else 0) & 0xFF


def _battle_ai_patch_runtime_b_raw_field(
    state: Any,
    root: Any,
    root_id: int,
    *,
    offset: int,
    size: int,
    value: int,
    label: str,
) -> dict[str, Any]:
    """Patch one confirmed runtime-B field in both available raw mirrors."""
    offset_i = int(offset)
    size_i = int(size)
    if size_i not in (1, 2) or offset_i < 0 or offset_i + size_i > 0x1C:
        raise ValueError(f'{label} invalid runtime-B field +0x{offset_i:X}/0x{size_i:X}')
    mask = (1 << (size_i * 8)) - 1
    after = int(value) & mask

    record_raw = getattr(root, 'gba_runtime_b_raw_record', b'')
    if isinstance(record_raw, memoryview):
        record_raw = record_raw.tobytes()
    elif isinstance(record_raw, bytearray):
        record_raw = bytes(record_raw)
    record_before: int | None = None
    record_patched = False
    if record_raw:
        if not isinstance(record_raw, bytes) or len(record_raw) < 0x1C:
            raise ValueError(
                f'{label} root runtime-B raw record must be at least 0x1C bytes, got '
                f'{len(record_raw) if hasattr(record_raw, "__len__") else "non-bytes"}'
            )
        record_buf = bytearray(record_raw)
        record_before = int.from_bytes(record_buf[offset_i:offset_i + size_i], 'little')
        record_buf[offset_i:offset_i + size_i] = after.to_bytes(size_i, 'little')
        root.gba_runtime_b_raw_record = bytes(record_buf)
        record_patched = True

    table_raw = getattr(state, 'gba_officer_runtime_b_table_raw', b'') if state is not None else b''
    if isinstance(table_raw, memoryview):
        table_raw = table_raw.tobytes()
    elif isinstance(table_raw, bytearray):
        table_raw = bytes(table_raw)
    table_before: int | None = None
    table_patched = False
    table_write_offset: int | None = None
    if table_raw:
        if not isinstance(table_raw, bytes):
            raise ValueError(f'{label} runtime-B table mirror must be bytes')
        if not 1 <= int(root_id) <= 400:
            raise ValueError(f'{label} cannot address root officer {int(root_id)} in the 1..400 runtime-B table')
        table_write_offset = (int(root_id) - 1) * 0x1C + offset_i
        if len(table_raw) < table_write_offset + size_i:
            raise ValueError(
                f'{label} runtime-B table mirror is too short for officer {int(root_id)}: {len(table_raw)}'
            )
        table_buf = bytearray(table_raw)
        table_before = int.from_bytes(
            table_buf[table_write_offset:table_write_offset + size_i], 'little'
        )
        table_buf[table_write_offset:table_write_offset + size_i] = after.to_bytes(size_i, 'little')
        state.gba_officer_runtime_b_table_raw = bytes(table_buf)
        table_patched = True

    return {
        'root_officer_id': int(root_id),
        'offset': int(offset_i),
        'size': int(size_i),
        'after_value': int(after),
        'officer_record_present': bool(record_raw),
        'officer_record_before_value': record_before,
        'officer_record_patched': bool(record_patched),
        'state_table_present': bool(table_raw),
        'state_table_before_value': table_before,
        'state_table_write_offset': table_write_offset,
        'state_table_patched': bool(table_patched),
    }


def _battle_ai_set_linked_root_readiness_0805b070(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
    value: int,
) -> dict[str, Any]:
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    before = _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit)
    after = int(value) & 0xFF
    if root is not None:
        root.battle_runtime_b16 = after
    root_unit_id = -1
    if root_unit is not None:
        root_unit.runtime_readiness_byte = after
        root_unit_id = int(getattr(root_unit, 'id', -1))
    raw_sync = _battle_ai_patch_runtime_b_raw_field(
        state,
        root,
        int(root_id),
        offset=0x16,
        size=1,
        value=after,
        label='0x0805B070',
    )
    return {
        'setter_addr': 0x0805B070,
        'getter_addr': 0x0805B044,
        'root_officer_id': int(root_id),
        'before': int(before),
        'after': int(after),
        'synced_root_battle_unit_id': int(root_unit_id),
        'raw_mirror_write': dict(raw_sync),
    }


def _battle_taiki_mode_next_strict_0805a890(officer: Any, unit: Any | None) -> int:
    values: list[tuple[str, int]] = []
    if unit is not None and hasattr(unit, 'mode_next_officer_id'):
        raw = int(getattr(unit, 'mode_next_officer_id'))
        values.append(('BattleUnit.mode_next_officer_id', raw if raw >= 0 else 0xFFFF))
    if officer is not None and hasattr(officer, 'battle_runtime_mode_next_officer_id'):
        raw = int(getattr(officer, 'battle_runtime_mode_next_officer_id'))
        values.append(('Officer.battle_runtime_mode_next_officer_id', raw if raw >= 0 else 0xFFFF))
    if not values:
        raise ValueError('0x0805A890 requires a materialized runtime-B +0x0C mode-next field')
    if len({value for _source, value in values}) != 1:
        raise ValueError(f'0x0805A890 decoded mode-next mirrors diverged: {values}')
    return int(values[0][1]) & 0xFFFF


def _battle_taiki_mode_ring_rows_strict_0803fe9c(
    state: Any,
    battle: Any,
    mode: int,
) -> tuple[tuple[Any, Any], ...]:
    """Resolve one materialized mode ring without accepting broken chains."""
    mode_i = int(mode) & 0xFF
    candidate_rows: list[tuple[Any, Any]] = []
    for unit in list(getattr(battle, 'units', []) or []):
        officer_id = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        officer = _get_officer(state, officer_id)
        if officer is None:
            raise ValueError(f'0x0803FE9C mode {mode_i} has a battle unit without officer {officer_id}')
        if _battle_ai_battle_class_0805bc24(officer, unit) == mode_i:
            candidate_rows.append((officer, unit))
    candidates = tuple(candidate_rows)
    if not candidates:
        return ()
    by_id: dict[int, tuple[Any, Any]] = {}
    next_by_id: dict[int, int] = {}
    referenced: set[int] = set()
    for officer, unit in candidates:
        officer_id = int(getattr(officer, 'id', -1))
        if officer_id < 0 or officer_id in by_id:
            raise ValueError(f'0x0803FE9C mode {mode_i} has an invalid/duplicate officer id {officer_id}')
        by_id[officer_id] = (officer, unit)
    for officer_id, (officer, unit) in by_id.items():
        next_id = _battle_taiki_mode_next_strict_0805a890(officer, unit)
        next_by_id[officer_id] = int(next_id)
        if next_id != 0xFFFF:
            if next_id not in by_id:
                raise ValueError(
                    f'0x0805A890 mode {mode_i} officer {officer_id} points outside the '
                    f'materialized ring to {next_id}'
                )
            referenced.add(int(next_id))
    heads = tuple(officer_id for officer_id in by_id if officer_id not in referenced)
    if len(heads) != 1:
        raise ValueError(f'0x0803FE9C mode {mode_i} requires one materialized head, got {heads}')
    out: list[tuple[Any, Any]] = []
    seen: set[int] = set()
    current = int(heads[0])
    while current != 0xFFFF:
        if current in seen:
            raise ValueError(f'0x0805A890 mode {mode_i} cycle at officer {current}')
        seen.add(current)
        row = by_id.get(current)
        if row is None:
            raise ValueError(f'0x0805A890 mode {mode_i} omits officer {current}')
        out.append(row)
        current = int(next_by_id[current])
    if seen != set(by_id):
        missing = tuple(sorted(set(by_id) - seen))
        raise ValueError(f'0x0803FE9C mode {mode_i} has disconnected materialized officers {missing}')
    return tuple(out)


def _battle_taiki_linked_chain_strict_0805ab40(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
) -> tuple[tuple[Any, Any | None], ...]:
    root_id = int(getattr(officer, 'linked_root_officer_id', getattr(officer, 'id', -1)))
    if root_id < 0:
        raise ValueError('0x0805AB40 requires a materialized linked-root id')
    current = officer
    current_unit = unit
    out: list[tuple[Any, Any | None]] = []
    seen: set[int] = set()
    while current is not None:
        officer_id = int(getattr(current, 'id', -1))
        if officer_id < 0 or officer_id in seen:
            raise ValueError(f'0x0805AB40 linked chain cycle/invalid id at {officer_id}')
        member_root = int(getattr(current, 'linked_root_officer_id', officer_id))
        if member_root != root_id:
            raise ValueError(
                f'0x0805AB40 linked-root mismatch: officer {officer_id} has {member_root}, expected {root_id}'
            )
        seen.add(officer_id)
        out.append((current, current_unit))
        next_id = _battle_ai_linked_next_0805ab40(current, current_unit)
        if next_id == 0xFFFF:
            break
        current = _get_officer(state, int(next_id))
        if current is None:
            raise ValueError(f'0x0805AB40 linked officer {next_id} is not materialized')
        current_unit = _battle_ai_live_unit_by_officer_id(battle, int(next_id))
    return tuple(out)


def _battle_taiki_runtime_b_value(officer: Any, offset: int) -> int:
    attrs = {
        0x12: ('battle_runtime_b12', 0xFFFF),
        0x14: ('battle_runtime_b14', 0xFF),
        0x15: ('battle_runtime_b15', 0xFF),
        0x17: ('battle_runtime_b17', 0xFF),
    }
    if int(offset) not in attrs or officer is None:
        raise ValueError(f'unsupported TAIKI runtime-B field +0x{int(offset):X}')
    attr, mask = attrs[int(offset)]
    value = int(getattr(officer, attr, -1))
    if value < 0 or value > int(mask):
        raise ValueError(
            f'TAIKI requires materialized Officer.{attr} for officer '
            f'{int(getattr(officer, "id", -1))}: {value}'
        )
    return int(value) & int(mask)


def _battle_taiki_set_runtime_b_field(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
    *,
    offset: int,
    size: int,
    value: int,
    label: str,
) -> dict[str, Any]:
    officer_id = int(getattr(officer, 'id', -1))
    before = _battle_taiki_runtime_b_value(officer, int(offset))
    mask = (1 << (int(size) * 8)) - 1
    after = int(value) & mask
    raw_sync = _battle_ai_patch_runtime_b_raw_field(
        state,
        officer,
        officer_id,
        offset=int(offset),
        size=int(size),
        value=int(after),
        label=str(label),
    )
    officer_attr = {
        0x12: 'battle_runtime_b12',
        0x14: 'battle_runtime_b14',
        0x15: 'battle_runtime_b15',
        0x17: 'battle_runtime_b17',
    }[int(offset)]
    setattr(officer, officer_attr, int(after))
    unit_before: dict[str, int] = {}
    unit_attrs = {
        0x12: ('soldiers', 'troop_count', 'battle_runtime_b12'),
        0x14: ('morale', 'battle_runtime_b14'),
        0x15: ('training', 'battle_runtime_b15'),
        0x17: ('wait_recovery',),
    }[int(offset)]
    if unit is not None:
        for attr in unit_attrs:
            if hasattr(unit, attr):
                unit_before[attr] = int(getattr(unit, attr))
                setattr(unit, attr, int(after))
    return {
        'label': str(label),
        'officer_id': int(officer_id),
        'offset': int(offset),
        'size': int(size),
        'before': int(before),
        'after': int(after),
        'unit_mirror_before': dict(unit_before),
        'unit_mirror_after': {attr: int(getattr(unit, attr)) for attr in unit_before} if unit is not None else {},
        'raw_mirror_write': dict(raw_sync),
    }


def gba_battle_taiki_kaifuku_0804c990(
    state: Any,
    battle: Any | None = None,
    *,
    mode: int | None = None,
) -> dict[str, Any]:
    """Execute the exact per-mode wait-recovery subrunner at ``0x0804C990``."""
    battle = battle if battle is not None else _battle(state)
    if battle is None:
        raise ValueError('0x0804C990 requires a materialized BattleState')
    if mode is None:
        mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
        if not bool(mode_info.get('ok', False)):
            raise ValueError('0x0804C990 requires current mode 0x0200F450+2')
        mode_i = int(mode_info['mode'])
    else:
        mode_i = int(mode) & 0xFF
        mode_info = {'ok': True, 'mode': int(mode_i), 'source': 'explicit_turn_order_entry'}
    if not 0 <= mode_i <= 5:
        raise ValueError(f'0x0804C990 mode must be 0..5, got {mode_i}')
    seed_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    rows = _battle_taiki_mode_ring_rows_strict_0803fe9c(state, battle, mode_i)
    unit_rows: list[dict[str, Any]] = []
    for current, current_unit in rows:
        current_id = int(getattr(current, 'id', -1))
        next_mode = _battle_taiki_mode_next_strict_0805a890(current, current_unit)
        linked = _battle_taiki_linked_chain_strict_0805ab40(
            state,
            battle,
            current,
            current_unit,
        )
        cap = max(0, 100 - 5 * _battle_ai_officer_status_bucket_08007d5c(current))
        member_steps: list[dict[str, Any]] = []
        for member, _member_unit in linked:
            ended = _battle_ai_linked_root_action_ended_0805c15c(
                state,
                battle,
                current,
                current_unit,
            )
            step: dict[str, Any] = {
                'iter_officer_id': int(getattr(member, 'id', -1)),
                'linked_next_0805ab40': int(_battle_ai_linked_next_0805ab40(member, _member_unit)),
                'action_ended_0805c15c': dict(ended),
                'write_0805b23c': {},
            }
            if not bool(ended['value']):
                before = _battle_taiki_runtime_b_value(current, 0x17)
                after = min(int(cap), int(before) + 5)
                write = _battle_taiki_set_runtime_b_field(
                    state,
                    battle,
                    current,
                    current_unit,
                    offset=0x17,
                    size=1,
                    value=after,
                    label='0x0805B23C',
                )
                write.update({
                    'capped_add_addr': GBA_BATTLE_WAIT_RECOVERY_CAPPED_ADD_ADDR,
                    'cap_addr': GBA_BATTLE_WAIT_RECOVERY_CAP_ADDR,
                    'getter_addr': GBA_BATTLE_RUNTIME_B_WAIT_GETTER_ADDR,
                    'setter_addr': GBA_BATTLE_RUNTIME_B_WAIT_SETTER_ADDR,
                    'amount_u8': 5,
                    'wound_bucket_08007d5c': _battle_ai_officer_status_bucket_08007d5c(current),
                    'cap_u8': int(cap),
                })
                step['write_0805b23c'] = dict(write)
            member_steps.append(step)
        unit_rows.append({
            'officer_id': int(current_id),
            'mode_next_0805a890': int(next_mode),
            'linked_member_ids_0805ab40': tuple(int(getattr(row[0], 'id', -1)) for row in linked),
            'member_steps': tuple(member_steps),
            'wait_recovery_after': _battle_taiki_runtime_b_value(current, 0x17),
        })
    seed_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    return {
        'runner_addr': GBA_BATTLE_TAIKI_KAIFUKU_ADDR,
        'mark_addr': 0x08070924,
        'mark_text': 'TAIKI_KAIFUKU',
        'mode': int(mode_i),
        'mode_source': dict(mode_info),
        'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
        'mode_next_getter_addr': GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR,
        'linked_next_getter_addr': GBA_BATTLE_LINKED_NEXT_GETTER_ADDR,
        'mode_officer_ids': tuple(int(getattr(row[0], 'id', -1)) for row in rows),
        'unit_rows': tuple(unit_rows),
        'rng_seed_before': seed_before,
        'rng_seed_after': seed_after,
        'rng_calls': 0,
        'native_return': {
            'kind': 'saved_lr_in_r0_not_business_value',
            'pop_saved_lr_into_r0_addr': 0x0804CA34,
            'bx_r0_addr': 0x0804CA36,
            'only_direct_caller_return_thumb': GBA_BATTLE_TAIKI_KAIFUKU_RETURN_THUMB,
        },
        'route_work_writes': (),
    }


def _battle_taiki_fire_supply_decay_0804ca38(state: Any, side: int) -> dict[str, Any]:
    before = gba_battle_side_local_food_getter(state, int(side))
    amount = _battle_mul_div_floor_0807104c(int(before['value']), 30, 100)
    subtract = gba_battle_side_local_food_subtract(state, int(side), int(amount))
    return {
        'runner_addr': GBA_BATTLE_TAIKI_FIRE_SUPPLY_DECAY_ADDR,
        'side': int(side) & 1,
        'getter_0803da04': dict(before),
        'mul_div_0807104c': {'a': int(before['value']), 'b': 30, 'c': 100, 'result_u16': int(amount)},
        'subtract_0803dab0': dict(subtract),
    }


def _battle_taiki_fire_unit_apply_0804ca7c(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any,
) -> dict[str, Any]:
    officer_id = int(getattr(officer, 'id', -1))
    troops_before = _battle_taiki_runtime_b_value(officer, 0x12)
    percent = _battle_mul_div_floor_0807104c(troops_before, 35, 100)
    amount = _battle_u16(500 + int(percent))
    after_subtract = _battle_capped_halfword_subtract_08071194(troops_before, amount)
    subtract_write = _battle_taiki_set_runtime_b_field(
        state,
        battle,
        officer,
        unit,
        offset=0x12,
        size=2,
        value=after_subtract,
        label='0x0805AD9C',
    )
    subtract_write['subtract_addr'] = GBA_BATTLE_RUNTIME_B_TROOP_SUBTRACT_ADDR
    troop_write = dict(subtract_write)
    carry = _battle_ai_supply_carry_0805c0dc(officer, unit)
    side = _battle_ai_side_from_mode_0803ff80(_battle_ai_battle_class_0805bc24(officer, unit))
    morale_write: dict[str, Any] = {}
    training_write: dict[str, Any] = {}
    supply_write: dict[str, Any] = {}
    terminal = int(after_subtract) <= 99
    if terminal:
        troop_write = _battle_taiki_set_runtime_b_field(
            state,
            battle,
            officer,
            unit,
            offset=0x12,
            size=2,
            value=0,
            label='0x0805AD1C',
        )
        troop_write.update({
            'subtract_addr': GBA_BATTLE_RUNTIME_B_TROOP_SUBTRACT_ADDR,
            'subtract_result_before_zero': int(after_subtract),
            'terminal_zero_setter_addr': GBA_BATTLE_RUNTIME_B_TROOP_SETTER_ADDR,
        })
        morale_write = _battle_taiki_set_runtime_b_field(
            state,
            battle,
            officer,
            unit,
            offset=0x14,
            size=1,
            value=0,
            label='0x0805AF0C',
        )
        morale_write['setter_addr'] = GBA_BATTLE_RUNTIME_B_MORALE_SETTER_ADDR
        training_write = _battle_taiki_set_runtime_b_field(
            state,
            battle,
            officer,
            unit,
            offset=0x15,
            size=1,
            value=0,
            label='0x0805AF6C',
        )
        training_write['setter_addr'] = GBA_BATTLE_RUNTIME_B_TRAINING_SETTER_ADDR
        if carry:
            supply_write = gba_battle_side_local_food_setter(state, side, 0)
    elif carry:
        supply_write = _battle_taiki_fire_supply_decay_0804ca38(state, side)
    return {
        'runner_addr': GBA_BATTLE_TAIKI_FIRE_UNIT_APPLY_ADDR,
        'officer_id': int(officer_id),
        'troops_before_0805acf8': int(troops_before),
        'mul_div_0807104c': {'a': int(troops_before), 'b': 35, 'c': 100, 'result_u16': int(percent)},
        'subtract_amount_u16': int(amount),
        'subtract_result_u16': int(after_subtract),
        'terminal_le_99': bool(terminal),
        'subtract_write_0805ad9c': dict(subtract_write),
        'troop_write': dict(troop_write),
        'morale_write': dict(morale_write),
        'training_write': dict(training_write),
        'supply_carry_0805c0dc': bool(carry),
        'side_0805bd18': int(side),
        'supply_write': dict(supply_write),
        'runtime_b_after': {
            'b12': _battle_taiki_runtime_b_value(officer, 0x12),
            'b14': _battle_taiki_runtime_b_value(officer, 0x14),
            'b15': _battle_taiki_runtime_b_value(officer, 0x15),
        },
    }


def gba_battle_taiki_fire_0804cb40(
    state: Any,
    battle: Any | None = None,
    *,
    mode: int | None = None,
) -> dict[str, Any]:
    """Execute the exact per-mode fire-cell subrunner at ``0x0804CB40``."""
    battle = battle if battle is not None else _battle(state)
    if battle is None:
        raise ValueError('0x0804CB40 requires a materialized BattleState')
    if mode is None:
        mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
        if not bool(mode_info.get('ok', False)):
            raise ValueError('0x0804CB40 requires current mode 0x0200F450+2')
        mode_i = int(mode_info['mode'])
    else:
        mode_i = int(mode) & 0xFF
        mode_info = {'ok': True, 'mode': int(mode_i), 'source': 'explicit_turn_order_entry'}
    if not 0 <= mode_i <= 5:
        raise ValueError(f'0x0804CB40 mode must be 0..5, got {mode_i}')
    seed_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    rows = _battle_taiki_mode_ring_rows_strict_0803fe9c(state, battle, mode_i)
    unit_rows: list[dict[str, Any]] = []
    processed_local = False
    for current, current_unit in rows:
        next_mode = _battle_taiki_mode_next_strict_0805a890(current, current_unit)
        cell_effect = _battle_ai_current_cell_effect_predicate_0805c614(
            state,
            battle,
            current,
            current_unit,
        )
        ended: dict[str, Any] = {}
        apply: dict[str, Any] = {}
        if bool(cell_effect['allowed']):
            ended = _battle_ai_linked_root_action_ended_0805c15c(
                state,
                battle,
                current,
                current_unit,
            )
            if not bool(ended['value']):
                apply = _battle_taiki_fire_unit_apply_0804ca7c(
                    state,
                    battle,
                    current,
                    current_unit,
                )
                processed_local = True
        unit_rows.append({
            'officer_id': int(getattr(current, 'id', -1)),
            'mode_next_0805a890': int(next_mode),
            'current_cell_effect_0805c614': dict(cell_effect),
            'action_ended_0805c15c': dict(ended),
            'apply_0804ca7c': dict(apply),
        })
    seed_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    return {
        'runner_addr': GBA_BATTLE_TAIKI_FIRE_ADDR,
        'mark_addr': 0x08070924,
        'mark_text': 'TAIKI_FIRE',
        'mode': int(mode_i),
        'mode_source': dict(mode_info),
        'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
        'mode_next_getter_addr': GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR,
        'mode_officer_ids': tuple(int(getattr(row[0], 'id', -1)) for row in rows),
        'unit_rows': tuple(unit_rows),
        'processed_local': bool(processed_local),
        'processed_local_is_not_native_return': True,
        'rng_seed_before': seed_before,
        'rng_seed_after': seed_after,
        'rng_calls': 0,
        'native_return': {
            'kind': 'saved_lr_in_r0_not_processed_local',
            'pop_saved_lr_into_r0_addr': 0x0804CBD0,
            'bx_r0_addr': 0x0804CBD2,
            'only_direct_caller_return_thumb': GBA_BATTLE_TAIKI_FIRE_RETURN_THUMB,
        },
        'route_work_writes': (),
    }


def gba_battle_set_turn_table_0804cbd4(state: Any, battle: Any) -> dict[str, Any]:
    """Build the exact two-group mode byte list used by ``SET_TURNTBL``."""
    output: list[int] = []
    scans: list[dict[str, Any]] = []
    for group in range(2):
        for slot in range(6):
            table_index = group * 6 + slot
            mode = int(GBA_BATTLE_TURN_TABLE_SOURCE[table_index])
            first, first_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, mode)
            rec: dict[str, Any] = {
                'group': int(group),
                'slot': int(slot),
                'table_index': int(table_index),
                'mode': int(mode),
                'first_officer_id_0803fe9c': int(getattr(first, 'id', 0xFFFF)) if first is not None else 0xFFFF,
                'accepted': False,
                'readiness_writes': (),
            }
            if first is None:
                rec['reason'] = 'empty_mode_ring'
                scans.append(rec)
                continue
            first_active_head = _battle_ai_linked_root_active_head_0805bd98(state, first, first_unit)
            first_side = _battle_ai_side_from_mode_0803ff80(_battle_ai_battle_class_0805bc24(first, first_unit))
            rec['first_linked_root_active_head_0805bd98'] = bool(first_active_head)
            rec['first_side_0805bd18'] = int(first_side)
            if first_active_head and int(first_side) != int(group):
                rec['reason'] = 'active_head_side_group_mismatch'
                scans.append(rec)
                continue
            writes: list[dict[str, Any]] = []
            for current, current_unit in _battle_ai_mode_ring_rows_0803fe9c(
                state,
                battle,
                mode,
                include_active_head_bit_clear=True,
            ):
                seed = _battle_ai_readiness_seed_0805b6f8(state, battle, current, current_unit)
                write = _battle_ai_set_linked_root_readiness_0805b070(
                    state,
                    battle,
                    current,
                    current_unit,
                    int(seed.get('seed', 0)),
                )
                writes.append({
                    'officer_id': int(getattr(current, 'id', -1)),
                    'mode_next_officer_id_0805a890': int(_battle_ai_mode_next_0805a890(current, current_unit)),
                    'seed_0805b6f8': dict(seed),
                    'write_0805b070': dict(write),
                })
            output.append(int(mode))
            rec['accepted'] = True
            rec['reason'] = 'first_active_head_bit_clear' if not first_active_head else 'active_head_side_group_match'
            rec['readiness_writes'] = tuple(writes)
            scans.append(rec)
    terminated = tuple(output + [0xFF])
    battle.mode_order = list(output)
    battle.mode_order_terminated = terminated
    battle.mode_first_officers = {
        int(mode): int(_battle_ai_mode_ring_trace_08040834(state, battle, mode, include_active_head_bit_clear=True)['head_officer_id_0803fe9c'])
        for mode in range(6)
    }
    trace = {
        'builder_addr': GBA_BATTLE_TURN_TABLE_BUILDER_ADDR,
        'source_table_addr': GBA_BATTLE_TURN_TABLE_SOURCE_ADDR,
        'source_table': GBA_BATTLE_TURN_TABLE_SOURCE,
        'mode_order': tuple(output),
        'terminated_mode_order': terminated,
        'scan_rows': tuple(scans),
        'runtime_b_readiness_write_addr': 0x0805B070,
        'runtime_b_readiness_seed_addr': 0x0805B6F8,
    }
    battle.last_set_turn_table = trace
    return trace


def _battle_ai_auto_order_score_08023594(state: Any, battle: Any, officer: Any, unit: Any | None) -> dict[str, Any]:
    officer_id = int(getattr(officer, 'id', -1))
    power = gba_battle_combat_power_core(state, officer_id, mode=0)
    base = (int(power.get('power', 0)) // 10) & 0xFFFF
    local = _battle_ai_local_enemy_count_0804d658(state, battle, officer, unit)
    local_rows: list[dict[str, Any]] = []
    local_sum = 0
    for enemy_id in tuple(local.get('candidate_officer_ids', ()) or ()):
        enemy_power = gba_battle_combat_power_core(state, int(enemy_id), mode=0)
        term = (int(enemy_power.get('power', 0)) // 10) & 0xFFFF
        local_sum = (local_sum + term) & 0xFFFF
        local_rows.append({
            'officer_id': int(enemy_id),
            'power_080284dc': int(enemy_power.get('power', 0)),
            'power_div10_080cbfb0': int(term),
            'running_u16_sum': int(local_sum),
        })
    if local_rows:
        after_capped_subtract = max(0, int(local_sum) - int(base)) & 0xFFFF
        max_int = _battle_ai_linked_max_effective_intelligence(state, officer, unit)
        int_term = (int(max_int.get('value', 0)) * 50) & 0xFFFF
        score = (int(after_capped_subtract) + int(int_term)) & 0xFFFF
        branch = 'local_enemy_sum_minus_self_plus_intelligence'
    else:
        after_capped_subtract = 0
        max_int = {'value': 0, 'member_ids': (), 'source': 'not_called_without_local_enemy'}
        int_term = 0
        score = int(base)
        branch = 'no_local_enemy_returns_self_power_div10'
    return {
        'score_addr': GBA_BATTLE_AUTO_ORDER_SCORE_ADDR,
        'sort_addr': GBA_BATTLE_SCORE_SORT_ADDR,
        'officer_id': int(officer_id),
        'self_power_080284dc': int(power.get('power', 0)),
        'self_power_div10_080cbfb0': int(base),
        'local_enemy_list_0804d658': dict(local),
        'local_enemy_power_rows': tuple(local_rows),
        'local_enemy_power_div10_u16_sum': int(local_sum),
        'capped_subtract_08071194': int(after_capped_subtract),
        'max_effective_int_0805bf44': dict(max_int),
        'intelligence_times_50_u16': int(int_term),
        'score_u16': int(score),
        'branch': str(branch),
    }


def _battle_ai_current_mode_sorted_rows_08023780(state: Any, battle: Any, mode: int) -> tuple[tuple[Any, Any, dict[str, Any]], ...]:
    scored: list[tuple[Any, Any, dict[str, Any]]] = []
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(state, battle, int(mode), include_active_head_bit_clear=False):
        scored.append((officer, unit, _battle_ai_auto_order_score_08023594(state, battle, officer, unit)))
    scored.sort(key=lambda row: -int(row[2].get('score_u16', 0)))
    return tuple(scored)


def _battle_ai_linked_root_status_flags(state: Any, battle: Any, officer: Any, unit: Any | None) -> int:
    root, root_unit, _root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    flags = 0
    for obj in (root, root_unit):
        if obj is None:
            continue
        flags |= int(getattr(obj, 'battle_status_flags', 0) or 0) & 0xFFFF
        raw = int(getattr(obj, 'battle_runtime_flags1a', -1))
        if raw >= 0:
            flags |= raw & 0x3800
    return int(flags) & 0xFFFF


def _battle_ai_compact_init_work_trace(record: Mapping[str, Any]) -> dict[str, Any]:
    return {str(key): value for key, value in dict(record).items() if str(key) != 'raw'}


def _battle_ai_init_entry_active_clear_and_rebuild(
    state: Any,
    battle: Any,
    officer_id: int,
) -> dict[str, Any]:
    write = gba_battle_apply_init_entry_active_write(
        state,
        battle,
        int(officer_id),
        active=False,
    )
    summary = gba_battle_apply_init_active_summary_rebuild(state, battle)
    return {
        'active_clear_addr': GBA_BATTLE_INIT_ACTIVE_CLEAR_BY_OFFICER_ADDR,
        'summary_rebuild_addr': GBA_BATTLE_INIT_ACTIVE_SUMMARY_REBUILD_ADDR,
        'officer_id': int(officer_id) & 0xFFFF,
        'active_write': _battle_ai_compact_init_work_trace(write),
        'active_summary': _battle_ai_compact_init_work_trace(summary),
    }


def _battle_ai_early_per_step_active_prefix_0804c818(
    state: Any,
    battle: Any,
    mode: int,
) -> dict[str, Any]:
    """Replay the deterministic init-entry prefix of ``0x0804C818`` only."""
    mode_i = int(mode) & 0xFF
    mode_write = _battle_ai_set_current_mode_byte_0200f450_2(battle, mode_i)
    rows: list[dict[str, Any]] = []
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        mode_i,
        include_active_head_bit_clear=True,
    ):
        officer_id = int(getattr(officer, 'id', -1))
        readiness = _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit)
        row: dict[str, Any] = {
            'officer_id': int(officer_id),
            'readiness_0805b044': int(readiness),
            'active_set_called': False,
            'active_write': {},
        }
        if int(readiness) != 0:
            status = _battle_ai_linked_root_status_flags(state, battle, officer, unit)
            write = gba_battle_apply_init_entry_active_write(
                state,
                battle,
                int(officer_id),
                active=True,
                guard_0805c290=bool(status & 0x0800),
                guard_0805c3f0=bool(status & 0x2000),
            )
            row['linked_root_status_flags'] = int(status)
            row['guard_0805c290'] = bool(status & 0x0800)
            row['guard_0805c3f0'] = bool(status & 0x2000)
            row['active_set_called'] = True
            row['active_write'] = _battle_ai_compact_init_work_trace(write)
        rows.append(row)
    summary = gba_battle_apply_init_active_summary_rebuild(state, battle)
    return {
        'gate_addr': GBA_BATTLE_EARLY_PER_STEP_COMMAND_GATE_ADDR,
        'mode': int(mode_i),
        'mode_write_0200f450_2': dict(mode_write),
        'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
        'mode_next_getter_addr': GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR,
        'readiness_getter_addr': 0x0805B044,
        'active_set_addr': GBA_BATTLE_INIT_ACTIVE_SET_BY_OFFICER_ADDR,
        'summary_rebuild_addr': GBA_BATTLE_INIT_ACTIVE_SUMMARY_REBUILD_ADDR,
        'scan_rows': tuple(rows),
        'active_summary': _battle_ai_compact_init_work_trace(summary),
        'stops_after_0x080bb7c8': True,
        'ui_and_player_gate_excluded': True,
    }


def _battle_ai_current_mode_skip_reason_08023780(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
    *,
    mode_player_controlled: bool,
) -> str:
    if _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit) == 0:
        return '0x0805c1f0_readiness_zero'
    if not _battle_ai_linked_root_active_head_0805bd98(state, officer, unit):
        return '0x0805bd98_linked_root_active_head_bit_clear'
    status = _battle_ai_linked_root_status_flags(state, battle, officer, unit)
    if status & 0x2000:
        return '0x0805c3f0_status_0x2000'
    if status & 0x0800:
        return '0x0805c290_status_0x0800'
    if bool(mode_player_controlled) and not bool(
        _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)['value']
    ):
        return '0x080401f4_player_mode_requires_0x0805be20_delegated'
    return ''


def _battle_ai_preview_escape_directions_0804d8c8(state: Any, battle: Any, officer: Any, unit: Any | None) -> dict[str, Any]:
    x, y = _unit_xy(officer, unit)
    low = _low_layer_for_battle(battle)
    occupied = _occupied_cells(state, battle, excluding=int(getattr(officer, 'id', -1)))
    unit_type = _battle_ai_unit_type(officer, unit)
    directions: list[int] = []
    scans: list[dict[str, Any]] = []
    for direction in range(1, 7):
        projected = gba_battle_project_neighbor(low, x, y, direction, mode=0)
        row = {'direction': int(direction), 'project': dict(projected), 'accepted': False}
        if not bool(projected.get('ok', False)):
            row['reason'] = str(projected.get('reason', 'projection_rejected'))
            scans.append(row)
            continue
        nx, ny = int(projected.get('x', -1)), int(projected.get('y', -1))
        terrain_lo = int(projected.get('terrain_lo', 0)) & 0x0F
        if _battle_ai_cell_bitmap_probe_0803e8ec(battle, nx, ny):
            row['reason'] = '0x0803e8ec_cell_bit_set'
        elif (nx, ny) in occupied:
            row['reason'] = '0x0803e028_occupied'
        elif unit_type in (GBA_BATTLE_UNIT_CAVALRY, GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT) and terrain_lo == 0x0F:
            row['reason'] = 'unit_type_1_5_6_rejects_terrain_0x0f'
        elif unit_type == GBA_BATTLE_UNIT_CAVALRY and terrain_lo == 0x05:
            row['reason'] = 'unit_type_1_rejects_terrain_0x05'
        else:
            row['accepted'] = True
            row['reason'] = 'accepted'
            directions.append(int(direction))
        scans.append(row)
    return {
        'wrapper_addr': 0x0804D8C8,
        'builder_addr': 0x0804D790,
        'officer_id': int(getattr(officer, 'id', -1)),
        'x': int(x),
        'y': int(y),
        'unit_type': int(unit_type),
        'directions': tuple(directions),
        'count': len(directions),
        'scan_rows': tuple(scans),
    }


def _battle_ai_mode_preview_scan_08023708(state: Any, battle: Any, mode: int) -> dict[str, Any]:
    scans: list[dict[str, Any]] = []
    selected = False
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(state, battle, int(mode), include_active_head_bit_clear=True):
        x, y = _unit_xy(officer, unit)
        cell_bit = _battle_ai_cell_bitmap_probe_0803e8ec(battle, x, y)
        escape = _battle_ai_preview_escape_directions_0804d8c8(state, battle, officer, unit)
        status = _battle_ai_linked_root_status_flags(state, battle, officer, unit)
        gate = bool(cell_bit) and (
            int(escape.get('count', 0)) == 0
            or bool(status & 0x0800)
            or bool(status & 0x2000)
        )
        active_head = _battle_ai_linked_root_active_head_0805bd98(state, officer, unit)
        row = {
            'officer_id': int(getattr(officer, 'id', -1)),
            'linked_root_active_head_0805bd98': bool(active_head),
            'cell_bit_0803e8ec': bool(cell_bit),
            'escape_0804d8c8': dict(escape),
            'status_flags': int(status),
            'gate_08023690': bool(gate),
            'selected': bool(active_head and gate),
        }
        scans.append(row)
        if active_head and gate:
            selected = True
            break
    return {
        'scan_addr': GBA_BATTLE_MODE_PREVIEW_SCAN_ADDR,
        'gate_addr': 0x08023690,
        'mode': int(mode),
        'selected': bool(selected),
        'scan_rows': tuple(scans),
    }


def gba_battle_same_side_non_primary_retreat_followup_08057f54(
    state: Any,
    battle: Any,
    side: int,
    *,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Execute the proved ``0x08057F54`` non-primary mode-ring runner.

    The runner scans mode ``0..5`` and follows the runtime-B ``+0x0C`` value
    saved before each active-head test.  Active roots use automatic
    ``0x08057AA8(..., r3=1)``.  A city result continues through the strict
    ``0x0805746C`` writeback; an empty list continues through ``0x08057A20``
    and the already proved ``0x0805E788`` group-exit helpers.  Manual selector
    paths remain an explicit boundary.
    """
    side_i = int(side)
    scene48 = int(scene_active_0201ce48)
    scene70 = int(scene_active_0201ce70)
    if side_i not in (0, 1):
        raise ValueError(f'0x08057F54 side must be 0 or 1, got {side_i}')
    if scene48 not in (0, 1) or scene70 not in (0, 1):
        raise ValueError('0x08057F54 scene-active words must each be 0 or 1')
    if state is None or battle is None or getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x08057F54 requires the active GameState/BattleState pair')

    def exact_bytes(value: Any, size: int, label: str) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(f'{label} must be a bytes-like raw mirror')
        raw = bytes(value)
        if len(raw) != int(size):
            raise ValueError(f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}')
        return raw

    def read_u16(raw: bytes | bytearray | memoryview, offset: int) -> int:
        return int.from_bytes(raw[int(offset):int(offset) + 2], 'little')

    def execute(run_state: Any, run_battle: Any) -> dict[str, Any]:
        current_raw = exact_bytes(
            getattr(run_battle, 'gba_current_city_work_raw', b''),
            0x64,
            '0x0200F3EC current-city work',
        )
        runtime_b = exact_bytes(
            getattr(run_state, 'gba_officer_runtime_b_table_raw', b''),
            400 * 0x1C,
            '0x020159C8 runtime-B table',
        )
        state_current = bytes(
            getattr(run_state, 'gba_last_battle_current_city_work', b'') or b''
        )
        if state_current not in (b'', current_raw):
            raise ValueError('0x08057F54 GameState/BattleState current-city mirrors diverged')
        city_list = _battle_ai_retreat_city_candidates_080ac36c_0x80(
            run_state,
            run_battle,
        )
        mode_trace: list[dict[str, Any]] = []
        selector_calls: list[dict[str, Any]] = []
        applied_rows: list[dict[str, Any]] = []

        for mode in range(6):
            mode_side = _battle_ai_side_from_mode_0803ff80(mode)
            mode_row: dict[str, Any] = {
                'mode': int(mode),
                'mode_side_0803ff80': int(mode_side),
                'accepted': False,
                'skip_reason': '',
                'head_0803fe9c': 0xFFFF,
                'officer_rows': (),
            }
            if mode_side != side_i:
                mode_row['skip_reason'] = 'different_side'
                mode_trace.append(mode_row)
                continue
            if mode in (0, 3):
                mode_row['skip_reason'] = 'primary_mode_0_or_3'
                mode_trace.append(mode_row)
                continue
            current_id = read_u16(current_raw, mode * 2)
            mode_row['accepted'] = True
            mode_row['head_0803fe9c'] = int(current_id)
            seen: set[int] = set()
            officer_rows: list[dict[str, Any]] = []
            while current_id != 0xFFFF:
                if current_id in seen or not 1 <= current_id <= 400:
                    raise ValueError(f'0x08057F54 invalid mode-{mode} ring at officer {current_id}')
                seen.add(current_id)
                start = (current_id - 1) * 0x1C
                raw = bytes(runtime_b[start:start + 0x1C])
                officer = _get_officer(run_state, current_id)
                unit = _find_unit(run_battle, current_id)
                if officer is None or unit is None:
                    raise ValueError(
                        f'0x08057F54 mode-{mode} officer {current_id} is not a visible unit'
                    )
                if bytes(getattr(officer, 'gba_runtime_b_raw_record', b'') or b'') != raw:
                    raise ValueError(
                        f'0x08057F54 officer {current_id} runtime-B mirrors diverged'
                    )
                raw_mode = ((read_u16(raw, 0x1A) >> 8) & 0x07) - 1
                projected_mode = _battle_ai_battle_class_0805bc24(officer, unit)
                if raw_mode != mode or projected_mode != mode:
                    raise ValueError(
                        f'0x08057F54 officer {current_id} class mismatch: '
                        f'raw={raw_mode}, projected={projected_mode}, mode={mode}'
                    )
                saved_next = read_u16(raw, 0x0C)
                projected_next = _battle_ai_mode_next_0805a890(officer, unit)
                if projected_next != saved_next:
                    raise ValueError(
                        f'0x0805A890 officer {current_id} mode-next mirror mismatch: '
                        f'raw={saved_next}, projected={projected_next}'
                    )
                active = _battle_ai_linked_root_active_head_0805bd98(
                    run_state,
                    officer,
                    unit,
                )
                officer_row: dict[str, Any] = {
                    'officer_id': int(current_id),
                    'saved_next_0805a890_before_active_gate': int(saved_next),
                    'linked_root_active_head_0805bd98': bool(active),
                    'selector_called': False,
                }
                if active:
                    current_gate = _battle_ai_current_officer_gate_0805c5dc(
                        run_state,
                        run_battle,
                        officer,
                    )
                    delegated = _battle_ai_linked_root_delegated_0805be20(
                        run_state,
                        run_battle,
                        officer,
                        unit,
                    )
                    if bool(current_gate.get('value', False)) and not bool(
                        delegated.get('value', False)
                    ):
                        raise ValueError(
                            '0x08057F54 reached manual 0x080BF7D8 city selection; '
                            'no automatic fallback is permitted'
                        )
                    selector = _battle_ai_retreat_city_candidates_08057aa8_from_list(
                        run_state,
                        run_battle,
                        officer,
                        city_list,
                    )
                    selected_city_id = int(selector.get('selected_city_id', 0xFF)) & 0xFF
                    officer_row.update({
                        'selector_called': True,
                        'selector_call_site': 0x0805802A,
                        'selector_args': (
                            int(current_id),
                            'stack_city_list_plus_8',
                            0x0201059C,
                            1,
                        ),
                        'selector_08057aa8': dict(selector),
                        'selector_return_value_ignored_by_08057f54': True,
                    })
                    if selected_city_id == 0xFF:
                        if _battle_ai_is_force_head_officer_08009040(run_state, officer):
                            no_city = gba_battle_force_head_no_city_group_exit_08057a20(
                                run_state,
                                run_battle,
                                current_id,
                                scene_active_0201ce48=scene48,
                                scene_active_0201ce70=scene70,
                            )
                        else:
                            linked_ids: list[int] = []
                            linked_current = int(current_id)
                            linked_seen: set[int] = set()
                            while linked_current != 0xFFFF:
                                if linked_current in linked_seen or not 1 <= linked_current <= 400:
                                    raise ValueError(
                                        f'0x08057A20 invalid ordinary linked chain at {linked_current}'
                                    )
                                linked_seen.add(linked_current)
                                linked_ids.append(linked_current)
                                linked_start = (linked_current - 1) * 0x1C
                                linked_raw = bytes(runtime_b[linked_start:linked_start + 0x1C])
                                linked_current = read_u16(linked_raw, 0x0E)
                            destination_mode = 3 if side_i == 0 else 0
                            member_rows: list[dict[str, Any]] = []
                            for member_id in linked_ids[1:]:
                                member_rows.append(
                                    _battle_linked_member_exit_apply_0805e788_r2_r3_zero(
                                        run_state,
                                        run_battle,
                                        member_id,
                                        destination_mode,
                                        scene_active_0201ce70=scene70,
                                    )
                                )
                            root_row = _battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                                run_state,
                                run_battle,
                                current_id,
                                destination_mode,
                                scene_active_0201ce48=scene48,
                                scene_active_0201ce70=scene70,
                            )
                            no_city = {
                                'entry_addr': GBA_BATTLE_FORCE_HEAD_NO_CITY_GROUP_EXIT_ADDR,
                                'root_officer_id': int(current_id),
                                'destination_mode': int(destination_mode),
                                'linked_member_exits_0805e788_0805e6d0': tuple(member_rows),
                                'ordinary_root_exit_0805e788_0805e5ac_0805e618': dict(root_row),
                                'return_value': 1,
                            }
                        apply_row = {
                            'mode': int(mode),
                            'officer_id': int(current_id),
                            'branch': 'no_city_08057a20',
                            'selector_return_value': 1,
                            'no_city_group_exit_08057a20': dict(no_city),
                        }
                    else:
                        selected_city = _get_city(run_state, selected_city_id)
                        if selected_city is None:
                            raise ValueError(f'0x08057AA8 selected missing city {selected_city_id}')
                        rng_before = int(rng.get_seed32())
                        pursuit = _battle_ai_retreat_pursuit_scan_0805746c(
                            run_state,
                            run_battle,
                            officer,
                            unit,
                            selected_city_id,
                            1,
                            apply_post_effects=False,
                        )
                        rng_after = int(rng.get_seed32())
                        ids = tuple(
                            int(value) for value in tuple(
                                pursuit.get('linked_scan_ids_max_3', ()) or ()
                            )
                        )
                        marks = tuple(
                            int(value) for value in tuple(
                                pursuit.get('linked_scan_marks', ()) or ()
                            )
                        )
                        writeback = _battle_retreat_city_writeback_from_scan_0805746c(
                            run_state,
                            run_battle,
                            officer,
                            unit,
                            mode,
                            selected_city_id,
                            _battle_ai_city_owner_force_080a8960(selected_city),
                            pursuit,
                            ids,
                            marks,
                            rng_before,
                            rng_after,
                            scene_active_0201ce48=scene48,
                            scene_active_0201ce70=scene70,
                        )
                        apply_row = {
                            'mode': int(mode),
                            'officer_id': int(current_id),
                            'branch': 'selected_city_0805746c',
                            'selector_return_value': 1,
                            'selected_city_id': int(selected_city_id),
                            'pursuit_scan_0805746c': dict(pursuit),
                            'writeback_080572a0': dict(writeback),
                        }
                    selector_calls.append({
                        'mode': int(mode),
                        'officer_id': int(current_id),
                        'selected_city_id': int(selected_city_id),
                        'return_value': 1,
                        'return_value_consumed_by_caller': False,
                    })
                    applied_rows.append(dict(apply_row))
                    officer_row['apply'] = dict(apply_row)
                officer_rows.append(officer_row)
                current_id = int(saved_next)
            mode_row['officer_rows'] = tuple(officer_rows)
            mode_trace.append(mode_row)
        return {
            'ok': True,
            'applied': bool(applied_rows),
            'followup_addr': GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR,
            'side': int(side_i),
            'city_list_080ac36c_0x80': dict(city_list),
            'scanned_modes_in_native_order': tuple(range(6)),
            'primary_modes_skipped': (0, 3),
            'mode_trace': tuple(mode_trace),
            'selector_calls_08057aa8': tuple(selector_calls),
            'applied_rows': tuple(applied_rows),
            'selector_returns_ignored': True,
            'native_return': {
                'semantic_result': None,
                'saved_lr_epilogue': True,
                'direct_callers_ignore_r0': True,
            },
        }

    seed_before = int(rng.get_seed32())
    try:
        trial_state = copy.deepcopy(state)
        trial_battle = getattr(trial_state, 'battle', None)
        if trial_battle is None:
            raise ValueError('0x08057F54 copied GameState has no active BattleState')
        rng.set_seed32(seed_before)
        trial_trace = execute(trial_state, trial_battle)
        seed_after_trial = int(rng.get_seed32())
    finally:
        rng.set_seed32(seed_before)

    trace = execute(state, battle)
    seed_after = int(rng.get_seed32())
    if seed_after != seed_after_trial:
        raise RuntimeError(
            '0x08057F54 preflight/commit RNG sequence diverged: '
            f'{seed_after_trial} != {seed_after}'
        )
    trace.update({
        'atomic_preflight_on_state_copy': True,
        'preflight_applied_row_count': len(
            tuple(trial_trace.get('applied_rows', ()) or ())
        ),
        'rng_seed_before': int(seed_before),
        'rng_seed_after': int(seed_after),
    })
    return trace


def _battle_ai_same_side_non_primary_retreat_followup_08057f54(state: Any, battle: Any, side: int) -> dict[str, Any]:
    side_i = int(side)
    city_list = _battle_ai_retreat_city_candidates_080ac36c_0x80(state, battle)
    mode_trace: list[dict[str, Any]] = []
    moved: list[dict[str, Any]] = []
    for mode in range(6):
        mode_side = _battle_ai_side_from_mode_0803ff80(mode)
        mode_rec: dict[str, Any] = {
            'mode': int(mode),
            'mode_side_0803ff80': int(mode_side),
            'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
            'mode_next_getter_addr': GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR,
            'accepted': False,
            'skipped_reason': '',
            'officer_ids': (),
        }
        if mode_side != side_i:
            mode_rec['skipped_reason'] = 'different_side'
            mode_trace.append(mode_rec)
            continue
        if mode in (0, 3):
            mode_rec['skipped_reason'] = 'primary_mode_0_or_3'
            mode_trace.append(mode_rec)
            continue
        rows = _battle_ai_mode_ring_rows_0803fe9c(state, battle, mode)
        mode_rec['accepted'] = True
        mode_rec['officer_ids'] = tuple(int(getattr(off, 'id', -1)) for off, _unit in rows)
        officer_trace: list[dict[str, Any]] = []
        for off, unit in rows:
            active_head = _battle_ai_linked_root_active_head_0805bd98(state, off, unit)
            rec: dict[str, Any] = {
                'officer_id': int(getattr(off, 'id', -1)),
                'linked_root_active_head_0805bd98': bool(active_head),
                'linked_root_active_head_test_addr': GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR,
            }
            if active_head:
                selector = _battle_ai_retreat_city_candidates_08057aa8_from_list(state, battle, off, city_list)
                selected_city_id = int(selector.get('selected_city_id', 0xFF)) & 0xFF
                apply: dict[str, Any] = {}
                if selected_city_id != 0xFF:
                    apply = _battle_ai_move_officer_to_city_0805746c(state, off, selected_city_id)
                    if bool(apply.get('ok', False)):
                        _battle_ai_mark_retreat_city_runtime(off, unit, selected_city_id, GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR)
                        moved.append({
                            'mode': int(mode),
                            'officer_id': int(getattr(off, 'id', -1)),
                            'selected_city_id': int(selected_city_id),
                            'city_apply_0805746c': dict(apply),
                        })
                rec['selector_08057aa8'] = dict(selector)
                rec['city_apply_0805746c'] = dict(apply)
            officer_trace.append(rec)
        mode_rec['officer_trace'] = tuple(officer_trace)
        mode_trace.append(mode_rec)
    return {
        'ok': True,
        'applied': bool(moved),
        'followup_addr': GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR,
        'side': int(side_i),
        'city_list_080ac36c_0x80': dict(city_list),
        'mode_side_getter_addr': GBA_BATTLE_MODE_SIDE_GETTER_ADDR,
        'battle_class_getter_addr': GBA_BATTLE_OFFICER_BATTLE_CLASS_GETTER_ADDR,
        'mode_ring_source': 'runtime_b_mode_next_0805a890',
        'native_mode_ring_byte_materialized': True,
        'mode_trace': tuple(mode_trace),
        'moved': tuple(moved),
    }


def _battle_ai_transfer_prisoners_080411fc(state: Any, battle: Any, prisoner_ids: Sequence[int], target_city_id: int) -> dict[str, Any]:
    city = _current_battle_city(state, battle)
    target = _get_city(state, int(target_city_id))
    moved: list[int] = []
    if city is None or target is None or int(target_city_id) < 0 or int(target_city_id) == 0xFF:
        return {
            'ok': False,
            'transfer_addr': GBA_BATTLE_RETREAT_PRISONER_CITY_TRANSFER_ADDR,
            'reason': 'current_or_target_city_missing',
            'target_city_id': int(target_city_id),
            'prisoner_ids': tuple(int(v) for v in list(prisoner_ids or [])),
        }
    for raw in list(prisoner_ids or []):
        prisoner = _get_officer(state, int(raw))
        if prisoner is None:
            continue
        oid = int(getattr(prisoner, 'id', -1))
        _remove_from_list_once(getattr(city, 'stationed_officers', []), oid)
        _append_unique(getattr(target, 'stationed_officers', []), oid)
        prisoner.city_id = int(getattr(target, 'id', target_city_id))
        prisoner.is_captured = True
        moved.append(oid)
    return {
        'ok': True,
        'transfer_addr': GBA_BATTLE_RETREAT_PRISONER_CITY_TRANSFER_ADDR,
        'from_city_id': int(getattr(city, 'id', -1)),
        'target_city_id': int(getattr(target, 'id', target_city_id)),
        'moved_prisoner_ids': tuple(moved),
    }


def _battle_ai_transfer_city_resources_08058bac(state: Any, battle: Any, selected_city_id: int) -> dict[str, Any]:
    city = _current_battle_city(state, battle)
    target = _get_city(state, int(selected_city_id))
    if city is None or target is None:
        return {
            'ok': False,
            'reason': 'current_or_selected_city_missing',
            'selected_city_id': int(selected_city_id),
            'shared_retreat_result_apply_addr': GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR,
        }
    gold = max(0, int(getattr(city, 'gold', 0) or 0))
    food = max(0, int(getattr(city, 'food', 0) or 0))
    city.gold = max(0, int(getattr(city, 'gold', 0) or 0) - gold)
    city.food = max(0, int(getattr(city, 'food', 0) or 0) - food)
    target.gold = max(0, int(getattr(target, 'gold', 0) or 0) + gold)
    target.food = max(0, int(getattr(target, 'food', 0) or 0) + food)
    return {
        'ok': True,
        'shared_retreat_result_apply_addr': GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR,
        'from_city_id': int(getattr(city, 'id', -1)),
        'selected_city_id': int(getattr(target, 'id', selected_city_id)),
        'gold_getter_addr': GBA_BATTLE_CITY_GOLD_GETTER_ADDR,
        'gold_subtract_addr': GBA_BATTLE_CITY_GOLD_SUBTRACT_ADDR,
        'gold_add_addr': GBA_BATTLE_CITY_GOLD_ADD_ADDR,
        'food_getter_addr': GBA_BATTLE_CITY_FOOD_GETTER_ADDR,
        'food_subtract_addr': GBA_BATTLE_CITY_FOOD_SUBTRACT_ADDR,
        'food_add_addr': GBA_BATTLE_CITY_FOOD_ADD_ADDR,
        'gold_moved': int(gold),
        'food_moved': int(food),
        'from_gold_after': int(getattr(city, 'gold', 0)),
        'from_food_after': int(getattr(city, 'food', 0)),
        'target_gold_after': int(getattr(target, 'gold', 0)),
        'target_food_after': int(getattr(target, 'food', 0)),
    }


def _battle_ai_city_candidate_exists_080ac458_selector5(state: Any, battle: Any) -> dict[str, Any]:
    city_list = _battle_ai_retreat_city_candidates_080ac36c_selector5(state, battle)
    count = len(tuple(city_list.get('candidate_city_ids', ()) or ()))
    return {
        'exists_addr': GBA_BATTLE_CITY_CANDIDATE_EXISTS_ADDR,
        'selector': 5,
        'value': 1 if count != 0 else 0,
        'count': int(count),
        'city_list_080ac36c': dict(city_list),
    }


def _battle_officer_strategic_settlement_0805ea54(
    state: Any,
    battle: Any,
    officer: Any,
    city: Any,
    *,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Execute the persistent gameplay writes of ``0x0805EA54(actor, city)``.

    The native routine is an insertion tail, not a relocation helper.  The
    caller must already have removed the actor from every strategic owned-city
    chain through a proved native predecessor such as ``0x080097AC``.
    """
    scene48 = int(scene_active_0201ce48)
    scene70 = int(scene_active_0201ce70)
    if scene48 not in (0, 1) or scene70 not in (0, 1):
        raise ValueError('0x0805EA54 scene-active bytes must each be 0 or 1')
    if state is None or battle is None or officer is None or city is None:
        raise ValueError('0x0805EA54 requires state, battle, officer and city')
    if getattr(state, 'battle', battle) is not battle:
        raise ValueError('0x0805EA54 requires the active GameState/BattleState pair')

    oid = int(getattr(officer, 'id', -1))
    city_id = int(getattr(city, 'id', -1))
    if not 1 <= oid <= 400:
        raise ValueError(f'0x0805EA54 officer must be in 1..400, got {oid}')
    if not 0 <= city_id <= 0xFE:
        raise ValueError(f'0x0805EA54 city must be an unsigned non-sentinel byte, got {city_id}')

    def exact_bytes(value: Any, size: int, label: str) -> bytes:
        if not isinstance(value, (bytes, bytearray, memoryview)):
            raise ValueError(f'{label} must be a bytes-like raw mirror')
        raw = bytes(value)
        if len(raw) != int(size):
            raise ValueError(f'{label} must be exactly 0x{int(size):X} bytes, got 0x{len(raw):X}')
        return raw

    runtime_a_before = exact_bytes(
        getattr(state, 'gba_officer_runtime_a_table_raw', b''),
        400 * 0x14,
        '0x02013A88 runtime-A table',
    )
    runtime_b_before = exact_bytes(
        getattr(state, 'gba_officer_runtime_b_table_raw', b''),
        400 * 0x1C,
        '0x020159C8 runtime-B table',
    )
    city_table_before = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    if len(city_table_before) == 0 or len(city_table_before) % 0x5C != 0:
        raise ValueError('0x0805EA54 requires an exact integral 0x5C-record city runtime table')
    city_count = len(city_table_before) // 0x5C
    if city_id >= city_count:
        raise ValueError(f'0x0805EA54 city {city_id} is outside the {city_count}-record runtime table')
    current_city_before = exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0200F3EC current-city work',
    )
    current_battle_before = exact_bytes(
        getattr(battle, 'gba_current_battle_work_raw', b''),
        0x1F8,
        '0x0200F450 current-battle work',
    )
    init_before = exact_bytes(
        getattr(battle, 'battle_template_init_block', b''),
        0x280,
        '0x020221FC battle init work',
    )
    state_init = bytes(getattr(state, 'gba_last_battle_init_block_raw', b'') or b'')
    if state_init and state_init != init_before:
        raise ValueError('0x0805EA54 GameState/BattleState init-work mirrors diverged')
    if bytes(getattr(state, 'gba_last_battle_current_city_work', b'') or b'') not in (b'', current_city_before):
        raise ValueError('0x0805EA54 GameState/BattleState current-city work mirrors diverged')
    if bytes(getattr(state, 'gba_last_battle_current_battle_work', b'') or b'') not in (b'', current_battle_before):
        raise ValueError('0x0805EA54 GameState/BattleState battle-work mirrors diverged')

    a_start = (oid - 1) * 0x14
    b_start = (oid - 1) * 0x1C
    actor_a_before = runtime_a_before[a_start:a_start + 0x14]
    actor_b_before = runtime_b_before[b_start:b_start + 0x1C]
    if bytes(getattr(officer, 'gba_runtime_a_raw_record', b'') or b'') != actor_a_before:
        raise ValueError(f'0x0805EA54 officer {oid} runtime-A record/table mirrors diverged')
    if bytes(getattr(officer, 'gba_runtime_b_raw_record', b'') or b'') != actor_b_before:
        raise ValueError(f'0x0805EA54 officer {oid} runtime-B record/table mirrors diverged')
    city_start = city_id * 0x5C
    city_raw_before = city_table_before[city_start:city_start + 0x5C]
    if bytes(getattr(city, 'gba_runtime_raw_record', b'') or b'') != city_raw_before:
        raise ValueError(f'0x0805EA54 city {city_id} record/table mirrors diverged')

    actor_owner = int(actor_a_before[0x0A]) & 0xFF
    city_owner = int(city_raw_before[0x18]) & 0xFF
    if actor_owner == 0xFF:
        raise ValueError(f'0x0805EA54 officer {oid} has invalid owner 0xFF')
    projected_owner = int(getattr(officer, 'force_id', -1))
    projected_owner = 0xFF if projected_owner < 0 else projected_owner & 0xFF
    if projected_owner != actor_owner:
        raise ValueError(f'0x0805EA54 officer {oid} owner raw/projected mirrors diverged')
    projected_city_owner = int(getattr(city, 'force_id', -1))
    projected_city_owner = 0xFF if projected_city_owner < 0 else projected_city_owner & 0xFF
    if projected_city_owner != city_owner:
        raise ValueError(f'0x0805EA54 city {city_id} owner raw/projected mirrors diverged')

    removed_marker = bool(
        getattr(officer, 'battle_runtime_prelaunch_owned_chain_removed_08097734', False)
        or getattr(officer, 'battle_runtime_strategic_chain_removed_pending_insert', False)
    )
    if not removed_marker:
        raise ValueError(
            f'0x0805EA54 officer {oid} lacks a proved strategic-chain removal marker'
        )

    # 0x08009924 only inserts.  Reject a duplicate raw owned-chain occurrence
    # rather than silently turning settlement into a relocation fallback.
    raw_owned_chains: list[tuple[int, tuple[int, ...]]] = []
    for raw_city_id in range(city_count):
        head = int.from_bytes(
            city_table_before[raw_city_id * 0x5C + 0x02:raw_city_id * 0x5C + 0x04],
            'little',
        )
        chain: list[int] = []
        seen: set[int] = set()
        current = int(head)
        while current != 0xFFFF:
            if not 1 <= current <= 400:
                raise ValueError(f'0x0805EA54 city {raw_city_id} owned chain has invalid officer {current}')
            if current in seen:
                raise ValueError(f'0x0805EA54 city {raw_city_id} owned chain cycles at officer {current}')
            seen.add(current)
            chain.append(current)
            next_start = (current - 1) * 0x14
            current = int.from_bytes(runtime_a_before[next_start:next_start + 2], 'little')
        if oid in chain:
            raise ValueError(
                f'0x0805EA54 officer {oid} is still present in city {raw_city_id} owned chain'
            )
        raw_owned_chains.append((raw_city_id, tuple(chain)))

    root_id = int.from_bytes(actor_b_before[0x10:0x12], 'little')
    if not 1 <= root_id <= 400:
        raise ValueError(f'0x0805EA54 officer {oid} has invalid linked root {root_id}')
    root_start = (root_id - 1) * 0x1C
    root_b_before = runtime_b_before[root_start:root_start + 0x1C]
    root_identity = root_id == oid
    if int.from_bytes(root_b_before[0x10:0x12], 'little') != root_id:
        raise ValueError(f'0x0805EA54 linked root {root_id} is not self-rooted')
    root_active = bool(int.from_bytes(root_b_before[0x1A:0x1C], 'little') & 0x0008)
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, oid)
    root_unit = _battle_ai_live_unit_by_officer_id(battle, root_id)
    if root_identity and actor_unit is None:
        raise ValueError(f'0x0805EA54 active root {oid} requires a materialized BattleUnit')

    before_snapshot = _battle_enemy_handler_state_snapshot(state, battle)
    rng_before = before_snapshot['rng_seed']
    direction_before = int(getattr(actor_unit, 'facing', getattr(officer, 'battle_facing', -1)))
    runtime_b_work = bytearray(runtime_b_before)
    current_city_work = bytearray(current_city_before)
    current_battle_work = bytearray(current_battle_before)
    call_order: list[dict[str, Any]] = []

    def read_b_u16(officer_id: int, offset: int) -> int:
        start = (int(officer_id) - 1) * 0x1C + int(offset)
        return int.from_bytes(runtime_b_work[start:start + 2], 'little')

    def write_b_u16(officer_id: int, offset: int, value: int) -> None:
        start = (int(officer_id) - 1) * 0x1C + int(offset)
        runtime_b_work[start:start + 2] = (int(value) & 0xFFFF).to_bytes(2, 'little')

    occupancy_writes: list[dict[str, Any]] = []
    old_x, old_y = int(actor_b_before[0x0A]), int(actor_b_before[0x0B])
    if root_identity and root_active and 0 <= old_x < 20 and 0 <= old_y < 11:
        cells = [(old_x, old_y, 'primary')]
        unit_type_before = int.from_bytes(actor_b_before[0x1A:0x1C], 'little') & 0x07
        if unit_type_before in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT):
            low = _low_layer_for_battle(battle)
            proj_dir = 2 if _battle_siege_side_gate_0803f050(battle) != 0 else 6
            projection = gba_battle_project_neighbor(low, old_x, old_y, proj_dir, mode=1)
            if not bool(projection.get('ok', False)):
                raise ValueError('0x0803E078 siege projected occupancy cell could not be resolved')
            cells.append((int(projection['x']), int(projection['y']), 'siege_projected'))
        for cell_x, cell_y, role in cells:
            offset = 0x16 + 2 * (cell_x + 20 * cell_y)
            before_value = int.from_bytes(current_battle_work[offset:offset + 2], 'little')
            current_battle_work[offset:offset + 2] = b'\xFF\xFF'
            occupancy_writes.append({
                'role': role,
                'x': int(cell_x),
                'y': int(cell_y),
                'battle_work_offset': int(offset),
                'before': int(before_value),
                'after': 0xFFFF,
            })
        call_order.append({'call_site': 0x0805EAFE, 'target': 0x0803E078, 'args': (oid, 0)})

    # Root-only carried-resource conversion precedes troop conversion.
    resource_transfers: list[dict[str, Any]] = []
    root_flags_before = int.from_bytes(root_b_before[0x1A:0x1C], 'little')
    root_mode = ((root_flags_before >> 8) & 0x07) - 1
    if root_identity:
        if root_mode not in range(6):
            raise ValueError(f'0x0805EA54 root {oid} has invalid battle mode {root_mode}')
        side = _battle_ai_side_from_mode_0803ff80(root_mode)
        try:
            from .strategic_ai import (
                gba_city_auto_xbow_add_surface_080a9550,
                gba_city_battering_ram_add_surface_080a9734,
                gba_city_catapult_add_surface_080a963c,
                gba_city_crossbow_add_surface_080a9390,
                gba_city_food_add_surface_080a86a4,
                gba_city_gold_add_surface_080a85c4,
                gba_city_horse_add_surface_080a9820,
                gba_city_sanzoku_setter_surface_080a9244,
                gba_city_soldiers_add_surface_080a87c4,
                gba_city_strong_xbow_add_surface_080a9470,
                gba_city_toboku_setter_surface_080a9130,
                gba_recruit_relocate_city_insert_surface_08009924,
            )
        except Exception:  # pragma: no cover - standalone uploaded-file layout
            from strategic_ai import (  # type: ignore
                gba_city_auto_xbow_add_surface_080a9550,
                gba_city_battering_ram_add_surface_080a9734,
                gba_city_catapult_add_surface_080a963c,
                gba_city_crossbow_add_surface_080a9390,
                gba_city_food_add_surface_080a86a4,
                gba_city_gold_add_surface_080a85c4,
                gba_city_horse_add_surface_080a9820,
                gba_city_sanzoku_setter_surface_080a9244,
                gba_city_soldiers_add_surface_080a87c4,
                gba_city_strong_xbow_add_surface_080a9470,
                gba_city_toboku_setter_surface_080a9130,
                gba_recruit_relocate_city_insert_surface_08009924,
            )
        if root_flags_before & 0x0040:
            food_get = gba_battle_side_local_food_getter(state, side)
            food_value = int(food_get['value'])
            food_clear = gba_battle_side_local_food_setter(state, side, 0)
            food_add = gba_city_food_add_surface_080a86a4(state, city_id, food_value)
            resource_transfers.append({
                'kind': 'food', 'flag_mask': 0x0040, 'side': int(side),
                'value': int(food_value), 'getter_0803da04': food_get,
                'clear_0803d9b0': food_clear, 'city_add_080a86a4': food_add,
            })
        if root_flags_before & 0x0020:
            gold_get = gba_battle_side_local_gold_getter(state, side)
            gold_value = int(gold_get['value'])
            gold_clear = gba_battle_side_local_gold_setter(state, side, 0)
            gold_add = gba_city_gold_add_surface_080a85c4(state, city_id, gold_value)
            resource_transfers.append({
                'kind': 'gold', 'flag_mask': 0x0020, 'side': int(side),
                'value': int(gold_value), 'getter_0803d854': gold_get,
                'clear_0803d800': gold_clear, 'city_add_080a85c4': gold_add,
            })
            if _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
                food_get = gba_battle_side_local_food_getter(state, side)
                food_value = int(food_get['value'])
                food_clear = gba_battle_side_local_food_setter(state, side, 0)
                food_add = gba_city_food_add_surface_080a86a4(state, city_id, food_value)
                resource_transfers.append({
                    'kind': 'food', 'flag_mask': 0x0020, 'special_gate_0803f000': 1,
                    'side': int(side), 'value': int(food_value),
                    'getter_0803da04': food_get, 'clear_0803d9b0': food_clear,
                    'city_add_080a86a4': food_add,
                })
    else:
        try:
            from .strategic_ai import (
                gba_city_auto_xbow_add_surface_080a9550,
                gba_city_battering_ram_add_surface_080a9734,
                gba_city_catapult_add_surface_080a963c,
                gba_city_crossbow_add_surface_080a9390,
                gba_city_horse_add_surface_080a9820,
                gba_city_sanzoku_setter_surface_080a9244,
                gba_city_soldiers_add_surface_080a87c4,
                gba_city_strong_xbow_add_surface_080a9470,
                gba_city_toboku_setter_surface_080a9130,
                gba_recruit_relocate_city_insert_surface_08009924,
            )
        except Exception:  # pragma: no cover - standalone uploaded-file layout
            from strategic_ai import (  # type: ignore
                gba_city_auto_xbow_add_surface_080a9550,
                gba_city_battering_ram_add_surface_080a9734,
                gba_city_catapult_add_surface_080a963c,
                gba_city_crossbow_add_surface_080a9390,
                gba_city_horse_add_surface_080a9820,
                gba_city_sanzoku_setter_surface_080a9244,
                gba_city_soldiers_add_surface_080a87c4,
                gba_city_strong_xbow_add_surface_080a9470,
                gba_city_toboku_setter_surface_080a9130,
                gba_recruit_relocate_city_insert_surface_08009924,
            )

    # The resource setters above write the same native current-city backing
    # work.  Refresh the local view before the later mode-ring edit so their
    # writes are not overwritten when this routine commits 0x0200F3EC.
    current_city_after_resources = exact_bytes(
        getattr(battle, 'gba_current_city_work_raw', b''),
        0x64,
        '0x0200F3EC current-city work after resource transfer',
    )
    if bytes(getattr(state, 'gba_last_battle_current_city_work', b'') or b'') not in (
        b'',
        current_city_after_resources,
    ):
        raise ValueError('0x0805EA54 resource setter left current-city mirrors diverged')
    current_city_work = bytearray(current_city_after_resources)

    old_troops = int.from_bytes(actor_b_before[0x12:0x14], 'little')
    actor_b14 = int(actor_b_before[0x14])
    actor_b15 = int(actor_b_before[0x15])
    unit_type_before = int.from_bytes(actor_b_before[0x1A:0x1C], 'little') & 0x07
    write_b_u16(oid, 0x12, 0)
    runtime_a_status10 = int.from_bytes(actor_a_before[0x10:0x12], 'little')
    blocked_conversion = bool(runtime_a_status10 & 0x0080)
    troop_units_100 = old_troops // 100
    troop_settlement: dict[str, Any] = {
        'addr': GBA_BATTLE_OFFICER_CITY_TROOP_SETTLEMENT_ADDR,
        'args': (oid, city_id),
        'troops_before': int(old_troops),
        'troops_cleared_before_status_test': True,
        'runtime_a_plus_0x10': int(runtime_a_status10),
        'runtime_a_bit_0x0080_blocks_conversion': bool(blocked_conversion),
        'troop_units_floor_100': int(troop_units_100),
        'unit_type_before': int(unit_type_before),
        'siege_equipment': {},
        'quality_weighted_average': {},
        'soldiers_add': {},
        'unit_equipment_add': {},
    }
    if not blocked_conversion:
        if old_troops != 0 and unit_type_before == GBA_BATTLE_UNIT_RAM:
            troop_settlement['siege_equipment'] = dict(
                gba_city_battering_ram_add_surface_080a9734(state, city_id, 1)
            )
        elif old_troops != 0 and unit_type_before == GBA_BATTLE_UNIT_CATAPULT:
            troop_settlement['siege_equipment'] = dict(
                gba_city_catapult_add_surface_080a963c(state, city_id, 1)
            )
        if troop_units_100 != 0:
            city_now = bytes(getattr(city, 'gba_runtime_raw_record', b'') or b'')
            if len(city_now) != 0x5C:
                raise ValueError(f'0x0805E820 city {city_id} runtime record changed size')
            city_soldiers_before = int.from_bytes(city_now[0x16:0x18], 'little')
            denominator = int(city_soldiers_before + troop_units_100)
            toboku_before = int(city_now[0x1F])
            sanzoku_before = int(city_now[0x20])
            toboku_after = (actor_b15 * troop_units_100 + toboku_before * city_soldiers_before) // denominator
            sanzoku_after = (actor_b14 * troop_units_100 + sanzoku_before * city_soldiers_before) // denominator
            toboku_trace = gba_city_toboku_setter_surface_080a9130(state, city_id, toboku_after)
            sanzoku_trace = gba_city_sanzoku_setter_surface_080a9244(state, city_id, sanzoku_after)
            soldiers_trace = gba_city_soldiers_add_surface_080a87c4(state, city_id, troop_units_100)
            equipment_trace: dict[str, Any] = {}
            if unit_type_before == GBA_BATTLE_UNIT_XBOW:
                equipment_trace = dict(gba_city_crossbow_add_surface_080a9390(state, city_id, troop_units_100))
            elif unit_type_before == GBA_BATTLE_UNIT_CAVALRY:
                equipment_trace = dict(gba_city_horse_add_surface_080a9820(state, city_id, troop_units_100))
            elif unit_type_before == GBA_BATTLE_UNIT_STRONG_XBOW:
                equipment_trace = dict(gba_city_strong_xbow_add_surface_080a9470(state, city_id, troop_units_100))
            elif unit_type_before == GBA_BATTLE_UNIT_AUTO_XBOW:
                equipment_trace = dict(gba_city_auto_xbow_add_surface_080a9550(state, city_id, troop_units_100))
            troop_settlement.update({
                'quality_weighted_average': {
                    'city_soldiers_before': int(city_soldiers_before),
                    'denominator': int(denominator),
                    'toboku_city_before_plus_0x1f': int(toboku_before),
                    'toboku_actor_b15': int(actor_b15),
                    'toboku_after': int(toboku_after),
                    'toboku_setter_080a9130': dict(toboku_trace),
                    'sanzoku_city_before_plus_0x20': int(sanzoku_before),
                    'sanzoku_actor_b14': int(actor_b14),
                    'sanzoku_after': int(sanzoku_after),
                    'sanzoku_setter_080a9244': dict(sanzoku_trace),
                },
                'soldiers_add': dict(soldiers_trace),
                'unit_equipment_add': equipment_trace,
            })

    # All city helpers above operate on the materialized record.  Native has a
    # single backing table, so synchronize that record before 0x08009924 reads
    # and commits the same city table.
    city_after_resources = bytes(getattr(city, 'gba_runtime_raw_record', b'') or b'')
    if len(city_after_resources) != 0x5C:
        raise ValueError(f'0x0805EA54 city {city_id} runtime record changed size')
    city_table_sync = bytearray(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    if len(city_table_sync) != len(city_table_before):
        raise ValueError('0x0805EA54 city table changed size during settlement')
    city_table_sync[city_start:city_start + 0x5C] = city_after_resources
    state.gba_city_runtime_table_raw = bytes(city_table_sync)

    # 0x0805AA40 removes a root from the active mode ring; 0x0805AC1C only
    # detaches a non-root member from its linked-root member chain.
    ring_or_linked_detach: dict[str, Any]
    init_resets: list[dict[str, Any]] = []
    if root_identity:
        source_mode = root_mode
        head_before = int.from_bytes(current_city_work[source_mode * 2:source_mode * 2 + 2], 'little')
        predecessor = 0xFFFF
        current = int(head_before)
        seen: set[int] = set()
        while current != oid:
            if current == 0xFFFF or current in seen or not 1 <= current <= 400:
                raise ValueError(f'0x0805AA40 root {oid} is absent from active mode {source_mode}')
            seen.add(current)
            predecessor = current
            current = read_b_u16(current, 0x0C)
        successor = read_b_u16(oid, 0x0C)
        if predecessor == 0xFFFF:
            current_city_work[source_mode * 2:source_mode * 2 + 2] = successor.to_bytes(2, 'little')
        else:
            write_b_u16(predecessor, 0x0C, successor)
        write_b_u16(oid, 0x0C, 0xFFFF)
        first_reset = gba_battle_init_entry_reset_by_officer_080bb1e4(
            init_before,
            oid,
            scene_active_0201ce48=scene48,
        )
        init_resets.append({key: value for key, value in first_reset.items() if key != 'raw'})
        init_work = bytes(first_reset['raw'])
        ring_or_linked_detach = {
            'addr': GBA_BATTLE_ACTIVE_MODE_REMOVE_ADDR,
            'source_mode': int(source_mode),
            'head_before': int(head_before),
            'head_after': int.from_bytes(current_city_work[source_mode * 2:source_mode * 2 + 2], 'little'),
            'predecessor_officer_id': int(predecessor),
            'successor_officer_id': int(successor),
        }
    else:
        predecessor = root_id
        current = read_b_u16(predecessor, 0x0E)
        seen = {root_id}
        while current != oid:
            if current == 0xFFFF or current in seen or not 1 <= current <= 400:
                raise ValueError(f'0x0805AC1C officer {oid} is absent from root {root_id} linked chain')
            seen.add(current)
            predecessor = current
            current = read_b_u16(current, 0x0E)
        successor = read_b_u16(oid, 0x0E)
        write_b_u16(predecessor, 0x0E, successor)
        write_b_u16(oid, 0x0E, 0xFFFF)
        init_work = init_before
        ring_or_linked_detach = {
            'addr': GBA_BATTLE_LINKED_MEMBER_DETACH_ADDR,
            'root_officer_id': int(root_id),
            'predecessor_officer_id': int(predecessor),
            'successor_officer_id': int(successor),
        }

    state.gba_officer_runtime_b_table_raw = bytes(runtime_b_work)
    battle.gba_current_city_work_raw = bytes(current_city_work)
    state.gba_last_battle_current_city_work = bytes(current_city_work)
    affected_before_insert = {oid, root_id, int(ring_or_linked_detach.get('predecessor_officer_id', 0xFFFF))}
    for affected_id in affected_before_insert:
        if not 1 <= affected_id <= 400:
            continue
        affected = _get_officer(state, affected_id)
        if affected is None:
            raise ValueError(f'0x0805EA54 affected officer {affected_id} is not materialized')
        start = (affected_id - 1) * 0x1C
        rec = bytes(runtime_b_work[start:start + 0x1C])
        affected.gba_runtime_b_raw_record = rec
        affected.battle_runtime_mode_next_officer_id = -1 if int.from_bytes(rec[0x0C:0x0E], 'little') == 0xFFFF else int.from_bytes(rec[0x0C:0x0E], 'little')
        affected.linked_next_officer_id = -1 if int.from_bytes(rec[0x0E:0x10], 'little') == 0xFFFF else int.from_bytes(rec[0x0E:0x10], 'little')

    city_insert = dict(gba_recruit_relocate_city_insert_surface_08009924(state, city_id, oid))
    call_order.append({
        'call_site': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_CALL_SITE,
        'target': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_ADDR,
        'args': (city_id, oid),
    })

    runtime_b_after_insert = bytearray(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b'')
    if len(runtime_b_after_insert) != len(runtime_b_before):
        raise ValueError('0x0805EA54 runtime-B table changed size during city insertion')
    actor_after_insert = bytearray(runtime_b_after_insert[b_start:b_start + 0x1C])
    actor_after_insert[0x0A] = 0xFF
    actor_after_insert[0x0B] = 0xFF
    actor_after_insert[0x0C:0x0E] = b'\xFF\xFF'
    actor_after_insert[0x0E:0x10] = b'\xFF\xFF'
    actor_after_insert[0x10:0x12] = oid.to_bytes(2, 'little')
    actor_after_insert[0x12:0x14] = b'\x00\x00'
    actor_after_insert[0x14] = 0
    actor_after_insert[0x15] = 0
    actor_after_insert[0x16] = 0
    actor_after_insert[0x18] = 0
    actor_after_insert[0x1A:0x1C] = b'\x00\x00'
    runtime_b_after_insert[b_start:b_start + 0x1C] = actor_after_insert

    second_reset = gba_battle_init_entry_reset_by_officer_080bb1e4(
        init_work,
        oid,
        scene_active_0201ce48=scene48,
    )
    init_resets.append({key: value for key, value in second_reset.items() if key != 'raw'})
    init_after = bytes(second_reset['raw'])
    actor_after_insert[0x1A:0x1C] = (0x0080).to_bytes(2, 'little')
    runtime_b_after_insert[b_start:b_start + 0x1C] = actor_after_insert

    state.gba_officer_runtime_b_table_raw = bytes(runtime_b_after_insert)
    battle.gba_current_battle_work_raw = bytes(current_battle_work)
    state.gba_last_battle_current_battle_work = bytes(current_battle_work)
    gba_battle_sync_init_work_raw(state, battle, init_after)

    # Commit exact runtime-B projections.  +0x08 and +0x17 intentionally stay
    # as produced/preserved by the native city insertion and reset helpers.
    actor_final_raw = bytes(actor_after_insert)
    officer.gba_runtime_b_raw_record = actor_final_raw
    officer.battle_runtime_x = 0xFF
    officer.battle_runtime_y = 0xFF
    officer.battle_runtime_mode_next_officer_id = -1
    officer.linked_next_officer_id = -1
    officer.linked_root_officer_id = oid
    officer.battle_runtime_b12 = 0
    officer.unit_soldiers = 0
    officer.battle_runtime_b14 = 0
    officer.battle_runtime_b15 = 0
    officer.battle_runtime_b16 = 0
    officer.battle_runtime_b17 = int(actor_final_raw[0x17])
    officer.battle_runtime_b18 = 0
    officer.battle_runtime_flags1a = 0x0080
    officer.battle_entry_battle_class = -1
    officer.city_id = city_id
    officer.force_id = actor_owner
    officer.is_captured = False
    for strategic_city in list(getattr(state, 'cities', ()) or ()):
        if strategic_city is None:
            continue
        stationed = list(getattr(strategic_city, 'stationed_officers', ()) or ())
        if oid in stationed:
            strategic_city.stationed_officers = [value for value in stationed if int(value) != oid]
    projection_city_table = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    projection_runtime_a = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
    projected_chain: list[int] = []
    projected_seen: set[int] = set()
    projected_current = int.from_bytes(
        projection_city_table[city_start + 0x02:city_start + 0x04],
        'little',
    )
    while projected_current != 0xFFFF:
        if not 1 <= projected_current <= 400 or projected_current in projected_seen:
            raise ValueError(f'0x08009924 produced an invalid target-city chain at {projected_current}')
        projected_seen.add(projected_current)
        projected_chain.append(projected_current)
        projected_start = (projected_current - 1) * 0x14
        projected_current = int.from_bytes(
            projection_runtime_a[projected_start:projected_start + 2],
            'little',
        )
    city.stationed_officers = projected_chain
    setattr(officer, 'battle_runtime_prelaunch_owned_chain_removed_08097734', False)
    setattr(officer, 'battle_runtime_strategic_chain_removed_pending_insert', False)
    if actor_unit is not None:
        actor_unit.x = 0xFF
        actor_unit.y = 0xFF
        actor_unit.mode_next_officer_id = -1
        actor_unit.linked_root_officer_id = oid
        actor_unit.linked_member_officer_ids = []
        actor_unit.soldiers = 0
        actor_unit.morale = 0
        actor_unit.training = 0
        actor_unit.runtime_readiness_byte = 0
        actor_unit.fire_arrow_uses_byte = 0
        actor_unit.battle_runtime_flags1a = 0x0080
        actor_unit.entry_battle_class = -1
        actor_unit.unit_type = GBA_BATTLE_UNIT_INFANTRY
    if not root_identity:
        root_object = _get_officer(state, root_id)
        root_unit_object = _battle_ai_live_unit_by_officer_id(battle, root_id)
        if root_object is not None:
            members: list[int] = []
            current = int(getattr(root_object, 'linked_next_officer_id', -1))
            while current >= 0:
                members.append(current)
                next_object = _get_officer(state, current)
                current = int(getattr(next_object, 'linked_next_officer_id', -1)) if next_object is not None else -1
            if root_unit_object is not None:
                root_unit_object.linked_member_officer_ids = members

    mode_heads = dict(getattr(battle, 'mode_first_officers', {}) or {})
    if root_identity:
        head_after = int.from_bytes(current_city_work[root_mode * 2:root_mode * 2 + 2], 'little')
        if head_after == 0xFFFF:
            mode_heads.pop(root_mode, None)
        else:
            mode_heads[root_mode] = head_after
        battle.mode_first_officers = mode_heads
        mode_next = dict(getattr(battle, 'mode_next_by_officer', {}) or {})
        mode_next.pop(oid, None)
        predecessor = int(ring_or_linked_detach.get('predecessor_officer_id', 0xFFFF))
        if predecessor != 0xFFFF:
            successor = int(ring_or_linked_detach.get('successor_officer_id', 0xFFFF))
            mode_next[predecessor] = -1 if successor == 0xFFFF else successor
        battle.mode_next_by_officer = mode_next
    linked_groups = dict(getattr(battle, 'linked_root_groups', {}) or {})
    if root_identity:
        linked_groups.pop(oid, None)
    elif root_id in linked_groups:
        linked_groups[root_id] = tuple(value for value in tuple(linked_groups[root_id]) if int(value) != oid)
    battle.linked_root_groups = linked_groups

    # 0x08041028 scans the literal halfwords in pointer order: x outer, y
    # inner.  Each nonzero terrain cell reaches 0x0802F318; only its proved
    # 0x0F chain predicate can perform the 0x0F -> 0x0C write family.
    low_before = _low_layer_for_battle(battle)
    if len(low_before) != GBA_BATTLE_CELL_COUNT:
        raise ValueError('0x08041028 requires the exact 220-byte low terrain layer')
    template = bytes(GBA_BATTLE_FIXED_DEPLOYMENT_TEMPLATE)
    if len(template) != GBA_BATTLE_DEPLOYMENT_TEMPLATE_BYTE_COUNT:
        raise ValueError('0x08041028 fixed deployment template size mismatch')
    low_after = bytes(low_before)
    map_sweep_calls: list[dict[str, Any]] = []
    map_sweep_changes: list[tuple[int, int, int, int]] = []
    hidden_blockers = _special_terrain_hidden_blockers(battle)
    occupants = _special_terrain_occupants(state, oid)
    template_index = 0
    for x in range(20):
        for y in range(11):
            template_value = int.from_bytes(template[template_index * 2:template_index * 2 + 2], 'little')
            template_index += 1
            terrain_value = int(gba_battle_low_code_at(low_after, x, y)) & 0x0F
            if template_value != 0 or terrain_value == 0:
                continue
            predicate = _special_terrain_chain_predicate_0f(
                low_after,
                x,
                y,
                hidden_blockers=hidden_blockers,
                occupants=occupants,
                selected_tag=0,
            )
            row = {
                'x': x, 'y': y, 'template_halfword': template_value,
                'terrain_mask_0x0f': terrain_value,
                'predicate_0802f06c': dict(predicate),
                'rewrite_called': bool(predicate.get('ok', False)),
            }
            if bool(predicate.get('ok', False)):
                low_after, changes = _special_terrain_rewrite_0f_to_0c(low_after, x, y)
                row['changes_0802f1a4'] = tuple(changes)
                map_sweep_changes.extend(changes)
            map_sweep_calls.append(row)
    battle.terrain_low_layer = bytes(low_after)

    # The insertion helper may have changed the target record after the prior
    # synchronization.  Its table is authoritative; refresh the City mirror.
    final_city_table = bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b'')
    final_city_raw = final_city_table[city_start:city_start + 0x5C]
    city.gba_runtime_raw_record = final_city_raw
    city_owner_after = int(final_city_raw[0x18]) & 0xFF
    direction_after = int(getattr(actor_unit, 'facing', getattr(officer, 'battle_facing', -1)))
    after_snapshot = _battle_enemy_handler_state_snapshot(state, battle)
    diff = _battle_enemy_handler_snapshot_diff(before_snapshot, after_snapshot)
    trace = {
        'ok': True,
        'entry_addr': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR,
        'args': (oid, city_id),
        'actor_officer_id': oid,
        'target_city_id': city_id,
        'actor_owner_force_id': actor_owner,
        'target_city_owner_before': city_owner,
        'target_city_owner_after': city_owner_after,
        'target_city_owner_relation_before': (
            'neutral' if city_owner == 0xFF
            else 'same_force' if city_owner == actor_owner
            else 'different_force'
        ),
        'city_owner_transfer_via_08009924': city_owner == 0xFF and city_owner_after == actor_owner,
        'root_identity_0805a708': bool(root_identity),
        'linked_root_officer_id_0805a6b8': int(root_id),
        'linked_root_active_head_0805bd98': bool(root_active),
        'scene_active_0201ce48': scene48,
        'scene_active_0201ce70': scene70,
        'presenter_calls_recorded_not_materialized': True,
        'occupancy_writes_0803e078': tuple(occupancy_writes),
        'resource_transfers': tuple(resource_transfers),
        'troop_settlement_0805e820': dict(troop_settlement),
        'ring_or_linked_detach': dict(ring_or_linked_detach),
        'city_insert_08009924': dict(city_insert),
        'runtime_reset_0805cd38': {
            'actor_runtime_b_before': actor_b_before,
            'actor_runtime_b_after': actor_final_raw,
            'preserved_offsets': (0x08, 0x09, 0x17),
            'cleared_or_rewritten_offsets': (0x0A, 0x0B, 0x0C, 0x0E, 0x10, 0x12, 0x14, 0x15, 0x16, 0x18, 0x1A),
            'action_ended_setter_0805c10c_after_reset': 0x0080,
        },
        'init_resets_080bb1e4': tuple(init_resets),
        'map_sweep_08041028': {
            'addr': GBA_BATTLE_OFFICER_SETTLEMENT_MAP_SWEEP_ADDR,
            'literal_template_addr': GBA_BATTLE_OFFICER_SETTLEMENT_TEMPLATE_ADDR,
            'loop_order': 'x_0_19_outer_y_0_10_inner',
            'calls_0802f318': tuple(map_sweep_calls),
            'terrain_changes_0f_to_0c': tuple(map_sweep_changes),
        },
        'call_order_tail': tuple(call_order),
        'facing_before': int(direction_before),
        'facing_after': int(direction_after),
        'facing_unchanged': int(direction_before) == int(direction_after),
        'target_hit_damage_contact_writes': (),
        'route_work_cleanup_calls': (),
        'state_diff': dict(diff),
        'battle_global_changed_offsets': tuple(diff['battle_global_changed_offsets']),
        'route_work_unchanged': bool(diff['route_work_unchanged']),
        'rng_seed_before': rng_before,
        'rng_seed_after': after_snapshot['rng_seed'],
        'rng_changed': bool(diff['rng_changed']),
        'native_return': {'semantic_result': None, 'saved_lr_epilogue': True},
        'rejected_unproved_states': (
            'missing_strategic_chain_removal_predecessor',
            'damaged_owned_or_linked_chain',
        ),
    }
    setattr(officer, 'gba_last_battle_officer_settlement_0805ea54', dict(trace))
    history = list(getattr(state, 'gba_battle_officer_settlement_history_0805ea54', []) or [])
    history.append(dict(trace))
    setattr(state, 'gba_battle_officer_settlement_history_0805ea54', history[-256:])
    return trace


def _battle_run_away_status_settlement_0805eca4(
    state: Any,
    battle: Any,
    actor: Any,
    *,
    presenter_mode: int,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
    apply_writes: bool = True,
) -> dict[str, Any]:
    """Execute the gameplay writes below ``0x0805ECA4(actor, mode)``.

    The native body walks the selected officer's linked root from the first
    member onward, settles every member through ``0x0805EA54``, and settles
    the root last.  ``mode == 0`` only adds the native message/presenter tail;
    it does not change this write order.
    """
    if state is None or battle is None or actor is None:
        raise ValueError('0x0805ECA4 requires state, battle and actor')
    work = getattr(battle, 'gba_current_battle_work_raw', b'')
    if not isinstance(work, (bytes, bytearray, memoryview)) or len(work) != GBA_BATTLE_CURRENT_WORK_SIZE:
        raise ValueError('0x0805ECA4 requires exact 0x1F8-byte 0x0200F450 battle work')
    current_city_id = int(bytes(work)[7]) & 0xFF
    current_city = _get_city(state, current_city_id)
    if current_city_id == 0xFF or current_city is None:
        raise ValueError(f'0x0805ECA4 current battle city {current_city_id} is not materialized')
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(getattr(actor, 'id', -1)))
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, actor, actor_unit)
    if root is None or int(root_id) == 0xFFFF:
        raise ValueError(f'0x0805ECA4 linked root {int(root_id)} is not materialized')

    member_ids: list[int] = []
    seen = {int(root_id)}
    next_id = _battle_ai_linked_next_0805ab40(root, root_unit)
    while int(next_id) != 0xFFFF:
        next_i = int(next_id) & 0xFFFF
        if next_i in seen:
            raise ValueError(f'0x0805ECA4 linked-next cycle at officer {next_i}')
        seen.add(next_i)
        member = _get_officer(state, next_i)
        member_unit = _battle_ai_live_unit_by_officer_id(battle, next_i)
        if member is None:
            raise ValueError(f'0x0805ECA4 linked member {next_i} is not materialized')
        member_ids.append(next_i)
        next_id = _battle_ai_linked_next_0805ab40(member, member_unit)

    settle_order = tuple(member_ids) + (int(root_id),)
    for officer_id in settle_order:
        officer = _get_officer(state, int(officer_id))
        if officer is None:
            raise ValueError(f'0x0805ECA4 settlement officer {officer_id} is not materialized')
        removed = bool(
            getattr(officer, 'battle_runtime_prelaunch_owned_chain_removed_08097734', False)
            or getattr(officer, 'battle_runtime_strategic_chain_removed_pending_insert', False)
        )
        if not removed:
            raise ValueError(
                f'0x0805ECA4 officer {officer_id} lacks the proved pre-settlement '
                'strategic-chain removal marker'
            )
    if not bool(apply_writes):
        return {
            'ok': True,
            'apply_addr': GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR,
            'actor_officer_id': int(getattr(actor, 'id', 0xFFFF)) & 0xFFFF,
            'linked_root_officer_id': int(root_id) & 0xFFFF,
            'settlement_order_members_then_root': tuple(settle_order),
            'current_battle_city_id_0200f450_7': int(current_city_id),
            'preflight_only': True,
        }
    settlements: list[dict[str, Any]] = []
    for officer_id in settle_order:
        officer = _get_officer(state, int(officer_id))
        settlement = _battle_officer_strategic_settlement_0805ea54(
            state,
            battle,
            officer,
            current_city,
            scene_active_0201ce48=int(scene_active_0201ce48),
            scene_active_0201ce70=int(scene_active_0201ce70),
        )
        settlements.append(settlement)

    mode_i = int(presenter_mode) & 0xFF
    return {
        'ok': True,
        'apply_addr': GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR,
        'linked_root_getter_addr': 0x0805A6B8,
        'linked_next_getter_addr': GBA_BATTLE_LINKED_NEXT_GETTER_ADDR,
        'settlement_addr': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR,
        'actor_officer_id': int(getattr(actor, 'id', 0xFFFF)) & 0xFFFF,
        'linked_root_officer_id': int(root_id) & 0xFFFF,
        'linked_member_ids_first': tuple(member_ids),
        'settlement_order_members_then_root': tuple(settle_order),
        'current_battle_city_id_0200f450_7': int(current_city_id),
        'presenter_mode_u8': int(mode_i),
        'presenter_called': mode_i == 0,
        'settlements_0805ea54': tuple(settlements),
        'native_return': {
            'semantic_result': False,
            'saved_lr_epilogue': True,
        },
    }


def gba_battle_immediate_naval_retreat_08057008(
    state: GameState,
    battle: BattleState | None = None,
    *,
    actor_officer_id: int | None = None,
    confirm_result_080b0108: bool | None = None,
    scene_active_0201ce48: int,
    scene_active_0201ce70: int,
) -> dict[str, Any]:
    """Execute the closed ``0x08057008`` player retreat tail.

    The only external input is the confirmation result read by the
    human/nondelegated branch.  Automatic/delegated calls reject that input as
    unused, and the native function never asks for a retreat city.
    """
    if state is None:
        raise ValueError('0x08057008 requires GameState')
    if battle is None:
        battle = getattr(state, 'battle', None)
    if battle is None:
        raise ValueError('0x08057008 requires BattleState')
    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF)) & 0xFFFF
    if actor_officer_id is not None and (int(actor_officer_id) & 0xFFFF) != selected_id:
        raise ValueError(
            f'0x08057008 actor {int(actor_officer_id) & 0xFFFF} does not match '
            f'0x0200FA3C selected {selected_id}'
        )
    actor = _get_officer(state, selected_id)
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if actor is None or actor_unit is None:
        raise ValueError(f'0x08057008 selected officer/unit {selected_id} is not materialized')

    head_active = _battle_ai_head_active_0805bea8(actor, actor_unit)
    human = _battle_ai_current_officer_gate_0805c5dc(state, battle, actor)
    delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, actor, actor_unit)
    confirm_required = bool(human.get('value', False)) and not bool(delegated.get('value', False))
    if confirm_required:
        if not isinstance(confirm_result_080b0108, bool):
            raise ValueError('0x08057008 human/nondelegated branch requires boolean confirm_result_080b0108')
        confirmed = bool(confirm_result_080b0108)
    else:
        if confirm_result_080b0108 is not None:
            raise ValueError('0x08057008 automatic/delegated branch does not read confirm_result_080b0108')
        confirmed = True

    before = _battle_enemy_handler_state_snapshot(state, battle)
    base = {
        'ok': True,
        'handler_addr': GBA_BATTLE_RUN_AWAY_IMMEDIATE_NAVAL_TAIL_ADDR,
        'actor_officer_id_0200fa3c': int(selected_id),
        'head_active_0805bea8': bool(head_active),
        'current_officer_gate_0805c5dc': dict(human),
        'delegated_0805be20': dict(delegated),
        'confirm_required': bool(confirm_required),
        'confirm_result_080b0108': bool(confirmed) if confirm_required else None,
        'native_return': {
            'semantic_result': False,
            'saved_lr_epilogue': True,
            'direct_caller_return_thumb': {
                0x08026496: 0x0802649B,
                0x08058F08: 0x08058F0D,
            },
        },
    }
    if not confirmed:
        after = _battle_enemy_handler_state_snapshot(state, battle)
        return {
            **base,
            'applied': False,
            'branch': 'human_confirmation_zero_return',
            'mode_ring_rows': (),
            'apply_rows': (),
            'state_diff': _battle_enemy_handler_snapshot_diff(before, after),
        }

    apply_rows: list[dict[str, Any]] = []
    if head_active:
        mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
        if not bool(mode_info.get('ok', False)) or not 0 <= int(mode_info.get('mode', -1)) <= 5:
            raise ValueError('0x08057008 root-active branch requires materialized 0x0200F450[2] mode')
        mode = int(mode_info['mode'])
        rows = list(_battle_ai_mode_ring_rows_0803fe9c(
            state,
            battle,
            mode,
            include_active_head_bit_clear=True,
        ))
        mode_ring_ids = tuple(int(getattr(officer, 'id', 0xFFFF)) for officer, _unit in rows)
        for current, _current_unit in rows:
            _battle_run_away_status_settlement_0805eca4(
                state,
                battle,
                current,
                presenter_mode=0,
                scene_active_0201ce48=int(scene_active_0201ce48),
                scene_active_0201ce70=int(scene_active_0201ce70),
                apply_writes=False,
            )
        for current, current_unit in rows:
            current_id = int(getattr(current, 'id', 0xFFFF)) & 0xFFFF
            readiness = _battle_ai_linked_root_readiness_0805b044(
                state,
                battle,
                current,
                current_unit,
            )
            action_end = _battle_ai_consume_linked_root_readiness_0805c194(
                state,
                battle,
                current,
                current_unit,
                readiness,
            )
            settlement = _battle_run_away_status_settlement_0805eca4(
                state,
                battle,
                current,
                presenter_mode=0,
                scene_active_0201ce48=int(scene_active_0201ce48),
                scene_active_0201ce70=int(scene_active_0201ce70),
            )
            apply_rows.append({
                'officer_id': int(current_id),
                'saved_next_mode_officer_id_0805a890': (
                    int(mode_ring_ids[len(apply_rows) + 1])
                    if len(apply_rows) + 1 < len(mode_ring_ids)
                    else 0xFFFF
                ),
                'readiness_before_0805b044': int(readiness),
                'action_end_0805c194': dict(action_end),
                'settlement_0805eca4': dict(settlement),
            })
        branch = 'head_active_entire_current_mode_ring'
        mode_trace: dict[str, Any] = {
            **dict(mode_info),
            'mode_ring_officer_ids_0803fe9c_0805a890': tuple(mode_ring_ids),
        }
    else:
        _battle_run_away_status_settlement_0805eca4(
            state,
            battle,
            actor,
            presenter_mode=0,
            scene_active_0201ce48=int(scene_active_0201ce48),
            scene_active_0201ce70=int(scene_active_0201ce70),
            apply_writes=False,
        )
        readiness = _battle_ai_linked_root_readiness_0805b044(state, battle, actor, actor_unit)
        action_end = _battle_ai_consume_linked_root_readiness_0805c194(
            state,
            battle,
            actor,
            actor_unit,
            readiness,
        )
        settlement = _battle_run_away_status_settlement_0805eca4(
            state,
            battle,
            actor,
            presenter_mode=0,
            scene_active_0201ce48=int(scene_active_0201ce48),
            scene_active_0201ce70=int(scene_active_0201ce70),
        )
        apply_rows.append({
            'officer_id': int(selected_id),
            'readiness_before_0805b044': int(readiness),
            'action_end_0805c194': dict(action_end),
            'settlement_0805eca4': dict(settlement),
        })
        branch = 'head_inactive_selected_only'
        mode_trace = {}

    after = _battle_enemy_handler_state_snapshot(state, battle)
    return {
        **base,
        'applied': True,
        'branch': str(branch),
        'mode_ring_rows': dict(mode_trace),
        'apply_rows': tuple(apply_rows),
        'state_diff': _battle_enemy_handler_snapshot_diff(before, after),
    }


def _battle_ai_all_army_retreat_target_selector_080585c0(
    state: Any,
    battle: Any,
    actor: Any,
    *,
    target_city_id: int | None = None,
) -> dict[str, Any]:
    city_list = _battle_ai_retreat_city_candidates_080ac36c_selector5(state, battle)
    candidates = tuple(int(v) for v in tuple(city_list.get('candidate_city_ids', ()) or ()))
    selected = 0xFF
    reason = 'no_candidates'
    if candidates:
        if target_city_id is not None and int(target_city_id) in candidates:
            selected = int(target_city_id) & 0xFF
            reason = 'explicit_target_city'
        elif target_city_id is not None:
            reason = 'explicit_target_not_in_selector5_candidates'
        else:
            selected = int(candidates[0]) & 0xFF
            reason = 'deterministic_ui_default_first_candidate'
    return {
        'selector_addr': GBA_BATTLE_ALL_ARMY_RETREAT_TARGET_SELECTOR_ADDR,
        'city_list_clear_addr': GBA_BATTLE_RETREAT_CITY_LIST_CLEAR_ADDR,
        'city_list_builder_addr': GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR,
        'actor_id': int(getattr(actor, 'id', 0xFFFF)) if actor is not None else 0xFFFF,
        'city_list_080ac36c_selector5': dict(city_list),
        'candidate_city_ids': candidates,
        'target_city_id_arg': int(target_city_id) if target_city_id is not None else -1,
        'selected_city_id': int(selected),
        'ok': selected != 0xFF,
        'reason': reason,
    }


def _battle_mark_side_all_army_retreat_08058d70(state: Any, battle: Any, side: int, target_city_id: int) -> tuple[dict[str, Any], ...]:
    rows = _alive_unit_rows(state, battle, int(side))
    out: list[dict[str, Any]] = []
    for actor, unit, _row_side in rows:
        oid = int(getattr(actor, 'id', -1))
        for obj in (actor, unit):
            if obj is None:
                continue
            for attr, value in (
                ('battle_runtime_run_away_retreat', True),
                ('battle_runtime_retreated', True),
                ('battle_runtime_run_away_addr', GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR),
                ('battle_runtime_retreat_city_id', int(target_city_id)),
                ('battle_runtime_retreat_city_apply_addr', GBA_BATTLE_ALL_ARMY_RETREAT_TARGET_SELECTOR_ADDR),
            ):
                try:
                    setattr(obj, attr, value)
                except Exception:
                    pass
        if unit is not None:
            for attr in ('runtime_readiness_byte', 'movement'):
                try:
                    setattr(unit, attr, 0)
                except Exception:
                    pass
        try:
            actor.battle_runtime_b16 = 0
        except Exception:
            pass
        out.append({
            'officer_id': int(oid),
            'target_city_id': int(target_city_id),
            'run_away_addr': GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR,
        })
    return tuple(out)


def gba_battle_all_army_retreat_followup_08058d70(
    state: GameState | None,
    battle: BattleState | None = None,
    *,
    retreat_side: int,
    target_city_id: int | None = None,
) -> dict[str, Any]:
    """Model `0x08058D70` full-army retreat branch for the current battle city."""
    if state is None:
        return {'ok': False, 'applied': False, 'followup_addr': GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR, 'reason': 'missing_state'}
    if battle is None:
        battle = getattr(state, 'battle', None)
    if battle is None:
        return {'ok': False, 'applied': False, 'followup_addr': GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR, 'reason': 'missing_battle'}
    side_i = int(retreat_side) & 1
    primary_id = _battle_ai_primary_active_officer_08040110(state, battle, side_i)
    actor = _get_officer(state, int(primary_id)) if int(primary_id) != 0xFFFF else None
    actor_unit = _find_unit(battle, int(primary_id)) if actor is not None else None
    exists = _battle_ai_city_candidate_exists_080ac458_selector5(state, battle)
    if int(exists.get('value', 0)) == 0:
        return {
            'ok': True,
            'applied': False,
            'followup_addr': GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR,
            'reason': 'no_selector5_retreat_city',
            'city_candidate_exists_080ac458': dict(exists),
            'message_table_addr': 0x081E4A6C,
        }
    target = _battle_ai_all_army_retreat_target_selector_080585c0(
        state,
        battle,
        actor,
        target_city_id=target_city_id,
    )
    selected_city_id = int(target.get('selected_city_id', 0xFF)) & 0xFF
    if selected_city_id == 0xFF:
        return {
            'ok': True,
            'applied': False,
            'followup_addr': GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR,
            'reason': 'all_army_target_selector_returned_0xff',
            'city_candidate_exists_080ac458': dict(exists),
            'target_selector_080585c0': dict(target),
        }
    marked = _battle_mark_side_all_army_retreat_08058d70(state, battle, side_i, selected_city_id)
    shared = _battle_ai_shared_retreat_result_apply_08058bac(state, battle, actor, actor_unit)
    return {
        'ok': True,
        'applied': True,
        'followup_addr': GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR,
        'retreat_mode_menu_addr': GBA_BATTLE_RETREAT_MODE_MENU_ADDR,
        'selected_menu_item': 'all_army_retreat',
        'selected_menu_index': 0,
        'waiting_officer_subset_addr': GBA_BATTLE_WAITING_OFFICER_SUBSET_RETREAT_ADDR,
        'retreat_side': int(side_i),
        'primary_officer_id_08040110': int(primary_id),
        'city_candidate_exists_080ac458': dict(exists),
        'target_selector_080585c0': dict(target),
        'marked_retreat_units': tuple(marked),
        'shared_retreat_result_apply_08058bac': dict(shared),
        'selected_city_id': int(selected_city_id),
    }


def _battle_ai_shared_retreat_result_apply_08058bac(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
) -> dict[str, Any]:
    current_city = _current_battle_city(state, battle)
    current_officer_id = int(getattr(actor, 'id', 0xFFFF)) if actor is not None else 0xFFFF
    selected_city_id = 0xFF

    wait_list = _battle_ai_officer_list_0800a9e4(state, battle, 0x10)
    wait_target: dict[str, Any] = {}
    wait_moves: list[dict[str, Any]] = []
    if int(wait_list.get('count', 0)) != 0:
        wait_target = _battle_ai_retreat_target_selector_080583d0(state, battle, actor, mode=1)
        selected_city_id = int(wait_target.get('selected_city_id', 0xFF)) & 0xFF
        if selected_city_id != 0xFF:
            for oid in tuple(wait_list.get('officer_ids', ()) or ()):
                off = _get_officer(state, int(oid))
                wait_moves.append(_battle_ai_move_officer_to_city_0805746c(state, off, selected_city_id))

    prisoner_list = _battle_ai_officer_list_0800a9e4(state, battle, 0x80)
    prisoner_target: dict[str, Any] = {}
    prisoner_transfer: dict[str, Any] = {}
    if int(prisoner_list.get('count', 0)) != 0:
        prisoner_target = _battle_ai_prisoner_target_selector_08058760(state, battle, actor)
        prisoner_city_id = int(prisoner_target.get('selected_city_id', 0xFF)) & 0xFF
        if prisoner_city_id != 0xFF:
            prisoner_transfer = _battle_ai_transfer_prisoners_080411fc(
                state,
                battle,
                tuple(prisoner_list.get('officer_ids', ()) or ()),
                prisoner_city_id,
            )

    resource_transfer: dict[str, Any] = {}
    current_officer_apply: dict[str, Any] = {}
    current_officer_selector: dict[str, Any] = {}
    same_side_followup: dict[str, Any] = {}
    if current_officer_id == 0xFFFF:
        if selected_city_id == 0xFF:
            selected_city_id = int(getattr(current_city, 'id', 0xFF)) if current_city is not None else 0xFF
        resource_transfer = _battle_ai_transfer_city_resources_08058bac(state, battle, selected_city_id)
    else:
        city_list = _battle_ai_retreat_city_candidates_080ac36c_selector5(state, battle)
        current_officer_selector = _battle_ai_retreat_city_candidates_08057aa8_from_list(state, battle, actor, city_list)
        selected_current_city_id = int(current_officer_selector.get('selected_city_id', 0xFF)) & 0xFF
        if selected_current_city_id != 0xFF:
            current_officer_apply = _battle_ai_move_officer_to_city_0805746c(state, actor, selected_current_city_id)
            if bool(current_officer_apply.get('ok', False)):
                selected_city_id = selected_current_city_id
                _battle_ai_mark_retreat_city_runtime(
                    actor,
                    actor_unit,
                    selected_current_city_id,
                    GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
                )
                actor_side = _side_for_unit(battle, actor, actor_unit)
                same_side_followup = _battle_ai_same_side_non_primary_retreat_followup_08057f54(state, battle, actor_side)

    return {
        'ok': True,
        'applied': True,
        'shared_retreat_result_apply_addr': GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR,
        'current_officer_id': int(current_officer_id),
        'current_city_id': int(getattr(current_city, 'id', -1)) if current_city is not None else -1,
        'wait_list_0800a9e4': dict(wait_list),
        'wait_target_080583d0': dict(wait_target),
        'wait_moves_080588ec': tuple(wait_moves),
        'prisoner_list_0800a9e4': dict(prisoner_list),
        'prisoner_target_08058760': dict(prisoner_target),
        'prisoner_transfer_080411fc': dict(prisoner_transfer),
        'resource_transfer': dict(resource_transfer),
        'current_officer_selector_08057aa8': dict(current_officer_selector),
        'current_officer_apply_0805746c': dict(current_officer_apply),
        'same_side_non_primary_retreat_followup_08057f54': dict(same_side_followup),
        'selected_city_id': int(selected_city_id) & 0xFF,
    }


def _battle_ai_apply_run_away_retreat_city_tail(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    decision: Mapping[str, Any],
) -> dict[str, Any]:
    branch = str(dict(decision or {}).get('branch', ''))
    if branch not in ('shared_unit_retreat_0805815c', 'shared_primary_retreat_dispatch_08058e88'):
        return {
            'ok': False,
            'applied': False,
            'reason': 'branch_has_no_retreat_city_apply',
            'branch': branch,
        }
    if branch == 'shared_primary_retreat_dispatch_08058e88':
        mode = int(dict(decision or {}).get('retreat_dispatch_mode_arg', -1))
        if mode != 3:
            apply_08058bac = _battle_ai_shared_retreat_result_apply_08058bac(state, battle, actor, actor_unit)
            return {
                'ok': bool(apply_08058bac.get('ok', False)),
                'applied': bool(apply_08058bac.get('applied', False)),
                'reason': 'primary_dispatch_mode_routes_to_08058bac',
                'branch': branch,
                'retreat_dispatch_mode_arg': int(mode),
                'shared_retreat_result_apply_08058bac': dict(apply_08058bac),
            }
    selector = _battle_ai_retreat_city_candidates_08057aa8(state, battle, actor)
    selected_city_id = int(selector.get('selected_city_id', 0xFF)) & 0xFF
    if selected_city_id == 0xFF:
        return {
            'ok': True,
            'applied': False,
            'reason': 'retreat_city_selector_returned_0xff',
            'selector_08057aa8': dict(selector),
        }
    apply = _battle_ai_move_officer_to_city_0805746c(state, actor, selected_city_id)
    _battle_ai_mark_retreat_city_runtime(actor, actor_unit, selected_city_id, GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR)
    return {
        'ok': bool(apply.get('ok', False)),
        'applied': bool(apply.get('ok', False)),
        'selector_08057aa8': dict(selector),
        'city_apply_0805746c': dict(apply),
    }


def _battle_ai_run_away_decision_0802646c(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> dict[str, Any]:
    actor_id = int(getattr(actor, 'id', -1))
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    special_gate = _battle_ai_special_terrain_global_gate_0803f000(battle)
    scratch = dict(getattr(battle, 'last_ai_strategy_scratch', {}) or {})
    if int(scratch.get('actor_officer_id', -2)) == actor_id and int(scratch.get('actor_side', -1)) == (int(side) & 1):
        primary = int(scratch.get('efbc_current_primary_08040110', 0xFFFF)) & 0xFFFF
        primary_source = 'last_ai_strategy_scratch'
    else:
        primary = _battle_ai_primary_active_officer_08040110(state, battle, int(side))
        primary_source = '0x08040110_runtime_b_mode_ring'
    base = {
        'wrapper_addr': GBA_BATTLE_AUTO_RUN_AWAY_ADDR,
        'mode_0200f450_2': dict(mode_info),
        'special_terrain_global_gate_0803f000': int(special_gate),
        'current_selected_officer_id': int(actor_id),
        'primary_active_0200efbc': int(primary),
        'primary_source': primary_source,
    }
    if not bool(mode_info.get('ok', False)):
        return {**base, 'selected': False, 'reason': 'current_mode_byte_unmaterialized'}
    mode = int(mode_info.get('mode', -1)) & 0xFF
    if special_gate == 0 and mode == 0:
        return {
            **base,
            'selected': True,
            'branch': 'immediate_naval_retreat_08057008',
            'tail_addrs': (GBA_BATTLE_RUN_AWAY_IMMEDIATE_NAVAL_TAIL_ADDR,),
            'retreat_city_selection_required': True,
        }
    retreat_dest = _battle_ai_retreat_destination_predicate_0805caa8(state, battle, actor)
    if bool(retreat_dest.get('value', False)):
        if actor_id == int(primary):
            return {
                **base,
                'selected': True,
                'branch': 'shared_primary_retreat_dispatch_08058e88',
                'tail_addrs': (GBA_BATTLE_RUN_AWAY_SHARED_DISPATCH_TAIL_ADDR,),
                'retreat_destination_predicate_0805caa8': dict(retreat_dest),
                'retreat_dispatch_mode_arg': int(mode),
                'retreat_city_selection_required': True,
            }
        return {
            **base,
            'selected': True,
            'branch': 'shared_unit_retreat_0805815c',
            'tail_addrs': (GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR,),
            'retreat_destination_predicate_0805caa8': dict(retreat_dest),
            'retreat_city_selection_required': True,
        }
    if actor_id == int(primary):
        return {
            **base,
            'selected': False,
            'reason': 'current_selected_is_primary_0200efbc',
            'retreat_destination_predicate_0805caa8': dict(retreat_dest),
        }
    if mode != 0:
        return {
            **base,
            'selected': False,
            'reason': 'mode_not_0',
            'retreat_destination_predicate_0805caa8': dict(retreat_dest),
        }
    if special_gate == 0:
        return {
            **base,
            'selected': False,
            'reason': 'naval_gate_without_immediate_branch',
            'retreat_destination_predicate_0805caa8': dict(retreat_dest),
        }
    martial = _battle_ai_effective_martial_08006af4(actor)
    threshold = max(0, int(martial) - 0x5A)
    roll = int(rng.rand(threshold)) if hasattr(rng, 'rand') else 0
    if roll == 0:
        return {
            **base,
            'selected': False,
            'reason': 'rand_threshold_roll_zero',
            'retreat_destination_predicate_0805caa8': dict(retreat_dest),
            'effective_martial_08006af4': int(martial),
            'threshold_after_08071238_delta_0x5a': int(threshold),
            'capped_subtract_helper_addr': GBA_BATTLE_CAPPED_SUBTRACT_HELPER_ADDR,
            'rng_roll': int(roll),
        }
    return {
        **base,
        'selected': True,
        'branch': 'final_self_retreat_0805c194_0805eca4',
        'tail_addrs': (GBA_BATTLE_RUN_AWAY_READINESS_CLEAR_TAIL_ADDR, GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR),
        'retreat_destination_predicate_0805caa8': dict(retreat_dest),
        'effective_martial_08006af4': int(martial),
        'threshold_after_08071238_delta_0x5a': int(threshold),
        'capped_subtract_helper_addr': GBA_BATTLE_CAPPED_SUBTRACT_HELPER_ADDR,
        'rng_roll': int(roll),
        'retreat_city_selection_required': False,
    }


def _try_battle_ai_run_away_0802646c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    pressure: Mapping[str, Any] | None = None,
    branch: str = '',
    ladder_addr: int = GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR,
    ladder_name: str = 'AUTO_SELF_PRESERVATION_PRECHECK',
    run_away_decision: Mapping[str, Any] | None = None,
) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0 or _troops(actor, actor_unit) <= 0:
        return False
    ax, ay = _unit_xy(actor, actor_unit)
    troops_before = _troops(actor, actor_unit)
    for obj in (actor, actor_unit):
        if obj is None:
            continue
        for attr, value in (
            ('battle_runtime_run_away_retreat', True),
            ('battle_runtime_retreated', True),
            ('battle_runtime_run_away_addr', GBA_BATTLE_AUTO_RUN_AWAY_ADDR),
            ('battle_runtime_run_away_round', int(round_no)),
        ):
            try:
                setattr(obj, attr, value)
            except Exception:
                pass
    if actor_unit is not None:
        for attr in ('runtime_readiness_byte', 'movement'):
            try:
                setattr(actor_unit, attr, 0)
            except Exception:
                pass
    try:
        actor.battle_runtime_b16 = 0
    except Exception:
        pass
    decision = dict(run_away_decision or {})
    tail_addrs = tuple(int(v) for v in tuple(decision.get('tail_addrs', ()) or ()))
    if not tail_addrs:
        tail_addrs = (
            GBA_BATTLE_RUN_AWAY_IMMEDIATE_NAVAL_TAIL_ADDR,
            GBA_BATTLE_RUN_AWAY_SHARED_DISPATCH_TAIL_ADDR,
            GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR,
            GBA_BATTLE_RUN_AWAY_READINESS_CLEAR_TAIL_ADDR,
            GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR,
        )
    retreat_city_apply = _battle_ai_apply_run_away_retreat_city_tail(
        state,
        battle,
        actor,
        actor_unit,
        decision,
    ) if decision else {'ok': False, 'applied': False, 'reason': 'no_run_away_decision'}
    detail = {
        'gba_strategy_ladder_addr': int(ladder_addr),
        'gba_strategy_ladder_name': str(ladder_name),
        'gba_strategy_function_addr': GBA_BATTLE_AUTO_RUN_AWAY_ADDR,
        'battle_ai_action': 'run_away',
        'self_preservation_branch': str(branch or decision.get('branch', 'run_away')),
        'run_away_branch': str(decision.get('branch', branch or 'run_away')),
        'actor_troops_before': int(troops_before),
        'actor_troops_after': _troops(actor, actor_unit),
        'battle_runtime_removed_from_active_units': True,
        'run_away_label_addr': 0x080D9790,
        'run_away_tail_addrs': tail_addrs,
    }
    if decision:
        detail['run_away_decision_0802646c'] = decision
        if bool(decision.get('retreat_city_selection_required', False)):
            detail['native_retreat_city_selection_materialized'] = bool(retreat_city_apply.get('applied', False))
        else:
            detail['native_retreat_city_selection_materialized'] = True
        detail['retreat_city_apply'] = dict(retreat_city_apply)
    if pressure is not None:
        detail['pressure'] = dict(pressure)
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=actor_id,
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='run_away',
        from_x=ax,
        from_y=ay,
        to_x=ax,
        to_y=ay,
        actor_troops_after=_troops(actor, actor_unit),
        detail=detail,
    ))
    return True


def _try_battle_ai_self_preservation_08022b60(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]]) -> bool:
    troops = max(0, _troops(actor, actor_unit))
    if troops <= 0 or troops > 0x0FA0:
        return False
    pressure = _battle_ai_nearby_enemy_pressure_08024acc(state, battle, actor, actor_unit, side)
    if pressure is None:
        return False
    limit = min(int(pressure.get('adjusted_pressure_sum', 0) or 0), 500)
    if limit <= 0 or troops >= limit:
        return False
    pressure_with_gate = {**dict(pressure), 'self_preservation_limit': int(limit), 'actor_troops': int(troops)}
    if _try_battle_ai_move_to_escape_08025f30(
        state,
        battle,
        actor,
        actor_unit,
        side,
        round_no,
        actions,
        pressure=pressure_with_gate,
    ):
        return True
    run_decision = _battle_ai_run_away_decision_0802646c(state, battle, actor, actor_unit, side)
    if not bool(run_decision.get('selected', False)):
        return False
    return _try_battle_ai_run_away_0802646c(
        state,
        battle,
        actor,
        actor_unit,
        side,
        round_no,
        actions,
        pressure=pressure_with_gate,
        branch='low_strength_no_escape_run_away',
        run_away_decision=run_decision,
    )


def _battle_ai_cell_bitmap_probe_0803e8ec(battle: Any, x: int, y: int) -> bool:
    if not gba_battle_route_valid_cell(int(x), int(y)):
        return False
    raw = getattr(battle, 'battle_cell_bitmap', b'') if battle is not None else b''
    if isinstance(raw, bytearray):
        raw = bytes(raw)
    if isinstance(raw, bytes):
        idx = int(y) * GBA_BATTLE_WIDTH + int(x)
        byte_i, bit_i = idx // 8, idx % 8
        return 0 <= byte_i < len(raw) and bool(raw[byte_i] & (1 << bit_i))
    return False


def _battle_ai_fire_cell_probe_0805c614(state: Any, battle: Any, x: int, y: int) -> bool:
    if not gba_battle_route_valid_cell(int(x), int(y)):
        return False
    try:
        cells = set(tuple(v) for v in getattr(battle, 'fire_cells', set()) or set())
    except Exception:
        cells = set()
    if (int(x), int(y)) in cells:
        return True
    raw = getattr(battle, 'fire_bitmap', b'') if battle is not None else b''
    if isinstance(raw, bytearray):
        raw = bytes(raw)
    if isinstance(raw, bytes):
        idx = int(y) * GBA_BATTLE_WIDTH + int(x)
        byte_i, bit_i = idx // 8, idx % 8
        return 0 <= byte_i < len(raw) and bool(raw[byte_i] & (1 << bit_i))
    return False


def _battle_ai_current_cell_effect_predicate_0805c614(state: Any, battle: Any, actor: Any, actor_unit: Any) -> dict[str, Any]:
    x, y = _unit_xy(actor, actor_unit)
    cell_bit = _battle_ai_cell_bitmap_probe_0803e8ec(battle, x, y)
    return {
        'predicate_addr': GBA_BATTLE_CURRENT_CELL_EFFECT_PREDICATE_ADDR,
        'xy_getter_addr': 0x0805A780,
        'cell_bitmap_probe_addr': 0x0803E8EC,
        'x': int(x),
        'y': int(y),
        'battle_cell_bit': bool(cell_bit),
        'allowed': bool(cell_bit),
    }


def _battle_ai_direction_row_080260cc(battle: Any) -> dict[str, Any]:
    atlas = tuple(tuple(int(v) for v in tuple(row or ())) for row in tuple(getattr(battle, 'direction_priority_atlas', ()) or ()))
    if len(atlas) < 7:
        return {
            'ok': False,
            'reason': 'direction_priority_atlas_missing',
            'selector_addr': GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR,
            'atlas_base': GBA_BATTLE_DIRECTION_ATLAS_BASE,
        }
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 4:
        raw_b = bytes(raw)
        wind_dir = int(raw_b[3]) & 0xFF
        wind_state = int(raw_b[4]) & 0xFF
        wind_source = 'gba_current_battle_work_raw'
    else:
        wind_dir = int(getattr(battle, 'wind_direction', 0) or 0)
        wind_state = int(getattr(battle, 'wind_state', 0) or 0)
        wind_source = 'BattleState.wind_direction_state'
    if int(wind_state) == 2:
        row_index = 0
        randomized = bool(dict(getattr(battle, 'last_direction_priority', {}) or {}).get('randomized', False))
    else:
        row_index = max(1, min(6, int(wind_dir) + 1))
        randomized = False
    return {
        'ok': True,
        'row_index': int(row_index),
        'row': tuple(int(v) for v in atlas[row_index][:6]),
        'wind_state': int(wind_state),
        'wind_direction': int(wind_dir),
        'wind_source': wind_source,
        'row0_randomized': bool(randomized),
        'selector_addr': GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR,
        'atlas_base': GBA_BATTLE_DIRECTION_ATLAS_BASE,
        'randomize_addr': GBA_BATTLE_DIRECTION_ATLAS_RANDOMIZE_ADDR,
    }


def _battle_ai_unit_type(actor: Any, actor_unit: Any) -> int:
    return int(getattr(actor_unit, 'unit_type', getattr(actor, 'battle_runtime_unit_type_code', 0)) or 0) & 0x0F


def _battle_ai_cavalry_gate_0805ba64(actor: Any, actor_unit: Any) -> bool:
    return _battle_ai_unit_type(actor, actor_unit) == GBA_BATTLE_UNIT_CAVALRY


def _battle_ai_special_terrain_gate_0805c6d0(battle: Any, actor: Any, actor_unit: Any) -> bool:
    if _battle_ai_special_terrain_global_gate_0803f000(battle) == 0:
        return False
    unit_type = _battle_ai_unit_type(actor, actor_unit)
    if unit_type in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT):
        return False
    if unit_type == GBA_BATTLE_UNIT_CAVALRY:
        return False
    return True


def _battle_ai_relocation_selector_080260cc(state: Any, battle: Any, actor: Any, actor_unit: Any) -> dict[str, Any]:
    low = _low_layer_for_battle(battle)
    ax, ay = _unit_xy(actor, actor_unit)
    row = _battle_ai_direction_row_080260cc(battle)
    candidates: list[dict[str, Any]] = []
    if not bool(row.get('ok', False)):
        return {**row, 'selected': False, 'return_value': 0xFF, 'candidates': ()}
    occupied = _occupied_cells(state, battle, excluding=int(getattr(actor, 'id', -1)))
    move_byte = max(0, int(getattr(actor, 'battle_runtime_b16', getattr(actor_unit, 'runtime_readiness_byte', 0)) or 0))
    for move_code in tuple(row.get('row', ()) or ()):
        code = int(move_code)
        rec: dict[str, Any] = {'move_code': code}
        proj = gba_battle_project_neighbor(low, ax, ay, code, mode=0)
        rec['project'] = dict(proj)
        if not bool(proj.get('ok', False)):
            rec['accepted'] = False
            rec['reason'] = str(proj.get('reason', 'project_rejected'))
            candidates.append(rec)
            continue
        nx, ny = int(proj.get('x', -1)), int(proj.get('y', -1))
        terrain = int(gba_battle_low_code_at(low, nx, ny)) & 0x0F
        rec.update({'x': nx, 'y': ny, 'terrain_lo': terrain})
        if _battle_ai_cell_bitmap_probe_0803e8ec(battle, nx, ny):
            rec['accepted'] = False
            rec['reason'] = '0x0803E8EC_cell_bit_set'
            candidates.append(rec)
            continue
        if (nx, ny) in occupied:
            rec['accepted'] = False
            rec['reason'] = '0x0803E028_occupied'
            candidates.append(rec)
            continue
        if terrain == 5 and not _battle_ai_cavalry_gate_0805ba64(actor, actor_unit):
            rec['accepted'] = False
            rec['reason'] = 'terrain_5_requires_0x0805BA64'
            candidates.append(rec)
            continue
        if terrain == 0x0F and not _battle_ai_special_terrain_gate_0805c6d0(battle, actor, actor_unit):
            rec['accepted'] = False
            rec['reason'] = 'terrain_0x0f_requires_0x0805C6D0'
            candidates.append(rec)
            continue
        route_score = int(gba_battle_terrain_cost_for_code(terrain))
        rec['route_score_0802e2a4'] = int(route_score)
        rec['current_move_byte'] = int(move_byte)
        if route_score > move_byte:
            rec['accepted'] = False
            rec['reason'] = 'route_score_gt_current_move_byte'
            candidates.append(rec)
            continue
        rec['accepted'] = True
        rec['reason'] = 'ok'
        candidates.append(rec)
        return {
            **row,
            'selected': True,
            'return_value': code,
            'target_x': nx,
            'target_y': ny,
            'move_code': code,
            'current_move_byte': int(move_byte),
            'candidates': tuple(dict(item) for item in candidates),
        }
    return {**row, 'selected': False, 'return_value': 0xFF, 'current_move_byte': int(move_byte), 'candidates': tuple(dict(item) for item in candidates)}


def _try_battle_ai_relocation_080260cc(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, effect_gate: Mapping[str, Any]) -> bool:
    selector = _battle_ai_relocation_selector_080260cc(state, battle, actor, actor_unit)
    if not bool(selector.get('selected', False)):
        return False
    actor_id = int(getattr(actor, 'id', -1))
    ax, ay = _unit_xy(actor, actor_unit)
    nx, ny = int(selector.get('target_x', -1)), int(selector.get('target_y', -1))
    _refresh_readiness(actor, actor_unit, minimum=max(9, int(selector.get('current_move_byte', 0) or 0)))
    move = gba_battle_execute_selected_move(
        state,
        actor_id,
        nx,
        ny,
        move_budget=max(9, int(selector.get('current_move_byte', 0) or 0)),
        allow_direct_move=True,
        post_step_contact_decision_0803090c={'confirm_result_080b0108': 1},
    )
    if not bool(move.get('ok', False)):
        return False
    detail = {
        'gba_strategy_ladder_addr': GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR,
        'gba_strategy_ladder_name': 'AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK',
        'gba_strategy_picker_addr': GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR,
        'gba_strategy_function_addr': GBA_BATTLE_AUTO_MOVE_EXECUTOR_ADDR,
        'battle_ai_action': 'relocation_080260cc',
        'effect_gate': dict(effect_gate),
        'selector': dict(selector),
        'move_result': dict(move),
    }
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=actor_id,
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='move',
        from_x=ax,
        from_y=ay,
        to_x=nx,
        to_y=ny,
        actor_troops_after=_troops(actor, actor_unit),
        detail=detail,
    ))
    return True


def _try_battle_ai_current_cell_effect_escape_08022e78(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]]) -> bool:
    """Root precheck sibling for current-cell fire/effect handling.

    The documented native entry first checks the selected unit's current-cell
    effect gate, then consumes through ``0x080311A4`` or the ``0x080260CC``
    relocation selector, and finally falls through to the modeled ``0x0802646C``
    ``RUN_AWAY`` wrapper when the side gate permits it.
    """
    effect_gate = _battle_ai_current_cell_effect_predicate_0805c614(state, battle, actor, actor_unit)
    if not bool(effect_gate.get('allowed', False)):
        return False
    if _try_battle_ai_actor_command(
        state, battle, actor, actor_unit, side, round_no, actions,
        action_key='fire_clear',
        command_runner=gba_battle_fire_clear_shell,
        ladder_addr=GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR,
        ladder_name='AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK',
        function_addr=GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
    ):
        return True
    if _try_battle_ai_relocation_080260cc(state, battle, actor, actor_unit, side, round_no, actions, effect_gate=effect_gate):
        return True
    if int(side) > 1:
        return False
    run_decision = _battle_ai_run_away_decision_0802646c(state, battle, actor, actor_unit, side)
    if not bool(run_decision.get('selected', False)):
        return False
    run_decision = {**dict(run_decision), 'effect_gate': dict(effect_gate)}
    return _try_battle_ai_run_away_0802646c(
        state,
        battle,
        actor,
        actor_unit,
        side,
        round_no,
        actions,
        branch=str(run_decision.get('branch', 'current_cell_effect_run_away')),
        ladder_addr=GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR,
        ladder_name='AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK',
        run_away_decision=run_decision,
    )


def _battle_ai_linked_member_officers(state: Any, root: Any) -> list[Any]:
    ids: list[int] = []
    rid = int(getattr(root, 'id', -1))
    if rid >= 0:
        ids.append(rid)
    for raw in list(getattr(root, 'linked_member_officer_ids', []) or []):
        try:
            oid = int(raw)
        except Exception:
            continue
        if oid >= 0 and oid not in ids:
            ids.append(oid)
    out: list[Any] = []
    for oid in ids:
        member = _get_officer(state, oid)
        if member is not None:
            out.append(member)
    return out


def _battle_ai_mole_owner_force_slot_08007110(member: Any) -> int:
    try:
        return int(getattr(member, 'gba_mole_owner_force_id', -1))
    except Exception:
        return -1


def _battle_ai_has_defection_mole_08008f24(member: Any) -> bool:
    return bool(int(getattr(member, 'item_flags', 0)) & GBA_BATTLE_DEFECTION_MOLE_FLAG)


def _battle_ai_has_defection_broken_08008f4c(member: Any) -> bool:
    if bool(int(getattr(member, 'item_flags', 0)) & GBA_BATTLE_DEFECTION_BROKEN_FLAG):
        return True
    return any(bool(getattr(member, name, False)) for name in (
        'battle_defection_promise_broken',
        'battle_negaeeri_promise_broken',
        'battle_broken_defection_promise',
        'gba_battle_defection_broken',
    ))


def _battle_ai_has_defection_promise_08031268(member: Any) -> bool:
    return any(bool(getattr(member, name, False)) for name in (
        'battle_defection_promised',
        'battle_negaeeri_promised',
        'battle_promise_defection',
        'gba_battle_defection_promise',
    ))


def _battle_ai_defection_hard_gate_08032020(state: Any, actor: Any, target_root: Any, target_unit: Any | None) -> dict[str, Any]:
    if actor is None or target_root is None:
        return {'ok': False, 'allowed': False, 'klass': 4, 'reason': 'actor_or_target_not_found', 'classifier_addr': GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR}
    if _troops(target_root, target_unit) <= 0:
        return {'ok': True, 'allowed': False, 'klass': 1, 'reason': 'target_root_has_no_troops', 'classifier_addr': GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR}
    force = _get_force(state, int(getattr(target_root, 'force_id', -1)))
    if force is not None and int(getattr(force, 'ruler_id', -2)) == int(getattr(target_root, 'id', -1)):
        return {'ok': True, 'allowed': False, 'klass': 2, 'reason': 'target_root_ruler_refuses_defection', 'classifier_addr': GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR}
    unit_type = int(getattr(target_unit, 'unit_type', getattr(target_root, 'battle_runtime_unit_type_code', 0)) or 0) & 0x0F
    if unit_type == 0x0F:
        return {'ok': True, 'allowed': False, 'klass': 3, 'reason': 'target_root_unit_type_0x0f', 'classifier_addr': GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR}
    if any(bool(getattr(target_root, name, False)) for name in (
        'battle_duel_guard', 'battle_runtime_c290_guard', 'battle_guard_c290',
        'battle_no_duel_guard', 'duel_refusal_guard',
    )):
        return {'ok': True, 'allowed': False, 'klass': 4, 'reason': 'target_root_guard_0x0805C290', 'classifier_addr': GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR}
    return {'ok': True, 'allowed': True, 'klass': 0, 'reason': 'target_gate_ok', 'classifier_addr': GBA_BATTLE_TARGETED_DEFECTION_HARD_GATE_ADDR}


def _battle_ai_special_terrain_global_gate_0803f000(battle: Any) -> int:
    return 1 if _battle_mode_flag(battle) == 0 else 0


def _battle_ai_direct_move_current_gate_0803efbc(battle: Any) -> int:
    if _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
        return 0
    terrain_class = int(getattr(battle, 'terrain_map_class', 0) or 0)
    return 1 if 0x16 <= terrain_class <= 0x1C else 0


def _battle_ai_gate_state_0803eea8(battle: Any) -> int:
    return max(0, int(getattr(battle, 'gate_state_0200f3ec11', 0) or 0)) & 0xFF


def _battle_ai_primary_active_officer_08040110(state: Any, battle: Any, side: int) -> int:
    mode = 0 if (int(side) & 1) == 0 else 3
    rows = _battle_ai_mode_ring_rows_0803fe9c(state, battle, mode, include_active_head_bit_clear=False)
    if not rows:
        return 0xFFFF
    return int(getattr(rows[0][0], 'id', -1)) & 0xFFFF


def _battle_ai_active_predicate_08009040(primary_officer_id: int) -> int:
    return 0 if int(primary_officer_id) == 0xFFFF else 1


def _battle_ai_side_aggregate_0802e014(state: Any, battle: Any, side: int, kind: int = 0) -> int:
    side_i = int(side) & 1
    total = 0
    for mode in range(6):
        if _battle_ai_side_from_mode_0803ff80(mode) != side_i:
            continue
        for off, unit in _battle_ai_mode_ring_rows_0803fe9c(state, battle, mode, include_active_head_bit_clear=False):
            total += max(0, _troops(off, unit))
    return max(0, total)


def _battle_ai_current_work_byte_0200f450(battle: Any, offset: int) -> int:
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and 0 <= int(offset) < len(raw):
        return int(bytes(raw)[int(offset)]) & 0xFF
    return 0


def _battle_ai_set_current_mode_byte_0200f450_2(battle: Any, mode: int) -> dict[str, Any]:
    mode_i = int(mode) & 0xFF
    before = int(getattr(battle, 'current_mode_byte', -1)) if battle is not None else -1
    raw_written = False
    if battle is not None:
        battle.current_mode_byte = int(mode_i)
        raw = getattr(battle, 'gba_current_battle_work_raw', b'')
        if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > GBA_BATTLE_CURRENT_WORK_MODE_OFFSET:
            work = bytearray(bytes(raw))
            work[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET] = int(mode_i)
            battle.gba_current_battle_work_raw = bytes(work)
            raw_written = True
    return {
        'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
        'offset': GBA_BATTLE_CURRENT_WORK_MODE_OFFSET,
        'before': int(before),
        'after': int(mode_i),
        'raw_mirror_written': bool(raw_written),
    }


def _battle_ai_current_mode_byte_0200f450_2(battle: Any) -> dict[str, Any]:
    mode = int(getattr(battle, 'current_mode_byte', -1)) if battle is not None else -1
    if 0 <= mode <= 5:
        return {
            'ok': True,
            'mode': int(mode),
            'source': 'BattleState.current_mode_byte',
            'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
            'offset': GBA_BATTLE_CURRENT_WORK_MODE_OFFSET,
        }
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > GBA_BATTLE_CURRENT_WORK_MODE_OFFSET:
        return {
            'ok': True,
            'mode': int(bytes(raw)[GBA_BATTLE_CURRENT_WORK_MODE_OFFSET]) & 0xFF,
            'source': 'gba_current_battle_work_raw',
            'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
            'offset': GBA_BATTLE_CURRENT_WORK_MODE_OFFSET,
        }
    return {
        'ok': False,
        'mode': -1,
        'source': 'unmaterialized',
        'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
        'offset': GBA_BATTLE_CURRENT_WORK_MODE_OFFSET,
    }


def _battle_ai_current_work_result_state_0200f450_6(battle: Any) -> dict[str, Any]:
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > 6:
        value = int(bytes(raw)[6]) & 0xFF
        return {
            'ok': True,
            'state_byte_6': int(value),
            'source': 'gba_current_battle_work_raw',
            'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
            'offset': 6,
        }
    summary = getattr(battle, 'gba_current_battle_work_summary', {}) if battle is not None else {}
    if isinstance(summary, Mapping):
        for key in ('state_byte_6', 'result_state', 'battle_state_6'):
            try:
                value = int(summary[key])
            except Exception:
                continue
            return {
                'ok': True,
                'state_byte_6': int(value) & 0xFF,
                'source': f'gba_current_battle_work_summary.{key}',
                'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
                'offset': 6,
            }
    return {
        'ok': False,
        'state_byte_6': 0xFF,
        'source': 'unmaterialized',
        'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
        'offset': 6,
    }


def _battle_result_exact_raw_work(
    battle: Any,
    attr: str,
    size: int,
    label: str,
) -> bytes:
    raw = getattr(battle, attr, b'') if battle is not None else b''
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != int(size):
        actual = len(raw) if isinstance(raw, (bytes, bytearray, memoryview)) else -1
        raise ValueError(
            f'0x0804AE20 requires exact {label} raw mirror: '
            f'expected 0x{int(size):X} bytes, got {actual}'
        )
    return bytes(raw)


def _battle_result_require_decoded_alias(
    battle: Any,
    attr: str,
    raw_value: int,
    label: str,
) -> None:
    try:
        decoded = int(getattr(battle, attr))
    except Exception as exc:
        raise ValueError(
            f'0x0804AE20 requires materialized decoded alias {attr} ({label})'
        ) from exc
    if decoded < 0:
        raise ValueError(
            f'0x0804AE20 requires materialized decoded alias {attr} ({label}), got {decoded}'
        )
    if (decoded & 0xFF) != (int(raw_value) & 0xFF):
        raise ValueError(
            f'0x0804AE20 {label} raw/decoded divergence: '
            f'{int(raw_value) & 0xFF} != {decoded & 0xFF}'
        )


def _battle_result_persist_0804ae20(battle: Any, trace: Mapping[str, Any]) -> dict[str, Any]:
    record = dict(trace)
    battle.last_battle_result_conversion_0804ae20 = record
    history = list(getattr(battle, 'battle_result_conversion_history', []) or [])
    history.append(record)
    battle.battle_result_conversion_history = history[-64:]
    return record


def gba_battle_result_conversion_0804ae20(
    state: Any,
    battle: Any | None = None,
) -> dict[str, Any]:
    """Execute the exact battle-result byte converter at ``0x0804AE20``.

    The converter is intentionally strict: both native work blocks and their
    decoded aliases must already be materialized and agree.  Only
    ``0x0200F450[5:7]`` may be written; it consumes no RNG and does not touch
    route work.
    """
    battle = battle if battle is not None else _battle(state)
    if battle is None:
        raise ValueError('0x0804AE20 requires a materialized BattleState')
    battle_raw_before = _battle_result_exact_raw_work(
        battle,
        'gba_current_battle_work_raw',
        GBA_BATTLE_CURRENT_WORK_SIZE,
        '0x0200F450 current-battle-work',
    )
    city_raw = _battle_result_exact_raw_work(
        battle,
        'gba_current_city_work_raw',
        GBA_BATTLE_CURRENT_CITY_WORK_SIZE,
        '0x0200F3EC current-city-work',
    )
    winner_before = int(battle_raw_before[GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET])
    state_before = int(battle_raw_before[GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET])
    ruler_bits = int(battle_raw_before[GBA_BATTLE_CURRENT_WORK_RULER_DEFEAT_OFFSET])
    mode_flag = int(city_raw[GBA_BATTLE_CURRENT_CITY_WORK_MODE_OFFSET])
    gate_state = int(city_raw[GBA_BATTLE_CURRENT_CITY_WORK_GATE_OFFSET])
    _battle_result_require_decoded_alias(
        battle,
        'battle_result_winner_side_0200f450_5',
        winner_before,
        'winner byte +5',
    )
    _battle_result_require_decoded_alias(
        battle,
        'battle_result_state_0200f450_6',
        state_before,
        'result-state byte +6',
    )
    _battle_result_require_decoded_alias(
        battle,
        'battle_ruler_defeat_bits_0200f450_8',
        ruler_bits,
        'ruler-defeat byte +8',
    )
    _battle_result_require_decoded_alias(
        battle,
        'gate_state_0200f3ec11',
        gate_state,
        'gate-state byte +0x11',
    )
    try:
        decoded_mode = int(getattr(battle, 'terrain_mode_flag'))
    except Exception as exc:
        raise ValueError(
            '0x0804AE20 requires materialized decoded alias terrain_mode_flag '
            '(battle-mode byte +0x10)'
        ) from exc
    if decoded_mode < 0:
        raise ValueError(
            '0x0804AE20 requires materialized decoded alias terrain_mode_flag '
            f'(battle-mode byte +0x10), got {decoded_mode}'
        )
    if (decoded_mode & 0xFF) != mode_flag:
        raise ValueError(
            f'0x0804AE20 battle-mode raw/decoded divergence: '
            f'{mode_flag} != {decoded_mode & 0xFF}'
        )

    seed_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    route_before = repr(getattr(battle, 'route_work_snapshot', {}))
    ruler_predicates: list[dict[str, Any]] = []
    ring_predicates: list[dict[str, Any]] = []
    terrain_gate: dict[str, Any] = {'called': False}
    gate_getter: dict[str, Any] = {'called': False}
    writes: list[dict[str, Any]] = []
    winner_after = int(winner_before)
    state_after = int(state_before)
    branch = ''
    return_value = 0

    def ruler_predicate(side: int) -> int:
        mask = 2 if int(side) != 0 else 1
        value = int(ruler_bits & mask)
        ruler_predicates.append({
            'wrapper_addr': GBA_BATTLE_RESULT_RULER_PREDICATE_ADDR,
            'getter_addr': GBA_BATTLE_RULER_DEFEAT_BITS_GETTER_ADDR,
            'side': int(side) & 1,
            'mask': int(mask),
            'ruler_defeat_bits_0200f450_8': int(ruler_bits),
            'return_value': int(value),
        })
        return value

    def nonempty_root_predicate(side: int) -> int:
        mode = 3 if int(side) != 0 else 0
        collector = _battle_ai_mode_ring_trace_08040834(
            state,
            battle,
            mode,
            include_active_head_bit_clear=False,
        )
        value = 1 if int(collector.get('count', 0)) != 0 else 0
        ring_predicates.append({
            'wrapper_addr': GBA_BATTLE_RESULT_RING_PREDICATE_ADDR,
            'collector_addr': GBA_BATTLE_MODE_ROOT_COLLECTOR_ADDR,
            'side': int(side) & 1,
            'mode': int(mode),
            'collector': dict(collector),
            'return_value': int(value),
            'meaning': 'side_local_linked_root_ring_nonempty',
        })
        return value

    if ruler_predicate(1) != 0:
        winner_after, state_after = 0, 0
        branch, return_value = 'side_1_ruler_defeated', 1
    elif ruler_predicate(0) != 0:
        winner_after, state_after = 1, 0
        branch, return_value = 'side_0_ruler_defeated', 1
    elif winner_before != 0xFF:
        branch, return_value = 'existing_result_preserved', 1
    elif nonempty_root_predicate(1) == 0:
        winner_after, state_after = 0, 1
        branch, return_value = 'side_1_linked_root_ring_empty', 1
    elif nonempty_root_predicate(0) == 0:
        winner_after, state_after = 1, 1
        branch, return_value = 'side_0_linked_root_ring_empty', 1
    else:
        terrain_return = 1 if mode_flag == 0 else 0
        terrain_gate = {
            'called': True,
            'predicate_addr': 0x0803F000,
            'current_city_work_addr': GBA_BATTLE_CURRENT_CITY_WORK_BASE_ADDR,
            'offset': GBA_BATTLE_CURRENT_CITY_WORK_MODE_OFFSET,
            'mode_flag': int(mode_flag),
            'return_value': int(terrain_return),
        }
        if terrain_return != 0:
            gate_getter = {
                'called': True,
                'getter_addr': 0x0803EEA8,
                'current_city_work_addr': GBA_BATTLE_CURRENT_CITY_WORK_BASE_ADDR,
                'offset': GBA_BATTLE_CURRENT_CITY_WORK_GATE_OFFSET,
                'return_value': int(gate_state),
            }
        if terrain_return != 0 and gate_state == 0:
            winner_after, state_after = 1, 4
            branch, return_value = 'gate_zero_decisive_selector', 1
        else:
            branch, return_value = 'no_result', 0

    battle_buf = bytearray(battle_raw_before)
    if winner_after != winner_before:
        battle_buf[GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET] = int(winner_after)
        writes.append({
            'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
            'offset': GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET,
            'before': int(winner_before),
            'after': int(winner_after),
        })
    if state_after != state_before:
        battle_buf[GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET] = int(state_after)
        writes.append({
            'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
            'offset': GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET,
            'before': int(state_before),
            'after': int(state_after),
        })
    battle_raw_after = bytes(battle_buf)
    battle.gba_current_battle_work_raw = battle_raw_after
    battle.battle_result_winner_side_0200f450_5 = int(winner_after)
    battle.battle_result_state_0200f450_6 = int(state_after)
    battle.battle_ruler_defeat_bits_0200f450_8 = int(ruler_bits)
    summary = dict(getattr(battle, 'gba_current_battle_work_summary', {}) or {})
    summary.update({
        'winner_side': int(winner_after),
        'state_byte_6': int(state_after),
        'ruler_defeat_bits': int(ruler_bits),
    })
    battle.gba_current_battle_work_summary = summary
    seed_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    route_after = repr(getattr(battle, 'route_work_snapshot', {}))
    changed_offsets = tuple(
        index
        for index, (before, after) in enumerate(zip(battle_raw_before, battle_raw_after))
        if before != after
    )
    trace = {
        'converter_addr': GBA_BATTLE_RESULT_CONVERSION_ADDR,
        'battle_work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
        'current_city_work_addr': GBA_BATTLE_CURRENT_CITY_WORK_BASE_ADDR,
        'winner_before': int(winner_before),
        'winner_after': int(winner_after),
        'state_before': int(state_before),
        'state_after': int(state_after),
        'ruler_defeat_bits': int(ruler_bits),
        'mode_flag': int(mode_flag),
        'gate_state': int(gate_state),
        'ruler_predicates_0804adb4': tuple(ruler_predicates),
        'side_nonempty_root_predicates_0804add8': tuple(ring_predicates),
        'terrain_mode_predicate_0803f000': dict(terrain_gate),
        'gate_state_getter_0803eea8': dict(gate_getter),
        'branch': str(branch),
        'writes': tuple(writes),
        'changed_battle_work_offsets': tuple(int(value) for value in changed_offsets),
        'current_city_work_writes': (),
        'runtime_a_writes': (),
        'runtime_b_writes': (),
        'route_work_writes': (),
        'route_work_unchanged': route_before == route_after,
        'rng_seed_before': seed_before,
        'rng_seed_after': seed_after,
        'rng_calls': 0,
        'return_value': int(return_value),
        'decisive_continuation_080506e4_pending': int(state_after) == 4,
    }
    return _battle_result_persist_0804ae20(battle, trace)


def _battle_ai_current_battle_city_id_0200f450_7(battle: Any) -> dict[str, Any]:
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)) and len(raw) > GBA_BATTLE_CURRENT_WORK_CITY_OFFSET:
        value = int(bytes(raw)[GBA_BATTLE_CURRENT_WORK_CITY_OFFSET]) & 0xFF
        return {
            'ok': value != 0xFF,
            'city_id': value if value != 0xFF else -1,
            'source': 'gba_current_battle_work_raw',
            'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
            'offset': GBA_BATTLE_CURRENT_WORK_CITY_OFFSET,
        }
    cid = int(getattr(battle, 'current_battle_city_id', -1)) if battle is not None else -1
    return {
        'ok': cid >= 0,
        'city_id': cid if cid >= 0 else -1,
        'source': 'BattleState.current_battle_city_id' if cid >= 0 else 'unmaterialized',
        'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
        'offset': GBA_BATTLE_CURRENT_WORK_CITY_OFFSET,
    }


def _battle_ai_current_city_soldiers_080a8724(state: Any, battle: Any) -> int:
    city = _current_battle_city(state, battle)
    if city is None:
        return 0
    return max(0, int(getattr(city, 'draft_pool', 0) or 0))


def _battle_ai_city_owner_force_080a8960(city: Any) -> int:
    if city is None:
        return 0xFF
    try:
        owner = int(getattr(city, 'force_id', -1))
    except Exception:
        owner = -1
    return 0xFF if owner < 0 else (owner & 0xFF)


def _battle_ai_officer_owner_force_08006f48(officer: Any) -> int:
    if officer is None:
        return 0xFF
    try:
        owner = int(getattr(officer, 'force_id', -1))
    except Exception:
        owner = -1
    return 0xFF if owner < 0 else (owner & 0xFF)


def _battle_ai_effective_martial_08006af4(officer: Any) -> int:
    if officer is None:
        return 0
    try:
        return max(0, int(getattr(officer, 'effective_martial')))
    except Exception:
        return max(0, int(getattr(officer, 'martial', 0) or 0))


def _battle_ai_effective_intelligence_08006bac(officer: Any) -> int:
    if officer is None:
        return 0
    try:
        return max(0, int(getattr(officer, 'effective_intelligence')))
    except Exception:
        return max(0, int(getattr(officer, 'intelligence', 0) or 0))


def _battle_u8(value: int) -> int:
    return int(value) & 0xFF


def _battle_u16(value: int) -> int:
    return int(value) & 0xFFFF


def _battle_mul_div_floor_0807104c(a: int, b: int, c: int) -> int:
    c_i = int(c)
    if c_i == 0:
        return 0xFFFF
    return _battle_u16((int(a) * int(b)) // c_i)


def _battle_capped_halfword_subtract_08071194(value: int, amount: int) -> int:
    value_i = _battle_u16(value)
    amount_i = _battle_u16(amount)
    return _battle_u16(value_i - min(value_i, amount_i))


def _battle_min_0806ac84(a: int, b: int) -> int:
    return min(_battle_u16(a), _battle_u16(b))


def _battle_max_0806acb8(a: int, b: int) -> int:
    return max(_battle_u16(a), _battle_u16(b))


def _battle_ai_runtime_b14_0805aee8(officer: Any, unit: Any | None = None) -> int:
    for obj, attrs in (
        (officer, ('battle_runtime_b14',)),
        (unit, ('battle_runtime_b14', 'morale')),
        (officer, ('morale',)),
    ):
        if obj is None:
            continue
        for attr in attrs:
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value >= 0:
                return _battle_u8(value)
    return 0


def _battle_ai_runtime_b15_0805af48(officer: Any, unit: Any | None = None) -> int:
    for obj, attrs in (
        (officer, ('battle_runtime_b15',)),
        (unit, ('battle_runtime_b15', 'training')),
        (officer, ('training',)),
    ):
        if obj is None:
            continue
        for attr in attrs:
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value >= 0:
                return _battle_u8(value)
    return 0


def _battle_ai_linked_next_0805ab40(officer: Any, unit: Any | None = None) -> int:
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            value = int(getattr(obj, 'linked_next_officer_id'))
        except Exception:
            continue
        return value if value >= 0 else 0xFFFF
    return 0xFFFF


def _battle_ai_linked_root_0805a6b8(state: Any, officer: Any, unit: Any | None = None) -> tuple[Any | None, Any | None, int]:
    root_id = int(getattr(officer, 'id', -1)) if officer is not None else -1
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            raw = int(getattr(obj, 'linked_root_officer_id'))
        except Exception:
            continue
        if raw >= 0:
            root_id = raw
            break
    root = _get_officer(state, root_id) if root_id >= 0 else None
    root_unit = _find_unit(getattr(state, 'battle', None), root_id) if root is not None else None
    return root, root_unit, root_id


def _battle_ai_runtime_flag_bit_1a(officer: Any, unit: Any | None, bit: int) -> bool:
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            flags = int(getattr(obj, 'battle_runtime_flags1a'))
        except Exception:
            continue
        if flags >= 0:
            return (flags & int(bit)) != 0
    return False


def _battle_ai_head_active_0805bea8(officer: Any, unit: Any | None = None) -> bool:
    return _battle_ai_runtime_flag_bit_1a(officer, unit, 0x20)


def _battle_ai_supply_carry_0805c0dc(officer: Any, unit: Any | None = None) -> bool:
    return _battle_ai_runtime_flag_bit_1a(officer, unit, 0x40)


def _battle_ai_force_human_flag_080615d0(
    state: Any,
    force_id: int,
    *,
    human_force_flags_0201351d: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Read the exact per-force human flag used by ``0x080615D0``.

    The native helper returns zero for force ``0xFF``.  Every other force reads
    one byte at ``0x02013500 + 0x1D + force``.  An explicit byte sequence may
    be supplied by a probe; otherwise the full global raw mirror is required.
    ``active_force_id`` is deliberately not used as a substitute.
    """
    fid = int(force_id)
    if not 0 <= fid <= 0xFF:
        raise ValueError(f'0x080615D0 force id must be u8, got {force_id!r}')
    if fid == 0xFF:
        return {
            'getter_addr': GBA_BATTLE_FORCE_HUMAN_FLAG_GETTER_ADDR,
            'force_id': 0xFF,
            'raw_value': 0,
            'value': False,
            'source': 'force_0xff_early_return',
            'read_addr': None,
        }

    if human_force_flags_0201351d is None:
        raw = getattr(state, 'gba_global_02013500_raw', b'') if state is not None else b''
        if isinstance(raw, memoryview):
            raw = raw.tobytes()
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        if not isinstance(raw, bytes):
            raise ValueError('0x080615D0 requires the 0x02013500 raw global mirror')
        offset = 0x1D + fid
        if len(raw) <= offset:
            raise ValueError(
                f'0x080615D0 raw global mirror is too short for force {fid}: {len(raw)}'
            )
        raw_value = int(raw[offset])
        source = 'state.gba_global_02013500_raw'
    else:
        flags = tuple(int(value) for value in human_force_flags_0201351d)
        if fid >= len(flags):
            raise ValueError(
                f'0x080615D0 explicit 0x0201351D flags omit force {fid}: {len(flags)} bytes'
            )
        if any(value < 0 or value > 0xFF for value in flags):
            raise ValueError('0x080615D0 explicit 0x0201351D flags must contain u8 values')
        raw_value = int(flags[fid])
        source = 'explicit_human_force_flags_0201351d'
    return {
        'getter_addr': GBA_BATTLE_FORCE_HUMAN_FLAG_GETTER_ADDR,
        'force_id': int(fid),
        'raw_value': int(raw_value),
        'value': bool(raw_value != 0),
        'source': str(source),
        'read_addr': int(GBA_BATTLE_HUMAN_FORCE_FLAGS_ADDR + fid),
    }


def _battle_ai_current_officer_gate_0805c5dc(
    state: Any,
    battle: Any,
    officer: Any,
    *,
    human_force_flags_0201351d: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Exact ``officer != 0xFFFF && 0x08009070(officer)`` gate."""
    officer_id = int(getattr(officer, 'id', 0xFFFF)) if officer is not None else 0xFFFF
    if officer is None or officer_id == 0xFFFF:
        return {
            'gate_addr': GBA_BATTLE_CURRENT_OFFICER_GATE_ADDR,
            'owner_human_predicate_addr': GBA_BATTLE_OWNER_HUMAN_PREDICATE_ADDR,
            'officer_id': 0xFFFF,
            'officer_force_id': 0xFF,
            'force_human_flag_080615d0': {},
            'value': False,
            'source': 'officer_0xffff_early_return',
        }
    force_id = _battle_ai_officer_owner_force_08006f48(officer)
    force_flag = _battle_ai_force_human_flag_080615d0(
        state,
        force_id,
        human_force_flags_0201351d=human_force_flags_0201351d,
    )
    return {
        'gate_addr': GBA_BATTLE_CURRENT_OFFICER_GATE_ADDR,
        'owner_human_predicate_addr': GBA_BATTLE_OWNER_HUMAN_PREDICATE_ADDR,
        'officer_owner_getter_addr': GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR,
        'officer_id': int(officer_id) & 0xFFFF,
        'officer_force_id': int(force_id),
        'force_human_flag_080615d0': dict(force_flag),
        'value': bool(force_flag['value']),
        'source': '0x08006f48_then_0x080615d0',
    }


def _battle_ai_linked_root_delegated_0805be20(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
) -> dict[str, Any]:
    """Test linked-root runtime-B ``+0x1A bit 0x10`` exactly."""
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'0x0805BE20 requires linked-root officer {int(root_id)}')
    flags = int(getattr(root, 'battle_runtime_flags1a', -1))
    if flags < 0 or flags > 0xFFFF:
        raise ValueError(
            f'0x0805BE20 requires materialized root runtime-B +0x1A for officer {int(root_id)}'
        )
    return {
        'getter_addr': GBA_BATTLE_DELEGATED_BIT_GETTER_ADDR,
        'linked_root_getter_addr': 0x0805A6B8,
        'runtime_b_record_getter_addr': 0x0805A68C,
        'officer_id': int(getattr(officer, 'id', 0xFFFF)) if officer is not None else 0xFFFF,
        'root_officer_id': int(root_id),
        'root_battle_unit_id': int(getattr(root_unit, 'id', -1)) if root_unit is not None else -1,
        'flags1a_u16': int(flags),
        'mask': 0x10,
        'value': bool(flags & 0x10),
    }


def _battle_ai_patch_delegate_runtime_b_raw_mirrors(
    state: Any,
    root: Any,
    root_id: int,
    before_flags: int,
    after_flags: int,
) -> dict[str, Any]:
    """Patch only runtime-B ``+0x1A`` in materialized raw mirrors."""
    record_before_value: int | None = None
    record_patched = False
    record_raw = getattr(root, 'gba_runtime_b_raw_record', b'')
    if isinstance(record_raw, memoryview):
        record_raw = record_raw.tobytes()
    elif isinstance(record_raw, bytearray):
        record_raw = bytes(record_raw)
    if record_raw:
        if not isinstance(record_raw, bytes) or len(record_raw) < 0x1C:
            raise ValueError(
                f'0x0805BE58 root runtime-B raw record must be at least 0x1C bytes, got '
                f'{len(record_raw) if hasattr(record_raw, "__len__") else "non-bytes"}'
            )
        record_buf = bytearray(record_raw)
        record_before_value = int.from_bytes(record_buf[0x1A:0x1C], 'little')
        record_buf[0x1A:0x1C] = int(after_flags).to_bytes(2, 'little')
        root.gba_runtime_b_raw_record = bytes(record_buf)
        record_patched = True

    table_before_value: int | None = None
    table_patched = False
    table_raw = getattr(state, 'gba_officer_runtime_b_table_raw', b'') if state is not None else b''
    if isinstance(table_raw, memoryview):
        table_raw = table_raw.tobytes()
    elif isinstance(table_raw, bytearray):
        table_raw = bytes(table_raw)
    if table_raw:
        if not isinstance(table_raw, bytes):
            raise ValueError('0x0805BE58 runtime-B table mirror must be bytes')
        if not 1 <= int(root_id) <= 400:
            raise ValueError(
                f'0x0805BE58 cannot address root officer {int(root_id)} in the 1..400 runtime-B table'
            )
        record_start = (int(root_id) - 1) * 0x1C
        write_start = record_start + 0x1A
        if len(table_raw) < write_start + 2:
            raise ValueError(
                f'0x0805BE58 runtime-B table mirror is too short for officer {int(root_id)}: '
                f'{len(table_raw)}'
            )
        table_buf = bytearray(table_raw)
        table_before_value = int.from_bytes(table_buf[write_start:write_start + 2], 'little')
        table_buf[write_start:write_start + 2] = int(after_flags).to_bytes(2, 'little')
        state.gba_officer_runtime_b_table_raw = bytes(table_buf)
        table_patched = True

    return {
        'root_officer_id': int(root_id),
        'offset': 0x1A,
        'before_flags1a': int(before_flags),
        'after_flags1a': int(after_flags),
        'officer_record_present': bool(record_raw),
        'officer_record_before_flags1a': record_before_value,
        'officer_record_patched': bool(record_patched),
        'state_table_present': bool(table_raw),
        'state_table_before_flags1a': table_before_value,
        'state_table_patched': bool(table_patched),
    }


def _battle_ai_set_linked_root_delegated_0805be58(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
    onoff: int,
) -> dict[str, Any]:
    """Set/clear linked-root runtime-B ``+0x1A bit 0x10`` like the ROM."""
    onoff_i = int(onoff)
    if not 0 <= onoff_i <= 0xFFFF:
        raise ValueError(f'0x0805BE58 onoff must be u16, got {onoff!r}')
    before = _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)
    root_id = int(before['root_officer_id'])
    root = _get_officer(state, root_id)
    root_unit = _battle_ai_live_unit_by_officer_id(battle, root_id)
    if root is None:
        raise ValueError(f'0x0805BE58 requires linked-root officer {root_id}')
    before_flags = int(before['flags1a_u16'])
    after_flags = (
        (before_flags | 0x10)
        if onoff_i != 0
        else (before_flags & ~0x10)
    ) & 0xFFFF
    root.battle_runtime_flags1a = int(after_flags)
    if root_unit is not None:
        root_unit.battle_runtime_flags1a = int(after_flags)
    raw_sync = _battle_ai_patch_delegate_runtime_b_raw_mirrors(
        state,
        root,
        root_id,
        before_flags,
        after_flags,
    )
    return {
        'setter_addr': GBA_BATTLE_DELEGATED_BIT_SETTER_ADDR,
        'linked_root_getter_addr': 0x0805A6B8,
        'bit_setter_addr': 0x0805B95C if onoff_i != 0 else 0x0805B99C,
        'officer_id': int(getattr(officer, 'id', 0xFFFF)) if officer is not None else 0xFFFF,
        'root_officer_id': int(root_id),
        'onoff_u16': int(onoff_i),
        'before_flags1a': int(before_flags),
        'after_flags1a': int(after_flags),
        'before_value': bool(before_flags & 0x10),
        'after_value': bool(after_flags & 0x10),
        'raw_mirror_write': dict(raw_sync),
    }


def _battle_ai_set_linked_root_action_ended_0805c10c(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
    onoff: int,
) -> dict[str, Any]:
    """Set/clear linked-root runtime-B ``+0x1A bit 0x80``."""
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'0x0805C10C requires linked-root officer {int(root_id)}')
    before = int(getattr(root, 'battle_runtime_flags1a', -1))
    if not 0 <= before <= 0xFFFF:
        raise ValueError(f'0x0805C10C requires materialized root runtime-B +0x1A for officer {int(root_id)}')
    after = ((before | 0x80) if int(onoff) != 0 else (before & ~0x80)) & 0xFFFF
    root.battle_runtime_flags1a = int(after)
    if root_unit is not None:
        root_unit.battle_runtime_flags1a = int(after)
    raw_sync = _battle_ai_patch_runtime_b_raw_field(
        state,
        root,
        int(root_id),
        offset=0x1A,
        size=2,
        value=after,
        label='0x0805C10C',
    )
    return {
        'setter_addr': 0x0805C10C,
        'linked_root_getter_addr': 0x0805A6B8,
        'bit_setter_addr': 0x0805B95C if int(onoff) != 0 else 0x0805B99C,
        'root_officer_id': int(root_id),
        'mask': 0x80,
        'onoff_u16': int(onoff) & 0xFFFF,
        'before_flags1a': int(before),
        'after_flags1a': int(after),
        'raw_mirror_write': dict(raw_sync),
    }


def _battle_ai_consume_linked_root_readiness_0805c194(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
    amount: int,
) -> dict[str, Any]:
    """Apply capped readiness subtraction and the action-ended bit tail."""
    amount_i = int(amount)
    if not 0 <= amount_i <= 0xFFFF:
        raise ValueError(f'0x0805C194 amount must be u16, got {amount!r}')
    before = _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit)
    after = _battle_capped_halfword_subtract_08071194(before, amount_i) & 0xFF
    readiness_write = _battle_ai_set_linked_root_readiness_0805b070(
        state,
        battle,
        officer,
        unit,
        after,
    )
    action_ended_write = _battle_ai_set_linked_root_action_ended_0805c10c(
        state,
        battle,
        officer,
        unit,
        1,
    )
    return {
        'apply_addr': 0x0805C194,
        'readiness_getter_addr': 0x0805B044,
        'capped_subtract_addr': 0x08071194,
        'readiness_setter_addr': 0x0805B070,
        'action_ended_setter_addr': 0x0805C10C,
        'officer_id': int(getattr(officer, 'id', 0xFFFF)) if officer is not None else 0xFFFF,
        'before': int(before),
        'amount_u16': int(amount_i),
        'after': int(after),
        'readiness_write': dict(readiness_write),
        'action_ended_write': dict(action_ended_write),
        'return_value': int(after),
    }


def _battle_ai_all_delegated_0804c534(state: Any, battle: Any, mode: int) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    all_delegated = True
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        int(mode),
        include_active_head_bit_clear=True,
    ):
        delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)
        rows.append(dict(delegated))
        if not bool(delegated['value']):
            all_delegated = False
            break
    return {
        'predicate_addr': GBA_BATTLE_ALL_DELEGATED_PREDICATE_ADDR,
        'mode': int(mode) & 0xFFFF,
        'scan_rows': tuple(rows),
        'value': bool(all_delegated),
        'empty_ring_returns_one': not rows,
    }


def _battle_ai_required_u16(value: int | None, label: str) -> int:
    if value is None:
        raise ValueError(f'{label} requires an explicit u16 value')
    result = int(value)
    if not 0 <= result <= 0xFFFF:
        raise ValueError(f'{label} must be u16, got {value!r}')
    return result


def gba_battle_current_mode_no_eligible_08040340(
    state: Any,
    battle: Any,
    mode: int,
    scan_mode: int,
) -> dict[str, Any]:
    """Evaluate the exact current-mode eligible-unit scan."""
    mode_i = int(mode)
    scan_mode_i = int(scan_mode)
    if not 0 <= mode_i <= 0xFF:
        raise ValueError(f'0x08040340 mode must be u8, got {mode!r}')
    if not 0 <= scan_mode_i <= 0xFF:
        raise ValueError(f'0x08040340 scan_mode must be u8, got {scan_mode!r}')
    rows: list[dict[str, Any]] = []
    eligible_officer_id = 0xFFFF
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        mode_i,
        include_active_head_bit_clear=True,
    ):
        officer_id = int(getattr(officer, 'id', 0xFFFF)) & 0xFFFF
        next_id = int(_battle_ai_mode_next_0805a890(officer, unit)) & 0xFFFF
        active_head = _battle_ai_linked_root_active_head_0805bd98(state, officer, unit)
        readiness: int | None = None
        status: int | None = None
        delegated: dict[str, Any] = {}
        accepted = False
        if active_head:
            readiness = _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit)
        if readiness is not None and readiness != 0:
            status = _battle_ai_linked_root_status_flags(state, battle, officer, unit)
            accepted = bool((status & 0x0800) == 0 and (status & 0x2000) == 0)
        if accepted:
            if scan_mode_i == 1:
                pass
            elif scan_mode_i == 0:
                delegated = _battle_ai_linked_root_delegated_0805be20(
                    state,
                    battle,
                    officer,
                    unit,
                )
                accepted = not bool(delegated['value'])
            else:
                accepted = False
        row = {
            'officer_id': int(officer_id),
            'next_officer_id_0805a890': int(next_id),
            'linked_root_active_head_0805bd98': bool(active_head),
            'readiness_0805b044': None if readiness is None else int(readiness),
            'status_flags1a_u16': None if status is None else int(status),
            'status_0805c290_bit_0x0800': None if status is None else bool(status & 0x0800),
            'status_0805c3f0_bit_0x2000': None if status is None else bool(status & 0x2000),
            'delegated_0805be20': dict(delegated),
            'eligible': bool(accepted),
        }
        rows.append(row)
        if accepted:
            eligible_officer_id = int(officer_id)
            break
    return {
        'predicate_addr': GBA_BATTLE_CURRENT_MODE_NO_ELIGIBLE_PREDICATE_ADDR,
        'mode_head_getter_addr': GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR,
        'mode_next_getter_addr': GBA_BATTLE_MODE_RING_NEXT_GETTER_ADDR,
        'linked_root_active_head_test_addr': GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR,
        'readiness_zero_predicate_addr': 0x0805C1F0,
        'status_0800_predicate_addr': 0x0805C290,
        'status_2000_predicate_addr': 0x0805C3F0,
        'delegated_predicate_addr': GBA_BATTLE_DELEGATED_BIT_GETTER_ADDR,
        'mode_u8': int(mode_i),
        'scan_mode_u8': int(scan_mode_i),
        'scan_rows': tuple(rows),
        'eligible_officer_id': int(eligible_officer_id),
        'return_value': 0 if eligible_officer_id != 0xFFFF else 1,
        'no_eligible_unit': eligible_officer_id == 0xFFFF,
    }


def gba_battle_validate_activate_selected_unit_0804c088(
    state: Any,
    battle: Any,
    officer_id: int,
) -> dict[str, Any]:
    """Validate one player-selected unit and apply only confirmed writes."""
    officer_id_i = int(officer_id)
    if not 0 <= officer_id_i <= 0xFFFF:
        raise ValueError(f'0x0804C088 officer id must be u16, got {officer_id!r}')
    officer = _get_officer(state, officer_id_i)
    unit = _battle_ai_live_unit_by_officer_id(battle, officer_id_i)
    if officer is None or unit is None:
        raise ValueError(f'0x0804C088 requires a materialized battle officer/unit: {officer_id_i}')
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    if not bool(mode_info.get('ok', False)):
        raise ValueError('0x0804C088 requires materialized 0x0200F450+2 current mode')
    mode_i = int(mode_info['mode'])
    battle_class = _battle_ai_battle_class_0805bc24(officer, unit)
    readiness = _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit)
    trace: dict[str, Any] = {
        'validator_addr': GBA_BATTLE_SELECTED_UNIT_ACTIVATE_ADDR,
        'officer_id': int(officer_id_i),
        'mode_0200f450_2': dict(mode_info),
        'battle_class_0805bc24': int(battle_class),
        'mode_match_0805c558': bool(battle_class == mode_i),
        'readiness_0805b044': int(readiness),
        'readiness_zero_0805c1f0': bool(readiness == 0),
        'delegated_0805be20': {},
        'linked_root_status_flags1a_u16': 0,
        'current_cell_effect_0805c614': {},
        'message_event': {},
        'readiness_consume_0805c194': {},
        'selected_officer_write': {},
        'native_message_presenter_excluded': True,
    }
    if battle_class != mode_i:
        trace['reason'] = '0x0805c558_battle_class_mode_mismatch'
        trace['return_value'] = 0
        return trace
    if readiness == 0:
        trace['reason'] = '0x0805c1f0_linked_root_readiness_zero'
        trace['return_value'] = 0
        return trace
    delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)
    trace['delegated_0805be20'] = dict(delegated)
    if bool(delegated['value']):
        trace['reason'] = '0x0805be20_delegated_message_and_reject'
        trace['message_event'] = {
            'presenter_addr': 0x080B1540,
            'text_addr': 0x080DF3AC,
            'x': 0x14,
            'y': 0x15,
        }
        trace['return_value'] = 0
        return trace
    status = _battle_ai_linked_root_status_flags(state, battle, officer, unit)
    trace['linked_root_status_flags1a_u16'] = int(status)
    if status & (0x0800 | 0x2000):
        table_index = 0 if status & 0x0800 else 1
        reason_code = int(GBA_BATTLE_STATUS_REASON_TABLE[table_index])
        trace['reason'] = '0x0805c290_or_0x0805c3f0_message_consume_and_reject'
        trace['message_event'] = {
            'reason_table_addr': GBA_BATTLE_STATUS_REASON_TABLE_ADDR,
            'reason_table_index': int(table_index),
            'reason_code_u16': int(reason_code),
            'message_builder_addr': 0x0807738C,
            'presenter_addr': 0x080B01C0,
            'presenter_officer_id': int(officer_id_i),
        }
        trace['readiness_consume_0805c194'] = _battle_ai_consume_linked_root_readiness_0805c194(
            state,
            battle,
            officer,
            unit,
            readiness,
        )
        trace['return_value'] = 0
        return trace
    cell_effect = _battle_ai_current_cell_effect_predicate_0805c614(
        state,
        battle,
        officer,
        unit,
    )
    trace['current_cell_effect_0805c614'] = dict(cell_effect)
    if bool(cell_effect['allowed']):
        head_active = _battle_ai_head_active_0805bea8(officer, unit)
        table_index = 0 if head_active else 1
        reason_code = int(GBA_BATTLE_CELL_EFFECT_REASON_TABLE[table_index])
        trace['message_event'] = {
            'reason_table_addr': GBA_BATTLE_CELL_EFFECT_REASON_TABLE_ADDR,
            'reason_table_index': int(table_index),
            'reason_code_u16': int(reason_code),
            'head_active_0805bea8': bool(head_active),
            'message_builder_addr': 0x080773B4,
            'presenter_addr': 0x080B01C0,
            'presenter_officer_id': int(officer_id_i),
        }
    before_selected = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    battle.current_selected_officer_id = int(officer_id_i)
    trace['selected_officer_write'] = {
        'addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
        'before': int(before_selected),
        'after': int(officer_id_i),
    }
    trace['reason'] = 'accepted_with_cell_effect_message' if bool(cell_effect['allowed']) else 'accepted'
    trace['return_value'] = 1
    return trace


def gba_battle_end_all_commands_0804af68(
    state: Any,
    battle: Any,
    *,
    confirm_result_080b0108: int | None,
) -> dict[str, Any]:
    """Apply the confirmed end-all-commands current-mode tail."""
    confirm = _battle_ai_required_u16(
        confirm_result_080b0108,
        '0x0804AF68 0x080B0108 confirmation return',
    )
    trace: dict[str, Any] = {
        'apply_addr': GBA_BATTLE_END_ALL_COMMANDS_ADDR,
        'confirm_addr': GBA_BATTLE_END_ALL_CONFIRM_ADDR,
        'confirm_result_u16': int(confirm),
        'accepted': bool(confirm != 0),
        'scan_rows': (),
        'active_summary_rebuild': {},
        'native_prompt_presenter_excluded': True,
    }
    if confirm == 0:
        trace['return_value'] = 0
        trace['reason'] = 'confirmation_rejected'
        return trace
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    if not bool(mode_info.get('ok', False)):
        raise ValueError('0x0804AF68 requires materialized 0x0200F450+2 current mode')
    mode_i = int(mode_info['mode'])
    scans: list[dict[str, Any]] = []
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        mode_i,
        include_active_head_bit_clear=True,
    ):
        delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)
        row: dict[str, Any] = {
            'officer_id': int(getattr(officer, 'id', 0xFFFF)) & 0xFFFF,
            'next_officer_id_0805a890': int(_battle_ai_mode_next_0805a890(officer, unit)) & 0xFFFF,
            'delegated_0805be20': dict(delegated),
            'readiness_write_0805b070': {},
            'active_clear_080bb714': {},
        }
        if not bool(delegated['value']):
            row['readiness_write_0805b070'] = _battle_ai_set_linked_root_readiness_0805b070(
                state,
                battle,
                officer,
                unit,
                0,
            )
            active_write = gba_battle_apply_init_entry_active_write(
                state,
                battle,
                int(getattr(officer, 'id', 0xFFFF)),
                active=False,
            )
            row['active_clear_080bb714'] = _battle_ai_compact_init_work_trace(active_write)
        scans.append(row)
    summary = gba_battle_apply_init_active_summary_rebuild(state, battle)
    trace['mode_0200f450_2'] = dict(mode_info)
    trace['scan_rows'] = tuple(scans)
    trace['active_summary_rebuild'] = _battle_ai_compact_init_work_trace(summary)
    trace['reason'] = 'confirmation_accepted_current_mode_non_delegated_units_cleared'
    trace['return_value'] = 1
    return trace


def gba_battle_clear_selected_unit_overlay_0804bc0c(battle: Any) -> dict[str, Any]:
    """Clear the paired ``0x0200FB0C/+0x0E`` selected-unit overlay latches."""
    if battle is None:
        raise ValueError('0x0804BC0C requires a materialized BattleState')
    before_a = int(getattr(battle, 'selected_unit_overlay_latch_0200fb0c', -1))
    before_b = int(getattr(battle, 'selected_unit_overlay_latch_0200fb0e', -1))
    if not 0 <= before_a <= 0xFFFF or not 0 <= before_b <= 0xFFFF:
        raise ValueError('0x0804BC0C requires materialized u16 overlay latches')
    presenter_called = bool(before_a != 0 or before_b != 0)
    if presenter_called:
        battle.selected_unit_overlay_latch_0200fb0c = 0
        battle.selected_unit_overlay_latch_0200fb0e = 0
    return {
        'clear_addr': GBA_BATTLE_SELECTED_OVERLAY_CLEAR_ADDR,
        'overlay_presenter_clear_addr': 0x080BDFCC,
        'overlay_object_addr': GBA_BATTLE_CURSOR_OBJECT_ADDR,
        'latch_a_addr': GBA_BATTLE_SELECTED_OVERLAY_LATCH_A_ADDR,
        'latch_b_addr': GBA_BATTLE_SELECTED_OVERLAY_LATCH_B_ADDR,
        'before': (int(before_a), int(before_b)),
        'after': (
            int(getattr(battle, 'selected_unit_overlay_latch_0200fb0c')),
            int(getattr(battle, 'selected_unit_overlay_latch_0200fb0e')),
        ),
        'presenter_called': bool(presenter_called),
        'early_return_both_zero': not presenter_called,
    }


def _battle_ai_linked_root_action_ended_0805c15c(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
) -> dict[str, Any]:
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'0x0805C15C requires linked-root officer {int(root_id)}')
    root_flags = int(getattr(root, 'battle_runtime_flags1a', -1))
    if not 0 <= root_flags <= 0xFFFF:
        raise ValueError(f'0x0805C15C requires linked-root +0x1A for officer {int(root_id)}')
    unit_flags: int | None = None
    if root_unit is not None:
        unit_flags = int(getattr(root_unit, 'battle_runtime_flags1a', -1))
        if not 0 <= unit_flags <= 0xFFFF:
            raise ValueError(f'0x0805C15C requires root battle-unit +0x1A for officer {int(root_id)}')
        if bool(unit_flags & 0x80) != bool(root_flags & 0x80):
            raise ValueError(f'0x0805C15C root decoded/unit bit 0x80 mirrors diverged for officer {int(root_id)}')
    return {
        'predicate_addr': GBA_BATTLE_ACTION_ENDED_PREDICATE_ADDR,
        'linked_root_getter_addr': 0x0805A6B8,
        'root_officer_id': int(root_id),
        'root_flags1a_u16': int(root_flags),
        'root_unit_flags1a_u16': unit_flags,
        'value': bool(root_flags & 0x80),
    }


def gba_battle_selected_shared_tail_predicate_0804bd64(
    state: Any,
    battle: Any,
) -> dict[str, Any]:
    """Return zero only when selected linked-root ``+0x1A bit 0x80`` is set."""
    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    selected = _get_officer(state, selected_id)
    unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if selected is None or unit is None:
        raise ValueError(f'0x0804BD64 requires selected officer/unit {selected_id}')
    ended = _battle_ai_linked_root_action_ended_0805c15c(state, battle, selected, unit)
    return {
        'predicate_addr': GBA_BATTLE_SELECTED_SHARED_TAIL_PREDICATE_ADDR,
        'selected_officer_addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
        'selected_officer_id': int(selected_id),
        'action_ended_0805c15c': dict(ended),
        'return_value': 0 if bool(ended['value']) else 1,
    }


def _battle_player_required_u32(value: int | None, label: str) -> int:
    if value is None:
        raise ValueError(f'{label} requires an explicit u32 value')
    result = int(value)
    if not 0 <= result <= 0xFFFFFFFF:
        raise ValueError(f'{label} must be u32, got {value!r}')
    return result


def _battle_player_required_s16(value: int | None, label: str) -> int:
    if value is None:
        raise ValueError(f'{label} requires an explicit s16 value')
    result = int(value)
    if not -0x8000 <= result <= 0x7FFF:
        raise ValueError(f'{label} must be s16, got {value!r}')
    return result


def _battle_player_persist_primary_command_dispatch(
    battle: Any,
    trace: Mapping[str, Any],
) -> dict[str, Any]:
    record = dict(trace)
    battle.last_player_primary_command_dispatch = record
    history = list(getattr(battle, 'player_primary_command_dispatch_history', []) or [])
    history.append(record)
    battle.player_primary_command_dispatch_history = history[-32:]
    return record


def gba_battle_primary_command_predispatch_08032b44(
    state: Any,
    battle: Any,
    command_id: int,
) -> dict[str, Any]:
    """Execute the exact command-id ``1`` retreat pre-dispatch gate."""
    command = _battle_ai_required_u16(command_id, '0x08032B44 command id')
    if command > 0xFF:
        raise ValueError(f'0x08032B44 command id must be u8, got {command}')
    trace: dict[str, Any] = {
        'predicate_addr': GBA_BATTLE_PRIMARY_COMMAND_PREDISPATCH_ADDR,
        'command_id_u8': int(command),
        'city_list_080ac36c': {},
        'reverse_scan_rows': (),
        'mode_match_0805c558': {},
        'reject_message': {},
        'direct_battle_state_write_called': False,
    }
    if command != 1:
        trace['return_reason'] = 'command_id_not_1'
        trace['return_value'] = 1
        return trace

    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    selected = _get_officer(state, selected_id)
    selected_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if selected is None or selected_unit is None:
        raise ValueError(f'0x08032B44 requires selected officer/unit {selected_id}')
    city_info = _battle_ai_current_battle_city_id_0200f450_7(battle)
    if not bool(city_info.get('ok', False)):
        raise ValueError('0x08032B44 requires materialized 0x0200F450+7 battle city')
    current_city_id = int(city_info['city_id'])
    if _get_city(state, current_city_id) is None:
        raise ValueError(f'0x08032B44 requires current battle city {current_city_id}')

    city_list = _battle_ai_retreat_city_candidates_080ac36c_0x80(state, battle)
    candidate_ids = tuple(int(value) for value in tuple(
        city_list.get('candidate_city_ids', ()) or ()
    ))
    trace['city_list_080ac36c'] = dict(city_list)
    selected_force = _battle_ai_officer_owner_force_08006f48(selected)
    scan_rows: list[dict[str, Any]] = []
    for city_id in reversed(candidate_ids):
        city = _get_city(state, city_id)
        if city is None:
            raise ValueError(f'0x08032B44 city list references missing city {city_id}')
        owner = _battle_ai_city_owner_force_080a8960(city)
        neutral = owner == 0xFF
        same_owner = owner == selected_force
        row = {
            'city_id': int(city_id),
            'city_owner_080a8960': int(owner),
            'selected_owner_08006f48': int(selected_force),
            'same_owner': bool(same_owner),
            'neutral_080aa7c8': bool(neutral),
            'accepted': bool(same_owner or neutral),
        }
        scan_rows.append(row)
        if same_owner or neutral:
            trace['reverse_scan_rows'] = tuple(scan_rows)
            trace['return_reason'] = (
                'retreat_city_same_owner' if same_owner else 'retreat_city_neutral'
            )
            trace['return_value'] = 1
            return trace
    trace['reverse_scan_rows'] = tuple(scan_rows)

    battle_class = _battle_ai_battle_class_0805bc24(selected, selected_unit)
    if battle_class < 0:
        raise ValueError(f'0x08032B44 requires selected battle class {selected_id}')
    mode_zero = battle_class == 0
    trace['mode_match_0805c558'] = {
        'predicate_addr': GBA_BATTLE_OCCUPIED_MODE_MATCH_ADDR,
        'selected_officer_id': int(selected_id),
        'battle_class_0805bc24': int(battle_class),
        'mode_u16': 0,
        'return_value': 1 if mode_zero else 0,
    }
    if mode_zero:
        trace['return_reason'] = 'selected_battle_class_zero'
        trace['return_value'] = 1
        return trace

    trace['reject_message'] = {
        'selected_name_getter_addr': 0x0805C8F0,
        'format_addr': 0x0807F5B0,
        'message_format_addr': 0x081E3724,
        'message_suffix_addr': 0x081E1A94,
        'message_wait_addr': 0x080B1590,
        'selected_officer_id': int(selected_id),
        'native_presenter_excluded': True,
    }
    trace['return_reason'] = 'no_retreat_city_for_nonzero_battle_class'
    trace['return_value'] = 0
    return trace


def _battle_primary_availability_trace(
    value: Mapping[str, Any] | None,
    *,
    label: str,
    slot_count: int,
) -> tuple[dict[str, Any], int, tuple[int, ...]]:
    if not isinstance(value, Mapping):
        raise ValueError(f'{label} requires an explicit availability trace')
    trace = dict(value)
    count = _battle_ai_required_u16(trace.get('return_value'), f'{label} return value')
    raw_flags = trace.get('availability_flags_u16')
    if not isinstance(raw_flags, Sequence) or isinstance(
        raw_flags,
        (str, bytes, bytearray, memoryview),
    ):
        raise ValueError(f'{label} requires availability_flags_u16[{slot_count}]')
    flags = tuple(
        _battle_ai_required_u16(item, f'{label} availability flag')
        for item in tuple(raw_flags)
    )
    if len(flags) != int(slot_count):
        raise ValueError(f'{label} requires {slot_count} flags, got {len(flags)}')
    actual_count = sum(1 for item in flags if item != 0)
    if count != actual_count:
        raise ValueError(
            f'{label} count/table mismatch: return {count}, nonzero flags {actual_count}'
        )
    return trace, int(count), tuple(flags)


def _battle_primary_visible_raw_slot(
    flags: Sequence[int],
    visible_choice: int,
    *,
    label: str,
) -> tuple[int | None, tuple[dict[str, Any], ...]]:
    choice = _battle_ai_required_u16(visible_choice, f'{label} visible choice')
    if choice == 0xFFFF:
        return None, ()
    visible_index = 0
    scan: list[dict[str, Any]] = []
    selected_slot: int | None = None
    for slot, raw_flag in enumerate(tuple(flags)):
        enabled = int(raw_flag) != 0
        selected = bool(enabled and visible_index == choice)
        scan.append({
            'slot': int(slot),
            'enabled': bool(enabled),
            'visible_index': int(visible_index) if enabled else None,
            'selected': bool(selected),
        })
        if selected:
            selected_slot = int(slot)
            break
        if enabled:
            visible_index += 1
    if selected_slot is None:
        raise ValueError(f'{label} visible choice {choice} has no enabled raw slot')
    return int(selected_slot), tuple(scan)


def _battle_primary_require_local_xy(value: Any, label: str) -> tuple[int, int]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray, memoryview)):
        raise ValueError(f'{label} requires an explicit two-value local coordinate')
    items = tuple(value)
    if len(items) != 2:
        raise ValueError(f'{label} requires exactly two local coordinates')
    return (
        _battle_player_required_s16(items[0], f'{label} local x'),
        _battle_player_required_s16(items[1], f'{label} local y'),
    )


def _battle_primary_nested_handler_consistency(
    handler: Mapping[str, Any],
    *,
    raw_slot: int,
    command_id: int,
    dispatch_ptr: int,
    label: str,
) -> dict[str, Any]:
    result = dict(handler)
    expected = (
        ('slot_index', int(raw_slot)),
        ('command_id', int(command_id)),
        ('dispatch_ptr', int(dispatch_ptr)),
    )
    for key, expected_value in expected:
        if key in result and int(result[key]) != expected_value:
            raise ValueError(
                f'{label} {key} mismatch: {result[key]!r} != {expected_value}'
            )
        result.setdefault(key, int(expected_value))
    return result


def _battle_lightning_current_weather_0200f3ec_0d(battle: Any) -> int:
    raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) <= 0x0D:
        raise ValueError('0x08055CBC requires materialized 0x0200F3EC+0x0D weather')
    return int(bytes(raw)[0x0D]) & 0xFF


def _battle_lightning_linked_chain_0805a6b8_0805ab40(
    state: Any,
    battle: Any,
    officer: Any,
    unit: Any | None,
) -> tuple[Any, Any | None, tuple[tuple[Any, Any | None], ...]]:
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'lightning requires materialized linked-root officer {int(root_id)}')
    chain = _battle_taiki_linked_chain_strict_0805ab40(
        state,
        battle,
        root,
        root_unit,
    )
    if not chain:
        raise ValueError(f'lightning linked-root {int(root_id)} has an empty chain')
    return root, root_unit, tuple(chain)


def gba_battle_lightning_capability_members_0804dd68(
    state: Any,
    actor_id: int,
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    if battle is None or actor is None or actor_unit is None:
        raise ValueError(f'0x0804DD68 requires battle officer/unit {int(actor_id)}')
    root, _root_unit, chain = _battle_lightning_linked_chain_0805a6b8_0805ab40(
        state,
        battle,
        actor,
        actor_unit,
    )
    force_success = _battle_force_success_gate_0200fd60(battle)
    mask = 1 << GBA_BATTLE_LIGHTNING_CAPABILITY_BIT
    rows: list[dict[str, Any]] = []
    capable: list[Any] = []
    for member, _member_unit in chain:
        flags = _battle_runtime_a_capability_flags_080067c4_0c(member)
        wait_value = _battle_taiki_runtime_b_value(member, 0x17)
        accepted = bool(
            force_success
            or ((flags & mask) != 0 and wait_value > GBA_BATTLE_LIGHTNING_WAIT_THRESHOLD)
        )
        rows.append({
            'officer_id': int(getattr(member, 'id', 0xFFFF)),
            'runtime_a_capability_flags_0c': int(flags),
            'capability_bit_23': bool(flags & mask),
            'runtime_b17': int(wait_value),
            'wait_gt_0x4f': bool(wait_value > GBA_BATTLE_LIGHTNING_WAIT_THRESHOLD),
            'force_success_0200fd60': bool(force_success),
            'accepted': bool(accepted),
        })
        if accepted:
            capable.append(member)
    return {
        'collector_addr': GBA_BATTLE_LIGHTNING_CAPABILITY_COLLECTOR_ADDR,
        'actor_officer_id': int(actor_id),
        'linked_root_officer_id_0805a6b8': int(getattr(root, 'id', 0xFFFF)),
        'capability_idx': GBA_BATTLE_LIGHTNING_CAPABILITY_IDX,
        'capability_bit': GBA_BATTLE_LIGHTNING_CAPABILITY_BIT,
        'wait_threshold_exclusive': GBA_BATTLE_LIGHTNING_WAIT_THRESHOLD,
        'force_success_scratch_addr': GBA_BATTLE_FORCE_SUCCESS_SCRATCH_ADDR,
        'force_success_0200fd60': bool(force_success),
        'scan_rows': tuple(rows),
        'member_ids': tuple(int(getattr(member, 'id', 0xFFFF)) for member in capable),
        'return_value': len(capable),
    }


def gba_battle_lightning_availability_08055cbc(state: Any, actor_id: int) -> dict[str, Any]:
    battle = _battle(state)
    if battle is None:
        raise ValueError('0x08055CBC requires a materialized BattleState')
    special_gate = int(_battle_ai_special_terrain_global_gate_0803f000(battle))
    force_success = _battle_force_success_gate_0200fd60(battle)
    capability: dict[str, Any] = {}
    weather: int | None = None
    if force_success:
        allowed = special_gate == 0
        branch = '0x0200fd60_nonzero_requires_not_0x0803f000'
    elif special_gate != 0:
        allowed = False
        branch = '0x0803f000_nonzero_reject'
    else:
        weather = _battle_lightning_current_weather_0200f3ec_0d(battle)
        if weather != 4:
            allowed = False
            branch = 'weather_not_4_reject'
        else:
            capability = gba_battle_lightning_capability_members_0804dd68(
                state,
                int(actor_id),
            )
            allowed = int(capability['return_value']) != 0
            branch = 'capable_member_found' if allowed else 'no_0x0804dd68_member'
    return {
        'availability_addr': GBA_BATTLE_LIGHTNING_AVAILABILITY_ADDR,
        'actor_officer_id': int(actor_id),
        'special_terrain_gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR,
        'special_terrain_gate_0803f000': int(special_gate),
        'force_success_scratch_addr': GBA_BATTLE_FORCE_SUCCESS_SCRATCH_ADDR,
        'force_success_0200fd60': bool(force_success),
        'weather_0200f3ec_0d': weather,
        'capability_0804dd68': dict(capability),
        'branch': str(branch),
        'allowed': bool(allowed),
        'return_value': 1 if allowed else 0,
    }


def _battle_lightning_side_0805bd18(officer: Any, unit: Any | None) -> tuple[int, int]:
    battle_class = _battle_ai_battle_class_0805bc24(officer, unit)
    if battle_class < 0:
        raise ValueError(
            f'0x0805BD18 requires materialized battle class for officer '
            f'{int(getattr(officer, "id", 0xFFFF))}'
        )
    return int(_battle_ai_side_from_mode_0803ff80(battle_class)), int(battle_class)


def gba_battle_lightning_target_list_08055d24(
    state: Any,
    actor_id: int,
    selector: int,
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    selector_i = int(selector)
    if battle is None or actor is None or actor_unit is None:
        raise ValueError(f'0x08055D24 requires battle officer/unit {int(actor_id)}')
    if selector_i not in (0, 1):
        raise ValueError(f'0x08055D24 selector must be 0 or 1, got {selector!r}')
    actor_side, actor_class = _battle_lightning_side_0805bd18(actor, actor_unit)
    occupants: dict[tuple[int, int], tuple[Any, Any, int, int]] = {}
    for occupant, occupant_unit, _side_hint in _alive_unit_rows(state, battle):
        x, y = _unit_xy(occupant, occupant_unit)
        if not gba_battle_route_valid_cell(x, y):
            continue
        key = (int(x), int(y))
        if key in occupants:
            raise ValueError(f'0x0803DF98 has duplicate materialized occupants at {key}')
        occupant_side, occupant_class = _battle_lightning_side_0805bd18(
            occupant,
            occupant_unit,
        )
        occupants[key] = (occupant, occupant_unit, occupant_side, occupant_class)
    template = _battle_deploy_template_halfwords_081e3780(battle)
    ids: list[int] = []
    scan: list[dict[str, Any]] = []
    for index, marker in enumerate(template):
        if int(marker) != 0:
            continue
        x, y = index % GBA_BATTLE_WIDTH, index // GBA_BATTLE_WIDTH
        row = occupants.get((x, y))
        if row is None:
            continue
        occupant, _occupant_unit, occupant_side, occupant_class = row
        enemy = int(occupant_side) != int(actor_side)
        accepted = bool(enemy) if selector_i == 1 else not bool(enemy)
        packet = {
            'x': int(x),
            'y': int(y),
            'template_halfword': int(marker),
            'officer_id_0803df98': int(getattr(occupant, 'id', 0xFFFF)),
            'battle_class_0805bc24': int(occupant_class),
            'side_0805bd18': int(occupant_side),
            'enemy_predicate_0803ebb0': bool(enemy),
            'same_side_predicate_0803ec40': not bool(enemy),
            'accepted': bool(accepted),
        }
        scan.append(packet)
        if accepted:
            ids.append(int(packet['officer_id_0803df98']))
    if ids:
        battle.lightning_target_scratch_020106a8_u16 = tuple(ids)
        battle.lightning_target_scratch_count_020106a8 = len(ids)
    return {
        'builder_addr': GBA_BATTLE_LIGHTNING_TARGET_LIST_ADDR,
        'actor_officer_id': int(actor_id),
        'actor_battle_class_0805bc24': int(actor_class),
        'actor_side_0805bd18': int(actor_side),
        'selector': int(selector_i),
        'selector_meaning': 'enemy' if selector_i == 1 else 'same_side',
        'template_addr': 0x081E3780,
        'target_scratch_addr': GBA_BATTLE_LIGHTNING_TARGET_SCRATCH_ADDR,
        'scan_rows': tuple(scan),
        'target_officer_ids': tuple(ids),
        'return_value': len(ids),
    }


def _battle_lightning_rand_08071500(
    upper: int,
    trace: list[dict[str, Any]],
) -> int:
    upper_i = int(upper)
    if not 0 <= upper_i <= 0xFFFF:
        raise ValueError(f'0x08071500 upper must be u16, got {upper!r}')
    if upper_i == 0:
        trace.append({
            'addr': GBA_BATTLE_LIGHTNING_RANDOM_ADDR,
            'upper': 0,
            'return_value': 0,
            'rng_consumed': False,
        })
        return 0
    if not hasattr(rng, 'rand'):
        raise ValueError('0x08071500 requires a materialized RNG')
    value = int(rng.rand(upper_i))
    if not 0 <= value < upper_i:
        raise ValueError(f'0x08071500 returned {value} outside 0..{upper_i - 1}')
    trace.append({
        'addr': GBA_BATTLE_LIGHTNING_RANDOM_ADDR,
        'upper': int(upper_i),
        'return_value': int(value),
        'rng_consumed': True,
    })
    return int(value)


def gba_battle_lightning_target_chooser_08055e4c(
    state: Any,
    actor_id: int,
    *,
    stale_target_scratch_020106a8_u16: int | None = None,
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    if battle is None or actor is None:
        raise ValueError(f'0x08055E4C requires battle actor {int(actor_id)}')
    rng_trace: list[dict[str, Any]] = []
    roll = _battle_lightning_rand_08071500(100, rng_trace)
    target_list: dict[str, Any] = {}
    stale_read = False
    if roll <= 9:
        branch = 'roll_0_9_self'
        target_id = int(actor_id)
        target_index: int | None = None
    else:
        selector = 0 if roll <= 29 else 1
        branch = 'roll_10_29_same_side' if selector == 0 else 'roll_30_99_enemy'
        target_list = gba_battle_lightning_target_list_08055d24(
            state,
            int(actor_id),
            selector,
        )
        ids = tuple(int(value) for value in target_list['target_officer_ids'])
        target_index = _battle_lightning_rand_08071500(len(ids), rng_trace)
        if ids:
            target_id = int(ids[target_index])
        else:
            if stale_target_scratch_020106a8_u16 is None:
                raise ValueError(
                    '0x08055E4C zero-count list reads stale 0x020106A8[0]; '
                    'supply stale_target_scratch_020106a8_u16'
                )
            target_id = _battle_ai_required_u16(
                stale_target_scratch_020106a8_u16,
                '0x08055E4C stale 0x020106A8[0]',
            )
            stale_read = True
    record = {
        'chooser_addr': GBA_BATTLE_LIGHTNING_TARGET_CHOOSER_ADDR,
        'actor_officer_id': int(actor_id),
        'roll_08071500_100': int(roll),
        'branch': str(branch),
        'target_list_08055d24': dict(target_list),
        'target_index': target_index,
        'stale_target_scratch_read': bool(stale_read),
        'target_scratch_addr': GBA_BATTLE_LIGHTNING_TARGET_SCRATCH_ADDR,
        'target_officer_id': int(target_id),
        'rng_calls': tuple(rng_trace),
        'rng_call_count': sum(1 for row in rng_trace if bool(row['rng_consumed'])),
        'return_value': int(target_id),
    }
    battle.last_lightning_target_selection_08055e4c = dict(record)
    return record


def gba_battle_lightning_caster_selector_08055ee4(
    state: Any,
    actor_id: int,
) -> dict[str, Any]:
    battle = _battle(state)
    if battle is None:
        raise ValueError('0x08055EE4 requires a materialized BattleState')
    capability = gba_battle_lightning_capability_members_0804dd68(state, int(actor_id))
    member_ids = tuple(int(value) for value in capability['member_ids'])
    if not member_ids:
        raise ValueError('0x08055EE4 has no 0x0804DD68 capable caster')
    rows: list[dict[str, Any]] = []
    best: Any | None = None
    best_int = -1
    for member_id in member_ids:
        member = _get_officer(state, member_id)
        if member is None:
            raise ValueError(f'0x08055EE4 capable caster {member_id} is not materialized')
        effective_int = int(_battle_ai_effective_intelligence_08006bac(member))
        selected = best is None or best_int <= effective_int
        rows.append({
            'officer_id': int(member_id),
            'effective_intelligence_08006bac': int(effective_int),
            'selected_on_max_le_current': bool(selected),
        })
        if selected:
            best = member
            best_int = int(effective_int)
    if best is None:
        raise ValueError('0x08055EE4 failed to select a caster')
    best_id = int(getattr(best, 'id', 0xFFFF))
    best_unit = _battle_ai_live_unit_by_officer_id(battle, best_id)
    wait_write = _battle_taiki_set_runtime_b_field(
        state,
        battle,
        best,
        best_unit,
        offset=0x17,
        size=1,
        value=0x32,
        label='0x08055EE4 -> 0x0805B200 caster runtime-B +0x17',
    )
    battle.lightning_best_member_0200fdc4 = int(best_id)
    record = {
        'selector_addr': GBA_BATTLE_LIGHTNING_CASTER_SELECTOR_ADDR,
        'actor_officer_id': int(actor_id),
        'capability_0804dd68': dict(capability),
        'scan_rows': tuple(rows),
        'tie_rule': 'later_member_wins_when_max_le_current',
        'selected_caster_id': int(best_id),
        'selected_effective_intelligence_08006bac': int(best_int),
        'wait_write_0805b200': dict(wait_write),
        'best_caster_scratch_addr': GBA_BATTLE_LIGHTNING_BEST_CASTER_ADDR,
        'return_value': int(best_id),
    }
    battle.last_lightning_caster_selection_08055ee4 = dict(record)
    return record


def _battle_lightning_wound_setter_08007d8c(
    state: Any,
    member: Any,
    value: int,
) -> dict[str, Any]:
    member_id = int(getattr(member, 'id', -1))
    before = int(getattr(member, 'runtime_flags', -1))
    if not 0 <= before <= 0xFFFF:
        raise ValueError(f'0x08007D8C requires runtime-B +0x08 for officer {member_id}')
    value_i = int(value) & 0xFFFF
    after = ((before & ~0x0007) | (value_i & 0x0007)) & 0xFFFF
    raw_write = _battle_ai_patch_runtime_b_raw_field(
        state,
        member,
        member_id,
        offset=0x08,
        size=2,
        value=after,
        label='0x08007D8C masked runtime-B +0x08 low-three-bit write',
    )
    member.runtime_flags = int(after)
    return {
        'setter_addr': GBA_BATTLE_LIGHTNING_WOUND_SETTER_ADDR,
        'officer_id': int(member_id),
        'mask': 0x0007,
        'value': int(value_i),
        'before_word08': int(before),
        'after_word08': int(after),
        'raw_mirror_write': dict(raw_write),
    }


def gba_battle_lightning_member_wound_08055f88(
    state: Any,
    target_id: int,
) -> dict[str, Any]:
    battle = _battle(state)
    target = _get_officer(state, int(target_id))
    target_unit = _battle_ai_live_unit_by_officer_id(battle, int(target_id))
    if battle is None or target is None or target_unit is None:
        raise ValueError(f'0x08055F88 requires battle target {int(target_id)}')
    root, _root_unit, chain = _battle_lightning_linked_chain_0805a6b8_0805ab40(
        state,
        battle,
        target,
        target_unit,
    )
    rows: list[dict[str, Any]] = []
    for member, member_unit in chain:
        before = _battle_taiki_runtime_b_value(member, 0x17)
        after = max(0, int(before) - 35) + 1
        wait_write = _battle_taiki_set_runtime_b_field(
            state,
            battle,
            member,
            member_unit,
            offset=0x17,
            size=1,
            value=after,
            label='0x08055F88 runtime-B +0x17 subtract 35 then add 1',
        )
        wound_write = _battle_lightning_wound_setter_08007d8c(state, member, 7)
        rows.append({
            'officer_id': int(getattr(member, 'id', 0xFFFF)),
            'runtime_b17_before': int(before),
            'runtime_b17_after': int(after),
            'runtime_b17_write': dict(wait_write),
            'wound_08007d8c': dict(wound_write),
            'hp_write_called': False,
        })
    return {
        'apply_addr': GBA_BATTLE_LIGHTNING_MEMBER_WOUND_ADDR,
        'target_officer_id': int(target_id),
        'linked_root_officer_id_0805a6b8': int(getattr(root, 'id', 0xFFFF)),
        'linked_next_getter_addr': GBA_BATTLE_LINKED_NEXT_GETTER_ADDR,
        'member_rows': tuple(rows),
        'subtract_08071238': 35,
        'post_subtract_add': 1,
        'wound_value_08007d8c': 7,
        'hp_setter_0805b298_called': False,
        'return_value': None,
    }


def _battle_lightning_linked_cost_add_0805b88c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any | None,
    amount: int,
) -> tuple[dict[str, Any], ...]:
    _root, _root_unit, chain = _battle_lightning_linked_chain_0805a6b8_0805ab40(
        state,
        battle,
        actor,
        actor_unit,
    )
    amount_i = int(amount)
    if amount_i < 0:
        raise ValueError('0x0805B88C amount must be nonnegative')
    rows: list[dict[str, Any]] = []
    for member, _member_unit in chain:
        member_id = int(getattr(member, 'id', -1))
        before = int(getattr(member, 'battle_side_cost_byte', -1))
        if not 0 <= before <= 0xFF:
            raise ValueError(f'0x0805B88C requires runtime-B +0x07 for officer {member_id}')
        after = min(0xFA, before + amount_i)
        raw_write = _battle_ai_patch_runtime_b_raw_field(
            state,
            member,
            member_id,
            offset=0x07,
            size=1,
            value=after,
            label='0x0805B88C linked-chain capped runtime-B +0x07 add',
        )
        member.battle_side_cost_byte = int(after)
        rows.append({
            'officer_id': int(member_id),
            'before': int(before),
            'amount': int(amount_i),
            'after': int(after),
            'cap': 0xFA,
            'raw_mirror_write': dict(raw_write),
        })
    return tuple(rows)


def gba_battle_lightning_gameplay_apply_080560a0(
    state: Any,
    actor_id: int,
    target_id: int,
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    target = _get_officer(state, int(target_id))
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    target_unit = _battle_ai_live_unit_by_officer_id(battle, int(target_id))
    if battle is None or actor is None or target is None or actor_unit is None or target_unit is None:
        raise ValueError(
            f'0x080560A0 requires actor/target battle units {int(actor_id)}/{int(target_id)}'
        )
    actor_side, actor_class = _battle_lightning_side_0805bd18(actor, actor_unit)
    target_side, target_class = _battle_lightning_side_0805bd18(target, target_unit)
    troops_before = _battle_taiki_runtime_b_value(target, 0x12)
    presenter_casualties = (int(troops_before) * 90) // 100
    troops_after = (int(troops_before) * 10) // 100
    troop_write = _battle_taiki_set_runtime_b_field(
        state,
        battle,
        target,
        target_unit,
        offset=0x12,
        size=2,
        value=troops_after,
        label='0x080560A0 -> 0x0805AD1C target troops ten percent',
    )
    wound = gba_battle_lightning_member_wound_08055f88(state, int(target_id))
    carry = _battle_ai_supply_carry_0805c0dc(target, target_unit)
    food_before = int(gba_battle_side_local_food_getter(state, int(target_side))['value'])
    food_write: dict[str, Any] = {}
    if carry and food_before > 0:
        food_write = gba_battle_side_local_food_setter(
            state,
            int(target_side),
            int(food_before) // 2,
        )
    target_b15_before = _battle_taiki_runtime_b_value(target, 0x15)
    target_b15_write = _battle_taiki_set_runtime_b_field(
        state,
        battle,
        target,
        target_unit,
        offset=0x15,
        size=1,
        value=max(0, int(target_b15_before) - 10),
        label='0x080560A0 -> 0x0805AFA8 target runtime-B +0x15 subtract 10',
    )
    actor_b15_before = _battle_taiki_runtime_b_value(actor, 0x15)
    same_side = int(actor_side) == int(target_side)
    if same_side:
        actor_b15_after = max(0, int(actor_b15_before) - 5)
        actor_b15_branch = 'same_side_subtract_5'
        cost_delta = 5
    else:
        actor_b15_after = (
            min(100, int(actor_b15_before) + 5)
            if _battle_taiki_runtime_b_value(actor, 0x12) != 0
            else int(actor_b15_before)
        )
        actor_b15_branch = 'opposite_side_capped_add_5_if_troops_nonzero'
        cost_delta = 10
    actor_b15_write = _battle_taiki_set_runtime_b_field(
        state,
        battle,
        actor,
        actor_unit,
        offset=0x15,
        size=1,
        value=actor_b15_after,
        label='0x080560A0 actor runtime-B +0x15 side branch',
    )
    cost_trace = _battle_lightning_linked_cost_add_0805b88c(
        state,
        battle,
        actor,
        actor_unit,
        cost_delta,
    )
    tx, ty = _unit_xy(target, target_unit)
    return {
        'ok': True,
        'family': 'lightning_0x080560A0',
        'apply_addr': GBA_BATTLE_LIGHTNING_GAMEPLAY_APPLY_ADDR,
        'actor_officer_id': int(actor_id),
        'actor_name': _officer_name(actor, actor_id),
        'target_officer_id': int(target_id),
        'target_name': _officer_name(target, target_id),
        'target_x': int(tx),
        'target_y': int(ty),
        'actor_battle_class_0805bc24': int(actor_class),
        'actor_side_0805bd18': int(actor_side),
        'target_battle_class_0805bc24': int(target_class),
        'target_side_0805bd18': int(target_side),
        'same_side': bool(same_side),
        'target_troops_before': int(troops_before),
        'presenter_casualties_floor_90_percent': int(presenter_casualties),
        'target_troops_after': int(troops_after),
        'target_loss': max(0, int(troops_before) - int(troops_after)),
        'troop_write_0805ad1c': dict(troop_write),
        'member_wound_08055f88': dict(wound),
        'target_supply_carry_0805c0dc': bool(carry),
        'target_side_food_before_0803da04': int(food_before),
        'target_side_food_write_0803d9b0': dict(food_write),
        'target_b15_write_0805afa8': dict(target_b15_write),
        'actor_b15_branch': str(actor_b15_branch),
        'actor_b15_write': dict(actor_b15_write),
        'cost_delta_0805b88c': int(cost_delta),
        'cost_trace_0805b88c': tuple(cost_trace),
        'fire_or_terrain_write_called': False,
        'route_work_write_called': False,
        'return_value': None,
    }


def gba_battle_lightning_shared_apply_080562d4(
    state: Any,
    actor_id: int,
    *,
    stale_target_scratch_020106a8_u16: int | None = None,
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    if battle is None or actor is None or actor_unit is None:
        raise ValueError(f'0x080562D4 requires battle actor {int(actor_id)}')
    readiness = _battle_ai_linked_root_readiness_0805b044(
        state,
        battle,
        actor,
        actor_unit,
    )
    action_end = _battle_ai_consume_linked_root_readiness_0805c194(
        state,
        battle,
        actor,
        actor_unit,
        readiness,
    )
    caster = gba_battle_lightning_caster_selector_08055ee4(state, int(actor_id))
    target = gba_battle_lightning_target_chooser_08055e4c(
        state,
        int(actor_id),
        stale_target_scratch_020106a8_u16=stale_target_scratch_020106a8_u16,
    )
    target_id = int(target['target_officer_id'])
    apply = gba_battle_lightning_gameplay_apply_080560a0(
        state,
        int(actor_id),
        int(target_id),
    )
    record = {
        'ok': True,
        'family': 'lightning_0x080562D4',
        'shared_apply_addr': GBA_BATTLE_LIGHTNING_SHARED_APPLY_ADDR,
        'actor_officer_id': int(actor_id),
        'target_officer_id': int(target_id),
        'target_name': str(apply.get('target_name', '')),
        'target_x': int(apply.get('target_x', -1)),
        'target_y': int(apply.get('target_y', -1)),
        'target_troops_before': int(apply.get('target_troops_before', 0)),
        'target_troops_after': int(apply.get('target_troops_after', 0)),
        'target_loss': int(apply.get('target_loss', 0)),
        'action_end_0805c194': dict(action_end),
        'caster_selector_08055ee4': dict(caster),
        'target_chooser_08055e4c': dict(target),
        'round_message_marker_0803d03c': {
            'addr': 0x0803D03C,
            'args': (int(actor_id), 4),
            'presentation_only': True,
        },
        'lightning_presenter_080561f0': {
            'addr': GBA_BATTLE_LIGHTNING_PRESENTER_ADDR,
            'args': (int(actor_id), int(target_id)),
            'gameplay_write_called': False,
        },
        'gameplay_apply_080560a0': dict(apply),
        'rng_calls': tuple(target['rng_calls']),
        'rng_call_count': int(target['rng_call_count']),
        'direct_call_sites': tuple(GBA_BATTLE_LIGHTNING_SHARED_APPLY_DIRECT_CALLERS),
        'native_return': {
            'semantic_result': False,
            'saved_lr_return_values_by_call_site': {
                0x080279BC: 0x080279C1,
                0x0805637A: 0x0805637F,
            },
        },
        'return_value': None,
    }
    battle.last_lightning_apply_080562d4 = dict(record)
    history = list(getattr(battle, 'lightning_apply_history_080562d4', ()) or ())
    history.append(dict(record))
    battle.lightning_apply_history_080562d4 = history
    return record


def gba_battle_lightning_confirm_wrapper_08056340(
    state: Any,
    actor_id: int,
    *,
    confirm_result_080b0108: bool,
    stale_target_scratch_020106a8_u16: int | None = None,
) -> dict[str, Any]:
    if not isinstance(confirm_result_080b0108, bool):
        raise ValueError('0x08056340 requires boolean confirm_result_080b0108')
    if not confirm_result_080b0108 and stale_target_scratch_020106a8_u16 is not None:
        raise ValueError('0x08056340 cancel branch cannot read stale target scratch')
    apply: dict[str, Any] = {}
    if confirm_result_080b0108:
        apply = gba_battle_lightning_shared_apply_080562d4(
            state,
            int(actor_id),
            stale_target_scratch_020106a8_u16=stale_target_scratch_020106a8_u16,
        )
    return {
        'ok': True,
        'family': 'lightning_0x08056340',
        'handler_addr': GBA_BATTLE_LIGHTNING_CONFIRM_WRAPPER_ADDR,
        'actor_officer_id': int(actor_id),
        'confirm_text_addr': GBA_BATTLE_LIGHTNING_CONFIRM_TEXT_ADDR,
        'confirm_suffix_addr': GBA_BATTLE_LIGHTNING_CONFIRM_SUFFIX_ADDR,
        'confirm_buffer_addr': GBA_BATTLE_LIGHTNING_CONFIRM_BUFFER_ADDR,
        'confirm_addr': GBA_BATTLE_END_ALL_CONFIRM_ADDR,
        'confirm_result_080b0108': bool(confirm_result_080b0108),
        'branch': 'confirmed_to_0x080562d4' if confirm_result_080b0108 else 'confirmation_zero_no_apply',
        'shared_apply_080562d4': dict(apply),
        'native_return': {
            'semantic_result': False,
            'source': 'saved_lr_popped_into_r0_at_0x08056382',
            'indirect_wrapper_call_site': 0x08056FA8,
            'return_value': 0x08056FAD,
        },
        'return_value': 0x08056FAD,
    }


def _battle_primary_strategy_handler_08056e5c(
    state: Any,
    battle: Any,
    actor_id: int,
    call_args: Mapping[str, Any],
) -> dict[str, Any]:
    args = dict(call_args)
    availability, count, flags = _battle_primary_availability_trace(
        args.get('availability_trace_08056c84'),
        label='0x08056C84',
        slot_count=9,
    )
    base = {
        'handler_addr': 0x08056E5C,
        'actor_officer_id': int(actor_id),
        'availability_08056c84': {
            'addr': GBA_BATTLE_STRATAGEM_AVAILABILITY_ADDR,
            'return_value_u16': int(count),
            'availability_flags_u16': tuple(flags),
            'explicit_trace': availability,
        },
        'command_id_table_addr': GBA_BATTLE_STRATAGEM_COMMAND_ID_TABLE_ADDR,
        'dispatch_table_addr': GBA_BATTLE_STRATAGEM_DISPATCH_TABLE_ADDR,
        'command_ids_u16': tuple(GBA_BATTLE_STRATAGEM_COMMAND_IDS),
        'dispatch_ptrs_thumb': tuple(GBA_BATTLE_STRATAGEM_DISPATCH),
        'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[0], 'return_value': 0},
        'return_value': 0,
    }
    if count == 0:
        if set(args) != {'availability_trace_08056c84'}:
            raise ValueError('0x08056E5C no-available branch accepts only 0x08056C84 trace')
        return {**base, 'branch': 'no_available_stratagem_message', 'nested_handler_side_effects_excluded': True}
    allowed_keys = {
        'availability_trace_08056c84',
        'menu_local_xy_080363a8',
        'visible_choice_080bf360',
        'subhandler_call_trace_080cbb34',
        'executable_subhandler_call_080cbb34',
    }
    unknown = set(args) - allowed_keys
    if unknown:
        raise ValueError(f'0x08056E5C unsupported explicit inputs: {tuple(sorted(unknown))}')
    local_xy = _battle_primary_require_local_xy(
        args.get('menu_local_xy_080363a8'),
        '0x08056E5C/0x080363A8',
    )
    choice = _battle_ai_required_u16(args.get('visible_choice_080bf360'), '0x08056E5C visible choice')
    raw_slot, scan = _battle_primary_visible_raw_slot(flags, choice, label='0x08056E5C')
    base['menu_080bf360'] = {
        'addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_ADDR,
        'local_xy_s16': tuple(local_xy),
        'slot_count': 9,
        'availability_flags_u16': tuple(flags),
        'command_id_table_addr': GBA_BATTLE_STRATAGEM_COMMAND_ID_TABLE_ADDR,
        'return_value_u16': int(choice),
        'visible_scan': tuple(scan),
    }
    if raw_slot is None:
        if args.get('subhandler_call_trace_080cbb34') is not None or args.get('executable_subhandler_call_080cbb34') is not None:
            raise ValueError('0x08056E5C cancel branch cannot include a nested handler call')
        return {**base, 'branch': 'menu_cancel_0xffff', 'nested_handler_side_effects_excluded': True}
    supplied = sum(
        value is not None
        for value in (
            args.get('subhandler_call_trace_080cbb34'),
            args.get('executable_subhandler_call_080cbb34'),
        )
    )
    if supplied != 1:
        raise ValueError('0x08056E5C selected slot requires exactly one explicit or executable nested handler')
    command_id = int(GBA_BATTLE_STRATAGEM_COMMAND_IDS[raw_slot])
    dispatch_ptr = int(GBA_BATTLE_STRATAGEM_DISPATCH[raw_slot])
    mode = 'explicit_trace'
    side_effects_excluded = True
    if args.get('executable_subhandler_call_080cbb34') is not None:
        executable = args['executable_subhandler_call_080cbb34']
        if not isinstance(executable, Mapping):
            raise ValueError('0x08056E5C executable nested handler call must be a mapping')
        child_args = dict(executable)
        if raw_slot in (0, 1):
            if set(child_args) != {'target_x', 'target_y'}:
                raise ValueError('0x08056E5C map-target stratagem requires target_x and target_y')
            shell = gba_battle_fire_stratagem_shell if raw_slot == 0 else gba_battle_rockfall_shell
            child = shell(
                state,
                int(actor_id),
                target_x=int(child_args['target_x']),
                target_y=int(child_args['target_y']),
            )
        elif raw_slot in (2, 5, 6, 8):
            if set(child_args) != {'target_officer_id'}:
                raise ValueError('0x08056E5C unit-target stratagem requires target_officer_id')
            shells = {
                2: gba_battle_friendly_fire_shell,
                5: gba_battle_confusion_shell,
                6: gba_battle_chain_shell,
                8: gba_battle_false_report_shell,
            }
            child = shells[raw_slot](
                state,
                int(actor_id),
                target_id=int(child_args['target_officer_id']),
            )
        elif raw_slot in (3, 4):
            expected_key = 'weather_idx' if raw_slot == 3 else 'dir_idx'
            if set(child_args) != {expected_key}:
                raise ValueError(f'0x08056E5C slot {raw_slot} requires only {expected_key}')
            try:
                from .commands import gba_battle_weather_change_shell, gba_battle_wind_change_shell
            except Exception:  # pragma: no cover
                from commands import gba_battle_weather_change_shell, gba_battle_wind_change_shell  # type: ignore
            shell = gba_battle_weather_change_shell if raw_slot == 3 else gba_battle_wind_change_shell
            child = shell(state, int(actor_id), int(child_args[expected_key]))
        elif raw_slot == 7:
            allowed = {'confirm_result_080b0108', 'stale_target_scratch_020106a8_u16'}
            unknown_lightning = set(child_args) - allowed
            if unknown_lightning or 'confirm_result_080b0108' not in child_args:
                raise ValueError(
                    '0x08056340 requires confirm_result_080b0108 and only optional '
                    'stale_target_scratch_020106a8_u16'
                )
            child = gba_battle_lightning_confirm_wrapper_08056340(
                state,
                int(actor_id),
                confirm_result_080b0108=child_args['confirm_result_080b0108'],
                stale_target_scratch_020106a8_u16=child_args.get(
                    'stale_target_scratch_020106a8_u16'
                ),
            )
        else:  # pragma: no cover - table is fixed above
            raise ValueError(f'0x08056E5C invalid nested raw slot {raw_slot}')
        child = dict(child)
        if not bool(child.get('ok', False)):
            raise ValueError(f'0x08056E5C nested handler rejected explicit target: {child}')
        mode = 'executable_handler'
        side_effects_excluded = False
    else:
        child = _battle_player_explicit_lower_trace(
            args.get('subhandler_call_trace_080cbb34'),
            '0x08056E5C selected stratagem handler',
        )
    child = _battle_primary_nested_handler_consistency(
        child,
        raw_slot=int(raw_slot),
        command_id=int(command_id),
        dispatch_ptr=int(dispatch_ptr),
        label='0x08056E5C nested handler',
    )
    return {
        **base,
        'branch': 'nested_handler_indirect_dispatch_return_zero',
        'selected_raw_slot': int(raw_slot),
        'selected_command_id': int(command_id),
        'selected_dispatch_ptr_thumb': int(dispatch_ptr),
        'nested_handler': {
            'indirect_call_addr': GBA_BATTLE_NESTED_MENU_INDIRECT_CALL_ADDR,
            'call_mode': str(mode),
            'trace': dict(child),
            'handler_r0_ignored': True,
        },
        'nested_handler_side_effects_excluded': bool(side_effects_excluded),
    }


def _battle_primary_retreat_handler_08058ee8(
    state: Any,
    battle: Any,
    actor_id: int,
    call_args: Mapping[str, Any],
) -> dict[str, Any]:
    raw = getattr(battle, 'gba_current_city_work_raw', b'')
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != 0x64:
        raise ValueError('0x08058EE8 requires exact 0x64-byte 0x0200F3EC current-city work')
    selected = _get_officer(state, int(actor_id))
    selected_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    if selected is None or selected_unit is None:
        raise ValueError(f'0x08058EE8 requires selected officer/unit {actor_id}')
    special = int(bytes(raw)[0x10])
    battle_class = _battle_ai_battle_class_0805bc24(selected, selected_unit)
    unit_no_city_key = 'executable_unit_no_city_exit_0805815c'
    if special != 0:
        if battle_class == 0:
            key = 'executable_immediate_naval_tail_08057008'
            tail_addr = 0x08057008
            branch = 'current_city_work_10_nonzero_and_0x0805c558_class0'
        else:
            key = (
                unit_no_city_key
                if set(call_args) == {unit_no_city_key}
                else 'unit_retreat_tail_trace_0805815c'
            )
            tail_addr = 0x0805815C
            branch = 'current_city_work_10_nonzero_and_0x0805c558_not_class0'
    else:
        key = 'normal_retreat_tail_trace_08058e28'
        tail_addr = 0x08058E28
        branch = 'current_city_work_10_zero'
    if set(call_args) != {key}:
        raise ValueError(f'0x08058EE8 branch {branch} requires only {key}')
    executable = key in ('executable_immediate_naval_tail_08057008', unit_no_city_key)
    if key == 'executable_immediate_naval_tail_08057008':
        child_args = call_args.get(key)
        if not isinstance(child_args, Mapping):
            raise ValueError(f'0x08058EE8 {key} must be a mapping')
        required = {'scene_active_0201ce48', 'scene_active_0201ce70'}
        allowed = required | {'confirm_result_080b0108'}
        unknown = set(child_args) - allowed
        if unknown or not required.issubset(child_args):
            raise ValueError(
                '0x08057008 requires both scene-active bytes and only supports '
                f'confirm_result_080b0108 additionally; unknown={tuple(sorted(unknown))}'
            )
        lower = gba_battle_immediate_naval_retreat_08057008(
            state,
            battle,
            actor_officer_id=int(actor_id),
            confirm_result_080b0108=child_args.get('confirm_result_080b0108'),
            scene_active_0201ce48=int(child_args['scene_active_0201ce48']),
            scene_active_0201ce70=int(child_args['scene_active_0201ce70']),
        )
    elif key == unit_no_city_key:
        child_args = call_args.get(key)
        if not isinstance(child_args, Mapping):
            raise ValueError(f'0x08058EE8 {key} must be a mapping')
        required = {
            'scene_active_0201ce48',
            'scene_active_0201ce70',
            'prompt_cache_initialized_0200fdd0',
        }
        optional = {
            'manual_preselector_result_080bf948',
            'manual_city_selector_result_080bf7d8',
        }
        if not required.issubset(child_args) or set(child_args) - required - optional:
            raise ValueError(
                '0x0805815C exact no-city branch requires scene/cache inputs and '
                f'only optional {tuple(sorted(optional))}'
            )
        lower = gba_battle_player_unit_no_city_exit_0805815c(
            state,
            battle,
            int(actor_id),
            scene_active_0201ce48=int(child_args['scene_active_0201ce48']),
            scene_active_0201ce70=int(child_args['scene_active_0201ce70']),
            prompt_cache_initialized_0200fdd0=int(
                child_args['prompt_cache_initialized_0200fdd0']
            ),
            manual_preselector_result_080bf948=child_args.get(
                'manual_preselector_result_080bf948'
            ),
            manual_city_selector_result_080bf7d8=child_args.get(
                'manual_city_selector_result_080bf7d8'
            ),
        )
    else:
        lower = _battle_player_explicit_lower_trace(call_args.get(key), f'0x08058EE8 {key}')
    return {
        'handler_addr': 0x08058EE8,
        'actor_officer_id': int(actor_id),
        'current_city_work_0200f3ec_10': int(special),
        'battle_class_0805bc24': int(battle_class),
        'class_equals_0805c558_arg0': int(battle_class == 0),
        'branch': str(branch),
        'lower_tail': {
            'addr': int(tail_addr),
            'call_mode': 'executable_handler' if executable else 'explicit_trace',
            'trace': dict(lower),
            'side_effects_excluded': not executable,
        },
        'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[1], 'return_value': 0},
        'return_value': 0,
        'nested_handler_side_effects_excluded': not executable,
    }


def _battle_negotiation_command_helpers():
    try:
        from ..game.commands import (
            gba_force_relation_raw_08060b34,
            gba_profile_table_value_0800837c,
            gba_profile_table_value_080084b0,
        )
    except Exception:  # pragma: no cover - standalone uploaded-file layout
        from commands import (  # type: ignore
            gba_force_relation_raw_08060b34,
            gba_profile_table_value_0800837c,
            gba_profile_table_value_080084b0,
        )
    return (
        gba_force_relation_raw_08060b34,
        gba_profile_table_value_0800837c,
        gba_profile_table_value_080084b0,
    )


def _battle_negotiation_runtime_a_flag0_08007548(officer: Any) -> bool:
    flags = int(getattr(officer, 'gba_runtime_a_capability_flags', -1)) if officer is not None else -1
    if flags < 0:
        raw = getattr(officer, 'gba_runtime_a_raw_record', b'') if officer is not None else b''
        if isinstance(raw, memoryview):
            raw = raw.tobytes()
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        if not isinstance(raw, bytes) or len(raw) < 0x10:
            raise ValueError('0x08007548 requires materialized runtime-A +0x0C capability flags')
        flags = int.from_bytes(raw[0x0C:0x10], 'little')
    return bool(int(flags) & 1)


def _battle_negotiation_envoy_candidates_080409bc(
    state: Any,
    battle: Any,
    mode: int,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    accepted: list[int] = []
    for root, root_unit in _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        int(mode),
        include_active_head_bit_clear=False,
    ):
        for member in _battle_ai_linked_member_officers(state, root):
            member_id = int(getattr(member, 'id', -1))
            flag0 = _battle_negotiation_runtime_a_flag0_08007548(member)
            rows.append({
                'officer_id': int(member_id),
                'linked_root_officer_id': int(getattr(root, 'id', -1)),
                'runtime_a_flag0_08007548': bool(flag0),
                'accepted': bool(flag0),
            })
            if flag0 and member_id >= 0 and member_id not in accepted:
                accepted.append(member_id)
    return {
        'collector_addr': 0x080409BC,
        'mode': int(mode) & 0xFF,
        'runtime_a_flag0_addr': 0x08007548,
        'officer_ids': tuple(accepted),
        'count': len(accepted),
        'scan_rows': tuple(rows),
    }


def _battle_negotiation_rng_call(bound: int, addr: int) -> dict[str, Any]:
    bound_i = int(bound)
    if bound_i < 0:
        raise ValueError(f'0x{int(addr):08X} RNG bound must be nonnegative, got {bound_i}')
    seed_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else -1
    if int(addr) == GBA_BATTLE_RANDOM_CHANCE_ADDR:
        chance_i = min(100, int(bound_i))
        roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        value = 1 if int(roll) < int(chance_i) else 0
        rng_upper = 100
        consumed = True
    elif bound_i == 0:
        roll = 0
        value = 0
        rng_upper = 0
        consumed = False
    else:
        roll = int(rng.rand(bound_i)) if hasattr(rng, 'rand') else 0
        value = int(roll)
        rng_upper = int(bound_i)
        consumed = True
    seed_after = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else -1
    return {
        'addr': int(addr),
        'argument_u16': int(bound_i),
        'rng_upper': int(rng_upper),
        'roll': int(roll),
        'value': int(value),
        'seed_before': int(seed_before),
        'seed_after': int(seed_after),
        'rng_consumed': bool(consumed),
    }


def gba_battle_negotiation_envoy_resolver_080592b0(
    state: Any,
    battle: Any,
    mode: int,
    negotiation_kind: int,
    explicit: Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(explicit, Mapping):
        raise ValueError('0x080592B0 requires an explicit envoy-resolution mapping')
    args = dict(explicit)
    allowed = {
        'auto_confirm_result_080b00d8',
        'manual_envoy_officer_id_080af800',
        'stale_auto_candidate_stack_u16',
    }
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f'0x080592B0 unsupported explicit inputs: {tuple(sorted(unknown))}')
    candidates = _battle_negotiation_envoy_candidates_080409bc(state, battle, int(mode))
    candidate_ids = tuple(int(v) for v in tuple(candidates.get('officer_ids', ()) or ()))
    rng_calls: list[dict[str, Any]] = []
    auto_gate = _battle_negotiation_rng_call(10, GBA_BATTLE_RANDOM_CHANCE_ADDR)
    rng_calls.append(auto_gate)
    proposed = 0xFFFF
    proposal_rejected_by_active_bit = False
    auto_confirm: int | None = None
    stale_auto_candidate_stack_read = False
    if int(auto_gate['value']) != 0:
        pick = _battle_negotiation_rng_call(len(candidate_ids), 0x08071500)
        rng_calls.append(pick)
        if candidate_ids:
            if 'stale_auto_candidate_stack_u16' in args:
                raise ValueError('0x08059108 nonempty auto-envoy list does not read stale stack candidate data')
            proposed = int(candidate_ids[int(pick['value'])]) & 0xFFFF
        else:
            if 'stale_auto_candidate_stack_u16' not in args:
                raise ValueError(
                    '0x08059108 empty auto-envoy list requires explicit '
                    'stale_auto_candidate_stack_u16 for native sp+8 halfword'
                )
            proposed = _battle_ai_required_u16(
                args['stale_auto_candidate_stack_u16'],
                '0x08059108 stale sp+8 auto-envoy candidate',
            )
            stale_auto_candidate_stack_read = True
        proposed_officer = _get_officer(state, proposed)
        proposed_unit = _battle_ai_live_unit_by_officer_id(battle, proposed)
        root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(
            state,
            proposed_officer,
            proposed_unit,
        )
        if root is None:
            raise ValueError(f'0x0805BEA8 requires proposed envoy linked root {int(root_id)}')
        proposal_rejected_by_active_bit = _battle_ai_head_active_0805bea8(root, root_unit)
        if proposal_rejected_by_active_bit:
            proposed = 0xFFFF
        else:
            if 'auto_confirm_result_080b00d8' not in args:
                raise ValueError('0x08059108 proposed envoy requires auto_confirm_result_080b00d8')
            auto_confirm = _battle_ai_required_u16(
                args['auto_confirm_result_080b00d8'],
                '0x08059108 envoy proposal confirmation',
            )
            if auto_confirm == 0:
                proposed = 0xFFFF
    elif 'auto_confirm_result_080b00d8' in args or 'stale_auto_candidate_stack_u16' in args:
        raise ValueError('0x08059108 0x08071468(10)==0 branch does not read auto-envoy confirmation or stale candidate')

    manual_trace: dict[str, Any] = {}
    envoy_id = int(proposed)
    if envoy_id == 0xFFFF:
        manual = _battle_ai_mode_active_head_count_08040ac0(
            state,
            battle,
            int(mode),
            include_active_head_bit_clear=False,
        )
        manual_ids = tuple(int(v) for v in tuple(manual.get('officer_ids', ()) or ()))
        if 'manual_envoy_officer_id_080af800' not in args:
            raise ValueError('0x08059238 manual envoy branch requires manual_envoy_officer_id_080af800')
        envoy_id = _battle_ai_required_u16(
            args['manual_envoy_officer_id_080af800'],
            '0x08059238 manual envoy selection',
        )
        if envoy_id != 0xFFFF and envoy_id not in manual_ids:
            raise ValueError(
                f'0x08059238 manual envoy {envoy_id} is not in 0x08040AC0 candidates {manual_ids}'
            )
        manual_trace = {
            'selector_addr': GBA_BATTLE_ENVOY_MANUAL_SELECTOR_ADDR,
            'collector_08040ac0': dict(manual),
            'candidate_officer_ids': tuple(manual_ids),
            'return_value_u16': int(envoy_id),
        }
    elif 'manual_envoy_officer_id_080af800' in args:
        raise ValueError('0x080592B0 auto-envoy accepted branch does not call the manual chooser')

    return {
        'resolver_addr': GBA_BATTLE_ENVOY_RESOLVER_ADDR,
        'auto_selector_addr': GBA_BATTLE_ENVOY_AUTO_SELECTOR_ADDR,
        'manual_selector_addr': GBA_BATTLE_ENVOY_MANUAL_SELECTOR_ADDR,
        'mode': int(mode) & 0xFF,
        'negotiation_kind': int(negotiation_kind) & 0xFFFF,
        'auto_candidates_080409bc': dict(candidates),
        'rng_calls': tuple(rng_calls),
        'rng_call_count': len(rng_calls),
        'proposed_officer_id': int(proposed) if not proposal_rejected_by_active_bit else 0xFFFF,
        'proposal_rejected_by_0805bea8': bool(proposal_rejected_by_active_bit),
        'stale_auto_candidate_stack_sp_plus_8_read': bool(stale_auto_candidate_stack_read),
        'stale_auto_candidate_stack_u16': int(proposed) if stale_auto_candidate_stack_read else None,
        'auto_confirm_result_080b00d8': auto_confirm,
        'manual_chooser_08059238': dict(manual_trace),
        'return_value_u16': int(envoy_id) & 0xFFFF,
    }


def _battle_negotiation_ruler_flag_0803fd2c(battle: Any, side: int) -> dict[str, Any]:
    raw = getattr(battle, 'gba_current_city_work_raw', b'') if battle is not None else b''
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) <= 0x12:
        raise ValueError('0x0803FD2C requires exact 0x0200F3EC+0x12 ruler flags')
    mask = 0x10 if (int(side) & 1) == 0 else 0x20
    byte = int(bytes(raw)[0x12]) & 0xFF
    return {
        'getter_addr': 0x0803FD2C,
        'side': int(side) & 1,
        'mask': int(mask),
        'raw_byte_0200f3ec_12': int(byte),
        'value': int(byte & mask),
    }


def _battle_negotiation_force_for_mode_080402a0(battle: Any, mode: int) -> int:
    mode_i = int(mode) & 0xFF
    value = int(
        getattr(
            battle,
            'attacker_force_id' if mode_i <= 2 else 'defender_force_id',
            -1,
        )
    )
    if not 0 <= value <= 0xFF:
        raise ValueError(f'0x080402A0 requires materialized force for mode {mode_i}')
    return int(value)


def _battle_negotiation_profile_values(state: Any, officer_id: int) -> tuple[int, int]:
    _relation, ambition_getter, aggressive_getter = _battle_negotiation_command_helpers()
    oid = int(officer_id) & 0xFFFF
    return int(ambition_getter(state, oid)), int(aggressive_getter(state, oid))


def _battle_negotiation_relation_08060b34(
    state: Any,
    source_force_id: int,
    target_force_id: int,
) -> int:
    relation_getter, _ambition, _aggressive = _battle_negotiation_command_helpers()
    return int(relation_getter(state, int(source_force_id), int(target_force_id))) & 0xFF


def _battle_negotiation_chance_08071468(chance: int) -> dict[str, Any]:
    return dict(_battle_ai_random_chance_08071468(min(100, max(0, int(chance)))))


def gba_battle_surrender_chance_080594f0(state: Any, battle: Any, envoy_id: int) -> dict[str, Any]:
    ruler_flag = _battle_negotiation_ruler_flag_0803fd2c(battle, 0)
    if int(ruler_flag['value']) != 0:
        return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'side0_ruler_flag_nonzero', 'ruler_flag_0803fd2c': ruler_flag, 'rng_calls': ()}
    target_id = _battle_ai_primary_active_officer_08040110(state, battle, 0)
    if target_id == 0xFFFF:
        raise ValueError('0x080594F0 requires side-0 primary officer')
    ambition, aggressive = _battle_negotiation_profile_values(state, target_id)
    trait_score = 5 * ambition + 3 * aggressive
    if trait_score > 60:
        return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'trait_score_gt_60', 'target_officer_id': target_id, 'ambition_0800837c': ambition, 'aggressive_080084b0': aggressive, 'trait_score': trait_score, 'rng_calls': ()}
    current_force = _battle_negotiation_force_for_mode_080402a0(battle, 0)
    envoy = _get_officer(state, int(envoy_id))
    if envoy is None:
        raise ValueError(f'0x080594F0 envoy not found: {envoy_id}')
    envoy_force = _battle_ai_officer_owner_force_08006f48(envoy)
    relation = _battle_negotiation_relation_08060b34(state, current_force, envoy_force)
    if relation > 59:
        return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'relation_gt_59', 'relation_08060b34': relation, 'rng_calls': ()}
    side0 = _battle_ai_side_aggregate_0802e014(state, battle, 0, 0) // 100
    side1 = _battle_ai_side_aggregate_0802e014(state, battle, 1, 0) // 100
    if side0 != 0:
        ratio = side1 // side0
        if ratio <= 20:
            return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'strength_ratio_le_20', 'side0_hundreds': side0, 'side1_hundreds': side1, 'ratio_0807104c': ratio, 'rng_calls': ()}
    elif side1 == 0:
        return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'both_side_aggregates_zero', 'side0_hundreds': side0, 'side1_hundreds': side1, 'rng_calls': ()}
    else:
        ratio = 100
    city_gate = _battle_ai_city_candidate_exists_080ac458_selector5(state, battle)
    if int(city_gate.get('value', 0)) == 0:
        return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'no_selector5_city', 'city_gate_080594c4': city_gate, 'rng_calls': ()}
    first = _battle_negotiation_chance_08071468(min(100, 8 * ambition + 6 * aggressive))
    if bool(first['passed']):
        return {'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR, 'success': False, 'branch': 'first_random_rejection', 'ratio_0807104c': ratio, 'city_gate_080594c4': city_gate, 'rng_calls': (first,)}
    second = _battle_negotiation_chance_08071468(min(100, ratio))
    return {
        'addr': GBA_BATTLE_SURRENDER_CHANCE_ADDR,
        'success': bool(second['passed']),
        'branch': 'second_random_accept' if bool(second['passed']) else 'second_random_reject',
        'target_officer_id': int(target_id),
        'ambition_0800837c': int(ambition),
        'aggressive_080084b0': int(aggressive),
        'trait_score': int(trait_score),
        'relation_08060b34': int(relation),
        'side0_hundreds': int(side0),
        'side1_hundreds': int(side1),
        'ratio_0807104c': int(ratio),
        'city_gate_080594c4': dict(city_gate),
        'rng_calls': (first, second),
    }


def gba_battle_open_city_chance_080599e4(
    state: Any,
    battle: Any,
    envoy_id: int,
    actor_side: int,
) -> dict[str, Any]:
    side_i = int(actor_side) & 1
    envoy = _get_officer(state, int(envoy_id))
    if envoy is None:
        raise ValueError(f'0x080599E4 envoy not found: {envoy_id}')
    envoy_force = _battle_ai_officer_owner_force_08006f48(envoy)
    if side_i == 1:
        current_force = _battle_negotiation_force_for_mode_080402a0(battle, 0)
        relation = _battle_negotiation_relation_08060b34(state, current_force, envoy_force)
        if relation > 69:
            return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_SIDE1_CHANCE_ADDR, 'success': False, 'branch': 'relation_gt_69', 'relation_08060b34': relation, 'rng_calls': ()}
        side0 = _battle_ai_side_aggregate_0802e014(state, battle, 0, 0) // 100
        side1 = _battle_ai_side_aggregate_0802e014(state, battle, 1, 0) // 100
        ratio = None if side0 == 0 else side1 // side0
        if ratio is not None and ratio <= 10:
            return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_SIDE1_CHANCE_ADDR, 'success': False, 'branch': 'strength_ratio_le_10', 'ratio_0807104c': ratio, 'rng_calls': ()}
        target_id = _battle_ai_primary_active_officer_08040110(state, battle, 0)
        ambition, aggressive = _battle_negotiation_profile_values(state, target_id)
        trait_score = 6 * ambition + 4 * aggressive
        if trait_score > 60:
            return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_SIDE1_CHANCE_ADDR, 'success': False, 'branch': 'trait_score_gt_60', 'trait_score': trait_score, 'rng_calls': ()}
        chance = _battle_negotiation_chance_08071468(min(100, 7 * ambition + 5 * aggressive))
        return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_SIDE1_CHANCE_ADDR, 'success': bool(chance['passed']), 'branch': 'random_accept' if bool(chance['passed']) else 'random_reject', 'relation_08060b34': relation, 'side0_hundreds': side0, 'side1_hundreds': side1, 'ratio_0807104c': ratio, 'target_officer_id': target_id, 'ambition_0800837c': ambition, 'aggressive_080084b0': aggressive, 'trait_score': trait_score, 'rng_calls': (chance,)}

    ruler_flag = _battle_negotiation_ruler_flag_0803fd2c(battle, 1)
    if int(ruler_flag['value']) != 0:
        return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_OTHER_CHANCE_ADDR, 'success': True, 'branch': 'side1_ruler_flag_nonzero_forced_accept', 'ruler_flag_0803fd2c': ruler_flag, 'rng_calls': ()}
    current_force = _battle_negotiation_force_for_mode_080402a0(battle, 3)
    relation = _battle_negotiation_relation_08060b34(state, current_force, envoy_force)
    if relation > 79:
        return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_OTHER_CHANCE_ADDR, 'success': False, 'branch': 'relation_gt_79', 'relation_08060b34': relation, 'rng_calls': ()}
    target_id = _battle_ai_primary_active_officer_08040110(state, battle, 1)
    _ambition, aggressive = _battle_negotiation_profile_values(state, target_id)
    threshold = 80 - 6 * aggressive
    chance = _battle_negotiation_chance_08071468(threshold)
    return {'addr': GBA_BATTLE_OPEN_CITY_CHANCE_DISPATCH_ADDR, 'predicate_addr': GBA_BATTLE_OPEN_CITY_OTHER_CHANCE_ADDR, 'success': bool(chance['passed']), 'branch': 'random_accept' if bool(chance['passed']) else 'random_reject', 'relation_08060b34': relation, 'target_officer_id': target_id, 'aggressive_080084b0': aggressive, 'chance_threshold': threshold, 'rng_calls': (chance,)}


def gba_battle_peace_chance_08059f30(
    state: Any,
    battle: Any,
    envoy_id: int,
    gold: int,
    food: int,
) -> dict[str, Any]:
    ruler_flag = _battle_negotiation_ruler_flag_0803fd2c(battle, 1)
    if int(ruler_flag['value']) != 0:
        return {'addr': GBA_BATTLE_PEACE_CHANCE_ADDR, 'success': False, 'branch': 'side1_ruler_flag_nonzero', 'ruler_flag_0803fd2c': ruler_flag, 'rng_calls': ()}
    envoy = _get_officer(state, int(envoy_id))
    if envoy is None:
        raise ValueError(f'0x08059F30 envoy not found: {envoy_id}')
    relation = _battle_negotiation_relation_08060b34(
        state,
        _battle_negotiation_force_for_mode_080402a0(battle, 3),
        _battle_ai_officer_owner_force_08006f48(envoy),
    )
    if relation > 59:
        return {'addr': GBA_BATTLE_PEACE_CHANCE_ADDR, 'success': False, 'branch': 'relation_gt_59', 'relation_08060b34': relation, 'rng_calls': ()}
    target_id = _battle_ai_primary_active_officer_08040110(state, battle, 1)
    ambition, aggressive = _battle_negotiation_profile_values(state, target_id)
    trait_score = 6 * ambition + 4 * aggressive
    if trait_score > 60:
        return {'addr': GBA_BATTLE_PEACE_CHANCE_ADDR, 'success': False, 'branch': 'trait_score_gt_60', 'trait_score': trait_score, 'rng_calls': ()}
    score = 5 * (int(gold) & 0xFFFF) + (int(food) & 0xFFFF)
    threshold = min(100, score // 450)
    chance = _battle_negotiation_chance_08071468(threshold)
    return {'addr': GBA_BATTLE_PEACE_CHANCE_ADDR, 'success': bool(chance['passed']), 'branch': 'random_accept' if bool(chance['passed']) else 'random_reject', 'relation_08060b34': relation, 'target_officer_id': target_id, 'ambition_0800837c': ambition, 'aggressive_080084b0': aggressive, 'trait_score': trait_score, 'payment_score': score, 'signed_divisor_080cbfb0': 450, 'chance_threshold': threshold, 'rng_calls': (chance,)}


def _battle_negotiation_mode_human_gate_080401f4(
    state: Any,
    battle: Any,
    mode: int,
    *,
    human_force_flags_0201351d: Sequence[int] | None,
) -> dict[str, Any]:
    rows = _battle_ai_mode_ring_rows_0803fe9c(state, battle, int(mode), include_active_head_bit_clear=False)
    officer = rows[0][0] if rows else None
    if officer is None:
        return {'addr': 0x080401F4, 'mode': int(mode), 'current_officer_id': 0xFFFF, 'value': False}
    gate = _battle_ai_current_officer_gate_0805c5dc(
        state,
        battle,
        officer,
        human_force_flags_0201351d=human_force_flags_0201351d,
    )
    return {'addr': 0x080401F4, 'mode': int(mode), 'current_officer_id': int(getattr(officer, 'id', 0xFFFF)), 'gate_0805c5dc': dict(gate), 'value': bool(gate['value'])}


def _battle_negotiation_primary_not_delegated(
    state: Any,
    battle: Any,
    side: int,
) -> dict[str, Any]:
    primary_id = _battle_ai_primary_active_officer_08040110(state, battle, int(side))
    officer = _get_officer(state, primary_id)
    unit = _battle_ai_live_unit_by_officer_id(battle, primary_id)
    if officer is None:
        return {'primary_officer_id_08040110': 0xFFFF, 'delegated_0805be20': {}, 'not_delegated': False}
    delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)
    return {'primary_officer_id_08040110': int(primary_id), 'delegated_0805be20': dict(delegated), 'not_delegated': not bool(delegated['value'])}


def _battle_negotiation_consume_action_0805c194(
    state: Any,
    battle: Any,
    officer: Any,
) -> dict[str, Any]:
    unit = _battle_ai_live_unit_by_officer_id(battle, int(getattr(officer, 'id', -1)))
    amount = _battle_ai_linked_root_readiness_0805b044(state, battle, officer, unit)
    return _battle_ai_consume_linked_root_readiness_0805c194(
        state,
        battle,
        officer,
        unit,
        amount,
    )


def _battle_negotiation_write_result_bytes(
    battle: Any,
    winner_side: int,
    result_state: int,
    label: str,
) -> dict[str, Any]:
    raw = getattr(battle, 'gba_current_battle_work_raw', b'') if battle is not None else b''
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != GBA_BATTLE_CURRENT_WORK_SIZE:
        raise ValueError(f'{label} requires exact 0x1F8-byte 0x0200F450 battle work')
    buf = bytearray(bytes(raw))
    before = (
        int(buf[GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET]),
        int(buf[GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET]),
    )
    winner_i = int(winner_side) & 0xFF
    state_i = int(result_state) & 0xFF
    buf[GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET] = winner_i
    buf[GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET] = state_i
    battle.gba_current_battle_work_raw = bytes(buf)
    battle.battle_result_winner_side_0200f450_5 = int(winner_i)
    battle.battle_result_state_0200f450_6 = int(state_i)
    return {
        'work_addr': GBA_BATTLE_CURRENT_WORK_BASE_ADDR,
        'offsets': (
            GBA_BATTLE_CURRENT_WORK_RESULT_WINNER_OFFSET,
            GBA_BATTLE_CURRENT_WORK_RESULT_STATE_OFFSET,
        ),
        'before': tuple(before),
        'after': (int(winner_i), int(state_i)),
        'raw_mirror_written': True,
    }


def _battle_negotiation_set_root_bit_0805bdd0(
    state: Any,
    battle: Any,
    officer: Any,
    value: int = 1,
) -> dict[str, Any]:
    unit = _battle_ai_live_unit_by_officer_id(battle, int(getattr(officer, 'id', -1)))
    root, root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
    if root is None:
        raise ValueError(f'0x0805BDD0 requires linked root {int(root_id)}')
    before = int(getattr(root, 'battle_runtime_flags1a', -1))
    if not 0 <= before <= 0xFFFF:
        raise ValueError(f'0x0805BDD0 requires runtime-B +0x1A for root {int(root_id)}')
    enabled = int(value) != 0
    after = (before | 0x08) if enabled else (before & ~0x08)
    root.battle_runtime_flags1a = int(after)
    if root_unit is not None:
        root_unit.battle_runtime_flags1a = int(after)
    raw_sync = _battle_ai_patch_runtime_b_raw_field(
        state,
        root,
        int(root_id),
        offset=0x1A,
        size=2,
        value=after,
        label='0x0805BDD0',
    )
    return {'setter_addr': 0x0805BDD0, 'root_officer_id': int(root_id), 'value': 1 if enabled else 0, 'mask': 0x08, 'before': int(before), 'after': int(after), 'raw_mirror_write': dict(raw_sync)}


def _battle_negotiation_settle_modes_08058f38(state: Any, battle: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    seen_roots: set[int] = set()
    for mode in range(6):
        mode_rows = _battle_ai_mode_ring_rows_0803fe9c(state, battle, mode, include_active_head_bit_clear=True)
        for officer, _unit in mode_rows:
            root, _root_unit, root_id = _battle_ai_linked_root_0805a6b8(
                state,
                officer,
                _battle_ai_live_unit_by_officer_id(battle, int(getattr(officer, 'id', -1))),
            )
            if root is None or int(root_id) in seen_roots:
                continue
            seen_roots.add(int(root_id))
            rows.append({
                'mode': int(mode),
                'officer_id': int(getattr(officer, 'id', -1)),
                'mode_reclassify_addr': GBA_BATTLE_NEGOTIATION_MODE_RECLASSIFY_ADDR,
                'active_membership_clear_set_mask': 0x0400,
                'root_bit_write_0805bdd0': _battle_negotiation_set_root_bit_0805bdd0(state, battle, officer),
            })
    return {'addr': GBA_BATTLE_NEGOTIATION_SETTLE_MODES_ADDR, 'mode_reclassify_addr': GBA_BATTLE_NEGOTIATION_MODE_RECLASSIFY_ADDR, 'rows': tuple(rows)}


def _battle_negotiation_move_waiting_officer_08009d94(
    state: Any,
    officer: Any,
    target_city: Any,
) -> dict[str, Any]:
    if officer is None or target_city is None:
        raise ValueError('0x08009D94 requires materialized officer and target city')
    oid = int(getattr(officer, 'id', -1))
    old_city = _get_city(state, int(getattr(officer, 'city_id', -1)))
    if old_city is not None:
        _remove_from_list_once(getattr(old_city, 'stationed_officers', []), oid)
    _append_unique(getattr(target_city, 'stationed_officers', []), oid)
    officer.city_id = int(getattr(target_city, 'id', -1))
    return {'apply_addr': 0x08009D94, 'officer_id': int(oid), 'old_city_id': int(getattr(old_city, 'id', -1)) if old_city is not None else -1, 'target_city_id': int(getattr(target_city, 'id', -1))}


def _battle_negotiation_settle_move_08058fb0(
    state: Any,
    battle: Any,
    mode: int,
    target_city_id: int,
) -> dict[str, Any]:
    target_city = _get_city(state, int(target_city_id))
    if target_city is None:
        raise ValueError(f'0x08058FB0 target city not found: {target_city_id}')
    group_rows: list[dict[str, Any]] = []
    roots = _battle_ai_mode_ring_rows_0803fe9c(state, battle, int(mode), include_active_head_bit_clear=False)
    for root, _root_unit in roots:
        members = _battle_ai_linked_member_officers(state, root)[:3]
        moves = tuple(
            _battle_ai_move_single_officer_to_city_0805746c(
                state,
                member,
                int(target_city_id),
            )
            for member in members
        )
        group_rows.append({
            'root_officer_id': int(getattr(root, 'id', -1)),
            'member_officer_ids': tuple(int(getattr(member, 'id', -1)) for member in members),
            'flags_table_addr': GBA_BATTLE_NEGOTIATION_LINKED_GROUP_FLAGS_ADDR,
            'flags_u16': tuple(GBA_BATTLE_NEGOTIATION_LINKED_GROUP_FLAGS),
            'writeback_addr': GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR,
            'writeback_moves_080572a0': moves,
            'strategic_city_insert_pending_0805ea54': True,
        })
    waiting: dict[str, Any] = {}
    waiting_moves: list[dict[str, Any]] = []
    if int(mode) == 0:
        waiting = _battle_ai_officer_list_0800a9e4(state, battle, 0x10)
        for oid in tuple(waiting.get('officer_ids', ()) or ()):
            waiting_moves.append(_battle_negotiation_move_waiting_officer_08009d94(
                state,
                _get_officer(state, int(oid)),
                target_city,
            ))
    return {
        'addr': GBA_BATTLE_NEGOTIATION_SETTLE_MOVE_ADDR,
        'mode': int(mode) & 0xFF,
        'target_city_id': int(target_city_id) & 0xFF,
        'group_rows': tuple(group_rows),
        'waiting_officers_0800a9e4': dict(waiting),
        'waiting_moves_08009d94': tuple(waiting_moves),
    }


def _battle_negotiation_choose_city(
    state: Any,
    battle: Any,
    candidates: Sequence[Mapping[str, Any]],
    primary_side: int,
    explicit_city_id: Any,
    *,
    human_force_flags_0201351d: Sequence[int] | None,
    label: str,
) -> dict[str, Any]:
    rows = tuple(dict(row) for row in candidates)
    primary_id = _battle_ai_primary_active_officer_08040110(state, battle, int(primary_side))
    primary = _get_officer(state, primary_id)
    primary_unit = _battle_ai_live_unit_by_officer_id(battle, primary_id)
    if primary is None:
        raise ValueError(f'{label} requires side-{int(primary_side)} primary officer')
    human_gate = _battle_ai_current_officer_gate_0805c5dc(
        state,
        battle,
        primary,
        human_force_flags_0201351d=human_force_flags_0201351d,
    )
    delegated = _battle_ai_linked_root_delegated_0805be20(
        state,
        battle,
        primary,
        primary_unit,
    )
    manual = bool(human_gate['value']) and not bool(delegated['value'])
    candidate_ids = tuple(int(row.get('city_id', 0xFF)) & 0xFF for row in rows)
    if manual:
        if explicit_city_id is None:
            raise ValueError(f'{label} manual 0x080BF7D8 branch requires destination_city_id_080bf7d8')
        selected = _battle_ai_required_u16(explicit_city_id, f'{label} destination city')
        if selected > 0xFF:
            raise ValueError(f'{label} destination city must be u8, got {selected}')
        if selected not in candidate_ids:
            raise ValueError(f'{label} manual destination {selected} is not in {candidate_ids}')
        reason = 'manual_080bf7d8'
        picker: dict[str, Any] = {}
    else:
        if explicit_city_id is not None:
            raise ValueError(f'{label} auto 0x08057944 branch cannot take destination_city_id_080bf7d8')
        picker = _battle_ai_retreat_city_auto_picker_08057944(rows)
        selected = int(picker.get('selected_city_id', 0xFF)) & 0xFF
        reason = 'auto_08057944'
    if selected == 0xFF:
        raise ValueError(f'{label} native destination chooser produced 0xFF')
    return {'primary_officer_id_08040110': int(primary_id), 'human_gate_0805c5dc': dict(human_gate), 'delegated_0805be20': dict(delegated), 'manual_080bf7d8': bool(manual), 'auto_picker_08057944': dict(picker), 'candidate_city_ids': tuple(candidate_ids), 'selected_city_id': int(selected), 'reason': reason}


def _battle_negotiation_apply_open_08059a28(
    state: Any,
    battle: Any,
    *,
    destination_city_id_080bf7d8: Any,
    human_force_flags_0201351d: Sequence[int] | None,
) -> dict[str, Any]:
    city_list = _battle_ai_city_candidates_080ac36c(state, battle, 1)
    current_city = _current_battle_city(state, battle)
    current_owner = _battle_ai_city_owner_force_080a8960(current_city)
    candidates = []
    for cid in tuple(city_list.get('candidate_city_ids', ()) or ()):
        city = _get_city(state, int(cid))
        owner = _battle_ai_city_owner_force_080a8960(city)
        candidates.append({'city_id': int(cid), 'tag': 0x0D if owner == current_owner else 0x0F, 'metric_080a8724': _battle_ai_city_metric_080a8724(city), 'city_owner_force_080a8960': int(owner)})
    chooser = _battle_negotiation_choose_city(
        state,
        battle,
        candidates,
        0,
        destination_city_id_080bf7d8,
        human_force_flags_0201351d=human_force_flags_0201351d,
        label='0x08059A28',
    )
    selected = int(chooser['selected_city_id'])
    prisoners = _battle_ai_officer_list_0800a9e4(state, battle, 0x80)
    prisoner_transfer = _battle_ai_transfer_prisoners_080411fc(
        state,
        battle,
        tuple(prisoners.get('officer_ids', ()) or ()),
        selected,
    )
    gold0 = int(gba_battle_side_local_gold_getter(state, 0)['value'])
    food0 = int(gba_battle_side_local_food_getter(state, 0)['value'])
    gold1 = int(gba_battle_side_local_gold_getter(state, 1)['value'])
    food1 = int(gba_battle_side_local_food_getter(state, 1)['value'])
    resource_writes = {
        'gold_side1_add_0803d8a8': gba_battle_side_local_gold_setter(state, 1, min(GBA_BATTLE_LOCAL_GOLD_CAP, gold1 + gold0)),
        'gold_side0_set_zero_0803d800': gba_battle_side_local_gold_setter(state, 0, 0),
        'food_side1_add_0803da58': gba_battle_side_local_food_setter(state, 1, min(GBA_BATTLE_LOCAL_FOOD_CAP, food1 + food0)),
        'food_side0_set_zero_0803d9b0': gba_battle_side_local_food_setter(state, 0, 0),
    }
    settle_modes = _battle_negotiation_settle_modes_08058f38(state, battle)
    settle_move = _battle_negotiation_settle_move_08058fb0(state, battle, 0, selected)
    return {'addr': GBA_BATTLE_SURRENDER_OPEN_CITY_APPLY_ADDR, 'city_list_080ac36c': dict(city_list), 'candidates': tuple(candidates), 'chooser': dict(chooser), 'prisoner_list_0800a9e4': dict(prisoners), 'prisoner_transfer_080411fc': dict(prisoner_transfer), 'resource_writes': resource_writes, 'settle_modes_08058f38': dict(settle_modes), 'settle_move_08058fb0': dict(settle_move)}


def _battle_negotiation_apply_peace_0805a010(
    state: Any,
    battle: Any,
    gold: int,
    food: int,
    *,
    destination_city_id_080bf7d8: Any,
    human_force_flags_0201351d: Sequence[int] | None,
) -> dict[str, Any]:
    gold_i = int(gold) & 0xFFFF
    food_i = int(food) & 0xFFFF
    gold1 = int(gba_battle_side_local_gold_getter(state, 1)['value'])
    food1 = int(gba_battle_side_local_food_getter(state, 1)['value'])
    resource_writes = {
        'gold_side0_subtract_0803d900': gba_battle_side_local_gold_subtract(state, 0, gold_i),
        'gold_side1_add_0803d8a8': gba_battle_side_local_gold_setter(state, 1, min(GBA_BATTLE_LOCAL_GOLD_CAP, gold1 + gold_i)),
        'food_side0_subtract_0803dab0': gba_battle_side_local_food_subtract(state, 0, food_i),
        'food_side1_add_0803da58': gba_battle_side_local_food_setter(state, 1, min(GBA_BATTLE_LOCAL_FOOD_CAP, food1 + food_i)),
    }
    city_list = _battle_ai_city_candidates_080ac36c(state, battle, 6)
    target_force = _battle_negotiation_force_for_mode_080402a0(battle, 3)
    primary_id = _battle_ai_primary_active_officer_08040110(state, battle, 1)
    primary = _get_officer(state, primary_id)
    lane = _battle_ai_officer_lane_08006dc8(primary)
    candidates = []
    filter_rows = []
    for cid in tuple(city_list.get('candidate_city_ids', ()) or ()):
        city = _get_city(state, int(cid))
        owner = _battle_ai_city_owner_force_080a8960(city)
        neutral = owner == 0xFF
        accepted = neutral or owner == target_force
        row = {'city_id': int(cid), 'city_owner_force_080a8960': int(owner), 'neutral_080aa7c8': bool(neutral), 'target_force_080402a0_mode3': int(target_force), 'accepted': bool(accepted)}
        if accepted:
            tag = 0x0F if neutral else (0x0A if lane == int(cid) else 0x0D)
            candidate = {**row, 'tag': int(tag), 'metric_080a8724': _battle_ai_city_metric_080a8724(city)}
            candidates.append(candidate)
            row = candidate
        filter_rows.append(row)
    chooser = _battle_negotiation_choose_city(
        state,
        battle,
        candidates,
        1,
        destination_city_id_080bf7d8,
        human_force_flags_0201351d=human_force_flags_0201351d,
        label='0x0805A010',
    )
    settle_modes = _battle_negotiation_settle_modes_08058f38(state, battle)
    settle_move = _battle_negotiation_settle_move_08058fb0(state, battle, 3, int(chooser['selected_city_id']))
    return {'addr': GBA_BATTLE_PEACE_APPLY_ADDR, 'payment_gold': gold_i, 'payment_food': food_i, 'resource_writes': resource_writes, 'city_list_080ac36c': dict(city_list), 'filter_rows': tuple(filter_rows), 'candidates': tuple(candidates), 'chooser': dict(chooser), 'settle_modes_08058f38': dict(settle_modes), 'settle_move_08058fb0': dict(settle_move)}


def _battle_negotiation_presenter_trace(kind: int, result: bool, envoy_id: int, target_side: int) -> dict[str, Any]:
    return {
        'frame_addr': GBA_BATTLE_NEGOTIATION_PRESENTER_FRAME_ADDR,
        'outcome_addr': GBA_BATTLE_NEGOTIATION_OUTCOME_PRESENTER_ADDR,
        'envoy_addr': GBA_BATTLE_NEGOTIATION_ENVOY_PRESENTER_ADDR,
        'kind': int(kind),
        'result': 1 if bool(result) else 0,
        'envoy_officer_id': int(envoy_id) & 0xFFFF,
        'target_side': int(target_side) & 1,
    }


def _battle_negotiation_persist(battle: Any, record: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(record)
    battle.last_ceasefire_negotiation = dict(result)
    history = list(getattr(battle, 'ceasefire_negotiation_history', []) or [])
    history.append(dict(result))
    battle.ceasefire_negotiation_history = history[-64:]
    return result


def gba_battle_surrender_handler_08059654(
    state: Any,
    actor_id: int,
    explicit: Mapping[str, Any],
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    if battle is None or actor is None:
        raise ValueError('0x08059654 requires materialized battle and actor')
    args = dict(explicit)
    allowed = {'envoy_resolution_080592b0', 'acceptance_confirm_result_080b0108', 'human_force_flags_0201351d'}
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f'0x08059654 unsupported explicit inputs: {tuple(sorted(unknown))}')
    mode = _battle_ai_battle_class_0805bc24(actor, _battle_ai_live_unit_by_officer_id(battle, int(actor_id)))
    envoy = gba_battle_negotiation_envoy_resolver_080592b0(state, battle, mode, 0, args.get('envoy_resolution_080592b0'))
    envoy_id = int(envoy['return_value_u16'])
    if envoy_id == 0xFFFF:
        if set(args) != {'envoy_resolution_080592b0'}:
            raise ValueError('0x08059654 envoy-cancel branch accepts only envoy_resolution_080592b0')
        return _battle_negotiation_persist(battle, {'ok': True, 'applied': False, 'handler_addr': GBA_BATTLE_SURRENDER_HANDLER_ADDR, 'branch': 'envoy_cancel_0xffff', 'envoy_resolution_080592b0': envoy, 'action_consumed': False, 'return_value': 0})
    action = _battle_negotiation_consume_action_0805c194(state, battle, actor)
    human_flags = args.get('human_force_flags_0201351d')
    human_gate = _battle_negotiation_mode_human_gate_080401f4(state, battle, 0, human_force_flags_0201351d=human_flags)
    delegated = _battle_negotiation_primary_not_delegated(state, battle, 0)
    prompt_branch = bool(human_gate['value']) and bool(delegated['not_delegated'])
    if prompt_branch:
        if 'acceptance_confirm_result_080b0108' not in args:
            raise ValueError('0x08059654 player acceptance branch requires acceptance_confirm_result_080b0108')
        confirm = _battle_ai_required_u16(args['acceptance_confirm_result_080b0108'], '0x08059654 acceptance confirmation')
        success = confirm != 0
        city_gate = _battle_ai_city_candidate_exists_080ac458_selector5(state, battle) if success else {}
        if success and int(city_gate.get('value', 0)) == 0:
            success = False
            outcome = {'branch': 'player_confirm_accept_but_no_selector5_city', 'success': False, 'confirm_result': int(confirm), 'city_gate_080594c4': city_gate, 'rng_calls': ()}
        else:
            outcome = {'branch': 'player_confirm_accept' if success else 'player_confirm_reject', 'success': bool(success), 'confirm_result': int(confirm), 'city_gate_080594c4': city_gate, 'rng_calls': ()}
    else:
        if 'acceptance_confirm_result_080b0108' in args:
            raise ValueError('0x08059654 probability branch cannot take acceptance_confirm_result_080b0108')
        outcome = gba_battle_surrender_chance_080594f0(state, battle, envoy_id)
        success = bool(outcome['success'])
    presenter = _battle_negotiation_presenter_trace(0, success, envoy_id, 0)
    result_write: dict[str, Any] = {}
    settlement_rows: list[dict[str, Any]] = []
    if success:
        result_write = _battle_negotiation_write_result_bytes(battle, 1, 3, '0x08059654')
        current_city = _current_battle_city(state, battle)
        if current_city is None:
            raise ValueError('0x08059654 success requires current battle city')
        for officer, _unit in _battle_ai_mode_ring_rows_0803fe9c(state, battle, 0, include_active_head_bit_clear=False):
            member_actions = []
            member_moves = []
            for member in _battle_ai_linked_member_officers(state, officer):
                member_actions.append(_battle_negotiation_consume_action_0805c194(state, battle, member))
                member_moves.append(_project_battle_officer_to_strategic_city(state, member, current_city, _battle_ai_officer_owner_force_08006f48(member)))
            settlement_rows.append({'root_officer_id': int(getattr(officer, 'id', -1)), 'status_clear_tail_addr': GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR, 'member_action_consumes': tuple(member_actions), 'member_city_projections': tuple(member_moves)})
    return _battle_negotiation_persist(battle, {'ok': True, 'applied': bool(success), 'handler_addr': GBA_BATTLE_SURRENDER_HANDLER_ADDR, 'branch': 'success_apply' if success else 'negotiation_failed', 'actor_officer_id': int(actor_id), 'envoy_resolution_080592b0': envoy, 'action_consume_0805c194': action, 'human_gate_080401f4': human_gate, 'primary_delegated_gate': delegated, 'outcome': outcome, 'presenter': presenter, 'result_write': result_write, 'settlement_rows_0805eca4': tuple(settlement_rows), 'return_value': 0})


def gba_battle_open_city_handler_08059c64(
    state: Any,
    actor_id: int,
    explicit: Mapping[str, Any],
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    if battle is None or actor is None:
        raise ValueError('0x08059C64 requires materialized battle and actor')
    args = dict(explicit)
    allowed = {'envoy_resolution_080592b0', 'acceptance_confirm_result_080b0108', 'destination_city_id_080bf7d8', 'human_force_flags_0201351d'}
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f'0x08059C64 unsupported explicit inputs: {tuple(sorted(unknown))}')
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    actor_side = _battle_ai_side_from_mode_0803ff80(_battle_ai_battle_class_0805bc24(actor, actor_unit))
    mode = _battle_ai_battle_class_0805bc24(actor, actor_unit)
    envoy = gba_battle_negotiation_envoy_resolver_080592b0(state, battle, mode, 1, args.get('envoy_resolution_080592b0'))
    envoy_id = int(envoy['return_value_u16'])
    if envoy_id == 0xFFFF:
        if set(args) != {'envoy_resolution_080592b0'}:
            raise ValueError('0x08059C64 envoy-cancel branch accepts only envoy_resolution_080592b0')
        return _battle_negotiation_persist(battle, {'ok': True, 'applied': False, 'handler_addr': GBA_BATTLE_OPEN_CITY_HANDLER_ADDR, 'branch': 'envoy_cancel_0xffff', 'envoy_resolution_080592b0': envoy, 'action_consumed': False, 'return_value': 0})
    target_side = int(actor_side) ^ 1
    control_mode = 0 if int(actor_side) == 1 else 3
    human_flags = args.get('human_force_flags_0201351d')
    human_gate = _battle_negotiation_mode_human_gate_080401f4(state, battle, control_mode, human_force_flags_0201351d=human_flags)
    delegated = _battle_negotiation_primary_not_delegated(state, battle, target_side)
    prompt_branch = bool(human_gate['value']) and bool(delegated['not_delegated'])
    if prompt_branch:
        if 'acceptance_confirm_result_080b0108' not in args:
            raise ValueError('0x08059C64 player acceptance branch requires acceptance_confirm_result_080b0108')
        confirm = _battle_ai_required_u16(args['acceptance_confirm_result_080b0108'], '0x08059C64 acceptance confirmation')
        success = confirm != 0
        outcome = {'branch': 'player_confirm_accept' if success else 'player_confirm_reject', 'success': bool(success), 'confirm_result': int(confirm), 'rng_calls': ()}
    else:
        if 'acceptance_confirm_result_080b0108' in args:
            raise ValueError('0x08059C64 probability branch cannot take acceptance_confirm_result_080b0108')
        outcome = gba_battle_open_city_chance_080599e4(state, battle, envoy_id, actor_side)
        success = bool(outcome['success'])
    presenter = _battle_negotiation_presenter_trace(1, success, envoy_id, target_side)
    apply: dict[str, Any] = {}
    result_write: dict[str, Any] = {}
    if success:
        apply = _battle_negotiation_apply_open_08059a28(state, battle, destination_city_id_080bf7d8=args.get('destination_city_id_080bf7d8'), human_force_flags_0201351d=human_flags)
        result_write = _battle_negotiation_write_result_bytes(battle, 1, 2, '0x08059C64')
    elif 'destination_city_id_080bf7d8' in args:
        raise ValueError('0x08059C64 failure branch does not choose a destination city')
    action = _battle_negotiation_consume_action_0805c194(state, battle, actor)
    return _battle_negotiation_persist(battle, {'ok': True, 'applied': bool(success), 'handler_addr': GBA_BATTLE_OPEN_CITY_HANDLER_ADDR, 'branch': 'success_apply' if success else 'negotiation_failed', 'actor_officer_id': int(actor_id), 'actor_side': int(actor_side), 'envoy_resolution_080592b0': envoy, 'human_gate_080401f4': human_gate, 'primary_delegated_gate': delegated, 'outcome': outcome, 'presenter': presenter, 'apply_08059a28': apply, 'result_write': result_write, 'action_consume_0805c194': action, 'return_value': 0})


def gba_battle_peace_handler_0805a244(
    state: Any,
    actor_id: int,
    explicit: Mapping[str, Any],
) -> dict[str, Any]:
    battle = _battle(state)
    actor = _get_officer(state, int(actor_id))
    if battle is None or actor is None:
        raise ValueError('0x0805A244 requires materialized battle and actor')
    args = dict(explicit)
    allowed = {'payment_gold_080e2838', 'payment_food_080e2854', 'envoy_resolution_080592b0', 'acceptance_confirm_result_080b0108', 'destination_city_id_080bf7d8', 'human_force_flags_0201351d'}
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f'0x0805A244 unsupported explicit inputs: {tuple(sorted(unknown))}')
    if 'payment_gold_080e2838' not in args:
        raise ValueError('0x08059E58 requires payment_gold_080e2838')
    gold = _battle_ai_required_u16(args['payment_gold_080e2838'], '0x08059E58 gold payment')
    battle.negotiation_payment_gold_0200fdd6 = int(gold)
    if gold == 0xFFFF:
        if set(args) != {'payment_gold_080e2838'}:
            raise ValueError('0x08059E58 gold-cancel branch accepts only payment_gold_080e2838')
        return _battle_negotiation_persist(battle, {'ok': True, 'applied': False, 'handler_addr': GBA_BATTLE_PEACE_HANDLER_ADDR, 'branch': 'gold_payment_cancel_0xffff', 'payment_chooser_addr': GBA_BATTLE_PEACE_PAYMENT_CHOOSER_ADDR, 'action_consumed': False, 'return_value': 0})
    available_gold = int(gba_battle_side_local_gold_getter(state, 0)['value'])
    if gold > available_gold:
        raise ValueError(f'0x08059E58 gold payment {gold} exceeds side-0 gold {available_gold}')
    if 'payment_food_080e2854' not in args:
        raise ValueError('0x08059E58 requires payment_food_080e2854 after gold selection')
    food = _battle_ai_required_u16(args['payment_food_080e2854'], '0x08059E58 food payment')
    battle.negotiation_payment_food_0200fdd4 = int(food)
    if food == 0xFFFF:
        allowed_cancel = {'payment_gold_080e2838', 'payment_food_080e2854'}
        if set(args) != allowed_cancel:
            raise ValueError('0x08059E58 food-cancel branch accepts only the two payment inputs')
        return _battle_negotiation_persist(battle, {'ok': True, 'applied': False, 'handler_addr': GBA_BATTLE_PEACE_HANDLER_ADDR, 'branch': 'food_payment_cancel_0xffff', 'payment_chooser_addr': GBA_BATTLE_PEACE_PAYMENT_CHOOSER_ADDR, 'payment_gold': int(gold), 'action_consumed': False, 'return_value': 0})
    available_food = int(gba_battle_side_local_food_getter(state, 0)['value'])
    if food > available_food:
        raise ValueError(f'0x08059E58 food payment {food} exceeds side-0 food {available_food}')
    actor_unit = _battle_ai_live_unit_by_officer_id(battle, int(actor_id))
    mode = _battle_ai_battle_class_0805bc24(actor, actor_unit)
    envoy = gba_battle_negotiation_envoy_resolver_080592b0(state, battle, mode, 2, args.get('envoy_resolution_080592b0'))
    envoy_id = int(envoy['return_value_u16'])
    if envoy_id == 0xFFFF:
        allowed_cancel = {'payment_gold_080e2838', 'payment_food_080e2854', 'envoy_resolution_080592b0'}
        if set(args) != allowed_cancel:
            raise ValueError('0x0805A244 envoy-cancel branch contains inputs for unreachable later calls')
        return _battle_negotiation_persist(battle, {'ok': True, 'applied': False, 'handler_addr': GBA_BATTLE_PEACE_HANDLER_ADDR, 'branch': 'envoy_cancel_0xffff', 'payment_gold': int(gold), 'payment_food': int(food), 'envoy_resolution_080592b0': envoy, 'action_consumed': False, 'return_value': 0})
    human_flags = args.get('human_force_flags_0201351d')
    human_gate = _battle_negotiation_mode_human_gate_080401f4(state, battle, 3, human_force_flags_0201351d=human_flags)
    delegated = _battle_negotiation_primary_not_delegated(state, battle, 1)
    prompt_branch = bool(human_gate['value']) and bool(delegated['not_delegated'])
    if prompt_branch:
        if 'acceptance_confirm_result_080b0108' not in args:
            raise ValueError('0x0805A244 player acceptance branch requires acceptance_confirm_result_080b0108')
        confirm = _battle_ai_required_u16(args['acceptance_confirm_result_080b0108'], '0x0805A244 acceptance confirmation')
        success = confirm != 0
        outcome = {'branch': 'player_confirm_accept' if success else 'player_confirm_reject', 'success': bool(success), 'confirm_result': int(confirm), 'rng_calls': ()}
    else:
        if 'acceptance_confirm_result_080b0108' in args:
            raise ValueError('0x0805A244 probability branch cannot take acceptance_confirm_result_080b0108')
        outcome = gba_battle_peace_chance_08059f30(state, battle, envoy_id, gold, food)
        success = bool(outcome['success'])
    presenter = _battle_negotiation_presenter_trace(2, success, envoy_id, 1)
    apply: dict[str, Any] = {}
    result_write: dict[str, Any] = {}
    if success:
        result_write = _battle_negotiation_write_result_bytes(battle, 0, 6, '0x0805A244')
        apply = _battle_negotiation_apply_peace_0805a010(state, battle, gold, food, destination_city_id_080bf7d8=args.get('destination_city_id_080bf7d8'), human_force_flags_0201351d=human_flags)
    elif 'destination_city_id_080bf7d8' in args:
        raise ValueError('0x0805A244 failure branch does not choose a destination city')
    action = _battle_negotiation_consume_action_0805c194(state, battle, actor)
    return _battle_negotiation_persist(battle, {'ok': True, 'applied': bool(success), 'handler_addr': GBA_BATTLE_PEACE_HANDLER_ADDR, 'branch': 'success_apply' if success else 'negotiation_failed', 'actor_officer_id': int(actor_id), 'payment_chooser_addr': GBA_BATTLE_PEACE_PAYMENT_CHOOSER_ADDR, 'payment_gold': int(gold), 'payment_food': int(food), 'envoy_resolution_080592b0': envoy, 'human_gate_080401f4': human_gate, 'primary_delegated_gate': delegated, 'outcome': outcome, 'presenter': presenter, 'result_write': result_write, 'apply_0805a010': apply, 'action_consume_0805c194': action, 'return_value': 0})


def _battle_primary_ceasefire_handler_0805a528(
    state: Any,
    battle: Any,
    actor_id: int,
    call_args: Mapping[str, Any],
) -> dict[str, Any]:
    args = dict(call_args)
    availability, count, flags = _battle_primary_availability_trace(
        args.get('availability_trace_0805a3b8'),
        label='0x0805A3B8',
        slot_count=3,
    )
    base = {
        'handler_addr': 0x0805A528,
        'actor_officer_id': int(actor_id),
        'availability_0805a3b8': {
            'addr': GBA_BATTLE_CEASEFIRE_AVAILABILITY_ADDR,
            'return_value_u16': int(count),
            'availability_flags_u16': tuple(flags),
            'explicit_trace': availability,
        },
        'command_id_table_addr': GBA_BATTLE_CEASEFIRE_COMMAND_ID_TABLE_ADDR,
        'dispatch_table_addr': GBA_BATTLE_CEASEFIRE_DISPATCH_TABLE_ADDR,
        'command_ids_u16': tuple(GBA_BATTLE_CEASEFIRE_COMMAND_IDS),
        'dispatch_ptrs_thumb': tuple(GBA_BATTLE_CEASEFIRE_DISPATCH),
        'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[2], 'return_value': 0},
        'return_value': 0,
        'nested_handler_side_effects_excluded': True,
    }
    if count == 0:
        if set(args) != {'availability_trace_0805a3b8'}:
            raise ValueError('0x0805A528 no-available branch accepts only 0x0805A3B8 trace')
        return {**base, 'branch': 'no_available_ceasefire_message'}
    expected_keys = {
        'availability_trace_0805a3b8',
        'menu_local_xy_080363a8',
        'visible_choice_080bf360',
        'subhandler_call_trace_080cbb34',
        'executable_subhandler_call_080cbb34',
    }
    if set(args) - expected_keys:
        raise ValueError(f'0x0805A528 unsupported explicit inputs: {tuple(sorted(set(args) - expected_keys))}')
    local_xy = _battle_primary_require_local_xy(args.get('menu_local_xy_080363a8'), '0x0805A528/0x080363A8')
    choice = _battle_ai_required_u16(args.get('visible_choice_080bf360'), '0x0805A528 visible choice')
    raw_slot, scan = _battle_primary_visible_raw_slot(flags, choice, label='0x0805A528')
    base['menu_080bf360'] = {
        'addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_ADDR,
        'local_xy_s16': tuple(local_xy),
        'slot_count': 3,
        'availability_flags_u16': tuple(flags),
        'command_id_table_addr': GBA_BATTLE_CEASEFIRE_COMMAND_ID_TABLE_ADDR,
        'return_value_u16': int(choice),
        'visible_scan': tuple(scan),
    }
    if raw_slot is None:
        if args.get('subhandler_call_trace_080cbb34') is not None or args.get('executable_subhandler_call_080cbb34') is not None:
            raise ValueError('0x0805A528 cancel branch cannot include a nested handler call')
        return {**base, 'branch': 'menu_cancel_0xffff'}
    command_id = int(GBA_BATTLE_CEASEFIRE_COMMAND_IDS[raw_slot])
    dispatch_ptr = int(GBA_BATTLE_CEASEFIRE_DISPATCH[raw_slot])
    supplied = sum(
        value is not None
        for value in (
            args.get('subhandler_call_trace_080cbb34'),
            args.get('executable_subhandler_call_080cbb34'),
        )
    )
    if supplied != 1:
        raise ValueError('0x0805A528 selected slot requires exactly one explicit or executable nested handler')
    mode = 'explicit_trace'
    side_effects_excluded = True
    if args.get('executable_subhandler_call_080cbb34') is not None:
        child_args = args['executable_subhandler_call_080cbb34']
        if not isinstance(child_args, Mapping):
            raise ValueError('0x0805A528 executable nested handler call must be a mapping')
        handlers = {
            0: gba_battle_surrender_handler_08059654,
            1: gba_battle_open_city_handler_08059c64,
            2: gba_battle_peace_handler_0805a244,
        }
        lower = dict(handlers[int(raw_slot)](state, int(actor_id), child_args))
        if not bool(lower.get('ok', False)):
            raise ValueError(f'0x0805A528 nested negotiation handler rejected explicit inputs: {lower}')
        mode = 'executable_handler'
        side_effects_excluded = False
    else:
        lower = _battle_player_explicit_lower_trace(
            args.get('subhandler_call_trace_080cbb34'),
            '0x0805A528 selected negotiation handler',
        )
    lower = _battle_primary_nested_handler_consistency(
        lower,
        raw_slot=int(raw_slot),
        command_id=int(command_id),
        dispatch_ptr=int(dispatch_ptr),
        label='0x0805A528 nested handler',
    )
    return {
        **base,
        'branch': 'nested_negotiation_indirect_dispatch_return_zero',
        'selected_raw_slot': int(raw_slot),
        'selected_command_id': int(command_id),
        'selected_dispatch_ptr_thumb': int(dispatch_ptr),
        'nested_handler': {
            'indirect_call_addr': GBA_BATTLE_NESTED_MENU_INDIRECT_CALL_ADDR,
            'call_mode': str(mode),
            'trace': dict(lower),
            'handler_r0_ignored': True,
        },
        'nested_handler_side_effects_excluded': bool(side_effects_excluded),
    }


def _battle_primary_delegate_all_0804b3c4(
    state: Any,
    battle: Any,
    mode: int,
) -> dict[str, Any]:
    writes: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        int(mode),
        include_active_head_bit_clear=True,
    ):
        write = _battle_ai_set_linked_root_delegated_0805be58(
            state,
            battle,
            officer,
            unit,
            True,
        )
        rows.append({
            'officer_id': int(getattr(officer, 'id', 0xFFFF)),
            'next_officer_id_0805a890': int(_battle_ai_mode_next_0805a890(officer, unit)),
            'write_0805be58': dict(write),
        })
        writes.append(dict(write))
    return {
        'apply_addr': 0x0804B3C4,
        'mode': int(mode),
        'scan_rows': tuple(rows),
        'writes_0805be58': tuple(writes),
    }


def _battle_primary_delegate_handler_0804b5fc(
    state: Any,
    battle: Any,
    actor_id: int,
    call_args: Mapping[str, Any],
) -> dict[str, Any]:
    if set(call_args) != {'attempts_080bcc28'}:
        raise ValueError('0x0804B5FC requires only explicit attempts_080BCC28')
    attempts_value = call_args.get('attempts_080bcc28')
    if not isinstance(attempts_value, Iterable) or isinstance(
        attempts_value,
        (str, bytes, bytearray, memoryview, Mapping),
    ):
        raise ValueError('0x0804B5FC attempts_080BCC28 must be an iterable of mappings')
    rows: list[dict[str, Any]] = []
    for attempt_value in attempts_value:
        if not isinstance(attempt_value, Mapping):
            raise ValueError('0x0804B5FC each chooser attempt must be a mapping')
        attempt = dict(attempt_value)
        chooser_return = _battle_ai_required_u16(
            attempt.get('chooser_return_u16'),
            '0x0804B5FC 0x080BCC28 return',
        )
        row: dict[str, Any] = {'chooser_return_u16': int(chooser_return)}
        if chooser_return != 0:
            if set(attempt) != {'chooser_return_u16'}:
                raise ValueError('0x0804B5FC cancel attempt accepts only chooser_return_u16')
            row['branch'] = 'coordinate_chooser_cancel'
            rows.append(row)
            return {
                'handler_addr': 0x0804B5FC,
                'lower_addr': 0x0804B554,
                'actor_officer_id': int(actor_id),
                'attempts': tuple(rows),
                'branch': '0x0804b554_return_zero',
                'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[8], 'return_value': 0},
                'return_value': 0,
                'nested_handler_side_effects_excluded': False,
            }
        target_id = _battle_ai_required_u16(
            attempt.get('target_officer_id_0803df98'),
            '0x0804B5FC resolved target officer',
        )
        row['target_officer_id_0803df98'] = int(target_id)
        if target_id == 0xFFFF:
            if set(attempt) != {'chooser_return_u16', 'target_officer_id_0803df98'}:
                raise ValueError('0x0804B5FC sentinel target attempt has unsupported inputs')
            row['branch'] = 'resolved_target_0xffff'
            rows.append(row)
            return {
                'handler_addr': 0x0804B5FC,
                'lower_addr': 0x0804B554,
                'actor_officer_id': int(actor_id),
                'attempts': tuple(rows),
                'branch': '0x0804b554_return_zero',
                'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[8], 'return_value': 0},
                'return_value': 0,
                'nested_handler_side_effects_excluded': False,
            }
        target = _get_officer(state, int(target_id))
        target_unit = _battle_ai_live_unit_by_officer_id(battle, int(target_id))
        if target is None or target_unit is None:
            raise ValueError(f'0x0804B5FC target officer/unit {target_id} is not materialized')
        mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
        mode = int(mode_info.get('mode', -1))
        target_mode = _battle_ai_battle_class_0805bc24(target, target_unit)
        row['current_mode_0200f450_2'] = dict(mode_info)
        row['target_mode_0805bc24'] = int(target_mode)
        if target_mode != mode:
            if set(attempt) != {'chooser_return_u16', 'target_officer_id_0803df98'}:
                raise ValueError('0x0804B5FC mode-mismatch attempt has unsupported inputs')
            row['branch'] = 'target_mode_mismatch_return_zero_and_rebuild'
            rows.append(row)
            continue
        delegated = _battle_ai_linked_root_delegated_0805be20(
            state,
            battle,
            target,
            target_unit,
        )
        head_active = _battle_ai_head_active_0805bea8(target, target_unit)
        row['delegated_0805be20'] = dict(delegated)
        row['head_active_0805bea8'] = bool(head_active)
        if 'confirm_result_080b0108' not in attempt or not isinstance(attempt['confirm_result_080b0108'], bool):
            raise ValueError('0x0804B5FC actionable target requires boolean confirm_result_080b0108')
        if set(attempt) != {
            'chooser_return_u16',
            'target_officer_id_0803df98',
            'confirm_result_080b0108',
        }:
            raise ValueError('0x0804B5FC actionable target has unsupported explicit inputs')
        confirmed = bool(attempt['confirm_result_080b0108'])
        row['confirm_result_080b0108'] = bool(confirmed)
        if bool(delegated['value']):
            row['branch'] = 'delegated_cancel_prompt'
            if confirmed:
                row['write_0805be58'] = _battle_ai_set_linked_root_delegated_0805be58(
                    state,
                    battle,
                    target,
                    target_unit,
                    False,
                )
            rows.append(row)
            continue
        if bool(head_active):
            row['branch'] = 'head_active_all_delegate_prompt'
            if confirmed:
                row['all_delegate_0804b3c4'] = _battle_primary_delegate_all_0804b3c4(
                    state,
                    battle,
                    int(target_mode),
                )
                rows.append(row)
                return {
                    'handler_addr': 0x0804B5FC,
                    'lower_addr': 0x0804B554,
                    'actor_officer_id': int(actor_id),
                    'attempts': tuple(rows),
                    'branch': '0x0804b410_return_one_after_all_delegate',
                    'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[8], 'return_value': 1},
                    'return_value': 1,
                    'nested_handler_side_effects_excluded': False,
                }
            rows.append(row)
            continue
        row['branch'] = 'single_delegate_prompt_then_0x08040340'
        if confirmed:
            row['write_0805be58'] = _battle_ai_set_linked_root_delegated_0805be58(
                state,
                battle,
                target,
                target_unit,
                True,
            )
        no_eligible = gba_battle_current_mode_no_eligible_08040340(
            state,
            battle,
            int(mode),
            0,
        )
        row['no_eligible_08040340'] = dict(no_eligible)
        rows.append(row)
        result = int(no_eligible['return_value'])
        if result != 0:
            return {
                'handler_addr': 0x0804B5FC,
                'lower_addr': 0x0804B554,
                'actor_officer_id': int(actor_id),
                'attempts': tuple(rows),
                'branch': '0x08040340_nonzero_return_one',
                'native_return': {'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[8], 'return_value': 1},
                'return_value': 1,
                'nested_handler_side_effects_excluded': False,
            }
    raise ValueError('0x0804B5FC explicit chooser attempts exhausted before a native return')


def _battle_primary_trap_pairs(raw: bytes, start: int) -> tuple[tuple[int, int], ...]:
    pairs: list[tuple[int, int]] = []
    for index in range(5):
        x = int(raw[int(start) + index * 2])
        if x == 0xFF:
            continue
        y = int(raw[int(start) + index * 2 + 1])
        pairs.append((int(x), int(y)))
    return tuple(pairs)


def _battle_primary_handler_080cbb40(
    state: Any,
    battle: Any,
    command_id: int,
    call_args: Mapping[str, Any],
) -> dict[str, Any]:
    actor_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    if command_id == 0:
        return _battle_primary_strategy_handler_08056e5c(state, battle, actor_id, call_args)
    if command_id == 1:
        return _battle_primary_retreat_handler_08058ee8(state, battle, actor_id, call_args)
    if command_id == 2:
        return _battle_primary_ceasefire_handler_0805a528(state, battle, actor_id, call_args)
    if command_id == 3:
        if call_args:
            raise ValueError(f'0x080311A4 accepts no explicit inputs: {tuple(call_args)}')
        result = dict(gba_battle_fire_clear_shell(state, actor_id))
        if not bool(result.get('ok', False)):
            raise ValueError(f'0x080311A4 selected despite failed availability: {result}')
    elif command_id == 4:
        expected = {'chooser_return_080bcc28'}
        if not expected.issubset(call_args):
            raise ValueError('0x08032238 requires chooser_return_080bcc28')
        chooser_return = _battle_ai_required_u16(call_args.get('chooser_return_080bcc28'), '0x08032238 chooser return')
        if chooser_return != 0:
            if set(call_args) != expected:
                raise ValueError('0x08032238 cancel branch has unsupported explicit inputs')
            result = {'ok': True, 'branch': 'coordinate_chooser_cancel', 'chooser_return_u16': int(chooser_return)}
        else:
            required = expected | {'target_unit_officer_id_0803df98'}
            target_id = _battle_ai_required_u16(call_args.get('target_unit_officer_id_0803df98'), '0x08032238 target unit')
            if target_id == 0xFFFF:
                if set(call_args) != required:
                    raise ValueError('0x08032238 sentinel target branch has unsupported inputs')
                result = {'ok': True, 'branch': 'resolved_target_0xffff', 'target_unit_officer_id': 0xFFFF}
            else:
                required.add('target_member_officer_id_080bfab8')
                if set(call_args) != required:
                    raise ValueError('0x08032238 apply branch requires target unit and target member only')
                result = dict(gba_battle_defection_shell(
                    state,
                    actor_id,
                    target_unit_officer_id=int(target_id),
                    target_member_id=_battle_ai_required_u16(
                        call_args.get('target_member_officer_id_080bfab8'),
                        '0x08032238 target member',
                    ),
                ))
                if not bool(result.get('ok', False)):
                    raise ValueError(f'0x08032238 selected target does not reach 0x08031D80 apply: {result}')
    elif command_id == 5:
        actor = _get_officer(state, actor_id)
        actor_unit = _battle_ai_live_unit_by_officer_id(battle, actor_id)
        delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, actor, actor_unit)
        gate = _battle_ai_current_officer_gate_0805c5dc(state, battle, actor)
        needs_confirm = not bool(delegated['value']) and bool(gate.get('value', False))
        if needs_confirm:
            if set(call_args) != {'confirm_result_080b0108'} or not isinstance(call_args.get('confirm_result_080b0108'), bool):
                raise ValueError('0x080323C4 confirmation branch requires one boolean confirm_result_080b0108')
            if not bool(call_args['confirm_result_080b0108']):
                result = {
                    'ok': True,
                    'branch': '0x080b0108_confirmation_zero',
                    'delegated_0805be20': dict(delegated),
                    'current_officer_gate_0805c5dc': dict(gate),
                }
            else:
                result = dict(gba_battle_gate_repair_shell(state, actor_id))
        else:
            if call_args:
                raise ValueError('0x080323C4 no-confirmation branch accepts no explicit inputs')
            result = dict(gba_battle_gate_repair_shell(state, actor_id))
        if not bool(result.get('ok', False)):
            raise ValueError(f'0x080323C4 selected despite failed availability: {result}')
    elif command_id == 6:
        if 'chooser_return_080bcc28' not in call_args:
            raise ValueError('0x08032A94 requires chooser_return_080bcc28')
        chooser_return = _battle_ai_required_u16(call_args.get('chooser_return_080bcc28'), '0x08032A94 chooser return')
        if chooser_return != 0:
            if set(call_args) != {'chooser_return_080bcc28'}:
                raise ValueError('0x08032A94 cancel branch has unsupported explicit inputs')
            result = {'ok': True, 'branch': 'coordinate_chooser_cancel', 'chooser_return_u16': int(chooser_return)}
        else:
            if set(call_args) != {'chooser_return_080bcc28', 'target_officer_id_0803df98'}:
                raise ValueError('0x08032A94 apply branch requires one resolved target officer')
            target_id = _battle_ai_required_u16(call_args.get('target_officer_id_0803df98'), '0x08032A94 target officer')
            if target_id == 0xFFFF:
                result = {'ok': True, 'branch': 'resolved_target_0xffff', 'target_officer_id': 0xFFFF}
            else:
                result = dict(gba_battle_taunt_shell(state, actor_id, target_id=int(target_id)))
                if not bool(result.get('ok', False)):
                    raise ValueError(f'0x08032A94 selected target does not reach 0x08032A54 apply: {result}')
    elif command_id == 7:
        if set(call_args) != {'attempts_080bcc28'}:
            raise ValueError('0x0804B338 requires only attempts_080bcc28')
        attempts = call_args.get('attempts_080bcc28')
        if not isinstance(attempts, Iterable) or isinstance(attempts, (str, bytes, bytearray, memoryview, Mapping)):
            raise ValueError('0x0804B338 attempts must be an iterable of mappings')
        rows: list[dict[str, Any]] = []
        for attempt_value in attempts:
            if not isinstance(attempt_value, Mapping):
                raise ValueError('0x0804B338 each attempt must be a mapping')
            attempt = dict(attempt_value)
            chooser_return = _battle_ai_required_u16(attempt.get('chooser_return_u16'), '0x0804B338 chooser return')
            row = {'chooser_return_u16': int(chooser_return)}
            if chooser_return != 0:
                if set(attempt) != {'chooser_return_u16'}:
                    raise ValueError('0x0804B338 cancel attempt has unsupported inputs')
                row['branch'] = 'coordinate_chooser_cancel'
                rows.append(row)
                break
            target_id = _battle_ai_required_u16(attempt.get('target_officer_id_0803df98'), '0x0804B338 target officer')
            row['target_officer_id_0803df98'] = int(target_id)
            if target_id == 0xFFFF:
                if set(attempt) != {'chooser_return_u16', 'target_officer_id_0803df98'}:
                    raise ValueError('0x0804B338 sentinel attempt has unsupported inputs')
                row['branch'] = 'resolved_target_0xffff'
                rows.append(row)
                break
            if set(attempt) != {'chooser_return_u16', 'target_officer_id_0803df98', 'viewer_return_0804b2fc'}:
                raise ValueError('0x0804B338 selected target requires viewer_return_0804b2fc')
            viewer_return = _battle_ai_required_u16(attempt.get('viewer_return_0804b2fc'), '0x0804B338 viewer return')
            row['viewer_return_0804b2fc'] = int(viewer_return)
            row['branch'] = 'viewer_nonzero_exit' if viewer_return != 0 else 'viewer_zero_rebuild'
            rows.append(row)
            if viewer_return != 0:
                break
        else:
            raise ValueError('0x0804B338 attempts exhausted before native exit')
        result = {'ok': True, 'branch': rows[-1]['branch'], 'attempts': tuple(rows), 'presentation_only': True}
    elif command_id == 8:
        return _battle_primary_delegate_handler_0804b5fc(state, battle, actor_id, call_args)
    elif command_id == 9:
        raw = getattr(battle, 'gba_current_city_work_raw', b'')
        if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != 0x64:
            raise ValueError('0x0804B614 requires exact 0x64-byte current-city work')
        raw_b = bytes(raw)
        mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
        mode = int(mode_info.get('mode', -1))
        side = _battle_ai_side_from_mode_0803ff80(mode)
        if side == 1:
            if call_args:
                raise ValueError('0x0804B614 side-1 nearby-hint branch accepts no explicit inputs')
            result = {
                'ok': True,
                'branch': '0x0803ff80_return_one_current_city_work_3c_3d',
                'mode_0200f450_2': dict(mode_info),
                'side_0803ff80': int(side),
                'hint_pairs': _battle_primary_trap_pairs(raw_b, 0x3C),
                'presentation_only': True,
            }
        else:
            if 'predicate_return_0803fe74' not in call_args:
                raise ValueError('0x0804B614 non-side-1 branch requires predicate_return_0803fe74')
            predicate = _battle_ai_required_u16(call_args.get('predicate_return_0803fe74'), '0x0804B614 0x0803FE74 return')
            if predicate != 0:
                if set(call_args) != {'predicate_return_0803fe74', 'coordinate_0803e4c4'}:
                    raise ValueError('0x0804B614 0x0803FE74 nonzero branch requires coordinate_0803e4c4')
                coordinate = _battle_primary_require_local_xy(call_args.get('coordinate_0803e4c4'), '0x0804B614/0x0803E4C4')
                result = {
                    'ok': True,
                    'branch': '0x0803fe74_nonzero_single_coordinate',
                    'mode_0200f450_2': dict(mode_info),
                    'side_0803ff80': int(side),
                    'predicate_return_0803fe74': int(predicate),
                    'hint_pairs': () if int(coordinate[0]) == 0xFF else (tuple(coordinate),),
                    'presentation_only': True,
                }
            else:
                if set(call_args) != {'predicate_return_0803fe74'}:
                    raise ValueError('0x0804B614 0x0803FE74 zero branch has unsupported inputs')
                result = {
                    'ok': True,
                    'branch': '0x0803fe74_zero_current_city_work_32_33',
                    'mode_0200f450_2': dict(mode_info),
                    'side_0803ff80': int(side),
                    'predicate_return_0803fe74': 0,
                    'hint_pairs': _battle_primary_trap_pairs(raw_b, 0x32),
                    'presentation_only': True,
                }
    elif command_id == 10:
        active = _battle_ai_mode_active_head_count_08040ac0(state, battle, 0, include_active_head_bit_clear=False)
        mode0 = _battle_ai_mode_ring_trace_08040834(state, battle, 0, include_active_head_bit_clear=False)
        active_count = int(active.get('count', 0))
        mode0_count = int(mode0.get('count', 0))
        base = {
            'ok': True,
            'active_count_08040ac0': dict(active),
            'mode0_count_08040834': dict(mode0),
        }
        if active_count > 9 or mode0_count > 4:
            if call_args:
                raise ValueError('0x0804BAC4 capacity reject branch accepts no explicit inputs')
            result = {**base, 'branch': 'capacity_gt_9_or_mode0_gt_4_message'}
        else:
            city = _current_battle_city(state, battle)
            primary, _primary_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, 0)
            if city is None or primary is None:
                raise ValueError('0x0804BAC4 requires current city and mode-0 primary officer')
            plan = _battle_ai_appear_plan(state, battle, primary, city, 0)
            placement = _battle_ai_deploy_available_0803dd7c(
                state,
                battle,
                primary,
                plan,
                _occupied_cells(state, battle),
            )
            base['primary_officer_id_0803fe9c'] = int(getattr(primary, 'id', 0xFFFF))
            base['primary_placement_0803dd7c'] = dict(placement)
            if not bool(placement.get('available', False)):
                if call_args:
                    raise ValueError('0x0804BAC4 no-placement reject branch accepts no explicit inputs')
                result = {**base, 'branch': '0x0803dd7c_zero_no_placement_message'}
            else:
                if 'waiting_officer_ids_0800a9e4' not in call_args:
                    raise ValueError('0x0804BAC4 candidate branch requires waiting_officer_ids_0800a9e4')
                raw_candidates = call_args.get('waiting_officer_ids_0800a9e4')
                if not isinstance(raw_candidates, Sequence) or isinstance(raw_candidates, (str, bytes, bytearray, memoryview)):
                    raise ValueError('0x0804BAC4 waiting officer ids must be an explicit sequence')
                candidates = tuple(
                    _battle_ai_required_u16(value, '0x0804BAC4 waiting officer id')
                    for value in tuple(raw_candidates)
                )
                scan: list[dict[str, Any]] = []
                filtered: list[int] = []
                for officer_id in candidates:
                    officer = _get_officer(state, int(officer_id))
                    if officer is None:
                        raise ValueError(f'0x0804BAC4 waiting officer {officer_id} is not materialized')
                    rejected = _battle_ai_officer_flag_08007ab4(officer, 0x80)
                    scan.append({'officer_id': int(officer_id), 'flag_0x80_08007ab4': bool(rejected), 'accepted': not bool(rejected)})
                    if not rejected:
                        filtered.append(int(officer_id))
                base['waiting_list_0800a9e4'] = {
                    'selector': 0x10,
                    'city_id': int(getattr(city, 'id', 0xFF)),
                    'explicit_officer_ids': tuple(candidates),
                    'filter_scan_08007ab4': tuple(scan),
                    'filtered_officer_ids': tuple(filtered),
                }
                if not filtered:
                    if set(call_args) != {'waiting_officer_ids_0800a9e4'}:
                        raise ValueError('0x0804BAC4 empty-candidate branch has unsupported inputs')
                    result = {**base, 'branch': 'filtered_candidate_list_empty_message'}
                else:
                    if set(call_args) != {'waiting_officer_ids_0800a9e4', 'editor_call_trace_0804b7f4'}:
                        raise ValueError('0x0804BAC4 nonempty branch requires explicit editor_call_trace_0804b7f4')
                    editor = _battle_player_explicit_lower_trace(
                        call_args.get('editor_call_trace_0804b7f4'),
                        '0x0804BAC4 0x0804B7F4 editor',
                    )
                    result = {
                        **base,
                        'branch': 'candidate_list_to_0x0804b7f4_return_zero',
                        'editor_0804b7f4': {
                            'addr': 0x0804B7F4,
                            'args': (tuple(filtered), int(active_count), int(mode0_count)),
                            'explicit_trace': dict(editor),
                            'side_effects_excluded': True,
                        },
                        'nested_handler_side_effects_excluded': True,
                    }
    else:
        raise ValueError(f'0x08032EF0 primary command id out of range: {command_id}')
    result = dict(result)
    result.setdefault('handler_addr', int(GBA_BATTLE_PRIMARY_COMMAND_CODE_ENTRIES[command_id]))
    result.setdefault('actor_officer_id', int(actor_id))
    result.setdefault('native_return', {
        'source': GBA_BATTLE_PRIMARY_HANDLER_NATIVE_RETURN_SOURCES[command_id],
        'return_value': 0,
    })
    result.setdefault('return_value', 0)
    result.setdefault('nested_handler_side_effects_excluded', False)
    return result


def gba_battle_primary_command_dispatcher_08032ef0(
    state: Any,
    battle: Any,
    *,
    availability_trace_08032c24: Mapping[str, Any],
    menu_local_xy_080363a8: Sequence[int],
    visible_choices_080bf360: Iterable[int],
    handler_call_trace_080cbb40: Mapping[str, Any] | None = None,
    executable_handler_call_080cbb40: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute ``0x08032EF0`` menu mapping, rebuild and indirect-call bridge.

    Availability and UI selection remain explicit lower inputs.  The exact
    command-id ``1`` reject gate executes from state.  Individual command
    handlers may be supplied as one explicit trace or execute their closed
    top-level wrapper.  The dispatcher epilogue pops its saved LR into ``r0``;
    handler ``r0`` is recorded but is not a dispatcher semantic return.
    """
    if battle is None:
        raise ValueError('0x08032EF0 requires a materialized BattleState')
    if not isinstance(availability_trace_08032c24, Mapping):
        raise ValueError('0x08032EF0 requires explicit 0x08032C24 availability trace')
    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    selected = _get_officer(state, selected_id)
    selected_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if selected is None or selected_unit is None:
        raise ValueError(f'0x08032EF0 requires selected officer/unit {selected_id}')
    selected_xy = _unit_xy(selected, selected_unit)
    if not gba_battle_route_valid_cell(*selected_xy):
        raise ValueError(f'0x08032EF0 selected officer has invalid xy {selected_xy}')

    if menu_local_xy_080363a8 is None:
        raise ValueError('0x08032EF0 requires explicit 0x080363A8 local coordinates')
    local_xy_values = tuple(menu_local_xy_080363a8)
    if len(local_xy_values) != 2:
        raise ValueError('0x08032EF0 requires exactly two 0x080363A8 local coordinates')
    local_xy = (
        _battle_player_required_s16(local_xy_values[0], '0x080363A8 local x'),
        _battle_player_required_s16(local_xy_values[1], '0x080363A8 local y'),
    )
    availability = dict(availability_trace_08032c24)
    count = _battle_ai_required_u16(
        availability.get('return_value'),
        '0x08032C24 available-entry count',
    )
    flags_value = availability.get('availability_flags_u16')
    if not isinstance(flags_value, Sequence) or isinstance(
        flags_value,
        (str, bytes, bytearray, memoryview),
    ):
        raise ValueError('0x08032C24 explicit trace requires 11 availability_flags_u16')
    flags = tuple(
        _battle_ai_required_u16(value, '0x08032C24 availability flag')
        for value in tuple(flags_value)
    )
    if len(flags) != len(GBA_BATTLE_PRIMARY_COMMAND_IDS):
        raise ValueError(f'0x08032C24 availability table must have 11 entries, got {len(flags)}')
    available_count = sum(1 for value in flags if value != 0)
    if count != available_count:
        raise ValueError(
            f'0x08032C24 count/table mismatch: return {count}, nonzero flags {available_count}'
        )
    if flags[0] == 0 or flags[1] == 0:
        raise ValueError('0x08032C24 slots 0 and 1 are ROM-confirmed always available')
    if visible_choices_080bf360 is None:
        raise ValueError('0x08032EF0 requires explicit 0x080BF360 visible choices')
    choice_iter = iter(visible_choices_080bf360)
    trace: dict[str, Any] = {
        'dispatcher_addr': GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_ADDR,
        'direct_caller_addr': GBA_BATTLE_OCCUPIED_TARGET_RESOLVER_ADDR,
        'selected_officer_id': int(selected_id),
        'selected_xy_0805a780': tuple(int(value) for value in selected_xy),
        'menu_local_xy_080363a8': {
            'transform_addr': GBA_BATTLE_PRIMARY_COMMAND_LOCAL_XY_ADDR,
            'input_grid_xy': tuple(int(value) for value in selected_xy),
            'output_local_xy_s16': tuple(int(value) for value in local_xy),
            'explicit_lower_input': True,
        },
        'availability_08032c24': {
            'builder_addr': GBA_BATTLE_PRIMARY_COMMAND_AVAILABILITY_ADDR,
            'args': (int(selected_id), 'out_flags[11]'),
            'return_value_u16': int(count),
            'availability_flags_u16': tuple(int(value) for value in flags),
            'explicit_trace': availability,
        },
        'command_id_table_addr': GBA_BATTLE_PRIMARY_COMMAND_ID_TABLE_ADDR,
        'command_ids_u16': tuple(GBA_BATTLE_PRIMARY_COMMAND_IDS),
        'dispatch_table_addr': GBA_BATTLE_PRIMARY_COMMAND_DISPATCH_TABLE_ADDR,
        'dispatch_ptrs_thumb': tuple(GBA_BATTLE_PRIMARY_COMMAND_DISPATCH),
        'rows': (),
        'direct_selected_readiness_or_action_end_write_called': False,
        'direct_position_facing_or_target_write_called': False,
        'direct_hit_damage_contact_or_terrain_apply_called': False,
        'direct_route_work_cleanup_called': False,
        'direct_runtime_a_or_b_write_called': False,
        'direct_battle_global_write_called': False,
        'handler_side_effects_excluded': True,
        'native_return': {
            'semantic_result': False,
            'source': 'saved_lr_popped_into_r0_at_0x0803302e',
            'only_direct_call_site': 0x0804BC7A,
            'return_value': GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_RETURN_THUMB,
        },
    }
    rows: list[dict[str, Any]] = []
    visible_seed = 0
    while True:
        try:
            choice_value = next(choice_iter)
        except StopIteration as exc:
            raise ValueError('0x08032EF0 requires another explicit 0x080BF360 visible choice') from exc
        choice = _battle_ai_required_u16(choice_value, '0x080BF360 visible choice')
        row: dict[str, Any] = {
            'menu_080bf360': {
                'addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_ADDR,
                'menu_object_addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_OBJECT_ADDR,
                'local_x_s16': int(local_xy[0]),
                'local_y_s16': int(local_xy[1]),
                'slot_count': 11,
                'availability_flags_u16': tuple(int(value) for value in flags),
                'command_id_table_addr': GBA_BATTLE_PRIMARY_COMMAND_ID_TABLE_ADDR,
                'mode': 1,
                'visible_seed_u16': int(visible_seed),
                'return_value_u16': int(choice),
            },
            'menu_close_080bc254': {
                'addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_CLOSE_ADDR,
                'menu_object_addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_OBJECT_ADDR,
            },
            'visible_choice_u16': int(choice),
            'visible_scan': (),
            'command_id_u16': None,
            'predispatch_08032b44': {},
            'handler_dispatch': {},
        }
        visible_seed = int(choice)
        if choice == 0xFFFF:
            row['branch'] = 'menu_cancel_0xffff'
            rows.append(row)
            trace['rows'] = tuple(rows)
            trace['return_reason'] = 'menu_cancel_0xffff'
            trace['return_value'] = GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_RETURN_THUMB
            return _battle_player_persist_primary_command_dispatch(battle, trace)

        scan: list[dict[str, Any]] = []
        visible_index = 0
        command_id: int | None = None
        for slot, flag in enumerate(flags):
            enabled = flag != 0
            scan_row = {
                'slot': int(slot),
                'enabled': bool(enabled),
                'visible_index': int(visible_index) if enabled else None,
                'selected': bool(enabled and visible_index == choice),
            }
            scan.append(scan_row)
            if enabled and visible_index == choice:
                command_id = int(slot)
                break
            if enabled:
                visible_index += 1
        row['visible_scan'] = tuple(scan)
        if command_id is None:
            raise ValueError(
                f'0x080BF360 visible choice {choice} has no enabled command among {available_count}'
            )
        row['command_id_u16'] = int(command_id)
        predispatch = gba_battle_primary_command_predispatch_08032b44(
            state,
            battle,
            command_id,
        )
        row['predispatch_08032b44'] = dict(predispatch)
        if int(predispatch['return_value']) == 0:
            row['branch'] = 'command_1_predispatch_reject_rebuild'
            rows.append(row)
            continue

        expected_ptr = int(GBA_BATTLE_PRIMARY_COMMAND_DISPATCH[command_id])
        supplied_modes = sum(
            value is not None
            for value in (
                handler_call_trace_080cbb40,
                executable_handler_call_080cbb40,
            )
        )
        if supplied_modes != 1:
            raise ValueError(
                '0x08032EF0 selected command requires exactly one explicit trace '
                'or executable handler call'
            )
        handler_before: dict[str, Any] | None = None
        handler_after: dict[str, Any] | None = None
        if executable_handler_call_080cbb40 is not None:
            if not isinstance(executable_handler_call_080cbb40, Mapping):
                raise ValueError('0x08032EF0 executable handler call must be a mapping')
            handler_before = _battle_enemy_handler_state_snapshot(state, battle)
            handler = _battle_primary_handler_080cbb40(
                state,
                battle,
                int(command_id),
                dict(executable_handler_call_080cbb40),
            )
            handler_after = _battle_enemy_handler_state_snapshot(state, battle)
            handler_mode = 'executable_handler_080cbb40'
            trace['handler_side_effects_excluded'] = bool(
                dict(handler).get('nested_handler_side_effects_excluded', False)
            )
        else:
            handler = _battle_player_explicit_lower_trace(
                handler_call_trace_080cbb40,
                '0x08032EF0 selected command handler',
            )
            handler_mode = 'explicit_trace'
        handler = dict(handler)
        handler.setdefault('slot_index', int(command_id))
        handler.setdefault('command_id', int(command_id))
        handler.setdefault('dispatch_ptr', int(expected_ptr))
        handler.setdefault('selected_officer_id', int(selected_id))
        if 'command_id' in handler and int(handler['command_id']) != command_id:
            raise ValueError(
                f'0x08032EF0 handler command mismatch: {handler["command_id"]} != {command_id}'
            )
        if 'dispatch_ptr' in handler and int(handler['dispatch_ptr']) != expected_ptr:
            raise ValueError(
                f'0x08032EF0 handler pointer mismatch: {handler["dispatch_ptr"]!r} != '
                f'0x{expected_ptr:08X}'
            )
        if handler_before is not None and handler_after is not None:
            state_diff = _battle_enemy_handler_snapshot_diff(handler_before, handler_after)
            handler['state_diff'] = dict(state_diff)
            before_units = dict(state_diff['unit_state_before'])
            after_units = dict(state_diff['unit_state_after'])
            unit_ids = set(before_units) | set(after_units)
            readiness_or_end_changed = any(
                before_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[4:6]
                != after_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[4:6]
                for officer_id in unit_ids
            )
            troops_changed = any(
                before_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[3]
                != after_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[3]
                for officer_id in unit_ids
            )
            trace['direct_selected_readiness_or_action_end_write_called'] = bool(
                readiness_or_end_changed
            )
            trace['direct_position_facing_or_target_write_called'] = not bool(
                state_diff['position_facing_unchanged']
            )
            trace['direct_hit_damage_contact_or_terrain_apply_called'] = bool(
                troops_changed or state_diff['current_city_work_changed_offsets']
            )
            trace['direct_route_work_cleanup_called'] = not bool(state_diff['route_work_unchanged'])
            trace['direct_runtime_a_or_b_write_called'] = bool(
                state_diff['runtime_a_changed_offsets'] or state_diff['runtime_b_changed_offsets']
            )
            trace['direct_battle_global_write_called'] = bool(
                state_diff['battle_global_changed_offsets']
            )
            trace['direct_rng_called'] = bool(state_diff['rng_changed'])
        row['branch'] = 'handler_indirect_dispatch_return'
        row['handler_dispatch'] = {
            'dispatch_table_addr': GBA_BATTLE_PRIMARY_COMMAND_DISPATCH_TABLE_ADDR,
            'command_id': int(command_id),
            'dispatch_ptr_thumb': int(expected_ptr),
            'indirect_call_addr': GBA_BATTLE_PRIMARY_COMMAND_INDIRECT_CALL_ADDR,
            'call_mode': str(handler_mode),
            'trace': dict(handler),
            'explicit_trace': dict(handler) if handler_mode == 'explicit_trace' else {},
            'handler_r0_ignored_by_dispatcher_epilogue': True,
            'handler_return_value_if_recorded': (
                int(handler['return_value']) & 0xFFFFFFFF
                if 'return_value' in handler else None
            ),
        }
        rows.append(row)
        trace['rows'] = tuple(rows)
        trace['selected_command_id'] = int(command_id)
        trace['selected_dispatch_ptr_thumb'] = int(expected_ptr)
        trace['return_reason'] = 'saved_lr_popped_into_r0_at_0x0803302e'
        trace['return_value'] = GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_RETURN_THUMB
        return _battle_player_persist_primary_command_dispatch(battle, trace)


def _battle_player_persist_enemy_target_menu_dispatch(
    battle: Any,
    trace: Mapping[str, Any],
) -> dict[str, Any]:
    record = dict(trace)
    battle.last_player_enemy_target_menu_dispatch = record
    history = list(getattr(battle, 'player_enemy_target_menu_dispatch_history', []) or [])
    history.append(record)
    battle.player_enemy_target_menu_dispatch_history = history[-32:]
    return record


def _battle_enemy_handler_state_snapshot(state: Any, battle: Any) -> dict[str, Any]:
    unit_state: dict[int, tuple[int, int, int, int, int, int]] = {}
    for unit in list(getattr(battle, 'units', ()) or ()):
        officer_id = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        officer = _get_officer(state, officer_id)
        if officer is None:
            continue
        x, y = _unit_xy(officer, unit)
        unit_state[officer_id] = (
            x,
            y,
            int(getattr(unit, 'facing', getattr(officer, 'battle_facing', -1))),
            _troops(officer, unit),
            int(getattr(officer, 'battle_runtime_b16', -1)),
            int(getattr(officer, 'battle_runtime_flags1a', -1)),
        )
    rng_seed_getter = getattr(rng, 'get_seed32', None)
    rng_seed = int(rng_seed_getter()) if callable(rng_seed_getter) else None
    city_state: dict[int, tuple[bytes, tuple[int, ...]]] = {}
    for city in list(getattr(state, 'cities', ()) or ()):
        if city is None:
            continue
        city_id = int(getattr(city, 'id', -1))
        if city_id < 0:
            continue
        city_state[city_id] = (
            bytes(getattr(city, 'gba_runtime_raw_record', b'') or b''),
            tuple(int(value) for value in list(getattr(city, 'stationed_officers', ()) or ())),
        )
    return {
        'runtime_a': bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b''),
        'runtime_b': bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b''),
        'city_table': bytes(getattr(state, 'gba_city_runtime_table_raw', b'') or b''),
        'city_state': city_state,
        'battle_global': bytes(getattr(state, 'gba_global_02013500_raw', b'') or b''),
        'current_city_work': bytes(getattr(battle, 'gba_current_city_work_raw', b'') or b''),
        'current_battle_work': bytes(getattr(battle, 'gba_current_battle_work_raw', b'') or b''),
        'init_work': bytes(getattr(battle, 'battle_template_init_block', b'') or b''),
        'route_work': (
            tuple(getattr(battle, 'route_score_grid', ()) or ()),
            tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
            dict(getattr(battle, 'route_work_snapshot', {}) or {}),
            dict(getattr(battle, 'last_route_build', {}) or {}),
        ),
        'unit_state': unit_state,
        'rng_seed': rng_seed,
    }


def _battle_enemy_handler_snapshot_diff(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> dict[str, Any]:
    def changed_offsets(left: Any, right: Any) -> tuple[int, ...]:
        left_b = bytes(left)
        right_b = bytes(right)
        if len(left_b) != len(right_b):
            return tuple(range(max(len(left_b), len(right_b))))
        return tuple(index for index, pair in enumerate(zip(left_b, right_b)) if pair[0] != pair[1])

    before_units = dict(before['unit_state'])
    after_units = dict(after['unit_state'])
    before_cities = dict(before['city_state'])
    after_cities = dict(after['city_state'])
    changed_city_ids = tuple(
        city_id
        for city_id in sorted(set(before_cities) | set(after_cities))
        if before_cities.get(city_id) != after_cities.get(city_id)
    )
    changed_units = tuple(
        officer_id
        for officer_id in sorted(set(before_units) | set(after_units))
        if before_units.get(officer_id) != after_units.get(officer_id)
    )
    return {
        'runtime_a_changed_offsets': changed_offsets(before['runtime_a'], after['runtime_a']),
        'runtime_b_changed_offsets': changed_offsets(before['runtime_b'], after['runtime_b']),
        'city_table_changed_offsets': changed_offsets(before['city_table'], after['city_table']),
        'changed_city_ids': changed_city_ids,
        'changed_city_state': {
            city_id: {
                'raw_before': before_cities.get(city_id, (b'', ()))[0],
                'raw_after': after_cities.get(city_id, (b'', ()))[0],
                'stationed_officer_ids_before': before_cities.get(city_id, (b'', ()))[1],
                'stationed_officer_ids_after': after_cities.get(city_id, (b'', ()))[1],
            }
            for city_id in changed_city_ids
        },
        'battle_global_changed_offsets': changed_offsets(before['battle_global'], after['battle_global']),
        'current_city_work_changed_offsets': changed_offsets(before['current_city_work'], after['current_city_work']),
        'current_battle_work_changed_offsets': changed_offsets(before['current_battle_work'], after['current_battle_work']),
        'init_work_changed_offsets': changed_offsets(before['init_work'], after['init_work']),
        'route_work_unchanged': before['route_work'] == after['route_work'],
        'unit_state_before': before_units,
        'unit_state_after': after_units,
        'changed_unit_ids': changed_units,
        'position_facing_unchanged': {
            key: value[:3] for key, value in before_units.items()
        } == {
            key: value[:3] for key, value in after_units.items()
        },
        'rng_seed_before': before['rng_seed'],
        'rng_seed_after': after['rng_seed'],
        'rng_changed': (
            before['rng_seed'] is not None
            and after['rng_seed'] is not None
            and before['rng_seed'] != after['rng_seed']
        ),
    }


def _battle_enemy_duel_handler_0802b3b8(
    state: Any,
    battle: Any,
    actor_id: int,
    target_id: int,
    *,
    challenge_accepted_0802afbc: bool,
) -> dict[str, Any]:
    if not bool(challenge_accepted_0802afbc):
        return {
            'ok': True,
            'family': 'duel_0x0802B3B9',
            'actor_officer_id': int(actor_id),
            'target_officer_id': int(target_id),
            'branch': '0x0802afbc_return_zero',
            'challenge_accepted_0802afbc': False,
            'init_active_writes_080bb660': (),
            'init_summary_rebuild_080bb7c8': {},
        }
    result = dict(
        gba_battle_duel_challenge_shell(
            state,
            int(actor_id),
            target_id=int(target_id),
        )
    )
    if not bool(result.get('ok', False)):
        raise ValueError(
            '0x0802B3B8 explicit nonzero 0x0802AFBC result conflicts with '
            f'Python duel resolver: {result.get("blocked_reason", "unknown")}'
        )
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    mode = int(mode_info.get('mode', -1))
    if not 0 <= mode <= 5:
        raise ValueError('0x0802B3B8 requires current battle mode 0..5 after accepted duel')
    mode_rows = _battle_ai_mode_ring_rows_0803fe9c(
        state,
        battle,
        mode,
        include_active_head_bit_clear=True,
    )
    writes: list[dict[str, Any]] = []
    scans: list[dict[str, Any]] = []
    for officer, unit in mode_rows:
        delegated = _battle_ai_linked_root_delegated_0805be20(state, battle, officer, unit)
        root, _root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, officer, unit)
        if root is None:
            raise ValueError(f'0x0802B3B8 mode row lacks linked root {root_id}')
        readiness = int(getattr(root, 'battle_runtime_b16', -1))
        apply_active = not bool(delegated['value']) and readiness != 0
        scan = {
            'officer_id': int(getattr(officer, 'id', -1)),
            'next_officer_id_0805a890': _battle_ai_mode_next_0805a890(officer, unit),
            'delegated_0805be20': delegated,
            'linked_root_officer_id': int(root_id),
            'readiness_0805b044': readiness,
            'apply_active_080bb660': bool(apply_active),
        }
        scans.append(scan)
        if apply_active:
            writes.append(
                gba_battle_apply_init_entry_active_write(
                    state,
                    battle,
                    int(getattr(officer, 'id', -1)),
                    active=True,
                )
            )
    summary = gba_battle_apply_init_active_summary_rebuild(state, battle)
    result.update({
        'branch': '0x0802afbc_nonzero_then_mode_ring_refresh',
        'challenge_accepted_0802afbc': True,
        'current_mode_0200f450_2': mode_info,
        'mode_ring_scan': tuple(scans),
        'init_active_writes_080bb660': tuple(writes),
        'init_summary_rebuild_080bb7c8': summary,
    })
    return result


def gba_battle_enemy_target_menu_dispatcher_0802c85c(
    state: Any,
    battle: Any,
    target_officer_id: int,
    *,
    availability_trace_0802c658: Mapping[str, Any],
    menu_local_xy_080363a8: Sequence[int] | None = None,
    visible_choice_080bf360: int | None = None,
    handler_call_trace_080cbb3c: Mapping[str, Any] | None = None,
    normal_handler_call_08028cf0: Mapping[str, Any] | None = None,
    executable_handler_call_080cbb3c: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute the exact ``0x0802C85C`` enemy-target menu dispatch bridge.

    The internal ``0x0802C658`` call, local-coordinate transform and UI choice
    remain explicit lower inputs.  A selected slot may be supplied as an
    explicit trace or execute its closed handler body.  The native
    epilogue pops the dispatcher's saved LR into ``r0`` on every exit, so the
    selected handler's ``r0`` is recorded but never passed through.
    """
    if battle is None:
        raise ValueError('0x0802C85C requires a materialized BattleState')
    target_id = _battle_ai_required_u16(
        target_officer_id,
        '0x0802C85C target officer id',
    )
    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    selected = _get_officer(state, selected_id)
    selected_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if selected is None or selected_unit is None:
        raise ValueError(f'0x0802C85C requires selected officer/unit {selected_id}')
    target = None
    target_unit = None
    if target_id != 0xFFFF:
        target = _get_officer(state, target_id)
        target_unit = _battle_ai_live_unit_by_officer_id(battle, target_id)
        if target is None or target_unit is None:
            raise ValueError(f'0x0802C85C requires target officer/unit {target_id}')
    if not isinstance(availability_trace_0802c658, Mapping):
        raise ValueError('0x0802C85C requires explicit internal 0x0802C658 trace')
    availability = dict(availability_trace_0802c658)
    for key, expected in (
        ('selected_officer_id', selected_id),
        ('target_officer_id', target_id),
    ):
        if key in availability and _battle_ai_required_u16(
            availability[key],
            f'0x0802C658 {key}',
        ) != expected:
            raise ValueError(
                f'0x0802C85C internal 0x0802C658 {key} mismatch: '
                f'{availability[key]!r} != {expected}'
            )
    count = _battle_ai_required_u16(
        availability.get('return_value'),
        '0x0802C658 available-entry count',
    )
    flags_value = availability.get('availability_flags_u16')
    if not isinstance(flags_value, Sequence) or isinstance(
        flags_value,
        (str, bytes, bytearray, memoryview),
    ):
        raise ValueError('0x0802C658 explicit trace requires seven availability_flags_u16')
    flags = tuple(
        _battle_ai_required_u16(value, '0x0802C658 availability flag')
        for value in tuple(flags_value)
    )
    if len(flags) != len(GBA_BATTLE_ENEMY_TARGET_COMMAND_IDS):
        raise ValueError(f'0x0802C658 availability table must have seven entries, got {len(flags)}')
    available_count = sum(1 for value in flags if value != 0)
    if count != available_count:
        raise ValueError(
            f'0x0802C658 count/table mismatch: return {count}, nonzero flags {available_count}'
        )

    trace: dict[str, Any] = {
        'dispatcher_addr': GBA_BATTLE_ENEMY_TARGET_MENU_DISPATCHER_ADDR,
        'direct_caller_addr': GBA_BATTLE_OCCUPIED_TARGET_RESOLVER_ADDR,
        'selected_officer_addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
        'selected_officer_id_entry': int(selected_id),
        'target_officer_id': int(target_id),
        'availability_0802c658': {
            'builder_addr': GBA_BATTLE_ENEMY_TARGET_AVAILABILITY_ADDR,
            'call_index_within_0802c85c': 1,
            'args': (int(selected_id), int(target_id), 'local_flags[7]'),
            'return_value_u16': int(count),
            'availability_flags_u16': tuple(int(value) for value in flags),
            'explicit_trace': availability,
        },
        'coordinate_source': {},
        'menu_local_xy_080363a8': {},
        'menu_080bf360': {},
        'menu_close_080bc254': {},
        'visible_scan': (),
        'command_id_table_addr': GBA_BATTLE_ENEMY_TARGET_COMMAND_ID_TABLE_ADDR,
        'command_ids_u16': tuple(GBA_BATTLE_ENEMY_TARGET_COMMAND_IDS),
        'dispatch_table_addr': GBA_BATTLE_ENEMY_TARGET_DISPATCH_TABLE_ADDR,
        'dispatch_ptrs_thumb': tuple(GBA_BATTLE_ENEMY_TARGET_DISPATCH),
        'handler_dispatch': {},
        'direct_selected_readiness_or_action_end_write_called': False,
        'direct_position_facing_or_target_write_called': False,
        'direct_hit_damage_contact_or_terrain_apply_called': False,
        'direct_route_work_cleanup_called': False,
        'direct_runtime_a_or_b_write_called': False,
        'direct_battle_global_write_called': False,
        'direct_rng_called': False,
        'ui_object_side_effects_excluded': True,
        'handler_side_effects_excluded': True,
        'native_return': {
            'semantic_result': False,
            'source': 'saved_lr_popped_into_r0_at_0x0802c9d2',
            'only_direct_call_site': 0x0804BCCC,
            'return_value': GBA_BATTLE_ENEMY_TARGET_DISPATCHER_RETURN_THUMB,
        },
    }
    if count == 0:
        trace['return_reason'] = 'internal_availability_count_zero'
        trace['return_value'] = GBA_BATTLE_ENEMY_TARGET_DISPATCHER_RETURN_THUMB
        return _battle_player_persist_enemy_target_menu_dispatch(battle, trace)

    coordinate_officer_id = selected_id if target_id == 0xFFFF else target_id
    coordinate_officer = selected if target_id == 0xFFFF else target
    coordinate_unit = selected_unit if target_id == 0xFFFF else target_unit
    if coordinate_officer is None or coordinate_unit is None:
        raise ValueError(f'0x0802C85C lacks coordinate source {coordinate_officer_id}')
    coordinate_xy = _unit_xy(coordinate_officer, coordinate_unit)
    if not gba_battle_route_valid_cell(*coordinate_xy):
        raise ValueError(
            f'0x0802C85C coordinate source {coordinate_officer_id} has invalid xy {coordinate_xy}'
        )
    trace['coordinate_source'] = {
        'branch': (
            'selected_when_target_0xffff'
            if target_id == 0xFFFF else 'target_officer'
        ),
        'officer_id': int(coordinate_officer_id),
        'x_getter_addr': GBA_BATTLE_ENEMY_TARGET_COORD_X_ADDR,
        'y_getter_addr': GBA_BATTLE_ENEMY_TARGET_COORD_Y_ADDR,
        'grid_xy': tuple(int(value) for value in coordinate_xy),
    }
    if not isinstance(menu_local_xy_080363a8, Sequence) or isinstance(
        menu_local_xy_080363a8,
        (str, bytes, bytearray, memoryview),
    ):
        raise ValueError('0x0802C85C requires explicit 0x080363A8 local coordinates')
    local_xy_values = tuple(menu_local_xy_080363a8)
    if len(local_xy_values) != 2:
        raise ValueError('0x0802C85C requires exactly two 0x080363A8 local coordinates')
    local_xy = (
        _battle_player_required_s16(local_xy_values[0], '0x080363A8 local x'),
        _battle_player_required_s16(local_xy_values[1], '0x080363A8 local y'),
    )
    trace['menu_local_xy_080363a8'] = {
        'transform_addr': GBA_BATTLE_PRIMARY_COMMAND_LOCAL_XY_ADDR,
        'input_grid_xy': tuple(int(value) for value in coordinate_xy),
        'output_local_xy_s16': tuple(int(value) for value in local_xy),
        'explicit_lower_input': True,
    }
    choice = _battle_ai_required_u16(
        visible_choice_080bf360,
        '0x080BF360 visible choice',
    )
    trace['menu_080bf360'] = {
        'addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_ADDR,
        'call_registers': {
            'r0_menu_object': GBA_BATTLE_PRIMARY_COMMAND_MENU_OBJECT_ADDR,
            'r1_local_x_s16': int(local_xy[0]),
            'r2_local_y_s16': int(local_xy[1]),
            'r3_slot_count': 7,
        },
        'stack_arguments': (
            'local_flags[7]',
            GBA_BATTLE_ENEMY_TARGET_COMMAND_ID_TABLE_ADDR,
            0,
            0,
        ),
        'availability_flags_u16': tuple(int(value) for value in flags),
        'return_value_u16': int(choice),
        'explicit_lower_input': True,
    }
    trace['menu_close_080bc254'] = {
        'addr': GBA_BATTLE_PRIMARY_COMMAND_MENU_CLOSE_ADDR,
        'args': (GBA_BATTLE_PRIMARY_COMMAND_MENU_OBJECT_ADDR,),
        'native_r0_not_materialized': True,
    }
    if choice == 0xFFFF:
        trace['return_reason'] = 'menu_cancel_0xffff'
        trace['return_value'] = GBA_BATTLE_ENEMY_TARGET_DISPATCHER_RETURN_THUMB
        return _battle_player_persist_enemy_target_menu_dispatch(battle, trace)

    visible_index = 0
    raw_slot: int | None = None
    scan: list[dict[str, Any]] = []
    for slot, flag in enumerate(flags):
        enabled = flag != 0
        row = {
            'slot': int(slot),
            'enabled': bool(enabled),
            'visible_index': int(visible_index) if enabled else None,
            'selected': bool(enabled and visible_index == choice),
        }
        scan.append(row)
        if enabled and visible_index == choice:
            raw_slot = int(slot)
            break
        if enabled:
            visible_index += 1
    trace['visible_scan'] = tuple(scan)
    if raw_slot is None:
        raise ValueError(
            f'0x080BF360 visible choice {choice} has no enabled enemy command '
            f'among {available_count}'
        )
    selected_dispatch_id = _battle_ai_required_u16(
        int(getattr(battle, 'current_selected_officer_id', 0xFFFF)),
        '0x0802C85C dispatch-time selected officer id',
    )
    if (
        _get_officer(state, selected_dispatch_id) is None
        or _battle_ai_live_unit_by_officer_id(battle, selected_dispatch_id) is None
    ):
        raise ValueError(
            f'0x0802C85C requires dispatch-time selected officer/unit '
            f'{selected_dispatch_id}'
        )
    command_id = int(GBA_BATTLE_ENEMY_TARGET_COMMAND_IDS[raw_slot])
    expected_ptr = int(GBA_BATTLE_ENEMY_TARGET_DISPATCH[raw_slot])
    supplied_modes = sum(
        value is not None
        for value in (
            handler_call_trace_080cbb3c,
            normal_handler_call_08028cf0,
            executable_handler_call_080cbb3c,
        )
    )
    if supplied_modes != 1:
        raise ValueError(
            '0x0802C85C requires exactly one explicit trace, executable '
            '0x08028CF0 call, or executable selected-handler call'
        )
    handler_mode = 'explicit_trace'
    handler_before: dict[str, Any] | None = None
    handler_after: dict[str, Any] | None = None
    if normal_handler_call_08028cf0 is not None:
        if raw_slot != 0 or expected_ptr != 0x08028CF1:
            raise ValueError('0x0802C85C executable 0x08028CF0 call is valid only for raw slot 0')
        if not isinstance(normal_handler_call_08028cf0, Mapping):
            raise ValueError('0x0802C85C executable 0x08028CF0 call must be a mapping')
        call_args = dict(normal_handler_call_08028cf0)
        if call_args:
            raise ValueError(f'0x08028CF0 executable call has unsupported explicit inputs: {tuple(call_args)}')
        handler_before = _battle_enemy_handler_state_snapshot(state, battle)
        handler = gba_battle_attack_apply_normal(
            state,
            selected_dispatch_id,
            target_id,
            caller_return_thumb=GBA_BATTLE_NORMAL_HANDLER_MENU_RETURN_THUMB,
        )
        handler_after = _battle_enemy_handler_state_snapshot(state, battle)
        handler_mode = 'executable_normal_handler_08028cf0'
        trace['handler_side_effects_excluded'] = False
    elif executable_handler_call_080cbb3c is not None:
        if raw_slot == 0:
            raise ValueError(
                '0x0802C85C raw slot 0 must use normal_handler_call_08028cf0'
            )
        if not isinstance(executable_handler_call_080cbb3c, Mapping):
            raise ValueError('0x0802C85C executable selected-handler call must be a mapping')
        call_args = dict(executable_handler_call_080cbb3c)
        handler_before = _battle_enemy_handler_state_snapshot(state, battle)
        if raw_slot == 1:
            if call_args:
                raise ValueError(
                    f'0x08029BD4 executable call has unsupported explicit inputs: {tuple(call_args)}'
                )
            handler = gba_battle_cooperative_handler_08029bd4(
                state,
                selected_dispatch_id,
                target_id,
                caller_return_thumb=GBA_BATTLE_NORMAL_HANDLER_MENU_RETURN_THUMB,
            )
        elif raw_slot == 2:
            if call_args:
                raise ValueError(
                    f'0x0802A538 executable call has unsupported explicit inputs: {tuple(call_args)}'
                )
            handler = gba_battle_apply_ranged_attack(
                state,
                selected_dispatch_id,
                target_id,
            )
        elif raw_slot == 3:
            if call_args:
                raise ValueError(
                    f'0x0802A8F0 executable call has unsupported explicit inputs: {tuple(call_args)}'
                )
            handler = gba_battle_apply_fire_arrow(
                state,
                selected_dispatch_id,
                target_id,
            )
        elif raw_slot == 4:
            if call_args:
                raise ValueError(
                    f'0x0802975C executable call has unsupported explicit inputs: {tuple(call_args)}'
                )
            handler = gba_battle_apply_direct_assault(
                state,
                selected_dispatch_id,
                target_id,
            )
        elif raw_slot == 5:
            accepted_key = 'duel_challenge_accepted_0802afbc'
            if set(call_args) != {accepted_key} or not isinstance(call_args[accepted_key], bool):
                raise ValueError(
                    '0x0802B3B8 executable call requires only boolean '
                    'duel_challenge_accepted_0802afbc'
                )
            handler = _battle_enemy_duel_handler_0802b3b8(
                state,
                battle,
                selected_dispatch_id,
                target_id,
                challenge_accepted_0802afbc=bool(call_args[accepted_key]),
            )
        elif raw_slot == 6:
            if call_args:
                raise ValueError(
                    f'0x0802B620 executable call has unsupported explicit inputs: {tuple(call_args)}'
                )
            handler = gba_battle_apply_catapult_bombard(
                state,
                selected_dispatch_id,
                target_id,
            )
        else:
            raise ValueError(f'0x0802C85C executable raw slot is invalid: {raw_slot}')
        handler = dict(handler)
        native_sources = {
            1: 'saved_lr_popped_into_r0_at_0x08029efc',
            2: 'saved_lr_popped_into_r0_at_0x0802a608',
            3: 'saved_lr_popped_into_r0_at_0x0802a9f4',
            4: 'saved_lr_popped_into_r0_at_0x08029780',
            5: 'saved_lr_popped_into_r0_at_0x0802b45c',
            6: 'saved_lr_popped_into_r0_at_0x0802b71c',
        }
        handler['native_return'] = {
            'source': native_sources[raw_slot],
            'return_value': GBA_BATTLE_NORMAL_HANDLER_MENU_RETURN_THUMB,
            'semantic_result': False,
        }
        handler['return_value'] = GBA_BATTLE_NORMAL_HANDLER_MENU_RETURN_THUMB
        handler_after = _battle_enemy_handler_state_snapshot(state, battle)
        handler_mode = 'executable_selected_handler_080cbb3c'
        trace['handler_side_effects_excluded'] = False
    else:
        handler = _battle_player_explicit_lower_trace(
            handler_call_trace_080cbb3c,
            '0x0802C85C selected enemy-target handler',
        )
    handler = dict(handler)
    handler.setdefault('slot_index', int(raw_slot))
    handler.setdefault('command_id', int(command_id))
    handler.setdefault('dispatch_ptr', int(expected_ptr))
    handler.setdefault('selected_officer_id', int(selected_dispatch_id))
    handler.setdefault('target_officer_id', int(target_id))
    if handler_before is not None and handler_after is not None:
        state_diff = _battle_enemy_handler_snapshot_diff(handler_before, handler_after)
        handler['state_diff'] = state_diff
        before_units = dict(state_diff['unit_state_before'])
        after_units = dict(state_diff['unit_state_after'])
        readiness_or_end_changed = any(
            before_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[4:6]
            != after_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[4:6]
            for officer_id in set(before_units) | set(after_units)
        )
        troops_changed = any(
            before_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[3]
            != after_units.get(officer_id, (-1, -1, -1, -1, -1, -1))[3]
            for officer_id in set(before_units) | set(after_units)
        )
        trace['direct_selected_readiness_or_action_end_write_called'] = bool(
            readiness_or_end_changed
        )
        trace['direct_position_facing_or_target_write_called'] = not bool(
            state_diff['position_facing_unchanged']
        )
        trace['direct_hit_damage_contact_or_terrain_apply_called'] = bool(
            troops_changed or state_diff['current_city_work_changed_offsets']
        )
        trace['direct_route_work_cleanup_called'] = not bool(state_diff['route_work_unchanged'])
        trace['direct_runtime_a_or_b_write_called'] = bool(
            state_diff['runtime_a_changed_offsets'] or state_diff['runtime_b_changed_offsets']
        )
        trace['direct_battle_global_write_called'] = bool(
            state_diff['battle_global_changed_offsets']
        )
        trace['direct_rng_called'] = bool(state_diff['rng_changed'])
    consistency = (
        ('slot_index', raw_slot),
        ('command_id', command_id),
        ('dispatch_ptr', expected_ptr),
        ('selected_officer_id', selected_dispatch_id),
        ('target_officer_id', target_id),
    )
    for key, expected in consistency:
        if key in handler and int(handler[key]) != expected:
            raise ValueError(
                f'0x0802C85C handler {key} mismatch: {handler[key]!r} != {expected}'
            )
    handler_native_r0: int | None = None
    native_handler_record = handler.get('native_return')
    if isinstance(native_handler_record, Mapping) and native_handler_record.get('return_value') is not None:
        handler_native_r0 = _battle_player_required_u32(
            native_handler_record.get('return_value'),
            '0x0802C85C selected handler native r0',
        )
    elif 'return_value' in handler:
        handler_native_r0 = _battle_player_required_u32(
            handler.get('return_value'),
            '0x0802C85C selected handler recorded r0',
        )
    trace['selected_raw_slot'] = int(raw_slot)
    trace['selected_command_id'] = int(command_id)
    trace['selected_dispatch_ptr_thumb'] = int(expected_ptr)
    trace['selected_officer_id_dispatch'] = int(selected_dispatch_id)
    trace['handler_dispatch'] = {
        'dispatch_table_addr': GBA_BATTLE_ENEMY_TARGET_DISPATCH_TABLE_ADDR,
        'dispatch_table_index_source': 'raw_enabled_slot_overwrites_local_count',
        'raw_slot': int(raw_slot),
        'command_id': int(command_id),
        'dispatch_ptr_thumb': int(expected_ptr),
        'indirect_call_addr': GBA_BATTLE_ENEMY_TARGET_INDIRECT_CALL_ADDR,
        'call_registers_at_080cbb3c': {
            'r0_selected_officer_id': int(selected_dispatch_id),
            'r1_target_officer_id': int(target_id),
            'r2_residual_target_officer_id': int(target_id),
            'r3_dispatch_ptr_thumb': int(expected_ptr),
        },
        'call_mode': str(handler_mode),
        'explicit_trace': handler,
        'handler_native_r0_if_recorded': handler_native_r0,
        'handler_r0_ignored_by_dispatcher_epilogue': True,
    }
    trace['return_reason'] = 'saved_lr_popped_into_r0_at_0x0802c9d2'
    trace['return_value'] = GBA_BATTLE_ENEMY_TARGET_DISPATCHER_RETURN_THUMB
    return _battle_player_persist_enemy_target_menu_dispatch(battle, trace)


def _battle_player_persist_occupied_target_resolution(
    battle: Any,
    trace: Mapping[str, Any],
) -> dict[str, Any]:
    record = dict(trace)
    battle.last_player_occupied_target_resolution = record
    history = list(getattr(battle, 'player_occupied_target_resolution_history', []) or [])
    history.append(record)
    battle.player_occupied_target_resolution_history = history[-32:]
    return record


def _battle_player_explicit_lower_trace(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        raise ValueError(f'{label} requires an explicit lower-call trace')
    if not isinstance(value, Mapping):
        raise ValueError(f'{label} explicit lower-call trace must be a mapping')
    return dict(value)


def gba_battle_occupied_target_resolver_0804bc54(
    state: Any,
    battle: Any,
    chosen_officer_id: int,
    *,
    same_root_dispatch_trace_08032ef0: Mapping[str, Any] | None = None,
    same_root_dispatch_call_08032ef0: Mapping[str, Any] | None = None,
    enemy_menu_build_trace_0802c658: Mapping[str, Any] | None = None,
    enemy_menu_dispatch_trace_0802c85c: Mapping[str, Any] | None = None,
    enemy_menu_dispatch_call_0802c85c: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute the exact ``0x0804BC54`` occupied-target control bridge.

    The linked-root, side, mode, action-ended, delegated and status predicates
    execute against materialized battle state.  The ``0x08032EF0`` primary
    dispatcher and ``0x0802C85C`` enemy-target dispatcher may execute from
    their explicit lower inputs.  The downstream ``0x0804AE20`` converter
    executes directly against the materialized battle work.
    """
    if battle is None:
        raise ValueError('0x0804BC54 requires a materialized BattleState')
    chosen_id = _battle_ai_required_u16(
        chosen_officer_id,
        '0x0804BC54 chosen officer id',
    )
    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    selected = _get_officer(state, selected_id)
    selected_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if selected is None or selected_unit is None:
        raise ValueError(f'0x0804BC54 requires selected officer/unit {selected_id}')
    chosen = _get_officer(state, chosen_id)
    chosen_unit = _battle_ai_live_unit_by_officer_id(battle, chosen_id)
    if chosen is None or chosen_unit is None:
        raise ValueError(f'0x0804BC54 requires chosen officer/unit {chosen_id}')

    chosen_root, chosen_root_unit, chosen_root_id = _battle_ai_linked_root_0805a6b8(
        state,
        chosen,
        chosen_unit,
    )
    if chosen_root is None:
        raise ValueError(f'0x0804BC54 requires chosen linked-root officer {chosen_root_id}')
    trace: dict[str, Any] = {
        'resolver_addr': GBA_BATTLE_OCCUPIED_TARGET_RESOLVER_ADDR,
        'selected_officer_addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
        'selected_officer_id_entry': int(selected_id),
        'chosen_officer_id': int(chosen_id),
        'chosen_root_0805a6b8': {
            'getter_addr': 0x0805A6B8,
            'chosen_officer_id': int(chosen_id),
            'root_officer_id': int(chosen_root_id),
            'root_battle_unit_id': (
                int(getattr(chosen_root_unit, 'id', -1))
                if chosen_root_unit is not None else -1
            ),
        },
        'same_root_dispatch_08032ef0': {},
        'side_predicate_0805c68c': {},
        'enemy_menu_build_0802c658': {},
        'enemy_menu_dispatch_0802c85c': {},
        'mode_match_0805c558': {},
        'chosen_action_ended_0805c15c': {},
        'chosen_delegated_0805be20': {},
        'chosen_status_0805c290': {},
        'chosen_status_0805c3f0': {},
        'overlay_clear_0804bc0c': {},
        'battle_result_0804ae20': {},
        'shared_tail_0804bd64': {},
        'selected_officer_write': {},
        'readiness_read_or_write_called_by_bc54': False,
        'position_or_facing_write_called_by_bc54': False,
        'target_hit_damage_or_contact_called_directly_by_bc54': False,
        'terrain_effect_called_directly_by_bc54': False,
        'route_work_cleanup_called_by_bc54': False,
        'runtime_a_or_b_write_called_directly_by_bc54': False,
        'unresolved_lower_side_effects_explicit': True,
    }

    def finish_shared(reason: str) -> dict[str, Any]:
        shared = gba_battle_selected_shared_tail_predicate_0804bd64(state, battle)
        trace['shared_tail_0804bd64'] = dict(shared)
        trace['return_reason'] = str(reason)
        trace['return_value'] = int(shared['return_value'])
        return _battle_player_persist_occupied_target_resolution(battle, trace)

    if int(chosen_root_id) == int(selected_id):
        trace['branch'] = 'chosen_linked_root_is_current_selected'
        trace['overlay_clear_0804bc0c'] = gba_battle_clear_selected_unit_overlay_0804bc0c(
            battle,
        )
        if (same_root_dispatch_trace_08032ef0 is None) == (
            same_root_dispatch_call_08032ef0 is None
        ):
            raise ValueError(
                '0x0804BC54 same-root requires exactly one explicit 0x08032EF0 '
                'trace or executable call'
            )
        if same_root_dispatch_call_08032ef0 is not None:
            if not isinstance(same_root_dispatch_call_08032ef0, Mapping):
                raise ValueError('0x0804BC54 executable 0x08032EF0 call must be a mapping')
            lower = gba_battle_primary_command_dispatcher_08032ef0(
                state,
                battle,
                **dict(same_root_dispatch_call_08032ef0),
            )
            lower_mode = 'executable'
        else:
            lower = _battle_player_explicit_lower_trace(
                same_root_dispatch_trace_08032ef0,
                '0x0804BC54 same-root 0x08032EF0',
            )
            lower_mode = 'explicit_trace'
        trace['same_root_dispatch_08032ef0'] = {
            'addr': GBA_BATTLE_PRIMARY_COMMAND_DISPATCHER_ADDR,
            'args': (),
            'call_mode': str(lower_mode),
            'trace': lower,
            'explicit_trace': lower if lower_mode == 'explicit_trace' else {},
            'return_value_ignored_by_0804bc54': True,
        }
        result_trace = gba_battle_result_conversion_0804ae20(state, battle)
        result = int(result_trace['return_value'])
        trace['battle_result_0804ae20'] = dict(result_trace)
        if result != 0:
            trace['return_reason'] = 'same_root_0x0804ae20_nonzero'
            trace['return_value'] = 0
            return _battle_player_persist_occupied_target_resolution(battle, trace)
        return finish_shared('same_root_0x0804ae20_zero_shared_tail')

    selected_class = _battle_ai_battle_class_0805bc24(selected, selected_unit)
    chosen_class = _battle_ai_battle_class_0805bc24(chosen, chosen_unit)
    if selected_class < 0 or chosen_class < 0:
        raise ValueError(
            '0x0805C68C requires materialized battle classes for selected and chosen officers'
        )
    selected_side = _battle_ai_side_from_mode_0803ff80(selected_class)
    chosen_side = _battle_ai_side_from_mode_0803ff80(chosen_class)
    opposite_side = selected_side != chosen_side
    trace['side_predicate_0805c68c'] = {
        'predicate_addr': GBA_BATTLE_OCCUPIED_SIDE_PREDICATE_ADDR,
        'selected_officer_id': int(selected_id),
        'chosen_officer_id': int(chosen_id),
        'selected_battle_class_0805bc24': int(selected_class),
        'chosen_battle_class_0805bc24': int(chosen_class),
        'selected_side_0805bd18': int(selected_side),
        'chosen_side_0805bd18': int(chosen_side),
        'return_value': 1 if opposite_side else 0,
    }
    if opposite_side:
        trace['branch'] = 'opposite_side_enemy_interaction_menu'
        menu = _battle_player_explicit_lower_trace(
            enemy_menu_build_trace_0802c658,
            '0x0804BC54 enemy 0x0802C658',
        )
        count = _battle_ai_required_u16(
            menu.get('return_value'),
            '0x0802C658 available-entry count',
        )
        flags_value = menu.get('availability_flags_u16')
        if not isinstance(flags_value, Sequence) or isinstance(
            flags_value,
            (str, bytes, bytearray, memoryview),
        ):
            raise ValueError('0x0802C658 explicit trace requires seven availability_flags_u16')
        flags = tuple(
            _battle_ai_required_u16(value, '0x0802C658 availability flag')
            for value in tuple(flags_value)
        )
        if len(flags) != 7:
            raise ValueError(f'0x0802C658 availability table must have seven entries, got {len(flags)}')
        available_count = sum(1 for value in flags if value != 0)
        if count != available_count:
            raise ValueError(
                f'0x0802C658 count/table mismatch: return {count}, nonzero flags {available_count}'
            )
        trace['enemy_menu_build_0802c658'] = {
            'addr': GBA_BATTLE_OCCUPIED_ENEMY_MENU_BUILDER_ADDR,
            'args': (int(selected_id), int(chosen_id), 'tmp_flags[7]'),
            'availability_flags_u16': tuple(int(value) for value in flags),
            'return_value_u16': int(count),
            'explicit_trace': menu,
        }
        if count == 0:
            return finish_shared('enemy_menu_no_available_entry_shared_tail')
        trace['overlay_clear_0804bc0c'] = gba_battle_clear_selected_unit_overlay_0804bc0c(
            battle,
        )
        if (enemy_menu_dispatch_trace_0802c85c is None) == (
            enemy_menu_dispatch_call_0802c85c is None
        ):
            raise ValueError(
                '0x0804BC54 enemy path requires exactly one explicit 0x0802C85C '
                'trace or executable call'
            )
        if enemy_menu_dispatch_call_0802c85c is not None:
            if not isinstance(enemy_menu_dispatch_call_0802c85c, Mapping):
                raise ValueError('0x0804BC54 executable 0x0802C85C call must be a mapping')
            lower = gba_battle_enemy_target_menu_dispatcher_0802c85c(
                state,
                battle,
                chosen_id,
                **dict(enemy_menu_dispatch_call_0802c85c),
            )
            lower_mode = 'executable'
        else:
            lower = _battle_player_explicit_lower_trace(
                enemy_menu_dispatch_trace_0802c85c,
                '0x0804BC54 enemy 0x0802C85C',
            )
            lower_mode = 'explicit_trace'
        trace['enemy_menu_dispatch_0802c85c'] = {
            'addr': GBA_BATTLE_ENEMY_TARGET_MENU_DISPATCHER_ADDR,
            'args': (int(chosen_id),),
            'call_mode': str(lower_mode),
            'trace': lower,
            'explicit_trace': lower if lower_mode == 'explicit_trace' else {},
            'return_value_ignored_by_0804bc54': True,
            'next_0804ae20_overwrites_r0_before_first_lower_call': True,
        }
        result_trace = gba_battle_result_conversion_0804ae20(state, battle)
        result = int(result_trace['return_value'])
        trace['battle_result_0804ae20'] = dict(result_trace)
        if result != 0:
            trace['return_reason'] = 'enemy_menu_0x0804ae20_nonzero'
            trace['return_value'] = 0
            return _battle_player_persist_occupied_target_resolution(battle, trace)
        return finish_shared('enemy_menu_0x0804ae20_zero_shared_tail')

    trace['branch'] = 'same_side_switch_candidate'
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    if not bool(mode_info.get('ok', False)):
        raise ValueError('0x0804BC54 requires materialized 0x0200F450+2 current mode')
    mode = int(mode_info['mode'])
    trace['mode_match_0805c558'] = {
        'predicate_addr': GBA_BATTLE_OCCUPIED_MODE_MATCH_ADDR,
        'chosen_officer_id': int(chosen_id),
        'chosen_battle_class_0805bc24': int(chosen_class),
        'mode_0200f450_2': dict(mode_info),
        'return_value': 1 if chosen_class == mode else 0,
    }
    if chosen_class != mode:
        return finish_shared('friendly_mode_mismatch_shared_tail')

    ended = _battle_ai_linked_root_action_ended_0805c15c(
        state,
        battle,
        chosen,
        chosen_unit,
    )
    trace['chosen_action_ended_0805c15c'] = dict(ended)
    if bool(ended['value']):
        return finish_shared('friendly_action_ended_shared_tail')

    delegated = _battle_ai_linked_root_delegated_0805be20(
        state,
        battle,
        chosen,
        chosen_unit,
    )
    trace['chosen_delegated_0805be20'] = dict(delegated)
    if bool(delegated['value']):
        return finish_shared('friendly_delegated_shared_tail')

    status_flags = _battle_ai_linked_root_status_flags(state, battle, chosen, chosen_unit)
    status_0800 = bool(status_flags & 0x0800)
    trace['chosen_status_0805c290'] = {
        'predicate_addr': GBA_BATTLE_OCCUPIED_STATUS_0800_PREDICATE_ADDR,
        'chosen_officer_id': int(chosen_id),
        'linked_root_flags_u16': int(status_flags),
        'mask': 0x0800,
        'return_value': 1 if status_0800 else 0,
    }
    if status_0800:
        return finish_shared('friendly_status_0x0800_shared_tail')

    status_2000 = bool(status_flags & 0x2000)
    trace['chosen_status_0805c3f0'] = {
        'predicate_addr': GBA_BATTLE_OCCUPIED_STATUS_2000_PREDICATE_ADDR,
        'chosen_officer_id': int(chosen_id),
        'linked_root_flags_u16': int(status_flags),
        'mask': 0x2000,
        'return_value': 1 if status_2000 else 0,
    }
    if status_2000:
        return finish_shared('friendly_status_0x2000_shared_tail')

    trace['overlay_clear_0804bc0c'] = gba_battle_clear_selected_unit_overlay_0804bc0c(
        battle,
    )
    rebound_root, rebound_root_unit, rebound_root_id = _battle_ai_linked_root_0805a6b8(
        state,
        chosen,
        chosen_unit,
    )
    if rebound_root is None:
        raise ValueError(f'0x0804BC54 second 0x0805A6B8 requires root {rebound_root_id}')
    before_selected = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    battle.current_selected_officer_id = int(rebound_root_id)
    trace['chosen_root_recheck_0805a6b8'] = {
        'getter_addr': 0x0805A6B8,
        'chosen_officer_id': int(chosen_id),
        'root_officer_id': int(rebound_root_id),
        'root_battle_unit_id': (
            int(getattr(rebound_root_unit, 'id', -1))
            if rebound_root_unit is not None else -1
        ),
    }
    trace['selected_officer_write'] = {
        'addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
        'before': int(before_selected),
        'after': int(rebound_root_id),
    }
    trace['return_reason'] = 'friendly_switch_selected_root'
    trace['return_value'] = 2
    return _battle_player_persist_occupied_target_resolution(battle, trace)


def _battle_player_required_result(iterator: Any, label: str) -> int:
    try:
        value = next(iterator)
    except StopIteration as exc:
        raise ValueError(f'{label} requires another explicit result') from exc
    return _battle_ai_required_u16(value, label)


def _battle_player_persist_target_resolution(battle: Any, trace: Mapping[str, Any]) -> dict[str, Any]:
    record = dict(trace)
    battle.last_player_target_resolution = record
    history = list(getattr(battle, 'player_target_resolution_history', []) or [])
    history.append(record)
    battle.player_target_resolution_history = history[-32:]
    return record


def gba_battle_context_target_resolution_0804bd8c(
    state: Any,
    battle: Any,
    *,
    chooser_steps_080bc7cc: Iterable[Mapping[str, Any]],
    end_all_confirm_results_080b0108: Iterable[int],
    occupied_resolver_results_0804bc54: Iterable[int] | None = None,
    occupied_resolver_calls_0804bc54: Iterable[Mapping[str, Any]] | None = None,
    gate_assault_results_0802bf6c: Iterable[int] | None = None,
    gate_assault_calls_0802bf6c: Iterable[Mapping[str, Any]] | None = None,
    post_step_contact_decisions_0803090c: Iterable[Mapping[str, Any] | Any] | None = None,
) -> dict[str, Any]:
    """Execute the strict ``0x0804BD8C`` target-resolution control/data bridge."""
    required_inputs = {
        'chooser_steps_080bc7cc': chooser_steps_080bc7cc,
        'end_all_confirm_results_080b0108': end_all_confirm_results_080b0108,
    }
    for label, value in required_inputs.items():
        if value is None:
            raise ValueError(f'0x0804BD8C requires explicit {label}')
    if (occupied_resolver_results_0804bc54 is None) == (
        occupied_resolver_calls_0804bc54 is None
    ):
        raise ValueError(
            '0x0804BD8C requires exactly one of explicit 0x0804BC54 results '
            'or executable 0x0804BC54 calls'
        )
    if (gate_assault_results_0802bf6c is None) == (gate_assault_calls_0802bf6c is None):
        raise ValueError(
            '0x0804BD8C requires exactly one of explicit 0x0802BF6C results '
            'or executable 0x0802BF6C calls'
        )
    occupied_call_mode = occupied_resolver_calls_0804bc54 is not None
    gate_call_mode = gate_assault_calls_0802bf6c is not None
    chooser_iter = iter(chooser_steps_080bc7cc)
    end_all_iter = iter(end_all_confirm_results_080b0108)
    occupied_iter = iter(
        occupied_resolver_calls_0804bc54
        if occupied_call_mode
        else occupied_resolver_results_0804bc54
    )
    gate_iter = iter(
        gate_assault_calls_0802bf6c
        if gate_call_mode else
        gate_assault_results_0802bf6c
    )
    contact_decision_iter = (
        None
        if post_step_contact_decisions_0803090c is None
        else iter(post_step_contact_decisions_0803090c)
    )

    def next_move_contact_decision() -> Mapping[str, Any] | Any | None:
        if contact_decision_iter is None:
            return None
        try:
            return next(contact_decision_iter)
        except StopIteration as exc:
            raise ValueError(
                '0x0804BD8C requires another explicit 0x0803090C contact decision'
            ) from exc

    selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
    selected = _get_officer(state, selected_id)
    selected_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
    if selected is None or selected_unit is None:
        raise ValueError(f'0x0804BD8C requires selected officer/unit {selected_id}')
    selected_xy = _unit_xy(selected, selected_unit)
    if not gba_battle_route_valid_cell(*selected_xy):
        raise ValueError(f'0x0804BD8C selected officer has invalid xy {selected_xy}')
    entry_ended = _battle_ai_linked_root_action_ended_0805c15c(
        state, battle, selected, selected_unit,
    )
    entry_delegated = _battle_ai_linked_root_delegated_0805be20(
        state, battle, selected, selected_unit,
    )
    trace: dict[str, Any] = {
        'wrapper_addr': GBA_BATTLE_CONTEXT_TARGET_RESOLUTION_ADDR,
        'selected_officer_addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
        'selected_officer_id_entry': int(selected_id),
        'selected_xy_entry_0805a780': tuple(int(v) for v in selected_xy),
        'entry_action_ended_0805c15c': dict(entry_ended),
        'entry_delegated_0805be20': dict(entry_delegated),
        'prompt_buffer_addr': GBA_BATTLE_DELEGATE_CONFIRM_BUFFER_ADDR,
        'prompt_format_commander_addr': 0x080DF364,
        'prompt_format_member_addr': 0x080DF36C,
        'prompt_suffix_addr': 0x080DF378,
        'chooser_addr': 0x080BC7CC,
        'rows': (),
        'entry_overlay_clear': {},
        'native_prompt_presenter_excluded': True,
        'occupied_resolver_call_mode': (
            'executable' if occupied_call_mode else 'explicit_result'
        ),
        'occupied_resolver_side_effects_excluded': not occupied_call_mode,
        'gate_assault_call_mode': 'executable' if gate_call_mode else 'explicit_result',
        'gate_assault_side_effects_excluded': not gate_call_mode,
        'battle_result_side_effects_excluded': False,
    }
    if bool(entry_ended['value']) or bool(entry_delegated['value']):
        trace['entry_overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
        trace['return_reason'] = (
            '0x0805c15c_action_ended_entry_reject'
            if bool(entry_ended['value'])
            else '0x0805be20_delegated_entry_reject'
        )
        trace['return_value'] = 0
        return _battle_player_persist_target_resolution(battle, trace)

    rows: list[dict[str, Any]] = []
    retry_seed = 1
    while True:
        selected_id = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
        selected = _get_officer(state, selected_id)
        selected_unit = _battle_ai_live_unit_by_officer_id(battle, selected_id)
        if selected is None or selected_unit is None:
            raise ValueError(f'0x0804BD8C retry requires selected officer/unit {selected_id}')
        row: dict[str, Any] = {
            'selected_officer_id': int(selected_id),
            'overlay_rebuild_0804bbf0': {
                'addr': GBA_BATTLE_SELECTED_OVERLAY_REBUILD_ADDR,
                'mode_u16': int(retry_seed),
                'lower_0803c5cc_side_effects_excluded': True,
            },
            'chooser': {},
            'branch': '',
            'overlay_clear': {},
            'move_apply_0803090c': {},
            'occupied_resolver_0804bc54': {},
            'gate_assault_0802bf6c': {},
            'active_clear_080bb714': {},
            'active_summary_rebuild_080bb7c8': {},
            'battle_result_0804ae20': {},
        }
        move_candidates = gba_battle_move_target_candidates(
            state,
            selected_id,
            rng_like=rng,
            persist_route_work=True,
        )
        if not bool(move_candidates.get('ok', False)):
            raise ValueError(
                f'0x0804BD8C -> 0x0804BBF0 route overlay rebuild failed: {move_candidates}'
            )
        row['overlay_rebuild_0804bbf0'].update({
            'lower_0803c5cc_side_effects_excluded': False,
            'route_builder_0802e7e4': dict(move_candidates.get('route_build', {}) or {}),
            'route_state_write': dict(move_candidates.get('route_state_write', {}) or {}),
            'route_rng_trace': dict(move_candidates.get('route_rng_trace', {}) or {}),
        })
        retry_seed = 0
        try:
            chooser_step = next(chooser_iter)
        except StopIteration as exc:
            raise ValueError('0x0804BD8C requires another explicit 0x080BC7CC chooser step') from exc
        if not isinstance(chooser_step, Mapping):
            raise ValueError('0x0804BD8C chooser step must be a mapping')
        chooser_rc = _battle_ai_required_u16(
            chooser_step.get('return_value'),
            '0x0804BD8C 0x080BC7CC return',
        )
        row['chooser'] = {'return_value_u16': int(chooser_rc)}
        if chooser_rc == 0xFFFF:
            confirm = _battle_player_required_result(
                end_all_iter,
                '0x0804BD8C cancel 0x080B0108 confirmation',
            )
            end_all = gba_battle_end_all_commands_0804af68(
                state,
                battle,
                confirm_result_080b0108=confirm,
            )
            row['branch'] = 'chooser_cancel_0xffff_end_all'
            row['end_all_0804af68'] = dict(end_all)
            rows.append(row)
            if int(end_all['return_value']) != 0:
                row['overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                trace['rows'] = tuple(rows)
                trace['return_reason'] = 'chooser_cancel_end_all_accepted'
                trace['return_value'] = 0
                return _battle_player_persist_target_resolution(battle, trace)
            continue

        skip_init_entry_rebuild = False
        if chooser_rc != 0:
            row['branch'] = 'chooser_nonzero_shared_tail'
        else:
            if 'x' not in chooser_step or 'y' not in chooser_step or 'occupant_id_0803df98' not in chooser_step:
                raise ValueError('0x0804BD8C chooser return zero requires x, y and occupant_id_0803df98')
            x = int(chooser_step['x'])
            y = int(chooser_step['y'])
            if not gba_battle_route_valid_cell(x, y):
                raise ValueError(f'0x0804BD8C chooser returned invalid cell ({x}, {y})')
            occupant_id = _battle_ai_required_u16(
                chooser_step['occupant_id_0803df98'],
                '0x0804BD8C 0x0803DF98 occupant',
            )
            row['chooser'].update({
                'x_u16': int(x),
                'y_u16': int(y),
                'occupant_getter_addr': GBA_BATTLE_CELL_OCCUPANT_GETTER_ADDR,
                'occupant_id_u16': int(occupant_id),
            })
            matching_move = next(
                (
                    dict(candidate)
                    for candidate in tuple(move_candidates.get('candidates', ()) or ())
                    if int(candidate.get('x', -1)) == x and int(candidate.get('y', -1)) == y
                ),
                None,
            )
            reachable = matching_move is not None
            row['move_reachability_080300e0'] = {
                'predicate_addr': GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR,
                'value': bool(reachable),
                'candidate': {} if matching_move is None else dict(matching_move),
            }
            if occupant_id != 0xFFFF:
                selected_x, _selected_y = _unit_xy(selected, selected_unit)
                selected_type = _battle_ai_unit_type(selected, selected_unit)
                self_siege_move = bool(
                    occupant_id == selected_id
                    and int(selected_x) != x
                    and selected_type in (GBA_BATTLE_UNIT_RAM, GBA_BATTLE_UNIT_CATAPULT)
                    and reachable
                )
                if self_siege_move:
                    row['branch'] = 'occupied_self_siege_subcell_move'
                    row['overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                    move_apply = gba_battle_execute_selected_move(
                        state,
                        selected_id,
                        x,
                        y,
                        post_step_contact_decision_0803090c=next_move_contact_decision(),
                    )
                    if not bool(move_apply.get('ok', False)):
                        raise ValueError(f'0x0804BD8C accepted siege-subcell move failed: {move_apply}')
                    row['move_apply_0803090c'] = dict(move_apply)
                else:
                    try:
                        occupied_input = next(occupied_iter)
                    except StopIteration as exc:
                        raise ValueError(
                            '0x0804BD8C requires another explicit 0x0804BC54 result/call'
                        ) from exc
                    occupied_trace: dict[str, Any] = {}
                    if occupied_call_mode:
                        if not isinstance(occupied_input, Mapping):
                            raise ValueError(
                                '0x0804BD8C executable 0x0804BC54 call must be a mapping'
                            )
                        call_args = dict(occupied_input)
                        if 'chosen_officer_id' in call_args:
                            raise ValueError(
                                '0x0804BD8C supplies the occupied chosen officer to 0x0804BC54'
                            )
                        occupied_trace = gba_battle_occupied_target_resolver_0804bc54(
                            state,
                            battle,
                            int(occupant_id),
                            **call_args,
                        )
                        occupied_rc = int(occupied_trace['return_value'])
                    else:
                        occupied_rc = _battle_ai_required_u16(
                            occupied_input,
                            '0x0804BD8C 0x0804BC54 occupied resolver result',
                        )
                    if occupied_rc not in (0, 1, 2):
                        raise ValueError(f'0x0804BC54 return must be 0, 1 or 2, got {occupied_rc}')
                    row['occupied_resolver_0804bc54'] = {
                        'addr': GBA_BATTLE_OCCUPIED_TARGET_RESOLVER_ADDR,
                        'chosen_officer_id': int(occupant_id),
                        'return_value_u16': int(occupied_rc),
                        'call_mode': 'executable' if occupied_call_mode else 'explicit_result',
                        'trace': dict(occupied_trace),
                    }
                    row['branch'] = f'occupied_resolver_return_{occupied_rc}'
                    if occupied_rc == 2:
                        if occupied_call_mode:
                            write = dict(occupied_trace.get('selected_officer_write', {}) or {})
                            if int(write.get('after', 0xFFFF)) != int(
                                getattr(battle, 'current_selected_officer_id', 0xFFFF)
                            ):
                                raise ValueError(
                                    '0x0804BC54 executable return 2 omitted its selected-root write'
                                )
                        else:
                            chosen = _get_officer(state, occupant_id)
                            chosen_unit = _battle_ai_live_unit_by_officer_id(battle, occupant_id)
                            if chosen is None or chosen_unit is None:
                                raise ValueError(f'0x0804BC54 return 2 requires chosen officer/unit {occupant_id}')
                            chosen_root, _chosen_root_unit, chosen_root_id = _battle_ai_linked_root_0805a6b8(
                                state, chosen, chosen_unit,
                            )
                            if chosen_root is None:
                                raise ValueError(f'0x0804BC54 return 2 requires chosen root {chosen_root_id}')
                            before_selected = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
                            row['overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                            battle.current_selected_officer_id = int(chosen_root_id)
                            row['occupied_resolver_0804bc54']['selected_officer_write'] = {
                                'addr': GBA_BATTLE_SELECTED_OFFICER_ADDR,
                                'before': int(before_selected),
                                'after': int(chosen_root_id),
                            }
                        retry_seed = 1
                        rows.append(row)
                        continue
                    if occupied_rc == 1:
                        rows.append(row)
                        continue
            elif reachable:
                row['branch'] = 'empty_reachable_move'
                row['overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                move_apply = gba_battle_execute_selected_move(
                    state,
                    selected_id,
                    x,
                    y,
                    post_step_contact_decision_0803090c=next_move_contact_decision(),
                )
                if not bool(move_apply.get('ok', False)):
                    raise ValueError(f'0x0804BD8C accepted empty-cell move failed: {move_apply}')
                row['move_apply_0803090c'] = dict(move_apply)
            else:
                terrain_lo = int(gba_battle_low_code_at(getattr(battle, 'terrain_low_layer', b''), x, y))
                row['terrain_predicate_0803ed08'] = {
                    'addr': GBA_BATTLE_LOW_TERRAIN_PREDICATE_ADDR,
                    'code': 0x0D,
                    'terrain_lo': int(terrain_lo),
                    'value': terrain_lo == 0x0D,
                }
                if terrain_lo == 0x0D:
                    row['branch'] = 'empty_gate_cell_assault'
                    row['overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
                    try:
                        gate_input = next(gate_iter)
                    except StopIteration as exc:
                        raise ValueError(
                            '0x0804BD8C requires another explicit 0x0802BF6C result/call'
                        ) from exc
                    gate_trace: dict[str, Any] = {}
                    if gate_call_mode:
                        if not isinstance(gate_input, Mapping):
                            raise ValueError('0x0802BF6C executable call input must be a mapping')
                        call_args = dict(gate_input)
                        forbidden = {'gate_x', 'gate_y', 'selected_officer_id'} & set(call_args)
                        if forbidden:
                            raise ValueError(
                                f'0x0804BD8C supplies 0x0802BF6C coordinates/selected: {sorted(forbidden)}'
                            )
                        gate_trace = gba_battle_gate_cell_assault_0802bf6c(
                            state,
                            x,
                            y,
                            selected_officer_id=selected_id,
                            **call_args,
                        )
                        gate_rc = int(gate_trace['return_value'])
                    else:
                        gate_rc = _battle_ai_required_u16(
                            gate_input,
                            '0x0804BD8C 0x0802BF6C gate assault result',
                        )
                    if gate_rc not in (0, 1):
                        raise ValueError(f'0x0802BF6C return must be 0 or 1, got {gate_rc}')
                    row['gate_assault_0802bf6c'] = {
                        'addr': GBA_BATTLE_GATE_CELL_ASSAULT_ADDR,
                        'x_u16': int(x),
                        'y_u16': int(y),
                        'return_value_u16': int(gate_rc),
                        'call_mode': 'executable' if gate_call_mode else 'explicit_result',
                        'trace': dict(gate_trace),
                    }
                    if gate_rc == 0:
                        skip_init_entry_rebuild = True
                else:
                    row['branch'] = 'empty_unreachable_non_gate_cursor_layer'
                    row['cursor_layer_call'] = {
                        'addr': 0x080B60D0,
                        'object_addr': GBA_BATTLE_CURSOR_LAYER_ADDR,
                        'layer': 0x23,
                    }
                    skip_init_entry_rebuild = True

        if not skip_init_entry_rebuild:
            current_selected = int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
            active_write = gba_battle_apply_init_entry_active_write(
                state,
                battle,
                current_selected,
                active=False,
            )
            summary = gba_battle_apply_init_active_summary_rebuild(state, battle)
            row['active_clear_080bb714'] = _battle_ai_compact_init_work_trace(active_write)
            row['active_summary_rebuild_080bb7c8'] = _battle_ai_compact_init_work_trace(summary)
        battle_result_trace = gba_battle_result_conversion_0804ae20(state, battle)
        battle_result = int(battle_result_trace['return_value'])
        row['skip_init_entry_rebuild'] = bool(skip_init_entry_rebuild)
        row['battle_result_0804ae20'] = dict(battle_result_trace)
        rows.append(row)
        trace['rows'] = tuple(rows)
        if battle_result != 0:
            trace['return_reason'] = '0x0804ae20_nonzero'
            trace['return_value'] = 1
            return _battle_player_persist_target_resolution(battle, trace)
        row['overlay_clear'] = gba_battle_clear_selected_unit_overlay_0804bc0c(battle)
        trace['return_reason'] = '0x0804ae20_zero_overlay_clear'
        trace['return_value'] = 0
        return _battle_player_persist_target_resolution(battle, trace)


def _battle_player_secondary_widget_setup_080c5e80(battle: Any) -> dict[str, Any]:
    if battle is None:
        raise ValueError('0x0804C200 secondary widget requires a materialized BattleState')
    latch_before = int(getattr(battle, 'selected_secondary_widget_created_0200fd5c', -1))
    if not 0 <= latch_before <= 0xFFFFFFFF:
        raise ValueError('0x0200FD5C selected secondary-widget latch must be u32')
    descriptor_before = bytes(
        getattr(battle, 'selected_secondary_widget_descriptor_0200fd48_raw', b'') or b''
    )
    if len(descriptor_before) != 0x14:
        raise ValueError(
            f'0x0200FD48 selected secondary-widget descriptor must be 0x14 bytes, '
            f'got 0x{len(descriptor_before):X}'
        )
    created = latch_before == 0
    descriptor_after = descriptor_before
    if created:
        setup_halfwords = (0, 0x12, 3, 3, 2, 1, 3, 0, 0x33, 0)
        descriptor_after = b''.join(
            int(value).to_bytes(2, 'little') for value in setup_halfwords
        )
        battle.selected_secondary_widget_descriptor_0200fd48_raw = descriptor_after
        battle.selected_secondary_widget_created_0200fd5c = 1
    return {
        'setup_addr': GBA_BATTLE_SECONDARY_WIDGET_SETUP_ADDR,
        'descriptor_addr': GBA_BATTLE_SECONDARY_WIDGET_DESCRIPTOR_ADDR,
        'created_latch_addr': GBA_BATTLE_SECONDARY_WIDGET_CREATED_ADDR,
        'latch_before_u32': int(latch_before),
        'latch_after_u32': int(
            getattr(battle, 'selected_secondary_widget_created_0200fd5c')
        ),
        'created': bool(created),
        'setup_args_u16': (0, 0x12, 3, 3, 2, 1, 3, 0, 0x33, 0),
        'pair_touch_addr': 0x080D0868,
        'pair_packet_init_addr': 0x080C7850,
        'descriptor_before_raw': descriptor_before,
        'descriptor_after_raw': descriptor_after,
    }


def gba_battle_secondary_command_dispatch_0804c00c(
    state: Any,
    battle: Any,
    index: int,
    *,
    end_all_confirm_result_080b0108: int | None = None,
    lower_result_u16: int | None = None,
) -> dict[str, Any]:
    """Execute the exact five-entry return bridge at ``0x0804C00C``."""
    index_raw = _battle_ai_required_u16(index, '0x0804C00C index')
    index_u8 = int(index_raw) & 0xFF
    trace: dict[str, Any] = {
        'dispatcher_addr': GBA_BATTLE_SECONDARY_COMMAND_DISPATCH_ADDR,
        'index_input_u16': int(index_raw),
        'index_u8': int(index_u8),
        'jump_table_targets': GBA_BATTLE_SECONDARY_COMMAND_TARGETS,
        'lower_call': {},
        'lower_side_effects_excluded': False,
    }
    if index_u8 > 4:
        trace['branch'] = 'index_out_of_range_default'
        trace['return_value'] = 1
        return trace
    target = int(GBA_BATTLE_SECONDARY_COMMAND_TARGETS[index_u8])
    if index_u8 == 0:
        confirm = _battle_ai_required_u16(
            end_all_confirm_result_080b0108,
            '0x0804C00C index 0 0x0804AF68 confirmation',
        )
        lower = gba_battle_end_all_commands_0804af68(
            state,
            battle,
            confirm_result_080b0108=confirm,
        )
        lower_result = int(lower['return_value']) & 0xFFFF
        trace['lower_call'] = dict(lower)
        trace['branch'] = 'index_0_end_all_commands'
        trace['return_value'] = 0 if lower_result != 0 else 1
        return trace
    lower_result = _battle_ai_required_u16(
        lower_result_u16,
        f'0x0804C00C index {index_u8} lower 0x{target:08X} return',
    )
    trace['lower_call'] = {
        'target': int(target),
        'return_value_u16': int(lower_result),
    }
    trace['lower_side_effects_excluded'] = True
    if index_u8 == 2:
        trace['branch'] = 'index_2_delegate_family'
        trace['return_value'] = 0 if lower_result != 0 else 1
    else:
        trace['branch'] = {
            1: 'index_1_unit_info',
            3: 'index_3_trap_straw_info',
            4: 'index_4_reinforcement_placement',
        }[index_u8]
        trace['lower_return_ignored_by_dispatcher'] = True
        trace['return_value'] = 1
    return trace


def _battle_player_persist_selected_unit_step(
    battle: Any,
    trace: Mapping[str, Any],
) -> dict[str, Any]:
    record = dict(trace)
    battle.last_player_selected_unit_step = record
    history = list(getattr(battle, 'player_selected_unit_step_history', []) or [])
    history.append(record)
    battle.player_selected_unit_step_history = history[-32:]
    return record


def gba_battle_selected_unit_step_0804c200(
    state: Any,
    battle: Any,
    *,
    chooser_steps_080bc7cc: Iterable[Mapping[str, Any]],
    end_all_confirm_results_080b0108: Iterable[int],
    secondary_widget_results_080c6478: Iterable[int],
    secondary_command_lower_results_0804c00c: Iterable[int],
    load_results_080760b4: Iterable[int],
) -> dict[str, Any]:
    """Execute the strict selected-unit/secondary-widget loop at ``0x0804C200``."""
    required_inputs = {
        'chooser_steps_080bc7cc': chooser_steps_080bc7cc,
        'end_all_confirm_results_080b0108': end_all_confirm_results_080b0108,
        'secondary_widget_results_080c6478': secondary_widget_results_080c6478,
        'secondary_command_lower_results_0804c00c': secondary_command_lower_results_0804c00c,
        'load_results_080760b4': load_results_080760b4,
    }
    for label, value in required_inputs.items():
        if value is None:
            raise ValueError(f'0x0804C200 requires explicit {label}')
    chooser_iter = iter(chooser_steps_080bc7cc)
    confirm_iter = iter(end_all_confirm_results_080b0108)
    widget_iter = iter(secondary_widget_results_080c6478)
    secondary_lower_iter = iter(secondary_command_lower_results_0804c00c)
    load_iter = iter(load_results_080760b4)
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    if not bool(mode_info.get('ok', False)):
        raise ValueError('0x0804C200 requires materialized 0x0200F450+2 current mode')
    trace: dict[str, Any] = {
        'wrapper_addr': GBA_BATTLE_SELECTED_UNIT_STEP_ADDR,
        'mode_0200f450_2': dict(mode_info),
        'viewport_prepare_080bdf5c': {
            'addr': 0x080BDF5C,
            'object_addr': GBA_BATTLE_CURSOR_OBJECT_ADDR,
            'native_presenter_side_effects_excluded': True,
        },
        'rows': (),
        'global_flags_written_by_c200': False,
        'context_target_resolution_called_by_c200': False,
        'route_work_cleanup_called_by_c200': False,
        'direct_runtime_a_or_b_write_called_by_c200': False,
        'runtime_write_side_effects_only_through_nested_helpers': True,
        'native_prompt_presenter_side_effects_excluded': True,
        'native_save_side_effects_excluded': True,
    }
    rows: list[dict[str, Any]] = []
    while True:
        try:
            chooser_step = next(chooser_iter)
        except StopIteration as exc:
            raise ValueError('0x0804C200 requires another explicit 0x080BC7CC chooser step') from exc
        if not isinstance(chooser_step, Mapping):
            raise ValueError('0x0804C200 chooser step must be a mapping')
        cursor_xy_raw = chooser_step.get('cursor_xy_080bed00')
        if not isinstance(cursor_xy_raw, Sequence) or isinstance(cursor_xy_raw, (str, bytes, bytearray)):
            raise ValueError('0x0804C200 chooser step requires cursor_xy_080bed00 pair')
        cursor_xy = tuple(int(value) for value in cursor_xy_raw)
        if len(cursor_xy) != 2 or not gba_battle_route_valid_cell(*cursor_xy):
            raise ValueError(f'0x0804C200 0x080BED00 cursor xy is invalid: {cursor_xy!r}')
        if 'x' not in chooser_step or 'y' not in chooser_step:
            raise ValueError('0x0804C200 chooser step requires post-0x080BC7CC x/y')
        x = int(chooser_step['x'])
        y = int(chooser_step['y'])
        if not gba_battle_route_valid_cell(x, y):
            raise ValueError(f'0x0804C200 chooser returned invalid cell ({x}, {y})')
        chooser_rc = _battle_ai_required_u16(
            chooser_step.get('return_value'),
            '0x0804C200 0x080BC7CC return',
        )
        row: dict[str, Any] = {
            'prompt_mode_name_getter_addr': 0x080406F0,
            'prompt_mode_table_addr': 0x081E47BC,
            'prompt_format_addr': 0x081E4798,
            'prompt_suffix_addr': 0x081E1A88,
            'prompt_buffer_addr': GBA_BATTLE_DELEGATE_CONFIRM_BUFFER_ADDR,
            'prompt_begin_addr': 0x0804113C,
            'prompt_end_addr': 0x080411AC,
            'cursor_xy_080bed00': {
                'addr': 0x080BED00,
                'object_addr': GBA_BATTLE_CURSOR_OBJECT_ADDR,
                'xy_u16': tuple(cursor_xy),
            },
            'chooser_080bc7cc': {
                'return_value_u16': int(chooser_rc),
                'x_u16': int(x),
                'y_u16': int(y),
                'mode_u16': 4,
                'stack_arg_u32': 0,
            },
            'branch': '',
            'secondary_widget': {},
            'secondary_dispatch_0804c00c': {},
            'activation_0804c088': {},
        }
        if chooser_rc == 0xFFFF:
            confirm = _battle_player_required_result(
                confirm_iter,
                '0x0804C200 cancel 0x0804AF68 confirmation',
            )
            end_all = gba_battle_end_all_commands_0804af68(
                state,
                battle,
                confirm_result_080b0108=confirm,
            )
            row['branch'] = 'chooser_cancel_0xffff_end_all'
            row['end_all_0804af68'] = dict(end_all)
            rows.append(row)
            if int(end_all['return_value']) != 0:
                trace['rows'] = tuple(rows)
                trace['return_reason'] = 'chooser_cancel_end_all_accepted'
                trace['return_value'] = 0
                return _battle_player_persist_selected_unit_step(battle, trace)
            continue

        if chooser_rc == 1:
            setup = _battle_player_secondary_widget_setup_080c5e80(battle)
            descriptor = bytes(
                getattr(battle, 'selected_secondary_widget_descriptor_0200fd48_raw', b'') or b''
            )
            widget_result = _battle_player_required_result(
                widget_iter,
                '0x0804C200 0x080C6478 secondary-widget result',
            )
            row['secondary_widget'] = {
                'setup_080c5e80': dict(setup),
                'presenter_open_addr': GBA_BATTLE_SECONDARY_WIDGET_PRESENTER_OPEN_ADDR,
                'local_copy_080cfd14': {
                    'addr': GBA_BATTLE_SECONDARY_WIDGET_LOCAL_COPY_ADDR,
                    'source_addr': GBA_BATTLE_SECONDARY_WIDGET_DESCRIPTOR_ADDR,
                    'byte_count': 0x14,
                    'copied_raw': descriptor,
                    'aligned_copy16_count': 1,
                    'aligned_copy4_count': 1,
                },
                'selector_080c6478': {
                    'addr': GBA_BATTLE_SECONDARY_WIDGET_SELECTOR_ADDR,
                    'initial_value_u16': 0,
                    'callback_addr': GBA_BATTLE_SECONDARY_WIDGET_CALLBACK_ADDR,
                    'return_value_u16': int(widget_result),
                    'lower_input_state_side_effects_excluded': True,
                },
                'presenter_close_addr': GBA_BATTLE_SECONDARY_WIDGET_PRESENTER_CLOSE_ADDR,
            }
            if widget_result == 0:
                row['branch'] = 'secondary_widget_save'
                row['save_08075dd8'] = {
                    'addr': GBA_BATTLE_SECONDARY_SAVE_ADDR,
                    'return_ignored': True,
                    'native_storage_ui_side_effects_excluded': True,
                }
                rows.append(row)
                continue
            if widget_result == 1:
                load_result = _battle_player_required_result(
                    load_iter,
                    '0x0804C200 0x080760B4 load result',
                )
                row['branch'] = 'secondary_widget_load'
                row['load_080760b4'] = {
                    'addr': GBA_BATTLE_SECONDARY_LOAD_ADDR,
                    'return_value_u16': int(load_result),
                    'native_storage_ui_side_effects_excluded': True,
                }
                rows.append(row)
                if load_result != 0:
                    row['load_success_init_clear_080baea0'] = (
                        gba_battle_clear_init_work_080baea0(state, battle)
                    )
                    trace['rows'] = tuple(rows)
                    trace['return_reason'] = 'secondary_widget_load_success'
                    trace['return_value'] = 0
                    return _battle_player_persist_selected_unit_step(battle, trace)
                continue
            row['branch'] = 'secondary_widget_other_result_retry'
            rows.append(row)
            continue

        if 0x07D0 <= chooser_rc <= 0x07D4:
            index_u8 = (int(chooser_rc) + 0x30) & 0xFF
            confirm: int | None = None
            lower_result: int | None = None
            if index_u8 == 0:
                confirm = _battle_player_required_result(
                    confirm_iter,
                    '0x0804C200 chooser command index 0 0x0804AF68 confirmation',
                )
            else:
                lower_result = _battle_player_required_result(
                    secondary_lower_iter,
                    f'0x0804C200 chooser command index {index_u8} lower result',
                )
            dispatch = gba_battle_secondary_command_dispatch_0804c00c(
                state,
                battle,
                index_u8,
                end_all_confirm_result_080b0108=confirm,
                lower_result_u16=lower_result,
            )
            row['branch'] = f'chooser_secondary_command_{index_u8}'
            row['secondary_dispatch_0804c00c'] = dict(dispatch)
            rows.append(row)
            if int(dispatch['return_value']) == 0:
                trace['rows'] = tuple(rows)
                trace['return_reason'] = f'secondary_command_{index_u8}_completed'
                trace['return_value'] = 0
                return _battle_player_persist_selected_unit_step(battle, trace)
            continue

        occupied_result = _battle_ai_required_u16(
            chooser_step.get('occupied_result_0803e028'),
            '0x0804C200 cell path 0x0803E028 result',
        )
        row['cell_occupancy'] = {
            'occupancy_predicate_addr': 0x0803E028,
            'return_value_u16': int(occupied_result),
            'occupied': occupied_result != 0,
        }
        if occupied_result == 0:
            row['branch'] = 'cell_empty_retry'
            rows.append(row)
            continue
        occupant_id = _battle_ai_required_u16(
            chooser_step.get('occupant_id_0803df98'),
            '0x0804C200 cell path 0x0803DF98 occupant',
        )
        row['cell_occupancy']['occupant_getter_addr'] = GBA_BATTLE_CELL_OCCUPANT_GETTER_ADDR
        row['cell_occupancy']['occupant_id_u16'] = int(occupant_id)
        activation = gba_battle_validate_activate_selected_unit_0804c088(
            state,
            battle,
            occupant_id,
        )
        row['branch'] = 'cell_occupied_activate'
        row['activation_0804c088'] = dict(activation)
        rows.append(row)
        if int(activation['return_value']) != 0:
            trace['rows'] = tuple(rows)
            trace['return_reason'] = 'selected_unit_activated'
            trace['return_value'] = 1
            return _battle_player_persist_selected_unit_step(battle, trace)


def _battle_ai_read_global_flags_02013500(state: Any, label: str) -> int:
    raw = getattr(state, 'gba_global_02013500_raw', b'') if state is not None else b''
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    if not isinstance(raw, bytes) or len(raw) < 4:
        raise ValueError(f'{label} requires the materialized 0x02013500 raw global mirror')
    raw_value = int.from_bytes(raw[:4], 'little')
    decoded_value = int(getattr(state, 'runtime_flags_02013500', raw_value)) & 0xFFFFFFFF
    if decoded_value != raw_value:
        raise ValueError(
            f'{label} 0x02013500 decoded/raw mirrors diverged: 0x{decoded_value:08X} != 0x{raw_value:08X}'
        )
    return int(raw_value)


def _battle_ai_write_global_flags_02013500(state: Any, value: int, label: str) -> dict[str, Any]:
    before = _battle_ai_read_global_flags_02013500(state, label)
    after = int(value)
    if not 0 <= after <= 0xFFFFFFFF:
        raise ValueError(f'{label} 0x02013500 value must be u32, got {value!r}')
    raw = bytearray(bytes(getattr(state, 'gba_global_02013500_raw')))
    raw[:4] = int(after).to_bytes(4, 'little')
    state.gba_global_02013500_raw = bytes(raw)
    state.runtime_flags_02013500 = int(after)
    return {
        'addr': GBA_BATTLE_GLOBAL_FLAGS_ADDR,
        'before_u32': int(before),
        'after_u32': int(after),
        'raw_write_offsets': (0, 1, 2, 3),
    }


def gba_battle_player_step_wrapper_0804c3fc(
    state: Any,
    battle: Any,
    *,
    cursor_seed_xy_0805f5b4: Sequence[int] | None,
    selected_unit_step_results_0804c200: Iterable[int] | None = None,
    target_resolution_results_0804bd8c: Iterable[int] | None = None,
    global_flags_after_c200_02013500: Iterable[int] | None = None,
    selected_unit_step_calls_0804c200: Iterable[Mapping[str, Any]] | None = None,
    target_resolution_calls_0804bd8c: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute ``0x0804C3FC`` with strict explicit or executable lower calls."""
    if (selected_unit_step_results_0804c200 is None) == (selected_unit_step_calls_0804c200 is None):
        raise ValueError(
            '0x0804C3FC requires exactly one of explicit 0x0804C200 results or executable calls'
        )
    if (target_resolution_results_0804bd8c is None) == (target_resolution_calls_0804bd8c is None):
        raise ValueError(
            '0x0804C3FC requires exactly one of explicit 0x0804BD8C results or executable calls'
        )
    selected_call_mode = selected_unit_step_calls_0804c200 is not None
    target_call_mode = target_resolution_calls_0804bd8c is not None
    if selected_call_mode and global_flags_after_c200_02013500 is not None:
        raise ValueError(
            '0x0804C3FC executable 0x0804C200 calls read live 0x02013500; '
            'do not provide post-call global values'
        )
    if not selected_call_mode and global_flags_after_c200_02013500 is None:
        raise ValueError('0x0804C3FC explicit 0x0804C200 results require post-call global values')
    selected_iter = (
        iter(selected_unit_step_calls_0804c200)
        if selected_call_mode
        else iter(selected_unit_step_results_0804c200 or ())
    )
    target_iter = (
        iter(target_resolution_calls_0804bd8c)
        if target_call_mode
        else iter(target_resolution_results_0804bd8c or ())
    )
    post_global_iter = iter(global_flags_after_c200_02013500 or ())
    initial_global = _battle_ai_read_global_flags_02013500(state, '0x0804C3FC entry')
    mode_info = _battle_ai_current_mode_byte_0200f450_2(battle)
    if not bool(mode_info.get('ok', False)):
        raise ValueError('0x0804C3FC requires materialized 0x0200F450+2 current mode')
    mode_i = int(mode_info['mode'])
    trace: dict[str, Any] = {
        'wrapper_addr': GBA_BATTLE_PLAYER_STEP_WRAPPER_ADDR,
        'debug_label_addr': 0x080DF41C,
        'global_flags_addr': GBA_BATTLE_GLOBAL_FLAGS_ADDR,
        'global_flags_entry_u32': int(initial_global),
        'mode_0200f450_2': dict(mode_info),
        'special_bit_0x20_clear_write': {},
        'cursor_seed': {},
        'loop_rows': (),
        'native_debug_cursor_presenter_excluded': True,
        'selected_unit_step_call_mode': 'executable' if selected_call_mode else 'explicit_result',
        'target_resolution_call_mode': 'executable' if target_call_mode else 'explicit_result',
        'selected_unit_step_side_effects_excluded': not selected_call_mode,
        'target_resolution_side_effects_excluded': not target_call_mode,
    }
    if initial_global & 0x20:
        masked = int(initial_global & 0xFFFF8FDF)
        trace['special_bit_0x20_clear_write'] = _battle_ai_write_global_flags_02013500(
            state,
            masked,
            '0x0804C3FC special bit 0x20 clear',
        )
        cursor_layer_calls = ()
    else:
        cursor_layer_calls = (
            (GBA_BATTLE_CURSOR_LAYER_ADDR, 0x22),
            (GBA_BATTLE_CURSOR_LAYER_ADDR, 0x22),
        )
    initial_eligibility = gba_battle_current_mode_no_eligible_08040340(
        state,
        battle,
        mode_i,
        0,
    )
    if int(initial_eligibility['return_value']) == 0:
        if cursor_seed_xy_0805f5b4 is None or len(tuple(cursor_seed_xy_0805f5b4)) != 2:
            raise ValueError('0x0804C3FC requires explicit 0x0805F5B4 cursor x/y when a unit is eligible')
        cursor_xy = tuple(int(value) for value in tuple(cursor_seed_xy_0805f5b4))
        if any(value < 0 or value > 0xFFFF for value in cursor_xy):
            raise ValueError(f'0x0805F5B4 cursor x/y must be u16, got {cursor_xy!r}')
        trace['cursor_seed'] = {
            'eligibility_08040340': dict(initial_eligibility),
            'cursor_seed_addr': GBA_BATTLE_CURSOR_SEED_ADDR,
            'cursor_seed_args': (4, 0),
            'cursor_xy_u16': cursor_xy,
            'cursor_layer_calls_080b60d0': tuple(cursor_layer_calls),
            'cursor_draw_addr': GBA_BATTLE_CURSOR_DRAW_ADDR,
            'cursor_object_addr': GBA_BATTLE_CURSOR_OBJECT_ADDR,
        }
    else:
        trace['cursor_seed'] = {
            'eligibility_08040340': dict(initial_eligibility),
            'skipped': True,
        }

    loops: list[dict[str, Any]] = []
    while True:
        eligibility = gba_battle_current_mode_no_eligible_08040340(
            state,
            battle,
            mode_i,
            0,
        )
        if int(eligibility['return_value']) != 0:
            trace['loop_rows'] = tuple(loops)
            trace['return_reason'] = '0x08040340_no_eligible_unit'
            trace['return_value'] = 0
            return trace
        selected_trace: dict[str, Any] = {}
        try:
            selected_input = next(selected_iter)
        except StopIteration as exc:
            raise ValueError('0x0804C3FC requires another 0x0804C200 result/call') from exc
        if selected_call_mode:
            if not isinstance(selected_input, Mapping):
                raise ValueError('0x0804C3FC executable 0x0804C200 call must be a mapping')
            selected_trace = gba_battle_selected_unit_step_0804c200(
                state,
                battle,
                **dict(selected_input),
            )
            selected_result = int(selected_trace['return_value'])
        else:
            selected_result = int(selected_input)
            if not 0 <= selected_result <= 0xFFFF:
                raise ValueError(f'0x0804C200 result must be u16, got {selected_result!r}')
        row: dict[str, Any] = {
            'eligibility_08040340': dict(eligibility),
            'selected_unit_step_addr': GBA_BATTLE_SELECTED_UNIT_STEP_ADDR,
            'selected_unit_step_result_u16': int(selected_result),
            'selected_unit_step_trace': dict(selected_trace),
            'target_resolution': {},
            'post_c200_global_write': {},
        }
        if selected_result == 0:
            if selected_call_mode:
                post_global = _battle_ai_read_global_flags_02013500(
                    state,
                    '0x0804C3FC live post-0x0804C200 return-zero flags',
                )
                row['post_c200_global_read'] = {
                    'addr': GBA_BATTLE_GLOBAL_FLAGS_ADDR,
                    'value_u32': int(post_global),
                }
            else:
                try:
                    post_global = int(next(post_global_iter))
                except StopIteration as exc:
                    raise ValueError(
                        '0x0804C3FC requires explicit 0x02013500 after zero 0x0804C200 result'
                    ) from exc
                row['post_c200_global_write'] = _battle_ai_write_global_flags_02013500(
                    state,
                    post_global,
                    '0x0804C3FC post-0x0804C200 return-zero flags',
                )
            loops.append(row)
            trace['loop_rows'] = tuple(loops)
            trace['return_reason'] = '0x0804c200_zero_global_bit_0x04' if post_global & 4 else '0x0804c200_zero'
            trace['return_value'] = 1 if post_global & 4 else 0
            return trace
        target_trace: dict[str, Any] = {}
        try:
            target_input = next(target_iter)
        except StopIteration as exc:
            raise ValueError('0x0804C3FC requires another 0x0804BD8C result/call') from exc
        if target_call_mode:
            if not isinstance(target_input, Mapping):
                raise ValueError('0x0804C3FC executable 0x0804BD8C call must be a mapping')
            target_trace = gba_battle_context_target_resolution_0804bd8c(
                state,
                battle,
                **dict(target_input),
            )
            target_result = int(target_trace['return_value'])
        else:
            target_result = int(target_input)
            if not 0 <= target_result <= 0xFFFF:
                raise ValueError(f'0x0804BD8C result must be u16, got {target_result!r}')
        row['target_resolution'] = {
            'addr': GBA_BATTLE_CONTEXT_TARGET_RESOLUTION_ADDR,
            'result_u16': int(target_result),
            'trace': dict(target_trace),
        }
        loops.append(row)
        if target_result != 0:
            trace['loop_rows'] = tuple(loops)
            trace['return_reason'] = '0x0804bd8c_nonzero'
            trace['return_value'] = 1
            return trace


def _battle_ai_next_raw_input_0807f5f0(
    iterator: Any,
    consumed: list[int],
    label: str,
) -> int:
    try:
        value = int(next(iterator))
    except StopIteration as exc:
        raise ValueError(f'{label} requires another explicit 0x0807F5F0 raw input code') from exc
    if not 0 <= value <= 0x03FF:
        raise ValueError(
            f'{label} raw input must be in the native 10-bit 0x0000..0x03FF range, got 0x{value:X}'
        )
    consumed.append(int(value))
    return int(value)


def _battle_ai_delegate_cancel_window_0804c594(
    raw_input_iter: Any,
    consumed: list[int],
) -> dict[str, Any]:
    """Execute only the exact input/polling semantics of ``0x0804C594``."""
    release_polls: list[int] = []
    while True:
        raw = _battle_ai_next_raw_input_0807f5f0(
            raw_input_iter,
            consumed,
            '0x0804C594 initial A-release loop',
        )
        release_polls.append(int(raw))
        if (raw & 1) == 0:
            break

    tick_polls: list[int] = []
    countdown_updates: list[dict[str, int]] = []
    accepted = False
    end_reason = 'timeout_after_tick_300'
    break_tick = 301
    for tick in range(0x12C + 1):
        raw = _battle_ai_next_raw_input_0807f5f0(
            raw_input_iter,
            consumed,
            f'0x0804C594 tick {tick}',
        )
        tick_polls.append(int(raw))
        if raw == 2:
            accepted = True
            end_reason = 'b_exact_accept'
            break_tick = int(tick)
            break
        if raw == 1:
            end_reason = 'a_exact_reject'
            break_tick = int(tick)
            break
        # The binary also compares against 0x2000.  0x0807F5F0 is fed by the
        # 10-bit cached key mask, so the strict input surface above makes that
        # compare unreachable instead of manufacturing a non-native key code.
        if tick % 0x3C == 0x3B:
            countdown_updates.append({
                'tick': int(tick),
                'remaining': int(4 - (tick // 0x3C)),
            })
    return {
        'window_addr': GBA_BATTLE_DELEGATE_CANCEL_WINDOW_ADDR,
        'raw_input_getter_addr': GBA_BATTLE_RAW_INPUT_GETTER_ADDR,
        'initial_a_release_polls': tuple(release_polls),
        'tick_polls': tuple(tick_polls),
        'countdown_updates': tuple(countdown_updates),
        'accepted': bool(accepted),
        'return_value': 1 if accepted else 0,
        'end_reason': str(end_reason),
        'break_tick': int(break_tick),
        'frame_advance_count_08036544': int(len(tick_polls) if break_tick == 301 else break_tick),
        'unreachable_compare_raw': 0x2000,
        'native_input_mask': 0x03FF,
        'presenter_and_restore_effects_excluded': True,
    }


def gba_battle_early_per_step_command_gate_0804c818(
    state: Any,
    battle: Any,
    mode: int,
    *,
    human_force_flags_0201351d: Sequence[int],
    work_0200fd28_u16: int,
    global_flags_02013500_u32: int,
    raw_input_codes_0807f5f0: Iterable[int],
    delegate_prompt_result_080b00d8: int | None,
    player_gate_result_0804c3fc: int | None,
    auto_runner_result_08023780: int | None,
) -> dict[str, Any]:
    """Execute the closed control/data bridge of ``0x0804C818``.

    Native UI/presenter drawing is outside this helper.  Every native return
    that controls this wrapper is an explicit input: raw key polls, the
    ``0x080B00D8`` confirmation result, and the already-resolved returns of
    ``0x0804C3FC`` / ``0x08023780``.  Only the confirmed delegated-bit apply
    tail is mutated here.
    """
    mode_i = int(mode)
    if not 0 <= mode_i <= 0xFF:
        raise ValueError(f'0x0804C818 mode must be u8, got {mode!r}')
    work_i = int(work_0200fd28_u16)
    if not 0 <= work_i <= 0xFFFF:
        raise ValueError(f'0x0200FD28 work value must be u16, got {work_0200fd28_u16!r}')
    global_i = int(global_flags_02013500_u32)
    if not 0 <= global_i <= 0xFFFFFFFF:
        raise ValueError(f'0x02013500 flags must be u32, got {global_flags_02013500_u32!r}')
    if raw_input_codes_0807f5f0 is None:
        raise ValueError('0x0804C818 requires an explicit 0x0807F5F0 raw input iterable')
    raw_input_iter = iter(raw_input_codes_0807f5f0)
    consumed: list[int] = []

    prefix = _battle_ai_early_per_step_active_prefix_0804c818(state, battle, mode_i)
    first, first_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, mode_i)
    first_id = int(getattr(first, 'id', 0xFFFF)) if first is not None else 0xFFFF
    current_gate = _battle_ai_current_officer_gate_0805c5dc(
        state,
        battle,
        first,
        human_force_flags_0201351d=human_force_flags_0201351d,
    )
    trace: dict[str, Any] = {
        'gate_addr': GBA_BATTLE_EARLY_PER_STEP_COMMAND_GATE_ADDR,
        'mode': int(mode_i),
        'first_officer_id_0803fe9c': int(first_id),
        'active_prefix_through_080bb7c8': dict(prefix),
        'current_officer_gate_0805c5dc': dict(current_gate),
        'work_addr_0200fd28': GBA_BATTLE_EARLY_GATE_WORK_ADDR,
        'work_0200fd28_u16': int(work_i),
        'work_0200fd28_read': False,
        'secret_chord': GBA_BATTLE_SECRET_MANUAL_CHORD,
        'global_flags_addr': GBA_BATTLE_GLOBAL_FLAGS_ADDR,
        'global_flags_02013500_u32': int(global_i),
        'delegate_gate_suppressed_by_bit_0x20': False,
        'all_delegated_0804c534': {},
        'delegate_cancel_window_0804c594': {},
        'delegate_prompt_080b00d8': {},
        'delegate_clear_writes_0805be58': (),
        'player_gate_0804c3fc': {},
        'raw_input_codes_consumed_0807f5f0': (),
        'native_presenter_effects_excluded': True,
        'ordinary_player_action_resolve_excluded': True,
    }

    def finish_auto(reason: str) -> dict[str, Any]:
        auto_result = _battle_ai_required_u16(
            auto_runner_result_08023780,
            '0x0804C818 0x08023780 return',
        )
        trace['dispatch_addr'] = GBA_BATTLE_CURRENT_MODE_AUTO_RUNNER_ADDR
        trace['dispatch_reason'] = str(reason)
        trace['auto_runner_result_08023780'] = int(auto_result)
        trace['return_value'] = int(auto_result)
        trace['raw_input_codes_consumed_0807f5f0'] = tuple(consumed)
        return trace

    if not bool(current_gate['value']):
        trace['work_0200fd28_read'] = True
        if work_i == 0:
            return finish_auto('current_officer_not_human_and_work_0200fd28_zero')
        chord_poll = _battle_ai_next_raw_input_0807f5f0(
            raw_input_iter,
            consumed,
            '0x0804C818 secret manual chord check',
        )
        trace['secret_chord_poll_0807f5f0'] = int(chord_poll)
        if chord_poll != GBA_BATTLE_SECRET_MANUAL_CHORD:
            return finish_auto('current_officer_not_human_and_secret_chord_mismatch')

    if global_i & 0x20:
        trace['delegate_gate_suppressed_by_bit_0x20'] = True
    else:
        all_delegated = _battle_ai_all_delegated_0804c534(state, battle, mode_i)
        trace['all_delegated_0804c534'] = dict(all_delegated)
        if bool(all_delegated['value']):
            if first is None:
                raise ValueError('0x0804C594 requires a materialized first officer for the mode')
            window = _battle_ai_delegate_cancel_window_0804c594(raw_input_iter, consumed)
            trace['delegate_cancel_window_0804c594'] = dict(window)
            if bool(window['accepted']):
                prompt_result = _battle_ai_required_u16(
                    delegate_prompt_result_080b00d8,
                    '0x0804C818 0x080B00D8 delegate confirmation return',
                )
                trace['delegate_prompt_080b00d8'] = {
                    'call_addr': GBA_BATTLE_CONFIRM_PROMPT_ADDR,
                    'buffer_addr': GBA_BATTLE_DELEGATE_CONFIRM_BUFFER_ADDR,
                    'format_addr': GBA_BATTLE_DELEGATE_CONFIRM_FORMAT_ADDR,
                    'format_officer_id': int(first_id),
                    'arg1': 0,
                    'result_u16': int(prompt_result),
                    'accepted': bool(prompt_result != 0),
                }
                if prompt_result != 0:
                    writes: list[dict[str, Any]] = []
                    for officer, unit in _battle_ai_mode_ring_rows_0803fe9c(
                        state,
                        battle,
                        mode_i,
                        include_active_head_bit_clear=True,
                    ):
                        writes.append(_battle_ai_set_linked_root_delegated_0805be58(
                            state,
                            battle,
                            officer,
                            unit,
                            0,
                        ))
                    trace['delegate_clear_writes_0805be58'] = tuple(writes)

    player_result = _battle_ai_required_u16(
        player_gate_result_0804c3fc,
        '0x0804C818 0x0804C3FC return',
    )
    trace['player_gate_0804c3fc'] = {
        'call_addr': GBA_BATTLE_PLAYER_STEP_WRAPPER_ADDR,
        'result_u16': int(player_result),
    }
    if player_result != 0:
        trace['dispatch_addr'] = None
        trace['dispatch_reason'] = '0x0804c3fc_nonzero_forces_wrapper_return_one'
        trace['return_value'] = 1
        trace['raw_input_codes_consumed_0807f5f0'] = tuple(consumed)
        return trace
    return finish_auto('0x0804c3fc_returned_zero')


def _battle_ai_retreat_city_candidates_080ac36c_0x80(state: Any, battle: Any) -> dict[str, Any]:
    city_info = _battle_ai_current_battle_city_id_0200f450_7(battle)
    city = _get_city(state, int(city_info.get('city_id', -1) or -1))
    ids: list[int] = []
    if city is not None:
        for raw in list(getattr(city, 'connected_cities', []) or []):
            try:
                cid = int(raw)
            except Exception:
                continue
            if cid < 0 or cid == 0xFF or _get_city(state, cid) is None:
                continue
            if cid not in ids:
                ids.append(cid)
    return {
        'builder_addr': GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR,
        'selector': 0x80,
        'current_city': dict(city_info),
        'candidate_city_ids': tuple(ids),
        'scan_city_ids': tuple(ids),
    }


def _battle_ai_city_candidate_filter_080ac090(state: Any, current_city: Any, candidate_city: Any, selector: int) -> dict[str, Any]:
    selector_i = int(selector) & 0xFFFF
    current_owner = _battle_ai_city_owner_force_080a8960(current_city)
    candidate_owner = _battle_ai_city_owner_force_080a8960(candidate_city)
    candidate_neutral = candidate_owner == 0xFF
    same_owner = candidate_owner == current_owner and not candidate_neutral
    accepted = False
    reason = 'selector_rejected'
    if selector_i & 0x80:
        accepted = True
        reason = 'selector_0x80_accepts_neighbor'
    elif selector_i == 0:
        accepted = True
        reason = 'selector_zero_accepts_neighbor'
    else:
        if selector_i & 0x04 and candidate_neutral:
            accepted = True
            reason = 'selector_0x04_accepts_neutral'
        elif selector_i & 0x01 and same_owner:
            accepted = True
            reason = 'selector_0x01_accepts_same_owner'
        elif (
            selector_i & 0x02
            and current_owner != 0xFF
            and candidate_owner != 0xFF
            and candidate_owner != current_owner
        ):
            accepted = True
            reason = 'selector_0x02_accepts_different_non_neutral_owner'
    return {
        'filter_addr': GBA_BATTLE_CITY_CANDIDATE_FILTER_ADDR,
        'selector': selector_i,
        'current_city_id': int(getattr(current_city, 'id', -1)) if current_city is not None else -1,
        'candidate_city_id': int(getattr(candidate_city, 'id', -1)) if candidate_city is not None else -1,
        'current_owner_080a8960': int(current_owner),
        'candidate_owner_080a8960': int(candidate_owner),
        'candidate_neutral_080aa7c8': bool(candidate_neutral),
        'same_owner': bool(same_owner),
        'accepted': bool(accepted),
        'reason': reason,
    }


def _battle_ai_city_candidates_080ac36c(state: Any, battle: Any, selector: int) -> dict[str, Any]:
    selector_i = int(selector) & 0xFFFF
    city_info = _battle_ai_current_battle_city_id_0200f450_7(battle)
    city = _get_city(state, int(city_info.get('city_id', -1) or -1))
    ids: list[int] = []
    trace: list[dict[str, Any]] = []
    if city is not None:
        for raw in list(getattr(city, 'connected_cities', []) or []):
            try:
                cid = int(raw)
            except Exception:
                continue
            candidate = _get_city(state, cid)
            if cid < 0 or cid == 0xFF or candidate is None:
                continue
            rec = _battle_ai_city_candidate_filter_080ac090(
                state,
                city,
                candidate,
                selector_i,
            )
            trace.append(rec)
            if bool(rec.get('accepted', False)) and cid not in ids:
                ids.append(cid)
    return {
        'builder_addr': GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR,
        'selector': int(selector_i),
        'filter_addr': GBA_BATTLE_CITY_CANDIDATE_FILTER_ADDR,
        'current_city': dict(city_info),
        'candidate_city_ids': tuple(ids),
        'scan_city_ids': tuple(ids),
        'scan_trace': tuple(trace),
    }


def _battle_ai_retreat_city_candidates_080ac36c_selector5(state: Any, battle: Any) -> dict[str, Any]:
    return _battle_ai_city_candidates_080ac36c(state, battle, 5)


def _battle_ai_active_battle_officer_ids(battle: Any) -> tuple[int, ...]:
    ids: list[int] = []
    for unit in list(getattr(battle, 'units', []) or []):
        raw_ids = [getattr(unit, 'officer_id', -1), getattr(unit, 'linked_root_officer_id', -1)]
        raw_ids.extend(list(getattr(unit, 'linked_member_officer_ids', []) or []))
        for raw in raw_ids:
            try:
                oid = int(raw)
            except Exception:
                continue
            if oid >= 0 and oid not in ids:
                ids.append(oid)
    return tuple(ids)


def _battle_ai_officer_list_0800a9e4(state: Any, battle: Any, selector: int) -> dict[str, Any]:
    selector_i = int(selector) & 0xFFFF
    city_info = _battle_ai_current_battle_city_id_0200f450_7(battle)
    city = _get_city(state, int(city_info.get('city_id', -1) or -1))
    ids: list[int] = []
    trace: list[dict[str, Any]] = []
    active_ids = set(_battle_ai_active_battle_officer_ids(battle))
    if city is not None and selector_i == 0x10:
        owner = _battle_ai_city_owner_force_080a8960(city)
        for raw in list(getattr(city, 'stationed_officers', []) or []):
            try:
                oid = int(raw)
            except Exception:
                continue
            officer = _get_officer(state, oid)
            accepted = False
            reason = 'not_resident_waiting_officer'
            if officer is None:
                reason = 'missing_officer'
            elif not bool(getattr(officer, 'is_alive', True)):
                reason = 'dead_officer'
            elif bool(getattr(officer, 'is_captured', False)):
                reason = 'captured_officer'
            elif int(getattr(officer, 'city_id', -1)) != int(getattr(city, 'id', -2)):
                reason = 'different_city'
            elif owner != 0xFF and _battle_ai_officer_owner_force_08006f48(officer) != owner:
                reason = 'different_owner'
            elif oid in active_ids:
                reason = 'active_battle_unit_excluded_from_waiting_list'
            else:
                accepted = True
                reason = 'selector_0x10_waiting_resident'
                if oid not in ids:
                    ids.append(oid)
            trace.append({
                'officer_id': int(oid),
                'accepted': bool(accepted),
                'reason': reason,
                'selector': selector_i,
                'filter_addr': GBA_BATTLE_OFFICER_LIST_FILTER_ADDR,
            })
    elif city is not None and selector_i == 0x80:
        for officer in list(getattr(state, 'officers', []) or []):
            try:
                oid = int(getattr(officer, 'id', -1))
            except Exception:
                continue
            if oid < 0:
                continue
            accepted = bool(getattr(officer, 'is_captured', False)) and int(getattr(officer, 'city_id', -1)) == int(getattr(city, 'id', -2))
            trace.append({
                'officer_id': int(oid),
                'accepted': bool(accepted),
                'reason': 'selector_0x80_city_captive' if accepted else 'not_city_captive',
                'selector': selector_i,
                'filter_addr': GBA_BATTLE_OFFICER_LIST_FILTER_ADDR,
            })
            if accepted and oid not in ids:
                ids.append(oid)
        ids.sort()
    return {
        'builder_addr': GBA_BATTLE_OFFICER_LIST_BUILDER_ADDR,
        'filter_addr': GBA_BATTLE_OFFICER_LIST_FILTER_ADDR,
        'selector': selector_i,
        'current_city': dict(city_info),
        'officer_ids': tuple(ids),
        'count': len(ids),
        'active_battle_officer_ids': tuple(sorted(active_ids)),
        'scan_trace': tuple(trace),
    }


def _battle_ai_retreat_target_selector_080583d0(state: Any, battle: Any, actor: Any, *, mode: int) -> dict[str, Any]:
    city_list = _battle_ai_retreat_city_candidates_080ac36c_selector5(state, battle)
    candidates: list[dict[str, Any]] = []
    for cid in tuple(city_list.get('scan_city_ids', ()) or ()):
        city = _get_city(state, int(cid))
        candidates.append({
            'city_id': int(cid),
            'tag': 0x0D,
            'tag_reason': 'selector_5_retreat_followup_city',
            'metric_080a8724': _battle_ai_city_metric_080a8724(city),
        })
    picked = _battle_ai_retreat_city_auto_picker_08057944(candidates)
    return {
        'selector_addr': GBA_BATTLE_RETREAT_WAITING_TARGET_SELECTOR_ADDR,
        'mode': int(mode),
        'city_list': dict(city_list),
        'candidate_count': len(candidates),
        'auto_picker_08057944': dict(picked),
        'selected_city_id': int(picked.get('selected_city_id', 0xFF)) & 0xFF,
    }


def _battle_ai_prisoner_target_selector_08058760(state: Any, battle: Any, actor: Any) -> dict[str, Any]:
    selected = _battle_ai_retreat_target_selector_080583d0(state, battle, actor, mode=1)
    return {
        **selected,
        'selector_addr': GBA_BATTLE_RETREAT_PRISONER_TARGET_SELECTOR_ADDR,
        'target_apply_addr': GBA_BATTLE_RETREAT_PRISONER_TARGET_APPLY_ADDR,
    }


def _battle_ai_retreat_destination_predicate_0805caa8(state: Any, battle: Any, actor: Any) -> dict[str, Any]:
    city_list = _battle_ai_retreat_city_candidates_080ac36c_0x80(state, battle)
    actor_force = _battle_ai_officer_owner_force_08006f48(actor)
    trace: list[dict[str, Any]] = []
    for cid in tuple(city_list.get('scan_city_ids', ()) or ()):
        city = _get_city(state, int(cid))
        owner = _battle_ai_city_owner_force_080a8960(city)
        neutral = owner == 0xFF
        same_owner = owner == actor_force
        rec = {
            'city_id': int(cid),
            'city_owner_force_080a8960': int(owner),
            'officer_owner_force_08006f48': int(actor_force),
            'neutral_080aa7c8': bool(neutral),
            'same_owner': bool(same_owner),
        }
        trace.append(rec)
        if same_owner:
            return {
                'predicate_addr': GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR,
                'value': True,
                'reason': 'candidate_same_owner_force',
                'city_list': dict(city_list),
                'scan_trace': tuple(trace),
                'city_owner_getter_addr': GBA_BATTLE_CITY_OWNER_FORCE_GETTER_ADDR,
                'officer_owner_getter_addr': GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR,
                'neutral_predicate_addr': GBA_BATTLE_RETREAT_CITY_NEUTRAL_PREDICATE_ADDR,
            }
        if neutral:
            return {
                'predicate_addr': GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR,
                'value': True,
                'reason': 'candidate_neutral_0xff_owner',
                'city_list': dict(city_list),
                'scan_trace': tuple(trace),
                'city_owner_getter_addr': GBA_BATTLE_CITY_OWNER_FORCE_GETTER_ADDR,
                'officer_owner_getter_addr': GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR,
                'neutral_predicate_addr': GBA_BATTLE_RETREAT_CITY_NEUTRAL_PREDICATE_ADDR,
            }
    return {
        'predicate_addr': GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR,
        'value': False,
        'reason': 'no_same_owner_or_neutral_candidate',
        'city_list': dict(city_list),
        'scan_trace': tuple(trace),
        'city_owner_getter_addr': GBA_BATTLE_CITY_OWNER_FORCE_GETTER_ADDR,
        'officer_owner_getter_addr': GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR,
        'neutral_predicate_addr': GBA_BATTLE_RETREAT_CITY_NEUTRAL_PREDICATE_ADDR,
    }


def _battle_ai_side_pressure_score_08023ab8(state: Any, battle: Any, side: int) -> dict[str, Any]:
    side_i = int(side) & 1
    aggregate = _battle_ai_side_aggregate_0802e014(state, battle, side_i, 0)
    acc = aggregate // 100
    city_soldiers = 0
    if side_i == 0 and _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
        city_soldiers = _battle_ai_current_city_soldiers_080a8724(state, battle)
        acc += city_soldiers
    denom = (acc // 3) + 1
    food = int(gba_battle_side_local_food_getter(state, side_i).get('value', 0) or 0)
    score = min(0x1E, food // max(1, denom))
    return {
        'score': int(score),
        'side': side_i,
        'aggregate_0802e014': int(aggregate),
        'aggregate_hundreds_0802e094': int(aggregate // 100),
        'city_soldiers_080a8724': int(city_soldiers),
        'denom_080cbfb0_plus_1': int(denom),
        'side_local_food_0803da04': int(food),
        'score_addr': GBA_BATTLE_SIDE_PRESSURE_SCORE_ADDR,
    }


def _battle_ai_strategy_scratch_refresh_08023050(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    *,
    append_history: bool = True,
) -> dict[str, Any]:
    current_side = int(side) & 1
    opposite_side = current_side ^ 1
    current_primary = _battle_ai_primary_active_officer_08040110(state, battle, current_side)
    opposite_primary = _battle_ai_primary_active_officer_08040110(state, battle, opposite_side)
    same_count, same_mode_trace = _battle_ai_mode_count_08040834_for_side(state, battle, current_side, include_active_head_bit_clear=False)
    opposite_count, opposite_mode_trace = _battle_ai_mode_count_08040834_for_side(state, battle, opposite_side, include_active_head_bit_clear=False)
    current_aggregate = _battle_ai_side_aggregate_0802e014(state, battle, current_side, 0)
    opposite_aggregate = _battle_ai_side_aggregate_0802e014(state, battle, opposite_side, 0)
    current_aggregate_plus1 = current_aggregate + 1
    if current_aggregate_plus1 < (opposite_aggregate // 100):
        efb0 = 0x2710
        efb0_saturated = True
    else:
        efb0 = (opposite_aggregate * 100) // max(1, current_aggregate_plus1)
        efb0_saturated = False
    special_terrain_gate = _battle_ai_special_terrain_global_gate_0803f000(battle)
    direct_gate = _battle_ai_direct_move_current_gate_0803efbc(battle)
    if current_side == 0 and (special_terrain_gate != 0 or direct_gate != 0):
        efb0 >>= 1
        efb0_halved = True
    else:
        efb0_halved = False
    current_pressure = _battle_ai_side_pressure_score_08023ab8(state, battle, current_side)
    opposite_pressure = _battle_ai_side_pressure_score_08023ab8(state, battle, opposite_side)
    efb6 = int(current_pressure.get('score', 0)) & 0xFF
    efb7 = int(opposite_pressure.get('score', 0)) & 0xFF
    selected_strength = max(0, _troops(actor, actor_unit)) + 1
    efba = min(100, (selected_strength * 100) // max(1, current_aggregate_plus1))
    current_work_byte0 = _battle_ai_current_work_byte_0200f450(battle, 0)
    efc4 = 0xFFFF
    if efb6 < efb7:
        threshold = ((0x1E - current_work_byte0) * 9) // 10
        if efb6 < threshold:
            efc4 = current_side
    else:
        threshold = ((0x1E - current_work_byte0) * 4) // 5
        if efb7 < threshold:
            efc4 = opposite_side
    gate_state = _battle_ai_gate_state_0803eea8(battle)
    efc2 = 0
    if efc4 == 0xFFFF and direct_gate != 0 and gate_state <= 0x3B:
        efc4 = 0
        efc2 = 1
    opposite_candidates = tuple(
        int(oid)
        for rec in opposite_mode_trace
        for oid in tuple(rec.get('officer_ids', ()) or ())
    )
    record = {
        'ok': True,
        'refresh_addr': GBA_BATTLE_STRATEGY_SCRATCH_REFRESH_ADDR,
        'actor_officer_id': int(getattr(actor, 'id', -1)),
        'actor_side': int(current_side),
        'current_mode_byte': int(getattr(battle, 'current_mode_byte', -1)) if battle is not None else -1,
        'current_side_0803ff80': int(current_side),
        'opposite_side': int(opposite_side),
        'efbc_current_primary_08040110': int(current_primary),
        'efbe_opposite_primary_08040110': int(opposite_primary),
        'efc0_current_primary_active_08009040': int(_battle_ai_active_predicate_08009040(current_primary)),
        'efb2_same_side_mode_count_08040834': int(same_count),
        'efb4_opposite_side_mode_count_08040834': int(opposite_count),
        'current_aggregate_0802e014': int(current_aggregate),
        'current_aggregate_plus1': int(current_aggregate_plus1),
        'opposite_aggregate_0802e014': int(opposite_aggregate),
        'efb0_opposite_over_current_ratio': int(efb0),
        'efb0': int(efb0),
        'efb0_saturated_0x2710': bool(efb0_saturated),
        'efb0_halved_by_side0_gate': bool(efb0_halved),
        'efb6_current_pressure_08023ab8': int(efb6),
        'efb7_opposite_pressure_08023ab8': int(efb7),
        'efb8_selected_strength_plus1_0805acf8': int(selected_strength),
        'efba_selected_share': int(efba),
        'efc4_weaker_side_selector': int(efc4),
        'efc2_special_gate_forced_selector': int(efc2),
        'current_pressure_detail': dict(current_pressure),
        'opposite_pressure_detail': dict(opposite_pressure),
        'special_terrain_gate_0803f000': int(special_terrain_gate),
        'direct_move_current_gate_0803efbc': int(direct_gate),
        'gate_state_0803eea8': int(gate_state),
        'current_work_byte0_0200f450': int(current_work_byte0),
        'opposite_candidate_list_080408f4': opposite_candidates,
        'same_side_mode_ring_trace_08040834': tuple(same_mode_trace),
        'opposite_side_mode_ring_trace_08040834': tuple(opposite_mode_trace),
        'scratch_field_addrs': {
            'efb0': GBA_BATTLE_STRATEGY_SCRATCH_EFB0_ADDR,
            'efb2': GBA_BATTLE_STRATEGY_SCRATCH_EFB2_ADDR,
            'efb4': GBA_BATTLE_STRATEGY_SCRATCH_EFB4_ADDR,
            'efb6': GBA_BATTLE_STRATEGY_SCRATCH_EFB6_ADDR,
            'efb7': GBA_BATTLE_STRATEGY_SCRATCH_EFB7_ADDR,
            'efb8': GBA_BATTLE_STRATEGY_SCRATCH_EFB8_ADDR,
            'efba': GBA_BATTLE_STRATEGY_SCRATCH_EFBA_ADDR,
            'efbc': GBA_BATTLE_STRATEGY_SCRATCH_EFBC_ADDR,
            'efbe': GBA_BATTLE_STRATEGY_SCRATCH_EFBE_ADDR,
            'efc0': GBA_BATTLE_STRATEGY_SCRATCH_EFC0_ADDR,
            'efc2': GBA_BATTLE_STRATEGY_SCRATCH_EFC2_ADDR,
            'efc4': GBA_BATTLE_STRATEGY_SCRATCH_EFC4_ADDR,
        },
        'mode_ring_source': 'runtime_b_mode_next_0805a890',
        'native_mode_ring_byte_materialized': True,
    }
    if battle is not None:
        try:
            battle.last_ai_strategy_scratch = dict(record)
            if append_history:
                history = list(getattr(battle, 'ai_strategy_scratch_history', []) or [])
                history.append(dict(record))
                battle.ai_strategy_scratch_history = history[-64:]
        except Exception:
            pass
    return record


def _battle_ai_targeted_defection_picker_08022ee4(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> dict[str, Any] | None:
    actor_id = int(getattr(actor, 'id', -1))
    actor_force = int(getattr(actor, 'force_id', -1))
    trace: list[dict[str, Any]] = []
    roots = [(off, unit) for off, unit, _ in _alive_unit_rows(state, battle, 1 - int(side))]

    def member_packet(root: Any, unit: Any, member: Any, picker_name: str, picker_addr: int, callback_addr: int, gate: dict[str, Any], score: Mapping[str, Any] | None = None) -> dict[str, Any]:
        x, y = _unit_xy(root, unit)
        member_id = int(getattr(member, 'id', -1))
        return {
            'picker_name': picker_name,
            'picker_addr': int(picker_addr),
            'callback_addr': int(callback_addr),
            'target_unit_officer_id': int(getattr(root, 'id', -1)),
            'target_member_id': member_id,
            'target_officer_id': member_id,
            'target_name': _officer_name(member, member_id),
            'target_x': int(x),
            'target_y': int(y),
            'target_troops': _troops(member, unit if member_id == int(getattr(root, 'id', -1)) else None),
            'root_officer_id': int(getattr(root, 'id', -1)),
            'root_name': _officer_name(root, -1),
            'hard_gate': dict(gate),
            'score_detail': dict(score or {}),
        }

    for picker_name, picker_addr, callback_addr, flag_kind in (
        ('0x08024B18_mole', GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_ADDR, GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_CALLBACK_ADDR, 'mole'),
        ('0x08024C40_broken', GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_B_ADDR, GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_B_CALLBACK_ADDR, 'broken'),
    ):
        for root, unit in roots:
            gate = _battle_ai_defection_hard_gate_08032020(state, actor, root, unit)
            members = _battle_ai_linked_member_officers(state, root)
            hit: dict[str, Any] | None = None
            for member in members:
                owner_ok = _battle_ai_mole_owner_force_slot_08007110(member) == actor_force
                flag_ok = _battle_ai_has_defection_mole_08008f24(member) if flag_kind == 'mole' else _battle_ai_has_defection_broken_08008f4c(member)
                if flag_ok and owner_ok and bool(gate.get('allowed', False)):
                    hit = member_packet(root, unit, member, picker_name, picker_addr, callback_addr, gate)
                    break
            trace.append({
                'picker_name': picker_name,
                'picker_addr': int(picker_addr),
                'callback_addr': int(callback_addr),
                'root_officer_id': int(getattr(root, 'id', -1)),
                'member_count': len(members),
                'selected_member_id': int(hit.get('target_member_id', -1)) if hit else -1,
                'hard_gate': dict(gate),
            })
            if hit is not None:
                hit['picker_trace'] = tuple(trace)
                return hit

    gold = gba_battle_side_local_gold_getter(state, int(side))
    if int(gold.get('value', 0) or 0) <= 0x64:
        trace.append({'picker_name': '0x08024D68_score', 'picker_addr': GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_ADDR, 'skipped_reason': 'side_local_gold_le_0x64', 'side_local_gold': dict(gold)})
        return None
    roll = int(rng.rand(0x42)) if hasattr(rng, 'rand') else 1
    if roll != 0:
        trace.append({'picker_name': '0x08024D68_score', 'picker_addr': GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_ADDR, 'skipped_reason': 'rng_gate_nonzero', 'rng_mod_0x42': int(roll), 'side_local_gold': dict(gold)})
        return None
    scratch = dict(getattr(battle, 'last_ai_strategy_scratch', {}) or {})
    if int(scratch.get('actor_officer_id', -2)) != actor_id or int(scratch.get('actor_side', -1)) != (int(side) & 1):
        scratch = _battle_ai_strategy_scratch_refresh_08023050(state, battle, actor, actor_unit, int(side), append_history=False)
    efb0 = int(scratch.get('efb0', scratch.get('efb0_opposite_over_current_ratio', 0)) or 0)
    threshold = 0x28 if efb0 > 0x96 else 0x32
    best: dict[str, Any] | None = None
    for root, unit in roots:
        gate = _battle_ai_defection_hard_gate_08032020(state, actor, root, unit)
        for member in _battle_ai_linked_member_officers(state, root):
            if _battle_ai_has_defection_mole_08008f24(member):
                continue
            score = gba_battle_defection_score(state, actor_id, int(getattr(member, 'id', -1)))
            score_value = int(score.get('score', 0) or 0)
            if score_value <= threshold or not bool(gate.get('allowed', False)):
                continue
            packet = member_packet(root, unit, member, '0x08024D68_score', GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_ADDR, GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_CALLBACK_ADDR, gate, score)
            packet['score_threshold'] = int(threshold)
            packet['rng_mod_0x42'] = int(roll)
            packet['side_local_gold'] = dict(gold)
            if best is None or score_value > int(dict(best.get('score_detail', {}) or {}).get('score', 0) or 0):
                best = packet
    trace.append({
        'picker_name': '0x08024D68_score',
        'picker_addr': GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_ADDR,
        'callback_addr': GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_CALLBACK_ADDR,
        'selected_member_id': int(best.get('target_member_id', -1)) if best else -1,
        'score_threshold': int(threshold),
        'efb0_ratio': int(efb0),
        'rng_mod_0x42': int(roll),
        'side_local_gold': dict(gold),
    })
    if best is not None:
        best['picker_trace'] = tuple(trace)
        return best
    return None


def _battle_ai_resolve_targeted_defection_08031ca8(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, selection: Mapping[str, Any]) -> dict[str, Any]:
    actor_id = int(getattr(actor, 'id', -1))
    target_id = int(selection.get('target_member_id', selection.get('target_officer_id', -1)) or -1)
    target = _get_officer(state, target_id)
    target_unit = _find_unit(battle, int(selection.get('target_unit_officer_id', target_id) or target_id))
    if actor_id < 0 or target is None:
        return {'ok': False, 'blocked_reason': 'actor_or_target_not_found'}
    before = {
        'target_force_id': int(getattr(target, 'force_id', -1)),
        'target_city_id': int(getattr(target, 'city_id', -1)),
        'unit_force_id': int(getattr(target_unit, 'force_id', -1)) if target_unit is not None else -1,
        'target_item_flags': int(getattr(target, 'item_flags', 0)),
        'target_mole_owner_force_id': int(getattr(target, 'gba_mole_owner_force_id', -1)),
    }
    success = _battle_ai_has_defection_promise_08031268(target)
    broken = _battle_ai_has_defection_broken_08008f4c(target)
    apply: dict[str, Any]
    if success:
        new_force = int(getattr(actor, 'force_id', -1))
        new_city = int(getattr(actor, 'city_id', getattr(target, 'city_id', -1)))
        target.force_id = new_force
        target.city_id = new_city
        target.loyalty = max(50, min(100, int(getattr(target, 'loyalty', 0)) + 10))
        if target_unit is not None and int(getattr(target_unit, 'officer_id', -1)) == int(getattr(target, 'id', -2)):
            target_unit.force_id = new_force
        apply = {'ok': True, 'applied': True, 'success_tail_addr': 0x08031B1C}
    elif broken:
        try:
            target.force_id = -1
            target.city_id = -1
            target.item_flags = int(getattr(target, 'item_flags', 0)) | GBA_BATTLE_DEFECTION_BROKEN_FLAG
            target.gba_mole_owner_force_id = -1
        except Exception:
            pass
        apply = {'ok': True, 'applied': False, 'broken_cleared': True}
    else:
        apply = {'ok': True, 'applied': False}
    cost_delta = 4 if success else 1
    try:
        actor.battle_side_cost_byte = int(getattr(actor, 'battle_side_cost_byte', 0)) + cost_delta
    except Exception:
        pass
    tx, ty = _unit_xy(target, target_unit)
    after = {
        'target_force_id': int(getattr(target, 'force_id', -1)),
        'target_city_id': int(getattr(target, 'city_id', -1)),
        'unit_force_id': int(getattr(target_unit, 'force_id', -1)) if target_unit is not None else -1,
        'target_item_flags': int(getattr(target, 'item_flags', 0)),
        'target_mole_owner_force_id': int(getattr(target, 'gba_mole_owner_force_id', -1)),
    }
    return {
        'ok': True,
        'success': bool(success),
        'family': 'targeted_defection_0x08022EE4',
        'actor_officer_id': actor_id,
        'actor_name': _officer_name(actor, actor_id),
        'target_unit_officer_id': int(selection.get('target_unit_officer_id', target_id) or target_id),
        'target_officer_id': target_id,
        'target_name': _officer_name(target, target_id),
        'target_x': int(tx),
        'target_y': int(ty),
        'result_branch': 'success_0x08031268' if success else 'promise_broken_0x08008F4C' if broken else 'failed_no_promise',
        'cost_delta': int(cost_delta),
        'apply': apply,
        'before': before,
        'after': after,
        'selected_by': str(selection.get('picker_name', '')),
        'targeted_picker_selection': dict(selection),
        'resolve_addr': GBA_BATTLE_DEFECTION_RESOLVE_ADDR,
    }


def _try_battle_ai_targeted_defection_08022ee4(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]]) -> bool:
    actor_id = int(getattr(actor, 'id', -1))
    if actor_id < 0:
        return False
    selection = _battle_ai_targeted_defection_picker_08022ee4(state, battle, actor, actor_unit, side)
    if selection is None:
        return False
    record = _battle_ai_resolve_targeted_defection_08031ca8(state, battle, actor, actor_unit, side, selection)
    if not isinstance(record, Mapping) or not bool(record.get('ok', False)):
        return False
    record = dict(record)
    record['gba_strategy_ladder_addr'] = GBA_BATTLE_AUTO_TARGETED_DEFECTION_PRECHECK_ADDR
    record['gba_strategy_ladder_name'] = 'AUTO_TARGETED_NEGAERI_PRECHECK'
    record['gba_strategy_function_addr'] = GBA_BATTLE_DEFECTION_RESOLVE_ADDR
    record['gba_strategy_target_picker_addrs'] = (
        GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_ADDR,
        GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_B_ADDR,
        GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_ADDR,
    )
    record['gba_strategy_target_picker_callback_addrs'] = (
        GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_CALLBACK_ADDR,
        GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_B_CALLBACK_ADDR,
        GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_C_CALLBACK_ADDR,
    )
    record['native_targeted_defection_picker_order_modeled'] = True
    _record_ai_command_action(
        state,
        battle,
        actions,
        round_no=round_no,
        actor=actor,
        actor_unit=actor_unit,
        side=side,
        action_key='defection',
        record=record,
    )
    return True


def _try_battle_ai_root_prechecks_08022fa8(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]]) -> bool:
    if _try_battle_ai_self_preservation_08022b60(state, battle, actor, actor_unit, side, round_no, actions):
        return True
    if _try_battle_ai_current_cell_effect_escape_08022e78(state, battle, actor, actor_unit, side, round_no, actions):
        return True
    if _try_battle_ai_targeted_defection_08022ee4(state, battle, actor, actor_unit, side, round_no, actions):
        return True
    return False


def _try_battle_ai_move_contact_08026ba0(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    ax, ay = _unit_xy(actor, actor_unit)
    actor_id = int(getattr(actor, 'id', -1))
    target_id = int(getattr(target, 'id', -1))
    base_detail = {
        'gba_strategy_ladder_addr': int(ladder_addr),
        'gba_strategy_ladder_name': str(ladder_name),
        'gba_strategy_function_addr': GBA_BATTLE_AUTO_MOVE_AND_CONTACT_WRAPPER_ADDR,
    }
    if dist <= 1:
        local = gba_battle_local_attack_shell(state, actor_id, manual_target_id=target_id)
        if not bool(local.get('ok', False)):
            return False
        detail = {**dict(local), **base_detail, 'battle_ai_action': 'move_contact_attack'}
        _record_action(actions, GbaBattleSceneAction(
            round_no=int(round_no),
            actor_id=actor_id,
            actor_name=_officer_name(actor, -1),
            side=int(side),
            action='attack',
            target_id=target_id,
            target_name=_officer_name(target, -1),
            from_x=ax,
            from_y=ay,
            to_x=tx,
            to_y=ty,
            target_loss=int(local.get('target_loss', dict(local.get('damage', {}) or {}).get('target_loss', 0)) or 0),
            actor_loss=int(local.get('actor_loss', dict(local.get('damage', {}) or {}).get('actor_loss', 0)) or 0),
            target_troops_after=_troops(target, target_unit),
            actor_troops_after=_troops(actor, actor_unit),
            detail=detail,
        ))
        return True

    step = _best_step_toward(state, battle, actor, actor_unit, tx, ty)
    if step is None:
        return False
    nx, ny, dir_code = step
    _refresh_readiness(actor, actor_unit, minimum=GBA_BATTLE_AI_MOVE_BUDGET)
    move = gba_battle_execute_selected_move(
        state,
        actor_id,
        nx,
        ny,
        move_budget=GBA_BATTLE_AI_MOVE_BUDGET,
        allow_direct_move=True,
        post_step_contact_decision_0803090c={'confirm_result_080b0108': 1},
    )
    if not bool(move.get('ok', False)):
        return False
    detail = {
        **base_detail,
        'battle_ai_action': 'move_contact_move',
        'dir_code': int(dir_code),
        'move_result': dict(move),
    }
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=actor_id,
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='move',
        target_id=target_id,
        target_name=_officer_name(target, -1),
        from_x=ax,
        from_y=ay,
        to_x=nx,
        to_y=ny,
        actor_troops_after=_troops(actor, actor_unit),
        detail=detail,
    ))
    return True


def _try_battle_ai_wait_08027b3c(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]], *, ladder_name: str, ladder_addr: int, target: Any | None = None) -> bool:
    ax, ay = _unit_xy(actor, actor_unit)
    actor_id = int(getattr(actor, 'id', -1))
    target_id = int(getattr(target, 'id', -1)) if target is not None else -1
    readiness_before = int(getattr(actor, 'battle_runtime_b16', getattr(actor_unit, 'runtime_readiness_byte', 0)) or 0)
    try:
        actor.battle_runtime_b16 = 0
    except Exception:
        pass
    if actor_unit is not None:
        for attr in ('runtime_readiness_byte', 'movement'):
            try:
                setattr(actor_unit, attr, 0)
            except Exception:
                pass
    _record_action(actions, GbaBattleSceneAction(
        round_no=int(round_no),
        actor_id=actor_id,
        actor_name=_officer_name(actor, -1),
        side=int(side),
        action='wait',
        target_id=target_id,
        target_name=_officer_name(target, -1) if target is not None else '',
        from_x=ax,
        from_y=ay,
        to_x=ax,
        to_y=ay,
        actor_troops_after=_troops(actor, actor_unit),
        detail={
            'gba_strategy_ladder_addr': int(ladder_addr),
            'gba_strategy_ladder_name': str(ladder_name),
            'gba_strategy_function_addr': GBA_BATTLE_WAIT_ACTION_ADDR,
            'battle_ai_action': 'wait_tail',
            'readiness_before': int(readiness_before),
            'readiness_after': 0,
        },
    ))
    return True


def _battle_ai_scratch_int(battle: Any, key: str, default: int = 0) -> int:
    scratch = getattr(battle, 'last_ai_strategy_scratch', {}) if battle is not None else {}
    if not isinstance(scratch, Mapping):
        return int(default)
    try:
        value = scratch.get(str(key), default)
        return int(default) if value is None else int(value)
    except Exception:
        return int(default)


def _battle_ai_current_side_from_mode_0200f450_2(battle: Any, _unused_side: int) -> int:
    mode = int(_battle_ai_current_mode_byte_0200f450_2(battle).get('mode', -1))
    side = _battle_ai_side_from_mode_0803ff80(mode)
    return int(side) if side >= 0 else -1


def _battle_ai_random_chance_08071468(chance: int) -> dict[str, Any]:
    chance_i = max(0, min(100, int(chance)))
    roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
    return {
        'random_chance_addr': GBA_BATTLE_RANDOM_CHANCE_ADDR,
        'chance': int(chance_i),
        'roll': int(roll),
        'passed': bool(int(roll) < int(chance_i)),
    }


def _battle_ai_hidden_aggressive_trait_080084b0(officer: Any) -> int:
    if officer is None:
        return 0
    for attr in ('profile_hidden_trait_slot1', 'hidden_trait_slot1', 'aggressive_trait', 'coercive_trait', 'battle_aggressive_trait'):
        try:
            return max(0, int(getattr(officer, attr))) & 0xFF
        except Exception:
            continue
    word = int(getattr(officer, 'profile_hidden_traits_word', 0) or 0) & 0xFFFF
    return (word >> 6) & 0x07


def _battle_ai_hidden_soft_trait_0800842c(officer: Any) -> int:
    if officer is None:
        return 0
    for attr in ('profile_hidden_trait_slot0', 'hidden_trait_slot0', 'soft_persuasion_trait', 'battle_soft_persuasion_trait'):
        try:
            return max(0, int(getattr(officer, attr))) & 0xFF
        except Exception:
            continue
    word = int(getattr(officer, 'profile_hidden_traits_word', 0) or 0) & 0xFFFF
    return (word >> 3) & 0x07


def _battle_ai_linked_max_aggressive_trait_0805b4a4(state: Any, battle: Any, actor: Any, actor_unit: Any | None) -> dict[str, Any]:
    root, _root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, actor, actor_unit)
    members = _battle_ai_linked_member_officers(state, root if root is not None else actor)
    rows = tuple(
        {
            'officer_id': int(getattr(member, 'id', -1)),
            'trait_080084b0': int(_battle_ai_hidden_aggressive_trait_080084b0(member)),
        }
        for member in members
    )
    value = max((int(row['trait_080084b0']) for row in rows), default=_battle_ai_hidden_aggressive_trait_080084b0(actor))
    return {
        'getter_addr': GBA_BATTLE_LINKED_MAX_AGGRESSIVE_TRAIT_ADDR,
        'member_getter_addr': GBA_BATTLE_HIDDEN_AGGRESSIVE_TRAIT_GETTER_ADDR,
        'linked_root_officer_id_0805a6b8': int(root_id),
        'members': rows,
        'value': int(value),
    }


def _battle_ai_linked_max_soft_trait_0805bfe8(state: Any, battle: Any, actor: Any, actor_unit: Any | None) -> dict[str, Any]:
    root, _root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, actor, actor_unit)
    members = _battle_ai_linked_member_officers(state, root if root is not None else actor)
    rows = tuple(
        {
            'officer_id': int(getattr(member, 'id', -1)),
            'trait_0800842c': int(_battle_ai_hidden_soft_trait_0800842c(member)),
        }
        for member in members
    )
    value = max((int(row['trait_0800842c']) for row in rows), default=_battle_ai_hidden_soft_trait_0800842c(actor))
    return {
        'getter_addr': GBA_BATTLE_LINKED_MAX_SOFT_TRAIT_ADDR,
        'member_getter_addr': GBA_BATTLE_HIDDEN_SOFT_TRAIT_GETTER_ADDR,
        'linked_root_officer_id_0805a6b8': int(root_id),
        'members': rows,
        'value': int(value),
    }


def _battle_ai_linked_max_effective_intelligence(state: Any, actor: Any, actor_unit: Any | None) -> dict[str, Any]:
    root, _root_unit, root_id = _battle_ai_linked_root_0805a6b8(state, actor, actor_unit)
    members = _battle_ai_linked_member_officers(state, root if root is not None else actor)
    rows = tuple(
        {
            'officer_id': int(getattr(member, 'id', -1)),
            'effective_intelligence_08006bac': int(_battle_ai_effective_intelligence_08006bac(member)),
        }
        for member in members
    )
    value = max((int(row['effective_intelligence_08006bac']) for row in rows), default=_battle_ai_effective_intelligence_08006bac(actor))
    return {
        'getter_addr': GBA_BATTLE_EFFECTIVE_INTELLIGENCE_GETTER_ADDR,
        'linked_root_officer_id_0805a6b8': int(root_id),
        'members': rows,
        'value': int(value),
    }


def _battle_ai_auto_enemy_trick_prefilter_08024f50(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any | None,
    ratio_limit: int,
) -> dict[str, Any]:
    eff = _battle_ai_linked_max_effective_intelligence(state, actor, actor_unit)
    soft = _battle_ai_linked_max_soft_trait_0805bfe8(state, battle, actor, actor_unit)
    aggressive = _battle_ai_linked_max_aggressive_trait_0805b4a4(state, battle, actor, actor_unit)
    eff_int = int(eff.get('value', 0) or 0)
    soft_trait = int(soft.get('value', 0) or 0)
    aggressive_trait = int(aggressive.get('value', 0) or 0)
    low_int_roll = -1
    reject_seed = 0
    if eff_int <= 0x45:
        reject_seed = max(0, min(100, 100 - (eff_int + 4 * soft_trait)))
        low_int_roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if low_int_roll < reject_seed:
            return {
                'ok': True,
                'passed': False,
                'reason': 'low_int_prefilter_rejected',
                'prefilter_addr': GBA_BATTLE_AUTO_ENEMY_TRICK_PREFILTER_ADDR,
                'ratio_limit': int(ratio_limit),
                'efb0_opposite_over_current_ratio': int(_battle_ai_scratch_int(battle, 'efb0')),
                'eff_int_0200effc': int(eff_int),
                'soft_trait': int(soft_trait),
                'aggressive_trait': int(aggressive_trait),
                'reject_seed': int(reject_seed),
                'low_int_roll': int(low_int_roll),
                'chance_roll': -1,
                'chance': 0,
                'effective_int_detail': eff,
                'soft_trait_detail': soft,
                'aggressive_trait_detail': aggressive,
            }
    chance = (7 * (aggressive_trait - soft_trait + 7)) // 2
    efb0 = int(_battle_ai_scratch_int(battle, 'efb0'))
    if efb0 < int(ratio_limit):
        return {
            'ok': True,
            'passed': False,
            'reason': 'efb0_below_ratio_limit',
            'prefilter_addr': GBA_BATTLE_AUTO_ENEMY_TRICK_PREFILTER_ADDR,
            'ratio_limit': int(ratio_limit),
            'efb0_opposite_over_current_ratio': int(efb0),
            'eff_int_0200effc': int(eff_int),
            'soft_trait': int(soft_trait),
            'aggressive_trait': int(aggressive_trait),
            'reject_seed': int(reject_seed),
            'low_int_roll': int(low_int_roll),
            'chance_roll': -1,
            'chance': int(chance),
            'effective_int_detail': eff,
            'soft_trait_detail': soft,
            'aggressive_trait_detail': aggressive,
        }
    chance_roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
    passed = not (chance_roll < int(chance))
    return {
        'ok': True,
        'passed': bool(passed),
        'reason': 'prefilter_passed' if passed else 'coercive_soft_chance_rejected',
        'prefilter_addr': GBA_BATTLE_AUTO_ENEMY_TRICK_PREFILTER_ADDR,
        'ratio_limit': int(ratio_limit),
        'efb0_opposite_over_current_ratio': int(efb0),
        'eff_int_0200effc': int(eff_int),
        'soft_trait': int(soft_trait),
        'aggressive_trait': int(aggressive_trait),
        'reject_seed': int(reject_seed),
        'low_int_roll': int(low_int_roll),
        'chance_roll': int(chance_roll),
        'chance': int(chance),
        'effective_int_detail': eff,
        'soft_trait_detail': soft,
        'aggressive_trait_detail': aggressive,
    }


def _battle_ai_auto_enemy_trick_entry_gate(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any | None,
    action_key: str,
) -> dict[str, Any]:
    soft = _battle_ai_linked_max_soft_trait_0805bfe8(state, battle, actor, actor_unit)
    soft_trait = int(soft.get('value', 0) or 0)
    step = _battle_ai_current_work_byte_0200f450(battle, 0)
    if action_key == 'false_report':
        prefilter = _battle_ai_auto_enemy_trick_prefilter_08024f50(state, battle, actor, actor_unit, 0xC8)
        gate_chance = int(step) + 5
        gate_roll = int(rng.rand(100)) if bool(prefilter.get('passed', False)) and hasattr(rng, 'rand') else -1
        passed = bool(prefilter.get('passed', False)) and gate_roll < gate_chance
        reason = 'passed' if passed else ('step_gate_rejected' if bool(prefilter.get('passed', False)) else str(prefilter.get('reason', 'prefilter_failed')))
        picker_addr = 0x080251FC
    elif action_key == 'friendly_fire':
        gate_chance = 7 * soft_trait + 5
        gate_roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if gate_roll < gate_chance:
            prefilter = _battle_ai_auto_enemy_trick_prefilter_08024f50(state, battle, actor, actor_unit, 0x5A)
            passed = bool(prefilter.get('passed', False))
            reason = 'passed' if passed else str(prefilter.get('reason', 'prefilter_failed'))
        else:
            prefilter = {'ok': True, 'passed': False, 'reason': 'not_reached_after_soft_gate'}
            passed = False
            reason = 'soft_gate_rejected'
        picker_addr = 0x08025028
    elif action_key == 'confusion':
        gate_chance = 7 * soft_trait + 5
        gate_roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if gate_roll < gate_chance:
            prefilter = _battle_ai_auto_enemy_trick_prefilter_08024f50(state, battle, actor, actor_unit, 0x78)
            passed = bool(prefilter.get('passed', False))
            reason = 'passed' if passed else str(prefilter.get('reason', 'prefilter_failed'))
        else:
            prefilter = {'ok': True, 'passed': False, 'reason': 'not_reached_after_soft_gate'}
            passed = False
            reason = 'soft_gate_rejected'
        picker_addr = 0x080250C4
    elif action_key == 'chain':
        gate_chance = 7 * soft_trait + 5
        gate_roll = int(rng.rand(100)) if hasattr(rng, 'rand') else 0
        if gate_roll < gate_chance:
            prefilter = _battle_ai_auto_enemy_trick_prefilter_08024f50(state, battle, actor, actor_unit, 0x78)
            passed = bool(prefilter.get('passed', False))
            reason = 'passed' if passed else str(prefilter.get('reason', 'prefilter_failed'))
        else:
            prefilter = {'ok': True, 'passed': False, 'reason': 'not_reached_after_soft_gate'}
            passed = False
            reason = 'soft_gate_rejected'
        picker_addr = 0x08025160
    elif action_key == 'taunt':
        prefilter = _battle_ai_auto_enemy_trick_prefilter_08024f50(state, battle, actor, actor_unit, 0x96)
        gate_chance = int(step) >> 1
        gate_roll = int(rng.rand(100)) if bool(prefilter.get('passed', False)) and hasattr(rng, 'rand') else -1
        passed = bool(prefilter.get('passed', False)) and gate_roll < gate_chance
        reason = 'passed' if passed else ('step_gate_rejected' if bool(prefilter.get('passed', False)) else str(prefilter.get('reason', 'prefilter_failed')))
        picker_addr = 0x0802528C
    else:
        return {'ok': True, 'passed': True, 'reason': 'no_enemy_trick_entry_gate', 'action_key': str(action_key)}
    return {
        'ok': True,
        'passed': bool(passed),
        'reason': str(reason),
        'action_key': str(action_key),
        'auto_picker_addr': int(picker_addr),
        'selector_addr': GBA_BATTLE_AUTO_TRICK_SELECTOR_ADDR,
        'gate_chance': int(gate_chance),
        'gate_roll': int(gate_roll),
        'step_0200f450_0': int(step),
        'soft_trait': int(soft_trait),
        'soft_trait_detail': soft,
        'prefilter_08024f50': prefilter,
        'target_callback_rng_order_note': 'python_target_list_is_built_before_entry_gate',
    }


def _battle_ai_runtime_b_head_active_0805bea8(officer: Any, unit: Any | None = None) -> bool:
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            flags = int(getattr(obj, 'battle_runtime_flags1a'))
        except Exception:
            continue
        if flags >= 0:
            return bool(flags & 0x20)
    return False


def _battle_ai_adjacent_weak_target_picker_080248e4(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> dict[str, Any]:
    ax, ay = _unit_xy(actor, actor_unit)
    rows: list[dict[str, Any]] = []
    if gba_battle_route_valid_cell(ax, ay):
        for enemy, enemy_unit, enemy_side in _alive_unit_rows(state, battle, 1 - (int(side) & 1)):
            ex, ey = _unit_xy(enemy, enemy_unit)
            if not gba_battle_route_valid_cell(ex, ey):
                continue
            relation = int(gba_battle_hex_distance(ax, ay, ex, ey))
            troops = max(0, _troops(enemy, enemy_unit))
            accepted = relation <= 1
            score = 0
            if accepted:
                score = max(0, (0x7724 - troops) // 500)
                if _battle_ai_runtime_b_head_active_0805bea8(enemy, enemy_unit):
                    score *= 5
            rows.append({
                'officer_id': int(getattr(enemy, 'id', -1)),
                'relation_0802cb60': int(relation),
                'troops_runtime_b12_0805acf8': int(troops),
                'head_active_0805bea8': bool(_battle_ai_runtime_b_head_active_0805bea8(enemy, enemy_unit)),
                'score_08023e34': int(score),
                'accepted': bool(accepted and score > 0),
                'enemy_side': int(enemy_side),
            })
    candidates = [row for row in rows if bool(row.get('accepted', False))]
    candidates.sort(key=lambda row: (-int(row['score_08023e34']), int(row['relation_0802cb60']), int(row['officer_id'])))
    selected_id = int(candidates[0]['officer_id']) if candidates else 0xFFFF
    selected = _get_officer(state, selected_id) if selected_id != 0xFFFF else None
    selected_unit = _find_unit(battle, selected_id) if selected_id != 0xFFFF else None
    return {
        'picker_addr': GBA_BATTLE_AUTO_WEAK_ADJACENT_PICKER_ADDR,
        'callback_addr': GBA_BATTLE_AUTO_WEAK_ADJACENT_CALLBACK_ADDR,
        'selected_officer_id': int(selected_id),
        'selected_troops_0805acf8': int(_troops(selected, selected_unit)) if selected is not None else 0,
        'scan_rows': tuple(rows),
        'candidate_count': len(candidates),
    }


def _battle_ai_mode_weighted_b15_average_08040674(state: Any, battle: Any, mode: int) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    total_troops = 0
    weighted = 0
    for off, unit in _battle_ai_mode_ring_rows_0803fe9c(state, battle, int(mode), include_active_head_bit_clear=True):
        troops = max(0, _troops(off, unit))
        b15 = max(0, int(getattr(off, 'battle_runtime_b15', getattr(unit, 'training', 0)) or 0)) & 0xFF
        total_troops += troops
        weighted += troops * b15
        rows.append({
            'officer_id': int(getattr(off, 'id', -1)),
            'troops_0805acf8': int(troops),
            'runtime_b15': int(b15),
        })
    value = (weighted // total_troops) if total_troops > 0 else 0
    return {
        'average_addr': GBA_BATTLE_MODE_WEIGHTED_B15_AVERAGE_ADDR,
        'mode': int(mode),
        'total_troops': int(total_troops),
        'weighted_sum': int(weighted),
        'value': int(value) & 0xFF,
        'rows': tuple(rows),
    }


def _battle_ai_try_ladder_move_to_escape_08025f30(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    branch: str,
    gate: Mapping[str, Any] | None = None,
) -> bool:
    pressure = _battle_ai_nearby_enemy_pressure_08024acc(state, battle, actor, actor_unit, side)
    if pressure is None:
        return False
    pressure_with_gate = {**dict(pressure), 'ladder_branch': str(branch)}
    if gate is not None:
        pressure_with_gate['ladder_gate'] = dict(gate)
    return _try_battle_ai_move_to_escape_08025f30(
        state,
        battle,
        actor,
        actor_unit,
        side,
        round_no,
        actions,
        pressure=pressure_with_gate,
        ladder_name=ladder_name,
        ladder_addr=ladder_addr,
        branch=branch,
    )


def _battle_ai_strong_target_picker_08024a5c(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int) -> dict[str, Any]:
    current_side = _battle_ai_current_side_from_mode_0200f450_2(battle, side)
    if int(current_side) < 0:
        return {
            'picker_addr': GBA_BATTLE_AUTO_STRONG_TARGET_PICKER_ADDR,
            'callback_addr': 0x08024054,
            'selected_officer_id': 0xFFFF,
            'selected_x': -1,
            'selected_y': -1,
            'reason': 'current_mode_byte_unmaterialized',
            'current_mode': _battle_ai_current_mode_byte_0200f450_2(battle),
            'candidate_count': 0,
            'scan_rows': (),
        }
    relation_limit = 4 if int(current_side) == 1 else 3
    actor_troops = max(0, _troops(actor, actor_unit))
    min_troops = 3 * int(actor_troops)
    ax, ay = _unit_xy(actor, actor_unit)
    rows: list[dict[str, Any]] = []
    if gba_battle_route_valid_cell(ax, ay):
        for enemy, enemy_unit, enemy_side in _alive_unit_rows(state, battle, 1 - (int(side) & 1)):
            ex, ey = _unit_xy(enemy, enemy_unit)
            if not gba_battle_route_valid_cell(ex, ey):
                continue
            relation = int(gba_battle_hex_distance(ax, ay, ex, ey))
            troops = max(0, _troops(enemy, enemy_unit))
            accepted = relation <= relation_limit and troops >= min_troops
            rows.append({
                'officer_id': int(getattr(enemy, 'id', -1)),
                'relation_0802cb60': int(relation),
                'troops_runtime_b12': int(troops),
                'enemy_side': int(enemy_side),
                'accepted': bool(accepted),
            })
    candidates = [row for row in rows if bool(row.get('accepted', False))]
    candidates.sort(key=lambda row: (-int(row['troops_runtime_b12']), int(row['relation_0802cb60']), int(row['officer_id'])))
    selected_id = int(candidates[0]['officer_id']) if candidates else 0xFFFF
    selected = _get_officer(state, selected_id) if selected_id != 0xFFFF else None
    selected_unit = _find_unit(battle, selected_id) if selected_id != 0xFFFF else None
    sx, sy = _unit_xy(selected, selected_unit) if selected is not None else (-1, -1)
    return {
        'picker_addr': GBA_BATTLE_AUTO_STRONG_TARGET_PICKER_ADDR,
        'callback_addr': 0x08024054,
        'selected_officer_id': int(selected_id),
        'selected_x': int(sx),
        'selected_y': int(sy),
        'relation_limit_0200effe': int(relation_limit),
        'min_troops_0200effc': int(min_troops),
        'actor_troops_runtime_b12': int(actor_troops),
        'scan_rows': tuple(rows),
        'candidate_count': len(candidates),
    }


def _try_battle_ai_def_top_ladder_0802231c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    current_side = _battle_ai_current_side_from_mode_0200f450_2(battle, side)
    opposite_side = int(current_side) ^ 1
    efb0 = _battle_ai_scratch_int(battle, 'efb0')
    efb4 = _battle_ai_scratch_int(battle, 'efb4_opposite_side_mode_count_08040834')
    efc4 = _battle_ai_scratch_int(battle, 'efc4_weaker_side_selector', 0xFFFF)
    special_gate = _battle_ai_special_terrain_global_gate_0803f000(battle)
    direct_gate = _battle_ai_direct_move_current_gate_0803efbc(battle)

    if special_gate == 0 and direct_gate == 0:
        if efc4 == opposite_side:
            if _battle_ai_try_ladder_move_to_escape_08025f30(
                state, battle, actor, actor_unit, side, round_no, actions,
                ladder_name=ladder_name, ladder_addr=ladder_addr,
                branch='def_top_non_special_weaker_opposite_move_to_escape',
                gate={'efc4_weaker_side_selector': int(efc4), 'current_side': int(current_side)},
            ):
                return True
            return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
        if _try_battle_ai_tricks_08027960(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        trait = _battle_ai_linked_max_aggressive_trait_0805b4a4(state, battle, actor, actor_unit)
        threshold = int(trait.get('value', 0) or 0) * 8 + 0xC8
        if efb0 > threshold:
            chance = _battle_ai_random_chance_08071468(0x19)
            if bool(chance.get('passed', False)) and _battle_ai_try_ladder_move_to_escape_08025f30(
                state, battle, actor, actor_unit, side, round_no, actions,
                ladder_name=ladder_name, ladder_addr=ladder_addr,
                branch='def_top_non_special_ratio_move_to_escape',
                gate={'efb0': int(efb0), 'threshold': int(threshold), 'trait_0805b4a4': dict(trait), 'random_08071468': dict(chance)},
            ):
                return True
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
        if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=1):
            return True
        if _try_battle_ai_coop_08026944(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)

    if _try_battle_ai_appear_bushou_080277e4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if efb0 > 0x78 and _try_battle_ai_make_away_08026590(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if efc4 == current_side and efb4 == 1 and dist <= 2:
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
    gate_state = _battle_ai_gate_state_0803eea8(battle)
    if gate_state <= 0x14:
        chance = _battle_ai_random_chance_08071468(0x32)
        if bool(chance.get('passed', False)) and _try_battle_ai_gate_repair_0802542c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
    if _try_battle_ai_tricks_08027960(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=0):
        return True
    if _try_battle_ai_ranged_080266e8(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    trait = _battle_ai_linked_max_aggressive_trait_0805b4a4(state, battle, actor, actor_unit)
    threshold = int(trait.get('value', 0) or 0) * 8 + 0x96
    if efb0 > threshold:
        chance = _battle_ai_random_chance_08071468(0x4B)
        if bool(chance.get('passed', False)) and _battle_ai_try_ladder_move_to_escape_08025f30(
            state, battle, actor, actor_unit, side, round_no, actions,
            ladder_name=ladder_name, ladder_addr=ladder_addr,
            branch='def_top_ratio_move_to_escape',
            gate={'efb0': int(efb0), 'threshold': int(threshold), 'trait_0805b4a4': dict(trait), 'random_08071468': dict(chance)},
        ):
            return True
    if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
        return True
    if _try_battle_ai_coop_08026944(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)


def _try_battle_ai_def_zako_ladder_08022570(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    current_side = _battle_ai_current_side_from_mode_0200f450_2(battle, side)
    efb0 = _battle_ai_scratch_int(battle, 'efb0')
    efb8 = _battle_ai_scratch_int(battle, 'efb8_selected_strength_plus1_0805acf8')
    efc0 = _battle_ai_scratch_int(battle, 'efc0_current_primary_active_08009040')
    efc4 = _battle_ai_scratch_int(battle, 'efc4_weaker_side_selector', 0xFFFF)

    if _battle_ai_gate_state_0803eea8(battle) <= 0x14:
        chance = _battle_ai_random_chance_08071468(0x32)
        if bool(chance.get('passed', False)) and _try_battle_ai_gate_repair_0802542c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
    if efc4 == (int(current_side) ^ 1):
        if _try_battle_ai_defection_08026ec4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
    if _try_battle_ai_tricks_08027960(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True

    weak = _battle_ai_adjacent_weak_target_picker_080248e4(state, battle, actor, actor_unit, side)
    weak_id = int(weak.get('selected_officer_id', 0xFFFF) or 0xFFFF)
    if weak_id != 0xFFFF:
        candidate_strength = int(weak.get('selected_troops_0805acf8', 0) or 0)
        skip_charge = candidate_strength >= (max(0, int(efb8)) >> 2) and efc4 != current_side
        if not skip_charge and _try_battle_ai_charge_080267ec(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        if _try_battle_ai_duel_08026a84(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        if _try_battle_ai_ranged_080266e8(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        if _try_battle_ai_coop_08026944(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True

    if efc4 == current_side:
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
    if efb0 <= 0x50:
        if _try_battle_ai_charge_080267ec(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)

    if efb0 > 0x96:
        if efc0 != 0 and _try_battle_ai_defection_08026ec4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        trait = _battle_ai_linked_max_aggressive_trait_0805b4a4(state, battle, actor, actor_unit)
        if int(trait.get('value', 0) or 0) > 5:
            if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
                return True
            return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
        if _try_battle_ai_defection_08026ec4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)

    trait = _battle_ai_linked_max_aggressive_trait_0805b4a4(state, battle, actor, actor_unit)
    if int(trait.get('value', 0) or 0) > 4:
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
    if _battle_ai_special_terrain_global_gate_0803f000(battle) != 0:
        chance = _battle_ai_random_chance_08071468(0x50)
        if bool(chance.get('passed', False)) and _try_battle_ai_defection_08026ec4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
    return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)


def _try_battle_ai_off_top_ladder_080227ec(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    current_side = _battle_ai_current_side_from_mode_0200f450_2(battle, side)
    efb2 = _battle_ai_scratch_int(battle, 'efb2_same_side_mode_count_08040834')
    efba = _battle_ai_scratch_int(battle, 'efba_selected_share')
    efc4 = _battle_ai_scratch_int(battle, 'efc4_weaker_side_selector', 0xFFFF)
    efc2 = _battle_ai_scratch_int(battle, 'efc2_special_gate_forced_selector')

    if efc4 == (int(current_side) ^ 1) and efc2 == 0:
        avg = _battle_ai_mode_weighted_b15_average_08040674(state, battle, 0)
        if int(avg.get('value', 0) or 0) > 0x14:
            if _battle_ai_try_ladder_move_to_escape_08025f30(
                state, battle, actor, actor_unit, side, round_no, actions,
                ladder_name=ladder_name,
                ladder_addr=ladder_addr,
                branch='off_top_forced_opposite_move_to_escape',
                gate={'efc4_weaker_side_selector': int(efc4), 'efc2_special_gate_forced_selector': int(efc2), 'mode_average_08040674': dict(avg)},
            ):
                return True
            return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=1):
        return True
    if _try_battle_ai_tricks_08027960(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    threshold = 0x3C if efb2 == 0 else (0x3C // max(1, int(efb2)))
    if efba > threshold:
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
    if _try_battle_ai_ranged_080266e8(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_duel_08026a84(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=0):
        return True
    return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)


def _try_battle_ai_off_zako_ladder_080228f8(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    current_side = _battle_ai_current_side_from_mode_0200f450_2(battle, side)
    efc4 = _battle_ai_scratch_int(battle, 'efc4_weaker_side_selector', 0xFFFF)
    efc2 = _battle_ai_scratch_int(battle, 'efc2_special_gate_forced_selector')
    efb6 = _battle_ai_scratch_int(battle, 'efb6_current_pressure_08023ab8')
    if efc4 == (int(current_side) ^ 1) and efc2 == 0:
        if _try_battle_ai_defection_08026ec4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
    if _try_battle_ai_tricks_08027960(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_ranged_080266e8(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=1):
        return True
    if _try_battle_ai_duel_08026a84(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_charge_080267ec(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _battle_ai_special_terrain_global_gate_0803f000(battle) == 0:
        if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
            return True
        if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=0):
            return True
        return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)
    trait = _battle_ai_linked_max_aggressive_trait_0805b4a4(state, battle, actor, actor_unit)
    if int(trait.get('value', 0) or 0) <= 4:
        strong = _battle_ai_strong_target_picker_08024a5c(state, battle, actor, actor_unit, side)
        strong_id = int(strong.get('selected_officer_id', 0xFFFF) or 0xFFFF)
        if strong_id != 0xFFFF:
            strong_off = _get_officer(state, strong_id)
            strong_unit = _find_unit(battle, strong_id)
            sx, sy = _unit_xy(strong_off, strong_unit)
            strong_dist = int(gba_battle_hex_distance(*_unit_xy(actor, actor_unit), sx, sy)) if gba_battle_route_valid_cell(sx, sy) else 999
            if dist > strong_dist and efb6 > 5:
                if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=strong_off, target_unit=strong_unit, tx=sx, ty=sy, dist=strong_dist):
                    return True
    if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
        return True
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=0):
        return True
    return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)


def _try_battle_ai_sup_other_ladder_08022a7c(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    ladder_name: str,
    ladder_addr: int,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    current_side = _battle_ai_current_side_from_mode_0200f450_2(battle, side)
    efc4 = _battle_ai_scratch_int(battle, 'efc4_weaker_side_selector', 0xFFFF)
    efc2 = _battle_ai_scratch_int(battle, 'efc2_special_gate_forced_selector')
    if efc4 == (int(current_side) ^ 1) and efc2 == 0:
        if _try_battle_ai_defection_08026ec4(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
            return True
    if _try_battle_ai_ranged_080266e8(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=1):
        return True
    if _try_battle_ai_duel_08026a84(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_charge_080267ec(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_coop_08026944(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr):
        return True
    if _try_battle_ai_move_contact_08026ba0(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target, target_unit=target_unit, tx=tx, ty=ty, dist=dist):
        return True
    if _try_battle_ai_fire_0802709c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, mode=0):
        return True
    return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)


def _try_battle_ai_commands(
    state: Any,
    battle: Any,
    actor: Any,
    actor_unit: Any,
    side: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    target: Any,
    target_unit: Any,
    tx: int,
    ty: int,
    dist: int,
) -> bool:
    if _try_battle_ai_root_prechecks_08022fa8(state, battle, actor, actor_unit, side, round_no, actions):
        return True
    ladder_name, ladder_addr = _battle_ai_ladder_for_actor(side, actor)
    if ladder_name == 'DEF_TOP_LAST_WAIT_CHANCE':
        return _try_battle_ai_def_top_ladder_0802231c(
            state, battle, actor, actor_unit, side, round_no, actions,
            ladder_name=ladder_name,
            ladder_addr=ladder_addr,
            target=target,
            target_unit=target_unit,
            tx=tx,
            ty=ty,
            dist=dist,
        )
    if ladder_name == 'OFF_ZAKO_LAST_WAIT_CHANCE':
        return _try_battle_ai_off_zako_ladder_080228f8(
            state, battle, actor, actor_unit, side, round_no, actions,
            ladder_name=ladder_name,
            ladder_addr=ladder_addr,
            target=target,
            target_unit=target_unit,
            tx=tx,
            ty=ty,
            dist=dist,
        )
    if ladder_name == 'SUP_OTHER_LAST_WAIT_CHANCE':
        return _try_battle_ai_sup_other_ladder_08022a7c(
            state, battle, actor, actor_unit, side, round_no, actions,
            ladder_name=ladder_name,
            ladder_addr=ladder_addr,
            target=target,
            target_unit=target_unit,
            tx=tx,
            ty=ty,
            dist=dist,
        )
    if ladder_name == 'DEF_ZAKO_LAST_WAIT_CHANCE':
        return _try_battle_ai_def_zako_ladder_08022570(
            state, battle, actor, actor_unit, side, round_no, actions,
            ladder_name=ladder_name,
            ladder_addr=ladder_addr,
            target=target,
            target_unit=target_unit,
            tx=tx,
            ty=ty,
            dist=dist,
        )
    if ladder_name == 'OFF_TOP_LAST_WAIT_CHANCE':
        return _try_battle_ai_off_top_ladder_080227ec(
            state, battle, actor, actor_unit, side, round_no, actions,
            ladder_name=ladder_name,
            ladder_addr=ladder_addr,
            target=target,
            target_unit=target_unit,
            tx=tx,
            ty=ty,
            dist=dist,
        )
    return _try_battle_ai_wait_08027b3c(state, battle, actor, actor_unit, side, round_no, actions, ladder_name=ladder_name, ladder_addr=ladder_addr, target=target)


def _execute_actor_turn(state: Any, battle: Any, actor: Any, actor_unit: Any, side: int, round_no: int, actions: list[dict[str, Any]]) -> bool:
    if _troops(actor, actor_unit) <= 0:
        return False
    actor_id = int(getattr(actor, 'id', -1))
    battle.current_selected_officer_id = int(actor_id)
    _battle_ai_strategy_scratch_refresh_08023050(state, battle, actor, actor_unit, side)

    def finish_actor_step(executed: bool) -> bool:
        # 0x08023354 always ends through 0x0805B070(selected, 0), then the
        # init-entry active clear/rebuild tail, then returns 0x0804AE20.
        battle.last_action_readiness_write = _battle_ai_set_linked_root_readiness_0805b070(
            state,
            battle,
            actor,
            actor_unit,
            0,
        )
        battle.last_action_init_entry_active_tail = _battle_ai_init_entry_active_clear_and_rebuild(
            state,
            battle,
            actor_id,
        )
        battle.last_action_result_conversion_0804ae20 = gba_battle_result_conversion_0804ae20(
            state,
            battle,
        )
        return bool(executed)

    target_pack = _nearest_enemy(state, battle, actor, actor_unit, side)
    if target_pack is None:
        return finish_actor_step(False)
    target, target_unit, tx, ty = target_pack
    ax, ay = _unit_xy(actor, actor_unit)
    dist = int(gba_battle_hex_distance(ax, ay, tx, ty)) if gba_battle_route_valid_cell(ax, ay) else 999
    executed = bool(_try_battle_ai_commands(
        state,
        battle,
        actor,
        actor_unit,
        side,
        round_no,
        actions,
        target=target,
        target_unit=target_unit,
        tx=tx,
        ty=ty,
        dist=dist,
    ))
    # Python exceptions are not converted into a ROM action-end write.
    return finish_actor_step(executed)


def _battle_ai_current_mode_auto_strategy_runner_08023780(
    state: Any,
    battle: Any,
    mode: int,
    round_no: int,
    actions: list[dict[str, Any]],
    *,
    mode_player_controlled: bool,
    max_rounds: int,
) -> dict[str, Any]:
    """Run the two-pass current-mode strategy body at ``0x08023780``."""
    mode_i = int(mode) & 0xFF
    side = _battle_ai_side_from_mode_0803ff80(mode_i)
    mode_write = _battle_ai_set_current_mode_byte_0200f450_2(battle, mode_i)
    preview = _battle_ai_mode_preview_scan_08023708(state, battle, mode_i)
    preview_rows: list[dict[str, Any]] = []
    readiness_writes: list[dict[str, Any]] = []
    executed_ids: list[int] = []
    pass2_cycles: list[dict[str, Any]] = []

    if bool(preview.get('selected', False)):
        try:
            from .commands import gba_battle_weather_change_shell, gba_battle_weather_wind_member_list
        except ImportError:
            from commands import gba_battle_weather_change_shell, gba_battle_weather_wind_member_list
        for officer, unit, score in _battle_ai_current_mode_sorted_rows_08023780(state, battle, mode_i):
            officer_id = int(getattr(officer, 'id', -1))
            skip = _battle_ai_current_mode_skip_reason_08023780(
                state,
                battle,
                officer,
                unit,
                mode_player_controlled=bool(mode_player_controlled),
            )
            row: dict[str, Any] = {
                'officer_id': int(officer_id),
                'score_08023594': dict(score),
                'skip_reason': str(skip),
                'member_list_0804dd10': {},
                'weather_change_08055464': {},
                'init_entry_active_tail': {},
            }
            if skip:
                preview_rows.append(row)
                continue
            members = gba_battle_weather_wind_member_list(state, officer_id, 0)
            row['member_list_0804dd10'] = dict(members)
            if not bool(members.get('ok', False)):
                row['skip_reason'] = '0x0804dd10_no_weather_member'
                preview_rows.append(row)
                continue
            battle.current_selected_officer_id = int(officer_id)
            weather = gba_battle_weather_change_shell(state, officer_id, 4)
            row['weather_change_08055464'] = dict(weather)
            row['init_entry_active_tail'] = _battle_ai_init_entry_active_clear_and_rebuild(
                state,
                battle,
                officer_id,
            )
            _record_ai_command_action(
                state,
                battle,
                actions,
                round_no=int(round_no),
                actor=officer,
                actor_unit=unit,
                side=int(side),
                action_key='weather_change_preview',
                record=weather,
            )
            preview_rows.append(row)
            if int(getattr(battle, 'weather', -1)) == 4:
                break

    while True:
        sorted_rows = _battle_ai_current_mode_sorted_rows_08023780(state, battle, mode_i)
        cycle: dict[str, Any] = {
            'sorted_officer_ids': tuple(int(getattr(row[0], 'id', -1)) for row in sorted_rows),
            'score_rows': tuple(dict(row[2]) for row in sorted_rows),
            'scan_rows': (),
        }
        scan_rows: list[dict[str, Any]] = []
        eligible_count = 0
        for officer, unit, score in sorted_rows:
            officer_id = int(getattr(officer, 'id', -1))
            skip = _battle_ai_current_mode_skip_reason_08023780(
                state,
                battle,
                officer,
                unit,
                mode_player_controlled=bool(mode_player_controlled),
            )
            row = {
                'officer_id': int(officer_id),
                'score_08023594': dict(score),
                'skip_reason': str(skip),
                'strategy_runner_08023354_called': False,
                'strategy_command_executed': False,
                'readiness_write_0805b070': {},
                'init_entry_active_tail': {},
                'result_conversion_0804ae20': {},
            }
            if skip:
                scan_rows.append(row)
                continue
            eligible_count += 1
            battle.current_selected_officer_id = int(officer_id)
            row['strategy_runner_08023354_called'] = True
            before_action_count = len(actions)
            command_executed = _execute_actor_turn(
                state,
                battle,
                officer,
                unit,
                int(side),
                int(round_no),
                actions,
            )
            row['strategy_command_executed'] = bool(command_executed)
            row['action_log_delta'] = int(len(actions) - before_action_count)
            readiness_write = dict(getattr(battle, 'last_action_readiness_write', {}) or {})
            row['readiness_write_0805b070'] = readiness_write
            row['init_entry_active_tail'] = dict(
                getattr(battle, 'last_action_init_entry_active_tail', {}) or {}
            )
            result_conversion = dict(
                getattr(battle, 'last_action_result_conversion_0804ae20', {}) or {}
            )
            if int(result_conversion.get('converter_addr', 0)) != GBA_BATTLE_RESULT_CONVERSION_ADDR:
                raise ValueError('0x08023354 omitted executable 0x0804AE20 result conversion')
            row['result_conversion_0804ae20'] = result_conversion
            readiness_writes.append(readiness_write)
            executed_ids.append(int(officer_id))
            scan_rows.append(row)
            if int(result_conversion.get('return_value', 0)) != 0:
                cycle['scan_rows'] = tuple(scan_rows)
                cycle['eligible_count'] = int(eligible_count)
                pass2_cycles.append(cycle)
                trace = {
                    'runner_addr': GBA_BATTLE_CURRENT_MODE_AUTO_RUNNER_ADDR,
                    'mode': int(mode_i),
                    'side_0803ff80': int(side),
                    'mode_player_controlled_080401f4': bool(mode_player_controlled),
                    'mode_write_0200f450_2': dict(mode_write),
                    'preview_scan_08023708': dict(preview),
                    'preview_pass_rows': tuple(preview_rows),
                    'pass2_cycles': tuple(pass2_cycles),
                    'executed_officer_ids': tuple(executed_ids),
                    'readiness_writes_0805b070': tuple(readiness_writes),
                    'return_value': 1,
                    'end_reason': '0x08023354_result_conversion_nonzero',
                    'winner_side_byte_0200f450_5': int(result_conversion['winner_after']),
                    'result_state_byte_0200f450_6': int(result_conversion['state_after']),
                    'result_conversion_0804ae20': dict(result_conversion),
                }
                battle.last_current_mode_auto_strategy = trace
                history = list(getattr(battle, 'current_mode_auto_strategy_history', []) or [])
                history.append(trace)
                battle.current_mode_auto_strategy_history = history[-64:]
                return trace
        cycle['scan_rows'] = tuple(scan_rows)
        cycle['eligible_count'] = int(eligible_count)
        pass2_cycles.append(cycle)
        remaining = []
        for officer, unit, _score in _battle_ai_current_mode_sorted_rows_08023780(state, battle, mode_i):
            if not _battle_ai_current_mode_skip_reason_08023780(
                state,
                battle,
                officer,
                unit,
                # 0x08040340(mode, 1) ignores the player/delegated bit and
                # asks whether any status-clean linked-root active-head entry can still act.
                mode_player_controlled=False,
            ):
                remaining.append(int(getattr(officer, 'id', -1)))
        cycle['post_scan_mode1_08040340_remaining_officer_ids'] = tuple(remaining)
        if not remaining:
            break

    trace = {
        'runner_addr': GBA_BATTLE_CURRENT_MODE_AUTO_RUNNER_ADDR,
        'mode': int(mode_i),
        'side_0803ff80': int(side),
        'mode_player_controlled_080401f4': bool(mode_player_controlled),
        'mode_write_0200f450_2': dict(mode_write),
        'preview_scan_08023708': dict(preview),
        'preview_pass_rows': tuple(preview_rows),
        'pass2_cycles': tuple(pass2_cycles),
        'executed_officer_ids': tuple(executed_ids),
        'readiness_writes_0805b070': tuple(readiness_writes),
        'return_value': 0,
        'end_reason': 'mode_exhausted_08040340',
        'winner_side': -1,
    }
    battle.last_current_mode_auto_strategy = trace
    history = list(getattr(battle, 'current_mode_auto_strategy_history', []) or [])
    history.append(trace)
    battle.current_mode_auto_strategy_history = history[-64:]
    return trace


def _battle_turn_order_post_mode_tail_0804ce28(
    state: Any,
    battle: Any,
    mode: int,
) -> dict[str, Any]:
    """Run the exact ``0x0804CE28 -> 0x0804CE30`` post-mode call order."""
    recovery = gba_battle_taiki_kaifuku_0804c990(state, battle, mode=int(mode))
    fire = gba_battle_taiki_fire_0804cb40(state, battle, mode=int(mode))
    result = gba_battle_result_conversion_0804ae20(state, battle)
    return {
        'taiki_kaifuku_0804c990': dict(recovery),
        'taiki_fire_0804cb40': dict(fire),
        'result_conversion_0804ae20': dict(result),
        'return_value': int(result['return_value']),
    }


def _battle_result_scene_projection_0804ae20(
    result_trace: Mapping[str, Any],
) -> tuple[bool, int, str]:
    """Project only proven selectors into the Python scene result surface."""
    if int(result_trace.get('return_value', 0)) == 0:
        return False, -1, 'unresolved'
    selector = int(result_trace.get('state_after', 0xFF)) & 0xFF
    winner = int(result_trace.get('winner_after', 0xFF)) & 0xFF
    if selector in (0, 1) and winner in (0, 1):
        return True, int(winner), (
            'attacker_victory' if winner == 0 else 'defender_victory'
        )
    if selector == 4:
        return True, -1, 'decisive_battle_pending'
    return True, -1, 'unresolved'


def _set_battle_unit_turn_flags(unit: Any, *, can_act: bool, can_move: bool) -> None:
    for attr, value in (('can_act', bool(can_act)), ('can_move', bool(can_move))):
        if hasattr(unit, attr):
            try:
                setattr(unit, attr, value)
            except Exception:
                pass


def _refresh_battle_unit_turn(state: Any, unit: Any, *, readiness: int = 7) -> None:
    officer = _get_officer(state, int(getattr(unit, 'officer_id', -1)))
    _set_battle_unit_turn_flags(unit, can_act=True, can_move=True)
    if officer is not None:
        _refresh_readiness(officer, unit, minimum=int(readiness))


def gba_battle_manual_end_player_round(
    state: Any,
    commandable_force_ids: Any = (),
) -> dict[str, Any]:
    """Finish one manually controlled battle round and run non-player units.

    The full auto resolver keeps acting until the battle ends.  This wrapper
    advances only the opposing side for the current tactical round, then resets
    all surviving units for the next player round.
    """
    battle = _battle(state)
    if battle is None:
        return {'ok': False, 'reason': 'no_active_battle'}
    commandable = {int(v) for v in list(commandable_force_ids or []) if int(v) >= 0}
    if not commandable:
        commandable = {int(getattr(battle, 'attacker_force_id', -1))}
    round_no = max(1, int(getattr(battle, 'turn_number', 0) or 1))
    actions: list[dict[str, Any]] = []
    set_turn = gba_battle_set_turn_table_0804cbd4(state, battle)
    mode_runs: list[dict[str, Any]] = []
    executed_order: list[int] = []
    turn_stopped = False
    final_result_conversion: dict[str, Any] = {}
    for mode_index, mode in enumerate(tuple(set_turn.get('mode_order', ()) or ())):
        battle.current_mode_order_index = int(mode_index)
        head, head_unit = _battle_ai_mode_ring_head_0803fe9c(state, battle, int(mode))
        force_id = int(getattr(head_unit, 'force_id', -1)) if head_unit is not None else -1
        if head is None:
            mode_write = _battle_ai_set_current_mode_byte_0200f450_2(battle, int(mode))
            post_mode = _battle_turn_order_post_mode_tail_0804ce28(state, battle, int(mode))
            mode_run = {
                'mode': int(mode),
                'skipped': True,
                'reason': 'mode_ring_empty_after_set_turn_table',
                'mode_write_0200f450_2': dict(mode_write),
                **dict(post_mode),
            }
            mode_runs.append(mode_run)
            if int(post_mode['return_value']) != 0:
                turn_stopped = True
                final_result_conversion = dict(post_mode['result_conversion_0804ae20'])
                break
            continue
        if force_id in commandable:
            mode_write = _battle_ai_set_current_mode_byte_0200f450_2(battle, int(mode))
            post_mode = _battle_turn_order_post_mode_tail_0804ce28(state, battle, int(mode))
            mode_run = {
                'mode': int(mode),
                'skipped': True,
                'reason': 'commandable_force_mode',
                'head_officer_id': int(getattr(head, 'id', -1)),
                'force_id': int(force_id),
                'mode_write_0200f450_2': dict(mode_write),
                **dict(post_mode),
            }
            mode_runs.append(mode_run)
            if int(post_mode['return_value']) != 0:
                turn_stopped = True
                final_result_conversion = dict(post_mode['result_conversion_0804ae20'])
                break
            continue
        early_prefix = _battle_ai_early_per_step_active_prefix_0804c818(
            state,
            battle,
            int(mode),
        )
        mode_run = _battle_ai_current_mode_auto_strategy_runner_08023780(
            state,
            battle,
            int(mode),
            int(round_no),
            actions,
            mode_player_controlled=False,
            max_rounds=999,
        )
        mode_run['early_per_step_active_prefix_0804c818'] = dict(early_prefix)
        executed_order.extend(int(v) for v in tuple(mode_run.get('executed_officer_ids', ()) or ()))
        if int(mode_run.get('return_value', 0)) != 0:
            mode_run['post_mode_tail_skipped'] = '0x0804c818_return_nonzero'
            final_result_conversion = dict(mode_run.get('result_conversion_0804ae20', {}) or {})
            turn_stopped = True
            mode_runs.append(dict(mode_run))
            break
        post_mode = _battle_turn_order_post_mode_tail_0804ce28(state, battle, int(mode))
        mode_run.update(dict(post_mode))
        mode_runs.append(dict(mode_run))
        if int(post_mode['return_value']) != 0:
            final_result_conversion = dict(post_mode['result_conversion_0804ae20'])
            turn_stopped = True
            break
    battle.turn_order = tuple(executed_order)
    _sync_defeated_flags(state, battle)
    round_tail = (
        {}
        if turn_stopped
        else gba_battle_everyturn2_round_tail_08034d8c(state, battle, round_no)
    )
    try:
        runtime_orders = dict(getattr(battle, 'round_runtime_mode_orders', {}) or {})
        runtime_orders[round_no] = {
            'set_turn_table': dict(set_turn),
            'mode_order': tuple(set_turn.get('mode_order', ()) or ()),
            'terminated_mode_order': tuple(set_turn.get('terminated_mode_order', ()) or ()),
            'mode_runs': tuple(mode_runs),
            'order': tuple(executed_order),
            'everyturn2_tail': round_tail,
        }
        battle.round_runtime_mode_orders = runtime_orders
    except Exception:
        pass
    _finished, winner_side, resolution = _battle_result_scene_projection_0804ae20(
        final_result_conversion
    )
    if not turn_stopped:
        for unit in list(getattr(battle, 'units', []) or []):
            if bool(getattr(unit, 'is_alive', False)):
                _refresh_battle_unit_turn(state, unit, readiness=7)
        battle.turn_number = round_no + 1
    attacker_after = _total_troops(state, battle, 0)
    defender_after = _total_troops(state, battle, 1)
    result = GbaBattleSceneResult(
        ok=True,
        winner_side=int(winner_side),
        loser_side=(1 - int(winner_side)) if int(winner_side) in (0, 1) else -1,
        resolution=str(resolution),
        round_count=int(round_no),
        action_count=len(actions),
        attacker_force_id=int(getattr(battle, 'attacker_force_id', -1)),
        defender_force_id=int(getattr(battle, 'defender_force_id', -1)),
        source_city_id=int(getattr(state, 'gba_last_war_src_city_id', -1)),
        target_city_id=int(getattr(state, 'gba_last_war_target_city_id', -1)),
        attacker_alive_count=len(_alive_unit_rows(state, battle, 0)),
        defender_alive_count=len(_alive_unit_rows(state, battle, 1)),
        attacker_troops_after=attacker_after,
        defender_troops_after=defender_after,
        actions=tuple(actions),
        settlement={},
        battle_result_presenter=_battle_scene_result_presenter_surface(
            round_count=round_no,
            action_count=len(actions),
            attacker_troops_after=attacker_after,
            defender_troops_after=defender_after,
        ),
        retreat_prompt_packet=_battle_retreat_prompt_packet(str(resolution), int(winner_side)),
        native_battle_presenter_pending=False,
        native_retreat_prompt_pending=False,
    ).as_dict()
    result['round_tail'] = round_tail
    result['turn_order_stopped_by_result_conversion'] = bool(turn_stopped)
    result['result_conversion_0804ae20'] = dict(final_result_conversion)
    battle.last_battle_scene_loop = result
    battle.battle_scene_history = (list(getattr(battle, 'battle_scene_history', []) or []) + [result])[-16:]
    if state is not None:
        state.gba_last_battle_scene_loop = result
        state.gba_battle_scene_history = (list(getattr(state, 'gba_battle_scene_history', []) or []) + [result])[-16:]
    return result


# ---------------------------------------------------------------------------
# Strategic settlement
# ---------------------------------------------------------------------------


def _remove_from_list_once(items: Any, value: int) -> None:
    try:
        while int(value) in items:
            items.remove(int(value))
    except Exception:
        pass


def _append_unique(items: Any, value: int) -> None:
    try:
        if int(value) not in list(items or []):
            items.append(int(value))
    except Exception:
        pass


def _unique_ints(values: Any) -> list[int]:
    out: list[int] = []
    for value in list(values or []):
        try:
            value_i = int(value)
        except Exception:
            continue
        if value_i >= 0 and value_i not in out:
            out.append(value_i)
    return out


def _remove_force_id_from_list(values: Any, remove_id: int) -> list[int]:
    return [int(v) for v in list(values or []) if int(v) != int(remove_id)]


def _sync_battle_force_target_descriptor_raw(force: Any) -> None:
    raw = getattr(force, 'gba_runtime_raw_record', b'')
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b''
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    elif not isinstance(raw, bytes):
        raw = b''
    buf = bytearray(raw[:0x38] + bytes(max(0, 0x38 - len(raw))))
    target_force = int(getattr(force, 'target_force_slot', -1))
    target_city = int(getattr(force, 'target_city_id', -1))
    desc = int(getattr(force, 'diplomacy_descriptor_field', 0)) & 0xFFFF
    buf[0x23] = 0xFF if target_force < 0 else (target_force & 0xFF)
    buf[0x24] = 0xFF if target_city < 0 else (target_city & 0xFF)
    buf[0x36] = desc & 0xFF
    buf[0x37] = (desc >> 8) & 0xFF
    force.gba_runtime_raw_record = bytes(buf)


def _sync_battle_force_com_target_slots_raw(force: Any) -> None:
    sync = getattr(force, 'sync_com_target_slots_raw_record', None)
    if callable(sync):
        sync()
        return
    raw = getattr(force, 'gba_runtime_raw_record', b'')
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b''
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    elif isinstance(raw, memoryview):
        raw = raw.tobytes()
    elif not isinstance(raw, bytes):
        raw = b''
    buf = bytearray(raw[:0x38] + bytes(max(0, 0x38 - len(raw))))
    alliance = int(getattr(force, 'com_alliance_target_force_slot', -1))
    attack = int(getattr(force, 'com_attack_target_force_slot', -1))
    buf[0x08] = 0xFF if alliance < 0 else (alliance & 0xFF)
    buf[0x09] = 0xFF if attack < 0 else (attack & 0xFF)
    force.gba_runtime_raw_record = bytes(buf)


def _battle_force_owned_city_ids(state: Any, force: Any) -> list[int]:
    fid = int(getattr(force, 'id', -1))
    out: list[int] = []
    for cid in list(getattr(force, 'cities', []) or []):
        city = _get_city(state, int(cid))
        if city is not None and int(getattr(city, 'force_id', -1)) == fid and int(cid) not in out:
            out.append(int(cid))
    for city in list(getattr(state, 'cities', []) or []):
        cid = int(getattr(city, 'id', -1))
        if int(getattr(city, 'force_id', -1)) == fid and cid not in out:
            out.append(cid)
    return out


def _battle_active_force_officer_ids(state: Any, force: Any) -> list[int]:
    fid = int(getattr(force, 'id', -1))
    out: list[int] = []
    for officer in list(getattr(state, 'officers', []) or []):
        oid = int(getattr(officer, 'id', -1))
        if oid < 0:
            continue
        if int(getattr(officer, 'force_id', -1)) != fid:
            continue
        if not bool(getattr(officer, 'is_alive', True)) or bool(getattr(officer, 'is_captured', False)):
            continue
        if oid not in out:
            out.append(oid)
    return out


def _battle_cleanup_collapsed_force_refs(state: Any, collapsed_force: Any) -> int:
    target_id = int(getattr(collapsed_force, 'id', -1))
    changed = 0
    for force in list(getattr(state, 'forces', []) or []):
        if force is None:
            continue
        for attr in ('allied_with', 'at_war_with', 'trade_partners'):
            before = list(getattr(force, attr, []) or [])
            after = _remove_force_id_from_list(before, target_id)
            if after != before:
                setattr(force, attr, after)
                changed += 1
        terms = getattr(force, 'alliance_terms', None)
        if isinstance(terms, dict) and target_id in terms:
            terms.pop(target_id, None)
            changed += 1
        rels = getattr(force, 'directed_relations', None)
        if isinstance(rels, dict) and target_id in rels:
            rels.pop(target_id, None)
            changed += 1
        if int(getattr(force, 'target_force_slot', -1)) == target_id:
            force.target_force_slot = -1
            force.target_city_id = -1
            force.diplomacy_descriptor_field = 0
            _sync_battle_force_target_descriptor_raw(force)
            changed += 1
        sync_com_slots = False
        if int(getattr(force, 'com_alliance_target_force_slot', -1)) == target_id:
            force.com_alliance_target_force_slot = -1
            changed += 1
            sync_com_slots = True
        if int(getattr(force, 'com_attack_target_force_slot', -1)) == target_id:
            force.com_attack_target_force_slot = -1
            changed += 1
            sync_com_slots = True
        if sync_com_slots:
            _sync_battle_force_com_target_slots_raw(force)
    return changed


def _battle_rebuild_force_runtime_after_city_change(state: Any, force: Any) -> dict[str, Any]:
    if force is None:
        return {'force_id': -1, 'skipped': True}
    fid = int(getattr(force, 'id', -1))
    old_cities = tuple(int(v) for v in list(getattr(force, 'cities', []) or []))
    old_head_city_id = int(getattr(force, 'head_city_id', -1))
    old_capital_city_id = int(getattr(force, 'capital_city_id', -1))
    old_head_officer_id = int(getattr(force, 'head_officer_id', -1))
    owned = _battle_force_owned_city_ids(state, force)
    force.cities = list(owned)
    active_officers = _battle_active_force_officer_ids(state, force)
    collapsed = len(owned) == 0 and int(getattr(force, 'wandering_pending_city_id', -1)) < 0
    released_officers: list[int] = []
    cleaned_refs = 0

    if owned:
        if int(getattr(force, 'capital_city_id', -1)) not in owned:
            force.capital_city_id = owned[0]
        if int(getattr(force, 'head_city_id', -1)) not in owned:
            force.head_city_id = owned[0]
        if active_officers and int(getattr(force, 'head_officer_id', -1)) not in active_officers:
            force.head_officer_id = active_officers[0]
    else:
        force.capital_city_id = -1
        force.head_city_id = -1
        force.head_officer_id = -1
        force.force_soldiers_100_total = 0
        force.force_composite_summary = 0
        if collapsed:
            for officer in list(getattr(state, 'officers', []) or []):
                if int(getattr(officer, 'force_id', -1)) != fid:
                    continue
                if bool(getattr(officer, 'is_captured', False)):
                    continue
                oid = int(getattr(officer, 'id', -1))
                officer.force_id = -1
                officer.city_id = -1
                officer.has_acted = False
                officer.citydev_action_flag = False
                if oid >= 0:
                    released_officers.append(oid)
            force.officers = []
            force.ruler_id = -1
            force.com_alliance_target_force_slot = -1
            force.com_attack_target_force_slot = -1
            force.target_force_slot = -1
            force.target_city_id = -1
            force.diplomacy_descriptor_field = 0
            force.directed_relations = {}
            force.allied_with = []
            force.alliance_terms = {}
            force.city_report_levels = {}
            force.at_war_with = []
            force.trade_partners = []
            _sync_battle_force_com_target_slots_raw(force)
            _sync_battle_force_target_descriptor_raw(force)
            cleaned_refs = _battle_cleanup_collapsed_force_refs(state, force)

    return {
        'force_id': fid,
        'old_cities': old_cities,
        'cities': tuple(int(v) for v in list(getattr(force, 'cities', []) or [])),
        'old_head_city_id': old_head_city_id,
        'head_city_id': int(getattr(force, 'head_city_id', -1)),
        'old_capital_city_id': old_capital_city_id,
        'capital_city_id': int(getattr(force, 'capital_city_id', -1)),
        'old_head_officer_id': old_head_officer_id,
        'head_officer_id': int(getattr(force, 'head_officer_id', -1)),
        'active_officer_ids': tuple(active_officers),
        'released_officer_ids': tuple(released_officers),
        'collapsed': bool(collapsed),
        'cleaned_force_refs': int(cleaned_refs),
        'native_force_runtime_cleanup_pending': False,
    }


def _battle_result_popup_surface(samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return dict(build_gba_battle_result_popup_surface(samples))


def _battle_scene_result_presenter_surface(
    *,
    round_count: int,
    action_count: int,
    attacker_troops_after: int,
    defender_troops_after: int,
) -> dict[str, Any]:
    return _battle_result_popup_surface((
        {'kind': 'battle_scene_round_count', 'message_id': 0x1F70, 'value': int(round_count), 'x': 80, 'y': 28},
        {'kind': 'battle_scene_action_count', 'message_id': 0x1F71, 'value': int(action_count), 'x': 80, 'y': 44},
        {'kind': 'battle_scene_attacker_troops_after', 'message_id': 0x1F72, 'value': int(attacker_troops_after), 'x': 80, 'y': 60},
        {'kind': 'battle_scene_defender_troops_after', 'message_id': 0x1F73, 'value': int(defender_troops_after), 'x': 80, 'y': 76},
    ))


def _battle_settlement_presenter_surface(settlement: Mapping[str, Any]) -> dict[str, Any]:
    captured = tuple(int(v) for v in tuple(settlement.get('captured_officer_ids', ()) or ()))
    retreated = tuple(int(v) for v in tuple(settlement.get('retreated_officer_ids', ()) or ()))
    return _battle_result_popup_surface((
        {'kind': 'battle_settlement_winner_side', 'message_id': 0x1F74, 'value': int(settlement.get('winner_side', -1)), 'x': 96, 'y': 32},
        {'kind': 'battle_settlement_owner_after', 'message_id': 0x1F75, 'value': int(settlement.get('target_city_owner_after', -1)), 'x': 96, 'y': 48},
        {'kind': 'battle_settlement_captured_count', 'message_id': 0x1F76, 'value': len(captured), 'x': 96, 'y': 64},
        {'kind': 'battle_settlement_retreated_count', 'message_id': 0x1F77, 'value': len(retreated), 'x': 96, 'y': 80},
    ))


def _battle_retreat_prompt_packet(resolution: str, winner_side: int) -> dict[str, Any]:
    return {
        'ok': True,
        'resolution': str(resolution),
        'winner_side': int(winner_side),
        'prompt_required': False,
        'auto_resolution_modeled': True,
        'native_retreat_prompt_pending': False,
    }


def _sync_force_city_lists(attacker_force: Any, defender_force: Any, target_city_id: int, attacker_won: bool) -> None:
    if attacker_won:
        if defender_force is not None:
            _remove_from_list_once(getattr(defender_force, 'cities', []), int(target_city_id))
        if attacker_force is not None:
            _append_unique(getattr(attacker_force, 'cities', []), int(target_city_id))
    else:
        if attacker_force is not None:
            _remove_from_list_once(getattr(attacker_force, 'cities', []), int(target_city_id))
        if defender_force is not None:
            _append_unique(getattr(defender_force, 'cities', []), int(target_city_id))


def _battle_rebuild_force_contact_matrix_after_city_change(state: Any) -> dict[str, Any]:
    try:
        from .scenario_data import rebuild_gba_force_contact_matrix_0806270c
    except Exception:  # pragma: no cover - standalone uploaded layout
        from scenario_data import rebuild_gba_force_contact_matrix_0806270c  # type: ignore

    record = dict(rebuild_gba_force_contact_matrix_0806270c(state))
    record['event_kind'] = 'battle_settlement_city_owner_changed'
    try:
        state.gba_last_battle_force_contact_matrix_rebuild = dict(record)
        history = list(getattr(state, 'gba_battle_force_contact_matrix_rebuild_history', []) or [])
        history.append(dict(record))
        state.gba_battle_force_contact_matrix_rebuild_history = history[-64:]
    except Exception:
        pass
    return record


def _battle_absorb_officerless_defender_cities(state: Any, attacker_force: Any, defender_force: Any) -> dict[str, Any]:
    if state is None or attacker_force is None or defender_force is None:
        return {'executed': False, 'reason': 'missing_state_or_force', 'transferred_city_ids': ()}
    attacker_id = int(getattr(attacker_force, 'id', -1))
    defender_id = int(getattr(defender_force, 'id', -1))
    if attacker_id < 0 or defender_id < 0 or attacker_id == defender_id:
        return {'executed': False, 'reason': 'invalid_force_ids', 'transferred_city_ids': ()}

    active_defender_ids = tuple(_battle_active_force_officer_ids(state, defender_force))
    if active_defender_ids:
        return {
            'executed': False,
            'reason': 'active_defender_officers_remaining',
            'active_defender_officer_ids': active_defender_ids,
            'transferred_city_ids': (),
        }

    transferred: list[int] = []
    rescued: list[int] = []
    for cid in tuple(_battle_force_owned_city_ids(state, defender_force)):
        city = _get_city(state, int(cid))
        if city is None or int(getattr(city, 'force_id', -1)) != defender_id:
            continue
        city.force_id = attacker_id
        _remove_from_list_once(getattr(defender_force, 'cities', []), int(cid))
        _append_unique(getattr(attacker_force, 'cities', []), int(cid))
        transferred.append(int(cid))

        for oid in list(getattr(city, 'stationed_officers', []) or []):
            off = _get_officer(state, int(oid))
            if off is None:
                continue
            if bool(getattr(off, 'is_captured', False)) and int(getattr(off, 'force_id', -1)) == attacker_id:
                off.is_captured = False
                rescued.append(int(oid))

    return {
        'executed': bool(transferred),
        'reason': 'defender_force_has_no_active_officers' if transferred else 'no_remaining_defender_cities',
        'attacker_force_id': attacker_id,
        'defender_force_id': defender_id,
        'transferred_city_ids': tuple(transferred),
        'rescued_prisoner_ids': tuple(rescued),
        'settlement_addr': GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR,
        'native_force_runtime_cleanup_pending': False,
    }


def _battle_runtime_retreat_city(state: Any, battle: Any, officer_id: int):
    off = _get_officer(state, int(officer_id))
    unit = _find_unit(battle, int(officer_id))
    for obj in (unit, off):
        if obj is None:
            continue
        try:
            cid = int(getattr(obj, 'battle_runtime_retreat_city_id', -1))
        except Exception:
            cid = -1
        if cid >= 0 and cid != 0xFF:
            city = _get_city(state, cid)
            if city is not None:
                return city
    return None


def _battle_capture_clear_city_owned_chain_0808b7c4(state: Any, city: Any) -> dict[str, Any]:
    """Execute the attacker-victory city-chain clear before owner transfer."""
    if city is None:
        return {'ok': False, 'reason': 'city_missing'}
    try:
        from ..game.strategic_ai import gba_recruit_relocate_simple_owned_remove_surface_080097ac
    except Exception:  # pragma: no cover - standalone uploaded-file layout
        from strategic_ai import gba_recruit_relocate_simple_owned_remove_surface_080097ac  # type: ignore

    city_id = int(getattr(city, 'id', -1))
    calls: list[dict[str, Any]] = []
    seen: set[int] = set()
    while True:
        head_id = int(getattr(city, 'head_owned_officer_id', -1))
        if head_id < 0 or head_id == 0xFFFF:
            break
        if head_id in seen:
            raise ValueError(f'0x0808B7C4 city {city_id} repeated head officer {head_id}')
        seen.add(head_id)
        officer = _get_officer(state, head_id)
        if officer is None:
            raise ValueError(f'0x0808B7C4 city {city_id} head officer {head_id} is missing')
        runtime_a = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
        lane_offset = (head_id - 1) * 0x14 + 0x09
        if lane_offset < 0 or lane_offset >= len(runtime_a):
            raise ValueError(f'0x0805EE54 officer {head_id} runtime-A lane is missing')
        lane_city_id = int(runtime_a[lane_offset]) & 0xFF
        trace = dict(gba_recruit_relocate_simple_owned_remove_surface_080097ac(
            state,
            lane_city_id,
            head_id,
        ))
        remove_trace = dict(trace.get('remove_trace_080093c8', {}) or {})
        if not bool(remove_trace.get('removed', False)):
            raise ValueError(
                f'0x0808B7C4 -> 0x0805EE54 could not remove head officer {head_id} '
                f'from runtime lane city {lane_city_id}'
            )
        setattr(officer, 'battle_runtime_strategic_chain_removed_pending_insert', True)
        setattr(officer, 'battle_runtime_strategic_chain_remove_addr', GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR)
        setattr(officer, 'battle_runtime_origin_city_id_0808b7c4', lane_city_id)
        calls.append({
            'head_officer_id': head_id,
            'runtime_lane_city_id_08006dc8': lane_city_id,
            'officer_remove_addr': GBA_BATTLE_CAPTURE_CITY_OFFICER_REMOVE_ADDR,
            'officer_remove_call_site': GBA_BATTLE_CAPTURE_CITY_OFFICER_REMOVE_CALL_SITE,
            'simple_remove_addr': GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR,
            'simple_remove_call_site': 0x0805EE7A,
            'trace_080097ac': trace,
        })
    detail = {
        'ok': True,
        'addr': GBA_BATTLE_CAPTURE_CITY_OWNED_CHAIN_CLEAR_ADDR,
        'call_site': GBA_BATTLE_CAPTURE_CITY_OWNED_CHAIN_CLEAR_CALL_SITE,
        'city_id': city_id,
        'remove_calls': tuple(calls),
        'removed_officer_ids': tuple(int(row['head_officer_id']) for row in calls),
        'native_call_pending': False,
    }
    setattr(state, 'gba_last_battle_capture_city_owned_chain_clear_0808b7c4', dict(detail))
    history = list(getattr(state, 'gba_battle_capture_city_owned_chain_clear_history_0808b7c4', []) or [])
    history.append(dict(detail))
    setattr(state, 'gba_battle_capture_city_owned_chain_clear_history_0808b7c4', history[-64:])
    return detail


def _project_battle_officer_to_strategic_city(state: Any, officer: Any, city: Any, force_id: int) -> dict[str, Any]:
    """Synchronize a high-level post-battle officer projection.

    This helper is not a claim that the native ``0x0805EA54`` body ran.  It
    invokes only the exact ``0x08009924`` insertion when a proved earlier raw
    owned-chain removal marker is present.
    """
    if officer is None or city is None:
        return {'applied': False, 'reason': 'officer_or_city_missing'}
    oid = int(getattr(officer, 'id', -1))
    insert_trace: dict[str, Any] = {}
    prelaunch_removed = bool(getattr(officer, 'battle_runtime_prelaunch_owned_chain_removed_08097734', False))
    strategic_chain_removed = bool(getattr(officer, 'battle_runtime_strategic_chain_removed_pending_insert', False)) or prelaunch_removed
    if strategic_chain_removed:
        try:
            from ..game.strategic_ai import gba_recruit_relocate_city_insert_surface_08009924
        except Exception:  # pragma: no cover - standalone uploaded-file layout
            from strategic_ai import gba_recruit_relocate_city_insert_surface_08009924  # type: ignore
        insert_trace = dict(gba_recruit_relocate_city_insert_surface_08009924(
            state,
            int(getattr(city, 'id', -1)),
            oid,
        ))
    for existing_city in list(getattr(state, 'cities', []) or []):
        if existing_city is not None:
            _remove_from_list_once(getattr(existing_city, 'stationed_officers', []), oid)
    _append_unique(getattr(city, 'stationed_officers', []), oid)
    officer.city_id = int(getattr(city, 'id', -1))
    officer.force_id = int(force_id)
    officer.is_captured = False
    setattr(officer, 'battle_runtime_prelaunch_owned_chain_removed_08097734', False)
    setattr(officer, 'battle_runtime_strategic_chain_removed_pending_insert', False)
    detail = {
        'applied': True,
        'projection_helper': '_project_battle_officer_to_strategic_city',
        'city_insert_addr': GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_ADDR,
        'officer_id': oid,
        'target_city_id': int(getattr(city, 'id', -1)),
        'force_id': int(force_id),
        'prelaunch_owned_chain_removed_08097734': prelaunch_removed,
        'strategic_chain_removed_pending_insert': strategic_chain_removed,
        'strategic_chain_remove_addr': int(getattr(officer, 'battle_runtime_strategic_chain_remove_addr', 0) or 0),
        'city_insert_08009924': insert_trace,
        'city_insert_executed': strategic_chain_removed,
        'city_insert_pending': not strategic_chain_removed,
    }
    setattr(officer, 'gba_last_battle_officer_city_projection', dict(detail))
    history = list(getattr(state, 'gba_battle_officer_city_projection_history', []) or [])
    history.append(dict(detail))
    setattr(state, 'gba_battle_officer_city_projection_history', history[-256:])
    return detail


def _write_battle_city_raw_u16(city: Any, offset: int, value: int) -> None:
    raw = getattr(city, 'gba_runtime_raw_record', b'')
    if isinstance(raw, str):
        try:
            raw = bytes.fromhex(raw)
        except ValueError:
            raw = b''
    raw = bytearray(raw if isinstance(raw, (bytes, bytearray)) else b'')
    if len(raw) < 0x5C:
        raw.extend(bytes(0x5C - len(raw)))
    v = int(value) & 0xFFFF
    raw[int(offset)] = v & 0xFF
    raw[int(offset) + 1] = (v >> 8) & 0xFF
    city.gba_runtime_raw_record = bytes(raw[:0x5C])


def _battle_city_garrison_soldiers_100(state: Any, city: Any) -> int:
    total = 0
    seen = False
    for oid in list(getattr(city, 'stationed_officers', []) or []):
        off = _get_officer(state, int(oid))
        if off is None:
            continue
        if not bool(getattr(off, 'is_alive', True)) or bool(getattr(off, 'is_captured', False)):
            continue
        if int(getattr(off, 'city_id', -1)) != int(getattr(city, 'id', -2)):
            continue
        seen = True
        total += max(0, int(getattr(off, 'unit_soldiers', 0) or 0))
    if seen:
        return max(0, min(GBA_BATTLE_CITY_SOLDIERS_CAP_100, total // 100))
    return max(0, min(GBA_BATTLE_CITY_SOLDIERS_CAP_100, int(getattr(city, 'draft_pool', 0) or 0)))


def _sync_battle_city_garrison_summary_080a8724(state: Any, city: Any) -> int:
    value = _battle_city_garrison_soldiers_100(state, city)
    city.draft_pool = int(value)
    _write_battle_city_raw_u16(city, GBA_BATTLE_CITY_SOLDIERS_OFFSET, value)
    return int(value)


def gba_battle_apply_strategic_settlement(
    state: GameState,
    battle: BattleState,
    *,
    winner_side: int,
    source_city_id: int,
    target_city_id: int,
) -> dict[str, Any]:
    """Apply the modeled city-capture / retreat tail after the battle body."""
    source_city = _get_city(state, int(source_city_id))
    target_city = _get_city(state, int(target_city_id))
    attacker_force_id = int(getattr(battle, 'attacker_force_id', -1))
    defender_force_id = int(getattr(battle, 'defender_force_id', -1))
    attacker_force = _get_force(state, attacker_force_id)
    defender_force = _get_force(state, defender_force_id)
    attacker_won = int(winner_side) == 0
    defender_won = int(winner_side) == 1
    changed_owner = False
    force_absorption_event: dict[str, Any] = {
        'executed': False,
        'reason': 'not_evaluated',
        'transferred_city_ids': (),
    }
    capture_city_chain_clear_0808b7c4: dict[str, Any] = {
        'ok': True,
        'executed': False,
        'reason': 'attacker_did_not_capture_target_city',
    }
    city_owner_transfer_080ac004: dict[str, Any] = {
        'executed': False,
        'reason': 'attacker_did_not_capture_target_city',
    }

    attacker_active_ids = [int(getattr(off, 'id', -1)) for off, unit, _side in _alive_unit_rows(state, battle, 0)]
    defender_active_ids = [int(getattr(off, 'id', -1)) for off, unit, _side in _alive_unit_rows(state, battle, 1)]
    attacker_run_away_ids = [int(getattr(off, 'id', -1)) for off, unit, _side in _run_away_unit_rows(state, battle, 0)]
    defender_run_away_ids = [int(getattr(off, 'id', -1)) for off, unit, _side in _run_away_unit_rows(state, battle, 1)]
    attacker_ids = _unique_ints(attacker_active_ids + attacker_run_away_ids)
    defender_ids = _unique_ints(defender_active_ids + defender_run_away_ids)
    defeated_ids: list[int] = []
    attacker_defeated_ids: list[int] = []
    defender_defeated_ids: list[int] = []
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', -1))
        off = _get_officer(state, oid)
        if off is not None and _troops(off, unit) <= 0:
            defeated_ids.append(oid)
            unit_force_id = int(getattr(unit, 'force_id', getattr(off, 'force_id', -1)))
            if unit_force_id == attacker_force_id:
                attacker_defeated_ids.append(oid)
            elif unit_force_id == defender_force_id:
                defender_defeated_ids.append(oid)

    attacker_participant_ids = _unique_ints(attacker_ids + attacker_defeated_ids)
    defender_participant_ids = _unique_ints(defender_ids + defender_defeated_ids)
    attacker_active_participant_ids = _unique_ints(attacker_active_ids + attacker_defeated_ids)

    if target_city is not None and attacker_won:
        capture_city_chain_clear_0808b7c4 = _battle_capture_clear_city_owned_chain_0808b7c4(state, target_city)
        capture_city_chain_clear_0808b7c4['executed'] = True
        try:
            from ..game.strategic_ai import gba_city_owner_transfer_surface_080ac004
        except Exception:  # pragma: no cover - standalone uploaded-file layout
            from strategic_ai import gba_city_owner_transfer_surface_080ac004  # type: ignore
        city_owner_transfer_080ac004 = dict(gba_city_owner_transfer_surface_080ac004(
            state,
            int(target_city.id),
            attacker_force_id,
        ))
        city_owner_transfer_080ac004['executed'] = True
        changed_owner = True
        # Move active attacking participants into the captured city.  Units that
        # already ran away keep their troops and stay at the source city.
        for oid in attacker_active_participant_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            _project_battle_officer_to_strategic_city(state, off, target_city, attacker_force_id)
        for oid in attacker_run_away_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            retreat_city = _battle_runtime_retreat_city(state, battle, oid) or source_city
            if retreat_city is not None:
                _project_battle_officer_to_strategic_city(state, off, retreat_city, attacker_force_id)
        retreat_city_id = -1
        if defender_force is not None:
            for cid in list(getattr(defender_force, 'cities', []) or []):
                if int(cid) != int(target_city.id):
                    retreat_city_id = int(cid)
                    break
        for oid in defender_participant_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            runtime_retreat_city = _battle_runtime_retreat_city(state, battle, oid) if oid in defender_run_away_ids else None
            if runtime_retreat_city is not None:
                _project_battle_officer_to_strategic_city(state, off, runtime_retreat_city, defender_force_id)
                continue
            _remove_from_list_once(getattr(target_city, 'stationed_officers', []), oid)
            if retreat_city_id >= 0 and oid in defender_ids:
                retreat_city = _get_city(state, retreat_city_id)
                if retreat_city is not None:
                    _project_battle_officer_to_strategic_city(state, off, retreat_city, defender_force_id)
            else:
                _project_battle_officer_to_strategic_city(state, off, target_city, defender_force_id)
                off.is_captured = True
    elif target_city is not None and defender_won:
        target_city.force_id = defender_force_id
        _sync_force_city_lists(attacker_force, defender_force, int(target_city.id), False)
        # Surviving attackers retreat to source; defeated attackers become
        # captives in the target city.  Defenders stay home.
        for oid in attacker_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            retreat_city = _battle_runtime_retreat_city(state, battle, oid) if oid in attacker_run_away_ids else None
            retreat_city = retreat_city or source_city
            if retreat_city is not None:
                _project_battle_officer_to_strategic_city(state, off, retreat_city, attacker_force_id)
        for oid in defeated_ids:
            off = _get_officer(state, oid)
            if off is None:
                continue
            if int(getattr(off, 'force_id', -1)) == attacker_force_id:
                _project_battle_officer_to_strategic_city(state, off, target_city, attacker_force_id)
                off.is_captured = True
        for oid in defender_participant_ids:
            off = _get_officer(state, oid)
            if off is not None:
                _project_battle_officer_to_strategic_city(state, off, target_city, defender_force_id)

    # Release prisoners rescued when their own force (re)takes the city. A
    # captured officer keeps his original force_id while held; once that force
    # owns the city he is held in, he is freed instead of remaining a permanent,
    # uncommandable captive after the holding city is reconquered.
    if changed_owner and target_city is not None:
        new_owner_id = int(getattr(target_city, 'force_id', -1))
        for oid in list(getattr(target_city, 'stationed_officers', []) or []):
            off = _get_officer(state, oid)
            if off is None:
                continue
            if bool(getattr(off, 'is_captured', False)) and int(getattr(off, 'force_id', -1)) == new_owner_id:
                off.is_captured = False

    if changed_owner and attacker_won:
        force_absorption_event = _battle_absorb_officerless_defender_cities(state, attacker_force, defender_force)

    descriptor_events: list[dict[str, Any]] = []
    if changed_owner and target_city is not None:
        try:
            from .commands import gba_resolve_force_target_descriptors_for_city_event
        except Exception:  # pragma: no cover - standalone uploaded layout
            try:
                from commands import gba_resolve_force_target_descriptors_for_city_event  # type: ignore
            except Exception:
                gba_resolve_force_target_descriptors_for_city_event = None  # type: ignore
        if callable(gba_resolve_force_target_descriptors_for_city_event):
            descriptor_city_ids = [int(getattr(target_city, 'id', target_city_id))]
            descriptor_city_ids.extend(int(cid) for cid in tuple(force_absorption_event.get('transferred_city_ids', ()) or ()))
            seen_descriptor_cities: set[int] = set()
            for cid in descriptor_city_ids:
                if int(cid) in seen_descriptor_cities:
                    continue
                seen_descriptor_cities.add(int(cid))
                city_for_descriptor = _get_city(state, int(cid))
                if city_for_descriptor is None:
                    continue
                descriptor_events.extend(gba_resolve_force_target_descriptors_for_city_event(
                    state, city_for_descriptor, int(getattr(city_for_descriptor, 'force_id', -1)),
                    event_kind='battle_settlement_city_owner_changed',
                ))

    force_runtime_events: list[dict[str, Any]] = []
    force_contact_matrix_event: dict[str, Any] = {}
    if changed_owner:
        force_contact_matrix_event = _battle_rebuild_force_contact_matrix_after_city_change(state)
        force_runtime_events.append(_battle_rebuild_force_runtime_after_city_change(state, attacker_force))
        force_runtime_events.append(_battle_rebuild_force_runtime_after_city_change(state, defender_force))

    # Write final troop counts back to owning officers.
    final_troops: dict[int, int] = {}
    for unit in list(getattr(battle, 'units', []) or []):
        oid = int(getattr(unit, 'officer_id', -1))
        off = _get_officer(state, oid)
        if off is None:
            continue
        val = _troops(off, unit)
        final_troops[oid] = val
        off.unit_soldiers = max(0, val)
        if val <= 0:
            # Preserve officer object for captivity/recruitment; do not mark dead
            # purely because the battle unit was routed.
            off.is_alive = True

    city_summary_sync_events: list[dict[str, Any]] = []
    city_summary_sync_ids = {int(source_city_id), int(target_city_id)}
    city_summary_sync_ids.update(int(cid) for cid in tuple(force_absorption_event.get('transferred_city_ids', ()) or ()))
    for oid in final_troops:
        off = _get_officer(state, oid)
        if off is not None:
            city_summary_sync_ids.add(int(getattr(off, 'city_id', -1)))
    for cid in sorted(city_summary_sync_ids):
        city = _get_city(state, int(cid))
        if city is None:
            continue
        before_payload = max(0, min(GBA_BATTLE_CITY_SOLDIERS_CAP_100, int(getattr(city, 'draft_pool', 0) or 0)))
        after_payload = _sync_battle_city_garrison_summary_080a8724(state, city)
        city_summary_sync_events.append({
            'addr': GBA_BATTLE_CITY_METRIC_GETTER_ADDR,
            'city_id': int(cid),
            'city_name': str(getattr(city, 'name', cid)),
            'payload_080a8724_before': int(before_payload),
            'payload_080a8724_after': int(after_payload),
            'changed': bool(before_payload != after_payload),
        })

    participant_ids = tuple(sorted({int(v) for v in attacker_ids + defender_ids + defeated_ids if int(v) >= 0}))
    captured_ids: list[int] = []
    retreated_ids: list[int] = []
    target_city_after = int(getattr(target_city, 'id', -1)) if target_city is not None else -1
    source_city_after = int(getattr(source_city, 'id', -1)) if source_city is not None else -1
    for oid in participant_ids:
        off = _get_officer(state, oid)
        if off is None:
            continue
        if bool(getattr(off, 'is_captured', False)):
            captured_ids.append(oid)
            continue
        off_city = int(getattr(off, 'city_id', -1))
        if oid in attacker_run_away_ids or oid in defender_run_away_ids:
            retreated_ids.append(oid)
        elif attacker_won and oid in defender_ids and off_city != target_city_after:
            retreated_ids.append(oid)
        elif defender_won and oid in attacker_ids and off_city == source_city_after:
            retreated_ids.append(oid)

    settlement = {
        'source_city_id': int(source_city_id),
        'target_city_id': int(target_city_id),
        'source_city_name': str(getattr(source_city, 'name', source_city_id)) if source_city is not None else str(source_city_id),
        'target_city_name': str(getattr(target_city, 'name', target_city_id)) if target_city is not None else str(target_city_id),
        'winner_side': int(winner_side),
        'attacker_force_id': attacker_force_id,
        'defender_force_id': defender_force_id,
        'attacker_force_name': str(getattr(attacker_force, 'name', attacker_force_id)) if attacker_force is not None else str(attacker_force_id),
        'defender_force_name': str(getattr(defender_force, 'name', defender_force_id)) if defender_force is not None else str(defender_force_id),
        'city_owner_changed': bool(changed_owner),
        'target_city_owner_after': int(getattr(target_city, 'force_id', -1)) if target_city is not None else -1,
        'target_city_owner_after_name': (
            str(getattr(_get_force(state, int(getattr(target_city, 'force_id', -1))), 'name', int(getattr(target_city, 'force_id', -1))))
            if target_city is not None and int(getattr(target_city, 'force_id', -1)) >= 0
            else t("label.none")
        ),
        'attacker_survivor_ids': tuple(attacker_ids),
        'defender_survivor_ids': tuple(defender_ids),
        'attacker_active_survivor_ids': tuple(attacker_active_ids),
        'defender_active_survivor_ids': tuple(defender_active_ids),
        'attacker_run_away_ids': tuple(attacker_run_away_ids),
        'defender_run_away_ids': tuple(defender_run_away_ids),
        'defeated_unit_ids': tuple(defeated_ids),
        'captured_officer_ids': tuple(captured_ids),
        'retreated_officer_ids': tuple(retreated_ids),
        'final_troops_by_officer': dict(final_troops),
        'settlement_addr': GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR,
        'force_target_descriptor_events': tuple(descriptor_events),
        'force_target_descriptor_events_count': len(descriptor_events),
        'native_force_target_descriptor_event_pending': False,
        'force_absorption_event': dict(force_absorption_event),
        'capture_city_chain_clear_0808b7c4': dict(capture_city_chain_clear_0808b7c4),
        'city_owner_transfer_080ac004': dict(city_owner_transfer_080ac004),
        'absorbed_force_city_ids': tuple(int(cid) for cid in tuple(force_absorption_event.get('transferred_city_ids', ()) or ())),
        'force_runtime_events': tuple(dict(e) for e in force_runtime_events),
        'force_contact_matrix_event': dict(force_contact_matrix_event),
        'collapsed_force_ids': tuple(
            int(e.get('force_id', -1)) for e in force_runtime_events if bool(e.get('collapsed', False))
        ),
        'native_force_runtime_cleanup_pending': False,
        'city_summary_sync_events': tuple(city_summary_sync_events),
        'city_summary_sync_changed_count': sum(1 for e in city_summary_sync_events if bool(e.get('changed', False))),
    }
    settlement['capture_presenter_packet'] = _battle_settlement_presenter_surface(settlement)
    settlement['native_capture_presenter_pending'] = bool(settlement['capture_presenter_packet'].get('native_battle_result_popup_pending', False))
    if battle is not None:
        battle.battle_scene_settlement = settlement
        battle.final_resolution = dict(settlement)
    if force_runtime_events:
        setattr(state, 'gba_last_battle_force_runtime_events', list(force_runtime_events))
        history = list(getattr(state, 'gba_battle_force_runtime_history', []) or [])
        history.extend(dict(e) for e in force_runtime_events)
        setattr(state, 'gba_battle_force_runtime_history', history[-64:])
    return settlement


# ---------------------------------------------------------------------------
# Public main loop
# ---------------------------------------------------------------------------


def _render_battle_round_grid(state: Any, battle: Any) -> list[str]:
    """Compact ASCII snapshot of unit positions for the battle log.

    Attacker units are tagged A1.. and defender units D1.. (ASCII keeps the grid
    aligned in text logs); a legend below maps each tag to officer and troops.
    """
    w = min(int(getattr(battle, 'map_width', 0) or 0), 20)
    h = min(int(getattr(battle, 'map_height', 0) or 0), 12)
    if w <= 0 or h <= 0:
        return []
    pos: dict[tuple[int, int], str] = {}
    legend: list[str] = []
    atk_n = def_n = 0
    for off, unit, side in _alive_unit_rows(state, battle):
        if int(side) == 0:
            atk_n += 1
            tag = f"A{atk_n}"
        else:
            def_n += 1
            tag = f"D{def_n}"
        x = int(getattr(unit, 'x', -1))
        y = int(getattr(unit, 'y', -1))
        if 0 <= x < w and 0 <= y < h:
            pos[(x, y)] = tag
        legend.append(f"{tag}:{getattr(off, 'name', '?')}({_troops(off, unit)})")
    lines = ["    " + "".join(f"{x:>4}" for x in range(w))]
    for y in range(h):
        cells = "".join(f"{pos.get((x, y), '.'):>4}" for x in range(w))
        lines.append(f"{y:>3} {cells}")
    if legend:
        lines.append("    " + "  ".join(legend))
    return lines


def gba_battle_scene_main_loop(
    state: GameState,
    *,
    source_city_id: int | None = None,
    target_city_id: int | None = None,
    launch_packet: Mapping[str, Any] | None = None,
    max_rounds: int = GBA_BATTLE_SCENE_DEFAULT_MAX_ROUNDS,
    apply_settlement: bool = True,
    capture_round_maps: bool = False,
) -> dict[str, Any]:
    """Run the modeled local-war battle body.

    Returns a stable dictionary with `native_battle_body_pending=False`, action
    history, winner side, final troop totals, and strategic settlement details.
    """
    battle = _battle(state)
    if battle is not None and list(getattr(battle, 'units', []) or []):
        materialized = dict(getattr(battle, 'battle_scene_materialize_summary', {}) or {})
        materialized.setdefault('ok', True)
        materialized.setdefault('source_city_id', int(source_city_id if source_city_id is not None else getattr(state, 'gba_last_war_src_city_id', -1)))
        materialized.setdefault('target_city_id', int(target_city_id if target_city_id is not None else getattr(state, 'gba_last_war_target_city_id', -1)))
    else:
        materialized = gba_battle_materialize_units_from_war_context(
            state,
            source_city_id=source_city_id,
            target_city_id=target_city_id,
            launch_packet=launch_packet,
        )
        if not bool(materialized.get('ok', False)):
            return {**materialized, 'battle_scene_main_loop_modeled': False, 'native_battle_body_pending': False}
        battle = _battle(state)
        if battle is None:
            return {'ok': False, 'error_key': 'battle.scene.reason.materialize_failed', 'native_battle_body_pending': False}
    source_city_id_i = int(materialized.get('source_city_id', source_city_id if source_city_id is not None else -1))
    target_city_id_i = int(materialized.get('target_city_id', target_city_id if target_city_id is not None else -1))

    actions: list[dict[str, Any]] = []
    round_grids: list[list[str]] = []
    winner_side = -1
    resolution = ''
    round_count = 0
    turn_order_stopped = False
    final_result_conversion: dict[str, Any] = {}
    for round_no in range(1, max(1, int(max_rounds)) + 1):
        round_count = round_no
        setattr(battle, 'turn_number', round_no)
        if capture_round_maps:
            round_grids.append(_render_battle_round_grid(state, battle))
        set_turn = gba_battle_set_turn_table_0804cbd4(state, battle)
        mode_runs: list[dict[str, Any]] = []
        executed_order: list[int] = []
        for mode_index, mode in enumerate(tuple(set_turn.get('mode_order', ()) or ())):
            battle.current_mode_order_index = int(mode_index)
            early_prefix = _battle_ai_early_per_step_active_prefix_0804c818(
                state,
                battle,
                int(mode),
            )
            mode_run = _battle_ai_current_mode_auto_strategy_runner_08023780(
                state,
                battle,
                int(mode),
                int(round_no),
                actions,
                mode_player_controlled=False,
                max_rounds=int(max_rounds),
            )
            mode_run['early_per_step_active_prefix_0804c818'] = dict(early_prefix)
            executed_order.extend(int(v) for v in tuple(mode_run.get('executed_officer_ids', ()) or ()))
            if int(mode_run.get('return_value', 0)) != 0:
                mode_run['post_mode_tail_skipped'] = '0x0804c818_return_nonzero'
                final_result_conversion = dict(
                    mode_run.get('result_conversion_0804ae20', {}) or {}
                )
                turn_order_stopped = True
                mode_runs.append(dict(mode_run))
                break
            post_mode = _battle_turn_order_post_mode_tail_0804ce28(
                state,
                battle,
                int(mode),
            )
            mode_run.update(dict(post_mode))
            mode_runs.append(dict(mode_run))
            if int(post_mode['return_value']) != 0:
                final_result_conversion = dict(post_mode['result_conversion_0804ae20'])
                turn_order_stopped = True
                break
        battle.turn_order = tuple(executed_order)
        _sync_defeated_flags(state, battle)
        round_tail = (
            {}
            if turn_order_stopped
            else gba_battle_everyturn2_round_tail_08034d8c(state, battle, round_no)
        )
        try:
            runtime_orders = dict(getattr(battle, 'round_runtime_mode_orders', {}) or {})
            runtime_orders[round_no] = {
                'set_turn_table': dict(set_turn),
                'mode_order': tuple(set_turn.get('mode_order', ()) or ()),
                'terminated_mode_order': tuple(set_turn.get('terminated_mode_order', ()) or ()),
                'mode_runs': tuple(mode_runs),
                'order': tuple(executed_order),
                'everyturn2_tail': round_tail,
            }
            battle.round_runtime_mode_orders = runtime_orders
        except Exception:
            pass
        if turn_order_stopped:
            _finished, winner_side, resolution = _battle_result_scene_projection_0804ae20(
                final_result_conversion
            )
            break
        finished, timeout_winner, timeout_resolution = _battle_resolution(
            state,
            battle,
            round_no,
            max_rounds,
        )
        if finished and int(round_no) >= int(max_rounds):
            winner_side = int(timeout_winner)
            resolution = str(timeout_resolution)
            break

    attacker_after = _total_troops(state, battle, 0)
    defender_after = _total_troops(state, battle, 1)
    attacker_alive = len(_alive_unit_rows(state, battle, 0))
    defender_alive = len(_alive_unit_rows(state, battle, 1))
    loser_side = 1 - winner_side if winner_side in (0, 1) else -1
    settlement: dict[str, Any] = {}
    if apply_settlement and winner_side in (0, 1):
        settlement = gba_battle_apply_strategic_settlement(
            state,
            battle,
            winner_side=winner_side,
            source_city_id=source_city_id_i,
            target_city_id=target_city_id_i,
        )

    battle_result_presenter = _battle_scene_result_presenter_surface(
        round_count=round_count,
        action_count=len(actions),
        attacker_troops_after=attacker_after,
        defender_troops_after=defender_after,
    )
    retreat_prompt_packet = _battle_retreat_prompt_packet(str(resolution or 'unresolved'), int(winner_side))
    result = GbaBattleSceneResult(
        ok=True,
        winner_side=int(winner_side),
        loser_side=int(loser_side),
        resolution=str(resolution or 'unresolved'),
        round_count=int(round_count),
        action_count=len(actions),
        attacker_force_id=int(getattr(battle, 'attacker_force_id', -1)),
        defender_force_id=int(getattr(battle, 'defender_force_id', -1)),
        source_city_id=source_city_id_i,
        target_city_id=target_city_id_i,
        attacker_alive_count=attacker_alive,
        defender_alive_count=defender_alive,
        attacker_troops_after=attacker_after,
        defender_troops_after=defender_after,
        actions=tuple(actions),
        settlement=settlement,
        battle_result_presenter=battle_result_presenter,
        retreat_prompt_packet=retreat_prompt_packet,
        native_battle_presenter_pending=bool(battle_result_presenter.get('native_battle_result_popup_pending', False)),
        native_retreat_prompt_pending=bool(retreat_prompt_packet.get('native_retreat_prompt_pending', False)),
    ).as_dict()
    result['last_current_battle_city_tick'] = dict(getattr(battle, 'last_current_battle_city_tick', {}) or {})
    result['current_battle_city_tick_history_count'] = len(list(getattr(battle, 'current_battle_city_tick_history', []) or []))
    result['side_local_gold_by_side'] = dict(getattr(battle, 'side_local_gold_by_side', {}) or {})
    result['side_local_food_by_side'] = dict(getattr(battle, 'side_local_food_by_side', {}) or {})
    result['current_battle_city_tick_modeled'] = bool(getattr(battle, 'current_battle_city_tick_modeled', False))
    result['native_current_battle_city_tick_pending'] = False
    result['native_side_local_supply_pending'] = False
    result['round_grids'] = round_grids
    result['turn_order_stopped_by_result_conversion'] = bool(turn_order_stopped)
    result['result_conversion_0804ae20'] = dict(final_result_conversion)
    result['native_decisive_battle_continuation_080506e4_pending'] = (
        int(final_result_conversion.get('state_after', 0xFF)) == 4
    )
    if state is not None and int(result.get('winner_side', -1)) in (0, 1):
        _clear_battle_scene_handoff_flag_02013500(state)

    battle.last_battle_scene_loop = result
    battle.battle_scene_history = (list(getattr(battle, 'battle_scene_history', []) or []) + [result])[-16:]
    battle.battle_scene_main_loop_modeled = True
    battle.native_battle_body_pending = False
    battle.final_resolution = dict(result)
    if state is not None:
        state.gba_last_battle_scene_loop = result
        state.gba_battle_scene_history = (list(getattr(state, 'gba_battle_scene_history', []) or []) + [result])[-16:]
        last = dict(getattr(state, 'gba_last_war_launch', {}) or {})
        if last:
            last['battle_scene_loop'] = {k: v for k, v in result.items() if k not in ('actions', 'round_grids')}
            last['native_battle_body_pending'] = False
            last['battle_scene_main_loop_modeled'] = True
            state.gba_last_war_launch = last
    return result


def format_gba_battle_scene_result(result: Mapping[str, Any], include_round_maps: bool = False) -> str:
    if not bool(result.get('ok', False)):
        return t("battle.scene.failed", reason=t("battle.result.reason.unknown"))
    winner = int(result.get('winner_side', -1))
    winner_text = t("battle.attacker") if winner == 0 else t("battle.defender") if winner == 1 else t("label.none")
    resolution = str(result.get('resolution', 'unresolved'))
    if resolution not in {
        'attacker_victory',
        'defender_victory',
        'attacker_withdraw_timeout',
        'attacker_troop_total_timeout',
        'defender_troop_total_timeout',
        'draw_timeout',
        'mutual_elimination',
        'unresolved',
    }:
        resolution = 'unresolved'
    resolution_key = f"battle.resolution.{resolution}"
    settlement = result.get('settlement', {}) if isinstance(result.get('settlement', {}), Mapping) else {}
    summary_key = "battle.scene.round_summary" if resolution == "unresolved" else "battle.scene.summary"
    summary_kwargs = {
        'rounds': int(result.get('round_count', 0)),
        'actions': int(result.get('action_count', 0)),
        'result': t(resolution_key),
        'winner': winner_text,
    }
    lines = [
        t(summary_key, **summary_kwargs),
        t(
            "battle.scene.current_troops" if resolution == "unresolved" else "battle.scene.troops",
            attacker=int(result.get('attacker_troops_after', 0)),
            defender=int(result.get('defender_troops_after', 0)),
        ),
    ]
    actions = tuple(dict(a) for a in tuple(result.get('actions', ()) or ()) if isinstance(a, Mapping))
    if actions:
        lines.append(t("battle.scene.actions_header"))
        round_grids = list(result.get('round_grids', ()) or [])
        if include_round_maps and round_grids:
            by_round: dict[int, list] = {}
            for action in actions:
                by_round.setdefault(int(action.get('round_no', 0) or 0), []).append(action)
            total_rounds = max(int(result.get('round_count', 0) or 0), len(round_grids))
            for r in range(1, total_rounds + 1):
                if r - 1 < len(round_grids) and round_grids[r - 1]:
                    lines.append(t("battle.round_map_header", round=r))
                    lines.extend(round_grids[r - 1])
                for action in by_round.get(r, []):
                    lines.append(_format_gba_battle_scene_action(action))
        else:
            for action in actions:
                lines.append(_format_gba_battle_scene_action(action))
    if settlement:
        changed = bool(settlement.get('city_owner_changed', False))
        target_city = _battle_scene_display_name(settlement.get('target_city_name'), "label.unknown_city")
        owner_after = _battle_scene_display_name(settlement.get('target_city_owner_after_name'), "label.unknown_force")
        key = "battle.scene.settlement.changed" if changed else "battle.scene.settlement.unchanged"
        lines.append(t(key, city=target_city, owner=owner_after))
    return "\n".join(lines)


def _battle_scene_display_name(value: Any, unknown_key: str) -> Any:
    if value in ("", None, -1, "?"):
        return t(unknown_key)
    if isinstance(value, int):
        return t(unknown_key)
    if isinstance(value, str) and value.strip().isdigit():
        return t(unknown_key)
    return value


def _format_gba_battle_scene_action(action: Mapping[str, Any]) -> str:
    kind = str(action.get('action', 'hold'))
    common = {
        'round': int(action.get('round_no', 0) or 0),
        'actor': _battle_scene_display_name(action.get('actor_name'), "label.unknown_officer"),
        'target': _battle_scene_display_name(action.get('target_name'), "label.unknown_officer"),
        'from_x': int(action.get('from_x', -1) or -1),
        'from_y': int(action.get('from_y', -1) or -1),
        'to_x': int(action.get('to_x', -1) or -1),
        'to_y': int(action.get('to_y', -1) or -1),
    }
    if kind == 'attack':
        return t(
            "battle.scene.action.attack",
            **common,
            target_loss=int(action.get('target_loss', 0) or 0),
            actor_loss=int(action.get('actor_loss', 0) or 0),
            target_after=int(action.get('target_troops_after', 0) or 0),
            actor_after=int(action.get('actor_troops_after', 0) or 0),
        )
    if kind == 'move':
        return t(
            "battle.scene.action.move",
            **common,
            actor_after=int(action.get('actor_troops_after', 0) or 0),
        )
    if kind in {
        'catapult',
        'ranged',
        'fire_arrow',
        'cooperative_attack',
        'assault',
        'duel',
        'fire_stratagem',
        'rockfall',
        'confusion',
        'chain',
        'false_report',
        'taunt',
        'lightning',
    }:
        action_label = t(f"battle.action.{kind}")
        if int(action.get('target_loss', 0) or 0) or int(action.get('actor_loss', 0) or 0):
            return t(
                "battle.scene.action.command_damage",
                **common,
                action=action_label,
                target_loss=int(action.get('target_loss', 0) or 0),
                actor_loss=int(action.get('actor_loss', 0) or 0),
                target_after=int(action.get('target_troops_after', 0) or 0),
                actor_after=int(action.get('actor_troops_after', 0) or 0),
            )
        if int(action.get('target_id', -1) or -1) >= 0:
            return t("battle.scene.action.command_target", **common, action=action_label)
        return t("battle.scene.action.command_cell", **common, action=action_label)
    return t("battle.scene.action.hold", **common)


__all__ = [
    name for name in globals()
    if name.startswith('GBA_BATTLE_SCENE_')
    or name.startswith('GbaBattleScene')
    or name.startswith('gba_battle_')
    or name.startswith('format_gba_battle_scene')
]
