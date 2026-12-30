"""The state of the game: the work memory of the ROM, and names for the places in it.

``GameState.memory`` is the external work RAM ``0x02000000..0x0203FFFF``. Every value of the game is there and
nowhere else. An ``Officer``, a ``City`` or a ``Force`` holds nothing of its own: its attributes read and write the
bytes of its records. Each table below names one kind of record with the address, the offset and the width of its
fields; ``dev/docs/ARCHITECTURE.md`` shows the same tables. What the program itself has to remember between a question to
the player and his answer is listed by name in ``PROGRESS``; a name that no table lists cannot be stored.
"""

from __future__ import annotations

from typing import Any, Iterator, Optional

from . import csv_game_data, expansion_data, rom_tables
from .localization import get_language
from .profile_runtime import decode_gba_cp932_text

EWRAM = 0x02000000
EWRAM_SIZE = 0x40000

# Bit 0x40 of ``0x02013500``: the merchants do not change their prices in the first month of a new game.
GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH = 0x0040

OFFICER_COUNT = 400
CITY_COUNT = 43
FORCE_COUNT = 25
RULER_FORCE_COUNT = 21  # the records 21..24 are the four tribes

OFFICERS_A_02013A88, OFFICER_A_SIZE = 0x02013A88, 0x14
OFFICERS_B_020159C8, OFFICER_B_SIZE = 0x020159C8, 0x1C
CITIES_02018588, CITY_SIZE = 0x02018588, 0x5C
FORCES_020194FC, FORCE_SIZE = 0x020194FC, 0x38
CUSTOM_PROFILES_02019A74, PROFILE_SIZE, CUSTOM_PROFILE_COUNT = 0x02019A74, 0x24, 108
PROFILES_082095C0, FIRST_CUSTOM_PROFILE, LAST_PROFILE = 0x082095C0, 0x1CE, 0x23A
# The expansion has more people: 0x400 and more are those of 水滸傳. With the bit 0x800 the bytes +0x18 to +0x23 of a profile stand in a
# table of the memory, a row for each officer: the player changed somebody who has no profile of his own there. The cartridge keeps
# nothing but pictures at that place.
WATER_MARGIN_PROFILES, CHANGED_PROFILE = 0x400, 0x800
CHANGED_PROFILES_02030000, CHANGED_PROFILE_FROM, CHANGED_PROFILE_SIZE = 0x02030000, 0x18, 0x0C
# The saved game of the expansion has that table where the buffer of the cartridge has nothing any more: offset, address, size.
CHANGED_PEOPLE = (0x8A14, CHANGED_PROFILES_02030000, OFFICER_COUNT * CHANGED_PROFILE_SIZE)
STATIC_CITIES_0821C724, STATIC_CITY_SIZE = 0x0821C724, 0x20
CITY_WORK_SIZE = 0x64  # 0x0200F3EC, and one for each city from 0x0201A9A4

# ---- fields of a record: (attribute, offset, width in bytes, the value that reads as -1) ----
OFFICER_A_FIELDS = (
    ('gba_runtime_a_next_officer_id', 0x00, 2, 0xFFFF),
    ('item_bits_04', 0x04, 4, None),
    ('loyalty', 0x08, 1, None),
    ('city_id', 0x09, 1, 0xFF),
    ('force_id', 0x0A, 1, 0xFF),
    ('gba_runtime_a_capability_flags', 0x0C, 4, None),
    ('item_flags', 0x10, 2, None),
    ('gba_profile_index', 0x12, 2, 0xFFFF),
)
OFFICER_B_FIELDS = (
    ('status_b03', 0x03, 1, None),
    ('assigned_area_id', 0x05, 1, 0xFF),
    ('battle_side_cost_byte', 0x07, 1, None),
    ('runtime_flags', 0x08, 2, None),
    ('battle_runtime_x', 0x0A, 1, None),
    ('battle_runtime_y', 0x0B, 1, None),
    ('battle_runtime_mode_next_officer_id', 0x0C, 2, 0xFFFF),
    ('linked_next_officer_id', 0x0E, 2, 0xFFFF),
    ('battle_runtime_b12', 0x12, 2, 0xFFFF),
    ('battle_runtime_b14', 0x14, 1, None),
    ('battle_runtime_b15', 0x15, 1, None),
    ('battle_runtime_b16', 0x16, 1, None),
    ('battle_runtime_b17', 0x17, 1, None),
    ('battle_runtime_b18', 0x18, 1, None),
    ('battle_runtime_flags1a', 0x1A, 2, None),
)
CITY_FIELDS = (
    ('next_owned_city_id', 0x00, 1, 0xFF),
    ('head_owned_officer_id', 0x02, 2, 0xFFFF),
    ('head_slot5_ff_officer_id', 0x04, 2, 0xFFFF),
    ('head_slot6_ff_officer_id', 0x06, 2, 0xFFFF),
    ('head_captive_officer_id', 0x08, 2, 0xFFFF),
    ('frontier_tribe_slot_link_id', 0x0A, 2, 0xFFFF),
    ('city_military_advisor_cache_id', 0x0C, 2, 0xFFFF),
    ('city_civil_officer_cache_id', 0x0E, 2, 0xFFFF),
    ('population', 0x10, 2, None),
    ('gold', 0x12, 2, None),
    ('food', 0x14, 2, None),
    ('draft_pool', 0x16, 2, None),
    ('force_id', 0x18, 1, 0xFF),
    ('development', 0x19, 1, None),
    ('flood_control', 0x1A, 1, None),
    ('commerce', 0x1B, 1, None),
    ('tech', 0x1C, 1, None),
    ('loyalty_people', 0x1E, 1, None),
    ('toboku', 0x1F, 1, None),
    ('sanzoku', 0x20, 1, None),
    ('crossbows', 0x22, 2, None),
    ('strong_crossbows', 0x24, 2, None),
    ('horses', 0x26, 2, None),
    ('auto_crossbows', 0x28, 2, None),
    ('catapults', 0x2A, 1, None),
    ('battering_rams', 0x2B, 1, None),
    ('rice_sell_rate', 0x2C, 1, None),
    ('manufacture_count', 0x4A, 2, None),
    ('merchant_bits', 0x56, 2, None),
    ('runtime_flags_58', 0x58, 2, None),
)
FORCE_FIELDS = (
    ('head_officer_id', 0x00, 2, 0xFFFF),
    ('head_city_id', 0x02, 1, 0xFF),
    ('com_alliance_target_force_slot', 0x08, 1, 0xFF),
    ('com_attack_target_force_slot', 0x09, 1, 0xFF),
    ('force_composite_summary', 0x0C, 2, None),
    ('target_force_slot', 0x23, 1, 0xFF),
    ('target_city_id', 0x24, 1, 0xFF),
    ('wandering_pending_city_id', 0x2A, 1, 0xFF),
)

