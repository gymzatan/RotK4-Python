"""The console of the game: the title ``0x08089C3C``, and what the ROM's loops ask and say.

The title ``0x08089C3C`` starts a new game (``new_game.py``), loads the
cartridge or opens the registration (``registered_officers.py``). A game is
the loop ``0x0807F444`` over months; the commands of ``commands.py`` ask and
this class shows their questions. An ended game leads back to the title.
"""

import unicodedata
from typing import Optional

from ..data import cartridge_save
from ..data.rom_text import form_text, join_texts, panel_text
from ..data.structures import GameState
from ..data.scenario_data import title_global_08089ad8
from ..data.localization import (
    t, choose_language, get_language, date_label,
    LANGUAGE_NAMES, language_options, rom_line,
)
from ..data.csv_game_data import read_global_runtime_template_02013500
from ..ui.country_map import map_lines
from ..ui.display import (
    clear_screen,
    print_header,
    print_separator,
    display_menu,
    display_message,
    wait_for_key,
    confirm,
    confirm_rom,
    display_rom_menu,
    display_rom_message,
)
from . import system_menu
from .play_log import PlayLog, Question, shown_lines
from .commands import (
    gba_player_command_menu_resume, gba_player_console, GBA_MENU_WORDS_081F7234, gba_new_game_resume_08089c9c,
    gba_loaded_game_resume_0807f4ac, gba_city_selector_count_wrapper_080d058c, gba_city_owner_force_080a8960,
    gba_force_valid_word_080609b0, gba_force_relation_raw_08060b34, gba_force_alliance_term_08061da0,
    gba_force_status_gate_08061604, _gba_officer_city_byte_08006dc8, _gba_city_name_shift_jis_080aa960,
    _gba_city_blocked_080aa790, _gba_turn_city_page_080d0730, _gba_delegate_mode_080aa6d4,
    gba_city_report_level_080aac68, gba_city_representative_officer_080abd14, gba_city_resident_count_080aca08,
    _gba_city_delegated_080abc90, _gba_force_name_08061ccc, _gba_info_pact_080c1cf4, _gba_officer_cli_name_08008034,
    gba_list_sort_080aec0c, _gba_info_rom_ptr_text, _gba_officer_class_0800b6e8, _gba_officer_field_08008b60,
    _gba_service_080070b0, _gba_shown_field_08008c3c, _gba_age_08008a30,
)
from . import expansion_duels, new_game, registered_officers


def _display_width(text: object) -> int:
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
    return width


def _pad_display(text: object, width: int) -> str:
    value = str(text)
    return value + " " * max(0, width - _display_width(value))


def _rpad_display(text: object, width: int) -> str:
    value = str(text)
    return " " * max(0, width - _display_width(value)) + value


# The columns of an officer list, as the pictures 0x081F901A name them above the list and in its menu `0x080AEC0C`.
_LIST_HEADINGS_080AEC0C = ('身分', '忠誠', '年齢', '仕官', '統率', '武力', '知力', '政治', '魅力', '歩兵', '騎兵', '弓兵', '海戦')

