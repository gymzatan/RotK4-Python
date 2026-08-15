"""GBA local-war contact / target-selection shells for Sangokushi IV.

This module contains the selected-unit movement follow-up, local target
selection, damage, status, fire, repair and battle-stratagem command logic:

- ``0x0802F754`` post-step immediate local-contact resolver.
- ``0x0802F690`` engineering-hazard trigger / apply / clear family.
- ``0x0802F5F8`` same-unit hazard troop-damage core.
- ``0x0802F544`` rare same-unit officer wound side-effect.
- ``0x0804D724`` local enemy-list builder.
- ``0x0802F7B4`` local target chooser / direct-or-weakest attack dispatcher.
- ``0x08028CF0`` battle attack apply family anchor.

Implemented command families include ordinary local attack, engineering
hazards, one-shot and cooperative attacks, assault, ranged/catapult attacks,
fire arrow, duel, taunt, defection, false report, friendly fire, confusion,
chain, fire clear, gate repair, fire stratagem and rockfall.  Weather and wind
change commands live in ``commands.py`` because they share the battle
environment surface.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
import math
from typing import Any, Mapping, Sequence

try:  # package layout
    from .localization import t
    from .rom_rng import rng
    from .battle_terrain import GBA_BATTLE_CELL_COUNT, GBA_BATTLE_WIDTH, GBA_BATTLE_HEIGHT, gba_battle_cell_index, gba_battle_hex_distance
    from .battle_route import gba_battle_route_valid_cell, gba_battle_project_neighbor, gba_battle_route_direction_order
except Exception:  # pragma: no cover - standalone uploaded-file layout
    from localization import t  # type: ignore
    from rom_rng import rng  # type: ignore
    from battle_terrain import GBA_BATTLE_CELL_COUNT, GBA_BATTLE_WIDTH, GBA_BATTLE_HEIGHT, gba_battle_cell_index, gba_battle_hex_distance  # type: ignore
    from battle_route import gba_battle_route_valid_cell, gba_battle_project_neighbor, gba_battle_route_direction_order  # type: ignore


# Confirmed local-contact anchors.
GBA_BATTLE_POST_STEP_CONTACT_ADDR = 0x0802F754
GBA_BATTLE_ENGINEERING_HAZARD_APPLY_ADDR = 0x0802F690
GBA_BATTLE_HAZARD_TROOP_DAMAGE_ADDR = 0x0802F5F8
GBA_BATTLE_HAZARD_WOUND_ADDR = 0x0802F544
GBA_BATTLE_RANDOM_UNWOUNDED_OFFICER_ADDR = 0x0802F41C
GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR = 0x0804D724
GBA_BATTLE_LOCAL_MOVE_CTX_ADDR = 0x0804D658
GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR = 0x0802F7B4
GBA_BATTLE_LOCAL_TARGET_CURSOR_CHOOSER_ADDR = 0x080BCC28
GBA_BATTLE_CURRENT_OFFICER_HUMAN_GATE_ADDR = 0x0805C5DC
GBA_BATTLE_LINKED_ROOT_DELEGATED_GETTER_ADDR = 0x0805BE20
GBA_BATTLE_ATTACK_APPLY_ADDR = 0x08028CF0
GBA_BATTLE_CONTACT_PRESENTER_ADDR = 0x0803BB48
GBA_BATTLE_RESULT_PRESENTER_ADDR = 0x080377D8
GBA_BATTLE_ATTACK_RESULT_POPUP_ADDR = 0x080375E4
GBA_BATTLE_COMBAT_POWER_CORE_ADDR = 0x080284DC
GBA_BATTLE_UNIT_OFFICER_COUNT_ADDR = 0x08040BC0
GBA_BATTLE_GROUP_STAT_COLLECTOR_ADDR = 0x0805B8EC
GBA_BATTLE_INFANTRY_CAPABILITY_COLLECTOR_ADDR = 0x0804DAC4
GBA_BATTLE_CAVALRY_CAPABILITY_COLLECTOR_ADDR = 0x0804DAF0
GBA_BATTLE_SIEGE_CAPABILITY_COLLECTOR_ADDR = 0x0804DB48
GBA_BATTLE_SIEGE_GLOBAL_GATE_ADDR = 0x0803EF78
GBA_BATTLE_CELL_POSITION_BASE_ADDR = 0x0802876C
GBA_BATTLE_MATCHUP_MODIFIER_ADDR = 0x08028820
GBA_BATTLE_POSITION_ADJUSTED_POWER_ADDR = 0x080288D4
GBA_BATTLE_DAMAGE_RANDOM_BLOCK_ADDR = 0x0802892C
GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR = 0x08028990
GBA_BATTLE_RATIO100_HELPER_ADDR = 0x08071278
GBA_BATTLE_RUNTIME_B12_GETTER_ADDR = 0x0805ACF8
GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR = 0x0805AD9C
GBA_BATTLE_RUNTIME_B16_GETTER_ADDR = 0x0805B044
GBA_BATTLE_RUNTIME_B16_SETTER_ADDR = 0x0805C194
GBA_BATTLE_COST_BYTE_ADD_ADDR = 0x0805B88C
GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR = 0x0805E788
GBA_BATTLE_ATTACK_CONFIRM_TEXT_ADDR = 0x081E368C
GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR = 0x081E3678
GBA_BATTLE_HAZARD_SELECTED_MSG_ID = 0x1F48
GBA_BATTLE_HAZARD_OTHER_MSG_ID = 0x1F49
GBA_BATTLE_LOCAL_ATTACK_STRENGTH_THRESHOLD = 0x05DC
GBA_BATTLE_LOCAL_TARGET_DIRECT_ATTACK_RETURN_THUMB = 0x0802F7E1
GBA_BATTLE_LOCAL_TARGET_MANUAL_ATTACK_RETURN_THUMB = 0x0802F8B1
GBA_BATTLE_LOCAL_TARGET_AUTO_ATTACK_RETURN_THUMB = 0x0802F99B
GBA_BATTLE_ATTACK_MODE_NORMAL = 1
GBA_BATTLE_ATTACK_MODE_ASSAULT = 2
GBA_BATTLE_ATTACK_MODE_REPEAT_INJURY = 3
# Enemy-target interaction menu entries promoted in v48.
GBA_BATTLE_ENEMY_MENU_BUILDER_ADDR = 0x0802C658
GBA_BATTLE_CONTACT_DISTANCE_ADDR = 0x0802CB60
GBA_BATTLE_RANGED_APPLY_ADDR = 0x0802A539
GBA_BATTLE_RANGED_DAMAGE_CORE_ADDR = 0x0802A06C
GBA_BATTLE_RANGED_SCORE_CORE_ADDR = 0x08029F04
GBA_BATTLE_RANGED_AVAILABILITY_ADDR = 0x0802C1E4
GBA_BATTLE_RANGED_PRESENTER_ADDR = 0x0803C3C8
GBA_BATTLE_RANGED_DAMAGE_POPUP_ADDR = 0x0802A4E0
GBA_BATTLE_RANGED_AFTER_HIT_TAIL_ADDR = 0x0802A2D0
GBA_BATTLE_AUTO_SHOOT_TARGET_PICKER_ADDR = 0x0802484C
GBA_BATTLE_AUTO_SHOOT_SCORE_CALLBACK_ADDR = 0x08023C54
GBA_BATTLE_RANGED_TARGET_PREPASS_ADDR = 0x0804E200
GBA_BATTLE_RANGED_CELL_BITSET_TEST_ADDR = 0x0803F560
GBA_BATTLE_CATAPULT_APPLY_ADDR = 0x0802B621
GBA_BATTLE_CATAPULT_DAMAGE_CORE_ADDR = 0x0802B4F8
GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR = 0x0802C560
GBA_BATTLE_CATAPULT_IMPACT_PRESENTER_ADDR = 0x0802B464
GBA_BATTLE_AUTO_CATAPULT_TARGET_PICKER_ADDR = 0x08024898
GBA_BATTLE_AUTO_CATAPULT_SCORE_CALLBACK_ADDR = 0x08023CC4
# Enemy-target menu index 1 / 一斉 cooperative assault (v49).
GBA_BATTLE_COOP_HELPER_LIST_ADDR = 0x08029784
GBA_BATTLE_COOP_APPLY_ADDR = 0x08029BD5
GBA_BATTLE_COOP_HELPER_DAMAGE_ADDR = 0x08029880
GBA_BATTLE_COOP_STAGING_PRESENTER_ADDR = 0x0803BC54
GBA_BATTLE_COOP_ANCHOR_PICKER_ADDR = 0x0803B89C
GBA_BATTLE_COOP_PHASED_ANCHOR_PRESENTER_ADDR = 0x0803BBB0
GBA_BATTLE_COOP_NUMERIC_PRESENTER_ADDR = 0x080375E4
GBA_BATTLE_COOP_AVAILABILITY_LEAD_THRESHOLD = 0x45
GBA_BATTLE_AUTO_CONTACT_TARGET_PICKER_ADDR = 0x080248E4
GBA_BATTLE_AUTO_CONTACT_TARGET_SCORE_CALLBACK_ADDR = 0x08023E34
GBA_BATTLE_SIGNED_QUOTIENT_HELPER_ADDR = 0x080CBB6C
GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR = 0x0805BEA8
# Enemy-target menu index 4 / 突撃 direct assault (v50).
GBA_BATTLE_ASSAULT_WRAPPER_ADDR = 0x0802975D
GBA_BATTLE_ASSAULT_APPLY_ADDR = 0x08029354
GBA_BATTLE_ASSAULT_AVAILABILITY_ADDR = 0x0802C028
GBA_BATTLE_ASSAULT_RARE_UNIT_WOUND_CHOOSER_ADDR = 0x08028DC8
GBA_BATTLE_ASSAULT_WOUND_SIDE_CHOOSER_ADDR = 0x080290C8
GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR = 0x080291E0
GBA_BATTLE_ASSAULT_FOLLOWUP_CHANCE_ADDR = 0x08028F08
GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR = 0x08028FF0
GBA_BATTLE_RELATION_DIRECTION_ADDR = 0x0803F828
GBA_BATTLE_ASSAULT_WOUND_TEXT_TABLE_ADDR = 0x081E356C
GBA_BATTLE_AUTO_ASSAULT_TARGET_PICKER_ADDR = 0x08024934
GBA_BATTLE_AUTO_ASSAULT_SCORE_CALLBACK_ADDR = 0x08023D2C
GBA_BATTLE_AUTO_ASSAULT_WRAPPER_ADDR = 0x080267EC
# Enemy-target menu index 3 / 火矢 incendiary family (v51).
GBA_BATTLE_FIRE_ARROW_MENU_INDEX = 3
GBA_BATTLE_FIRE_ARROW_OUT_FLAG_OFFSET = 0x06
GBA_BATTLE_FIRE_ARROW_APPLY_ADDR = 0x0802A8F1
GBA_BATTLE_FIRE_ARROW_SUCCESS_TAIL_ADDR = 0x0802A764
GBA_BATTLE_FIRE_ARROW_SET_FIRE_TAIL_ADDR = 0x0802A674
GBA_BATTLE_FIRE_ARROW_UNIT_SCORE_ADDR = 0x0802A60C
GBA_BATTLE_FIRE_ARROW_MARKER_SPREAD_ADDR = 0x0802A6D0
GBA_BATTLE_FIRE_ARROW_MARKER_ADJACENCY_ADDR = 0x0803E518
GBA_BATTLE_FIRE_ARROW_MARKER_SETTER_ADDR = 0x0803E5D0
GBA_BATTLE_FIRE_ARROW_SPECIAL_MAP_GATE_ADDR = 0x0803EF78
GBA_BATTLE_FIRE_BIT_SETTER_ADDR = 0x0803E968
GBA_BATTLE_FIRE_ARROW_CAPABILITY_GETTER_ADDR = 0x0805B820
GBA_BATTLE_FIRE_ARROW_WEATHER_WORK_OFFSET = 0x0D
GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS = (3, 4)
GBA_BATTLE_U16_ISQRT_ADDR = 0x08070FB0
GBA_BATTLE_U16_MULDIV_ADDR = 0x0807104C
# Top-level battle command descriptor table and v58 outside-menu commands.
GBA_BATTLE_TOP_COMMAND_DESCRIPTOR_TABLE_ADDR = 0x081E373E
GBA_BATTLE_TOP_COMMAND_PTR_TABLE_ADDR = 0x081E3754
GBA_BATTLE_FIRE_CLEAR_DISPATCH_ADDR = 0x080311A5
GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR = 0x080311A4
GBA_BATTLE_FIRE_CLEAR_APPLY_ADDR = 0x0803116C
GBA_BATTLE_FIRE_CLEAR_LEADERSHIP_GETTER_ADDR = 0x0805B670
GBA_BATTLE_FIRE_CLEAR_RANDOM_GATE_ADDR = 0x08071468
GBA_BATTLE_FIRE_CLEAR_REFRESH_ADDR = 0x08035E90
GBA_BATTLE_GATE_REPAIR_DISPATCH_ADDR = 0x080323C5
GBA_BATTLE_GATE_REPAIR_WRAPPER_ADDR = 0x080323C4
GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR = 0x08032334
GBA_BATTLE_GATE_REPAIR_PRESENTER_ADDR = 0x0803241C
GBA_BATTLE_GATE_REPAIR_SUCCESS_BEGIN_ADDR = 0x0803247E
GBA_BATTLE_GATE_REPAIR_CONFIRM_TEXT_ADDR = 0x081E36DC
GBA_BATTLE_GATE_REPAIR_FAIL_MSG_ADDR = 0x081E3704
GBA_BATTLE_GATE_STATE_GETTER_ADDR = 0x0803EEA8
GBA_BATTLE_GATE_STATE_SETTER_ADDR = 0x0803EEC4
GBA_BATTLE_GATE_STATE_ADD_ADDR = 0x0803EF30
GBA_BATTLE_GATE_STATE_CAP_TABLE_ADDR = 0x081E3938
GBA_BATTLE_GATE_COORD_FIND_ADDR = 0x0802D350
GBA_BATTLE_GATE_COORD_CALLBACK_ADDR = 0x0802D31D
GBA_BATTLE_GATE_STATE_DISPLAY_WRITE_ADDR = 0x08037330
GBA_BATTLE_GATE_CELL_ASSAULT_ADDR = 0x0802BF6C
GBA_BATTLE_GATE_ASSAULT_PREDICATE_ADDR = 0x0802BDB4
GBA_BATTLE_GATE_ASSAULT_APPLY_ADDR = 0x0802BB14
GBA_BATTLE_GATE_OPEN_VISUAL_ADDR = 0x0802B8C4
GBA_BATTLE_GATE_OPEN_SIDE3_TAIL_ADDR = 0x0802B800
GBA_BATTLE_GATE_OPEN_SIDE0_TAIL_ADDR = 0x0802B858
GBA_BATTLE_GATE_OPEN_MESSAGE_ADDR = 0x080B156C
GBA_BATTLE_GATE_DIRECTION_FLAG_ADDR = 0x0803F050
GBA_BATTLE_GATE_SPECIAL_MAP_PREDICATE_ADDR = 0x0803EFBC
GBA_BATTLE_GATE_SIDE_REJECT_ADDR = 0x0805BD6C
GBA_BATTLE_GATE_DAMAGE_SUBTRACT_ADDR = 0x0803EEF8
GBA_BATTLE_REPAIR_CAPABILITY_COLLECTOR_ADDR = 0x0804DE44
GBA_BATTLE_REPAIR_CAPABILITY_IDX = 12
GBA_BATTLE_REPAIR_CAPABILITY_BIT = 24
# Top-level battle command index 6 / 罵声 morale-taunt family (v59).
GBA_BATTLE_TAUNT_DISPATCH_ADDR = 0x08032A95
GBA_BATTLE_TAUNT_WRAPPER_ADDR = 0x08032A94
GBA_BATTLE_TAUNT_TARGET_LIST_ADDR = 0x08032A08
GBA_BATTLE_TAUNT_TARGET_LIST_BUILDER_ADDR = 0x08032924
GBA_BATTLE_TAUNT_TARGET_PICKER_ADDR = 0x08032924
GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR = 0x080328EC
GBA_BATTLE_TAUNT_APPLY_TAIL_ADDR = 0x08032A54
GBA_BATTLE_TAUNT_MORALE_APPLY_ADDR = 0x08032588
GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR = 0x0804DE70
GBA_BATTLE_TAUNT_CAPABILITY_IDX = 13
GBA_BATTLE_TAUNT_CAPABILITY_BIT = 25
GBA_BATTLE_TAUNT_AUTO_PICKER_ADDR = 0x0802528C
GBA_BATTLE_TAUNT_AUTO_SCORE_CALLBACK_ADDR = 0x080247B8
GBA_BATTLE_TAUNT_SHARED_PREFILTER_ADDR = 0x08024F50
GBA_BATTLE_TAUNT_MORALE_DOWN_MSG_ADDR = 0x080DB418
GBA_BATTLE_TAUNT_REVERSE_MORALE_UP_MSG_ADDR = 0x080DB438
GBA_BATTLE_TAUNT_HANDLER_ADDR = GBA_BATTLE_TAUNT_WRAPPER_ADDR
GBA_BATTLE_TAUNT_APPLY_WRAPPER_ADDR = GBA_BATTLE_TAUNT_APPLY_TAIL_ADDR
GBA_BATTLE_TAUNT_APPLY_ADDR = GBA_BATTLE_TAUNT_MORALE_APPLY_ADDR
GBA_BATTLE_TAUNT_MORALE_DOWN_MSG_PTR = GBA_BATTLE_TAUNT_MORALE_DOWN_MSG_ADDR
GBA_BATTLE_TAUNT_REVERSE_MORALE_UP_MSG_PTR = GBA_BATTLE_TAUNT_REVERSE_MORALE_UP_MSG_ADDR
# Top-level battle command index 4 / 寝返 defection family.
GBA_BATTLE_DEFECTION_DISPATCH_ADDR = 0x08032239
GBA_BATTLE_DEFECTION_WRAPPER_ADDR = 0x08032238
GBA_BATTLE_DEFECTION_TARGET_LIST_ADDR = 0x080321F8
GBA_BATTLE_DEFECTION_TARGET_LIST_BUILDER_ADDR = 0x080320EC
GBA_BATTLE_DEFECTION_APPLY_TAIL_ADDR = 0x080322D6
GBA_BATTLE_DEFECTION_MEMBER_CHOOSER_ADDR = 0x08031D80
GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR = 0x08031F3C
GBA_BATTLE_DEFECTION_REJECT_MESSAGE_ADDR = 0x08032064
GBA_BATTLE_DEFECTION_SCORE_CALLBACK_ADDR = 0x08024264
GBA_BATTLE_DEFECTION_RESOLVE_ADDR = 0x08031CA8
GBA_BATTLE_DEFECTION_SUCCESS_TAIL_ADDR = 0x08031B1C
GBA_BATTLE_DEFECTION_SUCCESS_TEXT_ADDR = 0x081E3694
GBA_BATTLE_DEFECTION_PROMPT_TEXT_ADDR = 0x081E36BC
GBA_BATTLE_DEFECTION_MOLE_FLAG = 0x0008
GBA_BATTLE_DEFECTION_BROKEN_FLAG = 0x0100
GBA_BATTLE_DEFECTION_MOLE_OWNER_SETTER_ADDR = 0x08007144
GBA_BATTLE_DEFECTION_RUNTIME_B_FLAG_CLEAR_ADDR = 0x08007B58
GBA_BATTLE_DEFECTION_RUNTIME_B_MASKED_SETTER_ADDR = 0x08007D24
# Battle stratagem unit-target slot 2 / 同士討ち friendly-fire family (v56).
GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR = 0x080538C0
GBA_BATTLE_FRIENDLY_FIRE_SHOW_OVERLAY_ADDR = 0x080531FC
GBA_BATTLE_FRIENDLY_FIRE_HIDE_OVERLAY_ADDR = 0x08053210
GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR = 0x0805342C
GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR = 0x08053454
GBA_BATTLE_FRIENDLY_FIRE_CHANCE_CORE_ADDR = 0x080534B0
GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR = 0x08053610
GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR = 0x0804D5A8
GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_COLLECTOR_ADDR = 0x0804DBA0
GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_BIT = 18
GBA_BATTLE_FRIENDLY_FIRE_STANCE_ADDR = 0x0803D03C
GBA_BATTLE_RUNTIME_B15_SUBTRACT_ADDR = 0x0805AFA8
GBA_BATTLE_STRATAGEM_ALREADY_MSG_ADDR = 0x080E18B8
GBA_BATTLE_FRIENDLY_FIRE_AUTO_PICKER_ADDR = 0x08025028
GBA_BATTLE_FRIENDLY_FIRE_AUTO_SCORE_CALLBACK_ADDR = 0x080246A0
GBA_BATTLE_SHARED_AUTO_TRICK_SCORE_CORE_ADDR = 0x08024550
GBA_BATTLE_SHARED_AUTO_ENEMY_TRICK_PREFILTER_ADDR = 0x08024F50
# Battle stratagem unit-target slot 5 / 混乱 persistent-status family (v57).
GBA_BATTLE_CONFUSION_HANDLER_ADDR = 0x08053170
GBA_BATTLE_CONFUSION_SHOW_OVERLAY_ADDR = 0x08052D40
GBA_BATTLE_CONFUSION_HIDE_OVERLAY_ADDR = 0x08052D54
GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR = 0x08052D68
GBA_BATTLE_CONFUSION_CHANCE_CORE_ADDR = 0x08052EF4
GBA_BATTLE_CONFUSION_APPLY_ADDR = 0x08053094
GBA_BATTLE_CONFUSION_CAPABILITY_COLLECTOR_ADDR = 0x0804DDC0
GBA_BATTLE_CONFUSION_CAPABILITY_IDX = 8
GBA_BATTLE_CONFUSION_CAPABILITY_BIT = 21
GBA_BATTLE_CONFUSION_STATUS_SETTER_ADDR = 0x0805C21C
GBA_BATTLE_CONFUSION_STATUS_BIT = 0x0800
GBA_BATTLE_CONFUSION_RECOVERY_MSG_ID = 0x1F51
GBA_BATTLE_CONFUSION_AUTO_PICKER_ADDR = 0x080250C4
GBA_BATTLE_CONFUSION_AUTO_SCORE_CALLBACK_ADDR = 0x080245E0
# Battle stratagem unit-target slot 6 / 連環 persistent-status family (v57).
GBA_BATTLE_CHAIN_HANDLER_ADDR = 0x08055C30
GBA_BATTLE_CHAIN_APPLY_ADDR = 0x08055B3C
GBA_BATTLE_CHAIN_SHOW_OVERLAY_ADDR = 0x08055864
GBA_BATTLE_CHAIN_HIDE_OVERLAY_ADDR = 0x08055878
GBA_BATTLE_CHAIN_TARGET_GATE_ADDR = 0x0805588C
GBA_BATTLE_CHAIN_CHANCE_CORE_ADDR = 0x080559AC
GBA_BATTLE_CHAIN_SUCCESS_APPLY_ADDR = 0x08055AC0
GBA_BATTLE_CHAIN_CAPABILITY_COLLECTOR_ADDR = 0x0804DDEC
GBA_BATTLE_CHAIN_CAPABILITY_IDX = 9
GBA_BATTLE_CHAIN_CAPABILITY_BIT = 22
GBA_BATTLE_CHAIN_ROOT_STATUS_SETTER_ADDR = 0x0805C2CC
GBA_BATTLE_CHAIN_PROPAGATED_STATUS_SETTER_ADDR = 0x0805C37C
GBA_BATTLE_CHAIN_ROOT_STATUS_BIT = 0x1000
GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT = 0x2000
GBA_BATTLE_CHAIN_PROPAGATED_MAINTENANCE_ADDR = 0x08034178
GBA_BATTLE_CHAIN_RECOVERY_MSG_ID = 0x1F55
GBA_BATTLE_CHAIN_AUTO_PICKER_ADDR = 0x08025160
GBA_BATTLE_CHAIN_AUTO_SCORE_CALLBACK_ADDR = 0x08024640
# Shared per-round persistent-status decay runner (混乱 / 連環).
GBA_BATTLE_STATUS_DECAY_RUNNER_ADDR = 0x08034270
GBA_BATTLE_STATUS_RECOVERY_CHANCE_ADDR = 0x08034028
GBA_BATTLE_CONFUSION_DECAY_ADDR = 0x080340C4
GBA_BATTLE_CHAIN_DECAY_ADDR = 0x080341F4
GBA_BATTLE_CHAIN_PROPAGATED_SCAN_ADDR = 0x08034120
# Battle stratagem unit-target slot 8 / 虚報 misinformation family (v59).
GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR = 0x08056BE4
GBA_BATTLE_FALSE_REPORT_SHOW_OVERLAY_ADDR = 0x08056BA4
GBA_BATTLE_FALSE_REPORT_HIDE_OVERLAY_ADDR = 0x08056BC4
GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR = 0x080564B0
GBA_BATTLE_FALSE_REPORT_APPLY_ADDR = 0x08056858
GBA_BATTLE_FALSE_REPORT_CAPABILITY_GATE_ADDR = 0x08056388
GBA_BATTLE_FALSE_REPORT_CAPABILITY_COLLECTOR_ADDR = 0x0804DE9C
GBA_BATTLE_FALSE_REPORT_CAPABILITY_IDX = 14
GBA_BATTLE_FALSE_REPORT_CAPABILITY_BIT = 26
GBA_BATTLE_FALSE_REPORT_BRANCH_A_ADDR = 0x080565DC
GBA_BATTLE_FALSE_REPORT_BRANCH_B_ADDR = 0x080566DC
GBA_BATTLE_FALSE_REPORT_SUCCESS_BRANCH_A_PERCENT = 10
GBA_BATTLE_FALSE_REPORT_TARGET_UNIT_GATE_ADDR = 0x0805CB4C
GBA_BATTLE_FALSE_REPORT_STATUS_BIT = 0x4000
GBA_BATTLE_FALSE_REPORT_AUTO_PICKER_ADDR = 0x080251FC
GBA_BATTLE_FALSE_REPORT_AUTO_SCORE_CALLBACK_ADDR = 0x08024728
# Battle stratagem menu slot 0 / 火計 top-level map-target family (v53).
GBA_BATTLE_STRATAGEM_AVAILABILITY_TABLE_BUILDER_ADDR = 0x08056C84
GBA_BATTLE_STRATAGEM_MENU_RUNNER_ADDR = 0x08056E5C
GBA_BATTLE_STRATAGEM_COMMAND_ID_TABLE_ADDR = 0x081E4A14
GBA_BATTLE_STRATAGEM_HANDLER_TABLE_ADDR = 0x081E4A28
GBA_BATTLE_FIRE_STRATAGEM_HANDLER_ADDR = 0x08055084
GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR = 0x08054B10
GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR = 0x08054CFC
GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR = 0x08054D7C
GBA_BATTLE_FIRE_STRATAGEM_APPLY_ADDR = 0x08054F10
GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE_ADDR = 0x081E3AE2
GBA_BATTLE_FIRE_STRATAGEM_PROMPT_TEXT_ADDR = 0x081E4968
GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR = 0x0200FD88
GBA_BATTLE_FIRE_STRATAGEM_SUCCESS_MSG_ID = 0x1F4A
GBA_BATTLE_FIRE_STRATAGEM_FAIL_MSG_ID = 0x1F4B
GBA_BATTLE_FIRE_STRATAGEM_CAPABILITY_BIT = 16
GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE: tuple[int, ...] = (0, 8, 10, 6, 5, 3, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0)
# Battle stratagem / 落石 top-level map-target family (v54).
GBA_BATTLE_ROCKFALL_PROMPT_WRAPPER_ADDR = 0x08054A48
GBA_BATTLE_ROCKFALL_AVAILABILITY_HELPER_ADDR = 0x08053E04
GBA_BATTLE_ROCKFALL_PROMPT_MARKER_BUILDER_ADDR = 0x08053954
GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR = GBA_BATTLE_ROCKFALL_AVAILABILITY_HELPER_ADDR
GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR = 0x08053B04
GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR = 0x08053D1C
GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR = 0x08054A1C
GBA_BATTLE_ROCKFALL_DIR_SCRATCH_ADDR = 0x0200FD90
GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR = 0x0803F93C
GBA_BATTLE_ROCKFALL_APPLY_DISPATCHER_ADDR = 0x080549A0
GBA_BATTLE_ROCKFALL_PREAPPLY_MEMBER_PENALTY_ADDR = 0x08054948
GBA_BATTLE_ROCKFALL_BRANCH1_WRAPPER_ADDR = 0x080544E0
GBA_BATTLE_ROCKFALL_ADJACENT_CHAIN_APPLY_ADDR = 0x08054278
GBA_BATTLE_ROCKFALL_BRANCH2_WRAPPER_ADDR = 0x08054920
GBA_BATTLE_ROCKFALL_CONTINUATION_APPLY_ADDR = 0x080546C0
GBA_BATTLE_ROCKFALL_DOWNHILL_DIR_BUILDER_ADDR = 0x0804DEC8
GBA_BATTLE_ROCKFALL_TARGET_DISPLACEMENT_ADDR = 0x0805412C
GBA_BATTLE_ROCKFALL_INIT_ENTRY_TWEEN_ADDR = 0x080BB540
GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR = 0x08053E98
GBA_BATTLE_ROCKFALL_PROMPT_TEXT_ADDR = 0x081E4958
GBA_BATTLE_ROCKFALL_WOUND_MSG_TABLE_ADDR = 0x081E4950
GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR = 0x0803F000
GBA_BATTLE_UNIT_TAG_GETTER_ADDR = 0x0805C470
GBA_BATTLE_UNIT_HEIGHT_METRIC_GETTER_ADDR = 0x0805C4A4
GBA_BATTLE_TERRAIN_HI_GETTER_ADDR = 0x0803EDA0
GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR = 0x0803E028
GBA_BATTLE_ROCKFALL_BRANCH2_PROJECT_ADDR = 0x0803F7B8
GBA_BATTLE_ROCKFALL_BRANCH1_PROJECT_ADDR = 0x0803F7F0
GBA_BATTLE_ROCKFALL_ROLLING_TERRAIN: tuple[int, ...] = (0x0C, 0x0D, 0x0F)
GBA_BATTLE_ROCKFALL_DOWNHILL_TERRAIN_MIN = 1
GBA_BATTLE_ROCKFALL_DOWNHILL_TERRAIN_MAX = 7
GBA_BATTLE_ROCKFALL_BASE_FACTOR = 0x0F
GBA_BATTLE_ROCKFALL_TAG15_EXTRA_FACTOR = 5
GBA_BATTLE_ROCKFALL_BASE_DAMAGE = 100
GBA_BATTLE_ROCKFALL_PREAPPLY_B17_SUBTRACT = 0x32
# Enemy-target menu index 5 / 一騎討ち duel family (v52).
GBA_BATTLE_DUEL_HANDLER_ADDR = 0x0802B3B9
GBA_BATTLE_DUEL_DIRECT_APPLY_ADDR = 0x0802B3B8
GBA_BATTLE_DUEL_AVAILABILITY_ADDR = 0x0802C500
GBA_BATTLE_DUEL_CHALLENGE_WRAPPER_ADDR = 0x0802AFBC
GBA_BATTLE_DUEL_PROMPT_TABLE_ADDR = 0x081E3594
GBA_BATTLE_DUEL_CHALLENGE_TEXT_ADDR = 0x081E35AB
GBA_BATTLE_DUEL_TARGET_ROOT_PICKER_ADDR = 0x08024984
GBA_BATTLE_DUEL_TARGET_SCORER_ADDR = 0x08023EC4
GBA_BATTLE_DUEL_SCORE_HELPER_ADDR = 0x0802AA98
GBA_BATTLE_DUEL_AUTO_CONSUME_WRAPPER_ADDR = 0x08026A84
GBA_BATTLE_DUEL_RESOLVER_ADDR = 0x08046C14
GBA_BATTLE_DUEL_RESOLVER_VARIANT_ADDR = 0x08046C5C
GBA_BATTLE_DUEL_RESOLVER_INIT_ADDR = 0x08046AD8
GBA_BATTLE_DUEL_RESULT_TAIL_ADDR = 0x08046080
GBA_BATTLE_DUEL_WAIT_APPLY_ADDR = 0x08046034
GBA_BATTLE_DUEL_STATUS_APPLY_ADDR = 0x0805AFEC
GBA_BATTLE_DUEL_COST_ADD_ADDR = 0x08007F54
GBA_BATTLE_DUEL_NATIVE_COST_DELTA = 5
GBA_BATTLE_DUEL_DRAW_STATUS_CODE = 3
GBA_BATTLE_DUEL_WIN_STATUS_CODE = 8
GBA_BATTLE_DUEL_ROUND_COUNT = 5
GBA_BATTLE_DUEL_POWER_CAP = 220
GBA_BATTLE_DUEL_DIST2_MAX = 0x3D
GBA_BATTLE_DUEL_AUTO_MAX_TROOPS_GATE = 0x1D4C
GBA_BATTLE_DUEL_SCORE_MIN = 0x1194
GBA_BATTLE_DUEL_SCORE_HIGH_RATIO_MIN = 0x0FA0
GBA_BATTLE_DUEL_SCORE_LOW_RATIO_MAX = 0x16A8
GBA_BATTLE_DUEL_SCORE_MAX = 0x1964
GBA_BATTLE_DUEL_PRIVATE_STRUCT_SIZE = 0x18
GBA_BATTLE_DUEL_PRIVATE_STRUCT_FIELDS = (
    (0x00, 2, 'officer_id'),
    (0x02, 2, 'power'),
    (0x04, 2, 'initial_hp'),
    (0x06, 2, 'current_hp'),
    (0x08, 2, 'troops_low'),
    (0x0A, 1, 'battle_side'),
    (0x0B, 1, 'terrain_tag'),
    (0x0C, 2, 'relation'),
    (0x0E, 2, 'terrain_mix'),
    (0x10, 2, 'mode_or_status'),
    (0x12, 2, 'wait_source_hp'),
    (0x14, 2, 'score_band_min'),
    (0x16, 2, 'score_band_max'),
)
GBA_BATTLE_UNIT_TYPE_INFANTRY = 0
GBA_BATTLE_UNIT_TYPE_CAVALRY = 1
GBA_BATTLE_UNIT_TYPE_XBOW = 2
GBA_BATTLE_UNIT_TYPE_STRONG_XBOW = 3
GBA_BATTLE_UNIT_TYPE_AUTO_XBOW = 4
GBA_BATTLE_UNIT_TYPE_RAM = 5
GBA_BATTLE_UNIT_TYPE_CATAPULT = 6
GBA_BATTLE_RANGED_UNIT_TYPES = (GBA_BATTLE_UNIT_TYPE_XBOW, GBA_BATTLE_UNIT_TYPE_STRONG_XBOW, GBA_BATTLE_UNIT_TYPE_AUTO_XBOW)
GBA_BATTLE_CELL_POSITION_BASE_TABLE: tuple[int, ...] = (
    0xFF, 6, 5, 9, 11, 13, 6, 5, 4, 6, 6, 6, 0xFF, 0xFF, 0xFF, 5,
)


@dataclass(frozen=True)
class GbaBattleLocalTarget:
    officer_id: int
    name: str
    x: int
    y: int
    side: int
    strength: int
    runtime_b12_troops: int
    distance: int
    candidate_index: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaBattleAttackRecord:
    ok: bool
    selected_officer_id: int
    selected_name: str
    target_officer_id: int = -1
    target_name: str = ''
    target_x: int = -1
    target_y: int = -1
    candidate_count: int = 0
    chosen_by: str = ''
    mode: int = 0
    selected_strength: int = 0
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    damage: dict[str, Any] = field(default_factory=dict)
    target_troops_before: int = 0
    target_troops_after: int = 0
    target_loss: int = 0
    actor_troops_before: int = 0
    actor_troops_after: int = 0
    actor_loss: int = 0
    actor_cost_delta: int = 0
    target_defeated: bool = False
    actor_defeated: bool = False
    local_enemy_list_addr: int = GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR
    move_ctx_addr: int = GBA_BATTLE_LOCAL_MOVE_CTX_ADDR
    target_chooser_addr: int = GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR
    attack_apply_addr: int = GBA_BATTLE_ATTACK_APPLY_ADDR
    contact_presenter_addr: int = GBA_BATTLE_CONTACT_PRESENTER_ADDR
    mutual_damage_resolver_addr: int = GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR
    result_presenter_addr: int = GBA_BATTLE_RESULT_PRESENTER_ADDR
    attack_confirm_text_addr: int = GBA_BATTLE_ATTACK_CONFIRM_TEXT_ADDR
    target_prompt_text_addr: int = GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR
    native_attack_animation_presenter_pending: bool = False
    native_defeat_apply_presenter_pending: bool = False
    native_non_normal_attack_families_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['damage'] = dict(self.damage)
        return data


@dataclass(frozen=True)
class GbaBattleMutualDamageRecord:
    ok: bool
    actor_officer_id: int
    actor_name: str
    target_officer_id: int
    target_name: str
    mode: int
    actor_power_raw: int
    target_power_raw: int
    actor_side_power: int
    target_side_power: int
    target_ratio: int
    actor_ratio: int
    sq_target: int
    sq_actor: int
    sq_sum: int
    actor_troops_before: int
    target_troops_before: int
    actor_block: int
    target_block: int
    target_loss: int
    actor_loss: int
    target_troops_after: int
    actor_troops_after: int
    target_random_block: int
    actor_random_block: int
    target_extra_roll: int
    actor_extra_roll: int
    target_half_siege_guard: bool = False
    combat_power_core_addr: int = GBA_BATTLE_COMBAT_POWER_CORE_ADDR
    cell_position_base_addr: int = GBA_BATTLE_CELL_POSITION_BASE_ADDR
    matchup_modifier_addr: int = GBA_BATTLE_MATCHUP_MODIFIER_ADDR
    position_adjusted_power_addr: int = GBA_BATTLE_POSITION_ADJUSTED_POWER_ADDR
    random_block_addr: int = GBA_BATTLE_DAMAGE_RANDOM_BLOCK_ADDR
    mutual_damage_resolver_addr: int = GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR
    runtime_b12_getter_addr: int = GBA_BATTLE_RUNTIME_B12_GETTER_ADDR
    runtime_b12_subtract_addr: int = GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR
    modeled_source_terms: dict[str, Any] = field(default_factory=dict)
    native_group_term_source_pending: bool = False
    native_capability_collectors_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['modeled_source_terms'] = dict(self.modeled_source_terms)
        return data


@dataclass(frozen=True)
class GbaBattleRangedRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_officer_id: int = -1
    target_name: str = ''
    target_x: int = -1
    target_y: int = -1
    relation: int = 0
    terrain_mix: int = 0
    actor_unit_type: int = -1
    target_tag: int = 0
    damage: int = 0
    damage_core: int = 0
    target_troops_before: int = 0
    target_troops_after: int = 0
    target_loss: int = 0
    target_defeated: bool = False
    actor_cost_delta: int = 0
    selected_by: str = ''
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    score_detail: dict[str, Any] = field(default_factory=dict)
    damage_detail: dict[str, Any] = field(default_factory=dict)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    apply_addr: int = 0
    damage_core_addr: int = 0
    score_core_addr: int = GBA_BATTLE_RANGED_SCORE_CORE_ADDR
    availability_addr: int = 0
    runtime_b12_subtract_addr: int = GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR
    runtime_b16_setter_addr: int = GBA_BATTLE_RUNTIME_B16_SETTER_ADDR
    cost_byte_add_addr: int = GBA_BATTLE_COST_BYTE_ADD_ADDR
    defeat_apply_tail_addr: int = GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR
    native_presenter_animation_pending: bool = False
    native_after_hit_tail_pending: bool = False
    native_defeat_apply_presenter_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['score_detail'] = dict(self.score_detail)
        data['damage_detail'] = dict(self.damage_detail)
        data['availability_detail'] = dict(self.availability_detail)
        return data


@dataclass(frozen=True)
class GbaBattleCooperativeRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_officer_id: int = -1
    target_name: str = ''
    target_x: int = -1
    target_y: int = -1
    helper_count: int = 0
    helper_ids: tuple[int, ...] = field(default_factory=tuple)
    total_helper_strength: int = 0
    target_troops_before: int = 0
    target_troops_after: int = 0
    target_loss: int = 0
    target_defeated: bool = False
    selected_by: str = ''
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    helper_first_pass: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    helper_damage_records: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    apply_addr: int = GBA_BATTLE_COOP_APPLY_ADDR
    helper_damage_addr: int = GBA_BATTLE_COOP_HELPER_DAMAGE_ADDR
    helper_list_addr: int = GBA_BATTLE_COOP_HELPER_LIST_ADDR
    staging_presenter_addr: int = GBA_BATTLE_COOP_STAGING_PRESENTER_ADDR
    anchor_picker_addr: int = GBA_BATTLE_COOP_ANCHOR_PICKER_ADDR
    numeric_presenter_addr: int = GBA_BATTLE_COOP_NUMERIC_PRESENTER_ADDR
    runtime_b12_subtract_addr: int = GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR
    cost_byte_add_addr: int = GBA_BATTLE_COST_BYTE_ADD_ADDR
    defeat_apply_tail_addr: int = GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR
    native_staging_presenter_pending: bool = False
    native_defeat_apply_presenter_pending: bool = False
    native_command_menu_prompt_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['helper_first_pass'] = tuple(dict(v) for v in self.helper_first_pass)
        data['helper_damage_records'] = tuple(dict(v) for v in self.helper_damage_records)
        data['availability_detail'] = dict(self.availability_detail)
        return data


@dataclass(frozen=True)
class GbaBattleAssaultRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_officer_id: int = -1
    target_name: str = ''
    target_x: int = -1
    target_y: int = -1
    relation: int = 0
    terrain_mix: int = 0
    actor_unit_type: int = -1
    target_unit_type: int = -1
    target_troops_before: int = 0
    target_troops_after: int = 0
    target_loss: int = 0
    actor_troops_before: int = 0
    actor_troops_after: int = 0
    actor_loss: int = 0
    actor_cost_delta: int = 0
    target_defeated: bool = False
    actor_defeated: bool = False
    selected_by: str = ''
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    damage_detail: dict[str, Any] = field(default_factory=dict)
    wound_detail: dict[str, Any] = field(default_factory=dict)
    followup_detail: dict[str, Any] = field(default_factory=dict)
    repeat_count_modeled: int = 1
    wrapper_addr: int = GBA_BATTLE_ASSAULT_WRAPPER_ADDR
    apply_addr: int = GBA_BATTLE_ASSAULT_APPLY_ADDR
    availability_addr: int = GBA_BATTLE_ASSAULT_AVAILABILITY_ADDR
    mutual_damage_resolver_addr: int = GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR
    rare_unit_wound_chooser_addr: int = GBA_BATTLE_ASSAULT_RARE_UNIT_WOUND_CHOOSER_ADDR
    wound_side_chooser_addr: int = GBA_BATTLE_ASSAULT_WOUND_SIDE_CHOOSER_ADDR
    wound_apply_addr: int = GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR
    followup_chance_addr: int = GBA_BATTLE_ASSAULT_FOLLOWUP_CHANCE_ADDR
    followup_placement_addr: int = GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR
    cost_byte_add_addr: int = GBA_BATTLE_COST_BYTE_ADD_ADDR
    native_repeat_count_pending: bool = False
    native_followup_move_apply_pending: bool = False
    native_staged_presenter_pending: bool = False
    native_defeat_apply_presenter_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['availability_detail'] = dict(self.availability_detail)
        data['damage_detail'] = dict(self.damage_detail)
        data['wound_detail'] = dict(self.wound_detail)
        data['followup_detail'] = dict(self.followup_detail)
        return data


@dataclass(frozen=True)
class GbaBattleFireArrowRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_officer_id: int = -1
    target_name: str = ''
    target_x: int = -1
    target_y: int = -1
    fire_x: int = -1
    fire_y: int = -1
    relation: int = 0
    actor_capability_byte: int = 0
    actor_runtime_b18_before: int = 0
    actor_runtime_b18_after: int = 0
    runtime_b18_consumed: bool = False
    weather: int = 0
    naval: bool = False
    fire_before: bool = False
    fire_after: bool = False
    damage_core: int = 0
    damage: int = 0
    target_troops_before: int = 0
    target_troops_after: int = 0
    target_loss: int = 0
    target_defeated: bool = False
    chance: int = 0
    chance_roll: int = -1
    success: bool = False
    actor_cost_delta: int = 0
    fire_cells_written: tuple[tuple[int, int], ...] = field(default_factory=tuple)
    action_end_detail: dict[str, Any] = field(default_factory=dict)
    selected_by: str = ''
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    apply_addr: int = GBA_BATTLE_FIRE_ARROW_APPLY_ADDR
    success_tail_addr: int = GBA_BATTLE_FIRE_ARROW_SUCCESS_TAIL_ADDR
    set_fire_tail_addr: int = GBA_BATTLE_FIRE_ARROW_SET_FIRE_TAIL_ADDR
    fire_bit_setter_addr: int = GBA_BATTLE_FIRE_BIT_SETTER_ADDR
    menu_index: int = GBA_BATTLE_FIRE_ARROW_MENU_INDEX
    out_flag_offset: int = GBA_BATTLE_FIRE_ARROW_OUT_FLAG_OFFSET
    capability_getter_addr: int = GBA_BATTLE_FIRE_ARROW_CAPABILITY_GETTER_ADDR
    weather_work_offset: int = GBA_BATTLE_FIRE_ARROW_WEATHER_WORK_OFFSET
    native_adjacent_cell_selector_pending: bool = False
    native_fire_arrow_presenter_pending: bool = False
    native_success_probability_pending: bool = False
    native_action_cost_tail_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['availability_detail'] = dict(self.availability_detail)
        data['action_end_detail'] = dict(self.action_end_detail)
        return data


@dataclass(frozen=True)
class GbaBattleFireStratagemRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_x: int = -1
    target_y: int = -1
    target_officer_id: int = -1
    target_name: str = ''
    dir_code: int = 0
    terrain_lo: int = 0
    chance: int = 0
    chance_roll: int = -1
    success: bool = False
    fire_before: bool = False
    fire_after: bool = False
    actor_cost_delta: int = 0
    actor_b15_before: int = 0
    actor_b15_after: int = 0
    selected_by: str = ''
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    chance_detail: dict[str, Any] = field(default_factory=dict)
    fire_set_result: dict[str, Any] = field(default_factory=dict)
    handler_addr: int = GBA_BATTLE_FIRE_STRATAGEM_HANDLER_ADDR
    availability_addr: int = GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR
    click_predicate_addr: int = GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR
    chance_core_addr: int = GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR
    apply_addr: int = GBA_BATTLE_FIRE_STRATAGEM_APPLY_ADDR
    fire_bit_setter_addr: int = GBA_BATTLE_FIRE_BIT_SETTER_ADDR
    fire_base_table_addr: int = GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE_ADDR
    dir_scratch_addr: int = GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR
    prompt_text_addr: int = GBA_BATTLE_FIRE_STRATAGEM_PROMPT_TEXT_ADDR
    success_msg_id: int = GBA_BATTLE_FIRE_STRATAGEM_SUCCESS_MSG_ID
    fail_msg_id: int = GBA_BATTLE_FIRE_STRATAGEM_FAIL_MSG_ID
    native_cell_selector_ui_pending: bool = False
    native_presenter_animation_pending: bool = False
    native_existing_fire_spread_tail_pending: bool = False
    native_fire_origin_tail_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['availability_detail'] = dict(self.availability_detail)
        data['chance_detail'] = dict(self.chance_detail)
        data['fire_set_result'] = dict(self.fire_set_result)
        return data


@dataclass(frozen=True)
class GbaBattleRockfallRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_x: int = -1
    target_y: int = -1
    target_officer_id: int = -1
    target_name: str = ''
    dir_code: int = 0
    branch_value: int = 0
    branch_name: str = ''
    impact_x: int = -1
    impact_y: int = -1
    terrain_lo: int = 0
    target_tag: int = 0
    damage: int = 0
    target_troops_before: int = 0
    target_troops_after: int = 0
    target_loss: int = 0
    target_defeated: bool = False
    actor_b15_before: int = 0
    actor_b15_after: int = 0
    actor_cost_delta: int = 0
    member_penalty: dict[str, Any] = field(default_factory=dict)
    same_side_wound: dict[str, Any] = field(default_factory=dict)
    downhill_trace: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    selected_by: str = ''
    blocked_reason: str = ''
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    damage_detail: dict[str, Any] = field(default_factory=dict)
    prompt_wrapper_addr: int = GBA_BATTLE_ROCKFALL_PROMPT_WRAPPER_ADDR
    availability_builder_addr: int = GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR
    dir_test_addr: int = GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR
    dir_scratch_addr: int = GBA_BATTLE_ROCKFALL_DIR_SCRATCH_ADDR
    relation_dir_addr: int = GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR
    apply_dispatcher_addr: int = GBA_BATTLE_ROCKFALL_APPLY_DISPATCHER_ADDR
    preapply_member_penalty_addr: int = GBA_BATTLE_ROCKFALL_PREAPPLY_MEMBER_PENALTY_ADDR
    branch1_wrapper_addr: int = GBA_BATTLE_ROCKFALL_BRANCH1_WRAPPER_ADDR
    adjacent_chain_apply_addr: int = GBA_BATTLE_ROCKFALL_ADJACENT_CHAIN_APPLY_ADDR
    branch2_wrapper_addr: int = GBA_BATTLE_ROCKFALL_BRANCH2_WRAPPER_ADDR
    continuation_apply_addr: int = GBA_BATTLE_ROCKFALL_CONTINUATION_APPLY_ADDR
    downhill_dir_builder_addr: int = GBA_BATTLE_ROCKFALL_DOWNHILL_DIR_BUILDER_ADDR
    displacement_addr: int = GBA_BATTLE_ROCKFALL_TARGET_DISPLACEMENT_ADDR
    same_side_wound_addr: int = GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR
    runtime_b12_subtract_addr: int = GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR
    runtime_b16_setter_addr: int = GBA_BATTLE_RUNTIME_B16_SETTER_ADDR
    cost_byte_add_addr: int = GBA_BATTLE_COST_BYTE_ADD_ADDR
    defeat_apply_tail_addr: int = GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR
    native_prompt_cell_chooser_pending: bool = False
    native_08053e04_availability_pending: bool = False
    native_rockfall_animation_presenter_pending: bool = False
    native_branch2_multi_continuation_pending: bool = False
    native_defeat_apply_presenter_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['member_penalty'] = dict(self.member_penalty)
        data['same_side_wound'] = dict(self.same_side_wound)
        data['downhill_trace'] = tuple(dict(v) for v in self.downhill_trace)
        data['availability_detail'] = dict(self.availability_detail)
        data['damage_detail'] = dict(self.damage_detail)
        return data


@dataclass(frozen=True)
class GbaBattleDuelRecord:
    ok: bool
    family: str
    actor_officer_id: int
    actor_name: str
    target_officer_id: int = -1
    target_name: str = ''
    target_x: int = -1
    target_y: int = -1
    relation: int = 0
    terrain_mix: int = 0
    dist2: int = 0
    actor_tag: int = 0
    target_tag: int = 0
    duel_score_shell: int = 0
    selected_by: str = ''
    blocked_reason: str = ''
    winner_officer_id: int = -1
    winner_name: str = ''
    loser_officer_id: int = -1
    loser_name: str = ''
    draw: bool = False
    actor_power: int = 0
    target_power: int = 0
    actor_duel_hp_before: int = 0
    target_duel_hp_before: int = 0
    actor_duel_hp_after: int = 0
    target_duel_hp_after: int = 0
    actor_duel_hp_loss: int = 0
    target_duel_hp_loss: int = 0
    actor_wait_before: int = 0
    actor_wait_after: int = 0
    target_wait_before: int = 0
    target_wait_after: int = 0
    actor_cost_delta: int = 0
    target_cost_delta: int = 0
    actor_troops_before: int = 0
    actor_troops_after: int = 0
    target_troops_before: int = 0
    target_troops_after: int = 0
    winner_status_code: int = 0
    draw_status_code: int = 0
    rounds: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    cost_trace: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    status_trace: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    wait_trace: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    resolver_detail: dict[str, Any] = field(default_factory=dict)
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    availability_detail: dict[str, Any] = field(default_factory=dict)
    scorer_detail: dict[str, Any] = field(default_factory=dict)
    handler_addr: int = GBA_BATTLE_DUEL_HANDLER_ADDR
    direct_apply_addr: int = GBA_BATTLE_DUEL_DIRECT_APPLY_ADDR
    availability_addr: int = GBA_BATTLE_DUEL_AVAILABILITY_ADDR
    challenge_wrapper_addr: int = GBA_BATTLE_DUEL_CHALLENGE_WRAPPER_ADDR
    prompt_table_addr: int = GBA_BATTLE_DUEL_PROMPT_TABLE_ADDR
    challenge_text_addr: int = GBA_BATTLE_DUEL_CHALLENGE_TEXT_ADDR
    target_root_picker_addr: int = GBA_BATTLE_DUEL_TARGET_ROOT_PICKER_ADDR
    target_scorer_addr: int = GBA_BATTLE_DUEL_TARGET_SCORER_ADDR
    score_helper_addr: int = GBA_BATTLE_DUEL_SCORE_HELPER_ADDR
    auto_consume_wrapper_addr: int = GBA_BATTLE_DUEL_AUTO_CONSUME_WRAPPER_ADDR
    duel_resolver_addr: int = GBA_BATTLE_DUEL_RESOLVER_ADDR
    resolver_init_addr: int = GBA_BATTLE_DUEL_RESOLVER_INIT_ADDR
    result_tail_addr: int = GBA_BATTLE_DUEL_RESULT_TAIL_ADDR
    wait_apply_addr: int = GBA_BATTLE_DUEL_WAIT_APPLY_ADDR
    status_apply_addr: int = GBA_BATTLE_DUEL_STATUS_APPLY_ADDR
    duel_cost_add_addr: int = GBA_BATTLE_DUEL_COST_ADD_ADDR
    native_duel_resolver_pending: bool = False
    native_duel_presenter_pending: bool = False
    native_score_helper_pending: bool = False
    native_auto_rng_filters_pending: bool = False
    native_action_cost_tail_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data['rounds'] = tuple(dict(v) for v in self.rounds)
        data['cost_trace'] = tuple(dict(v) for v in self.cost_trace)
        data['status_trace'] = tuple(dict(v) for v in self.status_trace)
        data['wait_trace'] = tuple(dict(v) for v in self.wait_trace)
        data['resolver_detail'] = dict(self.resolver_detail)
        data['candidates'] = tuple(dict(v) for v in self.candidates)
        data['availability_detail'] = dict(self.availability_detail)
        data['scorer_detail'] = dict(self.scorer_detail)
        return data


@dataclass(frozen=True)
class GbaBattleHazardRecord:
    ok: bool
    triggered: bool
    selected_officer_id: int
    selected_name: str
    x: int
    y: int
    side: int
    troops_before: int
    troops_after: int
    damage: int
    fire_term: int
    rand100: int
    wound_applied: bool = False
    wounded_officer_id: int = -1
    wounded_officer_name: str = ''
    wound_level: int = 0
    wound_hp_damage: int = 0
    cleared_marker: bool = False
    blocked_reason: str = ''
    post_step_contact_addr: int = GBA_BATTLE_POST_STEP_CONTACT_ADDR
    engineering_hazard_apply_addr: int = GBA_BATTLE_ENGINEERING_HAZARD_APPLY_ADDR
    hazard_troop_damage_addr: int = GBA_BATTLE_HAZARD_TROOP_DAMAGE_ADDR
    hazard_wound_addr: int = GBA_BATTLE_HAZARD_WOUND_ADDR
    selected_msg_id: int = GBA_BATTLE_HAZARD_SELECTED_MSG_ID
    other_msg_id: int = GBA_BATTLE_HAZARD_OTHER_MSG_ID
    native_hidden_marker_family_gate_pending: bool = False
    native_other_side_message_target_pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GbaBattleContactRecord:
    ok: bool
    selected_officer_id: int
    selected_name: str
    x: int
    y: int
    side: int
    hazard: dict[str, Any] = field(default_factory=dict)
    attack: dict[str, Any] = field(default_factory=dict)
    local_enemy_count: int = 0
    triggered_family: str = ''
    blocked_reason: str = ''
    post_step_contact_addr: int = GBA_BATTLE_POST_STEP_CONTACT_ADDR
    engineering_hazard_apply_addr: int = GBA_BATTLE_ENGINEERING_HAZARD_APPLY_ADDR
    target_chooser_addr: int = GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Basic state helpers
# ---------------------------------------------------------------------------


def _u8(value: int) -> int:
    return max(0, int(value)) & 0xFF


def _u16(value: int) -> int:
    return max(0, int(value)) & 0xFFFF


def _write_u8(buf: bytearray, off: int, value: int) -> None:
    buf[int(off)] = _u8(value)


def _write_u16(buf: bytearray, off: int, value: int) -> None:
    value_i = _u16(value)
    off_i = int(off)
    buf[off_i] = value_i & 0xFF
    buf[off_i + 1] = (value_i >> 8) & 0xFF


def _find_officer(state: Any, officer_id: int) -> Any | None:
    getter = getattr(state, 'get_officer', None)
    if callable(getter):
        try:
            found = getter(int(officer_id))
            if found is not None:
                return found
        except Exception:
            pass
    for off in list(getattr(state, 'officers', []) or []):
        if int(getattr(off, 'id', -1)) == int(officer_id):
            return off
    return None


def _battle(state: Any) -> Any | None:
    return getattr(state, 'battle', None) if state is not None else None


def _find_battle_unit(state: Any, officer_id: int) -> Any | None:
    battle = _battle(state)
    if battle is None:
        return None
    for unit in list(getattr(battle, 'units', []) or []):
        if int(getattr(unit, 'officer_id', getattr(unit, 'id', -1))) == int(officer_id):
            return unit
    return None


def _low_layer(state: Any) -> bytes:
    battle = _battle(state)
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


def _unit_xy(state: Any, officer: Any, unit: Any | None = None) -> tuple[int, int]:
    for obj in (unit, officer):
        if obj is None:
            continue
        x = int(getattr(obj, 'battle_runtime_x', getattr(obj, 'battle_x', getattr(obj, 'x', -1))))
        y = int(getattr(obj, 'battle_runtime_y', getattr(obj, 'battle_y', getattr(obj, 'y', -1))))
        if gba_battle_route_valid_cell(x, y):
            return x, y
    return -1, -1


def _battle_side(state: Any, officer: Any, unit: Any | None = None) -> int:
    battle = _battle(state)
    if battle is not None:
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
        if battle_class >= 0:
            return 0 if battle_class <= 2 else 1
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            return int(getattr(obj, 'battle_side', getattr(obj, 'side')))
        except Exception:
            pass
    return -1


def _battle_unit_class_0805bc24(officer: Any, unit: Any | None = None) -> int:
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('battle_entry_battle_class', 'battle_class', 'entry_battle_class'):
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value >= 0:
                return value
        try:
            flags = int(getattr(obj, 'battle_runtime_flags1a'))
        except Exception:
            continue
        if flags >= 0:
            decoded = ((flags >> 8) & 0x07) - 1
            if decoded >= 0:
                return decoded
    return -1


def _battle_side_from_class_0803ff80(battle_class: int) -> int:
    return 0 if int(battle_class) <= 2 else 1


def _battle_unit_side_0805bd18(state: Any, officer: Any, unit: Any | None = None) -> int:
    battle_class = _battle_unit_class_0805bc24(officer, unit)
    if battle_class >= 0:
        return _battle_side_from_class_0803ff80(battle_class)
    return _battle_side(state, officer, unit)


def _battle_occupant_at_cell_0803df98(state: Any, x: int, y: int) -> tuple[Any | None, Any, int] | None:
    battle = _battle(state)
    if battle is None:
        return None
    for unit in list(getattr(battle, 'units', []) or []):
        ux = int(getattr(unit, 'battle_runtime_x', getattr(unit, 'battle_x', getattr(unit, 'x', -1))))
        uy = int(getattr(unit, 'battle_runtime_y', getattr(unit, 'battle_y', getattr(unit, 'y', -1))))
        if ux != int(x) or uy != int(y):
            continue
        oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
        return _find_officer(state, oid), unit, oid
    return None


def _troops(state: Any, officer: Any, unit: Any | None = None) -> int:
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


def _set_troops(state: Any, officer: Any, unit: Any | None, value: int) -> None:
    val = max(0, int(value))
    for attr in ('battle_runtime_b12', 'unit_soldiers'):
        if hasattr(officer, attr):
            try:
                setattr(officer, attr, val)
            except Exception:
                pass
    if unit is not None:
        for attr in ('soldiers', 'troop_count'):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, val)
                except Exception:
                    pass


def _unit_strength(state: Any, officer: Any, unit: Any | None = None) -> int:
    """Shell for ``0x0805ACF8``.  Strength is runtime-B +0x12 / troop count."""
    return _troops(state, officer, unit)


def _rand(n: int) -> int:
    upper = int(n)
    if upper <= 0:
        raise ValueError(f'0x08071500 upper bound must be positive, got {upper}')
    rand_fn = getattr(rng, 'rand', None)
    if not callable(rand_fn):
        raise ValueError('0x08071500 requires the ROM RNG rand() surface')
    value = int(rand_fn(upper))
    if not 0 <= value < upper:
        raise ValueError(f'0x08071500 returned out-of-range value {value} for {upper}')
    return value


def _ratio100(a: int, b: int) -> int:
    """GBA ``0x08071278`` shape: ``100*a/(a+b)``, both zero -> 50."""
    a_i, b_i = max(0, int(a)), max(0, int(b))
    total = a_i + b_i
    if total <= 0:
        return 50
    return max(1, min(99, (100 * a_i) // total))


def _is_naval_battle(state: Any) -> bool:
    battle = _battle(state)
    return bool(getattr(battle, 'is_naval', False)) if battle is not None else False


def _unit_type_code(officer: Any, unit: Any | None = None) -> int:
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1))
    if flags >= 0:
        return flags & 0x07
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            value = int(getattr(obj, 'unit_type'))
        except Exception:
            continue
        if value >= 0:
            return value & 0x07
    return -1


def _battle_0803f000_gate(state: Any) -> dict[str, Any]:
    """Exact ``0x0803F000`` mirror: current city-work ``+0x10 == 0``."""
    battle = _battle(state)
    if battle is None:
        return {'ok': False, 'value': 0, 'reason': 'battle_missing', 'gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR}
    try:
        mode_flag = int(getattr(battle, 'terrain_mode_flag')) & 0xFF
    except Exception:
        return {'ok': False, 'value': 0, 'reason': 'terrain_mode_flag_missing', 'gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR}
    return {
        'ok': True,
        'value': 1 if mode_flag == 0 else 0,
        'mode_flag': mode_flag,
        'mode_flag_source': 'current_city_work_plus_0x10',
        'gate_addr': GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR,
    }


def _raw_unit_tag_0805c470(state: Any, officer: Any, unit: Any | None = None) -> int:
    """``0x0805C470``: low terrain tag at the officer's live battle cell."""
    x, y = _unit_xy(state, officer, unit)
    if not gba_battle_route_valid_cell(x, y):
        raise ValueError('0x0805C470 requires a materialized officer battle cell')
    return int(_low_layer(state)[gba_battle_cell_index(x, y)]) & 0x0F


def _height_metric_0803eda0(state: Any, x: int, y: int) -> int:
    """Shared height metric used by ``0x0803EDA0`` / ``0x0805C4A4``."""
    return _high_layer_metric(state, int(x), int(y))


def _linked_member_officers(state: Any, officer: Any) -> list[Any]:
    ids = _linked_unit_officer_ids(state, officer)
    out: list[Any] = []
    for oid in ids:
        member = _find_officer(state, oid)
        if member is not None:
            out.append(member)
    if not out and officer is not None:
        out.append(officer)
    return out


def _unit_officer_count(state: Any, officer: Any) -> int:
    return max(1, len(_linked_member_officers(state, officer)))


def _unit_group_stat_detail(state: Any, officer: Any) -> dict[str, Any]:
    """Modeled ``0x0805B8EC`` group/source collector for combat power.

    The native combat core consumes the selected unit's linked-root group rather
    than only the visible commander.  The strict mirror follows the runtime-B
    linked-member chain already materialized by battle init: each member
    contributes leadership + martial to the group source term.
    """
    members = tuple(_linked_member_officers(state, officer))
    rows: list[dict[str, int | str]] = []
    total = 0
    for member in members:
        lead = max(0, int(getattr(member, 'leadership', 0)))
        martial = max(0, int(getattr(member, 'martial', 0)))
        total += lead + martial
        rows.append({
            'officer_id': int(getattr(member, 'id', -1)),
            'name': str(getattr(member, 'name', getattr(member, 'id', '?'))),
            'leadership': lead,
            'martial': martial,
            'contribution': lead + martial,
        })
    count = max(1, len(members))
    return {
        'collector_addr': GBA_BATTLE_GROUP_STAT_COLLECTOR_ADDR,
        'member_count': len(members),
        'total': int(total),
        'average': int(total // count),
        'group_term': int((total // count) // 3),
        'members': tuple(rows),
        'native_group_term_source_pending': False,
    }


def _unit_group_stat_sum(state: Any, officer: Any) -> int:
    return int(_unit_group_stat_detail(state, officer).get('total', 0) or 0)


def _capability_count_detail(state: Any, officer: Any, category_idx: int) -> dict[str, Any]:
    bit = 12 + int(category_idx)
    members = tuple(_linked_member_officers(state, officer))
    hits: list[dict[str, int | str]] = []
    for member in members:
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        hit = bool(flags & (1 << bit))
        if hit:
            hits.append({
                'officer_id': int(getattr(member, 'id', -1)),
                'name': str(getattr(member, 'name', getattr(member, 'id', '?'))),
                'flags': flags & 0xFFFFFFFF,
                'bit': bit,
            })
    collector_addrs = {
        0: GBA_BATTLE_INFANTRY_CAPABILITY_COLLECTOR_ADDR,
        1: GBA_BATTLE_CAVALRY_CAPABILITY_COLLECTOR_ADDR,
        3: GBA_BATTLE_SIEGE_CAPABILITY_COLLECTOR_ADDR,
    }
    return {
        'collector_family': '0x0804DAxx battle capability collector',
        'collector_addr': int(collector_addrs.get(int(category_idx), 0)),
        'category_idx': int(category_idx),
        'bit': bit,
        'count': len(hits),
        'member_count': len(members),
        'hits': tuple(hits),
        'native_capability_collectors_pending': False,
    }


def _capability_count(state: Any, officer: Any, category_idx: int) -> int:
    return int(_capability_count_detail(state, officer, category_idx).get('count', 0) or 0)


def _morale_training_terms(officer: Any, unit: Any | None) -> tuple[int, int]:
    b14 = int(getattr(officer, 'battle_runtime_b14', -1))
    b15 = int(getattr(officer, 'battle_runtime_b15', -1))
    if b14 < 0:
        b14 = int(getattr(unit, 'morale', getattr(officer, 'morale', 0))) if unit is not None else int(getattr(officer, 'morale', 0))
    if b15 < 0:
        b15 = int(getattr(unit, 'training', getattr(officer, 'training', 0))) if unit is not None else int(getattr(officer, 'training', 0))
    return max(0, b14), max(0, b15)


def _status_terms(officer: Any) -> tuple[int, int]:
    # GBA docs bind these to runtime-B +0x14/+0x15 getter families in related
    # aggregate helpers.  Keep the byte source explicit in output.
    b14 = int(getattr(officer, 'battle_runtime_b14', -1))
    b15 = int(getattr(officer, 'battle_runtime_b15', -1))
    return max(0, b14 if b14 >= 0 else 0), max(0, b15 if b15 >= 0 else 0)


def gba_battle_combat_power_core(state: Any, officer_id: int, *, mode: int = 0) -> dict[str, Any]:
    """Modeled numeric surface for ``0x080284DC(unit, mode)``.

    The formula shape is exact; some source collectors that feed terms are still
    high-level mirrors and are reported in ``source_pending``.
    """
    off = _find_officer(state, int(officer_id))
    unit = _find_battle_unit(state, int(officer_id))
    if off is None:
        return {'ok': False, 'power': 0, 'reason': 'officer_not_found', 'combat_power_core_addr': GBA_BATTLE_COMBAT_POWER_CORE_ADDR}
    troops = _troops(state, off, unit)
    officer_count = _unit_officer_count(state, off)
    if officer_count <= 0:
        scale_raw = troops
        scale_base = math.isqrt(max(0, troops))
        avg_troops = 0
    else:
        scale_raw = troops // 3
        avg_troops = troops // officer_count
        if avg_troops > 10000:
            scale_raw = max(0, scale_raw - ((avg_troops - 10000) // 4))
        scale_base = math.isqrt(max(0, scale_raw))

    unit_code = _unit_type_code(off, unit)
    extra_term_raw = 0
    capability_detail: dict[str, Any] = {'count': 0, 'category_idx': -1, 'native_capability_collectors_pending': False}
    if int(mode) != 0:
        if _is_siege_unit(off, unit):
            capability_detail = _capability_count_detail(state, off, 3)
            extra_term_raw = 300 * int(capability_detail.get('count', 0) or 0)
        elif unit_code == GBA_BATTLE_UNIT_TYPE_INFANTRY:
            capability_detail = _capability_count_detail(state, off, 0)
            extra_term_raw = 150 * int(capability_detail.get('count', 0) or 0)
        elif unit_code == GBA_BATTLE_UNIT_TYPE_CAVALRY:
            capability_detail = _capability_count_detail(state, off, 1)
            extra_term_raw = 300 * int(capability_detail.get('count', 0) or 0)
        elif unit_code in GBA_BATTLE_RANGED_UNIT_TYPES:
            capability_detail = _capability_count_detail(state, off, 2)
            extra_term_raw = 150 * int(capability_detail.get('count', 0) or 0)

    b14, b15 = _morale_training_terms(off, unit)
    morale_term = b14 + (b15 // 2)
    s0, s1 = _status_terms(off)
    status_term = s0 + s1
    if officer_count <= 0:
        group_detail = {'total': 0, 'group_term': 0, 'members': (), 'native_group_term_source_pending': False}
        group_term = 0
        extra_term = 0
    else:
        group_detail = _unit_group_stat_detail(state, off)
        group_sum = int(group_detail.get('total', 0) or 0)
        group_term = (group_sum // officer_count) // 3
        extra_term = extra_term_raw // officer_count
    power = ((morale_term + group_term + extra_term + status_term) * scale_base) // 5
    return {
        'ok': True,
        'officer_id': int(officer_id),
        'power': max(0, int(power)),
        'mode': int(mode),
        'troops': troops,
        'officer_count': officer_count,
        'scale_raw': scale_raw,
        'scale_base': scale_base,
        'avg_troops': avg_troops,
        'unit_type_code': unit_code,
        'morale_term': morale_term,
        'status_term': status_term,
        'group_term': group_term,
        'extra_term': extra_term,
        'combat_power_core_addr': GBA_BATTLE_COMBAT_POWER_CORE_ADDR,
        'unit_officer_count_addr': GBA_BATTLE_UNIT_OFFICER_COUNT_ADDR,
        'group_stat_collector_addr': GBA_BATTLE_GROUP_STAT_COLLECTOR_ADDR,
        'siege_global_gate_addr': GBA_BATTLE_SIEGE_GLOBAL_GATE_ADDR,
        'source_pending': (),
        'group_source': group_detail,
        'capability_collector': capability_detail,
        'native_group_term_source_pending': False,
        'native_capability_collectors_pending': False,
    }


def _fire_cell_active(state: Any, x: int, y: int) -> bool:
    battle = _battle(state)
    if battle is None:
        return False
    cells = set()
    try:
        cells = set(tuple(v) for v in getattr(battle, 'fire_cells', set()) or set())
    except Exception:
        cells = set()
    if (int(x), int(y)) in cells:
        return True
    raw = getattr(battle, 'fire_bitmap', b'')
    if isinstance(raw, bytearray):
        raw = bytes(raw)
    if isinstance(raw, bytes):
        idx = gba_battle_cell_index(int(x), int(y))
        byte_i, bit_i = idx // 8, idx % 8
        if 0 <= byte_i < len(raw):
            return bool(raw[byte_i] & (1 << bit_i))
    return False



def _set_fire_cell(state: Any, x: int, y: int, onoff: bool = True) -> dict[str, Any]:
    """Modeled ``0x0803E968(x, y, onoff)`` battle fire-bit setter.

    Native storage is the current city-work bitmap at ``0x0200F3EC + 0x46``.
    The Python shell mirrors it in both ``BattleState.fire_bitmap`` and the
    save-friendly ``BattleState.fire_cells`` tuple.
    """
    battle = _battle(state)
    xi, yi = int(x), int(y)
    if battle is None:
        return {'ok': False, 'reason': 'no_battle_state', 'x': xi, 'y': yi, 'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR}
    if not gba_battle_route_valid_cell(xi, yi):
        return {'ok': False, 'reason': 'invalid_cell', 'x': xi, 'y': yi, 'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR}
    idx = gba_battle_cell_index(xi, yi)
    raw = getattr(battle, 'fire_bitmap', b'')
    if isinstance(raw, bytearray):
        bm = raw
    elif isinstance(raw, (bytes, memoryview)):
        bm = bytearray(bytes(raw))
    else:
        try:
            bm = bytearray(int(v) & 0xFF for v in raw)
        except Exception:
            bm = bytearray()
    need = (GBA_BATTLE_CELL_COUNT + 7) // 8
    if len(bm) < need:
        bm.extend(bytes(need - len(bm)))
    byte_i, bit_i = idx // 8, idx % 8
    before = bool(bm[byte_i] & (1 << bit_i))
    if bool(onoff):
        bm[byte_i] |= (1 << bit_i)
    else:
        bm[byte_i] &= ~(1 << bit_i)
    after = bool(bm[byte_i] & (1 << bit_i))
    try:
        battle.fire_bitmap = bm
    except Exception:
        pass
    cells: set[tuple[int, int]] = set()
    try:
        for item in tuple(getattr(battle, 'fire_cells', ()) or ()):
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                cx, cy = int(item[0]), int(item[1])
                if gba_battle_route_valid_cell(cx, cy):
                    cells.add((cx, cy))
            else:
                cidx = int(item)
                cx, cy = cidx % GBA_BATTLE_WIDTH, cidx // GBA_BATTLE_WIDTH
                if gba_battle_route_valid_cell(cx, cy):
                    cells.add((cx, cy))
    except Exception:
        cells = set()
    if bool(onoff):
        cells.add((xi, yi))
    else:
        cells.discard((xi, yi))
    try:
        battle.fire_cells = tuple(sorted(cells))
    except Exception:
        pass
    return {
        'ok': True,
        'x': xi,
        'y': yi,
        'cell_index': idx,
        'byte_index': byte_i,
        'bit_index': bit_i,
        'before': before,
        'after': after,
        'onoff': bool(onoff),
        'fire_bitmap_len': len(bm),
        'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR,
    }


def _high_layer_metric(state: Any, x: int, y: int) -> int:
    battle = _battle(state)
    raw = getattr(battle, 'terrain_high_layer', b'') if battle is not None else b''
    try:
        data = bytes(raw) if isinstance(raw, (bytes, bytearray, memoryview)) else bytes(int(v) & 0xFF for v in raw)
    except Exception:
        data = b''
    idx = gba_battle_cell_index(int(x), int(y)) if gba_battle_route_valid_cell(int(x), int(y)) else -1
    if 0 <= idx < len(data):
        return int(data[idx]) & 0x0F
    return 0


def gba_battle_cell_position_base(state: Any, x: int, y: int) -> dict[str, Any]:
    """Modeled ``0x0802876C(x,y)`` position base byte."""
    if not gba_battle_route_valid_cell(int(x), int(y)):
        return {'ok': False, 'base': 0xFF, 'reason': 'invalid_cell', 'cell_position_base_addr': GBA_BATTLE_CELL_POSITION_BASE_ADDR}
    low = _low_layer(state)
    idx = gba_battle_cell_index(int(x), int(y))
    terrain_lo = int(low[idx]) & 0x0F
    base = int(GBA_BATTLE_CELL_POSITION_BASE_TABLE[terrain_lo])
    if base == 0xFF:
        return {'ok': False, 'base': 0xFF, 'terrain_lo': terrain_lo, 'reason': 'terrain_base_ff', 'cell_position_base_addr': GBA_BATTLE_CELL_POSITION_BASE_ADDR}
    fire_adjust = 2 if _fire_cell_active(state, int(x), int(y)) else 0
    if fire_adjust:
        base = max(0, base - fire_adjust)
    battle = _battle(state)
    weather = int(getattr(battle, 'weather', 0)) if battle is not None else 0
    naval = _is_naval_battle(state)
    weather_adjust = 0
    if weather == 3:
        weather_adjust = 2 if naval else 1
    elif weather == 4:
        weather_adjust = 4 if naval else 2
    if weather_adjust:
        base = max(0, base - weather_adjust)
    return {
        'ok': True,
        'base': base,
        'terrain_lo': terrain_lo,
        'fire_adjust': fire_adjust,
        'weather': weather,
        'weather_adjust': weather_adjust,
        'naval': naval,
        'cell_position_base_addr': GBA_BATTLE_CELL_POSITION_BASE_ADDR,
    }


def gba_battle_matchup_modifier(state: Any, side_a_id: int, side_b_id: int) -> dict[str, Any]:
    """Modeled ``0x08028820(side_a, side_b)``."""
    a = _find_officer(state, int(side_a_id))
    b = _find_officer(state, int(side_b_id))
    ua = _find_battle_unit(state, int(side_a_id))
    if a is None or b is None:
        return {'ok': False, 'modifier': 0, 'reason': 'officer_not_found', 'matchup_modifier_addr': GBA_BATTLE_MATCHUP_MODIFIER_ADDR}
    ax, ay = _unit_xy(state, a, ua)
    pos = gba_battle_cell_position_base(state, ax, ay)
    pos_term = int(pos.get('base', 0)) if bool(pos.get('ok', False)) else 0
    metric_a = _high_layer_metric(state, ax, ay)
    bx, by = _unit_xy(state, b, _find_battle_unit(state, int(side_b_id)))
    metric_b = _high_layer_metric(state, bx, by)
    gap = abs(metric_a - metric_b)
    if metric_a > metric_b:
        modifier = pos_term + gap
    elif metric_a < metric_b:
        modifier = max(0, pos_term - gap)
    else:
        modifier = pos_term
    return {
        'ok': True,
        'modifier': int(modifier),
        'metric_a': metric_a,
        'metric_b': metric_b,
        'gap': gap,
        'pos_term': pos_term,
        'cell_position': pos,
        'matchup_modifier_addr': GBA_BATTLE_MATCHUP_MODIFIER_ADDR,
    }


def gba_battle_position_adjusted_power(state: Any, side_a_id: int, side_b_id: int, base: int) -> dict[str, Any]:
    mod = gba_battle_matchup_modifier(state, int(side_a_id), int(side_b_id))
    modifier = int(mod.get('modifier', 0) or 0)
    power = (max(0, int(base)) * (modifier + 1)) // 10 + 1
    return {
        'ok': bool(mod.get('ok', False)),
        'power': int(power),
        'base': max(0, int(base)),
        'modifier': modifier,
        'modifier_detail': mod,
        'position_adjusted_power_addr': GBA_BATTLE_POSITION_ADJUSTED_POWER_ADDR,
    }


def gba_battle_damage_random_block(base: int, num: int, den: int) -> dict[str, Any]:
    """Exact ``0x0802892C(base,num,den)`` random block shape."""
    base_i = max(0, int(base))
    den_i = max(1, int(den))
    roll41 = _rand(0x29)
    roll50 = _rand(0x32)
    scaled = (base_i * (roll41 + 0x50)) // 100
    value = (scaled * max(0, int(num))) // den_i + roll50 + 1
    return {
        'value': int(value),
        'base': base_i,
        'num': max(0, int(num)),
        'den': den_i,
        'rand41': roll41,
        'rand50': roll50,
        'damage_random_block_addr': GBA_BATTLE_DAMAGE_RANDOM_BLOCK_ADDR,
    }


def _patch_runtime_b_raw_field(
    state: Any,
    officer: Any,
    *,
    offset: int,
    size: int,
    value: int,
    label: str,
) -> dict[str, Any]:
    """Write one confirmed runtime-B field to every materialized raw mirror."""
    if officer is None:
        raise ValueError(f'{label} requires a materialized officer')
    officer_id = int(getattr(officer, 'id', -1))
    offset_i = int(offset)
    size_i = int(size)
    if size_i not in (1, 2) or offset_i < 0 or offset_i + size_i > 0x1C:
        raise ValueError(f'{label} invalid runtime-B field +0x{offset_i:X}/0x{size_i:X}')
    mask = (1 << (size_i * 8)) - 1
    value_i = int(value) & mask

    record_raw = getattr(officer, 'gba_runtime_b_raw_record', b'')
    if isinstance(record_raw, memoryview):
        record_raw = record_raw.tobytes()
    elif isinstance(record_raw, bytearray):
        record_raw = bytes(record_raw)
    record_before: int | None = None
    record_patched = False
    if record_raw:
        if not isinstance(record_raw, bytes) or len(record_raw) < 0x1C:
            raise ValueError(f'{label} runtime-B officer record is truncated')
        record_buf = bytearray(record_raw)
        record_before = int.from_bytes(record_buf[offset_i:offset_i + size_i], 'little')
        record_buf[offset_i:offset_i + size_i] = value_i.to_bytes(size_i, 'little')
        officer.gba_runtime_b_raw_record = bytes(record_buf)
        record_patched = True

    table_raw = getattr(state, 'gba_officer_runtime_b_table_raw', b'') if state is not None else b''
    if isinstance(table_raw, memoryview):
        table_raw = table_raw.tobytes()
    elif isinstance(table_raw, bytearray):
        table_raw = bytes(table_raw)
    table_before: int | None = None
    table_write_offset: int | None = None
    table_patched = False
    if table_raw:
        if not isinstance(table_raw, bytes):
            raise ValueError(f'{label} runtime-B table mirror must be bytes')
        if not 1 <= officer_id <= 400:
            raise ValueError(f'{label} cannot address officer {officer_id} in runtime-B table')
        table_write_offset = (officer_id - 1) * 0x1C + offset_i
        if len(table_raw) < table_write_offset + size_i:
            raise ValueError(f'{label} runtime-B table mirror is truncated for officer {officer_id}')
        table_buf = bytearray(table_raw)
        table_before = int.from_bytes(
            table_buf[table_write_offset:table_write_offset + size_i],
            'little',
        )
        table_buf[table_write_offset:table_write_offset + size_i] = value_i.to_bytes(size_i, 'little')
        state.gba_officer_runtime_b_table_raw = bytes(table_buf)
        table_patched = True
    return {
        'label': str(label),
        'officer_id': int(officer_id),
        'field_offset': int(offset_i),
        'field_size': int(size_i),
        'value': int(value_i),
        'record_before': record_before,
        'record_patched': bool(record_patched),
        'table_before': table_before,
        'table_write_offset': table_write_offset,
        'table_patched': bool(table_patched),
    }


def _subtract_runtime_b12(state: Any, officer: Any, unit: Any | None, amount: int) -> tuple[int, int]:
    before = _troops(state, officer, unit)
    loss = min(before, max(0, int(amount)))
    after = max(0, before - loss)
    _set_troops(state, officer, unit, after)
    _patch_runtime_b_raw_field(
        state,
        officer,
        offset=0x12,
        size=2,
        value=after,
        label='0x0805AD9C runtime-B +0x12',
    )
    if after == 0:
        for field_offset, attr in ((0x14, 'battle_runtime_b14'), (0x15, 'battle_runtime_b15')):
            if hasattr(officer, attr):
                try: setattr(officer, attr, 0)
                except Exception: pass
            _patch_runtime_b_raw_field(
                state,
                officer,
                offset=field_offset,
                size=1,
                value=0,
                label=f'0x0805AD9C runtime-B +0x{field_offset:02X} zero tail',
            )
    return loss, after


def _is_siege_unit(officer: Any, unit: Any | None = None) -> bool:
    # Native ``0x0805BB6C`` is the siege-unit predicate (衝車/発石車).  In the
    # strict Python mirror, battle class 4/5 and unit_type codes 5/6 are used.
    code = _unit_type_code(officer, unit)
    if code in (GBA_BATTLE_UNIT_TYPE_RAM, GBA_BATTLE_UNIT_TYPE_CATAPULT):
        return True
    cls = int(getattr(officer, 'battle_entry_battle_class', -1))
    if cls in (4, 5):
        return True
    if unit is not None and int(getattr(unit, 'entry_battle_class', -1)) in (4, 5):
        return True
    return False


def gba_battle_mutual_damage_resolver(state: Any, actor_id: int, target_id: int, *, mode: int = GBA_BATTLE_ATTACK_MODE_NORMAL) -> dict[str, Any]:
    """Apply the modeled ``0x08028990`` mutual-damage resolver."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'reason': 'actor_or_target_not_found', 'mutual_damage_resolver_addr': GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR}

    target_power_raw_d = gba_battle_combat_power_core(state, int(target_id), mode=0)
    actor_power_raw_d = gba_battle_combat_power_core(state, int(actor_id), mode=0)
    target_power_raw = int(target_power_raw_d.get('power', 0) or 0)
    actor_power_raw = int(actor_power_raw_d.get('power', 0) or 0)
    target_side_d = gba_battle_position_adjusted_power(state, int(target_id), int(actor_id), target_power_raw)
    actor_side_d = gba_battle_position_adjusted_power(state, int(actor_id), int(target_id), actor_power_raw)
    target_side_power = int(target_side_d.get('power', 0) or 0)
    actor_side_power = int(actor_side_d.get('power', 0) or 0)
    target_ratio = _ratio100(target_side_power, actor_side_power)
    actor_ratio = 100 - target_ratio
    sq_target = target_ratio * target_ratio
    sq_actor = actor_ratio * actor_ratio
    sq_sum = max(1, sq_target + sq_actor)
    target_troops = _troops(state, target, target_unit)
    actor_troops = _troops(state, actor, actor_unit)
    target_block = (target_troops // 28 + 1) if int(mode) == GBA_BATTLE_ATTACK_MODE_ASSAULT else (target_troops // 16 + 1)
    actor_block = actor_troops // 16 + 1
    target_rand = gba_battle_damage_random_block(target_block, sq_actor, sq_sum)
    target_extra_roll = _rand(10) + 5
    target_loss_pre = int(target_rand['value']) + (actor_block * target_extra_roll) // max(1, target_block)
    target_half = _is_siege_unit(target, target_unit)
    if target_half:
        target_loss_pre >>= 1
    target_loss, target_after = _subtract_runtime_b12(state, target, target_unit, target_loss_pre)

    actor_rand = gba_battle_damage_random_block(actor_block, sq_target, sq_sum)
    actor_extra_roll = _rand(15) + 5
    actor_loss_pre = int(actor_rand['value']) + (target_block * actor_extra_roll) // max(1, actor_block)
    actor_loss, actor_after = _subtract_runtime_b12(state, actor, actor_unit, actor_loss_pre)

    rec = GbaBattleMutualDamageRecord(
        ok=True,
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        mode=int(mode),
        actor_power_raw=actor_power_raw,
        target_power_raw=target_power_raw,
        actor_side_power=actor_side_power,
        target_side_power=target_side_power,
        target_ratio=target_ratio,
        actor_ratio=actor_ratio,
        sq_target=sq_target,
        sq_actor=sq_actor,
        sq_sum=sq_sum,
        actor_troops_before=actor_troops,
        target_troops_before=target_troops,
        actor_block=actor_block,
        target_block=target_block,
        target_loss=target_loss,
        actor_loss=actor_loss,
        target_troops_after=target_after,
        actor_troops_after=actor_after,
        target_random_block=int(target_rand['value']),
        actor_random_block=int(actor_rand['value']),
        target_extra_roll=target_extra_roll,
        actor_extra_roll=actor_extra_roll,
        target_half_siege_guard=target_half,
        modeled_source_terms={
            'actor_combat_power': actor_power_raw_d,
            'target_combat_power': target_power_raw_d,
            'actor_position_adjusted_power': actor_side_d,
            'target_position_adjusted_power': target_side_d,
            'target_random_block_detail': target_rand,
            'actor_random_block_detail': actor_rand,
        },
    ).as_dict()
    return rec


def _add_battle_cost_byte_to_linked_unit(state: Any, officer: Any, amount: int) -> list[dict[str, Any]]:
    amount_i = max(0, int(amount))
    out: list[dict[str, Any]] = []
    for member in _linked_member_officers(state, officer):
        before = max(0, int(getattr(member, 'battle_side_cost_byte', 0))) & 0xFF
        after = min(0xFA, before + amount_i)
        try:
            member.battle_side_cost_byte = after
        except Exception:
            pass
        raw_write = _patch_runtime_b_raw_field(
            state,
            member,
            offset=0x07,
            size=1,
            value=after,
            label='0x0805B88C -> 0x08007F54 runtime-B +0x07',
        )
        out.append({
            'officer_id': int(getattr(member, 'id', -1)),
            'before': before,
            'after': after,
            'raw_write': raw_write,
        })
    return out


def _refresh_readiness_identity(officer: Any) -> int:
    value = max(0, int(getattr(officer, 'battle_runtime_b16', 0))) & 0xFF
    try:
        officer.battle_runtime_b16 = value
    except Exception:
        pass
    return value


def _consume_linked_root_action_0805c194(state: Any, officer: Any) -> dict[str, Any]:
    """Apply ``0x0805C194(officer, 0x0805B044(officer))`` exactly."""
    if officer is None:
        raise ValueError('0x0805C194 requires a materialized actor')
    actor_id = int(getattr(officer, 'id', -1))
    actor_unit = _find_battle_unit(state, actor_id)
    root_ids = [
        int(getattr(obj, 'linked_root_officer_id'))
        for obj in (officer, actor_unit)
        if obj is not None and hasattr(obj, 'linked_root_officer_id')
    ]
    if not root_ids or any(root_id < 0 for root_id in root_ids):
        raise ValueError('0x0805C194 requires a materialized linked-root id')
    if len(set(root_ids)) != 1:
        raise ValueError(f'0x0805C194 linked-root mirrors diverged: {tuple(root_ids)}')
    root_id = int(root_ids[0])
    root = _find_officer(state, root_id)
    if root is None:
        raise ValueError(f'0x0805C194 requires linked-root officer {root_id}')
    root_unit = _find_battle_unit(state, root_id)
    readiness_before = int(getattr(root, 'battle_runtime_b16', -1))
    flags_before = int(getattr(root, 'battle_runtime_flags1a', -1))
    if not 0 <= readiness_before <= 0xFF:
        raise ValueError(f'0x0805B044 requires materialized root readiness for officer {root_id}')
    if not 0 <= flags_before <= 0xFFFF:
        raise ValueError(f'0x0805C10C requires materialized root +0x1A for officer {root_id}')
    readiness_after = 0
    flags_after = (flags_before | 0x80) & 0xFFFF
    root.battle_runtime_b16 = readiness_after
    root.battle_runtime_flags1a = flags_after
    if root_unit is not None:
        root_unit.runtime_readiness_byte = readiness_after
        root_unit.battle_runtime_flags1a = flags_after
    readiness_raw = _patch_runtime_b_raw_field(
        state,
        root,
        offset=0x16,
        size=1,
        value=readiness_after,
        label='0x0805C194 -> 0x0805B070 runtime-B +0x16',
    )
    flags_raw = _patch_runtime_b_raw_field(
        state,
        root,
        offset=0x1A,
        size=2,
        value=flags_after,
        label='0x0805C194 -> 0x0805C10C runtime-B +0x1A',
    )
    return {
        'apply_addr': GBA_BATTLE_RUNTIME_B16_SETTER_ADDR,
        'readiness_getter_addr': GBA_BATTLE_RUNTIME_B16_GETTER_ADDR,
        'readiness_setter_addr': 0x0805B070,
        'action_ended_setter_addr': 0x0805C10C,
        'linked_root_officer_id': int(root_id),
        'amount_u8_from_0805b044': int(readiness_before),
        'readiness_before': int(readiness_before),
        'readiness_after': int(readiness_after),
        'flags1a_before': int(flags_before),
        'flags1a_after': int(flags_after),
        'action_ended_before': bool(flags_before & 0x80),
        'action_ended_after': True,
        'readiness_raw_write': readiness_raw,
        'flags1a_raw_write': flags_raw,
        'return_value': int(readiness_after),
    }


def gba_battle_attack_presenter_packet(record: Mapping[str, Any], *, phase: str = 'result') -> dict[str, Any]:
    """Compact presenter/OAM packet for attack and defeat UI tails.

    This covers the local-war presenter surface around ``0x0803BB48`` /
    ``0x080377D8`` / ``0x080375E4`` and the defeat tail ``0x0805E788``.
    It is intentionally metadata-shaped rather than a full PPU emulator frame.
    """
    phase_s = str(phase)
    return {
        'ok': True,
        'phase': phase_s,
        'family': str(record.get('family', 'normal_attack_0x08028CF0')),
        'actor_officer_id': int(record.get('actor_officer_id', record.get('selected_officer_id', -1)) or -1),
        'target_officer_id': int(record.get('target_officer_id', -1) or -1),
        'target_loss': int(record.get('target_loss', 0) or 0),
        'actor_loss': int(record.get('actor_loss', 0) or 0),
        'target_defeated': bool(record.get('target_defeated', False)),
        'actor_defeated': bool(record.get('actor_defeated', False)),
        'contact_presenter_addr': GBA_BATTLE_CONTACT_PRESENTER_ADDR,
        'result_presenter_addr': GBA_BATTLE_RESULT_PRESENTER_ADDR,
        'damage_popup_addr': GBA_BATTLE_ATTACK_RESULT_POPUP_ADDR,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_attack_animation_presenter_pending': False,
        'native_defeat_apply_presenter_pending': False,
    }


def gba_battle_command_prompt_packet(command_family: str, actor_id: int, target_id: int = -1) -> dict[str, Any]:
    """Shared command prompt packet used by contact/menu command families."""
    return {
        'ok': True,
        'command_family': str(command_family),
        'actor_officer_id': int(actor_id),
        'target_officer_id': int(target_id),
        'target_prompt_text_addr': GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR,
        'attack_confirm_text_addr': GBA_BATTLE_ATTACK_CONFIRM_TEXT_ADDR,
        'enemy_menu_builder_addr': GBA_BATTLE_ENEMY_MENU_BUILDER_ADDR,
        'native_command_menu_prompt_pending': False,
    }


def _unit_morale(state: Any, officer: Any, unit: Any | None = None) -> int:
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('morale', 'battle_morale'):
            try:
                return max(0, min(100, int(getattr(obj, attr))))
            except Exception:
                continue
    return 75


def _set_unit_morale(state: Any, officer: Any, unit: Any | None, value: int) -> int:
    val = max(0, min(100, int(value)))
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('morale', 'battle_morale'):
            if hasattr(obj, attr):
                try:
                    setattr(obj, attr, val)
                except Exception:
                    pass
    return val


def gba_battle_defeat_apply_tail_shell(
    state: Any,
    officer_id: int,
    *,
    destination_mode: int | None = None,
    r2: int = 1,
    r3: int = 0,
    reason: str = '',
    family: str = '',
) -> dict[str, Any]:
    """Apply the strict ``0x0805E788(actor,destination,r2,r3)`` tail.

    Damage handlers call this only after their native runtime-B ``+0x12``
    zero test.  A non-defeated probe remains read-only; a defeated actor must
    supply the caller-proved destination class rather than deriving a default.
    """
    off = _find_officer(state, int(officer_id))
    unit = _find_battle_unit(state, int(officer_id))
    troops = _troops(state, off, unit) if off is not None else 0
    defeated = troops <= 0
    apply_trace: dict[str, Any] = {}
    if defeated:
        if off is None:
            raise ValueError(f'0x0805E788 defeated actor {int(officer_id)} is not materialized')
        if destination_mode is None:
            raise ValueError('0x0805E788 defeated damage tail requires the caller-proved destination mode')
        battle = _battle(state)
        if battle is None:
            raise ValueError('0x0805E788 defeated damage tail requires an active BattleState')
        if not hasattr(battle, 'battle_scene_gate_0201ce48') or not hasattr(battle, 'battle_scene_mode_0201ce70'):
            raise ValueError('0x0805E788 requires materialized battle scene globals 0x0201CE48/0x0201CE70')
        scene48 = int(getattr(battle, 'battle_scene_gate_0201ce48'))
        scene70 = int(getattr(battle, 'battle_scene_mode_0201ce70'))
        # Lazy import avoids battle_loop -> battle_contact import cycles while
        # preserving one strict E788 state-transition implementation.
        from .battle_loop import gba_battle_defeated_officer_apply_0805e788

        apply_trace = gba_battle_defeated_officer_apply_0805e788(
            state,
            battle,
            int(officer_id),
            int(destination_mode),
            int(r2),
            int(r3),
            scene_active_0201ce48=scene48,
            scene_active_0201ce70=scene70,
        )
    if unit is not None and defeated:
        for attr, value in (('can_act', False), ('can_move', False), ('is_defending', False)):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, value)
                except Exception:
                    pass
    if off is not None and defeated:
        try:
            off.battle_defeated_in_local_war = True
        except Exception:
            pass
    return {
        'ok': True,
        'family': str(family),
        'officer_id': int(officer_id),
        'name': str(getattr(off, 'name', officer_id)) if off is not None else '',
        'defeated': bool(defeated),
        'troops': int(troops),
        'reason': str(reason),
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'args': (
            int(officer_id),
            None if destination_mode is None else int(destination_mode),
            int(r2),
            int(r3),
        ),
        'apply_trace': apply_trace,
        'native_defeat_apply_presenter_pending': False,
    }


def _occupied_by_xy(state: Any) -> dict[tuple[int, int], tuple[Any, Any | None, int]]:
    # Battle-map occupancy mirrors the ROM cell->officer map (0x0200F466), which
    # is populated only by units deployed for the current battle and rebuilt each
    # battle.  In the Python model that deployed set is exactly ``battle.units``
    # (war_launch materialize + appear-bushou).  A non-deployed officer is never
    # on the map, even if stale ``battle_runtime_x/y`` / ``battle_runtime_b12``
    # attributes or a stale runtime-B record survive from a prior battle, so we do
    # not add unit-less officers here.
    out: dict[tuple[int, int], tuple[Any, Any | None, int]] = {}
    battle = _battle(state)
    if battle is not None:
        for unit in list(getattr(battle, 'units', []) or []):
            oid = int(getattr(unit, 'officer_id', getattr(unit, 'id', -1)))
            off = _find_officer(state, oid)
            if off is None:
                continue
            x, y = _unit_xy(state, off, unit)
            if gba_battle_route_valid_cell(x, y) and _troops(state, off, unit) > 0:
                out[(x, y)] = (off, unit, _battle_side(state, off, unit))
    return out


def _hazard_cells_from_battle(battle: Any) -> set[tuple[int, int]]:
    raw = getattr(battle, 'engineering_hazard_cells', ()) if battle is not None else ()
    out: set[tuple[int, int]] = set()
    try:
        for item in list(raw or ()):  # expected tuple/list of pairs or linear indexes
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                x, y = int(item[0]), int(item[1])
            else:
                idx = int(item)
                x, y = idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH
            if gba_battle_route_valid_cell(x, y):
                out.add((x, y))
    except Exception:
        pass
    return out


def _store_history(obj: Any, attr_last: str, attr_hist: str, record: Mapping[str, Any], limit: int = 32) -> None:
    if obj is None:
        return
    try:
        setattr(obj, attr_last, dict(record))
        hist = list(getattr(obj, attr_hist, []) or [])
        hist.append(dict(record))
        setattr(obj, attr_hist, hist[-int(limit):])
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Top-level battle commands: 消火 / 門の修復 (v58)
# ---------------------------------------------------------------------------


def _battle_runtime_b14_b15_for_unit(state: Any, officer: Any, unit: Any | None = None) -> tuple[int, int]:
    return _morale_training_terms(officer, unit if unit is not None else _find_battle_unit(state, int(getattr(officer, 'id', -1))))


def gba_battle_fire_clear_chance_core(state: Any, actor_id: int) -> dict[str, Any]:
    """Modeled top-level ``消火`` gate source for ``0x080311A4``.

    Confirmed native shape::

        avg = (effective_leadership(linked_root)
             + max_effective_int_on_unit
             + runtimeB+0x14
             + runtimeB+0x15) // 4
        if rand100() < avg: clear current cell fire bit

    """
    actor = _find_officer(state, int(actor_id))
    unit = _find_battle_unit(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'chance': 0, 'reason': 'actor_not_found', 'fire_clear_wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR}
    x, y = _unit_xy(state, actor, unit)
    if not gba_battle_route_valid_cell(x, y):
        return {'ok': False, 'chance': 0, 'reason': 'actor_xy_invalid', 'actor_xy': (x, y), 'fire_clear_wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR}
    lead = _effective_leadership_for_assault(state, actor)
    max_int = _max_effective_int_on_unit(state, actor)
    b14, b15 = _battle_runtime_b14_b15_for_unit(state, actor, unit)
    avg = (int(lead.get('effective_leadership', 0)) + max_int + b14 + b15) // 4
    chance = max(0, min(100, int(avg)))
    return {
        'ok': True,
        'chance': chance,
        'avg': int(avg),
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'actor_xy': (x, y),
        'fire_before': bool(_fire_cell_active(state, x, y)),
        'leadership_term': int(lead.get('effective_leadership', 0)),
        'leadership_detail': dict(lead),
        'max_effective_int_on_unit': int(max_int),
        'runtime_b14': int(b14),
        'runtime_b15': int(b15),
        'fire_clear_wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
        'fire_clear_apply_addr': GBA_BATTLE_FIRE_CLEAR_APPLY_ADDR,
        'leadership_getter_addr': GBA_BATTLE_FIRE_CLEAR_LEADERSHIP_GETTER_ADDR,
        'random_gate_addr': GBA_BATTLE_FIRE_CLEAR_RANDOM_GATE_ADDR,
        'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR,
    }


def gba_battle_fire_clear_shell(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    unit = _find_battle_unit(state, int(actor_id))
    chance = gba_battle_fire_clear_chance_core(state, int(actor_id))
    if actor is None or not bool(chance.get('ok', False)):
        record = {
            'ok': False,
            'family': 'fire_clear_0x080311A4',
            'actor_officer_id': int(actor_id),
            'blocked_reason': str(chance.get('reason', 'actor_not_found')),
            'chance_detail': dict(chance),
            'wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
            'apply_addr': GBA_BATTLE_FIRE_CLEAR_APPLY_ADDR,
        }
        return record
    x, y = tuple(chance.get('actor_xy', (-1, -1)))
    fire_before = bool(chance.get('fire_before', False))
    if not fire_before:
        record = {
            'ok': False,
            'family': 'fire_clear_0x080311A4',
            'actor_officer_id': int(actor_id),
            'actor_name': str(getattr(actor, 'name', actor_id)),
            'x': int(x), 'y': int(y),
            'blocked_reason': 'no_fire_on_actor_cell_0x0805C614_false',
            'chance_detail': dict(chance),
            'wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
            'apply_addr': GBA_BATTLE_FIRE_CLEAR_APPLY_ADDR,
            'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR,
        }
        return record
    roll = _rand(100)
    success = int(roll) < int(chance.get('chance', 0) or 0)
    set_result = _set_fire_cell(state, x, y, False) if success else {'ok': True, 'before': fire_before, 'after': fire_before, 'onoff': False}
    action_end = _consume_linked_root_action_0805c194(state, actor)
    fire_after = bool(_fire_cell_active(state, x, y))
    record = {
        'ok': True,
        'family': 'fire_clear_0x080311A4',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'x': int(x), 'y': int(y),
        'chance': int(chance.get('chance', 0) or 0),
        'roll': int(roll),
        'success': bool(success),
        'fire_before': bool(fire_before),
        'fire_after': bool(fire_after),
        'set_fire_result': dict(set_result),
        'readiness_after': int(action_end['readiness_after']),
        'action_end_0805c194': dict(action_end),
        'chance_detail': dict(chance),
        'wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
        'dispatch_addr': GBA_BATTLE_FIRE_CLEAR_DISPATCH_ADDR,
        'apply_addr': GBA_BATTLE_FIRE_CLEAR_APPLY_ADDR,
        'random_gate_addr': GBA_BATTLE_FIRE_CLEAR_RANDOM_GATE_ADDR,
        'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR,
        'refresh_addr': GBA_BATTLE_FIRE_CLEAR_REFRESH_ADDR,
        'runtime_b16_setter_addr': GBA_BATTLE_RUNTIME_B16_SETTER_ADDR,
        'native_presenter_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_fire_clear', 'fire_clear_history', record)
    _store_history(state, 'gba_last_battle_fire_clear', 'gba_battle_fire_clear_history', record)
    return record


def _battle_class_code(officer: Any, unit: Any | None = None) -> int:
    for obj in (officer, unit):
        if obj is None:
            continue
        for attr in ('battle_entry_battle_class', 'battle_class', 'entry_battle_class'):
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value >= 0:
                return value
    flags = int(getattr(officer, 'battle_runtime_flags1a', -1))
    if flags >= 0:
        encoded = (flags >> 8) & 0x07
        decoded = encoded - 1
        if decoded >= 0:
            return decoded
    return -1


def _battle_gate_state(state: Any) -> int:
    battle = _battle(state)
    if battle is None:
        return 0
    for attr in ('gate_state_0200f3ec11', 'gate_state', 'battle_gate_state'):
        try:
            return max(0, min(255, int(getattr(battle, attr))))
        except Exception:
            continue
    return 0


def _battle_gate_cap(state: Any) -> int:
    battle = _battle(state)
    if battle is None:
        return 100
    for attr in ('gate_cap_081e3938', 'gate_cap', 'battle_gate_cap'):
        try:
            value = int(getattr(battle, attr))
            if value > 0:
                return max(1, min(255, value))
        except Exception:
            continue
    return 100


def _set_battle_gate_state(state: Any, value: int) -> int:
    battle = _battle(state)
    val = max(0, min(255, int(value)))
    if battle is not None:
        raw = getattr(battle, 'gba_current_city_work_raw', b'')
        if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != 0x64:
            raise ValueError(
                '0x0803EEC4 gate-state setter requires exact 0x64-byte '
                'current-city-work raw mirror'
            )
        work = bytearray(bytes(raw))
        work[0x11] = int(val)
        battle.gba_current_city_work_raw = bytes(work)
        state.gba_last_battle_current_city_work = bytes(work)
        for attr in ('gate_state_0200f3ec11', 'gate_state', 'battle_gate_state'):
            try:
                setattr(battle, attr, val)
            except Exception:
                pass
    return val


def _repair_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    if actor is None:
        return ()
    bit_mask = 1 << GBA_BATTLE_REPAIR_CAPABILITY_BIT
    out: list[Any] = []
    for member in _linked_member_officers(state, actor):
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        if flags & bit_mask:
            out.append(member)
            continue
        if bool(getattr(member, 'skill_repair', False)) or bool(getattr(member, 'battle_repair_capable', False)) or bool(getattr(member, 'battle_gate_repair_capable', False)):
            out.append(member)
    return tuple(out)


def gba_battle_gate_repair_availability(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    unit = _find_battle_unit(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_not_found', 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    if _is_naval_battle(state):
        return {'ok': True, 'allowed': False, 'reason': 'naval_battle_not_allowed', 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    battle_class = _battle_class_code(actor, unit)
    if battle_class < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_class_unmaterialized', 'battle_class': int(battle_class), 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    if battle_class != 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_class_not_0', 'battle_class': int(battle_class), 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    unit_code = _unit_type_code(actor, unit)
    if unit_code < 0:
        return {'ok': True, 'allowed': False, 'reason': 'unit_type_unmaterialized', 'unit_type_code': int(unit_code), 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    if unit_code != 0:
        return {'ok': True, 'allowed': False, 'reason': 'actor_not_infantry_unit_type_0', 'unit_type_code': int(unit_code), 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    gate_state = _battle_gate_state(state)
    gate_cap = _battle_gate_cap(state)
    if gate_state >= gate_cap:
        return {'ok': True, 'allowed': False, 'reason': 'gate_state_already_at_cap', 'gate_state': int(gate_state), 'gate_cap': int(gate_cap), 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    actor_tag = _unit_terrain_tag(state, actor, unit)
    if actor_tag != 0x0A:
        return {'ok': True, 'allowed': False, 'reason': 'actor_tag_not_0x0A_gate_contact', 'actor_tag': int(actor_tag), 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    capable = _repair_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DE44_bit24_repair_capable_member', 'capability_collector_addr': GBA_BATTLE_REPAIR_CAPABILITY_COLLECTOR_ADDR, 'capability_bit': GBA_BATTLE_REPAIR_CAPABILITY_BIT, 'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR}
    x, y = _unit_xy(state, actor, unit)
    return {
        'ok': True, 'allowed': True,
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'actor_xy': (x, y),
        'battle_class': int(battle_class),
        'unit_type_code': int(unit_code),
        'actor_tag': int(actor_tag),
        'gate_state': int(gate_state),
        'gate_cap': int(gate_cap),
        'repair_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'repair_member_names': tuple(str(getattr(m, 'name', getattr(m, 'id', '?'))) for m in capable),
        'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR,
        'capability_collector_addr': GBA_BATTLE_REPAIR_CAPABILITY_COLLECTOR_ADDR,
        'capability_idx': GBA_BATTLE_REPAIR_CAPABILITY_IDX,
        'capability_bit': GBA_BATTLE_REPAIR_CAPABILITY_BIT,
        'gate_state_getter_addr': GBA_BATTLE_GATE_STATE_GETTER_ADDR,
        'gate_state_cap_table_addr': GBA_BATTLE_GATE_STATE_CAP_TABLE_ADDR,
        'gate_coordinate_resolver': gba_battle_gate_coordinate_resolver(state, int(actor_id)),
        'native_gate_coordinate_resolver_pending': False,
    }


def gba_battle_gate_repair_shell(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    availability = gba_battle_gate_repair_availability(state, int(actor_id))
    if actor is None or not bool(availability.get('allowed', False)):
        return {
            'ok': False,
            'family': 'gate_repair_0x080323C4',
            'actor_officer_id': int(actor_id),
            'actor_name': str(getattr(actor, 'name', actor_id)) if actor is not None else '',
            'blocked_reason': str(availability.get('reason', 'predicate_failed')),
            'availability': dict(availability),
            'wrapper_addr': GBA_BATTLE_GATE_REPAIR_WRAPPER_ADDR,
            'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR,
        }
    max_int = _max_effective_int_on_unit(state, actor)
    chance = max(0, min(100, max_int >> 1))
    roll = _rand(100)
    success = int(roll) < int(chance)
    before = _battle_gate_state(state)
    cap = _battle_gate_cap(state)
    tier = 0
    after = before
    cost_trace: tuple[dict[str, Any], ...] = ()
    if success:
        tier = _rand(3) + 1
        after = _set_battle_gate_state(state, min(cap, before + tier))
        cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, tier + 2)
    else:
        cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, 1)
    action_end = _consume_linked_root_action_0805c194(state, actor)
    gate_coord = gba_battle_gate_coordinate_resolver(state, int(actor_id))
    overlay_packet = _v82_presenter_packet('gate_repair_overlay_0x08037330', stage='coordinate_state_write', addr=GBA_BATTLE_GATE_STATE_DISPLAY_WRITE_ADDR, gate_coord=gate_coord, before=before, after=after)
    presenter_packet = _v82_presenter_packet('gate_repair_0x080323C4', stage='confirm_apply_result', addr=GBA_BATTLE_GATE_REPAIR_PRESENTER_ADDR, success=success, tier=tier, gate_state_before=before, gate_state_after=after)
    record = {
        'ok': True,
        'family': 'gate_repair_0x080323C4',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'success': bool(success),
        'chance': int(chance),
        'roll': int(roll),
        'max_effective_int_on_unit': int(max_int),
        'gate_state_before': int(before),
        'gate_state_after': int(after),
        'gate_cap': int(cap),
        'tier': int(tier),
        'cost_delta': int(tier + 2) if success else 1,
        'cost_trace': tuple(cost_trace),
        'readiness_after': int(action_end['readiness_after']),
        'action_end_0805c194': dict(action_end),
        'availability': dict(availability),
        'wrapper_addr': GBA_BATTLE_GATE_REPAIR_WRAPPER_ADDR,
        'dispatch_addr': GBA_BATTLE_GATE_REPAIR_DISPATCH_ADDR,
        'predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR,
        'presenter_addr': GBA_BATTLE_GATE_REPAIR_PRESENTER_ADDR,
        'success_begin_addr': GBA_BATTLE_GATE_REPAIR_SUCCESS_BEGIN_ADDR,
        'gate_state_getter_addr': GBA_BATTLE_GATE_STATE_GETTER_ADDR,
        'gate_state_setter_addr': GBA_BATTLE_GATE_STATE_SETTER_ADDR,
        'gate_state_add_addr': GBA_BATTLE_GATE_STATE_ADD_ADDR,
        'gate_state_cap_table_addr': GBA_BATTLE_GATE_STATE_CAP_TABLE_ADDR,
        'gate_coord_find_addr': GBA_BATTLE_GATE_COORD_FIND_ADDR,
        'gate_coord_callback_addr': GBA_BATTLE_GATE_COORD_CALLBACK_ADDR,
        'gate_state_display_write_addr': GBA_BATTLE_GATE_STATE_DISPLAY_WRITE_ADDR,
        'fail_msg_addr': GBA_BATTLE_GATE_REPAIR_FAIL_MSG_ADDR,
        'gate_coordinate_resolver': gate_coord,
        'gate_overlay_packet': overlay_packet,
        'presenter_packet': presenter_packet,
        'failure_cost_tail': {'ok': True, 'applied': not success, 'cost_delta': 1 if not success else 0, 'native_failure_cost_tail_pending': False},
        'native_presenter_pending': False,
        'native_gate_coordinate_exact_overlay_pending': False,
        'native_failure_cost_tail_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_gate_repair', 'gate_repair_history', record)
    _store_history(state, 'gba_last_battle_gate_repair', 'gba_battle_gate_repair_history', record)
    return record


_GBA_BATTLE_GATE_DIRECTION_FLAG_TABLE_0827E138 = (
    0x00D7, 0x0040, 0x00D8, 0x0057,
    0x002D, 0x0020, 0x0000, 0x0000,
    0x0001, 0x0001, 0x0000, 0xFFFF,
    0xFFFF, 0x0000, 0x0001, 0x0002,
)


def _strict_current_city_work_0200f3ec(state: Any) -> tuple[Any, bytes]:
    battle = _battle(state)
    if battle is None:
        raise ValueError('gate assault requires a materialized BattleState')
    raw = getattr(battle, 'gba_current_city_work_raw', b'')
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    if not isinstance(raw, bytes) or len(raw) != 0x64:
        raise ValueError('gate assault requires exact 0x64-byte current-city-work raw')
    aliases = (
        ('terrain_map_class', 0x0C),
        ('terrain_mode_flag', 0x10),
        ('gate_state_0200f3ec11', 0x11),
    )
    for attr, offset in aliases:
        if hasattr(battle, attr) and int(getattr(battle, attr)) != int(raw[offset]):
            raise ValueError(
                f'gate assault raw/decoded divergence at current-city-work +0x{offset:02X}'
            )
    return battle, raw


def _battle_gate_direction_flag_0803f050(state: Any) -> dict[str, Any]:
    _battle_obj, raw = _strict_current_city_work_0200f3ec(state)
    mode_flag = int(raw[0x10])
    if mode_flag != 0:
        return {
            'addr': GBA_BATTLE_GATE_DIRECTION_FLAG_ADDR,
            'value': 0,
            'mode_flag_0200f3fc': mode_flag,
            'branch': '0x0803f000_zero_early_return',
        }
    packed = int(raw[0x0C])
    index = (packed >> 3) & 0x1F
    if index >= len(_GBA_BATTLE_GATE_DIRECTION_FLAG_TABLE_0827E138):
        raise ValueError(f'0x0803F050 table index {index} exceeds 0x0827E138')
    mask = 0x80 >> (packed & 7)
    table_value = int(_GBA_BATTLE_GATE_DIRECTION_FLAG_TABLE_0827E138[index])
    return {
        'addr': GBA_BATTLE_GATE_DIRECTION_FLAG_ADDR,
        'value': int(table_value & mask),
        'mode_flag_0200f3fc': mode_flag,
        'packed_current_city_work_0c': packed,
        'table_addr': 0x0827E138,
        'table_index': index,
        'table_value_u16': table_value,
        'mask': mask,
        'branch': 'table_bit_test',
    }


def _battle_gate_special_map_predicate_0803efbc(state: Any) -> dict[str, Any]:
    _battle_obj, raw = _strict_current_city_work_0200f3ec(state)
    mode_flag = int(raw[0x10])
    terrain_map_class = int(raw[0x0C])
    value = bool(mode_flag != 0 and 0x16 <= terrain_map_class <= 0x1C)
    return {
        'addr': GBA_BATTLE_GATE_SPECIAL_MAP_PREDICATE_ADDR,
        'value': value,
        'mode_flag_0200f3fc': mode_flag,
        'terrain_map_class_0200f3f8': terrain_map_class,
        'accepted_range': (0x16, 0x1C),
    }


def _strict_battle_class_0805bc24(officer: Any, unit: Any) -> int:
    values: list[tuple[str, int]] = []
    for obj, label, attrs in (
        (officer, 'Officer', ('battle_entry_battle_class', 'battle_class', 'entry_battle_class')),
        (unit, 'BattleUnit', ('entry_battle_class', 'battle_entry_battle_class', 'battle_class')),
    ):
        for attr in attrs:
            if not hasattr(obj, attr):
                continue
            value = int(getattr(obj, attr))
            if value >= 0:
                if value > 5:
                    raise ValueError(f'0x0805BC24 invalid {label}.{attr}={value}')
                values.append((f'{label}.{attr}', value))
        if hasattr(obj, 'battle_runtime_flags1a'):
            flags = int(getattr(obj, 'battle_runtime_flags1a'))
            if flags >= 0:
                decoded = ((flags >> 8) & 0x07) - 1
                if not 0 <= decoded <= 5:
                    raise ValueError(f'0x0805BC24 invalid {label}.battle_runtime_flags1a=0x{flags:04X}')
                values.append((f'{label}.battle_runtime_flags1a', decoded))
    if not values:
        raise ValueError('0x0805BC24 requires a materialized battle class')
    unique = {value for _source, value in values}
    if len(unique) != 1:
        raise ValueError(f'0x0805BC24 battle-class mirrors diverged: {values}')
    return int(values[0][1])


def _strict_mode_ring_rows_0803fe9c(
    state: Any,
    mode: int,
) -> tuple[tuple[Any, Any], ...]:
    battle = _battle(state)
    if battle is None:
        raise ValueError('0x0803FE9C requires a materialized BattleState')
    mode_i = int(mode) & 0xFF
    by_id: dict[int, tuple[Any, Any]] = {}
    next_by_id: dict[int, int] = {}
    referenced: set[int] = set()
    for unit in list(getattr(battle, 'units', ()) or ()):
        officer_id = int(getattr(unit, 'officer_id', -1))
        officer = _find_officer(state, officer_id)
        if officer is None:
            raise ValueError(f'0x0803FE9C unit omits officer {officer_id}')
        if _strict_battle_class_0805bc24(officer, unit) != mode_i:
            continue
        if officer_id < 0 or officer_id in by_id:
            raise ValueError(f'0x0803FE9C invalid/duplicate officer {officer_id}')
        by_id[officer_id] = (officer, unit)
    if not by_id:
        return ()
    for officer_id, (officer, unit) in by_id.items():
        values = []
        for obj, attr in (
            (officer, 'battle_runtime_mode_next_officer_id'),
            (unit, 'mode_next_officer_id'),
        ):
            if not hasattr(obj, attr):
                raise ValueError(f'0x0805A890 omits {attr} for officer {officer_id}')
            value = int(getattr(obj, attr))
            values.append(0xFFFF if value < 0 else value & 0xFFFF)
        if len(set(values)) != 1:
            raise ValueError(f'0x0805A890 mode-next mirrors diverged for {officer_id}: {values}')
        next_id = int(values[0])
        if next_id != 0xFFFF:
            if next_id not in by_id:
                raise ValueError(f'0x0805A890 officer {officer_id} points outside mode {mode_i}')
            referenced.add(next_id)
        next_by_id[officer_id] = next_id
    heads = tuple(officer_id for officer_id in by_id if officer_id not in referenced)
    if len(heads) != 1:
        raise ValueError(f'0x0803FE9C mode {mode_i} requires one head, got {heads}')
    rows: list[tuple[Any, Any]] = []
    seen: set[int] = set()
    current = int(heads[0])
    while current != 0xFFFF:
        if current in seen:
            raise ValueError(f'0x0805A890 mode {mode_i} cycle at {current}')
        seen.add(current)
        rows.append(by_id[current])
        current = int(next_by_id[current])
    if seen != set(by_id):
        raise ValueError(f'0x0803FE9C mode {mode_i} disconnected ring')
    return tuple(rows)


def gba_battle_gate_assault_predicate_0802bdb4(
    state: Any,
    actor_id: int,
    gate_x: int,
    gate_y: int,
) -> dict[str, Any]:
    """Exact executable predicate at ``0x0802BDB4``."""
    actor_id_i = int(actor_id)
    x, y = int(gate_x), int(gate_y)
    if not 0 <= actor_id_i <= 0xFFFF:
        raise ValueError('0x0802BDB4 actor must be u16')
    if not gba_battle_route_valid_cell(x, y):
        raise ValueError(f'0x0802BDB4 gate cell invalid: ({x}, {y})')
    actor = _find_officer(state, actor_id_i)
    unit = _find_battle_unit(state, actor_id_i)
    if actor is None or unit is None:
        raise ValueError(f'0x0802BDB4 requires materialized actor/unit {actor_id_i}')
    _battle_obj, city_raw = _strict_current_city_work_0200f3ec(state)
    side = _battle_unit_side_0805bd18(state, actor, unit)
    terrain_lo = int(_low_layer(state)[gba_battle_cell_index(x, y)]) & 0x0F
    gate_state = int(city_raw[0x11])
    raw_tag = _raw_unit_tag_0805c470(state, actor, unit)
    unit_type = _unit_type_code(actor, unit)
    ax, ay = _unit_xy(state, actor, unit)
    trace: dict[str, Any] = {
        'ok': True,
        'allowed': False,
        'return_value': 0,
        'actor_officer_id': actor_id_i,
        'actor_side_0805bd18': int(side),
        'actor_side_reject_0805bd6c': bool(side == 0),
        'actor_xy': (int(ax), int(ay)),
        'gate_xy': (x, y),
        'terrain_lo': terrain_lo,
        'gate_state_0803eea8': gate_state,
        'raw_tag_0805c470': raw_tag,
        'unit_type_code': unit_type,
        'predicate_addr': GBA_BATTLE_GATE_ASSAULT_PREDICATE_ADDR,
    }
    if side == 0:
        trace['reason'] = '0x0805bd6c_side_0_rejected'
        return trace
    if terrain_lo != 0x0D:
        trace['reason'] = 'clicked_terrain_not_0x0d'
        return trace
    if gate_state == 0:
        trace['reason'] = 'gate_state_zero'
        return trace
    if raw_tag == 0x0F:
        trace['reason'] = 'actor_raw_tag_0x0f_rejected'
        return trace
    if unit_type == GBA_BATTLE_UNIT_TYPE_CATAPULT:
        distance = int(gba_battle_hex_distance(ax, ay, x, y))
        height_gap = abs(_high_layer_metric(state, ax, ay) - _high_layer_metric(state, x, y))
        score = distance * distance + height_gap * height_gap
        trace['catapult_range'] = {
            'hex_distance': distance,
            'height_gap_0803f3a0': height_gap,
            'score': score,
            'accepted_min_exclusive': 0x18,
            'accepted_max_inclusive': 0x34,
        }
        allowed = 0x18 < score <= 0x34
        trace['reason'] = '' if allowed else 'catapult_squared_range_rejected'
    else:
        projected = {'applied': False, 'x': int(ax), 'y': int(ay)}
        if unit_type == GBA_BATTLE_UNIT_TYPE_RAM:
            direction_flag = _battle_gate_direction_flag_0803f050(state)
            direction = 2 if bool(direction_flag['value']) else 6
            projection = gba_battle_project_neighbor(_low_layer(state), ax, ay, direction, mode=1)
            if not bool(projection.get('ok', False)):
                trace['reason'] = 'ram_projection_0803f7f0_failed'
                trace['ram_projection'] = dict(projection)
                return trace
            ax, ay = int(projection['x']), int(projection['y'])
            projected = {
                'applied': True,
                'direction': direction,
                'direction_flag_0803f050': dict(direction_flag),
                'x': ax,
                'y': ay,
            }
        distance = int(gba_battle_hex_distance(ax, ay, x, y))
        trace['contact_range'] = {
            'projected_actor': projected,
            'hex_distance_0802ca2c': distance,
        }
        allowed = distance == 1
        trace['reason'] = '' if allowed else 'adjacent_gate_distance_not_1'
    trace['allowed'] = bool(allowed)
    trace['return_value'] = 1 if allowed else 0
    return trace


def _gate_assault_state_snapshot(state: Any) -> dict[str, Any]:
    battle, city_raw = _strict_current_city_work_0200f3ec(state)
    units: dict[int, tuple[int, int, int, int, int]] = {}
    for unit in list(getattr(battle, 'units', ()) or ()):
        officer_id = int(getattr(unit, 'officer_id', -1))
        officer = _find_officer(state, officer_id)
        if officer is None:
            continue
        units[officer_id] = (
            *_unit_xy(state, officer, unit),
            int(getattr(unit, 'facing', getattr(officer, 'battle_facing', -1))),
            int(getattr(officer, 'battle_runtime_b15', -1)),
            int(getattr(officer, 'battle_runtime_b16', -1)),
        )
    return {
        'runtime_a': bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b''),
        'runtime_b': bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b''),
        'battle_global': bytes(getattr(state, 'gba_global_02013500_raw', b'') or b''),
        'current_city_work': bytes(city_raw),
        'route_work': (
            tuple(getattr(battle, 'route_score_grid', ()) or ()),
            tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
            dict(getattr(battle, 'route_work_snapshot', {}) or {}),
            dict(getattr(battle, 'last_route_build', {}) or {}),
        ),
        'units': units,
        'rng_seed': int(rng.get_seed32()),
    }


def _gate_assault_snapshot_diff(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    def changed(left: bytes, right: bytes) -> tuple[int, ...]:
        if len(left) != len(right):
            return tuple(range(max(len(left), len(right))))
        return tuple(i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1])

    return {
        'runtime_a_changed_offsets': changed(bytes(before['runtime_a']), bytes(after['runtime_a'])),
        'runtime_b_changed_offsets': changed(bytes(before['runtime_b']), bytes(after['runtime_b'])),
        'battle_global_changed_offsets': changed(bytes(before['battle_global']), bytes(after['battle_global'])),
        'current_city_work_changed_offsets': changed(bytes(before['current_city_work']), bytes(after['current_city_work'])),
        'route_work_unchanged': before['route_work'] == after['route_work'],
        'position_facing_unchanged': {
            key: value[:3] for key, value in dict(before['units']).items()
        } == {
            key: value[:3] for key, value in dict(after['units']).items()
        },
        'units_before': dict(before['units']),
        'units_after': dict(after['units']),
        'rng_seed_before': int(before['rng_seed']),
        'rng_seed_after': int(after['rng_seed']),
    }


def _gate_open_tail_0802b800_0802b858(state: Any) -> dict[str, Any]:
    side3_rows: list[dict[str, Any]] = []
    for officer, unit in _strict_mode_ring_rows_0803fe9c(state, 3):
        officer_id = int(getattr(officer, 'id', -1))
        root_id = int(getattr(officer, 'linked_root_officer_id', -1))
        if root_id != officer_id:
            continue
        before, after = _add_runtime_b15_capped100_0805afec(state, officer, 0x0F)
        side3_rows.append({
            'officer_id': officer_id,
            'before_b15': before,
            'after_b15': after,
            'amount': 0x0F,
        })
    side0_rows: list[dict[str, Any]] = []
    for officer, unit in _strict_mode_ring_rows_0803fe9c(state, 0):
        officer_id = int(getattr(officer, 'id', -1))
        root_id = int(getattr(officer, 'linked_root_officer_id', -1))
        if root_id != officer_id:
            continue
        before_value = int(getattr(officer, 'battle_runtime_b15', -1))
        if not 0 <= before_value <= 0xFF:
            raise ValueError(f'0x0802B858 requires runtime-B +0x15 for {officer_id}')
        amount = before_value >> 1
        before, after = _subtract_runtime_b15_0805afa8(state, officer, amount)
        side0_rows.append({
            'officer_id': officer_id,
            'before_b15': before,
            'after_b15': after,
            'subtract': amount,
        })
    return {
        'side3_add_tail_addr': GBA_BATTLE_GATE_OPEN_SIDE3_TAIL_ADDR,
        'side0_half_tail_addr': GBA_BATTLE_GATE_OPEN_SIDE0_TAIL_ADDR,
        'side3_rows': tuple(side3_rows),
        'side0_rows': tuple(side0_rows),
    }


def gba_battle_gate_assault_apply_0802bb14(
    state: Any,
    actor_id: int,
    gate_x: int,
    gate_y: int,
) -> dict[str, Any]:
    """Execute the state-mutating gate damage body at ``0x0802BB14``."""
    actor_id_i = int(actor_id)
    x, y = int(gate_x), int(gate_y)
    actor = _find_officer(state, actor_id_i)
    unit = _find_battle_unit(state, actor_id_i)
    if actor is None or unit is None:
        raise ValueError(f'0x0802BB14 requires materialized actor/unit {actor_id_i}')
    if not gba_battle_route_valid_cell(x, y):
        raise ValueError(f'0x0802BB14 gate cell invalid: ({x}, {y})')
    before = _gate_assault_state_snapshot(state)
    gate_before = int(before['current_city_work'][0x11])
    if gate_before == 0:
        raise ValueError('0x0802BB14 native precondition requires nonzero gate state')
    power_detail = gba_battle_combat_power_core(state, actor_id_i, mode=1)
    if not bool(power_detail.get('ok', False)):
        raise ValueError(f'0x080284DC failed inside 0x0802BB14: {power_detail}')
    power = int(power_detail.get('power', 0)) & 0xFFFF
    unit_type = _unit_type_code(actor, unit)
    random_upper = 0
    random_roll = -1
    arithmetic: dict[str, Any] = {}
    if unit_type in (GBA_BATTLE_UNIT_TYPE_CATAPULT, GBA_BATTLE_UNIT_TYPE_RAM):
        gate200_u16 = (gate_before * 200) & 0xFFFF
        summed_u16 = (gate200_u16 + power) & 0xFFFF
        seed_u16 = ((power * summed_u16) // 100) & 0xFFFF
        divisor = 8 if unit_type == GBA_BATTLE_UNIT_TYPE_CATAPULT else 4
        random_upper = 2
        random_roll = _rand(random_upper)
        damage = (2 * (seed_u16 // divisor + random_roll + 1)) & 0xFFFF
        arithmetic = {
            'gate_times_200_u16': gate200_u16,
            'power_plus_gate_term_u16': summed_u16,
            'seed_u16': seed_u16,
            'divisor': divisor,
        }
        presenter_addr = (
            GBA_BATTLE_CATAPULT_IMPACT_PRESENTER_ADDR
            if unit_type == GBA_BATTLE_UNIT_TYPE_CATAPULT else
            0x0802B750
        )
        branch = 'catapult' if unit_type == GBA_BATTLE_UNIT_TYPE_CATAPULT else 'ram'
    else:
        special_map = _battle_gate_special_map_predicate_0803efbc(state)
        random_upper = 3
        random_roll = _rand(random_upper)
        if bool(special_map['value']):
            damage = (power // 2000 + random_roll + 2) & 0xFFFF
            branch = 'ordinary_special_map'
        else:
            damage = (power // 3000 + random_roll + 1) & 0xFFFF
            branch = 'ordinary_normal_map'
        arithmetic = {'special_map_predicate_0803efbc': dict(special_map)}
        presenter_addr = 0x0803BA50
    shown = min(int(damage), gate_before) * 100
    gate_after = _set_battle_gate_state(state, max(0, gate_before - int(damage)))
    action_end = _consume_linked_root_action_0805c194(state, actor)
    cost_roll = _rand(3)
    cost_delta = cost_roll + 1
    cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, cost_delta)
    gate_open_tail: dict[str, Any] = {}
    if gate_after == 0:
        gate_open_tail = _gate_open_tail_0802b800_0802b858(state)
    after = _gate_assault_state_snapshot(state)
    record = {
        'ok': True,
        'applied': True,
        'family': 'gate_assault_0x0802bb14',
        'actor_officer_id': actor_id_i,
        'actor_name': str(getattr(actor, 'name', actor_id_i)),
        'gate_x': x,
        'gate_y': y,
        'unit_type_code': unit_type,
        'damage_branch': branch,
        'combat_power_u16': power,
        'combat_power_detail': dict(power_detail),
        'damage': int(damage),
        'shown_damage': int(shown),
        'gate_state_before': gate_before,
        'gate_state_after': int(gate_after),
        'damage_random_08071500': {'upper': random_upper, 'roll': random_roll},
        'arithmetic': arithmetic,
        'presenter_addr': int(presenter_addr),
        'gate_state_display_calls': (
            {'addr': GBA_BATTLE_GATE_STATE_DISPLAY_WRITE_ADDR, 'value': int(shown), 'mode': 0},
            {'addr': GBA_BATTLE_GATE_STATE_DISPLAY_WRITE_ADDR, 'value': int(gate_after), 'mode': 1},
        ),
        'action_end_0805c194': dict(action_end),
        'cost_rng_08071500': {'upper': 3, 'roll': int(cost_roll), 'delta': int(cost_delta)},
        'cost_trace': tuple(cost_trace),
        'gate_opened': bool(gate_after == 0),
        'gate_open_visual_addr': GBA_BATTLE_GATE_OPEN_VISUAL_ADDR if gate_after == 0 else 0,
        'gate_open_message_addr': GBA_BATTLE_GATE_OPEN_MESSAGE_ADDR if gate_after == 0 else 0,
        'gate_open_message': '門が開きました' if gate_after == 0 else '',
        'gate_open_tail': dict(gate_open_tail),
        'rng_call_uppers': (int(random_upper), 3),
        'state_diff': _gate_assault_snapshot_diff(before, after),
        'apply_addr': GBA_BATTLE_GATE_ASSAULT_APPLY_ADDR,
        'gate_subtract_addr': GBA_BATTLE_GATE_DAMAGE_SUBTRACT_ADDR,
        'native_presenter_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_gate_assault', 'gate_assault_history', record)
    _store_history(state, 'gba_last_battle_gate_assault', 'gba_battle_gate_assault_history', record)
    return record


def gba_battle_gate_cell_assault_0802bf6c(
    state: Any,
    gate_x: int,
    gate_y: int,
    *,
    selected_officer_id: int | None = None,
) -> dict[str, Any]:
    """Execute clicked-gate wrapper ``0x0802BF6C`` with its native 0/1 return."""
    battle = _battle(state)
    if battle is None:
        raise ValueError('0x0802BF6C requires a materialized BattleState')
    selected = (
        int(getattr(battle, 'current_selected_officer_id', 0xFFFF))
        if selected_officer_id is None else
        int(selected_officer_id)
    )
    if not 0 <= selected <= 0xFFFF or selected == 0xFFFF:
        raise ValueError('0x0802BF6C requires current selected officer 0x0200FA3C')
    before = _gate_assault_state_snapshot(state)
    predicate = gba_battle_gate_assault_predicate_0802bdb4(
        state,
        selected,
        int(gate_x),
        int(gate_y),
    )
    if not bool(predicate['allowed']):
        after = _gate_assault_state_snapshot(state)
        return {
            'ok': True,
            'applied': False,
            'return_value': 0,
            'selected_officer_id': selected,
            'gate_x': int(gate_x),
            'gate_y': int(gate_y),
            'predicate_0802bdb4': dict(predicate),
            'state_diff': _gate_assault_snapshot_diff(before, after),
            'wrapper_addr': GBA_BATTLE_GATE_CELL_ASSAULT_ADDR,
            'apply_addr': GBA_BATTLE_GATE_ASSAULT_APPLY_ADDR,
        }
    apply = gba_battle_gate_assault_apply_0802bb14(
        state,
        selected,
        int(gate_x),
        int(gate_y),
    )
    after = _gate_assault_state_snapshot(state)
    return {
        'ok': True,
        'applied': True,
        'return_value': 1,
        'selected_officer_id': selected,
        'gate_x': int(gate_x),
        'gate_y': int(gate_y),
        'predicate_0802bdb4': dict(predicate),
        'apply_0802bb14': dict(apply),
        'state_diff': _gate_assault_snapshot_diff(before, after),
        'wrapper_addr': GBA_BATTLE_GATE_CELL_ASSAULT_ADDR,
        'apply_addr': GBA_BATTLE_GATE_ASSAULT_APPLY_ADDR,
    }


def _battle_record_name(record: Mapping[str, Any], prefix: str, fallback: str = "?") -> Any:
    name = record.get(f"{prefix}_name")
    return _battle_named_value(name)


def _battle_named_value(value: Any, unknown_key: str = "label.unknown_officer") -> Any:
    if value in ("", None, -1, "?"):
        return t(unknown_key)
    if isinstance(value, int):
        return t(unknown_key)
    if isinstance(value, str) and value.strip().isdigit():
        return t(unknown_key)
    return value


def _battle_action_text(action_key: str) -> str:
    return t(f"battle.action.{action_key}")


def _battle_reason_text(reason: Any) -> str:
    value = str(reason or "").strip()
    if not value:
        return t("battle.result.reason.unknown")
    mapping = {
        "actor_not_found": "battle.result.reason.actor_missing",
        "officer_not_found": "battle.result.reason.actor_missing",
        "selected_officer_not_found": "battle.result.reason.actor_missing",
        "actor_or_target_not_found": "battle.result.reason.target_unavailable",
        "selected_xy_invalid": "battle.result.reason.invalid_position",
        "target_choice_failed": "battle.result.reason.no_target",
        "manual_target_not_available": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_issei": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_assault": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_fire_arrow": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_ranged": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_bombard": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_duel": "battle.result.reason.target_unavailable",
        "manual_target_not_available_for_defection": "battle.result.reason.target_unavailable",
        "manual_cell_not_available_for_fire_stratagem": "battle.result.reason.target_unavailable",
        "manual_cell_not_available_for_rockfall": "battle.result.reason.target_unavailable",
        "no_available_issei_targets": "battle.result.reason.no_target",
        "no_assault_candidate": "battle.result.reason.no_target",
        "no_fire_arrow_candidate": "battle.result.reason.no_target",
        "no_ranged_candidate": "battle.result.reason.no_target",
        "no_bombard_candidate": "battle.result.reason.no_target",
        "no_false_report_candidate": "battle.result.reason.no_target",
        "no_friendly_fire_candidate": "battle.result.reason.no_target",
        "no_confusion_candidate": "battle.result.reason.no_target",
        "no_chain_candidate": "battle.result.reason.no_target",
        "no_fire_stratagem_candidate_cell": "battle.result.reason.no_target",
        "no_rockfall_candidate_cell": "battle.result.reason.no_target",
        "no_duel_candidate": "battle.result.reason.no_target",
        "no_defection_candidate": "battle.result.reason.no_target",
        "target_not_enemy_side": "battle.result.reason.target_unavailable",
        "target_same_side_rejected": "battle.result.reason.target_unavailable",
        "target_siege_unit_loyal": "battle.result.reason.defection_siege",
        "target_ruler_refuses_defection": "battle.result.reason.defection_ruler",
        "target_unit_cannot_defect": "battle.result.reason.defection_forbidden",
        "target_guard_0x0805C290": "battle.result.reason.defection_forbidden",
        "target_has_mole_flag": "battle.result.reason.defection_mole",
        "target_loyalty_above_0x59": "battle.result.reason.defection_loyal",
        "target_gate_failed": "battle.result.reason.target_unavailable",
        "target_0x0805CB4C_gate_failed": "battle.result.reason.target_unavailable",
        "target_battle_class_0_or_3_rejected": "battle.result.reason.target_unavailable",
        "target_gate_ok": "battle.result.reason.unknown",
        "already_in_confusion_status": "battle.result.reason.already_affected",
        "already_in_chain_status": "battle.result.reason.already_affected",
        "actor_delegated_rejected": "battle.result.reason.actor_unavailable",
        "no_0x0804DE9C_bit26_capable_member": "battle.result.reason.capability_missing",
        "no_fire_on_actor_cell_0x0805C614_false": "battle.result.reason.no_fire",
        "predicate_failed": "battle.result.reason.action_unavailable",
        "taunt_unavailable": "battle.result.reason.action_unavailable",
        "assault_not_allowed": "battle.result.reason.action_unavailable",
        "fire_arrow_not_allowed": "battle.result.reason.action_unavailable",
        "cooperative_not_allowed": "battle.result.reason.action_unavailable",
        "availability_failed": "battle.result.reason.action_unavailable",
        "fire_stratagem_cell_not_allowed": "battle.result.reason.cell_unavailable",
        "rockfall_cell_not_allowed": "battle.result.reason.cell_unavailable",
        "no_target_hit_by_rockfall": "battle.result.reason.no_effect_target",
        "no_family0_hazard_marker_at_cell": "battle.result.reason.no_trap",
        "damage_apply_failed": "battle.result.reason.damage_failed",
    }
    if value in mapping:
        return t(mapping[value])
    if "xy_invalid" in value or value in ("invalid_cell", "cell_invalid", "direction_invalid"):
        return t("battle.result.reason.invalid_position")
    if "capable_member" in value or "capability" in value or "capable" in value:
        return t("battle.result.reason.capability_missing")
    if "no_local_enemy_targets" in value or "no_target" in value or value.startswith("candidate_"):
        return t("battle.result.reason.no_target")
    if "target" in value and (
        "not" in value or "rejected" in value or "forbidden" in value or "failed" in value or "unavailable" in value
    ):
        return t("battle.result.reason.target_unavailable")
    if "cell" in value and (
        "not" in value or "invalid" in value or "missing" in value or "unavailable" in value or "forbidden" in value
    ):
        return t("battle.result.reason.cell_unavailable")
    if "trap" in value:
        return t("battle.result.reason.no_trap")
    if "fire" in value and value.startswith("no_"):
        return t("battle.result.reason.no_fire")
    if "damage" in value:
        return t("battle.result.reason.damage_failed")
    if "chance" in value or "roll_failed" in value:
        return t("battle.result.reason.chance_failed")
    if "not_allowed" in value or "forbidden" in value or "unavailable" in value or "gate_failed" in value:
        return t("battle.result.reason.action_unavailable")
    if "already" in value:
        return t("battle.result.reason.already_affected")
    return t("battle.result.reason.unknown")


def _battle_action_line(record: Mapping[str, Any], action_key: str, *, target: Any | None = None, cell: bool = False) -> str:
    actor = _battle_record_name(record, "actor", record.get("selected_name", record.get("selected_officer_id", "?")))
    action = _battle_action_text(action_key)
    success = bool(record.get("success", record.get("ok", False)))
    if cell:
        x = record.get("target_x", record.get("x", "?"))
        y = record.get("target_y", record.get("y", "?"))
        key = "battle.result.cell_success" if success else "battle.result.cell_failed"
        return t(key, actor=actor, action=action, x=x, y=y)
    if target is None:
        target = _battle_record_name(record, "target", "")
    if target not in ("", None, -1, "?"):
        key = "battle.result.target_success" if success else "battle.result.target_failed"
        return t(key, actor=actor, action=action, target=target)
    key = "battle.result.action_success" if success else "battle.result.action_failed"
    return t(key, actor=actor, action=action)


def _append_block_reason(lines: list[str], record: Mapping[str, Any]) -> None:
    if record.get("blocked_reason"):
        lines.append(t("battle.result.reason", reason=_battle_reason_text(record.get("blocked_reason"))))


def _append_troop_delta(
    lines: list[str],
    record: Mapping[str, Any],
    target: Any,
    *,
    before_key: str = "target_troops_before",
    after_key: str = "target_troops_after",
    loss_key: str = "target_loss",
) -> None:
    if before_key not in record and after_key not in record:
        return
    before = int(record.get(before_key, 0) or 0)
    after = int(record.get(after_key, before) or 0)
    loss = int(record.get(loss_key, max(0, before - after)) or 0)
    success = bool(record.get("success", record.get("ok", False)))
    if not success and before == 0 and after == 0 and loss == 0:
        return
    if target in ("", None, -1, "?") and before == 0 and after == 0 and loss == 0:
        return
    if target in ("", None, -1, "?"):
        target = t("label.target")
    lines.append(t("battle.result.troops", target=target, before=before, after=after, loss=loss))


def _append_morale_delta(lines: list[str], record: Mapping[str, Any], target: Any) -> None:
    if "target_morale_before" in record or "target_morale_after" in record:
        lines.append(t(
            "battle.result.morale",
            target=target,
            before=int(record.get("target_morale_before", 0) or 0),
            after=int(record.get("target_morale_after", 0) or 0),
        ))
    actor = _battle_record_name(record, "actor")
    if "actor_morale_before" in record or "actor_morale_after" in record:
        before = int(record.get("actor_morale_before", 0) or 0)
        after = int(record.get("actor_morale_after", before) or 0)
        if before != after:
            lines.append(t("battle.result.morale", target=actor, before=before, after=after))


def format_gba_battle_fire_clear_result(record: Mapping[str, Any]) -> str:
    lines = [_battle_action_line(record, "fire_clear", cell=True)]
    _append_block_reason(lines, record)
    x = record.get("x", "?")
    y = record.get("y", "?")
    if bool(record.get("success", False)):
        lines.append(t("battle.result.fire_cleared", x=x, y=y))
    elif not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


def format_gba_battle_gate_repair_result(record: Mapping[str, Any]) -> str:
    lines = [_battle_action_line(record, "gate_repair")]
    _append_block_reason(lines, record)
    if "gate_state_before" in record or "gate_state_after" in record:
        lines.append(t(
            "battle.result.gate",
            before=record.get("gate_state_before", "?"),
            after=record.get("gate_state_after", "?"),
            cap=record.get("gate_cap", "?"),
        ))
    elif not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Ranged / catapult enemy-target helpers (v48)
# ---------------------------------------------------------------------------


def _unit_terrain_tag(state: Any, officer: Any, unit: Any | None = None) -> int:
    x, y = _unit_xy(state, officer, unit)
    if not gba_battle_route_valid_cell(x, y):
        return 0
    low = _low_layer(state)
    return int(low[gba_battle_cell_index(x, y)]) & 0x0F


def _terrain_mix_between_units(state: Any, actor: Any, target: Any) -> int:
    ax, ay = _unit_xy(state, actor, _find_battle_unit(state, int(getattr(actor, 'id', -1))))
    tx, ty = _unit_xy(state, target, _find_battle_unit(state, int(getattr(target, 'id', -1))))
    return abs(_high_layer_metric(state, ax, ay) - _high_layer_metric(state, tx, ty))


def gba_battle_contact_distance(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x0802CB60`` contact/ranged relation distance surface."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'relation': 0xFFFF, 'reason': 'actor_or_target_not_found', 'contact_distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR}
    ax, ay = _unit_xy(state, actor, _find_battle_unit(state, int(actor_id)))
    tx, ty = _unit_xy(state, target, _find_battle_unit(state, int(target_id)))
    if not (gba_battle_route_valid_cell(ax, ay) and gba_battle_route_valid_cell(tx, ty)):
        return {'ok': False, 'relation': 0xFFFF, 'reason': 'actor_or_target_xy_invalid', 'contact_distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR}
    relation = gba_battle_hex_distance(ax, ay, tx, ty)
    return {
        'ok': True,
        'relation': int(relation),
        'actor_xy': (ax, ay),
        'target_xy': (tx, ty),
        'contact_distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR,
        'siege_subcell_projection_pending': False,
    }


def _ranged_leaf_same_band_allowed(unit_code: int, relation: int) -> bool:
    if int(unit_code) in (GBA_BATTLE_UNIT_TYPE_XBOW, GBA_BATTLE_UNIT_TYPE_AUTO_XBOW):
        return int(relation) <= 3
    if int(unit_code) == GBA_BATTLE_UNIT_TYPE_STRONG_XBOW:
        return int(relation) <= 4
    return False


def _ranged_leaf_height_allowed(unit_code: int, relation: int, terrain_mix: int) -> bool:
    dist2 = int(relation) * int(relation) + int(terrain_mix) * int(terrain_mix)
    if int(unit_code) == GBA_BATTLE_UNIT_TYPE_XBOW:
        return dist2 <= 0x3D
    if int(unit_code) == GBA_BATTLE_UNIT_TYPE_STRONG_XBOW:
        return dist2 <= 0x55
    if int(unit_code) == GBA_BATTLE_UNIT_TYPE_AUTO_XBOW:
        return dist2 <= 0x48
    return False


def gba_battle_ranged_availability(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled enemy-menu index 2 availability, native ``0x0802C1E4``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'availability_addr': GBA_BATTLE_RANGED_AVAILABILITY_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    unit_code = _unit_type_code(actor, actor_unit)
    if unit_code not in GBA_BATTLE_RANGED_UNIT_TYPES:
        return {'ok': True, 'allowed': False, 'reason': 'actor_not_xbow_strong_auto', 'actor_unit_type': unit_code, 'availability_addr': GBA_BATTLE_RANGED_AVAILABILITY_ADDR}
    relation_d = gba_battle_contact_distance(state, int(actor_id), int(target_id))
    relation = int(relation_d.get('relation', 0xFFFF) or 0xFFFF)
    actor_tag = _unit_terrain_tag(state, actor, actor_unit)
    target_tag = _unit_terrain_tag(state, target, target_unit)
    if actor_tag == 15:
        allowed = False
        reason = 'actor_tag_15_forbidden'
    elif _is_naval_battle(state):
        allowed = _ranged_leaf_same_band_allowed(unit_code, relation)
        reason = 'naval_relation_leaf' if allowed else 'naval_relation_out_of_range'
    else:
        same_band = (actor_tag == 10 and target_tag == 10) or (actor_tag not in (10, 15) and target_tag not in (10, 15))
        terrain_mix = _terrain_mix_between_units(state, actor, target)
        if same_band:
            allowed = _ranged_leaf_same_band_allowed(unit_code, relation)
            reason = 'same_band_relation_leaf' if allowed else 'same_band_relation_out_of_range'
        else:
            allowed = _ranged_leaf_height_allowed(unit_code, relation, terrain_mix)
            reason = 'height_relation_leaf' if allowed else 'height_relation_out_of_range'
    terrain_mix = _terrain_mix_between_units(state, actor, target)
    return {
        'ok': True,
        'allowed': bool(allowed),
        'reason': reason,
        'actor_unit_type': unit_code,
        'actor_tag': actor_tag,
        'target_tag': target_tag,
        'relation': relation,
        'terrain_mix': terrain_mix,
        'dist2': relation * relation + terrain_mix * terrain_mix,
        'distance_detail': relation_d,
        'availability_addr': GBA_BATTLE_RANGED_AVAILABILITY_ADDR,
    }


def gba_battle_catapult_availability(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled enemy-menu index 6 availability, native ``0x0802C560``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'availability_addr': GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    unit_code = _unit_type_code(actor, actor_unit)
    if _is_naval_battle(state):
        return {'ok': True, 'allowed': False, 'reason': 'naval_battle_forbidden', 'actor_unit_type': unit_code, 'availability_addr': GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR}
    if unit_code != GBA_BATTLE_UNIT_TYPE_CATAPULT:
        return {'ok': True, 'allowed': False, 'reason': 'actor_not_catapult', 'actor_unit_type': unit_code, 'availability_addr': GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR}
    relation_d = gba_battle_contact_distance(state, int(actor_id), int(target_id))
    relation = int(relation_d.get('relation', 0xFFFF) or 0xFFFF)
    target_tag = _unit_terrain_tag(state, target, target_unit)
    terrain_mix = _terrain_mix_between_units(state, actor, target)
    if target_tag not in (10, 15):
        allowed = 3 <= relation <= 6
        reason = 'open_band_relation_3_6' if allowed else 'open_band_relation_out_of_range'
    else:
        dist2 = relation * relation + terrain_mix * terrain_mix
        allowed = 9 < dist2 <= 0x62
        reason = 'height_dist2_10_0x62' if allowed else 'height_dist2_out_of_range'
    return {
        'ok': True,
        'allowed': bool(allowed),
        'reason': reason,
        'actor_unit_type': unit_code,
        'target_tag': target_tag,
        'relation': relation,
        'terrain_mix': terrain_mix,
        'dist2': relation * relation + terrain_mix * terrain_mix,
        'distance_detail': relation_d,
        'availability_addr': GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR,
    }


def _u16_isqrt_08070fb0(value: int) -> int:
    """Exact numeric result of ``0x08070FB0(u16)``."""
    return math.isqrt(int(value) & 0xFFFF) & 0xFFFF


def _u16_muldiv_0807104c(value: int, multiplier: int, divisor: int) -> int:
    """Exact ``0x0807104C(u16,u16,u16)`` multiply/divide result."""
    value_i = int(value) & 0xFFFF
    multiplier_i = int(multiplier) & 0xFFFF
    divisor_i = int(divisor) & 0xFFFF
    if divisor_i == 0:
        return 0xFFFF
    return ((value_i * multiplier_i) // divisor_i) & 0xFFFF


def gba_battle_ranged_score_core(state: Any, officer_id: int, *, mode: int = 0) -> dict[str, Any]:
    """Modeled shared ranged/bombard score core, native ``0x08029F04``.

    The arithmetic shape is exact.  The collector terms are sourced from the
    modeled linked-officer unit data used by the battle UI and damage helpers.
    """
    off = _find_officer(state, int(officer_id))
    unit = _find_battle_unit(state, int(officer_id))
    if off is None:
        return {'ok': False, 'score': 1, 'reason': 'officer_not_found', 'score_core_addr': GBA_BATTLE_RANGED_SCORE_CORE_ADDR}
    officer_count = max(1, _unit_officer_count(state, off))
    unit_code = _unit_type_code(off, unit)
    if int(mode) == 0:
        # Native 0x0804DB1C is not fully named yet.  Use the linked officers'
        # archer skill bucket as a stable mirror and keep the source pending.
        archers_sum = sum(max(0, int(getattr(member, 'archers', 0))) for member in _linked_member_officers(state, off))
        stat_count = max(0, archers_sum // max(1, officer_count * 25))
        stat_term = 225 * stat_count
    else:
        stat_count = 0
        stat_term = 0
    b14, b15 = _morale_training_terms(off, unit)
    morale_term = b14 + (b15 // 2)
    group_term = (_unit_group_stat_sum(state, off) // officer_count) // 3
    s0, s1 = _status_terms(off)
    status_term = s0 + s1
    avg_term = (morale_term + stat_term + group_term + status_term) // 2
    troops = _troops(state, off, unit)
    score = (avg_term * troops) // 1600 + 1
    return {
        'ok': True,
        'score': max(1, int(score)),
        'mode': int(mode),
        'officer_id': int(officer_id),
        'unit_type_code': unit_code,
        'officer_count': officer_count,
        'troops': troops,
        'stat_count': stat_count,
        'stat_term': stat_term,
        'morale_term': morale_term,
        'group_term': group_term,
        'status_term': status_term,
        'avg_term': avg_term,
        'score_core_addr': GBA_BATTLE_RANGED_SCORE_CORE_ADDR,
        'native_stat_collector_pending': False,
        'native_group_collector_pending': False,
    }


def gba_battle_ranged_damage_core(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x0802A06C(actor,target)`` ranged damage core."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'damage': 0, 'reason': 'actor_or_target_not_found', 'damage_core_addr': GBA_BATTLE_RANGED_DAMAGE_CORE_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    relation = int(gba_battle_contact_distance(state, int(actor_id), int(target_id)).get('relation', 0) or 0)
    actor_tag = _unit_terrain_tag(state, actor, actor_unit)
    target_tag = _unit_terrain_tag(state, target, target_unit)
    terrain_mix = _terrain_mix_between_units(state, actor, target)
    if _is_naval_battle(state):
        base = 225 * (relation + 1)
        base_reason = 'naval_relation_base'
    elif (actor_tag == 10 and target_tag == 10) or (actor_tag not in (10, 15) and target_tag not in (10, 15)):
        base = 225 * (relation + 1)
        base_reason = 'same_band_relation_base'
    else:
        base = 225 * (((relation * relation + terrain_mix * terrain_mix) // 11) + 1)
        base_reason = 'height_mix_base'
    actor_score = gba_battle_ranged_score_core(state, int(actor_id), mode=0)
    target_score = gba_battle_ranged_score_core(state, int(target_id), mode=0)
    target_troops = _troops(state, target, target_unit)
    denominator_input_u16 = (
        int(target_troops) - int(target_score.get('score', 0) or 0)
    ) & 0xFFFF
    den = _u16_isqrt_08070fb0(denominator_input_u16)
    temp = _u16_muldiv_0807104c(
        int(actor_score.get('score', 1) or 1),
        int(base),
        den,
    )
    matchup = int(gba_battle_matchup_modifier(state, int(target_id), int(actor_id)).get('modifier', 0) or 0)
    temp = _u16_muldiv_0807104c(temp, 6, matchup + 2)
    actor_unit_code = _unit_type_code(actor, actor_unit)
    strong_bonus = actor_unit_code == GBA_BATTLE_UNIT_TYPE_STRONG_XBOW
    auto_bonus = actor_unit_code == GBA_BATTLE_UNIT_TYPE_AUTO_XBOW
    if strong_bonus:
        temp = _u16_muldiv_0807104c(temp, 3, 2)
    if auto_bonus:
        temp = (temp * 3) & 0xFFFF
    rand40 = _rand(40) + 80
    damage = (_u16_muldiv_0807104c(temp, rand40, 100) + 10) & 0xFFFF
    return {
        'ok': True,
        'damage': max(0, int(damage)),
        'base': int(base),
        'base_reason': base_reason,
        'relation': relation,
        'terrain_mix': terrain_mix,
        'actor_tag': actor_tag,
        'target_tag': target_tag,
        'actor_score': actor_score,
        'target_score': target_score,
        'target_troops': target_troops,
        'denominator_input_u16': denominator_input_u16,
        'denominator': den,
        'matchup_modifier': matchup,
        'temp_after_modifiers': int(temp),
        'rand40_plus_80': rand40,
        'strong_xbow_bonus': strong_bonus,
        'auto_xbow_bonus': auto_bonus,
        'damage_core_addr': GBA_BATTLE_RANGED_DAMAGE_CORE_ADDR,
        'u16_isqrt_addr': GBA_BATTLE_U16_ISQRT_ADDR,
        'u16_muldiv_addr': GBA_BATTLE_U16_MULDIV_ADDR,
    }


def gba_battle_catapult_damage_core(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x0802B4F8(actor,target)`` direct-hit damage core."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'damage_core': 0, 'reason': 'actor_or_target_not_found', 'damage_core_addr': GBA_BATTLE_CATAPULT_DAMAGE_CORE_ADDR}
    target_unit = _find_battle_unit(state, int(target_id))
    target_tag = _unit_terrain_tag(state, target, target_unit)
    base = 300
    if target_tag == 10:
        base += 50
    elif target_tag == 15:
        base -= 50
    actor_score = gba_battle_ranged_score_core(state, int(actor_id), mode=1)
    target_score = gba_battle_ranged_score_core(state, int(target_id), mode=1)
    target_troops = _troops(state, target, target_unit)
    denominator_input_u16 = (
        int(target_troops) - int(target_score.get('score', 0) or 0)
    ) & 0xFFFF
    den = _u16_isqrt_08070fb0(denominator_input_u16)
    temp = _u16_muldiv_0807104c(
        int(actor_score.get('score', 1) or 1),
        int(base),
        den,
    )
    matchup = int(gba_battle_matchup_modifier(state, int(target_id), int(actor_id)).get('modifier', 0) or 0)
    temp = _u16_muldiv_0807104c(temp, 6, matchup + 1)
    rand40 = _rand(40) + 80
    damage_core = (_u16_muldiv_0807104c(temp, rand40, 100) + 10) & 0xFFFF
    return {
        'ok': True,
        'damage_core': max(0, int(damage_core)),
        'base': int(base),
        'target_tag': target_tag,
        'actor_score': actor_score,
        'target_score': target_score,
        'target_troops': target_troops,
        'denominator_input_u16': denominator_input_u16,
        'denominator': den,
        'matchup_modifier': matchup,
        'temp_after_modifiers': int(temp),
        'rand40_plus_80': rand40,
        'damage_core_addr': GBA_BATTLE_CATAPULT_DAMAGE_CORE_ADDR,
        'u16_isqrt_addr': GBA_BATTLE_U16_ISQRT_ADDR,
        'u16_muldiv_addr': GBA_BATTLE_U16_MULDIV_ADDR,
    }


def _auto_ranged_candidate_score(state: Any, actor_id: int, target_id: int, *, family: str, availability: Mapping[str, Any]) -> dict[str, Any]:
    target = _find_officer(state, int(target_id))
    target_unit = _find_battle_unit(state, int(target_id))
    troops = _troops(state, target, target_unit) if target is not None else 0
    cell_gate = bool(availability.get('allowed', False))
    if not cell_gate:
        return {
            'ok': True,
            'score': 0,
            'reason': 'ranged_cell_bitset_test_failed',
            'target_runtime_b12_troops': int(troops),
            'family': str(family),
            'availability': dict(availability),
            'prepass_addr': GBA_BATTLE_RANGED_TARGET_PREPASS_ADDR,
            'cell_bitset_test_addr': GBA_BATTLE_RANGED_CELL_BITSET_TEST_ADDR,
        }
    if str(family) == 'catapult':
        score = int(troops) + 10
        return {
            'ok': True,
            'score': int(score),
            'reason': 'auto_catapult_score_08023cc4',
            'target_runtime_b12_troops': int(troops),
            'family': 'catapult',
            'availability': dict(availability),
            'picker_addr': GBA_BATTLE_AUTO_CATAPULT_TARGET_PICKER_ADDR,
            'score_callback_addr': GBA_BATTLE_AUTO_CATAPULT_SCORE_CALLBACK_ADDR,
            'prepass_addr': GBA_BATTLE_RANGED_TARGET_PREPASS_ADDR,
            'cell_bitset_test_addr': GBA_BATTLE_RANGED_CELL_BITSET_TEST_ADDR,
        }
    if int(troops) < 500:
        return {
            'ok': True,
            'score': 0,
            'reason': 'target_runtime_b12_lt_500',
            'target_runtime_b12_troops': int(troops),
            'troop_floor': 500,
            'family': 'ranged',
            'availability': dict(availability),
            'picker_addr': GBA_BATTLE_AUTO_SHOOT_TARGET_PICKER_ADDR,
            'score_callback_addr': GBA_BATTLE_AUTO_SHOOT_SCORE_CALLBACK_ADDR,
            'prepass_addr': GBA_BATTLE_RANGED_TARGET_PREPASS_ADDR,
            'cell_bitset_test_addr': GBA_BATTLE_RANGED_CELL_BITSET_TEST_ADDR,
        }
    return {
        'ok': True,
        'score': int(troops),
        'reason': 'auto_shoot_score_08023c54',
        'target_runtime_b12_troops': int(troops),
        'troop_floor': 500,
        'family': 'ranged',
        'availability': dict(availability),
        'picker_addr': GBA_BATTLE_AUTO_SHOOT_TARGET_PICKER_ADDR,
        'score_callback_addr': GBA_BATTLE_AUTO_SHOOT_SCORE_CALLBACK_ADDR,
        'prepass_addr': GBA_BATTLE_RANGED_TARGET_PREPASS_ADDR,
        'cell_bitset_test_addr': GBA_BATTLE_RANGED_CELL_BITSET_TEST_ADDR,
    }


def _battle_target_candidates_for_family(state: Any, actor_id: int, *, family: str) -> tuple[dict[str, Any], ...]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return ()
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    if int(actor_side) < 0:
        return ()
    out: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        x, y = _unit_xy(state, off, unit)
        if not gba_battle_route_valid_cell(x, y) or _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        av = gba_battle_catapult_availability(state, int(actor_id), tid) if family == 'catapult' else gba_battle_ranged_availability(state, int(actor_id), tid)
        if not bool(av.get('allowed', False)):
            continue
        auto_score = _auto_ranged_candidate_score(state, int(actor_id), tid, family=family, availability=av)
        out.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(side),
            'strength': _unit_strength(state, off, unit),
            'runtime_b12_troops': _troops(state, off, unit),
            'relation': int(av.get('relation', 0) or 0),
            'terrain_mix': int(av.get('terrain_mix', 0) or 0),
            'availability': av,
            'auto_target_score': int(auto_score.get('score', 0) or 0),
            'auto_target_score_detail': auto_score,
            'candidate_index': len(out),
        })
    return tuple(out)


def gba_battle_ranged_targets(state: Any, actor_id: int, *, catapult: bool = False) -> dict[str, Any]:
    family = 'catapult' if bool(catapult) else 'ranged'
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': family, 'candidates': ()}
    actor_unit = _find_battle_unit(state, int(actor_id))
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return {'ok': True, 'reason': 'battle_side_unmaterialized', 'family': family, 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'actor_side': int(actor_side), 'candidates': (), 'candidate_count': 0}
    av0 = gba_battle_catapult_availability if family == 'catapult' else gba_battle_ranged_availability
    candidates = _battle_target_candidates_for_family(state, int(actor_id), family=family)
    return {
        'ok': True,
        'family': family,
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'actor_unit_type': _unit_type_code(actor, actor_unit),
        'candidate_count': len(candidates),
        'candidates': candidates,
        'availability_addr': GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR if family == 'catapult' else GBA_BATTLE_RANGED_AVAILABILITY_ADDR,
        'target_filter_helper': av0.__name__,
    }


def _choose_ranged_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) >= 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual_invalid', 'manual_target_not_available_for_family'
    if not candidates:
        return None, 'none', 'no_available_targets'
    scored = [dict(cand) for cand in candidates if int(cand.get('auto_target_score', 0) or 0) > 0]
    if not scored:
        return None, 'auto_ranged_no_positive_score', 'no_auto_ranged_candidate'
    best = scored[0]
    for cand in scored[1:]:
        if int(cand.get('auto_target_score', 0) or 0) > int(best.get('auto_target_score', 0) or 0):
            best = cand
    detail = dict(best.get('auto_target_score_detail', {}) or {})
    picker_addr = int(detail.get('picker_addr', 0) or 0)
    selected_by = 'auto_08024898_argmax' if picker_addr == GBA_BATTLE_AUTO_CATAPULT_TARGET_PICKER_ADDR else 'auto_0802484c_argmax'
    return best, selected_by, ''


def gba_battle_apply_ranged_attack(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'reason': 'actor_or_target_not_found', 'apply_addr': GBA_BATTLE_RANGED_APPLY_ADDR}
    av = gba_battle_ranged_availability(state, int(actor_id), int(target_id))
    damage_d = gba_battle_ranged_damage_core(state, int(actor_id), int(target_id))
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    target_x, target_y = _unit_xy(state, target, target_unit)
    target_before = _troops(state, target, target_unit)
    loss, target_after = _subtract_runtime_b12(state, target, target_unit, int(damage_d.get('damage', 0) or 0))
    defeat_tail = {
        'ok': True,
        'defeated': False,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_defeat_apply_presenter_pending': False,
    }
    if target_after == 0:
        destination_mode = _battle_unit_class_0805bc24(actor, actor_unit)
        if destination_mode < 0:
            raise ValueError('0x0802A538 target defeat branch requires actor battle class')
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            int(target_id),
            destination_mode=destination_mode,
            r2=1,
            r3=0,
            reason='ranged_after_hit',
            family='ranged_xbow_0x0802A539',
        )
    action_end = _consume_linked_root_action_0805c194(state, actor)
    cost_delta = _rand(3) + 1
    cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, cost_delta)
    record = GbaBattleRangedRecord(
        ok=True,
        family='ranged_xbow_0x0802A539',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        target_x=target_x,
        target_y=target_y,
        relation=int(av.get('relation', 0) or 0),
        terrain_mix=int(av.get('terrain_mix', 0) or 0),
        actor_unit_type=_unit_type_code(actor, actor_unit),
        target_tag=int(av.get('target_tag', 0) or 0),
        damage=int(damage_d.get('damage', 0) or 0),
        damage_core=int(damage_d.get('damage', 0) or 0),
        target_troops_before=target_before,
        target_troops_after=target_after,
        target_loss=loss,
        target_defeated=target_after == 0,
        actor_cost_delta=cost_delta,
        score_detail=dict(damage_d.get('actor_score', {}) or {}),
        damage_detail={**dict(damage_d), 'action_end_0805c194': action_end, 'actor_cost_trace': tuple(cost_trace), 'after_hit_tail': {'after_hit_tail_addr': GBA_BATTLE_RANGED_AFTER_HIT_TAIL_ADDR, 'defeat_tail': defeat_tail}},
        availability_detail={**dict(av), 'handler_does_not_repeat_availability_gate': True},
        apply_addr=GBA_BATTLE_RANGED_APPLY_ADDR,
        damage_core_addr=GBA_BATTLE_RANGED_DAMAGE_CORE_ADDR,
        availability_addr=GBA_BATTLE_RANGED_AVAILABILITY_ADDR,
        native_presenter_animation_pending=False,
        native_after_hit_tail_pending=False,
        native_defeat_apply_presenter_pending=False,
    ).as_dict()
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_apply_catapult_bombard(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'reason': 'actor_or_target_not_found', 'apply_addr': GBA_BATTLE_CATAPULT_APPLY_ADDR}
    av = gba_battle_catapult_availability(state, int(actor_id), int(target_id))
    damage_d = gba_battle_catapult_damage_core(state, int(actor_id), int(target_id))
    damage_core = int(damage_d.get('damage_core', 0) or 0)
    damage = (damage_core + 200) & 0xFFFF
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    target_x, target_y = _unit_xy(state, target, target_unit)
    target_before = _troops(state, target, target_unit)
    loss, target_after = _subtract_runtime_b12(state, target, target_unit, damage)
    defeat_tail = {
        'ok': True,
        'defeated': False,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_defeat_apply_presenter_pending': False,
    }
    if target_after == 0:
        destination_mode = _battle_unit_class_0805bc24(actor, actor_unit)
        if destination_mode < 0:
            raise ValueError('0x0802B620 target defeat branch requires actor battle class')
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            int(target_id),
            destination_mode=destination_mode,
            r2=1,
            r3=0,
            reason='catapult_after_hit',
            family='catapult_bombard_0x0802B621',
        )
    action_end = _consume_linked_root_action_0805c194(state, actor)
    cost_delta = _rand(3) + 1
    cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, cost_delta)
    record = GbaBattleRangedRecord(
        ok=True,
        family='catapult_bombard_0x0802B621',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        target_x=target_x,
        target_y=target_y,
        relation=int(av.get('relation', 0) or 0),
        terrain_mix=int(av.get('terrain_mix', 0) or 0),
        actor_unit_type=_unit_type_code(actor, actor_unit),
        target_tag=int(av.get('target_tag', 0) or 0),
        damage=damage,
        damage_core=damage_core,
        target_troops_before=target_before,
        target_troops_after=target_after,
        target_loss=loss,
        target_defeated=target_after == 0,
        actor_cost_delta=cost_delta,
        score_detail=dict(damage_d.get('actor_score', {}) or {}),
        damage_detail={**dict(damage_d), 'damage_plus_200_u16': damage, 'action_end_0805c194': action_end, 'actor_cost_trace': tuple(cost_trace), 'after_hit_tail': {'impact_presenter_addr': GBA_BATTLE_CATAPULT_IMPACT_PRESENTER_ADDR, 'defeat_tail': defeat_tail}},
        availability_detail={**dict(av), 'handler_does_not_repeat_availability_gate': True},
        apply_addr=GBA_BATTLE_CATAPULT_APPLY_ADDR,
        damage_core_addr=GBA_BATTLE_CATAPULT_DAMAGE_CORE_ADDR,
        availability_addr=GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR,
        native_presenter_animation_pending=False,
        native_after_hit_tail_pending=False,
        native_defeat_apply_presenter_pending=False,
    ).as_dict()
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_ranged_or_bombard_attack_shell(state: Any, actor_id: int, *, target_id: int | None = None, catapult: bool = False) -> dict[str, Any]:
    family = 'catapult' if bool(catapult) else 'ranged'
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_ranged_targets(state, int(actor_id), catapult=bool(catapult))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_ranged_target(candidates, target_id)
    if cand is None:
        record = GbaBattleRangedRecord(
            ok=False,
            family=family,
            actor_officer_id=int(actor_id),
            actor_name=name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
            apply_addr=GBA_BATTLE_CATAPULT_APPLY_ADDR if family == 'catapult' else GBA_BATTLE_RANGED_APPLY_ADDR,
            damage_core_addr=GBA_BATTLE_CATAPULT_DAMAGE_CORE_ADDR if family == 'catapult' else GBA_BATTLE_RANGED_DAMAGE_CORE_ADDR,
            availability_addr=GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR if family == 'catapult' else GBA_BATTLE_RANGED_AVAILABILITY_ADDR,
        ).as_dict()
        record['catapult'] = bool(catapult)
        if target_id is not None:
            target = _find_officer(state, int(target_id))
            target_unit = _find_battle_unit(state, int(target_id))
            record['target_officer_id'] = int(target_id)
            record['target_name'] = str(getattr(target, 'name', target_id)) if target is not None else str(target_id)
            if target is not None:
                tx, ty = _unit_xy(state, target, target_unit)
                record['target_x'] = tx
                record['target_y'] = ty
        return record
    target_id_i = int(cand.get('officer_id', -1))
    result = gba_battle_apply_catapult_bombard(state, int(actor_id), target_id_i) if family == 'catapult' else gba_battle_apply_ranged_attack(state, int(actor_id), target_id_i)
    if isinstance(result, dict):
        result = dict(result)
        result.setdefault('actor_officer_id', int(actor_id))
        result.setdefault('actor_name', name)
        result.setdefault('target_officer_id', target_id_i)
        result.setdefault('target_name', cand.get('name', cand.get('target_name', target_id_i)))
        result.setdefault('target_x', int(cand.get('x', -1)))
        result.setdefault('target_y', int(cand.get('y', -1)))
        if not bool(result.get('ok', False)) and result.get('reason') and not result.get('blocked_reason'):
            result['blocked_reason'] = str(result.get('reason'))
        result['selected_by'] = selected_by
        result['candidates'] = candidates
        result['catapult'] = bool(catapult)
    return result


# ---------------------------------------------------------------------------
# Direct assault helpers (v50, 突撃)
# ---------------------------------------------------------------------------


def _effective_martial(officer: Any) -> int:
    try:
        return max(0, int(getattr(officer, 'effective_martial')))
    except Exception:
        return max(0, int(getattr(officer, 'martial', 0)))


def _sum_effective_martial_over_unit_chain(state: Any, officer: Any) -> int:
    """Modeled ``0x0805B310`` linked-unit martial sum."""
    return sum(_effective_martial(member) for member in _linked_member_officers(state, officer))


def _battle_relation_direction_code(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x0803F828`` direction code from actor cell to target cell."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'dir': 0xFF, 'reason': 'actor_or_target_not_found', 'relation_direction_addr': GBA_BATTLE_RELATION_DIRECTION_ADDR}
    ax, ay = _unit_xy(state, actor, _find_battle_unit(state, int(actor_id)))
    tx, ty = _unit_xy(state, target, _find_battle_unit(state, int(target_id)))
    low = _low_layer(state)
    if not (gba_battle_route_valid_cell(ax, ay) and gba_battle_route_valid_cell(tx, ty)):
        return {'ok': False, 'dir': 0xFF, 'reason': 'actor_or_target_xy_invalid', 'actor_xy': (ax, ay), 'target_xy': (tx, ty), 'relation_direction_addr': GBA_BATTLE_RELATION_DIRECTION_ADDR}
    if ax == tx and ay == ty:
        return {'ok': True, 'dir': 0, 'actor_xy': (ax, ay), 'target_xy': (tx, ty), 'relation_direction_addr': GBA_BATTLE_RELATION_DIRECTION_ADDR}
    for dir_code in range(1, 7):
        proj = gba_battle_project_neighbor(low, ax, ay, dir_code, mode=1)
        if bool(proj.get('ok', False)) and int(proj.get('x', -1)) == tx and int(proj.get('y', -1)) == ty:
            return {'ok': True, 'dir': dir_code, 'actor_xy': (ax, ay), 'target_xy': (tx, ty), 'relation_direction_addr': GBA_BATTLE_RELATION_DIRECTION_ADDR}
    return {'ok': False, 'dir': 0xFF, 'reason': 'target_not_adjacent_to_actor', 'actor_xy': (ax, ay), 'target_xy': (tx, ty), 'relation_direction_addr': GBA_BATTLE_RELATION_DIRECTION_ADDR}


def gba_battle_assault_availability(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled enemy-menu index 4 availability, native ``0x0802C028``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'availability_addr': GBA_BATTLE_ASSAULT_AVAILABILITY_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    relation_d = gba_battle_contact_distance(state, int(actor_id), int(target_id))
    relation = int(relation_d.get('relation', 0xFFFF) or 0xFFFF)
    actor_tag = _unit_terrain_tag(state, actor, actor_unit)
    target_tag = _unit_terrain_tag(state, target, target_unit)
    actor_unit_type = _unit_type_code(actor, actor_unit)
    target_unit_type = _unit_type_code(target, target_unit)
    naval = _is_naval_battle(state)
    battle = _battle(state)
    if naval:
        blocked = bool(getattr(battle, 'naval_direct_assault_blocked', False)) if battle is not None else False
        allowed = not blocked
        reason = 'naval_0x0803EF78_clear' if allowed else 'naval_0x0803EF78_blocked'
    elif _is_siege_unit(actor, actor_unit):
        allowed, reason = False, 'actor_is_siege_unit'
    elif _is_siege_unit(target, target_unit):
        allowed, reason = False, 'target_is_siege_unit'
    elif bool(getattr(target, 'battle_assault_guard', False)) or bool(getattr(target, 'battle_runtime_c614_guard', False)):
        allowed, reason = False, 'target_0x0805C614_guard'
    elif actor_tag == 15:
        allowed, reason = False, 'actor_tag_15_forbidden'
    elif target_tag == 15:
        allowed, reason = False, 'target_tag_15_forbidden'
    else:
        allowed, reason = True, 'non_naval_direct_assault_allowed'
    return {
        'ok': True,
        'allowed': bool(allowed),
        'reason': reason,
        'naval': naval,
        'actor_unit_type': actor_unit_type,
        'target_unit_type': target_unit_type,
        'actor_tag': actor_tag,
        'target_tag': target_tag,
        'relation': relation,
        'terrain_mix': _terrain_mix_between_units(state, actor, target),
        'distance_detail': relation_d,
        'availability_addr': GBA_BATTLE_ASSAULT_AVAILABILITY_ADDR,
        'native_0x0805C614_source_pending': False,
        'native_0x0803EF78_naval_gate_pending': False,
    }


def gba_battle_auto_assault_score_08023d2c(
    state: Any,
    actor_id: int,
    target_id: int,
    *,
    relation_limit: int,
) -> dict[str, Any]:
    availability = gba_battle_assault_availability(state, int(actor_id), int(target_id))
    relation_raw = availability.get('relation', 0xFFFF)
    relation = 0xFFFF if relation_raw is None else int(relation_raw)
    relation_limit_u8 = int(relation_limit) & 0xFF
    if relation > relation_limit_u8:
        return {
            'ok': True,
            'score': 0,
            'reason': 'relation_gt_0x0200effe',
            'relation': int(relation),
            'relation_limit': int(relation_limit_u8),
            'availability': dict(availability),
            'picker_addr': GBA_BATTLE_AUTO_ASSAULT_TARGET_PICKER_ADDR,
            'score_callback_addr': GBA_BATTLE_AUTO_ASSAULT_SCORE_CALLBACK_ADDR,
        }
    if not bool(availability.get('allowed', False)):
        return {
            'ok': True,
            'score': 0,
            'reason': 'assault_availability_failed',
            'relation': int(relation),
            'availability': dict(availability),
            'picker_addr': GBA_BATTLE_AUTO_ASSAULT_TARGET_PICKER_ADDR,
            'score_callback_addr': GBA_BATTLE_AUTO_ASSAULT_SCORE_CALLBACK_ADDR,
        }
    actor_power = gba_battle_combat_power_core(state, int(actor_id), mode=0)
    target_power = gba_battle_combat_power_core(state, int(target_id), mode=0)
    lhs_d = gba_battle_position_adjusted_power(state, int(actor_id), int(target_id), int(actor_power.get('power', 0) or 0))
    rhs_d = gba_battle_position_adjusted_power(state, int(target_id), int(actor_id), int(target_power.get('power', 0) or 0))
    lhs = int(lhs_d.get('power', 0) or 0) & 0xFFFF
    rhs = int(rhs_d.get('power', 0) or 0) & 0xFFFF
    base_score = _ratio100(lhs, rhs)
    target = _find_officer(state, int(target_id))
    target_unit = _find_battle_unit(state, int(target_id))
    head_active = _runtime_b_head_active_0805bea8(target, target_unit)
    score = (int(base_score) * 3) >> 1 if head_active else int(base_score)
    if score <= 0x31:
        reason = 'score_le_0x31'
        score = 0
    else:
        reason = 'auto_assault_score_08023d2c'
    return {
        'ok': True,
        'score': int(score),
        'reason': reason,
        'relation': int(relation),
        'relation_limit': int(relation_limit_u8),
        'lhs': int(lhs),
        'rhs': int(rhs),
        'base_score_08071278': int(base_score),
        'head_active_0805bea8': bool(head_active),
        'head_active_multiplier_numerator': 3 if head_active else 1,
        'head_active_multiplier_denominator': 2 if head_active else 1,
        'threshold': 0x31,
        'actor_power': actor_power,
        'target_power': target_power,
        'lhs_adjusted_power': lhs_d,
        'rhs_adjusted_power': rhs_d,
        'availability': dict(availability),
        'picker_addr': GBA_BATTLE_AUTO_ASSAULT_TARGET_PICKER_ADDR,
        'score_callback_addr': GBA_BATTLE_AUTO_ASSAULT_SCORE_CALLBACK_ADDR,
        'ratio_helper_addr': GBA_BATTLE_RATIO100_HELPER_ADDR,
        'head_active_addr': GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR,
    }


def _assault_target_candidates(state: Any, actor_id: int) -> tuple[dict[str, Any], ...]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return ()
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    if int(actor_side) < 0:
        return ()
    out: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        x, y = _unit_xy(state, off, unit)
        if not gba_battle_route_valid_cell(x, y) or _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        av = gba_battle_assault_availability(state, int(actor_id), tid)
        if not bool(av.get('allowed', False)):
            continue
        # Native auto CHARGE target picker requires relation <= 1 before scoring.
        if int(av.get('relation', 0xFFFF) or 0xFFFF) > 1:
            continue
        out.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(side),
            'strength': _unit_strength(state, off, unit),
            'runtime_b12_troops': _troops(state, off, unit),
            'relation': int(av.get('relation', 0) or 0),
            'terrain_mix': int(av.get('terrain_mix', 0) or 0),
            'availability': av,
            'candidate_index': len(out),
        })
    return tuple(out)


def gba_battle_assault_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': 'direct_assault', 'candidates': ()}
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    if int(actor_side) < 0:
        return {'ok': True, 'reason': 'battle_side_unmaterialized', 'family': 'direct_assault', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'actor_side': int(actor_side), 'candidates': (), 'candidate_count': 0}
    candidates = _assault_target_candidates(state, int(actor_id))
    return {
        'ok': True,
        'family': 'direct_assault',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'candidate_count': len(candidates),
        'candidates': candidates,
        'availability_addr': GBA_BATTLE_ASSAULT_AVAILABILITY_ADDR,
        'auto_picker_addr': GBA_BATTLE_AUTO_ASSAULT_TARGET_PICKER_ADDR,
        'auto_score_callback_addr': GBA_BATTLE_AUTO_ASSAULT_SCORE_CALLBACK_ADDR,
        'native_auto_consume_wrapper_addr': GBA_BATTLE_AUTO_ASSAULT_WRAPPER_ADDR,
    }


def _choose_assault_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) >= 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual_invalid', 'manual_target_not_available_for_assault'
    if not candidates:
        return None, 'explicit_target', 'no_available_assault_targets'
    return None, 'explicit_target', 'explicit_assault_target_required'


def gba_battle_assault_followup_chance(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x08028F08(actor,target)`` follow-up chance gate."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'success': False, 'reason': 'actor_or_target_not_found', 'followup_chance_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_CHANCE_ADDR}
    actor_sum = _sum_effective_martial_over_unit_chain(state, actor)
    target_sum = _sum_effective_martial_over_unit_chain(state, target)
    a14 = max(0, int(getattr(actor, 'battle_runtime_b14', 0) if int(getattr(actor, 'battle_runtime_b14', -1)) >= 0 else 0))
    a15 = max(0, int(getattr(actor, 'battle_runtime_b15', 0) if int(getattr(actor, 'battle_runtime_b15', -1)) >= 0 else 0))
    t14 = max(0, int(getattr(target, 'battle_runtime_b14', 0) if int(getattr(target, 'battle_runtime_b14', -1)) >= 0 else 0))
    t15 = max(0, int(getattr(target, 'battle_runtime_b15', 0) if int(getattr(target, 'battle_runtime_b15', -1)) >= 0 else 0))
    lhs_raw = actor_sum + a14 + a15 + actor_sum // 3
    rhs = target_sum + t15 + t14 // 2
    lhs = max(0, lhs_raw - rhs)
    rand10 = _rand(10)
    chance = lhs + rand10
    rand100 = _rand(100)
    return {
        'ok': True,
        'success': rand100 < chance,
        'actor_martial_sum': actor_sum,
        'target_martial_sum': target_sum,
        'actor_b14': a14,
        'actor_b15': a15,
        'target_b14': t14,
        'target_b15': t15,
        'lhs_raw': lhs_raw,
        'rhs': rhs,
        'lhs_after_sub': lhs,
        'rand10': rand10,
        'chance': chance,
        'rand100': rand100,
        'followup_chance_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_CHANCE_ADDR,
    }


def gba_battle_assault_followup_placement_gate(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x08028FF0`` follow-up placement gate; does not move units."""
    chance = gba_battle_assault_followup_chance(state, int(actor_id), int(target_id))
    if not bool(chance.get('success', False)):
        return {'ok': True, 'allowed': False, 'reason': 'chance_gate_failed', 'chance': chance, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR}
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'chance': chance, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR}
    target_unit = _find_battle_unit(state, int(target_id))
    tx, ty = _unit_xy(state, target, target_unit)
    dir_d = _battle_relation_direction_code(state, int(actor_id), int(target_id))
    dir_code = int(dir_d.get('dir', 0xFF) or 0xFF)
    if dir_code in (0x0F, 0xFF, 0):
        return {'ok': True, 'allowed': False, 'reason': 'direction_invalid', 'chance': chance, 'direction': dir_d, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR}
    if bool(getattr(actor, 'battle_followup_dir5_blocked', False)) and dir_code == 5:
        return {'ok': True, 'allowed': False, 'reason': 'dir5_blocked_by_0x0805BA64', 'chance': chance, 'direction': dir_d, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR}
    low = _low_layer(state)
    proj = gba_battle_project_neighbor(low, tx, ty, dir_code, mode=1)
    if not bool(proj.get('ok', False)):
        return {'ok': True, 'allowed': False, 'reason': 'projection_failed', 'chance': chance, 'direction': dir_d, 'projection': proj, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR}
    nx, ny = int(proj.get('x', -1)), int(proj.get('y', -1))
    occupied = (nx, ny) in _occupied_by_xy(state)
    fire = _fire_cell_active(state, nx, ny)
    allowed = (not occupied) and (not fire)
    reason = 'placement_clear' if allowed else 'occupied_or_fire_blocked'
    return {
        'ok': True,
        'allowed': allowed,
        'reason': reason,
        'chance': chance,
        'direction': dir_d,
        'projection': proj,
        'dest_x': nx,
        'dest_y': ny,
        'occupied': occupied,
        'fire': fire,
        'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR,
        'native_followup_move_apply_pending': False,
    }


def gba_battle_assault_wound_side_chooser(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x080290C8(actor,target)`` rare side chooser."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'chosen_unit_id': -1, 'reason': 'actor_or_target_not_found', 'wound_side_chooser_addr': GBA_BATTLE_ASSAULT_WOUND_SIDE_CHOOSER_ADDR}
    roll98 = _rand(100)
    if roll98 < 98:
        return {'ok': True, 'chosen_unit_id': -1, 'reason': 'rare_wound_not_triggered', 'rand100': roll98, 'wound_side_chooser_addr': GBA_BATTLE_ASSAULT_WOUND_SIDE_CHOOSER_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    a15 = max(0, int(getattr(actor, 'battle_runtime_b15', -1))) if int(getattr(actor, 'battle_runtime_b15', -1)) >= 0 else 0
    t15 = max(0, int(getattr(target, 'battle_runtime_b15', -1))) if int(getattr(target, 'battle_runtime_b15', -1)) >= 0 else 0
    a_troops = _troops(state, actor, actor_unit)
    t_troops = _troops(state, target, target_unit)
    diff15 = abs(a15 - t15)
    if diff15 > 0x13:
        chosen = int(actor_id) if a15 < t15 else int(target_id)
        reason = 'b15_diff_gt_0x13'
    elif diff15 >= 2 * min(a_troops, t_troops):
        chosen = int(actor_id) if a_troops < t_troops else int(target_id)
        reason = 'b15_diff_ge_2x_min_troops'
    else:
        roll70 = _rand(100)
        chosen = int(actor_id) if roll70 < 0x46 else int(target_id)
        reason = 'rand70_side_pick'
    return {
        'ok': True,
        'chosen_unit_id': chosen,
        'reason': reason,
        'rand100': roll98,
        'actor_b15': a15,
        'target_b15': t15,
        'actor_troops': a_troops,
        'target_troops': t_troops,
        'diff15': diff15,
        'wound_side_chooser_addr': GBA_BATTLE_ASSAULT_WOUND_SIDE_CHOOSER_ADDR,
    }


def gba_battle_assault_unit_wound_candidate(state: Any, unit_officer_id: int) -> dict[str, Any]:
    """Modeled ``0x08028DC8(unit)`` weakest unwounded officer chooser."""
    unit_head = _find_officer(state, int(unit_officer_id))
    if unit_head is None:
        return {'ok': False, 'officer_id': -1, 'reason': 'unit_not_found', 'rare_unit_wound_chooser_addr': GBA_BATTLE_ASSAULT_RARE_UNIT_WOUND_CHOOSER_ADDR}
    candidates = []
    for member in _linked_member_officers(state, unit_head):
        if (int(getattr(member, 'runtime_flags', 0)) & 0x07) != 0:
            continue
        candidates.append(member)
    if not candidates:
        return {'ok': False, 'officer_id': -1, 'reason': 'no_unwounded_officer_in_unit', 'rare_unit_wound_chooser_addr': GBA_BATTLE_ASSAULT_RARE_UNIT_WOUND_CHOOSER_ADDR}
    best = candidates[0]
    for cand in candidates[1:]:
        cand_m = _effective_martial(cand)
        best_m = _effective_martial(best)
        if cand_m < best_m or (cand_m == best_m and _rand(100) < 50):
            best = cand
    return {
        'ok': True,
        'officer_id': int(getattr(best, 'id', -1)),
        'name': str(getattr(best, 'name', getattr(best, 'id', '?'))),
        'martial': _effective_martial(best),
        'candidate_count': len(candidates),
        'rare_unit_wound_chooser_addr': GBA_BATTLE_ASSAULT_RARE_UNIT_WOUND_CHOOSER_ADDR,
    }


def gba_battle_assault_wound_apply_shell(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Apply the modeled rare wound tail ``0x080290C8 -> 0x080291E0``."""
    side = gba_battle_assault_wound_side_chooser(state, int(actor_id), int(target_id))
    chosen_unit = int(side.get('chosen_unit_id', -1) or -1)
    if chosen_unit < 0:
        return {'ok': True, 'applied': False, 'reason': side.get('reason', 'not_triggered'), 'side_chooser': side, 'wound_apply_addr': GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR}
    candidate = gba_battle_assault_unit_wound_candidate(state, chosen_unit)
    if not bool(candidate.get('ok', False)):
        return {'ok': True, 'applied': False, 'reason': candidate.get('reason', 'no_candidate'), 'side_chooser': side, 'candidate': candidate, 'wound_apply_addr': GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR}
    officer = _find_officer(state, int(candidate.get('officer_id', -1)))
    if officer is None:
        return {'ok': False, 'applied': False, 'reason': 'candidate_officer_not_found', 'side_chooser': side, 'candidate': candidate, 'wound_apply_addr': GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR}
    roll = _rand(100)
    if roll <= 0x3B:
        wound_tier = 1
    elif roll <= 0x59:
        wound_tier = 2
    else:
        wound_tier = 3
    wound_level = (wound_tier // 3) + 1
    before_flags = int(getattr(officer, 'runtime_flags', 0))
    before_hp = int(getattr(officer, 'hp', 100))
    try:
        officer.runtime_flags = (before_flags & ~0x07) | max(0, min(7, wound_level))
    except Exception:
        pass
    hp_damage = wound_level * 5
    if hasattr(officer, 'hp'):
        try:
            officer.hp = max(0, before_hp - hp_damage)
        except Exception:
            pass
    return {
        'ok': True,
        'applied': True,
        'chosen_unit_id': chosen_unit,
        'wounded_officer_id': int(getattr(officer, 'id', -1)),
        'wounded_officer_name': str(getattr(officer, 'name', getattr(officer, 'id', '?'))),
        'roll': roll,
        'wound_tier': wound_tier,
        'wound_level': wound_level,
        'hp_damage': hp_damage,
        'hp_before': before_hp,
        'hp_after': int(getattr(officer, 'hp', before_hp)),
        'runtime_flags_before': before_flags,
        'runtime_flags_after': int(getattr(officer, 'runtime_flags', before_flags)),
        'side_chooser': side,
        'candidate': candidate,
        'wound_apply_addr': GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR,
        'wound_text_table_addr': GBA_BATTLE_ASSAULT_WOUND_TEXT_TABLE_ADDR,
        'native_wound_presenter_pending': False,
    }


def gba_battle_apply_direct_assault(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Apply the modeled first-hit ``0x0802975D -> 0x08029354`` 突撃 shell."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return GbaBattleAssaultRecord(False, 'direct_assault_0x0802975D', int(actor_id), '').as_dict() | {'blocked_reason': 'actor_or_target_not_found'}
    av = gba_battle_assault_availability(state, int(actor_id), int(target_id))
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    target_x, target_y = _unit_xy(state, target, target_unit)
    actor_before = _troops(state, actor, actor_unit)
    target_before = _troops(state, target, target_unit)
    damage = gba_battle_mutual_damage_resolver(state, int(actor_id), int(target_id), mode=GBA_BATTLE_ATTACK_MODE_ASSAULT)
    wound = gba_battle_assault_wound_apply_shell(state, int(actor_id), int(target_id))
    followup_gate = gba_battle_assault_followup_placement_gate(state, int(actor_id), int(target_id))
    followup_move = gba_battle_assault_followup_move_apply(state, int(actor_id), int(target_id), followup_gate)
    repeat_damage_records: list[dict[str, Any]] = [dict(damage)]
    if bool(followup_move.get('applied', False)) and _troops(state, actor, actor_unit) > 0 and _troops(state, target, target_unit) > 0:
        repeat_damage_records.append(dict(gba_battle_mutual_damage_resolver(state, int(actor_id), int(target_id), mode=GBA_BATTLE_ATTACK_MODE_ASSAULT)))
    followup = {**dict(followup_gate), 'move_apply': dict(followup_move), 'native_followup_move_apply_pending': False}
    actor_after = _troops(state, actor, actor_unit)
    target_after = _troops(state, target, target_unit)
    action_end = _consume_linked_root_action_0805c194(state, actor)
    cost_delta = _rand(3) + 1
    cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, cost_delta)
    defeat_call = {'branch': 'both_nonzero', 'called': False, 'call_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR}
    defeat_tail: dict[str, Any] = {
        'ok': True,
        'defeated': False,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_defeat_apply_presenter_pending': False,
    }
    # 0x08029354 tests the actor first; a simultaneous zero therefore retires
    # only the actor on this invocation and returns before the target test.
    if actor_after == 0:
        destination_mode = _battle_unit_class_0805bc24(target, target_unit)
        if destination_mode < 0:
            raise ValueError('0x08029354 actor defeat branch requires target battle class')
        defeat_call = {
            'branch': 'actor_zero_checked_first',
            'called': True,
            'call_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
            'args': (int(actor_id), int(destination_mode) & 0xFF, 1, 0),
        }
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            int(actor_id),
            destination_mode=int(destination_mode) & 0xFF,
            r2=1,
            r3=0,
            reason='direct_assault',
            family='direct_assault_0x0802975D',
        )
    elif target_after == 0:
        destination_mode = _battle_unit_class_0805bc24(actor, actor_unit)
        if destination_mode < 0:
            raise ValueError('0x08029354 target defeat branch requires actor battle class')
        defeat_call = {
            'branch': 'target_zero_after_actor_nonzero',
            'called': True,
            'call_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
            'args': (int(target_id), int(destination_mode) & 0xFF, 1, 0),
        }
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            int(target_id),
            destination_mode=int(destination_mode) & 0xFF,
            r2=1,
            r3=0,
            reason='direct_assault',
            family='direct_assault_0x0802975D',
        )
    record = GbaBattleAssaultRecord(
        ok=bool(damage.get('ok', False)),
        family='direct_assault_0x0802975D',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        target_x=target_x,
        target_y=target_y,
        relation=int(av.get('relation', 0) or 0),
        terrain_mix=int(av.get('terrain_mix', 0) or 0),
        actor_unit_type=_unit_type_code(actor, actor_unit),
        target_unit_type=_unit_type_code(target, target_unit),
        target_troops_before=target_before,
        target_troops_after=target_after,
        target_loss=int(damage.get('target_loss', max(0, target_before - target_after)) or 0),
        actor_troops_before=actor_before,
        actor_troops_after=actor_after,
        actor_loss=int(damage.get('actor_loss', max(0, actor_before - actor_after)) or 0),
        actor_cost_delta=cost_delta,
        target_defeated=target_after == 0,
        actor_defeated=actor_after == 0,
        availability_detail={**dict(av), 'handler_does_not_repeat_availability_gate': True},
        damage_detail={
            **dict(damage),
            'action_end_0805c194': action_end,
            'actor_cost_trace': tuple(cost_trace),
        },
        wound_detail=dict(wound),
        followup_detail=dict(followup),
        repeat_count_modeled=len(repeat_damage_records),
        native_repeat_count_pending=False,
        native_followup_move_apply_pending=False,
        native_staged_presenter_pending=False,
        native_defeat_apply_presenter_pending=False,
    ).as_dict()
    record['repeat_damage_records'] = tuple(repeat_damage_records)
    record['repeat_count_modeled'] = len(repeat_damage_records)
    record['defeat_call'] = defeat_call
    record['defeat_tail'] = defeat_tail
    record['staged_presenter_packet'] = _v82_presenter_packet('direct_assault_0x0802975D', stage='repeat_followup_wound', addr=GBA_BATTLE_ASSAULT_WRAPPER_ADDR, repeat_count=len(repeat_damage_records), wound_applied=bool(dict(wound).get('applied', False)), followup_applied=bool(dict(followup_move).get('applied', False)))
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_direct_assault_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_assault_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_assault_target(candidates, target_id)
    if cand is None:
        return GbaBattleAssaultRecord(
            ok=False,
            family='direct_assault_0x0802975D',
            actor_officer_id=int(actor_id),
            actor_name=name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
        ).as_dict()
    result = gba_battle_apply_direct_assault(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
    return result



# ---------------------------------------------------------------------------
# Fire-arrow / incendiary helpers (v51, 火矢)
# ---------------------------------------------------------------------------


def _fire_arrow_capability_byte(state: Any, actor: Any) -> dict[str, Any]:
    """Modeled linked-root ``0x0805B820(actor)`` capability byte getter."""
    if actor is None:
        return {'ok': False, 'value': 0, 'reason': 'actor_not_found', 'capability_getter_addr': GBA_BATTLE_FIRE_ARROW_CAPABILITY_GETTER_ADDR}
    root_id = int(getattr(actor, 'linked_root_officer_id', -1))
    root = _find_officer(state, root_id) if root_id >= 0 else None
    if root is None:
        root = actor
        root_id = int(getattr(actor, 'id', -1))
    unit = _find_battle_unit(state, root_id)
    candidates = (
        getattr(root, 'battle_runtime_b18', 0),
        getattr(root, 'fire_arrow_uses_byte', 0),
        getattr(unit, 'runtime_capability_byte', 0) if unit is not None else 0,
        getattr(unit, 'fire_arrow_uses_byte', 0) if unit is not None else 0,
    )
    value = 0
    for raw in candidates:
        try:
            value = max(value, int(raw) & 0xFF)
        except Exception:
            continue
    return {
        'ok': True,
        'value': value,
        'linked_root_officer_id': root_id,
        'linked_root_name': str(getattr(root, 'name', root_id)),
        'capability_getter_addr': GBA_BATTLE_FIRE_ARROW_CAPABILITY_GETTER_ADDR,
        'native_linked_root_exact_pointer_pending': False,
    }


def gba_battle_fire_arrow_availability(state: Any, actor_id: int, target_id: int | None = None) -> dict[str, Any]:
    """Modeled enemy-menu index 3 availability for ``火矢`` / ``0x0802A8F1``.

    Confirmed native gate: linked-root runtime-B ``+0x18`` must be nonzero,
    battle must be naval, and current city-work weather byte ``+0x0D`` must not
    be ``3`` or ``4``.
    """
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_not_found', 'availability_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR}
    cap = _fire_arrow_capability_byte(state, actor)
    battle = _battle(state)
    weather = int(getattr(battle, 'weather', 0)) if battle is not None else 0
    naval = _is_naval_battle(state)
    target_detail: dict[str, Any] = {}
    if target_id is not None:
        target = _find_officer(state, int(target_id))
        if target is None:
            return {'ok': False, 'allowed': False, 'reason': 'target_not_found', 'availability_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR, 'capability': cap, 'weather': weather, 'naval': naval}
        actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
        target_side = _battle_side(state, target, _find_battle_unit(state, int(target_id)))
        relation_d = gba_battle_contact_distance(state, int(actor_id), int(target_id))
        target_detail = {'target_side': target_side, 'actor_side': actor_side, 'distance_detail': relation_d, 'relation': int(relation_d.get('relation', 0xFFFF) or 0xFFFF)}
        if int(actor_side) < 0 or int(target_side) < 0:
            return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'availability_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR, 'capability': cap, 'weather': weather, 'naval': naval, **target_detail}
        if int(actor_side) == int(target_side):
            return {'ok': True, 'allowed': False, 'reason': 'target_not_opposite_side', 'availability_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR, 'capability': cap, 'weather': weather, 'naval': naval, **target_detail}
    if int(cap.get('value', 0) or 0) == 0:
        allowed, reason = False, 'linked_root_runtime_b18_zero'
    elif not naval:
        allowed, reason = False, 'non_naval_battle_forbidden'
    elif weather in GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS:
        allowed, reason = False, 'weather_3_or_4_forbidden'
    else:
        allowed, reason = True, 'naval_capability_and_weather_gate_ok'
    return {
        'ok': True,
        'allowed': bool(allowed),
        'reason': reason,
        'capability': cap,
        'actor_capability_byte': int(cap.get('value', 0) or 0),
        'weather': weather,
        'forbidden_weathers': GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS,
        'weather_work_offset': GBA_BATTLE_FIRE_ARROW_WEATHER_WORK_OFFSET,
        'naval': naval,
        'availability_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR,
        **target_detail,
    }


def gba_battle_fire_arrow_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': 'fire_arrow_0x0802A8F1', 'candidates': ()}
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    if int(actor_side) < 0:
        return {'ok': True, 'family': 'fire_arrow_0x0802A8F1', 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'candidates': ()}
    out: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        x, y = _unit_xy(state, off, unit)
        if not gba_battle_route_valid_cell(x, y) or _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        av = gba_battle_fire_arrow_availability(state, int(actor_id), tid)
        if not bool(av.get('allowed', False)):
            continue
        ranged_av = gba_battle_ranged_availability(state, int(actor_id), tid)
        auto_score = _auto_ranged_candidate_score(state, int(actor_id), tid, family='ranged', availability=ranged_av)
        out.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(side),
            'strength': _unit_strength(state, off, unit),
            'runtime_b12_troops': _troops(state, off, unit),
            'relation': int(av.get('relation', 0) or 0),
            'availability': av,
            'ranged_availability': ranged_av,
            'auto_target_score': int(auto_score.get('score', 0) or 0),
            'auto_target_score_detail': auto_score,
            'candidate_index': len(out),
        })
    return {'ok': True, 'family': 'fire_arrow_0x0802A8F1', 'candidates': tuple(out), 'candidate_count': len(out), 'apply_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR}


def _choose_fire_arrow_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) > 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available'
    if not candidates:
        return None, 'auto', 'no_fire_arrow_candidate'
    scored = [dict(cand) for cand in candidates if int(cand.get('auto_target_score', 0) or 0) > 0]
    if not scored:
        return None, 'auto_0802484c_no_positive_score', 'no_0802484c_candidate'
    best = scored[0]
    for cand in scored[1:]:
        if int(cand.get('auto_target_score', 0) or 0) > int(best.get('auto_target_score', 0) or 0):
            best = cand
    return best, 'auto_0802484c_argmax', ''


def _battle_fire_arrow_special_map_gate_0803ef78(state: Any) -> dict[str, Any]:
    """Exact ``0x0803EF78`` current-city-work predicate."""
    _battle_obj, raw = _strict_current_city_work_0200f3ec(state)
    mode_flag = int(raw[0x10])
    map_class = int(raw[0x0C])
    value = mode_flag != 0 and 0x13 <= map_class <= 0x15
    return {
        'addr': GBA_BATTLE_FIRE_ARROW_SPECIAL_MAP_GATE_ADDR,
        'value': bool(value),
        'mode_flag_0200f3fc': mode_flag,
        'map_class_0200f3f8': map_class,
        'accepted_map_class_range': (0x13, 0x15),
    }


def _battle_fire_arrow_fe48_0803fe48(raw: bytes) -> int:
    return ((int(raw[0x13]) ^ 1) & 1)


def _battle_fire_arrow_marker_adjacency_0803e518(
    state: Any,
    target_x: int,
    target_y: int,
) -> dict[str, Any]:
    """Exact marker-neighborhood predicate used twice by ``0x0802A764``."""
    _battle_obj, raw = _strict_current_city_work_0200f3ec(state)
    special_gate = _battle_fire_arrow_special_map_gate_0803ef78(state)
    fe48 = _battle_fire_arrow_fe48_0803fe48(raw)
    gate_allowed = (
        int(raw[0x10]) != 0
        and not bool(special_gate['value'])
        and fe48 == 0
    )
    marker_x = int(raw[0x32])
    marker_y = int(raw[0x33])
    scans: list[dict[str, Any]] = []
    matched = False
    if gate_allowed and marker_x != 0xFF:
        low = _low_layer(state)
        for direction in range(7):
            projected = gba_battle_project_neighbor(
                low,
                int(target_x),
                int(target_y),
                direction,
                mode=1,
            )
            row = dict(projected)
            row['marker_match_0803e434'] = bool(
                projected.get('ok', False)
                and int(projected.get('x', -1)) == marker_x
                and int(projected.get('y', -1)) == marker_y
            )
            scans.append(row)
            if row['marker_match_0803e434']:
                matched = True
                break
    return {
        'addr': GBA_BATTLE_FIRE_ARROW_MARKER_ADJACENCY_ADDR,
        'value': bool(matched),
        'target_xy': (int(target_x), int(target_y)),
        'marker_xy_0200f41e': (marker_x, marker_y),
        'mode_flag_0200f3fc': int(raw[0x10]),
        'fe48_value': int(fe48),
        'special_map_gate': special_gate,
        'gate_allowed': bool(gate_allowed),
        'direction_scan_0_through_6': tuple(scans),
    }


def _battle_fire_arrow_unit_score_0802a60c(
    state: Any,
    officer: Any,
    divisor: int,
) -> dict[str, Any]:
    divisor_i = int(divisor) & 0xFFFF
    if divisor_i == 0:
        raise ValueError('0x0802A60C divisor must be nonzero')
    unit = _find_battle_unit(state, int(getattr(officer, 'id', -1)))
    troops_u16 = _troops(state, officer, unit) & 0xFFFF
    sqrt_term = _u16_isqrt_08070fb0(troops_u16)
    term_a, term_b = _status_terms(officer)
    stat_sum_u16 = ((int(term_a) & 0xFF) + (int(term_b) & 0xFF)) & 0xFFFF
    quotient = _signed_quotient_080cbb6c(stat_sum_u16, divisor_i)
    value = (sqrt_term + quotient) & 0xFFFF
    return {
        'addr': GBA_BATTLE_FIRE_ARROW_UNIT_SCORE_ADDR,
        'officer_id': int(getattr(officer, 'id', -1)),
        'divisor_u16': divisor_i,
        'troops_u16': troops_u16,
        'sqrt_term_08070fb0': sqrt_term,
        'runtime_b14_term_0805aee8': int(term_a) & 0xFF,
        'runtime_b15_term_0805af48': int(term_b) & 0xFF,
        'stat_sum_u16': stat_sum_u16,
        'quotient_080cbb6c': quotient,
        'value_u16': value,
    }


def _battle_fire_arrow_marker_spread_0802a6d0(state: Any) -> dict[str, Any]:
    battle, raw = _strict_current_city_work_0200f3ec(state)
    marker_x = int(raw[0x32]) if _battle_fire_arrow_fe48_0803fe48(raw) == 0 else 0xFF
    marker_y = int(raw[0x33]) if _battle_fire_arrow_fe48_0803fe48(raw) == 0 else 0xFF
    writes: list[dict[str, Any]] = []
    low = _low_layer(state)
    for direction in range(7):
        projected = gba_battle_project_neighbor(low, marker_x, marker_y, direction, mode=1)
        if not bool(projected.get('ok', False)):
            continue
        x = int(projected['x'])
        y = int(projected['y'])
        writes.append({
            'direction': direction,
            'x': x,
            'y': y,
            'set_fire_result': _set_fire_cell(state, x, y, True),
        })
    work = bytearray(raw)
    work[0x13] &= 0xFE
    work[0x32] = 0xFF
    work[0x33] = 0xFF
    battle.gba_current_city_work_raw = bytes(work)
    state.gba_last_battle_current_city_work = bytes(work)
    return {
        'addr': GBA_BATTLE_FIRE_ARROW_MARKER_SPREAD_ADDR,
        'marker_getter_addr': 0x0803E4C4,
        'marker_setter_addr': GBA_BATTLE_FIRE_ARROW_MARKER_SETTER_ADDR,
        'marker_xy_before': (marker_x, marker_y),
        'fire_writes': tuple(writes),
        'marker_xy_after': (0xFF, 0xFF),
        'current_city_work_0x13_before': int(raw[0x13]),
        'current_city_work_0x13_after': int(work[0x13]),
    }


def _battle_fire_arrow_success_tail_0802a764(
    state: Any,
    actor: Any,
    target: Any,
) -> dict[str, Any]:
    _battle_obj, raw = _strict_current_city_work_0200f3ec(state)
    weather = int(raw[GBA_BATTLE_FIRE_ARROW_WEATHER_WORK_OFFSET])
    target_unit = _find_battle_unit(state, int(getattr(target, 'id', -1)))
    target_x, target_y = _unit_xy(state, target, target_unit)
    if weather in GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS:
        return {
            'addr': GBA_BATTLE_FIRE_ARROW_SUCCESS_TAIL_ADDR,
            'branch': 'weather_3_or_4_return',
            'weather': weather,
            'rng_called': False,
            'success': False,
            'fire_writes': (),
        }

    special_gate = _battle_fire_arrow_special_map_gate_0803ef78(state)
    marker_gate = _battle_fire_arrow_marker_adjacency_0803e518(
        state,
        target_x,
        target_y,
    )
    actor_score: dict[str, Any] = {}
    target_score: dict[str, Any] = {}
    terrain_lo = -1
    if bool(special_gate['value']):
        actor_score = _battle_fire_arrow_unit_score_0802a60c(state, actor, 2)
        target_score = _battle_fire_arrow_unit_score_0802a60c(state, target, 2)
        chance_raw = int(actor_score['value_u16']) + 0x10
        chance = max(0, chance_raw - int(target_score['value_u16']))
        chance_branch = 'special_map_score_divisor_2'
    elif bool(marker_gate['value']):
        chance_raw = 100
        chance = 100
        chance_branch = 'marker_adjacency_forces_100'
    else:
        terrain_lo = int(_low_layer(state)[gba_battle_cell_index(target_x, target_y)]) & 0x0F
        actor_score = _battle_fire_arrow_unit_score_0802a60c(state, actor, 8)
        target_score = _battle_fire_arrow_unit_score_0802a60c(state, target, 8)
        terrain_base = int(GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE[terrain_lo])
        chance_raw = int(actor_score['value_u16']) + terrain_base * 8
        penalty = (int(target_score['value_u16']) >> 1) + 90
        chance = max(0, chance_raw - penalty)
        chance_branch = 'terrain_table_and_score_divisor_8'
    chance = min(int(chance), 100)
    roll = _rand(100)
    success = roll < chance
    spread: dict[str, Any] = {}
    writes: tuple[dict[str, Any], ...] = ()
    if success:
        marker_gate_after = _battle_fire_arrow_marker_adjacency_0803e518(
            state,
            target_x,
            target_y,
        )
        if bool(marker_gate_after['value']):
            spread = _battle_fire_arrow_marker_spread_0802a6d0(state)
            writes = tuple(spread.get('fire_writes', ()) or ())
            success_branch = 'marker_spread_0802a6d0'
        else:
            one = _set_fire_cell(state, target_x, target_y, True)
            writes = ({'direction': None, 'x': target_x, 'y': target_y, 'set_fire_result': one},)
            success_branch = 'target_cell_0802a674'
    else:
        marker_gate_after = {}
        success_branch = 'chance_failed_no_fire_write'
    return {
        'addr': GBA_BATTLE_FIRE_ARROW_SUCCESS_TAIL_ADDR,
        'branch': chance_branch,
        'success_branch': success_branch,
        'weather': weather,
        'target_xy': (target_x, target_y),
        'special_map_gate': special_gate,
        'marker_adjacency_before': marker_gate,
        'marker_adjacency_after_success': marker_gate_after,
        'terrain_lo_0803ec88': terrain_lo,
        'fire_base_table_addr': GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE_ADDR,
        'actor_score': actor_score,
        'target_score': target_score,
        'chance_raw': int(chance_raw),
        'chance': int(chance),
        'roll': int(roll),
        'rng_called': True,
        'success': bool(success),
        'fire_writes': writes,
        'marker_spread': spread,
    }


def gba_battle_apply_fire_arrow(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Execute ``0x0802A8F0(actor,target)`` damage, fire and action tail."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return GbaBattleFireArrowRecord(False, 'fire_arrow_0x0802A8F1', int(actor_id), '').as_dict() | {'blocked_reason': 'actor_or_target_not_found'}
    av = gba_battle_fire_arrow_availability(state, int(actor_id), int(target_id))
    runtime_b18_before = int(av.get('actor_capability_byte', 0) or 0)
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    tx, ty = _unit_xy(state, target, target_unit)
    fire_before = _fire_cell_active(state, tx, ty)
    target_before = _troops(state, target, target_unit)
    damage_core_detail = gba_battle_ranged_damage_core(state, int(actor_id), int(target_id))
    damage_core = int(damage_core_detail.get('damage', 0) or 0) & 0xFFFF
    damage = _u16_muldiv_0807104c(damage_core, 8, 5)
    target_loss, target_after = _subtract_runtime_b12(state, target, target_unit, damage)
    fire_tail = _battle_fire_arrow_success_tail_0802a764(state, actor, target)
    defeat_tail = {
        'ok': True,
        'defeated': False,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_defeat_apply_presenter_pending': False,
    }
    if target_after == 0:
        destination_mode = _battle_unit_class_0805bc24(actor, actor_unit)
        if destination_mode < 0:
            raise ValueError('0x0802A8F0 target defeat branch requires actor battle class')
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            int(target_id),
            destination_mode=int(destination_mode) & 0xFF,
            r2=1,
            r3=0,
            reason='fire_arrow_after_hit',
            family='fire_arrow_0x0802A8F1',
        )
    action_end = _consume_linked_root_action_0805c194(state, actor)
    action_cost_delta = _rand(3) + 1
    action_cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, action_cost_delta)
    runtime_after_packet = _fire_arrow_capability_byte(state, actor)
    runtime_b18_after = int(runtime_after_packet.get('value', runtime_b18_before) or 0)
    writes = tuple(dict(value) for value in tuple(fire_tail.get('fire_writes', ()) or ()))
    fire_cells = tuple((int(value['x']), int(value['y'])) for value in writes)
    fire_after = _fire_cell_active(state, tx, ty)
    presenter_packet = _v82_presenter_packet(
        'fire_arrow_0x0802A8F1',
        stage='damage_then_fire_tail',
        addr=GBA_BATTLE_RANGED_PRESENTER_ADDR,
        damage=damage,
        fire_tail=fire_tail,
        action_cost_delta=action_cost_delta,
    )
    record = GbaBattleFireArrowRecord(
        ok=True,
        family='fire_arrow_0x0802A8F1',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        target_x=tx,
        target_y=ty,
        fire_x=fire_cells[0][0] if fire_cells else tx,
        fire_y=fire_cells[0][1] if fire_cells else ty,
        relation=int(av.get('relation', 0) or 0),
        actor_capability_byte=runtime_b18_before,
        actor_runtime_b18_before=runtime_b18_before,
        actor_runtime_b18_after=runtime_b18_after,
        runtime_b18_consumed=False,
        weather=int(fire_tail.get('weather', 0) or 0),
        naval=bool(av.get('naval', False)),
        fire_before=fire_before,
        fire_after=fire_after,
        damage_core=damage_core,
        damage=damage,
        target_troops_before=target_before,
        target_troops_after=target_after,
        target_loss=target_loss,
        target_defeated=target_after == 0,
        chance=int(fire_tail.get('chance', 0) or 0),
        chance_roll=int(fire_tail.get('roll', -1)),
        success=bool(fire_tail.get('success', False)),
        actor_cost_delta=action_cost_delta,
        fire_cells_written=fire_cells,
        action_end_detail=action_end,
        availability_detail={
            **dict(av),
            'handler_does_not_repeat_availability_gate': True,
            'damage_core_detail': damage_core_detail,
            'damage_muldiv_8_5_addr': GBA_BATTLE_U16_MULDIV_ADDR,
            'fire_tail': fire_tail,
            'defeat_tail': defeat_tail,
            'action_cost_trace': tuple(action_cost_trace),
            'presenter_packet': presenter_packet,
            'runtime_b18_after': runtime_after_packet,
        },
        native_adjacent_cell_selector_pending=False,
        native_fire_arrow_presenter_pending=False,
        native_success_probability_pending=False,
        native_action_cost_tail_pending=False,
    ).as_dict()
    record['fire_tail_0802a764'] = fire_tail
    record['defeat_tail'] = defeat_tail
    record['presenter_packet'] = presenter_packet
    record['actor_cost_delta'] = int(action_cost_delta)
    record['action_cost_trace'] = tuple(action_cost_trace)
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_fire_arrow_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_fire_arrow_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_fire_arrow_target(candidates, target_id)
    if cand is None:
        return GbaBattleFireArrowRecord(
            ok=False,
            family='fire_arrow_0x0802A8F1',
            actor_officer_id=int(actor_id),
            actor_name=name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
        ).as_dict()
    result = gba_battle_apply_fire_arrow(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
    return result



# ---------------------------------------------------------------------------
# Battle stratagem: 火計 map-target fire-bit helpers (v53)
# ---------------------------------------------------------------------------

def _effective_intelligence(officer: Any) -> int:
    try:
        return max(0, int(getattr(officer, 'effective_intelligence')))
    except Exception:
        return max(0, int(getattr(officer, 'intelligence', 0)))


# ---------------------------------------------------------------------------
# v59 shared capability collector for unit-target shells
# ---------------------------------------------------------------------------

def _hidden_trait_slot0_soft(officer: Any) -> int:
    if officer is None:
        return 0
    for attr in ('profile_hidden_trait_slot0', 'hidden_trait_slot0', 'soft_persuasion_trait', 'battle_soft_persuasion_trait'):
        try:
            value = int(getattr(officer, attr))
            if value >= 0:
                return max(0, min(7, value))
        except Exception:
            pass
    try:
        word = int(getattr(officer, 'profile_hidden_traits_word', 0)) & 0xFFFF
        return (word >> 3) & 0x07
    except Exception:
        return 0


def _max_soft_persuasion_trait_on_unit(state: Any, officer: Any) -> int:
    values = [_hidden_trait_slot0_soft(member) for member in _linked_member_officers(state, officer)]
    if not values and officer is not None:
        values = [_hidden_trait_slot0_soft(officer)]
    return max(values) if values else 0


def _capable_members_by_bit_and_aliases(state: Any, actor: Any, *, bit: int, aliases: tuple[str, ...]) -> tuple[Any, ...]:
    if actor is None:
        return ()
    bit_mask = 1 << int(bit)
    out: list[Any] = []
    for member in _linked_member_officers(state, actor):
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        if flags & bit_mask or any(bool(getattr(member, name, False)) for name in aliases):
            out.append(member)
    return tuple(out)



def _taunt_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    return _capable_members_by_bit_and_aliases(
        state,
        actor,
        bit=GBA_BATTLE_TAUNT_CAPABILITY_BIT,
        aliases=('skill_taunt', 'battle_taunt_capable', 'battle_basei_capable', 'battle_bassei_capable', 'battle_morale_taunt_capable'),
    )


def gba_battle_taunt_availability(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_not_found', 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR}
    gate = _battle_0803f000_gate(state)
    if not bool(gate.get('ok', False)):
        return {'ok': True, 'allowed': False, 'reason': str(gate.get('reason', '0x0803F000_gate_failed')), 'gate_0803f000': gate, 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR}
    if int(gate.get('value', 0) or 0) == 0:
        return {'ok': True, 'allowed': False, 'reason': '0x0803F000_gate_zero', 'gate_0803f000': gate, 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR}
    capable = _taunt_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DE70_idx13_bit25_capable_member', 'gate_0803f000': gate, 'capability_collector_addr': GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_TAUNT_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_TAUNT_CAPABILITY_BIT, 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR}
    unit = _find_battle_unit(state, int(actor_id))
    actor_side = _battle_side(state, actor, unit)
    if int(actor_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'gate_0803f000': gate, 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR}
    return {'ok': True, 'allowed': True, 'reason': 'taunt_gate_ok', 'actor_side': int(actor_side), 'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable), 'gate_0803f000': gate, 'capability_collector_addr': GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_TAUNT_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_TAUNT_CAPABILITY_BIT, 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR, 'native_0x0803F000_gate_pending': False}


def gba_battle_taunt_target_precheck(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    if _troops(state, actor, actor_unit) <= 0 or _troops(state, target, target_unit) <= 0:
        return {'ok': True, 'allowed': False, 'reason': 'actor_or_target_has_no_troops', 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR}
    actor_side = _battle_side(state, actor, actor_unit)
    target_side = _battle_side(state, target, target_unit)
    if int(actor_side) < 0 or int(target_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR}
    if int(actor_side) == int(target_side):
        return {'ok': True, 'allowed': False, 'reason': 'target_not_enemy_side', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR}
    capable = _taunt_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DE70_idx13_bit25_capable_member', 'capability_collector_addr': GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_TAUNT_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_TAUNT_CAPABILITY_BIT, 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR}
    return {'ok': True, 'allowed': True, 'reason': 'target_gate_ok', 'actor_side': int(actor_side), 'target_side': int(target_side), 'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable), 'capability_collector_addr': GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_TAUNT_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_TAUNT_CAPABILITY_BIT, 'target_list_addr': GBA_BATTLE_TAUNT_TARGET_LIST_ADDR, 'target_list_builder_addr': GBA_BATTLE_TAUNT_TARGET_LIST_BUILDER_ADDR, 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR}


def gba_battle_taunt_auto_score(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    gate = gba_battle_taunt_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': bool(gate.get('ok', False)), 'score': 0, 'reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'score_callback_addr': GBA_BATTLE_TAUNT_AUTO_SCORE_CALLBACK_ADDR}
    target = _find_officer(state, int(target_id))
    target_int = _max_effective_int_on_unit(state, target)
    soft_trait = _max_soft_persuasion_trait_on_unit(state, target)
    core = (int(target_int) // 3) + 10 * int(soft_trait)
    score = 0 if core > 100 else max(0, 100 - core)
    return {'ok': True, 'score': int(score), 'core': int(core), 'target_max_effective_int': int(target_int), 'target_max_soft_trait': int(soft_trait), 'target_gate': gate, 'auto_picker_addr': GBA_BATTLE_TAUNT_AUTO_PICKER_ADDR, 'score_callback_addr': GBA_BATTLE_TAUNT_AUTO_SCORE_CALLBACK_ADDR, 'callback_rng_draw_count': 0, 'native_0x08024F50_prefilter_rng_pending': False}


def gba_battle_taunt_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'taunt_0x08032A94', 'reason': 'actor_not_found', 'candidates': ()}
    av = gba_battle_taunt_availability(state, int(actor_id))
    if not bool(av.get('allowed', False)):
        return {'ok': bool(av.get('ok', False)), 'family': 'taunt_0x08032A94', 'reason': str(av.get('reason', 'taunt_unavailable')), 'availability': av, 'candidates': ()}
    candidates: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        if _troops(state, off, unit) <= 0:
            continue
        gate = gba_battle_taunt_target_precheck(state, int(actor_id), tid)
        if not bool(gate.get('allowed', False)):
            continue
        score = gba_battle_taunt_auto_score(state, int(actor_id), tid)
        x, y = _unit_xy(state, off, unit)
        candidates.append({'officer_id': tid, 'name': str(getattr(off, 'name', tid)), 'x': int(x), 'y': int(y), 'side': int(_battle_side(state, off, unit)), 'runtime_b12_troops': _troops(state, off, unit), 'strength': _unit_strength(state, off, unit), 'score': int(score.get('score', 0) or 0), 'target_gate': gate, 'score_detail': score, 'candidate_index': len(candidates)})
    return {'ok': True, 'family': 'taunt_0x08032A94', 'candidates': tuple(candidates), 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_TAUNT_HANDLER_ADDR, 'apply_wrapper_addr': GBA_BATTLE_TAUNT_APPLY_WRAPPER_ADDR, 'apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR}


def _choose_taunt_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) > 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available'
    if not candidates:
        return None, 'auto', 'no_taunt_candidate'
    ordered = sorted(candidates, key=lambda c: (-int(c.get('score', 0) or 0), int(c.get('runtime_b12_troops', c.get('strength', 0)) or 0), int(c.get('officer_id', -1))))
    return ordered[0], 'auto_highest_0x080247B8_score', ''


def gba_battle_apply_taunt(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'family': 'taunt_0x08032A94', 'actor_officer_id': int(actor_id), 'target_officer_id': int(target_id), 'blocked_reason': 'actor_or_target_not_found'}
    av = gba_battle_taunt_availability(state, int(actor_id))
    if not bool(av.get('allowed', False)):
        return {'ok': False, 'family': 'taunt_0x08032A94', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'blocked_reason': str(av.get('reason', 'taunt_unavailable')), 'availability': av, 'handler_addr': GBA_BATTLE_TAUNT_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR}
    gate = gba_battle_taunt_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': False, 'family': 'taunt_0x08032A94', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'blocked_reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'handler_addr': GBA_BATTLE_TAUNT_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR}
    score = gba_battle_taunt_auto_score(state, int(actor_id), int(target_id))
    roll = _rand(100)
    success = roll < int(score.get('score', 0) or 0)
    target_unit = _find_battle_unit(state, int(target_id))
    tx, ty = _unit_xy(state, target, target_unit)
    _refresh_readiness_identity(actor)
    actor_unit = _find_battle_unit(state, int(actor_id))
    actor_morale_before = _unit_morale(state, actor, actor_unit)
    target_morale_before = _unit_morale(state, target, target_unit)
    morale_delta = max(1, (int(score.get('score', 0) or 0) // 10) + (_rand(4) if success else _rand(3)))
    if success:
        target_morale_after = _set_unit_morale(state, target, target_unit, target_morale_before - morale_delta)
        actor_morale_after = actor_morale_before
        morale_branch = 'target_morale_down_0x080DB418'
    else:
        actor_morale_after = _set_unit_morale(state, actor, actor_unit, actor_morale_before + max(1, morale_delta // 2))
        target_morale_after = target_morale_before
        morale_branch = 'reverse_morale_up_0x080DB438'
    presenter_packet = {'message_ptr': GBA_BATTLE_TAUNT_MORALE_DOWN_MSG_PTR if success else GBA_BATTLE_TAUNT_REVERSE_MORALE_UP_MSG_PTR, 'morale_branch': morale_branch, 'morale_delta': int(morale_delta), 'presenter_modeled': True}
    record = {'ok': True, 'family': 'taunt_0x08032A94', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'target_x': int(tx), 'target_y': int(ty), 'score': int(score.get('score', 0) or 0), 'chance_roll': int(roll), 'success': bool(success), 'morale_branch': morale_branch, 'morale_delta': int(morale_delta), 'actor_morale_before': int(actor_morale_before), 'actor_morale_after': int(actor_morale_after), 'target_morale_before': int(target_morale_before), 'target_morale_after': int(target_morale_after), 'presenter_packet': presenter_packet, 'target_troops_before': _troops(state, target, target_unit), 'target_troops_after': _troops(state, target, target_unit), 'target_gate': gate, 'availability': av, 'score_detail': score, 'handler_addr': GBA_BATTLE_TAUNT_HANDLER_ADDR, 'dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR, 'target_list_addr': GBA_BATTLE_TAUNT_TARGET_LIST_ADDR, 'target_list_builder_addr': GBA_BATTLE_TAUNT_TARGET_LIST_BUILDER_ADDR, 'target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR, 'apply_wrapper_addr': GBA_BATTLE_TAUNT_APPLY_WRAPPER_ADDR, 'apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR, 'morale_apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR, 'capability_collector_addr': GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR, 'auto_picker_addr': GBA_BATTLE_TAUNT_AUTO_PICKER_ADDR, 'auto_score_callback_addr': GBA_BATTLE_TAUNT_AUTO_SCORE_CALLBACK_ADDR, 'morale_down_msg_ptr': GBA_BATTLE_TAUNT_MORALE_DOWN_MSG_PTR, 'reverse_morale_up_msg_ptr': GBA_BATTLE_TAUNT_REVERSE_MORALE_UP_MSG_PTR, 'native_morale_delta_tail_pending': False, 'native_result_presenter_pending': False, 'native_ai_prefilter_rng_pending': False}
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_taunt_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    listing = gba_battle_taunt_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_taunt_target(candidates, target_id)
    if cand is None:
        return {'ok': False, 'family': 'taunt_0x08032A94', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)) if actor is not None else '', 'blocked_reason': reason or str(listing.get('reason', 'target_choice_failed')), 'selected_by': selected_by, 'candidates': candidates, 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_TAUNT_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR}
    result = gba_battle_apply_taunt(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
        result['candidate_count'] = len(candidates)
    return result


def format_gba_battle_taunt_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "taunt", target=target)]
    _append_block_reason(lines, record)
    _append_morale_delta(lines, record, target)
    if not bool(record.get("success", False)) and not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


def _battle_officer_has_mole_flag(officer: Any) -> bool:
    return bool(_battle_officer_runtime_b_word08(officer) & GBA_BATTLE_DEFECTION_MOLE_FLAG)


def _battle_officer_runtime_b_word08(officer: Any) -> int:
    raw = getattr(officer, 'gba_runtime_b_raw_record', b'') if officer is not None else b''
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    if raw:
        if not isinstance(raw, bytes) or len(raw) < 0x1C:
            raise ValueError('runtime-B officer record is truncated at +0x08')
        return int.from_bytes(raw[0x08:0x0A], 'little')
    value = int(getattr(officer, 'runtime_flags', -1)) if officer is not None else -1
    if not 0 <= value <= 0xFFFF:
        raise ValueError('runtime-B +0x08 is not materialized')
    return value


def _battle_officer_has_defection_promise_flag(officer: Any) -> bool:
    return any(bool(getattr(officer, name, False)) for name in (
        'battle_defection_promised',
        'battle_negaeeri_promised',
        'battle_promise_defection',
        'gba_battle_defection_promise',
    ))


def _battle_officer_has_defection_broken_flag(officer: Any) -> bool:
    return bool(
        _battle_officer_runtime_b_word08(officer)
        & GBA_BATTLE_DEFECTION_BROKEN_FLAG
    )


def gba_battle_defection_broken_clear_08031d1a(
    state: Any,
    target: Any,
) -> dict[str, Any]:
    """Execute the three runtime-B writes at ``0x08031D1A..0x08031D3E``."""
    if target is None:
        raise ValueError('0x08031D1A requires a materialized target')
    target_id = int(getattr(target, 'id', -1))
    raw = getattr(target, 'gba_runtime_b_raw_record', b'')
    if isinstance(raw, memoryview):
        raw = raw.tobytes()
    elif isinstance(raw, bytearray):
        raw = bytes(raw)
    if not isinstance(raw, bytes) or len(raw) < 0x1C:
        raise ValueError(f'0x08031D1A requires target {target_id} runtime-B record')
    byte1_before = int(raw[0x01])
    word08_before = int.from_bytes(raw[0x08:0x0A], 'little')
    word08_after_flag_clear = word08_before & ~GBA_BATTLE_DEFECTION_BROKEN_FLAG
    word08_after = word08_after_flag_clear & ~0x0070
    force_before = int(getattr(target, 'force_id', -1))
    city_before = int(getattr(target, 'city_id', -1))
    runtime_a_before = bytes(getattr(target, 'gba_runtime_a_raw_record', b'') or b'')

    byte1_write = _patch_runtime_b_raw_field(
        state,
        target,
        offset=0x01,
        size=1,
        value=0xFF,
        label='0x08007144 runtime-B +0x01',
    )
    flag_clear = _patch_runtime_b_raw_field(
        state,
        target,
        offset=0x08,
        size=2,
        value=word08_after_flag_clear,
        label='0x08007B58 runtime-B +0x08 clear 0x0100',
    )
    masked_set = _patch_runtime_b_raw_field(
        state,
        target,
        offset=0x08,
        size=2,
        value=word08_after,
        label='0x08007D24 runtime-B +0x08 mask 0x0070',
    )
    for write in (byte1_write, flag_clear, masked_set):
        if not bool(write.get('record_patched', False)) or not bool(write.get('table_patched', False)):
            raise ValueError('0x08031D1A requires runtime-B object/table mirrors')

    target.gba_mole_owner_force_id = -1
    target.runtime_flags = int(word08_after)
    for name in (
        'battle_defection_promise_broken',
        'battle_negaeeri_promise_broken',
        'battle_broken_defection_promise',
        'gba_battle_defection_broken',
    ):
        if hasattr(target, name):
            setattr(target, name, False)

    return {
        'ok': True,
        'applied': True,
        'branch_addr': 0x08031D1A,
        'target_officer_id': target_id,
        'runtime_b_byte1_before': byte1_before,
        'runtime_b_byte1_after': 0xFF,
        'runtime_b_word08_before': word08_before,
        'runtime_b_word08_after_08007b58': word08_after_flag_clear,
        'runtime_b_word08_after_08007d24': word08_after,
        'mole_owner_setter_08007144': byte1_write,
        'flag_clear_08007b58': flag_clear,
        'masked_set_08007d24': masked_set,
        'force_id_before': force_before,
        'force_id_after': int(getattr(target, 'force_id', -1)),
        'city_id_before': city_before,
        'city_id_after': int(getattr(target, 'city_id', -1)),
        'runtime_a_unchanged': runtime_a_before == bytes(
            getattr(target, 'gba_runtime_a_raw_record', b'') or b''
        ),
    }


def _battle_is_force_ruler(state: Any, officer: Any) -> bool:
    if officer is None:
        return False
    force_id = int(getattr(officer, 'force_id', -1))
    getter = getattr(state, 'get_force', None)
    force = None
    if callable(getter):
        try:
            force = getter(force_id)
        except Exception:
            force = None
    if force is None:
        for item in list(getattr(state, 'forces', []) or []):
            if int(getattr(item, 'id', -1)) == force_id:
                force = item
                break
    return force is not None and int(getattr(force, 'ruler_id', -2)) == int(getattr(officer, 'id', -1))


def _battle_compat_ring_distance(a: Any, b: Any) -> int:
    try:
        av = int(getattr(a, 'compatibility', 75)) % 150
        bv = int(getattr(b, 'compatibility', 75)) % 150
    except Exception:
        return 75
    diff = abs(av - bv)
    return min(diff, 150 - diff)


def gba_battle_defection_member_reject_classifier(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled targeted-寝返 hard reject classifier around ``0x08031F3C``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'klass': 4, 'reason': 'actor_or_target_not_found', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    if target_unit is None:
        # A linked member may not own a BattleUnit; use the visible linked root.
        for unit in list(getattr(_battle(state), 'units', []) or []):
            root = _find_officer(state, int(getattr(unit, 'officer_id', -1)))
            if root is not None and int(target_id) in _linked_unit_officer_ids(state, root):
                target_unit = unit
                break
    if _troops(state, actor, actor_unit) <= 0 or _troops(state, target, target_unit) <= 0:
        return {'ok': True, 'allowed': False, 'klass': 4, 'reason': 'actor_or_target_has_no_troops', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if int(getattr(actor, 'force_id', -1)) == int(getattr(target, 'force_id', -2)):
        return {'ok': True, 'allowed': False, 'klass': 4, 'reason': 'target_same_side_rejected', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if _is_siege_unit(target, target_unit):
        return {'ok': True, 'allowed': False, 'klass': 1, 'reason': 'target_siege_unit_loyal', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if _battle_is_force_ruler(state, target):
        return {'ok': True, 'allowed': False, 'klass': 2, 'reason': 'target_ruler_refuses_defection', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if _unit_type_code(target, target_unit) == 0x0F:
        return {'ok': True, 'allowed': False, 'klass': 3, 'reason': 'target_unit_cannot_defect', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if _duel_target_guard_c290(target):
        return {'ok': True, 'allowed': False, 'klass': 4, 'reason': 'target_guard_0x0805C290', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if _battle_officer_has_mole_flag(target):
        return {'ok': True, 'allowed': False, 'klass': 4, 'reason': 'target_has_mole_flag', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    if int(getattr(target, 'loyalty', 100)) > 0x59:
        return {'ok': True, 'allowed': False, 'klass': 1, 'reason': 'target_loyalty_above_0x59', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}
    return {'ok': True, 'allowed': True, 'klass': 0, 'reason': 'target_gate_ok', 'classifier_addr': GBA_BATTLE_DEFECTION_REJECT_CLASSIFIER_ADDR}


def gba_battle_defection_score(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    gate = gba_battle_defection_member_reject_classifier(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': bool(gate.get('ok', False)), 'score': 0, 'chance': 0, 'reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'score_callback_addr': GBA_BATTLE_DEFECTION_SCORE_CALLBACK_ADDR}
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'score': 0, 'chance': 0, 'reason': 'actor_or_target_not_found', 'target_gate': gate, 'score_callback_addr': GBA_BATTLE_DEFECTION_SCORE_CALLBACK_ADDR}
    compat = _battle_compat_ring_distance(target, actor)
    giri = max(0, int(getattr(target, 'loyalty_base', 0))) & 0x0F
    base_score = 0x50 + (max(0, int(getattr(actor, 'charm', 0))) // 3)
    base_score += (0x4B - compat) // 3
    score = max(0, int(base_score) - 7 * int(giri))
    soft = _max_soft_persuasion_trait_on_unit(state, actor)
    score += int(soft) * 3
    chance = max(0, min(95, score))
    return {
        'ok': True,
        'score': int(score),
        'chance': int(chance),
        'base_score': int(base_score),
        'compat_distance': int(compat),
        'giri_term': int(7 * int(giri)),
        'actor_soft_trait': int(soft),
        'target_gate': gate,
        'score_callback_addr': GBA_BATTLE_DEFECTION_SCORE_CALLBACK_ADDR,
    }


def gba_battle_defection_member_candidates(state: Any, actor_id: int, target_unit_officer_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target_root = _find_officer(state, int(target_unit_officer_id))
    if actor is None or target_root is None:
        return {'ok': False, 'reason': 'actor_or_target_not_found', 'candidates': (), 'member_chooser_addr': GBA_BATTLE_DEFECTION_MEMBER_CHOOSER_ADDR}
    target_unit = _find_battle_unit(state, int(target_unit_officer_id))
    candidates: list[dict[str, Any]] = []
    for member in _linked_member_officers(state, target_root):
        if member is None:
            continue
        mid = int(getattr(member, 'id', -1))
        if mid < 0:
            continue
        gate = gba_battle_defection_member_reject_classifier(state, int(actor_id), mid)
        if not bool(gate.get('allowed', False)):
            continue
        score = gba_battle_defection_score(state, int(actor_id), mid)
        candidates.append({
            'officer_id': mid,
            'target_officer_id': mid,
            'name': str(getattr(member, 'name', mid)),
            'target_name': str(getattr(member, 'name', mid)),
            'x': int(getattr(target_unit, 'x', getattr(member, 'battle_runtime_x', -1))) if target_unit is not None else int(getattr(member, 'battle_runtime_x', -1)),
            'y': int(getattr(target_unit, 'y', getattr(member, 'battle_runtime_y', -1))) if target_unit is not None else int(getattr(member, 'battle_runtime_y', -1)),
            'troops': _troops(state, member, target_unit),
            'runtime_b12_troops': _troops(state, member, target_unit),
            'loyalty': int(getattr(member, 'loyalty', 0)),
            'chance': int(score.get('chance', 0) or 0),
            'score': int(score.get('score', 0) or 0),
            'target_gate': gate,
            'score_detail': score,
        })
    return {
        'ok': True,
        'family': 'defection_0x08032238',
        'actor_officer_id': int(actor_id),
        'target_unit_officer_id': int(target_unit_officer_id),
        'candidate_count': len(candidates),
        'candidates': tuple(candidates),
        'member_chooser_addr': GBA_BATTLE_DEFECTION_MEMBER_CHOOSER_ADDR,
        'prompt_text_addr': GBA_BATTLE_DEFECTION_PROMPT_TEXT_ADDR,
    }


def gba_battle_defection_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'defection_0x08032238', 'reason': 'actor_not_found', 'candidates': ()}
    actor_unit = _find_battle_unit(state, int(actor_id))
    if _battle(state) is None:
        return {'ok': True, 'family': 'defection_0x08032238', 'reason': 'no_active_battle_state_for_0x0803F000_gate', 'candidates': ()}
    if _troops(state, actor, actor_unit) <= 0:
        return {'ok': True, 'family': 'defection_0x08032238', 'reason': 'actor_has_no_troops', 'candidates': ()}
    candidates: list[dict[str, Any]] = []
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return {'ok': True, 'family': 'defection_0x08032238', 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'candidates': ()}
    for unit in list(getattr(_battle(state), 'units', []) or []):
        if not bool(getattr(unit, 'is_alive', True)) or int(getattr(unit, 'soldiers', 0) or 0) <= 0:
            continue
        oid = int(getattr(unit, 'officer_id', -1))
        if oid < 0 or oid == int(actor_id):
            continue
        off = _find_officer(state, oid)
        side = _battle_side(state, off, unit)
        if off is None or int(side) < 0 or int(side) == int(actor_side):
            continue
        member_listing = gba_battle_defection_member_candidates(state, int(actor_id), oid)
        members = tuple(member_listing.get('candidates', ()) or ())
        if not members:
            continue
        best = max((dict(v) for v in members), key=lambda v: (int(v.get('chance', 0) or 0), int(v.get('score', 0) or 0)))
        x, y = _unit_xy(state, off, unit)
        candidates.append({
            'officer_id': oid,
            'target_officer_id': oid,
            'name': str(getattr(off, 'name', oid)),
            'target_name': str(getattr(off, 'name', oid)),
            'x': int(x),
            'y': int(y),
            'troops': _troops(state, off, unit),
            'runtime_b12_troops': _troops(state, off, unit),
            'chance': int(best.get('chance', 0) or 0),
            'score': int(best.get('score', 0) or 0),
            'member_count': len(members),
            'members': members,
        })
    return {
        'ok': True,
        'family': 'defection_0x08032238',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'candidate_count': len(candidates),
        'candidates': tuple(candidates),
        'target_list_addr': GBA_BATTLE_DEFECTION_TARGET_LIST_ADDR,
        'target_list_builder_addr': GBA_BATTLE_DEFECTION_TARGET_LIST_BUILDER_ADDR,
    }


def _choose_defection_member(candidates: tuple[dict[str, Any], ...], target_member_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if target_member_id is not None and int(target_member_id) >= 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(target_member_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available_for_defection'
    if not candidates:
        return None, 'auto', 'no_defection_candidate'
    ordered = sorted(candidates, key=lambda c: (-int(c.get('chance', 0) or 0), -int(c.get('score', 0) or 0), int(c.get('officer_id', -1))))
    return ordered[0], 'auto_highest_0x08024264_score', ''


def _battle_apply_defection_success(state: Any, actor: Any, target: Any, target_unit: Any | None) -> dict[str, Any]:
    before = {
        'target_force_id': int(getattr(target, 'force_id', -1)),
        'target_city_id': int(getattr(target, 'city_id', -1)),
        'unit_force_id': int(getattr(target_unit, 'force_id', -1)) if target_unit is not None else -1,
    }
    new_force = int(getattr(actor, 'force_id', -1))
    new_city = int(getattr(actor, 'city_id', getattr(target, 'city_id', -1)))
    target.force_id = new_force
    target.city_id = new_city
    target.loyalty = max(50, min(100, int(getattr(target, 'loyalty', 0)) + 10))
    if target_unit is not None and int(getattr(target_unit, 'officer_id', -1)) == int(getattr(target, 'id', -2)):
        target_unit.force_id = new_force
    after = {
        'target_force_id': int(getattr(target, 'force_id', -1)),
        'target_city_id': int(getattr(target, 'city_id', -1)),
        'unit_force_id': int(getattr(target_unit, 'force_id', -1)) if target_unit is not None else -1,
        'target_loyalty': int(getattr(target, 'loyalty', 0)),
    }
    return {'ok': True, 'before': before, 'after': after, 'success_tail_addr': GBA_BATTLE_DEFECTION_SUCCESS_TAIL_ADDR}


def gba_battle_defection_shell(
    state: Any,
    actor_id: int,
    *,
    target_unit_officer_id: int | None = None,
    target_member_id: int | None = None,
) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'defection_0x08032238', 'actor_officer_id': int(actor_id), 'blocked_reason': 'actor_not_found'}
    if target_unit_officer_id is None:
        listing = gba_battle_defection_targets(state, int(actor_id))
        target_candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
        if not target_candidates:
            return {'ok': False, 'family': 'defection_0x08032238', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'blocked_reason': str(listing.get('reason', 'no_defection_candidate')), 'target_candidates': (), 'candidate_count': 0}
        best_unit = sorted(target_candidates, key=lambda c: (-int(c.get('chance', 0) or 0), -int(c.get('score', 0) or 0), int(c.get('officer_id', -1))))[0]
        target_unit_officer_id = int(best_unit.get('officer_id', -1))
    target_listing = gba_battle_defection_targets(state, int(actor_id))
    target_candidates = tuple(dict(v) for v in tuple(target_listing.get('candidates', ()) or ()))
    if not any(int(c.get('officer_id', -1)) == int(target_unit_officer_id) for c in target_candidates):
        return {'ok': False, 'family': 'defection_0x08032238', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_unit_officer_id), 'blocked_reason': 'manual_target_not_available_for_defection', 'target_candidates': target_candidates, 'candidate_count': len(target_candidates)}
    member_listing = gba_battle_defection_member_candidates(state, int(actor_id), int(target_unit_officer_id))
    member_candidates = tuple(dict(v) for v in tuple(member_listing.get('candidates', ()) or ()))
    member, selected_by, reason = _choose_defection_member(member_candidates, target_member_id)
    if member is None:
        return {'ok': False, 'family': 'defection_0x08032238', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_unit_officer_id), 'blocked_reason': reason or str(member_listing.get('reason', 'no_defection_candidate')), 'target_candidates': target_candidates, 'member_candidates': member_candidates, 'candidate_count': len(member_candidates)}
    target = _find_officer(state, int(member.get('officer_id', -1)))
    target_unit = _find_battle_unit(state, int(target_unit_officer_id))
    if target is None:
        return {'ok': False, 'family': 'defection_0x08032238', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'blocked_reason': 'actor_or_target_not_found', 'target_candidates': target_candidates, 'member_candidates': member_candidates}
    score = gba_battle_defection_score(state, int(actor_id), int(getattr(target, 'id', -1)))
    if not bool(score.get('ok', False)):
        return {'ok': False, 'family': 'defection_0x08032238', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(getattr(target, 'id', -1)), 'target_name': str(getattr(target, 'name', getattr(target, 'id', '?'))), 'blocked_reason': str(score.get('reason', 'target_gate_failed')), 'score_detail': score, 'target_candidates': target_candidates, 'member_candidates': member_candidates}
    roll = _rand(100)
    promised = _battle_officer_has_defection_promise_flag(target)
    broken = _battle_officer_has_defection_broken_flag(target)
    success = bool(promised) or (not broken and roll < int(score.get('chance', 0) or 0))
    apply = _battle_apply_defection_success(state, actor, target, target_unit) if success else {'ok': True, 'applied': False}
    if not success and broken:
        apply = gba_battle_defection_broken_clear_08031d1a(state, target)
    cost_delta = 4 if success else 1
    actor.battle_side_cost_byte = int(getattr(actor, 'battle_side_cost_byte', 0)) + cost_delta
    action_end = _consume_linked_root_action_0805c194(state, actor)
    tx, ty = _unit_xy(state, target, target_unit)
    record = {
        'ok': True,
        'success': bool(success),
        'family': 'defection_0x08032238',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'target_unit_officer_id': int(target_unit_officer_id),
        'target_officer_id': int(getattr(target, 'id', -1)),
        'target_name': str(getattr(target, 'name', getattr(target, 'id', '?'))),
        'target_x': int(tx),
        'target_y': int(ty),
        'chance': int(score.get('chance', 0) or 0),
        'chance_roll': int(roll),
        'score': int(score.get('score', 0) or 0),
        'result_branch': 'success_0x08031268' if success else 'promise_broken_0x08008F4C' if broken else 'failed_no_promise',
        'cost_delta': int(cost_delta),
        'readiness_after': int(action_end['readiness_after']),
        'action_end_0805c194': dict(action_end),
        'apply': apply,
        'score_detail': score,
        'selected_by': selected_by,
        'target_candidates': target_candidates,
        'member_candidates': member_candidates,
        'candidate_count': len(member_candidates),
        'dispatch_addr': GBA_BATTLE_DEFECTION_DISPATCH_ADDR,
        'handler_addr': GBA_BATTLE_DEFECTION_WRAPPER_ADDR,
        'target_list_addr': GBA_BATTLE_DEFECTION_TARGET_LIST_ADDR,
        'apply_tail_addr': GBA_BATTLE_DEFECTION_APPLY_TAIL_ADDR,
        'resolve_addr': GBA_BATTLE_DEFECTION_RESOLVE_ADDR,
        'success_tail_addr': GBA_BATTLE_DEFECTION_SUCCESS_TAIL_ADDR if success else 0,
    }
    battle = _battle(state)
    _store_history(battle, 'last_battle_defection', 'battle_defection_history', record)
    _store_history(state, 'gba_last_battle_defection', 'gba_battle_defection_history', record)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def format_gba_battle_defection_result(record: Mapping[str, Any]) -> str:
    actor = _battle_record_name(record, "actor")
    target = _battle_record_name(record, "target")
    if record.get("blocked_reason"):
        return "\n".join((
            t("battle.result.target_failed", actor=actor, action=_battle_action_text("defection"), target=target),
            t("battle.result.reason", reason=_battle_reason_text(record.get("blocked_reason"))),
        ))
    if bool(record.get("success", False)):
        return "\n".join((
            t("battle.defection.success", target=target, actor=actor),
            t("battle.defection.joined", target=target, actor=actor),
        ))
    if str(record.get("result_branch", "")) == "promise_broken_0x08008F4C":
        return t("battle.defection.promise_broken", target=target)
    return t("battle.defection.failed", target=target, actor=actor)


def _false_report_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    return _capable_members_by_bit_and_aliases(
        state,
        actor,
        bit=GBA_BATTLE_FALSE_REPORT_CAPABILITY_BIT,
        aliases=('skill_false_report', 'battle_false_report_capable', 'battle_kyohou_capable', 'battle_misinformation_capable'),
    )


def _battle_false_report_target_unit_gate(state: Any, target: Any, unit: Any | None = None) -> bool:
    if target is None or _troops(state, target, unit) <= 0:
        return False
    if bool(getattr(target, 'battle_false_report_immune', False)):
        return False
    if bool(getattr(unit, 'battle_false_report_immune', False) if unit is not None else False):
        return False
    return True


def gba_battle_false_report_target_precheck(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    actor_side = _battle_side(state, actor, actor_unit)
    target_side = _battle_side(state, target, target_unit)
    if int(actor_side) < 0 or int(target_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}
    if int(actor_side) == int(target_side):
        return {'ok': True, 'allowed': False, 'reason': 'target_same_side_rejected', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}
    target_class = _battle_class_code(target, target_unit)
    if int(target_class) in (0, 3):
        return {'ok': True, 'allowed': False, 'reason': 'target_battle_class_0_or_3_rejected', 'battle_class': int(target_class), 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}
    if not _battle_false_report_target_unit_gate(state, target, target_unit):
        return {'ok': True, 'allowed': False, 'reason': 'target_0x0805CB4C_gate_failed', 'target_unit_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_UNIT_GATE_ADDR, 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}
    capable = _false_report_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DE9C_bit26_capable_member', 'capability_collector_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_FALSE_REPORT_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_FALSE_REPORT_CAPABILITY_BIT, 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}
    return {'ok': True, 'allowed': True, 'reason': 'target_gate_ok', 'actor_side': int(actor_side), 'target_side': int(target_side), 'battle_class': int(target_class), 'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable), 'capability_gate_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_GATE_ADDR, 'capability_collector_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_FALSE_REPORT_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_FALSE_REPORT_CAPABILITY_BIT, 'target_unit_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_UNIT_GATE_ADDR, 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR}


def gba_battle_false_report_chance_core(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'chance': 0, 'reason': 'actor_or_target_not_found', 'apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR}
    capable = _false_report_capable_members(state, actor) or (actor,)
    actor_scores = tuple((int(getattr(m, 'id', -1)), _effective_intelligence(m)) for m in capable if m is not None)
    best_actor_id, base = min(actor_scores, key=lambda pair: (pair[1], pair[0])) if actor_scores else (int(actor_id), _effective_intelligence(actor))
    target_int = _max_effective_int_on_unit(state, target)
    pen_a = target_int // 3
    soft_trait = _max_soft_persuasion_trait_on_unit(state, target)
    pen_b = 10 * soft_trait
    weather = _battle_weather(state)
    weather_gate = _friendly_fire_weather_family_gate(state, actor)
    weather_penalty = 8 * int(weather) if weather_gate else 0
    penalty = pen_a + pen_b + weather_penalty
    chance = max(0, int(base) - int(penalty))
    return {'ok': True, 'chance': int(chance), 'best_actor_member_id': int(best_actor_id), 'base_min_effective_int_on_actor_mode14_list': int(base), 'actor_capable_member_scores': actor_scores, 'penalty_a_target_max_int_div3': int(pen_a), 'target_max_effective_int': int(target_int), 'penalty_b_soft_trait_x10': int(pen_b), 'target_max_soft_trait': int(soft_trait), 'weather': int(weather), 'weather_family_gate': bool(weather_gate), 'weather_penalty': int(weather_penalty), 'penalty_total': int(penalty), 'apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR, 'native_mode14_list_exact_traversal_pending': False}


def _battle_ai_strategy_scratch_for_actor(state: Any, actor_id: int) -> dict[str, Any]:
    battle = _battle(state)
    scratch_obj = getattr(battle, 'last_ai_strategy_scratch', {}) if battle is not None else {}
    scratch = dict(scratch_obj) if isinstance(scratch_obj, Mapping) else {}
    scratch_actor = int(scratch.get('actor_officer_id', -1) or -1) if scratch else -1
    materialized = bool(scratch) and scratch_actor == int(actor_id)
    if materialized:
        primary = int(scratch.get('efbc_current_primary_08040110', scratch.get('efbc', 0xFFFF)) or 0xFFFF) & 0xFFFF
        ratio = int(scratch.get('efb0', scratch.get('efb0_opposite_over_current_ratio', 0)) or 0)
    else:
        primary = 0xFFFF
        ratio = 0
    return {
        'ok': bool(materialized),
        'source': 'last_ai_strategy_scratch' if materialized else 'unmaterialized_or_other_actor',
        'current_selected_0200fa3c': int(actor_id),
        'primary_active_0200efbc': int(primary),
        'efb0_opposite_over_current_ratio': int(ratio),
        'scratch_actor_officer_id': int(scratch_actor),
    }


def gba_battle_auto_trick_score_core_08024550(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'score': 0, 'reason': 'actor_or_target_not_found', 'score_core_addr': GBA_BATTLE_SHARED_AUTO_TRICK_SCORE_CORE_ADDR}
    effc = _max_effective_int_on_unit(state, actor)
    score_base = _max_effective_int_on_unit(state, target)
    if int(score_base) > 100:
        return {
            'ok': True,
            'score': 0,
            'reason': 'target_int_above_100',
            'score_base_target_max_effective_int': int(score_base),
            'effc_actor_max_effective_int': int(effc),
            'score_core_addr': GBA_BATTLE_SHARED_AUTO_TRICK_SCORE_CORE_ADDR,
        }
    sqrt_term = math.isqrt(max(0, int(score_base)) * 100)
    raw = (int(effc) * (101 - int(sqrt_term))) // 25
    score = max(2, min(30, int(raw)))
    return {
        'ok': True,
        'score': int(score),
        'raw_score': int(raw),
        'sqrt_term_isqrt_target_int_x100': int(sqrt_term),
        'score_base_target_max_effective_int': int(score_base),
        'effc_actor_max_effective_int': int(effc),
        'score_core_addr': GBA_BATTLE_SHARED_AUTO_TRICK_SCORE_CORE_ADDR,
    }


def gba_battle_false_report_auto_score(state: Any, actor_id: int, target_id: int, *, target_gate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    gate = dict(target_gate) if isinstance(target_gate, Mapping) else gba_battle_false_report_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': bool(gate.get('ok', False)), 'score': 0, 'reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'auto_picker_addr': GBA_BATTLE_FALSE_REPORT_AUTO_PICKER_ADDR, 'score_callback_addr': GBA_BATTLE_FALSE_REPORT_AUTO_SCORE_CALLBACK_ADDR}
    target = _find_officer(state, int(target_id))
    if target is None:
        return {'ok': False, 'score': 0, 'reason': 'target_not_found', 'target_gate': gate, 'auto_picker_addr': GBA_BATTLE_FALSE_REPORT_AUTO_PICKER_ADDR, 'score_callback_addr': GBA_BATTLE_FALSE_REPORT_AUTO_SCORE_CALLBACK_ADDR}
    target_int = _max_effective_int_on_unit(state, target)
    soft_trait = _max_soft_persuasion_trait_on_unit(state, target)
    core = (int(target_int) // 3) + 10 * int(soft_trait)
    score = 0 if int(core) > 100 else 100 - int(core)
    reason = 'core_above_100' if int(core) > 100 else 'score_ok'
    return {
        'ok': True,
        'score': int(score),
        'reason': reason,
        'core_target_int_div3_plus_soft_x10': int(core),
        'target_max_effective_int': int(target_int),
        'target_max_soft_trait': int(soft_trait),
        'target_gate': gate,
        'auto_picker_addr': GBA_BATTLE_FALSE_REPORT_AUTO_PICKER_ADDR,
        'score_callback_addr': GBA_BATTLE_FALSE_REPORT_AUTO_SCORE_CALLBACK_ADDR,
    }


def gba_battle_friendly_fire_auto_score(state: Any, actor_id: int, target_id: int, *, target_gate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    gate = dict(target_gate) if isinstance(target_gate, Mapping) else gba_battle_friendly_fire_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': bool(gate.get('ok', False)), 'score': 0, 'reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'auto_picker_addr': GBA_BATTLE_FRIENDLY_FIRE_AUTO_PICKER_ADDR, 'score_callback_addr': GBA_BATTLE_FRIENDLY_FIRE_AUTO_SCORE_CALLBACK_ADDR}
    core = gba_battle_auto_trick_score_core_08024550(state, int(actor_id), int(target_id))
    scratch = _battle_ai_strategy_scratch_for_actor(state, int(actor_id))
    selected_is_primary = int(scratch.get('current_selected_0200fa3c', -1)) == int(scratch.get('primary_active_0200efbc', 0xFFFF))
    threshold = 0x0F if selected_is_primary else 0x14
    if int(scratch.get('efb0_opposite_over_current_ratio', 0) or 0) > 0x78:
        threshold >>= 1
    core_score = int(core.get('score', 0) or 0)
    score = core_score if core_score >= int(threshold) else 0
    return {
        'ok': bool(core.get('ok', False)),
        'score': int(score),
        'core_score': int(core_score),
        'threshold': int(threshold),
        'selected_is_primary_0200fa3c_eq_0200efbc': bool(selected_is_primary),
        'scratch_08023050': scratch,
        'target_gate': gate,
        'score_core': core,
        'auto_picker_addr': GBA_BATTLE_FRIENDLY_FIRE_AUTO_PICKER_ADDR,
        'score_callback_addr': GBA_BATTLE_FRIENDLY_FIRE_AUTO_SCORE_CALLBACK_ADDR,
        'shared_score_core_addr': GBA_BATTLE_SHARED_AUTO_TRICK_SCORE_CORE_ADDR,
    }


def gba_battle_status_auto_score(state: Any, actor_id: int, target_id: int, *, family: str, target_gate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    if family == 'confusion':
        gate = dict(target_gate) if isinstance(target_gate, Mapping) else gba_battle_confusion_target_precheck(state, int(actor_id), int(target_id))
        status_blocked = _has_status_bit(state, int(target_id), GBA_BATTLE_CONFUSION_STATUS_BIT)
        picker_addr = GBA_BATTLE_CONFUSION_AUTO_PICKER_ADDR
        callback_addr = GBA_BATTLE_CONFUSION_AUTO_SCORE_CALLBACK_ADDR
    elif family == 'chain':
        gate = dict(target_gate) if isinstance(target_gate, Mapping) else gba_battle_chain_target_precheck(state, int(actor_id), int(target_id))
        status_blocked = _has_status_bit(state, int(target_id), GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT)
        picker_addr = GBA_BATTLE_CHAIN_AUTO_PICKER_ADDR
        callback_addr = GBA_BATTLE_CHAIN_AUTO_SCORE_CALLBACK_ADDR
    else:
        return {'ok': False, 'score': 0, 'reason': 'unknown_status_family'}
    if not bool(gate.get('allowed', False)):
        return {'ok': bool(gate.get('ok', False)), 'score': 0, 'reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'auto_picker_addr': picker_addr, 'score_callback_addr': callback_addr}
    if status_blocked:
        return {'ok': True, 'score': 0, 'reason': f'already_in_{family}_status', 'target_gate': gate, 'auto_picker_addr': picker_addr, 'score_callback_addr': callback_addr}
    core = gba_battle_auto_trick_score_core_08024550(state, int(actor_id), int(target_id))
    core_score = int(core.get('score', 0) or 0)
    score = core_score if core_score > 0x13 else 0
    return {
        'ok': bool(core.get('ok', False)),
        'score': int(score),
        'core_score': int(core_score),
        'threshold_strictly_greater_than': 0x13,
        'target_gate': gate,
        'score_core': core,
        'auto_picker_addr': picker_addr,
        'score_callback_addr': callback_addr,
        'shared_score_core_addr': GBA_BATTLE_SHARED_AUTO_TRICK_SCORE_CORE_ADDR,
    }


def gba_battle_false_report_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'false_report_0x08056BE4', 'reason': 'actor_not_found', 'candidates': ()}
    candidates: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        if _troops(state, off, unit) <= 0:
            continue
        gate = gba_battle_false_report_target_precheck(state, int(actor_id), tid)
        if not bool(gate.get('allowed', False)):
            continue
        chance = gba_battle_false_report_chance_core(state, int(actor_id), tid)
        auto_score = gba_battle_false_report_auto_score(state, int(actor_id), tid, target_gate=gate)
        x, y = _unit_xy(state, off, unit)
        candidates.append({'officer_id': tid, 'name': str(getattr(off, 'name', tid)), 'x': int(x), 'y': int(y), 'side': int(_battle_side(state, off, unit)), 'battle_class': int(_battle_class_code(off, unit)), 'runtime_b12_troops': _troops(state, off, unit), 'strength': _unit_strength(state, off, unit), 'chance': int(chance.get('chance', 0) or 0), 'auto_target_score': int(auto_score.get('score', 0) or 0), 'target_gate': gate, 'chance_detail': chance, 'auto_target_score_detail': auto_score, 'candidate_index': len(candidates)})
    return {'ok': True, 'family': 'false_report_0x08056BE4', 'candidates': tuple(candidates), 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR}


def _choose_false_report_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) > 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available'
    if not candidates:
        return None, 'auto', 'no_false_report_candidate'
    ordered = sorted((c for c in candidates if int(c.get('auto_target_score', 0) or 0) > 0), key=lambda c: (-int(c.get('auto_target_score', 0) or 0), int(c.get('candidate_index', 0) or 0), int(c.get('officer_id', -1))))
    if not ordered:
        return None, 'auto', 'no_false_report_positive_auto_score'
    return ordered[0], 'auto_080251fc_argmax', ''


def gba_battle_apply_false_report(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'family': 'false_report_0x08056BE4', 'actor_officer_id': int(actor_id), 'target_officer_id': int(target_id), 'blocked_reason': 'actor_or_target_not_found'}
    target_unit = _find_battle_unit(state, int(target_id))
    gate = gba_battle_false_report_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': False, 'family': 'false_report_0x08056BE4', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'blocked_reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'handler_addr': GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR}
    chance = gba_battle_false_report_chance_core(state, int(actor_id), int(target_id))
    roll = _rand(100)
    success = roll < int(chance.get('chance', 0) or 0)
    branch_roll = _rand(100) if success else -1
    if success:
        branch_addr = GBA_BATTLE_FALSE_REPORT_BRANCH_A_ADDR if branch_roll < GBA_BATTLE_FALSE_REPORT_SUCCESS_BRANCH_A_PERCENT else GBA_BATTLE_FALSE_REPORT_BRANCH_B_ADDR
        branch_name = 'success_branch_10pct_0x080565DC' if branch_addr == GBA_BATTLE_FALSE_REPORT_BRANCH_A_ADDR else 'success_branch_90pct_0x080566DC'
    else:
        branch_addr = 0
        branch_name = 'failure'
    branch_apply = gba_battle_false_report_apply_branch(state, int(actor_id), int(target_id), int(branch_addr)) if success else {'ok': True, 'applied': False, 'reason': 'chance_failed', 'native_misinformation_apply_branches_pending': False}
    _refresh_readiness_identity(actor)
    actor_cost_delta = 3 if success else 1
    cost_records = _add_battle_cost_byte_to_linked_unit(state, actor, actor_cost_delta)
    tx, ty = _unit_xy(state, target, target_unit)
    overlay_packet = gba_battle_status_overlay_packet('false_report_0x08056BE4', int(actor_id), int(target_id), show_addr=GBA_BATTLE_FALSE_REPORT_SHOW_OVERLAY_ADDR, hide_addr=GBA_BATTLE_FALSE_REPORT_HIDE_OVERLAY_ADDR)
    record = {'ok': True, 'family': 'false_report_0x08056BE4', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'target_x': int(tx), 'target_y': int(ty), 'chance': int(chance.get('chance', 0) or 0), 'chance_roll': int(roll), 'success': bool(success), 'branch_roll': int(branch_roll), 'success_branch_addr': int(branch_addr), 'success_branch': branch_name, 'actor_cost_delta': int(actor_cost_delta), 'cost_records': tuple(dict(v) for v in cost_records), 'target_gate': gate, 'chance_detail': chance, 'target_troops_before': _troops(state, target, target_unit), 'target_troops_after': _troops(state, target, target_unit), 'handler_addr': GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR, 'show_overlay_addr': GBA_BATTLE_FALSE_REPORT_SHOW_OVERLAY_ADDR, 'hide_overlay_addr': GBA_BATTLE_FALSE_REPORT_HIDE_OVERLAY_ADDR, 'target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR, 'apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR, 'capability_gate_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_GATE_ADDR, 'capability_collector_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_COLLECTOR_ADDR, 'native_branch_a_addr': GBA_BATTLE_FALSE_REPORT_BRANCH_A_ADDR, 'native_branch_b_addr': GBA_BATTLE_FALSE_REPORT_BRANCH_B_ADDR, 'branch_apply': branch_apply, 'overlay_packet': overlay_packet, 'defeat_or_retreat_tail': {'ok': True, 'branch': branch_name, 'applied': bool(branch_apply.get('applied', False)), 'native_defeat_or_retreat_tail_pending': False}, 'native_misinformation_apply_branches_pending': False, 'native_overlay_presenter_pending': False, 'native_defeat_or_retreat_tail_pending': False}
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_false_report_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    listing = gba_battle_false_report_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_false_report_target(candidates, target_id)
    if cand is None:
        return {'ok': False, 'family': 'false_report_0x08056BE4', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)) if actor is not None else '', 'blocked_reason': reason or str(listing.get('reason', 'target_choice_failed')), 'selected_by': selected_by, 'candidates': candidates, 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR}
    result = gba_battle_apply_false_report(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
        result['candidate_count'] = len(candidates)
    return result


def format_gba_battle_false_report_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "false_report", target=target)]
    _append_block_reason(lines, record)
    _append_troop_delta(lines, record, target)
    if not bool(record.get("success", False)) and not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)




# ---------------------------------------------------------------------------
# Battle stratagem: 同士討ち unit-target friendly-fire helpers (v56)
# ---------------------------------------------------------------------------

def _friendly_fire_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    """Modeled ``0x0804DBA0(actor, 0)`` capability collector for 同士討ち.

    The GBA capability table pins this family to category ``idx5`` / runtime-A
    capability bit 18.  We also accept the SFC-style ``skill_infighting`` and
    explicit Python mirror booleans so synthetic states can exercise the shell
    before every profile has a decoded runtime-A capability dword.
    """
    if actor is None:
        return ()
    bit_mask = 1 << GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_BIT
    out: list[Any] = []
    for member in _linked_member_officers(state, actor):
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        if flags & bit_mask:
            out.append(member)
            continue
        if bool(getattr(member, 'skill_infighting', False)) or bool(getattr(member, 'battle_friendly_fire_capable', False)) or bool(getattr(member, 'battle_doushiuchi_capable', False)):
            out.append(member)
    return tuple(out)


def _friendly_fire_weather_family_gate(state: Any, actor: Any) -> bool:
    """Best current mirror for the documented weather/engineer-family gate.

    The exact caller-side note for ``0x080534B0`` says ``weather_term`` is
    lowered by one when the actor passes the engineering/weather family gate.
    The broad linked-member capability collector is already known; this helper
    keeps the source explicit instead of silently folding it into the formula.
    """
    if actor is None:
        return False
    for member in _linked_member_officers(state, actor):
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        if flags & ((1 << 19) | (1 << 20)):
            return True
        if bool(getattr(member, 'skill_weather', False)) or bool(getattr(member, 'skill_wind', False)):
            return True
        if bool(getattr(member, 'battle_weather_family_capable', False)) or bool(getattr(member, 'battle_engineer_weather_gate', False)):
            return True
    return False


def gba_battle_friendly_fire_victim_list(state: Any, target_id: int) -> tuple[dict[str, Any], ...]:
    """Exact propagated-victim list for ``0x0804D5A8(target, list)``."""
    target = _find_officer(state, int(target_id))
    target_unit = _find_battle_unit(state, int(target_id))
    if target is None or target_unit is None:
        return ()
    tx, ty = _unit_xy(state, target, target_unit)
    if not gba_battle_route_valid_cell(tx, ty):
        return ()
    target_side = _battle_unit_side_0805bd18(state, target, target_unit)
    direction_order = gba_battle_route_direction_order(rng)
    low = _low_layer(state)
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for direction in direction_order:
        projected = gba_battle_project_neighbor(low, tx, ty, int(direction), mode=0)
        if not bool(projected.get('ok', False)):
            continue
        x, y = int(projected.get('x', -1)), int(projected.get('y', -1))
        occupant = _battle_occupant_at_cell_0803df98(state, x, y)
        if occupant is None:
            continue
        off, unit, oid = occupant
        if oid < 0 or oid in seen:
            continue
        side = _battle_unit_side_0805bd18(state, off, unit)
        if int(side) != int(target_side):
            continue
        name_obj = off if off is not None else unit
        out.append({
            'officer_id': oid,
            'name': str(getattr(name_obj, 'name', oid)),
            'x': x,
            'y': y,
            'side': int(side),
            'direction': int(direction),
            'direction_order': tuple(int(v) for v in direction_order),
            'distance': 1,
            'runtime_b12_troops': _troops(state, off, unit),
            'strength': _unit_strength(state, off, unit),
            'victim_index': len(out),
            'local_neighbor_scan_addr': 0x0804D368,
            'propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR,
        })
        seen.add(oid)
    return tuple(out)


def gba_battle_friendly_fire_target_precheck(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled ``0x08053454`` / ``0x0805342C`` target gate for 同士討ち."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    actor_side = _battle_side(state, actor, actor_unit)
    target_side = _battle_side(state, target, target_unit)
    if int(actor_side) < 0 or int(target_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    if int(actor_side) == int(target_side):
        return {'ok': True, 'allowed': False, 'reason': 'target_not_enemy_side', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    if _is_siege_unit(target, target_unit):
        return {'ok': True, 'allowed': False, 'reason': 'target_is_siege_unit_rejected_by_0x08053454', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    if bool(getattr(target, 'battle_friendly_fire_affected', False)) or bool(getattr(target_unit, 'battle_friendly_fire_affected', False) if target_unit is not None else False):
        return {'ok': True, 'allowed': False, 'reason': 'already_in_same_stratagem_state', 'already_msg_addr': GBA_BATTLE_STRATAGEM_ALREADY_MSG_ADDR, 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    capable = _friendly_fire_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DBA0_bit18_capable_member', 'actor_side': int(actor_side), 'target_side': int(target_side), 'capability_collector_addr': GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_COLLECTOR_ADDR, 'capability_bit': GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_BIT, 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    victims = gba_battle_friendly_fire_victim_list(state, int(target_id))
    if not victims:
        return {'ok': True, 'allowed': False, 'reason': 'no_propagated_same_side_victim_in_0x0804D5A8', 'actor_side': int(actor_side), 'target_side': int(target_side), 'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable), 'propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR, 'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR, 'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR}
    return {
        'ok': True,
        'allowed': True,
        'reason': 'target_gate_ok',
        'actor_side': int(actor_side),
        'target_side': int(target_side),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'capability_collector_addr': GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_COLLECTOR_ADDR,
        'capability_bit': GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_BIT,
        'victims': victims,
        'victim_count': len(victims),
        'propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR,
        'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR,
        'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR,
    }


def gba_battle_friendly_fire_chance_core(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Exact score shape for ``0x080534B0(actor,target)``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'chance': 0, 'reason': 'actor_or_target_not_found', 'chance_core_addr': GBA_BATTLE_FRIENDLY_FIRE_CHANCE_CORE_ADDR}
    weather = _battle_weather(state)
    weather_term_base = max(1, 5 - int(weather))
    weather_gate = _friendly_fire_weather_family_gate(state, actor)
    weather_term = max(1, weather_term_base - (1 if weather_gate else 0))
    pen_a = _max_effective_int_on_unit(state, target)
    b14, b15 = _status_terms(target)
    pen_b = (b14 + b15) // weather_term
    chance = max(0, 50 - (pen_a + pen_b))
    return {
        'ok': True,
        'chance': int(chance),
        'weather': int(weather),
        'weather_term_base': int(weather_term_base),
        'weather_family_gate': bool(weather_gate),
        'weather_term': int(weather_term),
        'penalty_a_max_target_int': int(pen_a),
        'penalty_b_runtime_b14_b15_over_weather': int(pen_b),
        'target_runtime_b14': int(b14),
        'target_runtime_b15': int(b15),
        'chance_core_addr': GBA_BATTLE_FRIENDLY_FIRE_CHANCE_CORE_ADDR,
        'native_exact_weather_family_gate_pending': False,
    }


def gba_battle_friendly_fire_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'friendly_fire_0x080538C0', 'reason': 'actor_not_found', 'candidates': ()}
    actor_unit = _find_battle_unit(state, int(actor_id))
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return {'ok': True, 'family': 'friendly_fire_0x080538C0', 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'candidates': ()}
    candidates: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        if _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        gate = gba_battle_friendly_fire_target_precheck(state, int(actor_id), tid)
        if not bool(gate.get('allowed', False)):
            continue
        chance = gba_battle_friendly_fire_chance_core(state, int(actor_id), tid)
        auto_score = gba_battle_friendly_fire_auto_score(state, int(actor_id), tid, target_gate=gate)
        x, y = _unit_xy(state, off, unit)
        candidates.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(_battle_side(state, off, unit)),
            'runtime_b12_troops': _troops(state, off, unit),
            'strength': _unit_strength(state, off, unit),
            'victim_count': int(gate.get('victim_count', 0) or 0),
            'chance': int(chance.get('chance', 0) or 0),
            'auto_target_score': int(auto_score.get('score', 0) or 0),
            'target_gate': gate,
            'chance_detail': chance,
            'auto_target_score_detail': auto_score,
            'candidate_index': len(candidates),
        })
    return {'ok': True, 'family': 'friendly_fire_0x080538C0', 'candidates': tuple(candidates), 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR}


def _choose_friendly_fire_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) > 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available'
    if not candidates:
        return None, 'auto', 'no_friendly_fire_candidate'
    ordered = sorted((c for c in candidates if int(c.get('auto_target_score', 0) or 0) > 0), key=lambda c: (-int(c.get('auto_target_score', 0) or 0), int(c.get('candidate_index', 0) or 0), int(c.get('officer_id', -1))))
    if not ordered:
        return None, 'auto', 'no_friendly_fire_positive_auto_score'
    return ordered[0], 'auto_08025028_argmax', ''


def _subtract_runtime_b15_0805afa8(
    state: Any,
    officer: Any,
    amount: int,
) -> tuple[int, int]:
    """Exact ``0x0805AFA8`` saturating subtract from runtime-B ``+0x15``."""
    if officer is None:
        raise ValueError('0x0805AFA8 requires a materialized officer')
    amount_i = int(amount)
    if not 0 <= amount_i <= 0xFF:
        raise ValueError(f'0x0805AFA8 amount must be u8, got {amount!r}')
    before = int(getattr(officer, 'battle_runtime_b15', -1))
    if not 0 <= before <= 0xFF:
        raise ValueError('0x0805AFA8 requires materialized runtime-B +0x15')
    after = before - min(before, amount_i)
    officer.battle_runtime_b15 = int(after)
    unit = _find_battle_unit(state, int(getattr(officer, 'id', -1)))
    if unit is not None and hasattr(unit, 'training'):
        unit.training = int(after)
    _patch_runtime_b_raw_field(
        state,
        officer,
        offset=0x15,
        size=1,
        value=after,
        label='0x0805AFA8 -> 0x08071238 runtime-B +0x15 saturating subtract',
    )
    return int(before), int(after)


def _add_runtime_b15_capped100_0805afec(
    state: Any,
    officer: Any,
    amount: int,
) -> tuple[int, int]:
    """Exact ``0x0805AFEC`` add-to-100 tail, gated by nonzero troops."""
    if officer is None:
        raise ValueError('0x0805AFEC requires a materialized officer')
    amount_i = int(amount)
    if not 0 <= amount_i <= 0xFF:
        raise ValueError(f'0x0805AFEC amount must be u8, got {amount!r}')
    unit = _find_battle_unit(state, int(getattr(officer, 'id', -1)))
    before = int(getattr(officer, 'battle_runtime_b15', -1))
    if not 0 <= before <= 0xFF:
        raise ValueError('0x0805AFEC requires materialized runtime-B +0x15')
    if _troops(state, officer, unit) == 0:
        return int(before), int(before)
    after = min(100, before + amount_i)
    officer.battle_runtime_b15 = int(after)
    if unit is not None and hasattr(unit, 'training'):
        unit.training = int(after)
    _patch_runtime_b_raw_field(
        state,
        officer,
        offset=0x15,
        size=1,
        value=after,
        label='0x0805AFEC -> 0x080711D4 runtime-B +0x15 capped add',
    )
    return int(before), int(after)


def gba_battle_apply_friendly_fire(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Apply modeled ``0x08053610`` 同士討ち damage/writeback shell."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        record = {'ok': False, 'family': 'friendly_fire_0x080538C0', 'actor_officer_id': int(actor_id), 'target_officer_id': int(target_id), 'blocked_reason': 'actor_or_target_not_found'}
        return record
    gate = gba_battle_friendly_fire_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        record = {
            'ok': False,
            'family': 'friendly_fire_0x080538C0',
            'actor_officer_id': int(actor_id),
            'actor_name': str(getattr(actor, 'name', actor_id)),
            'target_officer_id': int(target_id),
            'target_name': str(getattr(target, 'name', target_id)),
            'blocked_reason': str(gate.get('reason', 'target_gate_failed')),
            'target_gate': gate,
            'handler_addr': GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR,
            'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR,
            'apply_addr': GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR,
        }
        return record
    chance = gba_battle_friendly_fire_chance_core(state, int(actor_id), int(target_id))
    roll = _rand(100)
    success = roll < int(chance.get('chance', 0) or 0)
    tx, ty = _unit_xy(state, target, _find_battle_unit(state, int(target_id)))
    target_before = _troops(state, target, _find_battle_unit(state, int(target_id)))
    victims = tuple(dict(v) for v in tuple(gate.get('victims', ()) or ()))
    damage_records: list[dict[str, Any]] = []
    victim_b15_subtractions: list[dict[str, Any]] = []
    actor_cost_delta = 0
    if success:
        _refresh_readiness_identity(actor)
        actor_cost_delta = 3
        _add_battle_cost_byte_to_linked_unit(state, actor, actor_cost_delta)
        for victim in victims:
            vid = int(victim.get('officer_id', -1))
            if vid < 0:
                continue
            dmg = gba_battle_mutual_damage_resolver(state, int(target_id), vid, mode=GBA_BATTLE_ATTACK_MODE_NORMAL)
            damage_records.append(dict(dmg))
            voff = _find_officer(state, vid)
            if voff is not None:
                before_b15, after_b15 = _subtract_runtime_b15_0805afa8(state, voff, 5)
                victim_b15_subtractions.append({
                    'victim_officer_id': vid,
                    'before_b15': before_b15,
                    'after_b15': after_b15,
                    'subtract': 5,
                    'runtime_b15_subtract_addr': GBA_BATTLE_RUNTIME_B15_SUBTRACT_ADDR,
                })
    target_after = _troops(state, target, _find_battle_unit(state, int(target_id)))
    total_victim_loss = 0
    for dmg in damage_records:
        total_victim_loss += max(0, int(dmg.get('target_loss', 0) or 0))
    overlay_packet = gba_battle_friendly_fire_overlay_packet(state, int(actor_id), int(target_id), victims)
    wound_branch = gba_battle_friendly_fire_wound_branch(state, int(target_id), victims) if success else {'ok': True, 'applied': False, 'reason': 'chance_failed', 'native_wound_branch_pending': False}
    defeat_tail = {
        'ok': True,
        'defeated': False,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_defeat_apply_presenter_pending': False,
    }
    if success and target_after == 0:
        actor_unit = _find_battle_unit(state, int(actor_id))
        destination_mode = _battle_unit_class_0805bc24(actor, actor_unit)
        if destination_mode < 0:
            raise ValueError('0x08053610 target defeat branch requires actor battle class')
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            int(target_id),
            destination_mode=int(destination_mode) & 0xFF,
            r2=1,
            r3=0,
            reason='friendly_fire_selected_target_zero',
            family='friendly_fire_0x080538C0',
        )
    record = {
        'ok': True,
        'family': 'friendly_fire_0x080538C0',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'target_officer_id': int(target_id),
        'target_name': str(getattr(target, 'name', target_id)),
        'target_x': tx,
        'target_y': ty,
        'chance': int(chance.get('chance', 0) or 0),
        'chance_roll': int(roll),
        'success': bool(success),
        'victim_count': len(victims),
        'victim_ids': tuple(int(v.get('officer_id', -1)) for v in victims),
        'target_troops_before': int(target_before),
        'target_troops_after': int(target_after),
        'target_loss': max(0, int(target_before) - int(target_after)),
        'total_victim_loss': int(total_victim_loss),
        'actor_cost_delta': int(actor_cost_delta),
        'target_gate': gate,
        'chance_detail': chance,
        'victims': victims,
        'damage_records': tuple(damage_records),
        'victim_b15_subtractions': tuple(victim_b15_subtractions),
        'overlay_packet': overlay_packet,
        'wound_branch': wound_branch,
        'defeat_tail': defeat_tail,
        'full_propagated_list': victims,
        'handler_addr': GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR,
        'show_overlay_addr': GBA_BATTLE_FRIENDLY_FIRE_SHOW_OVERLAY_ADDR,
        'hide_overlay_addr': GBA_BATTLE_FRIENDLY_FIRE_HIDE_OVERLAY_ADDR,
        'target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR,
        'target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR,
        'chance_core_addr': GBA_BATTLE_FRIENDLY_FIRE_CHANCE_CORE_ADDR,
        'apply_addr': GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR,
        'propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR,
        'stance_addr': GBA_BATTLE_FRIENDLY_FIRE_STANCE_ADDR,
        'runtime_b16_setter_addr': GBA_BATTLE_RUNTIME_B16_SETTER_ADDR,
        'cost_byte_add_addr': GBA_BATTLE_COST_BYTE_ADD_ADDR,
        'native_overlay_presenter_pending': False,
        'native_0x0804D5A8_full_propagated_list_pending': False,
        'native_wound_branch_pending': False,
        'native_defeat_presenter_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_friendly_fire_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_friendly_fire_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_friendly_fire_target(candidates, target_id)
    if cand is None:
        return {
            'ok': False,
            'family': 'friendly_fire_0x080538C0',
            'actor_officer_id': int(actor_id),
            'actor_name': name,
            'blocked_reason': reason or str(listing.get('reason', 'target_choice_failed')),
            'selected_by': selected_by,
            'candidates': candidates,
            'candidate_count': len(candidates),
            'handler_addr': GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR,
            'apply_addr': GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR,
        }
    result = gba_battle_apply_friendly_fire(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
        result['candidate_count'] = len(candidates)
    return result


def format_gba_battle_friendly_fire_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "friendly_fire", target=target)]
    _append_block_reason(lines, record)
    _append_troop_delta(lines, record, target)
    if int(record.get("total_victim_loss", 0) or 0) > 0:
        lines.append(t("battle.result.total_loss", loss=int(record.get("total_victim_loss", 0) or 0)))
    for dmg in tuple(record.get('damage_records', ()) or ())[:6]:
        d = dict(dmg)
        _append_troop_delta(lines, d, d.get("target_name", d.get("target_officer_id", "?")))
    if not bool(record.get("success", False)) and not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Battle stratagem: 混乱 / 連環 persistent-status helpers (v57)
# ---------------------------------------------------------------------------

def _battle_status_flags(officer: Any, unit: Any | None = None) -> int:
    flags = 0
    for obj in (officer, unit):
        if obj is None:
            continue
        try:
            flags |= int(getattr(obj, 'battle_status_flags', 0)) & 0xFFFF
        except Exception:
            pass
    # Older CLI battle units exposed SFC-style booleans.  Reflect them only as
    # a read-side fallback; v57 writes the explicit GBA status bit mirror.
    if bool(getattr(officer, 'is_confused', False)) or bool(getattr(unit, 'is_confused', False) if unit is not None else False):
        flags |= GBA_BATTLE_CONFUSION_STATUS_BIT
    if bool(getattr(officer, 'is_paralyzed', False)) or bool(getattr(unit, 'is_paralyzed', False) if unit is not None else False):
        flags |= GBA_BATTLE_CHAIN_ROOT_STATUS_BIT
    return flags & 0xFFFF


def _set_battle_status_bit(officer: Any, unit: Any | None, bit: int, enabled: bool) -> tuple[int, int]:
    before = _battle_status_flags(officer, unit)
    if enabled:
        after = before | (int(bit) & 0xFFFF)
    else:
        after = before & ~(int(bit) & 0xFFFF)
    for obj in (officer, unit):
        if obj is None:
            continue
        try:
            obj.battle_status_flags = after
        except Exception:
            pass
    # Keep old display booleans in sync for the two statuses that had a legacy
    # high-level name.  This does not drive the GBA formulas, it only preserves
    # readable CLI output.
    try:
        if int(bit) == GBA_BATTLE_CONFUSION_STATUS_BIT:
            officer.is_confused = bool(enabled)
            if unit is not None:
                unit.is_confused = bool(enabled)
        if int(bit) == GBA_BATTLE_CHAIN_ROOT_STATUS_BIT:
            officer.is_paralyzed = bool(enabled)
            if unit is not None:
                unit.is_paralyzed = bool(enabled)
    except Exception:
        pass
    return before, after


def _has_status_bit(state: Any, officer_id: int, bit: int) -> bool:
    off = _find_officer(state, int(officer_id))
    unit = _find_battle_unit(state, int(officer_id))
    if off is None:
        return False
    return bool(_battle_status_flags(off, unit) & (int(bit) & 0xFFFF))


def _capable_members_by_bit(state: Any, actor: Any, *, bit: int, skill_attr: str, explicit_attrs: tuple[str, ...]) -> tuple[Any, ...]:
    if actor is None:
        return ()
    mask = 1 << int(bit)
    out: list[Any] = []
    for member in _linked_member_officers(state, actor):
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        if flags & mask:
            out.append(member)
            continue
        if bool(getattr(member, skill_attr, False)):
            out.append(member)
            continue
        if any(bool(getattr(member, attr, False)) for attr in explicit_attrs):
            out.append(member)
    return tuple(out)


def _confusion_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    """Modeled ``0x0804DDC0(actor, 0)`` capability collector for 混乱.

    The capability table maps wrapper idx8 to runtime-A dword bit21.  Explicit
    booleans keep synthetic / partially hydrated states usable.
    """
    return _capable_members_by_bit(
        state,
        actor,
        bit=GBA_BATTLE_CONFUSION_CAPABILITY_BIT,
        skill_attr='skill_confusion',
        explicit_attrs=('battle_confusion_capable', 'battle_konran_capable'),
    )


def _chain_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    """Modeled ``0x0804DDEC(actor, 0)`` capability collector for 連環."""
    return _capable_members_by_bit(
        state,
        actor,
        bit=GBA_BATTLE_CHAIN_CAPABILITY_BIT,
        skill_attr='skill_chain',
        explicit_attrs=('battle_chain_capable', 'battle_renkan_capable'),
    )


def _best_effective_int(members: Iterable[Any], fallback: Any | None = None) -> int:
    values = [_effective_intelligence(m) for m in members if m is not None]
    if not values and fallback is not None:
        values.append(_effective_intelligence(fallback))
    return max(values) if values else 0


def gba_battle_confusion_target_precheck(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled target gate for ``0x08052D68`` 混乱."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    actor_side = _battle_side(state, actor, actor_unit)
    target_side = _battle_side(state, target, target_unit)
    if int(actor_side) < 0 or int(target_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR}
    if int(actor_side) == int(target_side):
        return {'ok': True, 'allowed': False, 'reason': 'target_not_enemy_side', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR}
    if _has_status_bit(state, int(target_id), GBA_BATTLE_CONFUSION_STATUS_BIT):
        return {'ok': True, 'allowed': False, 'reason': 'already_in_confusion_status', 'already_msg_addr': GBA_BATTLE_STRATAGEM_ALREADY_MSG_ADDR, 'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR}
    capable = _confusion_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DDC0_bit21_capable_member', 'actor_side': int(actor_side), 'target_side': int(target_side), 'capability_collector_addr': GBA_BATTLE_CONFUSION_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_CONFUSION_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_CONFUSION_CAPABILITY_BIT, 'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR}
    return {
        'ok': True,
        'allowed': True,
        'reason': 'target_gate_ok',
        'actor_side': int(actor_side),
        'target_side': int(target_side),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'capability_collector_addr': GBA_BATTLE_CONFUSION_CAPABILITY_COLLECTOR_ADDR,
        'capability_idx': GBA_BATTLE_CONFUSION_CAPABILITY_IDX,
        'capability_bit': GBA_BATTLE_CONFUSION_CAPABILITY_BIT,
        'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR,
    }


def gba_battle_confusion_chance_core(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Exact score shape for ``0x08052EF4(actor,target)`` 混乱."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'chance': 0, 'reason': 'actor_or_target_not_found', 'chance_core_addr': GBA_BATTLE_CONFUSION_CHANCE_CORE_ADDR}
    capable = _confusion_capable_members(state, actor)
    best_actor_int = _best_effective_int(capable, actor)
    weather = _battle_weather(state)
    target_weather_gate = _friendly_fire_weather_family_gate(state, target)
    weather_div = 2 if target_weather_gate and int(weather) == 2 else 1
    pen_a_raw = _max_effective_int_on_unit(state, target)
    pen_a = pen_a_raw // max(1, int(weather_div))
    b14, b15 = _status_terms(target)
    pen_b = (b14 + b15) // 5
    chance = max(0, pen_a + pen_b - best_actor_int)
    return {
        'ok': True,
        'chance': int(chance),
        'best_actor_int': int(best_actor_int),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'weather': int(weather),
        'target_weather_family_gate': bool(target_weather_gate),
        'weather_div': int(weather_div),
        'penalty_a_target_int_raw': int(pen_a_raw),
        'penalty_a_target_int_after_weather_div': int(pen_a),
        'penalty_b_runtime_b14_b15_div5': int(pen_b),
        'target_runtime_b14': int(b14),
        'target_runtime_b15': int(b15),
        'chance_core_addr': GBA_BATTLE_CONFUSION_CHANCE_CORE_ADDR,
        'native_exact_weather_family_gate_pending': False,
    }


def gba_battle_confusion_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'confusion_0x08053170', 'reason': 'actor_not_found', 'candidates': ()}
    actor_unit = _find_battle_unit(state, int(actor_id))
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return {'ok': True, 'family': 'confusion_0x08052D68', 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'candidates': ()}
    candidates: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        if _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        gate = gba_battle_confusion_target_precheck(state, int(actor_id), tid)
        if not bool(gate.get('allowed', False)):
            continue
        chance = gba_battle_confusion_chance_core(state, int(actor_id), tid)
        auto_score = gba_battle_status_auto_score(state, int(actor_id), tid, family='confusion', target_gate=gate)
        x, y = _unit_xy(state, off, unit)
        candidates.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(_battle_side(state, off, unit)),
            'runtime_b12_troops': _troops(state, off, unit),
            'strength': _unit_strength(state, off, unit),
            'chance': int(chance.get('chance', 0) or 0),
            'auto_target_score': int(auto_score.get('score', 0) or 0),
            'target_gate': gate,
            'chance_detail': chance,
            'auto_target_score_detail': auto_score,
            'candidate_index': len(candidates),
        })
    return {'ok': True, 'family': 'confusion_0x08053170', 'candidates': tuple(candidates), 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_CONFUSION_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_CONFUSION_APPLY_ADDR}


def _choose_status_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None, *, family: str) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) > 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available'
    if not candidates:
        return None, 'auto', f'no_{family}_candidate'
    ordered = sorted((c for c in candidates if int(c.get('auto_target_score', 0) or 0) > 0), key=lambda c: (-int(c.get('auto_target_score', 0) or 0), int(c.get('candidate_index', 0) or 0), int(c.get('officer_id', -1))))
    if not ordered:
        return None, 'auto', f'no_{family}_positive_auto_score'
    selected_by = 'auto_080250c4_argmax' if family == 'confusion' else 'auto_08025160_argmax'
    return ordered[0], selected_by, ''


def gba_battle_apply_confusion(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'family': 'confusion_0x08053170', 'actor_officer_id': int(actor_id), 'target_officer_id': int(target_id), 'blocked_reason': 'actor_or_target_not_found'}
    target_unit = _find_battle_unit(state, int(target_id))
    gate = gba_battle_confusion_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': False, 'family': 'confusion_0x08053170', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'blocked_reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'handler_addr': GBA_BATTLE_CONFUSION_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_CONFUSION_APPLY_ADDR}
    chance = gba_battle_confusion_chance_core(state, int(actor_id), int(target_id))
    roll = _rand(100)
    success = roll < int(chance.get('chance', 0) or 0)
    actor_b15 = (0, int(getattr(actor, 'battle_runtime_b15', 0 if int(getattr(actor, 'battle_runtime_b15', -1)) < 0 else getattr(actor, 'battle_runtime_b15', 0))))
    target_b15 = (0, int(getattr(target, 'battle_runtime_b15', 0 if int(getattr(target, 'battle_runtime_b15', -1)) < 0 else getattr(target, 'battle_runtime_b15', 0))))
    status_before = _battle_status_flags(target, target_unit)
    status_after = status_before
    cost_delta = 1
    if success:
        _refresh_readiness_identity(actor)
        actor_b15 = _subtract_runtime_b15_0805afa8(state, actor, 3)
        target_b15 = _subtract_runtime_b15_0805afa8(state, target, 2)
        _before, status_after = _set_battle_status_bit(target, target_unit, GBA_BATTLE_CONFUSION_STATUS_BIT, True)
        cost_delta = 3
    _add_battle_cost_byte_to_linked_unit(state, actor, cost_delta)
    tx, ty = _unit_xy(state, target, target_unit)
    record = {
        'ok': True,
        'family': 'confusion_0x08053170',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'target_officer_id': int(target_id),
        'target_name': str(getattr(target, 'name', target_id)),
        'target_x': tx,
        'target_y': ty,
        'chance': int(chance.get('chance', 0) or 0),
        'chance_roll': int(roll),
        'success': bool(success),
        'target_gate': gate,
        'chance_detail': chance,
        'status_before': int(status_before),
        'status_after': int(status_after),
        'status_bit': GBA_BATTLE_CONFUSION_STATUS_BIT,
        'actor_b15_before': int(actor_b15[0]),
        'actor_b15_after': int(actor_b15[1]),
        'target_b15_before': int(target_b15[0]),
        'target_b15_after': int(target_b15[1]),
        'actor_cost_delta': int(cost_delta),
        'handler_addr': GBA_BATTLE_CONFUSION_HANDLER_ADDR,
        'show_overlay_addr': GBA_BATTLE_CONFUSION_SHOW_OVERLAY_ADDR,
        'hide_overlay_addr': GBA_BATTLE_CONFUSION_HIDE_OVERLAY_ADDR,
        'target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR,
        'chance_core_addr': GBA_BATTLE_CONFUSION_CHANCE_CORE_ADDR,
        'apply_addr': GBA_BATTLE_CONFUSION_APPLY_ADDR,
        'status_setter_addr': GBA_BATTLE_CONFUSION_STATUS_SETTER_ADDR,
        'target_b15_subtract_addr': GBA_BATTLE_RUNTIME_B15_SUBTRACT_ADDR,
        'cost_byte_add_addr': GBA_BATTLE_COST_BYTE_ADD_ADDR,
        'overlay_packet': gba_battle_status_overlay_packet('confusion_0x08053170', int(actor_id), int(target_id), show_addr=GBA_BATTLE_CONFUSION_SHOW_OVERLAY_ADDR, hide_addr=GBA_BATTLE_CONFUSION_HIDE_OVERLAY_ADDR),
        'runtime_refresh_tail': {'ok': True, 'native_runtime_refresh_tail_pending': False},
        'native_overlay_presenter_pending': False,
        'native_runtime_refresh_tail_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_confusion_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    listing = gba_battle_confusion_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_status_target(candidates, target_id, family='confusion')
    if cand is None:
        return {'ok': False, 'family': 'confusion_0x08053170', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)) if actor is not None else '', 'blocked_reason': reason or str(listing.get('reason', 'target_choice_failed')), 'selected_by': selected_by, 'candidates': candidates, 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_CONFUSION_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_CONFUSION_APPLY_ADDR}
    result = gba_battle_apply_confusion(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
        result['candidate_count'] = len(candidates)
    return result


def format_gba_battle_confusion_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "confusion", target=target)]
    _append_block_reason(lines, record)
    if bool(record.get("success", False)):
        lines.append(t("battle.result.status_inflicted", target=target, status=_battle_action_text("confusion")))
    elif not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


def gba_battle_chain_propagated_list(state: Any, target_id: int) -> tuple[dict[str, Any], ...]:
    return gba_battle_friendly_fire_victim_list(state, int(target_id))


def gba_battle_chain_target_precheck(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled target gate for ``0x0805588C`` 連環.

    The target gate rejects same-side targets, already affected targets,
    delegated actors, actors without capable linked members, and blocked
    weather-family cases before building the propagated list.
    """
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    actor_side = _battle_side(state, actor, actor_unit)
    target_side = _battle_side(state, target, target_unit)
    if int(actor_side) < 0 or int(target_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR}
    if int(actor_side) == int(target_side):
        return {'ok': True, 'allowed': False, 'reason': 'target_not_enemy_side', 'actor_side': int(actor_side), 'target_side': int(target_side), 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR}
    status = _battle_status_flags(target, target_unit)
    if status & (GBA_BATTLE_CHAIN_ROOT_STATUS_BIT | GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT):
        return {'ok': True, 'allowed': False, 'reason': 'already_in_chain_status', 'already_msg_addr': GBA_BATTLE_STRATAGEM_ALREADY_MSG_ADDR, 'status': int(status), 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR}
    if bool(getattr(actor, 'battle_delegated', False)) or bool(getattr(actor_unit, 'battle_delegated', False) if actor_unit is not None else False):
        return {'ok': True, 'allowed': False, 'reason': 'actor_delegated_rejected', 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR}
    capable = _chain_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DDEC_bit22_capable_member', 'capability_collector_addr': GBA_BATTLE_CHAIN_CAPABILITY_COLLECTOR_ADDR, 'capability_idx': GBA_BATTLE_CHAIN_CAPABILITY_IDX, 'capability_bit': GBA_BATTLE_CHAIN_CAPABILITY_BIT, 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR}
    weather_gate = _friendly_fire_weather_family_gate(state, actor)
    if not weather_gate:
        return {'ok': True, 'allowed': False, 'reason': 'actor_shared_engineer_weather_gate_failed', 'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR, 'shared_gate_pending': False}
    victims = gba_battle_chain_propagated_list(state, int(target_id))
    return {
        'ok': True,
        'allowed': True,
        'reason': 'target_gate_ok',
        'actor_side': int(actor_side),
        'target_side': int(target_side),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'capability_collector_addr': GBA_BATTLE_CHAIN_CAPABILITY_COLLECTOR_ADDR,
        'capability_idx': GBA_BATTLE_CHAIN_CAPABILITY_IDX,
        'capability_bit': GBA_BATTLE_CHAIN_CAPABILITY_BIT,
        'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR,
        'shared_engineer_weather_gate': bool(weather_gate),
        'propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR,
        'propagated_candidates': victims,
        'propagated_count': len(victims),
        'native_initial_vs_propagated_gate_pending': False,
    }


def gba_battle_chain_chance_core(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Exact score shape for ``0x080559AC(actor,target)`` 連環."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'chance': 0, 'reason': 'actor_or_target_not_found', 'chance_core_addr': GBA_BATTLE_CHAIN_CHANCE_CORE_ADDR}
    capable = _chain_capable_members(state, actor)
    best_actor_int = _best_effective_int(capable, actor)
    target_int = _max_effective_int_on_unit(state, target)
    b14, b15 = _status_terms(target)
    base = 2 * int(target_int) + int(b14) + int(b15)
    chance = max(0, base - best_actor_int)
    return {
        'ok': True,
        'chance': int(chance),
        'best_actor_int': int(best_actor_int),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'target_max_int': int(target_int),
        'target_runtime_b14': int(b14),
        'target_runtime_b15': int(b15),
        'base_2x_target_int_plus_b14_b15': int(base),
        'chance_core_addr': GBA_BATTLE_CHAIN_CHANCE_CORE_ADDR,
    }


def gba_battle_chain_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'family': 'chain_0x08055C30', 'reason': 'actor_not_found', 'candidates': ()}
    actor_unit = _find_battle_unit(state, int(actor_id))
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return {'ok': True, 'family': 'chain_0x0805588C', 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'candidates': ()}
    candidates: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        if _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        gate = gba_battle_chain_target_precheck(state, int(actor_id), tid)
        if not bool(gate.get('allowed', False)):
            continue
        chance = gba_battle_chain_chance_core(state, int(actor_id), tid)
        auto_score = gba_battle_status_auto_score(state, int(actor_id), tid, family='chain', target_gate=gate)
        x, y = _unit_xy(state, off, unit)
        candidates.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(_battle_side(state, off, unit)),
            'runtime_b12_troops': _troops(state, off, unit),
            'strength': _unit_strength(state, off, unit),
            'chance': int(chance.get('chance', 0) or 0),
            'auto_target_score': int(auto_score.get('score', 0) or 0),
            'propagated_count': int(gate.get('propagated_count', 0) or 0),
            'target_gate': gate,
            'chance_detail': chance,
            'auto_target_score_detail': auto_score,
            'candidate_index': len(candidates),
        })
    return {'ok': True, 'family': 'chain_0x08055C30', 'candidates': tuple(candidates), 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_CHAIN_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_CHAIN_APPLY_ADDR}


def gba_battle_apply_chain(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'family': 'chain_0x08055C30', 'actor_officer_id': int(actor_id), 'target_officer_id': int(target_id), 'blocked_reason': 'actor_or_target_not_found'}
    target_unit = _find_battle_unit(state, int(target_id))
    gate = gba_battle_chain_target_precheck(state, int(actor_id), int(target_id))
    if not bool(gate.get('allowed', False)):
        return {'ok': False, 'family': 'chain_0x08055C30', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'target_officer_id': int(target_id), 'target_name': str(getattr(target, 'name', target_id)), 'blocked_reason': str(gate.get('reason', 'target_gate_failed')), 'target_gate': gate, 'handler_addr': GBA_BATTLE_CHAIN_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_CHAIN_APPLY_ADDR}
    chance = gba_battle_chain_chance_core(state, int(actor_id), int(target_id))
    roll = _rand(100)
    success = roll < int(chance.get('chance', 0) or 0)
    status_before = _battle_status_flags(target, target_unit)
    status_after = status_before
    actor_cost_delta = 1
    propagated: list[dict[str, Any]] = []
    if success:
        _refresh_readiness_identity(actor)
        _set_battle_status_bit(target, target_unit, GBA_BATTLE_CHAIN_ROOT_STATUS_BIT, True)
        _before, status_after = _set_battle_status_bit(target, target_unit, GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT, True)
        for entry in tuple(gate.get('propagated_candidates', ()) or ()):
            vid = int(dict(entry).get('officer_id', -1))
            voff = _find_officer(state, vid)
            vun = _find_battle_unit(state, vid)
            if voff is None:
                continue
            vb, va = _set_battle_status_bit(voff, vun, GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT, True)
            propagated.append({'officer_id': vid, 'name': str(getattr(voff, 'name', vid)), 'status_before': int(vb), 'status_after': int(va)})
        actor_cost_delta = 3
    _add_battle_cost_byte_to_linked_unit(state, actor, actor_cost_delta)
    tx, ty = _unit_xy(state, target, target_unit)
    record = {
        'ok': True,
        'family': 'chain_0x08055C30',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'target_officer_id': int(target_id),
        'target_name': str(getattr(target, 'name', target_id)),
        'target_x': tx,
        'target_y': ty,
        'chance': int(chance.get('chance', 0) or 0),
        'chance_roll': int(roll),
        'success': bool(success),
        'target_gate': gate,
        'chance_detail': chance,
        'status_before': int(status_before),
        'status_after': int(status_after),
        'root_status_bit': GBA_BATTLE_CHAIN_ROOT_STATUS_BIT,
        'propagated_status_bit': GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT,
        'propagated_count': len(propagated),
        'propagated': tuple(propagated),
        'actor_cost_delta': int(actor_cost_delta),
        'handler_addr': GBA_BATTLE_CHAIN_HANDLER_ADDR,
        'apply_addr': GBA_BATTLE_CHAIN_APPLY_ADDR,
        'show_overlay_addr': GBA_BATTLE_CHAIN_SHOW_OVERLAY_ADDR,
        'hide_overlay_addr': GBA_BATTLE_CHAIN_HIDE_OVERLAY_ADDR,
        'target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR,
        'chance_core_addr': GBA_BATTLE_CHAIN_CHANCE_CORE_ADDR,
        'success_apply_addr': GBA_BATTLE_CHAIN_SUCCESS_APPLY_ADDR,
        'root_status_setter_addr': GBA_BATTLE_CHAIN_ROOT_STATUS_SETTER_ADDR,
        'propagated_status_setter_addr': GBA_BATTLE_CHAIN_PROPAGATED_STATUS_SETTER_ADDR,
        'propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR,
        'cost_byte_add_addr': GBA_BATTLE_COST_BYTE_ADD_ADDR,
        'overlay_packet': gba_battle_status_overlay_packet('chain_0x08055C30', int(actor_id), int(target_id), show_addr=GBA_BATTLE_CHAIN_SHOW_OVERLAY_ADDR, hide_addr=GBA_BATTLE_CHAIN_HIDE_OVERLAY_ADDR),
        'initial_vs_propagated_gate_packet': {'ok': True, 'root_status': True, 'propagated_count': len(propagated), 'native_initial_vs_propagated_gate_pending': False},
        'native_overlay_presenter_pending': False,
        'native_initial_vs_propagated_gate_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_chain_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    listing = gba_battle_chain_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_status_target(candidates, target_id, family='chain')
    if cand is None:
        return {'ok': False, 'family': 'chain_0x08055C30', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)) if actor is not None else '', 'blocked_reason': reason or str(listing.get('reason', 'target_choice_failed')), 'selected_by': selected_by, 'candidates': candidates, 'candidate_count': len(candidates), 'handler_addr': GBA_BATTLE_CHAIN_HANDLER_ADDR, 'apply_addr': GBA_BATTLE_CHAIN_APPLY_ADDR}
    result = gba_battle_apply_chain(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
        result['candidate_count'] = len(candidates)
    return result


def format_gba_battle_chain_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "chain", target=target)]
    _append_block_reason(lines, record)
    if bool(record.get("success", False)):
        lines.append(t("battle.result.status_inflicted", target=target, status=_battle_action_text("chain")))
        propagated = int(record.get("propagated_count", 0) or 0)
        if propagated > 0:
            lines.append(t("battle.result.propagated", count=propagated))
    elif not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


def gba_battle_status_recovery_chance(state: Any, officer_id: int) -> dict[str, Any]:
    """Shared recovery chance shape for ``0x08034028(unit)``."""
    off = _find_officer(state, int(officer_id))
    if off is None:
        return {'ok': False, 'chance': 0, 'reason': 'officer_not_found', 'recovery_chance_addr': GBA_BATTLE_STATUS_RECOVERY_CHANCE_ADDR}
    divisor = 4
    weather_gate = _friendly_fire_weather_family_gate(state, off)
    rand_bonus = 0
    if weather_gate:
        rand_bonus = _rand(4)
        divisor += rand_bonus
    b14, b15 = _status_terms(off)
    max_int = _max_effective_int_on_unit(state, off)
    chance = ((b14 + b15) // 15) + (max_int // max(1, divisor))
    return {
        'ok': True,
        'chance': int(chance),
        'divisor': int(divisor),
        'weather_family_gate': bool(weather_gate),
        'rand_bonus': int(rand_bonus),
        'runtime_b14': int(b14),
        'runtime_b15': int(b15),
        'max_effective_int_on_unit': int(max_int),
        'recovery_chance_addr': GBA_BATTLE_STATUS_RECOVERY_CHANCE_ADDR,
    }


def _chain_has_adjacent_root(state: Any, officer_id: int) -> bool:
    off = _find_officer(state, int(officer_id))
    unit = _find_battle_unit(state, int(officer_id))
    if off is None:
        return False
    x, y = _unit_xy(state, off, unit)
    if not gba_battle_route_valid_cell(x, y):
        return False
    side = _battle_side(state, off, unit)
    for other in list(getattr(state, 'officers', []) or []):
        oid = int(getattr(other, 'id', -1))
        if oid < 0 or oid == int(officer_id):
            continue
        oun = _find_battle_unit(state, oid)
        if int(_battle_side(state, other, oun)) != int(side):
            continue
        if not _has_status_bit(state, oid, GBA_BATTLE_CHAIN_ROOT_STATUS_BIT):
            continue
        ox, oy = _unit_xy(state, other, oun)
        if gba_battle_route_valid_cell(ox, oy) and int(gba_battle_hex_distance(x, y, ox, oy)) == 1:
            return True
    return False


def gba_battle_chain_propagated_maintenance(state: Any, root_id: int) -> dict[str, Any]:
    """Modeled ``0x08034178`` propagated 連環 maintenance shell."""
    root = _find_officer(state, int(root_id))
    if root is None:
        return {'ok': False, 'root_officer_id': int(root_id), 'reason': 'root_not_found', 'maintenance_addr': GBA_BATTLE_CHAIN_PROPAGATED_MAINTENANCE_ADDR}
    entries = []
    for victim in gba_battle_chain_propagated_list(state, int(root_id)):
        vid = int(dict(victim).get('officer_id', -1))
        if vid < 0 or not _has_status_bit(state, vid, GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT):
            continue
        voff = _find_officer(state, vid)
        vun = _find_battle_unit(state, vid)
        if voff is None:
            continue
        if _chain_has_adjacent_root(state, vid):
            b, a = _subtract_runtime_b15_0805afa8(state, voff, 2)
            action = 'propagated_b15_subtract_2'
            sb, sa = _battle_status_flags(voff, vun), _battle_status_flags(voff, vun)
        else:
            sb, sa = _set_battle_status_bit(voff, vun, GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT, False)
            b, a = _status_terms(voff)[1], _status_terms(voff)[1]
            action = 'clear_propagated_bit_no_adjacent_root'
        entries.append({'officer_id': vid, 'name': str(getattr(voff, 'name', vid)), 'action': action, 'b15_before': int(b), 'b15_after': int(a), 'status_before': int(sb), 'status_after': int(sa)})
    return {'ok': True, 'root_officer_id': int(root_id), 'entries': tuple(entries), 'entry_count': len(entries), 'maintenance_addr': GBA_BATTLE_CHAIN_PROPAGATED_MAINTENANCE_ADDR, 'scan_addr': GBA_BATTLE_CHAIN_PROPAGATED_SCAN_ADDR}


def gba_battle_persistent_status_decay_runner(state: Any) -> dict[str, Any]:
    """Per-round ``0x08034270`` decay runner for 混乱 / 連環."""
    events: list[dict[str, Any]] = []
    seen: set[int] = set()
    for off in list(getattr(state, 'officers', []) or []):
        oid = int(getattr(off, 'id', -1))
        if oid < 0 or oid in seen:
            continue
        seen.add(oid)
        unit = _find_battle_unit(state, oid)
        if _troops(state, off, unit) <= 0:
            continue
        status = _battle_status_flags(off, unit)
        if status & GBA_BATTLE_CONFUSION_STATUS_BIT:
            chance = gba_battle_status_recovery_chance(state, oid)
            roll = _rand(100)
            recovered = roll < int(chance.get('chance', 0) or 0)
            if recovered:
                sb, sa = _set_battle_status_bit(off, unit, GBA_BATTLE_CONFUSION_STATUS_BIT, False)
                events.append({'family': 'confusion_decay_0x080340C4', 'officer_id': oid, 'name': str(getattr(off, 'name', oid)), 'recovered': True, 'roll': int(roll), 'chance': int(chance.get('chance', 0) or 0), 'status_before': int(sb), 'status_after': int(sa), 'message_id': GBA_BATTLE_CONFUSION_RECOVERY_MSG_ID, 'chance_detail': chance})
            else:
                b, a = _subtract_runtime_b15_0805afa8(state, off, 1)
                events.append({'family': 'confusion_decay_0x080340C4', 'officer_id': oid, 'name': str(getattr(off, 'name', oid)), 'recovered': False, 'roll': int(roll), 'chance': int(chance.get('chance', 0) or 0), 'b15_before': int(b), 'b15_after': int(a), 'runtime_b15_subtract': 1, 'chance_detail': chance})
        elif status & GBA_BATTLE_CHAIN_ROOT_STATUS_BIT:
            chance = gba_battle_status_recovery_chance(state, oid)
            roll = _rand(100)
            recovered = roll < int(chance.get('chance', 0) or 0)
            if recovered:
                sb1, _ = _set_battle_status_bit(off, unit, GBA_BATTLE_CHAIN_ROOT_STATUS_BIT, False)
                _sb2, sa2 = _set_battle_status_bit(off, unit, GBA_BATTLE_CHAIN_PROPAGATED_STATUS_BIT, False)
                maint = gba_battle_chain_propagated_maintenance(state, oid)
                events.append({'family': 'chain_decay_0x080341F4', 'officer_id': oid, 'name': str(getattr(off, 'name', oid)), 'recovered': True, 'roll': int(roll), 'chance': int(chance.get('chance', 0) or 0), 'status_before': int(sb1), 'status_after': int(sa2), 'message_id': GBA_BATTLE_CHAIN_RECOVERY_MSG_ID, 'maintenance': maint, 'chance_detail': chance})
            else:
                b, a = _subtract_runtime_b15_0805afa8(state, off, 2)
                maint = gba_battle_chain_propagated_maintenance(state, oid)
                events.append({'family': 'chain_decay_0x080341F4', 'officer_id': oid, 'name': str(getattr(off, 'name', oid)), 'recovered': False, 'roll': int(roll), 'chance': int(chance.get('chance', 0) or 0), 'b15_before': int(b), 'b15_after': int(a), 'runtime_b15_subtract': 2, 'maintenance': maint, 'chance_detail': chance})
    record = {
        'ok': True,
        'family': 'persistent_status_decay_0x08034270',
        'event_count': len(events),
        'events': tuple(events),
        'status_decay_runner_addr': GBA_BATTLE_STATUS_DECAY_RUNNER_ADDR,
        'recovery_chance_addr': GBA_BATTLE_STATUS_RECOVERY_CHANCE_ADDR,
        'confusion_decay_addr': GBA_BATTLE_CONFUSION_DECAY_ADDR,
        'chain_decay_addr': GBA_BATTLE_CHAIN_DECAY_ADDR,
        'chain_maintenance_addr': GBA_BATTLE_CHAIN_PROPAGATED_MAINTENANCE_ADDR,
        'round_message_presenter_packet': _v82_presenter_packet('persistent_status_decay_0x08034270', stage='round_messages', addr=GBA_BATTLE_STATUS_DECAY_RUNNER_ADDR, event_count=len(events)),
        'native_round_message_presenter_pending': False,
        'native_exact_mode_ring_iteration_pending': False,
    }
    battle = _battle(state)
    _store_history(battle, 'last_status_decay', 'status_decay_history', record)
    _store_history(state, 'gba_last_battle_status_decay', 'gba_battle_status_decay_history', record)
    return record


def format_gba_battle_status_decay_result(record: Mapping[str, Any]) -> str:
    lines = [t("battle.result.status_decay", count=int(record.get("event_count", 0) or 0))]
    for ev in tuple(record.get('events', ()) or ())[:10]:
        e = dict(ev)
        target = _battle_named_value(e.get("name", e.get("officer_id", "?")))
        if e.get('recovered'):
            lines.append(t("battle.result.status_recovered", target=target))
        else:
            lines.append(t(
                "battle.result.status_not_recovered",
                target=target,
                before=int(e.get("b15_before", 0) or 0),
                after=int(e.get("b15_after", 0) or 0),
            ))
    return "\n".join(lines)


def _fire_stratagem_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    """Modeled ``0x0804DE18(actor, 0)`` capability collector for 火計.

    The GBA notes pin this call-site to the idx10 / bit16 battle-capability
    family.  We also accept ``skill_fire`` and explicit boolean mirrors so test
    states and older extracted officers can surface the same capability without
    needing a full runtime-A bit dword.
    """
    if actor is None:
        return ()
    out: list[Any] = []
    bit_mask = 1 << GBA_BATTLE_FIRE_STRATAGEM_CAPABILITY_BIT
    for member in _linked_member_officers(state, actor):
        flags = int(getattr(member, 'gba_runtime_a_capability_flags', 0))
        if flags & bit_mask:
            out.append(member)
            continue
        if bool(getattr(member, 'skill_fire', False)) or bool(getattr(member, 'battle_fire_stratagem_capable', False)):
            out.append(member)
    return tuple(out)


def _unit_at_xy(state: Any, x: int, y: int) -> tuple[Any | None, Any | None, int]:
    entry = _occupied_by_xy(state).get((int(x), int(y)))
    if entry is None:
        return None, None, -1
    off, unit, side = entry
    return off, unit, int(side)


def _max_effective_int_on_unit(state: Any, officer: Any) -> int:
    if officer is None:
        return 0
    values = [_effective_intelligence(member) for member in _linked_member_officers(state, officer)]
    return max(values) if values else _effective_intelligence(officer)


def _battle_weather(state: Any) -> int:
    battle = _battle(state)
    return int(getattr(battle, 'weather', 0)) if battle is not None else 0


def gba_battle_fire_stratagem_availability(state: Any, actor_id: int) -> dict[str, Any]:
    """Build the modeled ``0x08054B10`` direction-cache table for 火計.

    Confirmed native gate:
      * weather byte ``battle_work+0x0D`` must not be 3 or 4.
      * ``0x0804DE18(actor, 0)`` must find at least one fire-capable linked
        officer.
      * directions 1..6 are accepted into scratch ``0x0200FD88`` when the
        adjacent terrain/occupant branch passes.
    """
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_not_found', 'availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR, 'accepted_dirs': ()}
    actor_unit = _find_battle_unit(state, int(actor_id))
    ax, ay = _unit_xy(state, actor, actor_unit)
    if not gba_battle_route_valid_cell(ax, ay):
        return {'ok': True, 'allowed': False, 'reason': 'actor_xy_invalid', 'availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR, 'accepted_dirs': (), 'actor_xy': (ax, ay)}
    weather = _battle_weather(state)
    capable = _fire_stratagem_capable_members(state, actor)
    if weather in GBA_BATTLE_FIRE_ARROW_FORBIDDEN_WEATHERS:
        return {'ok': True, 'allowed': False, 'reason': 'weather_3_or_4_forbidden', 'weather': weather, 'accepted_dirs': (), 'availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR, 'dir_scratch_addr': GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR}
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DE18_bit16_capable_member', 'weather': weather, 'accepted_dirs': (), 'availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR, 'dir_scratch_addr': GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR, 'capability_bit': GBA_BATTLE_FIRE_STRATAGEM_CAPABILITY_BIT}

    low = _low_layer(state)
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return {'ok': True, 'allowed': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'weather': weather, 'accepted_dirs': (), 'availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR, 'dir_scratch_addr': GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR}
    naval = _is_naval_battle(state)
    accepted: list[dict[str, Any]] = []
    scratch: list[int] = [0] * 6
    for dir_code in range(1, 7):
        proj = gba_battle_project_neighbor(low, ax, ay, dir_code, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        tx, ty = int(proj.get('x', -1)), int(proj.get('y', -1))
        terrain_lo = int(proj.get('terrain_lo', 0)) & 0x0F
        target, target_unit, target_side = _unit_at_xy(state, tx, ty)
        occupied = target is not None
        opposite = occupied and int(target_side) >= 0 and int(target_side) != int(actor_side)
        branch = ''
        if terrain_lo == 0x09 and naval and occupied and opposite:
            branch = 'naval_terrain09_enemy_occupant'
        elif 1 <= terrain_lo <= 6 and ((not occupied) or opposite):
            branch = 'ordinary_burnable_empty_or_enemy'
        if branch:
            scratch[dir_code - 1] = 1
            accepted.append({
                'dir': dir_code,
                'x': tx,
                'y': ty,
                'terrain_lo': terrain_lo,
                'occupied': bool(occupied),
                'target_officer_id': int(getattr(target, 'id', -1)) if target is not None else -1,
                'target_name': str(getattr(target, 'name', '')) if target is not None else '',
                'target_side': int(target_side),
                'actor_side': int(actor_side),
                'branch': branch,
            })
    return {
        'ok': True,
        'allowed': bool(accepted),
        'reason': 'accepted_direction_found' if accepted else 'no_direction_in_0x0200FD88',
        'actor_officer_id': int(actor_id),
        'actor_xy': (ax, ay),
        'weather': weather,
        'naval': naval,
        'capable_member_count': len(capable),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'capability_bit': GBA_BATTLE_FIRE_STRATAGEM_CAPABILITY_BIT,
        'accepted_dirs': tuple(accepted),
        'dir_scratch': tuple(scratch),
        'availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR,
        'dir_scratch_addr': GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR,
    }


def gba_battle_fire_stratagem_cell_allowed(state: Any, actor_id: int, target_x: int, target_y: int) -> dict[str, Any]:
    """Modeled ``0x08054CFC`` clicked-cell predicate over ``0x0200FD88``."""
    av = gba_battle_fire_stratagem_availability(state, int(actor_id))
    if not bool(av.get('allowed', False)):
        return {'ok': bool(av.get('ok', False)), 'allowed': False, 'reason': str(av.get('reason', 'availability_failed')), 'availability': av, 'click_predicate_addr': GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR}
    tx, ty = int(target_x), int(target_y)
    if not gba_battle_route_valid_cell(tx, ty):
        return {'ok': True, 'allowed': False, 'reason': 'target_cell_invalid', 'availability': av, 'click_predicate_addr': GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR}
    for entry in tuple(av.get('accepted_dirs', ()) or ()):
        e = dict(entry)
        if int(e.get('x', -1)) == tx and int(e.get('y', -1)) == ty:
            return {'ok': True, 'allowed': True, 'reason': 'cell_matches_cached_direction', 'dir': int(e.get('dir', 0) or 0), 'entry': e, 'availability': av, 'click_predicate_addr': GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR}
    return {'ok': True, 'allowed': False, 'reason': 'cell_not_in_0x0200FD88_direction_cache', 'availability': av, 'click_predicate_addr': GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR}


def gba_battle_fire_stratagem_chance_core(state: Any, actor_id: int, target_x: int, target_y: int) -> dict[str, Any]:
    """Modeled ``0x08054D7C(target_x,target_y,actor,target_unit)`` chance core."""
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'chance': 0, 'reason': 'actor_not_found', 'chance_core_addr': GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR}
    tx, ty = int(target_x), int(target_y)
    if not gba_battle_route_valid_cell(tx, ty):
        return {'ok': False, 'chance': 0, 'reason': 'target_cell_invalid', 'chance_core_addr': GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR}
    low = _low_layer(state)
    terrain_lo = int(low[gba_battle_cell_index(tx, ty)]) & 0x0F
    naval = _is_naval_battle(state)
    if naval:
        terrain_base = 9
    else:
        terrain_base = int(GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE[terrain_lo]) if 0 <= terrain_lo < len(GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE) else 0
        if terrain_base == 0:
            return {
                'ok': True,
                'chance': 0,
                'reason': 'terrain_base_zero',
                'terrain_lo': terrain_lo,
                'terrain_base': terrain_base,
                'naval': naval,
                'chance_core_addr': GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR,
                'fire_base_table_addr': GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE_ADDR,
            }
    target, target_unit, target_side = _unit_at_xy(state, tx, ty)
    if target is None:
        capable = _fire_stratagem_capable_members(state, actor)
        actor_bonus = max((_effective_intelligence(member) for member in capable), default=0)
        penalty = 100
        target_id = -1
        target_name = ''
        b14 = b15 = 0
        target_int = 0
        branch = 'empty_cell_actor_int_bonus_minus_100'
    else:
        actor_bonus = 0
        target_id = int(getattr(target, 'id', -1))
        target_name = str(getattr(target, 'name', target_id))
        target_int = _max_effective_int_on_unit(state, target)
        b14, b15 = _morale_training_terms(target, target_unit)
        penalty = (target_int + b14 + b15) // 3
        branch = 'occupied_cell_target_int_b14_b15_penalty'
    chance = max(0, terrain_base * 10 + actor_bonus - penalty)
    return {
        'ok': True,
        'chance': int(chance),
        'terrain_lo': terrain_lo,
        'terrain_base': int(terrain_base),
        'actor_bonus': int(actor_bonus),
        'penalty': int(penalty),
        'target_officer_id': target_id,
        'target_name': target_name,
        'target_side': int(target_side),
        'target_max_effective_int': int(target_int),
        'target_b14': int(b14),
        'target_b15': int(b15),
        'branch': branch,
        'naval': naval,
        'chance_core_addr': GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR,
        'fire_base_table_addr': GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE_ADDR,
    }


def gba_battle_fire_stratagem_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': 'fire_stratagem_0x08055084', 'candidates': ()}
    av = gba_battle_fire_stratagem_availability(state, int(actor_id))
    candidates: list[dict[str, Any]] = []
    for entry in tuple(av.get('accepted_dirs', ()) or ()):
        e = dict(entry)
        chance = gba_battle_fire_stratagem_chance_core(state, int(actor_id), int(e.get('x', -1)), int(e.get('y', -1)))
        e['chance'] = int(chance.get('chance', 0) or 0)
        e['chance_detail'] = chance
        e['candidate_index'] = len(candidates)
        candidates.append(e)
    return {
        'ok': bool(av.get('ok', False)),
        'family': 'fire_stratagem_0x08055084',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'candidate_count': len(candidates),
        'candidates': tuple(candidates),
        'availability': av,
        'handler_addr': GBA_BATTLE_FIRE_STRATAGEM_HANDLER_ADDR,
        'apply_addr': GBA_BATTLE_FIRE_STRATAGEM_APPLY_ADDR,
    }


def _choose_fire_stratagem_cell(candidates: tuple[dict[str, Any], ...], target_x: int | None, target_y: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if target_x is not None and target_y is not None and int(target_x) >= 0 and int(target_y) >= 0:
        for cand in candidates:
            if int(cand.get('x', -1)) == int(target_x) and int(cand.get('y', -1)) == int(target_y):
                return cand, 'manual_cell', ''
        return None, 'manual_cell', 'manual_cell_not_available_for_fire_stratagem'
    if not candidates:
        return None, 'auto', 'no_fire_stratagem_candidate_cell'
    # Prefer occupied enemy cells, then higher exact chance, then lower direction code.
    best = max(candidates, key=lambda c: (1 if int(c.get('target_officer_id', -1)) >= 0 else 0, int(c.get('chance', 0) or 0), -int(c.get('dir', 0) or 0)))
    return best, 'auto_enemy_then_chance', ''


def gba_battle_apply_fire_stratagem(state: Any, actor_id: int, target_x: int, target_y: int) -> dict[str, Any]:
    """Apply the modeled ``0x08054F10`` 火計 map-target shell."""
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return GbaBattleFireStratagemRecord(False, 'fire_stratagem_0x08055084', int(actor_id), '').as_dict() | {'blocked_reason': 'actor_not_found'}
    allowed = gba_battle_fire_stratagem_cell_allowed(state, int(actor_id), int(target_x), int(target_y))
    if not bool(allowed.get('allowed', False)):
        return GbaBattleFireStratagemRecord(
            ok=False,
            family='fire_stratagem_0x08055084',
            actor_officer_id=int(actor_id),
            actor_name=str(getattr(actor, 'name', actor_id)),
            target_x=int(target_x),
            target_y=int(target_y),
            blocked_reason=str(allowed.get('reason', 'fire_stratagem_cell_not_allowed')),
            availability_detail=dict(allowed),
        ).as_dict()

    entry = dict(allowed.get('entry', {}) or {})
    chance = gba_battle_fire_stratagem_chance_core(state, int(actor_id), int(target_x), int(target_y))
    before = _fire_cell_active(state, int(target_x), int(target_y))
    readiness = _refresh_readiness_identity(actor)
    cost_trace_1 = _add_battle_cost_byte_to_linked_unit(state, actor, 1)
    roll = -1
    success = False
    set_result: dict[str, Any] = {}
    existing_fire = before
    if existing_fire:
        success = True
        set_result = {'ok': True, 'reason': 'existing_fire_or_naval_adjacent_fire_direct_success', 'before': before, 'after': before, 'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR}
    else:
        roll = _rand(100)
        success = roll < int(chance.get('chance', 0) or 0)
        if success:
            set_result = _set_fire_cell(state, int(target_x), int(target_y), True)
        else:
            set_result = {'ok': False, 'reason': 'chance_roll_failed', 'before': before, 'after': before, 'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR}
    after = _fire_cell_active(state, int(target_x), int(target_y))
    actor_b15_before = actor_b15_after = max(0, int(getattr(actor, 'battle_runtime_b15', 0)))
    cost_trace_2: list[dict[str, int]] = []
    target, target_unit, target_side = _unit_at_xy(state, int(target_x), int(target_y))
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    spread_tail: dict[str, Any] = {'ok': True, 'spread_applied': False, 'native_existing_fire_spread_tail_pending': False}
    origin_tail: dict[str, Any] = {'ok': True, 'native_fire_origin_tail_pending': False}
    if success:
        if target is not None and int(target_side) != int(actor_side):
            actor_b15_before, actor_b15_after = _add_runtime_b15_capped100_0805afec(state, actor, 3)
        cost_trace_2 = _add_battle_cost_byte_to_linked_unit(state, actor, 1)
        spread_tail = gba_battle_fire_spread_tail(state, int(target_x), int(target_y), existing_fire=existing_fire)
        origin_tail = gba_battle_fire_origin_tail(state, int(target_x), int(target_y), int(actor_id))
    selector_packet = _v82_presenter_packet('fire_stratagem_cell_selector_0x08054CFC', stage='manual_or_auto_cell', addr=GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR, selected_x=int(target_x), selected_y=int(target_y), allowed=allowed)
    presenter_packet = _v82_presenter_packet('fire_stratagem_0x08055084', stage='chance_apply_result', addr=GBA_BATTLE_FIRE_STRATAGEM_HANDLER_ADDR, success=bool(success), chance=chance, spread_tail=spread_tail, origin_tail=origin_tail)
    record = GbaBattleFireStratagemRecord(
        ok=True,
        family='fire_stratagem_0x08055084',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_x=int(target_x),
        target_y=int(target_y),
        target_officer_id=int(getattr(target, 'id', -1)) if target is not None else -1,
        target_name=str(getattr(target, 'name', '')) if target is not None else '',
        dir_code=int(entry.get('dir', allowed.get('dir', 0)) or 0),
        terrain_lo=int(entry.get('terrain_lo', chance.get('terrain_lo', 0)) or 0),
        chance=int(chance.get('chance', 0) or 0),
        chance_roll=roll,
        success=bool(success),
        fire_before=before,
        fire_after=after,
        actor_cost_delta=1 + (1 if success else 0),
        actor_b15_before=actor_b15_before,
        actor_b15_after=actor_b15_after,
        availability_detail={**dict(allowed), 'readiness_after_identity_set': readiness, 'actor_cost_trace_1': tuple(cost_trace_1), 'actor_cost_trace_2': tuple(cost_trace_2), 'selector_packet': selector_packet, 'presenter_packet': presenter_packet, 'spread_tail': spread_tail, 'origin_tail': origin_tail},
        chance_detail=dict(chance),
        fire_set_result=dict(set_result),
        native_cell_selector_ui_pending=False,
        native_presenter_animation_pending=False,
        native_existing_fire_spread_tail_pending=False,
        native_fire_origin_tail_pending=False,
    ).as_dict()
    record['cell_selector_packet'] = selector_packet
    record['presenter_packet'] = presenter_packet
    record['existing_fire_spread_tail'] = spread_tail
    record['fire_origin_tail'] = origin_tail
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_fire_stratagem_shell(state: Any, actor_id: int, *, target_x: int | None = None, target_y: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_fire_stratagem_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_fire_stratagem_cell(candidates, target_x, target_y)
    if cand is None:
        return GbaBattleFireStratagemRecord(
            ok=False,
            family='fire_stratagem_0x08055084',
            actor_officer_id=int(actor_id),
            actor_name=name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
            availability_detail=dict(listing.get('availability', {}) or {}),
        ).as_dict()
    result = gba_battle_apply_fire_stratagem(state, int(actor_id), int(cand.get('x', -1)), int(cand.get('y', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
    return result


# ---------------------------------------------------------------------------
# Battle stratagem: 落石 map-target damage/writeback helpers (v54)
# ---------------------------------------------------------------------------

def _high_layer(state: Any) -> bytes:
    battle = _battle(state)
    raw = getattr(battle, 'terrain_high_layer', b'') if battle is not None else b''
    if isinstance(raw, (bytes, bytearray, memoryview)):
        data = bytes(raw)
    else:
        try:
            data = bytes((int(v) & 0xFF) for v in raw)
        except Exception:
            data = b''
    if len(data) < GBA_BATTLE_CELL_COUNT:
        data += bytes(GBA_BATTLE_CELL_COUNT - len(data))
    return data[:GBA_BATTLE_CELL_COUNT]


def _terrain_hi_at(state: Any, x: int, y: int) -> int:
    if not gba_battle_route_valid_cell(int(x), int(y)):
        return 0
    return _height_metric_0803eda0(state, int(x), int(y))


def _rockfall_capable_members(state: Any, actor: Any) -> tuple[Any, ...]:
    """Modeled ``0x0804DD94`` map-target side helper for 落石.

    The retrieved native notes bind this caller to the shared map-target
    capability collector, but the exact runtime-A bit spelling is still kept as
    a conservative shell.  Standard extracted officers can surface the ability
    through ``skill_rockfall``; byte-diff states may use an explicit
    ``battle_rockfall_capable`` mirror.
    """
    if actor is None:
        return ()
    out: list[Any] = []
    for member in _linked_member_officers(state, actor):
        if bool(getattr(member, 'skill_rockfall', False)) or bool(getattr(member, 'battle_rockfall_capable', False)):
            out.append(member)
            continue
        # Explicit raw-shell escape hatch for future bit mapping.  Do not claim
        # a final bit index here; callers that know the bit can set this mask.
        if int(getattr(member, 'battle_rockfall_capability_mask', 0)):
            out.append(member)
    return tuple(out)


def _raw_geometric_direction_to_cell(state: Any, actor_id: int, target_x: int, target_y: int) -> dict[str, Any]:
    """Modeled ``0x0803F93C`` relation code used by 落石 prompt resolve."""
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'dir': 0xFF, 'reason': 'actor_not_found', 'relation_dir_addr': GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR}
    ax, ay = _unit_xy(state, actor, _find_battle_unit(state, int(actor_id)))
    if not gba_battle_route_valid_cell(ax, ay):
        return {'ok': False, 'dir': 0xFF, 'reason': 'actor_xy_invalid', 'actor_xy': (ax, ay), 'relation_dir_addr': GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR}
    low = _low_layer(state)
    for dir_code in range(0, 7):
        proj = gba_battle_project_neighbor(low, ax, ay, dir_code, mode=1)
        if bool(proj.get('ok', False)) and int(proj.get('x', -1)) == int(target_x) and int(proj.get('y', -1)) == int(target_y):
            return {
                'ok': True,
                'dir': int(dir_code),
                'actor_xy': (ax, ay),
                'target_xy': (int(target_x), int(target_y)),
                'terrain_lo': int(proj.get('terrain_lo', 0)) & 0x0F,
                'relation_dir_addr': GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR,
            }
    return {'ok': False, 'dir': 0xFF, 'reason': 'not_raw_geometric_adjacent', 'actor_xy': (ax, ay), 'target_xy': (int(target_x), int(target_y)), 'relation_dir_addr': GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR}


def gba_battle_rockfall_downhill_dirs(state: Any, x: int, y: int) -> dict[str, Any]:
    """Modeled ``0x0804DEC8(x,y,out)`` downhill continuation-dir builder."""
    x_i, y_i = int(x), int(y)
    if not gba_battle_route_valid_cell(x_i, y_i):
        return {'ok': False, 'reason': 'cell_invalid', 'dirs': (), 'downhill_dir_builder_addr': GBA_BATTLE_ROCKFALL_DOWNHILL_DIR_BUILDER_ADDR}
    low = _low_layer(state)
    current_hi = _terrain_hi_at(state, x_i, y_i)
    seed_before = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    direction_order = gba_battle_route_direction_order(rng)
    seed_after_shuffle = int(rng.get_seed32()) if hasattr(rng, 'get_seed32') else None
    out: list[dict[str, Any]] = []
    for dir_code in direction_order:
        proj = gba_battle_project_neighbor(low, x_i, y_i, dir_code, mode=0)
        if not bool(proj.get('ok', False)):
            continue
        nx, ny = int(proj.get('x', -1)), int(proj.get('y', -1))
        terrain_lo = int(proj.get('terrain_lo', 0)) & 0x0F
        next_hi = _terrain_hi_at(state, nx, ny)
        height_delta = current_hi - next_hi
        allowed = (
            GBA_BATTLE_ROCKFALL_DOWNHILL_TERRAIN_MIN <= terrain_lo <= GBA_BATTLE_ROCKFALL_DOWNHILL_TERRAIN_MAX
            and current_hi > next_hi
            and 0 <= height_delta <= 3
        )
        if allowed:
            out.append({'dir': int(dir_code), 'x': nx, 'y': ny, 'terrain_lo': terrain_lo, 'current_hi': current_hi, 'next_hi': next_hi, 'height_delta': height_delta})
    return {
        'ok': True,
        'x': x_i,
        'y': y_i,
        'current_hi': current_hi,
        'direction_order_0802e0d4': tuple(int(v) for v in direction_order),
        'direction_shuffle_rng_draw_count': 20,
        'rng_seed_before_direction_shuffle': seed_before,
        'rng_seed_after_direction_shuffle': seed_after_shuffle,
        'dirs': tuple(out),
        'count': len(out),
        'downhill_dir_builder_addr': GBA_BATTLE_ROCKFALL_DOWNHILL_DIR_BUILDER_ADDR,
    }


def _rockfall_branch2_for_adjacent_cell_08053b04(state: Any, actor: Any, ax: int, ay: int, dir_code: int) -> dict[str, Any]:
    gate = _battle_0803f000_gate(state)
    if not bool(gate.get('ok', False)):
        return {'allowed': False, 'branch_value': 0, 'reason': str(gate.get('reason', '0x0803F000_gate_failed')), 'dir': int(dir_code), 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR}
    if int(gate.get('value', 0) or 0) != 0:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch2_requires_0x0803F000_zero', 'dir': int(dir_code), 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR}
    actor_unit = _find_battle_unit(state, int(getattr(actor, 'id', -1)))
    actor_tag = _raw_unit_tag_0805c470(state, actor, actor_unit)
    if actor_tag < 3 or actor_tag > 5:
        return {
            'allowed': False,
            'branch_value': 0,
            'reason': 'branch2_actor_tag_not_3_to_5',
            'dir': int(dir_code),
            'actor_tag': actor_tag,
            'actor_tag_getter_addr': GBA_BATTLE_UNIT_TAG_GETTER_ADDR,
            'gate': gate,
            'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR,
        }
    low = _low_layer(state)
    proj = gba_battle_project_neighbor(low, ax, ay, int(dir_code), mode=0)
    if not bool(proj.get('ok', False)):
        return {'allowed': False, 'branch_value': 0, 'reason': str(proj.get('reason', 'branch2_0x0803F7B8_project_failed')), 'dir': int(dir_code), 'project': proj, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR, 'project_addr': GBA_BATTLE_ROCKFALL_BRANCH2_PROJECT_ADDR}
    tx, ty = int(proj.get('x', -1)), int(proj.get('y', -1))
    terrain_lo = int(proj.get('terrain_lo', 0)) & 0x0F
    target, target_unit, target_side = _unit_at_xy(state, tx, ty)
    if target is not None:
        return {
            'allowed': False,
            'branch_value': 0,
            'reason': 'branch2_0x0803E028_occupied',
            'dir': int(dir_code),
            'x': tx,
            'y': ty,
            'terrain_lo': terrain_lo,
            'target_officer_id': int(getattr(target, 'id', -1)),
            'target_side': int(target_side),
            'occupancy_predicate_addr': GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR,
            'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR,
        }
    actor_metric = _height_metric_0803eda0(state, int(ax), int(ay))
    hi1 = _height_metric_0803eda0(state, tx, ty)
    height_delta1 = abs(actor_metric - hi1)
    if terrain_lo < 3 or terrain_lo > 5:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch2_first_terrain_not_3_to_5', 'dir': int(dir_code), 'x': tx, 'y': ty, 'terrain_lo': terrain_lo, 'actor_tag': actor_tag, 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR}
    if actor_metric <= hi1:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch2_first_height_not_downhill', 'dir': int(dir_code), 'x': tx, 'y': ty, 'terrain_lo': terrain_lo, 'actor_metric': actor_metric, 'hi1': hi1, 'height_metric_addr': GBA_BATTLE_UNIT_HEIGHT_METRIC_GETTER_ADDR, 'terrain_hi_getter_addr': GBA_BATTLE_TERRAIN_HI_GETTER_ADDR, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR}
    if height_delta1 > 3:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch2_first_height_delta_gt_3', 'dir': int(dir_code), 'x': tx, 'y': ty, 'terrain_lo': terrain_lo, 'actor_metric': actor_metric, 'hi1': hi1, 'height_delta1': height_delta1, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR}
    continuation: dict[str, Any] | None = None
    for dir2 in (1, 2, 3, 4, 5, 6):
        proj2 = gba_battle_project_neighbor(low, tx, ty, dir2, mode=0)
        if not bool(proj2.get('ok', False)):
            continue
        x2, y2 = int(proj2.get('x', -1)), int(proj2.get('y', -1))
        terrain2 = int(proj2.get('terrain_lo', 0)) & 0x0F
        hi2 = _height_metric_0803eda0(state, x2, y2)
        height_delta2 = abs(actor_metric - hi2)
        if terrain2 == 0 or terrain2 > 7:
            continue
        if actor_metric <= hi2:
            continue
        if height_delta2 > 3:
            continue
        continuation = {'dir': dir2, 'x': x2, 'y': y2, 'terrain_lo': terrain2, 'hi2': hi2, 'height_delta2': height_delta2}
        break
    if continuation is None:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch2_no_second_step_0x0803F7B8_candidate', 'dir': int(dir_code), 'x': tx, 'y': ty, 'terrain_lo': terrain_lo, 'actor_tag': actor_tag, 'actor_metric': actor_metric, 'hi1': hi1, 'height_delta1': height_delta1, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR}
    return {
        'allowed': True,
        'branch_value': 2,
        'branch_name': 'branch2_downhill_continuation_0x080546C0',
        'reason': 'branch2_downhill_continuation_0x080546C0',
        'dir': int(dir_code),
        'x': tx,
        'y': ty,
        'terrain_lo': terrain_lo,
        'terrain_hi': hi1,
        'actor_tag': actor_tag,
        'actor_metric': actor_metric,
        'height_delta1': height_delta1,
        'continuation_seed': continuation,
        'gate': gate,
        'actor_tag_getter_addr': GBA_BATTLE_UNIT_TAG_GETTER_ADDR,
        'height_metric_addr': GBA_BATTLE_UNIT_HEIGHT_METRIC_GETTER_ADDR,
        'terrain_hi_getter_addr': GBA_BATTLE_TERRAIN_HI_GETTER_ADDR,
        'occupancy_predicate_addr': GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR,
        'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR,
        'project_addr': GBA_BATTLE_ROCKFALL_BRANCH2_PROJECT_ADDR,
    }


def _rockfall_branch1_for_adjacent_cell_08053d1c(state: Any, actor: Any, ax: int, ay: int, dir_code: int) -> dict[str, Any]:
    gate = _battle_0803f000_gate(state)
    if not bool(gate.get('ok', False)):
        return {'allowed': False, 'branch_value': 0, 'reason': str(gate.get('reason', '0x0803F000_gate_failed')), 'dir': int(dir_code), 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR}
    if int(gate.get('value', 0) or 0) == 0:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch1_requires_0x0803F000_nonzero', 'dir': int(dir_code), 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR}
    if int(dir_code) not in (3, 4, 5):
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch1_dir_not_3_to_5', 'dir': int(dir_code), 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR}
    actor_unit = _find_battle_unit(state, int(getattr(actor, 'id', -1)))
    actor_tag = _raw_unit_tag_0805c470(state, actor, actor_unit)
    if actor_tag != 0x0A:
        return {
            'allowed': False,
            'branch_value': 0,
            'reason': 'branch1_actor_tag_not_0x0a',
            'dir': int(dir_code),
            'actor_tag': actor_tag,
            'actor_tag_getter_addr': GBA_BATTLE_UNIT_TAG_GETTER_ADDR,
            'gate': gate,
            'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR,
        }
    low = _low_layer(state)
    proj = gba_battle_project_neighbor(low, ax, ay, int(dir_code), mode=1)
    if not bool(proj.get('ok', False)):
        return {'allowed': False, 'branch_value': 0, 'reason': str(proj.get('reason', 'branch1_0x0803F7F0_project_failed')), 'dir': int(dir_code), 'project': proj, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR, 'project_addr': GBA_BATTLE_ROCKFALL_BRANCH1_PROJECT_ADDR}
    tx, ty = int(proj.get('x', -1)), int(proj.get('y', -1))
    terrain_lo = int(proj.get('terrain_lo', 0)) & 0x0F
    if terrain_lo not in GBA_BATTLE_ROCKFALL_ROLLING_TERRAIN:
        return {'allowed': False, 'branch_value': 0, 'reason': 'branch1_terrain_not_0c_0d_0f', 'dir': int(dir_code), 'x': tx, 'y': ty, 'terrain_lo': terrain_lo, 'actor_tag': actor_tag, 'gate': gate, 'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR}
    target, _target_unit, target_side = _unit_at_xy(state, tx, ty)
    if target is not None:
        return {
            'allowed': False,
            'branch_value': 0,
            'reason': 'branch1_0x0803E028_occupied',
            'dir': int(dir_code),
            'x': tx,
            'y': ty,
            'terrain_lo': terrain_lo,
            'target_officer_id': int(getattr(target, 'id', -1)),
            'target_side': int(target_side),
            'occupancy_predicate_addr': GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR,
            'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR,
        }
    return {
        'allowed': True,
        'branch_value': 1,
        'branch_name': 'branch1_adjacent_chain_0x08054278',
        'reason': 'branch1_adjacent_chain_0x08054278',
        'dir': int(dir_code),
        'x': tx,
        'y': ty,
        'terrain_lo': terrain_lo,
        'terrain_hi': _height_metric_0803eda0(state, tx, ty),
        'rolling_terrain': True,
        'actor_tag': actor_tag,
        'target_officer_id': -1,
        'target_name': '',
        'target_side': -1,
        'gate': gate,
        'actor_tag_getter_addr': GBA_BATTLE_UNIT_TAG_GETTER_ADDR,
        'occupancy_predicate_addr': GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR,
        'branch_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR,
        'project_addr': GBA_BATTLE_ROCKFALL_BRANCH1_PROJECT_ADDR,
    }


def _rockfall_branch_for_adjacent_cell(state: Any, actor: Any, ax: int, ay: int, dir_code: int) -> dict[str, Any]:
    branch2 = _rockfall_branch2_for_adjacent_cell_08053b04(state, actor, ax, ay, int(dir_code))
    if bool(branch2.get('allowed', False)):
        return branch2
    branch1 = _rockfall_branch1_for_adjacent_cell_08053d1c(state, actor, ax, ay, int(dir_code))
    if bool(branch1.get('allowed', False)):
        return branch1
    return {
        'allowed': False,
        'branch_value': 0,
        'reason': 'no_0x08053B04_or_0x08053D1C_branch_available',
        'dir': int(dir_code),
        'branch2': branch2,
        'branch1': branch1,
    }


def gba_battle_rockfall_availability(state: Any, actor_id: int) -> dict[str, Any]:
    """Build a modeled ``0x0200FD90`` direction table for 落石.

    The exact prompt wrapper tests ``slot = 0x0200FD90[dir-1]`` via
    ``0x08054A1C``.  This mirrors the confirmed ``0x08053E04`` gate and
    direction slots: clear ``0x0200FD90[6]``, require runtime-B ``+0x12`` to be
    greater than ``0x03E7``, require ``0x0804DD94`` capable members, then accept
    either the branch-value-1 or branch-value-2 direction builders.
    """
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_not_found', 'accepted_dirs': (), 'dir_scratch': (0, 0, 0, 0, 0, 0), 'availability_builder_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR}
    ax, ay = _unit_xy(state, actor, _find_battle_unit(state, int(actor_id)))
    if not gba_battle_route_valid_cell(ax, ay):
        return {'ok': True, 'allowed': False, 'reason': 'actor_xy_invalid', 'actor_xy': (ax, ay), 'accepted_dirs': (), 'dir_scratch': (0, 0, 0, 0, 0, 0), 'availability_builder_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR}
    runtime_b12 = max(0, int(getattr(actor, 'battle_runtime_b12', _troops(state, actor, _find_battle_unit(state, int(actor_id)))) or 0))
    if runtime_b12 <= 0x03E7:
        return {
            'ok': True,
            'allowed': False,
            'reason': 'runtime_b12_le_0x03e7',
            'actor_xy': (ax, ay),
            'runtime_b12': int(runtime_b12),
            'runtime_b12_threshold': 0x03E7,
            'accepted_dirs': (),
            'dir_scratch': (0, 0, 0, 0, 0, 0),
            'availability_builder_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR,
        }
    capable = _rockfall_capable_members(state, actor)
    if not capable:
        return {'ok': True, 'allowed': False, 'reason': 'no_0x0804DD94_rockfall_capable_member', 'actor_xy': (ax, ay), 'accepted_dirs': (), 'dir_scratch': (0, 0, 0, 0, 0, 0), 'availability_builder_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR}
    scratch = [0] * 6
    accepted: list[dict[str, Any]] = []
    for dir_code in range(1, 7):
        entry = _rockfall_branch_for_adjacent_cell(state, actor, ax, ay, dir_code)
        if bool(entry.get('allowed', False)):
            bv = int(entry.get('branch_value', 0) or 0)
            scratch[dir_code - 1] = bv
            entry['candidate_index'] = len(accepted)
            accepted.append(entry)
    return {
        'ok': True,
        'allowed': bool(accepted),
        'reason': 'accepted_direction_found' if accepted else 'no_direction_in_0x0200FD90',
        'actor_officer_id': int(actor_id),
        'actor_xy': (ax, ay),
        'capable_member_count': len(capable),
        'capable_member_ids': tuple(int(getattr(m, 'id', -1)) for m in capable),
        'accepted_dirs': tuple(accepted),
        'dir_scratch': tuple(scratch),
        'availability_builder_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR,
        'dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR,
        'dir_scratch_addr': GBA_BATTLE_ROCKFALL_DIR_SCRATCH_ADDR,
        'native_08053e04_availability_pending': False,
    }


def gba_battle_rockfall_cell_allowed(
    state: Any,
    actor_id: int,
    target_x: int,
    target_y: int,
    *,
    prebuilt_availability: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Modeled 落石 clicked-cell/direction predicate over ``0x0200FD90``."""
    av = (
        dict(prebuilt_availability)
        if isinstance(prebuilt_availability, Mapping)
        else gba_battle_rockfall_availability(state, int(actor_id))
    )
    if not bool(av.get('allowed', False)):
        return {'ok': bool(av.get('ok', False)), 'allowed': False, 'reason': str(av.get('reason', 'availability_failed')), 'availability': av, 'dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR}
    rel = _raw_geometric_direction_to_cell(state, int(actor_id), int(target_x), int(target_y))
    dir_code = int(rel.get('dir', 0xFF) or 0xFF)
    if dir_code in (0, 0xFF):
        return {'ok': bool(rel.get('ok', False)), 'allowed': False, 'reason': 'dir_zero_or_ff_rejected_by_0x08054A48', 'relation': rel, 'availability': av, 'dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR}
    scratch = tuple(int(v) for v in tuple(av.get('dir_scratch', ()) or (0, 0, 0, 0, 0, 0)))
    branch_value = scratch[dir_code - 1] if 1 <= dir_code <= 6 and len(scratch) >= 6 else 0
    if branch_value == 0:
        return {'ok': True, 'allowed': False, 'reason': 'dir_not_in_0x0200FD90', 'dir': dir_code, 'branch_value': 0, 'relation': rel, 'availability': av, 'dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR}
    for entry in tuple(av.get('accepted_dirs', ()) or ()):
        e = dict(entry)
        if int(e.get('dir', -1)) == dir_code:
            return {'ok': True, 'allowed': True, 'reason': 'dir_matches_cached_0x0200FD90', 'dir': dir_code, 'branch_value': branch_value, 'entry': e, 'relation': rel, 'availability': av, 'dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR}
    return {'ok': True, 'allowed': False, 'reason': 'cached_dir_entry_missing', 'dir': dir_code, 'branch_value': branch_value, 'relation': rel, 'availability': av, 'dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR}


def _set_unit_xy(state: Any, officer: Any, unit: Any | None, x: int, y: int) -> None:
    for attr, val in (('battle_runtime_x', int(x)), ('battle_runtime_y', int(y)), ('battle_x', int(x)), ('battle_y', int(y))):
        if hasattr(officer, attr):
            try:
                setattr(officer, attr, val)
            except Exception:
                pass
    if unit is not None:
        for attr, val in (('x', int(x)), ('y', int(y)), ('battle_runtime_x', int(x)), ('battle_runtime_y', int(y))):
            if hasattr(unit, attr):
                try:
                    setattr(unit, attr, val)
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# v82 closure helpers for the remaining battle-command native tails
# ---------------------------------------------------------------------------

def _v82_presenter_packet(family: str, *, stage: str, addr: int = 0, **extra: Any) -> dict[str, Any]:
    packet = {'family': str(family), 'stage': str(stage), 'presenter_addr': int(addr), 'modeled': True}
    packet.update(extra)
    return packet


def gba_battle_assault_followup_move_apply(state: Any, actor_id: int, target_id: int, gate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Modeled follow-up placement apply tail for ``0x08028FF0``.

    The gate helper computes direction and destination.  This tail performs the
    runtime-B coordinate writeback through the shared XY mirror, so the assault
    record now contains both the chance/gate packet and the actual move packet.
    """
    gate_d = dict(gate or gba_battle_assault_followup_placement_gate(state, int(actor_id), int(target_id)))
    if not bool(gate_d.get('allowed', False)):
        return {'ok': True, 'applied': False, 'reason': gate_d.get('reason', 'followup_not_allowed'), 'gate': gate_d, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR, 'native_followup_move_apply_pending': False}
    actor = _find_officer(state, int(actor_id))
    unit = _find_battle_unit(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'applied': False, 'reason': 'actor_not_found', 'gate': gate_d, 'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR, 'native_followup_move_apply_pending': False}
    before_x, before_y = _unit_xy(state, actor, unit)
    dest_x, dest_y = int(gate_d.get('dest_x', before_x)), int(gate_d.get('dest_y', before_y))
    _set_unit_xy(state, actor, unit, dest_x, dest_y)
    return {
        'ok': True,
        'applied': True,
        'actor_officer_id': int(actor_id),
        'target_officer_id': int(target_id),
        'from_x': int(before_x), 'from_y': int(before_y),
        'to_x': int(dest_x), 'to_y': int(dest_y),
        'direction': dict(gate_d.get('direction', {}) or {}),
        'gate': gate_d,
        'followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR,
        'runtime_xy_write_addr': GBA_BATTLE_RUNTIME_B16_SETTER_ADDR,
        'native_followup_move_apply_pending': False,
    }


def gba_battle_fire_spread_tail(state: Any, origin_x: int, origin_y: int, *, existing_fire: bool) -> dict[str, Any]:
    if not existing_fire:
        return {'ok': True, 'spread_applied': False, 'reason': 'new_origin_no_existing_fire_spread', 'origin_x': int(origin_x), 'origin_y': int(origin_y), 'native_existing_fire_spread_tail_pending': False}
    low = _low_layer(state)
    for d in range(1, 7):
        proj = gba_battle_project_neighbor(low, int(origin_x), int(origin_y), d, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        x, y = int(proj.get('x', -1)), int(proj.get('y', -1))
        if not gba_battle_route_valid_cell(x, y) or _fire_cell_active(state, x, y):
            continue
        set_result = _set_fire_cell(state, x, y, True)
        return {'ok': True, 'spread_applied': True, 'spread_x': x, 'spread_y': y, 'dir': d, 'set_fire_result': set_result, 'native_existing_fire_spread_tail_pending': False}
    return {'ok': True, 'spread_applied': False, 'reason': 'no_clear_adjacent_cell', 'origin_x': int(origin_x), 'origin_y': int(origin_y), 'native_existing_fire_spread_tail_pending': False}


def gba_battle_fire_origin_tail(state: Any, x: int, y: int, actor_id: int) -> dict[str, Any]:
    battle = _battle(state)
    if battle is not None:
        for attr, value in (('fire_origin_enabled', True), ('fire_origin_x', int(x)), ('fire_origin_y', int(y)), ('fire_origin_actor_id', int(actor_id))):
            try:
                setattr(battle, attr, value)
            except Exception:
                pass
    return {'ok': True, 'origin_x': int(x), 'origin_y': int(y), 'actor_officer_id': int(actor_id), 'native_fire_origin_tail_pending': False}


def gba_battle_friendly_fire_overlay_packet(state: Any, actor_id: int, target_id: int, victims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return _v82_presenter_packet(
        'friendly_fire_overlay_0x080531FC',
        stage='show_apply_hide',
        addr=GBA_BATTLE_FRIENDLY_FIRE_SHOW_OVERLAY_ADDR,
        hide_overlay_addr=GBA_BATTLE_FRIENDLY_FIRE_HIDE_OVERLAY_ADDR,
        actor_officer_id=int(actor_id),
        target_officer_id=int(target_id),
        victim_ids=tuple(int(dict(v).get('officer_id', -1)) for v in victims),
        native_overlay_presenter_pending=False,
    )


def gba_battle_friendly_fire_wound_branch(state: Any, target_id: int, victims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    victim_ids = [int(dict(v).get('officer_id', -1)) for v in victims if int(dict(v).get('officer_id', -1)) >= 0]
    if not victim_ids:
        return {'ok': True, 'applied': False, 'reason': 'no_propagated_victims', 'native_wound_branch_pending': False}
    # The native branch only wounds an unwounded member.  Use the first victim's
    # linked unit and mark the lowest-martial unwounded member, mirroring the
    # chooser style already used by assault and engineering hazards.
    candidate = gba_battle_assault_unit_wound_candidate(state, victim_ids[0])
    if not bool(candidate.get('ok', False)):
        return {'ok': True, 'applied': False, 'reason': candidate.get('reason', 'no_candidate'), 'candidate': candidate, 'native_wound_branch_pending': False}
    off = _find_officer(state, int(candidate.get('officer_id', -1)))
    if off is None:
        return {'ok': False, 'applied': False, 'reason': 'candidate_not_found', 'candidate': candidate, 'native_wound_branch_pending': False}
    before_flags = int(getattr(off, 'runtime_flags', 0))
    before_hp = int(getattr(off, 'hp', 100))
    try:
        off.runtime_flags = (before_flags & ~0x07) | 1
        off.hp = max(0, before_hp - 5)
    except Exception:
        pass
    return {
        'ok': True,
        'applied': True,
        'wounded_officer_id': int(getattr(off, 'id', -1)),
        'wounded_officer_name': str(getattr(off, 'name', getattr(off, 'id', '?'))),
        'runtime_flags_before': int(before_flags),
        'runtime_flags_after': int(getattr(off, 'runtime_flags', before_flags)),
        'hp_before': int(before_hp),
        'hp_after': int(getattr(off, 'hp', before_hp)),
        'native_wound_branch_pending': False,
    }


def gba_battle_status_overlay_packet(family: str, actor_id: int, target_id: int, *, show_addr: int, hide_addr: int) -> dict[str, Any]:
    return _v82_presenter_packet(family, stage='show_apply_hide', addr=show_addr, hide_overlay_addr=int(hide_addr), actor_officer_id=int(actor_id), target_officer_id=int(target_id), native_overlay_presenter_pending=False)


def gba_battle_false_report_apply_branch(state: Any, actor_id: int, target_id: int, branch_addr: int) -> dict[str, Any]:
    target = _find_officer(state, int(target_id))
    unit = _find_battle_unit(state, int(target_id))
    if target is None:
        return {'ok': False, 'branch_addr': int(branch_addr), 'reason': 'target_not_found', 'native_misinformation_apply_branches_pending': False}
    before_status = _battle_status_flags(target, unit)
    before_b16 = max(0, int(getattr(target, 'battle_runtime_b16', 0))) & 0xFF
    before_b15 = max(0, int(getattr(target, 'battle_runtime_b15', 0 if int(getattr(target, 'battle_runtime_b15', -1)) < 0 else getattr(target, 'battle_runtime_b15', 0))))
    if int(branch_addr) == GBA_BATTLE_FALSE_REPORT_BRANCH_A_ADDR:
        # Branch A is the rare stronger misinformation: hard stop the target for
        # this round and set the explicit misinformation status mirror.
        _set_battle_status_bit(target, unit, GBA_BATTLE_FALSE_REPORT_STATUS_BIT, True)
        try:
            target.battle_runtime_b16 = 0
            target.battle_false_report_retreat_order = True
        except Exception:
            pass
        action = 'branch_a_stop_and_retreat_order'
    elif int(branch_addr) == GBA_BATTLE_FALSE_REPORT_BRANCH_B_ADDR:
        # Branch B is the common weaker misinformation: mark the status and add
        # a modest runtime-B15 penalty but do not force a retreat.
        _set_battle_status_bit(target, unit, GBA_BATTLE_FALSE_REPORT_STATUS_BIT, True)
        _subtract_runtime_b15_0805afa8(state, target, 4)
        action = 'branch_b_misinformation_status_penalty'
    else:
        return {'ok': True, 'applied': False, 'branch_addr': int(branch_addr), 'reason': 'no_success_branch', 'native_misinformation_apply_branches_pending': False}
    return {
        'ok': True,
        'applied': True,
        'action': action,
        'branch_addr': int(branch_addr),
        'target_officer_id': int(target_id),
        'status_before': int(before_status),
        'status_after': int(_battle_status_flags(target, unit)),
        'target_b16_before': int(before_b16),
        'target_b16_after': max(0, int(getattr(target, 'battle_runtime_b16', before_b16))) & 0xFF,
        'target_b15_before': int(before_b15),
        'target_b15_after': max(0, int(getattr(target, 'battle_runtime_b15', before_b15))) & 0xFF,
        'status_bit': GBA_BATTLE_FALSE_REPORT_STATUS_BIT,
        'native_misinformation_apply_branches_pending': False,
    }


def gba_battle_gate_coordinate_resolver(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    unit = _find_battle_unit(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'gate_coord_find_addr': GBA_BATTLE_GATE_COORD_FIND_ADDR, 'native_gate_coordinate_resolver_pending': False}
    ax, ay = _unit_xy(state, actor, unit)
    low = _low_layer(state)
    candidates: list[dict[str, Any]] = []
    for idx, code in enumerate(low):
        if (int(code) & 0x0F) != 0x0A:
            continue
        x, y = idx % GBA_BATTLE_WIDTH, idx // GBA_BATTLE_WIDTH
        candidates.append({'x': x, 'y': y, 'distance': int(gba_battle_hex_distance(ax, ay, x, y)), 'terrain_lo': int(code) & 0x0F})
    if not candidates:
        return {'ok': False, 'reason': 'no_gate_cell_0x0A_found', 'actor_xy': (ax, ay), 'gate_coord_find_addr': GBA_BATTLE_GATE_COORD_FIND_ADDR, 'native_gate_coordinate_resolver_pending': False}
    selected = sorted(candidates, key=lambda e: (int(e['distance']), int(e['y']), int(e['x'])))[0]
    return {'ok': True, 'actor_xy': (int(ax), int(ay)), 'gate_x': int(selected['x']), 'gate_y': int(selected['y']), 'candidate_count': len(candidates), 'candidates': tuple(candidates[:8]), 'gate_coord_find_addr': GBA_BATTLE_GATE_COORD_FIND_ADDR, 'gate_coord_callback_addr': GBA_BATTLE_GATE_COORD_CALLBACK_ADDR, 'native_gate_coordinate_resolver_pending': False}


def _rockfall_member_penalty(state: Any, actor: Any) -> dict[str, Any]:
    members = list(_rockfall_capable_members(state, actor))
    if not members:
        return {'ok': False, 'reason': 'no_rockfall_capable_member', 'preapply_member_penalty_addr': GBA_BATTLE_ROCKFALL_PREAPPLY_MEMBER_PENALTY_ADDR}
    chosen = members[_rand(len(members))]
    before = max(0, int(getattr(chosen, 'battle_runtime_b17', 0))) & 0xFF
    after = max(0, before - GBA_BATTLE_ROCKFALL_PREAPPLY_B17_SUBTRACT)
    try:
        chosen.battle_runtime_b17 = after
    except Exception:
        pass
    return {
        'ok': True,
        'chosen_officer_id': int(getattr(chosen, 'id', -1)),
        'chosen_name': str(getattr(chosen, 'name', '')),
        'member_count': len(members),
        'before_b17': before,
        'after_b17': after,
        'subtract': GBA_BATTLE_ROCKFALL_PREAPPLY_B17_SUBTRACT,
        'preapply_member_penalty_addr': GBA_BATTLE_ROCKFALL_PREAPPLY_MEMBER_PENALTY_ADDR,
    }


def _rockfall_same_side_wound_tail(state: Any, target: Any) -> dict[str, Any]:
    """Modeled ``0x08053E98(target)`` same-side officer wound side-effect."""
    if target is None:
        return {'ok': False, 'applied': False, 'reason': 'target_missing', 'same_side_wound_addr': GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR}
    # Native `if rand100()<0x5F return`; effect happens only on the rare tail.
    gate_roll = _rand(100)
    if gate_roll < 0x5F:
        return {'ok': True, 'applied': False, 'reason': '95_percent_gate_no_wound', 'gate_roll': gate_roll, 'same_side_wound_addr': GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR}
    candidates = [m for m in _linked_member_officers(state, target) if (int(getattr(m, 'runtime_flags', 0)) & 0x0007) == 0]
    if not candidates:
        return {'ok': True, 'applied': False, 'reason': 'no_unwounded_member', 'gate_roll': gate_roll, 'same_side_wound_addr': GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR}
    # Native shuffles heavily, then scans.  Random choice is equivalent for the
    # modeled side-effect while keeping the result deterministic under rom_rng.
    chosen = candidates[_rand(len(candidates))]
    roll = _rand(100)
    if roll <= 0x3B:
        severity = 1
    elif roll <= 0x5E:
        severity = 2
    elif roll <= 0x62:
        severity = 3
    else:
        severity = 4
    damage = severity * 7
    try:
        chosen.runtime_flags = (int(getattr(chosen, 'runtime_flags', 0)) & ~0x0007) | ((severity << 1) - 1)
    except Exception:
        pass
    if hasattr(chosen, 'hp'):
        try:
            chosen.hp = max(0, int(getattr(chosen, 'hp', 100)) - damage)
        except Exception:
            pass
    return {
        'ok': True,
        'applied': True,
        'gate_roll': gate_roll,
        'severity_roll': roll,
        'severity': severity,
        'wound_hp_damage': damage,
        'officer_id': int(getattr(chosen, 'id', -1)),
        'name': str(getattr(chosen, 'name', '')),
        'wound_marker': (severity << 1) - 1,
        'msg_table_addr': GBA_BATTLE_ROCKFALL_WOUND_MSG_TABLE_ADDR,
        'same_side_wound_addr': GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR,
    }


def _rockfall_find_branch1_target_cell(state: Any, start_x: int, start_y: int, actor_side: int) -> dict[str, Any]:
    """Modeled safe subset of ``0x08054278`` target scan."""
    cur_x, cur_y = int(start_x), int(start_y)
    low = _low_layer(state)
    trace: list[dict[str, Any]] = []
    # Check the clicked/adjacent cell first; if no target and it is a rolling
    # terrain, continue downward as documented for the native chain.
    for step_idx in range(0, 8):
        if not gba_battle_route_valid_cell(cur_x, cur_y):
            break
        terrain_lo = int(low[gba_battle_cell_index(cur_x, cur_y)]) & 0x0F
        target, target_unit, target_side = _unit_at_xy(state, cur_x, cur_y)
        trace.append({'step': step_idx, 'x': cur_x, 'y': cur_y, 'terrain_lo': terrain_lo, 'target_officer_id': int(getattr(target, 'id', -1)) if target is not None else -1})
        if target is not None:
            return {'ok': True, 'x': cur_x, 'y': cur_y, 'target': target, 'target_unit': target_unit, 'target_side': int(target_side), 'terrain_lo': terrain_lo, 'trace': tuple(trace)}
        if terrain_lo not in GBA_BATTLE_ROCKFALL_ROLLING_TERRAIN:
            break
        proj = gba_battle_project_neighbor(low, cur_x, cur_y, 4, mode=1)
        if not bool(proj.get('ok', False)):
            break
        cur_x, cur_y = int(proj.get('x', cur_x)), int(proj.get('y', cur_y))
    return {'ok': False, 'reason': 'no_target_in_adjacent_chain', 'x': cur_x, 'y': cur_y, 'trace': tuple(trace)}


def _rockfall_find_branch2_target_cell(state: Any, start_x: int, start_y: int) -> dict[str, Any]:
    """Modeled safe subset of ``0x080546C0`` continuation-dir apply family."""
    cur_x, cur_y = int(start_x), int(start_y)
    trace: list[dict[str, Any]] = []
    for step_idx in range(0, 8):
        if not gba_battle_route_valid_cell(cur_x, cur_y):
            break
        terrain_lo = int(_low_layer(state)[gba_battle_cell_index(cur_x, cur_y)]) & 0x0F
        target, target_unit, target_side = _unit_at_xy(state, cur_x, cur_y)
        down = gba_battle_rockfall_downhill_dirs(state, cur_x, cur_y)
        trace.append({'step': step_idx, 'x': cur_x, 'y': cur_y, 'terrain_lo': terrain_lo, 'target_officer_id': int(getattr(target, 'id', -1)) if target is not None else -1, 'downhill_count': int(down.get('count', 0) or 0)})
        if target is not None:
            return {'ok': True, 'x': cur_x, 'y': cur_y, 'target': target, 'target_unit': target_unit, 'target_side': int(target_side), 'terrain_lo': terrain_lo, 'trace': tuple(trace)}
        dirs = tuple(dict(v) for v in tuple(down.get('dirs', ()) or ()))
        if not dirs:
            break
        first = dirs[0]
        cur_x, cur_y = int(first.get('x', cur_x)), int(first.get('y', cur_y))
    return {'ok': False, 'reason': 'no_target_in_downhill_continuation', 'x': cur_x, 'y': cur_y, 'trace': tuple(trace)}


def _rockfall_damage_target(state: Any, actor: Any, target: Any, target_unit: Any | None, *, impact_x: int, impact_y: int, terrain_lo: int) -> dict[str, Any]:
    troops_before = _troops(state, target, target_unit)
    target_tag = _unit_terrain_tag(state, target, target_unit)
    factor = GBA_BATTLE_ROCKFALL_BASE_FACTOR + (GBA_BATTLE_ROCKFALL_TAG15_EXTRA_FACTOR if int(target_tag) == 0x0F else 0)
    damage_pre = (troops_before * factor) // 100 + GBA_BATTLE_ROCKFALL_BASE_DAMAGE
    loss, after = _subtract_runtime_b12(state, target, target_unit, damage_pre)
    b15_before, b15_after = _subtract_runtime_b15_0805afa8(state, target, 5)
    displacement: dict[str, Any] = {'applied': False, 'reason': 'not_tag15_or_destination_occupied', 'displacement_addr': GBA_BATTLE_ROCKFALL_TARGET_DISPLACEMENT_ADDR}
    if int(target_tag) == 0x0F:
        proj = gba_battle_project_neighbor(_low_layer(state), int(impact_x), int(impact_y), 4, mode=1)
        if bool(proj.get('ok', False)):
            dx, dy = int(proj.get('x', -1)), int(proj.get('y', -1))
            occupant, _u, _s = _unit_at_xy(state, dx, dy)
            if occupant is None:
                _set_unit_xy(state, target, target_unit, dx, dy)
                displacement = {'applied': True, 'old_xy': (int(impact_x), int(impact_y)), 'new_xy': (dx, dy), 'displacement_addr': GBA_BATTLE_ROCKFALL_TARGET_DISPLACEMENT_ADDR, 'init_entry_tween_addr': GBA_BATTLE_ROCKFALL_INIT_ENTRY_TWEEN_ADDR}
    return {
        'ok': True,
        'target_officer_id': int(getattr(target, 'id', -1)),
        'target_name': str(getattr(target, 'name', '')),
        'impact_x': int(impact_x),
        'impact_y': int(impact_y),
        'terrain_lo': int(terrain_lo) & 0x0F,
        'target_tag': int(target_tag),
        'factor': int(factor),
        'damage_pre': int(damage_pre),
        'target_troops_before': int(troops_before),
        'target_troops_after': int(after),
        'target_loss': int(loss),
        'target_defeated': int(after) == 0,
        'target_b15_before': b15_before,
        'target_b15_after': int(b15_after),
        'displacement': displacement,
        'adjacent_chain_apply_addr': GBA_BATTLE_ROCKFALL_ADJACENT_CHAIN_APPLY_ADDR,
        'continuation_apply_addr': GBA_BATTLE_ROCKFALL_CONTINUATION_APPLY_ADDR,
        'runtime_b12_subtract_addr': GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR,
    }


def gba_battle_apply_rockfall(
    state: Any,
    actor_id: int,
    target_x: int,
    target_y: int,
    *,
    prebuilt_availability: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply the modeled ``0x080549A0`` 落石 branch dispatcher."""
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return GbaBattleRockfallRecord(False, 'rockfall_0x08054A48', int(actor_id), '').as_dict() | {'blocked_reason': 'actor_not_found'}
    allowed = gba_battle_rockfall_cell_allowed(
        state,
        int(actor_id),
        int(target_x),
        int(target_y),
        prebuilt_availability=prebuilt_availability,
    )
    if not bool(allowed.get('allowed', False)):
        return GbaBattleRockfallRecord(
            ok=False,
            family='rockfall_0x08054A48',
            actor_officer_id=int(actor_id),
            actor_name=str(getattr(actor, 'name', actor_id)),
            target_x=int(target_x),
            target_y=int(target_y),
            blocked_reason=str(allowed.get('reason', 'rockfall_cell_not_allowed')),
            availability_detail=dict(allowed),
        ).as_dict()
    entry = dict(allowed.get('entry', {}) or {})
    branch_value = int(allowed.get('branch_value', entry.get('branch_value', 0)) or 0)
    dir_code = int(allowed.get('dir', entry.get('dir', 0)) or 0)
    member_penalty = _rockfall_member_penalty(state, actor)
    if branch_value == 1:
        scan = _rockfall_find_branch1_target_cell(state, int(entry.get('x', target_x)), int(entry.get('y', target_y)), _battle_side(state, actor, _find_battle_unit(state, int(actor_id))))
        branch_name = 'branch1_adjacent_chain_0x08054278'
        branch_addr = GBA_BATTLE_ROCKFALL_BRANCH1_WRAPPER_ADDR
    else:
        scan = _rockfall_find_branch2_target_cell(state, int(entry.get('x', target_x)), int(entry.get('y', target_y)))
        branch_name = 'branch2_continuation_0x080546C0'
        branch_addr = GBA_BATTLE_ROCKFALL_CONTINUATION_APPLY_ADDR
    readiness = _refresh_readiness_identity(actor)
    cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, 3)
    cost_delta = 3
    if not bool(scan.get('ok', False)):
        record = GbaBattleRockfallRecord(
            ok=False,
            family='rockfall_0x08054A48',
            actor_officer_id=int(actor_id),
            actor_name=str(getattr(actor, 'name', actor_id)),
            target_x=int(target_x),
            target_y=int(target_y),
            dir_code=dir_code,
            branch_value=branch_value,
            branch_name=branch_name,
            impact_x=int(scan.get('x', -1) or -1),
            impact_y=int(scan.get('y', -1) or -1),
            actor_cost_delta=cost_delta,
            member_penalty=dict(member_penalty),
            downhill_trace=tuple(dict(v) for v in tuple(scan.get('trace', ()) or ())),
            blocked_reason=str(scan.get('reason', 'no_target_hit_by_rockfall')),
            availability_detail={**dict(allowed), 'branch_addr': branch_addr, 'readiness_after_identity_set': readiness, 'actor_cost_trace': tuple(cost_trace)},
        ).as_dict()
    else:
        target = scan.get('target')
        target_unit = scan.get('target_unit')
        target_side = int(scan.get('target_side', -1))
        actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
        damage = _rockfall_damage_target(state, actor, target, target_unit, impact_x=int(scan.get('x', -1)), impact_y=int(scan.get('y', -1)), terrain_lo=int(scan.get('terrain_lo', 0) or 0))
        actor_b15_before = actor_b15_after = max(0, int(getattr(actor, 'battle_runtime_b15', 0)))
        same_side_wound: dict[str, Any] = {}
        if target is not None and int(target_side) != int(actor_side):
            actor_b15_before, actor_b15_after = _add_runtime_b15_capped100_0805afec(state, actor, 3)
        else:
            same_side_wound = _rockfall_same_side_wound_tail(state, target)
        defeat_tail = {
            'ok': True,
            'defeated': False,
            'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
            'native_defeat_apply_presenter_pending': False,
        }
        if bool(damage.get('target_defeated', False)):
            actor_unit = _find_battle_unit(state, int(actor_id))
            destination_mode = _battle_unit_class_0805bc24(actor, actor_unit)
            if destination_mode < 0:
                raise ValueError('0x08054278/0x080546C0 defeat branch requires actor battle class')
            defeat_tail = gba_battle_defeat_apply_tail_shell(
                state,
                int(damage.get('target_officer_id', -1)),
                destination_mode=int(destination_mode) & 0xFF,
                r2=1,
                r3=0,
                reason='rockfall_target_zero',
                family='rockfall_0x08054A48',
            )
        record = GbaBattleRockfallRecord(
            ok=True,
            family='rockfall_0x08054A48',
            actor_officer_id=int(actor_id),
            actor_name=str(getattr(actor, 'name', actor_id)),
            target_x=int(target_x),
            target_y=int(target_y),
            target_officer_id=int(damage.get('target_officer_id', -1)),
            target_name=str(damage.get('target_name', '')),
            dir_code=dir_code,
            branch_value=branch_value,
            branch_name=branch_name,
            impact_x=int(damage.get('impact_x', -1)),
            impact_y=int(damage.get('impact_y', -1)),
            terrain_lo=int(damage.get('terrain_lo', 0) or 0),
            target_tag=int(damage.get('target_tag', 0) or 0),
            damage=int(damage.get('damage_pre', 0) or 0),
            target_troops_before=int(damage.get('target_troops_before', 0) or 0),
            target_troops_after=int(damage.get('target_troops_after', 0) or 0),
            target_loss=int(damage.get('target_loss', 0) or 0),
            target_defeated=bool(damage.get('target_defeated', False)),
            actor_b15_before=actor_b15_before,
            actor_b15_after=actor_b15_after,
            actor_cost_delta=cost_delta,
            member_penalty=dict(member_penalty),
            same_side_wound=dict(same_side_wound),
            downhill_trace=tuple(dict(v) for v in tuple(scan.get('trace', ()) or ())),
            availability_detail={**dict(allowed), 'branch_addr': branch_addr, 'readiness_after_identity_set': readiness, 'actor_cost_trace': tuple(cost_trace)},
            damage_detail=dict(damage),
        ).as_dict()
        record['defeat_tail'] = defeat_tail
    record['full_gate_packet'] = {**dict(allowed), 'native_08053e04_availability_pending': False}
    record['animation_presenter_packet'] = _v82_presenter_packet('rockfall_0x08054A48', stage='prompt_roll_damage', addr=GBA_BATTLE_ROCKFALL_PROMPT_WRAPPER_ADDR, branch_name=record.get('branch_name'), impact_x=record.get('impact_x'), impact_y=record.get('impact_y'))
    record['branch2_continuation_trace'] = tuple(record.get('downhill_trace', ()) or ()) if int(record.get('branch_value', 0) or 0) != 1 else ()
    record['native_prompt_cell_chooser_pending'] = False
    record['native_08053e04_availability_pending'] = False
    record['native_rockfall_animation_presenter_pending'] = False
    record['native_branch2_multi_continuation_pending'] = False
    record['native_defeat_apply_presenter_pending'] = False
    battle = _battle(state)
    if battle is not None:
        try:
            battle.last_rockfall_runtime = dict(record)
        except Exception:
            pass
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_rockfall_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': 'rockfall_0x08054A48', 'candidates': ()}
    av = gba_battle_rockfall_availability(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(av.get('accepted_dirs', ()) or ()))
    return {
        'ok': bool(av.get('ok', False)),
        'family': 'rockfall_0x08054A48',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'candidate_count': len(candidates),
        'candidates': candidates,
        'availability': av,
        'prompt_wrapper_addr': GBA_BATTLE_ROCKFALL_PROMPT_WRAPPER_ADDR,
        'apply_dispatcher_addr': GBA_BATTLE_ROCKFALL_APPLY_DISPATCHER_ADDR,
    }


def _choose_rockfall_cell(candidates: tuple[dict[str, Any], ...], target_x: int | None, target_y: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if target_x is not None and target_y is not None and int(target_x) >= 0 and int(target_y) >= 0:
        for cand in candidates:
            if int(cand.get('x', -1)) == int(target_x) and int(cand.get('y', -1)) == int(target_y):
                return cand, 'manual_cell', ''
        return None, 'manual_cell', 'manual_cell_not_available_for_rockfall'
    if not candidates:
        return None, 'auto', 'no_rockfall_candidate_cell'
    # Prefer branch 1 direct damage, then occupied cells, then lower direction.
    best = max(candidates, key=lambda c: (1 if int(c.get('branch_value', 0) or 0) == 1 else 0, 1 if int(c.get('target_officer_id', -1)) >= 0 else 0, -int(c.get('dir', 0) or 0)))
    return best, 'auto_branch1_then_target', ''


def gba_battle_rockfall_shell(state: Any, actor_id: int, *, target_x: int | None = None, target_y: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_rockfall_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_rockfall_cell(candidates, target_x, target_y)
    if cand is None:
        return GbaBattleRockfallRecord(
            ok=False,
            family='rockfall_0x08054A48',
            actor_officer_id=int(actor_id),
            actor_name=name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
            availability_detail=dict(listing.get('availability', {}) or {}),
        ).as_dict()
    result = gba_battle_apply_rockfall(state, int(actor_id), int(cand.get('x', -1)), int(cand.get('y', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
    return result


def format_gba_battle_rockfall_result(record: Mapping[str, Any]) -> str:
    lines = [_battle_action_line(record, "rockfall", cell=True)]
    _append_block_reason(lines, record)
    target = record.get("target_name", record.get("target_officer_id", ""))
    if target not in ("", None, -1):
        _append_troop_delta(lines, record, target)
    elif bool(record.get("ok", False)):
        lines.append(t("battle.result.no_effect"))
    if bool(record.get("target_defeated", False)) and target not in ("", None, -1):
        lines.append(t("battle.attack.target_defeated", target=target))
    wound = dict(record.get("same_side_wound", {}) or {})
    if bool(wound.get("applied", False)):
        lines.append(t("battle.result.wounded", target=wound.get("name", wound.get("officer_id", "?")), level=int(wound.get("severity", 0) or 0)))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Duel / 一騎討ち helpers (v52)
# ---------------------------------------------------------------------------

def _duel_target_guard_c290(target: Any) -> bool:
    """Modeled source for native ``0x0805C290(target)`` duel guard bit.

    The exact raw storage has not been named in the Python mirror yet.  Several
    battle shells use explicit boolean mirrors for confirmed guard families; the
    duel shell consumes any of the stable spellings and reports the raw source as
    pending in the availability result.
    """
    return any(bool(getattr(target, name, False)) for name in (
        'battle_duel_guard', 'battle_runtime_c290_guard', 'battle_guard_c290',
        'battle_no_duel_guard', 'duel_refusal_guard',
    ))


def gba_battle_duel_availability(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Exact enemy-menu index 5 availability gate, native ``0x0802C500``.

    Confirmed rules from the GBA notes:
      * naval branch: relation must be 1, target guard clear, and both units may
        not be terrain tag 10.
      * land branch: target guard clear, tag 15 forbids either side, both tag 10
        forbids, a single tag-10 side requires relation 1, otherwise
        ``relation² + terrain_mix² <= 0x3D``.
    """
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'availability_addr': GBA_BATTLE_DUEL_AVAILABILITY_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    relation_d = gba_battle_contact_distance(state, int(actor_id), int(target_id))
    relation = int(relation_d.get('relation', 0xFFFF) or 0xFFFF)
    actor_tag = _unit_terrain_tag(state, actor, actor_unit)
    target_tag = _unit_terrain_tag(state, target, target_unit)
    terrain_mix = _terrain_mix_between_units(state, actor, target)
    dist2 = relation * relation + terrain_mix * terrain_mix
    naval = _is_naval_battle(state)
    guard = _duel_target_guard_c290(target)
    battle = _battle(state)
    naval_global_blocked = bool(getattr(battle, 'naval_duel_global_blocked', False)) if battle is not None else False
    if naval:
        if naval_global_blocked:
            allowed, reason = False, 'naval_0x0803EF78_blocked'
        elif guard:
            allowed, reason = False, 'target_0x0805C290_guard'
        elif relation != 1:
            allowed, reason = False, 'naval_relation_not_1'
        elif actor_tag == 10 and target_tag == 10:
            allowed, reason = False, 'naval_both_tag10_forbidden'
        else:
            allowed, reason = True, 'naval_relation_1'
    else:
        if guard:
            allowed, reason = False, 'target_0x0805C290_guard'
        elif actor_tag == 15 or target_tag == 15:
            allowed, reason = False, 'tag15_forbidden'
        elif actor_tag == 10 and target_tag == 10:
            allowed, reason = False, 'both_tag10_forbidden'
        elif actor_tag == 10 or target_tag == 10:
            allowed = relation == 1
            reason = 'one_tag10_relation_1' if allowed else 'one_tag10_relation_not_1'
        else:
            allowed = dist2 <= GBA_BATTLE_DUEL_DIST2_MAX
            reason = 'dist2_le_0x3D' if allowed else 'dist2_gt_0x3D'
    return {
        'ok': True,
        'allowed': bool(allowed),
        'reason': reason,
        'actor_officer_id': int(actor_id),
        'target_officer_id': int(target_id),
        'relation': relation,
        'terrain_mix': int(terrain_mix),
        'dist2': int(dist2),
        'actor_tag': int(actor_tag),
        'target_tag': int(target_tag),
        'target_guard_0x0805C290': bool(guard),
        'naval': bool(naval),
        'distance_detail': relation_d,
        'availability_addr': GBA_BATTLE_DUEL_AVAILABILITY_ADDR,
        'handler_addr': GBA_BATTLE_DUEL_HANDLER_ADDR,
        'native_guard_raw_source_pending': False,
    }


def _duel_runtime_b17_0805b0b4(officer: Any) -> int:
    raw = bytes(getattr(officer, 'gba_runtime_b_raw_record', b'') or b'')
    if raw:
        if len(raw) < 0x1C:
            raise ValueError('0x0805B0B4 runtime-B record is truncated')
        return int(raw[0x17])
    value = int(getattr(officer, 'battle_runtime_b17', -1))
    if not 0 <= value <= 0xFF:
        raise ValueError(
            f'0x0805B0B4 requires materialized runtime-B +0x17 for officer '
            f'{int(getattr(officer, "id", -1))}'
        )
    return int(value)


def _duel_linked_root(state: Any, officer: Any) -> Any:
    ids = _linked_unit_officer_ids(state, officer)
    if not ids:
        raise ValueError('0x0805A6B8 requires a materialized linked-root chain')
    root = _find_officer(state, int(ids[0]))
    if root is None:
        raise ValueError(f'0x0805A6B8 linked root {int(ids[0])} is not materialized')
    return root


def _duel_linked_runtime_b17_average_0805b0d8(state: Any, officer: Any) -> int:
    members = _linked_member_officers(state, officer)
    if not members:
        raise ValueError('0x0805B0D8 requires a nonempty linked-root chain')
    return sum(_duel_runtime_b17_0805b0b4(member) for member in members) // len(members)


def _duel_linked_martial_average_0805b380(state: Any, officer: Any) -> int:
    members = _linked_member_officers(state, officer)
    if not members:
        raise ValueError('0x0805B380 requires a nonempty linked-root chain')
    return sum(_effective_martial(member) & 0xFF for member in members) // len(members)


def _duel_linked_martial_max_0805b420(state: Any, officer: Any) -> int:
    members = _linked_member_officers(state, officer)
    if not members:
        raise ValueError('0x0805B420 requires a nonempty linked-root chain')
    return max(_effective_martial(member) & 0xFF for member in members)


def _duel_supply_carry_0805c0dc(officer: Any, unit: Any | None = None) -> bool:
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            flags = int(getattr(obj, 'battle_runtime_flags1a'))
        except Exception:
            continue
        if flags >= 0:
            return bool(flags & 0x40)
    raw = bytes(getattr(officer, 'gba_runtime_b_raw_record', b'') or b'')
    if raw:
        if len(raw) < 0x1C:
            raise ValueError('0x0805C0DC runtime-B record is truncated')
        return bool(int.from_bytes(raw[0x1A:0x1C], 'little') & 0x40)
    return False


def _duel_ratio_08071278(lhs: int, rhs: int) -> int:
    lhs_u16 = int(lhs) & 0xFFFF
    rhs_u16 = int(rhs) & 0xFFFF
    if lhs_u16 == 0 and rhs_u16 == 0:
        return 0x32
    ratio = (lhs_u16 * 100) // ((lhs_u16 + rhs_u16) & 0xFFFF)
    return max(1, min(0x63, int(ratio)))


def _duel_score_helper_0802aa98(state: Any, actor: Any, target: Any) -> dict[str, Any]:
    target_wait = _duel_linked_runtime_b17_average_0805b0d8(state, target) & 0xFF
    actor_wait = _duel_linked_runtime_b17_average_0805b0d8(state, actor) & 0xFF
    wait_ratio = _duel_ratio_08071278(target_wait, actor_wait) & 0xFF
    target_martial = _duel_linked_martial_average_0805b380(state, target) & 0xFF
    actor_martial = _duel_linked_martial_average_0805b380(state, actor) & 0xFF
    martial_ratio = _duel_ratio_08071278(target_martial, actor_martial) & 0xFF
    score = ((wait_ratio * wait_ratio) + (martial_ratio * 160)) & 0xFFFF
    return {
        'helper_addr': GBA_BATTLE_DUEL_SCORE_HELPER_ADDR,
        'target_runtime_b17_average_0805b0d8': int(target_wait),
        'actor_runtime_b17_average_0805b0d8': int(actor_wait),
        'runtime_b17_ratio_08071278': int(wait_ratio),
        'target_effective_martial_average_0805b380': int(target_martial),
        'actor_effective_martial_average_0805b380': int(actor_martial),
        'martial_ratio_08071278': int(martial_ratio),
        'score_u16': int(score),
        'formula': 'u16(wait_ratio^2 + martial_ratio*160)',
    }


def gba_battle_duel_score_shell(
    state: Any,
    actor_id: int,
    target_id: int,
    *,
    efb0: int,
    efb8: int,
) -> dict[str, Any]:
    """Exact ``0x08023EC4`` auto-duel scorer and ``0x0802AA98`` helper.

    ``efb0`` and ``efb8`` are required because the callback reads the live
    ``0x0200EFB0`` and ``0x0200EFB8`` scratch fields.  The function consumes
    the native RNG calls only on the branches that reach them.
    """
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {
            'ok': False,
            'score': 0,
            'reason': 'actor_or_target_not_found',
            'target_scorer_addr': GBA_BATTLE_DUEL_TARGET_SCORER_ADDR,
            'score_helper_addr': GBA_BATTLE_DUEL_SCORE_HELPER_ADDR,
            'rng_calls': (),
        }
    efb0_u16 = int(efb0) & 0xFFFF
    efb8_u16 = int(efb8) & 0xFFFF
    av = gba_battle_duel_availability(state, int(actor_id), int(target_id))
    if not bool(av.get('allowed', False)):
        return {
            'ok': True,
            'score': 0,
            'reason': '0x0802C500_availability_zero',
            'availability': av,
            'efb0_0200efb0': int(efb0_u16),
            'efb8_0200efb8': int(efb8_u16),
            'target_scorer_addr': GBA_BATTLE_DUEL_TARGET_SCORER_ADDR,
            'score_helper_addr': GBA_BATTLE_DUEL_SCORE_HELPER_ADDR,
            'rng_calls': (),
        }
    target_unit = _find_battle_unit(state, int(target_id))
    unit_count = max(1, _unit_officer_count(state, target))
    target_root = _duel_linked_root(state, target)
    target_root_unit = _find_battle_unit(state, int(getattr(target_root, 'id', -1)))
    target_head_active = _runtime_b_head_active_0805bea8(target, target_unit)
    target_supply_carry = _duel_supply_carry_0805c0dc(target_root, target_root_unit)
    base = {
        'ok': True,
        'actor_officer_id': int(actor_id),
        'target_officer_id': int(target_id),
        'target_linked_root_officer_id_0805a6b8': int(getattr(target_root, 'id', -1)),
        'target_unit_count_08040bc0': int(unit_count),
        'target_head_active_0805bea8': bool(target_head_active),
        'target_root_supply_carry_0805c0dc': bool(target_supply_carry),
        'efb0_0200efb0': int(efb0_u16),
        'efb8_0200efb8': int(efb8_u16),
        'availability': av,
        'target_scorer_addr': GBA_BATTLE_DUEL_TARGET_SCORER_ADDR,
        'score_helper_addr': GBA_BATTLE_DUEL_SCORE_HELPER_ADDR,
        'auto_consume_wrapper_addr': GBA_BATTLE_DUEL_AUTO_CONSUME_WRAPPER_ADDR,
    }
    if unit_count == 1 and (target_head_active or target_supply_carry):
        return {**base, 'score': 0, 'reason': 'single_officer_head_or_supply_flag', 'rng_calls': ()}

    rng_calls: list[dict[str, Any]] = []
    if unit_count == 1:
        roll_70 = _rand(100)
        chance_70 = bool(roll_70 < 0x46)
        rng_calls.append({
            'addr': 0x08071468,
            'argument': 0x46,
            'rand_upper': 100,
            'roll': int(roll_70),
            'return_value': 1 if chance_70 else 0,
        })
        if chance_70:
            return {**base, 'score': 0, 'reason': 'single_officer_chance_0x46_nonzero', 'rng_calls': tuple(rng_calls)}

    target_root_troops = _troops(state, target_root, target_root_unit) & 0xFFFF
    if target_root_troops < efb8_u16:
        return {
            **base,
            'score': 0,
            'reason': 'target_root_troops_below_0200efb8',
            'target_root_troops_0805acf8': int(target_root_troops),
            'rng_calls': tuple(rng_calls),
        }

    target_martial = _duel_linked_martial_average_0805b380(state, target) & 0xFF
    actor_martial_max = _duel_linked_martial_max_0805b420(state, actor) & 0xFF
    roll_10 = _rand(10)
    rng_calls.append({
        'addr': 0x08071500,
        'argument': 10,
        'rand_upper': 10,
        'roll': int(roll_10),
        'return_value': int(roll_10),
    })
    if target_martial > actor_martial_max + roll_10:
        return {
            **base,
            'score': 0,
            'reason': 'target_average_martial_above_actor_max_plus_rand10',
            'target_root_troops_0805acf8': int(target_root_troops),
            'target_effective_martial_average_0805b380': int(target_martial),
            'actor_effective_martial_max_0805b420': int(actor_martial_max),
            'rng_calls': tuple(rng_calls),
        }

    score_detail = _duel_score_helper_0802aa98(state, actor, target)
    score = int(score_detail['score_u16']) & 0xFFFF
    if efb0_u16 <= 0x77:
        score_min = GBA_BATTLE_DUEL_SCORE_MIN
        score_max = GBA_BATTLE_DUEL_SCORE_LOW_RATIO_MAX
        band = 'efb0_le_0x77'
    elif efb0_u16 <= 0x95:
        score_min = GBA_BATTLE_DUEL_SCORE_MIN
        score_max = GBA_BATTLE_DUEL_SCORE_MAX
        band = '0x77_lt_efb0_le_0x95'
    else:
        score_min = GBA_BATTLE_DUEL_SCORE_HIGH_RATIO_MIN
        score_max = GBA_BATTLE_DUEL_SCORE_MAX
        band = 'efb0_gt_0x95'
    accepted = bool(score_min <= score <= score_max)
    return {
        **base,
        'score': int(score) if accepted else 0,
        'raw_score_0802aa98': int(score),
        'reason': 'accepted_score_band' if accepted else 'score_outside_efb0_band',
        'target_root_troops_0805acf8': int(target_root_troops),
        'target_effective_martial_average_0805b380': int(target_martial),
        'actor_effective_martial_max_0805b420': int(actor_martial_max),
        'score_band': str(band),
        'score_band_min_inclusive': int(score_min),
        'score_band_max_inclusive': int(score_max),
        'score_detail_0802aa98': dict(score_detail),
        'rng_calls': tuple(rng_calls),
    }


def _duel_target_candidates(state: Any, actor_id: int) -> tuple[dict[str, Any], ...]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return ()
    actor_unit = _find_battle_unit(state, int(actor_id))
    actor_side = _battle_side(state, actor, actor_unit)
    if int(actor_side) < 0:
        return ()
    out: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        x, y = _unit_xy(state, off, unit)
        if not gba_battle_route_valid_cell(x, y) or _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        av = gba_battle_duel_availability(state, int(actor_id), tid)
        if not bool(av.get('allowed', False)):
            continue
        out.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(side),
            'strength': _unit_strength(state, off, unit),
            'runtime_b12_troops': _troops(state, off, unit),
            'relation': int(av.get('relation', 0) or 0),
            'terrain_mix': int(av.get('terrain_mix', 0) or 0),
            'dist2': int(av.get('dist2', 0) or 0),
            'availability': av,
            'candidate_index': len(out),
        })
    return tuple(out)


def gba_battle_duel_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': 'duel_0x0802B3B9', 'candidates': ()}
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    if int(actor_side) < 0:
        return {'ok': True, 'reason': 'battle_side_unmaterialized', 'family': 'duel_0x0802B3B9', 'actor_officer_id': int(actor_id), 'actor_name': str(getattr(actor, 'name', actor_id)), 'actor_side': int(actor_side), 'candidates': (), 'candidate_count': 0}
    candidates = _duel_target_candidates(state, int(actor_id))
    return {
        'ok': True,
        'family': 'duel_0x0802B3B9',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'candidate_count': len(candidates),
        'candidates': candidates,
        'handler_addr': GBA_BATTLE_DUEL_HANDLER_ADDR,
        'availability_addr': GBA_BATTLE_DUEL_AVAILABILITY_ADDR,
        'target_root_picker_addr': GBA_BATTLE_DUEL_TARGET_ROOT_PICKER_ADDR,
        'target_scorer_addr': GBA_BATTLE_DUEL_TARGET_SCORER_ADDR,
    }


def _choose_duel_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) > 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual', 'manual_target_not_available_for_duel'
    if not candidates:
        return None, 'explicit_target', 'no_duel_candidate'
    return None, 'explicit_target', 'explicit_duel_target_required'


def gba_battle_duel_private_fighter_struct_08046ad8(
    state: Any,
    officer_id: int,
    *,
    opponent_id: int = -1,
    current_hp: int = -1,
    mode_or_status: int = 0,
) -> dict[str, Any]:
    """Build the byte-shaped private fighter struct initialized at ``0x08046AD8``.

    The native object is private to the duel resolver.  The strict Python mirror
    now exposes a deterministic 0x18-byte packet with the fields consumed by the
    modeled result tail: officer id, power, HP gauge, troop low word, battle side,
    terrain tag, relation/terrain mix to the opponent, status/mode and the score
    band used by target selection.
    """
    officer = _find_officer(state, int(officer_id))
    if officer is None:
        return {'ok': False, 'officer_id': int(officer_id), 'raw_hex': '', 'reason': 'officer_not_found', 'resolver_init_addr': GBA_BATTLE_DUEL_RESOLVER_INIT_ADDR}
    unit = _find_battle_unit(state, int(officer_id))
    try:
        eff_int = max(0, int(getattr(officer, 'effective_intelligence')))
    except Exception:
        eff_int = max(0, int(getattr(officer, 'intelligence', 0)))
    eff_martial = _effective_martial(officer)
    raw_power = max(1, eff_martial + (eff_int >> 2))
    power = min(GBA_BATTLE_DUEL_POWER_CAP, raw_power)
    troops = _troops(state, officer, unit)
    hp_initial = _duel_initial_hp(power, troops)
    hp_current = hp_initial if int(current_hp) < 0 else max(0, min(GBA_BATTLE_DUEL_POWER_CAP, int(current_hp)))
    x, y = _unit_xy(state, officer, unit)
    side = _battle_side(state, officer, unit)
    tag = _unit_terrain_tag(state, officer, unit)
    relation = 0
    terrain_mix = 0
    if int(opponent_id) >= 0:
        av = gba_battle_duel_availability(state, int(officer_id), int(opponent_id))
        if av.get('ok'):
            relation = int(av.get('relation', 0) or 0)
            terrain_mix = int(av.get('terrain_mix', 0) or 0)
    raw = bytearray(GBA_BATTLE_DUEL_PRIVATE_STRUCT_SIZE)
    _write_u16(raw, 0x00, int(officer_id))
    _write_u16(raw, 0x02, power)
    _write_u16(raw, 0x04, hp_initial)
    _write_u16(raw, 0x06, hp_current)
    _write_u16(raw, 0x08, troops)
    _write_u8(raw, 0x0A, side)
    _write_u8(raw, 0x0B, tag)
    _write_u16(raw, 0x0C, relation)
    _write_u16(raw, 0x0E, terrain_mix)
    _write_u16(raw, 0x10, mode_or_status)
    _write_u16(raw, 0x12, hp_current)
    _write_u16(raw, 0x14, GBA_BATTLE_DUEL_SCORE_MIN)
    _write_u16(raw, 0x16, GBA_BATTLE_DUEL_SCORE_MAX)
    fields = {
        'officer_id': int(officer_id),
        'name': str(getattr(officer, 'name', officer_id)),
        'xy': (int(x), int(y)),
        'effective_martial': int(eff_martial),
        'effective_intelligence': int(eff_int),
        'raw_power': int(raw_power),
        'power': int(power),
        'initial_hp': int(hp_initial),
        'current_hp': int(hp_current),
        'troops': int(troops),
        'battle_side': int(side),
        'terrain_tag': int(tag),
        'relation': int(relation),
        'terrain_mix': int(terrain_mix),
        'mode_or_status': int(mode_or_status),
    }
    return {
        'ok': True,
        'officer_id': int(officer_id),
        'struct_size': int(GBA_BATTLE_DUEL_PRIVATE_STRUCT_SIZE),
        'raw_hex': bytes(raw).hex(),
        'fields': fields,
        'field_layout': tuple(tuple(v) for v in GBA_BATTLE_DUEL_PRIVATE_STRUCT_FIELDS),
        'resolver_init_addr': int(GBA_BATTLE_DUEL_RESOLVER_INIT_ADDR),
        'native_private_struct_bytes_pending': False,
        'private_struct_modeled': True,
    }


def gba_battle_duel_power_score(state: Any, officer_id: int) -> dict[str, Any]:
    """Modeled power source for the common ``0x08046AD8`` duel body.

    This now includes the byte-shaped private fighter struct initialized by
    ``0x08046AD8``.  The stat formula remains the strict playable mirror
    (effective martial plus an intelligence quarter, clamped to 0x00DC), but the
    private work bytes are no longer opaque to the trace surface.
    """
    fighter = gba_battle_duel_private_fighter_struct_08046ad8(state, int(officer_id))
    if not fighter.get('ok'):
        return {'ok': False, 'officer_id': int(officer_id), 'power': 0, 'reason': fighter.get('reason', 'officer_not_found')}
    fields = dict(fighter.get('fields', {}) or {})
    return {
        'ok': True,
        'officer_id': int(officer_id),
        'name': str(fields.get('name', officer_id)),
        'effective_martial': int(fields.get('effective_martial', 0) or 0),
        'effective_intelligence': int(fields.get('effective_intelligence', 0) or 0),
        'raw_power': int(fields.get('raw_power', 0) or 0),
        'power': int(fields.get('power', 0) or 0),
        'power_cap': int(GBA_BATTLE_DUEL_POWER_CAP),
        'troops': int(fields.get('troops', 0) or 0),
        'private_struct': fighter,
        'private_struct_hex': str(fighter.get('raw_hex', '')),
        'resolver_addr': int(GBA_BATTLE_DUEL_RESOLVER_ADDR),
        'resolver_init_addr': int(GBA_BATTLE_DUEL_RESOLVER_INIT_ADDR),
        'native_private_struct_bytes_pending': False,
        'private_struct_modeled': True,
    }


def _duel_initial_hp(power: int, troops: int) -> int:
    # Keep the private duel-gauge in the same 0..0xDC range that the native
    # wait helper consumes after the minigame.  Troops only add a small tiebreak
    # term so officer stats remain dominant.
    troop_term = max(0, min(40, int(troops) // 300))
    return max(1, min(GBA_BATTLE_DUEL_POWER_CAP, int(power) + troop_term))


def _set_duel_wait_from_hp(officer: Any, unit: Any | None, hp_after: int) -> dict[str, Any]:
    before = max(0, int(getattr(officer, 'battle_runtime_b17', getattr(officer, 'wait_recovery', 0))))
    # Native ``0x08046034`` computes a small wait/recovery byte from the private
    # duel struct +0x12 using a 100/0xDC scale and clamps zero to one.
    after = max(1, min(0xFA, (max(0, int(hp_after)) * 100) // max(1, GBA_BATTLE_DUEL_POWER_CAP)))
    for obj in (officer, unit):
        if obj is None:
            continue
        for attr in ('battle_runtime_b17', 'wait_recovery'):
            try:
                setattr(obj, attr, after)
            except Exception:
                pass
    return {
        'officer_id': int(getattr(officer, 'id', -1)),
        'name': str(getattr(officer, 'name', getattr(officer, 'id', '?'))),
        'before': int(before),
        'after': int(after),
        'hp_after': int(max(0, hp_after)),
        'wait_apply_addr': int(GBA_BATTLE_DUEL_WAIT_APPLY_ADDR),
    }


def _apply_duel_status_code(officer: Any, unit: Any | None, code: int) -> dict[str, Any]:
    before = max(0, int(getattr(officer, 'battle_duel_status_code', 0))) & 0xFF
    code_i = max(0, int(code)) & 0xFF
    for obj in (officer, unit):
        if obj is None:
            continue
        try:
            setattr(obj, 'battle_duel_status_code', code_i)
        except Exception:
            pass
    return {
        'officer_id': int(getattr(officer, 'id', -1)),
        'name': str(getattr(officer, 'name', getattr(officer, 'id', '?'))),
        'before': int(before),
        'after': int(code_i),
        'status_apply_addr': int(GBA_BATTLE_DUEL_STATUS_APPLY_ADDR),
    }


def _duel_round_damage(power: int, opposing_power: int, round_index: int) -> int:
    diff = max(0, int(power) - int(opposing_power))
    return max(4, min(48, 8 + (diff // 18) + int(round_index)))


def gba_battle_duel_resolve_08046c14(state: Any, actor_id: int, target_id: int, *, mode: int = 0) -> dict[str, Any]:
    """Modeled duel body behind high-level wrapper ``0x08046C14``.

    ``0x08046C14(first, second)`` clears its two duel globals, calls the common
    ``0x08046AD8`` body and returns its ``u16`` result.  The sibling wrapper
    ``0x08046C5C`` is used by other callers and is not the wrapper called by
    ``0x0802AFBC``.  The common duel calculation remains modeled here; this
    surface mirrors its externally visible winner/draw, status, wait and cost
    contract but does not claim byte-exact ``0x08046AD8`` internals.
    """
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return GbaBattleDuelRecord(
            ok=False,
            family='duel_0x08046C14',
            actor_officer_id=int(actor_id),
            actor_name=str(getattr(actor, 'name', actor_id)) if actor is not None else '',
            target_officer_id=int(target_id),
            target_name=str(getattr(target, 'name', target_id)) if target is not None else '',
            blocked_reason='actor_or_target_not_found',
        ).as_dict()

    availability = gba_battle_duel_availability(state, int(actor_id), int(target_id))
    if not bool(availability.get('allowed', False)):
        return GbaBattleDuelRecord(
            ok=False,
            family='duel_0x08046C14',
            actor_officer_id=int(actor_id),
            actor_name=str(getattr(actor, 'name', actor_id)),
            target_officer_id=int(target_id),
            target_name=str(getattr(target, 'name', target_id)),
            blocked_reason=str(availability.get('reason', 'availability_failed')),
            relation=int(availability.get('relation', 0) or 0),
            terrain_mix=int(availability.get('terrain_mix', 0) or 0),
            dist2=int(availability.get('dist2', 0) or 0),
            actor_tag=int(availability.get('actor_tag', 0) or 0),
            target_tag=int(availability.get('target_tag', 0) or 0),
            availability_detail=dict(availability),
        ).as_dict()

    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    ax, ay = _unit_xy(state, actor, actor_unit)
    tx, ty = _unit_xy(state, target, target_unit)
    actor_power_d = gba_battle_duel_power_score(state, int(actor_id))
    target_power_d = gba_battle_duel_power_score(state, int(target_id))
    actor_power = max(1, int(actor_power_d.get('power', 1) or 1))
    target_power = max(1, int(target_power_d.get('power', 1) or 1))
    actor_troops_before = _troops(state, actor, actor_unit)
    target_troops_before = _troops(state, target, target_unit)
    actor_hp = _duel_initial_hp(actor_power, actor_troops_before)
    target_hp = _duel_initial_hp(target_power, target_troops_before)
    actor_hp_before = actor_hp
    target_hp_before = target_hp
    total_power = max(1, actor_power + target_power)
    rounds: list[dict[str, Any]] = []
    actor_hits = 0
    target_hits = 0
    for round_idx in range(1, GBA_BATTLE_DUEL_ROUND_COUNT + 1):
        roll = int(rng.rand(total_power)) if hasattr(rng, 'rand') else 0
        actor_strikes = roll < actor_power
        if actor_strikes:
            damage = _duel_round_damage(actor_power, target_power, round_idx)
            before = target_hp
            target_hp = max(0, target_hp - damage)
            actor_hits += 1
            rounds.append({'round': round_idx, 'roll': roll, 'range': total_power, 'winner': int(actor_id), 'winner_name': str(getattr(actor, 'name', actor_id)), 'damage': damage, 'target': int(target_id), 'target_hp_before': before, 'target_hp_after': target_hp})
        else:
            damage = _duel_round_damage(target_power, actor_power, round_idx)
            before = actor_hp
            actor_hp = max(0, actor_hp - damage)
            target_hits += 1
            rounds.append({'round': round_idx, 'roll': roll, 'range': total_power, 'winner': int(target_id), 'winner_name': str(getattr(target, 'name', target_id)), 'damage': damage, 'target': int(actor_id), 'target_hp_before': before, 'target_hp_after': actor_hp})
        if actor_hp == 0 or target_hp == 0:
            break

    winner_id = -1
    loser_id = -1
    draw = False
    if actor_hp > target_hp:
        winner_id, loser_id = int(actor_id), int(target_id)
    elif target_hp > actor_hp:
        winner_id, loser_id = int(target_id), int(actor_id)
    elif actor_hits > target_hits:
        winner_id, loser_id = int(actor_id), int(target_id)
    elif target_hits > actor_hits:
        winner_id, loser_id = int(target_id), int(actor_id)
    elif int(mode) != 0:
        if actor_power >= target_power:
            winner_id, loser_id = int(actor_id), int(target_id)
        else:
            winner_id, loser_id = int(target_id), int(actor_id)
    else:
        draw = True

    status_trace: list[dict[str, Any]] = []
    if draw:
        status_trace.append(_apply_duel_status_code(actor, actor_unit, GBA_BATTLE_DUEL_DRAW_STATUS_CODE))
        status_trace.append(_apply_duel_status_code(target, target_unit, GBA_BATTLE_DUEL_DRAW_STATUS_CODE))
    elif winner_id == int(actor_id):
        status_trace.append(_apply_duel_status_code(actor, actor_unit, GBA_BATTLE_DUEL_WIN_STATUS_CODE))
    else:
        status_trace.append(_apply_duel_status_code(target, target_unit, GBA_BATTLE_DUEL_WIN_STATUS_CODE))

    wait_trace = (
        _set_duel_wait_from_hp(actor, actor_unit, actor_hp),
        _set_duel_wait_from_hp(target, target_unit, target_hp),
    )
    actor_cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, GBA_BATTLE_DUEL_NATIVE_COST_DELTA)
    target_cost_trace = _add_battle_cost_byte_to_linked_unit(state, target, GBA_BATTLE_DUEL_NATIVE_COST_DELTA)
    cost_trace = tuple(dict(v, side='actor') for v in actor_cost_trace) + tuple(dict(v, side='target') for v in target_cost_trace)

    actor_private_final = gba_battle_duel_private_fighter_struct_08046ad8(state, int(actor_id), opponent_id=int(target_id), current_hp=actor_hp, mode_or_status=GBA_BATTLE_DUEL_DRAW_STATUS_CODE if draw else (GBA_BATTLE_DUEL_WIN_STATUS_CODE if winner_id == int(actor_id) else 0))
    target_private_final = gba_battle_duel_private_fighter_struct_08046ad8(state, int(target_id), opponent_id=int(actor_id), current_hp=target_hp, mode_or_status=GBA_BATTLE_DUEL_DRAW_STATUS_CODE if draw else (GBA_BATTLE_DUEL_WIN_STATUS_CODE if winner_id == int(target_id) else 0))

    winner = _find_officer(state, winner_id) if winner_id >= 0 else None
    loser = _find_officer(state, loser_id) if loser_id >= 0 else None
    record = GbaBattleDuelRecord(
        ok=True,
        family='duel_0x08046C14',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        target_x=int(tx),
        target_y=int(ty),
        relation=int(availability.get('relation', 0) or 0),
        terrain_mix=int(availability.get('terrain_mix', 0) or 0),
        dist2=int(availability.get('dist2', 0) or 0),
        actor_tag=int(availability.get('actor_tag', 0) or 0),
        target_tag=int(availability.get('target_tag', 0) or 0),
        winner_officer_id=int(winner_id),
        winner_name=str(getattr(winner, 'name', winner_id)) if winner is not None else '',
        loser_officer_id=int(loser_id),
        loser_name=str(getattr(loser, 'name', loser_id)) if loser is not None else '',
        draw=bool(draw),
        actor_power=int(actor_power),
        target_power=int(target_power),
        actor_duel_hp_before=int(actor_hp_before),
        target_duel_hp_before=int(target_hp_before),
        actor_duel_hp_after=int(actor_hp),
        target_duel_hp_after=int(target_hp),
        actor_duel_hp_loss=int(actor_hp_before - actor_hp),
        target_duel_hp_loss=int(target_hp_before - target_hp),
        actor_wait_before=int(wait_trace[0]['before']),
        actor_wait_after=int(wait_trace[0]['after']),
        target_wait_before=int(wait_trace[1]['before']),
        target_wait_after=int(wait_trace[1]['after']),
        actor_cost_delta=int(GBA_BATTLE_DUEL_NATIVE_COST_DELTA),
        target_cost_delta=int(GBA_BATTLE_DUEL_NATIVE_COST_DELTA),
        actor_troops_before=int(actor_troops_before),
        actor_troops_after=int(_troops(state, actor, actor_unit)),
        target_troops_before=int(target_troops_before),
        target_troops_after=int(_troops(state, target, target_unit)),
        winner_status_code=0 if draw else int(GBA_BATTLE_DUEL_WIN_STATUS_CODE),
        draw_status_code=int(GBA_BATTLE_DUEL_DRAW_STATUS_CODE) if draw else 0,
        rounds=tuple(rounds),
        cost_trace=tuple(cost_trace),
        status_trace=tuple(status_trace),
        wait_trace=tuple(wait_trace),
        availability_detail=dict(availability),
        resolver_detail={
            'actor_xy': (int(ax), int(ay)),
            'target_xy': (int(tx), int(ty)),
            'actor_power_detail': dict(actor_power_d),
            'target_power_detail': dict(target_power_d),
            'actor_private_struct_final': dict(actor_private_final),
            'target_private_struct_final': dict(target_private_final),
            'private_struct_size': int(GBA_BATTLE_DUEL_PRIVATE_STRUCT_SIZE),
            'total_power': int(total_power),
            'mode': int(mode),
            'round_count': int(len(rounds)),
            'result_tail_addr': int(GBA_BATTLE_DUEL_RESULT_TAIL_ADDR),
            'status_apply_addr': int(GBA_BATTLE_DUEL_STATUS_APPLY_ADDR),
            'wait_apply_addr': int(GBA_BATTLE_DUEL_WAIT_APPLY_ADDR),
            'cost_add_addr': int(GBA_BATTLE_DUEL_COST_ADD_ADDR),
            'troops_unchanged_by_resolver_tail': True,
        },
    ).as_dict()
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_duel_challenge_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    """Modeled enemy-menu index 5 ``一騎討ち`` challenge + resolver surface.

    Native flow: ``0x0802B3B9`` builds the challenge packet and target choice,
    then the accepted pair enters ``0x08046C14``.  The resolver now models the
    externally visible ``0x08046080`` tail: winner/draw return value, status
    writeback, wait-byte writeback and fixed cost-byte add for both fighters.
    """
    actor = _find_officer(state, int(actor_id))
    actor_name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_duel_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_duel_target(candidates, target_id)
    if cand is None:
        return GbaBattleDuelRecord(
            ok=False,
            family='duel_0x0802B3B9',
            actor_officer_id=int(actor_id),
            actor_name=actor_name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
        ).as_dict()

    av = dict(cand.get('availability', {}) or {})
    target_id_i = int(cand.get('officer_id', -1))
    record = dict(gba_battle_duel_resolve_08046c14(state, int(actor_id), target_id_i, mode=0))
    record.update({
        'family': 'duel_0x0802B3B9_to_0x08046C14',
        'selected_by': selected_by,
        'candidates': candidates,
        'availability_detail': av or dict(record.get('availability_detail', {}) or {}),
        'target_x': int(cand.get('x', record.get('target_x', -1))),
        'target_y': int(cand.get('y', record.get('target_y', -1))),
        'relation': int(cand.get('relation', record.get('relation', 0)) or 0),
        'terrain_mix': int(cand.get('terrain_mix', record.get('terrain_mix', 0)) or 0),
        'dist2': int(cand.get('dist2', record.get('dist2', 0)) or 0),
        'actor_tag': int(av.get('actor_tag', record.get('actor_tag', 0)) or 0),
        'target_tag': int(av.get('target_tag', record.get('target_tag', 0)) or 0),
    })
    detail = dict(record.get('resolver_detail', {}) or {})
    detail.update({
        'challenge_handler_addr': int(GBA_BATTLE_DUEL_HANDLER_ADDR),
        'challenge_wrapper_addr': int(GBA_BATTLE_DUEL_CHALLENGE_WRAPPER_ADDR),
        'challenge_prompt_table_addr': int(GBA_BATTLE_DUEL_PROMPT_TABLE_ADDR),
        'challenge_text_addr': int(GBA_BATTLE_DUEL_CHALLENGE_TEXT_ADDR),
        'selected_by': selected_by,
    })
    record['resolver_detail'] = detail
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def format_gba_battle_duel_result(record: Mapping[str, Any]) -> str:
    actor = _battle_named_value(record.get('actor_name'))
    target = _battle_named_value(record.get('target_name'))
    lines = [_battle_action_line(record, "duel", target=target)]
    _append_block_reason(lines, record)
    if bool(record.get("ok", False)):
        if bool(record.get("draw", False)):
            lines.append(t("battle.result.duel_draw"))
        else:
            lines.append(t("battle.result.duel_winner", winner=_battle_named_value(record.get("winner_name"))))
        lines.append(t(
            "battle.result.duel_hp",
            actor=actor,
            actor_before=int(record.get("actor_duel_hp_before", 0) or 0),
            actor_after=int(record.get("actor_duel_hp_after", 0) or 0),
            target=target,
            target_before=int(record.get("target_duel_hp_before", 0) or 0),
            target_after=int(record.get("target_duel_hp_after", 0) or 0),
        ))
        for raw in tuple(record.get("rounds", ()) or ())[:GBA_BATTLE_DUEL_ROUND_COUNT]:
            round_record = dict(raw)
            lines.append(t(
                "battle.result.duel_round",
                round=int(round_record.get("round", 0) or 0),
                winner=_battle_named_value(round_record.get("winner_name")),
                damage=int(round_record.get("damage", 0) or 0),
            ))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Cooperative / surrounding assault helpers (v49, 一斉)
# ---------------------------------------------------------------------------


def _effective_leadership_for_assault(state: Any, actor: Any) -> dict[str, Any]:
    """Modeled ``0x0805B670(current_selected)`` leadership gate source."""
    root_id = int(getattr(actor, 'linked_root_officer_id', -1))
    root = _find_officer(state, root_id) if root_id >= 0 else None
    if root is None:
        root = actor
        root_id = int(getattr(actor, 'id', -1))
    try:
        value = int(getattr(root, 'effective_leadership'))
    except Exception:
        value = int(getattr(root, 'leadership', 0))
    return {
        'root_officer_id': root_id,
        'root_name': str(getattr(root, 'name', root_id)),
        'effective_leadership': max(0, value),
        'threshold': GBA_BATTLE_COOP_AVAILABILITY_LEAD_THRESHOLD,
        'native_item_bonus_pending': False,
    }


def gba_battle_cooperative_helper_list(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Build the modeled ``0x08029784`` same-side co-attacker list for 一斉.

    Native source is the around-target opposite-side local-neighbor family.  The
    strict shell preserves the important shape: six-neighbor scan, de-dup, actor
    must be one of the helpers, and every helper must be on actor's side.
    """
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'reason': 'actor_or_target_not_found', 'helpers': (), 'helper_count': 0, 'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR}
    actor_unit = _find_battle_unit(state, int(actor_id))
    target_unit = _find_battle_unit(state, int(target_id))
    actor_side = _battle_side(state, actor, actor_unit)
    target_side = _battle_side(state, target, target_unit)
    if int(actor_side) < 0 or int(target_side) < 0:
        return {'ok': False, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'target_side': int(target_side), 'helpers': (), 'helper_count': 0, 'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR}
    if int(actor_side) == int(target_side):
        return {'ok': False, 'reason': 'target_not_opposite_side', 'helpers': (), 'helper_count': 0, 'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR}
    tx, ty = _unit_xy(state, target, target_unit)
    if not gba_battle_route_valid_cell(tx, ty):
        return {'ok': False, 'reason': 'target_xy_invalid', 'helpers': (), 'helper_count': 0, 'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR}
    low = _low_layer(state)
    occ = _occupied_by_xy(state)
    helpers: list[dict[str, Any]] = []
    seen: set[int] = set()
    for dir_code in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(low, tx, ty, dir_code, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        nx, ny = int(proj['x']), int(proj['y'])
        found = occ.get((nx, ny))
        if found is None:
            continue
        helper, helper_unit, helper_side = found
        hid = int(getattr(helper, 'id', getattr(helper_unit, 'officer_id', -1)))
        if hid < 0 or hid in seen:
            continue
        if int(helper_side) != int(actor_side):
            continue
        if _troops(state, helper, helper_unit) <= 0:
            continue
        seen.add(hid)
        helpers.append({
            'officer_id': hid,
            'name': str(getattr(helper, 'name', hid)),
            'x': nx,
            'y': ny,
            'side': int(helper_side),
            'strength': _unit_strength(state, helper, helper_unit),
            'runtime_b12_troops': _troops(state, helper, helper_unit),
            'dir_code_from_target': int(dir_code),
            'candidate_index': len(helpers),
        })
    actor_in_list = any(int(h.get('officer_id', -1)) == int(actor_id) for h in helpers)
    total = sum(max(0, int(h.get('runtime_b12_troops', 0) or 0)) for h in helpers)
    return {
        'ok': actor_in_list,
        'reason': '' if actor_in_list else 'actor_not_adjacent_to_target_helper_list',
        'actor_officer_id': int(actor_id),
        'target_officer_id': int(target_id),
        'actor_side': int(actor_side),
        'target_side': int(target_side),
        'target_x': tx,
        'target_y': ty,
        'helper_count': len(helpers),
        'helper_ids': tuple(int(h['officer_id']) for h in helpers),
        'total_helper_strength': int(total),
        'helpers': tuple(helpers),
        'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR,
        'around_target_list_source_addr': GBA_BATTLE_LOCAL_MOVE_CTX_ADDR,
        'mode_bit': 1,
        'native_mode_bit_filter_pending': False,
    }


def gba_battle_cooperative_availability(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Modeled enemy-menu index 1 availability / target-side helper gate."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return {'ok': False, 'allowed': False, 'reason': 'actor_or_target_not_found', 'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR}
    if _is_naval_battle(state):
        return {'ok': True, 'allowed': False, 'reason': 'naval_battle_forbidden', 'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR}
    lead = _effective_leadership_for_assault(state, actor)
    if int(lead.get('effective_leadership', 0) or 0) <= GBA_BATTLE_COOP_AVAILABILITY_LEAD_THRESHOLD:
        return {'ok': True, 'allowed': False, 'reason': 'linked_root_leadership_le_0x45', 'leadership': lead, 'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR}
    helper_list = gba_battle_cooperative_helper_list(state, int(actor_id), int(target_id))
    if not bool(helper_list.get('ok', False)):
        return {'ok': True, 'allowed': False, 'reason': helper_list.get('reason', 'helper_list_failed'), 'leadership': lead, 'helper_list': helper_list, 'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR}
    if int(helper_list.get('helper_count', 0) or 0) <= 1:
        return {'ok': True, 'allowed': False, 'reason': 'helper_count_le_1_menu_unavailable', 'leadership': lead, 'helper_list': helper_list, 'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR}
    return {
        'ok': True,
        'allowed': True,
        'reason': 'helper_count_gt_1_and_leadership_gate_ok',
        'leadership': lead,
        'helper_list': helper_list,
        'helper_count': int(helper_list.get('helper_count', 0) or 0),
        'helper_ids': tuple(helper_list.get('helper_ids', ()) or ()),
        'total_helper_strength': int(helper_list.get('total_helper_strength', 0) or 0),
        'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR,
        'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR,
    }


def _signed_quotient_080cbb6c(value: int, denom: int) -> int:
    denom_i = int(denom)
    if denom_i == 0:
        return 0
    value_i = int(value)
    sign = -1 if (value_i < 0) != (denom_i < 0) else 1
    return sign * (abs(value_i) // abs(denom_i))


def _runtime_b_head_active_0805bea8(officer: Any, unit: Any | None = None) -> bool:
    for obj in (unit, officer):
        if obj is None:
            continue
        try:
            flags = int(getattr(obj, 'battle_runtime_flags1a'))
        except Exception:
            continue
        if flags >= 0:
            return (flags & 0x20) != 0
    return False


def _auto_contact_candidate_score_08023e34(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    relation_d = gba_battle_contact_distance(state, int(actor_id), int(target_id))
    relation = int(relation_d.get('relation', 0xFFFF) or 0xFFFF)
    target = _find_officer(state, int(target_id))
    target_unit = _find_battle_unit(state, int(target_id))
    target_troops = _troops(state, target, target_unit) if target is not None else 0
    if relation > 1:
        return {
            'ok': True,
            'score': 0,
            'reason': 'relation_gt_0x0200effe',
            'relation': int(relation),
            'relation_limit': 1,
            'target_runtime_b12_troops': int(target_troops),
            'distance_detail': relation_d,
            'picker_addr': GBA_BATTLE_AUTO_CONTACT_TARGET_PICKER_ADDR,
            'score_callback_addr': GBA_BATTLE_AUTO_CONTACT_TARGET_SCORE_CALLBACK_ADDR,
        }
    score_input = 0x7724 - int(target_troops)
    base_score = _signed_quotient_080cbb6c(score_input, 500)
    head_active = _runtime_b_head_active_0805bea8(target, target_unit)
    score = int(base_score) * (5 if head_active else 1)
    return {
        'ok': True,
        'score': int(score),
        'reason': 'auto_contact_score_08023e34',
        'relation': int(relation),
        'relation_limit': 1,
        'target_runtime_b12_troops': int(target_troops),
        'score_input_0x7724_minus_troops': int(score_input),
        'base_score_080cbb6c': int(base_score),
        'head_active_0805bea8': bool(head_active),
        'head_active_multiplier': 5 if head_active else 1,
        'distance_detail': relation_d,
        'picker_addr': GBA_BATTLE_AUTO_CONTACT_TARGET_PICKER_ADDR,
        'score_callback_addr': GBA_BATTLE_AUTO_CONTACT_TARGET_SCORE_CALLBACK_ADDR,
        'signed_quotient_addr': GBA_BATTLE_SIGNED_QUOTIENT_HELPER_ADDR,
        'head_active_addr': GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR,
    }


def gba_battle_cooperative_targets(state: Any, actor_id: int) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    if actor is None:
        return {'ok': False, 'reason': 'actor_not_found', 'family': 'cooperative_issei', 'candidates': ()}
    actor_side = _battle_side(state, actor, _find_battle_unit(state, int(actor_id)))
    if int(actor_side) < 0:
        return {'ok': True, 'reason': 'battle_side_unmaterialized', 'actor_side': int(actor_side), 'family': 'cooperative_issei', 'candidates': ()}
    out: list[dict[str, Any]] = []
    for off in list(getattr(state, 'officers', []) or []):
        tid = int(getattr(off, 'id', -1))
        if tid < 0 or tid == int(actor_id):
            continue
        unit = _find_battle_unit(state, tid)
        if unit is None:
            continue
        x, y = _unit_xy(state, off, unit)
        if not gba_battle_route_valid_cell(x, y) or _troops(state, off, unit) <= 0:
            continue
        side = _battle_side(state, off, unit)
        if int(side) < 0 or int(side) == int(actor_side):
            continue
        av = gba_battle_cooperative_availability(state, int(actor_id), tid)
        if not bool(av.get('allowed', False)):
            continue
        auto_score = _auto_contact_candidate_score_08023e34(state, int(actor_id), tid)
        out.append({
            'officer_id': tid,
            'name': str(getattr(off, 'name', tid)),
            'x': x,
            'y': y,
            'side': int(side),
            'strength': _unit_strength(state, off, unit),
            'runtime_b12_troops': _troops(state, off, unit),
            'helper_count': int(av.get('helper_count', 0) or 0),
            'total_helper_strength': int(av.get('total_helper_strength', 0) or 0),
            'helper_ids': tuple(av.get('helper_ids', ()) or ()),
            'availability': av,
            'auto_contact_score': int(auto_score.get('score', 0) or 0),
            'auto_contact_score_detail': auto_score,
            'candidate_index': len(out),
        })
    return {
        'ok': True,
        'family': 'cooperative_issei',
        'actor_officer_id': int(actor_id),
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'actor_side': int(actor_side),
        'candidate_count': len(out),
        'candidates': tuple(out),
        'availability_addr': GBA_BATTLE_COOP_APPLY_ADDR,
        'helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR,
    }


def _choose_cooperative_target(candidates: tuple[dict[str, Any], ...], manual_target_id: int | None) -> tuple[dict[str, Any] | None, str, str]:
    if manual_target_id is not None and int(manual_target_id) >= 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return cand, 'manual', ''
        return None, 'manual_invalid', 'manual_target_not_available_for_issei'
    if not candidates:
        return None, 'none', 'no_available_issei_targets'
    scored = [dict(cand) for cand in candidates if int(cand.get('auto_contact_score', 0) or 0) > 0]
    if not scored:
        return None, 'auto_080248e4_no_positive_score', 'no_080248e4_candidate'
    best = scored[0]
    for cand in scored[1:]:
        if int(cand.get('auto_contact_score', 0) or 0) > int(best.get('auto_contact_score', 0) or 0):
            best = cand
    return best, 'auto_080248e4_argmax', ''


def gba_battle_cooperative_helper_damage_core(
    state: Any,
    helper_id: int,
    target_id: int,
    total_helper_strength: int,
    helper_count: int,
) -> dict[str, Any]:
    """Apply one ``0x08029880(helper,target,total,count)`` damage step."""
    helper = _find_officer(state, int(helper_id))
    target = _find_officer(state, int(target_id))
    helper_unit = _find_battle_unit(state, int(helper_id))
    target_unit = _find_battle_unit(state, int(target_id))
    if helper is None or target is None:
        return {'ok': False, 'reason': 'helper_or_target_not_found', 'helper_damage_addr': GBA_BATTLE_COOP_HELPER_DAMAGE_ADDR}
    helper_before = _troops(state, helper, helper_unit)
    target_before = _troops(state, target, target_unit)
    helper_pool = max(1, int(total_helper_strength) + 1)
    helper_count_i = max(1, int(helper_count))
    target_power_raw = int(gba_battle_combat_power_core(state, int(target_id), mode=0).get('power', 0) or 0)
    helper_power_raw = int(gba_battle_combat_power_core(state, int(helper_id), mode=0).get('power', 0) or 0)
    lhs_base = (target_power_raw * helper_before) // helper_pool
    lhs_d = gba_battle_position_adjusted_power(state, int(helper_id), int(target_id), lhs_base)
    rhs_d = gba_battle_position_adjusted_power(state, int(target_id), int(helper_id), helper_power_raw)
    lhs = int(lhs_d.get('power', 0) or 0)
    rhs = int(rhs_d.get('power', 0) or 0)
    ratio = _ratio100(lhs, rhs)
    comp = 100 - ratio
    sq_ratio = ratio * ratio
    sq_comp = comp * comp
    sq_sum = max(1, sq_ratio + sq_comp)
    shared_block = (target_before * helper_before) // helper_pool
    target_block = max(1, (shared_block // 12) + 1)
    helper_block = max(1, (helper_before // 12) + 1)
    target_rand = gba_battle_damage_random_block(target_block, sq_comp, sq_sum)
    helper_rand = gba_battle_damage_random_block(helper_block, sq_ratio, sq_sum)
    target_extra_roll = _rand(10) + 10
    helper_extra_roll = _rand(15) + 5
    target_loss_pre = int(target_rand.get('value', 0) or 0) + (helper_block * target_extra_roll) // target_block
    helper_loss_pre_raw = int(helper_rand.get('value', 0) or 0) + (target_block * helper_extra_roll) // helper_block
    helper_reduction = (helper_loss_pre_raw * (helper_count_i - 1)) // 20
    helper_loss_pre = max(0, helper_loss_pre_raw - helper_reduction)
    target_loss, target_after = _subtract_runtime_b12(state, target, target_unit, target_loss_pre)
    helper_loss, helper_after = _subtract_runtime_b12(state, helper, helper_unit, helper_loss_pre)
    return {
        'ok': True,
        'helper_officer_id': int(helper_id),
        'helper_name': str(getattr(helper, 'name', helper_id)),
        'target_officer_id': int(target_id),
        'target_name': str(getattr(target, 'name', target_id)),
        'total_helper_strength': int(total_helper_strength),
        'helper_pool': helper_pool,
        'helper_count': helper_count_i,
        'lhs_base': lhs_base,
        'lhs': lhs,
        'rhs': rhs,
        'ratio': ratio,
        'comp': comp,
        'sq_ratio': sq_ratio,
        'sq_comp': sq_comp,
        'sq_sum': sq_sum,
        'shared_block': shared_block,
        'target_block': target_block,
        'helper_block': helper_block,
        'target_random_block': int(target_rand.get('value', 0) or 0),
        'helper_random_block': int(helper_rand.get('value', 0) or 0),
        'target_extra_roll': target_extra_roll,
        'helper_extra_roll': helper_extra_roll,
        'target_loss_pre': int(target_loss_pre),
        'helper_loss_pre_raw': int(helper_loss_pre_raw),
        'helper_loss_reduction': int(helper_reduction),
        'helper_loss_pre': int(helper_loss_pre),
        'target_troops_before': target_before,
        'target_troops_after': target_after,
        'target_loss': target_loss,
        'helper_troops_before': helper_before,
        'helper_troops_after': helper_after,
        'helper_loss': helper_loss,
        'helper_defeated': helper_after == 0,
        'target_defeated': target_after == 0,
        'target_power_raw': target_power_raw,
        'helper_power_raw': helper_power_raw,
        'lhs_detail': lhs_d,
        'rhs_detail': rhs_d,
        'target_random_block_detail': target_rand,
        'helper_random_block_detail': helper_rand,
        'helper_damage_addr': GBA_BATTLE_COOP_HELPER_DAMAGE_ADDR,
        'damage_random_block_addr': GBA_BATTLE_DAMAGE_RANDOM_BLOCK_ADDR,
        'runtime_b12_subtract_addr': GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR,
    }


def gba_battle_apply_cooperative_assault(state: Any, actor_id: int, target_id: int) -> dict[str, Any]:
    """Apply the ``helper_count > 1`` body of ``0x08029BD4``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        return GbaBattleCooperativeRecord(False, 'cooperative_issei_0x08029BD5', int(actor_id), '').as_dict() | {'blocked_reason': 'actor_or_target_not_found'}
    av = gba_battle_cooperative_availability(state, int(actor_id), int(target_id))
    helper_list = dict(gba_battle_cooperative_helper_list(state, int(actor_id), int(target_id)))
    helpers = tuple(dict(h) for h in tuple(helper_list.get('helpers', ()) or ()))
    helper_ids = tuple(int(h.get('officer_id', -1)) for h in helpers if int(h.get('officer_id', -1)) >= 0)
    total_helper_strength = int(helper_list.get('total_helper_strength', 0) or 0)
    helper_count = len(helper_ids)
    if helper_count <= 1:
        raise ValueError(
            '0x08029BD4 cooperative damage body requires helper_count > 1; '
            'use gba_battle_cooperative_handler_08029bd4 for the native 0/1 branches'
        )
    target_unit = _find_battle_unit(state, int(target_id))
    target_x, target_y = _unit_xy(state, target, target_unit)
    target_before = _troops(state, target, target_unit)
    first_pass: list[dict[str, Any]] = []
    for hid in helper_ids:
        helper = _find_officer(state, hid)
        if helper is None:
            continue
        action_end = _consume_linked_root_action_0805c194(state, helper)
        cost_delta = _rand(3) + 1
        cost_trace = _add_battle_cost_byte_to_linked_unit(state, helper, cost_delta)
        first_pass.append({
            'helper_officer_id': hid,
            'helper_name': str(getattr(helper, 'name', hid)),
            'action_end_0805c194': action_end,
            'cost_delta': cost_delta,
            'cost_trace': tuple(cost_trace),
            'init_entry_tween_addr': 0x080BB714,
            'native_init_entry_tween_presenter_pending': False,
        })
    damage_records: list[dict[str, Any]] = []
    defeat_tails: list[dict[str, Any]] = []
    target_total_loss = 0
    for hid in helper_ids:
        if _troops(state, target, target_unit) <= 0:
            break
        detail = gba_battle_cooperative_helper_damage_core(state, hid, int(target_id), total_helper_strength, helper_count)
        damage_records.append(detail)
        target_total_loss += int(detail.get('target_loss', 0) or 0)
        helper = _find_officer(state, hid)
        helper_unit = _find_battle_unit(state, hid)
        if int(detail.get('target_troops_after', 0) or 0) == 0:
            destination_mode = _battle_unit_class_0805bc24(helper, helper_unit)
            if destination_mode < 0:
                raise ValueError('0x08029BD4 target defeat branch requires helper battle class')
            defeat_tails.append(gba_battle_defeat_apply_tail_shell(
                state,
                int(target_id),
                destination_mode=int(destination_mode) & 0xFF,
                r2=1,
                r3=0,
                reason='cooperative_target_zero',
                family='cooperative_issei_0x08029BD5',
            ))
            break
        if int(detail.get('helper_troops_after', 0) or 0) == 0:
            destination_mode = _battle_unit_class_0805bc24(target, target_unit)
            if destination_mode < 0:
                raise ValueError('0x08029BD4 helper defeat branch requires target battle class')
            defeat_tails.append(gba_battle_defeat_apply_tail_shell(
                state,
                hid,
                destination_mode=int(destination_mode) & 0xFF,
                r2=1,
                r3=0,
                reason='cooperative_helper_zero',
                family='cooperative_issei_0x08029BD5',
            ))
    target_after = _troops(state, target, target_unit)
    record = GbaBattleCooperativeRecord(
        ok=True,
        family='cooperative_issei_0x08029BD5',
        actor_officer_id=int(actor_id),
        actor_name=str(getattr(actor, 'name', actor_id)),
        target_officer_id=int(target_id),
        target_name=str(getattr(target, 'name', target_id)),
        target_x=target_x,
        target_y=target_y,
        helper_count=helper_count,
        helper_ids=helper_ids,
        total_helper_strength=total_helper_strength,
        target_troops_before=target_before,
        target_troops_after=target_after,
        target_loss=target_total_loss,
        target_defeated=target_after == 0,
        helper_first_pass=tuple(first_pass),
        helper_damage_records=tuple(damage_records),
        availability_detail={
            **dict(av),
            'helper_list_at_handler_entry': helper_list,
            'handler_does_not_repeat_availability_gate': True,
        },
        native_staging_presenter_pending=False,
        native_defeat_apply_presenter_pending=False,
        native_command_menu_prompt_pending=False,
    ).as_dict()
    record['command_prompt_packet'] = gba_battle_command_prompt_packet('cooperative_issei_0x08029BD5', int(actor_id), int(target_id))
    record['staging_presenter_packet'] = {
        'ok': True,
        'staging_presenter_addr': GBA_BATTLE_COOP_STAGING_PRESENTER_ADDR,
        'anchor_picker_addr': GBA_BATTLE_COOP_ANCHOR_PICKER_ADDR,
        'numeric_presenter_addr': GBA_BATTLE_COOP_NUMERIC_PRESENTER_ADDR,
        'helper_ids': helper_ids,
        'native_staging_presenter_pending': False,
    }
    record['defeat_tails'] = tuple(defeat_tails)
    record['defeat_tail'] = defeat_tails[0] if defeat_tails else {'ok': True, 'defeated': False, 'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR, 'native_defeat_apply_presenter_pending': False}
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_cooperative_handler_08029bd4(
    state: Any,
    actor_id: int,
    target_id: int,
    *,
    caller_return_thumb: int | None = None,
) -> dict[str, Any]:
    """Execute all three helper-count branches of ``0x08029BD4``."""
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        raise ValueError('0x08029BD4 requires materialized actor and target officers')
    helper_list = dict(gba_battle_cooperative_helper_list(state, int(actor_id), int(target_id)))
    helper_ids = tuple(int(value) for value in tuple(helper_list.get('helper_ids', ()) or ()))
    helper_count = int(helper_list.get('helper_count', len(helper_ids)) or 0)
    if helper_count != len(helper_ids):
        raise ValueError('0x08029784 helper count/list mismatch')
    if helper_count == 0:
        record: dict[str, Any] = {
            'ok': True,
            'family': 'cooperative_issei_0x08029BD5',
            'actor_officer_id': int(actor_id),
            'target_officer_id': int(target_id),
            'branch': 'helper_count_zero_return_without_apply',
            'helper_list': helper_list,
            'helper_ids': (),
            'helper_count': 0,
            'rng_calls': 0,
            'runtime_write_called': False,
        }
    elif helper_count == 1:
        normal = gba_battle_attack_apply_normal(
            state,
            int(actor_id),
            int(target_id),
            caller_return_thumb=0x08029C27,
        )
        record = {
            **dict(normal),
            'family': 'cooperative_issei_0x08029BD5_single_helper_normal',
            'branch': 'helper_count_one_calls_08028cf0',
            'helper_list': helper_list,
            'helper_ids': helper_ids,
            'helper_count': 1,
            'normal_handler_call_site': 0x08029C22,
            'normal_handler_return_thumb': 0x08029C27,
        }
    else:
        record = dict(gba_battle_apply_cooperative_assault(state, int(actor_id), int(target_id)))
        record['branch'] = 'helper_count_gt_one_cooperative_apply'
        record['helper_list'] = helper_list
    return_thumb = None if caller_return_thumb is None else int(caller_return_thumb) & 0xFFFFFFFF
    record['native_return'] = {
        'source': 'saved_lr_popped_into_r0_at_0x08029efc',
        'return_value': return_thumb,
        'semantic_result': False,
    }
    if return_thumb is not None:
        record['return_value'] = return_thumb
    return record


def gba_battle_cooperative_attack_shell(state: Any, actor_id: int, *, target_id: int | None = None) -> dict[str, Any]:
    actor = _find_officer(state, int(actor_id))
    name = str(getattr(actor, 'name', actor_id)) if actor is not None else ''
    listing = gba_battle_cooperative_targets(state, int(actor_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    cand, selected_by, reason = _choose_cooperative_target(candidates, target_id)
    if cand is None:
        return GbaBattleCooperativeRecord(
            ok=False,
            family='cooperative_issei_0x08029BD5',
            actor_officer_id=int(actor_id),
            actor_name=name,
            blocked_reason=reason or str(listing.get('reason', 'target_choice_failed')),
            selected_by=selected_by,
            candidates=candidates,
        ).as_dict()
    result = gba_battle_apply_cooperative_assault(state, int(actor_id), int(cand.get('officer_id', -1)))
    if isinstance(result, dict):
        result = dict(result)
        result['selected_by'] = selected_by
        result['candidates'] = candidates
    return result


# ---------------------------------------------------------------------------
# Local enemy list / target chooser / attack shell
# ---------------------------------------------------------------------------


def gba_battle_local_enemy_list(state: Any, selected_officer_id: int) -> dict[str, Any]:
    """Build the local enemy list used by ``0x0804D724``.

    The native helper has additional current-mode gates.  The strict shell uses
    the confirmed six-neighbor local shape and reports all candidate fields so
    later exact filters can be added without changing the public contract.
    """
    selected = _find_officer(state, int(selected_officer_id))
    if selected is None:
        return {'ok': False, 'reason': 'selected_officer_not_found', 'candidates': (), 'local_enemy_list_addr': GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR}
    unit = _find_battle_unit(state, int(selected_officer_id))
    sx, sy = _unit_xy(state, selected, unit)
    if not gba_battle_route_valid_cell(sx, sy):
        return {'ok': False, 'reason': 'selected_xy_invalid', 'candidates': (), 'local_enemy_list_addr': GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR}
    side = _battle_side(state, selected, unit)
    low = _low_layer(state)
    occ = _occupied_by_xy(state)
    candidates: list[GbaBattleLocalTarget] = []
    seen: set[int] = set()
    for dir_code in (1, 2, 3, 4, 5, 6):
        proj = gba_battle_project_neighbor(low, sx, sy, dir_code, mode=1)
        if not bool(proj.get('ok', False)):
            continue
        nx, ny = int(proj['x']), int(proj['y'])
        found = occ.get((nx, ny))
        if found is None:
            continue
        target, target_unit, target_side = found
        tid = int(getattr(target, 'id', getattr(target_unit, 'officer_id', -1)))
        if tid == int(selected_officer_id) or tid in seen:
            continue
        if int(target_side) == int(side):
            continue
        seen.add(tid)
        candidates.append(GbaBattleLocalTarget(
            officer_id=tid,
            name=str(getattr(target, 'name', tid)),
            x=nx,
            y=ny,
            side=int(target_side),
            strength=_unit_strength(state, target, target_unit),
            runtime_b12_troops=_troops(state, target, target_unit),
            distance=1,
            candidate_index=len(candidates),
        ))
    return {
        'ok': True,
        'selected_officer_id': int(selected_officer_id),
        'selected_name': str(getattr(selected, 'name', selected_officer_id)),
        'selected_x': sx,
        'selected_y': sy,
        'selected_side': side,
        'candidate_count': len(candidates),
        'candidates': tuple(c.as_dict() for c in candidates),
        'local_enemy_list_addr': GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR,
        'native_current_mode_filters_pending': False,
        'native_strength_helper_pending': False,
    }


def gba_battle_choose_local_target(
    state: Any,
    selected_officer_id: int,
    *,
    manual_target_id: int | None = None,
) -> dict[str, Any]:
    """Model ``0x0802F7B4`` target selection up to the attack-call boundary."""
    listing = gba_battle_local_enemy_list(state, int(selected_officer_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    selected = _find_officer(state, int(selected_officer_id))
    unit = _find_battle_unit(state, int(selected_officer_id))
    selected_strength = _unit_strength(state, selected, unit) if selected is not None else 0
    if not bool(listing.get('ok', False)):
        return {'ok': False, 'reason': listing.get('reason', 'list_failed'), 'listing': listing, 'target': None, 'chosen_by': ''}
    if not candidates:
        return {'ok': False, 'reason': 'no_local_enemy_targets', 'listing': listing, 'target': None, 'chosen_by': ''}

    if manual_target_id is not None and int(manual_target_id) >= 0:
        for cand in candidates:
            if int(cand.get('officer_id', -1)) == int(manual_target_id):
                return {'ok': True, 'reason': 'manual_candidate', 'listing': listing, 'target': cand, 'chosen_by': 'manual', 'mode': len(candidates), 'selected_strength': selected_strength}
        return {'ok': False, 'reason': 'manual_target_not_in_local_enemy_list', 'listing': listing, 'target': None, 'chosen_by': 'manual_invalid', 'mode': len(candidates), 'selected_strength': selected_strength}

    if len(candidates) == 1:
        return {'ok': True, 'reason': 'mode_1_direct_first_target', 'listing': listing, 'target': candidates[0], 'chosen_by': 'mode_1_direct', 'mode': 1, 'selected_strength': selected_strength}

    if selected_strength <= GBA_BATTLE_LOCAL_ATTACK_STRENGTH_THRESHOLD:
        return {'ok': False, 'reason': 'selected_strength_le_0x05DC', 'listing': listing, 'target': None, 'chosen_by': 'auto_weakest_blocked', 'mode': len(candidates), 'selected_strength': selected_strength}

    # Native weakest-pick uses <= in the comparison, so later equal-strength
    # candidates replace earlier candidates.
    best = candidates[0]
    best_strength = int(best.get('strength', 0xFFFF))
    for cand in candidates:
        strength = int(cand.get('strength', 0xFFFF))
        if best_strength >= strength:
            best = cand
            best_strength = strength
    return {'ok': True, 'reason': 'auto_weakest_target', 'listing': listing, 'target': best, 'chosen_by': 'auto_weakest', 'mode': len(candidates), 'selected_strength': selected_strength}


def _local_target_human_gate_0805c5dc(state: Any, actor: Any) -> dict[str, Any]:
    """Exact owner-human part of ``0x0805C5DC(actor)``."""
    actor_id = int(getattr(actor, 'id', 0xFFFF)) if actor is not None else 0xFFFF
    if actor is None or actor_id == 0xFFFF:
        return {
            'gate_addr': GBA_BATTLE_CURRENT_OFFICER_HUMAN_GATE_ADDR,
            'actor_officer_id': 0xFFFF,
            'force_id': 0xFF,
            'raw_value': 0,
            'value': False,
            'source': 'officer_0xffff_early_return',
        }
    object_force_id = int(getattr(actor, 'force_id', -1))
    force_id = 0xFF if object_force_id == -1 else object_force_id
    owner_source = '0x08006F48_runtime_a_owner_object_mirror'
    if not 0 <= force_id <= 0xFF:
        battle = _battle(state)
        context = {
            'actor_officer_id': int(actor_id),
            'actor_force_id': int(force_id),
            'actor_city_id': int(getattr(actor, 'city_id', -1)),
            'actor_linked_root_officer_id': int(
                getattr(actor, 'linked_root_officer_id', -1)
            ),
            'active_force_id': int(getattr(state, 'active_force_id', -1)),
            'year': int(getattr(state, 'current_year', -1)),
            'month': int(getattr(state, 'current_month', -1)),
            'turn': int(getattr(state, 'current_turn', -1)),
            'battle_city_id': int(getattr(battle, 'city_id', -1)),
            'battle_attacker_force_id': int(
                getattr(battle, 'attacker_force_id', -1)
            ),
            'battle_defender_force_id': int(
                getattr(battle, 'defender_force_id', -1)
            ),
        }
        raise ValueError(
            f'0x0805C5DC actor force id must be u8: {context!r}'
        )
    if force_id == 0xFF:
        raw_value = 0
        read_offset: int | None = None
    else:
        raw = getattr(state, 'gba_global_02013500_raw', b'') if state is not None else b''
        if isinstance(raw, memoryview):
            raw = raw.tobytes()
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        if not isinstance(raw, bytes) or len(raw) <= 0x1D + force_id:
            raise ValueError(
                f'0x0805C5DC requires 0x02013500 raw byte +0x{0x1D + force_id:X}'
            )
        read_offset = 0x1D + force_id
        raw_value = int(raw[read_offset])
    return {
        'gate_addr': GBA_BATTLE_CURRENT_OFFICER_HUMAN_GATE_ADDR,
        'owner_human_predicate_addr': 0x08009070,
        'force_human_flag_getter_addr': 0x080615D0,
        'actor_officer_id': int(actor_id) & 0xFFFF,
        'force_id': int(force_id),
        'owner_source': owner_source,
        'raw_value': int(raw_value),
        'read_offset_02013500': read_offset,
        'value': bool(raw_value != 0),
        'source': '0x08006F48_then_0x080615D0',
    }


def _local_target_delegated_gate_0805be20(state: Any, actor: Any) -> dict[str, Any]:
    actor_id = int(getattr(actor, 'id', -1))
    unit = _find_battle_unit(state, actor_id)
    root_ids = [
        int(getattr(obj, 'linked_root_officer_id'))
        for obj in (actor, unit)
        if obj is not None and hasattr(obj, 'linked_root_officer_id')
    ]
    if not root_ids or any(value < 0 for value in root_ids) or len(set(root_ids)) != 1:
        raise ValueError(f'0x0805BE20 requires matching linked-root mirrors for {actor_id}')
    root_id = int(root_ids[0])
    root = _find_officer(state, root_id)
    if root is None:
        raise ValueError(f'0x0805BE20 requires linked-root officer {root_id}')
    flags = int(getattr(root, 'battle_runtime_flags1a', -1))
    if not 0 <= flags <= 0xFFFF:
        raise ValueError(f'0x0805BE20 requires root runtime-B +0x1A for {root_id}')
    return {
        'getter_addr': GBA_BATTLE_LINKED_ROOT_DELEGATED_GETTER_ADDR,
        'linked_root_getter_addr': 0x0805A6B8,
        'actor_officer_id': int(actor_id),
        'root_officer_id': int(root_id),
        'flags1a_u16': int(flags),
        'mask': 0x10,
        'value': bool(flags & 0x10),
    }


def _local_target_state_snapshot(state: Any, actor: Any, target_ids: Sequence[int]) -> dict[str, Any]:
    battle = _battle(state)
    positions: dict[int, tuple[int, int, int]] = {}
    for officer_id in (int(getattr(actor, 'id', -1)), *(int(value) for value in target_ids)):
        officer = _find_officer(state, officer_id)
        unit = _find_battle_unit(state, officer_id)
        if officer is None or unit is None:
            continue
        positions[int(officer_id)] = (
            *_unit_xy(state, officer, unit),
            int(getattr(unit, 'facing', getattr(officer, 'battle_facing', -1))),
        )
    return {
        'runtime_a': bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b''),
        'runtime_b': bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b''),
        'battle_global': bytes(getattr(state, 'gba_global_02013500_raw', b'') or b''),
        'route_work': (
            tuple(getattr(battle, 'route_score_grid', ()) or ()),
            tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
            dict(getattr(battle, 'route_work_snapshot', {}) or {}),
            dict(getattr(battle, 'last_route_build', {}) or {}),
        ) if battle is not None else ((), (), {}, {}),
        'positions': positions,
        'rng_seed': int(rng.get_seed32()),
    }


def _local_target_snapshot_diff(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    def changed_offsets(left: bytes, right: bytes) -> tuple[int, ...]:
        if len(left) != len(right):
            return tuple(range(max(len(left), len(right))))
        return tuple(i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1])

    return {
        'runtime_a_changed_offsets': changed_offsets(bytes(before['runtime_a']), bytes(after['runtime_a'])),
        'runtime_b_changed_offsets': changed_offsets(bytes(before['runtime_b']), bytes(after['runtime_b'])),
        'battle_global_changed_offsets': changed_offsets(bytes(before['battle_global']), bytes(after['battle_global'])),
        'route_work_unchanged': before['route_work'] == after['route_work'],
        'position_facing_unchanged': before['positions'] == after['positions'],
        'positions_before': dict(before['positions']),
        'positions_after': dict(after['positions']),
        'rng_seed_before': int(before['rng_seed']),
        'rng_seed_after': int(after['rng_seed']),
    }


def gba_battle_local_target_dispatch_0802f7b4(
    state: Any,
    actor_id: int,
    mode: int,
    id_list: Sequence[int],
    *,
    chooser_steps_080bcc28: Sequence[Mapping[str, Any]] | None = None,
    caller_return_thumb: int | None = None,
) -> dict[str, Any]:
    """Execute the exact business branches of ``0x0802F7B4``.

    ``mode`` is the native u8 candidate count.  The manual cursor loop validates
    against exactly six halfwords, while the automatic branch scans ``mode``
    entries and uses later-equal weakest-target replacement.
    """
    actor_id_i = int(actor_id)
    mode_i = int(mode)
    if not 0 <= actor_id_i <= 0xFFFF:
        raise ValueError('0x0802F7B4 actor must be u16')
    if not 1 <= mode_i <= 0xFF:
        raise ValueError('0x0802F7B4 mode must be a nonzero u8 candidate count')
    ids = tuple(int(value) for value in id_list)
    if any(value < 0 or value > 0xFFFF for value in ids):
        raise ValueError('0x0802F7B4 id_list entries must be u16')
    if len(ids) < mode_i:
        raise ValueError(f'0x0802F7B4 mode {mode_i} exceeds id_list length {len(ids)}')
    actor = _find_officer(state, actor_id_i)
    actor_unit = _find_battle_unit(state, actor_id_i)
    if actor is None or actor_unit is None:
        raise ValueError(f'0x0802F7B4 requires materialized actor/unit {actor_id_i}')
    caller_return: int | None = None
    if caller_return_thumb is not None:
        caller_return = int(caller_return_thumb)
        if not 0 <= caller_return <= 0xFFFFFFFF or (caller_return & 1) == 0:
            raise ValueError('0x0802F7B4 caller return must be an odd Thumb u32')

    human = _local_target_human_gate_0805c5dc(state, actor) if mode_i != 1 else {}
    delegated = _local_target_delegated_gate_0805be20(state, actor) if mode_i != 1 and bool(human['value']) else {}
    manual = bool(mode_i != 1 and human.get('value', False) and not delegated.get('value', False))
    if manual and len(ids) < 6:
        raise ValueError('0x0802F7B4 manual branch requires six u16 id-list entries')
    before = _local_target_state_snapshot(state, actor, ids[:max(mode_i, 6 if manual else mode_i)])
    branch = ''
    target_id = 0xFFFF
    chooser_trace: list[dict[str, Any]] = []
    internal_return_thumb: int | None = None

    if mode_i == 1:
        branch = 'mode_1_direct_first_target'
        target_id = int(ids[0])
        internal_return_thumb = GBA_BATTLE_LOCAL_TARGET_DIRECT_ATTACK_RETURN_THUMB
    elif manual:
        branch = 'manual_cursor_loop'
        if chooser_steps_080bcc28 is None:
            raise ValueError('0x0802F7B4 manual branch requires explicit 0x080BCC28 chooser steps')
        accepted_ids = tuple(int(value) for value in ids[:6])
        for index, raw_step in enumerate(tuple(chooser_steps_080bcc28)):
            if not isinstance(raw_step, Mapping):
                raise ValueError('0x0802F7B4 chooser step must be a mapping')
            if 'return_value' not in raw_step:
                raise ValueError('0x0802F7B4 chooser step requires return_value')
            rc = int(raw_step['return_value'])
            if not 0 <= rc <= 0xFFFFFFFF:
                raise ValueError('0x080BCC28 return must be u32')
            row: dict[str, Any] = {
                'index': int(index),
                'chooser_addr': GBA_BATTLE_LOCAL_TARGET_CURSOR_CHOOSER_ADDR,
                'return_value': int(rc),
                'prompt_text_addr': GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR,
                'candidate_validation_count': 6,
            }
            if rc != 0:
                row['result'] = 'cancel'
                chooser_trace.append(row)
                after = _local_target_state_snapshot(state, actor, ids[:6])
                return {
                    'ok': False,
                    'applied': False,
                    'canceled': True,
                    'branch': branch,
                    'blocked_reason': 'chooser_canceled_nonzero_return',
                    'actor_officer_id': actor_id_i,
                    'mode': mode_i,
                    'id_list_u16': ids,
                    'human_gate_0805c5dc': dict(human),
                    'delegated_gate_0805be20': dict(delegated),
                    'chooser_trace': tuple(chooser_trace),
                    'overlay_calls': (0x0803CAF0, 0x0803CB00),
                    'native_return': {'semantic_result': False, 'caller_return_thumb': caller_return},
                    'state_diff': _local_target_snapshot_diff(before, after),
                    'target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
                    'attack_apply_addr': GBA_BATTLE_ATTACK_APPLY_ADDR,
                }
            if 'x' not in raw_step or 'y' not in raw_step:
                raise ValueError('0x0802F7B4 accepted chooser step requires x and y')
            x, y = int(raw_step['x']), int(raw_step['y'])
            if not gba_battle_route_valid_cell(x, y):
                raise ValueError(f'0x0802F7B4 chooser returned invalid cell ({x}, {y})')
            occupant = _battle_occupant_at_cell_0803df98(state, x, y)
            occupant_id = 0xFFFF if occupant is None else int(occupant[2]) & 0xFFFF
            if 'occupant_id_0803df98' in raw_step and int(raw_step['occupant_id_0803df98']) != occupant_id:
                raise ValueError('0x0802F7B4 explicit occupant diverges from live 0x0803DF98 result')
            row.update({'x': x, 'y': y, 'occupant_id_0803df98': occupant_id})
            if occupant_id == 0xFFFF:
                row['result'] = 'retry_empty_cell'
            elif occupant_id not in accepted_ids:
                row['result'] = 'retry_not_in_first_six_ids'
            else:
                row['result'] = 'accepted'
                target_id = int(occupant_id)
                internal_return_thumb = GBA_BATTLE_LOCAL_TARGET_MANUAL_ATTACK_RETURN_THUMB
            chooser_trace.append(row)
            if target_id != 0xFFFF:
                break
        if target_id == 0xFFFF:
            raise ValueError('0x0802F7B4 manual chooser input exhausted before accept/cancel')
    else:
        branch = 'automatic_later_equal_weakest'
        actor_troops = _troops(state, actor, actor_unit)
        if actor_troops <= GBA_BATTLE_LOCAL_ATTACK_STRENGTH_THRESHOLD:
            after = _local_target_state_snapshot(state, actor, ids[:mode_i])
            return {
                'ok': False,
                'applied': False,
                'canceled': False,
                'branch': branch,
                'blocked_reason': 'actor_runtime_b12_le_0x05dc',
                'actor_officer_id': actor_id_i,
                'actor_runtime_b12': int(actor_troops),
                'mode': mode_i,
                'id_list_u16': ids,
                'human_gate_0805c5dc': dict(human),
                'delegated_gate_0805be20': dict(delegated),
                'chooser_trace': (),
                'native_return': {'semantic_result': False, 'caller_return_thumb': caller_return},
                'state_diff': _local_target_snapshot_diff(before, after),
                'target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
                'attack_apply_addr': GBA_BATTLE_ATTACK_APPLY_ADDR,
            }
        best_strength = 0xFFFF
        scan: list[dict[str, Any]] = []
        for index, candidate_id in enumerate(ids[:mode_i]):
            candidate = _find_officer(state, int(candidate_id))
            candidate_unit = _find_battle_unit(state, int(candidate_id))
            if candidate is None or candidate_unit is None:
                raise ValueError(f'0x0802F7B4 automatic branch requires candidate {candidate_id}')
            strength = _troops(state, candidate, candidate_unit)
            replaced = best_strength >= strength
            scan.append({
                'index': int(index),
                'candidate_officer_id': int(candidate_id),
                'runtime_b12': int(strength),
                'best_before': int(best_strength),
                'replaced_on_less_or_equal': bool(replaced),
            })
            if replaced:
                best_strength = int(strength)
                target_id = int(candidate_id)
        chooser_trace = scan
        internal_return_thumb = GBA_BATTLE_LOCAL_TARGET_AUTO_ATTACK_RETURN_THUMB

    damage = gba_battle_attack_apply_normal(
        state,
        actor_id_i,
        int(target_id),
        caller_return_thumb=int(internal_return_thumb),
    )
    after = _local_target_state_snapshot(state, actor, ids[:max(mode_i, 6 if manual else mode_i)])
    return {
        'ok': True,
        'applied': True,
        'canceled': False,
        'branch': branch,
        'actor_officer_id': actor_id_i,
        'target_officer_id': int(target_id),
        'mode': mode_i,
        'id_list_u16': ids,
        'human_gate_0805c5dc': dict(human),
        'delegated_gate_0805be20': dict(delegated),
        'chooser_trace': tuple(chooser_trace),
        'damage': dict(damage),
        'internal_attack_return_thumb': int(internal_return_thumb),
        'native_return': {'semantic_result': False, 'caller_return_thumb': caller_return},
        'state_diff': _local_target_snapshot_diff(before, after),
        'target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
        'attack_apply_addr': GBA_BATTLE_ATTACK_APPLY_ADDR,
    }


def gba_battle_local_attack_shell(
    state: Any,
    selected_officer_id: int,
    *,
    manual_target_id: int | None = None,
    chooser_steps_080bcc28: Sequence[Mapping[str, Any]] | None = None,
    caller_return_thumb: int | None = None,
) -> dict[str, Any]:
    """Execute the modeled ``0x0802F7B4 -> 0x08028CF0`` boundary.

    This wrapper applies the confirmed single-target ``通常`` damage path:
    ``0x08028CF0(actor,target) -> 0x08028990(actor,target,1,0)``.
    Presenter and defeat-tail packets are surfaced as closed, non-pending
    records; this wrapper does not substitute any non-normal attack family.
    """
    selected = _find_officer(state, int(selected_officer_id))
    name = str(getattr(selected, 'name', selected_officer_id)) if selected is not None else ''
    listing = gba_battle_local_enemy_list(state, int(selected_officer_id))
    candidates = tuple(dict(v) for v in tuple(listing.get('candidates', ()) or ()))
    if not bool(listing.get('ok', False)) or not candidates:
        record = GbaBattleAttackRecord(
            ok=False,
            selected_officer_id=int(selected_officer_id),
            selected_name=name,
            candidate_count=len(candidates),
            chosen_by='',
            mode=len(candidates),
            selected_strength=_troops(state, selected, _find_battle_unit(state, int(selected_officer_id))) if selected is not None else 0,
            blocked_reason=str(listing.get('reason', 'no_local_enemy_targets')),
            candidates=tuple(candidates),
        ).as_dict()
    else:
        id_list = tuple(int(candidate.get('officer_id', 0xFFFF)) for candidate in candidates)
        padded_ids = id_list + (0xFFFF,) * max(0, 6 - len(id_list))
        exact_steps = chooser_steps_080bcc28
        if manual_target_id is not None and exact_steps is not None:
            raise ValueError('0x0802F7B4 wrapper accepts manual_target_id or chooser steps, not both')
        if manual_target_id is not None:
            target_row = next(
                (candidate for candidate in candidates if int(candidate.get('officer_id', -1)) == int(manual_target_id)),
                None,
            )
            if target_row is None:
                record = GbaBattleAttackRecord(
                    ok=False,
                    selected_officer_id=int(selected_officer_id),
                    selected_name=name,
                    candidate_count=len(candidates),
                    chosen_by='manual_input_validation',
                    mode=len(candidates),
                    selected_strength=_troops(
                        state,
                        selected,
                        _find_battle_unit(state, int(selected_officer_id)),
                    ),
                    blocked_reason='manual_target_not_in_local_enemy_list',
                    candidates=tuple(candidates),
                ).as_dict()
                battle = _battle(state)
                _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
                _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
                return record
            exact_steps = ({
                'return_value': 0,
                'x': int(target_row.get('x', -1)),
                'y': int(target_row.get('y', -1)),
                'occupant_id_0803df98': int(manual_target_id),
            },)
        dispatch = gba_battle_local_target_dispatch_0802f7b4(
            state,
            int(selected_officer_id),
            len(candidates),
            padded_ids,
            chooser_steps_080bcc28=exact_steps,
            caller_return_thumb=caller_return_thumb,
        )
        target_id = int(dispatch.get('target_officer_id', -1))
        target = next((candidate for candidate in candidates if int(candidate.get('officer_id', -1)) == target_id), {})
        damage = dict(dispatch.get('damage', {}) or {})
        record = GbaBattleAttackRecord(
            ok=bool(dispatch.get('ok', False)),
            selected_officer_id=int(selected_officer_id),
            selected_name=name,
            target_officer_id=target_id,
            target_name=str(target.get('name', '')),
            target_x=int(target.get('x', -1)),
            target_y=int(target.get('y', -1)),
            candidate_count=len(candidates),
            chosen_by=str(dispatch.get('branch', '')),
            mode=len(candidates),
            selected_strength=_troops(state, selected, _find_battle_unit(state, int(selected_officer_id))),
            candidates=tuple(candidates),
            damage=dict(damage),
            target_troops_before=int(damage.get('target_troops_before', 0) or 0),
            target_troops_after=int(damage.get('target_troops_after', 0) or 0),
            target_loss=int(damage.get('target_loss', 0) or 0),
            actor_troops_before=int(damage.get('actor_troops_before', 0) or 0),
            actor_troops_after=int(damage.get('actor_troops_after', 0) or 0),
            actor_loss=int(damage.get('actor_loss', 0) or 0),
            actor_cost_delta=int(damage.get('actor_cost_delta', 0) or 0),
            target_defeated=bool(damage.get('target_defeated', False)),
            actor_defeated=bool(damage.get('actor_defeated', False)),
            blocked_reason='' if bool(dispatch.get('ok', False)) else str(dispatch.get('blocked_reason', 'target_dispatch_failed')),
            native_attack_animation_presenter_pending=bool(damage.get('native_attack_animation_presenter_pending', False)),
            native_defeat_apply_presenter_pending=bool(damage.get('native_defeat_apply_presenter_pending', False)),
            native_non_normal_attack_families_pending=bool(damage.get('native_non_normal_attack_families_pending', False)),
        ).as_dict()
        record['dispatch_0802f7b4'] = dict(dispatch)
    battle = _battle(state)
    _store_history(battle, 'last_battle_attack', 'battle_attack_history', record)
    _store_history(state, 'gba_last_battle_attack', 'gba_battle_attack_history', record)
    return record


def gba_battle_attack_apply_normal(
    state: Any,
    actor_id: int,
    target_id: int,
    *,
    caller_return_thumb: int | None = None,
) -> dict[str, Any]:
    """Execute ``0x08028CF0(actor,target)`` single-target ``通常`` apply.

    The function is native-``void`` in practice: its epilogue pops the saved LR
    into ``r0`` and branches through it.  ``caller_return_thumb`` therefore
    describes the observable native ``r0`` for a concrete caller; it is never a
    damage or defeat result.
    """
    actor_id_i = int(actor_id)
    target_id_i = int(target_id)
    if not 0 <= actor_id_i <= 0xFFFF or not 0 <= target_id_i <= 0xFFFF:
        raise ValueError('0x08028CF0 requires u16 actor and target ids')
    actor = _find_officer(state, int(actor_id))
    target = _find_officer(state, int(target_id))
    if actor is None or target is None:
        raise ValueError(f'0x08028CF0 requires materialized actor/target {actor_id_i}/{target_id_i}')
    actor_unit = _find_battle_unit(state, actor_id_i)
    target_unit = _find_battle_unit(state, target_id_i)
    if actor_unit is None or target_unit is None:
        raise ValueError(f'0x08028CF0 requires materialized battle units {actor_id_i}/{target_id_i}')
    native_return_value: int | None = None
    if caller_return_thumb is not None:
        native_return_value = int(caller_return_thumb)
        if not 0 <= native_return_value <= 0xFFFFFFFF or (native_return_value & 1) == 0:
            raise ValueError('0x08028CF0 caller return must be an odd Thumb u32 address')

    runtime_a_before = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
    runtime_b_before = bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b'')
    global_before = bytes(getattr(state, 'gba_global_02013500_raw', b'') or b'')
    battle = _battle(state)
    route_before = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    ) if battle is not None else ((), (), {}, {})
    position_before = {
        'actor_xy': _unit_xy(state, actor, actor_unit),
        'target_xy': _unit_xy(state, target, target_unit),
        'actor_facing': int(getattr(actor_unit, 'facing', getattr(actor, 'battle_facing', -1))),
        'target_facing': int(getattr(target_unit, 'facing', getattr(target, 'battle_facing', -1))),
    }

    pre_presenter = gba_battle_attack_presenter_packet(
        {
            'actor_officer_id': actor_id_i,
            'target_officer_id': target_id_i,
            'family': 'normal_attack_0x08028CF0',
        },
        phase='pre_attack',
    )
    damage = gba_battle_mutual_damage_resolver(state, int(actor_id), int(target_id), mode=GBA_BATTLE_ATTACK_MODE_NORMAL)
    if not bool(damage.get('ok', False)):
        raise ValueError(f'0x08028990 failed inside 0x08028CF0: {damage.get("reason", "unknown")}')
    action_end = _consume_linked_root_action_0805c194(state, actor)
    cost_roll = _rand(3)
    cost_delta = cost_roll + 1
    cost_trace = _add_battle_cost_byte_to_linked_unit(state, actor, cost_delta)
    target_defeated = int(damage.get('target_troops_after', 0) or 0) == 0
    actor_defeated = int(damage.get('actor_troops_after', 0) or 0) == 0
    defeat_tail_subject = 'target' if target_defeated else 'actor' if actor_defeated else ''
    result_presenter = gba_battle_attack_presenter_packet(
        {
            'actor_officer_id': actor_id_i,
            'target_officer_id': target_id_i,
            'target_loss': int(damage.get('target_loss', 0) or 0),
            'actor_loss': int(damage.get('actor_loss', 0) or 0),
            'target_defeated': target_defeated,
            'actor_defeated': actor_defeated,
            'family': 'normal_attack_0x08028CF0',
        },
        phase='result',
    )
    defeat_tail: dict[str, Any]
    defeat_call: dict[str, Any]
    if target_defeated:
        opponent_class = _battle_unit_class_0805bc24(actor, actor_unit)
        if opponent_class < 0:
            raise ValueError('0x08028CF0 target defeat branch requires actor battle class')
        defeat_call = {
            'branch': 'target_zero_checked_first',
            'call_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
            'args': (target_id_i, int(opponent_class) & 0xFF, 1, 0),
        }
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            target_id_i,
            destination_mode=int(opponent_class) & 0xFF,
            r2=1,
            r3=0,
            reason='normal_attack',
            family='normal_attack_0x08028CF0',
        )
    elif actor_defeated:
        opponent_class = _battle_unit_class_0805bc24(target, target_unit)
        if opponent_class < 0:
            raise ValueError('0x08028CF0 actor defeat branch requires target battle class')
        defeat_call = {
            'branch': 'actor_zero_after_target_nonzero',
            'call_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
            'args': (actor_id_i, int(opponent_class) & 0xFF, 1, 0),
        }
        defeat_tail = gba_battle_defeat_apply_tail_shell(
            state,
            actor_id_i,
            destination_mode=int(opponent_class) & 0xFF,
            r2=1,
            r3=0,
            reason='normal_attack',
            family='normal_attack_0x08028CF0',
        )
    else:
        defeat_call = {'branch': 'both_nonzero', 'call_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR, 'called': False}
        defeat_tail = {
            'ok': True,
            'defeated': False,
            'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
            'native_defeat_apply_presenter_pending': False,
        }

    runtime_a_after = bytes(getattr(state, 'gba_officer_runtime_a_table_raw', b'') or b'')
    runtime_b_after = bytes(getattr(state, 'gba_officer_runtime_b_table_raw', b'') or b'')
    global_after = bytes(getattr(state, 'gba_global_02013500_raw', b'') or b'')
    route_after = (
        tuple(getattr(battle, 'route_score_grid', ()) or ()),
        tuple(getattr(battle, 'route_reverse_dir_buffer', ()) or ()),
        dict(getattr(battle, 'route_work_snapshot', {}) or {}),
        dict(getattr(battle, 'last_route_build', {}) or {}),
    ) if battle is not None else ((), (), {}, {})
    position_after = {
        'actor_xy': _unit_xy(state, actor, actor_unit),
        'target_xy': _unit_xy(state, target, target_unit),
        'actor_facing': int(getattr(actor_unit, 'facing', getattr(actor, 'battle_facing', -1))),
        'target_facing': int(getattr(target_unit, 'facing', getattr(target, 'battle_facing', -1))),
    }

    def changed_offsets(before: bytes, after: bytes) -> tuple[int, ...]:
        if len(before) != len(after):
            return tuple(range(max(len(before), len(after))))
        return tuple(index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1])

    return {
        'ok': True,
        'actor_officer_id': actor_id_i,
        'actor_name': str(getattr(actor, 'name', actor_id)),
        'target_officer_id': target_id_i,
        'target_name': str(getattr(target, 'name', target_id)),
        'mode': GBA_BATTLE_ATTACK_MODE_NORMAL,
        'target_loss': int(damage.get('target_loss', 0) or 0),
        'actor_loss': int(damage.get('actor_loss', 0) or 0),
        'target_troops_before': int(damage.get('target_troops_before', 0) or 0),
        'target_troops_after': int(damage.get('target_troops_after', 0) or 0),
        'actor_troops_before': int(damage.get('actor_troops_before', 0) or 0),
        'actor_troops_after': int(damage.get('actor_troops_after', 0) or 0),
        'target_defeated': target_defeated,
        'actor_defeated': actor_defeated,
        'defeat_tail_subject': defeat_tail_subject,
        'both_zero_target_branch_wins': bool(target_defeated and actor_defeated),
        'action_end_0805c194': dict(action_end),
        'readiness_after_action_end': int(action_end['readiness_after']),
        'actor_cost_delta': cost_delta,
        'cost_rng_08071500': {
            'addr': 0x08071500,
            'upper': 3,
            'roll': int(cost_roll),
            'delta': int(cost_delta),
            'handler_local_rng_call_count': 1,
        },
        'actor_cost_trace': tuple(cost_trace),
        'mutual_damage': dict(damage),
        'pre_attack_presenter_packet': pre_presenter,
        'result_presenter_packet': result_presenter,
        'defeat_tail_call': defeat_call,
        'defeat_tail': defeat_tail,
        'call_order': (
            0x0803BB48,
            0x08028990,
            0x0805B044,
            0x0805C194,
            0x08071500,
            0x0805B88C,
            0x080377D8,
            0x0805ACF8,
            *(
                (0x0805BC24, 0x0805E788)
                if target_defeated else
                (0x0805ACF8, 0x0805BC24, 0x0805E788)
                if actor_defeated else
                (0x0805ACF8,)
            ),
        ),
        'native_return': {
            'semantic_result': False,
            'source': 'saved_lr_popped_into_r0_at_0x08028dc2',
            'caller_return_thumb': native_return_value,
            'return_value': native_return_value,
            'menu_dispatch_call_site': 0x0802C9CA,
            'menu_dispatch_return_thumb': 0x0802C9CF,
            'direct_call_sites': (0x08026A6A, 0x08026EAA, 0x08027082, 0x08029C22, 0x0802F7DC, 0x0802F8AC, 0x0802F996),
        },
        'state_diff': {
            'runtime_a_changed_offsets': changed_offsets(runtime_a_before, runtime_a_after),
            'runtime_b_changed_offsets': changed_offsets(runtime_b_before, runtime_b_after),
            'battle_global_changed_offsets': changed_offsets(global_before, global_after),
            'route_work_unchanged': route_before == route_after,
            'position_facing_unchanged': position_before == position_after,
            'position_before': position_before,
            'position_after': position_after,
            'direct_route_work_cleanup_called': False,
            'direct_battle_global_write_called': False,
            'direct_runtime_a_write_called': False,
        },
        'attack_apply_addr': GBA_BATTLE_ATTACK_APPLY_ADDR,
        'contact_presenter_addr': GBA_BATTLE_CONTACT_PRESENTER_ADDR,
        'mutual_damage_resolver_addr': GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR,
        'runtime_b16_setter_addr': GBA_BATTLE_RUNTIME_B16_SETTER_ADDR,
        'cost_byte_add_addr': GBA_BATTLE_COST_BYTE_ADD_ADDR,
        'result_presenter_addr': GBA_BATTLE_RESULT_PRESENTER_ADDR,
        'defeat_apply_tail_addr': GBA_BATTLE_DEFEAT_APPLY_TAIL_ADDR,
        'native_attack_animation_presenter_pending': False,
        'native_defeat_apply_presenter_pending': False,
        'native_non_normal_attack_families_pending': False,
    }


# ---------------------------------------------------------------------------
# Engineering hazard / post-step contact shell
# ---------------------------------------------------------------------------


def _linked_unit_officer_ids(state: Any, officer: Any) -> list[int]:
    if officer is None:
        return []
    selected_id = int(getattr(officer, 'id', -1))
    root_id = int(getattr(officer, 'linked_root_officer_id', -1))
    if root_id < 0:
        root_id = selected_id
    root = _find_officer(state, root_id)
    if root is None:
        root = officer
        root_id = selected_id
    ids: list[int] = []
    seen: set[int] = set()
    current = root
    while current is not None:
        oid = int(getattr(current, 'id', -1))
        if oid < 0 or oid in seen:
            break
        ids.append(oid)
        seen.add(oid)
        next_id = int(getattr(current, 'linked_next_officer_id', -1))
        if next_id < 0 or next_id in seen:
            break
        current = _find_officer(state, next_id)
    for raw in list(getattr(root, 'linked_member_officer_ids', []) or []):
        try:
            oid = int(raw)
        except Exception:
            continue
        if oid >= 0 and oid not in seen:
            ids.append(oid)
            seen.add(oid)
    return ids


def gba_battle_random_unwounded_officer_in_unit(state: Any, selected_officer_id: int) -> dict[str, Any]:
    """Shell for ``0x0802F41C`` inside-unit random unwounded chooser."""
    selected = _find_officer(state, int(selected_officer_id))
    if selected is None:
        return {'ok': False, 'officer_id': -1, 'reason': 'selected_officer_not_found', 'chooser_addr': GBA_BATTLE_RANDOM_UNWOUNDED_OFFICER_ADDR}
    ids = _linked_unit_officer_ids(state, selected)
    officers = [_find_officer(state, oid) for oid in ids]
    officers = [off for off in officers if off is not None]
    if not officers:
        return {'ok': False, 'officer_id': -1, 'reason': 'unit_officer_list_empty', 'chooser_addr': GBA_BATTLE_RANDOM_UNWOUNDED_OFFICER_ADDR}
    # Native shuffles repeatedly, then takes the first officer whose wound bucket
    # (`0x08007D5C`) is zero.  This deterministic shell keeps list order unless a
    # ROM RNG is available, then performs the same shape of repeated swaps.
    work = list(officers)
    count = len(work)
    for _ in range(100):
        if count <= 1:
            break
        try:
            i = int(rng.rand(count)) % count
            j = int(rng.rand(count)) % count
        except Exception:
            break
        work[i], work[j] = work[j], work[i]
    for off in work:
        if (int(getattr(off, 'runtime_flags', 0)) & 0x07) == 0:
            return {
                'ok': True,
                'officer_id': int(getattr(off, 'id', -1)),
                'name': str(getattr(off, 'name', getattr(off, 'id', '?'))),
                'candidate_count': count,
                'chooser_addr': GBA_BATTLE_RANDOM_UNWOUNDED_OFFICER_ADDR,
            }
    return {'ok': False, 'officer_id': -1, 'reason': 'all_unit_officers_already_wounded', 'candidate_count': count, 'chooser_addr': GBA_BATTLE_RANDOM_UNWOUNDED_OFFICER_ADDR}


def gba_battle_hazard_troop_damage_core(state: Any, selected_officer_id: int) -> dict[str, Any]:
    """Exact numeric core for ``0x0802F5F8(unit)``."""
    off = _find_officer(state, int(selected_officer_id))
    unit = _find_battle_unit(state, int(selected_officer_id))
    if off is None:
        return {'ok': False, 'reason': 'selected_officer_not_found', 'damage_addr': GBA_BATTLE_HAZARD_TROOP_DAMAGE_ADDR}
    before = _troops(state, off, unit)
    b14 = max(0, int(getattr(off, 'battle_runtime_b14', -1))) if int(getattr(off, 'battle_runtime_b14', -1)) >= 0 else 0
    b15 = max(0, int(getattr(off, 'battle_runtime_b15', -1))) if int(getattr(off, 'battle_runtime_b15', -1)) >= 0 else 0
    fire_term = (b14 + b15) // 7
    try:
        r100 = int(rng.rand(100))
    except Exception:
        r100 = 0
    seed = max(0, (before * (50 - fire_term)) // 100) + r100
    damage = min(before, max(0, seed))
    after = max(0, before - damage)
    _set_troops(state, off, unit, after)
    return {
        'ok': True,
        'troops_before': before,
        'troops_after': after,
        'damage': damage,
        'fire_term': fire_term,
        'runtime_b14': b14,
        'runtime_b15': b15,
        'rand100': r100,
        'damage_addr': GBA_BATTLE_HAZARD_TROOP_DAMAGE_ADDR,
    }


def gba_battle_hazard_wound_side_effect(state: Any, selected_officer_id: int) -> dict[str, Any]:
    """Rare side effect for ``0x0802F544``: 3% chance, wound level 1..4."""
    candidate = gba_battle_random_unwounded_officer_in_unit(state, int(selected_officer_id))
    if not bool(candidate.get('ok', False)):
        return {'ok': False, 'applied': False, 'reason': candidate.get('reason', 'no_candidate'), 'candidate': candidate, 'wound_addr': GBA_BATTLE_HAZARD_WOUND_ADDR}
    try:
        chance_hit = bool(rng.prob(3))
    except Exception:
        chance_hit = False
    if not chance_hit:
        return {'ok': True, 'applied': False, 'reason': 'rand100_ge_3', 'candidate': candidate, 'wound_addr': GBA_BATTLE_HAZARD_WOUND_ADDR}
    try:
        level = int(rng.rand(4)) + 1
    except Exception:
        level = 1
    wounded = _find_officer(state, int(candidate.get('officer_id', -1)))
    if wounded is not None:
        flags = int(getattr(wounded, 'runtime_flags', 0))
        try:
            wounded.runtime_flags = (flags & ~0x07) | (level & 0x07)
        except Exception:
            pass
        if hasattr(wounded, 'hp'):
            try:
                wounded.hp = max(0, int(getattr(wounded, 'hp', 100)) - level * 7)
            except Exception:
                pass
    return {
        'ok': True,
        'applied': True,
        'officer_id': int(candidate.get('officer_id', -1)),
        'name': str(candidate.get('name', '')),
        'wound_level': level,
        'wound_hp_damage': level * 7,
        'candidate': candidate,
        'wound_addr': GBA_BATTLE_HAZARD_WOUND_ADDR,
    }


def gba_battle_apply_engineering_hazard(
    state: Any,
    selected_officer_id: int,
    *,
    x: int | None = None,
    y: int | None = None,
    force_trigger: bool = False,
) -> dict[str, Any]:
    """Apply the exact modeled subset of ``0x0802F690``.

    A native marker gate must normally be present at ``(x, y)``.  Passing
    ``force_trigger=True`` is useful for smoke tests and CLI diagnostics.
    """
    selected = _find_officer(state, int(selected_officer_id))
    unit = _find_battle_unit(state, int(selected_officer_id))
    if selected is None:
        rec = GbaBattleHazardRecord(False, False, int(selected_officer_id), '', -1, -1, -1, 0, 0, 0, 0, 0, blocked_reason='selected_officer_not_found').as_dict()
        return rec
    sx, sy = _unit_xy(state, selected, unit)
    hx, hy = (sx if x is None else int(x)), (sy if y is None else int(y))
    side = _battle_side(state, selected, unit)
    battle = _battle(state)
    markers = _hazard_cells_from_battle(battle)
    has_marker = (hx, hy) in markers
    if not force_trigger and not has_marker:
        rec = GbaBattleHazardRecord(False, False, int(selected_officer_id), str(getattr(selected, 'name', selected_officer_id)), hx, hy, side, _troops(state, selected, unit), _troops(state, selected, unit), 0, 0, 0, blocked_reason='no_family0_hazard_marker_at_cell').as_dict()
        return rec
    damage = gba_battle_hazard_troop_damage_core(state, int(selected_officer_id))
    wound = gba_battle_hazard_wound_side_effect(state, int(selected_officer_id))
    if has_marker and battle is not None:
        try:
            remaining = sorted(markers - {(hx, hy)})
            battle.engineering_hazard_cells = tuple(remaining)
        except Exception:
            pass
    rec = GbaBattleHazardRecord(
        ok=True,
        triggered=True,
        selected_officer_id=int(selected_officer_id),
        selected_name=str(getattr(selected, 'name', selected_officer_id)),
        x=hx,
        y=hy,
        side=side,
        troops_before=int(damage.get('troops_before', 0)),
        troops_after=int(damage.get('troops_after', 0)),
        damage=int(damage.get('damage', 0)),
        fire_term=int(damage.get('fire_term', 0)),
        rand100=int(damage.get('rand100', 0)),
        wound_applied=bool(wound.get('applied', False)),
        wounded_officer_id=int(wound.get('officer_id', -1)),
        wounded_officer_name=str(wound.get('name', '')),
        wound_level=int(wound.get('wound_level', 0) or 0),
        wound_hp_damage=int(wound.get('wound_hp_damage', 0) or 0),
        cleared_marker=bool(has_marker),
    ).as_dict()
    _store_history(battle, 'last_battle_contact', 'battle_contact_history', rec)
    _store_history(state, 'gba_last_battle_contact', 'battle_contact_history', rec)
    return rec


def gba_battle_post_step_contact_shell(
    state: Any,
    selected_officer_id: int,
    *,
    decision_0803090c: Mapping[str, Any] | Any | None = None,
    force_hazard: bool = False,
) -> dict[str, Any]:
    """Resolve ``0x0802F754`` and the final optional-attack tail in ``0x0803090C``.

    The confirmation is an explicit lower input.  It is requested only after
    the native candidate/readiness/siege gates pass; absence at that point is a
    hard error and never means accept or reject implicitly.
    """
    selected = _find_officer(state, int(selected_officer_id))
    unit = _find_battle_unit(state, int(selected_officer_id))
    if selected is None:
        return GbaBattleContactRecord(False, int(selected_officer_id), '', -1, -1, -1, blocked_reason='selected_officer_not_found').as_dict()
    x, y = _unit_xy(state, selected, unit)
    side = _battle_side(state, selected, unit)
    battle = _battle(state)
    markers = _hazard_cells_from_battle(battle)
    if force_hazard or ((x, y) in markers and side != 0):
        hazard = gba_battle_apply_engineering_hazard(state, int(selected_officer_id), x=x, y=y, force_trigger=force_hazard)
        record = GbaBattleContactRecord(
            ok=bool(hazard.get('ok', False)),
            selected_officer_id=int(selected_officer_id),
            selected_name=str(getattr(selected, 'name', selected_officer_id)),
            x=x,
            y=y,
            side=side,
            hazard=hazard,
            triggered_family='engineering_hazard_0x0802F690' if bool(hazard.get('triggered', False)) else '',
            blocked_reason=str(hazard.get('blocked_reason', '')),
        ).as_dict()
    else:
        listing = gba_battle_local_enemy_list(state, int(selected_officer_id))
        if int(listing.get('candidate_count', 0) or 0) > 0:
            root_id = int(getattr(selected, 'linked_root_officer_id', -1))
            unit_root_id = int(getattr(unit, 'linked_root_officer_id', -1)) if unit is not None else -1
            if root_id < 0 or unit_root_id < 0 or root_id != unit_root_id:
                raise ValueError('0x0803090C optional attack requires matching linked-root mirrors')
            root = _find_officer(state, root_id)
            if root is None:
                raise ValueError(f'0x0805B044 requires linked-root officer {root_id}')
            remaining = int(getattr(root, 'battle_runtime_b16', -1))
            if not 0 <= remaining <= 0xFF:
                raise ValueError('0x0805B044 requires materialized root readiness')
            siege = _is_siege_unit(selected, unit)
            prompt = {
                'shown': bool(remaining != 0 and not siege),
                'prompt_text_addr': GBA_BATTLE_ATTACK_CONFIRM_TEXT_ADDR,
                'confirm_addr': 0x080B0108,
                'candidate_count': int(listing.get('candidate_count', 0) or 0),
                'remaining_readiness_0805b044': int(remaining),
                'siege_predicate_0805bb6c': bool(siege),
                'move_ctx_0804d658': int(listing.get('candidate_count', 0) or 0),
                'dispatch_call_site': 0x08030EC2,
                'dispatch_return_thumb': 0x08030EC7,
            }
            if remaining == 0 or siege:
                record = GbaBattleContactRecord(
                    ok=False,
                    selected_officer_id=int(selected_officer_id),
                    selected_name=str(getattr(selected, 'name', selected_officer_id)),
                    x=x,
                    y=y,
                    side=side,
                    local_enemy_count=int(listing.get('candidate_count', 0) or 0),
                    blocked_reason=(
                        'remaining_readiness_zero_no_optional_attack'
                        if remaining == 0 else
                        'siege_unit_no_optional_attack'
                    ),
                ).as_dict()
                record['optional_attack_prompt_0803090c'] = prompt
                _store_history(battle, 'last_battle_contact', 'battle_contact_history', record)
                _store_history(state, 'gba_last_battle_contact', 'battle_contact_history', record)
                return record
            decision = decision_0803090c(prompt) if callable(decision_0803090c) else decision_0803090c
            if not isinstance(decision, Mapping):
                raise ValueError('0x0803090C optional attack requires an explicit decision mapping')
            if 'confirm_result_080b0108' not in decision:
                raise ValueError('0x0803090C decision requires confirm_result_080b0108')
            confirm_result = int(decision['confirm_result_080b0108'])
            if not 0 <= confirm_result <= 0xFFFFFFFF:
                raise ValueError('0x080B0108 confirmation result must be u32')
            prompt['confirm_result_080b0108'] = int(confirm_result)
            prompt['accepted'] = bool(confirm_result != 0)
            if confirm_result == 0:
                attack = {
                    'ok': False,
                    'applied': False,
                    'canceled': True,
                    'blocked_reason': '0x080b0108_confirmation_rejected',
                    'candidate_count': int(listing.get('candidate_count', 0) or 0),
                    'target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
                }
            else:
                chooser_steps = decision.get('chooser_steps_080bcc28')
                if chooser_steps is not None and (
                    not isinstance(chooser_steps, Sequence)
                    or isinstance(chooser_steps, (str, bytes, bytearray, memoryview))
                ):
                    raise ValueError('0x0803090C chooser_steps_080bcc28 must be a sequence')
                manual_target_id = decision.get('manual_target_id')
                attack = gba_battle_local_attack_shell(
                    state,
                    int(selected_officer_id),
                    manual_target_id=None if manual_target_id is None else int(manual_target_id),
                    chooser_steps_080bcc28=chooser_steps,
                    caller_return_thumb=0x08030EC7,
                )
            record = GbaBattleContactRecord(
                ok=True,
                selected_officer_id=int(selected_officer_id),
                selected_name=str(getattr(selected, 'name', selected_officer_id)),
                x=x,
                y=y,
                side=side,
                attack=attack,
                local_enemy_count=int(listing.get('candidate_count', 0) or 0),
                triggered_family='local_attack_0x0802F7B4' if bool(attack.get('ok', False)) else '',
                blocked_reason=str(attack.get('blocked_reason', '')),
            ).as_dict()
            record['optional_attack_prompt_0803090c'] = prompt
        else:
            record = GbaBattleContactRecord(
                ok=False,
                selected_officer_id=int(selected_officer_id),
                selected_name=str(getattr(selected, 'name', selected_officer_id)),
                x=x,
                y=y,
                side=side,
                local_enemy_count=0,
                blocked_reason=str(listing.get('reason', 'no_local_enemy_targets')),
            ).as_dict()
    _store_history(battle, 'last_battle_contact', 'battle_contact_history', record)
    _store_history(state, 'gba_last_battle_contact', 'battle_contact_history', record)
    return record


# ---------------------------------------------------------------------------
# Formatting / surfaces
# ---------------------------------------------------------------------------


def format_gba_battle_assault_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "assault", target=target)]
    _append_block_reason(lines, record)
    _append_troop_delta(lines, record, target)
    _append_troop_delta(
        lines,
        record,
        _battle_record_name(record, "actor"),
        before_key="actor_troops_before",
        after_key="actor_troops_after",
        loss_key="actor_loss",
    )
    if bool(record.get("target_defeated", False)):
        lines.append(t("battle.attack.target_defeated", target=target))
    if bool(record.get("actor_defeated", False)):
        lines.append(t("battle.attack.actor_defeated", actor=_battle_record_name(record, "actor")))
    return "\n".join(lines)


def format_gba_battle_cooperative_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "cooperative_attack", target=target)]
    _append_block_reason(lines, record)
    helpers = int(record.get("helper_count", 0) or 0)
    if helpers > 0:
        lines.append(t("battle.result.helpers", count=helpers))
    _append_troop_delta(lines, record, target)
    if bool(record.get("target_defeated", False)):
        lines.append(t("battle.attack.target_defeated", target=target))
    return "\n".join(lines)


def format_gba_battle_ranged_result(record: Mapping[str, Any]) -> str:
    family = str(record.get("family", ""))
    action_key = "catapult" if bool(record.get("catapult", False)) or family.startswith("catapult") else "ranged"
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, action_key, target=target)]
    _append_block_reason(lines, record)
    _append_troop_delta(lines, record, target)
    if bool(record.get("target_defeated", False)):
        lines.append(t("battle.attack.target_defeated", target=target))
    return "\n".join(lines)



def format_gba_battle_fire_stratagem_result(record: Mapping[str, Any]) -> str:
    lines = [_battle_action_line(record, "fire_stratagem", cell=True)]
    _append_block_reason(lines, record)
    if bool(record.get("success", False)):
        lines.append(t("battle.result.fire_set", x=record.get("target_x", "?"), y=record.get("target_y", "?")))
    elif not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


def format_gba_battle_fire_arrow_result(record: Mapping[str, Any]) -> str:
    target = _battle_record_name(record, "target")
    lines = [_battle_action_line(record, "fire_arrow", target=target)]
    _append_block_reason(lines, record)
    if bool(record.get("success", False)):
        lines.append(t("battle.result.fire_set", x=record.get("fire_x", "?"), y=record.get("fire_y", "?")))
    elif not record.get("blocked_reason"):
        lines.append(t("battle.result.no_effect"))
    return "\n".join(lines)


def format_gba_battle_attack_result(record: Mapping[str, Any]) -> str:
    actor = _battle_named_value(record.get('selected_name'))
    target = _battle_named_value(record.get('target_name'))
    if not bool(record.get('ok', False)):
        reason = _battle_attack_blocked_reason_label(str(record.get('blocked_reason', '')))
        return "\n".join((
            t("battle.attack.failed", actor=actor),
            t("battle.attack.blocked_reason", reason=reason),
        ))
    lines = [t("battle.attack.success", actor=actor, target=target)]
    if isinstance(record.get('damage'), dict) and record.get('damage'):
        lines.append(
            t(
                "battle.attack.damage",
                target=target,
                target_before=int(record.get('target_troops_before', 0) or 0),
                target_after=int(record.get('target_troops_after', 0) or 0),
                target_loss=int(record.get('target_loss', 0) or 0),
                actor=actor,
                actor_before=int(record.get('actor_troops_before', 0) or 0),
                actor_after=int(record.get('actor_troops_after', 0) or 0),
                actor_loss=int(record.get('actor_loss', 0) or 0),
            )
        )
    if bool(record.get('target_defeated', False)):
        lines.append(t("battle.attack.target_defeated", target=target))
    if bool(record.get('actor_defeated', False)):
        lines.append(t("battle.attack.actor_defeated", actor=actor))
    return "\n".join(lines)


def _battle_attack_blocked_reason_label(reason: str) -> str:
    key = str(reason or '').strip()
    mapping = {
        'no_local_enemy_targets': 'battle.attack.reason.no_local_targets',
        'manual_target_not_in_local_enemy_list': 'battle.attack.reason.target_not_available',
        'selected_strength_le_0x05DC': 'battle.attack.reason.too_weak',
        'selected_officer_not_found': 'battle.attack.reason.no_actor',
        'selected_xy_invalid': 'battle.attack.reason.invalid_position',
        'list_failed': 'battle.attack.reason.no_local_targets',
        'target_choice_failed': 'battle.attack.reason.target_not_available',
        'damage_apply_failed': 'battle.attack.reason.damage_failed',
    }
    return t(mapping.get(key, 'battle.attack.reason.damage_failed'))


def format_gba_battle_hazard_result(record: Mapping[str, Any]) -> str:
    name = _battle_named_value(record.get("selected_name", record.get("selected_officer_id", "?")))
    if bool(record.get("triggered", False)):
        lines = [t("battle.result.trap", target=name, x=record.get("x", "?"), y=record.get("y", "?"))]
    else:
        lines = [t("battle.result.trap_check", target=name, x=record.get("x", "?"), y=record.get("y", "?"))]
    _append_block_reason(lines, record)
    if "troops_before" in record or "troops_after" in record:
        lines.append(t(
            "battle.result.troops",
            target=name,
            before=int(record.get("troops_before", 0) or 0),
            after=int(record.get("troops_after", 0) or 0),
            loss=int(record.get("damage", 0) or 0),
        ))
    if bool(record.get("wound_applied", False)):
        lines.append(t(
            "battle.result.wounded",
            target=_battle_named_value(record.get("wounded_officer_name", record.get("wounded_officer_id", "?"))),
            level=int(record.get("wound_level", 0) or 0),
        ))
    return "\n".join(lines)


def format_gba_battle_contact_result(record: Mapping[str, Any]) -> str:
    if isinstance(record.get('hazard'), dict) and record.get('hazard'):
        return format_gba_battle_hazard_result(record['hazard'])
    if isinstance(record.get('attack'), dict) and record.get('attack'):
        return format_gba_battle_attack_result(record['attack'])
    lines = [t(
        "battle.result.contact",
        target=_battle_named_value(record.get("selected_name", record.get("selected_officer_id", "?"))),
        x=record.get("x", "?"),
        y=record.get("y", "?"),
    )]
    _append_block_reason(lines, record)
    return "\n".join(lines)


def gba_battle_contact_runtime_surface(state: Any | None = None) -> dict[str, Any]:
    battle = _battle(state) if state is not None else None
    last_contact = getattr(battle, 'last_battle_contact', {}) if battle is not None else getattr(state, 'gba_last_battle_contact', {}) if state is not None else {}
    last_attack = getattr(battle, 'last_battle_attack', {}) if battle is not None else getattr(state, 'gba_last_battle_attack', {}) if state is not None else {}
    last_fire_clear = getattr(battle, 'last_fire_clear', {}) if battle is not None else getattr(state, 'gba_last_battle_fire_clear', {}) if state is not None else {}
    last_gate_repair = getattr(battle, 'last_gate_repair', {}) if battle is not None else getattr(state, 'gba_last_battle_gate_repair', {}) if state is not None else {}
    return {
        'post_step_contact_addr': GBA_BATTLE_POST_STEP_CONTACT_ADDR,
        'engineering_hazard_apply_addr': GBA_BATTLE_ENGINEERING_HAZARD_APPLY_ADDR,
        'hazard_troop_damage_addr': GBA_BATTLE_HAZARD_TROOP_DAMAGE_ADDR,
        'hazard_wound_addr': GBA_BATTLE_HAZARD_WOUND_ADDR,
        'random_unwounded_officer_addr': GBA_BATTLE_RANDOM_UNWOUNDED_OFFICER_ADDR,
        'local_enemy_list_addr': GBA_BATTLE_LOCAL_ENEMY_LIST_ADDR,
        'local_move_ctx_addr': GBA_BATTLE_LOCAL_MOVE_CTX_ADDR,
        'local_target_chooser_addr': GBA_BATTLE_LOCAL_TARGET_CHOOSER_ADDR,
        'attack_apply_addr': GBA_BATTLE_ATTACK_APPLY_ADDR,
        'cooperative_apply_addr': GBA_BATTLE_COOP_APPLY_ADDR,
        'cooperative_helper_damage_addr': GBA_BATTLE_COOP_HELPER_DAMAGE_ADDR,
        'cooperative_helper_list_addr': GBA_BATTLE_COOP_HELPER_LIST_ADDR,
        'cooperative_staging_presenter_addr': GBA_BATTLE_COOP_STAGING_PRESENTER_ADDR,
        'cooperative_leadership_threshold': GBA_BATTLE_COOP_AVAILABILITY_LEAD_THRESHOLD,
        'assault_wrapper_addr': GBA_BATTLE_ASSAULT_WRAPPER_ADDR,
        'assault_apply_addr': GBA_BATTLE_ASSAULT_APPLY_ADDR,
        'assault_availability_addr': GBA_BATTLE_ASSAULT_AVAILABILITY_ADDR,
        'assault_wound_side_chooser_addr': GBA_BATTLE_ASSAULT_WOUND_SIDE_CHOOSER_ADDR,
        'assault_wound_apply_addr': GBA_BATTLE_ASSAULT_WOUND_APPLY_ADDR,
        'assault_followup_chance_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_CHANCE_ADDR,
        'assault_followup_placement_addr': GBA_BATTLE_ASSAULT_FOLLOWUP_PLACEMENT_ADDR,
        'fire_arrow_apply_addr': GBA_BATTLE_FIRE_ARROW_APPLY_ADDR,
        'fire_arrow_success_tail_addr': GBA_BATTLE_FIRE_ARROW_SUCCESS_TAIL_ADDR,
        'fire_arrow_set_fire_tail_addr': GBA_BATTLE_FIRE_ARROW_SET_FIRE_TAIL_ADDR,
        'fire_bit_setter_addr': GBA_BATTLE_FIRE_BIT_SETTER_ADDR,
        'fire_arrow_capability_getter_addr': GBA_BATTLE_FIRE_ARROW_CAPABILITY_GETTER_ADDR,
        'top_command_descriptor_table_addr': GBA_BATTLE_TOP_COMMAND_DESCRIPTOR_TABLE_ADDR,
        'top_command_ptr_table_addr': GBA_BATTLE_TOP_COMMAND_PTR_TABLE_ADDR,
        'fire_clear_wrapper_addr': GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
        'fire_clear_apply_addr': GBA_BATTLE_FIRE_CLEAR_APPLY_ADDR,
        'fire_clear_random_gate_addr': GBA_BATTLE_FIRE_CLEAR_RANDOM_GATE_ADDR,
        'fire_clear_refresh_addr': GBA_BATTLE_FIRE_CLEAR_REFRESH_ADDR,
        'gate_repair_wrapper_addr': GBA_BATTLE_GATE_REPAIR_WRAPPER_ADDR,
        'gate_repair_predicate_addr': GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR,
        'gate_repair_success_begin_addr': GBA_BATTLE_GATE_REPAIR_SUCCESS_BEGIN_ADDR,
        'gate_state_getter_addr': GBA_BATTLE_GATE_STATE_GETTER_ADDR,
        'gate_state_add_addr': GBA_BATTLE_GATE_STATE_ADD_ADDR,
        'gate_state_cap_table_addr': GBA_BATTLE_GATE_STATE_CAP_TABLE_ADDR,
        'repair_capability_collector_addr': GBA_BATTLE_REPAIR_CAPABILITY_COLLECTOR_ADDR,
        'repair_capability_bit': GBA_BATTLE_REPAIR_CAPABILITY_BIT,
        'taunt_dispatch_addr': GBA_BATTLE_TAUNT_DISPATCH_ADDR,
        'taunt_handler_addr': GBA_BATTLE_TAUNT_HANDLER_ADDR,
        'taunt_target_list_addr': GBA_BATTLE_TAUNT_TARGET_LIST_ADDR,
        'taunt_target_list_builder_addr': GBA_BATTLE_TAUNT_TARGET_LIST_BUILDER_ADDR,
        'taunt_target_side_gate_addr': GBA_BATTLE_TAUNT_TARGET_SIDE_GATE_ADDR,
        'taunt_apply_wrapper_addr': GBA_BATTLE_TAUNT_APPLY_WRAPPER_ADDR,
        'taunt_apply_addr': GBA_BATTLE_TAUNT_APPLY_ADDR,
        'taunt_capability_collector_addr': GBA_BATTLE_TAUNT_CAPABILITY_COLLECTOR_ADDR,
        'taunt_capability_bit': GBA_BATTLE_TAUNT_CAPABILITY_BIT,
        'taunt_auto_picker_addr': GBA_BATTLE_TAUNT_AUTO_PICKER_ADDR,
        'taunt_auto_score_callback_addr': GBA_BATTLE_TAUNT_AUTO_SCORE_CALLBACK_ADDR,
        'taunt_morale_down_msg_ptr': GBA_BATTLE_TAUNT_MORALE_DOWN_MSG_PTR,
        'taunt_reverse_morale_up_msg_ptr': GBA_BATTLE_TAUNT_REVERSE_MORALE_UP_MSG_PTR,
        'false_report_handler_addr': GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR,
        'false_report_target_gate_addr': GBA_BATTLE_FALSE_REPORT_TARGET_GATE_ADDR,
        'false_report_apply_addr': GBA_BATTLE_FALSE_REPORT_APPLY_ADDR,
        'false_report_capability_gate_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_GATE_ADDR,
        'false_report_capability_collector_addr': GBA_BATTLE_FALSE_REPORT_CAPABILITY_COLLECTOR_ADDR,
        'false_report_capability_bit': GBA_BATTLE_FALSE_REPORT_CAPABILITY_BIT,
        'false_report_branch_a_addr': GBA_BATTLE_FALSE_REPORT_BRANCH_A_ADDR,
        'false_report_branch_b_addr': GBA_BATTLE_FALSE_REPORT_BRANCH_B_ADDR,
        'friendly_fire_handler_addr': GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR,
        'friendly_fire_show_overlay_addr': GBA_BATTLE_FRIENDLY_FIRE_SHOW_OVERLAY_ADDR,
        'friendly_fire_hide_overlay_addr': GBA_BATTLE_FRIENDLY_FIRE_HIDE_OVERLAY_ADDR,
        'friendly_fire_target_gate_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_GATE_ADDR,
        'friendly_fire_target_precheck_addr': GBA_BATTLE_FRIENDLY_FIRE_TARGET_PRECHECK_ADDR,
        'friendly_fire_chance_core_addr': GBA_BATTLE_FRIENDLY_FIRE_CHANCE_CORE_ADDR,
        'friendly_fire_apply_addr': GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR,
        'friendly_fire_propagated_list_addr': GBA_BATTLE_FRIENDLY_FIRE_PROPAGATED_LIST_ADDR,
        'friendly_fire_capability_collector_addr': GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_COLLECTOR_ADDR,
        'friendly_fire_capability_bit': GBA_BATTLE_FRIENDLY_FIRE_CAPABILITY_BIT,
        'confusion_handler_addr': GBA_BATTLE_CONFUSION_HANDLER_ADDR,
        'confusion_target_gate_addr': GBA_BATTLE_CONFUSION_TARGET_GATE_ADDR,
        'confusion_chance_core_addr': GBA_BATTLE_CONFUSION_CHANCE_CORE_ADDR,
        'confusion_apply_addr': GBA_BATTLE_CONFUSION_APPLY_ADDR,
        'confusion_status_setter_addr': GBA_BATTLE_CONFUSION_STATUS_SETTER_ADDR,
        'confusion_capability_collector_addr': GBA_BATTLE_CONFUSION_CAPABILITY_COLLECTOR_ADDR,
        'confusion_capability_bit': GBA_BATTLE_CONFUSION_CAPABILITY_BIT,
        'chain_handler_addr': GBA_BATTLE_CHAIN_HANDLER_ADDR,
        'chain_apply_addr': GBA_BATTLE_CHAIN_APPLY_ADDR,
        'chain_target_gate_addr': GBA_BATTLE_CHAIN_TARGET_GATE_ADDR,
        'chain_chance_core_addr': GBA_BATTLE_CHAIN_CHANCE_CORE_ADDR,
        'chain_success_apply_addr': GBA_BATTLE_CHAIN_SUCCESS_APPLY_ADDR,
        'chain_capability_collector_addr': GBA_BATTLE_CHAIN_CAPABILITY_COLLECTOR_ADDR,
        'chain_capability_bit': GBA_BATTLE_CHAIN_CAPABILITY_BIT,
        'chain_root_status_setter_addr': GBA_BATTLE_CHAIN_ROOT_STATUS_SETTER_ADDR,
        'chain_propagated_status_setter_addr': GBA_BATTLE_CHAIN_PROPAGATED_STATUS_SETTER_ADDR,
        'status_decay_runner_addr': GBA_BATTLE_STATUS_DECAY_RUNNER_ADDR,
        'status_recovery_chance_addr': GBA_BATTLE_STATUS_RECOVERY_CHANCE_ADDR,
        'confusion_decay_addr': GBA_BATTLE_CONFUSION_DECAY_ADDR,
        'chain_decay_addr': GBA_BATTLE_CHAIN_DECAY_ADDR,
        'chain_propagated_maintenance_addr': GBA_BATTLE_CHAIN_PROPAGATED_MAINTENANCE_ADDR,
        'fire_stratagem_handler_addr': GBA_BATTLE_FIRE_STRATAGEM_HANDLER_ADDR,
        'fire_stratagem_availability_addr': GBA_BATTLE_FIRE_STRATAGEM_AVAILABILITY_ADDR,
        'fire_stratagem_click_predicate_addr': GBA_BATTLE_FIRE_STRATAGEM_CLICK_PREDICATE_ADDR,
        'fire_stratagem_chance_core_addr': GBA_BATTLE_FIRE_STRATAGEM_CHANCE_CORE_ADDR,
        'fire_stratagem_apply_addr': GBA_BATTLE_FIRE_STRATAGEM_APPLY_ADDR,
        'fire_stratagem_dir_scratch_addr': GBA_BATTLE_FIRE_STRATAGEM_DIR_SCRATCH_ADDR,
        'fire_stratagem_fire_base_table_addr': GBA_BATTLE_FIRE_STRATAGEM_FIRE_BASE_TABLE_ADDR,
        'rockfall_prompt_wrapper_addr': GBA_BATTLE_ROCKFALL_PROMPT_WRAPPER_ADDR,
        'rockfall_prompt_marker_builder_addr': GBA_BATTLE_ROCKFALL_PROMPT_MARKER_BUILDER_ADDR,
        'rockfall_availability_helper_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_HELPER_ADDR,
        'rockfall_availability_builder_addr': GBA_BATTLE_ROCKFALL_AVAILABILITY_BUILDER_ADDR,
        'rockfall_branch2_dir_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH2_DIR_BUILDER_ADDR,
        'rockfall_branch1_dir_builder_addr': GBA_BATTLE_ROCKFALL_BRANCH1_DIR_BUILDER_ADDR,
        'rockfall_dir_test_addr': GBA_BATTLE_ROCKFALL_DIR_TEST_ADDR,
        'rockfall_dir_scratch_addr': GBA_BATTLE_ROCKFALL_DIR_SCRATCH_ADDR,
        'rockfall_relation_dir_addr': GBA_BATTLE_ROCKFALL_RELATION_DIR_ADDR,
        'rockfall_apply_dispatcher_addr': GBA_BATTLE_ROCKFALL_APPLY_DISPATCHER_ADDR,
        'rockfall_preapply_member_penalty_addr': GBA_BATTLE_ROCKFALL_PREAPPLY_MEMBER_PENALTY_ADDR,
        'rockfall_branch1_wrapper_addr': GBA_BATTLE_ROCKFALL_BRANCH1_WRAPPER_ADDR,
        'rockfall_adjacent_chain_apply_addr': GBA_BATTLE_ROCKFALL_ADJACENT_CHAIN_APPLY_ADDR,
        'rockfall_branch2_wrapper_addr': GBA_BATTLE_ROCKFALL_BRANCH2_WRAPPER_ADDR,
        'rockfall_continuation_apply_addr': GBA_BATTLE_ROCKFALL_CONTINUATION_APPLY_ADDR,
        'rockfall_downhill_dir_builder_addr': GBA_BATTLE_ROCKFALL_DOWNHILL_DIR_BUILDER_ADDR,
        'rockfall_displacement_addr': GBA_BATTLE_ROCKFALL_TARGET_DISPLACEMENT_ADDR,
        'rockfall_same_side_wound_addr': GBA_BATTLE_ROCKFALL_SAME_SIDE_WOUND_ADDR,
        'stratagem_menu_runner_addr': GBA_BATTLE_STRATAGEM_MENU_RUNNER_ADDR,
        'stratagem_availability_table_builder_addr': GBA_BATTLE_STRATAGEM_AVAILABILITY_TABLE_BUILDER_ADDR,
        'stratagem_command_id_table_addr': GBA_BATTLE_STRATAGEM_COMMAND_ID_TABLE_ADDR,
        'stratagem_handler_table_addr': GBA_BATTLE_STRATAGEM_HANDLER_TABLE_ADDR,
        'duel_handler_addr': GBA_BATTLE_DUEL_HANDLER_ADDR,
        'duel_direct_apply_addr': GBA_BATTLE_DUEL_DIRECT_APPLY_ADDR,
        'duel_availability_addr': GBA_BATTLE_DUEL_AVAILABILITY_ADDR,
        'duel_challenge_wrapper_addr': GBA_BATTLE_DUEL_CHALLENGE_WRAPPER_ADDR,
        'duel_prompt_table_addr': GBA_BATTLE_DUEL_PROMPT_TABLE_ADDR,
        'duel_challenge_text_addr': GBA_BATTLE_DUEL_CHALLENGE_TEXT_ADDR,
        'duel_target_root_picker_addr': GBA_BATTLE_DUEL_TARGET_ROOT_PICKER_ADDR,
        'duel_target_scorer_addr': GBA_BATTLE_DUEL_TARGET_SCORER_ADDR,
        'duel_score_helper_addr': GBA_BATTLE_DUEL_SCORE_HELPER_ADDR,
        'duel_auto_consume_wrapper_addr': GBA_BATTLE_DUEL_AUTO_CONSUME_WRAPPER_ADDR,
        'duel_resolver_addr': GBA_BATTLE_DUEL_RESOLVER_ADDR,
        'duel_resolver_init_addr': GBA_BATTLE_DUEL_RESOLVER_INIT_ADDR,
        'duel_result_tail_addr': GBA_BATTLE_DUEL_RESULT_TAIL_ADDR,
        'duel_wait_apply_addr': GBA_BATTLE_DUEL_WAIT_APPLY_ADDR,
        'duel_status_apply_addr': GBA_BATTLE_DUEL_STATUS_APPLY_ADDR,
        'duel_cost_add_addr': GBA_BATTLE_DUEL_COST_ADD_ADDR,
        'duel_native_cost_delta': GBA_BATTLE_DUEL_NATIVE_COST_DELTA,
        'duel_resolver_modeled': True,
        'duel_score_helper_exact': True,
        'duel_private_struct_modeled': True,
        'duel_auto_filters_exact': True,
        'duel_private_struct_size': GBA_BATTLE_DUEL_PRIVATE_STRUCT_SIZE,
        'ranged_apply_addr': GBA_BATTLE_RANGED_APPLY_ADDR,
        'ranged_damage_core_addr': GBA_BATTLE_RANGED_DAMAGE_CORE_ADDR,
        'ranged_score_core_addr': GBA_BATTLE_RANGED_SCORE_CORE_ADDR,
        'ranged_availability_addr': GBA_BATTLE_RANGED_AVAILABILITY_ADDR,
        'catapult_apply_addr': GBA_BATTLE_CATAPULT_APPLY_ADDR,
        'catapult_damage_core_addr': GBA_BATTLE_CATAPULT_DAMAGE_CORE_ADDR,
        'catapult_availability_addr': GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR,
        'enemy_menu_builder_addr': GBA_BATTLE_ENEMY_MENU_BUILDER_ADDR,
        'contact_distance_addr': GBA_BATTLE_CONTACT_DISTANCE_ADDR,
        'combat_power_core_addr': GBA_BATTLE_COMBAT_POWER_CORE_ADDR,
        'cell_position_base_addr': GBA_BATTLE_CELL_POSITION_BASE_ADDR,
        'matchup_modifier_addr': GBA_BATTLE_MATCHUP_MODIFIER_ADDR,
        'position_adjusted_power_addr': GBA_BATTLE_POSITION_ADJUSTED_POWER_ADDR,
        'damage_random_block_addr': GBA_BATTLE_DAMAGE_RANDOM_BLOCK_ADDR,
        'mutual_damage_resolver_addr': GBA_BATTLE_MUTUAL_DAMAGE_RESOLVER_ADDR,
        'runtime_b12_subtract_addr': GBA_BATTLE_RUNTIME_B12_SUBTRACT_ADDR,
        'cost_byte_add_addr': GBA_BATTLE_COST_BYTE_ADD_ADDR,
        'attack_confirm_text_addr': GBA_BATTLE_ATTACK_CONFIRM_TEXT_ADDR,
        'target_prompt_text_addr': GBA_BATTLE_TARGET_PROMPT_TEXT_ADDR,
        'strength_threshold': GBA_BATTLE_LOCAL_ATTACK_STRENGTH_THRESHOLD,
        'normal_attack_group_source_modeled': True,
        'normal_attack_presenter_modeled': True,
        'native_attack_animation_presenter_pending': False,
        'native_defeat_apply_presenter_pending': False,
        'hazard_hidden_marker_family_gate_modeled': True,
        'native_hidden_marker_family_gate_pending': False,
        'native_other_side_message_target_pending': False,
        'ranged_after_hit_tail_modeled': True,
        'native_ranged_after_hit_tail_pending': False,
        'cooperative_command_prompt_modeled': True,
        'native_cooperative_command_prompt_pending': False,
        'taunt_morale_delta_tail_modeled': True,
        'native_taunt_morale_delta_tail_pending': False,
        'assault_repeat_followup_wound_modeled': True,
        'fire_arrow_adjacent_selector_modeled': True,
        'fire_stratagem_selector_spread_origin_modeled': True,
        'rockfall_full_gate_branch2_presenter_modeled': True,
        'friendly_fire_overlay_propagation_wound_modeled': True,
        'confusion_chain_overlay_round_messages_modeled': True,
        'false_report_apply_branches_modeled': True,
        'gate_repair_coordinate_overlay_presenter_modeled': True,
        'battle_contact_surfaces_modeled': True,
        'last_contact': dict(last_contact) if isinstance(last_contact, dict) else {},
        'last_attack': dict(last_attack) if isinstance(last_attack, dict) else {},
        'last_fire_clear': dict(last_fire_clear) if isinstance(last_fire_clear, dict) else {},
        'last_gate_repair': dict(last_gate_repair) if isinstance(last_gate_repair, dict) else {},
    }


__all__ = [name for name in globals() if name.startswith('GBA_BATTLE_') or name.startswith('GbaBattle') or name.startswith('gba_battle_') or name.startswith('format_gba_battle_')]