# ---- blocks and words of the memory: (attribute, address, kind) ----
# A number is a block of so many bytes, ('front', n) a list in n bytes that is written from its front while the rest
# stays as it was, ('halves', n) are n halfwords, 'u8', 'u16' and 'u32' one value.
WORK_FIELDS = (
    ('gba_save_work_02000850_raw', 0x02000850, 0xB000),
    ('gba_save_work_0200b850_raw', 0x0200B850, 0x2000),
    ('gba_centered_name_buffer_0200df38', 0x0200DF38, 9),
    ('gba_score_work_0200df44_raw', 0x0200DF44, 0x324),
    ('gba_city_report_shared_gate_counter_0200e268', 0x0200E268, 'u16'),
    ('gba_byte_0200e26c', 0x0200E26C, 'u8'),
    ('gba_half_0200e26e', 0x0200E26E, 'u16'),
    ('gba_half_0200e270', 0x0200E270, 'u16'),
    ('gba_half_0200e272', 0x0200E272, 'u16'),
    ('gba_half_0200e274', 0x0200E274, 'u16'),
    ('gba_half_0200e276', 0x0200E276, 'u16'),
    ('gba_present_shared_record_table_0200e278_raw', 0x0200E278, 0x60),
    ('gba_city_policy_work_0200e2d8_raw', 0x0200E2D8, 0x5B6),
    ('gba_city_report_value_work_0200e890_raw', 0x0200E890, 0x204),
    ('gba_diplomacy_scratch_0200ea94_raw', 0x0200EA94, 0x29),
    ('gba_menu_packet_0200eac0_raw', 0x0200EAC0, 0x14),
    ('gba_word_0200ead4', 0x0200EAD4, 'u32'),
    ('gba_half_0200eb08', 0x0200EB08, 'u16'),
    ('gba_half_0200eb10', 0x0200EB10, 'u16'),
    ('gba_half_0200eb12', 0x0200EB12, 'u16'),
    ('gba_busy_marks_0200eb7c_raw', 0x0200EB7C, 4),
    ('gba_current_city_work_raw', 0x0200F3EC, 0x64),
    ('gba_current_battle_work_raw', 0x0200F450, 0x1F8),
    ('gba_terrain_low_0200f648', 0x0200F648, 0xDC),
    ('gba_work_0200f724_raw', 0x0200F724, 7),
    ('gba_city_summary_cache_0200f72c_raw', 0x0200F72C, 0x158),
    ('gba_terrain_high_0200f884', 0x0200F884, 0xDC),
    ('gba_terrain_raw_0200f960', 0x0200F960, 0xDC),
    ('battle_action_gate_0200fd20', 0x0200FD20, 'u16'),
    ('gba_half_0200fd28', 0x0200FD28, 'u16'),
    ('gba_half_0200fd60', 0x0200FD60, 'u16'),
    ('gba_policy_struct_0200fde0_raw', 0x0200FDE0, 0x1C),
    ('gba_policy_buffer_0200fe00_raw', 0x0200FE00, 0x8C),
    ('gba_force_summary_table_0200fe8c_raw', 0x0200FE8C, 0x190),
    ('gba_half_020101b0', 0x020101B0, 'u16'),
    ('gba_half_020101b4', 0x020101B4, 'u16'),
    ('gba_strategic_com_current_city_byte_020101b8', 0x020101B8, 'u8'),
    ('gba_half_0201059a', 0x0201059A, 'u16'),
    ('gba_text_work_0201059c_raw', 0x0201059C, 0x100),
    ('gba_strategic_com_current_force_byte_0201069c', 0x0201069C, 'u8'),
    ('gba_global_0201069e', 0x0201069E, 'u16'),
    ('gba_byte_020106a0', 0x020106A0, 'u8'),
    ('gba_half_020106a2', 0x020106A2, 'u16'),
    ('gba_word_020106a4', 0x020106A4, 'u32'),
    ('gba_candidate_list_020106a8_raw', 0x020106A8, 0x322),
    ('gba_sortie_target_list_020109ca_raw', 0x020109CA, 0x2C),
    ('gba_selection_buffer_020109f6_raw', 0x020109F6, ('front', 0x1A)),
    ('gba_marker_buffer_02010a10', 0x02010A10, 0x191),
    ('gba_half_02010bce', 0x02010BCE, 'u16'),
    ('gba_half_02010bd0', 0x02010BD0, 'u16'),
    ('gba_scene_word_02010bd2', 0x02010BD2, 'u16'),
    ('gba_scene_word_02010bd4', 0x02010BD4, 'u16'),
    ('gba_half_02010bd6', 0x02010BD6, 'u16'),
    ('gba_force_contact_matrix_02010bd8_raw', 0x02010BD8, 0x1B9),
    ('gba_profile_tile_load_control_02010da4', 0x02010DA4, 'u16'),
    ('gba_strategic_com_ui_flag_02010daa', 0x02010DAA, 'u16'),
    ('gba_strategic_com_coord_x_020110fa', 0x020110FA, 'u16'),
    ('gba_strategic_com_coord_y_020110fc', 0x020110FC, 'u16'),
    ('gba_rng_seed_word_020111bc', 0x020111BC, 'u32'),
    ('gba_half_02011248', 0x02011248, 'u16'),
    ('gba_format_arg_block_02013370_raw', 0x02013370, 0x14),
    ('gba_format_city_block_02013384_raw', 0x02013384, 4),
    ('gba_city_policy_city_020133a8', 0x020133A8, 'u8'),
    ('gba_city_policy_gold_020133aa', 0x020133AA, 'u16'),
    ('gba_city_policy_officers_020133b0', 0x020133B0, ('halves', 8)),
    ('gba_city_policy_invest_020133c0', 0x020133C0, ('halves', 4)),
    ('gba_policy_descriptor_020133f4', 0x020133F4, 'u32'),
    ('gba_text_packet_raw_020133fc', 0x020133FC, 4),
    ('gba_scenario_header_raw', 0x0201345C, 0xA4),
    ('gba_half_table_02013468_raw', 0x02013468, ('front', 0x80)),
    ('gba_global_02013500_raw', 0x02013500, 0x588),
    ('runtime_flags_02013500', 0x02013500, 'u32'),
    ('gba_half_02013a80', 0x02013A80, 'u16'),
    ('gba_officer_runtime_a_table_raw', 0x02013A88, OFFICER_COUNT * OFFICER_A_SIZE),
    ('gba_officer_runtime_b_table_raw', 0x020159C8, OFFICER_COUNT * OFFICER_B_SIZE),
    ('gba_city_runtime_table_raw', 0x02018588, CITY_COUNT * CITY_SIZE),
    ('gba_force_runtime_table_raw', 0x020194FC, FORCE_COUNT * FORCE_SIZE),
    ('gba_custom_profile_table_raw', 0x02019A74, CUSTOM_PROFILE_COUNT * PROFILE_SIZE),
    ('gba_last_per_city_work_table_raw', 0x0201A9A4, CITY_COUNT * CITY_WORK_SIZE),
    ('gba_work_0201ba70_raw', 0x0201BA70, 0x97),
    ('gba_work_0201bb07_raw', 0x0201BB07, 0x10),
    ('gba_work_0201bb17_raw', 0x0201BB17, 8),
    ('gba_registered_words_0201bb20_raw', 0x0201BB20, 0x1B0),
    ('gba_registered_halves_0201bcd0_raw', 0x0201BCD0, 0xD8),
    ('gba_work_0201bdd0_raw', 0x0201BDD0, 0x24),
    ('gba_byte_0201c150', 0x0201C150, 'u8'),
    ('gba_byte_0201c188', 0x0201C188, 'u8'),
    ('gba_byte_0201c189', 0x0201C189, 'u8'),
    ('gba_byte_0201c18a', 0x0201C18A, 'u8'),
    ('gba_half_0201c18c', 0x0201C18C, 'u16'),
    ('gba_option_bytes_0201c190', 0x0201C190, 4),
    ('gba_half_0201c1f8', 0x0201C1F8, 'u16'),
    ('gba_half_0201c1fa', 0x0201C1FA, 'u16'),
    ('gba_byte_0201c1fc', 0x0201C1FC, 'u8'),
    ('gba_byte_0201c1fd', 0x0201C1FD, 'u8'),
    ('gba_byte_0201c1fe', 0x0201C1FE, 'u8'),
    ('gba_byte_0201c1ff', 0x0201C1FF, 'u8'),
    ('gba_byte_0201c200', 0x0201C200, 'u8'),
    ('gba_byte_0201c201', 0x0201C201, 'u8'),
    ('gba_bytes_0201c202', 0x0201C202, 6),
    ('gba_half_0201c220', 0x0201C220, 'u16'),
    ('gba_byte_0201c222', 0x0201C222, 'u8'),
    ('gba_half_0201c224', 0x0201C224, 'u16'),
    ('gba_byte_0201c246', 0x0201C246, 'u8'),
    ('gba_byte_0201c247', 0x0201C247, 'u8'),
    ('gba_byte_0201c248', 0x0201C248, 'u8'),
    ('gba_menu_packet_0201c3e0_raw', 0x0201C3E0, 0x14),
    ('gba_word_0201c3f4', 0x0201C3F4, 'u32'),
    ('gba_strategy_apply_packet_0201c3f8', 0x0201C3F8, 8),
    ('gba_byte_0201c448', 0x0201C448, 'u8'),
    ('gba_city_report_cache_0201c44c_raw', 0x0201C44C, CITY_COUNT * 0x10),
    ('gba_static_city_record_0201c708_raw', 0x0201C708, 0x56),
    ('gba_selector_object_0201c770_raw', 0x0201C770, 0x74),
    ('gba_half_0201c7e4', 0x0201C7E4, 'u16'),
    ('gba_half_0201c7e6', 0x0201C7E6, 'u16'),
    ('gba_half_0201c7e8', 0x0201C7E8, 'u16'),
    ('gba_text_object_0201ce48_raw', 0x0201CE48, 0x26),
    ('gba_half_0201ce6c', 0x0201CE6C, 'u16'),
    ('gba_half_0201ce6e', 0x0201CE6E, 'u16'),
    ('gba_battle_scene_mode_0201ce70', 0x0201CE70, 'u16'),
    ('gba_text_object_0202207c_raw', 0x0202207C, 0x24),
    ('gba_war_packet_020220e8_raw', 0x020220E8, 0x48),
    ('gba_formation_work_02022130_raw', 0x02022130, 0xC8),
    ('gba_selector_menu_020221c8_raw', 0x020221C8, 0x14),
    ('gba_word_020221dc', 0x020221DC, 'u32'),
    ('gba_selector_menu_020221e0_raw', 0x020221E0, 0x14),
    ('gba_word_020221f4', 0x020221F4, 'u32'),
    ('gba_half_020221f8', 0x020221F8, 'u16'),
    ('gba_work_half_020221fa', 0x020221FA, 'u16'),
    ('gba_work_object_0202261c_raw', 0x0202261C, 8),
    ('gba_half_0202263c', 0x0202263C, 'u16'),
    ('gba_tile_map_02039bc0_raw', 0x02039BC0, 0xDC0),
)