# Every question of the player command loop `0x08019B4C`, by the branch name of its stop.
# Lists: title, prompt key, rows key, key of the answer inside a row (None: the row number),
# state attribute, value for the cancel key, lines shown before the question.
_COMMAND_LISTS_08019658: dict[str, tuple] = {
    'gift_080c6478': ('褒美', 'cli_080f5778', 'gift_rows_080c6478', 'cell', 'gba_reward_gift_choice_080c6478', 0xFFFF, ()),
    'item_0801c5a4': ('アイテム', 'cli_080f56fc', 'picker_rows_0801c5a4', None, 'gba_reward_item_index_0801c518', 0xFFFF, ()),
    'policy_officer_080af800': ('担当', 'cli_080eba80', 'picker_rows_080af800', None, 'gba_city_policy_officer_index_080af594', 0xFFFF, ()),
    'preselect_suggest_080c6478': ('委任', 'cli_080d74e8', 'suggest_rows_0801ea44', None, 'gba_preselect_suggest_confirm_0801ea44', 0xFFFF, ('cli_08099aa4', 'cli_08094b10', 'cli_0801e84c')),
    'picker_080af800': ('武将', 'cli_08098f0c', 'picker_rows_080af800', None, 'gba_officer_picker_index_080af594', 0xFFFF, ('cli_08099aa4',)),
    'area_080c6478': ('方面', 'cli_0801b5dc', 'picker_rows_0801b5dc', 'city', 'gba_area_city_choice_080c6478', 0xFFFF, ()),
    'visit_mode_080b0608': ('訪問', 'cli_080f95d4', 'visit_rows_080b0608', None, 'gba_visit_mode_080a605c', 0xFFFF, ()),
    'visit_picker_080af800': ('使者', 'cli_080f95dc', 'picker_rows_080af800', None, 'gba_officer_picker_index_080af594', 0xFFFF, ()),
    'recruit_city_0801bbbc': ('登用', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_recruit_city_choice_0801bbbc', 0xFF, ()),
    'recruit_target_080af800': ('登用', 'cli_080af800', 'picker_rows_080af800', None, 'gba_recruit_target_choice_080af800', 0xFFFF, ()),
    'recruit_actor_080af800': ('登用', 'cli_080af800', 'picker_rows_080af800', None, 'gba_recruit_actor_choice_080af800', 0xFFFF, ()),
    'recruit_mode_080c6478': ('登用', 'cli_080c6478', 'menu_rows_080c6478', 'cell', 'gba_recruit_mode_080c6478', 0xFF, ()),
    'move_city_0801bbbc': ('移動', 'cli_080f3bc4', 'picker_rows_0801bbbc', 'city', 'gba_move_city_choice_0801bbbc', 0xFF, ()),
    'move_officer_080af800': ('移動', 'cli_080f3ba4', 'picker_rows_080af800', None, 'gba_move_officer_choice_0809280c', 0xFFFF, ()),
    'transport_city_0801bbbc': ('輸送', 'cli_080f3d0c', 'picker_rows_0801bbbc', 'city', 'gba_transport_city_choice_0801bbbc', 0xFF, ()),
    'transport_officer_080af800': ('輸送', 'cli_080f3d20', 'picker_rows_080af800', None, 'gba_transport_officer_choice_080af800', 0xFFFF, ()),
    'conscript_officer_080af800': ('徴兵', 'cli_080f41fc', 'picker_rows_080af800', None, 'gba_conscript_officer_choice_080af800', 0xFFFF, ('cli_0809448c',)),
    'manufacture_officer_080af800': ('製造', 'cli_080f42dc', 'picker_rows_080af800', None, 'gba_manufacture_officer_choice_080af800', 0xFFFF, ('cli_08094b10',)),
    'manufacture_weapon_080c6478': ('製造', 'cli_080f42ec', 'weapon_rows_080c6478', 'choice', 'gba_manufacture_weapon_080c6478', 0xFFFF, ()),
    'spy_officer_080af800': ('密偵', 'cli_080f4380', 'picker_rows_080af800', None, 'gba_spy_officer_choice_080af800', 0xFFFF, ()),
    'merchant_officer_080af800': ('商人', 'cli_080f8088', 'picker_rows_080af800', None, 'gba_merchant_officer_choice_080af800', 0xFFFF, ('cli_080a1970',)),
    'domestic_city_0801bbbc': ('内政', 'cli_080f7a84', 'picker_rows_0801bbbc', 'city', 'gba_domestic_city_choice_0801bbbc', 0xFF, ()),
    'info_officer_080af800': ('情報', 'cli_080af800', 'picker_rows_080af800', None, 'gba_info_officer_choice_080af800', 0xFFFF, ()),
    'info_land_city_080c50d8': ('情報', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_info_land_choice_080c50d8', 0xFF, ()),
    'info_city_0801bbbc': ('情報', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_info_city_choice_0801bbbc', 0xFF, ()),
    'info_report_city_0801bbbc': ('情報', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_info_city_choice_0801bbbc', 0xFF, ()),
    'info_land_officer_080af800': ('情報', 'cli_080af800', 'picker_rows_080af800', None, 'gba_info_land_officer_choice_080af800', 0xFFFF, ()),
    'info_item_0801c5a4': ('武将', 'cli_0801c5a4', 'picker_rows_0801c5a4', None, 'gba_info_item_choice_0801c5a4', 0xFFFF, ()),
    'ruler_city_0801bbbc': ('君主', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_ruler_city_choice_0801bbbc', 0xFF, ()),
    'ruler_appoint_city_0801bbbc': ('君主', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_ruler_city_choice_0801bbbc', 0xFF, ()),
    'ruler_disposal_city_0801bbbc': ('君主', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_ruler_city_choice_0801bbbc', 0xFF, ()),
    'ruler_appoint_officer_080af800': ('君主', 'cli_080af800', 'picker_rows_080af800', None, 'gba_ruler_officer_choice_080af800', 0xFFFF, ()),
    'ruler_disposal_officer_080af800': ('君主', 'cli_080af800', 'picker_rows_080af800', None, 'gba_ruler_officer_choice_080af800', 0xFFFF, ()),
    'ruler_tantou_officer_080af800': ('君主', 'cli_080af800', 'picker_rows_080af800', None, 'gba_ruler_officer_choice_080af800', 0xFFFF, ()),
    'ruler_item_0801c5a4': ('没収', 'cli_0801c5a4', 'picker_rows_0801c5a4', None, 'gba_ruler_item_choice_0801c5a4', 0xFFFF, ()),
    'diplomacy_force_080afb44': ('外交', 'cli_080afb44', 'picker_rows_080afb44', None, 'gba_diplomacy_force_choice_080afb44', 0xFF, ()),
    'diplomacy_envoy_080af800': ('外交', 'cli_080f7428', 'picker_rows_080af800', None, 'gba_diplomacy_envoy_choice_080af800', 0xFFFF, ()),
    'diplomacy_request_city_0801bbbc': ('外交', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_request_city_choice_0801bbbc', 0xFF, ()),
    'diplomacy_joint_city_0801bbbc': ('外交', 'cli_0801bbbc', 'picker_rows_0801bbbc', 'city', 'gba_diplomacy_joint_city_choice_0801bbbc', 0xFF, ()),
}

# Menus whose rows come as (answer, text) pairs: title, rows, state attribute, cancel value, lines before.
# The rows are a key of the stop, or the fixed cells of the native menu.
_COMMAND_MENUS_08019658: dict[str, tuple] = {
    'info_menu_080c6478': ('情報', 'cli_080c6478', 'gba_info_menu_choice_080c6478', 0xFFFF, ()),
    'info_event_080c6478': ('イベント', 'cli_080c6478', 'gba_info_event_choice_080c6478', 0xFFFF, ('cli_080c5174',)),
    'info_city_page_080c6478': ('都市', 'cli_080c6478', 'gba_info_city_page_choice_080c6478', 0xFFFF, ('cli_08091dd8',)),
    'info_dossier_080010cc': ('武将', 'cli_080010cc', 'gba_info_dossier_choice_080010cc', 1, ('cli_080c2b40',)),
    'info_cityinfo_080010cc': ('都市', 'cli_080010cc', 'gba_info_cityinfo_choice_080010cc', 1, ('cli_080c1fc8',)),
    'city_080190dc': ('地図', 'cli_080190dc', 'gba_map_city_choice_080190dc', 0xFF, ()),
    'ruler_delegate_080c6478': ('委任', tuple(enumerate(GBA_MENU_WORDS_081F7234[0x15])), 'gba_ruler_nested_choice_080c6478', 0xFFFF, ()),
    'ruler_type_080c6478': ('委任', tuple(enumerate(GBA_MENU_WORDS_081F7234[0x20])), 'gba_ruler_type_choice_080c6478', 0xFFFF, ()),
    'ruler_tantou_080c6478': ('担当', tuple(enumerate(GBA_MENU_WORDS_081F7234[0x1E])), 'gba_ruler_tantou_choice_080c6478', 0xFFFF, ()),
    'ruler_office_080c6478': ('任命', tuple(enumerate(GBA_MENU_WORDS_081F7234[0x14])), 'gba_ruler_office_choice_080c6478', 0xFFFF, ()),
    'ruler_disposal_080c6478': ('処分', tuple(enumerate(GBA_MENU_WORDS_081F7234[0x17])), 'gba_ruler_disposal_choice_080c6478', 0xFFFF, ()),
    'policy_080c6478': ('内政', (
        (0, '開発投資'), (1, '治水投資'), (2, '商業投資'), (3, '技術投資'),
        (4, '開発担当1'), (5, '開発担当2'), (6, '治水担当1'), (7, '治水担当2'),
        (8, '商業担当1'), (9, '商業担当2'), (10, '技術担当1'), (11, '技術担当2'), (12, '終了'),
    ), 'gba_city_policy_choice_080c6478', 0xFFFF, ()),
}

# Lists with a mark per row, `0x080AF768`: title, prompt key, state attribute, lines before.
_COMMAND_MARKS_080AF768: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    'picker_080af768': ('褒美', 'cli_080f5770', 'gba_reward_picker_080af768', ('cli_080997c0',)),
    'train_officer_080af768': ('訓練', 'cli_080f4244', 'gba_train_officer_choice_080af768', ('cli_08094864',)),
    'move_officer_080af768': ('移動', 'cli_080f3ba4', 'gba_move_officer_choice_0809280c', ()),
    'move_prisoner_080af768': ('移動', 'cli_080f3ba4', 'gba_move_prisoner_choice_080af768', ()),
}

# Yes or no: prompt key, state attribute, lines before.
_COMMAND_CONFIRMS_080B00D8: dict[str, tuple[str, str, tuple[str, ...]]] = {
    'rest_confirm_080b0138': ('cli_080b0138', 'gba_rest_confirm_080b0138', ()),
    'confirm_080b00d8': ('cli_080b00d8', 'gba_reward_confirm_080b00d8', ('cli_08060274',)),
    'preselect_suggest_080b00d8': ('cli_080d7508', 'gba_preselect_suggest_confirm_0801ea44', ('cli_08099aa4', 'cli_08094b10', 'cli_0801e84c')),
    'area_confirm_080b00d8': ('cli_080d727c', 'gba_area_confirm_080b00d8', ()),
    'visit_confirm_080b00d8': ('cli_080f95c8', 'gba_visit_confirm_080b00d8', ()),
    'recruit_confirm_080b0138': ('cli_080b0138', 'gba_recruit_confirm_080b0138', ()),
    'recruit_gold_confirm_080b00d8': ('cli_080b00d8', 'gba_recruit_gold_confirm_080b00d8', ()),
    'recruit_attempt_confirm_080b00d8': ('cli_0801efe4', 'gba_recruit_attempt_confirm_080b00d8', ('cli_0807732c',)),
    'search_confirm_080b00d8': ('cli_0801efe4', 'gba_search_confirm_080b00d8', ('cli_0807732c',)),
    'alms_confirm_080b00d8': ('cli_0801efe4', 'gba_alms_confirm_080b00d8', ('cli_0807732c',)),
    'policy_cancel_confirm_080b0138': ('cli_080b0138', 'gba_city_policy_cancel_confirm_080b0138', ()),
    'move_all_080b00d8': ('cli_080f3bd8', 'gba_move_all_confirm_080b00d8', ()),
    'move_prisoner_080b00d8': ('cli_080f3bf8', 'gba_move_prisoner_confirm_080b00d8', ()),
    'move_final_080b00d8': ('cli_0801efe4', 'gba_move_final_confirm_080b00d8', ('cli_0807732c',)),
    'move_part_080b00d8': ('cli_080f3c0c', 'gba_move_final_confirm_080b00d8', ()),
    'transport_final_080b00d8': ('cli_0801efe4', 'gba_transport_final_confirm_080b00d8', ('cli_0807732c',)),
    'train_confirm_080b00d8': ('cli_0801efe4', 'gba_train_confirm_080b00d8', ('cli_0807732c',)),
    'manufacture_confirm_080b0138': ('cli_080b0138', 'gba_manufacture_confirm_080b0138', ('cli_08094ac8',)),
    'spy_confirm_080b0138': ('cli_080b0138', 'gba_spy_confirm_080b0138', ()),
    'merchant_confirm_080b00d8': ('cli_0801efe4', 'gba_merchant_confirm_080b00d8', ('cli_0807732c',)),
    'ruler_delegate_080b0138': ('cli_080b0138', 'gba_ruler_confirm_080b0138', ()),
    'ruler_direct_080b0138': ('cli_080b0138', 'gba_ruler_confirm_080b0138', ()),
    'ruler_city_080b0138': ('cli_080b0138', 'gba_ruler_confirm_080b0138', ()),
    'ruler_city_080b00d8': ('cli_080b00d8', 'gba_ruler_confirm_080b00d8', ()),
    'ruler_wander_080b00d8': ('cli_080b00d8', 'gba_ruler_confirm_080b00d8', ()),
    'ruler_tantou_080b00d8': ('cli_080b00d8', 'gba_ruler_confirm_080b00d8', ()),
    'ruler_disposal_080b00d8': ('cli_080b00d8', 'gba_ruler_confirm_080b00d8', ('cli_08072e14',)),
    'ruler_appoint_080b00d8': ('cli_080b00d8', 'gba_ruler_confirm_080b00d8', ()),
    'diplomacy_joint_cancel_080b00d8': ('cli_080b00d8', 'gba_diplomacy_joint_cancel_080b00d8', ()),
    'diplomacy_condition_080b00d8': ('cli_080b00d8', 'gba_diplomacy_confirm_080b00d8', ()),
    'diplomacy_negotiate_080b00d8': ('cli_0801efe4', 'gba_diplomacy_negotiate_confirm_080b00d8', ('cli_0807732c',)),
    'prisoner_return_080b00d8': ('cli_080b00d8', 'gba_prisoner_confirm_080b00d8', ()),
    'prisoner_exchange_080b0138': ('cli_080b00d8', 'gba_prisoner_exchange_confirm_080b0138', ()),
}

# Numbers, `0x080B1064`: prompt key, lowest value, highest value or its key, state attribute.
_COMMAND_AMOUNTS_080B1064: dict[str, tuple[str, int, int | str, str]] = {
    'amount_080b1064': ('cli_080f6024', 1, 'max_0809b5d4', 'gba_reward_gold_080b1064'),
    'alms_amount_080b1064': ('cli_080f57e4', 1, 'max_080b1064', 'gba_alms_amount_080b1064'),
    'recruit_gold_amount_0801ad30': ('cli_0801ad30', 1, 'max_0806ac84', 'gba_recruit_gold_amount_0801ad30'),
    'policy_amount_080b1064': ('cli_08077c38', 0, 'max_080b1064', 'gba_city_policy_amount_080b1064'),
    'move_packet_080b1064': ('cli_08095c84', 0, 'max_080b1064', 'gba_move_packet_amount_080b1064'),
    'transport_packet_080b1064': ('cli_08095c84', 0, 'max_080b1064', 'gba_transport_packet_amount_080b1064'),
    'conscript_amount_080b1064': ('cli_080f4208', 1, 'max_080b1064', 'gba_conscript_amount_080b1064'),
    'train_months_080b1064': ('cli_080f4250', 1, 'max_080b1064', 'gba_train_months_080b1064'),
    'manufacture_qty_080b1064': ('cli_080f432c', 1, 'max_080b1064', 'gba_manufacture_qty_080b1064'),
    'spy_months_080b1064': ('cli_080f3b10', 1, 'max_080b1064', 'gba_spy_months_080b1064'),
    'merchant_qty_080b1064': ('cli_080f8114', 1, 'max_080b1064', 'gba_merchant_qty_080b1064'),
    'diplomacy_years_080b1064': ('cli_080f67cc', 1, 5, 'gba_diplomacy_years_choice_080b1064'),
    'prisoner_payment_0801ad30': ('cli_080d716c', 1, 'max_080b1064', 'gba_prisoner_payment_0801ad30'),
}

# What a player may type for the cancel key wherever a number or a cell is asked for.
_BACK_WORDS = ('b', 'back', 'cancel', '取消', '返回', '戻る')

# Submenus of `0x08019850` by the cell of the command menu.
_COMMAND_SUBMENUS_08019850: dict[int, tuple[str, tuple[str, ...]]] = {
    0: ('軍事', GBA_MENU_WORDS_081F7234[0x01]),
    1: ('人事', GBA_MENU_WORDS_081F7234[0x02]),
    3: ('商人', GBA_MENU_WORDS_081F7234[0x04]),
    4: ('計略', GBA_MENU_WORDS_081F7234[0x05]),
    5: ('外交', GBA_MENU_WORDS_081F7234[0x03]),
    6: ('君主', GBA_MENU_WORDS_081F7234[0x07]),
    8: ('助言', GBA_MENU_WORDS_081F7234[0x06]),
    10: ('機能', GBA_MENU_WORDS_081F7234[0x08]),
}


def _submenu_08019850(state: GameState, choice: int) -> tuple[str, tuple[str, ...]]:
    title, names = _COMMAND_SUBMENUS_08019850[choice]
    return title, system_menu.rows_080eae20(state) if choice == 10 else names


# the pages 1 and 3 of the picture 0x08272380 have room for one sign of each word of the page 0x080C1AC8
_WORDS_08272380 = {
    '人': '人口', '開': '開発', '治': '治水', '糧': '兵糧', '商': '商業', '民': '民忠', '技': '技術',
    '馬': '軍馬', '強': '強弩', '衝': '衝車', '連': '連弩', '石': '発石',
}


# The keys of the pages 0x080010CC; B is the way back.
_PAGE_KEYS_080010CC = {'A': '次へ', 'L/R': '別のページ', 'B': '戻る'}

# Questions in the middle of another turn that show a list: text key, rows key, key of the answer inside a row.
_PLAYER_LISTS: dict[str, tuple[str, str, str | None]] = {
    'month_pick_080af800': ('cli_080af800', 'picker_rows_080af800', None),
    'player_city_0801bbbc': ('cli_0801bbbc', 'picker_rows_0801bbbc', 'city'),
    'player_city_080afa4c': ('cli_080afa4c', 'picker_rows_080afa4c', 'city'),
    'player_officer_080af800': ('cli_080af800', 'picker_rows_080af800', None),
    'player_officers_080af768': ('cli_080af768', 'picker_rows_080af768', None),
    'player_force_080afb44': ('cli_080afb44', 'picker_rows_080afb44', None),
}

# Yes or no of `0x080A02C0` and `0x080A12B4`: the state attribute of the answer.
_DIPLOMACY_QUESTIONS_080A02C0 = {
    'diplomacy_condition_accept_080b00d8': 'gba_diplomacy_condition_confirm_080b00d8',
    'diplomacy_offer_080b0138': 'gba_diplomacy_offer_confirm_080b0138',
    'diplomacy_propose_080b00d8': 'gba_diplomacy_propose_confirm_080b00d8',
    'diplomacy_quit_080a128c': 'gba_diplomacy_quit_confirm_080a128c',
}

# The answer to each question of the command loop stands in this state attribute.
ANSWER_FIELDS_08019658: dict[str, str] = {
    'choice_080c6478': 'gba_menu_choice_080c609c',
    'submenu_080c6478': 'gba_submenu_choice_080c609c',
    **{branch: row[4] for branch, row in _COMMAND_LISTS_08019658.items()},
    **{branch: row[2] for branch, row in _COMMAND_MENUS_08019658.items()},
    **{branch: row[2] for branch, row in _COMMAND_MARKS_080AF768.items()},
    **{branch: row[1] for branch, row in _COMMAND_CONFIRMS_080B00D8.items()},
    **{branch: row[3] for branch, row in _COMMAND_AMOUNTS_080B1064.items()},
    'diplomacy_condition_menu_080c6478': 'gba_diplomacy_condition_choice_080c6478',
    'diplomacy_condition_amount_080b1064': 'gba_diplomacy_condition_amount_080b1064',
    'diplomacy_condition_item_0801c5a4': 'gba_diplomacy_condition_item_0801c5a4',
    **_DIPLOMACY_QUESTIONS_080A02C0,
}


def _banner_080c81cc(state: GameState, city: int, force: str = '') -> str:
    """The month, and the city with the sign of its state."""
    date = bytes(state.gba_scenario_header_raw)  # 0x0201345C: year, month
    sign = ''  # the signs EBFA, EBFB and EBF9 of 0x080C81CC
    if _gba_city_delegated_080abc90(state, city):
        sign = '委任 %s  ' % ('内政' if _gba_delegate_mode_080aa6d4(state, city) == 2 else '軍事')
    elif _gba_city_blocked_080aa790(state, city):
        sign = '交戦中  '
    return panel_text('place', form_text('%d年%d月  %s%s%s') % (
        int.from_bytes(date[:2], 'little'), date[2], force, sign, _gba_city_name_shift_jis_080aa960(city),
    ))


def _place_0801a2c4(state: GameState) -> str:
    """The month, the force and the city whose command is asked for."""
    force = _gba_force_name_08061ccc(state, state.gba_strategic_com_current_force_byte_0201069c)
    city = state.gba_strategic_com_current_city_byte_020101b8
    return _roving_banner_0801a508(state) if city == 0xFF else _banner_080c81cc(state, city, force + '  ')  # 0x080C89F6: no city, nothing of it is drawn


def _roving_banner_0801a508(state: GameState) -> str:
    """The month and the force without a city."""
    force = _gba_force_name_08061ccc(state, state.gba_strategic_com_current_force_byte_0201069c)
    date = bytes(state.gba_scenario_header_raw)  # 0x0201345C: year, month
    return panel_text('place', form_text('%d年%d月  %s') % (int.from_bytes(date[:2], 'little'), date[2], force))


def _city_window_080c89ec(detail: dict, city: int, fighting: int) -> str:
    """What `0x080C89EC` has drawn for the city: one of four pages, or both armies of a battle that goes on; or nothing."""
    if fighting:
        return str(detail['cli_080c87f0']) if detail.get('city_080c87f0') == city else ''
    if detail.get('city_080c84d4') != city:
        return ''
    names = form_text('君主 %s  太守 %s  軍師 %s\n') % tuple(detail['cli_080c7dc4'])
    page = detail['page_080c84d4']
    if page not in (1, 2, 3):
        return panel_text('city_window', names + (
            f"金 {detail['gold_080a8564']}  入 {detail['gold_in_080ab3d4']}  出 {detail['gold_out_080ab640']}  "
            f"兵糧 {detail['food_080a8644']}  入 {detail['food_in_080ab540']}  出 {detail['food_out_080ab754']}"
        ))
    cells = detail[('cli_080c7e88', 'cli_080c7f68', 'cli_080c800c')[page - 1]]
    return panel_text('city_window', names + '  '.join('%s %d' % (
        _WORDS_08272380.get(cells[at], cells[at]), cells[at + 1],
    ) for at in range(0, len(cells), 2)))


def _city_policy_0807812c(state: GameState, detail: dict) -> str:
    """The four lines of `0x08077980`: the city's value, the money of each month and the two officers."""
    lines = []
    for row in detail['cli_0807812c']:
        item = dict(row)
        value = gba_city_report_level_080aac68(state, detail['city_020133a8'], item['domain'])
        lines.append(form_text('%s %d  投資 %d  担当 %s  %s') % (item['name'], value, item['investment'], *item['officers'][:2]))
    return panel_text('city_policy', join_texts('\n', lines))


def _lines_before(state: GameState, detail: dict) -> tuple[str, ...]:
    """What stands on the screen above the question of a command."""
    branch = str(detail.get('branch', ''))
    tables = (_COMMAND_LISTS_08019658, _COMMAND_MENUS_08019658, _COMMAND_MARKS_080AF768, _COMMAND_CONFIRMS_080B00D8)
    keys = ('cli_0809af78',) if branch in _COMMAND_AMOUNTS_080B1064 else next((table[branch][-1] for table in tables if branch in table), ())
    if branch == 'info_event_080c6478' and not detail['marked_cities_080c5174']:
        return (panel_text('event_cities', '%s：なし' % detail['cli_080c5174']),)  # no mark on the map
    lines: list[str] = []
    for key in keys:
        shown = detail.get(key) or ()
        lines += shown if isinstance(shown, tuple) else (shown,)
    if branch == 'policy_080c6478':
        lines.append(_city_policy_0807812c(state, detail))
    if branch == 'info_city_page_080c6478' and 'cli_08021c84' in detail:  # drawn once for a city, 0x080C5466
        lines.append(_banner_080c81cc(state, detail['city_080c5390']))
    return tuple(lines)


def _named(rows, answer: str | None = None) -> tuple[tuple[int, str], ...]:
    """The rows of a list as the log keeps them: the answer each of them gives, and its name."""
    rows = [dict(row) for row in rows]
    return tuple((index if answer is None else row[answer], row.get('name', row.get('label'))) for index, row in enumerate(rows))


def question_of(state: GameState, detail: dict) -> Question:
    """What a stop of a running game asks, for the log; the state is that of the moment before the answer."""
    branch, stop = str(detail.get('branch', '')), detail.get('stop_addr', 0)
    before = _lines_before(state, detail)
    if branch == 'choice_080c6478':
        city = state.gba_strategic_com_current_city_byte_020101b8
        window = _city_window_080c89ec(detail, city, _gba_city_blocked_080aa790(state, city))
        return Question(
            'row', 'コマンド', rows=(*detail['cli_08019658'], (0xFFFF, '休養')),
            before=(_place_0801a2c4(state), *((window,) if window else ())),
        )
    if branch == 'submenu_080c6478':
        title, names = _submenu_08019850(state, detail['choice_080c609c'])
        return Question('row', title, rows=tuple(enumerate(names)))
    if branch in _COMMAND_LISTS_08019658:
        title, prompt, rows, answer = _COMMAND_LISTS_08019658[branch][:4]
        return Question('row', detail[prompt], title, _named(detail[rows], answer), before=before)
    if branch in _COMMAND_MENUS_08019658:
        title, rows = _COMMAND_MENUS_08019658[branch][:2]
        cells = detail[rows] if isinstance(rows, str) else rows
        if rows == 'cli_080010cc':
            cells = [(value, _PAGE_KEYS_080010CC[key]) for value, key in cells]
        return Question('row', title, rows=tuple((int(row[0]), row[1]) for row in cells), before=before)
    if branch in _COMMAND_MARKS_080AF768:
        title, prompt = _COMMAND_MARKS_080AF768[branch][:2]
        return Question('rows', detail[prompt], title, _named(detail['picker_rows_080af768']), before=before)
    if branch in _COMMAND_CONFIRMS_080B00D8:
        return Question('yes_no', detail[_COMMAND_CONFIRMS_080B00D8[branch][0]], before=before)
    if branch in _COMMAND_AMOUNTS_080B1064:
        prompt, low, high, _attr = _COMMAND_AMOUNTS_080B1064[branch]
        highest = detail[high] if isinstance(high, str) else high
        return Question('amount', detail[prompt], before=before, low=low, high=max(low, highest))
    if branch in ('player_agrees_080b00d8', 'month_choice_080b00d8', *_DIPLOMACY_QUESTIONS_080A02C0):
        return Question('yes_no', detail['cli_080b00d8'])
    if branch == 'player_menu_080c6478' and stop == 0x080199F8:
        rows = (*enumerate(detail['menu_080c6478']), (0xFFFF, '休養'))
        return Question('row', 'コマンド', rows=rows, before=(_roving_banner_0801a508(state), detail['title_080c6478']))
    if branch in ('player_menu_080c6478', 'player_picks_080c6478', 'council_seat_080c6478'):
        text = {'player_picks_080c6478': '選択', 'council_seat_080c6478': '評定'}.get(branch) or detail['title_080c6478']
        if stop == 0x0802C908:  # the attacks of a unit: the ROM shows its lines alone
            text = 'コマンド'
        return Question('row', text, rows=tuple(enumerate(detail['menu_080c6478'])), closed=tuple(detail.get('closed_080c6478', ())))
    if branch in _PLAYER_LISTS:
        text, rows, answer = _PLAYER_LISTS[branch]
        return Question('rows' if branch == 'player_officers_080af768' else 'row', detail[text], rows=_named(detail[rows], answer))
    if branch == 'player_amount_080b1064':
        return Question('amount', detail['cli_080b1064'], low=detail['low_080b1064'], high=detail['high_080b1064'])
    if branch == 'player_cell':
        shown = (*detail['map_lines'], '', *detail['unit_lines'], '', *detail['offer_lines'])
        return Question('cell', detail['cli_cell'], rows=((0xFFFE, 'セーブ・ロード'),) if detail['can_start'] else (), field=shown)
    if branch == 'diplomacy_condition_menu_080c6478':
        rows = _named(detail['condition_rows_080c6478'], 'choice' if 'choice' in dict(detail['condition_rows_080c6478'][0]) else None)
        return Question('row', detail['cli_080a02c0'], '外交', rows, before=(detail['cli_0809d8f4'],) if detail.get('cli_0809d8f4') else ())
    if branch == 'diplomacy_condition_amount_080b1064':
        return Question('amount', detail['cli_080d716c'], low=1, high=max(1, detail['max_080b1064']))
    if branch == 'diplomacy_condition_item_0801c5a4':
        return Question('row', detail['cli_080f72d4'], '外交', _named(detail['item_rows_0801c5a4']))
    raise ValueError(f'0x{stop:08X} asks {branch}, which the log does not know')


def sure_of(detail: dict, row: int) -> Question | None:
    """The yes or no ``0x080B0138`` that follows the choice of a row in the list of ``0x08065DDA``; its "no" asks for the row again."""
    if str(detail.get('branch', '')) != 'month_pick_080af800':
        return None
    sentence = dict(detail['picker_rows_080af800'][row])['cli_080b0138']
    return Question('yes_no', sentence) if sentence else None


class SangokushiGame:
    """One console session: titles and games follow each other in the same memory."""

    def __init__(self, play_log: PlayLog | None = None):
        self.state: Optional[GameState] = None
        self.play_log = play_log  # written from the first month of a game to its end
        self._log: PlayLog | None = None  # the same while a game runs
        self.running = True
        self._chosen_080c6478 = None  # the last page of the army editor and the line chosen there
        self._window_0202261c = None, ''  # whose window of a city is on the screen, and its lines
        self._watch_until = None  # the month up to which a world without a player runs without a question

    def run(self):
        """Main entry point: the cartridge is put in, then the title and the games follow each other."""
        path = cartridge_save.SAVE_PATH
        try:
            cartridge_save.insert(cartridge_save.Cartridge(path))
        except (OSError, ValueError) as wrong:
            print(f"  {t('save.cartridge_unreadable', path=path, error=wrong)}")
            return
        try:
            self._title_screen()
        except KeyboardInterrupt:
            print(f"\n\n  {t('message.interrupted')}")
        except EOFError:
            print(f"\n\n  {t('message.input_ended')}")

    # ================================================================
    # Title Screen & Setup
    # ================================================================

    def _opening_08079f84(self):
        """The lines of the opening before the title, painted in the pictures ``2`` and ``0x0E..0x1B`` of ``0x08285430``."""
        print()
        for key in (
            "opening.1", "opening.2", "opening.3", "opening.4", "opening.5", "opening.6", "opening.7", "opening.8",
            "opening.9", "opening.10", "opening.11", "opening.12", "opening.13", "opening.14", "opening.15",
        ):
            print("  " + t(key).replace("\n", "\n  "))

    def _title_screen(self):
        """The title root `0x08089C3C`; a game that is over comes back here (`0x0807F47E`).

        Its rows work in the memory `self.state`, which stays when a row leads back here (`0x08089C5C`).
        The language and the way out of the program are rows of the command line.
        """
        opening = True
        self._enter_title_08089c3c()
        while self.running:
            clear_screen()
            if opening:
                self._opening_08079f84()
                opening = False
            print()
            print("  " + "=" * 50)
            print("  " + t("title.name").center(50))
            print("  " + t("title.subtitle").center(50))
            print("  " + "=" * 50)
            print()
            print("  " + t("title.copyright").center(50))
            print("  " + t("title.disclaimer").center(50))
            print()

            options = list(zip(('new', 'load', 'register'), map(rom_line, system_menu.title_rows_08089d98())))
            options.append(('duels', t('title.duels')))
            options.append(('language', f"{t('menu.language_multilingual')} ({t(LANGUAGE_NAMES[get_language()])})"))
            options.append(('quit', t('menu.quit')))

            choice = display_menu(t("menu.main"), options, show_back=False)

            if choice == 'quit':
                self.running = False
                return
            if choice == 'language':
                self._language_screen()
                continue
            if choice == 'register':
                self._registered_officers_0808458c()
                continue
            if choice == 'duels':
                self._single_combats_o6_5d18()
                continue
            self._watch_until = None
            if self._load_screen() if choice == 'load' else self._new_game_08089c8e():
                self._enter_title_08089c3c()

    def _enter_title_08089c3c(self) -> None:
        """The memory behind the title: that of the game that is over, or of a cold start, with the registered people of the cartridge."""
        if self.state is None:
            self.state = cartridge_save.boot_state()
        else:
            title_global_08089ad8(self.state, read_global_runtime_template_02013500())
        cartridge_save.title_08089c3c(self.state)

    def _registered_officers_0808458c(self) -> None:
        """Row 2 of the title: the editor of the registered people; L and R held down on the way in remove all of them."""
        picked = display_menu(rom_line('新武将を登録する'), [
            ('0', t('register.open')), (str(registered_officers.CLEAR_KEYS), t('register.clear')),
        ])
        if picked == 'back':
            return
        with gba_player_console(self._answer_player_question):
            registered_officers.registered_officers_0808458c(self.state, int(picked))
        self._show_command_lines_080b1540({})

    def _single_combats_o6_5d18(self) -> None:
        """The row of the title that only the Power-Up Kit has. Its people live in a memory of their own; the word of the random numbers goes on."""
        title, self.state = self.state, expansion_duels.hall_o1_0512(self.state)
        try:
            with gba_player_console(self._answer_player_question):
                expansion_duels.single_combats_o6_5d18(self.state, title)
            self._show_command_lines_080b1540({})
        finally:
            title.gba_rng_seed_word_020111bc = self.state.gba_rng_seed_word_020111bc
            self.state = title

    def _language_screen(self):
        """The languages, each under its own name, so that a player finds his own whatever language the game speaks."""
        title = t("menu.language_multilingual")
        options = language_options()
        while True:
            clear_screen()
            print_header(title)
            print()
            print(f"  [{title}]")
            print_separator('-', 40)
            for index, (_code, label) in enumerate(options, 1):
                print(f"  {index}. {label}")
            print(f"  0. {t('menu.back')}")
            print()
            try:
                choice = input(f"  {t('menu.choice_prompt')}> ").strip()
            except EOFError:
                return
            if choice == '0':
                return
            try:
                index = int(choice) - 1
            except ValueError:
                index = -1
            if 0 <= index < len(options):
                unwritten = choose_language(options[index][0])
                display_message(t("message.language_not_kept", error=unwritten) if unwritten else t("message.language_changed"))
                wait_for_key()
                return
            print(f"  {t('menu.invalid_choice')}")
            wait_for_key()

    def _new_game_08089c8e(self) -> bool:
        """Row 0 of the title: the pages of a new game and the game itself; False when the player goes back to the title.

        Before the scenario the player says whether the game has what only the Power-Up Kit has; the cartridge does not ask this.
        """
        expansion = display_menu(t('expansion.title'), [('off', t('expansion.off')), ('on', t('expansion.on'))])
        if expansion == 'back':
            return False
        with gba_player_console(self._answer_player_question, self._held_keys_08018f74, self._month_begins_08062f34):
            ready = new_game.new_game_08089820(self.state, expansion == 'on')
        self._show_command_lines_080b1540({})
        if not ready:
            return False
        self._log = self.play_log
        while str((detail := self._resume_new_game_08089c9c()).get('branch', '')) == 'start_pending_080b156c':
            display_rom_message(str(detail['prompt']))
            wait_for_key()
            self.state.gba_start_confirm_080b156c = 0
        self._run_command_loop_08019b4c(detail)
        wait_for_key()
        return True

    def _load_screen(self) -> bool:
        """Row 1 of the title, `0x08089CBE`: the saved game goes on in the same main loop as a new one; False when nothing was loaded."""
        with gba_player_console(self._answer_player_question, self._held_keys_08018f74, self._month_begins_08062f34):
            loaded = system_menu.title_load_08089cbe(self.state)
            if loaded:
                self._log = self.play_log
                detail = gba_loaded_game_resume_0807f4ac(self.state)
        if not loaded:
            if self._show_command_lines_080b1540({}):
                wait_for_key()
            return False
        self._run_command_loop_08019b4c(detail)
        wait_for_key()
        return True

    def _read_amount_080b1064(self, label: str, low: int, high: int) -> int:
        """Wait for a number between the limits; ``0x080B1064`` returns ``0xFFFF`` for the cancel key."""
        back = '0' if low > 0 else 'b'
        while True:
            text = input(f"  {rom_line(label)} ({low}-{high}, {back}={t('menu.back')})> ").strip()
            if text.lower() in (back, *_BACK_WORDS):
                return 0xFFFF
            if text.isdecimal() and int(text) < 10 ** len(str(high)) and low <= int(text) & 0xFFFF <= high:
                return int(text) & 0xFFFF  # 0x080B0768 reckons the digits of the box in a halfword
            print(f"  {t('prompt.amount_range', low=low, high=high)}")

    def _resume_new_game_08089c9c(self) -> dict:
        """Run the first month and the turns before the player's, with their sentences and questions."""
        with gba_player_console(self._answer_player_question, self._held_keys_08018f74, self._month_begins_08062f34):
            detail = gba_new_game_resume_08089c9c(self.state)
        self._show_command_lines_080b1540({'cli_lines_08062ea0': detail.pop('cli_lines_08062ea0', ())})
        return detail

    def _show_command_lines_080b1540(self, detail: dict) -> int:
        """Print what the native boxes said since the last question, each sentence once; the number of sentences."""
        lines = shown_lines(self.state, detail)
        for line in lines:
            display_rom_message(str(line))
        if self._log is not None:
            self._log.hear(self.state, lines)
        return len(lines)

    def _pick_many_080af768(self, title: str, detail: dict, *, can_be_none: bool = False):
        """Mark up to `limit_080af768` rows; a tuple of row numbers, or 0xFFFF and the marked rows for the cancel key.

        Only a list of the expansion ``can_be_none``: 決定 is there without a mark.
        """
        header, rows = self._officer_table_080af594(detail['picker_rows_080af768'])
        limit = detail['limit_080af768']
        marked: list[int] = []
        while True:
            print(f"\n  {t('prompt.mark_rows', limit=limit)}")
            picked = self._pick_row_080ae62c(
                title, ['%s %s' % ('*' if index in marked else ' ', name) for index, name in enumerate(rows)],
                header='  ' + header if header else '', done=can_be_none or bool(marked),
            )
            if picked == 'back':
                return (0xFFFF, *marked)
            if picked == 'done':
                return tuple(marked)
            index = int(picked)
            if index in marked:
                marked.remove(index)
            elif len(marked) < limit:
                marked.append(index)

    def _pick_row_080ae62c(self, title: str, texts: list[str], *, header: str = '', show_back: bool = True, done: bool = False) -> str:
        """What the player presses in the open officer list: the number of a row, 'back', or 'done' for 決定.

        The key s is SELECT (`0x080AEFE8`): it sorts the list by one of the columns its caller offers.
        """
        while True:
            listed = self.state.gba_officer_list_080af594
            options = [(str(row), texts[row]) for row in (listed['order'] if listed['officers'] else range(len(texts)))]  # blank lines
            if done:
                options.append(('done', '  ' + rom_line('決定')))
            picked = display_menu(
                rom_line(title), options, show_back=show_back, header=header, sort=rom_line('並替') if listed['columns'] else '',
            )
            if picked != 'sort':
                return picked
            line = display_rom_menu('並替', [
                (str(line), _LIST_HEADINGS_080AEC0C[column]) for line, column in enumerate(listed['columns'])
            ])
            if line != 'back':
                gba_list_sort_080aec0c(self.state, int(line))

    def _answer_command_menu_08019658(self, detail: dict) -> None:
        """Ask for a command. The cancel key of the native menu is the `休養` row; the key R turns the window of the city."""
        display_rom_message(_place_0801a2c4(self.state))
        city = self.state.gba_strategic_com_current_city_byte_020101b8
        fighting = _gba_city_blocked_080aa790(self.state, city)
        place = (
            self.state.gba_strategic_com_current_force_byte_0201069c, city, bytes(self.state.gba_scenario_header_raw)[:4], fighting,
        )
        lines = _city_window_080c89ec(detail, city, fighting)
        if lines:
            self._window_0202261c = place, lines
        options = [(str(cell), str(name)) for cell, name in detail['cli_08019658']]
        options.append((str(0xFFFF), '休養'))
        if not fighting:  # 0x080C87F0 has one page only
            options.append(('page', '都市の数値の次ページ'))
        while True:
            if self._window_0202261c[0] == place:  # the window stays until it is drawn again
                display_rom_message(self._window_0202261c[1])
            picked = display_rom_menu('コマンド', options, show_back=False)
            if picked != 'page':
                break
            self._window_0202261c = place, _city_window_080c89ec(_gba_turn_city_page_080d0730(self.state, city), city, fighting)
            if self._log is not None:
                self._log.hear(self.state, (self._window_0202261c[1],))
        self.state.gba_menu_choice_080c609c = int(picked)

    def _ruler_08061ccc(self, force: int) -> str:
        return rom_line(_gba_force_name_08061ccc(self.state, force))

    def _pick_roving_command_0801a508(self, detail: dict) -> int:
        """The month, the panel of a force without a city and its commands; the cancel key is the `休養` row."""
        display_rom_message(_roving_banner_0801a508(self.state))
        display_rom_message(str(detail['title_080c6478']))
        options = [(str(index), str(name)) for index, name in enumerate(detail['menu_080c6478'])]
        return int(display_rom_menu('コマンド', [*options, (str(0xFFFF), '休養')], show_back=False))

    def _officer_table_080af594(self, rows) -> tuple[str, list[str]]:
        """The open officer list: the cells `0x080AD67C` writes for the columns of its caller (`0x080ADC04`)."""
        rows = [dict(row) for row in rows]
        if not all('id' in row for row in rows):
            return '', [rom_line(str(row['name'] if 'name' in row else row['label'])) for row in rows]
        columns = self.state.gba_officer_list_080af594['columns']
        table = [tuple(rom_line(name) for name in ('名前', *(_LIST_HEADINGS_080AEC0C[column] for column in columns)))]
        for row in rows:
            officer = row['id']
            loyalty = _gba_officer_field_08008b60(self.state, officer, 5)
            rest = [_gba_shown_field_08008c3c(self.state, officer, field) for field in (0, 1, 2, 3, 4, 0x1B, 0x1C, 0x1D, 0x1E)]
            post = _gba_officer_class_0800b6e8(self.state, officer)
            age, served = _gba_age_08008a30(self.state, officer), _gba_service_080070b0(self.state, officer)
            if post in (0, 11, 5, 10):  # 0x080AD59C..0x080AD5E2
                loyalty = served = 0xFF
            numbers = ['---' if value == 0xFF else str(value) for value in (loyalty, age, served, *rest[:5])]
            cells = (rom_line(_gba_info_rom_ptr_text(0x081E1C54, post)), *numbers, *('○' if value else '×' for value in rest[5:]))
            table.append((rom_line(str(row['name'])), *(cells[column] for column in columns)))
        widths = [max(_display_width(row[at]) for row in table) for at in range(len(table[0]))]
        lines = [
            '  '.join(_pad_display(text, width) if column < 1 or column > 8 else _rpad_display(text, width)
                      for column, text, width in zip((-1, *columns), row, widths)).rstrip()
            for row in table
        ]
        return lines[0], lines[1:]

    def _ruler_table_080c33c8(self, rows) -> tuple[str, list[str]]:
        """The list of rulers of `0x080C4FB4`: the cells `0x080C2EC0` writes under the headings `0x081F94F8`."""
        current = self.state.gba_strategic_com_current_force_byte_0201069c
        table = [tuple(rom_line(name) for name in ('君主', '敵対', '同盟', '所在'))]
        for row in rows:
            force = row['id']
            head = gba_force_valid_word_080609b0(self.state, force)
            relation, pact, place = '---', '------', '----'  # 0x080FF364, 0x080FF388, 0x080FF27C
            if head != 0xFFFF:  # 0x080C2D74
                if force != current:
                    enmity = gba_force_relation_raw_08060b34(self.state, force, current)
                    relation = '%3d' % enmity if enmity != 0xFF else relation  # 0x080C2F3A
                if force <= 0x14:
                    if force != current and not gba_force_status_gate_08061604(self.state, force):
                        months = gba_force_alliance_term_08061da0(self.state, current, force)
                        if months:
                            pact = rom_line(_gba_info_pact_080c1cf4(months))
                    city = _gba_officer_city_byte_08006dc8(self.state, head)
                    place = rom_line(_gba_city_name_shift_jis_080aa960(city)) if city != 0xFF else place
            name = _gba_officer_cli_name_08008034(self.state, head)  # 0x080C2EF2: 羌王, not 羌
            table.append((rom_line(name), relation, pact, place))
        widths = [max(_display_width(row[at]) for row in table) for at in range(4)]
        lines = ['  '.join(_pad_display(text, width) for text, width in zip(row, widths)).rstrip() for row in table]
        return lines[0], lines[1:]

    def _city_table_080c3de0(self, rows) -> tuple[str, list[str]]:
        """The list of cities of `0x080C50D8`: the ROM turns its four pages `0x081F9540` with left and right."""
        table = [tuple(rom_line(name) for name in (
            '都市', '太守', '金', '兵糧', '人口', '開発', '治水', '商業', '技術', '兵士', '訓練', '士気', '武将', '捕虜', '民忠', '在野',
        ))]
        for row in rows:
            city = dict(row)['city']
            governor = gba_city_representative_officer_080abd14(self.state, city)
            count = gba_city_resident_count_080aca08(self.state, city)
            value = lambda field: str(gba_city_report_level_080aac68(self.state, city, field))
            table.append((
                rom_line(str(dict(row)['name'])), rom_line(_gba_officer_cli_name_08008034(self.state, governor)) if governor != 0xFFFF else '',
                value(16), value(17), value(15) + '00', *(value(field) for field in (0, 1, 2, 3, 18, 7, 6)), str(count),
                str(gba_city_selector_count_wrapper_080d058c(self.state, 0x80, city)), value(5),
                str(gba_city_selector_count_wrapper_080d058c(self.state, 0x40, city)),
            ))
        widths = [max(_display_width(line[at]) for line in table) for at in range(len(table[0]))]
        lines = [
            '  '.join(_pad_display(text, width) if at < 2 else _rpad_display(text, width) for at, (text, width) in enumerate(zip(line, widths)))
            for line in table
        ]
        return lines[0], lines[1:]

    def _row_texts(self, rows) -> tuple[str, list[str]]:
        """The lines of a list: officers with their columns, cities with the owner the map shows in colour."""
        rows = [dict(row) for row in rows]
        if not all('city' in row for row in rows):
            return self._officer_table_080af594(rows)
        texts = []
        for row in rows:
            if row.get('gray'):  # 0x0801BB82: a city of the map without a colour
                texts.append('%s  ×' % rom_line(str(row['name'])))
                continue
            owner = gba_city_owner_force_080a8960(self.state, row['city'])
            texts.append('%s  %s' % (
                rom_line(str(row['name'] if 'name' in row else row['label'])),
                t('fieldmap.army', name=self._ruler_08061ccc(owner)) if 0 <= owner < 0xFF else t('map.empty'),
            ) + ('  ' + t('picker.works_short') if row.get('works_short') else ''))
        return '', texts

    def _answer_command_08019658(self, detail: dict) -> bool:
        """Ask the question the command loop stopped at; False when it is not a question or stays open."""
        branch = str(detail.get('branch', ''))
        if branch == 'choice_080c6478':
            self._answer_command_menu_08019658(detail)
            return True
        for line in _lines_before(self.state, detail):
            display_rom_message(str(line))
        if branch == 'submenu_080c6478':
            title, names = _submenu_08019850(self.state, detail['choice_080c609c'])
            picked = display_rom_menu(title, [(str(index), name) for index, name in enumerate(names)])
            self.state.gba_submenu_choice_080c609c = 0xFFFF if picked == 'back' else int(picked)
            return True
        if branch in _COMMAND_LISTS_08019658:
            title, prompt, rows_key, answer, attr, cancel, _before = _COMMAND_LISTS_08019658[branch]
            display_rom_message(str(detail[prompt]))
            if branch == 'diplomacy_force_080afb44':
                header, texts = self._ruler_table_080c33c8(detail[rows_key])
            elif branch == 'info_land_city_080c50d8':
                header, texts = self._city_table_080c3de0(detail[rows_key])
            elif branch == 'preselect_suggest_080c6478':  # 0x0801EB54: a menu of two names, no officer list is open
                header, texts = '', [rom_line(row['name']) for row in detail[rows_key]]
            else:
                header, texts = self._row_texts(detail[rows_key])
            if rows_key == 'picker_rows_080af800':
                picked = self._pick_row_080ae62c(title, texts, header=header)
            else:
                picked = display_menu(rom_line(title), [
                    (str(index if answer is None else dict(row)[answer]), text)
                    for index, (row, text) in enumerate(zip(detail[rows_key], texts))
                ], header=header)
            setattr(self.state, attr, cancel if picked == 'back' else int(picked))
            return True
        if branch in _COMMAND_MENUS_08019658:
            title, rows, attr, cancel, _before = _COMMAND_MENUS_08019658[branch]
            cells = detail[rows] if isinstance(rows, str) else rows
            if rows == 'cli_080010cc':
                cells = [(value, _PAGE_KEYS_080010CC[key]) for value, key in cells if key != 'B']
            if branch == 'city_080190dc':
                picked = display_menu(rom_line(title), [(str(city), rom_line(text)) for city, text in cells], picture=self._country_map())
            else:
                picked = display_rom_menu(title, [(str(int(row[0])), str(row[1])) for row in cells])
            setattr(self.state, attr, cancel if picked == 'back' else int(picked))
            return True
        if branch in _COMMAND_MARKS_080AF768:
            title, prompt, attr, _before = _COMMAND_MARKS_080AF768[branch]
            display_rom_message(str(detail[prompt]))
            setattr(self.state, attr, self._pick_many_080af768(title, detail))
            return True
        if branch in _COMMAND_CONFIRMS_080B00D8:
            prompt, attr, _before = _COMMAND_CONFIRMS_080B00D8[branch]
            setattr(self.state, attr, 1 if confirm_rom(str(detail[prompt])) else 0)
            return True
        if branch in _COMMAND_AMOUNTS_080B1064:
            prompt, low, high, attr = _COMMAND_AMOUNTS_080B1064[branch]
            highest = detail[high] if isinstance(high, str) else high
            setattr(self.state, attr, self._read_amount_080b1064(str(detail[prompt]), low, max(low, highest)))
            return True
        return self._answer_diplomacy_terms_080a02c0(detail)

    def _country_map(self) -> list[str]:
        """The map of the command 地図: every city with the number to type and its ruler, a star before those of the player."""
        cities, player = [], self.state.gba_strategic_com_current_force_byte_0201069c
        for city in self.state.cities:
            owner, name = gba_city_owner_force_080a8960(self.state, city.id), rom_line(_gba_city_name_shift_jis_080aa960(city.id))
            label = f'{city.id + 1} {name}' if owner == 0xFF else f'[{city.id + 1} {name}: {rom_line(_gba_force_name_08061ccc(self.state, owner))}]'
            cities.append((city.x, city.y, '*' + label if owner == player != 0xFF else label))
        return [*map_lines(cities), '', t('map.legend')]

    def _pick_month_officer_080af800(self, detail: dict) -> int:
        """Choose from a list that has no way back; a "no" to the `0x080B0138` sentence asks again."""
        rows = [dict(row) for row in detail['picker_rows_080af800']]
        header, texts = self._row_texts(rows)
        while True:
            display_rom_message(str(detail['cli_080af800']))
            picked = int(self._pick_row_080ae62c('武将', texts, header=header, show_back=False))
            sure = sure_of(detail, picked)
            if sure is None or confirm_rom(sure.text):
                return picked
            if self._log is not None:
                self._log.ask(self.state, question_of(self.state, detail), picked)
                self._log.ask(self.state, sure, 0)

    def _pick_cell(self, detail: dict) -> int:
        """Take one of the offered cells, as `x,y` or by the mark of the unit on it."""
        cells = set(detail['cells'])
        marks = {str(mark).lower(): cell for mark, cell in dict(detail['mark_cells']).items()}
        print()
        for line in (*detail['map_lines'], '', *detail['unit_lines']):
            print(f"  {line}")
        display_rom_message(str(detail['cli_cell']))
        for line in detail['offer_lines']:
            print(f"      {line}")
        leave = ''
        if detail['can_leave']:
            leave = f", 0={t('fieldmap.finish' if detail['stop_addr'] == 0x0804C264 else 'menu.back')}"
        if detail['can_start']:
            leave += f", 1={t('fieldmap.save_load')}"
        while True:
            text = input(f"  {t('fieldmap.prompt')}{leave}> ").strip()
            if detail['can_leave'] and text.lower() in ('0', *_BACK_WORDS):
                return 0xFFFF
            if detail['can_start'] and text == '1':
                return 0xFFFE
            if text.lower() in marks:
                return marks[text.lower()]
            parts = text.replace('，', ' ').replace(',', ' ').split()
            if len(parts) == 2 and all(part.isdecimal() for part in parts) and int(parts[0]) < 20:
                cell = int(parts[0]) + 20 * int(parts[1])
                if cell in cells:
                    return cell
            print(f"  {t('fieldmap.wrong_cell')}")

    def _answer_player_question(self, detail: dict) -> int | None:
        """Answer a question that comes up inside another force's turn or a month; None leaves it open."""
        self._show_command_lines_080b1540(detail)
        question = question_of(self.state, detail) if self._log is not None else None
        answer = self._ask_player(detail)
        if question is not None and answer is not None:
            self._log.ask(self.state, question, answer)
            if (sure := sure_of(detail, answer)) is not None:
                self._log.ask(self.state, sure, 1)
        return answer

    def _ask_player(self, detail: dict) -> int | None:
        branch = str(detail.get('branch', ''))
        last, self._chosen_080c6478 = self._chosen_080c6478, None
        page = [str(line) for line in detail.get('page_lines') or ()]
        if detail.get('cities_0801b9f8'):  # the cities the ROM colours on the map
            page.append('  '.join(_gba_city_name_shift_jis_080aa960(city) for city in detail['cities_0801b9f8']))
        if page:  # the page beside a question
            display_rom_message(join_texts('\n', page))
        if branch == 'player_scenario_08089f28':
            picked = display_rom_menu(str(detail['title_08089f28']), [
                (str(index), str(name)) for index, name in enumerate(detail['scenarios_08089f28'])
            ])
            return 0xFFFF if picked == 'back' else int(picked)
        if branch == 'player_rulers_08088698':
            return self._pick_ruler_08088698([dict(row) for row in detail['rulers_08088698']])
        if branch == 'player_name_08086480':
            return self._enter_text(
                detail['cli_08086480'], bool(detail['can_leave']), registered_officers.name_bytes_08086480,
                'register.name_limit', 'register.name_wrong')
        if branch == 'player_reading_08086898':
            return self._enter_text(
                detail['cli_08086898'], bool(detail['can_leave']), registered_officers.reading_bytes_08086898,
                'register.reading_limit', 'register.reading_wrong')
        if branch == 'player_abilities':
            return self._spread_points_08081534(detail)
        if branch == 'player_face_0808fe3c':
            return self._pick_face_0808fe3c(detail)
        if branch == 'player_picks_080c6478':
            return int(display_rom_menu(
                '選択', [(str(index), str(name)) for index, name in enumerate(detail['menu_080c6478'])], show_back=False,
            ))
        if branch == 'council_seat_080c6478':
            picked = display_rom_menu('評定', [
                (str(index), str(name)) for index, name in enumerate(detail['menu_080c6478'])
            ])
            return 0xFFFF if picked == 'back' else int(picked)
        if branch == 'month_pick_080af800':
            return self._pick_month_officer_080af800(detail)
        if branch == 'player_city_0801bbbc':
            display_rom_message(str(detail['cli_0801bbbc']))
            _header, texts = self._row_texts(detail['picker_rows_0801bbbc'])
            picked = display_menu(rom_line('都市'), [
                (str(dict(row)['city']), text) for row, text in zip(detail['picker_rows_0801bbbc'], texts)
            ])
            return 0xFF if picked == 'back' else int(picked)
        if branch == 'player_city_080afa4c':
            display_rom_message(str(detail['cli_080afa4c']))
            header, texts = self._city_table_080c3de0(detail['picker_rows_080afa4c'])
            return int(display_menu(rom_line('都市'), [
                (str(dict(row)['city']), text) for row, text in zip(detail['picker_rows_080afa4c'], texts)
            ], show_back=False, header=header))
        if branch == 'player_menu_080c6478' and detail['stop_addr'] == 0x080199F8:
            return self._pick_roving_command_0801a508(detail)
        if branch == 'player_menu_080c6478':
            closed = set(detail['closed_080c6478'])
            names = [str(name) for name in detail['menu_080c6478']]
            page = detail['stop_addr'], str(detail['title_080c6478']), names
            if last is not None and last[0] == page:  # the ROM's editor just stays as it is
                display_message(t(last[1]))
            picked = display_rom_menu(page[1], sorted(
                ((str(index), name) for index, name in enumerate(names) if index not in closed),
                key=lambda row: page[0] in (0x080B8874, 0x080B8C98) and row[1] == '決定'))
            if picked == 'back':
                return 0xFFFF
            if page[0] == 0x080B8874 and names[int(picked)] == '決定':
                self._chosen_080c6478 = page, 'editor.no_leader'
            elif page[0] == 0x080B8C98:
                self._chosen_080c6478 = page, ('editor.no_men_left', 'editor.no_kind', 'editor.not_ready')[int(picked) % 3]
            return int(picked)
        if branch == 'player_amount_080b1064':
            return self._read_amount_080b1064(
                str(detail['cli_080b1064']), detail['low_080b1064'], detail['high_080b1064'])
        if branch == 'player_officer_080af800':
            header, texts = self._row_texts(detail['picker_rows_080af800'])
            picked = self._pick_row_080ae62c(str(detail['cli_080af800']), texts, header=header, show_back=bool(detail['can_leave']))
            return 0xFFFF if picked == 'back' else int(picked)
        if branch == 'player_officers_080af768':
            return self._pick_many_080af768(str(detail['cli_080af768']), detail, can_be_none=detail['can_be_none'])
        if branch == 'player_force_080afb44':
            header, texts = self._ruler_table_080c33c8(detail['picker_rows_080afb44'])
            picked = display_menu(rom_line(str(detail['cli_080afb44'])), [(str(row), text) for row, text in enumerate(texts)], header=header)
            if picked == 'back':
                return 0xFFFF
            self._watch_until = None
            return int(picked)
        if branch == 'player_cell':
            return self._pick_cell(detail)
        if branch in ('player_agrees_080b00d8', 'month_choice_080b00d8'):
            if detail['stop_addr'] == 0x0804C8F2:  # the ROM waits here for the B key
                display_rom_message(str(detail['cli_080b00d8']))
                return 1 if confirm(t('fieldmap.take_back')) else 0
            return 1 if confirm_rom(str(detail['cli_080b00d8'])) else 0
        return 1 if self._answer_diplomacy_terms_080a02c0(detail) else None

    def _pick_ruler_08088698(self, rows: list[dict]) -> int:
        """The forces and the places of three new rulers; the chosen ones, which the ROM writes in another colour, carry a star."""
        options = [(str(index), f"{'*' if row['chosen'] else ' '} {rom_line(row['name'])}") for index, row in enumerate(rows)]
        picked = display_menu(t('force.select_native'), [*options, (str(len(rows)), '  ' + rom_line('決定'))])
        return 0xFFFF if picked == 'back' else int(picked)

    def _enter_text(self, question: str, can_leave: bool, as_written, limit: str, wrong: str) -> str:
        """A word that the keyboard of the ROM could enter; `as_written` gives its bytes or None. No text is the cancel key."""
        way_back = f", 0={t('menu.back')}" if can_leave else ''
        while True:
            text = input(f"  {rom_line(question)} ({t(limit)}{way_back})> ").strip(' \t\r')  # a blank of two bytes counts
            if can_leave and text == '0':
                return ''
            if as_written(text) is not None:
                return text
            missing = ''.join(sign for sign in text if as_written(sign) is None)
            print(f"  {t('register.not_on_the_keys', signs=missing) if missing else t(wrong)}")

    def _spread_points_08081534(self, detail: dict) -> tuple[int, ...]:
        """The points over the five abilities, none below its first value; all of them have to be spent."""
        base, now = tuple(detail['base']), list(detail['now'])
        display_rom_message(str(detail['cli_080eef38']))
        while True:
            left = sum(base) + detail['points'] - sum(now)
            options = [(str(index), f"{rom_line(name)} {now[index]}") for index, name in enumerate(detail['names'])]
            if left == 0:
                options.append(('done', rom_line('決定')))
            picked = display_menu(t('register.points_left', points=left), options, show_back=False)
            if picked == 'done':
                return tuple(now)
            index = int(picked)
            value = self._read_amount_080b1064(detail['names'][index], base[index], min(detail['most'], now[index] + left))
            if value != 0xFFFF:
                now[index] = value

    def _pick_face_0808fe3c(self, detail: dict) -> int:
        """A face by its number, for there are no pictures; there is no way back from this page of the ROM."""
        count, taken = detail['count'], tuple(detail['taken'])
        if taken:
            print(f"  {t('register.faces_taken', numbers=' '.join(str(number) for number in taken))}")
        while True:
            text = input(f"  {rom_line(detail['cli_0808fe3c'])} (1-{count})> ").strip()
            if text.isdecimal() and 1 <= int(text) <= count:
                return int(text)
            print(f"  {t('prompt.amount_range', low=1, high=count)}")

    def _month_begins_08062f34(self, state: GameState) -> None:
        if self._log is not None:
            self._log.month_begins(state)

    def _held_keys_08018f74(self, state: GameState | None, place: int) -> int | None:
        """The keys held after a computer's turn while nobody plays: START (8) opens the list of rulers.

        The ROM looks at the key after every turn. Here the player says how long he looks on, and is asked again then.
        The other samples only shorten a wait, or their key is the answer to a question; None there.
        """
        if place != 0x08018F88:
            return None
        self._show_command_lines_080b1540({})
        date = bytes(state.gba_scenario_header_raw)  # 0x0201345C: year, month
        year, month = int.from_bytes(date[:2], 'little'), date[2]
        now = year * 12 + month
        if self._watch_until is not None and now < self._watch_until:
            return 0
        display_message('%s  %s' % (date_label(year, month), self._ruler_08061ccc(state.gba_strategic_com_current_force_byte_0201069c)))
        picked = display_menu(t('watch.title'), [
            ('next_turn', t('watch.next_turn')), ('month', t('watch.month')), ('year', t('watch.year')), ('take_over', t('watch.take_over')),
        ], show_back=False)
        self._watch_until = {'month': now + 1, 'year': now + 12}.get(picked)
        return 8 if picked == 'take_over' else 0

    def _run_command_loop_08019b4c(self, detail: dict) -> None:
        """Ask and answer until the game is over; `0x0807F47E` then returns to the title, as the caller does.

        The other forces and the month follow inside `gba_player_command_menu_resume`.
        """
        while True:
            self._show_command_lines_080b1540(detail)
            field = ANSWER_FIELDS_08019658.get(str(detail.get('branch', '')))
            question = question_of(self.state, detail) if self._log is not None and field else None
            if question is not None and question.before:  # they stand on the screen before the player turns a page or answers
                self._log.hear(self.state, question.before)
                question = question._replace(before=())
            if not self._answer_command_08019658(detail):
                break
            if question is not None:
                self._log.ask(self.state, question, getattr(self.state, field))
            with gba_player_console(self._answer_player_question, self._held_keys_08018f74, self._month_begins_08062f34):
                detail = gba_player_command_menu_resume(self.state)
        if str(detail.get('branch', '')) == 'redraw_0807f47e':
            if self._log is not None:
                self._log.end(self.state)
                self._log = None
        else:
            stopped = detail.get('stop_addr', 0)
            display_message(t('message.window_memory' if stopped == 0x080A40FC else 'message.open_part', code='%08X' % stopped))

    def _answer_diplomacy_terms_080a02c0(self, detail: dict) -> bool:
        """Ask one question of `0x080A02C0` or `0x080A12B4`; False when nothing was answered."""
        branch = str(detail.get('branch', ''))
        if branch == 'diplomacy_condition_menu_080c6478':
            if detail.get('cli_0809d8f4'):
                display_rom_message(str(detail['cli_0809d8f4']))
            display_rom_message(str(detail['cli_080a02c0']))
            picked = display_rom_menu('外交', [(str(row['choice']), str(row['name'])) for row in detail['condition_rows_080c6478']])
            self.state.gba_diplomacy_condition_choice_080c6478 = 0xFFFF if picked == 'back' else int(picked)
            return True
        if branch == 'diplomacy_condition_amount_080b1064':
            self.state.gba_diplomacy_condition_amount_080b1064 = self._read_amount_080b1064(
                str(detail['cli_080d716c']), 1, max(1, detail['max_080b1064']))
            return True
        if branch == 'diplomacy_condition_item_0801c5a4':
            display_rom_message(str(detail['cli_080f72d4']))
            picked = display_rom_menu('外交', [(str(index), str(row['name'])) for index, row in enumerate(detail['item_rows_0801c5a4'])])
            self.state.gba_diplomacy_condition_item_0801c5a4 = 0xFF if picked == 'back' else int(picked)
            return True
        if branch not in _DIPLOMACY_QUESTIONS_080A02C0:
            return False
        accepted = confirm_rom(str(detail['cli_080b00d8']))
        setattr(self.state, _DIPLOMACY_QUESTIONS_080A02C0[branch], 1 if accepted else 0)
        return True
