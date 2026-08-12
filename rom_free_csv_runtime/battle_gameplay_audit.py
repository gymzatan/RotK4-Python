"""Audit tactical battle command state writeback."""

from __future__ import annotations

import csv
import hashlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import assets
import run_game as runner


ROOT = Path(__file__).resolve().parent
os.environ[assets.GBA_ASSET_DIR_ENV] = str(ROOT / assets.GBA_CSV_ASSET_DIR_NAME)

runner._validate_game_data_pack(Path(os.environ[assets.GBA_ASSET_DIR_ENV]))
runner._install_package_shell()
runner._install_rom_forbid_hooks()

from rotk_game.data.localization import apply_language_to_state, set_language, t  # noqa: E402
from rotk_game.data.rom_rng import rng  # noqa: E402
from rotk_game.data.scenario_data import build_scenario  # noqa: E402
from rotk_game.data import battle_contact as battle_contact_module  # noqa: E402
from rotk_game.data import battle_init as battle_init_module  # noqa: E402
from rotk_game.data import battle_loop as battle_loop_module  # noqa: E402
from rotk_game.data import battle_move as battle_move_module  # noqa: E402
from rotk_game.data import battle_route as battle_route_module  # noqa: E402
from rotk_game.data import strategic_ai as strategic_ai_module  # noqa: E402
from rotk_game.game import commands as commands_module  # noqa: E402
from rotk_game.data import normalize as normalize_module  # noqa: E402
from rotk_game.data.battle_contact import (  # noqa: E402
    gba_battle_chain_shell,
    gba_battle_cooperative_attack_shell,
    gba_battle_cooperative_availability,
    gba_battle_combat_power_core,
    gba_battle_confusion_shell,
    GBA_BATTLE_CONFUSION_STATUS_BIT,
    gba_battle_defection_shell,
    gba_battle_defection_targets,
    gba_battle_direct_assault_shell,
    gba_battle_duel_challenge_shell,
    gba_battle_duel_targets,
    gba_battle_fire_arrow_availability,
    gba_battle_fire_arrow_shell,
    gba_battle_fire_arrow_targets,
    GBA_BATTLE_FIRE_ARROW_MENU_INDEX,
    GBA_BATTLE_FIRE_ARROW_OUT_FLAG_OFFSET,
    gba_battle_fire_clear_shell,
    gba_battle_fire_stratagem_shell,
    gba_battle_fire_stratagem_targets,
    gba_battle_friendly_fire_shell,
    gba_battle_friendly_fire_target_precheck,
    gba_battle_friendly_fire_targets,
    gba_battle_friendly_fire_victim_list,
    gba_battle_gate_repair_shell,
    gba_battle_false_report_target_precheck,
    gba_battle_false_report_targets,
    gba_battle_confusion_target_precheck,
    gba_battle_confusion_targets,
    gba_battle_chain_target_precheck,
    gba_battle_chain_targets,
    gba_battle_local_attack_shell,
    gba_battle_ranged_targets,
    gba_battle_ranged_or_bombard_attack_shell,
    gba_battle_rockfall_availability,
    gba_battle_rockfall_shell,
    gba_battle_taunt_availability,
    gba_battle_taunt_target_precheck,
    gba_battle_taunt_shell,
    gba_battle_taunt_targets,
    gba_battle_false_report_shell,
    gba_battle_assault_targets,
    gba_battle_cooperative_targets,
)
from rotk_game.data.battle_route import (  # noqa: E402
    GBA_BATTLE_CELL_COUNT,
    gba_battle_cell_index,
    gba_battle_project_neighbor,
    gba_battle_route_direction_order,
)
from rotk_game.data.battle_move import gba_battle_move_target_candidates, _occupants_from_state  # noqa: E402
from rotk_game.data.battle_terrain import gba_battle_cell_blocked, gba_battle_hex_distance  # noqa: E402
from rotk_game.data.battle_init import GBA_BATTLE_SIDE_SLOT_CAPACITY, gba_battle_default_deploy_xy  # noqa: E402
from rotk_game.data.battle_loop import (  # noqa: E402
    GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR,
    GBA_BATTLE_SCENE_ROUND_RUNNER_SHELL_ADDR,
    GBA_BATTLE_SCENE_TARGET_CHOOSER_ADDR,
    GBA_BATTLE_SCENE_NORMAL_ATTACK_ADDR,
    GBA_BATTLE_SCENE_MOVE_EXEC_ADDR,
    GBA_BATTLE_ROOT_STRATEGY_LADDER_ADDR,
    GBA_BATTLE_AUTO_MOVE_TO_ESCAPE_ADDR,
    GBA_BATTLE_AUTO_NEARBY_PRESSURE_PICKER_ADDR,
    GBA_BATTLE_AUTO_WEAK_ADJACENT_PICKER_ADDR,
    GBA_BATTLE_AUTO_WEAK_ADJACENT_CALLBACK_ADDR,
    GBA_BATTLE_AUTO_STRONG_TARGET_PICKER_ADDR,
    GBA_BATTLE_AUTO_RUN_AWAY_ADDR,
    GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR,
    GBA_BATTLE_AUTO_APPEAR_BUSHOU_APPLY_ADDR,
    GBA_BATTLE_AUTO_APPEAR_BUSHOU_SELECTOR_ADDR,
    GBA_BATTLE_AUTO_MAKE_AWAY_WRAPPER_ADDR,
    GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR,
    GBA_BATTLE_AUTO_MOVE_EXECUTOR_ADDR,
    GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR,
    GBA_BATTLE_AUTO_TARGETED_DEFECTION_PRECHECK_ADDR,
    GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_ADDR,
    GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_CALLBACK_ADDR,
    GBA_BATTLE_DEFECTION_RESOLVE_ADDR,
    GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR,
    GBA_BATTLE_MODE_RING_COLLECTOR_ADDR,
    GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR,
    GBA_BATTLE_ALL_ARMY_RETREAT_TARGET_SELECTOR_ADDR,
    GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR,
    GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR,
    GBA_BATTLE_FORCE_HEAD_NO_CITY_GROUP_EXIT_ADDR,
    GBA_BATTLE_DEFEATED_OFFICER_APPLY_ADDR,
    GBA_BATTLE_FORCE_HEAD_EXIT_APPLY_ADDR,
    GBA_BATTLE_LINKED_MEMBER_EXIT_APPLY_ADDR,
    GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR,
    GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR,
    GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR,
    GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_CALL_SITE,
    GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_ADDR,
    GBA_BATTLE_CAPTURE_CITY_OWNED_CHAIN_CLEAR_ADDR,
    GBA_BATTLE_CAPTURE_CITY_OFFICER_REMOVE_ADDR,
    GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR,
    GBA_BATTLE_RETREAT_PURSUIT_DAMAGE_APPLY_ADDR,
    GBA_BATTLE_RETREAT_PURSUIT_SUPPLY_TRANSFER_ADDR,
    GBA_BATTLE_RETREAT_PURSUIT_INFLICTED_TEXT_PTR,
    GBA_BATTLE_RETREAT_STRING_TABLE_ADDR,
    GBA_BATTLE_RETREAT_WAITING_OFFICER_APPLY_ADDR,
    GBA_BATTLE_PLAYER_RETREAT_PRESELECTOR_ADDR,
    GBA_BATTLE_PLAYER_NON_HEAD_RETREAT_ADDR,
    GBA_BATTLE_PLAYER_NORMAL_RETREAT_DISPATCH_ADDR,
    GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR,
    GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR,
    GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR,
    GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR,
    GBA_BATTLE_STRATEGY_SCRATCH_EFB0_ADDR,
    GBA_BATTLE_STRATEGY_SCRATCH_REFRESH_ADDR,
    GBA_BATTLE_DEPLOY_PLACEMENT_BIAS_SPECIAL_PROBE_ADDR,
    GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_COLLECTOR_ADDR,
    GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT,
    GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR,
    GBA_BATTLE_DEF_ZAKO_LAST_WAIT_CHANCE_ADDR,
    GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR,
    GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR,
    _battle_ai_current_side_from_mode_0200f450_2,
    _battle_ai_strong_target_picker_08024a5c,
    _terrain_deploy_xy,
    _battle_deploy_special_probe_080481d0_from_plans,
    _battle_ai_ladder_for_actor,
    _try_battle_ai_appear_bushou_080277e4,
    _try_battle_ai_def_zako_ladder_08022570,
    _try_battle_ai_make_away_08026590,
    _try_battle_ai_off_top_ladder_080227ec,
    _try_battle_ai_off_zako_ladder_080228f8,
    _battle_ai_move_officer_to_city_0805746c,
    gba_battle_force_head_no_city_group_exit_08057a20,
    gba_battle_player_unit_no_city_exit_0805815c,
    gba_battle_apply_strategic_settlement,
)
from rotk_game.game.commands import (  # noqa: E402
    GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET,
    GBA_BATTLE_LOCK_WEATHER_BIT,
    GBA_BATTLE_LOCK_WIND_BIT,
    GBA_BATTLE_RUNTIME_FLAG_PRESERVE_INITIAL_WEATHER,
    GBA_BATTLE_WEATHER_OFFSET,
    GBA_BATTLE_WIND_DIR_OFFSET,
    GBA_BATTLE_WIND_STATE_OFFSET,
    _gba_war_default_unit_type,
    battle_initial_environment_seed,
    cmd_gba_battle_end_round,
    cmd_gba_battle_retreat,
    cmd_gba_battle_resolve,
    cmd_gba_battle_settle_if_decided,
    cmd_gba_battle_selected_move,
    cmd_gba_battle_weather_change,
    cmd_gba_battle_wind_change,
    _store_gba_war_launch_snapshot,
    gba_war_launch_apply,
)


GBA_ROM_BASE = 0x08000000
GBA_ROM_ANCHOR_SIZE = 0x40
GBA_ROM_PATH = ROOT.parent.parent / "Sangokushi (Japan).gba"
GBA_BATTLE_COM_ROM_ANCHOR_SHA256 = {
    "080B9EC8_scene_main_loop": (GBA_BATTLE_SCENE_MAIN_LOOP_MODELED_ADDR, "8fd0658f28275ff56f351be54871221f93629c29d9447b77ac78ce453e7d1bba"),
    "08034270_round_runner": (GBA_BATTLE_SCENE_ROUND_RUNNER_SHELL_ADDR, "38318d287e7a42f292ec1be049e75335dc8820613b31656544f4aa4ef7b2d9f2"),
    "0802F7B4_target_chooser": (GBA_BATTLE_SCENE_TARGET_CHOOSER_ADDR, "ca6feed84e56df23787c2eb455b831c211b591ae3b64f8cd23f0e8adf5400b95"),
    "08028CF0_normal_attack": (GBA_BATTLE_SCENE_NORMAL_ATTACK_ADDR, "b69e54885ce05545584daecf37b38febf1af5f94bf6236d8bf7e6466aee7f518"),
    "0803090C_move_exec": (GBA_BATTLE_SCENE_MOVE_EXEC_ADDR, "ceae9f8e58c0dd0d7216006850fec689fc78833e8e1a842f2627b6fc02895e5e"),
    "08022FA8_root_strategy_ladder": (GBA_BATTLE_ROOT_STRATEGY_LADDER_ADDR, "445457c0a1a656b03dda8929ae549227974176a41550b5637c1221ccc58af1b4"),
    "08022B60_self_preservation_precheck": (GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR, "23d9a3a3f10dcaab99a2808b222e71e4d1f471bf6417d86c6084a765f7388e87"),
    "08024ACC_nearby_pressure_picker": (GBA_BATTLE_AUTO_NEARBY_PRESSURE_PICKER_ADDR, "8e234221772b4dc4d7ef7686fca491017d92d2bb1011e4ea14dfe8918f03ce2e"),
    "080248E4_weak_adjacent_picker": (GBA_BATTLE_AUTO_WEAK_ADJACENT_PICKER_ADDR, "8f496c988c491a0e903f3c8541527494cb659013898e391177096ac7cf601027"),
    "08023E34_weak_adjacent_callback": (GBA_BATTLE_AUTO_WEAK_ADJACENT_CALLBACK_ADDR, "867c30c0a19895ad943e9d1c8ae23157ee5a7687c52a7dea0430b7d899fe8638"),
    "08024A5C_strong_target_picker": (GBA_BATTLE_AUTO_STRONG_TARGET_PICKER_ADDR, "b8ff254d9c5c5f88d91e42780acb27f5c3df3dbb3246c9f1de91d1cf7f69c600"),
    "08025F30_move_to_escape": (GBA_BATTLE_AUTO_MOVE_TO_ESCAPE_ADDR, "fd57d7a9a77f6b5b1129eabad7e6b5eac55755b565f5621724291c88b55747f9"),
    "0802646C_run_away": (GBA_BATTLE_AUTO_RUN_AWAY_ADDR, "e5423fba675e6a3d4ed0a05f24c7adcd16a263fc2685d7923b8c567077bd4473"),
    "08022E78_current_cell_precheck": (GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR, "90a52ea04340ac02ab43c77c62c74e9fa1cd5c0af7470d0118787aa7f851daee"),
    "080260CC_relocation_selector": (GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR, "c463831b8580125030cc33fff200a86658d75cd9f8deafc81e6c52610a007d69"),
    "08030F44_auto_move_executor": (GBA_BATTLE_AUTO_MOVE_EXECUTOR_ADDR, "c5702b8f0e54b696410ec3a089b0a959beb72a357e2eb9dd071b30d714fbb5ec"),
    "08022EE4_targeted_defection_precheck": (GBA_BATTLE_AUTO_TARGETED_DEFECTION_PRECHECK_ADDR, "bf6f5b6fca80b04e44b1af8f8cca799c28ce9027e926bc4d41ae115de54f7c6b"),
    "08031CA8_defection_resolve": (GBA_BATTLE_DEFECTION_RESOLVE_ADDR, "9289cdd0d51c87c0e21ed7d2d169e8e73b0ed7be801c2afa61bfa550ed268400"),
    "080311A4_fire_clear_wrapper": (GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR, "79d2de64c1548eb3d61f2a66f109dc18a2ce97b08a4752817e8526c20f18d922"),
    "0802231C_def_top_ladder": (GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR, "c403f694dd9443b4488d6d9299dff5160baea887de759f147c12789fb1bfc72e"),
    "08022570_def_zako_ladder": (GBA_BATTLE_DEF_ZAKO_LAST_WAIT_CHANCE_ADDR, "65fa8a7af9f488f520b0d4ab0a2e5d1effbf0713ada4dbcc59cb76854fe9038d"),
    "080227EC_off_top_ladder": (GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR, "445a61c9051fa05cd477a484079aaaa766df64230d4d740f031f3edcaca6fbed"),
    "080228F8_off_zako_ladder": (GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR, "68b7e252dd67a47562326b5e2ba9cb990280625df70b7c050d2c0d69d4b84b5d"),
    "080277E4_appear_bushou_selector": (GBA_BATTLE_AUTO_APPEAR_BUSHOU_SELECTOR_ADDR, "5401a52e7b3f32321901c4a9ea5821720b001a82bce984844c2f7bdcadbb145d"),
    "08026590_make_away_wrapper": (GBA_BATTLE_AUTO_MAKE_AWAY_WRAPPER_ADDR, "7ca2fd288e218ca0671d929c75914cbd7a62c110228295b3f41a72f2fc9cdc71"),
    "080481D0_deploy_special_probe": (GBA_BATTLE_DEPLOY_PLACEMENT_BIAS_SPECIAL_PROBE_ADDR, "b05223d39a05ac5a7a29f76c6ff7ca3a953384e668c517b9b391beb0be37d8e3"),
    "0804DB74_deploy_special_collector": (GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_COLLECTOR_ADDR, "f369a4ba7157e5a8a0934f416e4b9f4bf4794973b685883c2fca0779647cdbf2"),
    "08058BAC_shared_retreat_result_apply": (GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR, "3a11f642e5505d5a4be6b3c637ca02f950ee3aa90bf193317baae6c037e383bd"),
    "08058D70_all_army_retreat_followup": (GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR, "67470ea41d23efc7319d36807d8ffaaee156d93ef4bb08f8a7e740d419ae24c6"),
    "08057F54_same_side_non_primary_retreat": (GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR, "f79eb58c771766c964a850cca4c1fc1a72cb02f2800f9fa6a1cdec08a223df35"),
    "08057AA8_retreat_city_apply_selector": (GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR, "bc0b88ef30fb1666d8ddf71991f2432c7a85c4d3c2225da44348dcd4b395168c"),
    "08057944_retreat_city_auto_picker": (GBA_BATTLE_RETREAT_CITY_AUTO_PICKER_ADDR, "6abe77f3189ec2d18a3ae4dd3700f3be8c546e106f1d5f2e074c78c1b612a7da"),
    "0805746C_retreat_officer_city_apply": (GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR, "e338161b2ae0dc676a98091accb036d3a6f181485b9b162906aac6d4674202d4"),
    "0805EA54_battle_officer_strategic_settlement": (GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR, "fe17981c8a4d37876d163b4a51d6a246386acb809ec543c06a1440710ca50ae6"),
    "0808B7C4_capture_city_owned_chain_clear": (GBA_BATTLE_CAPTURE_CITY_OWNED_CHAIN_CLEAR_ADDR, "3cd8b55892960e9b6cf0646b2c0e7636a6a017d9a527812f4a368805f42c322c"),
    "0805EE54_capture_city_officer_remove": (GBA_BATTLE_CAPTURE_CITY_OFFICER_REMOVE_ADDR, "39939492d983a49ee855bb19b9b8ea05fa47ed1eaf5fb746813672c56495d505"),
    "080097AC_simple_owned_chain_remove": (GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR, "eda265c254a8978309769a4141b90af84fa5ad68096ae690a189c2bb92d3ae83"),
    "08097734_war_prelaunch_selected_scan": (commands_module.GBA_WAR_PRELAUNCH_SELECTED_SCAN_ADDR, "47259f70a1402329a6a2a3173d9fa7537d487ea29fa8ddebf0353c31860cebe1"),
    "08057130_retreat_pursuit_supply_transfer": (GBA_BATTLE_RETREAT_PURSUIT_SUPPLY_TRANSFER_ADDR, "6930a10672eb0089080dbd774ec4ba85ba1f7a96ce7fca297daab03574de0d28"),
    "080571C8_retreat_pursuit_damage_apply": (GBA_BATTLE_RETREAT_PURSUIT_DAMAGE_APPLY_ADDR, "351aee1943c77b68a144f13b8d0bab4fe9919aa0281809fc8c9a7d1054b3d20f"),
    "0805CAA8_retreat_destination_predicate": (GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR, "f3e66d62418caba00a541d66a2794bcc784fa07e37104c357349f243b157e436"),
    "0804D1D4_initial_weather_seed": (commands_module.GBA_BATTLE_INITIAL_WEATHER_SEED_ADDR, "9efb1c488295d072154ddb8abafac2ace417c111525033b78cceb73a578259b8"),
    "08033100_natural_weather": (commands_module.GBA_BATTLE_NATURAL_WEATHER_ADDR, "295271eddad4344729b0e0df1e97543257732fe44244343fd24dd6aacebeabbd"),
    "080331C0_natural_wind": (commands_module.GBA_BATTLE_NATURAL_WIND_ADDR, "3eaa188efe5db2a2a0417182cf17e84ae7ab4c996fe6ad15a7458415eb7e3f66"),
    "08033038_weather_wind_lock_expiry": (commands_module.GBA_BATTLE_LOCK_EXPIRY_ADDR, "2ff2cd9651f4acbe63b6cc41f51579422550f2739fe1883ce3ba619840dc66aa"),
    "08047268_weather_visual_refresh": (commands_module.GBA_BATTLE_WEATHER_VISUAL_REFRESH_ADDR, "e58d094d429084e7bbb1481d14e01cfbb8582e20f820bbb3f15945fc4a6baf48"),
    "0803D228_weather_redraw": (commands_module.GBA_BATTLE_WEATHER_REDRAW_ADDR, "4a4b7a1a860155773eb99c07d8c8e555f63620752aa8c8ff329a866a328e278f"),
    "08047200_wind_visual_refresh": (commands_module.GBA_BATTLE_WIND_VISUAL_REFRESH_ADDR, "5600233677acb31aad66c75c6476b377558d18850d8bb39868d92a38123e5d44"),
    "0803D2E8_wind_redraw": (commands_module.GBA_BATTLE_WIND_REDRAW_ADDR, "13ee9e6e3ee414d835b2c514ff972820d8bfcb844be4038fb062f606cb4e3a35"),
    "080553BC_weather_apply": (commands_module.GBA_BATTLE_WEATHER_APPLY_ADDR, "17b91b8dd21fc275bb4914709153e04069ef53aa5068367d53e32259e58a9f73"),
    "08055698_wind_apply": (commands_module.GBA_BATTLE_WIND_APPLY_ADDR, "9b3a0fc06bfec0a81e65d73dd9c4615cf16200069287915689864afc6c164087"),
    "080551F0_weather_wind_selector": (commands_module.GBA_BATTLE_WEATHER_WIND_SELECTOR_ADDR, "7c50ed5c8fac1f09b443190a891a4657086e49d8e92a60c37c34e345a838dee4"),
    "08055348_weather_selector_wrapper": (commands_module.GBA_BATTLE_WEATHER_SELECTOR_WRAPPER_ADDR, "c36fa0623bc8a735842e6fbe305c84783a62b17bf1660990d224e8ddf8ec7c42"),
    "08055568_wind_selector_wrapper": (commands_module.GBA_BATTLE_WIND_SELECTOR_WRAPPER_ADDR, "2a3b026b4730268e816702f6008a98a9513f47e07212014941f09813bb4ee2ec"),
    "080550F4_weather_wind_success_gate": (commands_module.GBA_BATTLE_WEATHER_WIND_SUCCESS_GATE_ADDR, "4596d56d9e310a8c9a742dda7d8e8d919f3c6944ff71203f0b0da4b69b07853a"),
    "08055394_weather_success_gate_wrapper": (commands_module.GBA_BATTLE_WEATHER_SUCCESS_GATE_WRAPPER_ADDR, "270ca96dfb33fd55a2d7165883c004a7a3e04a185ca5897e0d4712aae5015528"),
    "08055580_wind_success_gate_wrapper": (commands_module.GBA_BATTLE_WIND_SUCCESS_GATE_WRAPPER_ADDR, "5bce2d23960f68f004bd2ba28707bdd65d4075ed92b1838ed1a8c8d935d05b6c"),
    "08055464_weather_top_apply": (commands_module.GBA_BATTLE_WEATHER_TOP_APPLY_ADDR, "1e5adb674a64b5c2b327ca356b76fded2c1e4e300ecc89572c70024ba810bb32"),
    "08055798_wind_top_apply": (commands_module.GBA_BATTLE_WIND_TOP_APPLY_ADDR, "22dc379fd8957ac6e6856972ffaea6c60f163a2ccea1f12d5faa1ad95df2a50e"),
    "0804DD10_weather_member_collector": (commands_module.GBA_BATTLE_WEATHER_MEMBER_COLLECTOR_ADDR, "b6818a006640337c53e5c3c7a1d24f1fa703ae418df97d65a868bd77dda3c9f4"),
    "0804DD3C_wind_member_collector": (commands_module.GBA_BATTLE_WIND_MEMBER_COLLECTOR_ADDR, "2dcc09a88042328045d0097d294c9ba9c3bc6ae70f906d805e0d0111976c0d30"),
    "0805B200_weather_wind_wait_setter": (commands_module.GBA_BATTLE_WAIT_SETTER_ADDR, "d99652e83c8c1d1ae582c099d01c5cb8d9c4567f9b7b26db01a48c712ab89346"),
    "08023C08_direction_atlas_reload": (commands_module.GBA_BATTLE_DIRECTION_ATLAS_RELOAD_ADDR, "c1d12665c52c4375eb273ad8a48c6ac5d73813e9144dc05bd50a59c8622a3315"),
    "08023A4C_direction_atlas_randomize": (commands_module.GBA_BATTLE_DIRECTION_ATLAS_RANDOMIZE_ADDR, "f1d901deebc22d2be43f7bc3cf89a071c88fd31e140be81c3cd4d9444db73786"),
    "0802F754_post_step_contact": (battle_contact_module.GBA_BATTLE_POST_STEP_CONTACT_ADDR, "2af90d4b9f3d52afca860e404247f5933f0ebf34fdd7c2bcfbe79f504faf2f61"),
    "0802F690_engineering_hazard_apply": (battle_contact_module.GBA_BATTLE_ENGINEERING_HAZARD_APPLY_ADDR, "2632e8b1622930b60c4a137bfbe8853949a2489515f2a051676477121d7f1769"),
    "0802A539_ranged_apply": (battle_contact_module.GBA_BATTLE_RANGED_APPLY_ADDR, "3875615df5036674b099ea6d0157cd2cfc64a5f5d83c8c69bccdc8f30795c4fb"),
    "0802C1E4_ranged_availability": (battle_contact_module.GBA_BATTLE_RANGED_AVAILABILITY_ADDR, "3d478ac245ba742b59272658fa389cd0f74cd7273620d082a3c884582ccf0847"),
    "0802B621_catapult_apply": (battle_contact_module.GBA_BATTLE_CATAPULT_APPLY_ADDR, "017b265e1f417cde5b7a87696e3198dc7637d87e1b10e1d65b619d2256bf44d2"),
    "0802C560_catapult_availability": (battle_contact_module.GBA_BATTLE_CATAPULT_AVAILABILITY_ADDR, "8245aad869eb15c6b50d5d9350d854d3a0c3de59a226d6ab54ef1f14185787b0"),
    "08029BD5_cooperative_apply": (battle_contact_module.GBA_BATTLE_COOP_APPLY_ADDR, "67c923b0c4f4e50905e5ad3ab6bd7a336d98249af04b94dd177c9510bfd901e9"),
    "0802975D_assault_wrapper": (battle_contact_module.GBA_BATTLE_ASSAULT_WRAPPER_ADDR, "0bf61553e9ad9f59c2c2a53177020778a01a2ffa415ecd8bca70f75683f75ce9"),
    "08029354_assault_apply": (battle_contact_module.GBA_BATTLE_ASSAULT_APPLY_ADDR, "d0044fc3e57c6abeb06870935d2b023a16b251dff8a711a1b3e296cd9084bfe9"),
    "0802A8F1_fire_arrow_apply": (battle_contact_module.GBA_BATTLE_FIRE_ARROW_APPLY_ADDR, "ceb0e5264ca2601eb306708725eaf80dedb96c43c4b54e4c491ef2b4f1d03add"),
    "080323C4_gate_repair_wrapper": (battle_contact_module.GBA_BATTLE_GATE_REPAIR_WRAPPER_ADDR, "31adff55a766345891e998caad773c4d67b1d2d9703b0e9a711e8c8c7b7e55c0"),
    "08032334_gate_repair_predicate": (battle_contact_module.GBA_BATTLE_GATE_REPAIR_PREDICATE_ADDR, "9f5aaa6febddb92b9ef007b09bee35ebea951865481bd528cd6ba5bdb77bd6f9"),
    "08032A94_taunt_wrapper": (battle_contact_module.GBA_BATTLE_TAUNT_WRAPPER_ADDR, "151afc3377e66da5a7ac6bcecf164ec62d514d3a34e792cb215594f79c8303b4"),
    "08032924_taunt_target_builder": (battle_contact_module.GBA_BATTLE_TAUNT_TARGET_LIST_BUILDER_ADDR, "c32cd880d82f9e30c0e82687711143d32cb05b652c31b4d0bf35ea5e55a3ac40"),
    "08032238_defection_wrapper": (battle_contact_module.GBA_BATTLE_DEFECTION_WRAPPER_ADDR, "e9dfa366a493ac5e560f8e95f550b35e0affbf13878467f3416e8cbc475ed84b"),
    "08031D80_defection_member_chooser": (battle_contact_module.GBA_BATTLE_DEFECTION_MEMBER_CHOOSER_ADDR, "5cb2c9ad7198a26b44b72e589a1dcf8a510be6ddcc668d6400499aca87e84ac4"),
    "08056BE4_false_report_handler": (battle_contact_module.GBA_BATTLE_FALSE_REPORT_HANDLER_ADDR, "eb2bbdd8eca609b777d3b95861e153f219cee6076e5d1804c8c361a493bec9cd"),
    "08056858_false_report_apply": (battle_contact_module.GBA_BATTLE_FALSE_REPORT_APPLY_ADDR, "b0568faebc71c860bc76573428a96d29dbcff764372dacd01c9627ba2e31abcb"),
    "080538C0_friendly_fire_handler": (battle_contact_module.GBA_BATTLE_FRIENDLY_FIRE_HANDLER_ADDR, "da4fc83a2c745a32acaf0eba698e9f557905b6e7ed68ba10b8670b8814ed81a4"),
    "08053610_friendly_fire_apply": (battle_contact_module.GBA_BATTLE_FRIENDLY_FIRE_APPLY_ADDR, "d11b7c2f72379b52cd87d8ffb80d6b434f62071bbe386861a024f7b1d275cd2f"),
    "08053170_confusion_handler": (battle_contact_module.GBA_BATTLE_CONFUSION_HANDLER_ADDR, "2b65880c2352f220b39f8c12d08960ecbdac2f7216d98461a77dc9c3bb8032d5"),
    "08053094_confusion_apply": (battle_contact_module.GBA_BATTLE_CONFUSION_APPLY_ADDR, "d74ca43971ff6b91d3c1300ec003123433e8d41bb7d1e0ef462230104a5ba14a"),
    "08055C30_chain_handler": (battle_contact_module.GBA_BATTLE_CHAIN_HANDLER_ADDR, "451611b51748ff7928f2b41994b8e3c23a9d9e491ae6aadaf9d2896ee8a869fb"),
    "08055B3C_chain_apply": (battle_contact_module.GBA_BATTLE_CHAIN_APPLY_ADDR, "3720dcaf89a8aa9abd2f723b01a756120f87c65884a9bf33dad1683e7a44d30c"),
    "08055084_fire_stratagem_handler": (battle_contact_module.GBA_BATTLE_FIRE_STRATAGEM_HANDLER_ADDR, "ac821c007bf8374aa3c3ad0b12445dcb0f1233fd44a5c2b9260381d5e451f49d"),
    "08054F10_fire_stratagem_apply": (battle_contact_module.GBA_BATTLE_FIRE_STRATAGEM_APPLY_ADDR, "ce5315346dff0dbbb1007a4d71c6c6133fb92de4fc4b45e05cb45f9997f89a71"),
    "08053E04_rockfall_availability": (battle_contact_module.GBA_BATTLE_ROCKFALL_AVAILABILITY_HELPER_ADDR, "491ec223e8ac6e952556c774b20100c5fe2236413bfe6ff0509f96dd0c672191"),
    "080549A0_rockfall_apply_dispatcher": (battle_contact_module.GBA_BATTLE_ROCKFALL_APPLY_DISPATCHER_ADDR, "b6a5f55538d73a6367f61a36ee34f6a1d248a7031a14ba642ee351ff435b9476"),
    "0802B3B9_duel_handler": (battle_contact_module.GBA_BATTLE_DUEL_HANDLER_ADDR, "ba63af6186ba0c464a6440e8af6a0a55144e4d7197ae9e96e8d7ba5b7c13aaf7"),
    "0802AFBC_duel_challenge_wrapper": (battle_contact_module.GBA_BATTLE_DUEL_CHALLENGE_WRAPPER_ADDR, "b14d4b01a38e2d9e737781145521f97532dc3216b4061256c4aca1e6b48063c4"),
    "08046C5C_duel_resolver": (battle_contact_module.GBA_BATTLE_DUEL_RESOLVER_ADDR, "0abde2f9150dad39ec726b804ce7ba25b369011a6f2a4279ab52ba00b7c7df73"),
    "08030194_direct_move": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_ADDR, "80e8812a2ed4c2d58fcf4a229354a5b70a9996661e39a9171b0f98ed472f08ee"),
    "0802FFD0_direct_move_predicate": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_PREDICATE_ADDR, "2a07e56f5a21140fcf233bb201103ae60add5002a795f44a144d1d0a08bfea3b"),
    "080300E0_move_reachability": (battle_move_module.GBA_BATTLE_MOVE_REACHABILITY_PREDICATE_ADDR, "c52b2151aa766c38ec394b1b3a4dd5174bf6a1b088175c4248fab1f250daf71c"),
    "0802E2A4_step_cost": (battle_move_module.GBA_BATTLE_STEP_COST_ADDR, "a81a70be76b4c98febcfce180f681c8c4520089a9a6baeb10ab453b98db0dee7"),
    "0805A7C4_runtime_xy_write": (battle_move_module.GBA_BATTLE_RUNTIME_XY_WRITE_ADDR, "7a931185256de69935e1a6d56c88e02d57d5b755341b1a8edb04f9c37240c61f"),
    "080BB390_init_entry_tween": (battle_move_module.GBA_BATTLE_INIT_TWEEN_ADDR, "cbc5b756a0bfc857bb3b1aa1ae66e4d56dd14ab2bfbf8f7a10df583348dcb817"),
    "0805B044_readiness_get": (battle_move_module.GBA_BATTLE_READINESS_GET_ADDR, "54b1793946aaa8fe45407f5088415fe9e23e95e52f6fbb47f4562390688c7745"),
    "0805C194_readiness_set": (battle_move_module.GBA_BATTLE_READINESS_SET_ADDR, "9855a98e3446cb86cafa8f89f7084d7fa14e08924b0683ba19606df24dad2e26"),
    "0805C68C_side_compare": (battle_move_module.GBA_BATTLE_SIDE_COMPARE_ADDR, "a85ecb9c5fe7dce7ac0c61fc86942a1edb51f5e6a736a7a205af39f1f42eb2cb"),
    "0802EE18_special_terrain_gate": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_GATE_ADDR, "d2f4adb7b6a6607138d90f73440b76f18d2d02ee4f5e6b3b67f19c49f02290f8"),
    "0802EE9C_special_terrain_clear": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_CLEAR_ADDR, "27708d0f9289a1c602ea0164d1578e7880bb4413e3462e2907cf0ca549239960"),
    "0802EF64_special_terrain_anchor_picker": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_ANCHOR_PICKER_ADDR, "43b691bbfe6eefda4cd393d36bc5b728fd76ee1827a2c0196cf3fe3c0686f2c2"),
    "0802F318_special_terrain_trigger_wrapper": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_TRIGGER_WRAPPER_ADDR, "db453c4d781412493185f2d9ecf43650872fac92a07737e5d9d815dae38b766d"),
    "0802F06C_special_terrain_chain_predicate": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_CHAIN_PREDICATE_ADDR, "e62b61e2a71e615bf2fc6c18203febb222a7bd50c1e8bd0afd1b16b747d94708"),
    "0802F1A4_special_terrain_rewrite": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_REWRITE_0F_TO_0C_ADDR, "0898ec8ce0b2500751aae2bb0f20e345109c31220f0ab0788fc2736b91f460e0"),
    "0802F358_special_terrain_effect": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_TRIGGER_EFFECT_ADDR, "9896f1370414c05810ddab6e49ce72882351eba5f9efc2af024afc7518476987"),
    "0805C6D0_special_terrain_occupant_gate": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_OCCUPANT_GATE_ADDR, "3a59d908721dad95a6105aee06379c8cd4ff2491f085d0a6f1db0f9ff5dda2f1"),
    "0803F000_special_terrain_global_gate": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_GLOBAL_GATE_ADDR, "4711723619ba00c52aab58a98e17d3e80215f92fa208fa9653c7b25ec9b6b4bb"),
    "0805BB6C_special_terrain_busy_gate": (battle_move_module.GBA_BATTLE_SPECIAL_TERRAIN_BUSY_GATE_ADDR, "c7e567d626bb9421a3799f6e3eda739776eee3c9d392c101e8f6c840bad6faf5"),
    "0803E8EC_cell_bit_getter": (battle_move_module.GBA_BATTLE_CELL_BIT_GETTER_ADDR, "aa1f588b729dbf4bbdf1c4a832e135bddff62f939a7e88c95f37ddb7a0402cd2"),
    "0803E968_cell_bit_setter": (battle_move_module.GBA_BATTLE_CELL_BIT_SETTER_ADDR, "d1b268e733b87f2290830375a6583b2afdd0c0143a79a3a5ca5fbd03cb0aa23e"),
    "0803EF78_cell_bit_global_gate": (battle_move_module.GBA_BATTLE_CELL_BIT_GLOBAL_GATE_ADDR, "d096c56fb2d0296d91762b161821be4b94c92d0c0fc72be1d3fb3fd1e57ff9e7"),
    "0803E028_occupancy_predicate": (battle_move_module.GBA_BATTLE_OCCUPANCY_PREDICATE_ADDR, "4caf0ff8f3b2581ab4bab935d048b4dbf42746e4e94f5b2c87847e5f94ba1580"),
    "0803E078_occupant_clear": (battle_move_module.GBA_BATTLE_OCCUPANT_CLEAR_ADDR, "43d56938ac9ed18023efd5024cacff65a5117a63047c332e05d4845bae59e6f0"),
    "08035E50_cell_redraw": (battle_move_module.GBA_BATTLE_CELL_REDRAW_ADDR, "dca51a03003de8b7451df6094748d1c8214a43844a87d893e2d25f0aa69556c1"),
    "0803E7A8_hidden_marker_global_gate": (battle_move_module.GBA_BATTLE_HIDDEN_MARKER_GLOBAL_GATE_ADDR, "e3dd132bed9962414d7410c3bf26a8d3a5a0c9ea46015d9e2629cc314b497c70"),
    "0803E728_hidden_marker_query": (battle_move_module.GBA_BATTLE_HIDDEN_MARKER_QUERY_ADDR, "452c2d9d729da7a3f7aa5da5444f2e55aeb67d8f062815d6a9beae619bbe93e5"),
    "0803E770_hidden_marker_clear": (battle_move_module.GBA_BATTLE_HIDDEN_MARKER_CLEAR_ADDR, "ce6906a131295e57534004e01f7b5c8927520925d050af0032de85512308e2c3"),
    "0803EFBC_direct_move_current_gate": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_CURRENT_GATE_ADDR, "7027d24ba3adf47a93ccd6203ea72d77e342c2bec6a70d9448631fc0d8cebfd5"),
    "0804D92C_direct_move_target_gate": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_TARGET_GATE_ADDR, "2d04ffd36dfa0ea47c091fadbdb991ccbba0ac294659a8e6868c94c43014a5a3"),
    "0804D9A0_direct_move_selected_gate": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_SELECTED_GATE_ADDR, "2165dda567abae197c705f2e087cd301e4741859c7995bab7f201d33d6e0cf40"),
    "0805C4A4_direct_move_selected_tag": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_SELECTED_TAG_ADDR, "5964d0fda653dad10028936299ac21a447793ebf376a6e20e9217788541464d9"),
    "0803EEA8_direct_move_naval_gate": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_NAVAL_SPECIAL_GATE_ADDR, "63690e37383a45b6904adbaef84d0a2cab4f2423404e869009a1deb1ff5dd58a"),
    "0805BD6C_direct_move_busy_gate": (battle_move_module.GBA_BATTLE_DIRECT_MOVE_BUSY_GATE_ADDR, "3ea65e5022dd6b82dc4ea7b8ebae159af5868694041d8bf00fa7de6552c36bbd"),
    "0802E7E4_route_builder": (battle_route_module.GBA_BATTLE_ROUTE_BUILDER_ADDR, "1fe749275ce2c952020084709ccfcc468a5bdcc21a2cb91bf258882c871c5565"),
    "0802E420_route_core": (battle_route_module.GBA_BATTLE_ROUTE_CORE_ADDR, "70a3399827009b836510298f3f26e65ca9e723ead271cc4f9cb8331a7f66e912"),
    "0802F9A4_route_reverse_path": (battle_route_module.GBA_BATTLE_ROUTE_REVERSE_PATH_ADDR, "fab72a7560e2d88a57bbdf1b600b9e6284169bcda4d6f6fdcb540f49a55f8a19"),
    "0802E0D4_route_dir_shuffle": (battle_route_module.GBA_BATTLE_ROUTE_DIR_SHUFFLE_ADDR, "3d9d245f9b623dcb177f9adb2133a193a859659acd4e1d876b3a7c0d09c59fec"),
    "0802E250_route_step_project": (battle_route_module.GBA_BATTLE_ROUTE_STEP_PROJECT_ADDR, "54922e2d65861a6c2ed668c160f422c8d98dd8f34ab86e68eab687bc29d460d0"),
    "0803F7F0_route_raw_project": (battle_route_module.GBA_BATTLE_ROUTE_RAW_PROJECT_ADDR, "05e621c395d3c0deef58569d44d3d1906b1162f896df5a609fd3098ae380a2c0"),
    "0803F7B8_route_ordinary_project": (battle_route_module.GBA_BATTLE_ROUTE_ORDINARY_PROJECT_ADDR, "023611dd1da2a791e9649872c4a91e1b2219ecc171c3f68ad203f17eeb031e9c"),
    "0803F660_route_project_core": (battle_route_module.GBA_BATTLE_ROUTE_PROJECT_CORE_ADDR, "251761e2a3b667b83793316b5c24930987d1b14af6a91f9a5d053b634a4023c4"),
    "0802E730_route_mode1_score_wrapper": (battle_route_module.GBA_BATTLE_ROUTE_MODE1_SCORE_WRAPPER_ADDR, "c61f63baf059b159d48348b83b534a8d88de39e23faeb37999ee0653a27f6dd5"),
    "0802E2E4_route_target_accept": (battle_route_module.GBA_BATTLE_ROUTE_TARGET_ACCEPT_ADDR, "4596be83646dad7048c16b3b377b73835f7b60d32ad1a99934720a66d3b30097"),
    "0802E6D0_route_siege_projected_score": (battle_route_module.GBA_BATTLE_ROUTE_SIEGE_PROJECTED_SCORE_ADDR, "95770611e69989ad86646e7f6ed3526ff93d10996567bccbd42547e661325d20"),
    "0804D6BC_route_target_neighbor_count": (battle_route_module.GBA_BATTLE_ROUTE_TARGET_NEIGHBOR_COUNT_ADDR, "31c0edde7c80308db87796143c327b445e24fb910d5f8d197d91268600ea4b60"),
    "0804D368_route_local_neighbor_scan": (battle_route_module.GBA_BATTLE_ROUTE_LOCAL_NEIGHBOR_SCAN_ADDR, "b103f91fda26d266218a5306baaa266155490c458e550e2b35e07869dc996ad1"),
    "0803FF80_route_side_from_class": (battle_route_module.GBA_BATTLE_ROUTE_SIDE_FROM_CLASS_ADDR, "c7f9471a6efd67a33f5d32e2bdf958ee002709c75c4461649572058f95e07aea"),
    "0803F050_route_siege_side_gate": (battle_route_module.GBA_BATTLE_ROUTE_SIEGE_SIDE_GATE_ADDR, "16c7f480919f6b7bb6403cbf3cac951a45252a9a90e994166264375e6f8023f4"),
    "0803E930_route_cell_bitmap_probe": (battle_route_module.GBA_BATTLE_ROUTE_CELL_BITMAP_PROBE_ADDR, "499e10bdf197afee9f7431b6b65b4e70dba969f939531344605e095e31b05870"),
    "08071148_route_capped_projected_add": (battle_route_module.GBA_BATTLE_ROUTE_CAPPED_PROJECTED_ADD_ADDR, "cac77d4486980af814934d21ef71cd4e73ed0963541a31cc7c0876e47664a3e2"),
    "08047F40_initial_deploy_dispatch": (battle_loop_module.GBA_BATTLE_INITIAL_DEPLOY_DISPATCH_ADDR, "384c8e816f57dba7c79878b1d94571a57ad25021152da2c3da6cdcf41c16ca59"),
    "08047FCC_initial_deploy_wrapper": (battle_loop_module.GBA_BATTLE_INITIAL_DEPLOY_WRAPPER_ADDR, "f85d47de00677f08ba0a5ca5b794671df3ad397a95ce704bd1929a124daa0353"),
    "0804822C_initial_deploy_attacker_loop": (battle_loop_module.GBA_BATTLE_INITIAL_DEPLOY_ATTACKER_LOOP_ADDR, "d4c37b933f5a0b053ca790a568e59ae8728160db8c08a08e7fb8429fde48bb68"),
    "08049100_initial_deploy_side_loop": (battle_loop_module.GBA_BATTLE_INITIAL_DEPLOY_SIDE_LOOP_ADDR, "f8356e5f17d9afc4ca4556d3e3023b2351238fa9a0251b0215f2e805dc75ed89"),
    "0804D9EC_deploy_special_shared_collector": (battle_loop_module.GBA_BATTLE_DEPLOY_SPECIAL_SHARED_CAPABILITY_COLLECTOR_ADDR, "c418023c9b75fe8c14364cb32368002c456444f916e5b05af3e3a2b515e729d6"),
    "0803DD7C_deploy_available_predicate": (battle_loop_module.GBA_BATTLE_DEPLOY_AVAILABLE_PREDICATE_ADDR, "e6ec79ef62cd99bae94bc7bee89f7ae8ccd3553af3c378e7a315482cb962e8b0"),
    "08040404_deploy_mode_unit_score": (battle_loop_module.GBA_BATTLE_DEPLOY_MODE_UNIT_SCORE_ADDR, "692497eb544ca350d4c84e9ced409ad49846fe525fd40fd38df12a4fe7df0c6f"),
    "0802DFD4_deploy_mode_strength_hundreds": (battle_loop_module.GBA_BATTLE_DEPLOY_MODE_STRENGTH_HUNDREDS_ADDR, "1f8ba020844059a58654bce70fa55dcfd84c2815d10264ebba92c5c79c33b2ee"),
    "08047770_deploy_xy_write": (battle_loop_module.GBA_BATTLE_DEPLOY_XY_WRITE_ADDR, "7ed3a8dc90153572cc387a114fee90e82a756f3c9c2defe10a42395dcf41b39a"),
    "08047A58_deploy_fixed_selector": (battle_loop_module.GBA_BATTLE_DEPLOY_FIXED_SELECTOR_ADDR, "01754dded7f5c985841565b7d8dce73c91796f70d542eb2f0dd6b0f16eb73631"),
    "08047CD4_deploy_weighted_selector": (battle_loop_module.GBA_BATTLE_DEPLOY_WEIGHTED_SELECTOR_ADDR, "82f0040122f34105e6d52271eae85551ecf958f75ebf9bc545c07d4521013098"),
    "08047EA8_deploy_random_selector": (battle_loop_module.GBA_BATTLE_DEPLOY_RANDOM_SELECTOR_ADDR, "957dff1a914bfacceaf281c88dd5ea4ccc6c9332edf041bf26f03bd315b2fe2f"),
    "08047990_deploy_grid_builder": (battle_loop_module.GBA_BATTLE_DEPLOY_GRID_BUILDER_ADDR, "e11b046d061af151206876b7673ee0e10fdc11e07cb0659978c0205775b7481d"),
    "0803DAFC_deploy_cell_predicate": (battle_loop_module.GBA_BATTLE_DEPLOY_CELL_PREDICATE_ADDR, "e32c6aea6b67328c5387044aea9f9e6dc7378745f0ed48b977c41a396ed1b421"),
    "0803DCB4_deploy_cell_and_siege_predicate": (battle_loop_module.GBA_BATTLE_DEPLOY_CELL_AND_SIEGE_PREDICATE_ADDR, "f2eb0e14921df0091d969ab037dcf17fd4b324a49397931461f688b64cf2e6b1"),
    "0802D028_deploy_score_distance": (battle_loop_module.GBA_BATTLE_DEPLOY_SCORE_DISTANCE_ADDR, "4b783adacfcda5b09d139d7e9b104ea423ce2cc65be01d957e1b15ab26e4d44a"),
    "08047944_deploy_class0_terrain_probe": (battle_loop_module.GBA_BATTLE_DEPLOY_CLASS0_TERRAIN_PROBE_ADDR, "afdd9121e686d373820de2f5c9d6b814f074499d42f32979793c6343d9faa71c"),
    "0803DF44_deploy_raw_marker_0b_probe": (battle_loop_module.GBA_BATTLE_DEPLOY_RAW_MARKER_0B_PROBE_ADDR, "fe5b8cd89dd9e0bbf6246a2b8c814712ff7381ca77578455252750163884bcd4"),
    "0805BA64_terrain_cavalry_gate": (battle_loop_module.GBA_BATTLE_TERRAIN_CAVALRY_GATE_ADDR, "918ab2d400c82d50286e1a14e9eb5544f635295568fd9793574a8f82daf636ff"),
    "080474F0_template_loader": (battle_init_module.GBA_BATTLE_TEMPLATE_LOADER_ADDR, "dccc366414ca7678d1988f4f52c2605a4fc0fe21b2b380b9693658e27df93ac0"),
    "080BAEFC_template_graphics_transfer": (battle_init_module.GBA_BATTLE_TEMPLATE_TRANSFER_ADDR, "1bf5b8592dc43827c6a0e44b2ddc837c3aaeb255d788161f80e8e6ba15bdd880"),
    "080BAF68_init_materialize": (battle_init_module.GBA_BATTLE_INIT_MATERIALIZE_ADDR, "ccd62e9f74940757c3cfd4df60b1b4a4930f9467efaa4e0b9f99f01c6a19be1d"),
    "080BA3E8_init_entry_officer_setter": (battle_init_module.GBA_BATTLE_INIT_ENTRY_OFFICER_SETTER_ADDR, "8216f3d90345ced04a4f82b76a645c7a565585de89d7045cd971c961336d6f02"),
    "080BA410_init_entry_officer_getter": (battle_init_module.GBA_BATTLE_INIT_ENTRY_OFFICER_GETTER_ADDR, "1f3374aeeefd02280debcb69fe25db6cd638e953a3c3502bcc8c21b1d32d8c12"),
    "080BA424_init_entry_active_set": (battle_init_module.GBA_BATTLE_INIT_ENTRY_ACTIVE_SET_ADDR, "9d63cc2c8924f410434546c88af131762cdcf88e6326146085047871caac2bef"),
    "080BA478_init_entry_active_get": (battle_init_module.GBA_BATTLE_INIT_ENTRY_ACTIVE_GET_ADDR, "f69394b60d834d835ed426cc72589b44a973be359bcfae4c16ee7e1c04b2fed4"),
    "080BA464_init_entry_active_clear": (battle_init_module.GBA_BATTLE_INIT_ENTRY_ACTIVE_CLEAR_ADDR, "698a56a8afd39007486b5cd26595898a1b595cfecc6a75048af5ee916ebbb3c8"),
    "080BA48C_init_entry_processed_get": (battle_init_module.GBA_BATTLE_INIT_ENTRY_PROCESSED_GET_ADDR, "4c0143e3bce2d79279c1f03da6313d92d7fcc448e5b1e4ca963321dfbc0f047f"),
    "080BA914_init_entry_clear_scene": (battle_init_module.GBA_BATTLE_INIT_ENTRY_CLEAR_SCENE_ADDR, "a97d40fb69a3bf2c0d6ae2a9ed1bb2aa3ecdafbd04f759d52b3eb6000e25a052"),
    "080BA958_init_entry_clear_no_scene": (battle_init_module.GBA_BATTLE_INIT_ENTRY_CLEAR_NO_SCENE_ADDR, "67aaf95f3608ec35fd704ca3987cc5c33578957d7cb4fadcabfeb5c031ab663c"),
    "080BA04C_init_entry_descriptor_apply": (battle_init_module.GBA_BATTLE_INIT_ENTRY_DESCRIPTOR_APPLY_ADDR, "805f7f8ac9750e1dcf3e2b0bec0111a9ac92d67fd3f8d12e59a0d242e8ac1c1a"),
    "080B9F44_init_entry_tile_materialize": (battle_init_module.GBA_BATTLE_INIT_ENTRY_TILE_MATERIALIZE_ADDR, "14f338ccffc2f1a9b16f76d51a5ca114f286d1d2b5320af3aa7aee80e65c2c34"),
    "0805A68C_runtime_b_base_helper": (battle_init_module.GBA_BATTLE_RUNTIME_B_BASE_HELPER_ADDR, "5857c87889a6b56d526225935fcb196c497bf9161e0703462718ac430d09cb71"),
    "0805A6B8_runtime_b_linked_root_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_LINKED_ROOT_GETTER_ADDR, "a3f3ca5b0096454d3716e210970e94d8f1a0491d880d96847966efc1e1153750"),
    "0805A6DC_runtime_b_linked_root_setter": (battle_init_module.GBA_BATTLE_RUNTIME_B_LINKED_ROOT_SETTER_ADDR, "d007d105df327a83d55a7d95adb30657dc542ab507591e8de07778ac8826ef6c"),
    "0805A738_runtime_b_x_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_X_GETTER_ADDR, "0a3fe0efdd99b082c4a9f97e9f6eb1cf068abd03257e456f5957bf477a68faf5"),
    "0805A75C_runtime_b_y_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_Y_GETTER_ADDR, "486f2c8704e0da54268ed11af443c2e662382892945de3df57e9648149b08c8e"),
    "0805A780_runtime_b_xy_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_XY_GETTER_ADDR, "aa8621c0cc09d8e7d2bd0c6b756c527d961cb5ec2addd8fcd10a9be3aad29389"),
    "0805A890_runtime_b_mode_next_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_MODE_NEXT_GETTER_ADDR, "e5fb1de3d4d48513a4b1419b6a40a4cf05e39020b61cfc6814e3ab0a24139c35"),
    "0805AB40_runtime_b_linked_next_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_LINKED_NEXT_GETTER_ADDR, "de33cdfc413a5891b7217abee8b0bc67deb751214295959cc652f763f9767eb9"),
    "0805AB64_runtime_b_linked_next_setter": (battle_init_module.GBA_BATTLE_RUNTIME_B_LINKED_NEXT_SETTER_ADDR, "fe5148a68b8be269eedfe229915e8da7bc825aff5a38af534c4550f45cb0a67a"),
    "0805ACF8_runtime_b_troop_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_TROOP_GETTER_ADDR, "f62295cac83d85cf19dd78e24c49a00c98d49c497206ebd66c7a935404c3e283"),
    "0805AD1C_runtime_b_troop_setter": (battle_init_module.GBA_BATTLE_RUNTIME_B_TROOP_SETTER_ADDR, "c1ab7309c45b29693f4bd7f30fa6dc6896f2f99249bcf56fe2d24d73fe7781ac"),
    "0805BA08_runtime_b_flags1a_unittype_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_FLAGS1A_UNITTYPE_GETTER_ADDR, "cc6c4d05e3b47b2b9b7b9e81c349646f439e2b1683d0f116943c1e45dd7bf908"),
    "0805BC24_runtime_b_battle_class_getter": (battle_init_module.GBA_BATTLE_RUNTIME_B_BATTLE_CLASS_GETTER_ADDR, "61bfef9536c0bf1d41668753381a434744168de51f3cfbc00cc6202d9aab758b"),
    "0805B6F8_runtime_b_readiness_seed": (battle_init_module.GBA_BATTLE_RUNTIME_B_READINESS_SEED_ADDR, "184d09005fc30e0ddbb284c735a0d87e49f174c05b2e9283c951e083a44f3354"),
    "080BA194_placement_descriptor_builder": (battle_init_module.GBA_BATTLE_PLACEMENT_DESCRIPTOR_BUILDER_ADDR, "8c021efaee37119c690671fc54e43e3f34e5007819047cfd5119dfebb3014cc1"),
    "08093388_victory_settlement_shell": (battle_loop_module.GBA_BATTLE_SCENE_VICTORY_SETTLEMENT_SHELL_ADDR, "8f40c69d928e189514ef6333f49256b86cd9ab73e4732a4026eaa3ca712ccf86"),
    "080A8960_city_owner_force_getter": (battle_loop_module.GBA_BATTLE_CITY_OWNER_FORCE_GETTER_ADDR, "c58a60f3ee4392c5564dec609db71a1277c01c4d171f143f04036dd038a74580"),
    "08006F48_officer_owner_force_getter": (battle_loop_module.GBA_BATTLE_OFFICER_OWNER_FORCE_GETTER_ADDR, "e80d9e400ec8d7f339f6ed2bd67f4d670e78a67634265bf0afa3310a0b0a9ed8"),
    "080AC36C_retreat_city_list_builder": (battle_loop_module.GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR, "2933c27c7ed7a7454eb4f8ec89f3b2348a77175bffd92e293bf04df723ee02a3"),
    "080AA7C8_retreat_city_neutral_predicate": (battle_loop_module.GBA_BATTLE_RETREAT_CITY_NEUTRAL_PREDICATE_ADDR, "255d050ad92af037d979d537938461eeb54aae8531f557d33aa6f608a6fe5738"),
    "08058294_retreat_mode_menu": (battle_loop_module.GBA_BATTLE_RETREAT_MODE_MENU_ADDR, "c5ed41e3340bdf1726d5f8c2e2e96fc1f46d5524fa2b4ccae453d8037cddc57c"),
    "080585C0_all_army_retreat_target_selector": (battle_loop_module.GBA_BATTLE_ALL_ARMY_RETREAT_TARGET_SELECTOR_ADDR, "6d6f43f9d2289938614f966b5fe4782182f45ae43158a43337d231a2c06538e5"),
    "0805899C_waiting_officer_subset_retreat": (battle_loop_module.GBA_BATTLE_WAITING_OFFICER_SUBSET_RETREAT_ADDR, "5a20d5c66094b9afc36666e7c459c48b92ffd5c851fd517fd8ec9671d170ecab"),
    "080583D0_retreat_waiting_target_selector": (battle_loop_module.GBA_BATTLE_RETREAT_WAITING_TARGET_SELECTOR_ADDR, "3a2eacbc8bf869f20e3f794fc89579185b1894908c8445877da22b74106de977"),
    "080588EC_retreat_waiting_officer_apply": (battle_loop_module.GBA_BATTLE_RETREAT_WAITING_OFFICER_APPLY_ADDR, "a835d1ddf378c3b2bd6012fe42b3d278011f5eeafa84ad281f9e4da4771e32e6"),
    "08058760_retreat_prisoner_target_selector": (battle_loop_module.GBA_BATTLE_RETREAT_PRISONER_TARGET_SELECTOR_ADDR, "a4f12392f0875e946dc2f35835b31e1fc3340370a4e74449258a024b0744ac1d"),
    "08058B30_retreat_prisoner_target_apply": (battle_loop_module.GBA_BATTLE_RETREAT_PRISONER_TARGET_APPLY_ADDR, "c11884b40aa4fff3d69002f9d384d79e282a843157cdc8ed2a91e45a2929c24d"),
    "080411FC_retreat_prisoner_city_transfer": (battle_loop_module.GBA_BATTLE_RETREAT_PRISONER_CITY_TRANSFER_ADDR, "64e5f5def5a837d87fffc35d330a8956d5bcf091b1aa1cbfbc621704143bf5f3"),
    "080572A0_retreat_pursuit_writeback": (battle_loop_module.GBA_BATTLE_RETREAT_PURSUIT_WRITEBACK_ADDR, "e2e44f001208e6f0ca5127d0d77fa1551fd3f57f8e42fea31788f87b4c0138c7"),
    "0800A9E4_officer_list_builder": (battle_loop_module.GBA_BATTLE_OFFICER_LIST_BUILDER_ADDR, "ee9e078519edbf6f6be0e37482a5cd6192a7ee0f7c2e50d40bf4c6feb3075660"),
    "0800A5CC_officer_list_filter": (battle_loop_module.GBA_BATTLE_OFFICER_LIST_FILTER_ADDR, "8881cb41f72bfd76a2ffb90945884bcf194d7055b925f3f652ffe0b9fe2f0302"),
    "080AC090_city_candidate_filter": (battle_loop_module.GBA_BATTLE_CITY_CANDIDATE_FILTER_ADDR, "c794212a6de4ded73e8bc6eaaf51be06aaf483f150a3c3c7e3ecc7382f7ed5d2"),
    "080AC458_city_candidate_exists": (battle_loop_module.GBA_BATTLE_CITY_CANDIDATE_EXISTS_ADDR, "93683c3169a112d920c9b41657e52217f89e3fb07cfeec574ee9650a8a48f8fa"),
    "08056FC0_retreat_city_list_clear": (battle_loop_module.GBA_BATTLE_RETREAT_CITY_LIST_CLEAR_ADDR, "68af1bdf4efb70c0b371bdb971bf58ea700fb6886c1dbc2e27a4bfb56dd04bd5"),
    "080A8564_city_gold_getter": (battle_loop_module.GBA_BATTLE_CITY_GOLD_GETTER_ADDR, "7977da0244319626d92d201a55e170cc7345676bb6186ab0d24026c3edfdfaa8"),
    "080A85C4_city_gold_add": (battle_loop_module.GBA_BATTLE_CITY_GOLD_ADD_ADDR, "c5afcab7ecd0941dbb609fec5c68195f134dbdb40891a485276c8f95de5f4ba4"),
    "080A8608_city_gold_subtract": (battle_loop_module.GBA_BATTLE_CITY_GOLD_SUBTRACT_ADDR, "03e043e2a524dd921893e2b6f0de24ecf1ac01978ee3719b09822578aeac8a0d"),
    "080A8644_city_food_getter": (battle_loop_module.GBA_BATTLE_CITY_FOOD_GETTER_ADDR, "715f86199fe9c6b78fad9fad4300b52884e886e4013b504ae0abdc3ebe932f50"),
    "080A86A4_city_food_add": (battle_loop_module.GBA_BATTLE_CITY_FOOD_ADD_ADDR, "e6b85b1aa56a07ef2b12716e3c192f2fb325921b8f2e2f1423c5e6f78a981a83"),
    "080A86E8_city_food_subtract": (battle_loop_module.GBA_BATTLE_CITY_FOOD_SUBTRACT_ADDR, "51f711cff61758289273433454fb4d76896b390f37164de68b735a42a04a8167"),
    "08006DC8_officer_lane_getter": (battle_loop_module.GBA_BATTLE_OFFICER_LANE_GETTER_ADDR, "00f01505e1aa5b3befe69c834d9c58bd443b15eb9cddea8fd60ac5038b806d3d"),
    "080A8724_city_metric_getter": (battle_loop_module.GBA_BATTLE_CITY_METRIC_GETTER_ADDR, "3b7e81d9009249e5ee6fb0bcd907612e4f1c5080ab00f7fb483221afe3076760"),
    "080AAACC_city_neighbor_slot_getter": (battle_loop_module.GBA_BATTLE_CITY_NEIGHBOR_SLOT_GETTER_ADDR, "257629fdf89818e62f4d29e857f47dc10049280a6ae6e455f260ed195ee6d63b"),
    "0803FE9C_mode_ring_head_getter": (battle_loop_module.GBA_BATTLE_MODE_RING_HEAD_GETTER_ADDR, "319dde7c2ffe2dda797326deda5f772ca3a4fbc59bfa7d8f4c7c9d13e5e8366f"),
    "08040834_mode_ring_collector": (battle_loop_module.GBA_BATTLE_MODE_RING_COLLECTOR_ADDR, "2c19929e17db1bc8275a9bca3882cc6209436448537095f9aba349b9f908a56a"),
    "08040AC0_mode_linked_root_collector": (battle_loop_module.GBA_BATTLE_MODE_LINKED_ROOT_COLLECTOR_ADDR, "2a94cee042a4a06e2f06ebebd8015c1235dc26ddf045eb4181d545f38eab8687"),
    "08040674_mode_weighted_b15_average": (battle_loop_module.GBA_BATTLE_MODE_WEIGHTED_B15_AVERAGE_ADDR, "dd2989b5f59a28d0eef3f038cb7efc4f9aa7494b746eb15797e1b7c21f8dff4a"),
    "0805BD18_officer_side_getter": (battle_loop_module.GBA_BATTLE_OFFICER_SIDE_GETTER_ADDR, "4c0a95962e8715684234d88907f891cec169691292ca557ea865406f41f9bf18"),
    "0805BD98_linked_root_active_head_test": (battle_loop_module.GBA_BATTLE_LINKED_ROOT_ACTIVE_HEAD_TEST_ADDR, "7ac3a5be685846814dca9de172851c302f2672a9f130d20c0dc3bdaae0a25d79"),
    "0805C5DC_current_officer_gate": (battle_loop_module.GBA_BATTLE_CURRENT_OFFICER_GATE_ADDR, "ee59fe91e191e0939b38b22a5faeff4e5eaf0ee69d1e39d0e91cf9407a7b3f3d"),
    "0805BEA8_runtime_b_head_active_bit": (battle_loop_module.GBA_BATTLE_RUNTIME_B_HEAD_ACTIVE_BIT_ADDR, "0d58fa3933f7b4fee61b7d7f2cbb397c284483434f930c286f319c973030e7ca"),
    "0805C0DC_runtime_b_supply_carry_bit": (battle_loop_module.GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_BIT_ADDR, "dfb4b2dc52a55665822ec7c1922e63652febf45d6ee1a0a90c5a024cd60dccc4"),
    "0805C08C_runtime_b_supply_carry_setter": (battle_loop_module.GBA_BATTLE_RUNTIME_B_SUPPLY_CARRY_SETTER_ADDR, "56cf867f21213aabea5841c60a01075bfad9b4afe3ff6dbd50c4d1d10d15b2ae"),
    "0805AEE8_runtime_b_morale_getter": (battle_loop_module.GBA_BATTLE_RUNTIME_B_MORALE_GETTER_ADDR, "c44029caad9ad2d2fb1928c1bf123446e5861c70be2a7acbc9e3ca1fd0c74ce7"),
    "0805AF48_runtime_b_training_getter": (battle_loop_module.GBA_BATTLE_RUNTIME_B_TRAINING_GETTER_ADDR, "c2cdd2a6455ed7a5f2f515c4bc5ba30d161729f66c3d65353719771afaef87c0"),
    "0805ECA4_run_away_status_clear_tail": (battle_loop_module.GBA_BATTLE_RUN_AWAY_STATUS_CLEAR_TAIL_ADDR, "37c2061714ae877cb905200e55d9298ca71bb11d6aa8b8be03b76e9fe8f4062a"),
}

GBA_BATTLE_SETTLEMENT_ROM_BODY_SHA256 = {
    "080097AC_simple_owned_chain_remove": (0x080097AC, 0x080098D0, "e91971afcf23e2c8414b965a4e9e073e43462034784a135ecdaf1469f96434c8"),
    "08041028_settlement_map_sweep": (0x08041028, 0x080410C0, "5f022bc928f37b66e27f6c2a420d37b5921a805b31576c0cd93c6bdc87b84ab4"),
    "0805CD38_officer_runtime_reset": (0x0805CD38, 0x0805CDD4, "390993d5a9e84f0003b8f23a05f8234d938ab7344a2d499b9f2972ff454d4d79"),
    "0805E820_city_troop_settlement": (0x0805E820, 0x0805EA54, "075d2403f131915551f23dde2631f4ccbe899755acbd894b227799a02ea814ad"),
    "0805EA54_battle_officer_strategic_settlement": (0x0805EA54, 0x0805ECA4, "2662c73af0930c78da4755971130c05299c739cf4d9ee1761d6400c34ff97978"),
    "080A9550_city_auto_xbow_add": (0x080A9550, 0x080A9594, "bb2377e138c566e311fee5b06d9c495f0cf2d0055c80c79d989bbc0bfaa50d4e"),
    "080A963C_city_catapult_add": (0x080A963C, 0x080A9688, "38b68704678fec4bee3684f1f236656f6c8b362f82802e5efd6e9840f8a8217d"),
    "080A9734_city_battering_ram_add": (0x080A9734, 0x080A9780, "bf284f7e908ccf8cb808d06befe7b18f1e000870d3032b1ee37d20597023fd8b"),
    "08097734_war_prelaunch_selected_scan": (0x08097734, 0x080978CC, "1a79612d51b4d5f09ac5fadec2aabf7803d367eb718ffc2cce06418a8681fce9"),
    "0808B7C4_capture_city_owned_chain_clear": (0x0808B7C4, 0x0808B814, "7516f928808b301e8b0672f90941d2541a9337ef23845a03407105a5f85d250a"),
    "0805EE54_capture_city_officer_remove": (0x0805EE54, 0x0805EEA0, "b8ba5264c8569c60a5aef4c9be4a2e3b9aa0181b9d25c5ce35ff4c5ab0b61503"),
}

GBA_BATTLE_MODE_DISPATCH_ROM_BODY_SHA256 = {
    "0800BEF4_stable_score_sort_dispatch": (0x0800BEF4, 0x0800BFB2, "ed6558ef85c1bb547ad30d923736fdda21223919621e709eb8ad99e36e12e793"),
    "08023594_current_mode_auto_order_score": (0x08023594, 0x08023690, "0853c5c1b4048492a97cfd96ff794993e27b5eb3b45ecf53020d5bf446e806f1"),
    "08023690_mode_preview_unit_gate": (0x08023690, 0x08023708, "b4d008dd4967c1e6920d3a9e6af1246990315dd3e82ac151d13eb5f670f7b084"),
    "08023708_mode_preview_scan": (0x08023708, 0x08023780, "e564fc7de2199193b51727d9bab91074eba979fe3517053c9871d57e58fec568"),
    "08023780_current_mode_auto_strategy": (0x08023780, 0x08023A4C, "6a22574fba09fabb928ef50efda1bab154cb4c623b4085fae9fce63f05147d45"),
    "0804C818_early_per_step_command_gate": (0x0804C818, 0x0804C990, "42b65bc191a90d7889aea7d7d6ab074c966d347dd5bf1cafd35f675031a8f95f"),
    "0804C990_taiki_kaifuku": (0x0804C990, 0x0804CA38, "79c0663a5e61736570ebe59816cd177b9bde57078b30c248ad828c03028ecb98"),
    "0804CA38_taiki_fire_supply_decay": (0x0804CA38, 0x0804CA7C, "96290543f785bda3447e9426fe42ccdfb1206824a95c881900d8351d097f94cf"),
    "0804CA7C_taiki_fire_unit_apply": (0x0804CA7C, 0x0804CB40, "e757de06eed6a7b1a0e93d00c1000872b1d3a63a55ecf3644b82d2f44f128cb3"),
    "0804CB40_taiki_fire": (0x0804CB40, 0x0804CBD4, "61c381234ca43e78c8136f37f7a3a40c9420539a64eca5a96dcfed09705aadca"),
    "0804CBD4_set_turn_table": (0x0804CBD4, 0x0804CD3C, "477c232721a2eee8c15ca6ccb025fe327ec4496866f41739e410a979f785d64c"),
    "0804CD3C_turn_order_loop": (0x0804CD3C, 0x0804CE8C, "01b728d7cc516e883833073312d5b2be2c93af70873dc856a20d2686bfb7d450"),
    "0805B23C_wait_recovery_capped_add": (0x0805B23C, 0x0805B298, "b32dad689e0edc6507a4af1cca3be8703d8600a322577cc7d894668ca981a6de"),
}

GBA_BATTLE_RESULT_ROM_BODY_SHA256 = {
    "0803EE64_ruler_defeat_bits_getter": (0x0803EE64, 0x0803EEA8, "0ed77b8d786799c6bb124721388025013929992124077f41b47ce7e0ac0fc417"),
    "0803EEA8_gate_state_getter": (0x0803EEA8, 0x0803EEC4, "19d5a008d772dd175bee1cddc645f4258694c500d1c83deddba05c69eba9c648"),
    "0803F000_battle_mode_predicate": (0x0803F000, 0x0803F024, "d3f30d21053ae1d1401d9c7b86caef6de309a9a8f1402f57161677f02e9cd95a"),
    "08040834_mode_root_collector": (0x08040834, 0x080408F4, "aecc8b9661ee14b30fd9fbcf75e59433dc0ad937588bd8f280f395bf31e765a7"),
    "0804A93A_battle_stage_result_reset_window": (0x0804A93A, 0x0804A958, "84905bcd9533c0b4b460fbdf39696842104c3562af598c5d9d230442599b7534"),
    "0804ADB4_ruler_defeat_wrapper": (0x0804ADB4, 0x0804ADD8, "86fd121a59e6d76fba36bc8e28675a4826a3dcdcc5f233ac69a510560b8f90d8"),
    "0804ADD8_side_nonempty_root_predicate": (0x0804ADD8, 0x0804AE20, "aafdb98c0e0f8e7f2c0262cb39bd503950771fae811362be024927f1de283506"),
    "0804AE20_battle_result_conversion": (0x0804AE20, 0x0804AF68, "6b932897bcea4a8a9c22d7b5fba6508869fd0120519d6d73fae405dae6f62ba1"),
}

GBA_BATTLE_RESULT_0804AE20_BL_CALLS = (
    (0x0804AE26, 0x0804ADB4),
    (0x0804AE56, 0x0804ADB4),
    (0x0804AE9E, 0x0804ADD8),
    (0x0804AED6, 0x0804ADD8),
    (0x0804AF14, 0x0803F000),
    (0x0804AF20, 0x0803EEA8),
)
GBA_BATTLE_RESULT_0804ADB4_BL_CALLS = ((0x0804ADC4, 0x0803EE64),)
GBA_BATTLE_RESULT_0804ADD8_BL_CALLS = ((0x0804AE04, 0x08040834),)
GBA_BATTLE_RESULT_08040834_BL_CALLS = (
    (0x08040854, 0x0803FE9C),
    (0x08040878, 0x0805A890),
    (0x0804088A, 0x0805BD98),
)
GBA_BATTLE_RESULT_0804A93A_BL_CALLS = ((0x0804A93C, 0x08040DE8),)
GBA_BATTLE_RESULT_0804AE20_DIRECT_CALLERS = (
    0x08023562,
    0x0804BC7E,
    0x0804BCD0,
    0x0804BFDC,
    0x0804CE30,
)
GBA_BATTLE_GATE_CAP_TABLE_ROM = (
    0x081E3938,
    bytes.fromhex(
        "825a6e64785a645046508246965a788c463c82643c5a467850506e46643c3c46"
        "8c6e4650468c5064783c5a"
    ),
    "6cd9171bbbd7ae9e52a921f590fa788050af1526536bc008632c2b104132f6be",
)

GBA_BATTLE_TAIKI_0804C990_BL_CALLS = (
    (0x0804C99A, 0x08070924),
    (0x0804C9A4, 0x0803FE9C),
    (0x0804C9CA, 0x0805A890),
    (0x0804C9F2, 0x0805AB40),
    (0x0804CA00, 0x0805C15C),
    (0x0804CA14, 0x0805B23C),
)

GBA_BATTLE_TAIKI_0804CA38_BL_CALLS = (
    (0x0804CA48, 0x0803DA04),
    (0x0804CA5A, 0x0807104C),
    (0x0804CA6C, 0x0803DAB0),
)

GBA_BATTLE_TAIKI_0804CA7C_BL_CALLS = (
    (0x0804CA90, 0x0805ACF8),
    (0x0804CA9E, 0x0807104C),
    (0x0804CAB0, 0x0805AD9C),
    (0x0804CAC8, 0x0805AD1C),
    (0x0804CAD4, 0x0805AF0C),
    (0x0804CAE0, 0x0805AF6C),
    (0x0804CAEA, 0x0805C0DC),
    (0x0804CAFC, 0x0805BD18),
    (0x0804CB08, 0x0803D9B0),
    (0x0804CB14, 0x0805C0DC),
    (0x0804CB26, 0x0805BD18),
    (0x0804CB30, 0x0804CA38),
)

GBA_BATTLE_TAIKI_0804CB40_BL_CALLS = (
    (0x0804CB50, 0x08070924),
    (0x0804CB5A, 0x0803FE9C),
    (0x0804CB82, 0x0805A890),
    (0x0804CB90, 0x0805C614),
    (0x0804CBA2, 0x0805C15C),
    (0x0804CBB4, 0x0804CA7C),
)

GBA_BATTLE_TAIKI_0805B23C_BL_CALLS = (
    (0x0805B256, 0x08007E10),
    (0x0805B264, 0x0805B0B4),
    (0x0805B276, 0x080711D4),
    (0x0805B284, 0x0805B200),
)

GBA_BATTLE_INIT_ACTIVE_ROM_BODY_SHA256 = {
    "08047770_deploy_xy_and_active_head_apply": (0x08047770, 0x08047878, "ab5b39f098b0e99394c16f63b7d4234195d4bcc1fae5fbfa99f4cee0772a6a45"),
    "0805BDD0_linked_root_active_head_setter": (0x0805BDD0, 0x0805BE20, "98945a17611545fd2c827e8c2cf4c349b4517bb1915986ba13fc1c359a68ea5a"),
    "080BA424_init_entry_active_set": (0x080BA424, 0x080BA464, "9d63cc2c8924f410434546c88af131762cdcf88e6326146085047871caac2bef"),
    "080BA464_init_entry_active_clear": (0x080BA464, 0x080BA478, "c2b8fbc9785c8a1c1d3bfecb84c051a62eec3b5bb2c82f864d7114244f5be648"),
    "080BA478_init_entry_active_get": (0x080BA478, 0x080BA48C, "b6ea27c36633a2f8e82d499be3f5bbecb4a2ac9a6d52d25a9ebee5b480e26311"),
    "080BAF1C_init_sentinel_officer_set": (0x080BAF1C, 0x080BAF44, "9d545bd8e73aa65e36e751659b86ab2b519bcf24549ee8a4049a0d6bd41ed639"),
    "080BAF44_init_real_entry_predicate": (0x080BAF44, 0x080BAF68, "db83c57f277ff6d2f1cd22f7362920e32817eacae60e480861f718d789f74caa"),
    "080BB660_init_active_set_by_officer": (0x080BB660, 0x080BB6C0, "e6ff6c28718cab140f461d9ce36ff6578e244f605b41e4a84f72ce74fafe88af"),
    "080BB6C0_init_active_set_all": (0x080BB6C0, 0x080BB714, "63133de998366238051623d05fc8f2de5a6e29c9f3ccea9a4cba5a6e9e9a24b7"),
    "080BB714_init_active_clear_by_officer": (0x080BB714, 0x080BB774, "51ca23609c6e93194edd07448771323233b7482178016b3948c0a2a8ea45998c"),
    "080BB774_init_active_clear_all": (0x080BB774, 0x080BB7C8, "a5ff851841adce52f41d5716bc38ea294bc93ad0be353f47b78e1cfeb4fd1b99"),
    "080BB7C8_init_active_summary_rebuild": (0x080BB7C8, 0x080BBD6C, "b9dd87e9e804f0ee2dbe4f716cd3523dfc3822042b3c4e6df19ca40971668954"),
}

GBA_BATTLE_INIT_WORK_ROM_BODY_SHA256 = {
    "0800020C_power_on_ewram_clear": (0x0800020C, 0x08000242, "43c9e3ecec90e9d032136b969bb4733f0c798a167d7e38c6a909df145d8835a1"),
    "0803F428_current_work_tail_clear": (0x0803F428, 0x0803F478, "9999eb6efa5f0f47e0072b41c1a240704c0014f06cf88380ea9cf82d5c4bd92c"),
    "08040C58_current_work_occupancy_clear": (0x08040C58, 0x08040C7C, "ae424380ceb06f18c7474ed6509587cf3b6efddcd1b5c69c30c9f94d4eb6fc00"),
    "08040C7C_current_work_occupancy_rebuild": (0x08040C7C, 0x08040DE8, "14d66b85e31db757da957a747694558b547116224ed53ddf0e0e9b64326f9a07"),
    "080410C0_current_work_mode_head_cache": (0x080410C0, 0x0804113A, "740a36973c58f1087066cdc45afc784fc174bdc90edff0ec4b065974af1d6e72"),
    "080414EC_saved_city_work_restore": (0x080414EC, 0x0804151C, "5ac3cbfb529e061871823753f2be58cca9a525fb4265a817071d9849610e9d17"),
    "080474BC_battle_graphics_resource_load": (0x080474BC, 0x08047540, "b20ffc5959c0aedf56e978a9f7683c4151e8cbf380df050e16d98011b8a34da7"),
    "08047578_current_battle_work_fresh_init": (0x08047578, 0x08047668, "f09d01a6209a309aabe453218b19548ece1b76ee3c01a2b4cc6d9b8c498df882"),
    "080476C0_current_battle_work_parent": (0x080476C0, 0x08047770, "c65bcc1800cf208843e04f83441420724fa4cd6b2f93ef1316c7666004a51211"),
    "0804AA38_battle_scene_fresh_entry": (0x0804AA38, 0x0804AC34, "1faf14ea84389d41b761c405d4a2421de69db7024438adde52160e8db43dbe84"),
    "080969F0_war_source_finalizer": (0x080969F0, 0x08096CBE, "0377e2d651457d7cd1ec0efad01e1b6c9536e7cb0af4748f54eaa1b153ecc5d6"),
    "080AA514_city_flags56_mask_test": (0x080AA514, 0x080AA558, "495edddb4b9d4fa875e38559af202b78ff6ac8a74726419c008b3550e387303c"),
    "080AA790_city_blocked_test": (0x080AA790, 0x080AA7C8, "ada20a1a3f7d389caec34b94a037a0e2116ce7b416d4fa27d901b3cf8a6b46e4"),
    "080BAE44_post_battle_init_work_clear": (0x080BAE44, 0x080BAEA0, "4f6d6a0605fc408c362c233ea054fe15fd182e546f757a1c0e7628c8a8da539b"),
    "080BAEA0_load_success_init_work_clear": (0x080BAEA0, 0x080BAEFC, "40eca95eb015606178963659a1198c22ba8d77fe4bf813c5dc2ec7f4e6293164"),
    "080BAEFC_battle_graphics_transfer": (0x080BAEFC, 0x080BAF1C, "99d5e77e2a9f2718a13ee3ec86b552e96443ecf8a5df2e656125296a402b9328"),
    "080BAF68_init_entry_materialize": (0x080BAF68, 0x080BAFDA, "7287b4e0aa6571ad5a049c84c3dc3d2586547865351d6218ceff152f641f8501"),
    "0805A8E0_mode_insert_to_init_work": (0x0805A8E0, 0x0805A924, "190168c8eb68724a3db4522de841b38a94b144ba35052fad5463e149b73765b2"),
}

GBA_BATTLE_INIT_WORK_DIRECT_CALLERS = {
    0x08040C7C: (0x08040E10,),
    0x08047578: (0x080476D8,),
    0x0804A894: (0x0804D29A,),
    0x080BAE44: (0x0804E314, 0x0808B948),
    0x080BAEA0: (0x0804C35A,),
    0x080BAEFC: (0x08047534,),
    0x080BAF68: (0x080BDBD0,),
    0x080BB178: (0x08040CD8, 0x0804772A, 0x0805A8F2),
}

GBA_BATTLE_CURRENT_CITY_WORK_RESTORE_080414EC_BL_CALLS = (
    (0x08041508, 0x0806AF2C),
)
GBA_BATTLE_CITY_FLAGS56_080AA514_BL_CALLS = (
    (0x080AA52C, 0x080A8188),
)
GBA_BATTLE_CITY_BLOCKED_080AA790_BL_CALLS = (
    (0x080AA7B2, 0x080AA514),
)
GBA_BATTLE_CURRENT_WORK_PARENT_080476C0_BL_CALLS = (
    (0x080476C6, 0x08046CC8),
    (0x080476D8, 0x08047578),
    (0x080476FA, 0x0803FE9C),
    (0x0804771A, 0x0805A890),
    (0x0804772A, 0x080BB178),
    (0x0804774C, 0x0804754C),
    (0x0804775E, 0x08047674),
)
GBA_BATTLE_CURRENT_CITY_WORK_RESTORE_080414EC_DIRECT_CALLERS = (
    0x08013F3A,
    0x08015378,
    0x0804143E,
    0x0804AB58,
    0x080633C2,
    0x08065214,
    0x080657A6,
    0x08065C2A,
    0x0808C562,
    0x0808C616,
    0x0808C6AA,
    0x0808C6EE,
    0x08093D92,
    0x08096B6C,
    0x080C1832,
    0x080C8812,
)

GBA_BATTLE_DEPLOY_XY_08047770_BL_CALLS = (
    (0x08047792, 0x0805A7C4), (0x080477A6, 0x0805C10C),
    (0x080477B2, 0x0805BDD0), (0x080477DA, 0x0805AB40),
    (0x080477EA, 0x08007AB4), (0x080477FC, 0x0805B2E4),
    (0x08047808, 0x08007AF4), (0x0804781C, 0x08009040),
    (0x0804782E, 0x0805BED8), (0x08047854, 0x0805BF08),
    (0x08047860, 0x0805BF08), (0x0804786C, 0x0803E078),
)

GBA_BATTLE_LINKED_ROOT_ACTIVE_SETTER_0805BDD0_BL_CALLS = (
    (0x0805BDF0, 0x0805A6B8), (0x0805BDFC, 0x0805B95C),
    (0x0805BE08, 0x0805A6B8), (0x0805BE14, 0x0805B99C),
)

GBA_BATTLE_LINKED_ROOT_ACTIVE_SETTER_0805BDD0_DIRECT_CALLERS = (
    0x080477B2, 0x0805CDFC, 0x0805D16A, 0x0805D176,
    0x0805DF1A, 0x0805ED8E, 0x08072676,
)

GBA_BATTLE_EARLY_GATE_ROM_BODY_SHA256 = {
    "08009070_owner_human_predicate": (0x08009070, 0x080090AC, "eeceb091b531b241a4b0ec2a4e40c1d1ad14509ed703ab39d04f6a489ec290c5"),
    "080615D0_force_human_flag_getter": (0x080615D0, 0x08061604, "291dcd3dddde9b41b1271b17206ae55ddf5fdf3d15078a870ecae14023f7d804"),
    "0805BE20_delegated_bit_getter": (0x0805BE20, 0x0805BE58, "9b308ba352a752a2e60d685d0b6e591285dffebc6bf3e14dc1a42dc7af6c4541"),
    "0805BE58_delegated_bit_setter": (0x0805BE58, 0x0805BEA8, "e53c5cb6cbd99f9943e2729de40e1aacd70673305a97f4fd66cc4b217b14524e"),
    "0805C5DC_current_officer_human_gate": (0x0805C5DC, 0x0805C612, "87702f3993f4e155406f61296721edc727de058d3d0cb989496bea5e3e520295"),
    "0804C534_all_delegated_predicate": (0x0804C534, 0x0804C594, "2e52b601cc12e9e1760842a8fe2b7de46d81370cb92efe98790ec1c307cbe52f"),
    "0804C594_delegate_cancel_window": (0x0804C594, 0x0804C818, "69f5e86bf9893764d9f1d04beceaab69fc67122669491d9a1395dca490857a8d"),
    "0807F5F0_raw_input_getter": (0x0807F5F0, 0x0807F61C, "95d8e37c4da5ff43ea99aa806ca8806bbeabd1385eaf01e851685c89258ebde2"),
    "080B00D8_confirm_prompt": (0x080B00D8, 0x080B0108, "3243cfd72fe02083ff37cc75730cd9f4b11c5241741fe29618116db79c1d7793"),
}

GBA_BATTLE_PLAYER_ENTRY_ROM_BODY_SHA256 = {
    "08040340_current_mode_no_eligible": (0x08040340, 0x08040404, "f8a6c74fd01598fd31213da92a473c7ee7eea429df6b07c380ec43b6dbf82461"),
    "0804AF68_end_all_commands": (0x0804AF68, 0x0804B01C, "de68ef4ca35592b62bd1f8c4db86dd9528c7c9c507e2ecbf2ff52227f11aa9e9"),
    "0804C088_selected_unit_activate": (0x0804C088, 0x0804C200, "248406f842a685dcf505d9dc3b9a2e899ad714b6d85de1442a83cdead0ee8f36"),
    "0804C3FC_player_step_wrapper": (0x0804C3FC, 0x0804C534, "2b69247a51ada4dbd1638f74b93344498ce6dfe6e9d04487dbc02b483b1af766"),
    "0805B044_readiness_getter": (0x0805B044, 0x0805B070, "968becacc3f00a826fcc09bf3d59f426f7132d408601e7049f0bbf628f94106d"),
    "0805B070_readiness_setter": (0x0805B070, 0x0805B0B4, "127b58b8ab2e7fe534f47fbc012667926770a49a44838a73dec192e70cf8c0db"),
    "0805C10C_action_ended_bit_setter": (0x0805C10C, 0x0805C15C, "4fd6504815d507db2dabaee8fb5fa540c824b653dbb864ed2ae01a2cbac7e695"),
    "0805C194_readiness_consume_tail": (0x0805C194, 0x0805C1F0, "acb4a3906876792cc34c76176d254e301532be6bb1807ad300da4c8b51c2047b"),
    "0805C558_battle_class_mode_match": (0x0805C558, 0x0805C598, "e584c4462e6e0f7f804418be9fef385acf1008bc327b7157b48bd952fbde21e4"),
    "0805C614_current_cell_effect": (0x0805C614, 0x0805C648, "892c6d36d03bbfc6a61ae652f5a0953bcb723e63ef5c4261cf390866bc4ec450"),
    "0805BEA8_current_officer_head_active": (0x0805BEA8, 0x0805BED8, "2fa49b988b4c1f6e880a364341a1509958bc7dbc51293b99aeb04421d133b2a9"),
}

GBA_BATTLE_PLAYER_SELECTED_STEP_ROM_BODY_SHA256 = {
    "0804C00C_secondary_command_dispatch": (0x0804C00C, 0x0804C088, "77b18899a5b0e16f953e0de15c06ff85191fdaf62b98b211241f8c7e7f167058"),
    "0804C200_selected_unit_step": (0x0804C200, 0x0804C3FC, "f422ca46da357ea7c03d4978c59b65591f46b3081420cb598fdb4ceeb0493956"),
    "0804AD28_secondary_widget_close": (0x0804AD28, 0x0804AD50, "ef805cb16f0d5cee3a15ba6df3d4dcf2e0e5084f1536c1ad49eb4170256ec1df"),
    "080C5E80_secondary_widget_descriptor_setup": (0x080C5E80, 0x080C5FD0, "52ea9494a0dfc04e7ff30a1b743cd61e6aa0952a5c65b4687e8bedf6c9163168"),
    "080C7850_secondary_widget_pair_packet": (0x080C7850, 0x080C78B8, "aa1983fdd4d6b895c03d638347c4d1084314767d9a1b576f62b810fc08f0a776"),
    "080BA95C_init_entry_visual_clear": (0x080BA95C, 0x080BA990, "89573616e887b6a4d311e8bf53bcc87f925160754b41e591a187b870b2093676"),
    "080BA990_init_entry_reset": (0x080BA990, 0x080BA9D0, "92c974d72fe4a0c63c98ad5afb0f1c97d65dbe62afede3002635d358343a25f2"),
    "080BAEA0_init_work_clear": (0x080BAEA0, 0x080BAEFC, "40eca95eb015606178963659a1198c22ba8d77fe4bf813c5dc2ec7f4e6293164"),
}

GBA_BATTLE_PLAYER_TARGET_ROM_BODY_SHA256 = {
    "08028CF0_normal_attack_handler": (0x08028CF0, 0x08028DC8, "0fc7895badb4c24fc1b44801d1f38c195866c726e13c085f41583bca71eac9af"),
    "08030194_direct_selected_move": (0x08030194, 0x08030218, "53539f685b24760bea80b69a13be94e778a362b8ec25cc21e84cf99a35b77eff"),
    "0802C85C_enemy_target_menu_dispatcher": (0x0802C85C, 0x0802C9E0, "c25e966fee78c20be7b4f35d1ae3f8c870b9caf4bb168884187e7bf6567210cc"),
    "08032B44_primary_command_predispatch": (0x08032B44, 0x08032C24, "a34efd43eb2c122377ccf087f201a272d538ae69a6a470187b28541f2775162b"),
    "08032C24_primary_command_availability": (0x08032C24, 0x08032EF0, "1d076d5453886edc1086ed18c506e23f704b59443da4a394033a35c81b078497"),
    "08032EF0_primary_command_dispatcher": (0x08032EF0, 0x08033038, "82ecb3d6d8e5228e6a4dc7e30698c495ed1e5a143f8891b337f8d9fd71e743fc"),
    "0804BC0C_selected_overlay_clear": (0x0804BC0C, 0x0804BC54, "f1e38a025a0546911f05a0611dc70f032469367eb46814345411165c4d1f9d29"),
    "0804BC54_occupied_target_resolver": (0x0804BC54, 0x0804BD64, "fb3d0401a64827849913e1159d6f04306b17a716b7c5294e76c5dcb9e9fac862"),
    "0804BD64_selected_shared_tail_predicate": (0x0804BD64, 0x0804BD8C, "63db817444ac77ad7a985a7048feedc9429271f8c7600ca313dd6ba1fa214cab"),
    "0804BD8C_context_target_resolution": (0x0804BD8C, 0x0804C00C, "b713384c56fa26a8e9b5d200312699cb39a7a8a3099ad6d1bf71e6ce5be60486"),
    "0805C15C_action_ended_predicate": (0x0805C15C, 0x0805C194, "713566abb592156581cd467a596da9cd992ebed0871f34d75c19186c240afad6"),
}

GBA_BATTLE_ENEMY_HANDLER_ROM_BODY_SHA256 = {
    "0802975C_direct_assault_wrapper": (0x0802975C, 0x08029784, "6ae6a5ae1282c4e62c041b8e4666ef70d863dd3b0695e8636ec9532e7c887ddc"),
    "08029BD4_cooperative_handler": (0x08029BD4, 0x08029F04, "705dae7096350dc919ab67d51faae5c54b079a9b4ecb1c542acaa89ffa41acff"),
    "0802A538_ranged_handler": (0x0802A538, 0x0802A60C, "986efcb3169e1102002b0136b3bd5d308dfe795d2ba88b3b91a3557b9d910b87"),
    "0802A8F0_fire_arrow_handler": (0x0802A8F0, 0x0802A9F8, "fcb4185f9519d44195c7d4a25e71c7edf0b49df33eb760fb70abe7da7f842530"),
    "0802B3B8_duel_handler": (0x0802B3B8, 0x0802B464, "bb9052d9eca0e8c077341525267686a20e2681edc522f387068166a56698975e"),
    "0802B620_catapult_handler": (0x0802B620, 0x0802B720, "8fa1e21050c0f90210257044baf5986ad285fa1d891f8ff68cac8e3fcf26d202"),
    "0802A60C_fire_arrow_unit_score": (0x0802A60C, 0x0802A674, "e6ad052f9ed0f04873033ee6827190bd382f359179504baa381ffa4d16c11e6f"),
    "0802A674_fire_arrow_set_cell": (0x0802A674, 0x0802A6D0, "0e7290d42127bd86badc3a368f7ec8cd7153ce4d32c39f66e23af5fef59868a1"),
    "0802A6D0_fire_arrow_marker_spread": (0x0802A6D0, 0x0802A764, "f7b7a1ff97a92aacf9f00db7457e97a609d3dbb1a56da66ddb1335c97edc4ad4"),
    "0802A764_fire_arrow_probability_tail": (0x0802A764, 0x0802A8F0, "457ac9abe2720b1fc60598d74e085413e100d68cf806638d0e8390b1b709e754"),
    "0803E434_fire_marker_exact_cell": (0x0803E434, 0x0803E4C4, "d2fbbe02c41f5cf3dfe2b0453ac169ae9c98b616d1fcd1c1fa861cb1d96580a8"),
    "0803E4C4_fire_marker_getter": (0x0803E4C4, 0x0803E518, "fdda011449eb74f4e9515ef98b0e1222257c4f24b26ca83d2eb7b492f10f901e"),
    "0803E518_fire_marker_adjacency": (0x0803E518, 0x0803E5D0, "6b2ccbb6fdc8b27c4f848ae127663d93022a1b72481aecf8b11f4121c164207c"),
    "0803E5D0_fire_marker_setter": (0x0803E5D0, 0x0803E63C, "69b28ef92432906268923fe3354aca24be8e9b5958122a010c99de6c5f85e153"),
    "0803EF78_special_map_gate": (0x0803EF78, 0x0803EFBC, "a81e3849d6a8b4bbcb63167939b5e949b907449bf4745624dabead65729ddec6"),
    "0803FE28_marker_mode_bit_setter": (0x0803FE28, 0x0803FE48, "1850b6c00ecb42cc34df174da9ac094480828d240994126cad816ee33d12a618"),
    "0803FE48_marker_mode_bit_getter": (0x0803FE48, 0x0803FE74, "a793eba0d8319a681f19d6502d011c2545de1b916af7cb24ca1c4588dbbb5408"),
    "08070FB0_u16_isqrt": (0x08070FB0, 0x0807104C, "c9b33e5f1a278ccc02b929ab008da5f70d5a689147cf072a79286426977fa905"),
}

GBA_BATTLE_ENEMY_HANDLER_BL_CALLS = {
    0x0802975C: ((0x08029778, 0x08029354),),
    0x08029BD4: (
        (0x08029C00, 0x08029784), (0x08029C22, 0x08028CF0),
        (0x08029C56, 0x0805ACF8), (0x08029C70, 0x0805B044),
        (0x08029C7A, 0x0805C194), (0x08029C86, 0x080BB714),
        (0x08029C92, 0x08071500), (0x08029CA0, 0x0805B88C),
        (0x08029CC4, 0x0803BC54), (0x08029D44, 0x08029880),
        (0x08029D5E, 0x0805ACF8), (0x08029DA8, 0x080375E4),
        (0x08029DB8, 0x080378D4), (0x08029DE8, 0x0805ACF8),
        (0x08029E02, 0x080CBFB0), (0x08029E30, 0x0805ACF8),
        (0x08029E40, 0x080CBFB0), (0x08029E64, 0x080375E4),
        (0x08029E6E, 0x0805ACF8), (0x08029E88, 0x0805BC24),
        (0x08029E96, 0x0805E788), (0x08029EBE, 0x0805ACF8),
        (0x08029ED6, 0x0805BC24), (0x08029EE4, 0x0805E788),
    ),
    0x0802A538: (
        (0x0802A556, 0x0803C3C8), (0x0802A564, 0x0802A06C),
        (0x0802A576, 0x0802A4E0), (0x0802A584, 0x0805AD9C),
        (0x0802A58E, 0x08037880), (0x0802A598, 0x0805ACF8),
        (0x0802A5AE, 0x0805BC24), (0x0802A5BC, 0x0805E788),
        (0x0802A5D0, 0x0802A2D0), (0x0802A5DE, 0x0805B044),
        (0x0802A5E8, 0x0805C194), (0x0802A5F2, 0x08071500),
        (0x0802A600, 0x0805B88C),
    ),
    0x0802A8F0: (
        (0x0802A90C, 0x0805A780), (0x0802A916, 0x0805B84C),
        (0x0802A926, 0x0803C3C8), (0x0802A934, 0x0802A06C),
        (0x0802A942, 0x0807104C), (0x0802A954, 0x0802A4E0),
        (0x0802A962, 0x0805AD9C), (0x0802A96C, 0x08037880),
        (0x0802A97A, 0x0802A764), (0x0802A984, 0x0805ACF8),
        (0x0802A99A, 0x0805BC24), (0x0802A9A8, 0x0805E788),
        (0x0802A9BC, 0x0802A2D0), (0x0802A9CA, 0x0805B044),
        (0x0802A9D4, 0x0805C194), (0x0802A9DE, 0x08071500),
        (0x0802A9EC, 0x0805B88C),
    ),
    0x0802B3B8: (
        (0x0802B3D4, 0x0802AFBC), (0x0802B3E6, 0x0803FE9C),
        (0x0802B40A, 0x0805A890), (0x0802B418, 0x0805BE20),
        (0x0802B42A, 0x0805B044), (0x0802B43E, 0x080BB660),
        (0x0802B454, 0x080BB7C8),
    ),
    0x0802B620: (
        (0x0802B63C, 0x0802B4F8), (0x0802B65C, 0x0805A738),
        (0x0802B66C, 0x0805A75C), (0x0802B67A, 0x0802B464),
        (0x0802B68A, 0x080378D4), (0x0802B698, 0x0805AD9C),
        (0x0802B6A2, 0x08037880), (0x0802B6AC, 0x0805ACF8),
        (0x0802B6C2, 0x0805BC24), (0x0802B6D0, 0x0805E788),
        (0x0802B6E4, 0x0802A2D0), (0x0802B6F2, 0x0805B044),
        (0x0802B6FC, 0x0805C194), (0x0802B706, 0x08071500),
        (0x0802B714, 0x0805B88C),
    ),
}

GBA_BATTLE_ENEMY_HANDLER_DIRECT_CALLERS = {
    0x0802975C: (0x0802691A,),
    0x08029BD4: (0x080269C0, 0x08026E10, 0x08026FE8),
    0x0802A538: (0x080267B6,),
    0x0802A8F0: (0x080267D2,),
    0x0802B3B8: (0x08026B82,),
    0x0802B620: (0x080266C8,),
}

GBA_BATTLE_PLAYER_MOVE_ROM_BODY_SHA256 = {
    "0803090C_selected_move_full": (
        0x0803090C,
        0x08030F44,
        "6f141f154378f128e32675e68331907a2fba92a36f6bf67666333e03bcb9321b",
    ),
    "08027B3C_com_wait_tail": (
        0x08027B3C,
        0x08027B68,
        "8a544c16fde08c0c45292b8673542b6af19b3ac5c73a12c74399dd83b6f58370",
    ),
}

GBA_BATTLE_PLAYER_APPLY_ROM_BODY_SHA256 = {
    "0802F7B4_local_target_dispatch": (
        0x0802F7B4,
        0x0802F9A4,
        "11ef31814b4976674508d492c1eb73a1900aeb397f5d1c8d14f284c0e7ada935",
    ),
    "0802BF6C_gate_cell_assault": (
        0x0802BF6C,
        0x0802BFC4,
        "123fb7dfed392867ae0bc64e5ce91fad95bfb0c304a02fd7c3662adcb104ae7a",
    ),
    "0802BDB4_gate_assault_predicate": (
        0x0802BDB4,
        0x0802BF6C,
        "be6458f453f8ea039a7cac0dfee6a5639129296d04de0584294397ba0a09533b",
    ),
    "0802BB14_gate_assault_apply": (
        0x0802BB14,
        0x0802BDB4,
        "f5be0a552bbe6a6534760ade4fb0d61bed3c8641f1270d6ebb62f1efc3faa757",
    ),
    "0802B800_gate_open_side3_tail": (
        0x0802B800,
        0x0802B858,
        "8b6fb957f38425afc0fbfa7a314425b4d6df731f75631430b80660a40d902e9b",
    ),
    "0802B858_gate_open_side0_tail": (
        0x0802B858,
        0x0802B8C4,
        "fb3b47b9aac17452b8e494dec7e8db48546a012565e4c597115556ba7195bb63",
    ),
    "0802B8C4_gate_open_visual": (
        0x0802B8C4,
        0x0802BB14,
        "eb68e603e01461728724a3a1cedf7bd35d303fe48f948a8e9e69254b7e8ecefa",
    ),
    "0805AFA8_runtime_b15_subtract": (
        0x0805AFA8,
        0x0805AFEC,
        "4ec927a7e215adcebd62e1d8e05e48396ab6a415359ed51bccd49c05e09c791a",
    ),
    "0805AFEC_runtime_b15_capped_add": (
        0x0805AFEC,
        0x0805B044,
        "775c6a0912730a84191e80548a565c4d4cbe78d67a6036d3f9d0ed27d8db4067",
    ),
    "080711D4_capped_add_helper": (
        0x080711D4,
        0x08071238,
        "987ce375f5817be635c9aef78c3ab55dac18d97b2e9fc370248b4419f3189fe7",
    ),
    "08071238_saturating_subtract_helper": (
        0x08071238,
        0x08071278,
        "521177ac5bb7db6ade10a5a0a7810084705151c18e56cfa851519a39bf736305",
    ),
}

GBA_BATTLE_IMMEDIATE_RETREAT_ROM_BODY_SHA256 = {
    "08057008_immediate_player_retreat": (
        0x08057008,
        0x08057130,
        "4a9b9eb133e1920ebb3b8a078bc2fc0d612fe68820312a7a24923e7d84ba4a23",
    ),
    "0805ECA4_linked_settlement": (
        0x0805ECA4,
        0x0805ED5C,
        "55cc3b51198cb7af905241191b586adfb625ff31e9776d582b1c84e8c11acfa6",
    ),
}

GBA_BATTLE_IMMEDIATE_RETREAT_BL_CALLS = {
    0x08057008: (
        (0x08057016, 0x0805BEA8), (0x08057030, 0x0805C5DC),
        (0x08057042, 0x0805BE20), (0x08057062, 0x08008034),
        (0x0805706C, 0x0807F5B0), (0x08057076, 0x080B0108),
        (0x080570A2, 0x0803FE9C), (0x080570C6, 0x0805A890),
        (0x080570D8, 0x0805B044), (0x080570E2, 0x0805C194),
        (0x080570EE, 0x0805ECA4), (0x08057108, 0x0805B044),
        (0x08057112, 0x0805C194), (0x0805711E, 0x0805ECA4),
    ),
    0x0805ECA4: (
        (0x0805ECBC, 0x0805A6B8), (0x0805ECC6, 0x0805AB40),
        (0x0805ECE6, 0x0805AB40), (0x0805ECF8, 0x0805EA54),
        (0x0805ED12, 0x0805A6B8), (0x0805ED20, 0x0805EA54),
        (0x0805ED36, 0x08008034), (0x0805ED40, 0x0807F5B0),
        (0x0805ED44, 0x080B1590),
    ),
}

GBA_BATTLE_IMMEDIATE_RETREAT_DIRECT_CALLERS = {
    0x08057008: (0x08026496, 0x08058F08),
    0x0805ECA4: (0x0802652E, 0x080570EE, 0x0805711E, 0x08058382, 0x08059848),
}

GBA_BATTLE_GROUP_EXIT_ROM_BODY_SHA256 = {
    "0800947C_city_first_officer_finalize": (0x0800947C, 0x08009590, "13ba1d9534aed76b1eb77c146b28e2d3cedd26722a02a05a8f540e32426e1b74"),
    "080572A0_retreat_pursuit_writeback": (0x080572A0, 0x0805746C, "f2a3cbf056db5e22da9867f8b07448373a151c531518d3a42c825341e95f5083"),
    "0805746C_retreat_officer_city_apply": (0x0805746C, 0x08057944, "97969d9786c493ed9ea0b8d55e461a2c39da42df19102513f75ef4f8e5261148"),
    "08058EE8_player_retreat_handler": (0x08058EE8, 0x08058F38, "53d5d32534de5869ca8674584a2c181aba30760d8978eb9dc1e45e6f4cfecbc6"),
    "08058330_player_non_head_retreat": (0x08058330, 0x080583D0, "b133f6d7dee7d351cc576c99841c20e0cb76af269a0215a3213a58675f7f665c"),
    "080583D0_retreat_waiting_target_selector_full": (0x080583D0, 0x080585C0, "766b5fecc17bf7b12f20caad4ab92080dc0ec456ab21ee9610ce533e948713d0"),
    "080585C0_all_army_retreat_preselector_full": (0x080585C0, 0x08058760, "c8cc150f055bd5d6ee8abe4cbbbc9a0cdc979079619548ced4fcb094dc2abe9e"),
    "08058760_prisoner_target_selector_full": (0x08058760, 0x080588EC, "25289a9ca3469a94f85f19665688cc14b4f9bb96bf2e5d43c3820d1fcb4a0e55"),
    "080588EC_waiting_officer_apply_full": (0x080588EC, 0x08058948, "14e4c66a55349b5a4eddc8eb6526b9858f314fbf0fac059408a04f9b01cc4444"),
    "0805899C_waiting_officer_subset_full": (0x0805899C, 0x08058B30, "ea39b85135d9b4947b97c710b15c7a3aba4789bda8b7f7d75d429751486441be"),
    "08058B30_prisoner_target_apply_full": (0x08058B30, 0x08058BAC, "8b4e416b07cad24fde70af801d353aea9471af6e0d17db70002e866a8dc240c6"),
    "08058BAC_shared_retreat_apply_full": (0x08058BAC, 0x08058D70, "d5fc3405aaecd2241d19f7ebe9a01626850fe88ae623636495696a0e5fa6726a"),
    "08058D70_all_army_retreat_followup_full": (0x08058D70, 0x08058E28, "25cae1319c36a2bbb14e107f0b36db709cb3cdbef43ecf1fce3dbfcdadcda07d"),
    "08058E28_player_normal_retreat_dispatch": (0x08058E28, 0x08058E88, "e196fba95505bec6b86f073236f8f156422af8eaa52c16707f585573ead0e1f5"),
    "0805C558_class_equals_test": (0x0805C558, 0x0805C598, "e584c4462e6e0f7f804418be9fef385acf1008bc327b7157b48bd952fbde21e4"),
    "0805815C_player_unit_retreat": (0x0805815C, 0x08058294, "b61b360a7fbd54c3a72468350a7573969c8d7097b79418f948bfc2580bd1397c"),
    "08057AA8_retreat_city_selector": (0x08057AA8, 0x08057D54, "d7bb1a5302bf1cae1e8f33310b88a6603b10b6af0c4fde5ab38d4f5aa5f3593d"),
    "08057944_retreat_city_auto_picker": (0x08057944, 0x08057A20, "da9b320ef0bd177f90ab1f10ec62a76e7911afa23130e663460d3ae77a5a356a"),
    "08057D54_retreat_preselector": (0x08057D54, 0x08057F54, "6071c8d85e98b48adf7b26cdaf93de29f42934fa2a05443df43b1e5f7c57d107"),
    "08057F54_same_side_support_runner": (0x08057F54, 0x08058064, "aadaadf97f9197b93067028050f75109da8246f962180da421a5a41e1f253afc"),
    "08058064_retreat_unit_loop": (0x08058064, 0x0805815C, "d9805d52250e7e326504f3f7454f2cb0a0f6fab6af1d1208f915ee6a173b989e"),
    "08009000_force_head_resolver": (0x08009000, 0x08009040, "d3e4ae0739f934c14a315ad16b44daa7c4730356729100d0a6efba06a6d41be5"),
    "08009040_force_head_predicate": (0x08009040, 0x08009070, "ba53189551be0a97f6a949830fdd480f155ffb0bf356ad2a7e0c0106e6cbe4be"),
    "080609B0_force_head_getter": (0x080609B0, 0x080609E4, "ca5f8d94cbf2e51cd767c12a1789dbe1c6009fe00585772d623fa4c7231fa9d7"),
    "08057A20_force_head_no_city_group_exit": (0x08057A20, 0x08057AA8, "c5c4217c368087d4274edcead35aebdb9ef7b65c53bdf6889c2ebded5a52b2f3"),
    "0805A8B4_mode_next_setter": (0x0805A8B4, 0x0805A8E0, "2e1426bee89dcc0f5577de0e6b04312cb858c962547c7145a44b6c3a4556ae9b"),
    "0805A924_active_mode_insert": (0x0805A924, 0x0805AA40, "14012d1204cf4a73a3da374fc8ea3c01d483c4f248bd464beaf58a8d67a1348e"),
    "0805A8E0_init_entry_reinsert": (0x0805A8E0, 0x0805A924, "190168c8eb68724a3db4522de841b38a94b144ba35052fad5463e149b73765b2"),
    "0805AA40_active_mode_remove": (0x0805AA40, 0x0805AB40, "99703ea3823d781e97dd638b68b09a3a2d7be6fb802dc3cba6e4da2c78772071"),
    "0805AC1C_linked_member_detach": (0x0805AC1C, 0x0805ACF8, "09adea92e4120e6f0f1f66f3cd3c5cd60414df783b843d4f174ef62468ecdf1d"),
    "0805BD98_linked_root_active_head_test": (0x0805BD98, 0x0805BDD0, "818f93014294593d85ce0c2308a340b996bf51899af8c3e26d9f4d146019b6c2"),
    "0805BC70_battle_class_setter": (0x0805BC70, 0x0805BCB2, "34ad4d673d1a810c5d9627f560b8f9e4118a049556adc94a4f4fa28c8e34d8ff"),
    "0805C71C_retired_list_insert": (0x0805C71C, 0x0805C7F0, "363ed48d2d32b52b8c51d9c33f2d982b463b5a2daae453a0db003bd8cd5ad798"),
    "0805CF0C_exit_runtime_clear": (0x0805CF0C, 0x0805D044, "da99143579d8c835ca737f5de116cc14177ebfc297b521f81c2d05095e29835d"),
    "080BB1E4_init_entry_reset_by_officer": (0x080BB1E4, 0x080BB24C, "a8b5b4efe75336d1f2c8156ba46a52b1ac333f998c43311c4eb40001973baba9"),
    "0805E080_runtime_clear_and_retired_insert": (0x0805E080, 0x0805E0B4, "c93bc7d21e99bc8121234cd0bbe8a3a09e210008bc39f2e282258fd74f2a286d"),
    "0805E0B4_zero_troop_tail": (0x0805E0B4, 0x0805E134, "52389cd0ea7fbb3a4425f5b6d43dbb29c65e4878ea3d71fe1dee0f3475dbec17"),
    "0805E134_zero_troop_branch": (0x0805E134, 0x0805E1A4, "23d74961f4e19cc8e01ecd98ea186c2f583c38655202f87eec5895929316eb7c"),
    "0805E1A4_zero_troop_presenter": (0x0805E1A4, 0x0805E280, "43d98408abc9347d261be7452d64dc95dda07c9b00474d348f79876932cf2ab7"),
    "0805E280_exit_presenter": (0x0805E280, 0x0805E2E0, "14fc5a994b79b61e4be9732574f3646d32a1d9b84229400e5d36b94d95c3091f"),
    "0805E2E0_supply_transfer_gate": (0x0805E2E0, 0x0805E3FC, "4cdc7fb01e3de269dde351f32f4386470ec89c7544d0b6a6dac5d7959d73e63e"),
    "0805E3FC_force_head_exit_apply": (0x0805E3FC, 0x0805E5AC, "528c9a8b0a2e0638144f89bead9ebecbb6e9a9a0f166001fea5629b0c6447f55"),
    "0805E5AC_non_head_tail": (0x0805E5AC, 0x0805E618, "0c6feef3a6c27a90f1d7cc3bd6da27fc2b06b51e1e21a9b79ddb064e9fd88731"),
    "0805E618_non_head_apply": (0x0805E618, 0x0805E6D0, "2568ea818536c355db4962b22249331014c37cab7cf5a2eaa8da9a97f6586cdc"),
    "0805E6D0_linked_member_exit_apply": (0x0805E6D0, 0x0805E788, "ace6aa64a64da57ac2c77172c7ced9cbbffbe4e8842ecf9c74c5f9585c276986"),
    "0805E788_defeated_officer_apply": (0x0805E788, 0x0805E820, "48bd88f1a330a1cf32d8dd41e3d42d593b4e5504b6d57633eda13dc579b6bc89"),
    "0805D8B4_successor_score_selector": (0x0805D8B4, 0x0805DAC4, "81ccdea6574d6541e0fa058eb05b666cb4528fda87dc82dfbfd2b7adca1ebbba"),
    "0807F5B0_variadic_text_formatter": (0x0807F5B0, 0x0807F5F0, "1eb8535d61ada7092d6e1949087c404c2f46e1163384ab832e2b77a7c9b094ec"),
    "080473E8_battle_label_resource_refresh": (0x080473E8, 0x0804741C, "882702a7a162e6c7d9144905558e88cae190ae752acf6c0f2969e2b6830f9b0b"),
    "080AF800_u16_list_value_wrapper": (0x080AF800, 0x080AF8AC, "56092530b5a712f9fd5a6ffa9d3a6851fb926e4ed124b508925aa980fd0622be"),
    "080AF594_generic_u16_list_selector": (0x080AF594, 0x080AF768, "bdd7c7683befe2d34d1194dd28645d8d2702b664ac727a33a9d757fdf2a14c94"),
    "080AE4D8_selector_object_materializer": (0x080AE4D8, 0x080AE62C, "f37a4206e83dbf47b3778435257bcfa8d9b0e14d41a97264b5ada20a2832140a"),
    "080AE62C_selector_object_runner": (0x080AE62C, 0x080AEBC4, "bd77ab2f7610fec5a74f8ceae601bba2fa97ebc55f8f3941522a4d6028405b41"),
    "080C609C_selector_input_runner": (0x080C609C, 0x080C6478, "4e4b178469edf9c415daf0acee84903c0198b87e897c85d9a5d6098ccbf954bb"),
    "080D0FF0_selector_cancel_field_setter": (0x080D0FF0, 0x080D1018, "a3f8d164e159359fa11910402035ae75ca88889f9913cf051ff272e6157d8664"),
    "080D11C8_selector_input_mask_setter": (0x080D11C8, 0x080D11EC, "359f7409386a8439f266d3811d033b134a64ccd568ad7f2c2fb0d24aa02f99a5"),
    "080D1804_selector_input_mask_getter": (0x080D1804, 0x080D1818, "c45d8406f98f91d78502d8cca4586e9383b7d4c7b30e7b3b50530f9ac2ab5afe"),
    "0805D770_linked_successor_auto_selector": (0x0805D770, 0x0805D8B4, "138f90324474e358cf038e89e0670dc502cf43b6ae55a7342423bf10956b8a3d"),
    "0805DAC4_linked_successor_selector": (0x0805DAC4, 0x0805DB20, "5873866dce4e1dbe46d4e5bc28d6201750af8bc313b8b000c17ace2cc90b1bc7"),
    "0805DD80_linked_successor_apply": (0x0805DD80, 0x0805E074, "976d5d9df06f57c6129bce3606ce4c520cfcfe90a0d482c39aaa6105c6588b9f"),
    "080BFE8C_linked_successor_manual_selector": (0x080BFE8C, 0x080BFF08, "a8b22fbb126afed009124983cd64f4a6f2bb50fc7ab4d14d99acf9e20cc0328e"),
    "080BFAB8_linked_successor_manual_list_selector": (0x080BFAB8, 0x080BFE8C, "c07cfdf973690aeec0e99d179056bcc82d066cb4a8a3dda633fc6f453fbf66de"),
    "080BFF08_linked_successor_manual_generic_selector": (0x080BFF08, 0x080C07D0, "927aedeed3e59e2ca2b7a96ac2815b223a5f8978fd88949a92d0a11afef1ee45"),
    "080BD0F0_linked_successor_manual_callback": (0x080BD0F0, 0x080BD250, "07588e49972dd76a16b1224595a9b0ce4116283e839d51f765ee1c75c1e29a91"),
    "0805DBFC_ordinary_root_successor_promotion": (0x0805DBFC, 0x0805DD7C, "5726584c5357939fc8711e5334af2e5376bda436df0919f0592320ac359ad894"),
    "0805BF08_direct_head_bit_write": (0x0805BF08, 0x0805BF44, "4d0848b5f6cc5e4e618af25bd0049d7532852a8a915c61271d97c7ab34b8f24b"),
    "080BB178_init_first_empty_reinsert": (0x080BB178, 0x080BB1E4, "b2aee11b2d470a461450d6df397ea39b23ba15a812cbca8c340d1f117304f2ea"),
    "080BB5F4_init_active_read_by_officer": (0x080BB5F4, 0x080BB660, "741ee9da7ffb4a918d9c75a29e56e904391fa07fa41f8ecc3b21c40f3c1a2325"),
    "0805EA54_battle_officer_strategic_settlement": (0x0805EA54, 0x0805ECA4, "2662c73af0930c78da4755971130c05299c739cf4d9ee1761d6400c34ff97978"),
    "080B7FAC_battle_packet_materializer": (0x080B7FAC, 0x080B822C, "8fc66eefa798e6ac1b85de1c7cc66da7023afaf4eb761fa88907a699a991cc55"),
}

GBA_BATTLE_GROUP_EXIT_BL_CALLS = {
    0x0800947C: (
        (0x08009494, 0x080A827C), (0x080094AE, 0x08009040),
        (0x080094C0, 0x08007C00), (0x080094CA, 0x080A82A0),
        (0x080094D4, 0x080093C8), (0x080094E2, 0x080A827C),
        (0x080094EC, 0x080068A4), (0x080094F6, 0x080A82A0),
        (0x0800950E, 0x08007B58), (0x08009518, 0x08007BC8),
        (0x08009522, 0x080A8434), (0x08009540, 0x08009590),
        (0x0800954A, 0x080A8458), (0x0800955A, 0x080A83E4),
        (0x08009578, 0x08009590), (0x08009582, 0x080A8408),
    ),
    0x080572A0: (
        (0x080572DC, 0x0805BD18), (0x080572F8, 0x080AA7C8),
        (0x08057310, 0x080D0B78), (0x0805732A, 0x0805A780),
        (0x08057346, 0x080BF110), (0x080573B6, 0x0805BEA8),
        (0x080573CE, 0x0805EA54), (0x080573E6, 0x08008034),
        (0x080573F0, 0x0807F5B0), (0x080573F4, 0x080B1590),
        (0x08057424, 0x0800947C), (0x0805744A, 0x0805E788),
    ),
    0x0805746C: (
        (0x08057518, 0x0805AB40), (0x08057532, 0x0805C9A8),
        (0x080575D2, 0x0805BD98), (0x080575E4, 0x0805A6B8),
        (0x080575F8, 0x0804D658), (0x08057638, 0x0802CED4),
        (0x08057650, 0x0802CB60), (0x08057694, 0x08006AF4),
        (0x080576A2, 0x08006BAC), (0x080576B4, 0x0807104C),
        (0x080576C6, 0x08071194), (0x080576D4, 0x0806AC84),
        (0x080576E8, 0x0805BD98), (0x080576FC, 0x08006AF4),
        (0x0805770C, 0x08006BAC), (0x08057716, 0x0806ACB8),
        (0x08057728, 0x08006AF4), (0x08057738, 0x08006BAC),
        (0x08057742, 0x0806AC84), (0x08057786, 0x08071194),
        (0x08057794, 0x0806AC84), (0x080577AC, 0x08071468),
        (0x080577C0, 0x0805BD98), (0x08057808, 0x0805BD98),
        (0x08057888, 0x08057130), (0x080578AC, 0x080571C8),
        (0x080578C4, 0x080572A0), (0x080578DC, 0x0805C5DC),
        (0x08057906, 0x08008034), (0x08057914, 0x0807F5B0),
        (0x08057922, 0x080B15D0), (0x08057934, 0x080B1540),
    ),
    0x08058EE8: (
        (0x08058EFC, 0x0805C558), (0x08058F08, 0x08057008),
        (0x08058F1E, 0x0805815C), (0x08058F28, 0x08058E28),
    ),
    0x08058330: (
        (0x0805833E, 0x08058294), (0x0805836C, 0x0805B044),
        (0x08058376, 0x0805C194), (0x08058382, 0x0805ECA4),
        (0x0805838E, 0x080AC458), (0x080583A4, 0x0807F5B0),
        (0x080583A8, 0x080B1590), (0x080583C4, 0x0805815C),
    ),
    0x080583D0: (
        (0x08058410, 0x080A8960), (0x08058424, 0x080A8960),
        (0x080584A2, 0x080AA7C8), (0x08058524, 0x0805C5DC),
        (0x08058536, 0x0805BE20), (0x08058562, 0x0807F5B0),
        (0x08058582, 0x080BF7D8), (0x080585AA, 0x08057944),
    ),
    0x080585C0: (
        (0x080585F4, 0x080A8960), (0x08058608, 0x080A8960),
        (0x08058686, 0x080AA7C8), (0x0805870A, 0x08008034),
        (0x08058714, 0x0807F5B0), (0x08058730, 0x080BF948),
    ),
    0x08058760: (
        (0x08058794, 0x080A8960), (0x080587A8, 0x080A8960),
        (0x0805883C, 0x0805C5DC), (0x0805884E, 0x0805BE20),
        (0x08058870, 0x080ABC34), (0x08058892, 0x0807F5B0),
        (0x080588AE, 0x080BF7D8), (0x080588D6, 0x08057944),
    ),
    0x080588EC: (
        (0x08058908, 0x080097AC), (0x08058912, 0x0805CD38),
        (0x0805891E, 0x0805BC70), (0x08058928, 0x0805A924),
        (0x08058938, 0x0805746C),
    ),
    0x0805899C: (
        (0x080589AE, 0x0800A9E4), (0x080589C0, 0x0807F5B0),
        (0x080589C4, 0x080B1590), (0x080589E4, 0x08056FC0),
        (0x080589F2, 0x080AC36C), (0x08058A08, 0x0807F5B0),
        (0x08058A0C, 0x080B1590), (0x08058A2E, 0x080583D0),
        (0x08058A86, 0x0807F5B0), (0x08058A98, 0x080AF9BC),
        (0x08058AA0, 0x080473E8), (0x08058AB8, 0x080AD4B0),
        (0x08058B0C, 0x080588EC),
    ),
    0x08058B30: (
        (0x08058B46, 0x08058760), (0x08058B62, 0x080ABC04),
        (0x08058B7A, 0x080AA960), (0x08058B82, 0x0807F5B0),
        (0x08058B86, 0x080B1590), (0x08058B96, 0x080411FC),
    ),
    0x08058BAC: (
        (0x08058BC6, 0x0800A9E4), (0x08058BDC, 0x08056FC0),
        (0x08058BEA, 0x080AC36C), (0x08058BFC, 0x080583D0),
        (0x08058C3E, 0x080588EC), (0x08058C60, 0x0800A9E4),
        (0x08058C76, 0x08056FC0), (0x08058C84, 0x080AC36C),
        (0x08058C8E, 0x080A830C), (0x08058CA8, 0x08058B30),
        (0x08058CD0, 0x080A8564), (0x08058CE2, 0x080A8608),
        (0x08058CEC, 0x080A8644), (0x08058D02, 0x080A86E8),
        (0x08058D12, 0x080A85C4), (0x08058D24, 0x080A86A4),
        (0x08058D40, 0x08056FC0), (0x08058D4E, 0x080AC36C),
        (0x08058D60, 0x08058064),
    ),
    0x08058D70: (
        (0x08058D80, 0x080AC458), (0x08058D96, 0x0807F5B0),
        (0x08058D9A, 0x080B1590), (0x08058DB0, 0x08058294),
        (0x08058DDC, 0x08056FC0), (0x08058DE8, 0x080AC36C),
        (0x08058DF6, 0x080585C0), (0x08058E0E, 0x08058BAC),
        (0x08058E1A, 0x0805899C),
    ),
    0x08058E28: (
        (0x08058E34, 0x0805C558), (0x08058E46, 0x0805BEA8),
        (0x08058E58, 0x08058D70), (0x08058E6A, 0x08058330),
        (0x08058E7A, 0x0805815C),
    ),
    0x0805C558: ((0x0805C570, 0x0805BC24),),
    0x0805815C: (
        (0x0805818A, 0x08056FC0), (0x08058196, 0x080AC36C),
        (0x080581A4, 0x0805BEA8), (0x080581CE, 0x08008034),
        (0x080581D8, 0x0807F5B0), (0x080581F4, 0x0805BC24),
        (0x080581FE, 0x0803FE9C), (0x0805820E, 0x0805C5DC),
        (0x08058220, 0x0805BE20), (0x08058240, 0x08057D54),
        (0x08058274, 0x08058064), (0x08058284, 0x08057AA8),
    ),
    0x08057AA8: (
        (0x08057AE6, 0x08006F48), (0x08057AFA, 0x080A8960),
        (0x08057B10, 0x08006DC8), (0x08057BDA, 0x080AA7C8),
        (0x08057C5C, 0x0805C5DC), (0x08057C6E, 0x0805BE20),
        (0x08057C9E, 0x08057944), (0x08057CB8, 0x08057A20),
        (0x08057CD2, 0x08057A20), (0x08057D02, 0x080BF7D8),
        (0x08057D20, 0x0805B044), (0x08057D2A, 0x0805C194),
        (0x08057D3C, 0x0805746C),
    ),
    0x08057944: (
        (0x080579C4, 0x080A8724), (0x080579EE, 0x080A8724),
    ),
    0x08057D54: (
        (0x08057D88, 0x08006F48), (0x08057D9C, 0x080A8960),
        (0x08057DB2, 0x08006DC8), (0x08057E7C, 0x080AA7C8),
        (0x08057F00, 0x08008034), (0x08057F0A, 0x0807F5B0),
        (0x08057F26, 0x080BF948),
    ),
    0x08057F54: (
        (0x08057F66, 0x08056FC0), (0x08057F74, 0x080AC36C),
        (0x08057F98, 0x0803FF80), (0x08057FCA, 0x0803FE9C),
        (0x08057FEA, 0x0805A890), (0x08057FF8, 0x0805BD98),
        (0x08058010, 0x08008034), (0x0805801A, 0x0807F5B0),
        (0x0805802A, 0x08057AA8),
    ),
    0x08058064: (
        (0x08058082, 0x0805BD18), (0x08058092, 0x0805BC24),
        (0x080580A4, 0x0803FE9C), (0x080580C8, 0x08008034),
        (0x080580D2, 0x0807F5B0), (0x080580EE, 0x08057AA8),
        (0x0805811A, 0x08057F54),
    ),
    0x08009000: ((0x08009010, 0x08006F48), (0x08009024, 0x080609B0)),
    0x08009040: ((0x08009050, 0x08009000),),
    0x08057A20: (
        (0x08057A32, 0x0805BD18), (0x08057A4C, 0x0805AB40),
        (0x08057A6A, 0x0805AB40), (0x08057A80, 0x0805E788),
        (0x08057A9C, 0x0805E788),
    ),
    0x0805A8B4: ((0x0805A8CC, 0x0805A68C),),
    0x0805A924: (
        (0x0805A934, 0x0805BC24), (0x0805A94A, 0x08007B58),
        (0x0805A958, 0x0803FE9C), (0x0805A978, 0x0803FED0),
        (0x0805A986, 0x0805A8B4), (0x0805A996, 0x08009040),
        (0x0805A9A8, 0x0805BEA8), (0x0805A9C4, 0x0803FED0),
        (0x0805A9D2, 0x0805A8B4), (0x0805A9EE, 0x0805A890),
        (0x0805AA0A, 0x0805A8B4), (0x0805AA18, 0x0805A8B4),
        (0x0805AA34, 0x0805A8E0),
    ),
    0x0805A8E0: (
        (0x0805A8F2, 0x080BB178), (0x0805A8FA, 0x080D0B78),
        (0x0805A90E, 0x080BB24C),
    ),
    0x0805D8B4: (
        (0x0805D90E, 0x08008A30), (0x0805D920, 0x080071E0),
        (0x0805D9A2, 0x08006FC8), (0x0805D9BE, 0x080069D8),
        (0x0805D9DA, 0x08006C64), (0x0805D9FE, 0x08006AF4),
        (0x0805DA0E, 0x080CBFB0), (0x0805DA26, 0x08006BAC),
        (0x0805DA4C, 0x08009000), (0x0805DA56, 0x08009120),
    ),
    0x0807F5B0: (
        (0x0807F5C6, 0x080B4FB8), (0x0807F5CE, 0x0806AC00),
    ),
    0x080473E8: (
        (0x080473F6, 0x08034DB0), (0x08047404, 0x080013C8),
    ),
    0x080AF800: (
        (0x080AF82A, 0x080C7850), (0x080AF86C, 0x080AF594),
    ),
    0x080AE4D8: (
        (0x080AE578, 0x080D0FF0), (0x080AE5CE, 0x080CBB6C),
        (0x080AE60A, 0x0806AB70),
    ),
    0x0805DBFC: (
        (0x0805DC14, 0x0805BC24), (0x0805DC22, 0x0803FE9C),
        (0x0805DC30, 0x0805BEA8), (0x0805DC50, 0x0805BC24),
        (0x0805DC5C, 0x08040834), (0x0805DC70, 0x0805C5DC),
        (0x0805DC82, 0x0805BE20), (0x0805DC92, 0x0807F5B0),
        (0x0805DCA4, 0x080C7850), (0x0805DCBA, 0x080AF800),
        (0x0805DCC2, 0x080473E8), (0x0805DCE6, 0x0805D8B4),
        (0x0805DCF6, 0x0805BF08), (0x0805DD02, 0x0805BF08),
        (0x0805DD12, 0x080BB5F4), (0x0805DD26, 0x0805AA40),
        (0x0805DD30, 0x0805A924), (0x0805DD46, 0x080BB660),
        (0x0805DD5C, 0x080BB714), (0x0805DD70, 0x0805DBA4),
    ),
    0x0805BF08: (
        (0x0805BF2A, 0x0805B95C), (0x0805BF38, 0x0805B99C),
    ),
    0x080BB178: (
        (0x080BB190, 0x080BAF1C), (0x080BB19E, 0x080BA410),
        (0x080BB1BA, 0x080BAF44), (0x080BB1CE, 0x080BA3E8),
        (0x080BB1D8, 0x080BA194),
    ),
    0x080BB5F4: (
        (0x080BB608, 0x080BAF1C), (0x080BB616, 0x080BA410),
        (0x080BB638, 0x080BAF44), (0x080BB648, 0x080BA478),
    ),
    0x0805E080: ((0x0805E098, 0x0805CF0C), (0x0805E0A6, 0x0805C71C)),
    0x0805E5AC: (
        (0x0805E5C8, 0x0805E1A4), (0x0805E5D6, 0x0805E280),
        (0x0805E5E4, 0x0805E0B4), (0x0805E5EE, 0x0805AA40),
        (0x0805E5FC, 0x0805DBFC), (0x0805E60C, 0x0805E2E0),
    ),
    0x0805E618: (
        (0x0805E644, 0x0805E280), (0x0805E64E, 0x0805AB40),
        (0x0805E66A, 0x0805DAC4), (0x0805E682, 0x0805DD80),
        (0x0805E698, 0x0805E2E0), (0x0805E6AA, 0x0805D5C8),
        (0x0805E6B4, 0x0805AA40), (0x0805E6C2, 0x0805DBFC),
    ),
    0x0805D770: (
        (0x0805D786, 0x08040BC0), (0x0805D7E4, 0x08006FC8),
        (0x0805D814, 0x0805B528), (0x0805D852, 0x0802C9E0),
        (0x0805D868, 0x0806AC84),
    ),
    0x0805DAC4: (
        (0x0805DAD4, 0x0805C5DC), (0x0805DAE6, 0x0805BE20),
        (0x0805DAF8, 0x080BFE8C), (0x0805DB0A, 0x0805D770),
    ),
    0x0805DD80: (
        (0x0805DDB2, 0x0805AB40), (0x0805DDC8, 0x0805AB40),
        (0x0805DDEA, 0x0805AB64), (0x0805DDFC, 0x0805AB64),
        (0x0805DE0C, 0x0805AB64), (0x0805DE22, 0x0805AC1C),
        (0x0805DE3C, 0x0805A6DC), (0x0805DE4C, 0x0805AB64),
        (0x0805DE5E, 0x0805A6DC), (0x0805DE6E, 0x0805A738),
        (0x0805DE7E, 0x0805A75C), (0x0805DE8A, 0x0805A7C4),
        (0x0805DE9A, 0x0805ACF8), (0x0805DEA4, 0x0805AD1C),
        (0x0805DEB4, 0x0805AEE8), (0x0805DEBE, 0x0805AF0C),
        (0x0805DECE, 0x0805AF48), (0x0805DED8, 0x0805AF6C),
        (0x0805DEE8, 0x0805B044), (0x0805DEF2, 0x0805B070),
        (0x0805DF02, 0x0805B820), (0x0805DF0C, 0x0805B7DC),
        (0x0805DF1A, 0x0805BDD0), (0x0805DF24, 0x0805C0DC),
        (0x0805DF3A, 0x0805C08C), (0x0805DF44, 0x0805C15C),
        (0x0805DF5A, 0x0805C10C), (0x0805DF64, 0x0805BE20),
        (0x0805DF7A, 0x0805BE58), (0x0805DF84, 0x0805C290),
        (0x0805DF9A, 0x0805C21C), (0x0805DFA4, 0x0805C3F0),
        (0x0805DFBA, 0x0805C37C), (0x0805DFC4, 0x0805C340),
        (0x0805DFDA, 0x0805C2CC), (0x0805DFE6, 0x0805AD1C),
        (0x0805DFF2, 0x0805AF0C), (0x0805DFFE, 0x0805AF6C),
        (0x0805E008, 0x0805AA40), (0x0805E014, 0x0805A924),
        (0x0805E022, 0x0805AB64), (0x0805E030, 0x0803E078),
        (0x0805E038, 0x080D0B78), (0x0805E04C, 0x08035E90),
        (0x0805E062, 0x0805DBFC),
    ),
    0x080BFE8C: (
        (0x080BFEA0, 0x08040BC0), (0x080BFED6, 0x0807F5B0),
        (0x080BFEE6, 0x080BFAB8),
    ),
    0x080BFAB8: (
        (0x080BFADC, 0x080D0BDC), (0x080BFB0C, 0x0806ACEC),
        (0x080BFB60, 0x08008034), (0x080BFB68, 0x0806AC00),
        (0x080BFC40, 0x08008034), (0x080BFC48, 0x0806AB70),
        (0x080BFCEE, 0x08008C3C), (0x080BFCFA, 0x0807F574),
        (0x080BFD5A, 0x08008034), (0x080BFD62, 0x0806AB70),
        (0x080BFE3A, 0x080BFF08), (0x080BFE4A, 0x080D0BC8),
    ),
    0x080BFF08: (
        (0x080BFF7C, 0x080D0888), (0x080BFF84, 0x080B4DCC),
        (0x080BFF96, 0x080B3CA4), (0x080BFFB0, 0x080B3C78),
        (0x080BFFCC, 0x080B29A8), (0x080C00B6, 0x0806ACEC),
        (0x080C00F6, 0x080C64D4), (0x080C0112, 0x080BF204),
        (0x080C0266, 0x08001700), (0x080C028C, 0x08001700),
        (0x080C02F0, 0x080C7850), (0x080C02FA, 0x080B18A0),
        (0x080C0358, 0x080C7850), (0x080C0362, 0x080BBF68),
        (0x080C036A, 0x080B2A60), (0x080C03E2, 0x0806AC00),
        (0x080C0440, 0x080C0C44), (0x080C045A, 0x080B1AC0),
        (0x080C048A, 0x080B1AC0), (0x080C04A2, 0x080B1AC0),
        (0x080C04B6, 0x080B1AC0), (0x080C053C, 0x080B1A68),
        (0x080C055E, 0x080B1AC0), (0x080C0574, 0x080B1B98),
        (0x080C0582, 0x080B1904), (0x080C0590, 0x080B19BC),
        (0x080C0598, 0x080B2AC0), (0x080C05AA, 0x080B29A8),
        (0x080C05B4, 0x080B4DE4), (0x080C05C8, 0x080B0108),
        (0x080C05F2, 0x080C0C44), (0x080C075A, 0x080C5E80),
        (0x080C075E, 0x0806C36C), (0x080C0774, 0x080CFD14),
        (0x080C0792, 0x080C6478), (0x080C07AA, 0x0806C714),
    ),
    0x080BD0F0: (
        (0x080BD17A, 0x080B60D0), (0x080BD1D0, 0x080B60D0),
        (0x080BD1F6, 0x080B60D0), (0x080BD240, 0x0806C3E8),
    ),
    0x0805E6D0: (
        (0x0805E6F8, 0x08008034), (0x0805E700, 0x08018EA0),
        (0x0805E70A, 0x0805A708), (0x0805E71C, 0x0805ACF8),
        (0x0805E742, 0x0805E618), (0x0805E754, 0x0805E5AC),
        (0x0805E764, 0x0805E280), (0x0805E76E, 0x0805AC1C),
        (0x0805E77C, 0x0805E080),
    ),
    0x0805BD98: (
        (0x0805BDA8, 0x0805A6B8), (0x0805BDB2, 0x0805A68C),
        (0x0805BDBC, 0x080713A8),
    ),
    0x0805BC70: (
        (0x0805BC8E, 0x0805B99C), (0x0805BCA6, 0x0805B95C),
    ),
    0x0805E788: (
        (0x0805E7B8, 0x0805BC24), (0x0805E7C4, 0x0805DBA4),
        (0x0805E7D0, 0x0805DBD0), (0x0805E7DA, 0x08009040),
        (0x0805E7F6, 0x0805E3FC), (0x0805E80E, 0x0805E6D0),
        (0x0805E812, 0x08041028),
    ),
    0x0805EA54: (
        (0x0805EA6C, 0x0805A708), (0x0805EA7E, 0x0805BD98),
        (0x0805EA96, 0x0805A780), (0x0805EAA8, 0x080D0B78),
        (0x0805EABC, 0x080BBE48), (0x0805EAD6, 0x080BF110),
        (0x0805EADC, 0x08036544), (0x0805EAE8, 0x080BB540),
        (0x0805EAF2, 0x08035ED8), (0x0805EAFE, 0x0803E078),
        (0x0805EB0C, 0x0805A7C4), (0x0805EB1E, 0x080D0B78),
        (0x0805EB38, 0x08035E50), (0x0805EB42, 0x0805A708),
        (0x0805EB56, 0x0805C0DC), (0x0805EB68, 0x0805BD18),
        (0x0805EB72, 0x0803DA04), (0x0805EB80, 0x0805BD18),
        (0x0805EB8C, 0x0803D9B0), (0x0805EB9A, 0x080A86A4),
        (0x0805EBA4, 0x0805BEA8), (0x0805EBB6, 0x0805BD18),
        (0x0805EBC0, 0x0803D854), (0x0805EBCE, 0x0805BD18),
        (0x0805EBDA, 0x0803D800), (0x0805EBE8, 0x080A85C4),
        (0x0805EBEC, 0x0803F000), (0x0805EBFE, 0x0805BD18),
        (0x0805EC08, 0x0803DA04), (0x0805EC16, 0x0805BD18),
        (0x0805EC22, 0x0803D9B0), (0x0805EC30, 0x080A86A4),
        (0x0805EC3E, 0x0805E820), (0x0805EC48, 0x0805A708),
        (0x0805EC5A, 0x0805AA40), (0x0805EC6E, 0x0805AC1C),
        (0x0805EC7C, 0x08009924), (0x0805EC86, 0x0805CD38),
        (0x0805EC92, 0x0805C10C), (0x0805EC96, 0x08041028),
    ),
    0x080BB1E4: (
        (0x080BB1F8, 0x080BAF1C), (0x080BB206, 0x080BA410),
        (0x080BB228, 0x080BAF44), (0x080BB238, 0x080BA914),
        (0x080BB240, 0x080BA990),
    ),
    0x080B7FAC: (
        (0x080B7FD4, 0x080ABC90), (0x080B803C, 0x0805CD38),
        (0x080B805A, 0x0805A6DC), (0x080B806A, 0x0805BC70),
        (0x080B807E, 0x08008EB0), (0x080B8090, 0x08007A0C),
        (0x080B80A0, 0x080097AC), (0x080B80C8, 0x0805AB90),
        (0x080B8122, 0x0805BF08), (0x080B8174, 0x0805BE58),
        (0x080B81A6, 0x0805AD1C), (0x080B81BE, 0x0805BBAC),
        (0x080B81DA, 0x0805AF0C), (0x080B81EC, 0x0805AF6C),
        (0x080B81F8, 0x0805CC94), (0x080B8204, 0x0805A924),
    ),
}

GBA_BATTLE_GROUP_EXIT_DIRECT_CALLERS = {
    0x0800947C: (
        0x0804EC36, 0x08057424, 0x08065E30, 0x08065FF6,
        0x08073952, 0x0808B56A, 0x0809651C, 0x080965F2,
    ),
    0x080572A0: (0x080566B4, 0x08056820, 0x080578C4, 0x080590A4),
    0x0805746C: (0x08057D3C, 0x08058938),
    0x08058EE8: (),
    0x08058330: (0x08058E6A,),
    0x080583D0: (0x08058984, 0x08058A2E, 0x08058BFC),
    0x080585C0: (0x08058DF6,),
    0x08058760: (0x08058B46,),
    0x080588EC: (0x08026622, 0x08058B0C, 0x08058C3E),
    0x0805899C: (0x08058E1A,),
    0x08058B30: (0x08058CA8,),
    0x08058BAC: (0x0804D28C, 0x08050722, 0x08058E0E, 0x08058EDC),
    0x08058D70: (0x08058E58,),
    0x08058E28: (0x08058F28,),
    0x0805C558: (
        0x08032BE2, 0x080480BE, 0x0804BCF0, 0x0804C0AA,
        0x08058E34, 0x08058EFC, 0x0805C5AC, 0x0805C5C0, 0x0805F26A,
    ),
    0x0805815C: (0x0802657A, 0x0804FEE2, 0x080583C4, 0x08058E7A, 0x08058F1E),
    0x08057AA8: (0x0805802A, 0x080580EE, 0x08058284),
    0x08057944: (
        0x08057C9E, 0x080585AA, 0x080588D6, 0x08059BFE,
        0x0805A222,
    ),
    0x08057D54: (0x08058240,),
    0x08057F54: (0x0804CEA2, 0x0805811A),
    0x08058064: (0x08058274, 0x08058D60, 0x08058EC2),
    0x08057A20: (0x08057CB8, 0x08057CD2),
    0x0805A8B4: (
        0x0805A986, 0x0805A9D2, 0x0805AA0A, 0x0805AA18,
        0x0805AAB6, 0x0805AB02, 0x0805AB1C, 0x0805C788,
        0x0805C7C2, 0x0805C7D0, 0x0805C84E, 0x0805C896,
        0x0805C8A4, 0x0805CD68,
    ),
    0x0805A924: (
        0x0802778A, 0x08031474, 0x080319FA, 0x08058928,
        0x0805D236, 0x0805DD30, 0x0805E014, 0x0805ED82,
        0x080652E2, 0x080B8204,
    ),
    0x0805DBFC: (
        0x080319C2, 0x0805E062, 0x0805E5FC, 0x0805E6C2,
        0x0805F09A,
    ),
    0x0805D8B4: (0x0805DCE6,),
    0x080AF800: (
        0x08051D66, 0x0805927C, 0x0805DCBA, 0x0806541A,
        0x08065DDA, 0x080732C6, 0x0807370C, 0x0807412A,
        0x080777C0, 0x080806F2, 0x08087494, 0x080929BA,
        0x08092F3E, 0x08094680, 0x08094FC6, 0x080954C2,
        0x080965B4, 0x08098308, 0x08098F3A, 0x080991C2,
        0x0809927E, 0x08099C24, 0x0809EEAE, 0x0809EFCE,
        0x080A0C60, 0x080A1CD4, 0x080A1F90, 0x080A2338,
        0x080A2698, 0x080A3208, 0x080A37C6, 0x080A3BB2,
        0x080A3C52, 0x080A47F8, 0x080A4F5E, 0x080A597A,
        0x080A6336, 0x080B837C, 0x080C585E, 0x080C5BE8,
    ),
    0x080AF594: (0x080AF7E0, 0x080AF86C),
    0x080AE4D8: (0x0804EFBA, 0x080AF702, 0x080B7E4E),
    0x080AE62C: (0x0804F0AE, 0x080AF716, 0x080B8640),
    0x080473E8: (
        0x08047496, 0x0804B3AE, 0x08058AA0, 0x0805928A,
        0x0805DCC2,
    ),
    0x0805D770: (0x0805DB0A,),
    0x0805DAC4: (0x08031622, 0x0805E66A, 0x0805F0CA),
    0x0805DD80: (
        0x08031636, 0x0805E49A, 0x0805E682, 0x0805EFAA,
        0x0805F0DE,
    ),
    0x080BFE8C: (0x0805DAF8,),
    0x080BFAB8: (0x0802B0E6, 0x0802B232, 0x08031DFA, 0x080BFEE6),
    0x080BFF08: (
        0x0804D080, 0x0804E4BA, 0x08050594, 0x080552E4,
        0x080582FC, 0x080BF8EE, 0x080BFE3A,
    ),
    0x0805BC70: (
        0x08027694, 0x0803146A, 0x080319F0, 0x0805891E,
        0x0805BD00, 0x0805CFEC, 0x080B806A,
    ),
    0x0805E5AC: (0x0805E754,),
    0x0805E618: (0x0805E742,),
    0x0805E6D0: (0x0805E80E,),
    0x0805E788: (
        0x08028D8A, 0x08028DBA, 0x080295C4, 0x080295F6,
        0x08029E96, 0x08029EE4, 0x0802A5BC, 0x0802A9A8,
        0x0802B3A8, 0x0802B6D0, 0x080538A8, 0x080544BE,
        0x080548FC, 0x0805744A, 0x08057A80, 0x08057A9C,
        0x08072576,
    ),
    0x0805EA54: (
        0x0804EBFA, 0x0804EC0E, 0x080573CE, 0x0805ECF8,
        0x0805ED20, 0x08072454, 0x0808B150, 0x0808B4F2,
        0x0808B52C,
    ),
    0x080B7FAC: (
        0x08005DFC, 0x080495CA, 0x08049C4E, 0x0804A098,
        0x0804A5D4, 0x0804BA0A, 0x080503C2, 0x08096C7C,
    ),
}

GBA_BATTLE_GROUP_EXIT_SAVED_LR_EPILOGUES = (
    (0x08058F30, bytes.fromhex("80bc02bc0847")),
    (0x080583C8, bytes.fromhex("01b090bc01bc0047")),
    (0x080585B6, bytes.fromhex("0bb0b0bc02bc0847")),
    (0x08058758, bytes.fromhex("0ab090bc02bc0847")),
    (0x080588E2, bytes.fromhex("0ab090bc02bc0847")),
    (0x0805893C, bytes.fromhex("01b080bc01bc0047")),
    (0x08058B28, bytes.fromhex("06b080bc01bc0047")),
    (0x08058B9A, bytes.fromhex("03b090bc01bc0047")),
    (0x08058D64, bytes.fromhex("06b080bc01bc0047")),
    (0x08058E1E, bytes.fromhex("03b080bc01bc0047")),
    (0x08058E7E, bytes.fromhex("80bc01bc0047")),
    (0x08058288, bytes.fromhex("05b090bc01bc0047")),
    (0x08057D4A, bytes.fromhex("0cb0b0bc02bc0847")),
    (0x08057AA0, bytes.fromhex("02b090bc01bc0047")),
    (0x0805E816, bytes.fromhex("02b0b0bc01bc0047")),
)

GBA_BATTLE_IMMEDIATE_RETREAT_SAVED_LR_EPILOGUES = (
    (0x08057122, bytes.fromhex("02b090bc01bc0047")),
    (0x0805ED48, bytes.fromhex("02b090bc01bc0047")),
)

GBA_BATTLE_LOCAL_TARGET_0802F7B4_BL_CALLS = (
    (0x0802F7DC, 0x08028CF0), (0x0802F7EA, 0x0805C5DC),
    (0x0802F7FE, 0x0805BE20), (0x0802F80A, 0x0803CAF0),
    (0x0802F81E, 0x080BCC28), (0x0802F832, 0x0803CB00),
    (0x0802F84C, 0x0803DF98), (0x0802F892, 0x0803CB00),
    (0x0802F8AC, 0x08028CF0), (0x0802F8D2, 0x0805ACF8),
    (0x0802F932, 0x0805ACF8), (0x0802F954, 0x0805ACF8),
    (0x0802F996, 0x08028CF0),
)
GBA_BATTLE_GATE_WRAPPER_0802BF6C_BL_CALLS = (
    (0x0802BF8A, 0x0802BDB4),
    (0x0802BFAE, 0x0802BB14),
)
GBA_BATTLE_GATE_PREDICATE_0802BDB4_BL_CALLS = (
    (0x0802BDD0, 0x0805BD6C), (0x0802BDE8, 0x0803ED08),
    (0x0802BDF4, 0x0803EEA8), (0x0802BE06, 0x0805C470),
    (0x0802BE1E, 0x0805BB40), (0x0802BE36, 0x0805A780),
    (0x0802BE4E, 0x0802CA2C), (0x0802BE6C, 0x0803F3A0),
    (0x0802BEDC, 0x0805A780), (0x0802BEF4, 0x0802CA2C),
    (0x0802BF04, 0x0805BB14), (0x0802BF18, 0x0803F050),
    (0x0802BF2E, 0x0803F7F0), (0x0802BF46, 0x0802CA2C),
)
GBA_BATTLE_GATE_APPLY_0802BB14_BL_CALLS = (
    (0x0802BB32, 0x080284DC), (0x0802BB40, 0x0805BB6C),
    (0x0802BB50, 0x0803EEA8), (0x0802BB88, 0x0807104C),
    (0x0802BB9C, 0x0805BB40), (0x0802BBB6, 0x08071500),
    (0x0802BBC8, 0x080CBFB0), (0x0802BBF4, 0x080CBFB0),
    (0x0802BC02, 0x08071500), (0x0802BC16, 0x0803EFBC),
    (0x0802BC30, 0x080CBFB0), (0x0802BC3E, 0x08071500),
    (0x0802BC58, 0x0805BB40), (0x0802BC7C, 0x0802B464),
    (0x0802BC8E, 0x0805BB14), (0x0802BCA0, 0x0802B750),
    (0x0802BCAC, 0x0805A738), (0x0802BCBC, 0x0805A75C),
    (0x0802BCDC, 0x0803BA50), (0x0802BCEC, 0x0803EEA8),
    (0x0802BD00, 0x0803EEA8), (0x0802BD2C, 0x08037330),
    (0x0802BD38, 0x0803EEF8), (0x0802BD44, 0x0803EEA8),
    (0x0802BD52, 0x08037330), (0x0802BD60, 0x0805B044),
    (0x0802BD6A, 0x0805C194), (0x0802BD74, 0x08071500),
    (0x0802BD82, 0x0805B88C), (0x0802BD86, 0x0803EEA8),
    (0x0802BD92, 0x0802B8C4), (0x0802BD9A, 0x080B156C),
    (0x0802BD9E, 0x0802B800), (0x0802BDA2, 0x0802B858),
)
GBA_BATTLE_RUNTIME_B15_SUB_0805AFA8_BL_CALLS = (
    (0x0805AFC0, 0x0805AF48),
    (0x0805AFD0, 0x08071238),
    (0x0805AFDE, 0x0805AF6C),
)
GBA_BATTLE_RUNTIME_B15_ADD_0805AFEC_BL_CALLS = (
    (0x0805B004, 0x0805ACF8),
    (0x0805B018, 0x0805AF48),
    (0x0805B02A, 0x080711D4),
    (0x0805B038, 0x0805AF6C),
)

GBA_BATTLE_PLAYER_APPLY_DIRECT_CALLERS = {
    0x0802F7B4: (0x080307C6, 0x08030892, 0x08030DE2, 0x08030EC2),
    0x0802BF6C: (0x0804BF94,),
    0x0802BDB4: (0x0802633C, 0x08026390, 0x08026430, 0x0802BF8A, 0x0803C5A0),
    0x0802BB14: (0x0802635C, 0x080263B0, 0x08026450, 0x0802BFAE),
}

GBA_BATTLE_PLAYER_MOVE_0803090C_BL_CALLS = (
    (0x08030936, 0x0802FFD0), (0x08030956, 0x08030194),
    (0x0803096C, 0x0805B044), (0x08030986, 0x0805A780),
    (0x0803099E, 0x0802E7E4), (0x080309BA, 0x0802F9A4),
    (0x08030A12, 0x0805A780), (0x08030A3C, 0x0803EC88),
    (0x08030A54, 0x0803F7B8), (0x08030A78, 0x0802E2A4),
    (0x08030A90, 0x0803DF98), (0x08030AAC, 0x0805C68C),
    (0x08030B1C, 0x0803E8EC), (0x08030B28, 0x0803EF78),
    (0x08030B44, 0x0803E968), (0x08030B58, 0x08035ED8),
    (0x08030B6A, 0x0803DF98), (0x08030B88, 0x0803E078),
    (0x08030B9A, 0x08035E50), (0x08030BB8, 0x0803E968),
    (0x08030BCE, 0x0805A7C4), (0x08030BF4, 0x080BE790),
    (0x08030C34, 0x080BB390), (0x08030C40, 0x08035FCC),
    (0x08030C78, 0x0802EF64), (0x08030C9C, 0x0802F318),
    (0x08030CA0, 0x0803E7A8), (0x08030CBA, 0x0803E728),
    (0x08030CCE, 0x0805BD48), (0x08030CEA, 0x0803E770),
    (0x08030D00, 0x0802F754), (0x08030D1A, 0x0805B044),
    (0x08030D24, 0x0805C194), (0x08030D44, 0x0804D724),
    (0x08030D62, 0x0803E028), (0x08030D80, 0x0805BB6C),
    (0x08030D90, 0x0807F5B0), (0x08030D9A, 0x080B0108),
    (0x08030DB4, 0x0804D658), (0x08030DC8, 0x0803E078),
    (0x08030DE2, 0x0802F7B4), (0x08030DF4, 0x0805B044),
    (0x08030DFE, 0x0805C194), (0x08030E30, 0x0803E078),
    (0x08030E42, 0x08035E50), (0x08030E48, 0x08040F20),
    (0x08030E54, 0x0805B044), (0x08030E68, 0x0805BB6C),
    (0x08030E82, 0x0804D658), (0x08030E96, 0x0807F5B0),
    (0x08030EA0, 0x080B0108), (0x08030EC2, 0x0802F7B4),
    (0x08030ED4, 0x0805B044), (0x08030EDE, 0x0805C194),
    (0x08030EEA, 0x0802EE18), (0x08030F04, 0x0805A780),
    (0x08030F2A, 0x0802EE9C),
)

GBA_BATTLE_COM_WAIT_08027B3C_BL_CALLS = (
    (0x08027B46, 0x0802542C),
    (0x08027B52, 0x080323C4),
    (0x08027B5E, 0x0805B070),
)

GBA_BATTLE_PLAYER_MOVE_0803090C_DIRECT_CALLERS = (0x0804BF04, 0x0804BF68)
GBA_BATTLE_COM_WAIT_08027B3C_DIRECT_CALLERS = (
    0x0802236C, 0x08022560, 0x080225E8, 0x080227DC,
    0x08022830, 0x080228E8, 0x08022934, 0x08022A6C,
    0x08022B50, 0x08026D8E, 0x08026F7A,
)

GBA_BATTLE_PLAYER_SELECTED_STEP_0804C00C_BL_CALLS = (
    (0x0804C040, 0x0804AF68),
    (0x0804C052, 0x0804B338),
    (0x0804C058, 0x0804B5FC),
    (0x0804C06A, 0x0804B614),
    (0x0804C070, 0x0804BAC4),
)

GBA_BATTLE_PLAYER_SELECTED_STEP_0804C200_BL_CALLS = (
    (0x0804C218, 0x080BDF5C),
    (0x0804C22C, 0x080406F0),
    (0x0804C246, 0x0807F5B0),
    (0x0804C24A, 0x0804113C),
    (0x0804C254, 0x080BED00),
    (0x0804C264, 0x080BC7CC),
    (0x0804C26C, 0x080411AC),
    (0x0804C27A, 0x0804AF68),
    (0x0804C2E0, 0x080C5E80),
    (0x0804C2EA, 0x0804AC8C),
    (0x0804C2F8, 0x080CFD14),
    (0x0804C316, 0x080C6478),
    (0x0804C320, 0x0804AD28),
    (0x0804C32E, 0x08075DD8),
    (0x0804C34A, 0x080760B4),
    (0x0804C35A, 0x080BAEA0),
    (0x0804C390, 0x0804C00C),
    (0x0804C3B8, 0x0803E028),
    (0x0804C3CE, 0x0803DF98),
    (0x0804C3DC, 0x0804C088),
)

GBA_BATTLE_PLAYER_TARGET_0804BD8C_BL_CALLS = (
    (0x0804BDA2, 0x0805A780),
    (0x0804BDAC, 0x0805C15C),
    (0x0804BDBE, 0x0805BE20),
    (0x0804BDE0, 0x08009040),
    (0x0804BDF6, 0x08008034),
    (0x0804BE02, 0x0807F5B0),
    (0x0804BE1E, 0x0805C8F0),
    (0x0804BE2A, 0x08008034),
    (0x0804BE38, 0x0807F5B0),
    (0x0804BE44, 0x0804BBF0),
    (0x0804BE5C, 0x080BC7CC),
    (0x0804BE9A, 0x0803DF98),
    (0x0804BEBC, 0x0805A738),
    (0x0804BED4, 0x0805BB6C),
    (0x0804BEEA, 0x080300E0),
    (0x0804BEF6, 0x0804BC0C),
    (0x0804BF04, 0x0803090C),
    (0x0804BF1A, 0x0804BC54),
    (0x0804BF34, 0x0804BC0C),
    (0x0804BF4E, 0x080300E0),
    (0x0804BF5A, 0x0804BC0C),
    (0x0804BF68, 0x0803090C),
    (0x0804BF7A, 0x0803ED08),
    (0x0804BF86, 0x0804BC0C),
    (0x0804BF94, 0x0802BF6C),
    (0x0804BFB2, 0x080B60D0),
    (0x0804BFD0, 0x080BB714),
    (0x0804BFD8, 0x080BB7C8),
    (0x0804BFDC, 0x0804AE20),
    (0x0804BFFC, 0x0804BC0C),
)

GBA_BATTLE_PLAYER_OCCUPIED_TARGET_0804BC54_BL_CALLS = (
    (0x0804BC66, 0x0805A6B8),
    (0x0804BC76, 0x0804BC0C),
    (0x0804BC7A, 0x08032EF0),
    (0x0804BC7E, 0x0804AE20),
    (0x0804BCA0, 0x0805C68C),
    (0x0804BCB6, 0x0802C658),
    (0x0804BCC2, 0x0804BC0C),
    (0x0804BCCC, 0x0802C85C),
    (0x0804BCD0, 0x0804AE20),
    (0x0804BCF0, 0x0805C558),
    (0x0804BD02, 0x0805C15C),
    (0x0804BD14, 0x0805BE20),
    (0x0804BD26, 0x0805C290),
    (0x0804BD38, 0x0805C3F0),
    (0x0804BD44, 0x0804BC0C),
    (0x0804BD4E, 0x0805A6B8),
    (0x0804BD6A, 0x0805C15C),
)

GBA_BATTLE_PLAYER_PRIMARY_COMMAND_08032B44_BL_CALLS = (
    (0x08032B5E, 0x080AC36C),
    (0x08032B82, 0x080A8960),
    (0x08032B8E, 0x08006F48),
    (0x08032BAC, 0x080AA7C8),
    (0x08032BE2, 0x0805C558),
    (0x08032BF6, 0x0805C8F0),
    (0x08032C00, 0x0807F5B0),
    (0x08032C04, 0x080B1590),
)

GBA_BATTLE_PLAYER_ENEMY_TARGET_0802C85C_BL_CALLS = (
    (0x0802C870, 0x0802C658),
    (0x0802C89C, 0x0805A738),
    (0x0802C8AC, 0x0805A75C),
    (0x0802C8C2, 0x0805A738),
    (0x0802C8D2, 0x0805A75C),
    (0x0802C8E0, 0x080363A8),
    (0x0802C908, 0x080BF360),
    (0x0802C916, 0x080BC254),
    (0x0802C9CA, 0x080CBB3C),
)

GBA_BATTLE_NORMAL_ATTACK_08028CF0_BL_CALLS = (
    (0x08028D0C, 0x0803BB48),
    (0x08028D1E, 0x08028990),
    (0x08028D2C, 0x0805B044),
    (0x08028D36, 0x0805C194),
    (0x08028D40, 0x08071500),
    (0x08028D4E, 0x0805B88C),
    (0x08028D5C, 0x080377D8),
    (0x08028D66, 0x0805ACF8),
    (0x08028D7C, 0x0805BC24),
    (0x08028D8A, 0x0805E788),
    (0x08028D96, 0x0805ACF8),
    (0x08028DAC, 0x0805BC24),
    (0x08028DBA, 0x0805E788),
)

GBA_BATTLE_NORMAL_ATTACK_DIRECT_CALLERS = (
    0x08026A6A,
    0x08026EAA,
    0x08027082,
    0x08029C22,
    0x0802F7DC,
    0x0802F8AC,
    0x0802F996,
)

GBA_BATTLE_PLAYER_ENEMY_TARGET_TABLES = (
    (
        0x081E361C,
        bytes.fromhex("1400150016001700180019001a00"),
        "bf29b41853170124c7a3d16370246b8f650ae48d051cb05c16cb1b935bcd45bc",
    ),
    (
        0x081E362C,
        bytes.fromhex(
            "f18c0208d59b020839a50208f1a80208"
            "5d970208b9b3020821b60208"
        ),
        "c8208cdafce03b137c4dd78382b06cadc3310b84ea0c0d4ba9717ab0d6aaa3a1",
    ),
)

GBA_BATTLE_PLAYER_ENEMY_TARGET_THUNK = (
    0x080CBB3C,
    bytes.fromhex("1847c046"),
    "37621e9c1582594d06380bfb47f5e8e55f76186af57d8455c5cae1d89bfe7742",
)

GBA_BATTLE_PLAYER_PRIMARY_COMMAND_08032EF0_BL_CALLS = (
    (0x08032F0A, 0x0805A780),
    (0x08032F16, 0x080363A8),
    (0x08032F24, 0x08032C24),
    (0x08032F54, 0x080BF360),
    (0x08032F62, 0x080BC254),
    (0x08033008, 0x08032B44),
    (0x08033026, 0x080CBB40),
)

GBA_BATTLE_PRIMARY_HANDLER_ROM_BODY_SHA256 = {
    "strategy_08056e5c": (0x08056E5C, 0x08056FC0, "790b9a2b87c1d0c2f84aa11926d4d71bf8a22911012e277440604d65b5c6d94e"),
    "retreat_08058ee8": (0x08058EE8, 0x08058F38, "53d5d32534de5869ca8674584a2c181aba30760d8978eb9dc1e45e6f4cfecbc6"),
    "ceasefire_0805a528": (0x0805A528, 0x0805A68C, "4292b74c1f97c5c84306262d953d72f3dfcec579a53600f8bba8e0c29289e6f0"),
    "fire_clear_080311a4": (0x080311A4, 0x08031268, "73a94c807155e9661077572599ecf11680cd5a66dd3343234dfb98498b885691"),
    "defection_resolve_08031ca8": (0x08031CA8, 0x08031D80, "8006e9963b6179f12602064bde1f65608fe17da684f56e97d221869ab2e439b2"),
    "defection_08032238": (0x08032238, 0x08032334, "d8f805332bfa3cce1d56e2ed6d9a5acb3a138338df6c660abc1cbe23d6cfc3e0"),
    "repair_080323c4": (0x080323C4, 0x08032588, "7049551e82e280303c8c912da1394749592b094adc3fb296fd626a58f472de0f"),
    "taunt_08032a94": (0x08032A94, 0x08032B44, "dd15729d6cfb56df585bce4554854fc1712aacfe27605825f93fc92832fe9933"),
    "info_0804b338": (0x0804B338, 0x0804B3C4, "e4aa998eb3d1971f48cf7426a51cb3c9c7ad9a284c93abc211283b0be0deb516"),
    "delegate_0804b5fc": (0x0804B5FC, 0x0804B614, "8c5968492bbbd3a07aacfde75b7fc25d0dbafa0603af1b79322072de4c1e8c18"),
    "trap_info_0804b614": (0x0804B614, 0x0804B774, "beed353db436133cd1448f5fcb578aeee74c1b3c0ab459890256be470b95fee1"),
    "sortie_0804bac4": (0x0804BAC4, 0x0804BBF0, "179091e50b0a21c6b45b24b1671d25ef1597bcc6aa4d904b5a6c05573cd87029"),
}

GBA_BATTLE_LIGHTNING_ROM_BODY_SHA256 = {
    "availability_08055cbc": (0x08055CBC, 0x08055D24, "70302af6aca7ddf3f94e6742ef59f9203a3ed956eb428398449fad3e73503494"),
    "target_list_08055d24": (0x08055D24, 0x08055E4C, "75c5eaefedc2292cec25a4c77f5d98356ab5f2f6d679d769e2c1891921a02c35"),
    "target_chooser_08055e4c": (0x08055E4C, 0x08055EE4, "960ee50124e5a7c0fc3a9768c7216d9a07b27f96302b2380bf78b7f5b2fb6fe3"),
    "caster_selector_08055ee4": (0x08055EE4, 0x08055F88, "fa5b54d0e430fbb4182d9aa27f4b714bed49dd530a79a1777654a47027bc8d1e"),
    "member_wound_08055f88": (0x08055F88, 0x080560A0, "6f82dda489b6e368738d8458ba4279852b3efe25b75cc9bfc84f28e619a15e55"),
    "gameplay_apply_080560a0": (0x080560A0, 0x080561F0, "2695c227dd611eb18436ef7a9b3b87dd3a06861ff1f865b4e8906033f5c470fe"),
    "presenter_080561f0": (0x080561F0, 0x080562D4, "fe5f8e9ac3359658d5489d9925e157ccb518e9fbdad3b8fa8de7126fa4a6d2df"),
    "shared_apply_080562d4": (0x080562D4, 0x08056340, "5df6dc43e9d73fa5e67ea794966b76323943ac7aeb65588635f91f8bb37f8871"),
    "confirm_08056340": (0x08056340, 0x08056388, "389934d54391f0e40ddf6ab477d117676503b5788d99345eb8cd21bd67752fa9"),
}

GBA_BATTLE_CEASEFIRE_NEGOTIATION_ROM_BODY_SHA256 = {
    "envoy_auto_08059108": (0x08059108, 0x08059238, "d9056ba2835bc79a07bc830b2c6f20f11a32e55c368871edc4ab94f97a385481"),
    "envoy_manual_08059238": (0x08059238, 0x080592B0, "c469937b520f8bbf82779fcbd5bcc5d992a8aa7d495fe3f43904a6c8b500cae9"),
    "envoy_resolve_080592b0": (0x080592B0, 0x08059300, "ca380457f6a9d1c436b4ab7dd788927cce907dbffdba3909e646fd33783ca4c2"),
    "present_frame_08059300": (0x08059300, 0x08059354, "7d5d5e7be6296c3f8f369f9444d46e87b1b13fe6bfec4c483bad11048efbe7b8"),
    "present_outcome_08059354": (0x08059354, 0x0805940C, "4f62cb79d16a5a606548c61a67eaf1311c9f1374df4aa7e88663d7a1820285c1"),
    "present_envoy_0805940c": (0x0805940C, 0x080594C4, "fbb82d9c8d6d42a4cfe63900a6d9a5729be16e13b568a430ae552e4d9f1a0fc2"),
    "surrender_city_gate_080594c4": (0x080594C4, 0x080594F0, "7f2452b40314342fa1b4a9b785143381c530bed91b033b1a2e83ca3007cce8fb"),
    "surrender_chance_080594f0": (0x080594F0, 0x08059654, "827327fe654aab8ff358c56bd277938120b9daeb978febe458ea91f2008da555"),
    "surrender_main_08059654": (0x08059654, 0x08059860, "8be06d19adff3566c8ba46dac902140e720c1fcbe54474e4f5a34c9dba2ae72d"),
    "open_pred_a_08059860": (0x08059860, 0x08059960, "1e390be9e23c22b1a6f29eb4f127a61be528c09a284a3c060aa22d72b0864374"),
    "open_pred_b_08059960": (0x08059960, 0x080599E4, "b9559b804d15bf59365e31f9afb136a183255be7ba915663f932141cd355dc38"),
    "open_dispatch_080599e4": (0x080599E4, 0x08059A28, "640e1678665ba09716ed0e0d995b3dee868c5dc0f1e0e7e0730740e796e8eb0b"),
    "surrender_open_apply_08059a28": (0x08059A28, 0x08059C64, "26eeb0d359d7a238b54ec2ad3bd46525609c0c84829989550f4b589ce6a5c64c"),
    "open_main_08059c64": (0x08059C64, 0x08059E54, "2dc407fa12cfdf57282287a3db21043e74b182d54c47bf5e0f133e864f921427"),
    "payment_08059e58": (0x08059E58, 0x08059F30, "4b9d2e4e29d999972cd0d0fe5799e8ff50fdf24f0f364bb3e27facda63e7c089"),
    "peace_chance_08059f30": (0x08059F30, 0x0805A010, "82735de233093a206ee9bdb8904f0f5b8fbca78fb98e74af7ac558829c69d1f1"),
    "peace_apply_0805a010": (0x0805A010, 0x0805A244, "9fdd6b7b36efd1cc12a2805669bc69c94c99967c9efffed8fd822dbec2692f03"),
    "peace_main_0805a244": (0x0805A244, 0x0805A3B8, "86d339908455b49b6e27c3c8933ae7125552e8de02a4424d540fed0faa98ab27"),
    "availability_0805a3b8": (0x0805A3B8, 0x0805A528, "062746157ab52b1db7503f69fbe3e0fae37a86bc510737d8ff8791806055d26b"),
    "settle_modes_08058f38": (0x08058F38, 0x08058FB0, "a8813cf4a6e71c2b7b2637ced1bc3b82496dec55111fe636fe42e46b3cab0add"),
    "settle_move_08058fb0": (0x08058FB0, 0x08059108, "c7a6a39d3b9035e590fd91530b5eeb51427f1ddf218eda65bd7630da5c55edcf"),
}

GBA_BATTLE_CEASEFIRE_NEGOTIATION_DIRECT_CALLERS = {
    0x08059108: (0x080592CC,),
    0x08059238: (0x080592E2,),
    0x080592B0: (0x0805967A, 0x08059C98, 0x0805A278),
    0x08059300: (0x080593C4, 0x080593FC, 0x0805947C, 0x080594B4),
    0x08059354: (0x080597B4, 0x08059DEA, 0x0805A354),
    0x0805940C: (0x080597C4, 0x08059DFA, 0x0805A362),
    0x080594C4: (0x080595DA, 0x08059748),
    0x080594F0: (0x08059796,),
    0x08059654: (),
    0x08059860: (0x08059A04,),
    0x08059960: (0x08059A14,),
    0x080599E4: (0x08059DBE,),
    0x08059A28: (0x08059E08,),
    0x08059C64: (),
    0x08059E58: (0x0805A258,),
    0x08059F30: (0x0805A338,),
    0x0805A010: (0x0805A38E,),
    0x0805A244: (),
    0x0805A3B8: (0x0805A538,),
    0x08058F38: (0x08059C48, 0x0805A22C),
    0x08058FB0: (0x08059C54, 0x0805A238),
}

GBA_BATTLE_CEASEFIRE_NEGOTIATION_BL_CALLS = {
    0x08059108: ((0x08059120, 0x080BBECC), (0x0805912E, 0x080409BC), (0x0805913E, 0x08071468), (0x08059154, 0x08071500), (0x08059180, 0x0805BEA8), (0x080591A6, 0x0807F5B0), (0x080591BC, 0x080BC1FC), (0x080591C2, 0x0807F768), (0x080591D0, 0x08008034), (0x080591DA, 0x0807F5B0), (0x080591E4, 0x080B00D8), (0x080591F4, 0x080BC254)),
    0x08059238: ((0x0805924C, 0x08040AC0), (0x08059254, 0x0807F5B0), (0x08059264, 0x080C7850), (0x0805927C, 0x080AF800), (0x0805928A, 0x080473E8)),
    0x080592B0: ((0x080592CC, 0x08059108), (0x080592E2, 0x08059238)),
    0x08059300: ((0x08059312, 0x080BBECC), (0x08059326, 0x080BC1FC), (0x0805932C, 0x0807F768), (0x08059336, 0x080BC254), (0x0805933A, 0x0807F6A8)),
    0x08059354: ((0x08059370, 0x08040110), (0x0805938A, 0x08040110), (0x080593BC, 0x080773FC), (0x080593C4, 0x08059300), (0x080593F4, 0x080773FC), (0x080593FC, 0x08059300)),
    0x0805940C: ((0x08059428, 0x0805BD18), (0x08059438, 0x08040110), (0x0805944E, 0x0805BD18), (0x08059474, 0x080773FC), (0x0805947C, 0x08059300), (0x080594AC, 0x080773FC), (0x080594B4, 0x08059300)),
    0x080594C4: ((0x080594CE, 0x080AC458),),
    0x080594F0: ((0x080594FC, 0x0803FD2C), (0x0805950E, 0x08040110), (0x0805951E, 0x0800837C), (0x0805952E, 0x080084B0), (0x08059556, 0x080402A0), (0x08059564, 0x08006F48), (0x0805956E, 0x08060B34), (0x08059582, 0x0802E094), (0x0805958E, 0x0802E094), (0x080595AC, 0x0807104C), (0x080595DA, 0x080594C4), (0x0805960A, 0x0806AC84), (0x08059614, 0x08071468), (0x0805962E, 0x0806AC84), (0x08059640, 0x08071468)),
    0x08059654: ((0x08059664, 0x080BBECC), (0x0805966E, 0x0805BC24), (0x0805967A, 0x080592B0), (0x0805969A, 0x0805B044), (0x080596A4, 0x0805C194), (0x080596AE, 0x0805BD18), (0x080596BE, 0x08040110), (0x080596D0, 0x080773FC), (0x080596E4, 0x080BC1FC), (0x080596EA, 0x0807F768), (0x080596F4, 0x080BC254), (0x080596FA, 0x080401F4), (0x08059708, 0x08040110), (0x08059712, 0x0805BE20), (0x0805972A, 0x0807F5B0), (0x08059734, 0x080B0108), (0x08059748, 0x080594C4), (0x0805975E, 0x0807F5B0), (0x08059762, 0x080B1590), (0x08059796, 0x080594F0), (0x080597B4, 0x08059354), (0x080597C4, 0x0805940C), (0x080597FC, 0x0803FE9C), (0x0805981E, 0x0805A890), (0x08059832, 0x0805B044), (0x0805983C, 0x0805C194), (0x08059848, 0x0805ECA4)),
    0x08059860: ((0x0805986C, 0x080402A0), (0x0805987A, 0x08006F48), (0x08059884, 0x08060B34), (0x08059898, 0x0802E094), (0x080598A4, 0x0802E094), (0x080598C2, 0x0807104C), (0x080598D4, 0x08040110), (0x080598E4, 0x0800837C), (0x080598F4, 0x080084B0), (0x0805993C, 0x0806AC84), (0x0805994C, 0x08071468)),
    0x08059960: ((0x0805996C, 0x0803FD2C), (0x0805997E, 0x080402A0), (0x0805998C, 0x08006F48), (0x08059996, 0x08060B34), (0x080599A8, 0x08040110), (0x080599B2, 0x080084B0), (0x080599D0, 0x08071468)),
    0x080599E4: ((0x08059A04, 0x08059860), (0x08059A14, 0x08059960)),
    0x08059A28: ((0x08059A36, 0x080AC36C), (0x08059A76, 0x080A8960), (0x08059A84, 0x080A8960), (0x08059B42, 0x08040110), (0x08059B54, 0x0805C5DC), (0x08059B68, 0x0805BE20), (0x08059B80, 0x08008034), (0x08059B8A, 0x0807F5B0), (0x08059BA2, 0x080BF7D8), (0x08059BB2, 0x080A830C), (0x08059BCA, 0x080AA960), (0x08059BD2, 0x0807F5B0), (0x08059BD6, 0x080B1590), (0x08059BFE, 0x08057944), (0x08059C14, 0x080411FC), (0x08059C1A, 0x0803D854), (0x08059C24, 0x0803D8A8), (0x08059C2C, 0x0803D800), (0x08059C32, 0x0803DA04), (0x08059C3C, 0x0803DA58), (0x08059C44, 0x0803D9B0), (0x08059C48, 0x08058F38), (0x08059C54, 0x08058FB0)),
    0x08059C64: ((0x08059C74, 0x080BBECC), (0x08059C7E, 0x0805BD18), (0x08059C8C, 0x0805BC24), (0x08059C98, 0x080592B0), (0x08059CC2, 0x08040110), (0x08059CE0, 0x080773FC), (0x08059CF4, 0x080BC1FC), (0x08059CFA, 0x0807F768), (0x08059D04, 0x080BC254), (0x08059D28, 0x080401F4), (0x08059D46, 0x08040110), (0x08059D50, 0x0805BE20), (0x08059D6E, 0x0807F5B0), (0x08059D82, 0x08018EA0), (0x08059D90, 0x080B0108), (0x08059DBE, 0x080599E4), (0x08059DEA, 0x08059354), (0x08059DFA, 0x0805940C), (0x08059E08, 0x08059A28), (0x08059E3E, 0x0805B044), (0x08059E48, 0x0805C194)),
    0x08059E58: ((0x08059E62, 0x080B62BC), (0x08059E68, 0x0803D854), (0x08059E7E, 0x080B1064), (0x08059E94, 0x080B61A8), (0x08059E9C, 0x080BF1A0), (0x08059EBA, 0x0803DA04), (0x08059ED0, 0x080B1064), (0x08059EE6, 0x080B61A8), (0x08059EEE, 0x080BF1A0), (0x08059F10, 0x080B61A8), (0x08059F18, 0x080BF1A0)),
    0x08059F30: ((0x08059F3C, 0x0803FD2C), (0x08059F4E, 0x080402A0), (0x08059F5C, 0x08006F48), (0x08059F66, 0x08060B34), (0x08059F7A, 0x08040110), (0x08059F84, 0x0800837C), (0x08059F90, 0x08040110), (0x08059F9A, 0x080084B0), (0x08059FD8, 0x080CBFB0), (0x08059FE6, 0x0806AC84), (0x08059FF4, 0x08071468)),
    0x0805A010: ((0x0805A01C, 0x0803D900), (0x0805A026, 0x0803D8A8), (0x0805A030, 0x0803DAB0), (0x0805A03A, 0x0803DA58), (0x0805A046, 0x080AC36C), (0x0805A04C, 0x08040110), (0x0805A09C, 0x080AA7C8), (0x0805A100, 0x080A8960), (0x0805A108, 0x080402A0), (0x0805A140, 0x08006DC8), (0x0805A1B0, 0x0805C5DC), (0x0805A1C4, 0x0805BE20), (0x0805A1DC, 0x08008034), (0x0805A1E6, 0x0807F5B0), (0x0805A1FE, 0x080BF7D8), (0x0805A222, 0x08057944), (0x0805A22C, 0x08058F38), (0x0805A238, 0x08058FB0)),
    0x0805A244: ((0x0805A254, 0x080BBECC), (0x0805A258, 0x08059E58), (0x0805A26C, 0x0805BC24), (0x0805A278, 0x080592B0), (0x0805A296, 0x0805BD18), (0x0805A2A6, 0x08040110), (0x0805A2B8, 0x080773FC), (0x0805A2CC, 0x080BC1FC), (0x0805A2D2, 0x0807F768), (0x0805A2DC, 0x080BC254), (0x0805A2E2, 0x080401F4), (0x0805A2F0, 0x08040110), (0x0805A2FA, 0x0805BE20), (0x0805A310, 0x080B0108), (0x0805A338, 0x08059F30), (0x0805A354, 0x08059354), (0x0805A362, 0x0805940C), (0x0805A38E, 0x0805A010), (0x0805A39C, 0x0805B044), (0x0805A3A6, 0x0805C194)),
    0x0805A3B8: ((0x0805A3CC, 0x080010A0), (0x0805A3DE, 0x0805BD48), (0x0805A3F0, 0x080ABCD4), (0x0805A3FA, 0x08006DC8), (0x0805A42C, 0x080AC458), (0x0805A462, 0x0805BD6C), (0x0805A476, 0x080AC36C), (0x0805A482, 0x0803FE9C), (0x0805A4BE, 0x080A8960), (0x0805A4CC, 0x08006F48)),
    0x08058F38: ((0x08058F54, 0x0803FF10), (0x08058F72, 0x0805A890), (0x08058F8A, 0x0805ED5C)),
    0x08058FB0: ((0x08058FC8, 0x0803FE9C), (0x08058FE6, 0x0805A890), (0x08059052, 0x0805AB40), (0x080590A4, 0x080572A0), (0x080590C8, 0x0800A9E4), (0x080590F2, 0x08009D94)),
}

GBA_BATTLE_LIGHTNING_BL_CALLS = {
    0x08055CBC: (
        (0x08055CCE, 0x0803F000), (0x08055CEA, 0x0803F000),
        (0x08055D06, 0x0804DD68),
    ),
    0x08055D24: (
        (0x08055D8E, 0x0803EBB0), (0x08055DB4, 0x0803EC40),
        (0x08055DD8, 0x0803DF98),
    ),
    0x08055E4C: (
        (0x08055E58, 0x08071500), (0x08055E82, 0x08055D24),
        (0x08055E92, 0x08071500), (0x08055EB4, 0x08055D24),
        (0x08055EC4, 0x08071500),
    ),
    0x08055EE4: (
        (0x08055EF8, 0x0804DD68), (0x08055F2E, 0x08006BAC),
        (0x08055F6E, 0x0805B200),
    ),
    0x08055F88: (
        (0x08055F98, 0x0805A6B8), (0x08055FAA, 0x08008034),
        (0x08055FB2, 0x0806AB70), (0x08055FD6, 0x0805B0B4),
        (0x08055FE4, 0x08071238), (0x08055FFE, 0x0805B200),
        (0x0805600A, 0x08007D8C), (0x08056028, 0x0805A708),
        (0x0805603A, 0x0806ABB0), (0x0805604E, 0x0806ABB0),
        (0x0805605C, 0x08008034), (0x08056064, 0x0806ABB0),
        (0x0805606E, 0x0805AB40), (0x08056088, 0x0807F5B0),
        (0x0805608C, 0x080B1590),
    ),
    0x080560A0: (
        (0x080560BC, 0x0805ACF8), (0x080560C8, 0x080710A0),
        (0x080560D4, 0x080378D4), (0x080560E2, 0x0805ACF8),
        (0x080560EE, 0x080710A0), (0x080560F8, 0x0805AD1C),
        (0x08056102, 0x08037880), (0x0805610C, 0x08055F88),
        (0x08056116, 0x0805BD18), (0x08056124, 0x0805C0DC),
        (0x08056136, 0x0803DA04), (0x0805614C, 0x0803DA04),
        (0x0805615E, 0x0803D9B0), (0x0805616C, 0x080406C4),
        (0x08056176, 0x0807F5B0), (0x0805617A, 0x080B1590),
        (0x08056186, 0x0805AFA8), (0x08056190, 0x0805BD18),
        (0x0805619C, 0x0805BD18), (0x080561B4, 0x0805AFA8),
        (0x080561C0, 0x0805B88C), (0x080561D8, 0x0805AFEC),
        (0x080561E4, 0x0805B88C),
    ),
    0x080561F0: (
        (0x08056202, 0x08052934), (0x0805620C, 0x080399C4),
        (0x08056218, 0x080D0D20), (0x08056222, 0x080387B8),
        (0x08056230, 0x0806AF04), (0x080562A0, 0x08001274),
        (0x080562A6, 0x0807F658), (0x080562AA, 0x08038798),
        (0x080562B0, 0x0807F658), (0x080562C4, 0x08052B3C),
        (0x080562C8, 0x08052920),
    ),
    0x080562D4: (
        (0x080562E8, 0x0805B044), (0x080562F2, 0x0805C194),
        (0x080562FC, 0x08055EE4), (0x08056306, 0x08055E4C),
        (0x08056316, 0x0803D03C), (0x08056324, 0x080561F0),
        (0x08056332, 0x080560A0),
    ),
    0x08056340: (
        (0x0805634E, 0x0807F5B0), (0x08056358, 0x080B0108),
        (0x0805637A, 0x080562D4),
    ),
}

GBA_BATTLE_LIGHTNING_DIRECT_CALLERS = {
    0x08055CBC: (0x08024F2A, 0x08056DF0),
    0x08055D24: (0x08055E82, 0x08055EB4),
    0x08055E4C: (0x08056306,),
    0x08055EE4: (0x080562FC,),
    0x08055F88: (0x0805610C,),
    0x080560A0: (0x08056332,),
    0x080561F0: (0x08056324,),
    0x080562D4: (0x080279BC, 0x0805637A),
    0x08056340: (),
}

GBA_BATTLE_PRIMARY_HANDLER_BL_CALLS = {
    0x08056E5C: (
        (0x08056E6C, 0x08056C84), (0x08056E80, 0x0807F5B0),
        (0x08056E84, 0x080B1590), (0x08056EA2, 0x0805A738),
        (0x08056EB2, 0x0805A75C), (0x08056EC0, 0x080363A8),
        (0x08056EE8, 0x080BF360), (0x08056EF6, 0x080BC254),
        (0x08056FA8, 0x080CBB34),
    ),
    0x08058EE8: (
        (0x08058EFC, 0x0805C558), (0x08058F08, 0x08057008),
        (0x08058F1E, 0x0805815C), (0x08058F28, 0x08058E28),
    ),
    0x0805A528: (
        (0x0805A538, 0x0805A3B8), (0x0805A54C, 0x0807F5B0),
        (0x0805A550, 0x080B1590), (0x0805A56E, 0x0805A738),
        (0x0805A57E, 0x0805A75C), (0x0805A58C, 0x080363A8),
        (0x0805A5B4, 0x080BF360), (0x0805A5C2, 0x080BC254),
        (0x0805A674, 0x080CBB34),
    ),
    0x080311A4: (
        (0x080311B2, 0x0805B670), (0x080311C6, 0x0805BF44),
        (0x080311DA, 0x0805AEE8), (0x080311EE, 0x0805AF48),
        (0x0803122A, 0x08071468), (0x0803123C, 0x0803116C),
        (0x0803124A, 0x0805B044), (0x08031254, 0x0805C194),
    ),
    0x08031CA8: (
        (0x08031CC6, 0x08031268), (0x08031CDA, 0x08008034),
        (0x08031CE4, 0x0807F5B0), (0x08031CF6, 0x0805B88C),
        (0x08031CFA, 0x080B1590), (0x08031D0E, 0x08008F4C),
        (0x08031D22, 0x08007144), (0x08031D32, 0x08007B58),
        (0x08031D3E, 0x08007D24), (0x08031D4A, 0x0805B88C),
        (0x08031D58, 0x0805B044), (0x08031D62, 0x0805C194),
        (0x08031D74, 0x08031B1C),
    ),
    0x08032238: (
        (0x08032244, 0x0805BD18), (0x08032252, 0x080321F8),
        (0x08032262, 0x080BCC28), (0x08032278, 0x08032218),
        (0x08032294, 0x0803DF98), (0x080322B0, 0x0805BD18),
        (0x080322C6, 0x08032218), (0x080322E2, 0x08032064),
        (0x080322F4, 0x08032218), (0x08032304, 0x08031D80),
        (0x0803231A, 0x08032218),
    ),
    0x080323C4: (
        (0x080323CE, 0x0807F5B0), (0x080323D8, 0x0805BE20),
        (0x080323EA, 0x0805C5DC), (0x080323FC, 0x080B0108),
        (0x08032422, 0x080B60D0), (0x0803242E, 0x0805BF44),
        (0x0803244A, 0x080B6118), (0x08032460, 0x0807F6A8),
        (0x08032470, 0x080B60F8), (0x08032484, 0x08071468),
        (0x08032494, 0x08071500), (0x080324A4, 0x0803EF30),
        (0x080324BC, 0x0805B88C), (0x080324C2, 0x0803EEA8),
        (0x080324CE, 0x0807F5B0), (0x080324DA, 0x080B1540),
        (0x080324E4, 0x0805A738), (0x080324F2, 0x0805A75C),
        (0x08032502, 0x0802D350), (0x0803250A, 0x080BF204),
        (0x08032518, 0x0803EEA8), (0x08032526, 0x08037330),
        (0x08032548, 0x0805B88C), (0x08032550, 0x0807F5B0),
        (0x08032554, 0x080B15D0), (0x08032562, 0x0805B044),
        (0x0803256C, 0x0805C194),
    ),
    0x08032A94: (
        (0x08032AA0, 0x0805BD18), (0x08032AAE, 0x08032A08),
        (0x08032ABE, 0x080BCC28), (0x08032AD0, 0x08032A34),
        (0x08032AEC, 0x0803DF98), (0x08032B06, 0x080328EC),
        (0x08032B18, 0x08032A34), (0x08032B26, 0x08032A54),
    ),
    0x0804B338: (
        (0x0804B344, 0x080D0888), (0x0804B35A, 0x080BCC28),
        (0x0804B370, 0x0803DF98), (0x0804B388, 0x0804B2FC),
        (0x0804B3AE, 0x080473E8),
    ),
    0x0804B5FC: ((0x0804B600, 0x0804B554),),
    0x0804B614: (
        (0x0804B620, 0x0803FF80), (0x0804B62C, 0x0803CCD8),
        (0x0804B6A0, 0x080BC7CC), (0x0804B6A4, 0x0803CCEC),
        (0x0804B6B0, 0x0803FE74), (0x0804B6C0, 0x0803E4C4),
        (0x0804B6CC, 0x0803CE78), (0x0804B6DC, 0x080BC7CC),
        (0x0804B6E0, 0x0803CE88), (0x0804B6EC, 0x0803CD00),
        (0x0804B75C, 0x080BC7CC), (0x0804B760, 0x0803CD14),
    ),
    0x0804BAC4: (
        (0x0804BAD0, 0x08040AC0), (0x0804BADE, 0x08040834),
        (0x0804BAFC, 0x0807F5B0), (0x0804BB00, 0x080B1590),
        (0x0804BB12, 0x0803FE9C), (0x0804BB20, 0x0803DD7C),
        (0x0804BB30, 0x0807F5B0), (0x0804BB34, 0x080B1590),
        (0x0804BB4C, 0x0800A9E4), (0x0804BB78, 0x08007AB4),
        (0x0804BBB2, 0x0807F5B0), (0x0804BBB6, 0x080B1590),
        (0x0804BBDA, 0x0804B7F4),
    ),
}

GBA_BATTLE_PRIMARY_HANDLER_DIRECT_CALLERS = {
    0x08056E5C: (),
    0x08058EE8: (),
    0x0805A528: (),
    0x080311A4: (0x08022EA4,),
    0x08032238: (),
    0x080323C4: (0x080224A8, 0x080225B0, 0x08027B52),
    0x08032A94: (),
    0x0804B338: (0x0804C052,),
    0x0804B5FC: (0x0804C058,),
    0x0804B614: (0x0804C06A,),
    0x0804BAC4: (0x0804C070,),
}

GBA_BATTLE_PRIMARY_NESTED_TABLES = (
    (0x081E4A14, bytes.fromhex("0b000c000d000e000f001000110012001300"), "8d79be08cb64bda6673fd0118cc4bd9624a7c2f6757010490f949c5b493fef08"),
    (0x081E4A28, bytes.fromhex("85500508494a0508c1380508f95405082d58050871310508315c050841630508e56b0508"), "27cf60aacb7a915e3695841a548f57060befa2dd29a85ebb02849ae49910d522"),
    (0x081E4B48, bytes.fromhex("1b001c001d00"), "2050575d9ab8c334f9f1518ba4c4d5aeac7e0d80e7fa1b95ff78e763b87a31b6"),
    (0x081E4B50, bytes.fromhex("55960508659c050845a20508"), "93360f26f8a97f71a38b72bbdfb7cb7bb09e312c52b4fb31ce806ef8fb0300a8"),
)

GBA_BATTLE_PRIMARY_NESTED_THUNK = (
    0x080CBB34,
    bytes.fromhex("0847c046"),
    "c432c565f57e9ec434710edef8c1a20a1acfdfc7e21427a044287ee24db02408",
)

GBA_BATTLE_PLAYER_PRIMARY_COMMAND_TABLES = (
    (
        0x081E373E,
        bytes.fromhex("00000100020003000400050006000700080009000a00"),
        "88a381d1dbffb097497f610d58fd3d8b22c4cf4ff5357d9194e1f3e7accf2597",
    ),
    (
        0x081E3754,
        bytes.fromhex(
            "5d6e0508e98e050829a50508a511030839220308c5230308"
            "952a030839b30408fdb5040815b60408c5ba0408"
        ),
        "64598203401791b307c84c68955bd9771ff06642241a33b8f24c70b230e0a219",
    ),
)

GBA_BATTLE_PLAYER_ENTRY_REASON_TABLES = (
    (0x081E4790, bytes.fromhex("501f541f"), "78d50a486893f674daf7f1557fc7a0ebee257dd3912842226839006abdd94e07"),
    (0x081E4794, bytes.fromhex("441f451f"), "01594e2036e985c9436ac7d5faf2e4e8df69a78ec222374abb7322e42a4156b1"),
)

GBA_BATTLE_TURN_TABLE_ROM_SHA256 = (
    0x081E47D4,
    bytes((0, 1, 2, 3, 4, 5, 3, 4, 5, 0, 1, 2)),
    "2654391eaef7d7430cadface4c28bf0dc18a6bff9c34456b3f55750f5d426c8a",
)


CAPABILITY_FLAGS = (
    (1 << 16) | (1 << 18) | (1 << 19) | (1 << 20) |
    (1 << 21) | (1 << 22) | (1 << 24) | (1 << 25) | (1 << 26)
)


def _thumb_bl_target(rom: bytes, call_site: int) -> int | None:
    offset = int(call_site) - GBA_ROM_BASE
    if offset < 0 or offset + 4 > len(rom):
        return None
    hi = int.from_bytes(rom[offset:offset + 2], 'little')
    lo = int.from_bytes(rom[offset + 2:offset + 4], 'little')
    if hi & 0xF800 != 0xF000 or lo & 0xF800 != 0xF800:
        return None
    displacement = ((hi & 0x07FF) << 12) | ((lo & 0x07FF) << 1)
    if displacement & (1 << 22):
        displacement -= 1 << 23
    return (int(call_site) + 4 + displacement) & 0xFFFFFFFF


def _thumb_bl_calls_in_range(rom: bytes, start_addr: int, end_addr: int) -> tuple[tuple[int, int], ...]:
    calls: list[tuple[int, int]] = []
    for call_site in range(int(start_addr), int(end_addr) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target is not None:
            calls.append((int(call_site), int(target)))
    return tuple(calls)


def audit_battle_com_rom_function_anchors() -> None:
    if not GBA_ROM_PATH.is_file():
        raise AssertionError(f"ROM fixture missing: {GBA_ROM_PATH}")
    rom = GBA_ROM_PATH.read_bytes()
    for name, (addr, expected_sha) in GBA_BATTLE_COM_ROM_ANCHOR_SHA256.items():
        code_addr = int(addr) & ~1
        off = code_addr - GBA_ROM_BASE
        blob = rom[off:off + GBA_ROM_ANCHOR_SIZE]
        if len(blob) != GBA_ROM_ANCHOR_SIZE:
            raise AssertionError(f"{name}: truncated ROM anchor at 0x{code_addr:08X}")
        actual = hashlib.sha256(blob).hexdigest()
        if actual != expected_sha:
            raise AssertionError(f"{name}: ROM anchor mismatch {actual} != {expected_sha}")
    body_ranges = {
        **GBA_BATTLE_SETTLEMENT_ROM_BODY_SHA256,
        **GBA_BATTLE_MODE_DISPATCH_ROM_BODY_SHA256,
        **GBA_BATTLE_RESULT_ROM_BODY_SHA256,
        **GBA_BATTLE_INIT_ACTIVE_ROM_BODY_SHA256,
        **GBA_BATTLE_INIT_WORK_ROM_BODY_SHA256,
        **GBA_BATTLE_EARLY_GATE_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_ENTRY_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_SELECTED_STEP_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_TARGET_ROM_BODY_SHA256,
        **GBA_BATTLE_ENEMY_HANDLER_ROM_BODY_SHA256,
        **GBA_BATTLE_PRIMARY_HANDLER_ROM_BODY_SHA256,
        **GBA_BATTLE_LIGHTNING_ROM_BODY_SHA256,
        **GBA_BATTLE_CEASEFIRE_NEGOTIATION_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_MOVE_ROM_BODY_SHA256,
        **GBA_BATTLE_PLAYER_APPLY_ROM_BODY_SHA256,
        **GBA_BATTLE_IMMEDIATE_RETREAT_ROM_BODY_SHA256,
        **GBA_BATTLE_GROUP_EXIT_ROM_BODY_SHA256,
    }
    for name, (start_addr, end_addr, expected_sha) in body_ranges.items():
        start = (int(start_addr) & ~1) - GBA_ROM_BASE
        end = (int(end_addr) & ~1) - GBA_ROM_BASE
        blob = rom[start:end]
        if len(blob) != end - start:
            raise AssertionError(f"{name}: truncated ROM body at 0x{int(start_addr):08X}")
        actual = hashlib.sha256(blob).hexdigest()
        if actual != expected_sha:
            raise AssertionError(f"{name}: ROM body mismatch {actual} != {expected_sha}")
    restore_calls = _thumb_bl_calls_in_range(rom, 0x080414EC, 0x0804151C)
    if restore_calls != GBA_BATTLE_CURRENT_CITY_WORK_RESTORE_080414EC_BL_CALLS:
        raise AssertionError(
            f"0x080414EC saved-city-work restore BL order mismatch: "
            f"{restore_calls} != {GBA_BATTLE_CURRENT_CITY_WORK_RESTORE_080414EC_BL_CALLS}"
        )
    flags56_calls = _thumb_bl_calls_in_range(rom, 0x080AA514, 0x080AA558)
    if flags56_calls != GBA_BATTLE_CITY_FLAGS56_080AA514_BL_CALLS:
        raise AssertionError(
            f"0x080AA514 city +0x56 mask-test BL order mismatch: "
            f"{flags56_calls} != {GBA_BATTLE_CITY_FLAGS56_080AA514_BL_CALLS}"
        )
    blocked_calls = _thumb_bl_calls_in_range(rom, 0x080AA790, 0x080AA7C8)
    if blocked_calls != GBA_BATTLE_CITY_BLOCKED_080AA790_BL_CALLS:
        raise AssertionError(
            f"0x080AA790 blocked-city test BL order mismatch: "
            f"{blocked_calls} != {GBA_BATTLE_CITY_BLOCKED_080AA790_BL_CALLS}"
        )
    parent_calls = _thumb_bl_calls_in_range(rom, 0x080476C0, 0x08047770)
    if parent_calls != GBA_BATTLE_CURRENT_WORK_PARENT_080476C0_BL_CALLS:
        raise AssertionError(
            f"0x080476C0 current-work parent BL order mismatch: "
            f"{parent_calls} != {GBA_BATTLE_CURRENT_WORK_PARENT_080476C0_BL_CALLS}"
        )
    restore_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x080414EC
    )
    if restore_callers != GBA_BATTLE_CURRENT_CITY_WORK_RESTORE_080414EC_DIRECT_CALLERS:
        raise AssertionError(
            f"0x080414EC direct BL callers mismatch: {restore_callers} != "
            f"{GBA_BATTLE_CURRENT_CITY_WORK_RESTORE_080414EC_DIRECT_CALLERS}"
        )
    if int.from_bytes(rom[0x041514:0x041518], "little") != 0x0201A9A4:
        raise AssertionError("0x080414EC saved-city-work source literal changed")
    if int.from_bytes(rom[0x041518:0x04151C], "little") != 0x0200F3EC:
        raise AssertionError("0x080414EC current-city-work destination literal changed")
    if rom[0x04150C:0x041514] != bytes.fromhex("01b080bc01bc0047"):
        raise AssertionError("0x080414EC saved-LR/no-value epilogue changed")
    if (
        _thumb_bl_target(rom, 0x0804AA9A) != 0x080AA790
        or _thumb_bl_target(rom, 0x0804AB58) != 0x080414EC
        or _thumb_bl_target(rom, 0x0804AB5C) != 0x080476C0
    ):
        raise AssertionError("0x0804AA38 blocked-city gate/restore/parent bridge changed")
    deploy_xy_calls = _thumb_bl_calls_in_range(rom, 0x08047770, 0x08047878)
    if deploy_xy_calls != GBA_BATTLE_DEPLOY_XY_08047770_BL_CALLS:
        raise AssertionError(
            f"0x08047770 deploy XY/apply BL order mismatch: "
            f"{deploy_xy_calls} != {GBA_BATTLE_DEPLOY_XY_08047770_BL_CALLS}"
        )
    linked_root_setter_calls = _thumb_bl_calls_in_range(rom, 0x0805BDD0, 0x0805BE20)
    if linked_root_setter_calls != GBA_BATTLE_LINKED_ROOT_ACTIVE_SETTER_0805BDD0_BL_CALLS:
        raise AssertionError(
            f"0x0805BDD0 linked-root setter BL order mismatch: "
            f"{linked_root_setter_calls} != {GBA_BATTLE_LINKED_ROOT_ACTIVE_SETTER_0805BDD0_BL_CALLS}"
        )
    linked_root_setter_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x0805BDD0
    )
    if linked_root_setter_callers != GBA_BATTLE_LINKED_ROOT_ACTIVE_SETTER_0805BDD0_DIRECT_CALLERS:
        raise AssertionError(
            f"0x0805BDD0 direct callers mismatch: {linked_root_setter_callers} != "
            f"{GBA_BATTLE_LINKED_ROOT_ACTIVE_SETTER_0805BDD0_DIRECT_CALLERS}"
        )
    enemy_handler_ends = {
        0x0802975C: 0x08029784,
        0x08029BD4: 0x08029F04,
        0x0802A538: 0x0802A60C,
        0x0802A8F0: 0x0802A9F8,
        0x0802B3B8: 0x0802B464,
        0x0802B620: 0x0802B720,
    }
    for start_addr, expected_calls in GBA_BATTLE_ENEMY_HANDLER_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(rom, start_addr, enemy_handler_ends[start_addr])
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} enemy-handler BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    enemy_direct_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_ENEMY_HANDLER_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in enemy_direct_callers:
            enemy_direct_callers[int(target)].append(int(call_site))
    for target, expected_callers in GBA_BATTLE_ENEMY_HANDLER_DIRECT_CALLERS.items():
        actual_callers = tuple(enemy_direct_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} enemy-handler direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    primary_handler_ends = {
        int(start): int(end)
        for start, end, _sha in GBA_BATTLE_PRIMARY_HANDLER_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_PRIMARY_HANDLER_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            int(start_addr),
            int(primary_handler_ends[int(start_addr)]),
        )
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} primary-handler BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    primary_direct_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_PRIMARY_HANDLER_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in primary_direct_callers:
            primary_direct_callers[int(target)].append(int(call_site))
    for target, expected_callers in GBA_BATTLE_PRIMARY_HANDLER_DIRECT_CALLERS.items():
        actual_callers = tuple(primary_direct_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} primary-handler direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    lightning_ends = {
        int(start): int(end)
        for start, end, _sha in GBA_BATTLE_LIGHTNING_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_LIGHTNING_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            int(start_addr),
            int(lightning_ends[int(start_addr)]),
        )
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} lightning BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    lightning_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_LIGHTNING_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in lightning_callers:
            lightning_callers[int(target)].append(int(call_site))
    for target, expected_callers in GBA_BATTLE_LIGHTNING_DIRECT_CALLERS.items():
        actual_callers = tuple(lightning_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} lightning direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    negotiation_ends = {
        int(start): int(end)
        for start, end, _sha in GBA_BATTLE_CEASEFIRE_NEGOTIATION_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_CEASEFIRE_NEGOTIATION_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            int(start_addr),
            int(negotiation_ends[int(start_addr)]),
        )
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} ceasefire-negotiation BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    negotiation_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_CEASEFIRE_NEGOTIATION_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in negotiation_callers:
            negotiation_callers[int(target)].append(int(call_site))
    for target, expected_callers in GBA_BATTLE_CEASEFIRE_NEGOTIATION_DIRECT_CALLERS.items():
        actual_callers = tuple(negotiation_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} ceasefire-negotiation direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    taiki_call_ranges = (
        (0x0804C990, 0x0804CA38, GBA_BATTLE_TAIKI_0804C990_BL_CALLS),
        (0x0804CA38, 0x0804CA7C, GBA_BATTLE_TAIKI_0804CA38_BL_CALLS),
        (0x0804CA7C, 0x0804CB40, GBA_BATTLE_TAIKI_0804CA7C_BL_CALLS),
        (0x0804CB40, 0x0804CBD4, GBA_BATTLE_TAIKI_0804CB40_BL_CALLS),
        (0x0805B23C, 0x0805B298, GBA_BATTLE_TAIKI_0805B23C_BL_CALLS),
    )
    for start_addr, end_addr, expected_calls in taiki_call_ranges:
        actual_calls = _thumb_bl_calls_in_range(rom, start_addr, end_addr)
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} BL call order mismatch: {actual_calls} != {expected_calls}"
            )
    result_call_ranges = (
        (0x0804AE20, 0x0804AF68, GBA_BATTLE_RESULT_0804AE20_BL_CALLS),
        (0x0804ADB4, 0x0804ADD8, GBA_BATTLE_RESULT_0804ADB4_BL_CALLS),
        (0x0804ADD8, 0x0804AE20, GBA_BATTLE_RESULT_0804ADD8_BL_CALLS),
        (0x08040834, 0x080408F4, GBA_BATTLE_RESULT_08040834_BL_CALLS),
        (0x0804A93A, 0x0804A958, GBA_BATTLE_RESULT_0804A93A_BL_CALLS),
    )
    for start_addr, end_addr, expected_calls in result_call_ranges:
        actual_calls = _thumb_bl_calls_in_range(rom, start_addr, end_addr)
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} result BL call order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    move_call_ranges = (
        (0x0803090C, 0x08030F44, GBA_BATTLE_PLAYER_MOVE_0803090C_BL_CALLS),
        (0x08027B3C, 0x08027B68, GBA_BATTLE_COM_WAIT_08027B3C_BL_CALLS),
    )
    for start_addr, end_addr, expected_calls in move_call_ranges:
        actual_calls = _thumb_bl_calls_in_range(rom, start_addr, end_addr)
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} move/wait BL call order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    apply_call_ranges = (
        (0x0802F7B4, 0x0802F9A4, GBA_BATTLE_LOCAL_TARGET_0802F7B4_BL_CALLS),
        (0x0802BF6C, 0x0802BFC4, GBA_BATTLE_GATE_WRAPPER_0802BF6C_BL_CALLS),
        (0x0802BDB4, 0x0802BF6C, GBA_BATTLE_GATE_PREDICATE_0802BDB4_BL_CALLS),
        (0x0802BB14, 0x0802BDB4, GBA_BATTLE_GATE_APPLY_0802BB14_BL_CALLS),
        (0x0805AFA8, 0x0805AFEC, GBA_BATTLE_RUNTIME_B15_SUB_0805AFA8_BL_CALLS),
        (0x0805AFEC, 0x0805B044, GBA_BATTLE_RUNTIME_B15_ADD_0805AFEC_BL_CALLS),
    )
    for start_addr, end_addr, expected_calls in apply_call_ranges:
        actual_calls = _thumb_bl_calls_in_range(rom, start_addr, end_addr)
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} player-apply BL call order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    for target, expected_callers in GBA_BATTLE_PLAYER_APPLY_DIRECT_CALLERS.items():
        actual_callers = tuple(
            call_site
            for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
            if _thumb_bl_target(rom, call_site) == target
        )
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} player-apply direct BL callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    immediate_retreat_ends = {
        0x08057008: 0x08057130,
        0x0805ECA4: 0x0805ED5C,
    }
    for start_addr, expected_calls in GBA_BATTLE_IMMEDIATE_RETREAT_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            int(start_addr),
            int(immediate_retreat_ends[int(start_addr)]),
        )
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} immediate-retreat BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    for target, expected_callers in GBA_BATTLE_IMMEDIATE_RETREAT_DIRECT_CALLERS.items():
        actual_callers = tuple(
            call_site
            for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
            if _thumb_bl_target(rom, call_site) == target
        )
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} immediate-retreat direct BL callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for epilogue_addr, expected_bytes in GBA_BATTLE_IMMEDIATE_RETREAT_SAVED_LR_EPILOGUES:
        offset = int(epilogue_addr) - GBA_ROM_BASE
        actual = rom[offset:offset + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(
                f"0x{epilogue_addr:08X} immediate-retreat saved-LR epilogue mismatch: "
                f"{actual.hex()} != {expected_bytes.hex()}"
            )
    group_exit_ends = {
        int(start): int(end)
        for start, end, _sha in GBA_BATTLE_GROUP_EXIT_ROM_BODY_SHA256.values()
    }
    for start_addr, expected_calls in GBA_BATTLE_GROUP_EXIT_BL_CALLS.items():
        actual_calls = _thumb_bl_calls_in_range(
            rom,
            int(start_addr),
            int(group_exit_ends[int(start_addr)]),
        )
        if actual_calls != expected_calls:
            raise AssertionError(
                f"0x{start_addr:08X} group-exit BL order mismatch: "
                f"{actual_calls} != {expected_calls}"
            )
    for target, expected_callers in GBA_BATTLE_GROUP_EXIT_DIRECT_CALLERS.items():
        actual_callers = tuple(
            call_site
            for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
            if _thumb_bl_target(rom, call_site) == target
        )
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} group-exit direct BL callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    normal_retreat_literals = {
        0x08058490: 0x0200F450,
        0x08058590: 0x081E4A7C,
        0x08058594: 0x081E1A78,
        0x08058598: 0x0201059C,
        0x080589CC: 0x0200F450,
        0x080589D0: 0x020106A8,
        0x080589D4: 0x080E2110,
        0x080589D8: 0x081E1AB8,
        0x08058A78: 0x02010A10,
        0x08058AD8: 0x020106A8,
        0x08058ADC: 0x02010A10,
        0x08058AE0: 0x0201059C,
        0x08058AE4: 0x0000FFFF,
        0x08058B24: 0x020106A8,
        0x08058350: 0x081E4A74,
        0x08058354: 0x0000FFFF,
        0x080583B4: 0x081E4A6C,
        0x080583B8: 0x081E1A94,
        0x08058DC4: 0x081E4A8C,
        0x08058DC8: 0x0000FFFF,
        0x08058E60: 0x0200FA3C,
        0x08058E70: 0x0200FA3C,
        0x08058E84: 0x0200FA3C,
    }
    for literal_addr, expected_value in normal_retreat_literals.items():
        offset = int(literal_addr) - GBA_ROM_BASE
        actual_value = int.from_bytes(rom[offset:offset + 4], "little")
        if actual_value != int(expected_value):
            raise AssertionError(
                f"0x{literal_addr:08X} normal-retreat literal mismatch: "
                f"0x{actual_value:08X} != 0x{int(expected_value):08X}"
            )

    init_work_callers: dict[int, list[int]] = {
        target: [] for target in GBA_BATTLE_INIT_WORK_DIRECT_CALLERS
    }
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in init_work_callers:
            init_work_callers[int(target)].append(int(call_site))
    for target, expected_callers in GBA_BATTLE_INIT_WORK_DIRECT_CALLERS.items():
        actual_callers = tuple(init_work_callers[target])
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} init-work direct callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    for epilogue_addr, expected_bytes in GBA_BATTLE_GROUP_EXIT_SAVED_LR_EPILOGUES:
        offset = int(epilogue_addr) - GBA_ROM_BASE
        actual = rom[offset:offset + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(
                f"0x{epilogue_addr:08X} group-exit saved-LR epilogue mismatch: "
                f"{actual.hex()} != {expected_bytes.hex()}"
            )
    move_wait_targets = {
        0x0803090C: GBA_BATTLE_PLAYER_MOVE_0803090C_DIRECT_CALLERS,
        0x08027B3C: GBA_BATTLE_COM_WAIT_08027B3C_DIRECT_CALLERS,
    }
    for target, expected_callers in move_wait_targets.items():
        actual_callers = tuple(
            call_site
            for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
            if _thumb_bl_target(rom, call_site) == target
        )
        if actual_callers != expected_callers:
            raise AssertionError(
                f"0x{target:08X} direct BL callers mismatch: "
                f"{actual_callers} != {expected_callers}"
            )
    result_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x0804AE20
    )
    if result_callers != GBA_BATTLE_RESULT_0804AE20_DIRECT_CALLERS:
        raise AssertionError(
            f"0x0804AE20 direct BL callers mismatch: {result_callers} != "
            f"{GBA_BATTLE_RESULT_0804AE20_DIRECT_CALLERS}"
        )
    gate_table_addr, expected_gate_table, expected_gate_table_sha = GBA_BATTLE_GATE_CAP_TABLE_ROM
    gate_table_start = int(gate_table_addr) - GBA_ROM_BASE
    actual_gate_table = rom[gate_table_start:gate_table_start + len(expected_gate_table)]
    if actual_gate_table != expected_gate_table:
        raise AssertionError(
            f"0x{gate_table_addr:08X} gate-cap table mismatch: "
            f"{actual_gate_table.hex()} != {expected_gate_table.hex()}"
        )
    if hashlib.sha256(actual_gate_table).hexdigest() != expected_gate_table_sha:
        raise AssertionError(f"0x{gate_table_addr:08X} gate-cap table hash mismatch")
    if actual_gate_table != commands_module.GBA_BATTLE_GATE_CAP_TABLE:
        raise AssertionError("Python gate-cap table diverges from 0x081E3938")
    taiki_targets = {0x0804C990, 0x0804CA38, 0x0804CA7C, 0x0804CB40, 0x0805B23C}
    taiki_callers: dict[int, list[int]] = {target: [] for target in taiki_targets}
    for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2):
        target = _thumb_bl_target(rom, call_site)
        if target in taiki_callers:
            taiki_callers[int(target)].append(int(call_site))
    expected_callers = {
        0x0804C990: (0x0804CE28,),
        0x0804CA38: (0x0804CB30,),
        0x0804CA7C: (0x0804CBB4,),
        0x0804CB40: (0x0804CE2C,),
        0x0805B23C: (0x08033F0E, 0x0804CA14),
    }
    for target, expected in expected_callers.items():
        actual = tuple(taiki_callers[target])
        if actual != expected:
            raise AssertionError(f"0x{target:08X} direct BL callers mismatch: {actual} != {expected}")
    saved_lr_epilogue = bytes.fromhex("02b080bc01bc0047")
    for epilogue_addr in (0x0804CA30, 0x0804CBCC):
        offset = epilogue_addr - GBA_ROM_BASE
        actual = rom[offset:offset + len(saved_lr_epilogue)]
        if actual != saved_lr_epilogue:
            raise AssertionError(
                f"0x{epilogue_addr:08X} saved-LR-in-r0 epilogue mismatch: {actual.hex()}"
            )
    table_addr, expected_table, expected_table_sha = GBA_BATTLE_TURN_TABLE_ROM_SHA256
    table_start = int(table_addr) - GBA_ROM_BASE
    actual_table = rom[table_start:table_start + len(expected_table)]
    if actual_table != expected_table:
        raise AssertionError(f"0x{table_addr:08X}: turn table bytes mismatch {tuple(actual_table)} != {tuple(expected_table)}")
    actual_table_sha = hashlib.sha256(actual_table).hexdigest()
    if actual_table_sha != expected_table_sha:
        raise AssertionError(f"0x{table_addr:08X}: turn table hash mismatch {actual_table_sha} != {expected_table_sha}")
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PLAYER_ENTRY_REASON_TABLES:
        table_start = int(table_addr) - GBA_ROM_BASE
        actual = rom[table_start:table_start + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(f"0x{table_addr:08X}: player-entry reason table mismatch {actual.hex()} != {expected_bytes.hex()}")
        actual_sha = hashlib.sha256(actual).hexdigest()
        if actual_sha != expected_sha:
            raise AssertionError(f"0x{table_addr:08X}: player-entry reason table hash mismatch {actual_sha} != {expected_sha}")
    primary_tables: list[bytes] = []
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PLAYER_PRIMARY_COMMAND_TABLES:
        table_start = int(table_addr) - GBA_ROM_BASE
        actual = rom[table_start:table_start + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(
                f"0x{table_addr:08X}: primary-command table mismatch "
                f"{actual.hex()} != {expected_bytes.hex()}"
            )
        actual_sha = hashlib.sha256(actual).hexdigest()
        if actual_sha != expected_sha:
            raise AssertionError(
                f"0x{table_addr:08X}: primary-command table hash mismatch "
                f"{actual_sha} != {expected_sha}"
            )
        primary_tables.append(actual)
    command_ids = tuple(
        int.from_bytes(primary_tables[0][offset:offset + 2], "little")
        for offset in range(0, len(primary_tables[0]), 2)
    )
    dispatch_ptrs = tuple(
        int.from_bytes(primary_tables[1][offset:offset + 4], "little")
        for offset in range(0, len(primary_tables[1]), 4)
    )
    if command_ids != tuple(battle_loop_module.GBA_BATTLE_PRIMARY_COMMAND_IDS):
        raise AssertionError(f"0x081E373E command ids mismatch: {command_ids}")
    if dispatch_ptrs != tuple(battle_loop_module.GBA_BATTLE_PRIMARY_COMMAND_DISPATCH):
        raise AssertionError(f"0x081E3754 dispatch pointers mismatch: {dispatch_ptrs}")
    nested_tables: list[bytes] = []
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PRIMARY_NESTED_TABLES:
        table_start = int(table_addr) - GBA_ROM_BASE
        actual = rom[table_start:table_start + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(
                f"0x{table_addr:08X}: primary nested table mismatch "
                f"{actual.hex()} != {expected_bytes.hex()}"
            )
        if hashlib.sha256(actual).hexdigest() != expected_sha:
            raise AssertionError(f"0x{table_addr:08X}: primary nested table hash mismatch")
        nested_tables.append(actual)
    strategy_ids = tuple(
        int.from_bytes(nested_tables[0][offset:offset + 2], "little")
        for offset in range(0, len(nested_tables[0]), 2)
    )
    strategy_ptrs = tuple(
        int.from_bytes(nested_tables[1][offset:offset + 4], "little")
        for offset in range(0, len(nested_tables[1]), 4)
    )
    ceasefire_ids = tuple(
        int.from_bytes(nested_tables[2][offset:offset + 2], "little")
        for offset in range(0, len(nested_tables[2]), 2)
    )
    ceasefire_ptrs = tuple(
        int.from_bytes(nested_tables[3][offset:offset + 4], "little")
        for offset in range(0, len(nested_tables[3]), 4)
    )
    if strategy_ids != tuple(battle_loop_module.GBA_BATTLE_STRATAGEM_COMMAND_IDS):
        raise AssertionError(f"0x081E4A14 strategy ids mismatch: {strategy_ids}")
    if strategy_ptrs != tuple(battle_loop_module.GBA_BATTLE_STRATAGEM_DISPATCH):
        raise AssertionError(f"0x081E4A28 strategy pointers mismatch: {strategy_ptrs}")
    if ceasefire_ids != tuple(battle_loop_module.GBA_BATTLE_CEASEFIRE_COMMAND_IDS):
        raise AssertionError(f"0x081E4B48 ceasefire ids mismatch: {ceasefire_ids}")
    if ceasefire_ptrs != tuple(battle_loop_module.GBA_BATTLE_CEASEFIRE_DISPATCH):
        raise AssertionError(f"0x081E4B50 ceasefire pointers mismatch: {ceasefire_ptrs}")
    thunk_addr, expected_thunk, expected_thunk_sha = GBA_BATTLE_PRIMARY_NESTED_THUNK
    thunk_start = int(thunk_addr) - GBA_ROM_BASE
    actual_thunk = rom[thunk_start:thunk_start + len(expected_thunk)]
    if actual_thunk != expected_thunk:
        raise AssertionError(f"0x{thunk_addr:08X}: primary nested thunk mismatch")
    if hashlib.sha256(actual_thunk).hexdigest() != expected_thunk_sha:
        raise AssertionError(f"0x{thunk_addr:08X}: primary nested thunk hash mismatch")
    enemy_tables: list[bytes] = []
    for table_addr, expected_bytes, expected_sha in GBA_BATTLE_PLAYER_ENEMY_TARGET_TABLES:
        table_start = int(table_addr) - GBA_ROM_BASE
        actual = rom[table_start:table_start + len(expected_bytes)]
        if actual != expected_bytes:
            raise AssertionError(
                f"0x{table_addr:08X}: enemy-target table mismatch "
                f"{actual.hex()} != {expected_bytes.hex()}"
            )
        actual_sha = hashlib.sha256(actual).hexdigest()
        if actual_sha != expected_sha:
            raise AssertionError(
                f"0x{table_addr:08X}: enemy-target table hash mismatch "
                f"{actual_sha} != {expected_sha}"
            )
        enemy_tables.append(actual)
    enemy_command_ids = tuple(
        int.from_bytes(enemy_tables[0][offset:offset + 2], "little")
        for offset in range(0, len(enemy_tables[0]), 2)
    )
    enemy_dispatch_ptrs = tuple(
        int.from_bytes(enemy_tables[1][offset:offset + 4], "little")
        for offset in range(0, len(enemy_tables[1]), 4)
    )
    if enemy_command_ids != tuple(battle_loop_module.GBA_BATTLE_ENEMY_TARGET_COMMAND_IDS):
        raise AssertionError(f"0x081E361C command ids mismatch: {enemy_command_ids}")
    if enemy_dispatch_ptrs != tuple(battle_loop_module.GBA_BATTLE_ENEMY_TARGET_DISPATCH):
        raise AssertionError(f"0x081E362C dispatch pointers mismatch: {enemy_dispatch_ptrs}")
    thunk_addr, expected_thunk, expected_thunk_sha = GBA_BATTLE_PLAYER_ENEMY_TARGET_THUNK
    thunk_start = int(thunk_addr) - GBA_ROM_BASE
    actual_thunk = rom[thunk_start:thunk_start + len(expected_thunk)]
    if actual_thunk != expected_thunk:
        raise AssertionError(
            f"0x{thunk_addr:08X}: enemy-target thunk mismatch "
            f"{actual_thunk.hex()} != {expected_thunk.hex()}"
        )
    actual_thunk_sha = hashlib.sha256(actual_thunk).hexdigest()
    if actual_thunk_sha != expected_thunk_sha:
        raise AssertionError(
            f"0x{thunk_addr:08X}: enemy-target thunk hash mismatch "
            f"{actual_thunk_sha} != {expected_thunk_sha}"
        )
    actual_target_calls = _thumb_bl_calls_in_range(rom, 0x0804BD8C, 0x0804C00C)
    if actual_target_calls != GBA_BATTLE_PLAYER_TARGET_0804BD8C_BL_CALLS:
        raise AssertionError(
            f"0x0804BD8C BL call order mismatch: {actual_target_calls} != "
            f"{GBA_BATTLE_PLAYER_TARGET_0804BD8C_BL_CALLS}"
        )
    actual_occupied_target_calls = _thumb_bl_calls_in_range(rom, 0x0804BC54, 0x0804BD8C)
    if actual_occupied_target_calls != GBA_BATTLE_PLAYER_OCCUPIED_TARGET_0804BC54_BL_CALLS:
        raise AssertionError(
            f"0x0804BC54 BL call order mismatch: {actual_occupied_target_calls} != "
            f"{GBA_BATTLE_PLAYER_OCCUPIED_TARGET_0804BC54_BL_CALLS}"
        )
    actual_enemy_target_calls = _thumb_bl_calls_in_range(rom, 0x0802C85C, 0x0802C9E0)
    if actual_enemy_target_calls != GBA_BATTLE_PLAYER_ENEMY_TARGET_0802C85C_BL_CALLS:
        raise AssertionError(
            f"0x0802C85C BL call order mismatch: {actual_enemy_target_calls} != "
            f"{GBA_BATTLE_PLAYER_ENEMY_TARGET_0802C85C_BL_CALLS}"
        )
    actual_normal_attack_calls = _thumb_bl_calls_in_range(rom, 0x08028CF0, 0x08028DC8)
    if actual_normal_attack_calls != GBA_BATTLE_NORMAL_ATTACK_08028CF0_BL_CALLS:
        raise AssertionError(
            f"0x08028CF0 BL call order mismatch: {actual_normal_attack_calls} != "
            f"{GBA_BATTLE_NORMAL_ATTACK_08028CF0_BL_CALLS}"
        )
    normal_attack_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x08028CF0
    )
    if normal_attack_callers != GBA_BATTLE_NORMAL_ATTACK_DIRECT_CALLERS:
        raise AssertionError(
            f"0x08028CF0 direct BL callers mismatch: {normal_attack_callers}"
        )
    normal_handler_pointer = int.from_bytes(
        rom[0x081E362C - GBA_ROM_BASE:0x081E3630 - GBA_ROM_BASE],
        "little",
    )
    if normal_handler_pointer != 0x08028CF1:
        raise AssertionError(
            f"0x081E362C normal handler pointer mismatch: 0x{normal_handler_pointer:08X}"
        )
    enemy_target_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x0802C85C
    )
    if enemy_target_callers != (0x0804BCCC,):
        raise AssertionError(
            f"0x0802C85C direct BL callers mismatch: {enemy_target_callers}"
        )
    actual_primary_predispatch_calls = _thumb_bl_calls_in_range(rom, 0x08032B44, 0x08032C24)
    if actual_primary_predispatch_calls != GBA_BATTLE_PLAYER_PRIMARY_COMMAND_08032B44_BL_CALLS:
        raise AssertionError(
            f"0x08032B44 BL call order mismatch: {actual_primary_predispatch_calls} != "
            f"{GBA_BATTLE_PLAYER_PRIMARY_COMMAND_08032B44_BL_CALLS}"
        )
    actual_primary_dispatch_calls = _thumb_bl_calls_in_range(rom, 0x08032EF0, 0x08033038)
    if actual_primary_dispatch_calls != GBA_BATTLE_PLAYER_PRIMARY_COMMAND_08032EF0_BL_CALLS:
        raise AssertionError(
            f"0x08032EF0 BL call order mismatch: {actual_primary_dispatch_calls} != "
            f"{GBA_BATTLE_PLAYER_PRIMARY_COMMAND_08032EF0_BL_CALLS}"
        )
    primary_dispatch_callers = tuple(
        call_site
        for call_site in range(GBA_ROM_BASE, GBA_ROM_BASE + len(rom) - 2, 2)
        if _thumb_bl_target(rom, call_site) == 0x08032EF0
    )
    if primary_dispatch_callers != (0x0804BC7A,):
        raise AssertionError(
            f"0x08032EF0 direct BL callers mismatch: {primary_dispatch_callers}"
        )
    actual_dispatch_calls = _thumb_bl_calls_in_range(rom, 0x0804C00C, 0x0804C088)
    if actual_dispatch_calls != GBA_BATTLE_PLAYER_SELECTED_STEP_0804C00C_BL_CALLS:
        raise AssertionError(
            f"0x0804C00C BL call order mismatch: {actual_dispatch_calls} != "
            f"{GBA_BATTLE_PLAYER_SELECTED_STEP_0804C00C_BL_CALLS}"
        )
    actual_selected_step_calls = _thumb_bl_calls_in_range(rom, 0x0804C200, 0x0804C3FC)
    if actual_selected_step_calls != GBA_BATTLE_PLAYER_SELECTED_STEP_0804C200_BL_CALLS:
        raise AssertionError(
            f"0x0804C200 BL call order mismatch: {actual_selected_step_calls} != "
            f"{GBA_BATTLE_PLAYER_SELECTED_STEP_0804C200_BL_CALLS}"
        )


class BattleFixture:
    def __init__(self, state: Any, attackers: list[Any], defenders: list[Any]) -> None:
        self.state = state
        self.battle = state.battle
        self.attackers = attackers
        self.defenders = defenders

    @property
    def actor(self) -> Any:
        return self.attackers[0][0]

    @property
    def actor_unit(self) -> Any:
        return self.attackers[0][1]

    @property
    def target(self) -> Any:
        return self.defenders[0][0]

    @property
    def target_unit(self) -> Any:
        return self.defenders[0][1]


def _reset_rng() -> None:
    rng.set_seed32(0x13579BDF)


def _rng_seed_after_calls(seed: int, calls: int) -> int:
    value = int(seed) & 0xFFFFFFFF
    for _ in range(int(calls)):
        value = (1103515245 * value + 12345) & 0x7FFFFFFF
    return int(value)


class _SeqRng:
    def __init__(self, values: list[int] | tuple[int, ...]) -> None:
        self._values = tuple(int(v) for v in values)
        self._index = 0

    def rand(self, upper: int) -> int:
        if self._index >= len(self._values):
            raise AssertionError("deterministic RNG exhausted")
        value = self._values[self._index]
        self._index += 1
        if value < 0 or value >= int(upper):
            raise AssertionError(f"deterministic RNG value out of range: {value} >= {upper}")
        return value


def _new_fixture(
    attacker_count: int = 1,
    defender_count: int = 1,
    *,
    troops_100: int = 7,
    launch_unit_type: int | None = None,
    source_soldiers_100: int | None = None,
    target_defender_soldiers: int | None = None,
) -> BattleFixture:
    _reset_rng()
    set_language("chs")
    state = build_scenario(2)
    apply_language_to_state(state, "chs")

    force = state.get_force(1)
    source_city = state.get_city(22)
    target_city = state.get_city(23)
    if source_soldiers_100 is not None:
        commands_module._set_gba_city_payload_soldiers_100(
            source_city,
            max(int(source_soldiers_100), attacker_count * int(troops_100)),
        )
    if target_defender_soldiers is not None:
        for defender in state.get_city_officers(target_city.id):
            defender.unit_soldiers = max(0, int(target_defender_soldiers))
    officers = [
        officer for officer in state.get_city_officers(source_city.id)
        if officer.is_alive and not officer.is_captured
    ][:attacker_count]
    if len(officers) != attacker_count:
        raise AssertionError("not enough source officers for battle audit")

    rows = []
    for officer in officers:
        officer.unit_soldiers = max(int(getattr(officer, "unit_soldiers", 0)), int(troops_100) * 100)
        rows.append({
            "officer_ids": [int(officer.id)],
            "unit_type": int(launch_unit_type if launch_unit_type is not None else _gba_war_default_unit_type(officer, source_city)),
            "troops_100": int(troops_100),
        })
    launch = gba_war_launch_apply(
        state,
        force,
        source_city,
        target_city,
        [int(officer.id) for officer in officers],
        unit_rows=rows,
        carried_gold=0,
        carried_food=0,
        carried_catapults=1,
        carried_rams=1,
        reinforcement=False,
    )
    if not launch.get("battle_scene_ready"):
        raise AssertionError(f"battle launch failed: {launch}")

    battle = state.battle
    attacker_units = [
        unit for unit in battle.units
        if int(getattr(unit, "force_id", -1)) == int(battle.attacker_force_id)
    ][:attacker_count]
    defender_units = [
        unit for unit in battle.units
        if int(getattr(unit, "force_id", -1)) == int(battle.defender_force_id)
    ][:defender_count]
    if len(attacker_units) != attacker_count or len(defender_units) != defender_count:
        raise AssertionError("battle launch did not create the requested units")

    keep_ids = {int(unit.officer_id) for unit in attacker_units + defender_units}
    for unit in list(battle.units):
        officer = state.get_officer(int(getattr(unit, "officer_id", -1)))
        if int(getattr(unit, "officer_id", -1)) in keep_ids:
            continue
        _place_unit(state, officer, unit, -1, -1, troops=0, unit_type=0)
    battle.units = [
        unit for unit in list(battle.units)
        if int(getattr(unit, "officer_id", -1)) in keep_ids
    ]

    # The launch chain leaves freshly inserted 0x080BB178 roots at entry
    # +0x0A == 0.  Most focused command fixtures begin after the exact
    # 0x0804C818 readiness prefix, so advance only the kept, ready roots through
    # 0x080BB660 and rebuild the aggregate summary explicitly.
    for unit in list(battle.units):
        officer = state.get_officer(int(getattr(unit, "officer_id", -1)))
        if officer is None or int(getattr(officer, "battle_runtime_b16", 0)) == 0:
            continue
        battle_init_module.gba_battle_apply_init_entry_active_write(
            state,
            battle,
            int(officer.id),
            active=True,
        )
    battle_init_module.gba_battle_apply_init_active_summary_rebuild(state, battle)

    # The focused fixture removes otherwise materialized units.  Keep the
    # runtime-B +0x0C mode chains consistent with that explicit fixture cut;
    # production materialization keeps every row and does not use this rewrite.
    kept_by_mode: dict[int, list[Any]] = {}
    for unit in list(battle.units):
        officer = state.get_officer(int(getattr(unit, "officer_id", -1)))
        if officer is None or int(getattr(unit, "officer_id", -1)) not in keep_ids:
            if officer is not None:
                officer.battle_runtime_mode_next_officer_id = -1
            unit.mode_next_officer_id = -1
            continue
        mode = int(getattr(unit, "entry_battle_class", -1))
        kept_by_mode.setdefault(mode, []).append((officer, unit))
    for rows_in_mode in kept_by_mode.values():
        for index, (officer, unit) in enumerate(rows_in_mode):
            next_id = int(rows_in_mode[index + 1][0].id) if index + 1 < len(rows_in_mode) else -1
            officer.battle_runtime_mode_next_officer_id = next_id
            unit.mode_next_officer_id = next_id

    attackers = [(state.get_officer(int(unit.officer_id)), unit) for unit in attacker_units]
    defenders = [(state.get_officer(int(unit.officer_id)), unit) for unit in defender_units]
    for officer, unit in attackers + defenders:
        if officer is None:
            raise AssertionError("battle unit has no officer")

    _shape_basic_positions(state, attackers, defenders)
    # Launch provenance above keeps the native rand(5), rand(6), rand(3)
    # sequence in its trace/raw mirrors.  Focused command cases intentionally
    # start from their own deterministic RNG boundary.
    _reset_rng()
    return BattleFixture(state, attackers, defenders)


def _set_battle_result_work_bytes(
    fx: BattleFixture,
    *,
    winner: int = 0xFF,
    selector: int = 0xFF,
    ruler_bits: int = 0,
    mode_flag: int | None = None,
    gate_state: int | None = None,
) -> None:
    battle_raw = bytearray(bytes(fx.battle.gba_current_battle_work_raw))
    city_raw = bytearray(bytes(fx.battle.gba_current_city_work_raw))
    if len(battle_raw) != 0x1F8 or len(city_raw) != 0x64:
        raise AssertionError("battle-result fixture raw work is not materialized")
    battle_raw[5] = int(winner) & 0xFF
    battle_raw[6] = int(selector) & 0xFF
    battle_raw[8] = int(ruler_bits) & 0xFF
    if mode_flag is not None:
        city_raw[0x10] = int(mode_flag) & 0xFF
        fx.battle.terrain_mode_flag = int(mode_flag) & 0xFF
    if gate_state is not None:
        city_raw[0x11] = int(gate_state) & 0xFF
        fx.battle.gate_state_0200f3ec11 = int(gate_state) & 0xFF
    fx.battle.gba_current_battle_work_raw = bytes(battle_raw)
    fx.battle.gba_current_city_work_raw = bytes(city_raw)
    fx.battle.battle_result_winner_side_0200f450_5 = int(winner) & 0xFF
    fx.battle.battle_result_state_0200f450_6 = int(selector) & 0xFF
    fx.battle.battle_ruler_defeat_bits_0200f450_8 = int(ruler_bits) & 0xFF


def audit_battle_result_conversion_0804ae20() -> None:
    # Fresh launch reaches 0x0804AA38 -> 0x08047578 before the first result
    # check.  0x0804A894 is a later stage transition and must not be used as a
    # launch-time producer.
    fx = _new_fixture()
    battle_raw = bytes(fx.battle.gba_current_battle_work_raw)
    city_raw = bytes(fx.battle.gba_current_city_work_raw)
    city_id = int(fx.battle.current_battle_city_id)
    expected_gate = int(commands_module.GBA_BATTLE_GATE_CAP_TABLE[city_id])
    fresh = dict(getattr(fx.battle, "last_battle_scene_fresh_work_entry_0804aa38", {}) or {})
    current_fresh = dict(getattr(fx.battle, "last_battle_current_work_fresh_init_08047578", {}) or {})
    stage = dict(getattr(fx.battle, "last_battle_stage_transition_0804a894", {}) or {})
    if (
        len(battle_raw) != 0x1F8
        or len(city_raw) != 0x64
        or tuple(battle_raw[5:7]) != (0xFF, 0xFF)
        or int(city_raw[0x11]) != expected_gate
        or int(fresh.get("entry_addr", 0)) != 0x0804AA38
        or fresh.get("fresh_init_called") is not True
        or tuple(int(row[1]) for row in tuple(fresh.get("rng_calls", ()) or ())) != (5, 6, 3)
        or int(current_fresh.get("fresh_init_addr", 0)) != 0x08047578
        or int(current_fresh.get("only_direct_caller_addr", 0)) != 0x080476D8
        or stage
    ):
        raise AssertionError(
            f"fresh battle result/gate initialization mismatch: fresh={fresh} "
            f"current={current_fresh} later_stage={stage}"
        )

    def run_case(
        *,
        winner: int = 0xFF,
        selector: int = 0xFF,
        ruler_bits: int = 0,
        mode_flag: int = 0,
        gate_state: int = 1,
        attacker_alive: bool = True,
        defender_alive: bool = True,
    ) -> tuple[BattleFixture, dict[str, Any], bytes, bytes]:
        case_fx = _new_fixture()
        if not attacker_alive:
            _place_unit(case_fx.state, case_fx.actor, case_fx.actor_unit, -1, -1, troops=0, unit_type=0)
        if not defender_alive:
            _place_unit(case_fx.state, case_fx.target, case_fx.target_unit, -1, -1, troops=0, unit_type=0)
        _set_battle_result_work_bytes(
            case_fx,
            winner=winner,
            selector=selector,
            ruler_bits=ruler_bits,
            mode_flag=mode_flag,
            gate_state=gate_state,
        )
        case_fx.battle.route_work_snapshot = {"sentinel": (3, 1, 4)}
        before_raw = bytes(case_fx.battle.gba_current_battle_work_raw)
        before_runtime_a = bytes(case_fx.state.gba_officer_runtime_a_table_raw)
        before_runtime_b = bytes(case_fx.state.gba_officer_runtime_b_table_raw)
        before_route = repr(case_fx.battle.route_work_snapshot)
        before_seed = int(rng.get_seed32())
        trace = battle_loop_module.gba_battle_result_conversion_0804ae20(
            case_fx.state,
            case_fx.battle,
        )
        after_raw = bytes(case_fx.battle.gba_current_battle_work_raw)
        if (
            int(rng.get_seed32()) != before_seed
            or bytes(case_fx.state.gba_officer_runtime_a_table_raw) != before_runtime_a
            or bytes(case_fx.state.gba_officer_runtime_b_table_raw) != before_runtime_b
            or repr(case_fx.battle.route_work_snapshot) != before_route
            or tuple(trace.get("runtime_a_writes", ()))
            or tuple(trace.get("runtime_b_writes", ()))
            or tuple(trace.get("route_work_writes", ()))
        ):
            raise AssertionError(f"0x0804AE20 mutated RNG/runtime/route state: {trace}")
        changed = tuple(
            index
            for index, pair in enumerate(zip(before_raw, after_raw))
            if pair[0] != pair[1]
        )
        if changed != tuple(trace.get("changed_battle_work_offsets", ())):
            raise AssertionError(f"0x0804AE20 raw diff trace mismatch: {changed} / {trace}")
        if not set(changed).issubset({5, 6}):
            raise AssertionError(f"0x0804AE20 wrote outside +5/+6: {changed}")
        return case_fx, trace, before_raw, after_raw

    cases = (
        ({"ruler_bits": 2}, "side_1_ruler_defeated", 0, 0, 1),
        ({"ruler_bits": 1}, "side_0_ruler_defeated", 1, 0, 1),
        ({"ruler_bits": 3}, "side_1_ruler_defeated", 0, 0, 1),
        ({"winner": 0, "selector": 2}, "existing_result_preserved", 0, 2, 1),
        ({"defender_alive": False}, "side_1_linked_root_ring_empty", 0, 1, 1),
        ({"attacker_alive": False}, "side_0_linked_root_ring_empty", 1, 1, 1),
        ({"attacker_alive": False, "defender_alive": False}, "side_1_linked_root_ring_empty", 0, 1, 1),
        ({"mode_flag": 0, "gate_state": 0}, "gate_zero_decisive_selector", 1, 4, 1),
        ({"mode_flag": 0, "gate_state": 7}, "no_result", 0xFF, 0xFF, 0),
        ({"mode_flag": 1, "gate_state": 0}, "no_result", 0xFF, 0xFF, 0),
    )
    traces: dict[str, dict[str, Any]] = {}
    for args, branch, winner_after, selector_after, return_value in cases:
        _case_fx, trace, before_raw, after_raw = run_case(**args)
        if (
            str(trace.get("branch", "")) != branch
            or int(trace.get("winner_after", -1)) != winner_after
            or int(trace.get("state_after", -1)) != selector_after
            or int(trace.get("return_value", -1)) != return_value
        ):
            raise AssertionError(f"0x0804AE20 branch mismatch for {args}: {trace}")
        if branch == "existing_result_preserved" and before_raw != after_raw:
            raise AssertionError(f"existing-result branch wrote result bytes: {trace}")
        traces[f"{branch}:{len(traces)}"] = trace
    both_rulers = traces["side_1_ruler_defeated:2"]
    if len(tuple(both_rulers.get("ruler_predicates_0804adb4", ()))) != 1:
        raise AssertionError(f"both-ruler priority evaluated side 0: {both_rulers}")
    decisive = next(
        trace for trace in traces.values()
        if str(trace.get("branch", "")) == "gate_zero_decisive_selector"
    )
    if not bool(decisive.get("decisive_continuation_080506e4_pending", False)):
        raise AssertionError(f"selector 4 lost explicit 0x080506E4 boundary: {decisive}")
    naval = list(traces.values())[-1]
    if bool(dict(naval.get("gate_state_getter_0803eea8", {})).get("called", False)):
        raise AssertionError(f"naval short circuit called gate getter: {naval}")

    # The native gate setter used by repair must update the same raw byte read
    # by 0x0803EEA8/0x0804AE20.
    fx = _new_fixture()
    gate_after = battle_contact_module._set_battle_gate_state(fx.state, 9)
    if gate_after != 9 or int(bytes(fx.battle.gba_current_city_work_raw)[0x11]) != 9:
        raise AssertionError("0x0803EEC4 gate setter did not patch current-city-work +0x11")

    # Missing work and raw/decoded divergence are hard failures, not inferred
    # defaults.
    for label, mutate in (
        ("missing_battle_work", lambda case_fx: setattr(case_fx.battle, "gba_current_battle_work_raw", b"")),
        ("missing_city_work", lambda case_fx: setattr(case_fx.battle, "gba_current_city_work_raw", b"")),
        (
            "winner_alias_divergence",
            lambda case_fx: setattr(case_fx.battle, "battle_result_winner_side_0200f450_5", 0),
        ),
        (
            "gate_alias_divergence",
            lambda case_fx: setattr(case_fx.battle, "gate_state_0200f3ec11", 0),
        ),
    ):
        fx = _new_fixture()
        mutate(fx)
        try:
            battle_loop_module.gba_battle_result_conversion_0804ae20(fx.state, fx.battle)
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x0804AE20 {label} selected a fallback")

    # Direct caller 0x08023562 returns the converter result after its action-end
    # tail; 0x0804CE30 runs recovery/fire first and returns the same result.
    fx = _new_fixture()
    _set_battle_result_work_bytes(fx, winner=0, selector=0)
    actions: list[dict[str, Any]] = []
    battle_loop_module._execute_actor_turn(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0,
        1,
        actions,
    )
    actor_result = dict(getattr(fx.battle, "last_action_result_conversion_0804ae20", {}) or {})
    if int(actor_result.get("return_value", 0)) != 1:
        raise AssertionError(f"0x08023562 caller did not expose nonzero result: {actor_result}")
    fx = _new_fixture()
    _set_battle_result_work_bytes(fx, winner=0, selector=0)
    post_mode = battle_loop_module._battle_turn_order_post_mode_tail_0804ce28(
        fx.state,
        fx.battle,
        0,
    )
    if (
        int(post_mode.get("return_value", 0)) != 1
        or int(dict(post_mode.get("result_conversion_0804ae20", {})).get("return_value", 0)) != 1
    ):
        raise AssertionError(f"0x0804CE30 caller conversion mismatch: {post_mode}")


def _shape_basic_positions(state: Any, attackers: list[Any], defenders: list[Any]) -> None:
    base_target_x, base_target_y = 6, 5
    target_cells = _neighbor_cells(state.battle, base_target_x, base_target_y)
    if len(target_cells) < len(attackers):
        raise AssertionError("not enough valid neighbor cells")

    for idx, (officer, unit) in enumerate(attackers):
        x, y = target_cells[idx]
        _place_unit(state, officer, unit, x, y, troops=700, unit_type=2)
    for idx, (officer, unit) in enumerate(defenders):
        _place_unit(state, officer, unit, base_target_x + idx, base_target_y, troops=700, unit_type=1)


def _neighbor_cells(battle: Any, x: int, y: int) -> list[tuple[int, int]]:
    low = _low_layer(battle)
    cells: list[tuple[int, int]] = []
    for direction in range(1, 7):
        projected = gba_battle_project_neighbor(low, int(x), int(y), direction, mode=1)
        if projected.get("ok"):
            cells.append((int(projected["x"]), int(projected["y"])))
    return cells


def _low_layer(battle: Any) -> bytes:
    raw = getattr(battle, "terrain_low_layer", b"")
    if isinstance(raw, (bytes, bytearray, memoryview)):
        data = bytes(raw)
    else:
        data = bytes((int(value) & 0xFF) for value in raw)
    if len(data) < GBA_BATTLE_CELL_COUNT:
        data += bytes([1]) * (GBA_BATTLE_CELL_COUNT - len(data))
    return data[:GBA_BATTLE_CELL_COUNT]


def _set_low_tag(battle: Any, x: int, y: int, tag: int) -> None:
    raw = bytearray(_low_layer(battle))
    idx = gba_battle_cell_index(int(x), int(y))
    raw[idx] = (raw[idx] & 0xF0) | (int(tag) & 0x0F)
    battle.terrain_low_layer = bytes(raw)


def _set_high_metric(battle: Any, x: int, y: int, value: int) -> None:
    raw_src = getattr(battle, "terrain_high_layer", b"")
    if isinstance(raw_src, (bytes, bytearray, memoryview)):
        raw = bytearray(bytes(raw_src))
    else:
        raw = bytearray((int(v) & 0xFF) for v in raw_src)
    if len(raw) < GBA_BATTLE_CELL_COUNT:
        raw.extend(bytes(GBA_BATTLE_CELL_COUNT - len(raw)))
    idx = gba_battle_cell_index(int(x), int(y))
    raw[idx] = (raw[idx] & 0xF0) | (int(value) & 0x0F)
    battle.terrain_high_layer = bytes(raw[:GBA_BATTLE_CELL_COUNT])


def _set_city_owner_runtime_080a8960(state: Any, city_id: int, owner: int) -> None:
    city = state.get_city(int(city_id))
    if city is None:
        raise AssertionError(f"0x080A8960 fixture city {city_id} is missing")
    raw = bytearray(bytes(getattr(city, "gba_runtime_raw_record", b"") or b""))
    table = bytearray(bytes(getattr(state, "gba_city_runtime_table_raw", b"") or b""))
    start = int(city_id) * 0x5C
    if len(raw) != 0x5C or start < 0 or start + 0x5C > len(table):
        raise AssertionError(
            f"0x080A8960 fixture requires exact city raw mirrors for {city_id}"
        )
    raw[0x18] = 0xFF if int(owner) < 0 else int(owner) & 0xFF
    city.force_id = -1 if int(owner) < 0 else int(owner)
    city.gba_runtime_raw_record = bytes(raw)
    table[start:start + 0x5C] = raw
    state.gba_city_runtime_table_raw = bytes(table)


def _place_unit(state: Any, officer: Any, unit: Any, x: int, y: int, *, troops: int, unit_type: int) -> None:
    if unit is not None:
        unit.x = int(x)
        unit.y = int(y)
        unit.soldiers = int(troops)
        unit.max_soldiers = max(int(troops), int(getattr(unit, "max_soldiers", troops) or troops))
        unit.unit_type = int(unit_type)
        unit.battle_runtime_unit_type_code = int(unit_type)
        unit.morale = 100
        unit.training = 100
    if officer is None:
        return
    officer.battle_runtime_x = int(x)
    officer.battle_runtime_y = int(y)
    officer.battle_runtime_b12 = int(troops)
    officer.battle_runtime_b14 = 100
    officer.battle_runtime_b15 = 100
    officer.battle_runtime_b16 = 8
    officer.battle_runtime_b17 = 100
    officer.battle_runtime_b18 = 3
    officer.battle_runtime_unit_type_code = int(unit_type)
    officer.battle_side_cost_byte = 0
    officer.gba_runtime_a_capability_flags = CAPABILITY_FLAGS
    officer.skill_fire = True
    officer.skill_taunt = True
    officer.skill_false_report = True
    officer.skill_infighting = True
    officer.skill_confusion = True
    officer.skill_chain = True
    officer.skill_repair = True
    officer.skill_weather = True
    officer.skill_wind = True
    officer.skill_rockfall = True
    officer.intelligence = max(95, int(getattr(officer, "intelligence", 0)))
    officer.leadership = max(95, int(getattr(officer, "leadership", 0)))
    officer.unit_soldiers = int(troops)
    if unit is not None:
        unit.runtime_readiness_byte = 8

    officer_id = int(getattr(officer, "id", -1))
    runtime_table = bytearray(bytes(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b""))
    if len(runtime_table) != 400 * 0x1C or not 1 <= officer_id <= 400:
        raise AssertionError(
            f"_place_unit requires exact runtime-B table/officer id, got "
            f"len={len(runtime_table)} officer={officer_id}"
        )
    runtime_start = (officer_id - 1) * 0x1C
    runtime_record = bytearray(
        runtime_table[runtime_start:runtime_start + 0x1C]
    )
    runtime_record[0x0A] = int(x) & 0xFF
    runtime_record[0x0B] = int(y) & 0xFF
    runtime_record[0x12:0x14] = (int(troops) & 0xFFFF).to_bytes(2, "little")
    runtime_record[0x14] = 100
    runtime_record[0x15] = 100
    runtime_record[0x16] = 8
    runtime_record[0x17] = 100
    runtime_record[0x18] = 3
    runtime_table[runtime_start:runtime_start + 0x1C] = runtime_record
    state.gba_officer_runtime_b_table_raw = bytes(runtime_table)
    officer.gba_runtime_b_raw_record = bytes(runtime_record)


def _set_auto_trick_intelligence(officer: Any, value: int) -> None:
    officer.intelligence = int(value)
    for attr in (
        "profile_hidden_trait_slot0",
        "hidden_trait_slot0",
        "soft_persuasion_trait",
        "battle_soft_persuasion_trait",
    ):
        try:
            setattr(officer, attr, 0)
        except Exception:
            pass
    try:
        officer.profile_hidden_traits_word = int(getattr(officer, "profile_hidden_traits_word", 0)) & ~0x38
    except Exception:
        pass


def _cost(officer: Any) -> int:
    return int(getattr(officer, "battle_side_cost_byte", 0))


def _troops(unit: Any) -> int:
    return int(getattr(unit, "soldiers", 0))


def _assert_record_ok(name: str, record: dict[str, Any]) -> None:
    if not bool(record.get("ok", False)):
        reason = record.get("blocked_reason", record.get("reason", "unknown"))
        raise AssertionError(f"{name} failed: {reason}")


def _assert_cost_increased(name: str, officer: Any, before: int) -> None:
    after = _cost(officer)
    if after <= before:
        raise AssertionError(f"{name} did not write action cost: {before}->{after}")


def _assert_target_lost_troops(name: str, unit: Any, before: int) -> None:
    after = _troops(unit)
    if after >= before:
        raise AssertionError(f"{name} did not damage target troops: {before}->{after}")


def _assert_no_true_pending(name: str, value: Any, path: str = "") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            item_path = f"{path}.{key}" if path else str(key)
            if str(key).endswith("_pending") and bool(item):
                raise AssertionError(f"{name} still has pending marker at {item_path}")
            _assert_no_true_pending(name, item, item_path)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            item_path = f"{path}[{index}]" if path else f"[{index}]"
            _assert_no_true_pending(name, item, item_path)


def _assert_city_payload_matches_officers(state: Any, city: Any, label: str) -> None:
    total = 0
    seen = False
    for oid in list(getattr(city, "stationed_officers", []) or []):
        off = state.get_officer(int(oid)) if hasattr(state, "get_officer") else None
        if off is None:
            continue
        if not bool(getattr(off, "is_alive", True)) or bool(getattr(off, "is_captured", False)):
            continue
        if int(getattr(off, "city_id", -1)) != int(getattr(city, "id", -2)):
            continue
        seen = True
        total += max(0, int(getattr(off, "unit_soldiers", 0) or 0))
    expected = total // 100 if seen else max(0, int(getattr(city, "draft_pool", 0) or 0))
    actual = int(commands_module._gba_city_payload_soldiers_100(city))
    if actual != expected:
        raise AssertionError(
            f"{label}: city 0x080A8724 payload mismatch for {getattr(city, 'id', '?')}: "
            f"payload={actual}, officer_total_100={expected}, stationed={getattr(city, 'stationed_officers', [])}"
        )


def _remove_officer_from_city_lists(state: Any, officer_id: int) -> None:
    oid = int(officer_id)
    for city in list(getattr(state, "cities", []) or []):
        kept = [int(v) for v in list(getattr(city, "stationed_officers", []) or []) if int(v) != oid]
        city.stationed_officers = kept


def _prepare_waiting_resident(fx: BattleFixture, city_id: int, *, force_id: int, soldiers: int = 1200) -> Any:
    active_ids = {int(getattr(unit, "officer_id", -1)) for unit in list(getattr(fx.battle, "units", []) or [])}
    resident = None
    for officer in list(getattr(fx.state, "officers", []) or []):
        oid = int(getattr(officer, "id", -1))
        if oid in active_ids:
            continue
        if not bool(getattr(officer, "is_alive", True)):
            continue
        resident = officer
        break
    if resident is None:
        raise AssertionError("battle AI audit fixture has no available waiting resident")

    city = fx.state.get_city(int(city_id))
    if city is None:
        raise AssertionError(f"waiting resident target city missing: {city_id}")
    oid = int(getattr(resident, "id", -1))
    _remove_officer_from_city_lists(fx.state, oid)
    city.stationed_officers = [int(v) for v in list(getattr(city, "stationed_officers", []) or []) if int(v) != oid]
    city.stationed_officers.append(oid)

    resident.city_id = int(city_id)
    resident.force_id = int(force_id)
    resident.is_alive = True
    resident.is_captured = False
    resident.unit_soldiers = max(100, int(soldiers))
    resident.loyalty = 100
    resident.item_flags = int(getattr(resident, "item_flags", 0) or 0) & ~0x80
    resident.runtime_flags = int(getattr(resident, "runtime_flags", 0) or 0) & ~0x0007
    resident.linked_root_officer_id = int(oid)
    resident.linked_next_officer_id = -1
    resident.battle_runtime_mode_next_officer_id = -1
    resident.battle_runtime_x = -1
    resident.battle_runtime_y = -1
    resident.battle_runtime_b12 = int(resident.unit_soldiers)
    resident.battle_runtime_b14 = 100
    resident.battle_runtime_b15 = 100
    resident.battle_runtime_b16 = 8
    resident.battle_runtime_unit_type_code = 0
    return resident


def _force_battle_work_context(fx: BattleFixture, *, city_id: int, mode: int) -> None:
    fx.battle.gba_current_battle_work_raw = b""
    fx.battle.current_battle_city_id = int(city_id)
    fx.battle.current_mode_byte = int(mode)
    fx.battle.terrain_mode_flag = 0


def audit_battle_mode_dispatch_order_0804cbd4_08023780() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=2)
    rows = fx.attackers + fx.defenders
    modes = (0, 1, 3, 4)
    for (officer, unit), mode in zip(rows, modes):
        officer.entry_battle_class = int(mode)
        officer.battle_entry_battle_class = int(mode)
        unit.entry_battle_class = int(mode)
        unit.battle_entry_battle_class = int(mode)
        officer.linked_root_officer_id = int(officer.id)
        unit.linked_root_officer_id = int(officer.id)
        officer.battle_runtime_mode_next_officer_id = -1
        unit.mode_next_officer_id = -1
        officer.battle_runtime_b16 = 0
        unit.runtime_readiness_byte = 0

    set_turn = battle_loop_module.gba_battle_set_turn_table_0804cbd4(fx.state, fx.battle)
    if int(set_turn.get("builder_addr", 0)) != battle_loop_module.GBA_BATTLE_TURN_TABLE_BUILDER_ADDR:
        raise AssertionError(f"SET_TURNTBL address missing: {set_turn}")
    if int(set_turn.get("source_table_addr", 0)) != battle_loop_module.GBA_BATTLE_TURN_TABLE_SOURCE_ADDR:
        raise AssertionError(f"SET_TURNTBL source table address missing: {set_turn}")
    if tuple(set_turn.get("source_table", ())) != tuple(GBA_BATTLE_TURN_TABLE_ROM_SHA256[1]):
        raise AssertionError(f"SET_TURNTBL source bytes mismatch: {set_turn}")
    if tuple(set_turn.get("mode_order", ())) != modes:
        raise AssertionError(f"SET_TURNTBL mode order mismatch: {set_turn.get('mode_order')}")
    if tuple(set_turn.get("terminated_mode_order", ())) != modes + (0xFF,):
        raise AssertionError(f"SET_TURNTBL terminator mismatch: {set_turn.get('terminated_mode_order')}")
    accepted = [row for row in tuple(set_turn.get("scan_rows", ())) if bool(row.get("accepted", False))]
    if len(accepted) != 4:
        raise AssertionError(f"SET_TURNTBL accepted row count mismatch: {accepted}")
    for rec in accepted:
        writes = tuple(rec.get("readiness_writes", ()) or ())
        if len(writes) != 1:
            raise AssertionError(f"SET_TURNTBL readiness write count mismatch: {rec}")
        seed = int(writes[0]["seed_0805b6f8"]["seed"])
        oid = int(writes[0]["officer_id"])
        officer = fx.state.get_officer(oid)
        unit = next(unit for unit in fx.battle.units if int(unit.officer_id) == oid)
        if int(getattr(officer, "battle_runtime_b16", -1)) != seed:
            raise AssertionError(f"SET_TURNTBL officer readiness mismatch for {oid}: {rec}")
        if int(getattr(unit, "runtime_readiness_byte", -1)) != seed:
            raise AssertionError(f"SET_TURNTBL unit readiness mirror mismatch for {oid}: {rec}")

    actor, actor_unit = fx.attackers[0]
    local_score = battle_loop_module._battle_ai_auto_order_score_08023594(fx.state, fx.battle, actor, actor_unit)
    if not tuple(local_score.get("local_enemy_power_rows", ())):
        raise AssertionError(f"0x08023594 adjacent fixture did not find local enemy: {local_score}")
    base = int(local_score["self_power_div10_080cbfb0"])
    local_sum = 0
    for row in tuple(local_score["local_enemy_power_rows"]):
        local_sum = (local_sum + int(row["power_div10_080cbfb0"])) & 0xFFFF
    max_int = int(local_score["max_effective_int_0805bf44"]["value"])
    expected_score = (max(0, local_sum - base) + max_int * 50) & 0xFFFF
    if int(local_score.get("score_u16", -1)) != expected_score:
        raise AssertionError(f"0x08023594 local formula mismatch: {local_score}")

    _place_unit(fx.state, actor, actor_unit, 1, 1, troops=700, unit_type=2)
    _place_unit(fx.state, fx.target, fx.target_unit, 15, 8, troops=700, unit_type=1)
    no_local_score = battle_loop_module._battle_ai_auto_order_score_08023594(fx.state, fx.battle, actor, actor_unit)
    if tuple(no_local_score.get("local_enemy_power_rows", ())):
        raise AssertionError(f"0x08023594 no-local fixture still has local enemy: {no_local_score}")
    if int(no_local_score.get("score_u16", -1)) != int(no_local_score.get("self_power_div10_080cbfb0", -2)):
        raise AssertionError(f"0x08023594 no-local branch did not return self power/10: {no_local_score}")

    first, first_unit = fx.attackers[0]
    second, second_unit = fx.attackers[1]
    for officer, unit in fx.attackers:
        officer.entry_battle_class = 0
        officer.battle_entry_battle_class = 0
        unit.entry_battle_class = 0
        unit.battle_entry_battle_class = 0
        officer.linked_root_officer_id = int(officer.id)
        unit.linked_root_officer_id = int(officer.id)
    first.battle_runtime_mode_next_officer_id = int(second.id)
    first_unit.mode_next_officer_id = int(second.id)
    second.battle_runtime_mode_next_officer_id = -1
    second_unit.mode_next_officer_id = -1
    original_rows = battle_loop_module._battle_ai_mode_ring_rows_0803fe9c(fx.state, fx.battle, 0, include_active_head_bit_clear=False)
    original_ids = tuple(int(off.id) for off, _unit in original_rows)
    original_scored = tuple(
        (off, unit, battle_loop_module._battle_ai_auto_order_score_08023594(fx.state, fx.battle, off, unit))
        for off, unit in original_rows
    )
    scored = battle_loop_module._battle_ai_current_mode_sorted_rows_08023780(fx.state, fx.battle, 0)
    expected_ids = tuple(
        int(off.id)
        for off, _unit, score in sorted(original_scored, key=lambda row: -int(row[2]["score_u16"]))
    )
    actual_ids = tuple(int(off.id) for off, _unit, _score in scored)
    if actual_ids != expected_ids or set(actual_ids) != set(original_ids):
        raise AssertionError(f"0x0800BEF4 stable descending order mismatch: {original_ids} -> {actual_ids}, expected {expected_ids}")
    actual_scores = tuple(int(score["score_u16"]) for _off, _unit, score in scored)
    if actual_scores != tuple(sorted(actual_scores, reverse=True)):
        raise AssertionError(f"0x0800BEF4 scores are not descending: {actual_scores}")

    for obj in (first, first_unit):
        obj.battle_status_flags = 0
        obj.battle_runtime_flags1a = int(getattr(obj, "battle_runtime_flags1a", 0) or 0) & ~0x3810
    first.battle_runtime_b16 = 0
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=False) != "0x0805c1f0_readiness_zero":
        raise AssertionError("0x08023780 readiness-zero skip mismatch")
    first.battle_runtime_b16 = 8
    first.linked_root_officer_id = int(second.id)
    first_unit.linked_root_officer_id = int(second.id)
    second.battle_runtime_b16 = 8
    second_unit.runtime_readiness_byte = 8
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=False):
        raise AssertionError("0x08023780 linked member did not inherit active root bit")
    second_flags = int(getattr(second, "battle_runtime_flags1a", 0) or 0)
    second_unit_flags = int(getattr(second_unit, "battle_runtime_flags1a", 0) or 0)
    second.battle_runtime_flags1a = second_flags & ~0x0008
    second_unit.battle_runtime_flags1a = second_unit_flags & ~0x0008
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=False) != "0x0805bd98_linked_root_active_head_bit_clear":
        raise AssertionError("0x08023780 linked-root active-head-bit skip mismatch")
    second.battle_runtime_flags1a = second_flags
    second_unit.battle_runtime_flags1a = second_unit_flags
    first.linked_root_officer_id = int(first.id)
    first_unit.linked_root_officer_id = int(first.id)
    first.battle_status_flags = 0x2000
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=False) != "0x0805c3f0_status_0x2000":
        raise AssertionError("0x08023780 status-0x2000 skip mismatch")
    first.battle_status_flags = 0x0800
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=False) != "0x0805c290_status_0x0800":
        raise AssertionError("0x08023780 status-0x0800 skip mismatch")
    first.battle_status_flags = 0
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=True) != "0x080401f4_player_mode_requires_0x0805be20_delegated":
        raise AssertionError("0x08023780 player/delegated skip mismatch")
    first.battle_runtime_flags1a = int(getattr(first, "battle_runtime_flags1a", 0) or 0) | 0x10
    first_unit.battle_runtime_flags1a = int(getattr(first_unit, "battle_runtime_flags1a", 0) or 0) | 0x10
    if battle_loop_module._battle_ai_current_mode_skip_reason_08023780(fx.state, fx.battle, first, first_unit, mode_player_controlled=True):
        raise AssertionError("0x08023780 delegated player unit was incorrectly skipped")

    for officer, unit in fx.attackers:
        officer.battle_status_flags = 0x2000
        officer.battle_runtime_b16 = 8
        unit.linked_root_officer_id = int(officer.id)
    trace = battle_loop_module._battle_ai_current_mode_auto_strategy_runner_08023780(
        fx.state,
        fx.battle,
        0,
        1,
        [],
        mode_player_controlled=False,
        max_rounds=9,
    )
    if int(trace.get("runner_addr", 0)) != battle_loop_module.GBA_BATTLE_CURRENT_MODE_AUTO_RUNNER_ADDR:
        raise AssertionError(f"0x08023780 runner trace address missing: {trace}")
    if tuple(trace.get("executed_officer_ids", ())) or int(trace.get("return_value", -1)) != 0:
        raise AssertionError(f"0x08023780 status-skipped mode executed an action: {trace}")
    first.linked_root_officer_id = 0x7FFF
    first_unit.linked_root_officer_id = 0x7FFF
    try:
        battle_loop_module._battle_ai_linked_root_readiness_0805b044(fx.state, fx.battle, first, first_unit)
    except ValueError:
        pass
    else:
        raise AssertionError("missing linked-root state was converted into a readiness fallback")


def audit_battle_taiki_kaifuku_fire_0804c990_0804cb40() -> None:
    fx = _new_fixture()
    root, root_unit = fx.attackers[0]
    root_id = int(root.id)
    helper = _prepare_waiting_resident(
        fx,
        int(getattr(fx.state, "gba_last_war_src_city_id", 22)),
        force_id=int(fx.battle.attacker_force_id),
        soldiers=500,
    )
    root.linked_root_officer_id = root_id
    root_unit.linked_root_officer_id = root_id
    root.linked_next_officer_id = int(helper.id)
    helper.linked_root_officer_id = root_id
    helper.linked_next_officer_id = -1
    root.battle_runtime_mode_next_officer_id = -1
    root_unit.mode_next_officer_id = -1

    def sync_runtime_b() -> None:
        record = bytearray(bytes(getattr(root, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
        if len(record) < 0x1C:
            raise AssertionError("TAIKI fixture root runtime-B record is short")
        record[0x12:0x14] = (int(root.battle_runtime_b12) & 0xFFFF).to_bytes(2, "little")
        record[0x14] = int(root.battle_runtime_b14) & 0xFF
        record[0x15] = int(root.battle_runtime_b15) & 0xFF
        record[0x16] = int(root.battle_runtime_b16) & 0xFF
        record[0x17] = int(root.battle_runtime_b17) & 0xFF
        record[0x1A:0x1C] = (int(root.battle_runtime_flags1a) & 0xFFFF).to_bytes(2, "little")
        root.gba_runtime_b_raw_record = bytes(record[:0x1C])
        table = bytearray(bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b""))
        offset = (root_id - 1) * 0x1C
        if offset < 0 or len(table) < offset + 0x1C:
            raise AssertionError("TAIKI fixture runtime-B table is short")
        table[offset:offset + 0x1C] = record[:0x1C]
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    root.runtime_flags = (int(getattr(root, "runtime_flags", 0)) & ~0x07) | 2
    root.battle_runtime_b17 = 60
    root_unit.wait_recovery = 60
    root.battle_runtime_flags1a = int(root.battle_runtime_flags1a) & ~0x80
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    sync_runtime_b()
    seed_before = rng.get_seed32()
    recovery = battle_loop_module.gba_battle_taiki_kaifuku_0804c990(
        fx.state,
        fx.battle,
        mode=0,
    )
    if int(recovery.get("runner_addr", 0)) != battle_loop_module.GBA_BATTLE_TAIKI_KAIFUKU_ADDR:
        raise AssertionError(f"TAIKI_KAIFUKU runner address mismatch: {recovery}")
    steps = tuple(recovery["unit_rows"][0]["member_steps"])
    if tuple(int(step["iter_officer_id"]) for step in steps) != (root_id, int(helper.id)):
        raise AssertionError(f"TAIKI_KAIFUKU linked-member order mismatch: {recovery}")
    if int(root.battle_runtime_b17) != 70 or int(root_unit.wait_recovery) != 70:
        raise AssertionError(f"TAIKI_KAIFUKU +5/member mismatch: {recovery}")
    record_after = bytes(root.gba_runtime_b_raw_record)
    table_after = bytes(fx.state.gba_officer_runtime_b_table_raw)
    table_offset = (root_id - 1) * 0x1C + 0x17
    if record_after[0x17] != 70 or table_after[table_offset] != 70:
        raise AssertionError(f"TAIKI_KAIFUKU raw +0x17 mirror mismatch: {recovery}")
    if rng.get_seed32() != seed_before or int(recovery.get("rng_calls", -1)) != 0:
        raise AssertionError(f"TAIKI_KAIFUKU consumed RNG: {recovery}")
    native_return = dict(recovery.get("native_return", {}) or {})
    if (
        native_return.get("kind") != "saved_lr_in_r0_not_business_value"
        or int(native_return.get("only_direct_caller_return_thumb", 0))
        != battle_loop_module.GBA_BATTLE_TAIKI_KAIFUKU_RETURN_THUMB
    ):
        raise AssertionError(f"TAIKI_KAIFUKU native return semantics mismatch: {recovery}")

    root.battle_runtime_b17 = 88
    root_unit.wait_recovery = 88
    sync_runtime_b()
    capped = battle_loop_module.gba_battle_taiki_kaifuku_0804c990(fx.state, fx.battle, mode=0)
    if int(root.battle_runtime_b17) != 90:
        raise AssertionError(f"TAIKI_KAIFUKU wound cap mismatch: {capped}")

    root.battle_runtime_b17 = 77
    root_unit.wait_recovery = 77
    root.battle_runtime_flags1a |= 0x80
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    sync_runtime_b()
    ended = battle_loop_module.gba_battle_taiki_kaifuku_0804c990(fx.state, fx.battle, mode=0)
    if int(root.battle_runtime_b17) != 77:
        raise AssertionError(f"TAIKI_KAIFUKU action-ended branch wrote +0x17: {ended}")
    if any(dict(step.get("write_0805b23c", {}) or {}) for step in ended["unit_rows"][0]["member_steps"]):
        raise AssertionError(f"TAIKI_KAIFUKU action-ended branch called 0x0805B23C: {ended}")
    empty = battle_loop_module.gba_battle_taiki_kaifuku_0804c990(fx.state, fx.battle, mode=2)
    if tuple(empty.get("mode_officer_ids", ())) or tuple(empty.get("unit_rows", ())):
        raise AssertionError(f"TAIKI_KAIFUKU empty mode ring was not a no-op: {empty}")

    root.linked_next_officer_id = 0x7FFF
    try:
        battle_loop_module.gba_battle_taiki_kaifuku_0804c990(fx.state, fx.battle, mode=0)
    except ValueError:
        pass
    else:
        raise AssertionError("TAIKI_KAIFUKU missing linked member was converted into a fallback")
    root.linked_next_officer_id = int(helper.id)

    current_work = bytearray(bytes(getattr(fx.battle, "gba_current_city_work_raw", b"") or bytes(0x64)))
    if len(current_work) < 0x64:
        raise AssertionError("TAIKI_FIRE fixture current-city-work raw is short")
    current_work[0x10] = 1
    current_work[0x2E:0x30] = (1000).to_bytes(2, "little")
    fx.battle.gba_current_city_work_raw = bytes(current_work)
    fx.battle.terrain_mode_flag = 1
    fx.battle.side_local_food_by_side = {0: 1000, 1: 1000}
    root.battle_runtime_b12 = 1000
    root_unit.soldiers = 1000
    root.battle_runtime_b14 = 100
    root_unit.morale = 100
    root.battle_runtime_b15 = 100
    root_unit.training = 100
    root.battle_runtime_flags1a = (int(root.battle_runtime_flags1a) | 0x40) & ~0x80
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    sync_runtime_b()
    bitmap = bytearray((battle_loop_module.GBA_BATTLE_CELL_COUNT + 7) // 8)
    cell_index = int(root_unit.y) * battle_loop_module.GBA_BATTLE_WIDTH + int(root_unit.x)
    bitmap[cell_index // 8] |= 1 << (cell_index % 8)
    fx.battle.battle_cell_bitmap = bytes(bitmap)
    seed_before = rng.get_seed32()
    fire = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=0)
    if int(fire.get("runner_addr", 0)) != battle_loop_module.GBA_BATTLE_TAIKI_FIRE_ADDR:
        raise AssertionError(f"TAIKI_FIRE runner address mismatch: {fire}")
    if not bool(fire.get("processed_local", False)):
        raise AssertionError(f"TAIKI_FIRE did not process marked cell: {fire}")
    if int(root.battle_runtime_b12) != 150 or int(root_unit.soldiers) != 150:
        raise AssertionError(f"TAIKI_FIRE nonterminal troop formula mismatch: {fire}")
    if int(root.battle_runtime_b14) != 100 or int(root.battle_runtime_b15) != 100:
        raise AssertionError(f"TAIKI_FIRE nonterminal branch cleared +0x14/+0x15: {fire}")
    if int(fx.battle.side_local_food_by_side[0]) != 700:
        raise AssertionError(f"TAIKI_FIRE 30% side-food decay mismatch: {fire}")
    current_work_after = bytes(fx.battle.gba_current_city_work_raw)
    if int.from_bytes(current_work_after[0x2E:0x30], "little") != 700:
        raise AssertionError(f"TAIKI_FIRE current-city-work +0x2E raw mismatch: {fire}")
    record_after = bytes(root.gba_runtime_b_raw_record)
    table_after = bytes(fx.state.gba_officer_runtime_b_table_raw)
    if int.from_bytes(record_after[0x12:0x14], "little") != 150:
        raise AssertionError(f"TAIKI_FIRE officer raw +0x12 mismatch: {fire}")
    if int.from_bytes(table_after[(root_id - 1) * 0x1C + 0x12:(root_id - 1) * 0x1C + 0x14], "little") != 150:
        raise AssertionError(f"TAIKI_FIRE table raw +0x12 mismatch: {fire}")
    if rng.get_seed32() != seed_before or int(fire.get("rng_calls", -1)) != 0:
        raise AssertionError(f"TAIKI_FIRE consumed RNG: {fire}")
    native_return = dict(fire.get("native_return", {}) or {})
    if (
        native_return.get("kind") != "saved_lr_in_r0_not_processed_local"
        or int(native_return.get("only_direct_caller_return_thumb", 0))
        != battle_loop_module.GBA_BATTLE_TAIKI_FIRE_RETURN_THUMB
    ):
        raise AssertionError(f"TAIKI_FIRE native return semantics mismatch: {fire}")
    if tuple(fire.get("route_work_writes", ())) != ():
        raise AssertionError(f"TAIKI_FIRE unexpectedly wrote route-work: {fire}")

    root.battle_runtime_b12 = 1000
    root_unit.soldiers = 1000
    root.battle_runtime_b14 = 90
    root_unit.morale = 90
    root.battle_runtime_b15 = 90
    root_unit.training = 90
    root.battle_runtime_flags1a = (int(root.battle_runtime_flags1a) | 0x40) & ~0x80
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    current_work = bytearray(fx.battle.gba_current_city_work_raw)
    current_work[0x10] = 0
    fx.battle.gba_current_city_work_raw = bytes(current_work)
    current_city = fx.state.get_city(int(fx.battle.current_battle_city_id))
    if current_city is None:
        raise AssertionError("TAIKI_FIRE city-food branch has no current battle city")
    current_city.food = 1000
    city_record = bytearray(bytes(current_city.gba_runtime_raw_record))
    city_record[0x14:0x16] = (1000).to_bytes(2, "little")
    current_city.gba_runtime_raw_record = bytes(city_record)
    city_table = bytearray(bytes(fx.state.gba_city_runtime_table_raw))
    city_food_offset = int(current_city.id) * 0x5C + 0x14
    city_table[city_food_offset:city_food_offset + 2] = (1000).to_bytes(2, "little")
    fx.state.gba_city_runtime_table_raw = bytes(city_table)
    sync_runtime_b()
    city_food = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=0)
    if int(current_city.food) != 700:
        raise AssertionError(f"TAIKI_FIRE current-city food decay mismatch: {city_food}")
    if int.from_bytes(bytes(current_city.gba_runtime_raw_record)[0x14:0x16], "little") != 700:
        raise AssertionError(f"TAIKI_FIRE city-record +0x14 mirror mismatch: {city_food}")
    if int.from_bytes(bytes(fx.state.gba_city_runtime_table_raw)[city_food_offset:city_food_offset + 2], "little") != 700:
        raise AssertionError(f"TAIKI_FIRE city-table +0x14 mirror mismatch: {city_food}")

    current_work = bytearray(fx.battle.gba_current_city_work_raw)
    current_work[0x10] = 1
    fx.battle.gba_current_city_work_raw = bytes(current_work)
    root.battle_runtime_b12 = 800
    root_unit.soldiers = 800
    root.battle_runtime_b14 = 80
    root_unit.morale = 80
    root.battle_runtime_b15 = 70
    root_unit.training = 70
    fx.battle.side_local_food_by_side[0] = 900
    current_work = bytearray(fx.battle.gba_current_city_work_raw)
    current_work[0x2E:0x30] = (900).to_bytes(2, "little")
    fx.battle.gba_current_city_work_raw = bytes(current_work)
    sync_runtime_b()
    terminal = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=0)
    if (
        int(root.battle_runtime_b12) != 0
        or int(root.battle_runtime_b14) != 0
        or int(root.battle_runtime_b15) != 0
        or int(root_unit.soldiers) != 0
        or int(root_unit.morale) != 0
        or int(root_unit.training) != 0
        or int(fx.battle.side_local_food_by_side[0]) != 0
    ):
        raise AssertionError(f"TAIKI_FIRE <=99 zero tail mismatch: {terminal}")
    terminal_raw = bytes(root.gba_runtime_b_raw_record)
    if terminal_raw[0x12:0x16] != bytes(4):
        raise AssertionError(f"TAIKI_FIRE terminal raw +0x12/+0x14/+0x15 mismatch: {terminal}")

    root.battle_runtime_b12 = 1000
    root_unit.soldiers = 1000
    root.battle_runtime_b14 = 90
    root_unit.morale = 90
    root.battle_runtime_b15 = 90
    root_unit.training = 90
    root.battle_runtime_flags1a = int(root.battle_runtime_flags1a) & ~0x40
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    fx.battle.side_local_food_by_side[0] = 640
    current_work = bytearray(fx.battle.gba_current_city_work_raw)
    current_work[0x2E:0x30] = (640).to_bytes(2, "little")
    fx.battle.gba_current_city_work_raw = bytes(current_work)
    sync_runtime_b()
    no_carry = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=0)
    if int(fx.battle.side_local_food_by_side[0]) != 640:
        raise AssertionError(f"TAIKI_FIRE no-carry branch changed side food: {no_carry}")

    root.battle_runtime_b12 = 1000
    root_unit.soldiers = 1000
    root.battle_runtime_flags1a |= 0x80
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    sync_runtime_b()
    ended_fire = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=0)
    if bool(ended_fire.get("processed_local", True)) or int(root.battle_runtime_b12) != 1000:
        raise AssertionError(f"TAIKI_FIRE action-ended branch applied damage: {ended_fire}")

    root.battle_runtime_flags1a &= ~0x80
    root_unit.battle_runtime_flags1a = int(root.battle_runtime_flags1a)
    fx.battle.battle_cell_bitmap = bytes(len(bitmap))
    sync_runtime_b()
    no_cell = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=0)
    if bool(no_cell.get("processed_local", True)) or int(root.battle_runtime_b12) != 1000:
        raise AssertionError(f"TAIKI_FIRE no-cell branch applied damage: {no_cell}")
    empty_fire = battle_loop_module.gba_battle_taiki_fire_0804cb40(fx.state, fx.battle, mode=2)
    if bool(empty_fire.get("processed_local", True)) or tuple(empty_fire.get("unit_rows", ())):
        raise AssertionError(f"TAIKI_FIRE empty mode ring was not a no-op: {empty_fire}")


def audit_battle_init_work_provenance_080474bc_080bae44_080bb178() -> None:
    state = build_scenario(2)
    if bytes(state.gba_last_battle_init_block_raw) != bytes(0x280):
        raise AssertionError("fresh scenario did not replay the 0x0800020C power-on EWRAM clear")
    power_on_state = type(state)()
    power_on = battle_init_module.gba_battle_initialize_init_work_from_power_on_0800020c(power_on_state)
    if (
        int(power_on.get("ewram_base", 0)) != 0x02000000
        or int(power_on.get("ewram_size", 0)) != 0x40000
        or int(power_on.get("dma3_control", 0)) != 0x85010000
        or bytes(power_on.get("raw", b"")) != bytes(0x280)
    ):
        raise AssertionError(f"0x0800020C power-on EWRAM clear metadata mismatch: {power_on}")
    missing_state = type(state)()
    normalize_module.normalize_state(missing_state)
    if bytes(missing_state.gba_last_battle_init_block_raw) != b"":
        raise AssertionError("normalize_state synthesized a missing init-work block")
    short_state = type(state)(gba_last_battle_init_block_raw=b"\x00")
    try:
        normalize_module.normalize_state(short_state)
    except ValueError:
        pass
    else:
        raise AssertionError("normalize_state padded a short init-work block")
    try:
        battle_init_module.apply_gba_battle_init_work_to_state(power_on_state, {"raw": b""})
    except ValueError:
        pass
    else:
        raise AssertionError("init-work state apply synthesized a missing raw block")
    battle = SimpleNamespace(
        battle_template_payload=bytes([0xD7]) * 0xC00,
        battle_template_init_block=b"",
        battle_template_init_entries=[],
    )
    state.battle = battle
    pattern = bytes(((index * 73) + 0x31) & 0xFF for index in range(0x280))

    def install(raw: bytes) -> None:
        battle.battle_template_init_block = bytes(raw)
        battle.battle_template_init_entries = []
        state.gba_last_battle_init_block_raw = bytes(raw)
        state.gba_last_battle_init_entries = []

    install(pattern)
    inactive = battle_init_module.gba_battle_clear_init_work_080bae44(
        state,
        battle,
        scene_active_0201ce48=False,
    )
    inactive_raw = bytes(inactive["raw"])
    install(pattern)
    active = battle_init_module.gba_battle_clear_init_work_080bae44(
        state,
        battle,
        scene_active_0201ce48=True,
    )
    active_raw = bytes(active["raw"])
    if int(active.get("clear_addr", 0)) != 0x080BAE44:
        raise AssertionError(f"0x080BAE44 clear address mismatch: {active}")
    for slot in range(battle_init_module.GBA_BATTLE_INIT_ENTRY_COUNT):
        offset = battle_init_module.gba_battle_init_entry_offset(slot)
        if active_raw[offset:offset + 2] != pattern[offset:offset + 2]:
            raise AssertionError(f"0x080BAE44 slot {slot} changed +0 anchor")
        if active_raw[offset + 0x0E:offset + 0x10] != pattern[offset + 0x0E:offset + 0x10]:
            raise AssertionError(f"0x080BAE44 slot {slot} changed +E tail")
        if active_raw[offset + 2:offset + 0x0E] != bytes(0x0C):
            raise AssertionError(f"0x080BAE44 active-scene slot {slot} reset mismatch")
        if inactive_raw[offset + 0x0C:offset + 0x0E] != pattern[offset + 0x0C:offset + 0x0E]:
            raise AssertionError(f"0x080BAE44 inactive-scene slot {slot} did not preserve +C")
        if inactive_raw[offset + 2:offset + 0x0C] != bytes(0x0A):
            raise AssertionError(f"0x080BAE44 inactive-scene slot {slot} reset mismatch")

    source_city = state.get_city(22)
    target_city = state.get_city(23)
    attacker = next(
        officer for officer in state.get_city_officers(source_city.id)
        if bool(getattr(officer, "is_alive", True))
        and not bool(getattr(officer, "is_captured", False))
    )
    packet = {
        "source_city": int(source_city.id),
        "target_city": int(target_city.id),
        "officer_triplets": ((int(attacker.id), 0xFFFF, 0xFFFF),),
        "unit_type": (0,),
        "troop_count": (700,),
    }
    init_work = battle_init_module.gba_battle_build_init_work_from_war_packet(
        state,
        packet,
        battle_side=0,
        base_block=active_raw,
        include_defenders=True,
        target_city_id=int(target_city.id),
        current_city_work_mode_flag=0,
    )
    rows = tuple(dict(row) for row in tuple(init_work.get("root_insertion_rows", ()) or ()))
    inserted_ids = tuple(int(value) for value in tuple(init_work.get("inserted_root_officer_ids", ()) or ()))
    if (
        not rows
        or inserted_ids != tuple(int(row["officer_id"]) for row in rows)
        or tuple(int(row["matched_slot"]) for row in rows) != tuple(range(len(rows)))
    ):
        raise AssertionError(f"0x080BB178 first-empty root insertion mismatch: {init_work}")
    if any(int(row.get("active_or_materialized_flag", -1)) != 0 for row in tuple(init_work.get("entries", ()) or ())):
        raise AssertionError(f"0x080BB178 changed fresh entry +0x0A active: {init_work}")
    if bool(init_work.get("graphics_resource_is_init_work", True)):
        raise AssertionError("0x080BAEFC graphics payload was still classified as init-work")
    if str(init_work.get("raw_base_source", "")) != "caller_owned_exact_init_work_mirror":
        raise AssertionError(f"init-work raw provenance mismatch: {init_work}")
    raw = bytes(init_work.get("raw", b""))
    if len(raw) != 0x280 or raw[0x200] != active_raw[0x200]:
        raise AssertionError("0x080BB178 did not preserve caller-owned opaque raw bytes")
    try:
        battle_init_module.gba_battle_build_init_work_from_war_packet(
            state,
            packet,
            battle_side=0,
            base_block=None,
            include_defenders=False,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("missing init-work raw selected an implicit zero/template fallback")


def audit_battle_current_work_provenance_080969f0_08047578() -> None:
    rom = GBA_ROM_PATH.read_bytes()
    if _thumb_bl_target(rom, 0x08093456) != 0x080969F0:
        raise AssertionError("war wrapper 0x08093456 no longer calls 0x080969F0")

    state = build_scenario(2)
    initial = bytes(getattr(state, "gba_last_battle_current_battle_work", b""))
    if initial != bytes(0x1F8):
        raise AssertionError("fresh scenario did not obtain 0x0200F450 from power-on clear")
    target_trace = commands_module.gba_war_source_finalizer_target_city_work_080969f0(
        state,
        23,
    )
    target_after = bytes(state.gba_last_battle_current_battle_work)
    changed = tuple(i for i, (before, after) in enumerate(zip(initial, target_after)) if before != after)
    if (
        changed != (0x07,)
        or target_after[0x07] != 23
        or int(target_trace.get("target_city_write_addr", 0)) != 0x08096B5A
    ):
        raise AssertionError(f"0x080969F0 target-city mirror mismatch: {target_trace}")

    fx = _new_fixture()
    battle_raw = bytes(fx.battle.gba_current_battle_work_raw)
    city_raw = bytes(fx.battle.gba_current_city_work_raw)
    fresh = dict(getattr(fx.battle, "last_battle_current_work_fresh_init_08047578", {}) or {})
    entry = dict(getattr(fx.battle, "last_battle_scene_fresh_work_entry_0804aa38", {}) or {})
    if len(battle_raw) != 0x1F8 or len(city_raw) != 0x64:
        raise AssertionError("fresh launch did not preserve exact work sizes")
    if (
        int.from_bytes(battle_raw[0:2], "little") != 1
        or battle_raw[0x02] != 0
        or not 0 <= battle_raw[0x03] < 6
        or not 0 <= battle_raw[0x04] < 3
        or battle_raw[0x05:0x07] != b"\xFF\xFF"
        or battle_raw[0x07] != int(fx.battle.current_battle_city_id)
        or battle_raw[0x08] != 0
        or battle_raw[0x1D0:0x1D6] != bytes(6)
        or battle_raw[0x1CE:0x1D0] != bytes(2)
        or battle_raw[0x1D8:0x1DA] != b"\xFF\xFF"
        or battle_raw[0x1DA:0x1F6] != bytes(0x1C)
    ):
        raise AssertionError(f"0x08047578 fixed/current-result writes mismatch: {fresh}")
    if (
        int(fresh.get("fresh_init_addr", 0)) != 0x08047578
        or int(fresh.get("only_direct_caller_addr", 0)) != 0x080476D8
        or tuple(int(row[1]) for row in tuple(fresh.get("rng_calls", ()) or ())) != (6, 3)
        or tuple(int(row[1]) for row in tuple(entry.get("rng_calls", ()) or ())) != (5, 6, 3)
    ):
        raise AssertionError(f"0x0804AA38/0x08047578 RNG/caller mismatch: entry={entry} fresh={fresh}")
    for mode in range(6):
        cached = int.from_bytes(battle_raw[0x0A + mode * 2:0x0C + mode * 2], "little")
        if mode in (0, 3) and cached == 0xFFFF:
            raise AssertionError(f"0x080410C0 omitted primary mode {mode} force-head cache")
    expected_occupants: dict[int, int] = {}
    for write in tuple(fresh.get("deployment_writes", ()) or ()):
        expected_occupants[int(write["offset"])] = int(write["after"])
    if not expected_occupants:
        raise AssertionError("0x08047770 deployment replay did not record occupancy writes")
    for offset, expected in expected_occupants.items():
        occupant = int.from_bytes(battle_raw[offset:offset + 2], "little")
        if occupant != expected:
            raise AssertionError(
                f"0x08047770 occupancy replay mismatch at work+0x{offset:X}: {occupant} != {expected}"
            )

    stage_city_before = bytes((index * 17 + 3) & 0xFF for index in range(0x64))
    stage_battle_before = bytes((index * 29 + 7) & 0xFF for index in range(0x1F8))
    stage_holder = SimpleNamespace(gba_current_battle_work_raw=stage_battle_before)
    stage = commands_module.gba_battle_stage_transition_state_0804a894(
        stage_holder,
        1,
        stage_city_before,
        stage_battle_before,
    )
    stage_city_after = bytes(stage["current_city_work_raw"])
    stage_battle_after = bytes(stage["current_battle_work_raw"])
    city_changed = tuple(i for i, pair in enumerate(zip(stage_city_before, stage_city_after)) if pair[0] != pair[1])
    battle_changed = tuple(i for i, pair in enumerate(zip(stage_battle_before, stage_battle_after)) if pair[0] != pair[1])
    if city_changed != (0x11,) or battle_changed != (0x05, 0x06):
        raise AssertionError(f"0x0804A894 changed unexpected offsets: city={city_changed} battle={battle_changed}")
    try:
        commands_module.gba_battle_stage_transition_state_0804a894(
            SimpleNamespace(gba_current_battle_work_raw=b""),
            1,
            bytes(0x64),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x0804A894 synthesized a missing current-battle-work block")

    short_state = type(state)(gba_last_battle_current_battle_work=b"\x00")
    try:
        normalize_module.normalize_state(short_state)
    except ValueError:
        pass
    else:
        raise AssertionError("normalize_state padded a short current-battle-work block")


def audit_battle_blocked_city_restore_080aa790_080414ec() -> None:
    def set_city_flags56(city: Any, flags: int) -> None:
        raw = bytearray(bytes(getattr(city, "gba_runtime_raw_record", b"")))
        if len(raw) < 0x58:
            raise AssertionError("blocked-city fixture requires a full city runtime record")
        raw[0x56:0x58] = (int(flags) & 0xFFFF).to_bytes(2, "little")
        city.gba_runtime_raw_record = bytes(raw)

    for flags, expected in (
        (0x0000, 0),
        (0x0100, 1),
        (0x0200, 1),
        (0x0300, 1),
        (0x0400, 0),
    ):
        raw = bytearray(0x58)
        raw[0x56:0x58] = int(flags).to_bytes(2, "little")
        city = SimpleNamespace(id=7, gba_runtime_raw_record=bytes(raw))
        actual = commands_module.gba_city_blocked_test_080aa790(city)
        if actual != expected:
            raise AssertionError(
                f"0x080AA790 flags +0x56=0x{flags:04X} mismatch: {actual} != {expected}"
            )
    if commands_module.gba_city_blocked_test_080aa790(SimpleNamespace(id=0xFF)) != 1:
        raise AssertionError("0x080AA790 city-id 0xFF sentinel did not return one")

    direct_fx = _new_fixture()
    direct_state = direct_fx.state
    direct_battle = direct_fx.battle
    city_id = int(direct_battle.current_battle_city_id)
    target_city = direct_state.get_city(city_id)
    before_city = bytes([0xA5]) * 0x64
    direct_battle.gba_current_city_work_raw = before_city
    direct_state.gba_last_battle_current_city_work = before_city
    saved_row = bytearray(((index * 37) + 7) & 0xFF for index in range(0x64))
    saved_row[0x0C] = 0x16
    saved_row[0x0D] = 4
    saved_row[0x0E] = 5
    saved_row[0x0F] = 6
    saved_row[0x10] = 1
    saved_row[0x11] = 0x77
    saved_row[0x12:0x14] = (0x00C0).to_bytes(2, "little")
    saved_row = bytes(saved_row)
    table = bytearray(bytes(direct_state.gba_last_per_city_work_table_raw))
    if len(table) != 43 * 0x64:
        raise AssertionError("blocked-city fixture saved city-work table size mismatch")
    row_start = city_id * 0x64
    table[row_start:row_start + 0x64] = saved_row
    direct_state.gba_last_per_city_work_table_raw = bytes(table)
    target_city.gba_saved_city_work_raw = saved_row
    target_city.gba_saved_city_work_flags = int(saved_row[0x0B])
    target_city.gba_saved_city_work_map_class = int(saved_row[0x0C])
    target_city.gba_saved_city_work_weather = int(saved_row[0x0D])
    target_city.gba_saved_city_work_weather_lock_counter = int(saved_row[0x0E])
    target_city.gba_saved_city_work_wind_lock_counter = int(saved_row[0x0F])
    target_city.gba_saved_city_work_mode_flag = int(saved_row[0x10])
    target_city.gba_saved_city_work_env_flags = int.from_bytes(saved_row[0x12:0x14], "little")

    untouched_before = {
        "saved_table": bytes(direct_state.gba_last_per_city_work_table_raw),
        "current_battle": bytes(direct_battle.gba_current_battle_work_raw),
        "terrain_raw": bytes(direct_battle.terrain_raw_layer),
        "terrain_low": bytes(direct_battle.terrain_low_layer),
        "terrain_high": bytes(direct_battle.terrain_high_layer),
        "runtime_a": bytes(direct_state.gba_officer_runtime_a_table_raw),
        "runtime_b": bytes(direct_state.gba_officer_runtime_b_table_raw),
        "global": bytes(direct_state.gba_global_02013500_raw),
        "positions": tuple(
            (int(unit.officer_id), int(unit.x), int(unit.y))
            for unit in list(direct_battle.units)
        ),
        "route_score_grid": tuple(direct_battle.route_score_grid),
        "route_reverse_dir_buffer": tuple(direct_battle.route_reverse_dir_buffer),
    }
    direct = commands_module.gba_battle_restore_current_city_work_080414ec(
        direct_state,
        direct_battle,
        city_id,
    )
    copy_trace = dict(direct.get("copy_trace", {}) or {})
    forward_trace = dict(copy_trace.get("lower_trace", {}) or {})
    dma_trace = dict(forward_trace.get("lower_trace", {}) or {})
    expected_changed = tuple(
        index for index, pair in enumerate(zip(before_city, saved_row))
        if pair[0] != pair[1]
    )
    if (
        bytes(direct.get("current_city_work_raw", b"")) != saved_row
        or bytes(direct_battle.gba_current_city_work_raw) != saved_row
        or bytes(direct_state.gba_last_battle_current_city_work) != saved_row
        or tuple(direct.get("changed_offsets", ())) != expected_changed
        or tuple(direct.get("rng_calls", ())) != ()
        or str(direct.get("return_semantics", "")) != "saved_lr_epilogue_no_semantic_value"
        or int(copy_trace.get("source_addr", 0)) != 0x0201A9A4 + city_id * 0x64
        or int(copy_trace.get("dest_addr", 0)) != 0x0200F3EC
        or int(copy_trace.get("byte_count_u16", 0)) != 0x64
        or str(copy_trace.get("branch", "")) != "forward_copy_source_above_dest"
        or str(forward_trace.get("branch", "")) != "dma3_halfword_copy"
        or int(dma_trace.get("dma_control", 0)) != 0x80000032
        or int(dma_trace.get("dma_halfword_count", 0)) != 50
    ):
        raise AssertionError(f"0x080414EC direct copy/DMA trace mismatch: {direct}")
    untouched_after = {
        "saved_table": bytes(direct_state.gba_last_per_city_work_table_raw),
        "current_battle": bytes(direct_battle.gba_current_battle_work_raw),
        "terrain_raw": bytes(direct_battle.terrain_raw_layer),
        "terrain_low": bytes(direct_battle.terrain_low_layer),
        "terrain_high": bytes(direct_battle.terrain_high_layer),
        "runtime_a": bytes(direct_state.gba_officer_runtime_a_table_raw),
        "runtime_b": bytes(direct_state.gba_officer_runtime_b_table_raw),
        "global": bytes(direct_state.gba_global_02013500_raw),
        "positions": tuple(
            (int(unit.officer_id), int(unit.x), int(unit.y))
            for unit in list(direct_battle.units)
        ),
        "route_score_grid": tuple(direct_battle.route_score_grid),
        "route_reverse_dir_buffer": tuple(direct_battle.route_reverse_dir_buffer),
    }
    if untouched_after != untouched_before:
        raise AssertionError("0x080414EC changed state outside the current-city work block")
    if (
        int(direct_battle.terrain_map_class) != 0x16
        or int(direct_battle.weather) != 4
        or int(direct_battle.weather_lock_turns) != 5
        or int(direct_battle.wind_lock_turns) != 6
        or not bool(direct_battle.weather_locked)
        or not bool(direct_battle.wind_locked)
        or int(direct_battle.gate_state_0200f3ec11) != 0x77
    ):
        raise AssertionError("0x080414EC did not hydrate current-city field projections")

    strict_before = bytes(direct_battle.gba_current_city_work_raw)
    direct_state.gba_last_per_city_work_table_raw = b""
    try:
        commands_module.gba_battle_restore_current_city_work_080414ec(
            direct_state,
            direct_battle,
            city_id,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x080414EC synthesized a missing saved city-work table")
    if bytes(direct_battle.gba_current_city_work_raw) != strict_before:
        raise AssertionError("0x080414EC missing-table failure mutated current-city work")

    for blocked_flags in (0x0100, 0x0200, 0x0300):
        fx = _new_fixture()
        battle = fx.battle
        state = fx.state
        city_id = int(battle.current_battle_city_id)
        target_city = state.get_city(city_id)
        set_city_flags56(target_city, blocked_flags)
        state.runtime_flags_02013500 = int(state.runtime_flags_02013500) & ~0x20
        current_before = bytes([0xA5]) * 0x64
        battle.gba_current_city_work_raw = current_before
        state.gba_last_battle_current_city_work = current_before
        saved = bytearray(((index * 11) + blocked_flags // 0x100) & 0xFF for index in range(0x64))
        saved[0x0C] = 0x16
        saved[0x0D] = 3
        saved[0x0E] = 2
        saved[0x0F] = 1
        saved[0x10] = 1
        saved[0x11] = 0x66
        saved[0x12:0x14] = (0x0040).to_bytes(2, "little")
        saved = bytes(saved)
        table = bytearray(bytes(state.gba_last_per_city_work_table_raw))
        start = city_id * 0x64
        table[start:start + 0x64] = saved
        state.gba_last_per_city_work_table_raw = bytes(table)
        target_city.gba_saved_city_work_raw = saved
        table_before = bytes(table)
        terrain_before = (
            bytes(battle.terrain_raw_layer),
            bytes(battle.terrain_low_layer),
            bytes(battle.terrain_high_layer),
        )
        route_before = (tuple(battle.route_score_grid), tuple(battle.route_reverse_dir_buffer))
        seq = _SeqRng((4, 2))
        entry = commands_module.gba_battle_scene_fresh_work_entry_0804aa38(
            state,
            battle,
            target_city,
            rng_like=seq,
        )
        fresh = dict(entry.get("current_work_fresh_init", {}) or {})
        restore = dict(entry.get("blocked_city_restore", {}) or {})
        if (
            seq._index != 2
            or tuple(int(row[1]) for row in tuple(entry.get("rng_calls", ()) or ())) != (6, 3)
            or not bool(entry.get("current_city_blocked_080aa790"))
            or int(restore.get("restore_addr", 0)) != 0x080414EC
            or int(restore.get("source_addr", 0)) != 0x0201A9A4 + city_id * 0x64
            or bytes(entry.get("current_city_work_raw", b"")) != saved
            or int(entry.get("new_weather", -1)) != 3
            or int(entry.get("gate_state", -1)) != 0x66
            or str(entry.get("gate_source", "")) != "0x0201A9A4 saved city-work +0x11"
            or not bool(fresh.get("occupancy_rebuild_called"))
            or bool(fresh.get("deployment_replay_08047770"))
            or not tuple(fresh.get("occupancy_rebuild_writes", ()) or ())
            or tuple(fresh.get("deployment_writes", ()) or ())
            or bytes(state.gba_last_per_city_work_table_raw) != table_before
            or int(bytes(battle.gba_current_battle_work_raw)[0x07]) != city_id
        ):
            raise AssertionError(
                f"0x0804AA38 blocked flags 0x{blocked_flags:04X} integration mismatch: {entry}"
            )
        terrain_after = (
            bytes(battle.terrain_raw_layer),
            bytes(battle.terrain_low_layer),
            bytes(battle.terrain_high_layer),
        )
        route_after = (tuple(battle.route_score_grid), tuple(battle.route_reverse_dir_buffer))
        if terrain_after != terrain_before or route_after != route_before:
            raise AssertionError("0x080414EC -> 0x080476C0 changed terrain or route work")

    ordinary = _new_fixture()
    ordinary_city = ordinary.state.get_city(int(ordinary.battle.current_battle_city_id))
    set_city_flags56(ordinary_city, 0)
    ordinary.state.runtime_flags_02013500 = int(ordinary.state.runtime_flags_02013500) & ~0x20
    ordinary_seq = _SeqRng((4, 2, 1))
    ordinary_entry = commands_module.gba_battle_scene_fresh_work_entry_0804aa38(
        ordinary.state,
        ordinary.battle,
        ordinary_city,
        rng_like=ordinary_seq,
    )
    ordinary_fresh = dict(ordinary_entry.get("current_work_fresh_init", {}) or {})
    if (
        ordinary_seq._index != 3
        or tuple(int(row[1]) for row in tuple(ordinary_entry.get("rng_calls", ()) or ())) != (5, 6, 3)
        or bool(ordinary_entry.get("current_city_blocked_080aa790"))
        or ordinary_entry.get("blocked_city_restore") is not None
        or bool(ordinary_fresh.get("occupancy_rebuild_called"))
        or not bool(ordinary_fresh.get("deployment_replay_08047770"))
    ):
        raise AssertionError(f"0x0804AA38 ordinary branch drifted: {ordinary_entry}")

    resume = _new_fixture()
    resume_city = resume.state.get_city(int(resume.battle.current_battle_city_id))
    set_city_flags56(resume_city, 0x0300)
    resume.state.runtime_flags_02013500 = int(resume.state.runtime_flags_02013500) | 0x20
    resume_city_before = bytes(resume.battle.gba_current_city_work_raw)
    resume_battle_before = bytes(resume.battle.gba_current_battle_work_raw)
    resume_seq = _SeqRng(())
    resume_entry = commands_module.gba_battle_scene_fresh_work_entry_0804aa38(
        resume.state,
        resume.battle,
        resume_city,
        rng_like=resume_seq,
    )
    if (
        resume_seq._index != 0
        or not bool(resume_entry.get("resume_path"))
        or bool(resume_entry.get("fresh_init_called"))
        or tuple(resume_entry.get("rng_calls", ()) or ())
        or bytes(resume.battle.gba_current_city_work_raw) != resume_city_before
        or bytes(resume.battle.gba_current_battle_work_raw) != resume_battle_before
    ):
        raise AssertionError(f"0x0804AA38 bit20 resume branch drifted: {resume_entry}")


def audit_battle_init_active_writeback_080bb660_080bb7c8() -> None:
    descriptor_cases = (
        ((0, 3, 0, 1, 0), 0x0A80),
        ((0, 3, 1, 1, 0), 0x0E80),
        ((0, 0, 0, 0, 0), 0x1AB0),
        ((0, 0, 1, 0, 0), 0x1EB0),
        ((0, 0, 0, 1, 0), 0x1A80),
        ((0, 0, 0, 1, 1), 0x1AB0),
        ((5, 3, 0, 1, 0), 0x4AE0),
        ((5, 3, 1, 1, 0), 0x4EE0),
    )
    for args, expected in descriptor_cases:
        unit, battle_class, side, mode_flag, fd20 = args
        actual = battle_init_module.gba_battle_packed_placement_descriptor(
            unit,
            battle_class,
            side_flag=side,
            current_city_work_mode_flag=mode_flag,
            fd20_flag=fd20,
        )
        if int(actual) != int(expected):
            raise AssertionError(
                f'0x080BA194 descriptor {args} mismatch: '
                f'{int(actual):#06x} != {int(expected):#06x}'
            )

    insert_raw = bytearray(battle_init_module.GBA_BATTLE_INIT_WORK_SIZE)
    first_off = battle_init_module.gba_battle_init_entry_offset(0)
    second_off = battle_init_module.gba_battle_init_entry_offset(1)
    insert_raw[first_off + 0x08:first_off + 0x0A] = (99).to_bytes(2, 'little')
    insert_raw[first_off + 0x0A:first_off + 0x0C] = (1).to_bytes(2, 'little')
    inserted = battle_init_module.gba_battle_init_entry_insert_by_officer_080bb178(
        insert_raw,
        16,
        unit_type_code=0,
        battle_class=3,
        current_city_work_mode_flag=1,
        fd20_flag=0,
    )
    inserted_raw = bytes(inserted['raw'])
    active_read = (
        battle_init_module.gba_battle_init_entry_active_read_by_officer_080bb5f4(
            inserted_raw,
            16,
        )
    )
    if (
        int(inserted.get('matched_slot', -1)) != 1
        or int.from_bytes(inserted_raw[second_off + 0x02:second_off + 0x04], 'little')
        != 0x0A80
        or int.from_bytes(inserted_raw[second_off + 0x04:second_off + 0x08], 'little')
        != 0
        or int.from_bytes(inserted_raw[second_off + 0x08:second_off + 0x0A], 'little')
        != 16
        or int(active_read.get('matched_slot', -1)) != 1
        or int(active_read.get('active_value', -1)) != 0
    ):
        raise AssertionError(
            f'0x080BB178/0x080BB5F4 first-empty init replay mismatch: '
            f'{inserted} / {active_read}'
        )

    one_hot_expected = (
        (0xC000, 0x0000, 0x0000, 0x000C, 0x0000),
        (0x3000, 0x0000, 0x0000, 0x0003, 0x0000),
        (0x0C00, 0x0000, 0x0000, 0xC000, 0x0000),
        (0x0300, 0x0000, 0x0000, 0x3000, 0x0000),
        (0x0000, 0x00C0, 0x0000, 0x0C00, 0x0000),
        (0x0000, 0x0030, 0x0000, 0x0300, 0x0000),
        (0x0000, 0x000C, 0x0000, 0x0000, 0x00C0),
        (0x0000, 0x0003, 0x0000, 0x0000, 0x0030),
        (0x0000, 0xC000, 0x0000, 0x0000, 0x000C),
        (0x0000, 0x3000, 0x0000, 0x0000, 0x0003),
        (0x0000, 0x0C00, 0x0000, 0x0000, 0xC000),
        (0x0000, 0x0300, 0x0000, 0x0000, 0x3000),
        (0x0000, 0x0000, 0x00C0, 0x0000, 0x0C00),
        (0x0000, 0x0000, 0x0030, 0x0000, 0x0300),
        (0x0000, 0x0000, 0x000C, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x0003, 0x0000, 0x0000),
        (0x0000, 0x0000, 0xC000, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x3000, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x0C00, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x0300, 0x0000, 0x0000),
        (0x0000, 0x0000, 0x0000, 0x00C0, 0x0000),
        (0x0000, 0x0000, 0x0000, 0x0030, 0x0000),
    )
    for active_slot, expected in enumerate(one_hot_expected):
        raw = bytearray(battle_init_module.GBA_BATTLE_INIT_WORK_SIZE)
        off = battle_init_module.gba_battle_init_entry_offset(active_slot)
        raw[off + 0x0A:off + 0x0C] = (1).to_bytes(2, "little")
        rebuilt = battle_init_module.gba_battle_init_active_summary_rebuild(raw)
        if tuple(rebuilt.get("summary_after", ())) != expected:
            raise AssertionError(
                f"0x080BB7C8 one-hot slot {active_slot} mismatch: "
                f"{rebuilt.get('summary_after')} != {expected}"
            )
    raw = bytearray(battle_init_module.GBA_BATTLE_INIT_WORK_SIZE)
    raw[0x04:0x0E] = bytes.fromhex("a5a55a5a3412dcfeefbe")
    for slot in range(battle_init_module.GBA_BATTLE_INIT_ENTRY_COUNT):
        off = battle_init_module.gba_battle_init_entry_offset(slot)
        raw[off + 0x0A:off + 0x0C] = (1).to_bytes(2, "little")
    rebuilt = battle_init_module.gba_battle_init_active_summary_rebuild(raw)
    if tuple(rebuilt.get("summary_after", ())) != (0xFFA5, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF):
        raise AssertionError(f"0x080BB7C8 all-active/preserved-low-byte mismatch: {rebuilt}")
    copy_call = dict(rebuilt.get("copy_call", {}) or {})
    if tuple(copy_call.get("args", ())) != (1, 0x10, 0xFFFF, 4, 0x020221FC):
        raise AssertionError(f"0x08001BD8 aggregate copy arguments mismatch: {copy_call}")
    try:
        battle_init_module.gba_battle_init_active_summary_rebuild(
            bytes(battle_init_module.GBA_BATTLE_INIT_WORK_SIZE - 1)
        )
    except ValueError:
        pass
    else:
        raise AssertionError("short init-work raw was padded or accepted")

    fx = _new_fixture(attacker_count=2, defender_count=2)
    first, first_unit = fx.attackers[0]
    second, second_unit = fx.attackers[1]

    def active_for(officer_id: int) -> int:
        raw_now = bytes(getattr(fx.battle, "battle_template_init_block", b"") or b"")
        rows = battle_init_module.decode_gba_battle_init_work_block(raw_now)
        found = [row for row in rows if int(row.officer_id) == int(officer_id)]
        if len(found) != 1:
            raise AssertionError(f"init entry lookup for officer {officer_id} returned {len(found)} rows")
        return int(found[0].active_or_materialized_flag)

    cleared = battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, int(first.id), active=False,
    )
    if active_for(first.id) != 0 or int(cleared.get("runner_addr", 0)) != 0x080BB714:
        raise AssertionError(f"0x080BB714 did not clear the real entry: {cleared}")
    guarded = battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state,
        fx.battle,
        int(first.id),
        active=True,
        guard_0805c290=True,
    )
    if active_for(first.id) != 0 or guarded.get("blocked_by") != "linked_root_status_0x0805c290":
        raise AssertionError(f"0x080BA424 0x0805C290 guard mismatch: {guarded}")
    guarded = battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state,
        fx.battle,
        int(first.id),
        active=True,
        guard_0805c3f0=True,
    )
    if active_for(first.id) != 0 or guarded.get("blocked_by") != "linked_root_status_0x0805c3f0":
        raise AssertionError(f"0x080BA424 0x0805C3F0 guard mismatch: {guarded}")
    activated = battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, int(first.id), active=True,
    )
    if active_for(first.id) != 1 or int(activated.get("runner_addr", 0)) != 0x080BB660:
        raise AssertionError(f"0x080BB660 did not activate the real entry: {activated}")
    real_before_missing = tuple(
        int(row.active_or_materialized_flag)
        for row in battle_init_module.decode_gba_battle_init_work_block(
            bytes(getattr(fx.battle, "battle_template_init_block", b"") or b"")
        )
    )
    missing = battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, 0xFFFE, active=False,
    )
    real_after_missing = tuple(
        int(row.active_or_materialized_flag)
        for row in battle_init_module.decode_gba_battle_init_work_block(
            bytes(getattr(fx.battle, "battle_template_init_block", b"") or b"")
        )
    )
    raw_after_missing = bytes(getattr(fx.battle, "battle_template_init_block", b"") or b"")
    sentinel_id = int.from_bytes(
        raw_after_missing[
            battle_init_module.GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET:
            battle_init_module.GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET + 2
        ],
        "little",
    )
    if (
        bool(missing.get("real_entry", True))
        or missing.get("blocked_by") != "sentinel_match_0x080baf44"
        or real_before_missing != real_after_missing
        or sentinel_id != 0xFFFE
    ):
        raise AssertionError(f"missing-officer sentinel no-op mismatch: {missing}")
    if bytes(fx.state.gba_last_battle_init_block_raw) != raw_after_missing:
        raise AssertionError("GameState/BattleState init-work raw mirrors diverged after active write")
    diverged = bytearray(raw_after_missing)
    diverged[0x200] ^= 0x01
    fx.state.gba_last_battle_init_block_raw = bytes(diverged)
    try:
        battle_init_module.gba_battle_apply_init_active_summary_rebuild(fx.state, fx.battle)
    except ValueError:
        pass
    else:
        raise AssertionError("diverged GameState/BattleState init-work mirrors selected a fallback source")
    fx.state.gba_last_battle_init_block_raw = raw_after_missing

    for officer, unit in fx.attackers:
        officer.entry_battle_class = 0
        officer.battle_entry_battle_class = 0
        unit.entry_battle_class = 0
        unit.battle_entry_battle_class = 0
        officer.linked_root_officer_id = int(officer.id)
        unit.linked_root_officer_id = int(officer.id)
        officer.battle_status_flags = 0
        unit.battle_status_flags = 0
    first.battle_runtime_mode_next_officer_id = int(second.id)
    first_unit.mode_next_officer_id = int(second.id)
    second.battle_runtime_mode_next_officer_id = -1
    second_unit.mode_next_officer_id = -1
    first.battle_runtime_b16 = 8
    first_unit.runtime_readiness_byte = 8
    second.battle_runtime_b16 = 0
    second_unit.runtime_readiness_byte = 0
    battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, int(first.id), active=False,
    )
    battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, int(second.id), active=False,
    )
    prefix = battle_loop_module._battle_ai_early_per_step_active_prefix_0804c818(
        fx.state, fx.battle, 0,
    )
    rows = tuple(prefix.get("scan_rows", ()) or ())
    if int(prefix.get("gate_addr", 0)) != 0x0804C818 or len(rows) != 2:
        raise AssertionError(f"0x0804C818 active-prefix scan mismatch: {prefix}")
    if active_for(first.id) != 1 or active_for(second.id) != 0:
        raise AssertionError(f"0x0804C818 readiness-to-active bridge mismatch: {prefix}")
    if not bool(rows[0].get("active_set_called", False)) or bool(rows[1].get("active_set_called", False)):
        raise AssertionError(f"0x0804C818 readiness branch record mismatch: {rows}")

    actions: list[dict[str, Any]] = []
    battle_loop_module._execute_actor_turn(
        fx.state, fx.battle, first, first_unit, 0, 1, actions,
    )
    tail = dict(getattr(fx.battle, "last_action_init_entry_active_tail", {}) or {})
    if active_for(first.id) != 0:
        raise AssertionError(f"0x08023354 shared action-end did not clear init active: {tail}")
    if (
        int(tail.get("active_clear_addr", 0)) != 0x080BB714
        or int(tail.get("summary_rebuild_addr", 0)) != 0x080BB7C8
    ):
        raise AssertionError(f"shared action-end active tail addresses mismatch: {tail}")


def audit_battle_early_gate_input_and_delegate_0804c818() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    first, first_unit = fx.attackers[0]
    second, second_unit = fx.attackers[1]
    for officer, unit in fx.attackers:
        officer.entry_battle_class = 0
        officer.battle_entry_battle_class = 0
        unit.entry_battle_class = 0
        unit.battle_entry_battle_class = 0
        officer.linked_root_officer_id = int(officer.id)
        unit.linked_root_officer_id = int(officer.id)
        officer.battle_status_flags = 0
        unit.battle_status_flags = 0
        officer.battle_runtime_b16 = 8
        unit.runtime_readiness_byte = 8
    first.battle_runtime_mode_next_officer_id = int(second.id)
    first_unit.mode_next_officer_id = int(second.id)
    second.battle_runtime_mode_next_officer_id = -1
    second_unit.mode_next_officer_id = -1

    def align_flags(officer: Any, unit: Any, value: int) -> None:
        value_i = int(value) & 0xFFFF
        officer.battle_runtime_flags1a = value_i
        unit.battle_runtime_flags1a = value_i
        record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
        if len(record) < 0x1C:
            raise AssertionError("runtime-B officer record fixture is truncated")
        record[0x1A:0x1C] = value_i.to_bytes(2, "little")
        officer.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b""))
        if table:
            start = (int(officer.id) - 1) * 0x1C + 0x1A
            if start < 0 or start + 2 > len(table):
                raise AssertionError("runtime-B state table fixture cannot address officer")
            table[start:start + 2] = value_i.to_bytes(2, "little")
            fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    # 0x0805BE58(member, 0) must resolve member -> linked root and touch only
    # root runtime-B +0x1A.  This mirrors the Unicorn before/after probe.
    first_flags = 0x1250
    member_flags = 0x7777
    align_flags(first, first_unit, first_flags)
    align_flags(second, second_unit, member_flags)
    second.linked_root_officer_id = int(first.id)
    second_unit.linked_root_officer_id = int(first.id)
    table_before = bytes(fx.state.gba_officer_runtime_b_table_raw)
    member_record_before = bytes(second.gba_runtime_b_raw_record)
    write = battle_loop_module._battle_ai_set_linked_root_delegated_0805be58(
        fx.state, fx.battle, second, second_unit, 0,
    )
    if int(write.get("root_officer_id", -1)) != int(first.id):
        raise AssertionError(f"0x0805BE58 did not resolve linked root: {write}")
    if int(first.battle_runtime_flags1a) != 0x1240:
        raise AssertionError(f"0x0805BE58 clear result mismatch: {write}")
    if int(second.battle_runtime_flags1a) != member_flags:
        raise AssertionError(f"0x0805BE58 modified member runtime-B instead of root: {write}")
    if bytes(second.gba_runtime_b_raw_record) != member_record_before:
        raise AssertionError("0x0805BE58 modified member runtime-B raw record")
    table_after = bytes(fx.state.gba_officer_runtime_b_table_raw)
    changed = tuple(index for index, pair in enumerate(zip(table_before, table_after)) if pair[0] != pair[1])
    expected_changed = ((int(first.id) - 1) * 0x1C + 0x1A,)
    if changed != expected_changed:
        raise AssertionError(f"0x0805BE58 runtime-B table diff mismatch: {changed} != {expected_changed}")
    set_write = battle_loop_module._battle_ai_set_linked_root_delegated_0805be58(
        fx.state, fx.battle, second, second_unit, 1,
    )
    if int(first.battle_runtime_flags1a) != 0x1250 or not bool(set_write.get("after_value", False)):
        raise AssertionError(f"0x0805BE58 set result mismatch: {set_write}")

    second.linked_root_officer_id = int(second.id)
    second_unit.linked_root_officer_id = int(second.id)
    align_flags(first, first_unit, 0x0118)
    align_flags(second, second_unit, 0x0218)

    attacker_force = int(fx.battle.attacker_force_id)
    defender_force = int(fx.battle.defender_force_id)
    force_flag_count = max(attacker_force, defender_force) + 1
    human_flags = [0] * force_flag_count
    human_flags[attacker_force] = 1
    fx.state.active_force_id = defender_force
    human_gate = battle_loop_module._battle_ai_current_officer_gate_0805c5dc(
        fx.state,
        fx.battle,
        first,
        human_force_flags_0201351d=human_flags,
    )
    if not bool(human_gate.get("value", False)):
        raise AssertionError(f"0x0805C5DC ignored exact force human flag: {human_gate}")
    if "active_force" in str(human_gate.get("source", "")):
        raise AssertionError(f"0x0805C5DC retained active-force approximation: {human_gate}")
    global_raw_before = bytes(fx.state.gba_global_02013500_raw)
    global_raw = bytearray(global_raw_before)
    global_raw[0x1D + attacker_force] = 1
    fx.state.gba_global_02013500_raw = bytes(global_raw)
    raw_human_gate = battle_loop_module._battle_ai_current_officer_gate_0805c5dc(
        fx.state, fx.battle, first,
    )
    fx.state.gba_global_02013500_raw = global_raw_before
    if not bool(raw_human_gate.get("value", False)):
        raise AssertionError(f"0x0805C5DC did not read 0x0201351D+force raw byte: {raw_human_gate}")
    if dict(raw_human_gate.get("force_human_flag_080615d0", {}) or {}).get("read_addr") != 0x0201351D + attacker_force:
        raise AssertionError(f"0x080615D0 raw read address mismatch: {raw_human_gate}")

    empty_mode = battle_loop_module._battle_ai_all_delegated_0804c534(fx.state, fx.battle, 2)
    if not bool(empty_mode.get("value", False)) or not bool(empty_mode.get("empty_ring_returns_one", False)):
        raise AssertionError(f"0x0804C534 empty mode did not return one: {empty_mode}")

    align_flags(first, first_unit, 0x0108)
    align_flags(second, second_unit, 0x0218)
    partial = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=human_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(),
        delegate_prompt_result_080b00d8=None,
        player_gate_result_0804c3fc=1,
        auto_runner_result_08023780=None,
    )
    if bool(dict(partial.get("all_delegated_0804c534", {}) or {}).get("value", True)):
        raise AssertionError(f"0x0804C534 partial-delegation branch mismatch: {partial}")
    if dict(partial.get("delegate_cancel_window_0804c594", {}) or {}):
        raise AssertionError(f"partial-delegation branch incorrectly opened 0x0804C594: {partial}")
    align_flags(first, first_unit, 0x0118)
    align_flags(second, second_unit, 0x0218)

    # A non-human first officer dispatches immediately when 0x0200FD28 is zero.
    nonhuman_flags = [0] * force_flag_count
    early_auto = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=nonhuman_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(),
        delegate_prompt_result_080b00d8=None,
        player_gate_result_0804c3fc=None,
        auto_runner_result_08023780=0x1234,
    )
    if int(early_auto.get("return_value", -1)) != 0x1234:
        raise AssertionError(f"0x0804C818 work-zero auto dispatch mismatch: {early_auto}")
    if tuple(early_auto.get("raw_input_codes_consumed_0807f5f0", ())) != ():
        raise AssertionError(f"0x0804C818 work-zero branch consumed input: {early_auto}")

    chord_miss = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=nonhuman_flags,
        work_0200fd28_u16=1,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(0x0308,),
        delegate_prompt_result_080b00d8=None,
        player_gate_result_0804c3fc=None,
        auto_runner_result_08023780=7,
    )
    if tuple(chord_miss.get("raw_input_codes_consumed_0807f5f0", ())) != (0x0308,):
        raise AssertionError(f"0x0804C818 chord mismatch poll trace mismatch: {chord_miss}")

    # Human mode + all delegated: B accepts the timed window, but a zero
    # 0x080B00D8 result leaves both root bits intact.
    prompt_reject = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=human_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(0, 2),
        delegate_prompt_result_080b00d8=0,
        player_gate_result_0804c3fc=1,
        auto_runner_result_08023780=None,
    )
    if int(prompt_reject.get("return_value", -1)) != 1:
        raise AssertionError(f"0x0804C818 player nonzero return bridge mismatch: {prompt_reject}")
    if not bool(int(first.battle_runtime_flags1a) & 0x10) or not bool(int(second.battle_runtime_flags1a) & 0x10):
        raise AssertionError(f"0x080B00D8 zero incorrectly cleared delegation: {prompt_reject}")

    # A held during entry is consumed until release.  Tick 0 advances one
    # frame, tick 1 sees exact B; nonzero prompt then clears every mode-ring
    # root through 0x0805BE58.
    prompt_accept = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=human_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(1, 0, 0, 2),
        delegate_prompt_result_080b00d8=1,
        player_gate_result_0804c3fc=0,
        auto_runner_result_08023780=9,
    )
    if int(prompt_accept.get("return_value", -1)) != 9:
        raise AssertionError(f"0x0804C818 player-zero auto return bridge mismatch: {prompt_accept}")
    window = dict(prompt_accept.get("delegate_cancel_window_0804c594", {}) or {})
    if tuple(window.get("initial_a_release_polls", ())) != (1, 0):
        raise AssertionError(f"0x0804C594 A-release loop mismatch: {window}")
    if tuple(window.get("tick_polls", ())) != (0, 2) or int(window.get("frame_advance_count_08036544", -1)) != 1:
        raise AssertionError(f"0x0804C594 B acceptance timing mismatch: {window}")
    if int(first.battle_runtime_flags1a) & 0x10 or int(second.battle_runtime_flags1a) & 0x10:
        raise AssertionError(f"0x0805BE58 mode-ring clear did not apply: {prompt_accept}")
    clear_writes = tuple(prompt_accept.get("delegate_clear_writes_0805be58", ()) or ())
    if tuple(int(row.get("root_officer_id", -1)) for row in clear_writes) != (int(first.id), int(second.id)):
        raise AssertionError(f"0x0804C818 delegate-clear order mismatch: {clear_writes}")

    # A exact rejects; global bit 0x20 suppresses the whole delegate window.
    align_flags(first, first_unit, 0x0118)
    align_flags(second, second_unit, 0x0218)
    a_reject = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=human_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(0, 1),
        delegate_prompt_result_080b00d8=None,
        player_gate_result_0804c3fc=1,
        auto_runner_result_08023780=None,
    )
    if dict(a_reject.get("delegate_cancel_window_0804c594", {}) or {}).get("end_reason") != "a_exact_reject":
        raise AssertionError(f"0x0804C594 A rejection mismatch: {a_reject}")
    suppressed = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=human_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0x20,
        raw_input_codes_0807f5f0=(),
        delegate_prompt_result_080b00d8=None,
        player_gate_result_0804c3fc=1,
        auto_runner_result_08023780=None,
    )
    if not bool(suppressed.get("delegate_gate_suppressed_by_bit_0x20", False)):
        raise AssertionError(f"0x02013500 bit 0x20 delegate suppression mismatch: {suppressed}")

    # Timeout polls ticks 0..300 inclusive and refreshes at 59,119,...,299.
    timeout = battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
        fx.state,
        fx.battle,
        0,
        human_force_flags_0201351d=human_flags,
        work_0200fd28_u16=0,
        global_flags_02013500_u32=0,
        raw_input_codes_0807f5f0=(0,) + (0,) * 301,
        delegate_prompt_result_080b00d8=None,
        player_gate_result_0804c3fc=1,
        auto_runner_result_08023780=None,
    )
    timeout_window = dict(timeout.get("delegate_cancel_window_0804c594", {}) or {})
    updates = tuple((int(row["tick"]), int(row["remaining"])) for row in timeout_window.get("countdown_updates", ()))
    if updates != ((59, 4), (119, 3), (179, 2), (239, 1), (299, 0)):
        raise AssertionError(f"0x0804C594 countdown refresh mismatch: {updates}")
    if len(tuple(timeout_window.get("tick_polls", ()))) != 301 or int(timeout_window.get("frame_advance_count_08036544", -1)) != 301:
        raise AssertionError(f"0x0804C594 timeout polling mismatch: {timeout_window}")

    # Missing/invalid native inputs must remain explicit failures, not UI or
    # command fallbacks.
    for label, kwargs in (
        ("input_exhausted", dict(raw_input_codes_0807f5f0=(0,), delegate_prompt_result_080b00d8=None, player_gate_result_0804c3fc=1)),
        ("invalid_raw", dict(raw_input_codes_0807f5f0=(0x400,), delegate_prompt_result_080b00d8=None, player_gate_result_0804c3fc=1)),
        ("prompt_missing", dict(raw_input_codes_0807f5f0=(0, 2), delegate_prompt_result_080b00d8=None, player_gate_result_0804c3fc=1)),
    ):
        try:
            battle_loop_module.gba_battle_early_per_step_command_gate_0804c818(
                fx.state,
                fx.battle,
                0,
                human_force_flags_0201351d=human_flags,
                work_0200fd28_u16=0,
                global_flags_02013500_u32=0,
                auto_runner_result_08023780=None,
                **kwargs,
            )
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x0804C818 {label} selected a fallback")


def audit_battle_player_entry_selection_end_all_08040340_0804c3fc() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    first, first_unit = fx.attackers[0]
    second, second_unit = fx.attackers[1]
    roots = ((first, first_unit), (second, second_unit))

    for officer, unit in roots:
        officer.entry_battle_class = 0
        officer.battle_entry_battle_class = 0
        unit.entry_battle_class = 0
        unit.battle_entry_battle_class = 0
        officer.linked_root_officer_id = int(officer.id)
        unit.linked_root_officer_id = int(officer.id)
        officer.battle_status_flags = 0
        unit.battle_status_flags = 0
    first.battle_runtime_mode_next_officer_id = int(second.id)
    first_unit.mode_next_officer_id = int(second.id)
    second.battle_runtime_mode_next_officer_id = -1
    second_unit.mode_next_officer_id = -1
    fx.battle.current_mode_byte = 0

    def align_runtime(officer: Any, unit: Any, *, readiness: int, flags: int) -> None:
        readiness_i = int(readiness) & 0xFF
        flags_i = int(flags) & 0xFFFF
        officer.battle_runtime_b16 = readiness_i
        unit.runtime_readiness_byte = readiness_i
        officer.battle_runtime_flags1a = flags_i
        unit.battle_runtime_flags1a = flags_i
        record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
        if len(record) < 0x1C:
            raise AssertionError("player-entry runtime-B officer record fixture is truncated")
        record[0x16] = readiness_i
        record[0x1A:0x1C] = flags_i.to_bytes(2, "little")
        officer.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b""))
        if not table:
            raise AssertionError("player-entry fixture lacks the runtime-B state table")
        start = (int(officer.id) - 1) * 0x1C
        if start < 0 or start + 0x1C > len(table):
            raise AssertionError("player-entry runtime-B state table cannot address officer")
        table[start + 0x16] = readiness_i
        table[start + 0x1A:start + 0x1C] = flags_i.to_bytes(2, "little")
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    def set_global_flags(value: int) -> None:
        value_i = int(value) & 0xFFFFFFFF
        raw = bytearray(bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b""))
        if len(raw) < 4:
            raise AssertionError("player-entry fixture lacks the 0x02013500 raw mirror")
        raw[:4] = value_i.to_bytes(4, "little")
        fx.state.gba_global_02013500_raw = bytes(raw)
        fx.state.runtime_flags_02013500 = value_i

    # 0x08040340: scan_mode 0 rejects delegated roots; scan_mode 1 ignores
    # only that bit while preserving readiness/root/status filters.
    align_runtime(first, first_unit, readiness=8, flags=0x0108)
    align_runtime(second, second_unit, readiness=9, flags=0x0108)
    eligible = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 0,
    )
    if int(eligible.get("return_value", -1)) != 0 or int(eligible.get("eligible_officer_id", -1)) != int(first.id):
        raise AssertionError(f"0x08040340 first eligible root mismatch: {eligible}")
    align_runtime(first, first_unit, readiness=8, flags=0x0118)
    delegated_then_second = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 0,
    )
    if int(delegated_then_second.get("eligible_officer_id", -1)) != int(second.id):
        raise AssertionError(f"0x08040340 did not continue after delegated first root: {delegated_then_second}")
    align_runtime(second, second_unit, readiness=9, flags=0x0118)
    player_none = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 0,
    )
    auto_any = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 1,
    )
    if int(player_none.get("return_value", -1)) != 1 or int(auto_any.get("return_value", -1)) != 0:
        raise AssertionError(f"0x08040340 scan_mode delegation split mismatch: {player_none} / {auto_any}")
    align_runtime(first, first_unit, readiness=0, flags=0x0108)
    align_runtime(second, second_unit, readiness=0, flags=0x0108)
    readiness_none = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 1,
    )
    if int(readiness_none.get("return_value", -1)) != 1:
        raise AssertionError(f"0x08040340 zero-readiness filter mismatch: {readiness_none}")
    align_runtime(first, first_unit, readiness=0, flags=0x0108)
    align_runtime(second, second_unit, readiness=9, flags=0x0108)
    second.linked_root_officer_id = int(first.id)
    second_unit.linked_root_officer_id = int(first.id)
    linked_member_none = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 1,
    )
    linked_rows = tuple(linked_member_none.get("scan_rows", ()) or ())
    if (
        int(linked_member_none.get("return_value", -1)) != 1
        or len(linked_rows) != 2
        or not bool(linked_rows[1].get("linked_root_active_head_0805bd98", False))
        or int(linked_rows[1].get("readiness_0805b044", -1)) != 0
    ):
        raise AssertionError(f"0x08040340 linked member did not inherit root bit/readiness: {linked_member_none}")
    second.linked_root_officer_id = int(second.id)
    second_unit.linked_root_officer_id = int(second.id)
    align_runtime(first, first_unit, readiness=8, flags=0x0908)
    align_runtime(second, second_unit, readiness=9, flags=0x2108)
    status_none = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 0, 1,
    )
    if int(status_none.get("return_value", -1)) != 1:
        raise AssertionError(f"0x08040340 status filters mismatch: {status_none}")
    empty_mode = battle_loop_module.gba_battle_current_mode_no_eligible_08040340(
        fx.state, fx.battle, 2, 0,
    )
    if int(empty_mode.get("return_value", -1)) != 1 or tuple(empty_mode.get("scan_rows", ())):
        raise AssertionError(f"0x08040340 empty mode ring mismatch: {empty_mode}")

    # 0x0804C088: hard rejects do not select; status reject consumes the
    # linked-root gauge and sets +0x1A bit 0x80 in decoded and raw mirrors.
    fx.battle.current_selected_officer_id = 0xFFFF
    align_runtime(first, first_unit, readiness=8, flags=0x0108)
    first.entry_battle_class = 1
    first.battle_entry_battle_class = 1
    first_unit.entry_battle_class = 1
    first_unit.battle_entry_battle_class = 1
    class_reject = battle_loop_module.gba_battle_validate_activate_selected_unit_0804c088(
        fx.state, fx.battle, int(first.id),
    )
    if int(class_reject.get("return_value", -1)) != 0:
        raise AssertionError(f"0x0804C088 class mismatch accepted: {class_reject}")
    first.entry_battle_class = 0
    first.battle_entry_battle_class = 0
    first_unit.entry_battle_class = 0
    first_unit.battle_entry_battle_class = 0
    align_runtime(first, first_unit, readiness=0, flags=0x0108)
    zero_reject = battle_loop_module.gba_battle_validate_activate_selected_unit_0804c088(
        fx.state, fx.battle, int(first.id),
    )
    if int(zero_reject.get("return_value", -1)) != 0:
        raise AssertionError(f"0x0804C088 zero readiness accepted: {zero_reject}")
    align_runtime(first, first_unit, readiness=8, flags=0x0118)
    delegated_reject = battle_loop_module.gba_battle_validate_activate_selected_unit_0804c088(
        fx.state, fx.battle, int(first.id),
    )
    if int(delegated_reject.get("return_value", -1)) != 0:
        raise AssertionError(f"0x0804C088 delegated unit accepted: {delegated_reject}")

    align_runtime(first, first_unit, readiness=8, flags=0x0908)
    runtime_b_before = bytes(fx.state.gba_officer_runtime_b_table_raw)
    status_reject = battle_loop_module.gba_battle_validate_activate_selected_unit_0804c088(
        fx.state, fx.battle, int(first.id),
    )
    runtime_b_after = bytes(fx.state.gba_officer_runtime_b_table_raw)
    changed = tuple(index for index, pair in enumerate(zip(runtime_b_before, runtime_b_after)) if pair[0] != pair[1])
    root_start = (int(first.id) - 1) * 0x1C
    if changed != (root_start + 0x16, root_start + 0x1A):
        raise AssertionError(f"0x0804C088 status reject runtime-B diff mismatch: {changed}")
    if int(first.battle_runtime_b16) != 0 or int(first.battle_runtime_flags1a) != 0x0988:
        raise AssertionError(f"0x0805C194 decoded write mismatch: {status_reject}")
    if int(dict(status_reject.get("message_event", {}) or {}).get("reason_code_u16", -1)) != 0x1F50:
        raise AssertionError(f"0x081E4790 bit-0x0800 reason mismatch: {status_reject}")
    if int(getattr(fx.battle, "current_selected_officer_id", -1)) != 0xFFFF:
        raise AssertionError(f"0x0804C088 status reject selected the unit: {status_reject}")

    align_runtime(first, first_unit, readiness=8, flags=0x2108)
    status_2000_reject = battle_loop_module.gba_battle_validate_activate_selected_unit_0804c088(
        fx.state, fx.battle, int(first.id),
    )
    if int(dict(status_2000_reject.get("message_event", {}) or {}).get("reason_code_u16", -1)) != 0x1F54:
        raise AssertionError(f"0x081E4790 bit-0x2000 reason mismatch: {status_2000_reject}")

    align_runtime(first, first_unit, readiness=8, flags=0x0128)
    bitmap = bytearray((GBA_BATTLE_CELL_COUNT + 7) // 8)
    cell_index = gba_battle_cell_index(int(first_unit.x), int(first_unit.y))
    bitmap[cell_index // 8] |= 1 << (cell_index % 8)
    fx.battle.battle_cell_bitmap = bitmap
    effect_accept = battle_loop_module.gba_battle_validate_activate_selected_unit_0804c088(
        fx.state, fx.battle, int(first.id),
    )
    if int(effect_accept.get("return_value", -1)) != 1:
        raise AssertionError(f"0x0804C088 current-cell effect rejected selection: {effect_accept}")
    if int(dict(effect_accept.get("message_event", {}) or {}).get("reason_code_u16", -1)) != 0x1F44:
        raise AssertionError(f"0x081E4794 head-active reason mismatch: {effect_accept}")
    if int(getattr(fx.battle, "current_selected_officer_id", -1)) != int(first.id):
        raise AssertionError(f"0x0200FA3C selected officer write mismatch: {effect_accept}")
    fx.battle.battle_cell_bitmap = bytearray((GBA_BATTLE_CELL_COUNT + 7) // 8)

    # 0x0804AF68: reject is a no-op; accept clears only non-delegated unit
    # readiness/active entries and performs one shared summary rebuild.
    align_runtime(first, first_unit, readiness=8, flags=0x0108)
    align_runtime(second, second_unit, readiness=9, flags=0x0118)
    battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, int(first.id), active=True,
    )
    battle_init_module.gba_battle_apply_init_entry_active_write(
        fx.state, fx.battle, int(second.id), active=True,
    )
    init_before_reject = bytes(fx.battle.battle_template_init_block)
    runtime_before_reject = bytes(fx.state.gba_officer_runtime_b_table_raw)
    reject = battle_loop_module.gba_battle_end_all_commands_0804af68(
        fx.state, fx.battle, confirm_result_080b0108=0,
    )
    if int(reject.get("return_value", -1)) != 0:
        raise AssertionError(f"0x0804AF68 confirmation reject mismatch: {reject}")
    if bytes(fx.battle.battle_template_init_block) != init_before_reject or bytes(fx.state.gba_officer_runtime_b_table_raw) != runtime_before_reject:
        raise AssertionError("0x0804AF68 reject mutated battle state")
    accept = battle_loop_module.gba_battle_end_all_commands_0804af68(
        fx.state, fx.battle, confirm_result_080b0108=1,
    )
    if int(accept.get("return_value", -1)) != 1 or int(first.battle_runtime_b16) != 0 or int(second.battle_runtime_b16) != 9:
        raise AssertionError(f"0x0804AF68 readiness apply mismatch: {accept}")
    active_by_id = {
        int(row.get("officer_id", 0)): int(row.get("active_or_materialized_flag", 0))
        for row in tuple(fx.battle.battle_template_init_entries or ())
    }
    if active_by_id.get(int(first.id)) != 0 or active_by_id.get(int(second.id)) != 1:
        raise AssertionError(f"0x0804AF68 active-entry apply mismatch: {active_by_id} / {accept}")
    runtime_after_accept = bytes(fx.state.gba_officer_runtime_b_table_raw)
    changed = tuple(index for index, pair in enumerate(zip(runtime_before_reject, runtime_after_accept)) if pair[0] != pair[1])
    if changed != (root_start + 0x16,):
        raise AssertionError(f"0x0804AF68 runtime-B table diff mismatch: {changed}")

    # 0x0804C3FC: bit 0x20 clears the exact 0x7020 family before cursor seed;
    # lower C200/BD8C returns remain explicit and missing input is rejected.
    align_runtime(first, first_unit, readiness=8, flags=0x0108)
    align_runtime(second, second_unit, readiness=9, flags=0x0118)
    set_global_flags(0x00007024)
    special = battle_loop_module.gba_battle_player_step_wrapper_0804c3fc(
        fx.state,
        fx.battle,
        cursor_seed_xy_0805f5b4=(4, 5),
        selected_unit_step_results_0804c200=(1,),
        target_resolution_results_0804bd8c=(1,),
        global_flags_after_c200_02013500=(),
    )
    if int(special.get("return_value", -1)) != 1 or int(fx.state.runtime_flags_02013500) != 4:
        raise AssertionError(f"0x0804C3FC bit-0x20 mask/target return mismatch: {special}")
    if tuple(dict(special.get("cursor_seed", {}) or {}).get("cursor_layer_calls_080b60d0", ())) != ():
        raise AssertionError(f"0x0804C3FC special cursor path called 0x080B60D0: {special}")
    set_global_flags(0)
    step_zero = battle_loop_module.gba_battle_player_step_wrapper_0804c3fc(
        fx.state,
        fx.battle,
        cursor_seed_xy_0805f5b4=(6, 7),
        selected_unit_step_results_0804c200=(0,),
        target_resolution_results_0804bd8c=(),
        global_flags_after_c200_02013500=(4,),
    )
    if int(step_zero.get("return_value", -1)) != 1 or str(step_zero.get("return_reason", "")) != "0x0804c200_zero_global_bit_0x04":
        raise AssertionError(f"0x0804C3FC C200-zero/global-bit4 return mismatch: {step_zero}")
    if len(tuple(dict(step_zero.get("cursor_seed", {}) or {}).get("cursor_layer_calls_080b60d0", ()))) != 2:
        raise AssertionError(f"0x0804C3FC normal cursor layer calls mismatch: {step_zero}")
    set_global_flags(0)
    try:
        battle_loop_module.gba_battle_player_step_wrapper_0804c3fc(
            fx.state,
            fx.battle,
            cursor_seed_xy_0805f5b4=(0, 0),
            selected_unit_step_results_0804c200=(),
            target_resolution_results_0804bd8c=(),
            global_flags_after_c200_02013500=(),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x0804C3FC missing C200 result selected a fallback")
    align_runtime(first, first_unit, readiness=0, flags=0x0108)
    no_eligible_wrapper = battle_loop_module.gba_battle_player_step_wrapper_0804c3fc(
        fx.state,
        fx.battle,
        cursor_seed_xy_0805f5b4=None,
        selected_unit_step_results_0804c200=(),
        target_resolution_results_0804bd8c=(),
        global_flags_after_c200_02013500=(),
    )
    if int(no_eligible_wrapper.get("return_value", -1)) != 0 or str(no_eligible_wrapper.get("return_reason", "")) != "0x08040340_no_eligible_unit":
        raise AssertionError(f"0x0804C3FC no-eligible return mismatch: {no_eligible_wrapper}")


def audit_battle_player_selected_unit_step_0804c00c_0804c200() -> None:
    def new_step_fixture() -> BattleFixture:
        fx = _new_fixture(attacker_count=2, defender_count=1)
        fx.battle.current_mode_byte = 0
        fx.battle.current_battle_gate_active = True
        fx.battle.current_selected_officer_id = 0xFFFF
        for officer, unit in fx.attackers:
            officer.entry_battle_class = 0
            officer.battle_entry_battle_class = 0
            unit.entry_battle_class = 0
            unit.battle_entry_battle_class = 0
            officer.linked_root_officer_id = int(officer.id)
            unit.linked_root_officer_id = int(officer.id)
            officer.battle_runtime_b16 = 8
            unit.runtime_readiness_byte = 8
            officer.battle_runtime_flags1a = 0x0108
            unit.battle_runtime_flags1a = 0x0108
            record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
            if len(record) < 0x1C:
                raise AssertionError("selected-step runtime-B officer record is truncated")
            record[0x0A] = int(unit.x) & 0xFF
            record[0x0B] = int(unit.y) & 0xFF
            record[0x16] = 8
            record[0x1A:0x1C] = (0x0108).to_bytes(2, "little")
            officer.gba_runtime_b_raw_record = bytes(record)
            table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
            start = (int(officer.id) - 1) * 0x1C
            if start < 0 or start + 0x1C > len(table):
                raise AssertionError("selected-step runtime-B table cannot address officer")
            table[start:start + 0x1C] = record[:0x1C]
            fx.state.gba_officer_runtime_b_table_raw = bytes(table)
            battle_init_module.gba_battle_apply_init_entry_active_write(
                fx.state, fx.battle, int(officer.id), active=True,
            )
        battle_init_module.gba_battle_apply_init_active_summary_rebuild(fx.state, fx.battle)
        raw_global = bytearray(bytes(fx.state.gba_global_02013500_raw))
        if len(raw_global) < 4:
            raise AssertionError("selected-step fixture lacks the 0x02013500 raw mirror")
        raw_global[:4] = bytes(4)
        fx.state.gba_global_02013500_raw = bytes(raw_global)
        fx.state.runtime_flags_02013500 = 0
        return fx

    def chooser_row(
        fx: BattleFixture,
        return_value: int,
        *,
        xy: tuple[int, int] | None = None,
        occupied_result: int | None = None,
        occupant_id: int | None = None,
    ) -> dict[str, Any]:
        if xy is None:
            xy = (int(fx.actor_unit.x), int(fx.actor_unit.y))
        row: dict[str, Any] = {
            "cursor_xy_080bed00": tuple(xy),
            "return_value": int(return_value),
            "x": int(xy[0]),
            "y": int(xy[1]),
        }
        if occupied_result is not None:
            row["occupied_result_0803e028"] = int(occupied_result)
        if occupant_id is not None:
            row["occupant_id_0803df98"] = int(occupant_id)
        return row

    def actor_row(fx: BattleFixture) -> dict[str, Any]:
        return chooser_row(
            fx,
            0,
            occupied_result=1,
            occupant_id=int(fx.actor.id),
        )

    def run_step(
        fx: BattleFixture,
        chooser: tuple[dict[str, Any], ...],
        *,
        confirms: tuple[int, ...] = (),
        widgets: tuple[int, ...] = (),
        command_results: tuple[int, ...] = (),
        loads: tuple[int, ...] = (),
    ) -> dict[str, Any]:
        return battle_loop_module.gba_battle_selected_unit_step_0804c200(
            fx.state,
            fx.battle,
            chooser_steps_080bc7cc=chooser,
            end_all_confirm_results_080b0108=confirms,
            secondary_widget_results_080c6478=widgets,
            secondary_command_lower_results_0804c00c=command_results,
            load_results_080760b4=loads,
        )

    # 0x0804C00C stores the input as u8.  Only index 0 and 2 bridge a
    # nonzero lower return to dispatcher return zero; the other lower returns
    # are called but ignored.
    fx = new_step_fixture()
    if int(battle_loop_module.gba_battle_secondary_command_dispatch_0804c00c(
        fx.state, fx.battle, 0x0105,
    ).get("return_value", -1)) != 1:
        raise AssertionError("0x0804C00C u8 out-of-range default mismatch")
    for index in (1, 3, 4):
        dispatch = battle_loop_module.gba_battle_secondary_command_dispatch_0804c00c(
            fx.state, fx.battle, index, lower_result_u16=0x1234,
        )
        if int(dispatch.get("return_value", -1)) != 1 or not bool(dispatch.get("lower_return_ignored_by_dispatcher", False)):
            raise AssertionError(f"0x0804C00C ignored-return index {index} mismatch: {dispatch}")
    delegate_reject = battle_loop_module.gba_battle_secondary_command_dispatch_0804c00c(
        fx.state, fx.battle, 2, lower_result_u16=0,
    )
    delegate_accept = battle_loop_module.gba_battle_secondary_command_dispatch_0804c00c(
        fx.state, fx.battle, 2, lower_result_u16=1,
    )
    if int(delegate_reject.get("return_value", -1)) != 1 or int(delegate_accept.get("return_value", -1)) != 0:
        raise AssertionError(f"0x0804C00C index-2 return bridge mismatch: {delegate_reject} / {delegate_accept}")
    before_runtime = bytes(fx.state.gba_officer_runtime_b_table_raw)
    end_reject = battle_loop_module.gba_battle_secondary_command_dispatch_0804c00c(
        fx.state, fx.battle, 0, end_all_confirm_result_080b0108=0,
    )
    if int(end_reject.get("return_value", -1)) != 1 or bytes(fx.state.gba_officer_runtime_b_table_raw) != before_runtime:
        raise AssertionError(f"0x0804C00C index-0 reject mismatch: {end_reject}")
    end_accept = battle_loop_module.gba_battle_secondary_command_dispatch_0804c00c(
        fx.state, fx.battle, 0, end_all_confirm_result_080b0108=1,
    )
    if int(end_accept.get("return_value", -1)) != 0 or int(fx.actor.battle_runtime_b16) != 0:
        raise AssertionError(f"0x0804C00C index-0 accept mismatch: {end_accept}")

    # Empty cell, rejected unit and rejected cancel all loop.  A later valid
    # occupied cell activates the exact officer through 0x0804C088 and returns 1.
    fx = new_step_fixture()
    empty_xy = next(
        (xy for xy in ((x, y) for y in range(11) for x in range(20))
         if battle_route_module.gba_battle_route_valid_cell(*xy)
         and xy not in {(int(unit.x), int(unit.y)) for _officer, unit in fx.attackers + fx.defenders}),
        None,
    )
    if empty_xy is None:
        raise AssertionError("0x0804C200 fixture has no valid empty cell")
    selected = run_step(
        fx,
        (
            chooser_row(fx, 0, xy=empty_xy, occupied_result=0),
            actor_row(fx),
        ),
    )
    selected_rows = tuple(selected.get("rows", ()) or ())
    if (
        int(selected.get("return_value", -1)) != 1
        or tuple(str(row.get("branch", "")) for row in selected_rows) != ("cell_empty_retry", "cell_occupied_activate")
        or int(fx.battle.current_selected_officer_id) != int(fx.actor.id)
        or bool(selected.get("route_work_cleanup_called_by_c200", True))
        or bool(selected.get("direct_runtime_a_or_b_write_called_by_c200", True))
    ):
        raise AssertionError(f"0x0804C200 empty retry/unit activation mismatch: {selected}")

    fx = new_step_fixture()
    cancel_retry = run_step(
        fx,
        (chooser_row(fx, 0xFFFF), actor_row(fx)),
        confirms=(0,),
    )
    if int(cancel_retry.get("return_value", -1)) != 1 or len(tuple(cancel_retry.get("rows", ()))) != 2:
        raise AssertionError(f"0x0804C200 cancel-reject retry mismatch: {cancel_retry}")
    fx = new_step_fixture()
    cancel_accept = run_step(fx, (chooser_row(fx, 0xFFFF),), confirms=(1,))
    if int(cancel_accept.get("return_value", -1)) != 0 or str(cancel_accept.get("return_reason", "")) != "chooser_cancel_end_all_accepted":
        raise AssertionError(f"0x0804C200 cancel-accept mismatch: {cancel_accept}")

    # Chooser return 1 owns the lazy save/load widget.  Its selector result is
    # only 0/save, 1/load or retry; even 0x07D2 must not enter 0x0804C00C.
    expected_descriptor = b"".join(
        int(value).to_bytes(2, "little")
        for value in (0, 0x12, 3, 3, 2, 1, 3, 0, 0x33, 0)
    )
    fx = new_step_fixture()
    widget_retry = run_step(
        fx,
        (chooser_row(fx, 1), actor_row(fx)),
        widgets=(0x07D2,),
    )
    widget_rows = tuple(widget_retry.get("rows", ()) or ())
    first_widget = dict(widget_rows[0].get("secondary_widget", {}) or {})
    if (
        str(widget_rows[0].get("branch", "")) != "secondary_widget_other_result_retry"
        or dict(widget_rows[0].get("secondary_dispatch_0804c00c", {}) or {})
        or bytes(fx.battle.selected_secondary_widget_descriptor_0200fd48_raw) != expected_descriptor
        or int(fx.battle.selected_secondary_widget_created_0200fd5c) != 1
        or not bool(dict(first_widget.get("setup_080c5e80", {}) or {}).get("created", False))
    ):
        raise AssertionError(f"0x0804C200 lazy-widget/retry split mismatch: {widget_retry}")
    widget_save = run_step(
        fx,
        (chooser_row(fx, 1), actor_row(fx)),
        widgets=(0,),
    )
    save_rows = tuple(widget_save.get("rows", ()) or ())
    if (
        str(save_rows[0].get("branch", "")) != "secondary_widget_save"
        or bool(dict(dict(save_rows[0].get("secondary_widget", {})).get("setup_080c5e80", {})).get("created", True))
    ):
        raise AssertionError(f"0x0804C200 save/latch reuse mismatch: {widget_save}")
    fx = new_step_fixture()
    load_reject = run_step(
        fx,
        (chooser_row(fx, 1), actor_row(fx)),
        widgets=(1,),
        loads=(0,),
    )
    if int(load_reject.get("return_value", -1)) != 1 or str(tuple(load_reject.get("rows", ()))[0].get("branch", "")) != "secondary_widget_load":
        raise AssertionError(f"0x0804C200 load-zero retry mismatch: {load_reject}")

    # A successful load executes the exact 0x080BAEA0 init-work reset: header,
    # +2/+4/+8/+A/+C and sentinel +8 clear; entry +0/+E remain byte-identical.
    fx = new_step_fixture()
    raw = bytearray(bytes(fx.battle.battle_template_init_block))
    raw[:8] = bytes.fromhex("1122334455667788")
    preserved: list[tuple[bytes, bytes]] = []
    for slot in range(battle_init_module.GBA_BATTLE_INIT_ENTRY_COUNT):
        offset = battle_init_module.gba_battle_init_entry_offset(slot)
        raw[offset:offset + 2] = (0x4000 + slot).to_bytes(2, "little")
        raw[offset + 2:offset + 0x0E] = bytes((slot + index + 1) & 0xFF for index in range(0x0C))
        raw[offset + 0x0E:offset + 0x10] = (0x7000 + slot).to_bytes(2, "little")
        preserved.append((bytes(raw[offset:offset + 2]), bytes(raw[offset + 0x0E:offset + 0x10])))
    sentinel_offset = battle_init_module.GBA_BATTLE_INIT_SENTINEL_OFFICER_OFFSET
    raw[sentinel_offset:sentinel_offset + 2] = (0x5A5A).to_bytes(2, "little")
    battle_init_module.gba_battle_sync_init_work_raw(fx.state, fx.battle, bytes(raw))
    before = bytes(fx.battle.battle_template_init_block)
    load_accept = run_step(
        fx,
        (chooser_row(fx, 1),),
        widgets=(1,),
        loads=(1,),
    )
    after = bytes(fx.battle.battle_template_init_block)
    if int(load_accept.get("return_value", -1)) != 0 or str(load_accept.get("return_reason", "")) != "secondary_widget_load_success":
        raise AssertionError(f"0x0804C200 load-success return mismatch: {load_accept}")
    if after[:8] != bytes(8) or int.from_bytes(after[sentinel_offset:sentinel_offset + 2], "little") != 0:
        raise AssertionError("0x080BAEA0 header/sentinel clear mismatch")
    expected_changed: set[int] = set(range(8))
    expected_changed.update((sentinel_offset, sentinel_offset + 1))
    for slot in range(battle_init_module.GBA_BATTLE_INIT_ENTRY_COUNT):
        offset = battle_init_module.gba_battle_init_entry_offset(slot)
        if after[offset:offset + 2] != preserved[slot][0] or after[offset + 0x0E:offset + 0x10] != preserved[slot][1]:
            raise AssertionError(f"0x080BAEA0 slot {slot} did not preserve +0/+E")
        if after[offset + 2:offset + 0x0E] != bytes(0x0C):
            raise AssertionError(f"0x080BAEA0 slot {slot} confirmed reset fields mismatch")
        expected_changed.update(range(offset + 2, offset + 0x0E))
    changed = {index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1]}
    if not changed.issubset(expected_changed):
        raise AssertionError(f"0x080BAEA0 wrote outside confirmed offsets: {sorted(changed - expected_changed)}")

    # 0x07D0..0x07D4 are direct 0x080BC7CC return codes.  Index 1/3/4 and
    # rejected 0/2 loop; accepted 0/2 return zero immediately.
    for code, command_results, confirms in (
        (0x07D0, (), (0,)),
        (0x07D1, (0x1111,), ()),
        (0x07D2, (0,), ()),
        (0x07D3, (0x3333,), ()),
        (0x07D4, (0x4444,), ()),
    ):
        fx = new_step_fixture()
        command_retry = run_step(
            fx,
            (chooser_row(fx, code), actor_row(fx)),
            confirms=confirms,
            command_results=command_results,
        )
        first_row = dict(tuple(command_retry.get("rows", ()) or ())[0])
        expected_index = int(code - 0x07D0)
        dispatch = dict(first_row.get("secondary_dispatch_0804c00c", {}) or {})
        if (
            int(command_retry.get("return_value", -1)) != 1
            or str(first_row.get("branch", "")) != f"chooser_secondary_command_{expected_index}"
            or int(dispatch.get("index_u8", -1)) != expected_index
            or int(dispatch.get("return_value", -1)) != 1
        ):
            raise AssertionError(f"0x0804C200 chooser command 0x{code:04X} retry mismatch: {command_retry}")
    for code, command_results, confirms in (
        (0x07D0, (), (1,)),
        (0x07D2, (1,), ()),
    ):
        fx = new_step_fixture()
        command_accept = run_step(
            fx,
            (chooser_row(fx, code),),
            confirms=confirms,
            command_results=command_results,
        )
        if int(command_accept.get("return_value", -1)) != 0:
            raise AssertionError(f"0x0804C200 chooser command 0x{code:04X} accept mismatch: {command_accept}")

    # The executable C3FC bridge now invokes C200 and then BD8C in sequence;
    # the move/action-end writes must come from BD8C, not C200.
    fx = new_step_fixture()
    candidates = tuple(battle_move_module.gba_battle_move_target_candidates(fx.state, int(fx.actor.id)).get("candidates", ()))
    target = next(
        (
            dict(row)
            for row in candidates
            if int(row.get("occupant_id", -1)) < 0
            and int(gba_battle_hex_distance(
                int(row.get("x", -1)),
                int(row.get("y", -1)),
                int(fx.target_unit.x),
                int(fx.target_unit.y),
            )) > 1
        ),
        None,
    )
    if target is None:
        raise AssertionError("0x0804C3FC executable bridge has no empty reachable target")
    _set_battle_result_work_bytes(fx, winner=0, selector=0)
    wrapper = battle_loop_module.gba_battle_player_step_wrapper_0804c3fc(
        fx.state,
        fx.battle,
        cursor_seed_xy_0805f5b4=(int(fx.actor_unit.x), int(fx.actor_unit.y)),
        selected_unit_step_calls_0804c200=({
            "chooser_steps_080bc7cc": (actor_row(fx),),
            "end_all_confirm_results_080b0108": (),
            "secondary_widget_results_080c6478": (),
            "secondary_command_lower_results_0804c00c": (),
            "load_results_080760b4": (),
        },),
        target_resolution_calls_0804bd8c=({
            "chooser_steps_080bc7cc": ({
                "return_value": 0,
                "x": int(target["x"]),
                "y": int(target["y"]),
                "occupant_id_0803df98": 0xFFFF,
            },),
            "end_all_confirm_results_080b0108": (),
            "occupied_resolver_results_0804bc54": (),
            "gate_assault_results_0802bf6c": (),
        },),
    )
    wrapper_row = dict(tuple(wrapper.get("loop_rows", ()) or ())[0])
    selected_trace = dict(wrapper_row.get("selected_unit_step_trace", {}) or {})
    target_trace = dict(dict(wrapper_row.get("target_resolution", {}) or {}).get("trace", {}) or {})
    if (
        int(wrapper.get("return_value", -1)) != 1
        or str(wrapper.get("return_reason", "")) != "0x0804bd8c_nonzero"
        or int(selected_trace.get("return_value", -1)) != 1
        or bool(selected_trace.get("context_target_resolution_called_by_c200", True))
        or int(target_trace.get("return_value", -1)) != 1
        or (int(fx.actor_unit.x), int(fx.actor_unit.y)) != (int(target["x"]), int(target["y"]))
        or int(fx.actor.battle_runtime_b16) != 0
        or not (int(fx.actor.battle_runtime_flags1a) & 0x80)
    ):
        raise AssertionError(f"0x0804C3FC executable C200->BD8C bridge mismatch: {wrapper}")

    # Missing occupancy or lower-command results remain hard failures.
    for label, return_value in (
        ("occupancy_missing", 0),
        ("command_result_missing", 0x07D1),
    ):
        fx = new_step_fixture()
        try:
            run_step(fx, (chooser_row(fx, return_value),))
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x0804C200 {label} selected a fallback")


def audit_battle_player_occupied_target_resolver_0804bc54() -> None:
    def new_occupied_fixture() -> BattleFixture:
        fx = _new_fixture(attacker_count=2, defender_count=1)
        fx.battle.current_mode_byte = 0
        fx.battle.current_battle_gate_active = True
        fx.battle.selected_unit_overlay_latch_0200fb0c = 1
        fx.battle.selected_unit_overlay_latch_0200fb0e = 1
        table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
        for side, rows in ((0, fx.attackers), (1, fx.defenders)):
            battle_class = 0 if side == 0 else 3
            flags = 0x0108 if side == 0 else 0x0408
            for officer, unit in rows:
                officer.entry_battle_class = battle_class
                officer.battle_entry_battle_class = battle_class
                unit.entry_battle_class = battle_class
                unit.battle_entry_battle_class = battle_class
                officer.linked_root_officer_id = int(officer.id)
                unit.linked_root_officer_id = int(officer.id)
                officer.battle_runtime_b16 = 8
                unit.runtime_readiness_byte = 8
                officer.battle_runtime_flags1a = flags
                unit.battle_runtime_flags1a = flags
                officer.battle_status_flags = 0
                unit.battle_status_flags = 0
                record = bytearray(
                    bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or bytes(0x1C))
                )
                if len(record) < 0x1C:
                    raise AssertionError("occupied-target runtime-B officer record is truncated")
                record[0x0A] = int(unit.x) & 0xFF
                record[0x0B] = int(unit.y) & 0xFF
                record[0x16] = 8
                record[0x1A:0x1C] = int(flags).to_bytes(2, "little")
                officer.gba_runtime_b_raw_record = bytes(record)
                start = (int(officer.id) - 1) * 0x1C
                if start < 0 or start + 0x1C > len(table):
                    raise AssertionError("occupied-target runtime-B table cannot address officer")
                table[start:start + 0x1C] = record[:0x1C]
                battle_init_module.gba_battle_apply_init_entry_active_write(
                    fx.state,
                    fx.battle,
                    int(officer.id),
                    active=True,
                )
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)
        fx.battle.current_selected_officer_id = int(fx.actor.id)
        battle_init_module.gba_battle_apply_init_active_summary_rebuild(fx.state, fx.battle)
        return fx

    def set_flags(fx: BattleFixture, officer: Any, unit: Any, flags: int) -> None:
        flags_i = int(flags) & 0xFFFF
        officer.battle_runtime_flags1a = flags_i
        unit.battle_runtime_flags1a = flags_i
        officer.battle_status_flags = flags_i & 0x3800
        unit.battle_status_flags = flags_i & 0x3800
        record = bytearray(bytes(officer.gba_runtime_b_raw_record))
        record[0x1A:0x1C] = flags_i.to_bytes(2, "little")
        officer.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
        start = (int(officer.id) - 1) * 0x1C
        table[start + 0x1A:start + 0x1C] = flags_i.to_bytes(2, "little")
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    def call(
        fx: BattleFixture,
        chosen: Any,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return battle_loop_module.gba_battle_occupied_target_resolver_0804bc54(
            fx.state,
            fx.battle,
            int(chosen.id),
            **kwargs,
        )

    def primary(
        fx: BattleFixture,
        *,
        flags: tuple[int, ...] = (1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        choices: tuple[int, ...] = (0xFFFF,),
        handler: dict[str, Any] | None = None,
        executable: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return battle_loop_module.gba_battle_primary_command_dispatcher_08032ef0(
            fx.state,
            fx.battle,
            availability_trace_08032c24={
                "return_value": sum(1 for value in flags if value != 0),
                "availability_flags_u16": flags,
            },
            menu_local_xy_080363a8=(12, 8),
            visible_choices_080bf360=choices,
            handler_call_trace_080cbb40=handler,
            executable_handler_call_080cbb40=executable,
        )

    def enemy_dispatch(
        fx: BattleFixture,
        *,
        target_officer_id: int | None = None,
        flags: tuple[int, ...] = (1, 0, 1, 0, 0, 0, 0),
        choice: int | None = 0xFFFF,
        local_xy: tuple[int, int] | None = (12, 8),
        handler: dict[str, Any] | None = None,
        normal_call: dict[str, Any] | None = None,
        executable_call: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        target_id = int(fx.target.id) if target_officer_id is None else int(target_officer_id)
        return battle_loop_module.gba_battle_enemy_target_menu_dispatcher_0802c85c(
            fx.state,
            fx.battle,
            target_id,
            availability_trace_0802c658={
                "selected_officer_id": int(fx.actor.id),
                "target_officer_id": int(target_id),
                "return_value": sum(1 for value in flags if value != 0),
                "availability_flags_u16": flags,
            },
            menu_local_xy_080363a8=local_xy,
            visible_choice_080bf360=choice,
            handler_call_trace_080cbb3c=handler,
            normal_handler_call_08028cf0=normal_call,
            executable_handler_call_080cbb3c=executable_call,
        )

    # 0x08032EF0 itself only maps the visible menu index to one of the fixed
    # 11 handlers.  Its saved-LR epilogue returns 0x0804BC7F on every exit;
    # cancel touches no battle/raw state.
    fx = new_occupied_fixture()
    before_primary = {
        "runtime_a": bytes(fx.state.gba_officer_runtime_a_table_raw),
        "runtime_b": bytes(fx.state.gba_officer_runtime_b_table_raw),
        "init": bytes(fx.battle.battle_template_init_block),
        "global": bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b""),
        "selected": int(fx.battle.current_selected_officer_id),
        "xy": (int(fx.actor_unit.x), int(fx.actor_unit.y)),
        "readiness": int(fx.actor.battle_runtime_b16),
        "flags": int(fx.actor.battle_runtime_flags1a),
    }
    cancelled = primary(fx)
    if (
        int(cancelled.get("return_value", -1)) != 0x0804BC7F
        or str(cancelled.get("return_reason", "")) != "menu_cancel_0xffff"
        or bytes(fx.state.gba_officer_runtime_a_table_raw) != before_primary["runtime_a"]
        or bytes(fx.state.gba_officer_runtime_b_table_raw) != before_primary["runtime_b"]
        or bytes(fx.battle.battle_template_init_block) != before_primary["init"]
        or bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"") != before_primary["global"]
        or int(fx.battle.current_selected_officer_id) != before_primary["selected"]
        or (int(fx.actor_unit.x), int(fx.actor_unit.y)) != before_primary["xy"]
        or int(fx.actor.battle_runtime_b16) != before_primary["readiness"]
        or int(fx.actor.battle_runtime_flags1a) != before_primary["flags"]
        or bool(cancelled.get("direct_route_work_cleanup_called", True))
    ):
        raise AssertionError(f"0x08032EF0 cancel/raw diff mismatch: {cancelled}")

    # Sparse visibility maps the visible order, not the raw slot number.  The
    # indirect thunk reaches the selected handler, but the dispatcher epilogue
    # overwrites handler r0 with its saved LR.
    fx = new_occupied_fixture()
    sparse_flags = (1, 1, 1, 0, 0, 0, 0, 1, 0, 0, 0)
    dispatched = primary(
        fx,
        flags=sparse_flags,
        choices=(2,),
        handler={
            "command_id": 2,
            "dispatch_ptr": 0x0805A529,
            "return_value": 0x12345678,
        },
    )
    dispatch_row = dict(tuple(dispatched.get("rows", ()) or ())[0])
    if (
        int(dispatched.get("selected_command_id", -1)) != 2
        or int(dispatched.get("selected_dispatch_ptr_thumb", 0)) != 0x0805A529
        or int(dispatched.get("return_value", -1)) != 0x0804BC7F
        or int(dispatch_row.get("command_id_u16", -1)) != 2
        or int(dict(dispatch_row.get("handler_dispatch", {})).get("indirect_call_addr", 0)) != 0x080CBB40
    ):
        raise AssertionError(f"0x08032EF0 sparse visible-index dispatch mismatch: {dispatched}")

    # Command 1 executes 0x08032B44.  A same-owner retreat city permits direct
    # dispatch; all-enemy candidates plus nonzero battle class reject and
    # rebuild with the previous visible choice as the next selector seed.
    fx = new_occupied_fixture()
    city_info = battle_loop_module._battle_ai_current_battle_city_id_0200f450_7(fx.battle)
    current_city = fx.state.get_city(int(city_info["city_id"]))
    source_city = fx.state.get_city(22)
    if current_city is None or source_city is None:
        raise AssertionError("0x08032B44 fixture lacks current/source city")
    current_city.connected_cities = [int(source_city.id)]
    retreat_dispatch = primary(
        fx,
        choices=(1,),
        handler={"command_id": 1, "dispatch_ptr": 0x08058EE9, "return_value": 7},
    )
    retreat_row = dict(tuple(retreat_dispatch.get("rows", ()) or ())[0])
    retreat_gate = dict(retreat_row.get("predispatch_08032b44", {}) or {})
    if (
        int(retreat_dispatch.get("return_value", -1)) != 0x0804BC7F
        or int(retreat_gate.get("return_value", -1)) != 1
        or str(retreat_gate.get("return_reason", "")) != "retreat_city_same_owner"
    ):
        raise AssertionError(f"0x08032B44 same-owner accept mismatch: {retreat_dispatch}")

    fx = new_occupied_fixture()
    city_info = battle_loop_module._battle_ai_current_battle_city_id_0200f450_7(fx.battle)
    current_city = fx.state.get_city(int(city_info["city_id"]))
    if current_city is None:
        raise AssertionError("0x08032B44 reject fixture lacks current city")
    current_city.connected_cities = [int(current_city.id)]
    fx.actor.entry_battle_class = 1
    fx.actor.battle_entry_battle_class = 1
    fx.actor_unit.entry_battle_class = 1
    fx.actor_unit.battle_entry_battle_class = 1
    rebuilt = primary(fx, choices=(1, 0xFFFF))
    rebuilt_rows = tuple(rebuilt.get("rows", ()) or ())
    first_gate = dict(dict(rebuilt_rows[0]).get("predispatch_08032b44", {}) or {})
    if (
        int(rebuilt.get("return_value", -1)) != 0x0804BC7F
        or len(rebuilt_rows) != 2
        or int(first_gate.get("return_value", -1)) != 0
        or str(dict(rebuilt_rows[0]).get("branch", "")) != "command_1_predispatch_reject_rebuild"
        or int(dict(rebuilt_rows[1].get("menu_080bf360", {})).get("visible_seed_u16", -1)) != 1
        or not dict(first_gate.get("reject_message", {}) or {})
    ):
        raise AssertionError(f"0x08032B44 reject/rebuild mismatch: {rebuilt}")

    # BC54 can now execute 0x08032EF0 rather than consuming only an isolated
    # trace.  Its handler/cancel r0 remains ignored before 0x0804AE20.
    fx = new_occupied_fixture()
    chosen, chosen_unit = fx.attackers[1]
    chosen.linked_root_officer_id = int(fx.actor.id)
    chosen_unit.linked_root_officer_id = int(fx.actor.id)
    executable_primary = call(
        fx,
        chosen,
        same_root_dispatch_call_08032ef0={
            "availability_trace_08032c24": {
                "return_value": 2,
                "availability_flags_u16": (1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
            },
            "menu_local_xy_080363a8": (12, 8),
            "visible_choices_080bf360": (0xFFFF,),
        },
    )
    nested_primary = dict(executable_primary.get("same_root_dispatch_08032ef0", {}) or {})
    if (
        int(executable_primary.get("return_value", -1)) != 1
        or str(nested_primary.get("call_mode", "")) != "executable"
        or int(dict(nested_primary.get("trace", {})).get("return_value", -1)) != 0x0804BC7F
        or fx.battle.selected_unit_overlay_latch_0200fb0c != 0
    ):
        raise AssertionError(f"0x08032EF0 -> 0x0804BC54 executable bridge mismatch: {executable_primary}")

    # Explicit lower state is always required; invalid visible indexes and
    # table/handler mismatches do not select a fallback command.
    primary_failures: list[tuple[str, Callable[[], Any]]] = []
    fx = new_occupied_fixture()
    primary_failures.append(("visible_index", lambda fx=fx: primary(fx, choices=(2,))))
    fx = new_occupied_fixture()
    primary_failures.append(("handler_missing", lambda fx=fx: primary(fx, choices=(0,))))
    fx = new_occupied_fixture()
    primary_failures.append((
        "handler_mismatch",
        lambda fx=fx: primary(
            fx,
            choices=(0,),
            handler={"command_id": 1, "return_value": 0},
        ),
    ))
    fx = new_occupied_fixture()
    primary_failures.append((
        "always_available_slot_missing",
        lambda fx=fx: primary(
            fx,
            flags=(1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        ),
    ))
    fx = new_occupied_fixture()
    primary_failures.append((
        "availability_count_mismatch",
        lambda fx=fx: battle_loop_module.gba_battle_primary_command_dispatcher_08032ef0(
            fx.state,
            fx.battle,
            availability_trace_08032c24={
                "return_value": 3,
                "availability_flags_u16": (1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
            },
            menu_local_xy_080363a8=(12, 8),
            visible_choices_080bf360=(0xFFFF,),
        ),
    ))
    for label, invoke in primary_failures:
        try:
            invoke()
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x08032EF0 {label} selected a fallback")

    # Every 0x081E3754 slot now reaches an executable top-level wrapper.  The
    # The two still-deeper families (retreat and sortie editor) require their
    # exact lower result as explicit input rather than
    # inventing a gameplay fallback.
    handler_cases: dict[int, tuple[BattleFixture, dict[str, Any]]] = {}
    fx = new_occupied_fixture()
    handler_cases[0] = (fx, {
        "availability_trace_08056c84": {
            "return_value": 0,
            "availability_flags_u16": (0,) * 9,
        },
    })
    fx = new_occupied_fixture()
    city_raw = bytearray(bytes(fx.battle.gba_current_city_work_raw))
    city_raw[0x10] = 0
    fx.battle.gba_current_city_work_raw = bytes(city_raw)
    fx.state.gba_last_battle_current_city_work = bytes(city_raw)
    handler_cases[1] = (fx, {
        "executable_normal_retreat_dispatch_08058e28": {
            "non_head_menu_result_08058294": 0xFFFF,
        },
    })
    fx = new_occupied_fixture()
    handler_cases[2] = (fx, {
        "availability_trace_0805a3b8": {
            "return_value": 0,
            "availability_flags_u16": (0, 0, 0),
        },
    })
    fx = new_occupied_fixture()
    fx.battle.fire_cells = ((int(fx.actor_unit.x), int(fx.actor_unit.y)),)
    handler_cases[3] = (fx, {})
    fx = new_occupied_fixture()
    handler_cases[4] = (fx, {"chooser_return_080bcc28": 1})
    fx = new_occupied_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit, 5, 5, troops=700, unit_type=0)
    _set_low_tag(fx.battle, 5, 5, 0x0A)
    fx.actor.intelligence = 200
    fx.battle.gate_state_0200f3ec11 = 10
    fx.battle.gate_cap_081e3938 = 100
    delegated = battle_loop_module._battle_ai_linked_root_delegated_0805be20(
        fx.state, fx.battle, fx.actor, fx.actor_unit,
    )
    human_gate = battle_loop_module._battle_ai_current_officer_gate_0805c5dc(
        fx.state, fx.battle, fx.actor,
    )
    repair_args = (
        {"confirm_result_080b0108": True}
        if not bool(delegated["value"]) and bool(human_gate.get("value", False))
        else {}
    )
    handler_cases[5] = (fx, repair_args)
    fx = new_occupied_fixture()
    handler_cases[6] = (fx, {"chooser_return_080bcc28": 1})
    fx = new_occupied_fixture()
    handler_cases[7] = (fx, {"attempts_080bcc28": ({"chooser_return_u16": 1},)})
    fx = new_occupied_fixture()
    handler_cases[8] = (fx, {"attempts_080bcc28": ({"chooser_return_u16": 1},)})
    fx = new_occupied_fixture()
    mode = int(battle_loop_module._battle_ai_current_mode_byte_0200f450_2(fx.battle)["mode"])
    side = int(battle_loop_module._battle_ai_side_from_mode_0803ff80(mode))
    handler_cases[9] = (fx, {} if side == 1 else {"predicate_return_0803fe74": 0})
    fx = new_occupied_fixture()
    active = battle_loop_module._battle_ai_mode_active_head_count_08040ac0(
        fx.state, fx.battle, 0, include_active_head_bit_clear=False,
    )
    mode0 = battle_loop_module._battle_ai_mode_ring_trace_08040834(
        fx.state, fx.battle, 0, include_active_head_bit_clear=False,
    )
    if int(active.get("count", 0)) > 9 or int(mode0.get("count", 0)) > 4:
        sortie_args: dict[str, Any] = {}
    else:
        city = battle_loop_module._current_battle_city(fx.state, fx.battle)
        primary_officer, _primary_unit = battle_loop_module._battle_ai_mode_ring_head_0803fe9c(
            fx.state, fx.battle, 0,
        )
        if city is None or primary_officer is None:
            raise AssertionError("0x0804BAC4 fixture lacks current city/mode-0 primary")
        plan = battle_loop_module._battle_ai_appear_plan(fx.state, fx.battle, primary_officer, city, 0)
        placement = battle_loop_module._battle_ai_deploy_available_0803dd7c(
            fx.state,
            fx.battle,
            primary_officer,
            plan,
            battle_loop_module._occupied_cells(fx.state, fx.battle),
        )
        sortie_args = {} if not bool(placement.get("available", False)) else {
            "waiting_officer_ids_0800a9e4": (),
        }
    handler_cases[10] = (fx, sortie_args)
    for command_id, (handler_fx, handler_args) in sorted(handler_cases.items()):
        result = battle_loop_module._battle_primary_handler_080cbb40(
            handler_fx.state,
            handler_fx.battle,
            command_id,
            handler_args,
        )
        if (
            int(result.get("handler_addr", 0))
            != int(battle_loop_module.GBA_BATTLE_PRIMARY_COMMAND_CODE_ENTRIES[command_id])
            or int(result.get("return_value", -1)) != 0
        ):
            raise AssertionError(f"primary handler slot {command_id} executable bridge mismatch: {result}")

    fx = new_occupied_fixture()
    strategy = battle_loop_module._battle_primary_handler_080cbb40(
        fx.state,
        fx.battle,
        0,
        {
            "availability_trace_08056c84": {
                "return_value": 2,
                "availability_flags_u16": (0, 1, 0, 0, 0, 0, 0, 0, 1),
            },
            "menu_local_xy_080363a8": (10, 6),
            "visible_choice_080bf360": 1,
            "subhandler_call_trace_080cbb34": {
                "slot_index": 8,
                "command_id": 19,
                "dispatch_ptr": 0x08056BE5,
            },
        },
    )
    if (
        int(strategy.get("selected_raw_slot", -1)) != 8
        or int(strategy.get("selected_command_id", -1)) != 19
        or int(strategy.get("selected_dispatch_ptr_thumb", 0)) != 0x08056BE5
        or int(dict(strategy.get("nested_handler", {})).get("indirect_call_addr", 0)) != 0x080CBB34
    ):
        raise AssertionError(f"0x08056E5C visible mapping mismatch: {strategy}")

    for raw_slot, expected_id, expected_ptr in (
        (0, 27, 0x08059655),
        (1, 28, 0x08059C65),
        (2, 29, 0x0805A245),
    ):
        fx = new_occupied_fixture()
        ceasefire = battle_loop_module._battle_primary_handler_080cbb40(
            fx.state,
            fx.battle,
            2,
            {
                "availability_trace_0805a3b8": {
                    "return_value": 3,
                    "availability_flags_u16": (1, 1, 1),
                },
                "menu_local_xy_080363a8": (10, 6),
                "visible_choice_080bf360": raw_slot,
                "subhandler_call_trace_080cbb34": {
                    "slot_index": raw_slot,
                    "command_id": expected_id,
                    "dispatch_ptr": expected_ptr,
                },
            },
        )
        if (
            int(ceasefire.get("selected_raw_slot", -1)) != raw_slot
            or int(ceasefire.get("selected_command_id", -1)) != expected_id
            or int(ceasefire.get("selected_dispatch_ptr_thumb", 0)) != expected_ptr
        ):
            raise AssertionError(f"0x0805A528 nested slot {raw_slot} mismatch: {ceasefire}")

    retreat_branches = (
        (0, 0, "executable_normal_retreat_dispatch_08058e28", "current_city_work_10_zero"),
        (1, 0, "executable_immediate_naval_tail_08057008", "current_city_work_10_nonzero_and_0x0805c558_class0"),
        (1, 1, "unit_retreat_tail_trace_0805815c", "current_city_work_10_nonzero_and_0x0805c558_not_class0"),
    )
    for work10, battle_class, lower_key, expected_branch in retreat_branches:
        fx = new_occupied_fixture()
        city_raw = bytearray(bytes(fx.battle.gba_current_city_work_raw))
        city_raw[0x10] = work10
        fx.battle.gba_current_city_work_raw = bytes(city_raw)
        fx.state.gba_last_battle_current_city_work = bytes(city_raw)
        for obj in (fx.actor, fx.actor_unit):
            obj.entry_battle_class = battle_class
            obj.battle_entry_battle_class = battle_class
        if lower_key == "executable_immediate_naval_tail_08057008":
            global_raw = bytearray(bytes(fx.state.gba_global_02013500_raw))
            global_raw[0x1D + int(fx.actor.force_id)] = 1
            fx.state.gba_global_02013500_raw = bytes(global_raw)
            lower_args = {
                "scene_active_0201ce48": 1,
                "scene_active_0201ce70": 1,
                "confirm_result_080b0108": False,
            }
        elif lower_key == "executable_normal_retreat_dispatch_08058e28":
            lower_args = {"non_head_menu_result_08058294": 0xFFFF}
        else:
            lower_args = {"fixture": expected_branch}
        retreat = battle_loop_module._battle_primary_handler_080cbb40(
            fx.state,
            fx.battle,
            1,
            {lower_key: lower_args},
        )
        if str(retreat.get("branch", "")) != expected_branch:
            raise AssertionError(f"0x08058EE8 branch mismatch: {retreat}")

    fx = new_occupied_fixture()
    info = battle_loop_module._battle_primary_handler_080cbb40(
        fx.state,
        fx.battle,
        7,
        {
            "attempts_080bcc28": (
                {
                    "chooser_return_u16": 0,
                    "target_officer_id_0803df98": int(fx.target.id),
                    "viewer_return_0804b2fc": 0,
                },
                {"chooser_return_u16": 1},
            ),
        },
    )
    if tuple(row.get("branch") for row in info.get("attempts", ())) != (
        "viewer_zero_rebuild",
        "coordinate_chooser_cancel",
    ):
        raise AssertionError(f"0x0804B338 viewer loop mismatch: {info}")

    # One single-delegate confirmation writes linked-root +0x1A bit 0x10,
    # then 0x08040340 decides whether 0x0804B554 exits or rebuilds.
    fx = new_occupied_fixture()
    delegate_dispatch = primary(
        fx,
        flags=(1, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0),
        choices=(2,),
        executable={
            "attempts_080bcc28": (
                {
                    "chooser_return_u16": 0,
                    "target_officer_id_0803df98": int(fx.actor.id),
                    "confirm_result_080b0108": True,
                },
                {"chooser_return_u16": 1},
            ),
        },
    )
    delegate_row = dict(tuple(delegate_dispatch.get("rows", ()) or ())[0])
    delegate_handler = dict(dict(delegate_row.get("handler_dispatch", {})).get("trace", {}) or {})
    delegate_attempts = tuple(delegate_handler.get("attempts", ()) or ())
    if (
        not delegate_attempts
        or not bool(dict(delegate_attempts[0].get("write_0805be58", {})).get("after_value", False))
        or not bool(delegate_dispatch.get("direct_runtime_a_or_b_write_called", False))
        or int(delegate_dispatch.get("return_value", -1)) != 0x0804BC7F
    ):
        raise AssertionError(f"0x0804B5FC delegate apply/state diff mismatch: {delegate_dispatch}")

    # A mutating command executed through 0x08032EF0 records the handler state
    # diff while the dispatcher still returns its saved LR, not handler r0.
    fx = new_occupied_fixture()
    fx.battle.fire_cells = ((int(fx.actor_unit.x), int(fx.actor_unit.y)),)
    fire_dispatch = primary(
        fx,
        flags=(1, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0),
        choices=(2,),
        executable={},
    )
    fire_row = dict(tuple(fire_dispatch.get("rows", ()) or ())[0])
    fire_handler = dict(dict(fire_row.get("handler_dispatch", {}) or {}).get("trace", {}) or {})
    if (
        int(fire_dispatch.get("return_value", -1)) != 0x0804BC7F
        or str(dict(fire_row.get("handler_dispatch", {})).get("call_mode", ""))
        != "executable_handler_080cbb40"
        or int(fire_handler.get("handler_addr", 0)) != 0x080311A4
        or "state_diff" not in fire_handler
        or not bool(fire_dispatch.get("direct_rng_called", False))
    ):
        raise AssertionError(f"0x080311A4 -> 0x08032EF0 executable state diff mismatch: {fire_dispatch}")

    # 0x0802C85C performs a second 0x0802C658 call.  A zero result exits
    # before coordinate/UI work; every exit returns its only caller's saved LR.
    fx = new_occupied_fixture()
    enemy_zero = enemy_dispatch(
        fx,
        flags=(0, 0, 0, 0, 0, 0, 0),
        choice=None,
        local_xy=None,
    )
    if (
        str(enemy_zero.get("return_reason", "")) != "internal_availability_count_zero"
        or int(enemy_zero.get("return_value", -1)) != 0x0804BCD1
        or dict(enemy_zero.get("coordinate_source", {}))
        or dict(enemy_zero.get("menu_080bf360", {}))
        or str(dict(enemy_zero.get("native_return", {})).get("source", ""))
        != "saved_lr_popped_into_r0_at_0x0802c9d2"
    ):
        raise AssertionError(f"0x0802C85C internal count-zero mismatch: {enemy_zero}")

    # Cancel always closes the menu, touches no materialized action/raw state,
    # and returns saved LR 0x0804BCD1.  Target 0xFFFF changes only the
    # coordinate source to current-selected.
    fx = new_occupied_fixture()
    before_enemy = {
        "runtime_a": bytes(fx.state.gba_officer_runtime_a_table_raw),
        "runtime_b": bytes(fx.state.gba_officer_runtime_b_table_raw),
        "init": bytes(fx.battle.battle_template_init_block),
        "global": bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b""),
        "selected": int(fx.battle.current_selected_officer_id),
        "xy": (int(fx.actor_unit.x), int(fx.actor_unit.y)),
        "readiness": int(fx.actor.battle_runtime_b16),
        "flags": int(fx.actor.battle_runtime_flags1a),
    }
    enemy_cancel = enemy_dispatch(fx)
    if (
        str(enemy_cancel.get("return_reason", "")) != "menu_cancel_0xffff"
        or int(enemy_cancel.get("return_value", -1)) != 0x0804BCD1
        or str(dict(enemy_cancel.get("coordinate_source", {})).get("branch", "")) != "target_officer"
        or str(dict(enemy_cancel.get("native_return", {})).get("source", ""))
        != "saved_lr_popped_into_r0_at_0x0802c9d2"
        or bytes(fx.state.gba_officer_runtime_a_table_raw) != before_enemy["runtime_a"]
        or bytes(fx.state.gba_officer_runtime_b_table_raw) != before_enemy["runtime_b"]
        or bytes(fx.battle.battle_template_init_block) != before_enemy["init"]
        or bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"") != before_enemy["global"]
        or int(fx.battle.current_selected_officer_id) != before_enemy["selected"]
        or (int(fx.actor_unit.x), int(fx.actor_unit.y)) != before_enemy["xy"]
        or int(fx.actor.battle_runtime_b16) != before_enemy["readiness"]
        or int(fx.actor.battle_runtime_flags1a) != before_enemy["flags"]
        or bool(enemy_cancel.get("direct_route_work_cleanup_called", True))
    ):
        raise AssertionError(f"0x0802C85C cancel/raw diff mismatch: {enemy_cancel}")
    fx = new_occupied_fixture()
    sentinel_cancel = enemy_dispatch(fx, target_officer_id=0xFFFF)
    if (
        str(dict(sentinel_cancel.get("coordinate_source", {})).get("branch", ""))
        != "selected_when_target_0xffff"
        or int(dict(sentinel_cancel.get("coordinate_source", {})).get("officer_id", -1))
        != int(fx.actor.id)
    ):
        raise AssertionError(f"0x0802C85C target sentinel coordinate mismatch: {sentinel_cancel}")

    # Sparse flags map visible index 1 to raw slot 2 / command id 22.  The
    # 0x080CBB3C bx-r3 thunk receives selected/target in r0/r1, retains target
    # in r2.  The handler r0 is visible only in the trace and is overwritten by
    # the dispatcher's saved-LR epilogue.
    fx = new_occupied_fixture()
    sparse_enemy = enemy_dispatch(
        fx,
        choice=1,
        handler={
            "slot_index": 2,
            "command_id": 22,
            "dispatch_ptr": 0x0802A539,
            "selected_officer_id": int(fx.actor.id),
            "target_officer_id": int(fx.target.id),
            "return_value": 0x89ABCDEF,
        },
    )
    sparse_call = dict(sparse_enemy.get("handler_dispatch", {}) or {})
    sparse_regs = dict(sparse_call.get("call_registers_at_080cbb3c", {}) or {})
    if (
        int(sparse_enemy.get("selected_raw_slot", -1)) != 2
        or int(sparse_enemy.get("selected_command_id", -1)) != 22
        or int(sparse_enemy.get("selected_dispatch_ptr_thumb", 0)) != 0x0802A539
        or int(sparse_enemy.get("return_value", -1)) != 0x0804BCD1
        or int(sparse_call.get("handler_native_r0_if_recorded", -1)) != 0x89ABCDEF
        or int(sparse_regs.get("r0_selected_officer_id", -1)) != int(fx.actor.id)
        or int(sparse_regs.get("r1_target_officer_id", -1)) != int(fx.target.id)
        or int(sparse_regs.get("r2_residual_target_officer_id", -1)) != int(fx.target.id)
        or int(sparse_regs.get("r3_dispatch_ptr_thumb", 0)) != 0x0802A539
    ):
        raise AssertionError(f"0x0802C85C sparse/register return mismatch: {sparse_enemy}")

    # Raw slot zero can execute the closed 0x08028CF0 body.  The handler sees
    # LR 0x0802C9CF from the bx-r3 thunk, while 0x0802C85C itself returns its
    # own saved LR 0x0804BCD1 to BC54.
    fx = new_occupied_fixture()
    normal_enemy = enemy_dispatch(
        fx,
        flags=(1, 0, 0, 0, 0, 0, 0),
        choice=0,
        normal_call={},
    )
    normal_dispatch = dict(normal_enemy.get("handler_dispatch", {}) or {})
    normal_apply = dict(normal_dispatch.get("explicit_trace", {}) or {})
    normal_native = dict(normal_apply.get("native_return", {}) or {})
    if (
        int(normal_enemy.get("return_value", -1)) != 0x0804BCD1
        or str(normal_dispatch.get("call_mode", "")) != "executable_normal_handler_08028cf0"
        or int(normal_dispatch.get("handler_native_r0_if_recorded", -1)) != 0x0802C9CF
        or int(normal_native.get("return_value", -1)) != 0x0802C9CF
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or int(normal_apply.get("actor_cost_delta", 0)) not in (1, 2, 3)
        or not bool(dict(normal_apply.get("mutual_damage", {}) or {}).get("ok", False))
    ):
        raise AssertionError(f"0x0802C85C executable normal handler mismatch: {normal_enemy}")

    # Raw slots 1..4 and 6 execute the selected handler directly with
    # r0=selected/r1=target.  Every handler returns thunk LR 0x0802C9CF,
    # consumes the acting linked root's readiness, sets action-ended and leaves
    # route work untouched; the dispatcher then overwrites r0 with 0x0804BCD1.
    for slot in (1, 2, 3, 4, 6):
        fx = new_occupied_fixture()
        before_target = int(fx.target_unit.soldiers)
        one_flag = tuple(1 if index == slot else 0 for index in range(7))
        executed = enemy_dispatch(
            fx,
            flags=one_flag,
            choice=0,
            executable_call={},
        )
        dispatch = dict(executed.get("handler_dispatch", {}) or {})
        apply = dict(dispatch.get("explicit_trace", {}) or {})
        native = dict(apply.get("native_return", {}) or {})
        diff = dict(apply.get("state_diff", {}) or {})
        if (
            int(executed.get("selected_raw_slot", -1)) != slot
            or str(dispatch.get("call_mode", "")) != "executable_selected_handler_080cbb3c"
            or int(dispatch.get("handler_native_r0_if_recorded", -1)) != 0x0802C9CF
            or int(native.get("return_value", -1)) != 0x0802C9CF
            or int(executed.get("return_value", -1)) != 0x0804BCD1
            or int(fx.actor.battle_runtime_b16) != 0
            or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
            or int(fx.target_unit.soldiers) >= before_target
            or not bool(executed.get("direct_selected_readiness_or_action_end_write_called", False))
            or not bool(executed.get("direct_runtime_a_or_b_write_called", False))
            or not bool(executed.get("direct_hit_damage_contact_or_terrain_apply_called", False))
            or not bool(executed.get("direct_rng_called", False))
            or not bool(diff.get("route_work_unchanged", False))
            or bool(executed.get("direct_route_work_cleanup_called", True))
            or bool(executed.get("handler_side_effects_excluded", True))
        ):
            raise AssertionError(
                f"0x0802C85C executable handler slot {slot} state/return mismatch: {executed}"
            )
        if slot == 1:
            if str(apply.get("branch", "")) != "helper_count_gt_one_cooperative_apply":
                raise AssertionError(f"0x08029BD4 cooperative >1 branch mismatch: {apply}")
            for helper, _unit in fx.attackers:
                if int(helper.battle_runtime_b16) != 0 or not (int(helper.battle_runtime_flags1a) & 0x80):
                    raise AssertionError(f"0x08029BD4 helper action end mismatch: {apply}")

    # 0x0802B3B8 must preserve the native 0x0802AFBC zero branch.  A nonzero
    # result resolves the duel, scans the current mode through 0x0805A890,
    # activates each non-delegated ready row and rebuilds the init summary.
    fx = new_occupied_fixture()
    duel_rejected = enemy_dispatch(
        fx,
        flags=(0, 0, 0, 0, 0, 1, 0),
        choice=0,
        executable_call={"duel_challenge_accepted_0802afbc": False},
    )
    rejected_apply = dict(dict(duel_rejected.get("handler_dispatch", {})).get("explicit_trace", {}))
    rejected_diff = dict(rejected_apply.get("state_diff", {}) or {})
    if (
        str(rejected_apply.get("branch", "")) != "0x0802afbc_return_zero"
        or int(fx.actor.battle_runtime_b16) != 8
        or bool(duel_rejected.get("direct_rng_called", True))
        or tuple(rejected_diff.get("runtime_a_changed_offsets", ()))
        or tuple(rejected_diff.get("runtime_b_changed_offsets", ()))
        or tuple(rejected_diff.get("init_work_changed_offsets", ()))
        or not bool(rejected_diff.get("route_work_unchanged", False))
    ):
        raise AssertionError(f"0x0802B3B8 rejected challenge branch mismatch: {duel_rejected}")

    fx = new_occupied_fixture()
    duel_accepted = enemy_dispatch(
        fx,
        flags=(0, 0, 0, 0, 0, 1, 0),
        choice=0,
        executable_call={"duel_challenge_accepted_0802afbc": True},
    )
    accepted_apply = dict(dict(duel_accepted.get("handler_dispatch", {})).get("explicit_trace", {}))
    accepted_diff = dict(accepted_apply.get("state_diff", {}) or {})
    if (
        str(accepted_apply.get("branch", "")) != "0x0802afbc_nonzero_then_mode_ring_refresh"
        or not tuple(accepted_apply.get("mode_ring_scan", ()))
        or not tuple(accepted_apply.get("init_active_writes_080bb660", ()))
        or not dict(accepted_apply.get("init_summary_rebuild_080bb7c8", {}) or {})
        or not tuple(accepted_diff.get("init_work_changed_offsets", ()))
        or not bool(duel_accepted.get("direct_rng_called", False))
        or not bool(accepted_diff.get("route_work_unchanged", False))
        or int(dict(accepted_apply.get("native_return", {})).get("return_value", -1)) != 0x0802C9CF
    ):
        raise AssertionError(f"0x0802B3B8 accepted challenge tail mismatch: {duel_accepted}")

    # Every table entry is bound to its exact command id and odd Thumb pointer.
    enemy_ptrs = tuple(battle_loop_module.GBA_BATTLE_ENEMY_TARGET_DISPATCH)
    for slot, expected_ptr in enumerate(enemy_ptrs):
        fx = new_occupied_fixture()
        dispatched_enemy = enemy_dispatch(
            fx,
            flags=(1, 1, 1, 1, 1, 1, 1),
            choice=slot,
            handler={
                "slot_index": slot,
                "command_id": 20 + slot,
                "dispatch_ptr": int(expected_ptr),
                "return_value": 0xA0000000 + slot,
            },
        )
        if (
            int(dispatched_enemy.get("selected_raw_slot", -1)) != slot
            or int(dispatched_enemy.get("selected_command_id", -1)) != 20 + slot
            or int(dispatched_enemy.get("selected_dispatch_ptr_thumb", 0)) != int(expected_ptr)
            or int(dispatched_enemy.get("return_value", -1)) != 0x0804BCD1
        ):
            raise AssertionError(
                f"0x0802C85C handler table slot {slot} mismatch: {dispatched_enemy}"
            )

    # Invalid visible choices, incomplete lower inputs and any parameter/table
    # disagreement fail instead of choosing an adjacent/default handler.
    enemy_failures: list[tuple[str, Callable[[], Any]]] = []
    fx = new_occupied_fixture()
    enemy_failures.append(("visible_index", lambda fx=fx: enemy_dispatch(fx, choice=2)))
    fx = new_occupied_fixture()
    enemy_failures.append(("handler_missing", lambda fx=fx: enemy_dispatch(fx, choice=0)))
    for key, wrong in (
        ("slot_index", 1),
        ("command_id", 21),
        ("dispatch_ptr", 0x08029BD5),
        ("selected_officer_id", 0x1234),
        ("target_officer_id", 0x1234),
    ):
        fx = new_occupied_fixture()
        enemy_failures.append((
            f"handler_{key}_mismatch",
            lambda fx=fx, key=key, wrong=wrong: enemy_dispatch(
                fx,
                choice=0,
                handler={key: wrong, "return_value": 0},
            ),
        ))
    fx = new_occupied_fixture()
    enemy_failures.append((
        "availability_count_mismatch",
        lambda fx=fx: battle_loop_module.gba_battle_enemy_target_menu_dispatcher_0802c85c(
            fx.state,
            fx.battle,
            int(fx.target.id),
            availability_trace_0802c658={
                "return_value": 2,
                "availability_flags_u16": (1, 0, 0, 0, 0, 0, 0),
            },
        ),
    ))
    fx = new_occupied_fixture()
    enemy_failures.append((
        "availability_target_mismatch",
        lambda fx=fx: battle_loop_module.gba_battle_enemy_target_menu_dispatcher_0802c85c(
            fx.state,
            fx.battle,
            int(fx.target.id),
            availability_trace_0802c658={
                "target_officer_id": int(fx.actor.id),
                "return_value": 0,
                "availability_flags_u16": (0, 0, 0, 0, 0, 0, 0),
            },
        ),
    ))
    fx = new_occupied_fixture()
    enemy_failures.append((
        "local_xy_missing",
        lambda fx=fx: enemy_dispatch(fx, local_xy=None),
    ))
    fx = new_occupied_fixture()
    enemy_failures.append((
        "choice_missing",
        lambda fx=fx: enemy_dispatch(fx, choice=None),
    ))
    fx = new_occupied_fixture()
    enemy_failures.append((
        "duel_result_missing",
        lambda fx=fx: enemy_dispatch(
            fx,
            flags=(0, 0, 0, 0, 0, 1, 0),
            choice=0,
            executable_call={},
        ),
    ))
    fx = new_occupied_fixture()
    enemy_failures.append((
        "nondispatch_input_injected",
        lambda fx=fx: enemy_dispatch(
            fx,
            flags=(0, 0, 1, 0, 0, 0, 0),
            choice=0,
            executable_call={"fallback_target_id": int(fx.target.id)},
        ),
    ))
    for label, invoke in enemy_failures:
        try:
            invoke()
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x0802C85C {label} selected a fallback")

    # Same linked-root always clears the overlay, calls 0x08032EF0, then uses
    # 0x0804AE20.  Nonzero returns 0 directly; zero reaches shared BD64.
    for result, expected in ((1, 0), (0, 1)):
        fx = new_occupied_fixture()
        if result != 0:
            _set_battle_result_work_bytes(fx, winner=0, selector=0)
        chosen, chosen_unit = fx.attackers[1]
        chosen.linked_root_officer_id = int(fx.actor.id)
        chosen_unit.linked_root_officer_id = int(fx.actor.id)
        trace = call(
            fx,
            chosen,
            same_root_dispatch_trace_08032ef0={"fixture": "explicit_no_native_dispatch"},
        )
        if (
            int(trace.get("return_value", -1)) != expected
            or str(trace.get("branch", "")) != "chosen_linked_root_is_current_selected"
            or tuple(dict(trace.get("overlay_clear_0804bc0c", {})).get("after", ())) != (0, 0)
        ):
            raise AssertionError(f"0x0804BC54 same-root result {result} mismatch: {trace}")
    fx = new_occupied_fixture()
    chosen, chosen_unit = fx.attackers[1]
    chosen.linked_root_officer_id = int(fx.actor.id)
    chosen_unit.linked_root_officer_id = int(fx.actor.id)
    set_flags(fx, fx.actor, fx.actor_unit, 0x0188)
    ended_shared = call(
        fx,
        chosen,
        same_root_dispatch_trace_08032ef0={"fixture": "explicit_no_native_dispatch"},
    )
    if int(ended_shared.get("return_value", -1)) != 0 or not dict(
        ended_shared.get("shared_tail_0804bd64", {})
    ):
        raise AssertionError(f"0x0804BC54 same-root ended shared tail mismatch: {ended_shared}")

    # Opposite-side availability count zero leaves the overlay untouched and
    # skips menu dispatch/result conversion.  A nonzero table executes both.
    fx = new_occupied_fixture()
    enemy = fx.target
    no_menu = call(
        fx,
        enemy,
        enemy_menu_build_trace_0802c658={
            "return_value": 0,
            "availability_flags_u16": (0, 0, 0, 0, 0, 0, 0),
        },
    )
    if (
        int(no_menu.get("return_value", -1)) != 1
        or fx.battle.selected_unit_overlay_latch_0200fb0c != 1
        or dict(no_menu.get("enemy_menu_dispatch_0802c85c", {}))
        or dict(no_menu.get("battle_result_0804ae20", {}))
    ):
        raise AssertionError(f"0x0804BC54 enemy count-zero mismatch: {no_menu}")
    for result, expected in ((1, 0), (0, 1)):
        fx = new_occupied_fixture()
        if result != 0:
            _set_battle_result_work_bytes(fx, winner=0, selector=0)
        menu_trace = call(
            fx,
            fx.target,
            enemy_menu_build_trace_0802c658={
                "return_value": 2,
                "availability_flags_u16": (1, 0, 1, 0, 0, 0, 0),
            },
            enemy_menu_dispatch_trace_0802c85c={"selected_index": 0},
        )
        if (
            int(menu_trace.get("return_value", -1)) != expected
            or fx.battle.selected_unit_overlay_latch_0200fb0c != 0
            or not dict(menu_trace.get("enemy_menu_dispatch_0802c85c", {}))
        ):
            raise AssertionError(f"0x0804BC54 enemy result {result} mismatch: {menu_trace}")

    # Executable BC54 integration keeps the outer and inner 0x0802C658 calls
    # distinct, then ignores the handler r0 before the no-argument 0x0804AE20.
    fx = new_occupied_fixture()
    executable_enemy = call(
        fx,
        fx.target,
        enemy_menu_build_trace_0802c658={
            "call_instance": "outer_bc54",
            "return_value": 2,
            "availability_flags_u16": (1, 0, 1, 0, 0, 0, 0),
        },
        enemy_menu_dispatch_call_0802c85c={
            "availability_trace_0802c658": {
                "call_instance": "inner_2c85c",
                "selected_officer_id": int(fx.actor.id),
                "target_officer_id": int(fx.target.id),
                "return_value": 2,
                "availability_flags_u16": (1, 0, 1, 0, 0, 0, 0),
            },
            "menu_local_xy_080363a8": (12, 8),
            "visible_choice_080bf360": 1,
            "handler_call_trace_080cbb3c": {
                "slot_index": 2,
                "command_id": 22,
                "dispatch_ptr": 0x0802A539,
                "return_value": 0xDEADBEEF,
            },
        },
    )
    nested_enemy = dict(executable_enemy.get("enemy_menu_dispatch_0802c85c", {}) or {})
    nested_enemy_trace = dict(nested_enemy.get("trace", {}) or {})
    inner_availability = dict(
        dict(nested_enemy_trace.get("availability_0802c658", {}) or {}).get(
            "explicit_trace",
            {},
        ) or {}
    )
    outer_availability = dict(
        dict(executable_enemy.get("enemy_menu_build_0802c658", {}) or {}).get(
            "explicit_trace",
            {},
        ) or {}
    )
    if (
        int(executable_enemy.get("return_value", -1)) != 1
        or str(nested_enemy.get("call_mode", "")) != "executable"
        or int(nested_enemy_trace.get("return_value", -1)) != 0x0804BCD1
        or int(
            dict(nested_enemy_trace.get("handler_dispatch", {}) or {}).get(
                "handler_native_r0_if_recorded",
                -1,
            )
        ) != 0xDEADBEEF
        or str(outer_availability.get("call_instance", "")) != "outer_bc54"
        or str(inner_availability.get("call_instance", "")) != "inner_2c85c"
        or fx.battle.selected_unit_overlay_latch_0200fb0c != 0
    ):
        raise AssertionError(
            f"0x0802C85C -> 0x0804BC54 executable bridge mismatch: {executable_enemy}"
        )

    # Friendly switch gates are short-circuited in ROM order and return the
    # current selected unit's shared-tail predicate without clearing overlay.
    reject_cases = (
        ("mode", 1, 0x0108),
        ("action_ended", 0, 0x0188),
        ("delegated", 0, 0x0118),
        ("status_0800", 0, 0x0908),
        ("status_2000", 0, 0x2108),
    )
    for label, battle_class, flags in reject_cases:
        fx = new_occupied_fixture()
        chosen, chosen_unit = fx.attackers[1]
        chosen.entry_battle_class = battle_class
        chosen.battle_entry_battle_class = battle_class
        chosen_unit.entry_battle_class = battle_class
        chosen_unit.battle_entry_battle_class = battle_class
        set_flags(fx, chosen, chosen_unit, flags)
        rejected = call(fx, chosen)
        if (
            int(rejected.get("return_value", -1)) != 1
            or int(fx.battle.current_selected_officer_id) != int(fx.actor.id)
            or fx.battle.selected_unit_overlay_latch_0200fb0c != 1
        ):
            raise AssertionError(f"0x0804BC54 friendly reject {label} mismatch: {rejected}")

    # The accepted friendly path is BC54's only direct battle-global write:
    # overlay latches clear and 0x0200FA3C changes; runtime-A/B, init-work and
    # 0x02013500 raw mirrors stay byte-identical.
    fx = new_occupied_fixture()
    chosen, _chosen_unit = fx.attackers[1]
    before_a = bytes(fx.state.gba_officer_runtime_a_table_raw)
    before_b = bytes(fx.state.gba_officer_runtime_b_table_raw)
    before_init = bytes(fx.battle.battle_template_init_block)
    before_global = bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"")
    rebound = call(fx, chosen)
    if (
        int(rebound.get("return_value", -1)) != 2
        or int(fx.battle.current_selected_officer_id) != int(chosen.id)
        or int(dict(rebound.get("selected_officer_write", {})).get("addr", 0)) != 0x0200FA3C
        or fx.battle.selected_unit_overlay_latch_0200fb0c != 0
        or bytes(fx.state.gba_officer_runtime_a_table_raw) != before_a
        or bytes(fx.state.gba_officer_runtime_b_table_raw) != before_b
        or bytes(fx.battle.battle_template_init_block) != before_init
        or bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"") != before_global
        or bool(rebound.get("route_work_cleanup_called_by_bc54", True))
    ):
        raise AssertionError(f"0x0804BC54 friendly root rebind/raw diff mismatch: {rebound}")

    # BD8C executable-call mode consumes BC54's own rebind exactly once, then
    # retries with overlay seed 1; the shared result tail reads live raw work.
    fx = new_occupied_fixture()
    chosen, chosen_unit = fx.attackers[1]
    bridged = battle_loop_module.gba_battle_context_target_resolution_0804bd8c(
        fx.state,
        fx.battle,
        chooser_steps_080bc7cc=(
            {
                "return_value": 0,
                "x": int(chosen_unit.x),
                "y": int(chosen_unit.y),
                "occupant_id_0803df98": int(chosen.id),
            },
            {"return_value": 1},
        ),
        end_all_confirm_results_080b0108=(),
        occupied_resolver_calls_0804bc54=({},),
        gate_assault_results_0802bf6c=(),
    )
    bridged_rows = tuple(bridged.get("rows", ()) or ())
    nested = dict(dict(bridged_rows[0]).get("occupied_resolver_0804bc54", {}) or {})
    if (
        str(bridged.get("occupied_resolver_call_mode", "")) != "executable"
        or int(nested.get("return_value_u16", -1)) != 2
        or int(dict(nested.get("trace", {})).get("return_value", -1)) != 2
        or int(fx.battle.current_selected_officer_id) != int(chosen.id)
        or int(dict(bridged_rows[1].get("overlay_rebuild_0804bbf0", {})).get("mode_u16", -1)) != 1
    ):
        raise AssertionError(f"0x0804BC54 -> 0x0804BD8C executable bridge mismatch: {bridged}")

    # Every unresolved lower body is branch-local and mandatory; a table-count
    # disagreement is rejected instead of silently selecting a command.
    missing_cases: list[tuple[str, Callable[[], Any]]] = []
    fx = new_occupied_fixture()
    chosen, chosen_unit = fx.attackers[1]
    chosen.linked_root_officer_id = int(fx.actor.id)
    chosen_unit.linked_root_officer_id = int(fx.actor.id)
    missing_cases.append(("same_root_dispatch", lambda fx=fx, chosen=chosen: call(fx, chosen)))
    fx = new_occupied_fixture()
    missing_cases.append(("enemy_menu_build", lambda fx=fx: call(fx, fx.target)))
    fx = new_occupied_fixture()
    missing_cases.append((
        "enemy_menu_dispatch",
        lambda fx=fx: call(
            fx,
            fx.target,
            enemy_menu_build_trace_0802c658={
                "return_value": 1,
                "availability_flags_u16": (1, 0, 0, 0, 0, 0, 0),
            },
        ),
    ))
    fx = new_occupied_fixture()
    missing_cases.append((
        "enemy_menu_count_mismatch",
        lambda fx=fx: call(
            fx,
            fx.target,
            enemy_menu_build_trace_0802c658={
                "return_value": 2,
                "availability_flags_u16": (1, 0, 0, 0, 0, 0, 0),
            },
        ),
    ))
    for label, invoke in missing_cases:
        try:
            invoke()
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x0804BC54 {label} selected a fallback")


def audit_battle_player_target_resolution_0804bc0c_0804bd8c() -> None:
    def new_target_fixture() -> BattleFixture:
        fx = _new_fixture(attacker_count=2, defender_count=1)
        fx.battle.current_mode_byte = 0
        fx.battle.current_battle_gate_active = True
        fx.battle.selected_unit_overlay_latch_0200fb0c = 1
        fx.battle.selected_unit_overlay_latch_0200fb0e = 1
        for officer, unit in fx.attackers:
            officer.entry_battle_class = 0
            officer.battle_entry_battle_class = 0
            unit.entry_battle_class = 0
            unit.battle_entry_battle_class = 0
            officer.linked_root_officer_id = int(officer.id)
            unit.linked_root_officer_id = int(officer.id)
            officer.battle_runtime_b16 = 8
            unit.runtime_readiness_byte = 8
            officer.battle_runtime_flags1a = 0x0108
            unit.battle_runtime_flags1a = 0x0108
            record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
            if len(record) < 0x1C:
                raise AssertionError("target-resolution runtime-B officer record is truncated")
            record[0x0A] = int(unit.x) & 0xFF
            record[0x0B] = int(unit.y) & 0xFF
            record[0x16] = 8
            record[0x1A:0x1C] = (0x0108).to_bytes(2, "little")
            officer.gba_runtime_b_raw_record = bytes(record)
            table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
            start = (int(officer.id) - 1) * 0x1C
            if start < 0 or start + 0x1C > len(table):
                raise AssertionError("target-resolution runtime-B table cannot address officer")
            table[start:start + 0x1C] = record[:0x1C]
            fx.state.gba_officer_runtime_b_table_raw = bytes(table)
            battle_init_module.gba_battle_apply_init_entry_active_write(
                fx.state, fx.battle, int(officer.id), active=True,
            )
        fx.battle.current_selected_officer_id = int(fx.actor.id)
        battle_init_module.gba_battle_apply_init_active_summary_rebuild(fx.state, fx.battle)
        return fx

    def set_root_flags(fx: BattleFixture, officer: Any, unit: Any, flags: int, readiness: int = 8) -> None:
        flags_i = int(flags) & 0xFFFF
        readiness_i = int(readiness) & 0xFF
        officer.battle_runtime_flags1a = flags_i
        unit.battle_runtime_flags1a = flags_i
        officer.battle_runtime_b16 = readiness_i
        unit.runtime_readiness_byte = readiness_i
        record = bytearray(bytes(officer.gba_runtime_b_raw_record))
        record[0x16] = readiness_i
        record[0x1A:0x1C] = flags_i.to_bytes(2, "little")
        officer.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
        start = (int(officer.id) - 1) * 0x1C
        table[start + 0x16] = readiness_i
        table[start + 0x1A:start + 0x1C] = flags_i.to_bytes(2, "little")
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    def resolve(
        fx: BattleFixture,
        chooser: tuple[dict[str, Any], ...],
        *,
        confirms: tuple[int, ...] = (),
        occupied: tuple[int, ...] = (),
        gates: tuple[int, ...] = (),
    ) -> dict[str, Any]:
        return battle_loop_module.gba_battle_context_target_resolution_0804bd8c(
            fx.state,
            fx.battle,
            chooser_steps_080bc7cc=chooser,
            end_all_confirm_results_080b0108=confirms,
            occupied_resolver_results_0804bc54=occupied,
            gate_assault_results_0802bf6c=gates,
        )

    def active_value(fx: BattleFixture, officer_id: int) -> int:
        rows = {
            int(row.get("officer_id", 0)): int(row.get("active_or_materialized_flag", 0))
            for row in tuple(fx.battle.battle_template_init_entries or ())
        }
        return int(rows.get(int(officer_id), -1))

    # 0x0804BC0C and 0x0804BD64 are independently executable.
    fx = new_target_fixture()
    clear = battle_loop_module.gba_battle_clear_selected_unit_overlay_0804bc0c(fx.battle)
    if tuple(clear.get("before", ())) != (1, 1) or tuple(clear.get("after", ())) != (0, 0) or not bool(clear.get("presenter_called", False)):
        raise AssertionError(f"0x0804BC0C paired-latch clear mismatch: {clear}")
    clear_zero = battle_loop_module.gba_battle_clear_selected_unit_overlay_0804bc0c(fx.battle)
    if bool(clear_zero.get("presenter_called", True)) or not bool(clear_zero.get("early_return_both_zero", False)):
        raise AssertionError(f"0x0804BC0C zero-latch early return mismatch: {clear_zero}")
    tail_ready = battle_loop_module.gba_battle_selected_shared_tail_predicate_0804bd64(fx.state, fx.battle)
    if int(tail_ready.get("return_value", -1)) != 1:
        raise AssertionError(f"0x0804BD64 clean selected-unit predicate mismatch: {tail_ready}")
    set_root_flags(fx, fx.actor, fx.actor_unit, 0x0188)
    tail_ended = battle_loop_module.gba_battle_selected_shared_tail_predicate_0804bd64(fx.state, fx.battle)
    if int(tail_ended.get("return_value", -1)) != 0:
        raise AssertionError(f"0x0804BD64 action-ended predicate mismatch: {tail_ended}")

    # Entry action-ended/delegated rejects clear the overlay without consuming
    # any chooser or lower-call result.
    fx = new_target_fixture()
    set_root_flags(fx, fx.actor, fx.actor_unit, 0x0188)
    entry_ended = resolve(fx, ())
    if int(entry_ended.get("return_value", -1)) != 0 or tuple(entry_ended.get("rows", ())) or fx.battle.selected_unit_overlay_latch_0200fb0c != 0:
        raise AssertionError(f"0x0804BD8C action-ended entry reject mismatch: {entry_ended}")
    fx = new_target_fixture()
    set_root_flags(fx, fx.actor, fx.actor_unit, 0x0118)
    entry_delegated = resolve(fx, ())
    if int(entry_delegated.get("return_value", -1)) != 0 or "delegated" not in str(entry_delegated.get("return_reason", "")):
        raise AssertionError(f"0x0804BD8C delegated entry reject mismatch: {entry_delegated}")

    # Cancel rejection retries; a following nonzero chooser result enters the
    # shared active-clear/result tail.  Cancel acceptance uses 0x0804AF68 and exits.
    fx = new_target_fixture()
    cancel_retry = resolve(
        fx,
        ({"return_value": 0xFFFF}, {"return_value": 1}),
        confirms=(0,),
    )
    retry_rows = tuple(cancel_retry.get("rows", ()) or ())
    if (
        int(cancel_retry.get("return_value", -1)) != 0
        or len(retry_rows) != 2
        or int(dict(retry_rows[0].get("overlay_rebuild_0804bbf0", {})).get("mode_u16", -1)) != 1
        or int(dict(retry_rows[1].get("overlay_rebuild_0804bbf0", {})).get("mode_u16", -1)) != 0
        or active_value(fx, int(fx.actor.id)) != 0
    ):
        raise AssertionError(f"0x0804BD8C cancel-reject retry mismatch: {cancel_retry}")
    fx = new_target_fixture()
    cancel_accept = resolve(fx, ({"return_value": 0xFFFF},), confirms=(1,))
    if int(cancel_accept.get("return_value", -1)) != 0 or int(fx.actor.battle_runtime_b16) != 0 or active_value(fx, int(fx.actor.id)) != 0:
        raise AssertionError(f"0x0804BD8C cancel-accept end-all mismatch: {cancel_accept}")

    # Empty reachable cell: execute the real 0x0803090C model, write XY raw
    # mirrors, clear all remaining readiness and set linked-root bit 0x80.
    fx = new_target_fixture()
    candidates = tuple(battle_move_module.gba_battle_move_target_candidates(fx.state, int(fx.actor.id)).get("candidates", ()))
    target = next((dict(row) for row in candidates if int(row.get("occupant_id", -1)) < 0), None)
    if target is None:
        raise AssertionError("0x0804BD8C focused fixture has no empty reachable cell")
    before_table = bytes(fx.state.gba_officer_runtime_b_table_raw)
    before_runtime_a = bytes(fx.state.gba_officer_runtime_a_table_raw)
    before_seed = int(rng.get_seed32())
    _set_battle_result_work_bytes(fx, winner=0, selector=0)
    move_resolve = resolve(
        fx,
        ({"return_value": 0, "x": int(target["x"]), "y": int(target["y"]), "occupant_id_0803df98": 0xFFFF},),
    )
    move_row = dict(tuple(move_resolve.get("rows", ()) or ())[0])
    move_apply = dict(move_row.get("move_apply_0803090c", {}) or {})
    overlay_trace = dict(move_row.get("overlay_rebuild_0804bbf0", {}) or {})
    overlay_rng = dict(overlay_trace.get("route_rng_trace", {}) or {})
    move_route_write = dict(move_apply.get("route_state_write", {}) or {})
    overlay_seed_after = _rng_seed_after_calls(before_seed, 20)
    move_seed_after = _rng_seed_after_calls(overlay_seed_after, 20)
    if (
        int(move_resolve.get("return_value", -1)) != 1
        or str(move_row.get("branch", "")) != "empty_reachable_move"
        or (int(fx.actor_unit.x), int(fx.actor_unit.y)) != (int(target["x"]), int(target["y"]))
        or int(fx.actor.battle_runtime_b16) != 0
        or not (int(fx.actor.battle_runtime_flags1a) & 0x80)
        or int(move_apply.get("remaining_readiness", -1)) != 0
        or active_value(fx, int(fx.actor.id)) != 0
        or int(overlay_rng.get("seed_before", -1)) != before_seed
        or int(overlay_rng.get("seed_after", -1)) != overlay_seed_after
        or int(overlay_rng.get("rand6_calls", -1)) != 20
        or int(move_route_write.get("rng_seed_before", -1)) != overlay_seed_after
        or int(move_route_write.get("rng_seed_after", -1)) != move_seed_after
        or int(move_route_write.get("rand6_calls", -1)) != 20
        or bool(move_route_write.get("route_work_cleanup_executed", True))
    ):
        raise AssertionError(f"0x0804BD8C empty-cell move/shared tail mismatch: {move_resolve}")
    after_table = bytes(fx.state.gba_officer_runtime_b_table_raw)
    start = (int(fx.actor.id) - 1) * 0x1C
    expected_offsets = {start + 0x0A, start + 0x0B, start + 0x16, start + 0x1A}
    changed_offsets = {index for index, pair in enumerate(zip(before_table, after_table)) if pair[0] != pair[1]}
    if not changed_offsets.issubset(expected_offsets) or start + 0x16 not in changed_offsets or start + 0x1A not in changed_offsets:
        raise AssertionError(f"0x0803090C runtime-B raw diff mismatch: {sorted(changed_offsets)}")
    if bytes(fx.state.gba_officer_runtime_a_table_raw) != before_runtime_a:
        raise AssertionError("0x0803090C unexpectedly changed runtime-A/facing state")
    if tuple(fx.battle.route_score_grid) != tuple(dict(move_apply.get("route_build", {})).get("score_grid", ())):
        raise AssertionError("0x0803090C did not persist 0x0200F03C route-score grid")
    if dict(fx.battle.route_work_snapshot) != dict(dict(move_apply.get("route_build", {})).get("work", {})):
        raise AssertionError("0x0803090C did not persist 0x0200F1F6 route-work")
    if tuple(fx.battle.route_reverse_dir_buffer) != tuple(dict(move_apply.get("reverse_path", {})).get("reverse_dir_buffer", ())):
        raise AssertionError("0x0803090C did not persist 0x0200F3C4 reverse-dir buffer")

    # Gate failure skips the init-entry rebuild; gate success performs it.
    for gate_rc, expected_active, expected_skip in ((0, 1, True), (1, 0, False)):
        fx = new_target_fixture()
        occupied_xy = {
            (int(unit.x), int(unit.y))
            for _officer, unit in tuple(fx.attackers + fx.defenders)
        }
        gate_xy = next(
            (xy for xy in ((x, y) for y in range(11) for x in range(20)) if battle_route_module.gba_battle_route_valid_cell(*xy) and xy not in occupied_xy),
            None,
        )
        if gate_xy is None:
            raise AssertionError("0x0804BD8C gate fixture has no free valid cell")
        low = bytearray(bytes(fx.battle.terrain_low_layer))
        low[gba_battle_cell_index(*gate_xy)] = 0x0D
        fx.battle.terrain_low_layer = bytes(low)
        gate_resolve = resolve(
            fx,
            ({"return_value": 0, "x": gate_xy[0], "y": gate_xy[1], "occupant_id_0803df98": 0xFFFF},),
            gates=(gate_rc,),
        )
        gate_row = dict(tuple(gate_resolve.get("rows", ()) or ())[0])
        if (
            str(gate_row.get("branch", "")) != "empty_gate_cell_assault"
            or bool(gate_row.get("skip_init_entry_rebuild", False)) != expected_skip
            or active_value(fx, int(fx.actor.id)) != expected_active
        ):
            raise AssertionError(f"0x0804BD8C gate return {gate_rc} tail mismatch: {gate_resolve}")

    # Occupied resolver return 0 enters shared tail, 1 retries unchanged, and 2
    # rebinds 0x0200FA3C to the chosen linked root before retrying with seed 1.
    for occupied_rc in (0, 1, 2):
        fx = new_target_fixture()
        chosen, chosen_unit = fx.attackers[1]
        chooser = ({
            "return_value": 0,
            "x": int(chosen_unit.x),
            "y": int(chosen_unit.y),
            "occupant_id_0803df98": int(chosen.id),
        },)
        if occupied_rc != 0:
            chooser = chooser + ({"return_value": 1},)
        occupied_resolve = resolve(fx, chooser, occupied=(occupied_rc,))
        rows = tuple(occupied_resolve.get("rows", ()) or ())
        if str(dict(rows[0]).get("branch", "")) != f"occupied_resolver_return_{occupied_rc}":
            raise AssertionError(f"0x0804BD8C occupied return {occupied_rc} branch mismatch: {occupied_resolve}")
        if occupied_rc == 0:
            if len(rows) != 1 or active_value(fx, int(fx.actor.id)) != 0:
                raise AssertionError(f"0x0804BD8C occupied return 0 shared-tail mismatch: {occupied_resolve}")
        elif occupied_rc == 1:
            if len(rows) != 2 or int(fx.battle.current_selected_officer_id) != int(fx.actor.id):
                raise AssertionError(f"0x0804BD8C occupied return 1 retry mismatch: {occupied_resolve}")
        else:
            if (
                len(rows) != 2
                or int(fx.battle.current_selected_officer_id) != int(chosen.id)
                or int(dict(rows[1].get("overlay_rebuild_0804bbf0", {})).get("mode_u16", -1)) != 1
                or active_value(fx, int(chosen.id)) != 0
            ):
                raise AssertionError(f"0x0804BD8C occupied return 2 rebind mismatch: {occupied_resolve}")

    # Required lower results and native raw work cannot silently select a
    # command or result fallback.
    fx = new_target_fixture()
    chosen, chosen_unit = fx.attackers[1]
    try:
        resolve(
            fx,
            ({"return_value": 0, "x": int(chosen_unit.x), "y": int(chosen_unit.y), "occupant_id_0803df98": int(chosen.id)},),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x0804BD8C missing occupied result selected a fallback")
    fx = new_target_fixture()
    fx.battle.gba_current_battle_work_raw = b""
    try:
        resolve(fx, ({"return_value": 1},))
    except ValueError:
        pass
    else:
        raise AssertionError("0x0804BD8C missing battle raw work selected a fallback")


def audit_move() -> None:
    fx = _new_fixture()
    actor, unit = fx.actor, fx.actor_unit
    fx.battle.current_battle_gate_active = True
    before_xy = (int(unit.x), int(unit.y))
    before_ready = int(getattr(actor, "battle_runtime_b16", 0))
    candidates = tuple(gba_battle_move_target_candidates(fx.state, int(actor.id)).get("candidates", ()))
    target = next((cand for cand in candidates if int(cand.get("occupant_id", -1)) < 0), None)
    if target is None:
        raise AssertionError("move has no empty reachable target")
    target_x, target_y = int(target["x"]), int(target["y"])
    cmd_gba_battle_selected_move(fx.state, int(actor.id), target_x, target_y)
    _assert_no_true_pending("move", getattr(fx.battle, "last_battle_move", {}))
    after_xy = (int(unit.x), int(unit.y))
    after_ready = int(getattr(actor, "battle_runtime_b16", 0))
    if after_xy != (target_x, target_y):
        raise AssertionError(f"move did not update coordinates: {before_xy}->{after_xy}")
    if after_ready >= before_ready:
        raise AssertionError(f"move did not consume readiness: {before_ready}->{after_ready}")


def audit_direct_move_08030194() -> None:
    fx = _new_fixture()
    actor, unit = fx.actor, fx.actor_unit
    fx.battle.current_battle_gate_active = False
    before_xy = (int(unit.x), int(unit.y))
    before_ready = int(getattr(actor, "battle_runtime_b16", 0))
    candidates = tuple(gba_battle_move_target_candidates(fx.state, int(actor.id)).get("candidates", ()))
    direct = next((cand for cand in candidates if bool(cand.get("direct_move", False)) and int(cand.get("occupant_id", -1)) < 0), None)
    if direct is None:
        raise AssertionError("direct move audit has no 0x08030194 target")
    target_x, target_y = int(direct["x"]), int(direct["y"])
    before_seed = int(rng.get_seed32())
    before_route_score = tuple(fx.battle.route_score_grid)
    before_route_work = dict(fx.battle.route_work_snapshot)
    before_reverse = tuple(fx.battle.route_reverse_dir_buffer)
    before_runtime_a = bytes(fx.state.gba_officer_runtime_a_table_raw)
    cmd_gba_battle_selected_move(fx.state, int(actor.id), target_x, target_y)
    record = dict(getattr(fx.battle, "last_battle_move", {}) or {})
    _assert_no_true_pending("direct_move_08030194", record)
    after_xy = (int(unit.x), int(unit.y))
    after_ready = int(getattr(actor, "battle_runtime_b16", 0))
    if after_xy != (target_x, target_y):
        raise AssertionError(f"direct move did not update coordinates: {before_xy}->{after_xy}\n{record}")
    if after_ready != 0:
        raise AssertionError(f"0x08030194 direct move did not clear readiness: {before_ready}->{after_ready}\n{record}")
    if (
        int(record.get("consumed_readiness", -1)) != before_ready
        or int(record.get("path_consumed_readiness", -1)) != 0
        or not bool(record.get("direct_move", False))
    ):
        raise AssertionError(f"direct move record mismatch\n{record}")
    action_end = dict(record.get("action_end_tail", {}) or {})
    route_state = dict(record.get("route_state_write", {}) or {})
    if (
        int(action_end.get("apply_addr", 0)) != 0x0805C194
        or int(action_end.get("amount_u16", -1)) != before_ready
        or not (int(action_end.get("after_flags1a", 0)) & 0x80)
        or bool(route_state.get("route_builder_called", True))
        or bool(route_state.get("reverse_path_called", True))
        or int(route_state.get("rand6_calls", -1)) != 0
        or int(route_state.get("rng_seed_before", -1)) != before_seed
        or int(route_state.get("rng_seed_after", -1)) != before_seed
        or bool(route_state.get("route_work_cleanup_executed", True))
    ):
        raise AssertionError(f"0x08030194 action-end tail mismatch\n{record}")
    if bool(record.get("post_step_contact_triggered", False)):
        raise AssertionError(f"0x08030194 direct move should not run post-step contact\n{record}")
    if (
        tuple(fx.battle.route_score_grid) != before_route_score
        or dict(fx.battle.route_work_snapshot) != before_route_work
        or tuple(fx.battle.route_reverse_dir_buffer) != before_reverse
        or bytes(fx.state.gba_officer_runtime_a_table_raw) != before_runtime_a
    ):
        raise AssertionError(f"0x08030194 changed route-work or runtime-A/facing state\n{record}")


def audit_move_optional_contact_output() -> None:
    fx = _new_fixture()
    fx.battle.current_battle_gate_active = True
    actor, actor_unit = fx.actor, fx.actor_unit
    target, target_unit = fx.target, fx.target_unit
    start_x, start_y = int(actor_unit.x), int(actor_unit.y)
    candidates = tuple(gba_battle_move_target_candidates(fx.state, int(actor.id)).get("candidates", ()))
    picked = None
    for cand in candidates:
        occupant_id = int(cand.get("occupant_id", -1) or -1)
        x, y = int(cand.get("x", -1)), int(cand.get("y", -1))
        if occupant_id < 0 and int(gba_battle_hex_distance(x, y, int(target_unit.x), int(target_unit.y))) == 1:
            picked = cand
            break
    if picked is None:
        raise AssertionError("move optional-contact audit has no empty adjacent target cell")
    before_troops = _troops(target_unit)
    output = cmd_gba_battle_selected_move(
        fx.state,
        int(actor.id),
        int(picked["x"]),
        int(picked["y"]),
        post_step_contact_decision_0803090c={
            "confirm_result_080b0108": 1,
            "manual_target_id": int(target.id),
        },
    )
    _assert_no_true_pending("move_optional_contact_output", getattr(fx.battle, "last_battle_move", {}))
    if t("battle.move.success", name=actor.name, start_x=start_x, start_y=start_y, final_x=int(picked["x"]), final_y=int(picked["y"])) not in output:
        raise AssertionError(f"move optional-contact output missing movement line\n{output}")
    if t("battle.attack.success", actor=actor.name, target=target.name) not in output:
        raise AssertionError(f"move optional-contact output missing attack line\n{output}")
    if _troops(target_unit) >= before_troops:
        raise AssertionError(f"move optional-contact did not damage target: {before_troops}->{_troops(target_unit)}\n{output}")
    move_record = dict(getattr(fx.battle, "last_battle_move", {}) or {})
    prompt = dict(move_record.get("optional_attack_prompt", {}) or {})
    contact = dict(move_record.get("post_step_contact", {}) or {})
    exact_prompt = dict(contact.get("optional_attack_prompt_0803090c", {}) or {})
    if (
        not bool(prompt.get("shown", False))
        or not bool(exact_prompt.get("accepted", False))
        or int(exact_prompt.get("dispatch_return_thumb", 0)) != 0x08030EC7
    ):
        raise AssertionError(f"0x0803090C explicit optional-attack trace mismatch: {move_record}")

    # Rejection still reaches the outer 0x0805C194 action end, but performs no
    # target damage and consumes no normal-attack RNG calls.
    rejected = _new_fixture()
    rejected.battle.current_battle_gate_active = True
    candidates = tuple(gba_battle_move_target_candidates(rejected.state, int(rejected.actor.id)).get("candidates", ()))
    reject_pick = next(
        (
            dict(cand) for cand in candidates
            if int(cand.get("occupant_id", -1) or -1) < 0
            and int(gba_battle_hex_distance(int(cand["x"]), int(cand["y"]), int(rejected.target_unit.x), int(rejected.target_unit.y))) == 1
        ),
        None,
    )
    if reject_pick is None:
        raise AssertionError("move rejection fixture has no adjacent empty cell")
    target_before = _troops(rejected.target_unit)
    cmd_gba_battle_selected_move(
        rejected.state,
        int(rejected.actor.id),
        int(reject_pick["x"]),
        int(reject_pick["y"]),
        post_step_contact_decision_0803090c={"confirm_result_080b0108": 0},
    )
    rejected_move = dict(getattr(rejected.battle, "last_battle_move", {}) or {})
    rejected_contact = dict(rejected_move.get("post_step_contact", {}) or {})
    rejected_prompt = dict(rejected_contact.get("optional_attack_prompt_0803090c", {}) or {})
    if (
        _troops(rejected.target_unit) != target_before
        or int(rejected.actor.battle_runtime_b16) != 0
        or not (int(rejected.actor.battle_runtime_flags1a) & 0x80)
        or bool(rejected_prompt.get("accepted", True))
        or str(dict(rejected_contact.get("attack", {}) or {}).get("blocked_reason", "")) != "0x080b0108_confirmation_rejected"
    ):
        raise AssertionError(f"0x0803090C confirmation rejection mismatch: {rejected_move}")

    # A qualifying prompt without an explicit lower result is an error, not an
    # implicit accept/reject fallback.
    missing = _new_fixture()
    missing.battle.current_battle_gate_active = True
    candidates = tuple(gba_battle_move_target_candidates(missing.state, int(missing.actor.id)).get("candidates", ()))
    missing_pick = next(
        (
            dict(cand) for cand in candidates
            if int(cand.get("occupant_id", -1) or -1) < 0
            and int(gba_battle_hex_distance(int(cand["x"]), int(cand["y"]), int(missing.target_unit.x), int(missing.target_unit.y))) == 1
        ),
        None,
    )
    if missing_pick is None:
        raise AssertionError("move missing-decision fixture has no adjacent empty cell")
    missing_target_before = _troops(missing.target_unit)
    try:
        cmd_gba_battle_selected_move(
            missing.state,
            int(missing.actor.id),
            int(missing_pick["x"]),
            int(missing_pick["y"]),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x0803090C missing confirmation selected a fallback")
    if _troops(missing.target_unit) != missing_target_before:
        raise AssertionError("0x0803090C missing confirmation applied an attack")


def audit_move_enemy_occupant_0805c68c_block() -> None:
    fx = _new_fixture()
    actor, actor_unit = fx.actor, fx.actor_unit
    target_unit = fx.target_unit
    before_xy = (int(actor_unit.x), int(actor_unit.y))
    target_xy = (int(target_unit.x), int(target_unit.y))
    output = cmd_gba_battle_selected_move(fx.state, int(actor.id), target_xy[0], target_xy[1])
    record = dict(getattr(fx.battle, "last_battle_move", {}) or {})
    after_xy = (int(actor_unit.x), int(actor_unit.y))
    if after_xy != before_xy:
        raise AssertionError(f"move entered enemy occupant cell: {before_xy}->{after_xy}; target={target_xy}\n{record}\n{output}")
    if bool(record.get("ok", False)):
        raise AssertionError(f"move to enemy occupant reported success\n{record}\n{output}")
    reason = str(record.get("blocked_reason", ""))
    if reason and reason not in {"opposite_side_occupant_0805c68c", "reverse_path_unreachable", "reverse_path_no_route"}:
        raise AssertionError(f"unexpected enemy occupant block reason: {reason}\n{record}\n{output}")
    _assert_no_true_pending("move_enemy_occupant_0805c68c_block", record)


def audit_move_occupant_side_from_battle_class_0805c68c() -> None:
    fx = _new_fixture()
    actor, actor_unit = fx.actor, fx.actor_unit
    target_unit = fx.target_unit
    target_xy = (int(target_unit.x), int(target_unit.y))
    target_unit.force_id = -1
    target_unit.entry_battle_class = 3
    occupants = _occupants_from_state(fx.state, int(actor.id))
    occ = occupants.get(target_xy)
    if occ is None:
        raise AssertionError(f"target occupant missing after class-only side setup: {target_xy}")
    if int(occ.side) != 1:
        raise AssertionError(f"class-only target side did not decode as side 1: {occ}")

    before_xy = (int(actor_unit.x), int(actor_unit.y))
    output = cmd_gba_battle_selected_move(fx.state, int(actor.id), target_xy[0], target_xy[1])
    record = dict(getattr(fx.battle, "last_battle_move", {}) or {})
    after_xy = (int(actor_unit.x), int(actor_unit.y))
    if after_xy != before_xy:
        raise AssertionError(f"class-only enemy occupant did not block move: {before_xy}->{after_xy}\n{record}\n{output}")
    reason = str(record.get("blocked_reason", ""))
    if reason and reason not in {"opposite_side_occupant_0805c68c", "reverse_path_unreachable", "reverse_path_no_route"}:
        raise AssertionError(f"class-only enemy occupant used wrong block reason\n{record}\n{output}")
    _assert_no_true_pending("move_occupant_side_from_battle_class_0805c68c", record)

    unknown = _new_fixture()
    unknown_unit = unknown.target_unit
    unknown_xy = (int(unknown_unit.x), int(unknown_unit.y))
    unknown_unit.force_id = -1
    unknown_unit.entry_battle_class = -1
    unknown_unit.battle_runtime_flags1a = -1
    unknown_unit.runtime_shell_snapshot = {}
    unknown_occ = _occupants_from_state(unknown.state, int(unknown.actor.id)).get(unknown_xy)
    if unknown_occ is None:
        raise AssertionError(f"unknown-side target occupant missing: {unknown_xy}")
    if int(unknown_occ.side) != -1:
        raise AssertionError(f"unknown-side occupant should stay -1 instead of falling back to side 0: {unknown_occ}")


def audit_local_target_dispatch_0802f7b4() -> None:
    def shaped_fixture(*, human: bool, actor_troops: int = 2000) -> tuple[BattleFixture, tuple[dict[str, Any], ...], tuple[int, ...]]:
        fx = _new_fixture(attacker_count=1, defender_count=2)
        actor, actor_unit = fx.actor, fx.actor_unit
        target_a, target_unit_a = fx.defenders[0]
        target_b, target_unit_b = fx.defenders[1]
        cells = _neighbor_cells(fx.battle, 5, 5)
        if len(cells) < 2:
            raise AssertionError("0x0802F7B4 fixture lacks two neighbor cells")
        _place_unit(fx.state, actor, actor_unit, 5, 5, troops=actor_troops, unit_type=2)
        _place_unit(fx.state, target_a, target_unit_a, cells[0][0], cells[0][1], troops=500, unit_type=1)
        _place_unit(fx.state, target_b, target_unit_b, cells[1][0], cells[1][1], troops=500, unit_type=1)
        raw = bytearray(bytes(fx.state.gba_global_02013500_raw))
        force_id = int(actor.force_id)
        if len(raw) <= 0x1D + force_id:
            raise AssertionError("0x0802F7B4 fixture global raw is truncated")
        raw[0x1D + force_id] = 1 if human else 0
        fx.state.gba_global_02013500_raw = bytes(raw)
        actor.battle_runtime_flags1a = int(actor.battle_runtime_flags1a) & ~0x10
        actor_unit.battle_runtime_flags1a = int(actor_unit.battle_runtime_flags1a) & ~0x10
        listing = battle_contact_module.gba_battle_local_enemy_list(fx.state, int(actor.id))
        candidates = tuple(dict(row) for row in tuple(listing.get("candidates", ())) or ())
        if len(candidates) != 2:
            raise AssertionError(f"0x0802F7B4 fixture candidate count mismatch: {listing}")
        ids = tuple(int(row["officer_id"]) for row in candidates) + (0xFFFF,) * 4
        return fx, candidates, ids

    # mode==1 bypasses human/delegated gates and directly applies id_list[0].
    fx, candidates, ids = shaped_fixture(human=True)
    direct = battle_contact_module.gba_battle_local_target_dispatch_0802f7b4(
        fx.state,
        int(fx.actor.id),
        1,
        ids,
        caller_return_thumb=0x08030EC7,
    )
    if (
        not bool(direct.get("applied", False))
        or str(direct.get("branch", "")) != "mode_1_direct_first_target"
        or int(direct.get("target_officer_id", -1)) != int(ids[0])
        or int(direct.get("internal_attack_return_thumb", 0)) != 0x0802F7E1
        or int(dict(direct.get("native_return", {})).get("caller_return_thumb", 0)) != 0x08030EC7
    ):
        raise AssertionError(f"0x0802F7B4 direct branch mismatch: {direct}")

    # Manual accept, invalid-cell retry, and nonzero cancel preserve the cursor
    # loop's exact first-six validation and overlay cleanup semantics.
    fx, candidates, ids = shaped_fixture(human=True)
    picked = candidates[1]
    manual = battle_contact_module.gba_battle_local_target_dispatch_0802f7b4(
        fx.state,
        int(fx.actor.id),
        2,
        ids,
        chooser_steps_080bcc28=({
            "return_value": 0,
            "x": int(picked["x"]),
            "y": int(picked["y"]),
            "occupant_id_0803df98": int(picked["officer_id"]),
        },),
    )
    if (
        str(manual.get("branch", "")) != "manual_cursor_loop"
        or int(manual.get("target_officer_id", -1)) != int(picked["officer_id"])
        or int(manual.get("internal_attack_return_thumb", 0)) != 0x0802F8B1
    ):
        raise AssertionError(f"0x0802F7B4 manual accept mismatch: {manual}")

    fx, candidates, ids = shaped_fixture(human=True)
    picked = candidates[0]
    retry = battle_contact_module.gba_battle_local_target_dispatch_0802f7b4(
        fx.state,
        int(fx.actor.id),
        2,
        ids,
        chooser_steps_080bcc28=(
            {"return_value": 0, "x": int(fx.actor_unit.x), "y": int(fx.actor_unit.y)},
            {
                "return_value": 0,
                "x": int(picked["x"]),
                "y": int(picked["y"]),
                "occupant_id_0803df98": int(picked["officer_id"]),
            },
        ),
    )
    retry_rows = tuple(retry.get("chooser_trace", ()) or ())
    if (
        len(retry_rows) != 2
        or str(retry_rows[0].get("result", "")) != "retry_not_in_first_six_ids"
        or str(retry_rows[1].get("result", "")) != "accepted"
    ):
        raise AssertionError(f"0x0802F7B4 manual retry mismatch: {retry}")

    fx, _candidates, ids = shaped_fixture(human=True)
    seed_before = int(rng.get_seed32())
    canceled = battle_contact_module.gba_battle_local_target_dispatch_0802f7b4(
        fx.state,
        int(fx.actor.id),
        2,
        ids,
        chooser_steps_080bcc28=({"return_value": 1},),
    )
    diff = dict(canceled.get("state_diff", {}) or {})
    if (
        not bool(canceled.get("canceled", False))
        or tuple(diff.get("runtime_a_changed_offsets", ()))
        or tuple(diff.get("runtime_b_changed_offsets", ()))
        or tuple(diff.get("battle_global_changed_offsets", ()))
        or not bool(diff.get("route_work_unchanged", False))
        or int(rng.get_seed32()) != seed_before
    ):
        raise AssertionError(f"0x0802F7B4 cancel state diff mismatch: {canceled}")

    # Nonhuman/delegated auto path gates at <=1500 troops and otherwise picks
    # the later candidate on equal runtime-B +0x12 values.
    fx, _candidates, ids = shaped_fixture(human=False, actor_troops=1500)
    seed_before = int(rng.get_seed32())
    blocked = battle_contact_module.gba_battle_local_target_dispatch_0802f7b4(
        fx.state,
        int(fx.actor.id),
        2,
        ids,
    )
    if (
        bool(blocked.get("applied", False))
        or str(blocked.get("blocked_reason", "")) != "actor_runtime_b12_le_0x05dc"
        or int(rng.get_seed32()) != seed_before
    ):
        raise AssertionError(f"0x0802F7B4 <=1500 gate mismatch: {blocked}")
    fx, candidates, ids = shaped_fixture(human=False, actor_troops=1501)
    weakest = battle_contact_module.gba_battle_local_target_dispatch_0802f7b4(
        fx.state,
        int(fx.actor.id),
        2,
        ids,
    )
    if (
        int(weakest.get("target_officer_id", -1)) != int(candidates[1]["officer_id"])
        or int(weakest.get("internal_attack_return_thumb", 0)) != 0x0802F99B
        or not bool(tuple(weakest.get("chooser_trace", ()) or ())[-1].get("replaced_on_less_or_equal", False))
    ):
        raise AssertionError(f"0x0802F7B4 later-equal weakest mismatch: {weakest}")


def audit_lightning_08055cbc_08056340() -> None:
    def new_lightning_fixture() -> BattleFixture:
        fx = _new_fixture(attacker_count=2, defender_count=1)
        raw = bytearray(bytes(fx.battle.gba_current_city_work_raw))
        if len(raw) != 0x64:
            raise AssertionError("lightning fixture lacks 0x0200F3EC raw work")
        raw[0x0D] = 4
        raw[0x10] = 1
        fx.battle.gba_current_city_work_raw = bytes(raw)
        fx.battle.terrain_mode_flag = 1
        fx.battle.side_local_food_by_side = {0: 1000, 1: 1000}
        fx.battle.current_selected_officer_id = int(fx.actor.id)
        fx.actor.gba_runtime_a_capability_flags = (
            int(fx.actor.gba_runtime_a_capability_flags) | (1 << 23)
        )
        return fx

    class NoRng:
        def rand(self, upper: int) -> int:
            raise AssertionError(f"cancel branch consumed RNG({upper})")

    fx = new_lightning_fixture()
    availability = battle_loop_module.gba_battle_lightning_availability_08055cbc(
        fx.state,
        int(fx.actor.id),
    )
    if (
        not bool(availability.get("allowed", False))
        or int(availability.get("weather_0200f3ec_0d", -1)) != 4
        or int(dict(availability.get("capability_0804dd68", {})).get("return_value", 0)) != 1
    ):
        raise AssertionError(f"0x08055CBC availability mismatch: {availability}")

    # Confirmation zero returns without action-end, gameplay state or RNG.
    fx = new_lightning_fixture()
    before_cancel = (
        bytes(fx.state.gba_officer_runtime_a_table_raw),
        bytes(fx.state.gba_officer_runtime_b_table_raw),
        bytes(fx.battle.gba_current_city_work_raw),
        int(fx.actor.battle_runtime_b16),
        int(fx.actor.battle_runtime_flags1a),
        int(fx.actor_unit.soldiers),
    )
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = NoRng()
    try:
        canceled = battle_loop_module.gba_battle_lightning_confirm_wrapper_08056340(
            fx.state,
            int(fx.actor.id),
            confirm_result_080b0108=False,
        )
    finally:
        battle_loop_module.rng = original_rng
    after_cancel = (
        bytes(fx.state.gba_officer_runtime_a_table_raw),
        bytes(fx.state.gba_officer_runtime_b_table_raw),
        bytes(fx.battle.gba_current_city_work_raw),
        int(fx.actor.battle_runtime_b16),
        int(fx.actor.battle_runtime_flags1a),
        int(fx.actor_unit.soldiers),
    )
    if (
        str(canceled.get("branch", "")) != "confirmation_zero_no_apply"
        or dict(canceled.get("shared_apply_080562d4", {}))
        or before_cancel != after_cancel
    ):
        raise AssertionError(f"0x08056340 cancel state mismatch: {canceled}")

    # 0..9 selects self with one RNG call.  Native state order is action-end,
    # caster wait=50, then the struck linked chain loses 35 and gains one.
    fx = new_lightning_fixture()
    fx.actor.battle_runtime_flags1a |= 0x40
    fx.actor_unit.battle_runtime_flags1a |= 0x40
    before_self = {
        "runtime_a": bytes(fx.state.gba_officer_runtime_a_table_raw),
        "runtime_b": bytes(fx.state.gba_officer_runtime_b_table_raw),
        "global": bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b""),
        "city_work": bytes(fx.battle.gba_current_city_work_raw),
        "battle_work": bytes(fx.battle.gba_current_battle_work_raw),
        "init_work": bytes(fx.battle.battle_template_init_block),
        "route": repr((
            getattr(fx.battle, "route_score_grid", ()),
            getattr(fx.battle, "route_reverse_dir_buffer", ()),
            getattr(fx.battle, "route_work_snapshot", {}),
            getattr(fx.battle, "last_route_build", {}),
        )),
        "xy_facing": (
            int(fx.actor_unit.x),
            int(fx.actor_unit.y),
            int(getattr(fx.actor_unit, "facing", -1)),
        ),
        "fire": repr(getattr(fx.battle, "fire_cells", ())),
        "terrain_low": bytes(fx.battle.terrain_low_layer),
        "terrain_high": bytes(fx.battle.terrain_high_layer),
    }
    sequence = _SeqRng((5,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        self_hit = battle_loop_module.gba_battle_lightning_shared_apply_080562d4(
            fx.state,
            int(fx.actor.id),
        )
    finally:
        battle_loop_module.rng = original_rng
    after_city_work = bytes(fx.battle.gba_current_city_work_raw)
    city_work_changed = tuple(
        index
        for index, pair in enumerate(zip(before_self["city_work"], after_city_work))
        if pair[0] != pair[1]
    )
    if (
        int(self_hit.get("target_officer_id", -1)) != int(fx.actor.id)
        or int(self_hit.get("rng_call_count", -1)) != 1
        or sequence._index != 1
        or int(fx.actor_unit.soldiers) != 70
        or int(fx.actor.battle_runtime_b15) != 85
        or int(fx.actor.battle_runtime_b17) != 16
        or (int(fx.actor.runtime_flags) & 7) != 7
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or int(fx.actor.battle_side_cost_byte) != 5
        or int(fx.battle.side_local_food_by_side[0]) != 500
        or bool(dict(self_hit.get("gameplay_apply_080560a0", {})).get("route_work_write_called", True))
        or bytes(fx.state.gba_officer_runtime_a_table_raw) != before_self["runtime_a"]
        or bytes(fx.state.gba_officer_runtime_b_table_raw) == before_self["runtime_b"]
        or bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"") != before_self["global"]
        or bytes(fx.battle.gba_current_battle_work_raw) != before_self["battle_work"]
        or bytes(fx.battle.battle_template_init_block) != before_self["init_work"]
        or not city_work_changed
        or not set(city_work_changed).issubset({0x2E, 0x2F})
        or repr((
            getattr(fx.battle, "route_score_grid", ()),
            getattr(fx.battle, "route_reverse_dir_buffer", ()),
            getattr(fx.battle, "route_work_snapshot", {}),
            getattr(fx.battle, "last_route_build", {}),
        )) != before_self["route"]
        or (
            int(fx.actor_unit.x),
            int(fx.actor_unit.y),
            int(getattr(fx.actor_unit, "facing", -1)),
        ) != before_self["xy_facing"]
        or repr(getattr(fx.battle, "fire_cells", ())) != before_self["fire"]
        or bytes(fx.battle.terrain_low_layer) != before_self["terrain_low"]
        or bytes(fx.battle.terrain_high_layer) != before_self["terrain_high"]
    ):
        raise AssertionError(f"0x080562D4 self-hit state mismatch: {self_hit}")

    # 10..29 selects the same-side y-major scratch list; 30..99 selects the
    # enemy list.  Both consume exactly one extra rand(count).
    fx = new_lightning_fixture()
    same_list = battle_loop_module.gba_battle_lightning_target_list_08055d24(
        fx.state,
        int(fx.actor.id),
        0,
    )
    same_ids = tuple(int(value) for value in same_list["target_officer_ids"])
    sequence = _SeqRng((15, 1))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        ally = battle_loop_module.gba_battle_lightning_target_chooser_08055e4c(
            fx.state,
            int(fx.actor.id),
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        len(same_ids) != 2
        or int(ally.get("target_officer_id", -1)) != same_ids[1]
        or int(ally.get("rng_call_count", -1)) != 2
        or sequence._index != 2
    ):
        raise AssertionError(f"0x08055E4C same-side branch mismatch: {ally}")

    fx = new_lightning_fixture()
    sequence = _SeqRng((50, 0))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        enemy_hit = battle_loop_module.gba_battle_lightning_shared_apply_080562d4(
            fx.state,
            int(fx.actor.id),
        )
    finally:
        battle_loop_module.rng = original_rng
    enemy_apply = dict(enemy_hit.get("gameplay_apply_080560a0", {}) or {})
    if (
        int(enemy_hit.get("target_officer_id", -1)) != int(fx.target.id)
        or int(enemy_hit.get("rng_call_count", -1)) != 2
        or sequence._index != 2
        or int(fx.target_unit.soldiers) != 70
        or int(fx.actor.battle_runtime_b15) != 100
        or int(fx.actor.battle_side_cost_byte) != 10
        or bool(enemy_apply.get("same_side", True))
    ):
        raise AssertionError(f"0x080562D4 enemy-hit state mismatch: {enemy_hit}")

    # A zero-sized list still executes rand(0) without advancing RNG and reads
    # stale 0x020106A8[0].  Python requires that stale halfword explicitly.
    fx = new_lightning_fixture()
    _place_unit(fx.state, fx.target, fx.target_unit, -1, -1, troops=0, unit_type=1)
    sequence = _SeqRng((50,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        try:
            battle_loop_module.gba_battle_lightning_target_chooser_08055e4c(
                fx.state,
                int(fx.actor.id),
            )
        except ValueError:
            pass
        else:
            raise AssertionError("0x08055E4C zero-count branch invented a target fallback")
    finally:
        battle_loop_module.rng = original_rng
    if sequence._index != 1:
        raise AssertionError("0x08071500(0) consumed a deterministic RNG value")
    sequence = _SeqRng((50,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        stale = battle_loop_module.gba_battle_lightning_target_chooser_08055e4c(
            fx.state,
            int(fx.actor.id),
            stale_target_scratch_020106a8_u16=int(fx.actor.id),
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        int(stale.get("target_officer_id", -1)) != int(fx.actor.id)
        or not bool(stale.get("stale_target_scratch_read", False))
        or int(stale.get("rng_call_count", -1)) != 1
        or sequence._index != 1
    ):
        raise AssertionError(f"0x08055E4C stale scratch branch mismatch: {stale}")

    # Raw strategy slot 7 and the COM selector both reach 0x080562D4.
    fx = new_lightning_fixture()
    sequence = _SeqRng((50, 0))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        manual = battle_loop_module._battle_primary_handler_080cbb40(
            fx.state,
            fx.battle,
            0,
            {
                "availability_trace_08056c84": {
                    "return_value": 1,
                    "availability_flags_u16": (0, 0, 0, 0, 0, 0, 0, 1, 0),
                },
                "menu_local_xy_080363a8": (10, 6),
                "visible_choice_080bf360": 0,
                "executable_subhandler_call_080cbb34": {
                    "confirm_result_080b0108": True,
                },
            },
        )
    finally:
        battle_loop_module.rng = original_rng
    manual_child = dict(dict(manual.get("nested_handler", {})).get("trace", {}) or {})
    manual_apply = dict(manual_child.get("shared_apply_080562d4", {}) or {})
    if (
        int(manual.get("selected_raw_slot", -1)) != 7
        or int(manual.get("selected_command_id", -1)) != 18
        or int(manual.get("selected_dispatch_ptr_thumb", 0)) != 0x08056341
        or int(manual_child.get("handler_addr", 0)) != 0x08056340
        or int(manual_apply.get("shared_apply_addr", 0)) != 0x080562D4
        or int(fx.target_unit.soldiers) != 70
        or int(fx.actor.battle_runtime_b16) != 0
    ):
        raise AssertionError(f"0x08056E5C slot-7 executable bridge mismatch: {manual}")

    fx = new_lightning_fixture()
    fx.battle.last_ai_strategy_scratch = {
        "efb0": 100,
        "efb8_selected_strength_plus1_0805acf8": 700,
    }
    actions = []
    sequence = _SeqRng((4,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        early_rejected = battle_loop_module._try_battle_ai_tricks_08027960(
            fx.state,
            fx.battle,
            fx.actor,
            fx.actor_unit,
            0,
            1,
            actions,
            ladder_name="LIGHTNING_AUDIT",
            ladder_addr=0x08022570,
        )
    finally:
        battle_loop_module.rng = original_rng
    early_gate = dict(getattr(fx.battle, "last_ai_trick_root_gate_08027960", {}) or {})
    if (
        early_rejected
        or actions
        or sequence._index != 1
        or str(early_gate.get("branch", "")) != "0x08071468_5_nonzero_return_zero"
    ):
        raise AssertionError(f"0x08027960 five-percent reject mismatch: {early_gate}")

    fx = new_lightning_fixture()
    fx.battle.last_ai_strategy_scratch = {
        "efb0": 50,
        "efb8_selected_strength_plus1_0805acf8": 0x4651,
    }
    actions = []
    sequence = _SeqRng((5,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        ratio_rejected = battle_loop_module._try_battle_ai_tricks_08027960(
            fx.state,
            fx.battle,
            fx.actor,
            fx.actor_unit,
            0,
            1,
            actions,
            ladder_name="LIGHTNING_AUDIT",
            ladder_addr=0x08022570,
        )
    finally:
        battle_loop_module.rng = original_rng
    ratio_gate = dict(getattr(fx.battle, "last_ai_trick_root_gate_08027960", {}) or {})
    if (
        ratio_rejected
        or actions
        or sequence._index != 1
        or str(ratio_gate.get("branch", "")) != "ratio_gate_rejected"
    ):
        raise AssertionError(f"0x08027960 ratio reject mismatch: {ratio_gate}")

    fx = new_lightning_fixture()
    fx.battle.last_ai_strategy_scratch = {
        "efb0": 100,
        "efb8_selected_strength_plus1_0805acf8": 700,
    }
    actions: list[dict[str, Any]] = []
    sequence = _SeqRng((5, 50, 0))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        ai_applied = battle_loop_module._try_battle_ai_tricks_08027960(
            fx.state,
            fx.battle,
            fx.actor,
            fx.actor_unit,
            0,
            1,
            actions,
            ladder_name="LIGHTNING_AUDIT",
            ladder_addr=0x08022570,
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        not ai_applied
        or len(actions) != 1
        or str(actions[0].get("action", "")) != "lightning"
        or int(dict(actions[0].get("detail", {})).get("shared_apply_addr", 0)) != 0x080562D4
        or int(dict(getattr(fx.battle, "last_ai_lightning_gate_08024f18", {})).get("return_value", 0)) != 1
        or sequence._index != 3
    ):
        raise AssertionError(f"0x08027960 lightning-first COM branch mismatch: {actions}")
    for language, expected_label in (
        ("chs", "落雷"),
        ("cht", "落雷"),
        ("ja", "落雷"),
        ("en", "Lightning"),
    ):
        set_language(language)
        rendered = battle_loop_module._format_gba_battle_scene_action(actions[0])
        if expected_label not in rendered or "battle.action.lightning" in rendered:
            raise AssertionError(f"{language} lightning action log mismatch: {rendered}")
    set_language("chs")


def audit_ceasefire_negotiation_08059108_0805a528() -> None:
    def human_flags(*force_ids: int) -> tuple[int, ...]:
        values = [0] * 256
        for force_id in force_ids:
            values[int(force_id) & 0xFF] = 1
        return tuple(values)

    def route_snapshot(fx: BattleFixture) -> str:
        return repr((
            getattr(fx.battle, "route_score_grid", ()),
            getattr(fx.battle, "route_reverse_dir_buffer", ()),
            getattr(fx.battle, "route_work_snapshot", {}),
            getattr(fx.battle, "last_route_build", {}),
        ))

    def raw_snapshot(fx: BattleFixture) -> dict[str, Any]:
        return {
            "runtime_a": bytes(getattr(fx.state, "gba_officer_runtime_a_table_raw", b"") or b""),
            "runtime_b": bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b""),
            "global": bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b""),
            "city_table": bytes(getattr(fx.state, "gba_city_runtime_table_raw", b"") or b""),
            "city_work": bytes(fx.battle.gba_current_city_work_raw),
            "battle_work": bytes(fx.battle.gba_current_battle_work_raw),
            "route": route_snapshot(fx),
            "positions": tuple(
                (
                    int(getattr(unit, "officer_id", -1)),
                    int(getattr(unit, "x", -1)),
                    int(getattr(unit, "y", -1)),
                    int(getattr(unit, "facing", -1)),
                )
                for unit in tuple(fx.battle.units)
            ),
        }

    def changed_offsets(before: bytes, after: bytes) -> tuple[int, ...]:
        if len(before) != len(after):
            raise AssertionError(f"raw mirror length changed: {len(before)} != {len(after)}")
        return tuple(index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1])

    def sync_runtime_b_fixture(fx: BattleFixture) -> None:
        for officer, _unit in tuple(fx.attackers) + tuple(fx.defenders):
            battle_loop_module._battle_ai_patch_runtime_b_raw_field(
                fx.state,
                officer,
                int(officer.id),
                offset=0x16,
                size=1,
                value=int(officer.battle_runtime_b16),
                label="ceasefire negotiation audit readiness seed",
            )
            battle_loop_module._battle_ai_patch_runtime_b_raw_field(
                fx.state,
                officer,
                int(officer.id),
                offset=0x1A,
                size=2,
                value=int(officer.battle_runtime_flags1a),
                label="ceasefire negotiation audit flag seed",
            )

    def run_wrapper(
        fx: BattleFixture,
        actor: Any,
        raw_slot: int,
        child_args: dict[str, Any],
        rng_values: tuple[int, ...],
    ) -> tuple[dict[str, Any], _SeqRng]:
        fx.battle.current_selected_officer_id = int(actor.id)
        sequence = _SeqRng(rng_values)
        original_rng = battle_loop_module.rng
        battle_loop_module.rng = sequence
        try:
            result = battle_loop_module._battle_primary_handler_080cbb40(
                fx.state,
                fx.battle,
                2,
                {
                    "availability_trace_0805a3b8": {
                        "return_value": 3,
                        "availability_flags_u16": (1, 1, 1),
                    },
                    "menu_local_xy_080363a8": (10, 6),
                    "visible_choice_080bf360": int(raw_slot),
                    "executable_subhandler_call_080cbb34": dict(child_args),
                },
            )
        finally:
            battle_loop_module.rng = original_rng
        return dict(result), sequence

    def nested_trace(wrapper: dict[str, Any]) -> dict[str, Any]:
        nested = dict(wrapper.get("nested_handler", {}) or {})
        if (
            str(nested.get("call_mode", "")) != "executable_handler"
            or bool(wrapper.get("nested_handler_side_effects_excluded", True))
            or int(nested.get("indirect_call_addr", 0)) != 0x080CBB34
        ):
            raise AssertionError(f"0x0805A528 executable nested bridge mismatch: {wrapper}")
        return dict(nested.get("trace", {}) or {})

    # 0x08059108 always calls 0x08071468(10), hence rand(100), first.  A
    # nonzero result then rolls
    # rand(candidate_count); accepted auto envoys do not enter 0x08059238.
    fx = _new_fixture()
    fx.actor.gba_runtime_a_capability_flags = int(fx.actor.gba_runtime_a_capability_flags) | 1
    fx.actor.battle_runtime_flags1a = int(fx.actor.battle_runtime_flags1a) & ~0x20
    fx.actor_unit.battle_runtime_flags1a = int(fx.actor_unit.battle_runtime_flags1a) & ~0x20
    sequence = _SeqRng((0, 0))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        envoy = battle_loop_module.gba_battle_negotiation_envoy_resolver_080592b0(
            fx.state,
            fx.battle,
            0,
            0,
            {"auto_confirm_result_080b00d8": 1},
        )
    finally:
        battle_loop_module.rng = original_rng
    envoy_rng = tuple(dict(row) for row in tuple(envoy.get("rng_calls", ()) or ()))
    if (
        int(envoy.get("return_value_u16", 0xFFFF)) != int(fx.actor.id)
        or int(envoy.get("rng_call_count", -1)) != 2
        or sequence._index != 2
        or tuple(int(row.get("argument_u16", -1)) for row in envoy_rng) != (10, 1)
        or tuple(int(row.get("rng_upper", -1)) for row in envoy_rng) != (100, 1)
        or dict(envoy.get("manual_chooser_08059238", {}))
    ):
        raise AssertionError(f"0x08059108 auto-envoy RNG order mismatch: {envoy}")

    # With an empty 0x080409BC list, the ROM still calls 0x08071500(0), which
    # returns zero without advancing RNG, then reads the stale sp+8 halfword.
    # The reconstruction requires that stale value explicitly.
    fx = _new_fixture()
    sequence = _SeqRng((0,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        stale_envoy = battle_loop_module.gba_battle_negotiation_envoy_resolver_080592b0(
            fx.state,
            fx.battle,
            0,
            0,
            {
                "stale_auto_candidate_stack_u16": int(fx.actor.id),
                "auto_confirm_result_080b00d8": 1,
            },
        )
    finally:
        battle_loop_module.rng = original_rng
    stale_rng = tuple(dict(row) for row in tuple(stale_envoy.get("rng_calls", ()) or ()))
    if (
        int(stale_envoy.get("return_value_u16", 0xFFFF)) != int(fx.actor.id)
        or not bool(stale_envoy.get("stale_auto_candidate_stack_sp_plus_8_read", False))
        or tuple(int(row.get("argument_u16", -1)) for row in stale_rng) != (10, 0)
        or tuple(int(row.get("rng_upper", -1)) for row in stale_rng) != (100, 0)
        or bool(stale_rng[1].get("rng_consumed", True))
        or sequence._index != 1
    ):
        raise AssertionError(f"0x08059108 empty-list stale-stack branch mismatch: {stale_envoy}")

    # The manual branch consumes only the rand(100) inside 0x08071468(10),
    # accepts FFFF as cancellation,
    # and does not end an action or touch any native raw mirror.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    before = raw_snapshot(fx)
    canceled, sequence = run_wrapper(
        fx,
        fx.actor,
        0,
        {"envoy_resolution_080592b0": {"manual_envoy_officer_id_080af800": 0xFFFF}},
        (50,),
    )
    after = raw_snapshot(fx)
    canceled_child = nested_trace(canceled)
    if (
        str(canceled_child.get("branch", "")) != "envoy_cancel_0xffff"
        or bool(canceled_child.get("action_consumed", True))
        or sequence._index != 1
        or before != after
    ):
        raise AssertionError(f"0x08059654 envoy-cancel/raw-diff mismatch: {canceled}")

    # 降伏勧告: the side-1 envoy spends its action immediately after envoy
    # selection.  Acceptance writes 0200F450[5:7]=01 03, ends every mode-0
    # linked group and settles that group into the current battle city.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    before = raw_snapshot(fx)
    result, sequence = run_wrapper(
        fx,
        fx.target,
        0,
        {
            "envoy_resolution_080592b0": {
                "manual_envoy_officer_id_080af800": int(fx.target.id),
            },
            "acceptance_confirm_result_080b0108": 1,
            "human_force_flags_0201351d": human_flags(int(fx.battle.attacker_force_id)),
        },
        (50,),
    )
    after = raw_snapshot(fx)
    child = nested_trace(result)
    result_diff = changed_offsets(before["battle_work"], after["battle_work"])
    runtime_b_diff = changed_offsets(before["runtime_b"], after["runtime_b"])
    attacker_b16 = (int(fx.actor.id) - 1) * 0x1C + 0x16
    attacker_b1a = (int(fx.actor.id) - 1) * 0x1C + 0x1A
    envoy_b16 = (int(fx.target.id) - 1) * 0x1C + 0x16
    envoy_b1a = (int(fx.target.id) - 1) * 0x1C + 0x1A
    if (
        int(result.get("selected_raw_slot", -1)) != 0
        or int(result.get("selected_command_id", -1)) != 27
        or int(result.get("selected_dispatch_ptr_thumb", 0)) != 0x08059655
        or str(child.get("branch", "")) != "success_apply"
        or not bool(child.get("applied", False))
        or tuple(after["battle_work"][5:7]) != (1, 3)
        or result_diff != (5, 6)
        or sequence._index != 1
        or not {attacker_b16, attacker_b1a, envoy_b16, envoy_b1a}.issubset(set(runtime_b_diff))
        or bytes(after["runtime_a"]) == bytes(before["runtime_a"])
        or after["global"] != before["global"]
        or after["city_work"] != before["city_work"]
        or after["route"] != before["route"]
        or int(fx.actor.battle_runtime_b16) != 0
        or int(fx.target.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or (int(fx.target.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(
            "0x08059654 success apply/raw-diff mismatch: "
            f"result_diff={result_diff}, runtime_b_diff={runtime_b_diff}, "
            f"runtime_a_changed={after['runtime_a'] != before['runtime_a']}, "
            f"global_changed={after['global'] != before['global']}, "
            f"city_work_changed={after['city_work'] != before['city_work']}, "
            f"route_changed={after['route'] != before['route']}, "
            f"actor_b16={fx.actor.battle_runtime_b16}, target_b16={fx.target.battle_runtime_b16}, "
            f"actor_flags=0x{int(fx.actor.battle_runtime_flags1a):04X}, "
            f"target_flags=0x{int(fx.target.battle_runtime_flags1a):04X}"
        )

    # A rejection still consumes the selected envoy's action, but leaves the
    # result bytes, strategic placement and resources unchanged.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    before = raw_snapshot(fx)
    rejected, sequence = run_wrapper(
        fx,
        fx.target,
        0,
        {
            "envoy_resolution_080592b0": {
                "manual_envoy_officer_id_080af800": int(fx.target.id),
            },
            "acceptance_confirm_result_080b0108": 0,
            "human_force_flags_0201351d": human_flags(int(fx.battle.attacker_force_id)),
        },
        (50,),
    )
    after = raw_snapshot(fx)
    rejected_child = nested_trace(rejected)
    if (
        str(rejected_child.get("branch", "")) != "negotiation_failed"
        or bool(rejected_child.get("applied", True))
        or after["battle_work"] != before["battle_work"]
        or after["runtime_a"] != before["runtime_a"]
        or after["city_table"] != before["city_table"]
        or after["city_work"] != before["city_work"]
        or after["route"] != before["route"]
        or sequence._index != 1
        or int(fx.target.battle_runtime_b16) != 0
        or (int(fx.target.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"0x08059654 rejection timing mismatch: {rejected_child}")

    # Accepting 降伏勧告 with no selector-5 city converts to the native failed
    # outcome after action-end; it does not invent a destination.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    current_city = fx.state.get_city(int(fx.battle.current_battle_city_id))
    current_city.connected_cities = []
    before = raw_snapshot(fx)
    no_city, sequence = run_wrapper(
        fx,
        fx.target,
        0,
        {
            "envoy_resolution_080592b0": {
                "manual_envoy_officer_id_080af800": int(fx.target.id),
            },
            "acceptance_confirm_result_080b0108": 1,
            "human_force_flags_0201351d": human_flags(int(fx.battle.attacker_force_id)),
        },
        (50,),
    )
    after = raw_snapshot(fx)
    no_city_child = nested_trace(no_city)
    no_city_outcome = dict(no_city_child.get("outcome", {}) or {})
    if (
        str(no_city_child.get("branch", "")) != "negotiation_failed"
        or str(no_city_outcome.get("branch", "")) != "player_confirm_accept_but_no_selector5_city"
        or int(dict(no_city_outcome.get("city_gate_080594c4", {})).get("value", -1)) != 0
        or after["battle_work"] != before["battle_work"]
        or after["runtime_a"] != before["runtime_a"]
        or after["city_table"] != before["city_table"]
        or after["route"] != before["route"]
        or sequence._index != 1
        or int(fx.target.battle_runtime_b16) != 0
    ):
        raise AssertionError(f"0x080594C4 no-city failure mismatch: {no_city_child}")

    # 開城: acceptance applies 0x08059A28 before the final action-end.  It
    # empties side 0's local gold/food into side 1, writes 01 02, and moves
    # the mode-0 linked group to the exact selector-1 destination.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    before_gold = tuple(
        int(battle_loop_module.gba_battle_side_local_gold_getter(fx.state, side)["value"])
        for side in (0, 1)
    )
    before_food = tuple(
        int(battle_loop_module.gba_battle_side_local_food_getter(fx.state, side)["value"])
        for side in (0, 1)
    )
    before = raw_snapshot(fx)
    opened, sequence = run_wrapper(
        fx,
        fx.actor,
        1,
        {
            "envoy_resolution_080592b0": {
                "manual_envoy_officer_id_080af800": int(fx.actor.id),
            },
            "acceptance_confirm_result_080b0108": 1,
            "human_force_flags_0201351d": human_flags(int(fx.battle.defender_force_id)),
        },
        (50,),
    )
    after = raw_snapshot(fx)
    opened_child = nested_trace(opened)
    opened_apply = dict(opened_child.get("apply_08059a28", {}) or {})
    opened_destination = int(dict(opened_apply.get("chooser", {}) or {}).get("selected_city_id", 0xFF))
    after_gold = tuple(
        int(battle_loop_module.gba_battle_side_local_gold_getter(fx.state, side)["value"])
        for side in (0, 1)
    )
    after_food = tuple(
        int(battle_loop_module.gba_battle_side_local_food_getter(fx.state, side)["value"])
        for side in (0, 1)
    )
    if (
        int(opened.get("selected_raw_slot", -1)) != 1
        or int(opened.get("selected_command_id", -1)) != 28
        or int(opened.get("selected_dispatch_ptr_thumb", 0)) != 0x08059C65
        or str(opened_child.get("branch", "")) != "success_apply"
        or tuple(after["battle_work"][5:7]) != (1, 2)
        or changed_offsets(before["battle_work"], after["battle_work"]) != (5, 6)
        or sequence._index != 1
        or after_gold[0] != 0
        or after_food[0] != 0
        or after_gold[1] != min(9999, before_gold[0] + before_gold[1])
        or after_food[1] != min(9999, before_food[0] + before_food[1])
        or opened_destination not in tuple(
            int(value)
            for value in tuple(dict(opened_apply.get("city_list_080ac36c", {})).get("candidate_city_ids", ()) or ())
        )
        or int(getattr(fx.actor, "city_id", -1)) != opened_destination
        or bytes(after["runtime_a"]) != bytes(before["runtime_a"])
        or bytes(after["runtime_b"]) == bytes(before["runtime_b"])
        or bytes(after["city_table"]) == bytes(before["city_table"])
        or after["route"] != before["route"]
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x88) != 0x88
    ):
        raise AssertionError(f"0x08059C64 success apply/raw-diff mismatch: {opened_child}")

    # 和議: canceling either payment precedes envoy selection and action-end.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    before = raw_snapshot(fx)
    sequence = _SeqRng(())
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        payment_cancel = battle_loop_module.gba_battle_peace_handler_0805a244(
            fx.state,
            int(fx.actor.id),
            {"payment_gold_080e2838": 0xFFFF},
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        str(payment_cancel.get("branch", "")) != "gold_payment_cancel_0xffff"
        or bool(payment_cancel.get("action_consumed", True))
        or sequence._index != 0
        or raw_snapshot(fx) != before
    ):
        raise AssertionError(f"0x08059E58 payment cancel mismatch: {payment_cancel}")

    # Successful peace transfers only the selected payment, writes 00 06,
    # settles mode 3, and consumes the actor action at the end.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    battle_loop_module.gba_battle_side_local_gold_setter(fx.state, 0, 100)
    battle_loop_module.gba_battle_side_local_food_setter(fx.state, 0, 200)
    battle_loop_module.gba_battle_side_local_gold_setter(fx.state, 1, 300)
    battle_loop_module.gba_battle_side_local_food_setter(fx.state, 1, 400)
    before = raw_snapshot(fx)
    peace, sequence = run_wrapper(
        fx,
        fx.actor,
        2,
        {
            "payment_gold_080e2838": 10,
            "payment_food_080e2854": 20,
            "envoy_resolution_080592b0": {
                "manual_envoy_officer_id_080af800": int(fx.actor.id),
            },
            "acceptance_confirm_result_080b0108": 1,
            "destination_city_id_080bf7d8": 24,
            "human_force_flags_0201351d": human_flags(int(fx.battle.defender_force_id)),
        },
        (50,),
    )
    after = raw_snapshot(fx)
    peace_child = nested_trace(peace)
    peace_apply = dict(peace_child.get("apply_0805a010", {}) or {})
    if (
        int(peace.get("selected_raw_slot", -1)) != 2
        or int(peace.get("selected_command_id", -1)) != 29
        or int(peace.get("selected_dispatch_ptr_thumb", 0)) != 0x0805A245
        or str(peace_child.get("branch", "")) != "success_apply"
        or tuple(after["battle_work"][5:7]) != (0, 6)
        or changed_offsets(before["battle_work"], after["battle_work"]) != (5, 6)
        or sequence._index != 1
        or int(battle_loop_module.gba_battle_side_local_gold_getter(fx.state, 0)["value"]) != 90
        or int(battle_loop_module.gba_battle_side_local_food_getter(fx.state, 0)["value"]) != 180
        or int(battle_loop_module.gba_battle_side_local_gold_getter(fx.state, 1)["value"]) != 310
        or int(battle_loop_module.gba_battle_side_local_food_getter(fx.state, 1)["value"]) != 420
        or int(dict(peace_apply.get("chooser", {})).get("selected_city_id", -1)) != 24
        or int(getattr(fx.target, "city_id", -1)) != 24
        or bytes(after["runtime_a"]) != bytes(before["runtime_a"])
        or bytes(after["runtime_b"]) == bytes(before["runtime_b"])
        or bytes(after["city_table"]) == bytes(before["city_table"])
        or after["route"] != before["route"]
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or (int(fx.target.battle_runtime_flags1a) & 0x08) == 0
    ):
        raise AssertionError(f"0x0805A244 success apply/raw-diff mismatch: {peace_child}")

    # Rejected peace spends the actor action after presentation but does not
    # transfer the proposed resources or write the result bytes.
    fx = _new_fixture()
    sync_runtime_b_fixture(fx)
    battle_loop_module.gba_battle_side_local_gold_setter(fx.state, 0, 100)
    battle_loop_module.gba_battle_side_local_food_setter(fx.state, 0, 200)
    battle_loop_module.gba_battle_side_local_gold_setter(fx.state, 1, 300)
    battle_loop_module.gba_battle_side_local_food_setter(fx.state, 1, 400)
    before = raw_snapshot(fx)
    peace_reject, sequence = run_wrapper(
        fx,
        fx.actor,
        2,
        {
            "payment_gold_080e2838": 10,
            "payment_food_080e2854": 20,
            "envoy_resolution_080592b0": {
                "manual_envoy_officer_id_080af800": int(fx.actor.id),
            },
            "acceptance_confirm_result_080b0108": 0,
            "human_force_flags_0201351d": human_flags(int(fx.battle.defender_force_id)),
        },
        (50,),
    )
    after = raw_snapshot(fx)
    peace_reject_child = nested_trace(peace_reject)
    if (
        str(peace_reject_child.get("branch", "")) != "negotiation_failed"
        or bool(peace_reject_child.get("applied", True))
        or after["battle_work"] != before["battle_work"]
        or after["runtime_a"] != before["runtime_a"]
        or after["city_table"] != before["city_table"]
        or after["city_work"] != before["city_work"]
        or after["route"] != before["route"]
        or sequence._index != 1
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"0x0805A244 rejection timing mismatch: {peace_reject_child}")

    def patch_profile(officer: Any, ambition: int, aggressive: int) -> None:
        raw = bytearray(bytes(getattr(officer, "gba_profile_raw_record", b"") or b""))
        if len(raw) < 0x1E:
            raise AssertionError("negotiation probability fixture lacks profile raw bytes")
        word_1a = int.from_bytes(raw[0x1A:0x1C], "little")
        word_1c = int.from_bytes(raw[0x1C:0x1E], "little")
        word_1a = (word_1a & ~0xF000) | ((int(ambition) & 0x0F) << 12)
        word_1c = (word_1c & ~0x01C0) | ((int(aggressive) & 0x07) << 6)
        raw[0x1A:0x1C] = int(word_1a).to_bytes(2, "little")
        raw[0x1C:0x1E] = int(word_1c).to_bytes(2, "little")
        officer.gba_profile_raw_record = bytes(raw)

    def patch_relation(fx: BattleFixture, source_force: int, target_force: int, value: int) -> None:
        force = fx.state.get_force(int(source_force))
        raw = bytearray(bytes(getattr(force, "gba_runtime_raw_record", b"") or b""))
        offset = 0x0E + (int(target_force) & 0xFF)
        if len(raw) <= offset:
            raise AssertionError("negotiation probability fixture lacks force-relation raw bytes")
        raw[offset] = int(value) & 0xFF
        force.gba_runtime_raw_record = bytes(raw)

    # The probability helpers preserve their ROM order: every deterministic
    # gate precedes RNG; surrender uses two 0x08071468 calls, while each open
    # predicate and peace use one.
    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit, fx.actor_unit.x, fx.actor_unit.y, troops=100, unit_type=0)
    _place_unit(fx.state, fx.target, fx.target_unit, fx.target_unit.x, fx.target_unit.y, troops=3000, unit_type=0)
    patch_profile(fx.actor, 0, 0)
    patch_relation(fx, int(fx.battle.attacker_force_id), int(fx.battle.defender_force_id), 0)
    sequence = _SeqRng((0, 0))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        surrender_chance = battle_loop_module.gba_battle_surrender_chance_080594f0(
            fx.state,
            fx.battle,
            int(fx.target.id),
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        not bool(surrender_chance.get("success", False))
        or str(surrender_chance.get("branch", "")) != "second_random_accept"
        or int(surrender_chance.get("ratio_0807104c", -1)) != 30
        or len(tuple(surrender_chance.get("rng_calls", ()) or ())) != 2
        or sequence._index != 2
    ):
        raise AssertionError(f"0x080594F0 probability/RNG mismatch: {surrender_chance}")

    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit, fx.actor_unit.x, fx.actor_unit.y, troops=100, unit_type=0)
    _place_unit(fx.state, fx.target, fx.target_unit, fx.target_unit.x, fx.target_unit.y, troops=3000, unit_type=0)
    patch_profile(fx.actor, 1, 0)
    patch_relation(fx, int(fx.battle.attacker_force_id), int(fx.battle.defender_force_id), 0)
    sequence = _SeqRng((0,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        open_side1 = battle_loop_module.gba_battle_open_city_chance_080599e4(
            fx.state,
            fx.battle,
            int(fx.target.id),
            1,
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        not bool(open_side1.get("success", False))
        or int(open_side1.get("predicate_addr", 0)) != 0x08059860
        or int(open_side1.get("ratio_0807104c", -1)) != 30
        or int(open_side1.get("trait_score", -1)) != 6
        or sequence._index != 1
    ):
        raise AssertionError(f"0x08059860 probability/RNG mismatch: {open_side1}")

    fx = _new_fixture()
    patch_profile(fx.target, 0, 0)
    patch_relation(fx, int(fx.battle.defender_force_id), int(fx.battle.attacker_force_id), 0)
    sequence = _SeqRng((0,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        open_other = battle_loop_module.gba_battle_open_city_chance_080599e4(
            fx.state,
            fx.battle,
            int(fx.actor.id),
            0,
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        not bool(open_other.get("success", False))
        or int(open_other.get("predicate_addr", 0)) != 0x08059960
        or int(open_other.get("chance_threshold", -1)) != 80
        or sequence._index != 1
    ):
        raise AssertionError(f"0x08059960 probability/RNG mismatch: {open_other}")

    fx = _new_fixture()
    patch_profile(fx.target, 0, 0)
    patch_relation(fx, int(fx.battle.defender_force_id), int(fx.battle.attacker_force_id), 0)
    sequence = _SeqRng((0,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        peace_chance = battle_loop_module.gba_battle_peace_chance_08059f30(
            fx.state,
            fx.battle,
            int(fx.actor.id),
            90,
            0,
        )
    finally:
        battle_loop_module.rng = original_rng
    if (
        not bool(peace_chance.get("success", False))
        or int(peace_chance.get("payment_score", -1)) != 450
        or int(peace_chance.get("chance_threshold", -1)) != 1
        or sequence._index != 1
    ):
        raise AssertionError(f"0x08059F30 probability/RNG mismatch: {peace_chance}")

    # Missing lower UI results are errors.  They never select a default envoy,
    # payment, confirmation, or destination.
    no_fallback_cases = (
        ("surrender_envoy", battle_loop_module.gba_battle_surrender_handler_08059654),
        ("open_envoy", battle_loop_module.gba_battle_open_city_handler_08059c64),
        ("peace_payment", battle_loop_module.gba_battle_peace_handler_0805a244),
    )
    for label, handler in no_fallback_cases:
        fx = _new_fixture()
        try:
            handler(fx.state, int(fx.actor.id), {})
        except ValueError:
            pass
        else:
            raise AssertionError(f"{label} invented a negotiation fallback")

    fx = _new_fixture()
    available_gold = int(battle_loop_module.gba_battle_side_local_gold_getter(fx.state, 0)["value"])
    try:
        battle_loop_module.gba_battle_peace_handler_0805a244(
            fx.state,
            int(fx.actor.id),
            {"payment_gold_080e2838": available_gold + 1},
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x08059E58 accepted a payment above the exact side-0 resource lane")

    fx = _new_fixture()
    sequence = _SeqRng((1,))
    original_rng = battle_loop_module.rng
    battle_loop_module.rng = sequence
    try:
        try:
            battle_loop_module.gba_battle_negotiation_envoy_resolver_080592b0(
                fx.state,
                fx.battle,
                0,
                0,
                {"auto_confirm_result_080b00d8": 1},
            )
        except ValueError:
            pass
        else:
            raise AssertionError("0x08059108 empty list invented a stale-stack envoy fallback")
    finally:
        battle_loop_module.rng = original_rng
    if sequence._index != 1:
        raise AssertionError("0x08071500(0) advanced the negotiation RNG sequence")


def audit_player_immediate_retreat_08057008() -> None:
    def sync_runtime_b(
        fx: BattleFixture,
        officer: Any,
        unit: Any,
        *,
        readiness: int,
        head_active: bool,
    ) -> None:
        flags = int(getattr(officer, "battle_runtime_flags1a", -1))
        if not 0 <= flags <= 0xFFFF:
            raise AssertionError("0x08057008 fixture lacks runtime-B +0x1A")
        flags = (flags & ~0xB0) | (0x20 if head_active else 0)
        officer.battle_runtime_b16 = int(readiness) & 0xFF
        officer.battle_runtime_flags1a = int(flags)
        unit.runtime_readiness_byte = int(readiness) & 0xFF
        unit.battle_runtime_flags1a = int(flags)
        record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or b""))
        if len(record) < 0x1C:
            raise AssertionError("0x08057008 fixture runtime-B record is truncated")
        mode_next = int(getattr(officer, "battle_runtime_mode_next_officer_id", -1))
        linked_next = int(getattr(officer, "linked_next_officer_id", -1))
        linked_root = int(getattr(officer, "linked_root_officer_id", -1))
        record[0x0C:0x0E] = (0xFFFF if mode_next < 0 else mode_next & 0xFFFF).to_bytes(2, "little")
        record[0x0E:0x10] = (0xFFFF if linked_next < 0 else linked_next & 0xFFFF).to_bytes(2, "little")
        record[0x10:0x12] = (0xFFFF if linked_root < 0 else linked_root & 0xFFFF).to_bytes(2, "little")
        record[0x16] = int(readiness) & 0xFF
        record[0x1A:0x1C] = int(flags).to_bytes(2, "little")
        officer.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b""))
        start = (int(officer.id) - 1) * 0x1C
        if start < 0 or start + 0x1C > len(table):
            raise AssertionError("0x08057008 fixture runtime-B table cannot address officer")
        table[start:start + 0x1C] = record[:0x1C]
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    def shape_entry(fx: BattleFixture, *, human: bool) -> None:
        fx.battle.current_selected_officer_id = int(fx.actor.id)
        city_work = bytearray(bytes(fx.battle.gba_current_city_work_raw))
        battle_work = bytearray(bytes(fx.battle.gba_current_battle_work_raw))
        global_raw = bytearray(bytes(fx.state.gba_global_02013500_raw))
        if len(city_work) != 0x64 or len(battle_work) != 0x1F8:
            raise AssertionError("0x08057008 fixture battle work is not materialized")
        force_id = int(fx.actor.force_id)
        if 0x1D + force_id >= len(global_raw):
            raise AssertionError("0x08057008 fixture battle global is truncated")
        for mode in range(6):
            city_work[mode * 2:mode * 2 + 2] = b"\xFF\xFF"
        city_work[0:2] = (int(fx.attackers[0][0].id) & 0xFFFF).to_bytes(2, "little")
        city_work[0x10] = 1
        battle_work[2] = 0
        global_raw[0x1D + force_id] = 1 if human else 0
        fx.battle.gba_current_city_work_raw = bytes(city_work)
        fx.battle.gba_current_battle_work_raw = bytes(battle_work)
        fx.state.gba_last_battle_current_city_work = bytes(city_work)
        fx.state.gba_last_battle_current_battle_work = bytes(battle_work)
        fx.battle.terrain_mode_flag = 1
        fx.battle.current_mode_byte = -1
        fx.state.gba_global_02013500_raw = bytes(global_raw)
        for officer, unit in fx.attackers:
            officer.battle_entry_battle_class = 0
            unit.entry_battle_class = 0
            unit.battle_entry_battle_class = 0

    def top_call(fx: BattleFixture, child: Mapping[str, Any]) -> dict[str, Any]:
        payload = {
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 1,
            **dict(child),
        }
        return battle_loop_module._battle_primary_handler_080cbb40(
            fx.state,
            fx.battle,
            1,
            {"executable_immediate_naval_tail_08057008": payload},
        )

    # Human/nondelegated cancellation returns before every gameplay write.
    cancelled_fx = _new_fixture()
    shape_entry(cancelled_fx, human=True)
    sync_runtime_b(
        cancelled_fx,
        cancelled_fx.actor,
        cancelled_fx.actor_unit,
        readiness=7,
        head_active=True,
    )
    cancelled = top_call(cancelled_fx, {"confirm_result_080b0108": False})
    cancelled_tail = dict(dict(cancelled.get("lower_tail", {})).get("trace", {}))
    cancelled_diff = dict(cancelled_tail.get("state_diff", {}))
    if (
        str(cancelled.get("branch", ""))
        != "current_city_work_10_nonzero_and_0x0805c558_class0"
        or str(dict(cancelled.get("lower_tail", {})).get("call_mode", ""))
        != "executable_handler"
        or bool(cancelled_tail.get("applied", True))
        or str(cancelled_tail.get("branch", "")) != "human_confirmation_zero_return"
        or tuple(cancelled_diff.get("runtime_a_changed_offsets", ()) or ())
        or tuple(cancelled_diff.get("runtime_b_changed_offsets", ()) or ())
        or tuple(cancelled_diff.get("city_table_changed_offsets", ()) or ())
        or tuple(cancelled_diff.get("changed_city_ids", ()) or ())
        or tuple(cancelled_diff.get("battle_global_changed_offsets", ()) or ())
        or tuple(cancelled_diff.get("current_city_work_changed_offsets", ()) or ())
        or tuple(cancelled_diff.get("current_battle_work_changed_offsets", ()) or ())
        or tuple(cancelled_diff.get("changed_unit_ids", ()) or ())
        or not bool(cancelled_diff.get("route_work_unchanged", False))
        or bool(cancelled_diff.get("rng_changed", True))
    ):
        raise AssertionError(f"0x08057008 cancellation was not a zero-write return: {cancelled}")

    # The head-active branch saves each mode-next pointer before settlement.
    # Root A owns one linked member; root B is the next visible mode entry.
    active_fx = _new_fixture(attacker_count=3)
    shape_entry(active_fx, human=True)
    root, root_unit = active_fx.attackers[0]
    member, member_unit = active_fx.attackers[1]
    other, other_unit = active_fx.attackers[2]
    root.linked_root_officer_id = int(root.id)
    root_unit.linked_root_officer_id = int(root.id)
    root.linked_next_officer_id = int(member.id)
    root_unit.linked_next_officer_id = int(member.id)
    member.linked_root_officer_id = int(root.id)
    member_unit.linked_root_officer_id = int(root.id)
    member.linked_next_officer_id = -1
    member_unit.linked_next_officer_id = -1
    other.linked_root_officer_id = int(other.id)
    other_unit.linked_root_officer_id = int(other.id)
    other.linked_next_officer_id = -1
    other_unit.linked_next_officer_id = -1
    root.battle_runtime_mode_next_officer_id = int(other.id)
    root_unit.mode_next_officer_id = int(other.id)
    member.battle_runtime_mode_next_officer_id = -1
    member_unit.mode_next_officer_id = -1
    other.battle_runtime_mode_next_officer_id = -1
    other_unit.mode_next_officer_id = -1
    sync_runtime_b(active_fx, root, root_unit, readiness=7, head_active=True)
    sync_runtime_b(active_fx, member, member_unit, readiness=5, head_active=False)
    sync_runtime_b(active_fx, other, other_unit, readiness=9, head_active=True)
    active_current_city_id = int(bytes(active_fx.battle.gba_current_battle_work_raw)[7])
    active_current_city = active_fx.state.get_city(active_current_city_id)
    if active_current_city is None:
        raise AssertionError("0x08057008 foreign nonempty target city missing")
    active_city_raw_before = bytes(active_current_city.gba_runtime_raw_record)
    active_city_owner_before = int(active_city_raw_before[0x18])
    active_city_head_before = int.from_bytes(
        active_city_raw_before[0x02:0x04], "little"
    )
    active_actor_force_id = int(root.force_id)
    active_owner_force = active_fx.state.get_force(active_city_owner_before)
    active_actor_force = active_fx.state.get_force(active_actor_force_id)
    if (
        active_city_owner_before == 0xFF
        or active_city_owner_before == active_actor_force_id
        or active_city_head_before == 0xFFFF
        or active_owner_force is None
        or active_actor_force is None
    ):
        raise AssertionError(
            "0x08057008 fixture is not an occupied different-owner city"
        )
    active_owner_force_cities_before = tuple(
        int(value) for value in active_owner_force.cities
    )
    active_actor_force_cities_before = tuple(
        int(value) for value in active_actor_force.cities
    )
    active = top_call(active_fx, {"confirm_result_080b0108": True})
    active_tail = dict(dict(active.get("lower_tail", {})).get("trace", {}))
    active_rows = tuple(active_tail.get("apply_rows", ()) or ())
    active_diff = dict(active_tail.get("state_diff", {}))
    applied_ids = tuple(int(row.get("officer_id", -1)) for row in active_rows)
    settlement_orders = tuple(
        tuple(
            int(value)
            for value in tuple(
                dict(row.get("settlement_0805eca4", {})).get(
                    "settlement_order_members_then_root",
                    (),
                )
                or ()
            )
        )
        for row in active_rows
    )
    settlement_rows = tuple(
        dict(settlement)
        for row in active_rows
        for settlement in tuple(
            dict(row.get("settlement_0805eca4", {})).get("settlements_0805ea54", ())
            or ()
        )
    )
    current_city_id = int(bytes(active_fx.battle.gba_current_battle_work_raw)[7])
    current_city = active_fx.state.get_city(current_city_id)
    current_city_raw_after = bytes(current_city.gba_runtime_raw_record)
    transfer_calls_0800997e = tuple(
        call
        for row in settlement_rows
        for call in tuple(
            dict(row.get("city_insert_08009924", {})).get("lower_calls", ()) or ()
        )
        if int(call.get("call_site", 0)) == 0x0800997E
    )
    changed_city_state = dict(active_diff.get("changed_city_state", {}))
    current_city_change = dict(changed_city_state.get(current_city_id, {}))
    if (
        str(active_tail.get("branch", "")) != "head_active_entire_current_mode_ring"
        or applied_ids != (int(root.id), int(other.id))
        or tuple(
            int(value)
            for value in tuple(
                dict(active_tail.get("mode_ring_rows", {})).get(
                    "mode_ring_officer_ids_0803fe9c_0805a890",
                    (),
                )
                or ()
            )
        ) != applied_ids
        or settlement_orders != ((int(member.id), int(root.id)), (int(other.id),))
        or len(settlement_rows) != 3
        or any(int(row.get("entry_addr", 0)) != battle_loop_module.GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR for row in settlement_rows)
        or any(bool(dict(row.get("city_insert_08009924", {})).get("native_call_pending", True)) for row in settlement_rows)
        or any(int(row.get("target_city_id", -1)) != current_city_id for row in settlement_rows)
        or transfer_calls_0800997e
        or int(current_city.force_id) != active_city_owner_before
        or int(current_city_raw_after[0x18]) != active_city_owner_before
        or tuple(int(value) for value in active_owner_force.cities)
        != active_owner_force_cities_before
        or tuple(int(value) for value in active_actor_force.cities)
        != active_actor_force_cities_before
        or any(not bool(row.get("facing_unchanged", False)) for row in settlement_rows)
        or any(tuple(row.get("target_hit_damage_contact_writes", ()) or ()) for row in settlement_rows)
        or any(tuple(row.get("route_work_cleanup_calls", ()) or ()) for row in settlement_rows)
        or any(int(officer.city_id) != current_city_id for officer in (root, member, other))
        or any(int(officer.id) not in current_city.stationed_officers for officer in (root, member, other))
        or int(root.battle_runtime_b16) != 0
        or int(other.battle_runtime_b16) != 0
        or (int(root.battle_runtime_flags1a) & 0x80) == 0
        or (int(other.battle_runtime_flags1a) & 0x80) == 0
        or not tuple(active_diff.get("runtime_a_changed_offsets", ()) or ())
        or not tuple(active_diff.get("runtime_b_changed_offsets", ()) or ())
        or tuple(active_diff.get("battle_global_changed_offsets", ()) or ())
        or tuple(active_diff.get("current_city_work_changed_offsets", ()) or ()) != (0, 1)
        or tuple(active_diff.get("current_battle_work_changed_offsets", ()) or ())
        or not bool(active_diff.get("route_work_unchanged", False))
        or bool(active_diff.get("position_facing_unchanged", True))
        or not {int(root.id), int(member.id), int(other.id)}.issubset(
            set(active_diff.get("changed_unit_ids", ()) or ())
        )
        or bool(active_diff.get("rng_changed", True))
        or tuple(active_diff.get("changed_city_ids", ()) or ()) != (current_city_id,)
        or not {
            int(root.id),
            int(member.id),
            int(other.id),
        }.issubset(
            set(current_city_change.get("stationed_officer_ids_after", ()) or ())
        )
    ):
        raise AssertionError(f"0x08057008 head-active apply mismatch: {active}")
    native_return = dict(active_tail.get("native_return", {}))
    if (
        bool(native_return.get("semantic_result", True))
        or not bool(native_return.get("saved_lr_epilogue", False))
        or dict(native_return.get("direct_caller_return_thumb", {}))
        != {0x08026496: 0x0802649B, 0x08058F08: 0x08058F0D}
    ):
        raise AssertionError(f"0x08057008 native return mismatch: {active_tail}")

    # A non-head automatic call settles only 0x0200FA3C selected.
    selected_fx = _new_fixture(attacker_count=2)
    shape_entry(selected_fx, human=False)
    sync_runtime_b(
        selected_fx,
        selected_fx.actor,
        selected_fx.actor_unit,
        readiness=6,
        head_active=False,
    )
    sync_runtime_b(
        selected_fx,
        selected_fx.attackers[1][0],
        selected_fx.attackers[1][1],
        readiness=8,
        head_active=True,
    )
    selected = top_call(selected_fx, {})
    selected_tail = dict(dict(selected.get("lower_tail", {})).get("trace", {}))
    selected_rows = tuple(selected_tail.get("apply_rows", ()) or ())
    if (
        str(selected_tail.get("branch", "")) != "head_inactive_selected_only"
        or tuple(int(row.get("officer_id", -1)) for row in selected_rows)
        != (int(selected_fx.actor.id),)
        or int(selected_fx.actor.battle_runtime_b16) != 0
        or (int(selected_fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or int(selected_fx.attackers[1][0].battle_runtime_b16) != 8
        or (int(selected_fx.attackers[1][0].battle_runtime_flags1a) & 0x80) != 0
        or bool(dict(selected_tail.get("state_diff", {})).get("rng_changed", True))
    ):
        raise AssertionError(f"0x08057008 selected-only apply mismatch: {selected}")

    # No branch may synthesize, ignore, or reinterpret confirmation inputs.
    missing_fx = _new_fixture()
    shape_entry(missing_fx, human=True)
    sync_runtime_b(missing_fx, missing_fx.actor, missing_fx.actor_unit, readiness=7, head_active=False)
    try:
        top_call(missing_fx, {})
    except ValueError:
        pass
    else:
        raise AssertionError("0x08057008 human branch invented a confirmation fallback")
    extra_fx = _new_fixture()
    shape_entry(extra_fx, human=False)
    sync_runtime_b(extra_fx, extra_fx.actor, extra_fx.actor_unit, readiness=7, head_active=False)
    try:
        top_call(extra_fx, {"confirm_result_080b0108": True})
    except ValueError:
        pass
    else:
        raise AssertionError("0x08057008 automatic branch consumed an unused confirmation")
    unknown_fx = _new_fixture()
    shape_entry(unknown_fx, human=False)
    sync_runtime_b(unknown_fx, unknown_fx.actor, unknown_fx.actor_unit, readiness=7, head_active=False)
    try:
        top_call(unknown_fx, {"retreat_city_id": 22})
    except ValueError:
        pass
    else:
        raise AssertionError("0x08057008 accepted a retreat-city fallback")
    missing_chain_fx = _new_fixture()
    shape_entry(missing_chain_fx, human=False)
    sync_runtime_b(
        missing_chain_fx,
        missing_chain_fx.actor,
        missing_chain_fx.actor_unit,
        readiness=7,
        head_active=False,
    )
    missing_chain_fx.actor.battle_runtime_prelaunch_owned_chain_removed_08097734 = False
    missing_chain_fx.actor.battle_runtime_strategic_chain_removed_pending_insert = False
    before_missing_chain = battle_loop_module._battle_enemy_handler_state_snapshot(
        missing_chain_fx.state,
        missing_chain_fx.battle,
    )
    try:
        top_call(missing_chain_fx, {})
    except ValueError:
        pass
    else:
        raise AssertionError("0x08057008 invented an unproved strategic-chain insertion fallback")
    after_missing_chain = battle_loop_module._battle_enemy_handler_state_snapshot(
        missing_chain_fx.state,
        missing_chain_fx.battle,
    )
    missing_chain_diff = battle_loop_module._battle_enemy_handler_snapshot_diff(
        before_missing_chain,
        after_missing_chain,
    )
    if (
        tuple(missing_chain_diff.get("runtime_a_changed_offsets", ()) or ())
        or tuple(missing_chain_diff.get("runtime_b_changed_offsets", ()) or ())
        or tuple(missing_chain_diff.get("changed_city_ids", ()) or ())
        or tuple(missing_chain_diff.get("changed_unit_ids", ()) or ())
    ):
        raise AssertionError(
            f"0x08057008 failed settlement preflight after partial writes: {missing_chain_diff}"
        )


def audit_player_normal_retreat_08058e28_08058330() -> None:
    def sync_runtime_b(
        fx: BattleFixture,
        *,
        battle_class: int,
        readiness: int,
        head_active: bool,
    ) -> None:
        actor = fx.actor
        unit = fx.actor_unit
        flags = ((int(battle_class) + 1) << 8) | 0x08 | (0x20 if head_active else 0)
        actor.entry_battle_class = int(battle_class)
        actor.battle_entry_battle_class = int(battle_class)
        unit.entry_battle_class = int(battle_class)
        unit.battle_entry_battle_class = int(battle_class)
        actor.battle_runtime_flags1a = int(flags)
        unit.battle_runtime_flags1a = int(flags)
        actor.battle_runtime_b16 = int(readiness) & 0xFF
        unit.runtime_readiness_byte = int(readiness) & 0xFF
        actor.linked_root_officer_id = int(actor.id)
        unit.linked_root_officer_id = int(actor.id)
        actor.linked_next_officer_id = -1
        unit.linked_next_officer_id = -1
        actor.battle_runtime_mode_next_officer_id = -1
        unit.mode_next_officer_id = -1
        record = bytearray(bytes(getattr(actor, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
        if len(record) != 0x1C:
            raise AssertionError("0x08058E28 fixture runtime-B record is not 0x1C bytes")
        record[0x0E:0x10] = (0xFFFF).to_bytes(2, "little")
        record[0x0C:0x0E] = (0xFFFF).to_bytes(2, "little")
        record[0x10:0x12] = (int(actor.id) & 0xFFFF).to_bytes(2, "little")
        record[0x16] = int(readiness) & 0xFF
        record[0x1A:0x1C] = int(flags).to_bytes(2, "little")
        actor.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
        start = (int(actor.id) - 1) * 0x1C
        table[start:start + 0x1C] = record
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    def shape_entry(
        fx: BattleFixture,
        *,
        battle_class: int = 0,
        readiness: int = 7,
        head_active: bool = False,
        candidate_exists: bool | None = None,
    ) -> None:
        fx.battle.current_selected_officer_id = int(fx.actor.id)
        city_work = bytearray(bytes(fx.battle.gba_current_city_work_raw))
        city_work[0x10] = 0
        city_work[int(battle_class) * 2:int(battle_class) * 2 + 2] = (
            int(fx.actor.id) & 0xFFFF
        ).to_bytes(2, "little")
        fx.battle.gba_current_city_work_raw = bytes(city_work)
        fx.state.gba_last_battle_current_city_work = bytes(city_work)
        fx.battle.terrain_mode_flag = 0
        sync_runtime_b(
            fx,
            battle_class=int(battle_class),
            readiness=int(readiness),
            head_active=bool(head_active),
        )
        if candidate_exists is not None:
            work = bytes(fx.battle.gba_current_battle_work_raw)
            current_city = fx.state.get_city(int(work[7]))
            if current_city is None:
                raise AssertionError("0x08058E28 fixture current city is missing")
            current_owner = int(current_city.force_id)
            for raw_id in tuple(current_city.connected_cities):
                city = fx.state.get_city(int(raw_id))
                if city is None:
                    continue
                if candidate_exists:
                    city.force_id = int(current_owner)
                    runtime = bytearray(bytes(city.gba_runtime_raw_record))
                    runtime[0x18] = int(current_owner) & 0xFF
                    city.gba_runtime_raw_record = bytes(runtime)
                    break
                city.force_id = (int(current_owner) + 1) & 0xFE
                runtime = bytearray(bytes(city.gba_runtime_raw_record))
                runtime[0x18] = int(city.force_id) & 0xFF
                city.gba_runtime_raw_record = bytes(runtime)

    def call(fx: BattleFixture, payload: Mapping[str, Any]) -> dict[str, Any]:
        return battle_loop_module._battle_primary_handler_080cbb40(
            fx.state,
            fx.battle,
            1,
            {"executable_normal_retreat_dispatch_08058e28": dict(payload)},
        )

    def assert_zero_write(result: Mapping[str, Any], expected_branch: str) -> None:
        top = dict(result)
        lower = dict(dict(top.get("lower_tail", {})).get("trace", {}))
        diff = dict(lower.get("state_diff", {}))
        if (
            str(lower.get("branch", "")) != expected_branch
            or bool(lower.get("applied", True))
            or tuple(diff.get("runtime_a_changed_offsets", ()) or ())
            or tuple(diff.get("runtime_b_changed_offsets", ()) or ())
            or tuple(diff.get("city_table_changed_offsets", ()) or ())
            or tuple(diff.get("battle_global_changed_offsets", ()) or ())
            or tuple(diff.get("current_city_work_changed_offsets", ()) or ())
            or tuple(diff.get("current_battle_work_changed_offsets", ()) or ())
            or tuple(diff.get("changed_unit_ids", ()) or ())
            or not bool(diff.get("route_work_unchanged", False))
            or bool(diff.get("rng_changed", True))
        ):
            raise AssertionError(f"0x08058E28 branch was not a zero-write return: {result}")

    # 0x08058330 menu cancellation returns without touching runtime, battle,
    # route work, position/facing or RNG.
    cancelled_fx = _new_fixture()
    shape_entry(cancelled_fx)
    cancelled = call(cancelled_fx, {"non_head_menu_result_08058294": 0xFFFF})
    assert_zero_write(
        cancelled,
        "class_zero_head_inactive_08058330_menu_cancel_return",
    )

    # Menu result zero consumes all readiness, marks action-end, then settles
    # the selected linked root through 0x0805ECA4.  Preflight prevents partial
    # writes when strategic-chain provenance is absent.
    applied_fx = _new_fixture()
    shape_entry(applied_fx, readiness=9)
    applied = call(applied_fx, {
        "non_head_menu_result_08058294": 0,
        "scene_active_0201ce48": 1,
        "scene_active_0201ce70": 1,
    })
    applied_lower = dict(dict(applied.get("lower_tail", {})).get("trace", {}))
    applied_call = dict(applied_lower.get("lower_call", {}))
    applied_trace = dict(applied_call.get("trace", {}))
    applied_settlement = dict(applied_trace.get("settlement_0805eca4", {}))
    applied_settlement_rows = tuple(applied_settlement.get("settlements_0805ea54", ()) or ())
    applied_diff = dict(applied_lower.get("state_diff", {}))
    if (
        str(applied_lower.get("branch", ""))
        != "class_zero_head_inactive_08058330_end_unit_and_settle"
        or not bool(applied_lower.get("applied", False))
        or int(applied_trace.get("readiness_before_0805b044", -1)) != 9
        or int(dict(applied_trace.get("action_end_0805c194", {})).get("after", -1)) != 0
        or int(applied_settlement.get("apply_addr", 0)) != 0x0805ECA4
        or len(applied_settlement_rows) != 1
        or not bool(dict(applied_settlement_rows[0]).get("facing_unchanged", False))
        or tuple(dict(applied_settlement_rows[0]).get("target_hit_damage_contact_writes", ()) or ())
        or tuple(dict(applied_settlement_rows[0]).get("route_work_cleanup_calls", ()) or ())
        or int(applied_fx.actor.battle_runtime_b16) != 0
        or (int(applied_fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or not tuple(applied_diff.get("runtime_a_changed_offsets", ()) or ())
        or not tuple(applied_diff.get("runtime_b_changed_offsets", ()) or ())
        or tuple(applied_diff.get("battle_global_changed_offsets", ()) or ())
        or not bool(applied_diff.get("route_work_unchanged", False))
        or bool(applied_diff.get("position_facing_unchanged", True))
        or bool(applied_diff.get("rng_changed", True))
    ):
        raise AssertionError(f"0x08058330 action-end/settlement mismatch: {applied}")

    preflight_fx = _new_fixture()
    shape_entry(preflight_fx, readiness=9)
    preflight_fx.actor.battle_runtime_prelaunch_owned_chain_removed_08097734 = False
    preflight_fx.actor.battle_runtime_strategic_chain_removed_pending_insert = False
    before_preflight = battle_loop_module._battle_enemy_handler_state_snapshot(
        preflight_fx.state,
        preflight_fx.battle,
    )
    try:
        call(preflight_fx, {
            "non_head_menu_result_08058294": 0,
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 1,
        })
    except ValueError:
        pass
    else:
        raise AssertionError("0x08058330 settlement invented missing strategic-chain provenance")
    after_preflight = battle_loop_module._battle_enemy_handler_state_snapshot(
        preflight_fx.state,
        preflight_fx.battle,
    )
    if before_preflight != after_preflight:
        raise AssertionError("0x08058330 settlement preflight failed after a partial write")

    # Nonzero choice with no selector-5 city only shows the native presenter.
    no_city_fx = _new_fixture()
    shape_entry(no_city_fx, candidate_exists=False)
    no_city = call(no_city_fx, {"non_head_menu_result_08058294": 1})
    assert_zero_write(
        no_city,
        "class_zero_head_inactive_08058330_no_city_presenter_return",
    )

    # A candidate reaches the still-open 0x0805815C lower path only through an
    # explicit trace; no city, unit, route-work or RNG write is synthesized.
    selected_fx = _new_fixture()
    shape_entry(selected_fx, candidate_exists=True)
    selected = call(selected_fx, {
        "non_head_menu_result_08058294": 1,
        "unit_retreat_tail_trace_0805815c": {"fixture": "explicit_open_lower"},
    })
    assert_zero_write(
        selected,
        "class_zero_head_inactive_08058330_to_open_0805815c",
    )
    selected_lower = dict(dict(selected.get("lower_tail", {})).get("trace", {}))
    if (
        str(dict(selected_lower.get("lower_call", {})).get("call_mode", ""))
        != "explicit_trace"
        or not bool(selected_lower.get("unresolved_lower_side_effects_explicit", False))
    ):
        raise AssertionError(f"0x08058330 open 0x0805815C boundary was hidden: {selected}")

    # Class-not-zero dispatch and both 0x08058D70 zero-write exits retain their
    # exact ROM target and do not use the old default-first-city helper.
    class_fx = _new_fixture()
    shape_entry(class_fx, battle_class=3)
    class_result = call(class_fx, {
        "unit_retreat_tail_trace_0805815c": {"fixture": "class_not_zero"},
    })
    assert_zero_write(class_result, "class_not_zero_to_open_0805815c")

    head_no_city_fx = _new_fixture()
    shape_entry(head_no_city_fx, head_active=True, candidate_exists=False)
    head_no_city = call(head_no_city_fx, {})
    assert_zero_write(
        head_no_city,
        "class_zero_head_active_08058d70_no_city_presenter_return",
    )

    head_cancel_fx = _new_fixture()
    shape_entry(head_cancel_fx, head_active=True, candidate_exists=True)
    head_cancel = call(head_cancel_fx, {"all_army_menu_result_08058294": 0xFFFF})
    assert_zero_write(
        head_cancel,
        "class_zero_head_active_08058d70_menu_cancel_return",
    )

    def clear_waiting_residents(fx: BattleFixture):
        work = bytes(fx.battle.gba_current_battle_work_raw)
        city = fx.state.get_city(int(work[7]))
        if city is None:
            raise AssertionError("0x0805899C fixture current city is missing")
        active_ids = set(
            battle_loop_module._battle_ai_active_battle_officer_ids(fx.battle)
        )
        for officer_id in tuple(getattr(city, "stationed_officers", ()) or ()):
            if int(officer_id) in active_ids:
                continue
            officer = fx.state.get_officer(int(officer_id))
            if officer is not None:
                officer.is_captured = True
        return city

    def sync_city_runtime_table(fx: BattleFixture) -> None:
        table = bytearray(bytes(fx.state.gba_city_runtime_table_raw))
        for city in list(fx.state.cities):
            city_id = int(getattr(city, "id", -1))
            raw = bytes(getattr(city, "gba_runtime_raw_record", b"") or b"")
            if city_id < 0 or len(raw) != 0x5C:
                continue
            start = city_id * 0x5C
            if start + 0x5C <= len(table):
                table[start:start + 0x5C] = raw
        fx.state.gba_city_runtime_table_raw = bytes(table)

    def set_actor_human_nondelegated(fx: BattleFixture) -> None:
        force_id = int(getattr(fx.actor, "force_id", -1))
        raw = bytearray(bytes(fx.state.gba_global_02013500_raw))
        offset = 0x1D + force_id
        if force_id < 0 or offset >= len(raw):
            raise AssertionError("0x080615D0 fixture force flag is outside battle globals")
        raw[offset] = 1
        fx.state.gba_global_02013500_raw = bytes(raw)

    def prepare_raw_waiting_resident(
        fx: BattleFixture,
        city_id: int,
        *,
        force_id: int,
        soldiers: int,
    ):
        active_ids = set(
            battle_loop_module._battle_ai_active_battle_officer_ids(fx.battle)
        )
        runtime_a = bytes(fx.state.gba_officer_runtime_a_table_raw)
        city_table = bytes(fx.state.gba_city_runtime_table_raw)

        def belongs_to_raw_owned_chain(officer) -> bool:
            officer_id = int(getattr(officer, "id", -1))
            lane = int(battle_loop_module._battle_ai_officer_lane_08006dc8(officer))
            if not 1 <= officer_id <= 400 or not 0 <= lane <= 0xFE:
                return False
            start = lane * 0x5C
            if start + 4 > len(city_table):
                return False
            current = int.from_bytes(city_table[start + 2:start + 4], "little")
            seen = set()
            while current != 0xFFFF and current not in seen and 1 <= current <= 400:
                if current == officer_id:
                    return True
                seen.add(current)
                next_start = (current - 1) * 0x14
                current = int.from_bytes(runtime_a[next_start:next_start + 2], "little")
            return False

        resident = next((
            officer
            for officer in list(fx.state.officers)
            if int(getattr(officer, "id", -1)) not in active_ids
            and bool(getattr(officer, "is_alive", True))
            and len(bytes(getattr(officer, "gba_runtime_a_raw_record", b"") or b"")) == 0x14
            and int(bytes(officer.gba_runtime_a_raw_record)[0x0A]) == int(force_id)
            and belongs_to_raw_owned_chain(officer)
        ), None)
        if resident is None:
            raise AssertionError("0x0805899C fixture has no same-force raw waiting resident")
        resident_id = int(resident.id)
        old_city_id = int(battle_loop_module._battle_ai_officer_lane_08006dc8(resident))
        if old_city_id != int(city_id):
            removed = strategic_ai_module.gba_recruit_relocate_simple_owned_remove_surface_080097ac(
                fx.state,
                old_city_id,
                resident_id,
            )
            if not bool(dict(removed.get("remove_trace_080093c8", {})).get("removed", False)):
                raise AssertionError("0x0805899C fixture could not remove reserve from raw city chain")
            strategic_ai_module.gba_recruit_relocate_city_insert_surface_08009924(
                fx.state,
                int(city_id),
                resident_id,
            )
        _remove_officer_from_city_lists(fx.state, resident_id)
        city = fx.state.get_city(int(city_id))
        if city is None:
            raise AssertionError("0x0805899C raw waiting city is missing")
        city.stationed_officers.append(resident_id)
        resident.city_id = int(city_id)
        resident.force_id = int(force_id)
        resident.is_alive = True
        resident.is_captured = False
        resident.unit_soldiers = int(soldiers)
        return resident

    # Menu zero always invokes the manual 0x080BF948 preselector.  Its selected
    # city byte is reduced to a boolean by 0x080585C0 and is never forwarded to
    # the later waiting/prisoner/current-root pickers.
    all_army_cancel_fx = _new_fixture(attacker_count=1, defender_count=1)
    shape_entry(
        all_army_cancel_fx,
        battle_class=0,
        head_active=True,
        candidate_exists=True,
    )
    set_actor_human_nondelegated(all_army_cancel_fx)
    all_army_cancel = call(all_army_cancel_fx, {
        "all_army_menu_result_08058294": 0,
        "executable_all_army_retreat_08058d70": {
            "preselector_result_080bf948": 0xFF,
        },
    })
    all_army_cancel_trace = dict(
        dict(dict(all_army_cancel.get("lower_tail", {})).get("trace", {}))
        .get("lower_call", {})
        .get("trace", {})
    )
    if (
        str(all_army_cancel_trace.get("branch", ""))
        != "preselector_080bf948_returned_0xff"
        or bool(all_army_cancel_trace.get("applied", True))
        or not bool(
            dict(all_army_cancel_trace.get("preselector_080585c0", {}))
            .get("selected_byte_not_forwarded", False)
        )
    ):
        raise AssertionError(f"0x080585C0 cancel/no-handoff mismatch: {all_army_cancel}")
    assert_zero_write(
        all_army_cancel,
        "class_zero_head_active_08058d70_selected_all_army",
    )

    # A successful preselector enters 0x08058BAC.  With no waiting/captive
    # residents, the current class-0 root independently consumes 0x080BF7D8,
    # executes the already closed 0x08058064/0x0805746C tail, empties its mode
    # ring, then writes result bytes [1,2].
    all_army_apply_fx = _new_fixture(attacker_count=1, defender_count=1)
    shape_entry(
        all_army_apply_fx,
        battle_class=0,
        readiness=9,
        head_active=True,
        candidate_exists=True,
    )
    set_actor_human_nondelegated(all_army_apply_fx)
    active_ids = set(
        battle_loop_module._battle_ai_active_battle_officer_ids(
            all_army_apply_fx.battle
        )
    )
    current_work = bytes(all_army_apply_fx.battle.gba_current_battle_work_raw)
    all_army_city = all_army_apply_fx.state.get_city(int(current_work[7]))
    if all_army_city is None:
        raise AssertionError("0x08058BAC fixture current city is missing")
    all_army_city.stationed_officers = [
        int(value)
        for value in tuple(getattr(all_army_city, "stationed_officers", ()) or ())
        if int(value) in active_ids
    ]
    city_record = bytearray(bytes(all_army_city.gba_runtime_raw_record))
    city_record[0x08:0x0A] = (0xFFFF).to_bytes(2, "little")
    all_army_city.gba_runtime_raw_record = bytes(city_record)
    all_army_city.head_captive_officer_id = -1
    sync_city_runtime_table(all_army_apply_fx)
    selector5 = battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
        all_army_apply_fx.state,
        all_army_apply_fx.battle,
    )
    all_army_candidates = tuple(
        int(value) for value in selector5.get("candidate_city_ids", ())
    )
    if not all_army_candidates:
        raise AssertionError("0x08058BAC fixture has no selector-5 city")
    current_root_selector = battle_loop_module._battle_ai_retreat_city_candidates_08057aa8(
        all_army_apply_fx.state,
        all_army_apply_fx.battle,
        all_army_apply_fx.actor,
    )
    current_root_candidates = tuple(
        int(value) for value in current_root_selector.get("candidate_city_ids", ())
    )
    if not current_root_candidates:
        raise AssertionError("0x08058064 fixture has no actor-owned/neutral target")
    current_root_target = int(current_root_candidates[-1])
    battle_work = bytearray(bytes(all_army_apply_fx.battle.gba_current_battle_work_raw))
    battle_work[5] = 5
    battle_work[6] = 0xA6
    all_army_apply_fx.battle.gba_current_battle_work_raw = bytes(battle_work)
    all_army_apply_fx.state.gba_last_battle_current_battle_work = bytes(battle_work)
    all_army_apply_fx.actor.battle_runtime_prelaunch_owned_chain_removed_08097734 = True
    all_army_apply_fx.actor.battle_runtime_strategic_chain_removed_pending_insert = True
    actor_lane = int(bytes(all_army_apply_fx.actor.gba_runtime_a_raw_record)[0x09])
    all_army_apply_fx.actor.city_id = actor_lane
    all_army_apply_fx.actor.status_b09 = actor_lane
    primary_city_work = bytearray(bytes(all_army_apply_fx.battle.gba_current_city_work_raw))
    primary_city_work[2:6] = (0xFFFF).to_bytes(2, "little") * 2
    all_army_apply_fx.battle.gba_current_city_work_raw = bytes(primary_city_work)
    all_army_apply_fx.state.gba_last_battle_current_city_work = bytes(primary_city_work)
    all_army_apply = call(all_army_apply_fx, {
        "all_army_menu_result_08058294": 0,
        "executable_all_army_retreat_08058d70": {
            "preselector_result_080bf948": int(all_army_candidates[0]),
            "current_root_target_city_result_080bf7d8": int(current_root_target),
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 1,
        },
    })
    all_army_apply_trace = dict(
        dict(dict(all_army_apply.get("lower_tail", {})).get("trace", {}))
        .get("lower_call", {})
        .get("trace", {})
    )
    shared = dict(
        all_army_apply_trace.get("shared_retreat_result_apply_08058bac", {})
    )
    unit_loop = dict(shared.get("current_root_loop_08058064", {}))
    unit_selector = dict(unit_loop.get("selector_08057aa8", {}))
    result_write = dict(unit_loop.get("result_state_write_0200f450_5_6", {}))
    after_work = bytes(all_army_apply_fx.battle.gba_current_battle_work_raw)
    if (
        str(all_army_apply_trace.get("branch", ""))
        != "selected_all_army_080585c0_to_08058bac"
        or not bool(all_army_apply_trace.get("preselector_return_byte_not_forwarded", False))
        or int(dict(all_army_apply_trace.get("preselector_080585c0", {})).get("return_value_u16", 0)) != 1
        or int(unit_selector.get("selected_city_id", -1)) != current_root_target
        or tuple(unit_selector.get("candidate_ids", ()) or ()) != tuple(all_army_candidates)
        or int(getattr(all_army_apply_fx.actor, "city_id", -1)) != current_root_target
        or tuple(result_write.get("after", ()) or ()) != (1, 2)
        or tuple(after_work[5:7]) != (1, 2)
        or not bool(dict(all_army_apply_trace.get("atomic_parent_preflight", {})).get("preflight_commit_rng_match", False))
        or not bool(unit_loop.get("direct_unit_loop_entry_08058064", False))
    ):
        raise AssertionError(f"0x08058D70 selected all-army apply mismatch: {all_army_apply}")

    # The shared tail processes the complete waiting list before the current
    # root.  A later current-root cancel does not roll back the already applied
    # 0x080588EC moves, and no subset bitmap is consulted on this path.
    all_wait_fx = _new_fixture(attacker_count=1, defender_count=1)
    shape_entry(all_wait_fx, battle_class=0, head_active=True, candidate_exists=True)
    set_actor_human_nondelegated(all_wait_fx)
    all_wait_actor_lane = int(bytes(all_wait_fx.actor.gba_runtime_a_raw_record)[0x09])
    all_wait_fx.actor.city_id = all_wait_actor_lane
    all_wait_fx.actor.status_b09 = all_wait_actor_lane
    all_wait_city = clear_waiting_residents(all_wait_fx)
    all_wait_reserve = prepare_raw_waiting_resident(
        all_wait_fx,
        int(all_wait_city.id),
        force_id=int(getattr(all_wait_city, "force_id", -1)),
        soldiers=1717,
    )
    all_wait_record = bytearray(bytes(all_wait_city.gba_runtime_raw_record))
    all_wait_record[0x08:0x0A] = (0xFFFF).to_bytes(2, "little")
    all_wait_city.gba_runtime_raw_record = bytes(all_wait_record)
    all_wait_city.head_captive_officer_id = -1
    all_wait_city.stationed_officers = [
        int(value)
        for value in tuple(getattr(all_wait_city, "stationed_officers", ()) or ())
        if int(value) in set(
            battle_loop_module._battle_ai_active_battle_officer_ids(all_wait_fx.battle)
        )
        or int(value) == int(all_wait_reserve.id)
    ]
    sync_city_runtime_table(all_wait_fx)
    all_wait_targets = tuple(
        int(value)
        for value in battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
            all_wait_fx.state,
            all_wait_fx.battle,
        ).get("candidate_city_ids", ())
    )
    if not all_wait_targets:
        raise AssertionError("0x08058BAC all-waiting fixture has no selector-5 target")
    all_wait_result = call(all_wait_fx, {
        "all_army_menu_result_08058294": 0,
        "executable_all_army_retreat_08058d70": {
            "preselector_result_080bf948": int(all_wait_targets[0]),
            "waiting_target_city_result_080bf7d8": int(all_wait_targets[0]),
            "current_root_target_city_result_080bf7d8": 0xFF,
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 1,
        },
    })
    all_wait_trace = dict(
        dict(dict(all_wait_result.get("lower_tail", {})).get("trace", {}))
        .get("lower_call", {})
        .get("trace", {})
    )
    all_wait_shared = dict(
        all_wait_trace.get("shared_retreat_result_apply_08058bac", {})
    )
    all_wait_rows = tuple(all_wait_shared.get("wait_moves_080588ec", ()) or ())
    current_cancel = dict(all_wait_shared.get("current_root_loop_08058064", {}))
    if (
        len(all_wait_rows) != 1
        or int(getattr(all_wait_reserve, "city_id", -1)) != int(all_wait_targets[0])
        or str(current_cancel.get("branch", ""))
        != "direct_08058064_manual_city_selector_cancel_080580fa"
        or bool(current_cancel.get("applied", True))
        or tuple(
            dict(all_wait_shared.get("state_diff", {})).get(
                "battle_global_changed_offsets", ()
            )
            or ()
        )
    ):
        raise AssertionError(f"0x08058BAC complete waiting-list path mismatch: {all_wait_result}")

    # 0x08058B30 independently chooses a prisoner target.  0x080411FC walks
    # the selector-0x80 list and invokes 0x08009D94 for each entry; this fixture
    # fixes a one-entry captive chain and checks source/target city heads,
    # runtime-A next/lane/flags and the high-level overlay together.
    prisoner_fx = _new_fixture(attacker_count=1, defender_count=1)
    shape_entry(prisoner_fx, battle_class=0, head_active=True, candidate_exists=True)
    set_actor_human_nondelegated(prisoner_fx)
    prisoner_actor_lane = int(bytes(prisoner_fx.actor.gba_runtime_a_raw_record)[0x09])
    prisoner_fx.actor.city_id = prisoner_actor_lane
    prisoner_fx.actor.status_b09 = prisoner_actor_lane
    prisoner_work = bytes(prisoner_fx.battle.gba_current_battle_work_raw)
    prisoner_city = prisoner_fx.state.get_city(int(prisoner_work[7]))
    if prisoner_city is None:
        raise AssertionError("0x080411FC fixture current city is missing")
    active_prisoner_ids = set(
        battle_loop_module._battle_ai_active_battle_officer_ids(prisoner_fx.battle)
    )
    captive = next((
        officer
        for officer in list(prisoner_fx.state.officers)
        if int(getattr(officer, "id", -1)) not in active_prisoner_ids
        and bool(getattr(officer, "is_alive", True))
        and len(bytes(getattr(officer, "gba_runtime_a_raw_record", b"") or b"")) == 0x14
    ), None)
    if captive is None:
        raise AssertionError("0x080411FC fixture has no spare officer")
    captive_id = int(captive.id)
    for city in list(prisoner_fx.state.cities):
        while captive_id in list(getattr(city, "stationed_officers", ()) or ()):
            city.stationed_officers.remove(captive_id)
    prisoner_city.stationed_officers = [
        int(value)
        for value in tuple(getattr(prisoner_city, "stationed_officers", ()) or ())
        if int(value) in active_prisoner_ids
    ] + [captive_id]
    captive.city_id = int(prisoner_city.id)
    captive.is_alive = True
    captive.is_captured = True
    captive_raw = bytearray(bytes(captive.gba_runtime_a_raw_record))
    captive_raw[0:2] = (0xFFFF).to_bytes(2, "little")
    captive_raw[0x09] = int(prisoner_city.id) & 0xFF
    captive_flags = (int.from_bytes(captive_raw[0x10:0x12], "little") | 0x0200) & ~0x0800
    captive_raw[0x10:0x12] = captive_flags.to_bytes(2, "little")
    captive.gba_runtime_a_raw_record = bytes(captive_raw)
    captive.gba_runtime_a_next_officer_id = -1
    captive.item_flags = int(captive_flags)
    captive.status_b09 = int(prisoner_city.id)
    runtime_a = bytearray(bytes(prisoner_fx.state.gba_officer_runtime_a_table_raw))
    captive_start = (captive_id - 1) * 0x14
    runtime_a[captive_start:captive_start + 0x14] = captive_raw
    prisoner_fx.state.gba_officer_runtime_a_table_raw = bytes(runtime_a)
    prisoner_city_raw = bytearray(bytes(prisoner_city.gba_runtime_raw_record))
    prisoner_city_raw[0x08:0x0A] = captive_id.to_bytes(2, "little")
    prisoner_city.gba_runtime_raw_record = bytes(prisoner_city_raw)
    prisoner_city.head_captive_officer_id = captive_id
    sync_city_runtime_table(prisoner_fx)
    prisoner_targets = tuple(
        int(value)
        for value in battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
            prisoner_fx.state,
            prisoner_fx.battle,
        ).get("candidate_city_ids", ())
    )
    if not prisoner_targets:
        raise AssertionError("0x08058B30 fixture has no selector-5 target")
    prisoner_target = prisoner_fx.state.get_city(int(prisoner_targets[0]))
    if prisoner_target is None:
        raise AssertionError("0x08058B30 target city is missing")
    prisoner_target_raw = bytearray(bytes(prisoner_target.gba_runtime_raw_record))
    prisoner_target_raw[0x08:0x0A] = (0xFFFF).to_bytes(2, "little")
    prisoner_target.gba_runtime_raw_record = bytes(prisoner_target_raw)
    prisoner_target.head_captive_officer_id = -1
    prisoner_target.stationed_officers = [
        int(value)
        for value in tuple(getattr(prisoner_target, "stationed_officers", ()) or ())
        if int(value) != captive_id
    ]
    sync_city_runtime_table(prisoner_fx)
    prisoner_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        prisoner_fx.state,
        prisoner_fx.battle,
    )
    prisoner_result = call(prisoner_fx, {
        "all_army_menu_result_08058294": 0,
        "executable_all_army_retreat_08058d70": {
            "preselector_result_080bf948": int(prisoner_targets[0]),
            "prisoner_target_city_result_080bf7d8": int(prisoner_targets[0]),
            "current_root_target_city_result_080bf7d8": 0xFF,
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 1,
        },
    })
    prisoner_trace = dict(
        dict(dict(prisoner_result.get("lower_tail", {})).get("trace", {}))
        .get("lower_call", {})
        .get("trace", {})
    )
    prisoner_shared = dict(
        prisoner_trace.get("shared_retreat_result_apply_08058bac", {})
    )
    prisoner_selector = dict(prisoner_shared.get("prisoner_target_08058760", {}))
    prisoner_transfer = dict(prisoner_shared.get("prisoner_transfer_080411fc", {}))
    prisoner_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        prisoner_fx.state,
        prisoner_fx.battle,
    )
    captive_after_raw = bytes(captive.gba_runtime_a_raw_record)
    source_after_raw = bytes(prisoner_city.gba_runtime_raw_record)
    target_after_raw = bytes(prisoner_target.gba_runtime_raw_record)
    if (
        tuple(prisoner_transfer.get("source_captive_chain_before", ()) or ()) != (captive_id,)
        or tuple(prisoner_transfer.get("source_captive_chain_after", ()) or ())
        or tuple(prisoner_transfer.get("target_captive_chain_after", ()) or ()) != (captive_id,)
        or int.from_bytes(source_after_raw[0x08:0x0A], "little") != 0xFFFF
        or int.from_bytes(target_after_raw[0x08:0x0A], "little") != captive_id
        or int(captive_after_raw[0x09]) != int(prisoner_target.id)
        or int(getattr(captive, "city_id", -1)) != int(prisoner_target.id)
        or int(getattr(captive, "status_b09", -1)) != int(prisoner_target.id)
        or not bool(getattr(captive, "is_captured", False))
        or int(prisoner_selector.get("selector_addr", 0)) != 0x08058760
        or int(prisoner_selector.get("shared_selector_family_addr", 0)) != 0x080583D0
        or int(prisoner_before.get("rng_seed", -1)) != int(prisoner_after.get("rng_seed", -2))
        or not tuple(prisoner_transfer.get("runtime_a_changed_offsets", ()) or ())
        or not tuple(prisoner_transfer.get("city_table_changed_offsets", ()) or ())
    ):
        raise AssertionError(f"0x08058B30/0x080411FC captive-chain mismatch: {prisoner_result}")

    # The actor==0xFFFF resource branch uses the waiting-selected city when
    # present, otherwise the current battle city.  The lower helpers update
    # city objects, per-city records and the central 43-row table together.
    resource_fx = _new_fixture(attacker_count=1, defender_count=1)
    resource_city = resource_fx.state.get_city(
        int(bytes(resource_fx.battle.gba_current_battle_work_raw)[7])
    )
    if resource_city is None:
        raise AssertionError("0x08058BAC resource fixture current city is missing")
    resource_targets = tuple(
        int(value)
        for value in battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
            resource_fx.state,
            resource_fx.battle,
        ).get("candidate_city_ids", ())
    )
    if not resource_targets:
        raise AssertionError("0x08058BAC resource fixture has no target city")
    resource_target = resource_fx.state.get_city(int(resource_targets[0]))
    if resource_target is None:
        raise AssertionError("0x08058BAC resource target is missing")
    source_resource_raw = bytearray(bytes(resource_city.gba_runtime_raw_record))
    target_resource_raw = bytearray(bytes(resource_target.gba_runtime_raw_record))
    source_resource_raw[0x12:0x14] = (123).to_bytes(2, "little")
    source_resource_raw[0x14:0x16] = (456).to_bytes(2, "little")
    target_resource_raw[0x12:0x14] = (1000).to_bytes(2, "little")
    target_resource_raw[0x14:0x16] = (2000).to_bytes(2, "little")
    resource_city.gba_runtime_raw_record = bytes(source_resource_raw)
    resource_target.gba_runtime_raw_record = bytes(target_resource_raw)
    resource_city.gold = 123
    resource_city.food = 456
    resource_target.gold = 1000
    resource_target.food = 2000
    sync_city_runtime_table(resource_fx)
    resource_move = battle_loop_module._battle_ai_transfer_city_resources_08058bac(
        resource_fx.state,
        resource_fx.battle,
        int(resource_target.id),
    )
    source_resource_after = bytes(resource_city.gba_runtime_raw_record)
    target_resource_after = bytes(resource_target.gba_runtime_raw_record)
    resource_table_after = bytes(resource_fx.state.gba_city_runtime_table_raw)
    if (
        int.from_bytes(source_resource_after[0x12:0x14], "little") != 0
        or int.from_bytes(source_resource_after[0x14:0x16], "little") != 0
        or int.from_bytes(target_resource_after[0x12:0x14], "little") != 1123
        or int.from_bytes(target_resource_after[0x14:0x16], "little") != 2456
        or int(resource_city.gold) != 0
        or int(resource_city.food) != 0
        or int(resource_target.gold) != 1123
        or int(resource_target.food) != 2456
        or resource_table_after[int(resource_city.id) * 0x5C:(int(resource_city.id) + 1) * 0x5C] != source_resource_after
        or resource_table_after[int(resource_target.id) * 0x5C:(int(resource_target.id) + 1) * 0x5C] != target_resource_after
        or tuple(resource_move.get("native_call_order", ()) or ()) != (
            0x080A8564,
            0x080A8608,
            0x080A8644,
            0x080A86E8,
            0x080A85C4,
            0x080A86A4,
        )
    ):
        raise AssertionError(
            "0x08058BAC resource transfer/raw sync mismatch: "
            f"move={resource_move}; "
            f"source_object=({resource_city.gold},{resource_city.food}); "
            f"target_object=({resource_target.gold},{resource_target.food}); "
            f"source_raw={source_resource_after[0x12:0x16].hex()}; "
            f"target_raw={target_resource_after[0x12:0x16].hex()}; "
            f"source_table_match="
            f"{resource_table_after[int(resource_city.id) * 0x5C:(int(resource_city.id) + 1) * 0x5C] == source_resource_after}; "
            f"target_table_match="
            f"{resource_table_after[int(resource_target.id) * 0x5C:(int(resource_target.id) + 1) * 0x5C] == target_resource_after}"
        )

    # The selected nonzero menu item reaches 0x0805899C.  An empty waiting
    # list reads neither 0x080BF7D8 nor 0x080AF9BC and leaves all gameplay raw
    # state unchanged.
    wait_empty_fx = _new_fixture()
    shape_entry(wait_empty_fx, head_active=True, candidate_exists=True)
    clear_waiting_residents(wait_empty_fx)
    wait_empty = call(wait_empty_fx, {"all_army_menu_result_08058294": 1})
    wait_empty_lower = dict(dict(wait_empty.get("lower_tail", {})).get("trace", {}))
    wait_empty_call = dict(wait_empty_lower.get("lower_call", {}))
    wait_empty_trace = dict(wait_empty_call.get("trace", {}))
    if (
        str(wait_empty_lower.get("branch", ""))
        != "class_zero_head_active_08058d70_selected_waiting_officers"
        or str(wait_empty_call.get("call_mode", "")) != "executable_handler"
        or str(wait_empty_trace.get("branch", "")) != "waiting_list_empty_message_return"
        or bool(wait_empty_trace.get("applied", True))
    ):
        raise AssertionError(f"0x0805899C empty waiting-list branch mismatch: {wait_empty}")
    assert_zero_write(
        wait_empty,
        "class_zero_head_active_08058d70_selected_waiting_officers",
    )

    # With one reserve, the human/nondelegated 0x080583D0 branch consumes an
    # explicit city result.  A zero subset return cancels before 0x080588EC.
    wait_cancel_fx = _new_fixture()
    shape_entry(wait_cancel_fx, head_active=True, candidate_exists=True)
    set_actor_human_nondelegated(wait_cancel_fx)
    wait_cancel_city = clear_waiting_residents(wait_cancel_fx)
    wait_force_id = int(getattr(wait_cancel_city, "force_id", -1))
    prepare_raw_waiting_resident(
        wait_cancel_fx,
        int(wait_cancel_city.id),
        force_id=wait_force_id,
        soldiers=2233,
    )
    sync_city_runtime_table(wait_cancel_fx)
    prepared_wait_list = battle_loop_module._battle_ai_officer_list_0800a9e4(
        wait_cancel_fx.state,
        wait_cancel_fx.battle,
        0x10,
    )
    if int(prepared_wait_list.get("count", 0)) != 1:
        raise AssertionError(f"0x0805899C raw waiting fixture mismatch: {prepared_wait_list}")
    selector5 = battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
        wait_cancel_fx.state,
        wait_cancel_fx.battle,
    )
    target_ids = tuple(int(v) for v in selector5.get("candidate_city_ids", ()))
    if not target_ids:
        raise AssertionError("0x0805899C fixture has no selector-5 target")
    target_city_id = int(target_ids[0])
    manual_gate = battle_loop_module._battle_ai_current_officer_gate_0805c5dc(
        wait_cancel_fx.state,
        wait_cancel_fx.battle,
        wait_cancel_fx.actor,
    )
    delegated_gate = battle_loop_module._battle_ai_linked_root_delegated_0805be20(
        wait_cancel_fx.state,
        wait_cancel_fx.battle,
        wait_cancel_fx.actor,
        wait_cancel_fx.actor_unit,
    )
    if not bool(manual_gate.get("value", False)) or bool(delegated_gate.get("value", True)):
        raise AssertionError("0x0805899C fixture did not reach human/nondelegated target picker")
    wait_cancel = call(wait_cancel_fx, {
        "all_army_menu_result_08058294": 1,
        "waiting_target_city_result_080bf7d8": target_city_id,
        "waiting_subset_selection_080af9bc": {"return_u16": 0},
    })
    wait_cancel_trace = dict(
        dict(dict(wait_cancel.get("lower_tail", {})).get("trace", {}))
        .get("lower_call", {})
        .get("trace", {})
    )
    if (
        str(wait_cancel_trace.get("branch", ""))
        != "subset_picker_zero_or_0xffff_return"
        or bool(wait_cancel_trace.get("applied", True))
        or int(dict(wait_cancel_trace.get("target_selector_080583d0", {})).get("selected_city_id", -1))
        != target_city_id
    ):
        raise AssertionError(f"0x0805899C subset cancel mismatch: {wait_cancel}")

    # A positive picker result and nonzero bitmap entry call 0x080588EC for the
    # selected reserve only.  0x080097AC/0x08009924 update runtime-A and city
    # raw chains, 0x0805CD38/0x0805BC70 update runtime-B, while the active actor,
    # battle globals and route work remain untouched.
    wait_apply_fx = _new_fixture()
    shape_entry(wait_apply_fx, head_active=True, candidate_exists=True)
    set_actor_human_nondelegated(wait_apply_fx)
    wait_apply_city = clear_waiting_residents(wait_apply_fx)
    reserve = prepare_raw_waiting_resident(
        wait_apply_fx,
        int(wait_apply_city.id),
        force_id=int(getattr(wait_apply_city, "force_id", -1)),
        soldiers=2233,
    )
    sync_city_runtime_table(wait_apply_fx)
    apply_selector5 = battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
        wait_apply_fx.state,
        wait_apply_fx.battle,
    )
    apply_target_ids = tuple(int(v) for v in apply_selector5.get("candidate_city_ids", ()))
    if not apply_target_ids:
        raise AssertionError("0x0805899C apply fixture has no selector-5 target")
    apply_target = int(apply_target_ids[0])
    actor_before = (
        int(wait_apply_fx.actor_unit.x),
        int(wait_apply_fx.actor_unit.y),
        int(getattr(wait_apply_fx.actor_unit, "facing", getattr(wait_apply_fx.actor, "battle_facing", -1))),
        int(wait_apply_fx.actor.battle_runtime_b16),
    )
    wait_apply = call(wait_apply_fx, {
        "all_army_menu_result_08058294": 1,
        "waiting_target_city_result_080bf7d8": apply_target,
        "waiting_subset_selection_080af9bc": {
            "return_u16": 1,
            "bitmap_u8": (1,),
        },
    })
    wait_apply_trace = dict(
        dict(dict(wait_apply.get("lower_tail", {})).get("trace", {}))
        .get("lower_call", {})
        .get("trace", {})
    )
    wait_apply_rows = tuple(wait_apply_trace.get("waiting_officer_apply_080588ec", ()) or ())
    wait_apply_diff = dict(wait_apply_trace.get("state_diff", {}))
    if (
        str(wait_apply_trace.get("branch", ""))
        != "positive_subset_result_apply_selected_bitmap_rows"
        or not bool(wait_apply_trace.get("applied", False))
        or len(wait_apply_rows) != 1
        or int(getattr(reserve, "city_id", -1)) != apply_target
        or not dict(wait_apply_rows[0]).get("owned_chain_remove_080097ac")
        or not dict(wait_apply_rows[0]).get("city_insert_08009924")
        or not tuple(wait_apply_diff.get("runtime_a_changed_offsets", ()) or ())
        or not tuple(wait_apply_diff.get("runtime_b_changed_offsets", ()) or ())
        or not {int(wait_apply_city.id), int(apply_target)}.issubset(
            set(int(v) for v in tuple(wait_apply_diff.get("changed_city_ids", ()) or ()))
        )
        or tuple(wait_apply_diff.get("battle_global_changed_offsets", ()) or ())
        or not bool(wait_apply_diff.get("route_work_unchanged", False))
        or actor_before != (
            int(wait_apply_fx.actor_unit.x),
            int(wait_apply_fx.actor_unit.y),
            int(getattr(wait_apply_fx.actor_unit, "facing", getattr(wait_apply_fx.actor, "battle_facing", -1))),
            int(wait_apply_fx.actor.battle_runtime_b16),
        )
    ):
        raise AssertionError(f"0x0805899C selected reserve apply mismatch: {wait_apply}")

    # Missing the positive-result bitmap is rejected before the 0x080097AC
    # first gameplay write.
    strict_wait_fx = _new_fixture()
    shape_entry(strict_wait_fx, head_active=True, candidate_exists=True)
    set_actor_human_nondelegated(strict_wait_fx)
    strict_wait_city = clear_waiting_residents(strict_wait_fx)
    prepare_raw_waiting_resident(
        strict_wait_fx,
        int(strict_wait_city.id),
        force_id=int(getattr(strict_wait_city, "force_id", -1)),
        soldiers=1500,
    )
    sync_city_runtime_table(strict_wait_fx)
    strict_targets = tuple(
        int(v)
        for v in battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
            strict_wait_fx.state,
            strict_wait_fx.battle,
        ).get("candidate_city_ids", ())
    )
    before_strict_wait = battle_loop_module._battle_enemy_handler_state_snapshot(
        strict_wait_fx.state,
        strict_wait_fx.battle,
    )
    try:
        call(strict_wait_fx, {
            "all_army_menu_result_08058294": 1,
            "waiting_target_city_result_080bf7d8": int(strict_targets[0]),
            "waiting_subset_selection_080af9bc": {"return_u16": 1},
        })
    except ValueError:
        pass
    else:
        raise AssertionError("0x0805899C invented a missing positive-result bitmap")
    after_strict_wait = battle_loop_module._battle_enemy_handler_state_snapshot(
        strict_wait_fx.state,
        strict_wait_fx.battle,
    )
    if before_strict_wait != after_strict_wait:
        raise AssertionError("0x0805899C strict bitmap failure partially wrote gameplay state")

    # Missing or extra external inputs fail before every gameplay write.  No
    # fallback confirmation, target city or selected branch is manufactured.
    strict_cases: tuple[tuple[BattleFixture, dict[str, Any]], ...] = ()
    missing_menu_fx = _new_fixture()
    shape_entry(missing_menu_fx)
    strict_cases += ((missing_menu_fx, {}),)
    selected_missing_trace_fx = _new_fixture()
    shape_entry(selected_missing_trace_fx, candidate_exists=True)
    strict_cases += ((selected_missing_trace_fx, {"non_head_menu_result_08058294": 1}),)
    extra_cancel_fx = _new_fixture()
    shape_entry(extra_cancel_fx)
    strict_cases += ((extra_cancel_fx, {
        "non_head_menu_result_08058294": 0xFFFF,
        "unit_retreat_tail_trace_0805815c": {"unused": True},
    }),)
    for strict_fx, payload in strict_cases:
        before = battle_loop_module._battle_enemy_handler_state_snapshot(
            strict_fx.state,
            strict_fx.battle,
        )
        try:
            call(strict_fx, payload)
        except ValueError:
            pass
        else:
            raise AssertionError(f"0x08058E28 accepted an unsupported fallback input: {payload}")
        after = battle_loop_module._battle_enemy_handler_state_snapshot(
            strict_fx.state,
            strict_fx.battle,
        )
        if before != after:
            raise AssertionError(f"0x08058E28 strict failure partially wrote state: {payload}")


def audit_normal_attack() -> None:
    fx = _new_fixture()
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    record = gba_battle_local_attack_shell(fx.state, int(fx.actor.id), manual_target_id=int(fx.target.id))
    _assert_record_ok("normal attack", record)
    _assert_target_lost_troops("normal attack", fx.target_unit, before_troops)
    _assert_cost_increased("normal attack", fx.actor, before_cost)
    _assert_no_true_pending("normal_attack", record)
    damage = dict(record.get("damage", {}) or {})
    if not bool(damage.get("ok", False)):
        raise AssertionError(f"normal attack damage detail was not successful\n{record}")
    _assert_no_true_pending("normal_attack_damage", damage)

    class RecordingRng(_SeqRng):
        def __init__(self) -> None:
            super().__init__((0, 0, 0, 0, 0, 0, 1))
            self.uppers: list[int] = []

        def rand(self, upper: int) -> int:
            self.uppers.append(int(upper))
            return super().rand(upper)

    def sync_runtime_b(fx: BattleFixture, officer: Any, unit: Any, troops: int) -> None:
        troops_i = max(0, int(troops))
        officer.battle_runtime_b12 = troops_i
        officer.battle_runtime_b14 = 80
        officer.battle_runtime_b15 = 90
        officer.battle_runtime_b16 = 8
        officer.battle_side_cost_byte = 10
        unit.soldiers = troops_i
        unit.runtime_readiness_byte = 8
        flags_raw = int(getattr(officer, "battle_runtime_flags1a", -1))
        if not 0 <= flags_raw <= 0xFFFF:
            raise AssertionError("normal-handler fixture lacks runtime-B +0x1A")
        flags = flags_raw & ~0x80
        officer.battle_runtime_flags1a = flags
        unit.battle_runtime_flags1a = flags
        record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or bytes(0x1C)))
        if len(record) < 0x1C:
            raise AssertionError("normal-handler runtime-B record is truncated")
        record[0x07] = 10
        record[0x12:0x14] = troops_i.to_bytes(2, "little")
        record[0x14] = 80
        record[0x15] = 90
        record[0x16] = 8
        record[0x1A:0x1C] = flags.to_bytes(2, "little")
        officer.gba_runtime_b_raw_record = bytes(record)
        table = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
        start = (int(officer.id) - 1) * 0x1C
        if start < 0 or start + 0x1C > len(table):
            raise AssertionError("normal-handler runtime-B table cannot address officer")
        table[start:start + 0x1C] = record
        fx.state.gba_officer_runtime_b_table_raw = bytes(table)

    expected_common = (
        0x0803BB48,
        0x08028990,
        0x0805B044,
        0x0805C194,
        0x08071500,
        0x0805B88C,
        0x080377D8,
        0x0805ACF8,
    )
    cases = (
        ("both_alive", 700, 700, "", expected_common + (0x0805ACF8,)),
        ("target_zero", 700, 1, "target", expected_common + (0x0805BC24, 0x0805E788)),
        ("actor_zero", 1, 700, "actor", expected_common + (0x0805ACF8, 0x0805BC24, 0x0805E788)),
        ("both_zero", 1, 1, "target", expected_common + (0x0805BC24, 0x0805E788)),
    )
    for label, actor_troops, target_troops, defeat_subject, expected_order in cases:
        fx = _new_fixture()
        sync_runtime_b(fx, fx.actor, fx.actor_unit, actor_troops)
        sync_runtime_b(fx, fx.target, fx.target_unit, target_troops)
        runtime_a_before = bytes(fx.state.gba_officer_runtime_a_table_raw)
        runtime_b_before = bytes(fx.state.gba_officer_runtime_b_table_raw)
        global_before = bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"")
        original_rng = battle_contact_module.rng
        sequence = RecordingRng()
        battle_contact_module.rng = sequence
        try:
            applied = battle_contact_module.gba_battle_attack_apply_normal(
                fx.state,
                int(fx.actor.id),
                int(fx.target.id),
                caller_return_thumb=0x0802C9CF,
            )
        finally:
            battle_contact_module.rng = original_rng
        if tuple(sequence.uppers) != (0x29, 0x32, 10, 0x29, 0x32, 15, 3):
            raise AssertionError(f"0x08028CF0 {label} RNG order mismatch: {sequence.uppers}")
        action_end = dict(applied.get("action_end_0805c194", {}) or {})
        native_return = dict(applied.get("native_return", {}) or {})
        state_diff = dict(applied.get("state_diff", {}) or {})
        defeat_call = dict(applied.get("defeat_tail_call", {}) or {})
        runtime_b_after = bytes(fx.state.gba_officer_runtime_b_table_raw)
        changed_offsets = tuple(state_diff.get("runtime_b_changed_offsets", ()) or ())
        actor_start = (int(fx.actor.id) - 1) * 0x1C
        target_start = (int(fx.target.id) - 1) * 0x1C
        allowed_offsets = {
            *(actor_start + offset for offset in (0x07, 0x12, 0x13, 0x14, 0x15, 0x16, 0x1A, 0x1B)),
            *(target_start + offset for offset in (0x12, 0x13, 0x14, 0x15)),
        }
        required_offsets = {
            actor_start + 0x07,
            actor_start + 0x16,
            actor_start + 0x1A,
        }
        if not ({actor_start + 0x12, actor_start + 0x13} & set(changed_offsets)):
            raise AssertionError(f"0x08028CF0 {label} actor +0x12 did not change: {changed_offsets}")
        if not ({target_start + 0x12, target_start + 0x13} & set(changed_offsets)):
            raise AssertionError(f"0x08028CF0 {label} target +0x12 did not change: {changed_offsets}")
        if (
            tuple(applied.get("call_order", ()) or ()) != tuple(expected_order)
            or str(applied.get("defeat_tail_subject", "")) != defeat_subject
            or int(action_end.get("readiness_before", -1)) != 8
            or int(action_end.get("readiness_after", -1)) != 0
            or not bool(action_end.get("action_ended_after", False))
            or int(native_return.get("return_value", 0)) != 0x0802C9CF
            or int(dict(applied.get("cost_rng_08071500", {}) or {}).get("handler_local_rng_call_count", 0)) != 1
            or int(dict(applied.get("cost_rng_08071500", {}) or {}).get("delta", 0)) != 2
            or int(fx.actor.battle_runtime_b16) != 0
            or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
            or bytes(fx.state.gba_officer_runtime_a_table_raw) != runtime_a_before
            or bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"") != global_before
            or tuple(state_diff.get("runtime_a_changed_offsets", ()) or ())
            or tuple(state_diff.get("battle_global_changed_offsets", ()) or ())
            or not bool(state_diff.get("route_work_unchanged", False))
            or not bool(state_diff.get("position_facing_unchanged", False))
            or not required_offsets.issubset(set(changed_offsets))
            or not set(changed_offsets).issubset(allowed_offsets)
            or changed_offsets != tuple(
                index for index, pair in enumerate(zip(runtime_b_before, runtime_b_after))
                if pair[0] != pair[1]
            )
        ):
            raise AssertionError(f"0x08028CF0 {label} apply mismatch: {applied}")
        if defeat_subject:
            expected_id = int(fx.target.id) if defeat_subject == "target" else int(fx.actor.id)
            opponent = fx.actor if defeat_subject == "target" else fx.target
            opponent_class = int(getattr(opponent, "battle_entry_battle_class", -1)) & 0xFF
            defeat_args = tuple(defeat_call.get("args", ()) or ())
            if defeat_args != (expected_id, opponent_class, 1, 0):
                raise AssertionError(f"0x08028CF0 {label} defeat subject mismatch: {defeat_call}")
        elif bool(defeat_call.get("called", True)):
            raise AssertionError(f"0x08028CF0 {label} unexpectedly called defeat tail: {defeat_call}")
        if label == "both_zero" and not bool(applied.get("both_zero_target_branch_wins", False)):
            raise AssertionError(f"0x08028CF0 both-zero branch priority mismatch: {applied}")


def audit_cooperative_attack() -> None:
    fx = _new_fixture(attacker_count=3)
    before_troops = _troops(fx.target_unit)
    before_costs = {int(officer.id): _cost(officer) for officer, _unit in fx.attackers}
    record = gba_battle_cooperative_attack_shell(fx.state, int(fx.actor.id), target_id=int(fx.target.id))
    _assert_record_ok("cooperative attack", record)
    if int(record.get("helper_count", 0)) <= 1:
        raise AssertionError("cooperative attack did not include multiple helpers")
    _assert_target_lost_troops("cooperative attack", fx.target_unit, before_troops)
    changed = [
        officer for officer, _unit in fx.attackers
        if _cost(officer) > before_costs[int(officer.id)]
    ]
    if len(changed) < 2:
        raise AssertionError("cooperative attack did not write helper action costs")
    if any(
        int(officer.battle_runtime_b16) != 0
        or (int(officer.battle_runtime_flags1a) & 0x80) == 0
        for officer in changed
    ):
        raise AssertionError(f"cooperative attack did not end each helper action: {record}")

    single = _new_fixture(attacker_count=1)
    single_before = _troops(single.target_unit)
    av = gba_battle_cooperative_availability(single.state, int(single.actor.id), int(single.target.id))
    if bool(av.get("allowed", False)) or str(av.get("reason", "")) != "helper_count_le_1_menu_unavailable":
        raise AssertionError(f"single-helper cooperative availability should be menu-unavailable\n{av}")
    blocked = gba_battle_cooperative_attack_shell(single.state, int(single.actor.id), target_id=int(single.target.id))
    if bool(blocked.get("ok", False)) or str(blocked.get("blocked_reason", "")) != "manual_target_not_available_for_issei":
        raise AssertionError(f"single-helper cooperative shell should not execute\n{blocked}")
    if _troops(single.target_unit) != single_before:
        raise AssertionError(f"single-helper cooperative path damaged target like a fallback attack: {single_before}->{_troops(single.target_unit)}\n{blocked}")

    auto = _new_fixture(attacker_count=3, defender_count=2)
    actor, actor_unit = auto.attackers[0]
    helper, helper_unit = auto.attackers[1]
    _place_unit(auto.state, actor, actor_unit, 7, 4, troops=700, unit_type=2)
    _place_unit(auto.state, helper, helper_unit, 6, 6, troops=700, unit_type=2)
    target_a, target_a_unit = auto.defenders[0]
    target_b, target_b_unit = auto.defenders[1]
    _place_unit(auto.state, target_a, target_a_unit, 6, 5, troops=2000, unit_type=1)
    _place_unit(auto.state, target_b, target_b_unit, 7, 5, troops=7000, unit_type=1)
    for obj in (target_a, target_a_unit):
        obj.battle_runtime_flags1a = int(getattr(obj, "battle_runtime_flags1a", 0) or 0) & ~0x20
    for obj in (target_b, target_b_unit):
        obj.battle_runtime_flags1a = (int(getattr(obj, "battle_runtime_flags1a", 0) or 0) & ~0x20) | 0x20
    listing = gba_battle_cooperative_targets(auto.state, int(actor.id))
    candidates = tuple(dict(row) for row in tuple(listing.get("candidates", ()) or ()))
    if len(candidates) < 2:
        raise AssertionError(f"cooperative auto picker fixture did not build two candidates\n{listing}")
    by_id = {int(row.get("officer_id", -1)): row for row in candidates}
    score_a = int(by_id[int(target_a.id)].get("auto_contact_score", 0) or 0)
    score_b = int(by_id[int(target_b.id)].get("auto_contact_score", 0) or 0)
    if score_b <= score_a:
        raise AssertionError(f"0x08023E34 head-active multiplier did not outrank weaker target\n{listing}")
    auto_record = gba_battle_cooperative_attack_shell(auto.state, int(actor.id))
    _assert_record_ok("cooperative auto picker", auto_record)
    if str(auto_record.get("selected_by", "")) != "auto_080248e4_argmax":
        raise AssertionError(f"cooperative auto picker did not report 0x080248E4 argmax\n{auto_record}")
    if int(auto_record.get("target_officer_id", -1)) != int(target_b.id):
        raise AssertionError(f"cooperative auto picker selected weakest fallback instead of 0x08023E34 argmax\n{auto_record}\n{listing}")


def audit_assault() -> None:
    fx = _new_fixture()
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    record = gba_battle_direct_assault_shell(fx.state, int(fx.actor.id), target_id=int(fx.target.id))
    _assert_record_ok("assault", record)
    _assert_target_lost_troops("assault", fx.target_unit, before_troops)
    _assert_cost_increased("assault", fx.actor, before_cost)
    if int(fx.actor.battle_runtime_b16) != 0 or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0:
        raise AssertionError(f"assault did not apply 0x0805C194 action end: {record}")

    auto = _new_fixture(defender_count=2)
    _place_unit(auto.state, auto.actor, auto.actor_unit, 5, 5, troops=900, unit_type=1)
    inactive, inactive_unit = auto.defenders[0]
    active, active_unit = auto.defenders[1]
    _place_unit(auto.state, inactive, inactive_unit, 6, 5, troops=3000, unit_type=1)
    _place_unit(auto.state, active, active_unit, 5, 4, troops=3000, unit_type=1)
    for obj in (inactive, inactive_unit):
        obj.battle_runtime_flags1a = int(getattr(obj, "battle_runtime_flags1a", 0) or 0) & ~0x20
    for obj in (active, active_unit):
        obj.battle_runtime_flags1a = (int(getattr(obj, "battle_runtime_flags1a", 0) or 0) & ~0x20) | 0x20
    listing = gba_battle_assault_targets(auto.state, int(auto.actor.id))
    by_id = {int(row.get("officer_id", -1)): dict(row) for row in tuple(listing.get("candidates", ()) or ())}
    if int(by_id[int(active.id)].get("assault_score", 0) or 0) <= int(by_id[int(inactive.id)].get("assault_score", 0) or 0):
        raise AssertionError(f"assault auto picker did not apply 0x0805BEA8 score boost\n{listing}")
    auto_record = gba_battle_direct_assault_shell(auto.state, int(auto.actor.id))
    _assert_record_ok("assault auto picker", auto_record)
    if str(auto_record.get("selected_by", "")) != "auto_assault_score_argmax":
        raise AssertionError(f"assault auto picker did not report score argmax\n{auto_record}")
    if int(auto_record.get("target_officer_id", -1)) != int(active.id):
        raise AssertionError(f"assault auto picker ignored 0x08023D2C score argmax\n{auto_record}\n{listing}")


def audit_ranged() -> None:
    isqrt_cases = {0: 0, 1: 1, 2: 1, 3: 1, 4: 2, 0xFFFF: 0xFF}
    actual_isqrt = {
        value: battle_contact_module._u16_isqrt_08070fb0(value)
        for value in isqrt_cases
    }
    if actual_isqrt != isqrt_cases:
        raise AssertionError(f"0x08070FB0 u16 isqrt mismatch: {actual_isqrt}")
    if (
        battle_contact_module._u16_muldiv_0807104c(7, 8, 5) != 11
        or battle_contact_module._u16_muldiv_0807104c(7, 8, 0) != 0xFFFF
    ):
        raise AssertionError("0x0807104C u16 multiply/divide edge mismatch")
    fx = _new_fixture()
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    record = gba_battle_ranged_or_bombard_attack_shell(
        fx.state,
        int(fx.actor.id),
        target_id=int(fx.target.id),
        catapult=False,
    )
    _assert_record_ok("ranged attack", record)
    _assert_target_lost_troops("ranged attack", fx.target_unit, before_troops)
    _assert_cost_increased("ranged attack", fx.actor, before_cost)
    damage_detail = dict(record.get("damage_detail", {}) or {})
    if (
        int(damage_detail.get("denominator", -1))
        != battle_contact_module._u16_isqrt_08070fb0(
            int(damage_detail.get("denominator_input_u16", -1))
        )
        or int(damage_detail.get("u16_isqrt_addr", 0)) != 0x08070FB0
        or int(damage_detail.get("u16_muldiv_addr", 0)) != 0x0807104C
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"ranged isqrt/action-end mismatch: {record}")

    auto = _new_fixture(defender_count=2)
    _place_unit(auto.state, auto.actor, auto.actor_unit, 5, 5, troops=900, unit_type=2)
    weak, weak_unit = auto.defenders[0]
    strong, strong_unit = auto.defenders[1]
    _place_unit(auto.state, weak, weak_unit, 6, 5, troops=600, unit_type=1)
    _place_unit(auto.state, strong, strong_unit, 7, 5, troops=3000, unit_type=1)
    auto_record = gba_battle_ranged_or_bombard_attack_shell(auto.state, int(auto.actor.id), catapult=False)
    _assert_record_ok("ranged auto picker", auto_record)
    if str(auto_record.get("selected_by", "")) != "auto_0802484c_argmax":
        raise AssertionError(f"ranged auto picker did not report 0x0802484C argmax\n{auto_record}")
    if int(auto_record.get("target_officer_id", -1)) != int(strong.id):
        raise AssertionError(f"ranged auto picker selected weakest fallback instead of troop argmax\n{auto_record}")


def audit_catapult() -> None:
    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit, 3, 5, troops=700, unit_type=6)
    _place_unit(fx.state, fx.target, fx.target_unit, 6, 5, troops=700, unit_type=1)
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    record = gba_battle_ranged_or_bombard_attack_shell(
        fx.state,
        int(fx.actor.id),
        target_id=int(fx.target.id),
        catapult=True,
    )
    _assert_record_ok("catapult", record)
    _assert_target_lost_troops("catapult", fx.target_unit, before_troops)
    _assert_cost_increased("catapult", fx.actor, before_cost)
    damage_detail = dict(record.get("damage_detail", {}) or {})
    if (
        int(damage_detail.get("denominator", -1))
        != battle_contact_module._u16_isqrt_08070fb0(
            int(damage_detail.get("denominator_input_u16", -1))
        )
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"catapult isqrt/action-end mismatch: {record}")

    auto = _new_fixture(defender_count=2)
    _place_unit(auto.state, auto.actor, auto.actor_unit, 3, 5, troops=900, unit_type=6)
    weak, weak_unit = auto.defenders[0]
    strong, strong_unit = auto.defenders[1]
    _place_unit(auto.state, weak, weak_unit, 6, 5, troops=700, unit_type=1)
    _place_unit(auto.state, strong, strong_unit, 7, 5, troops=3000, unit_type=1)
    auto_record = gba_battle_ranged_or_bombard_attack_shell(auto.state, int(auto.actor.id), catapult=True)
    _assert_record_ok("catapult auto picker", auto_record)
    if str(auto_record.get("selected_by", "")) != "auto_08024898_argmax":
        raise AssertionError(f"catapult auto picker did not report 0x08024898 argmax\n{auto_record}")
    if int(auto_record.get("target_officer_id", -1)) != int(strong.id):
        raise AssertionError(f"catapult auto picker selected weakest fallback instead of troop+10 argmax\n{auto_record}")


def audit_fire_arrow() -> None:
    fx = _new_fixture()
    fx.battle.is_naval = True
    fx.battle.weather = 0
    city_work = bytearray(bytes(fx.battle.gba_current_city_work_raw))
    city_work[0x0D] = 0
    fx.battle.gba_current_city_work_raw = bytes(city_work)
    rng.set_seed32(0)
    before_cost = _cost(fx.actor)
    before_troops = _troops(fx.target_unit)
    before_runtime_b18 = int(getattr(fx.actor, "battle_runtime_b18", 0)) & 0xFF
    record = gba_battle_fire_arrow_shell(fx.state, int(fx.actor.id), target_id=int(fx.target.id))
    _assert_record_ok("fire arrow", record)
    if not bool(record.get("fire_after", False)):
        raise AssertionError("fire arrow did not set a fire cell")
    if int(record.get("menu_index", -1)) != GBA_BATTLE_FIRE_ARROW_MENU_INDEX:
        raise AssertionError(f"fire arrow menu index mismatch: {record}")
    if int(record.get("out_flag_offset", -1)) != GBA_BATTLE_FIRE_ARROW_OUT_FLAG_OFFSET:
        raise AssertionError(f"fire arrow out-flag offset mismatch: {record}")
    if int(record.get("actor_runtime_b18_before", -1)) != before_runtime_b18:
        raise AssertionError(f"fire arrow runtime-B +0x18 before mismatch: {record}")
    if int(record.get("actor_runtime_b18_after", -1)) != before_runtime_b18:
        raise AssertionError(f"fire arrow unexpectedly changed runtime-B +0x18: {record}")
    if bool(record.get("runtime_b18_consumed", True)):
        raise AssertionError(f"fire arrow capability byte should not be consumed: {record}")
    if (
        int(record.get("damage", 0)) <= 0
        or int(record.get("target_troops_before", -1)) != before_troops
        or int(record.get("target_troops_after", before_troops)) >= before_troops
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
        or int(dict(record.get("action_end_detail", {})).get("apply_addr", 0)) != 0x0805C194
        or int(dict(record.get("availability_detail", {})).get("damage_muldiv_8_5_addr", 0)) != 0x0807104C
    ):
        raise AssertionError(f"fire arrow damage/action-end tail mismatch: {record}")
    _assert_cost_increased("fire arrow", fx.actor, before_cost)

    fx.battle.weather = 3
    blocked_weather = gba_battle_fire_arrow_availability(fx.state, int(fx.actor.id), int(fx.target.id))
    if blocked_weather.get("reason") != "weather_3_or_4_forbidden":
        raise AssertionError(f"fire arrow weather gate mismatch: {blocked_weather}")

    fx.battle.weather = 0
    fx.battle.is_naval = False
    blocked_naval = gba_battle_fire_arrow_availability(fx.state, int(fx.actor.id), int(fx.target.id))
    if blocked_naval.get("reason") != "non_naval_battle_forbidden":
        raise AssertionError(f"fire arrow naval gate mismatch: {blocked_naval}")

    auto = _new_fixture(defender_count=2)
    auto.battle.is_naval = True
    auto.battle.weather = 0
    _place_unit(auto.state, auto.actor, auto.actor_unit, 5, 5, troops=900, unit_type=2)
    weak, weak_unit = auto.defenders[0]
    strong, strong_unit = auto.defenders[1]
    _place_unit(auto.state, weak, weak_unit, 6, 5, troops=600, unit_type=1)
    _place_unit(auto.state, strong, strong_unit, 7, 5, troops=3000, unit_type=1)
    auto_record = gba_battle_fire_arrow_shell(auto.state, int(auto.actor.id))
    _assert_record_ok("fire arrow auto picker", auto_record)
    if str(auto_record.get("selected_by", "")) != "auto_0802484c_argmax":
        raise AssertionError(f"fire arrow auto picker did not report 0x0802484C argmax\n{auto_record}")
    if int(auto_record.get("target_officer_id", -1)) != int(strong.id):
        raise AssertionError(f"fire arrow auto picker selected weakest fallback instead of SHOOT_ENEMY argmax\n{auto_record}")

    class FireSequence:
        def __init__(self, values: tuple[int, ...]) -> None:
            self.values = values
            self.index = 0
            self.uppers: list[int] = []

        def rand(self, upper: int) -> int:
            self.uppers.append(int(upper))
            if self.index >= len(self.values):
                raise AssertionError("fire-arrow deterministic RNG exhausted")
            value = int(self.values[self.index])
            self.index += 1
            if not 0 <= value < int(upper):
                raise AssertionError(f"fire-arrow RNG value {value} invalid for {upper}")
            return value

    # Weather 3/4 returns from 0x0802A764 without its probability call or fire
    # write, while the outer handler still performs damage, action-end and the
    # final rand(3)+1 cost call.
    weather_fx = _new_fixture()
    weather_raw = bytearray(bytes(weather_fx.battle.gba_current_city_work_raw))
    weather_raw[0x0D] = 3
    weather_fx.battle.gba_current_city_work_raw = bytes(weather_raw)
    weather_fx.battle.weather = 3
    weather_sequence = FireSequence((0, 0))
    original_rng = battle_contact_module.rng
    battle_contact_module.rng = weather_sequence
    try:
        weather_record = battle_contact_module.gba_battle_apply_fire_arrow(
            weather_fx.state,
            int(weather_fx.actor.id),
            int(weather_fx.target.id),
        )
    finally:
        battle_contact_module.rng = original_rng
    weather_tail = dict(weather_record.get("fire_tail_0802a764", {}) or {})
    if (
        tuple(weather_sequence.uppers) != (40, 3)
        or str(weather_tail.get("branch", "")) != "weather_3_or_4_return"
        or bool(weather_tail.get("rng_called", True))
        or tuple(weather_record.get("fire_cells_written", ()))
        or int(weather_record.get("target_loss", 0)) <= 0
        or int(weather_fx.actor.battle_runtime_b16) != 0
    ):
        raise AssertionError(f"0x0802A764 weather return mismatch: {weather_record}")

    # When the exact +0x32/+0x33 marker is adjacent, 0x0803E518 forces chance
    # 100.  Success runs 0x0802A6D0 over directions 0..6 and 0x0803E5D0 clears
    # both the marker and current-city-work +0x13 bit 0.
    marker_fx = _new_fixture(target_defender_soldiers=5000)
    marker_raw = bytearray(bytes(marker_fx.battle.gba_current_city_work_raw))
    marker_raw[0x0C] = 3
    marker_raw[0x0D] = 0
    marker_raw[0x10] = 1
    marker_raw[0x13] |= 1
    marker_raw[0x32] = int(marker_fx.target_unit.x) & 0xFF
    marker_raw[0x33] = int(marker_fx.target_unit.y) & 0xFF
    marker_fx.battle.gba_current_city_work_raw = bytes(marker_raw)
    marker_fx.battle.terrain_map_class = 3
    marker_fx.battle.terrain_mode_flag = 1
    marker_fx.battle.weather = 0
    marker_sequence = FireSequence((0, 99, 0))
    original_rng = battle_contact_module.rng
    battle_contact_module.rng = marker_sequence
    try:
        marker_record = battle_contact_module.gba_battle_apply_fire_arrow(
            marker_fx.state,
            int(marker_fx.actor.id),
            int(marker_fx.target.id),
        )
    finally:
        battle_contact_module.rng = original_rng
    marker_tail = dict(marker_record.get("fire_tail_0802a764", {}) or {})
    marker_after = bytes(marker_fx.battle.gba_current_city_work_raw)
    if (
        tuple(marker_sequence.uppers) != (40, 100, 3)
        or str(marker_tail.get("branch", "")) != "marker_adjacency_forces_100"
        or int(marker_tail.get("chance", -1)) != 100
        or not bool(marker_tail.get("success", False))
        or str(marker_tail.get("success_branch", "")) != "marker_spread_0802a6d0"
        or len(tuple(marker_record.get("fire_cells_written", ()))) < 2
        or tuple(marker_after[0x32:0x34]) != (0xFF, 0xFF)
        or (int(marker_after[0x13]) & 1) != 0
        or not bool(marker_record.get("fire_after", False))
    ):
        raise AssertionError(f"0x0802A764 marker-spread mismatch: {marker_record}")


def audit_taunt() -> None:
    fx = _new_fixture()
    fx.actor.morale = 70
    fx.actor_unit.morale = 70
    fx.target.morale = 70
    fx.target_unit.morale = 70
    record = gba_battle_taunt_shell(fx.state, int(fx.actor.id), target_id=int(fx.target.id))
    _assert_record_ok("taunt", record)
    before_pair = (int(record.get("actor_morale_before", 0)), int(record.get("target_morale_before", 0)))
    after_pair = (int(record.get("actor_morale_after", 0)), int(record.get("target_morale_after", 0)))
    if before_pair == after_pair:
        raise AssertionError("taunt did not change morale")


def audit_taunt_0803f000_gate() -> None:
    fx = _new_fixture()
    fx.battle.terrain_mode_flag = 0
    allowed = gba_battle_taunt_availability(fx.state, int(fx.actor.id))
    if not bool(allowed.get("allowed", False)):
        raise AssertionError(f"taunt should pass 0x0803F000 when mode_flag is zero\n{allowed}")
    gate = dict(allowed.get("gate_0803f000", {}) or {})
    if int(gate.get("gate_addr", 0) or 0) != 0x0803F000 or int(gate.get("value", -1) or -1) != 1:
        raise AssertionError(f"taunt availability did not expose 0x0803F000 gate\n{allowed}")
    if "native_0x0803F000_gate_assumed_from_active_battle" in allowed:
        raise AssertionError(f"taunt availability still reports assumed gate\n{allowed}")

    fx.battle.terrain_mode_flag = 1
    blocked = gba_battle_taunt_availability(fx.state, int(fx.actor.id))
    if bool(blocked.get("allowed", False)) or str(blocked.get("reason", "")) != "0x0803F000_gate_zero":
        raise AssertionError(f"taunt should be blocked by 0x0803F000 when mode_flag is nonzero\n{blocked}")
    listing = gba_battle_taunt_shell(fx.state, int(fx.actor.id), target_id=int(fx.target.id))
    if bool(listing.get("ok", False)) or int(listing.get("candidate_count", -1)) != 0:
        raise AssertionError(f"taunt shell ignored 0x0803F000 block\n{listing}")
    _assert_no_true_pending("taunt_0803f000_gate", blocked)
    _assert_no_true_pending("taunt_0803f000_shell", listing)


def _clear_battle_side_sources(officer: Any, unit: Any) -> None:
    for obj in (officer, unit):
        obj.force_id = -1
        obj.battle_entry_battle_class = -1
        obj.battle_class = -1
        obj.entry_battle_class = -1
        obj.battle_runtime_flags1a = -1
        obj.battle_side = -1
        obj.side = -1


def audit_battle_contact_side_unmaterialized_gates() -> None:
    fx = _new_fixture(attacker_count=3)
    _clear_battle_side_sources(fx.actor, fx.actor_unit)
    fx.battle.is_naval = False
    fx.battle.weather = 0
    fx.battle.terrain_mode_flag = 0

    prechecks = (
        ("taunt", gba_battle_taunt_target_precheck(fx.state, int(fx.actor.id), int(fx.target.id))),
        ("fire_arrow", gba_battle_fire_arrow_availability(fx.state, int(fx.actor.id), int(fx.target.id))),
        ("false_report", gba_battle_false_report_target_precheck(fx.state, int(fx.actor.id), int(fx.target.id))),
        ("friendly_fire", gba_battle_friendly_fire_target_precheck(fx.state, int(fx.actor.id), int(fx.target.id))),
        ("confusion", gba_battle_confusion_target_precheck(fx.state, int(fx.actor.id), int(fx.target.id))),
        ("chain", gba_battle_chain_target_precheck(fx.state, int(fx.actor.id), int(fx.target.id))),
        ("cooperative", gba_battle_cooperative_availability(fx.state, int(fx.actor.id), int(fx.target.id))),
    )
    for name, gate in prechecks:
        if bool(gate.get("allowed", False)) or str(gate.get("reason", "")) != "battle_side_unmaterialized":
            raise AssertionError(f"{name} target gate allowed unmaterialized battle side\n{gate}")

    target_lists = (
        ("ranged", gba_battle_ranged_targets(fx.state, int(fx.actor.id))),
        ("catapult", gba_battle_ranged_targets(fx.state, int(fx.actor.id), catapult=True)),
        ("assault", gba_battle_assault_targets(fx.state, int(fx.actor.id))),
        ("fire_arrow", gba_battle_fire_arrow_targets(fx.state, int(fx.actor.id))),
        ("taunt", gba_battle_taunt_targets(fx.state, int(fx.actor.id))),
        ("defection", gba_battle_defection_targets(fx.state, int(fx.actor.id))),
        ("false_report", gba_battle_false_report_targets(fx.state, int(fx.actor.id))),
        ("friendly_fire", gba_battle_friendly_fire_targets(fx.state, int(fx.actor.id))),
        ("confusion", gba_battle_confusion_targets(fx.state, int(fx.actor.id))),
        ("chain", gba_battle_chain_targets(fx.state, int(fx.actor.id))),
        ("fire_stratagem", gba_battle_fire_stratagem_targets(fx.state, int(fx.actor.id))),
        ("duel", gba_battle_duel_targets(fx.state, int(fx.actor.id))),
        ("cooperative", gba_battle_cooperative_targets(fx.state, int(fx.actor.id))),
    )
    for name, listing in target_lists:
        if int(listing.get("candidate_count", len(tuple(listing.get("candidates", ()) or ()))) or 0) != 0:
            raise AssertionError(f"{name} generated targets with unmaterialized battle side\n{listing}")
        if str(listing.get("reason", "")) not in ("", "battle_side_unmaterialized", "taunt_unavailable"):
            raise AssertionError(f"{name} did not expose a stable side-unmaterialized listing\n{listing}")


def _shape_defection_target(fx: BattleFixture) -> None:
    fx.target.loyalty = 50
    fx.target.loyalty_base = 0
    fx.target.compatibility = int(getattr(fx.actor, "compatibility", 75))
    _place_unit(fx.state, fx.target, fx.target_unit, int(fx.target_unit.x), int(fx.target_unit.y), troops=700, unit_type=1)
    _set_defection_runtime_b(fx, fx.target, word08=0, mole_owner=0xFF)
    target_force = fx.state.get_force(int(getattr(fx.target, "force_id", -1)))
    if target_force is not None and int(getattr(target_force, "ruler_id", -2)) == int(getattr(fx.target, "id", -1)):
        target_force.ruler_id = -1


def _set_defection_runtime_b(
    fx: BattleFixture,
    officer: Any,
    *,
    word08: int,
    mole_owner: int,
) -> None:
    officer_id = int(getattr(officer, "id", -1))
    record = bytearray(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or b""))
    table = bytearray(bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b""))
    start = (officer_id - 1) * 0x1C
    if len(record) != 0x1C or not 1 <= officer_id <= 400 or len(table) != 400 * 0x1C:
        raise AssertionError("defection fixture requires exact runtime-B object/table mirrors")
    record[0x01] = int(mole_owner) & 0xFF
    record[0x08:0x0A] = (int(word08) & 0xFFFF).to_bytes(2, "little")
    table[start:start + 0x1C] = record
    officer.gba_runtime_b_raw_record = bytes(record)
    officer.gba_mole_owner_force_id = -1 if int(mole_owner) == 0xFF else int(mole_owner)
    officer.runtime_flags = int(word08) & 0xFFFF
    fx.state.gba_officer_runtime_b_table_raw = bytes(table)


def audit_defection() -> None:
    fx = _new_fixture()
    _shape_defection_target(fx)
    before_cost = _cost(fx.actor)
    before_force = int(getattr(fx.target, "force_id", -1))
    fx.target.battle_defection_promised = True
    record = gba_battle_defection_shell(
        fx.state,
        int(fx.actor.id),
        target_unit_officer_id=int(fx.target.id),
        target_member_id=int(fx.target.id),
    )
    _assert_record_ok("defection", record)
    if not bool(record.get("success", False)):
        raise AssertionError(f"defection promise path did not succeed: {record}")
    if int(getattr(fx.target, "force_id", -1)) == before_force:
        raise AssertionError("defection did not change target force")
    if int(getattr(fx.target, "force_id", -1)) != int(getattr(fx.actor, "force_id", -2)):
        raise AssertionError("defection target did not join actor force")
    if int(getattr(fx.target_unit, "force_id", -1)) != int(getattr(fx.actor, "force_id", -2)):
        raise AssertionError("defection did not change visible unit force")
    _assert_cost_increased("defection", fx.actor, before_cost)
    if (
        int(record.get("readiness_after", -1)) != 0
        or int(dict(record.get("action_end_0805c194", {})).get("apply_addr", 0)) != 0x0805C194
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"defection action-end mismatch: {record}")


def audit_defection_promise_broken() -> None:
    fx = _new_fixture()
    _shape_defection_target(fx)
    before_cost = _cost(fx.actor)
    _set_defection_runtime_b(
        fx,
        fx.target,
        word08=0x0170,
        mole_owner=int(getattr(fx.actor, "force_id", -1)),
    )
    force_before = int(getattr(fx.target, "force_id", -1))
    city_before = int(getattr(fx.target, "city_id", -1))
    unit_force_before = int(getattr(fx.target_unit, "force_id", -1))
    runtime_a_before = bytes(getattr(fx.target, "gba_runtime_a_raw_record", b"") or b"")
    record = gba_battle_defection_shell(
        fx.state,
        int(fx.actor.id),
        target_unit_officer_id=int(fx.target.id),
        target_member_id=int(fx.target.id),
    )
    _assert_record_ok("defection promise broken", record)
    if bool(record.get("success", False)):
        raise AssertionError(f"defection broken-promise path succeeded unexpectedly: {record}")
    if (
        int(getattr(fx.target, "force_id", -1)) != force_before
        or int(getattr(fx.target, "city_id", -1)) != city_before
        or int(getattr(fx.target_unit, "force_id", -1)) != unit_force_before
        or bytes(getattr(fx.target, "gba_runtime_a_raw_record", b"") or b"") != runtime_a_before
    ):
        raise AssertionError("0x08031D1A changed strategic allegiance/city or runtime-A")
    target_raw = bytes(fx.target.gba_runtime_b_raw_record)
    target_start = (int(fx.target.id) - 1) * 0x1C
    target_table = bytes(fx.state.gba_officer_runtime_b_table_raw)[target_start:target_start + 0x1C]
    apply = dict(record.get("apply", {}) or {})
    if (
        int(target_raw[0x01]) != 0xFF
        or int.from_bytes(target_raw[0x08:0x0A], "little") != 0
        or target_raw != target_table
        or int(getattr(fx.target, "gba_mole_owner_force_id", 0)) != -1
        or int(getattr(fx.target, "runtime_flags", -1)) != 0
        or int(apply.get("branch_addr", 0)) != 0x08031D1A
        or int(apply.get("runtime_b_word08_after_08007d24", -1)) != 0
        or not bool(apply.get("runtime_a_unchanged", False))
    ):
        raise AssertionError(f"0x08031D1A runtime-B clear mismatch: {record}")
    _assert_cost_increased("defection promise broken", fx.actor, before_cost)
    if (
        int(record.get("readiness_after", -1)) != 0
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"defection broken-promise action-end mismatch: {record}")


def audit_auto_targeted_defection_promise_broken_08031ca8() -> None:
    fx = _new_fixture()
    _shape_defection_target(fx)
    _set_defection_runtime_b(
        fx,
        fx.target,
        word08=0x0170,
        mole_owner=int(getattr(fx.actor, "force_id", -1)),
    )
    force_before = int(getattr(fx.target, "force_id", -1))
    city_before = int(getattr(fx.target, "city_id", -1))
    unit_force_before = int(getattr(fx.target_unit, "force_id", -1))
    resolved = battle_loop_module._battle_ai_resolve_targeted_defection_08031ca8(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0,
        {
            "target_member_id": int(fx.target.id),
            "target_unit_officer_id": int(fx.target.id),
            "picker_name": "0x08024C40_broken",
        },
    )
    if (
        bool(resolved.get("success", True))
        or str(resolved.get("result_branch", "")) != "promise_broken_0x08008F4C"
        or int(getattr(fx.target, "force_id", -1)) != force_before
        or int(getattr(fx.target, "city_id", -1)) != city_before
        or int(getattr(fx.target_unit, "force_id", -1)) != unit_force_before
    ):
        raise AssertionError(f"0x08031CA8 auto broken-promise allegiance mismatch: {resolved}")
    human_gate = battle_contact_module._local_target_human_gate_0805c5dc(
        fx.state,
        fx.target,
    )
    if int(human_gate.get("force_id", -1)) != force_before:
        raise AssertionError(f"0x08031CA8 left an invalid later actor owner: {human_gate}")


def audit_false_report() -> None:
    fx = _new_fixture()
    for obj in (fx.target, fx.target_unit):
        obj.battle_entry_battle_class = 1
        obj.battle_class = 1
        obj.entry_battle_class = 1
    before_cost = _cost(fx.actor)
    record = gba_battle_false_report_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("false report", record)
    _assert_cost_increased("false report", fx.actor, before_cost)


def audit_friendly_fire() -> None:
    fx = _new_fixture(defender_count=2)
    _place_unit(fx.state, fx.defenders[1][0], fx.defenders[1][1], 7, 5, troops=700, unit_type=1)
    for defender, unit in fx.defenders:
        defender.intelligence = 0
        defender.battle_runtime_b14 = 0
        defender.battle_runtime_b15 = 0
        unit.morale = 0
        unit.training = 0
    before_cost = _cost(fx.actor)
    before_targets = sum(_troops(unit) for _officer, unit in fx.defenders)
    rng.set_seed32(5)
    record = gba_battle_friendly_fire_shell(
        fx.state,
        int(fx.actor.id),
        target_id=int(fx.defenders[1][0].id),
    )
    _assert_record_ok("friendly fire", record)
    _assert_cost_increased("friendly fire", fx.actor, before_cost)
    after_targets = sum(_troops(unit) for _officer, unit in fx.defenders)
    if bool(record.get("success", False)) and after_targets >= before_targets:
        raise AssertionError("friendly fire succeeded without damaging enemy troops")


def audit_friendly_fire_propagated_list() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=3)
    center_x, center_y = 10, 5
    for direction in range(1, 7):
        projected = gba_battle_project_neighbor(_low_layer(fx.battle), center_x, center_y, direction, mode=1)
        if not projected.get("ok"):
            raise AssertionError(f"propagated-list fixture direction {direction} is invalid: {projected}")
        _set_low_tag(fx.battle, int(projected["x"]), int(projected["y"]), 1)
    _set_low_tag(fx.battle, center_x, center_y, 1)

    cells = {
        direction: gba_battle_project_neighbor(_low_layer(fx.battle), center_x, center_y, direction, mode=0)
        for direction in range(1, 7)
    }
    for direction, projected in cells.items():
        if not projected.get("ok"):
            raise AssertionError(f"propagated-list ordinary projection {direction} failed: {projected}")

    target_off, target_unit = fx.defenders[0]
    victim_a_off, victim_a_unit = fx.defenders[1]
    victim_b_off, victim_b_unit = fx.defenders[2]
    enemy_off, enemy_unit = fx.attackers[1]
    _place_unit(fx.state, target_off, target_unit, center_x, center_y, troops=700, unit_type=1)
    _place_unit(fx.state, victim_a_off, victim_a_unit, int(cells[1]["x"]), int(cells[1]["y"]), troops=700, unit_type=1)
    _place_unit(fx.state, victim_b_off, victim_b_unit, int(cells[4]["x"]), int(cells[4]["y"]), troops=0, unit_type=1)
    _place_unit(fx.state, enemy_off, enemy_unit, int(cells[2]["x"]), int(cells[2]["y"]), troops=700, unit_type=1)

    rng.set_seed32(1)
    expected_order = gba_battle_route_direction_order(rng)
    expected_ids_by_direction = {
        1: int(victim_a_off.id),
        4: int(victim_b_off.id),
    }
    expected_ids = tuple(
        expected_ids_by_direction[direction]
        for direction in expected_order
        if direction in expected_ids_by_direction
    )
    if expected_ids != (int(victim_b_off.id), int(victim_a_off.id)):
        raise AssertionError(f"propagated-list audit seed does not invert victim order: {expected_order}")

    rng.set_seed32(1)
    victims = gba_battle_friendly_fire_victim_list(fx.state, int(target_off.id))
    actual_ids = tuple(int(victim["officer_id"]) for victim in victims)
    if actual_ids != expected_ids:
        raise AssertionError(f"propagated-list victim order mismatch: expected {expected_ids}, got {actual_ids}")
    if int(enemy_off.id) in actual_ids:
        raise AssertionError("propagated-list included opposite-side adjacent unit")
    zero_troop_victim = next((victim for victim in victims if int(victim["officer_id"]) == int(victim_b_off.id)), None)
    if zero_troop_victim is None or int(zero_troop_victim.get("runtime_b12_troops", -1)) != 0:
        raise AssertionError(f"propagated-list did not mirror occupant-only zero-troop inclusion: {victims}")


def audit_confusion() -> None:
    fx = _new_fixture()
    _set_auto_trick_intelligence(fx.target, 0)
    before_cost = _cost(fx.actor)
    record = gba_battle_confusion_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("confusion", record)
    _assert_cost_increased("confusion", fx.actor, before_cost)


def audit_confusion_auto_picker_callback() -> None:
    fx = _new_fixture(defender_count=2)
    low_off, _low_unit = fx.defenders[0]
    high_off, _high_unit = fx.defenders[1]
    _set_auto_trick_intelligence(low_off, 0)
    low_off.battle_runtime_b14 = 0
    low_off.battle_runtime_b15 = 0
    _set_auto_trick_intelligence(high_off, 100)
    high_off.battle_runtime_b14 = 250
    high_off.battle_runtime_b15 = 250

    listing = gba_battle_confusion_targets(fx.state, int(fx.actor.id))
    candidates = tuple(dict(v) for v in tuple(listing.get("candidates", ()) or ()))
    scores = {int(c["officer_id"]): int(c.get("auto_target_score", 0) or 0) for c in candidates}
    chances = {int(c["officer_id"]): int(c.get("chance", 0) or 0) for c in candidates}
    if scores.get(int(low_off.id), 0) <= scores.get(int(high_off.id), 0):
        raise AssertionError(f"confusion auto score did not prefer low-int target: {scores}")
    if chances.get(int(high_off.id), 0) <= chances.get(int(low_off.id), 0):
        raise AssertionError(f"confusion fixture no longer proves chance/auto-score divergence: {chances}")

    record = gba_battle_confusion_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("confusion auto picker", record)
    if int(record.get("target_officer_id", -1)) != int(low_off.id):
        raise AssertionError(f"confusion auto picker ignored 0x080245E0 score: {record}")
    if str(record.get("selected_by", "")) != "auto_080250c4_argmax":
        raise AssertionError(f"confusion selected_by did not expose native picker: {record}")


def audit_chain() -> None:
    fx = _new_fixture()
    _set_auto_trick_intelligence(fx.target, 0)
    before_cost = _cost(fx.actor)
    record = gba_battle_chain_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("chain", record)
    _assert_cost_increased("chain", fx.actor, before_cost)


def audit_chain_auto_picker_callback() -> None:
    fx = _new_fixture(defender_count=2)
    low_off, _low_unit = fx.defenders[0]
    high_off, _high_unit = fx.defenders[1]
    _set_auto_trick_intelligence(low_off, 0)
    low_off.battle_runtime_b14 = 0
    low_off.battle_runtime_b15 = 0
    _set_auto_trick_intelligence(high_off, 100)
    high_off.battle_runtime_b14 = 250
    high_off.battle_runtime_b15 = 250

    listing = gba_battle_chain_targets(fx.state, int(fx.actor.id))
    candidates = tuple(dict(v) for v in tuple(listing.get("candidates", ()) or ()))
    scores = {int(c["officer_id"]): int(c.get("auto_target_score", 0) or 0) for c in candidates}
    chances = {int(c["officer_id"]): int(c.get("chance", 0) or 0) for c in candidates}
    if scores.get(int(low_off.id), 0) <= scores.get(int(high_off.id), 0):
        raise AssertionError(f"chain auto score did not prefer low-int target: {scores}")
    if chances.get(int(high_off.id), 0) <= chances.get(int(low_off.id), 0):
        raise AssertionError(f"chain fixture no longer proves chance/auto-score divergence: {chances}")

    record = gba_battle_chain_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("chain auto picker", record)
    if int(record.get("target_officer_id", -1)) != int(low_off.id):
        raise AssertionError(f"chain auto picker ignored 0x08024640 score: {record}")
    if str(record.get("selected_by", "")) != "auto_08025160_argmax":
        raise AssertionError(f"chain selected_by did not expose native picker: {record}")


def audit_fire_clear() -> None:
    fx = _new_fixture()
    fx.battle.fire_cells = ((int(fx.actor_unit.x), int(fx.actor_unit.y)),)
    before_fire = set(tuple(cell) for cell in fx.battle.fire_cells)
    record = gba_battle_fire_clear_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("fire clear", record)
    after_fire = set(tuple(cell) for cell in getattr(fx.battle, "fire_cells", ()))
    if before_fire == after_fire:
        raise AssertionError("fire clear did not clear the actor cell")
    if (
        int(record.get("readiness_after", -1)) != 0
        or int(dict(record.get("action_end_0805c194", {})).get("apply_addr", 0)) != 0x0805C194
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"fire clear action-end mismatch: {record}")


def audit_root_precheck_self_preservation_escape() -> None:
    fx = _new_fixture()
    _place_unit(
        fx.state,
        fx.target,
        fx.target_unit,
        int(fx.target_unit.x),
        int(fx.target_unit.y),
        troops=100,
        unit_type=1,
    )
    before_x, before_y = int(fx.target_unit.x), int(fx.target_unit.y)
    threat_x, threat_y = int(fx.actor_unit.x), int(fx.actor_unit.y)
    before_dist = int(gba_battle_hex_distance(before_x, before_y, threat_x, threat_y))
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    escape_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(fx.target.id)
        and str(action.get("action", "")) == "move"
        and isinstance(action.get("detail"), dict)
        and str(dict(action["detail"]).get("battle_ai_action", "")) == "move_to_escape"
    ]
    if not escape_actions:
        raise AssertionError(f"root precheck self-preservation did not record move_to_escape\n{record}\n{output}")
    action = escape_actions[0]
    detail = dict(action["detail"])
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR:
        raise AssertionError(f"self-preservation did not use 0x08022B60 precheck\n{detail}")
    if int(detail.get("gba_strategy_picker_addr", 0) or 0) != GBA_BATTLE_AUTO_NEARBY_PRESSURE_PICKER_ADDR:
        raise AssertionError(f"self-preservation did not record 0x08024ACC pressure picker\n{detail}")
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_AUTO_MOVE_TO_ESCAPE_ADDR:
        raise AssertionError(f"self-preservation did not record 0x08025F30 move-to-escape\n{detail}")
    after_x, after_y = int(action.get("to_x", -1)), int(action.get("to_y", -1))
    after_dist = int(gba_battle_hex_distance(after_x, after_y, threat_x, threat_y))
    if after_dist <= before_dist:
        raise AssertionError(f"move_to_escape did not increase distance from pressure target\n{detail}")


def audit_root_precheck_self_preservation_run_away() -> None:
    fx = _new_fixture()
    _place_unit(
        fx.state,
        fx.target,
        fx.target_unit,
        int(fx.target_unit.x),
        int(fx.target_unit.y),
        troops=100,
        unit_type=1,
    )
    threat_x, threat_y = int(fx.actor_unit.x), int(fx.actor_unit.y)
    before_x, before_y = int(fx.target_unit.x), int(fx.target_unit.y)
    before_dist = int(gba_battle_hex_distance(before_x, before_y, threat_x, threat_y))
    blocked = 0
    for x, y in _neighbor_cells(fx.battle, before_x, before_y):
        if int(gba_battle_hex_distance(x, y, threat_x, threat_y)) > before_dist:
            _set_low_tag(fx.battle, x, y, 0)
            blocked += 1
    if blocked <= 0:
        raise AssertionError("fixture did not find any escape cells to block")
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    run_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(fx.target.id)
        and str(action.get("action", "")) == "run_away"
        and isinstance(action.get("detail"), dict)
    ]
    if not run_actions:
        raise AssertionError(f"root precheck self-preservation did not record run_away\n{record}\n{output}")
    detail = dict(run_actions[0]["detail"])
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_AUTO_SELF_PRESERVATION_PRECHECK_ADDR:
        raise AssertionError(f"run_away did not use 0x08022B60 precheck\n{detail}")
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_AUTO_RUN_AWAY_ADDR:
        raise AssertionError(f"run_away did not record 0x0802646C wrapper\n{detail}")
    if not bool(getattr(fx.target_unit, "battle_runtime_run_away_retreat", False)):
        raise AssertionError(f"run_away did not mark battle unit as retreated\n{detail}")
    if int(getattr(fx.target_unit, "soldiers", 0)) != 100:
        raise AssertionError(f"run_away did not preserve troops\n{detail}")
    if int(record.get("defender_troops_after", -1)) != 0:
        raise AssertionError(f"run_away unit still counted as active defender troops\n{record}")


def audit_root_precheck_fire_clear() -> None:
    fx = _new_fixture()
    fx.target.leadership = 100
    fx.target.intelligence = 100
    fx.target.battle_runtime_b14 = 100
    fx.target.battle_runtime_b15 = 100
    fx.target_unit.morale = 100
    fx.target_unit.training = 100
    fire_x, fire_y = int(fx.target_unit.x), int(fx.target_unit.y)
    fx.battle.fire_cells = ((fire_x, fire_y),)
    fire_bitmap = bytearray((GBA_BATTLE_CELL_COUNT + 7) // 8)
    fire_index = gba_battle_cell_index(fire_x, fire_y)
    fire_bitmap[fire_index // 8] |= 1 << (fire_index % 8)
    fx.battle.fire_bitmap = bytearray(fire_bitmap)
    fx.battle.battle_cell_bitmap = bytearray(fire_bitmap)
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    fire_clear_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(fx.target.id)
        and str(action.get("action", "")) == "fire_clear"
        and isinstance(action.get("detail"), dict)
    ]
    if not fire_clear_actions:
        raise AssertionError(f"root precheck fire clear did not record fire_clear\n{record}\n{output}")
    detail = dict(fire_clear_actions[0]["detail"])
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR:
        raise AssertionError(f"fire clear did not use 0x08022E78 precheck\n{detail}")
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_FIRE_CLEAR_WRAPPER_ADDR:
        raise AssertionError(f"fire clear did not record 0x080311A4 wrapper\n{detail}")
    after_fire = set(tuple(cell) for cell in getattr(fx.battle, "fire_cells", ()))
    if (int(fx.target_unit.x), int(fx.target_unit.y)) in after_fire:
        raise AssertionError(f"root precheck fire clear left defender cell burning\n{detail}")


def audit_root_precheck_relocation_selector() -> None:
    fx = _new_fixture()
    tx, ty = int(fx.target_unit.x), int(fx.target_unit.y)
    for x, y in _neighbor_cells(fx.battle, tx, ty):
        _set_low_tag(fx.battle, x, y, 1)
    _set_low_tag(fx.battle, tx, ty, 1)
    fx.battle.fire_cells = ()
    fx.battle.fire_bitmap = bytearray((20 * 11 + 7) // 8)
    bitmap = bytearray((20 * 11 + 7) // 8)
    idx = gba_battle_cell_index(tx, ty)
    bitmap[idx // 8] |= 1 << (idx % 8)
    fx.battle.battle_cell_bitmap = bitmap
    fx.battle.direction_priority_atlas = (
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
    )
    battle_work = bytearray(bytes(fx.battle.gba_current_battle_work_raw))
    battle_work[3] = 0
    battle_work[4] = 0
    fx.battle.gba_current_battle_work_raw = bytes(battle_work)
    fx.battle.wind_state = 0
    fx.battle.wind_direction = 0
    before_xy = (tx, ty)
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    relocation_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(fx.target.id)
        and str(action.get("action", "")) == "move"
        and isinstance(action.get("detail"), dict)
        and str(dict(action["detail"]).get("battle_ai_action", "")) == "relocation_080260cc"
    ]
    if not relocation_actions:
        raise AssertionError(f"root precheck relocation did not record move\n{record}\n{output}")
    detail = dict(relocation_actions[0]["detail"])
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR:
        raise AssertionError(f"relocation did not use 0x08022E78 precheck\n{detail}")
    if int(detail.get("gba_strategy_picker_addr", 0) or 0) != GBA_BATTLE_AUTO_RELOCATION_SELECTOR_ADDR:
        raise AssertionError(f"relocation did not record 0x080260CC selector\n{detail}")
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_AUTO_MOVE_EXECUTOR_ADDR:
        raise AssertionError(f"relocation did not record 0x08030F44 executor\n{detail}")
    after_xy = (int(relocation_actions[0].get("to_x", -1)), int(relocation_actions[0].get("to_y", -1)))
    if after_xy == before_xy:
        raise AssertionError(f"relocation did not move the unit\n{detail}")


def audit_root_precheck_current_cell_run_away_tail() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1, troops_100=60, source_soldiers_100=120)
    attackers = sorted(fx.attackers, key=lambda row: int(getattr(row[0], "id", 0)))
    primary, primary_unit = attackers[0]
    actor, actor_unit = attackers[1]
    _place_unit(fx.state, primary, primary_unit, -1, -1, troops=5000, unit_type=0)
    _place_unit(fx.state, actor, actor_unit, int(actor_unit.x), int(actor_unit.y), troops=5000, unit_type=1)
    current_city = fx.state.get_city(int(getattr(fx.battle, "current_battle_city_id", -1)))
    neighbors = [int(cid) for cid in list(getattr(current_city, "connected_cities", []) or []) if fx.state.get_city(int(cid)) is not None]
    if not neighbors:
        raise AssertionError("fixture current battle city has no retreat candidate cities")
    _set_city_owner_runtime_080a8960(fx.state, neighbors[0], -1)
    ax, ay = int(actor_unit.x), int(actor_unit.y)
    fx.battle.fire_cells = ()
    fx.battle.fire_bitmap = bytearray((20 * 11 + 7) // 8)
    bitmap = bytearray((20 * 11 + 7) // 8)
    for x, y in [(ax, ay)] + _neighbor_cells(fx.battle, ax, ay):
        idx = gba_battle_cell_index(x, y)
        bitmap[idx // 8] |= 1 << (idx % 8)
        _set_low_tag(fx.battle, x, y, 1)
    fx.battle.battle_cell_bitmap = bitmap
    fx.battle.direction_priority_atlas = (
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
    )
    battle_work = bytearray(bytes(fx.battle.gba_current_battle_work_raw))
    battle_work[2] = 0
    fx.battle.gba_current_battle_work_raw = bytes(battle_work)
    fx.battle.current_mode_byte = 0
    fx.battle.terrain_mode_flag = 0
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.defender_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    run_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(actor.id)
        and str(action.get("action", "")) == "run_away"
        and isinstance(action.get("detail"), dict)
    ]
    if not run_actions:
        raise AssertionError(f"current-cell run_away tail did not record run_away\n{record}\n{output}")
    detail = dict(run_actions[0]["detail"])
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_AUTO_CURRENT_CELL_EFFECT_ESCAPE_PRECHECK_ADDR:
        raise AssertionError(f"current-cell run_away did not use 0x08022E78 precheck\n{detail}")
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_AUTO_RUN_AWAY_ADDR:
        raise AssertionError(f"current-cell run_away did not record 0x0802646C wrapper\n{detail}")
    if GBA_BATTLE_RUN_AWAY_UNIT_RETREAT_TAIL_ADDR not in tuple(int(v) for v in tuple(detail.get("run_away_tail_addrs", ()) or ())):
        raise AssertionError(f"current-cell run_away did not use 0x0805815C shared unit retreat tail\n{detail}")
    decision = dict(detail.get("run_away_decision_0802646c", {}) or {})
    predicate = dict(decision.get("retreat_destination_predicate_0805caa8", {}) or {})
    if int(predicate.get("predicate_addr", 0) or 0) != GBA_BATTLE_RETREAT_DESTINATION_PREDICATE_ADDR or not bool(predicate.get("value", False)):
        raise AssertionError(f"current-cell run_away did not record true 0x0805CAA8 predicate\n{detail}")
    if str(decision.get("branch", "")) != "shared_unit_retreat_0805815c":
        raise AssertionError(f"current-cell run_away took unexpected branch\n{detail}")
    retreat_apply = dict(detail.get("retreat_city_apply", {}) or {})
    if not bool(retreat_apply.get("applied", False)):
        raise AssertionError(f"current-cell run_away did not apply retreat city\n{detail}")
    selector = dict(retreat_apply.get("selector_08057aa8", {}) or {})
    if int(selector.get("selector_addr", 0) or 0) != GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR:
        raise AssertionError(f"current-cell run_away did not record 0x08057AA8 selector\n{detail}")
    apply = dict(retreat_apply.get("city_apply_0805746c", {}) or {})
    if int(apply.get("apply_addr", 0) or 0) != GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR:
        raise AssertionError(f"current-cell run_away did not record 0x0805746C city apply\n{detail}")
    selected_city_id = int(selector.get("selected_city_id", -1))
    if selected_city_id < 0 or selected_city_id == 0xFF:
        raise AssertionError(f"current-cell run_away selected invalid retreat city\n{detail}")
    if int(getattr(actor, "city_id", -1)) != selected_city_id:
        raise AssertionError(f"current-cell run_away did not move actor to selected retreat city\n{detail}")
    if not bool(getattr(actor_unit, "battle_runtime_run_away_retreat", False)):
        raise AssertionError(f"current-cell run_away did not mark unit as retreated\n{detail}")


def audit_root_precheck_primary_dispatch_shared_retreat_tail() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1, troops_100=60, source_soldiers_100=60)
    attackers = sorted(fx.attackers, key=lambda row: int(getattr(row[0], "id", 0)))
    actor, actor_unit = attackers[0]
    support, support_unit = attackers[1]
    support_unit.entry_battle_class = 1
    support.battle_entry_battle_class = 1
    support_unit.linked_root_officer_id = int(getattr(support, "id", -1))
    support.linked_root_officer_id = int(getattr(support, "id", -1))
    actor.battle_runtime_mode_next_officer_id = -1
    actor_unit.mode_next_officer_id = -1
    support.battle_runtime_mode_next_officer_id = -1
    support_unit.mode_next_officer_id = -1
    current_city = fx.state.get_city(int(getattr(fx.battle, "current_battle_city_id", -1)))
    neighbors = [int(cid) for cid in list(getattr(current_city, "connected_cities", []) or []) if fx.state.get_city(int(cid)) is not None]
    if not neighbors:
        raise AssertionError("fixture current battle city has no retreat candidate cities")
    _set_city_owner_runtime_080a8960(fx.state, neighbors[0], -1)
    ax, ay = int(actor_unit.x), int(actor_unit.y)
    fx.battle.fire_cells = ()
    fx.battle.fire_bitmap = bytearray((20 * 11 + 7) // 8)
    bitmap = bytearray((20 * 11 + 7) // 8)
    for x, y in [(ax, ay)] + _neighbor_cells(fx.battle, ax, ay):
        idx = gba_battle_cell_index(x, y)
        bitmap[idx // 8] |= 1 << (idx % 8)
        _set_low_tag(fx.battle, x, y, 1)
    fx.battle.battle_cell_bitmap = bitmap
    fx.battle.direction_priority_atlas = (
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
        (2, 3, 4, 5, 6, 1),
    )
    battle_work = bytearray(bytes(fx.battle.gba_current_battle_work_raw))
    battle_work[2] = 0
    fx.battle.gba_current_battle_work_raw = bytes(battle_work)
    fx.battle.current_mode_byte = 0
    fx.battle.terrain_mode_flag = 0
    old_city_id = int(getattr(actor, "city_id", -1))
    support_old_city_id = int(getattr(support, "city_id", -1))
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.defender_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    run_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(actor.id)
        and str(action.get("action", "")) == "run_away"
        and isinstance(action.get("detail"), dict)
    ]
    if not run_actions:
        raise AssertionError(f"primary dispatch run_away did not record run_away\n{record}\n{output}")
    detail = dict(run_actions[0]["detail"])
    decision = dict(detail.get("run_away_decision_0802646c", {}) or {})
    if str(decision.get("branch", "")) != "shared_primary_retreat_dispatch_08058e88":
        raise AssertionError(f"primary dispatch did not choose 0x08058E88 branch\n{detail}")
    retreat_apply = dict(detail.get("retreat_city_apply", {}) or {})
    shared_apply = dict(retreat_apply.get("shared_retreat_result_apply_08058bac", {}) or {})
    if int(shared_apply.get("shared_retreat_result_apply_addr", 0) or 0) != GBA_BATTLE_SHARED_RETREAT_RESULT_APPLY_ADDR:
        raise AssertionError(f"primary dispatch did not record 0x08058BAC follow-up\n{detail}")
    if not bool(retreat_apply.get("applied", False)):
        raise AssertionError(f"primary dispatch mode=0 did not apply 0x08058BAC\n{detail}")
    selector = dict(shared_apply.get("current_officer_selector_08057aa8", {}) or {})
    if int(selector.get("selector_addr", 0) or 0) != GBA_BATTLE_RETREAT_CITY_APPLY_SELECTOR_ADDR:
        raise AssertionError(f"primary dispatch 0x08058BAC did not record 0x08057AA8 selector\n{detail}")
    apply = dict(shared_apply.get("current_officer_apply_0805746c", {}) or {})
    if int(apply.get("apply_addr", 0) or 0) != GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR:
        raise AssertionError(f"primary dispatch 0x08058BAC did not record 0x0805746C city apply\n{detail}")
    selected_city_id = int(selector.get("selected_city_id", -1))
    if selected_city_id < 0 or selected_city_id == 0xFF:
        raise AssertionError(f"primary dispatch 0x08058BAC selected invalid retreat city\n{detail}")
    if int(getattr(actor, "city_id", -1)) != selected_city_id or int(getattr(actor, "city_id", -1)) == old_city_id:
        raise AssertionError(f"primary dispatch mode=0 did not move actor to selected 0x08058BAC city\n{detail}")
    followup = dict(shared_apply.get("same_side_non_primary_retreat_followup_08057f54", {}) or {})
    if int(followup.get("followup_addr", 0) or 0) != GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR:
        raise AssertionError(f"primary dispatch did not record 0x08057F54 follow-up\n{detail}")
    if not bool(followup.get("applied", False)):
        raise AssertionError(f"primary dispatch 0x08057F54 follow-up did not move support ring\n{detail}")
    if int(getattr(support, "city_id", -1)) == support_old_city_id:
        raise AssertionError(f"primary dispatch 0x08057F54 did not move non-primary support officer\n{detail}")


def audit_root_precheck_targeted_defection() -> None:
    fx = _new_fixture()
    for force_id in (int(getattr(fx.actor, "force_id", -1)), int(getattr(fx.target, "force_id", -1))):
        force = fx.state.get_force(force_id)
        if force is not None:
            force.ruler_id = -1
    fx.actor.loyalty = 0
    fx.actor.loyalty_base = 0
    _set_defection_runtime_b(
        fx,
        fx.actor,
        word08=int(getattr(fx.actor, "runtime_flags", 0)) | 0x0008,
        mole_owner=int(getattr(fx.target, "force_id", -1)),
    )
    fx.actor.battle_defection_promised = True
    before_force = int(getattr(fx.actor, "force_id", -1))
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    defection_actions = [
        action for action in actions
        if int(action.get("actor_id", -1)) == int(fx.target.id)
        and str(action.get("action", "")) == "defection"
        and isinstance(action.get("detail"), dict)
    ]
    if not defection_actions:
        raise AssertionError(f"root precheck targeted defection did not record defection\n{record}\n{output}")
    detail = dict(defection_actions[0]["detail"])
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_AUTO_TARGETED_DEFECTION_PRECHECK_ADDR:
        raise AssertionError(f"targeted defection did not use 0x08022EE4 precheck\n{detail}")
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_DEFECTION_RESOLVE_ADDR:
        raise AssertionError(f"targeted defection did not record 0x08031CA8 resolver\n{detail}")
    if not bool(detail.get("native_targeted_defection_picker_order_modeled", False)):
        raise AssertionError(f"targeted defection did not mark picker ordering modeled\n{detail}")
    selection = dict(detail.get("targeted_picker_selection", {}) or {})
    if int(selection.get("picker_addr", 0) or 0) != GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_ADDR:
        raise AssertionError(f"targeted defection did not choose first 0x08024B18 picker\n{detail}")
    if int(selection.get("callback_addr", 0) or 0) != GBA_BATTLE_AUTO_TARGETED_DEFECTION_PICKER_A_CALLBACK_ADDR:
        raise AssertionError(f"targeted defection did not record first picker callback\n{detail}")
    if int(getattr(fx.actor, "force_id", -1)) == before_force:
        raise AssertionError(f"targeted defection did not change promised target force\n{detail}")


def audit_strategy_scratch_refresh() -> None:
    fx = _new_fixture()
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    scratch = dict(getattr(fx.battle, "last_ai_strategy_scratch", {}) or {})
    if int(scratch.get("refresh_addr", 0) or 0) != GBA_BATTLE_STRATEGY_SCRATCH_REFRESH_ADDR:
        raise AssertionError(f"strategy scratch refresh did not record 0x08023050\n{scratch}\n{output}")
    field_addrs = dict(scratch.get("scratch_field_addrs", {}) or {})
    if int(field_addrs.get("efb0", 0) or 0) != GBA_BATTLE_STRATEGY_SCRATCH_EFB0_ADDR:
        raise AssertionError(f"strategy scratch did not record EFB0 field address\n{scratch}")
    if int(scratch.get("actor_side", -1)) != 1:
        raise AssertionError(f"strategy scratch side did not match enemy phase actor\n{scratch}")
    for key in (
        "efb0",
        "efb2_same_side_mode_count_08040834",
        "efb4_opposite_side_mode_count_08040834",
        "efb6_current_pressure_08023ab8",
        "efb7_opposite_pressure_08023ab8",
        "efb8_selected_strength_plus1_0805acf8",
        "efba_selected_share",
        "efc4_weaker_side_selector",
        "efc2_special_gate_forced_selector",
    ):
        if key not in scratch:
            raise AssertionError(f"strategy scratch missing {key}\n{scratch}")
    if not bool(scratch.get("native_mode_ring_byte_materialized", False)):
        raise AssertionError(f"strategy scratch did not use runtime-B mode ring materialization\n{scratch}")
    if str(scratch.get("mode_ring_source", "")) != "runtime_b_mode_next_0805a890":
        raise AssertionError(f"strategy scratch did not report runtime-B mode ring source\n{scratch}")
    traces = tuple(scratch.get("same_side_mode_ring_trace_08040834", ()) or ()) + tuple(scratch.get("opposite_side_mode_ring_trace_08040834", ()) or ())
    if not traces:
        raise AssertionError(f"strategy scratch did not record 0x08040834 mode ring traces\n{scratch}")
    if not all(int(dict(trace).get("collector_addr", 0) or 0) == GBA_BATTLE_MODE_RING_COLLECTOR_ADDR for trace in traces if isinstance(trace, dict)):
        raise AssertionError(f"strategy scratch mode ring trace missing 0x08040834 collector\n{scratch}")
    history = list(getattr(fx.battle, "ai_strategy_scratch_history", []) or [])
    if not history:
        raise AssertionError(f"strategy scratch history was not recorded\n{scratch}")


def audit_enemy_trick_prefilter_08024f50() -> None:
    fx = _new_fixture()
    fx.actor.profile_hidden_trait_slot0 = 7
    fx.actor.hidden_trait_slot0 = 7
    fx.actor.profile_hidden_trait_slot1 = 0
    fx.actor.hidden_trait_slot1 = 0

    fx.battle.last_ai_strategy_scratch = {"efb0": 0x77}
    blocked = battle_loop_module._battle_ai_auto_enemy_trick_prefilter_08024f50(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0x78,
    )
    if bool(blocked.get("passed", False)) or str(blocked.get("reason", "")) != "efb0_below_ratio_limit":
        raise AssertionError(f"0x08024F50 did not block below ratio limit: {blocked}")

    fx.battle.last_ai_strategy_scratch = {"efb0": 0x78}
    rng.set_seed32(0x24F50)
    passed = battle_loop_module._battle_ai_auto_enemy_trick_prefilter_08024f50(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0x78,
    )
    if not bool(passed.get("passed", False)):
        raise AssertionError(f"0x08024F50 did not pass at ratio limit with zero chance gate: {passed}")
    if int(passed.get("prefilter_addr", 0) or 0) != battle_loop_module.GBA_BATTLE_AUTO_ENEMY_TRICK_PREFILTER_ADDR:
        raise AssertionError(f"0x08024F50 audit did not expose native addr: {passed}")
    _assert_no_true_pending("enemy_trick_prefilter_08024f50", blocked)
    _assert_no_true_pending("enemy_trick_prefilter_08024f50", passed)


def audit_battle_ai_current_mode_no_side_fallback() -> None:
    fx = _new_fixture()
    fx.battle.current_mode_byte = -1
    fx.battle.gba_current_battle_work_raw = b""
    side = _battle_ai_current_side_from_mode_0200f450_2(fx.battle, 0)
    if int(side) != -1:
        raise AssertionError(f"unmaterialized current mode should not fall back to actor side: {side}")
    strong = _battle_ai_strong_target_picker_08024a5c(fx.state, fx.battle, fx.actor, fx.actor_unit, 0)
    if int(strong.get("selected_officer_id", -1)) != 0xFFFF:
        raise AssertionError(f"strong target picker selected a target without current mode\n{strong}")
    if str(strong.get("reason", "")) != "current_mode_byte_unmaterialized":
        raise AssertionError(f"strong target picker did not expose missing current mode\n{strong}")

    fx.battle.current_mode_byte = 3
    side = _battle_ai_current_side_from_mode_0200f450_2(fx.battle, 0)
    if int(side) != 1:
        raise AssertionError(f"materialized current mode 3 should decode to side 1: {side}")


def audit_battle_ai_ladder_side_mapping_0802231c() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=2)
    top_name, top_addr = _battle_ai_ladder_for_actor(0, fx.actor)
    if top_name != "DEF_TOP_LAST_WAIT_CHANCE" or int(top_addr) != GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR:
        raise AssertionError(f"side 0 top ladder did not map to DEF_TOP 0x0802231C: {(top_name, top_addr)}")
    off_name, off_addr = _battle_ai_ladder_for_actor(1, fx.target)
    if off_name != "OFF_TOP_LAST_WAIT_CHANCE" or int(off_addr) != GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR:
        raise AssertionError(f"side 1 top ladder did not map to OFF_TOP 0x080227EC: {(off_name, off_addr)}")

    support, _support_unit = fx.attackers[1]
    support.linked_root_officer_id = int(getattr(fx.actor, "id", -1))
    zako_name, zako_addr = _battle_ai_ladder_for_actor(0, support)
    if zako_name != "DEF_ZAKO_LAST_WAIT_CHANCE" or int(zako_addr) != GBA_BATTLE_DEF_ZAKO_LAST_WAIT_CHANCE_ADDR:
        raise AssertionError(f"side 0 non-top ladder did not map to DEF_ZAKO 0x08022570: {(zako_name, zako_addr)}")

    defender_support, _defender_support_unit = fx.defenders[1]
    defender_support.linked_root_officer_id = int(getattr(fx.target, "id", -1))
    off_zako_name, off_zako_addr = _battle_ai_ladder_for_actor(1, defender_support)
    if off_zako_name != "OFF_ZAKO_LAST_WAIT_CHANCE" or int(off_zako_addr) != GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR:
        raise AssertionError(f"side 1 non-top ladder did not map to OFF_ZAKO 0x080228F8: {(off_zako_name, off_zako_addr)}")


def audit_battle_ai_appear_bushou_080277e4() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    if source_city is None:
        raise AssertionError("appear_bushou fixture source city missing")
    source_city.draft_pool = max(int(getattr(source_city, "draft_pool", 0)), 500)
    _force_battle_work_context(fx, city_id=source_city_id, mode=0)
    _prepare_waiting_resident(
        fx,
        source_city_id,
        force_id=int(getattr(fx.actor, "force_id", -1)),
        soldiers=1600,
    )
    fx.battle.last_ai_strategy_scratch = {
        "efb0": 0,
        "efb6_current_pressure_08023ab8": 0,
        "efbc_current_primary_08040110": int(getattr(fx.actor, "id", -1)),
    }
    before_unit_ids = {int(getattr(unit, "officer_id", -1)) for unit in list(getattr(fx.battle, "units", []) or [])}
    actions: list[dict[str, Any]] = []
    ok = _try_battle_ai_appear_bushou_080277e4(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0,
        1,
        actions,
        ladder_name="DEF_TOP_LAST_WAIT_CHANCE",
        ladder_addr=GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR,
    )
    if not ok or not actions:
        raise AssertionError("0x080277E4 APPEAR_BUSHOU did not trigger from a valid resident fixture")
    action = dict(actions[-1])
    if str(action.get("action", "")) != "appear_bushou":
        raise AssertionError(f"APPEAR_BUSHOU recorded unexpected action\n{action}")
    detail = dict(action.get("detail", {}) or {})
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_AUTO_APPEAR_BUSHOU_SELECTOR_ADDR:
        raise AssertionError(f"APPEAR_BUSHOU did not record selector 0x080277E4\n{detail}")
    apply = dict(detail.get("appear_apply_080273a8", {}) or {})
    if int(apply.get("apply_addr", 0) or 0) != GBA_BATTLE_AUTO_APPEAR_BUSHOU_APPLY_ADDR:
        raise AssertionError(f"APPEAR_BUSHOU did not materialize through 0x080273A8\n{detail}")
    appeared_id = int(action.get("target_id", -1))
    after_unit_ids = {int(getattr(unit, "officer_id", -1)) for unit in list(getattr(fx.battle, "units", []) or [])}
    if appeared_id in before_unit_ids or appeared_id not in after_unit_ids:
        raise AssertionError(f"APPEAR_BUSHOU did not add a new battle unit for {appeared_id}\n{detail}")
    gate = dict(detail.get("gate", {}) or {})
    residents = dict(gate.get("resident_chain_080a827c", {}) or {})
    if appeared_id not in tuple(int(v) for v in tuple(residents.get("officer_ids", ()) or ())):
        raise AssertionError(f"APPEAR_BUSHOU selected officer outside resident chain\n{detail}")
    # 0x080273A8 materializes the appearing officer's battle unit; its runtime-B
    # mirrors (+0x1A flags, +0x17 wait-recovery) must match the projected officer
    # exactly, like the main deploy materialize.  Without this the wait-recovery
    # action-ended predicate 0x0805C15C rejects the appeared root ("requires root
    # battle-unit +0x1A").
    appeared_officer = fx.state.get_officer(appeared_id)
    appeared_unit = next(
        (u for u in list(getattr(fx.battle, "units", []) or []) if int(getattr(u, "officer_id", -1)) == appeared_id),
        None,
    )
    if appeared_officer is None or appeared_unit is None:
        raise AssertionError(f"APPEAR_BUSHOU appeared officer/unit missing for {appeared_id}")
    unit_flags1a = int(getattr(appeared_unit, "battle_runtime_flags1a", -1))
    officer_flags1a = int(getattr(appeared_officer, "battle_runtime_flags1a", -1))
    if not 0 <= unit_flags1a <= 0xFFFF:
        raise AssertionError(f"0x080273A8 did not materialize appeared unit +0x1A for {appeared_id}: {unit_flags1a}")
    if unit_flags1a != officer_flags1a:
        raise AssertionError(
            f"0x080273A8 appeared unit +0x1A {unit_flags1a:#06x} != officer +0x1A {officer_flags1a:#06x} for {appeared_id}"
        )
    shell_flags1a = int(dict(getattr(appeared_unit, "runtime_shell_snapshot", {}) or {}).get("flags1a", -1)) & 0xFFFF
    if unit_flags1a != shell_flags1a:
        raise AssertionError(
            f"0x080273A8 appeared unit +0x1A {unit_flags1a:#06x} != shell flags1a {shell_flags1a:#06x} for {appeared_id}"
        )
    unit_wait = int(getattr(appeared_unit, "wait_recovery", -1))
    officer_b17 = int(getattr(appeared_officer, "battle_runtime_b17", 0)) & 0xFF
    if unit_wait != officer_b17:
        raise AssertionError(
            f"0x080273A8 appeared unit wait_recovery {unit_wait} != officer +0x17 {officer_b17} for {appeared_id}"
        )


def audit_battle_ai_appear_bushou_mode_ring_link_0805a924() -> None:
    # 0x080273A8 links each appearing root into the mode ring through a single
    # 0x0805A924 call: prepend when the officer is the force head (0x08009040)
    # or already owns flags1a bit 0x20, otherwise append after the existing
    # roots.  Two ordinary reinforcements must therefore chain onto the tail so
    # 0x0803FE9C still resolves exactly one materialized head; the previous code
    # gave both a stale head, so 0x0803FE9C saw two heads and crashed.
    fx = _new_fixture(attacker_count=4, defender_count=1, troops_100=20, source_soldiers_100=500)
    chain_rows = fx.attackers[:3]
    prepend_officer, prepend_unit = fx.attackers[3]
    chain_ids = [int(getattr(officer, "id", -1)) for officer, _unit in chain_rows]
    for index, (officer, unit) in enumerate(chain_rows):
        officer.entry_battle_class = 0
        unit.entry_battle_class = 0
        officer.battle_entry_battle_class = 0
        unit.battle_entry_battle_class = 0
        officer.linked_root_officer_id = int(officer.id)
        unit.linked_root_officer_id = int(officer.id)
        nxt = chain_ids[index + 1] if index + 1 < len(chain_ids) else -1
        officer.battle_runtime_mode_next_officer_id = nxt
        unit.mode_next_officer_id = nxt
    # Keep the fourth attacker and the defender out of the mode-0 ring for now.
    for officer, unit in [(prepend_officer, prepend_unit)] + list(fx.defenders):
        officer.entry_battle_class = 3
        unit.entry_battle_class = 3
        officer.battle_entry_battle_class = 3
        unit.battle_entry_battle_class = 3

    def _mode0_chain_ids() -> list[int]:
        rows = battle_loop_module._battle_taiki_mode_ring_rows_strict_0803fe9c(fx.state, fx.battle, 0)
        return [int(getattr(officer, "id", -1)) for officer, _unit in rows]

    if _mode0_chain_ids() != chain_ids:
        raise AssertionError(f"0x0805A924 fixture initial mode-0 chain unexpected: {_mode0_chain_ids()} != {chain_ids}")
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    if source_city is None:
        raise AssertionError("0x0805A924 fixture source city missing")
    source_city.draft_pool = max(int(getattr(source_city, "draft_pool", 0)), 500)
    _force_battle_work_context(fx, city_id=source_city_id, mode=0)
    attacker_force_id = int(getattr(chain_rows[0][0], "force_id", -1))

    appended_ids: list[int] = []
    for _ in range(2):
        resident = _prepare_waiting_resident(fx, source_city_id, force_id=attacker_force_id, soldiers=1600)
        plan = battle_loop_module._battle_ai_appear_plan(fx.state, fx.battle, resident, source_city, 0)
        record = battle_loop_module._battle_ai_materialize_appear_bushou_080273a8(fx.state, fx.battle, resident, plan)
        if not bool(record.get("ok", False)):
            raise AssertionError(f"0x080273A8 ordinary reinforcement did not materialize\n{record}")
        link = dict(record.get("mode_ring_link_0805a924", {}) or {})
        if bool(link.get("prepend", True)):
            raise AssertionError(f"0x0805A924 ordinary reinforcement must append, not prepend\n{link}")
        appended_ids.append(int(getattr(resident, "id", -1)))
        expected = chain_ids + appended_ids
        if tuple(int(v) for v in link.get("chain_after", ())) != tuple(expected):
            raise AssertionError(f"0x0805A924 append chain_after mismatch: {link.get('chain_after')} != {expected}")
        if _mode0_chain_ids() != expected:
            raise AssertionError(f"0x0803FE9C resolved a broken ring after append: {_mode0_chain_ids()} != {expected}")
        tail_unit = battle_loop_module._battle_ai_live_unit_by_officer_id(fx.battle, appended_ids[-1])
        if int(getattr(tail_unit, "mode_next_officer_id", 0)) not in (-1, 0xFFFF):
            raise AssertionError("0x0805A924 appended tail must terminate the chain (+0x0C == 0xFFFF)")

    # Prepend branch: a reinforcement owning flags1a bit 0x20 becomes the head.
    prepend_officer.entry_battle_class = 0
    prepend_unit.entry_battle_class = 0
    prepend_officer.battle_entry_battle_class = 0
    prepend_unit.battle_entry_battle_class = 0
    prepend_unit.battle_runtime_flags1a = int(getattr(prepend_unit, "battle_runtime_flags1a", 0) or 0) | 0x0020
    prepend_officer.battle_runtime_mode_next_officer_id = -1
    prepend_unit.mode_next_officer_id = -1
    prepend_link = battle_loop_module._battle_ai_mode_ring_link_appear_0805a924(
        fx.state, fx.battle, 0, prepend_officer, prepend_unit
    )
    if not bool(prepend_link.get("prepend", False)):
        raise AssertionError(f"0x0805A924 bit-0x20 reinforcement must prepend to the mode head\n{prepend_link}")
    expected_after = [int(getattr(prepend_officer, "id", -1))] + chain_ids + appended_ids
    if _mode0_chain_ids() != expected_after:
        raise AssertionError(f"0x0805A924 prepend chain mismatch: {_mode0_chain_ids()} != {expected_after}")


def audit_battle_ai_appear_bushou_troop_gauge_0805ad1c() -> None:
    # 0x080273A8 writes the appearing root's runtime-B +0x12 troop gauge via
    # 0x0805AD1C(root, soldiers) at 0x08027724 (ROM r1 = frame[0x1C] * 100).
    # gba_battle_project_runtime_b only projected the officer attribute
    # battle_runtime_b12; the appear-bushou apply must also mirror +0x12 into the
    # central runtime-B table and the object raw record so the retreat pursuit
    # preflight (0x080571C8 -> 0x0805AD1C mirror + 0x0805ACF8 troop projection)
    # sees the deployed soldier count instead of a stale zero.
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=800)
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    if source_city is None:
        raise AssertionError("0x0805AD1C appear-bushou fixture source city missing")
    source_city.draft_pool = max(int(getattr(source_city, "draft_pool", 0)), 800)
    _force_battle_work_context(fx, city_id=source_city_id, mode=0)
    attacker_force_id = int(getattr(fx.attackers[0][0], "force_id", -1))
    resident = _prepare_waiting_resident(fx, source_city_id, force_id=attacker_force_id, soldiers=1600)
    oid = int(getattr(resident, "id", -1))
    stride = 0x1C
    start = (oid - 1) * stride

    tbl_before = bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b"")
    if int.from_bytes(tbl_before[start + 0x12:start + 0x14], "little") != 0:
        raise AssertionError("0x0805AD1C fixture: undeployed reinforcement should start with runtime-B +0x12 == 0")

    plan = battle_loop_module._battle_ai_appear_plan(fx.state, fx.battle, resident, source_city, 0)
    record = battle_loop_module._battle_ai_materialize_appear_bushou_080273a8(fx.state, fx.battle, resident, plan)
    if not bool(record.get("ok", False)):
        raise AssertionError(f"0x080273A8 appear-bushou did not materialize\n{record}")
    troops = int(record.get("troops", -1))
    gauge = int(record.get("runtime_b_troop_gauge_0805ad1c", -1))
    if troops <= 0 or gauge != min(0xFFFF, troops):
        raise AssertionError(f"0x0805AD1C troop gauge unexpected: gauge={gauge} troops={troops}")

    tbl = bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b"")
    slc = tbl[start:start + stride]
    rec = bytes(getattr(resident, "gba_runtime_b_raw_record", b"") or b"")
    if int.from_bytes(slc[0x12:0x14], "little") != gauge:
        raise AssertionError(
            f"0x0805AD1C table +0x12 not written: {int.from_bytes(slc[0x12:0x14], 'little')} != {gauge}"
        )
    if len(rec) != stride or int.from_bytes(rec[0x12:0x14], "little") != gauge:
        raise AssertionError(f"0x0805AD1C object record +0x12 not written: {rec.hex()}")
    if rec != slc:
        raise AssertionError(
            f"0x0805AD1C object/table mirror diverged after appear-bushou: {rec.hex()} != {slc.hex()}"
        )

    # The retreat pursuit preflight now accepts the appeared officer, and the raw
    # troop gauge equals the troop projection the pursuit damage reads.
    unit = battle_loop_module._battle_ai_live_unit_by_officer_id(fx.battle, oid)
    _poid, _ptable, precord, _pstart = battle_loop_module._battle_ai_runtime_b_record_preflight(
        fx.state, resident, label="0x0805AD1C"
    )
    raw_troops = int.from_bytes(precord[0x12:0x14], "little")
    projected = battle_loop_module._troops(resident, unit)
    if raw_troops != projected:
        raise AssertionError(
            f"0x0805ACF8 troop projection/raw mismatch after fix: {projected} != {raw_troops}"
        )


def audit_battle_materialize_root_troop_gauge_080b7fac_0805ad1c() -> None:
    # ROM 0x080B7FAC writes each non-sentinel row root's runtime-B +0x12 troop
    # gauge at 0x080B81A6 (the 0x0805AD1C setter).
    # gba_battle_project_runtime_b only projects the battle_runtime_b12
    # attribute, so without an eager record write an
    # undamaged deployed unit (typically a defender) keeps its record/table +0x12
    # at 0 while _troops reports its soldier count.  Such a unit then trips the
    # 0x0805ACF8 retreat-pursuit preflight (0x080571C8 -> 0x0805ACF8: _troops !=
    # raw gauge) the first time it retreats without having taken damage.  Assert
    # every deployed unit's record/table +0x12 == its soldier count and
    # object==table, and that the 0x0805ACF8 preflight accepts a troop-bearing
    # defender with no prior battle damage.
    fx = _new_fixture(
        attacker_count=1,
        defender_count=1,
        troops_100=13,
        source_soldiers_100=800,
        target_defender_soldiers=1291,
    )
    state = fx.state
    battle = fx.battle
    stride = 0x1C
    table = bytes(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b"")
    if len(table) != 400 * stride:
        raise AssertionError("runtime-B table not materialized for troop-gauge audit")
    checked_defender = False
    for officer, unit in list(fx.attackers) + list(fx.defenders):
        oid = int(getattr(officer, "id", -1))
        soldiers = max(0, min(0xFFFF, int(getattr(unit, "soldiers", 0))))
        start = (oid - 1) * stride
        table_troops = int.from_bytes(table[start + 0x12:start + 0x14], "little")
        if table_troops != soldiers:
            raise AssertionError(
                f"deployed officer {oid} table +0x12 {table_troops} != soldiers {soldiers}"
            )
        obj = bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or b"")
        if len(obj) != stride or obj != table[start:start + stride]:
            raise AssertionError(
                f"deployed officer {oid} runtime-B object/table diverged after materialize"
            )
        _oid, _tbl, rec, _st = battle_loop_module._battle_ai_runtime_b_record_preflight(
            state, officer, label="0x0805AD1C"
        )
        projected = battle_loop_module._troops(officer, unit)
        raw_gauge = int.from_bytes(rec[0x12:0x14], "little")
        if projected != raw_gauge:
            raise AssertionError(
                f"officer {oid} 0x0805ACF8 projection {projected} != raw gauge {raw_gauge}"
            )
        if int(getattr(officer, "force_id", -1)) == int(battle.defender_force_id) and soldiers > 0:
            checked_defender = True
    if not checked_defender:
        raise AssertionError("troop-gauge audit did not exercise a troop-bearing defender")


def audit_battle_ai_retreat_waiting_officer_apply_080588ec() -> None:
    # 0x08058BAC moves each 0x0800A9E4(0x10) waiting officer via 0x080588EC, whose
    # 0x0805CD38 reset zeroes runtime-B +0x12 (0x0805AD1C(officer, 0) at 0x0805CD8E)
    # BEFORE the 0x0805746C pursuit, so a non-deployed reserve takes no pursuit
    # casualties (0x0805ACF8 reads +0x12 == 0) while its strategic army is
    # preserved.  0x0805BC70(officer, 0) sets battle class 0 (+0x1A = 0x0100).
    from rotk_game.data import officer_runtime as ort

    stride = int(ort.GBA_OFFICER_RUNTIME_B_STRIDE)
    id_min = int(ort.GBA_OFFICER_RUNTIME_ID_MIN)
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=800)
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    if source_city is None:
        raise AssertionError("0x080588EC fixture source city missing")
    _force_battle_work_context(fx, city_id=source_city_id, mode=0)
    attacker_force_id = int(getattr(fx.attackers[0][0], "force_id", -1))
    resident = _prepare_waiting_resident(fx, source_city_id, force_id=attacker_force_id, soldiers=2233)
    oid = int(resident.id)
    start = (oid - id_min) * stride

    def _slice() -> bytes:
        tbl = bytes(getattr(fx.state, "gba_officer_runtime_b_table_raw", b"") or b"")
        return tbl[start:start + stride]

    def _rec() -> bytes:
        return bytes(getattr(resident, "gba_runtime_b_raw_record", b"") or b"")

    # Crash precondition (like officer 97): a non-deployed reserve whose battle
    # troop gauge is unset while its strategic army is large.
    resident.battle_runtime_b12 = -1
    if _rec() != _slice():
        raise AssertionError("0x080588EC fixture: reserve object/table mirror diverged before reset")
    if int.from_bytes(_slice()[0x12:0x14], "little") != 0:
        raise AssertionError("0x080588EC fixture: reserve should start with runtime-B +0x12 == 0")
    if battle_loop_module._troops(resident, None) != 2233:
        raise AssertionError("0x080588EC fixture: reserve strategic army should project as 2233 (mismatch precondition)")

    # 0x0805CD38 reset: +0x12 -> 0 (battle troops), unit_soldiers preserved.
    battle_loop_module._battle_ai_officer_runtime_reset_0805cd38(fx.state, resident)
    slc = _slice()
    if _rec() != slc:
        raise AssertionError("0x0805CD38 reset left object/table diverged")
    if slc[0x0A] != 0xFF or slc[0x0B] != 0xFF:
        raise AssertionError("0x0805CD38 did not reset battle (x, y) to 0xFF/0xFF")
    if slc[0x0C:0x0E] != b"\xff\xff" or slc[0x0E:0x10] != b"\xff\xff":
        raise AssertionError("0x0805CD38 did not reset mode-next/linked-next to 0xFFFF")
    if int.from_bytes(slc[0x10:0x12], "little") != oid:
        raise AssertionError("0x0805CD38 did not set linked-root = self")
    for off in (0x12, 0x13, 0x14, 0x15, 0x16, 0x18, 0x1A, 0x1B):
        if slc[off] != 0:
            raise AssertionError(f"0x0805CD38 did not zero runtime-B +0x{off:02X}")
    if int(getattr(resident, "battle_runtime_b12")) != 0:
        raise AssertionError("0x0805CD38 did not set battle_runtime_b12 = 0")
    if int(getattr(resident, "unit_soldiers")) != 2233:
        raise AssertionError("0x0805CD38 must preserve the reserve's strategic army (unit_soldiers)")

    # 0x0805BC70(officer, 0): battle class 0 -> +0x1A = 0x0100.
    battle_loop_module._battle_ai_battle_class_set_0805bc70(fx.state, resident, 0)
    slc = _slice()
    if _rec() != slc:
        raise AssertionError("0x0805BC70 left object/table diverged")
    if int.from_bytes(slc[0x1A:0x1C], "little") != 0x0100:
        raise AssertionError(
            f"0x0805BC70(0) must set +0x1A = 0x0100, got {int.from_bytes(slc[0x1A:0x1C], 'little'):#06x}"
        )

    # The retreat pursuit preflight now reads +0x12 == projection (both 0), so the
    # 0x0805ACF8 troop mismatch cannot fire for a reset reserve.
    _poid, _ptable, precord, _pstart = battle_loop_module._battle_ai_runtime_b_record_preflight(
        fx.state, resident, label="0x0805AD1C"
    )
    raw_troops = int.from_bytes(precord[0x12:0x14], "little")
    projected = battle_loop_module._troops(resident, None)
    if raw_troops != 0 or projected != 0 or raw_troops != projected:
        raise AssertionError(
            f"0x0805ACF8 preflight not consistent after 0x0805CD38 reset: raw={raw_troops} projected={projected}"
        )


def audit_battle_occupancy_deployed_units_only_0802f7b4() -> None:
    # The ROM battle occupancy map (0x0200F466) is deployment-based: only units
    # deployed for the current battle are on the map.  A non-deployed officer with
    # stale battle_runtime_x/y / battle_runtime_b12 attributes OR a stale runtime-B
    # record (surviving from a prior battle) must never appear on the map, or the
    # local-target dispatch 0x0802F7B4 would list it and crash (no BattleUnit).
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    state = fx.state
    battle = fx.battle
    unit_ids = {int(getattr(u, "officer_id", getattr(u, "id", -1))) for u in list(getattr(battle, "units", []) or [])}
    reserve = next(
        (o for o in list(getattr(state, "officers", []) or [])
         if int(getattr(o, "id", -1)) not in unit_ids and bool(getattr(o, "is_alive", True))),
        None,
    )
    if reserve is None:
        raise AssertionError("0x0802F7B4 occupancy fixture has no non-deployed officer")
    rid = int(reserve.id)
    occ_before = battle_contact_module._occupied_by_xy(state)
    free_cell = None
    for yy in range(1, 10):
        for xx in range(2, 18):
            if (xx, yy) not in occ_before:
                free_cell = (xx, yy)
                break
        if free_cell is not None:
            break
    if free_cell is None:
        raise AssertionError("0x0802F7B4 occupancy fixture found no free cell")
    fx_x, fx_y = free_cell

    def _reserve_on_map(occ: dict) -> bool:
        return any(int(getattr(entry[0], "id", -1)) == rid for entry in occ.values())

    # Case 1: stale ATTRIBUTES (valid coords + troops) with a reset record (0,0,0).
    reserve.battle_runtime_x = fx_x
    reserve.battle_runtime_y = fx_y
    reserve.battle_runtime_b12 = 2400
    reserve.unit_soldiers = 2400
    rec = bytearray(bytes(getattr(reserve, "gba_runtime_b_raw_record", b"") or b""))
    if len(rec) != 0x1C:
        rec = bytearray(0x1C)
    rec[0x0A] = 0
    rec[0x0B] = 0
    rec[0x12:0x14] = b"\x00\x00"
    reserve.gba_runtime_b_raw_record = bytes(rec)
    if _reserve_on_map(battle_contact_module._occupied_by_xy(state)):
        raise AssertionError("stale-attribute non-deployed officer wrongly placed on the occupancy map")

    # Case 2: stale RECORD (valid coords + troops) with no BattleUnit.
    rec2 = bytearray(bytes(reserve.gba_runtime_b_raw_record))
    rec2[0x0A] = fx_x
    rec2[0x0B] = fx_y
    rec2[0x12:0x14] = (2400).to_bytes(2, "little")
    reserve.gba_runtime_b_raw_record = bytes(rec2)
    if _reserve_on_map(battle_contact_module._occupied_by_xy(state)):
        raise AssertionError("stale-record non-deployed officer wrongly placed on the occupancy map")

    # The local enemy list (0x0804D724) only ever offers materialized battle units
    # as targets, so the automatic 0x0802F7B4 branch never scans a unit-less id.
    listing = battle_contact_module.gba_battle_local_enemy_list(state, int(getattr(fx.actor, "id", -1)))
    for cand in tuple(listing.get("candidates", ()) or ()):
        cid = int(cand.get("officer_id", -1))
        if battle_contact_module._find_battle_unit(state, cid) is None:
            raise AssertionError(f"0x0802F7B4 local enemy list included unit-less officer {cid}")


def audit_battle_ai_make_away_08026590() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    if source_city is None:
        raise AssertionError("make_away fixture source city missing")
    neighbor_ids = [int(cid) for cid in list(getattr(source_city, "connected_cities", []) or []) if fx.state.get_city(int(cid)) is not None]
    if not neighbor_ids:
        raise AssertionError("make_away fixture source city has no connected target city")
    for city_id in neighbor_ids:
        _set_city_owner_runtime_080a8960(fx.state, city_id, -1)
    _force_battle_work_context(fx, city_id=source_city_id, mode=0)
    _prepare_waiting_resident(
        fx,
        source_city_id,
        force_id=int(getattr(fx.actor, "force_id", -1)),
        soldiers=1600,
    )
    fx.battle.last_ai_strategy_scratch = {
        "efbc_current_primary_08040110": int(getattr(fx.actor, "id", -1)),
    }
    actions: list[dict[str, Any]] = []
    ok = _try_battle_ai_make_away_08026590(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0,
        1,
        actions,
        ladder_name="DEF_TOP_LAST_WAIT_CHANCE",
        ladder_addr=GBA_BATTLE_DEF_TOP_LAST_WAIT_CHANCE_ADDR,
    )
    if not ok or not actions:
        raise AssertionError("0x08026590 MAKE_AWAY did not trigger from a valid resident fixture")
    action = dict(actions[-1])
    if str(action.get("action", "")) != "make_away":
        raise AssertionError(f"MAKE_AWAY recorded unexpected action\n{action}")
    detail = dict(action.get("detail", {}) or {})
    if int(detail.get("gba_strategy_function_addr", 0) or 0) != GBA_BATTLE_AUTO_MAKE_AWAY_WRAPPER_ADDR:
        raise AssertionError(f"MAKE_AWAY did not record wrapper 0x08026590\n{detail}")
    move = dict(detail.get("waiting_officer_apply_080588ec", {}) or {})
    if int(move.get("apply_addr", 0) or 0) != GBA_BATTLE_RETREAT_WAITING_OFFICER_APPLY_ADDR:
        raise AssertionError(f"MAKE_AWAY did not record waiting-officer move 0x080588EC\n{detail}")
    target_selector = dict(dict(detail.get("gate", {}) or {}).get("target_selector_08058948", {}) or {})
    retreat_selector = dict(target_selector.get("retreat_city_selector_08057aa8", {}) or {})
    selected_city_id = int(retreat_selector.get("selected_city_id", -1))
    moved_id = int(action.get("target_id", -1))
    moved = fx.state.get_officer(moved_id)
    if selected_city_id < 0 or selected_city_id == 0xFF:
        raise AssertionError(f"MAKE_AWAY selected invalid city\n{detail}")
    if moved is None or int(getattr(moved, "city_id", -1)) != selected_city_id:
        raise AssertionError(f"MAKE_AWAY did not move waiting officer {moved_id} to {selected_city_id}\n{detail}")
    if moved_id in [int(v) for v in list(getattr(source_city, "stationed_officers", []) or [])]:
        raise AssertionError(f"MAKE_AWAY left moved officer in source city list\n{detail}")


def audit_battle_ai_off_zako_forced_defection_order_080228f8() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    _force_battle_work_context(fx, city_id=int(getattr(fx.battle, "current_battle_city_id", -1)), mode=3)
    target_x, target_y = int(fx.actor_unit.x), int(fx.actor_unit.y)
    actor_x, actor_y = int(fx.target_unit.x), int(fx.target_unit.y)
    dist = int(gba_battle_hex_distance(actor_x, actor_y, target_x, target_y))

    fx.battle.last_ai_strategy_scratch = {
        "efc4_weaker_side_selector": 1,
        "efc2_special_gate_forced_selector": 0,
        "efb6_current_pressure_08023ab8": 0,
    }
    actions: list[dict[str, Any]] = []
    _try_battle_ai_off_zako_ladder_080228f8(
        fx.state,
        fx.battle,
        fx.target,
        fx.target_unit,
        1,
        1,
        actions,
        ladder_name="OFF_ZAKO_LAST_WAIT_CHANCE",
        ladder_addr=GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR,
        target=fx.actor,
        target_unit=fx.actor_unit,
        tx=target_x,
        ty=target_y,
        dist=dist,
    )
    if actions and str(dict(actions[0]).get("action", "")) == "defection":
        raise AssertionError(f"OFF_ZAKO tried defection outside forced opposite selector branch\n{actions}")

    fx.battle.last_ai_strategy_scratch = {
        "efc4_weaker_side_selector": 0,
        "efc2_special_gate_forced_selector": 0,
        "efb6_current_pressure_08023ab8": 0,
    }
    actions = []
    _try_battle_ai_off_zako_ladder_080228f8(
        fx.state,
        fx.battle,
        fx.target,
        fx.target_unit,
        1,
        1,
        actions,
        ladder_name="OFF_ZAKO_LAST_WAIT_CHANCE",
        ladder_addr=GBA_BATTLE_OFF_ZAKO_LAST_WAIT_CHANCE_ADDR,
        target=fx.actor,
        target_unit=fx.actor_unit,
        tx=target_x,
        ty=target_y,
        dist=dist,
    )
    if not actions or str(dict(actions[-1]).get("action", "")) != "wait":
        raise AssertionError(f"OFF_ZAKO forced branch did not stop at wait after failed defection\n{actions}")


def audit_battle_ai_def_zako_forced_defection_order_08022570() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    _force_battle_work_context(fx, city_id=int(getattr(fx.battle, "current_battle_city_id", -1)), mode=0)
    target_x, target_y = int(fx.target_unit.x), int(fx.target_unit.y)
    actor_x, actor_y = int(fx.actor_unit.x), int(fx.actor_unit.y)
    dist = int(gba_battle_hex_distance(actor_x, actor_y, target_x, target_y))
    fx.battle.last_ai_strategy_scratch = {
        "efc4_weaker_side_selector": 1,
        "efb0": 0,
        "efb8_selected_strength_plus1_0805acf8": int(getattr(fx.actor_unit, "soldiers", 0)) + 1,
        "efc0_current_primary_active_08009040": 1,
    }
    actions: list[dict[str, Any]] = []
    _try_battle_ai_def_zako_ladder_08022570(
        fx.state,
        fx.battle,
        fx.actor,
        fx.actor_unit,
        0,
        1,
        actions,
        ladder_name="DEF_ZAKO_LAST_WAIT_CHANCE",
        ladder_addr=GBA_BATTLE_DEF_ZAKO_LAST_WAIT_CHANCE_ADDR,
        target=fx.target,
        target_unit=fx.target_unit,
        tx=target_x,
        ty=target_y,
        dist=dist,
    )
    if not actions or str(dict(actions[-1]).get("action", "")) != "wait":
        raise AssertionError(f"DEF_ZAKO forced branch did not stop at wait after failed defection\n{actions}")


def audit_battle_ai_off_top_forced_escape_order_080227ec() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    _force_battle_work_context(fx, city_id=int(getattr(fx.battle, "current_battle_city_id", -1)), mode=3)
    _place_unit(fx.state, fx.target, fx.target_unit, -1, -1, troops=700, unit_type=1)
    target_x, target_y = int(fx.actor_unit.x), int(fx.actor_unit.y)
    fx.battle.last_ai_strategy_scratch = {
        "efc4_weaker_side_selector": 0,
        "efc2_special_gate_forced_selector": 0,
        "efb2_same_side_mode_count_08040834": 1,
        "efba_selected_share": 0,
    }
    actions: list[dict[str, Any]] = []
    _try_battle_ai_off_top_ladder_080227ec(
        fx.state,
        fx.battle,
        fx.target,
        fx.target_unit,
        1,
        1,
        actions,
        ladder_name="OFF_TOP_LAST_WAIT_CHANCE",
        ladder_addr=GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR,
        target=fx.actor,
        target_unit=fx.actor_unit,
        tx=target_x,
        ty=target_y,
        dist=999,
    )
    if not actions or str(dict(actions[-1]).get("action", "")) != "wait":
        raise AssertionError(f"OFF_TOP forced escape branch did not stop at wait after failed escape\n{actions}")
    detail = dict(dict(actions[-1]).get("detail", {}) or {})
    if int(detail.get("gba_strategy_ladder_addr", 0) or 0) != GBA_BATTLE_OFF_TOP_LAST_WAIT_CHANCE_ADDR:
        raise AssertionError(f"OFF_TOP wait did not keep ladder addr\n{detail}")


def audit_gate_assault_0802bf6c() -> None:
    def set_city_work(fx: BattleFixture, *, map_class: int = 0, mode_flag: int = 0, gate_state: int = 20) -> None:
        raw = bytearray(bytes(fx.battle.gba_current_city_work_raw))
        if len(raw) != 0x64:
            raise AssertionError("gate-assault current-city-work fixture is truncated")
        raw[0x0C] = int(map_class) & 0xFF
        raw[0x10] = int(mode_flag) & 0xFF
        raw[0x11] = int(gate_state) & 0xFF
        fx.battle.gba_current_city_work_raw = bytes(raw)
        fx.battle.terrain_map_class = int(map_class) & 0xFF
        fx.battle.terrain_mode_flag = int(mode_flag) & 0xFF
        fx.battle.gate_state_0200f3ec11 = int(gate_state) & 0xFF

    def sync_b15(fx: BattleFixture, officer: Any, unit: Any, value: int) -> None:
        officer.battle_runtime_b15 = int(value) & 0xFF
        unit.training = int(value) & 0xFF
        battle_contact_module._patch_runtime_b_raw_field(
            fx.state,
            officer,
            offset=0x15,
            size=1,
            value=int(value),
            label="gate-assault focused fixture runtime-B +0x15",
        )

    # Correct the old inverted helper semantics directly: AFA8 subtracts to
    # zero, AFEC adds only for live units and caps at 100.
    fx = _new_fixture()
    sync_b15(fx, fx.actor, fx.actor_unit, 9)
    before, after = battle_contact_module._subtract_runtime_b15_0805afa8(
        fx.state, fx.actor, 15,
    )
    if (before, after) != (9, 0):
        raise AssertionError(f"0x0805AFA8 saturating subtract mismatch: {(before, after)}")
    start = (int(fx.actor.id) - 1) * 0x1C + 0x15
    if int(bytes(fx.state.gba_officer_runtime_b_table_raw)[start]) != 0:
        raise AssertionError("0x0805AFA8 did not patch runtime-B table +0x15")
    sync_b15(fx, fx.actor, fx.actor_unit, 93)
    before, after = battle_contact_module._add_runtime_b15_capped100_0805afec(
        fx.state, fx.actor, 15,
    )
    if (before, after) != (93, 100):
        raise AssertionError(f"0x0805AFEC capped add mismatch: {(before, after)}")
    _place_unit(fx.state, fx.actor, fx.actor_unit, int(fx.actor_unit.x), int(fx.actor_unit.y), troops=0, unit_type=2)
    sync_b15(fx, fx.actor, fx.actor_unit, 70)
    before, after = battle_contact_module._add_runtime_b15_capped100_0805afec(
        fx.state, fx.actor, 15,
    )
    if (before, after) != (70, 70):
        raise AssertionError(f"0x0805AFEC zero-troop gate mismatch: {(before, after)}")

    # Side 0 and gate-state zero reject before RNG or any runtime/global/route write.
    for label, actor_side_one, gate_state in (
        ("side0", False, 20),
        ("gate_zero", True, 0),
    ):
        fx = _new_fixture()
        actor, unit = (fx.target, fx.target_unit) if actor_side_one else (fx.actor, fx.actor_unit)
        _place_unit(fx.state, actor, unit, 5, 5, troops=700, unit_type=0)
        gate = gba_battle_project_neighbor(fx.battle.terrain_low_layer, 5, 5, 1, mode=1)
        gx, gy = int(gate["x"]), int(gate["y"])
        _set_low_tag(fx.battle, gx, gy, 0x0D)
        set_city_work(fx, gate_state=gate_state)
        fx.battle.current_selected_officer_id = int(actor.id)
        seed_before = int(rng.get_seed32())
        wrapper = battle_contact_module.gba_battle_gate_cell_assault_0802bf6c(
            fx.state, gx, gy,
        )
        diff = dict(wrapper.get("state_diff", {}) or {})
        if (
            int(wrapper.get("return_value", -1)) != 0
            or bool(wrapper.get("applied", True))
            or int(rng.get_seed32()) != seed_before
            or tuple(diff.get("runtime_a_changed_offsets", ()))
            or tuple(diff.get("runtime_b_changed_offsets", ()))
            or tuple(diff.get("battle_global_changed_offsets", ()))
            or tuple(diff.get("current_city_work_changed_offsets", ()))
            or not bool(diff.get("route_work_unchanged", False))
        ):
            raise AssertionError(f"0x0802BF6C {label} rejection mismatch: {wrapper}")

    # Ordinary success consumes exactly rand(3), rand(3), subtracts the gate,
    # ends the linked-root action, and leaves runtime-A/global/route/position intact.
    fx = _new_fixture()
    actor, unit = fx.target, fx.target_unit
    _place_unit(fx.state, actor, unit, 5, 5, troops=700, unit_type=0)
    gate = gba_battle_project_neighbor(fx.battle.terrain_low_layer, 5, 5, 1, mode=1)
    gx, gy = int(gate["x"]), int(gate["y"])
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, gate_state=20)
    fx.battle.current_selected_officer_id = int(actor.id)
    ordinary = battle_contact_module.gba_battle_gate_cell_assault_0802bf6c(fx.state, gx, gy)
    apply = dict(ordinary.get("apply_0802bb14", {}) or {})
    diff = dict(ordinary.get("state_diff", {}) or {})
    expected_damage = int(apply["combat_power_u16"]) // 3000 + int(apply["damage_random_08071500"]["roll"]) + 1
    if (
        int(ordinary.get("return_value", -1)) != 1
        or str(apply.get("damage_branch", "")) != "ordinary_normal_map"
        or int(apply.get("damage", -1)) != expected_damage
        or tuple(apply.get("rng_call_uppers", ())) != (3, 3)
        or int(apply.get("gate_state_after", -1)) != max(0, 20 - expected_damage)
        or int(actor.battle_runtime_b16) != 0
        or not (int(actor.battle_runtime_flags1a) & 0x80)
        or tuple(diff.get("runtime_a_changed_offsets", ()))
        or tuple(diff.get("battle_global_changed_offsets", ()))
        or not bool(diff.get("route_work_unchanged", False))
        or not bool(diff.get("position_facing_unchanged", False))
        or not set(diff.get("current_city_work_changed_offsets", ())).issubset({0x11})
    ):
        raise AssertionError(f"0x0802BB14 ordinary apply mismatch: {ordinary}")

    # The city-work 0x10 flag plus map class 0x16..0x1C switches only the
    # ordinary-unit divisor/base pair: power/2000 + rand(3) + 2.
    fx = _new_fixture()
    actor, unit = fx.target, fx.target_unit
    _place_unit(fx.state, actor, unit, 5, 5, troops=700, unit_type=0)
    gate = gba_battle_project_neighbor(fx.battle.terrain_low_layer, 5, 5, 1, mode=1)
    gx, gy = int(gate["x"]), int(gate["y"])
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, map_class=0x16, mode_flag=1, gate_state=20)
    fx.battle.current_selected_officer_id = int(actor.id)
    special = battle_contact_module.gba_battle_gate_cell_assault_0802bf6c(fx.state, gx, gy)
    special_apply = dict(special.get("apply_0802bb14", {}) or {})
    expected_special_damage = (
        int(special_apply["combat_power_u16"]) // 2000
        + int(special_apply["damage_random_08071500"]["roll"])
        + 2
    )
    if (
        int(special.get("return_value", -1)) != 1
        or str(special_apply.get("damage_branch", "")) != "ordinary_special_map"
        or int(special_apply.get("damage", -1)) != expected_special_damage
        or tuple(special_apply.get("rng_call_uppers", ())) != (3, 3)
    ):
        raise AssertionError(f"0x0802BB14 special-map ordinary apply mismatch: {special}")

    # BD8C executable-call mode supplies the clicked coordinates and selected
    # officer, then observes BF6C's live return and state-mutating apply tail.
    fx = _new_fixture()
    actor, unit = fx.target, fx.target_unit
    _place_unit(fx.state, actor, unit, 5, 5, troops=700, unit_type=0)
    actor.battle_runtime_flags1a = int(actor.battle_runtime_flags1a) & ~0x90
    unit.battle_runtime_flags1a = int(actor.battle_runtime_flags1a)
    actor.battle_runtime_b16 = 8
    unit.runtime_readiness_byte = 8
    fx.battle.current_selected_officer_id = int(actor.id)
    fx.battle.selected_unit_overlay_latch_0200fb0c = 1
    fx.battle.selected_unit_overlay_latch_0200fb0e = 1
    gate = gba_battle_project_neighbor(fx.battle.terrain_low_layer, 5, 5, 1, mode=1)
    gx, gy = int(gate["x"]), int(gate["y"])
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, gate_state=20)
    bridged = battle_loop_module.gba_battle_context_target_resolution_0804bd8c(
        fx.state,
        fx.battle,
        chooser_steps_080bc7cc=({
            "return_value": 0,
            "x": gx,
            "y": gy,
            "occupant_id_0803df98": 0xFFFF,
        },),
        end_all_confirm_results_080b0108=(),
        occupied_resolver_results_0804bc54=(),
        gate_assault_calls_0802bf6c=({},),
    )
    bridge_row = dict(tuple(bridged.get("rows", ()) or ())[0])
    bridge_gate = dict(bridge_row.get("gate_assault_0802bf6c", {}) or {})
    bridge_trace = dict(bridge_gate.get("trace", {}) or {})
    if (
        str(bridged.get("gate_assault_call_mode", "")) != "executable"
        or str(bridge_row.get("branch", "")) != "empty_gate_cell_assault"
        or str(bridge_gate.get("call_mode", "")) != "executable"
        or int(bridge_gate.get("return_value_u16", -1)) != 1
        or not bool(bridge_trace.get("applied", False))
        or bool(bridged.get("gate_assault_side_effects_excluded", True))
    ):
        raise AssertionError(f"0x0802BF6C -> 0x0804BD8C executable bridge mismatch: {bridged}")

    # A one-point gate reaches the exact B8C4 -> message -> B800 -> B858 tail:
    # mode 3 linked roots gain 15 capped at 100; mode 0 roots lose floor(b15/2).
    fx = _new_fixture()
    actor, unit = fx.target, fx.target_unit
    _place_unit(fx.state, actor, unit, 5, 5, troops=700, unit_type=0)
    sync_b15(fx, fx.actor, fx.actor_unit, 81)
    sync_b15(fx, actor, unit, 70)
    gate = gba_battle_project_neighbor(fx.battle.terrain_low_layer, 5, 5, 1, mode=1)
    gx, gy = int(gate["x"]), int(gate["y"])
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    set_city_work(fx, gate_state=1)
    fx.battle.current_selected_officer_id = int(actor.id)
    opened = battle_contact_module.gba_battle_gate_cell_assault_0802bf6c(fx.state, gx, gy)
    apply = dict(opened.get("apply_0802bb14", {}) or {})
    tail = dict(apply.get("gate_open_tail", {}) or {})
    if (
        not bool(apply.get("gate_opened", False))
        or int(apply.get("gate_state_after", -1)) != 0
        or int(apply.get("gate_open_visual_addr", 0)) != 0x0802B8C4
        or int(apply.get("gate_open_message_addr", 0)) != 0x080B156C
        or int(actor.battle_runtime_b15) != 85
        or int(fx.actor.battle_runtime_b15) != 41
        or len(tuple(tail.get("side3_rows", ()))) != 1
        or len(tuple(tail.get("side0_rows", ()))) != 1
    ):
        raise AssertionError(f"gate-open B800/B858 tail mismatch: {opened}")

    # Ram projects by the exact 0x0803F050 table bit; catapult accepts only the
    # strict 0x18 < d^2+h^2 <= 0x34 band.
    fx = _new_fixture()
    actor, unit = fx.target, fx.target_unit
    _place_unit(fx.state, actor, unit, 5, 5, troops=700, unit_type=5)
    set_city_work(fx, map_class=0, mode_flag=0, gate_state=20)
    projected = gba_battle_project_neighbor(fx.battle.terrain_low_layer, 5, 5, 2, mode=1)
    gate = gba_battle_project_neighbor(
        fx.battle.terrain_low_layer,
        int(projected["x"]),
        int(projected["y"]),
        1,
        mode=1,
    )
    gx, gy = int(gate["x"]), int(gate["y"])
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    ram = battle_contact_module.gba_battle_gate_assault_predicate_0802bdb4(
        fx.state, int(actor.id), gx, gy,
    )
    ram_projection = dict(dict(ram.get("contact_range", {})).get("projected_actor", {}))
    if not bool(ram.get("allowed", False)) or int(ram_projection.get("direction", -1)) != 2:
        raise AssertionError(f"0x0802BDB4 ram projection mismatch: {ram}")

    fx = _new_fixture()
    actor, unit = fx.target, fx.target_unit
    _place_unit(fx.state, actor, unit, 2, 5, troops=700, unit_type=6)
    set_city_work(fx, gate_state=20)
    catapult_cell = next(
        (
            (x, y) for y in range(11) for x in range(20)
            if battle_route_module.gba_battle_route_valid_cell(x, y)
            and 0x18 < int(gba_battle_hex_distance(2, 5, x, y)) ** 2 <= 0x34
            and (x, y) != (int(fx.actor_unit.x), int(fx.actor_unit.y))
        ),
        None,
    )
    if catapult_cell is None:
        raise AssertionError("catapult gate-range fixture has no valid cell")
    gx, gy = catapult_cell
    _set_low_tag(fx.battle, gx, gy, 0x0D)
    _set_high_metric(fx.battle, 2, 5, 0)
    _set_high_metric(fx.battle, gx, gy, 0)
    catapult = battle_contact_module.gba_battle_gate_assault_predicate_0802bdb4(
        fx.state, int(actor.id), gx, gy,
    )
    score = int(dict(catapult.get("catapult_range", {})).get("score", -1))
    if not bool(catapult.get("allowed", False)) or not 0x18 < score <= 0x34:
        raise AssertionError(f"0x0802BDB4 catapult range mismatch: {catapult}")


def audit_gate_repair() -> None:
    fx = _new_fixture()
    _place_unit(fx.state, fx.actor, fx.actor_unit, 5, 5, troops=700, unit_type=0)
    _set_low_tag(fx.battle, 5, 5, 0x0A)
    fx.actor.intelligence = 200
    fx.battle.gate_state_0200f3ec11 = 10
    fx.battle.gate_cap_081e3938 = 100
    before_cost = _cost(fx.actor)
    record = gba_battle_gate_repair_shell(fx.state, int(fx.actor.id))
    _assert_record_ok("gate repair", record)
    if int(record.get("gate_state_after", 0)) <= int(record.get("gate_state_before", 0)):
        raise AssertionError("gate repair did not increase gate state")
    _assert_cost_increased("gate repair", fx.actor, before_cost)
    if (
        int(record.get("readiness_after", -1)) != 0
        or int(dict(record.get("action_end_0805c194", {})).get("apply_addr", 0)) != 0x0805C194
        or int(fx.actor.battle_runtime_b16) != 0
        or (int(fx.actor.battle_runtime_flags1a) & 0x80) == 0
    ):
        raise AssertionError(f"gate repair action-end mismatch: {record}")

    fx_missing = _new_fixture()
    _place_unit(fx_missing.state, fx_missing.actor, fx_missing.actor_unit, 5, 5, troops=700, unit_type=0)
    _set_low_tag(fx_missing.battle, 5, 5, 0x0A)
    fx_missing.battle.gate_state_0200f3ec11 = 10
    fx_missing.battle.gate_cap_081e3938 = 100
    for obj in (fx_missing.actor, fx_missing.actor_unit):
        obj.battle_entry_battle_class = -1
        obj.battle_class = -1
        obj.entry_battle_class = -1
    fx_missing.actor.battle_runtime_flags1a = -1
    blocked = gba_battle_gate_repair_shell(fx_missing.state, int(fx_missing.actor.id))
    if bool(blocked.get("ok", False)):
        raise AssertionError(f"gate repair allowed an unmaterialized battle class\n{blocked}")
    if str(blocked.get("blocked_reason", "")) != "battle_class_unmaterialized":
        raise AssertionError(f"gate repair did not expose unmaterialized battle class\n{blocked}")

    fx_missing_unit = _new_fixture()
    _place_unit(fx_missing_unit.state, fx_missing_unit.actor, fx_missing_unit.actor_unit, 5, 5, troops=700, unit_type=0)
    _set_low_tag(fx_missing_unit.battle, 5, 5, 0x0A)
    fx_missing_unit.battle.gate_state_0200f3ec11 = 10
    fx_missing_unit.battle.gate_cap_081e3938 = 100
    for obj in (fx_missing_unit.actor, fx_missing_unit.actor_unit):
        obj.battle_entry_battle_class = 0
        obj.battle_class = 0
        obj.entry_battle_class = 0
        obj.battle_runtime_flags1a = -1
        obj.unit_type = -1
    blocked_unit = gba_battle_gate_repair_shell(fx_missing_unit.state, int(fx_missing_unit.actor.id))
    if bool(blocked_unit.get("ok", False)):
        raise AssertionError(f"gate repair allowed an unmaterialized unit type\n{blocked_unit}")
    if str(blocked_unit.get("blocked_reason", "")) != "unit_type_unmaterialized":
        raise AssertionError(f"gate repair did not expose unmaterialized unit type\n{blocked_unit}")


def audit_fire_stratagem() -> None:
    fx = _new_fixture()
    fx.target.intelligence = 0
    fx.target.battle_runtime_b14 = 0
    fx.target.battle_runtime_b15 = 0
    fx.target_unit.morale = 0
    fx.target_unit.training = 0
    _set_low_tag(fx.battle, int(fx.target_unit.x), int(fx.target_unit.y), 2)
    before_cost = _cost(fx.actor)
    rng.set_seed32(0)
    record = gba_battle_fire_stratagem_shell(
        fx.state,
        int(fx.actor.id),
        target_x=int(fx.target_unit.x),
        target_y=int(fx.target_unit.y),
    )
    _assert_record_ok("fire stratagem", record)
    if not bool(record.get("fire_after", False)):
        raise AssertionError("fire stratagem did not set a fire cell")
    _assert_cost_increased("fire stratagem", fx.actor, before_cost)


def audit_rockfall() -> None:
    fx = _new_fixture()
    fx.actor.battle_runtime_b12 = 1600
    fx.actor.unit_soldiers = 1600
    fx.actor_unit.soldiers = 1600
    fx.actor.battle_runtime_unit_type_code = 0x0A
    fx.actor_unit.battle_runtime_unit_type_code = 0x0A
    fx.actor_unit.unit_type = 0x0A
    low = _low_layer(fx.battle)
    first = gba_battle_project_neighbor(low, int(fx.actor_unit.x), int(fx.actor_unit.y), 4, mode=1)
    second = gba_battle_project_neighbor(low, int(first["x"]), int(first["y"]), 4, mode=1)
    if not bool(first.get("ok", False)) or not bool(second.get("ok", False)):
        raise AssertionError(f"rockfall branch1 fixture projection failed: {first} {second}")
    _place_unit(fx.state, fx.target, fx.target_unit, int(second["x"]), int(second["y"]), troops=700, unit_type=1)
    _set_low_tag(fx.battle, int(first["x"]), int(first["y"]), 0x0C)
    before_troops = _troops(fx.target_unit)
    before_cost = _cost(fx.actor)
    record = gba_battle_rockfall_shell(
        fx.state,
        int(fx.actor.id),
        target_x=int(first["x"]),
        target_y=int(first["y"]),
    )
    _assert_record_ok("rockfall", record)
    if int(record.get("branch_value", 0) or 0) != 1:
        raise AssertionError(f"rockfall branch1 fixture did not use branch-value 1\n{record}")
    _assert_target_lost_troops("rockfall", fx.target_unit, before_troops)
    _assert_cost_increased("rockfall", fx.actor, before_cost)

    branch2 = _new_fixture()
    branch2.battle.terrain_mode_flag = 1
    branch2.actor.battle_runtime_b12 = 1600
    branch2.actor.unit_soldiers = 1600
    branch2.actor_unit.soldiers = 1600
    branch2.actor.battle_runtime_unit_type_code = 3
    branch2.actor_unit.battle_runtime_unit_type_code = 3
    branch2.actor_unit.unit_type = 3
    low2 = _low_layer(branch2.battle)
    first2 = gba_battle_project_neighbor(low2, int(branch2.actor_unit.x), int(branch2.actor_unit.y), 4, mode=0)
    second2 = gba_battle_project_neighbor(low2, int(first2["x"]), int(first2["y"]), 4, mode=0)
    if not bool(first2.get("ok", False)) or not bool(second2.get("ok", False)):
        raise AssertionError(f"rockfall branch2 fixture projection failed: {first2} {second2}")
    _place_unit(branch2.state, branch2.target, branch2.target_unit, int(second2["x"]), int(second2["y"]), troops=700, unit_type=1)
    _set_low_tag(branch2.battle, int(first2["x"]), int(first2["y"]), 3)
    _set_low_tag(branch2.battle, int(second2["x"]), int(second2["y"]), 3)
    _set_high_metric(branch2.battle, int(branch2.actor_unit.x), int(branch2.actor_unit.y), 3)
    _set_high_metric(branch2.battle, int(first2["x"]), int(first2["y"]), 2)
    _set_high_metric(branch2.battle, int(second2["x"]), int(second2["y"]), 1)
    availability = gba_battle_rockfall_availability(branch2.state, int(branch2.actor.id))
    if tuple(int(v) for v in tuple(availability.get("dir_scratch", ()) or ()))[:6].count(2) <= 0:
        raise AssertionError(f"rockfall branch2 did not write branch-value 2 scratch\n{availability}")
    branch2_before = _troops(branch2.target_unit)
    branch2_record = gba_battle_rockfall_shell(
        branch2.state,
        int(branch2.actor.id),
        target_x=int(first2["x"]),
        target_y=int(first2["y"]),
    )
    _assert_record_ok("rockfall branch2", branch2_record)
    if int(branch2_record.get("branch_value", 0) or 0) != 2:
        raise AssertionError(f"rockfall branch2 fixture did not use branch-value 2\n{branch2_record}")
    _assert_target_lost_troops("rockfall branch2", branch2.target_unit, branch2_before)

    low = _new_fixture()
    low.actor.battle_runtime_b12 = 999
    low.actor_unit.soldiers = 999
    blocked = gba_battle_rockfall_availability(low.state, int(low.actor.id))
    if bool(blocked.get("allowed", True)) or str(blocked.get("reason", "")) != "runtime_b12_le_0x03e7":
        raise AssertionError(f"rockfall ignored runtime-B +0x12 troop gate\n{blocked}")


def audit_duel() -> None:
    fx = _new_fixture()
    before_cost = _cost(fx.actor)
    record = gba_battle_duel_challenge_shell(fx.state, int(fx.actor.id), target_id=int(fx.target.id))
    _assert_record_ok("duel", record)
    _assert_cost_increased("duel", fx.actor, before_cost)


def audit_weather_change() -> None:
    fx = _new_fixture()
    fx.battle.battle_strategy_force_success_gate_0200fd60 = 1
    before_cost = _cost(fx.actor)
    before_weather = int(getattr(fx.battle, "weather", 0))
    cmd_gba_battle_weather_change(fx.state, int(fx.actor.id), 3)
    after_weather = int(getattr(fx.battle, "weather", 0))
    if after_weather == before_weather:
        raise AssertionError("weather change did not update battle weather")
    _assert_cost_increased("weather change", fx.actor, before_cost)


def audit_wind_change() -> None:
    fx = _new_fixture()
    fx.battle.battle_strategy_force_success_gate_0200fd60 = 1
    fx.battle.wind_direction = 0
    fx.battle.wind_state = 1
    before_cost = _cost(fx.actor)
    before_wind = (int(getattr(fx.battle, "wind_direction", 0)), int(getattr(fx.battle, "wind_state", 2)))
    cmd_gba_battle_wind_change(fx.state, int(fx.actor.id), 3)
    after_wind = (int(getattr(fx.battle, "wind_direction", 0)), int(getattr(fx.battle, "wind_state", 2)))
    if after_wind == before_wind:
        raise AssertionError("wind change did not update battle wind")
    _assert_cost_increased("wind change", fx.actor, before_cost)


def audit_initial_environment_seed_0804d1d4() -> None:
    fx = _new_fixture()
    city_work = bytearray(getattr(fx.battle, "gba_current_city_work_raw", b""))
    battle_work = bytearray(getattr(fx.battle, "gba_current_battle_work_raw", b""))
    if len(city_work) != 0x64 or len(battle_work) != 0x1F8:
        raise AssertionError("initial-environment fixture raw work is not exact-sized")

    city_work[GBA_BATTLE_WEATHER_OFFSET] = 4
    city_work[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET] = (GBA_BATTLE_LOCK_WEATHER_BIT | GBA_BATTLE_LOCK_WIND_BIT) & 0xFF
    city_work[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET + 1] = ((GBA_BATTLE_LOCK_WEATHER_BIT | GBA_BATTLE_LOCK_WIND_BIT) >> 8) & 0xFF
    city_work[0x0E] = 7
    city_work[0x0F] = 9
    battle_work[GBA_BATTLE_WIND_DIR_OFFSET] = 5
    battle_work[GBA_BATTLE_WIND_STATE_OFFSET] = 1
    battle_work[0x07] = 0xA5
    fx.state.runtime_flags_02013500 = int(getattr(fx.state, "runtime_flags_02013500", 0)) & ~GBA_BATTLE_RUNTIME_FLAG_PRESERVE_INITIAL_WEATHER
    cleared = battle_initial_environment_seed(
        fx.state,
        fx.battle,
        bytes(city_work),
        bytes(battle_work),
        target_city_id=int(getattr(fx.battle, "current_battle_city_id", -1)),
        source="battle_gameplay_audit_clear",
    )
    if cleared.get("initial_weather_seed_addr") != 0x0804D1D4:
        raise AssertionError("initial seed addr mismatch")
    if cleared.get("new_weather") != 0 or cleared.get("weather_cleared_by_0x0804D1D4") is not True:
        raise AssertionError(f"0x0804D1D4 did not clear weather without preserve flag: {cleared}")
    if bool(cleared.get("preserve_weather")) or bool(cleared.get("initial_weather_seed_pending")):
        raise AssertionError(f"clear branch preserve/pending flags wrong: {cleared}")
    raw_after = bytes(cleared.get("current_city_work_raw", b""))
    if raw_after[GBA_BATTLE_WEATHER_OFFSET] != 0:
        raise AssertionError("current-city-work weather byte was not cleared")
    flags_after = raw_after[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET] | (raw_after[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET + 1] << 8)
    if flags_after != (GBA_BATTLE_LOCK_WEATHER_BIT | GBA_BATTLE_LOCK_WIND_BIT):
        raise AssertionError("0x0804D1D4 changed lock flags")
    if raw_after[0x0E:0x10] != bytes((7, 9)):
        raise AssertionError("0x0804D1D4 changed lock counters")
    if bytes(cleared.get("current_battle_work_raw", b"")) != bytes(battle_work):
        raise AssertionError("0x0804D1D4 changed current-battle wind/target/result work")
    if tuple(cleared.get("rng_calls", ()) or ()):
        raise AssertionError("0x0804D1D4 consumed RNG before 0x0804AA38")
    if int(getattr(fx.battle, "weather", -1)) != 0:
        raise AssertionError("BattleState weather was not cleared")

    city_work[GBA_BATTLE_WEATHER_OFFSET] = 3
    city_work[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET] = GBA_BATTLE_LOCK_WEATHER_BIT & 0xFF
    city_work[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET + 1] = (GBA_BATTLE_LOCK_WEATHER_BIT >> 8) & 0xFF
    fx.state.runtime_flags_02013500 = int(getattr(fx.state, "runtime_flags_02013500", 0)) | GBA_BATTLE_RUNTIME_FLAG_PRESERVE_INITIAL_WEATHER
    preserved = battle_initial_environment_seed(
        fx.state,
        fx.battle,
        bytes(city_work),
        bytes(battle_work),
        target_city_id=int(getattr(fx.battle, "current_battle_city_id", -1)),
        source="battle_gameplay_audit_preserve",
    )
    if preserved.get("new_weather") != 3 or preserved.get("weather_cleared_by_0x0804D1D4") is not False:
        raise AssertionError(f"0x0804D1D4 preserve branch did not keep weather: {preserved}")
    if preserved.get("preserve_weather") is not True:
        raise AssertionError("preserve flag was not recorded")
    if bool(preserved.get("initial_weather_seed_pending")):
        raise AssertionError("initial weather seed still marked pending")
    raw_preserved = bytes(preserved.get("current_city_work_raw", b""))
    if raw_preserved[GBA_BATTLE_WEATHER_OFFSET] != 3:
        raise AssertionError("current-city-work weather byte was not preserved")
    flags_preserved = raw_preserved[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET] | (raw_preserved[GBA_BATTLE_ENV_LOCK_FLAGS_OFFSET + 1] << 8)
    if not flags_preserved & GBA_BATTLE_LOCK_WEATHER_BIT:
        raise AssertionError("preserve branch unexpectedly cleared weather lock bit")
    if bytes(preserved.get("current_battle_work_raw", b"")) != bytes(battle_work):
        raise AssertionError("preserve branch changed current-battle work")
    try:
        battle_initial_environment_seed(
            fx.state,
            fx.battle,
            b"",
            bytes(battle_work),
            source="battle_gameplay_audit_missing_raw",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("0x0804D1D4 synthesized a missing current-city-work block")


def audit_natural_weather_wind_drift() -> None:
    fx = _new_fixture()
    fx.battle.weather = 0
    fx.battle.weather_locked = False
    weather = commands_module.gba_battle_natural_weather_drift(fx.battle, rng_like=_SeqRng((8,)))
    if weather.get("runner_addr") != commands_module.GBA_BATTLE_NATURAL_WEATHER_ADDR:
        raise AssertionError(f"natural weather addr mismatch: {weather}")
    if weather.get("threshold_table_addr") != commands_module.GBA_BATTLE_WEATHER_TABLE_ADDR:
        raise AssertionError(f"natural weather table addr mismatch: {weather}")
    if weather.get("old_weather") != 0 or weather.get("new_weather") != 1 or weather.get("changed") is not True:
        raise AssertionError(f"natural weather drift mismatch: {weather}")
    if weather.get("visual_refresh_addr") != commands_module.GBA_BATTLE_WEATHER_VISUAL_REFRESH_ADDR:
        raise AssertionError(f"natural weather visual refresh missing: {weather}")
    if weather.get("redraw_addr") != commands_module.GBA_BATTLE_WEATHER_REDRAW_ADDR:
        raise AssertionError(f"natural weather redraw missing: {weather}")

    fx.battle.weather = 2
    fx.battle.weather_locked = True
    fx.battle.weather_lock_counter_0200f3fa = 0
    fx.battle.gba_weather_lock_counter_0200f3ec0e = 0
    weather_locked = commands_module.gba_battle_natural_weather_drift(fx.battle, rng_like=_SeqRng((99,)))
    if weather_locked.get("reason") != "weather_lock_active_not_expired":
        raise AssertionError(f"weather lock did not hold natural drift: {weather_locked}")
    if weather_locked.get("weather_lock_counter") != 1 or int(getattr(fx.battle, "weather", -1)) != 2:
        raise AssertionError(f"weather lock counter/state mismatch: {weather_locked}")
    if bool(getattr(fx.battle, "weather_locked", False)) is not True:
        raise AssertionError("weather lock unexpectedly cleared")

    fx.battle.weather = 0
    fx.battle.weather_locked = True
    fx.battle.weather_lock_counter_0200f3fa = 99
    fx.battle.gba_weather_lock_counter_0200f3ec0e = 99
    weather_unlocked = commands_module.gba_battle_natural_weather_drift(fx.battle, rng_like=_SeqRng((0, 8)))
    lock_expiry = weather_unlocked.get("lock_expiry", {})
    if not isinstance(lock_expiry, dict) or lock_expiry.get("success") is not True:
        raise AssertionError(f"weather lock expiry did not succeed: {weather_unlocked}")
    if bool(getattr(fx.battle, "weather_locked", True)):
        raise AssertionError(f"weather lock bit did not clear: {weather_unlocked}")
    if weather_unlocked.get("new_weather") != 1:
        raise AssertionError(f"weather did not drift after lock expiry: {weather_unlocked}")

    fx.battle.wind_direction = 0
    fx.battle.wind_state = 2
    fx.battle.wind_locked = False
    wind = commands_module.gba_battle_natural_wind_drift(fx.battle, rng_like=_SeqRng((4, 5)))
    if wind.get("runner_addr") != commands_module.GBA_BATTLE_NATURAL_WIND_ADDR:
        raise AssertionError(f"natural wind addr mismatch: {wind}")
    if wind.get("state_threshold_table_addr") != commands_module.GBA_BATTLE_WIND_STATE_TABLE_ADDR:
        raise AssertionError(f"natural wind state table addr mismatch: {wind}")
    if wind.get("dir_threshold_table_addr") != commands_module.GBA_BATTLE_WIND_DIR_TABLE_ADDR:
        raise AssertionError(f"natural wind dir table addr mismatch: {wind}")
    if wind.get("old_wind_state") != 2 or wind.get("new_wind_state") != 0:
        raise AssertionError(f"natural wind state drift mismatch: {wind}")
    if wind.get("old_wind_direction") != 0 or wind.get("new_wind_direction") != 1:
        raise AssertionError(f"natural wind direction drift mismatch: {wind}")
    if wind.get("visual_refresh_addr") != commands_module.GBA_BATTLE_WIND_VISUAL_REFRESH_ADDR:
        raise AssertionError(f"natural wind visual refresh missing: {wind}")
    if wind.get("redraw_addr") != commands_module.GBA_BATTLE_WIND_REDRAW_ADDR:
        raise AssertionError(f"natural wind redraw missing: {wind}")

    fx.battle.wind_direction = 3
    fx.battle.wind_state = 1
    fx.battle.wind_locked = True
    fx.battle.wind_lock_counter_0200f3fb = 0
    fx.battle.gba_wind_lock_counter_0200f3ec0f = 0
    wind_locked = commands_module.gba_battle_natural_wind_drift(fx.battle, rng_like=_SeqRng((99,)))
    if wind_locked.get("reason") != "wind_lock_active_not_expired":
        raise AssertionError(f"wind lock did not hold natural drift: {wind_locked}")
    if wind_locked.get("wind_lock_counter") != 1:
        raise AssertionError(f"wind lock counter mismatch: {wind_locked}")
    if bool(getattr(fx.battle, "wind_locked", False)) is not True:
        raise AssertionError("wind lock unexpectedly cleared")

    priority = commands_module.gba_battle_direction_priority_for_wind(1, 0)
    expected_row = tuple(commands_module.GBA_BATTLE_DIRECTION_PRIORITY_ATLAS[2])
    if tuple(priority.get("row", ())) != expected_row or priority.get("row_index") != 2:
        raise AssertionError(f"wind direction priority row mismatch: {priority}")
    calm_priority = commands_module.gba_battle_direction_priority_for_wind(4, 2)
    if tuple(calm_priority.get("row", ())) != tuple(commands_module.GBA_BATTLE_DIRECTION_PRIORITY_ATLAS[0]):
        raise AssertionError(f"calm wind priority row mismatch: {calm_priority}")


def audit_end_round_status_decay() -> None:
    fx = _new_fixture()
    fx.target.battle_status_flags = int(getattr(fx.target, "battle_status_flags", 0)) | GBA_BATTLE_CONFUSION_STATUS_BIT
    fx.target_unit.battle_status_flags = int(getattr(fx.target_unit, "battle_status_flags", 0)) | GBA_BATTLE_CONFUSION_STATUS_BIT
    fx.target.is_confused = True
    fx.target_unit.is_confused = True
    fx.target.battle_runtime_b14 = 0
    fx.target.battle_runtime_b15 = 0
    fx.target.intelligence = 0
    before_status = int(getattr(fx.target, "battle_status_flags", 0))
    before_b15 = int(getattr(fx.target, "battle_runtime_b15", 0))
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_status_decay", {})
    if int(record.get("event_count", 0) or 0) <= 0:
        raise AssertionError(f"end round did not run status decay\n{output}")
    if t("battle.result.status_decay", count=int(record.get("event_count", 0) or 0)) not in output:
        raise AssertionError(f"end round status decay output missing\n{output}")
    after_status = int(getattr(fx.target, "battle_status_flags", 0))
    after_b15 = int(getattr(fx.target, "battle_runtime_b15", 0))
    if after_status == before_status and after_b15 > before_b15:
        raise AssertionError(f"status decay increased runtime-B +0x15 instead of subtracting\n{record}\n{output}")
    event = dict(tuple(record.get("events", ()) or ())[0])
    if after_status == before_status and int(event.get("runtime_b15_subtract", 0)) <= 0:
        raise AssertionError(f"status decay omitted exact 0x0805AFA8 subtract trace\n{record}\n{output}")


def audit_end_round_enemy_action_log() -> None:
    fx = _new_fixture()
    output = cmd_gba_battle_end_round(fx.state, [int(fx.battle.attacker_force_id)])
    record = getattr(fx.state, "gba_last_battle_scene_loop", {})
    runtime_orders = dict(getattr(fx.battle, "round_runtime_mode_orders", {}) or {})
    round_trace = dict(runtime_orders.get(1, {}) or {})
    set_turn = dict(round_trace.get("set_turn_table", {}) or {})
    if int(set_turn.get("builder_addr", 0)) != battle_loop_module.GBA_BATTLE_TURN_TABLE_BUILDER_ADDR:
        raise AssertionError(f"end round did not enter exact SET_TURNTBL\n{round_trace}\n{output}")
    if tuple(round_trace.get("terminated_mode_order", ()) or ())[-1:] != (0xFF,):
        raise AssertionError(f"end round mode order has no 0xFF terminator\n{round_trace}\n{output}")
    mode_runs = tuple(dict(row) for row in tuple(round_trace.get("mode_runs", ()) or ()) if isinstance(row, dict))
    if not any(int(row.get("runner_addr", 0)) == battle_loop_module.GBA_BATTLE_CURRENT_MODE_AUTO_RUNNER_ADDR for row in mode_runs):
        raise AssertionError(f"end round did not enter 0x08023780 current-mode runner\n{round_trace}\n{output}")
    for row in mode_runs:
        recovery = dict(row.get("taiki_kaifuku_0804c990", {}) or {})
        fire = dict(row.get("taiki_fire_0804cb40", {}) or {})
        result_conversion = dict(row.get("result_conversion_0804ae20", {}) or {})
        if int(recovery.get("runner_addr", 0)) != battle_loop_module.GBA_BATTLE_TAIKI_KAIFUKU_ADDR:
            raise AssertionError(f"end round omitted TAIKI_KAIFUKU after one mode run\n{row}")
        if int(fire.get("runner_addr", 0)) != battle_loop_module.GBA_BATTLE_TAIKI_FIRE_ADDR:
            raise AssertionError(f"end round omitted TAIKI_FIRE after one mode run\n{row}")
        if (
            int(result_conversion.get("converter_addr", 0))
            != battle_loop_module.GBA_BATTLE_RESULT_CONVERSION_ADDR
            or int(result_conversion.get("return_value", -1)) != 0
        ):
            raise AssertionError(f"end round omitted executable 0x0804AE20 conversion\n{row}")
    if tuple(round_trace.get("order", ()) or ()) != tuple(getattr(fx.battle, "turn_order", ()) or ()):
        raise AssertionError(f"end round flat execution order is not the recorded mode-run order\n{round_trace}")
    actions = tuple(dict(action) for action in tuple(record.get("actions", ()) or ()) if isinstance(action, dict))
    if int(record.get("action_count", 0) or 0) <= 0 or not actions:
        raise AssertionError(f"end round enemy phase did not record actions\n{record}\n{output}")
    gba_ai_actions = [
        action for action in actions
        if int(action.get("side", -1)) == 1
        and isinstance(action.get("detail"), dict)
        and int(action["detail"].get("gba_strategy_ladder_addr", 0) or 0) > 0
    ]
    if not gba_ai_actions:
        raise AssertionError(f"end round enemy phase did not record a GBA battle AI action\n{record}\n{output}")
    if not any(int(action.get("actor_id", -1)) == int(fx.target.id) for action in gba_ai_actions):
        raise AssertionError(f"end round enemy phase action did not come from defender fixture\n{record}\n{output}")
    if not any(int(action.get("target_id", -1)) == int(fx.actor.id) for action in gba_ai_actions):
        raise AssertionError(f"end round enemy phase action did not target player fixture\n{record}\n{output}")
    if t("battle.scene.actions_header") not in output:
        raise AssertionError(f"end round enemy action log missing visible header\n{output}")
    if str(getattr(fx.target, "name", "")) not in output or str(getattr(fx.actor, "name", "")) not in output:
        raise AssertionError(f"end round enemy action log missing officer names\n{output}")


def audit_settlement() -> None:
    fx = _new_fixture(
        attacker_count=3,
        troops_100=90,
        launch_unit_type=0,
        source_soldiers_100=500,
        target_defender_soldiers=100,
    )
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    attacker_force_id = int(fx.battle.attacker_force_id)
    source_city = fx.state.get_city(int(getattr(fx.state, "gba_last_war_src_city_id", -1)))
    target_city = fx.state.get_city(target_city_id)
    if source_city is None or target_city is None:
        raise AssertionError("battle settlement source or target city is missing")
    if not bool(getattr(fx.state, "gba_battle_scene_handoff_flag", False)):
        raise AssertionError("battle settlement fixture did not set immediate handoff flag")
    defender_force_id = int(fx.battle.defender_force_id)
    for attacker, unit in fx.attackers:
        _place_unit(fx.state, attacker, unit, int(unit.x), int(unit.y), troops=9000, unit_type=0)
    for defender, unit in fx.defenders:
        _place_unit(fx.state, defender, unit, int(unit.x), int(unit.y), troops=100, unit_type=1)
    cmd_gba_battle_resolve(fx.state)
    if fx.state.battle is not None:
        raise AssertionError("battle settlement did not clear active battle")
    if bool(getattr(fx.state, "gba_battle_scene_handoff_flag", False)):
        raise AssertionError("battle settlement did not clear immediate handoff flag")
    raw = bytes(getattr(fx.state, "gba_global_02013500_raw", b"") or b"")
    if len(raw) >= 4 and (int.from_bytes(raw[:4], "little") & 0x00020000):
        raise AssertionError("battle settlement did not sync-clear raw 0x02013500 handoff bit")
    record = getattr(fx.state, "gba_last_battle_scene_loop", {}) or {}
    if int(record.get("winner_side", -1)) != 0 or str(record.get("resolution", "")) != "attacker_victory":
        raise AssertionError(f"battle settlement did not apply 0x0804AE20 defender-ring defeat\n{record}")
    if int(target_city.force_id) != attacker_force_id:
        raise AssertionError("battle settlement did not transfer the defeated target city")
    _assert_city_payload_matches_officers(fx.state, source_city, "attacker-victory settlement source city")
    _assert_city_payload_matches_officers(fx.state, target_city, "attacker-victory settlement target city")


def audit_settlement_collapses_last_city_force() -> None:
    fx = _new_fixture(
        attacker_count=2,
        defender_count=2,
        troops_100=20,
        launch_unit_type=0,
        source_soldiers_100=500,
        target_defender_soldiers=500,
    )
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    target_city = fx.state.get_city(target_city_id)
    attacker_force_id = int(fx.battle.attacker_force_id)
    defender_force_id = int(fx.battle.defender_force_id)
    attacker_force = fx.state.get_force(attacker_force_id)
    defender_force = fx.state.get_force(defender_force_id)
    if target_city is None or attacker_force is None or defender_force is None:
        raise AssertionError("collapse settlement fixture missing city or force")

    for city in list(getattr(fx.state, "cities", []) or []):
        if int(getattr(city, "force_id", -1)) == defender_force_id and int(getattr(city, "id", -1)) != target_city_id:
            city.force_id = attacker_force_id
    defender_force.cities = [target_city_id]
    attacker_force.at_war_with = [defender_force_id]
    defender_force.at_war_with = [attacker_force_id]
    attacker_force.com_alliance_target_force_slot = defender_force_id
    attacker_force.com_attack_target_force_slot = defender_force_id
    defender_force.com_alliance_target_force_slot = attacker_force_id
    defender_force.com_attack_target_force_slot = attacker_force_id
    attacker_force.sync_com_target_slots_raw_record()
    defender_force.sync_com_target_slots_raw_record()

    for attacker, unit in fx.attackers:
        _place_unit(fx.state, attacker, unit, int(unit.x), int(unit.y), troops=9000, unit_type=0)
    for defender, unit in fx.defenders:
        _place_unit(fx.state, defender, unit, int(unit.x), int(unit.y), troops=0, unit_type=1)

    settlement = gba_battle_apply_strategic_settlement(
        fx.state,
        fx.battle,
        winner_side=0,
        source_city_id=int(getattr(fx.state, "gba_last_war_src_city_id", -1)),
        target_city_id=target_city_id,
    )
    if defender_force_id not in tuple(int(v) for v in tuple(settlement.get("collapsed_force_ids", ()) or ())):
        raise AssertionError(f"last-city capture did not report defender collapse\n{settlement}")
    if int(target_city.force_id) != attacker_force_id:
        raise AssertionError("last-city capture did not transfer target city")
    _assert_city_payload_matches_officers(fx.state, target_city, "last-city capture target city")
    if list(getattr(defender_force, "cities", []) or []):
        raise AssertionError(f"collapsed defender still has cities: {defender_force.cities}")
    if int(getattr(defender_force, "ruler_id", -2)) != -1:
        raise AssertionError(f"collapsed defender ruler not cleared: {getattr(defender_force, 'ruler_id', None)}")
    if defender_force_id in list(getattr(attacker_force, "at_war_with", []) or []):
        raise AssertionError(f"attacker still references collapsed defender war state: {attacker_force.at_war_with}")
    if int(getattr(attacker_force, "com_alliance_target_force_slot", -2)) != -1 or int(getattr(attacker_force, "com_attack_target_force_slot", -2)) != -1:
        raise AssertionError("attacker still references collapsed defender in COM target slots")
    if int(getattr(defender_force, "com_alliance_target_force_slot", -2)) != -1 or int(getattr(defender_force, "com_attack_target_force_slot", -2)) != -1:
        raise AssertionError("collapsed defender COM target slots were not cleared")
    attacker_raw = bytes(getattr(attacker_force, "gba_runtime_raw_record", b"") or b"")
    defender_raw = bytes(getattr(defender_force, "gba_runtime_raw_record", b"") or b"")
    if attacker_raw[0x08:0x0A] != b"\xFF\xFF" or defender_raw[0x08:0x0A] != b"\xFF\xFF":
        raise AssertionError("last-city collapse did not sync-clear raw force+0x08/+0x09")
    _assert_no_true_pending("settlement_collapses_last_city_force", settlement)


def audit_manual_decisive_settlement_attacker_victory() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    target_city = fx.state.get_city(target_city_id)
    if target_city is None:
        raise AssertionError("manual attacker-victory target city missing")
    attacker_force_id = int(fx.battle.attacker_force_id)
    _place_unit(fx.state, fx.actor, fx.actor_unit, int(fx.actor_unit.x), int(fx.actor_unit.y), troops=9000, unit_type=0)
    _place_unit(fx.state, fx.target, fx.target_unit, int(fx.target_unit.x), int(fx.target_unit.y), troops=1, unit_type=1)
    attack = gba_battle_local_attack_shell(fx.state, int(fx.actor.id), manual_target_id=int(fx.target.id))
    if int(attack.get("target_troops_after", 1) or 0) != 0:
        raise AssertionError(f"manual decisive attack did not defeat defender: {attack}")
    output = cmd_gba_battle_settle_if_decided(fx.state)
    if not output:
        raise AssertionError("manual decisive attacker victory did not emit settlement output")
    if fx.state.battle is not None:
        raise AssertionError(f"manual decisive attacker victory did not clear battle\n{output}")
    if bool(getattr(fx.state, "gba_battle_scene_handoff_flag", False)):
        raise AssertionError(f"manual decisive attacker victory did not clear handoff flag\n{output}")
    if int(target_city.force_id) != attacker_force_id:
        raise AssertionError(f"manual decisive attacker victory did not transfer city\n{output}")
    _assert_officer_city_index(fx.state, fx.actor, target_city_id, captured=False)


def audit_manual_decisive_settlement_defender_victory() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    target_city = fx.state.get_city(target_city_id)
    if source_city is None or target_city is None:
        raise AssertionError("manual defender-victory source or target city missing")
    defender_force_id = int(fx.battle.defender_force_id)
    _place_unit(fx.state, fx.actor, fx.actor_unit, int(fx.actor_unit.x), int(fx.actor_unit.y), troops=0, unit_type=0)
    _place_unit(fx.state, fx.target, fx.target_unit, int(fx.target_unit.x), int(fx.target_unit.y), troops=9000, unit_type=1)
    output = cmd_gba_battle_settle_if_decided(fx.state)
    if not output:
        raise AssertionError("manual decisive defender victory did not emit settlement output")
    if fx.state.battle is not None:
        raise AssertionError(f"manual decisive defender victory did not clear battle\n{output}")
    if bool(getattr(fx.state, "gba_battle_scene_handoff_flag", False)):
        raise AssertionError(f"manual decisive defender victory did not clear handoff flag\n{output}")
    if int(target_city.force_id) != defender_force_id:
        raise AssertionError(f"manual decisive defender victory changed city owner\n{output}")
    _assert_officer_city_index(fx.state, fx.actor, target_city_id, captured=True)
    if int(getattr(fx.actor, "unit_soldiers", -1)) != 0:
        raise AssertionError("manual defender-victory captured attacker did not keep zero troops")
    _assert_city_payload_matches_officers(fx.state, source_city, "manual defender-victory source city")
    _assert_city_payload_matches_officers(fx.state, target_city, "manual defender-victory target city")


def audit_retreat_attacker() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=2, troops_100=20, source_soldiers_100=500)
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    target_city = fx.state.get_city(target_city_id)
    if target_city is None:
        raise AssertionError("attacker retreat target city missing")
    attacker_force_id = int(fx.battle.attacker_force_id)
    defender_force_id = int(fx.battle.defender_force_id)
    output = cmd_gba_battle_retreat(fx.state, attacker_force_id)
    if fx.state.battle is not None:
        raise AssertionError(f"attacker retreat did not clear active battle\n{output}")
    if bool(getattr(fx.state, "gba_battle_scene_handoff_flag", False)):
        raise AssertionError(f"attacker retreat did not clear handoff flag\n{output}")
    if int(target_city.force_id) != defender_force_id:
        raise AssertionError(f"attacker retreat changed target city owner\n{output}")
    for attacker, _unit in fx.attackers:
        _assert_officer_city_index(fx.state, attacker, source_city_id, captured=False)


def audit_retreat_defender() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=2, troops_100=20, source_soldiers_100=500)
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    target_city = fx.state.get_city(target_city_id)
    if target_city is None:
        raise AssertionError("defender retreat target city missing")
    attacker_force_id = int(fx.battle.attacker_force_id)
    defender_force_id = int(fx.battle.defender_force_id)
    selector5 = battle_loop_module._battle_ai_retreat_city_candidates_080ac36c_selector5(
        fx.state,
        fx.battle,
    )
    candidate_ids = tuple(int(value) for value in tuple(selector5.get("candidate_city_ids", ()) or ()))
    if not candidate_ids:
        raise AssertionError("defender retreat fixture has no selector-5 target city")
    no_default = battle_loop_module._battle_ai_all_army_retreat_target_selector_080585c0(
        fx.state,
        fx.battle,
        fx.defenders[0][0],
    )
    if (
        int(no_default.get("selected_city_id", -1)) != 0xFF
        or str(no_default.get("reason", "")) != "explicit_target_required_no_fallback"
    ):
        raise AssertionError(f"0x080585C0 wrapper invented a default city: {no_default}")
    output = cmd_gba_battle_retreat(
        fx.state,
        defender_force_id,
        retreat_target_city_id=int(candidate_ids[0]),
    )
    if fx.state.battle is not None:
        raise AssertionError(f"defender retreat did not clear active battle\n{output}")
    if bool(getattr(fx.state, "gba_battle_scene_handoff_flag", False)):
        raise AssertionError(f"defender retreat did not clear handoff flag\n{output}")
    if int(target_city.force_id) != attacker_force_id:
        raise AssertionError(f"defender retreat did not transfer target city\n{output}")
    retreat_record = dict(getattr(fx.state, "gba_last_battle_retreat", {}) or {})
    followup = dict(retreat_record.get("retreat_followup_08058d70", {}) or {})
    if int(followup.get("followup_addr", 0) or 0) != GBA_BATTLE_ALL_ARMY_RETREAT_FOLLOWUP_ADDR:
        raise AssertionError(f"defender retreat did not record 0x08058D70 follow-up\n{retreat_record}\n{output}")
    target_selector = dict(followup.get("target_selector_080585c0", {}) or {})
    if int(target_selector.get("selector_addr", 0) or 0) != GBA_BATTLE_ALL_ARMY_RETREAT_TARGET_SELECTOR_ADDR:
        raise AssertionError(f"defender retreat did not record 0x080585C0 target selector\n{retreat_record}\n{output}")
    selected_city_id = int(followup.get("selected_city_id", -1))
    if selected_city_id < 0 or selected_city_id == 0xFF:
        raise AssertionError(f"defender retreat selected invalid retreat city\n{retreat_record}\n{output}")
    for attacker, _unit in fx.attackers:
        _assert_officer_city_index(fx.state, attacker, target_city_id, captured=False)


def audit_retreat_pursuit_post_message() -> None:
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    actor, actor_unit = fx.defenders[0]
    pursuer, pursuer_unit = fx.attackers[0]
    _place_unit(fx.state, actor, actor_unit, 5, 5, troops=2000, unit_type=0)
    _place_unit(fx.state, pursuer, pursuer_unit, 6, 5, troops=2000, unit_type=0)
    actor.martial = 100
    actor.intelligence = 100
    actor.battle_runtime_b14 = 0
    actor.battle_runtime_b15 = 0
    actor.linked_root_officer_id = int(actor.id)
    actor.linked_next_officer_id = -1
    actor_unit.linked_root_officer_id = int(actor.id)
    actor_unit.linked_next_officer_id = -1
    fx.state.active_force_id = int(fx.battle.attacker_force_id)
    current_city = fx.state.get_city(int(getattr(fx.battle, "current_battle_city_id", -1)))
    if current_city is None:
        raise AssertionError("pursuit fixture current city missing")
    targets = [int(cid) for cid in list(getattr(current_city, "connected_cities", []) or []) if fx.state.get_city(int(cid)) is not None]
    if not targets:
        raise AssertionError("pursuit fixture has no retreat target city")
    target_city_id = int(targets[0])
    target_city = fx.state.get_city(target_city_id)
    if target_city is None:
        raise AssertionError("pursuit fixture target city missing")
    pursuit_city_table = bytearray(bytes(fx.state.gba_city_runtime_table_raw))
    pursuit_target_record = bytes(target_city.gba_runtime_raw_record)
    pursuit_city_table[
        target_city_id * 0x5C:(target_city_id + 1) * 0x5C
    ] = pursuit_target_record
    fx.state.gba_city_runtime_table_raw = bytes(pursuit_city_table)
    target_food_before = int.from_bytes(
        pursuit_target_record[0x14:0x16],
        "little",
    )
    pursuit_food = 321
    battle_loop_module.gba_battle_side_local_food_setter(
        fx.state,
        1,
        pursuit_food,
    )
    pursuit_runtime_b = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
    pursuit_start = (int(actor.id) - 1) * 0x1C
    pursuit_record = bytearray(
        pursuit_runtime_b[pursuit_start:pursuit_start + 0x1C]
    )
    pursuit_record[0x12:0x14] = int(actor_unit.soldiers).to_bytes(2, "little")
    pursuit_record[0x14] = int(actor.battle_runtime_b14) & 0xFF
    pursuit_record[0x15] = int(actor.battle_runtime_b15) & 0xFF
    pursuit_flags = int.from_bytes(pursuit_record[0x1A:0x1C], "little") | 0x0060
    pursuit_record[0x1A:0x1C] = pursuit_flags.to_bytes(2, "little")
    pursuit_runtime_b[pursuit_start:pursuit_start + 0x1C] = pursuit_record
    fx.state.gba_officer_runtime_b_table_raw = bytes(pursuit_runtime_b)
    actor.gba_runtime_b_raw_record = bytes(pursuit_record)
    actor.battle_runtime_flags1a = pursuit_flags
    actor_unit.battle_runtime_flags1a = pursuit_flags
    before = int(getattr(actor_unit, "soldiers", 0))
    result = _battle_ai_move_officer_to_city_0805746c(
        fx.state,
        actor,
        target_city_id,
        battle=fx.battle,
        flag=1,
    )
    if int(result.get("apply_addr", 0) or 0) != GBA_BATTLE_RETREAT_OFFICER_CITY_APPLY_ADDR:
        raise AssertionError(f"pursuit retreat did not use 0x0805746C\n{result}")
    pursuit = dict(result.get("pursuit_scan_0805746c", {}) or {})
    supply = dict(pursuit.get("supply_transfer_08057130", {}) or {})
    damage = dict(pursuit.get("damage_080571c8", {}) or {})
    actor_runtime_after = bytes(actor.gba_runtime_b_raw_record)
    runtime_table_after = bytes(fx.state.gba_officer_runtime_b_table_raw)
    target_record_after = bytes(target_city.gba_runtime_raw_record)
    target_table_after = bytes(fx.state.gba_city_runtime_table_raw)[
        target_city_id * 0x5C:(target_city_id + 1) * 0x5C
    ]
    expected_target_food = min(50000, target_food_before + pursuit_food)
    if (
        int(supply.get("supply_transfer_addr", 0))
        != GBA_BATTLE_RETREAT_PURSUIT_SUPPLY_TRANSFER_ADDR
        or not bool(supply.get("conditions_met", False))
        or int(supply.get("food_transferred", -1)) != pursuit_food
        or int(
            battle_loop_module.gba_battle_side_local_food_getter(
                fx.state,
                1,
            )["value"]
        ) != 0
        or int.from_bytes(
            bytes(fx.battle.gba_current_city_work_raw)[0x30:0x32],
            "little",
        ) != 0
        or bytes(fx.state.gba_last_battle_current_city_work)
        != bytes(fx.battle.gba_current_city_work_raw)
        or int.from_bytes(target_record_after[0x14:0x16], "little")
        != expected_target_food
        or target_table_after != target_record_after
        or int.from_bytes(actor_runtime_after[0x1A:0x1C], "little") & 0x0040
        or int(actor.battle_runtime_flags1a) & 0x0040
        or int(actor_unit.battle_runtime_flags1a) & 0x0040
        or runtime_table_after[pursuit_start:pursuit_start + 0x1C]
        != actor_runtime_after
        or not dict(supply.get("target_city_food_add_080a86a4", {}) or {})
        or not dict(supply.get("supply_carry_write_0805c08c", {}) or {})
    ):
        raise AssertionError(f"pursuit supply raw writeback mismatch\n{result}")
    if int(damage.get("damage_addr", 0) or 0) != GBA_BATTLE_RETREAT_PURSUIT_DAMAGE_APPLY_ADDR:
        raise AssertionError(f"pursuit damage did not record 0x080571C8\n{result}")
    if int(damage.get("loss", 0) or 0) <= 0:
        raise AssertionError(f"pursuit damage did not inflict loss\n{result}")
    if int(getattr(actor_unit, "soldiers", 0)) >= before:
        raise AssertionError(f"pursuit damage did not reduce troops {before}->{getattr(actor_unit, 'soldiers', 0)}\n{result}")
    if (
        int.from_bytes(actor_runtime_after[0x12:0x14], "little")
        != int(getattr(actor_unit, "soldiers", -1))
        or int.from_bytes(actor_runtime_after[0x12:0x14], "little")
        != int(getattr(actor, "battle_runtime_b12", -1))
        or not bool(damage.get("runtime_b_record_table_synced", False))
        or not tuple(damage.get("runtime_b_changed_offsets", ()) or ())
    ):
        raise AssertionError(f"pursuit damage raw writeback mismatch\n{result}")
    message = dict(pursuit.get("post_message", {}) or {})
    if int(message.get("string_table_addr", 0) or 0) != GBA_BATTLE_RETREAT_STRING_TABLE_ADDR:
        raise AssertionError(f"pursuit message did not use 0x081E4A60 table\n{result}")
    if int(message.get("text_ptr", 0) or 0) != GBA_BATTLE_RETREAT_PURSUIT_INFLICTED_TEXT_PTR:
        raise AssertionError(f"pursuit message did not select inflicted text pointer\n{result}")
    if bool(result.get("native_pursuit_post_message_pending", True)):
        raise AssertionError(f"pursuit post-message still marked pending\n{result}")


def _city_ids_containing_officer(state: Any, officer_id: int) -> list[int]:
    out: list[int] = []
    for city in list(getattr(state, "cities", []) or []):
        if int(officer_id) in [int(v) for v in list(getattr(city, "stationed_officers", []) or [])]:
            out.append(int(getattr(city, "id", -1)))
    return out


def _assert_officer_city_index(state: Any, officer: Any, expected_city_id: int, *, captured: bool | None = None) -> None:
    oid = int(getattr(officer, "id", -1))
    if int(getattr(officer, "city_id", -1)) != int(expected_city_id):
        raise AssertionError(f"officer {oid} city_id {getattr(officer, 'city_id', None)} != {expected_city_id}")
    city_ids = _city_ids_containing_officer(state, oid)
    if city_ids != [int(expected_city_id)]:
        raise AssertionError(f"officer {oid} appears in city lists {city_ids}, expected only {expected_city_id}")
    if captured is not None and bool(getattr(officer, "is_captured", False)) != bool(captured):
        raise AssertionError(f"officer {oid} captured={getattr(officer, 'is_captured', None)} expected {captured}")


def audit_settlement_attacker_victory_participant_lists() -> None:
    fx = _new_fixture(
        attacker_count=3,
        defender_count=2,
        troops_100=20,
        launch_unit_type=0,
        source_soldiers_100=500,
        target_defender_soldiers=500,
    )
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    target_city = fx.state.get_city(target_city_id)
    if source_city is None or target_city is None:
        raise AssertionError("attacker-victory settlement fixture cities missing")

    for idx, (attacker, unit) in enumerate(fx.attackers):
        troops = 9000 if idx < 2 else 0
        _place_unit(fx.state, attacker, unit, int(unit.x), int(unit.y), troops=troops, unit_type=0)
    for defender, unit in fx.defenders:
        _place_unit(fx.state, defender, unit, int(unit.x), int(unit.y), troops=0, unit_type=1)

    settlement = gba_battle_apply_strategic_settlement(
        fx.state,
        fx.battle,
        winner_side=0,
        source_city_id=source_city_id,
        target_city_id=target_city_id,
    )
    if not bool(settlement.get("city_owner_changed", False)):
        raise AssertionError(f"attacker-victory settlement did not change owner: {settlement}")
    attacker_force_id = int(fx.battle.attacker_force_id)
    if int(target_city.force_id) != attacker_force_id:
        raise AssertionError("attacker-victory settlement did not transfer target city")
    for attacker, _unit in fx.attackers:
        _assert_officer_city_index(fx.state, attacker, target_city_id, captured=False)
        if int(getattr(attacker, "force_id", -1)) != attacker_force_id:
            raise AssertionError(f"attacker {attacker.id} force changed after victory")
    for defender, _unit in fx.defenders:
        _assert_officer_city_index(fx.state, defender, target_city_id, captured=True)
    if int(getattr(fx.attackers[-1][0], "unit_soldiers", -1)) != 0:
        raise AssertionError("defeated attacker did not keep final zero troops after victory")


def audit_settlement_defender_victory_participant_lists() -> None:
    fx = _new_fixture(
        attacker_count=2,
        defender_count=2,
        troops_100=20,
        launch_unit_type=0,
        source_soldiers_100=500,
        target_defender_soldiers=500,
    )
    source_city_id = int(getattr(fx.state, "gba_last_war_src_city_id", -1))
    target_city_id = int(getattr(fx.state, "gba_last_war_target_city_id", -1))
    source_city = fx.state.get_city(source_city_id)
    target_city = fx.state.get_city(target_city_id)
    if source_city is None or target_city is None:
        raise AssertionError("defender-victory settlement fixture cities missing")
    defender_force_id = int(fx.battle.defender_force_id)

    _place_unit(fx.state, fx.attackers[0][0], fx.attackers[0][1], int(fx.attackers[0][1].x), int(fx.attackers[0][1].y), troops=500, unit_type=0)
    _place_unit(fx.state, fx.attackers[1][0], fx.attackers[1][1], int(fx.attackers[1][1].x), int(fx.attackers[1][1].y), troops=0, unit_type=0)
    for defender, unit in fx.defenders:
        _place_unit(fx.state, defender, unit, int(unit.x), int(unit.y), troops=9000, unit_type=1)

    settlement = gba_battle_apply_strategic_settlement(
        fx.state,
        fx.battle,
        winner_side=1,
        source_city_id=source_city_id,
        target_city_id=target_city_id,
    )
    if bool(settlement.get("city_owner_changed", False)):
        raise AssertionError(f"defender-victory settlement changed owner unexpectedly: {settlement}")
    if int(target_city.force_id) != defender_force_id:
        raise AssertionError("defender-victory settlement changed target city force")

    surviving_attacker, defeated_attacker = fx.attackers[0][0], fx.attackers[1][0]
    _assert_officer_city_index(fx.state, surviving_attacker, source_city_id, captured=False)
    _assert_officer_city_index(fx.state, defeated_attacker, target_city_id, captured=True)
    if int(getattr(defeated_attacker, "unit_soldiers", -1)) != 0:
        raise AssertionError("captured defeated attacker did not keep final zero troops")
    for defender, _unit in fx.defenders:
        _assert_officer_city_index(fx.state, defender, target_city_id, captured=False)


def audit_deployment_passable_cells() -> None:
    path = ROOT / assets.GBA_CSV_ASSET_DIR_NAME / "battle_terrain_layers.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            low_layer = bytes.fromhex(row["low_hex"])
            if len(low_layer) != GBA_BATTLE_CELL_COUNT:
                raise AssertionError(f"terrain layer has {len(low_layer)} cells: {row}")
            for side in (0, 1):
                occupied: set[tuple[int, int]] = set()
                for slot in range(GBA_BATTLE_SIDE_SLOT_CAPACITY):
                    preferred = gba_battle_default_deploy_xy(slot, side)
                    x, y = _terrain_deploy_xy(low_layer, preferred[0], preferred[1], side, occupied)
                    if (x, y) in occupied:
                        raise AssertionError(f"duplicate deploy cell {(x, y)} for side {side}: {row}")
                    if gba_battle_cell_blocked(low_layer, x, y):
                        raise AssertionError(f"blocked deploy cell {(x, y)} for side {side}: {row}")
                    occupied.add((x, y))


def audit_deployment_special_probe_0804db74() -> None:
    fx = _new_fixture(attacker_count=2, defender_count=1)
    root = fx.attackers[0][0]
    helper = fx.attackers[1][0]
    root.linked_member_officer_ids = [int(helper.id)]
    root.linked_root_officer_id = int(root.id)
    helper.linked_root_officer_id = int(root.id)
    helper.linked_next_officer_id = -1
    mode_rows = {0: [(root, {"battle_class": 0})]}

    root.gba_runtime_a_capability_flags = 0
    helper.gba_runtime_a_capability_flags = 0
    fx.battle.battle_strategy_force_success_gate_0200fd60 = 0
    probe = _battle_deploy_special_probe_080481d0_from_plans(fx.state, fx.battle, mode_rows, 0)
    if bool(probe.get("value", False)):
        raise AssertionError(f"0x0804DB74 probe accepted without bit17 or force gate: {probe}")

    helper.gba_runtime_a_capability_flags = 1 << GBA_BATTLE_DEPLOY_SPECIAL_CAPABILITY_BIT
    probe = _battle_deploy_special_probe_080481d0_from_plans(fx.state, fx.battle, mode_rows, 0)
    if not bool(probe.get("value", False)) or tuple(probe.get("capable_member_ids", ())) != (int(helper.id),):
        raise AssertionError(f"0x0804DB74 probe did not select linked helper bit17: {probe}")

    helper.gba_runtime_a_capability_flags = 0
    fx.battle.battle_strategy_force_success_gate_0200fd60 = 1
    probe = _battle_deploy_special_probe_080481d0_from_plans(fx.state, fx.battle, mode_rows, 0)
    ids = tuple(int(v) for v in tuple(probe.get("capable_member_ids", ()) or ()))
    if not bool(probe.get("value", False)) or ids != (int(root.id), int(helper.id)):
        raise AssertionError(f"0x0804DB74 probe did not honor 0x0200FD60 force gate: {probe}")


def audit_linked_root_triplet_materialization() -> None:
    _reset_rng()
    set_language("chs")
    state = build_scenario(2)
    apply_language_to_state(state, "chs")
    force = state.get_force(1)
    source_city = state.get_city(22)
    target_city = state.get_city(23)
    officers = [
        officer for officer in state.get_city_officers(source_city.id)
        if officer.is_alive and not officer.is_captured
    ][:3]
    if len(officers) != 3:
        raise AssertionError("linked-root audit needs three source officers")
    ids = [int(officer.id) for officer in officers]
    source_city.draft_pool = max(int(getattr(source_city, "draft_pool", 0)), 90)
    for officer in officers:
        officer.unit_soldiers = max(3000, int(getattr(officer, "unit_soldiers", 0)))
        officer.gba_runtime_a_capability_flags = 0
        officer.skill_taunt = False
    officers[1].skill_taunt = True

    launch = gba_war_launch_apply(
        state,
        force,
        source_city,
        target_city,
        ids,
        unit_rows=[{"officer_ids": ids, "unit_type": 0, "troops_100": 20}],
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
    )
    if not bool(launch.get("battle_scene_ready", False)):
        raise AssertionError(f"linked-root triplet launch failed: {launch}")
    packet_triplet = tuple(tuple(row) for row in tuple(launch.get("packet", {}).get("officer_triplets", ()) or ()))
    if not packet_triplet or packet_triplet[0] != tuple(ids):
        raise AssertionError(f"war packet did not preserve GBA row triplet {ids}: {packet_triplet}")

    battle = state.battle
    attacker_units = [
        unit for unit in list(getattr(battle, "units", []) or [])
        if int(getattr(unit, "force_id", -1)) == int(getattr(battle, "attacker_force_id", -2))
    ]
    if len(attacker_units) != 1:
        raise AssertionError(f"triplet row should materialize as one visible attacker unit: {attacker_units}")
    unit = attacker_units[0]
    if int(getattr(unit, "officer_id", -1)) != ids[0]:
        raise AssertionError(f"visible unit is not row leader: {unit}")
    if tuple(int(v) for v in list(getattr(unit, "linked_member_officer_ids", []) or [])) != tuple(ids[1:]):
        raise AssertionError(f"BattleUnit did not mirror linked members: {unit}")

    expected_next = {ids[0]: ids[1], ids[1]: ids[2], ids[2]: -1}
    for oid in ids:
        officer = state.get_officer(oid)
        if int(getattr(officer, "linked_root_officer_id", -1)) != ids[0]:
            raise AssertionError(f"officer {oid} root mismatch: {getattr(officer, 'linked_root_officer_id', None)}")
        if int(getattr(officer, "linked_next_officer_id", -1)) != expected_next[oid]:
            raise AssertionError(f"officer {oid} linked-next mismatch: {getattr(officer, 'linked_next_officer_id', None)}")
    root_flags = int(getattr(officers[0], "battle_runtime_flags1a", 0)) & 0xFFFF
    unit_flags = int(getattr(unit, "battle_runtime_flags1a", 0)) & 0xFFFF
    member_flags = tuple(
        int(getattr(officer, "battle_runtime_flags1a", 0)) & 0xFFFF
        for officer in officers[1:]
    )
    if (root_flags & 0x0008) == 0 or (unit_flags & 0x0008) == 0:
        raise AssertionError(
            f"0x08047770 did not set deployed root active-head bit: "
            f"root=0x{root_flags:04X}, unit=0x{unit_flags:04X}"
        )
    if any(flags & 0x0008 for flags in member_flags):
        raise AssertionError(f"init-work members received root-only bit 0x08: {member_flags}")
    table = bytes(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b"")
    if len(table) != 400 * 0x1C:
        raise AssertionError("0x080B81A6 triplet fixture has no runtime-B table")
    root_start = (ids[0] - 1) * 0x1C
    root_troops = int.from_bytes(table[root_start + 0x12:root_start + 0x14], "little")
    if root_troops != 2000:
        raise AssertionError(f"0x080B81A6 root troop gauge mismatch: {root_troops}")
    for member_id in ids[1:]:
        member_start = (member_id - 1) * 0x1C
        member_troops = int.from_bytes(
            table[member_start + 0x12:member_start + 0x14],
            "little",
        )
        if member_troops != 0:
            raise AssertionError(
                f"0x080B81A6 linked member {member_id} received root troop gauge {member_troops}"
            )
    if not battle_loop_module._battle_ai_linked_root_active_head_0805bd98(state, officers[0], unit):
        raise AssertionError("0x0805BD98 rejected deployed linked root")
    for member in officers[1:]:
        if not battle_loop_module._battle_ai_linked_root_active_head_0805bd98(state, member, None):
            raise AssertionError(f"0x0805BD98 member {member.id} did not inherit root bit 0x08")
    power = gba_battle_combat_power_core(state, ids[0], mode=0)
    group = dict(power.get("group_source", {}) or {})
    group_ids = tuple(int(row.get("officer_id", -1)) for row in tuple(group.get("members", ()) or ()))
    if int(power.get("officer_count", 0) or 0) != 3 or group_ids != tuple(ids):
        raise AssertionError(f"linked-root group collector did not use all row members: {power}")
    taunt = gba_battle_taunt_availability(state, ids[0])
    if tuple(int(v) for v in tuple(taunt.get("capable_member_ids", ()) or ())) != (ids[1],):
        raise AssertionError(f"skill capability collector did not select helper member only: {taunt}")


def audit_ordinary_root_terminal_exit_0805e788() -> None:
    def new_fixture(*, troops: int, supply_bit: bool = False, linked_next: bool = False):
        fx = _new_fixture(attacker_count=1, defender_count=2, troops_100=7)
        state, battle = fx.state, fx.battle
        force_head, _force_head_unit = fx.defenders[0]
        root, root_unit = fx.defenders[1]
        root_id = int(root.id)
        source_mode = 4
        destination_mode = 0

        force = state.get_force(int(root.force_id))
        if force is None:
            raise AssertionError("0x0805E788 ordinary-root fixture force missing")
        force_raw = bytearray(bytes(getattr(force, "gba_runtime_raw_record", b"") or b""))
        if len(force_raw) < 2:
            raise AssertionError("0x08009040 ordinary-root fixture force raw missing")
        force_raw[0:2] = int(force_head.id).to_bytes(2, "little")
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = int(force_head.id)

        runtime = bytearray(bytes(state.gba_officer_runtime_b_table_raw))
        if len(runtime) != 400 * 0x1C:
            raise AssertionError("0x0805E788 ordinary-root runtime-B table missing")
        start = (root_id - 1) * 0x1C
        record = bytearray(runtime[start:start + 0x1C])
        record[0x08:0x0A] = (0x0400).to_bytes(2, "little")
        record[0x0A:0x0C] = bytes((7, 6))
        record[0x0C:0x0E] = (0xFFFF).to_bytes(2, "little")
        record[0x0E:0x10] = (
            int(force_head.id) if linked_next else 0xFFFF
        ).to_bytes(2, "little")
        record[0x10:0x12] = root_id.to_bytes(2, "little")
        record[0x12:0x14] = int(troops).to_bytes(2, "little")
        record[0x14:0x19] = bytes((0x31, 0x41, 7, 9, 0x37))
        flags = ((source_mode + 1) << 8) | 0x0008
        if supply_bit:
            flags |= 0x0040
        record[0x1A:0x1C] = int(flags).to_bytes(2, "little")
        runtime[start:start + 0x1C] = record
        state.gba_officer_runtime_b_table_raw = bytes(runtime)
        root.gba_runtime_b_raw_record = bytes(record)
        root.battle_runtime_x = 7
        root.battle_runtime_y = 6
        root.battle_runtime_mode_next_officer_id = -1
        root.linked_next_officer_id = int(force_head.id) if linked_next else -1
        root.linked_root_officer_id = root_id
        root.battle_runtime_b12 = int(troops)
        root.unit_soldiers = int(troops)
        root.battle_runtime_b14 = 0x31
        root.battle_runtime_b15 = 0x41
        root.battle_runtime_b16 = 7
        root.battle_runtime_b17 = 9
        root.battle_runtime_b18 = 0x37
        root.battle_runtime_flags1a = int(flags)
        root.battle_entry_battle_class = source_mode
        root_unit.x = 7
        root_unit.y = 6
        root_unit.mode_next_officer_id = -1
        root_unit.linked_root_officer_id = root_id
        root_unit.linked_member_officer_ids = [int(force_head.id)] if linked_next else []
        root_unit.soldiers = int(troops)
        root_unit.runtime_readiness_byte = 7
        root_unit.battle_runtime_flags1a = int(flags)
        root_unit.entry_battle_class = source_mode

        current = bytearray(bytes(battle.gba_current_city_work_raw))
        for mode in range(6):
            current[mode * 2:mode * 2 + 2] = (0xFFFF).to_bytes(2, "little")
            current[0x1E + mode * 2:0x20 + mode * 2] = (0xFFFF).to_bytes(2, "little")
        current[source_mode * 2:source_mode * 2 + 2] = root_id.to_bytes(2, "little")
        battle.gba_current_city_work_raw = bytes(current)
        state.gba_last_battle_current_city_work = bytes(current)
        battle.mode_first_officers = {source_mode: root_id}
        battle.mode_next_by_officer = {root_id: -1}

        battle_raw = bytearray(bytes(battle.gba_current_battle_work_raw))
        occupancy_offset = 0x16 + (6 * 20 + 7) * 2
        battle_raw[occupancy_offset:occupancy_offset + 2] = root_id.to_bytes(2, "little")
        battle.gba_current_battle_work_raw = bytes(battle_raw)
        state.gba_last_battle_current_battle_work = bytes(battle_raw)
        return fx, root, root_unit, source_mode, destination_mode, occupancy_offset

    for troops, expected_addr in (
        (0, battle_loop_module.GBA_BATTLE_ORDINARY_ROOT_ZERO_TROOP_EXIT_ADDR),
        (3000, battle_loop_module.GBA_BATTLE_ORDINARY_ROOT_POSITIVE_TROOP_EXIT_ADDR),
    ):
        fx, root, root_unit, source_mode, destination_mode, occupancy_offset = new_fixture(
            troops=troops
        )
        state, battle = fx.state, fx.battle
        runtime_a_before = bytes(state.gba_officer_runtime_a_table_raw)
        global_before = bytes(state.gba_global_02013500_raw)
        battle_before = bytes(battle.gba_current_battle_work_raw)
        init_before = bytes(battle.battle_template_init_block)
        rng_before = int(rng.get_seed32())
        route_before = repr((
            battle.route_score_grid,
            battle.route_reverse_dir_buffer,
            battle.route_work_snapshot,
            battle.last_route_build,
        ))
        trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            state,
            battle,
            int(root.id),
            destination_mode,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
        )
        if int(trace.get("branch_addr", 0)) != int(expected_addr):
            raise AssertionError(f"0x0805E6D0 ordinary-root branch mismatch: {trace}")
        if tuple(trace.get("args", ())) != (int(root.id), destination_mode, 0, 0):
            raise AssertionError(f"0x0805E788 ordinary-root args mismatch: {trace}")
        current_after = bytes(battle.gba_current_city_work_raw)
        if int.from_bytes(current_after[source_mode * 2:source_mode * 2 + 2], "little") != 0xFFFF:
            raise AssertionError("0x0805AA40 did not empty terminal ordinary-root mode")
        if int.from_bytes(current_after[0x1E:0x20], "little") != int(root.id):
            raise AssertionError("0x0805C71C did not insert ordinary root in retired mode 0")
        raw = bytes(root.gba_runtime_b_raw_record)
        if raw[0x0A:0x0C] != b"\xFF\xFF":
            raise AssertionError("0x0805CF0C ordinary-root XY clear mismatch")
        if int.from_bytes(raw[0x0C:0x0E], "little") != 0xFFFF:
            raise AssertionError("ordinary-root retired next should remain FFFF")
        if int.from_bytes(raw[0x0E:0x10], "little") != 0xFFFF:
            raise AssertionError("ordinary-root linked next should remain FFFF")
        if int.from_bytes(raw[0x10:0x12], "little") != int(root.id):
            raise AssertionError("ordinary-root self-root identity changed")
        if raw[0x12:0x17] != bytes(5):
            raise AssertionError("ordinary-root troop/b14/b15/readiness clear mismatch")
        if raw[0x17:0x19] != bytes((9, 0x37)):
            raise AssertionError("ordinary-root +0x17/+0x18 were not preserved")
        if int.from_bytes(raw[0x1A:0x1C], "little") != ((source_mode + 1) << 8) | 0x80:
            raise AssertionError("ordinary-root flags1a exit state mismatch")
        if int.from_bytes(bytes(battle.gba_current_battle_work_raw)[occupancy_offset:occupancy_offset + 2], "little") != 0xFFFF:
            raise AssertionError("ordinary-root occupancy was not cleared under scene-active gate")
        if bytes(battle.gba_current_battle_work_raw)[8] != battle_before[8]:
            raise AssertionError("ordinary root incorrectly wrote force-head side-completion bit")
        init_after = bytes(battle.battle_template_init_block)
        if init_after == init_before or int.from_bytes(init_after[0x178:0x17A], "little") != int(root.id):
            raise AssertionError("0x0805AA40 ordinary-root init reset/sentinel missing")
        if int(root_unit.soldiers) != 0 or int(root_unit.runtime_readiness_byte) != 0:
            raise AssertionError("ordinary-root BattleUnit mirror not cleared")
        if bytes(state.gba_officer_runtime_a_table_raw) != runtime_a_before:
            raise AssertionError("ordinary-root exit changed runtime-A")
        if bytes(state.gba_global_02013500_raw) != global_before:
            raise AssertionError("ordinary-root exit changed 0x02013500 global raw")
        if int(rng.get_seed32()) != rng_before or bool(trace.get("rng_changed", True)):
            raise AssertionError("ordinary-root exit changed RNG")
        if repr((
            battle.route_score_grid,
            battle.route_reverse_dir_buffer,
            battle.route_work_snapshot,
            battle.last_route_build,
        )) != route_before or not bool(trace.get("route_work_unchanged", False)):
            raise AssertionError("ordinary-root exit changed route work")

    for failure_kind in ("supply", "linked"):
        fx, root, _unit, _source_mode, destination_mode, _occupancy = new_fixture(
            troops=3000,
            supply_bit=failure_kind == "supply",
            linked_next=failure_kind == "linked",
        )
        state, battle = fx.state, fx.battle
        before = (
            bytes(state.gba_officer_runtime_b_table_raw),
            bytes(battle.gba_current_city_work_raw),
            bytes(battle.gba_current_battle_work_raw),
            bytes(battle.battle_template_init_block),
            int(rng.get_seed32()),
        )
        try:
            battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                state,
                battle,
                int(root.id),
                destination_mode,
                scene_active_0201ce48=1,
                scene_active_0201ce70=1,
            )
        except ValueError as exc:
            expected = "0x0040" if failure_kind == "supply" else "linked member"
            if expected not in str(exc):
                raise AssertionError(f"unexpected ordinary-root strict failure: {exc}") from exc
        else:
            raise AssertionError(f"ordinary-root exit accepted excluded {failure_kind} branch")
        after = (
            bytes(state.gba_officer_runtime_b_table_raw),
            bytes(battle.gba_current_city_work_raw),
            bytes(battle.gba_current_battle_work_raw),
            bytes(battle.battle_template_init_block),
            int(rng.get_seed32()),
        )
        if after != before:
            raise AssertionError(f"ordinary-root excluded {failure_kind} branch wrote partial state")

    fx, root, root_unit, source_mode, destination_mode, _occupancy = new_fixture(troops=3000)
    selected_city = fx.state.get_city(22)
    if selected_city is None:
        raise AssertionError("0x0805746C ordinary-root integration city missing")
    seed = int(rng.get_seed32())
    integrated = battle_loop_module._battle_retreat_city_writeback_from_scan_0805746c(
        fx.state,
        fx.battle,
        root,
        root_unit,
        source_mode,
        int(selected_city.id),
        int(selected_city.force_id),
        {
            "flag_arg": 1,
            "pursuit_marker": False,
            "pressure_for_damage": 0,
            "scan_trace": (),
        },
        (int(root.id), 0xFFFF, 0xFFFF),
        (0, 0, 0),
        seed,
        seed,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    writeback = dict(integrated.get("writeback_080572a0", {}) or {})
    ordinary_rows = tuple(
        writeback.get("ordinary_root_exits_0805e788_0805e5ac_0805e618", ()) or ()
    )
    if len(ordinary_rows) != 1:
        raise AssertionError(f"0x0805746C root mark-0 did not reach ordinary apply: {integrated}")
    reverse_rows = tuple(writeback.get("reverse_execution_rows", ()) or ())
    if tuple(int(row.get("source_index", -1)) for row in reverse_rows) != (0,):
        raise AssertionError(f"0x080572A0 terminal root reverse order mismatch: {integrated}")
    action_end = dict(integrated.get("action_end_0805b044_0805c194", {}) or {})
    if int(action_end.get("before", -1)) != 7 or int(action_end.get("after", -1)) != 0:
        raise AssertionError(f"0x0805746C action-end did not precede ordinary root exit: {integrated}")
    if int.from_bytes(
        bytes(fx.battle.gba_current_city_work_raw)[source_mode * 2:source_mode * 2 + 2],
        "little",
    ) != 0xFFFF:
        raise AssertionError("0x0805746C ordinary root did not empty source mode")
    if int.from_bytes(
        bytes(fx.battle.gba_current_city_work_raw)[0x1E + destination_mode * 2:0x20 + destination_mode * 2],
        "little",
    ) != int(root.id):
        raise AssertionError("0x0805746C ordinary root did not reach retired destination mode")


def audit_same_side_non_primary_retreat_08057f54_strict() -> None:
    def new_fixture(*, with_city: bool):
        fx = _new_fixture(attacker_count=3, defender_count=1, troops_100=20)
        rows = sorted(fx.attackers, key=lambda row: int(row[0].id))
        force_head, _force_unit = rows[0]
        active, active_unit = rows[1]
        inactive, inactive_unit = rows[2]
        state, battle = fx.state, fx.battle
        active_id = int(active.id)
        inactive_id = int(inactive.id)

        force = state.get_force(int(active.force_id))
        if force is None:
            raise AssertionError("0x08057F54 fixture force missing")
        force_raw = bytearray(bytes(getattr(force, "gba_runtime_raw_record", b"") or b""))
        if len(force_raw) < 2:
            raise AssertionError("0x08009040 fixture force raw missing")
        force_raw[0:2] = int(force_head.id).to_bytes(2, "little")
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = int(force_head.id)

        runtime = bytearray(bytes(state.gba_officer_runtime_b_table_raw))
        if len(runtime) != 400 * 0x1C:
            raise AssertionError("0x08057F54 fixture runtime-B table missing")

        def shape(officer, unit, *, mode: int, mode_next: int, active_bit: bool):
            officer_id = int(officer.id)
            start = (officer_id - 1) * 0x1C
            raw = bytearray(runtime[start:start + 0x1C])
            raw[0x08:0x0A] = (0x0400).to_bytes(2, "little")
            raw[0x0A:0x0C] = bytes((int(unit.x), int(unit.y)))
            raw[0x0C:0x0E] = int(mode_next).to_bytes(2, "little")
            raw[0x0E:0x10] = (0xFFFF).to_bytes(2, "little")
            raw[0x10:0x12] = officer_id.to_bytes(2, "little")
            raw[0x12:0x14] = (3000).to_bytes(2, "little")
            raw[0x14:0x19] = bytes((0x21, 0x31, 7, 9, 0x37))
            flags = ((int(mode) + 1) << 8) | 0x0010
            if active_bit:
                flags |= 0x0008
            raw[0x1A:0x1C] = int(flags).to_bytes(2, "little")
            runtime[start:start + 0x1C] = raw
            officer.gba_runtime_b_raw_record = bytes(raw)
            officer.battle_runtime_x = int(unit.x)
            officer.battle_runtime_y = int(unit.y)
            officer.battle_runtime_mode_next_officer_id = -1 if mode_next == 0xFFFF else int(mode_next)
            officer.linked_next_officer_id = -1
            officer.linked_root_officer_id = officer_id
            officer.battle_runtime_b12 = 3000
            officer.unit_soldiers = 3000
            officer.battle_runtime_b14 = 0x21
            officer.battle_runtime_b15 = 0x31
            officer.battle_runtime_b16 = 7
            officer.battle_runtime_b17 = 9
            officer.battle_runtime_b18 = 0x37
            officer.battle_runtime_flags1a = int(flags)
            officer.battle_entry_battle_class = int(mode)
            unit.mode_next_officer_id = -1 if mode_next == 0xFFFF else int(mode_next)
            unit.linked_root_officer_id = officer_id
            unit.linked_member_officer_ids = []
            unit.soldiers = 3000
            unit.runtime_readiness_byte = 7
            unit.battle_runtime_flags1a = int(flags)
            unit.entry_battle_class = int(mode)

        shape(
            active,
            active_unit,
            mode=4,
            mode_next=inactive_id if with_city else 0xFFFF,
            active_bit=True,
        )
        shape(
            inactive,
            inactive_unit,
            mode=4 if with_city else 5,
            mode_next=0xFFFF,
            active_bit=False,
        )
        state.gba_officer_runtime_b_table_raw = bytes(runtime)

        current = bytearray(bytes(battle.gba_current_city_work_raw))
        for mode in range(6):
            current[mode * 2:mode * 2 + 2] = (0xFFFF).to_bytes(2, "little")
            current[0x1E + mode * 2:0x20 + mode * 2] = (0xFFFF).to_bytes(2, "little")
        current[4 * 2:4 * 2 + 2] = active_id.to_bytes(2, "little")
        if not with_city:
            current[5 * 2:5 * 2 + 2] = inactive_id.to_bytes(2, "little")
        battle.gba_current_city_work_raw = bytes(current)
        state.gba_last_battle_current_city_work = bytes(current)
        battle.mode_first_officers = {4: active_id}
        if not with_city:
            battle.mode_first_officers[5] = inactive_id
        battle.mode_next_by_officer = {
            active_id: inactive_id if with_city else -1,
            inactive_id: -1,
        }

        battle_raw = bytearray(bytes(battle.gba_current_battle_work_raw))
        battle_raw[6] = 5 if with_city else 0
        for officer, unit in ((active, active_unit), (inactive, inactive_unit)):
            offset = 0x16 + (int(unit.y) * 20 + int(unit.x)) * 2
            battle_raw[offset:offset + 2] = int(officer.id).to_bytes(2, "little")
        battle.gba_current_battle_work_raw = bytes(battle_raw)
        state.gba_last_battle_current_battle_work = bytes(battle_raw)
        battle.battle_result_state_0200f450_6 = int(battle_raw[6])

        current_city = state.get_city(int(battle_raw[7]))
        if current_city is None:
            raise AssertionError("0x080AC36C fixture current city missing")
        connected = tuple(int(value) for value in current_city.connected_cities)
        if not connected:
            raise AssertionError("0x080AC36C fixture has no connected cities")
        city_table = bytearray(bytes(state.gba_city_runtime_table_raw))
        selected_id = -1
        for index, city_id in enumerate(connected):
            city = state.get_city(city_id)
            if city is None:
                continue
            owner = int(active.force_id) if with_city and index == 0 else int(fx.battle.defender_force_id)
            city.force_id = int(owner)
            city_raw = bytearray(bytes(city.gba_runtime_raw_record))
            city_raw[0x18] = int(owner) & 0xFF
            city.gba_runtime_raw_record = bytes(city_raw)
            start = city_id * 0x5C
            city_table[start:start + 0x5C] = city_raw
            if with_city and index == 0:
                selected_id = int(city_id)
        state.gba_city_runtime_table_raw = bytes(city_table)
        if with_city and selected_id < 0:
            raise AssertionError("0x08057AA8 fixture selected city missing")
        return fx, active, active_unit, inactive, inactive_unit, selected_id

    city_fx, active, _active_unit, inactive, _inactive_unit, selected_id = new_fixture(
        with_city=True
    )
    city_seed = int(rng.get_seed32())
    inactive_raw_before = bytes(inactive.gba_runtime_b_raw_record)
    city_trace = battle_loop_module.gba_battle_same_side_non_primary_retreat_followup_08057f54(
        city_fx.state,
        city_fx.battle,
        1,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    city_rows = tuple(city_trace.get("applied_rows", ()) or ())
    mode4 = dict(tuple(city_trace.get("mode_trace", ()) or ())[4])
    mode4_rows = tuple(mode4.get("officer_rows", ()) or ())
    if (
        tuple(row.get("branch") for row in city_rows) != ("selected_city_0805746c",)
        or int(city_rows[0].get("selected_city_id", -1)) != int(selected_id)
        or tuple(int(row.get("officer_id", -1)) for row in mode4_rows)
        != (int(active.id), int(inactive.id))
        or not bool(mode4_rows[0].get("linked_root_active_head_0805bd98", False))
        or bool(mode4_rows[1].get("linked_root_active_head_0805bd98", True))
        or int(mode4_rows[0].get("saved_next_0805a890_before_active_gate", -1))
        != int(inactive.id)
        or not bool(city_trace.get("selector_returns_ignored", False))
        or not bool(city_trace.get("atomic_preflight_on_state_copy", False))
        or dict(city_trace.get("native_return", {}) or {}) != {
            "semantic_result": None,
            "saved_lr_epilogue": True,
            "direct_callers_ignore_r0": True,
        }
        or int(active.city_id) != int(selected_id)
        or bytes(inactive.gba_runtime_b_raw_record) != inactive_raw_before
        or int(rng.get_seed32()) != city_seed
    ):
        raise AssertionError(f"0x08057F54 selected-city strict apply mismatch: {city_trace}")

    no_city_fx, root, _root_unit, inactive, _inactive_unit, _ = new_fixture(with_city=False)
    rng_before = int(rng.get_seed32())
    runtime_a_before = bytes(no_city_fx.state.gba_officer_runtime_a_table_raw)
    trace = battle_loop_module.gba_battle_same_side_non_primary_retreat_followup_08057f54(
        no_city_fx.state,
        no_city_fx.battle,
        1,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    rows = tuple(trace.get("applied_rows", ()) or ())
    current_after = bytes(no_city_fx.battle.gba_current_city_work_raw)
    if (
        tuple(row.get("branch") for row in rows) != ("no_city_08057a20",)
        or int.from_bytes(current_after[8:10], "little") != 0xFFFF
        or int.from_bytes(current_after[0x1E:0x20], "little") != int(root.id)
        or int.from_bytes(current_after[10:12], "little") != int(inactive.id)
        or bytes(root.gba_runtime_b_raw_record)[0x0A:0x0C] != b"\xFF\xFF"
        or int(inactive.battle_runtime_b16) != 7
        or bytes(no_city_fx.state.gba_officer_runtime_a_table_raw) != runtime_a_before
        or int(rng.get_seed32()) != rng_before
    ):
        raise AssertionError(f"0x08057F54 no-city strict apply mismatch: {trace}")

    failure_fx, failure_root, failure_unit, _inactive, _inactive_unit, _ = new_fixture(
        with_city=False
    )
    failure_runtime = bytearray(bytes(failure_fx.state.gba_officer_runtime_b_table_raw))
    failure_start = (int(failure_root.id) - 1) * 0x1C
    failure_flags = int.from_bytes(
        failure_runtime[failure_start + 0x1A:failure_start + 0x1C],
        "little",
    ) | 0x0040
    failure_runtime[failure_start + 0x1A:failure_start + 0x1C] = failure_flags.to_bytes(
        2,
        "little",
    )
    failure_fx.state.gba_officer_runtime_b_table_raw = bytes(failure_runtime)
    failure_raw = bytearray(bytes(failure_root.gba_runtime_b_raw_record))
    failure_raw[0x1A:0x1C] = failure_flags.to_bytes(2, "little")
    failure_root.gba_runtime_b_raw_record = bytes(failure_raw)
    failure_root.battle_runtime_flags1a = int(failure_flags)
    failure_unit.battle_runtime_flags1a = int(failure_flags)
    before_failure = battle_loop_module._battle_enemy_handler_state_snapshot(
        failure_fx.state,
        failure_fx.battle,
    )
    try:
        battle_loop_module.gba_battle_same_side_non_primary_retreat_followup_08057f54(
            failure_fx.state,
            failure_fx.battle,
            1,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
        )
    except ValueError as exc:
        if "0x0040" not in str(exc):
            raise AssertionError(f"0x08057F54 unexpected strict failure: {exc}") from exc
    else:
        raise AssertionError("0x08057F54 accepted unsupported supply-carry branch")
    after_failure = battle_loop_module._battle_enemy_handler_state_snapshot(
        failure_fx.state,
        failure_fx.battle,
    )
    failure_diff = battle_loop_module._battle_enemy_handler_snapshot_diff(
        before_failure,
        after_failure,
    )
    if any(
        tuple(failure_diff.get(key, ()) or ())
        for key in (
            "runtime_a_changed_offsets",
            "runtime_b_changed_offsets",
            "city_table_changed_offsets",
            "current_city_work_changed_offsets",
            "current_battle_work_changed_offsets",
            "init_work_changed_offsets",
            "battle_global_changed_offsets",
        )
    ) or bool(failure_diff.get("rng_changed", True)) or not bool(
        failure_diff.get("route_work_unchanged", False)
    ) or tuple(failure_diff.get("changed_unit_ids", ()) or ()):
        raise AssertionError(f"0x08057F54 strict preflight wrote partial state: {failure_diff}")


def audit_force_head_no_city_group_exit_08057a20() -> None:
    def new_fixture(
        *,
        source_mode: int,
        supply_bit: bool = False,
        root_troops: int = 3000,
    ):
        _reset_rng()
        set_language("chs")
        state = build_scenario(2)
        apply_language_to_state(state, "chs")
        force = state.get_force(1)
        source_city = state.get_city(22)
        target_city = state.get_city(23)
        officers = [
            officer for officer in state.get_city_officers(source_city.id)
            if officer.is_alive and not officer.is_captured
        ][:4]
        if len(officers) != 4:
            raise AssertionError("0x08057A20 audit needs four source officers")
        other, root, member1, member2 = officers
        ids = tuple(int(officer.id) for officer in officers)
        source_city.draft_pool = max(int(getattr(source_city, "draft_pool", 0)), 120)
        for officer in officers:
            officer.unit_soldiers = max(3000, int(getattr(officer, "unit_soldiers", 0)))
        launch = gba_war_launch_apply(
            state,
            force,
            source_city,
            target_city,
            ids,
            unit_rows=[
                {"officer_ids": [int(other.id)], "unit_type": 0, "troops_100": 20},
                {
                    "officer_ids": [int(root.id), int(member1.id), int(member2.id)],
                    "unit_type": 0,
                    "troops_100": 30,
                },
            ],
            carried_gold=0,
            carried_food=0,
            carried_catapults=0,
            carried_rams=0,
            reinforcement=False,
        )
        if not bool(launch.get("battle_scene_ready", False)):
            raise AssertionError(f"0x08057A20 launch failed: {launch}")
        battle = state.battle
        root_unit = next(
            (
                unit for unit in list(getattr(battle, "units", ()) or ())
                if int(getattr(unit, "officer_id", -1)) == int(root.id)
            ),
            None,
        )
        if root_unit is None:
            raise AssertionError("0x08057A20 root visible unit missing")
        other_unit = next(
            (
                unit for unit in list(getattr(battle, "units", ()) or ())
                if int(getattr(unit, "officer_id", -1)) == int(other.id)
            ),
            None,
        )
        if other_unit is None:
            raise AssertionError("0x08057A20 predecessor visible unit missing")

        force_raw = bytearray(bytes(getattr(force, "gba_runtime_raw_record", b"") or b""))
        if len(force_raw) < 2:
            raise AssertionError("force raw record missing in 0x08057A20 fixture")
        force_raw[:2] = int(root.id).to_bytes(2, "little")
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = int(root.id)

        runtime_table = bytearray(bytes(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b""))
        if len(runtime_table) < 400 * 0x1C:
            raise AssertionError("runtime-B table missing in 0x08057A20 fixture")

        def raw_for(officer_id: int) -> bytearray:
            start = (int(officer_id) - 1) * 0x1C
            return bytearray(runtime_table[start:start + 0x1C])

        def sync_record(officer_id: int, raw: bytes | bytearray) -> None:
            oid = int(officer_id)
            record = bytes(raw)
            if len(record) != 0x1C:
                raise AssertionError("bad focused runtime-B record")
            start = (oid - 1) * 0x1C
            runtime_table[start:start + 0x1C] = record
            officer = state.get_officer(oid)
            officer.gba_runtime_b_raw_record = record
            officer.battle_runtime_x = int(record[0x0A])
            officer.battle_runtime_y = int(record[0x0B])
            mode_next = int.from_bytes(record[0x0C:0x0E], "little")
            linked_next = int.from_bytes(record[0x0E:0x10], "little")
            linked_root = int.from_bytes(record[0x10:0x12], "little")
            officer.battle_runtime_mode_next_officer_id = -1 if mode_next == 0xFFFF else mode_next
            officer.linked_next_officer_id = -1 if linked_next == 0xFFFF else linked_next
            officer.linked_root_officer_id = linked_root
            officer.battle_runtime_b12 = int.from_bytes(record[0x12:0x14], "little")
            officer.unit_soldiers = officer.battle_runtime_b12
            officer.battle_runtime_b14 = int(record[0x14])
            officer.battle_runtime_b15 = int(record[0x15])
            officer.battle_runtime_b16 = int(record[0x16])
            officer.battle_runtime_b17 = int(record[0x17])
            officer.battle_runtime_b18 = int(record[0x18])
            flags = int.from_bytes(record[0x1A:0x1C], "little")
            officer.battle_runtime_flags1a = flags
            officer.battle_entry_battle_class = ((flags >> 8) & 7) - 1
            unit = next(
                (
                    candidate for candidate in list(getattr(battle, "units", ()) or ())
                    if int(getattr(candidate, "officer_id", -1)) == oid
                ),
                None,
            )
            if unit is not None:
                unit.x = int(record[0x0A])
                unit.y = int(record[0x0B])
                unit.mode_next_officer_id = -1 if mode_next == 0xFFFF else mode_next
                unit.linked_root_officer_id = linked_root
                unit.soldiers = int.from_bytes(record[0x12:0x14], "little")
                unit.runtime_readiness_byte = int(record[0x16])
                unit.battle_runtime_flags1a = flags
                unit.entry_battle_class = ((flags >> 8) & 7) - 1

        mode_bits = ((int(source_mode) + 1) << 8) & 0x0700
        group_rows = (
            (other, int(other_unit.x), int(other_unit.y), int(root.id), 0xFFFF, int(other.id), 2000, 7),
            (root, int(root_unit.x), int(root_unit.y), 0xFFFF, int(member1.id), int(root.id), int(root_troops), 7),
            (member1, int(root_unit.x), int(root_unit.y), 0xFFFF, int(member2.id), int(root.id), 0, 8),
            (member2, int(root_unit.x), int(root_unit.y), 0xFFFF, 0xFFFF, int(root.id), 0, 9),
        )
        for row_index, (officer, x, y, mode_next, linked_next, linked_root, troops, readiness) in enumerate(group_rows):
            record = raw_for(int(officer.id))
            record[0x08:0x0A] = bytes(2)
            record[0x0A:0x0C] = bytes((int(x), int(y)))
            record[0x0C:0x0E] = int(mode_next).to_bytes(2, "little")
            record[0x0E:0x10] = int(linked_next).to_bytes(2, "little")
            record[0x10:0x12] = int(linked_root).to_bytes(2, "little")
            record[0x12:0x14] = int(troops).to_bytes(2, "little")
            record[0x14:0x19] = bytes((0x31 + row_index, 0x41 + row_index, readiness, 9 + row_index, 0x55 + row_index))
            flags = mode_bits
            if int(officer.id) == int(other.id):
                flags |= 0x0008
                record[0x15] = 0x32
            if int(officer.id) == int(root.id) and supply_bit:
                flags |= 0x0040
            record[0x1A:0x1C] = int(flags).to_bytes(2, "little")
            sync_record(int(officer.id), record)

        battle_unit_ids = {
            int(getattr(unit, "officer_id", -1))
            for unit in list(getattr(battle, "units", ()) or ())
        }
        retired_officers = [
            officer for officer in list(getattr(state, "officers", ()) or ())
            if officer is not None
            and int(getattr(officer, "id", -1)) not in battle_unit_ids
            and int(getattr(officer, "id", -1)) not in ids
            and int(getattr(officer, "id", -1)) > 0
        ][:2]
        if len(retired_officers) != 2:
            raise AssertionError("0x08057A20 fixture needs two retired-list officers")
        retired_ids = tuple(int(officer.id) for officer in retired_officers)
        destination_mode = 3 if int(source_mode) == 0 else 0
        for index, retired_id in enumerate(retired_ids):
            record = raw_for(retired_id)
            record[0x0A:0x0C] = bytes((0xFF, 0xFF))
            next_id = retired_ids[index + 1] if index + 1 < len(retired_ids) else 0xFFFF
            record[0x0C:0x0E] = int(next_id).to_bytes(2, "little")
            record[0x0E:0x10] = (0xFFFF).to_bytes(2, "little")
            record[0x10:0x12] = int(retired_id).to_bytes(2, "little")
            record[0x12:0x14] = bytes(2)
            record[0x14:0x19] = bytes(5)
            record[0x1A:0x1C] = int(((destination_mode + 1) << 8) | 0x80).to_bytes(2, "little")
            sync_record(retired_id, record)
        state.gba_officer_runtime_b_table_raw = bytes(runtime_table)

        current = bytearray(bytes(battle.gba_current_city_work_raw))
        current[int(source_mode) * 2:int(source_mode) * 2 + 2] = int(other.id).to_bytes(2, "little")
        if int(source_mode) != 0:
            current[0:2] = (0xFFFF).to_bytes(2, "little")
        current[0x1E + destination_mode * 2:0x20 + destination_mode * 2] = int(retired_ids[0]).to_bytes(2, "little")
        battle.gba_current_city_work_raw = bytes(current)
        state.gba_last_battle_current_city_work = bytes(current)
        battle.mode_first_officers = {int(source_mode): int(other.id)}
        battle.mode_next_by_officer = {int(other.id): int(root.id), int(root.id): -1}

        battle_work = bytearray(bytes(battle.gba_current_battle_work_raw))
        root_record = bytes(root.gba_runtime_b_raw_record)
        root_x, root_y = int(root_record[0x0A]), int(root_record[0x0B])
        if not (0 <= root_x < 20 and 0 <= root_y < 11):
            raise AssertionError("0x08057A20 fixture root XY invalid")
        root_cell_offset = 0x16 + (root_y * 20 + root_x) * 2
        battle_work[root_cell_offset:root_cell_offset + 2] = int(root.id).to_bytes(2, "little")
        battle.gba_current_battle_work_raw = bytes(battle_work)
        state.gba_last_battle_current_battle_work = bytes(battle_work)

        return state, battle, force, other, root, member1, member2, root_unit, retired_ids

    for source_mode, scene70 in ((0, 1), (3, 0)):
        (
            state, battle, force, other, root, member1, member2, root_unit, retired_ids,
        ) = new_fixture(source_mode=source_mode)
        destination_mode = 3 if source_mode == 0 else 0
        initial_runtime_a = bytes(state.gba_officer_runtime_a_table_raw)
        initial_global = bytes(state.gba_global_02013500_raw)
        initial_rng = int(rng.get_seed32())
        initial_route = repr((
            battle.route_score_grid,
            battle.route_reverse_dir_buffer,
            battle.route_work_snapshot,
            battle.last_route_build,
        ))
        root_before = bytes(root.gba_runtime_b_raw_record)
        member1_before = bytes(member1.gba_runtime_b_raw_record)
        member2_before = bytes(member2.gba_runtime_b_raw_record)
        init_before = bytes(battle.battle_template_init_block)
        root_entry_offset = next(
            0x10 + slot * 0x10
            for slot in range(22)
            if int.from_bytes(init_before[0x18 + slot * 0x10:0x1A + slot * 0x10], "little") == int(root.id)
        )
        root_cell_offset = 0x16 + (int(root_before[0x0B]) * 20 + int(root_before[0x0A])) * 2
        occupant_before = int.from_bytes(
            bytes(battle.gba_current_battle_work_raw)[root_cell_offset:root_cell_offset + 2],
            "little",
        )
        if occupant_before != int(root.id):
            raise AssertionError("0x08057A20 fixture root occupancy missing")

        trace = gba_battle_force_head_no_city_group_exit_08057a20(
            state,
            battle,
            int(root.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=scene70,
        )
        if tuple(trace.get("execution_order_member_first_root_last", ())) != (
            int(member1.id), int(member2.id), int(root.id)
        ):
            raise AssertionError(f"0x08057A20 execution order mismatch: {trace}")
        if tuple(trace.get("e788_calls", ())) != (
            (int(member1.id), destination_mode, 0, 0),
            (int(member2.id), destination_mode, 0, 0),
            (int(root.id), destination_mode, 0, 0),
        ):
            raise AssertionError(f"0x08057A20 four-argument bridge mismatch: {trace}")
        current_after = bytes(battle.gba_current_city_work_raw)
        if int.from_bytes(current_after[source_mode * 2:source_mode * 2 + 2], "little") != int(other.id):
            raise AssertionError("0x0805AA40 did not preserve predecessor as active head")
        if int.from_bytes(current_after[0x1E + destination_mode * 2:0x20 + destination_mode * 2], "little") != int(root.id):
            raise AssertionError("0x0805C71C did not insert force head at retired-list head")

        expected_chain = (int(root.id), retired_ids[0], retired_ids[1], int(member1.id), int(member2.id))
        table_after = bytes(state.gba_officer_runtime_b_table_raw)
        actual_chain: list[int] = []
        current_id = int(root.id)
        while current_id != 0xFFFF:
            if current_id in actual_chain:
                raise AssertionError(f"retired chain cycle: {actual_chain}")
            actual_chain.append(current_id)
            start = (current_id - 1) * 0x1C
            current_id = int.from_bytes(table_after[start + 0x0C:start + 0x0E], "little")
        if tuple(actual_chain) != expected_chain:
            raise AssertionError(f"retired chain mismatch: {actual_chain} != {expected_chain}")

        expected_flags = ((source_mode + 1) << 8) | 0x80
        for officer, before, clear_readiness in (
            (root, root_before, True),
            (member1, member1_before, False),
            (member2, member2_before, False),
        ):
            raw = bytes(officer.gba_runtime_b_raw_record)
            if raw[0x0A:0x0C] != bytes((0xFF, 0xFF)):
                raise AssertionError(f"officer {officer.id} exit XY mismatch")
            if int.from_bytes(raw[0x0E:0x10], "little") != 0xFFFF:
                raise AssertionError(f"officer {officer.id} linked-next not cleared")
            if int.from_bytes(raw[0x10:0x12], "little") != int(officer.id):
                raise AssertionError(f"officer {officer.id} linked-root not self")
            if int.from_bytes(raw[0x12:0x14], "little") != 0 or raw[0x14] != 0 or raw[0x15] != 0:
                raise AssertionError(f"officer {officer.id} troop/b14/b15 not cleared")
            expected_readiness = 0 if clear_readiness else int(before[0x16])
            if int(raw[0x16]) != expected_readiness:
                raise AssertionError(f"officer {officer.id} readiness mismatch")
            if raw[0x17:0x19] != before[0x17:0x19]:
                raise AssertionError(f"officer {officer.id} b17/b18 not preserved")
            if int.from_bytes(raw[0x1A:0x1C], "little") != expected_flags:
                raise AssertionError(f"officer {officer.id} flags1a mismatch")
        other_after = bytes(other.gba_runtime_b_raw_record)
        if int(other_after[0x15]) != 0x28 or int.from_bytes(other_after[0x0C:0x0E], "little") != 0xFFFF:
            raise AssertionError("0x0805DBA4/0x0805AA40 other-root writeback mismatch")

        battle_work_after = bytes(battle.gba_current_battle_work_raw)
        expected_side_bit = 1 if source_mode == 0 else 2
        if not (int(battle_work_after[8]) & expected_side_bit):
            raise AssertionError("0x0803EDE0 side-completion bit missing")
        occupant_after = int.from_bytes(
            battle_work_after[root_cell_offset:root_cell_offset + 2], "little"
        )
        expected_occupant = 0xFFFF if scene70 == 1 else int(root.id)
        if occupant_after != expected_occupant:
            raise AssertionError(
                f"0x0805CF0C occupancy gate mismatch: {occupant_after} != {expected_occupant}"
            )

        init_after = bytes(battle.battle_template_init_block)
        if init_after[root_entry_offset:root_entry_offset + 2] != init_before[root_entry_offset:root_entry_offset + 2]:
            raise AssertionError("0x080BB1E4 did not preserve init entry +0x00")
        if init_after[root_entry_offset + 0x0E:root_entry_offset + 0x10] != init_before[root_entry_offset + 0x0E:root_entry_offset + 0x10]:
            raise AssertionError("0x080BB1E4 did not preserve init entry +0x0E")
        if init_after[root_entry_offset + 0x02:root_entry_offset + 0x0E] != bytes(0x0C):
            raise AssertionError("0x080BB1E4 did not clear init entry +02/+04/+08/+0A/+0C")
        if int.from_bytes(init_after[0x178:0x17A], "little") != int(root.id):
            raise AssertionError("0x080BAF1C sentinel officer write missing")
        if bytes(state.gba_officer_runtime_a_table_raw) != initial_runtime_a:
            raise AssertionError("0x08057A20 changed runtime-A")
        if bytes(state.gba_global_02013500_raw) != initial_global:
            raise AssertionError("0x08057A20 changed 0x02013500 global raw")
        if int(rng.get_seed32()) != initial_rng or bool(trace.get("rng_changed", True)):
            raise AssertionError("0x08057A20 changed RNG")
        if repr((
            battle.route_score_grid,
            battle.route_reverse_dir_buffer,
            battle.route_work_snapshot,
            battle.last_route_build,
        )) != initial_route or not bool(trace.get("route_work_unchanged", False)):
            raise AssertionError("0x08057A20 changed route work")
        if not battle_loop_module._battle_ai_is_force_head_officer_08009040(state, root):
            raise AssertionError("0x08009040 rejected exact owner-force head")
        if battle_loop_module._battle_ai_is_force_head_officer_08009040(state, member1):
            raise AssertionError("0x08009040 incorrectly treated linked member as force head")

    (
        zero_state,
        zero_battle,
        _zero_force,
        _zero_other,
        zero_root,
        _zero_member1,
        _zero_member2,
        _zero_root_unit,
        _zero_retired,
    ) = new_fixture(source_mode=3, root_troops=0)
    zero_trace = gba_battle_force_head_no_city_group_exit_08057a20(
        zero_state,
        zero_battle,
        int(zero_root.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    if (
        int(zero_trace.get("root_troops_before", -1)) != 0
        or zero_trace.get("force_head_body_branch")
        != "0x0805E4E4_zero_troops_and_r3_zero"
        or int.from_bytes(
            bytes(zero_root.gba_runtime_b_raw_record)[0x12:0x14],
            "little",
        ) != 0
    ):
        raise AssertionError(f"0x0805E4E4 zero-troop group exit mismatch: {zero_trace}")

    state, battle, _force, _other, root, _m1, _m2, _root_unit, _retired = new_fixture(
        source_mode=0,
        supply_bit=True,
    )
    before = (
        bytes(state.gba_officer_runtime_b_table_raw),
        bytes(battle.gba_current_city_work_raw),
        bytes(battle.gba_current_battle_work_raw),
        bytes(battle.battle_template_init_block),
        int(root.battle_runtime_flags1a),
        int(rng.get_seed32()),
        repr(battle.route_work_snapshot),
    )
    try:
        gba_battle_force_head_no_city_group_exit_08057a20(
            state,
            battle,
            int(root.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
        )
    except ValueError as exc:
        if "0x0040" not in str(exc):
            raise AssertionError(f"unexpected 0x0805E2E0 strict failure: {exc}") from exc
    else:
        raise AssertionError("0x08057A20 accepted excluded supply-carry branch")
    after = (
        bytes(state.gba_officer_runtime_b_table_raw),
        bytes(battle.gba_current_city_work_raw),
        bytes(battle.gba_current_battle_work_raw),
        bytes(battle.battle_template_init_block),
        int(root.battle_runtime_flags1a),
        int(rng.get_seed32()),
        repr(battle.route_work_snapshot),
    )
    if after != before:
        raise AssertionError("0x08057A20 excluded branch performed a partial write")


def audit_player_unit_no_city_exit_0805815c() -> None:
    def new_fixture(
        *,
        human_owner: bool,
        candidate_owner: int | None = None,
        bit20: bool = False,
        delegated: bool = False,
        manual_candidates: bool = False,
        manual_native_neutral_layout: bool = False,
        linked_member_count: int = 0,
        successor_root_count: int = 0,
        support_root_count: int = 0,
        support_supply_bit: bool = False,
    ) -> BattleFixture:
        if int(support_root_count) not in (0, 1):
            raise AssertionError('0x08058064 focused fixture supports zero or one support root')
        fx = _new_fixture(
            attacker_count=1,
            defender_count=(
                1
                + int(linked_member_count)
                + int(successor_root_count)
                + int(support_root_count)
            ),
            troops_100=7,
        )
        state, battle = fx.state, fx.battle
        actor, actor_unit = fx.target, fx.target_unit
        actor_id = int(actor.id)
        owner_force_id = int(actor.force_id)
        battle.current_selected_officer_id = actor_id

        force = state.get_force(owner_force_id)
        if force is None:
            raise AssertionError("0x0805815C fixture actor force missing")
        force_raw = bytearray(bytes(getattr(force, "gba_runtime_raw_record", b"") or b""))
        if len(force_raw) < 2:
            raise AssertionError("0x0805815C fixture force raw missing")
        force_raw[:2] = actor_id.to_bytes(2, "little")
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = actor_id

        runtime_table = bytearray(bytes(getattr(state, "gba_officer_runtime_b_table_raw", b"") or b""))
        if len(runtime_table) < 400 * 0x1C:
            raise AssertionError("0x0805815C fixture runtime-B table missing")
        start = (actor_id - 1) * 0x1C
        record = bytearray(runtime_table[start:start + 0x1C])
        linked_rows = list(fx.defenders[1:1 + int(linked_member_count)])
        linked_ids = tuple(int(row[0].id) for row in linked_rows)
        successor_rows = list(
            fx.defenders[
                1 + int(linked_member_count):
                1 + int(linked_member_count) + int(successor_root_count)
            ]
        )
        successor_ids = tuple(int(row[0].id) for row in successor_rows)
        support_rows = list(
            fx.defenders[
                1 + int(linked_member_count) + int(successor_root_count):
                1
                + int(linked_member_count)
                + int(successor_root_count)
                + int(support_root_count)
            ]
        )
        support_ids = tuple(int(row[0].id) for row in support_rows)
        record[0x0C:0x0E] = (
            int(successor_ids[0]) if successor_ids else 0xFFFF
        ).to_bytes(2, "little")
        record[0x0E:0x10] = (
            int(linked_ids[0]) if linked_ids else 0xFFFF
        ).to_bytes(2, "little")
        record[0x10:0x12] = actor_id.to_bytes(2, "little")
        record[0x12:0x14] = (700).to_bytes(2, "little")
        flags1a = 0x0408 | (0x0020 if bit20 else 0) | (0x0010 if delegated else 0)
        record[0x1A:0x1C] = int(flags1a).to_bytes(2, "little")
        runtime_table[start:start + 0x1C] = record
        for index, (member, member_unit) in enumerate(linked_rows):
            member_id = int(member.id)
            member_start = (member_id - 1) * 0x1C
            member_record = bytearray(runtime_table[member_start:member_start + 0x1C])
            member_record[0x0A:0x0C] = b"\xFF\xFF"
            member_record[0x0C:0x0E] = (0xFFFF).to_bytes(2, "little")
            member_record[0x0E:0x10] = (
                int(linked_ids[index + 1])
                if index + 1 < len(linked_ids)
                else 0xFFFF
            ).to_bytes(2, "little")
            member_record[0x10:0x12] = actor_id.to_bytes(2, "little")
            member_record[0x12:0x14] = (300 + index * 100).to_bytes(2, "little")
            member_record[0x1A:0x1C] = (0x0400).to_bytes(2, "little")
            runtime_table[member_start:member_start + 0x1C] = member_record
            member.gba_runtime_b_raw_record = bytes(member_record)
            member.battle_runtime_x = 0xFF
            member.battle_runtime_y = 0xFF
            member.battle_runtime_mode_next_officer_id = -1
            member.linked_next_officer_id = (
                int(linked_ids[index + 1]) if index + 1 < len(linked_ids) else -1
            )
            member.linked_root_officer_id = actor_id
            member.battle_runtime_b12 = int.from_bytes(member_record[0x12:0x14], "little")
            member.unit_soldiers = int(member.battle_runtime_b12)
            member.battle_runtime_b14 = int(member_record[0x14])
            member.battle_runtime_b15 = int(member_record[0x15])
            member.battle_runtime_b16 = int(member_record[0x16])
            member.battle_runtime_b17 = int(member_record[0x17])
            member.battle_runtime_b18 = int(member_record[0x18])
            member.battle_runtime_flags1a = 0x0400
            member.battle_entry_battle_class = 3
            member_unit.x = 0xFF
            member_unit.y = 0xFF
        for index, (successor, successor_unit) in enumerate(successor_rows):
            successor_id = int(successor.id)
            successor_start = (successor_id - 1) * 0x1C
            successor_record = bytearray(
                runtime_table[successor_start:successor_start + 0x1C]
            )
            successor_next = (
                int(successor_ids[index + 1])
                if index + 1 < len(successor_ids)
                else 0xFFFF
            )
            successor_record[0x0C:0x0E] = int(successor_next).to_bytes(
                2,
                "little",
            )
            successor_record[0x0E:0x10] = (0xFFFF).to_bytes(2, "little")
            successor_record[0x10:0x12] = successor_id.to_bytes(2, "little")
            successor_record[0x12:0x14] = (700).to_bytes(2, "little")
            successor_record[0x1A:0x1C] = (0x0408).to_bytes(2, "little")
            runtime_table[
                successor_start:successor_start + 0x1C
            ] = successor_record
            successor.gba_runtime_b_raw_record = bytes(successor_record)
            successor.battle_runtime_x = int(successor_record[0x0A])
            successor.battle_runtime_y = int(successor_record[0x0B])
            successor.battle_runtime_mode_next_officer_id = (
                -1 if successor_next == 0xFFFF else int(successor_next)
            )
            successor.linked_next_officer_id = -1
            successor.linked_root_officer_id = successor_id
            successor.battle_runtime_b12 = 700
            successor.unit_soldiers = 700
            successor.battle_runtime_b14 = int(successor_record[0x14])
            successor.battle_runtime_b15 = int(successor_record[0x15])
            successor.battle_runtime_b16 = int(successor_record[0x16])
            successor.battle_runtime_b17 = int(successor_record[0x17])
            successor.battle_runtime_b18 = int(successor_record[0x18])
            successor.battle_runtime_flags1a = 0x0408
            successor.battle_entry_battle_class = 3
            successor_unit.x = int(successor_record[0x0A])
            successor_unit.y = int(successor_record[0x0B])
            successor_unit.mode_next_officer_id = (
                -1 if successor_next == 0xFFFF else int(successor_next)
            )
            successor_unit.linked_root_officer_id = successor_id
            successor_unit.linked_member_officer_ids = []
            successor_unit.soldiers = 700
            successor_unit.runtime_readiness_byte = int(successor_record[0x16])
            successor_unit.battle_runtime_flags1a = 0x0408
            successor_unit.entry_battle_class = 3
        for index, (support, support_unit) in enumerate(support_rows):
            support_id = int(support.id)
            support_start = (support_id - 1) * 0x1C
            support_record = bytearray(
                runtime_table[support_start:support_start + 0x1C]
            )
            support_next = (
                int(support_ids[index + 1])
                if index + 1 < len(support_ids)
                else 0xFFFF
            )
            support_record[0x0C:0x0E] = int(support_next).to_bytes(2, 'little')
            support_record[0x0E:0x10] = (0xFFFF).to_bytes(2, 'little')
            support_record[0x10:0x12] = support_id.to_bytes(2, 'little')
            support_record[0x12:0x14] = (700).to_bytes(2, 'little')
            support_flags = 0x0508 | (0x0040 if support_supply_bit else 0)
            support_record[0x1A:0x1C] = int(support_flags).to_bytes(2, 'little')
            runtime_table[
                support_start:support_start + 0x1C
            ] = support_record
            support.gba_runtime_b_raw_record = bytes(support_record)
            support.battle_runtime_x = int(support_record[0x0A])
            support.battle_runtime_y = int(support_record[0x0B])
            support.battle_runtime_mode_next_officer_id = (
                -1 if support_next == 0xFFFF else int(support_next)
            )
            support.linked_next_officer_id = -1
            support.linked_root_officer_id = support_id
            support.battle_runtime_b12 = 700
            support.unit_soldiers = 700
            support.battle_runtime_b14 = int(support_record[0x14])
            support.battle_runtime_b15 = int(support_record[0x15])
            support.battle_runtime_b16 = int(support_record[0x16])
            support.battle_runtime_b17 = int(support_record[0x17])
            support.battle_runtime_b18 = int(support_record[0x18])
            support.battle_runtime_flags1a = int(support_flags)
            support.battle_entry_battle_class = 4
            support_unit.x = int(support_record[0x0A])
            support_unit.y = int(support_record[0x0B])
            support_unit.mode_next_officer_id = (
                -1 if support_next == 0xFFFF else int(support_next)
            )
            support_unit.linked_root_officer_id = support_id
            support_unit.linked_member_officer_ids = []
            support_unit.soldiers = 700
            support_unit.runtime_readiness_byte = int(support_record[0x16])
            support_unit.battle_runtime_flags1a = int(support_flags)
            support_unit.entry_battle_class = 4
        state.gba_officer_runtime_b_table_raw = bytes(runtime_table)
        actor.gba_runtime_b_raw_record = bytes(record)
        actor.battle_runtime_x = int(record[0x0A])
        actor.battle_runtime_y = int(record[0x0B])
        actor.battle_runtime_mode_next_officer_id = (
            int(successor_ids[0]) if successor_ids else -1
        )
        actor.linked_next_officer_id = int(linked_ids[0]) if linked_ids else -1
        actor.linked_root_officer_id = actor_id
        actor.battle_runtime_b12 = 700
        actor.unit_soldiers = 700
        actor.battle_runtime_b14 = int(record[0x14])
        actor.battle_runtime_b15 = int(record[0x15])
        actor.battle_runtime_b16 = int(record[0x16])
        actor.battle_runtime_b17 = int(record[0x17])
        actor.battle_runtime_b18 = int(record[0x18])
        actor.battle_runtime_flags1a = int(flags1a)
        actor.battle_entry_battle_class = 3
        actor_unit.x = int(record[0x0A])
        actor_unit.y = int(record[0x0B])
        actor_unit.mode_next_officer_id = (
            int(successor_ids[0]) if successor_ids else -1
        )
        actor_unit.linked_root_officer_id = actor_id
        actor_unit.linked_member_officer_ids = list(linked_ids)
        actor_unit.soldiers = 700
        actor_unit.runtime_readiness_byte = int(record[0x16])
        actor_unit.battle_runtime_flags1a = int(flags1a)
        actor_unit.entry_battle_class = 3
        if linked_ids:
            battle.units = [
                unit
                for unit in list(battle.units)
                if int(getattr(unit, "officer_id", -1)) not in set(linked_ids)
            ]
            linked_groups = dict(getattr(battle, "linked_root_groups", {}) or {})
            linked_groups[actor_id] = tuple(linked_ids)
            battle.linked_root_groups = linked_groups

        current = bytearray(bytes(battle.gba_current_city_work_raw))
        current[0x06:0x08] = actor_id.to_bytes(2, "little")
        current[0x08:0x0C] = (0xFFFF).to_bytes(2, "little") * 2
        if support_ids:
            current[0x08:0x0A] = int(support_ids[0]).to_bytes(2, 'little')
        current[0x10] = 1
        current[0x1E:0x20] = (0xFFFF).to_bytes(2, "little")
        battle.gba_current_city_work_raw = bytes(current)
        state.gba_last_battle_current_city_work = bytes(current)
        mode_heads = dict(getattr(battle, "mode_first_officers", {}) or {})
        mode_heads[3] = actor_id
        if support_ids:
            mode_heads[4] = int(support_ids[0])
        battle.mode_first_officers = mode_heads
        mode_next = dict(getattr(battle, "mode_next_by_officer", {}) or {})
        mode_next[actor_id] = int(successor_ids[0]) if successor_ids else -1
        for index, successor_id in enumerate(successor_ids):
            mode_next[int(successor_id)] = (
                int(successor_ids[index + 1])
                if index + 1 < len(successor_ids)
                else -1
            )
        for linked_id in linked_ids:
            mode_next.pop(int(linked_id), None)
        for index, support_id in enumerate(support_ids):
            mode_next[int(support_id)] = (
                int(support_ids[index + 1])
                if index + 1 < len(support_ids)
                else -1
            )
        battle.mode_next_by_officer = mode_next

        current_city_id = int(bytes(battle.gba_current_battle_work_raw)[0x07])
        if current_city_id != int(battle.current_battle_city_id):
            raise AssertionError("0x0805815C fixture current battle city mirror mismatch")
        current_city = state.get_city(current_city_id)
        if current_city is None or not list(getattr(current_city, "connected_cities", ()) or ()):
            raise AssertionError("0x0805815C fixture current city adjacency missing")
        city_table = bytearray(bytes(getattr(state, "gba_city_runtime_table_raw", b"") or b""))
        adjacent_ids = tuple(int(value) for value in current_city.connected_cities)
        enemy_owner = int(battle.attacker_force_id)
        for index, city_id in enumerate(adjacent_ids):
            city = state.get_city(city_id)
            if city is None:
                raise AssertionError(f"0x0805815C fixture adjacent city {city_id} missing")
            if manual_native_neutral_layout:
                owner = int(city.force_id)
            elif manual_candidates and index < 2:
                owner = int(owner_force_id)
            elif manual_candidates and index == 2:
                owner = -1
            else:
                owner = int(candidate_owner) if candidate_owner is not None and index == 0 else enemy_owner
            raw = bytearray(bytes(getattr(city, "gba_runtime_raw_record", b"") or b""))
            if len(raw) != 0x5C:
                raise AssertionError(f"0x0805815C city {city_id} raw record missing")
            raw[0x18] = 0xFF if owner < 0 else (owner & 0xFF)
            city.gba_runtime_raw_record = bytes(raw)
            city.force_id = -1 if owner < 0 else owner
            city_start = city_id * 0x5C
            city_table[city_start:city_start + 0x5C] = raw
        state.gba_city_runtime_table_raw = bytes(city_table)

        if manual_candidates or manual_native_neutral_layout:
            if len(adjacent_ids) < 3:
                raise AssertionError("0x08057D54 fixture requires three adjacent cities")
            lane_index = 2 if manual_native_neutral_layout else 0
            if manual_native_neutral_layout:
                neutral_city = state.get_city(adjacent_ids[1])
                neutral_raw = bytes(getattr(neutral_city, "gba_runtime_raw_record", b"") or b"")
                if (
                    int(state.get_city(adjacent_ids[0]).force_id) != enemy_owner
                    or neutral_city is None
                    or int(getattr(neutral_city, "force_id", -2)) != -1
                    or len(neutral_raw) != 0x5C
                    or neutral_raw[0x18] != 0xFF
                    or neutral_raw[0x02:0x04] != b"\xFF\xFF"
                    or tuple(getattr(neutral_city, "stationed_officers", ()) or ())
                    or int(state.get_city(adjacent_ids[2]).force_id) != owner_force_id
                ):
                    raise AssertionError(
                        "0x08057D54 native neutral layout is not enemy/empty-neutral/same-owner"
                    )
            runtime_a_table = bytearray(bytes(state.gba_officer_runtime_a_table_raw))
            runtime_a_start = (actor_id - 1) * 0x14
            runtime_a_record = bytearray(runtime_a_table[runtime_a_start:runtime_a_start + 0x14])
            runtime_a_record[0x09] = int(adjacent_ids[lane_index]) & 0xFF
            runtime_a_table[runtime_a_start:runtime_a_start + 0x14] = runtime_a_record
            state.gba_officer_runtime_a_table_raw = bytes(runtime_a_table)
            actor.gba_runtime_a_raw_record = bytes(runtime_a_record)
            actor.status_b09 = int(adjacent_ids[lane_index])
            for successor, _successor_unit in successor_rows:
                successor_id = int(successor.id)
                successor_a_start = (successor_id - 1) * 0x14
                successor_a_record = bytearray(
                    runtime_a_table[
                        successor_a_start:successor_a_start + 0x14
                    ]
                )
                successor_a_record[0x09] = int(adjacent_ids[lane_index]) & 0xFF
                runtime_a_table[
                    successor_a_start:successor_a_start + 0x14
                ] = successor_a_record
                successor.gba_runtime_a_raw_record = bytes(successor_a_record)
                successor.status_b09 = int(adjacent_ids[lane_index])
            state.gba_officer_runtime_a_table_raw = bytes(runtime_a_table)

        global_raw = bytearray(bytes(getattr(state, "gba_global_02013500_raw", b"") or b""))
        human_offset = 0x1D + owner_force_id
        if human_offset >= len(global_raw):
            raise AssertionError("0x0805815C fixture global human-force flags missing")
        global_raw[human_offset] = 1 if human_owner else 0
        state.gba_global_02013500_raw = bytes(global_raw)
        return fx

    no_candidate_fx = new_fixture(human_owner=False, bit20=True)
    no_candidate_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        no_candidate_fx.state,
        no_candidate_fx.battle,
    )
    no_candidate_selection = (
        battle_loop_module._battle_linked_successor_select_0805dac4(
            no_candidate_fx.state,
            no_candidate_fx.battle,
            int(no_candidate_fx.target.id),
        )
    )
    no_candidate_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        no_candidate_fx.state,
        no_candidate_fx.battle,
    )
    if (
        bool(no_candidate_selection.get('ok', True))
        or int(no_candidate_selection.get('return_value_u16', 0)) != 0xFFFF
        or no_candidate_selection.get('branch') != 'no_candidate'
        or bool(no_candidate_selection.get('rng_changed', True))
        or no_candidate_after != no_candidate_before
    ):
        raise AssertionError(
            f'0x0805DAC4 no-candidate native return mismatch: {no_candidate_selection}'
        )

    auto_linked_fx = new_fixture(
        human_owner=False,
        bit20=True,
        delegated=True,
        linked_member_count=2,
    )
    auto_first, auto_second = (
        auto_linked_fx.defenders[1][0],
        auto_linked_fx.defenders[2][0],
    )
    auto_first.loyalty = 90
    auto_second.loyalty = 90
    auto_first.leadership = 10
    auto_second.leadership = 80
    auto_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        auto_linked_fx.state,
        auto_linked_fx.battle,
    )
    auto_rng_before = int(rng.get_seed32())
    auto_selection = battle_loop_module._battle_linked_successor_select_0805dac4(
        auto_linked_fx.state,
        auto_linked_fx.battle,
        int(auto_linked_fx.target.id),
    )
    if (
        auto_selection.get('branch') != 'automatic_two_candidate_leadership'
        or tuple(
            dict(auto_selection.get('comparison_0805d770', {}) or {}).get(
                'scores',
                (),
            )
            or ()
        ) != (10, 80)
        or int(auto_selection.get('return_value_u16', -1)) != int(auto_second.id)
        or battle_loop_module._battle_enemy_handler_state_snapshot(
            auto_linked_fx.state,
            auto_linked_fx.battle,
        ) != auto_before
        or int(rng.get_seed32()) != auto_rng_before
    ):
        raise AssertionError(f'0x0805D770 automatic linked selector mismatch: {auto_selection}')

    linked_selector_packet = bytearray(0x14)
    linked_selector_packet[0x10:0x12] = (0x30C1).to_bytes(2, 'little')
    linked_masked_b_then_a = commands_module.gba_selector_runner_080c609c(
        0x12,
        current_cell=0,
        width=1,
        height=2,
        input_results_080010cc=(
            commands_module.GBA_INPUT_KEY_B,
            commands_module.GBA_INPUT_KEY_A,
        ),
        selector_packet_080c609c=bytes(linked_selector_packet),
        callback_addr=0x080BD0F1,
    )
    linked_down_then_a = commands_module.gba_selector_runner_080c609c(
        0x12,
        current_cell=0,
        width=1,
        height=2,
        input_results_080010cc=(
            commands_module.GBA_INPUT_KEY_B,
            commands_module.GBA_INPUT_KEY_DOWN,
            commands_module.GBA_INPUT_KEY_A,
        ),
        selector_packet_080c609c=bytes(linked_selector_packet),
        callback_results_080cbb34=(0,),
        callback_addr=0x080BD0F1,
    )
    linked_first_rows = tuple(
        row
        for row in tuple(linked_masked_b_then_a.get('trace', ()) or ())
        if 'effective_key' in row
    )
    linked_second_rows = tuple(
        row
        for row in tuple(linked_down_then_a.get('trace', ()) or ())
        if 'effective_key' in row
    )
    if (
        int(linked_masked_b_then_a.get('result', -1)) != 0
        or tuple(
            (int(row.get('effective_key', -1)), str(row.get('branch', '')))
            for row in linked_first_rows
        ) != ((0, 'ignored'), (commands_module.GBA_INPUT_KEY_A, 'accept'))
        or int(linked_down_then_a.get('result', -1)) != 1
        or tuple(
            (int(row.get('effective_key', -1)), str(row.get('branch', '')))
            for row in linked_second_rows
        ) != (
            (0, 'ignored'),
            (commands_module.GBA_INPUT_KEY_DOWN, 'move'),
            (commands_module.GBA_INPUT_KEY_A, 'accept'),
        )
    ):
        raise AssertionError(
            '0x080BFF08 0x30C1 B-mask/A-accept/vertical-move mismatch: '
            f'{linked_masked_b_then_a} / {linked_down_then_a}'
        )

    for manual_index in (0, 1):
        manual_linked_fx = new_fixture(
            human_owner=True,
            bit20=True,
            delegated=False,
            linked_member_count=2,
        )
        manual_candidates = tuple(
            int(row[0].id) for row in manual_linked_fx.defenders[1:3]
        )
        manual_before = battle_loop_module._battle_enemy_handler_state_snapshot(
            manual_linked_fx.state,
            manual_linked_fx.battle,
        )
        manual_rng_before = int(rng.get_seed32())
        manual_selection = battle_loop_module._battle_linked_successor_select_0805dac4(
            manual_linked_fx.state,
            manual_linked_fx.battle,
            int(manual_linked_fx.target.id),
            manual_selector_index_080bff08=manual_index,
        )
        manual_widget = dict(
            manual_selection.get(
                'manual_widget_080bfe8c_080bfab8_080bff08',
                {},
            )
            or {}
        )
        if (
            manual_selection.get('branch') != 'manual_two_candidate_080bfab8'
            or tuple(manual_selection.get('member_officer_ids', ()) or ())
            != manual_candidates
            or int(manual_selection.get('return_value_u16', -1))
            != manual_candidates[manual_index]
            or tuple(manual_widget.get('index_to_officer_id', ()) or ())
            != manual_candidates
            or int(manual_widget.get('selected_index_u16', -1)) != manual_index
            or int(manual_widget.get('selector_descriptor_mask_u16', 0)) != 0x30C1
            or tuple(manual_widget.get('selector_shape', ()) or ()) != (1, 2)
            or int(manual_widget.get('callback_thumb', 0)) != 0x080BD0F1
            or bool(manual_widget.get('cancel_reachable', True))
            or bool(manual_widget.get('return_ffff_reachable', True))
            or tuple(manual_widget.get('gameplay_state_writes', ()) or ())
            or tuple(manual_selection.get('runtime_a_writes', ()) or ())
            or tuple(manual_selection.get('runtime_b_writes', ()) or ())
            or tuple(manual_selection.get('battle_global_02013500_writes', ()) or ())
            or tuple(manual_selection.get('route_work_writes', ()) or ())
            or battle_loop_module._battle_enemy_handler_state_snapshot(
                manual_linked_fx.state,
                manual_linked_fx.battle,
            ) != manual_before
            or int(rng.get_seed32()) != manual_rng_before
        ):
            raise AssertionError(
                f'0x080BFE8C manual index {manual_index} mismatch: {manual_selection}'
            )

    for invalid_manual_index in (None, 0xFFFF, 2):
        invalid_manual_fx = new_fixture(
            human_owner=True,
            bit20=True,
            delegated=False,
            linked_member_count=2,
        )
        invalid_before = battle_loop_module._battle_enemy_handler_state_snapshot(
            invalid_manual_fx.state,
            invalid_manual_fx.battle,
        )
        invalid_rng_before = int(rng.get_seed32())
        try:
            battle_loop_module._battle_linked_successor_select_0805dac4(
                invalid_manual_fx.state,
                invalid_manual_fx.battle,
                int(invalid_manual_fx.target.id),
                manual_selector_index_080bff08=invalid_manual_index,
            )
        except ValueError as exc:
            if '0x080BFE8C' not in str(exc):
                raise AssertionError(
                    f'unexpected linked manual selector failure: {exc}'
                ) from exc
        else:
            raise AssertionError(
                f'0x080BFE8C accepted invalid manual index {invalid_manual_index}'
            )
        if (
            battle_loop_module._battle_enemy_handler_state_snapshot(
                invalid_manual_fx.state,
                invalid_manual_fx.battle,
            ) != invalid_before
            or int(rng.get_seed32()) != invalid_rng_before
        ):
            raise AssertionError(
                f'0x080BFE8C invalid index {invalid_manual_index} performed a partial write'
            )

    replacement_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        linked_member_count=2,
    )
    replacement_state = replacement_fx.state
    replacement_battle = replacement_fx.battle
    replacement_root = replacement_fx.target
    replacement_root_unit = replacement_fx.target_unit
    replacement_member_one, replacement_member_two = (
        replacement_fx.defenders[1][0],
        replacement_fx.defenders[2][0],
    )
    replacement_root_id = int(replacement_root.id)
    replacement_member_one_id = int(replacement_member_one.id)
    replacement_member_two_id = int(replacement_member_two.id)
    replacement_member_one.loyalty = 90
    replacement_member_two.loyalty = 90
    replacement_member_one.leadership = 10
    replacement_member_two.leadership = 80

    replacement_force = replacement_state.get_force(int(replacement_root.force_id))
    if replacement_force is None:
        raise AssertionError('0x0805DD80 replacement fixture force missing')
    replacement_force_raw = bytearray(bytes(replacement_force.gba_runtime_raw_record))
    replacement_force_raw[0:2] = replacement_member_two_id.to_bytes(2, 'little')
    replacement_force.gba_runtime_raw_record = bytes(replacement_force_raw)
    replacement_force.head_officer_id = replacement_member_two_id

    replacement_runtime = bytearray(
        bytes(replacement_state.gba_officer_runtime_b_table_raw)
    )

    def replacement_record(officer_id: int) -> bytearray:
        start = (int(officer_id) - 1) * 0x1C
        return bytearray(replacement_runtime[start:start + 0x1C])

    def commit_replacement_record(officer: Any, raw: bytearray) -> None:
        officer_id = int(officer.id)
        start = (officer_id - 1) * 0x1C
        replacement_runtime[start:start + 0x1C] = raw
        officer.gba_runtime_b_raw_record = bytes(raw)
        officer.battle_runtime_x = int(raw[0x0A])
        officer.battle_runtime_y = int(raw[0x0B])
        officer.battle_runtime_mode_next_officer_id = (
            -1 if int.from_bytes(raw[0x0C:0x0E], 'little') == 0xFFFF
            else int.from_bytes(raw[0x0C:0x0E], 'little')
        )
        officer.linked_next_officer_id = (
            -1 if int.from_bytes(raw[0x0E:0x10], 'little') == 0xFFFF
            else int.from_bytes(raw[0x0E:0x10], 'little')
        )
        officer.linked_root_officer_id = int.from_bytes(raw[0x10:0x12], 'little')
        officer.battle_runtime_b12 = int.from_bytes(raw[0x12:0x14], 'little')
        officer.unit_soldiers = int(officer.battle_runtime_b12)
        officer.battle_runtime_b14 = int(raw[0x14])
        officer.battle_runtime_b15 = int(raw[0x15])
        officer.battle_runtime_b16 = int(raw[0x16])
        officer.battle_runtime_b17 = int(raw[0x17])
        officer.battle_runtime_b18 = int(raw[0x18])
        officer.battle_runtime_flags1a = int.from_bytes(raw[0x1A:0x1C], 'little')
        officer.battle_entry_battle_class = 3

    replacement_root_raw = replacement_record(replacement_root_id)
    replacement_root_raw[0x08:0x0A] = (0x0400).to_bytes(2, 'little')
    replacement_root_raw[0x0A:0x0C] = bytes((5, 4))
    replacement_root_raw[0x0C:0x0E] = (0xFFFF).to_bytes(2, 'little')
    replacement_root_raw[0x0E:0x10] = replacement_member_one_id.to_bytes(2, 'little')
    replacement_root_raw[0x10:0x12] = replacement_root_id.to_bytes(2, 'little')
    replacement_root_raw[0x12:0x14] = (1234).to_bytes(2, 'little')
    replacement_root_raw[0x14:0x19] = bytes((61, 72, 9, 83, 94))
    replacement_root_raw[0x1A:0x1C] = (0x3CA8).to_bytes(2, 'little')
    replacement_member_one_raw = replacement_record(replacement_member_one_id)
    replacement_member_one_raw[0x08:0x0A] = (0x0400).to_bytes(2, 'little')
    replacement_member_one_raw[0x0A:0x0C] = b'\xFF\xFF'
    replacement_member_one_raw[0x0C:0x0E] = (0xFFFF).to_bytes(2, 'little')
    replacement_member_one_raw[0x0E:0x10] = replacement_member_two_id.to_bytes(2, 'little')
    replacement_member_one_raw[0x10:0x12] = replacement_root_id.to_bytes(2, 'little')
    replacement_member_one_raw[0x12:0x14] = (333).to_bytes(2, 'little')
    replacement_member_one_raw[0x14:0x19] = bytes((31, 41, 7, 23, 43))
    replacement_member_one_raw[0x1A:0x1C] = (0x0408).to_bytes(2, 'little')
    replacement_member_two_raw = replacement_record(replacement_member_two_id)
    replacement_member_two_raw[0x08:0x0A] = (0x0400).to_bytes(2, 'little')
    replacement_member_two_raw[0x0A:0x0C] = b'\xFF\xFF'
    replacement_member_two_raw[0x0C:0x0E] = (0xFFFF).to_bytes(2, 'little')
    replacement_member_two_raw[0x0E:0x10] = (0xFFFF).to_bytes(2, 'little')
    replacement_member_two_raw[0x10:0x12] = replacement_root_id.to_bytes(2, 'little')
    replacement_member_two_raw[0x12:0x14] = (444).to_bytes(2, 'little')
    replacement_member_two_raw[0x14:0x19] = bytes((32, 42, 8, 33, 44))
    replacement_member_two_raw[0x1A:0x1C] = (0x0408).to_bytes(2, 'little')
    commit_replacement_record(replacement_root, replacement_root_raw)
    commit_replacement_record(replacement_member_one, replacement_member_one_raw)
    commit_replacement_record(replacement_member_two, replacement_member_two_raw)
    replacement_state.gba_officer_runtime_b_table_raw = bytes(replacement_runtime)

    replacement_root_unit.x = 5
    replacement_root_unit.y = 4
    replacement_root_unit.soldiers = 1234
    replacement_root_unit.morale = 61
    replacement_root_unit.training = 72
    replacement_root_unit.runtime_readiness_byte = 9
    replacement_root_unit.wait_recovery = 83
    replacement_root_unit.fire_arrow_uses_byte = 94
    replacement_root_unit.battle_runtime_flags1a = 0x3CA8
    replacement_root_unit.linked_root_officer_id = replacement_root_id
    replacement_root_unit.linked_member_officer_ids = [
        replacement_member_one_id,
        replacement_member_two_id,
    ]
    replacement_root_unit.mode_next_officer_id = -1
    replacement_root_unit.entry_battle_class = 3

    replacement_current = bytearray(
        bytes(replacement_battle.gba_current_city_work_raw)
    )
    replacement_current[0x06:0x08] = replacement_root_id.to_bytes(2, 'little')
    replacement_current[0x1E:0x20] = (0xFFFF).to_bytes(2, 'little')
    replacement_battle.gba_current_city_work_raw = bytes(replacement_current)
    replacement_state.gba_last_battle_current_city_work = bytes(replacement_current)
    replacement_battle.mode_first_officers = {3: replacement_root_id}
    replacement_battle.mode_next_by_officer = {replacement_root_id: -1}
    replacement_battle.linked_root_groups = {
        replacement_root_id: (replacement_member_one_id, replacement_member_two_id)
    }

    replacement_work = bytearray(
        bytes(replacement_battle.gba_current_battle_work_raw)
    )
    for cell_index in range(20 * 11):
        offset = 0x16 + cell_index * 2
        if int.from_bytes(replacement_work[offset:offset + 2], 'little') in {
            replacement_root_id,
            replacement_member_one_id,
            replacement_member_two_id,
        }:
            replacement_work[offset:offset + 2] = (0xFFFF).to_bytes(2, 'little')
    replacement_occupancy_offset = 0x16 + (4 * 20 + 5) * 2
    replacement_work[
        replacement_occupancy_offset:replacement_occupancy_offset + 2
    ] = replacement_root_id.to_bytes(2, 'little')
    replacement_battle.gba_current_battle_work_raw = bytes(replacement_work)
    replacement_state.gba_last_battle_current_battle_work = bytes(replacement_work)

    replacement_init = bytes(replacement_battle.battle_template_init_block)
    for hidden_id in (replacement_member_one_id, replacement_member_two_id):
        hidden_reset = battle_init_module.gba_battle_init_entry_reset_by_officer_080bb1e4(
            replacement_init,
            hidden_id,
            scene_active_0201ce48=1,
        )
        replacement_init = bytes(hidden_reset['raw'])
    battle_init_module.gba_battle_sync_init_work_raw(
        replacement_state,
        replacement_battle,
        replacement_init,
    )

    replacement_invalid_before = (
        battle_loop_module._battle_enemy_handler_state_snapshot(
            replacement_state,
            replacement_battle,
        ),
        int(rng.get_seed32()),
    )
    for invalid_manual_index in (None, 0xFFFF, 2):
        try:
            battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                replacement_state,
                replacement_battle,
                replacement_root_id,
                0,
                scene_active_0201ce48=1,
                scene_active_0201ce70=1,
                manual_linked_successor_selector_index_080bff08=(
                    invalid_manual_index
                ),
            )
        except ValueError as exc:
            if '0x080BFE8C' not in str(exc):
                raise AssertionError(
                    f'unexpected linked replacement input failure: {exc}'
                ) from exc
        else:
            raise AssertionError(
                '0x0805E618 -> 0x0805DAC4 accepted invalid linked manual '
                f'index {invalid_manual_index}'
            )
        replacement_invalid_after = (
            battle_loop_module._battle_enemy_handler_state_snapshot(
                replacement_state,
                replacement_battle,
            ),
            int(rng.get_seed32()),
        )
        if replacement_invalid_after != replacement_invalid_before:
            raise AssertionError(
                '0x0805E618 invalid linked manual index performed a partial '
                f'write: {invalid_manual_index}'
            )

    replacement_runtime_a_before = bytes(
        replacement_state.gba_officer_runtime_a_table_raw
    )
    replacement_global_before = bytes(replacement_state.gba_global_02013500_raw)
    replacement_rng_before = int(rng.get_seed32())
    replacement_route_before = repr((
        replacement_battle.route_score_grid,
        replacement_battle.route_reverse_dir_buffer,
        replacement_battle.route_work_snapshot,
        replacement_battle.last_route_build,
    ))
    replacement_trace = (
        battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            replacement_state,
            replacement_battle,
            replacement_root_id,
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            manual_linked_successor_selector_index_080bff08=1,
        )
    )
    replacement_selection = dict(
        replacement_trace.get('selection_0805dac4', {}) or {}
    )
    replacement_manual_widget = dict(
        replacement_selection.get(
            'manual_widget_080bfe8c_080bfab8_080bff08',
            {},
        )
        or {}
    )
    replacement_root_after = bytes(replacement_root.gba_runtime_b_raw_record)
    replacement_member_one_after = bytes(
        replacement_member_one.gba_runtime_b_raw_record
    )
    replacement_member_two_after = bytes(
        replacement_member_two.gba_runtime_b_raw_record
    )
    replacement_init_after = bytes(replacement_battle.battle_template_init_block)
    replacement_selected_slots = []
    for slot in range(battle_init_module.GBA_BATTLE_INIT_ENTRY_COUNT):
        entry_offset = battle_init_module.gba_battle_init_entry_offset(slot)
        if int.from_bytes(
            replacement_init_after[entry_offset + 0x08:entry_offset + 0x0A],
            'little',
        ) == replacement_member_two_id:
            replacement_selected_slots.append((slot, entry_offset))
    replacement_route_after = repr((
        replacement_battle.route_score_grid,
        replacement_battle.route_reverse_dir_buffer,
        replacement_battle.route_work_snapshot,
        replacement_battle.last_route_build,
    ))
    if (
        int(replacement_trace.get('entry_addr', 0)) != 0x0805DD80
        or replacement_selection.get('branch') != 'manual_two_candidate_080bfab8'
        or int(replacement_manual_widget.get('selected_index_u16', -1)) != 1
        or int(replacement_manual_widget.get('return_officer_id_u16', -1))
        != replacement_member_two_id
        or int(replacement_trace.get('replacement_officer_id', -1))
        != replacement_member_two_id
        or tuple(replacement_trace.get('linked_members_after', ()) or ())
        != (replacement_member_one_id,)
        or replacement_root_after[0x0A:0x0C] != b'\xFF\xFF'
        or replacement_root_after[0x12:0x17] != bytes(5)
        or replacement_root_after[0x17:0x19] != bytes((83, 94))
        or int.from_bytes(replacement_root_after[0x1A:0x1C], 'little') != 0x0480
        or int.from_bytes(replacement_member_one_after[0x0E:0x10], 'little') != 0xFFFF
        or int.from_bytes(replacement_member_one_after[0x10:0x12], 'little')
        != replacement_member_two_id
        or (int.from_bytes(replacement_member_one_after[0x08:0x0A], 'little') & 0x0400)
        or replacement_member_two_after[0x0A:0x0C] != bytes((5, 4))
        or int.from_bytes(replacement_member_two_after[0x0E:0x10], 'little')
        != replacement_member_one_id
        or int.from_bytes(replacement_member_two_after[0x10:0x12], 'little')
        != replacement_member_two_id
        or int.from_bytes(replacement_member_two_after[0x12:0x14], 'little') != 1234
        or replacement_member_two_after[0x14:0x19] != bytes((61, 72, 9, 33, 94))
        or int.from_bytes(replacement_member_two_after[0x1A:0x1C], 'little') != 0x3CA8
        or int.from_bytes(bytes(replacement_battle.gba_current_city_work_raw)[0x06:0x08], 'little')
        != replacement_member_two_id
        or int.from_bytes(bytes(replacement_battle.gba_current_city_work_raw)[0x1E:0x20], 'little')
        != replacement_root_id
        or int.from_bytes(
            bytes(replacement_battle.gba_current_battle_work_raw)[
                replacement_occupancy_offset:replacement_occupancy_offset + 2
            ],
            'little',
        ) != replacement_member_two_id
        or len(replacement_selected_slots) != 1
        or int.from_bytes(
            replacement_init_after[
                replacement_selected_slots[0][1] + 0x02:
                replacement_selected_slots[0][1] + 0x04
            ],
            'little',
        ) != 0x0A80
        or int.from_bytes(
            replacement_init_after[
                replacement_selected_slots[0][1] + 0x0A:
                replacement_selected_slots[0][1] + 0x0C
            ],
            'little',
        ) != 0
        or int.from_bytes(replacement_init_after[0x178:0x17A], 'little')
        != replacement_member_two_id
        or tuple(
            int(unit.officer_id) for unit in replacement_battle.units
            if int(unit.officer_id) in {
                replacement_root_id,
                replacement_member_one_id,
                replacement_member_two_id,
            }
        ) != (replacement_member_two_id,)
        or int(replacement_root_unit.officer_id) != replacement_member_two_id
        or tuple(replacement_root_unit.linked_member_officer_ids)
        != (replacement_member_one_id,)
        or bytes(replacement_state.gba_officer_runtime_a_table_raw)
        != replacement_runtime_a_before
        or bytes(replacement_state.gba_global_02013500_raw)
        != replacement_global_before
        or int(rng.get_seed32()) != replacement_rng_before
        or replacement_route_after != replacement_route_before
        or bool(replacement_trace.get('rng_changed', True))
        or not bool(replacement_trace.get('route_work_unchanged', False))
    ):
        raise AssertionError(
            f'0x0805DAC4 -> 0x0805DD80 linked replacement mismatch: {replacement_trace}'
        )

    def prepare_linked_successor_fixture(
        *,
        human_owner: bool,
        bit20: bool,
        successor_active: tuple[bool, ...],
        delegated: bool = False,
        force_head_replacement: bool = False,
    ) -> dict[str, object]:
        linked_member_count = 1 if len(successor_active) > 1 else 2
        fx = new_fixture(
            human_owner=human_owner,
            bit20=bit20,
            delegated=delegated,
            linked_member_count=linked_member_count,
            successor_root_count=len(successor_active),
        )
        state, battle = fx.state, fx.battle
        root, root_unit = fx.target, fx.target_unit
        linked_rows = fx.defenders[1:1 + linked_member_count]
        successor_start = 1 + linked_member_count
        successor_rows = fx.defenders[
            successor_start:successor_start + len(successor_active)
        ]
        replacement, replacement_unit = linked_rows[0]
        remaining = linked_rows[1][0] if len(linked_rows) > 1 else None
        replacement.loyalty = 100
        if remaining is not None:
            remaining.loyalty = 1

        force = state.get_force(int(root.force_id))
        if force is None:
            raise AssertionError('linked-successor fixture owner force missing')
        force_head_id = (
            int(replacement.id)
            if force_head_replacement
            else int(
                remaining.id
                if remaining is not None
                else successor_rows[0][0].id
            )
        )
        force_raw = bytearray(bytes(force.gba_runtime_raw_record))
        force_raw[0:2] = force_head_id.to_bytes(2, 'little')
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = force_head_id

        runtime = bytearray(bytes(state.gba_officer_runtime_b_table_raw))
        init_raw = bytes(battle.battle_template_init_block)
        for member, _member_unit in linked_rows:
            reset = battle_init_module.gba_battle_init_entry_reset_by_officer_080bb1e4(
                init_raw,
                int(member.id),
                scene_active_0201ce48=1,
            )
            init_raw = bytes(reset['raw'])
        for (successor, successor_unit), active in zip(
            successor_rows,
            successor_active,
        ):
            successor_id = int(successor.id)
            start = (successor_id - 1) * 0x1C
            raw = bytearray(runtime[start:start + 0x1C])
            raw[0x08:0x0A] = (
                int.from_bytes(raw[0x08:0x0A], 'little') | 0x0400
            ).to_bytes(2, 'little')
            flags = int.from_bytes(raw[0x1A:0x1C], 'little')
            flags = (flags | 0x0008) if active else (flags & ~0x0008)
            raw[0x1A:0x1C] = int(flags).to_bytes(2, 'little')
            runtime[start:start + 0x1C] = raw
            successor.gba_runtime_b_raw_record = bytes(raw)
            successor.battle_runtime_flags1a = int(flags)
            successor_unit.battle_runtime_flags1a = int(flags)
            active_write = (
                battle_init_module.gba_battle_init_entry_active_write_by_officer(
                    init_raw,
                    successor_id,
                    active=bool(active),
                )
            )
            if not bool(active_write.get('real_entry', False)):
                raise AssertionError(
                    f'linked-successor fixture init entry missing for {successor_id}'
                )
            init_raw = bytes(active_write['raw'])
        state.gba_officer_runtime_b_table_raw = bytes(runtime)
        battle_work = bytearray(bytes(battle.gba_current_battle_work_raw))
        fixture_ids = {
            int(root.id),
            *(int(member.id) for member, _unit in linked_rows),
            *(int(successor.id) for successor, _unit in successor_rows),
        }
        for cell_index in range(20 * 11):
            offset = 0x16 + cell_index * 2
            occupant = int.from_bytes(battle_work[offset:offset + 2], 'little')
            if occupant in fixture_ids:
                battle_work[offset:offset + 2] = (0xFFFF).to_bytes(2, 'little')
        visible_rows = ((root, root_unit), *tuple(successor_rows))
        visible_cells: set[tuple[int, int]] = set()
        for visible, visible_unit in visible_rows:
            x, y = int(visible_unit.x), int(visible_unit.y)
            if not (0 <= x < 20 and 0 <= y < 11) or (x, y) in visible_cells:
                raise AssertionError(
                    f'linked-successor fixture invalid visible cell {visible.id}@{x},{y}'
                )
            visible_cells.add((x, y))
            offset = 0x16 + (y * 20 + x) * 2
            battle_work[offset:offset + 2] = int(visible.id).to_bytes(2, 'little')
        battle.gba_current_battle_work_raw = bytes(battle_work)
        state.gba_last_battle_current_battle_work = bytes(battle_work)
        battle_init_module.gba_battle_sync_init_work_raw(state, battle, init_raw)
        return {
            'fx': fx,
            'state': state,
            'battle': battle,
            'root': root,
            'root_unit': root_unit,
            'replacement': replacement,
            'replacement_unit': replacement_unit,
            'remaining': remaining,
            'successors': tuple(row[0] for row in successor_rows),
            'linked_manual_index': 0 if linked_member_count == 2 else None,
        }

    def linked_successor_side_effect_snapshot(case: dict[str, object]) -> tuple[object, ...]:
        state = case['state']
        battle = case['battle']
        return (
            bytes(state.gba_officer_runtime_a_table_raw),
            bytes(state.gba_global_02013500_raw),
            int(rng.get_seed32()),
            repr((
                battle.route_score_grid,
                battle.route_reverse_dir_buffer,
                battle.route_work_snapshot,
                battle.last_route_build,
            )),
        )

    append_case = prepare_linked_successor_fixture(
        human_owner=True,
        bit20=False,
        successor_active=(True,),
    )
    append_before = linked_successor_side_effect_snapshot(append_case)
    append_root = append_case['root']
    append_replacement = append_case['replacement']
    append_successor = append_case['successors'][0]
    append_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
        append_case['state'],
        append_case['battle'],
        int(append_root.id),
        0,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        manual_linked_successor_selector_index_080bff08=0,
    )
    append_after = linked_successor_side_effect_snapshot(append_case)
    if (
        int(append_trace.get('replacement_officer_id', -1))
        != int(append_replacement.id)
        or tuple(
            append_trace.get(
                'same_mode_chain_after_initial_replacement_0805a924',
                (),
            )
            or ()
        ) != (int(append_successor.id), int(append_replacement.id))
        or tuple(append_trace.get('same_mode_chain_after_0805dbfc', ()) or ())
        != (int(append_successor.id), int(append_replacement.id))
        or bool(append_trace.get('dbfc_count_scan_08040834_called', True))
        or int(append_trace.get('promoted_successor_officer_id', 0)) != 0xFFFF
        or int.from_bytes(
            bytes(append_replacement.gba_runtime_b_raw_record)[0x1A:0x1C],
            'little',
        ) & 0x0020
        or not (
            int.from_bytes(
                bytes(append_successor.gba_runtime_b_raw_record)[0x08:0x0A],
                'little',
            )
            & 0x0400
        )
        or append_before != append_after
    ):
        raise AssertionError(
            f'0x0805DD80 normal append/bit20-zero mismatch: {append_trace}'
        )

    inactive_head_case = prepare_linked_successor_fixture(
        human_owner=True,
        bit20=True,
        successor_active=(False,),
    )
    inactive_before = linked_successor_side_effect_snapshot(inactive_head_case)
    inactive_root = inactive_head_case['root']
    inactive_replacement = inactive_head_case['replacement']
    inactive_successor = inactive_head_case['successors'][0]
    inactive_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
        inactive_head_case['state'],
        inactive_head_case['battle'],
        int(inactive_root.id),
        0,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        manual_linked_successor_selector_index_080bff08=0,
    )
    inactive_after = linked_successor_side_effect_snapshot(inactive_head_case)
    inactive_init = battle_init_module.gba_battle_init_entry_active_read_by_officer_080bb5f4(
        bytes(inactive_head_case['battle'].battle_template_init_block),
        int(inactive_successor.id),
    )
    inactive_selection = dict(
        inactive_trace.get('successor_selection_0805dc8e_0805d8b4', {}) or {}
    )
    inactive_successor_flags = int.from_bytes(
        bytes(inactive_successor.gba_runtime_b_raw_record)[0x1A:0x1C],
        'little',
    )
    if (
        tuple(inactive_trace.get('active_candidate_ids_08040834', ()) or ())
        != (int(inactive_replacement.id),)
        or inactive_selection.get('branch')
        != 'count_one_uses_current_head_0805dc66_quirk'
        or not bool(inactive_selection.get('current_head_may_be_inactive', False))
        or int(inactive_trace.get('promoted_successor_officer_id', -1))
        != int(inactive_successor.id)
        or tuple(inactive_trace.get('same_mode_chain_after_0805dbfc', ()) or ())
        != (int(inactive_successor.id), int(inactive_replacement.id))
        or not (inactive_successor_flags & 0x0020)
        or (inactive_successor_flags & 0x0008)
        or int.from_bytes(
            bytes(inactive_successor.gba_runtime_b_raw_record)[0x08:0x0A],
            'little',
        ) & 0x0400
        or int(inactive_init.get('active_value', -1)) != 0
        or inactive_before != inactive_after
    ):
        raise AssertionError(
            f'0x0805DC66 inactive-current-head quirk mismatch: {inactive_trace}'
        )

    automatic_case = prepare_linked_successor_fixture(
        human_owner=False,
        bit20=True,
        successor_active=(True, True),
    )
    automatic_before = linked_successor_side_effect_snapshot(automatic_case)
    automatic_root = automatic_case['root']
    automatic_replacement = automatic_case['replacement']
    automatic_successors = automatic_case['successors']
    automatic_candidates = (
        int(automatic_successors[0].id),
        int(automatic_successors[1].id),
        int(automatic_replacement.id),
    )
    expected_automatic = battle_loop_module._battle_ordinary_successor_auto_select_0805d8b4(
        automatic_case['state'],
        automatic_candidates,
    )
    automatic_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
        automatic_case['state'],
        automatic_case['battle'],
        int(automatic_root.id),
        0,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    automatic_after = linked_successor_side_effect_snapshot(automatic_case)
    automatic_selected = int(expected_automatic.get('return_value_u16', 0xFFFF))
    automatic_final = (
        automatic_selected,
        *tuple(value for value in automatic_candidates if value != automatic_selected),
    )
    automatic_selection = dict(
        automatic_trace.get('successor_selection_0805dc8e_0805d8b4', {}) or {}
    )
    automatic_successor_bit400 = tuple(
        bool(
            int.from_bytes(
                bytes(successor.gba_runtime_b_raw_record)[0x08:0x0A],
                'little',
            )
            & 0x0400
        )
        for successor in automatic_successors
    )
    if (
        int(
            dict(automatic_trace.get('selection_0805dac4', {}) or {}).get(
                'selected_officer_id',
                -1,
            )
        ) != int(automatic_replacement.id)
        or tuple(automatic_trace.get('active_candidate_ids_08040834', ()) or ())
        != automatic_candidates
        or int(automatic_trace.get('promoted_successor_officer_id', -1))
        != automatic_selected
        or tuple(automatic_trace.get('same_mode_chain_after_0805dbfc', ()) or ())
        != automatic_final
        or int(automatic_selection.get('entry_addr', 0)) != 0x0805D8B4
        or automatic_successor_bit400
        != tuple(int(successor.id) != automatic_selected for successor in automatic_successors)
        or automatic_before != automatic_after
    ):
        raise AssertionError(
            f'0x0805DD80 automatic successor selection mismatch: {automatic_trace}'
        )

    for manual_index, expected_position in ((0, 0), (2, 2)):
        manual_case = prepare_linked_successor_fixture(
            human_owner=True,
            bit20=True,
            successor_active=(True, True),
        )
        manual_before = linked_successor_side_effect_snapshot(manual_case)
        manual_root = manual_case['root']
        manual_replacement = manual_case['replacement']
        manual_successors = manual_case['successors']
        manual_candidates = (
            int(manual_successors[0].id),
            int(manual_successors[1].id),
            int(manual_replacement.id),
        )
        manual_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            manual_case['state'],
            manual_case['battle'],
            int(manual_root.id),
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            manual_successor_selector_index_080af594=manual_index,
        )
        manual_after = linked_successor_side_effect_snapshot(manual_case)
        manual_selected = manual_candidates[expected_position]
        manual_final = (
            manual_selected,
            *tuple(value for value in manual_candidates if value != manual_selected),
        )
        manual_selection = dict(
            manual_trace.get('successor_selection_0805dc8e_0805d8b4', {}) or {}
        )
        manual_successor_bit400 = tuple(
            bool(
                int.from_bytes(
                    bytes(successor.gba_runtime_b_raw_record)[0x08:0x0A],
                    'little',
                )
                & 0x0400
            )
            for successor in manual_successors
        )
        if (
            int(manual_selection.get('selector_index_u16', -1)) != manual_index
            or int(manual_trace.get('promoted_successor_officer_id', -1))
            != manual_selected
            or tuple(manual_trace.get('same_mode_chain_after_0805dbfc', ()) or ())
            != manual_final
            or not bool(
                manual_trace.get(
                    'manual_selector_index_consumed_080af594',
                    False,
                )
            )
            or manual_successor_bit400
            != tuple(int(successor.id) != manual_selected for successor in manual_successors)
            or manual_before != manual_after
        ):
            raise AssertionError(
                f'0x0805DD80 manual successor index {manual_index} mismatch: '
                f'{manual_trace}'
            )

    for invalid_successor_index in (None, 0xFFFF, 3):
        invalid_case = prepare_linked_successor_fixture(
            human_owner=True,
            bit20=True,
            successor_active=(True, True),
        )
        invalid_state = invalid_case['state']
        invalid_battle = invalid_case['battle']
        invalid_root = invalid_case['root']
        invalid_before = (
            battle_loop_module._battle_enemy_handler_state_snapshot(
                invalid_state,
                invalid_battle,
            ),
            int(rng.get_seed32()),
        )
        try:
            battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
                invalid_state,
                invalid_battle,
                int(invalid_root.id),
                0,
                scene_active_0201ce48=1,
                scene_active_0201ce70=1,
                manual_successor_selector_index_080af594=invalid_successor_index,
            )
        except ValueError as exc:
            if (
                '0x080AF594' not in str(exc)
                and '0x0805DC8E' not in str(exc)
            ):
                raise AssertionError(
                    f'unexpected linked DBFC manual failure: {exc}'
                ) from exc
        else:
            raise AssertionError(
                '0x0805DD80 accepted invalid DBFC manual index '
                f'{invalid_successor_index}'
            )
        invalid_after = (
            battle_loop_module._battle_enemy_handler_state_snapshot(
                invalid_state,
                invalid_battle,
            ),
            int(rng.get_seed32()),
        )
        if invalid_after != invalid_before:
            raise AssertionError(
                '0x0805DD80 invalid DBFC manual index performed a partial '
                f'write: {invalid_successor_index}'
            )

    prepend_case = prepare_linked_successor_fixture(
        human_owner=True,
        bit20=False,
        successor_active=(True,),
        force_head_replacement=True,
    )
    prepend_root = prepend_case['root']
    prepend_replacement = prepend_case['replacement']
    prepend_successor = prepend_case['successors'][0]
    prepend_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
        prepend_case['state'],
        prepend_case['battle'],
        int(prepend_root.id),
        0,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        manual_linked_successor_selector_index_080bff08=0,
    )
    if (
        not bool(prepend_trace.get('replacement_is_force_head_08009040', False))
        or not bool(prepend_trace.get('replacement_initial_prepend_0805a924', False))
        or tuple(
            prepend_trace.get(
                'same_mode_chain_after_initial_replacement_0805a924',
                (),
            )
            or ()
        ) != (int(prepend_replacement.id), int(prepend_successor.id))
        or tuple(prepend_trace.get('same_mode_chain_after_0805dbfc', ()) or ())
        != (int(prepend_replacement.id), int(prepend_successor.id))
    ):
        raise AssertionError(
            f'0x0805A924 force-head prepend mismatch: {prepend_trace}'
        )

    ordinary_quirk_fx = new_fixture(
        human_owner=True,
        bit20=True,
        successor_root_count=2,
    )
    ordinary_state = ordinary_quirk_fx.state
    ordinary_battle = ordinary_quirk_fx.battle
    ordinary_root = ordinary_quirk_fx.target
    ordinary_successors = tuple(row[0] for row in ordinary_quirk_fx.defenders[1:3])
    ordinary_head, ordinary_active = ordinary_successors
    ordinary_force = ordinary_state.get_force(int(ordinary_root.force_id))
    ordinary_force_raw = bytearray(bytes(ordinary_force.gba_runtime_raw_record))
    ordinary_force_raw[0:2] = int(ordinary_head.id).to_bytes(2, 'little')
    ordinary_force.gba_runtime_raw_record = bytes(ordinary_force_raw)
    ordinary_force.head_officer_id = int(ordinary_head.id)
    ordinary_runtime = bytearray(bytes(ordinary_state.gba_officer_runtime_b_table_raw))
    ordinary_head_start = (int(ordinary_head.id) - 1) * 0x1C
    ordinary_head_raw = bytearray(
        ordinary_runtime[ordinary_head_start:ordinary_head_start + 0x1C]
    )
    ordinary_head_flags = (
        int.from_bytes(ordinary_head_raw[0x1A:0x1C], 'little') & ~0x0008
    )
    ordinary_head_raw[0x1A:0x1C] = int(ordinary_head_flags).to_bytes(2, 'little')
    ordinary_runtime[
        ordinary_head_start:ordinary_head_start + 0x1C
    ] = ordinary_head_raw
    ordinary_state.gba_officer_runtime_b_table_raw = bytes(ordinary_runtime)
    ordinary_head.gba_runtime_b_raw_record = bytes(ordinary_head_raw)
    ordinary_head.battle_runtime_flags1a = int(ordinary_head_flags)
    ordinary_head_unit = next(
        unit
        for unit in ordinary_battle.units
        if int(unit.officer_id) == int(ordinary_head.id)
    )
    ordinary_head_unit.battle_runtime_flags1a = int(ordinary_head_flags)
    ordinary_init = battle_init_module.gba_battle_init_entry_active_write_by_officer(
        bytes(ordinary_battle.battle_template_init_block),
        int(ordinary_head.id),
        active=False,
    )
    battle_init_module.gba_battle_sync_init_work_raw(
        ordinary_state,
        ordinary_battle,
        bytes(ordinary_init['raw']),
    )
    ordinary_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
        ordinary_state,
        ordinary_battle,
        int(ordinary_root.id),
        0,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    ordinary_selection = dict(
        ordinary_trace.get('successor_selection_0805dc8e_0805d8b4', {}) or {}
    )
    ordinary_head_after_flags = int.from_bytes(
        bytes(ordinary_head.gba_runtime_b_raw_record)[0x1A:0x1C],
        'little',
    )
    if (
        tuple(ordinary_trace.get('active_candidate_ids_08040834', ()) or ())
        != (int(ordinary_active.id),)
        or ordinary_selection.get('branch')
        != 'count_one_uses_current_head_0805dc66_quirk'
        or int(ordinary_trace.get('promoted_successor_officer_id', -1))
        != int(ordinary_head.id)
        or not bool(ordinary_selection.get('current_head_may_be_inactive', False))
        or not (ordinary_head_after_flags & 0x0020)
        or (ordinary_head_after_flags & 0x0008)
    ):
        raise AssertionError(
            f'ordinary 0x0805DC66 current-head quirk mismatch: {ordinary_trace}'
        )

    direct_fx = new_fixture(human_owner=True)
    direct_state, direct_battle = direct_fx.state, direct_fx.battle
    direct_actor_id = int(direct_fx.target.id)
    direct_runtime_a = bytes(direct_state.gba_officer_runtime_a_table_raw)
    direct_global = bytes(direct_state.gba_global_02013500_raw)
    direct_city_table = bytes(direct_state.gba_city_runtime_table_raw)
    direct_rng = int(rng.get_seed32())
    direct_route = repr((direct_battle.route_score_grid, direct_battle.route_reverse_dir_buffer,
                         direct_battle.route_work_snapshot, direct_battle.last_route_build))
    direct_trace = gba_battle_player_unit_no_city_exit_0805815c(
        direct_state,
        direct_battle,
        direct_actor_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=0,
    )
    selector = dict(direct_trace.get("selector_08057aa8", {}) or {})
    prompt = dict(direct_trace.get("prompt_cache_0200fdc8", {}) or {})
    group_exit = dict(direct_trace.get("group_exit_08057a20", {}) or {})
    if (
        int(selector.get("group_exit_call_site", 0)) != 0x08057CD2
        or int(selector.get("candidate_count", -1)) != 0
        or int(selector.get("return_value", 0)) != 1
        or len(tuple(prompt.get("writes", ()) or ())) != 3
        or not bool(group_exit.get("ok", False))
        or int(group_exit.get("battle_side_completion_bit", 0)) != 0x02
    ):
        raise AssertionError(f"0x0805815C human no-city direct bridge mismatch: {direct_trace}")
    direct_route_after = repr((direct_battle.route_score_grid, direct_battle.route_reverse_dir_buffer,
                               direct_battle.route_work_snapshot, direct_battle.last_route_build))
    if (
        bytes(direct_state.gba_officer_runtime_a_table_raw) != direct_runtime_a
        or bytes(direct_state.gba_global_02013500_raw) != direct_global
        or bytes(direct_state.gba_city_runtime_table_raw) != direct_city_table
        or int(rng.get_seed32()) != direct_rng
        or direct_route_after != direct_route
    ):
        raise AssertionError("0x0805815C touched runtime-A/global/city/RNG/route work")

    for label, human_owner, delegated in (
        ("automatic", False, False),
        ("delegated", True, True),
    ):
        bit20_fx = new_fixture(
            human_owner=human_owner,
            bit20=True,
            delegated=delegated,
        )
        bit20_state, bit20_battle = bit20_fx.state, bit20_fx.battle
        bit20_actor_id = int(bit20_fx.target.id)
        runtime_a_before = bytes(bit20_state.gba_officer_runtime_a_table_raw)
        global_before = bytes(bit20_state.gba_global_02013500_raw)
        city_before = bytes(bit20_state.gba_city_runtime_table_raw)
        rng_before = int(rng.get_seed32())
        route_before = repr((
            bit20_battle.route_score_grid,
            bit20_battle.route_reverse_dir_buffer,
            bit20_battle.route_work_snapshot,
            bit20_battle.last_route_build,
        ))
        bit20_trace = gba_battle_player_unit_no_city_exit_0805815c(
            bit20_state,
            bit20_battle,
            bit20_actor_id,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
        )
        bit20_selector = dict(bit20_trace.get("selector_08057aa8", {}) or {})
        bit20_loop = dict(bit20_trace.get("unit_loop_08058064", {}) or {})
        bit20_result = dict(bit20_trace.get("result_state_write_0200f450_5_6", {}) or {})
        if (
            int(dict(bit20_trace.get("current_officer_bit20_0805bea8", {}) or {}).get("return_value", 0)) != 1
            or int(bit20_selector.get("group_exit_call_site", 0)) != 0x08057CB8
            or tuple(bit20_selector.get("args", ()) or ())[-1:] != (1,)
            or int(bit20_loop.get("entry_addr", 0)) != GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR
            or int(bit20_loop.get("selector_r3_first", -1)) != 1
            or int(bit20_loop.get("selector_08057aa8_return_value", 0)) != 1
            or int(bit20_loop.get("next_head_0803fe9c", 0)) != 0xFFFF
            or not bool(bit20_loop.get("support_rings_empty", False))
            or int(bit20_loop.get("same_side_support_runner_addr", 0)) != GBA_BATTLE_SAME_SIDE_NON_PRIMARY_RETREAT_FOLLOWUP_ADDR
            or tuple(bit20_result.get("after", ()) or ()) != (0, 2)
            or bytes(bit20_battle.gba_current_battle_work_raw)[0x05:0x07] != b"\x00\x02"
            or bytes(bit20_state.gba_last_battle_current_battle_work)[0x05:0x07] != b"\x00\x02"
        ):
            raise AssertionError(f"0x0805815C bit20 {label} loop/result mismatch: {bit20_trace}")
        route_after = repr((
            bit20_battle.route_score_grid,
            bit20_battle.route_reverse_dir_buffer,
            bit20_battle.route_work_snapshot,
            bit20_battle.last_route_build,
        ))
        if (
            bytes(bit20_state.gba_officer_runtime_a_table_raw) != runtime_a_before
            or bytes(bit20_state.gba_global_02013500_raw) != global_before
            or bytes(bit20_state.gba_city_runtime_table_raw) != city_before
            or int(rng.get_seed32()) != rng_before
            or route_after != route_before
        ):
            raise AssertionError(f"0x0805815C bit20 {label} touched runtime-A/global/city/RNG/route work")

    support_fx = new_fixture(
        human_owner=False,
        bit20=True,
        support_root_count=1,
    )
    support_actor = support_fx.defenders[-1][0]
    support_trace = gba_battle_player_unit_no_city_exit_0805815c(
        support_fx.state,
        support_fx.battle,
        int(support_fx.target.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
    )
    support_loop = dict(support_trace.get('unit_loop_08058064', {}) or {})
    support_runner = dict(
        support_loop.get('same_side_support_runner_trace', {}) or {}
    )
    support_rows = tuple(support_runner.get('applied_rows', ()) or ())
    parent_preflight = dict(
        support_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    support_current = bytes(support_fx.battle.gba_current_city_work_raw)
    if (
        bool(support_loop.get('support_rings_empty', True))
        or tuple(support_loop.get('native_apply_order', ()) or ())
        != (
            'primary_ring_08058064',
            'support_runner_08057f54',
            'result_writer_0805811a',
        )
        or len(support_rows) != 1
        or support_rows[0].get('branch') != 'no_city_08057a20'
        or int(support_rows[0].get('officer_id', -1)) != int(support_actor.id)
        or not bool(parent_preflight.get('performed', False))
        or not bool(parent_preflight.get('preflight_commit_rng_match', False))
        or tuple(parent_preflight.get('trial_result_write_after', ()) or ())
        != (0, 2)
        or int.from_bytes(support_current[0x06:0x08], 'little') != 0xFFFF
        or int.from_bytes(support_current[0x08:0x0A], 'little') != 0xFFFF
        or bytes(support_fx.battle.gba_current_battle_work_raw)[0x05:0x07]
        != b'\x00\x02'
        or bytes(support_fx.target.gba_runtime_b_raw_record)[0x0A:0x0C]
        != b'\xFF\xFF'
        or bytes(support_actor.gba_runtime_b_raw_record)[0x0A:0x0C]
        != b'\xFF\xFF'
    ):
        raise AssertionError(
            f'0x08058064 nonempty support-ring parent apply mismatch: {support_trace}'
        )

    failure_fx = new_fixture(
        human_owner=False,
        bit20=True,
        support_root_count=1,
        support_supply_bit=True,
    )
    failure_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        failure_fx.state,
        failure_fx.battle,
    )
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            failure_fx.state,
            failure_fx.battle,
            int(failure_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
        )
    except ValueError as exc:
        if '0x0040' not in str(exc):
            raise AssertionError(
                f'0x08058064 unexpected support preflight failure: {exc}'
            ) from exc
    else:
        raise AssertionError(
            '0x08058064 accepted an unsupported support supply-carry branch'
        )
    failure_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        failure_fx.state,
        failure_fx.battle,
    )
    failure_diff = battle_loop_module._battle_enemy_handler_snapshot_diff(
        failure_before,
        failure_after,
    )
    if any(
        tuple(failure_diff.get(key, ()) or ())
        for key in (
            'runtime_a_changed_offsets',
            'runtime_b_changed_offsets',
            'city_table_changed_offsets',
            'current_city_work_changed_offsets',
            'current_battle_work_changed_offsets',
            'init_work_changed_offsets',
            'battle_global_changed_offsets',
        )
    ) or bool(failure_diff.get('rng_changed', True)) or not bool(
        failure_diff.get('route_work_unchanged', False)
    ) or tuple(failure_diff.get('changed_unit_ids', ()) or ()):
        raise AssertionError(
            f'0x08058064 support failure left primary partial writes: {failure_diff}'
        )

    def manual_gameplay_snapshot(fx: BattleFixture) -> tuple[object, ...]:
        return (
            bytes(fx.state.gba_officer_runtime_a_table_raw),
            bytes(fx.state.gba_officer_runtime_b_table_raw),
            bytes(fx.state.gba_city_runtime_table_raw),
            bytes(fx.state.gba_global_02013500_raw),
            bytes(fx.battle.gba_current_city_work_raw),
            bytes(fx.battle.gba_current_battle_work_raw),
            bytes(fx.battle.battle_template_init_block),
            int(fx.battle.battle_result_winner_side_0200f450_5),
            int(fx.battle.battle_result_state_0200f450_6),
            int(rng.get_seed32()),
            repr((
                fx.battle.route_score_grid,
                fx.battle.route_reverse_dir_buffer,
                fx.battle.route_work_snapshot,
                fx.battle.last_route_build,
            )),
        )

    pre_cancel_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    pre_cancel_before = manual_gameplay_snapshot(pre_cancel_fx)
    pre_cancel = gba_battle_player_unit_no_city_exit_0805815c(
        pre_cancel_fx.state,
        pre_cancel_fx.battle,
        int(pre_cancel_fx.target.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0xFF,
    )
    pre_manual = dict(pre_cancel.get("manual_control_08057d54_08058064", {}) or {})
    pre_selector = dict(pre_cancel.get("selector_08057aa8", {}) or {})
    if (
        pre_cancel.get("branch") != "bit20_manual_preselector_cancel_08058278"
        or bool(pre_cancel.get("applied", True))
        or tuple(pre_manual.get("candidate_tags", ()) or ()) != (0x0A, 0x0D, 0x0F)
        or tuple(pre_manual.get("menu_stack_args", ()) or ()) != (4, 1)
        or int(pre_manual.get("menu_return_u8", 0)) != 0xFF
        or bool(pre_selector.get("called", True))
        or manual_gameplay_snapshot(pre_cancel_fx) != pre_cancel_before
    ):
        raise AssertionError(f"0x08057D54 preselector cancel mismatch: {pre_cancel}")

    city_cancel_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    city_cancel_before = manual_gameplay_snapshot(city_cancel_fx)
    city_cancel_top = battle_loop_module._battle_primary_handler_080cbb40(
        city_cancel_fx.state,
        city_cancel_fx.battle,
        1,
        {"executable_unit_no_city_exit_0805815c": {
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 1,
            "prompt_cache_initialized_0200fdd0": 1,
            "manual_preselector_result_080bf948": 0,
            "manual_city_selector_result_080bf7d8": 0xFF,
        }},
    )
    city_cancel_tail = dict(city_cancel_top.get("lower_tail", {}) or {})
    city_cancel = dict(city_cancel_tail.get("trace", {}) or {})
    city_selector = dict(city_cancel.get("selector_08057aa8", {}) or {})
    if (
        int(city_cancel_top.get("handler_addr", 0)) != 0x08058EE8
        or int(city_cancel_top.get("return_value", -1)) != 0
        or city_cancel_tail.get("call_mode") != "executable_handler"
        or city_cancel.get("branch") != "bit20_manual_city_selector_cancel_080580fa"
        or bool(city_cancel.get("applied", True))
        or not bool(city_selector.get("called", False))
        or tuple(city_selector.get("candidate_tags", ()) or ()) != (0x0A, 0x0D, 0x0F)
        or tuple(city_selector.get("args", ()) or ())[-1:] != (0,)
        or tuple(city_selector.get("menu_stack_args", ()) or ()) != (4, 0)
        or int(city_selector.get("return_value", -1)) != 0
        or bool(city_selector.get("apply_0805b044_0805c194_0805746c_called", True))
        or manual_gameplay_snapshot(city_cancel_fx) != city_cancel_before
    ):
        raise AssertionError(f"0x08057AA8 manual city cancel mismatch: {city_cancel_top}")

    selected_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    selected_city_id = int(selected_fx.state.get_city(
        int(selected_fx.battle.current_battle_city_id)
    ).connected_cities[0])
    selected_actor = selected_fx.target
    selected_actor_unit = selected_fx.target_unit
    selected_enemy_unit = selected_fx.actor_unit
    selected_actor.martial = 1
    selected_actor.intelligence = 1
    selected_actor.battle_runtime_x = 5
    selected_actor.battle_runtime_y = 5
    selected_actor_unit.x = 5
    selected_actor_unit.y = 5
    selected_runtime_b = bytearray(bytes(selected_fx.state.gba_officer_runtime_b_table_raw))
    selected_runtime_b_start = (int(selected_actor.id) - 1) * 0x1C
    selected_runtime_b_record = bytearray(
        selected_runtime_b[selected_runtime_b_start:selected_runtime_b_start + 0x1C]
    )
    selected_runtime_b_record[0x0A] = 5
    selected_runtime_b_record[0x0B] = 5
    selected_runtime_b[selected_runtime_b_start:selected_runtime_b_start + 0x1C] = selected_runtime_b_record
    selected_fx.state.gba_officer_runtime_b_table_raw = bytes(selected_runtime_b)
    selected_actor.gba_runtime_b_raw_record = bytes(selected_runtime_b_record)
    selected_battle_work = bytearray(bytes(selected_fx.battle.gba_current_battle_work_raw))
    for cell_index in range(20 * 11):
        occupancy_offset = 0x16 + cell_index * 2
        if int.from_bytes(selected_battle_work[occupancy_offset:occupancy_offset + 2], "little") == int(selected_actor.id):
            selected_battle_work[occupancy_offset:occupancy_offset + 2] = (0xFFFF).to_bytes(2, "little")
    selected_occupancy_offset = 0x16 + (5 * 20 + 5) * 2
    selected_battle_work[selected_occupancy_offset:selected_occupancy_offset + 2] = int(selected_actor.id).to_bytes(2, "little")
    selected_fx.battle.gba_current_battle_work_raw = bytes(selected_battle_work)
    selected_fx.state.gba_last_battle_current_battle_work = bytes(selected_battle_work)
    adjacent = gba_battle_project_neighbor(
        selected_fx.battle.terrain_low_layer,
        int(selected_actor_unit.x),
        int(selected_actor_unit.y),
        1,
        mode=1,
    )
    if not bool(adjacent.get("ok", False)):
        raise AssertionError("0x0805746C selected-city fixture has no adjacent enemy cell")
    selected_enemy_unit.x = int(adjacent["x"])
    selected_enemy_unit.y = int(adjacent["y"])
    selected_runtime_a = bytearray(bytes(selected_fx.state.gba_officer_runtime_a_table_raw))
    selected_runtime_a_start = (int(selected_actor.id) - 1) * 0x14
    selected_runtime_a_record = bytearray(
        selected_runtime_a[selected_runtime_a_start:selected_runtime_a_start + 0x14]
    )
    selected_runtime_a_record[0x04:0x08] = bytes(4)
    selected_runtime_a[selected_runtime_a_start:selected_runtime_a_start + 0x14] = selected_runtime_a_record
    selected_fx.state.gba_officer_runtime_a_table_raw = bytes(selected_runtime_a)
    selected_actor.gba_runtime_a_raw_record = bytes(selected_runtime_a_record)
    selected_runtime_a_before = bytes(selected_fx.state.gba_officer_runtime_a_table_raw)
    selected_city_before = bytes(selected_fx.state.gba_city_runtime_table_raw)
    selected_global_before = bytes(selected_fx.state.gba_global_02013500_raw)
    selected_route_before = repr((
        selected_fx.battle.route_score_grid,
        selected_fx.battle.route_reverse_dir_buffer,
        selected_fx.battle.route_work_snapshot,
        selected_fx.battle.last_route_build,
    ))
    selected_rng_before = int(rng.get_seed32())
    selected_rng_after = (1103515245 * selected_rng_before + 12345) & 0x7FFFFFFF
    selected = gba_battle_player_unit_no_city_exit_0805815c(
        selected_fx.state,
        selected_fx.battle,
        int(selected_actor.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=selected_city_id,
    )
    selected_selector = dict(selected.get("selector_08057aa8", {}) or {})
    selected_apply = dict(selected.get("selected_city_apply_0805746c", {}) or {})
    selected_score = dict(selected_apply.get("pursuit_score", {}) or {})
    selected_writeback = dict(selected_apply.get("writeback_080572a0", {}) or {})
    selected_defeat = dict(selected.get("defeated_apply_0805e788", {}) or {})
    selected_result = dict(selected.get("result_state_write_0200f450_5_6", {}) or {})
    if (
        selected.get("branch") != "bit20_manual_selected_city_pursuit_failure_08057d3c_0805746c"
        or not bool(selected.get("applied", False))
        or tuple(selected_selector.get("candidate_tags", ()) or ()) != (0x0A, 0x0D, 0x0F)
        or int(selected_selector.get("menu_return_u8", -1)) != selected_city_id
        or int(selected_selector.get("return_value", 0)) != 1
        or tuple(selected_apply.get("args", ()) or ()) != (int(selected_actor.id), selected_city_id, 0)
        or int(selected_score.get("threshold_after_min100", -1)) != 0
        or int(dict(selected_score.get("local_enemy_context_0804d658", {}) or {}).get("count", -1)) != 1
        or bool(selected_score.get("candidate_marked", True))
        or tuple(selected_writeback.get("defeated_apply_0805e788_args", ()) or ()) != (int(selected_actor.id), 0, 0, 0)
        or bool(selected_writeback.get("settlement_0805ea54_called", True))
        or tuple(selected_defeat.get("args", ()) or ()) != (int(selected_actor.id), 0, 0, 0)
        or tuple(selected_result.get("after", ()) or ()) != (0, 2)
        or int(rng.get_seed32()) != selected_rng_after
    ):
        raise AssertionError(f"0x0805746C selected-city pursuit failure mismatch: {selected}")
    selected_route_after = repr((
        selected_fx.battle.route_score_grid,
        selected_fx.battle.route_reverse_dir_buffer,
        selected_fx.battle.route_work_snapshot,
        selected_fx.battle.last_route_build,
    ))
    selected_city = selected_fx.state.get_city(selected_city_id)
    if (
        bytes(selected_fx.state.gba_officer_runtime_a_table_raw) != selected_runtime_a_before
        or bytes(selected_fx.state.gba_city_runtime_table_raw) != selected_city_before
        or bytes(selected_fx.state.gba_global_02013500_raw) != selected_global_before
        or selected_route_after != selected_route_before
        or int(getattr(selected_actor, "city_id", -1)) == selected_city_id
        or selected_city is None
        or int(getattr(selected_city, "force_id", -1)) != int(selected_actor.force_id)
        or int(getattr(selected_actor_unit, "soldiers", -1)) != 0
        or (int(getattr(selected_actor_unit, "x", -1)), int(getattr(selected_actor_unit, "y", -1))) != (0xFF, 0xFF)
    ):
        raise AssertionError(f"0x0805746C selected-city pursuit-failure state mismatch: {selected}")

    selected_marked_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    selected_marked_city_id = int(selected_marked_fx.state.get_city(
        int(selected_marked_fx.battle.current_battle_city_id)
    ).connected_cities[0])
    marked_state = selected_marked_fx.state
    marked_battle = selected_marked_fx.battle
    marked_actor = selected_marked_fx.target
    marked_unit = selected_marked_fx.target_unit
    marked_enemy_unit = selected_marked_fx.actor_unit
    marked_actor_id = int(marked_actor.id)
    marked_actor.martial = 100
    marked_actor.intelligence = 100
    marked_actor.battle_runtime_x = 5
    marked_actor.battle_runtime_y = 5
    marked_unit.x = 5
    marked_unit.y = 5
    marked_facing_before = int(getattr(marked_unit, "facing", getattr(marked_actor, "battle_facing", -1)))

    marked_runtime_b = bytearray(bytes(marked_state.gba_officer_runtime_b_table_raw))
    marked_b_start = (marked_actor_id - 1) * 0x1C
    marked_b_record = bytearray(marked_runtime_b[marked_b_start:marked_b_start + 0x1C])
    marked_b_record[0x0A] = 5
    marked_b_record[0x0B] = 5
    marked_b_record[0x12:0x14] = (1234).to_bytes(2, "little")
    marked_b_record[0x14] = 80
    marked_b_record[0x15] = 90
    marked_b_record[0x18] = 9
    marked_b_record[0x1A:0x1C] = (0x042A).to_bytes(2, "little")
    marked_runtime_b[marked_b_start:marked_b_start + 0x1C] = marked_b_record
    marked_state.gba_officer_runtime_b_table_raw = bytes(marked_runtime_b)
    marked_actor.gba_runtime_b_raw_record = bytes(marked_b_record)
    marked_actor.battle_runtime_b12 = 1234
    marked_actor.unit_soldiers = 1234
    marked_actor.battle_runtime_b14 = 80
    marked_actor.battle_runtime_b15 = 90
    marked_actor.battle_runtime_b18 = 9
    marked_actor.battle_runtime_flags1a = 0x042A
    marked_unit.soldiers = 1234
    marked_unit.morale = 80
    marked_unit.training = 90
    marked_unit.fire_arrow_uses_byte = 9
    marked_unit.battle_runtime_flags1a = 0x042A
    marked_unit.unit_type = battle_init_module.GBA_BATTLE_UNIT_XBOW

    marked_runtime_a = bytearray(bytes(marked_state.gba_officer_runtime_a_table_raw))
    marked_a_start = (marked_actor_id - 1) * 0x14
    marked_a_record = bytearray(marked_runtime_a[marked_a_start:marked_a_start + 0x14])
    marked_a_record[0x04:0x08] = bytes(4)
    marked_a_record[0x10:0x12] = (int.from_bytes(marked_a_record[0x10:0x12], "little") & ~0x0080).to_bytes(2, "little")
    marked_runtime_a[marked_a_start:marked_a_start + 0x14] = marked_a_record
    marked_state.gba_officer_runtime_a_table_raw = bytes(marked_runtime_a)
    marked_actor.gba_runtime_a_raw_record = bytes(marked_a_record)

    marked_battle_work = bytearray(bytes(marked_battle.gba_current_battle_work_raw))
    for cell_index in range(20 * 11):
        occupancy_offset = 0x16 + cell_index * 2
        if int.from_bytes(marked_battle_work[occupancy_offset:occupancy_offset + 2], "little") == marked_actor_id:
            marked_battle_work[occupancy_offset:occupancy_offset + 2] = (0xFFFF).to_bytes(2, "little")
    marked_occupancy_offset = 0x16 + (5 * 20 + 5) * 2
    marked_battle_work[marked_occupancy_offset:marked_occupancy_offset + 2] = marked_actor_id.to_bytes(2, "little")
    marked_battle.gba_current_battle_work_raw = bytes(marked_battle_work)
    marked_state.gba_last_battle_current_battle_work = bytes(marked_battle_work)
    marked_adjacent = gba_battle_project_neighbor(
        marked_battle.terrain_low_layer,
        5,
        5,
        1,
        mode=1,
    )
    if not bool(marked_adjacent.get("ok", False)):
        raise AssertionError("0x0805EA54 marked fixture has no adjacent enemy cell")
    marked_enemy_unit.x = int(marked_adjacent["x"])
    marked_enemy_unit.y = int(marked_adjacent["y"])

    def raw_owned_chain_city(state: Any, officer_id: int) -> int:
        city_table = bytes(state.gba_city_runtime_table_raw)
        runtime_a = bytes(state.gba_officer_runtime_a_table_raw)
        for city_id in range(len(city_table) // 0x5C):
            current = int.from_bytes(city_table[city_id * 0x5C + 2:city_id * 0x5C + 4], "little")
            seen: set[int] = set()
            while current != 0xFFFF:
                if current == officer_id:
                    return city_id
                if current in seen or not 1 <= current <= 400:
                    raise AssertionError(f"invalid fixture owned chain at city {city_id}: {current}")
                seen.add(current)
                start = (current - 1) * 0x14
                current = int.from_bytes(runtime_a[start:start + 2], "little")
        return -1

    marked_origin_city_id = raw_owned_chain_city(marked_state, marked_actor_id)
    if marked_origin_city_id < 0:
        raise AssertionError("0x0805EA54 marked fixture actor is absent before proved removal")
    remove_trace = strategic_ai_module.gba_recruit_relocate_simple_owned_remove_surface_080097ac(
        marked_state,
        marked_origin_city_id,
        marked_actor_id,
    )
    if not bool(dict(remove_trace.get("remove_trace_080093c8", {}) or {}).get("removed", False)):
        raise AssertionError(f"0x080097AC marked fixture removal failed: {remove_trace}")
    marked_actor.battle_runtime_strategic_chain_removed_pending_insert = True
    marked_actor.battle_runtime_strategic_chain_remove_addr = GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR

    marked_target_city = marked_state.get_city(selected_marked_city_id)
    if marked_target_city is None:
        raise AssertionError("0x0805EA54 marked target city missing")
    marked_target_before = bytes(marked_target_city.gba_runtime_raw_record)
    marked_route_before = repr((
        marked_battle.route_score_grid,
        marked_battle.route_reverse_dir_buffer,
        marked_battle.route_work_snapshot,
        marked_battle.last_route_build,
    ))
    marked_rng_before = int(rng.get_seed32())
    marked_rng_after = (1103515245 * marked_rng_before + 12345) & 0x7FFFFFFF
    marked = gba_battle_player_unit_no_city_exit_0805815c(
        marked_state,
        marked_battle,
        marked_actor_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=selected_marked_city_id,
    )
    marked_apply = dict(marked.get("selected_city_apply_0805746c", {}) or {})
    marked_score = dict(marked_apply.get("pursuit_score", {}) or {})
    marked_writeback = dict(marked_apply.get("writeback_080572a0", {}) or {})
    marked_settlement = dict(marked_writeback.get("settlement_0805ea54", {}) or {})
    marked_troops = dict(marked_settlement.get("troop_settlement_0805e820", {}) or {})
    marked_result = dict(marked.get("result_state_write_0200f450_5_6", {}) or {})
    marked_final_record = bytes(marked_actor.gba_runtime_b_raw_record)
    marked_target_after = bytes(marked_target_city.gba_runtime_raw_record)
    marked_q = 1234 // 100
    marked_old_soldiers = int.from_bytes(marked_target_before[0x16:0x18], "little")
    marked_expected_soldiers = min(9999, marked_old_soldiers + marked_q)
    marked_expected_toboku = (90 * marked_q + int(marked_target_before[0x1F]) * marked_old_soldiers) // (marked_q + marked_old_soldiers)
    marked_expected_sanzoku = (80 * marked_q + int(marked_target_before[0x20]) * marked_old_soldiers) // (marked_q + marked_old_soldiers)
    marked_expected_xbow = min(9999, int.from_bytes(marked_target_before[0x22:0x24], "little") + marked_q)
    marked_route_after = repr((
        marked_battle.route_score_grid,
        marked_battle.route_reverse_dir_buffer,
        marked_battle.route_work_snapshot,
        marked_battle.last_route_build,
    ))
    if (
        marked.get("branch") != "bit20_manual_selected_city_marked_08057d3c_0805746c_0805ea54"
        or not bool(marked_score.get("candidate_marked", False))
        or int(marked_score.get("threshold_after_min100", -1)) != 100
        or not bool(marked_score.get("random_success", False))
        or tuple(marked_apply.get("linked_scan_marks", ()) or ()) != (1, 0, 0)
        or not bool(marked_writeback.get("settlement_0805ea54_called", False))
        or bool(
            marked_writeback.get(
                "neutral_first_officer_finalize_0800947c_called",
                False,
            )
        )
        or int(marked_settlement.get("entry_addr", 0)) != GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_ADDR
        or tuple(marked_result.get("after", ()) or ()) != (0, 2)
        or int(rng.get_seed32()) != marked_rng_after
        or marked_route_after != marked_route_before
        or not bool(marked_settlement.get("route_work_unchanged", False))
        or bool(marked_settlement.get("rng_changed", True))
        or int(getattr(marked_actor, "city_id", -1)) != selected_marked_city_id
        or marked_actor_id not in tuple(getattr(marked_target_city, "stationed_officers", ()) or ())
        or bool(getattr(marked_actor, "battle_runtime_strategic_chain_removed_pending_insert", True))
        or int(getattr(marked_unit, "facing", getattr(marked_actor, "battle_facing", -1))) != marked_facing_before
        or not bool(marked_settlement.get("facing_unchanged", False))
        or marked_final_record[0x0A:0x0C] != b"\xFF\xFF"
        or marked_final_record[0x0C:0x10] != b"\xFF\xFF\xFF\xFF"
        or int.from_bytes(marked_final_record[0x10:0x12], "little") != marked_actor_id
        or int.from_bytes(marked_final_record[0x12:0x14], "little") != 0
        or marked_final_record[0x14:0x17] != bytes(3)
        or marked_final_record[0x18] != 0
        or int.from_bytes(marked_final_record[0x1A:0x1C], "little") != 0x0080
        or int.from_bytes(bytes(marked_battle.gba_current_city_work_raw)[6:8], "little") != 0xFFFF
        or int.from_bytes(bytes(marked_battle.gba_current_battle_work_raw)[marked_occupancy_offset:marked_occupancy_offset + 2], "little") != 0xFFFF
        or int(marked_troops.get("troop_units_floor_100", -1)) != marked_q
        or int.from_bytes(marked_target_after[0x16:0x18], "little") != marked_expected_soldiers
        or int(marked_target_after[0x1F]) != marked_expected_toboku
        or int(marked_target_after[0x20]) != marked_expected_sanzoku
        or int.from_bytes(marked_target_after[0x22:0x24], "little") != marked_expected_xbow
        or bytes(marked_state.gba_city_runtime_table_raw)[selected_marked_city_id * 0x5C:(selected_marked_city_id + 1) * 0x5C] != marked_target_after
        or tuple(marked_settlement.get("target_hit_damage_contact_writes", ()) or ()) != ()
        or tuple(marked_settlement.get("route_work_cleanup_calls", ()) or ()) != ()
        or len(tuple(marked_settlement.get("init_resets_080bb1e4", ()) or ())) != 2
    ):
        raise AssertionError(f"0x0805746C marked/0x0805EA54 settlement mismatch: {marked}")

    linked_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
        linked_member_count=2,
    )
    linked_state = linked_fx.state
    linked_battle = linked_fx.battle
    linked_root = linked_fx.target
    linked_root_unit = linked_fx.target_unit
    linked_enemy_unit = linked_fx.actor_unit
    linked_root_id = int(linked_root.id)
    linked_member_rows = tuple(linked_fx.defenders[1:3])
    linked_member_ids = tuple(int(row[0].id) for row in linked_member_rows)
    if len(linked_member_ids) != 2:
        raise AssertionError("0x0805746C linked fixture did not materialize two members")
    linked_member_one, linked_member_two = (
        linked_member_rows[0][0],
        linked_member_rows[1][0],
    )
    linked_root.martial = 100
    linked_root.intelligence = 100
    linked_member_one.martial = 1
    linked_member_one.intelligence = 1
    linked_member_two.martial = 1
    linked_member_two.intelligence = 1
    linked_root.battle_runtime_x = 5
    linked_root.battle_runtime_y = 5
    linked_root_unit.x = 5
    linked_root_unit.y = 5

    linked_runtime_b = bytearray(bytes(linked_state.gba_officer_runtime_b_table_raw))
    linked_root_b_start = (linked_root_id - 1) * 0x1C
    linked_root_b = bytearray(
        linked_runtime_b[linked_root_b_start:linked_root_b_start + 0x1C]
    )
    linked_root_b[0x0A] = 5
    linked_root_b[0x0B] = 5
    linked_runtime_b[linked_root_b_start:linked_root_b_start + 0x1C] = linked_root_b
    linked_state.gba_officer_runtime_b_table_raw = bytes(linked_runtime_b)
    linked_root.gba_runtime_b_raw_record = bytes(linked_root_b)

    linked_runtime_a = bytearray(bytes(linked_state.gba_officer_runtime_a_table_raw))
    for index, current_officer in enumerate(
        (linked_root, linked_member_one, linked_member_two)
    ):
        current_id = int(current_officer.id)
        current_start = (current_id - 1) * 0x14
        current_record = bytearray(
            linked_runtime_a[current_start:current_start + 0x14]
        )
        current_record[0x04:0x08] = (
            0x00100000 if index == 2 else 0
        ).to_bytes(4, "little")
        linked_runtime_a[current_start:current_start + 0x14] = current_record
        current_officer.gba_runtime_a_raw_record = bytes(current_record)
    linked_state.gba_officer_runtime_a_table_raw = bytes(linked_runtime_a)

    linked_battle_work = bytearray(bytes(linked_battle.gba_current_battle_work_raw))
    all_linked_ids = {linked_root_id, *linked_member_ids}
    for cell_index in range(20 * 11):
        occupancy_offset = 0x16 + cell_index * 2
        if int.from_bytes(
            linked_battle_work[occupancy_offset:occupancy_offset + 2],
            "little",
        ) in all_linked_ids:
            linked_battle_work[occupancy_offset:occupancy_offset + 2] = (
                0xFFFF
            ).to_bytes(2, "little")
    linked_occupancy_offset = 0x16 + (5 * 20 + 5) * 2
    linked_battle_work[
        linked_occupancy_offset:linked_occupancy_offset + 2
    ] = linked_root_id.to_bytes(2, "little")
    linked_battle.gba_current_battle_work_raw = bytes(linked_battle_work)
    linked_state.gba_last_battle_current_battle_work = bytes(linked_battle_work)
    linked_adjacent = gba_battle_project_neighbor(
        linked_battle.terrain_low_layer,
        5,
        5,
        1,
        mode=1,
    )
    if not bool(linked_adjacent.get("ok", False)):
        raise AssertionError("0x0805746C linked fixture has no adjacent enemy cell")
    linked_enemy_unit.x = int(linked_adjacent["x"])
    linked_enemy_unit.y = int(linked_adjacent["y"])

    linked_current_city = linked_state.get_city(int(linked_battle.current_battle_city_id))
    if linked_current_city is None:
        raise AssertionError("0x0805746C linked fixture current city missing")
    linked_target_city_id = int(linked_current_city.connected_cities[0])
    linked_target_city = linked_state.get_city(linked_target_city_id)
    if linked_target_city is None:
        raise AssertionError("0x0805746C linked fixture target city missing")
    for current_officer in (linked_root, linked_member_two):
        current_id = int(current_officer.id)
        origin_city_id = raw_owned_chain_city(linked_state, current_id)
        if origin_city_id < 0:
            raise AssertionError(
                f"0x0805EA54 linked fixture officer {current_id} has no origin city"
            )
        current_remove = (
            strategic_ai_module.gba_recruit_relocate_simple_owned_remove_surface_080097ac(
                linked_state,
                origin_city_id,
                current_id,
            )
        )
        if not bool(
            dict(current_remove.get("remove_trace_080093c8", {}) or {}).get(
                "removed",
                False,
            )
        ):
            raise AssertionError(
                f"0x080097AC linked fixture removal failed: {current_remove}"
            )
        current_officer.battle_runtime_strategic_chain_removed_pending_insert = True
        current_officer.battle_runtime_strategic_chain_remove_addr = (
            GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR
        )

    linked_route_before = repr((
        linked_battle.route_score_grid,
        linked_battle.route_reverse_dir_buffer,
        linked_battle.route_work_snapshot,
        linked_battle.last_route_build,
    ))
    linked_rng_before = int(rng.get_seed32())
    linked_rng_after = _rng_seed_after_calls(linked_rng_before, 2)
    linked_trace = gba_battle_player_unit_no_city_exit_0805815c(
        linked_state,
        linked_battle,
        linked_root_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=linked_target_city_id,
    )
    linked_apply = dict(
        linked_trace.get("selected_city_apply_0805746c", {}) or {}
    )
    linked_scan = dict(linked_apply.get("pursuit_scan", {}) or {})
    linked_scan_rows = tuple(linked_scan.get("scan_trace", ()) or ())
    linked_writeback = dict(linked_apply.get("writeback_080572a0", {}) or {})
    linked_write_rows = tuple(
        linked_writeback.get("reverse_execution_rows", ()) or ()
    )
    linked_settlements = tuple(
        linked_writeback.get("settlements_0805ea54", ()) or ()
    )
    linked_exits = tuple(
        linked_writeback.get("linked_member_exits_0805e788_0805e6d0", ()) or ()
    )
    linked_target_chain = tuple(linked_target_city.stationed_officers)
    linked_root_final = bytes(linked_root.gba_runtime_b_raw_record)
    linked_member_one_final = bytes(linked_member_one.gba_runtime_b_raw_record)
    linked_member_two_final = bytes(linked_member_two.gba_runtime_b_raw_record)
    linked_route_after = repr((
        linked_battle.route_score_grid,
        linked_battle.route_reverse_dir_buffer,
        linked_battle.route_work_snapshot,
        linked_battle.last_route_build,
    ))
    if (
        linked_trace.get("branch")
        != "bit20_manual_selected_city_linked_writeback_08057d3c_0805746c_080572a0"
        or tuple(linked_apply.get("linked_scan_ids_max_3", ()) or ())
        != (linked_root_id, linked_member_ids[0], linked_member_ids[1])
        or tuple(linked_apply.get("linked_scan_marks", ()) or ()) != (1, 0, 1)
        or len(linked_scan_rows) != 3
        or not bool(dict(linked_scan_rows[0]).get("rng_called", False))
        or not bool(dict(linked_scan_rows[0]).get("random_success", False))
        or not bool(dict(linked_scan_rows[1]).get("rng_called", False))
        or bool(dict(linked_scan_rows[1]).get("random_success", True))
        or dict(linked_scan_rows[2]).get("reason") != "special_item_bits_0805c9a8"
        or bool(dict(linked_scan_rows[2]).get("rng_called", True))
        or bool(linked_scan.get("pursuit_marker", True))
        or bool(linked_apply.get("pursuit_supply_08057130_called", True))
        or bool(linked_apply.get("pursuit_damage_080571c8_called", True))
        or tuple(linked_writeback.get("reverse_source_index_order", ()) or ())
        != (2, 1, 0)
        or tuple(int(row.get("officer_id", -1)) for row in linked_write_rows)
        != (linked_member_ids[1], linked_member_ids[0], linked_root_id)
        or tuple(int(row.get("mark", -1)) for row in linked_write_rows)
        != (1, 0, 1)
        or len(linked_settlements) != 2
        or tuple(int(row.get("actor_officer_id", -1)) for row in linked_settlements)
        != (linked_member_ids[1], linked_root_id)
        or len(linked_exits) != 1
        or int(dict(linked_exits[0]).get("officer_id", -1))
        != linked_member_ids[0]
        or int(dict(linked_exits[0]).get("readiness_before", -1))
        != int(dict(linked_exits[0]).get("readiness_after", -2))
        or tuple(dict(linked_exits[0]).get("runtime_a_changed_offsets", ()) or ())
        != ()
        or tuple(dict(linked_exits[0]).get("init_work_changed_offsets", ()) or ())
        != ()
        or tuple(
            dict(linked_exits[0]).get(
                "battle_global_02013500_changed_offsets",
                (),
            )
            or ()
        ) != ()
        or not bool(dict(linked_exits[0]).get("route_work_unchanged", False))
        or bool(dict(linked_exits[0]).get("rng_changed", True))
        or not linked_target_chain
        or linked_target_chain[0] != linked_root_id
        or linked_target_chain[-1] != linked_member_ids[1]
        or int(linked_root.city_id) != linked_target_city_id
        or int(linked_member_two.city_id) != linked_target_city_id
        or int(linked_member_one.city_id) == linked_target_city_id
        or int.from_bytes(linked_root_final[0x1A:0x1C], "little") != 0x0080
        or int.from_bytes(linked_member_two_final[0x1A:0x1C], "little") != 0x0080
        or int.from_bytes(linked_member_one_final[0x1A:0x1C], "little") != 0x0480
        or int.from_bytes(linked_member_one_final[0x12:0x14], "little") != 0
        or int.from_bytes(
            bytes(linked_battle.gba_current_city_work_raw)[0x06:0x08],
            "little",
        ) != 0xFFFF
        or int.from_bytes(
            bytes(linked_battle.gba_current_city_work_raw)[0x1E:0x20],
            "little",
        ) != linked_member_ids[0]
        or int(rng.get_seed32()) != linked_rng_after
        or linked_route_after != linked_route_before
    ):
        raise AssertionError(
            f"0x0805746C linked mixed-mark reverse writeback mismatch: {linked_trace}"
        )

    def prepare_successor_root_fixture(
        *,
        successor_marked: bool,
        successor_root_count: int = 1,
    ) -> tuple[BattleFixture, Any, Any, int]:
        if int(successor_root_count) not in (1, 2, 3):
            raise AssertionError(
                '0x08058064 successor fixture supports one to three successor roots'
            )
        fixture = new_fixture(
            human_owner=True,
            bit20=True,
            delegated=False,
            manual_candidates=True,
            successor_root_count=int(successor_root_count),
        )
        root = fixture.target
        successor_rows = list(
            fixture.defenders[1:1 + int(successor_root_count)]
        )
        successor, successor_unit = successor_rows[0]
        root.martial = 100
        root.intelligence = 100
        for index, (current_successor, _current_unit) in enumerate(successor_rows):
            current_successor.martial = (
                100 if index > 0 or successor_marked else 1
            )
            current_successor.intelligence = (
                100 if index > 0 or successor_marked else 1
            )

        current_city = fixture.state.get_city(
            int(fixture.battle.current_battle_city_id)
        )
        if current_city is None:
            raise AssertionError("0x08058064 successor fixture current city missing")
        target_city_id = int(current_city.connected_cities[0])

        runtime_a = bytearray(bytes(fixture.state.gba_officer_runtime_a_table_raw))
        for current_officer in (root, *(row[0] for row in successor_rows)):
            current_id = int(current_officer.id)
            start = (current_id - 1) * 0x14
            record = bytearray(runtime_a[start:start + 0x14])
            record[0x04:0x08] = bytes(4)
            record[0x09] = target_city_id & 0xFF
            record[0x10:0x12] = (
                int.from_bytes(record[0x10:0x12], "little") & ~0x0080
            ).to_bytes(2, "little")
            runtime_a[start:start + 0x14] = record
            current_officer.gba_runtime_a_raw_record = bytes(record)
            current_officer.status_b09 = target_city_id
        fixture.state.gba_officer_runtime_a_table_raw = bytes(runtime_a)

        for current_officer in (root, *(row[0] for row in successor_rows)):
            current_id = int(current_officer.id)
            origin_city_id = raw_owned_chain_city(fixture.state, current_id)
            if origin_city_id < 0:
                raise AssertionError(
                    f"0x08058064 successor fixture officer {current_id} has no origin city"
                )
            remove = (
                strategic_ai_module.gba_recruit_relocate_simple_owned_remove_surface_080097ac(
                    fixture.state,
                    origin_city_id,
                    current_id,
                )
            )
            if not bool(
                dict(remove.get("remove_trace_080093c8", {}) or {}).get(
                    "removed",
                    False,
                )
            ):
                raise AssertionError(
                    f"0x08058064 successor fixture removal failed: {remove}"
                )
            current_officer.battle_runtime_strategic_chain_removed_pending_insert = True
            current_officer.battle_runtime_strategic_chain_remove_addr = (
                GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR
            )
        city_table_after_remove = bytes(fixture.state.gba_city_runtime_table_raw)
        for city in tuple(fixture.state.cities):
            city_id = int(getattr(city, "id", -1))
            if not 0 <= city_id < len(city_table_after_remove) // 0x5C:
                continue
            start = city_id * 0x5C
            city.gba_runtime_raw_record = bytes(
                city_table_after_remove[start:start + 0x5C]
            )
        if int(successor_rows[-1][1].mode_next_officer_id) != -1:
            raise AssertionError("0x08058064 successor fixture tail is not sentinel")
        return fixture, successor, successor_unit, target_city_id

    successor_fx, successor_actor, successor_unit, successor_city_id = (
        prepare_successor_root_fixture(successor_marked=True)
    )
    successor_root = successor_fx.target
    successor_root_unit = successor_fx.target_unit
    successor_root_id = int(successor_root.id)
    successor_actor_id = int(successor_actor.id)
    successor_route_before = repr((
        successor_fx.battle.route_score_grid,
        successor_fx.battle.route_reverse_dir_buffer,
        successor_fx.battle.route_work_snapshot,
        successor_fx.battle.last_route_build,
    ))
    successor_rng_before = int(rng.get_seed32())
    successor_trace = gba_battle_player_unit_no_city_exit_0805815c(
        successor_fx.state,
        successor_fx.battle,
        successor_root_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=successor_city_id,
    )
    successor_loop = dict(successor_trace.get("unit_loop_08058064", {}) or {})
    successor_first_apply = dict(
        successor_trace.get("selected_city_apply_0805746c", {}) or {}
    )
    successor_applies = tuple(
        successor_trace.get("successor_root_applies_08058064", ()) or ()
    )
    successor_apply = dict(successor_applies[0]) if successor_applies else {}
    successor_city_apply = dict(
        successor_apply.get("city_apply_0805746c", {}) or {}
    )
    successor_selector = dict(
        successor_apply.get("selector_08057aa8_rechecked", {}) or {}
    )
    successor_picker = dict(
        successor_selector.get("auto_picker_08057944", {}) or {}
    )
    successor_target_city = successor_fx.state.get_city(successor_city_id)
    successor_target_chain = tuple(
        getattr(successor_target_city, "stationed_officers", ()) or ()
    )
    successor_route_after = repr((
        successor_fx.battle.route_score_grid,
        successor_fx.battle.route_reverse_dir_buffer,
        successor_fx.battle.route_work_snapshot,
        successor_fx.battle.last_route_build,
    ))
    if (
        successor_trace.get("branch")
        != "bit20_manual_selected_city_successor_roots_08058064"
        or len(successor_applies) != 1
        or tuple(successor_loop.get("fresh_head_reads_after_first_apply", ()) or ())
        != (successor_actor_id, 0xFFFF)
        or tuple(successor_loop.get("successor_selector_r3_sequence", ()) or ())
        != (1,)
        or int(successor_apply.get("fresh_head_0803fe9c", -1))
        != successor_actor_id
        or int(successor_apply.get("selector_r3", -1)) != 1
        or int(successor_selector.get("selected_city_id", -1))
        != successor_city_id
        or successor_picker.get("reason") != "first_tag_0x0a"
        or tuple(successor_city_apply.get("linked_scan_ids_max_3", ()) or ())
        != (successor_actor_id, 0xFFFF, 0xFFFF)
        or tuple(successor_city_apply.get("linked_scan_marks", ()) or ())
        != (1, 0, 0)
        or tuple(successor_first_apply.get("linked_scan_marks", ()) or ())
        != (1, 0, 0)
        or not bool(
            dict(
                successor_first_apply.get(
                    "action_end_0805b044_0805c194",
                    {},
                )
                or {}
            )
        )
        or not bool(
            dict(successor_city_apply.get("action_end_0805b044_0805c194", {}) or {})
        )
        or len(tuple(successor_first_apply.get("rng_calls", ()) or ())) != 1
        or len(tuple(successor_city_apply.get("rng_calls", ()) or ())) != 1
        or tuple(
            dict(successor_trace.get("result_state_write_0200f450_5_6", {}) or {}).get(
                "after",
                (),
            )
            or ()
        ) != (0, 2)
        or int.from_bytes(
            bytes(successor_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            "little",
        ) != 0xFFFF
        or not successor_target_chain
        or successor_target_chain[0] != successor_root_id
        or successor_target_chain[-1] != successor_actor_id
        or int(successor_root.city_id) != successor_city_id
        or int(successor_actor.city_id) != successor_city_id
        or (int(successor_root_unit.x), int(successor_root_unit.y)) != (0xFF, 0xFF)
        or (int(successor_unit.x), int(successor_unit.y)) != (0xFF, 0xFF)
        or int(rng.get_seed32()) != _rng_seed_after_calls(successor_rng_before, 2)
        or successor_route_after != successor_route_before
    ):
        raise AssertionError(
            f"0x08058064 two-root fresh-head/apply loop mismatch: {successor_trace}"
        )

    def make_parent_root_ordinary(fixture: BattleFixture, ring_ids: tuple[int, ...]) -> None:
        root = fixture.target
        force = fixture.state.get_force(int(root.force_id))
        if force is None:
            raise AssertionError('0x08058064 parent manual fixture force missing')
        replacement = next(
            (
                int(officer.id)
                for officer in fixture.state.officers
                if int(getattr(officer, 'force_id', -1)) == int(root.force_id)
                and int(officer.id) not in set(ring_ids)
            ),
            None,
        )
        if replacement is None:
            raise AssertionError(
                '0x08058064 parent manual fixture has no external force head'
            )
        force_raw = bytearray(bytes(force.gba_runtime_raw_record))
        force_raw[:2] = int(replacement).to_bytes(2, 'little')
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = int(replacement)

    def set_parent_successor_bit20(
        fixture: BattleFixture,
        successor_rows: tuple[tuple[Any, Any], ...],
    ) -> None:
        runtime_b = bytearray(bytes(fixture.state.gba_officer_runtime_b_table_raw))
        for successor, successor_unit in successor_rows:
            successor_id = int(successor.id)
            start = (successor_id - 1) * 0x1C
            record = bytearray(runtime_b[start:start + 0x1C])
            flags = int.from_bytes(record[0x1A:0x1C], 'little') | 0x0020
            record[0x1A:0x1C] = int(flags).to_bytes(2, 'little')
            runtime_b[start:start + 0x1C] = record
            successor.gba_runtime_b_raw_record = bytes(record)
            successor.battle_runtime_flags1a = int(flags)
            successor_unit.battle_runtime_flags1a = int(flags)
        fixture.state.gba_officer_runtime_b_table_raw = bytes(runtime_b)

    parent_first_fx, _parent_first_successor, _parent_first_unit, parent_first_city = (
        prepare_successor_root_fixture(
            successor_marked=True,
            successor_root_count=3,
        )
    )
    parent_first_root = parent_first_fx.target
    parent_first_root.martial = 1
    parent_first_root.intelligence = 1
    parent_first_ids = tuple(
        int(row[0].id) for row in parent_first_fx.defenders[1:4]
    )
    make_parent_root_ordinary(
        parent_first_fx,
        (int(parent_first_root.id),) + parent_first_ids,
    )
    parent_first_trace = gba_battle_player_unit_no_city_exit_0805815c(
        parent_first_fx.state,
        parent_first_fx.battle,
        int(parent_first_root.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=parent_first_city,
        manual_successor_selector_indexes_080af594=(0,),
    )
    parent_first_prompts = tuple(
        parent_first_trace.get(
            'manual_successor_prompt_preflights_080af594',
            (),
        )
        or ()
    )
    parent_first_applies = tuple(
        parent_first_trace.get('successor_root_applies_08058064', ()) or ()
    )
    parent_first_loop = dict(
        parent_first_trace.get('unit_loop_08058064', {}) or {}
    )
    parent_first_atomic = dict(
        parent_first_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    if (
        len(parent_first_prompts) != 1
        or tuple(
            dict(parent_first_prompts[0]).get(
                'candidate_officer_ids_08040834',
                (),
            )
            or ()
        ) != parent_first_ids
        or int(
            dict(parent_first_prompts[0]).get(
                'selector_index_080af594',
                -1,
            )
        ) != 0
        or int(
            dict(parent_first_prompts[0]).get(
                'selected_officer_id_080af800',
                -1,
            )
        ) != parent_first_ids[0]
        or tuple(
            int(dict(row).get('fresh_head_0803fe9c', -1))
            for row in parent_first_applies
        ) != parent_first_ids
        or tuple(
            parent_first_loop.get('fresh_head_reads_after_first_apply', ()) or ()
        ) != parent_first_ids + (0xFFFF,)
        or tuple(
            parent_first_loop.get('manual_successor_selector_indexes_080af594', ())
            or ()
        ) != (0,)
        or not bool(
            parent_first_atomic.get(
                'preflight_commit_manual_prompt_sequence_match',
                False,
            )
        )
    ):
        raise AssertionError(
            '0x08058064 parent first-candidate manual successor mismatch: '
            f'{parent_first_trace}'
        )

    parent_multi_fx, _parent_multi_successor, _parent_multi_unit, parent_multi_city = (
        prepare_successor_root_fixture(
            successor_marked=False,
            successor_root_count=3,
        )
    )
    parent_multi_root = parent_multi_fx.target
    parent_multi_root.martial = 1
    parent_multi_root.intelligence = 1
    parent_multi_rows = tuple(parent_multi_fx.defenders[1:4])
    for current_successor, _current_unit in parent_multi_rows:
        current_successor.martial = 1
        current_successor.intelligence = 1
    set_parent_successor_bit20(parent_multi_fx, parent_multi_rows)
    parent_multi_ids = tuple(int(row[0].id) for row in parent_multi_rows)
    make_parent_root_ordinary(
        parent_multi_fx,
        (int(parent_multi_root.id),) + parent_multi_ids,
    )
    parent_multi_rng_before = int(rng.get_seed32())
    parent_multi_route_before = repr((
        parent_multi_fx.battle.route_score_grid,
        parent_multi_fx.battle.route_reverse_dir_buffer,
        parent_multi_fx.battle.route_work_snapshot,
        parent_multi_fx.battle.last_route_build,
    ))
    parent_multi_trace = gba_battle_player_unit_no_city_exit_0805815c(
        parent_multi_fx.state,
        parent_multi_fx.battle,
        int(parent_multi_root.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=parent_multi_city,
        manual_successor_selector_indexes_080af594=(1, 1),
    )
    parent_multi_prompts = tuple(
        parent_multi_trace.get(
            'manual_successor_prompt_preflights_080af594',
            (),
        )
        or ()
    )
    parent_multi_applies = tuple(
        parent_multi_trace.get('successor_root_applies_08058064', ()) or ()
    )
    parent_multi_loop = dict(
        parent_multi_trace.get('unit_loop_08058064', {}) or {}
    )
    parent_multi_atomic = dict(
        parent_multi_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    parent_multi_route_after = repr((
        parent_multi_fx.battle.route_score_grid,
        parent_multi_fx.battle.route_reverse_dir_buffer,
        parent_multi_fx.battle.route_work_snapshot,
        parent_multi_fx.battle.last_route_build,
    ))
    expected_parent_multi_fresh = (
        parent_multi_ids[1],
        parent_multi_ids[2],
        parent_multi_ids[0],
    )
    expected_parent_multi_prompt_rows = (
        (
            int(parent_multi_root.id),
            parent_multi_ids,
            1,
            parent_multi_ids[1],
        ),
        (
            parent_multi_ids[1],
            (parent_multi_ids[0], parent_multi_ids[2]),
            1,
            parent_multi_ids[2],
        ),
    )
    actual_parent_multi_prompt_rows = tuple(
        (
            int(dict(row).get('outgoing_root_officer_id', -1)),
            tuple(
                dict(row).get('candidate_officer_ids_08040834', ()) or ()
            ),
            int(dict(row).get('selector_index_080af594', -1)),
            int(dict(row).get('selected_officer_id_080af800', -1)),
        )
        for row in parent_multi_prompts
    )
    if (
        actual_parent_multi_prompt_rows != expected_parent_multi_prompt_rows
        or tuple(
            int(dict(row).get('fresh_head_0803fe9c', -1))
            for row in parent_multi_applies
        ) != expected_parent_multi_fresh
        or tuple(
            parent_multi_loop.get('fresh_head_reads_after_first_apply', ()) or ()
        ) != expected_parent_multi_fresh + (0xFFFF,)
        or tuple(
            parent_multi_loop.get('manual_successor_selector_indexes_080af594', ())
            or ()
        ) != (1, 1)
        or tuple(
            dict(parent_multi_applies[0]).get(
                'mode_order_after_apply_0805dcee',
                (),
            )
            or ()
        ) != (parent_multi_ids[2], parent_multi_ids[0])
        or dict(parent_multi_applies[0]).get(
            'manual_successor_selector_index_080af594'
        ) != 1
        or not bool(
            parent_multi_atomic.get(
                'preflight_commit_manual_prompt_sequence_match',
                False,
            )
        )
        or int.from_bytes(
            bytes(parent_multi_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            'little',
        ) != 0xFFFF
        or int(rng.get_seed32()) != _rng_seed_after_calls(parent_multi_rng_before, 4)
        or parent_multi_route_after != parent_multi_route_before
    ):
        raise AssertionError(
            '0x08058064 parent multi-prompt successor order mismatch: '
            f'{parent_multi_trace}'
        )

    parent_missing_fx, _missing_successor, _missing_unit, parent_missing_city = (
        prepare_successor_root_fixture(
            successor_marked=False,
            successor_root_count=3,
        )
    )
    parent_missing_root = parent_missing_fx.target
    parent_missing_root.martial = 1
    parent_missing_root.intelligence = 1
    parent_missing_rows = tuple(parent_missing_fx.defenders[1:4])
    for current_successor, _current_unit in parent_missing_rows:
        current_successor.martial = 1
        current_successor.intelligence = 1
    set_parent_successor_bit20(parent_missing_fx, parent_missing_rows)
    parent_missing_ids = tuple(
        int(row[0].id) for row in parent_missing_fx.defenders[1:4]
    )
    make_parent_root_ordinary(
        parent_missing_fx,
        (int(parent_missing_root.id),) + parent_missing_ids,
    )
    parent_missing_before = manual_gameplay_snapshot(parent_missing_fx)
    parent_missing_rng_before = int(rng.get_seed32())
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            parent_missing_fx.state,
            parent_missing_fx.battle,
            int(parent_missing_root.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=parent_missing_city,
            manual_successor_selector_indexes_080af594=(1,),
        )
    except ValueError as exc:
        if 'manual successor prompt 1' not in str(exc):
            raise AssertionError(
                f'unexpected 0x08058064 missing second prompt rejection: {exc}'
            ) from exc
    else:
        raise AssertionError(
            '0x08058064 reused the first selector index for a second prompt'
        )
    if (
        manual_gameplay_snapshot(parent_missing_fx) != parent_missing_before
        or int(rng.get_seed32()) != parent_missing_rng_before
    ):
        raise AssertionError(
            '0x08058064 missing second prompt input performed a partial write'
        )
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            parent_missing_fx.state,
            parent_missing_fx.battle,
            int(parent_missing_root.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=parent_missing_city,
            manual_successor_selector_indexes_080af594=(1, 1, 0),
        )
    except ValueError as exc:
        if 'received unused manual successor selector indexes' not in str(exc):
            raise AssertionError(
                f'unexpected 0x08058064 unused prompt rejection: {exc}'
            ) from exc
    else:
        raise AssertionError('0x08058064 accepted an unused third selector index')
    if (
        manual_gameplay_snapshot(parent_missing_fx) != parent_missing_before
        or int(rng.get_seed32()) != parent_missing_rng_before
    ):
        raise AssertionError(
            '0x08058064 unused prompt input performed a partial write'
        )

    def prepare_metric_successor_fixture(
        first_metric: int,
        second_metric: int,
        *,
        successor_marked: bool = True,
    ) -> tuple[BattleFixture, Any, Any, int, int]:
        fixture, successor, successor_unit, first_city_id = (
            prepare_successor_root_fixture(successor_marked=successor_marked)
        )
        current_city = fixture.state.get_city(
            int(fixture.battle.current_battle_city_id)
        )
        if current_city is None or len(current_city.connected_cities) < 2:
            raise AssertionError(
                '0x08057944 metric fixture requires two adjacent cities'
            )
        adjacent_ids = tuple(int(value) for value in current_city.connected_cities)
        second_city_id = int(adjacent_ids[1])
        root_owner = int(fixture.target.force_id)
        enemy_owner = int(fixture.battle.attacker_force_id)
        if enemy_owner == root_owner:
            raise AssertionError('0x08057944 metric fixture force ids are identical')

        city_table = bytearray(bytes(fixture.state.gba_city_runtime_table_raw))
        for index, city_id in enumerate(adjacent_ids):
            city = fixture.state.get_city(city_id)
            if city is None:
                raise AssertionError(
                    f'0x08057944 metric adjacent city {city_id} missing'
                )
            owner = root_owner if index < 2 else enemy_owner
            metric = (
                int(first_metric)
                if index == 0
                else int(second_metric) if index == 1 else 0
            )
            raw = bytearray(bytes(city.gba_runtime_raw_record))
            raw[0x16:0x18] = int(metric).to_bytes(2, 'little')
            raw[0x18] = owner & 0xFF
            city.gba_runtime_raw_record = bytes(raw)
            city.draft_pool = int(metric)
            city.force_id = int(owner)
            city_start = city_id * 0x5C
            city_table[city_start:city_start + 0x5C] = raw
        fixture.state.gba_city_runtime_table_raw = bytes(city_table)

        successor_id = int(successor.id)
        runtime_a = bytearray(bytes(fixture.state.gba_officer_runtime_a_table_raw))
        successor_start = (successor_id - 1) * 0x14
        successor_record = bytearray(
            runtime_a[successor_start:successor_start + 0x14]
        )
        successor_record[0x09] = int(current_city.id) & 0xFF
        runtime_a[successor_start:successor_start + 0x14] = successor_record
        fixture.state.gba_officer_runtime_a_table_raw = bytes(runtime_a)
        successor.gba_runtime_a_raw_record = bytes(successor_record)
        successor.status_b09 = int(current_city.id)
        return (
            fixture,
            successor,
            successor_unit,
            int(first_city_id),
            int(second_city_id),
        )

    tie_fx, tie_successor, _tie_unit, tie_first_id, tie_second_id = (
        prepare_metric_successor_fixture(100, 100)
    )
    tie_current_city = tie_fx.state.get_city(
        int(tie_fx.battle.current_battle_city_id)
    )
    tie_selector = battle_loop_module._battle_ai_retreat_city_candidates_08057aa8_from_list(
        tie_fx.state,
        tie_fx.battle,
        tie_successor,
        {
            'builder_addr': (
                battle_loop_module.GBA_BATTLE_RETREAT_CITY_LIST_BUILDER_ADDR
            ),
            'selector': 0x80,
            'current_city_id': int(tie_current_city.id),
            'scan_city_ids': tuple(
                int(value) for value in tie_current_city.connected_cities
            ),
        },
    )
    tie_picker = dict(tie_selector.get('auto_picker_08057944', {}) or {})
    if (
        tuple(tie_selector.get('candidate_city_ids', ()) or ())
        != (tie_first_id, tie_second_id)
        or tuple(tie_selector.get('tag_bytes', ()) or ()) != (0x0D, 0x0D)
        or tie_picker.get('reason') != 'max_080a8724_metric_last_tie'
        or int(tie_picker.get('selected_metric_080a8724', -1)) != 100
        or int(tie_selector.get('selected_city_id', -1)) != tie_second_id
    ):
        raise AssertionError(
            f'0x08057944 last-equal metric tie mismatch: {tie_selector}'
        )

    metric_fx, metric_successor, metric_unit, metric_first_id, metric_second_id = (
        prepare_metric_successor_fixture(100, 105)
    )
    metric_root = metric_fx.target
    metric_root_id = int(metric_root.id)
    metric_successor_id = int(metric_successor.id)
    metric_rng_before = int(rng.get_seed32())
    metric_route_before = repr((
        metric_fx.battle.route_score_grid,
        metric_fx.battle.route_reverse_dir_buffer,
        metric_fx.battle.route_work_snapshot,
        metric_fx.battle.last_route_build,
    ))
    metric_trace = gba_battle_player_unit_no_city_exit_0805815c(
        metric_fx.state,
        metric_fx.battle,
        metric_root_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=metric_first_id,
    )
    metric_applies = tuple(
        metric_trace.get('successor_root_applies_08058064', ()) or ()
    )
    metric_apply = dict(metric_applies[0]) if metric_applies else {}
    metric_before_selector = dict(
        metric_apply.get('selector_08057aa8_preflight', {}) or {}
    )
    metric_after_selector = dict(
        metric_apply.get('selector_08057aa8_rechecked', {}) or {}
    )
    metric_before_picker = dict(
        metric_before_selector.get('auto_picker_08057944', {}) or {}
    )
    metric_after_picker = dict(
        metric_after_selector.get('auto_picker_08057944', {}) or {}
    )
    metric_city_apply = dict(
        metric_apply.get('city_apply_0805746c', {}) or {}
    )
    metric_parent_preflight = dict(
        metric_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    metric_first_city = metric_fx.state.get_city(metric_first_id)
    metric_second_city = metric_fx.state.get_city(metric_second_id)
    metric_first_chain = tuple(
        getattr(metric_first_city, 'stationed_officers', ()) or ()
    )
    metric_second_chain = tuple(
        getattr(metric_second_city, 'stationed_officers', ()) or ()
    )
    metric_route_after = repr((
        metric_fx.battle.route_score_grid,
        metric_fx.battle.route_reverse_dir_buffer,
        metric_fx.battle.route_work_snapshot,
        metric_fx.battle.last_route_build,
    ))
    if (
        len(metric_applies) != 1
        or metric_apply.get('branch')
        != 'live_metric_08057944_city_apply_0805746c'
        or not bool(metric_apply.get('dynamic_metric_selector_08057944', False))
        or int(metric_apply.get('preflight_selected_city_id_not_reused', -1))
        != metric_second_id
        or int(metric_apply.get('live_selected_city_id', -1))
        != metric_first_id
        or not bool(metric_apply.get('target_changed_after_prior_apply', False))
        or metric_before_picker.get('reason')
        != 'max_080a8724_metric_last_tie'
        or metric_after_picker.get('reason')
        != 'max_080a8724_metric_last_tie'
        or int(metric_before_selector.get('selected_city_id', -1))
        != metric_second_id
        or int(metric_after_selector.get('selected_city_id', -1))
        != metric_first_id
        or tuple(metric_apply.get('live_metric_rows_080a8724', ()) or ())
        != (
            {'city_id': metric_first_id, 'metric_080a8724_raw': 107},
            {'city_id': metric_second_id, 'metric_080a8724_raw': 105},
        )
        or tuple(metric_city_apply.get('linked_scan_ids_max_3', ()) or ())
        != (metric_successor_id, 0xFFFF, 0xFFFF)
        or tuple(metric_city_apply.get('linked_scan_marks', ()) or ())
        != (1, 0, 0)
        or not bool(
            dict(metric_city_apply.get('action_end_0805b044_0805c194', {}) or {})
        )
        or not bool(metric_parent_preflight.get('performed', False))
        or 'terminal_same_mode_successor_dynamic_metric'
        not in tuple(metric_parent_preflight.get('reasons', ()) or ())
        or tuple(
            metric_parent_preflight.get('dynamic_successor_metric_officer_ids', ())
            or ()
        ) != (metric_successor_id,)
        or not bool(metric_parent_preflight.get('preflight_commit_rng_match', False))
        or int(metric_root.city_id) != metric_first_id
        or int(metric_successor.city_id) != metric_first_id
        or not metric_first_chain
        or metric_first_chain[0] != metric_root_id
        or metric_first_chain[-1] != metric_successor_id
        or metric_successor_id in metric_second_chain
        or int.from_bytes(
            bytes(metric_first_city.gba_runtime_raw_record)[0x16:0x18],
            'little',
        ) != 114
        or int.from_bytes(
            bytes(metric_second_city.gba_runtime_raw_record)[0x16:0x18],
            'little',
        ) != 105
        or (int(metric_unit.x), int(metric_unit.y)) != (0xFF, 0xFF)
        or tuple(
            dict(metric_trace.get('result_state_write_0200f450_5_6', {}) or {}).get(
                'after', ()
            )
            or ()
        ) != (0, 2)
        or int(rng.get_seed32()) != _rng_seed_after_calls(metric_rng_before, 2)
        or metric_route_after != metric_route_before
    ):
        raise AssertionError(
            f'0x08057944 live metric successor reselection mismatch: {metric_trace}'
        )

    (
        metric_supply_fx,
        metric_supply_successor,
        metric_supply_unit,
        metric_supply_first_id,
        _metric_supply_second_id,
    ) = prepare_metric_successor_fixture(
        100,
        105,
        successor_marked=False,
    )
    metric_supply_id = int(metric_supply_successor.id)
    metric_supply_start = (metric_supply_id - 1) * 0x1C
    metric_supply_table = bytearray(
        bytes(metric_supply_fx.state.gba_officer_runtime_b_table_raw)
    )
    metric_supply_record = bytearray(
        metric_supply_table[
            metric_supply_start:metric_supply_start + 0x1C
        ]
    )
    metric_supply_flags = (
        int.from_bytes(metric_supply_record[0x1A:0x1C], 'little') | 0x0040
    )
    metric_supply_record[0x1A:0x1C] = int(metric_supply_flags).to_bytes(
        2,
        'little',
    )
    metric_supply_table[
        metric_supply_start:metric_supply_start + 0x1C
    ] = metric_supply_record
    metric_supply_fx.state.gba_officer_runtime_b_table_raw = bytes(
        metric_supply_table
    )
    metric_supply_successor.gba_runtime_b_raw_record = bytes(metric_supply_record)
    metric_supply_successor.battle_runtime_flags1a = int(metric_supply_flags)
    metric_supply_unit.battle_runtime_flags1a = int(metric_supply_flags)
    metric_supply_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        metric_supply_fx.state,
        metric_supply_fx.battle,
    )
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            metric_supply_fx.state,
            metric_supply_fx.battle,
            int(metric_supply_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=metric_supply_first_id,
        )
    except ValueError as exc:
        if '0x0040' not in str(exc):
            raise AssertionError(
                f'unexpected 0x08057944 dynamic metric supply rejection: {exc}'
            ) from exc
    else:
        raise AssertionError(
            '0x08057944 accepted dynamic metric terminal mark-0 supply branch'
        )
    metric_supply_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        metric_supply_fx.state,
        metric_supply_fx.battle,
    )
    metric_supply_diff = battle_loop_module._battle_enemy_handler_snapshot_diff(
        metric_supply_before,
        metric_supply_after,
    )
    if any(
        tuple(metric_supply_diff.get(key, ()) or ())
        for key in (
            'runtime_a_changed_offsets',
            'runtime_b_changed_offsets',
            'city_table_changed_offsets',
            'current_city_work_changed_offsets',
            'current_battle_work_changed_offsets',
            'init_work_changed_offsets',
            'battle_global_changed_offsets',
        )
    ) or bool(metric_supply_diff.get('rng_changed', True)) or not bool(
        metric_supply_diff.get('route_work_unchanged', False)
    ) or tuple(metric_supply_diff.get('changed_unit_ids', ()) or ()):
        raise AssertionError(
            '0x08057944 dynamic metric supply failure left primary partial writes: '
            f'{metric_supply_diff}'
        )

    def prepare_different_owner_no_city_successor_fixture(
    ) -> tuple[BattleFixture, Any, Any, int, int]:
        fixture, successor, successor_unit, target_city_id = (
            prepare_successor_root_fixture(successor_marked=True)
        )
        root_owner = int(fixture.target.force_id)
        successor_owner = int(fixture.battle.attacker_force_id)
        if successor_owner == root_owner:
            raise AssertionError(
                '0x08058064 different-owner fixture has identical battle force ids'
            )

        successor_id = int(successor.id)
        runtime_a = bytearray(bytes(fixture.state.gba_officer_runtime_a_table_raw))
        successor_start = (successor_id - 1) * 0x14
        successor_record = bytearray(
            runtime_a[successor_start:successor_start + 0x14]
        )
        successor_record[0x0A] = successor_owner & 0xFF
        runtime_a[successor_start:successor_start + 0x14] = successor_record
        fixture.state.gba_officer_runtime_a_table_raw = bytes(runtime_a)
        successor.gba_runtime_a_raw_record = bytes(successor_record)
        successor.force_id = successor_owner
        successor_unit.force_id = successor_owner

        current_city = fixture.state.get_city(
            int(fixture.battle.current_battle_city_id)
        )
        if current_city is None:
            raise AssertionError(
                '0x08058064 different-owner fixture current city missing'
            )
        city_table = bytearray(bytes(fixture.state.gba_city_runtime_table_raw))
        for city_id in tuple(int(value) for value in current_city.connected_cities):
            city = fixture.state.get_city(city_id)
            if city is None:
                raise AssertionError(
                    f'0x08058064 different-owner adjacent city {city_id} missing'
                )
            raw = bytearray(bytes(city.gba_runtime_raw_record))
            raw[0x18] = root_owner & 0xFF
            city.gba_runtime_raw_record = bytes(raw)
            city.force_id = root_owner
            city_start = city_id * 0x5C
            city_table[city_start:city_start + 0x5C] = raw
        fixture.state.gba_city_runtime_table_raw = bytes(city_table)
        return (
            fixture,
            successor,
            successor_unit,
            target_city_id,
            successor_owner,
        )

    no_city_fx, no_city_successor, no_city_unit, no_city_target_id, no_city_owner = (
        prepare_different_owner_no_city_successor_fixture()
    )
    no_city_root = no_city_fx.target
    no_city_root_id = int(no_city_root.id)
    no_city_successor_id = int(no_city_successor.id)
    no_city_rng_before = int(rng.get_seed32())
    no_city_route_before = repr((
        no_city_fx.battle.route_score_grid,
        no_city_fx.battle.route_reverse_dir_buffer,
        no_city_fx.battle.route_work_snapshot,
        no_city_fx.battle.last_route_build,
    ))
    no_city_trace = gba_battle_player_unit_no_city_exit_0805815c(
        no_city_fx.state,
        no_city_fx.battle,
        no_city_root_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=no_city_target_id,
    )
    no_city_applies = tuple(
        no_city_trace.get('successor_root_applies_08058064', ()) or ()
    )
    no_city_apply = dict(no_city_applies[0]) if no_city_applies else {}
    no_city_selector = dict(
        no_city_apply.get('selector_08057aa8_rechecked', {}) or {}
    )
    no_city_ordinary = dict(
        no_city_apply.get(
            'ordinary_root_exit_0805e788_0805e5ac_0805e618',
            {},
        )
        or {}
    )
    no_city_parent_preflight = dict(
        no_city_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    no_city_target = no_city_fx.state.get_city(no_city_target_id)
    no_city_target_chain = tuple(
        getattr(no_city_target, 'stationed_officers', ()) or ()
    )
    no_city_route_after = repr((
        no_city_fx.battle.route_score_grid,
        no_city_fx.battle.route_reverse_dir_buffer,
        no_city_fx.battle.route_work_snapshot,
        no_city_fx.battle.last_route_build,
    ))
    if (
        len(no_city_applies) != 1
        or no_city_apply.get('branch') != 'no_city_08057a20'
        or int(no_city_apply.get('fresh_head_0803fe9c', -1))
        != no_city_successor_id
        or int(no_city_apply.get('selector_r3', -1)) != 1
        or int(no_city_apply.get('no_city_call_site', -1)) != 0x08057CB8
        or int(no_city_apply.get('owner_force_08006f48', -1)) != no_city_owner
        or bool(no_city_apply.get('same_owner_as_first_root', True))
        or bool(no_city_apply.get('force_head_08009040', True))
        or int(no_city_selector.get('selected_city_id', -1)) != 0xFF
        or bool(no_city_apply.get('action_end_0805b044_0805c194_called', True))
        or bool(no_city_apply.get('pursuit_scan_0805746c_called', True))
        or bool(no_city_apply.get('rng_changed', True))
        or not no_city_ordinary
        or tuple(no_city_ordinary.get('args', ()) or ())[:1]
        != (no_city_successor_id,)
        or not bool(no_city_parent_preflight.get('performed', False))
        or 'terminal_same_mode_successor_no_city'
        not in tuple(no_city_parent_preflight.get('reasons', ()) or ())
        or tuple(
            no_city_parent_preflight.get(
                'terminal_successor_no_city_officer_ids',
                (),
            )
            or ()
        ) != (no_city_successor_id,)
        or not bool(
            no_city_parent_preflight.get('preflight_commit_rng_match', False)
        )
        or int(no_city_root.city_id) != no_city_target_id
        or no_city_root_id not in no_city_target_chain
        or no_city_successor_id in no_city_target_chain
        or (int(no_city_unit.x), int(no_city_unit.y)) != (0xFF, 0xFF)
        or int(no_city_unit.soldiers) != 0
        or int(no_city_unit.runtime_readiness_byte) != 0
        or int.from_bytes(
            bytes(no_city_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            'little',
        ) != 0xFFFF
        or int.from_bytes(
            bytes(no_city_fx.battle.gba_current_city_work_raw)[0x1E:0x20],
            'little',
        ) != no_city_successor_id
        or tuple(
            dict(
                no_city_trace.get('result_state_write_0200f450_5_6', {}) or {}
            ).get('after', ())
            or ()
        ) != (0, 2)
        or int(rng.get_seed32()) != _rng_seed_after_calls(no_city_rng_before, 1)
        or no_city_route_after != no_city_route_before
    ):
        raise AssertionError(
            '0x08058064 different-owner terminal no-city successor mismatch: '
            f'{no_city_trace}'
        )

    (
        no_city_supply_fx,
        no_city_supply_successor,
        no_city_supply_unit,
        no_city_supply_target_id,
        _no_city_supply_owner,
    ) = prepare_different_owner_no_city_successor_fixture()
    no_city_supply_id = int(no_city_supply_successor.id)
    no_city_supply_start = (no_city_supply_id - 1) * 0x1C
    no_city_supply_table = bytearray(
        bytes(no_city_supply_fx.state.gba_officer_runtime_b_table_raw)
    )
    no_city_supply_record = bytearray(
        no_city_supply_table[
            no_city_supply_start:no_city_supply_start + 0x1C
        ]
    )
    no_city_supply_flags = (
        int.from_bytes(no_city_supply_record[0x1A:0x1C], 'little') | 0x0040
    )
    no_city_supply_record[0x1A:0x1C] = int(no_city_supply_flags).to_bytes(
        2,
        'little',
    )
    no_city_supply_table[
        no_city_supply_start:no_city_supply_start + 0x1C
    ] = no_city_supply_record
    no_city_supply_fx.state.gba_officer_runtime_b_table_raw = bytes(
        no_city_supply_table
    )
    no_city_supply_successor.gba_runtime_b_raw_record = bytes(
        no_city_supply_record
    )
    no_city_supply_successor.battle_runtime_flags1a = int(no_city_supply_flags)
    no_city_supply_unit.battle_runtime_flags1a = int(no_city_supply_flags)
    no_city_supply_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        no_city_supply_fx.state,
        no_city_supply_fx.battle,
    )
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            no_city_supply_fx.state,
            no_city_supply_fx.battle,
            int(no_city_supply_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=no_city_supply_target_id,
        )
    except ValueError as exc:
        if '0x0040' not in str(exc):
            raise AssertionError(
                f'unexpected different-owner no-city supply rejection: {exc}'
            ) from exc
    else:
        raise AssertionError(
            '0x08058064 accepted different-owner no-city successor supply branch'
        )
    no_city_supply_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        no_city_supply_fx.state,
        no_city_supply_fx.battle,
    )
    no_city_supply_diff = battle_loop_module._battle_enemy_handler_snapshot_diff(
        no_city_supply_before,
        no_city_supply_after,
    )
    if any(
        tuple(no_city_supply_diff.get(key, ()) or ())
        for key in (
            'runtime_a_changed_offsets',
            'runtime_b_changed_offsets',
            'city_table_changed_offsets',
            'current_city_work_changed_offsets',
            'current_battle_work_changed_offsets',
            'init_work_changed_offsets',
            'battle_global_changed_offsets',
        )
    ) or bool(no_city_supply_diff.get('rng_changed', True)) or not bool(
        no_city_supply_diff.get('route_work_unchanged', False)
    ) or tuple(no_city_supply_diff.get('changed_unit_ids', ()) or ()):
        raise AssertionError(
            '0x08058064 different-owner no-city supply failure left primary '
            f'partial writes: {no_city_supply_diff}'
        )

    mark0_fx, mark0_successor, mark0_successor_unit, mark0_city_id = (
        prepare_successor_root_fixture(successor_marked=False)
    )
    mark0_root = mark0_fx.target
    mark0_root_unit = mark0_fx.target_unit
    mark0_rng_before = int(rng.get_seed32())
    mark0_route_before = repr((
        mark0_fx.battle.route_score_grid,
        mark0_fx.battle.route_reverse_dir_buffer,
        mark0_fx.battle.route_work_snapshot,
        mark0_fx.battle.last_route_build,
    ))
    mark0_trace = gba_battle_player_unit_no_city_exit_0805815c(
        mark0_fx.state,
        mark0_fx.battle,
        int(mark0_root.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=mark0_city_id,
    )
    mark0_applies = tuple(
        mark0_trace.get('successor_root_applies_08058064', ()) or ()
    )
    mark0_apply = dict(mark0_applies[0]) if mark0_applies else {}
    mark0_city_apply = dict(mark0_apply.get('city_apply_0805746c', {}) or {})
    mark0_writeback = dict(mark0_city_apply.get('writeback_080572a0', {}) or {})
    mark0_ordinary = tuple(
        mark0_writeback.get(
            'ordinary_root_exits_0805e788_0805e5ac_0805e618',
            (),
        )
        or ()
    )
    mark0_parent_preflight = dict(
        mark0_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    mark0_target = mark0_fx.state.get_city(mark0_city_id)
    mark0_target_chain = tuple(
        getattr(mark0_target, 'stationed_officers', ()) or ()
    )
    mark0_route_after = repr((
        mark0_fx.battle.route_score_grid,
        mark0_fx.battle.route_reverse_dir_buffer,
        mark0_fx.battle.route_work_snapshot,
        mark0_fx.battle.last_route_build,
    ))
    if (
        len(mark0_applies) != 1
        or not bool(mark0_apply.get('terminal_ordinary_root_mark0', False))
        or tuple(mark0_city_apply.get('linked_scan_ids_max_3', ()) or ())
        != (int(mark0_successor.id), 0xFFFF, 0xFFFF)
        or tuple(mark0_city_apply.get('linked_scan_marks', ()) or ())
        != (0, 0, 0)
        or len(mark0_ordinary) != 1
        or tuple(dict(mark0_ordinary[0]).get('args', ()) or ())[:1]
        != (int(mark0_successor.id),)
        or not bool(
            dict(mark0_city_apply.get('action_end_0805b044_0805c194', {}) or {})
        )
        or not bool(mark0_parent_preflight.get('performed', False))
        or 'terminal_same_mode_successor_mark0'
        not in tuple(mark0_parent_preflight.get('reasons', ()) or ())
        or tuple(
            mark0_parent_preflight.get(
                'terminal_successor_mark0_officer_ids',
                (),
            )
            or ()
        ) != (int(mark0_successor.id),)
        or not bool(
            mark0_parent_preflight.get('preflight_commit_rng_match', False)
        )
        or int(mark0_root.city_id) != int(mark0_city_id)
        or int(mark0_root.id) not in mark0_target_chain
        or int(mark0_successor.id) in mark0_target_chain
        or (int(mark0_root_unit.x), int(mark0_root_unit.y)) != (0xFF, 0xFF)
        or (int(mark0_successor_unit.x), int(mark0_successor_unit.y))
        != (0xFF, 0xFF)
        or int(mark0_successor_unit.soldiers) != 0
        or int(mark0_successor_unit.runtime_readiness_byte) != 0
        or int.from_bytes(
            bytes(mark0_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            'little',
        ) != 0xFFFF
        or tuple(
            dict(
                mark0_trace.get('result_state_write_0200f450_5_6', {}) or {}
            ).get('after', ())
            or ()
        ) != (0, 2)
        or int(rng.get_seed32()) != _rng_seed_after_calls(mark0_rng_before, 2)
        or mark0_route_after != mark0_route_before
    ):
        raise AssertionError(
            f'0x08058064 terminal successor mark-0 apply mismatch: {mark0_trace}'
        )

    supply_fx, supply_successor, supply_unit, supply_city_id = (
        prepare_successor_root_fixture(successor_marked=False)
    )
    supply_id = int(supply_successor.id)
    supply_start = (supply_id - 1) * 0x1C
    supply_table = bytearray(bytes(supply_fx.state.gba_officer_runtime_b_table_raw))
    supply_record = bytearray(supply_table[supply_start:supply_start + 0x1C])
    supply_flags = int.from_bytes(supply_record[0x1A:0x1C], 'little') | 0x0040
    supply_record[0x1A:0x1C] = int(supply_flags).to_bytes(2, 'little')
    supply_table[supply_start:supply_start + 0x1C] = supply_record
    supply_fx.state.gba_officer_runtime_b_table_raw = bytes(supply_table)
    supply_successor.gba_runtime_b_raw_record = bytes(supply_record)
    supply_successor.battle_runtime_flags1a = int(supply_flags)
    supply_unit.battle_runtime_flags1a = int(supply_flags)
    supply_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        supply_fx.state,
        supply_fx.battle,
    )
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            supply_fx.state,
            supply_fx.battle,
            int(supply_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=supply_city_id,
        )
    except ValueError as exc:
        if '0x0040' not in str(exc):
            raise AssertionError(
                f'unexpected 0x08058064 terminal mark-0 supply rejection: {exc}'
            ) from exc
    else:
        raise AssertionError(
            '0x08058064 accepted terminal successor mark-0 supply branch'
        )
    supply_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        supply_fx.state,
        supply_fx.battle,
    )
    supply_diff = battle_loop_module._battle_enemy_handler_snapshot_diff(
        supply_before,
        supply_after,
    )
    if any(
        tuple(supply_diff.get(key, ()) or ())
        for key in (
            'runtime_a_changed_offsets',
            'runtime_b_changed_offsets',
            'city_table_changed_offsets',
            'current_city_work_changed_offsets',
            'current_battle_work_changed_offsets',
            'init_work_changed_offsets',
            'battle_global_changed_offsets',
        )
    ) or bool(supply_diff.get('rng_changed', True)) or not bool(
        supply_diff.get('route_work_unchanged', False)
    ) or tuple(supply_diff.get('changed_unit_ids', ()) or ()):
        raise AssertionError(
            f'0x08058064 mark-0 supply failure left primary partial writes: {supply_diff}'
        )

    nonterminal_fx, _nonterminal_successor, _nonterminal_unit, nonterminal_city_id = (
        prepare_successor_root_fixture(successor_marked=True)
    )
    nonterminal_fx.target.martial = 1
    nonterminal_fx.target.intelligence = 1
    nonterminal_before = manual_gameplay_snapshot(nonterminal_fx)
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            nonterminal_fx.state,
            nonterminal_fx.battle,
            int(nonterminal_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=nonterminal_city_id,
        )
    except ValueError as exc:
        if 'per-prompt manual successor index sequence' not in str(exc):
            raise AssertionError(
                f'unexpected 0x08058064 non-terminal mark-0 rejection: {exc}'
            ) from exc
    else:
        raise AssertionError('0x08058064 accepted a non-terminal root mark-0 path')
    if manual_gameplay_snapshot(nonterminal_fx) != nonterminal_before:
        raise AssertionError(
            '0x08058064 non-terminal root mark-0 rejection performed a partial write'
        )

    raw_promotion_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
        successor_root_count=1,
    )
    raw_root = raw_promotion_fx.target
    raw_successor, raw_successor_unit = raw_promotion_fx.defenders[1]
    raw_force = raw_promotion_fx.state.get_force(int(raw_root.force_id))
    if raw_force is None:
        raise AssertionError('0x0805DBFC raw promotion force missing')
    raw_force_record = bytearray(bytes(raw_force.gba_runtime_raw_record))
    raw_force_record[0:2] = int(raw_successor.id).to_bytes(2, 'little')
    raw_force.gba_runtime_raw_record = bytes(raw_force_record)
    raw_force.head_officer_id = int(raw_successor.id)

    raw_successor_start = (int(raw_successor.id) - 1) * 0x1C
    raw_runtime_b = bytearray(
        bytes(raw_promotion_fx.state.gba_officer_runtime_b_table_raw)
    )
    raw_successor_record = bytearray(
        raw_runtime_b[raw_successor_start:raw_successor_start + 0x1C]
    )
    raw_successor_record[0x08:0x0A] = (
        int.from_bytes(raw_successor_record[0x08:0x0A], 'little') | 0x0400
    ).to_bytes(2, 'little')
    raw_runtime_b[
        raw_successor_start:raw_successor_start + 0x1C
    ] = raw_successor_record
    raw_promotion_fx.state.gba_officer_runtime_b_table_raw = bytes(raw_runtime_b)
    raw_successor.gba_runtime_b_raw_record = bytes(raw_successor_record)

    raw_init_before = bytes(raw_promotion_fx.battle.battle_template_init_block)
    raw_expected_first_empty_slot = next(
        slot
        for slot in range(battle_init_module.GBA_BATTLE_INIT_ENTRY_COUNT)
        if int.from_bytes(
            raw_init_before[
                battle_init_module.gba_battle_init_entry_offset(slot) + 0x08:
                battle_init_module.gba_battle_init_entry_offset(slot) + 0x0A
            ],
            'little',
        ) in (0, int(raw_root.id), int(raw_successor.id))
    )
    raw_rng_before = int(rng.get_seed32())
    raw_route_before = repr((
        raw_promotion_fx.battle.route_score_grid,
        raw_promotion_fx.battle.route_reverse_dir_buffer,
        raw_promotion_fx.battle.route_work_snapshot,
        raw_promotion_fx.battle.last_route_build,
    ))
    raw_promotion = (
        battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            raw_promotion_fx.state,
            raw_promotion_fx.battle,
            int(raw_root.id),
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
        )
    )
    raw_active_read = dict(
        raw_promotion.get('successor_init_active_read_080bb5f4', {}) or {}
    )
    raw_successor_reset = dict(
        raw_promotion.get('successor_init_reset_080bb1e4', {}) or {}
    )
    raw_insert = dict(
        raw_promotion.get(
            'successor_init_insert_080bb178_080ba194',
            {},
        )
        or {}
    )
    raw_restore = dict(
        raw_promotion.get(
            'successor_init_active_restore_080bb660_080bb714',
            {},
        )
        or {}
    )
    raw_init_after = bytes(raw_promotion_fx.battle.battle_template_init_block)
    raw_insert_offset = int(raw_insert.get('matched_entry_offset', -1))
    raw_successor_after = bytes(raw_successor.gba_runtime_b_raw_record)
    raw_route_after = repr((
        raw_promotion_fx.battle.route_score_grid,
        raw_promotion_fx.battle.route_reverse_dir_buffer,
        raw_promotion_fx.battle.route_work_snapshot,
        raw_promotion_fx.battle.last_route_build,
    ))
    if (
        not bool(raw_promotion.get('same_mode_successor_promotion_0805dbfc', False))
        or int(raw_promotion.get('promoted_successor_officer_id', -1))
        != int(raw_successor.id)
        or int.from_bytes(
            bytes(raw_promotion_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            'little',
        ) != int(raw_successor.id)
        or int.from_bytes(raw_successor_after[0x0C:0x0E], 'little') != 0xFFFF
        or not (int.from_bytes(raw_successor_after[0x1A:0x1C], 'little') & 0x0020)
        or (int.from_bytes(raw_successor_after[0x08:0x0A], 'little') & 0x0400)
        or int(raw_active_read.get('active_value', -1)) != 1
        or int(raw_active_read.get('matched_slot', -1))
        != int(raw_successor_reset.get('matched_slot', -2))
        or int(raw_insert.get('matched_slot', -1))
        != int(raw_expected_first_empty_slot)
        or int(raw_restore.get('matched_slot', -1))
        != int(raw_insert.get('matched_slot', -2))
        or int(raw_restore.get('active_after', -1)) != 1
        or int(raw_insert.get('packed_placement_descriptor', -1)) != 0x0A80
        or raw_insert_offset < 0
        or int.from_bytes(
            raw_init_after[raw_insert_offset + 0x08:raw_insert_offset + 0x0A],
            'little',
        ) != int(raw_successor.id)
        or int.from_bytes(
            raw_init_after[raw_insert_offset + 0x0A:raw_insert_offset + 0x0C],
            'little',
        ) != 1
        or int.from_bytes(raw_init_after[0x178:0x17A], 'little')
        != int(raw_successor.id)
        or raw_init_after == raw_init_before
        or int(rng.get_seed32()) != raw_rng_before
        or raw_route_after != raw_route_before
    ):
        raise AssertionError(
            f'0x0805DBFC count-one raw promotion mismatch: {raw_promotion}'
        )

    def configure_ordinary_successor_scores(
        fx: BattleFixture,
        rows: tuple[tuple[int, int, int, int, int, int, int], ...],
    ) -> tuple[Any, tuple[tuple[Any, Any], ...]]:
        root = fx.target
        candidates = tuple(fx.defenders[1:1 + len(rows)])
        if len(candidates) != len(rows):
            raise AssertionError('0x0805D8B4 focused fixture candidate count mismatch')
        force = fx.state.get_force(int(root.force_id))
        if force is None:
            raise AssertionError('0x0805DBFC focused fixture force missing')
        force_raw = bytearray(bytes(force.gba_runtime_raw_record))
        force_raw[0:2] = int(candidates[0][0].id).to_bytes(2, 'little')
        force.gba_runtime_raw_record = bytes(force_raw)
        force.head_officer_id = int(candidates[0][0].id)

        runtime_a = bytearray(bytes(fx.state.gba_officer_runtime_a_table_raw))
        runtime_b = bytearray(bytes(fx.state.gba_officer_runtime_b_table_raw))
        current_year = int.from_bytes(
            bytes(fx.state.gba_scenario_header_raw)[0:2],
            'little',
        )
        for (officer, unit), row in zip(candidates, rows):
            age, status, loyalty, leadership, charm, martial, intelligence = row
            officer_id = int(officer.id)
            if officer_id > 0x124:
                raise AssertionError(
                    f'0x0805D8B4 focused age fixture requires ordinary id, got {officer_id}'
                )
            birth_byte = current_year - int(age) - 100
            if not 0 <= birth_byte <= 0xFF:
                raise AssertionError(
                    f'0x08008A30 focused birth byte out of range: {birth_byte}'
                )
            profile = bytearray(bytes(officer.gba_profile_raw_record))
            profile[0x14:0x16] = b'\x00\x00'
            profile[0x19] = int(birth_byte)
            profile[0x1A] = 0
            profile[0x1E] = int(leadership)
            profile[0x1F] = int(martial)
            profile[0x20] = int(intelligence)
            profile[0x22] = int(charm)
            officer.gba_profile_raw_record = bytes(profile)

            a_start = (officer_id - 1) * 0x14
            a_record = bytearray(runtime_a[a_start:a_start + 0x14])
            a_record[0x04:0x08] = b'\x00\x00\x00\x00'
            a_record[0x08] = int(loyalty)
            a_record[0x10:0x12] = int(status).to_bytes(2, 'little')
            runtime_a[a_start:a_start + 0x14] = a_record
            officer.gba_runtime_a_raw_record = bytes(a_record)
            officer.loyalty = int(loyalty)

            b_start = (officer_id - 1) * 0x1C
            b_record = bytearray(runtime_b[b_start:b_start + 0x1C])
            wound_bucket = {20: 0, 30: 1, 90: 2}.get(int(leadership), 0)
            flags08 = int.from_bytes(b_record[0x08:0x0A], 'little')
            b_record[0x08:0x0A] = (
                (flags08 & ~0x0007) | int(wound_bucket) | 0x0400
            ).to_bytes(2, 'little')
            runtime_b[b_start:b_start + 0x1C] = b_record
            officer.gba_runtime_b_raw_record = bytes(b_record)
            officer.runtime_flags = (
                int(getattr(officer, 'runtime_flags', 0)) & ~0x0007
            ) | int(wound_bucket)
        fx.state.gba_officer_runtime_a_table_raw = bytes(runtime_a)
        fx.state.gba_officer_runtime_b_table_raw = bytes(runtime_b)
        global_raw = bytearray(bytes(fx.state.gba_global_02013500_raw))
        global_raw[0:4] = (
            int.from_bytes(global_raw[0:4], 'little') | 0x10
        ).to_bytes(4, 'little')
        fx.state.gba_global_02013500_raw = bytes(global_raw)
        return root, candidates

    multi_fx = new_fixture(
        human_owner=False,
        bit20=True,
        delegated=False,
        successor_root_count=3,
    )
    multi_root, multi_candidates = configure_ordinary_successor_scores(
        multi_fx,
        (
            (20, 3, 10, 20, 20, 20, 20),
            (30, 1, 60, 90, 90, 90, 90),
            (40, 2, 20, 30, 30, 30, 30),
        ),
    )
    multi_ids = tuple(int(row[0].id) for row in multi_candidates)
    multi_runtime_a_before = bytes(multi_fx.state.gba_officer_runtime_a_table_raw)
    multi_global_before = bytes(multi_fx.state.gba_global_02013500_raw)
    multi_rng_before = int(rng.get_seed32())
    multi_route_before = repr((
        multi_fx.battle.route_score_grid,
        multi_fx.battle.route_reverse_dir_buffer,
        multi_fx.battle.route_work_snapshot,
        multi_fx.battle.last_route_build,
    ))
    multi_trace = battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
        multi_fx.state,
        multi_fx.battle,
        int(multi_root.id),
        0,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
    )
    multi_selection = dict(
        multi_trace.get('successor_selection_0805dc8e_0805d8b4', {}) or {}
    )
    multi_rows = tuple(multi_selection.get('score_rows', ()) or ())
    multi_runtime_b = bytes(multi_fx.state.gba_officer_runtime_b_table_raw)
    multi_flags08 = tuple(
        int.from_bytes(
            multi_runtime_b[(officer_id - 1) * 0x1C + 0x08:(officer_id - 1) * 0x1C + 0x0A],
            'little',
        )
        for officer_id in multi_ids
    )
    multi_route_after = repr((
        multi_fx.battle.route_score_grid,
        multi_fx.battle.route_reverse_dir_buffer,
        multi_fx.battle.route_work_snapshot,
        multi_fx.battle.last_route_build,
    ))
    if (
        tuple(multi_trace.get('active_candidate_ids_08040834', ()) or ()) != multi_ids
        or tuple(multi_trace.get('same_mode_chain_before_0805aa40', ()) or ()) != multi_ids
        or tuple(multi_trace.get('same_mode_chain_after_0805aa40_0805a924', ()) or ())
        != (multi_ids[1], multi_ids[0], multi_ids[2])
        or int(multi_trace.get('promoted_successor_officer_id', -1)) != multi_ids[1]
        or int(multi_selection.get('return_value_u16', -1)) != multi_ids[1]
        or tuple(int(dict(row).get('score_u16', -1)) for row in multi_rows)
        != (96, 366, 166)
        or tuple(int(dict(row).get('wound_bucket_08007d5c', -1)) for row in multi_rows)
        != (0, 2, 1)
        or tuple(int(dict(row).get('effective_leadership_080069d8', -1)) for row in multi_rows)
        != (20, 82, 26)
        or int.from_bytes(bytes(multi_fx.battle.gba_current_city_work_raw)[0x06:0x08], 'little')
        != multi_ids[1]
        or tuple(bool(value & 0x0400) for value in multi_flags08) != (True, False, True)
        or (multi_flags08[1] & 0x0007) != 2
        or bytes(multi_fx.state.gba_officer_runtime_a_table_raw) != multi_runtime_a_before
        or bytes(multi_fx.state.gba_global_02013500_raw) != multi_global_before
        or int(rng.get_seed32()) != multi_rng_before
        or multi_route_after != multi_route_before
        or bool(multi_trace.get('rng_changed', True))
        or not bool(multi_trace.get('route_work_unchanged', False))
    ):
        raise AssertionError(f'0x0805D8B4 three-root automatic selection mismatch: {multi_trace}')

    manual_middle_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
        successor_root_count=3,
    )
    manual_middle_root, manual_middle_candidates = configure_ordinary_successor_scores(
        manual_middle_fx,
        (
            (20, 3, 10, 20, 20, 20, 20),
            (30, 1, 60, 90, 90, 90, 90),
            (40, 2, 20, 30, 30, 30, 30),
        ),
    )
    manual_middle_ids = tuple(
        int(row[0].id) for row in manual_middle_candidates
    )
    manual_middle_runtime_a_before = bytes(
        manual_middle_fx.state.gba_officer_runtime_a_table_raw
    )
    manual_middle_global_before = bytes(
        manual_middle_fx.state.gba_global_02013500_raw
    )
    manual_middle_rng_before = int(rng.get_seed32())
    manual_middle_route_before = repr((
        manual_middle_fx.battle.route_score_grid,
        manual_middle_fx.battle.route_reverse_dir_buffer,
        manual_middle_fx.battle.route_work_snapshot,
        manual_middle_fx.battle.last_route_build,
    ))
    manual_middle_trace = (
        battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            manual_middle_fx.state,
            manual_middle_fx.battle,
            int(manual_middle_root.id),
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            manual_successor_selector_index_080af594=1,
        )
    )
    manual_middle_selection = dict(
        manual_middle_trace.get(
            'successor_selection_0805dc8e_0805d8b4',
            {},
        )
        or {}
    )
    manual_middle_input = dict(
        manual_middle_selection.get('input_semantics', {}) or {}
    )
    manual_middle_runtime_b = bytes(
        manual_middle_fx.state.gba_officer_runtime_b_table_raw
    )
    manual_middle_flags08 = tuple(
        int.from_bytes(
            manual_middle_runtime_b[
                (officer_id - 1) * 0x1C + 0x08:
                (officer_id - 1) * 0x1C + 0x0A
            ],
            'little',
        )
        for officer_id in manual_middle_ids
    )
    manual_middle_route_after = repr((
        manual_middle_fx.battle.route_score_grid,
        manual_middle_fx.battle.route_reverse_dir_buffer,
        manual_middle_fx.battle.route_work_snapshot,
        manual_middle_fx.battle.last_route_build,
    ))
    if (
        tuple(manual_middle_selection.get('candidate_officer_ids_in_table_order', ()) or ())
        != manual_middle_ids
        or tuple(manual_middle_selection.get('candidate_table_u16_with_sentinel', ()) or ())
        != manual_middle_ids + (0xFFFF,)
        or int(manual_middle_selection.get('selector_index_u16', -1)) != 1
        or int(manual_middle_selection.get('return_value_u16', -1))
        != manual_middle_ids[1]
        or int(manual_middle_trace.get('promoted_successor_officer_id', -1))
        != manual_middle_ids[1]
        or int(
            manual_middle_trace.get(
                'successor_common_apply_tail_addr_0805dcee',
                0,
            )
        )
        != 0x0805DCEE
        or not bool(
            manual_middle_trace.get(
                'manual_and_automatic_share_apply_tail',
                False,
            )
        )
        or tuple(
            manual_middle_trace.get(
                'same_mode_chain_after_0805aa40_0805a924',
                (),
            )
            or ()
        )
        != (manual_middle_ids[1], manual_middle_ids[0], manual_middle_ids[2])
        or int(manual_middle_input.get('ui_flags_u8', -1)) != 0x11
        or int(manual_middle_input.get('ui_object_field_6e_u16', -1)) != 0
        or int(manual_middle_input.get('selector_descriptor_mask_u16', -1))
        != 0x00F5
        or bool(manual_middle_input.get('cancel_reachable', True))
        or bool(manual_middle_input.get('no_selection_reachable', True))
        or tuple(bool(value & 0x0400) for value in manual_middle_flags08)
        != (True, False, True)
        or bytes(manual_middle_fx.state.gba_officer_runtime_a_table_raw)
        != manual_middle_runtime_a_before
        or bytes(manual_middle_fx.state.gba_global_02013500_raw)
        != manual_middle_global_before
        or int(rng.get_seed32()) != manual_middle_rng_before
        or manual_middle_route_after != manual_middle_route_before
        or bool(manual_middle_trace.get('rng_changed', True))
        or not bool(manual_middle_trace.get('route_work_unchanged', False))
    ):
        raise AssertionError(
            '0x0805DC8E middle manual selection/common apply mismatch: '
            f'{manual_middle_trace}'
        )

    manual_first_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
        successor_root_count=3,
    )
    manual_first_root, manual_first_candidates = configure_ordinary_successor_scores(
        manual_first_fx,
        ((30, 2, 20, 60, 60, 60, 60),) * 3,
    )
    manual_first_ids = tuple(int(row[0].id) for row in manual_first_candidates)
    manual_first_trace = (
        battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            manual_first_fx.state,
            manual_first_fx.battle,
            int(manual_first_root.id),
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            manual_successor_selector_index_080af594=0,
        )
    )
    manual_first_selection = dict(
        manual_first_trace.get(
            'successor_selection_0805dc8e_0805d8b4',
            {},
        )
        or {}
    )
    if (
        int(manual_first_selection.get('return_value_u16', -1))
        != manual_first_ids[0]
        or tuple(
            manual_first_trace.get(
                'same_mode_chain_after_0805aa40_0805a924',
                (),
            )
            or ()
        )
        != manual_first_ids
    ):
        raise AssertionError(
            f'0x0805DC8E first manual selection mismatch: {manual_first_trace}'
        )

    masked_b_then_a = commands_module.gba_selector_runner_080c609c(
        0x12,
        current_cell=1,
        width=1,
        height=3,
        input_results_080010cc=[
            commands_module.GBA_INPUT_KEY_B,
            commands_module.GBA_INPUT_KEY_A,
        ],
        input_mask_results_080d1804=[0x00F5, 0x00F5],
    )
    masked_input_rows = tuple(
        row
        for row in tuple(masked_b_then_a.get('trace', ()) or ())
        if 'effective_key' in row
    )
    if (
        int(masked_b_then_a.get('result', -1)) != 1
        or tuple(
            (int(row.get('effective_key', -1)), str(row.get('branch', '')))
            for row in masked_input_rows
        )
        != ((0, 'ignored'), (commands_module.GBA_INPUT_KEY_A, 'accept'))
    ):
        raise AssertionError(
            f'0x0805DC8E 0x00F5 B-mask/retry mismatch: {masked_b_then_a}'
        )

    manual_missing_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
        successor_root_count=3,
    )
    manual_missing_root, manual_missing_candidates = configure_ordinary_successor_scores(
        manual_missing_fx,
        ((30, 2, 20, 60, 60, 60, 60),) * 3,
    )
    manual_missing_ids = tuple(int(row[0].id) for row in manual_missing_candidates)
    manual_missing_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        manual_missing_fx.state,
        manual_missing_fx.battle,
    )
    try:
        battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            manual_missing_fx.state,
            manual_missing_fx.battle,
            int(manual_missing_root.id),
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
        )
    except ValueError as exc:
        if 'requires explicit selector_index_080af594' not in str(exc):
            raise AssertionError(
                f'unexpected 0x0805DC8E missing-input rejection: {exc}'
            ) from exc
    else:
        raise AssertionError('0x0805DC8E accepted a missing manual selector index')
    manual_missing_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        manual_missing_fx.state,
        manual_missing_fx.battle,
    )
    if manual_missing_after != manual_missing_before:
        raise AssertionError('0x0805DC8E missing input performed a partial write')
    for invalid_index, expected_text in (
        (0xFFFF, 'native B/cancel cannot return 0xFFFF'),
        (len(manual_missing_ids), 'is outside'),
    ):
        try:
            battle_loop_module._battle_ordinary_successor_manual_select_0805dc8e(
                manual_missing_ids,
                invalid_index,
            )
        except ValueError as exc:
            if expected_text not in str(exc):
                raise AssertionError(
                    f'unexpected 0x0805DC8E invalid-index rejection: {exc}'
                ) from exc
        else:
            raise AssertionError(
                f'0x0805DC8E accepted invalid selector index {invalid_index}'
            )

    tie_fx = new_fixture(
        human_owner=False,
        bit20=True,
        delegated=True,
        successor_root_count=3,
    )
    _tie_root, tie_candidates = configure_ordinary_successor_scores(
        tie_fx,
        ((30, 2, 20, 60, 60, 60, 60),) * 3,
    )
    tie_ids = tuple(int(row[0].id) for row in tie_candidates)
    tie_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        tie_fx.state,
        tie_fx.battle,
    )
    tie_selection = battle_loop_module._battle_ordinary_successor_auto_select_0805d8b4(
        tie_fx.state,
        tie_ids,
    )
    zero_selection = battle_loop_module._battle_ordinary_successor_auto_select_0805d8b4(
        tie_fx.state,
        (),
    )
    tie_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        tie_fx.state,
        tie_fx.battle,
    )
    tie_scores = tuple(
        int(dict(row).get('score_u16', -1))
        for row in tuple(tie_selection.get('score_rows', ()) or ())
    )
    if (
        int(tie_selection.get('return_value_u16', -1)) != tie_ids[0]
        or len(set(tie_scores)) != 1
        or int(zero_selection.get('return_value_u16', 0)) != 0xFFFF
        or tuple(zero_selection.get('score_rows', ()) or ())
        or tie_after != tie_before
    ):
        raise AssertionError(
            f'0x0805D8B4 tie/count-zero mismatch: tie={tie_selection}, zero={zero_selection}'
        )

    zero_active_fx = new_fixture(
        human_owner=False,
        bit20=True,
        delegated=True,
        successor_root_count=3,
    )
    zero_root, zero_candidates = configure_ordinary_successor_scores(
        zero_active_fx,
        ((30, 2, 20, 60, 60, 60, 60),) * 3,
    )
    zero_runtime_b = bytearray(bytes(zero_active_fx.state.gba_officer_runtime_b_table_raw))
    for officer, unit in zero_candidates:
        officer_id = int(officer.id)
        start = (officer_id - 1) * 0x1C
        record = bytearray(zero_runtime_b[start:start + 0x1C])
        flags1a = int.from_bytes(record[0x1A:0x1C], 'little') & ~0x0008
        record[0x1A:0x1C] = int(flags1a).to_bytes(2, 'little')
        zero_runtime_b[start:start + 0x1C] = record
        officer.gba_runtime_b_raw_record = bytes(record)
        officer.battle_runtime_flags1a = int(flags1a)
        unit.battle_runtime_flags1a = int(flags1a)
    zero_active_fx.state.gba_officer_runtime_b_table_raw = bytes(zero_runtime_b)
    zero_active_before = battle_loop_module._battle_enemy_handler_state_snapshot(
        zero_active_fx.state,
        zero_active_fx.battle,
    )
    try:
        battle_loop_module._battle_ordinary_root_exit_apply_0805e788_r2_r3_zero(
            zero_active_fx.state,
            zero_active_fx.battle,
            int(zero_root.id),
            0,
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
        )
    except ValueError as exc:
        if 'zero 0x0805BD98-active candidates' not in str(exc):
            raise AssertionError(f'unexpected 0x0805DBFC zero-active rejection: {exc}') from exc
    else:
        raise AssertionError('0x0805DBFC accepted a nonempty ring with zero active candidates')
    zero_active_after = battle_loop_module._battle_enemy_handler_state_snapshot(
        zero_active_fx.state,
        zero_active_fx.battle,
    )
    if zero_active_after != zero_active_before:
        raise AssertionError('0x0805DBFC zero-active rejection performed a partial write')

    parent_promotion_fx, parent_successor, _parent_unit, parent_city_id = (
        prepare_successor_root_fixture(successor_marked=True)
    )
    parent_root = parent_promotion_fx.target
    parent_root.martial = 1
    parent_root.intelligence = 1
    parent_force = parent_promotion_fx.state.get_force(int(parent_root.force_id))
    if parent_force is None:
        raise AssertionError('0x0805DBFC parent promotion force missing')
    parent_force_raw = bytearray(bytes(parent_force.gba_runtime_raw_record))
    parent_force_raw[0:2] = int(parent_successor.id).to_bytes(2, 'little')
    parent_force.gba_runtime_raw_record = bytes(parent_force_raw)
    parent_force.head_officer_id = int(parent_successor.id)
    parent_rng_before = int(rng.get_seed32())
    parent_trace = gba_battle_player_unit_no_city_exit_0805815c(
        parent_promotion_fx.state,
        parent_promotion_fx.battle,
        int(parent_root.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=parent_city_id,
    )
    parent_first_apply = dict(
        parent_trace.get('selected_city_apply_0805746c', {}) or {}
    )
    parent_writeback = dict(parent_first_apply.get('writeback_080572a0', {}) or {})
    parent_ordinary_rows = tuple(
        parent_writeback.get(
            'ordinary_root_exits_0805e788_0805e5ac_0805e618_0805dbfc',
            (),
        )
        or ()
    )
    parent_successor_applies = tuple(
        parent_trace.get('successor_root_applies_08058064', ()) or ()
    )
    parent_preflight = dict(
        parent_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    if (
        not bool(
            parent_first_apply.get(
                'first_root_mark0_promotes_single_successor_0805dbfc',
                False,
            )
        )
        or len(parent_ordinary_rows) != 1
        or not bool(
            dict(parent_ordinary_rows[0]).get(
                'same_mode_successor_promotion_0805dbfc',
                False,
            )
        )
        or len(parent_successor_applies) != 1
        or int(dict(parent_successor_applies[0]).get('fresh_head_0803fe9c', -1))
        != int(parent_successor.id)
        or 'first_root_mark0_promotes_single_successor_0805dbfc'
        not in tuple(parent_preflight.get('reasons', ()) or ())
        or not bool(parent_preflight.get('preflight_commit_rng_match', False))
        or int.from_bytes(
            bytes(parent_promotion_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            'little',
        ) != 0xFFFF
        or int(rng.get_seed32()) != _rng_seed_after_calls(parent_rng_before, 2)
    ):
        raise AssertionError(
            f'0x0805746C -> 0x0805DBFC parent promotion mismatch: {parent_trace}'
        )

    no_city_promotion_fx, no_city_middle, no_city_middle_unit, no_city_city_id = (
        prepare_successor_root_fixture(
            successor_marked=True,
            successor_root_count=2,
        )
    )
    no_city_tail, _no_city_tail_unit = no_city_promotion_fx.defenders[2]
    no_city_root_owner = int(no_city_promotion_fx.target.force_id)
    no_city_middle_owner = int(no_city_promotion_fx.battle.attacker_force_id)
    if no_city_middle_owner == no_city_root_owner:
        raise AssertionError('0x08057A20 promotion fixture force ids are identical')

    no_city_middle_id = int(no_city_middle.id)
    no_city_runtime_a = bytearray(
        bytes(no_city_promotion_fx.state.gba_officer_runtime_a_table_raw)
    )
    no_city_middle_a_start = (no_city_middle_id - 1) * 0x14
    no_city_middle_a = bytearray(
        no_city_runtime_a[
            no_city_middle_a_start:no_city_middle_a_start + 0x14
        ]
    )
    no_city_middle_a[0x0A] = no_city_middle_owner & 0xFF
    no_city_runtime_a[
        no_city_middle_a_start:no_city_middle_a_start + 0x14
    ] = no_city_middle_a
    no_city_promotion_fx.state.gba_officer_runtime_a_table_raw = bytes(
        no_city_runtime_a
    )
    no_city_middle.gba_runtime_a_raw_record = bytes(no_city_middle_a)
    no_city_middle.force_id = int(no_city_middle_owner)
    no_city_middle_unit.force_id = int(no_city_middle_owner)

    no_city_current = no_city_promotion_fx.state.get_city(
        int(no_city_promotion_fx.battle.current_battle_city_id)
    )
    if no_city_current is None:
        raise AssertionError('0x08057A20 promotion current city missing')
    no_city_city_table = bytearray(
        bytes(no_city_promotion_fx.state.gba_city_runtime_table_raw)
    )
    for adjacent_id in tuple(int(value) for value in no_city_current.connected_cities):
        adjacent = no_city_promotion_fx.state.get_city(adjacent_id)
        if adjacent is None:
            raise AssertionError(
                f'0x08057A20 promotion adjacent city {adjacent_id} missing'
            )
        adjacent_raw = bytearray(bytes(adjacent.gba_runtime_raw_record))
        adjacent_raw[0x18] = no_city_root_owner & 0xFF
        adjacent.gba_runtime_raw_record = bytes(adjacent_raw)
        adjacent.force_id = int(no_city_root_owner)
        adjacent_start = adjacent_id * 0x5C
        no_city_city_table[
            adjacent_start:adjacent_start + 0x5C
        ] = adjacent_raw
    no_city_promotion_fx.state.gba_city_runtime_table_raw = bytes(
        no_city_city_table
    )

    no_city_promotion_rng_before = int(rng.get_seed32())
    no_city_promotion_trace = gba_battle_player_unit_no_city_exit_0805815c(
        no_city_promotion_fx.state,
        no_city_promotion_fx.battle,
        int(no_city_promotion_fx.target.id),
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=no_city_city_id,
    )
    no_city_promotion_applies = tuple(
        no_city_promotion_trace.get('successor_root_applies_08058064', ()) or ()
    )
    no_city_middle_apply = (
        dict(no_city_promotion_applies[0]) if no_city_promotion_applies else {}
    )
    no_city_middle_ordinary = dict(
        no_city_middle_apply.get(
            'ordinary_root_exit_0805e788_0805e5ac_0805e618',
            {},
        )
        or {}
    )
    no_city_promotion_preflight = dict(
        no_city_promotion_trace.get('atomic_parent_preflight_08058064', {}) or {}
    )
    if (
        len(no_city_promotion_applies) != 2
        or no_city_middle_apply.get('branch') != 'no_city_08057a20'
        or int(no_city_middle_apply.get('fresh_head_0803fe9c', -1))
        != no_city_middle_id
        or not bool(
            no_city_middle_apply.get(
                'nonterminal_no_city_ordinary_unlink_0805aa40',
                False,
            )
        )
        or bool(
            no_city_middle_ordinary.get(
                'same_mode_successor_promotion_0805dbfc',
                False,
            )
        )
        or not bool(
            no_city_middle_ordinary.get('dbfc_early_return_bit20_zero', False)
        )
        or int(no_city_middle_ordinary.get('promoted_successor_officer_id', -1))
        != 0xFFFF
        or int(dict(no_city_promotion_applies[1]).get('fresh_head_0803fe9c', -1))
        != int(no_city_tail.id)
        or 'nonterminal_no_city_ordinary_unlink_0805aa40'
        not in tuple(no_city_promotion_preflight.get('reasons', ()) or ())
        or tuple(
            no_city_promotion_preflight.get(
                'nonterminal_successor_no_city_officer_ids',
                (),
            )
            or ()
        ) != (no_city_middle_id,)
        or not bool(
            no_city_promotion_preflight.get('preflight_commit_rng_match', False)
        )
        or int.from_bytes(
            bytes(no_city_promotion_fx.battle.gba_current_city_work_raw)[0x06:0x08],
            'little',
        ) != 0xFFFF
        or int(rng.get_seed32())
        != _rng_seed_after_calls(no_city_promotion_rng_before, 2)
    ):
        raise AssertionError(
            '0x08057A20 -> 0x0805DBFC no-city promotion mismatch: '
            f'{no_city_promotion_trace}'
        )

    direct_mark_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    direct_mark_work = bytearray(
        bytes(direct_mark_fx.battle.gba_current_battle_work_raw)
    )
    direct_mark_work[0x06] = 5
    direct_mark_fx.battle.gba_current_battle_work_raw = bytes(direct_mark_work)
    direct_mark_fx.state.gba_last_battle_current_battle_work = bytes(direct_mark_work)
    direct_mark_seed = int(rng.get_seed32())
    direct_mark_scan = battle_loop_module._battle_ai_retreat_pursuit_scan_0805746c(
        direct_mark_fx.state,
        direct_mark_fx.battle,
        direct_mark_fx.target,
        direct_mark_fx.target_unit,
        int(
            direct_mark_fx.state.get_city(
                int(direct_mark_fx.battle.current_battle_city_id)
            ).connected_cities[0]
        ),
        0,
        apply_post_effects=False,
    )
    direct_mark_row = dict(
        tuple(direct_mark_scan.get("scan_trace", ()) or ())[0]
    )
    if (
        tuple(direct_mark_scan.get("linked_scan_marks", ()) or ()) != (1, 0, 0)
        or direct_mark_row.get("reason") != "battle_work_result_state_5"
        or bool(dict(direct_mark_row.get("special_item_test_0805c9a8", {}) or {}).get("called", True))
        or bool(direct_mark_row.get("rng_called", True))
        or int(rng.get_seed32()) != direct_mark_seed
    ):
        raise AssertionError(
            f"0x0805746C result-state-5 direct mark mismatch: {direct_mark_scan}"
        )

    inactive_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    inactive_root = inactive_fx.target
    inactive_unit = inactive_fx.target_unit
    inactive_id = int(inactive_root.id)
    inactive_runtime_b = bytearray(
        bytes(inactive_fx.state.gba_officer_runtime_b_table_raw)
    )
    inactive_start = (inactive_id - 1) * 0x1C
    inactive_record = bytearray(
        inactive_runtime_b[inactive_start:inactive_start + 0x1C]
    )
    inactive_flags = int.from_bytes(inactive_record[0x1A:0x1C], "little") & ~0x0008
    inactive_record[0x1A:0x1C] = inactive_flags.to_bytes(2, "little")
    inactive_runtime_b[inactive_start:inactive_start + 0x1C] = inactive_record
    inactive_fx.state.gba_officer_runtime_b_table_raw = bytes(inactive_runtime_b)
    inactive_root.gba_runtime_b_raw_record = bytes(inactive_record)
    inactive_root.battle_runtime_flags1a = inactive_flags
    inactive_unit.battle_runtime_flags1a = inactive_flags
    inactive_seed_before = int(rng.get_seed32())
    inactive_scan = battle_loop_module._battle_ai_retreat_pursuit_scan_0805746c(
        inactive_fx.state,
        inactive_fx.battle,
        inactive_root,
        inactive_unit,
        int(
            inactive_fx.state.get_city(
                int(inactive_fx.battle.current_battle_city_id)
            ).connected_cities[0]
        ),
        0,
        apply_post_effects=False,
    )
    inactive_row = dict(tuple(inactive_scan.get("scan_trace", ()) or ())[0])
    if (
        tuple(inactive_scan.get("linked_scan_marks", ()) or ()) != (1, 0, 0)
        or int(inactive_row.get("threshold_after_min100", -1)) != 0
        or not bool(inactive_row.get("rng_called", False))
        or bool(inactive_scan.get("pursuit_marker", True))
        or int(rng.get_seed32()) != _rng_seed_after_calls(inactive_seed_before, 1)
    ):
        raise AssertionError(
            f"0x0805746C inactive-root flag0 forced mark mismatch: {inactive_scan}"
        )

    overflow_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
        linked_member_count=3,
    )
    overflow_before = manual_gameplay_snapshot(overflow_fx)
    overflow_city = overflow_fx.state.get_city(
        int(overflow_fx.battle.current_battle_city_id)
    )
    if overflow_city is None:
        raise AssertionError("0x0805746C overflow fixture current city missing")
    overflow_target_city_id = int(overflow_city.connected_cities[0])
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            overflow_fx.state,
            overflow_fx.battle,
            int(overflow_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
            manual_preselector_result_080bf948=0,
            manual_city_selector_result_080bf7d8=overflow_target_city_id,
        )
    except ValueError as exc:
        if "exactly three entries" not in str(exc):
            raise AssertionError(
                f"unexpected 0x0805746C overflow rejection: {exc}"
            ) from exc
    else:
        raise AssertionError("0x0805746C silently accepted a fourth linked entry")
    if manual_gameplay_snapshot(overflow_fx) != overflow_before:
        raise AssertionError("0x0805746C fourth-entry rejection performed a partial write")

    neutral_marked_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_native_neutral_layout=True,
    )
    neutral_state = neutral_marked_fx.state
    neutral_battle = neutral_marked_fx.battle
    neutral_actor = neutral_marked_fx.target
    neutral_unit = neutral_marked_fx.target_unit
    neutral_enemy_unit = neutral_marked_fx.actor_unit
    neutral_actor_id = int(neutral_actor.id)
    neutral_current_city = neutral_state.get_city(int(neutral_battle.current_battle_city_id))
    if neutral_current_city is None or len(tuple(neutral_current_city.connected_cities)) < 3:
        raise AssertionError("0x08057AA8 neutral fixture adjacency missing")
    neutral_target_city_id = int(neutral_current_city.connected_cities[1])
    neutral_target_city = neutral_state.get_city(neutral_target_city_id)
    if neutral_target_city is None:
        raise AssertionError("0x08057AA8 neutral target city missing")
    neutral_target_raw_before_setup = bytes(neutral_target_city.gba_runtime_raw_record)
    if (
        len(neutral_target_raw_before_setup) != 0x5C
        or neutral_target_raw_before_setup[0x18] != 0xFF
        or neutral_target_raw_before_setup[0x02:0x04] != b"\xFF\xFF"
        or tuple(neutral_target_city.stationed_officers)
    ):
        raise AssertionError("0x08057AA8 target is not an owner-FF/head-FFFF empty city")

    neutral_actor.martial = 100
    neutral_actor.intelligence = 100
    neutral_actor.battle_runtime_x = 5
    neutral_actor.battle_runtime_y = 5
    neutral_unit.x = 5
    neutral_unit.y = 5
    neutral_facing_before = int(
        getattr(neutral_unit, "facing", getattr(neutral_actor, "battle_facing", -1))
    )

    neutral_runtime_b = bytearray(bytes(neutral_state.gba_officer_runtime_b_table_raw))
    neutral_b_start = (neutral_actor_id - 1) * 0x1C
    neutral_b_record = bytearray(
        neutral_runtime_b[neutral_b_start:neutral_b_start + 0x1C]
    )
    neutral_b_record[0x0A] = 5
    neutral_b_record[0x0B] = 5
    neutral_b_record[0x12:0x14] = (1234).to_bytes(2, "little")
    neutral_b_record[0x14] = 80
    neutral_b_record[0x15] = 90
    neutral_b_record[0x18] = 9
    neutral_b_record[0x1A:0x1C] = (0x042A).to_bytes(2, "little")
    neutral_runtime_b[neutral_b_start:neutral_b_start + 0x1C] = neutral_b_record
    neutral_state.gba_officer_runtime_b_table_raw = bytes(neutral_runtime_b)
    neutral_actor.gba_runtime_b_raw_record = bytes(neutral_b_record)
    neutral_actor.battle_runtime_b12 = 1234
    neutral_actor.unit_soldiers = 1234
    neutral_actor.battle_runtime_b14 = 80
    neutral_actor.battle_runtime_b15 = 90
    neutral_actor.battle_runtime_b18 = 9
    neutral_actor.battle_runtime_flags1a = 0x042A
    neutral_unit.soldiers = 1234
    neutral_unit.morale = 80
    neutral_unit.training = 90
    neutral_unit.fire_arrow_uses_byte = 9
    neutral_unit.battle_runtime_flags1a = 0x042A
    neutral_unit.unit_type = battle_init_module.GBA_BATTLE_UNIT_XBOW

    neutral_runtime_a = bytearray(bytes(neutral_state.gba_officer_runtime_a_table_raw))
    neutral_a_start = (neutral_actor_id - 1) * 0x14
    neutral_a_record = bytearray(
        neutral_runtime_a[neutral_a_start:neutral_a_start + 0x14]
    )
    neutral_a_record[0x04:0x08] = bytes(4)
    neutral_a_record[0x10:0x12] = (
        int.from_bytes(neutral_a_record[0x10:0x12], "little") & ~0x0080
    ).to_bytes(2, "little")
    neutral_runtime_a[neutral_a_start:neutral_a_start + 0x14] = neutral_a_record
    neutral_state.gba_officer_runtime_a_table_raw = bytes(neutral_runtime_a)
    neutral_actor.gba_runtime_a_raw_record = bytes(neutral_a_record)

    neutral_battle_work = bytearray(bytes(neutral_battle.gba_current_battle_work_raw))
    for cell_index in range(20 * 11):
        occupancy_offset = 0x16 + cell_index * 2
        if int.from_bytes(
            neutral_battle_work[occupancy_offset:occupancy_offset + 2], "little"
        ) == neutral_actor_id:
            neutral_battle_work[occupancy_offset:occupancy_offset + 2] = (
                0xFFFF
            ).to_bytes(2, "little")
    neutral_occupancy_offset = 0x16 + (5 * 20 + 5) * 2
    neutral_battle_work[
        neutral_occupancy_offset:neutral_occupancy_offset + 2
    ] = neutral_actor_id.to_bytes(2, "little")
    neutral_battle.gba_current_battle_work_raw = bytes(neutral_battle_work)
    neutral_state.gba_last_battle_current_battle_work = bytes(neutral_battle_work)
    neutral_adjacent = gba_battle_project_neighbor(
        neutral_battle.terrain_low_layer,
        5,
        5,
        1,
        mode=1,
    )
    if not bool(neutral_adjacent.get("ok", False)):
        raise AssertionError("0x0805EA54 neutral fixture has no adjacent enemy cell")
    neutral_enemy_unit.x = int(neutral_adjacent["x"])
    neutral_enemy_unit.y = int(neutral_adjacent["y"])

    neutral_origin_city_id = raw_owned_chain_city(neutral_state, neutral_actor_id)
    if neutral_origin_city_id < 0:
        raise AssertionError("0x0805EA54 neutral fixture actor is absent before removal")
    neutral_remove_trace = (
        strategic_ai_module.gba_recruit_relocate_simple_owned_remove_surface_080097ac(
            neutral_state,
            neutral_origin_city_id,
            neutral_actor_id,
        )
    )
    if not bool(
        dict(neutral_remove_trace.get("remove_trace_080093c8", {}) or {}).get(
            "removed", False
        )
    ):
        raise AssertionError(
            f"0x080097AC neutral fixture removal failed: {neutral_remove_trace}"
        )
    neutral_actor.battle_runtime_strategic_chain_removed_pending_insert = True
    neutral_actor.battle_runtime_strategic_chain_remove_addr = (
        GBA_BATTLE_CAPTURE_CITY_SIMPLE_REMOVE_ADDR
    )

    neutral_force = neutral_state.get_force(int(neutral_actor.force_id))
    if neutral_force is None:
        raise AssertionError("0x080AC004 neutral fixture actor force missing")
    neutral_force_cities_before = tuple(int(value) for value in neutral_force.cities)
    neutral_force_head_before = int(neutral_force.head_city_id)
    if neutral_target_city_id in neutral_force_cities_before:
        raise AssertionError("0x080AC004 neutral target already belongs to actor force chain")
    neutral_target_before = bytes(neutral_target_city.gba_runtime_raw_record)
    neutral_global_before = bytes(neutral_state.gba_global_02013500_raw)
    neutral_route_before = repr((
        neutral_battle.route_score_grid,
        neutral_battle.route_reverse_dir_buffer,
        neutral_battle.route_work_snapshot,
        neutral_battle.last_route_build,
    ))
    neutral_rng_before = int(rng.get_seed32())
    neutral_rng_after = (1103515245 * neutral_rng_before + 12345) & 0x7FFFFFFF
    neutral_marked = gba_battle_player_unit_no_city_exit_0805815c(
        neutral_state,
        neutral_battle,
        neutral_actor_id,
        scene_active_0201ce48=1,
        scene_active_0201ce70=1,
        prompt_cache_initialized_0200fdd0=1,
        manual_preselector_result_080bf948=0,
        manual_city_selector_result_080bf7d8=neutral_target_city_id,
    )
    neutral_selector = dict(neutral_marked.get("selector_08057aa8", {}) or {})
    neutral_apply = dict(
        neutral_marked.get("selected_city_apply_0805746c", {}) or {}
    )
    neutral_writeback = dict(neutral_apply.get("writeback_080572a0", {}) or {})
    neutral_settlement = dict(
        neutral_writeback.get("settlement_0805ea54", {}) or {}
    )
    neutral_finalize = dict(
        neutral_writeback.get("neutral_first_officer_finalize_0800947c", {}) or {}
    )
    neutral_finalize_gate = dict(
        neutral_writeback.get("neutral_first_officer_finalize_gate", {}) or {}
    )
    neutral_finalize_calls = tuple(
        (
            int(call.get("call_site", 0)),
            int(call.get("target", 0)),
        )
        for call in tuple(neutral_finalize.get("lower_calls", ()) or ())
    )
    neutral_insert = dict(
        neutral_settlement.get("city_insert_08009924", {}) or {}
    )
    neutral_transfer_calls = tuple(
        call
        for call in tuple(neutral_insert.get("lower_calls", ()) or ())
        if int(call.get("call_site", 0)) == 0x0800997E
    )
    neutral_transfer = (
        dict(neutral_transfer_calls[0].get("trace", {}) or {})
        if len(neutral_transfer_calls) == 1
        else {}
    )
    neutral_target_after = bytes(neutral_target_city.gba_runtime_raw_record)
    neutral_actor_a_after = bytes(neutral_actor.gba_runtime_a_raw_record)
    neutral_actor_b_after = bytes(neutral_actor.gba_runtime_b_raw_record)
    neutral_global_after = bytes(neutral_state.gba_global_02013500_raw)
    neutral_global_changed_offsets = tuple(
        index
        for index, pair in enumerate(zip(neutral_global_before, neutral_global_after))
        if pair[0] != pair[1]
    )
    neutral_visibility_offset = (
        0x1F7 + int(neutral_actor.force_id) * 0x2B + neutral_target_city_id
    )
    neutral_refresh_new = dict(
        neutral_transfer.get("refresh_new_080c0f04", {}) or {}
    )
    neutral_route_after = repr((
        neutral_battle.route_score_grid,
        neutral_battle.route_reverse_dir_buffer,
        neutral_battle.route_work_snapshot,
        neutral_battle.last_route_build,
    ))
    neutral_expected_force_cities = neutral_force_cities_before + (
        neutral_target_city_id,
    )
    if (
        neutral_marked.get("branch")
        != "bit20_manual_selected_city_marked_08057d3c_0805746c_0805ea54"
        or tuple(neutral_selector.get("candidate_ids", ()) or ())[:3]
        != (
            neutral_target_city_id,
            int(neutral_current_city.connected_cities[2]),
            int(neutral_current_city.connected_cities[3]),
        )
        or tuple(neutral_selector.get("candidate_tags", ()) or ())[:3]
        != (0x0F, 0x0A, 0x0D)
        or int(neutral_selector.get("menu_return_u8", -1)) != neutral_target_city_id
        or int(neutral_apply.get("selected_city_owner_080a8960", 0)) != 0xFF
        or tuple(neutral_apply.get("linked_scan_marks", ()) or ()) != (1, 0, 0)
        or not bool(neutral_writeback.get("settlement_0805ea54_called", False))
        or not bool(
            neutral_writeback.get(
                "neutral_first_officer_finalize_0800947c_called",
                False,
            )
        )
        or int(
            neutral_writeback.get("neutral_first_officer_finalize_call_site", 0)
            or 0
        ) != 0x08057424
        or neutral_finalize.get("branch") != "force_head_return"
        or int(neutral_finalize.get("city_id", -1)) != neutral_target_city_id
        or int(neutral_finalize.get("first_officer_id", -1)) != neutral_actor_id
        or int(neutral_finalize.get("head_before_080a827c", -1)) != neutral_actor_id
        or neutral_finalize_calls
        != ((0x08009494, 0x080A827C), (0x080094AE, 0x08009040))
        or int(neutral_finalize_gate.get("reverse_writeback_index", -1)) != 2
        or not bool(
            neutral_finalize_gate.get(
                "selected_city_neutral_cached_080aa7c8",
                False,
            )
        )
        or int(neutral_finalize_gate.get("mark_value", -1)) != 1
        or not bool(
            neutral_finalize_gate.get(
                "current_officer_head_active_0805bea8_before_0805ea54",
                False,
            )
        )
        or neutral_settlement.get("target_city_owner_relation_before") != "neutral"
        or int(neutral_settlement.get("target_city_owner_before", 0)) != 0xFF
        or int(neutral_settlement.get("target_city_owner_after", -1))
        != int(neutral_actor.force_id)
        or not bool(neutral_settlement.get("city_owner_transfer_via_08009924", False))
        or int(neutral_insert.get("head_before_080a827c", 0)) != 0xFFFF
        or len(neutral_transfer_calls) != 1
        or int(neutral_transfer.get("old_owner_080a8960", 0)) != 0xFF
        or int(neutral_transfer.get("new_owner", -1)) != int(neutral_actor.force_id)
        or neutral_transfer.get("remove_trace_080abfa4") is not None
        or tuple(neutral_force.cities) != neutral_expected_force_cities
        or int(neutral_force.head_city_id) != neutral_force_head_before
        or neutral_target_after[0x18] != int(neutral_actor.force_id)
        or neutral_target_after[0x02:0x04]
        != neutral_actor_id.to_bytes(2, "little")
        or neutral_target_after[0x00] != 0xFF
        or tuple(neutral_target_city.stationed_officers) != (neutral_actor_id,)
        or int(neutral_actor.city_id) != neutral_target_city_id
        or neutral_actor_a_after[0x09] != neutral_target_city_id
        or neutral_actor_a_after[0x00:0x02] != b"\xFF\xFF"
        or neutral_actor_b_after[0x0A:0x10] != b"\xFF\xFF\xFF\xFF\xFF\xFF"
        or int.from_bytes(neutral_actor_b_after[0x12:0x14], "little") != 0
        or int.from_bytes(neutral_actor_b_after[0x1A:0x1C], "little") != 0x0080
        or int.from_bytes(
            bytes(neutral_battle.gba_current_city_work_raw)[0x06:0x08], "little"
        ) != 0xFFFF
        or int.from_bytes(
            bytes(neutral_battle.gba_current_battle_work_raw)[
                neutral_occupancy_offset:neutral_occupancy_offset + 2
            ],
            "little",
        ) != 0xFFFF
        or (int(neutral_unit.x), int(neutral_unit.y)) != (0xFF, 0xFF)
        or int(
            getattr(
                neutral_unit,
                "facing",
                getattr(neutral_actor, "battle_facing", -1),
            )
        ) != neutral_facing_before
        or tuple(
            dict(neutral_marked.get("result_state_write_0200f450_5_6", {}) or {}).get(
                "after", ()
            )
            or ()
        ) != (0, 2)
        or int(rng.get_seed32()) != neutral_rng_after
        or neutral_route_after != neutral_route_before
        or neutral_visibility_offset != 0x33C
        or neutral_global_changed_offsets != (neutral_visibility_offset,)
        or neutral_global_before[neutral_visibility_offset] != 0
        or neutral_global_after[neutral_visibility_offset] != 5
        or int(neutral_refresh_new.get("grid_offset", -1))
        != neutral_visibility_offset
        or neutral_refresh_new.get("branch") != "special_owner_match_grid_5"
        or int(neutral_refresh_new.get("final_grid_value", -1)) != 5
        or tuple(
            neutral_settlement.get("battle_global_changed_offsets", ()) or ()
        ) != neutral_global_changed_offsets
        or tuple(neutral_settlement.get("target_hit_damage_contact_writes", ()) or ())
        or tuple(neutral_settlement.get("route_work_cleanup_calls", ()) or ())
        or len(tuple(neutral_settlement.get("init_resets_080bb1e4", ()) or ())) != 2
    ):
        raise AssertionError(
            f"0x08057AA8 neutral 0x0F/0x08009924/0x080AC004 mismatch: {neutral_marked}"
        )

    # Exercise the full non-force-head body independently of the actual
    # neutral-retreat root, whose newly inserted city head is the force head
    # and therefore returns at 0x080094AE.  Officer 16 is a non-head force-7
    # officer with status kind 3; move it to empty neutral city 24, make +0x0E
    # point at it, and verify the exact remove/relink/office-replacement tail.
    finalize_fx = _new_fixture(attacker_count=1, defender_count=2, troops_100=7)
    finalize_state = finalize_fx.state
    finalize_city_id = 24
    finalize_officer_id = int(finalize_fx.defenders[1][0].id)
    finalize_officer = finalize_state.get_officer(finalize_officer_id)
    finalize_city = finalize_state.get_city(finalize_city_id)
    if finalize_officer is None or finalize_city is None:
        raise AssertionError("0x0800947C deep fixture officer/city missing")
    finalize_origin_city_id = raw_owned_chain_city(
        finalize_state,
        finalize_officer_id,
    )
    finalize_remove = (
        strategic_ai_module.gba_recruit_relocate_simple_owned_remove_surface_080097ac(
            finalize_state,
            finalize_origin_city_id,
            finalize_officer_id,
        )
    )
    if not bool(
        dict(finalize_remove.get("remove_trace_080093c8", {}) or {}).get(
            "removed",
            False,
        )
    ):
        raise AssertionError(f"0x0800947C deep fixture removal failed: {finalize_remove}")
    finalize_insert = strategic_ai_module.gba_recruit_relocate_city_insert_surface_08009924(
        finalize_state,
        finalize_city_id,
        finalize_officer_id,
    )
    if (
        int(finalize_insert.get("head_before_080a827c", 0)) != 0xFFFF
        or bool(finalize_insert.get("force_head_08009040", True))
    ):
        raise AssertionError(f"0x0800947C deep fixture insertion mismatch: {finalize_insert}")
    finalize_city_table = bytearray(bytes(finalize_state.gba_city_runtime_table_raw))
    finalize_city_start = finalize_city_id * 0x5C
    finalize_city_table[
        finalize_city_start + 0x0E:finalize_city_start + 0x10
    ] = finalize_officer_id.to_bytes(2, "little")
    finalize_state.gba_city_runtime_table_raw = bytes(finalize_city_table)
    finalize_city_raw = bytearray(bytes(finalize_city.gba_runtime_raw_record))
    finalize_city_raw[0x0E:0x10] = finalize_officer_id.to_bytes(2, "little")
    finalize_city.gba_runtime_raw_record = bytes(finalize_city_raw)

    finalize_city_before = bytes(finalize_state.gba_city_runtime_table_raw)
    finalize_a_before = bytes(finalize_state.gba_officer_runtime_a_table_raw)
    finalize_b_before = bytes(finalize_state.gba_officer_runtime_b_table_raw)
    finalize_rng_before = int(rng.get_seed32())
    finalize_trace = (
        strategic_ai_module.gba_city_first_officer_finalize_surface_0800947c(
            finalize_state,
            finalize_city_id,
            finalize_officer_id,
        )
    )
    finalize_city_after = bytes(finalize_state.gba_city_runtime_table_raw)
    finalize_a_after = bytes(finalize_state.gba_officer_runtime_a_table_raw)
    finalize_b_after = bytes(finalize_state.gba_officer_runtime_b_table_raw)
    finalize_a_start = (finalize_officer_id - 1) * 0x14
    finalize_b_start = (finalize_officer_id - 1) * 0x1C
    finalize_dynamic_calls = tuple(
        (
            int(call.get("call_site", 0)),
            int(call.get("target", 0)),
        )
        for call in tuple(finalize_trace.get("lower_calls", ()) or ())
    )
    finalize_city_changed_offsets = tuple(
        index
        for index, pair in enumerate(zip(finalize_city_before, finalize_city_after))
        if pair[0] != pair[1]
    )
    if (
        finalize_trace.get("branch") != "non_force_head_relinked_office_replaced"
        or finalize_trace.get("office_slot_branch") != "city_plus_0x0e"
        or tuple(finalize_trace.get("final_city_chain", ()) or ())
        != (finalize_officer_id,)
        or finalize_dynamic_calls
        != (
            (0x08009494, 0x080A827C),
            (0x080094AE, 0x08009040),
            (0x080094C0, 0x08007C00),
            (0x080094CA, 0x080A82A0),
            (0x080094D4, 0x080093C8),
            (0x080094E2, 0x080A827C),
            (0x080094EC, 0x080068A4),
            (0x080094F6, 0x080A82A0),
            (0x0800950E, 0x08007B58),
            (0x08009518, 0x08007BC8),
            (0x08009522, 0x080A8434),
            (0x0800955A, 0x080A83E4),
            (0x08009578, 0x08009590),
            (0x08009582, 0x080A8408),
        )
        or finalize_city_changed_offsets
        != (finalize_city_start + 0x0E, finalize_city_start + 0x0F)
        or finalize_city_after[finalize_city_start + 0x0E:finalize_city_start + 0x10]
        != b"\xFF\xFF"
        or finalize_city_after[
            finalize_city_start:finalize_city_start + 0x5C
        ] != bytes(finalize_city.gba_runtime_raw_record)
        or tuple(finalize_city.stationed_officers) != (finalize_officer_id,)
        or int.from_bytes(
            finalize_a_after[finalize_a_start:finalize_a_start + 2],
            "little",
        ) != 0xFFFF
        or not (
            int.from_bytes(
                finalize_a_after[finalize_a_start + 0x10:finalize_a_start + 0x12],
                "little",
            )
            & 0x0100
        )
        or int.from_bytes(
            finalize_b_after[finalize_b_start + 0x08:finalize_b_start + 0x0A],
            "little",
        ) & 0x0400
        or not (
            int(
                dict(finalize_trace.get("remove_trace_080093c8", {}) or {}).get(
                    "runtime_b_flags_after",
                    0,
                )
            )
            & 0x0400
        )
        or finalize_a_after != finalize_a_before
        or finalize_b_after != finalize_b_before
        or int(rng.get_seed32()) != finalize_rng_before
    ):
        raise AssertionError(f"0x0800947C deep body mismatch: {finalize_trace}")

    manual_fx = new_fixture(
        human_owner=True,
        bit20=True,
        delegated=False,
        manual_candidates=True,
    )
    manual_before = (
        bytes(manual_fx.state.gba_officer_runtime_b_table_raw),
        bytes(manual_fx.battle.gba_current_city_work_raw),
        bytes(manual_fx.battle.gba_current_battle_work_raw),
        bytes(manual_fx.battle.battle_template_init_block),
        tuple(manual_fx.battle.player_unit_no_city_exit_history),
    )
    try:
        gba_battle_player_unit_no_city_exit_0805815c(
            manual_fx.state,
            manual_fx.battle,
            int(manual_fx.target.id),
            scene_active_0201ce48=1,
            scene_active_0201ce70=1,
            prompt_cache_initialized_0200fdd0=1,
        )
    except ValueError as exc:
        if "0x08057D54" not in str(exc):
            raise AssertionError(f"unexpected bit20 manual boundary failure: {exc}") from exc
    else:
        raise AssertionError("0x0805815C guessed a bit20 manual 0x08057D54 result")
    manual_after = (
        bytes(manual_fx.state.gba_officer_runtime_b_table_raw),
        bytes(manual_fx.battle.gba_current_city_work_raw),
        bytes(manual_fx.battle.gba_current_battle_work_raw),
        bytes(manual_fx.battle.battle_template_init_block),
        tuple(manual_fx.battle.player_unit_no_city_exit_history),
    )
    if manual_after != manual_before:
        raise AssertionError("0x0805815C bit20 manual boundary performed a partial write")

    top_fx = new_fixture(human_owner=False)
    top = battle_loop_module._battle_primary_handler_080cbb40(
        top_fx.state,
        top_fx.battle,
        1,
        {"executable_unit_no_city_exit_0805815c": {
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 0,
            "prompt_cache_initialized_0200fdd0": 1,
        }},
    )
    lower_tail = dict(top.get("lower_tail", {}) or {})
    top_trace = dict(lower_tail.get("trace", {}) or {})
    top_selector = dict(top_trace.get("selector_08057aa8", {}) or {})
    if (
        int(top.get("handler_addr", 0)) != 0x08058EE8
        or int(top.get("return_value", -1)) != 0
        or int(top.get("battle_class_0805bc24", -1)) != 3
        or int(top.get("class_equals_0805c558_arg0", -1)) != 0
        or lower_tail.get("call_mode") != "executable_handler"
        or int(top_selector.get("group_exit_call_site", 0)) != 0x08057CB8
        or tuple(dict(top_trace.get("prompt_cache_0200fdc8", {}) or {}).get("writes", ()) or ())
    ):
        raise AssertionError(f"0x08058EE8 executable no-city bridge mismatch: {top}")

    bit20_top_fx = new_fixture(human_owner=False, bit20=True)
    bit20_top = battle_loop_module._battle_primary_handler_080cbb40(
        bit20_top_fx.state,
        bit20_top_fx.battle,
        1,
        {"executable_unit_no_city_exit_0805815c": {
            "scene_active_0201ce48": 1,
            "scene_active_0201ce70": 0,
            "prompt_cache_initialized_0200fdd0": 1,
        }},
    )
    bit20_top_tail = dict(bit20_top.get("lower_tail", {}) or {})
    bit20_top_trace = dict(bit20_top_tail.get("trace", {}) or {})
    if (
        int(bit20_top.get("handler_addr", 0)) != 0x08058EE8
        or int(bit20_top.get("return_value", -1)) != 0
        or bit20_top_tail.get("call_mode") != "executable_handler"
        or int(dict(bit20_top_trace.get("unit_loop_08058064", {}) or {}).get("entry_addr", 0))
        != GBA_BATTLE_PLAYER_RETREAT_UNIT_LOOP_ADDR
        or bytes(bit20_top_fx.battle.gba_current_battle_work_raw)[0x05:0x07] != b"\x00\x02"
    ):
        raise AssertionError(f"0x08058EE8 executable bit20 no-city bridge mismatch: {bit20_top}")

    for candidate_owner in (int(top_fx.target.force_id), -1):
        rejected_fx = new_fixture(human_owner=False, candidate_owner=candidate_owner)
        before = (
            bytes(rejected_fx.state.gba_officer_runtime_b_table_raw),
            bytes(rejected_fx.battle.gba_current_city_work_raw),
            bytes(rejected_fx.battle.gba_current_battle_work_raw),
            bytes(rejected_fx.battle.battle_template_init_block),
            bytes(rejected_fx.state.gba_global_02013500_raw),
            int(rng.get_seed32()),
            tuple(rejected_fx.battle.player_unit_no_city_exit_history),
        )
        try:
            gba_battle_player_unit_no_city_exit_0805815c(
                rejected_fx.state,
                rejected_fx.battle,
                int(rejected_fx.target.id),
                scene_active_0201ce48=1,
                scene_active_0201ce70=1,
                prompt_cache_initialized_0200fdd0=0,
            )
        except ValueError as exc:
            if "valid retreat candidate" not in str(exc):
                raise AssertionError(f"0x0805815C unexpected strict rejection: {exc}") from exc
        else:
            raise AssertionError("0x0805815C accepted a same-owner/neutral retreat candidate")
        after = (
            bytes(rejected_fx.state.gba_officer_runtime_b_table_raw),
            bytes(rejected_fx.battle.gba_current_city_work_raw),
            bytes(rejected_fx.battle.gba_current_battle_work_raw),
            bytes(rejected_fx.battle.battle_template_init_block),
            bytes(rejected_fx.state.gba_global_02013500_raw),
            int(rng.get_seed32()),
            tuple(rejected_fx.battle.player_unit_no_city_exit_history),
        )
        if after != before:
            raise AssertionError("0x0805815C strict candidate rejection mutated state")


def audit_battle_ordinary_root_zero_active_native_oob_0805dbfc() -> None:
    """Pin the native downstream of 0x0805DBFC when the mode ring is non-empty
    but 0x08040834 reports zero 0x0805BD98-active candidates.

    ROM + Unicorn evidence (analysis-only; the audit re-checks the ROM bytes):

    - 0x0805DC66 ``cmp r0, #1`` / 0x0805DC68 ``beq 0x0805DCEE`` shortcut to the
      common apply tail only when the active count is exactly 1.  count 0 falls
      through to the human gate and the automatic 0x0805D8B4 / manual 0x080AF800
      selector.
    - 0x0805D8B4(count=0) returns 0xFFFF without calling any lower helper.
    - The 0x0805DCEE apply tail contains no branch before its first
      0x0805BF08(selected, 1) call, so a 0xFFFF selection flows in unguarded.
    - 0x0805BF08 -> 0x0805B95C -> 0x0805A68C resolves the runtime-B record as
      ``0x020159AC + officer_id * 0x1C`` with no bounds/sentinel check, so
      0xFFFF resolves to bus address 0x021D5990 (flags +0x1A at 0x021D59AA).
      GBA EWRAM mirroring aliases that to physical 0x020159AA = table base - 2,
      a wild write next to the table addressing no valid officer record.

    The state is therefore a native error, not a defined branch; the strict
    Python path (audited behaviorally in
    ``audit_player_unit_no_city_exit_0805815c``) refuses before any write.
    """
    if not GBA_ROM_PATH.is_file():
        raise AssertionError(f"ROM fixture missing: {GBA_ROM_PATH}")
    rom = GBA_ROM_PATH.read_bytes()

    def u16(addr: int) -> int:
        off = int(addr) - GBA_ROM_BASE
        return int.from_bytes(rom[off:off + 2], "little")

    def u32(addr: int) -> int:
        off = int(addr) - GBA_ROM_BASE
        return int.from_bytes(rom[off:off + 4], "little")

    # 1) 0x0805A68C record resolver = base + officer_id * 0x1C, no bound check:
    #    lsls r1,r2,#3 ; subs r1,r1,r0 ; lsls r0,r1,#2 ; ldr r2,=base ; adds r1,r0,r2
    if (u16(0x0805A69C), u16(0x0805A69E), u16(0x0805A6A0)) != (0x00D1, 0x1A09, 0x0088):
        raise AssertionError("0x0805A68C officer*0x1C stride pattern mismatch")
    runtime_b_base = u32(0x0805A6AC)
    if runtime_b_base != battle_loop_module.GBA_BATTLE_RUNTIME_B_TABLE_BASE_ADDR:
        raise AssertionError(f"0x0805A68C runtime-B base mismatch: 0x{runtime_b_base:08X}")
    stride = battle_loop_module.GBA_BATTLE_RUNTIME_B_RECORD_STRIDE
    ewram_base = battle_loop_module.GBA_BATTLE_EWRAM_BASE_ADDR
    ewram_size = battle_loop_module.GBA_BATTLE_EWRAM_PHYSICAL_SIZE
    ewram_end = ewram_base + ewram_size

    # 2) count==1 is the ONLY value that reuses the current head; count 0 does
    #    not shortcut and continues into the selector.
    if u16(0x0805DC66) != 0x2801:  # cmp r0, #1
        raise AssertionError("0x0805DC66 is not `cmp r0, #1`")
    beq = u16(0x0805DC68)
    if beq & 0xFF00 != 0xD000:  # beq (cond eq)
        raise AssertionError("0x0805DC68 is not a beq")
    beq_off = beq & 0xFF
    if beq_off & 0x80:
        beq_off -= 0x100
    if 0x0805DC68 + 4 + beq_off * 2 != 0x0805DCEE:
        raise AssertionError("0x0805DC68 beq does not target the 0x0805DCEE apply tail")

    # 3) The apply tail 0x0805DCEE..0x0805DCF6 has no branch before the first
    #    0x0805BF08(selected, 1) call: a 0xFFFF selection flows in unguarded.
    for addr in range(0x0805DCEE, 0x0805DCF6, 2):
        hw = u16(addr)
        if 0xD000 <= hw <= 0xDFFF or 0xE000 <= hw <= 0xE7FF:
            raise AssertionError(
                f"unexpected branch in 0x0805DCEE apply tail at 0x{addr:08X}"
            )
    if u16(0x0805DCF4) != 0x2101:  # movs r1, #1 (onoff = set)
        raise AssertionError("0x0805DCF4 is not `movs r1, #1`")
    if _thumb_bl_target(rom, 0x0805DCF6) != 0x0805BF08:
        raise AssertionError("0x0805DCF6 does not call 0x0805BF08(selected, 1)")

    # 4) Both non-count-one selectors exist (automatic 0x0805D8B4, manual
    #    0x080AF800); either way the result reaches the same 0x0805DCEE tail.
    if _thumb_bl_target(rom, 0x0805DCE6) != 0x0805D8B4:
        raise AssertionError("0x0805DCE6 does not call the automatic 0x0805D8B4 selector")
    if _thumb_bl_target(rom, 0x0805DCBA) != 0x080AF800:
        raise AssertionError("0x0805DCBA does not call the manual 0x080AF800 selector")

    # 5) 0xFFFF resolves outside physical EWRAM (bus address), and GBA EWRAM
    #    mirroring aliases it to table base - 2 -- a wild write, not a valid
    #    officer record.
    sentinel_record = runtime_b_base + 0xFFFF * stride
    sentinel_flags_bus = sentinel_record + 0x1A
    if sentinel_record < ewram_end or sentinel_flags_bus < ewram_end:
        raise AssertionError(
            f"0xFFFF record 0x{sentinel_record:08X}/+0x1A 0x{sentinel_flags_bus:08X} "
            "unexpectedly inside physical EWRAM"
        )
    sentinel_flags_mirror = ewram_base + ((sentinel_flags_bus - ewram_base) & (ewram_size - 1))
    if sentinel_flags_mirror != runtime_b_base - 2:
        raise AssertionError(
            f"0xFFFF flags mirror 0x{sentinel_flags_mirror:08X} is not table base - 2"
        )
    # No valid officer id (1..400) resolves to the mirrored wild address.
    valid_record_flags = {
        runtime_b_base + officer_id * stride + 0x1A for officer_id in range(1, 401)
    }
    if sentinel_flags_mirror in valid_record_flags:
        raise AssertionError("0xFFFF mirror unexpectedly hits a valid officer record")


def audit_war_launch_defender_init_work_deploy_cap() -> None:
    """COM war_launch init-work defender rows must match the per-side deploy
    unit cap so the mode-ring 0x0805A890 chain terminates at the last
    materialized root.

    Regression guard for the fix where the init-work defender builder used the
    11-slot init-work TABLE capacity instead of the deploy UNIT cap (5), which
    linked a deployed head to an un-materialized garrison officer and crashed
    the strict mode-ring resolver (`0x0805A890 ... outside the materialized
    ring`).  ROM-free: build_scenario + battle_init are CSV/model only.
    """
    cap = int(battle_init_module.GBA_BATTLE_SIDE_DEPLOY_UNIT_CAP)
    tested = 0
    for scenario_id in range(6):
        state = build_scenario(scenario_id)
        for city in list(getattr(state, "cities", []) or []):
            owner = int(getattr(city, "force_id", -1))
            if owner < 0:
                continue
            cid = int(getattr(city, "id", -1))
            garrison: list[int] = []
            for oid in list(getattr(city, "stationed_officers", []) or []):
                off = state.get_officer(int(oid))
                if off is None:
                    continue
                if not bool(getattr(off, "is_alive", True)) or bool(getattr(off, "is_captured", False)):
                    continue
                if int(getattr(off, "force_id", -2)) != owner:
                    continue
                garrison.append(int(oid))
            if len(garrison) <= cap:
                continue
            packet = {
                "source_city": cid,
                "target_city": cid,
                "officer_triplets": (),
                "unit_type": (),
                "troop_count": (),
            }
            entries = battle_init_module.gba_battle_init_entries_from_war_packet(
                state, packet, battle_side=0, include_defenders=True, target_city_id=cid,
            )
            def_entries = [e for e in entries if int(getattr(e, "battle_class", -1)) == 3]
            def_ids = [int(getattr(e, "officer_id", -1)) for e in def_entries]
            if len(def_entries) > cap:
                raise AssertionError(
                    f"scenario {scenario_id} city {cid}: {len(def_entries)} defender "
                    f"init-work entries exceed deploy cap {cap} (garrison={len(garrison)})"
                )
            id_set = set(def_ids)
            for e in def_entries:
                mn = int(getattr(e, "mode_next_officer_id", -1))
                if mn not in (-1, 0xFFFF) and mn not in id_set:
                    raise AssertionError(
                        f"scenario {scenario_id} city {cid}: defender "
                        f"{int(getattr(e, 'officer_id', -1))} mode_next {mn} points "
                        f"outside init-work entries {def_ids}"
                    )
            if not any(int(getattr(e, "mode_next_officer_id", -1)) in (-1, 0xFFFF) for e in def_entries):
                raise AssertionError(
                    f"scenario {scenario_id} city {cid}: defender mode-ring has no terminator"
                )
            tested += 1
            break
    if tested == 0:
        raise AssertionError(
            "no city with garrison exceeding the deploy cap found to exercise the fix"
        )


def audit_com_prelaunch_remove_and_neutral_city_insert_08009924() -> None:
    _reset_rng()
    set_language("chs")
    state = build_scenario(1)
    apply_language_to_state(state, "chs")
    force = state.get_force(10)
    source_city = state.get_city(37)
    target_city = state.get_city(39)
    neutral_city = state.get_city(38)
    commands_module._set_gba_city_payload_soldiers_100(source_city, 100)
    auto_surface = commands_module.gba_war_com_auto_unit_rows_080b8e10(
        state,
        force,
        source_city,
        target_city,
    )
    auto_rows = [dict(row) for row in tuple(auto_surface.get("rows", ()) or ())]
    if not auto_rows:
        raise AssertionError(f"scenario 1 force 10 has no mode-3 auto formation row: {auto_surface}")
    attacker_ids = [
        int(oid)
        for row in auto_rows
        for oid in tuple(row.get("officer_ids", ()) or ())
    ]
    actor_id = int(tuple(auto_rows[0].get("officer_ids", ()) or ())[0])
    actor = state.get_officer(actor_id)

    def raw_owned_chain(city) -> tuple[int, ...]:
        city_raw = bytes(getattr(city, "gba_runtime_raw_record", b"") or b"")
        current = (int(city_raw[2]) | (int(city_raw[3]) << 8)) if len(city_raw) >= 4 else 0xFFFF
        table = bytes(getattr(state, "gba_officer_runtime_a_table_raw", b"") or b"")
        rows: list[int] = []
        seen: set[int] = set()
        while current != 0xFFFF:
            if current in seen:
                raise AssertionError(f"owned-officer chain cycle at {current}")
            seen.add(current)
            rows.append(current)
            start = (current - 1) * 0x14
            if start < 0 or start + 1 >= len(table):
                raise AssertionError(f"owned-officer chain record missing for {current}")
            current = int(table[start]) | (int(table[start + 1]) << 8)
        return tuple(rows)

    if actor_id not in raw_owned_chain(source_city):
        raise AssertionError(f"prelaunch fixture actor {actor_id} is not in city 37 raw owned chain")
    launch = gba_war_launch_apply(
        state,
        force,
        source_city,
        target_city,
        attacker_ids,
        unit_rows=auto_rows,
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
        mode_selector=commands_module.GBA_WAR_COM_ACTIVE_MODE_SELECTOR,
    )
    if not bool(launch.get("battle_scene_ready", False)):
        raise AssertionError(f"mode-3 prelaunch fixture failed: {launch}")
    prelaunch = dict(launch.get("prelaunch_scan_08097734", {}) or {})
    if int(prelaunch.get("addr", 0) or 0) != commands_module.GBA_WAR_PRELAUNCH_SELECTED_SCAN_ADDR:
        raise AssertionError(f"0x08097734 prelaunch record missing: {prelaunch}")
    if int(prelaunch.get("remove_branch_addr", 0) or 0) != commands_module.GBA_WAR_PRELAUNCH_NONZERO_REMOVE_ADDR:
        raise AssertionError(f"mode-3 prelaunch did not select 0x08009640: {prelaunch}")
    if bool(prelaunch.get("native_remove_pending", True)):
        raise AssertionError(f"mode-3 0x08009640 removal remained pending: {prelaunch}")
    if actor_id in raw_owned_chain(source_city):
        raise AssertionError(f"0x08097734 did not remove actor {actor_id} from source raw chain")

    neutral_raw_before = bytes(getattr(neutral_city, "gba_runtime_raw_record", b"") or b"")
    if len(neutral_raw_before) <= 0x18 or neutral_raw_before[0x18] != 0xFF:
        raise AssertionError("scenario 1 city 38 is not neutral in raw runtime data")
    actor_unit = next(
        unit
        for unit in list(getattr(state.battle, "units", []) or [])
        if int(getattr(unit, "officer_id", -1)) == actor_id
    )
    retreat_runtime_b = bytearray(bytes(state.gba_officer_runtime_b_table_raw))
    retreat_runtime_start = (actor_id - 1) * 0x1C
    retreat_runtime_record = bytearray(
        retreat_runtime_b[retreat_runtime_start:retreat_runtime_start + 0x1C]
    )
    retreat_runtime_record[0x12:0x14] = int(actor_unit.soldiers).to_bytes(2, "little")
    retreat_runtime_b[
        retreat_runtime_start:retreat_runtime_start + 0x1C
    ] = retreat_runtime_record
    state.gba_officer_runtime_b_table_raw = bytes(retreat_runtime_b)
    actor.gba_runtime_b_raw_record = bytes(retreat_runtime_record)
    actor.battle_runtime_b12 = int(actor_unit.soldiers)
    actor.unit_soldiers = int(actor_unit.soldiers)
    retreat = _battle_ai_move_officer_to_city_0805746c(state, actor, int(neutral_city.id), battle=state.battle, flag=1)
    if not bool(retreat.get("ok", False)):
        raise AssertionError(f"0x0805746C retreat projection failed: {retreat}")
    neutral_raw_after_retreat = bytes(getattr(neutral_city, "gba_runtime_raw_record", b"") or b"")
    if neutral_raw_after_retreat[0x18] != 0xFF or int(getattr(neutral_city, "force_id", -1)) != -1:
        raise AssertionError(f"0x0805746C incorrectly claimed neutral city before settlement: {retreat}")
    if not bool(retreat.get("strategic_city_insert_pending_0805ea54", False)):
        raise AssertionError(f"0x0805746C did not expose deferred 0x0805EA54 insertion: {retreat}")

    city_insert = strategic_ai_module.gba_recruit_relocate_city_insert_surface_08009924(
        state,
        int(neutral_city.id),
        int(actor.id),
    )
    neutral_raw_after = bytes(getattr(neutral_city, "gba_runtime_raw_record", b"") or b"")
    actor_raw_after = bytes(getattr(actor, "gba_runtime_a_raw_record", b"") or b"")
    if int(city_insert.get("addr", 0) or 0) != GBA_BATTLE_OFFICER_STRATEGIC_SETTLEMENT_CITY_INSERT_ADDR:
        raise AssertionError(f"0x08009924 insertion trace missing: {city_insert}")
    if bool(city_insert.get("native_call_pending", True)):
        raise AssertionError(f"0x08009924 city insertion remained pending: {city_insert}")
    if neutral_raw_after[0x18] != int(force.id) or int(getattr(neutral_city, "force_id", -1)) != int(force.id):
        raise AssertionError(f"0x08009924 -> 0x080AC004 did not claim neutral city: {city_insert}")
    if len(actor_raw_after) <= 9 or actor_raw_after[9] != int(neutral_city.id):
        raise AssertionError(f"0x08009924 did not write actor city lane: {city_insert}")
    if actor_id not in raw_owned_chain(neutral_city):
        raise AssertionError(f"0x08009924 did not insert actor {actor_id} into city 38 raw chain")


def audit_war_launch_records_keep_visible_history() -> None:
    state = SimpleNamespace()
    force = SimpleNamespace(id=1)
    src_city = SimpleNamespace(id=10)
    target_city = SimpleNamespace(id=20, force_id=2)
    for index in range(18):
        packet = {
            "raw": bytes(0x48),
            "officer_triplets": ((index, 0xFFFF, 0xFFFF),),
            "editor_ret": index,
            "stock_before": {"catapult": 0, "ram": 0},
            "resource_cost": {"catapult": 0, "ram": 0},
            "remaining_catapult": 0,
            "remaining_ram": 0,
        }
        _store_gba_war_launch_snapshot(
            state,
            packet,
            src_city,
            target_city,
            force,
            carried_gold=0,
            carried_food=0,
            reinforcement=False,
            handoff_kind="immediate_attack_handoff",
        )
    records = tuple(getattr(state, "gba_war_launch_records", ()) or ())
    if len(records) != 18:
        raise AssertionError(f"war launch visible records must not be capped: {len(records)}")
    if tuple(int(row.attacker_ids[0]) for row in records[:3]) != (0, 1, 2):
        raise AssertionError("war launch history lost its earliest visible events")
    if int(records[-1].attacker_ids[0]) != 17:
        raise AssertionError("war launch history lost its latest visible event")


def audit_war_launch_city_record_table_mirror_sync() -> None:
    """Both normalize (repair_state_links) and COM war_launch must mirror every
    city's full runtime record into the central city runtime table so the strict
    retreat-city selector (0x08057AA8 -> 0x080A8724) reads byte-identical
    object/table mirrors.

    Regression guard for the fix where gameplay reduced/updated only a city's
    object record and left the central table stale, crashing the strict resolver
    ("0x080A8724 city N record/table mirrors diverged").  The drift is not
    confined to soldiers (+0x16): office slots (+0x0C, cleared by 0x080097AC when
    a deployed advisor leaves) and resource columns (gold +0x12, food +0x14) also
    drift, so the whole record is mirrored (structural columns already match and
    are left unchanged).  ROM-free: build_scenario + normalize + war_launch are
    CSV/model only.
    """
    record_size = int(normalize_module.GBA_CITY_RUNTIME_RECORD_SIZE)
    soldiers_off = int(normalize_module.GBA_CITY_SOLDIERS_OFFSET)
    gold_off = 0x12
    office_off = 0x0C

    def table_slice(state, cid: int) -> bytes:
        table = bytes(getattr(state, "gba_city_runtime_table_raw", b"") or b"")
        start = int(cid) * record_size
        return table[start:start + record_size]

    def table_soldiers(state, cid: int) -> int:
        chunk = table_slice(state, cid)
        if len(chunk) < soldiers_off + 2:
            return -1
        return int.from_bytes(chunk[soldiers_off:soldiers_off + 2], "little")

    def object_soldiers(city) -> int:
        raw = bytes(getattr(city, "gba_runtime_raw_record", b"") or b"")
        if len(raw) < soldiers_off + 2:
            return -1
        return int.from_bytes(raw[soldiers_off:soldiers_off + 2], "little")

    # Part 1: normalize_state (repair_state_links) mirrors every city's full
    # runtime record.  Diverge three distinct live columns (soldiers +0x16, gold
    # +0x12, office slot +0x0C) in the central table and require normalize to
    # re-sync the whole record from the authoritative object mirror.
    state = build_scenario(0)
    normalize_cid = -1
    for city in list(getattr(state, "cities", []) or []):
        if int(getattr(city, "force_id", -1)) >= 0 and list(getattr(city, "stationed_officers", []) or []):
            normalize_cid = int(city.id)
            break
    if normalize_cid < 0:
        raise AssertionError("no owned garrisoned city found to exercise the +0x16 normalize mirror")
    normalize_city = state.get_city(normalize_cid)
    stale_table = bytearray(bytes(getattr(state, "gba_city_runtime_table_raw", b"") or b""))
    base = normalize_cid * record_size
    for col in (soldiers_off, gold_off, office_off):
        pos = base + col
        poisoned = (int.from_bytes(stale_table[pos:pos + 2], "little") + 0x123) & 0xFFFF
        stale_table[pos:pos + 2] = poisoned.to_bytes(2, "little")
    state.gba_city_runtime_table_raw = bytes(stale_table)
    normalize_object = bytes(getattr(normalize_city, "gba_runtime_raw_record", b"") or b"")
    if table_slice(state, normalize_cid) == normalize_object:
        raise AssertionError("failed to create a stale record/table divergence for the normalize guard")
    normalize_module.normalize_state(state)
    normalize_object = bytes(getattr(normalize_city, "gba_runtime_raw_record", b"") or b"")
    if table_slice(state, normalize_cid) != normalize_object:
        raise AssertionError(
            f"normalize_state did not mirror city {normalize_cid} full record into the central table: "
            f"table={table_slice(state, normalize_cid).hex()} object={normalize_object.hex()}"
        )

    # Part 2: COM war_launch mirrors the full source-city record (and every other
    # city) before the immediate battle scene's retreat-city selector reads it.
    _reset_rng()
    set_language("chs")
    state = build_scenario(1)
    apply_language_to_state(state, "chs")
    force = state.get_force(10)
    source_city = state.get_city(37)
    target_city = state.get_city(39)
    commands_module._set_gba_city_payload_soldiers_100(source_city, 100)
    if object_soldiers(source_city) == table_soldiers(state, 37):
        raise AssertionError("expected _set_gba_city_payload_soldiers_100 to diverge source object/table +0x16")
    auto_surface = commands_module.gba_war_com_auto_unit_rows_080b8e10(state, force, source_city, target_city)
    auto_rows = [dict(row) for row in tuple(auto_surface.get("rows", ()) or ())]
    if not auto_rows:
        raise AssertionError(f"scenario 1 force 10 has no mode-3 auto formation row: {auto_surface}")
    attacker_ids = [int(oid) for row in auto_rows for oid in tuple(row.get("officer_ids", ()) or ())]
    launch = gba_war_launch_apply(
        state,
        force,
        source_city,
        target_city,
        attacker_ids,
        unit_rows=auto_rows,
        carried_gold=0,
        carried_food=0,
        carried_catapults=0,
        carried_rams=0,
        reinforcement=False,
        mode_selector=commands_module.GBA_WAR_COM_ACTIVE_MODE_SELECTOR,
    )
    if not bool(launch.get("battle_scene_ready", False)):
        raise AssertionError(f"war_launch record-mirror fixture failed: {launch}")
    src_obj = bytes(getattr(source_city, "gba_runtime_raw_record", b"") or b"")
    if len(src_obj) != record_size or src_obj != table_slice(state, 37):
        raise AssertionError(
            f"war_launch left source city 37 object/table mirrors diverged: "
            f"object+0x16={object_soldiers(source_city)} table+0x16={table_soldiers(state, 37)}"
        )
    for city in list(getattr(state, "cities", []) or []):
        cid = int(getattr(city, "id", -1))
        if cid < 0:
            continue
        obj = bytes(getattr(city, "gba_runtime_raw_record", b"") or b"")
        if len(obj) == record_size and obj != table_slice(state, cid):
            raise AssertionError(
                f"war_launch left city {cid} object/table mirrors diverged (record sync incomplete)"
            )


def audit_officer_runtime_b_record_table_mirror_0805ad1c() -> None:
    from rotk_game.data import officer_runtime as ort

    stride = int(ort.GBA_OFFICER_RUNTIME_B_STRIDE)
    id_min = int(ort.GBA_OFFICER_RUNTIME_ID_MIN)
    id_max = int(ort.GBA_OFFICER_RUNTIME_ID_MAX)
    fx = _new_fixture(attacker_count=1, defender_count=1, troops_100=20, source_soldiers_100=500)
    state = fx.state

    def _table(state_obj):
        return bytes(getattr(state_obj, "gba_officer_runtime_b_table_raw", b"") or b"")

    def _slice(state_obj, oid):
        start = (int(oid) - id_min) * stride
        return _table(state_obj)[start:start + stride]

    # 1. After a war_launch fixture build the object raw record for every officer
    #    must already equal its central-table slice (scenario-build + war_launch
    #    0x0805AD1C mirror sync).  This is exactly what the retreat pursuit
    #    preflight requires.
    if len(_table(state)) != id_max * stride:
        raise AssertionError("officer runtime-B central table has an unexpected size")
    for officer in list(getattr(state, "officers", []) or []):
        oid = int(getattr(officer, "id", -1))
        if not id_min <= oid <= id_max:
            continue
        rec = bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or b"")
        if len(rec) == stride and rec != _slice(state, oid):
            raise AssertionError(
                f"officer {oid} runtime-B object/table mirrors diverged after fixture build"
            )

    # 2. Simulate a high-level strategic command mutating the task columns
    #    (status_b03/b04, assigned_area_id) without repacking, plus a stale object
    #    record, then run the war_launch mirror.  It must re-derive the task
    #    columns from the attributes, sync object==table byte-for-byte, and leave
    #    the battle-transient troop column (+0x12) untouched.
    victim = next(
        officer for officer in list(getattr(state, "officers", []) or [])
        if id_min <= int(getattr(officer, "id", -1)) <= id_max
        and len(bytes(getattr(officer, "gba_runtime_b_raw_record", b"") or b"")) == stride
    )
    voi = int(victim.id)
    troops_column_before = _slice(state, voi)[0x12:0x14]
    victim.status_b03 = 0x2B
    victim.status_b04 = 0x11
    victim.assigned_area_id = 7
    corrupt = bytearray(bytes(getattr(victim, "gba_runtime_b_raw_record")))
    corrupt[0x03] = 0xEE
    corrupt[0x04] = 0xEE
    corrupt[0x05] = 0xEE
    victim.gba_runtime_b_raw_record = bytes(corrupt)

    normalize_module._mirror_officer_runtime_b_to_table(state)

    victim_slice = _slice(state, voi)
    victim_rec = bytes(getattr(victim, "gba_runtime_b_raw_record"))
    if victim_rec != victim_slice:
        raise AssertionError(
            f"0x0805AD1C mirror left officer {voi} object/table diverged: "
            f"{victim_rec.hex()} != {victim_slice.hex()}"
        )
    expected = ort.pack_gba_officer_runtime_b_record(victim, state, base_record=victim_slice)
    for off in (0x03, 0x04, 0x05):
        if victim_slice[off] != expected[off]:
            raise AssertionError(
                f"0x0805AD1C mirror did not refresh task column +0x{off:02X} from attributes: "
                f"{victim_slice[off]:#04x} != {expected[off]:#04x}"
            )
    if victim_slice[0x12:0x14] != troops_column_before:
        raise AssertionError(
            f"0x0805AD1C mirror clobbered the battle troop column +0x12: "
            f"{victim_slice[0x12:0x14].hex()} != {troops_column_before.hex()}"
        )


AUDITS: tuple[tuple[str, Callable[[], None]], ...] = (
    ("battle_com_rom_function_anchors", audit_battle_com_rom_function_anchors),
    ("battle_result_conversion_0804ae20", audit_battle_result_conversion_0804ae20),
    ("battle_mode_dispatch_order_0804cbd4_08023780", audit_battle_mode_dispatch_order_0804cbd4_08023780),
    ("battle_taiki_kaifuku_fire_0804c990_0804cb40", audit_battle_taiki_kaifuku_fire_0804c990_0804cb40),
    ("battle_init_work_provenance_080474bc_080bae44_080bb178", audit_battle_init_work_provenance_080474bc_080bae44_080bb178),
    ("battle_current_work_provenance_080969f0_08047578", audit_battle_current_work_provenance_080969f0_08047578),
    ("battle_blocked_city_restore_080aa790_080414ec", audit_battle_blocked_city_restore_080aa790_080414ec),
    ("battle_init_active_writeback_080bb660_080bb7c8", audit_battle_init_active_writeback_080bb660_080bb7c8),
    ("battle_early_gate_input_and_delegate_0804c818", audit_battle_early_gate_input_and_delegate_0804c818),
    ("battle_player_entry_selection_end_all_08040340_0804c3fc", audit_battle_player_entry_selection_end_all_08040340_0804c3fc),
    ("battle_player_selected_unit_step_0804c00c_0804c200", audit_battle_player_selected_unit_step_0804c00c_0804c200),
    ("battle_player_occupied_target_resolver_0804bc54", audit_battle_player_occupied_target_resolver_0804bc54),
    ("battle_player_target_resolution_0804bc0c_0804bd8c", audit_battle_player_target_resolution_0804bc0c_0804bd8c),
    ("deployment_passable_cells", audit_deployment_passable_cells),
    ("deployment_special_probe_0804db74", audit_deployment_special_probe_0804db74),
    ("linked_root_triplet_materialization", audit_linked_root_triplet_materialization),
    ("ordinary_root_terminal_exit_0805e788", audit_ordinary_root_terminal_exit_0805e788),
    ("same_side_non_primary_retreat_08057f54_strict", audit_same_side_non_primary_retreat_08057f54_strict),
    ("force_head_no_city_group_exit_08057a20", audit_force_head_no_city_group_exit_08057a20),
    ("player_unit_no_city_exit_0805815c", audit_player_unit_no_city_exit_0805815c),
    ("battle_ordinary_root_zero_active_native_oob_0805dbfc", audit_battle_ordinary_root_zero_active_native_oob_0805dbfc),
    ("war_launch_defender_init_work_deploy_cap", audit_war_launch_defender_init_work_deploy_cap),
    ("com_prelaunch_remove_and_neutral_city_insert_08009924", audit_com_prelaunch_remove_and_neutral_city_insert_08009924),
    ("war_launch_records_keep_visible_history", audit_war_launch_records_keep_visible_history),
    ("war_launch_city_record_table_mirror_sync", audit_war_launch_city_record_table_mirror_sync),
    ("officer_runtime_b_record_table_mirror_0805ad1c", audit_officer_runtime_b_record_table_mirror_0805ad1c),
    ("battle_ai_appear_bushou_troop_gauge_0805ad1c", audit_battle_ai_appear_bushou_troop_gauge_0805ad1c),
    (
        "battle_materialize_root_troop_gauge_080b7fac_0805ad1c",
        audit_battle_materialize_root_troop_gauge_080b7fac_0805ad1c,
    ),
    ("battle_ai_retreat_waiting_officer_apply_080588ec", audit_battle_ai_retreat_waiting_officer_apply_080588ec),
    ("move", audit_move),
    ("direct_move_08030194", audit_direct_move_08030194),
    ("move_optional_contact_output", audit_move_optional_contact_output),
    ("move_enemy_occupant_0805c68c_block", audit_move_enemy_occupant_0805c68c_block),
    ("move_occupant_side_from_battle_class_0805c68c", audit_move_occupant_side_from_battle_class_0805c68c),
    ("local_target_dispatch_0802f7b4", audit_local_target_dispatch_0802f7b4),
    ("battle_occupancy_deployed_units_only_0802f7b4", audit_battle_occupancy_deployed_units_only_0802f7b4),
    ("lightning_08055cbc_08056340", audit_lightning_08055cbc_08056340),
    ("ceasefire_negotiation_08059108_0805a528", audit_ceasefire_negotiation_08059108_0805a528),
    ("player_immediate_retreat_08057008", audit_player_immediate_retreat_08057008),
    ("player_normal_retreat_08058e28_08058330", audit_player_normal_retreat_08058e28_08058330),
    ("normal_attack", audit_normal_attack),
    ("cooperative_attack", audit_cooperative_attack),
    ("assault", audit_assault),
    ("ranged", audit_ranged),
    ("catapult", audit_catapult),
    ("fire_arrow", audit_fire_arrow),
    ("taunt", audit_taunt),
    ("taunt_0803f000_gate", audit_taunt_0803f000_gate),
    ("battle_contact_side_unmaterialized_gates", audit_battle_contact_side_unmaterialized_gates),
    ("defection", audit_defection),
    ("defection_promise_broken", audit_defection_promise_broken),
    ("auto_targeted_defection_promise_broken_08031ca8", audit_auto_targeted_defection_promise_broken_08031ca8),
    ("false_report", audit_false_report),
    ("friendly_fire", audit_friendly_fire),
    ("friendly_fire_propagated_list", audit_friendly_fire_propagated_list),
    ("confusion", audit_confusion),
    ("confusion_auto_picker_callback", audit_confusion_auto_picker_callback),
    ("chain", audit_chain),
    ("chain_auto_picker_callback", audit_chain_auto_picker_callback),
    ("fire_clear", audit_fire_clear),
    ("root_precheck_self_preservation_escape", audit_root_precheck_self_preservation_escape),
    ("root_precheck_self_preservation_run_away", audit_root_precheck_self_preservation_run_away),
    ("root_precheck_fire_clear", audit_root_precheck_fire_clear),
    ("root_precheck_relocation_selector", audit_root_precheck_relocation_selector),
    ("root_precheck_current_cell_run_away_tail", audit_root_precheck_current_cell_run_away_tail),
    ("root_precheck_primary_dispatch_shared_retreat_tail", audit_root_precheck_primary_dispatch_shared_retreat_tail),
    ("root_precheck_targeted_defection", audit_root_precheck_targeted_defection),
    ("strategy_scratch_refresh", audit_strategy_scratch_refresh),
    ("enemy_trick_prefilter_08024f50", audit_enemy_trick_prefilter_08024f50),
    ("battle_ai_current_mode_no_side_fallback", audit_battle_ai_current_mode_no_side_fallback),
    ("battle_ai_ladder_side_mapping_0802231c", audit_battle_ai_ladder_side_mapping_0802231c),
    ("battle_ai_appear_bushou_080277e4", audit_battle_ai_appear_bushou_080277e4),
    ("battle_ai_appear_bushou_mode_ring_link_0805a924", audit_battle_ai_appear_bushou_mode_ring_link_0805a924),
    ("battle_ai_make_away_08026590", audit_battle_ai_make_away_08026590),
    ("battle_ai_off_zako_forced_defection_order_080228f8", audit_battle_ai_off_zako_forced_defection_order_080228f8),
    ("battle_ai_def_zako_forced_defection_order_08022570", audit_battle_ai_def_zako_forced_defection_order_08022570),
    ("battle_ai_off_top_forced_escape_order_080227ec", audit_battle_ai_off_top_forced_escape_order_080227ec),
    ("gate_assault_0802bf6c", audit_gate_assault_0802bf6c),
    ("gate_repair", audit_gate_repair),
    ("fire_stratagem", audit_fire_stratagem),
    ("rockfall", audit_rockfall),
    ("duel", audit_duel),
    ("weather_change", audit_weather_change),
    ("wind_change", audit_wind_change),
    ("initial_environment_seed_0804d1d4", audit_initial_environment_seed_0804d1d4),
    ("natural_weather_wind_drift", audit_natural_weather_wind_drift),
    ("end_round_status_decay", audit_end_round_status_decay),
    ("end_round_enemy_action_log", audit_end_round_enemy_action_log),
    ("settlement", audit_settlement),
    ("settlement_collapses_last_city_force", audit_settlement_collapses_last_city_force),
    ("manual_decisive_settlement_attacker_victory", audit_manual_decisive_settlement_attacker_victory),
    ("manual_decisive_settlement_defender_victory", audit_manual_decisive_settlement_defender_victory),
    ("retreat_attacker", audit_retreat_attacker),
    ("retreat_defender", audit_retreat_defender),
    ("retreat_pursuit_post_message", audit_retreat_pursuit_post_message),
    ("settlement_attacker_victory_participant_lists", audit_settlement_attacker_victory_participant_lists),
    ("settlement_defender_victory_participant_lists", audit_settlement_defender_victory_participant_lists),
)


def main() -> int:
    for name, audit in AUDITS:
        audit()
        print(f"{name} OK")
    print("battle gameplay audit OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