# ---- what the program keeps beside the memory ----
# Where the player stands between a question and its answer; None: nothing stands. dev/docs/ARCHITECTURE.md says for each name what it keeps.
PROGRESS = (
    'gba_alms_amount_080b1064', 'gba_alms_command_pending_08099b8c', 'gba_alms_confirm_080b00d8',
    'gba_alms_officer_08099b8c', 'gba_alms_preselect_done_0801ec94', 'gba_area_city_choice_080c6478',
    'gba_area_confirm_080b00d8', 'gba_area_selected_city_0801b5dc', 'gba_city_policy_amount_080b1064',
    'gba_city_policy_cancel_confirm_080b0138', 'gba_city_policy_cancel_pending_08077acc',
    'gba_city_policy_choice_080c6478', 'gba_city_policy_invest_domain_08077c38', 'gba_city_policy_loaded_city_0807822c',
    'gba_city_policy_officer_cell_08077d5c', 'gba_city_policy_officer_index_080af594',
    'gba_city_report_pending_08019d04', 'gba_command_loop_once_08019bdc', 'gba_command_submenu_pending_08019850',
    'gba_confirm_message_0801efe4', 'gba_conscript_amount_080b1064', 'gba_conscript_command_pending_08094618',
    'gba_conscript_officer_08094618', 'gba_conscript_officer_choice_080af800', 'gba_council_pact_pending_0808f064',
    'gba_diplomacy_check_0809c488', 'gba_diplomacy_command_pending_0809f71c', 'gba_diplomacy_condition_amount_080b1064',
    'gba_diplomacy_condition_amount_saved_0809fe84', 'gba_diplomacy_condition_choice_080c6478',
    'gba_diplomacy_condition_confirm_080b00d8', 'gba_diplomacy_condition_confirm_saved_080b00d8',
    'gba_diplomacy_condition_item_0801c5a4', 'gba_diplomacy_condition_saved_080a01a0', 'gba_diplomacy_confirm_080b00d8',
    'gba_diplomacy_confirm_saved_080b00d8', 'gba_diplomacy_envoy_080a0c08', 'gba_diplomacy_envoy_choice_080af800',
    'gba_diplomacy_exchange_0809d490', 'gba_diplomacy_force_0809e08c', 'gba_diplomacy_force_choice_080afb44',
    'gba_diplomacy_joint_cancel_080b00d8',
    'gba_diplomacy_joint_city_0809e40c', 'gba_diplomacy_joint_city_choice_0801bbbc',
    'gba_diplomacy_joint_partner_0809e40c', 'gba_diplomacy_joint_stage1_done_0809e0e0',
    'gba_diplomacy_negotiate_confirm_080b00d8', 'gba_diplomacy_offer_confirm_080b0138',
    'gba_diplomacy_preselect_done_0801ec94', 'gba_diplomacy_present_forces_0809e6d4',
    'gba_diplomacy_propose_confirm_080b00d8', 'gba_diplomacy_quit_confirm_080a128c',
    'gba_diplomacy_scene_done_08070298', 'gba_diplomacy_setup_done_080a0c98', 'gba_diplomacy_years_080b1064',
    'gba_diplomacy_years_choice_080b1064', 'gba_domestic_city_080a1854', 'gba_domestic_city_choice_0801bbbc',
    'gba_domestic_command_pending_080a1854', 'gba_domestic_saved_city_080a1854', 'gba_first_force_0801a17c',
    'gba_info_city_choice_0801bbbc', 'gba_info_city_page_choice_080c6478', 'gba_info_city_page_cli_08091dd8',
    'gba_info_city_page_saved_080c6478', 'gba_info_city_saved_0801bbbc', 'gba_info_city_saved_city_080c5390',
    'gba_info_cityinfo_choice_080010cc', 'gba_info_cityinfo_page_080c1fc8', 'gba_info_cityinfo_saved_080010cc',
    'gba_info_command_pending_080c5d38', 'gba_info_dossier_choice_080010cc', 'gba_info_dossier_page_080c2b40',
    'gba_info_event_choice_080c6478', 'gba_info_event_cursor_080c5568', 'gba_info_event_saved_080c6478',
    'gba_info_item_choice_0801c5a4', 'gba_info_item_pending_0801c5a4', 'gba_info_land_choice_080c50d8',
    'gba_info_land_officer_choice_080af800', 'gba_info_land_officer_saved_080af800', 'gba_info_land_saved_080c50d8',
    'gba_info_menu_choice_080c6478', 'gba_info_menu_saved_080c6478', 'gba_info_officer_choice_080af800',
    'gba_info_officer_saved_080af800', 'gba_info_resume_code_08019df4', 'gba_info_stage_080c5d38',
    'gba_manufacture_command_pending_08094e50', 'gba_manufacture_confirm_080b0138', 'gba_manufacture_officer_08094e50',
    'gba_manufacture_officer_choice_080af800', 'gba_manufacture_preselect_done_0801ec94',
    'gba_manufacture_qty_080b1064', 'gba_manufacture_weapon_080c6478', 'gba_manufacture_weapon_saved_08094e50',
    'gba_map_city_choice_080190dc', 'gba_map_city_picker_pending_080190dc', 'gba_map_city_report_080190dc',
    'gba_marked_rows_080af768', 'gba_menu_choice_080c609c', 'gba_merchant_command_pending_080a281c',
    'gba_merchant_confirm_080b00d8', 'gba_merchant_officer_080a281c', 'gba_merchant_officer_choice_080af800',
    'gba_merchant_qty_080b1064', 'gba_month_lines_08062ea0',
    'gba_move_all_confirm_080b00d8', 'gba_move_city_choice_0801bbbc',
    'gba_move_command_pending_0809280c', 'gba_move_final_confirm_080b00d8', 'gba_move_officer_choice_0809280c',
    'gba_move_packet_amount_080b1064', 'gba_move_prisoner_choice_080af768', 'gba_move_prisoner_confirm_080b00d8',
    'gba_move_run_0809280c', 'gba_officer_list_080af594', 'gba_officer_picker_index_080af594',
    'gba_personnel_resume_code_08019e3a',
    'gba_preselect_first_0801e28c', 'gba_preselect_payload_0801ec94', 'gba_preselect_result_0801ec94',
    'gba_preselect_second_0801e5e4', 'gba_preselect_suggest_confirm_0801ea44', 'gba_preselect_suggest_pending_0801ec94',
    'gba_prisoner_confirm_080b00d8', 'gba_prisoner_exchange_0809edc0', 'gba_prisoner_exchange_confirm_080b0138',
    'gba_prisoner_exchange_ids_0809edc0', 'gba_prisoner_force_0809f31c', 'gba_prisoner_ids_0809edc0',
    'gba_prisoner_officer_0809edc0', 'gba_prisoner_payment_0801ad30', 'gba_recruit_actor_choice_080af800',
    'gba_recruit_attempt_confirm_080b00d8', 'gba_recruit_city_choice_0801bbbc', 'gba_recruit_command_pending_08098fc0',
    'gba_recruit_confirm_080b0138', 'gba_recruit_gold_amount_0801ad30', 'gba_recruit_gold_confirm_080b00d8',
    'gba_recruit_mode_080c6478', 'gba_recruit_run_08098fc0', 'gba_recruit_target_choice_080af800',
    'gba_request_cities_0809f36c', 'gba_request_tribes_0809f590',
    'gba_request_city_0809f488', 'gba_request_city_choice_0801bbbc', 'gba_request_tribe_0809f6a4',
    'gba_rest_command_pending_080acd00', 'gba_rest_confirm_080b0138', 'gba_reward_command_pending_0809989c',
    'gba_reward_confirm_080b00d8', 'gba_reward_gift_choice_080c6478', 'gba_reward_gold_080b1064',
    'gba_reward_item_index_0801c518', 'gba_reward_item_slot_080995b4', 'gba_reward_picker_080af768',
    'gba_roving_open_0801994c', 'gba_ruler_city_08074d30', 'gba_ruler_city_choice_0801bbbc',
    'gba_ruler_command_pending_08074d30', 'gba_ruler_confirm_080b00d8', 'gba_ruler_confirm_080b0138',
    'gba_ruler_disposal_choice_080c6478', 'gba_ruler_disposal_saved_080c6478', 'gba_ruler_item_choice_0801c5a4',
    'gba_ruler_item_saved_0801c5a4', 'gba_ruler_nested_choice_080c6478', 'gba_ruler_office_choice_080c6478',
    'gba_ruler_office_saved_080c6478', 'gba_ruler_officer_choice_080af800', 'gba_ruler_officer_saved_080af800',
    'gba_ruler_resume_code_08019df4', 'gba_ruler_stage_08074d30', 'gba_ruler_switch_08072bee',
    'gba_ruler_tantou_choice_080c6478', 'gba_ruler_tantou_saved_080c6478', 'gba_ruler_type_choice_080c6478',
    'gba_ruler_type_saved_080c6478', 'gba_ruler_words_08072e14', 'gba_search_area_08098e2c',
    'gba_search_command_pending_08098ee4', 'gba_search_confirm_080b00d8', 'gba_search_officer_08098ee4',
    'gba_search_preselect_done_0801ec94', 'gba_spy_area_saved_080953b8', 'gba_spy_command_pending_08095474',
    'gba_spy_confirm_080b0138', 'gba_spy_months_080b1064', 'gba_spy_officer_08095474',
    'gba_spy_officer_choice_080af800', 'gba_spy_preselect_done_0801ec94',
    'gba_start_confirm_080b156c', 'gba_submenu_choice_080c609c',
    'gba_train_command_pending_08094968', 'gba_train_confirm_080b00d8', 'gba_train_months_080b1064',
    'gba_train_officer_choice_080af768', 'gba_transfer_input_index_08095d48', 'gba_transport_city_choice_0801bbbc',
    'gba_transport_command_pending_08092d8c', 'gba_transport_final_confirm_080b00d8',
    'gba_transport_officer_choice_080af800', 'gba_transport_packet_amount_080b1064', 'gba_transport_run_08092d8c',
    'gba_turn_human_0801a21a', 'gba_turn_resumed_0801a158', 'gba_visit_command_pending_080a605c',
    'gba_visit_confirm_080b00d8', 'gba_visit_mode_080a605c',
)


def _field(offset: int, width: int, empty: int | None) -> property:
    """One value of the record that begins at ``self.at``."""
    if width == 1:
        def read(self: Any) -> int:
            return self.memory[self.at + offset]

        def read_or_none(self: Any) -> int:
            value = self.memory[self.at + offset]
            return -1 if value == empty else value

        def write(self: Any, value: int) -> None:
            self.memory[self.at + offset] = value & 0xFF
    elif width == 2:
        place = offset >> 1

        def read(self: Any) -> int:
            return self.halves[self.half + place]

        def read_or_none(self: Any) -> int:
            value = self.halves[self.half + place]
            return -1 if value == empty else value

        def write(self: Any, value: int) -> None:
            self.halves[self.half + place] = value & 0xFFFF
    else:
        place = offset >> 1

        def read(self: Any) -> int:
            at = self.half + place
            return self.halves[at] | self.halves[at + 1] << 16

        def write(self: Any, value: int) -> None:
            at = self.half + place
            self.halves[at], self.halves[at + 1] = value & 0xFFFF, value >> 16 & 0xFFFF
        return property(read, write)
    return property(read if empty is None else read_or_none, write)


def _field_b(offset: int, width: int, empty: int | None) -> property:
    """One value of the second record of an officer, which begins at ``self.at_b``."""
    if width == 1:
        def read(self: Any) -> int:
            return self.memory[self.at_b + offset]

        def read_or_none(self: Any) -> int:
            value = self.memory[self.at_b + offset]
            return -1 if value == empty else value

        def write(self: Any, value: int) -> None:
            self.memory[self.at_b + offset] = value & 0xFF
    else:
        place = offset >> 1

        def read(self: Any) -> int:
            return self.halves[self.half_b + place]

        def read_or_none(self: Any) -> int:
            value = self.halves[self.half_b + place]
            return -1 if value == empty else value

        def write(self: Any, value: int) -> None:
            self.halves[self.half_b + place] = value & 0xFFFF
    return property(read if empty is None else read_or_none, write)


def _word_of_the_memory(address: int, kind: str) -> property:
    if kind == 'u8':
        place = address - EWRAM

        def read(self: Any) -> int:
            return self.memory[place]

        def write(self: Any, value: int) -> None:
            self.memory[place] = value & 0xFF
    elif kind == 'u16':
        place = (address - EWRAM) >> 1

        def read(self: Any) -> int:
            return self.halves[place]

        def write(self: Any, value: int) -> None:
            self.halves[place] = value & 0xFFFF
    else:
        place = (address - EWRAM) >> 2

        def read(self: Any) -> int:
            return self.words[place]

        def write(self: Any, value: int) -> None:
            self.words[place] = value & 0xFFFFFFFF
    return property(read, write)


def _block_of_the_memory(address: int, size: int) -> property:
    first, end = address - EWRAM, address - EWRAM + size

    def read(self: Any) -> bytes:
        return self.view[first:end].tobytes()

    def write(self: Any, value: bytes) -> None:
        data = bytes(value)
        if len(data) != size:
            raise ValueError(f'0x{address:08X} is a block of 0x{size:X} bytes, not of 0x{len(data):X}')
        self.view[first:end] = data
    return property(read, write)


def _front_of_the_memory(address: int, size: int) -> property:
    first = address - EWRAM

    def read(self: Any) -> bytes:
        return self.view[first:first + size].tobytes()

    def write(self: Any, value: bytes) -> None:
        data = bytes(value)
        if len(data) > size:
            raise ValueError(f'0x{address:08X} is a list of 0x{size:X} bytes, not of 0x{len(data):X}')
        self.view[first:first + len(data)] = data
    return property(read, write)


def _record_block(where: str, size: int) -> property:
    """A whole record of an officer, a city or a force."""
    def read(self: Any) -> bytes:
        at = getattr(self, where)
        return self.view[at:at + size].tobytes()

    def write(self: Any, value: bytes) -> None:
        data = bytes(value)
        at = getattr(self, where)
        if len(data) != size:
            raise ValueError(f'0x{EWRAM + at:08X} is a record of 0x{size:X} bytes, not of 0x{len(data):X}')
        self.view[at:at + size] = data
    return property(read, write)


def _halves_of_the_memory(address: int, count: int) -> property:
    first, end = (address - EWRAM) >> 1, ((address - EWRAM) >> 1) + count

    def read(self: Any) -> tuple[int, ...]:
        return tuple(self.halves[first:end])

    def write(self: Any, value: tuple[int, ...]) -> None:
        if len(value) != count:
            raise ValueError(f'0x{address:08X} holds {count} halfwords, not {len(value)}')
        for place, half in enumerate(value, first):
            self.halves[place] = half & 0xFFFF
    return property(read, write)


def _named(fields: tuple, make: Any) -> Any:
    """Put the fields of a table on a class."""
    def put(kind: type) -> type:
        for name, *place in fields:
            setattr(kind, name, make(*place))
        return kind
    return put


class _Row:
    """A record of the memory: ``at`` is its offset, ``half`` the same in halfwords."""

    __slots__ = ('state', 'memory', 'view', 'halves', 'id', 'at', 'half')

    def __init__(self, state: GameState, number: int, at: int) -> None:
        self.state, self.memory, self.view, self.halves = state, state.memory, state.view, state.halves
        self.id, self.at, self.half = number, at, at >> 1

    def __repr__(self) -> str:
        return f'<{type(self).__name__} {self.id} at 0x{EWRAM + self.at:08X}>'

    def __copy__(self) -> _Row:
        raise TypeError(f'{self!r} is a place in the memory; copy its bytes')

    def _language_name(self, language: str) -> str:
        return self._names()[language]

    name_chs = property(lambda self: self._language_name('chs'))
    name_cht = property(lambda self: self._language_name('cht'))
    name_ja = property(lambda self: self._language_name('ja'))
    name_en = property(lambda self: self._language_name('en'))


@_named(OFFICER_B_FIELDS, _field_b)
@_named(OFFICER_A_FIELDS, _field)
class Officer(_Row):
    """An officer 1..400: the records ``0x02013A88`` and ``0x020159C8``, and the profile his record ``+0x12`` names."""

    __slots__ = ('at_b', 'half_b')

    gba_runtime_a_raw_record = _record_block('at', OFFICER_A_SIZE)
    gba_runtime_b_raw_record = _record_block('at_b', OFFICER_B_SIZE)

    def __init__(self, state: GameState, number: int) -> None:
        super().__init__(state, number, OFFICERS_A_02013A88 - EWRAM + (number - 1) * OFFICER_A_SIZE)
        self.at_b = OFFICERS_B_020159C8 - EWRAM + (number - 1) * OFFICER_B_SIZE
        self.half_b = self.at_b >> 1

    def __reduce__(self) -> tuple:
        return GameState.officer_at, (self.state, self.id)

    @property
    def linked_root_officer_id(self) -> int:
        """Runtime-B ``+0x10``; 0 as well as 0xFFFF says that there is none."""
        value = self.halves[self.half_b + 8]
        return -1 if value in (0, 0xFFFF) else value

    @linked_root_officer_id.setter
    def linked_root_officer_id(self, value: int) -> None:
        self.halves[self.half_b + 8] = value & 0xFFFF

    @property
    def is_alive(self) -> bool:
        """The low four bits of runtime-A ``+0x10``: 7 is an empty record."""
        return self.memory[self.at + 0x10] & 0x0F != 7

    # ---- the profile: 0x08006728 ----
    def _profile_at(self) -> int | None:
        """Where his own profile lies in the memory; None for a person of the cartridge."""
        number = self.halves[self.half + 9]
        if FIRST_CUSTOM_PROFILE <= number <= LAST_PROFILE:
            return CUSTOM_PROFILES_02019A74 - EWRAM + (number - FIRST_CUSTOM_PROFILE) * PROFILE_SIZE
        return None

    @property
    def is_registered(self) -> bool:
        """The player wrote his name."""
        return self._profile_at() is not None

    @property
    def profile_number(self) -> int | None:
        """The number of his profile, for the expansion without the bit of a changed one; None when there is no such person."""
        number = self.halves[self.half + 9]
        if number <= LAST_PROFILE:
            return number
        if not self.state.expansion or number >= CHANGED_PROFILE * 2:
            return None
        number &= ~CHANGED_PROFILE
        return number if number < FIRST_CUSTOM_PROFILE or 0 <= number - WATER_MARGIN_PROFILES < len(expansion_data.data().water_margin()) else None

    @property
    def is_of_water_margin(self) -> bool:
        number = self.halves[self.half + 9]
        return number > LAST_PROFILE and (self.profile_number or 0) >= WATER_MARGIN_PROFILES

    @property
    def gba_profile_raw_record(self) -> bytes:
        """``0x08006728``: a number above ``0x23A`` reads the first person of the cartridge."""
        at = self._profile_at()
        if at is not None:
            return self.view[at:at + PROFILE_SIZE].tobytes()
        number = self.halves[self.half + 9]
        if number < FIRST_CUSTOM_PROFILE:
            return _PEOPLE[number]
        own = self.profile_number
        if own is None:
            return _PEOPLE[0]
        record = _PEOPLE[own] if own < FIRST_CUSTOM_PROFILE else expansion_data.data().water_margin()[own - WATER_MARGIN_PROFILES].profile
        if number & CHANGED_PROFILE:
            at = self._changed_at()
            return record[:CHANGED_PROFILE_FROM] + self.view[at:at + CHANGED_PROFILE_SIZE].tobytes()
        return record

    def _changed_at(self) -> int:
        return CHANGED_PROFILES_02030000 - EWRAM + (self.id - 1) * CHANGED_PROFILE_SIZE

    def changeable_profile_at(self) -> int:
        """Where a number +0x18 to +0x23 of his profile can be written: the place of the whole profile. For the expansion only; somebody
        who has none in the memory gets a row in the table of the changed ones."""
        at = self._profile_at()
        if at is not None:
            return at
        number, place = self.halves[self.half + 9], self._changed_at()
        if self.profile_number is None:
            raise ValueError(f'officer {self.id} has no profile {number:#x}')
        if not number & CHANGED_PROFILE:
            self.view[place:place + CHANGED_PROFILE_SIZE] = self.gba_profile_raw_record[CHANGED_PROFILE_FROM:]
            self.halves[self.half + 9] = number | CHANGED_PROFILE
        return place - CHANGED_PROFILE_FROM

    def _profile_byte(self, offset: int) -> int:
        return self.gba_profile_raw_record[offset]

    leadership = property(lambda self: self._profile_byte(0x1E))
    martial = property(lambda self: self._profile_byte(0x1F))
    intelligence = property(lambda self: self._profile_byte(0x20))
    politics = property(lambda self: self._profile_byte(0x21))
    charm = property(lambda self: self._profile_byte(0x22))

    def own_name(self) -> str:
        """The name in his profile, as the game writes it."""
        return decode_gba_cp932_text(self.gba_profile_raw_record[:9])

    def _names(self) -> dict[str, str]:
        """His name in the four languages; the player writes the name of a new officer once for all of them."""
        if self._profile_at() is not None:
            return dict.fromkeys(('chs', 'cht', 'ja', 'en'), self.own_name())
        number = self.profile_number or 0
        if number >= WATER_MARGIN_PROFILES:
            return expansion_data.data().water_margin()[number - WATER_MARGIN_PROFILES].names
        return _PEOPLE_NAMES[number]

    @property
    def name(self) -> str:
        """His name in the language of the game."""
        return self._names()[get_language()]


def _field_of_the_first(offset: int, width: int, empty: int | None) -> property:
    """``0x0800680C`` takes the second record of officer 1 for a number that is no officer."""
    field = _field_b(offset, width, empty)
    return property(lambda self: field.fget(self.state.officers[0]), lambda self, value: field.fset(self.state.officers[0], value))


def _none_for_nobody(field: Any) -> property:
    """A getter of the ROM that gives 0xFF for 0xFFFF before it looks for a record; the setter does not ask."""
    return property(lambda self: -1 if self.id == 0xFFFF else field.fget(self), field.fset)


@_named(tuple(field for field in OFFICER_B_FIELDS if field[1] < 0x0A), _field_of_the_first)
class NoOfficer(Officer):
    """A number that is no officer: 0, 0xFFFF and all above 400.

    ``0x080067C4`` (runtime-A) and ``0x0800680C`` (runtime-B ``+0x00`` to ``+0x09``) take the records of officer 1, ``0x08006728`` the first
    person of the cartridge.  ``0x0805A68C`` (from ``+0x0A`` on) does not look at the number, and the memory repeats every ``0x40000`` bytes:
    the record of 0xFFFF lies at ``0x02015990``, the record of 0 at ``0x020159AC``.
    """

    __slots__ = ()

    def __init__(self, state: GameState, number: int) -> None:
        super().__init__(state, number)
        self.at = OFFICERS_A_02013A88 - EWRAM
        self.half = self.at >> 1
        self.at_b %= EWRAM_SIZE
        self.half_b = self.at_b >> 1

    force_id = _none_for_nobody(Officer.force_id)  # 0x08006F48
    city_id = _none_for_nobody(Officer.city_id)  # 0x08006DC8

    @property
    def gba_runtime_b_raw_record(self) -> bytes:
        return self.state.officers[0].gba_runtime_b_raw_record[:0x0A] + self.view[self.at_b + 0x0A:self.at_b + OFFICER_B_SIZE].tobytes()

    profile_number, is_of_water_margin = 0, False

    @property
    def gba_profile_raw_record(self) -> bytes:
        return _PEOPLE[0]

    def _profile_at(self) -> int | None:
        return None

    @property
    def name(self) -> str:
        """``0x08008034``: the text ``0x081E1B10``."""
        from ..game.commands import _gba_officer_cli_name_08008034
        return _gba_officer_cli_name_08008034(self.state, self.id)


@_named(CITY_FIELDS, _field)
class City(_Row):
    """A city 0..42: the record ``0x02018588`` and its row ``0x0821C724`` in the cartridge."""

    __slots__ = ()

    gba_runtime_raw_record = _record_block('at', CITY_SIZE)

    def __init__(self, state: GameState, number: int) -> None:
        super().__init__(state, number, CITIES_02018588 - EWRAM + number * CITY_SIZE)

    def __reduce__(self) -> tuple:
        return GameState.get_city, (self.state, self.id)

    # ---- the cartridge: 0x0821C724 ----
    x = property(lambda self: _CITIES[self.id][0x1A])
    y = property(lambda self: _CITIES[self.id][0x1B])
    static_neighbor_slots = property(lambda self: list(_CITIES[self.id][0x0C:0x12]))
    connected_cities = property(lambda self: [city for city in _CITIES[self.id][0x0C:0x1A] if city != 0xFF])

    def _names(self) -> dict[str, str]:
        return _CITY_NAMES[self.id]

    @property
    def name(self) -> str:
        """Its name in the language of the game."""
        return self._names()[get_language()]

    @property
    def stationed_officers(self) -> list[int]:
        """The people of the city: from ``+0x02`` along runtime-A ``+0x00``."""
        return list(self.state.officers_behind(self.halves[self.half + 1]))

    @property
    def policy_officers(self) -> tuple[tuple[int, int], ...]:
        """``+0x3A``: the two officers of each of the four domestic tasks, 0xFFFF for nobody."""
        row = self.halves[self.half + 0x1D:self.half + 0x25]
        return tuple((row[at], row[at + 1]) for at in range(0, 8, 2))


@_named(FORCE_FIELDS, _field)
class Force(_Row):
    """A force 0..24: the record ``0x020194FC``, its row ``0x02013536`` of alliances and ``0x020136F7`` of reports."""

    __slots__ = ()

    gba_runtime_raw_record = _record_block('at', FORCE_SIZE)

    def __init__(self, state: GameState, number: int) -> None:
        super().__init__(state, number, FORCES_020194FC - EWRAM + number * FORCE_SIZE)

    def __reduce__(self) -> tuple:
        return GameState.get_force, (self.state, self.id)

    @property
    def ruler_id(self) -> int:
        """``+0x00`` of one of the 21 rulers; a tribe has a chief but no ruler."""
        return self.head_officer_id if self.id < RULER_FORCE_COUNT else -1

    def _names(self) -> dict[str, str]:
        ruler = self.state.get_officer(self.ruler_id)
        return dict.fromkeys(('chs', 'cht', 'ja', 'en'), '') if ruler is None else ruler._names()

    @property
    def name(self) -> str:
        """The name of its ruler."""
        ruler = self.state.get_officer(self.ruler_id)
        return f'F{self.id:02d}' if ruler is None else ruler.name

    @property
    def cities(self) -> list[int]:
        """Its cities: from ``+0x02`` along the byte ``+0x00`` of the city record."""
        out: list[int] = []
        city = self.memory[self.at + 2]
        while city != 0xFF:
            if city >= CITY_COUNT or city in out:
                raise ValueError(f'0x{EWRAM + self.at + 2:08X}: the list of the cities of force {self.id} is broken at {city}')
            out.append(city)
            city = self.memory[CITIES_02018588 - EWRAM + city * CITY_SIZE]
        return out

    @property
    def officers(self) -> list[int]:
        """Everybody who serves it: runtime-A ``+0x0A`` names it and the low four bits of ``+0x10`` are 0..4."""
        first = OFFICERS_A_02013A88 - EWRAM
        return [
            number + 1 for number in range(OFFICER_COUNT)
            if self.memory[first + number * OFFICER_A_SIZE + 0x0A] == self.id
            and self.memory[first + number * OFFICER_A_SIZE + 0x10] & 0x0F <= 4
        ]

    def relation(self, target: int) -> int:
        """Byte ``+0x0E + target``: what it thinks of another ruler, 0 to 100 (``0x08060AE8``)."""
        return self.memory[self.at + 0x0E + self._ruler(target)]

    @staticmethod
    def _ruler(number: int) -> int:
        if not 0 <= number < RULER_FORCE_COUNT:
            raise ValueError(f'0x020194FC +0x0E holds the 21 rulers, not {number}')
        return number

    @property
    def is_alive(self) -> bool:
        """It has a city, or it wanders with the load of its last one (``+0x2A``)."""
        return self.memory[self.at + 2] != 0xFF or self.memory[self.at + 0x2A] != 0xFF


# What the display alone writes: the program does not keep it. A rule that comes here by a number out of range stops with the address.
SHOWN = (
    (0x0200FA44, 0x0200FB0C, 'clouds and marks of the battle map'),
    (0x0200FB10, 0x0200FC5C, 'marks and names of the battle map'),
    (0x0201C7F0, 0x020220A0, 'the two lists of 0x080AF8C4, windows and lines of text'),
    (0x020220B0, 0x020220E8, 'an answer that is pointed at, pictures of the battle map'),
    (0x0202212C, 0x020221BA, 'the window of the armies'),
    (0x02022200, 0x0202237C, 'pictures of the units'),
    (0x02022380, 0x020223F0, 'pictures of the units'),
    (0x020223F2, 0x0202261C, 'the cursor, pictures'),
    (0x02022624, 0x02023B80, 'pictures, the library'),
    (0x02030000, 0x02040000, 'pictures'),
)


# What the computer works out for the unit whose turn it is: 0x08023050.
ESTIMATE_FIELDS = (
    ('strength', 0x0200EFB0, 'u16'),  # the men of the enemy in per cent of its own, at most 10000; half behind a wall
    ('units', 0x0200EFB2, 'u16'),  # its units on the map
    ('enemies', 0x0200EFB4, 'u16'),  # those of the enemy
    ('food', 0x0200EFB6, 'u8'),  # for how many rounds its food lasts
    ('enemy_food', 0x0200EFB7, 'u8'),
    ('men', 0x0200EFB8, 'u16'),  # the men of the unit, and one more
    ('share', 0x0200EFBA, 'u16'),  # their part of all its men in per cent
    ('chief', 0x0200EFBC, 'u16'),  # its first commander
    ('enemy_chief', 0x0200EFBE, 'u16'),
    ('chief_rules', 0x0200EFC0, 'u16'),  # its first commander is a ruler
    ('besieged', 0x0200EFC2, 'u16'),  # nobody is short of food, and the gate of a pass is down to 0x3B
    ('hungry', 0x0200EFC4, 'u16'),  # the side whose food ends first, 0xFFFF for neither
)


# What the map battle reads and writes, under its own names.
BATTLE_FIELDS = (
    ('ai_best_score_0200efc8', 0x0200EFC8, 'u16'),
    ('ai_word_0200effa', 0x0200EFFA, 'u16'),
    ('ai_word_0200effc', 0x0200EFFC, 'u16'),
    ('ai_byte_0200effe', 0x0200EFFE, 'u8'),
    ('gba_route_work_raw', 0x0200F03C, 0x3B0),
    ('route_score_grid', 0x0200F03C, ('halves', 220)),
    ('route_projected_x_0200f206', 0x0200F206, 'u16'),
    ('route_projected_y_0200f208', 0x0200F208, 'u16'),
    ('gba_current_city_work_raw', 0x0200F3EC, 0x64),
    ('terrain_map_class', 0x0200F3F8, 'u8'),
    ('weather', 0x0200F3F9, 'u8'),
    ('weather_lock_turns', 0x0200F3FA, 'u8'),
    ('wind_lock_turns', 0x0200F3FB, 'u8'),
    ('terrain_mode_flag', 0x0200F3FC, 'u8'),
    ('gate_state_0200f3ec11', 0x0200F3FD, 'u8'),
    ('battle_environment_flags_0200f3ec_12', 0x0200F3FE, 'u16'),
    ('battle_cell_bitmap', 0x0200F432, 0x1C),
    ('gba_current_battle_work_raw', 0x0200F450, 0x1F8),
    ('turn_number', 0x0200F450, 'u16'),
    ('current_mode_byte', 0x0200F452, 'u8'),
    ('wind_direction', 0x0200F453, 'u8'),
    ('wind_state', 0x0200F454, 'u8'),
    ('current_battle_city_id', 0x0200F457, 'u8'),
    ('terrain_low_layer', 0x0200F648, 0xDC),
    ('gba_work_0200f724_raw', 0x0200F724, 7),
    ('current_mode_order_index', 0x0200F72B, 'u8'),
    ('terrain_high_layer', 0x0200F884, 0xDC),
    ('terrain_raw_layer', 0x0200F960, 0xDC),
    ('current_selected_officer_id', 0x0200FA3C, 'u16'),
    ('duel_first_officer_0200fa3e', 0x0200FA3E, 'u16'),
    ('duel_second_officer_0200fa40', 0x0200FA40, 'u16'),
    ('ai_total_score_0200fa42', 0x0200FA42, 'u16'),
    ('selected_unit_overlay_latch_0200fb0c', 0x0200FB0C, 'u16'),
    ('selected_unit_overlay_latch_0200fb0e', 0x0200FB0E, 'u16'),
    ('battle_action_gate_0200fd20', 0x0200FD20, 'u16'),
    ('battle_template_init_block', 0x020221FC, 0x280),
)


def _place(address: int, kind: Any) -> property:
    if isinstance(kind, tuple):
        return (_halves_of_the_memory if kind[0] == 'halves' else _front_of_the_memory)(address, kind[1])
    return _word_of_the_memory(address, kind) if isinstance(kind, str) else _block_of_the_memory(address, kind)


@_named(ESTIMATE_FIELDS, _place)
class BattleEstimate:
    """``0x0200EFB0..0x0200EFC5``: how the computer sees the battle before one of its units acts (``0x08023050``)."""

    __slots__ = ('memory', 'view', 'halves', 'words')

    def __init__(self, state: GameState) -> None:
        self.memory, self.view, self.halves, self.words = state.memory, state.view, state.halves, state.words


@_named(BATTLE_FIELDS, _place)
class BattleState:
    """The map battle that is fought now. It holds nothing: its attributes are places of the memory."""

    __slots__ = ('state', 'memory', 'view', 'halves', 'words', 'estimate_0200efb0')

    def __init__(self, state: GameState) -> None:
        self.state, self.memory, self.view = state, state.memory, state.view
        self.halves, self.words = state.halves, state.words
        self.estimate_0200efb0 = BattleEstimate(state)

    def __reduce__(self) -> tuple:
        return _battle_of, (self.state,)

    @property
    def direction_priority_atlas(self) -> tuple[tuple[int, ...], ...]:
        """``0x0200EFD0``: seven rows of six directions; ``0x08023A4C`` draws row 0."""
        first = 0x0200EFD0 - EWRAM
        return tuple(tuple(self.memory[at:at + 6]) for at in range(first, first + 42, 6))

    @direction_priority_atlas.setter
    def direction_priority_atlas(self, rows: Any) -> None:
        self.state.write(0x0200EFD0, bytes(value for row in rows for value in row))


def is_expansion(flags: bytes) -> bool:
    """``GameState.expansion`` in a copy of the bytes from ``0x02013500`` on."""
    return flags[0x583] & 0x80 != 0


def _battle_of(state: GameState) -> BattleState:
    """The battle of a copied state."""
    return BattleState(state) if state.battle is None else state.battle


@_named(WORK_FIELDS, _place)
class GameState:
    """The work memory of the ROM, and what the program keeps beside it (``PROGRESS``).

    A new one is the memory after the power is switched on: ``0x0800020C`` clears it.
    """

    __slots__ = ('memory', 'view', 'halves', 'words', 'officers', 'cities', 'forces', 'battle', *PROGRESS)

    def __init__(self) -> None:
        _load_cartridge()
        self.memory = bytearray(EWRAM_SIZE)
        self.view = memoryview(self.memory)
        self.halves, self.words = self.view.cast('H'), self.view.cast('I')
        self.officers = [Officer(self, number) for number in range(1, OFFICER_COUNT + 1)]
        self.cities = [City(self, number) for number in range(CITY_COUNT)]
        self.forces = [Force(self, number) for number in range(FORCE_COUNT)]
        self.battle: Optional[BattleState] = None
        for name in PROGRESS:
            setattr(self, name, None)

    # ---- a copy, a pickle: the bytes of the memory and what is kept beside them ----
    def held(self) -> tuple[bytes, bool, dict[str, Any]]:
        """All of the state: the bytes of the memory, whether a battle runs, and the names of ``PROGRESS`` that stand."""
        return bytes(self.memory), self.battle is not None, {name: value for name in PROGRESS if (value := getattr(self, name)) is not None}

    def __reduce__(self) -> tuple:
        return GameState, (), self.held()

    def __setstate__(self, state: tuple) -> None:
        memory, fights, kept = state
        self.view[:] = memory
        self.battle = BattleState(self) if fights else None
        for name, value in kept.items():
            setattr(self, name, value)

    def __copy__(self) -> GameState:
        copied = GameState()
        copied.__setstate__(self.held())
        return copied

    # ---- the memory by address ----
    def read(self, address: int, size: int) -> bytes:
        first = self._offset(address, size)
        return self.view[first:first + size].tobytes()

    def write(self, address: int, data: bytes) -> None:
        first = self._offset(address, len(data))
        self.view[first:first + len(data)] = bytes(data)

    @staticmethod
    def _offset(address: int, size: int) -> int:
        """The place in the memory; the machine shows the same bytes again every 0x40000 up to 0x02FFFFFF."""
        offset = address & EWRAM_SIZE - 1
        if address >> 24 != EWRAM >> 24 or offset + size > EWRAM_SIZE:
            raise ValueError(f'0x{address:08X} is not in the work memory')
        return offset

    @staticmethod
    def known(address: int) -> int:
        """The place in the memory of an address that a rule has calculated from a number; the pictures of the display are not kept."""
        at = address & EWRAM_SIZE - 1
        for first, end, what in SHOWN:
            if first - EWRAM <= at < end - EWRAM:
                raise ValueError(f'0x{EWRAM + at:08X}: {what}, only the display writes them')
        return at

    # ---- the scenario header 0x0201345C and the flags 0x02013500 ----
    @property
    def current_year(self) -> int:
        """Halfword 0 of the scenario header ``0x0201345C``."""
        return self.halves[(0x0201345C - EWRAM) >> 1]

    @property
    def current_month(self) -> int:
        """Byte 2 of the scenario header ``0x0201345C``: 1 to 12."""
        return self.memory[0x0201345E - EWRAM]

    @property
    def scenario_id(self) -> int:
        """Byte ``0x02013505`` holds the number of the scenario + 1."""
        return self.memory[0x02013505 - EWRAM] - 1

    @property
    def expansion(self) -> bool:
        """The game follows the Power-Up Kit where that one has more than the cartridge: bit 0x8000 of the half ``0x02013A82``, of which
        the cartridge has only the bits 1, 2 and 4."""
        return self.memory[0x02013A83 - EWRAM] & 0x80 != 0

    @expansion.setter
    def expansion(self, on: bool) -> None:
        self.memory[0x02013A83 - EWRAM] = self.memory[0x02013A83 - EWRAM] & 0x7F | (0x80 if on else 0)

    def set_merchant_first_month_normal_latch(self, enabled: bool) -> None:
        flags = self.runtime_flags_02013500 & ~GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH
        self.runtime_flags_02013500 = flags | (GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH if enabled else 0)

    # ---- the records ----
    def get_officer(self, officer_id: int) -> Optional[Officer]:
        """The officer with this number; 0 and 0xFFFF stand for nobody."""
        return self.officers[officer_id - 1] if 1 <= officer_id <= OFFICER_COUNT else None

    def officer_at(self, number: int) -> Officer:
        """An officer, or what the ROM finds for a number that is none."""
        return self.officers[number - 1] if 1 <= number <= OFFICER_COUNT else NoOfficer(self, number)

    def get_city(self, city_id: int) -> Optional[City]:
        return self.cities[city_id] if 0 <= city_id < CITY_COUNT else None

    def get_force(self, force_id: int) -> Optional[Force]:
        return self.forces[force_id] if 0 <= force_id < FORCE_COUNT else None

    def officers_behind(self, head: int) -> Iterator[int]:
        """The list that begins with ``head`` and goes on along runtime-A ``+0x00`` to 0xFFFF."""
        first, seen = (OFFICERS_A_02013A88 - EWRAM) >> 1, set()
        while head != 0xFFFF:
            if not 1 <= head <= OFFICER_COUNT or head in seen:
                raise ValueError(f'0x{OFFICERS_A_02013A88:08X}: the list of officers is broken at {head}')
            seen.add(head)
            yield head
            head = self.halves[first + (head - 1) * (OFFICER_A_SIZE >> 1)]


# ---- the cartridge ----
_PEOPLE: list[bytes] = []
_CITIES: list[bytes] = []
_PEOPLE_NAMES: dict[int, dict[str, str]] = {}
_CITY_NAMES: dict[int, dict[str, str]] = {}


def _load_cartridge() -> None:
    """The rows of ``0x082095C0`` and ``0x0821C724``, which the memory only points to."""
    if not _PEOPLE:
        people = rom_tables.read(PROFILES_082095C0, FIRST_CUSTOM_PROFILE * PROFILE_SIZE)
        cities = rom_tables.read(STATIC_CITIES_0821C724, CITY_COUNT * STATIC_CITY_SIZE)
        _PEOPLE.extend(people[at:at + PROFILE_SIZE] for at in range(0, len(people), PROFILE_SIZE))
        _CITIES.extend(cities[at:at + STATIC_CITY_SIZE] for at in range(0, len(cities), STATIC_CITY_SIZE))
        _PEOPLE_NAMES.update(csv_game_data.read_profile_display_names())
        _CITY_NAMES.update(csv_game_data.read_static_city_names())
